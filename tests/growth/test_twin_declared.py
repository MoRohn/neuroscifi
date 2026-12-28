"""The declaration of difference 11 (tests/data/continual/twin/differences/typed.json) holds exactly the rows it names:
a neighbouring change in the same tables is still an undeclared difference. The week itself is not run here: the tree
that differs only as declared is built from the reference and the declarations."""
from collections import Counter
import json

import pytest

from test_twin_run import TWIN, differences, line, undeclared

TYPED = json.loads((TWIN / "differences" / "typed.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def reference() -> dict:
    return json.loads((TWIN / "expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def as_declared(reference) -> dict:
    """The reference with every declared row removed and added, the rows both hold in their order."""
    out = {}
    for section in set(reference) | {s for d in differences() for s in d["changes"]}:
        change = [d["changes"].get(section, {}) for d in differences()]
        left = Counter(line(r) for c in change for r in c.get("removed", ()))
        rows = [*reference.get(section, ()), *(r for c in change for r in c.get("added", ()))]
        out[section] = [r for r in rows if left[line(r)] <= 0 or left.subtract([line(r)])]
    return out


def find(tree: dict, section: str, **known) -> dict:
    rows = [r for r in tree[section] if all(r[k] == v for k, v in known.items())]
    assert len(rows) == 1, (section, known, len(rows))
    return rows[0]


def put(row: dict, column: str, old: str, new: str) -> None:
    """Change one JSON text column, which must hold `old`."""
    assert old in row[column]
    row[column] = row[column].replace(old, new)


def more_model_calls(tree, step):
    find(tree, "steps", step=step)["value"]["model_calls"] += 1


NEIGHBOURS = {
    "a typed task stores another path":
        lambda t: put(t["live.web_tasks"][3], "checkpoint", '"object":"reports"', '"object":"drafts"'),
    "a typed step is counted from one":
        lambda t: put(t["live.nervous_steps"][3], "intention", '"i":0', '"i":1'),
    "a planned step is renumbered":
        lambda t: put(t["live.nervous_steps"][0], "intention", '"i":0', '"i":1'),
    "the typed task that found a skill asks the model once more":
        lambda t: more_model_calls(t, "request, typed interface: Rename list.txt to table.txt"),
    "a typed task before any skill asks the model once more":
        lambda t: more_model_calls(t, "request, typed interface: Rename memo.txt to letter.txt"),
    "a planned request asks the model once more":
        lambda t: more_model_calls(t, "request, plan interface: Rename plan.txt to goal.txt"),
    "a planned request ends otherwise":
        lambda t: find(t, "steps", step="request, plan interface: Create a folder named letters")["value"].update(
            status="unverified"),
    "the second skill has a failed trial":
        lambda t: find(t, "live.nervous_trials", id="nt_<nt:32>").update(passed=0),
    "the second skill has one sandbox trial fewer":
        lambda t: t["live.nervous_trials"].remove(find(t, "live.nervous_trials", id="nt_<nt:32>")),
    "the second skill stays in use after the undo":
        lambda t: find(t, "live.nervous_skills", id="nk_<nk:2>").update(state="active"),
    "the first skill is credited once more":
        lambda t: find(t, "live.nervous_skills", id="nk_<nk:1>").update(live_passed=3),
    "a third skill":
        lambda t: t["live.nervous_skills"].append(dict(t["live.nervous_skills"][-1], id="nk_<nk:3>")),
    "the owner, not the gate, promotes the second skill":
        lambda t: find(t, "live.improvement_ledger", id=2).update(decided_by="owner"),
    "two typed steps change places":
        lambda t: t["live.nervous_steps"].insert(3, t["live.nervous_steps"].pop(4)),
    "two events change places":
        lambda t: t["events"].insert(-3, t["events"].pop()),
    "a table nothing declares":
        lambda t: t.update({"live.rest_periods": [{"id": 1}]}),
}


def test_the_tree_that_differs_only_as_declared_passes(reference, as_declared):
    assert undeclared(reference, as_declared, differences()) == ""


@pytest.mark.parametrize("neighbour", NEIGHBOURS)
def test_a_neighbouring_difference_is_refused(reference, as_declared, neighbour):
    tree = json.loads(json.dumps(as_declared))
    NEIGHBOURS[neighbour](tree)
    assert undeclared(reference, tree, differences())


@pytest.mark.parametrize("section", TYPED["changes"])
def test_each_declared_row_is_needed_once_and_as_it_stands(reference, as_declared, section):
    """One added row left out, there twice or with one more field, or one removed row still there: each is refused."""
    old, now = {section: reference.get(section, [])}, as_declared[section]
    only = [{"changes": {section: d["changes"][section]}} for d in differences() if section in d["changes"]]
    assert undeclared(old, {section: now}, only) == ""
    change = TYPED["changes"][section]
    for row in change["added"]:
        at = now.index(row)
        for instead in ([], [row, row], [dict(row, planted=1)]):
            assert undeclared(old, {section: now[:at] + instead + now[at + 1:]}, only), row
    for row in change["removed"]:
        assert undeclared(old, {section: [*now, row]}, only), row
