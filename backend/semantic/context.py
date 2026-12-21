"""What the agent knows about a student in a course, read from the knowledge graph.

Each part comes from one SPARQL query in semantic/queries/context/. The result is
plain data the agent gets in its prompt: what is in the course, what the student has
done, and the relations between items (including the ones the reasoner inferred).
"""
import threading
from pathlib import Path

from rdflib import Graph, Literal
from rdflib.plugins.sparql import prepareQuery
from sqlalchemy.orm import Session

from .events import object_iri, person_iri
from .graph import knowledge_graph

QUERIES = Path(__file__).resolve().parent / "queries" / "context"
DATA_PREFIX = "https://anaspana.github.io/agentic-lms/data/"


_prepared = {}
_parse_lock = threading.Lock()


def _query(g: Graph, name: str, bindings: dict):
    # Each query is parsed once and kept. The parser (pyparsing) is not safe when two
    # requests parse at the same time, which happened when the page asked twice at once.
    with _parse_lock:
        if name not in _prepared:
            _prepared[name] = prepareQuery((QUERIES / f"{name}.rq").read_text(encoding="utf-8"))
    return g.query(_prepared[name], initBindings=bindings)


def _v(value):
    """RDF term -> JSON-friendly value."""
    if value is None:
        return None
    if isinstance(value, Literal):
        py = value.toPython()
        return py.isoformat().replace("+00:00", "Z") if hasattr(py, "isoformat") else py
    return str(value).removeprefix(DATA_PREFIX)


def _numbers(text) -> list[int]:
    return sorted(int(x) for x in str(text or "").split(",") if x)


def graph_context(g: Graph, user_id: int, course_id: int) -> dict:
    b = {"student": person_iri(user_id), "course": object_iri("course", course_id)}
    ctx = {"enrolled": bool(_query(g, "enrollment", b).askAnswer)}
    ctx["announcements"] = [
        {"ref": _v(r.item), "title": _v(r.title), "text": _v(r.text),
         "posted_at": _v(r.posted), "read_at": _v(r.read)}
        for r in _query(g, "announcements", b)
    ]
    ctx["materials"] = [
        {"ref": _v(r.item), "lesson": _v(r.lesson), "title": _v(r.title), "posted_at": _v(r.posted),
         "downloaded_at": _v(r.downloaded), "builds_on_lessons": _numbers(r.requires)}
        for r in _query(g, "materials", b)
    ]
    ctx["assignments"] = [
        {"ref": _v(r.item), "title": _v(r.title), "description": _v(r.description), "due_at": _v(r.due),
         "submitted": _v(r.submitted), "grade": _v(r.grade), "grade_seen": _v(r.gradeSeen),
         "needs_lessons": _numbers(r.needs)}
        for r in _query(g, "assignments", b)
    ]
    ctx["exams"] = [
        {"ref": _v(r.item), "period": _v(r.period), "period_name": _v(r.periodName),
         "registration_opens": _v(r.opens), "registration_closes": _v(r.closes), "exam_at": _v(r.examAt),
         "registered": _v(r.registered), "result": _v(r.result), "result_seen": _v(r.resultSeen)}
        for r in _query(g, "exams", b)
    ]
    return ctx


def course_context(db: Session, user_id: int, course_id: int) -> dict:
    return graph_context(knowledge_graph(db, user_id, course_id), user_id, course_id)


def state_from_context(ctx: dict, now_iso: str) -> dict:
    """Where the student is, read off the graph context: the same lists build_state computes
    from the database. A test checks that the two always agree."""
    if not ctx["enrolled"]:
        return {"enrolled": False}
    return {
        "enrolled": True,
        "unread_announcements": [a["ref"] for a in ctx["announcements"] if not a["read_at"]],
        "pending_materials": [m["ref"] for m in ctx["materials"] if not m["downloaded_at"]],
        "open_assignments": [a["ref"] for a in ctx["assignments"]
                             if not a["submitted"] and a["due_at"] > now_iso],
        "unviewed_grades": [a["ref"] for a in ctx["assignments"]
                            if a["grade"] is not None and not a["grade_seen"]],
        "unviewed_exam_results": [e["ref"] for e in ctx["exams"]
                                  if e["result"] is not None and not e["result_seen"]],
        "passed": any((e["result"] or 0) >= 6 for e in ctx["exams"]),
    }


def process_rules(g: Graph) -> list[dict]:
    """The process's recommendation order and what each activity does, from the ontology."""
    return [
        {"priority": _v(r.priority), "activity": _v(r.activity), "when": _v(r.trigger),
         "does": _v(r.description), "changes_data": _v(r.changesData)}
        for r in _query(g, "process", {})
    ]
