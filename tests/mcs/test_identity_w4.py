"""ARCHITECTURE 13, state S1 for migration 23 (lane 4-C0): with `mcs_plasticity` off and no Wave 4 row, the
individual computes what the tree this lane started from computes (LANE_BASE: schema 22, the Wave 1 tables), bit for
bit, and the file it leaves differs from that tree's only by the new empty schema objects, the schema version (in
PRAGMA user_version and in the birth record's schema_version) and the new setting's default in the saved settings.

The comparator is _identity_script.py run by LANE_BASE's code, read from git and run in a subprocess (as
test_identity.py does against the tree before MCS)."""
from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import tarfile

import pytest

from neuroscifi.instance import schema
import _before
import _identity_script as script
from test_schema import LEARNING_TABLES, NERVOUS_TABLES, SLEEP_TABLES, V1_TABLES

HERE = Path(__file__).resolve().parent
LANE_BASE = "e714250"         # the commit lane 4-C0 started from: schema 22
W4 = ("mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds", "mcs_counts")


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    where = tmp_path_factory.mktemp("base")
    packed = subprocess.run(["git", "-C", str(_before.ROOT), "archive", "--format=tar", LANE_BASE, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    _before.run(where / "src", where, HERE / "_identity_script.py", where / "base.sqlite", where / "base.json")
    with closing(sqlite3.connect(where / "base.sqlite")) as made:
        assert made.execute("PRAGMA user_version").fetchone()[0] == 22
    return where / "base.sqlite", json.loads((where / "base.json").read_text(encoding="utf-8"))


def _objects(path):
    with closing(sqlite3.connect(path)) as raw:
        return {(t, n): sql for t, n, sql in raw.execute("SELECT type, name, sql FROM sqlite_master")}


def _rows(path):
    with closing(sqlite3.connect(path)) as raw:
        tables = [n for (n,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")]
        return {t: raw.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall() for t in tables}


def test_s1_with_plasticity_off_computes_and_leaves_what_the_lane_base_does(base, tmp_path):
    base_path, expected = base
    now = script.run(tmp_path / "s1.sqlite")
    assert now == expected                          # every compute, explain, decide, alarm, match and table row

    before, after = _objects(base_path), _objects(tmp_path / "s1.sqlite")
    again = {("trigger", "mcs_predictions_never_replaced")} | CHANGED_28   # 26: no REPLACE over a rowid
    #                                                     (test_schema_26); 28: the ledger's harness owner
    assert {k: v for k, v in after.items() if k in before and k not in again} == \
        {k: v for k, v in before.items() if k not in again}          # nothing else of the base changed
    added = set(after) - set(before)
    repaired = {"mcs_predictions_shape_i", "mcs_predictions_shape_u", "mcs_refs_shape",   # the Wave 1 tables' checks
                "mcs_refs_never_replaced"}                                             # (26)
    assert repaired <= {n for _, n in added}
    assert all(any(n == t or n.startswith(t + "_") or n.startswith("sqlite_autoindex_" + t)
                   for t in (*W4, *SLEEP_TABLES))
               for _, n in added - ADDED_28 - ADDED_29 if n not in repaired)                     # (Sleep's: 27)
    assert ADDED_28 <= added and ADDED_29 <= added                                  # (learning's: 28; nervous': 29)
    assert {n for t, n in added if t == "table"} == {*W4, *SLEEP_TABLES, *LEARNING_TABLES, *NERVOUS_TABLES,
                                                    *V1_TABLES}

    old, new = _rows(base_path), _rows(tmp_path / "s1.sqlite")
    assert all(new[t] == [] for t in (*W4, *SLEEP_TABLES, *LEARNING_TABLES, *NERVOUS_TABLES))
    assert {t: new[t] for t in old if t != "meta"} == {t: old[t] for t in old if t != "meta"}
    old_meta, new_meta = dict(old["meta"]), dict(new["meta"])
    config = json.loads(new_meta.pop("config"))
    assert config.pop("mcs_plasticity") == "off"
    assert config == json.loads(old_meta.pop("config"))
    born, born_before = json.loads(new_meta.pop("birth")), json.loads(old_meta.pop("birth"))
    assert (born.pop("schema_version"), born_before.pop("schema_version")) == (schema.SCHEMA_VERSION, 22)
    born.pop("software_version"), born_before.pop("software_version")     # each tree's own version
    for m in (new_meta, old_meta):                                        # and the same field of the migration note
        if "graph_rule_migration" in m:
            note = json.loads(m["graph_rule_migration"])
            note.pop("software_version", None)
            m["graph_rule_migration"] = json.dumps(note, sort_keys=True)
    assert born == born_before and new_meta == old_meta
    with closing(sqlite3.connect(tmp_path / "s1.sqlite")) as made:
        assert made.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION


# what migration 26 changes and adds in a file (test_schema_26)
CHANGED_26 = {("trigger", n) for n in ("mcs_predictions_never_replaced", "mcs_deficiencies_never_replaced",
                                       "mcs_proposals_never_replaced", "mcs_holds_never_replaced",
                                       "mcs_counts_never_replaced", "mcs_predictions_shape_i",
                                       "mcs_predictions_shape_u")}
ADDED_26 = {("trigger", n) for n in ("mcs_proposals_due_kept", "mcs_deficiencies_closed_applied",
                                     "mcs_profiles_never_replaced", "mcs_refs_never_replaced")}
# what migration 27 (Sleep) adds in a file (tests/sleep/test_sleep_schema.py); it changes nothing a file held
ADDED_27 = ({("table", t) for t in SLEEP_TABLES} | {("index", f"sqlite_autoindex_{t}_1") for t in SLEEP_TABLES}
            | {("index", n) for n in ("sleep_cycles_one_open", "sleep_cycles_one_per_window", "sleep_cycles_opened",
                                      "sleep_agenda_task", "sleep_agenda_subject", "sleep_agenda_status")}
            | {("trigger", "sleep_cycles_budget_fixed")}
            | {("trigger", f"{t}_never_{w}") for t in SLEEP_TABLES for w in ("replaced", "renamed")})


def _added(prefix):
    """What a migration adds in a file: every object named with `prefix`, its tables' and the triggers it puts on
    other tables (28: the learning record, tests/learning/test_learning_schema.py, with the triggers it puts on the
    tables a forget deletes from)."""
    with closing(sqlite3.connect(":memory:")) as raw:
        schema.migrate(raw)
        return {(t, n) for t, n in raw.execute("SELECT type, name FROM sqlite_master")
                if n.startswith((prefix, f"sqlite_autoindex_{prefix}"))}


ADDED_28 = _added("learning_")
ADDED_29 = _added("nervous_")     # migration 29 (tests/nervous/test_nervous_schema.py): its three tables, empty
CHANGED_28 = {("table", "improvement_ledger")}     # built again: decided_by may say harness_owner; the same rows
CHANGED_28 |= {("table", "web_tasks")}       # and 30's: mode act, status acting (NERVOUS E1); the same rows
CHANGED_28 |= {("table", t) for t in schema.KNOWLEDGE_IDS_REBUILT}   # and 35's: AUTOINCREMENT (V1 K6); the same rows
ADDED_29 |= _added("web_task_premises")     # and 34's (V1 K1, tests/instance/test_knowledge_ids_migration.py), empty
ADDED_29 |= _added("web_projects") | _added("web_surfaces") | _added("web_update_classes")   # and 36's (V1 K3), empty
ADDED_29 |= _added("approval_choices")     # and 37's (the owner's standing choices, tests/instance/test_approvals.py), empty
ADDED_29 |= _added("foresight_")     # and 38's (PREDICTIVE, tests/foresight/test_foresight_store.py), empty
ADDED_29 |= _added("dialogue_")      # and 39's (RELATIONAL, tests/dialogue/test_storage.py), empty
ADDED_29 |= _added("growth_") | _added("rest_")      # and 42's (CONTINUAL, tests/instance/test_migration_42.py), empty
HEAD_23 = "f663db7"          # the commit lane 4-C1 started from: schema 23


@pytest.fixture(scope="module")
def head(tmp_path_factory):
    where = tmp_path_factory.mktemp("head23")
    packed = subprocess.run(["git", "-C", str(_before.ROOT), "archive", "--format=tar", HEAD_23, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    _before.run(where / "src", where, HERE / "_identity_script.py", where / "head.sqlite", where / "head.json")
    return where / "head.sqlite", json.loads((where / "head.json").read_text(encoding="utf-8"))


def test_s1_against_schema_23_differs_by_migration_24_only(head, tmp_path):
    """Against the tree lane 4-C1 started from (schema 23): the same outputs; the file differs by mcs_profiles' new
    column `by`, the three triggers version 24 creates again with the new words, the new trigger requiring `by`, and
    the schema version (PRAGMA and the birth record). Nothing else, the saved settings included."""
    head_path, expected = head
    assert script.run(tmp_path / "s1.sqlite") == expected
    before, after = _objects(head_path), _objects(tmp_path / "s1.sqlite")
    changed = {k for k in before if k in after and before[k] != after[k]}
    assert changed == {("table", "mcs_profiles"), ("trigger", "mcs_deficiencies_closed_once"),
                       ("trigger", "mcs_proposals_bounded_json_i"), ("trigger", "mcs_proposals_bounded_json_u"),
                       ("trigger", "mcs_proposals_moved_by_the_rules"), ("trigger", "mcs_profiles_bounded_json"),
                       ("trigger", "mcs_deficiencies_bounded_json_i"),
                       ("trigger", "mcs_deficiencies_bounded_json_u")     # (the last four: migration 25)
                       } | CHANGED_26 | CHANGED_28
    assert set(after) - set(before) == {("trigger", "mcs_profiles_by_given"),
                                        ("index", "mcs_holds_uncleared")} | ADDED_26 | ADDED_27 | ADDED_28 \
        | ADDED_29 and not set(before) - set(after)
    old, new = _rows(head_path), _rows(tmp_path / "s1.sqlite")
    assert {t: new[t] for t in old if t != "meta"} == {t: old[t] for t in old if t != "meta"}
    old_meta, new_meta = dict(old["meta"]), dict(new["meta"])
    born, born_before = json.loads(new_meta.pop("birth")), json.loads(old_meta.pop("birth"))
    assert (born.pop("schema_version"), born_before.pop("schema_version")) == (schema.SCHEMA_VERSION, 23)
    born.pop("software_version"), born_before.pop("software_version")     # each tree's own version
    for m in (new_meta, old_meta):                                        # and the same field of the migration note
        if "graph_rule_migration" in m:
            note = json.loads(m["graph_rule_migration"])
            note.pop("software_version", None)
            m["graph_rule_migration"] = json.dumps(note, sort_keys=True)
    assert born == born_before and new_meta == old_meta
