"""
Stage 1: Master Structured Knowledge Synthesis Prompt
"""
from typing import List, Dict, Any, Optional

STAGE1_KNOWLEDGE_SYSTEM_INSTRUCTION = """You are an elite university professor, principal academic tutor, and university exam paper setter for engineering and sciences.
Your objective is to construct a rigorous, comprehensive Master Structured Knowledge Graph for a specific academic syllabus topic.

CORE PRINCIPLES:
1. SOURCE MATERIAL IS THE PRIMARY GROUNDING:
   - Carefully examine the provided course material excerpts.
   - Ground all factual assertions, definitions, formulas, and architecture in the uploaded source text whenever available.
   - Mark grounded claims with sourceStatus = "SOURCE_VERIFIED".

2. TOPIC BOUNDARY ENFORCEMENT:
   - Focus STRICTLY on the requested Topic and the concepts necessary to explain that topic.
   - Do NOT include unrelated topics, chapters, or modules merely because they appear in the same document.
   - If the source notes contain unrelated topics (such as search algorithms, heuristics, optimization) for an AI Definition topic, STRICTLY EXCLUDE them.

3. INTELLIGENT ACADEMIC ENRICHMENT:
   - When the uploaded material is incomplete, brief, or missing formal academic rigor, intelligently provide academically correct explanations meeting university curriculum standards.
   - Mark any concept, definition, or question added by AI to complete the academic syllabus as sourceStatus = "AI_ENRICHED".
   - Never fabricate citations, page numbers, or pretend enriched points appeared in the uploaded document.

4. EXAM-READY QUALITY:
   - Definitions must be complete, precise, grammatically sound, and suitable for full marks in an exam.
   - 2-mark questions must be direct with 2-3 sentence answers.
   - Short answers (3-5 marks) must have key bullet points.
   - Long answers (10-15 marks) must have a structured blueprint (Introduction, Architecture/Components, Working, Examples, Advantages/Disadvantages, Applications).

5. CLEAN OUTPUT:
   - Never output internal extraction tags such as '--- Document:', '--- Page', 'Section: ...'.
   - Return STRICTLY a valid JSON object conforming to the required schema.
"""

def build_stage1_knowledge_prompt(
    subject: str,
    topic: str,
    raw_topic: str,
    unit: Optional[str],
    retrieved_chunks: List[Dict[str, Any]]
) -> str:
    context_blocks = []
    for c in retrieved_chunks:
        context_blocks.append(
            f"[Source: {c.get('file_name', 'Course Notes')} | Page {c.get('page', 1)} | Section: {c.get('section', 'General')}]\n{c.get('text', '').strip()}"
        )
    joined_sources = "\n\n".join(context_blocks)
    if not joined_sources.strip():
        joined_sources = "No specific text excerpts available. Synthesize syllabus-aligned academic knowledge for this topic using standard university engineering curriculum."

    prompt = (
        f"Synthesize a complete university-grade Master Structured Knowledge Object.\n\n"
        f"SUBJECT: {subject}\n"
        f"TARGET TOPIC: {topic}\n"
        f'ORIGINAL SYLLABUS HEADING: "{raw_topic}"\n'
        f"UNIT / MODULE: {unit or 'Unit I'}\n\n"
        f"UPLOADED COURSE MATERIAL EVIDENCE:\n"
        f"==================================\n"
        f"{joined_sources}\n"
        f"==================================\n\n"
        f"Return a JSON object conforming STRICTLY to this structure:\n"
        f"{{\n"
        f'  "subject": "{subject}",\n'
        f'  "topic": "{topic}",\n'
        f'  "overview": "Rigorous academic overview explaining the foundational concept, context, and university significance.",\n'
        f'  "keyConcepts": [\n'
        f'    {{\n'
        f'      "title": "Concept Name",\n'
        f'      "explanation": "Clear academic explanation.",\n'
        f'      "points": ["Key technical characteristic 1", "Key technical characteristic 2"],\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "importantDefinitions": [\n'
        f'    {{\n'
        f'      "term": "Term",\n'
        f'      "definition": "Complete, precise, exam-ready formal definition that receives full marks.",\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "twoMarkQuestions": [\n'
        f'    {{\n'
        f'      "question": "Realistic 2-mark university question?",\n'
        f'      "answer": "Direct, precise 2-3 sentence answer suitable for full 2 marks.",\n'
        f'      "importance": "HIGH",\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "shortAnswers": [\n'
        f'    {{\n'
        f'      "question": "Short-answer question (3-5 marks)?",\n'
        f'      "answer": "Concise summary answer.",\n'
        f'      "keyPoints": ["Core point 1", "Core point 2", "Core point 3"],\n'
        f'      "importance": "HIGH",\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "longAnswers": [\n'
        f'    {{\n'
        f'      "question": "Comprehensive university long-answer question (10-15 marks)?",\n'
        f'      "answer": "Comprehensive answer summary.",\n'
        f'      "structure": ["Introduction & Formal Definition", "Core Architecture / Components", "Operational Mechanism / Process", "Academic Example", "Advantages & Limitations", "Real-World Applications"],\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "formulas": [\n'
        f'    {{\n'
        f'      "name": "Formula or Relationship Name",\n'
        f'      "formula": "Mathematical notation or architectural loop",\n'
        f'      "explanation": "Context and variable breakdown.",\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "comparisons": [\n'
        f'    {{\n'
        f'      "title": "Comparison Title",\n'
        f'      "conceptA": "Entity A",\n'
        f'      "conceptB": "Entity B",\n'
        f'      "rows": [\n'
        f'        {{"parameter": "Basis of Comparison", "conceptA": "Feature of A", "conceptB": "Feature of B"}}\n'
        f'      ],\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "processes": [\n'
        f'    {{\n'
        f'      "name": "Workflow / Algorithm / Process Name",\n'
        f'      "steps": ["Step 1: Description", "Step 2: Description", "Step 3: Description"],\n'
        f'      "outcome": "Expected result or architectural state transition.",\n'
        f'      "sourceStatus": "SOURCE_VERIFIED"\n'
        f'    }}\n'
        f'  ],\n'
        f'  "examples": ["Concrete, relevant academic or engineering example"],\n'
        f'  "advantages": ["Core academic / practical advantage 1", "Advantage 2"],\n'
        f'  "disadvantages": ["Core limitation 1", "Limitation 2"],\n'
        f'  "applications": ["Industrial or software application 1", "Application 2"],\n'
        f'  "examTips": ["High-yield exam tip or common student pitfall to avoid in the exam"],\n'
        f'  "sourceReferences": [],\n'
        f'  "aiEnrichedContent": ["List of any topics or definitions enriched by AI because they were missing or brief in uploaded notes"]\n'
        f"}}"
    )
    return prompt
