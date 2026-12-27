import os
import shutil
from datetime import datetime
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limiter import enforce_ai_rate_limit
from app.core.security import get_current_user
from app.models.models import User, Subject, StudyMaterial, ProcessedDocument, Topic
from app.schemas.material import StudyMaterialResponse, TopicResponse
from app.schemas.material_verification import MaterialVerificationResult
from app.services.document_parser import DocumentParserService
from app.services.material_verification_service import MaterialVerificationService, file_sha256
from app.utils.file_security import (
    build_safe_upload_path,
    safe_remove_file,
    save_upload_file_with_limit,
    validate_uploaded_file_content,
)

ALLOWED_MATERIAL_EXTS = {"pdf", "docx", "doc", "pptx", "ppt", "txt", "md", "csv", "xlsx", "xls", "png", "jpg", "jpeg", "webp"}

router = APIRouter(prefix="/materials", tags=["Study Materials & Processing"])

@router.post("/verify", response_model=MaterialVerificationResult)
async def verify_study_material(
    subject_id: int = Form(...),
    unit_name: Optional[str] = Form(None),
    topic_name: Optional[str] = Form(None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subject = db.query(Subject).filter(
        Subject.id == subject_id,
        Subject.user_id == current_user.id
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")
    enforce_ai_rate_limit(current_user.id, "materials_verify")

    temp_path, safe_display_name, ext = build_safe_upload_path(
        upload_dir=settings.UPLOAD_DIR,
        prefix=f"temp_verify_{current_user.id}",
        original_filename=file.filename,
        allowed_exts=ALLOWED_MATERIAL_EXTS,
    )

    try:
        save_upload_file_with_limit(file, temp_path)
        validate_uploaded_file_content(temp_path, ext, file.content_type)

        sha256 = file_sha256(temp_path)

        result = MaterialVerificationService.verify(
            file_path=temp_path,
            ext=ext,
            file_name=safe_display_name,
            subject_name=subject.name,
            selected_unit=unit_name,
            selected_topic=topic_name,
            use_ai=True
        )

        token = MaterialVerificationService.issue_token(
            user_id=current_user.id,
            subject_id=subject.id,
            sha256=sha256,
            result=result
        )
        result.verification_token = token
        return result
    finally:
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass


@router.post("/upload", response_model=StudyMaterialResponse)
async def upload_study_material(
    subject_id: int = Form(...),
    file: UploadFile = File(...),
    verification_token: Optional[str] = Form(None),
    unit_name: Optional[str] = Form(None),
    confirmed_override: bool = Form(False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    subject = db.query(Subject).filter(
        Subject.id == subject_id,
        Subject.user_id == current_user.id
    ).first()
    if not subject:
        raise HTTPException(status_code=404, detail="Subject not found.")

    file_path, safe_display_name, ext = build_safe_upload_path(
        upload_dir=settings.UPLOAD_DIR,
        prefix=f"user_{current_user.id}_sub_{subject_id}",
        original_filename=file.filename,
        allowed_exts=ALLOWED_MATERIAL_EXTS,
    )
    file_size = save_upload_file_with_limit(file, file_path)
    validate_uploaded_file_content(file_path, ext, file.content_type)

    # Validate token if supplied
    if verification_token:
        sha256 = file_sha256(file_path)
        try:
            token_data = MaterialVerificationService.read_token(
                token=verification_token,
                user_id=current_user.id,
                subject_id=subject.id,
                sha256=sha256
            )
            if token_data.get("status") == "MISMATCH" and not confirmed_override:
                if os.path.exists(file_path):
                    os.remove(file_path)
                raise HTTPException(
                    status_code=400,
                    detail="Document mismatch detected. Explicit confirmation is required to proceed with this file."
                )
            if not unit_name and token_data.get("unit"):
                unit_name = token_data.get("unit")
        except ValueError as ve:
            if os.path.exists(file_path):
                os.remove(file_path)
            raise HTTPException(status_code=400, detail=str(ve))

    material = StudyMaterial(
        user_id=current_user.id,
        subject_id=subject.id,
        file_name=safe_display_name,
        file_type=ext,
        file_path=file_path,
        file_size=file_size,
        extracted_text_status="processing"
    )
    db.add(material)
    db.flush()

    # Process document
    try:
        raw_text, headings, page_count, confidence = DocumentParserService.extract_text_from_file(file_path, ext)
        detected_topics = DocumentParserService.extract_syllabus_hierarchy(raw_text, headings)

        processed_doc = ProcessedDocument(
            material_id=material.id,
            extracted_text=raw_text,
            structured_headings=headings,
            topics_detected=detected_topics,
            page_count=page_count,
            metadata_json={
                "source": safe_display_name,
                "type": ext,
                "confidence": confidence,
                "verified_unit": unit_name
            }
        )
        db.add(processed_doc)
        material.extracted_text_status = "completed"

        # Create detected topics in database if new or enrich existing topics
        for t_info in detected_topics:
            t_unit = t_info.get("unit_name")
            if not t_unit or t_unit == "Unit 1: Core Concepts":
                if unit_name:
                    t_unit = unit_name
                else:
                    t_unit = "Unit 1: Core Concepts"

            existing_t = db.query(Topic).filter(
                Topic.user_id == current_user.id,
                Topic.subject_id == subject.id,
                Topic.name == t_info["name"]
            ).first()
            if not existing_t:
                new_t = Topic(
                    user_id=current_user.id,
                    subject_id=subject.id,
                    unit_name=t_unit,
                    name=t_info["name"],
                    description=f"Source page {t_info.get('source_page', 1)}",
                    subtopics=t_info.get("subtopics", []),
                    estimated_hours=t_info.get("estimated_hours", 2.0),
                    difficulty_rating=t_info.get("difficulty_rating", 3),
                    current_mastery_pct=None,
                    status="Not Assessed"
                )
                db.add(new_t)
            else:
                if t_unit and not existing_t.unit_name:
                    existing_t.unit_name = t_unit
                if t_info.get("subtopics"):
                    merged = list(set((existing_t.subtopics or []) + t_info["subtopics"]))
                    existing_t.subtopics = merged

        db.commit()
        db.refresh(material)
    except Exception:
        material.extracted_text_status = "failed"
        db.commit()
        safe_remove_file(file_path)
        raise HTTPException(
            status_code=500,
            detail="Failed to process the uploaded document. Please ensure the file is uncorrupted and try again.",
        )

    return material

@router.get("/list", response_model=List[StudyMaterialResponse])
def list_materials(
    subject_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(StudyMaterial).filter(StudyMaterial.user_id == current_user.id)
    if subject_id:
        query = query.filter(StudyMaterial.subject_id == subject_id)
    return query.order_by(StudyMaterial.upload_date.desc()).all()

@router.get("/topics", response_model=List[TopicResponse])
def list_topics(
    subject_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    query = db.query(Topic).filter(Topic.user_id == current_user.id)
    if subject_id:
        query = query.filter(Topic.subject_id == subject_id)
    return query.all()


@router.delete("/{material_id}")
def delete_material(
    material_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Safely delete a student-owned uploaded StudyMaterial and its 1:1 ProcessedDocument
    WITHOUT cascade-deleting extracted Topics, Summaries, Flashcards, Quizzes, or StudyTasks.
    Physical file is removed ONLY if strictly contained within UPLOAD_DIR and unreferenced
    by any other StudyMaterial row.
    """
    from pathlib import Path

    material = db.query(StudyMaterial).filter(
        StudyMaterial.id == material_id,
        StudyMaterial.user_id == current_user.id,
    ).first()
    if not material:
        raise HTTPException(status_code=404, detail="Study material not found.")

    subject_id = material.subject_id
    file_path = material.file_path
    preserved_topics = db.query(Topic).filter(
        Topic.user_id == current_user.id,
        Topic.subject_id == subject_id,
    ).count()

    # Check if any other material row references this exact path before removing file
    other_ref_count = 0
    if file_path:
        other_ref_count = db.query(StudyMaterial).filter(
            StudyMaterial.file_path == file_path,
            StudyMaterial.id != material.id,
        ).count()

    db.delete(material)
    db.commit()

    file_removed = False
    if file_path and other_ref_count == 0:
        try:
            upload_root = Path(settings.UPLOAD_DIR).resolve()
            target = Path(file_path).resolve()
            if target.is_relative_to(upload_root) and target.is_file():
                safe_remove_file(str(target))
                file_removed = not target.exists()
        except Exception:
            file_removed = False

    return {
        "deleted_material_id": material_id,
        "file_removed": file_removed,
        "preserved_topics_count": preserved_topics,
        "message": "Study material deleted. Extracted topics, summaries, flashcards, quizzes, and study history were preserved.",
    }
