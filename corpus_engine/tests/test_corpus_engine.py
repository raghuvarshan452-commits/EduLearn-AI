"""
Automated test suite for the independent TN Class 10 Corpus Processing Engine.
Covers all 12 required verification scenarios using isolated temporary PDFs and DBs.
"""
import sys
from pathlib import Path

import pymupdf as fitz  # PyMuPDF
import pytest

ENGINE_ROOT = Path(__file__).resolve().parent.parent
if str(ENGINE_ROOT) not in sys.path:
    sys.path.insert(0, str(ENGINE_ROOT))

from classifiers.metadata_classifier import classify_document
from config.settings import STATUS_COMPLETED, STATUS_EXTRACTION_FAILED, STATUS_OCR_REQUIRED
from deduplication.deduplicator import (
    jaccard_similarity,
    run_exact_file_deduplication,
    run_question_deduplication,
    token_set,
)
from exporters.exporter import export_all
from extractors.pdf_extractor import extract_pdf_document, strip_watermarks
from processors.database import CorpusDatabase
from processors.pipeline import run_batch_pipeline
from processors.question_extractor import extract_questions_from_exam_pages
from reports.report_generator import generate_processing_report
from scanners.inventory_scanner import scan_inventory


def _make_pdf(path: Path, pages_text: list[str]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    doc = fitz.open()
    for txt in pages_text:
        page = doc.new_page()
        if txt:
            page.insert_text((50, 60), txt, fontsize=11)
    doc.save(str(path))
    doc.close()
    return path


# 1. Digital English PDF extraction
def test_01_digital_english_pdf_extraction(tmp_path):
    pdf = _make_pdf(
        tmp_path / "Public Exam Question papers" / "10th-part-ii-english-public-exam-mar-2023-tnkalvi-online.pdf",
        [
            "PART - I\nNote: Answer all questions. 14 x 1 = 14\n"
            "1. Choose the appropriate synonym for the underlined word.\n"
            "(a) happy (b) sad (c) calm (d) angry\n"
            "2. Choose the correct expansion of the abbreviation GPS:\n"
            "(a) Global Positioning System (b) General Police System (c) Global Power System (d) Ground Positioning System\n"
        ],
    )
    meta = classify_document("Public Exam Question papers/10th-part-ii-english-public-exam-mar-2023-tnkalvi-online.pdf", pdf.stat().st_size)
    res = extract_pdf_document(pdf, meta)
    assert res.processing_status == STATUS_COMPLETED
    assert res.num_pages == 1
    assert "Global Positioning System" in res.pages[0]["cleaned_text"]


# 2. Tamil Unicode preservation
def test_02_tamil_unicode_preservation():
    raw = "www.Padasalai.Net\nதமிழ்நாடு மாநில பாடத்திட்டம்\n1. நியூட்டனின் இரண்டாம் விதியினை கூறுக."
    cleaned = strip_watermarks(raw)
    assert "தமிழ்நாடு மாநில பாடத்திட்டம்" in cleaned
    assert "நியூட்டனின் இரண்டாம் விதியினை கூறுக." in cleaned
    assert "Padasalai" not in cleaned


# 3. Mixed Tamil-English extraction & question parsing
def test_03_mixed_tamil_english_extraction():
    doc_meta = {
        "doc_id": 1,
        "relative_path": "mixed_sample.pdf",
        "subject": "Science",
        "medium": "Bilingual",
        "academic_year": "2024-2025",
        "exam_year": "2025",
        "exam_type": "Public Exam",
        "syllabus_scope": "FULL_SYLLABUS",
    }
    pages = [{
        "page_number": 1,
        "cleaned_text": (
            "PART - I\n12 x 1 = 12\n"
            "1. கணிதம் Mathematics: Find the SI unit of electric current.\n"
            "(a) Volt (b) Ampere (c) Ohm (d) Watt"
        ),
        "ocr_required": False,
        "extraction_method": "pymupdf_digital",
        "confidence": 0.92,
    }]
    qs = extract_questions_from_exam_pages(doc_meta, pages)
    assert len(qs) == 1
    assert "கணிதம்" in qs[0]["question_text"]
    assert "Ampere" in qs[0]["question_text"]
    assert qs[0]["marks"] == 1
    assert qs[0]["question_type"] == "multiple_choice"


# 4. Mathematics expression preservation
def test_04_math_expression_preservation(tmp_path):
    pdf = _make_pdf(
        tmp_path / "Public Exam Question papers" / "10th-pou-mathematics-public-exam-mar-2025-tnkalvi-online.pdf",
        [
            "PART - II\n10 x 2 = 20\n"
            "15. Solve the quadratic equation 2x^2 + 5x - 3 = 0 and find the roots.\n"
            "16. If n(A x B) = 6 and A = {1, 3}, find n(B).\n"
        ],
    )
    meta = classify_document("Public Exam Question papers/10th-pou-mathematics-public-exam-mar-2025-tnkalvi-online.pdf", pdf.stat().st_size)
    res = extract_pdf_document(pdf, meta)
    txt = res.pages[0]["cleaned_text"]
    assert "2x^2 + 5x - 3 = 0" in txt
    assert "n(A x B) = 6" in txt


# 5. Scanned PDF detection (blank/image-only page -> OCR_REQUIRED)
def test_05_scanned_pdf_detection(tmp_path):
    pdf = _make_pdf(tmp_path / "scanned.pdf", ["", ""])
    meta = classify_document("scanned.pdf", pdf.stat().st_size)
    res = extract_pdf_document(pdf, meta)
    assert res.processing_status == STATUS_OCR_REQUIRED
    assert res.verification_status == STATUS_OCR_REQUIRED
    assert all(p["ocr_required"] for p in res.pages)


# 6. Watermark-only PDF detection (must NOT be classified as COMPLETED)
def test_06_watermark_only_pdf_detection(tmp_path):
    wm_spam = ("www.Padasalai.Net www.TrbTnpsc.com www.CBSEtips.in Kindly send me your Questions & Keys to padasalai.net@gmail.com Whatsapp No: 7358965593\n") * 12
    pdf = _make_pdf(tmp_path / "watermarked_scan.pdf", [wm_spam, wm_spam])
    meta = classify_document("watermarked_scan.pdf", pdf.stat().st_size)
    res = extract_pdf_document(pdf, meta)
    assert res.processing_status == STATUS_OCR_REQUIRED
    assert all(p["watermark_only"] for p in res.pages)


# 7. SHA-256 exact duplicate detection (flags without modifying originals)
def test_07_sha256_duplicate_detection(tmp_path):
    dataset_root = tmp_path / "dataset"
    p1 = _make_pdf(dataset_root / "Public Exam Question papers" / "10th-part-ii-english-public-exam-mar-2023-tnkalvi-online.pdf", ["PART - I\n10 x 2 = 20\n1. Define Ohm's law clearly with formula."])
    p2 = dataset_root / "Public Exam Question papers" / "10th-part-ii-english-public-exam-mar-2023-copy.pdf"
    p2.write_bytes(p1.read_bytes())

    db = CorpusDatabase(tmp_path / "corpus.db")
    scan_inventory(dataset_root, db, hash_on_scan=True)
    dedup = run_exact_file_deduplication(db)
    assert dedup["exact_dup_groups"] == 1
    assert dedup["exact_dup_files_flagged"] == 1
    # Both original PDFs still exist untouched
    assert p1.exists() and p2.exists()


# 8 & 9. Question metadata extraction + Source page traceability
def test_08_09_question_metadata_and_page_traceability(tmp_path):
    doc_meta = {
        "doc_id": 42,
        "relative_path": "Public Exam Question papers/10th-a-science-public-exam-mar-2025-tnkalvi-online.pdf",
        "subject": "Science",
        "medium": "Bilingual",
        "academic_year": "UNKNOWN",
        "exam_year": "2025",
        "exam_type": "Public Exam",
        "syllabus_scope": "FULL_SYLLABUS",
    }
    pages = [
        {
            "page_number": 2,
            "cleaned_text": "PART - I\n12 × 1 = 12\n1. One kilogram force equals to:\n(a) 9.8 dyne (b) 9.8 N (c) 98 dyne (d) 980 dyne",
            "ocr_required": False,
            "extraction_method": "pymupdf_digital",
            "confidence": 0.90,
        },
        {
            "page_number": 4,
            "cleaned_text": "PART - II\n7 × 2 = 14\n15. State Snell's law of refraction.",
            "ocr_required": False,
            "extraction_method": "pymupdf_digital",
            "confidence": 0.90,
        },
    ]
    qs = extract_questions_from_exam_pages(doc_meta, pages)
    assert len(qs) == 2
    assert qs[0]["question_number"] == "1" and qs[0]["marks"] == 1 and qs[0]["source_page"] == 2
    assert qs[1]["question_number"] == "15" and qs[1]["marks"] == 2 and qs[1]["source_page"] == 4
    assert qs[0]["source_document"] == doc_meta["relative_path"]
    assert qs[0]["chapter"] is None  # Never fabricated
    assert qs[0]["topic"] is None    # Never fabricated


# 10, 11, 12. Batch processing, resume functionality, and failed-document retry
def test_10_11_12_batch_resume_and_retry_failed(tmp_path):
    dataset_root = tmp_path / "dataset"
    data_dir = tmp_path / "out_data"
    pub = dataset_root / "Public Exam Question papers"

    _make_pdf(pub / "10th-part-ii-english-public-exam-may-2022-tnkalvi-online.pdf", ["PART - II\n5 x 2 = 10\n1. Why did the young seagull fail to fly initially?"])
    _make_pdf(pub / "10th-part-ii-english-public-exam-mar-2023-tnkalvi-online.pdf", ["PART - II\n5 x 2 = 10\n1. Explain how the seagull overcame its fear of flying."])
    broken = pub / "10th-part-ii-english-public-exam-sep-2021-tnkalvi-online.pdf"
    broken.write_bytes(b"NOT_A_VALID_PDF_BYTES")

    db = CorpusDatabase(data_dir / "database" / "test.db")
    scan_inventory(dataset_root, db)

    # First run with batch_size=2 (batch processing)
    run1 = run_batch_pipeline(dataset_root, db, data_dir, priority_tier=1, batch_size=2, verbose=False)
    assert run1["attempted"] == 3
    assert run1["succeeded"] == 2
    assert run1["failed"] == 1

    # Second run without --force (resume skips already processed & failed unless --retry-failed)
    run2 = run_batch_pipeline(dataset_root, db, data_dir, priority_tier=1, batch_size=2, verbose=False)
    assert run2["attempted"] == 0

    # Fix the broken PDF and run --retry-failed
    _make_pdf(broken, ["PART - II\n5 x 2 = 10\n1. What is the central theme of the poem Life?"])
    run3 = run_batch_pipeline(dataset_root, db, data_dir, priority_tier=1, retry_failed_only=True, verbose=False)
    assert run3["attempted"] == 1
    assert run3["succeeded"] == 1
    assert run3["failed"] == 0

    # Verify export & report generation
    exports = export_all(db, data_dir)
    assert Path(exports["questions_jsonl"]).exists()
    assert Path(exports["questions_csv"]).exists()
    rep = generate_processing_report(db, data_dir)
    assert rep["metrics"]["questions_extracted"] == 3
    assert Path(rep["md_path"]).exists()
