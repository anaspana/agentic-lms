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

from sqlalchemy.orm import Session

from app.db import utcnow
from app.process_model import MODEL, build_state, recommend_next
from semantic.context import graph_context, process_rules
from semantic.graph import knowledge_graph

from .candidates import candidates, course_title
from .flat_context import flat_context
from .llm import LLMError

SYSTEM = """You recommend the single next action for a student in a learning management system.

You get the current time, the course content and the student's history, and a list of candidates:
the actions the system allows right now. Choose exactly one candidate id, or "none" when the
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
        "now": utcnow().isoformat(timespec="seconds") + "Z",
        "course": course_title(db, course_id),
        "student": context,
        "candidates": [{"id": c["id"]} for c in cands],
    }
    if process is not None:
        body["process"] = process
    # compact JSON: the same content in fewer tokens, which matters most for a model on a CPU
    return json.dumps(body, ensure_ascii=False, separators=(",", ":"))


def _fallback(db, user_id, course_id, why: str) -> dict:
    rec = recommend_next(build_state(db, user_id, course_id))
    return {**rec, "explanation": None, "source": "fallback", "fallback_reason": why}


def recommend(db: Session, user_id: int, course_id: int, llm, variant: str = "graph", sample: int = 0) -> dict:
    """{activity, params, reason, explanation, source} for one student in one course."""
    cands = candidates(db, user_id, course_id)
    if not cands:
        return {"activity": None, "params": {}, "reason": MODEL["idle_reason"],
                "explanation": None, "source": "agent"}
    prompt = build_prompt(db, user_id, course_id, variant, cands)
    try:
        raw = llm.complete(SYSTEM, prompt, SCHEMA, sample)
    except LLMError as e:
        return _fallback(db, user_id, course_id, str(e))
    try:
        answer = json.loads(raw)
        choice = str(answer["choice"]).strip()
        explanation = str(answer.get("explanation") or "").strip() or None
    except (ValueError, KeyError, TypeError):
        return _fallback(db, user_id, course_id, "INVALID_ANSWER")
    if choice.lower() == "none":
        return {"activity": None, "params": {}, "reason": MODEL["idle_reason"],
                "explanation": explanation, "source": "agent"}
    picked = next((c for c in cands if c["id"] == choice), None)
    if picked is None:
        return _fallback(db, user_id, course_id, "NOT_A_CANDIDATE")
    return {"activity": picked["activity"], "params": picked["params"],
            "reason": REASONS[picked["activity"]], "explanation": explanation, "source": "agent"}


def recommender(llm, variant: str = "graph", sample: int = 0):
    """A recommender function (db, user_id, course_id) -> rec, for the API and the evaluation."""
    def run(db, user_id, course_id):
        return recommend(db, user_id, course_id, llm, variant, sample)
    run.__name__ = f"agent_{variant}"
    return run
