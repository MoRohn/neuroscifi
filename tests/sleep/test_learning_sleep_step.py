"""The learning cycle's night step in Sleep (RECURSIVE R3-A3, spec 10, 15.10, 15.12, 16.4): phase E's learn.N
sub-steps only at learning `propose`, the twin run of whole cycles at `off` and `observe` against the integration
branch before this package, a whole night on a planted history ending with a candidate `eligible` and nothing
applied, Sleep's own checks between sub-steps (foreground, a second tick, a duplicate start, a cancel, the setting
switched off), the caps applied in phase B, and the report's "Learning" section."""
import functools
import importlib.util
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import threading

import pytest

import sleep_testkit as sk
from neuroscifi.instance import store
from neuroscifi.learning import candidate, config, record
from neuroscifi.learning import cycle as learning
from neuroscifi.sleep import cycle, foreground, refs, report

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "learning"))
from learning_gapkit import CAMERA, DAY, OTHER, Kit  # noqa: E402
import learning_testkit as ltk  # noqa: E402

BEFORE = "8813643e"             # the integration branch before the night step
MCS_TESTS = Path(__file__).resolve().parents[1] / "mcs"
SRC = Path(__file__).resolve().parents[2] / "src"
T0 = sk.T0
NIGHT = T0 + DAY + 60           # the next day's window, 08:01
SMALL = {"n_train": 4, "n_test": 8, "horizon": 8}       # a small search: the mechanism tests' night is short


def _load(name):
    spec = importlib.util.spec_from_file_location(name, MCS_TESTS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def planted(tmp_path, monkeypatch, *, small=False, seed=11):
    """An individual whose readings are wrong a third of the time, whose references rarely arrive and whose world
    changes often (the signature where rules-v1 is plainly poor, candidate's NOISY), with three acts settled wrong by
    the owner on three cameras (a `poor_decision` gap), learning at propose and sleep on; the night's seed fixed."""
    kit = Kit(tmp_path)
    for name, count in ((CAMERA, 39), (OTHER, 6), ("cam-c", 6)):
        for i in range(count):
            kit.read("camera", name, 0 if i % 3 == 2 else 1)
    for i, name in enumerate((CAMERA, OTHER, "cam-c")):
        kit.wrong(T0 + 100 + i, scope="camera:" + name, confident_errors=0.5)
    for i in range(10):
        kit.request(T0 + 2000 + i, outcome="informative" if i == 0 else "unanswered")
    for i in range(5):
        kit.change(f"camera:cam-z{i}", kit.horizon(), T0 + 3000 + i)
    sk.sleep_on(kit.db, at=T0 + 5000)
    sk.open_gate(monkeypatch)
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: seed)
    if small:
        monkeypatch.setattr(candidate, "search", functools.partial(candidate.search, **SMALL))
    return kit


def night(db, start=NIGHT, passes=12):
    return sk.run_cycle(db, start, passes=passes)


def learn_rows(db, cycle_id=None):
    where, args = ("WHERE cycle_id=?", (cycle_id,)) if cycle_id else ("WHERE cycle_id IS NOT NULL", ())
    return [(n, json.loads(r)["ran"], json.loads(r)["stage"]) for n, r in db.execute(
        f"SELECT substep, result FROM learning_experiments {where} ORDER BY created_at, substep", args)]


def learn_steps(db, cycle_id):
    return {s: (state, json.loads(r)) for s, state, r in db.execute(
        "SELECT step, state, result FROM sleep_steps WHERE cycle_id=? AND step LIKE 'learn.%'", (cycle_id,))}


def elsewhere(tmp_path, work):
    """`work(connection)` on a second connection, in another thread (another lease holder: the owner's command or a
    second tick)."""
    def run():
        other = store.open_existing(tmp_path / "individual.sqlite")
        try:
            work(other)
        finally:
            other.close()
    worker = threading.Thread(target=run)
    worker.start()
    worker.join()


def after(db, step, then):
    """Wrap the night step so that `then(db)` runs right after sub-step learn.`step` is done."""
    real = learning.step

    def wrapped(conn, cycle_id, n, budget=None, *, now=None):
        out = real(conn, cycle_id, n, budget, now=now)
        if n == step:
            then(conn, cycle_id)
        return out
    return wrapped


# ---- off and observe: as before the night step ------------------------------------------------------------------------

TWIN = r'''
import json, re, sys
from neuroscifi.instance import store
from neuroscifi.resources import policy
from neuroscifi.sleep import cycle, report

T0, DAY = 1_800_000_000.0, 86_400.0
path, out = sys.argv[1], sys.argv[2]
policy.background_gate = lambda *a, **k: {"allowed": True, "reason": None, "why": None}
cycle._monotonic = lambda: 0.0          # the slices' own clock: every row's times come from `now`
db = store.open_existing(path)
for k in range(8):
    done = cycle.advance(db, T0 + DAY + 60 + 60 * k)
    if done.get("state") in ("completed", "cancelled"):
        break
names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' "
                                  "ORDER BY name")]
tables = {n: [list(r) for r in db.execute(f"SELECT * FROM {n} ORDER BY rowid")] for n in names}
dumped = {"done": done, "tables": tables, "plan": [[s.phase, s.step, s.kind] for s in cycle.plan()],
          "report": report.last(db)}
text = json.dumps(dumped, sort_keys=True, default=repr)
for found in sorted(set(re.findall(r"slc_[0-9a-f]{32}", text))):
    text = text.replace(found, "slc_cycle")
text = re.sub(r"[0-9a-f]{8,64}:[0-9]+:[0-9]+:[0-9.]+", "holder", text)     # a lease holder: host, pid, thread
open(out, "w").write(text)
'''

MADE = r'''
import sys
from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import config as learning
from neuroscifi.sleep import config, window

T0, DAY = 1_800_000_000.0, 86_400.0
path, mode = sys.argv[1], sys.argv[2]
db = store.create(path, T0 - DAY)
if mode != "off":
    learning.save(db, learning.LearningConfig(mode=mode), T0 - DAY + 1, by="owner:cli")
evidence.start_epoch(db, "desk", T0 - DAY + 2)
for i in range(12):
    channel, root = (("camera", "cam-a"), ("reference", "r1"), ("reference", "r2"))[i % 3]
    evidence.observe(db, {"id": f"e{i}", "epoch": "desk", "channel": channel, "action": i % 2, "bit": 0,
                          "root": root}, T0 - DAY + 10 + i)
    executive.decide(db, "desk", T0 - DAY + 30 + i, record=True)
config.save(db, config.SleepConfig(enabled=True, timezone="UTC", schedule=window.Schedule.daily(480, 600)),
            T0 - 3600, by="owner:test")
'''


def _before(tmp_path):
    where = tmp_path / "before"
    where.mkdir()
    packed = subprocess.run(["git", "-C", str(SRC.parent), "archive", "--format=tar", BEFORE, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    return where / "src"


@pytest.mark.parametrize("mode", ["off", "observe"])
def test_learning_sleep_at_off_and_observe_a_whole_cycle_is_as_before_the_night_step(tmp_path, mode):
    """The twin run: one individual made by the code before this package (with decisions, so `observe` holds
    traces), copied; a whole sleep cycle run on one copy by that code and on the other by this tree, each in a fresh
    process: the step plan, every row of every table and the report are the same."""
    runner = _load("_before")
    old = _before(tmp_path)
    for name, text in (("made.py", MADE), ("twin.py", TWIN)):
        (tmp_path / name).write_text(text)
    runner.run(old, tmp_path, tmp_path / "made.py", tmp_path / "i.sqlite", mode)
    out = {}
    for label, src in (("before", old), ("now", SRC)):
        copy = tmp_path / f"{label}.sqlite"
        copy.write_bytes((tmp_path / "i.sqlite").read_bytes())
        runner.run(src, tmp_path, tmp_path / "twin.py", copy, tmp_path / f"{label}.json")
        out[label] = json.loads((tmp_path / f"{label}.json").read_text())
    before, now = out["before"], out["now"]
    assert now["done"]["state"] == "completed" and now["plan"] == before["plan"]
    assert set(now["tables"]) == set(before["tables"])
    for name, rows in before["tables"].items():
        assert now["tables"][name] == rows, name
    assert now["report"] == before["report"] and "learning" not in now["report"]
    assert sum(len(r) for n, r in now["tables"].items() if n.startswith("learning_traces")) == \
        (12 if mode == "observe" else 0)


# ---- a whole night at propose ---------------------------------------------------------------------------------------

def test_learning_sleep_a_whole_night_ends_with_a_candidate_eligible_and_nothing_applied(tmp_path, monkeypatch):
    kit = planted(tmp_path, monkeypatch)
    db = kit.db
    rule = store.config(db).executive_rule
    out = night(db)
    assert out["state"] == "completed" and out["reason"] == "work_done"
    cycle_id = out["cycle"]
    rows = learn_rows(db, cycle_id)
    assert [r[1] for r in rows][:2] == ["detect", "sets"] and rows[-1][1:] == ("test", "done")
    assert {r[1] for r in rows[2:-1]} == {"slice"}
    gid, status, next_word = db.execute("SELECT id, status, next_word FROM learning_gaps").fetchone()
    assert (status, next_word) == ("eligible", "wait_for_outcomes")
    assert db.execute("SELECT state, rule_word, gap_id FROM learning_candidates").fetchall() == \
        [("eligible", "eligible", gid)]
    # nothing applied: the rule in force and the active candidate are as they were
    assert store.config(db).executive_rule == rule == "rules-v1" and record.active(db) is None
    # the night's budget held, and its spending is what the rows say
    used = learning.spent(db, cycle_id)
    assert 0 < used["decisions"] <= config.LearningConfig().night["decisions"] and used["updates"] == 0
    steps = learn_steps(db, cycle_id)
    assert sorted(steps, key=lambda s: int(s.split(".")[1])) == [f"learn.{n}" for n in range(1, learning.N + 1)]
    assert all(state == "done" for state, _ in steps.values())
    assert sum(r.get("n", 0) for _, r in steps.values()) == used["decisions"]
    for _, result in steps.values():
        refs.checked(result, strict=True)
    section = report.last(db)["learning"]
    assert (section["gaps_opened"], section["passed"], section["not_passed"]) == (1, 1, 0)
    assert section["experiments"] == 2 and section["next"] == "wait_for_outcomes" and section["spent"] == used
    assert section["lines"][1].startswith("1 candidate passed its own practice test; 0 did not pass")
    assert section["lines"][2] == "Budget spent: " + ", ".join(
        f"{learning._amount(used[k])} of {learning._amount(section['budget'][k])} {learning.BUDGET_WORDS[k]}"
        for k in config.NIGHT) + "."
    assert section["lines"][3] == "Next question: wait for more outcomes."
    text = " ".join(section["lines"]).lower()
    assert not re.search(r"\bimprov|\bsmarter\b|\blearned to\b|\bclever", text)
    # a second night finds nothing waiting: the gap waits for the owner and for outcomes
    second = night(db, NIGHT + DAY)
    assert learn_rows(db, second["cycle"]) == [] and report.last(db)["learning"]["experiments"] == 0
    db.close()


# ---- Sleep's checks between sub-steps -------------------------------------------------------------------------------

def test_learning_sleep_the_owners_activity_stops_the_night_within_one_sub_step(tmp_path, monkeypatch):
    kit = planted(tmp_path, monkeypatch, small=True)
    db = kit.db
    busy = {"on": False}
    real = foreground.active
    monkeypatch.setattr(foreground, "active", lambda *a, **k: "owner_task" if busy["on"] else real(*a, **k))
    monkeypatch.setattr(learning, "step", after(db, 2, lambda conn, cid: busy.update(on=True)))
    out = cycle.advance(db, NIGHT)
    assert out["state"] == "yielding" and out["reason"] == "owner_task"
    assert set(learn_steps(db, out["cycle"])) == {"learn.1", "learn.2"}         # learn.3 never started
    assert [r[0] for r in learn_rows(db)] == [1, 2]
    busy["on"] = False
    done = night(db, NIGHT + 120)
    assert done["state"] == "completed" and done["cycle"] == out["cycle"]
    assert learn_rows(db)[-1][1:] == ("test", "done")
    db.close()


def test_learning_sleep_a_second_tick_finds_the_step_leased(tmp_path, monkeypatch):
    kit = planted(tmp_path, monkeypatch, small=True)
    db = kit.db
    seen = {}
    monkeypatch.setattr(learning, "step", after(db, 2, lambda conn, cid: elsewhere(
        tmp_path, lambda other: seen.update(tick=cycle.advance(other, NIGHT + 30)))))
    out = night(db)
    assert seen["tick"]["action"] == "busy" and seen["tick"]["cycle"] == out["cycle"]
    assert out["state"] == "completed"
    assert [r[0] for r in learn_rows(db)] == sorted({r[0] for r in learn_rows(db)})      # each sub-step once
    db.close()


def test_learning_sleep_a_duplicate_start_opens_nothing_and_a_sub_step_runs_once(tmp_path, monkeypatch):
    kit = planted(tmp_path, monkeypatch, small=True)
    db = kit.db
    first = cycle.start_now(db, NIGHT, by="owner:test")
    assert first["action"] == "opened"
    assert cycle.start_now(db, NIGHT + 1, by="owner:test")["action"] != "opened"
    out = night(db, NIGHT + 2)
    assert out["state"] == "completed" and out["cycle"] == first["cycle"]
    assert db.execute("SELECT count(*) FROM sleep_cycles WHERE state='completed'").fetchone()[0] == 1
    before = kit.rows()
    for n in range(1, learning.N + 1):                  # every sub-step again: its probe answers, nothing is written
        again = learning.step(db, first["cycle"], n, now=NIGHT + 600)
        assert again == (learning.probe(db, first["cycle"], n) or {"n": 0})
    assert kit.rows() == before
    db.close()


def test_learning_sleep_a_cancel_mid_night_stops_it_and_the_next_night_resumes_the_cursor(tmp_path, monkeypatch):
    kit = planted(tmp_path, monkeypatch, small=True)
    db = kit.db
    real = learning.step
    asked = []
    monkeypatch.setattr(learning, "step", after(db, 3, lambda conn, cid: elsewhere(
        tmp_path, lambda other: asked.append(cycle.request(other, NIGHT + 5, "cancel", by="owner:test")))))
    out = cycle.advance(db, NIGHT)
    assert asked[0]["reason"] == "slice_running"            # the owner's cancel, while the slice holds the cycle
    assert out["state"] == "cancelled"
    assert set(learn_steps(db, out["cycle"])) == {"learn.1", "learn.2", "learn.3"}
    left = learn_rows(db, out["cycle"])[-1]
    assert left[1:] == ("slice", "slice")                       # a search left in the middle
    monkeypatch.setattr(learning, "step", real)
    second = night(db, NIGHT + DAY)
    rows = learn_rows(db, second["cycle"])
    assert rows[0][1:] == ("detect", "slice") and rows[-1][1:] == ("test", "done")
    assert "sets" not in [r[1] for r in rows]                   # the practice sets were not drawn again
    assert db.execute("SELECT count(*) FROM learning_experiments WHERE kind='search' AND cycle_id IS NULL"
                      ).fetchone()[0] == 1
    db.close()


def test_learning_sleep_learning_switched_off_mid_night_stops_at_the_next_sub_step(tmp_path, monkeypatch):
    kit = planted(tmp_path, monkeypatch, small=True)
    db = kit.db

    def off(conn, cycle_id):
        config.save(conn, config.LearningConfig(mode="off"), NIGHT + 5, by="owner:cli")
    monkeypatch.setattr(learning, "step", after(db, 2, off))
    out = night(db)
    assert out["state"] == "completed" and out["reason"] == "work_done"
    assert set(learn_steps(db, out["cycle"])) == {"learn.1", "learn.2"}
    assert [r[0] for r in learn_rows(db)] == [1, 2]
    assert learning.step(db, out["cycle"], 3) == {"skipped": "gate_closed"}
    db.close()


# ---- the caps in phase B ----------------------------------------------------------------------------------------------

def test_learning_sleep_phase_b_applies_the_caps_at_their_edges(tmp_path, monkeypatch):
    """Learning at observe, caps of 6 traces and 2 gaps. A first night at the edge (6 traces, 2 settled gaps beside
    an open one) removes nothing; with the caps one lower, the next night removes the oldest trace no open gap rests
    on (the oldest, which one does, survives) and reduces the oldest closed gap to its summary row."""
    db, _ = ltk.individual(tmp_path)
    ltk.teach(db)
    did = ltk.decide(db)
    traces = [ltk.trace(db, did, issued_at=ltk.T0 + i) for i in range(6)]
    held = ltk.gap(db, [("trace", traces[0])])
    closed = [ltk.gap(db, [("decision", did)], cause=c) for c in ("tool_failure", "retrieval_failure")]
    for i, gid in enumerate(closed):
        record.add_experiment(db, gid, kind="replay", execution="search", design={"seed": 1}, verifier="verify-v1",
                              budget={}, now=ltk.T0 + 300)
        record.move_gap(db, gid, "open", "closed", ltk.T0 + 310 + i)
    caps = dict(config.LearningConfig().caps) | {"traces": 6, "gaps": 3}
    config.save(db, config.LearningConfig(mode="observe", caps=caps), ltk.T0 + 400, by="owner:cli")
    sk.sleep_on(db, at=ltk.T0 + 500)
    sk.open_gate(monkeypatch)
    assert night(db)["state"] == "completed"
    assert ltk.count(db, "learning_traces") == 6 and ltk.count(db, "learning_experiments") == 2
    assert db.execute("SELECT count(*) FROM learning_gaps WHERE reduced=1").fetchone()[0] == 0
    config.save(db, config.LearningConfig(mode="observe", caps=caps | {"traces": 5, "gaps": 2}), NIGHT + 7200,
                by="owner:cli")
    assert night(db, NIGHT + DAY)["state"] == "completed"
    assert {r[0] for r in db.execute("SELECT id FROM learning_traces")} == {traces[0], *traces[2:]}
    assert db.execute("SELECT id, status, reduced FROM learning_gaps WHERE reduced=1").fetchall() == \
        [(closed[0], "closed", 1)]                                  # its summary row stays
    assert ltk.count(db, "learning_gaps") == 3 and ltk.state(db, "learning_gaps", held) == "open"
    assert db.execute("SELECT gap_id FROM learning_experiments").fetchall() == [(closed[1],)]
    db.close()


# ---- the report section -----------------------------------------------------------------------------------------------

def test_learning_sleep_the_report_has_a_learning_section_only_for_a_night_at_propose(tmp_path, monkeypatch):
    kit = planted(tmp_path, monkeypatch, small=True)
    db = kit.db
    config.save(db, config.LearningConfig(mode="observe"), T0 + 6000, by="owner:cli")
    first = night(db)
    assert "learning" not in report.of(db, first["cycle"]) and learn_rows(db) == []
    config.save(db, config.LearningConfig(mode="propose"), NIGHT + 7200, by="owner:cli")
    second = night(db, NIGHT + DAY)
    section = report.of(db, second["cycle"])["learning"]
    assert set(section) == {"gaps_opened", "experiments", "passed", "not_passed", "spent", "budget", "next", "lines"}
    assert section["lines"][0].startswith("Learning: ") and len(section["lines"]) == 4
    assert "learning" not in report.of(db, first["cycle"])
    for line in section["lines"]:
        assert not re.search(r"lg_|lc_|le_|slc_|[0-9a-f]{16}", line)    # no id, no digest: plain words and numbers
    db.close()
