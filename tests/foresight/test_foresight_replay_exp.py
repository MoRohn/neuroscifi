"""Selective against uniform replay (acceptance/foresight/replay_exp.py) at small sizes: seeded, the same figures
twice; on the `changed` stream the priority order changes a later decision with fewer records than the uniform order;
with nothing to prioritise the two tie; a trial leaves nothing behind; a real individual is read only through a scratch
copy that leaves the original byte for byte as it was. Synthetic figures: development, exploratory, not evidence."""
import hashlib

from neuroscifi.acceptance.foresight import replay_exp, streams
from neuroscifi.foresight import config, learn, store
from neuroscifi.instance import store as instance_store

T0 = streams.T0
BUDGETS = (1, 4, 16, 64)


def _digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---- replay ---------------------------------------------------------------------------------------------------------

def test_selective_replay_changes_a_decision_with_fewer_records_than_uniform(tmp_path):
    first = replay_exp.synthetic("changed", 0, tmp_path, BUDGETS)
    assert first == replay_exp.synthetic("changed", 0, tmp_path, BUDGETS)              # seeded: the same again
    assert first["records"] == 206 and first["probes"] == 5
    assert first["priority"]["first"] < first["uniform"]["first"]
    assert first["priority"]["changed"][4] == 1 and first["uniform"]["changed"][4] == 0


def test_with_nothing_to_prioritise_the_two_orders_tie(tmp_path):
    out = replay_exp.synthetic("flat", 1, tmp_path, BUDGETS)
    assert out["priority"] == out["uniform"]
    assert out["priority"]["first"] is not None


def test_a_trial_leaves_nothing_behind(tmp_path):
    with streams.seeded_ids(0):
        db = instance_store.create(tmp_path / "i.sqlite", T0)
        now = replay_exp._flat_world(db, 0)
        before = [len(store.decisions(db, pending=True)), store.versions(db)]
        replay_exp.measure(db, now, (1, 8))
        assert [len(store.decisions(db, pending=True)), store.versions(db)] == before
        db.close()


def test_the_real_case_reads_a_copy_and_never_writes_the_original(tmp_path, capsys):
    path = tmp_path / "real.sqlite"
    db = instance_store.create(path, T0)
    config.set_mode(db, "observe")
    streams.write(db, streams.stream(3, 20, [streams.Situation(replay_exp.SITUATIONS[0], "fresh_read",
                                                               allowed=replay_exp.ALLOWED, existing="retry")],
                                     scope_key=replay_exp.SCOPE))
    learn.consolidation_pass(db, T0 + 2000, budget=5)
    db.close()
    held = _digest(path)
    assert replay_exp.main(["--db", str(path), "--budgets", "1,4", "--work", str(tmp_path / "w")]) == 0
    printed = capsys.readouterr().out
    assert _digest(path) == held
    assert "development, exploratory, not evidence" in printed and "a copy of" in printed
    assert "\ndb " in printed and "priority" in printed and "uniform" in printed
