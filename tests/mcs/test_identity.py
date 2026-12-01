"""ARCHITECTURE 13, states S1 and S2 as Wave 1 has them (lanes 1-A and 1-B): with MCS present and every setting off
(S1), and with `mcs_observe` on and the ledger writing its rows from the executive's own hook (S2), the individual
computes what the software before MCS computes, bit for bit, and its commands print what they printed.

The comparator is the script of events of _identity_script.py run by the code of BEFORE (the tree this lane started
from: schema 21, no MCS in the product), read from git and run in a subprocess. Compared: after every step, compute,
explain, decide (record=False and the recorded decisions), detect_change and match_epochs of every epoch, as canonical
JSON (floats by their shortest exact repr, so equal text is equal bits), and at the end every row of the evidence
journal, the consolidated readings, the tombstones, decisions, questions, belief revisions, changepoints, links,
counters, the deletion log and the forgotten roots. The same script run by this tree on a file kept at schema 21 is a
second comparator. The full matrix (S3 to S9, the corpus of seven scenarios and fifty draws, the pinned baseline
commit and the stored snapshots) is lane 4-B's."""
import json
from pathlib import Path

import pytest

from neuroscifi.instance import schema, store
import _before
import _identity_script as script

HERE = Path(__file__).resolve().parent


@pytest.fixture(scope="module")
def before(tmp_path_factory):
    """The script run by BEFORE's code, read from git, in a subprocess with no setting of the host."""
    where = tmp_path_factory.mktemp("before")
    src = _before.extract(where)
    _before.run(src, where, HERE / "_identity_script.py", where / "before.sqlite", where / "before.json")
    with store.connect(where / "before.sqlite") as made:       # it was BEFORE's code that ran: schema 21, no MCS
        assert made.execute("PRAGMA user_version").fetchone()[0] == schema.MCS_FIRST_VERSION - 1
        assert made.execute("SELECT count(*) FROM sqlite_master WHERE name LIKE 'mcs%'").fetchone()[0] == 0
    return json.loads((where / "before.json").read_text(encoding="utf-8"))


@pytest.fixture
def at_schema_21(monkeypatch):
    """This tree's code on a file kept at schema 21 (the migrations stop before MCS) while the fixture is active."""
    def keep():
        monkeypatch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:schema.MCS_FIRST_VERSION - 1])
        monkeypatch.setattr(schema, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
        monkeypatch.setattr(store, "SCHEMA_VERSION", schema.MCS_FIRST_VERSION - 1)
    keep()
    return monkeypatch


def _without(value, keys):
    """`value` without the given keys anywhere, JSON text inside it read as JSON (the deletion log's effects, a
    revision's summary)."""
    if isinstance(value, dict):
        return {k: _without(v, keys) for k, v in value.items() if k not in keys}
    if isinstance(value, list):
        return [_without(v, keys) for v in value]
    if isinstance(value, str) and value[:1] in "{[":
        try:
            return _without(json.loads(value), keys)
        except ValueError:
            return value
    return value


def test_s1_every_setting_off_computes_what_the_software_before_mcs_computes(before, tmp_path):
    now = script.run(tmp_path / "s1.sqlite")
    assert now == before
    with store.connect(tmp_path / "s1.sqlite") as made:
        assert made.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert made.execute("SELECT count(*) FROM mcs_predictions").fetchone()[0] == 0
    steps = {s for s, *_ in before["seen"]}       # the script did what it says: changes, questions and answers
    assert {"confirmed", "answered", "linked", "forget_event", "forget_partner", "sweep", "forget_epoch"} <= steps
    asked = [r[3]["scope"] for r in before["seen"] if r[2] == "decide_recorded"]
    assert asked == ["camera:cam-a", "partner:bo", "epoch:desk"]


def test_this_tree_at_schema_21_computes_what_the_software_before_mcs_computes(before, tmp_path, at_schema_21):
    assert script.run(tmp_path / "v21.sqlite") == before


def test_s1_on_a_file_migrated_in_the_middle_computes_the_same_but_the_state_version(before, tmp_path,
                                                                                    at_schema_21):
    """Taught at schema 21, then opened by this tree (the checkpoint before the first MCS migration, then migration
    22), then taught on: everything is as before MCS but what that checkpoint adds, which is the state version (one
    more, the checkpoint's) and the forgets' word that an archive is now stale (the result's next step)."""
    added = {"state_version", "checkpoints_stale", "next_steps"}
    def reopen(db, path):
        db.close()
        at_schema_21.undo()
        out = store.open_existing(path)
        assert out.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION
        assert out.execute("SELECT count(*) FROM checkpoints").fetchone()[0] == 1
        return out
    now = script.run(tmp_path / "migrated.sqlite", between=reopen)
    seen = [row for row in now["seen"] if row[0] != "reopened"]
    assert _without(seen, added) == _without(before["seen"], added)
    assert _without(seen, added) != seen                                   # the exclusion is not vacuous
    tables = {t: [r for r in rows if r[:1] != ["state_version"]] for t, rows in now["tables"].items()}
    expected = {t: [r for r in rows if r[:1] != ["state_version"]] for t, rows in before["tables"].items()}
    by_version = {"decisions": 2, "belief_revisions": 2}       # (the state version column of each, by position)
    for table, column in by_version.items():
        tables[table] = [r[:column] + r[column + 1:] for r in tables[table]]
        expected[table] = [r[:column] + r[column + 1:] for r in expected[table]]
    assert _without(tables, added) == _without(expected, added)


def test_s2_observing_with_mcs_rows_computes_what_the_software_before_mcs_computes(before, tmp_path):
    """With `mcs_observe` on the executive's own hook writes the ledger's rows (lane 1-B: mcs/ledger.py): a change
    alarm when it asks about the remounted camera, an epoch match when it asks whether tomorrow continues desk, each
    settled by the owner's answer, and nothing for the partner's meaning (not a prediction with an outcome)."""
    path = tmp_path / "s2.sqlite"
    now = script.run(path, config=store.InstanceConfig(mcs_observe=True))
    removed = [row[3]["effects"].get("mcs_removed") for row in now["seen"] if row[2] == "result" and
               "effects" in row[3]]
    assert any(removed), "the forgets of the script removed MCS rows: the comparison met the hooks"
    # Beliefs, decisions, questions and the journal are as before MCS; the forgets' records gain only the count of
    # the MCS rows they removed.
    assert _without(now, {"mcs_removed"}) == _without(before, {"mcs_removed"})
    assert now != before
    with store.connect(path) as made:
        assert store.config(made).mcs_observe is True
        held = made.execute("SELECT family, scope_digest, epoch_digest, status, outcome, outcome_source "
                            "FROM mcs_predictions").fetchall()
        # the first forget of a desk reading took both rows (ADR-091 decision 3): the desk alarm, whose epoch lost a
        # reading, and the match, as every epoch match goes when any epoch loses one (its posterior is over them all)
        assert held == []
    assert removed == [{"mcs_predictions": 2, "mcs_refs": 6}, None, None, None]


def test_s2_the_printed_lines_of_the_commands_are_the_lines_printed_with_the_setting_off(tmp_path, monkeypatch,
                                                                                         capsys):
    """`nsf decide --record`, `nsf resolve`, `nsf pending --all`, `nsf status` and `nsf explain`, run by the CLI on
    twin individuals (the same instance id, the same readings, the same clock), one observing and one not: every byte
    they print is the same, and only the observing one holds MCS rows."""
    from neuroscifi import cli
    from neuroscifi.instance import cli as instance_cli
    from _ledger_world import T0 as W0, World, create
    printed = {}
    for observe in (False, True):
        path = tmp_path / f"{observe}.sqlite"
        db = create(path, observe=observe)
        w = World(db)
        from neuroscifi.instance import evidence
        evidence.start_epoch(db, "desk", W0)
        w.rounds("desk", 12)
        w.rounds("desk", 6, partner=1)
        db.close()
        clock = iter(W0 + 1000 + k for k in range(100))
        monkeypatch.setattr(instance_cli.time, "time", lambda: next(clock))
        capsys.readouterr()
        for argv in (["decide", "desk", "--record"], ["resolve", "1", "yes, it was remounted", "--confirm"],
                     ["decide", "desk", "--record"], ["pending", "--all"], ["status", "desk"], ["explain", "desk"]):
            assert cli.main([*argv, "--db", str(path)]) in (0, None)
        printed[observe] = capsys.readouterr()
        with store.connect(path) as made:
            count = made.execute("SELECT count(*) FROM mcs_predictions WHERE status='settled'").fetchone()[0]
        assert count == (1 if observe else 0)
    assert printed[True] == printed[False]
    assert "calibrate" in printed[True].out
