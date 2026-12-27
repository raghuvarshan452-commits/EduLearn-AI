import pytest
from app.core.database import SessionLocal
from app.models.models import Topic, Subject, StudyMaterial, Summary
from app.services.topic_boundary_service import TopicBoundaryService
from app.services.document_parser import DocumentParserService
from app.services.quality_control import SemanticQualityValidator, QuestionDeduplicator
from app.services.claude_service import ClaudeSummaryService


def test_topic_boundary_service_isolation():
    """Verify that TopicBoundaryService isolates paragraph boundaries without cross-topic leakage."""
    db = SessionLocal()
    mat = db.query(StudyMaterial).filter(StudyMaterial.file_name.like("%AI - UNIT 1%")).first()
    assert mat is not None, "Sample course material AL23311 - AI - UNIT 1 must exist in DB."
    
    paras = TopicBoundaryService.segment_document(mat.processed_doc.extracted_text, mat.file_name)
    assert len(paras) > 100, "Document should parse into discrete paragraphs."

    # Test Topic: A boom of AI (1980-1987)
    b_boom = TopicBoundaryService.find_topic_boundary(paras, "A boom of AI (1980-1987)", "Artificial Intelligence")
    assert b_boom is not None
    assert b_boom["matched_heading"] == "A boom of AI (1980-1987)"
    assert b_boom["start_para_idx"] == 81
    assert b_boom["end_para_idx"] == 84
    assert b_boom["paragraph_count"] == 3

    # Assert bounded text does NOT leak subsequent topics (Para 84 is Second AI winter)
    for p in b_boom["paragraphs"]:
        assert "second ai winter" not in p["text"].lower()
        assert "uninformed search" not in p["text"].lower()

    # Test Topic: History of Artificial Intelligence
    b_hist = TopicBoundaryService.find_topic_boundary(paras, "History of Artificial Intelligence", "Artificial Intelligence")
    assert b_hist is not None
    assert b_hist["start_para_idx"] == 62
    assert b_hist["end_para_idx"] == 74

    db.close()


def test_semantic_quality_validator_and_deduplicator():
    """Verify that generic questions are rejected on specialized topics and deduplication works."""
    distinctive_tokens = ["boom", "1980", "1987", "expert", "system"]

    # 1. Generic question must be REJECTED on topic 'A boom of AI (1980-1987)'
    valid_gen, score_gen, reason_gen = SemanticQualityValidator.validate_two_mark_question(
        question="Define Artificial Intelligence (AI).",
        answer="Artificial intelligence is a branch of computer science...",
        topic_name="A boom of AI (1980-1987)",
        distinctive_tokens=distinctive_tokens,
        subject_name="Artificial Intelligence"
    )
    assert not valid_gen, "Generic 'Define Artificial Intelligence' must be rejected on historical boom topic."
    assert "Generic subject-level question rejected" in reason_gen

    # 2. Topic-specific question must be ACCEPTED
    valid_spec, score_spec, reason_spec = SemanticQualityValidator.validate_two_mark_question(
        question="What period is referred to as the boom of AI in the history of artificial intelligence?",
        answer="The duration between 1980 and 1987 is known as the boom of AI, marked by the rise of expert systems.",
        topic_name="A boom of AI (1980-1987)",
        distinctive_tokens=distinctive_tokens,
        subject_name="Artificial Intelligence"
    )
    assert valid_spec, f"Topic-specific boom question should be accepted, got reason: {reason_spec}"
    assert score_spec >= 0.60

    # 3. Test Question Deduplicator
    QuestionDeduplicator.clear_cache("Artificial Intelligence")
    q_text = "Which technology drove the AI boom between 1980 and 1987?"
    assert not QuestionDeduplicator.is_duplicate_across_subject("Artificial Intelligence", q_text)
    QuestionDeduplicator.register_question("Artificial Intelligence", q_text)
    assert QuestionDeduplicator.is_duplicate_across_subject("Artificial Intelligence", q_text)


def test_smart_summaries_acceptance_differentiation():
    """
    CRITICAL ACCEPTANCE TEST:
    Synthesizes five distinct topics across the syllabus:
      A) 'A boom of AI (1980-1987)'
      B) 'History of Artificial Intelligence'
      C) 'Definition of Artificial Intelligence' (So, we can define AI as:)
      D) 'The first AI winter (1974-1980)'
      E) 'The second AI winter (1987-1993)'
    Asserts:
      1. Two-stage generation: approved questions and generated answers are created.
      2. Questions across all 5 topics are 100% topic-specific with ZERO generic intrusions.
      3. Pairwise question overlap across all 5 topics is strictly 0.
      4. Answers satisfy completeness with 2-4 points and completeness score >= 0.65.
      5. Internal provenance (source_based_points, ai_enriched_points) is tracked.
      6. Student markdown has ZERO raw provenance tags like '[SOURCE_VERIFIED]'.
      7. Information pyramid holds: Detailed > Exam Notes > Quick.
    """
    db = SessionLocal()
    materials = db.query(StudyMaterial).filter(StudyMaterial.file_name.like("%AI - UNIT 1%")).all()

    target_topics = [
        ("A", "A boom of AI (1980-1987)"),
        ("B", "History of Artificial Intelligence"),
        ("C", "So, we can define AI as:"),
        ("D", "The first AI winter (1974-1980)"),
        ("E", "The second AI winter (1987-1993)")
    ]

    topic_results = {}
    for code, t_name in target_topics:
        QuestionDeduplicator.clear_cache("Artificial Intelligence")
        chunks = DocumentParserService.retrieve_topic_chunks(materials, t_name)
        res = ClaudeSummaryService.generate_all_tiers(
            subject_name="Artificial Intelligence",
            topic_name=t_name,
            unit_name="UNIT I INTELLIGENT AGENTS",
            retrieved_chunks=chunks
        )
        topic_results[code] = res

    # 1. Assert Information Pyramid for all 5
    for code, res in topic_results.items():
        len_d = len(res["detailed"]["content_markdown"])
        len_e = len(res["exam_notes"]["content_markdown"])
        len_q = len(res["quick"]["content_markdown"])
        assert len_d > len_e > len_q, f"Topic {code} failed information pyramid: {len_d} > {len_e} > {len_q}"

    # 2. Assert Zero raw metadata tags in student markdown across all 5 topics
    for code, res in topic_results.items():
        for tier in ["detailed", "exam_notes", "quick"]:
            text = res[tier]["content_markdown"]
            assert "[SOURCE_VERIFIED]" not in text, f"Raw tag [SOURCE_VERIFIED] leaked in Topic {code} {tier}!"
            assert "[AI_ENRICHED]" not in text, f"Raw tag [AI_ENRICHED] leaked in Topic {code} {tier}!"
            assert "*Status*:" not in text, f"Raw status leaked in Topic {code} {tier}!"

    # 3. Assert Topic A (Boom) questions and answers
    exam_md_a = topic_results["A"]["exam_notes"]["content_markdown"]
    detailed_md_a = topic_results["A"]["detailed"]["content_markdown"]
    assert "Define Artificial Intelligence" not in exam_md_a
    assert "two primary goals of Artificial Intelligence" not in exam_md_a
    assert "four core cognitive capabilities" not in exam_md_a
    assert any(k in exam_md_a.lower() for k in ["1980", "1987", "expert system", "stanford", "boom"])
    assert any(k in detailed_md_a.lower() for k in ["expert system", "1980", "stanford university"])

    # 4. Assert Topic D (First Winter) questions and answers
    exam_md_d = topic_results["D"]["exam_notes"]["content_markdown"]
    assert "Define Artificial Intelligence" not in exam_md_d
    assert any(k in exam_md_d.lower() for k in ["1974", "1980", "funding", "winter", "lighthill"])

    # 5. Assert Topic E (Second Winter) questions and answers
    exam_md_e = topic_results["E"]["exam_notes"]["content_markdown"]
    assert "Define Artificial Intelligence" not in exam_md_e
    assert any(k in exam_md_e.lower() for k in ["1987", "1993", "funding", "cost", "winter", "lisp"])

    # 6. Extract questions and assert pairwise zero-overlap across all 5 topics
    question_map = {}
    for code, res in topic_results.items():
        s_data = res["structured_data"]
        # Ensure approved questions were recorded
        assert len(s_data.get("approved_questions", [])) >= 4, f"Topic {code} must have approved questions recorded."
        q_list = [q["question"] for q in s_data.get("two_mark_questions", [])]
        assert len(q_list) >= 3, f"Topic {code} must have at least 3 two-mark questions."
        question_map[code] = q_list

        # Assert answer completeness and internal provenance
        for q_obj in s_data.get("two_mark_questions", []):
            ans = q_obj["answer"]
            assert len(ans.split()) >= 12, f"Answer too short in Topic {code}: {ans}"
            assert q_obj.get("completeness_score", 0.0) >= 0.65, f"Completeness score too low in Topic {code}"
            assert "source_based_points" in q_obj, f"Missing source_based_points in Topic {code}"
            assert "ai_enriched_points" in q_obj, f"Missing ai_enriched_points in Topic {code}"

    # Pairwise comparison
    codes = list(question_map.keys())
    for i in range(len(codes)):
        for j in range(i + 1, len(codes)):
            c1, c2 = codes[i], codes[j]
            overlap = set(question_map[c1]).intersection(set(question_map[c2]))
            assert len(overlap) == 0, f"Overlap found between Topic {c1} and Topic {c2}: {overlap}"

    db.close()

