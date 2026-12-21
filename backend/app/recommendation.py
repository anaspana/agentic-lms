"""What the front receives as a recommendation.

A recommender (the baseline rule now, the agent later) picks an activity and an
object. This module turns that into a general recommendation:

- intent: what to do, e.g. register_exam
- reason: why, as a code
- about: the object described without its id (the January period, lesson 4)
- target: the exact form parameters, when they are known
- route / list_route: the object's own page, and the page that lists such objects

An automator with the exact target can go straight to the form. One that only
has `about` can open `list_route` and find the object there, so a
recommendation does not have to be exact to be carried out.
"""
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from .forms import FORMS
from .models import Course, Enrollment
from .process_model import MODEL, OBJECT_MODELS, build_state, read_path, recommend_next


def _iso(v):
    return v.isoformat() if isinstance(v, datetime) else v


def baseline(db: Session, user_id: int, course_id: int) -> dict:
    return recommend_next(build_state(db, user_id, course_id))


def describe(db: Session, rec: dict, course: Course, model: dict = MODEL) -> dict:
    """Turns {activity, params, reason} into a general recommendation for one course."""
    out = {"course_id": course.id, "course_title": course.title,
           "intent": rec["activity"], "reason": rec["reason"],
           "explanation": rec.get("explanation"), "source": rec.get("source", "rule"),
           "agent_pending": rec.get("agent_pending", False)}
    if rec["activity"] is None:
        return {**out, "mutating": False, "about": None, "target": {}, "route": None,
                "list_route": None, "deadline": None}

    obj_type = model["activities"][rec["activity"]]["object"]
    spec = model["objects"][obj_type]
    obj = db.get(OBJECT_MODELS[obj_type], rec["params"][spec["param"]])
    about = {"object": obj_type}
    for path in spec.get("describe", []):
        about[path.replace(".", "_")] = _iso(read_path(obj, path))
    page_vars = {"course_id": course.id, **rec["params"]}
    form = FORMS[rec["activity"]]
    return {
        **out,
        "mutating": form.mutating,
        "about": about,
        "target": dict(rec["params"]),
        "route": form.route.format(**page_vars),
        "list_route": spec["list_page"].format(**page_vars),
        "deadline": _iso(read_path(obj, spec["deadline"])) if spec.get("deadline") else None,
    }


def for_course(db: Session, user_id: int, course_id: int, recommender=baseline) -> dict:
    return describe(db, recommender(db, user_id, course_id), db.get(Course, course_id))


def _priority(rec: dict, model: dict = MODEL) -> tuple:
    """Lower is more important: rule order from the model, then the nearest deadline."""
    order = [r["activity"] for r in model["recommendation"]]
    rank = order.index(rec["intent"]) if rec["intent"] in order else len(order)
    return (rank, rec["deadline"] or "9999")


def for_user(db: Session, user_id: int, recommender=baseline) -> dict:
    """One recommendation across all the student's courses, plus each course's own."""
    course_ids = db.execute(
        select(Enrollment.course_id).where(Enrollment.user_id == user_id).order_by(Enrollment.course_id)
    ).scalars()
    per_course = [for_course(db, user_id, cid, recommender) for cid in course_ids]
    active = sorted((r for r in per_course if r["intent"]), key=_priority)
    top = active[0] if active else {
        "course_id": None, "course_title": None, "intent": None, "reason": MODEL["idle_reason"],
        "explanation": None, "source": "rule", "agent_pending": False,
        "mutating": False, "about": None, "target": {}, "route": None, "list_route": None,
        "deadline": None,
    }
    return {"top": top, "per_course": per_course,
            "agent_pending": any(r["agent_pending"] for r in per_course)}
