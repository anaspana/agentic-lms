import json

import anyio
import pytest
from fastapi.testclient import TestClient
from mcp.client.client import Client

from agent.mcp_server import READ_TOOLS, Lms, build_server
from app.forms import FORMS
from app.main import app
from app.seed import seed

client = TestClient(app)


def login(email):
    return client.post("/api/login", json={"email": email, "password": "test"}).json()["token"]


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def mcp(token, calls):
    """Runs MCP calls against the server built on the in-process backend; returns parsed results."""
    server = build_server(Lms(client, token))
    out = []

    async def run():
        async with Client(server) as c:
            for name, args in calls:
                if name == "list":
                    out.append((await c.list_tools()).tools)
                else:
                    r = await c.call_tool(name, args)
                    out.append((r.is_error, json.loads(r.content[0].text)))

    anyio.run(run)
    return out


@pytest.fixture()
def ana():
    seed()
    return login("ana@lms.test")


def enroll_via_app(token):
    client.post("/api/forms/enroll_course", headers=auth(token), json={"params": {"course_id": 1}})


# ---- tools come from the form descriptions ----

def test_tools_are_the_users_forms(ana):
    [tools] = mcp(ana, [("list", None)])
    names = [t.name for t in tools]
    student_forms = [n for n, f in FORMS.items() if f.role == "student"]
    assert names == [t.name for t in READ_TOOLS] + student_forms
    submit = next(t for t in tools if t.name == "submit_assignment")
    assert submit.input_schema["properties"]["assignment_id"]["type"] == "integer"
    assert "explanation" in submit.input_schema["properties"]
    assert "confirms it in the app" in submit.description
    assert "runs at once" in next(t for t in tools if t.name == "download_material").description


def test_teacher_gets_teacher_tools():
    seed()
    [tools] = mcp(login("nastavnik@lms.test"), [("list", None)])
    names = {t.name for t in tools}
    assert "post_material" in names and "submit_assignment" not in names


# ---- acting through MCP ----

def test_reading_runs_at_once_as_the_agent(ana):
    enroll_via_app(ana)
    [(err, body)] = mcp(ana, [("download_material", {"material_id": 1})])
    assert not err and body["status"] == "done" and body["result"]["lesson_no"] == 1
    log = client.get("/api/events", headers=auth(ana)).json()
    assert log[-1]["activity"] == "download_material" and log[-1]["actor"] == "agent"


def test_changing_data_waits_for_the_user(ana):
    enroll_via_app(ana)
    [(err, body)] = mcp(ana, [("submit_assignment", {"assignment_id": 1, "explanation": "Rok je blizu."})])
    assert not err and body["status"] == "pending"
    p = body["pending"]
    assert (p["intent"], p["target"], p["explanation"]) == ("submit_assignment", {"assignment_id": 1}, "Rok je blizu.")
    assert p["route"] == "/courses/1/assignments/1"  # where the automator will open it
    # nothing happened yet
    assert all(e["activity"] != "submit_assignment" for e in client.get("/api/events", headers=auth(ana)).json())
    assert client.get("/api/agent/pending", headers=auth(ana)).json()[0]["pending_id"] == p["pending_id"]


def test_confirming_in_the_app_runs_it_once(ana):
    enroll_via_app(ana)
    [(_, body)] = mcp(ana, [("submit_assignment", {"assignment_id": 1})])
    pid = body["pending"]["pending_id"]
    h = auth(ana)
    # the confirmed form must be the proposed action
    wrong = client.post("/api/forms/register_exam", headers=h, json={"params": {"exam_id": 1}, "pending_id": pid})
    assert wrong.json()["detail"] == {"code": "PENDING_NOT_FOUND"}
    ok = client.post("/api/forms/submit_assignment", headers=h,
                     json={"params": {"assignment_id": 1}, "actor": "agent", "pending_id": pid})
    assert ok.status_code == 200
    assert client.get("/api/agent/pending", headers=h).json() == []
    again = client.post("/api/forms/submit_assignment", headers=h,
                        json={"params": {"assignment_id": 1}, "actor": "agent", "pending_id": pid})
    assert again.json()["detail"] == {"code": "PENDING_NOT_FOUND"}


def test_user_can_reject_a_proposal(ana):
    enroll_via_app(ana)
    [(_, body)] = mcp(ana, [("submit_assignment", {"assignment_id": 1})])
    pid = body["pending"]["pending_id"]
    other = login("nastavnik@lms.test")
    assert client.post(f"/api/agent/pending/{pid}/cancel", headers=auth(other)).status_code == 404
    assert client.post(f"/api/agent/pending/{pid}/cancel", headers=auth(ana)).status_code == 200
    assert client.get("/api/agent/pending", headers=auth(ana)).json() == []


def test_process_rules_apply_to_the_agent(ana):
    results = mcp(ana, [
        ("read_announcement", {"announcement_id": 1}),      # not enrolled yet
        ("register_exam", {"exam_id": 1}),                  # not enrolled, assignment not submitted
        ("post_material", {"course_id": 1}),                # a teacher's form
        ("get_course_context", {"course_id": 99}),
    ])
    assert results[0] == (True, {"detail": {"code": "NOT_ENROLLED"}})
    assert results[1] == (True, {"detail": {"code": "NOT_ENROLLED"}})
    assert results[2] == (True, {"code": "UNKNOWN_TOOL"})
    assert results[3] == (True, {"detail": {"code": "COURSE_NOT_FOUND"}})


def test_read_tools(ana):
    enroll_via_app(ana)
    courses, rec, ctx = mcp(ana, [("list_courses", {}), ("get_recommendation", {}),
                                  ("get_course_context", {"course_id": 1})])
    assert courses[1][0]["enrolled"] is True
    assert rec[1]["top"]["intent"] == "read_announcement"
    assert ctx[1]["assignments"][0]["needs_lessons"] == [1, 2, 3]


def test_app_and_mcp_client_can_be_logged_in_at_once(ana):
    second = login("ana@lms.test")  # e.g. the browser, after the MCP server logged in
    assert client.get("/api/me", headers=auth(ana)).status_code == 200
    assert client.get("/api/me", headers=auth(second)).status_code == 200
