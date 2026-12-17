import secrets

from fastapi import Depends, FastAPI, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import agent_routes
from .codes import MESSAGES, Code, check_messages
from .db import Base, engine, get_db, utcnow
from .forms import FORMS, FormError, execute_form
from .models import Session as LoginSession
from .models import (
    Announcement,
    Assignment,
    Course,
    Enrollment,
    Event,
    Exam,
    ExamPeriod,
    ExamRegistration,
    ExamResult,
    Grade,
    Material,
    User,
)
from .process_model import MODEL, build_state
from .recommendation import baseline, for_course, for_user
from agent.agent import live_recommender
from agent.llm import from_env
from semantic.context import course_context
from semantic.events import events_graph, xapi_statements

Base.metadata.create_all(engine)
check_messages(MODEL)

app = FastAPI(title="Agentski LMS")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# Declared as a security scheme so /docs shows the Authorize button.
bearer = HTTPBearer(auto_error=False)

_agent = None


def active_recommender():
    """The LLM agent over the knowledge graph when backend/.env sets LLM_PROVIDER, else the rule.
    The agent never makes a request wait for the model (see LiveAgent) and falls back to the
    rule by itself if the model fails."""
    global _agent
    if _agent is None:
        llm = from_env()
        _agent = live_recommender(llm, "graph") if llm else baseline
    return _agent


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    token = creds.credentials if creds else ""
    user = db.execute(select(User).join(LoginSession, LoginSession.user_id == User.id)
                      .where(LoginSession.token == token)).scalar_one_or_none() if token else None
    if user is None:
        raise HTTPException(401, {"code": Code.NOT_AUTHENTICATED})
    return user

class LoginIn(BaseModel):
    email: str
    password: str


@app.post("/api/login")
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.execute(select(User).where(User.email == body.email)).scalar_one_or_none()
    if user is None or user.password != body.password:
        raise HTTPException(401, {"code": Code.INVALID_CREDENTIALS})
    token = secrets.token_hex(16)
    db.add(LoginSession(token=token, user_id=user.id))
    db.commit()
    return {"token": token, "user": {"id": user.id, "name": user.name, "role": user.role}}


@app.get("/api/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "role": user.role, "email": user.email}


@app.get("/api/courses")
def courses(user: User = Depends(current_user), db: Session = Depends(get_db)):
    enrolled = set(db.execute(select(Enrollment.course_id).where(Enrollment.user_id == user.id)).scalars())
    return [
        {"id": c.id, "title": c.title, "enrolled": c.id in enrolled}
        for c in db.execute(select(Course).order_by(Course.id)).scalars()
    ]


@app.get("/api/courses/{course_id}")
def course_detail(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    c = db.get(Course, course_id)
    if c is None:
        raise HTTPException(404, {"code": Code.COURSE_NOT_FOUND})
    st = build_state(db, user.id, course_id)
    out = {"id": c.id, "title": c.title, "enrolled": st.enrolled}
    if st.enrolled or user.id == c.teacher_id:
        out["announcements"] = [
            {"id": a.id, "title": a.title, "posted_at": a.posted_at.isoformat()}
            for a in db.execute(select(Announcement).where(Announcement.course_id == c.id)
                                .order_by(Announcement.posted_at)).scalars()
        ]
        out["materials"] = [
            {"id": m.id, "lesson_no": m.lesson_no, "title": m.title}
            for m in db.execute(select(Material).where(Material.course_id == c.id)
                                .order_by(Material.lesson_no)).scalars()
        ]
        out["assignments"] = [
            {"id": a.id, "title": a.title, "description": a.description,
             "due_at": a.due_at.isoformat()}
            for a in db.execute(select(Assignment).where(Assignment.course_id == c.id)
                                .order_by(Assignment.due_at)).scalars()
        ]
        out["grades"] = [
            {"assignment_id": g.assignment_id, "value": g.value}
            for g in db.execute(select(Grade).where(Grade.user_id == user.id)).scalars()
        ]
        registered = set(db.execute(
            select(ExamRegistration.exam_id).where(ExamRegistration.user_id == user.id)).scalars())
        results = {r.exam_id: r.grade for r in db.execute(
            select(ExamResult).where(ExamResult.user_id == user.id)).scalars()}
        out["exams"] = [
            {"id": e.id, "period": p.code, "period_name": p.name, "exam_at": e.exam_at.isoformat(),
             "registration_opens": p.registration_opens.isoformat(),
             "registration_closes": p.registration_closes.isoformat(),
             "registered": e.id in registered, "grade": results.get(e.id)}
            for e, p in db.execute(
                select(Exam, ExamPeriod).join(ExamPeriod, ExamPeriod.id == Exam.period_id)
                .where(Exam.course_id == c.id).order_by(Exam.exam_at)).all()
        ]
        out["passed"], out["final_grade"] = st.passed, st.final_grade
    return out


@app.get("/api/exam-periods")
def exam_periods(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Exam periods with their registration windows (the faculty calendar)."""
    now = utcnow()
    return [
        {"id": p.id, "code": p.code, "name": p.name,
         "registration_opens": p.registration_opens.isoformat(),
         "registration_closes": p.registration_closes.isoformat(),
         "registration_open": p.registration_opens <= now < p.registration_closes}
        for p in db.execute(select(ExamPeriod).order_by(ExamPeriod.registration_opens)).scalars()
    ]


@app.get("/api/forms")
def list_forms(user: User = Depends(current_user)):
    """Machine-readable description of all forms available to the user's role (source for MCP tools)."""
    return [f.describe() for f in FORMS.values() if f.role == user.role]


@app.get("/api/process")
def process_model():
    """The process model as JSON, for the agent and for anyone inspecting the system."""
    return MODEL


@app.get("/api/messages")
def messages(lang: str = "sr"):
    """Code -> message for one language, so the front can show codes as text."""
    if lang not in MESSAGES:
        raise HTTPException(404, {"code": Code.LANGUAGE_NOT_SUPPORTED, "available": sorted(MESSAGES)})
    return MESSAGES[lang]


class FormIn(BaseModel):
    params: dict = {}
    actor: str = "user"  # "user" | "agent"
    pending_id: int | None = None  # set when this submission confirms an agent's proposal


@app.post("/api/forms/{name}")
def submit_form(name: str, body: FormIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if body.actor not in ("user", "agent"):
        raise HTTPException(422, {"code": Code.INVALID_ACTOR})
    pending = None
    if body.pending_id is not None:
        pending = agent_routes.confirm(db, user, body.pending_id, name, body.params)
    try:
        result = execute_form(db, user, name, body.params, actor=body.actor)
    except FormError as e:
        raise HTTPException(e.status, e.detail())
    if pending is not None:
        agent_routes.mark(db, pending, "confirmed")
    return {"ok": True, "result": result}


app.include_router(agent_routes.make_router(current_user))


@app.get("/api/courses/{course_id}/state")
def course_state(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    return build_state(db, user.id, course_id).to_dict()


@app.get("/api/courses/{course_id}/next")
def next_action(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """General recommendation for one course, from the agent if a model is configured."""
    if db.get(Course, course_id) is None:
        raise HTTPException(404, {"code": Code.COURSE_NOT_FOUND})
    return for_course(db, user.id, course_id, active_recommender())


@app.get("/api/courses/{course_id}/context")
def course_knowledge(course_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What the agent knows about the student in this course, read from the knowledge graph."""
    if db.get(Course, course_id) is None:
        raise HTTPException(404, {"code": Code.COURSE_NOT_FOUND})
    return course_context(db, user.id, course_id)


@app.get("/api/next")
def next_for_user(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """What to do next across all enrolled courses: the most important one first, then each course."""
    return for_user(db, user.id, active_recommender())


@app.get("/api/events/xapi")
def events_xapi(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The user's event log as xAPI statements."""
    return xapi_statements(db, user.id)


@app.get("/api/events/prov")
def events_prov(user: User = Depends(current_user), db: Session = Depends(get_db)):
    """The user's event log as RDF (PROV-O, linked to the process ontology), in Turtle."""
    return Response(events_graph(db, user.id).serialize(format="turtle"), media_type="text/turtle")


@app.get("/api/events")
def events(course_id: int | None = None, user: User = Depends(current_user), db: Session = Depends(get_db)):
    q = select(Event).where(Event.user_id == user.id).order_by(Event.ts, Event.id)
    if course_id is not None:
        q = q.where(Event.course_id == course_id)
    return [
        {"id": e.id, "actor": e.actor, "activity": e.activity, "course_id": e.course_id,
         "object_type": e.object_type, "object_id": e.object_id, "ts": e.ts.isoformat()}
        for e in db.execute(q).scalars()
    ]
