"""The declarations of differences 11 to 14 (typed.json, gate.json, refusals.json and kinds.json in
tests/data/continual/twin/differences) hold exactly the rows they name: a neighbouring change in the same tables is
still an undeclared difference. The week itself is not run here: the tree that differs only as declared is built from
the reference and the declarations."""
from collections import Counter
import json
import re

import pytest

from test_twin_run import TWIN, differences, line, undeclared

TYPED, GATE, REFUSALS, KINDS = [json.loads((TWIN / "differences" / f"{name}.json").read_text(encoding="utf-8"))
                                for name in ("typed", "gate", "refusals", "kinds")]
CONTRACT = 21                       # the number the recorder gives the digest of the undone skill's contract


@pytest.fixture(scope="module")
def reference() -> dict:
    return json.loads((TWIN / "expected.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def as_declared(reference) -> dict:
    """The reference with every declared row removed and added, the rows both hold in their order. A row that one
    difference removes and another puts back keeps its place in the reference, and a row two differences add stands
    where both orders allow it."""
    out = {}
    for section in set(reference) | {s for d in differences() for s in d["changes"]}:
        change = [d["changes"].get(section, {}) for d in differences()]
        rows = [*reference.get(section, ()), *(r for c in change for r in c.get("added", ()))]
        want = Counter(map(line, rows))
        want.subtract(line(r) for c in change for r in c.get("removed", ()))
        kept = {line(r): r for r in rows if want[line(r)] > 0}
        assert all(want[k] == 1 for k in kept), f"{section} holds a row twice"
        before = {k: set() for k in kept}
        for order in [reference.get(section, ()), *(c.get("added", ()) for c in change)]:
            held = [line(r) for r in order if line(r) in kept]
            for a, b in zip(held, held[1:]):
                before[b].add(a)
        placed = []
        while len(placed) < len(kept):
            placed.append(next(k for k in kept if k not in placed and before[k].issubset(placed)))
        out[section] = [kept[k] for k in placed]
    return out


def find(tree: dict, section: str, **known) -> dict:
    rows = [r for r in tree[section] if all(r[k] == v for k, v in known.items())]
    assert len(rows) == 1, (section, known, len(rows))
    return rows[0]


def put(row: dict, column: str, old: str, new: str) -> None:
    """Change one JSON text column, which must hold `old`."""
    assert old in row[column]
    row[column] = row[column].replace(old, new)


def promoting(tree) -> int:
    """The id of the event in which the first night put a skill in use."""
    found, = [r["id"] for r in tree["events"] if r["created_at"] == "T+201660" and '"promoted":1' in (r["detail"] or "")]
    return found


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
    "the skill the owner undid stays in use":
        lambda t: find(t, "live.nervous_skills", id="nk_<nk:1>").update(state="active"),
    "the last typed move asks the model once more":
        lambda t: more_model_calls(t, "request, typed interface: Move ticket.txt into the folder box"),
    "a typed move before its skill asks the model once more":
        lambda t: more_model_calls(t, "request, typed interface: Move recipe.txt into the folder box"),
    "the skill of the typed moves is not credited":
        lambda t: find(t, "live.nervous_skills", id="nk_<nk:2>").update(live_passed=0),
    "the skill of the typed moves is learned from other episodes":
        lambda t: put(find(t, "live.nervous_skills", id="nk_<nk:2>"), "body", "ne_<ne:15>", "ne_<ne:12>"),
    "the skill the owner undid serves the last typed move":
        lambda t: find(t, "live.nervous_episodes", skill_id="nk_<nk:2>").update(skill_id="nk_<nk:1>"),
    "the typed folders teach a skill after all":
        lambda t: put(find(t, "events", id=77), "detail", "not_enough", "induced"),
    "the night puts one skill more in use":
        lambda t: put(find(t, "events", id=promoting(t)), "detail", '"promoted":1', '"promoted":2'),
    "a folder skill in the restored copy":
        lambda t: t["restored.nervous_skills"].append(dict(t["restored.nervous_skills"][0], verbs='["create"]')),
    "the owner undoes one skill more":
        lambda t: find(t, "steps", step="the owner undoes what was learned")["value"].insert(0, "skill"),
    "the restore carries one skill more":
        lambda t: find(t, "steps", step="restore of the checkpoint")["value"]["nervous_carried"].update(
            nervous_skills_carried=2),
    "a later task of a removed wording is not marked":
        lambda t: put(find(t, "live.meta", key="learning_gate.refused"), "value", ', ["skill.<hex:19>.ne_<ne:11>", 0]', ""),
    "the forgotten task is still marked":
        lambda t: put(find(t, "live.meta", key="learning_gate.refused"), "value", '["skill.<hex:19>.ne_<ne:7>", 0]',
                      '["skill.<hex:19>.ne_<ne:17>", 0], ["skill.<hex:19>.ne_<ne:7>", 0]'),
    "the first skill is credited once more":
        lambda t: find(t, "live.nervous_skills", id="nk_<nk:1>").update(live_passed=3),
    "a third skill":
        lambda t: t["live.nervous_skills"].append(dict(t["live.nervous_skills"][-1], id="nk_<nk:3>")),
    "the owner, not the gate, promotes the second skill":
        lambda t: find(t, "live.improvement_ledger", id=3).update(decided_by="owner"),
    "two typed steps change places":
        lambda t: t["live.nervous_steps"].insert(3, t["live.nervous_steps"].pop(4)),
    "two events change places":
        lambda t: t["events"].insert(-4, t["events"].pop(-2)),
    "the undo refuses one source fewer":
        lambda t: put(find(t, "live.meta", key="learning_gate.refused"), "value", '["skill.<hex:19>.ne_<ne:1>", 0], ', ""),
    "the undo refuses an episode the skill was not learned from":
        lambda t: put(find(t, "live.meta", key="learning_gate.refused"), "value", "ne_<ne:1>", "ne_<ne:4>"),
    "the restored copy lacks one refused source":
        lambda t: put(find(t, "restored.meta", key="learning_gate.refused"), "value",
                      '["skill.<hex:19>.ne_<ne:9>", 0], ', ""),
    "the restore carries one mark fewer":
        lambda t: find(t, "steps", step="restore of the checkpoint")["value"]["learning_gate_carried"].update(refused=7),
    "the night after the undo induces a removed skill again":
        lambda t: put(find(t, "events", id=171), "detail", '"induced":0', '"induced":1'),
    "the night after the undo still has the sources of one class":
        lambda t: put(find(t, "events", id=171), "detail", '"<hex:5>","not_enough"', '"<hex:5>","same_body"'),
    "the pass before the undo already lacks the sources":
        lambda t: put(find(t, "events", id=116), "detail", "same_body", "not_enough"),
    "the event of the night after the undo has another id":
        lambda t: find(t, "events", id=171).update(id=172),
    "the undo does not refuse the contract":
        lambda t: put(find(t, "live.meta", key="learning_gate.refused"), "value", '["contract.<hex:21>", 0], ', ""),
    "the undo refuses a contract more":
        lambda t: put(find(t, "live.meta", key="learning_gate.refused"), "value", '["contract.<hex:21>", 0]',
                      '["contract.<hex:21>", 0], ["contract.<hex:22>", 0]'),
    "the undo refuses the contract under the skill's lineage":
        lambda t: put(find(t, "live.meta", key="learning_gate.refused"), "value", "contract.<hex:21>",
                      "contract.<hex:19>"),
    "the restored copy lacks the refused contract":
        lambda t: put(find(t, "restored.meta", key="learning_gate.refused"), "value", ', ["contract.<hex:21>", 0]', ""),
    "a forgotten request is another one":
        lambda t: t["live.web_forgotten"][0].update(json.loads(
            re.sub(r"<hex:\d+>", "<hex:21>", line(t["live.web_forgotten"][0])))),
    "a table nothing declares":
        lambda t: t.update({"live.rest_periods": [{"id": 1}]}),
}


def test_the_tree_that_differs_only_as_declared_passes(reference, as_declared):
    assert undeclared(reference, as_declared, differences()) == ""


@pytest.mark.parametrize("neighbour", NEIGHBOURS)
def test_a_neighbouring_difference_is_refused(reference, as_declared, neighbour):
    tree = json.loads(json.dumps(as_declared))
    NEIGHBOURS[neighbour](tree)
    assert tree != as_declared
    assert undeclared(reference, tree, differences())


@pytest.mark.parametrize("declared, section", [(d, s) for d in (TYPED, GATE, REFUSALS, KINDS) for s in d["changes"]],
                         ids=lambda v: v if isinstance(v, str) else str(v["number"]))
def test_each_declared_row_is_needed_once_and_as_it_stands(reference, as_declared, declared, section):
    """One added row left out, there twice or with one more field, or one removed row still there: each is refused. A
    row that another difference replaces is tried as a removed row of that one."""
    old, now = {section: reference.get(section, [])}, as_declared[section]
    only = [{"changes": {section: d["changes"][section]}} for d in differences() if section in d["changes"]]
    assert undeclared(old, {section: now}, only) == ""
    change = declared["changes"][section]
    replaced = [r for d in differences() if d["number"] != declared["number"]
                for r in d["changes"].get(section, {"removed": []})["removed"]]
    for row in (r for r in change["added"] if r not in replaced):
        at = now.index(row)
        for instead in ([], [row, row], [dict(row, planted=1)]):
            assert undeclared(old, {section: now[:at] + instead + now[at + 1:]}, only), row
    for row in change["removed"]:
        assert undeclared(old, {section: [*now, row]}, only), row


def test_the_refused_contract_changes_three_rows_and_moves_only_the_numbers_of_later_digests():
    """gate.json: the mark, live and restored, and its count. In every other row the digests are the same ones, each
    numbered one higher from the contract's on; nothing else in the row may differ."""
    def renumbered(row):
        return json.loads(re.sub(r"<hex:(\d+)>", lambda m: f"<hex:{int(m[1]) + (int(m[1]) >= CONTRACT)}>", line(row)))
    changed = []
    for section, change in GATE["changes"].items():
        assert len(change["removed"]) == len(change["added"])
        changed += [(section, was, now) for was, now in zip(change["removed"], change["added"]) if renumbered(was) != now]
    assert [section for section, _, _ in changed] == ["live.meta", "restored.meta", "steps"]
    mark = [f"contract.<hex:{CONTRACT}>", 0]
    for _, was, now in changed[:2]:
        marks = json.loads(now["value"])
        assert marks.count(mark) == 1
        marks.remove(mark)
        assert now | {"value": json.dumps(marks)} == was
    was, now = json.loads(json.dumps(changed[2][1:]))
    assert (was["value"]["learning_gate_carried"].pop("refused"), now["value"]["learning_gate_carried"].pop("refused")) \
        == (7, 8) and was == now
