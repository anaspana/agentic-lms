"""Writes the dev and test scenario sets.

    python -m evaluation.generate
    python -m evaluation.generate --per-template 6 --seed 11

Dev is for building and tuning the agent, test is only for final numbers.
The two sets use different random seeds and different wording for texts.
"""
import argparse
import json
from pathlib import Path

from .scenarios import generate

DATA_DIR = Path(__file__).resolve().parent / "data"


def write(path: Path, scenarios: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        for sc in scenarios:
            f.write(json.dumps(sc, ensure_ascii=False) + "\n")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--per-template", type=int, default=4)
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--out", type=Path, default=DATA_DIR)
    args = p.parse_args()

    for split, seed in (("dev", args.seed), ("test", args.seed + 1000)):
        scenarios = generate(split, args.per_template, seed)
        write(args.out / f"{split}.jsonl", scenarios)
        print(f"{split}: {len(scenarios)} scenarios -> {args.out / f'{split}.jsonl'}")


if __name__ == "__main__":
    main()
