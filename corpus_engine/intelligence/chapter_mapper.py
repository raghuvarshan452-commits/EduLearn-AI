"""
Textbook-Grounded Chapter Mapper for Public Examination Questions.
Maps each question strictly within its verified (subject, medium) using:
  1. Direct book-back question match against verified book_back_questions (strongest signal).
  2. TF-IDF cosine similarity against verified textbook chapter text + chapter/topic headings.
Never invents chapter mappings: uncertain questions remain NEEDS_REVIEW or UNMAPPED.
"""
import math
from collections import Counter, defaultdict
from typing import Any, Dict, List, Optional, Tuple

from intelligence.question_normalizer import (
    extract_content_tokens,
    normalize_question,
    normalized_hash,
)
from processors.database import CorpusDatabase


def _tfidf_cosine(q_tf: Counter, ch_tfidf: Dict[str, float], idf: Dict[str, float]) -> float:
    q_vec = {t: (1.0 + math.log(c)) * idf.get(t, 0.0) for t, c in q_tf.items() if t in idf}
    if not q_vec or not ch_tfidf:
        return 0.0
    dot = sum(w * ch_tfidf.get(t, 0.0) for t, w in q_vec.items())
    if dot <= 0.0:
        return 0.0
    norm_q = math.sqrt(sum(w * w for w in q_vec.values()))
    norm_c = math.sqrt(sum(w * w for w in ch_tfidf.values()))
    return dot / (norm_q * norm_c) if (norm_q > 0 and norm_c > 0) else 0.0


def map_questions_to_chapters(
    db: CorpusDatabase,
    questions: List[Dict[str, Any]],
) -> Dict[str, Dict[str, Any]]:
    """
    Map public exam questions to verified textbook chapters.
    Returns dict keyed by question_id with mapping fields and honest UNMAPPED/NEEDS_REVIEW status.
    """
    with db.connect() as conn:
        chapters = [dict(r) for r in conn.execute("SELECT * FROM textbook_chapters ORDER BY subject, medium, chapter_number").fetchall()]
        topics = [dict(r) for r in conn.execute("SELECT chapter_id, topic_title FROM textbook_topics").fetchall()]
        bb_rows = [
            dict(r)
            for r in conn.execute(
                "SELECT question_id, subject, medium, chapter_id, chapter_title, question_text, normalized_hash "
                "FROM book_back_questions WHERE chapter_id IS NOT NULL"
            ).fetchall()
        ]

        # Build chapter corpus text from actual verified textbook pages
        topics_by_ch = defaultdict(list)
        for t in topics:
            topics_by_ch[t["chapter_id"]].append(t["topic_title"])

        ch_docs_by_subj: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
        for ch in chapters:
            pages = conn.execute(
                "SELECT cleaned_text FROM document_pages WHERE doc_id = ? AND page_number BETWEEN ? AND ?",
                (ch["doc_id"], ch["pdf_start_page"] or 1, ch["pdf_end_page"] or 1),
            ).fetchall()
            full_text = " ".join(
                [ch["chapter_title"]] * 3
                + topics_by_ch.get(ch["chapter_id"], []) * 2
                + [(p["cleaned_text"] or "") for p in pages]
            )
            toks = list(extract_content_tokens(normalize_question(full_text)))
            ch_docs_by_subj[(ch["subject"], ch["medium"])].append({
                "chapter_id": ch["chapter_id"],
                "chapter_title": ch["chapter_title"],
                "tf": Counter(toks),
            })

    # Precompute IDF & TF-IDF vectors per (subject, medium)
    idf_by_subj: Dict[Tuple[str, str], Dict[str, float]] = {}
    tfidf_by_subj: Dict[Tuple[str, str], List[Dict[str, Any]]] = {}
    for key, ch_list in ch_docs_by_subj.items():
        n_docs = len(ch_list)
        df = Counter()
        for c in ch_list:
            for t in c["tf"].keys():
                df[t] += 1
        idf = {t: math.log((n_docs + 1) / (freq + 1)) + 1.0 for t, freq in df.items()}
        idf_by_subj[key] = idf
        vecs = []
        for c in ch_list:
            vec = {t: (1.0 + math.log(cnt)) * idf[t] for t, cnt in c["tf"].items()}
            vecs.append({
                "chapter_id": c["chapter_id"],
                "chapter_title": c["chapter_title"],
                "tfidf": vec,
            })
        tfidf_by_subj[key] = vecs

    # Index book-back questions per (subject, medium)
    bb_by_subj: Dict[Tuple[str, str], List[Dict[str, Any]]] = defaultdict(list)
    for b in bb_rows:
        bn = normalize_question(b["question_text"])
        bb_by_subj[(b["subject"], b["medium"])].append({
            "question_id": b["question_id"],
            "chapter_id": b["chapter_id"],
            "chapter_title": b["chapter_title"],
            "norm_hash": normalized_hash(bn),
            "tokens": extract_content_tokens(bn),
        })

    mappings: Dict[str, Dict[str, Any]] = {}
    for q in questions:
        qid = q["question_id"]
        key = (q["subject"], q["medium"])
        norm = normalize_question(q["question_text"])
        qh = normalized_hash(norm)
        q_toks = extract_content_tokens(norm)

        # Default: UNMAPPED (never fabricated)
        result = {
            "mapped_chapter_id": None,
            "mapped_chapter_title": "UNMAPPED",
            "chapter_mapping_method": None,
            "chapter_mapping_confidence": 0.0,
            "chapter_mapping_status": "UNMAPPED",
            "book_back_match_id": None,
            "book_back_similarity": 0.0,
        }

        if key not in tfidf_by_subj or not q_toks:
            mappings[qid] = result
            continue

        # 1. Check direct Book-Back question match
        best_bb = None
        best_bb_sim = 0.0
        for b in bb_by_subj.get(key, []):
            if b["norm_hash"] == qh:
                best_bb = b
                best_bb_sim = 1.0
                break
            if b["tokens"]:
                union = len(q_toks | b["tokens"])
                sim = len(q_toks & b["tokens"]) / union if union else 0.0
                if sim > best_bb_sim:
                    best_bb_sim = sim
                    best_bb = b

        if best_bb and best_bb_sim >= 0.55:
            result["book_back_match_id"] = best_bb["question_id"]
            result["book_back_similarity"] = round(best_bb_sim, 3)
            if best_bb_sim >= 0.65:
                result.update({
                    "mapped_chapter_id": best_bb["chapter_id"],
                    "mapped_chapter_title": best_bb["chapter_title"],
                    "chapter_mapping_method": "book_back_direct_match",
                    "chapter_mapping_confidence": round(best_bb_sim, 3),
                    "chapter_mapping_status": "MAPPED_AUTO",
                })
                mappings[qid] = result
                continue

        # 2. TF-IDF cosine similarity against verified textbook chapters
        q_tf = Counter(q_toks)
        idf = idf_by_subj[key]
        scored = []
        for ch_vec in tfidf_by_subj[key]:
            sc = _tfidf_cosine(q_tf, ch_vec["tfidf"], idf)
            scored.append((sc, ch_vec))
        scored.sort(key=lambda x: -x[0])

        if scored:
            top_sc, top_ch = scored[0]
            second_sc = scored[1][0] if len(scored) > 1 else 0.0
            margin = top_sc - second_sc

            if top_sc >= 0.16 and margin >= 0.03:
                result.update({
                    "mapped_chapter_id": top_ch["chapter_id"],
                    "mapped_chapter_title": top_ch["chapter_title"],
                    "chapter_mapping_method": "textbook_tfidf_cosine",
                    "chapter_mapping_confidence": round(top_sc, 3),
                    "chapter_mapping_status": "MAPPED_AUTO",
                })
            elif top_sc >= 0.08:
                result.update({
                    "mapped_chapter_id": top_ch["chapter_id"],
                    "mapped_chapter_title": top_ch["chapter_title"],
                    "chapter_mapping_method": "textbook_tfidf_cosine_low_margin",
                    "chapter_mapping_confidence": round(top_sc, 3),
                    "chapter_mapping_status": "NEEDS_REVIEW",
                })

        mappings[qid] = result

    return mappings
