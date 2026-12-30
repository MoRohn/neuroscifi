"""growth/forecasts.py: a forecast is written before its outcome, never rewritten, and resolved once; what was not
observed is `unknown`, and an unused window `expired`, neither of them a failure."""
import sqlite3

import pytest

import growthkit as kit
from growthkit import DAY, T0
from neuroscifi.growth import forecasts, vocab
from neuroscifi.growth import store as growth
from neuroscifi.instance.errors import Conflict, NotFound, ValidationError


@pytest.fixture
def db(tmp_path):
    db = kit.individual(tmp_path / "i.sqlite")
    yield db
    db.close()


@pytest.mark.parametrize("outcome", vocab.OUTCOMES)
def test_an_outcome_is_written_once_in_its_own_word(db, outcome):
    fid = kit.forecast(db)
    held = forecasts.get(db, fid)
    assert (held["state"], held["outcome"], held["resolved_at"], held["probability"]) == ("open", "", None, 0.25)
    forecasts.resolve(db, fid, outcome, T0 + 5, ready=outcome == "hit")
    held = forecasts.get(db, fid)
    assert (held["state"], held["outcome"], held["resolved_at"], held["ready"]) == \
        ("resolved", outcome, T0 + 5, int(outcome == "hit"))
    for again in vocab.OUTCOMES:
        with pytest.raises(Conflict):
            forecasts.resolve(db, fid, again, T0 + 6)
        if again != outcome:
            with pytest.raises(sqlite3.IntegrityError, match="resolved once"):
                kit.write(db, "UPDATE growth_forecasts SET outcome=? WHERE id=?", (again, fid))
    with pytest.raises(sqlite3.IntegrityError):
        kit.write(db, "UPDATE growth_forecasts SET state='open', outcome='', resolved_at=NULL, ready=NULL WHERE id=?",
                  (fid,))


def test_an_outcome_is_never_older_than_the_forecast(db):
    fid = kit.forecast(db)
    with pytest.raises(ValidationError):
        forecasts.resolve(db, fid, "hit", T0 - 1)
    with pytest.raises(sqlite3.IntegrityError, match="before its outcome"):
        kit.write(db, "UPDATE growth_forecasts SET state='resolved', outcome='hit', resolved_at=? WHERE id=?",
                  (T0 - 1, fid))
    with pytest.raises(NotFound):
        forecasts.resolve(db, "gf_" + "f" * 32, "hit", T0)
    with pytest.raises(ValidationError):
        forecasts.resolve(db, fid, "probably", T0)
    assert forecasts.get(db, fid)["state"] == "open"


def test_the_columns_of_the_decision_are_never_rewritten_and_the_projects_digest_may_be_cleared(db):
    kit.task(db, 1)
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))])
    fid = kit.forecast(db, project="Harbour House", opportunity_id=oid, choice="wait", without="none")
    changes = {"kind": "abstain", "subject": "other", "rank": 2, "probability": 0.9, "inputs": '{"seen":9}',
               "alternatives": '["a"]', "choice": "act", "without": "x", "version": "need_v2", "demand": "scheduled",
               "operation": "f" * 16, "check_word": "gap_lasted", "committed_at": T0 - 1, "due_at": T0,
               "expires_at": T0 + 9 * DAY, "revises": "gf_" + "1" * 32, "opportunity_id": None}
    fixed = set(forecasts.COLUMNS) - {"id", "project_digest", "state", "outcome", "ready", "resolved_at", "resolved_ref"}
    assert set(changes) == fixed
    before = forecasts.get(db, fid)
    for column, value in changes.items():
        with pytest.raises(sqlite3.IntegrityError, match="decision"):
            kit.write(db, f"UPDATE growth_forecasts SET {column}=? WHERE id=?", (value, fid))
    assert forecasts.get(db, fid) == before
    forecasts.resolve(db, fid, "hit", T0 + 1)
    assert before["project_digest"] == growth.project_digest(db, "Harbour House")
    kit.write(db, "UPDATE growth_forecasts SET project_digest=NULL WHERE id=?", (fid,))
    assert forecasts.get(db, fid)["project_digest"] is None
    with pytest.raises(sqlite3.IntegrityError, match="only ever cleared"):
        kit.write(db, "UPDATE growth_forecasts SET project_digest=? WHERE id=?", ("f" * 16, fid))


def test_a_revision_is_a_new_row_that_names_the_one_it_closes(db):
    first = kit.forecast(db)
    second = forecasts.revise(db, first, T0 + 60, probability=0.5, inputs={"seen": 4})
    old, new = forecasts.get(db, first), forecasts.get(db, second)
    assert (old["state"], old["outcome"], old["probability"]) == ("revised", "", 0.25)
    assert (new["state"], new["revises"], new["committed_at"], new["probability"], new["inputs"], new["subject"]) == \
        ("open", first, T0 + 60, 0.5, {"seen": 4}, "files_create")
    for again in (lambda: forecasts.revise(db, first, T0 + 61), lambda: forecasts.resolve(db, first, "miss", T0 + 61)):
        with pytest.raises(Conflict):
            again()
    for bad in ({"outcome": "hit"}, {"committed_at": T0}, {"kind": "abstain"}, {"mood": 1}):
        with pytest.raises(ValidationError):
            forecasts.revise(db, second, T0 + 61, **bad)


def test_an_abstention_has_no_probability_and_every_other_kind_has_one(db):
    kit.forecast(db, kind="abstain", probability=None)
    for bad in ({"kind": "abstain", "probability": 0.5}, {"probability": None}, {"probability": 1.5},
                {"probability": float("nan")}, {"probability": True}, {"kind": "hunch"}, {"check_word": "seems_right"},
                {"demand": "urgent"}):
        with pytest.raises(ValidationError):
            kit.forecast(db, **bad)
    for bad in ({"subject": "My tax folder"}, {"inputs": {"said": "do my taxes"}}, {"expires_at": T0 - 1},
                {"choice": "Wait, please"}, {"version": "opportunity:go_" + "1" * 32}):
        with pytest.raises(sqlite3.IntegrityError):
            kit.forecast(db, **bad)
    assert len(forecasts.forecasts(db)) == 1


def test_a_closed_window_is_listed_for_its_caller_and_stays_open_until_said(db):
    early, late = kit.forecast(db, expires_at=T0 + 10), kit.forecast(db)
    assert [f["id"] for f in forecasts.past_due(db, T0 + 10)] == [early]
    assert forecasts.get(db, early)["state"] == "open"
    forecasts.resolve(db, early, "expired", T0 + 10)
    assert forecasts.past_due(db, T0 + 10) == []
    assert [f["id"] for f in forecasts.forecasts(db, state="open", kind="need", subject="files_create")] == [late]
