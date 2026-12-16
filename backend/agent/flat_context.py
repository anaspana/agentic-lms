"""The ablation context: the same facts read straight from the database.

It has everything the knowledge graph context has about items and the student's history,
in the same shape, but none of what the semantic layer adds: no relations between items
(which lesson builds on which, which lessons an assignment needs), no inferences, and no
description of the process. Used only in the evaluation, to measure what the graph adds.
"""
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import (
    Announcement,
    Assignment,
    Enrollment,
    Event,
    Exam,
    ExamPeriod,
    ExamRegistration,
    ExamResult,
    Grade,
    Material,
)


def _z(ts):
    return ts.isoformat(timespec="seconds") + "Z" if ts else None


def _last(db, user_id, activity, object_id):
    return db.execute(select(func.max(Event.ts)).where(
        Event.user_id == user_id, Event.activity == activity, Event.object_id == object_id)).scalar()


def flat_context(db: Session, user_id: int, course_id: int) -> dict:
    ctx = {"enrolled": db.execute(select(Enrollment.id).where(
        Enrollment.user_id == user_id, Enrollment.course_id == course_id)).first() is not None}
    ctx["announcements"] = [
        {"ref": f"announcement/{a.id}", "title": a.title, "text": a.body, "posted_at": _z(a.posted_at),
         "read_at": _z(_last(db, user_id, "read_announcement", a.id))}
        for a in db.execute(select(Announcement).where(Announcement.course_id == course_id)
                            .order_by(Announcement.posted_at)).scalars()
    ]
    ctx["materials"] = [
        {"ref": f"material/{m.id}", "lesson": m.lesson_no, "title": m.title, "posted_at": _z(m.posted_at),
         "downloaded_at": _z(_last(db, user_id, "download_material", m.id))}
        for m in db.execute(select(Material).where(Material.course_id == course_id)
                            .order_by(Material.lesson_no)).scalars()
    ]
    ctx["assignments"] = []
    for a in db.execute(select(Assignment).where(Assignment.course_id == course_id)
                        .order_by(Assignment.due_at)).scalars():
        grade = db.execute(select(Grade.value).where(Grade.assignment_id == a.id, Grade.user_id == user_id)).scalar()
        ctx["assignments"].append({
            "ref": f"assignment/{a.id}", "title": a.title, "description": a.description, "due_at": _z(a.due_at),
            "submitted": _last(db, user_id, "submit_assignment", a.id) is not None,
            "grade": grade, "grade_seen": _last(db, user_id, "view_grade", a.id) is not None,
        })
    ctx["exams"] = []
    for e, p in db.execute(select(Exam, ExamPeriod).join(ExamPeriod, ExamPeriod.id == Exam.period_id)
                           .where(Exam.course_id == course_id).order_by(ExamPeriod.registration_closes)).all():
        result = db.execute(select(ExamResult.grade).where(ExamResult.exam_id == e.id,
                                                           ExamResult.user_id == user_id)).scalar()
        ctx["exams"].append({
            "ref": f"exam/{e.id}", "period": p.code, "period_name": p.name,
            "registration_opens": _z(p.registration_opens), "registration_closes": _z(p.registration_closes),
            "exam_at": _z(e.exam_at),
            "registered": db.execute(select(ExamRegistration.id).where(
                ExamRegistration.exam_id == e.id, ExamRegistration.user_id == user_id)).first() is not None,
            "result": result, "result_seen": _last(db, user_id, "view_exam_result", e.id) is not None,
        })
    return ctx
