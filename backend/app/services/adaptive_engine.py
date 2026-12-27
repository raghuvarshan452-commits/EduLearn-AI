import math
from datetime import datetime, timedelta, date
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session
from app.core.config import settings
from app.models.models import (
    User, Subject, Exam, Topic, TopicPerformance, StudyCalendar,
    StudyTask, AIRecommendation, CalendarAudit, QuizAttempt
)
from app.utils.date_utils import get_now, get_today_date, calculate_days_remaining, parse_date

class AdaptiveEngineService:
    @staticmethod
    def calculate_subject_priority(
        subject: Subject,
        exam: Optional[Exam],
        topics: List[Topic],
        db: Session
    ) -> Dict[str, Any]:
        """
        Calculates multidimensional priority score:
        P = 0.40(Urgency) + 0.25(Workload) + 0.25(Weakness) + 0.10(Revision)
        Neutral baseline weakness used when topics are not yet assessed (<3 questions).
        """
        now = get_now()
        exam_date = exam.exam_date if exam else (now + timedelta(days=30))
        days_remaining = calculate_days_remaining(exam_date)

        # 1. Urgency factor U (0 - 100)
        if days_remaining <= 1:
            urgency_score = 100.0
        elif days_remaining <= 3:
            urgency_score = 90.0
        elif days_remaining <= 7:
            urgency_score = 75.0
        elif days_remaining <= 14:
            urgency_score = 55.0
        elif days_remaining <= 21:
            urgency_score = 35.0
        else:
            urgency_score = max(10.0, 100.0 - (days_remaining * 2.5))

        # 2. Workload factor K (0 - 100)
        total_workload_hours = subject.syllabus_workload_estimate or 12.0
        workload_score = min(100.0, total_workload_hours * 5.0)

        # 3. Weakness factor W (0 - 100)
        # Topics with < 3 questions attempted are "Not Yet Assessed" and do not register as weak!
        assessed_topics = [
            t for t in topics
            if t.current_mastery_pct is not None and (t.total_questions_attempted or 0) >= 3
        ]
        weak_topics = [t for t in assessed_topics if t.status == "Weak"]

        if assessed_topics:
            avg_mastery = sum(t.current_mastery_pct for t in assessed_topics) / len(assessed_topics)
            weak_count = len(weak_topics)
            weakness_score = max(0.0, min(100.0, (100.0 - avg_mastery) + (weak_count * 10.0)))
            weakness_desc = f"Assessed mastery: {avg_mastery:.0f}% with {weak_count} weak topic(s)"
        else:
            # Neutral baseline when unassessed
            avg_mastery = None
            weak_count = 0
            weakness_score = 50.0
            weakness_desc = "Neutral baseline: topics not yet assessed through quizzes"

        # 4. Revision phase factor R (0 - 100)
        if days_remaining <= 3:
            revision_score = 95.0
        elif days_remaining <= 7:
            revision_score = 70.0
        else:
            revision_score = 30.0

        total_priority = (
            settings.WEIGHT_URGENCY * urgency_score +
            settings.WEIGHT_WORKLOAD * workload_score +
            settings.WEIGHT_WEAKNESS * weakness_score +
            settings.WEIGHT_REVISION * revision_score
        )
        total_priority = round(min(100.0, max(0.0, total_priority)), 1)

        mastery_label = f"{avg_mastery:.0f}%" if avg_mastery is not None else "Not Assessed"
        rationale = (
            f"Exam in {days_remaining} days (Urgency: {urgency_score:.0f}). "
            f"Mastery: {mastery_label}. {weakness_desc}. "
            f"Allocated priority score: {total_priority}/100."
        )

        return {
            "subject_id": subject.id,
            "subject_name": subject.name,
            "exam_date": exam_date,
            "days_remaining": days_remaining,
            "urgency_score": round(urgency_score, 1),
            "workload_score": round(workload_score, 1),
            "weakness_score": round(weakness_score, 1),
            "revision_score": round(revision_score, 1),
            "total_priority_score": total_priority,
            "rationale": rationale
        }

    @staticmethod
    def generate_initial_calendar(
        user: User,
        subjects: List[Subject],
        exams: List[Exam],
        topics_map: Dict[int, List[Topic]],
        start_date: datetime,
        db: Session
    ) -> StudyCalendar:
        """
        Generates personalized study calendar strictly respecting the student's daily capacity limits.
        Never schedules more time than configured daily hours.
        """
        now = get_now()
        latest_exam_date = max([e.exam_date for e in exams]) if exams else (start_date + timedelta(days=21))
        total_days = max(1, (latest_exam_date.date() - start_date.date()).days + 1)

        # Preserve completed tasks from any previous active calendar so updating a timetable never loses student progress
        prev_active_cals = db.query(StudyCalendar).filter(
            StudyCalendar.user_id == user.id,
            StudyCalendar.is_active == True
        ).all()
        preserved_completed = []
        completed_minutes_by_date = {}
        for old_cal in prev_active_cals:
            for t in old_cal.tasks or []:
                if t.status == "Completed":
                    preserved_completed.append(t)
                    completed_minutes_by_date[t.scheduled_date] = (
                        completed_minutes_by_date.get(t.scheduled_date, 0) + (t.estimated_duration_min or 0)
                    )
            old_cal.is_active = False

        calendar = StudyCalendar(
            user_id=user.id,
            name=f"Study Plan for {user.target_exam_session}",
            start_date=start_date,
            end_date=latest_exam_date,
            strategy_mode="normal",
            is_active=True
        )
        db.add(calendar)
        db.flush()

        for comp_task in preserved_completed:
            comp_task.calendar_id = calendar.id

        sorted_exams = sorted(exams, key=lambda e: e.exam_date)
        exam_subject_map = {e.subject_id: e for e in sorted_exams}

        subject_priorities = []
        for s in subjects:
            ex = exam_subject_map.get(s.id)
            top_list = topics_map.get(s.id, [])
            p_data = AdaptiveEngineService.calculate_subject_priority(s, ex, top_list, db)
            s.priority_score = p_data["total_priority_score"]
            subject_priorities.append((s, p_data))

        subject_priorities.sort(key=lambda item: item[1]["total_priority_score"], reverse=True)

        tasks_created = []
        total_allocated_minutes = 0
        preferred_session_len = getattr(user, "preferred_session_duration_min", 45) or 45

        topic_queues = {s.id: list(topics_map.get(s.id, [])) for s in subjects}

        curr_date = start_date.date()
        for d in range(total_days):
            day_dt = curr_date + timedelta(days=d)
            day_str = day_dt.strftime("%Y-%m-%d")
            is_weekend = day_dt.weekday() in (5, 6)
            daily_hours_limit = user.daily_hours_weekend if is_weekend else user.daily_hours_weekday
            daily_minutes_limit = int((daily_hours_limit or 3.0) * 60)
            minutes_used_today = completed_minutes_by_date.get(day_str, 0)
            day_name = day_dt.strftime("%A")

            # Check imminent exams (exam in 0-2 days)
            imminent_exams = [e for e in sorted_exams if 0 <= (e.exam_date.date() - day_dt).days <= 2]

            if imminent_exams:
                target_exam = imminent_exams[0]
                target_sub = next((s for s in subjects if s.id == target_exam.subject_id), None)
                if target_sub:
                    sub_topics = topics_map.get(target_sub.id, [])
                    topic_obj = sub_topics[0] if sub_topics else None

                    # Capacity-capped pre-exam sprint
                    session_1_len = min(60, daily_minutes_limit - minutes_used_today)
                    if session_1_len >= 20:
                        t1 = StudyTask(
                            calendar_id=calendar.id,
                            user_id=user.id,
                            subject_id=target_sub.id,
                            topic_id=topic_obj.id if topic_obj else None,
                            scheduled_date=day_dt.strftime("%Y-%m-%d"),
                            day_name=day_name,
                            title=f"{target_sub.name}: Rapid Revision & Key Concepts",
                            task_type="rapid_revise",
                            estimated_duration_min=session_1_len,
                            priority="High",
                            status="Upcoming",
                            adaptive_reason=f"Exam is in {(target_exam.exam_date.date() - day_dt).days} day(s). Rapid revision mode."
                        )
                        db.add(t1)
                        tasks_created.append(t1)
                        minutes_used_today += session_1_len
                        total_allocated_minutes += session_1_len

                    session_2_len = min(45, daily_minutes_limit - minutes_used_today)
                    if session_2_len >= 20:
                        t2 = StudyTask(
                            calendar_id=calendar.id,
                            user_id=user.id,
                            subject_id=target_sub.id,
                            topic_id=topic_obj.id if topic_obj else None,
                            scheduled_date=day_dt.strftime("%Y-%m-%d"),
                            day_name=day_name,
                            title=f"{target_sub.name}: High-Yield Practice Quiz",
                            task_type="quiz",
                            estimated_duration_min=session_2_len,
                            priority="High",
                            status="Upcoming",
                            adaptive_reason="Final pre-exam verification."
                        )
                        db.add(t2)
                        tasks_created.append(t2)
                        minutes_used_today += session_2_len
                        total_allocated_minutes += session_2_len

            # Standard schedule loop respecting daily limits (also fills remaining capacity on imminent exam days)
            scheduled_subjects_today = {t.subject_id for t in tasks_created if t.scheduled_date == day_str}
            for s, p_data in subject_priorities:
                if minutes_used_today >= daily_minutes_limit:
                    break
                if s.id in scheduled_subjects_today:
                    continue

                ex = exam_subject_map.get(s.id)
                if ex and ex.exam_date.date() < day_dt:
                    continue

                q = topic_queues.get(s.id, [])
                topic_item = q[d % len(q)] if q else None

                remaining_minutes = daily_minutes_limit - minutes_used_today
                slot_duration = min(preferred_session_len, remaining_minutes)
                if slot_duration < 20:
                    continue

                if topic_item:
                    task_type = "learn" if d % 3 == 0 else ("flashcards" if d % 3 == 1 else "quiz")
                    task_title = f"{s.name}: {topic_item.name}"
                    task_reason = f"Priority {p_data['total_priority_score']:.0f}/100. Exam in {p_data['days_remaining']} days."
                else:
                    phase_cycle = [
                        ("learn", f"{s.name}: Core Concepts & Foundations", "Foundational syllabus study before exam."),
                        ("flashcards", f"{s.name}: Key Definitions & Active Recall", "Concept reinforcement and memory recall."),
                        ("quiz", f"{s.name}: Practice Questions & Revision", "Exam-style practice and self-assessment."),
                    ]
                    task_type, task_title, task_reason = phase_cycle[d % 3]

                task = StudyTask(
                    calendar_id=calendar.id,
                    user_id=user.id,
                    subject_id=s.id,
                    topic_id=topic_item.id if topic_item else None,
                    scheduled_date=day_str,
                    day_name=day_name,
                    title=task_title,
                    task_type=task_type,
                    estimated_duration_min=slot_duration,
                    priority="High" if p_data["total_priority_score"] > 70 else "Medium",
                    status="Upcoming",
                    adaptive_reason=task_reason
                )
                db.add(task)
                tasks_created.append(task)
                minutes_used_today += slot_duration
                total_allocated_minutes += slot_duration
                scheduled_subjects_today.add(s.id)

        calendar.total_allocated_hours = round(total_allocated_minutes / 60.0, 1)

        # Validate that no day exceeds daily active study limits (180m weekday, 360m weekend)
        AdaptiveEngineService.validate_daily_capacity(tasks_created, user)

        audit = CalendarAudit(
            user_id=user.id,
            event_type="initial_gen",
            trigger_description="Initial personalized exam timetable study calendar generated.",
            changes_summary={"total_tasks": len(tasks_created), "total_hours": calendar.total_allocated_hours}
        )
        db.add(audit)
        db.commit()
        return calendar

    @staticmethod
    def adapt_calendar_on_quiz_performance(
        user: User,
        quiz_attempt: QuizAttempt,
        db: Session
    ) -> Dict[str, Any]:
        """
        Updates topic mastery using real assessment rule:
        < 3 questions -> Not Yet Assessed
        3+ questions: <50% Weak, 50-74% Developing, >=75% Strong
        Adapts future calendar tasks and schedules targeted revision when weak.
        """
        quiz = quiz_attempt.quiz
        subject = quiz.subject
        topic = quiz.topic
        score = quiz_attempt.score_pct

        now = get_now()
        tomorrow_dt = now + timedelta(days=1)
        day_after_dt = now + timedelta(days=2)
        tomorrow = tomorrow_dt.strftime("%Y-%m-%d")
        day_after = day_after_dt.strftime("%Y-%m-%d")

        active_cal = db.query(StudyCalendar).filter(
            StudyCalendar.user_id == user.id,
            StudyCalendar.is_active == True
        ).first()

        changes = []

        # Helper: update a single Topic + TopicPerformance from its own attributed counts
        def _apply_topic_mastery(target_topic: Topic, q_attempted: int, q_correct: int, attempt_score: float) -> str:
            target_topic.total_questions_attempted = (target_topic.total_questions_attempted or 0) + q_attempted
            target_topic.total_correct = (target_topic.total_correct or 0) + q_correct
            target_topic.last_assessed_at = now

            if target_topic.total_questions_attempted >= 3:
                cumulative_mastery = round((target_topic.total_correct / target_topic.total_questions_attempted) * 100.0, 1)
                target_topic.current_mastery_pct = cumulative_mastery
                if cumulative_mastery < 50.0:
                    t_status = "Weak"
                elif cumulative_mastery < 75.0:
                    t_status = "Developing"
                else:
                    t_status = "Strong"
            else:
                t_status = "Not Assessed"
                target_topic.current_mastery_pct = None

            target_topic.status = t_status

            perf = db.query(TopicPerformance).filter(
                TopicPerformance.user_id == user.id,
                TopicPerformance.topic_id == target_topic.id
            ).first()
            if not perf:
                perf = TopicPerformance(
                    user_id=user.id,
                    subject_id=subject.id,
                    topic_id=target_topic.id,
                    accuracy_pct=attempt_score,
                    total_attempts=1,
                    classification=t_status
                )
                db.add(perf)
            else:
                perf.accuracy_pct = attempt_score
                perf.total_attempts += 1
                perf.last_attempt_at = now
                perf.classification = t_status
            return t_status

        # Phase 2C: Multi-topic mastery attribution
        # Group responses by each question's topic_name when the quiz spans multiple topics
        # so one topic's performance never corrupts another topic's mastery.
        new_status = "Not Assessed"
        weak_topics_detected: List[Topic] = []

        if topic:
            new_status = _apply_topic_mastery(
                topic,
                quiz_attempt.total_questions,
                quiz_attempt.correct_count,
                score,
            )
            if new_status == "Weak":
                weak_topics_detected.append(topic)
        elif subject:
            sub_topics = db.query(Topic).filter(Topic.subject_id == subject.id).all()
            by_norm_name = {t.name.strip().lower(): t for t in sub_topics if t.name}
            q_by_id = {q.id: q for q in (quiz.questions or [])}
            per_topic_stats: Dict[int, Dict[str, Any]] = {}

            for resp in (quiz_attempt.responses or []):
                q_obj = q_by_id.get(resp.question_id)
                if not q_obj or not q_obj.topic_name:
                    continue
                q_tname = q_obj.topic_name.strip().lower()
                matched_topic = by_norm_name.get(q_tname)
                if not matched_topic:
                    matched_topic = next(
                        (t for t in sub_topics if q_tname in t.name.lower() or t.name.lower() in q_tname),
                        None,
                    )
                if matched_topic:
                    entry = per_topic_stats.setdefault(
                        matched_topic.id, {"topic": matched_topic, "attempted": 0, "correct": 0}
                    )
                    entry["attempted"] += 1
                    if resp.is_correct:
                        entry["correct"] += 1

            if per_topic_stats:
                statuses = []
                for entry in per_topic_stats.values():
                    t_obj = entry["topic"]
                    t_score = round((entry["correct"] / max(1, entry["attempted"])) * 100.0, 1)
                    t_st = _apply_topic_mastery(t_obj, entry["attempted"], entry["correct"], t_score)
                    statuses.append(t_st)
                    if t_st == "Weak":
                        weak_topics_detected.append(t_obj)
                if "Weak" in statuses:
                    new_status = "Weak"
                elif "Developing" in statuses:
                    new_status = "Developing"
                elif "Strong" in statuses:
                    new_status = "Strong"
            elif sub_topics:
                # Single-topic title match fallback only when quiz title explicitly names a topic
                title_match = next((t for t in sub_topics if t.name.lower() in (quiz.title or "").lower()), None)
                if title_match:
                    topic = title_match
                    new_status = _apply_topic_mastery(
                        topic,
                        quiz_attempt.total_questions,
                        quiz_attempt.correct_count,
                        score,
                    )
                    if new_status == "Weak":
                        weak_topics_detected.append(topic)

        # Helper: find next date within 7 days that has remaining daily capacity & no duplicate task
        def _find_capacity_slot(start_dt: datetime, duration_min: int, task_type: str, target_topic_id: Optional[int]) -> Optional[tuple]:
            for offset in range(7):
                cand_dt = start_dt + timedelta(days=offset)
                cand_str = cand_dt.strftime("%Y-%m-%d")
                is_wknd = cand_dt.weekday() >= 5
                daily_limit = int((user.daily_hours_weekend if is_wknd else user.daily_hours_weekday) * 60)

                existing_tasks = db.query(StudyTask).filter(
                    StudyTask.user_id == user.id,
                    StudyTask.calendar_id == active_cal.id,
                    StudyTask.scheduled_date == cand_str,
                    StudyTask.status.notin_(["Completed", "Missed"]),
                ).all()

                # Avoid duplicate revision/re-quiz task for the same subject/topic/type on the same day
                if any(
                    et.subject_id == subject.id
                    and et.topic_id == target_topic_id
                    and et.task_type == task_type
                    for et in existing_tasks
                ):
                    return None

                used_min = sum(int(et.estimated_duration_min or 0) for et in existing_tasks)
                if used_min + duration_min <= daily_limit:
                    return (cand_dt, cand_str)
            return None

        # If performance indicates weakness, insert targeted revision task respecting daily capacity limits
        focus_topic = weak_topics_detected[0] if weak_topics_detected else topic
        if (new_status == "Weak" or score < 50.0) and active_cal:
            topic_name = focus_topic.name if focus_topic else "Identified Weak Area"
            focus_topic_id = focus_topic.id if focus_topic else None

            rev_task = None
            rev_slot = _find_capacity_slot(tomorrow_dt, 45, "review_mistakes", focus_topic_id)
            if rev_slot:
                r_dt, r_str = rev_slot
                rev_task = StudyTask(
                    calendar_id=active_cal.id,
                    user_id=user.id,
                    subject_id=subject.id,
                    topic_id=focus_topic_id,
                    scheduled_date=r_str,
                    day_name=r_dt.strftime("%A"),
                    title=f"{subject.name}: {topic_name} Targeted Revision",
                    task_type="review_mistakes",
                    estimated_duration_min=45,
                    priority="High",
                    status="Upcoming",
                    adaptive_reason=f"ADAPTIVE RESCHEDULE: Scored {score:.0f}% on {topic_name}. Targeted revision allocated."
                )
                db.add(rev_task)
                db.flush()
                changes.append(f"Added targeted revision task for '{topic_name}' on {r_str}")

            retake_slot = _find_capacity_slot(day_after_dt, 30, "quiz", focus_topic_id)
            if retake_slot:
                q_dt, q_str = retake_slot
                quiz_retake = StudyTask(
                    calendar_id=active_cal.id,
                    user_id=user.id,
                    subject_id=subject.id,
                    topic_id=focus_topic_id,
                    scheduled_date=q_str,
                    day_name=q_dt.strftime("%A"),
                    title=f"{subject.name}: {topic_name} Re-Quiz",
                    task_type="quiz",
                    estimated_duration_min=30,
                    priority="High",
                    status="Upcoming",
                    adaptive_reason=f"ADAPTIVE RESCHEDULE: Verification quiz scheduled for {topic_name}."
                )
                db.add(quiz_retake)
                changes.append(f"Added mastery re-quiz for '{topic_name}' on {q_str}")

            rec = AIRecommendation(
                user_id=user.id,
                subject_id=subject.id,
                topic_id=focus_topic_id,
                recommendation_type="urgent_revision",
                headline=f"Focus Revision: {subject.name} - {topic_name}",
                rationale=f"Recent quiz score of {score:.0f}% indicates a knowledge gap in {topic_name}. Targeted revision has been scheduled within your daily study capacity.",
                confidence_score=0.95,
                suggested_action="start_revision",
                action_payload={"subject_id": subject.id, "topic_id": focus_topic_id, "task_id": rev_task.id if rev_task else None, "confidence_level": "High"}
            )
            db.add(rec)

        elif new_status == "Strong" or score >= 75.0:
            changes.append(f"Mastery confirmed ({score:.0f}%). Routine basic review de-escalated.")
            rec = AIRecommendation(
                user_id=user.id,
                subject_id=subject.id,
                topic_id=topic.id if topic else None,
                recommendation_type="study_next",
                headline=f"Mastered: {subject.name} - {topic.name if topic else 'Topic'}",
                rationale=f"Strong score of {score:.0f}% achieved! Study allocation will shift to remaining unassessed or developing topics.",
                confidence_score=0.90,
                suggested_action="next_subject",
                action_payload={"subject_id": subject.id, "confidence_level": "High"}
            )
            db.add(rec)

        audit = CalendarAudit(
            user_id=user.id,
            event_type="performance_adapt",
            trigger_description=f"Quiz completed on {subject.name} with score {score:.1f}%.",
            changes_summary={"changes": changes, "new_classification": new_status}
        )
        db.add(audit)
        db.commit()

        return {
            "score": score,
            "new_classification": new_status,
            "changes_applied": changes,
            "message": f"Calendar dynamically adapted based on your performance ({score:.0f}%)."
        }

    @staticmethod
    def validate_daily_capacity(tasks: List[StudyTask], user: User) -> None:
        """
        Hard Backend Validation: Ensures no date has active study minutes
        exceeding the student's daily weekday or weekend capacity limit.
        Break durations consume clock time but do NOT count against study capacity.
        """
        day_totals: Dict[str, int] = {}
        for t in tasks:
            if t.status != "Missed":
                day_totals[t.scheduled_date] = day_totals.get(t.scheduled_date, 0) + (t.estimated_duration_min or 45)

        for date_str, total_min in day_totals.items():
            dt = datetime.strptime(date_str, "%Y-%m-%d").date()
            is_weekend = dt.weekday() in (5, 6)
            cap_hours = user.daily_hours_weekend if is_weekend else user.daily_hours_weekday
            max_cap_min = int((cap_hours or (6.0 if is_weekend else 3.0)) * 60)
            if total_min > max_cap_min:
                raise ValueError(
                    f"Capacity violation on {date_str} ({dt.strftime('%A')}): "
                    f"{total_min} active study minutes scheduled exceeds hard capacity limit of {max_cap_min} minutes ({max_cap_min/60:.1f}h)."
                )

    @staticmethod
    def get_reschedule_preview(user: User, db: Session) -> Dict[str, Any]:
        """
        Calculates a capacity-constrained missed study recovery plan without persisting changes:
        1. Identifies all unfinished tasks before today.
        2. Splits large tasks into realistic <= 45-minute sessions.
        3. Sorts tasks by multi-factor priority (Urgent Exam + Weak Topic first).
        4. Distributes across upcoming days respecting active study minutes (3h weekday, 6h weekend).
        5. Computes recoverable vs unallocated workload before nearest exams.
        """
        now = get_now()
        today_str = now.strftime("%Y-%m-%d")

        missed_tasks = db.query(StudyTask).filter(
            StudyTask.user_id == user.id,
            StudyTask.scheduled_date < today_str,
            StudyTask.status.in_(["Upcoming", "InProgress", "Missed", "NeedsRevision"])
        ).all()

        if not missed_tasks:
            return {
                "missed_count": 0,
                "total_unfinished_hours": 0.0,
                "available_capacity_hours": 0.0,
                "recoverable_hours": 0.0,
                "unallocated_hours": 0.0,
                "has_unallocated": False,
                "daily_previews": [],
                "allocated_sessions_raw": [],
                "message": "No missed study sessions found. You are on track!"
            }

        preferred_session_len = getattr(user, "preferred_session_duration_min", 45) or 45

        # Split tasks into realistic session chunks of <= 45 mins
        split_sessions = []
        for task in missed_tasks:
            total_dur = task.estimated_duration_min or preferred_session_len
            sub = db.query(Subject).filter(Subject.id == task.subject_id).first()
            exam = db.query(Exam).filter(Exam.subject_id == task.subject_id, Exam.user_id == user.id).first()
            topic = db.query(Topic).filter(Topic.id == task.topic_id).first() if task.topic_id else None

            days_to_exam = (exam.exam_date.date() - now.date()).days if exam else 99
            mastery = topic.current_mastery_pct if (topic and topic.current_mastery_pct is not None) else 50.0

            # Priority Ranking Order:
            # 1. Urgent Exam (<= 3 days) + Weak Topic (<50%): 1000
            # 2. Urgent Exam (<= 3 days) + Developing Topic (50-74%): 800
            # 3. Near Exam (<= 7 days) + Weak Topic: 600
            # 4. Revision tasks: 400
            # 5. Normal tasks: 200 + subject priority
            if days_to_exam <= 3 and mastery < 50.0:
                p_rank = 1000
            elif days_to_exam <= 3 and mastery < 75.0:
                p_rank = 800
            elif days_to_exam <= 7 and mastery < 50.0:
                p_rank = 600
            elif "rev" in (task.task_type or "").lower() or "review" in (task.task_type or "").lower():
                p_rank = 400
            else:
                p_rank = 200 + int(sub.priority_score if sub else 50.0)

            remaining_dur = total_dur
            c_idx = 0
            while remaining_dur > 0:
                session_len = min(preferred_session_len, remaining_dur)
                session_type = "Practice" if c_idx == 1 else ("Review" if c_idx >= 2 else "Learn")
                session_title = f"{task.title} (Part {c_idx + 1}: {session_type})" if total_dur > preferred_session_len else task.title
                split_sessions.append({
                    "original_task_id": task.id,
                    "calendar_id": task.calendar_id,
                    "subject_id": task.subject_id,
                    "topic_id": task.topic_id,
                    "subject_name": sub.name if sub else "Study Subject",
                    "title": session_title,
                    "task_type": task.task_type,
                    "duration_min": session_len,
                    "priority_rank": p_rank,
                    "exam_date": exam.exam_date.date() if exam else None,
                    "days_to_exam": days_to_exam,
                    "mastery": mastery
                })
                remaining_dur -= session_len
                c_idx += 1

        # Sort sessions by priority rank descending
        split_sessions.sort(key=lambda s: s["priority_rank"], reverse=True)

        total_overdue_minutes = sum(s["duration_min"] for s in split_sessions)

        # Plan upcoming available days (up to 14 days ahead)
        day_capacity_tracker = {}
        horizon_days = 14
        for d in range(1, horizon_days + 1):
            cand_dt = now.date() + timedelta(days=d)
            cand_str = cand_dt.strftime("%Y-%m-%d")
            is_weekend = cand_dt.weekday() in (5, 6)
            daily_hours_cap = user.daily_hours_weekend if is_weekend else user.daily_hours_weekday
            daily_min_cap = int((daily_hours_cap or (6.0 if is_weekend else 3.0)) * 60)

            # Query existing active tasks for this day
            existing = db.query(StudyTask).filter(
                StudyTask.user_id == user.id,
                StudyTask.scheduled_date == cand_str,
                StudyTask.status.in_(["Upcoming", "InProgress", "Completed", "NeedsRevision"])
            ).all()
            used_min = sum(t.estimated_duration_min or 45 for t in existing)

            day_capacity_tracker[cand_str] = {
                "date": cand_dt,
                "date_str": cand_str,
                "day_name": cand_dt.strftime("%A"),
                "is_weekend": is_weekend,
                "capacity_min": daily_min_cap,
                "existing_used_min": used_min,
                "new_allocated_min": 0,
                "simulated_tasks": []
            }

        total_available_capacity_min = sum(
            max(0, info["capacity_min"] - info["existing_used_min"])
            for info in day_capacity_tracker.values()
        )

        allocated_sessions = []
        unallocated_sessions = []

        for sess in split_sessions:
            allocated = False
            # Find earliest day with remaining capacity before the subject's exam
            for d_str, day_info in day_capacity_tracker.items():
                if sess["exam_date"] and day_info["date"] >= sess["exam_date"]:
                    continue

                curr_used = day_info["existing_used_min"] + day_info["new_allocated_min"]
                if (curr_used + sess["duration_min"]) <= day_info["capacity_min"]:
                    day_info["new_allocated_min"] += sess["duration_min"]
                    day_info["simulated_tasks"].append(sess)
                    allocated_sessions.append((sess, d_str, day_info["day_name"]))
                    allocated = True
                    break

            if not allocated:
                unallocated_sessions.append(sess)

        recovered_min = sum(s[0]["duration_min"] for s in allocated_sessions)
        unallocated_min = sum(s["duration_min"] for s in unallocated_sessions)

        total_unfinished_hours = round(total_overdue_minutes / 60.0, 1)
        available_capacity_hours = round(total_available_capacity_min / 60.0, 1)
        recoverable_hours = round(recovered_min / 60.0, 1)
        unallocated_hours = round(unallocated_min / 60.0, 1)

        daily_previews = []
        for d_str, day_info in day_capacity_tracker.items():
            if day_info["new_allocated_min"] > 0:
                daily_previews.append({
                    "date": d_str,
                    "day_name": day_info["day_name"],
                    "is_weekend": day_info["is_weekend"],
                    "capacity_hours": round(day_info["capacity_min"] / 60.0, 1),
                    "already_scheduled_hours": round(day_info["existing_used_min"] / 60.0, 1),
                    "newly_allocated_hours": round(day_info["new_allocated_min"] / 60.0, 1),
                    "remaining_hours": round(max(0, day_info["capacity_min"] - (day_info["existing_used_min"] + day_info["new_allocated_min"])) / 60.0, 1),
                    "sessions_count": len(day_info["simulated_tasks"]),
                    "task_titles": [t["title"] for t in day_info["simulated_tasks"]]
                })

        if unallocated_hours > 0:
            msg = f"{unallocated_hours:.1f} hours of study remain unallocated because available study capacity before the exam is insufficient."
        else:
            msg = f"All {total_unfinished_hours:.1f} hours of missed study successfully redistributed across upcoming days."

        return {
            "missed_count": len(missed_tasks),
            "total_unfinished_hours": total_unfinished_hours,
            "available_capacity_hours": available_capacity_hours,
            "recoverable_hours": recoverable_hours,
            "unallocated_hours": unallocated_hours,
            "has_unallocated": unallocated_hours > 0,
            "daily_previews": daily_previews,
            "allocated_sessions_raw": allocated_sessions,
            "message": msg
        }

    @staticmethod
    def reschedule_missed_tasks(user: User, db: Session) -> Dict[str, Any]:
        """
        Executes capacity-balanced missed study recovery:
        1. Computes the preview plan.
        2. Marks overdue tasks as Missed.
        3. Creates partitioned StudyTasks strictly adhering to daily weekday/weekend limits.
        4. Validates final schedule integrity with backend validator.
        """
        preview = AdaptiveEngineService.get_reschedule_preview(user=user, db=db)
        if preview["missed_count"] == 0:
            return {
                "rescheduled_count": 0,
                "recovered_hours": 0.0,
                "unallocated_hours": 0.0,
                "daily_previews": [],
                "message": preview["message"]
            }

        allocated_sessions = preview["allocated_sessions_raw"]

        now = get_now()
        today_str = now.strftime("%Y-%m-%d")

        # Mark overdue tasks as Missed
        db.query(StudyTask).filter(
            StudyTask.user_id == user.id,
            StudyTask.scheduled_date < today_str,
            StudyTask.status.in_(["Upcoming", "InProgress", "NeedsRevision"])
        ).update({"status": "Missed"}, synchronize_session=False)

        created_tasks = []
        for sess, d_str, day_name in allocated_sessions:
            new_task = StudyTask(
                calendar_id=sess["calendar_id"],
                user_id=user.id,
                subject_id=sess["subject_id"],
                topic_id=sess["topic_id"],
                scheduled_date=d_str,
                day_name=day_name,
                title=f"[Catch-up] {sess['title']}",
                task_type=sess["task_type"] or "learn",
                estimated_duration_min=sess["duration_min"],
                priority="High",
                status="Upcoming",
                adaptive_reason=f"RECOVERED from missed study. Capacity-balanced slot (Priority Rank: {sess['priority_rank']})."
            )
            db.add(new_task)
            created_tasks.append(new_task)

        db.flush()

        # Hard Backend Capacity Validation across all future days
        all_future_tasks = db.query(StudyTask).filter(
            StudyTask.user_id == user.id,
            StudyTask.scheduled_date >= today_str,
            StudyTask.status != "Missed"
        ).all()
        AdaptiveEngineService.validate_daily_capacity(all_future_tasks, user)

        audit = CalendarAudit(
            user_id=user.id,
            event_type="missed_reschedule",
            trigger_description=f"Redistributed {len(created_tasks)} catch-up study sessions across upcoming schedule.",
            changes_summary={
                "missed_count": preview["missed_count"],
                "recovered_hours": preview["recoverable_hours"],
                "unallocated_hours": preview["unallocated_hours"],
                "days_used": len(preview["daily_previews"])
            }
        )
        db.add(audit)
        db.commit()

        return {
            "rescheduled_count": len(created_tasks),
            "recovered_hours": preview["recoverable_hours"],
            "unallocated_hours": preview["unallocated_hours"],
            "daily_previews": preview["daily_previews"],
            "message": preview["message"]
        }

    @staticmethod
    def get_what_to_study_next(user: User, db: Session) -> Dict[str, Any]:
        """
        Determines the Next Best Action for the student.
        Provides calibrated confidence (High / Medium / Low) based on real assessment evidence.
        """
        subjects = db.query(Subject).filter(Subject.user_id == user.id).all()
        if not subjects:
            return {
                "recommended_subject_id": 0,
                "recommended_subject_name": "Get Started",
                "recommended_topic_id": None,
                "recommended_topic_name": "Exam Timetable Upload",
                "recommended_duration_min": 15,
                "recommended_task_type": "learn",
                "exam_proximity_days": 0,
                "latest_accuracy_pct": None,
                "confidence_level": "Low",
                "evidence_status": "No exam timetable or subjects configured yet.",
                "headline": "Upload your exam timetable to begin.",
                "explainable_rationale": "EduLearn AI requires your exam dates to calculate your study priorities.",
                "immediate_actions": []
            }

        exams = db.query(Exam).filter(Exam.user_id == user.id, Exam.status == "scheduled").all()
        exam_map = {e.subject_id: e for e in exams}

        candidates = []
        for s in subjects:
            ex = exam_map.get(s.id)
            topics = db.query(Topic).filter(Topic.subject_id == s.id).all()
            p_data = AdaptiveEngineService.calculate_subject_priority(s, ex, topics, db)
            candidates.append((s, ex, topics, p_data))

        candidates.sort(key=lambda x: x[3]["total_priority_score"], reverse=True)
        top_s, top_ex, top_topics, top_p = candidates[0]

        # Prioritize weak topics first, then unassessed topics, then remaining
        weak_topics = [t for t in top_topics if t.status == "Weak"]
        unassessed_topics = [t for t in top_topics if t.status == "Not Assessed"]

        if weak_topics:
            selected_topic = weak_topics[0]
        elif unassessed_topics:
            selected_topic = unassessed_topics[0]
        elif top_topics:
            selected_topic = top_topics[0]
        else:
            selected_topic = None

        topic_name = selected_topic.name if selected_topic else "Upload Study Materials"
        accuracy = selected_topic.current_mastery_pct if selected_topic else None
        days_left = top_p["days_remaining"]

        # Calculate calibrated confidence from actual evidence
        total_assessed_topics = sum(
            1 for t in top_topics
            if t.status in ("Weak", "Developing", "Strong") and (t.total_questions_attempted or 0) >= 3
        )
        recent_attempts = db.query(QuizAttempt).filter(
            QuizAttempt.user_id == user.id,
            QuizAttempt.completed_at >= (get_now() - timedelta(days=7))
        ).count()

        if total_assessed_topics >= 3 and recent_attempts >= 2:
            confidence_level = "High"
            evidence_status = f"High confidence — backed by {total_assessed_topics} assessed topics and recent quiz attempts."
        elif total_assessed_topics >= 1 or recent_attempts >= 1:
            confidence_level = "Medium"
            evidence_status = f"Medium confidence — partial assessment data ({total_assessed_topics} topic(s) assessed). Complete more quizzes to calibrate."
        else:
            confidence_level = "Low"
            evidence_status = "Low confidence — limited assessment data available. Complete diagnostic quizzes to establish baseline."

        preferred_session = getattr(user, "preferred_session_duration_min", 45) or 45

        if selected_topic is None:
            headline = f"Upload study materials for {top_s.name}"
            rationale = (
                f"Your {top_s.name} exam is scheduled in {days_left} day(s), but no notes or syllabus units have been uploaded. "
                "Upload your lecture notes or slides so EduLearn AI can generate your topic-based study plan."
            )
            task_type = "materials"
        elif accuracy is None:
            headline = f"Take Diagnostic Quiz: {top_s.name} — {topic_name}"
            rationale = (
                f"Your {top_s.name} examination is in {days_left} day(s). "
                f"'{topic_name}' has not yet been assessed. A quick 5-question quiz will calibrate your mastery baseline."
            )
            task_type = "quiz"
        elif accuracy < 50.0:
            headline = f"Targeted Revision: {top_s.name} — {topic_name} ({preferred_session} min)"
            rationale = (
                f"Your {top_s.name} examination is in {days_left} day(s). "
                f"Current mastery in '{topic_name}' is {accuracy:.0f}% (Weak). "
                "Targeted concept revision will yield the highest score improvement before your exam."
            )
            task_type = "review_mistakes"
        else:
            headline = f"Consolidate: {top_s.name} — {topic_name} ({preferred_session} min)"
            rationale = (
                f"Your {top_s.name} examination is in {days_left} day(s). "
                f"Mastery in '{topic_name}' is {accuracy:.0f}%. Practice with flashcards and quizzes to maintain active retention."
            )
            task_type = "flashcards"

        actions = []
        if selected_topic:
            actions = [
                {"label": "Review Summaries", "type": "summary", "subject_id": top_s.id, "topic_id": selected_topic.id},
                {"label": "Practice Flashcards", "type": "flashcards", "subject_id": top_s.id, "topic_id": selected_topic.id},
                {"label": "Take Adaptive Quiz", "type": "quiz", "subject_id": top_s.id, "topic_id": selected_topic.id}
            ]
        else:
            actions = [
                {"label": "Upload Notes", "type": "materials", "subject_id": top_s.id, "topic_id": None}
            ]

        return {
            "recommended_subject_id": top_s.id,
            "recommended_subject_name": top_s.name,
            "recommended_topic_id": selected_topic.id if selected_topic else None,
            "recommended_topic_name": topic_name,
            "recommended_duration_min": preferred_session,
            "recommended_task_type": task_type,
            "exam_proximity_days": days_left,
            "latest_accuracy_pct": accuracy,
            "confidence_level": confidence_level,
            "evidence_status": evidence_status,
            "headline": headline,
            "explainable_rationale": rationale,
            "immediate_actions": actions
        }
