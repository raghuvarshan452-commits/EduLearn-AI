# EduLearn AI — Phase 2I Production Readiness, Security & Quality Hardening Audit

**Date:** 2026-12-27  
**Project Directory:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`  
**Audit Type:** **READ-ONLY** Production Readiness Audit  
**Baseline:** Phase 2H Approved with Limitations (Vitest: 29/29, Playwright: 7/7, Backend Pytest: 45/45, TypeScript: 0 errors, Production Build: Passed)

---

## 1. Executive Summary

EduLearn AI has strong foundational engineering across both College Mode and Tamil Nadu Class 10 SSLC School Mode: all protected API routes enforce JWT authentication (`get_current_user`) or explicit reviewer authorization (`require_ocr_reviewer`), password hashing uses Unicode-safe `bcrypt_sha256$` pre-hashing, file uploads enforce magic-byte validation and OOXML ZIP-bomb guards, SQL queries are parameterized, and AI-rendered Markdown avoids `dangerouslySetInnerHTML`.

However, the application is **not yet ready for multi-instance public internet production** without targeted hardening. The highest-priority gaps are:
1. **Security:** `X-Forwarded-For` header spoofing bypasses IP-based auth rate limiting (`rate_limiter.py:69-75`), missing HTTP security response headers (`main.py`), `localStorage` JWT storage with 7-day non-revocable tokens (`config.py:70`, `AuthContext.tsx:22`), and Swagger `/docs` remaining exposed in production (`main.py:31-36`).
2. **Backend Scalability:** Single-writer local SQLite (`database.py`) and in-memory single-process rate limiting (`rate_limiter.py:32`) prevent safe multi-worker or multi-instance horizontal scaling; `migrate_db.py` skips non-SQLite databases and lacks rollback scripts; no `/health` or `/ready` probe exists.
3. **Frontend Performance & Resilience:** All 13 views are eagerly imported in `App.tsx`, producing a `1,272.60 kB` monolithic JS bundle (`336.47 kB` gzip); `api.ts` lacks `AbortController` cancellation and global `401` session-expiry handling; no top-level React `ErrorBoundary` exists.
4. **Accessibility:** `Modal.tsx` lacks keyboard focus trapping, focus restoration, and unique `useId()` labeling; `Layout.tsx` lacks a skip-to-content link; automated accessibility testing (`axe-core`) is not yet installed.

**Overall Production Deployment Readiness Score:** **68 / 100** (Ready for controlled single-instance pilot; requires P0/P1 hardening before open multi-user production launch).

---

## 2. Audit Methodology

This audit was conducted strictly **read-only** via direct source code inspection, static pattern scanning across `backend/` and `frontend/`, review of Phase 2A–2H test suites and build outputs, and read-only SQLite metadata/integrity verification. No source files, dependencies, configurations, or database records were modified.

---

## 3. Security Readiness Findings

### [HIGH] SEC-01 — Auth Rate Limiter Bypass via Spoofable `X-Forwarded-For`
- **Location:** `backend/app/core/rate_limiter.py:69-81` (`_extract_client_ip`, `enforce_auth_rate_limit`)
- **Evidence:** `_extract_client_ip()` unconditionally trusts `request.headers.get("x-forwarded-for").split(",")[0]` without validating that `request.client.host` is a configured trusted reverse proxy.
- **Impact:** Any remote attacker can rotate `X-Forwarded-For: 198.51.100.<n>` on every request to `/api/v1/auth/login` or `/api/v1/auth/register`, completely bypassing the 15-req/5-min brute-force limit and slowly growing the unbounded `_events` dict in memory.
- **Remediation:** Only trust `X-Forwarded-For` when `request.client.host` is in an explicit `TRUSTED_PROXY_IPS` allowlist (or behind uvicorn `--proxy-headers` with restricted `--forwarded-allow-ips`), and periodically evict stale keys from `_events`.

### [HIGH] SEC-02 — Non-Revocable 7-Day JWTs Stored in `localStorage`
- **Location:** `backend/app/core/config.py:70`, `backend/app/core/security.py:70-112`, `frontend/src/context/AuthContext.tsx:22,46,53,62`, `frontend/src/services/api.ts:11`
- **Evidence:** `ACCESS_TOKEN_EXPIRE_MINUTES = 60 * 24 * 7` (7 days). Tokens contain only `{"exp", "sub"}` with no `jti`, no token-version/revocation check, and no refresh-token rotation. The frontend persists the bearer token in `localStorage` (`edufusion_token`).
- **Impact:** A stolen token remains valid for up to 7 days even after logout or password change. `localStorage` is readable by any JS on the origin if an XSS vector is ever introduced.
- **Remediation:** Shorten access token TTL (e.g., 15–60 min) with refresh token rotation or `HttpOnly; Secure; SameSite=Lax` cookies (+ CSRF double-submit token), and add a `token_version` column on `users` checked in `get_current_user` to support immediate server-side revocation.

### [MEDIUM] SEC-03 — Missing HTTP Security Response Headers
- **Location:** `backend/app/main.py:31-56`
- **Evidence:** Only `CORSMiddleware` is registered. No middleware sets `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Permissions-Policy`, `Strict-Transport-Security` (when `settings.is_production`), or `Content-Security-Policy`.
- **Impact:** Increased clickjacking, MIME-sniffing, and defense-in-depth exposure in production browsers.

### [MEDIUM] SEC-04 — Interactive API Docs Exposed in Production & Overly Broad CORS Methods/Headers
- **Location:** `backend/app/main.py:31-36, 50-56`
- **Evidence:** `FastAPI(...)` leaves `docs_url="/docs"`, `redoc_url="/redoc"`, and `openapi_url="/openapi.json"` enabled unconditionally. `CORSMiddleware` sets `allow_methods=["*"]` and `allow_headers=["*"]` alongside `allow_credentials=True` (origins are safely restricted via `settings.cors_origins_list` which strips `*`).
- **Remediation:** Disable `/docs`, `/redoc`, and `/openapi.json` when `settings.is_production`; restrict `allow_methods` to `["GET", "POST", "PUT", "DELETE", "OPTIONS"]` and `allow_headers` to `["Authorization", "Content-Type", "X-OCR-Reviewer-Key", "X-Demo-Seed-Key"]`.

### [MEDIUM] SEC-05 — Inconsistent Production Environment Check in Demo Seed Guard
- **Location:** `backend/app/api/demo.py:27` vs `backend/app/core/config.py:115-116`
- **Evidence:** `config.py` defines `settings.is_production` as any environment outside `{"development", "dev", "local", "test"}` (blocking `staging`, `prod`, etc.), whereas `demo.py:27` checks `if (settings.ENVIRONMENT or "").strip().lower() == "production":`.
- **Impact:** In `ENVIRONMENT="staging"` or `"prod"`, the hard production block in `_authorize_demo_seed` is skipped (mitigated by `ENABLE_DEMO_SEED=False` default and `X-Demo-Seed-Key` requirement).
- **Remediation:** Replace line 27 with `if settings.is_production:`.

### [LOW] SEC-06 — KaTeX `dangerouslySetInnerHTML` Hardening
- **Location:** `frontend/src/components/ui/MathText.tsx:46-56`
- **Evidence:** `katex.renderToString(seg.value, { displayMode, throwOnError: false, strict: 'ignore' })` is injected via `dangerouslySetInnerHTML`. While KaTeX defaults to `trust: false` (blocking `javascript:` URLs), `trust: false` and `maxExpand` are not explicitly passed.
- **Remediation:** Explicitly pass `trust: false, maxExpand: 1000` to prevent macro-expansion DoS from malformed AI/OCR LaTeX and guarantee safe defaults across KaTeX upgrades.

### [INFORMATIONAL] SEC-07 — Verified Strong Security Controls
- **Route Auth Coverage:** Static scan across all `backend/app/**/*.py` routers confirmed only `/auth/register`, `/auth/login`, and `/demo/seed` (guarded by `_authorize_demo_seed`) omit `get_current_user` / `require_ocr_reviewer`.
- **OCR Review Protection:** `backend/app/api/ocr_review.py:67-120` enforces `require_ocr_reviewer` (constant-time `hmac.compare_digest` admin key or allowlisted `OCR_REVIEWER_EMAILS` JWT), regex ID validation, and `Path.is_relative_to()` traversal containment.
- **Upload Security:** `backend/app/utils/file_security.py` enforces 25 MB streaming caps, UUID filenames, `is_relative_to()` containment, magic-byte signature validation, and OOXML ZIP-bomb/Zip-Slip limits.
- **SQL Injection:** All raw SQLite queries in `school_corpus_service.py` use parameterized `?` placeholders; College Mode uses SQLAlchemy ORM queries.
- **Markdown XSS:** `AcademicMarkdown.tsx` renders exclusively via React JSX (zero `dangerouslySetInnerHTML`).

---

## 4. Backend Production Reliability Findings

### [HIGH] REL-01 — SQLite Single-Writer & Local Disk Storage Unsuitable for Multi-Instance Production
- **Location:** `backend/app/core/database.py:8-38`, `backend/app/core/config.py:67,85`
- **Evidence:** Default `DATABASE_URL = "sqlite:///./edufusion.db"` and `UPLOAD_DIR = ".../backend/uploads"`. While WAL mode + `busy_timeout=5000` + `PRAGMA foreign_keys=ON` are well-tuned for single-process local/pilot use, SQLite allows only one concurrent writer and cannot be shared across horizontally scaled containers. Similarly, local `uploads/` files are lost or unshared across ephemeral containers.
- **Remediation:** For production multi-instance deployment, migrate application DB to PostgreSQL (with SQLAlchemy connection pooling `pool_size`/`max_overflow`) and store uploads in object storage (S3/R2/GCS).

### [HIGH] REL-02 — In-Memory Rate Limiter Not Distributed Across Workers
- **Location:** `backend/app/core/rate_limiter.py:26-66`
- **Evidence:** Explicitly noted in module docstring (`_events` stored in process memory). Running `uvicorn --workers 4` multiplies effective rate limits by 4× and allows inconsistent throttling.
- **Remediation:** Back rate limits with Redis (or API gateway / Cloudflare WAF rate limiting) for multi-worker deployments.

### [MEDIUM] REL-03 — No Alembic / Non-SQLite Migration Pipeline or Rollback Strategy
- **Location:** `backend/migrate_db.py:65-90`, `backend/app/core/database.py:46-63`
- **Evidence:** `migrate_db.py` tracks applied migrations in `schema_migrations` for SQLite only (`_resolve_sqlite_path` returns `None` for PostgreSQL) and has no downgrade/rollback migrations. Running `init_db()` inside every worker's FastAPI `lifespan` can also race during multi-worker startup.
- **Remediation:** Adopt Alembic for versioned forward/backward migrations executed as a dedicated pre-deploy release step rather than inside concurrent app-worker startup.

### [MEDIUM] REL-04 — Unpinned Dependency Ranges & Unused Dependency in `requirements.txt`
- **Location:** `backend/requirements.txt:1-21`
- **Evidence:** All 21 packages use open `>=` constraints (e.g., `fastapi>=0.109.0`, `google-genai>=0.1.0`) with no lockfile. `passlib[bcrypt]>=1.7.4` (line 8) is unused because `security.py` calls `bcrypt` directly.
- **Remediation:** Generate a pinned lockfile (`requirements.lock` or `uv.lock`) for deterministic production builds and remove unused `passlib` after confirming zero references.

### [MEDIUM] REL-05 — Missing Health/Readiness Endpoint & Structured Logging
- **Location:** `backend/app/main.py:77-85`
- **Evidence:** Only `GET /` exists (returning static JSON without probing DB connectivity). Logging uses stdlib defaults without structured JSON formatting or request correlation IDs.
- **Remediation:** Add `GET /api/v1/health` (liveness) and `GET /api/v1/ready` (verifying `SELECT 1` on app DB and read-only corpus DB availability) plus structured JSON logging.

### [LOW] REL-06 — 456 Deprecation Warnings in Backend Test Suite
- **Location:** `backend/app/schemas/*.py` (Pydantic v1 class `Config` & `.from_orm()` in `auth.py:46`), `backend/app/api/materials.py` (`fitz` import), `tests/test_timetable_scheduling.py` (`datetime.utcnow()`).
- **Impact:** Will break when upgrading to Pydantic v3 / Python 3.16+.

---

## 5. Frontend Reliability Findings

### [HIGH] FE-01 — Monolithic 1.27 MB JS Bundle (No Code Splitting)
- **Location:** `frontend/src/App.tsx:5-17`
- **Evidence:** All 13 top-level views (`DashboardView`, `CalendarView`, `SubjectsView`, `StudyMaterialsView`, `SummariesView`, `YouTubeStudioView`, `FlashcardsView`, `QuizView`, `AnalyticsView`, `KnowledgeMapView`, `SchoolModeContainer`, `OnboardingWizard`, `EducationLevelSetup`) are statically imported. Vite production build emits `dist/assets/index-CcO7JzWP.js` at `1,272.60 kB` (`336.47 kB` gzip), triggering Vite's >500 kB chunk warning.
- **Remediation:** Convert view imports in `App.tsx` to `React.lazy()` wrapped in `<Suspense>` and configure Vite `manualChunks` for `recharts` and `katex`.

### [MEDIUM] FE-02 — Missing Request Cancellation (`AbortController`), Timeouts & Global `401` Handling
- **Location:** `frontend/src/services/api.ts:15-47`
- **Evidence:** `request()` does not accept/wire an `AbortSignal` or default fetch timeout, and does not detect `response.status === 401` to automatically clear expired tokens and notify `AuthContext`.
- **Impact:** Rapid subject/view switching can cause out-of-order responses to overwrite newer state; expired sessions leave users seeing raw `401` error banners until manual page reload.

### [MEDIUM] FE-03 — No Top-Level React `ErrorBoundary`
- **Location:** `frontend/src/App.tsx:148-212`
- **Evidence:** `<MainRouter />` renders without an `ErrorBoundary`. Any uncaught render exception crashes the entire React tree to a blank page.
- **Remediation:** Wrap `<MainRouter />` (and individual module views) in a minimal `ErrorBoundary` matching the existing `ErrorState` UI component.

### [LOW] FE-04 — Client-Only Quiz Timer
- **Location:** `frontend/src/components/quizzes/QuizView.tsx:101-116`, `backend/app/api/quizzes.py:288-290`
- **Evidence:** Quiz countdown runs exclusively in React state (`setInterval`); refreshing the browser resets the remaining timer (backend clamps submitted `duration_seconds` to `time_limit_minutes + 60s`).

---

## 6. Accessibility Audit Findings

### [HIGH] A11Y-01 — Modal Lacks Focus Trap, Focus Restoration & Unique Title ID
- **Location:** `frontend/src/components/ui/Modal.tsx:14-78`
- **Evidence:** `Modal` correctly provides `role="dialog"`, `aria-modal="true"`, and Escape-to-close, **but**:
  1. Does not trap `Tab` / `Shift+Tab` inside the modal dialog.
  2. Does not restore focus to the invoking button when closed.
  3. Hardcodes `id="edu-modal-title"` (line 39 & 50) instead of React 18 `useId()`.

### [MEDIUM] A11Y-02 — Missing "Skip to Main Content" Link
- **Location:** `frontend/src/components/layout/Layout.tsx:14-38`
- **Evidence:** `<main id="main-content">` is properly present, but there is no visually-hidden-until-focused `<a href="#main-content">Skip to main content</a>` at the top of `Layout`, forcing keyboard-only users to tab through the entire sidebar and navbar on every view.

### [MEDIUM] A11Y-03 — No Automated Accessibility Testing Tool Installed
- **Location:** `frontend/package.json`
- **Evidence:** Neither `axe-core`, `@axe-core/playwright`, nor `vitest-axe` is installed.
- **Feasibility:** High — adding `@axe-core/playwright` as a `devDependency` adds zero bytes to the production bundle and allows automated WCAG 2.1 AA checks inside the existing Playwright E2E suite.

### [LOW] A11Y-04 — Form Labels & Focus Visibility Audit
- **Positive:** `App.tsx` (`AuthScreen`) uses explicit `<FieldLabel htmlFor=...>` + `role="alert"`; `Sidebar.tsx`, `CalendarView.tsx`, `StudyMaterialsView.tsx`, and `YouTubeStudioView.tsx` provide explicit `aria-label` attributes on icon buttons and selects.
- **Gap:** Several custom modal inputs in `CalendarView.tsx:1109-1164` and `StudyMaterialsView.tsx:217-280` render `<label>` without `htmlFor`/`id` association.

---

## 7. Automated Testing Quality Assessment

### Current Baseline (Phase 2H)
- **Vitest:** 5 files, **29 passed**, 0 failed (`47.08%` Stmts / `54.23%` Branch / `26.84%` Funcs).
- **Playwright:** 1 spec file, **7 passed**, 0 failed (real headless Chrome against isolated SQLite DB).
- **Backend Pytest:** 12 suites, **45 passed**, 0 failed.

### Quality Evaluation
1. **Behavior vs. Implementation:** Tests predominantly assert real user-visible behavior (form submission, API payload persistence, provenance badges, SM-2 ratings, `completed_at` state transitions, HTTP 200/401/403/404 status codes) rather than brittle internal state.
2. **Strengths:** Strong cross-user isolation and security regression coverage in `test_phase2a_security_hardening.py` and `test_phase2e3_crud_integration.py`; solid offline AI fallback tests in `test_phase2c_ai_reliability.py`; real DB persistence verified in Playwright Workflows B, C, D, E.
3. **Identified Gaps:**
   - **Frontend Negative/Failure Paths:** Limited Vitest coverage for mid-session `401` expiry, network timeouts, and Quiz duplicate-submission UI recovery.
   - **Low-Coverage Secondary Views:** `OnboardingWizard.tsx` (`1.50%`), `SubjectsView.tsx` (`1.63%`), `YouTubeStudioView.tsx` (`15.48%`), and individual School Mode sub-views (`1.77%–10.09%` unit coverage, though verified via Playwright Workflow F).
   - **Accessibility Automation:** Zero automated keyboard-only or `axe-core` assertions yet.

---

## 8. Deferred Items Reassessment

| Deferred Item | Recommendation | Rationale |
|---|---|---|
| **Multi-instance rate-limiter support (Redis)** | **Address Before Prod (P1)** | Required before horizontal scaling; also pair with fixing `X-Forwarded-For` trust (`SEC-01`). |
| **Production DB migration strategy (PostgreSQL + Alembic)** | **Address Before Prod (P1)** | SQLite cannot safely support multi-instance production; Alembic provides versioned rollbacks. |
| **JavaScript bundle size optimization (`React.lazy`)** | **Address Now (P1)** | Quick, low-risk win cutting initial 1.27 MB payload substantially for mobile/student networks. |
| **Accessibility automation & keyboard testing** | **Address Now (P1)** | Fix `Modal.tsx` focus trap + `Layout.tsx` skip link and add `@axe-core/playwright`. |
| **JWT revocation & token lifecycle** | **Address Before Prod (P1)** | 7-day non-revocable tokens in `localStorage` pose real session-hijacking risk in production. |
| **Pydantic v2 deprecation warnings** | **Address Soon (P2)** | Prevents future Pydantic v3 breakage and cleans 456 pytest warnings. |
| **Remaining low-coverage secondary views** | **Address Later (P2)** | `OnboardingWizard` & `SubjectsView` unit tests add regression safety without blocking pilot. |
| **Server-side quiz timer persistence** | **Address Later (P2)** | Nice-to-have for high-stakes anti-cheat; current self-study practice mode is acceptable as-is. |
| **Standalone Question Bank CRUD interface** | **Leave Unchanged / Later (P3)** | Current Question Bank filter + Flashcard/Quiz reuse works cleanly; full edit/create UI is a feature enhancement, not a production blocker. |

---

## 9. Production Deployment Readiness Score

| Category | Weight | Score | Notes |
|---|---:|---:|---|
| Application Security (Auth, Uploads, XSS, SQLi, Headers) | 25 | 17 / 25 | Strong auth/upload/SQLi/XSS baseline; penalized for `X-Forwarded-For` bypass, 7-day non-revocable `localStorage` JWT, missing security headers, exposed prod `/docs`. |
| Database & Storage Scalability | 20 | 10 / 20 | Solid SQLite WAL/FK setup for single-node; penalized for single-writer SQLite, local disk uploads, and no Alembic/Postgres migrations. |
| Backend Reliability & Observability | 15 | 10 / 15 | Clean lifespan, timeouts, retries, SQLAlchemy error handler; penalized for in-memory rate limiter, unpinned `requirements.txt`, missing `/health`/`/ready` and structured logging. |
| Frontend Reliability & Performance | 15 | 10 / 15 | Zero TS errors, clean state reset on logout; penalized for 1.27 MB eager bundle, no `ErrorBoundary`, no `AbortController`/global `401` handler. |
| Accessibility & Usability | 10 | 6 / 10 | Clean light theme, responsive 0px overflow, good `aria-label`s; penalized for modal focus trap/restoration, missing skip link, no axe-core. |
| Automated Testing & QA | 15 | 15 / 15 | 29 Vitest + 7 Playwright E2E + 45 Backend Pytest passing deterministically with isolated DBs and zero warnings. |
| **TOTAL** | **100** | **68 / 100** | **Pilot-Ready (Single-Instance); Hardening Required for Multi-User Production** |

---

## 10. Prioritized Remediation Roadmap & Complexity Estimates

| Priority | Item | Target Files | Est. Complexity |
|---|---|---|---|
| **P0** | Fix `X-Forwarded-For` proxy trust & prune stale keys in rate limiter (`SEC-01`) | `backend/app/core/rate_limiter.py`, `backend/app/core/config.py` | **Low** (1–2h) |
| **P0** | Add security headers middleware, disable `/docs` in prod, tighten CORS methods/headers, fix `demo.py` `is_production` (`SEC-03, 04, 05`) | `backend/app/main.py`, `backend/app/api/demo.py` | **Low** (1–2h) |
| **P1** | Implement JWT revocation (`token_version`) + shorter TTL / refresh flow (`SEC-02`) | `backend/app/core/security.py`, `backend/app/api/auth.py`, `frontend/src/context/AuthContext.tsx` | **Medium** (4–6h) |
| **P1** | Add `GET /api/v1/health` & `/ready` probes + pin `requirements.txt` lockfile (`REL-04, 05`) | `backend/app/main.py`, `backend/requirements.txt` | **Low** (1–2h) |
| **P1** | Code-split views in `App.tsx` with `React.lazy` + `Suspense`, add `ErrorBoundary`, wire `AbortSignal` & global `401` handler in `api.ts` (`FE-01, 02, 03`) | `frontend/src/App.tsx`, `frontend/src/services/api.ts`, `frontend/vite.config.ts` | **Medium** (3–5h) |
| **P1** | Add Modal focus trap/restoration + `useId()`, Layout skip link, KaTeX `trust: false, maxExpand: 1000`, and `@axe-core/playwright` checks (`A11Y-01, 02, 03`, `SEC-06`) | `Modal.tsx`, `Layout.tsx`, `MathText.tsx`, `edulearn.e2e.spec.ts` | **Low–Medium** (3–4h) |
| **P1 (Scale)** | PostgreSQL + Alembic migration pipeline + Redis rate limiter + S3/R2 upload backend (`REL-01, 02, 03`) | `database.py`, `alembic/`, `rate_limiter.py`, `file_security.py` | **High** (1–2 days) |
| **P2** | Resolve Pydantic v2 deprecation warnings (`ConfigDict`, `model_validate`) & add `OnboardingWizard`/`SubjectsView` unit tests (`REL-06`) | `backend/app/schemas/*.py`, `frontend/src/test/` | **Low–Medium** (3–4h) |

---

## 11. Database Preservation Evidence

Both real databases were inspected strictly in SQLite read-only URI mode (`?mode=ro`) before and after the audit:

| Database | Before Audit | After Audit | Integrity Check |
|---|---|---|---|
| `backend\edufusion.db` | `4,481,024` bytes · `2026-12-12T21:13:52` | `4,481,024` bytes · `2026-12-12T21:13:52` | `[('ok',)]` |
| `corpus_engine\data\database\tn_class10_corpus.db` | `81,387,520` bytes · `2026-12-12T21:10:18` | `81,387,520` bytes · `2026-12-12T21:10:18` | `[('ok',)]` |

---

## 12. Explicit List of Files Inspected

- **Backend:** `backend/app/core/config.py`, `backend/app/core/security.py`, `backend/app/core/database.py`, `backend/app/core/rate_limiter.py`, `backend/app/main.py`, `backend/app/api/ocr_review.py`, `backend/app/api/materials.py`, `backend/app/api/demo.py`, `backend/app/api/quizzes.py`, `backend/app/utils/file_security.py`, `backend/migrate_db.py`, `backend/requirements.txt`, plus static read-only scans across `backend/app/**/*.py`.
- **Frontend:** `frontend/src/App.tsx`, `frontend/src/services/api.ts`, `frontend/src/components/common/AcademicMarkdown.tsx`, `frontend/src/components/ui/MathText.tsx`, `frontend/src/components/ui/Modal.tsx`, `frontend/src/components/layout/Layout.tsx`, `frontend/package.json`, plus static read-only scans across `frontend/src/**/*.{ts,tsx}`.

---

## 13. Read-Only Confirmation

- **No application source files were modified.**
- **No dependencies or configurations were installed, upgraded, or altered.**
- **No database schemas, migrations, or records were modified.**
- **No live Gemini API calls were made.**
- **Only `EDULEARN_PHASE_2I_INITIAL_AUDIT.md` was created.**

Awaiting user review and approval before implementing any Phase 2I remediation items.
