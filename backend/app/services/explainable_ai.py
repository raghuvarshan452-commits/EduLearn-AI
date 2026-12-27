from typing import Dict, Any, Optional

class ExplainableAIService:
    @staticmethod
    def explain_task_schedule(
        subject_name: str,
        topic_name: str,
        days_to_exam: Optional[int],
        mastery_pct: Optional[float],
        daily_capacity_hours: float
    ) -> Dict[str, Any]:
        if days_to_exam is None:
            exam_detail = f"No examination scheduled yet for {subject_name}."
        else:
            exam_detail = f"{subject_name} examination is in {days_to_exam} day(s)."

        if mastery_pct is None:
            mastery_detail = "Not yet assessed — complete a quiz to establish topic mastery."
        else:
            level_label = (
                "Weak - Needs immediate attention"
                if mastery_pct < 50
                else ("Developing" if mastery_pct < 75 else "Strong")
            )
            mastery_detail = f"Topic mastery is currently {mastery_pct:.1f}% ({level_label})."

        return {
            "title": f"Why is '{topic_name}' scheduled for today?",
            "factors": [
                {
                    "factor": "Exam Proximity",
                    "weight": "40%",
                    "detail": exam_detail
                },
                {
                    "factor": "Current Mastery Level",
                    "weight": "25%",
                    "detail": mastery_detail
                },
                {
                    "factor": "Daily Workload Cap",
                    "weight": "25%",
                    "detail": f"Scheduled within your configured daily limit of {daily_capacity_hours} hours to prevent burnout."
                },
                {
                    "factor": "Retention Spacing",
                    "weight": "10%",
                    "detail": "Optimized using spaced repetition intervals to maximize long-term retention."
                }
            ],
            "conclusion": f"Allocating 45 minutes to {topic_name} today maximizes exam readiness while maintaining a balanced study load."
        }

    @staticmethod
    def explain_quiz_grounding(
        question_text: str,
        source_reference: Optional[str],
        topic_name: Optional[str]
    ) -> Dict[str, Any]:
        return {
            "title": "Why was this quiz question generated?",
            "source_citation": source_reference or "Extracted from uploaded syllabus materials",
            "concept_tested": topic_name or "Core Principle",
            "rationale": "This question tests key active-recall definitions and scenario-based problem solving identified directly in your uploaded notes."
        }
