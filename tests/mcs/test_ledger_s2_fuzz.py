"""S2 by fuzz (ARCHITECTURE 13): an individual that observes (the ledger writes its rows) does and records what its
twin does when the ledger writes nothing, step by step, with idle sweeps between every kind of step: readings, recorded
decisions, answers, forgets of every kind, sweeps that expire, the consolidation setting, and (mode "toggle") the
observation setting turned on and off. Compared: every step's result (less the MCS counts `mcs_removed`,
`mcs_retained`) and, at the end, every table but the MCS tables and the catch-up mark.

The twin runs the same code with ledger.emit and ledger.settle doing nothing, so it never holds an MCS row; the
difference between the two is exactly what MCS rows change. Round 3's fault (a catch-up mark left behind while no row
existed made the next idle sweep log a removal, bump the state version and delete the first row) fails this test:
test_the_fuzz_catches_the_stale_mark puts it back and sees the twins part."""
import json
import random

import pytest

from neuroscifi.instance import evidence, executive, governance, store
from neuroscifi.instance.errors import InstanceError
from neuroscifi.mcs import ledger, lineage
from _ledger_world import DAY, T0, create

NAMES = {"camera": ("cam-a", "cam-b"), "word": ("Quokka-Zed", "bo")}
STRIP = {"mcs_removed", "mcs_retained"}


def _strip(value):
    if isinstance(value, dict):
        return {k: _strip(v) for k, v in value.items() if k not in STRIP}
    if isinstance(value, list):
        return [_strip(v) for v in value]
    if isinstance(value, str) and value[:1] in "{[":
        try:
            return _strip(json.loads(value))
        except ValueError:
            return value
    return value


def run(path, seed, mode, steps=160):
    """The script of one seed; returns (results of every step, every non-MCS table, MCS rows ever seen)."""
    rng = random.Random(seed)
    db = create(path, observe=mode == "on", evidence_ttl_seconds=int(2 * DAY))
    seen, now, n, epochs, flips, rows = [], [T0], [0], [], {}, [0]

    def tick(dt=1.0):
        now[0] += dt
        return now[0]

    def call(name, function, *args, **kwargs):
        try:
            out = function(*args, **kwargs)
        except InstanceError as error:
            out = {"error": type(error).__name__, "message": str(error)}
        seen.append([name, _strip(json.loads(json.dumps(out, default=str)))])
        if lineage.present(db):
            rows[0] = max(rows[0], db.execute("SELECT count(*) FROM mcs_predictions").fetchone()[0])

    def teach():
        if not epochs or (len(epochs) < 3 and rng.random() < .15):
            epochs.append(f"e{len(epochs)}")
            call("start", evidence.start_epoch, db, epochs[-1], tick())
        e = rng.choice(epochs)
        flip = rng.choice((None, None, "camera", "word"))
        for k in range(rng.randrange(3, 9)):
            for channel in ("camera", "word", "reference"):
                root = rng.choice(NAMES.get(channel, ("r",))[:1 + (k % 2)])
                value = flips.get((e, root), 0) ^ int(flip == channel and k > 1)
                n[0] += 1
                action = n[0] % 2
                call("observe", evidence.observe, db, {"id": f"x{n[0]:05d}", "epoch": e, "channel": channel,
                                                       "action": action, "bit": value ^ action, "root": root}, tick())
        if flip:
            for root in NAMES[flip]:
                flips[(e, root)] = flips.get((e, root), 0) ^ 1

    for _ in range(3):
        teach()
    for step in range(steps):
        r = rng.random()
        if r < .25:
            teach()
        elif r < .45:
            call("decide", executive.decide, db, rng.choice(epochs), tick(), record=True)
        elif r < .55:
            open_ = [i for (i,) in db.execute("SELECT id FROM pending WHERE resolved_at IS NULL ORDER BY id")]
            if open_:
                call("resolve", executive.resolve, db, rng.choice(open_), "answer", tick(),
                     confirm=rng.choice((True, False, None)))
        elif r < .72:
            call("idle sweep", governance.sweep, db, tick())               # nothing expires
        elif r < .77:
            call("expiring sweep", governance.sweep, db, tick(3 * DAY))
        elif r < .80:
            call("consolidation", store.set_config, db, {"consolidation": rng.random() < .6}, tick())
        elif r < .88:
            ids = [i for (i,) in db.execute("SELECT id FROM evidence ORDER BY seq")]
            if ids:
                call("forget event", governance.forget_evidence, db, rng.choice(ids), tick())
        elif r < .90:
            seqs = [s for (s,) in db.execute("SELECT seq FROM evidence_consolidated ORDER BY seq")]
            if seqs:
                call("forget reading", governance.forget_consolidated, db, rng.choice(seqs), tick())
        elif r < .92:
            call("forget partner", governance.forget_partner, db, NAMES["word"][1], tick())
        elif r < .93 and len(epochs) > 1:
            e = epochs.pop(rng.randrange(len(epochs)))
            call("forget epoch", governance.forget_epoch, db, e, tick())
        elif r < .97 and mode == "toggle":
            call("toggle", store.set_config, db, {"mcs_observe": not store.config(db).mcs_observe}, tick())
        else:
            call("idle sweep", governance.sweep, db, tick())
    tables = [t for (t,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'mcs_%' "
                                       "AND name NOT LIKE 'sqlite_%' ORDER BY name")]
    dump = {t: [list(r) for r in db.execute(f'SELECT * FROM "{t}" ORDER BY rowid')] for t in tables}
    dump["meta"] = [r for r in dump["meta"] if r[0] != governance.MCS_CHECKED_KEY]
    db.close()
    return seen, _strip(json.loads(json.dumps(dump, default=str))), rows[0]


def twins(tmp_path, monkeypatch, seed, mode):
    with monkeypatch.context() as m:              # the twin: the ledger writes nothing
        m.setattr(ledger, "emit", lambda *a, **k: None)
        m.setattr(ledger, "settle", lambda *a, **k: 0)
        quiet = run(tmp_path / f"twin-{seed}-{mode}.sqlite", seed, mode)
    observed = run(tmp_path / f"observed-{seed}-{mode}.sqlite", seed, mode)
    return quiet, observed


@pytest.mark.parametrize("mode", ["on", "toggle"])
@pytest.mark.parametrize("seed", range(6))
def test_observing_changes_nothing_the_individual_does_or_records(tmp_path, monkeypatch, seed, mode):
    (q_seen, q_tables, q_rows), (o_seen, o_tables, o_rows) = twins(tmp_path, monkeypatch, seed, mode)
    assert q_rows == 0
    for i, (a, b) in enumerate(zip(q_seen, o_seen)):
        assert a == b, (seed, mode, i, a[0])
    assert len(q_seen) == len(o_seen)
    assert q_tables == o_tables


def test_the_fuzz_writes_rows_and_sweeps_idle():
    """Not vacuous: across the seeds the observed individual holds MCS rows while idle sweeps run."""
    import tempfile
    from pathlib import Path
    with tempfile.TemporaryDirectory() as where:
        rows = idle = 0
        for seed in range(6):
            seen, _, held = run(Path(where) / f"x{seed}.sqlite", seed, "on")
            rows += held
            idle += sum(1 for name, _ in seen if name == "idle sweep")
    assert rows >= 6 and idle >= 60, (rows, idle)


def test_the_fuzz_catches_the_stale_mark(tmp_path, monkeypatch):
    """Round 3's fault put back: the catch-up runs in _remove's early path and reaches rows issued after the removals
    it catches up on. The twins part on some seed."""
    real_forgotten, real_of_epochs = governance._mcs_forgotten, lineage._of_epochs

    def old_forgotten(db, effects, readings, questions, logged, **kw):
        if lineage.held(db) and governance._mcs_missed(db, logged):
            governance._mcs_removed(effects, lineage.purge_orphans(db, lost=governance._mcs_missed_epochs(db, logged)))
            governance.mcs_checked(db)
        return real_forgotten(db, effects, readings, questions, logged if logged is not None else -1, **kw)
    monkeypatch.setattr(governance, "_mcs_forgotten", old_forgotten)
    monkeypatch.setattr(lineage, "_of_epochs", lambda db, salt, epochs: real_of_epochs(db, salt, set(epochs)))
    parted = 0
    for seed in range(6):
        for mode in ("on", "toggle"):
            (q_seen, q_tables, _), (o_seen, o_tables, _) = twins(tmp_path, monkeypatch, seed, mode)
            parted += q_seen != o_seen or q_tables != o_tables
    assert parted
