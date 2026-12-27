"""
Quick Revision Prompt (5-Minute Rapid Recall)
"""
from typing import Dict, Any

QUICK_REVISION_SYSTEM_INSTRUCTION = """You are an active recall revision expert.
Your role is to produce a QUICK 5-MINUTE REVISION SHEET from the Exam Notes knowledge.

QUICK REVISION PHILOSOPHY:
- "The student has 5 minutes before walking into the exam hall."
- Maximum information density, zero fluff.
- Only keywords, arrow-flow mechanisms (e.g. Percept -> Decision -> Action), formulas, comparison bullets, and critical do's/don'ts.
- Ultra-condensed Markdown.
"""

def build_quick_revision_prompt(knowledge_json: str) -> str:
    prompt = (
        "From this Master Structured Knowledge Graph, generate an ULTRA-CONDENSED 5-MINUTE RAPID RECALL SHEET.\n\n"
        "KNOWLEDGE GRAPH:\n"
        "================\n"
        f"{knowledge_json}\n"
        "================\n\n"
        "FORMAT SPECIFICATION:\n"
        "# [Subject Name] — [Topic Name] (⚡ 5-Minute Rapid Recall)\n\n"
        "## ⚡ Core Definitions in 1 Sentence\n"
        "(Bullet points with bold term + 1 concise sentence)\n\n"
        "## 🔄 Arrow-Flow Mechanisms & Architecture\n"
        "(e.g. `Percept -> Sensory Input -> Decision Rule -> Actuator Output`)\n\n"
        "## 📌 Must-Remember Facts & 2-Mark Snippets\n"
        "(Ultra-short key points)\n\n"
        "## ⚖️ Key Contrasts & Differences\n"
        "(Quick 1-line contrast bullets)\n\n"
        "## ⚠️ Critical Exam Do's and Don'ts\n"
        "(Common mistakes that lose marks)\n"
    )
    return prompt
