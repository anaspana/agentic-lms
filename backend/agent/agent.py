"""The LLM agent that picks the next step for a student.

It gets:
- the candidates: actions the process model allows now (it can only pick one of them, or none)
- the context: what is in the course and what the student has done
- in the full system, the context comes from the knowledge graph (relations and inferences
  included) together with the process description from the ontology

The guidelines in the system prompt are the same in every variant, so an evaluation that
changes only the context measures only what the context adds.

If the model fails or answers with something that is not a candidate, the baseline rule
answers instead and the result says so (source: "fallback").
"""
import json
import re
import threading
from datetime import datetime
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy.orm import Session

from app.db import utcnow
from app.process_model import MODEL, build_state, recommend_next
from semantic.context import graph_context, process_rules
from semantic.graph import knowledge_graph

from .candidates import candidates, course_title
from .flat_context import flat_context
from .llm import LLMError

SYSTEM = """You recommend the single next action for a student in a learning management system.

You get the course content and the student's history, and a list of candidates: the actions the
system allows right now. Every time is given relative to now ("3 days ago", "in 5 hours"). Choose exactly one candidate id, or "none" when the
student has nothing to do.

Guidelines:
- Read every announcement text and assignment description; they can change what matters.
- Something with a deadline in the next 24 hours comes before things without one, unless an
  unread announcement may change how it has to be done.
- A lesson an assignment needs, or a lesson another lesson builds on, comes before the work that
  depends on it.
- Do not repeat something already done, unless a text gives a reason (for example a corrected file).
- Otherwise prefer the oldest unread announcement, then the lowest lesson not downloaded, then the
  nearest deadline.

Answer with JSON only: {"choice": "<candidate id or none>", "explanation": "<one or two sentences in Serbian, addressed to the student>"}"""

SCHEMA = {
    "type": "object",
    "properties": {"choice": {"type": "string"}, "explanation": {"type": "string"}},
    "required": ["choice", "explanation"],
}

REASONS = {r["activity"]: r["reason"] for r in MODEL["recommendation"]}
VARIANTS = ("graph", "flat")


ISO_TIME = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(:\d{2}(\.\d+)?)?Z?$")


def relative(ts: str, now: datetime) -> str:
    """'2026-12-24T04:18:46Z' -> 'in 7 days'. Hours under two days, days beyond.

    Rounded on purpose: the prompt then stays the same until something really changes,
    so the cached answer is reused (an absolute time made every request a new prompt),
    and a small model does not have to do date arithmetic.
    """
    hours = (datetime.fromisoformat(ts.rstrip("Z")) - now).total_seconds() / 3600
    if abs(hours) < 48:
        n, unit = round(abs(hours)), "hour"
    else:
        n, unit = round(abs(hours) / 24), "day"
    if n == 0:
        return "now"
    text = f"{n} {unit}{'s' if n != 1 else ''}"
    return f"in {text}" if hours > 0 else f"{text} ago"


def _relative_times(value, now: datetime):
    if isinstance(value, dict):
        return {k: _relative_times(v, now) for k, v in value.items()}
    if isinstance(value, list):
        return [_relative_times(v, now) for v in value]
    if isinstance(value, str) and ISO_TIME.match(value):
        return relative(value, now)
    return value


def build_prompt(db: Session, user_id: int, course_id: int, variant: str, cands: list[dict]) -> str:
    if variant == "graph":
        g = knowledge_graph(db, user_id, course_id)
        context = graph_context(g, user_id, course_id)
        process = process_rules(g)
    elif variant == "flat":
        context, process = flat_context(db, user_id, course_id), None
    else:
        raise ValueError(f"unknown variant '{variant}'")
    body = {
        "course": course_title(db, course_id),
        "student": _relative_times(context, utcnow()),
        "candidates": [{"id": c["id"]} for c in cands],
    }
    if process is not None:
        body["process"] = process
    # compact JSON: the same content in fewer tokens, which matters most for a model on a CPU
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


def _fallback(db, user_id, course_id, why: str) -> dict:
    rec = recommend_next(build_state(db, user_id, course_id))
    return {**rec, "explanation": None, "source": "fallback", "fallback_reason": why}


def _idle(explanation=None) -> dict:
    return {"activity": None, "params": {}, "reason": MODEL["idle_reason"],
            "explanation": explanation, "source": "agent"}


def _interpret(db, user_id, course_id, cands, raw: str) -> dict:
    """Turns the model's JSON answer into a recommendation, or falls back to the rule."""
    try:
        answer = json.loads(raw)
        choice = str(answer["choice"]).strip()
        explanation = str(answer.get("explanation") or "").strip() or None
    except (ValueError, KeyError, TypeError):
        return _fallback(db, user_id, course_id, "INVALID_ANSWER")
    if choice.lower() == "none":
        return _idle(explanation)
    picked = next((c for c in cands if c["id"] == choice), None)
    if picked is None:
        return _fallback(db, user_id, course_id, "NOT_A_CANDIDATE")
    return {"activity": picked["activity"], "params": picked["params"],
            "reason": REASONS[picked["activity"]], "explanation": explanation, "source": "agent"}


def recommend(db: Session, user_id: int, course_id: int, llm, variant: str = "graph", sample: int = 0) -> dict:
    """{activity, params, reason, explanation, source} for one student in one course."""
    cands = candidates(db, user_id, course_id)
    if not cands:
        return _idle()
    prompt = build_prompt(db, user_id, course_id, variant, cands)
    try:
        raw = llm.complete(SYSTEM, prompt, SCHEMA, sample)
    except LLMError as e:
        return _fallback(db, user_id, course_id, str(e))
    return _interpret(db, user_id, course_id, cands, raw)


def recommender(llm, variant: str = "graph", sample: int = 0):
    """A recommender function (db, user_id, course_id) -> rec, for the evaluation.
    It waits for the model, which is what an evaluation needs."""
    def run(db, user_id, course_id):
        return recommend(db, user_id, course_id, llm, variant, sample)
    run.__name__ = f"agent_{variant}"
    return run


class LiveAgent:
    """The agent as the app uses it: it never makes a page wait for the model.

    If the model has already answered for this exact situation (same course content, same
    history, same candidates), the answer comes from the cache at once. If not, the rule's
    recommendation is returned right away, marked agent_pending, and the model is asked in
    a background thread; the front asks again a little later and then gets the agent's answer.

    One worker thread, because a local model answers one request at a time anyway, and the
    same prompt is never queued twice.
    """

    def __init__(self, llm, variant: str = "graph"):
        self.llm, self.variant = llm, variant
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="agent")
        self.lock = threading.Lock()
        self.queued: set[str] = set()
        self.failed: dict[str, str] = {}  # key -> error code, so a dead model is not asked on every refresh
        self.__name__ = f"live_agent_{variant}"

    def _ask(self, key: str, prompt: str):
        try:
            self.llm.complete(SYSTEM, prompt, SCHEMA)
        except LLMError as e:
            with self.lock:
                self.failed[key] = str(e)
        except Exception:  # noqa: BLE001 - a background thread must not die silently
            with self.lock:
                self.failed[key] = "LLM_ERROR"
        finally:
            with self.lock:
                self.queued.discard(key)

    def __call__(self, db, user_id, course_id) -> dict:
        cands = candidates(db, user_id, course_id)
        if not cands:
            return _idle()
        prompt = build_prompt(db, user_id, course_id, self.variant, cands)
        raw = self.llm.lookup(SYSTEM, prompt, SCHEMA)
        if raw is not None:
            return _interpret(db, user_id, course_id, cands, raw)
        key = self.llm.key(SYSTEM, prompt, SCHEMA)
        with self.lock:
            if key in self.failed:
                return _fallback(db, user_id, course_id, self.failed.pop(key))
            if key not in self.queued:
                self.queued.add(key)
                self.pool.submit(self._ask, key, prompt)
        rec = recommend_next(build_state(db, user_id, course_id))
        return {**rec, "explanation": None, "source": "rule", "agent_pending": True}


def live_recommender(llm, variant: str = "graph"):
    """For the API: LiveAgent when the model is cached (it always is from from_env),
    otherwise the plain agent that waits for the answer."""
    return LiveAgent(llm, variant) if hasattr(llm, "lookup") else recommender(llm, variant)
