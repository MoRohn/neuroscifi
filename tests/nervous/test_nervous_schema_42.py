"""Schema 42's side tables of the nervous record, written by nervous/record.py: the daily total of sandbox operations,
which only goes up, and the skill reviews, one due per skill, decided once, gone with the skill and with its body."""
from contextlib import closing
import re
import sqlite3
import threading

import pytest

from neuroscifi.instance import governance, schema, store
from neuroscifi.instance.errors import Conflict, LostLease, NotFound, ValidationError
from neuroscifi.nervous import record, vocab
from test_nervous_schema_30 import EPISODE, TASK, episode_row, task_row
from test_nervous_schema_31 import OTHER, SKILL, _write, skill_row

T0 = 1_800_000_000.0
TODAY = "2027-01-15"


@pytest.fixture
def db(tmp_path):
    db = store.create(tmp_path / "i.sqlite", T0)
    _write(db, *task_row())
    _write(db, *episode_row())
    _write(db, *skill_row(state="active", reason="owner"))
    _write(db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('skill', ?, 'episode', ?)",
           (SKILL, EPISODE))
    _write(db, *skill_row(OTHER, lineage="f" * 16, state="active", reason="owner"))
    yield db
    db.close()


def test_sql_mirrors_python(db):
    assert schema.NERVOUS_REVIEW_TRIGGERS == vocab.REVIEW_TRIGGERS
    assert schema.NERVOUS_REVIEW_DECISIONS == vocab.REVIEW_DECISIONS
    assert schema.NERVOUS_ID_PREFIXES == vocab.ID_PREFIXES
    sql = " ".join(db.execute("SELECT sql FROM sqlite_master WHERE name='nervous_reviews'").fetchone()[0].split())
    for column, words in (("trigger_word", vocab.REVIEW_TRIGGERS), ("decision", ("", *vocab.REVIEW_DECISIONS))):
        found = re.search(rf"\b{column} IN \(([^)]*)\)", sql)[1]
        assert tuple(w.strip().strip("'") for w in found.split(",")) == words


def test_a_days_trial_operations_stop_at_the_cap_and_never_go_down(db):
    assert record.trial_day(db, TODAY) == (0, 0)
    assert record.charge_trial_day(db, TODAY, 30, 50) is True
    assert record.charge_trial_day(db, TODAY, 21, 50) is False                          # all of it or none
    assert record.charge_trial_day(db, TODAY, 20, 50, method=True) is True
    assert record.charge_trial_day(db, TODAY, 1, 50) is False
    assert record.charge_trial_day(db, "2027-01-16", 1, 50) is True
    assert record.charge_trial_day(db, "2027-01-17", 51, 50) is False
    assert record.trial_day(db, TODAY) == (50, 20) and record.trial_day(db, "2027-01-17") == (0, 0)
    for change in ("used=49", "method_used=0"):
        with pytest.raises(sqlite3.IntegrityError, match="never go down"):
            _write(db, f"UPDATE nervous_trial_days SET {change} WHERE day=?", (TODAY,))
    for day, n in (("today", 1), (TODAY, -1), (TODAY, True), (TODAY, 1.5)):
        with pytest.raises(ValidationError):
            record.charge_trial_day(db, day, n, 50)


def test_a_worker_that_lost_its_lease_charges_nothing(db):
    def lost(_db):
        raise LostLease("the step is no longer held by this worker")
    with pytest.raises(LostLease):
        record.charge_trial_day(db, TODAY, 5, 50, guard=lost)
    assert record.trial_day(db, TODAY) == (0, 0)


def test_four_workers_never_pass_the_cap_together(db, tmp_path):
    charged, errors = [], []

    def work():
        try:
            with closing(store.connect(tmp_path / "i.sqlite")) as mine:
                charged.extend(record.charge_trial_day(mine, TODAY, 3, 50) for _ in range(10))
        except Exception as exc:                    # shown by the assert below, with what it was
            errors.append(repr(exc))
    workers = [threading.Thread(target=work) for _ in range(4)]
    for w in workers:
        w.start()
    for w in workers:
        w.join()
    assert errors == [] and len(charged) == 40
    assert sum(charged) == 16 and record.trial_day(db, TODAY) == (48, 0)


def test_a_skill_has_one_review_due_and_a_review_is_decided_once(db):
    rid = record.add_review(db, SKILL, "overdue", T0 + 1)
    assert record.add_review(db, SKILL, "live_failure", T0 + 2) == rid                    # the one already due
    assert record.add_review(db, OTHER, "inactive", T0 + 3) != rid
    record.decide_review(db, rid, "consolidate", T0 + 4, figures={"passed": 3, "share": 0.75}, other=OTHER)
    (held,) = record.reviews(db, skill_id=SKILL)
    assert (held["state"], held["trigger_word"], held["decision"], held["figures"], held["other"], held["decided_at"]) \
        == ("done", "overdue", "consolidate", {"passed": 3, "share": 0.75}, OTHER, T0 + 4)
    with pytest.raises(Conflict):
        record.decide_review(db, rid, "keep", T0 + 5)
    with pytest.raises(sqlite3.IntegrityError, match="decided once"):
        _write(db, "UPDATE nervous_reviews SET decision='keep' WHERE id=?", (rid,))
    assert record.add_review(db, SKILL, "restore", T0 + 6) != rid                         # a later one is a new row
    assert [r["trigger_word"] for r in record.reviews(db, state="due")] == ["inactive", "restore"]


def test_a_review_holds_fixed_words_and_figures_of_a_held_skill(db):
    with pytest.raises(NotFound):
        record.add_review(db, "nk_" + "9" * 32, "overdue", T0)
    with pytest.raises(ValidationError):
        record.add_review(db, SKILL, "looks_odd", T0)
    rid = record.add_review(db, SKILL, "overdue", T0)
    with pytest.raises(ValidationError):
        record.decide_review(db, rid, "ponder", T0)
    with pytest.raises((ValidationError, sqlite3.IntegrityError)):
        record.decide_review(db, rid, "keep", T0, figures={"said": "It renames my letters"})
    assert record.reviews(db)[0]["state"] == "due"


def test_a_review_goes_with_its_skill_and_with_the_skills_body(db):
    mine, other = record.add_review(db, SKILL, "overdue", T0), record.add_review(db, OTHER, "overdue", T0)
    assert governance.forget_research(db, TASK, T0 + 5)["status"] == "forgotten"           # SKILL's source
    assert db.execute("SELECT state, reason, body FROM nervous_skills WHERE id=?", (SKILL,)).fetchone() == \
        ("retired", "source_forgotten", None)
    assert [r["id"] for r in record.reviews(db)] == [other] and mine != other
    _write(db, "DELETE FROM nervous_skills WHERE id=?", (OTHER,))
    assert record.reviews(db) == []
