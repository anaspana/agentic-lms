"""Checks the ontology against the SHACL shapes.

    python -m semantic.validate            # the ontology
    python -m semantic.validate --events   # the ontology and the event log in the database
"""
import sys
from pathlib import Path

from pyshacl import validate as shacl_validate
from rdflib import Graph

from .build import full_graph

SHAPES = Path(__file__).resolve().parent / "shapes" / "lms-shapes.ttl"


def validate(data: Graph | None = None) -> tuple[bool, str]:
    shapes = Graph().parse(SHAPES)
    # rdfs inference lets lms:ErrorCode count as lms:Code for the code shape
    conforms, _, text = shacl_validate(data if data is not None else full_graph(),
                                       shacl_graph=shapes, inference="rdfs")
    return conforms, text


def main() -> None:
    conforms, text = validate(full_graph(with_events="--events" in sys.argv))
    print(text)
    sys.exit(0 if conforms else 1)


if __name__ == "__main__":
    main()
