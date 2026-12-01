"""`reading.next` (mcs/ledger.py; docs/mcs/ARCHITECTURE.md 4, 7.2): recomputed on read, reading by reading, from a
scope's current segment, counted exactly as the belief path counts it; its cumulative log score at the shipped reading
error is beliefs._fresh(zeros, ones) of the segment to 1e-12 (the chain rule), on journals with copies of one sample,
memory-only readings, consolidated readings, confirmed changes of a scope and of the mechanism, and a linked epoch."""
import math
import random

import pytest

from neuroscifi.instance import beliefs, evidence, executive, governance
from neuroscifi.mcs import ledger, lineage
from _ledger_world import DAY, T0, create

TOLERANCE = 1e-12


def _segment_counts(db, epoch):
    """{(channel, root): (zeros, ones)} of each camera and word scope's current segment, from the belief path's own
    tallies (beliefs._assess without the linked pool): the factor's latest segment in the latest mechanism segment."""
    _, _, factors, known = beliefs._assess(db, epoch, detect=False, legacy=False, pool=False)
    last = len(known["confirmed"].get("mechanism", []))
    latest = {}
    for (channel, root, fseg), counts in factors:
        if channel != "reference" and fseg >= latest.get((channel, root), (-1, None))[0]:
            latest[(channel, root)] = (fseg, counts.get(last, (0, 0)))
    return {key: counts for key, (_, counts) in latest.items() if sum(counts)}


def _check(db, epoch):
    """The ledger's segments are the belief path's, and the chain rule holds to TOLERANCE."""
    expected = _segment_counts(db, epoch)
    got = ledger.prequential(db, epoch)
    assert set(got) == {lineage.digest(db, epoch, *key) for key in expected}
    assert list(got) == sorted(got)                                     # digest order, never a name's
    for key, (zeros, ones) in expected.items():
        scope = got[lineage.digest(db, epoch, *key)]
        assert (scope["zeros"], scope["ones"], scope["n"]) == (zeros, ones, zeros + ones)
        assert abs(scope["log_score"] - beliefs._fresh(zeros, ones)) <= TOLERANCE
        assert scope["shipped"] == scope["log_score"] and scope["e"] == beliefs.READING_ERROR
        assert scope["coin"] == (zeros + ones) * math.log(.5)
        records = list(ledger.settled(db, "reading.next", scope=lineage.digest(db, epoch, *key)))
        assert len(records) == zeros + ones
        assert [r.outcome["value"] for r in records].count(1) == ones
        assert abs(math.fsum(math.log(r.distribution["p"] if r.outcome["value"] else 1 - r.distribution["p"])
                             for r in records) - scope["log_score"]) <= 1e-9
        assert all(r.outcome_source == "later_reading" and r.strata["kind"] == key[0] and key[1] not in r.id
                   and set(r.strata) <= {"kind", "time"} for r in records)
        assert all(r.issued_at <= r.settled_at for r in records)            # never issued after it was settled
    return got


def _observe(db, n, epoch, channel, root, value, **extra):
    action = n % 2
    evidence.observe(db, {"id": f"{epoch}-{n:05d}", "epoch": epoch, "channel": channel, "action": action,
                          "bit": value ^ action, "root": root, **extra}, T0 + n)


@pytest.mark.parametrize("seed", range(6))
def test_the_cumulative_log_score_is_the_segment_s_log_marginal_likelihood(tmp_path, seed):
    """Random journals: several cameras and partners with their own noise, references, memory-only readings, copies of
    one sample (by two devices), then a sweep that consolidates the older half, then more readings."""
    rng = random.Random(seed)
    db = create(tmp_path / "r.sqlite", observe=False, evidence_ttl_seconds=int(DAY))
    try:
        evidence.start_epoch(db, "desk", T0)
        roots = [("camera", f"cam-{i}") for i in range(2)] + [("word", f"partner-{i}") for i in range(2)]
        bits = {root: rng.randrange(2) for _, root in roots}
        noise = {root: rng.choice([0.02, 0.1, 0.3]) for _, root in roots}
        n = 0
        for phase in range(2):
            for _ in range(rng.randrange(60, 160)):
                n += 1
                channel, root = rng.choice(roots + [("reference", "ref-1")])
                value = bits.get(root, 0) ^ (rng.random() < noise.get(root, .1))
                extra = {}
                if rng.random() < .1:
                    extra["consent"] = "memory_only"
                elif rng.random() < .2:
                    extra["sample_id"] = f"s{rng.randrange(20)}"
                _observe(db, n, "desk", channel, root, int(value), **extra)
            if phase == 0:
                governance.sweep(db, T0 + n + DAY + 1)                  # the first half becomes consolidated
                assert db.execute("SELECT count(*) FROM evidence_consolidated").fetchone()[0]
        _check(db, "desk")
    finally:
        db.close()


def test_a_confirmed_change_of_a_scope_or_of_the_mechanism_starts_a_new_segment(tmp_path):
    db = create(tmp_path / "c.sqlite", observe=False)
    try:
        evidence.start_epoch(db, "desk", T0)
        n = 0
        for value in [0] * 20 + [1] * 8:
            n += 1
            _observe(db, n, "desk", "camera", "cam-a", value)
            n += 1
            _observe(db, n, "desk", "word", "ana", 0)
        before = _check(db, "desk")
        asked = executive.decide(db, "desk", T0 + 1000, record=True)
        assert asked["scope"] == "camera:cam-a"
        executive.resolve(db, asked["pending_id"], "remounted", T0 + 1001, confirm=True)
        after = _check(db, "desk")
        camera = lineage.digest(db, "desk", "camera", "cam-a")
        assert after[camera]["n"] < before[camera]["n"]                 # the camera starts again at its change
        word = lineage.digest(db, "desk", "word", "ana")
        assert after[word]["n"] == before[word]["n"] == 28
        q = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES('desk','calibrate',"
                       "'mechanism','the mechanism changed since evidence #41',?)", (T0 + 1002,)).lastrowid
        executive.resolve(db, q, "the mechanism was swapped", T0 + 1003, confirm=True)
        cut = _check(db, "desk")
        assert cut[word]["n"] == 8 and cut[camera]["n"] == 8           # readings from #41 on, of both scopes
    finally:
        db.close()


def test_readings_pooled_from_a_linked_epoch_are_not_part_of_the_score(tmp_path):
    db = create(tmp_path / "l.sqlite", observe=False)
    try:
        n = 0
        for epoch, k in (("desk", 12), ("tomorrow", 4)):
            evidence.start_epoch(db, epoch, T0 + n)
            for i in range(k):
                for channel, root in (("camera", "cam-a"), ("word", "ana"), ("reference", f"ref-{i % 3}")):
                    n += 1
                    _observe(db, n, epoch, channel, root, 0)
        asked = executive.decide(db, "tomorrow", T0 + 500, record=True)
        assert asked["scope"] == "epoch:desk"
        executive.resolve(db, asked["pending_id"], "back at the desk", T0 + 501, confirm=True)
        assert beliefs.compute(db, "tomorrow")["sensors"]["cam-a"]["n"] == 16            # 12 pooled + 4 own
        got = _check(db, "tomorrow")
        assert got[lineage.digest(db, "tomorrow", "camera", "cam-a")]["n"] == 4
    finally:
        db.close()


def test_long_segments_keep_the_identity(tmp_path):
    db = create(tmp_path / "long.sqlite", observe=False)
    try:
        evidence.start_epoch(db, "desk", T0)
        rng = random.Random(7)
        for n in range(1, 3001):
            _observe(db, n, "desk", "word", "ana", int(rng.random() < .27))
        got = _check(db, "desk")
        assert next(iter(got.values()))["n"] == 3000
    finally:
        db.close()


def test_since_as_of_and_scope_select_records_and_reading_is_read_only(tmp_path):
    db = create(tmp_path / "s.sqlite", observe=False)
    try:
        evidence.start_epoch(db, "desk", T0)
        for n in range(1, 41):
            _observe(db, n, "desk", "camera" if n % 2 else "word", "cam-a" if n % 2 else "ana", 0)
        before = db.total_changes
        everything = list(ledger.settled(db, "reading.next"))
        assert len(everything) == 40
        assert sorted(r.settled_at for r in ledger.settled(db, "reading.next", since=T0 + 11, as_of=T0 + 20)) == \
            sorted(r.settled_at for r in everything if T0 + 11 <= r.settled_at <= T0 + 20)
        camera = lineage.digest(db, "desk", "camera", "cam-a")
        assert {r.scope_digest for r in ledger.settled(db, "reading.next", scope=camera)} == {camera}
        assert len(list(ledger.settled(db, "reading.next", scope=lineage.digest(db, "desk")))) == 40
        first = [r for r in everything if r.scope_digest == camera][0]
        assert (first.issued_at, first.distribution["p"]) == (T0, .5)          # the epoch's start; a coin
        assert db.total_changes == before
        assert ledger.prequential(db, "desk") and db.total_changes == before
    finally:
        db.close()
