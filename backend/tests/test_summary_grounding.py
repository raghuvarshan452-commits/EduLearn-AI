import pytest
from app.services.document_parser import DocumentParserService
from app.services.ai_service import AIService

class MockProcessedDoc:
    def __init__(self, text, headings):
        self.extracted_text = text
        self.structured_headings = headings

class MockMaterial:
    def __init__(self, name, text, headings):
        self.file_name = name
        self.processed_doc = MockProcessedDoc(text, headings)

def test_topic_specific_hybrid_retrieval_and_boundary():
    # Multi-topic document text with clear page and section markers
    doc_text = """--- Page 1 ---
# Unit 1: Foundations of Database Systems
## Section 1.1: Database Architecture
Database architecture is defined as the structural design of a DBMS dividing the system into logical layers.
The three-tier ANSI-SPARC architecture comprises the external schema, conceptual schema, and internal schema.
Physical data independence protects conceptual schema from changes in physical storage structures.
Logical data independence protects external views from changes in the conceptual schema.
For example, adding an index to a table changes only the internal schema without modifying application views.

--- Page 2 ---
## Section 1.2: Relational Data Model
The relational model represents data as two-dimensional relations consisting of tuples and attributes.
Integrity constraints enforce domain integrity, entity integrity via primary keys, and referential integrity via foreign keys.

--- Page 3 ---
# Unit 2: Advanced Storage & Optimization
## Section 2.1: B+ Tree Indexing
B+ trees are balanced search trees where internal nodes store search keys and leaf nodes store data pointers.
Query optimization evaluates multiple execution plans to select the minimum estimated cost plan.
"""

    headings = [
        {"title": "Database Architecture", "page": 1},
        {"title": "Relational Data Model", "page": 2},
        {"title": "B+ Tree Indexing", "page": 3}
    ]

    materials = [MockMaterial("CS301_Complete_Notes.pdf", doc_text, headings)]

    # 1. Retrieve chunks for "Database Architecture"
    arch_chunks = DocumentParserService.retrieve_topic_chunks(
        materials=materials,
        topic_name="Database Architecture",
        subtopics=["Three-tier ANSI-SPARC", "Data Independence"],
        unit_name="Unit 1: Foundations"
    )

    assert len(arch_chunks) > 0
    # Must retrieve Page 1
    assert any(c["page"] == 1 for c in arch_chunks)
    # Must NOT include Page 3 (B+ Trees)
    assert not any("B+ Tree Indexing" in c["text"] for c in arch_chunks)

    # 2. Generate summary for Database Architecture
    summary = AIService.generate_summary(
        subject_name="Database Management Systems",
        topic_name="Database Architecture",
        mode="exam_notes",
        source_headings=headings,
        retrieved_chunks=arch_chunks
    )

    content = summary["content_markdown"]
    # Verify topic is covered
    assert "Database Architecture" in content
    # Verify unrelated topics are strictly excluded
    assert "B+ Tree" not in content
    assert "Query optimization" not in content

    # Verify citations
    assert len(summary["source_references"]) > 0
    assert summary["source_references"][0]["page"] == 1
    assert "CS301_Complete_Notes.pdf" in summary["source_references"][0]["file_name"]

def test_unrepresented_topic_safety_notice():
    doc_text = """--- Page 1 ---
## Section 1.1: Database Architecture
Database architecture provides structural isolation across three schema tiers.
"""
    headings = [{"title": "Database Architecture", "page": 1}]
    materials = [MockMaterial("Notes.pdf", doc_text, headings)]

    # Query an unrepresented topic
    empty_chunks = DocumentParserService.retrieve_topic_chunks(
        materials=materials,
        topic_name="Quantum Cryptography",
        subtopics=["Qubits", "Entanglement"],
        unit_name="Unit 9"
    )

    assert len(empty_chunks) == 0

    summary = AIService.generate_summary(
        subject_name="Database Management Systems",
        topic_name="Quantum Cryptography",
        mode="exam_notes",
        source_headings=headings,
        retrieved_chunks=empty_chunks
    )

    # Must output the explicit safety notice, NOT hallucinations
    assert "Insufficient information in the uploaded material" in summary["content_markdown"]
    assert len(summary["key_definitions"]) == 0
    assert len(summary["formulas"]) == 0

