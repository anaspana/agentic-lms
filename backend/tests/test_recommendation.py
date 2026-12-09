import copy

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal
from app.main import app
from app.models import ExamPeriod
from app.process_model import MODEL, validate_model
from app.seed import seed

client = TestClient(app)


def login(email):
    r = client.post("/api/login", json={"email": email, "password": "test"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def do(h, name, params):
    return client.post(f"/api/forms/{name}", headers=h, json={"params": params})


def nxt(h, course=1):
    return client.get(f"/api/courses/{course}/next", headers=h).json()


def catch_up(h):
    """Ana reads, downloads and submits everything in course 1."""
    do(h, "read_announcement", {"announcement_id": 1})
    for m in (1, 2, 3):
        do(h, "download_material", {"material_id": m})
    do(h, "submit_assignment", {"assignment_id": 1})


def test_recommendation_describes_the_object():
    seed()
    ana = login("ana@lms.test")
    rec = nxt(ana)
    assert rec["intent"] == "enroll_course" and rec["list_route"] == "/courses"
    do(ana, "enroll_course", {"course_id": 1})
    do(ana, "read_announcement", {"announcement_id": 1})

    rec = nxt(ana)
    assert rec["intent"] == "download_material" and rec["mutating"] is False
    assert rec["about"] == {"object": "material", "lesson_no": 1, "title": "Lekcija 1: Uvod"}
    assert rec["target"] == {"material_id": 1}
    assert rec["route"] == "/courses/1/materials/1"
    assert rec["list_route"] == "/courses/1/materials"
    assert rec["deadline"] is None


def test_exam_recommendation_is_general_enough_to_find_on_a_page():
    seed()
    ana = login("ana@lms.test")
    do(ana, "enroll_course", {"course_id": 1})
    catch_up(ana)
    rec = nxt(ana)
    assert rec["intent"] == "register_exam"
    assert rec["about"]["period_code"] == "JANUARY_2027"
    assert rec["about"]["period_name"] == "Januarski rok 2027"
    assert rec["list_route"] == "/courses/1/exams"
    db = SessionLocal()
    closes = db.get(ExamPeriod, 1).registration_closes.isoformat()
    db.close()
    assert rec["deadline"] == closes == rec["about"]["period_registration_closes"]


def test_idle_and_unknown_course():
    seed()
    ana = login("ana@lms.test")
    do(ana, "enroll_course", {"course_id": 1})
    catch_up(ana)
    do(ana, "register_exam", {"exam_id": 1})
    rec = nxt(ana)
    assert rec["intent"] is None and rec["reason"] == "NOTHING_PENDING" and rec["route"] is None
    assert client.get("/api/courses/99/next", headers=ana).json()["detail"] == {"code": "COURSE_NOT_FOUND"}


def test_account_recommendation_picks_across_courses():
    seed()
    ana = login("ana@lms.test")
    assert client.get("/api/next", headers=ana).json()["top"]["intent"] is None  # no courses yet

    do(ana, "enroll_course", {"course_id": 1})
    do(ana, "enroll_course", {"course_id": 2})
    body = client.get("/api/next", headers=ana).json()
    # course 2 has no assignments, so its exam registration is already open,
    # but an unread announcement in course 1 comes first by the model's rule order
    assert [r["intent"] for r in body["per_course"]] == ["read_announcement", "register_exam"]
    assert (body["top"]["course_id"], body["top"]["intent"]) == (1, "read_announcement")

    catch_up(ana)
    top = client.get("/api/next", headers=ana).json()["top"]
    assert top["intent"] == "register_exam"


def test_model_rejects_unknown_description_attribute():
    broken = copy.deepcopy(MODEL)
    broken["objects"]["exam"]["describe"].append("period.colour")
    with pytest.raises(ValueError, match="period.colour"):
        validate_model(broken)
