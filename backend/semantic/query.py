"""Runs the competency questions (semantic/queries/*.rq) against the ontology.

    python -m semantic.query            # all of them
    python -m semantic.query cq2        # the ones whose file name starts with cq2
"""
import sys
from pathlib import Path

from rdflib import Graph

from .build import full_graph

QUERIES = Path(__file__).resolve().parent / "queries"


def run(name: str, g: Graph) -> tuple[list[str], list[list[str]]]:
    result = g.query((QUERIES / name).read_text(encoding="utf-8"))
    cols = [str(v) for v in result.vars]
    rows = [[_short(v) for v in row] for row in result]
    return cols, rows


def question(name: str) -> str:
    """The question in the file's leading comment, up to its question mark."""
    lines = []
    for line in (QUERIES / name).read_text(encoding="utf-8").splitlines():
        if not line.startswith("#"):
            break
        lines.append(line.lstrip("# "))
    text = " ".join(lines)
    return text[: text.index("?") + 1] if "?" in text else text


def _short(v) -> str:
    s = "" if v is None else str(v)
    for prefix in ("https://anaspana.github.io/agentic-lms/ontology#",
                   "https://anaspana.github.io/agentic-lms/process#"):
        s = s.replace(prefix, "")
    return s


def main() -> None:
    g = full_graph()
    wanted = sys.argv[1] if len(sys.argv) > 1 else ""
    for path in sorted(QUERIES.glob(f"{wanted}*.rq")):
        cols, rows = run(path.name, g)
        widths = [max([len(c)] + [len(r[i]) for r in rows]) for i, c in enumerate(cols)]
        print(f"\n{question(path.name)}")
        print("  " + "  ".join(c.ljust(w) for c, w in zip(cols, widths)))
        for r in rows:
            print("  " + "  ".join(x.ljust(w) for x, w in zip(r, widths)))


if __name__ == "__main__":
    main()
