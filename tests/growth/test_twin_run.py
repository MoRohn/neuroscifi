"""The twin run (continual learning, spec 15.2): with everything new off, the current tree does over a scripted week
what commit 05ee925e did, except for the declared differences.

tests/data/continual/twin/expected.json is scripts/continual/twin_record.py run on 05ee925e; it is never re-recorded
from a later tree. A package that changes behaviour adds tests/data/continual/twin/differences/<id>.json: its number
in DECLARED and, per section of the record, the rows it removes from the reference and the rows it adds, in their order.
The rows must match exactly, so anything else, and any difference that is not built yet, fails. A defect the reference
tree has too, and the week shows only now, is no difference to declare: it stands in KNOWN_DEFECTS until it is mended."""
from collections import Counter
import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
TWIN = ROOT / "tests" / "data" / "continual" / "twin"

DECLARED = {
    1: "induce returns not_inducible where it raised; the classes after it are tried",
    2: "a resumed episode keeps its class",
    3: "a skill stays quiet when a bound value is outside its sources' shape class",
    4: "a live pass is credited at the end of a verified task only",
    5: "validated promotion needs recorded sandbox passes and held home sources; home_only is false on no sources",
    6: "a live-failure demotion restores only a qualifying predecessor; a restore asks marks, sources and pins again",
    7: "inactivity opens a review instead of retiring",
    8: "a restore carries the learning gate's marks",
    9: "a project-tagged item is no autonomous research candidate; project names are private terms",
    10: "schema 42: new empty tables, one skill state, seven reasons, the gate mechanism, derived trial ids",
    11: "the typed chain: stored plans, lookup and composition in the request, wordings, derived writes",
    12: "an owner's undo also refuses the skill's contract digest",
    13: "a learned skill is used only for the wording and kinds of values it was learned from, and what the owner "
        "removed stays removed",
    14: "a folder skill is learned and used only when the task's goal says a folder; a removed wording stays removed for "
        "every task that used it",
    15: "the steps of a skill that is rolled back or replaced leave the routes, as those of a retired one do",
    16: "schema 42 also makes the table of Sleep's agenda again: the file is one page larger",
}

# What 05ee925e already does wrong and the week shows only now. Not a declared difference: nothing here is wanted. Each
# entry holds the exact wrong rows; the comparison fails when one changes or is gone, so whoever mends the defect
# deletes its entry and declares the right rows. None today: the week undoes one skill only since difference 14, so the
# restore defect of 05ee925e (of two skills undone, one revert carried) no longer showed in it; it is mended, and
# tests/growth/test_restore_undone.py holds it.
KNOWN_DEFECTS = []

# An entry as KNOWN_DEFECTS holds them, for the tests of the mechanism itself; its rows are planted there.
SYNTHETIC = {"defect": "a synthetic defect", "changes": {
    "live.nervous_routes": {"removed": [], "added": [{"device": "home", "verb": "a wrong row"}]},
    "restored.nervous_skills": {"removed": [], "added": [{"id": "nk_<nk:8>", "ledger_id": 4},
                                                         {"id": "nk_<nk:9>", "ledger_id": 3}]}}}


def line(row) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True)


def differences() -> list:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((TWIN / "differences").glob("*.json"))]


def allowed() -> list:
    return differences() + KNOWN_DEFECTS


def among(rows: list, got: Counter, order: list) -> list:
    """The rows of `rows` that both `got` and `order` hold, in the order of `rows`."""
    left = Counter(order) & got
    return [r for r in rows if left[r] > 0 and not left.subtract([r])]


def undeclared(expected: dict, current: dict, declared: list) -> str:
    """"" when `current` is `expected` with exactly the declared rows removed and added, else a readable diff."""
    out = []
    changed = {s for d in declared for s in d["changes"]}
    for section in sorted(set(expected) | set(current) | changed):
        old, new = [list(map(line, side.get(section, []))) for side in (expected, current)]
        want = Counter(old)
        for d in declared:
            change = d["changes"].get(section, {})
            want.update(map(line, change.get("added", ())))
            want.subtract(map(line, change.get("removed", ())))
        got = Counter(new)
        wrong = [f"  only in this tree: {r}" for r in (got - want).elements()]
        wrong += [f"  missing here:      {r}" for r in (want - got).elements()]
        wrong += [f"  declared as removed, not in the reference: {r}" for r, n in want.items() if n < 0]
        # rows both sides hold keep their order, and the rows a declaration adds stand in the order it gives
        orders = [old] + [list(map(line, d["changes"].get(section, {}).get("added", ()))) for d in declared]
        if not wrong and any(among(order, got, order) != among(new, got, order) for order in orders):
            wrong = ["  the same rows in another order"]
        if wrong:
            out += [f"{section}:", *wrong]
    return "\n".join(out)


@pytest.fixture(scope="module")
def expected() -> dict:
    return json.loads((TWIN / "expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def current(tmp_path_factory) -> dict:
    out = tmp_path_factory.mktemp("twin") / "current.json"
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "continual" / "twin_record.py"), "--out", str(out)],
                          env=os.environ | {"PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True,
                          timeout=600)
    assert done.returncode == 0, done.stderr[-4000:]
    return json.loads(out.read_text(encoding="utf-8"))


def test_the_week_differs_from_the_reference_by_the_declared_differences_only(expected, current):
    found = undeclared(expected, current, allowed())
    assert not found, ("behaviour differs from 05ee925e in a way no file in tests/data/continual/twin/differences "
                       "declares, or a row of KNOWN_DEFECTS changed or is gone (mended? delete its entry):\n" + found)


def test_a_known_defect_that_changes_or_goes_away_fails_the_comparison(expected, current, monkeypatch):
    monkeypatch.setattr(sys.modules[__name__], "KNOWN_DEFECTS", [SYNTHETIC])
    shown = current | {s: current[s] + c["added"] for s, c in SYNTHETIC["changes"].items()}
    assert undeclared(expected, shown, allowed()) == ""
    assert undeclared(expected, shown, differences()), "a defect is never taken for a declared difference"
    assert undeclared(expected, current, allowed()), "the defect is gone: its entry must go too"
    for section, change in SYNTHETIC["changes"].items():
        for row in change["added"]:
            at = shown[section].index(row)
            for instead in ([], [row, row], [dict(row, planted=1)]):
                other = shown | {section: shown[section][:at] + instead + shown[section][at + 1:]}
                assert undeclared(expected, other, allowed()), (section, row)


def test_the_last_typed_move_is_a_reflex_that_typed_moves_taught(expected, current):
    """What the typed moves at the end of the week are for: a skill learned on the typed interface is used on it."""
    asked = "request, typed interface: Move ticket.txt into the folder box"
    (before,), (now,) = [[s for s in side["steps"] if s["step"] == asked] for side in (expected, current)]
    assert before["value"] == now["value"] | {"model_calls": 3} and now["value"]["model_calls"] == 1
    assert now["value"]["status"] == "completed" and now["value"]["the_folder_is_as_asked"]
    served, taught = [[e for e in side["live.nervous_episodes"] if e["finished_at"] == now["at"]]
                      for side in (current, expected)]
    assert [e["reflex"] for e in taught] == [0] and [e["reflex"] for e in served] == [1]
    skill, = [s for s in current["live.nervous_skills"] if s["id"] == served[0]["skill_id"]]
    body = json.loads(skill["body"])
    sources = [e["task_id"] for e in current["live.nervous_episodes"] if e["id"] in body["sources"] + body["held"]]
    interfaces = {e["task_id"]: json.loads(e["detail"]).get("interface") for e in current["events"]
                  if '"phase":"understand"' in (e["detail"] or "")}
    assert len(sources) == 3 and {interfaces[t] for t in sources} == {"typed"}


@pytest.mark.parametrize("section", ["events", "restored.web_events"])
def test_every_routing_draw_is_the_one_of_the_reference(expected, current, section):
    """A task's id seeds its draws, so the recorder's ids must not move with what else was learned. An event's own row
    id may move (difference 11 declares that); what was drawn, for which task and when, may not."""
    drawn = [[r | {"id": None} for r in side[section] if '"phase":"decide"' in (r["detail"] or "")]
             for side in (expected, current)]
    assert drawn[0] == drawn[1] and drawn[0]


def test_every_difference_file_names_a_declared_difference_and_changes_something():
    for d in differences():
        assert d["description"] and d["number"] in DECLARED
        assert any(c["removed"] or c["added"] for c in d["changes"].values())


def test_the_week_did_what_it_is_there_to_compare(expected):
    steps = [s["step"] for s in expected["steps"]]
    for part in ("plan interface", "typed interface", "consolidation", "night of Sleep", "checkpoint", "restore",
                 "forget", "probe"):
        assert any(part in s for s in steps), part
    assert expected["live.nervous_skills"] and expected["restored.nervous_skills"]


@pytest.mark.parametrize("plant", ["changed", "removed", "added", "moved", "new section"])
def test_one_planted_row_fails_the_comparison(expected, current, plant):
    other = json.loads(json.dumps(current))
    rows = other["live.nervous_steps"]
    if plant == "changed":
        rows[0]["result"] = "planted"
    elif plant == "removed":
        del rows[0]
    elif plant == "added":
        rows.append(rows[0])
    elif plant == "moved":
        rows.append(rows.pop(0))
    else:
        other["live.planted"] = [{"id": 1}]
    assert "live." in undeclared(expected, other, allowed())
