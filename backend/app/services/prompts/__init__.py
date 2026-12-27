"""
EduFusion AI — Modular Prompt Catalog for Google Gemini (gemini-3.8-flash)
"""
from .stage1_knowledge import (
    STAGE1_KNOWLEDGE_SYSTEM_INSTRUCTION,
    build_stage1_knowledge_prompt
)
from .detailed_notes import (
    DETAILED_NOTES_SYSTEM_INSTRUCTION,
    build_detailed_notes_prompt
)
from .exam_notes import (
    EXAM_NOTES_SYSTEM_INSTRUCTION,
    build_exam_notes_prompt
)
from .quick_revision import (
    QUICK_REVISION_SYSTEM_INSTRUCTION,
    build_quick_revision_prompt
)
from .quiz_generation import (
    QUIZ_GENERATION_SYSTEM_INSTRUCTION,
    build_quiz_generation_prompt
)
from .flashcard_generation import (
    FLASHCARD_GENERATION_SYSTEM_INSTRUCTION,
    build_flashcard_generation_prompt
)
from .study_coach import (
    STUDY_COACH_SYSTEM_INSTRUCTION,
    build_study_coach_prompt
)
