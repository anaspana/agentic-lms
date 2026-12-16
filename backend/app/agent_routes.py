"""How an agent acts in the LMS on a user's behalf.

An agent outside the app (an MCP client) or inside it ("tell the agent what you want")
proposes actions here, never by calling forms directly:

- an action that only reads (open an announcement, download a lesson, view a grade) runs at
  once, as the agent, and is logged with actor "agent"
- an action that changes data becomes a pending proposal. It runs only when the user confirms
  it in the app, where the automator opens the page and fills the form in front of them.

Either way the process rules are checked first, so a proposal that is not allowed is refused
with the same code a user would get.
"""
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from .codes import Code
from .db import get_db, utcnow
from .forms import FORMS, FormError, check_form, execute_form
from .models import Course, PendingAction, User
from .process_model import course_of
from .recommendation import describe

router = APIRouter(prefix="/api/agent")
SOURCES = ("mcp", "ask")


class ActionIn(BaseModel):
    activity: str
    params: dict = {}
    explanation: str | None = None
    source: str = "mcp"


def pending_view(db: Session, p: PendingAction) -> dict:
    """A pending proposal in the same shape as a recommendation, so the automator can carry it out."""
    rec = {"activity": p.activity, "params": p.params, "reason": Code.AGENT_PROPOSAL,
           "explanation": p.explanation, "source": p.source}
    return {**describe(db, rec, db.get(Course, p.course_id)), "pending_id": p.id,
            "created_at": p.created_at.isoformat(timespec="seconds") + "Z"}


def propose(db: Session, user: User, body: ActionIn) -> dict:
    if body.source not in SOURCES:
        raise HTTPException(422, {"code": Code.INVALID_ACTOR})
    try:
        params = check_form(db, user, body.activity, body.params)
    except FormError as e:
        raise HTTPException(e.status, e.detail())
    if not FORMS[body.activity].mutating:
        result = execute_form(db, user, body.activity, params, actor="agent")
        return {"status": "done", "result": result}
    pending = PendingAction(user_id=user.id, course_id=course_of(db, user, body.activity, params),
                            activity=body.activity, params=params, explanation=body.explanation,
                            source=body.source)
    db.add(pending)
    db.commit()
    return {"status": "pending", "pending": pending_view(db, pending)}


def _pending(db: Session, user: User, pending_id: int) -> PendingAction:
    p = db.get(PendingAction, pending_id)
    if p is None or p.user_id != user.id or p.status != "pending":
        raise HTTPException(404, {"code": Code.PENDING_NOT_FOUND})
    return p


def confirm(db: Session, user: User, pending_id: int, activity: str, params: dict) -> PendingAction:
    """Called when the confirmed form is submitted: it must be the proposed action, unchanged."""
    p = _pending(db, user, pending_id)
    if p.activity != activity or any(params.get(k) != v for k, v in p.params.items()):
        raise HTTPException(409, {"code": Code.PENDING_NOT_FOUND})
    return p


def mark(db: Session, p: PendingAction, status: str) -> None:
    p.status, p.decided_at = status, utcnow()
    db.commit()


def make_router(current_user):
    @router.post("/actions")
    def agent_action(body: ActionIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
        """The agent asks to do something for the user."""
        return propose(db, user, body)

    @router.get("/pending")
    def pending_list(user: User = Depends(current_user), db: Session = Depends(get_db)):
        """Proposals waiting for the user's confirmation, oldest first."""
        rows = db.execute(select(PendingAction).where(PendingAction.user_id == user.id,
                                                      PendingAction.status == "pending")
                          .order_by(PendingAction.created_at, PendingAction.id)).scalars()
        return [pending_view(db, p) for p in rows]

    @router.post("/pending/{pending_id}/cancel")
    def pending_cancel(pending_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
        mark(db, _pending(db, user, pending_id), "cancelled")
        return {"ok": True}

    return router
