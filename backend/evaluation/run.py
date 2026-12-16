"""Runs a recommender over a scenario set and reports how often it is right.

    python -m evaluation.run                                   # baseline rule on dev
    python -m evaluation.run --recommender baseline-deadline
    python -m evaluation.run --recommender agent-graph --limit 10
    python -m evaluation.run --recommender agent-flat --dataset evaluation/data/test.jsonl \
        --repeats 3 --out results/agent-flat-test.json

Recommenders:
    baseline           the process model's rule order (variant 0)
    baseline-deadline  the same, but anything due within 24 hours first (variant 0b)
    agent-graph        the LLM agent with context from the knowledge graph: the full system
    agent-flat         the same agent with a flat context from the database (ablation)

The agents use the model configured in backend/.env (see agent/llm.py). Answers are cached,
so a run can be stopped and continued, and repeated for free.

--repeats k asks every scenario k times (with different seeds) and reports pass^k: the share
of scenarios answered correctly every time, as in tau-bench.
"""
import argparse
import json
import sys
import time
from collections import defaultdict
from datetime import timedelta
from pathlib import Path

from app.db import utcnow
from app.models import Assignment, Exam, ExamPeriod
from app.process_model import build_state, check_allowed, recommend_next

from .generate import DATA_DIR
from .loader import load

URGENT = timedelta(hours=24)


def baseline(db, user_id, course_id) -> dict:
    return recommend_next(build_state(db, user_id, course_id))


def baseline_deadline(db, user_id, course_id) -> dict:
    """The rule, but an assignment or exam registration closing within 24 hours goes first.
    Shows how much a plain deadline check gets right without reading any text."""
    st = build_state(db, user_id, course_id)
    if st.enrolled:
        soon = utcnow() + URGENT
        urgent = []
        for aid in st.open_assignments:
            due = db.get(Assignment, aid).due_at
            if due <= soon:
                urgent.append((due, "submit_assignment", {"assignment_id": aid}, "OPEN_ASSIGNMENT"))
        for eid in st.open_exam_registrations:
            closes = db.get(ExamPeriod, db.get(Exam, eid).period_id).registration_closes
            if closes <= soon:
                urgent.append((closes, "register_exam", {"exam_id": eid}, "EXAM_REGISTRATION_OPEN"))
        if urgent:
            _, activity, params, reason = min(urgent, key=lambda u: u[0])
            return {"activity": activity, "params": params, "reason": reason}
    return recommend_next(st)


def make_recommender(name: str, sample: int = 0, llm=None):
    if name == "baseline":
        return baseline
    if name == "baseline-deadline":
        return baseline_deadline
    if name in ("agent-graph", "agent-flat"):
        from agent.agent import recommender
        from agent.llm import from_env
        llm = llm or from_env()
        if llm is None:
            sys.exit("No model configured. Set LLM_PROVIDER in backend/.env (see agent/llm.py).")
        return recommender(llm, name.split("-", 1)[1], sample)
    raise ValueError(name)


RECOMMENDERS = ["baseline", "baseline-deadline", "agent-graph", "agent-flat"]


def evaluate_one(scenario: dict, recommender) -> dict:
    ld = load(scenario)
    try:
        start = time.perf_counter()
        rec = recommender(ld.db, ld.student.id, ld.course_id)
        seconds = time.perf_counter() - start
        got = ld.rec_to_label(rec)
        allowed = [scenario["label"]] + scenario["acceptable"]
        valid = True
        if rec.get("activity") is not None:
            valid, _ = check_allowed(ld.db, rec["activity"], ld.student, rec.get("params", {}))
        return {
            "id": scenario["id"], "template": scenario["template"], "category": scenario["category"],
            "expected": scenario["label"], "got": got,
            "correct": got in allowed,
            "activity_correct": got["activity"] in {a["activity"] for a in allowed},
            "valid": valid,
            "source": rec.get("source", "rule"),
            "explanation": rec.get("explanation"),
            "seconds": round(seconds, 2),
        }
    finally:
        ld.db.close()


def summarize(results: list[dict]) -> dict:
    """results: one row per scenario and repeat (field `repeat`, default 0)."""
    def stats(rows):
        n = len(rows)
        by_sc = defaultdict(list)
        for r in rows:
            by_sc[r["id"]].append(r["correct"])
        out = {
            "n": len({r["id"] for r in rows}),
            "accuracy": round(sum(r["correct"] for r in rows) / n, 3),
            "activity_accuracy": round(sum(r["activity_correct"] for r in rows) / n, 3),
            "invalid": sum(not r["valid"] for r in rows),
            "fallbacks": sum(r.get("source") == "fallback" for r in rows),
        }
        k = min(len(v) for v in by_sc.values())
        if k > 1:
            out[f"pass^{k}"] = round(sum(all(v) for v in by_sc.values()) / len(by_sc), 3)
        return out

    by_cat, by_tpl = defaultdict(list), defaultdict(list)
    for r in results:
        by_cat[r["category"]].append(r)
        by_tpl[r["template"]].append(r)
    return {
        "overall": stats(results),
        "by_category": {k: stats(v) for k, v in by_cat.items()},
        "by_template": {k: stats(v) for k, v in by_tpl.items()},
    }


def print_report(name: str, dataset: Path, summary: dict) -> None:
    print(f"\nRecommender: {name}   dataset: {dataset.name}")
    extra = [k for k in summary["overall"] if k.startswith("pass^")]
    head = f"{'':42}{'n':>4}{'acc':>8}{'act.acc':>9}{'invalid':>9}{'fallback':>10}"
    print(head + "".join(f"{k:>9}" for k in extra))

    def row(label, s):
        line = (f"{label:42}{s['n']:>4}{s['accuracy']:>8.2f}{s['activity_accuracy']:>9.2f}"
                f"{s['invalid']:>9}{s['fallbacks']:>10}")
        print(line + "".join(f"{s.get(k, 0):>9.2f}" for k in extra))

    row("OVERALL", summary["overall"])
    for k, s in summary["by_category"].items():
        row(f"  {k}", s)
    print()
    for k, s in summary["by_template"].items():
        row(f"  {k}", s)


def print_misses(results: list[dict]) -> None:
    """What was expected, what came instead and, for the agent, its own explanation."""
    misses = [r for r in results if not r["correct"]]
    if not misses:
        return
    print(f"\nMisses ({len(misses)}):")
    for r in misses:
        show = lambda lab: f"{lab['activity'] or 'nothing'} {lab['object'] or ''}".strip()  # noqa: E731
        print(f"  {r['id']}: expected {show(r['expected'])}, got {show(r['got'])}")
        if r.get("explanation"):
            print(f"      \"{r['explanation']}\"")


def run(scenarios: list[dict], name: str, repeats: int = 1, llm=None, progress: bool = False) -> list[dict]:
    results = []
    for rep in range(repeats):
        recommender = make_recommender(name, sample=rep, llm=llm)
        for i, sc in enumerate(scenarios, start=1):
            results.append({**evaluate_one(sc, recommender), "repeat": rep})
            if progress:
                r = results[-1]
                print(f"[{rep + 1}/{repeats}] {i}/{len(scenarios)} {sc['id']}: "
                      f"{'ok' if r['correct'] else 'MISS'} ({r['seconds']}s)", file=sys.stderr, flush=True)
    return results


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", type=Path, default=DATA_DIR / "dev.jsonl")
    p.add_argument("--recommender", choices=RECOMMENDERS, default="baseline")
    p.add_argument("--limit", type=int, help="only the first N scenarios of each template")
    p.add_argument("--repeats", type=int, default=1, help="ask every scenario k times and report pass^k")
    p.add_argument("--out", type=Path, help="write per-scenario results and summary as JSON")
    args = p.parse_args()

    with open(args.dataset, encoding="utf-8") as f:
        scenarios = [json.loads(line) for line in f if line.strip()]
    if args.limit:
        seen = defaultdict(int)
        kept = []
        for sc in scenarios:
            seen[sc["template"]] += 1
            if seen[sc["template"]] <= args.limit:
                kept.append(sc)
        scenarios = kept
    results = run(scenarios, args.recommender, args.repeats, progress=args.recommender.startswith("agent"))
    summary = summarize(results)
    print_report(args.recommender, args.dataset, summary)
    print_misses(results)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(json.dumps({"recommender": args.recommender, "dataset": args.dataset.name,
                                        "repeats": args.repeats, "summary": summary, "results": results},
                                       ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
