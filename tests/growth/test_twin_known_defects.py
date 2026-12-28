"""Defects of 05ee925e that the twin work found, in small. Each test asserts what the product does WRONG today, on
purpose, so that the defect is on record and its mending is noticed. This file is their only guard: KNOWN_DEFECTS
(test_twin_run.py) is empty."""
import json

import pytest

from neuroscifi.instance import checkpoints, store
from neuroscifi.nervous import skills

T0 = 1_800_000_000.0
FIRST, SECOND = "nk_" + "1" * 32, "nk_" + "2" * 32


@pytest.fixture
def live(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    yield db, path
    db.close()


def _ledger_of(db, skill: str):
    """(the skill's ledger_id, the lineage and decision of the ledger row it names, or None when there is none)."""
    number = db.execute("SELECT ledger_id FROM nervous_skills WHERE id=?", (skill,)).fetchone()[0]
    row = db.execute("SELECT change, decision FROM improvement_ledger WHERE id=?", (number,)).fetchone()
    return number, row and (row[0].split()[1], row[1])


def test_known_defect_a_restore_keeps_only_the_latest_revert_per_capability(live, tmp_path):
    """INVERT THIS TEST WHEN THE DEFECT IS MENDED: it asserts the wrong behaviour, present on 05ee925e. The scripted week
    (test_twin_run.py) no longer exercises it: the defect needs two skills undone after one checkpoint, and since a
    folder skill is learned only from goals that say a folder (difference 14) the week has one skill to undo there.
    Two skills in use are archived, then the owner undoes both. The restore carries the live skill rows with their
    ledger_id, but of the two reverts only the latest, under a new id. Right would be: in the copy each skill's
    ledger_id names its own revert, as in the live file."""
    db, path = live
    with store.write(db):
        for skill, lineage in ((FIRST, "a" * 16), (SECOND, "b" * 16)):
            db.execute("INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, "
                       "intent_class, verbs, body, body_digest, support, origin_device, created_at, state_at, "
                       "updated_at) VALUES(?,?,1,'eligible','trials_passed','files',?,?,?,?,?,3,'home',?,?,?)",
                       (skill, lineage, "0" * 16, lineage, json.dumps(["organize"]), json.dumps({"steps": []}),
                        "e" * 64, T0, T0, T0))
    for skill in (FIRST, SECOND):
        skills.promote(db, skill, T0 + 1)
    archived = checkpoints.create(db, path, tmp_path / "cps", T0 + 2)["id"]
    for skill in (FIRST, SECOND):
        skills.demote(db, skill, T0 + 3)
    assert _ledger_of(db, FIRST) == (3, ("a" * 16, "revert")) and _ledger_of(db, SECOND) == (4, ("b" * 16, "revert"))

    checkpoints.restore(db, archived, tmp_path / "restored.sqlite", T0 + 4)
    copy = store.open_existing(tmp_path / "restored.sqlite")
    try:
        assert copy.execute("SELECT count(*) FROM improvement_ledger WHERE decision='revert'").fetchone()[0] == 1
        assert _ledger_of(copy, FIRST) == (3, ("b" * 16, "revert"))       # wrong: the other skill's revert
        assert _ledger_of(copy, SECOND) == (4, None)                      # wrong: no such row
    finally:
        copy.close()
