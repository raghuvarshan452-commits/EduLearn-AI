"""
Offline SQLite storage layer for the Tamil Nadu Class 10 Corpus Processing Engine.
Completely independent of the EduLearn AI student database (edufusion.db).
"""
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS documents (
    doc_id INTEGER PRIMARY KEY AUTOINCREMENT,
    relative_path TEXT UNIQUE NOT NULL,
    file_name TEXT NOT NULL,
    file_size_bytes INTEGER NOT NULL DEFAULT 0,
    sha256 TEXT,
    document_type TEXT NOT NULL DEFAULT 'UNKNOWN',
    textbook_category TEXT,
    subject TEXT NOT NULL DEFAULT 'UNKNOWN',
    medium TEXT NOT NULL DEFAULT 'UNKNOWN',
    academic_year TEXT NOT NULL DEFAULT 'UNKNOWN',
    exam_year TEXT NOT NULL DEFAULT 'UNKNOWN',
    exam_type TEXT NOT NULL DEFAULT 'UNKNOWN',
    exam_date TEXT NOT NULL DEFAULT 'UNKNOWN',
    syllabus_scope TEXT NOT NULL DEFAULT 'UNKNOWN',
    source_reliability TEXT NOT NULL DEFAULT 'UNKNOWN',
    district TEXT NOT NULL DEFAULT 'UNKNOWN',
    publisher_or_source TEXT NOT NULL DEFAULT 'UNKNOWN',
    textbook_edition TEXT NOT NULL DEFAULT 'UNKNOWN',
    priority_tier INTEGER NOT NULL DEFAULT 4,
    num_pages INTEGER DEFAULT NULL,
    extraction_tier TEXT DEFAULT NULL,
    extraction_method TEXT DEFAULT NULL,
    extraction_confidence REAL DEFAULT 0.0,
    processing_status TEXT NOT NULL DEFAULT 'PENDING',
    verification_status TEXT NOT NULL DEFAULT 'PENDING',
    is_exact_duplicate INTEGER NOT NULL DEFAULT 0,
    duplicate_of_doc_id INTEGER REFERENCES documents(doc_id),
    error_message TEXT,
    processed_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_docs_priority ON documents(priority_tier);
CREATE INDEX IF NOT EXISTS idx_docs_status ON documents(processing_status);
CREATE INDEX IF NOT EXISTS idx_docs_sha256 ON documents(sha256);
CREATE INDEX IF NOT EXISTS idx_docs_subject_medium ON documents(subject, medium);

CREATE TABLE IF NOT EXISTS document_pages (
    page_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    page_number INTEGER NOT NULL,
    raw_text TEXT,
    cleaned_text TEXT,
    char_count INTEGER NOT NULL DEFAULT 0,
    tamil_char_count INTEGER NOT NULL DEFAULT 0,
    ascii_alpha_count INTEGER NOT NULL DEFAULT 0,
    watermark_only INTEGER NOT NULL DEFAULT 0,
    ocr_required INTEGER NOT NULL DEFAULT 0,
    encoding_issue TEXT,
    extraction_method TEXT,
    confidence REAL NOT NULL DEFAULT 0.0,
    UNIQUE(doc_id, page_number)
);

CREATE INDEX IF NOT EXISTS idx_pages_doc ON document_pages(doc_id);

CREATE TABLE IF NOT EXISTS questions (
    question_id TEXT PRIMARY KEY,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    source_document TEXT NOT NULL,
    source_page INTEGER,
    subject TEXT NOT NULL DEFAULT 'UNKNOWN',
    medium TEXT NOT NULL DEFAULT 'UNKNOWN',
    chapter TEXT,
    topic TEXT,
    question_number TEXT,
    question_text TEXT NOT NULL,
    marks INTEGER,
    question_type TEXT,
    academic_year TEXT,
    exam_year TEXT,
    exam_type TEXT NOT NULL DEFAULT 'UNKNOWN',
    syllabus_scope TEXT NOT NULL DEFAULT 'UNKNOWN',
    extraction_method TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.0,
    verification_status TEXT NOT NULL DEFAULT 'PENDING',
    normalized_hash TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_q_doc ON questions(doc_id);
CREATE INDEX IF NOT EXISTS idx_q_subject ON questions(subject, medium);
CREATE INDEX IF NOT EXISTS idx_q_hash ON questions(normalized_hash);

CREATE TABLE IF NOT EXISTS answers (
    answer_id TEXT PRIMARY KEY,
    question_id TEXT REFERENCES questions(question_id) ON DELETE SET NULL,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    source_document TEXT NOT NULL,
    source_page INTEGER,
    subject TEXT NOT NULL DEFAULT 'UNKNOWN',
    medium TEXT NOT NULL DEFAULT 'UNKNOWN',
    question_number TEXT,
    answer_text TEXT NOT NULL,
    extraction_method TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.0,
    verification_status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS duplicate_links (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id_a INTEGER REFERENCES documents(doc_id) ON DELETE CASCADE,
    doc_id_b INTEGER REFERENCES documents(doc_id) ON DELETE CASCADE,
    question_id_a TEXT REFERENCES questions(question_id) ON DELETE CASCADE,
    question_id_b TEXT REFERENCES questions(question_id) ON DELETE CASCADE,
    duplicate_type TEXT NOT NULL,
    similarity_score REAL NOT NULL DEFAULT 1.0,
    notes TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS processing_runs (
    run_id INTEGER PRIMARY KEY AUTOINCREMENT,
    started_at TEXT NOT NULL,
    finished_at TEXT,
    priority_filter TEXT,
    docs_attempted INTEGER NOT NULL DEFAULT 0,
    docs_succeeded INTEGER NOT NULL DEFAULT 0,
    docs_ocr_required INTEGER NOT NULL DEFAULT 0,
    docs_needs_review INTEGER NOT NULL DEFAULT 0,
    docs_failed INTEGER NOT NULL DEFAULT 0,
    questions_extracted INTEGER NOT NULL DEFAULT 0,
    status TEXT NOT NULL DEFAULT 'RUNNING'
);

CREATE TABLE IF NOT EXISTS validation_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER REFERENCES documents(doc_id) ON DELETE CASCADE,
    question_id TEXT REFERENCES questions(question_id) ON DELETE CASCADE,
    check_name TEXT NOT NULL,
    severity TEXT NOT NULL,
    message TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- Phase 2: Canonical Textbook Intelligence & Shared Question Bank Tables
CREATE TABLE IF NOT EXISTS textbook_chapters (
    chapter_id TEXT PRIMARY KEY,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    board TEXT NOT NULL DEFAULT 'TN State Board',
    class_level TEXT NOT NULL DEFAULT '10',
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    subdivision TEXT,
    edition TEXT NOT NULL DEFAULT 'UNKNOWN',
    chapter_number INTEGER,
    chapter_title TEXT NOT NULL,
    book_start_page INTEGER,
    book_end_page INTEGER,
    pdf_start_page INTEGER,
    pdf_end_page INTEGER,
    source_document TEXT NOT NULL,
    source_pages_json TEXT NOT NULL DEFAULT '[]',
    verification_status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chapters_doc ON textbook_chapters(doc_id);
CREATE INDEX IF NOT EXISTS idx_chapters_subj_med ON textbook_chapters(subject, medium);

CREATE TABLE IF NOT EXISTS textbook_topics (
    topic_id TEXT PRIMARY KEY,
    chapter_id TEXT NOT NULL REFERENCES textbook_chapters(chapter_id) ON DELETE CASCADE,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    topic_number TEXT,
    topic_title TEXT NOT NULL,
    content_excerpt TEXT,
    source_page INTEGER,
    verification_status TEXT NOT NULL DEFAULT 'PENDING',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_topics_chapter ON textbook_topics(chapter_id);

CREATE TABLE IF NOT EXISTS book_back_questions (
    question_id TEXT PRIMARY KEY,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    board TEXT NOT NULL DEFAULT 'TN State Board',
    class_level TEXT NOT NULL DEFAULT '10',
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    edition TEXT NOT NULL DEFAULT 'UNKNOWN',
    chapter_id TEXT REFERENCES textbook_chapters(chapter_id) ON DELETE SET NULL,
    chapter_title TEXT NOT NULL DEFAULT 'UNKNOWN',
    topic_id TEXT REFERENCES textbook_topics(topic_id) ON DELETE SET NULL,
    question_number TEXT,
    question_text TEXT NOT NULL,
    question_type TEXT NOT NULL DEFAULT 'short_answer',
    marks INTEGER,
    options_json TEXT NOT NULL DEFAULT '[]',
    correct_answer TEXT,
    answer_explanation TEXT,
    answer_provenance TEXT NOT NULL DEFAULT 'NONE',
    answer_source_document TEXT,
    answer_source_page INTEGER,
    answer_confidence REAL DEFAULT 0.0,
    source_document TEXT NOT NULL,
    source_page INTEGER,
    extraction_method TEXT NOT NULL DEFAULT 'pymupdf_textbook_parser',
    confidence REAL NOT NULL DEFAULT 0.0,
    verification_status TEXT NOT NULL DEFAULT 'PENDING',
    normalized_hash TEXT,
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_bbq_doc ON book_back_questions(doc_id);
CREATE INDEX IF NOT EXISTS idx_bbq_chapter ON book_back_questions(chapter_id);
CREATE INDEX IF NOT EXISTS idx_bbq_subj_med ON book_back_questions(subject, medium);
CREATE INDEX IF NOT EXISTS idx_bbq_hash ON book_back_questions(normalized_hash);

CREATE TABLE IF NOT EXISTS cross_medium_links (
    link_id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    english_id TEXT NOT NULL,
    tamil_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    match_method TEXT NOT NULL,
    confidence REAL NOT NULL DEFAULT 0.0,
    verification_status TEXT NOT NULL DEFAULT 'PENDING',
    notes TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(entity_type, english_id, tamil_id)
);

CREATE TABLE IF NOT EXISTS ocr_cache (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER REFERENCES documents(doc_id) ON DELETE CASCADE,
    source_document TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    provider_name TEXT NOT NULL,
    model_name TEXT NOT NULL,
    languages TEXT NOT NULL,
    extracted_text TEXT NOT NULL DEFAULT '',
    confidence REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL,
    error_message TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(source_document, page_number, provider_name, languages)
);

-- Phase 3: Public Examination Intelligence Tables
CREATE TABLE IF NOT EXISTS exam_question_analysis (
    question_id TEXT PRIMARY KEY REFERENCES questions(question_id) ON DELETE CASCADE,
    normalized_text TEXT NOT NULL,
    normalized_hash TEXT NOT NULL,
    mapped_chapter_id TEXT REFERENCES textbook_chapters(chapter_id) ON DELETE SET NULL,
    mapped_chapter_title TEXT NOT NULL DEFAULT 'UNMAPPED',
    chapter_mapping_method TEXT,
    chapter_mapping_confidence REAL NOT NULL DEFAULT 0.0,
    chapter_mapping_status TEXT NOT NULL DEFAULT 'UNMAPPED',
    book_back_match_id TEXT REFERENCES book_back_questions(question_id) ON DELETE SET NULL,
    book_back_similarity REAL NOT NULL DEFAULT 0.0,
    priority_score REAL NOT NULL DEFAULT 0.0,
    priority_category TEXT NOT NULL DEFAULT 'ADDITIONAL PRACTICE',
    ranking_explanation_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_eqa_chapter ON exam_question_analysis(mapped_chapter_id);
CREATE INDEX IF NOT EXISTS idx_eqa_priority ON exam_question_analysis(priority_category, priority_score DESC);

CREATE TABLE IF NOT EXISTS question_clusters (
    cluster_id TEXT PRIMARY KEY,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    relation_type TEXT NOT NULL,
    canonical_question_text TEXT NOT NULL,
    occurrence_count INTEGER NOT NULL DEFAULT 1,
    distinct_exam_years_json TEXT NOT NULL DEFAULT '[]',
    member_question_ids_json TEXT NOT NULL DEFAULT '[]',
    sources_json TEXT NOT NULL DEFAULT '[]',
    avg_similarity REAL NOT NULL DEFAULT 1.0,
    verification_status TEXT NOT NULL DEFAULT 'AUTO_EXTRACTED',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_qclusters_subj ON question_clusters(subject, relation_type);

-- Phase 5: Answer Guide Intelligence, Chapter Content Sections, Verification & Tamil OCR Tables
CREATE TABLE IF NOT EXISTS answer_guide_documents (
    guide_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER UNIQUE NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    guide_title TEXT NOT NULL,
    publisher TEXT NOT NULL DEFAULT 'UNKNOWN',
    edition_year TEXT NOT NULL DEFAULT 'UNKNOWN',
    relative_path TEXT NOT NULL,
    num_pages INTEGER NOT NULL DEFAULT 0,
    encoding_type TEXT NOT NULL DEFAULT 'UNKNOWN',
    extraction_method TEXT NOT NULL DEFAULT 'pymupdf',
    extraction_status TEXT NOT NULL DEFAULT 'PENDING',
    answers_extracted_count INTEGER NOT NULL DEFAULT 0,
    notes TEXT,
    processed_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS extracted_guide_answers (
    guide_answer_id TEXT PRIMARY KEY,
    guide_id INTEGER NOT NULL REFERENCES answer_guide_documents(guide_id) ON DELETE CASCADE,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    guide_title TEXT NOT NULL,
    edition_year TEXT NOT NULL DEFAULT 'UNKNOWN',
    chapter_heading TEXT NOT NULL DEFAULT 'UNKNOWN',
    section_heading TEXT,
    question_number TEXT,
    question_text TEXT NOT NULL,
    answer_text TEXT NOT NULL,
    explanation_text TEXT,
    marks INTEGER,
    source_document TEXT NOT NULL,
    source_page INTEGER NOT NULL,
    extraction_method TEXT NOT NULL DEFAULT 'pymupdf_sura_parser',
    completeness_flag TEXT NOT NULL DEFAULT 'COMPLETE',
    is_duplicate INTEGER NOT NULL DEFAULT 0,
    normalized_q_hash TEXT NOT NULL,
    verification_status TEXT NOT NULL DEFAULT 'AUTO_EXTRACTED',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ega_guide ON extracted_guide_answers(guide_id);
CREATE INDEX IF NOT EXISTS idx_ega_subj_med ON extracted_guide_answers(subject, medium);
CREATE INDEX IF NOT EXISTS idx_ega_qhash ON extracted_guide_answers(normalized_q_hash);

CREATE TABLE IF NOT EXISTS question_answer_matches (
    match_id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id TEXT NOT NULL REFERENCES book_back_questions(question_id) ON DELETE CASCADE,
    guide_answer_id TEXT REFERENCES extracted_guide_answers(guide_answer_id) ON DELETE SET NULL,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    chapter_id TEXT REFERENCES textbook_chapters(chapter_id) ON DELETE SET NULL,
    match_method TEXT NOT NULL,
    match_score REAL NOT NULL DEFAULT 0.0,
    answer_provenance TEXT NOT NULL DEFAULT 'ANSWER_UNAVAILABLE',
    completeness_status TEXT NOT NULL DEFAULT 'MISSING',
    review_flag INTEGER NOT NULL DEFAULT 0,
    source_guide_document TEXT,
    source_guide_page INTEGER,
    notes TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(question_id)
);

CREATE INDEX IF NOT EXISTS idx_qam_subj ON question_answer_matches(subject, answer_provenance);
CREATE INDEX IF NOT EXISTS idx_qam_chap ON question_answer_matches(chapter_id);

CREATE TABLE IF NOT EXISTS chapter_content_sections (
    section_id TEXT PRIMARY KEY,
    chapter_id TEXT NOT NULL REFERENCES textbook_chapters(chapter_id) ON DELETE CASCADE,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    section_type TEXT NOT NULL,
    heading TEXT NOT NULL,
    subtopic_title TEXT,
    content_text TEXT NOT NULL,
    page_start INTEGER,
    page_end INTEGER,
    source_document TEXT NOT NULL,
    extraction_method TEXT NOT NULL DEFAULT 'pymupdf_chapter_structurer',
    verification_status TEXT NOT NULL DEFAULT 'AUTO_EXTRACTED',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_ccs_chapter ON chapter_content_sections(chapter_id, section_type);

CREATE TABLE IF NOT EXISTS verification_records (
    verification_id INTEGER PRIMARY KEY AUTOINCREMENT,
    entity_type TEXT NOT NULL,
    entity_id TEXT NOT NULL,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    relevance_score REAL NOT NULL DEFAULT 0.0,
    completeness_score REAL NOT NULL DEFAULT 0.0,
    consistency_ok INTEGER NOT NULL DEFAULT 0,
    math_check_status TEXT NOT NULL DEFAULT 'NOT_APPLICABLE',
    tamil_unicode_ok INTEGER NOT NULL DEFAULT 1,
    traceability_ok INTEGER NOT NULL DEFAULT 1,
    recommended_provenance TEXT NOT NULL,
    verification_method TEXT NOT NULL DEFAULT 'deterministic_verifier',
    human_review_required INTEGER NOT NULL DEFAULT 0,
    evidence_notes TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(entity_type, entity_id)
);

CREATE INDEX IF NOT EXISTS idx_ver_subj ON verification_records(subject, recommended_provenance);

CREATE TABLE IF NOT EXISTS tamil_ocr_results (
    ocr_result_id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER REFERENCES documents(doc_id) ON DELETE CASCADE,
    source_document TEXT NOT NULL,
    document_category TEXT NOT NULL,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    provider_name TEXT NOT NULL,
    languages TEXT NOT NULL,
    status TEXT NOT NULL,
    extracted_text TEXT NOT NULL DEFAULT '',
    tamil_char_count INTEGER NOT NULL DEFAULT 0,
    accuracy_assessment TEXT,
    error_message TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(source_document, page_number, provider_name)
);

-- Phase 5 Tamil Content Recovery: Resumable Page-Level OCR Checkpoint & Formula Audit Table
CREATE TABLE IF NOT EXISTS tamil_ocr_pages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    doc_id INTEGER NOT NULL REFERENCES documents(doc_id) ON DELETE CASCADE,
    stage TEXT NOT NULL,
    subject TEXT NOT NULL,
    medium TEXT NOT NULL,
    exam_year TEXT DEFAULT 'UNKNOWN',
    source_document TEXT NOT NULL,
    page_number INTEGER NOT NULL,
    dpi INTEGER NOT NULL DEFAULT 300,
    psm INTEGER NOT NULL DEFAULT 3,
    languages TEXT NOT NULL DEFAULT 'tam+eng',
    engine_name TEXT NOT NULL DEFAULT 'tesseract_local',
    raw_text TEXT NOT NULL DEFAULT '',
    cleaned_text TEXT NOT NULL DEFAULT '',
    raw_file_path TEXT,
    cleaned_file_path TEXT,
    char_count INTEGER NOT NULL DEFAULT 0,
    tamil_char_count INTEGER NOT NULL DEFAULT 0,
    english_char_count INTEGER NOT NULL DEFAULT 0,
    confidence REAL NOT NULL DEFAULT 0.0,
    elapsed_seconds REAL NOT NULL DEFAULT 0.0,
    formula_hazards_json TEXT NOT NULL DEFAULT '[]',
    formula_review_required INTEGER NOT NULL DEFAULT 0,
    vision_route_recommended INTEGER NOT NULL DEFAULT 0,
    processing_status TEXT NOT NULL DEFAULT 'OCR_EXTRACTED',
    error_message TEXT,
    created_at TEXT NOT NULL,
    UNIQUE(doc_id, page_number, stage)
);

CREATE INDEX IF NOT EXISTS idx_top_stage_doc ON tamil_ocr_pages(stage, doc_id);
CREATE INDEX IF NOT EXISTS idx_top_status ON tamil_ocr_pages(processing_status);
"""


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class CorpusDatabase:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    def _init_schema(self) -> None:
        with self.connect() as conn:
            conn.executescript(SCHEMA_SQL)

    def upsert_document(self, doc: Dict[str, Any]) -> int:
        now = utc_now_iso()
        with self.connect() as conn:
            existing = conn.execute(
                "SELECT doc_id FROM documents WHERE relative_path = ?",
                (doc["relative_path"],),
            ).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE documents SET
                        file_name = ?, file_size_bytes = ?,
                        sha256 = COALESCE(?, sha256),
                        document_type = ?, textbook_category = ?,
                        subject = ?, medium = ?,
                        academic_year = ?, exam_year = ?, exam_type = ?, exam_date = ?,
                        syllabus_scope = ?, source_reliability = ?,
                        district = ?, publisher_or_source = ?, textbook_edition = ?,
                        priority_tier = ?, updated_at = ?
                    WHERE doc_id = ?
                    """,
                    (
                        doc["file_name"], doc["file_size_bytes"], doc.get("sha256"),
                        doc["document_type"], doc.get("textbook_category"),
                        doc["subject"], doc["medium"],
                        doc["academic_year"], doc["exam_year"], doc["exam_type"], doc["exam_date"],
                        doc["syllabus_scope"], doc["source_reliability"],
                        doc["district"], doc["publisher_or_source"], doc["textbook_edition"],
                        doc["priority_tier"], now, existing["doc_id"],
                    ),
                )
                return int(existing["doc_id"])

            cur = conn.execute(
                """
                INSERT INTO documents (
                    relative_path, file_name, file_size_bytes, sha256,
                    document_type, textbook_category, subject, medium,
                    academic_year, exam_year, exam_type, exam_date,
                    syllabus_scope, source_reliability, district,
                    publisher_or_source, textbook_edition, priority_tier,
                    processing_status, verification_status, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'PENDING', 'PENDING', ?)
                """,
                (
                    doc["relative_path"], doc["file_name"], doc["file_size_bytes"], doc.get("sha256"),
                    doc["document_type"], doc.get("textbook_category"), doc["subject"], doc["medium"],
                    doc["academic_year"], doc["exam_year"], doc["exam_type"], doc["exam_date"],
                    doc["syllabus_scope"], doc["source_reliability"], doc["district"],
                    doc["publisher_or_source"], doc["textbook_edition"], doc["priority_tier"], now,
                ),
            )
            return int(cur.lastrowid)

    def update_document_processing(
        self,
        doc_id: int,
        *,
        sha256: Optional[str] = None,
        num_pages: Optional[int] = None,
        extraction_tier: Optional[str] = None,
        extraction_method: Optional[str] = None,
        extraction_confidence: float = 0.0,
        processing_status: str = "COMPLETED",
        verification_status: str = "PENDING",
        error_message: Optional[str] = None,
    ) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute(
                """
                UPDATE documents SET
                    sha256 = COALESCE(?, sha256),
                    num_pages = COALESCE(?, num_pages),
                    extraction_tier = ?,
                    extraction_method = ?,
                    extraction_confidence = ?,
                    processing_status = ?,
                    verification_status = ?,
                    error_message = ?,
                    processed_at = ?,
                    updated_at = ?
                WHERE doc_id = ?
                """,
                (
                    sha256, num_pages, extraction_tier, extraction_method,
                    extraction_confidence, processing_status, verification_status,
                    error_message, now, now, doc_id,
                ),
            )

    def replace_document_pages(self, doc_id: int, pages: List[Dict[str, Any]]) -> None:
        with self.connect() as conn:
            conn.execute("DELETE FROM document_pages WHERE doc_id = ?", (doc_id,))
            conn.executemany(
                """
                INSERT INTO document_pages (
                    doc_id, page_number, raw_text, cleaned_text,
                    char_count, tamil_char_count, ascii_alpha_count,
                    watermark_only, ocr_required, encoding_issue,
                    extraction_method, confidence
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        doc_id, p["page_number"], p.get("raw_text", ""), p.get("cleaned_text", ""),
                        p.get("char_count", 0), p.get("tamil_char_count", 0), p.get("ascii_alpha_count", 0),
                        1 if p.get("watermark_only") else 0,
                        1 if p.get("ocr_required") else 0,
                        p.get("encoding_issue"), p.get("extraction_method"), p.get("confidence", 0.0),
                    )
                    for p in pages
                ],
            )

    def replace_document_questions(self, doc_id: int, questions: List[Dict[str, Any]]) -> None:
        now = utc_now_iso()
        with self.connect() as conn:
            conn.execute("DELETE FROM questions WHERE doc_id = ?", (doc_id,))
            conn.executemany(
                """
                INSERT INTO questions (
                    question_id, doc_id, source_document, source_page,
                    subject, medium, chapter, topic, question_number,
                    question_text, marks, question_type, academic_year,
                    exam_year, exam_type, syllabus_scope, extraction_method,
                    confidence, verification_status, normalized_hash, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                [
                    (
                        q["question_id"], doc_id, q["source_document"], q.get("source_page"),
                        q["subject"], q["medium"], q.get("chapter"), q.get("topic"),
                        q.get("question_number"), q["question_text"], q.get("marks"),
                        q.get("question_type"), q.get("academic_year"), q.get("exam_year"),
                        q["exam_type"], q.get("syllabus_scope", "UNKNOWN"),
                        q["extraction_method"], q.get("confidence", 0.0),
                        q.get("verification_status", "PENDING"), q.get("normalized_hash"), now,
                    )
                    for q in questions
                ],
            )

    def add_validation_logs(self, logs: List[Dict[str, Any]]) -> None:
        if not logs:
            return
        now = utc_now_iso()
        with self.connect() as conn:
            conn.executemany(
                """
                INSERT INTO validation_logs (doc_id, question_id, check_name, severity, message, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                [
                    (l.get("doc_id"), l.get("question_id"), l["check_name"], l["severity"], l["message"], now)
                    for l in logs
                ],
            )

    def get_documents_for_processing(
        self,
        priority_tier: Optional[int] = None,
        retry_failed_only: bool = False,
        force: bool = False,
        limit: Optional[int] = None,
    ) -> List[Dict[str, Any]]:
        clauses = []
        params: List[Any] = []
        if priority_tier is not None:
            clauses.append("priority_tier = ?")
            params.append(priority_tier)
        if retry_failed_only:
            clauses.append("processing_status = 'EXTRACTION_FAILED'")
        elif not force:
            clauses.append("processing_status = 'PENDING'")

        where_sql = ("WHERE " + " AND ".join(clauses)) if clauses else ""
        limit_sql = f"LIMIT {int(limit)}" if limit else ""
        sql = f"SELECT * FROM documents {where_sql} ORDER BY priority_tier ASC, doc_id ASC {limit_sql}"
        with self.connect() as conn:
            return [dict(r) for r in conn.execute(sql, params).fetchall()]
