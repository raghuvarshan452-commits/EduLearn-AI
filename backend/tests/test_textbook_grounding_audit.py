"""
Textbook Grounding & Generation Quality Audit Regression Tests.
Verifies:
1. Cleaned textbook retrieval (zero .indd footers, zero ASCII control chars).
2. Strictly textbook-grounded School Mode study pack generation across English,
   Mathematics, Science, and Social Science.
3. Zero College-Mode CS-boilerplate hallucinations or nonsense quiz artifacts.
4. Strict provenance labeling (SOURCE_VERIFIED | AI_ENRICHED | NEEDS_REVIEW) with page refs.
5. Hard Tamil OCR_REQUIRED gate (never substitutes English-medium content).
6. Authenticated API endpoint POST /api/v1/school/chapters/{chapter_id}/study-pack.
"""
import asyncio
import re
import uuid
from unittest.mock import patch

import httpx
import pytest

from app.main import app
from app.services.school_corpus_service import SchoolCorpusService, clean_textbook_page_text
from app.services.school_grounding_service import SchoolGroundingService


class _SyncClient:
    """Thin sync wrapper around httpx.AsyncClient + ASGITransport for httpx >= 0.28."""

    def _run(self, method: str, url: str, **kwargs):
        async def _do():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_do())

    def get(self, url: str, **kwargs):
        return self._run("GET", url, **kwargs)

    def post(self, url: str, **kwargs):
        return self._run("POST", url, **kwargs)


client = _SyncClient()

REPRESENTATIVE_CHAPTERS = [
    ("English", "CH_18119A9B7FB1B8"),
    ("Mathematics", "CH_89EFCD702D3A47"),
    ("Science", "CH_6EBA174F26277D"),
    ("Social Science", "CH_394D631786D185"),
]

FORBIDDEN_CS_BOILERPLATE = [
    "resolving computational tasks",
    "governs state representation",
    "sequential flow of state transformations",
    "data structures",
    "BIOS initialization",
    "university curriculum problems",
]

ALLOWED_PROVENANCE = {"SOURCE_VERIFIED", "AI_ENRICHED", "NEEDS_REVIEW"}
INDD_RE = re.compile(r"\.indd\s+\d+", re.IGNORECASE)
CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")


def _register_and_login():
    email = f"grounding_audit_{uuid.uuid4().hex[:8]}@example.com"
    pwd = "AuditPassword123!"
    r = client.post("/api/v1/auth/register", json={"email": email, "password": pwd, "full_name": "Audit Student"})
    assert r.status_code in (200, 201), r.text
    r_login = client.post("/api/v1/auth/login", json={"email": email, "password": pwd})
    assert r_login.status_code == 200, r_login.text
    token = r_login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_clean_textbook_page_text_strips_indd_and_control_chars():
    raw = (
        "10th English_Unit_1.indd 2\n"
        "28-11-2022 18:19:36\n"
        "1. \x07Describe the struggles underwent by the young seagull.\n"
        "„ The First World War broke out in 1914.\n"
    )
    cleaned = clean_textbook_page_text(raw)
    assert ".indd" not in cleaned
    assert "28-11-2022" not in cleaned
    assert "\x07" not in cleaned
    assert "Describe the struggles underwent by the young seagull." in cleaned
    assert "The First World War broke out in 1914." in cleaned


@pytest.mark.parametrize("subject,chapter_id", REPRESENTATIVE_CHAPTERS)
def test_cleaned_textbook_retrieval_has_zero_indd_and_control_artifacts(subject, chapter_id):
    payload = SchoolCorpusService.get_chapter_clean_pages(chapter_id)
    assert payload is not None, f"Missing chapter {chapter_id}"
    assert payload["chapter"]["subject"] == subject
    assert len(payload["pages"]) > 0

    full_text = "\n".join(p["text"] for p in payload["pages"])
    assert len(INDD_RE.findall(full_text)) == 0, f".indd footer leaked in {subject}"
    assert len(CTRL_RE.findall(full_text)) == 0, f"Control char leaked in {subject}"


@pytest.mark.parametrize("subject,chapter_id", REPRESENTATIVE_CHAPTERS)
def test_grounded_study_pack_zero_hallucinations_and_strict_provenance(subject, chapter_id):
    pack = SchoolGroundingService.generate_chapter_study_pack(chapter_id)
    assert pack["available"] is True
    assert pack["subject"] == subject
    assert pack["status"] in ALLOWED_PROVENANCE
    assert len(pack["summary_points"]) >= 3
    assert len(pack["practice_questions"]) >= 1

    # Check Mathematics EM honest symbol font notice
    if subject == "Mathematics":
        assert pack["math_symbol_notice"] is not None
        assert pack["status"] == "NEEDS_REVIEW"
    else:
        assert pack["math_symbol_notice"] is None

    # Serialize full pack text to assert zero CS boilerplate
    serialized = str(pack)
    for bad in FORBIDDEN_CS_BOILERPLATE:
        assert bad.lower() not in serialized.lower(), f"Forbidden CS boilerplate '{bad}' found in {subject}"

    # Verify strict provenance and source traceability on every item
    for sp in pack["summary_points"]:
        assert sp["provenance"] in ALLOWED_PROVENANCE
        assert sp["source_document"]
        assert isinstance(sp["source_page"], int)

    for kc in pack["key_concepts"]:
        assert kc["provenance"] in ALLOWED_PROVENANCE
        assert kc["term"] not in ("Student 1", "Revolution in the", "Standard Science Mechanics")
        assert isinstance(kc["source_page"], int)

    for qa in pack["short_answers"] + pack["long_answers"]:
        assert qa["provenance"] in ALLOWED_PROVENANCE
        if qa["provenance"] == "SOURCE_VERIFIED":
            assert qa["grounded_answer_excerpt"]
            assert isinstance(qa["evidence_page"], int)
        else:
            assert qa["grounded_answer_excerpt"] is None


def test_tamil_ocr_required_hard_gate_never_substitutes_english():
    fake_tamil_payload = {
        "chapter": {
            "chapter_id": "CH_TAMIL_OCR_TEST",
            "subject": "Science",
            "medium": "Tamil",
            "edition": "2024",
            "chapter_title": "இயக்க விதிகள்",
            "source_document": "Science Book/10th_Science_TM.pdf",
            "pdf_start_page": 1,
            "pdf_end_page": 15,
        },
        "document_status": "OCR_REQUIRED",
        "document_error": "InDesign Tamil glyph-order corruption detected; Vision OCR required.",
        "pages": [],
    }
    with patch.object(SchoolCorpusService, "get_chapter_clean_pages", return_value=fake_tamil_payload):
        pack = SchoolGroundingService.generate_chapter_study_pack("CH_TAMIL_OCR_TEST")
        assert pack["available"] is False
        assert pack["status"] == "OCR_REQUIRED"
        assert pack["medium"] == "Tamil"
        assert "summary_points" not in pack
        assert "OCR" in pack["message"]


def test_study_pack_api_endpoint_auth_and_response():
    # Unauthenticated must fail with 401
    r_unauth = client.post("/api/v1/school/chapters/CH_6EBA174F26277D/study-pack")
    assert r_unauth.status_code == 401

    # Authenticated succeeds with grounded Science Laws of Motion study pack
    headers = _register_and_login()
    r = client.post("/api/v1/school/chapters/CH_6EBA174F26277D/study-pack", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["available"] is True
    assert data["subject"] == "Science"
    assert data["chapter_title"] == "Laws of Motion"
    assert len(data["summary_points"]) >= 3
    assert any(c["term"] == "Mechanics" for c in data["key_concepts"])
