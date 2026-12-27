from app.core.time_utils import utc_now_naive
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.database import get_db
from app.core.rate_limiter import enforce_ai_rate_limit
from app.core.security import get_current_user
from app.models.models import User, Subject, Topic, Summary, StudyMaterial, ProcessedDocument
from app.schemas.summary import SummaryGenerateRequest, SummaryResponse
from app.services.ai_service import AIService
from app.services.document_parser import DocumentParserService
from app.services.question_bank_service import QuestionBankService

router = APIRouter(prefix="/summaries", tags=["Smart Summarizer"])


def _classify_summary_provenance(structured_payload: dict) -> str:
    """
    Conservatively classify a newly generated Smart Summary's provenance:
      - 'AI_ENRICHED' if any section/question/definition/concept contains AI enrichment
        (mixed source-verified + AI-enriched content is NEVER labeled SOURCE_VERIFIED).
      - 'SOURCE_VERIFIED' only when source material is confirmed and zero AI enrichment signals exist.
      - 'UNKNOWN' when provenance signals are absent.
    """
    if not isinstance(structured_payload, dict) or not structured_payload:
        return "UNKNOWN"

    if bool(structured_payload.get("has_ai_enrichment", False)):
        return "AI_ENRICHED"

    ai_content = structured_payload.get("ai_enriched_content") or structured_payload.get("aiEnrichedContent") or []
    if isinstance(ai_content, list) and any(str(x).strip() for x in ai_content):
        return "AI_ENRICHED"

    # Inspect embedded collections for any mixed AI-enriched items
    collection_keys = (
        "two_mark_questions",
        "short_answers",
        "long_answers",
        "important_definitions",
        "definitions",
        "key_concepts",
        "formulas",
        "comparisons",
        "processes",
    )
    for key in collection_keys:
        items = structured_payload.get(key) or []
        if not isinstance(items, list):
            continue
        for item in items:
            if not isinstance(item, dict):
                continue
            st = str(item.get("source_status") or item.get("sourceStatus") or "").strip().upper()
            if st == "AI_ENRICHED":
                return "AI_ENRICHED"
            ai_pts = item.get("ai_enriched_points") or item.get("aiEnrichedPoints") or []
            if isinstance(ai_pts, list) and any(str(p).strip() for p in ai_pts):
                return "AI_ENRICHED"

    if structured_payload.get("has_source_material") is True:
        return "SOURCE_VERIFIED"

    return "UNKNOWN"

@router.post("/generate", response_model=SummaryResponse)
def generate_summary(
    req: SummaryGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subject = db.query(Subject).filter(
        Subject.id == req.subject_id,
        Subject.user_id == current_user.id
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")

    topic = None
    if req.topic_id is not None:
        topic = db.query(Topic).filter(
            Topic.id == req.topic_id,
            Topic.subject_id == subject.id,
            Topic.user_id == current_user.id,
        ).first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")

    # Fetch processed documents strictly from user uploads
    materials = db.query(StudyMaterial).filter(
        StudyMaterial.subject_id == subject.id,
        StudyMaterial.user_id == current_user.id
    ).all()

    primary_material_id = next(
        (m.id for m in materials if m.processed_doc and m.processed_doc.extracted_text),
        materials[0].id if materials else None,
    )

    from app.services.summary_cache_service import SummaryCacheService
    cache_key = SummaryCacheService.compute_cache_key(
        subject_id=subject.id,
        topic_id=topic.id if topic else None,
        unit_name=topic.unit_name if topic else None,
        materials=materials,
        mode=req.mode,
        user_id=current_user.id,
    )

    # 1. Check cache BEFORE rate-limiting or calling Gemini
    if not req.regenerate:
        cached_summary = db.query(Summary).filter(
            Summary.user_id == current_user.id,
            Summary.subject_id == subject.id,
            Summary.topic_id == (topic.id if topic else None),
            Summary.mode == req.mode
        ).first()
        if (
            cached_summary 
            and cached_summary.content_markdown 
            and "Insufficient information" not in cached_summary.content_markdown
            and isinstance(cached_summary.structured_data, dict)
            and cached_summary.structured_data.get("_cache_key") == cache_key
        ):
            return cached_summary

    enforce_ai_rate_limit(current_user.id, "summaries_generate")

    has_processed_docs = any(m.processed_doc and m.processed_doc.extracted_text for m in materials)
    if not has_processed_docs:
        raise HTTPException(
            status_code=400,
            detail="No study materials uploaded for this subject yet. Please upload course notes or lecture slides first."
        )

    topic_name = topic.name if topic else None
    subtopics = topic.subtopics if (topic and topic.subtopics) else []
    unit_name = topic.unit_name if topic else None

    # Perform topic-bounded chunk retrieval
    if topic_name:
        retrieved_chunks = DocumentParserService.retrieve_topic_chunks(
            materials=materials,
            topic_name=topic_name,
            subtopics=subtopics,
            unit_name=unit_name
        )
    else:
        retrieved_chunks = []
        for m in materials:
            if m.processed_doc and m.processed_doc.extracted_text:
                retrieved_chunks.extend(
                    DocumentParserService.retrieve_topic_chunks(
                        materials=[m],
                        topic_name=subject.name,
                        subtopics=[]
                    )
                )

    source_headings = []
    for m in materials:
        if m.processed_doc and m.processed_doc.structured_headings:
            source_headings.extend(m.processed_doc.structured_headings or [])

    # Synthesize Structured Knowledge & All 3 Tiers
    gen_data = AIService.generate_summary(
        subject_name=subject.name,
        topic_name=topic_name,
        mode=req.mode,
        source_text="",
        source_headings=source_headings,
        retrieved_chunks=retrieved_chunks,
        unit_name=unit_name
    )

    all_tiers = gen_data.get("all_tiers", {})
    return_summary = None

    structured_payload = dict(gen_data.get("structured_data") or {})
    summary_classification = _classify_summary_provenance(structured_payload)
    ai_used = summary_classification == "AI_ENRICHED"
    structured_payload["_ai_status"] = "gemini_generated" if ai_used else "source_only_fallback"
    structured_payload["_cache_status"] = "generated"
    structured_payload["_source_classification"] = summary_classification

    if all_tiers:
        for t_mode in ["detailed", "exam_notes", "quick"]:
            t_data = all_tiers.get(t_mode)
            if not t_data:
                continue

            tier_cache_key = SummaryCacheService.compute_cache_key(
                subject_id=subject.id,
                topic_id=topic.id if topic else None,
                unit_name=topic.unit_name if topic else None,
                materials=materials,
                mode=t_mode,
                user_id=current_user.id,
            )
            tier_structured = dict(structured_payload)
            tier_structured["_cache_key"] = tier_cache_key

            existing_t = db.query(Summary).filter(
                Summary.user_id == current_user.id,
                Summary.subject_id == subject.id,
                Summary.topic_id == (topic.id if topic else None),
                Summary.mode == t_mode
            ).first()

            if existing_t:
                existing_t.title = t_data.get("title", f"{subject.name} Summary")
                existing_t.content_markdown = t_data.get("content_markdown", "")
                existing_t.key_definitions = t_data.get("key_definitions", [])
                existing_t.formulas = t_data.get("formulas", [])
                existing_t.source_references = t_data.get("source_references", [])
                existing_t.source_material_id = primary_material_id
                existing_t.source_classification = summary_classification
                existing_t.structured_data = tier_structured
                existing_t.created_at = utc_now_naive()
                db.add(existing_t)
                if t_mode == req.mode:
                    return_summary = existing_t
            else:
                new_s = Summary(
                    user_id=current_user.id,
                    subject_id=subject.id,
                    topic_id=topic.id if topic else None,
                    source_material_id=primary_material_id,
                    mode=t_mode,
                    title=t_data.get("title", f"{subject.name} Summary"),
                    content_markdown=t_data.get("content_markdown", ""),
                    key_definitions=t_data.get("key_definitions", []),
                    formulas=t_data.get("formulas", []),
                    source_references=t_data.get("source_references", []),
                    source_classification=summary_classification,
                    structured_data=tier_structured,
                    created_at=utc_now_naive()
                )
                db.add(new_s)
                if t_mode == req.mode:
                    return_summary = new_s

        db.flush()
        if return_summary:
            QuestionBankService.extract_questions_from_summary(db=db, summary=return_summary)
        db.commit()
        if return_summary:
            db.refresh(return_summary)
            return return_summary

    # Fallback if all_tiers was not present (with duplicate prevention + cache key)
    fallback_structured = dict(structured_payload)
    fallback_structured["_cache_key"] = cache_key

    existing_fb = db.query(Summary).filter(
        Summary.user_id == current_user.id,
        Summary.subject_id == subject.id,
        Summary.topic_id == (topic.id if topic else None),
        Summary.mode == req.mode,
    ).first()

    if existing_fb:
        existing_fb.title = gen_data.get("title", f"{subject.name} Summary")
        existing_fb.content_markdown = gen_data.get("content_markdown", "")
        existing_fb.key_definitions = gen_data.get("key_definitions", [])
        existing_fb.formulas = gen_data.get("formulas", [])
        existing_fb.source_references = gen_data.get("source_references", [])
        existing_fb.source_material_id = primary_material_id
        existing_fb.source_classification = summary_classification
        existing_fb.structured_data = fallback_structured
        existing_fb.created_at = utc_now_naive()
        summary = existing_fb
    else:
        summary = Summary(
            user_id=current_user.id,
            subject_id=subject.id,
            topic_id=topic.id if topic else None,
            source_material_id=primary_material_id,
            mode=req.mode,
            title=gen_data.get("title", f"{subject.name} Summary"),
            content_markdown=gen_data.get("content_markdown", ""),
            key_definitions=gen_data.get("key_definitions", []),
            formulas=gen_data.get("formulas", []),
            source_references=gen_data.get("source_references", []),
            source_classification=summary_classification,
            structured_data=fallback_structured,
            created_at=utc_now_naive()
        )
        db.add(summary)

    db.flush()
    QuestionBankService.extract_questions_from_summary(db=db, summary=summary)
    db.commit()
    db.refresh(summary)
    return summary

@router.get("/list", response_model=List[SummaryResponse])
def list_summaries(
    subject_id: Optional[int] = None,
    topic_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Summary).filter(Summary.user_id == current_user.id)
    if subject_id:
        query = query.filter(Summary.subject_id == subject_id)
    if topic_id:
        query = query.filter(Summary.topic_id == topic_id)
    return query.order_by(Summary.created_at.desc()).all()

@router.get("/{summary_id}", response_model=SummaryResponse)
def get_summary(
    summary_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    summary = db.query(Summary).filter(
        Summary.id == summary_id,
        Summary.user_id == current_user.id
    ).first()
    if not summary:
        raise HTTPException(status_code=404, detail="Summary not found.")
    return summary
