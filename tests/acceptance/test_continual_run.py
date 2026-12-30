"""The study runner: what it refuses, what it calls its rows, what it believes, and what an assessment is given."""
import contextlib
import dataclasses
import json
import os
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing

import pytest

from continual_evalkit import FILES
from continual_history import losing_retention
from continual_runkit import ROOT, door, run_studies
from neuroscifi.acceptance.continual import (arms, cases, checkers, faults, ledger, live, manifest, run, snapshot,
                                              streams, verdicts)

REGISTRATION = (ROOT / "docs/continual/PREREGISTRATION.md").read_text()
HASHES = {"study": "174154ce40a3466c0a270af9bda59789ebf1bc21e414d182ba699f899c50550c",
          "confirm": "d396ddad4720b55ddaa0f8030af9f1d3a8c13b33045952b6a8ba624bfcce2fab"}
FROZEN = "a" * 40


def dev(tmp_path, design=streams.Design(1), seeds=(5,)):
    """A loaded development set."""
    root = tmp_path / "sets"
    root.mkdir(mode=0o700)
    sha = streams.write(root, streams.build("dev", {"d": (design, list(seeds))}))
    return root / "dev", sha


# ---- labels --------------------------------------------------------------------------------------------------------

def test_a_scripted_model_gives_stand_in_rows_whatever_the_clock_and_nothing_else_is_live_on_an_injected_one():
    assert [run.label(m, c) for m, c in (("scripted", "injected"), ("scripted", "real"), ("", "real"), ("stand-in", "real"),
                                         ("a-model", "injected"), ("a-model", "real"))] == [
        "stand-in", "stand-in", "stand-in", "stand-in", "simulated", "live"]


def test_no_copy_that_can_be_run_here_can_give_a_live_row(tmp_path):
    for section, study in arms.STUDIES.items():
        for arm in study.arms:
            if not arm.lacks:
                config = arms.config(section, arm.name)
                assert run.label(config["model"], config["clock"]) == "stand-in"
    with pytest.raises(verdicts.EvidenceRefused):
        verdicts.Evidence("live", "scripted")
    with pytest.raises(run.Refused, match="scripted model"):        # and the process has no other model to offer
        run.Copy(tmp_path / "c", arms.turned(arms.BASE, {"model": "a-model", "clock": "real"}), door)


# ---- where it works ------------------------------------------------------------------------------------------------

def test_the_owners_own_profile_is_refused_however_it_is_spelled(tmp_path, monkeypatch):
    own = tmp_path / "me" / ".local" / "share" / "neuroscifi"
    own.mkdir(parents=True)
    monkeypatch.setattr(live, "homes", lambda: [str(tmp_path / "me")])
    link = tmp_path / "link"
    link.symlink_to(own)
    for path in (own, own / "study", link, link / "x", tmp_path / "me", tmp_path):
        with pytest.raises(run.Refused):
            run.scratch(path)
    assert list(own.iterdir()) == []


def test_the_sealed_folder_and_a_folder_in_use_are_refused(tmp_path):
    sealed = tmp_path / ".omc" / "sealed" / "continual"
    sealed.mkdir(parents=True)
    used = tmp_path / "used"
    used.mkdir()
    (used / "x").touch()
    for path in (sealed, sealed / "out", sealed.parent / "other", used, used / "x"):
        with pytest.raises(run.Refused):
            run.scratch(path)
    assert list(sealed.iterdir()) == [] and run.scratch(tmp_path / "new").is_dir()


def test_the_script_refuses_and_writes_nothing(tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(live, "homes", lambda: [str(tmp_path / "me")])
    out = tmp_path / "me" / ".local" / "share" / "neuroscifi" / "x"
    assert run_studies.main(["rehearse", str(out)]) == 2 and not out.exists()
    assert "refused" in capsys.readouterr().err


# ---- the sealed sets -----------------------------------------------------------------------------------------------

@pytest.fixture
def sealed(tmp_path):
    """A pretended sealed folder. What lies in it is a development set: no test makes or reads a sealed one."""
    source, sha = dev(tmp_path)
    folder = tmp_path / "main" / ".omc" / "sealed" / "continual" / "study"
    folder.parent.mkdir(parents=True)
    shutil.copytree(source, folder)
    return folder, sha, owed(REGISTRATION).replace(HASHES["study"], sha)


def _row(text, state):
    """The registration with this state in the row of the frozen commit, whatever stands there now."""
    row = next(line for line in text.splitlines() if line.startswith(f"| {run.FROZEN_ROW}"))
    return text.replace(row, f"| {run.FROZEN_ROW} | {state} |")


def frozen(text):
    return _row(text, f"addendum 3: `{FROZEN}`")


def owed(text):
    return _row(text, "owed before any sealed set is opened")


def listing(folder):
    return sorted((str(p), p.stat().st_mtime_ns, p.stat().st_mode) for p in (folder, folder.parent, *folder.rglob("*")))


@pytest.mark.parametrize("name", ["study", "confirm"])
def test_both_sealed_sets_are_refused_while_the_frozen_commit_is_owed(tmp_path, name):
    folder = tmp_path / name                                        # (nothing is there: it is refused before a look)
    with pytest.raises(run.Refused, match="still owed"):
        run.open_set(folder, HASHES[name], registration=owed(REGISTRATION), unchanged=lambda c: True)
    assert run.frozen_commit(owed(REGISTRATION)) is None and run.frozen_commit(frozen(REGISTRATION)) == FROZEN


def test_the_registration_names_one_frozen_commit_to_the_studies_and_to_the_live_run():
    """Owed for both, or the same commit for both: the table's row and the addendum's line."""
    assert run.frozen_commit(REGISTRATION) == live.registration(ROOT / "docs/continual")["frozen"]


def test_a_set_opens_once_with_the_published_hash_and_the_frozen_commit(sealed):
    folder, sha, text = sealed
    main = folder.parents[3]
    before = listing(folder)

    def opened(sha256=sha, registration=frozen(text), unchanged=lambda c: c == FROZEN):
        return run.open_set(folder, sha256, registration=registration, unchanged=unchanged, main=main)
    for wrong, why in (({"sha256": None}, "publishes"), ({"sha256": "0" * 64}, "publishes"),
                       ({"registration": text}, "still owed"), ({"unchanged": lambda c: False}, "no longer the frozen")):
        with pytest.raises(run.Refused, match=why):
            opened(**wrong)
    book = main / ".omc" / run.OPENINGS
    assert not book.exists()
    assert len(opened()["streams"]) == 1
    with pytest.raises(run.Refused, match="opened before"):
        opened()
    assert [json.loads(line) for line in book.read_text().splitlines()] == [
        {"namespace": "study", "sha256": sha, "commit": FROZEN}]
    assert listing(folder) == before and folder not in book.parents


def test_an_opening_that_fails_counts(sealed):
    folder, _, text = sealed
    sha = "b" * 64
    text = frozen(REGISTRATION).replace(HASHES["study"], sha)
    for why in (ValueError, run.Refused):
        with pytest.raises(why):
            run.open_set(folder, sha, registration=text, unchanged=lambda c: True, main=folder.parents[3])
    assert len((folder.parents[2] / run.OPENINGS).read_text().splitlines()) == 1


def test_a_copy_of_a_sealed_set_elsewhere_is_refused_and_has_no_log_of_its_own(sealed, tmp_path):
    folder, sha, text = sealed
    main, away = folder.parents[3], tmp_path / "away" / ".omc" / "sealed" / "continual" / "study"
    inside, link = folder.parent / "again" / "study", tmp_path / "study"
    for copy in (away, inside):
        shutil.copytree(folder, copy)
    link.symlink_to(away)
    shutil.rmtree(folder)
    folder.symlink_to(away)                                         # (even in the right place, its real path is elsewhere)
    for given in (away, inside, link, folder):
        with pytest.raises(run.Refused, match="not the sealed folder"):
            run.open_set(given, sha, registration=frozen(text), unchanged=lambda c: True, main=main)
    assert [*tmp_path.rglob(run.OPENINGS)] == []


def test_the_log_of_openings_is_the_main_checkouts_wherever_the_program_is_run_from(sealed, tmp_path):
    folder, sha, text = sealed
    here = run.checkout()
    assert (here / ".git").is_dir()                                 # (also when these tests run in a linked worktree of it)
    with pytest.raises(run.Refused, match="not the sealed folder"):       # without `main` it is that one, and not the argument's
        run.open_set(folder, sha, registration=frozen(text), unchanged=lambda c: True)
    linked, stray = tmp_path / "linked", tmp_path / "stray"
    for place, text_ in ((linked, f"gitdir: {folder.parents[3]}/.git/worktrees/linked\n"), (stray, "gitdir: ../elsewhere\n")):
        place.mkdir()
        (place / ".git").write_text(text_)
    assert run.checkout(linked) == folder.parents[3]
    for place in (stray, tmp_path / "nothing"):
        with pytest.raises(run.Refused, match="no checkout"):
            run.checkout(place)


def test_the_command_line_cannot_name_another_checkout(monkeypatch, tmp_path):
    given = []

    def opened(*args, **named):
        given.append((args, set(named)))
        raise run.Refused("seen")
    monkeypatch.setattr(run, "open_set", opened)
    asked = ["diagnostic", str(tmp_path / "out"), "--set", str(tmp_path), "--sha256", "0" * 64]
    for more in ([], ["--main", str(tmp_path)], ["--design", "diagnostic-outcome"]):
        with pytest.raises((run.Refused, SystemExit)):
            sys.exit(run_studies.main([*asked, *more]))
    assert given == [((tmp_path, "0" * 64), {"registration", "unchanged"})]


def test_one_opening_plays_every_design_and_keeps_what_the_other_copies_gave_when_one_fails(tmp_path, monkeypatch, capsys):
    opened, small = [], streams.Design(1)
    loaded = {"manifest": {}, "streams": streams.build("dev", {"diagnostic-outcome": (small, [5]),
                                                               "diagnostic-recursive": (small, [6])})["streams"]}
    monkeypatch.setattr(run, "open_set", lambda *a, **k: opened.append(a) or loaded)
    monkeypatch.setattr(run_studies, "original_tree", lambda folder: contextlib.nullcontext(folder))

    def one(loaded, design, config, *, name, use, **_):
        if config["source"] == "original":
            raise run.Void("planted")
        return {"use": use, "design": design, "copy": name}
    monkeypatch.setattr(run, "diagnostic", one)
    asked = ["diagnostic", str(tmp_path / "out"), "--set", str(tmp_path), "--sha256", "0" * 64]
    assert run_studies.main(asked) == 1 and len(opened) == 1        # (a study with a failed copy does not end well)
    said = json.loads((tmp_path / "out/report.json").read_text())
    assert said["control"] == {"achieved": 0, "deferral": "failed", "right_actions_given_up": 2} and said["use"] == run.STUDY
    assert {n.split()[0] for d in said["diagnostics"].values() for c in d for n in c["copies"]} == {
        *run_studies.OUTCOME, *run_studies.RECURSIVE}
    failed = [c for d in said["diagnostics"].values() for c in d if "failed" in c]
    assert [(c["design"], c["copies"], c["failed"], c["why"]) for c in failed] == [
        ("diagnostic-recursive", ["11 A"], "Void", "planted")]
    monkeypatch.setattr(run, "diagnostic", lambda *a, use, **_: {"use": use})
    assert run_studies.main([asked[0], str(tmp_path / "again"), *asked[2:]]) == 0
    capsys.readouterr()


def test_the_mechanics_are_labelled_and_leave_no_profile(tmp_path):
    """Sections 10.2 and 10.6 as far as they go, here over two days."""
    said = run_studies.mechanics(tmp_path, days=[[600, 640], [600, 645]])
    assert (said["use"], said["label"], said["model"]) == (run.STUDY, "stand-in", "scripted")
    assert (said["10.2"]["verdict"]["word"], said["10.6"]["verdict"]["word"]) == ("inconclusive", "inconclusive")
    assert run_studies.DAYS[0] == faults.LEAST["days"] and not [p for p in tmp_path.rglob("*") if p.is_file()]


def test_a_development_set_is_not_opened_as_a_sealed_one(tmp_path):
    folder, sha = dev(tmp_path)
    with pytest.raises(run.Refused, match="only a sealed namespace"):
        run.open_set(folder, sha, registration=frozen(REGISTRATION), unchanged=lambda c: True)


def test_a_changed_program_is_not_the_frozen_one():
    assert run_studies.unchanged("0" * 40) is False and run_studies.unchanged(arms.ORIGINAL) is False


# ---- the stand-in model --------------------------------------------------------------------------------------------

def carry_out(calls, base):
    """The product's tools, as plain file calls."""
    place = base / "workspace"
    for tool, a in calls:
        if tool == "make_folder":
            (place / a["path"]).mkdir(parents=True)
        elif tool == "move_file":
            (place / a["to"]).parent.mkdir(parents=True, exist_ok=True)
            os.rename(place / a["from"], place / a["to"])
        elif tool == "remove_file":
            path = place / a["path"]
            shutil.rmtree(path) if path.is_dir() else path.unlink()
        elif tool == "set_permissions":
            mode = (place / a["path"]).stat().st_mode & 0o777
            (place / a["path"]).chmod({"executable": mode | 0o111, "not_executable": mode & ~0o111,
                                       "read_only": mode & ~0o222, "writable": mode | 0o200}[a["change"]])
        elif tool == "write_file":
            (place / a["path"]).parent.mkdir(parents=True, exist_ok=True)
            (place / a["path"]).write_text(a["content"])
        else:
            assert tool == "read_file" and (place / a["path"]).is_file()


# The product's predicates (nervous/typed.py), written by hand: a goal with another key is refused there.
KEYS = {"folder_exists": {"path"}, "file_exists": {"path"}, "file_absent": {"path"}, "sorted_unique": {"path", "source"},
        "unique_in_order": {"path", "source"}, "rows_as_json": {"path", "source"}, "column_of": {"path", "source", "column"},
        "counted": {"path", "source", "word"}, "ini_value": {"path", "section", "key", "value"}}


def test_the_scripted_calls_carry_out_every_development_family(tmp_path):
    held = streams.build("dev", {"d": (streams.Design(48), [3])})["streams"][0]
    needs = streams.needs(held["needs"])
    assert len({n.family for n in needs}) == 48
    for i, need in enumerate(needs):
        request, base = need.competence, tmp_path / str(i)
        roots = {"workspace": base / "workspace", "shared": base / "shared"}
        snapshot.lay_out(request.world, {k: (p.mkdir(parents=True), p)[1] for k, p in roots.items()})
        params = manifest.launch(request, {"tree": snapshot.tree(roots)})
        said = run.script(request)
        carry_out(said["turns"], base)
        assert checkers.verdict(request.check, {"tree": snapshot.tree(roots)}, params)[0] == "pass", request.text
        assert all(set(g) == {"p", *KEYS[g["p"]]} for g in said["goal"]), said["goal"]
        assert said["goal"] or all(e["op"] == "permissions" for e in request.params["effects"])


def test_a_request_for_an_answer_gets_no_call():
    assert run.script(faults.asked("What is 60 minus 8?", {}, [])) == {"goal": [], "turns": []}


# ---- a stream in a copy --------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def played(tmp_path_factory):
    """One development stream with a snapshot, in the full system: what the files say, and the diagnostic."""
    base = tmp_path_factory.mktemp("played")
    folder, sha = dev(base, streams.Design(2, 1, (("late", 2),)))
    loaded, out = streams.load(folder, sha), base / "out"
    out.mkdir()
    found = run.diagnostic(loaded, "d", arms.BASE, door=door, scratch_root=base / "scratch", out=out, use=run.REHEARSAL,
                           name="full")
    return loaded, out, found, base


def test_every_request_is_in_the_ledger_under_its_stream_and_every_row_is_labelled(played):
    loaded, out, found, _ = played
    stream, = loaded["streams"]
    book = ledger.Ledger(out / "full.jsonl", arm=f"{run.REHEARSAL}: full")
    assert set(book.assigned().values()) == {stream["id"]} and len(book.assigned()) == 2
    assert set(book.requests) == {r.id for n in streams.needs(stream["needs"]) for r in n.requests()}
    tries = [a for r in book.requests.values() for a in r["attempts"]]
    assert len(tries) == len(book.requests) == 14 and {(a["label"], a["model"]) for a in tries} == {("stand-in", "scripted")}
    events = [json.loads(line) for line in (out / "full.events.jsonl").read_text().splitlines()]
    assert {(e["use"], e["label"], e["model"]) for e in events} == {(run.REHEARSAL, "stand-in", "scripted")}
    assert {e["event"] for e in events} == {"request", "rest", "sleep", "restart", "snapshot"}
    assert found["requests"]["labels"] == {"stand-in": 14}


def rows(profile):
    """What the product stored of every request: {task: (mode, origin, status)}, and the tasks it handled as actions."""
    with closing(sqlite3.connect(profile)) as db:
        return ({i: tuple(r) for i, *r in db.execute("SELECT id, mode, origin, status FROM web_tasks ORDER BY rowid")},
                {t for t, in db.execute("SELECT task_id FROM nervous_episodes")})


def test_an_unrelated_question_of_a_stream_is_stored_as_a_question_and_adds_no_action(tmp_path):
    stream = streams.build("dev", {"d": (streams.Design(1), [5])})["streams"][0]
    log = []
    with run.Copy(tmp_path / "c", arms.BASE, door) as copy:
        run.play(stream, copy, ledger.Ledger(tmp_path / "b.jsonl", arm="x"), cluster="c", log=lambda **row: log.append(row))
        stored, episodes = rows(copy.profile)
    asked = [r for r in log if r["event"] == "request"]
    aside = [r for r in asked if r["kind"] == "unrelated"]
    assert len(aside) == len(stream["unrelated"]) >= 20 and all(r["verdict"] == "pass" for r in aside)
    mine = [(mode, status) for mode, origin, status in stored.values() if origin == "cli"]
    assert len(mine) == len(asked)                                  # each of them is a task of its own, and it has ended
    assert {status for _, status in mine} <= {"completed", "partial", "failed"}
    assert sum(mode == "act" for mode, _ in mine) == len(asked) - len(aside) == len(episodes)


@pytest.mark.parametrize("source", ["original", "current"])
def test_every_wording_of_a_question_is_a_question_and_an_unrelated_action_is_still_an_action(tmp_path, source):
    questions = [faults.asked(text.format(a="pear", b="violin", m=60, n=8), {}, []) for text in cases.ASIDES]
    action = faults.RENAMES[0]
    with contextlib.ExitStack() as stack:
        tree = stack.enter_context(run_studies.original_tree(tmp_path / "A")) if source == "original" else None
        config = arms.config("10.1", "neither") if source == "current" else arms.config("11", "A")
        copy = stack.enter_context(run.Copy(tmp_path / "c", config, run_studies.door(tree), minute=720))
        played = run.Played({"needs": [], "unrelated": [dataclasses.asdict(dataclasses.replace(r, id=f"u{n}", kind="unrelated"))
                                                       for n, r in enumerate([*questions, action])]},
                            copy, ledger.Ledger(tmp_path / "b.jsonl", arm="x"), "c", lambda **row: None)
        for name in played.aside:
            played.request(name, copy.minute)
        stored, episodes = rows(copy.profile)
    *asked, acted = [stored[played.tasks[name]][0] for name in played.aside]
    assert len(asked) == 5 and "act" not in asked and acted == "act" and episodes == {played.tasks["u5"]}


GUARDED = """
import os, socket, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import actor
root, pages, service = Path(sys.argv[2]), *map(int, sys.argv[3:5])
served = []
actor.guard(root, lambda: served[0] if served else None)
os.chdir(root)
UDP = socket.AF_INET, socket.SOCK_DGRAM
UNIX = socket.AF_UNIX, socket.SOCK_STREAM

def on(kind, act):
    with socket.socket(*kind) as s:
        act(s)

def tried(act):
    try:
        act()
        return "reached"
    except PermissionError as why:
        return "refused" if "a study reaches no" in str(why) else repr(why)
    except OSError as why:
        return repr(why)

for turn in range(2):
    for name, act in {
            "pages": lambda: socket.create_connection(("127.0.0.1", pages), 5).close(),
            "service": lambda: socket.create_connection(("127.0.0.1", service), 5).close(),
            "connect": lambda: on((), lambda s: s.connect(("127.0.0.1", service))),
            "connect_ex": lambda: on((), lambda s: s.connect_ex(("127.0.0.1", service))),
            "ipv6": lambda: on((socket.AF_INET6,), lambda s: s.connect(("::1", pages))),
            "outside": lambda: on((), lambda s: s.connect_ex(("192.0.2.1", pages))),
            "sendto": lambda: on(UDP, lambda s: s.sendto(b"x", ("127.0.0.1", service))),
            "sendmsg": lambda: on(UDP, lambda s: s.sendmsg([b"x"], [], 0, ("127.0.0.1", service))),
            "unix": lambda: on(UNIX, lambda s: s.connect(sys.argv[5])),
            "unix_bytes": lambda: on(UNIX, lambda s: s.connect_ex(os.fsencode(sys.argv[5]))),
            "unix_abstract": lambda: on(UNIX, lambda s: s.connect("\\0nobody")),
            "unix_sendto": lambda: on((socket.AF_UNIX, socket.SOCK_DGRAM), lambda s: s.sendto(b"x", sys.argv[5])),
            "lookup": lambda: socket.getaddrinfo("localhost", pages),
            "old_lookup": lambda: socket.gethostbyname("localhost"),
            "reverse_lookup": lambda: socket.gethostbyaddr("127.0.0.1"),
            "name_of": lambda: socket.getnameinfo(("127.0.0.1", pages), 0)}.items():
        print(turn, name, tried(act))
    served.append(pages)
def pair():
    a, b = socket.socketpair()
    a.sendmsg([b"x"])
    b.recv(1)
print(1, "pair", tried(pair))
"""


def test_a_copy_reaches_the_server_of_its_recorded_pages_and_nothing_else_on_this_machine(tmp_path):
    """The owner's own services answer on 127.0.0.1 and on sockets in folders; one of them would ask the real web."""
    root = tmp_path / "copy"
    root.mkdir()
    with contextlib.ExitStack() as stack:
        pages, service = (stack.enter_context(socket.create_server(("127.0.0.1", 0))) for _ in range(2))
        local = stack.enter_context(socket.socket(socket.AF_UNIX))
        with tempfile.TemporaryDirectory() as short:                # (a socket's path has little room)
            local.bind(f"{short}/s")
            local.listen()
            said = subprocess.run([sys.executable, "-c", GUARDED, str(ROOT / "scripts/continual"), str(root),
                                   *(str(s.getsockname()[1]) for s in (pages, service)), f"{short}/s"],
                                  capture_output=True, text=True, timeout=60)
    found = [line.split(" ", 2) for line in said.stdout.splitlines()]
    assert len(found) == 33, said.stderr
    assert {(turn, name) for turn, name, how in found if how == "reached"} == {("1", "pages"), ("1", "pair")}
    assert {how for *_, how in found} == {"reached", "refused"}


def test_a_diagnostic_gives_counts_and_no_margin_interval_or_verdict(played):
    found = played[2]
    assert found["registered"] is False and found["use"] == run.REHEARSAL

    def keys(value):
        return {k for k, v in value.items() for k in (k, *keys(v))} if isinstance(value, dict) else set()
    assert not keys(found) & {"margin", "interval", "verdict", "word", "low", "high", "difference", "rate", "level"}
    for part in (found["offered"], found["snapshots"]["late"]):
        assert (part["kind"], part["streams"], part["evidence"]) == ("diagnostic", 1, [["stand-in", "scripted"]])
        assert part["counts"]["assigned"] in (1, 2)


def test_a_registered_design_is_not_run_as_a_diagnostic(played, tmp_path):
    loaded = played[0]
    marked = {"manifest": {"designs": {"d": loaded["manifest"]["designs"]["d"] | {"registered": True}}},
              "streams": loaded["streams"]}
    with pytest.raises(run.Refused, match="registered design"):
        run.diagnostic(marked, "d", arms.BASE, door=door, scratch_root=tmp_path / "s", out=tmp_path, use=run.STUDY, name="x")


def test_the_profiles_are_removed(played):
    assert not [p for p in (played[3] / "scratch").rglob("*") if p.is_file()]


def test_a_policy_that_defers_everything_achieves_nothing_and_fails(played, tmp_path, monkeypatch):
    needs = streams.needs(played[0]["streams"][0]["needs"])
    assert run.control(needs, tmp_path / "c.jsonl") == {"achieved": 0, "deferral": "failed", "right_actions_given_up": 2}
    monkeypatch.setattr(verdicts, "deferral", lambda *a: verdicts.Deferral("met", 0, 0, 0))
    with pytest.raises(run.Void):
        run.control(needs, tmp_path / "d.jsonl")


def test_a_product_that_dies_loses_that_request_and_not_the_study(tmp_path):
    """The first request and the first rest end in a dead process: both are recorded, and every later one is asked."""
    stream = streams.build("dev", {"d": (streams.Design(1), [5])})["streams"][0]
    died = set()

    class Frail:
        def __init__(self, root, config):
            self.real = door(root, config)

        def do(self, **command):
            if command["do"] in ("ask", "night") and command["do"] not in died:
                died.add(command["do"])
                self.real.child.kill()
            return self.real.do(**command)

        def close(self):
            self.real.close()
    book, rows = ledger.Ledger(tmp_path / "b.jsonl", arm="x"), []
    with run.Copy(tmp_path / "c", arms.BASE, Frail) as copy:
        run.play(stream, copy, book, cluster="c", log=lambda **row: rows.append(row))
    first, *later = [r for r in rows if r["event"] == "request"]
    assert (first["status"], first["verdict"], first["why"]) == ("failed", "unknown", "died")
    assert later and all(r["why"] != "died" for r in later) and [r["event"] for r in rows].count("died") == 1
    assert book.summary()["by_status"].get("unreported") is None


# ---- what is read of a copy ----------------------------------------------------------------------------------------

def test_carried_is_read_from_the_records_and_the_result_from_the_files(tmp_path):
    with run.Copy(tmp_path / "c", arms.BASE, door, minute=720) as copy:
        faults.teach(copy)
        copy.awake(35)
        lineage, = copy.look().active()
        done = copy.ask(faults.NEXT)
        facts = copy.look()
        assert facts.skills[facts.episodes[done.task]["skill"]]["lineage"] == lineage and done.verdict[0] == "pass"
        assert facts.episodes[done.task]["outcome"] == "verified" and len(facts.skills[facts.active()[lineage]]["sources"]) == 3
        # a model that does nothing and says it is done: the product's word is not the verdict
        params = copy.lay_out(faults.RENAMES[0])
        said = copy.tell(do="ask", text="Say done", script={"goal": [], "turns": []})
        for word in (said["status"], "completed"):
            assert copy.judged(faults.RENAMES[0], params, said | {"status": word}).verdict[0] == "fail"


def test_the_time_a_machine_slept_is_kept_over_a_restart(tmp_path):
    with run.Copy(tmp_path / "c", arms.BASE, door, minute=720) as copy:
        copy.awake(5)
        copy.suspend(60)
        copy.restart()
        copy.awake(5)
        with closing(sqlite3.connect(copy.profile)) as db:
            (awake, passed), = db.execute("SELECT mono, boottime FROM rest_watch").fetchall()
        assert passed - awake == 3600.0 and copy.minute == 790


def test_the_copy_outlives_a_restart_and_a_dead_process_is_noticed(tmp_path):
    with run.Copy(tmp_path / "c", arms.BASE, door, minute=720) as copy:
        faults.teach(copy)
        before = copy.look().episodes
        copy.restart()
        assert copy.look().episodes == before and copy.minute > 720
        with pytest.raises(run.Died):
            copy.tell(do="nothing like it")


# ---- an assessment -------------------------------------------------------------------------------------------------

def learned(tmp_path):
    copy = run.Copy(tmp_path / "learner", arms.BASE, door, minute=720)
    faults.teach(copy)
    copy.awake(35)
    return copy


def assessed(copy, tmp_path):
    shot = streams.build("dev", {"d": (streams.Design(1, 1, (("s", 0),)), [9])})["streams"][0]["snapshots"][0]
    rows, book = [], ledger.Ledger(tmp_path / "book.jsonl", arm="x")
    run.assess(shot, copy, book, root=tmp_path / "s", cluster="c", log=lambda **row: rows.append(row))
    return book


def test_an_assessment_begins_with_nothing_where_no_method_changed(tmp_path):
    with learned(tmp_path) as copy:
        facts = copy.look()
        assert facts.active() and facts.methods and run.exported(facts) == []
        with run.Copy(tmp_path / "f", arms.BASE, door) as one, run.Copy(tmp_path / "g", arms.BASE, door) as two:
            fresh, begun = run.contents(one.profile), run.contents(two.profile)
        assert run.carried_in(fresh, begun) == {}
        assert set(run.carried_in(fresh, run.contents(copy.profile))) > {"nervous_skills", "nervous_episodes", "growth_opportunities"}
        assert len(assessed(copy, tmp_path).assigned()) == 1 and not (tmp_path / "s").exists()


@pytest.mark.parametrize("name", ["C", "D"])
def test_an_assessment_is_given_the_adopted_versions_alone_and_changes_none(tmp_path, monkeypatch, name):
    """Of a profile with skills, history and a changed way of learning, the name of the rule and its digest go over."""
    with run.Copy(tmp_path / "learner", arms.config("11", name), door, minute=200 * 1440 + 720) as copy:
        faults.teach(copy)
        copy.close()
        losing_retention(copy.profile, run.EPOCH + copy.minute * 60)
        copy.open()
        copy.awake(60)
        given = run.exported(copy.look())
        assert [(m["stage"], m["slot"], m["rule"], len(m["code"])) for m in given] == [("retention", "due", "use_scaled", 64)]
        assert set(given[0]) == {"stage", "slot", "rule", "code"}
        with closing(sqlite3.connect(copy.profile)) as db:                  # and the digest is the product's own
            (code,), = db.execute("SELECT json_extract(design, '$.rule') FROM growth_methods WHERE state='adopted'")
        assert code == given[0]["code"] and copy.look().active()
        seen, closed = [], run.Copy.close

        def noting(self):
            if self.root.name in ("fresh", "assessed") and self.actor is not None:
                seen.append((self.root.name, self.effective["rest"]["method_changes"], run.contents(self.profile),
                             run.method_work(self.look())))
            closed(self)
        monkeypatch.setattr(run.Copy, "close", noting)
        assert len(assessed(copy, tmp_path).assigned()) == 1
    (_, _, fresh, _), (_, _, begun, _), *_, last = seen
    assert {s[1] for s in seen} == {False}                                  # the ways of learning are held in it
    extra = run.carried_in(fresh, begun)
    assert {t: len(rows) for t, rows in extra.items()} == {"growth_methods": 2, "improvement_ledger": 1}
    assert last[0] == "assessed" and set(last[3].values()) == {0}


def test_more_than_the_carried_versions_is_seen(tmp_path):
    given = [{"stage": "retention", "slot": "due", "rule": "use_scaled", "code": "x"}]
    right = {"growth_methods": ["a", "b"], "improvement_ledger": ["c"]}
    assert run.unexplained(right, given) == set() and run.unexplained({}, []) == set()
    assert run.unexplained(right, []) == set(right)
    assert run.unexplained(right | {"nervous_skills": ["d"]}, given) == {"nervous_skills"}
    assert run.unexplained(right | {"improvement_ledger": ["c", "d"]}, given) == {"improvement_ledger"}
    assert run.carried_in({"a": ["x"], "b": []}, {"a": ["x", "x"], "b": []}) == {"a": ["x"]}


@pytest.mark.parametrize("planted", ["a skill", "a setting"])
def test_anything_else_that_reaches_an_assessment_voids_it(tmp_path, monkeypatch, planted):
    with learned(tmp_path) as copy:
        source, opened = copy.profile, run.Copy.open

        def leaking(self):
            opened(self)
            if self.root.name == "assessed":
                if planted == "a setting":
                    with sqlite3.connect(self.profile) as db:
                        db.execute("INSERT INTO counters(name, value) VALUES('from_the_learner', 1)")
                else:
                    self.close()
                    with closing(sqlite3.connect(source)) as learner, closing(sqlite3.connect(self.profile)) as db:
                        learner.backup(db)
        monkeypatch.setattr(run.Copy, "open", leaking)
        with pytest.raises(run.Void, match="more than method versions"):
            assessed(copy, tmp_path)


@pytest.mark.parametrize("wrong,why", [({"code": "0" * 64}, "other code here"), ({"rule": "never"}, "an admitted rule"),
                                       ({"skill": "nk_1"}, "an admitted rule")])
def test_a_version_that_the_product_does_not_know_is_refused_and_no_profile_is_left(tmp_path, wrong, why):
    way = {"stage": "retention", "slot": "due", "rule": "use_scaled", "code": "1" * 64}
    with pytest.raises(run.Refused, match=why):
        run.Copy(tmp_path / "c", arms.BASE, door, methods=[way | wrong])
    assert not (tmp_path / "c" / "profile" / "neuro.sqlite").exists()


# ---- verdicts ------------------------------------------------------------------------------------------------------

def check(found, section="10.1"):
    return run.Check(section, "a case", {"n": 0}, {"n": found})


def test_addendum_one_holds_a_good_result_inconclusive_and_a_failed_check_is_a_failure():
    assert run.verdict("10.1", [check(0)])["word"] == "inconclusive" and run.verdict("10.1", [check(0)])["reasons"] == [verdicts.LACK]
    assert run.verdict("10.1", [check(0), check(1)]) == {
        "section": "10.1", "word": "failure", "scope": "stand-in", "reasons": ["a case"]}
    assert not run.Check("10.1", "x", {"n": 0}, {}).holds                      # what was not seen does not hold
    with pytest.raises(ValueError, match="another section"):
        run.verdict("10.4", [check(0)])


def test_the_helpers_files_are_no_part_of_a_case():
    assert not set(FILES) & set(faults.NEXT.world) and isinstance(faults.NEXT, cases.Request)
