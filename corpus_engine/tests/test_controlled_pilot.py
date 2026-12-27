"""
Regression tests for the Controlled 30-Page Tamil OCR Pilot & Immutable 20-Page Ground Truth.
"""
import hashlib
import json
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
CORPUS_ROOT = REPO_ROOT / "corpus_engine"
GT_DIR = CORPUS_ROOT / "data" / "phase5" / "ground_truth_20"
BACKUP_DIR = CORPUS_ROOT / "data" / "phase5" / "ground_truth_20_immutable_backup"
PILOT_DIR = CORPUS_ROOT / "data" / "phase5" / "tamil_pilot_30"

GROUND_TRUTH_20_PAGES = {
    (5097, 26), (5097, 47), (5097, 72), (5097, 97),
    (5093, 13), (5093, 20), (5093, 38), (5093, 80),
    (5094, 20), (5094, 37), (5094, 48), (5094, 64),
    (5095, 22), (5095, 35), (5095, 48), (5095, 62),
    (13, 1), (13, 2), (13, 3), (13, 4),
}


def test_phase1_immutable_ground_truth_backup_integrity():
    manifest_path = BACKUP_DIR / "MANIFEST_SHA256.json"
    assert manifest_path.exists(), "Immutable ground-truth SHA-256 manifest is missing"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest.get("immutable") is True
    files = manifest.get("files", {})
    assert "ground_truth_dataset.json" in files
    assert "human_approvals.json" in files

    for fname, meta in files.items():
        fpath = BACKUP_DIR / fname
        assert fpath.exists(), f"Backed-up file missing: {fname}"
        actual_sha = hashlib.sha256(fpath.read_bytes()).hexdigest()
        assert actual_sha == meta["sha256"], f"SHA-256 mismatch for immutable backup {fname}"


def test_all_20_human_approvals_preserved():
    approvals = json.loads((GT_DIR / "human_approvals.json").read_text(encoding="utf-8"))
    approved_count = sum(
        1 for v in approvals.values()
        if isinstance(v, dict) and v.get("validation_status") == "HUMAN_APPROVED"
    )
    assert approved_count == 20, f"Expected 20 HUMAN_APPROVED records, found {approved_count}"


def test_phase2_independent_accuracy_metrics():
    val_path = BACKUP_DIR / "phase2_accuracy_validation.json"
    assert val_path.exists(), "Phase 2 independent accuracy report missing"
    data = json.loads(val_path.read_text(encoding="utf-8"))
    metrics = data["phase2_metrics"]
    assert metrics["ground_truth_pages_approved"] == 20

    tess = metrics["tesseract"]
    gem = metrics["gemini_vision"]
    assert gem["tamil_cer"] < tess["tamil_cer"]
    assert gem["tamil_wer"] < tess["tamil_wer"]
    assert gem["math_expression_accuracy_pct"] > tess["math_expression_accuracy_pct"]
    assert gem["mcq_4option_accuracy_pct"] > tess["mcq_4option_accuracy_pct"]
    assert gem["two_column_reading_order_accuracy_pct"] > tess["two_column_reading_order_accuracy_pct"]


def test_phase3_to_5_controlled_30_page_pilot_structure_and_safeguards():
    res_path = PILOT_DIR / "pilot_30_results.json"
    queue_path = PILOT_DIR / "human_review_queue.json"
    assert res_path.exists(), "pilot_30_results.json missing"
    assert queue_path.exists(), "human_review_queue.json missing"

    data = json.loads(res_path.read_text(encoding="utf-8"))
    pages = data.get("pages", [])
    assert len(pages) == 30, f"Expected 30 pilot pages, got {len(pages)}"

    subjects = {p["subject"] for p in pages}
    assert subjects == {"Mathematics", "Science", "Social Science", "Tamil"}

    seen_pairs = set()
    for p in pages:
        pair = (int(p["doc_id"]), int(p["page_number"]))
        assert pair not in GROUND_TRUTH_20_PAGES, f"Pilot page {pair} overlaps with 20-page ground truth!"
        assert pair not in seen_pairs, f"Duplicate pilot page {pair}"
        seen_pairs.add(pair)

        # Metadata & coordinate preservation
        assert p["source_document"]
        assert p["chapter_id"]
        assert p["chapter_title"]
        assert p["layout_type"] in ("single_column", "two_column")
        assert isinstance(p["regions"], list) and len(p["regions"]) >= 1
        for reg in p["regions"]:
            assert len(reg["bbox"]) == 4

        # Tesseract comparison retained
        assert isinstance(p["tesseract_retained_text"], str) and len(p["tesseract_retained_text"]) > 0

        # Artifact cleanliness: zero [image](image) or scanner timestamps
        cleaned = p.get("gemini_cleaned_text", "")
        assert "[image](image)" not in cleaned.lower()
        assert not re.search(r"\b\d{1,2}/\d{1,2}/20\d{2}\s+\d{1,2}:\d{2}:\d{2}", cleaned)

        # Safeguards: never auto-promote unverified pilot pages
        assert p["human_approved"] is False
        assert p["allow_auto_academic_processing"] is False

    # Review queue consistency
    qdata = json.loads(queue_path.read_text(encoding="utf-8"))
    queued_pairs = {(int(q["doc_id"]), int(q["page_number"])) for q in qdata.get("queue", [])}
    for p in pages:
        if p["routing_tier"] in ("LOW_CONFIDENCE", "MEDIUM_CONFIDENCE") or p["review_reasons"]:
            assert (int(p["doc_id"]), int(p["page_number"])) in queued_pairs
