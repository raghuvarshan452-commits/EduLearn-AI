# EduLearn AI — Final GitHub Pre-Commit Manifest

**Date:** 2026-12-27  
**Project Directory:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`  
**Git Status:** Not initialized (`.git` absent; no `git init`, `git commit`, or `git push` performed).  
**Total Proposed Files:** **318** (`317` existing candidate files + `GITHUB_FINAL_COMMIT_MANIFEST.md`)  
**Total Candidate Size (excluding this manifest):** **3,852,537 bytes (3.67 MB)**

---

## 1. Included Directories Summary

| Directory | File Count | Purpose |
|---|---:|---|
| `(root)` | 4 | `.gitignore`, `README.md`, `GITHUB_PREPARATION_REPORT.md`, `GITHUB_FINAL_COMMIT_MANIFEST.md` |
| `backend` | 129 | FastAPI backend source, ORM models, schemas, services, `migrate_db.py`, `requirements.txt`, `.env.example`, pytest suites |
| `corpus_engine` | 74 | School Mode ingestion, OCR cleaning, verification & test **source code** (`data/` and `reports/` excluded) |
| `design-reference` | 1 | UI design reference image (`Smart Educaation - Dashboard.png`, 173 KB — optional) |
| `docs` | 40 | `architecture/`, `development/`, and 38 phase/audit/OCR reports in `phase-reports/` (including Phase 1 Audit) |
| `frontend` | 70 | React 18 + TypeScript source, Vitest suites, Playwright E2E, Vite/TS/Tailwind configs, `package.json`, `package-lock.json` |

## 2. Excluded Directories & Artifacts (Ignored via `.gitignore`, Untouched Locally)

- Secrets: `.env`, `.env.*` (except `!.env.example`), `backend/.env`, `frontend/.env`, `*.pem`, `*.key`, `credentials*.json`, `*service_account*.json`
- Databases & Sidecars: `*.db`, `*.sqlite`, `*.sqlite3`, `*.db-journal`, `*.db-wal`, `*.db-shm` (`edufusion.db`, `backend/edufusion.db`, `corpus_engine/data/database/tn_class10_corpus.db`)
- User Uploads: `backend/uploads/`, `uploads/`
- Historical Backups: `audit/backups/`
- Generated Corpus & Batch Reports: `corpus_engine/data/`, `corpus_engine/reports/`, `corpus_engine/.pytest_cache/`, `backend/reports/`
- Dependencies, Build & Test Outputs: `frontend/node_modules/`, `frontend/dist/`, `frontend/coverage/`, `frontend/test-results/`, `frontend/playwright-report/`, `__pycache__/`, `.pytest_cache/`, `.venv/`, `venv/`
- Local Tool/IDE Caches: `.impeccable/`, `.vscode/`, `.idea/`, `*.log`, `*.tmp`, `*.bak`

---

## 3. Empty-File Investigation (Neither Deleted)

### `backend/clean_legacy_summaries.py` (0 bytes)
- **References:** Zero references anywhere in `backend/app/`, `backend/tests/`, or `docs/`.
- **Equivalent Functionality:** Legacy summary provenance handling is already implemented in `backend/migrate_db.py` (Phase 2E.5 idempotent migration assigning `UNKNOWN` to pre-existing summaries) and `backend/app/services/summary_service.py`.
- **Why Empty:** Obsolete 0-byte placeholder left over from an earlier cleanup draft.
- **Recommendation:** **Delete before first commit** once approved (zero runtime or test impact).

### `backend/tests/test_dashboard_real_data.py` (0 bytes)
- **References:** Listed in historical pytest regression command strings in `docs/phase-reports/` and `README.md`, where pytest collected `0` tests from it (the 45 passing backend tests all come from the other 11 suites).
- **Equivalent Tests:** Dashboard real-data logic (`study_capacity`, `topics_mastered_pct`, streak, flashcard stats, recent activity) is covered by `backend/tests/test_phase2e2_flashcard_analytics.py`, `backend/tests/test_phase2e6_e2e_workflows.py`, and `frontend/src/test/components.core.test.tsx`.
- **Why Empty:** Unpopulated 0-byte test file.
- **Recommendation:** **Delete before first commit** once approved and remove its filename from pytest command examples in `README.md` and `docs/development/LOCAL_SETUP_AND_TESTING.md`.

---

## 4. Backend Reports Investigation (`backend/reports/`)

- **Contents:** `initial_20_question_sample_report.md` (32,957 bytes) and `initial_20_question_sample_report.json` (55,231 bytes).
- **Classification:** Generated local batch outputs from `backend/run_school_answer_batch.py` containing textbook questions and guide answers extracted from the Class 10 corpus.
- **Action Taken:** Added `backend/reports/` to `.gitignore` so textbook/guide excerpts are excluded from Git while remaining preserved locally. Neither file was moved to `docs/phase-reports/` or deleted.

---

## 5. Documentation & `audit/reports/` Review

- **`audit/reports/EDULEARN_PHASE_1_AUDIT_REPORT.md` (34,960 bytes):** Moved into `docs/phase-reports/EDULEARN_PHASE_1_AUDIT_REPORT.md` (now 38 reports in `docs/phase-reports/`, covering Phase 1 through Phase 2I plus School Mode Phases 0–5 and Tamil OCR benchmarks).
- **Duplicates:** None detected in `docs/phase-reports/`.
- **Outdated Branding (`EduFusion`) / Demo Passwords:** 0 hits in `docs/phase-reports/`.
- **Local Workstation Paths (`C:\Users\raghu\...`):** Present in 32 historical phase reports as audit metadata. Per instructions, technical reports were not rewritten; if publishing publicly, you may optionally sanitize `C:\Users\raghu\` to `<workspace>` prior to pushing.

---

## 6. `.gitignore` Validation (`git check-ignore -v` in Isolated Temp Dir)

Tested without initializing `.git` in the project directory (copied `.gitignore` to a temporary `%TEMP%` folder, ran `git check-ignore -v --no-index`, and removed the temp folder):

| Path | Expected | Actual `git check-ignore -v` Result | Status |
|---|---|---|---|
| `backend/.env` | Ignored | `.gitignore:9:backend/.env` | **PASS** |
| `backend/.env.example` | Allowed | `.gitignore:11:!backend/.env.example` (negated) | **PASS** |
| `frontend/.env` | Ignored | `.gitignore:12:frontend/.env` | **PASS** |
| `frontend/.env.example` | Allowed | `.gitignore:14:!frontend/.env.example` (negated) | **PASS** |
| `backend/edufusion.db` | Ignored | `.gitignore:45:*.db` | **PASS** |
| `corpus_engine/data/database/tn_class10_corpus.db` | Ignored | `.gitignore:61:corpus_engine/data/` | **PASS** |
| `frontend/node_modules/` | Ignored | `.gitignore:36:node_modules/` | **PASS** |
| `frontend/dist/` | Ignored | `.gitignore:37:frontend/dist/` | **PASS** |
| `frontend/coverage/` | Ignored | `.gitignore:38:frontend/coverage/` | **PASS** |
| `backend/uploads/` | Ignored | `.gitignore:54:uploads/` | **PASS** |
| `audit/backups/` | Ignored | `.gitignore:57:audit/backups/` | **PASS** |

---

## 7. Deep Secret Scan Results

- **Checked:** Google API keys (`AIza...`), `sk-...` keys, PEM private keys, AWS access keys (`AKIA...`), GitHub PATs (`gh[pousr]_...`), literal JWTs (`eyJ...`), connection strings with credentials, and hardcoded `GEMINI_API_KEY`/`ANTHROPIC_API_KEY`/`AWS_SECRET_ACCESS_KEY` assignments across all candidate text/source/docs files.
- **Real Secrets Found:** **0**.
- **Single Pattern Match (Verified Benign Test Fixture):** `backend/tests/test_phase2b_backend_stability.py:126` — synthetic dummy PostgreSQL URL string inside `assert _resolve_sqlite_path(...) is None` unit test. Zero real credentials.

---

## 8. Database Preservation Evidence

| Database | Size (bytes) | Last Modified | Integrity Check (`?mode=ro`) |
|---|---:|---|---|
| `backend\edufusion.db` | `4,481,024` | `2026-12-12T21:13:52` | `[('ok',)]` |
| `corpus_engine\data\database\tn_class10_corpus.db` | `81,387,520` | `2026-12-12T21:10:18` | `[('ok',)]` |

---

## 9. Complete Proposed File Manifest (318 Files)

Confirmed: zero databases, uploads, `.env` secrets, `node_modules`, build/coverage outputs, backups, or generated corpus files appear below.

```text
.gitignore (1413 B)
GITHUB_PREPARATION_REPORT.md (8329 B)
README.md (10321 B)
backend/.env.example (1946 B)
backend/app/api/ai_coach.py (2874 B)
backend/app/api/analytics.py (13496 B)
backend/app/api/auth.py (4656 B)
backend/app/api/calendar.py (13962 B)
backend/app/api/dashboard.py (12319 B)
backend/app/api/demo.py (14109 B)
backend/app/api/exams.py (13098 B)
backend/app/api/flashcards.py (14853 B)
backend/app/api/knowledge_map.py (1562 B)
backend/app/api/materials.py (11075 B)
backend/app/api/ocr_review.py (18760 B)
backend/app/api/question_bank.py (14808 B)
backend/app/api/quizzes.py (18250 B)
backend/app/api/school.py (29524 B)
backend/app/api/summaries.py (13367 B)
backend/app/core/config.py (5775 B)
backend/app/core/database.py (2289 B)
backend/app/core/rate_limiter.py (3701 B)
backend/app/core/security.py (4607 B)
backend/app/core/time_utils.py (769 B)
backend/app/main.py (3387 B)
backend/app/models/__init__.py (1058 B)
backend/app/models/models.py (27279 B)
backend/app/models/school_models.py (6684 B)
backend/app/schemas/__init__.py (1013 B)
backend/app/schemas/analytics.py (1773 B)
backend/app/schemas/auth.py (2536 B)
backend/app/schemas/calendar.py (2547 B)
backend/app/schemas/coach.py (1056 B)
backend/app/schemas/dashboard.py (1759 B)
backend/app/schemas/exam.py (2252 B)
backend/app/schemas/exam_notes.py (8158 B)
backend/app/schemas/flashcard.py (1815 B)
backend/app/schemas/material.py (1256 B)
backend/app/schemas/material_verification.py (2874 B)
backend/app/schemas/question_bank.py (2852 B)
backend/app/schemas/quiz.py (3225 B)
backend/app/schemas/school.py (2758 B)
backend/app/schemas/summary.py (898 B)
backend/app/schemas/topic_knowledge.py (5666 B)
backend/app/schemas/topic_profile.py (1684 B)
backend/app/services/__init__.py (237 B)
backend/app/services/adaptive_engine.py (45563 B)
backend/app/services/ai_output_validator.py (6047 B)
backend/app/services/ai_service.py (19586 B)
backend/app/services/claude_service.py (109064 B)
backend/app/services/content_quality.py (8996 B)
backend/app/services/document_parser.py (23713 B)
backend/app/services/exam_note_generator.py (27764 B)
backend/app/services/explainable_ai.py (2702 B)
backend/app/services/flashcard_engine.py (18463 B)
backend/app/services/gemini_service.py (31710 B)
backend/app/services/knowledge_map_service.py (16927 B)
backend/app/services/learning_metrics_service.py (15265 B)
backend/app/services/material_verification_service.py (22672 B)
backend/app/services/math_answer_verifier.py (25924 B)
backend/app/services/ocr_service.py (2989 B)
backend/app/services/prompts/__init__.py (843 B)
backend/app/services/prompts/detailed_notes.py (2864 B)
backend/app/services/prompts/exam_notes.py (2060 B)
backend/app/services/prompts/flashcard_generation.py (3449 B)
backend/app/services/prompts/quick_revision.py (1583 B)
backend/app/services/prompts/quiz_generation.py (1906 B)
backend/app/services/prompts/stage1_knowledge.py (7488 B)
backend/app/services/prompts/study_coach.py (1938 B)
backend/app/services/quality_control.py (10894 B)
backend/app/services/question_bank_service.py (22869 B)
backend/app/services/question_formatter.py (8686 B)
backend/app/services/quiz_engine.py (26599 B)
backend/app/services/school_answer_intelligence_service.py (54458 B)
backend/app/services/school_corpus_service.py (28332 B)
backend/app/services/school_grounding_service.py (29777 B)
backend/app/services/summary_cache_service.py (2337 B)
backend/app/services/topic_boundary_service.py (9403 B)
backend/app/utils/__init__.py (149 B)
backend/app/utils/date_utils.py (2071 B)
backend/app/utils/file_security.py (8393 B)
backend/app/youtube_learning/__init__.py (72 B)
backend/app/youtube_learning/chunking_service.py (2025 B)
backend/app/youtube_learning/doubt_service.py (6722 B)
backend/app/youtube_learning/flashcard_quiz_service.py (12040 B)
backend/app/youtube_learning/knowledge_map_service.py (8370 B)
backend/app/youtube_learning/question_generation_service.py (8303 B)
backend/app/youtube_learning/router.py (29048 B)
backend/app/youtube_learning/schemas.py (4960 B)
backend/app/youtube_learning/summary_service.py (11997 B)
backend/app/youtube_learning/transcript_cleaner.py (2243 B)
backend/app/youtube_learning/transcript_filter.py (4180 B)
backend/app/youtube_learning/transcript_service.py (8748 B)
backend/app/youtube_learning/validation_service.py (3003 B)
backend/app/youtube_learning/video_service.py (3922 B)
backend/clean_legacy_summaries.py (0 B)
backend/migrate_db.py (23234 B)
backend/requirements.txt (399 B)
backend/run_school_answer_batch.py (16656 B)
backend/tests/test_adaptive_engine.py (5892 B)
backend/tests/test_adaptive_quiz_rebuild.py (6734 B)
backend/tests/test_calendar_capacity_refinement.py (5262 B)
backend/tests/test_dashboard_real_data.py (0 B)
backend/tests/test_education_level_and_quality.py (8228 B)
backend/tests/test_final_ai_grounding_validation.py (14877 B)
backend/tests/test_flashcards_rebuild.py (6521 B)
backend/tests/test_gemini_service.py (6623 B)
backend/tests/test_material_verification.py (7397 B)
backend/tests/test_phase0_stabilization.py (29454 B)
backend/tests/test_phase1.py (4859 B)
backend/tests/test_phase2.py (4793 B)
backend/tests/test_phase2a_security_hardening.py (13938 B)
backend/tests/test_phase2b_backend_stability.py (12631 B)
backend/tests/test_phase2c_ai_reliability.py (22705 B)
backend/tests/test_phase2e1_coach_calendar.py (9664 B)
backend/tests/test_phase2e2_flashcard_analytics.py (15511 B)
backend/tests/test_phase2e3_crud_integration.py (12085 B)
backend/tests/test_phase2e3_flashcard_review_migration.py (9983 B)
backend/tests/test_phase2e4_youtube_knowledge_map.py (17526 B)
backend/tests/test_phase2e5_summary_question_bank.py (35679 B)
backend/tests/test_phase2e6_e2e_workflows.py (22996 B)
backend/tests/test_phase3.py (7060 B)
backend/tests/test_phase4_school_mode.py (10081 B)
backend/tests/test_phase5_system.py (9418 B)
backend/tests/test_question_fidelity_and_ai_first.py (7248 B)
backend/tests/test_school_answer_intelligence.py (16536 B)
backend/tests/test_smart_summaries_v2.py (5198 B)
backend/tests/test_smart_summary_rebuild.py (9268 B)
backend/tests/test_summary_grounding.py (4430 B)
backend/tests/test_textbook_grounding_audit.py (7429 B)
backend/tests/test_timetable_scheduling.py (6017 B)
backend/tests/test_youtube_studio.py (14015 B)
corpus_engine/README.md (3288 B)
corpus_engine/classifiers/metadata_classifier.py (11439 B)
corpus_engine/config/ocr_config.py (1306 B)
corpus_engine/config/settings.py (6447 B)
corpus_engine/deduplication/deduplicator.py (7108 B)
corpus_engine/exporters/exporter.py (2603 B)
corpus_engine/exporters/textbook_exporter.py (9860 B)
corpus_engine/extractors/ocr_interface.py (1662 B)
corpus_engine/extractors/ocr_providers.py (22481 B)
corpus_engine/extractors/pdf_extractor.py (13832 B)
corpus_engine/intelligence/chapter_mapper.py (7938 B)
corpus_engine/intelligence/duplicate_concept_analyzer.py (8929 B)
corpus_engine/intelligence/exam_intelligence.py (18241 B)
corpus_engine/intelligence/question_normalizer.py (3869 B)
corpus_engine/ocr_cleaning/__init__.py (365 B)
corpus_engine/ocr_cleaning/ocr_artifact_cleaner.py (27699 B)
corpus_engine/ocr_cleaning/reprocess_corpus_artifacts.py (16235 B)
corpus_engine/ocr_verification/__init__.py (1219 B)
corpus_engine/ocr_verification/discover_math_answer_keys.py (6147 B)
corpus_engine/ocr_verification/ground_truth_evaluator.py (14063 B)
corpus_engine/ocr_verification/ground_truth_manager.py (15170 B)
corpus_engine/ocr_verification/integrate_ex320_official_keys.py (5478 B)
corpus_engine/ocr_verification/layout_region_extractor.py (9337 B)
corpus_engine/ocr_verification/math_expression_validator.py (6924 B)
corpus_engine/ocr_verification/math_ocr_engine.py (13123 B)
corpus_engine/ocr_verification/multi_engine_verifier.py (6953 B)
corpus_engine/ocr_verification/official_answer_key_manager.py (5436 B)
corpus_engine/ocr_verification/pilot_validation_manager.py (29940 B)
corpus_engine/ocr_verification/prepare_pilot_review_assets.py (2621 B)
corpus_engine/ocr_verification/preserve_and_validate_gt20.py (9089 B)
corpus_engine/ocr_verification/promote_p164_verified_mcqs.py (7227 B)
corpus_engine/ocr_verification/recover_ex320_official_key.py (9890 B)
corpus_engine/ocr_verification/recover_maths_p164_mcqs.py (15944 B)
corpus_engine/ocr_verification/recover_rejected_math_pages.py (6338 B)
corpus_engine/ocr_verification/run_30_page_pilot.py (26983 B)
corpus_engine/ocr_verification/run_50_question_benchmark.py (17170 B)
corpus_engine/ocr_verification/run_small_cross_subject_pilot.py (8264 B)
corpus_engine/ocr_verification/tamil_mcq_extractor.py (8391 B)
corpus_engine/ocr_verification/tamil_question_validator.py (10056 B)
corpus_engine/ocr_verification/verify_all_8_ex320_answers.py (4110 B)
corpus_engine/ocr_verification/verify_p164_promotion_and_ai.py (2691 B)
corpus_engine/ocr_verification/verify_p164_rendered_ui.py (3621 B)
corpus_engine/processors/answer_guide_engine.py (27392 B)
corpus_engine/processors/answer_verification_engine.py (11855 B)
corpus_engine/processors/chapter_topic_enricher.py (16503 B)
corpus_engine/processors/cross_medium_linker.py (2704 B)
corpus_engine/processors/database.py (27334 B)
corpus_engine/processors/formula_safeguards.py (3771 B)
corpus_engine/processors/guide_matcher.py (6256 B)
corpus_engine/processors/pipeline.py (7450 B)
corpus_engine/processors/question_extractor.py (9679 B)
corpus_engine/processors/tamil_ocr_validator.py (6611 B)
corpus_engine/processors/tamil_recovery_engine.py (42273 B)
corpus_engine/processors/tamil_textbook_integrator.py (46490 B)
corpus_engine/processors/textbook_parser.py (22988 B)
corpus_engine/requirements.txt (43 B)
corpus_engine/run.py (5103 B)
corpus_engine/run_phase5.py (4099 B)
corpus_engine/run_tamil_recovery.py (4474 B)
corpus_engine/scanners/inventory_scanner.py (1997 B)
corpus_engine/tests/test_controlled_pilot.py (4882 B)
corpus_engine/tests/test_corpus_engine.py (10214 B)
corpus_engine/tests/test_ground_truth_and_layout.py (8095 B)
corpus_engine/tests/test_math_answer_verifier.py (5989 B)
corpus_engine/tests/test_math_ocr_recovery.py (7729 B)
corpus_engine/tests/test_ocr_artifact_cleaner.py (9689 B)
corpus_engine/tests/test_official_answer_key_and_tamil_hygiene.py (8728 B)
corpus_engine/tests/test_phase2_textbook_intelligence.py (10687 B)
corpus_engine/tests/test_phase3_exam_intelligence.py (6475 B)
corpus_engine/tests/test_phase5_answer_intelligence.py (9312 B)
corpus_engine/tests/test_pilot_human_validation.py (8460 B)
corpus_engine/tests/test_tamil_content_recovery.py (5092 B)
corpus_engine/tests/test_tamil_ocr_verification.py (8758 B)
corpus_engine/validators/quality_validator.py (5840 B)
design-reference/Smart Educaation - Dashboard.png (173874 B)
docs/architecture/CORPUS_PROVISIONING.md (2314 B)
docs/development/LOCAL_SETUP_AND_TESTING.md (2306 B)
docs/phase-reports/EDULEARN_PHASE_1_AUDIT_REPORT.md (34960 B)
docs/phase-reports/EDULEARN_PHASE_2A_SECURITY_REPORT.md (22257 B)
docs/phase-reports/EDULEARN_PHASE_2B_BACKEND_STABILITY_REPORT.md (16334 B)
docs/phase-reports/EDULEARN_PHASE_2C_AI_RELIABILITY_REPORT.md (17482 B)
docs/phase-reports/EDULEARN_PHASE_2D_COLLEGE_INTEGRATION_AUDIT.md (22626 B)
docs/phase-reports/EDULEARN_PHASE_2E1_COACH_CALENDAR_REPORT.md (6392 B)
docs/phase-reports/EDULEARN_PHASE_2E2_FLASHCARD_ANALYTICS_REPORT.md (11253 B)
docs/phase-reports/EDULEARN_PHASE_2E3_CRUD_INTEGRATION_REPORT.md (10151 B)
docs/phase-reports/EDULEARN_PHASE_2E3_FINAL_REGRESSION_REPORT.md (4919 B)
docs/phase-reports/EDULEARN_PHASE_2E3_MIGRATION_VERIFICATION_REPORT.md (7388 B)
docs/phase-reports/EDULEARN_PHASE_2E4_RELATIONSHIP_ACCURACY_REPORT.md (8062 B)
docs/phase-reports/EDULEARN_PHASE_2E4_YOUTUBE_KNOWLEDGE_MAP_REPORT.md (9859 B)
docs/phase-reports/EDULEARN_PHASE_2E5_PROVENANCE_CORRECTION_REPORT.md (7878 B)
docs/phase-reports/EDULEARN_PHASE_2E5_SUMMARY_QUESTION_BANK_REPORT.md (14851 B)
docs/phase-reports/EDULEARN_PHASE_2E6_END_TO_END_INTEGRATION_REPORT.md (12443 B)
docs/phase-reports/EDULEARN_PHASE_2E6_INTEGRATION_AUDIT.md (10009 B)
docs/phase-reports/EDULEARN_PHASE_2F_FRONTEND_FUNCTIONAL_VERIFICATION_REPORT.md (16533 B)
docs/phase-reports/EDULEARN_PHASE_2G_AUTOMATED_FRONTEND_TESTING_REPORT.md (20762 B)
docs/phase-reports/EDULEARN_PHASE_2G_TESTING_ARCHITECTURE_AUDIT.md (4640 B)
docs/phase-reports/EDULEARN_PHASE_2H_COMPLETE_WORKFLOW_VERIFICATION_REPORT.md (11687 B)
docs/phase-reports/EDULEARN_PHASE_2H_INITIAL_AUDIT.md (5231 B)
docs/phase-reports/EDULEARN_PHASE_2I_INITIAL_AUDIT.md (23765 B)
docs/phase-reports/FINAL_20_PAGE_TAMIL_OCR_BENCHMARK_REPORT.md (5914 B)
docs/phase-reports/FINAL_AI_GROUNDING_VALIDATION.md (10520 B)
docs/phase-reports/OCR_ARTIFACT_CLEANING_REPORT.md (5612 B)
docs/phase-reports/PHASE_0_STABILIZATION_REPORT.md (18025 B)
docs/phase-reports/PHASE_1_CORPUS_REPORT.md (9667 B)
docs/phase-reports/PHASE_2_TEXTBOOK_INTELLIGENCE_REPORT.md (9599 B)
docs/phase-reports/PHASE_3_EXAM_INTELLIGENCE_REPORT.md (8336 B)
docs/phase-reports/PHASE_4_SCHOOL_MODE_INTEGRATION_REPORT.md (8413 B)
docs/phase-reports/PHASE_5_ACADEMIC_CONTENT_COMPLETION_REPORT.md (14128 B)
docs/phase-reports/TAMIL_30_PAGE_PILOT_REPORT.md (13561 B)
docs/phase-reports/TAMIL_GROUND_TRUTH_VALIDATION_REPORT.md (5459 B)
docs/phase-reports/TAMIL_MATH_OCR_RECOVERY_REPORT.md (6287 B)
docs/phase-reports/TAMIL_MEDIUM_AVAILABILITY_DIAGNOSTIC_REPORT.md (6732 B)
docs/phase-reports/TAMIL_OCR_50_QUESTION_BENCHMARK_REPORT.md (10023 B)
docs/phase-reports/TAMIL_OCR_BENCHMARK_REPORT.md (8727 B)
docs/phase-reports/TEXTBOOK_GROUNDING_QUALITY_AUDIT.md (24154 B)
frontend/dev-server.js (458 B)
frontend/e2e/edulearn.e2e.spec.ts (25053 B)
frontend/index.html (1259 B)
frontend/package-lock.json (182856 B)
frontend/package.json (1200 B)
frontend/playwright.config.ts (643 B)
frontend/postcss.config.js (86 B)
frontend/src/App.tsx (7465 B)
frontend/src/components/analytics/AnalyticsView.tsx (40903 B)
frontend/src/components/calendar/CalendarView.tsx (56334 B)
frontend/src/components/common/AcademicMarkdown.tsx (8448 B)
frontend/src/components/common/AccountSettingsModal.tsx (5939 B)
frontend/src/components/common/EventDateCard.tsx (1757 B)
frontend/src/components/common/FocusTimerModal.tsx (4695 B)
frontend/src/components/common/MetricPillCard.tsx (1704 B)
frontend/src/components/common/MiniCalendarStrip.tsx (3882 B)
frontend/src/components/common/Scene3D.tsx (13256 B)
frontend/src/components/common/StudyActivityChart.tsx (8360 B)
frontend/src/components/common/TaskPill.tsx (1948 B)
frontend/src/components/dashboard/DashboardView.tsx (23921 B)
frontend/src/components/demo/DemoWalkthroughBar.tsx (2364 B)
frontend/src/components/flashcards/FlashcardsView.tsx (31459 B)
frontend/src/components/knowledge_map/KnowledgeMapView.tsx (17568 B)
frontend/src/components/layout/Layout.tsx (1751 B)
frontend/src/components/layout/Navbar.tsx (13169 B)
frontend/src/components/layout/Sidebar.tsx (15089 B)
frontend/src/components/materials/StudyMaterialsView.tsx (36151 B)
frontend/src/components/onboarding/EducationLevelSetup.tsx (6536 B)
frontend/src/components/onboarding/OnboardingWizard.tsx (22010 B)
frontend/src/components/quizzes/QuizView.tsx (44313 B)
frontend/src/components/school/BookBackPracticeView.tsx (34684 B)
frontend/src/components/school/ImportantQuestionsView.tsx (12292 B)
frontend/src/components/school/SchoolDashboardView.tsx (18992 B)
frontend/src/components/school/SchoolModeContainer.tsx (3240 B)
frontend/src/components/school/SchoolPlannerView.tsx (24036 B)
frontend/src/components/school/SchoolProfileView.tsx (11038 B)
frontend/src/components/school/SchoolSubjectsView.tsx (20660 B)
frontend/src/components/subjects/SubjectsView.tsx (20091 B)
frontend/src/components/summaries/SummariesView.tsx (68542 B)
frontend/src/components/ui/Badge.tsx (1637 B)
frontend/src/components/ui/Button.tsx (2993 B)
frontend/src/components/ui/Card.tsx (1917 B)
frontend/src/components/ui/Input.tsx (3142 B)
frontend/src/components/ui/MathText.tsx (2029 B)
frontend/src/components/ui/Modal.tsx (2341 B)
frontend/src/components/ui/PageHeader.tsx (962 B)
frontend/src/components/ui/ProgressBar.tsx (1296 B)
frontend/src/components/ui/States.tsx (3655 B)
frontend/src/components/ui/Tabs.tsx (1902 B)
frontend/src/components/ui/Toast.tsx (2843 B)
frontend/src/components/ui/Tooltip.tsx (1134 B)
frontend/src/components/ui/index.ts (861 B)
frontend/src/components/youtube/YouTubeStudioView.tsx (80567 B)
frontend/src/context/AppContext.tsx (5654 B)
frontend/src/context/AuthContext.tsx (3023 B)
frontend/src/index.css (3821 B)
frontend/src/main.tsx (247 B)
frontend/src/services/api.ts (18061 B)
frontend/src/test/api.test.ts (3760 B)
frontend/src/test/components.core.test.tsx (10292 B)
frontend/src/test/components.coverage.test.tsx (17712 B)
frontend/src/test/components.modules.test.tsx (10480 B)
frontend/src/test/contexts.test.tsx (4393 B)
frontend/src/test/setup.ts (1365 B)
frontend/src/types/index.ts (16753 B)
frontend/src/utils/dateUtils.ts (2096 B)
frontend/tailwind.config.js (4365 B)
frontend/tsconfig.json (531 B)
frontend/vite.config.ts (326 B)
frontend/vitest.config.ts (541 B)
GITHUB_FINAL_COMMIT_MANIFEST.md (this file)
```
