"""The automator in "describe" mode finds an object on its list page by the attributes the
process model lists under `describe`. This checks that every list page really carries
at least one of them, so the automator can never be left with nothing to compare."""
import re
from pathlib import Path

from app.process_model import MODEL

PAGES = Path(__file__).resolve().parents[2] / "frontend" / "src" / "pages"


def data_attr(path: str) -> str:
    # period.code -> data-period-code, lesson_no -> data-lesson-no
    return "data-" + re.sub(r"[._]", "-", path)


def test_every_list_page_marks_its_items_with_describe_attributes():
    source = "\n".join(p.read_text(encoding="utf-8") for p in PAGES.glob("*.jsx"))
    for obj, spec in MODEL["objects"].items():
        items = [line for line in source.splitlines() if f'data-object="{obj}"' in line]
        assert items, f"no list item marked data-object=\"{obj}\""
        wanted = [data_attr(p) for p in spec.get("describe", [])]
        for line in items:
            assert any(f"{a}=" in line for a in wanted), \
                f"{obj}: list item has none of {wanted}: {line.strip()}"
