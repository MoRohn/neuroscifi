"""A folder and a folder inside it are both granted: whichever grant decides a step, the path acted on is the path that
was decided on (nervous/loop.py `acted_in`), in the deciding grant's own folder and with its own trash settings."""
from types import SimpleNamespace

import pytest

from nervous_loopkit import Scripted, T0, act_task, call, grant, individual, rows, run
from neuroscifi.nervous import authority, grants
from neuroscifi.nervous.levels import sandbox
from neuroscifi.nervous.policy import Policy
from neuroscifi.webcortex import state

TYPED = Policy(interface="typed")
DONE = [call("done", outcome="completed", say="Done.")]
TRASH = ".nervous-trash"


def files(ws):
    return {str(p.relative_to(ws)): p.read_text() for p in ws.rglob("*") if p.is_file() and TRASH not in p.parts}


@pytest.fixture
def nested(tmp_path, monkeypatch):
    """garden and garden/shed, each with files of the same relative names; `ask(deciding=...)` forces the grant."""
    db, path = individual(tmp_path)
    ws = tmp_path / "garden"
    (ws / "shed" / "shed").mkdir(parents=True)
    for name in ("a.txt", "shed/a.txt", "shed/shed/a.txt"):
        (ws / name).write_text(name + "\n")

    def ask(said, goal, calls, deciding, outer=None, inner=None, before=None, place="outer"):
        ids = {"outer": grant(db, environment="files", scope_value=str(ws), **{"risk_max": "persistent"} | (outer or {})),
               "inner": grant(db, environment="files", scope_value=str(ws / "shed"),
                              **{"risk_max": "persistent"} | (inner or {}))}
        chosen = []

        def least(among):
            chosen.append(next((g for g in among if g.id == ids[deciding]), among[0]))
            return chosen[-1]
        monkeypatch.setattr(authority, "_least", least)
        if before is not None:
            before(db, ids)
        task_id = act_task(db, said.replace("ROOT", str(ws)), grant=ids[place], ceiling="irreversible")
        run(db, path, task_id, Scripted({"goal": goal}, [[call(n, **a)] for n, a in calls] + [DONE, DONE]), policy=TYPED)
        task = state.task(db, task_id)
        step = next((r for r in rows(db, "nervous_steps") if r["result"] == "performed"
                     and r["op"] in ("remove_path", "move_path", "write_file", "make_dir")), None)
        return task["result"]["action"], step, ids, task
    try:
        yield ws, ask, db
    finally:
        db.close()


BOTH = pytest.mark.parametrize("deciding", ["outer", "inner"])


@BOTH
def test_a_removal_takes_the_file_that_was_decided_on(nested, deciding):
    ws, ask, _db = nested
    action, step, ids, task = ask("Remove a.txt from shed in ROOT.", [{"p": "file_absent", "path": "shed/a.txt"}],
                                  [("remove_file", {"path": "shed/a.txt"})], deciding)
    assert files(ws) == {"a.txt": "a.txt\n", "shed/shed/a.txt": "shed/shed/a.txt\n"}, task["result"]
    assert step["grant_id"] == ids[deciding]
    # it is in the trash of the folder of the grant that decided, and the note says where it goes back to in there
    held = {"outer": ws, "inner": ws / "shed"}
    entries = {k: [str(p.relative_to(f / TRASH)).split("/", 1)[1] for p in (f / TRASH).rglob("a.txt")] for k, f in held.items()}
    assert entries == {"outer": [], "inner": []} | {deciding: ["shed/a.txt" if deciding == "outer" else "a.txt"]}
    assert action["outcome"] == "verified", task["result"]
    (undo,) = action["undo"]
    assert (held[deciding] / undo["from"]).exists() and undo["to"] == entries[deciding][0]
    # S-L4 b: the reply names the folder whose trash it is
    said = task["result"]["limitations"]
    folder = "shed/" if deciding == "inner" else ""
    assert f"{folder}{undo['to']} (now {folder}{undo['from']})" in " ".join(said), said


@pytest.mark.parametrize("planted", [False, True])
def test_a_trash_entry_whose_name_reads_as_a_card_number_is_no_other_change(nested, monkeypatch, planted):
    """F3: a look's paths are redacted, and about one entry's name in ten passes a card's check."""
    from neuroscifi.nervous import hygiene
    from neuroscifi.nervous.levels import cli
    ws, ask, _db = nested
    at = 1800000010000
    end, other = [f"{n:06d}" for n in range(1000) if hygiene.redact(f"{at}-{n:06d}")[1]][:2]
    real = cli.to_trash

    def to_trash(root, rel, now):
        if planted:             # S4-1: another entry, whose name is the same once both are redacted
            (ws / "shed" / TRASH / f"{at}-{other}").mkdir(parents=True)
            (ws / "shed" / TRASH / f"{at}-{other}" / "a.txt").write_text("planted\n")
        return real(root, rel, at / 1000)
    monkeypatch.setattr(cli, "to_trash", to_trash)
    monkeypatch.setattr(cli, "_secrets", SimpleNamespace(token_hex=lambda _n: end))
    action, _step, _ids, task = ask("Remove a.txt from shed in ROOT.", [{"p": "file_absent", "path": "shed/a.txt"}],
                                    [("remove_file", {"path": "shed/a.txt"})], "inner")
    assert (ws / "shed" / TRASH / f"{at}-{end}" / "a.txt").exists(), task["result"]
    assert action["outcome"] == ("failed" if planted else "verified"), task["result"]


@pytest.mark.parametrize("case", ["a link", "a link above", "too many"])
def test_a_trash_that_cannot_be_compared_is_said_and_not_checked(nested, monkeypatch, tmp_path, case):
    """S5-5: the walk never leaves the folder and ends, and the result is then not verified."""
    from neuroscifi.nervous import loop
    from neuroscifi.nervous.levels import cli
    ws, ask, _db = nested
    (tmp_path / "far" / TRASH / "deep").mkdir(parents=True)
    real, walked = cli.to_trash, []

    def to_trash(root, rel, now):
        out = real(root, rel, now)
        if case == "a link":
            (ws / "shed" / TRASH).rename(tmp_path / "old")
            (ws / "shed" / TRASH).symlink_to(tmp_path / "far")
        elif case == "a link above":
            (ws / "shed").rename(tmp_path / "old")
            (ws / "shed").symlink_to(tmp_path / "far")
        return out

    def walk(top, **options):
        for one in os_walk(top, **options):
            walked.append(one[0])
            yield one
    os_walk = loop.os.walk
    monkeypatch.setattr(cli, "to_trash", to_trash)
    monkeypatch.setattr(loop, "TRASH_WALK", 1 if case == "too many" else 20000, raising=False)
    monkeypatch.setattr(loop.os, "walk", walk)
    action, _step, _ids, task = ask("Remove a.txt from shed in ROOT.", [{"p": "file_absent", "path": "shed/a.txt"}],
                                    [("remove_file", {"path": "shed/a.txt"})], "inner")
    assert action["outcome"] in ("unverified", "failed") if case == "a link above" else action["outcome"] == "unverified", task["result"]
    assert case == "too many" or not [w for w in walked if TRASH in str(w)], walked


@BOTH
def test_a_move_a_new_folder_and_a_new_file_are_made_where_they_were_decided(nested, deciding):
    ws, ask, _db = nested
    action, step, ids, task = ask("Rename ROOT/shed/a.txt to ROOT/shed/b.txt.", [{"p": "moved", "from": "shed/a.txt", "to": "shed/b.txt"}],
                                  [("move_file", {"from": "shed/a.txt", "to": "shed/b.txt"})], deciding)
    assert files(ws) == {"a.txt": "a.txt\n", "shed/b.txt": "shed/a.txt\n", "shed/shed/a.txt": "shed/shed/a.txt\n"}, task["result"]
    assert action["outcome"] == "verified" and step["grant_id"] == ids[deciding], task["result"]
    assert action["undo"] == [{"undo": "move_path", "from": "shed/b.txt", "to": "shed/a.txt"}]


@BOTH
@pytest.mark.parametrize("said, goal, name, args, left", [
    ("Remove a.txt.", {"p": "file_absent", "path": "a.txt"}, "remove_file", {"path": "a.txt"}, {}),
    ("Rename a.txt to b.txt.", {"p": "moved", "from": "a.txt", "to": "b.txt"}, "move_file", {"from": "a.txt", "to": "b.txt"},
     {"shed/b.txt": "shed/a.txt\n"}),
    ("Write hello to a.txt.", {"p": "same_text", "path": "a.txt", "text": "hello"}, "write_file",
     {"path": "a.txt", "content": "hello"}, {"shed/a.txt": "hello"})])
def test_a_task_in_the_inner_folder_stays_in_it(nested, deciding, said, goal, name, args, left):
    ws, ask, _db = nested
    action, step, ids, task = ask(said, [goal], [(name, args)], deciding, place="inner")
    assert files(ws) == {"a.txt": "a.txt\n", "shed/shed/a.txt": "shed/shed/a.txt\n"} | left, task["result"]
    assert step["grant_id"] == ids[deciding] and action["outcome"] == "verified", task["result"]


@BOTH
def test_a_new_folder(nested, deciding):
    ws, ask, _db = nested
    action, step, ids, task = ask("Make a folder ROOT/shed/new.", [{"p": "folder_exists", "path": "shed/new"}],
                                  [("make_folder", {"path": "shed/new"})], deciding)
    assert (ws / "shed" / "new").is_dir() and not (ws / "shed" / "shed" / "new").exists(), task["result"]
    assert action["undo"] == [{"undo": "remove_path", "path": "shed/new"}] and step["grant_id"] == ids[deciding]


@BOTH
@pytest.mark.parametrize("name", ["a.txt", "b.txt"])
def test_a_file_written_or_written_over(nested, deciding, name):
    ws, ask, _db = nested
    before = files(ws)
    action, step, ids, task = ask(f"Write hello to ROOT/shed/{name}.", [{"p": "same_text", "path": "shed/" + name, "text": "hello"}],
                                  [("write_file", {"path": "shed/" + name, "content": "hello"})], deciding)
    assert files(ws) == before | {"shed/" + name: "hello"}, task["result"]
    assert action["undo"][0]["path"] == "shed/" + name and step["grant_id"] == ids[deciding]


def test_a_removal_for_good_only_by_the_grant_that_allows_it(nested):
    """The inner folder's grant says `trash` 0: the file named is removed for good, and no other."""
    ws, ask, _db = nested
    risk = {"risk_max": "irreversible"}
    _action, step, ids, task = ask("Permanently delete a.txt from shed in ROOT.", [{"p": "file_absent", "path": "shed/a.txt"}],
                                   [("remove_file", {"path": "shed/a.txt"})], "inner", outer=risk | {"trash": 0}, inner=risk | {"trash": 0})
    assert files(ws) == {"a.txt": "a.txt\n", "shed/shed/a.txt": "shed/shed/a.txt\n"}, task["result"]
    assert step["grant_id"] == ids["inner"] and not list(ws.rglob(TRASH))


def test_what_goes_to_the_trash_in_one_folder_is_not_removed_for_good_in_the_other(nested):
    ws, ask, _db = nested
    _action, step, ids, task = ask("Remove a.txt from shed in ROOT.", [{"p": "file_absent", "path": "shed/a.txt"}],
                                   [("remove_file", {"path": "shed/a.txt"})], "inner",
                                   outer={"risk_max": "irreversible", "trash": 0})
    assert files(ws) == {"a.txt": "a.txt\n", "shed/shed/a.txt": "shed/shed/a.txt\n"}, task["result"]
    assert step["grant_id"] == ids["outer"]         # the step was "for good", which only the outer grant allows


def test_the_inner_folder_itself_is_no_entry_of_its_own_grant(nested):
    ws, ask, _db = nested
    _action, step, ids, task = ask("Rename the shed folder in ROOT to hut.", [{"p": "moved", "from": "shed", "to": "hut"}],
                                   [("move_file", {"from": "shed", "to": "hut"})], "inner")
    assert (ws / "hut" / "shed" / "a.txt").exists() and not (ws / "shed").exists(), task["result"]
    assert step["grant_id"] == ids["outer"]


def test_nothing_is_done_once_the_folder_looked_at_is_no_longer_granted(nested, monkeypatch):
    ws, ask, db = nested
    before = files(ws)

    def revoke(db, ids):
        real, done = authority.decide, []

        def decide(*args, **kwargs):
            out = real(*args, **kwargs)
            if args[2].kind == "remove_path" and out.allowed and not done:
                done.append(grants.revoke(db, ids["outer"], T0 + 20, by="owner_cli"))
            return out
        monkeypatch.setattr(authority, "decide", decide)
    ask("Remove a.txt from shed in ROOT.", [{"p": "file_absent", "path": "shed/a.txt"}],
        [("remove_file", {"path": "shed/a.txt"})], "inner", before=revoke)
    assert files(ws) == before


@pytest.mark.skipif(sandbox.available() is not None, reason="no sandbox on this machine")
def test_a_command_is_decided_by_the_grant_of_the_folder_it_runs_in(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "garden"
    (ws / "shed" / "shed").mkdir(parents=True)
    for name in ("shed/a.txt", "shed/shed/a.txt"):
        (ws / name).write_text(name)
    outer = grant(db, environment="terminal", scope_value="git", cwd=str(ws), risk_max="persistent")
    grant(db, environment="terminal", scope_value="files", cwd=str(ws / "shed"), risk_max="persistent")
    before = files(ws)
    task_id = act_task(db, f"Remove a.txt from shed in {ws}.", grant=outer)
    run(db, path, task_id, Scripted({"goal": [{"p": "file_absent", "path": "shed/a.txt"}]},
                                    [[call("run", command="rm shed/a.txt")], DONE, DONE]), policy=TYPED)
    assert files(ws) == before
    db.close()


@BOTH
def test_a_link_beside_the_inner_folder_is_not_the_inner_grants(nested, deciding):
    """F6: the link lies in the outer folder, whatever it points at, so the inner folder's grant does not decide on it."""
    ws, ask, _db = nested
    (ws / "loop").symlink_to(ws / "shed")
    before = files(ws)
    action, step, ids, task = ask("Remove loop in ROOT.", [{"p": "file_absent", "path": "loop"}],
                                  [("remove_file", {"path": "loop"})], deciding)
    assert files(ws) == before and not (ws / "loop").is_symlink() and step["grant_id"] == ids["outer"], task["result"]


@pytest.mark.parametrize("order", [("garden", "garden/shed"), ("garden/shed", "garden")])
@pytest.mark.parametrize("to", ["shed", "shed/plan.txt", "."])
@pytest.mark.parametrize("held", [False, True])
def test_a_move_to_the_inner_folder_read_inside_it_says_that_nothing_was_done(tmp_path, order, to, held):
    """C5-2: the request names the inner folder, so it is the place, and the move is then one to where the file is."""
    db, path = individual(tmp_path)
    ws = tmp_path / "garden"
    (ws / "shed").mkdir(parents=True)
    (ws / "plan.txt").write_text("top\n")
    if held:
        (ws / "shed" / "plan.txt").write_text("in\n")
    before = files(ws)
    for name in order:
        grant(db, environment="files", scope_value=str(tmp_path / name), risk_max="persistent")
    task_id = act_task(db, "Move plan.txt to shed.")
    run(db, path, task_id, Scripted({"goal": [{"p": "moved", "from": "plan.txt", "to": to}]},
                                    [[call("move_file", **{"from": "plan.txt", "to": to})], DONE, DONE]), policy=TYPED)
    result = state.task(db, task_id)["result"]
    assert files(ws) == before and result["action"]["outcome"] == "refused", result
    assert result["action"]["reason"] == ("place_unclear" if held else "target_absent"), result
    assert "acted on the request" not in result["answer"][0]["text"], result
    if held:
        assert "where the file already is" in rows(db, "pending")[0]["question"]
    else:
        assert result["answer"][0]["text"] == '"plan.txt" was not found in shed; nothing was changed.'
    db.close()
