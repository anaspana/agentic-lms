import json

import pytest
from fastapi.testclient import TestClient

from app.db import SessionLocal, utcnow
from app.main import app
from app.process_model import build_state
from app.seed import seed
from evaluation.generate import DATA_DIR
from evaluation.loader import load
from semantic.context import course_context, graph_context, state_from_context
from semantic.graph import knowledge_graph
from semantic.validate import validate

client = TestClient(app)


def login(email):
    r = client.post("/api/login", json={"email": email, "password": "test"})
    return {"Authorization": f"Bearer {r.json()['token']}"}


def do(h, name, params):
    return client.post(f"/api/forms/{name}", headers=h, json={"params": params})


def ana_id():
    return 2  # seed: the teacher is user 1


@pytest.fixture()
def ana():
    seed()
    h = login("ana@lms.test")
    do(h, "enroll_course", {"course_id": 1})
    return h


def test_reasoner_infers_what_an_assignment_needs(ana):
    db = SessionLocal()
    ctx = course_context(db, ana_id(), 1)
    plain = graph_context(knowledge_graph(db, ana_id(), 1, reason=False), ana_id(), 1)
    db.close()
    # stored: the task needs lesson 3, lesson 3 builds on 2, lesson 2 on 1
    assert plain["assignments"][0]["needs_lessons"] == [3]
    assert plain["materials"][2]["builds_on_lessons"] == [2]
    # inferred: through the property chain and transitivity
    assert ctx["assignments"][0]["needs_lessons"] == [1, 2, 3]
    assert ctx["materials"][2]["builds_on_lessons"] == [1, 2]


def test_context_follows_the_student(ana):
    do(ana, "read_announcement", {"announcement_id": 1})
    do(ana, "download_material", {"material_id": 1})
    db = SessionLocal()
    ctx = course_context(db, ana_id(), 1)
    db.close()
    assert ctx["enrolled"] and ctx["announcements"][0]["read_at"]
    assert [m["downloaded_at"] is not None for m in ctx["materials"]] == [True, False, False]
    assert ctx["exams"][0]["period"] == "JANUARY_2027"
    json.dumps(ctx)  # plain data, ready for a prompt


def test_teacher_can_say_what_a_lesson_builds_on(ana):
    teacher = login("nastavnik@lms.test")
    r = do(teacher, "post_material", {"course_id": 1, "lesson_no": 4, "title": "Lekcija 4", "requires_lesson_no": 3})
    assert r.status_code == 200
    bad = do(teacher, "post_material", {"course_id": 1, "lesson_no": 5, "title": "x", "requires_lesson_no": 9})
    assert bad.json()["detail"] == {"code": "REQUIRED_LESSON_NOT_FOUND"}
    db = SessionLocal()
    lesson4 = course_context(db, ana_id(), 1)["materials"][3]
    db.close()
    assert lesson4["builds_on_lessons"] == [1, 2, 3]


def test_knowledge_graph_conforms_to_the_shapes(ana):
    do(ana, "read_announcement", {"announcement_id": 1})
    db = SessionLocal()
    g = knowledge_graph(db, ana_id(), 1)
    db.close()
    conforms, text = validate(g)
    assert conforms, text


@pytest.mark.parametrize("split", ["dev", "test"])
def test_graph_and_backend_agree_on_where_the_student_is(split):
    # two independent implementations of "where is the student": SQL in build_state,
    # SPARQL over the knowledge graph. They must give the same answer in every scenario.
    with open(DATA_DIR / f"{split}.jsonl", encoding="utf-8") as f:
        scenarios = [json.loads(line) for line in f]
    for sc in scenarios:
        ld = load(sc)
        st = build_state(ld.db, ld.student.id, ld.course_id)
        now = utcnow().isoformat(timespec="seconds") + "Z"
        got = state_from_context(graph_context(knowledge_graph(ld.db, ld.student.id, ld.course_id),
                                               ld.student.id, ld.course_id), now)
        ref = lambda kind, ids: [f"{kind}/{i}" for i in ids]  # noqa: E731
        assert got["enrolled"] == st.enrolled, sc["id"]
        if st.enrolled:
            assert got["unread_announcements"] == ref("announcement", st.unread_announcements), sc["id"]
            assert got["pending_materials"] == ref("material", st.pending_materials), sc["id"]
            assert got["open_assignments"] == ref("assignment", st.open_assignments), sc["id"]
            assert sorted(got["unviewed_grades"]) == sorted(ref("assignment", st.unviewed_grades)), sc["id"]
            assert got["unviewed_exam_results"] == ref("exam", st.unviewed_exam_results), sc["id"]
            assert got["passed"] == st.passed, sc["id"]
        ld.db.close()


def test_context_endpoint(ana):
    body = client.get("/api/courses/1/context", headers=ana).json()
    assert body["assignments"][0]["needs_lessons"] == [1, 2, 3]
    assert client.get("/api/courses/9/context", headers=ana).json()["detail"] == {"code": "COURSE_NOT_FOUND"}
