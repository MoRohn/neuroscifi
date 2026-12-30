"""The owner's standing choices about approvals (owner's request of 2026-12-14; instance/approvals.py, schema 37): the
registry, who may choose, the record of a choice, the listing, the migration (an older file upgrades with every row
intact and one safety copy), a restore that carries the live file's choices, and a forget that leaves them."""
from contextlib import closing
import json
import sqlite3
import subprocess
import sys

import pytest

from neuroscifi.instance import approvals, checkpoints, governance, schema, store
from neuroscifi.instance.errors import ValidationError

T0 = 1_800_000_000.0
SOME = "knowledge.accept"
OTHER = "research.proposal"


def test_every_type_has_a_stable_id_a_plain_name_and_says_what_skipping_means():
    assert approvals.TYPES, "the registry is empty"
    for type_id, kind in approvals.TYPES.items():
        assert type_id == type_id.lower() and "." in type_id and len(type_id) <= 64
        assert kind.name and kind.asked and kind.skipping
        assert kind.name[0].isupper() and not kind.name.endswith(".")
    names = [kind.name for kind in approvals.TYPES.values()]
    assert len(names) == len(set(names))


def test_the_option_says_plainly_when_what_it_allows_cannot_be_undone():
    for type_id, kind in approvals.TYPES.items():
        label = approvals.skip_label(type_id)
        assert label.startswith("Skip the approval on these going forward")
        assert ("cannot be undone" in label) == (not kind.undoable)
        assert len(label) <= len(approvals.SKIP_LABEL) + 40           # one short clause, no more


def test_a_type_is_asked_until_the_owner_chooses_and_the_choice_is_recorded(tmp_path):
    db = store.create(tmp_path / "i.sqlite", T0)
    try:
        assert approvals.choice(db, SOME) is None and approvals.skipped(db, SOME) is None
        assert approvals.offered(db, SOME) == {"type": SOME, "name": approvals.TYPES[SOME].name,
                                               "label": approvals.skip_label(SOME)}
        version = store.state_version(db)
        found = approvals.choose(db, SOME, True, "console", T0 + 5)
        assert found == {"type": SOME, "skip": True, "by": "owner", "surface": "console", "at": T0 + 5}
        assert store.state_version(db) == version + 1
        assert approvals.skipped(db, SOME) == found and approvals.offered(db, SOME) is None
        assert approvals.skipped(db, OTHER) is None and approvals.offered(db, OTHER) is not None   # control
        assert approvals.choose(db, SOME, True, "cli", T0 + 6) == found                 # the same choice: no new row
        assert db.execute("SELECT count(*) FROM approval_choices").fetchone()[0] == 1
        back = approvals.choose(db, SOME, False, "cli", T0 + 7)                          # asked each time again
        assert back["skip"] is False and approvals.skipped(db, SOME) is None and approvals.offered(db, SOME)
        rows = db.execute("SELECT type, skip, by, surface, at FROM approval_choices ORDER BY id").fetchall()
        assert rows == [(SOME, 1, "owner", "console", T0 + 5), (SOME, 0, "owner", "cli", T0 + 7)]
    finally:
        db.close()


@pytest.mark.parametrize("surface", ["pocket", "pocket:owner", "voice", "mcp", "", None])
def test_only_the_console_and_the_command_line_may_choose(tmp_path, surface):
    db = store.create(tmp_path / "i.sqlite", T0)
    try:
        with pytest.raises(approvals.Refused) as refused:
            approvals.choose(db, SOME, True, surface, T0)
        assert refused.value.http_status == 403
        assert db.execute("SELECT count(*) FROM approval_choices").fetchone()[0] == 0
        assert approvals.skipped(db, SOME) is None
    finally:
        db.close()


def test_an_unknown_type_is_refused_and_a_row_is_never_rewritten(tmp_path):
    db = store.create(tmp_path / "i.sqlite", T0)
    try:
        with pytest.raises(ValidationError):
            approvals.choose(db, "no.such", True, "console", T0)
        approvals.choose(db, SOME, True, "console", T0)
        with pytest.raises(sqlite3.IntegrityError, match="never rewritten"), store.write(db):
            db.execute("UPDATE approval_choices SET skip=0")
        for bad in (("x", 1, "owner", "pocket", T0), ("x", 1, "phone", "console", T0), ("X!", 1, "owner", "cli", T0)):
            with pytest.raises(sqlite3.IntegrityError), store.write(db):
                db.execute("INSERT INTO approval_choices(type, skip, by, surface, at) VALUES(?,?,?,?,?)", bad)
    finally:
        db.close()


def test_the_listing_names_every_type_with_its_state(tmp_path):
    db = store.create(tmp_path / "i.sqlite", T0)
    try:
        approvals.choose(db, SOME, True, "console", T0)
        rows = {r["type"]: r for r in approvals.listing(db)}
        assert list(rows) == list(approvals.TYPES)
        assert rows[SOME]["state"] == "skipped since 2027-01-15 on the console" and rows[SOME]["skip"] is True
        built = [t for t, k in approvals.TYPES.items() if k.built and t != SOME]
        assert all(rows[t]["state"] == "ask each time" and rows[t]["skip"] is False for t in built)
        assert all(rows[t]["state"] == "always asked" for t, k in approvals.TYPES.items() if not k.built)
    finally:
        db.close()


def test_a_type_the_option_is_not_built_for_cannot_be_skipped(tmp_path):
    unbuilt = [t for t, k in approvals.TYPES.items() if not k.built]
    # a phone's monitor proposal is never the owner's own work (v1 fix lane f4); an interrupted action never restarts
    # by itself
    assert unbuilt == ["monitor.proposal", "action.continue"]
    db = store.create(tmp_path / "i.sqlite", T0)
    try:
        with pytest.raises(ValidationError, match="cannot be skipped"):
            approvals.choose(db, unbuilt[0], True, "console", T0)
        assert approvals.offered(db, unbuilt[0]) is None
    finally:
        db.close()


def test_37_is_a_named_constant_appended_after_36_with_a_safety_copy_before_it():
    assert schema.MIGRATIONS.index(schema._MIGRATION_37) + 1 == schema.APPROVALS_VERSION == 37
    assert schema.MIGRATIONS.index(schema._MIGRATION_36) + 1 == 36
    assert store.SAFETY_COPY_LAST >= 37 and "ALTER TABLE" not in schema._MIGRATION_37


def test_a_36_file_upgrades_with_every_row_intact_and_no_choice(tmp_path, monkeypatch):
    path = tmp_path / "at36.sqlite"
    with monkeypatch.context() as m:
        m.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:36])
        m.setattr(schema, "SCHEMA_VERSION", 36)
        m.setattr(store, "SCHEMA_VERSION", 36)
        m.setattr(store, "SAFETY_COPY_LAST", 36)
        db = store.create(path, T0)
        with store.write(db):
            db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(NULL,'ask',"
                       "'web:knowledge:1','Accept as knowledge: «Plover 1.0 exists.»?',?)", (T0,))
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        before = {t: raw.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
                  for (t,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    taken, create = [], checkpoints.create

    def watched(db, *args, **kwargs):
        taken.append(db.execute("PRAGMA user_version").fetchone()[0])
        return create(db, *args, **kwargs)
    monkeypatch.setattr(checkpoints, "create", watched)
    db = store.open_existing(path)
    try:
        assert db.execute("PRAGMA user_version").fetchone()[0] == schema.SCHEMA_VERSION == 42   # (and 38 to 42)
        assert taken == [36]
        assert approvals.listing(db) and approvals.skipped(db, SOME) is None
        approvals.choose(db, SOME, True, "cli", T0 + 1)
    finally:
        db.close()
    with closing(sqlite3.connect(path)) as raw:
        after = {t: raw.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
                 for (t,) in raw.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert set(after) - set(before) == set(schema.APPROVAL_TABLES + schema.FORESIGHT_TABLES
                                           + schema.DIALOGUE_TABLES + schema.GROWTH_TABLES + schema.REST_TABLES
                                           + schema.NERVOUS_GROWTH_TABLES)               # (38's, 39's, 42's, empty)
    same = set(before) - {"checkpoints", "counters", "sqlite_sequence", "meta", "deletion_log"}
    assert {t: after[t] for t in same} == {t: before[t] for t in same}


def test_a_restore_keeps_the_live_files_choices_and_an_upgrade_keeps_them_too(tmp_path):
    path = tmp_path / "live.sqlite"
    db = store.create(path, T0)
    try:
        approvals.choose(db, OTHER, True, "console", T0 + 1)          # in the archive: skipped
        cp = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)
        approvals.choose(db, OTHER, False, "cli", T0 + 3)              # live: asked again
        approvals.choose(db, SOME, True, "cli", T0 + 4)                # live only
        out = tmp_path / "restored.sqlite"
        checkpoints.restore(db, cp["id"], out, T0 + 5)
    finally:
        db.close()
    copy = store.open_existing(out)
    try:
        assert approvals.skipped(db=copy, type_id=OTHER) is None       # never turned back off by the archive
        assert approvals.skipped(copy, SOME)["at"] == T0 + 4            # never lost by a restore
    finally:
        copy.close()


def test_a_forget_leaves_the_choices(tmp_path):
    path = tmp_path / "live.sqlite"
    db = store.create(path, T0)
    try:
        approvals.choose(db, SOME, True, "console", T0)
        from neuroscifi.instance import evidence
        evidence.start_epoch(db, "e1", T0)
        governance.forget_epoch(db, "e1", T0 + 1)
        assert approvals.skipped(db, SOME) is not None
    finally:
        db.close()


def _nsf(home, *argv):
    import os
    env = {k: v for k, v in os.environ.items()} | {"NSF_INSTANCE": str(home)}
    return subprocess.run([sys.executable, "-m", "neuroscifi.cli", *argv], capture_output=True, text=True, env=env,
                          timeout=120)


def test_the_command_line_lists_skips_and_asks_again(tmp_path):
    path = tmp_path / "i.sqlite"
    store.create(path, T0).close()
    listed = _nsf(path, "approvals", "list", "--db", str(path))
    assert listed.returncode == 0, listed.stderr
    rows = json.loads(listed.stdout)["approvals"]
    assert [r["type"] for r in rows] == list(approvals.TYPES)
    skipped = _nsf(path, "approvals", "skip", SOME, "--db", str(path))
    assert skipped.returncode == 0, skipped.stderr
    out = json.loads(skipped.stdout)
    assert out["state"].startswith("skipped since ") and out["state"].endswith("on the command line")
    assert out["choice"]["surface"] == "cli"
    asked = json.loads(_nsf(path, "approvals", "ask", SOME, "--db", str(path)).stdout)
    assert asked["state"] == "ask each time"
    bad = _nsf(path, "approvals", "skip", "no.such", "--db", str(path))
    assert bad.returncode != 0


def test_nsf_resolve_skip_forward_confirms_and_saves_and_refuses_it_with_reject(tmp_path):
    from neuroscifi.webcortex import knowledge, scheduler
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, T0)) as db:
        old = knowledge.assert_fact(db, "Reports for project Atlas use metric units", T0)
        new = knowledge.assert_fact(db, "Project Atlas reports use imperial units", T0 + 1)
        (first,) = db.execute("SELECT id FROM pending WHERE scope LIKE 'web:replaces:%'").fetchone()
        proposed = scheduler.monitor_add(db, "numpy releases", T0, interval=7200, authorized_by="pocket:" + "ab" * 8)
    bad = _nsf(path, "resolve", str(first), "no", "--reject", "--skip-forward", "--db", str(path))
    assert bad.returncode == 2 and "skip_forward" in bad.stderr
    phone = _nsf(path, "resolve", str(proposed["pending_id"]), "yes", "--skip-forward", "--db", str(path))
    assert phone.returncode != 0 and "no option" in phone.stderr                  # a phone's proposal: always asked
    done = _nsf(path, "resolve", str(first), "yes", "--skip-forward", "--db", str(path))
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["web"] == {"kind": "replaces", "id": new["id"], "replaced": old["id"],
                                              "status": "superseded"}
    with closing(store.connect(path)) as db:
        assert approvals.skipped(db, "knowledge.replace")["surface"] == "cli"
        assert db.execute("SELECT resolved_at FROM pending WHERE id=?", (proposed["pending_id"],)).fetchone() == (None,)


def test_the_guide_lists_every_type_as_the_registry_does():
    """docs/guide/APPROVALS.md's table is the registry in words: same ids in the same order, the same plain name, where
    asked, what skipping means, and whether it can be undone (a type that is not offered says so)."""
    from pathlib import Path
    page = (Path(__file__).resolve().parents[2] / "docs" / "guide" / "APPROVALS.md").read_text()
    rows = [[c.strip() for c in line.strip("|").split("|")] for line in page.splitlines()
            if line.startswith("| `")]
    assert [r[0].strip("`") for r in rows] == list(approvals.TYPES)
    for (type_id, name, asked, skipping, undo), kind in zip(rows, approvals.TYPES.values()):
        assert (name, asked) == (kind.name, kind.asked), type_id
        assert skipping.replace("**", "") == kind.skipping, type_id
        assert undo.split(":")[0] == ("—" if not kind.built else "yes" if kind.undoable else "no"), type_id
