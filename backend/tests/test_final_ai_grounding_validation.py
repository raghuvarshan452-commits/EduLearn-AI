"""
Final Validation Regression Tests for Class 10 School Mode AI Grounding Architecture.

Covers all required failure & grounding scenarios:
1. Gemini unavailable (API key not configured).
2. Gemini timeout.
3. Gemini malformed response (None, non-dict, missing schema keys).
4. Unsupported answer (must be labelled NEEDS_REVIEW, never SOURCE_VERIFIED).
5. Wrong-chapter / off-subject / CS-boilerplate response (must be rejected).
6. Correctly grounded response (verifies prompt receives cleaned chapter text,
   relevant questions kept, irrelevant questions rejected, math warning preserved).
7. Tamil OCR_REQUIRED hard gate (Gemini is never invoked; English never substituted).
"""
import asyncio
import uuid
from unittest.mock import patch

import httpx

from app.core.config import settings
from app.main import app
from app.services.school_corpus_service import SchoolCorpusService
from app.services.school_grounding_service import SchoolGroundingService

ENGLISH_CH = "CH_18119A9B7FB1B8"       # Unit 1: His First Flight
MATH_CH = "CH_89EFCD702D3A47"          # Relations and Functions
SCIENCE_CH = "CH_6EBA174F26277D"       # Laws of Motion
SOCIAL_CH = "CH_394D631786D185"        # History Unit 1: Outbreak of World War I

FORBIDDEN_CS_PHRASES = (
    "resolving computational tasks",
    "governs state representation",
    "data structures",
    "bios initialization",
    "history of artificial intelligence",
)


class _SyncClient:
    def _run(self, method: str, url: str, **kwargs):
        async def _do():
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app), base_url="http://testserver"
            ) as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_do())

    def post(self, url: str, **kwargs):
        return self._run("POST", url, **kwargs)


client = _SyncClient()


def _assert_no_cs_boilerplate(pack: dict):
    text = str(pack).lower()
    for phrase in FORBIDDEN_CS_PHRASES:
        assert phrase not in text, f"Forbidden CS boilerplate leaked: {phrase}"


def test_1_gemini_unavailable_returns_explicit_deterministic_textbook_only():
    with patch.object(settings, "GEMINI_API_KEY", None):
        pack = SchoolGroundingService.generate_chapter_study_pack(SCIENCE_CH)
        assert pack["available"] is True
        assert pack["ai_status"] == "BLOCKED_API_KEY_NOT_CONFIGURED"
        assert pack["generation_method"] == "deterministic_textbook_only"
        assert "not configured" in (pack.get("ai_notice") or "").lower()
        assert len(pack["summary_points"]) >= 3
        assert all(sp["provenance"] == "SOURCE_VERIFIED" for sp in pack["summary_points"])
        _assert_no_cs_boilerplate(pack)


def test_2_gemini_timeout_falls_back_cleanly_without_cs_boilerplate():
    captured = {}

    def _raise_timeout(prompt: str, system_instruction: str):
        captured["prompt"] = prompt
        raise TimeoutError("Gemini API request timed out after 30s")

    with patch.object(settings, "GEMINI_API_KEY", "test-fake-key"), \
         patch.object(SchoolGroundingService, "_call_gemini_grounded", side_effect=_raise_timeout):
        pack = SchoolGroundingService.generate_chapter_study_pack(SCIENCE_CH)

    # Confirm Gemini actually received the cleaned Science chapter before timing out
    assert "Laws of Motion" in captured["prompt"]
    assert "[Page 9]" in captured["prompt"]
    assert ".indd" not in captured["prompt"]

    assert pack["available"] is True
    assert pack["ai_status"] == "FALLBACK_GEMINI_TIMEOUT"
    assert pack["generation_method"] == "deterministic_textbook_only"
    assert "timed out" in (pack.get("ai_notice") or "").lower()
    assert len(pack["summary_points"]) >= 3
    _assert_no_cs_boilerplate(pack)


def test_3_gemini_malformed_response_falls_back_cleanly():
    for bad_payload in (None, "not-a-json-object", {"unexpected_key": 123}):
        with patch.object(settings, "GEMINI_API_KEY", "test-fake-key"), \
             patch.object(SchoolGroundingService, "_call_gemini_grounded", return_value=bad_payload):
            pack = SchoolGroundingService.generate_chapter_study_pack(ENGLISH_CH)

        assert pack["available"] is True
        assert pack["ai_status"] == "FALLBACK_GEMINI_MALFORMED"
        assert pack["generation_method"] == "deterministic_textbook_only"
        assert pack.get("ai_notice")
        assert len(pack["summary_points"]) >= 3
        _assert_no_cs_boilerplate(pack)


def test_4_unsupported_answer_labelled_needs_review_never_source_verified():
    # Gemini returns one supported summary point and one completely unsupported/fabricated answer
    mock_response = {
        "subject": "Science",
        "chapter_title": "Laws of Motion",
        "summary_points": [
            {
                "text": "Mechanics is the branch of physics that deals with the effect of force on bodies.",
                "source_page": 10,
            },
            {
                "text": "Mitochondrial chloroplasts synthesize dark Calvin glucose during cellular respiration.",
                "source_page": 10,
            },
        ],
        "qa_explanations": [
            {
                "question_id": "Q_UNSUPPORTED_TEST",
                "answer": "Photosynthesis converts lunar titanium isotopes into chlorophyll polymers.",
                "evidence_quote": "Titanium isotopes govern botanical chlorophyll.",
                "source_page": 12,
            }
        ],
        "generated_questions": [],
    }

    with patch.object(settings, "GEMINI_API_KEY", "test-fake-key"), \
         patch.object(SchoolGroundingService, "_call_gemini_grounded", return_value=mock_response):
        pack = SchoolGroundingService.generate_chapter_study_pack(SCIENCE_CH)

    assert pack["ai_status"] == "GEMINI_GROUNDED"

    # First AI summary point is supported -> AI_ENRICHED; second is unsupported -> NEEDS_REVIEW (NEVER SOURCE_VERIFIED)
    ai_summaries = pack["ai_summary_points"]
    assert ai_summaries[0]["provenance"] == "AI_ENRICHED"
    assert ai_summaries[0]["evidence_supported"] is True
    assert ai_summaries[1]["provenance"] == "NEEDS_REVIEW"
    assert ai_summaries[1]["evidence_supported"] is False
    assert ai_summaries[1]["provenance"] != "SOURCE_VERIFIED"

    # Unsupported Q&A explanation MUST be NEEDS_REVIEW, NEVER SOURCE_VERIFIED
    standalone = pack["ai_qa_explanations"]
    assert len(standalone) == 1
    assert standalone[0]["question_id"] == "Q_UNSUPPORTED_TEST"
    assert standalone[0]["provenance"] == "NEEDS_REVIEW"
    assert standalone[0]["evidence_supported"] is False
    assert standalone[0]["provenance"] != "SOURCE_VERIFIED"


def test_5_wrong_chapter_and_cs_boilerplate_responses_are_rejected():
    wrong_chapter_payloads = [
        # Wrong subject
        {
            "subject": "Mathematics",
            "chapter_title": "Trigonometry",
            "summary_points": [{"text": "Sine and cosine ratios define right triangle trigonometry.", "source_page": 6}],
        },
        # Same subject, completely wrong chapter title
        {
            "subject": "English",
            "chapter_title": "The Tempest Act V",
            "summary_points": [{"text": "Quantum entanglement alters electromagnetic polarity.", "source_page": 6}],
        },
        # College-Mode CS boilerplate injected under right title
        {
            "subject": "English",
            "chapter_title": "Unit 1: His First Flight",
            "summary_points": [
                {
                    "text": "Unit 1 establishes systematic principles for resolving computational tasks and data structures.",
                    "source_page": 6,
                }
            ],
        },
    ]

    for bad_ai in wrong_chapter_payloads:
        with patch.object(settings, "GEMINI_API_KEY", "test-fake-key"), \
             patch.object(SchoolGroundingService, "_call_gemini_grounded", return_value=bad_ai):
            pack = SchoolGroundingService.generate_chapter_study_pack(ENGLISH_CH)

        assert pack["available"] is True
        assert pack["ai_status"] == "REJECTED_WRONG_CHAPTER"
        assert pack["generation_method"] == "deterministic_textbook_only"
        assert "ai_summary_points" not in pack
        assert "ai_generated_questions" not in pack
        _assert_no_cs_boilerplate(pack)


def test_6_correctly_grounded_response_receives_chapter_text_and_validates_relevance():
    captured = {}

    def _mock_grounded_gemini(prompt: str, system_instruction: str):
        captured["prompt"] = prompt
        captured["system"] = system_instruction
        return {
            "subject": "Science",
            "chapter_title": "Laws of Motion",
            "summary_points": [
                {
                    "text": "Mechanics is the branch of physics dealing with the effect of force on bodies.",
                    "source_page": 10,
                },
                {
                    "text": "Propulsion of rockets is based on the law of conservation of linear momentum and Newton's third law of motion.",
                    "source_page": 16,
                },
            ],
            "qa_explanations": [
                {
                    "question_id": "Q_A7A29DD9DC48DDEC",
                    "answer": "Rocket propulsion works on the law of conservation of linear momentum and Newton's third law of motion.",
                    "evidence_quote": "Propulsion of rockets is based on the law of conservation of linear momentum as well as Newton’s III law of motion.",
                    "source_page": 16,
                }
            ],
            "generated_questions": [
                {
                    "question_text": "State the two physical principles behind rocket propulsion in Laws of Motion.",
                    "question_type": "short_answer",
                    "source_page": 16,
                },
                {
                    "question_text": "Describe the Treaty of Versailles and League of Nations after 1919.",
                    "question_type": "short_answer",
                    "source_page": 16,
                },
            ],
        }

    with patch.object(settings, "GEMINI_API_KEY", "test-fake-key"), \
         patch.object(SchoolGroundingService, "_call_gemini_grounded", side_effect=_mock_grounded_gemini):
        pack = SchoolGroundingService.generate_chapter_study_pack(SCIENCE_CH)

    # 1. Verify Gemini received the actual cleaned chapter content
    assert "Subject: Science" in captured["prompt"]
    assert "Chapter Title: Laws of Motion" in captured["prompt"]
    assert "[Page 9]" in captured["prompt"]
    assert "Mechanics is the branch of physics" in captured["prompt"]
    assert ".indd" not in captured["prompt"]
    assert "\x07" not in captured["prompt"]

    # 2. Verify grounded response metadata & provenance
    assert pack["ai_status"] == "GEMINI_GROUNDED"
    assert pack["generation_method"] == "gemini_textbook_grounded"
    assert len(pack["ai_summary_points"]) == 2
    assert all(p["provenance"] == "AI_ENRICHED" and p["evidence_supported"] for p in pack["ai_summary_points"])

    # 3. Verify relevant question kept and irrelevant Social Science question rejected
    assert len(pack["ai_generated_questions"]) == 1
    assert "rocket propulsion" in pack["ai_generated_questions"][0]["question_text"].lower()
    assert pack["ai_generated_questions"][0]["chapter_relevant"] is True
    assert pack["ai_rejected_irrelevant_questions"] == 1

    # 4. Verify Q&A answer supported by textbook evidence
    matched_qa = [q for q in pack["short_answers"] if q["question_id"] == "Q_A7A29DD9DC48DDEC"]
    assert len(matched_qa) == 1
    assert matched_qa[0]["ai_evidence_supported"] is True
    assert matched_qa[0]["ai_explanation_provenance"] == "AI_ENRICHED"


def test_7_math_symbol_warning_remains_visible_even_with_gemini_grounded():
    mock_math = {
        "subject": "Mathematics",
        "chapter_title": "Relations and Functions",
        "summary_points": [
            {
                "text": "A relation from non-empty set A to set B is a subset of the cartesian product of sets.",
                "source_page": 13,
            }
        ],
        "qa_explanations": [],
        "generated_questions": [],
    }
    with patch.object(settings, "GEMINI_API_KEY", "test-fake-key"), \
         patch.object(SchoolGroundingService, "_call_gemini_grounded", return_value=mock_math):
        pack = SchoolGroundingService.generate_chapter_study_pack(MATH_CH)

    assert pack["ai_status"] == "GEMINI_GROUNDED"
    assert pack["status"] == "NEEDS_REVIEW"
    assert pack["math_symbol_notice"] is not None
    assert "custom symbol font" in pack["math_symbol_notice"].lower()


def test_8_tamil_ocr_required_never_calls_gemini_and_never_substitutes_english():
    fake_tamil = {
        "chapter": {
            "chapter_id": "CH_TAMIL_LOCKED",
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
    with patch.object(settings, "GEMINI_API_KEY", "test-fake-key"), \
         patch.object(SchoolCorpusService, "get_chapter_clean_pages", return_value=fake_tamil), \
         patch.object(SchoolGroundingService, "_call_gemini_grounded") as mock_gemini:
        pack = SchoolGroundingService.generate_chapter_study_pack("CH_TAMIL_LOCKED")

    mock_gemini.assert_not_called()
    assert pack["available"] is False
    assert pack["status"] == "OCR_REQUIRED"
    assert pack["ai_status"] == "BLOCKED_OCR_REQUIRED"
    assert pack["medium"] == "Tamil"
    assert "summary_points" not in pack


def test_9_study_pack_endpoint_exposes_ai_status_and_preserves_auth():
    email = f"final_val_{uuid.uuid4().hex[:8]}@example.com"
    pwd = "ValPassword123!"
    assert client.post("/api/v1/auth/register", json={"email": email, "password": pwd, "full_name": "Val Student"}).status_code in (200, 201)
    token = client.post("/api/v1/auth/login", json={"email": email, "password": pwd}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    with patch.object(settings, "GEMINI_API_KEY", None):
        r = client.post(f"/api/v1/school/chapters/{SOCIAL_CH}/study-pack", headers=headers)
    assert r.status_code == 200, r.text
    data = r.json()
    assert data["available"] is True
    assert data["ai_status"] == "BLOCKED_API_KEY_NOT_CONFIGURED"
    assert data["generation_method"] == "deterministic_textbook_only"
    _assert_no_cs_boilerplate(data)
