"""The prediction ledger's writes (mcs/ledger.py; docs/mcs/ARCHITECTURE.md 3.3, 4, 15), through real executive runs:
nothing is written or called with `mcs_observe` off; with it on one row per change question and per earlier-setup
question, settled by the owner's answer and made void by expiry or withdrawal, filled once; never a row about a scope
or an epoch without a learning reading; a failure inside the ledger changes no decision; the retention of 3.3."""
import json
import logging
import sqlite3

import pytest

from neuroscifi.instance import beliefs, evidence, executive, store
from neuroscifi.mcs import contracts, ledger, lineage
from _ledger_world import DAY, PARTNER, T0, World, create, prediction, product, refs, rows

HEX = "0123456789abcdef"


@pytest.fixture
def observed(tmp_path):
    db = create(tmp_path / "on.sqlite", observe=True)
    try:
        yield db
    finally:
        db.close()


def _episode(db, *, confirm=True, answer_epoch=False):
    """A change question answered, an earlier-setup question answered (or not), then a week of silence."""
    w = World(db)
    asked = w.remounted()
    executive.resolve(db, asked["pending_id"], "yes, it was remounted", T0 + 101, confirm=confirm)
    again = w.returned()
    if answer_epoch:
        executive.resolve(db, again["pending_id"], "a new setup", T0 + 201, confirm=False)
    out = [asked, again, executive.decide(db, "tomorrow", T0 + 9 * DAY, record=True)]
    return w, out


# ---- off: nothing ---------------------------------------------------------------------------------------------------

def test_with_the_setting_off_nothing_is_written_and_the_ledger_is_never_called(tmp_path, monkeypatch):
    calls = []
    for name in ("emit", "settle"):
        monkeypatch.setattr(ledger, name, lambda *a, _n=name, **k: calls.append(_n))
    db = create(tmp_path / "off.sqlite", observe=False)
    try:
        _episode(db)
        assert store.config(db).mcs_observe is False
        assert calls == []
        assert rows(db) == [] and rows(db, "mcs_refs") == []
    finally:
        db.close()


# ---- on: one row per question, its outcome once -----------------------------------------------------------------------

def test_a_change_question_writes_one_change_alarm_with_digests_and_fixed_words_only(observed):
    w = World(observed)
    evidence.start_epoch(observed, "desk", T0)
    w.rounds("desk", 12)
    w.rounds("desk", 6, partner=1)
    change = beliefs.detect_change(observed, "desk")
    asked = executive.decide(observed, "desk", T0 + 100, record=True)
    assert asked["scope"] == f"partner:{PARTNER}" and change["scope"] == asked["scope"]
    row = prediction(observed, asked["pending_id"])
    assert row["id"].startswith("mpr_") and len(row["id"]) == 36 and not row["id"][4:].strip(HEX)
    assert (row["family"], row["target_kind"], row["mechanism"], row["mechanism_version"], row["settlement_rule"],
            row["status"]) == ("change.alarm", "question", "beliefs.detect_change", "v1", "owner_answer", "open")
    assert row["scope_digest"] == lineage.digest(observed, "desk", "word", PARTNER)
    assert row["epoch_digest"] == lineage.digest(observed, "desk")
    assert (row["issued_at"], row["due_at"]) == (T0 + 100, T0 + 100 + executive.QUESTION_TTL_SECONDS)
    assert row["issued_state_version"] == store.state_version(observed)
    assert json.loads(row["distribution"]) == {"p": beliefs._logistic(change["llr"]), "llr": change["llr"]}
    assert row["outcome"] is row["outcome_source"] is row["settled_at"] is None
    assert refs(observed, row["id"]) == sorted([("question", str(asked["pending_id"])),
                                                ("epoch", lineage.digest(observed, "desk")),
                                                ("reading", str(change["since_seq"]))])
    for value in rows(observed)[0] + tuple(v for r in rows(observed, "mcs_refs") for v in r):
        assert PARTNER.lower() not in str(value).lower() and "desk" not in str(value)
    # re-deciding the same open question opens no second prediction
    again = executive.decide(observed, "desk", T0 + 110, record=True)
    assert again["pending_id"] == asked["pending_id"] and len(rows(observed)) == 1


def test_an_earlier_setup_question_writes_one_epoch_match(observed):
    w = World(observed)
    asked = w.remounted()
    executive.resolve(observed, asked["pending_id"], "yes", T0 + 101, confirm=True)
    evidence.start_epoch(observed, "tomorrow", T0 + 150)
    w.rounds("tomorrow", 4)
    match = beliefs.match_epochs(observed, "tomorrow", last=beliefs.MATCH_EVENTS)
    again = executive.decide(observed, "tomorrow", T0 + 200, record=True)
    assert again["scope"] == "epoch:desk"
    row = prediction(observed, again["pending_id"])
    assert (row["family"], row["mechanism"], row["scope_digest"]) == ("epoch.match", "beliefs.match_epochs", None)
    assert row["epoch_digest"] == lineage.digest(observed, "tomorrow")
    assert json.loads(row["distribution"]) == {"p": match["best_posterior"]}
    assert refs(observed, row["id"]) == sorted([("question", str(again["pending_id"])),
                                                ("epoch", lineage.digest(observed, "tomorrow")),
                                                ("epoch", lineage.digest(observed, "desk"))])


@pytest.mark.parametrize("confirm, status, outcome", [(True, "settled", {"value": 1}),
                                                      (False, "settled", {"value": 0}), (None, "void", None)])
def test_the_owner_s_answer_settles_a_change_alarm(observed, confirm, status, outcome):
    asked = World(observed).remounted()
    executive.resolve(observed, asked["pending_id"], "the owner's answer", T0 + 101, confirm=confirm)
    row = prediction(observed, asked["pending_id"])
    assert (row["status"], row["settled_at"]) == (status, T0 + 101)
    assert (json.loads(row["outcome"]) if row["outcome"] else None) == outcome
    assert row["outcome_source"] == ("owner" if outcome else None)


@pytest.mark.parametrize("confirm, status, outcome", [(True, "settled", {"value": 1}),
                                                      (False, "settled", {"value": 0}), (None, "void", None)])
def test_continue_there_or_new_setup_settles_an_epoch_match(observed, confirm, status, outcome):
    w = World(observed)
    executive.resolve(observed, w.remounted()["pending_id"], "yes", T0 + 101, confirm=True)
    asked = w.returned()
    executive.resolve(observed, asked["pending_id"], "the owner's answer", T0 + 201, confirm=confirm)
    row = prediction(observed, asked["pending_id"])
    assert (row["status"], json.loads(row["outcome"]) if row["outcome"] else None) == (status, outcome)


def test_an_expired_question_and_a_withdrawn_one_settle_void(observed):
    w = World(observed)
    changed = w.remounted()
    asked = w.returned()                                    # the change question stays open: it expires
    w.rounds("tomorrow", 6)                                 # past MATCH_EVENTS: rule 4b no longer asks, so withdrawn
    withdrawn = executive.decide(observed, "tomorrow", T0 + 300, record=True)
    later = executive.decide(observed, "tomorrow", T0 + 8 * DAY, record=True)
    assert asked["pending_id"] in withdrawn["closed_pending"] and changed["pending_id"] in later["expired_pending"]
    for pid, when in ((asked["pending_id"], T0 + 300), (changed["pending_id"], T0 + 8 * DAY)):
        row = prediction(observed, pid)
        assert (row["status"], row["outcome"], row["outcome_source"], row["settled_at"]) == ("void", None, None, when)


def test_an_outcome_is_filled_once_and_the_issued_columns_never_change(observed):
    asked = World(observed).remounted()
    executive.resolve(observed, asked["pending_id"], "yes", T0 + 101, confirm=True)
    before = rows(observed)
    assert ledger.settle(observed, asked["pending_id"], False, T0 + 102) == 0          # already settled: nothing
    assert ledger.emit(observed, T0 + 103, epoch="desk", ended=[asked["pending_id"]]) is None
    assert rows(observed) == before
    for statement in ("UPDATE mcs_predictions SET outcome='{\"value\":0}'", "UPDATE mcs_predictions SET status='void'",
                      "UPDATE mcs_predictions SET distribution='{\"p\":0.1}'", "UPDATE mcs_predictions SET due_at=1"):
        with pytest.raises(sqlite3.IntegrityError):
            observed.execute(statement)


# ---- never about a scope or an epoch without a learning reading ------------------------------------------------------

def _question(db, epoch, kind, scope):
    return db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                      (epoch, kind, scope, "q", T0)).lastrowid


def test_no_row_is_written_about_a_scope_or_an_epoch_that_holds_no_learning_reading(observed):
    w = World(observed)
    w.remounted()
    held = beliefs.detect_change(observed, "desk")
    since = held["since_seq"]
    evidence.start_epoch(observed, "quiet", T0)           # an epoch with memory-only readings only
    evidence.observe(observed, {"id": "quiet-1", "epoch": "quiet", "channel": "word", "action": 0, "bit": 0,
                                "root": "ghost", "consent": "memory_only"}, T0 + 500)
    evidence.observe(observed, {"id": "desk-m", "epoch": "desk", "channel": "word", "action": 0, "bit": 0,
                                "root": "ghost", "consent": "memory_only"}, T0 + 501)

    def alarm(epoch, scope, since=since):
        q = _question(observed, epoch, "calibrate", scope)
        change = dict(held, scope=scope, since_seq=since)
        return ledger.emit(observed, T0 + 600, epoch=epoch, question=q, kind="calibrate", scope=scope, change=change)

    def match(epoch, earlier):
        q = _question(observed, epoch, "ask", f"epoch:{earlier}")
        return ledger.emit(observed, T0 + 600, epoch=epoch, question=q, kind="ask", scope=f"epoch:{earlier}",
                           matched=(earlier, {"best_posterior": 0.9}))

    before = rows(observed)                                         # the executive's own row of the remount
    assert alarm("desk", "partner:ghost") is None                  # memory-only readings teach nothing
    assert alarm("desk", "camera:never-seen") is None
    assert alarm("quiet", "partner:ghost") is None                 # nor about an epoch without a learning reading
    assert alarm("quiet", "mechanism") is None
    assert alarm("desk", f"partner:{PARTNER}", since=10**9) is None   # nor naming a reading that is not held
    evidence.start_epoch(observed, "empty", T0)
    assert match("desk", "empty") is None and match("quiet", "desk") is None and match("desk", "quiet") is None
    assert rows(observed) == before
    # the controls: the same calls about what is held write their row
    assert alarm("desk", f"partner:{PARTNER}") and alarm("desk", "mechanism") and match("desk", "desk") is None
    evidence.start_epoch(observed, "lab", T0)
    w.rounds("lab", 2)
    assert match("lab", "desk")
    assert len(rows(observed)) == len(before) + 3


# ---- a failure inside the ledger changes nothing the executive does ------------------------------------------------

def _boom(*args, **kwargs):
    raise RuntimeError("the ledger failed")


@pytest.mark.parametrize("failure", ["emit", "settle", "inner_emit", "refused_word", "retain", "import"])
def test_a_failure_inside_the_ledger_never_changes_a_decision_or_an_answer(tmp_path, monkeypatch, caplog, failure):
    off = create(tmp_path / "off.sqlite", observe=False)
    _, expected = _episode(off)
    expected_tables = product(off)
    off.close()
    if failure in ("emit", "settle"):
        monkeypatch.setattr(ledger, failure, _boom)
    elif failure == "retain":
        monkeypatch.setattr(lineage, "retain", _boom)
    elif failure == "inner_emit":
        monkeypatch.setattr(ledger, "_emit", _boom)
    elif failure == "refused_word":                      # the database refuses the row; its references must go too
        monkeypatch.setattr(ledger, "_VERSION", "v2")
    else:
        import builtins
        real = builtins.__import__

        def no_ledger(name, globals=None, locals=None, fromlist=(), level=0):
            if fromlist and "ledger" in fromlist and name in ("mcs", "neuroscifi.mcs"):
                raise ImportError("no ledger")
            return real(name, globals, locals, fromlist, level)
        monkeypatch.setattr(builtins, "__import__", no_ledger)
    on = create(tmp_path / "on.sqlite", observe=True)
    try:
        with caplog.at_level(logging.WARNING):
            _, seen = _episode(on)
        assert seen == expected
        assert product(on) == expected_tables
        assert any("MCS" in r.getMessage() and "unchanged" in r.getMessage() for r in caplog.records)
        if failure in ("emit", "inner_emit", "refused_word", "import"):
            assert rows(on) == [] and rows(on, "mcs_refs") == []
        if failure == "settle":
            assert {r[-1] for r in rows(on)} == {"open", "void"}        # written, never settled
    finally:
        on.close()


@pytest.mark.parametrize("config", [{}, {"executive_rule": "information-v1", "decision_information": True}])
def test_with_the_setting_on_the_executive_returns_and_records_what_it_does_with_it_off(tmp_path, config):
    off = create(tmp_path / "off.sqlite", observe=False, **config)
    on = create(tmp_path / "on.sqlite", observe=True, **config)
    try:
        assert _episode(off, answer_epoch=True)[1] == _episode(on, answer_epoch=True)[1]
        assert product(off) == product(on)
        assert rows(off) == [] and len(rows(on)) == 2
        assert {r[0]: r[-1] for r in on.execute("SELECT family, status FROM mcs_predictions")} == \
            {"change.alarm": "settled", "epoch.match": "settled"}
    finally:
        off.close()
        on.close()


# ---- retention (ARCHITECTURE 3.3) ------------------------------------------------------------------------------------

def test_open_rows_expire_thirty_days_after_due_and_closed_rows_go_after_four_hundred_days(observed):
    w = World(observed)
    asked = w.remounted()
    pid = prediction(observed, asked["pending_id"])["id"]
    due = T0 + 100 + executive.QUESTION_TTL_SECONDS
    assert lineage.retain(observed, due + 30 * DAY) == {}
    assert prediction(observed, asked["pending_id"])["status"] == "open"
    assert lineage.retain(observed, due + 30 * DAY + 1) == {"expired": 1}
    assert (prediction(observed, asked["pending_id"])["status"],
            prediction(observed, asked["pending_id"])["settled_at"]) == ("expired", due + 30 * DAY + 1)
    closed = due + 30 * DAY + 1
    assert lineage.retain(observed, closed + 400 * DAY) == {}
    assert lineage.retain(observed, closed + 400 * DAY + 1) == {"deleted": 1}
    assert rows(observed) == [] and refs(observed, pid) == []


def test_beyond_the_row_limit_the_oldest_closed_rows_go_first_then_the_oldest_open(observed, monkeypatch):
    monkeypatch.setattr(contracts, "PREDICTION_MAX_ROWS", 2)
    asked = World(observed).remounted()
    change = beliefs.detect_change(observed, "desk")
    executive.resolve(observed, asked["pending_id"], "no", T0 + 101, confirm=False)     # the executive's row: closed
    first = prediction(observed, asked["pending_id"])["id"]
    made, questions = [], []

    def one(k):
        q = _question(observed, "desk", "calibrate", f"partner:{PARTNER}")
        questions.append(q)
        made.append(ledger.emit(observed, T0 + 300 + k, epoch="desk", question=q, kind="calibrate",
                                scope=f"partner:{PARTNER}", change=change, due_at=T0 + 300 + k + DAY))
        return [r[0] for r in rows(observed)]

    assert one(0) == [first, made[0]]                         # at the limit: nothing goes
    assert one(1) == [made[0], made[1]]                       # one over: the closed row went, not an open one
    ledger.settle(observed, questions[1], True, T0 + 400)     # the newer one closes
    assert one(2) == [made[0], made[2]]                       # the closed one goes although an open one is older
    assert one(3) == [made[2], made[3]]                       # all open: the oldest open goes
    assert refs(observed, made[0]) == refs(observed, made[1]) == refs(observed, first) == []


def test_retention_runs_with_every_recorded_decision(observed):
    asked = World(observed).remounted()
    executive.resolve(observed, asked["pending_id"], "yes", T0 + 101, confirm=True)
    executive.decide(observed, "desk", T0 + 101 + 400 * DAY, record=True)
    assert prediction(observed, asked["pending_id"])["status"] == "settled"
    executive.decide(observed, "desk", T0 + 101 + 400 * DAY + 1, record=True)
    assert prediction(observed, asked["pending_id"]) is None
