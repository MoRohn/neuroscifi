"""Staged individuals for the tests of MCS's registries and surfaces (tests/mcs/test_competence.py, test_status.py,
test_cli_w1.py): the states a new owner meets first, and one with enough outcomes for figures. Everything goes through
the product's own functions (evidence.observe, executive.decide, executive.resolve), except the Web Cortex's own
settled predictions, which are rows as the ledger's tests write them.

    empty         a new individual: no epoch, no reading, observation off
    three         three readings (two camera, one word), observation off
    sparse        a handful of readings and one change alarm the owner confirmed, observation on
    uniform       twenty remounts, every alarm confirmed (EXTRA)
    waiting       one change question left open, then observation turned off (EXTRA)
    rich          twenty-one remounts answered alternately (21 settled alarms, 11 confirmed), one earlier-setup
                  question answered, three predictions settled by the Web Cortex's own checks, observation on
"""
from neuroscifi.instance import evidence, executive, store
from _ledger_world import CAMERA, PARTNER, T0, World, create

STATES = ("empty", "three", "sparse", "rich")
# Two more, for single tests: every one of twenty alarms confirmed (a figure the ledger cannot compute: no skill against
# a base rate of 1), and a change question left open when the owner turned observation off.
EXTRA = ("uniform", "waiting")
EPOCH = "Wombat-Lounge"           # a private epoch name: like PARTNER and CAMERA it must never leave the owner scope


def stage(state, path):
    """A new individual at `path` in `state`; returns the time just after its last record."""
    db = create(path, observe=state not in ("empty", "three"))
    try:
        w = World(db)
        if state == "empty":
            return T0
        if state == "three":
            evidence.start_epoch(db, EPOCH, T0)
            w.add(EPOCH, "camera", CAMERA, 1)
            w.add(EPOCH, "camera", CAMERA, 1)
            w.add(EPOCH, "word", PARTNER, 0)
            return T0 + 10
        if state == "uniform":
            for k in range(20):
                asked = w.remounted(epoch=f"{EPOCH}-{k:02d}", now=T0 + 10_000 + 100 * k)
                assert asked["decision"] == "ask", asked["reason"]
                executive.resolve(db, asked["pending_id"], "answer", T0 + 10_001 + 100 * k, confirm=True)
            return T0 + 30_000
        if state == "waiting":
            asked = w.remounted(epoch=EPOCH)
            assert asked["decision"] == "ask", asked["reason"]
            store.set_config(db, {"mcs_observe": False}, T0 + 150)
            return T0 + 200
        if state == "sparse":
            evidence.start_epoch(db, EPOCH, T0)
            w.rounds(EPOCH, 3)
            w.rounds(EPOCH, 4, partner=1)
            asked = executive.decide(db, EPOCH, T0 + 100, record=True)
            assert asked["decision"] == "ask" and asked["scope"] == f"partner:{PARTNER}", asked["reason"]
            executive.resolve(db, asked["pending_id"], "yes", T0 + 101, confirm=True)
            w.add(EPOCH, "word", PARTNER, 1)
            w.add(EPOCH, "word", PARTNER, 1)
            return T0 + 200
        for k in range(21):
            asked = w.remounted(epoch=f"{EPOCH}-{k:02d}", now=T0 + 10_000 + 100 * k)
            assert asked["decision"] == "ask", asked["reason"]
            executive.resolve(db, asked["pending_id"], "answer", T0 + 10_001 + 100 * k, confirm=k % 2 == 0)
            if k == 0:                   # the first setup again: is this the earlier setup? (the owner: "new setup")
                again = w.returned(epoch=f"{EPOCH}-back", now=T0 + 10_050)
                assert again["decision"] == "ask" and again["scope"].startswith("epoch:"), again["reason"]
                executive.resolve(db, again["pending_id"], "answer", T0 + 10_051, confirm=False)
        h = db.execute("INSERT INTO web_hypotheses(key,statement,origin,status,created_at,updated_at) "
                       "VALUES('k','s','gap','open',?,?)", (T0, T0)).lastrowid
        for k, (knowledge, hyp, p, outcome) in enumerate([(7, None, .8, "confirmed"), (8, None, .3, "error"),
                                                           (None, h, .4, "error")]):
            db.execute("INSERT INTO web_predictions(knowledge_id,hypothesis_id,expectation,probability,check_after,"
                       "created_at,checked_at,outcome,detail) VALUES(?,?,'e',?,?,?,?,?,'{}')",
                       (knowledge, hyp, p, T0, T0 + k, T0 + 10 + k, outcome))
        return T0 + 30_000
    finally:
        db.close()
