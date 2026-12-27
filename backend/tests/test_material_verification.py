"""
Tests for AI-Powered Study Material Verification.
"""
import os
import pytest
from app.schemas.material_verification import (
    VerificationStatus,
    FilenameSignals,
    ContentSignals,
    AIClassification,
    MaterialVerificationResult
)
from app.services.material_verification_service import (
    MaterialVerificationService,
    parse_unit_number,
    _roman_to_int,
    file_sha256
)

def test_parse_unit_number():
    assert parse_unit_number("Unit 1") == 1
    assert parse_unit_number("Unit 3") == 3
    assert parse_unit_number("unit-III") == 3
    assert parse_unit_number("Module 2: Logic") == 2
    assert parse_unit_number("4") == 4
    assert parse_unit_number("Unit IV") == 4
    assert parse_unit_number("Invalid String") is None
    assert parse_unit_number(None) is None


def test_filename_analysis():
    # 1. Standard filename with Subject and Unit
    fn1 = MaterialVerificationService.analyze_filename("AI_Unit_2_Notes.pdf", "Artificial Intelligence")
    assert 2 in fn1.units
    assert fn1.subject_hint is True

    # 2. Complete syllabus hint
    fn2 = MaterialVerificationService.analyze_filename("Complete_AI_Syllabus_All_Units.pdf", "Artificial Intelligence")
    assert fn2.is_full_syllabus_hint is True
    assert fn2.subject_hint is True

    # 3. Generic filename with no unit
    fn3 = MaterialVerificationService.analyze_filename("My_Lecture_Notes.pdf", "Artificial Intelligence")
    assert len(fn3.units) == 0
    assert fn3.subject_hint is False


def test_content_analysis():
    # 1. Explicit heading for Unit 3
    text1 = """
    ARTIFICIAL INTELLIGENCE LECTURE NOTES
    UNIT 3: KNOWLEDGE REPRESENTATION AND LOGIC
    In this chapter we study propositional logic and first-order predicate calculus.
    """
    headings = [{"title": "UNIT 3: KNOWLEDGE REPRESENTATION", "page": 1, "level": 1}]
    c1 = MaterialVerificationService.analyze_content(text1, headings, "Artificial Intelligence", None)
    assert 3 in c1.units
    assert c1.subject_mentioned is True

    # 2. Passing mention should NOT be counted as an explicit unit heading
    text2 = """
    ARTIFICIAL INTELLIGENCE
    In this section, we refer back to what was discussed in Unit 2 earlier.
    Today we begin our deep dive into reinforcement learning agents.
    """
    c2 = MaterialVerificationService.analyze_content(text2, [], "Artificial Intelligence", None)
    assert 2 not in c2.units  # passing reference not at start of line


def test_decision_case_a_match():
    # User selects Unit 3, document has Unit 3 content
    fn = FilenameSignals(units=[3], subject_hint=True)
    content = ContentSignals(word_count=500, units=[3], headings=["UNIT 3: INFERENCE"], subject_mentioned=True)
    ai = AIClassification(
        detected_subject="Artificial Intelligence",
        subject_matches_selection=True,
        detected_units=[3],
        unit_evidence=["UNIT 3: INFERENCE"],
        detected_topics=["Propositional Logic", "First Order Logic"],
        evidence_sufficient=True,
        confidence=0.95
    )
    result = MaterialVerificationService.decide(
        subject_name="Artificial Intelligence",
        selected_unit="Unit 3",
        selected_topic="First Order Logic",
        file_name="AI_Unit_3_Notes.pdf",
        fn=fn,
        content=content,
        ai=ai,
        ai_failure=None,
        text="UNIT 3: INFERENCE propositional logic first order logic"
    )
    assert result.verification_status == VerificationStatus.MATCH
    assert result.content_match is True
    assert 3 in result.detected_units


def test_decision_case_b_mismatch_content_wins():
    # User selects Unit 3, but content has Unit 2. Even if filename claimed Unit 3, content wins!
    fn = FilenameSignals(units=[3], subject_hint=True)
    content = ContentSignals(word_count=600, units=[2], headings=["UNIT 2: SEARCH"], subject_mentioned=True)
    ai = AIClassification(
        detected_subject="Artificial Intelligence",
        subject_matches_selection=True,
        detected_units=[2],
        unit_evidence=["UNIT 2: SEARCH"],
        detected_topics=["A* Search", "Heuristics"],
        evidence_sufficient=True,
        confidence=0.92
    )
    result = MaterialVerificationService.decide(
        subject_name="Artificial Intelligence",
        selected_unit="Unit 3",
        selected_topic=None,
        file_name="AI_Unit_3_Notes.pdf",
        fn=fn,
        content=content,
        ai=ai,
        ai_failure=None,
        text="UNIT 2: SEARCH A* search heuristic search"
    )
    assert result.verification_status == VerificationStatus.MISMATCH
    assert result.content_match is False
    assert 2 in result.detected_units
    assert "Unit 2" in result.explanation


def test_decision_case_a_multi_unit_coverage():
    # User selects Unit 3, document contains Units 1, 2, 3, 4, 5 (Complete Syllabus)
    fn = FilenameSignals(units=[], is_full_syllabus_hint=True)
    content = ContentSignals(word_count=2000, units=[1, 2, 3, 4, 5], is_full_syllabus=True, subject_mentioned=True)
    result = MaterialVerificationService.decide(
        subject_name="Artificial Intelligence",
        selected_unit="Unit 3",
        selected_topic=None,
        file_name="AI_Full_Course_Notes.pdf",
        fn=fn,
        content=content,
        ai=None,
        ai_failure="ai_unavailable",
        text="UNIT 1: INTRO\nUNIT 2: SEARCH\nUNIT 3: LOGIC\nUNIT 4: LEARNING\nUNIT 5: APPLICATIONS"
    )
    assert result.verification_status == VerificationStatus.MATCH
    assert result.covers_multiple_units is True
    assert 3 in result.detected_units


def test_decision_case_c_uncertain():
    # Scanned PDF or no readable text
    fn = FilenameSignals(units=[3])
    content = ContentSignals(word_count=5, extraction_issue="scanned_or_image_only")
    result = MaterialVerificationService.decide(
        subject_name="Artificial Intelligence",
        selected_unit="Unit 3",
        selected_topic=None,
        file_name="Scanned_Notes.pdf",
        fn=fn,
        content=content,
        ai=None,
        ai_failure=None,
        text=""
    )
    assert result.verification_status == VerificationStatus.UNCERTAIN
    assert "scanned" in result.explanation.lower()


def test_token_issue_and_verify(tmp_path):
    test_file = tmp_path / "sample.txt"
    test_file.write_text("UNIT 1: INTRODUCTION TO AI")
    sha = file_sha256(str(test_file))

    res = MaterialVerificationResult(
        verification_status=VerificationStatus.MATCH,
        selected_subject="AI",
        selected_unit="Unit 1",
        detected_units=[1],
        detected_topics=["Introduction"],
        confidence=0.9,
        explanation="Matched",
        file_name="sample.txt"
    )

    token = MaterialVerificationService.issue_token(user_id=1, subject_id=10, sha256=sha, result=res)
    assert isinstance(token, str)

    # Valid read
    payload = MaterialVerificationService.read_token(token, user_id=1, subject_id=10, sha256=sha)
    assert payload["status"] == "MATCH"
    assert payload["unit"] == "Unit 1"

    # Invalid sha256 (tampered file)
    with pytest.raises(ValueError, match="differs"):
        MaterialVerificationService.read_token(token, user_id=1, subject_id=10, sha256="wrong_sha256")

    # Invalid user
    with pytest.raises(ValueError, match="does not belong"):
        MaterialVerificationService.read_token(token, user_id=999, subject_id=10, sha256=sha)

