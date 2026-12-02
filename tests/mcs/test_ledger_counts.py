"""ledger.counts (for the agent's status, which shows counts only): for every Wave 1 family and every `as_of`, exactly
the number of records ledger.settled yields, counted in SQL with no record built; on journals with consolidated
readings, copies of one sample, memory-only readings, confirmed changes of a scope and of the mechanism, a linked
epoch, settled, void and expired predictions and the web adapters."""
import random

import pytest

from neuroscifi.instance import evidence, executive, governance, store
from neuroscifi.mcs import contracts, ledger, lineage
from _ledger_world import DAY, T0, World, create


def _same(db, times=()):
    for as_of in (None, *times):
        expected = {f: sum(1 for _ in ledger.settled(db, f, as_of=as_of)) for f in contracts.WAVE1_FAMILIES}
        assert ledger.counts(db, as_of=as_of) == expected, as_of
    return ledger.counts(db)


def _observe(db, n, epoch, channel, root, value, at, **extra):
    action = n % 2
    evidence.observe(db, {"id": f"{epoch}-{n:05d}", "epoch": epoch, "channel": channel, "action": action,
                          "bit": value ^ action, "root": root, **extra}, at)


@pytest.mark.parametrize("seed", range(5))
def test_counts_equal_the_records_on_random_journals(tmp_path, seed):
    rng = random.Random(seed)
    db = create(tmp_path / "r.sqlite", observe=False, evidence_ttl_seconds=int(DAY))
    try:
        n, at, times = 0, T0, []
        for epoch in ("desk", "lab"):
            evidence.start_epoch(db, epoch, at)
        for phase in range(3):
            for _ in range(rng.randrange(40, 120)):
                n += 1
                at += 1
                epoch = rng.choice(("desk", "lab"))
                channel, root = rng.choice([("camera", "c0"), ("camera", "c1"), ("word", "p0"), ("word", "p1"),
                                            ("reference", "r")])
                extra = {}
                if rng.random() < .1:
                    extra["consent"] = "memory_only"
                elif rng.random() < .25:
                    extra["sample_id"] = f"s{rng.randrange(15)}"
                _observe(db, n, epoch, channel, root, rng.randrange(2), at, **extra)
            times.append(at - 30)
            if phase < 2:
                at += DAY + 1
                governance.sweep(db, at)                 # consolidated, with the sweep's time
                times.append(at)
        if seed % 2:                                     # a confirmed change of a camera and of the mechanism
            for scope, since in (("camera:c0", 20), ("mechanism", 60)):
                q = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES('desk','calibrate',"
                               "?,?,?)", (scope, f"changed since evidence #{since}", at)).lastrowid
                executive.resolve(db, q, "yes", at + 1, confirm=True)
        counted = _same(db, times)
        assert counted["reading.next"] > 0
    finally:
        db.close()


def test_counts_with_a_linked_epoch_and_stored_predictions_of_every_status(tmp_path):
    db = create(tmp_path / "w.sqlite", observe=True)
    try:
        w = World(db)
        executive.resolve(db, w.remounted()["pending_id"], "yes", T0 + 101, confirm=True)        # settled
        executive.resolve(db, w.returned()["pending_id"], "back at the desk", T0 + 201, confirm=True)  # settled, linked
        evidence.start_epoch(db, "lab", T0 + 300)
        w.rounds("lab", 12)
        w.rounds("lab", 6, partner=1)
        asked = executive.decide(db, "lab", T0 + 400, record=True)                                  # left open
        assert asked["decision"] == "ask"
        evidence.start_epoch(db, "garage", T0 + 500)
        w.rounds("garage", 12)
        w.rounds("garage", 6, camera=1)
        voided = executive.decide(db, "garage", T0 + 600, record=True)["pending_id"]
        executive.resolve(db, voided, "just close it", T0 + 601)                                    # void
        lineage.retain(db, T0 + 400 + executive.QUESTION_TTL_SECONDS + 31 * DAY)                    # lab's expires
        statuses = sorted(s for (s,) in db.execute("SELECT status FROM mcs_predictions"))
        assert statuses == ["expired", "settled", "settled", "void"]
        counted = _same(db, (T0 + 150, T0 + 250, T0 + 10**7))
        assert counted["change.alarm"] == 1 and counted["epoch.match"] == 1
    finally:
        db.close()


def test_counts_of_the_web_adapters(tmp_path):
    db = create(tmp_path / "web.sqlite", observe=False)
    try:
        h = db.execute("INSERT INTO web_hypotheses(key,statement,origin,status,created_at,updated_at) "
                       "VALUES('k','s','gap','open',?,?)", (T0, T0)).lastrowid
        for k, (knowledge, hyp, p, outcome) in enumerate([(7, None, .8, "confirmed"), (8, None, .3, "error"),
                                                          (9, None, .6, "inconclusive"), (None, h, .4, "error"),
                                                          (None, h, None, "confirmed")]):
            db.execute("INSERT INTO web_predictions(knowledge_id,hypothesis_id,expectation,probability,check_after,"
                       "created_at,checked_at,outcome) VALUES(?,?,'e',?,?,?,?,?)",
                       (knowledge, hyp, p, T0, T0, T0 + 10 + k, outcome))
        counted = _same(db, (T0 + 10, T0 + 12))
        assert (counted["retest.still_holds"], counted["hypothesis"]) == (2, 1)
    finally:
        db.close()


def test_counts_build_no_record_and_read_only(tmp_path, monkeypatch):
    db = create(tmp_path / "c.sqlite", observe=False)
    try:
        World(db).remounted()
        monkeypatch.setattr(ledger, "Settled", None)            # building a record would fail
        before = db.total_changes
        assert ledger.counts(db)["reading.next"] == 36
        assert db.total_changes == before
        assert set(ledger.counts(db)) == set(contracts.WAVE1_FAMILIES)
        assert store.state_version(db)
    finally:
        db.close()
