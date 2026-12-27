# EduLearn AI — Phase 2A: Security Hardening Report

**Date:** 2026-12-26  
**Project:** EduLearn AI (`C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`)  
**Baseline Audit:** [EDULEARN_PHASE_1_AUDIT_REPORT.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/audit/reports/EDULEARN_PHASE_1_AUDIT_REPORT.md)  
**Pre-Change Backup Checkpoint:** `audit/backups/phase2a_pre_security/` (14 original files preserved; workspace is not a Git repository)

---

## Executive Summary & Vulnerability Status Matrix

Phase 2A remediated the P0 and P1 security vulnerabilities identified in the Phase 1 technical audit using minimal, targeted, production-grade changes while preserving all existing College Mode, Tamil Nadu Class 10 School Mode, and Tamil OCR human-review functionality.

| ID | Vulnerability | Severity | Status Classification | Verification Basis |
| :--- | :--- | :--- | :--- | :--- |
| **SEC-01** | Unauthenticated OCR Review Router (17 endpoints, file-modifying writes, weak path containment) | **P0** | **FIXED AND VERIFIED** | `test_phase2a_security_hardening.py` (401 unauth, 403 student, 200 reviewer JWT/key, 400/404 traversal, intact approval files) |
| **SEC-02** | Hardcoded fallback JWT `SECRET_KEY` in `config.py` | **P0** | **FIXED AND VERIFIED** | `test_phase2a_security_hardening.py` (prod startup fail-closed, strong prod key works, zero secret leakage in errors) |
| **SEC-03** | Missing rate limiting on Auth & College Mode / YouTube Studio AI endpoints | **P1** | **FIXED AND VERIFIED** *(single-process in-memory; see Section 7 & 11)* | `test_phase2a_security_hardening.py` (429 + `Retry-After` on Auth & AI; School Mode `answer_rate_limiter` preserved) |
| **SEC-04** | `bcrypt>=4.0` 72-byte UTF-8 password crash & missing min-length validation | **P1** | **FIXED AND VERIFIED** | `test_phase2a_security_hardening.py` (ASCII, Tamil Unicode, >150-byte multibyte without truncation, legacy `$2b$12$` backwards compatibility) |
| **SEC-05** | Extension-only file upload validation, missing OOXML ZIP-bomb/Zip-Slip checks, raw error leakage & missing cleanup | **P1** | **FIXED AND VERIFIED** | `test_phase2a_security_hardening.py` (valid PDF/DOCX accepted, fake signature rejected & cleaned up, Zip-Slip rejected, oversized rejected, `exams.py` `finally:` cleanup) |
| **SEC-06** | Incomplete `.gitignore` protection for SQLite DBs, uploads, and private credentials | **P2** | **FIXED AND VERIFIED** | `.gitignore` updated additively; workspace verified not to be a `.git` repository |

---

## 1. Vulnerabilities Identified

From `EDULEARN_PHASE_1_AUDIT_REPORT.md`:

1. **SEC-01 (P0) — Unauthenticated OCR Review Router (`backend/app/api/ocr_review.py`):** All 17 endpoints under `/api/v1/ocr-review/*` lacked authentication and authorization, allowing any anonymous caller to inspect internal review assets and mutate server-side JSON approval/dataset files (`human_approvals.json`, `pilot_human_approvals.json`, `official_key_approvals.json`, `ex320_q_approvals.json`). Path containment used `str.startswith()` rather than `Path.is_relative_to()`, and `GET /pilot/promotion-gate` triggered a side-effect write on a `GET` request.
2. **SEC-02 (P0) — Hardcoded JWT Fallback Secret (`backend/app/core/config.py`):** `SECRET_KEY` defaulted to a static hardcoded string in all environments, including production, allowing anyone with source access to forge valid HS256 JWTs for any user.
3. **SEC-03 (P1) — Missing Rate Limiting on Auth & AI Endpoints:** `POST /api/v1/auth/login`, `POST /api/v1/auth/register`, College Mode Gemini endpoints (`summaries`, `flashcards`, `quizzes`, `materials/verify`, `exams/upload-timetable`), YouTube Studio AI endpoints, and School Mode `study-pack` lacked rate limiting, exposing authentication to brute-force attacks and Gemini API quota to unbounded abuse.
4. **SEC-04 (P1) — Unsafe Unicode Password Handling (`backend/app/core/security.py`, `backend/app/schemas/auth.py`):** Direct `bcrypt.hashpw(password.encode("utf-8"), ...)` fails with `ValueError` on `bcrypt>=4.0` when multi-byte UTF-8 passwords (e.g., Tamil script or long passphrases) exceed 72 bytes. No minimum password length or email format validation was enforced on registration. Additionally, `get_current_user()` returned `404` instead of `401` when a token's user did not exist.
5. **SEC-05 (P1) — Insufficient File Upload Security (`backend/app/utils/file_security.py`, `backend/app/api/materials.py`, `backend/app/api/exams.py`):** Uploads relied primarily on filename extensions without verifying magic-byte file signatures or guarding OOXML archives (`.docx`, `.pptx`, `.xlsx`) against ZIP bombs and Zip-Slip entries. `materials.py` returned raw `str(e)` in `HTTP 500` responses (risking internal path disclosure) and did not guarantee cleanup on failure; `exams.py` did not guarantee temporary timetable file cleanup on unexpected exceptions.
6. **SEC-06 (P2) — `.gitignore` Coverage Gaps:** Root `.gitignore` did not explicitly ignore `*.db`, `*.sqlite*`, SQLite WAL/SHM/journal sidecar files, `backend/uploads/`, `*.pem`, `*.key`, or credential JSON files.

---

## 2. Root Cause of Each Vulnerability

- **SEC-01:** The OCR review router was originally built as a local developer/human-in-the-loop tool and mounted directly onto the main FastAPI `app` without attaching a reviewer authentication dependency or strict path/ID validation.
- **SEC-02:** `Settings.SECRET_KEY` used a single default string without checking `ENVIRONMENT` or enforcing minimum entropy/length during startup.
- **SEC-03:** Only `SchoolAnswerIntelligenceService` had an explicit per-user rate limiter (`answer_rate_limiter`); no shared rate-limiting utility existed for authentication or College Mode / YouTube AI routes.
- **SEC-04:** Raw passwords were passed directly into `bcrypt`, which enforces a hard 72-byte input ceiling. `UserCreate.password` was typed as a plain `str` without Pydantic length constraints.
- **SEC-05:** `file_security.py` validated extensions, filenames, and raw byte size during streaming, but did not inspect file headers/archive contents after write or provide a centralized cleanup helper for downstream processing failures.
- **SEC-06:** `.gitignore` covered generic Python/Node build outputs and `.env`, but omitted runtime SQLite artifacts, upload directories, and key/credential file patterns.

---

## 3. Files Modified & Created

### Modified Files (14 — backed up in `audit/backups/phase2a_pre_security/`)
1. `backend/app/core/config.py`
2. `backend/app/api/ocr_review.py`
3. `backend/app/core/security.py`
4. `backend/app/schemas/auth.py`
5. `backend/app/api/auth.py`
6. `backend/app/api/summaries.py`
7. `backend/app/api/flashcards.py`
8. `backend/app/api/quizzes.py`
9. `backend/app/api/materials.py`
10. `backend/app/api/exams.py`
11. `backend/app/youtube_learning/router.py`
12. `backend/app/api/school.py`
13. `backend/app/utils/file_security.py`
14. `.gitignore`

### Newly Created Files (2)
1. `backend/app/core/rate_limiter.py`
2. `backend/tests/test_phase2a_security_hardening.py`

### Unmodified Protected Assets
- `corpus_engine/data/database/tn_class10_corpus.db` (untouched)
- `backend/edufusion.db` (untouched; all 9 existing user records preserved)
- Original PDFs and all 2,785 Tamil OCR checkpoints (untouched)
- Ground-truth dataset, pilot dataset, Exercise 3.20 recovered questions, and all human approval JSON files (untouched)

---

## 4. Exact Implementation Changes

### P0 — `backend/app/core/config.py`
- Replaced the unconditional hardcoded `SECRET_KEY` with environment-aware validation in `validate_secret_key()` invoked via `model_post_init()`.
- Added `_DEV_ENVIRONMENTS = {"development", "dev", "local", "test"}`, `_DISALLOWED_PROD_SECRETS`, and `MIN_PRODUCTION_SECRET_LENGTH = 32`.
- In production/non-dev environments, startup raises `RuntimeError` if `SECRET_KEY` is missing, shorter than 32 characters, or matches any known dev/placeholder value. Error messages never include the secret value.
- In explicit local development environments (`development`, `dev`, `local`, `test`), an omitted `SECRET_KEY` falls back to the existing local development secret to avoid breaking existing local sessions.
- Added `OCR_REVIEWER_EMAILS`, `OCR_REVIEW_ADMIN_KEY`, and `RATE_LIMIT_ENABLED` settings.

### P0 — `backend/app/api/ocr_review.py`
- Added `require_ocr_reviewer` dependency and attached it to all 17 endpoints on the router (read and write routes alike):
  - Accepts `X-OCR-Reviewer-Key` verified with `hmac.compare_digest()` against `settings.OCR_REVIEW_ADMIN_KEY`, **OR**
  - Accepts a valid Bearer JWT whose `User.email` is explicitly allowlisted in `settings.OCR_REVIEWER_EMAILS`.
  - Returns `401 Unauthorized` when unauthenticated and `403 Forbidden` for authenticated non-reviewer accounts (such as ordinary students).
- Replaced `str.startswith()` path checks with `_safe_contained_file()` using `Path.resolve().is_relative_to(base_dir.resolve())`.
- Added strict identifier validation (`_validate_id()`, `_validate_qnum()`) and verified `review_id` against known records before file operations.
- Changed `GET /api/v1/ocr-review/pilot/promotion-gate` to pass `write_report=False` so a `GET` request never mutates server-side files.

### P1 — `backend/app/core/rate_limiter.py` & Endpoint Wiring
- Implemented thread-safe in-memory `SlidingWindowRateLimiter` with `auth_rate_limiter` (15 requests / 300s per client IP) and `ai_generation_rate_limiter` (25 requests / 600s per authenticated `user_id`).
- Exceeded limits raise `HTTPException(status_code=429, headers={"Retry-After": ...})` with a generic message that leaks no internal state.
- Wired `Depends(enforce_auth_rate_limit)` on:
  - `POST /api/v1/auth/register` (`backend/app/api/auth.py`)
  - `POST /api/v1/auth/login` (`backend/app/api/auth.py`)
- Wired `enforce_ai_rate_limit(current_user.id, ...)` on:
  - `POST /api/v1/summaries/generate` (`backend/app/api/summaries.py`)
  - `POST /api/v1/flashcards/generate` (`backend/app/api/flashcards.py`)
  - `POST /api/v1/quizzes/generate` (`backend/app/api/quizzes.py`)
  - `POST /api/v1/materials/verify` (`backend/app/api/materials.py`)
  - `POST /api/v1/exams/upload-timetable` (`backend/app/api/exams.py`)
  - YouTube Studio AI routes: `/analyze`, `/upload-media`, `/{record_id}/ask`, `/{record_id}/flashcards`, `/{record_id}/quiz` (`backend/app/youtube_learning/router.py`)
  - `POST /api/v1/school/chapters/{chapter_id}/study-pack` (`backend/app/api/school.py`)
- Preserved School Mode's existing `answer_rate_limiter` on book-back answer generation untouched.

### P1 — `backend/app/core/security.py` & `backend/app/schemas/auth.py`
- Added `_prehash_password_for_bcrypt(password: str) -> bytes` computing `base64.b64encode(hashlib.sha256(password.encode("utf-8")).digest())` (always 44 ASCII bytes, zero truncation).
- `get_password_hash()` stores new hashes with a `bcrypt_sha256$` prefix.
- `verify_password()` detects `bcrypt_sha256$` hashes and verifies against the SHA-256 pre-hash, while seamlessly verifying legacy 60-char `$2b$` / `$2a$` / `$2y$` bcrypt hashes (rejecting >72-byte UTF-8 inputs safely as `False` instead of crashing).
- Updated `get_current_user()` to raise `401 Unauthorized` (instead of `404 Not Found`) when a JWT references a non-existent user.
- Updated `UserCreate` in `backend/app/schemas/auth.py` to enforce `min_length=8`, `max_length=256`, non-whitespace-only password, and basic email format validation.

### P1 — `backend/app/utils/file_security.py`, `backend/app/api/materials.py`, `backend/app/api/exams.py`
- Added `validate_uploaded_file_content(file_path, extension)` verifying magic-byte signatures for `.pdf`, `.png`, `.jpg`/`.jpeg`, `.webp`, OOXML (`.docx`, `.pptx`, `.xlsx`), legacy OLE2 (`.doc`, `.ppt`, `.xls`), and UTF-8/text files (`.txt`, `.md`).
- Added `_validate_ooxml_zip()` enforcing `MAX_ZIP_UNCOMPRESSED_BYTES = 100 MB`, `MAX_ZIP_ENTRIES = 2000`, `MAX_ZIP_COMPRESSION_RATIO = 100.0`, Zip-Slip path traversal rejection (`..`, absolute paths, drive letters), and required OOXML marker validation (`[Content_Types].xml`).
- Added `safe_remove_file()` and wired automatic cleanup on validation rejection, empty 0-byte uploads, and processing exceptions.
- Updated `build_safe_upload_path()` to use `Path.is_relative_to()`.
- Updated `materials.py` (`/verify` and `/upload`) to call `validate_uploaded_file_content()`, clean up failed uploads, and return generic safe error messages instead of raw `str(e)`.
- Updated `exams.py` (`/upload-timetable`) to validate uploaded timetable signatures and guarantee temporary file cleanup in a `finally:` block.

### `.gitignore`
- Added additive ignore rules for `*.db`, `*.sqlite`, `*.sqlite3`, `*.db-journal`, `*.db-wal`, `*.db-shm`, `backend/uploads/`, `uploads/`, `*.pem`, `*.key`, `credentials*.json`, and `*service_account*.json`.

---

## 5. Security Measures Introduced

- **Fail-closed production secret enforcement** at startup (`Settings.validate_secret_key()`).
- **Explicit reviewer RBAC / key gate** (`require_ocr_reviewer`) isolating all 17 OCR review endpoints from anonymous users and ordinary students.
- **Strict filesystem containment** (`Path.is_relative_to()`) across OCR review asset serving and upload path generation.
- **Sliding-window rate limiting** with HTTP `429` + `Retry-After` headers across authentication and AI generation routes.
- **Unicode-safe, zero-truncation password hashing** (`bcrypt_sha256$`) with full legacy hash compatibility.
- **Content-signature & archive-bomb validation** plus guaranteed cleanup and sanitized error responses on file uploads.

---

## 6. Authentication & Reviewer Authorization Behavior

- **Unauthenticated request to `/api/v1/ocr-review/*`:** `HTTP 401 Unauthorized`.
- **Authenticated student (valid JWT, email not in `OCR_REVIEWER_EMAILS`) to `/api/v1/ocr-review/*`:** `HTTP 403 Forbidden`.
- **Authorized reviewer via JWT (`email` listed in `OCR_REVIEWER_EMAILS`) OR via `X-OCR-Reviewer-Key` header matching `OCR_REVIEW_ADMIN_KEY`:** Permitted (`HTTP 200`).
- **Neither `OCR_REVIEWER_EMAILS` nor `OCR_REVIEW_ADMIN_KEY` configured:** All reviewer endpoints remain locked (`401`/`403`) — fail-closed by default.
- **Local OCR Review UI (`review_ui.html`):** Reviewers configure `OCR_REVIEW_ADMIN_KEY` or `OCR_REVIEWER_EMAILS` in `backend/.env` and authenticate with `X-OCR-Reviewer-Key` or a reviewer Bearer token.

---

## 7. Rate-Limiting Configuration

| Limiter | Scope | Default Limit | Keying Strategy | HTTP Response on Limit |
| :--- | :--- | :--- | :--- | :--- |
| `auth_rate_limiter` | `POST /api/v1/auth/login`, `/register` | 15 requests / 300 seconds | Client IP (`X-Forwarded-For` first entry or `request.client.host`) | `429 Too Many Requests` + `Retry-After` |
| `ai_generation_rate_limiter` | Summaries, Flashcards, Quizzes, Material Verify, Timetable AI, YouTube Studio AI (5 routes), School Study Pack | 25 requests / 600 seconds | Authenticated `user_id` + endpoint bucket | `429 Too Many Requests` + `Retry-After` |
| `answer_rate_limiter` *(existing)* | School Mode Book-Back AI Answer Generation | Existing per-user School Mode limits | Authenticated `user_id` | Preserved unchanged |

> **Multi-Worker Limitation (Explicitly Documented):** `SlidingWindowRateLimiter` in `backend/app/core/rate_limiter.py` is an in-memory per-process limiter. In single-worker deployments it enforces exact limits; in multi-worker or multi-instance production deployments, each worker maintains an independent window. Distributed enforcement requires a shared backing store (e.g., Redis) in a future phase.

---

## 8. Password Compatibility Details

- **Existing database audit (`backend/edufusion.db`):** All 9 existing user records store standard 60-character `$2b$12$` bcrypt hashes.
- **New accounts:** Hashed with `bcrypt_sha256$` (`bcrypt` over `base64(sha256(password.encode("utf-8")))`), supporting arbitrary-length ASCII, Tamil Unicode, and emoji/multibyte passwords without silent truncation or `bcrypt>=4.0` 72-byte `ValueError`.
- **Existing accounts:** `verify_password()` continues to verify all existing `$2b$12$` hashes without requiring a forced password reset or database migration.
- **Validation:** `UserCreate.password` enforces `min_length=8`, `max_length=256`, and rejects blank/whitespace-only passwords.

---

## 9. File Upload Validation Details

- **Supported formats preserved:** `.pdf`, `.docx`, `.pptx`, `.xlsx`, `.doc`, `.ppt`, `.xls`, `.txt`, `.md`, `.png`, `.jpg`, `.jpeg`, `.webp`.
- **Magic-byte checks:**
  - PDF: `%PDF-`
  - PNG: `\x89PNG\r\n\x1a\n`
  - JPEG: `\xff\xd8\xff`
  - WEBP: `RIFF....WEBP`
  - OOXML (`.docx`/`.pptx`/`.xlsx`): ZIP header (`PK\x03\x04`) + valid `zipfile.ZipFile` + `[Content_Types].xml`
  - Legacy Office (`.doc`/`.ppt`/`.xls`): OLE2 Compound File signature (`\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1`)
  - Plain text (`.txt`/`.md`): Rejects NUL bytes / binary payloads
- **Archive safety:** Rejects Zip-Slip entries (`..`, leading `/`, drive letters), >2,000 entries, >100 MB uncompressed total, or >100× compression ratio.
- **Cleanup & Error Hygiene:** Failed signature checks, empty files, and downstream processing errors invoke `safe_remove_file()` and return sanitized HTTP 400/500 messages without exposing server filesystem paths.

---

## 10. Tests Executed and Exact Results

All tests were executed against isolated temporary SQLite databases (never mutating `backend/edufusion.db` or `tn_class10_corpus.db`).

| Test Suite | Command | Result | Notes |
| :--- | :--- | :--- | :--- |
| **Phase 2A Security Hardening (New)** | `cd backend; python -m pytest tests/test_phase2a_security_hardening.py -q` | **7 passed, 0 failed** (22.63s) | Covers OCR review auth/RBAC/traversal/intact JSONs, JWT prod fail-closed & no secret leak, Auth & AI 429 + `Retry-After`, ASCII/Tamil/>150B multibyte/legacy `$2b$` passwords, valid/fake-sig/Zip-Slip/oversized file upload cleanup. |
| **Tamil OCR, Math Verifier & Ex. 3.20 Corpus Suite (8 files)** | `python -m pytest corpus_engine/tests/test_ocr_artifact_cleaner.py corpus_engine/tests/test_tamil_ocr_verification.py corpus_engine/tests/test_ground_truth_and_layout.py corpus_engine/tests/test_math_ocr_recovery.py corpus_engine/tests/test_tamil_pilot_30.py corpus_engine/tests/test_pilot_human_validation.py corpus_engine/tests/test_math_answer_verifier.py corpus_engine/tests/test_official_answer_key_and_script_hygiene.py -q` | **67 passed, 0 failed** (13.36s) | Zero regressions across Tamil OCR cleaning, verification, ground truth, math recovery, SymPy verifier, Exercise 3.20 official answer key, and Tamil script hygiene. |
| **School Mode Backend Suite (2 files)** | `cd backend; python -m pytest tests/test_phase4_school_mode.py tests/test_school_answer_intelligence.py -q` | **8 passed, 1 failed** (22.74s) | `test_school_answer_intelligence.py`: **5/5 passed**. The 1 failure (`test_phase4_school_mode.py:147`) is a pre-existing stale assertion expecting `Tamil` `availability_status == "OCR_REQUIRED"` (Tamil became `AVAILABLE` in an earlier recovery phase, unrelated to Phase 2A). |
| **College Mode Backend Suite (9 files)** | `cd backend; python -m pytest tests/test_phase1.py tests/test_phase2.py tests/test_phase3.py tests/test_adaptive_engine.py tests/test_adaptive_quiz_rebuild.py tests/test_flashcards_rebuild.py tests/test_material_verification.py tests/test_timetable_scheduling.py tests/test_youtube_studio.py -q` | **42 passed, 1 failed** (120.77s) | Zero regressions from Phase 2A. The 1 failure (`test_flashcards_rebuild.py:171`) is a pre-existing citation format assertion (`assert 'p. 10' in 'Page 10'`, unrelated to Phase 2A). |

**Total Executed:** **124 passed, 2 pre-existing unrelated failures, 0 Phase 2A regressions.**

---

## 11. Remaining Security Risks (Deferred Beyond Phase 2A)

1. **In-Memory Rate Limiter Across Multiple Workers:** Multi-worker production deployments (e.g., `uvicorn --workers 4`) require migrating `SlidingWindowRateLimiter` to Redis or an API gateway rate limiter.
2. **JWT Lifetime & Revocation:** Access tokens remain valid for 7 days (`ACCESS_TOKEN_EXPIRE_MINUTES = 10080`) with no refresh-token rotation or server-side revocation blocklist.
3. **Frontend Token Storage (`localStorage`):** Bearer JWTs are stored in browser `localStorage`, which is accessible to XSS; moving to `HttpOnly; SameSite=Lax; Secure` cookies or strict CSP headers is recommended in a subsequent phase.
4. **Shared `SchoolGeneratedAnswer` `force_regenerate=true`:** Any authenticated student can trigger regeneration of a shared cached school answer (mitigated partially by per-user `answer_rate_limiter`, but worth restricting in a later phase).
5. **Security Response Headers:** Global HTTP security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`, `Strict-Transport-Security`, `Content-Security-Policy`) are not yet enforced via FastAPI middleware or reverse proxy.
6. **Git Tracking Check:** The workspace (`C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`) is not currently initialized as a Git repository (`fatal: not a git repository`), so no files are tracked by Git. When initializing Git, the updated `.gitignore` will prevent accidental commits of `*.db`, `backend/uploads/`, `.env`, and private key files.

---

## 12. Deployment Configuration Requirements

Before deploying to staging or production, configure the following environment variables in `backend/.env` (or your container/host secret manager):

```env
ENVIRONMENT=production
SECRET_KEY=<generate-a-cryptographically-random-string-at-least-32-chars>
OCR_REVIEWER_EMAILS=reviewer@yourdomain.com
OCR_REVIEW_ADMIN_KEY=<generate-a-separate-strong-random-key-for-admin-tools>
RATE_LIMIT_ENABLED=true
CORS_ORIGINS=https://your-frontend-domain.com
```

- **Never** leave `ENVIRONMENT=development` in production.
- **Never** reuse a dev or placeholder `SECRET_KEY`; the backend will refuse to start in production if `SECRET_KEY` is missing, `<32` characters, or matches a known default.
- If running multiple Uvicorn/Gunicorn workers behind a reverse proxy, ensure the proxy sets a trusted `X-Forwarded-For` header and plan a Redis-backed rate limiter for distributed enforcement.
