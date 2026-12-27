"""
Phase 4 Integration & Security Tests — TN Class 10 School Mode + College Mode Preservation.
Uses isolated temporary student SQLite DB + REAL read-only tn_class10_corpus.db.
"""
import asyncio
from datetime import datetime, timedelta

import httpx
import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.core.database import Base, get_db
from app.core.security import create_access_token, get_password_hash
from app.main import app
from app.models.models import Subject, User


class _SyncClient:
    def __init__(self, asgi_app):
        self._app = asgi_app

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        async def _run():
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=self._app), base_url="http://testserver") as ac:
                return await ac.request(method, url, **kwargs)

        return asyncio.run(_run())

    def get(self, url: str, **kw): return self.request("GET", url, **kw)
    def post(self, url: str, **kw): return self.request("POST", url, **kw)
    def put(self, url: str, **kw): return self.request("PUT", url, **kw)
    def delete(self, url: str, **kw): return self.request("DELETE", url, **kw)


@pytest.fixture()
def env(tmp_path):
    db_file = tmp_path / "phase4_student.db"
    eng = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})

    @event.listens_for(eng, "connect")
    def _fk(c, _):
        cur = c.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(bind=eng)
    Sess = sessionmaker(autocommit=False, autoflush=False, bind=eng)

    def _override():
        db = Sess()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override
    try:
        yield _SyncClient(app), Sess
    finally:
        app.dependency_overrides.clear()
        eng.dispose()


def _make_user(Sess, email: str, name: str):
    db = Sess()
    try:
        u = User(email=email, hashed_password=get_password_hash("password123"), full_name=name)
        db.add(u)
        db.commit()
        db.refresh(u)
        return u.id, {"Authorization": f"Bearer {create_access_token(u.id)}"}
    finally:
        db.close()


def test_phase4_auth_and_profiles_english_and_tamil(env):
    client, Sess = env
    # Unauthenticated -> 401
    assert client.get("/api/v1/school/dashboard").status_code == 401
    assert client.get("/api/v1/school/profile").status_code == 401

    # English Medium student profile
    _, hdr_en = _make_user(Sess, "en10@school.edu", "Ananya")
    assert client.get("/api/v1/school/profile", headers=hdr_en).json()["exists"] is False
    r_en = client.put(
        "/api/v1/school/profile",
        headers=hdr_en,
        json={
            "board": "Tamil Nadu State Board",
            "class_level": "10",
            "medium": "English",
            "academic_year": "2025-2026",
            "student_name": "Ananya",
            "preferred_study_days": ["Mon", "Tue", "Wed", "Thu", "Fri"],
            "preferred_subjects": ["Mathematics", "Science", "Social Science", "English"],
            "daily_study_minutes": 120,
        },
    )
    assert r_en.status_code == 200
    assert r_en.json()["medium"] == "English"
    assert r_en.json()["academic_year"] == "2025-2026"

    # Tamil Medium student profile (must honestly report Tamil OCR pending, zero fake predictions)
    _, hdr_ta = _make_user(Sess, "ta10@school.edu", "கார்த்திக்")
    r_ta = client.put(
        "/api/v1/school/profile",
        headers=hdr_ta,
        json={
            "board": "Tamil Nadu State Board",
            "class_level": "10",
            "medium": "Tamil",
            "academic_year": "2025-2026",
            "student_name": "கார்த்திக்",
            "preferred_study_days": ["Mon", "Wed", "Fri", "Sat"],
            "preferred_subjects": ["Tamil", "Mathematics", "Science"],
            "daily_study_minutes": 90,
        },
    )
    assert r_ta.status_code == 200
    assert r_ta.json()["student_name"] == "கார்த்திக்"
    dash_ta = client.get("/api/v1/school/dashboard", headers=hdr_ta).json()
    assert dash_ta["medium"] == "Tamil"
    assert dash_ta["medium_availability_notice"] is not None
    imp_ta = client.get("/api/v1/school/important-questions?medium=Tamil", headers=hdr_ta).json()
    assert imp_ta["total"] == 0
    assert imp_ta["tamil_notice"] is not None


def test_phase4_real_corpus_subjects_chapters_bookback_important(env):
    client, Sess = env
    _, hdr = _make_user(Sess, "corpus10@school.edu", "Priya")
    client.put(
        "/api/v1/school/profile",
        headers=hdr,
        json={"medium": "English", "academic_year": "2025-2026", "student_name": "Priya"},
    )

    # 5 Core subjects from real corpus
    subs = client.get("/api/v1/school/subjects", headers=hdr).json()["subjects"]
    assert len(subs) == 5
    by_name = {s["subject"]: s for s in subs}
    assert by_name["Science"]["chapters_count"] == 23
    assert by_name["Mathematics"]["chapters_count"] == 8
    assert by_name["Social Science"]["chapters_count"] == 27
    assert by_name["English"]["chapters_count"] == 7
    assert by_name["Tamil"]["availability_status"] == "OCR_REQUIRED"

    # Chapter retrieval + chapter detail
    sci_ch = client.get("/api/v1/school/chapters?subject=Science", headers=hdr).json()
    assert len(sci_ch["chapters"]) == 23
    first_ch_id = sci_ch["chapters"][0]["chapter_id"]
    det = client.get(f"/api/v1/school/chapters/{first_ch_id}", headers=hdr).json()
    assert det["chapter_id"] == first_ch_id
    assert len(det["book_back_questions"]) > 0

    # Book-back retrieval (real 2,363 corpus)
    bb = client.get("/api/v1/school/book-back?subject=Science&limit=20", headers=hdr).json()
    assert bb["total"] == 882
    assert len(bb["items"]) == 20
    assert bb["items"][0]["source_page"] is not None

    # Important Question Centre (real 603 Phase 3 Public Exam intelligence)
    imp = client.get("/api/v1/school/important-questions?priority_category=HIGH%20PRIORITY", headers=hdr).json()
    assert imp["total"] == 35
    assert "disclaimer" in imp and "guarantee" in imp["disclaimer"].lower()
    assert len(imp["items"][0]["ranking_explanation"]["factors"]) >= 1


def test_phase4_progress_exams_planner_ownership_and_college_isolation(env):
    client, Sess = env
    uid_a, hdr_a = _make_user(Sess, "stuA@school.edu", "Student A")
    _, hdr_b = _make_user(Sess, "stuB@school.edu", "Student B")

    client.put("/api/v1/school/profile", headers=hdr_a, json={"medium": "English", "academic_year": "2025-2026", "student_name": "Student A"})

    # Record chapter progress & book-back practice for Student A
    sci_ch = client.get("/api/v1/school/chapters?subject=Science", headers=hdr_a).json()["chapters"][0]
    r_cp = client.put(
        f"/api/v1/school/chapters/{sci_ch['chapter_id']}/progress",
        headers=hdr_a,
        json={"subject": "Science", "medium": "English", "status": "completed"},
    )
    assert r_cp.status_code == 200

    bb_q = client.get("/api/v1/school/book-back?subject=Science&limit=2", headers=hdr_a).json()["items"]
    assert client.post(
        f"/api/v1/school/book-back/{bb_q[0]['question_id']}/practice",
        headers=hdr_a,
        json={"subject": "Science", "chapter_id": bb_q[0]["chapter_id"], "status": "completed"},
    ).status_code == 200
    assert client.post(
        f"/api/v1/school/book-back/{bb_q[1]['question_id']}/practice",
        headers=hdr_a,
        json={"subject": "Science", "chapter_id": bb_q[1]["chapter_id"], "status": "incorrect"},
    ).status_code == 200

    # Filter incorrect-only
    inc = client.get("/api/v1/school/book-back?subject=Science&only_incorrect=true", headers=hdr_a).json()
    assert inc["total"] == 1

    # School exam timetable + personalized study plan generation
    ex_date = (datetime.utcnow() + timedelta(days=15)).strftime("%Y-%m-%d")
    r_ex = client.post(
        "/api/v1/school/exams",
        headers=hdr_a,
        json={"subject": "Mathematics", "exam_name": "Public Exam", "exam_date": ex_date},
    )
    assert r_ex.status_code == 200
    ex_id = r_ex.json()["id"]

    r_gen = client.post("/api/v1/school/planner/generate", headers=hdr_a, json={"horizon_days": 7})
    assert r_gen.status_code == 200
    assert r_gen.json()["sessions_created"] > 0
    sessions = client.get("/api/v1/school/planner", headers=hdr_a).json()
    sess_id = sessions[0]["id"]

    # Student A can update session; Student B gets 404 on Student A's exam and session!
    assert client.put(f"/api/v1/school/planner/sessions/{sess_id}", headers=hdr_a, json={"status": "completed"}).status_code == 200
    assert client.put(f"/api/v1/school/planner/sessions/{sess_id}", headers=hdr_b, json={"status": "completed"}).status_code == 404
    assert client.delete(f"/api/v1/school/planner/sessions/{sess_id}", headers=hdr_b).status_code == 404
    assert client.delete(f"/api/v1/school/exams/{ex_id}", headers=hdr_b).status_code == 404

    # Verify Student A dashboard shows real progress, while Student B shows 0
    dash_a = client.get("/api/v1/school/dashboard", headers=hdr_a).json()
    dash_b = client.get("/api/v1/school/dashboard", headers=hdr_b).json()
    assert dash_a["summary"]["chapters_completed"] == 1
    assert dash_a["summary"]["book_back_completed"] == 1
    assert dash_a["summary"]["book_back_incorrect"] == 1
    assert dash_a["summary"]["sessions_completed"] == 1
    assert dash_b["summary"]["chapters_completed"] == 0
    assert dash_b["summary"]["sessions_completed"] == 0

    # Verify College Mode remains 100% isolated (Student A's college subjects & dashboard unaffected)
    college_subs = client.get("/api/v1/exams/subjects", headers=hdr_a).json()
    assert college_subs == []
    college_dash = client.get("/api/v1/dashboard/summary", headers=hdr_a)
    assert college_dash.status_code == 200
    assert college_dash.json()["upcoming_exams"] == []
