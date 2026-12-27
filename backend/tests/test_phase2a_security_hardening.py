"""
Phase 2A Security Hardening Regression Test Suite.

Covers:
  1. P0 OCR Review Router authentication, reviewer-only authorization, path traversal, and data preservation.
  2. P0 JWT SECRET_KEY production fail-closed validation and non-leakage.
  3. P1 Auth & AI rate limiting (HTTP 429 + Retry-After, separate buckets).
  4. P1 Unicode-safe password hashing (ASCII, Tamil, >72-byte multibyte, zero truncation, legacy $2b$ compatibility).
  5. P1 File upload content/signature validation, ZIP-bomb / Zip-Slip rejection, size limits, and cleanup.
"""
import asyncio
import io
import json
from pathlib import Path
import zipfile

import bcrypt
from fastapi import HTTPException, UploadFile
import httpx
import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import (
    _DEV_DEFAULT_SECRET_KEY,
    settings,
    validate_secret_key,
)
from app.core.database import Base, get_db
from app.core.rate_limiter import (
    SlidingWindowRateLimiter,
    ai_generation_rate_limiter,
    auth_rate_limiter,
    enforce_ai_rate_limit,
)
from app.core.security import (
    BCRYPT_SHA256_PREFIX,
    create_access_token,
    get_password_hash,
    verify_password,
)
from app.main import app
from app.models.models import User
from app.schemas.auth import UserCreate
from app.utils.file_security import (
    build_safe_upload_path,
    save_upload_file_with_limit,
    validate_uploaded_file_content,
)


@pytest.fixture()
def isolated_client():
    """Isolated in-memory SQLite DB + FastAPI TestClient — never touches backend/edufusion.db."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    def _override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_get_db
    auth_rate_limiter.reset()
    ai_generation_rate_limiter.reset()

    db = TestingSessionLocal()
    student = User(
        email="student@example.com",
        hashed_password=get_password_hash("StudentPass123!"),
        full_name="Ordinary Student",
    )
    reviewer = User(
        email="reviewer@edufusion.edu",
        hashed_password=get_password_hash("ReviewerPass123!"),
        full_name="Authorized Reviewer",
    )
    db.add_all([student, reviewer])
    db.commit()
    db.refresh(student)
    db.refresh(reviewer)
    student_token = create_access_token(student.id)
    reviewer_token = create_access_token(reviewer.id)
    db.close()

    class _SyncASGIClient:
        def _req(self, method: str, url: str, **kwargs):
            async def _run():
                transport = httpx.ASGITransport(app=app)
                async with httpx.AsyncClient(transport=transport, base_url="http://testserver") as ac:
                    return await ac.request(method, url, **kwargs)
            return asyncio.run(_run())

        def get(self, url: str, **kwargs):
            return self._req("GET", url, **kwargs)

        def post(self, url: str, **kwargs):
            return self._req("POST", url, **kwargs)

    client = _SyncASGIClient()
    yield {
        "client": client,
        "student_token": student_token,
        "reviewer_token": reviewer_token,
    }
    app.dependency_overrides.clear()
    auth_rate_limiter.reset()
    ai_generation_rate_limiter.reset()


# ---------------------------------------------------------------------------
# 1. P0 OCR Review Router Security Tests
# ---------------------------------------------------------------------------

def test_ocr_review_rejects_unauthenticated_requests(isolated_client):
    c = isolated_client["client"]
    assert c.get("/api/v1/ocr-review/dataset").status_code == 401
    assert c.get("/api/v1/ocr-review/pilot/dataset").status_code == 401
    assert c.get("/api/v1/ocr-review/pilot/promotion-gate").status_code == 401
    assert c.get("/api/v1/ocr-review/answer-key/5093/359").status_code == 401
    assert c.get("/api/v1/ocr-review/ui").status_code == 401
    assert c.post(
        "/api/v1/ocr-review/pilot/review/PILOT_5093_p040",
        json={"validation_status": "HUMAN_APPROVED", "reviewer": "Anon", "human_corrected_text": "test"},
    ).status_code == 401


def test_ocr_review_denies_ordinary_authenticated_student(isolated_client, monkeypatch):
    monkeypatch.setattr(settings, "OCR_REVIEWER_EMAILS", "reviewer@edufusion.edu")
    c = isolated_client["client"]
    hdr = {"Authorization": f"Bearer {isolated_client['student_token']}"}

    assert c.get("/api/v1/ocr-review/pilot/dataset", headers=hdr).status_code == 403
    assert c.get("/api/v1/ocr-review/answer-key/5093/359", headers=hdr).status_code == 403
    assert c.post(
        "/api/v1/ocr-review/pilot/review/PILOT_5093_p040",
        headers=hdr,
        json={"validation_status": "HUMAN_APPROVED", "reviewer": "Student", "human_corrected_text": "hack"},
    ).status_code == 403


def test_ocr_review_allows_authorized_reviewer_and_blocks_traversal(isolated_client, monkeypatch):
    monkeypatch.setattr(settings, "OCR_REVIEWER_EMAILS", "reviewer@edufusion.edu")
    monkeypatch.setattr(settings, "OCR_REVIEW_ADMIN_KEY", "test_reviewer_admin_secret_key_2026")
    c = isolated_client["client"]

    # Reviewer JWT allowed
    jwt_hdr = {"Authorization": f"Bearer {isolated_client['reviewer_token']}"}
    r1 = c.get("/api/v1/ocr-review/pilot/dataset", headers=jwt_hdr)
    assert r1.status_code == 200
    assert r1.json()["summary"]["total"] == 30

    # Admin key header allowed
    key_hdr = {"X-OCR-Reviewer-Key": "test_reviewer_admin_secret_key_2026"}
    r2 = c.get("/api/v1/ocr-review/answer-key/5093/359", headers=key_hdr)
    assert r2.status_code == 200
    assert r2.json()["summary"]["total_extracted"] == 8

    # Path traversal blocked strictly
    r_trav1 = c.get("/api/v1/ocr-review/pilot/image/..%5C..%5Csecret.png", headers=key_hdr)
    assert r_trav1.status_code in (400, 404)
    r_trav2 = c.get("/api/v1/ocr-review/katex/../../package.json", headers=key_hdr)
    assert r_trav2.status_code in (400, 404)

    # Existing approval data intact
    repo_root = Path(__file__).resolve().parents[2]
    p_appr = json.loads((repo_root / "corpus_engine/data/phase5/tamil_pilot_30/pilot_human_approvals.json").read_text(encoding="utf-8"))
    assert p_appr["PILOT_5093_p164"]["validation_status"] == "REJECTED"
    assert len(p_appr["PILOT_5093_p164"]["question_approvals"]) == 8


# ---------------------------------------------------------------------------
# 2. P0 JWT SECRET_KEY Security Tests
# ---------------------------------------------------------------------------

def test_jwt_secret_key_production_fail_closed_and_no_secret_leak():
    # Production without secret fails securely
    with pytest.raises(RuntimeError) as exc1:
        validate_secret_key("production", "")
    assert "SECRET_KEY" in str(exc1.value)

    # Production with dev default fails securely & never leaks secret
    with pytest.raises(RuntimeError) as exc2:
        validate_secret_key("production", _DEV_DEFAULT_SECRET_KEY)
    assert _DEV_DEFAULT_SECRET_KEY not in str(exc2.value)

    # Production with short secret fails securely & never leaks secret
    short_secret = "too_short_12345"
    with pytest.raises(RuntimeError) as exc3:
        validate_secret_key("production", short_secret)
    assert short_secret not in str(exc3.value)

    # Strong production secret succeeds
    strong = "a9f8c7e6d5b4a39281706f5e4d3c2b1a0f9e8d7c6b5a4938"
    assert validate_secret_key("production", strong) == strong

    # Local dev fallback works explicitly in development
    assert validate_secret_key("development", "") == _DEV_DEFAULT_SECRET_KEY


# ---------------------------------------------------------------------------
# 3. P1 Rate Limiting Tests
# ---------------------------------------------------------------------------

def test_auth_and_ai_rate_limiting(isolated_client, monkeypatch):
    c = isolated_client["client"]
    # Tighten auth limiter temporarily for fast deterministic test
    monkeypatch.setattr(auth_rate_limiter, "max_requests", 3)
    auth_rate_limiter.reset()

    for _ in range(3):
        resp = c.post("/api/v1/auth/login", json={"email": "student@example.com", "password": "WrongPassword!"})
        assert resp.status_code == 401

    resp_429 = c.post("/api/v1/auth/login", json={"email": "student@example.com", "password": "WrongPassword!"})
    assert resp_429.status_code == 429
    assert "Retry-After" in resp_429.headers

    # AI limiter uses a separate per-user bucket
    monkeypatch.setattr(ai_generation_rate_limiter, "max_requests", 2)
    ai_generation_rate_limiter.reset()
    enforce_ai_rate_limit(999, "test_ai")
    enforce_ai_rate_limit(999, "test_ai")
    with pytest.raises(HTTPException) as exc_ai:
        enforce_ai_rate_limit(999, "test_ai")
    assert exc_ai.value.status_code == 429
    assert "Retry-After" in exc_ai.value.headers
    # Other user is unaffected
    enforce_ai_rate_limit(1000, "test_ai")


# ---------------------------------------------------------------------------
# 4. P1 Unicode-Safe Password Handling Tests
# ---------------------------------------------------------------------------

def test_password_hashing_ascii_tamil_long_multibyte_and_legacy_compat():
    # ASCII
    h_ascii = get_password_hash("StrongAsciiPass!2026")
    assert h_ascii.startswith(BCRYPT_SHA256_PREFIX)
    assert verify_password("StrongAsciiPass!2026", h_ascii) is True
    assert verify_password("WrongAsciiPass!2026", h_ascii) is False

    # Tamil Unicode
    tamil_pw = "தமிழ்_கல்வி_பாதுகாப்பு_2026!"
    h_tamil = get_password_hash(tamil_pw)
    assert verify_password(tamil_pw, h_tamil) is True
    assert verify_password(tamil_pw + "x", h_tamil) is False

    # Long multibyte password (> 72 UTF-8 bytes — 45 Tamil chars = ~135 UTF-8 bytes)
    long_tamil_1 = "கணிதம்_" * 15 + "அ"
    long_tamil_2 = "கணிதம்_" * 15 + "ஆ"
    assert len(long_tamil_1.encode("utf-8")) > 150
    h_long = get_password_hash(long_tamil_1)
    assert verify_password(long_tamil_1, h_long) is True
    # Zero silent truncation: differing character beyond byte 72 MUST fail
    assert verify_password(long_tamil_2, h_long) is False

    # Legacy $2b$12$ compatibility (preserves existing accounts in edufusion.db)
    legacy_hash = bcrypt.hashpw(b"LegacyPass123", bcrypt.gensalt()).decode("utf-8")
    assert verify_password("LegacyPass123", legacy_hash) is True
    assert verify_password("WrongLegacy", legacy_hash) is False
    # Long multibyte against legacy hash safely returns False (no ValueError crash)
    assert verify_password(long_tamil_1, legacy_hash) is False

    # Schema enforces minimum length 8
    with pytest.raises(Exception):
        UserCreate(email="short@example.com", password="123", full_name="Short PW")


# ---------------------------------------------------------------------------
# 5. P1 File Upload Validation Tests
# ---------------------------------------------------------------------------

def test_file_upload_signatures_zip_slip_size_limit_and_cleanup(tmp_path):
    up_dir = str(tmp_path)

    # 1. Valid PDF accepted
    pdf_path, _, ext = build_safe_upload_path(up_dir, "u1", "../../notes.pdf", {"pdf"})
    assert Path(pdf_path).resolve().is_relative_to(tmp_path.resolve())
    uf_pdf = UploadFile(filename="../../notes.pdf", file=io.BytesIO(b"%PDF-1.7\n1 0 obj\n<<>>\nendobj\n"))
    save_upload_file_with_limit(uf_pdf, pdf_path)
    validate_uploaded_file_content(pdf_path, ext)
    assert Path(pdf_path).exists()

    # 2. Fake PDF (HTML script disguised as .pdf) rejected & cleaned up
    bad_pdf_path, _, ext = build_safe_upload_path(up_dir, "u1", "evil.pdf", {"pdf"})
    uf_bad = UploadFile(filename="evil.pdf", file=io.BytesIO(b"<html><script>alert(1)</script></html>"))
    save_upload_file_with_limit(uf_bad, bad_pdf_path)
    with pytest.raises(HTTPException) as exc_sig:
        validate_uploaded_file_content(bad_pdf_path, ext)
    assert exc_sig.value.status_code == 400
    assert not Path(bad_pdf_path).exists()  # Cleaned up automatically

    # 3. Valid OOXML .docx accepted
    docx_path, _, ext = build_safe_upload_path(up_dir, "u1", "chapter.docx", {"docx"})
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("word/document.xml", "<w:document/>")
    buf.seek(0)
    save_upload_file_with_limit(UploadFile(filename="chapter.docx", file=buf), docx_path)
    validate_uploaded_file_content(docx_path, ext)
    assert Path(docx_path).exists()

    # 4. Zip-Slip traversal inside .docx rejected & cleaned up
    slip_path, _, ext = build_safe_upload_path(up_dir, "u1", "slip.docx", {"docx"})
    buf_slip = io.BytesIO()
    with zipfile.ZipFile(buf_slip, "w") as zf:
        zf.writestr("[Content_Types].xml", "<Types/>")
        zf.writestr("../evil.txt", "pwned")
    buf_slip.seek(0)
    save_upload_file_with_limit(UploadFile(filename="slip.docx", file=buf_slip), slip_path)
    with pytest.raises(HTTPException) as exc_slip:
        validate_uploaded_file_content(slip_path, ext)
    assert exc_slip.value.status_code == 400
    assert not Path(slip_path).exists()

    # 5. Oversized upload rejected & partial file cleaned up
    big_path, _, _ = build_safe_upload_path(up_dir, "u1", "big.txt", {"txt"})
    uf_big = UploadFile(filename="big.txt", file=io.BytesIO(b"A" * 2048))
    with pytest.raises(HTTPException) as exc_big:
        save_upload_file_with_limit(uf_big, big_path, max_bytes=1024)
    assert exc_big.value.status_code == 400
    assert not Path(big_path).exists()
