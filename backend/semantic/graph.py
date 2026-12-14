"""The knowledge graph the agent sees.

For one student in one course it joins:
- the core and process ontology (what activities exist and what they require)
- the course data: lessons, announcements, assignments, exams, grades, and the relations
  between them (a lesson builds on a lesson, an assignment needs a lesson)
- the student's history from the event log, as PROV-O
and then lets an OWL RL reasoner add what follows, e.g. that an assignment needing
lesson 5 also needs lesson 4 when lesson 5 builds on lesson 4.
"""
from functools import lru_cache

import owlrl
from rdflib import Graph, Literal, Namespace
from rdflib.namespace import RDF, RDFS, SKOS, XSD
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import (
    Announcement,
    Assignment,
    AssignmentLesson,
    Course,
    Enrollment,
    Exam,
    ExamPeriod,
    ExamRegistration,
    ExamResult,
    Grade,
    LessonPrerequisite,
    Material,
    User,
)

from .build import LMS, ONTOLOGY_DIR, OUTPUT
from .events import D, events_graph, object_iri, person_iri

SCHEMA = Namespace("https://schema.org/")


def _dt(value) -> Literal:
    return Literal(value.isoformat(timespec="seconds") + "Z", datatype=XSD.dateTime)


@lru_cache(maxsize=1)
def _core() -> Graph:
    return Graph().parse(ONTOLOGY_DIR / "lms-core.ttl")


@lru_cache(maxsize=1)
def _process() -> Graph:
    return Graph().parse(OUTPUT)


def course_data(db: Session, course_id: int, user_id: int) -> Graph:
    """What is in the course, and the student's enrollment, grades and registrations."""
    g = Graph()
    g.bind("d", D)
    g.bind("lms", LMS)
    course = db.get(Course, course_id)
    c = object_iri("course", course.id)
    g.add((c, RDF.type, LMS.Course))
    g.add((c, SCHEMA.name, Literal(course.title)))
    g.add((c, LMS.taughtBy, person_iri(course.teacher_id)))

    student = person_iri(user_id)
    g.add((student, RDF.type, LMS.Student))
    g.add((student, RDFS.label, Literal(db.get(User, user_id).name)))
    if db.execute(select(Enrollment.id).where(Enrollment.user_id == user_id,
                                              Enrollment.course_id == course_id)).first():
        g.add((student, LMS.enrolledIn, c))

    for a in db.execute(select(Announcement).where(Announcement.course_id == course_id)).scalars():
        n = object_iri("announcement", a.id)
        g.add((n, RDF.type, LMS.Announcement))
        g.add((n, LMS.inCourse, c))
        g.add((n, SCHEMA.name, Literal(a.title)))
        g.add((n, SCHEMA.text, Literal(a.body)))
        g.add((n, SCHEMA.datePublished, _dt(a.posted_at)))

    materials = list(db.execute(select(Material).where(Material.course_id == course_id)).scalars())
    for m in materials:
        n = object_iri("material", m.id)
        g.add((n, RDF.type, LMS.LearningMaterial))
        g.add((n, LMS.inCourse, c))
        g.add((n, SCHEMA.name, Literal(m.title)))
        g.add((n, LMS.lessonNumber, Literal(m.lesson_no)))
        g.add((n, SCHEMA.datePublished, _dt(m.posted_at)))
    ids = [m.id for m in materials]
    for p in db.execute(select(LessonPrerequisite).where(LessonPrerequisite.material_id.in_(ids))).scalars():
        g.add((object_iri("material", p.material_id), LMS.requiresLesson,
               object_iri("material", p.requires_material_id)))

    for a in db.execute(select(Assignment).where(Assignment.course_id == course_id)).scalars():
        n = object_iri("assignment", a.id)
        g.add((n, RDF.type, LMS.Assignment))
        g.add((n, LMS.inCourse, c))
        g.add((n, SCHEMA.name, Literal(a.title)))
        g.add((n, SCHEMA.description, Literal(a.description)))
        g.add((n, LMS.dueAt, _dt(a.due_at)))
        g.add((n, SCHEMA.datePublished, _dt(a.posted_at)))
        for link in db.execute(select(AssignmentLesson).where(AssignmentLesson.assignment_id == a.id)).scalars():
            g.add((n, LMS.needsLesson, object_iri("material", link.material_id)))
        for gr in db.execute(select(Grade).where(Grade.assignment_id == a.id, Grade.user_id == user_id)).scalars():
            node = D[f"grade/{gr.id}"]
            g.add((node, RDF.type, LMS.Grade))
            g.add((node, LMS.forAssignment, n))
            g.add((node, LMS.ofStudent, student))
            g.add((node, LMS.gradeValue, Literal(gr.value)))

    for e, p in db.execute(select(Exam, ExamPeriod).join(ExamPeriod, ExamPeriod.id == Exam.period_id)
                           .where(Exam.course_id == course_id)).all():
        n, period = object_iri("exam", e.id), D[f"period/{p.id}"]
        g.add((n, RDF.type, LMS.Exam))
        g.add((n, LMS.inCourse, c))
        g.add((n, LMS.inPeriod, period))
        g.add((n, SCHEMA.startDate, _dt(e.exam_at)))
        g.add((period, RDF.type, LMS.ExamPeriod))
        g.add((period, SCHEMA.name, Literal(p.name)))
        g.add((period, SKOS.notation, Literal(p.code)))
        g.add((period, LMS.registrationOpens, _dt(p.registration_opens)))
        g.add((period, LMS.registrationCloses, _dt(p.registration_closes)))
        if db.execute(select(ExamRegistration.id).where(ExamRegistration.exam_id == e.id,
                                                        ExamRegistration.user_id == user_id)).first():
            g.add((student, LMS.registeredFor, n))
        for r in db.execute(select(ExamResult).where(ExamResult.exam_id == e.id,
                                                     ExamResult.user_id == user_id)).scalars():
            node = D[f"exam-result/{r.id}"]
            g.add((node, RDF.type, LMS.ExamResult))
            g.add((node, LMS.forExam, n))
            g.add((node, LMS.ofStudent, student))
            g.add((node, LMS.gradeValue, Literal(r.grade)))
    return g


def knowledge_graph(db: Session, user_id: int, course_id: int, reason: bool = True) -> Graph:
    """Ontology + course data + the student's history, with what the reasoner infers."""
    data = course_data(db, course_id, user_id) + events_graph(db, user_id, course_id=course_id)
    if reason:
        # reason over the core vocabulary and the data; the process ontology is only looked up,
        # so it is added after, which keeps the closure small and fast
        g = _core() + data
        owlrl.DeductiveClosure(owlrl.OWLRL_Semantics).expand(g)
    else:
        g = _core() + data
    return g + _process()
