"""
FastAPI Router for EduLearn AI — YouTube Learning Studio.
"""
from concurrent.futures import ThreadPoolExecutor
import logging
import os
import shutil
from app.core.time_utils import utc_now_naive
from typing import List, Optional, Tuple
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)

from app.core.config import settings
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import User, Subject, Topic, Flashcard, Quiz, QuizQuestion, YouTubeStudyRecord
from app.schemas.flashcard import FlashcardResponse
from app.schemas.quiz import QuizSchemaResponse
from app.youtube_learning.schemas import (
    YouTubeURLRequest,
    YouTubeAnalyzeRequest,
    YouTubeAssociationUpdate,
    YouTubeValidateResponse,
    YouTubeStudyResponse,
    YouTubeStudyListItem,
    VideoMetadata,
    YouTubeAskRequest,
    YouTubeAskResponse,
    YouTubeFlashcardGenerateRequest,
    YouTubeQuizGenerateRequest,
)
from app.youtube_learning.video_service import extract_video_id, fetch_video_metadata
from app.youtube_learning.transcript_service import (
    retrieve_youtube_transcript,
    process_uploaded_media,
    SUPPORTED_TEXT_EXTS,
    SUPPORTED_AUDIO_VIDEO_EXTS,
    MAX_MEDIA_SIZE_BYTES,
)
from app.youtube_learning.transcript_cleaner import segments_to_plain_text
from app.youtube_learning.chunking_service import chunk_transcript_segments
from app.youtube_learning.summary_service import generate_lecture_smart_notes
from app.youtube_learning.question_generation_service import generate_exam_questions
from app.youtube_learning.validation_service import validate_youtube_study_output
from app.youtube_learning.knowledge_map_service import generate_lecture_knowledge_map
from app.youtube_learning.doubt_service import answer_lecture_doubt
from app.youtube_learning.flashcard_quiz_service import (
    generate_youtube_flashcard_items,
    generate_youtube_quiz_items,
)

router = APIRouter(prefix="/youtube", tags=["YouTube Learning Studio"])


def _generate_exam_and_knowledge_map_safely(
    metadata: VideoMetadata,
    smart_notes: dict,
    plain_transcript: str,
    segments: list,
) -> Tuple[dict, dict]:
    """
    Run the two independent post-notes stages (exam questions + knowledge map)
    with controlled concurrency (max_workers=2) and partial-failure isolation so
    an error in one stage never corrupts or blocks saving the lecture record.
    """
    from app.youtube_learning.question_generation_service import _deterministic_exam_questions

    def _safe_questions() -> dict:
        try:
            return generate_exam_questions(metadata, smart_notes, plain_transcript)
        except Exception as exc:
            logger.warning("[YouTubeStudio] Exam question generation failed (%s); using grounded fallback.", type(exc).__name__)
            return _deterministic_exam_questions(metadata, smart_notes, len((plain_transcript or "").split()))

    def _safe_kmap() -> dict:
        try:
            return generate_lecture_knowledge_map(metadata.title, smart_notes, segments)
        except Exception as exc:
            logger.warning("[YouTubeStudio] Knowledge map generation failed (%s); using minimal grounded fallback.", type(exc).__name__)
            concepts = (smart_notes or {}).get("core_concepts") or []
            return {
                "root": (smart_notes or {}).get("subject_area") or metadata.title,
                "topics": [
                    {
                        "id": f"topic-{idx}",
                        "title": c.get("title") or f"Concept {idx}",
                        "summary": (c.get("explanation") or "")[:200],
                        "timestamp": c.get("timestamp"),
                        "start_seconds": c.get("start_seconds"),
                        "subtopics": [],
                    }
                    for idx, c in enumerate(concepts[:6], 1)
                ],
            }

    with ThreadPoolExecutor(max_workers=2) as pool:
        f_qs = pool.submit(_safe_questions)
        f_km = pool.submit(_safe_kmap)
        exam_questions = f_qs.result()
        knowledge_map = f_km.result()

    return exam_questions, knowledge_map


def _validate_owned_subject_and_topic(
    db: Session,
    user_id: int,
    requested_subject_id: Optional[int],
    requested_topic_id: Optional[int],
) -> Tuple[Optional[int], Optional[int]]:
    """
    Strictly validate ownership of explicitly requested subject_id and topic_id.
    Raises HTTP 404 if either resource does not belong to user_id or topic does
    not belong to the requested subject.
    """
    valid_subject_id = None
    valid_topic_id = None

    if requested_subject_id is not None:
        sub = db.query(Subject).filter(
            Subject.id == requested_subject_id,
            Subject.user_id == user_id,
        ).first()
        if not sub:
            raise HTTPException(status_code=404, detail="Subject not found.")
        valid_subject_id = sub.id

    if requested_topic_id is not None:
        q = db.query(Topic).filter(
            Topic.id == requested_topic_id,
            Topic.user_id == user_id,
        )
        if valid_subject_id is not None:
            q = q.filter(Topic.subject_id == valid_subject_id)
        topic = q.first()
        if not topic:
            raise HTTPException(status_code=404, detail="Topic not found for this subject.")
        valid_topic_id = topic.id
        if valid_subject_id is None:
            valid_subject_id = topic.subject_id

    return valid_subject_id, valid_topic_id


def _resolve_topic_id_conservatively(
    db: Session,
    user_id: int,
    subject_id: Optional[int],
    requested_topic_id: Optional[int] = None,
    record: Optional[YouTubeStudyRecord] = None,
    title: str = "",
    smart_notes: Optional[dict] = None,
) -> Optional[int]:
    """
    Associate a topic ONLY when explicitly requested (and owned) or when an
    existing student topic clearly matches the lecture title/concepts.
    Never assigns an arbitrary topic; returns None when uncertain.
    """
    if requested_topic_id is not None:
        _, valid_tid = _validate_owned_subject_and_topic(db, user_id, subject_id, requested_topic_id)
        return valid_tid
    if record and record.topic_id:
        # Verify the stored topic still belongs to the resolved subject
        t = db.query(Topic).filter(
            Topic.id == record.topic_id,
            Topic.user_id == user_id,
        ).first()
        if t and (subject_id is None or t.subject_id == subject_id):
            return t.id
    if not subject_id:
        return None

    subject_topics = db.query(Topic).filter(
        Topic.user_id == user_id,
        Topic.subject_id == subject_id,
    ).all()
    if not subject_topics:
        return None

    haystack_parts = [(title or "").lower()]
    for c in (smart_notes or {}).get("core_concepts") or []:
        if isinstance(c, dict) and c.get("title"):
            haystack_parts.append(str(c["title"]).lower())
    haystack = " ".join(haystack_parts)

    matches = [
        t for t in subject_topics
        if t.name and len(t.name.strip()) >= 4 and t.name.strip().lower() in haystack
    ]
    if len(matches) == 1:
        return matches[0].id
    # If multiple topics match, pick the longest unambiguous name match in the title itself
    title_low = (title or "").lower()
    title_matches = [t for t in matches if t.name.strip().lower() in title_low]
    if len(title_matches) == 1:
        return title_matches[0].id
    return None


def _resolve_subject_id(
    db: Session,
    user_id: int,
    requested_subject_id: Optional[int] = None,
    record: Optional[YouTubeStudyRecord] = None,
    smart_notes: Optional[dict] = None,
) -> int:
    """Resolves a valid Subject.id for linking YouTube flashcards and quizzes."""
    if requested_subject_id is not None:
        sub = db.query(Subject).filter(Subject.id == requested_subject_id, Subject.user_id == user_id).first()
        if not sub:
            raise HTTPException(status_code=404, detail="Subject not found.")
        return sub.id
    if record and record.subject_id:
        return record.subject_id

    user_subjects = db.query(Subject).filter(Subject.user_id == user_id).all()
    area = ((smart_notes or {}).get("subject_area") or "").lower()
    if area and user_subjects:
        for s in user_subjects:
            if s.name.lower() in area or area in s.name.lower():
                return s.id
    if user_subjects:
        return user_subjects[0].id

    fallback = Subject(user_id=user_id, name="YouTube Lectures", color="#6E8359")
    db.add(fallback)
    db.flush()
    return fallback.id


@router.post("/validate", response_model=YouTubeValidateResponse)
def validate_youtube_url(
    req: YouTubeURLRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    video_id, normalized, err = extract_video_id(req.url)
    if not video_id:
        return YouTubeValidateResponse(valid=False, message=err)

    existing = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.user_id == current_user.id,
        YouTubeStudyRecord.video_id == video_id,
        YouTubeStudyRecord.status == "completed",
    ).first()

    return YouTubeValidateResponse(
        valid=True,
        video_id=video_id,
        normalized_url=normalized,
        already_processed=bool(existing),
        existing_record_id=existing.id if existing else None,
        message=(
            "This lecture has already been processed and saved to your studio."
            if existing
            else "Valid YouTube lecture URL."
        ),
    )


@router.post("/analyze", response_model=YouTubeStudyResponse)
def analyze_youtube_video(
    req: YouTubeAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    video_id, normalized, err = extract_video_id(req.url)
    if not video_id or not normalized:
        raise HTTPException(status_code=400, detail=err)

    # Validate explicit subject/topic ownership up front before calling AI
    req_sub_id, req_top_id = _validate_owned_subject_and_topic(
        db, current_user.id, req.subject_id, req.topic_id
    )

    # Return saved result if already processed unless force_regenerate is explicitly requested
    existing = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.user_id == current_user.id,
        YouTubeStudyRecord.video_id == video_id,
        YouTubeStudyRecord.status == "completed",
    ).first()
    if existing and not req.force_regenerate:
        return existing

    from app.core.rate_limiter import enforce_ai_rate_limit
    enforce_ai_rate_limit(current_user.id, "youtube_analyze")

    # 1. Fetch authentic metadata
    metadata = fetch_video_metadata(video_id, normalized)

    # 2. Retrieve & clean transcript
    segments, lang, duration_sec, t_err = retrieve_youtube_transcript(video_id)
    if t_err or not segments:
        raise HTTPException(status_code=422, detail=t_err or "Transcript unavailable for this video.")

    if duration_sec and not metadata.duration_seconds:
        metadata.duration_seconds = duration_sec

    # 3. Chunk transcript & synthesize notes, then run independent exam questions + knowledge map concurrently
    chunks = chunk_transcript_segments(segments)
    plain_transcript = segments_to_plain_text(segments)
    smart_notes = generate_lecture_smart_notes(metadata, chunks, segments)
    exam_questions, knowledge_map = _generate_exam_and_knowledge_map_safely(
        metadata, smart_notes, plain_transcript, segments
    )
    smart_notes, exam_questions, _warnings = validate_youtube_study_output(smart_notes, exam_questions, segments)
    resolved_subject_id = _resolve_subject_id(db, current_user.id, req_sub_id, existing, smart_notes)
    resolved_topic_id = _resolve_topic_id_conservatively(
        db, current_user.id, resolved_subject_id, req_top_id, existing, metadata.title, smart_notes
    )

    if existing and req.force_regenerate:
        existing.title = metadata.title
        existing.channel_name = metadata.channel_name
        existing.duration_seconds = metadata.duration_seconds
        existing.thumbnail_url = metadata.thumbnail_url
        existing.transcript_language = lang
        existing.transcript_segments = segments
        existing.transcript_text = plain_transcript
        existing.smart_notes = smart_notes
        existing.exam_questions = exam_questions
        existing.knowledge_map = knowledge_map
        existing.subject_id = resolved_subject_id
        existing.topic_id = resolved_topic_id
        existing.created_at = utc_now_naive()
        db.commit()
        db.refresh(existing)
        return existing

    record = YouTubeStudyRecord(
        user_id=current_user.id,
        video_id=video_id,
        video_url=normalized,
        title=metadata.title,
        channel_name=metadata.channel_name,
        duration_seconds=metadata.duration_seconds,
        thumbnail_url=metadata.thumbnail_url,
        source_type="youtube_transcript",
        transcript_language=lang,
        transcript_segments=segments,
        transcript_text=plain_transcript,
        smart_notes=smart_notes,
        exam_questions=exam_questions,
        knowledge_map=knowledge_map,
        subject_id=resolved_subject_id,
        topic_id=resolved_topic_id,
        status="completed",
    )
    db.add(record)
    db.commit()
    db.refresh(record)
    return record


@router.post("/upload-media", response_model=YouTubeStudyResponse)
async def upload_lecture_media_fallback(
    file: UploadFile = File(...),
    title: Optional[str] = Form(None),
    youtube_url: Optional[str] = Form(None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Fallback endpoint when a YouTube video has disabled/unavailable captions."""
    from app.core.rate_limiter import enforce_ai_rate_limit
    enforce_ai_rate_limit(current_user.id, "youtube_upload_media")
    from app.utils.file_security import build_safe_upload_path, save_upload_file_with_limit

    allowed = SUPPORTED_TEXT_EXTS | SUPPORTED_AUDIO_VIDEO_EXTS
    temp_path, filename, ext = build_safe_upload_path(
        upload_dir=settings.UPLOAD_DIR,
        prefix=f"temp_yt_{current_user.id}",
        original_filename=file.filename or "lecture_transcript.txt",
        allowed_exts=allowed,
    )

    video_id = "uploaded"
    normalized_url = ""
    thumbnail_url = None
    channel_name = "Uploaded Lecture Media"

    if youtube_url and youtube_url.strip():
        vid, norm, _ = extract_video_id(youtube_url.strip())
        if vid and norm:
            video_id = vid
            normalized_url = norm
            meta = fetch_video_metadata(vid, norm)
            title = title or meta.title
            thumbnail_url = meta.thumbnail_url
            channel_name = meta.channel_name or channel_name

    try:
        save_upload_file_with_limit(file, temp_path, max_bytes=MAX_MEDIA_SIZE_BYTES)

        segments, lang, err = process_uploaded_media(temp_path, ext)
        if err or not segments:
            raise HTTPException(status_code=422, detail=err or "Could not extract lecture transcript from file.")

        lecture_title = (title or filename.rsplit(".", 1)[0]).strip()
        duration_sec = int(segments[-1]["start"] + segments[-1].get("duration", 0)) if segments else None
        metadata = VideoMetadata(
            video_id=video_id,
            video_url=normalized_url or f"uploaded://{filename}",
            title=lecture_title,
            channel_name=channel_name,
            duration_seconds=duration_sec,
            thumbnail_url=thumbnail_url,
        )

        chunks = chunk_transcript_segments(segments)
        plain_transcript = segments_to_plain_text(segments)
        smart_notes = generate_lecture_smart_notes(metadata, chunks, segments)
        exam_questions, knowledge_map = _generate_exam_and_knowledge_map_safely(
            metadata, smart_notes, plain_transcript, segments
        )
        smart_notes, exam_questions, _ = validate_youtube_study_output(smart_notes, exam_questions, segments)

        record = YouTubeStudyRecord(
            user_id=current_user.id,
            video_id=video_id,
            video_url=metadata.video_url,
            title=metadata.title,
            channel_name=metadata.channel_name,
            duration_seconds=duration_sec,
            thumbnail_url=thumbnail_url,
            source_type="uploaded_media",
            transcript_language=lang,
            transcript_segments=segments,
            transcript_text=plain_transcript,
            smart_notes=smart_notes,
            exam_questions=exam_questions,
            knowledge_map=knowledge_map,
            subject_id=_resolve_subject_id(db, current_user.id, None, None, smart_notes),
            status="completed",
        )
        db.add(record)
        db.commit()
        db.refresh(record)
        return record
    finally:
        from app.utils.file_security import safe_remove_file
        safe_remove_file(temp_path)


@router.get("/list", response_model=List[YouTubeStudyListItem])
def list_processed_videos(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return (
        db.query(YouTubeStudyRecord)
        .filter(YouTubeStudyRecord.user_id == current_user.id)
        .order_by(YouTubeStudyRecord.created_at.desc())
        .all()
    )


@router.get("/{record_id}", response_model=YouTubeStudyResponse)
def get_processed_video(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")
    # Read-only GET: never mutate DB during GET requests
    if not rec.knowledge_map:
        resp = YouTubeStudyResponse.model_validate(rec)
        resp.knowledge_map = {"root": (rec.smart_notes or {}).get("subject_area") or rec.title, "topics": []}
        return resp
    return rec


@router.put("/{record_id}/association", response_model=YouTubeStudyResponse)
def update_youtube_association(
    record_id: int,
    payload: YouTubeAssociationUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Explicitly associate (or unassign) a YouTubeStudyRecord with an owned Subject and/or Topic."""
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")

    valid_sub_id, valid_top_id = _validate_owned_subject_and_topic(
        db, current_user.id, payload.subject_id, payload.topic_id
    )
    rec.subject_id = valid_sub_id
    rec.topic_id = valid_top_id
    db.commit()
    db.refresh(rec)
    return rec


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_processed_video(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Delete a student-owned YouTubeStudyRecord WITHOUT deleting generated
    Flashcards, FlashcardReviews, Quizzes, or QuizAttempts so learning history
    and analytics remain intact.
    """
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")

    db.delete(rec)
    db.commit()


@router.post("/{record_id}/ask", response_model=YouTubeAskResponse)
def ask_your_lecture(
    record_id: int,
    req: YouTubeAskRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")

    from app.core.rate_limiter import enforce_ai_rate_limit
    enforce_ai_rate_limit(current_user.id, "youtube_ask")

    result = answer_lecture_doubt(
        title=rec.title,
        question=req.question,
        smart_notes=rec.smart_notes or {},
        segments=rec.transcript_segments or [],
        mode=req.mode,
        history=req.history,
    )
    return YouTubeAskResponse(**result)


@router.get("/{record_id}/flashcards", response_model=List[FlashcardResponse])
def list_youtube_flashcards(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")

    return db.query(Flashcard).filter(
        Flashcard.user_id == current_user.id,
        Flashcard.source_type == "youtube",
        Flashcard.source_video_id == rec.video_id,
    ).order_by(Flashcard.id.asc()).all()


@router.post("/{record_id}/flashcards", response_model=List[FlashcardResponse])
def generate_youtube_flashcards(
    record_id: int,
    req: YouTubeFlashcardGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")

    existing = db.query(Flashcard).filter(
        Flashcard.user_id == current_user.id,
        Flashcard.source_type == "youtube",
        Flashcard.source_video_id == rec.video_id,
    ).all()

    if existing and not req.regenerate and not req.topic_filter:
        return existing

    from app.core.rate_limiter import enforce_ai_rate_limit
    enforce_ai_rate_limit(current_user.id, "youtube_flashcards")

    valid_sub_id, valid_top_id = _validate_owned_subject_and_topic(
        db, current_user.id, req.subject_id, req.topic_id
    )
    subject_id = _resolve_subject_id(db, current_user.id, valid_sub_id, rec, rec.smart_notes)
    topic_id = _resolve_topic_id_conservatively(
        db, current_user.id, subject_id, valid_top_id, rec, rec.title, rec.smart_notes
    )
    if req.regenerate and existing:
        from app.models.models import FlashcardReview
        old_ids = [c.id for c in existing]
        db.query(FlashcardReview).filter(
            FlashcardReview.user_id == current_user.id,
            FlashcardReview.flashcard_id.in_(old_ids),
        ).update({FlashcardReview.flashcard_id: None}, synchronize_session=False)
        for old_card in existing:
            db.delete(old_card)
        db.flush()

    items = generate_youtube_flashcard_items(
        title=rec.title,
        smart_notes=rec.smart_notes or {},
        segments=rec.transcript_segments or [],
        count=max(3, min(20, req.count)),
        difficulty=req.difficulty,
        topic_filter=req.topic_filter,
    )
    if not items:
        raise HTTPException(
            status_code=422,
            detail="Could not extract enough concepts from this lecture to build flashcards.",
        )

    created: List[Flashcard] = []
    for item in items:
        card = Flashcard(
            user_id=current_user.id,
            subject_id=subject_id,
            topic_id=topic_id,
            question=item["question"],
            answer=item["answer"],
            card_type=item.get("card_type", "qa"),
            cognitive_level=item.get("cognitive_level", "understanding"),
            difficulty=item.get("difficulty", req.difficulty),
            source_reference=f"YouTube: {rec.title}" + (f" ({item['timestamp_label']})" if item.get("timestamp_label") else ""),
            source_type="youtube",
            source_video_id=rec.video_id,
            source_video_url=rec.video_url,
            timestamp_start=item.get("timestamp_start"),
            timestamp_label=item.get("timestamp_label"),
        )
        db.add(card)
        created.append(card)

    db.commit()
    for c in created:
        db.refresh(c)
    return created


@router.get("/{record_id}/quizzes", response_model=List[QuizSchemaResponse])
def list_youtube_quizzes(
    record_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")

    return db.query(Quiz).filter(
        Quiz.user_id == current_user.id,
        Quiz.source_type == "youtube",
        Quiz.source_video_id == rec.video_id,
    ).order_by(Quiz.created_at.desc()).all()


@router.post("/{record_id}/quiz", response_model=QuizSchemaResponse)
def generate_youtube_quiz(
    record_id: int,
    req: YouTubeQuizGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    from app.core.rate_limiter import enforce_ai_rate_limit
    enforce_ai_rate_limit(current_user.id, "youtube_quiz")
    rec = db.query(YouTubeStudyRecord).filter(
        YouTubeStudyRecord.id == record_id,
        YouTubeStudyRecord.user_id == current_user.id,
    ).first()
    if not rec:
        raise HTTPException(status_code=404, detail="YouTube study record not found.")

    valid_sub_id, valid_top_id = _validate_owned_subject_and_topic(
        db, current_user.id, req.subject_id, req.topic_id
    )
    subject_id = _resolve_subject_id(db, current_user.id, valid_sub_id, rec, rec.smart_notes)
    topic_id = _resolve_topic_id_conservatively(
        db, current_user.id, subject_id, valid_top_id, rec, rec.title, rec.smart_notes
    )
    target_num = max(3, min(15, req.num_questions))

    # Prevent duplicate unattempted quizzes when processed repeatedly unless regenerate=True
    if not req.regenerate and not req.selected_topics:
        existing_quiz = db.query(Quiz).filter(
            Quiz.user_id == current_user.id,
            Quiz.source_type == "youtube",
            Quiz.source_video_id == rec.video_id,
            Quiz.subject_id == subject_id,
            Quiz.topic_id == topic_id,
            Quiz.difficulty == req.difficulty,
        ).order_by(Quiz.created_at.desc()).first()
        if existing_quiz and not existing_quiz.attempts and existing_quiz.questions:
            return existing_quiz

    questions = generate_youtube_quiz_items(
        title=rec.title,
        smart_notes=rec.smart_notes or {},
        segments=rec.transcript_segments or [],
        selected_topics=req.selected_topics or None,
        num_questions=target_num,
        difficulty=req.difficulty,
        question_format=req.question_format,
    )
    if not questions:
        raise HTTPException(
            status_code=422,
            detail="Could not generate valid assessment questions from this lecture.",
        )

    scope_desc = ", ".join(req.selected_topics) if req.selected_topics else "Full Lecture"
    quiz = Quiz(
        user_id=current_user.id,
        subject_id=subject_id,
        topic_id=topic_id,
        title=f"{rec.title[:160]} — {scope_desc[:60]}",
        description=f"YouTube Lecture Assessment ({req.difficulty}, {scope_desc})",
        difficulty=req.difficulty,
        total_questions=len(questions),
        time_limit_minutes=max(5, len(questions) * 2),
        source_type="youtube",
        source_video_id=rec.video_id,
        source_video_url=rec.video_url,
    )
    db.add(quiz)
    db.flush()

    for q_data in questions:
        qq = QuizQuestion(
            quiz_id=quiz.id,
            question_text=q_data["question_text"],
            question_type=q_data.get("question_type", "mcq"),
            options=q_data["options"],
            correct_answer=q_data["correct_answer"],
            explanation=q_data["explanation"],
            cognitive_level=q_data.get("cognitive_level", "understanding"),
            difficulty=q_data.get("difficulty", req.difficulty),
            topic_name=q_data.get("topic_name"),
            source_reference=q_data.get("source_reference") or f"YouTube: {rec.title}",
            timestamp_start=q_data.get("timestamp_start"),
            timestamp_label=q_data.get("timestamp_label"),
        )
        db.add(qq)

    db.commit()
    return db.query(Quiz).filter(Quiz.id == quiz.id).first()

