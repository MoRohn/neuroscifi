"""Selective consolidation (foresight/learn.py; directive section 5.3-5.4, Mattar and Daw): priority against uniform
replay at the same budget, contrast pairs that find a skill's boundary and noise that finds none, the irreducible-noise
stop, internal and missing outcomes kept apart, only the affected keys changed, and a contradicted association
retired."""
import random

import pytest

from neuroscifi.foresight import deliberate, learn, relations, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store

import synthetic
from synthetic import T0

ACK, STALE = cues("acknowledged_only"), cues("stale")
SCOPE = synthetic.scope("records")
SKILL = "nk_" + "c" * 32
ALLOWED = ("fresh_read", "retry", "ask", "finish")


class Undo(Exception):
    pass


@pytest.fixture
def db(tmp_path):
    db = instance_store.create(tmp_path / "i.sqlite", T0)
    try:
        yield db
    finally:
        db.close()


def _adopt(db, now):
    version = learn.consolidate(db, now, budget=10_000)["version"]
    store.to_shadow(db, version, now)
    store.adopt(db, version, now)
    return version


def _trial(db, now, budget, order, probe):
    """Consolidate with `budget` in `order` inside a transaction that is undone; returns probe(db, version)."""
    found = {}
    with pytest.raises(Undo):
        with instance_store.write(db):
            out = learn.consolidate(db, now, budget=budget, order=order)
            found["out"], found["probe"] = out, probe(db, out["version"])
            raise Undo
    return found["out"], found["probe"]


def _decision_in_a(db, version):
    """The cheaper of a fresh read and a retry in situation A; an association with no estimate (retired after
    contradictions) costs deliberate.UNKNOWN_COST, as in deliberation."""
    critic = store.estimators(db, SCOPE, version=version).critic

    def cost(choice):
        e = critic.estimate("after_write", ACK, choice, T0 + 10_000)
        return deliberate.UNKNOWN_COST if e is None else e.forecast
    return min(("fresh_read", "retry"), key=cost)


def _planted(db):
    """A parent where, in situation A, a fresh read costs nothing and a retry a third; then 200 unsurprising records of
    situation B and 6 records where a fresh read in A now costs the most: three of them change A's decision."""
    a_read = synthetic.Situation(ACK, "fresh_read", allowed=ALLOWED)
    a_retry = synthetic.Situation(ACK, "retry", p_unresolved=1.0, allowed=ALLOWED)
    b_read = synthetic.Situation(STALE, "fresh_read", allowed=ALLOWED)
    synthetic.write(db, synthetic.stream(0, 12, [a_read, a_retry], scope=SCOPE))
    synthetic.write(db, synthetic.stream(1, 20, [b_read], scope=SCOPE, start=T0 + 1000))
    _adopt(db, T0 + 3000)
    assert _decision_in_a(db, store.current(db)) == "fresh_read"
    surprise = synthetic.Situation(ACK, "fresh_read", p_unresolved=1.0, retries=3, seconds=300, allowed=ALLOWED)
    records = synthetic.stream(2, 200, [b_read], scope=SCOPE, start=T0 + 4000) + \
        synthetic.stream(3, 6, [surprise], scope=SCOPE, start=T0 + 4000 + 200 * 60)
    random.Random(4).shuffle(records)
    ids = synthetic.write(db, sorted(records, key=lambda r: r["commit"]["now"]))
    return {i for i in ids if store.decision(db, i)["cues"] == ACK}


def _budget_to_change(db, order, planted):
    out, _ = _trial(db, T0 + 9000, 10_000, order, lambda db, v: None)
    seen = 0
    for n, decision_id in enumerate(out["processed"], 1):
        seen += decision_id in planted
        if seen == 3:
            break
    _, before = _trial(db, T0 + 9000, n - 1, order, _decision_in_a)
    _, at = _trial(db, T0 + 9000, n, order, _decision_in_a)
    assert (before, at) == ("fresh_read", "retry")                            # the third planted record changes it
    return n


def test_priority_reaches_the_decision_changing_associations_with_less_budget(db, monkeypatch):
    ids = random.Random(17)
    monkeypatch.setattr(store, "new_id", lambda kind: store.PREFIXES[kind] + f"{ids.getrandbits(128):032x}")
    planted = _planted(db)                                   # seeded ids: the uniform order (id digests) is fixed
    priority, uniform = _budget_to_change(db, "priority", planted), _budget_to_change(db, "uniform", planted)
    # Uniform order meets the third of 6 planted records among 206 after about 3 * 207 / 7 = 89 on average (here 73).
    assert (priority, uniform) == (3, 73)


def test_priority_and_uniform_are_equal_when_there_is_nothing_to_prioritise(db):
    same = synthetic.Situation(STALE, "fresh_read", allowed=ALLOWED)
    synthetic.write(db, synthetic.stream(5, 30, [same], scope=SCOPE))

    def counts(db, version):
        return {(a["kind"], a["key"]): (a["n"], a["s"]) for a in store.assoc_rows(db, version)}

    for budget in (5, 17, 30):
        _, by_priority = _trial(db, T0 + 5000, budget, "priority", counts)
        _, by_uniform = _trial(db, T0 + 5000, budget, "uniform", counts)
        assert by_priority.keys() == by_uniform.keys()
        for k in by_priority:
            assert by_priority[k] == pytest.approx(by_uniform[k], rel=1e-3)


def _reflex(cue_words, failed, at, skill=SKILL, source="checker"):
    return synthetic.record(scope=SCOPE, cues=cues(*cue_words), chosen="use_reflex", at=at, point="skill_match",
                            allowed=("use_reflex", "fresh_read", "ask"), resolution="contradicted" if failed else
                            "supported", unresolved=failed, skill=skill, reflex_applies=True, source=source)


def test_contrast_pairs_find_a_skills_exception_and_noise_finds_none(db):
    boundary = [_reflex(("stale", "acknowledged_only"), True, T0 + i) for i in range(3)] + \
        [_reflex(("stale",), True, T0 + 3)] + \
        [_reflex(words, False, T0 + 10 + i) for i, words in enumerate(
            [("acknowledged_only",), ("information_gained",), (), ("acknowledged_only", "information_gained")])]
    synthetic.write(db, boundary)
    rng = random.Random(9)
    other = "nk_" + "d" * 32
    noise = [_reflex([w for w in relations.RELATIONS if rng.random() < 0.5], rng.random() < 0.5, T0 + 100 + i,
                     skill=other) for i in range(40)]
    synthetic.write(db, noise)
    out = learn.consolidate(db, T0 + 1000, budget=1000)
    assert out["exceptions"] == 1
    found = learn.skill_exceptions(db, SCOPE, SKILL, version=out["version"])
    assert found == (STALE,)
    assert learn.exception_applies(found, cues("stale", "contradiction")) and not learn.exception_applies(found, ACK)
    assert learn.skill_exceptions(db, SCOPE, other, version=out["version"]) == ()
    assert learn.skill_exceptions(db, SCOPE, SKILL) == ()                      # nothing adopted: nothing read


def test_irreducible_noise_stops_spending_budget(db):
    coin = synthetic.Situation(STALE, "retry", p_unresolved=0.5, retries=3, seconds=300, allowed=ALLOWED)
    synthetic.write(db, synthetic.stream(6, 80, [coin], scope=SCOPE))
    _adopt(db, T0 + 6000)
    e = store.estimators(db, SCOPE).critic.estimate("after_write", STALE, "retry", T0 + 6000)
    assert e.support >= learn.NOISE_SUPPORT and not e.abstained
    learnable = synthetic.Situation(ACK, "fresh_read", allowed=ALLOWED)
    synthetic.write(db, synthetic.stream(7, 20, [coin], scope=SCOPE, start=T0 + 7000)
                    + synthetic.stream(8, 10, [learnable], scope=SCOPE, start=T0 + 9000))
    out = learn.consolidate(db, T0 + 12_000, budget=10)
    assert (out["noise"], out["spent"], out["counted"]) == (20, 10, 10)
    rows = {a["key"]: a for a in store.assoc_rows(db, out["version"], scope=SCOPE, kind="critic")}
    assert rows[relations.key("after_write", ACK, "fresh_read")]["n"] == pytest.approx(10, rel=1e-3)
    assert rows[relations.key("after_write", STALE, "retry")]["n"] == pytest.approx(
        store.assoc_row(db, store.current(db), SCOPE, "critic", relations.key("after_write", STALE, "retry"))["n"])
    assert store.decisions(db, pending=True) == []


def test_internal_and_missing_outcomes_are_kept_apart(db):
    situation = synthetic.Situation(ACK, "fresh_read", allowed=ALLOWED)
    synthetic.write(db, synthetic.stream(10, 4, [situation], scope=SCOPE))
    synthetic.write(db, [synthetic.record(scope=SCOPE, cues=ACK, chosen="fresh_read", at=T0 + 500 + i,
                                          source=source)
                         for i, source in enumerate(("self_generated", "replay", "internal_readback", "missing"))])
    out = learn.consolidate(db, T0 + 1000, budget=100)
    # the summary: 4 external counted; self_generated, replay and the loop's own read-back in the internal column
    assert (out["counted"], out["internal"], out["missing"]) == (4, 3, 1)
    critic = store.assoc_row(db, out["version"], SCOPE, "critic", relations.key("after_write", ACK, "fresh_read"))
    # the scope's critic: 4 external + the loop's own read-back are outcomes (n = 5); all three internal ones are marked
    assert critic["n"] == pytest.approx(5, rel=1e-3) and critic["internal"] == 3 and critic["missing"] == 1
    # the shared scope: competence evidence only: the 4 external outcomes; the read-back never crosses scopes, and only
    # the self-generated example and the replay are marked internal there
    shared = store.assoc_row(db, out["version"], "shared", "order", relations.SHARED_ORDER_KEY)
    assert shared["internal"] == 2 and shared["n"] == pytest.approx(4, rel=1e-3)
    pooled = store.assoc_row(db, out["version"], "shared", "order", relations.SHARED_POOLED_KEY)
    assert pooled["internal"] == 2 and pooled["n"] == pytest.approx(4, rel=1e-3)      # every observing record
    own = store.assoc_row(db, out["version"], SCOPE, "order", relations.key(ACK, "fresh_read"))
    assert own["n"] == pytest.approx(5, rel=1e-3) and own["internal"] == 3


def test_a_pass_changes_only_the_keys_its_records_touch(db):
    synthetic.write(db, synthetic.stream(11, 10, [synthetic.Situation(STALE, "fresh_read", allowed=ALLOWED)],
                                         scope=SCOPE))
    first = _adopt(db, T0 + 2000)
    synthetic.write(db, synthetic.stream(12, 5, [synthetic.Situation(ACK, "retry", allowed=ALLOWED)], scope=SCOPE,
                                         start=T0 + 3000))
    second = learn.consolidate(db, T0 + 4000, budget=100)["version"]
    before = {(a["scope"], a["kind"], a["key"]): a for a in store.assoc_rows(db, first)}
    after = {(a["scope"], a["kind"], a["key"]): a for a in store.assoc_rows(db, second)}
    touched = {k for k in after if k not in before or after[k]["n"] != before[k]["n"]}
    assert touched and all(relations.key(ACK, "retry") in k[2] or k[1] == "cue" for k in touched)
    for k in before.keys() - touched:
        assert {c: after[k][c] for c in store.ASSOC_COLUMNS[5:]} == {c: before[k][c] for c in store.ASSOC_COLUMNS[5:]}


def test_an_association_contradicted_beyond_the_limit_is_retired(db):
    synthetic.write(db, synthetic.stream(13, 10, [synthetic.Situation(ACK, "fresh_read", allowed=ALLOWED)],
                                         scope=SCOPE))
    _adopt(db, T0 + 2000)
    changed = synthetic.Situation(ACK, "fresh_read", p_unresolved=1.0, retries=3, seconds=300, allowed=ALLOWED)
    synthetic.write(db, synthetic.stream(14, learn.CONTRADICTION_LIMIT, [changed], scope=SCOPE, start=T0 + 3000))
    out = learn.consolidate(db, T0 + 4000, budget=100)
    key = relations.key("after_write", ACK, "fresh_read")
    assert store.assoc_row(db, out["version"], SCOPE, "critic", key)["state"] == "retired" and out["retired"] >= 1
    assert store.estimators(db, SCOPE, version=out["version"]).critic.estimate("after_write", ACK, "fresh_read", T0 + 4000) is None


def test_the_critic_keeps_a_cost_per_decision_point_and_the_loops_own_readback_stays_in_its_scope(db):
    synthetic.write(db, [synthetic.record(scope=SCOPE, cues=ACK, chosen="fresh_read", at=T0 + i * 60,
                                          point="after_write", unresolved=False) for i in range(6)]
                    + [synthetic.record(scope=SCOPE, cues=ACK, chosen="fresh_read", at=T0 + 1000 + i * 60,
                                        point="before_retry", unresolved=True, source="internal_readback")
                       for i in range(6)])
    out = learn.consolidate(db, T0 + 3000, budget=100)
    first = store.assoc_row(db, out["version"], SCOPE, "critic", relations.key("after_write", ACK, "fresh_read"))
    second = store.assoc_row(db, out["version"], SCOPE, "critic", relations.key("before_retry", ACK, "fresh_read"))
    # six outcomes each: cost 0 (resolved) at after_write, cost 1/3 (unresolved, no retries, no seconds) at
    # before_retry, whose six outcomes are the loop's own read-back: counted in its scope AND marked internal
    assert first["n"] == pytest.approx(6, rel=1e-3) and first["s"] == pytest.approx(0, abs=1e-6)
    assert first["internal"] == 0
    assert second["n"] == pytest.approx(6, rel=1e-3) and second["s"] == pytest.approx(2, rel=1e-3)
    assert second["internal"] == 6
    estimators = store.estimators(db, SCOPE, version=out["version"])
    assert estimators.critic.estimate("after_write", ACK, "fresh_read", T0 + 3000).forecast == pytest.approx(
        1 / 8, rel=1e-3)                                                    # (0 + 1) / (6 + 2)
    assert estimators.critic.estimate("before_retry", ACK, "fresh_read", T0 + 3000).forecast == pytest.approx(
        3 / 8, rel=1e-3)                                                    # (2 + 1) / (6 + 2)
    # the cue words of the own read-back never reach the shared scope: only the after_write outcomes (cost 0) count there
    shared = store.assoc_row(db, out["version"], "shared", "cue", "acknowledged_only")
    assert shared["n"] == pytest.approx(6, rel=1e-3) and shared["s"] == pytest.approx(0, abs=1e-6)
    assert out["counted"] == 6 and out["internal"] == 6
