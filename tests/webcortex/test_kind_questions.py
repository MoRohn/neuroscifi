"""The labelled set of research questions (webcortex/bench/kind_questions.json, measured by scripts/bench_kind.py).

The file is pinned by digest. The held-out half is looked at only to measure the chooser's prompt; if an item of it
(or of the file) were changed after a prompt was tuned, the measure would drift and earlier results could no longer be
compared with later ones. A deliberate new version of the set is a new file and new digests here, never an edit.
"""
import hashlib
import json
from pathlib import Path

DATA = Path(__file__).resolve().parents[2] / "src/neuroscifi/webcortex/bench/kind_questions.json"
FILE_SHA256 = "925e1901bcc7d0cd41895a13abd423366fbce7d2061e25fc4ec4e1d841fa93e0"
HELD_OUT_SHA256 = "21b8aa972d62c8b3d0a1ef41835cdb829103ca4e5bb036480c042f34901e477e"

DATA_SET = json.loads(DATA.read_text())
ITEMS = DATA_SET["items"]


def half(name):
    return [i for i in ITEMS if i["half"] == name]


def test_the_file_is_the_one_that_was_labelled():
    assert hashlib.sha256(DATA.read_bytes()).hexdigest() == FILE_SHA256


def test_the_held_out_half_is_unchanged():
    digest = hashlib.sha256(json.dumps(half("held_out"), ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    assert digest == HELD_OUT_SHA256


def test_320_items_160_in_each_half_with_unique_ids():
    assert len(ITEMS) == 320
    assert len(half("development")) == len(half("held_out")) == 160
    assert len({i["id"] for i in ITEMS}) == 320


def test_no_subject_is_in_both_halves():
    assert not {i["subject"] for i in half("development")} & {i["subject"] for i in half("held_out")}


def test_both_items_of_a_pair_are_in_one_half():
    pairs = {}
    for i in ITEMS:
        if i["pair"] is not None:
            pairs.setdefault(i["pair"], []).append(i)
    assert pairs and all(len(p) == 2 and p[0]["half"] == p[1]["half"] for p in pairs.values())


def test_every_accept_list_starts_with_the_kind_and_stays_within_the_kinds():
    kinds = set(DATA_SET["kinds"])
    for i in ITEMS:
        assert i["accept"] and i["accept"][0] == i["kind"], i["id"]
        assert set(i["accept"]) <= kinds, i["id"]


def test_every_memory_is_consistent():
    for i in ITEMS:
        m = i["memory"]
        assert m["stale"] <= m["items"] and m["disputed"] <= m["items"], i["id"]
        assert not m["answers"] or m["items"] >= 1, i["id"]
