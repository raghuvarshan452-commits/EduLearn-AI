"""
Conservative metadata classifier for TN Class 10 / SSLC documents.
Never invents missing metadata: unavailable values are recorded as 'UNKNOWN'.
"""
import os
import re
from typing import Any, Dict

from config.settings import (
    RELIABILITY_DISTRICT_SCHOOL,
    RELIABILITY_OFFICIAL_BOARD,
    RELIABILITY_OFFICIAL_TEXTBOOK,
    RELIABILITY_PRIVATE_GUIDE,
    RELIABILITY_UNKNOWN,
    SCOPE_CURRICULUM_REF,
    SCOPE_FULL_SYLLABUS,
    SCOPE_PARTIAL_SYLLABUS,
    SCOPE_UNKNOWN,
    VERIFIED_TEXTBOOK_META,
)

TN_DISTRICTS = {
    "ariyalur": "Ariyalur", "chengalpattu": "Chengalpattu", "chengalpet": "Chengalpattu",
    "chennai": "Chennai", "coimbatore": "Coimbatore", "cuddalore": "Cuddalore",
    "dharmapuri": "Dharmapuri", "dindigul": "Dindigul", "erode": "Erode",
    "kallakurichi": "Kallakurichi", "kancheepuram": "Kanchipuram", "kanchipuram": "Kanchipuram",
    "kanyakumari": "Kanyakumari", "kanniyakumari": "Kanyakumari", "karur": "Karur",
    "krishnagiri": "Krishnagiri", "madurai": "Madurai", "mayiladuthurai": "Mayiladuthurai",
    "nagapattinam": "Nagapattinam", "namakkal": "Namakkal", "nilgiris": "Nilgiris",
    "perambalur": "Perambalur", "pudukkottai": "Pudukkottai", "pudukottai": "Pudukkottai",
    "ramanathapuram": "Ramanathapuram", "ranipet": "Ranipet", "salem": "Salem",
    "sivagangai": "Sivagangai", "sivaganga": "Sivagangai", "tenkasi": "Tenkasi",
    "thanjavur": "Thanjavur", "theni": "Theni", "thoothukudi": "Thoothukudi",
    "tuticorin": "Thoothukudi", "tiruchirappalli": "Tiruchirappalli", "trichy": "Tiruchirappalli",
    "tirunelveli": "Tirunelveli", "tirupathur": "Tirupattur", "tirupattur": "Tirupattur",
    "tiruppur": "Tiruppur", "tirupur": "Tiruppur", "tiruvallur": "Tiruvallur",
    "thiruvallur": "Tiruvallur", "tiruvannamalai": "Tiruvannamalai",
    "thiruvannamalai": "Tiruvannamalai", "tiruvarur": "Tiruvarur", "thiruvarur": "Tiruvarur",
    "vellore": "Vellore", "viluppuram": "Villupuram", "villupuram": "Villupuram",
    "virudhunagar": "Virudhunagar",
}

PUBLISHERS = [
    ("tnkalvi", "tnkalvi.online"),
    ("way to success", "Way to Success"),
    ("waytosuccess", "Way to Success"),
    ("sura", "Sura Publications"),
    ("surya", "Sri Ganga / Surya Publications"),
    ("ganga", "Sri Ganga Publications"),
    ("padasalai", "Padasalai"),
    ("kalvikadal", "Kalvikadal"),
    ("tamilaruvi", "Tamilaruvi"),
]

MONTH_MAP = {
    "jan": "Jan", "feb": "Feb", "mar": "Mar", "march": "Mar",
    "apr": "Apr", "april": "Apr", "may": "May", "jun": "Jun", "june": "Jun",
    "jul": "Jul", "july": "Jul", "aug": "Aug", "sep": "Sep", "sept": "Sep",
    "september": "Sep", "oct": "Oct", "nov": "Nov", "dec": "Dec",
}


def classify_document(relative_path: str, file_size_bytes: int = 0) -> Dict[str, Any]:
    """Classify a dataset PDF strictly from verified audit rules, folder structure, and filename."""
    norm_rel = relative_path.replace("\\", "/")
    parts = norm_rel.split("/")
    fname = parts[-1]
    low_fn = fname.lower()
    top = parts[0] if parts else ""

    meta: Dict[str, Any] = {
        "relative_path": norm_rel,
        "file_name": fname,
        "file_size_bytes": file_size_bytes,
        "document_type": "UNKNOWN",
        "textbook_category": None,
        "subject": "UNKNOWN",
        "medium": "UNKNOWN",
        "academic_year": "UNKNOWN",
        "exam_year": "UNKNOWN",
        "exam_type": "UNKNOWN",
        "exam_date": "UNKNOWN",
        "syllabus_scope": SCOPE_UNKNOWN,
        "source_reliability": RELIABILITY_UNKNOWN,
        "district": "UNKNOWN",
        "publisher_or_source": "UNKNOWN",
        "textbook_edition": "UNKNOWN",
        "priority_tier": 4,
    }

    # 1. Exact verified textbook lookup (8 official Samacheer Kalvi textbooks -> Priority 1)
    if norm_rel in VERIFIED_TEXTBOOK_META:
        tb = VERIFIED_TEXTBOOK_META[norm_rel]
        meta.update({
            "document_type": "Textbook",
            "textbook_category": tb["textbook_category"],
            "subject": tb["subject"],
            "medium": tb["medium"],
            "academic_year": tb["academic_year"],
            "textbook_edition": tb["edition"],
            "publisher_or_source": tb["publisher"],
            "syllabus_scope": SCOPE_CURRICULUM_REF,
            "source_reliability": RELIABILITY_OFFICIAL_TEXTBOOK,
            "priority_tier": 1,
        })
        return meta

    # 2. Top-level directory rules
    if top in ("English Medium Books", "Tamil Medium Books", "Tamil and English Book"):
        meta["document_type"] = "Textbook"
        meta["syllabus_scope"] = SCOPE_CURRICULUM_REF
        meta["source_reliability"] = RELIABILITY_OFFICIAL_TEXTBOOK
        meta["priority_tier"] = 1
        if top == "English Medium Books":
            meta["medium"] = "English"
        elif top == "Tamil Medium Books":
            meta["medium"] = "Tamil"
    elif top in ("English Medium Guides", "tamil Medium Guides", "Tamil and English Guide"):
        meta["document_type"] = "Answer Guide"
        meta["syllabus_scope"] = SCOPE_CURRICULUM_REF
        meta["source_reliability"] = RELIABILITY_PRIVATE_GUIDE
        meta["priority_tier"] = 2
        if top == "English Medium Guides":
            meta["medium"] = "English"
        elif top == "tamil Medium Guides":
            meta["medium"] = "Tamil"
    elif top == "Public Exam Question papers":
        if "half yearly" in low_fn or "half-yearly" in low_fn:
            meta["document_type"] = "Half-Yearly Examination Paper"
            meta["exam_type"] = "Half-Yearly"
            meta["syllabus_scope"] = SCOPE_FULL_SYLLABUS
            meta["source_reliability"] = RELIABILITY_DISTRICT_SCHOOL
            meta["priority_tier"] = 3
        else:
            meta["document_type"] = "Public Examination Paper"
            meta["exam_type"] = "Public Exam"
            meta["syllabus_scope"] = SCOPE_FULL_SYLLABUS
            meta["source_reliability"] = RELIABILITY_OFFICIAL_BOARD
            meta["priority_tier"] = 1
    elif top == "TN_Class_10_Question_Papers":
        meta["source_reliability"] = RELIABILITY_DISTRICT_SCHOOL
        if len(parts) >= 2 and re.match(r"20\d{2}-20\d{2}", parts[1]):
            meta["academic_year"] = parts[1]
        if len(parts) >= 3:
            et = parts[2]
            etl = et.lower()
            meta["exam_type"] = et
            if "public" in etl:
                meta["document_type"] = "Public Examination Paper"
                meta["syllabus_scope"] = SCOPE_FULL_SYLLABUS
                meta["source_reliability"] = RELIABILITY_OFFICIAL_BOARD
                meta["priority_tier"] = 1
            elif "half" in etl:
                meta["document_type"] = "Half-Yearly Examination Paper"
                meta["syllabus_scope"] = SCOPE_FULL_SYLLABUS
                meta["priority_tier"] = 3
            elif "model" in etl:
                meta["document_type"] = "Model Examination Paper"
                meta["syllabus_scope"] = SCOPE_FULL_SYLLABUS
                meta["priority_tier"] = 3
            elif "quarterly" in etl:
                meta["document_type"] = "Quarterly Examination Paper"
                meta["syllabus_scope"] = SCOPE_PARTIAL_SYLLABUS
                meta["priority_tier"] = 3
            elif "mid" in etl:
                meta["document_type"] = "Mid-Term Examination Paper"
                meta["syllabus_scope"] = SCOPE_PARTIAL_SYLLABUS
                meta["priority_tier"] = 3
            elif "revision" in etl:
                meta["document_type"] = "Revision Examination Paper"
                meta["syllabus_scope"] = SCOPE_PARTIAL_SYLLABUS
                meta["priority_tier"] = 4
            elif "unit" in etl:
                meta["document_type"] = "Unit Test"
                meta["syllabus_scope"] = SCOPE_PARTIAL_SYLLABUS
                meta["priority_tier"] = 4
            else:
                meta["document_type"] = "Other Educational Material"
                meta["syllabus_scope"] = SCOPE_PARTIAL_SYLLABUS
                meta["priority_tier"] = 4
        if len(parts) >= 4:
            s = parts[3].lower()
            if "social" in s:
                meta["subject"] = "Social Science"
            elif "science" in s:
                meta["subject"] = "Science"
            elif "math" in s:
                meta["subject"] = "Mathematics"
            elif "english" in s:
                meta["subject"] = "English"
            elif "tamil" in s:
                meta["subject"] = "Tamil"
        if len(parts) >= 5:
            m = parts[4].lower()
            if "both" in m or ("tamil" in m and "english" in m):
                meta["medium"] = "Bilingual"
            elif "tamil" in m:
                meta["medium"] = "Tamil"
            elif "english" in m:
                meta["medium"] = "English"

    # 3. Subject fallback from filename
    if meta["subject"] == "UNKNOWN":
        if "social" in low_fn:
            meta["subject"] = "Social Science"
        elif "science" in low_fn:
            meta["subject"] = "Science"
        elif "math" in low_fn:
            meta["subject"] = "Mathematics"
        elif "english" in low_fn and "tamil-english" not in low_fn and "tam-eng" not in low_fn:
            meta["subject"] = "English"
        elif "tamil" in low_fn and "tamil-english" not in low_fn and "tam-eng" not in low_fn:
            meta["subject"] = "Tamil"

    # 4. Medium fallback
    if meta["medium"] == "UNKNOWN":
        if (
            "tamil-english" in low_fn
            or "tam-eng" in low_fn
            or (
                meta["document_type"] == "Public Examination Paper"
                and meta["subject"] in ("Mathematics", "Science", "Social Science")
            )
        ):
            meta["medium"] = "Bilingual"
        elif "english medium" in low_fn or "_em_" in low_fn or " em " in low_fn:
            meta["medium"] = "English"
        elif "tamil medium" in low_fn or "_tm_" in low_fn or " tm " in low_fn:
            meta["medium"] = "Tamil"
        elif meta["subject"] == "English":
            meta["medium"] = "English"
        elif meta["subject"] == "Tamil":
            meta["medium"] = "Tamil"

    # 5. Academic year from filename if still UNKNOWN
    if meta["academic_year"] == "UNKNOWN":
        m_ay = re.search(r"(20\d{2})\s*[-_]\s*(20\d{2})", fname)
        if m_ay:
            meta["academic_year"] = f"{m_ay.group(1)}-{m_ay.group(2)}"

    # 6. Exam date & exam year from filename
    if meta["document_type"] not in ("Textbook", "Answer Guide"):
        m_mon = re.search(
            r"(jan|feb|mar|march|apr|april|may|jun|june|jul|july|aug|sep|sept|september|oct|nov|dec)[\s_-]*(20\d{2})",
            low_fn,
        )
        if m_mon:
            mon_label = MONTH_MAP.get(m_mon.group(1), m_mon.group(1).capitalize())
            meta["exam_date"] = f"{mon_label} {m_mon.group(2)}"
            meta["exam_year"] = m_mon.group(2)
        else:
            yrs = re.findall(r"\b(201\d|202\d)\b", low_fn)
            if yrs:
                meta["exam_year"] = yrs[-1]

    # 7. District from filename
    for raw_d, canon_d in TN_DISTRICTS.items():
        if re.search(r"(?:^|[^a-z])" + re.escape(raw_d) + r"(?:$|[^a-z])", low_fn):
            meta["district"] = canon_d
            break

    # 8. Publisher / source from filename
    for key, label in PUBLISHERS:
        if key in low_fn:
            meta["publisher_or_source"] = label
            break

    return meta
