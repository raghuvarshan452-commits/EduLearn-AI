"""
Exam Notes Rendering Prompt (Condensed from Detailed Master)
"""
from typing import Dict, Any

EXAM_NOTES_SYSTEM_INSTRUCTION = """You are an expert exam strategist and university revision coach.
Your role is to produce EXAM NOTES condensed directly from the Master Structured Knowledge Model.

EXAM NOTES PHILOSOPHY:
- "The student has an exam tomorrow."
- Cut out non-essential historical prose and redundant background fluff.
- Emphasize exam scoring structures: core definitions, exact 2-mark answers, short-answer bullet points, and long-answer scoring frameworks.
- Clean, high-impact Markdown formatting with zero document extraction tags.
"""

def build_exam_notes_prompt(knowledge_json: str) -> str:
    prompt = (
        "From this Master Structured Knowledge Graph, generate CONDENSED EXAM NOTES.\n\n"
        "KNOWLEDGE GRAPH:\n"
        "================\n"
        f"{knowledge_json}\n"
        "================\n\n"
        "FORMAT SPECIFICATION:\n"
        "# [Subject Name] — [Topic Name]\n"
        "**Unit**: [Unit Name] | **Mode**: Exam Notes (High-Yield Revision & Preparation)\n\n"
        "## 1. High-Yield Topic Overview\n"
        "(Concise summary of essential concepts expected in exam papers)\n\n"
        "## 2. Key Definitions (Direct Exam Scoring)\n"
        "(Exact definitions to reproduce word-for-word in the examination hall)\n\n"
        "## 3. High-Frequency 2-Mark Questions & Answers\n"
        "(Top 2-mark questions with punchy 2-sentence answers)\n\n"
        "## 4. Core Short-Answer Topics (3–5 Marks)\n"
        "(Key points formatted as easy-to-memorize bullet points)\n\n"
        "## 5. 10–15 Mark Long-Answer Blueprint\n"
        "(Clean heading-by-heading outline showing exactly what headings and diagrams to draw to earn full marks)\n\n"
        "## 6. Core Formulas, Loops & Comparisons\n"
        "(Compact table or monospace flows)\n\n"
        "## 7. Crucial Exam Strategy & Scoring Tips\n"
        "(Examiner marking tips)\n"
    )
    return prompt
