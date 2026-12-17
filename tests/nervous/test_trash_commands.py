"""The trash's owner commands (lane N21): `nsf nervous trash list [PLACE]`, `trash restore ENTRY`, `trash empty [PLACE]
--older-than DAYS`, all through levels/cli.py's trash functions, the one implementation the level removes with.

A removal inside a granted folder goes to `<folder>/.nervous-trash/<instant>/<original path>` (lane N18's rule). The
commands read the folders of this individual's files grants, in force or not; restore puts an entry back at its
original path (the task's recorded undo note, else the entry's own path) and never overwrites; empty is the only
place the product deletes the trash for good, an owner command at a terminal: never reachable from a task, the model,
a skill or the mesh (scanned below). A link planted in the trash is never followed outside the folder.
"""
import ast
import hashlib
import json
import os
import re
import types
from pathlib import Path

import pytest

from nervous_loopkit import T0, Clock, Scripted, act, act_task, call, handle
from neuroscifi import cli
from neuroscifi.agent_words import words
from neuroscifi.console import server
from neuroscifi.instance import store
from neuroscifi.nervous import authority, channels, cli as nervous_cli, hygiene, loop, vocab
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.levels import Operation, cli as cli_level
from neuroscifi.webcortex import scheduler, state

SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
DAY = 86400.0
REMOVE_PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                               "parameters": {"path": "notes.txt"}}],
               "goal": [{"p": "file_absent", "path": "notes.txt"}]}


class Owner:
    """A scratch individual, a granted folder, and `nsf nervous ...` as the owner types it."""

    def __init__(self, tmp_path, monkeypatch, capsys):
        self.clock = Clock(T0 + 10)
        self.path = tmp_path / "i.sqlite"
        self.db = store.create(self.path, T0)
        state.set_config(self.db, {"enabled": True, "kind_choice": False}, T0)
        self.ws = tmp_path / "workspace"
        self.ws.mkdir()
        self.capsys = capsys
        self.model = None
        monkeypatch.setattr(nervous_cli, "_now", self.clock)
        monkeypatch.setattr(loop, "gateway_for", lambda db, db_path, task_id: self.model)

    def nsf(self, *argv):
        """(exit status, stdout, stderr) of `nsf nervous ...`."""
        self.capsys.readouterr()
        code = cli.main(["nervous", *argv, "--db", str(self.path)])
        said = self.capsys.readouterr()
        return code, said.out, said.err

    def json(self, *argv):
        code, out, err = self.nsf(*argv, "--json")
        assert code == 0, err
        return json.loads(out)

    def grant(self, folder=None, *extra):
        code, _, err = self.nsf("grant", "files", str(folder or self.ws), "--up-to", "persistent", *extra)
        assert code == 0, err
        return sorted(authority.load(self.db, revoked=True), key=lambda g: g.created_at)[-1].id

    def remove(self, rel, *, at=None, root=None):
        """The level's own removal (CliProvider.perform remove_path), at the clock's time or `at`."""
        provider = cli_level.CliProvider({"clock": lambda: self.clock() if at is None else at})
        env = Environment("files", "files:ng_x", "home", "ng_x", str(root or self.ws), {"trash": 1})
        effect = provider.perform(Operation("remove_path", "cli", "organize", "remove", 0, (), {"path": rel}), env,
                                  stop=lambda: False)
        assert effect.result == "performed", effect
        return effect.undo["from"].split("/")[1]


@pytest.fixture
def owner(tmp_path, monkeypatch, capsys):
    o = Owner(tmp_path, monkeypatch, capsys)
    try:
        yield o
    finally:
        o.db.close()


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def tree(root: Path) -> dict:
    """relative path -> sha256 (or 'dir' / 'link'), the trash left out."""
    out = {}
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root).as_posix()
        if rel.split("/")[0] == cli_level.TRASH:
            continue
        out[rel] = "link" if path.is_symlink() else "dir" if path.is_dir() else digest(path)
    return out


# ---- the round trip ------------------------------------------------------------------------------------------------
def test_round_trip_remove_list_restore_is_byte_identical(owner):
    o = owner
    gid = o.grant()
    (o.ws / "a").mkdir()
    (o.ws / "a" / "b.bin").write_bytes(bytes(range(256)) * 41 + b"\x00tail")
    (o.ws / "sub" / "deeper").mkdir(parents=True)
    (o.ws / "sub" / "one.txt").write_text("one")
    (o.ws / "sub" / "deeper" / "two.txt").write_text("two")
    (o.ws / "keep.txt").write_text("stays")
    before = tree(o.ws)
    first = o.remove("a/b.bin", at=T0 - 3 * DAY)
    second = o.remove("sub", at=T0 - DAY)
    assert set(tree(o.ws)) == {"a", "keep.txt"}
    (listed,) = o.json("trash", "list")
    assert listed["folder"] == os.path.realpath(o.ws) and listed["grants"] == [gid]
    assert [(e["entry"], e["path"], e["kind"], e["recorded"], e["problem"]) for e in listed["entries"]] == [
        (first, "a/b.bin", "file", False, None), (second, "sub", "folder", False, None)]
    code, out, _ = o.nsf("trash", "list", gid)
    assert code == 0 and f"The trash of {os.path.realpath(o.ws)}: 2 entries." in out
    assert f"{first}: a/b.bin (a file), moved to the trash" in out and "its original path read from" in out
    for entry in (first, second):
        code, out, err = o.nsf("trash", "restore", entry)
        assert code == 0, err
        assert out.startswith("Put back: ")
    assert tree(o.ws) == before                                          # byte-identical, every file and folder
    assert list((o.ws / cli_level.TRASH).iterdir()) == []                # the entries' folders went with them
    code, out, _ = o.nsf("trash", "list")
    assert code == 0 and "is empty" in out


@pytest.mark.parametrize("token", [None, "7311d8"])
def test_a_removal_by_a_task_is_listed_with_its_task_and_put_back(owner, monkeypatch, token):
    """The whole path: an action task removes notes.txt (to the trash), the owner lists it (the task's record names
    the original path) and restores it, byte for byte. `7311d8` pins the entry's random part to a name whose digits
    pass a card number's Luhn check at the test's clock (about one name in ten does): the loop redacts the task's
    undo note, never the entry's name, so the removal stays linked to its task (CI run 48830110424)."""
    o = owner
    if token is not None:
        monkeypatch.setattr(cli_level, "_secrets", types.SimpleNamespace(token_hex=lambda n: token))
    (o.ws / "notes.txt").write_text("hello\n")
    held = digest(o.ws / "notes.txt")
    o.grant()
    c = types.SimpleNamespace(db=o.db, now=o.clock())
    task = server._web_submit(c, (), {}, {"objective": "Remove notes.txt from my workspace"})
    assert task["mode"] == "act"
    o.model = Scripted(REMOVE_PLAN, [lambda m: [act(0, "remove", handle(m, "notes.txt"))],
                                     [call("finish", summary="removed")]])
    task_id, _ = scheduler.claim_next(o.db, "nsf-test:4242:1", o.clock())
    from neuroscifi.nervous import runner
    from nervous_loopkit import Services
    done = runner.run(o.db, task_id, Services(o.path, o.clock))
    assert done["status"] == "completed" and not (o.ws / "notes.txt").exists()
    (listed,) = o.json("trash", "list")
    (entry,) = listed["entries"]
    if token is not None:                    # the case is the one meant: the name alone is redacted as a card number
        assert entry["entry"] == f"{int(o.clock() * 1000)}-{token}"
        assert hygiene.clean(entry["entry"])[0] == "[redacted:card]d8"
    assert (entry["path"], entry["recorded"], entry["task"]) == ("notes.txt", True, task_id)
    (undo,) = done["result"]["action"]["undo"]
    assert undo["from"] == f"{cli_level.TRASH}/{entry['entry']}/notes.txt"        # the report names the real place
    code, out, _ = o.nsf("trash", "list")
    assert words(nervous_cli.TRASH_BY_TASK).replace("TASK", task_id) in out
    assert "{" not in out and "your Neuro agent" in out
    assert o.nsf("trash", "restore", entry["entry"])[0] == 0
    assert digest(o.ws / "notes.txt") == held


# ---- restore refuses ------------------------------------------------------------------------------------------------
def test_restore_refuses_when_something_is_there_now_and_overwrites_nothing(owner):
    o = owner
    o.grant()
    (o.ws / "notes.txt").write_text("old")
    entry = o.remove("notes.txt")
    (o.ws / "notes.txt").write_text("new")
    code, _, err = o.nsf("trash", "restore", entry)
    assert code == 2 and "notes.txt exists in the folder now" in err and "nothing is ever overwritten" in err
    assert (o.ws / "notes.txt").read_text() == "new"
    assert (o.ws / cli_level.TRASH / entry / "notes.txt").read_text() == "old"


@pytest.mark.parametrize("name", ["1700000000000-zzzzzz", "../../etc", "notes.txt", "1-abcdef"])
def test_restore_refuses_a_name_that_is_no_entry_of_an_allowed_folder(owner, name):
    o = owner
    o.grant()
    code, _, err = o.nsf("trash", "restore", name)
    assert code == 2 and ("no trash entry" in err or "not the name" in err), err


def test_restore_refuses_outside_every_folder_of_a_grant_and_reads_past_grants(owner, tmp_path):
    o = owner
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    (elsewhere / "x.txt").write_text("x")
    stray = o.remove("x.txt", root=elsewhere)                    # a trash in a folder never granted
    code, _, err = o.nsf("trash", "restore", stray)
    assert code == 2 and "no folder was ever allowed" in err
    gid = o.grant()
    code, _, err = o.nsf("trash", "restore", stray)
    assert code == 2 and "no trash entry" in err and not (elsewhere / "x.txt").exists()
    code, _, err = o.nsf("trash", "list", str(elsewhere))
    assert code == 2 and "is not the folder of a files grant you made" in err
    code, _, err = o.nsf("trash", "restore", stray, "--place", str(elsewhere))
    assert code == 2 and "is not the folder of a files grant you made" in err
    # a past grant: revoked, its folder's trash is still listed and restored
    (o.ws / "kept.txt").write_text("kept")
    entry = o.remove("kept.txt")
    assert o.nsf("revoke", gid)[0] == 0
    assert [e["entry"] for e in o.json("trash", "list")[0]["entries"]] == [entry]
    assert o.nsf("trash", "restore", entry, "--place", gid)[0] == 0 and (o.ws / "kept.txt").read_text() == "kept"


@pytest.mark.parametrize("to", ["../escape.txt", "../../escape.txt", "/tmp/escape.txt", ".nervous-trash/x"])
def test_an_entry_whose_recorded_original_path_leaves_the_grant_is_refused(owner, to):
    o = owner
    o.grant()
    name = "1800000000000-abc123"
    entry = o.ws / cli_level.TRASH / name / "escape.txt"
    entry.parent.mkdir(parents=True)
    entry.write_text("planted")
    task_id = act_task(o.db, "Remove escape.txt from my workspace")
    undo = [{"undo": "move_path", "from": f"{cli_level.TRASH}/{name}/{to}", "to": to}]
    with store.write(o.db):
        o.db.execute("UPDATE web_tasks SET status='completed', result=? WHERE id=?",
                     (json.dumps({"action": {"undo": undo}}), task_id))
    (listed,) = o.json("trash", "list")
    assert [(e["entry"], e["problem"], e["path"]) for e in listed["entries"]] == [(name, "outside", None)]
    code, _, err = o.nsf("trash", "restore", name)
    assert code == 2 and "the recorded original path leaves the folder" in err
    assert entry.read_text() == "planted" and not (o.ws.parent / "escape.txt").exists()
    assert not (o.ws / "escape.txt").exists()


def test_a_record_that_disagrees_with_the_trash_is_refused(owner):
    o = owner
    o.grant()
    (o.ws / "notes.txt").write_text("n")
    name = o.remove("notes.txt")
    task_id = act_task(o.db, "Remove notes.txt from my workspace")
    undo = [{"undo": "move_path", "from": f"{cli_level.TRASH}/{name}/other.txt", "to": "other.txt"}]
    with store.write(o.db):
        o.db.execute("UPDATE web_tasks SET status='completed', result=? WHERE id=?",
                     (json.dumps({"action": {"undo": undo}}), task_id))
    code, _, err = o.nsf("trash", "restore", name)
    assert code == 2 and "the record of the task and the trash disagree" in err
    assert not (o.ws / "notes.txt").exists() and not (o.ws / "other.txt").exists()


# ---- empty -----------------------------------------------------------------------------------------------------------
def test_empty_deletes_only_entries_older_than_the_days_given(owner):
    o = owner
    o.grant()
    for name in ("old.txt", "mid.txt", "new.txt"):
        (o.ws / name).write_text(name)
    old = o.remove("old.txt", at=o.clock() - 10 * DAY)
    mid = o.remove("mid.txt", at=o.clock() - 3 * DAY)
    new = o.remove("new.txt", at=o.clock() - 60)
    out = o.json("trash", "empty", "--older-than", "5", "--yes")
    assert out["deleted"][0]["entries"] == [old]
    assert sorted(p.name for p in (o.ws / cli_level.TRASH).iterdir()) == sorted([mid, new])
    code, said, _ = o.nsf("trash", "empty", "--older-than", "30", "--yes")
    assert code == 0 and "Nothing in the trash of" in said and "older than 30 days" in said
    code, said, _ = o.nsf("trash", "empty", "--older-than", "1", "--yes")
    assert code == 0 and f"Deleted for good from the trash of {os.path.realpath(o.ws)}: 1 entry older than 1 day " \
                         f"({mid})." in said
    assert [p.name for p in (o.ws / cli_level.TRASH).iterdir()] == [new]
    code, _, err = o.nsf("trash", "empty", "--older-than", "-1", "--yes")
    assert code == 2 and "0 or more" in err


def test_empty_asks_at_a_terminal_and_never_deletes_without_a_yes(owner, monkeypatch):
    o = owner
    o.grant()
    (o.ws / "a.txt").write_text("a")
    entry = o.remove("a.txt", at=o.clock() - 2 * DAY)
    code, _, err = o.nsf("trash", "empty", "--older-than", "1")       # no terminal (pytest's stdin), no --yes
    assert code == 2 and "--yes" in err and (o.ws / cli_level.TRASH / entry).exists()

    class Terminal:
        def __init__(self, answer):
            self.answer = answer

        def isatty(self):
            return True

        def readline(self):
            return self.answer
    monkeypatch.setattr("sys.stdin", Terminal("no\n"))
    code, out, err = o.nsf("trash", "empty", "--older-than", "1")
    assert code == 0 and "Nothing was deleted." in out and "cannot be put back" in err
    assert (o.ws / cli_level.TRASH / entry).exists()
    monkeypatch.setattr("sys.stdin", Terminal("yes\n"))
    assert o.nsf("trash", "empty", "--older-than", "1")[0] == 0
    assert not (o.ws / cli_level.TRASH / entry).exists()


class _Terminal:
    def __init__(self, answer):
        self.answer = answer

    def isatty(self):
        return True

    def readline(self):
        return self.answer


def test_empty_offers_skipping_its_approval_and_once_skipped_empties_without_asking_and_says_so(owner, monkeypatch):
    """The owner's standing choice about approvals (instance/approvals.py, type trash.empty): the prompt offers it,
    answering skip saves it and empties; the next empty asks nothing and says it was allowed by the standing choice;
    `nsf approvals ask trash.empty` asks again; a choice about another type changes nothing here."""
    from neuroscifi.instance import approvals
    o = owner
    o.grant()
    for name in ("a.txt", "b.txt", "c.txt"):
        (o.ws / name).write_text(name)
    first = o.remove("a.txt", at=o.clock() - 2 * DAY)
    approvals.choose(o.db, "memory.forget", True, "console", T0)              # control: another type changes nothing
    monkeypatch.setattr("sys.stdin", _Terminal("no\n"))
    code, out, err = o.nsf("trash", "empty", "--older-than", "1")
    assert code == 0 and "Nothing was deleted." in out
    assert "Skip the approval on these going forward (what it allows cannot be undone): answer skip." in err
    monkeypatch.setattr("sys.stdin", _Terminal("skip\n"))
    assert o.nsf("trash", "empty", "--older-than", "1")[0] == 0
    assert not (o.ws / cli_level.TRASH / first).exists()
    assert approvals.skipped(o.db, "trash.empty")["surface"] == "cli"
    second = o.remove("b.txt", at=o.clock() - 2 * DAY)
    monkeypatch.setattr("sys.stdin", _Terminal(""))                            # nothing would be typed: not asked
    code, out, err = o.nsf("trash", "empty", "--older-than", "1")
    assert code == 0 and nervous_cli.TRASH_ALLOWED in out and "Delete" not in err
    assert nervous_cli.TRASH_ALLOWED == f"Not asked: {approvals.allowed_note('trash.empty')}."
    assert not (o.ws / cli_level.TRASH / second).exists()
    approvals.choose(o.db, "trash.empty", False, "cli", T0 + 1)
    third = o.remove("c.txt", at=o.clock() - 2 * DAY)
    monkeypatch.setattr("sys.stdin", _Terminal("no\n"))
    code, out, _ = o.nsf("trash", "empty", "--older-than", "1")
    assert code == 0 and "Nothing was deleted." in out and (o.ws / cli_level.TRASH / third).exists()


# ---- links planted in the trash ----------------------------------------------------------------------------------------
@pytest.fixture
def outside(tmp_path):
    place = tmp_path / "outside"
    place.mkdir()
    (place / "secret.txt").write_text("secret")
    (place / "1700000000000-aaaaaa").mkdir()
    (place / "1700000000000-aaaaaa" / "x.txt").write_text("x")
    return place


def test_a_link_planted_as_an_entry_is_never_followed(owner, outside):
    o = owner
    o.grant()
    trash = o.ws / cli_level.TRASH
    trash.mkdir()
    (trash / "1700000000000-bbbbbb").symlink_to(outside)                 # an entry that is a link to a folder
    (trash / "1700000000000-cccccc").mkdir()
    (trash / "1700000000000-cccccc" / "notes.txt").symlink_to(outside / "secret.txt")     # a link inside an entry
    (listed,) = o.json("trash", "list")
    got = {e["entry"]: (e["path"], e["kind"], e["problem"]) for e in listed["entries"]}
    assert got == {"1700000000000-bbbbbb": (None, "link", "not_a_folder"),
                   "1700000000000-cccccc": ("notes.txt", "link", None)}
    assert "secret" not in json.dumps(listed)
    code, _, err = o.nsf("trash", "restore", "1700000000000-bbbbbb")
    assert code == 2 and "a link or a file, not an entry" in err and not (o.ws / "x.txt").exists()
    assert o.nsf("trash", "restore", "1700000000000-cccccc")[0] == 0     # the link itself moves back, unfollowed
    assert (o.ws / "notes.txt").is_symlink() and os.readlink(o.ws / "notes.txt") == str(outside / "secret.txt")
    (o.ws / "notes.txt").unlink()
    (trash / "1700000000000-cccccc").mkdir()
    (trash / "1700000000000-cccccc" / "dir").symlink_to(outside)
    assert o.nsf("trash", "empty", "--older-than", "0", "--yes")[0] == 0
    assert list(trash.iterdir()) == []                                    # the links went, and only they
    assert (outside / "secret.txt").read_text() == "secret" and (outside / "1700000000000-aaaaaa" / "x.txt").exists()


def test_a_trash_folder_that_is_a_link_is_never_read(owner, outside):
    o = owner
    o.grant()
    (o.ws / cli_level.TRASH).symlink_to(outside)
    for argv in (("trash", "list"), ("trash", "restore", "1700000000000-aaaaaa"),
                 ("trash", "empty", "--older-than", "0", "--yes")):
        code, out, err = o.nsf(*argv)
        assert code == 2 and "is a link or a file, so it is never read" in err, (argv, out, err)
    assert (outside / "1700000000000-aaaaaa" / "x.txt").read_text() == "x" and (outside / "secret.txt").exists()
    assert not (o.ws / "x.txt").exists()


def test_a_link_on_the_way_to_the_original_path_is_not_followed_at_restore(owner, outside):
    o = owner
    o.grant()
    (o.ws / "sub").mkdir()
    (o.ws / "sub" / "deep.txt").write_text("deep")
    entry = o.remove("sub/deep.txt")
    (o.ws / "sub").rmdir()
    (o.ws / "sub").symlink_to(outside)                                    # the original folder is now a link out
    code, _, err = o.nsf("trash", "restore", entry)
    assert code == 2, err
    assert not (outside / "deep.txt").exists() and (o.ws / cli_level.TRASH / entry / "sub" / "deep.txt").exists()


# ---- never reachable from a task, the model, a skill or the mesh -------------------------------------------------------
TRASH_FUNCTIONS = ("trash_empty", "trash_restore", "trash_due")


def test_only_the_owner_command_calls_the_trash_functions():
    """Scan every product module: the trash functions are defined in levels/cli.py and called only from nervous/cli.py's
    `_cmd_trash` (an owner command at a terminal); no HTTP route, tool, skill, mesh or task module names them."""
    callers = {}
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC).as_posix()
        text = path.read_text()
        if any(name in text for name in TRASH_FUNCTIONS) and rel != "nervous/levels/cli.py":
            callers[rel] = text
    # Day 1 package 6b: the console's Trash page lists and restores through nervous/cli.py's page functions, and no page
    # can empty the trash: the name below is the route's own handler, and nothing of levels/cli.py is called from there
    console = callers.pop("console/server.py")
    assert set(re.findall(r"\w*trash_(?:empty|restore|due)\w*", console)) == {"_trash_restore"}
    assert "cli_level" not in console and "levels" not in console
    assert set(callers) == {"nervous/cli.py"}, set(callers)
    tree_ = ast.parse(callers["nervous/cli.py"])
    using = {node.name for node in ast.walk(tree_) if isinstance(node, ast.FunctionDef)
             and any(isinstance(n, ast.Attribute) and n.attr in TRASH_FUNCTIONS for n in ast.walk(node))}
    assert using == {"_cmd_trash"}
    # v1: one page module prints the owner's own command (`nsf nervous trash restore ENTRY`) beside a removal's note,
    # as words for the owner to type at a terminal; it may name no route, and no other page names the trash at all
    printed = SRC / "presence" / "web" / "answer-model.mjs"
    for path in sorted(SRC.rglob("*.mjs")) + sorted(SRC.rglob("*.js")) + sorted(SRC.rglob("*.html")):
        text = path.read_text()
        if path == printed:
            # the command it prints, and the trash folder's name in the note it reads the entry from
            assert {m.strip() for m in re.findall(r"nervous[/_ -]trash[ a-z]*", text)} == {"nervous trash restore",
                                                                                           "nervous-trash"}, path
            assert not re.search(r"trash_(empty|restore)|/api/[^'\"`\s]*trash", text), path
            continue
        assert not re.search(r"nervous[/_ -]trash|trash_(empty|restore)", text), path
    level = (SRC / "nervous" / "levels" / "cli.py").read_text()
    provider = level.split("class CliProvider", 1)[1]
    assert not any(name + "(" in provider for name in TRASH_FUNCTIONS)  # the level itself only moves to the trash


def test_no_tool_or_verb_reaches_the_trash():
    from neuroscifi.inference import tools
    names = {t.name for t in tools.TOOLS}
    tools_of_a_task = set(channels.registry(None, hooks=None).tools)
    assert tools_of_a_task == {"observe", "act", "finish"}
    assert not any("trash" in n or "empty" in n for n in names | tools_of_a_task)
    assert "trash" not in " ".join(cli_level.FILE_OPS + tuple(cli_level.HOW_KIND)) and \
        all("trash" not in h and "empty" not in h for hows in vocab.VERB_HOWS.values() for h in hows)
    assert "trash" not in (SRC / "webcortex" / "mcp.py").read_text()
    console = (SRC / "console" / "server.py").read_text()           # the owner's page: list, restore, put back; no emptying
    assert set(re.findall(r'"(trash[\w/-]*)"', console)) == {"trash", "trash/restore", "trash/put-back"}
    assert "trash empty" not in console and "trash_empty" not in console
    assert "trash" not in (SRC / "pocket" / "server.py").read_text()
