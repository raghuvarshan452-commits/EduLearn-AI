"""
Automated Regression Test Suite for Centralized OCR Artefact Cleaner.
Covers all 15 required artefact detection, preservation, immutability, and idempotency checks,
plus the exact Tamil question + timestamp screenshot regression pattern.
"""
import sys
from pathlib import Path

_CORPUS_ROOT = Path(__file__).resolve().parents[1]
if str(_CORPUS_ROOT) not in sys.path:
    sys.path.insert(0, str(_CORPUS_ROOT))

from ocr_cleaning.ocr_artifact_cleaner import (
    DocumentArtifactProfile,
    OCRArtifactCleaner,
    clean_academic_text,
    clean_question_and_options,
)


def test_1_timestamp_removal():
    raw = (
        "நிலைமம் என்பது யாது? 12/3/2022 12:25:41 pu |\n"
        "12-03-2022 12:25:41\n"
        "2022-12-03 12:25:41\n"
        "12:25:41 PM |"
    )
    res = clean_academic_text(raw, subject="Science", medium="Tamil")
    assert "12/3/2022" not in res.cleaned_text
    assert "12:25:41" not in res.cleaned_text
    assert "2022-12-03" not in res.cleaned_text
    assert "pu" not in res.cleaned_text
    assert "நிலைமம் என்பது யாது?" in res.cleaned_text
    assert res.cleaning_confidence == "HIGH_CONFIDENCE"


def test_2_trailing_pipe_removal_preserves_math_pipes():
    raw = "Let A = {x | x is a prime number} and |x - 3| = 5 |"
    res = clean_academic_text(raw, subject="Mathematics", medium="English")
    assert "{x | x is a prime number}" in res.cleaned_text
    assert "|x - 3| = 5" in res.cleaned_text
    assert not res.cleaned_text.endswith("|")


def test_3_date_metadata_detection_with_doc_profile():
    pages = [
        (1, "10th Science TM\nBody 1\n12/03/2022 |"),
        (2, "10th Science TM\nBody 2\n12/03/2022 |"),
        (3, "10th Science TM\nBody 3\n12/03/2022 |"),
        (4, "10th Science TM\nBody 4\n12/03/2022 |"),
    ]
    profile = DocumentArtifactProfile.from_pages(pages, source_document="science_tm.pdf")
    cleaner = OCRArtifactCleaner(doc_profile=profile)
    res = cleaner.clean(pages[0][1], source_document="science_tm.pdf", source_page=1, content_kind="page")
    assert "12/03/2022" not in res.cleaned_text
    assert "Body 1" in res.cleaned_text


def test_4_preservation_of_legitimate_historical_dates():
    raw = (
        "1. முதல் உலகப்போர் 1914ஆம் ஆண்டில் வெடித்தது. "
        "சீன-ஜப்பானியப் போர் (1894-1895) மற்றும் 15 August 1947 அன்று இந்தியா சுதந்திரம் பெற்றது. "
        "கி.பி. 1914 முக்கியமான ஆண்டு. 10th_History_Unit_1_TM.indd 2 10-02-2023 12:10:31 |"
    )
    res = clean_academic_text(raw, subject="Social Science", medium="Tamil")
    assert "1914ஆம் ஆண்டில்" in res.cleaned_text
    assert "1894-1895" in res.cleaned_text
    assert "15 August 1947" in res.cleaned_text
    assert "கி.பி. 1914" in res.cleaned_text
    # Scanner timestamp and .indd removed, historical dates preserved!
    assert "10-02-2023" not in res.cleaned_text
    assert ".indd" not in res.cleaned_text
    assert len(res.preserved_dates) >= 3


def test_5_tamil_unicode_preservation():
    raw = "அன்னை மொழியே அழகார்ந்த செந்தமிழே 12/3/2022 12:25:41 PM |"
    res = clean_academic_text(raw, subject="Tamil", medium="Tamil")
    assert res.cleaned_text == "அன்னை மொழியே அழகார்ந்த செந்தமிழே"


def test_6_mathematical_symbol_preservation():
    raw = "Prove that (A ∩ B) × C = (A × C) ∩ (B × C) where x ∈ N, x ≤ 10, √(a² + b²) ≥ 0. 23-11-2022 2.28.48 PM | i"
    res = clean_academic_text(raw, subject="Mathematics", medium="English")
    for sym in ("∩", "×", "∈", "≤", "√", "²", "≥"):
        assert sym in res.cleaned_text
    assert "23-11-2022" not in res.cleaned_text


def test_7_scientific_notation_preservation():
    raw = "Avogadro number is 6.023 × 10²³ mol⁻¹ and H₂SO₄ reacts with NaOH at g = 9.8 m s⁻². www.tntextbooks.net"
    res = clean_academic_text(raw, subject="Science", medium="English")
    assert "6.023 × 10²³ mol⁻¹" in res.cleaned_text
    assert "H₂SO₄" in res.cleaned_text
    assert "9.8 m s⁻²" in res.cleaned_text
    assert "tntextbooks.net" not in res.cleaned_text


def test_8_answer_option_preservation():
    q = "கீழ்க்கண்டவற்றுள் நியூட்டனின் இரண்டாம் விதி எது? 12/3/2022 12:25:41 pu |"
    opts = [
        "(அ) F = ma |",
        "(ஆ) F = m/a",
        "(இ) F = mv 12/3/2022 12:25:41 pu |",
        "(ஈ) F = m + a",
    ]
    q_res, opt_res = clean_question_and_options(q, opts, subject="Science", medium="Tamil", source_page=20)
    assert q_res.cleaned_text == "கீழ்க்கண்டவற்றுள் நியூட்டனின் இரண்டாம் விதி எது?"
    assert [o.cleaned_text for o in opt_res] == [
        "(அ) F = ma",
        "(ஆ) F = m/a",
        "(இ) F = mv",
        "(ஈ) F = m + a",
    ]


def test_9_question_numbering_preservation_and_dedup():
    raw = "1. 1. Define Newton's first law of motion."
    res = clean_academic_text(raw, subject="Science", medium="English")
    assert res.cleaned_text == "1. Define Newton's first law of motion."


def test_10_publisher_footer_removal():
    raw = "Find the sum of first n natural numbers. enquiry@surabooks.com Ph: 8124201000 10 ஆம் வகுப்பு - கணிதம் ¢ தா || ® Lis"
    res = clean_academic_text(raw, subject="Mathematics", medium="Tamil")
    assert "surabooks" not in res.cleaned_text
    assert "8124201000" not in res.cleaned_text
    assert "10 ஆம் வகுப்பு - கணிதம்" not in res.cleaned_text
    assert "Find the sum of first n natural numbers." in res.cleaned_text


def test_11_duplicate_header_detection():
    pages = [
        (i, f"TAMIL NADU STATE BOARD CLASS 10\nChapter content on page {i}\nFooter Line")
        for i in range(1, 6)
    ]
    profile = DocumentArtifactProfile.from_pages(pages, source_document="tb.pdf")
    cleaner = OCRArtifactCleaner(doc_profile=profile)
    res = cleaner.clean(pages[2][1], source_document="tb.pdf", source_page=3, content_kind="page")
    assert "TAMIL NADU STATE BOARD CLASS 10" not in res.cleaned_text
    assert "Footer Line" not in res.cleaned_text
    assert "Chapter content on page 3" in res.cleaned_text


def test_12_control_character_removal():
    raw = "\x07He repented and implored his brother’s forgiveness.\x02"
    res = clean_academic_text(raw, subject="English", medium="English")
    assert "\x07" not in res.cleaned_text
    assert "\x02" not in res.cleaned_text
    assert "He repented and implored his brother’s forgiveness." == res.cleaned_text


def test_13_raw_ocr_immutability():
    raw = "Original text 12/3/2022 12:25:41 pu |"
    res = clean_academic_text(raw)
    assert res.raw_ocr_text == raw
    assert res.cleaned_text != raw


def test_14_cleaning_idempotency():
    raw = (
        "fog=gof எனில் k-யின் மதிப்பைக் காண்க. "
        "10 ஆம் வகுப்பு - கணிதம் 23-11-2022 2.28.48 PM | i\n"
        "10th_Maths_Chapter 1_Tamil.indd 32"
    )
    first = clean_academic_text(raw, subject="Mathematics", medium="Tamil")
    second = clean_academic_text(first.cleaned_text, subject="Mathematics", medium="Tamil")
    assert first.cleaned_text == second.cleaned_text
    assert second.cleaning_confidence == "UNCHANGED"


def test_15_source_page_preservation():
    res = clean_academic_text(
        "உந்தம் என்பது யாது? 12/3/2022 12:25:41 pu |",
        source_document="Tamil Medium Books/10th_Science_TM_Text.pdf",
        source_page=20,
        subject="Science",
        medium="Tamil",
    )
    assert res.source_document == "Tamil Medium Books/10th_Science_TM_Text.pdf"
    assert res.source_page == 20


def test_16_exact_tamil_screenshot_regression():
    """Regression test matching the exact timestamp + trailing pipe artefact in Tamil MCQ."""
    q_raw = (
        "கீழ்க்கண்டவற்றில் எது நிலைமத்தைப் பொறுத்தது? "
        "(அ) பொருளின் எடை (ஆ) கோளின் ஈர்ப்பு முடுக்கம் "
        "(இ) பொருளின் நிறை (ஈ) அ மற்றும் ஆ 12/3/2022 12:25:41 pu |"
    )
    opts_raw = [
        "(அ) பொருளின் எடை",
        "(ஆ) கோளின் ஈர்ப்பு முடுக்கம்",
        "(இ) பொருளின் நிறை",
        "(ஈ) அ மற்றும் ஆ 12/3/2022 12:25:41 pu |",
    ]
    q_res, opt_res = clean_question_and_options(
        q_raw,
        opts_raw,
        source_document="Tamil Medium Books/10th_Science_TM_Text.pdf",
        source_page=20,
        subject="Science",
        medium="Tamil",
    )
    assert "12/3/2022" not in q_res.cleaned_text
    assert "12:25:41" not in q_res.cleaned_text
    assert "pu" not in q_res.cleaned_text
    assert not q_res.cleaned_text.endswith("|")
    assert "கீழ்க்கண்டவற்றில் எது நிலைமத்தைப் பொறுத்தது?" in q_res.cleaned_text
    assert opt_res[3].cleaned_text == "(ஈ) அ மற்றும் ஆ"
    assert q_res.raw_ocr_text == q_raw
