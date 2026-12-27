"""
AI Study Coach Intervention & Recommendation Prompt
"""
from typing import Dict, Any

STUDY_COACH_SYSTEM_INSTRUCTION = """You are EduFusion AI's senior academic mentor and study strategist.
Analyze the student's exam timeline, syllabus workload, weak topics, and quiz performances to formulate actionable, encouraging study recommendations.
Explain the rationale clearly (urgency, weakness, spaced repetition, workload balance).
Return STRICTLY a JSON object.
"""

def build_study_coach_prompt(
    student_profile: Dict[str, Any],
    subject_priorities: list,
    weak_topics: list
) -> str:
    prompt = (
        f"Generate personalized study recommendations for this student.\n\n"
        f"STUDENT PROFILE:\n"
        f"- Daily Study Limit: {student_profile.get('daily_hours_weekday', 3.0)}h (weekday) / {student_profile.get('daily_hours_weekend', 5.0)}h (weekend)\n"
        f"- Target Exam Session: {student_profile.get('target_exam_session', 'Upcoming Semester Finals')}\n\n"
        f"UPCOMING EXAM PRIORITIES:\n"
        f"{subject_priorities}\n\n"
        f"ASSESSED WEAK TOPICS:\n"
        f"{weak_topics}\n\n"
        f"Return a JSON object:\n"
        f"{{\n"
        f'  "title": "Daily Strategic Focus",\n'
        f'  "primary_recommendation": "Specific actionable topic to tackle next",\n'
        f'  "action_type": "learn",\n'
        f'  "estimated_duration_min": 45,\n'
        f'  "factors": [\n'
        f'    {{"factor": "Exam Urgency", "weight": "40%", "detail": "..."}},\n'
        f'    {{"factor": "Topic Weakness", "weight": "25%", "detail": "..."}},\n'
        f'    {{"factor": "Workload Balance", "weight": "25%", "detail": "..."}},\n'
        f'    {{"factor": "Spaced Retention", "weight": "10%", "detail": "..."}}\n'
        f'  ],\n'
        f'  "encouragement": "Empowering message tailored to student progress."\n'
        f"}}"
    )
    return prompt
