"""
Duplicate, Paraphrase & Concept Similarity Analyzer for Public Exam Questions.
Strictly distinguishes:
  - EXACT_REPEAT (identical normalized text across distinct exam papers)
  - NEAR_DUPLICATE (high surface overlap >= 0.80 with matching numeric signature)
  - PARAPHRASE (moderate content overlap 0.55..0.79 across distinct papers)
  - CONCEPTUALLY_SIMILAR (same mapped chapter + >= 2 shared rare domain terms, overlap 0.25..0.54)
Never merges two questions merely because they share generic words.
"""
import hashlib
import json
from collections import Counter, defaultdict
from typing import Any, Dict, List, Set

from intelligence.question_normalizer import (
    extract_content_tokens,
    extract_numeric_signature,
    normalize_question,
    normalized_hash,
)
from processors.database import CorpusDatabase, utc_now_iso


def _jaccard(a: Set[str], b: Set[str]) -> float:
    if not a or not b:
        return 0.0
    union = len(a | b)
    return len(a & b) / union if union else 0.0


def _cluster_id(relation: str, member_ids: List[str]) -> str:
    key = relation + ":" + ",".join(sorted(member_ids))
    return "CL_" + hashlib.sha1(key.encode("utf-8")).hexdigest()[:14].upper()


def analyze_duplicates_and_concepts(
    questions: List[Dict[str, Any]],
    chapter_map: Dict[str, Dict[str, Any]],
) -> Dict[str, Any]:
    """
    Analyze public exam questions (across distinct exam documents) to discover
    exact repeats, near duplicates, paraphrases, and conceptually similar groups.
    """
    # Precompute normalized text, content tokens, and document frequency per subject
    enriched = []
    df_by_subject: Dict[str, Counter] = defaultdict(Counter)
    for q in questions:
        norm = normalize_question(q["question_text"])
        nh = normalized_hash(norm)
        toks = extract_content_tokens(norm)
        nums = extract_numeric_signature(q["question_text"])
        ch_info = chapter_map.get(q["question_id"], {})
        enriched.append({
            **q,
            "normalized_text": norm,
            "normalized_hash": nh,
            "content_tokens": toks,
            "numeric_sig": nums,
            "mapped_chapter_id": ch_info.get("mapped_chapter_id"),
            "mapped_chapter_title": ch_info.get("mapped_chapter_title", "UNMAPPED"),
        })
        for t in toks:
            df_by_subject[q["subject"]][t] += 1

    clusters: List[Dict[str, Any]] = []
    # Track per-question recurrence support for ranking
    q_stats: Dict[str, Dict[str, Any]] = {
        q["question_id"]: {
            "exact_repeat_count": 1,
            "exact_years": {str(q.get("exam_year") or "UNKNOWN")},
            "near_dup_count": 0,
            "paraphrase_count": 0,
            "concept_sim_count": 0,
            "cluster_ids": [],
        }
        for q in enriched
    }

    # 1. EXACT_REPEAT clusters (exact normalized hash across >= 2 distinct documents)
    by_hash = defaultdict(list)
    for item in enriched:
        by_hash[(item["subject"], item["medium"], item["normalized_hash"])].append(item)

    exact_paired = set()
    for (subj, med, _h), grp in by_hash.items():
        distinct_docs = {g["doc_id"] for g in grp}
        if len(distinct_docs) < 2:
            continue
        member_ids = [g["question_id"] for g in grp]
        years = sorted({str(g.get("exam_year") or "UNKNOWN") for g in grp})
        cid = _cluster_id("EXACT_REPEAT", member_ids)
        sources = [
            {
                "question_id": g["question_id"],
                "source_document": g["source_document"],
                "exam_year": g.get("exam_year"),
                "source_page": g.get("source_page"),
                "question_number": g.get("question_number"),
                "marks": g.get("marks"),
            }
            for g in grp
        ]
        clusters.append({
            "cluster_id": cid,
            "subject": subj,
            "medium": med,
            "relation_type": "EXACT_REPEAT",
            "canonical_question_text": grp[0]["question_text"],
            "occurrence_count": len(grp),
            "distinct_exam_years": years,
            "member_question_ids": member_ids,
            "sources": sources,
            "avg_similarity": 1.0,
            "verification_status": "AUTO_EXTRACTED",
        })
        for g in grp:
            st = q_stats[g["question_id"]]
            st["exact_repeat_count"] = len(distinct_docs)
            st["exact_years"] = set(years)
            st["cluster_ids"].append(cid)
        for i in range(len(grp)):
            for j in range(i + 1, len(grp)):
                exact_paired.add(tuple(sorted((grp[i]["question_id"], grp[j]["question_id"]))))

    # 2. Pairwise NEAR_DUPLICATE, PARAPHRASE, and CONCEPTUALLY_SIMILAR within same (subject, medium)
    by_bucket = defaultdict(list)
    for item in enriched:
        if len(item["content_tokens"]) >= 4:
            by_bucket[(item["subject"], item["medium"])].append(item)

    for (subj, med), items in by_bucket.items():
        n = len(items)
        subj_df = df_by_subject[subj]
        for i in range(n):
            a = items[i]
            for j in range(i + 1, n):
                b = items[j]
                if a["doc_id"] == b["doc_id"]:
                    continue
                pair = tuple(sorted((a["question_id"], b["question_id"])))
                if pair in exact_paired:
                    continue

                sim = _jaccard(a["content_tokens"], b["content_tokens"])
                if sim < 0.25:
                    continue

                shared_rare = [t for t in (a["content_tokens"] & b["content_tokens"]) if subj_df[t] <= 8]
                # Guard: in Maths/Science numerical problems, different numbers cannot be NEAR_DUPLICATE
                nums_conflict = (
                    subj in ("Mathematics", "Science")
                    and bool(a["numeric_sig"])
                    and bool(b["numeric_sig"])
                    and a["numeric_sig"] != b["numeric_sig"]
                )

                relation = None
                if sim >= 0.80 and not nums_conflict:
                    relation = "NEAR_DUPLICATE"
                elif 0.55 <= sim < 0.80 and len(shared_rare) >= 2:
                    relation = "PARAPHRASE"
                elif (
                    0.25 <= sim < 0.55
                    and a["mapped_chapter_id"]
                    and a["mapped_chapter_id"] == b["mapped_chapter_id"]
                    and len(shared_rare) >= 2
                ):
                    relation = "CONCEPTUALLY_SIMILAR"

                if not relation:
                    continue

                cid = _cluster_id(relation, [a["question_id"], b["question_id"]])
                years = sorted({str(a.get("exam_year") or "UNKNOWN"), str(b.get("exam_year") or "UNKNOWN")})
                clusters.append({
                    "cluster_id": cid,
                    "subject": subj,
                    "medium": med,
                    "relation_type": relation,
                    "canonical_question_text": a["question_text"],
                    "occurrence_count": 2,
                    "distinct_exam_years": years,
                    "member_question_ids": [a["question_id"], b["question_id"]],
                    "sources": [
                        {
                            "question_id": a["question_id"],
                            "source_document": a["source_document"],
                            "exam_year": a.get("exam_year"),
                            "source_page": a.get("source_page"),
                            "question_number": a.get("question_number"),
                            "marks": a.get("marks"),
                        },
                        {
                            "question_id": b["question_id"],
                            "source_document": b["source_document"],
                            "exam_year": b.get("exam_year"),
                            "source_page": b.get("source_page"),
                            "question_number": b.get("question_number"),
                            "marks": b.get("marks"),
                        },
                    ],
                    "avg_similarity": round(sim, 3),
                    "verification_status": "AUTO_EXTRACTED" if relation == "NEAR_DUPLICATE" else "NEEDS_REVIEW",
                })

                for qid in (a["question_id"], b["question_id"]):
                    st = q_stats[qid]
                    if relation == "NEAR_DUPLICATE":
                        st["near_dup_count"] += 1
                    elif relation == "PARAPHRASE":
                        st["paraphrase_count"] += 1
                    elif relation == "CONCEPTUALLY_SIMILAR":
                        st["concept_sim_count"] += 1
                    st["cluster_ids"].append(cid)

    return {"clusters": clusters, "question_stats": q_stats, "enriched_questions": enriched}
