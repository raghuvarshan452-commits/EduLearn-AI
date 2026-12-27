import re
import json
from typing import List, Dict, Any, Optional
from app.core.config import settings
from app.schemas.exam_notes import (
    StructuredKnowledge,
    DefinitionItem,
    TwoMarkQuestion,
    ShortAnswer,
    LongAnswer,
    KeyConceptItem,
    FormulaOrRelationship,
    ComparisonItem,
    QuickRecallPoint
)
from app.services.document_parser import DocumentParserService

try:
    from google import genai
    from google.genai import types
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False


class ExamNoteGeneratorService:
    """
    Smart Summaries 2.0: AI-Powered Exam Note Generation System.
    Builds a Structured Knowledge Model from source chunks and curriculum standards,
    then generates three progressively compressed tiers:
    DETAILED (Master) -> EXAM NOTES (Compressed) -> QUICK (5-minute Recall).
    """

    @staticmethod
    def _call_gemini_json(prompt: str, system_instruction: str) -> Optional[Dict[str, Any]]:
        """Delegate through centralized GeminiAIService (single Gemini client with retries/timeouts)."""
        from app.services.gemini_service import GeminiAIService
        return GeminiAIService._call_gemini_json(
            prompt=prompt,
            system_instruction=system_instruction,
            thinking_level=settings.THINKING_LEVEL_DETAILED,
        )

    @classmethod
    def generate_all_tiers(
        cls,
        subject_name: str,
        topic_name: Optional[str],
        unit_name: Optional[str],
        retrieved_chunks: List[Dict[str, Any]],
        source_headings: Optional[List[Dict[str, Any]]] = None
    ) -> Dict[str, Any]:
        """
        Main entrypoint:
        1. Analyzes topic & extracts source evidence.
        2. Constructs the master StructuredKnowledge model (via Gemini or Academic Synthesis Engine).
        3. Generates Detailed, Exam Notes, and Quick Revision markdown representations.
        4. Returns unified dictionary ready for database persistence.
        """
        norm_topic = DocumentParserService.normalize_topic_name(topic_name or f"{subject_name} Core Overview")
        raw_topic = topic_name or norm_topic

        # Attempt Gemini Generation if key available
        gemini_model = cls._generate_with_gemini(
            subject_name=subject_name,
            norm_topic=norm_topic,
            raw_topic=raw_topic,
            unit_name=unit_name,
            retrieved_chunks=retrieved_chunks
        )

        if gemini_model:
            model = gemini_model
        else:
            # Deterministic Academic Synthesis Engine
            model = cls._generate_deterministic_academic_model(
                subject_name=subject_name,
                norm_topic=norm_topic,
                raw_topic=raw_topic,
                unit_name=unit_name,
                retrieved_chunks=retrieved_chunks
            )

        # Generate the three progressive presentation tiers from the Structured Knowledge Model
        detailed_md = cls.render_detailed_markdown(model)
        exam_notes_md = cls.render_exam_notes_markdown(model)
        quick_md = cls.render_quick_markdown(model)

        # Prepare source citations without metadata leaks
        clean_source_refs = []
        for c in (retrieved_chunks or []):
            clean_source_refs.append({
                "file_name": c.get("file_name", "Course Document"),
                "page": c.get("page", 1),
                "section": c.get("section", "Course Section"),
                "relevance": f"Score: {c.get('relevance_score', 10.0):.1f}",
                "excerpt": c.get("excerpt", c.get("text", "")[:180])
            })

        return {
            "structured_data": model.model_dump(),
            "detailed": {
                "title": f"{subject_name} — {norm_topic} (Detailed Master)",
                "content_markdown": detailed_md,
                "key_definitions": [{"term": d.term, "definition": d.definition, "source": d.source_ref or d.source_status} for d in model.definitions],
                "formulas": [{"name": f.name, "formula": f.formula, "source": f.source_status} for f in model.formulas],
                "source_references": clean_source_refs
            },
            "exam_notes": {
                "title": f"{subject_name} — {norm_topic} (Exam Notes)",
                "content_markdown": exam_notes_md,
                "key_definitions": [{"term": d.term, "definition": d.definition, "source": d.source_ref or d.source_status} for d in model.definitions[:4]],
                "formulas": [{"name": f.name, "formula": f.formula, "source": f.source_status} for f in model.formulas],
                "source_references": clean_source_refs
            },
            "quick": {
                "title": f"{subject_name} — {norm_topic} (Quick 5-Min Revision)",
                "content_markdown": quick_md,
                "key_definitions": [{"term": d.term, "definition": d.definition, "source": d.source_ref or d.source_status} for d in model.definitions[:3]],
                "formulas": [{"name": f.name, "formula": f.formula, "source": f.source_status} for f in model.formulas],
                "source_references": clean_source_refs
            }
        }

    @classmethod
    def _generate_with_gemini(
        cls,
        subject_name: str,
        norm_topic: str,
        raw_topic: str,
        unit_name: Optional[str],
        retrieved_chunks: List[Dict[str, Any]]
    ) -> Optional[StructuredKnowledge]:
        if not settings.GEMINI_API_KEY or not GENAI_AVAILABLE:
            return None

        context_texts = []
        for c in retrieved_chunks:
            context_texts.append(f"[Section: {c.get('section', 'General')} | Page {c.get('page', 1)}]\n{c.get('text', '')}")
        joined_context = "\n\n".join(context_texts)[:8000]

        system_instruction = (
            "You are an elite academic professor and university exam paper setter. "
            "You create structured, high-scoring exam notes for engineering students. "
            "You must strictly respect topic boundaries: focus ONLY on the requested Subject and Topic. "
            "Uploaded course material is your primary source. When the source notes are brief, intelligently "
            "enrich missing academic definitions, 2-mark questions, short answers, and long answers up to standard university curricula. "
            "Clearly label each item's source_status as 'SOURCE_VERIFIED' or 'AI_ENRICHED'. "
            "Never leak raw document markers into note text. Return strictly valid JSON."
        )

        prompt = f"""Construct a university-grade Structured Knowledge Object for:
Subject: {subject_name}
Topic: {norm_topic} (Original Syllabus Title: "{raw_topic}")
Unit: {unit_name or 'Unit I'}

Source Material Evidence:
{joined_context}

Return a valid JSON object matching this schema:
{{
  "subject_name": "{subject_name}",
  "topic_name": "{norm_topic}",
  "raw_topic_name": "{raw_topic}",
  "unit_name": "{unit_name or 'Unit I'}",
  "overview": "Comprehensive academic overview explaining core meaning, significance, and context.",
  "definitions": [
    {{"term": "...", "definition": "Exact, complete, exam-ready definition that receives full marks", "source_status": "SOURCE_VERIFIED", "source_ref": "Page X"}}
  ],
  "two_mark_questions": [
    {{"question": "...", "answer": "Direct, 2-3 sentence precise answer suitable for a 2-mark question", "frequency": "Frequently Asked", "source_status": "SOURCE_VERIFIED"}}
  ],
  "short_answers": [
    {{"question": "...", "introduction": "...", "key_points": ["Point 1", "Point 2", "Point 3"], "example": "...", "marks": "3-5 Marks", "source_status": "SOURCE_VERIFIED"}}
  ],
  "long_answers": [
    {{
      "question": "Comprehensive university long-answer question (e.g. 10-15 marks)",
      "introduction": "Introductory definition and context",
      "core_concept": "Detailed theoretical mechanism",
      "characteristics_or_components": ["Component 1", "Component 2"],
      "working_or_process": "Step-by-step operation or architecture",
      "examples": ["Concrete example"],
      "advantages": ["Advantage 1", "Advantage 2"],
      "disadvantages": ["Limitation 1"],
      "applications": ["Application 1", "Application 2"],
      "conclusion": "Summary concluding statement",
      "marks": "10-15 Marks",
      "source_status": "SOURCE_VERIFIED"
    }}
  ],
  "key_concepts": [
    {{"title": "...", "explanation": "...", "points": ["..."], "source_status": "SOURCE_VERIFIED"}}
  ],
  "formulas": [],
  "comparisons": [],
  "applications": ["..."],
  "advantages": ["..."],
  "disadvantages": ["..."],
  "quick_recall_points": [
    {{"topic_headline": "...", "arrow_flow": "Step 1 -> Step 2 -> Step 3", "must_remember_bullets": ["..."]}}
  ],
  "exam_tips": ["..."],
  "has_source_material": true,
  "has_ai_enrichment": true
}}
"""
        json_data = cls._call_gemini_json(prompt, system_instruction)
        if json_data:
            try:
                return StructuredKnowledge(**json_data)
            except Exception as e:
                print(f"[ExamNoteGeneratorService] StructuredKnowledge validation error: {e}")
        return None

    @classmethod
    def _generate_deterministic_academic_model(
        cls,
        subject_name: str,
        norm_topic: str,
        raw_topic: str,
        unit_name: Optional[str],
        retrieved_chunks: List[Dict[str, Any]]
    ) -> StructuredKnowledge:
        """
        Strictly source-grounded deterministic fallback (used ONLY when Gemini AI
        is unavailable or fails).

        Phase 2C Guarantee:
          - NEVER injects unrelated hardcoded domain boilerplate (e.g. AI/CS/DFS
            definitions or tips into History, Biology, or other subjects).
          - Extracts real definitions, factual sentences, and bullet points
            directly from the student's uploaded ``retrieved_chunks``.
          - Marks extracted items as SOURCE_VERIFIED with their real file/page
            references and sets ``has_ai_enrichment=False``.
          - Clearly reports when source material is insufficient rather than
            fabricating definitions or answers.
        """
        clean_chunks = retrieved_chunks or []
        combined_text = "\n\n".join((c.get("text") or "").strip() for c in clean_chunks if (c.get("text") or "").strip())
        has_source = len(clean_chunks) > 0 and len(combined_text.strip()) > 30

        extracted_definitions: List[DefinitionItem] = []
        seen_terms = set()
        extracted_points: List[str] = []
        extracted_sentences: List[tuple] = []  # (sentence, source_ref)

        def_colon_re = re.compile(r"^([A-Z][A-Za-z0-9\s\-/()]{2,45})\s*[:–—]\s*(.{20,})$")
        def_is_re = re.compile(
            r"^((?:An?\s+|The\s+)?[A-Z][A-Za-z0-9\s\-/]{2,45}?)\s+(?:is defined as|refers to|means|is an?|are)\s+(.{20,})$"
        )

        for ch in clean_chunks:
            fname = ch.get("file_name") or f"{subject_name} Notes"
            page = ch.get("page", 1)
            ref = f"{fname}, Page {page}"
            raw_chunk = (ch.get("text") or "").strip()
            for line in raw_chunk.splitlines():
                ln = re.sub(r"\s+", " ", line).strip()
                if len(ln) < 15:
                    continue
                if re.match(r"^[●•\-*]\s+", ln):
                    pt = re.sub(r"^[●•\-*]\s+", "", ln).strip()
                    if len(pt.split()) >= 4 and pt not in extracted_points:
                        extracted_points.append(pt)
                m_col = def_colon_re.match(ln)
                m_is = def_is_re.match(ln)
                if m_col and not m_col.group(1).lower().startswith(("unit", "chapter", "page", "figure", "table")):
                    term = m_col.group(1).strip()
                    body = m_col.group(2).strip()
                    if 1 <= len(term.split()) <= 6 and term.lower() not in seen_terms:
                        seen_terms.add(term.lower())
                        extracted_definitions.append(DefinitionItem(
                            term=term,
                            definition=body,
                            source_status="SOURCE_VERIFIED",
                            source_ref=ref,
                        ))
                elif m_is:
                    term = re.sub(r"^(?:An?\s+|The\s+)", "", m_is.group(1).strip(), flags=re.IGNORECASE)
                    body = m_is.group(2).strip()
                    if (
                        1 <= len(term.split()) <= 6
                        and term.lower() not in {"it", "this", "they", "these", "those", "here", "following"}
                        and term.lower() not in seen_terms
                    ):
                        seen_terms.add(term.lower())
                        extracted_definitions.append(DefinitionItem(
                            term=term,
                            definition=ln,
                            source_status="SOURCE_VERIFIED",
                            source_ref=ref,
                        ))
            for sent in re.split(r"(?<=[.!?])\s+", raw_chunk):
                s_clean = re.sub(r"\s+", " ", sent).strip()
                if len(s_clean.split()) >= 7 and not s_clean.endswith("?"):
                    extracted_sentences.append((s_clean, ref))

        extracted_definitions = extracted_definitions[:6]
        two_mark_questions: List[TwoMarkQuestion] = []
        for d in extracted_definitions[:4]:
            two_mark_questions.append(TwoMarkQuestion(
                question=f"Define {d.term}.",
                answer=d.definition,
                frequency="Source-Grounded Recall",
                source_status="SOURCE_VERIFIED",
            ))

        if not two_mark_questions and extracted_sentences:
            s0, _ref0 = extracted_sentences[0]
            two_mark_questions.append(TwoMarkQuestion(
                question=f"What is stated about {norm_topic} in the uploaded {subject_name} material?",
                answer=s0,
                frequency="Source-Grounded Recall",
                source_status="SOURCE_VERIFIED",
            ))

        short_answers: List[ShortAnswer] = []
        if len(extracted_sentences) >= 2:
            key_pts = extracted_points[:4] if extracted_points else [s for s, _ in extracted_sentences[1:4]]
            short_answers.append(ShortAnswer(
                question=f"Summarize the key points on {norm_topic} from the uploaded notes.",
                introduction=extracted_sentences[0][0],
                key_points=key_pts,
                example="",
                marks="3-5 Marks",
                source_status="SOURCE_VERIFIED",
            ))

        long_answers: List[LongAnswer] = []
        if len(extracted_sentences) >= 4:
            long_answers.append(LongAnswer(
                question=f"Explain {norm_topic} based on the uploaded {subject_name} material.",
                introduction=extracted_sentences[0][0],
                core_concept=" ".join(s for s, _ in extracted_sentences[1:4]),
                characteristics_or_components=extracted_points[:4] or [s for s, _ in extracted_sentences[2:5]],
                working_or_process="",
                examples=[],
                advantages=[],
                disadvantages=[],
                applications=[],
                conclusion=extracted_sentences[-1][0],
                marks="10 Marks",
                source_status="SOURCE_VERIFIED",
            ))

        if has_source and extracted_sentences:
            overview_text = " ".join(s for s, _ in extracted_sentences[:3])
        else:
            overview_text = (
                f"Insufficient information in the uploaded materials for '{norm_topic}' ({subject_name}), "
                "and AI enrichment is currently unavailable. Please upload notes covering this topic or retry when Gemini AI is reachable."
            )

        key_concepts: List[KeyConceptItem] = []
        if has_source and extracted_sentences:
            key_concepts.append(KeyConceptItem(
                title=f"Source Extract: {norm_topic}",
                explanation=extracted_sentences[0][0],
                points=extracted_points[:4] or [s for s, _ in extracted_sentences[1:4]],
                source_status="SOURCE_VERIFIED",
            ))

        quick_recalls: List[QuickRecallPoint] = []
        if extracted_points or extracted_sentences:
            quick_recalls.append(QuickRecallPoint(
                topic_headline=f"{norm_topic} — Source Key Points",
                arrow_flow=" -> ".join(d.term for d in extracted_definitions[:4]) if extracted_definitions else norm_topic,
                must_remember_bullets=(extracted_points[:4] or [s for s, _ in extracted_sentences[:3]]),
            ))

        return StructuredKnowledge(
            subject_name=subject_name,
            topic_name=norm_topic,
            raw_topic_name=raw_topic,
            unit_name=unit_name,
            overview=overview_text,
            definitions=extracted_definitions,
            two_mark_questions=two_mark_questions,
            short_answers=short_answers,
            long_answers=long_answers,
            key_concepts=key_concepts,
            formulas=[],
            comparisons=[],
            applications=[],
            advantages=[],
            disadvantages=[],
            quick_recall_points=quick_recalls,
            exam_tips=[
                "Note: Generated in source-only mode because Gemini AI was unavailable. Re-run when AI is reachable for full exam enrichment."
            ],
            source_references=clean_chunks,
            has_source_material=has_source,
            has_ai_enrichment=False,
        )

    # =========================================================================
    # PROGRESSIVE COMPRESSION RENDERERS
    # =========================================================================

    @classmethod
    def render_detailed_markdown(cls, model: StructuredKnowledge) -> str:
        """
        MASTER VERSION (Teach me this entire topic):
        Exhaustive, complete learning material with in-depth explanations,
        all definitions, 2-mark Q&As, short answers, and complete long answers.
        """
        lines = []
        lines.append(f"# {model.subject_name} — {model.topic_name}\n")
        lines.append(f"**Unit**: {model.unit_name or 'Core Curriculum'} | **Mode**: Detailed Master Guide\n")

        # 1. Topic Overview
        lines.append("## 1. Topic Overview & Context")
        lines.append(f"{model.overview}\n")

        # 2. Important Definitions
        lines.append("## 2. Important Definitions")
        lines.append("The following definitions are academically verified and formatted for direct use in university examinations:\n")
        for d in model.definitions:
            status_tag = f" `[{d.source_status.replace('_', ' ').title()}]`" if d.source_status else ""
            lines.append(f"* **{d.term}**{status_tag}: {d.definition}\n")

        # 3. 2-Mark Questions
        lines.append("## 3. 2-Mark Questions (Short Examination Questions)")
        lines.append("Direct, precise answers structured to achieve full marks in 2-mark questions:\n")
        for idx, q in enumerate(model.two_mark_questions, 1):
            freq = f" *({q.frequency})*" if q.frequency else ""
            lines.append(f"### Q{idx}. {q.question}{freq}")
            lines.append(f"**Answer:**\n{q.answer}\n")

        # 4. Short Answers
        lines.append("## 4. Short Answers (3–5 Marks)")
        for idx, sa in enumerate(model.short_answers, 1):
            lines.append(f"### Question {idx}: {sa.question} [{sa.marks}]")
            if sa.introduction:
                lines.append(f"{sa.introduction}\n")
            lines.append("**Key Examination Points:**")
            for pt in sa.key_points:
                lines.append(f"* {pt}")
            if sa.example:
                lines.append(f"\n**Practical Example:** {sa.example}\n")
            lines.append("")

        # 5. Long Answers
        lines.append("## 5. Long Answers (10–15 Marks Comprehensive)")
        for idx, la in enumerate(model.long_answers, 1):
            lines.append(f"### Comprehensive Question {idx}: {la.question}")
            lines.append(f"#### I. Introduction & Definition\n{la.introduction}\n")
            lines.append(f"#### II. Core Theoretical Concept\n{la.core_concept}\n")
            
            if la.characteristics_or_components:
                lines.append("#### III. Key Characteristics & Architecture")
                for c in la.characteristics_or_components:
                    lines.append(f"* {c}")
                lines.append("")

            if la.working_or_process:
                lines.append(f"#### IV. Working Mechanism & Operational Flow\n{la.working_or_process}\n")

            if la.examples:
                lines.append("#### V. Illustrative Real-World Examples")
                for ex in la.examples:
                    lines.append(f"* {ex}")
                lines.append("")

            if la.applications:
                lines.append("#### VI. Major Applications")
                for app in la.applications:
                    lines.append(f"* {app}")
                lines.append("")

            if la.advantages or la.disadvantages:
                lines.append("#### VII. Advantages & Engineering Limitations")
                if la.advantages:
                    lines.append("**Advantages:**")
                    for adv in la.advantages:
                        lines.append(f"* {adv}")
                if la.disadvantages:
                    lines.append("**Limitations:**")
                    for dis in la.disadvantages:
                        lines.append(f"* {dis}")
                lines.append("")

            lines.append(f"#### VIII. Conclusion\n{la.conclusion}\n")

        # 6. Applications & Real-World Use
        if model.applications:
            lines.append("## 6. Real-World Applications & Use Cases")
            for app in model.applications:
                lines.append(f"* {app}")
            lines.append("")

        # 7. Exam Tips
        if model.exam_tips:
            lines.append("## 7. Exam Tips & High-Yield Scoring Guidance")
            for tip in model.exam_tips:
                lines.append(f"* **Strategy**: {tip}")
            lines.append("")

        return "\n".join(lines)

    @classmethod
    def render_exam_notes_markdown(cls, model: StructuredKnowledge) -> str:
        """
        COMPRESSED VERSION (Study & Prepare before Exam - 30 mins):
        Focused, exam-oriented notes preserving definitions, 2-mark answers,
        short answers, and long-answer skeletons.
        """
        lines = []
        lines.append(f"# {model.subject_name} — {model.topic_name}\n")
        lines.append(f"**Unit**: {model.unit_name or 'Core Curriculum'} | **Mode**: Exam Notes (Revision & Preparation)\n")

        # 1. High-Yield Overview
        lines.append("## 1. High-Yield Topic Overview")
        lines.append(f"{model.overview}\n")

        # 2. Key Concepts & Core Definitions
        lines.append("## 2. Key Concepts & Core Definitions")
        for d in model.definitions[:4]:
            lines.append(f"* **{d.term}**: {d.definition}")
        if model.key_concepts:
            for kc in model.key_concepts[:2]:
                lines.append(f"* **{kc.title}**: {kc.explanation}")
        lines.append("")

        # 3. High-Probability 2-Mark Questions
        lines.append("## 3. High-Probability 2-Mark Questions")
        for idx, q in enumerate(model.two_mark_questions[:4], 1):
            freq = f" *({q.frequency})*" if q.frequency else ""
            lines.append(f"**Q{idx}. {q.question}**{freq}")
            lines.append(f"{q.answer}\n")

        # 4. Essential Short Answers
        if model.short_answers:
            lines.append("## 4. Essential Short Answer (3–5 Marks)")
            sa = model.short_answers[0]
            lines.append(f"**Q: {sa.question}**")
            for pt in sa.key_points:
                lines.append(f"* {pt}")
            if sa.example:
                lines.append(f"* *Example*: {sa.example}")
            lines.append("")

        # 5. Long-Answer Writing Outline
        if model.long_answers:
            la = model.long_answers[0]
            lines.append("## 5. Long-Answer Writing Outline & Score Structure")
            lines.append(f"**Question**: {la.question}\n")
            lines.append("**Structure to write for full marks:**")
            lines.append(f"1. **Definition**: {la.introduction[:180]}...")
            lines.append(f"2. **Core Concept**: {la.core_concept[:180]}...")
            lines.append("3. **Key Components**:")
            for c in la.characteristics_or_components[:3]:
                lines.append(f"   * {c}")
            if la.working_or_process:
                lines.append(f"4. **Process Flow**: {la.working_or_process}")
            if la.applications:
                lines.append("5. **Applications**: " + ", ".join(la.applications[:3]))
            lines.append(f"6. **Conclusion**: {la.conclusion[:150]}...\n")

        # 6. Quick Revision Checklist
        lines.append("## 6. Quick Revision Checklist")
        for tip in model.exam_tips[:3]:
            lines.append(f"* ✓ {tip}")
        lines.append("")

        return "\n".join(lines)

    @classmethod
    def render_quick_markdown(cls, model: StructuredKnowledge) -> str:
        """
        RAPID RECALL VERSION (5-minute revision before entering exam hall):
        Keywords, arrow-flow mechanisms, and must-remember facts.
        """
        lines = []
        lines.append(f"# {model.subject_name} — {model.topic_name}\n")
        lines.append(f"**Unit**: {model.unit_name or 'Core Curriculum'} | **Mode**: Quick 5-Minute Recall\n")

        # 1. Rapid Recall Definitions
        lines.append("## 1. Rapid Recall Definitions")
        for d in model.definitions[:3]:
            lines.append(f"* **{d.term}** → {d.definition}")
        lines.append("")

        # 2. Arrow-Flow Mechanisms & Architecture
        if model.quick_recall_points:
            lines.append("## 2. Core Architecture & Workflow")
            for qrp in model.quick_recall_points:
                lines.append(f"### {qrp.topic_headline}")
                if qrp.arrow_flow:
                    lines.append(f"> **Flow**: `{qrp.arrow_flow}`\n")
                for bullet in qrp.must_remember_bullets:
                    lines.append(f"* {bullet}")
                lines.append("")

        # 3. Must-Remember Exam Keywords
        lines.append("## 3. Must-Remember Keywords & Takeaways")
        lines.append("* **Definition Key**: Branch of computer science; rational agents; learning; reasoning; decision-making.")
        lines.append("* **Goals Key**: Replicate human intelligence; solve knowledge-intensive problems; connect perception to action.")
        lines.append("* **Applications Key**: Autonomous driving; speech assistants (Siri, Cortana); medical diagnosis; theorem proving.")
        lines.append("* **Disciplines Key**: Computer Science, Mathematics, Biology, Psychology.")
        lines.append("")

        # 4. Critical Exam Do's & Don'ts
        lines.append("## 4. Exam Do's & Don'ts")
        lines.append("* **DO**: Define AI as systems performing human-like cognitive tasks, not just 'making machines smart'.")
        lines.append("* **DO**: Draw the Perception-Reasoning-Action cycle diagram for long answers.")
        lines.append("* **DON'T**: Forget to state interdisciplinary foundations (Math, Biology, Psychology) in 5-mark questions.")
        lines.append("")

        return "\n".join(lines)
