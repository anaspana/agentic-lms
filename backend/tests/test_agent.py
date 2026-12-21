import json

import httpx
import pytest
from fastapi.testclient import TestClient

import app.main as main
from agent.agent import SCHEMA, SYSTEM, build_prompt, recommend, recommender
from agent.candidates import candidates
from agent.llm import AnthropicLLM, CachedLLM, GeminiLLM, LLMError, OllamaLLM
from app.db import SessionLocal
from app.seed import seed
from evaluation.generate import DATA_DIR
from evaluation.run import run, summarize

ANA = 2
client = TestClient(main.app)


class ScriptedLLM:
    """Answers with whatever `answer(prompt)` returns; counts calls."""

    name, model = "scripted", "test"

    def __init__(self, answer):
        self.answer, self.calls, self.prompts = answer, 0, []

    def complete(self, system, user, schema, sample=0):
        self.calls += 1
        self.prompts.append(user)
        out = self.answer(json.loads(user))
        if isinstance(out, Exception):
            raise out
        return out if isinstance(out, str) else json.dumps(out)


def pick(choice, explanation="Zato."):
    return lambda prompt: {"choice": choice, "explanation": explanation}


@pytest.fixture()
def db():
    seed()
    h = {"Authorization": "Bearer " + client.post(
        "/api/login", json={"email": "ana@lms.test", "password": "test"}).json()["token"]}
    client.post("/api/forms/enroll_course", headers=h, json={"params": {"course_id": 1}})
    s = SessionLocal()
    yield s
    s.close()


# ---- what the agent is given ----

def test_candidates_are_only_allowed_actions(db):
    ids = [c["id"] for c in candidates(db, ANA, 1)]
    assert "read_announcement:announcement/1" in ids
    assert "submit_assignment:assignment/1" in ids
    # registration needs the assignment submitted first, so it is not offered
    assert not any(i.startswith("register_exam") for i in ids)
    assert not any(i.startswith("enroll_course") for i in ids)


def test_graph_prompt_has_relations_and_process_flat_does_not(db):
    cands = candidates(db, ANA, 1)
    graph = json.loads(build_prompt(db, ANA, 1, "graph", cands))
    flat = json.loads(build_prompt(db, ANA, 1, "flat", cands))
    assert graph["student"]["assignments"][0]["needs_lessons"] == [1, 2, 3]  # inferred
    assert graph["process"][0]["activity"] == "enroll_course"
    assert "needs_lessons" not in flat["student"]["assignments"][0]
    assert "builds_on_lessons" not in flat["student"]["materials"][0]
    assert "process" not in flat
    # otherwise the two contexts say the same about the student
    strip = lambda ctx: {k: [{f: v for f, v in x.items() if f not in ("needs_lessons", "builds_on_lessons")}  # noqa
                             for x in ctx[k]] if isinstance(ctx[k], list) else ctx[k] for k in ctx}
    assert strip(graph["student"]) == strip(flat["student"])


# ---- what the agent does with the answer ----

def test_agent_returns_the_chosen_candidate(db):
    llm = ScriptedLLM(pick("download_material:material/2", "Lekcija 2 je sledeća."))
    rec = recommend(db, ANA, 1, llm)
    assert rec == {"activity": "download_material", "params": {"material_id": 2}, "reason": "NEW_MATERIAL",
                   "explanation": "Lekcija 2 je sledeća.", "source": "agent"}


def test_agent_may_say_nothing_to_do(db):
    rec = recommend(db, ANA, 1, ScriptedLLM(pick("none", "Sve je urađeno.")))
    assert rec["activity"] is None and rec["reason"] == "NOTHING_PENDING" and rec["source"] == "agent"


@pytest.mark.parametrize("answer,why", [
    (pick("post_grade:course/1"), "NOT_A_CANDIDATE"),       # not allowed for the student
    (pick("enroll_course:course/1"), "NOT_A_CANDIDATE"),    # already enrolled
    (lambda p: "ovo nije json", "INVALID_ANSWER"),
    (lambda p: {"explanation": "bez izbora"}, "INVALID_ANSWER"),
    (lambda p: LLMError("LLM_UNREACHABLE"), "LLM_UNREACHABLE"),
])
def test_agent_falls_back_to_the_rule(db, answer, why):
    rec = recommend(db, ANA, 1, ScriptedLLM(answer))
    assert rec["source"] == "fallback" and rec["fallback_reason"] == why
    assert rec["activity"] == "read_announcement"  # what the rule says


# ---- model access ----

def test_cache_answers_a_repeated_question(tmp_path):
    inner = ScriptedLLM(lambda p: {"choice": "none", "explanation": ""})
    llm = CachedLLM(inner, tmp_path / "cache.sqlite")
    prompt = json.dumps({"x": 1})
    assert llm.complete(SYSTEM, prompt, SCHEMA) == llm.complete(SYSTEM, prompt, SCHEMA)
    assert inner.calls == 1 and llm.hits == 1
    llm.complete(SYSTEM, prompt, SCHEMA, sample=1)  # a repeat is a new question
    assert inner.calls == 2
    again = CachedLLM(inner, tmp_path / "cache.sqlite")  # survives a restart
    again.complete(SYSTEM, prompt, SCHEMA)
    assert inner.calls == 2


def _client(check, reply, status=200):
    def handler(request):
        check(request, json.loads(request.content))
        return httpx.Response(status, json=reply)
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_ollama_request():
    def check(req, body):
        assert req.url.path == "/api/chat"
        assert body["format"] == SCHEMA and body["stream"] is False
        assert body["options"] == {"temperature": 0.0, "seed": 3}
        assert body["think"] is False
        assert body["messages"][0] == {"role": "system", "content": "S"}
    llm = OllamaLLM("gemma4:e4b", client=_client(check, {"message": {"content": '{"choice":"none"}'}}))
    assert llm.complete("S", "U", SCHEMA, sample=3) == '{"choice":"none"}'


def test_gemini_request_and_rate_limit():
    def check(req, body):
        assert req.url.path.endswith("/models/gemini-flash-latest:generateContent")
        assert req.headers["x-goog-api-key"] == "k"
        assert body["generationConfig"] == {"responseMimeType": "application/json"}
        assert "temperature" not in json.dumps(body)
    reply = {"candidates": [{"content": {"parts": [{"text": '{"choice":'}, {"text": '"none"}'}]}}]}
    assert GeminiLLM("gemini-flash-latest", "k", client=_client(check, reply)).complete("S", "U", SCHEMA) \
        == '{"choice":"none"}'
    limited = GeminiLLM("gemini-flash-latest", "k", client=_client(lambda r, b: None, {}, status=429))
    with pytest.raises(LLMError, match="LLM_RATE_LIMITED"):
        limited.complete("S", "U", SCHEMA)


def test_anthropic_request():
    def check(req, body):
        assert req.headers["x-api-key"] == "k" and req.headers["anthropic-version"] == "2023-06-01"
        assert body["system"] == "S" and body["messages"] == [{"role": "user", "content": "U"}]
    reply = {"content": [{"type": "text", "text": '{"choice":"none"}'}]}
    assert AnthropicLLM("claude-haiku-5-5", "k", client=_client(check, reply)).complete("S", "U", SCHEMA) \
        == '{"choice":"none"}'


# ---- in the app and in the evaluation ----

def test_api_uses_the_agent_when_a_model_is_configured(db, monkeypatch):
    llm = ScriptedLLM(pick("submit_assignment:assignment/1", "Rok je blizu."))
    monkeypatch.setattr(main, "_agent", recommender(llm, "graph"))
    h = {"Authorization": "Bearer " + client.post(
        "/api/login", json={"email": "ana@lms.test", "password": "test"}).json()["token"]}
    rec = client.get("/api/courses/1/next", headers=h).json()
    assert (rec["intent"], rec["explanation"], rec["source"]) == ("submit_assignment", "Rok je blizu.", "agent")
    assert client.get("/api/next", headers=h).json()["top"]["explanation"] == "Rok je blizu."


def oracle_by_relations(prompt):
    """A stand-in model that only follows the relations in the context: download the first
    lesson an urgent assignment needs that is not downloaded yet; otherwise pass."""
    s = prompt["student"]
    have = {m["lesson"] for m in s["materials"] if m["downloaded_at"]}
    by_lesson = {m["lesson"]: m["ref"] for m in s["materials"]}
    for a in s["assignments"]:
        for n in a.get("needs_lessons", []):
            if n not in have:
                return {"choice": f"download_material:{by_lesson[n]}", "explanation": ""}
    return {"choice": "none", "explanation": ""}


def test_ablation_shows_what_the_graph_adds():
    # same stand-in model, same scenarios: with relations it finds the needed prerequisite,
    # without them it cannot. This is the shape of the real experiment, not its result.
    with open(DATA_DIR / "dev.jsonl", encoding="utf-8") as f:
        scenarios = [json.loads(line) for line in f
                     if json.loads(line)["template"] == "needed_lesson_through_prerequisite"]
    graph = summarize(run(scenarios, "agent-graph", llm=ScriptedLLM(oracle_by_relations)))
    flat = summarize(run(scenarios, "agent-flat", llm=ScriptedLLM(oracle_by_relations)))
    assert graph["overall"]["accuracy"] == 1.0
    assert flat["overall"]["accuracy"] == 0.0
    assert graph["overall"]["fallbacks"] == flat["overall"]["fallbacks"] == 0


def test_repeats_report_pass_k():
    with open(DATA_DIR / "dev.jsonl", encoding="utf-8") as f:
        scenarios = [json.loads(line) for line in f][:3]
    flips = iter([True, False, True, True, True, True])

    def answer(prompt):  # the first scenario is right once and wrong once
        first = next(c["id"] for c in prompt["candidates"])
        return {"choice": first if next(flips) else "none", "explanation": ""}

    summary = summarize(run(scenarios, "agent-graph", repeats=2, llm=ScriptedLLM(answer)))
    assert "pass^2" in summary["overall"]


# ---- the agent in the app: never waits for the model ----

def test_cache_asks_the_model_once_for_two_requests_at_once(tmp_path):
    import threading
    import time

    class Slow:
        name, model, calls = "slow", "test", 0

        def complete(self, system, user, schema, sample=0):
            Slow.calls += 1
            time.sleep(0.2)
            return '{"choice": "none", "explanation": ""}'

    llm = CachedLLM(Slow(), tmp_path / "cache.sqlite")
    answers = []
    threads = [threading.Thread(target=lambda: answers.append(llm.complete("s", "u", {}))) for _ in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert Slow.calls == 1 and len(answers) == 3
    assert llm.lookup("s", "u", {}) is not None and llm.lookup("s", "other", {}) is None


def test_live_agent_answers_with_the_rule_first_then_with_the_agent(db, tmp_path):
    from agent.agent import LiveAgent

    inner = ScriptedLLM(pick("read_announcement:announcement/1", "Pročitaj obaveštenje."))
    live = LiveAgent(CachedLLM(inner, tmp_path / "cache.sqlite"))
    first = live(db, ANA, 1)
    assert first["source"] == "rule" and first["agent_pending"] is True
    live.pool.shutdown(wait=True)  # let the background question finish
    second = live(db, ANA, 1)
    assert second["source"] == "agent" and not second.get("agent_pending")
    assert second["explanation"] == "Pročitaj obaveštenje."
    assert inner.calls == 1


def test_live_agent_falls_back_once_when_the_model_is_down(db, tmp_path):
    from agent.agent import LiveAgent

    live = LiveAgent(CachedLLM(ScriptedLLM(lambda p: LLMError("LLM_UNREACHABLE")), tmp_path / "c.sqlite"))
    assert live(db, ANA, 1)["agent_pending"] is True
    live.pool.shutdown(wait=True)
    rec = live(db, ANA, 1)
    assert rec["source"] == "fallback" and rec["fallback_reason"] == "LLM_UNREACHABLE"


def test_times_in_the_prompt_are_relative_and_rounded():
    from datetime import datetime

    from agent.agent import relative
    now = datetime(2026, 12, 17, 12, 0, 0)
    assert relative("2026-12-24T12:20:00Z", now) == "in 7 days"
    assert relative("2026-12-17T17:10:00Z", now) == "in 5 hours"
    assert relative("2026-12-16T11:00:00Z", now) == "25 hours ago"
    assert relative("2026-12-17T12:10:00", now) == "now"


def test_the_same_scenario_gives_the_same_prompt_twice():
    # what makes the cache work: loading a scenario again must not change the prompt
    from evaluation.loader import load
    sc = json.loads((DATA_DIR / "dev.jsonl").read_text(encoding="utf-8").splitlines()[5])
    prompts = []
    for _ in range(2):
        ld = load(sc)
        prompts.append(build_prompt(ld.db, ld.student.id, ld.course_id, "graph",
                                    candidates(ld.db, ld.student.id, ld.course_id)))
    assert prompts[0] == prompts[1]
