"""Loads one scenario into a fresh in-memory database.

Times in the scenario are relative, so they are placed around the current
time when loading. History is inserted directly with its own timestamps,
because forms always stamp events with the current time.
"""
from dataclasses import dataclass, field
from datetime import timedelta

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.db import Base, utcnow
from app.models import (
    Announcement,
    Assignment,
    AssignmentLesson,
    Course,
    Enrollment,
    Event,
    Exam,
    ExamPeriod,
    ExamRegistration,
    ExamResult,
    Grade,
    LessonPrerequisite,
    Material,
    Submission,
    User,
)
from app.process_model import MODEL

TABLES = {"material": Material, "announcement": Announcement, "assignment": Assignment}


@dataclass
class Loaded:
    db: Session
    student: User
    course_id: int
    ids: dict[str, int] = field(default_factory=dict)  # scenario key -> database id
    keys: dict[tuple[str, int], str] = field(default_factory=dict)  # (type, id) -> key

    def label_to_rec(self, label: dict) -> dict:
        """Turns a label like {"activity": "download_material", "object": "L4"}
        into the same shape a recommender returns."""
        if label["activity"] is None:
            return {"activity": None, "params": {}}
        obj_type = MODEL["activities"][label["activity"]]["object"]
        param = MODEL["objects"][obj_type]["param"]
        return {"activity": label["activity"], "params": {param: self.ids[label["object"]]}}

    def rec_to_label(self, rec: dict) -> dict:
        """The other direction, so a recommendation can be compared with a label."""
        act = rec.get("activity")
        if act is None:
            return {"activity": None, "object": None}
        spec = MODEL["activities"].get(act)
        if spec is None:
            return {"activity": act, "object": None}
        obj_type = spec["object"]
        obj_id = rec.get("params", {}).get(MODEL["objects"][obj_type]["param"])
        return {"activity": act, "object": self.keys.get((obj_type, obj_id))}


def load(scenario: dict) -> Loaded:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False},
                           poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine, expire_on_commit=False)()
    now = utcnow()

    def at(hours: float):
        return now + timedelta(hours=hours)

    teacher = User(name="Nastavnik", email="t@sc", password="x", role="teacher")
    student = User(name="Student", email="s@sc", password="x", role="student")
    db.add_all([teacher, student])
    db.flush()
    course = Course(title=scenario["course"]["title"], teacher_id=teacher.id)
    db.add(course)
    db.flush()

    ld = Loaded(db=db, student=student, course_id=course.id)
    ld.ids["course"] = course.id
    ld.keys[("course", course.id)] = "course"

    for it in scenario["items"]:
        if it["type"] == "material":
            row = Material(course_id=course.id, lesson_no=it["lesson_no"], title=it["title"],
                           content="", posted_at=at(it["posted_h"]))
        elif it["type"] == "announcement":
            row = Announcement(course_id=course.id, title=it["title"], body=it["body"],
                               posted_at=at(it["posted_h"]))
        elif it["type"] == "assignment":
            row = Assignment(course_id=course.id, title=it["title"], description=it["description"],
                             due_at=at(it["due_h"]), posted_at=at(it["posted_h"]))
        elif it["type"] == "period":
            row = ExamPeriod(code=it["code"], name=it["name"],
                             registration_opens=at(it["opens_h"]),
                             registration_closes=at(it["closes_h"]))
        elif it["type"] == "exam":
            row = Exam(course_id=course.id, period_id=ld.ids[it["period"]], exam_at=at(it["exam_h"]))
        else:
            continue  # grades and results come after the history, see below
        db.add(row)
        db.flush()
        ld.ids[it["key"]] = row.id
        ld.keys[(it["type"], row.id)] = it["key"]

    for h in scenario["history"]:
        act, key, ts = h["activity"], h["object"], at(h["at_h"])
        obj_type = MODEL["activities"][act]["object"]
        obj_id = ld.ids[key]
        if act == "enroll_course":
            db.add(Enrollment(user_id=student.id, course_id=course.id, created_at=ts))
        elif act == "submit_assignment":
            db.add(Submission(assignment_id=obj_id, user_id=student.id, text="", submitted_at=ts))
        elif act == "register_exam":
            db.add(ExamRegistration(exam_id=obj_id, user_id=student.id, created_at=ts))
        db.add(Event(user_id=student.id, actor="user", activity=act, course_id=course.id,
                     object_type=obj_type, object_id=obj_id, ts=ts))

    # relations between items, where a scenario gives them
    for it in scenario["items"]:
        for earlier in it.get("requires", []):
            db.add(LessonPrerequisite(material_id=ld.ids[it["key"]], requires_material_id=ld.ids[earlier]))
        for lesson in it.get("needs", []):
            db.add(AssignmentLesson(assignment_id=ld.ids[it["key"]], material_id=ld.ids[lesson]))

    for it in scenario["items"]:
        if it["type"] == "grade":
            db.add(Grade(assignment_id=ld.ids[it["assignment"]], user_id=student.id,
                         value=it["value"], posted_at=at(it["posted_h"])))
        elif it["type"] == "exam_result":
            db.add(ExamResult(exam_id=ld.ids[it["exam"]], user_id=student.id,
                              grade=it["grade"], posted_at=at(it["posted_h"])))

    db.commit()
    return ld
