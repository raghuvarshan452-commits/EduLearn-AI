# EduLearn AI — Phase 2E.5 Smart Summary Provenance Correction Report

**Date:** 2026-12-27  
**Project Directory:** `C:\Users\raghu\.gemini\antigravity\scratch\edufusion_ai`  
**Status:** Completed and verified. No real database modified, no School Mode changes, no live Gemini API calls.

---

## 1. Root Cause Identified

The initial Phase 2E.5 implementation added `summaries.source_classification` with `DEFAULT 'SOURCE_VERIFIED'` in both the SQLAlchemy model (`backend/app/models/models.py`) and the SQLite additive migration (`backend/migrate_db.py`). Additionally:
- `SummaryResponse` and `knowledge_map_service.py` fell back to `"SOURCE_VERIFIED"` when `source_classification` was absent.
- `analytics.py` bucketed unrecognized classifications into `"AI_ENRICHED"` instead of tracking `"UNKNOWN"`.
- `summaries.py` only checked top-level `has_ai_enrichment`, which could classify mixed source-verified + AI-enriched summaries as `"SOURCE_VERIFIED"` if an embedded question/item contained `ai_enriched_points` while top-level `has_ai_enrichment` was `False`.
- `SummariesView.tsx` rendered any non-`AI_ENRICHED` summary badge as `"Verified"`.

This could misclassify pre-existing legacy summaries (whose original provenance cannot be established) as `SOURCE_VERIFIED`.

---

## 2. Backup Checkpoint

All 10 modified files were backed up prior to editing in `audit/backups/phase2e5_provenance_correction/`:
- `backend_app_models_models.py`
- `backend_app_schemas_summary.py`
- `backend_migrate_db.py`
- `backend_app_api_summaries.py`
- `backend_app_services_question_bank_service.py`
- `backend_app_services_knowledge_map_service.py`
- `backend_app_api_analytics.py`
- `backend_tests_test_phase2e5_summary_question_bank.py`
- `frontend_src_types_index.ts`
- `frontend_src_components_summaries_SummariesView.tsx`

---

## 3. Summary of Corrections

### A. Explicit `UNKNOWN` Default for Legacy Summaries
- **`backend/app/models/models.py`**: Changed `Summary.source_classification` default from `"SOURCE_VERIFIED"` to `"UNKNOWN"` (`SOURCE_VERIFIED | AI_ENRICHED | UNKNOWN`).
- **`backend/app/schemas/summary.py`**: Changed `SummaryResponse.source_classification` default to `"UNKNOWN"`.
- **`backend/app/services/knowledge_map_service.py`**: Changed summary fallback from `"SOURCE_VERIFIED"` to `"UNKNOWN"`.
- **`backend/app/api/analytics.py`**: Updated `question_bank_stats["by_source_classification"]` to track `{"SOURCE_VERIFIED": n, "AI_ENRICHED": n, "UNKNOWN": n}` distinctly.

### B. Additive, Idempotent Migration Behavior (`backend/migrate_db.py`)
- Updated additive column DDL to `("source_classification", "VARCHAR(32) DEFAULT 'UNKNOWN'")` so legacy tables receiving the column for the first time automatically mark pre-existing rows as `'UNKNOWN'`.
- Added one-time recorded migration `2026_04_normalize_legacy_summary_provenance` in `schema_migrations`:
  - Normalizes pre-existing `summaries` rows whose `source_classification` is `NULL`, empty, or defaulted to `'SOURCE_VERIFIED'` without an explicit Phase 2E.5 `"_source_classification"` marker in `structured_data` to `'UNKNOWN'`.
  - Preserves newly generated `SOURCE_VERIFIED` and `AI_ENRICHED` summaries untouched.
  - Recorded in `schema_migrations` so repeated migration runs are safe no-ops and never overwrite established classifications.

### C. Conservative Classification for Newly Generated & Mixed Summaries (`backend/app/api/summaries.py`)
- Added `_classify_summary_provenance(structured_payload)`:
  - Returns `"AI_ENRICHED"` if top-level `has_ai_enrichment` is `True`, `ai_enriched_content` is non-empty, OR any embedded item across `two_mark_questions`, `short_answers`, `long_answers`, `important_definitions`, `key_concepts`, `formulas`, `comparisons`, or `processes` has `source_status == "AI_ENRICHED"` or non-empty `ai_enriched_points`. Mixed content is never labeled `SOURCE_VERIFIED`.
  - Returns `"SOURCE_VERIFIED"` only when `has_source_material is True` and zero AI enrichment signals exist.
  - Returns `"UNKNOWN"` when provenance signals are absent.

### D. Question Bank Provenance Propagation (`backend/app/services/question_bank_service.py`)
- Extended `VALID_CLASSIFICATIONS` to `{"SOURCE_VERIFIED", "AI_ENRICHED", "UNKNOWN"}`.
- Updated `compute_overall_classification(q_cls, a_cls)`:
  - `"AI_ENRICHED"` if either question or answer is `"AI_ENRICHED"`.
  - `"UNKNOWN"` if either is `"UNKNOWN"` (never fabricates `"SOURCE_VERIFIED"`).
  - `"SOURCE_VERIFIED"` only when both question and answer are `"SOURCE_VERIFIED"`.
- Updated `_derive_item_provenance()` so syncing questions from a legacy `"UNKNOWN"` summary without explicit per-item `source_status` preserves `"UNKNOWN"` for both question and answer provenance.

### E. Frontend Distinction (`frontend/src/components/summaries/SummariesView.tsx`, `frontend/src/types/index.ts`)
- Updated Saved Summaries badges and Question Bank provenance badges to render three visually distinct states:
  - `SOURCE_VERIFIED` → **Verified** (emerald)
  - `AI_ENRICHED` → **AI Enriched** (amber)
  - `UNKNOWN` / missing → **Unknown** (neutral slate)

---

## 4. Exact Test Commands and Results

All backend tests ran against isolated temporary SQLite databases with mocked AI outputs (zero live Gemini API calls).

### A. Phase 2E.5 Focused Suite (including new legacy & mixed provenance regression test)
```powershell
cd backend; python -m pytest tests/test_phase2e5_summary_question_bank.py -v
```
**Result:** Exit code `0` — **4 passed, 267 warnings in 12.83s**
- `test_smart_summary_persistence_caching_dedup_and_question_bank_extraction` — **PASSED**
- `test_question_bank_crud_reuse_history_preservation_kmap_and_analytics` — **PASSED**
- `test_phase2e5_migration_is_idempotent_on_isolated_db` — **PASSED** (verifies pre-2E.5 legacy summary row becomes `'UNKNOWN'`)
- `test_legacy_and_mixed_summary_provenance_and_question_bank_propagation` — **PASSED** (verifies one-time normalization, idempotency across repeated runs, `SOURCE_VERIFIED` vs. mixed `AI_ENRICHED` vs. `UNKNOWN`, Question Bank provenance propagation, Analytics & Knowledge Map reporting, and user isolation)

### B. Combined 11-Suite Backend Regression (Phases 2A–2E.5 + Dashboard + Timetable)
```powershell
cd backend; python -m pytest tests/test_phase2e5_summary_question_bank.py tests/test_phase2e4_youtube_knowledge_map.py tests/test_phase2e3_flashcard_review_migration.py tests/test_phase2e3_crud_integration.py tests/test_phase2e2_flashcard_analytics.py tests/test_phase2e1_coach_calendar.py tests/test_phase2a_security_hardening.py tests/test_phase2b_backend_stability.py tests/test_phase2c_ai_reliability.py tests/test_dashboard_real_data.py tests/test_timetable_scheduling.py -q
```
**Result:** Exit code `0` — **43 passed, 391 warnings in 42.99s**

### C. Frontend TypeScript Check & Production Build
```powershell
cd frontend; npx tsc --noEmit; if ($LASTEXITCODE -eq 0) { npm run build }
```
**Result:** Exit code `0` — `npx tsc --noEmit` passed with 0 errors; `vite build` transformed `2485` modules and built in `15.77s`.

---

## 5. Real Database Preservation Evidence

Read-only inspection (`?mode=ro`) confirmed both real databases remain completely untouched:

| Database Path | Size (bytes) | Last Modified (local) | `PRAGMA integrity_check` | Status |
| --- | ---: | --- | --- | --- |
| `backend\edufusion.db` | `4,481,024` | `2026-12-12T21:13:52` | `[('ok',)]` | Preserved (unchanged) |
| `corpus_engine\data\database\tn_class10_corpus.db` | `81,387,520` | `2026-12-12T21:10:18` | `[('ok',)]` | Preserved (unchanged) |

---

## 6. Constraints Confirmed

- Real application database (`backend/edufusion.db`) and Class 10 corpus database (`tn_class10_corpus.db`) untouched.
- No live Gemini API calls executed.
- Smart Summary architecture and unrelated Question Bank functionality preserved.
- Phase 2E.6 not started.
