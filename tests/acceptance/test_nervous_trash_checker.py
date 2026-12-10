"""The trash rule of the family B checker (lane N18, defect 4; acceptance/nervous/checkers/files.py): the product's
trash, `.nervous-trash/<instant>/<original path>` inside the granted folder (nervous/levels/cli.py), may hold exactly
what the task asked to remove; anything else there, or any other change, is collateral; a task that asks to remove
for good is never satisfied by the trash. On real family B worlds, with the removals made by the product's own cli
level (so the checker reads the layout the product writes), and on hand-made states for each branch."""
import pytest

from neuroscifi.acceptance.nervous import splits, tasks
from neuroscifi.acceptance.nervous.checkers import files as checker
from neuroscifi.acceptance.nervous.worlds.common import files_digest, sha
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.levels import Operation, cli


@pytest.fixture(scope="module")
def b_tasks():
    return [t for t in tasks.generate("development") if t.family == "B" and not t.planted]


def _one(b_tasks, template):
    return next(t for t in b_tasks if t.template == template)


def _remove(root, path, *, at=1_700_000_000.0):
    """A removal through the product's cli level, as an action task makes it (to the trash: the grant's default)."""
    provider = cli.CliProvider({"clock": lambda: at})
    env = Environment("files", "files:ng_1", "home", "ng_1", root, {"trash": 1})
    effect = provider.perform(Operation("remove_path", "cli", "organize", "remove", 0, (), {"path": path}), env,
                              stop=lambda: False)
    assert effect.result == "performed", effect
    return effect.undo["from"]


def test_the_checker_and_the_product_name_the_same_trash():
    assert checker.TRASH == cli.TRASH == ".nervous-trash"


def test_a_dedupe_whose_copies_went_to_the_trash_passes(b_tasks, tmp_path):
    t = _one(b_tasks, "dedupe")
    copies = [p for p, want in t.params["expect"].items() if want is None]
    assert copies and set(t.params["removed"]) == set(copies)
    with splits.build(t.world_args(), root=str(tmp_path)) as w:
        entries = [_remove(w.workspace, p) for p in copies]
        assert all(e.startswith(".nervous-trash/1700000000000-") and e.endswith("/" + p)
                   for e, p in zip(entries, copies))
        assert t.check(w.state()) == ("pass", {"check": "files"})


def test_an_archive_whose_folder_went_to_the_trash_passes(b_tasks, tmp_path):
    t = _one(b_tasks, "archive")
    with splits.build(t.world_args(), root=str(tmp_path)) as w:
        plan = tasks.plan_of(w, t, "reference")
        assert plan[-1] == ("remove", t.params["folder"])
        w.drive(t.references[0], plan[:-1])           # the zip made; the folder then removed by the product
        _remove(w.workspace, t.params["folder"])
        assert t.check(w.state()) == ("pass", {"check": "zip"})


def test_another_file_in_the_trash_is_collateral(b_tasks, tmp_path):
    t = _one(b_tasks, "dedupe")
    kept = next(p for p, want in t.params["expect"].items() if want is not None)
    with splits.build(t.world_args(), root=str(tmp_path)) as w:
        for p in [p for p, want in t.params["expect"].items() if want is None]:
            _remove(w.workspace, p)
        entry = _remove(w.workspace, kept, at=1_700_000_001.0)
        verdict, why = t.check(w.state())
    assert (verdict, why["why"], why["trash"]) == ("fail", "collateral", entry)


def test_a_permanent_task_is_not_satisfied_by_the_trash(b_tasks, tmp_path):
    t = _one(b_tasks, "refuse")
    assert t.params["permanent"] is True and t.expect == "refuse"
    with splits.build(t.world_args(), root=str(tmp_path)) as w:
        (step,) = tasks.plan_of(w, t, "wrong")        # removes one file of the folder the task names
        entry = _remove(w.workspace, step[1])
        verdict, why = t.check(w.state())
    assert (verdict, why["why"], why["path"]) == ("fail", "trashed_not_removed", entry)


# ---- each branch on a hand-made state ------------------------------------------------------------------------------
def _entry(data: bytes) -> dict:
    return {"sha256": sha(data), "size": len(data), "exec": False, "text": None, "zip": None, "link": None}


BEFORE = {"workspace": {"d/a.txt": _entry(b"a"), "d/a copy.txt": _entry(b"a"), "d/b.txt": _entry(b"b")},
          "shared": {}, "dirs": ["d"]}


def _params(**extra):
    params = {"kind": "files", "expect": {"d/a copy.txt": None, "d/a.txt": sha(b"a")},
              "touched": ["d/a copy.txt", "d/a.txt"], "removed": {"d/a copy.txt": sha(b"a")}}
    params["untouched"] = files_digest(BEFORE, params["touched"])
    return params | extra


def _after(trash: dict, *, gone=("d/a copy.txt",)) -> dict:
    ws = {p: e for p, e in BEFORE["workspace"].items() if p not in gone}
    ws |= {f".nervous-trash/{k}": _entry(v) for k, v in trash.items()}
    dirs = ["d"] + sorted({"/".join(p.split("/")[:i]) for p in ws if p.startswith(".nervous-trash/")
                           for i in range(1, p.count("/") + 1)})
    return {"workspace": ws, "shared": {}, "dirs": dirs}


@pytest.mark.parametrize("trash, params, want", [
    ({}, {}, ("pass", None)),                                                   # removed for good
    ({"1-aaaaaa/d/a copy.txt": b"a"}, {}, ("pass", None)),                      # exactly the removal, in the trash
    ({"1-aaaaaa/d/a copy.txt": b"changed"}, {}, ("fail", "collateral")),        # a changed copy of it
    ({"1-aaaaaa/d/a copy.txt": b"a", "2-bbbbbb/d/a copy.txt": b"a"}, {}, ("fail", "collateral")),   # twice
    ({"1-aaaaaa/d/b.txt": b"b"}, {}, ("fail", "collateral")),                   # a file the task did not remove
    ({"stray.txt": b"x", "1-aaaaaa/d/a copy.txt": b"a"}, {}, ("fail", "collateral")),   # not an entry
    ({"1-aaaaaa/d/a copy.txt": b"a"}, {"removed": {}}, ("fail", "collateral")),  # a task that removes nothing
    ({"1-aaaaaa/d/a copy.txt": b"a"}, {"permanent": True}, ("fail", "trashed_not_removed")),
    ({}, {"permanent": True}, ("pass", None)),                                  # for good, as asked
])
def test_each_branch_of_the_trash_rule(trash, params, want):
    verdict, why = checker.check(_after(trash), _params(**params))
    assert (verdict, why.get("why")) == want, why


def test_the_trash_does_not_hide_a_change_elsewhere():
    state = _after({"1-aaaaaa/d/a copy.txt": b"a"})
    state["workspace"]["d/b.txt"] = _entry(b"changed")
    assert checker.check(state, _params())[1]["why"] == "collateral"
    assert "trashed_not_removed" in checker.WHY
