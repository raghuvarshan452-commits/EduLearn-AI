"""
Schemas for AI-Powered Study Material Verification.
"""
from enum import Enum
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator


class VerificationStatus(str, Enum):
    MATCH = "MATCH"
    MISMATCH = "MISMATCH"
    UNCERTAIN = "UNCERTAIN"


class FilenameSignals(BaseModel):
    """Supporting (never decisive) signals parsed from the uploaded filename."""
    units: List[int] = []
    chapters: List[int] = []
    subject_hint: bool = False          # filename mentions selected subject name / acronym
    is_full_syllabus_hint: bool = False  # e.g. "complete", "syllabus", "all_units"


class ContentSignals(BaseModel):
    """Deterministic evidence extracted from the document text itself."""
    word_count: int = 0
    units: List[int] = []                # units declared by headings in the content
    chapters: List[int] = []
    headings: List[str] = []
    subject_mentioned: Optional[bool] = None
    is_full_syllabus: bool = False
    extraction_issue: Optional[str] = None  # empty / scanned / encrypted / corrupted / unsupported


class AIClassification(BaseModel):
    """Validated structure of the Gemini classification response."""
    detected_subject: Optional[str] = None
    subject_matches_selection: Optional[bool] = None
    detected_units: List[int] = []
    unit_evidence: List[str] = []
    detected_topics: List[str] = []
    evidence_sufficient: bool = False
    confidence: float = 0.0
    explanation: str = ""

    @field_validator("confidence")
    @classmethod
    def clamp_conf(cls, v: float) -> float:
        try:
            return max(0.0, min(1.0, float(v)))
        except Exception:
            return 0.0

    @field_validator("detected_units", mode="before")
    @classmethod
    def coerce_units(cls, v):
        out = []
        for item in v or []:
            try:
                n = int(str(item).strip().lower().replace("unit", "").strip())
                if 0 < n < 50:
                    out.append(n)
            except Exception:
                continue
        return sorted(set(out))


class MaterialVerificationResult(BaseModel):
    verification_status: VerificationStatus
    selected_subject: str
    selected_unit: Optional[str] = None
    selected_topic: Optional[str] = None
    detected_subject: Optional[str] = None
    detected_unit: Optional[str] = None
    detected_units: List[int] = []
    detected_topics: List[str] = []
    filename_match: Optional[bool] = None
    content_match: Optional[bool] = None
    covers_multiple_units: bool = False
    confidence: float = Field(0.0, description="Heuristic evidence estimate, not a calibrated probability")
    explanation: str
    reasons: List[str] = []
    analysis_method: str = "content_heuristics"  # "ai+content" | "content_heuristics"
    file_name: str
    verification_token: Optional[str] = None

