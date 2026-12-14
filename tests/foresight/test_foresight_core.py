"""The pure core of foresight (PREDICTIVE spec 1.1): the vocabulary, the scorer's properties, the estimators'
calibration, abstention, decay and separation, the predictor against its baselines, the routes at the four decision
points, deliberation's bound and single critic, and the fixed priorities."""
from fractions import Fraction
import itertools
import random

import pytest

from neuroscifi.foresight import deliberate, estimate, instinct, predictor, relations, scorer, select
from neuroscifi.foresight.relations import cues

T0 = 1_800_000_000.0
DAY = estimate.DAY
ACK = cues("acknowledged_only")


# ---- relations -------------------------------------------------------------------------------------------------------

def test_cues_are_sorted_fixed_words_and_derive_redundant_confirmation():
    assert ACK.words == ("acknowledged_only", "redundant_confirmation")
    assert cues("common_origin", "independent_observation").words == ("common_origin", "independent_observation")
    assert cues("redundant_confirmation").words == ()                     # derived, never set by hand
    with pytest.raises(ValueError):
        relations.Cues(("stale", "contradiction"))                        # not sorted
    with pytest.raises(ValueError):
        relations.Cues(("acknowledged_only",))                             # the derivation is inconsistent
    with pytest.raises(ValueError):
        cues("the owner's file name")
    assert relations.parse_cues(ACK.text()) == ACK and relations.parse_cues("none") == relations.Cues()


def test_nothing_but_fixed_words_may_be_a_key():
    k = relations.key(ACK, "retry", "goal_unresolved")
    assert k == "acknowledged_only+redundant_confirmation|retry|goal_unresolved"
    assert relations.parse_key(k) == (ACK, "retry", "goal_unresolved") and relations.words_only(k)
    assert relations.parse_key(relations.SHARED_ORDER_KEY) == ("redundant_confirmation", "seek_separating_observation")
    assert relations.key("0123456789abcdef", "same_channel") and not relations.words_only("0123456789abcdef|owner")
    for bad in ("Retry", "mirror.example.org", "", "retry ", 3, None):
        with pytest.raises(ValueError):
            relations.key(bad)
    with pytest.raises(ValueError):
        relations.parse_key("retry|https://example.org")


# ---- scorer ----------------------------------------------------------------------------------------------------------

H2 = {"changed": 0.6, "stale": 0.4}


def test_an_observation_both_explanations_predict_alike_scores_exactly_zero():
    rng = random.Random(3)
    for _ in range(50):
        hyps = {f"h{i}": rng.random() + 0.01 for i in range(rng.randint(2, 5))}
        dist = {f"y{j}": rng.random() for j in range(rng.randint(1, 4))}
        o = scorer.Observation("ack", rng.random() + 0.1, {h: dict(dist) for h in hyps})
        ranked = scorer.rank(hyps, [o])
        assert ranked.scored[0].score == 0.0 and ranked.scored[0].gain == 0.0


def test_a_perfectly_separating_observation_scores_the_prior_decision_error_over_its_cost():
    o = scorer.Observation("fresh_read", 3.0, {"changed": {"new": 1.0}, "stale": {"old": 1.0}})
    ranked = scorer.rank(H2, [o])
    assert ranked.prior_error == pytest.approx(0.4) and ranked.decision == "changed"
    assert ranked.scored[0].score == float(Fraction(2, 5) / 3) and ranked.scored[0].error_after == 0.0
    three = {"a": 0.5, "b": 0.3, "c": 0.2}
    sep = scorer.Observation("x", 0.5, {h: {h: 1} for h in three})
    assert scorer.rank(three, [sep]).scored[0].score == float(Fraction(1, 2) / Fraction(1, 2))


def test_scores_are_invariant_to_relabelling_outcomes():
    rng = random.Random(11)
    for _ in range(30):
        hyps = {f"h{i}": rng.random() + 0.01 for i in range(3)}
        labels = [f"y{j}" for j in range(4)]
        likelihoods = {h: {y: rng.random() for y in labels} for h in hyps}
        renamed = dict(zip(labels, rng.sample(["p", "q", "r", "s"], 4)))
        a = scorer.rank(hyps, [scorer.Observation("o", 1.7, likelihoods)])
        b = scorer.rank(hyps, [scorer.Observation("o", 1.7, {h: {renamed[y]: v for y, v in d.items()}
                                                            for h, d in likelihoods.items()})])
        assert a.scored == b.scored


def test_the_ranking_is_by_gain_per_cost_and_never_negative():
    cheap = scorer.Observation("other_view", 1.0, {"changed": {"new": 0.9, "old": 0.1}, "stale": {"new": 0.2,
                                                                                                   "old": 0.8}})
    exact = scorer.Observation("fresh_read", 4.0, {"changed": {"new": 1.0}, "stale": {"old": 1.0}})
    echo = scorer.Observation("repeat_acknowledgement", 0.5, {"changed": {"ok": 1}, "stale": {"ok": 1}})
    ranked = scorer.rank(H2, [exact, echo, cheap])
    assert [s.name for s in ranked.scored] == ["other_view", "fresh_read", "repeat_acknowledgement"]
    assert all(s.score >= 0 for s in ranked.scored) and not ranked.abstain


def test_a_loss_matrix_decides_by_expected_loss():
    loss = {("finish", "changed"): 0, ("finish", "stale"): 10, ("check", "changed"): 1, ("check", "stale"): 1}
    o = scorer.Observation("fresh_read", 1.0, {"changed": {"new": 1}, "stale": {"old": 1}})
    ranked = scorer.rank(H2, [o], loss=loss)
    # now: check (loss 1) beats finish (0.4 * 10); after the read: finish when changed, check when stale (0.4 * 1)
    assert ranked.decision == "check" and ranked.prior_error == 1.0 and ranked.scored[0].gain == float(Fraction(3, 5))


def test_sparse_likelihoods_abstain_and_stated_rules_say_so():
    o = scorer.Observation("fresh_read", 1.0, {"changed": {"new": 1}, "stale": {"old": 1}},
                           support={"changed": 12, "stale": 4})
    ranked = scorer.rank(H2, [o])
    assert ranked.abstain and ranked.reasons == ("thin_support",) and ranked.scored == ()
    assert ranked.decision == "changed"                       # the caller keeps its existing policy
    supported = scorer.Observation("fresh_read", 1.0, o.likelihoods, support={"changed": 12, "stale": 5})
    assert not scorer.rank(H2, [supported]).abstain
    assert scorer.rank(H2, [scorer.Observation("x", 1.0, o.likelihoods)]).reasons == ("rule_likelihoods",)
    assert scorer.rank(H2, []).reasons == ("no_observations",)
    for bad in ({"only": 1.0}, {"a": -1, "b": 1}):
        with pytest.raises(ValueError):
            scorer.rank(bad, [o])
    with pytest.raises(ValueError):
        scorer.rank(H2, [scorer.Observation("free", 0.0, o.likelihoods)])


# ---- estimate --------------------------------------------------------------------------------------------------------

CUE_SETS = [cues(*c) for n in range(3) for c in itertools.combinations(relations.RELATIONS, n)]


def test_world_estimates_are_calibrated_on_seeded_draws():
    rng = random.Random(7)
    world = estimate.World()
    truth = {}
    for c in CUE_SETS[:30]:
        for choice in ("fresh_read", "retry"):
            p = rng.choice([0.1, 0.3, 0.5, 0.7, 0.9])
            truth[(c, choice)] = p
            for i in range(100):
                world.observe(c, choice, ["target_changed"] if rng.random() < p else [], T0 + i)
    forecasts, outcomes = [], []
    for (c, choice), p in truth.items():
        e = world.estimate(c, choice, "target_changed", T0 + 100)
        assert not e.abstained
        for _ in range(50):
            forecasts.append(e.forecast)
            outcomes.append(rng.random() < p)
    for b in estimate.reliability(forecasts, outcomes):
        if b.n >= 200:
            assert abs(b.mean_forecast - b.observed) < 0.08, b
    ideal = estimate.brier([truth[k] for k in truth for _ in range(50)], outcomes)
    assert estimate.brier(forecasts, outcomes) < ideal + 0.02


def test_abstention_untried_and_missing_outcomes():
    critic, world = estimate.Critic(), estimate.World()
    assert critic.estimate("after_write", ACK, "retry", T0) is None                         # untried: no estimate, never "failed"
    for i in range(4):
        world.observe(ACK, "fresh_read", ["target_changed"], T0 + i)
    assert world.estimate(ACK, "fresh_read", "target_changed", T0 + 4).abstain_reasons == ("thin_support",)
    for seen in (["target_changed"], [], ["target_changed"], [], []):
        world.observe(ACK, "other_view", seen, T0)                         # five at one time: support exactly 5
    assert world.estimate(ACK, "other_view", "target_changed", T0).abstain_reasons == ("wide_interval",)
    for i in range(30):
        world.observe(ACK, "retry", [] if i % 3 else ["target_changed"], T0 + i)
    settled = world.estimate(ACK, "retry", "target_changed", T0 + 30)
    assert not settled.abstained and settled.counterexamples == 10 and settled.age_days == pytest.approx(1 / DAY)
    before = settled.forecast
    for i in range(7):
        world.observe(ACK, "retry", None, T0 + 30 + i)                      # not observed: counted apart
    after = world.estimate(ACK, "retry", "target_changed", T0 + 30)
    assert after.missing == 7 and after.forecast == before and after.support == settled.support
    critic.observe("after_write", ACK, "ask", T0, unresolved=None)
    only_missing = critic.estimate("after_write", ACK, "ask", T0)
    assert only_missing.missing == 1 and only_missing.support == 0 and only_missing.forecast == 0.5
    assert only_missing.abstained


def test_decay_halves_support_each_half_life_and_favours_recent_outcomes():
    world = estimate.World(half_life_days=10)
    for i in range(10):
        world.observe(ACK, "retry", [], T0 + i)
    e = world.estimate(ACK, "retry", "goal_unresolved", T0 + 9 + 10 * DAY)
    assert e.support == pytest.approx(5.0, rel=1e-4)
    world = estimate.World(half_life_days=10)
    flat = estimate.World(half_life_days=1e9)
    for w in (world, flat):
        for i in range(10):
            w.observe(ACK, "retry", [], T0 + i)
        for i in range(10):
            w.observe(ACK, "retry", ["goal_unresolved"], T0 + 30 * DAY + i)
    assert world.estimate(ACK, "retry", "goal_unresolved", T0 + 31 * DAY).forecast > 0.8
    assert flat.estimate(ACK, "retry", "goal_unresolved", T0 + 31 * DAY).forecast == pytest.approx(0.5)


def test_internal_outcomes_are_kept_apart_and_never_counted():
    critic = estimate.Critic()
    for i in range(10):
        critic.observe("after_write", ACK, "fresh_read", T0 + i, unresolved=True, internal=True)
    assert critic.estimate("after_write", ACK, "fresh_read", T0 + 10).support == 0
    assert critic.internal(estimate.Critic.key("after_write", ACK, "fresh_read")) == 10


def test_the_three_estimators_never_read_each_others_counts():
    world, critic, ego = estimate.World(), estimate.Critic(), estimate.Ego()
    for i in range(20):
        world.observe(ACK, "fresh_read", ["target_changed"], T0 + i)
    assert critic.estimate("after_write", ACK, "fresh_read", T0 + 20) is None and ego.estimate("any", "fresh_read", T0) is None
    for i in range(20):
        critic.observe("after_write", ACK, "fresh_read", T0 + i, unresolved=True, retries=3, wasted_seconds=300)
        ego.observe("0123456789abcdef", "same_channel", False, T0 + i)
    assert world.estimate(ACK, "fresh_read", "target_changed", T0 + 20).forecast > 0.9
    assert critic.estimate("after_write", ACK, "fresh_read", T0 + 20).forecast > 0.9
    assert ego.estimate("0123456789abcdef", "same_channel", T0 + 20).forecast < 0.1
    assert world.table is not critic.table and set(world.table.keys()).isdisjoint(critic.table.keys())
    assert set(ego.table.keys()).isdisjoint(world.table.keys() + critic.table.keys())


def test_the_ego_model_rates_a_weak_channel_and_a_reliable_one_independently():
    """AM12: a predictable world read through a weak channel (the stale mirror disagrees with later authoritative
    readings) and a reliable channel on a world that changed (its readings agreed; the target changed unexpectedly)
    are two different estimates: the ego model holds the first, the world model the second."""
    ego, world = estimate.Ego(), estimate.World()
    mirror, fresh = "aaaaaaaaaaaaaaaa", "bbbbbbbbbbbbbbbb"
    for i in range(20):
        ego.observe(mirror, "other_view", i % 10 == 0, T0 + i)                # weak channel, predictable world
        world.observe(ACK, "other_view", ["target_changed"], T0 + i)
        ego.observe(fresh, "fresh_read", True, T0 + i)                         # reliable channel ...
        world.observe(ACK, "fresh_read", ["contradiction_appeared"] if i % 2 else [], T0 + i)   # ... changing world
    assert ego.estimate(mirror, "other_view", T0 + 20).forecast < 0.25
    assert world.estimate(ACK, "other_view", "target_changed", T0 + 20).forecast > 0.9
    assert ego.estimate(fresh, "fresh_read", T0 + 20).forecast > 0.9
    assert 0.3 < world.estimate(ACK, "fresh_read", "contradiction_appeared", T0 + 20).forecast < 0.7


def test_the_arithmetic():
    assert estimate.beta_quantile(1, 1, 0.05) == pytest.approx(0.05) and estimate.beta_cdf(2, 2, 0.5) == \
        pytest.approx(0.5)
    assert estimate.critic_cost(False, 0, 0) == 0 and estimate.critic_cost(True, 9, 1e6) == 1
    a = estimate.Cell(n=2, s=1, ss=1, hi=1, at=T0, last_at=T0)
    m = estimate.merge(a, estimate.Cell(n=4, s=4, ss=4, hi=4, at=T0, last_at=T0))
    assert (m.n, m.s) == (6, 5)
    assert estimate.log_loss([0.5], [1]) == pytest.approx(0.6931, abs=1e-4)


# ---- predictor -------------------------------------------------------------------------------------------------------

def _transitions(seed, n, action_matters):
    rng = random.Random(seed)
    rows = []
    for i in range(n):
        c = rng.choice([ACK, cues("stale"), cues("acknowledged_only", "stale"), relations.Cues()])
        choice = rng.choice(["fresh_read", "retry", "other_view"])
        if action_matters:
            p = 0.85 if (choice == "retry" and "acknowledged_only" in c) else 0.15
        else:
            p = 0.8 if "acknowledged_only" in c else 0.2
        status = "refused" if i % 17 == 0 else "missing" if i % 19 == 0 else "observed"
        after = {} if status != "observed" else {t: rng.random() < p for t in predictor.TARGETS}
        before = {t: rng.random() < 0.5 for t in predictor.TARGETS}
        rows.append(predictor.Transition(c, choice, status, after, before,
                                         {t: 0.7 if "acknowledged_only" in c else 0.3 for t in predictor.TARGETS},
                                         group=f"g{i % 40}"))
    return rows


def test_the_predictor_beats_its_baselines_where_action_matters():
    out = predictor.evaluate(_transitions(1, 1600, True), seed=2)
    for t in predictor.TARGETS:
        figures = out["targets"][t]
        assert figures["verdict"] == "action_helps"
        for baseline in ("persistence", "action_independent", "predicate"):
            assert figures["model"]["brier"] < figures[baseline]["brier"], (t, baseline)
            assert figures["model"]["log_loss"] < figures[baseline]["log_loss"], (t, baseline)


def test_the_predictor_says_so_where_action_does_not_matter():
    out = predictor.evaluate(_transitions(1, 1600, False), seed=2)
    for t in predictor.TARGETS:
        figures = out["targets"][t]
        assert figures["verdict"] == "no_action_effect"
        assert figures["model"]["brier"] > figures["action_independent"]["brier"] - predictor.MIN_GAIN


def test_refused_and_missing_transitions_are_counted_apart_and_never_fitted():
    rows = _transitions(4, 400, True)
    out = predictor.evaluate(rows, seed=0)
    excluded = out["excluded"]
    assert sum(excluded["train"].values()) + sum(excluded["test"].values()) == \
        sum(r.status != "observed" for r in rows)
    assert out["n_train"] + out["n_test"] == sum(r.status == "observed" for r in rows)
    with pytest.raises(ValueError):
        predictor.Transition(ACK, "retry", "refused", {t: False for t in predictor.TARGETS})
    assert predictor.evaluate(rows, seed=0) == out                         # seeded: the same figures again


def test_the_split_keeps_each_group_on_one_side():
    train, test = predictor.split_by_group(_transitions(5, 300, True), seed=1)
    assert {r.group for r in train}.isdisjoint({r.group for r in test}) and train and test


# ---- select: the four decision points --------------------------------------------------------------------------------

def _supported(forecast=0.2):
    return estimate.Estimate(forecast, 20.0, (forecast - 0.1, forecast + 0.1), 0.0, 1, ())


def _thin():
    return estimate.Estimate(0.5, 2.0, (0.1, 0.9), 0.0, 1, ("thin_support", "wide_interval"))


@pytest.mark.parametrize("point", relations.ACTION_POINTS)
def test_routes_at_each_decision_point(point):
    def route(**kw):
        return select.choose(select.Context(point, 10.0, 1.0, **kw))

    assert route(reflex_applies=True).kind == "reflex"
    exception = route(reflex_applies=True, reflex_state="learned_exception", intuition=_supported())
    assert exception.kind == "intuition" and exception.why[0] == "reflex_exception"
    assert route(intuition=_supported()) == select.Route("intuition", ("intuition_supported",))
    assert route(intuition=_supported(), significant=True, deliberable=True).kind == "deliberate"
    assert route(intuition=_supported(), candidates_disagree=True, deliberable=True).why == (
        "intuition_supported", "candidates_disagree", "deliberable")
    assert route(intuition=_thin(), deliberable=True).why == ("intuition_abstained", "unfamiliar", "deliberable")
    assert route(intuition=None) == select.Route("existing", ("no_estimate", "unfamiliar", "nothing_learned"))
    assert route(reflex_applies=True, reflex_state="revoked").why[0] == "reflex_revoked"
    endangered = select.choose(select.Context(point, 1.5, 1.0, extra_cost=1.0, reflex_applies=True))
    assert endangered == select.Route("existing", ("reserve_endangered",))
    for r in (exception, endangered):
        assert r.kind in relations.ROUTES and set(r.why) <= set(select.WHY)


def test_choose_takes_only_the_action_decision_points():
    with pytest.raises(ValueError):
        select.Context("reading_order", 1.0)


def test_decide_without_learning_is_the_existing_policy_under_the_fixed_priorities():
    empty = dict(world=estimate.World(), critic=estimate.Critic(), now=T0, budget_remaining=5, verify_reserve=1)
    allowed = ("retry", "fresh_read", "ask", "finish")
    plain = select.decide("before_finish", cues("information_gained"), allowed, "finish", **empty)
    assert (plain.route.kind, plain.choice) == ("existing", "finish")
    guarded = select.decide("after_write", ACK, allowed, "retry", write_uncertain=True, **empty)
    assert guarded.route.kind == "existing" and guarded.choice == "fresh_read"       # never repeat an uncertain write
    assert {(r.kind, r.choice) for r in guarded.recommendations} >= {("inhibit", "retry"), ("check", "fresh_read")}
    short = select.decide("before_retry", ACK, allowed, "retry", world=estimate.World(), critic=estimate.Critic(),
                          now=T0, budget_remaining=1.5, verify_reserve=1)
    assert short.choice == "ask"                                            # the reserve forbids the check too


def test_decide_with_supported_intuition_and_deliberation():
    critic, world = estimate.Critic(), estimate.World()
    for i in range(20):
        for point in ("after_write", "before_retry"):
            critic.observe(point, ACK, "fresh_read", T0 + i, unresolved=False)
            critic.observe(point, ACK, "retry", T0 + i, unresolved=True, retries=3)
    allowed = ("retry", "fresh_read", "ask", "finish")
    quick = select.decide("before_retry", ACK, allowed, "retry", world=world, critic=critic, now=T0 + 20,
                          budget_remaining=5, verify_reserve=1)
    assert quick.route.kind == "intuition" and quick.choice == "fresh_read" and quick.deliberation is None
    careful = select.decide("after_write", ACK, allowed, "retry", world=world, critic=critic, now=T0 + 20,
                            budget_remaining=5, verify_reserve=1, write_uncertain=True)
    assert careful.route.kind == "deliberate" and careful.choice == "fresh_read"
    assert careful.evaluations > quick.evaluations > 0


# ---- deliberate ------------------------------------------------------------------------------------------------------

def test_deliberation_is_bounded_counts_its_reads_and_always_offers_ask_and_defer():
    critic, world = estimate.Critic(), estimate.World()
    found = deliberate.deliberate("after_write", ACK, relations.CHOICES, world=world, critic=critic, now=T0,
                                  seed_order=("retry", "other_view", "finish", "fresh_read"), max_options=4)
    chosen = [o.choice for o in found.options]
    assert len(chosen) == 4 and {"ask", "defer"} <= set(chosen) and {"retry", "other_view"} <= set(chosen)
    assert found.capped == len(relations.CHOICES) - 4
    # per option: 2 world reads, then (the world abstains for all four) the option's own critic read
    assert found.evaluations == 4 * (2 + 1)
    again = deliberate.deliberate("after_write", ACK, relations.CHOICES, world=world, critic=critic, now=T0,
                                  seed_order=("retry", "other_view", "finish", "fresh_read"), max_options=4)
    assert again == found                                                  # no randomness


def test_an_option_the_world_cannot_forecast_is_priced_by_its_own_critic_estimate_at_this_point_once():
    critic, world = estimate.Critic(), estimate.World()
    for i in range(30):
        critic.observe("after_write", ACK, "retry", T0 + i, unresolved=True, retries=3, wasted_seconds=300)    # cost 1
        critic.observe("after_write", ACK, "fresh_read", T0 + i, unresolved=False)                             # cost 0
        critic.observe("after_write", ACK, "finish", T0 + i, unresolved=True)                                  # cost 1/3
        critic.observe("before_retry", ACK, "finish", T0 + i, unresolved=False)         # another point: never read here
    now = T0 + 30
    allowed = ("retry", "fresh_read", "finish", "ask")
    found = deliberate.deliberate("after_write", ACK, allowed, world=world, critic=critic, now=now)
    by = {o.choice: o for o in found.options}
    # smoothed forecast (s + 1) / (n + 2) over 30 outcomes: 31/32, 1/32 and 11/32 (the decay over 30 s is below 1e-4)
    assert by["retry"].horizon_cost == pytest.approx(31 / 32, abs=1e-4)             # its own, not the best of the others
    assert by["retry"].expected_cost == pytest.approx(0.1 + 31 / 32, abs=1e-4)
    assert by["fresh_read"].expected_cost == pytest.approx(0.03 + 1 / 32, abs=1e-4)
    assert by["finish"].expected_cost == pytest.approx(0 + 11 / 32, abs=1e-4)       # not 0 from before_retry's keys
    assert "world_abstained" in by["retry"].reasons and "critic_abstained" not in by["retry"].reasons
    assert by["ask"].horizon_cost == deliberate.UNKNOWN_COST and "critic_abstained" in by["ask"].reasons
    assert [o.choice for o in found.options] == ["fresh_read", "finish", "ask", "retry"]
    for o in found.options:
        assert o.expected_cost == o.immediate_cost + o.horizon_cost
    for i in range(30):                      # the world now forecasts, for fresh_read, a change in 20 of 30 outcomes
        world.observe(ACK, "fresh_read", ["target_changed"] if i % 3 else [], T0 + i)
    changed = ACK.minus("acknowledged_only").plus("information_gained")
    for i in range(30):
        critic.observe("after_write", changed, "finish", T0 + i, unresolved=False)
    found = deliberate.deliberate("after_write", ACK, ("retry", "fresh_read", "finish"), world=world, critic=critic,
                                  now=now)
    by = {o.choice: o for o in found.options}
    # P(changed) = 21/32, P(contradiction) = 1/32; V(ACK) = 1/32 (fresh_read's), V(changed) = 1/32 (finish's);
    # the contradiction successors have no critic estimate: 0.5. horizon = (31/32) * (1/32) + (1/32) * 0.5
    assert by["fresh_read"].horizon_cost == pytest.approx(31 / 32 * 1 / 32 + 1 / 32 * 0.5, abs=1e-4)
    assert by["retry"].horizon_cost == pytest.approx(31 / 32, abs=1e-4) and found.best == "fresh_read"


# ---- instinct --------------------------------------------------------------------------------------------------------

def test_the_fixed_priorities():
    allowed = ("retry", "repeat_acknowledgement", "fresh_read", "ask", "finish")
    preserve = instinct.preserve_work(True, allowed)
    assert [(r.kind, r.choice) for r in preserve] == [("inhibit", "repeat_acknowledgement"), ("inhibit", "retry"),
                                                       ("check", "fresh_read")]
    assert instinct.preserve_work(True, ("retry", "ask"))[-1] == instinct.Recommendation("ask", "preserve_work", "ask")
    assert instinct.preserve_work(False, allowed) == ()
    resolve = instinct.resolve_uncertainty(ACK, allowed)
    assert [(r.kind, r.choice) for r in resolve] == [("check", "fresh_read"), ("inhibit", "finish")]
    assert instinct.resolve_uncertainty(ACK.plus("information_gained"), allowed) == ()
    assert instinct.resolve_uncertainty(cues("acknowledged_only", "independent_observation"), allowed) == ()
    reserve = instinct.keep_reserve(1.5, 1.0, allowed)
    assert {r.choice for r in reserve} == {"retry", "repeat_acknowledgement", "fresh_read"}
    recs = instinct.recommend("after_write", ACK, allowed, write_uncertain=True, budget_remaining=1.5,
                              verify_reserve=1.0)
    assert not any(r.kind == "check" for r in recs) and instinct.permitted(allowed, recs) == ("ask", "finish")
    for r in recs:
        assert r.kind in instinct.KINDS and r.rule in instinct.RULES


def test_the_critic_key_names_the_decision_point():
    key = estimate.Critic.key("before_retry", ACK, "retry")
    assert key == "before_retry|acknowledged_only+redundant_confirmation|retry"
    assert relations.parse_key(key) == ("before_retry", ACK, "retry")
    assert key != estimate.Critic.key("after_write", ACK, "retry")
    with pytest.raises(ValueError):
        estimate.Critic.key("whenever", ACK, "retry")
