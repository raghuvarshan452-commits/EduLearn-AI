"""
Grounded Adaptive Quiz Generation Prompt
"""
from typing import List, Dict, Any, Optional

QUIZ_GENERATION_SYSTEM_INSTRUCTION = """You are a senior university exam paper setter.
Generate rigorous Multiple Choice Questions (MCQs) strictly grounded in the provided source material and syllabus topic.

REQUIREMENTS:
1. Exactly 4 distinct options per question.
2. Exactly 1 unambiguous correct answer that matches one of the 4 options.
3. Detailed conceptual explanation citing source facts.
4. Categorize across Bloom's Taxonomy: recall, understanding, application, analysis.
5. Calibrate difficulty to the requested level (easy, medium, hard).
6. Return STRICTLY a valid JSON array of question objects.
"""

def build_quiz_generation_prompt(
    subject: str,
    topic: str,
    count: int,
    difficulty: str,
    source_text: str
) -> str:
    prompt = (
        f"Generate {count} Multiple Choice Questions for Subject: {subject}, Topic: {topic}.\n"
        f"Target Difficulty: {difficulty}\n\n"
        f"SOURCE TEXT:\n"
        f"================\n"
        f"{source_text[:6000]}\n"
        f"================\n\n"
        f"Return a JSON array of objects:\n"
        f"[\n"
        f"  {{\n"
        f'    "question_text": "Conceptual examination question testing specific topic knowledge?",\n'
        f'    "question_type": "mcq",\n'
        f'    "options": ["Option A", "Option B", "Option C", "Option D"],\n'
        f'    "correct_answer": "Option A",\n'
        f'    "explanation": "Thorough rationale explaining why Option A is correct and why other options are invalid.",\n'
        f'    "cognitive_level": "understanding",\n'
        f'    "difficulty": "{difficulty}",\n'
        f'    "topic_name": "{topic}",\n'
        f'    "source_reference": "{subject} Course Notes"\n'
        f"  }}\n"
        f"]\n"
    )
    return prompt
