"""
Active Recall University Flashcard Generation Prompt
"""
from typing import List, Dict, Any, Optional

FLASHCARD_GENERATION_SYSTEM_INSTRUCTION = """You are an expert university professor and active-recall learning specialist.
Your mission is to generate high-yield, academically rigorous university flashcards grounded strictly in the provided syllabus topic source material.

CRITICAL RULES:
1. TEST ONE SPECIFIC CONCEPT PER CARD: Never bundle multiple unrelated concepts.
2. NO ROBOTIC OR CONTEXTUAL PLACEHOLDER PREFIXES:
   - FORBIDDEN: "In Artificial Intelligence (Topic), what is stated regarding: '...'?"
   - FORBIDDEN: "According to the notes, what does the document say about...?"
   - ALWAYS write an original, direct academic question (e.g., "What is the primary distinction between Narrow AI and General AI?").
3. ACCURATE, STRUCTURED BACK OF THE CARD:
   - Provide a direct answer followed by a clear explanation.
   - Highlight key technical terms using bold markdown (**term**).
   - Use bullet points or numbered steps where appropriate.
   - Keep answers concise enough for rapid active-recall revision (3-5 sentences or structured points).
4. SUPPORTED FLASHCARD CATEGORIES (choose the most suitable for the source content):
   - "definition": Formal academic definitions of core terms.
   - "concept": Purpose, meaning, and conceptual understanding of underlying principles.
   - "technical": Components, characteristics, properties, and architectural classifications.
   - "comparison": Distinguishing between related concepts or algorithms.
   - "application": Practical scenarios or problem contexts applying the concept.
   - "process": Algorithmic workflows, steps, and procedures (with numbered steps).
5. NO DUPLICATES: Every card must test a genuinely distinct concept.
6. OUTPUT FORMAT: Return STRICTLY a valid JSON array of objects.
"""

def build_flashcard_generation_prompt(
    subject: str,
    topic: str,
    unit: Optional[str],
    count: int,
    source_text: str,
    existing_questions: Optional[List[str]] = None
) -> str:
    avoid_clause = ""
    if existing_questions and len(existing_questions) > 0:
        sample_avoid = "\n".join([f"- {q}" for q in existing_questions[:15]])
        avoid_clause = f"\nDO NOT REPEAT OR GENERATE QUESTIONS SIMILAR TO THESE EXISTING ONES:\n{sample_avoid}\n"

    unit_info = f", Unit: {unit}" if unit else ""
    prompt = (
        f"Generate {count} distinct university active-recall flashcards for Subject: {subject}{unit_info}, Topic: {topic}.\n"
        f"{avoid_clause}\n"
        f"SOURCE MATERIAL:\n"
        f"==================================================\n"
        f"{source_text}\n"
        f"==================================================\n\n"
        f"Generate a balanced set of cards across the 6 supported categories: definition, concept, technical, comparison, application, process.\n\n"
        f"Return STRICTLY a JSON array matching this exact schema:\n"
        f"[\n"
        f"  {{\n"
        f'    "question": "Clear, direct academic question?",\n'
        f'    "answer": "Direct answer with **key technical terms** highlighted. Numbered points or bullets if needed.",\n'
        f'    "card_type": "definition",\n'
        f'    "cognitive_level": "understanding",\n'
        f'    "difficulty": "medium",\n'
        f'    "source_reference": "{subject} Notes — {topic}"\n'
        f"  }}\n"
        f"]"
    )
    return prompt
