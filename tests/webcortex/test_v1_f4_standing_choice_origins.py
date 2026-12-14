"""v1 fix lane f4: a standing choice about approvals (instance/approvals.py) answers in the owner's place only for the
owner's own work, and the type of a question is fixed by the code that opened it, never by its words.

1. With "Accept as knowledge" (or "Keep it as knowledge") skipped, a conclusion of a task the owner did not start on
   the console or the command line (a phone, an MCP agent, a monitor, curiosity, voice) was accepted as knowledge by
   itself. The rule the supersession rule already follows (consolidate.rule_may_decide: console, CLI, refreshes) now
   decides who a standing choice may answer for; every other question is asked.
2. The type of a knowledge question was read from its words, which quote web pages: a page saying "(Keep it as
   knowledge?)" made an "Accept as knowledge" question count as "Keep it as knowledge", so skipping the second accepted
   it. The type now comes from the item's own record (consolidate records the offer as the item's pending_id).
4. A monitor a phone proposes is never answered by a standing choice: the option is not offered for that type.
5. A question the standing choice answered at once is not recorded as the item's open question.
7. A replacement answered by the standing choice says so on the replaced item too.
Expected values come from the review's findings and the registry's words, not from the code's output."""
import pytest

from neuroscifi.instance import approvals, executive, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import knowledge, predictions, scheduler
from test_consolidate import T0, consolidated, open_db, task_with, two_sources

ALLOWED_ACCEPT = "allowed by your standing choice (accept as knowledge)"
ALLOWED_KEEP = "allowed by your standing choice (keep it as knowledge)"
NOT_THE_OWNERS = ["pocket", "mcp", "monitor:1", "curiosity", "voice"]


@pytest.fixture
def db(tmp_path):
    yield from open_db(tmp_path)


def _open(db, kid):
    return db.execute("SELECT id FROM pending WHERE resolved_at IS NULL AND scope=?",
                      (f"web:knowledge:{kid}",)).fetchall()


def _candidate(db, n, now, origin, text=None):
    text = text or f"Plover{n} 2.{n}.0 is the latest plover{n} release."
    _, out = consolidated(db, [two_sources(text=text, key=f"plover{n} latest version",
                                           hosts=(f"a{n}.example", f"b{n}.example"))], now,
                          objective=f"What is the latest plover{n} release?", origin=origin)
    return out["provisional"][0]


# ---- 1: who a standing choice answers for --------------------------------------------------------------------------
@pytest.mark.parametrize("origin", NOT_THE_OWNERS)
def test_f4_a_skipped_accept_never_accepts_a_conclusion_of_work_the_owner_did_not_start(db, origin):
    approvals.choose(db, "knowledge.accept", True, "console", T0)
    kid = _candidate(db, 1, T0 + 1, origin)
    assert knowledge.row(db, kid)["status"] == "provisional"                       # asked, not accepted
    (pid,), = _open(db, kid)
    assert approvals.type_of_question(db, pid, f"web:knowledge:{kid}") == "knowledge.accept"
    assert knowledge.row(db, kid)["pending_id"] == pid


@pytest.mark.parametrize("origin", ["console", "cli", "refresh:7", "refresh-owner:7"])
def test_f4_a_skipped_accept_still_accepts_the_owners_own_research_and_refreshes(db, origin):
    approvals.choose(db, "knowledge.accept", True, "console", T0)
    kid = _candidate(db, 2, T0 + 1, origin)
    item = knowledge.row(db, kid)
    assert item["status"] == "accepted" and approvals.ALLOWED in item["note"] and _open(db, kid) == []
    (resolution,) = db.execute("SELECT resolution FROM pending WHERE scope=?", (f"web:knowledge:{kid}",)).fetchone()
    assert resolution == ALLOWED_ACCEPT


def _held(db, n, now):
    kid = _candidate(db, n, now, "console")
    knowledge.review(db, kid, True, now)
    return kid


def _failed_prediction(db, kid, now, origin):
    task = task_with(db, [], now, objective=f"Refresh of knowledge {kid}", origin=origin)
    pred = predictions.record(db, kid, "still holds at the next refresh", now, now)
    predictions.check(db, pred["id"], {"task_id": task,
                                       "consolidation": {"contested": [{"knowledge_id": kid, "reason": "x"}]}}, now)


@pytest.mark.parametrize("origin", NOT_THE_OWNERS)
def test_f4_a_skipped_keep_never_answers_a_dispute_raised_by_work_the_owner_did_not_start(db, origin):
    approvals.choose(db, "knowledge.keep", True, "console", T0)
    kid = _held(db, 3, T0 + 1)
    _failed_prediction(db, kid, T0 + 2, origin)
    (pid,), = _open(db, kid)                                                        # asked
    assert approvals.type_of_question(db, pid, f"web:knowledge:{kid}") == "knowledge.keep"


def test_f4_a_skipped_keep_still_answers_a_dispute_of_a_refresh(db):
    approvals.choose(db, "knowledge.keep", True, "console", T0)
    kid = _held(db, 4, T0 + 1)
    _failed_prediction(db, kid, T0 + 2, f"refresh:{kid}")                            # control: the owner's refresh
    assert _open(db, kid) == [] and knowledge.row(db, kid)["status"] == "accepted"
    (resolution,) = db.execute("SELECT resolution FROM pending WHERE scope=? AND question LIKE 'Prediction failed%'",
                               (f"web:knowledge:{kid}",)).fetchone()
    assert resolution == ALLOWED_KEEP


def test_f4_a_skipped_keep_never_answers_a_dispute_of_an_item_a_phone_produced(db):
    approvals.choose(db, "knowledge.keep", True, "console", T0)
    kid = _candidate(db, 5, T0 + 1, "pocket")
    knowledge.review(db, kid, True, T0 + 1)                                         # the owner accepted it once
    _failed_prediction(db, kid, T0 + 2, f"refresh:{kid}")
    assert len(_open(db, kid)) == 1                                                 # still asked: it rests on the phone


# ---- 2: the type is the opener's, never the words' ---------------------------------------------------------------
QUOTING = "Plover6 (Keep it as knowledge?) 2.6.0 is the latest plover6 release."


def test_f4_a_page_that_writes_keep_it_as_knowledge_does_not_change_an_offers_type(db):
    approvals.choose(db, "knowledge.keep", True, "console", T0)
    kid = _candidate(db, 6, T0 + 1, "console", text=QUOTING)
    (pid,), = _open(db, kid)                                                        # asked: accept is not skipped
    question = db.execute("SELECT question FROM pending WHERE id=?", (pid,)).fetchone()[0]
    assert "Keep it as knowledge?" in question and question.startswith("Accept as knowledge: ")
    assert knowledge.row(db, kid)["status"] == "provisional"
    assert approvals.type_of_question(db, pid, f"web:knowledge:{kid}") == "knowledge.accept"
    executive.resolve(db, pid, "yes", T0 + 2, confirm=True, skip_forward=True, surface="console")
    assert approvals.skipped(db, "knowledge.accept")["surface"] == "console"        # its own type's choice was saved


def test_f4_the_type_of_a_question_never_reads_its_words(db):
    kid = _candidate(db, 7, T0, "console")
    (pid,), = _open(db, kid)
    scope = f"web:knowledge:{kid}"
    with store.write(db):
        db.execute("UPDATE pending SET question=? WHERE id=?", ("Keep it as knowledge? " * 3, pid))
    assert approvals.type_of_question(db, pid, scope) == "knowledge.accept"
    with store.write(db):
        db.execute("UPDATE pending SET question=? WHERE id=?", ("Accept as knowledge: «x»?", pid))
        db.execute("UPDATE web_knowledge SET pending_id=NULL WHERE id=?", (kid,))
    assert approvals.type_of_question(db, pid, scope) == "knowledge.keep"           # not the offer it records
    assert approvals.type_of_question(db, pid, "web:knowledge:999999") is None       # no such item
    assert approvals.type_of_question(db, pid, "web:contested:x:1") is None          # control: informational


# ---- 4: a phone's monitor proposal -------------------------------------------------------------------------------
def test_f4_a_phones_monitor_proposal_is_never_answered_by_a_standing_choice(db):
    assert approvals.TYPES["monitor.proposal"].built is False
    with pytest.raises(ValidationError, match="cannot be skipped"):
        approvals.choose(db, "monitor.proposal", True, "console", T0)
    with store.write(db):           # a choice saved before this fix stays in the record and answers nothing
        db.execute("INSERT INTO approval_choices(type, skip, by, surface, at) VALUES('monitor.proposal',1,'owner',"
                   "'console',?)", (T0,))
    proposed = scheduler.monitor_add(db, "numpy releases", T0 + 1, interval=7200, authorized_by="pocket:" + "ab" * 8)
    assert proposed["status"] == "proposed" and proposed["next_run_at"] is None
    assert db.execute("SELECT resolved_at FROM pending WHERE id=?", (proposed["pending_id"],)).fetchone() == (None,)
    assert approvals.offered(db, "monitor.proposal") is None                        # no option on its question


# ---- 5: no open-question id for a question already answered ------------------------------------------------------
def test_f4_an_offer_the_standing_choice_answered_is_not_recorded_as_the_items_open_question(db):
    approvals.choose(db, "knowledge.accept", True, "console", T0)
    kid = _candidate(db, 8, T0 + 1, "console")
    assert knowledge.row(db, kid)["status"] == "accepted" and knowledge.row(db, kid)["pending_id"] is None
    approvals.choose(db, "knowledge.accept", False, "console", T0 + 2)              # control: asked again
    other = _candidate(db, 9, T0 + 3, "console")
    (pid,), = _open(db, other)
    assert knowledge.row(db, other)["pending_id"] == pid


# ---- 7: a replacement the standing choice answered ---------------------------------------------------------------
def test_f4_a_replaced_item_says_the_standing_choice_allowed_it(db):
    first = knowledge.assert_fact(db, "Reports for project Atlas use metric units", T0)
    second = knowledge.assert_fact(db, "Project Atlas reports use imperial units", T0 + 1)
    (pid,), = db.execute("SELECT id FROM pending WHERE resolved_at IS NULL AND scope LIKE 'web:replaces:%'").fetchall()
    executive.resolve(db, pid, "yes", T0 + 2, confirm=True)                         # control: the owner's own answer
    assert approvals.ALLOWED not in knowledge.row(db, first["id"])["note"]
    approvals.choose(db, "knowledge.replace", True, "cli", T0 + 3)
    third = knowledge.assert_fact(db, "Reports for project Atlas use nautical units", T0 + 4)
    old = knowledge.row(db, second["id"])
    assert old["superseded_by"] == third["id"]
    assert old["note"] == f"superseded by the owner's assertion #{third['id']} ({approvals.ALLOWED})"
