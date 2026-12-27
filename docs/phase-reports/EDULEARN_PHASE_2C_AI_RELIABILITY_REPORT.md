# EduLearn AI — Phase 2C: AI Service Reliability and Grounding Report

**Date:** 2026-12-26  
**Project:** EduLearn AI (`C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`)  
**Baseline Reports:**
- [EDULEARN_PHASE_1_AUDIT_REPORT.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/audit/reports/EDULEARN_PHASE_1_AUDIT_REPORT.md)
- [EDULEARN_PHASE_2A_SECURITY_REPORT.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/EDULEARN_PHASE_2A_SECURITY_REPORT.md)
- [EDULEARN_PHASE_2B_BACKEND_STABILITY_REPORT.md](file:///c:/Users/raghu/.gemini/antigravity/scratch/edufusion_ai/EDULEARN_PHASE_2B_BACKEND_STABILITY_REPORT.md)

**Pre-Change Backup Checkpoint:** `audit/backups/phase2c_pre_ai_reliability/` (15 original files preserved)

---

## 1. Executive Summary

Phase 2C hardened EduLearn AI's Gemini client reliability, eliminated misleading fallback contamination in Smart Summaries and Quiz distractors, replaced unreliable cache keys with content-addressed SHA-256 hashing, fixed multi-topic quiz mastery attribution, added timer-expiry auto-submission and daily-capacity enforcement on adaptive revision tasks, reduced YouTube Studio's sequential Gemini calls from up to 9 down to 3 (in 2 sequential stages) with partial-failure isolation, and introduced reusable output validation and `SOURCE_VERIFIED` vs `AI_ENRICHED` provenance enforcement.

All 148 executed automated tests (including 9 new mocked Phase 2C tests with zero live Gemini calls, Phase 2A security, Phase 2B stability, College Mode, YouTube Studio, School Mode Answer Intelligence, Tamil OCR, SymPy Math Verifier, and Exercise 3.20 suites) passed with **0 failures**, and frontend TypeScript verification (`npx tsc --noEmit`) passed with **0 errors**. Both `backend/edufusion.db` and the read-only corpus database `corpus_engine/data/database/tn_class10_corpus.db` remained completely untouched.

---

## 2. Issues Discovered During Current Inspection

1. **Competing Gemini Clients & Missing Reliability Controls:** `AIService._call_gemini` (`ai_service.py`) and `ExamNoteGeneratorService._call_gemini_json` (`exam_note_generator.py`) instantiated separate `genai.Client(...)` objects directly instead of routing through `GeminiAIService`. None configured HTTP timeouts, transient-error retries with backoff/jitter, `Retry-After` handling, error classification, or secret redaction in logs.
2. **Smart Summary Fallback Contamination (`exam_note_generator.py`):** `_generate_deterministic_academic_model()` injected hardcoded Artificial Intelligence essays and generic CS boilerplate (`"Layered Modularity"`, `"Deterministic Execution"`, `"Autonomous Systems"`, `"rational agent"`) tagged `source_status="SOURCE_VERIFIED"` into unrelated subjects (e.g., History or Biology) whenever Gemini was unavailable.
3. **Broken Summary Cache Key (`summary_cache_service.py`):** `compute_source_hash()` read nonexistent attribute `m.uploaded_at` (actual column is `upload_date`) and hashed only `len(extracted_text)` instead of the actual text content. `compute_cache_key()` also omitted `mode` and `user_id`.
4. **CS/BIOS Distractor Contamination (`quiz_engine.py`):** `_DOMAIN_DISTRACTORS` injected hardcoded CS/BIOS distractors (`"A manual hardware jumper configuration used exclusively during BIOS initialization"`, `"Replacing network routing protocols..."`) into non-CS quizzes.
5. **Multi-Topic Quiz Mastery Misattribution & Daily Capacity Bypass (`quizzes.py`, `adaptive_engine.py`):**
   - Multi-topic quizzes tagged every `QuizQuestion.topic_name` with `"All Topics"` instead of the source topic.
   - `adapt_calendar_on_quiz_performance()` fell back to `sub_topics[-1]` when `quiz.topic_id is None`, attributing all questions to a single arbitrary topic.
   - Adaptive revision (`45m`) and re-quiz (`30m`) tasks were unconditionally inserted on `tomorrow` and `day_after` without checking the student's daily study capacity or deduplicating existing tasks.
6. **Quiz Timer Expiry (`QuizView.tsx`):** The countdown timer stopped at `0` without auto-submitting the student's saved answers.
7. **YouTube Studio 9 Sequential Gemini Calls (`summary_service.py`, `router.py`):** A single multi-chunk lecture analysis invoked up to 6 sequential per-chunk Gemini noise-removal calls (duplicating local `clean_academic_sentences`) + 1 Smart Notes call + 1 sequential Exam Questions call + 1 sequential Knowledge Map call (up to 9 sequential calls), without partial-failure isolation between independent post-notes stages.
8. **Missing Shared Output Validation (`ai_output_validator.py`):** No shared utility existed to deduplicate near-duplicate questions, validate mark classifications, or downgrade ungrounded `SOURCE_VERIFIED` claims to `AI_ENRICHED`.

---

## 3. Root Causes

- Early rapid feature iterations created separate `genai.Client` helpers and hardcoded domain demo fallbacks for CS/AI subjects without abstracting transport reliability, content hashing, or cross-subject grounding.
- Multi-topic quizzes and adaptive rescheduling were added on top of single-topic assumptions (`quiz.topic_id` and fixed `tomorrow`/`day_after` dates).
- YouTube Studio sequentially chained chunk-cleaning LLM calls even when transcripts were already small enough for single-pass synthesis after local noise filtering.

---

## 4. Files Modified and Created

### Modified Files (11)
1. `backend/app/core/config.py`
2. `backend/app/services/gemini_service.py`
3. `backend/app/services/ai_service.py`
4. `backend/app/services/summary_cache_service.py`
5. `backend/app/services/exam_note_generator.py`
6. `backend/app/api/summaries.py`
7. `backend/app/services/quiz_engine.py`
8. `backend/app/api/quizzes.py`
9. `backend/app/services/adaptive_engine.py`
10. `backend/app/youtube_learning/summary_service.py`
11. `backend/app/youtube_learning/question_generation_service.py`
12. `backend/app/youtube_learning/router.py`
13. `frontend/src/components/quizzes/QuizView.tsx` *(minimal 7-line timer auto-submit hook only; no UI redesign)*

### Newly Created Files (2)
1. `backend/app/services/ai_output_validator.py`
2. `backend/tests/test_phase2c_ai_reliability.py`

---

## 5. Backup Checkpoint Details

Backup directory: `audit/backups/phase2c_pre_ai_reliability/` (15 files preserved prior to modification):
- `backend/app/core/config.py`
- `backend/app/services/gemini_service.py`
- `backend/app/services/summary_cache_service.py`
- `backend/app/services/exam_note_generator.py`
- `backend/app/services/ai_service.py`
- `backend/app/services/quiz_engine.py`
- `backend/app/services/adaptive_engine.py`
- `backend/app/api/summaries.py`
- `backend/app/api/quizzes.py`
- `backend/app/youtube_learning/router.py`
- `backend/app/youtube_learning/summary_service.py`
- `backend/app/youtube_learning/question_generation_service.py`
- `backend/app/youtube_learning/knowledge_map_service.py`
- `backend/app/youtube_learning/validation_service.py`
- `frontend/src/components/quizzes/QuizView.tsx`

---

## 6. Gemini Client Improvements

- **Single Centralized Client:** Routed `AIService._call_gemini` and `ExamNoteGeneratorService._call_gemini_json` through `GeminiAIService`.
- **Environment-Driven Configuration (`config.py`):** Added `GEMINI_TIMEOUT_SECONDS=45.0`, `GEMINI_MAX_RETRIES=3`, `GEMINI_RETRY_BASE_DELAY_SECONDS=1.0`, `GEMINI_RETRY_MAX_DELAY_SECONDS=16.0`.
- **HTTP Timeouts:** Configured `types.HttpOptions(timeout=int(settings.GEMINI_TIMEOUT_SECONDS * 1000))` on `genai.Client`.
- **Controlled Retry with Exponential Backoff + Jitter:** Retries strictly transient failures (`TimeoutError`, `ConnectionError`, HTTP 408/429/500/502/503/504) while respecting `Retry-After` headers.
- **No Retries on Permanent Errors:** Immediately halts on 400/401/403/404/422, authentication errors, unavailable models, and billing/daily quota exhaustion.
- **Secret-Safe Logging & Empty/Malformed Handling:** `_sanitize_error_message()` redacts API keys (`AIza...`) and Bearer tokens; empty model outputs and malformed JSON record structured `last_error_info` categories (`empty_response`, `malformed_json`).

---

## 7. Smart Summary Improvements

- **Eliminated Fallback Contamination:** Removed all hardcoded AI/CS/DFS/architecture boilerplate from `ExamNoteGeneratorService._generate_deterministic_academic_model()`. When Gemini is unavailable, it extracts only real definitions, bullet points, and factual sentences directly from `retrieved_chunks`, tagged `SOURCE_VERIFIED` with real file/page citations and `has_ai_enrichment=False`, or clearly reports insufficient source material.
- **Content-Addressed Cache Key (`summary_cache_service.py`):** Computes a SHA-256 digest of the actual normalized `extracted_text` (plus `file_name`, `file_size`, `upload_date`, and `id`) combined with `user_id`, `subject_id`, `unit_name`, `topic_id`, `mode`, `PROMPT_VERSION`, and `MODEL_VERSION`. Same-length text edits now reliably invalidate the cache, and different modes/users cannot collide.
- **Explicit Status Metadata (`summaries.py`):** Stores `_ai_status` (`gemini_generated` vs `source_only_fallback`) and `_cache_status` inside `structured_data` without breaking the existing `SummaryResponse` contract.

---

## 8. Question Generation Improvements

- Removed hardcoded CS/BIOS `_DOMAIN_DISTRACTORS` from `QuizEngine`; distractors are now drawn strictly from source definitions, facts, bullets, and same-subject sibling topics.
- Integrated `is_near_duplicate()` and `classify_source_status()` into both `QuizEngine` and YouTube `question_generation_service.py` to block exact/near-duplicate questions, reject invalid mark allocations, and enforce `SOURCE_VERIFIED` vs `AI_ENRICHED` provenance.

---

## 9. Quiz Correctness Improvements

- **Shuffle-Safe Answer Evaluation:** Added deterministic hash-based option shuffling (`_shuffle_options_preserving_correct`) while evaluating against exact normalized option text (with safe letter/index fallback for legacy clients).
- **Multi-Topic Mastery Attribution:** Multi-topic quizzes now tag each question with its real topic (`ch["topic_name"]`) and `AdaptiveEngineService.adapt_calendar_on_quiz_performance()` groups `quiz_attempt.responses` per topic, updating each topic's `total_questions_attempted`, `total_correct`, `current_mastery_pct`, `status`, and `TopicPerformance` independently (never assigning multi-topic quizzes to `sub_topics[-1]`).
- **Timer Auto-Submit & Duplicate Guard:** Added a 7-line `useEffect` in `QuizView.tsx` to invoke `handleSubmitQuiz()` strictly once on `timeLeftSec === 0 && elapsedSec > 0` (guarded by `submittingRef`), clamped `duration_seconds` server-side in `quizzes.py`, and broadened the 10-second duplicate submission guard to handle ±2s timer-expiry race deltas.
- **Daily Capacity Enforcement:** Added `_find_capacity_slot()` in `adaptive_engine.py` so adaptive revision and re-quiz tasks never push any day over the student's weekday/weekend daily capacity and never duplicate an existing task for the same subject/topic/type.

---

## 10. YouTube Studio Improvements

| Metric (6-chunk lecture, ≤14k cleaned chars) | Before Phase 2C | After Phase 2C |
| :--- | :--- | :--- |
| Smart Notes Gemini calls | Up to **7** sequential calls (6 chunk digests + 1 synthesis) | **1** synthesis call (uses local `clean_academic_sentences` first) |
| Post-notes Gemini calls (`exam_questions` + `knowledge_map`) | **2** sequential calls | **2** concurrent calls (`ThreadPoolExecutor(max_workers=2)`) |
| **Total Gemini calls per analysis** | Up to **9** | **3** (verified in `test_youtube_studio_reduces_gemini_calls_and_isolates_partial_failures`) |
| **Sequential LLM latency stages** | Up to **9** | **2** |

- Very long lectures (`>14,000` cleaned chars) use at most **2** bounded digest calls with `max_workers=2`.
- Partial-failure isolation (`_generate_exam_and_knowledge_map_safely`) guarantees that an error in `exam_questions` or `knowledge_map` falls back cleanly without corrupting the saved `YouTubeStudyRecord`.
- Temporary uploaded media files are cleaned up via `safe_remove_file(temp_path)` in `finally:`.

---

## 11. Source-Grounding and Output Validation Improvements

- Created `backend/app/services/ai_output_validator.py` with reusable `validate_required_fields`, `is_near_duplicate`, `is_grounded_in_source`, `classify_source_status`, and `validate_and_deduplicate_questions`.
- Preserves the `SOURCE_VERIFIED` vs `AI_ENRICHED` taxonomy and downgrades any `SOURCE_VERIFIED` claim lacking lexical grounding in the supplied source corpus to `AI_ENRICHED`.

---

## 12. School Mode Protection Confirmation

- Zero modifications to `corpus_engine/data/database/tn_class10_corpus.db`, Tamil OCR checkpoints, ground-truth datasets, Exercise 3.20 recovered questions, or human approval JSON files.
- All 5 `test_school_answer_intelligence.py` tests and all 94 corpus/Tamil OCR/SymPy math verifier/Ex. 3.20 tests passed with 0 regressions.

---

## 13. Exact Test Commands and Actual Results

| Suite | Command | Result |
| :--- | :--- | :--- |
| **Phase 2C + 2B + 2A Combined** | `cd backend; python -m pytest tests/test_phase2c_ai_reliability.py tests/test_phase2b_backend_stability.py tests/test_phase2a_security_hardening.py -q` | **24 passed, 0 failed** (19.01s; 0 real Gemini calls) |
| **College Mode, Quiz, YouTube Studio & School Answer Intelligence** | `cd backend; python -m pytest tests/test_adaptive_quiz_rebuild.py tests/test_youtube_studio.py tests/test_school_answer_intelligence.py tests/test_phase1.py tests/test_phase2.py tests/test_phase3.py -q` | **30 passed, 0 failed** (103.59s) |
| **Tamil OCR, SymPy Math Verifier & Ex. 3.20 Suites** | `python -m pytest corpus_engine/tests/ --ignore=corpus_engine/tests/test_phase5_answer_intelligence.py -q` | **94 passed, 0 failed** (19.77s) |
| **Frontend TypeScript Check** | `cd frontend; npx tsc --noEmit` | **Exit code 0** (0 errors) |

**Total Executed:** **148 passed, 0 failed.**

---

## 14. Failed Tests and Explanations

- **0 failures** in all executed suites above.
- *(Pre-existing stale tests documented in Phases 1–2B and intentionally not altered: `corpus_engine/tests/test_phase5_answer_intelligence.py:73,185` expecting 2363 vs current 3525 `book_back_questions`, and `backend/tests/test_phase4_school_mode.py:147` expecting Tamil `OCR_REQUIRED` vs `AVAILABLE`.)*

---

## 15. Database Integrity Results

Read-only verification after all Phase 2C changes and test runs:

| Database | Size | `mtime` | `PRAGMA integrity_check` |
| :--- | :--- | :--- | :--- |
| `backend/edufusion.db` | `4,481,024` bytes | `2026-12-12T21:13:52` (unchanged) | `ok` |
| `corpus_engine/data/database/tn_class10_corpus.db` | `81,387,520` bytes | `2026-12-12T21:10:18` (unchanged) | `ok` |

---

## 16. Data-Preservation Confirmation

- No database schema migration was required in Phase 2C.
- Existing user records, College Mode records, School Mode records, read-only corpus DB, and human-approved Tamil OCR records are 100% preserved and unmodified.

---

## 17. Remaining Limitations

1. **Lexical vs Semantic Grounding:** `is_grounded_in_source()` uses fast deterministic lexical token overlap; paraphrased or translated statements with low token overlap may be conservatively classified as `AI_ENRICHED` rather than `SOURCE_VERIFIED`.
2. **Synchronous HTTP Request Lifecycle:** FastAPI endpoints still run Gemini calls synchronously inside request handlers; moving long-running YouTube analyses to a background job queue with polling/SSE is deferred to a later architectural phase.
3. **Quiz Timer Refresh Persistence:** `QuizView.tsx` auto-submits cleanly on timer expiry during an active session, but full cross-refresh server-side quiz attempt start-time tracking (`started_at` column) would require a schema addition and is deferred.

---

## 18. Final Status Matrix

| Area | Status | Notes |
| :--- | :--- | :--- |
| Centralized Gemini client (timeouts, retries, backoff+jitter, error classification, secret redaction) | **FIXED** | Single client via `GeminiAIService`; verified with mocked unit tests |
| Smart Summary fallback contamination removal | **FIXED** | All hardcoded AI/CS/BIOS boilerplate removed; source-only fallback enforced |
| Smart Summary content-addressed cache key | **FIXED** | SHA-256 of actual `extracted_text` + mode + user_id + prompt/model version |
| Question generation grounding & deduplication | **FIXED** | Zero BIOS distractors; shared deduplication & mark/provenance validation |
| Quiz multi-topic mastery attribution | **FIXED** | Per-question topic grouping; verified in isolated integration test |
| Quiz shuffled option evaluation & duplicate submission guard | **FIXED** | Exact text matching + ±2s duplicate window + server-side duration clamp |
| Quiz timer auto-submission | **PARTIALLY FIXED** | Client auto-submits once on timer expiry with server duplicate guard; cross-refresh server-side `started_at` tracking deferred |
| Adaptive quiz daily capacity enforcement | **FIXED** | `_find_capacity_slot()` respects weekday/weekend limits and avoids duplicates |
| YouTube Studio request reduction & partial-failure isolation | **FIXED** | Reduced from up to 9 sequential calls to 3 (2 stages) + isolated fallbacks |
| Shared AI output validation & `SOURCE_VERIFIED` / `AI_ENRICHED` enforcement | **FIXED** | Centralized in `ai_output_validator.py` |
| School Mode & corpus DB protection | **FIXED** | Verified untouched; 94/94 corpus + 5/5 School Answer Intelligence tests pass |
