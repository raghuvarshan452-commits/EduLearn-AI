from datetime import datetime
import re
from typing import Literal, Optional
from pydantic import BaseModel, Field, field_validator

EducationLevelType = Literal["school_class_10", "college"]
_EMAIL_FORMAT_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


class UserCreate(BaseModel):
    email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=8, max_length=256)
    full_name: str = Field(..., min_length=1, max_length=120)
    daily_hours_weekday: Optional[float] = 3.0
    daily_hours_weekend: Optional[float] = 5.0
    preferred_session_duration_min: Optional[int] = 45
    break_duration_min: Optional[int] = 10
    target_exam_session: Optional[str] = "Final Semester 2026"
    education_level: Optional[EducationLevelType] = None

    @field_validator("email")
    @classmethod
    def validate_email_format(cls, v: str) -> str:
        cleaned = (v or "").strip().lower()
        if not _EMAIL_FORMAT_RE.match(cleaned):
            raise ValueError("Invalid email address format.")
        return cleaned

    @field_validator("password")
    @classmethod
    def validate_password_non_blank(cls, v: str) -> str:
        if not v or not v.strip():
            raise ValueError("Password cannot be blank or whitespace only.")
        return v

class UserLogin(BaseModel):
    email: str
    password: str

class EducationLevelUpdate(BaseModel):
    education_level: EducationLevelType

class UserUpdate(BaseModel):
    full_name: Optional[str] = None
    daily_hours_weekday: Optional[float] = None
    daily_hours_weekend: Optional[float] = None
    preferred_session_duration_min: Optional[int] = None
    break_duration_min: Optional[int] = None
    target_exam_session: Optional[str] = None
    is_onboarded: Optional[bool] = None
    education_level: Optional[EducationLevelType] = None

class UserResponse(BaseModel):
    id: int
    email: str
    full_name: str
    daily_hours_weekday: float
    daily_hours_weekend: float
    preferred_session_duration_min: Optional[int] = 45
    break_duration_min: Optional[int] = 10
    target_exam_session: str
    is_onboarded: bool
    education_level: Optional[str] = None
    education_level_configured_at: Optional[datetime] = None
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str
    user: UserResponse

class TokenData(BaseModel):
    user_id: Optional[str] = None
