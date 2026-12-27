"""
Configuration for the independent Tamil Nadu Class 10 Corpus Processing Engine.
Read-only access to the source dataset; all outputs stored under corpus_engine/data/.
"""
import os
import re
from pathlib import Path

ENGINE_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = Path(os.getenv("CORPUS_DATA_DIR", str(ENGINE_ROOT / "data")))

INVENTORY_DIR = DATA_DIR / "inventory"
EXTRACTED_TEXT_DIR = DATA_DIR / "extracted_text"
QUESTIONS_DIR = DATA_DIR / "questions"
ANSWERS_DIR = DATA_DIR / "answers"
REPORTS_DIR = DATA_DIR / "reports"
DATABASE_DIR = DATA_DIR / "database"
DEFAULT_DB_PATH = DATABASE_DIR / "tn_class10_corpus.db"

DEFAULT_DATASET_ROOT = Path(os.getenv("CORPUS_DATASET_ROOT", r"C:\Users\raghu\Downloads\10th"))
DEFAULT_AUDIT_MANIFEST = Path(
    os.getenv("CORPUS_AUDIT_MANIFEST", r"C:\Users\raghu\.gemini\antigravity\scratch\edulearn_audit\DATASET_MANIFEST.csv")
)

# Verification & processing statuses
STATUS_PENDING = "PENDING"
STATUS_AUTO_VERIFIED = "AUTO_VERIFIED"
STATUS_NEEDS_REVIEW = "NEEDS_REVIEW"
STATUS_OCR_REQUIRED = "OCR_REQUIRED"
STATUS_EXTRACTION_FAILED = "EXTRACTION_FAILED"
STATUS_COMPLETED = "COMPLETED"

# Syllabus scopes
SCOPE_FULL_SYLLABUS = "FULL_SYLLABUS"
SCOPE_PARTIAL_SYLLABUS = "PARTIAL_SYLLABUS"
SCOPE_CURRICULUM_REF = "CURRICULUM_REFERENCE"
SCOPE_UNKNOWN = "UNKNOWN"

# Source reliability tiers
RELIABILITY_OFFICIAL_BOARD = "OFFICIAL_BOARD"
RELIABILITY_OFFICIAL_TEXTBOOK = "OFFICIAL_TEXTBOOK"
RELIABILITY_PRIVATE_GUIDE = "PRIVATE_GUIDE"
RELIABILITY_DISTRICT_SCHOOL = "DISTRICT_SCHOOL"
RELIABILITY_UNKNOWN = "UNKNOWN"

# Verified 8 Samacheer Kalvi Class 10 Textbook Editions (from Step 1 Audit page-2 inspection)
VERIFIED_TEXTBOOK_META = {
    "English Medium Books/10th_Mathametics English Medium_Text.pdf": {
        "textbook_category": "Mathematics EM",
        "subject": "Mathematics",
        "medium": "English",
        "edition": "First Ed 2019; Revised 2020-2023; Reprint 2024",
        "academic_year": "2024",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": "custom_math_symbol_font",
    },
    "English Medium Books/10th_Science_EM_Text.pdf": {
        "textbook_category": "Science EM",
        "subject": "Science",
        "medium": "English",
        "edition": "First Ed 2019; Revised 2020,2022,2023; Reprint 2021,2024",
        "academic_year": "2024",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": None,
    },
    "English Medium Books/10th_Social Science_EM_Text.pdf": {
        "textbook_category": "Social Science EM",
        "subject": "Social Science",
        "medium": "English",
        "edition": "First Ed 2019; Revised 2020,2022,2023; Reprint 2021,2024",
        "academic_year": "2024",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": None,
    },
    "Tamil Medium Books/10th_Mathametics Tamil Medium_Text.pdf": {
        "textbook_category": "Mathematics TM",
        "subject": "Mathematics",
        "medium": "Tamil",
        "edition": "First Ed 2019; Revised 2020-2023; Reprint 2024",
        "academic_year": "2024",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": "indesign_tamil_glyph_corruption",
    },
    "Tamil Medium Books/10th_Science_TM_Text.pdf": {
        "textbook_category": "Science TM",
        "subject": "Science",
        "medium": "Tamil",
        "edition": "First Ed 2019; Revised 2020,2022,2023; Reprint 2021,2024",
        "academic_year": "2024",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": "indesign_tamil_glyph_corruption",
    },
    "Tamil Medium Books/10th_Social Science_TM_Text.pdf": {
        "textbook_category": "Social Science TM",
        "subject": "Social Science",
        "medium": "Tamil",
        "edition": "First Ed 2019; Revised 2020,2022,2023; Reprint 2021,2024",
        "academic_year": "2024",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": "indesign_tamil_glyph_corruption",
    },
    "Tamil and English Book/10th_English_Text.pdf": {
        "textbook_category": "English",
        "subject": "English",
        "medium": "English",
        "edition": "First Ed 2019; Revised 2020,2022,2023; Reprint 2021,2024",
        "academic_year": "2024",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": None,
    },
    "Tamil and English Book/Class 10 Tamil Full Textbook 2025-2026 Download PDF New01.pdf": {
        "textbook_category": "Tamil",
        "subject": "Tamil",
        "medium": "Tamil",
        "edition": "First Ed 2019; Revised 2020-2025",
        "academic_year": "2025-2026",
        "publisher": "TN SCERT / TN Textbook & Educational Services Corp",
        "known_issue": "indesign_tamil_glyph_corruption",
    },
}

# Known Tamil Nadu portal watermark patterns (must be stripped before measuring real content text)
WATERMARK_PATTERNS = [
    re.compile(r"https?://\S+", re.IGNORECASE),
    re.compile(r"www\.\S+", re.IGNORECASE),
    re.compile(r"t\.me/\S+", re.IGNORECASE),
    re.compile(r"padasalai\.net", re.IGNORECASE),
    re.compile(r"trbtnpsc\.com", re.IGNORECASE),
    re.compile(r"cbsetips\.in", re.IGNORECASE),
    re.compile(r"tamilaruvi\.in", re.IGNORECASE),
    re.compile(r"kalvikadal\.in", re.IGNORECASE),
    re.compile(r"nammakalvi\.\S+", re.IGNORECASE),
    re.compile(r"kaninikkalvi\.com", re.IGNORECASE),
    re.compile(r"tnpsnote\.com", re.IGNORECASE),
    re.compile(r"centumstudy\.com", re.IGNORECASE),
    re.compile(r"zealstudy\.me", re.IGNORECASE),
    re.compile(r"tnkalvi\.online", re.IGNORECASE),
    re.compile(r"tntextbooks\.net", re.IGNORECASE),
    re.compile(r"kindly\s+send\s+me\s+your\s+[^\n]{0,140}", re.IGNORECASE),
    re.compile(r"whatsapp\s+no[:\s]*\d+", re.IGNORECASE),
    re.compile(r"\S+@gmail\.com", re.IGNORECASE),
]


def ensure_output_dirs(base_dir: Path = DATA_DIR) -> dict:
    dirs = {
        "root": base_dir,
        "inventory": base_dir / "inventory",
        "extracted_text": base_dir / "extracted_text",
        "questions": base_dir / "questions",
        "answers": base_dir / "answers",
        "reports": base_dir / "reports",
        "database": base_dir / "database",
    }
    for d in dirs.values():
        d.mkdir(parents=True, exist_ok=True)
    return dirs
