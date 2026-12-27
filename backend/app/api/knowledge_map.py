"""
Read-Only, User-Scoped Knowledge Map API Router (Phase 2E.4).

Strictly authenticated, strictly read-only (zero DB mutations, zero Gemini calls),
built directly from actual stored student learning records.
"""
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.models import User
from app.services.knowledge_map_service import (
    build_student_knowledge_map,
    get_topic_knowledge_detail,
)

router = APIRouter(prefix="/knowledge-map", tags=["Knowledge Map"])


@router.get("")
def get_knowledge_map(
    subject_id: Optional[int] = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return the authenticated student's data-grounded Knowledge Map."""
    data = build_student_knowledge_map(user=current_user, db=db, subject_id=subject_id)
    if data is None:
        raise HTTPException(status_code=404, detail="Subject not found.")
    return data


@router.get("/topics/{topic_id}")
def get_knowledge_map_topic_detail(
    topic_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Return detailed progress, resources, and verified vs AI-suggested relationships for one topic."""
    detail = get_topic_knowledge_detail(user=current_user, topic_id=topic_id, db=db)
    if detail is None:
        raise HTTPException(status_code=404, detail="Topic not found.")
    return detail
