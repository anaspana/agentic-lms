import json

import pytest

from app.process_model import check_allowed
from evaluation.generate import DATA_DIR
from evaluation.loader import load
from evaluation.run import baseline, evaluate_one, summarize
from evaluation.scenarios import PHRASES, generate


@pytest.fixture(scope="module")
def dev():
    return generate("dev", per_template=3, seed=1)


def texts(scenarios):
    out = set()
    for sc in scenarios:
        for it in sc["items"]:
            out.update(v for k, v in it.items() if k in ("body", "description"))
    return out


def test_generation_is_reproducible():
    assert generate("dev", 2, seed=5) == generate("dev", 2, seed=5)


def test_test_split_uses_unseen_wording():
    dev_words = {p if isinstance(p, str) else p[1]
                 for pool in PHRASES["dev"].values() for p in pool}
    test_words = {p if isinstance(p, str) else p[1]
                  for pool in PHRASES["test"].values() for p in pool}
    assert not dev_words & test_words


def test_history_is_consistent(dev):
    for sc in dev:
        items = {i["key"]: i for i in sc["items"]}
        hist = sc["history"]
        if hist:
            assert hist[0]["activity"] == "enroll_course", sc["id"]
        for h in hist:
            assert h["at_h"] < 0, sc["id"]
            if h["object"] != "course":
                assert items[h["object"]]["posted_h"] < h["at_h"], sc["id"]
            if h["activity"] == "submit_assignment":
                assert h["at_h"] < items[h["object"]]["due_h"], sc["id"]


def test_every_label_is_an_allowed_action(dev):
    for sc in dev:
        ld = load(sc)
        rec = ld.label_to_rec(sc["label"])
        if rec["activity"] is not None:
            ok, why = check_allowed(ld.db, rec["activity"], ld.student, rec["params"])
            assert ok, f"{sc['id']}: {why}"
        assert ld.rec_to_label(rec) == sc["label"]
        ld.db.close()


def test_baseline_fails_exactly_on_content_cases(dev):
    summary = summarize([evaluate_one(sc, baseline) for sc in dev])
    cats = summary["by_category"]
    assert cats["structural"]["accuracy"] == 1.0
    assert cats["control"]["accuracy"] == 1.0
    assert cats["content"]["accuracy"] == 0.0
    assert cats["relational"]["accuracy"] == 0.0
    assert summary["overall"]["invalid"] == 0


def test_committed_datasets_match_generator():
    # the files in evaluation/data must be what the generator produces with defaults
    for split, seed in (("dev", 7), ("test", 1007)):
        with open(DATA_DIR / f"{split}.jsonl", encoding="utf-8") as f:
            saved = [json.loads(line) for line in f]
        assert saved == generate(split, per_template=4, seed=seed)


def test_descriptions_identify_objects_without_ids(dev):
    # a general recommendation only works if `about` points to exactly one object on the list page
    from app.process_model import MODEL, OBJECT_MODELS
    from app.recommendation import describe

    for sc in dev:
        if sc["label"]["activity"] is None:
            continue
        ld = load(sc)
        rec = {**ld.label_to_rec(sc["label"]), "reason": "X"}
        course = ld.db.get(OBJECT_MODELS["course"], ld.course_id)
        about = describe(ld.db, rec, course)["about"]
        obj_type = MODEL["activities"][rec["activity"]]["object"]
        param = MODEL["objects"][obj_type]["param"]
        cls = OBJECT_MODELS[obj_type]
        rows = ld.db.query(cls).all() if obj_type == "course" else \
            ld.db.query(cls).filter(cls.course_id == ld.course_id).all()
        same = [r for r in rows
                if describe(ld.db, {**rec, "params": {param: r.id}}, course)["about"] == about]
        assert len(same) == 1, sc["id"]
        ld.db.close()
