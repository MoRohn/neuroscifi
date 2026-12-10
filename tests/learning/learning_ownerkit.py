"""A constructed individual for what the owner reads of learning (RECURSIVE R8-A): one evidence gap (spec 19.4) from
labelled acts, no candidate, and two nights that worked on it: on the first, practice failed its fidelity check (F3
and F4, the gate's outcome given by the test; every row is the product's night step's own), on the second the gap
waited. The usual record after spec 20.9."""
from pathlib import Path
import sys

from learning_gapkit import CAMERA, DAY, EPOCH, T0, Kit
from neuroscifi.learning import config, diagnose, record
from neuroscifi.learning import cycle as learning
from neuroscifi.sleep import cycle

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as sk  # noqa: E402

SCOPE = "camera:" + CAMERA
NIGHT = T0 + DAY + 60
BUILDING = {"gain_share": 1.0, "readings_since": 0.9}       # in change_building, not in few_readings
QUIET = {"gain_share": -1.0, "readings_since": 0.9}         # in neither cell
CELL, REST = (8, 6), (32, 1)                                # (labelled decisions, suspect ones)
FAILED = [3, 4]                                             # the fidelity checks the gate reports failed
POOL = 180                                                  # simulated decisions the gate's pool lives spent


def planted(kit, at=T0 + 100, labelled_at=T0 + 5000):
    out = []
    for (n, suspects), x in ((CELL, BUILDING), (REST, QUIET)):
        for i in range(n):
            tid = kit.act(at + len(out), **x)
            record.label_scope(kit.db, tid, kit.digest(EPOCH, SCOPE), "suspect" if i < suspects else "unsuspected",
                               labelled_at)
            out.append(tid)
    return out


def individual(tmp_path, monkeypatch, *, nights=2):
    """The individual (module doc); returns (kit, gap id, [cycle ids])."""
    kit = Kit(tmp_path)
    config.save(kit.db, config.LearningConfig(mode="propose", match_min=30), T0, by="owner:cli")
    kit.readings(6, value=0)
    planted(kit)
    gap = diagnose.open_or_update(kit.db, T0 + 6000)[0]["gap"]
    sk.sleep_on(kit.db, at=T0 + 6000)
    sk.open_gate(monkeypatch)
    monkeypatch.setattr(learning, "_seed", lambda cycle_id: 11)
    monkeypatch.setattr(learning, "_lacking", lambda db: [])
    monkeypatch.setattr(learning, "_match", lambda *a: (None, (list(FAILED), POOL)))
    cycles = []
    for k in range(nights):
        at = NIGHT + k * DAY
        opened = cycle.start_now(kit.db, at, by="owner:test")
        assert opened["action"] == "opened", opened
        for n in range(1, learning.N + 1):
            learning.step(kit.db, opened["cycle"], n, now=at + n)
        assert cycle.request(kit.db, at + 100, "cancel", by="owner:test")["state"] == "cancelled"
        cycles.append(opened["cycle"])
    return kit, gap, cycles


def waiting_candidate(tmp_path):
    """An individual with one act, a gap on it and a candidate that passed its own practice test, waiting for the
    owner; returns (kit, gap, candidate, trace, decision)."""
    kit = Kit(tmp_path)
    tid = kit.act(T0 + 100)
    did = kit.db.execute("SELECT decision_id FROM learning_traces WHERE id=?", (tid,)).fetchone()[0]
    gap = record.open_gap(kit.db, stratum="d.camera", cause="poor_decision", now=T0 + 200, refs=[("trace", tid)],
                          boundary={"state_version": 1, "horizon": 1, "settled": 4, "wrong": 3})
    cid = record.propose(kit.db, gap, destination="procedural", now=T0 + 300,
                         payload={"threshold": 0.7})
    record.judge(kit.db, cid, training={"n": 8}, divergence=0.0,
                 test={"n": 36, "gain": 0.05, "gain_low": 0.01, "local": [30, 32, 1.0, 1.1]}, rule_word="eligible",
                 now=T0 + 310)
    return kit, gap, cid, tid, did
