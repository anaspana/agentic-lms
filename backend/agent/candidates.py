"""Actions the agent may choose from.

Every activity a recommendation rule can recommend, on every object of the course, kept
only if the process model allows it right now. The agent picks one of these or none, so it
can never recommend something the process forbids, whatever the model says.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Course, User
from app.process_model import MODEL, OBJECT_MODELS, check_allowed

RECOMMENDABLE = [r["activity"] for r in MODEL["recommendation"]]


def candidates(db: Session, user_id: int, course_id: int, model: dict = MODEL) -> list[dict]:
    user = db.get(User, user_id)
    out = []
    for activity in dict.fromkeys(RECOMMENDABLE):
        obj_type = model["activities"][activity]["object"]
        param = model["objects"][obj_type]["param"]
        if obj_type == "course":
            ids = [course_id]
        else:
            cls = OBJECT_MODELS[obj_type]
            ids = list(db.execute(select(cls.id).where(cls.course_id == course_id).order_by(cls.id)).scalars())
        for obj_id in ids:
            ok, _ = check_allowed(db, activity, user, {param: obj_id}, model)
            if ok:
                out.append({"id": f"{activity}:{obj_type}/{obj_id}", "activity": activity,
                            "object": f"{obj_type}/{obj_id}", "params": {param: obj_id}})
    return out


def course_title(db: Session, course_id: int) -> str:
    return db.get(Course, course_id).title
