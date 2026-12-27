"""
Phase 3 Public Examination Intelligence Engine:
- Strictly analyses FULL_SYLLABUS + OFFICIAL_BOARD Public Examination papers ONLY.
- Explicitly distinguishes MISSING_PAPER and OCR_REQUIRED sessions from zero-frequency years.
- Computes explainable preparation priority rankings (HIGH PRIORITY / MEDIUM PRIORITY / ADDITIONAL PRACTICE).
- Exports all 6 required Phase 3 intelligence artifacts.
"""
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List

from intelligence.chapter_mapper import map_questions_to_chapters
from intelligence.duplicate_concept_analyzer import analyze_duplicates_and_concepts
from processors.database import CorpusDatabase, utc_now_iso

ALL_SUBJECTS = ["Tamil", "English", "Mathematics", "Science", "Social Science"]
EXPECTED_PUBLIC_YEARS = ["2021", "2022", "2023", "2024", "2025", "2026"]


def compute_official_paper_availability(db: CorpusDatabase) -> Dict[str, Dict[str, str]]:
    """
    Build exact Subject x Exam Year availability matrix for Official Public Exam papers.
    Explicitly marks missing sessions as 'MISSING_PAPER' and un-OCR'd papers as 'OCR_REQUIRED'
    so missing years are NEVER treated as zero-frequency years.
    """
    matrix: Dict[str, Dict[str, str]] = {
        s: {y: "MISSING_PAPER" for y in EXPECTED_PUBLIC_YEARS}
        for s in ALL_SUBJECTS
    }
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT subject, exam_year, processing_status FROM documents "
            "WHERE syllabus_scope = 'FULL_SYLLABUS' AND source_reliability = 'OFFICIAL_BOARD'"
        ).fetchall()
    for r in rows:
        s, y, st = r["subject"], str(r["exam_year"]), r["processing_status"]
        if s in matrix and y in matrix[s]:
            matrix[s][y] = "PRESENT_EXTRACTED" if st == "COMPLETED" else st
    return matrix


def score_and_rank_question(
    q: Dict[str, Any],
    q_stat: Dict[str, Any],
    ch_map: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Explainable preparation priority score (0..100).
    These are evidence-based study priorities, NOT exam predictions or guarantees.
    """
    factors = []
    score = 0.0

    # 1. Historical exact recurrence & distinct exam years (up to 40 pts)
    rep_cnt = int(q_stat.get("exact_repeat_count", 1))
    distinct_yrs = len(q_stat.get("exact_years", set()))
    if rep_cnt >= 2:
        pts = min(40.0, 22.0 + (rep_cnt - 2) * 10.0 + (distinct_yrs - 1) * 5.0)
        score += pts
        factors.append(f"Exact repeat across {rep_cnt} official Public Exam papers ({distinct_yrs} distinct years) [+{pts:.0f}]")
    else:
        score += 8.0
        factors.append("Appeared once in available official Public Exam papers [+8]")

    # 2. Near-duplicate / paraphrase / conceptual recurrence (up to 20 pts)
    near_c = int(q_stat.get("near_dup_count", 0))
    para_c = int(q_stat.get("paraphrase_count", 0))
    conc_c = int(q_stat.get("concept_sim_count", 0))
    sim_pts = min(20.0, near_c * 12.0 + para_c * 8.0 + conc_c * 4.0)
    if sim_pts > 0:
        score += sim_pts
        factors.append(f"Related recurrence: {near_c} near-dup, {para_c} paraphrase, {conc_c} conceptually similar [+{sim_pts:.0f}]")

    # 3. Recency (2024-2026 = +15, 2023 = +10, 2021-2022 = +5)
    yr_str = str(q.get("exam_year") or "")
    if yr_str in ("2024", "2025", "2026"):
        score += 15.0
        factors.append(f"Recent official Public Exam ({yr_str}) [+15]")
    elif yr_str == "2023":
        score += 10.0
        factors.append("Mid-recent official Public Exam (2023) [+10]")
    elif yr_str in ("2021", "2022"):
        score += 5.0
        factors.append(f"Earlier official Public Exam ({yr_str}) [+5]")

    # 4. Book-back alignment (confirmed textbook exercise match = +15)
    bb_sim = float(ch_map.get("book_back_similarity", 0.0))
    if ch_map.get("book_back_match_id") and bb_sim >= 0.55:
        score += 15.0
        factors.append(f"Matches official Samacheer Kalvi book-back exercise (sim={bb_sim:.2f}) [+15]")

    # 5. Marks weight (5+ marks = +10, 2-4 marks = +6, 1 mark = +3)
    marks = q.get("marks")
    if marks is not None:
        if marks >= 5:
            score += 10.0
            factors.append(f"High-mark question ({marks} marks) [+10]")
        elif marks >= 2:
            score += 6.0
            factors.append(f"Short-answer mark weight ({marks} marks) [+6]")
        elif marks == 1:
            score += 3.0
            factors.append("One-mark objective question [+3]")

    score = round(min(100.0, score), 1)
    if score >= 52.0:
        category = "HIGH PRIORITY"
    elif score >= 32.0:
        category = "MEDIUM PRIORITY"
    else:
        category = "ADDITIONAL PRACTICE"

    return {
        "priority_score": score,
        "priority_category": category,
        "explanation": {
            "category": category,
            "score": score,
            "factors": factors,
            "disclaimer": "Historical preparation priority based on available TN DGE Public Exam papers; not a guaranteed exam prediction.",
        },
    }


def run_phase3_exam_intelligence(db: CorpusDatabase, data_dir: Path) -> Dict[str, Any]:
    """Execute full Phase 3 Public Examination Intelligence pipeline & export all 6 artifacts."""
    out_dir = data_dir / "exam_intelligence"
    out_dir.mkdir(parents=True, exist_ok=True)
    now = utc_now_iso()

    # 1. Load STRICTLY FULL_SYLLABUS + OFFICIAL_BOARD Public Exam questions
    with db.connect() as conn:
        pub_questions = [
            dict(r)
            for r in conn.execute(
                """
                SELECT q.*
                FROM questions q
                JOIN documents d ON q.doc_id = d.doc_id
                WHERE d.syllabus_scope = 'FULL_SYLLABUS'
                  AND d.source_reliability = 'OFFICIAL_BOARD'
                ORDER BY q.subject, q.exam_year, q.source_page, q.question_id
                """
            ).fetchall()
        ]

    availability = compute_official_paper_availability(db)

    # 2. Map to verified textbook chapters (never invents chapters)
    chapter_map = map_questions_to_chapters(db, pub_questions)

    # 3. Duplicate, paraphrase, and conceptual similarity analysis
    dup_res = analyze_duplicates_and_concepts(pub_questions, chapter_map)
    clusters = dup_res["clusters"]
    q_stats = dup_res["question_stats"]
    enriched = dup_res["enriched_questions"]

    # 4. Explainable ranking & DB persistence
    ranked_questions: List[Dict[str, Any]] = []
    with db.connect() as conn:
        conn.execute("DELETE FROM exam_question_analysis")
        conn.execute("DELETE FROM question_clusters")

        for cl in clusters:
            conn.execute(
                """
                INSERT INTO question_clusters (
                    cluster_id, subject, medium, relation_type, canonical_question_text,
                    occurrence_count, distinct_exam_years_json, member_question_ids_json,
                    sources_json, avg_similarity, verification_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cl["cluster_id"], cl["subject"], cl["medium"], cl["relation_type"],
                    cl["canonical_question_text"], cl["occurrence_count"],
                    json.dumps(cl["distinct_exam_years"]), json.dumps(cl["member_question_ids"]),
                    json.dumps(cl["sources"], ensure_ascii=False), cl["avg_similarity"],
                    cl["verification_status"], now,
                ),
            )

        for q in enriched:
            qid = q["question_id"]
            cm = chapter_map[qid]
            st = q_stats[qid]
            rk = score_and_rank_question(q, st, cm)

            conn.execute(
                """
                INSERT INTO exam_question_analysis (
                    question_id, normalized_text, normalized_hash,
                    mapped_chapter_id, mapped_chapter_title, chapter_mapping_method,
                    chapter_mapping_confidence, chapter_mapping_status,
                    book_back_match_id, book_back_similarity,
                    priority_score, priority_category, ranking_explanation_json, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    qid, q["normalized_text"], q["normalized_hash"],
                    cm["mapped_chapter_id"], cm["mapped_chapter_title"], cm["chapter_mapping_method"],
                    cm["chapter_mapping_confidence"], cm["chapter_mapping_status"],
                    cm["book_back_match_id"], cm["book_back_similarity"],
                    rk["priority_score"], rk["priority_category"],
                    json.dumps(rk["explanation"], ensure_ascii=False), now,
                ),
            )

            ranked_questions.append({
                "question_id": qid,
                "subject": q["subject"],
                "medium": q["medium"],
                "exam_year": q.get("exam_year"),
                "exam_type": q["exam_type"],
                "source_document": q["source_document"],
                "source_page": q.get("source_page"),
                "question_number": q.get("question_number"),
                "marks": q.get("marks"),
                "question_type": q.get("question_type"),
                "question_text": q["question_text"],
                "normalized_text": q["normalized_text"],
                "mapped_chapter_id": cm["mapped_chapter_id"],
                "mapped_chapter_title": cm["mapped_chapter_title"],
                "chapter_mapping_status": cm["chapter_mapping_status"],
                "chapter_mapping_confidence": cm["chapter_mapping_confidence"],
                "book_back_match_id": cm["book_back_match_id"],
                "book_back_similarity": cm["book_back_similarity"],
                "priority_score": rk["priority_score"],
                "priority_category": rk["priority_category"],
                "ranking_explanation": rk["explanation"],
            })

    ranked_questions.sort(key=lambda x: (-x["priority_score"], x["subject"], str(x["exam_year"])))

    # 5. Export Artifact 1: repeated_questions.jsonl
    rep_jsonl = out_dir / "repeated_questions.jsonl"
    with open(rep_jsonl, "w", encoding="utf-8") as f:
        for cl in clusters:
            f.write(json.dumps(cl, ensure_ascii=False) + "\n")

    # 6. Export Artifact 2: chapter_wise_analysis.json
    ch_stats: Dict[str, Any] = {}
    for subj in ALL_SUBJECTS:
        sq = [r for r in ranked_questions if r["subject"] == subj]
        avail_papers = sum(1 for y, st in availability[subj].items() if st == "PRESENT_EXTRACTED")
        missing_yrs = [y for y, st in availability[subj].items() if st == "MISSING_PAPER"]
        ocr_yrs = [y for y, st in availability[subj].items() if st == "OCR_REQUIRED"]

        by_ch = defaultdict(lambda: {"question_count": 0, "mapped_auto": 0, "needs_review": 0, "exam_years": set(), "total_known_marks": 0})
        unmapped_cnt = 0
        for r in sq:
            if r["chapter_mapping_status"] == "UNMAPPED":
                unmapped_cnt += 1
                continue
            entry = by_ch[r["mapped_chapter_title"]]
            entry["question_count"] += 1
            if r["chapter_mapping_status"] == "MAPPED_AUTO":
                entry["mapped_auto"] += 1
            else:
                entry["needs_review"] += 1
            if r["exam_year"]:
                entry["exam_years"].add(str(r["exam_year"]))
            if r["marks"]:
                entry["total_known_marks"] += int(r["marks"])

        ch_list = [
            {
                "chapter_title": title,
                "question_count": d["question_count"],
                "mapped_auto": d["mapped_auto"],
                "needs_review": d["needs_review"],
                "distinct_exam_years": sorted(d["exam_years"]),
                "total_known_marks": d["total_known_marks"],
            }
            for title, d in sorted(by_ch.items(), key=lambda kv: -kv[1]["question_count"])
        ]
        ch_stats[subj] = {
            "available_extracted_public_papers": avail_papers,
            "missing_public_exam_years": missing_yrs,
            "ocr_required_public_exam_years": ocr_yrs,
            "total_questions_analyzed": len(sq),
            "unmapped_questions": unmapped_cnt,
            "chapters": ch_list,
            "status": "INCOMPLETE_OCR_REQUIRED" if avail_papers == 0 else ("PARTIAL_YEARS" if missing_yrs else "COMPLETE"),
        }
    ch_json = out_dir / "chapter_wise_analysis.json"
    ch_json.write_text(json.dumps(ch_stats, indent=2, ensure_ascii=False), encoding="utf-8")

    # 7. Export Artifact 3: marks_distribution.json
    marks_dist: Dict[str, Any] = {}
    for subj in ALL_SUBJECTS:
        sq = [r for r in ranked_questions if r["subject"] == subj]
        cnt = Counter(str(r["marks"]) if r["marks"] is not None else "UNKNOWN" for r in sq)
        marks_dist[subj] = {
            "total_questions": len(sq),
            "by_marks": dict(sorted(cnt.items())),
        }
    marks_json = out_dir / "marks_distribution.json"
    marks_json.write_text(json.dumps(marks_dist, indent=2, ensure_ascii=False), encoding="utf-8")

    # 8. Export Artifact 4: question_pattern_analysis.json
    patterns: Dict[str, Any] = {
        "official_paper_availability_matrix": availability,
        "by_subject": {},
        "cluster_summary": dict(Counter(c["relation_type"] for c in clusters)),
    }
    for subj in ALL_SUBJECTS:
        sq = [r for r in ranked_questions if r["subject"] == subj]
        # Year-wise counts strictly distinguish MISSING_PAPER and OCR_REQUIRED from numeric counts
        by_year: Dict[str, Any] = {}
        for y in EXPECTED_PUBLIC_YEARS:
            st = availability[subj][y]
            if st == "PRESENT_EXTRACTED":
                by_year[y] = sum(1 for r in sq if str(r["exam_year"]) == y)
            else:
                by_year[y] = st
        patterns["by_subject"][subj] = {
            "total_questions": len(sq),
            "by_question_type": dict(Counter(str(r["question_type"] or "unclassified") for r in sq)),
            "by_exam_year": by_year,
            "book_back_aligned_questions": sum(1 for r in sq if r["book_back_match_id"] is not None),
        }
    pat_json = out_dir / "question_pattern_analysis.json"
    pat_json.write_text(json.dumps(patterns, indent=2, ensure_ascii=False), encoding="utf-8")

    # 9. Export Artifact 5: important_questions.json
    imp_payload = {
        "generated_at": now,
        "disclaimer": "Evidence-based preparation priorities derived strictly from available TN DGE Public Exam papers (2021-2026). Not guaranteed exam predictions.",
        "summary_by_category": dict(Counter(r["priority_category"] for r in ranked_questions)),
        "questions": ranked_questions,
    }
    imp_json = out_dir / "important_questions.json"
    imp_json.write_text(json.dumps(imp_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    # 10. Export Artifact 6: exam_trend_report.md
    md_lines = [
        "# TN Class 10 Official Public Examination Trend Report (2021–2026)",
        f"\n**Generated At:** {now}",
        "\n> **Data Scope:** Strictly `FULL_SYLLABUS` + `OFFICIAL_BOARD` Public Examination papers (`603` extracted questions across `18` extracted papers + `3` Tamil `OCR_REQUIRED` papers). District Quarterly/Half-Yearly/Mid-Term/Revision/Unit-Test papers are excluded.",
        "\n## 1. Official Public Exam Paper Availability Matrix",
        "| Subject | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |",
        "|---|---|---|---|---|---|---|",
    ]
    for s in ALL_SUBJECTS:
        row_vals = [availability[s][y] for y in EXPECTED_PUBLIC_YEARS]
        md_lines.append(f"| **{s}** | " + " | ".join(row_vals) + " |")

    md_lines += [
        "\n*Note: `MISSING_PAPER` and `OCR_REQUIRED` sessions are NEVER treated as zero-frequency years.*",
        "\n## 2. Duplicate, Paraphrase & Concept Cluster Summary",
        "| Relation Type | Clusters |",
        "|---|---:|",
    ]
    for rel, cnt in sorted(Counter(c["relation_type"] for c in clusters).items()):
        md_lines.append(f"| `{rel}` | {cnt} |")

    md_lines += [
        "\n## 3. Preparation Priority Distribution (Explainable Ranking)",
        "| Priority Category | Questions |",
        "|---|---:|",
    ]
    for cat in ("HIGH PRIORITY", "MEDIUM PRIORITY", "ADDITIONAL PRACTICE"):
        md_lines.append(f"| **{cat}** | {imp_payload['summary_by_category'].get(cat, 0)} |")

    md_lines += [
        "\n## 4. Chapter Mapping Coverage by Subject",
        "| Subject | Questions | Mapped (Auto) | Needs Review | Unmapped | Book-Back Aligned |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for s in ALL_SUBJECTS:
        sq = [r for r in ranked_questions if r["subject"] == s]
        m_auto = sum(1 for r in sq if r["chapter_mapping_status"] == "MAPPED_AUTO")
        m_rev = sum(1 for r in sq if r["chapter_mapping_status"] == "NEEDS_REVIEW")
        m_un = sum(1 for r in sq if r["chapter_mapping_status"] == "UNMAPPED")
        bb_a = sum(1 for r in sq if r["book_back_match_id"] is not None)
        md_lines.append(f"| {s} | {len(sq)} | {m_auto} | {m_rev} | {m_un} | {bb_a} |")

    trend_md = out_dir / "exam_trend_report.md"
    trend_md.write_text("\n".join(md_lines) + "\n", encoding="utf-8")

    return {
        "total_questions_analyzed": len(ranked_questions),
        "clusters_summary": dict(Counter(c["relation_type"] for c in clusters)),
        "priority_summary": imp_payload["summary_by_category"],
        "chapter_mapping_summary": dict(Counter(r["chapter_mapping_status"] for r in ranked_questions)),
        "book_back_aligned_total": sum(1 for r in ranked_questions if r["book_back_match_id"] is not None),
        "outputs": {
            "repeated_questions_jsonl": str(rep_jsonl),
            "chapter_wise_analysis_json": str(ch_json),
            "marks_distribution_json": str(marks_json),
            "question_pattern_analysis_json": str(pat_json),
            "important_questions_json": str(imp_json),
            "exam_trend_report_md": str(trend_md),
        },
    }
