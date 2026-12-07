import copy

import pytest
from fastapi.testclient import TestClient

from app.codes import MESSAGES, Code, check_messages, model_codes
from app.main import app
from app.process_model import MODEL, validate_model
from app.seed import seed

client = TestClient(app)


def login(email):
    r = client.post("/api/login", json={"email": email, "password": "test"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def do(h, name, params):
    return client.post(f"/api/forms/{name}", headers=h, json={"params": params})


def test_every_code_has_a_serbian_message():
    needed = model_codes(MODEL) | {c.value for c in Code}
    assert needed <= set(MESSAGES["sr"])


def test_missing_message_stops_startup():
    messages = copy.deepcopy(MESSAGES)
    del messages["sr"]["DEADLINE_PASSED"]
    with pytest.raises(ValueError, match="DEADLINE_PASSED"):
        check_messages(MODEL, messages)


def test_model_rejects_text_instead_of_code():
    broken = copy.deepcopy(MODEL)
    broken["recommendation"][0]["reason"] = "Nisi upisan na kurs."
    with pytest.raises(ValueError, match="reason must be a code"):
        validate_model(broken)


def test_messages_endpoint():
    assert client.get("/api/messages?lang=sr").json()["DEADLINE_PASSED"] == MESSAGES["sr"]["DEADLINE_PASSED"]
    r = client.get("/api/messages?lang=xx")
    assert r.status_code == 404
    assert r.json()["detail"]["code"] == "LANGUAGE_NOT_SUPPORTED"


def test_errors_are_codes():
    seed()
    assert client.get("/api/me").json()["detail"] == {"code": "NOT_AUTHENTICATED"}
    bad = client.post("/api/login", json={"email": "ana@lms.test", "password": "x"})
    assert bad.json()["detail"] == {"code": "INVALID_CREDENTIALS"}

    ana = login("ana@lms.test")
    assert do(ana, "nope", {}).json()["detail"] == {"code": "UNKNOWN_FORM"}
    assert do(ana, "post_material", {}).json()["detail"] == {"code": "FORM_NOT_FOR_ROLE"}
    assert do(ana, "enroll_course", {}).json()["detail"] == {"code": "MISSING_FIELD", "field": "course_id"}
    assert do(ana, "enroll_course", {"course_id": "abc"}).json()["detail"] == {
        "code": "INVALID_FIELD_TYPE", "field": "course_id", "type": "integer"}
    assert do(ana, "download_material", {"material_id": 1}).json()["detail"] == {"code": "NOT_ENROLLED"}


def test_recommendation_reason_is_a_code():
    seed()
    ana = login("ana@lms.test")
    assert client.get("/api/courses/1/next", headers=ana).json()["reason"] == "NOT_ENROLLED"
    do(ana, "enroll_course", {"course_id": 1})
    assert client.get("/api/courses/1/next", headers=ana).json()["reason"] == "UNREAD_ANNOUNCEMENT"
