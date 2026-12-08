from datetime import timedelta

from fastapi.testclient import TestClient

from app.db import SessionLocal, utcnow
from app.forms import FORMS
from app.main import app
from app.models import ExamPeriod
from app.seed import seed

client = TestClient(app)

# seed: course 1 has exam 1 (January, registration open) and exam 2 (February, not open yet);
# course 2 has exam 3 (January)
JANUARY, FEBRUARY = 1, 2


def login(email):
    r = client.post("/api/login", json={"email": email, "password": "test"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def do(h, name, params):
    return client.post(f"/api/forms/{name}", headers=h, json={"params": params})


def code(r):
    return r.json()["detail"]["code"]


def state(h):
    return client.get("/api/courses/1/state", headers=h).json()


def ready_student():
    """Ana enrolled in course 1 with every assignment submitted."""
    seed()
    ana, teacher = login("ana@lms.test"), login("nastavnik@lms.test")
    do(ana, "enroll_course", {"course_id": 1})
    sid = client.get("/api/me", headers=ana).json()["id"]
    return ana, teacher, sid


def open_february():
    db = SessionLocal()
    p = db.get(ExamPeriod, 2)
    p.registration_opens, p.registration_closes = utcnow() - timedelta(days=1), utcnow() + timedelta(days=3)
    db.commit()
    db.close()


def test_registration_needs_submitted_assignments():
    ana, _, _ = ready_student()
    assert state(ana)["open_exam_registrations"] == []
    assert code(do(ana, "register_exam", {"exam_id": JANUARY})) == "PREREQUISITES_NOT_MET"
    do(ana, "submit_assignment", {"assignment_id": 1})
    assert state(ana)["open_exam_registrations"] == [JANUARY]
    assert do(ana, "register_exam", {"exam_id": JANUARY}).status_code == 200


def test_closed_period_and_cancel():
    ana, _, _ = ready_student()
    do(ana, "submit_assignment", {"assignment_id": 1})
    assert code(do(ana, "register_exam", {"exam_id": FEBRUARY})) == "REGISTRATION_CLOSED"
    assert code(do(ana, "cancel_exam_registration", {"exam_id": JANUARY})) == "NOT_REGISTERED"

    do(ana, "register_exam", {"exam_id": JANUARY})
    assert state(ana)["registered_exams"] == [JANUARY]
    assert do(ana, "cancel_exam_registration", {"exam_id": JANUARY}).status_code == 200
    st = state(ana)
    assert st["registered_exams"] == [] and st["open_exam_registrations"] == [JANUARY]


def test_failed_exam_leads_to_next_period():
    ana, teacher, sid = ready_student()
    do(ana, "submit_assignment", {"assignment_id": 1})
    do(ana, "register_exam", {"exam_id": JANUARY})
    do(teacher, "post_exam_result", {"course_id": 1, "exam_id": JANUARY, "student_id": sid, "grade": 5})
    st = state(ana)
    assert st["passed"] is False and st["final_grade"] is None
    assert st["unviewed_exam_results"] == [JANUARY]

    open_february()
    do(ana, "view_exam_result", {"exam_id": JANUARY})
    assert state(ana)["open_exam_registrations"] == [FEBRUARY]
    do(ana, "read_announcement", {"announcement_id": 1})
    for m in (1, 2, 3):
        do(ana, "download_material", {"material_id": m})
    rec = client.get("/api/courses/1/next", headers=ana).json()
    assert (rec["activity"], rec["params"]) == ("register_exam", {"exam_id": FEBRUARY})


def test_passed_course_ends_registrations():
    ana, teacher, sid = ready_student()
    do(ana, "submit_assignment", {"assignment_id": 1})
    do(ana, "register_exam", {"exam_id": JANUARY})
    do(teacher, "post_exam_result", {"course_id": 1, "exam_id": JANUARY, "student_id": sid, "grade": 8})
    open_february()
    st = state(ana)
    assert st["passed"] is True and st["final_grade"] == 8
    assert st["open_exam_registrations"] == []
    assert code(do(ana, "register_exam", {"exam_id": FEBRUARY})) == "ALREADY_PASSED"


def test_teacher_exam_rules():
    ana, teacher, sid = ready_student()
    base = {"course_id": 1, "exam_id": JANUARY, "student_id": sid, "grade": 7}
    assert code(do(teacher, "post_exam_result", base)) == "STUDENT_NOT_REGISTERED"
    assert code(do(teacher, "post_exam_result", {**base, "exam_id": 3})) == "EXAM_NOT_IN_COURSE"

    sched = {"course_id": 1, "period_id": JANUARY, "exam_at": "2027-01-25T09:00"}
    assert code(do(teacher, "schedule_exam", sched)) == "EXAM_ALREADY_SCHEDULED"
    assert code(do(teacher, "schedule_exam", {**sched, "period_id": 99})) == "PERIOD_NOT_FOUND"
    assert code(do(teacher, "schedule_exam", {**sched, "exam_at": "sutra"})) == "INVALID_FIELD_TYPE"
    assert do(teacher, "schedule_exam", {**sched, "course_id": 2, "period_id": FEBRUARY}).status_code == 200


def test_datetime_field_is_json_schema_date_time():
    schema = FORMS["schedule_exam"].describe()["inputSchema"]["properties"]["exam_at"]
    assert schema["type"] == "string" and schema["format"] == "date-time"


def test_course_detail_shows_exams():
    ana, _, _ = ready_student()
    exams = client.get("/api/courses/1", headers=ana).json()["exams"]
    assert [e["period"] for e in exams] == ["JANUARY_2027", "FEBRUARY_2027"]
    periods = client.get("/api/exam-periods", headers=ana).json()
    assert [p["registration_open"] for p in periods] == [True, False]
