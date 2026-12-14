"""The owner's standing choices on the questions of the `pending` table (owner's request of 2026-12-14,
instance/approvals.py): for each type of approval asked there, the first ask offers "Skip the approval on these going
forward"; choosing it (console or command line) answers that ask as approved and saves the choice; the next ask of the
type is not asked: it is answered as approved through the same path, and its record says "allowed by your standing
choice"; a question of another type is still asked; asking again ("ask each time") takes effect at the next ask; a
phone or voice cannot save the choice; and the step's own refusals still hold. A standing choice answers only for
the owner's own work (research asked on the console here; tests/webcortex/test_v1_f4_standing_choice_origins.py has the
other origins), and a monitor a phone proposes is always asked."""
import pytest

from neuroscifi.instance import approvals, executive, store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.webcortex import curiosity, knowledge, predictions, scheduler, state
from test_consolidate import DAY, T0, consolidated, open_db, two_sources
from test_curiosity import accepted, pair

ALLOWED = "allowed by your standing choice"


@pytest.fixture
def db(tmp_path):
    yield from open_db(tmp_path)


def _open(db, prefix):
    return db.execute("SELECT id, question FROM pending WHERE resolved_at IS NULL AND scope LIKE ? ORDER BY id",
                      (prefix + "%",)).fetchall()


def _row(db, pid):
    return db.execute("SELECT resolved_at, resolution FROM pending WHERE id=?", (pid,)).fetchone()


def _offer(db, pid):
    (scope,) = db.execute("SELECT scope FROM pending WHERE id=?", (pid,)).fetchone()
    return approvals.offered(db, approvals.type_of_question(db, pid, scope))


# ---- knowledge.accept ---------------------------------------------------------------------------------------------
def _candidate(db, n, now):
    key = f"plover{n} latest version"
    _, out = consolidated(db, [two_sources(text=f"Plover{n} 2.{n}.0 is the latest plover{n} release.", key=key,
                                           hosts=(f"a{n}.example", f"b{n}.example"))], now,
                          objective=f"What is the latest plover{n} release?", origin="console")
    kid = out["provisional"][0]
    (pid, question), = [r for r in _open(db, f"web:knowledge:{kid}")]
    return kid, pid, question


def test_accept_as_knowledge_offers_the_option_saves_it_and_the_next_offer_is_accepted_and_marked(db):
    kid, pid, question = _candidate(db, 1, T0)
    assert question.startswith("Accept as knowledge: ")
    assert _offer(db, pid) == {"type": "knowledge.accept", "name": "Accept as knowledge",
                               "label": "Skip the approval on these going forward"}
    done = executive.resolve(db, pid, "Accepted by the owner", T0 + 1, confirm=True, skip_forward=True,
                             surface="console")
    assert done["web"]["status"] == "accepted" and knowledge.row(db, kid)["status"] == "accepted"
    assert approvals.skipped(db, "knowledge.accept")["surface"] == "console"
    second, out = consolidated(db, [two_sources(text="Plover2 2.2.0 is the latest plover2 release.",
                                                key="plover2 latest version", hosts=("a2.example", "b2.example"))],
                               T0 + 2, objective="What is the latest plover2 release?", origin="console")
    kid2 = out["provisional"][0]
    assert _open(db, f"web:knowledge:{kid2}") == []                                   # not asked
    item = knowledge.row(db, kid2)
    assert item["status"] == "accepted" and ALLOWED in item["note"]
    pid2 = db.execute("SELECT id FROM pending WHERE scope=?", (f"web:knowledge:{kid2}",)).fetchone()[0]
    assert _row(db, pid2) == (T0 + 2, "allowed by your standing choice (accept as knowledge)")
    approvals.choose(db, "knowledge.accept", False, "cli", T0 + 3)                     # asked each time again
    kid3, pid3, _ = _candidate(db, 3, T0 + 4)
    assert knowledge.row(db, kid3)["status"] == "provisional" and _offer(db, pid3) is not None


# ---- knowledge.keep -----------------------------------------------------------------------------------------------
def _owners(db, key, text, hosts, now):
    """An item of the owner's own research (asked on the console), accepted by the owner."""
    _, out = consolidated(db, [pair(key, text, hosts, now - DAY)], now, objective=f"What is the latest {key} release?",
                          origin="console")
    knowledge.review(db, out["provisional"][0], True, now)
    return out["provisional"][0]


def _failed_prediction(db, kid, now):
    pred = predictions.record(db, kid, "still holds at the next refresh", now, now)
    predictions.check(db, pred["id"], {"consolidation": {"contested": [{"knowledge_id": kid, "reason": "x"}]}}, now)
    return _open(db, f"web:knowledge:{kid}")


def test_keep_it_as_knowledge_offers_the_option_and_the_next_dispute_keeps_it_marked(db):
    first = _owners(db, "zlib latest version", "zlib 1.3.1 is the latest zlib release.", ("a.example", "b.example"),
                    T0)
    (pid, question), = _failed_prediction(db, first, T0 + 1)
    assert question.endswith("Keep it as knowledge?") and _offer(db, pid)["type"] == "knowledge.keep"
    assert approvals.offered(db, "knowledge.accept") is not None
    executive.resolve(db, pid, "keep it", T0 + 2, confirm=True, skip_forward=True, surface="cli")
    assert approvals.skipped(db, "knowledge.keep")["surface"] == "cli"
    assert approvals.skipped(db, "knowledge.accept") is None                      # the other type is still asked
    second = _owners(db, "brotli latest version", "brotli 1.1.0 is the latest brotli release.",
                     ("c.example", "d.example"), T0 + 3)
    assert _failed_prediction(db, second, T0 + 4) == []                            # not asked: kept
    assert knowledge.row(db, second)["status"] == "accepted"
    (resolution,) = db.execute("SELECT resolution FROM pending WHERE scope=? AND question LIKE 'Prediction failed%'",
                               (f"web:knowledge:{second}",)).fetchone()
    assert resolution == "allowed by your standing choice (keep it as knowledge)"


def test_a_candidate_is_still_offered_while_only_keep_is_skipped(db):
    approvals.choose(db, "knowledge.keep", True, "console", T0)
    kid, pid, question = _candidate(db, 4, T0 + 1)                                  # control: another type
    assert knowledge.row(db, kid)["status"] == "provisional" and _offer(db, pid)["type"] == "knowledge.accept"


# ---- knowledge.replace --------------------------------------------------------------------------------------------
METRIC, IMPERIAL = "Reports for project Atlas use metric units", "Project Atlas reports use imperial units"


def test_replace_offers_the_option_that_says_it_cannot_be_undone_and_the_next_replacement_is_applied(db):
    first = knowledge.assert_fact(db, METRIC, T0)
    second = knowledge.assert_fact(db, IMPERIAL, T0 + 1)
    (pid, _), = _open(db, "web:replaces:")
    assert _offer(db, pid)["label"] == "Skip the approval on these going forward (what it allows cannot be undone)"
    executive.resolve(db, pid, "yes", T0 + 2, confirm=True, skip_forward=True, surface="console")
    assert knowledge.row(db, first["id"])["superseded_by"] == second["id"]
    third = knowledge.assert_fact(db, "Reports for project Atlas use nautical units", T0 + 3)
    assert _open(db, "web:replaces:") == []
    assert knowledge.row(db, second["id"])["superseded_by"] == third["id"]
    (resolution,) = db.execute("SELECT resolution FROM pending WHERE scope=?",
                               (f"web:replaces:{third['id']}:{second['id']}",)).fetchone()
    assert resolution == "allowed by your standing choice (replace what you said before)"


# ---- monitor.proposal ---------------------------------------------------------------------------------------------
def test_a_phones_monitor_proposal_has_no_option_and_is_always_asked(db):
    phone = "pocket:" + "ab" * 8
    first = scheduler.monitor_add(db, "numpy releases", T0, interval=7200, authorized_by=phone)
    assert first["status"] == "proposed" and _offer(db, first["pending_id"]) is None
    with pytest.raises(ValidationError, match="no option"):
        executive.resolve(db, first["pending_id"], "ok", T0 + 1, confirm=True, skip_forward=True, surface="console")
    assert _row(db, first["pending_id"]) == (None, None) and approvals.skipped(db, "monitor.proposal") is None
    executive.resolve(db, first["pending_id"], "ok", T0 + 1, confirm=True)         # the owner answers it, as always
    second = scheduler.monitor_add(db, "pandas releases", T0 + 2, interval=7200, authorized_by=phone)
    assert second["status"] == "proposed" and _row(db, second["pending_id"]) == (None, None)


# ---- research.proposal --------------------------------------------------------------------------------------------
def _proposal(db, key, text, hosts, now):
    kid = accepted(db, key, text, hosts, now)
    candidate = next(c for c in curiosity.rank(db, now + 20 * DAY) if c["target"].get("knowledge_id") == kid)
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed' WHERE status='queued' AND origin<>'curiosity'")
    return curiosity.propose(db, candidate, now + 20 * DAY)


def test_a_research_proposal_offers_the_option_and_the_next_one_is_queued_marked(db):
    first = _proposal(db, "zlib latest version", "zlib 1.3.1 is the latest zlib release.", ("a.example", "b.example"),
                      T0)
    offer = _offer(db, first["pending_id"])
    assert offer["type"] == "research.proposal" and "cannot be undone" in offer["label"]
    executive.resolve(db, first["pending_id"], "go", T0 + 20 * DAY + 1, confirm=True, skip_forward=True,
                      surface="cli")
    second = _proposal(db, "brotli latest version", "brotli 1.1.0 is the latest brotli release.",
                       ("c.example", "d.example"), T0 + 21 * DAY)
    assert state.task(db, second["id"])["stage"] is None                           # queued, no longer a proposal
    assert _row(db, second["pending_id"])[1] == "allowed by your standing choice (run a proposed research)"
    events = [e for e in state.events(db, second["id"]) if e["kind"] == "decision"]
    assert any(ALLOWED in e["detail"]["decision"] for e in events)


def test_a_spent_allowance_still_stops_a_skipped_research_proposal_and_leaves_its_question(db, monkeypatch):
    approvals.choose(db, "research.proposal", True, "console", T0)
    monkeypatch.setattr(knowledge, "_within_allowance",
                        lambda *a: (_ for _ in ()).throw(Conflict("the daily autonomous allowance is spent")))
    proposal = _proposal(db, "zlib latest version", "zlib 1.3.1 is the latest zlib release.",
                         ("a.example", "b.example"), T0)
    assert state.task(db, proposal["id"])["stage"] == "proposed"                    # the hard stop still holds
    assert _row(db, proposal["pending_id"]) == (None, None)                          # the owner is asked


# ---- who may choose -----------------------------------------------------------------------------------------------
@pytest.mark.parametrize("surface", ["pocket", "voice", None])
def test_a_phone_or_voice_cannot_skip_going_forward_and_nothing_is_answered(db, surface):
    kid, pid, _ = _candidate(db, 5, T0)
    with pytest.raises(approvals.Refused):
        executive.resolve(db, pid, "yes", T0 + 1, confirm=True, skip_forward=True, surface=surface)
    assert _row(db, pid) == (None, None) and knowledge.row(db, kid)["status"] == "provisional"
    assert approvals.skipped(db, "knowledge.accept") is None


def test_skipping_goes_with_a_confirmation_of_a_typed_question_only(db):
    kid, pid, _ = _candidate(db, 6, T0)
    with pytest.raises(ValidationError):
        executive.resolve(db, pid, "no", T0 + 1, confirm=False, skip_forward=True, surface="console")
    with store.write(db):
        db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(NULL,'ask','web:contested:x:1',"
                   "'Which holds?',?)", (T0,))
    contested = db.execute("SELECT id FROM pending WHERE scope='web:contested:x:1'").fetchone()[0]
    with pytest.raises(ValidationError, match="no option"):
        executive.resolve(db, contested, "a", T0 + 1, confirm=True, skip_forward=True, surface="console")
    assert approvals.listing(db) and all(not r["skip"] for r in approvals.listing(db))
