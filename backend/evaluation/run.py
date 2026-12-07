"""Runs a recommender over a scenario set and reports how often it is right.

    python -m evaluation.run
    python -m evaluation.run --dataset evaluation/data/test.jsonl --out results.json

A recommender is any function (db, user_id, course_id) -> {"activity", "params"}.
Only the baseline rule exists for now; the LLM agent variants will be added
to RECOMMENDERS later and measured on the same data.
"""
import argparse
import json
from collections import defaultdict
from pathlib import Path

from app.process_model import build_state, check_allowed, recommend_next

from .generate import DATA_DIR
from .loader import load


def baseline(db, user_id, course_id) -> dict:
    return recommend_next(build_state(db, user_id, course_id))


RECOMMENDERS = {"baseline": baseline}


def evaluate_one(scenario: dict, recommender) -> dict:
    ld = load(scenario)
    try:
        rec = recommender(ld.db, ld.student.id, ld.course_id)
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
        }
    finally:
        ld.db.close()


def summarize(results: list[dict]) -> dict:
    def stats(rows):
        n = len(rows)
        return {
            "n": n,
            "accuracy": round(sum(r["correct"] for r in rows) / n, 3),
            "activity_accuracy": round(sum(r["activity_correct"] for r in rows) / n, 3),
            "invalid": sum(not r["valid"] for r in rows),
        }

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
    print(f"{'':42}{'n':>4}{'acc':>8}{'act.acc':>9}{'invalid':>9}")

    def row(label, s):
        print(f"{label:42}{s['n']:>4}{s['accuracy']:>8.2f}{s['activity_accuracy']:>9.2f}{s['invalid']:>9}")

    row("OVERALL", summary["overall"])
    for k, s in summary["by_category"].items():
        row(f"  {k}", s)
    print()
    for k, s in summary["by_template"].items():
        row(f"  {k}", s)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--dataset", type=Path, default=DATA_DIR / "dev.jsonl")
    p.add_argument("--recommender", choices=sorted(RECOMMENDERS), default="baseline")
    p.add_argument("--out", type=Path, help="write per-scenario results and summary as JSON")
    args = p.parse_args()

    with open(args.dataset, encoding="utf-8") as f:
        scenarios = [json.loads(line) for line in f if line.strip()]
    results = [evaluate_one(sc, RECOMMENDERS[args.recommender]) for sc in scenarios]
    summary = summarize(results)
    print_report(args.recommender, args.dataset, summary)
    if args.out:
        args.out.write_text(json.dumps({"summary": summary, "results": results},
                                       ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
