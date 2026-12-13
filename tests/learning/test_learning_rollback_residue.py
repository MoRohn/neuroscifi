"""A rollback leaves no residue (spec v1 section 4, L1): after an adopted candidate is rolled back, the next decisions
and the questions they count equal those of a copy of the same individual that never adopted it; the reference
requests the candidate left open are closed at the rollback, with a reason that names it; restoring its parent writes
a ledger row of its own, not "adopted by you". While a candidate is active its requests still count against the ask
budget (control), and a rollback leaves the owner's own open questions alone (control)."""
import sqlite3

import learning_worlds as worlds
from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import record
from neuroscifi.learning import rule as seam

T0 = 1_800_000_000.0
DAY = 86_400.0
E = "desk"
REQUESTS = [0.0] * 56 + [0.0, 1.0, 2.0, -1.0]   # biases act, test_reference, ask, defer: requests where rules-v1 acts


def add(db, channel, root, corrected, n=1):
    for _ in range(n):
        k = db.execute("SELECT count(*) FROM evidence").fetchone()[0] + 1
        evidence.observe(db, {"id": f"e{k}", "epoch": E, "channel": channel, "action": k % 2,
                              "bit": corrected ^ (k % 2), "root": root}, T0 + k)


def resolved():
    db = store.create(":memory:", T0)
    evidence.start_epoch(db, E, T0)
    add(db, "camera", "cam-a", 0, 6)
    add(db, "reference", "r1", 0, 6)
    add(db, "reference", "r2", 0, 6)
    return db


def adopt(db, epoch, now, *, parent_id=None):
    """An eligible candidate that requests a reference where rules-v1 acts, adopted by the owner at `now` (a child
    descends from its parent's gap)."""
    if parent_id is None:
        did = db.execute("SELECT max(id) FROM decisions").fetchone()[0]
        gid = record.open_gap(db, stratum="d.mechanism", cause="poor_decision", now=now, refs=[("decision", did)],
                              boundary={"state_version": 1, "horizon": 1, "settled": 0, "wrong": 0})
    else:
        gid = db.execute("SELECT gap_id FROM learning_candidates WHERE id=?", (parent_id,)).fetchone()[0]
    cid = record.propose(db, gid, destination="procedural", now=now, payload=seam.payload(REQUESTS),
                         parent_id=parent_id)
    record.judge(db, cid, training={}, divergence=0.0, test={}, rule_word="eligible", now=now + 1)
    record.activate(db, cid, now + 2)
    return cid


def copy(db):
    other = sqlite3.connect(":memory:")
    db.backup(other)
    return other


def test_learning_rollback_the_questions_used_after_a_rollback_are_rules_v1_s():
    """The audit's case: three reference requests in an epoch with a budget of 3, then a rollback while the rule is
    still learned-v1. No question of the owner's is open or was asked, so rules-v1 counts 0 used; so must learned-v1."""
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    store.set_config(db, {"executive_rule": "learned-v1"}, T0 + 45)
    cid = adopt(db, E, T0 + 50)
    made = []
    for step in range(3):
        made.append(executive.decide(db, E, T0 + 1000 + 100 * step, record=True))
        if step < 2:
            add(db, "reference", "r1", 0)          # serves the request; the last one stays open
    assert [m["decision"] for m in made] == ["test_reference"] * 3 and made[-1]["asks_used"] == 3
    open_request = made[-1]["pending_id"]
    record.rollback(db, cid, T0 + 1400)
    resolution = db.execute("SELECT resolved_at, resolution FROM pending WHERE id=?", (open_request,)).fetchone()
    assert resolution == (T0 + 1400, f"{executive.MODEL_CHANGE} learned-v1 candidate {cid}, which made this reference "
                                     "request, was rolled back")
    assert db.execute("SELECT count(*) FROM pending WHERE resolved_at IS NULL").fetchone()[0] == 0
    plain = copy(db)
    store.set_config(plain, {"executive_rule": "rules-v1"}, T0 + 1450)
    after = executive.decide(db, E, T0 + 1500, record=True)
    alone = executive.decide(plain, E, T0 + 1500, record=True)
    assert alone["asks_used"] == 0                    # no ask or calibrate question in the epoch
    assert (after["decision"], after["scope"], after["asks_used"]) == (alone["decision"], alone["scope"], 0)
    assert after["closed_pending"] == [] and executive.precision(db)["by_rule"]["reference_test"]["open"] == 0


def test_learning_rollback_while_active_the_candidate_s_requests_still_count():
    """Control: nothing changes while the candidate is in force; its requests count against the budget."""
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    store.set_config(db, {"executive_rule": "learned-v1"}, T0 + 45)
    adopt(db, E, T0 + 50)
    for step in range(4):
        last = executive.decide(db, E, T0 + 1000 + 100 * step, record=True)
        add(db, "reference", "r1", 0)
    assert last["decision"] == "defer" and last["asks_used"] == 3
    assert seam.region_d_requests(db, E, T0 + 2000, 0) == 3


def test_learning_rollback_leaves_the_owner_s_own_questions_open():
    """Control: an open question that no candidate made is not touched by the rollback."""
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    store.set_config(db, {"executive_rule": "learned-v1"}, T0 + 45)
    cid = adopt(db, E, T0 + 50)
    own = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,?,?,?,?)",
                     (E, "ask", "camera:cam-a", "Something changed around evidence #3: was it camera:cam-a or "
                      "mechanism? (evidence through #18)", T0 + 60)).lastrowid
    record.rollback(db, cid, T0 + 70)
    assert db.execute("SELECT resolved_at FROM pending WHERE id=?", (own,)).fetchone() == (None,)


def test_learning_rollback_restoring_the_parent_has_a_ledger_word_of_its_own():
    db = resolved()
    executive.decide(db, E, T0 + 40, record=True)
    parent = adopt(db, E, T0 + 50)
    child = adopt(db, E, T0 + 60, parent_id=parent)
    record.rollback(db, child, T0 + 70)
    record.activate(db, parent, T0 + 70, restored_from=child)
    rows = db.execute("SELECT change, decision, decided_by FROM improvement_ledger ORDER BY id").fetchall()
    assert rows == [(f"candidate {parent} (procedural): adopted by you", "retain", "owner"),
                    (f"candidate {child} (procedural): adopted by you", "retain", "owner"),
                    (f"candidate {child} (procedural): rolled back", "revert", "owner"),
                    (f"candidate {parent} (procedural): active again after you rolled back candidate {child}",
                     "retain", "owner")]


# ---- generated lives: decision by decision against a copy that never adopted -----------------------------------------

ADOPT_DAY, ROLLBACK_DAY = 3, 9


def test_learning_rollback_after_a_rollback_decisions_equal_a_copy_that_never_adopted():
    """Thirty generated lives (MCS public development draws, fixed by their index; learning's own development and
    confirmation lives are not used), one decision a day for 15 days, the rule learned-v1 in both copies. One copy
    adopts the candidate on day 3 and rolls it back on day 9; the other never adopts it. The ask budget is wide in
    both, so the candidate's days convert no question of rules-v1's into a deferral and the two copies differ only by
    what the candidate did. From day 10 every decision, its reason, its count of questions used and the questions
    open after it are the same."""
    requests, asking, compared = 0, 0, 0
    for world in worlds.worlds(30):
        epoch, start = world.surface["epoch"], float(world.surface["start"])
        lives = []
        for adopted in (True, False):
            db = worlds.born(world, rule="learned-v1")
            store.set_config(db, {"ask_budget_per_epoch": 1000}, start)
            opened, cid = {}, None

            def between(db, day, adopted=adopted):
                nonlocal cid
                if adopted and day == ADOPT_DAY:
                    cid = adopt(db, epoch, start + day * DAY + 10)
                if adopted and day == ROLLBACK_DAY:
                    record.rollback(db, cid, start + day * DAY + 10)
                if day > ROLLBACK_DAY:
                    opened[day] = sorted(db.execute("SELECT kind, scope, question FROM pending WHERE epoch=? AND "
                                                    "resolved_at IS NULL", (epoch,)).fetchall())
            results = worlds.days(db, world, between=between)
            if adopted:
                made = db.execute("SELECT count(*) FROM learning_uses WHERE taken_action='test_reference' AND "
                                  "pending_id IS NOT NULL").fetchone()[0]
                requests, asking = requests + made, asking + (made > 0)
            lives.append((results, opened))
            db.close()
        (ra, oa), (rb, ob) = lives
        for day in range(ROLLBACK_DAY + 1, worlds.DAYS + 1):
            x, y = ra[day - 1], rb[day - 1]
            assert (x["decision"], x["scope"], x["reason"], x["asks_used"], x.get("rule_error"), oa[day]) == \
                (y["decision"], y["scope"], y["reason"], y["asks_used"], y.get("rule_error"), ob[day]), \
                (epoch, day)
            compared += 1
    assert asking >= 5 and requests >= 20 and compared == 30 * (worlds.DAYS - ROLLBACK_DAY)
