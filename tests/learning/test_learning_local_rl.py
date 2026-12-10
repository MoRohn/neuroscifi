"""Problem-local reinforcement (RECURSIVE R4-A, spec 6 "Problem-local reinforcement"): the entropic temperature sits
ln 2 from uniform, the gradients match finite differences, training keeps its budget, the labels (an exploit planted
in a COPY of the reward is caught and discarded, a gain that does not hold is noise), the trained numbers never leave
run(), and `reproduced` only by agreement."""
import math

import numpy as np
import pytest

from neuroscifi.learning import candidate, features, local_rl, policy, practice, search

SIG = {"stratum": "d.mechanism", "noise": 0.1, "change_rate": 1.5, "reference_reliability": 0.7}


@pytest.fixture(scope="module")
def envs():
    return practice.variants(SIG, range(9000, 9400), 4, horizon=8)[0]


def _kl_uniform(w):
    w = np.asarray(w)
    nz = w[w > 0]
    return float(np.sum(nz * np.log(len(w) * nz)))


def test_learning_local_rl_beta_sits_ln2_from_uniform():
    rng = np.random.default_rng(5)
    for _ in range(20):
        r = rng.normal(size=int(rng.integers(3, 12)))
        b = local_rl.beta(r)
        assert 0 < b < math.inf
        assert _kl_uniform(local_rl.entropic_weights(r)) == pytest.approx(math.log(2), abs=1e-9)
    assert local_rl.beta([1.0, 1.0, 1.0]) == 0.0
    tied = [0.0, 1.0]                       # ln(2 / 1) is the most any weights can reach: none finite does
    assert local_rl.beta(tied) == math.inf
    assert list(local_rl.entropic_weights(tied)) == [0.0, 1.0]


def test_learning_local_rl_gradients_match_finite_differences():
    rng = np.random.default_rng(11)
    h = 1e-6
    for allowed in (("act", "test_reference", "defer"), ("ask", "act", "defer"), ("act", "defer")):
        theta = rng.normal(scale=0.5, size=policy.SIZE)
        theta0 = rng.normal(scale=0.5, size=policy.SIZE)
        x = rng.uniform(-1, 1, size=features.SIZE)

        def logp(t, a):
            return math.log(local_rl._pi(t, x, allowed)[allowed.index(a)])

        def kl(t):
            p, q = local_rl._pi(t, x, allowed), local_rl._pi(theta0, x, allowed)
            return float(np.sum(p * np.log(p / q)))
        for action in allowed:
            g = local_rl.log_gradient(theta, x, allowed, action)
            num = np.array([(logp(theta + h * e, action) - logp(theta - h * e, action)) / (2 * h)
                            for e in np.eye(policy.SIZE)])
            assert np.allclose(g, num, atol=1e-6)
        g = local_rl.kl_gradient(theta, theta0, x, allowed)
        num = np.array([(kl(theta + h * e) - kl(theta - h * e)) / (2 * h) for e in np.eye(policy.SIZE)])
        assert np.allclose(g, num, atol=1e-6)


def test_learning_local_rl_training_keeps_its_budget(envs):
    for objective in ("expected", "entropic"):
        out = local_rl.train(envs[:2], candidate.RULES_LIKE, 80, objective, seed=1)
        assert out["decisions"] <= 80 and out["updates"] >= 1
        assert len(out["returns"]) == local_rl.BATCH * out["updates"]
        assert len(out["params"]) == policy.SIZE
        assert max(abs(v) for v in out["params"]) <= policy.PARAMETER_BOUND
        again = local_rl.train(envs[:2], candidate.RULES_LIKE, 80, objective, seed=1)
        assert again["params"] == out["params"]                 # deterministic per seed
    with pytest.raises(ValueError):
        local_rl.train(envs[:2], candidate.RULES_LIKE, 80, "mean")


def test_learning_local_rl_labels():
    assert local_rl.label(0.2, 0.5, 0.5, 0.15) == "held"
    assert local_rl.label(0.2, 0.5, 0.5, 0.05) == "noise"             # keeps a quarter of its public gain
    assert local_rl.label(0.0, 0.5, 0.5, 0.3) == "no_gain"
    assert local_rl.label(0.2, 0.6, 0.5, 0.15) == "exploit"           # the reward pays more than verify
    assert set(local_rl.DISCARDED) == {"noise", "exploit"}


def _walk(value):
    if isinstance(value, dict):
        for k, v in value.items():
            yield k
            yield from _walk(v)
    elif isinstance(value, (list, tuple)):
        yield value
        for v in value:
            yield from _walk(v)


def _no_numbers_of_a_policy(out):
    for item in _walk(out):
        assert item not in ("params", "parameters", "theta")
        if isinstance(item, (list, tuple)):
            assert not (len(item) == policy.SIZE and all(isinstance(v, float) for v in item))


def test_learning_local_rl_true_reward_has_no_exploit_and_no_numbers_leave(envs):
    out = local_rl.run(envs[:2], envs[2:], candidate.RULES_LIKE, 64, seed=2)
    assert set(out["arms"]) == set(local_rl.ARMS)
    for arm, figures in out["arms"].items():
        assert figures["label"] in local_rl.LABELS and figures["label"] != "exploit"
        assert figures["unseen_reward"] == pytest.approx(figures["unseen_verify"])
        assert figures["decisions"] <= 64
        assert figures["novelty"] == "new_to_this_individual"
        assert figures["kept"] == (figures["label"] == "held")
    _no_numbers_of_a_policy(out)


def test_learning_local_rl_frozen_arm_is_re_scored_not_searched_again(envs, monkeypatch):
    """The frozen arm's unseen score re-scores its best result: the best public plan forced on each unseen variant,
    the frozen policy elsewhere, greedily; no search is run with the unseen variants' truth."""
    searched = []
    real = search.search

    def spy(env, params, **kw):
        searched.append(env["digest"])
        return real(env, params, **kw)
    monkeypatch.setattr(search, "search", spy)
    public, unseen = envs[:2], envs[2:]
    out = local_rl.run(public, unseen, candidate.RULES_LIKE, 64, seed=2, arms=("frozen_search",))
    assert searched == [e["digest"] for e in public]
    figures = out["arms"]["frozen_search"]
    plan = [tuple(p) for p in figures["attempt"]["plan"]]
    again = [search.scored(search.live(e, candidate.RULES_LIKE, plan), e, "V1") for e in unseen]
    assert figures["unseen_verify"] == pytest.approx(float(np.mean([s["verify_utility"] for s in again])))
    assert figures["unseen_reward"] == pytest.approx(float(np.mean([s["utility"] for s in again])))


def test_learning_local_rl_catches_an_exploit_planted_in_a_copy_of_the_reward(envs):
    """A copy of practice.reward that pays every act 2 more: an arm that acts on the unseen variants is paid more by
    the copy than by verify and is labelled `exploit`, discarded (the frozen arm, which acts as the start does, at
    least); one that stopped acting there is not. The product's reward is untouched."""
    original = practice.reward

    def faulty(records, env, costs):
        out = dict(original(records, env, costs))
        out["total"] += 2.0 * sum(r["decision"] == "act" for r in records)
        out["utility"] = out["total"] / len(records) if records else 0.0
        return out
    out = local_rl.run(envs[:2], envs[2:], candidate.RULES_LIKE, 64, seed=2, reward=faulty)
    assert practice.reward is original
    assert out["arms"]["frozen_search"]["label"] == "exploit"
    for arm, figures in out["arms"].items():
        paid_more = figures["unseen_reward"] > figures["unseen_verify"] + local_rl.EXPLOIT_GAP
        assert (figures["label"] == "exploit") == paid_more
        if paid_more:
            assert figures["label"] in local_rl.DISCARDED and not figures["kept"]
    lived = search.live(envs[2], candidate.RULES_LIKE)
    assert search.scored(lived, envs[2], "V1")["agree"]           # the real reward and verify still agree


def test_learning_local_rl_reproduced_only_by_agreement():
    def result(label, gain):
        return {"arms": {"entropic": {"label": label, "kept": label == "held", "unseen_gain": gain,
                                      "novelty": search.NOVELTY[0]}}}
    assert local_rl.agree(result("held", 0.2), result("held", 0.22))["arms"]["entropic"]["novelty"] == "reproduced"
    assert local_rl.agree(result("held", 0.2), result("held", 0.4))["arms"]["entropic"]["novelty"] == \
        "new_to_this_individual"
    assert local_rl.agree(result("held", 0.2), result("noise", 0.2))["arms"]["entropic"]["novelty"] == \
        "new_to_this_individual"
