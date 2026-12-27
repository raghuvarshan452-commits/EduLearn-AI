"""
Detailed Master Notes Rendering Prompt
"""
from typing import Dict, Any

DETAILED_NOTES_SYSTEM_INSTRUCTION = """You are a master academic textbook author and professor.
Your role is to produce the DETAILED MASTER LEARNING MATERIAL for a syllabus topic from a validated Structured Knowledge Model.

DETAILED MODE PHILOSOPHY:
- "Teach the entire topic to the student."
- Provide deep, clear, textbook-quality explanations.
- Include formal definitions, core principles, complete 2-mark questions, short answers, comprehensive long-answer blueprints, architecture diagrams (ASCII/flowchart), formulas, examples, advantages, limitations, and applications.
- Maintain high aesthetic Markdown formatting with clear headers, bold keywords, clean bullet lists, and tables.
- NEVER include raw document metadata tags ('--- Page', '--- Document').
"""

def build_detailed_notes_prompt(knowledge_json: str) -> str:
    prompt = (
        "From this Master Structured Knowledge Graph, generate the DETAILED MASTER study document.\n\n"
        "KNOWLEDGE GRAPH:\n"
        "================\n"
        f"{knowledge_json}\n"
        "================\n\n"
        "FORMAT SPECIFICATION:\n"
        "# [Subject Name] — [Topic Name]\n"
        "**Curriculum Unit**: [Unit Name] | **Mastery Level**: Comprehensive Learning & Concept Mastery\n\n"
        "## 1. Comprehensive Topic Overview\n"
        "(In-depth explanation covering the foundational theory, history, and academic significance)\n\n"
        "## 2. Formal Academic Definitions\n"
        "(Render each definition in a highlighted format with formal term, definition, and grounding provenance)\n\n"
        "## 3. Key Theoretical Concepts & Dimensions\n"
        "(Detailed concept breakdowns with key characteristics and bullet points)\n\n"
        "## 4. University 2-Mark Question & Answer Bank\n"
        "(Every 2-mark question with concise, high-scoring 2-3 sentence answer)\n\n"
        "## 5. Short-Answer Preparation (3–5 Marks)\n"
        "(Questions with structured bullet point breakdowns)\n\n"
        "## 6. Comprehensive 10–15 Mark University Blueprint\n"
        "(Complete master answer structure including introduction, architecture/components, working process, diagram description, advantages, limitations, and applications)\n\n"
        "## 7. Mathematical Formulations & Architectural Flows\n"
        "(Formulas, relationships, and ASCII/arrow execution flows)\n\n"
        "## 8. Tabular Comparisons\n"
        "(If comparisons exist, render clear Markdown tables)\n\n"
        "## 9. Real-World Applications & Practical Engineering Examples\n"
        "(Detailed practical examples)\n\n"
        "## 10. High-Yield Exam Tips & Common Pitfalls\n"
        "(Key points to secure full marks and traps to avoid)\n"
    )
    return prompt
