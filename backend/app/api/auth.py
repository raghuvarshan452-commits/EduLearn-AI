from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.core.config import settings
from app.core.database import get_db
from app.core.rate_limiter import enforce_auth_rate_limit
from app.core.security import verify_password, get_password_hash, create_access_token, get_current_user
from app.core.time_utils import utc_now_naive
from app.models.models import User
from app.schemas.auth import (
    EducationLevelUpdate,
    Token,
    UserCreate,
    UserLogin,
    UserResponse,
    UserUpdate,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])

@router.post("/register", response_model=Token, dependencies=[Depends(enforce_auth_rate_limit)])
def register(user_in: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == user_in.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A user with this email already exists."
        )
    now = utc_now_naive()
    user = User(
        email=user_in.email,
        hashed_password=get_password_hash(user_in.password),
        full_name=user_in.full_name,
        daily_hours_weekday=user_in.daily_hours_weekday or 3.0,
        daily_hours_weekend=user_in.daily_hours_weekend or 5.0,
        target_exam_session=user_in.target_exam_session or "Final Semester 2026",
        is_onboarded=False,
        education_level=user_in.education_level,
        education_level_configured_at=now if user_in.education_level else None,
    )
    db.add(user)
    db.commit()
    db.refresh(user)

    token = create_access_token(user.id)
    return Token(access_token=token, token_type="bearer", user=UserResponse.from_orm(user))

@router.post("/login", response_model=Token, dependencies=[Depends(enforce_auth_rate_limit)])
def login(credentials: UserLogin, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.email == credentials.email).first()
    if not user or not verify_password(credentials.password, user.hashed_password):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect email or password."
        )
    token = create_access_token(user.id)
    return Token(access_token=token, token_type="bearer", user=UserResponse.from_orm(user))

@router.get("/me", response_model=UserResponse)
def get_current_user_profile(current_user: User = Depends(get_current_user)):
    return UserResponse.from_orm(current_user)

@router.put("/me", response_model=UserResponse)
def update_profile(
    user_update: UserUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    if user_update.full_name is not None:
        current_user.full_name = user_update.full_name
    if user_update.daily_hours_weekday is not None:
        current_user.daily_hours_weekday = user_update.daily_hours_weekday
    if user_update.daily_hours_weekend is not None:
        current_user.daily_hours_weekend = user_update.daily_hours_weekend
    if user_update.preferred_session_duration_min is not None:
        current_user.preferred_session_duration_min = user_update.preferred_session_duration_min
    if user_update.break_duration_min is not None:
        current_user.break_duration_min = user_update.break_duration_min
    if user_update.target_exam_session is not None:
        current_user.target_exam_session = user_update.target_exam_session
    if user_update.is_onboarded is not None:
        current_user.is_onboarded = user_update.is_onboarded
    if user_update.education_level is not None:
        current_user.education_level = user_update.education_level
        current_user.education_level_configured_at = utc_now_naive()

    db.commit()
    db.refresh(current_user)
    return UserResponse.from_orm(current_user)


@router.put("/education-level", response_model=UserResponse)
def update_education_level(
    payload: EducationLevelUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Persistently configure or switch the authenticated user's education level
    ('school_class_10' or 'college') without deleting or overwriting any existing
    College Mode or School Mode academic progress.
    """
    current_user.education_level = payload.education_level
    current_user.education_level_configured_at = utc_now_naive()
    db.commit()
    db.refresh(current_user)
    return UserResponse.from_orm(current_user)
