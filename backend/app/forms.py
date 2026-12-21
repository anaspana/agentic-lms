"""Form registry.

One description per form (name, purpose, fields) is used for request
validation, as the MCP tool schema (GET /api/forms) and later as instructions
for the front end when the agent fills a form in. Who may use a form and
whether it changes state comes from the process model, not from here.
"""
from dataclasses import dataclass
from datetime import datetime
from typing import Callable

from sqlalchemy.orm import Session

from .db import utcnow
from .models import (
    Announcement,
    Assignment,
    Enrollment,
    Event,
    Exam,
    ExamRegistration,
    ExamResult,
    Grade,
    LessonPrerequisite,
    Material,
    Submission,
)
from .codes import Code
from .process_model import MODEL, check_allowed


# Field types mapped to JSON Schema, which is what MCP tools use.
JSON_TYPES = {
    "integer": {"type": "integer"},
    "string": {"type": "string"},
    "datetime": {"type": "string", "format": "date-time"},
}


@dataclass
class FormField:
    name: str
    type: str  # "integer" | "string" | "datetime" (ISO 8601, e.g. 2027-01-25T09:00)
    description: str
    required: bool = True


@dataclass
class FormSpec:
    name: str  # same as the activity name in the process model and the MCP tool name
    title: str
    purpose: str
    route: str  # front-end page where the form lives
    fields: list[FormField]
    handler: Callable[[Session, object, dict], dict]

    @property
    def role(self) -> str:
        return MODEL["activities"][self.name]["actor"]

    @property
    def mutating(self) -> bool:
        # true means the agent has to ask the user before running it
        return MODEL["activities"][self.name]["mutating"]

    def describe(self) -> dict:
        """Machine-readable description (also the JSON Schema for the MCP tool)."""
        return {
            "name": self.name,
            "title": self.title,
            "description": self.purpose,
            "role": self.role,
            "mutating": self.mutating,
            "route": self.route,
            "inputSchema": {
                "type": "object",
                "properties": {
                    f.name: {**JSON_TYPES[f.type], "description": f.description} for f in self.fields
                },
                "required": [f.name for f in self.fields if f.required],
            },
        }


# ---- handlers: return {"course_id", "object_type", "object_id", "result"} ----

def _enroll(db, user, p):
    db.add(Enrollment(user_id=user.id, course_id=p["course_id"]))
    return dict(course_id=p["course_id"], object_type="course", object_id=p["course_id"], result={})


def _read_announcement(db, user, p):
    a = db.get(Announcement, p["announcement_id"])
    return dict(course_id=a.course_id, object_type="announcement", object_id=a.id,
                result={"title": a.title, "body": a.body})


def _download_material(db, user, p):
    m = db.get(Material, p["material_id"])
    return dict(course_id=m.course_id, object_type="material", object_id=m.id,
                result={"title": m.title, "lesson_no": m.lesson_no, "content": m.content})


def _submit_assignment(db, user, p):
    a = db.get(Assignment, p["assignment_id"])
    db.add(Submission(assignment_id=a.id, user_id=user.id, text=p.get("text", "")))
    return dict(course_id=a.course_id, object_type="assignment", object_id=a.id, result={})


def _view_grade(db, user, p):
    a = db.get(Assignment, p["assignment_id"])
    g = (
        db.query(Grade)
        .filter(Grade.user_id == user.id, Grade.assignment_id == a.id)
        .order_by(Grade.id.desc())
        .first()
    )
    return dict(course_id=a.course_id, object_type="assignment", object_id=a.id,
                result={"assignment": a.title, "value": g.value})


def _post_announcement(db, user, p):
    a = Announcement(course_id=p["course_id"], title=p["title"], body=p.get("body", ""))
    db.add(a)
    db.flush()
    return dict(course_id=a.course_id, object_type="announcement", object_id=a.id, result={"id": a.id})


def _post_material(db, user, p):
    m = Material(course_id=p["course_id"], lesson_no=p["lesson_no"], title=p["title"],
                 content=p.get("content", ""))
    db.add(m)
    db.flush()
    if p.get("requires_lesson_no") is not None:
        earlier = db.query(Material).filter(Material.course_id == m.course_id,
                                            Material.lesson_no == p["requires_lesson_no"]).first()
        db.add(LessonPrerequisite(material_id=m.id, requires_material_id=earlier.id))
    return dict(course_id=m.course_id, object_type="material", object_id=m.id, result={"id": m.id})


def _post_grade(db, user, p):
    g = Grade(assignment_id=p["assignment_id"], user_id=p["student_id"], value=p["value"])
    db.add(g)
    db.flush()
    return dict(course_id=p["course_id"], object_type="assignment", object_id=p["assignment_id"],
                result={"id": g.id})


def _register_exam(db, user, p):
    e = db.get(Exam, p["exam_id"])
    db.add(ExamRegistration(exam_id=e.id, user_id=user.id))
    return dict(course_id=e.course_id, object_type="exam", object_id=e.id, result={})


def _cancel_exam_registration(db, user, p):
    e = db.get(Exam, p["exam_id"])
    db.query(ExamRegistration).filter(ExamRegistration.exam_id == e.id,
                                      ExamRegistration.user_id == user.id).delete()
    return dict(course_id=e.course_id, object_type="exam", object_id=e.id, result={})


def _view_exam_result(db, user, p):
    e = db.get(Exam, p["exam_id"])
    r = (
        db.query(ExamResult)
        .filter(ExamResult.exam_id == e.id, ExamResult.user_id == user.id)
        .order_by(ExamResult.id.desc())
        .first()
    )
    return dict(course_id=e.course_id, object_type="exam", object_id=e.id,
                result={"exam_id": e.id, "grade": r.grade})


def _schedule_exam(db, user, p):
    e = Exam(course_id=p["course_id"], period_id=p["period_id"], exam_at=p["exam_at"])
    db.add(e)
    db.flush()
    return dict(course_id=e.course_id, object_type="exam", object_id=e.id, result={"id": e.id})


def _post_exam_result(db, user, p):
    r = ExamResult(exam_id=p["exam_id"], user_id=p["student_id"], grade=p["grade"])
    db.add(r)
    db.flush()
    return dict(course_id=p["course_id"], object_type="exam", object_id=p["exam_id"],
                result={"id": r.id})


F = FormField
FORMS: dict[str, FormSpec] = {
    s.name: s
    for s in [
        FormSpec("enroll_course", "Upis na kurs", "Upisuje studenta na izabrani kurs.",
                 "/courses/{course_id}",
                 [F("course_id", "integer", "ID kursa")], _enroll),
        FormSpec("read_announcement", "Čitanje obaveštenja",
                 "Otvara obaveštenje na kursu i beleži da je pročitano.",
                 "/courses/{course_id}/announcements/{announcement_id}",
                 [F("announcement_id", "integer", "ID obaveštenja")], _read_announcement),
        FormSpec("download_material", "Preuzimanje materijala",
                 "Otvara stranicu materijala lekcije i preuzima ga.",
                 "/courses/{course_id}/materials/{material_id}",
                 [F("material_id", "integer", "ID materijala")], _download_material),
        FormSpec("submit_assignment", "Predaja zadatka",
                 "Predaje rešenje zadatka pre isteka roka.",
                 "/courses/{course_id}/assignments/{assignment_id}",
                 [F("assignment_id", "integer", "ID zadatka"),
                  F("text", "string", "Tekst rešenja", required=False)], _submit_assignment),
        FormSpec("view_grade", "Pregled ocene", "Prikazuje ocenu za zadatak.",
                 "/courses/{course_id}/assignments/{assignment_id}/grade",
                 [F("assignment_id", "integer", "ID zadatka")], _view_grade),
        FormSpec("post_announcement", "Objava obaveštenja", "Nastavnik objavljuje obaveštenje na kursu.",
                 "/teach/{course_id}/announcements/new",
                 [F("course_id", "integer", "ID kursa"), F("title", "string", "Naslov"),
                  F("body", "string", "Tekst", required=False)], _post_announcement),
        FormSpec("post_material", "Objava materijala", "Nastavnik postavlja materijal za lekciju.",
                 "/teach/{course_id}/materials/new",
                 [F("course_id", "integer", "ID kursa"), F("lesson_no", "integer", "Redni broj lekcije"),
                  F("title", "string", "Naslov"), F("content", "string", "Sadržaj", required=False),
                  F("requires_lesson_no", "integer", "Lekcija na koju se oslanja (redni broj)", required=False)],
                 _post_material),
        FormSpec("post_grade", "Unos ocene", "Nastavnik ocenjuje predat zadatak studenta.",
                 "/teach/{course_id}/grades/new",
                 [F("course_id", "integer", "ID kursa"), F("assignment_id", "integer", "ID zadatka"),
                  F("student_id", "integer", "ID studenta"), F("value", "integer", "Ocena (poeni)")],
                 _post_grade),
        FormSpec("register_exam", "Prijava ispita", "Prijavljuje ispit u roku koji je otvoren.",
                 "/courses/{course_id}/exams/{exam_id}",
                 [F("exam_id", "integer", "ID ispita")], _register_exam),
        FormSpec("cancel_exam_registration", "Odjava ispita", "Odjavljuje prijavljen ispit dok je prijava otvorena.",
                 "/courses/{course_id}/exams/{exam_id}",
                 [F("exam_id", "integer", "ID ispita")], _cancel_exam_registration),
        FormSpec("view_exam_result", "Rezultat ispita", "Prikazuje ocenu sa ispita.",
                 "/courses/{course_id}/exams/{exam_id}/result",
                 [F("exam_id", "integer", "ID ispita")], _view_exam_result),
        FormSpec("schedule_exam", "Zakazivanje ispita", "Nastavnik zakazuje ispit kursa u ispitnom roku.",
                 "/teach/{course_id}/exams/new",
                 [F("course_id", "integer", "ID kursa"), F("period_id", "integer", "ID ispitnog roka"),
                  F("exam_at", "datetime", "Datum i vreme ispita")], _schedule_exam),
        FormSpec("post_exam_result", "Unos ocene sa ispita", "Nastavnik unosi konačnu ocenu prijavljenom studentu.",
                 "/teach/{course_id}/exam-results/new",
                 [F("course_id", "integer", "ID kursa"), F("exam_id", "integer", "ID ispita"),
                  F("student_id", "integer", "ID studenta"), F("grade", "integer", "Ocena (5-10)")],
                 _post_exam_result),
    ]
}

# Every activity in the process model needs a form and the other way round.
_out_of_sync = set(MODEL["activities"]) ^ set(FORMS)
if _out_of_sync:
    raise RuntimeError(f"Forms and process model are out of sync: {sorted(_out_of_sync)}")


class FormError(Exception):
    """An action that could not run: HTTP status, code, and extra data for the message."""

    def __init__(self, status: int, code: str, **extra):
        self.status, self.code, self.extra = status, code, extra

    def detail(self) -> dict:
        return {"code": self.code, **self.extra}


def _coerce(spec: FormSpec, params: dict) -> dict:
    out = {}
    for f in spec.fields:
        if f.name not in params or params[f.name] is None:
            if f.required:
                raise FormError(422, Code.MISSING_FIELD, field=f.name)
            continue
        v = params[f.name]
        try:
            if f.type == "integer":
                out[f.name] = int(v)
            elif f.type == "datetime":
                out[f.name] = datetime.fromisoformat(str(v)).replace(tzinfo=None)
            else:
                out[f.name] = str(v)
        except (TypeError, ValueError):
            raise FormError(422, Code.INVALID_FIELD_TYPE, field=f.name, type=f.type)
    return out


def check_form(db: Session, user, name: str, params: dict) -> dict:
    """Everything execute_form checks, without doing anything. Returns the typed parameters.
    The agent uses it to know at once whether an action it proposes would be allowed."""
    spec = FORMS.get(name)
    if spec is None:
        raise FormError(404, Code.UNKNOWN_FORM)
    if spec.role != user.role:
        raise FormError(403, Code.FORM_NOT_FOR_ROLE)
    p = _coerce(spec, params)
    ok, code = check_allowed(db, name, user, p)
    if not ok:
        raise FormError(409, code)
    return p


def execute_form(db: Session, user, name: str, params: dict, actor: str = "user") -> dict:
    """The single entry point for executing an action: validation -> process preconditions ->
    handler -> event log entry. Used by both the UI (actor=user) and the agent (actor=agent)."""
    p = check_form(db, user, name, params)
    out = FORMS[name].handler(db, user, p)
    db.add(Event(user_id=user.id, actor=actor, activity=name, course_id=out["course_id"],
                 object_type=out["object_type"], object_id=out["object_id"], ts=utcnow(),
                 payload={k: v.isoformat() if isinstance(v, datetime) else v
                          for k, v in p.items() if k != "text"}))
    db.commit()
    return out["result"]
