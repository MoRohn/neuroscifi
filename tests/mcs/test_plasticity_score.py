"""M1's arithmetic (ARCHITECTURE 7.2-7.7, 7.10): the hand-check values of 7.7, reproduced from arithmetic written
out here (exact fractions, the one-step-ahead predictor written as the architecture states it), never by calling
the module back; the closed form against the sequential score; the pool and its discount; the candidate's order;
the forward test's floors, checked exhaustively; the six variants; and the refusal of hostile inputs."""
from decimal import Decimal, localcontext
from fractions import Fraction
import inspect
import itertools
import math
import random

import pytest

from neuroscifi.instance import beliefs, store
from neuroscifi.mcs import plasticity, registry
from neuroscifi.mcs.plasticity import estimate, forward_score, pooled_prior, posterior, scores, stage_one, stage_two

E = (Fraction(5, 100), Fraction(10, 100), Fraction(15, 100), Fraction(20, 100), Fraction(30, 100))
GRID = (0.05, 0.10, 0.15, 0.20, 0.30)
LN5, LN4, LN8 = math.log(5), math.log(4), math.log(8)
BAND = 1e-9
V = "V1"     # every call names its variant; V1 is the reference


# ---- independent arithmetic ------------------------------------------------------------------------------------------

def lik(a, b, e):
    """L = 1/2 [(1 - e)^a e^b + (1 - e)^b e^a], exactly."""
    return Fraction(1, 2) * ((1 - e) ** a * e ** b + (1 - e) ** b * e ** a)


def ell(a, b, e):
    value = lik(a, b, e)
    return math.log(value.numerator) - math.log(value.denominator)


def ell_60(a, b, e):
    """l at 60 significant digits (decimal), for counts too large for exact fractions; e a Decimal."""
    with localcontext() as ctx:
        ctx.prec = 60
        x, y = a * (1 - e).ln() + b * e.ln(), b * (1 - e).ln() + a * e.ln()
        high, low = max(x, y), min(x, y)
        return -Decimal(2).ln() + high + (1 + (low - high).exp()).ln()


def prior0(c):
    return [Fraction(1, 2) if i == c else Fraction(1, 8) for i in range(5)]


def by_hand(a, b, pool=(), c=1, m0=16, equal=False):
    """(Lambda, w, pi, P, Omega, mean) by plain floating sums of exponentials of exact log-likelihoods."""
    pool = [(x, y) for x, y in pool if x + y]
    base = prior0(c)
    if pool:
        if equal:
            shares = [min(1.0, m0 / (len(pool) * (x + y))) for x, y in pool]
            lam = [sum(s * ell(x, y, e) for s, (x, y) in zip(shares, pool)) for e in E]
            w = 1.0
        else:
            lam = [sum(ell(x, y, e) for x, y in pool) for e in E]
            w = min(1.0, m0 / sum(x + y for x, y in pool))
        raw = [float(base[i]) * math.exp(w * (lam[i] - max(lam))) for i in range(5)]
    else:
        lam, w, raw = [0.0] * 5, 0.0, [float(p) for p in base]
    pi = [r / sum(raw) for r in raw]
    joint = [pi[i] * math.exp(ell(a, b, E[i]) - ell(a, b, E[c])) for i in range(5)]
    post = [j / sum(joint) for j in joint]
    return lam, w, pi, post, (1 - post[c]) / post[c], sum(p * g for p, g in zip(post, GRID))


def sequential(sequence, e):
    """The cumulative one-step-ahead log score of a sequence, as 7.2 writes it: q_t = p (1 - e) + (1 - p) e with
    p = logistic((a - b) ln((1 - e) / e)) from the readings before t."""
    a = b = 0
    total = 0.0
    for y in sequence:
        x = (a - b) * math.log((1 - e) / e)
        p = 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))
        q = p * (1 - e) + (1 - p) * e
        total += math.log(q) if y else math.log(1 - q)
        a, b = a + y, b + (1 - y)
    return total, a, b


def forward_by_hand(to, c, before, after):
    return (ell(*after, E[to]) - ell(*before, E[to])) - (ell(*after, E[c]) - ell(*before, E[c]))


def close(values, expected, tol=1e-6):
    return len(values) == len(expected) and all(abs(v - x) <= tol for v, x in zip(values, expected))


# ---- 7.7: the hand-check values ----------------------------------------------------------------------------------------

POOL_E = (("camera", 30, 18), ("word", 25, 15))
POOL_G = (("camera", 60, 2), ("camera", 40, 1))
HAND = {   # case: (a, b, pool, l, P, Omega, mean); None where 7.7 gives no value
    "A": (7, 3, (), [-10.039389, -8.338274, -7.521170, -7.079567, -6.768611],
          [0.012353, 0.270777, 0.153255, 0.238342, 0.325273], 2.693076, 0.195934),
    "B": (5, 5, (), [-15.235128, -12.039728, -10.298195, -9.162907, -7.803239],
          [0.000424, 0.041378, 0.059027, 0.183695, 0.715476], 23.167343, None),
    "D": (10, 0, (), None, [0.257416, 0.599631, 0.084642, 0.046164, 0.012147], 0.667692, None),
    "E": (2, 1, POOL_E, None, [0.000076, 0.021509, 0.048993, 0.188401, 0.741021], 45.493094, None),
    "F": (0, 0, POOL_E, None, [0.000301, 0.044829, 0.072079, 0.220878, 0.661913], 21.307023, None),
    "G": (3, 0, POOL_G, None, None, 0.641264, None),
}


@pytest.mark.parametrize("case", sorted(HAND))
def test_hand_check_values_of_7_7(case):
    a, b, pool, l, p, omega, mean = HAND[case]
    counts = [(x, y) for _, x, y in pool]
    _, _, _, p_hand, omega_hand, mean_hand = by_hand(a, b, counts)
    post = estimate(a, b, pool=pool, variant_name=V)
    if l is not None:
        assert close([ell(a, b, e) for e in E], l)          # the architecture's numbers, from exact arithmetic
        assert close(scores(a, b), l)
    if p is not None:
        assert close(p_hand, p)
        assert close(post.probabilities, p)
    assert abs(omega_hand - omega) <= 1e-6
    assert abs(math.exp(post.log_odds) - omega) <= 1e-6
    if mean is not None:
        assert abs(mean_hand - mean) <= 1e-6 and abs(post.mean - mean) <= 1e-6
    assert plasticity.opens(post) is (omega >= 4)


def test_hand_check_pools_of_7_7():
    lam, w, pi, _, _, _ = by_hand(2, 1, [(30, 18), (25, 15)])
    expected_lam = [-103.066591, -83.166431, -72.929795, -66.770640, -60.734271]
    expected_pi = [0.000301, 0.044829, 0.072079, 0.220878, 0.661913]
    assert close(lam, expected_lam) and abs(w - 0.181818) <= 1e-6 and close(pi, expected_pi)
    prior = pooled_prior(POOL_E, variant_name=V)
    assert (prior.readings, prior.scopes) == (88, 2)
    assert abs(prior.weight - 0.181818) <= 1e-6
    assert close(prior.pool_scores, expected_lam)
    assert close([math.exp(v) for v in prior.log_prior], expected_pi)
    # F: no own reading, so P = pi
    assert close(estimate(0, 0, pool=POOL_E, variant_name=V).probabilities, expected_pi)
    # G
    _, w, pi, _, _, _ = by_hand(3, 0, [(60, 2), (40, 1)])
    expected_pi = [0.260804, 0.622165, 0.077321, 0.034477, 0.005233]
    assert abs(w - 0.155340) <= 1e-6 and close(pi, expected_pi)
    prior = pooled_prior(POOL_G, variant_name=V)
    assert abs(prior.weight - 0.155340) <= 1e-6 and prior.readings == 103
    assert close([math.exp(v) for v in prior.log_prior], expected_pi)


def test_hand_check_candidates_of_7_7():
    # B: leader 0.30, candidate 0.20 (two steps up from the default)
    delta = stage_one(estimate(5, 5, variant_name=V))
    assert (delta.parameter, delta.from_index, delta.to_index, delta.leader, delta.a, delta.b, delta.variant) == \
        ("beliefs.reading_error", 1, 3, 4, 5, 5, "V1")
    assert abs(delta.log_odds - math.log(23.167343)) <= 1e-6                 # Omega of case B, from 7.7
    assert GRID[delta.leader] == 0.30 and GRID[delta.to_index] == 0.20
    # E and F: candidate 0.20; F opens with no own reading
    for (a, b), omega in (((2, 1), 45.493094), ((0, 0), 21.307023)):
        delta = stage_one(estimate(a, b, pool=POOL_E, variant_name=V))
        assert (delta.from_index, delta.to_index, delta.leader, delta.a, delta.b) == (1, 3, 4, a, b)
        assert abs(delta.log_odds - math.log(omega)) <= 1e-6
    assert stage_one(estimate(5, 5, variant_name="V4")).variant == "V4"
    # A, D, G: no deficiency, no candidate
    assert stage_one(estimate(7, 3, variant_name=V)) is None
    assert stage_one(estimate(10, 0, variant_name=V)) is None
    assert stage_one(estimate(3, 0, pool=POOL_G, variant_name=V)) is None


def test_hand_check_forward_tests_of_7_7():
    for before, after, expected in (((5, 5), (9, 9), 2.301457), ((2, 1), (7, 6), 2.876821)):
        assert abs(forward_by_hand(3, 1, before, after) - expected) <= 1e-6
        f = forward_score(3, 1, before, after)
        assert abs(f - expected) <= 1e-6
        assert stage_two(f) == "supported"
    # B, forward is the case of (5,5) then (9,9): four balanced pairs, each worth ln(0.2 * 0.8 / (0.1 * 0.9))
    assert abs(forward_score(3, 1, (5, 5), (9, 9)) - 4 * math.log(0.16 / 0.09)) <= 1e-12


# ---- 7.2: the closed form ----------------------------------------------------------------------------------------------

def test_the_closed_form_is_the_cumulative_one_step_ahead_score_for_every_short_sequence():
    for length in range(0, 11):
        for sequence in itertools.product((0, 1), repeat=length):
            a, b = sum(sequence), length - sum(sequence)
            closed = scores(a, b)
            for i, e in enumerate(GRID):
                total, _, _ = sequential(sequence, e)
                assert abs(total - closed[i]) <= 1e-12, (sequence, e)


def test_the_closed_form_on_long_sequences_in_any_order():
    rng = random.Random(20261130)
    for length, rate in ((60, 0.5), (120, 0.1), (200, 0.3), (200, 0.02)):
        sequence = [int(rng.random() < rate) for _ in range(length)]
        for _ in range(3):
            rng.shuffle(sequence)
            for i, e in enumerate(GRID):
                total, a, b = sequential(sequence, e)
                assert abs(total - scores(a, b)[i]) <= 1e-12


def test_the_closed_form_against_exact_fractions():
    for a in range(0, 25):
        for b in range(0, 25):
            assert close(scores(a, b), [ell(a, b, e) for e in E], 1e-12)


def test_at_the_default_the_score_is_beliefs_fresh_bit_for_bit():
    assert plasticity.terms(plasticity.DEFAULT) == (beliefs._LOG_HIT, beliefs._LOG_MISS)
    assert GRID[plasticity.DEFAULT] == beliefs.READING_ERROR
    for a in range(0, 70):
        for b in range(0, 70):
            assert scores(a, b)[plasticity.DEFAULT] == beliefs._fresh(b, a)
    for a, b in ((10**6, 3), (12345, 54321), (10**9, 10**9)):
        assert scores(a, b)[plasticity.DEFAULT] == beliefs._fresh(b, a)


def test_terms_of_every_grid_value():
    for i, e in enumerate(GRID):
        hit, miss = plasticity.terms(i)
        assert hit == math.log1p(-e) and miss == math.log(e)


# ---- the prior, the posterior, symmetry and monotonicity ---------------------------------------------------------------

@pytest.mark.parametrize("c", range(5))
def test_with_no_readings_the_value_in_force_keeps_its_prior_odds(c):
    post = estimate(0, 0, in_force=c, variant_name=V)
    assert abs(post.log_odds) <= 1e-15
    assert abs(post.probabilities[c] - 0.5) <= 1e-15
    assert all(abs(p - 0.125) <= 1e-15 for i, p in enumerate(post.probabilities) if i != c)
    assert stage_one(post) is None and not plasticity.opens(post)
    # odds of exactly 1 sit on the close threshold: within the band, an open deficiency closes (it stops a move)
    assert plasticity.closes(post)


def test_scores_and_posteriors_are_symmetric_in_ones_and_zeros():
    for a in range(0, 30):
        for b in range(0, 30):
            assert scores(a, b) == scores(b, a)
            for c in range(5):
                assert estimate(a, b, in_force=c, variant_name=V).probabilities == estimate(b, a, in_force=c, variant_name=V).probabilities
    swapped = tuple((k, y, x) for k, x, y in POOL_E)
    assert estimate(2, 1, pool=POOL_E, variant_name=V).probabilities == pytest.approx(
        estimate(1, 2, pool=swapped, variant_name=V).probabilities, abs=1e-15)


def test_a_disagreeing_pair_multiplies_each_likelihood_by_e_times_one_minus_e():
    for a in range(0, 20):
        for b in range(0, 20):
            before, after = scores(a, b), scores(a + 1, b + 1)
            for i, e in enumerate(GRID):
                assert abs(after[i] - before[i] - math.log(e * (1 - e))) <= 1e-12


def test_more_agreement_never_raises_the_estimate():
    # For a fixed number of readings, the posterior mean rises as the readings disagree more among themselves.
    for n in range(0, 41):
        for c in range(5):
            means = [estimate(n - k, k, in_force=c, variant_name=V).mean for k in range(0, n // 2 + 1)]
            assert all(x <= y + 1e-15 for x, y in zip(means, means[1:])), (n, c)


def test_posteriors_are_distributions_and_the_odds_agree_with_them():
    for a, b in itertools.product(range(0, 15), repeat=2):
        for c in range(5):
            post = estimate(a, b, in_force=c, pool=POOL_E, variant_name=V)
            assert abs(sum(post.probabilities) - 1) <= 1e-12
            assert abs(math.exp(post.log_odds) - (1 - post.probabilities[c]) / post.probabilities[c]) <= \
                1e-9 * max(1.0, math.exp(post.log_odds))
            assert post.n == a + b and min(GRID) <= post.mean <= max(GRID)


def test_odds_far_from_one_keep_their_precision():
    # (400, 0) puts P(0.30) near 1e-70: the odds are computed without subtracting from one
    post = estimate(400, 0, in_force=4, variant_name=V)
    _, _, _, p_hand, _, _ = by_hand(400, 0, (), c=4)
    assert abs(post.log_odds - math.log((1 - p_hand[4]) / p_hand[4])) <= 1e-9
    assert post.log_odds > 100


# ---- 7.4: the pool --------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("pool_counts, expected_w", [
    ([(5, 3)], 1.0),                     # N = 8, below m0: every reading counts
    ([(10, 6)], 1.0),                    # N = 16, at m0
    ([(10, 6), (1, 0)], 16 / 17),        # just above
    ([(20, 12)], 0.5),                   # N = 32
    ([(600, 200), (100, 100)], 0.016),   # N = 1000
])
def test_the_pool_is_discounted_to_at_most_m0_readings(pool_counts, expected_w):
    pool = [("camera", x, y) for x, y in pool_counts]
    prior = pooled_prior(pool, variant_name=V)
    assert prior.weight == pytest.approx(expected_w, abs=1e-15)
    assert prior.readings == sum(x + y for x, y in pool_counts)
    lam, w, pi, post, omega, _ = by_hand(3, 1, pool_counts)
    assert w == pytest.approx(expected_w, abs=1e-15)
    assert close([math.exp(v) for v in prior.log_prior], pi, 1e-12)
    assert close(estimate(3, 1, pool=pool, variant_name=V).probabilities, post, 1e-12)


def test_no_pool_or_an_empty_one_is_the_scope_alone():
    alone = estimate(6, 2, variant_name=V)
    for pool in ((), [("camera", 0, 0)], [("word", 0, 0), ("camera", 0, 0)]):
        prior = pooled_prior(pool, variant_name=V)
        assert (prior.weight, prior.scopes, prior.readings) == (0.0, 0, 0)
        assert estimate(6, 2, pool=pool, variant_name=V).probabilities == alone.probabilities
    assert close([math.exp(v) for v in pooled_prior((), variant_name=V).log_prior], [0.125, 0.5, 0.125, 0.125, 0.125], 1e-15)


def test_a_pool_that_fits_the_value_in_force_makes_it_harder_to_move():
    agreeing = [("camera", 200, 20)]                 # a scope that fits 0.10
    prior = pooled_prior(agreeing, variant_name=V)
    assert math.exp(prior.log_prior[1]) > 0.5
    for a, b in itertools.product(range(0, 12), repeat=2):
        assert estimate(a, b, pool=agreeing, variant_name=V).log_odds < estimate(a, b, variant_name=V).log_odds


def test_the_order_of_the_pool_does_not_matter():
    pool = [("camera", 31, 4), ("word", 7, 9), ("camera", 120, 3), ("word", 2, 2), ("camera", 1, 0)]
    reference = estimate(4, 3, pool=pool, variant_name=V)
    for permutation in itertools.permutations(pool):
        assert estimate(4, 3, pool=list(permutation), variant_name=V) == reference


# ---- 7.5: the candidate --------------------------------------------------------------------------------------------

def _posterior(log_values, c, log_odds=5.0):
    """A Posterior with given log probabilities (for the order of ties) and odds (past the open odds by default)."""
    prior = pooled_prior((), in_force=c, variant_name=V)
    return plasticity.Posterior(c, 0, 0, tuple(log_values), tuple(math.exp(v) for v in log_values), log_odds, 0.2,
                                prior)


def test_ties_go_nearer_to_the_value_in_force_then_the_default_then_the_lower_index():
    low = math.log(0.01)
    # c = 3: 2 and 4 tie, both one step from c; 2 is nearer to the default (1)
    assert stage_one(_posterior([low, low, math.log(.4), low, math.log(.4)], 3)).leader == 2
    # c = 2: 0 and 4 tie, both two steps from c; 0 is nearer to the default
    assert stage_one(_posterior([math.log(.4), low, low, low, math.log(.4)], 2)).leader == 0
    # c = 1 (the default): 0 and 2 tie on every count but the index
    assert stage_one(_posterior([math.log(.4), low, math.log(.4), low, low], 1)).leader == 0
    # c = 0: 1 and 4 tie on probability; 1 is nearer to c
    assert stage_one(_posterior([low, math.log(.4), low, low, math.log(.4)], 0)).leader == 1
    # c = 4: 0 and 3 tie on probability; 3 is nearer to c, though 0 is nearer to the default
    assert stage_one(_posterior([math.log(.4), low, low, math.log(.4), low], 4)).leader == 3


def test_the_default_tie_break_never_decides_on_this_grid():
    """7.5's second tie-break (nearer to the default) is stated, and kept, but on this grid with the default at
    index 1 it never decides: two indices equally near c are c - k and c + k, and the lower is never farther from
    the default, so the third tie-break (the lower index) picks the same one."""
    for c in range(5):
        for k in range(1, 5):
            if c - k >= 0 and c + k <= 4:
                assert abs(c - k - 1) <= abs(c + k - 1)


def test_excluded_projections_are_skipped():
    post = estimate(5, 5, variant_name=V)                                     # order: 4, 3, 2, 0
    assert stage_one(post, excluded=[3]).to_index == 2        # 4 and 3 both project to 3
    assert stage_one(post, excluded=[3, 2]).to_index == 0
    assert stage_one(post, excluded=[0, 2, 3]) is None        # every projection excluded: no candidate
    assert plasticity.opens(post)                             # ... though the deficiency stands


def test_the_candidate_is_never_the_value_in_force_and_never_more_than_a_step_away():
    for a, b in itertools.product(range(0, 25), repeat=2):
        for c in range(5):
            for name in ("V1", "V4"):
                post = estimate(a, b, in_force=c, variant_name=name)
                delta = stage_one(post)
                if delta is None:
                    assert post.log_odds < LN4
                    continue
                step = 1 if name == "V4" else 2
                assert delta.to_index != c and abs(delta.to_index - c) <= step
                assert (delta.to_index - c) * (delta.leader - c) > 0        # the same direction as the leader
                assert post.probabilities[delta.leader] == max(p for i, p in enumerate(post.probabilities) if i != c)


# The registered gates (ARCHITECTURE 7.5, 7.6, 7.10; PREREGISTRATION Correction 35), with beta = 1e-9 nats, as
# (name, ln of the odds at the threshold, the sign of beta, the relation that makes the gate fire).
GATES = {"opens": (4, +1, ">"), "closes": (1, +1, "<="), "supported": (5, +1, ">"),
         "unsupported": (Fraction(1, 5), +1, "<="), "rolls back": (8, -1, ">=")}


def exact_threshold(odds, band_sign):
    """ln(odds) + band_sign * beta to 120 digits, beta being the registered float 1e-9 exactly."""
    with localcontext() as ctx:
        ctx.prec = 120
        return (Decimal(odds.numerator).ln() - Decimal(odds.denominator).ln() if isinstance(odds, Fraction)
                else Decimal(odds).ln()) + band_sign * Decimal(BAND)


def fires(gate, x):
    """Whether `gate` fires for the statistic x, by exact comparison of the float x with the exact threshold."""
    odds, sign, relation = GATES[gate]
    value, threshold = Decimal(x), exact_threshold(odds, sign)
    return {">": value > threshold, "<=": value <= threshold, ">=": value >= threshold}[relation]


def code_fires(gate, x, monkeypatch):
    flat = [math.log(.2)] * 5
    if gate == "opens":
        return plasticity.opens(_posterior(flat, 1, x))
    if gate == "closes":
        return plasticity.closes(_posterior(flat, 1, x))
    if gate in ("supported", "unsupported"):
        return stage_two(x) == gate
    with monkeypatch.context() as m:                  # regret() takes counts; the statistic is injected here
        m.setattr(plasticity, "regret_score", lambda *args: x)
        return plasticity.regret(0, (0, 0), (0, 0))


@pytest.mark.parametrize("gate", sorted(GATES))
def test_each_gate_at_its_threshold_on_both_sides(gate, monkeypatch):
    """Every float within 4 units in the last place of the exact threshold, the pre-band threshold, and points half
    a band either side: the code fires exactly when exact arithmetic says it must."""
    odds, sign, _ = GATES[gate]
    centre = float(exact_threshold(odds, sign))
    plain = float(exact_threshold(odds, 0))
    xs = [centre]
    for _ in range(4):
        xs = [math.nextafter(xs[0], -math.inf), *xs, math.nextafter(xs[-1], math.inf)]
    xs += [plain, math.nextafter(plain, -math.inf), math.nextafter(plain, math.inf), plain - BAND / 2,
           plain + BAND / 2, centre - BAND / 2, centre + BAND / 2]
    seen = set()
    for x in xs:
        expected = fires(gate, x)
        assert code_fires(gate, x, monkeypatch) is expected, (gate, x)
        seen.add(expected)
    assert seen == {True, False}                                          # both sides were tried


def test_every_gate_moves_less_than_without_the_band(monkeypatch):
    """At the pre-band threshold itself: a deficiency does not open, a forward test is not supported, and a
    deficiency closes, a forward test is unsupported and a profile is rolled back."""
    plain = {gate: float(exact_threshold(odds, 0)) for gate, (odds, _, _) in GATES.items()}
    assert not code_fires("opens", plain["opens"], monkeypatch)
    assert not code_fires("supported", plain["supported"], monkeypatch)
    for gate in ("closes", "unsupported", "rolls back"):
        assert code_fires(gate, plain[gate], monkeypatch), gate


def test_open_and_close_on_computed_odds():
    for a, b in itertools.product(range(0, 20), repeat=2):
        for c in range(5):
            post = estimate(a, b, in_force=c, variant_name=V)
            assert plasticity.opens(post) is fires("opens", post.log_odds)
            assert plasticity.closes(post) is fires("closes", post.log_odds)


# ---- 7.6, 7.7: the forward test, its floors and its martingale -------------------------------------------------------

PAIRS = [(c, to) for c in range(5) for to in range(5) if 1 <= abs(to - c) <= 2]
# One reading's predictive depends only on d = ones - zeros before it (7.2); past |d| = 60 it equals its limit to
# far below any threshold here, so d in this range covers every state a scope can be in.
D = range(-60, 61)


def predictive(e, d, y):
    """q_t of 7.2 for a reading y after readings with ones - zeros = d."""
    x = d * math.log((1 - e) / e)
    p = 1 / (1 + math.exp(-x)) if x >= 0 else math.exp(x) / (1 + math.exp(x))
    q = p * (1 - e) + (1 - p) * e
    return q if y else 1 - q


def increment(to, c, d, y):
    return math.log(predictive(GRID[to], d, y)) - math.log(predictive(GRID[c], d, y))


def doc_bound(to, c):
    """The per-reading bound 7.7 states: max(|ln(e_to/e_c)|, |ln((1 - e_to)/(1 - e_c))|)."""
    return max(abs(math.log(GRID[to] / GRID[c])), abs(math.log((1 - GRID[to]) / (1 - GRID[c]))))


def floor(c, to):
    """The fewest forward readings with which F can reach ln 5, from any state, by summing the one-step increments
    (F of a stretch depends only on d at naming and the stretch's ones and zeros: it is order-free)."""
    for k in range(1, 100):
        for d0 in D:
            for ones in range(k + 1):
                f, d = 0.0, d0
                for y in [1] * ones + [0] * (k - ones):
                    f, d = f + increment(to, c, d, y), d + (1 if y else -1)
                if f >= LN5:
                    return k
    raise AssertionError("no floor below 100")


def test_one_reading_moves_the_forward_score_by_at_most_its_one_step_increment():
    """7.7 statement 1 bounds one reading's effect by doc_bound. That is the limit as the scope's readings settle
    (|d| large), not a bound: at d = +-2 one reading moves F by up to about 10 % more (0.7377 > ln 2 from 0.05 to
    0.10; 1.1819 > ln 3 from 0.05 to 0.15). The module agrees with the one-step increment written out here."""
    for c, to in PAIRS:
        limit = doc_bound(to, c)
        tail = max(abs(increment(to, c, d, y)) for d in (-60, 60) for y in (0, 1))
        assert abs(tail - limit) <= 1e-9
        for a0, b0 in itertools.product(range(0, 26), repeat=2):
            for y, after in ((1, (a0 + 1, b0)), (0, (a0, b0 + 1))):
                assert abs(forward_score(to, c, (a0, b0), after) - increment(to, c, a0 - b0, y)) <= 1e-12
    assert max(increment(1, 0, d, 1) for d in D) == pytest.approx(0.737711, abs=1e-6)
    assert max(increment(2, 0, d, 1) for d in D) == pytest.approx(1.181937, abs=1e-6)


def test_the_floors_of_7_7():
    floors = {(c, to): floor(c, to) for c, to in PAIRS}
    assert min(floors.values()) == 2                                    # "at least two in every case"
    assert min(floors[1, to] for to in (2, 3)) == 3                     # "at least three for a move up from the default"
    # "at least thirty for a move from the default to 0.05": 30 from no reading, but 29 when the candidate is named
    # after the scope's first reading (which carries no information about e): l(0, 1) = ln 1/2 for every e.
    assert floors[1, 0] == 29
    assert forward_score(0, 1, (0, 1), (0, 30)) >= LN5 > forward_score(0, 1, (0, 1), (0, 29))
    assert forward_score(0, 1, (0, 0), (0, 30)) >= LN5 > forward_score(0, 1, (0, 0), (0, 29))
    assert floors == {(0, 1): 3, (0, 2): 2, (1, 0): 29, (1, 2): 4, (1, 3): 3, (2, 0): 14, (2, 1): 28, (2, 3): 6,
                      (2, 4): 3, (3, 1): 13, (3, 2): 26, (3, 4): 4, (4, 2): 8, (4, 3): 12}


def test_no_move_without_enough_forward_readings_whatever_named_it():
    """Exhaustive: for every pair within two steps, every state at naming (every d in D, and every count pair with
    up to 12 readings), and every forward stretch shorter than the floor, the forward test does not reach
    `supported`. The pool can name a candidate but never enters the forward score, so this holds whatever the other
    scopes show."""
    named = {(max(d, 0), max(-d, 0)) for d in D} | {(a, b) for a in range(13) for b in range(13) if a + b <= 12}
    for c, to in PAIRS:
        k = floor(c, to)
        for a0, b0 in named:
            for da in range(0, k):
                for db in range(0, k - da):
                    f = forward_score(to, c, (a0, b0), (a0 + da, b0 + db))
                    assert f < LN5 and stage_two(f) != "supported", (c, to, a0, b0, da, db)


def test_no_function_defaults_the_variant():
    for function in (pooled_prior, estimate):
        assert inspect.signature(function).parameters["variant_name"].default is inspect.Parameter.empty
    with pytest.raises(TypeError):
        estimate(1, 1)


def test_the_forward_score_takes_no_pool():
    assert list(inspect.signature(forward_score).parameters) == ["to_index", "from_index", "before", "after"]


def test_exp_forward_is_a_martingale_under_the_value_in_force():
    for c, to in PAIRS:
        for a, b in itertools.product(range(0, 15), repeat=2):
            p1 = lik(a + 1, b, E[c]) / lik(a, b, E[c])           # exact predictive of a one under c
            expected = float(p1) * math.exp(forward_score(to, c, (a, b), (a + 1, b))) + \
                float(1 - p1) * math.exp(forward_score(to, c, (a, b), (a, b + 1)))
            assert abs(expected - 1) <= 1e-12


def test_with_no_pool_the_odds_are_a_martingale_under_the_value_in_force():
    for c in range(5):
        for a, b in itertools.product(range(0, 12), repeat=2):
            p1 = float(lik(a + 1, b, E[c]) / lik(a, b, E[c]))
            now = math.exp(estimate(a, b, in_force=c, variant_name=V).log_odds)
            nxt = p1 * math.exp(estimate(a + 1, b, in_force=c, variant_name=V).log_odds) + \
                (1 - p1) * math.exp(estimate(a, b + 1, in_force=c, variant_name=V).log_odds)
            assert abs(nxt - now) <= 1e-9 * now


def test_the_forward_score_adds_over_stretches():
    for c, to in PAIRS:
        whole = forward_score(to, c, (2, 1), (9, 6))
        parts = forward_score(to, c, (2, 1), (5, 2)) + forward_score(to, c, (5, 2), (9, 6))
        assert abs(whole - parts) <= 1e-12
        assert forward_score(to, c, (4, 4), (4, 4)) == 0.0


def test_stage_two_bounds():
    assert stage_two(LN5) is None and stage_two(-LN5) == "unsupported"
    assert stage_two(0.0) is None and stage_two(100) == "supported" and stage_two(-100) == "unsupported"
    assert BAND == 1e-9 == registry.ENVELOPE.band == plasticity.BAND


# ---- 7.10: the regret check ----------------------------------------------------------------------------------------

def test_regret_is_the_forward_score_of_the_default_against_the_applied_value():
    for applied in (0, 2, 3, 4):
        for before, after in (((3, 1), (10, 2)), ((0, 0), (5, 5)), ((40, 2), (80, 3))):
            r = plasticity.regret_score(applied, before, after)
            assert abs(r - forward_by_hand(1, applied, before, after)) <= 1e-9
            assert plasticity.regret(applied, before, after) is fires("rolls back", r)
    assert plasticity.regret_score(1, (3, 3), (9, 4)) == 0.0              # the default against itself
    assert not plasticity.regret(1, (3, 3), (9, 4))
    # 0.30 applied, then twelve agreeing readings: the default wins by more than eight to one
    assert plasticity.regret_score(4, (5, 5), (17, 5)) >= LN8 and plasticity.regret(4, (5, 5), (17, 5))


def test_regret_takes_the_counts_at_apply_and_now_never_a_running_score():
    assert list(inspect.signature(plasticity.regret).parameters) == ["applied_index", "at_apply", "now"]
    assert list(inspect.signature(plasticity.regret_score).parameters) == ["applied_index", "at_apply", "now"]
    with pytest.raises(TypeError):
        plasticity.regret(LN8)                                           # the old running-score form is gone


def limit_excess(n):
    """The sign of exp(R) - 8, exactly, for 0.05 applied at (0, n) and three ones since. With x = e / (1 - e),
    L(a, b) = 1/2 (1 - e)^(a + b) (x^a + x^b), so exp(R) / 8 = f(x_10) / f(x_05) with f(x) = (1 + x^(n-3)) / (1 + x^n),
    and exp(R) - 8 has the sign of (1 + x1^(n-3))(1 + x0^n) - (1 + x0^(n-3))(1 + x1^n)
    = x1^(n-3) (1 - x1^3) - x0^(n-3) (1 - x0^3) + x0^(n-3) x1^(n-3) (x0^3 - x1^3): three terms of very different
    sizes, each computed to 60 digits with an exponent range wide enough for n = 10^6."""
    with localcontext() as ctx:
        ctx.prec, ctx.Emin, ctx.Emax = 60, -10**9, 10**9
        x1, x0 = Decimal(1) / 9, Decimal(1) / 19
        return (x1 ** (n - 3) * (1 - x1 ** 3) - x0 ** (n - 3) * (1 - x0 ** 3)
                + x0 ** (n - 3) * x1 ** (n - 3) * (x0 ** 3 - x1 ** 3))


def test_the_limit_excess_agrees_with_exact_fractions():
    for n in range(4, 60):
        exact = lik(3, n, E[1]) * lik(0, n, E[0]) / (lik(3, n, E[0]) * lik(0, n, E[1]))
        assert (exact > 8) is (limit_excess(n) > 0) is True


@pytest.mark.parametrize("agreeing", [20, 40, 80, 400, 10**6])
def test_the_regret_limit_case_rolls_back(agreeing):
    """0.05 applied after a long agreeing run, then three disagreements: R - ln 8 is positive but below 1e-16 (it
    tends to 0, since ln(0.10 / 0.05) = ln 2 and ln 8 = 3 ln 2), so the computed R falls on either side of ln 8 by
    rounding. The rule says roll back, and inside the band the code rolls back, one shot or pass by pass alike."""
    for at_apply, now, passes in (((0, agreeing), (3, agreeing), [(i, agreeing) for i in range(4)]),
                                  ((agreeing, 0), (agreeing, 3), [(agreeing, i) for i in range(4)])):
        assert limit_excess(agreeing) > 0                                 # exactly, R > ln 8: the rule rolls back
        assert plasticity.regret(0, at_apply, now)
        one_shot = plasticity.regret_score(0, at_apply, now)
        pieces = sum(plasticity.regret_score(0, x, y) for x, y in zip(passes, passes[1:]))
        assert abs(one_shot - LN8) < BAND and abs(pieces - LN8) < BAND
        assert (one_shot >= LN8 - BAND) is (pieces >= LN8 - BAND) is True


# ---- the variants ----------------------------------------------------------------------------------------------------

def test_variant_pool_strength():
    pool = [("camera", 30, 18), ("word", 25, 15)]                       # N = 88
    for name, m0 in (("V1", 16), ("V2", 8), ("V3", 32), ("V4", 16), ("V5", 16)):
        prior = pooled_prior(pool, kind="camera" if name == "V5" else None, variant_name=name)
        if name == "V5":
            assert prior.readings == 48 and prior.weight == pytest.approx(16 / 48, abs=1e-15)
            continue
        assert prior.weight == pytest.approx(m0 / 88, abs=1e-15)
        _, _, pi, post, _, _ = by_hand(2, 1, [(30, 18), (25, 15)], m0=m0)
        assert close([math.exp(v) for v in prior.log_prior], pi, 1e-12)
        assert close(estimate(2, 1, pool=pool, variant_name=name).probabilities, post, 1e-12)


def test_variant_step_one():
    delta = stage_one(estimate(5, 5, variant_name="V4"))
    assert (delta.leader, delta.to_index) == (4, 2)                     # 0.30 leads, one step: 0.15
    assert stage_one(estimate(5, 5, variant_name="V4"), excluded=[2]).to_index == 0
    assert stage_one(estimate(5, 5, variant_name="V4"), excluded=[2, 0]) is None


def test_variant_pool_within_kind():
    pool = [("camera", 30, 18), ("word", 200, 20), ("word", 0, 0)]
    camera = estimate(2, 1, pool=pool, kind="camera", variant_name="V5")
    assert camera.prior.scopes == 1 and camera.prior.readings == 48
    _, _, _, post, _, _ = by_hand(2, 1, [(30, 18)])
    assert close(camera.probabilities, post, 1e-12)
    word = estimate(2, 1, pool=pool, kind="word", variant_name="V5")
    _, _, _, post, _, _ = by_hand(2, 1, [(200, 20)])
    assert close(word.probabilities, post, 1e-12)
    with pytest.raises(ValueError, match="kind"):
        pooled_prior(pool, variant_name="V5")                             # V5 needs the scope's kind


def test_variant_equal_weight_pool():
    pool_counts = [(300, 30), (3, 2), (1, 0)]                           # one dense scope beside two sparse ones
    pool = [("camera", x, y) for x, y in pool_counts]
    prior = pooled_prior(pool, variant_name="V6")
    assert prior.weight == 1.0 and prior.scopes == 3
    lam, _, pi, post, _, _ = by_hand(2, 2, pool_counts, equal=True)
    # by hand: shares min(1, 16 / (3 n_j)) = 16/990, 1, 1
    assert close(prior.pool_scores, lam, 1e-9)
    assert close([math.exp(v) for v in prior.log_prior], pi, 1e-12)
    assert close(estimate(2, 2, pool=pool, variant_name="V6").probabilities, post, 1e-12)
    # an all-sparse pool: every share is 1 when each scope has at most m0 / |O| readings
    sparse = [("word", 2, 1), ("word", 1, 1)]
    assert pooled_prior(sparse, variant_name="V6").pool_scores == pytest.approx(
        [ell(2, 1, e) + ell(1, 1, e) for e in E], abs=1e-12)


# ---- hostile inputs --------------------------------------------------------------------------------------------------

HOSTILE_COUNTS = [-1, -10**6, float("nan"), float("inf"), True, False, 2.5, 3.0, "3", None, plasticity.MAX_COUNT + 1,
                  10**100, [1], Fraction(3, 1)]


def test_huge_counts_give_finite_numbers():
    """Scores far apart (thousands of nats) are combined without overflow: every exponential is of a difference
    that is at most 0."""
    for a, b in ((5000, 0), (10**6, 10), (plasticity.MAX_COUNT, 0), (plasticity.MAX_COUNT, plasticity.MAX_COUNT)):
        post = estimate(a, b, pool=[("camera", a, b), ("word", 10**9, 3)], variant_name=V)
        assert all(math.isfinite(v) for v in (*post.log_posterior, post.log_odds, post.mean))
        assert abs(math.fsum(post.probabilities) - 1) <= 1e-12
    assert estimate(5000, 0, variant_name=V).probabilities[0] == pytest.approx(1.0, abs=1e-12)


def test_max_count_is_the_stores_row_limit():
    assert plasticity.MAX_COUNT == store.MAX_ROW_LIMIT
    assert len(scores(plasticity.MAX_COUNT, plasticity.MAX_COUNT)) == 5          # the largest count is accepted


@pytest.mark.parametrize("bad", HOSTILE_COUNTS)
def test_hostile_counts_are_refused_with_a_sentence(bad):
    calls = [lambda: scores(bad, 1), lambda: scores(1, bad), lambda: estimate(bad, 0, variant_name=V),
             lambda: estimate(0, 0, pool=[("camera", bad, 1)], variant_name=V), lambda: estimate(0, 0, pool=[("word", 1, bad)], variant_name=V),
             lambda: forward_score(3, 1, (bad, 0), (5, 5)), lambda: forward_score(3, 1, (0, 0), (5, bad)),
             lambda: plasticity.regret_score(3, (0, bad), (5, 5)), lambda: plasticity.regret(3, (bad, 0), (5, 5))]
    for call in calls:
        with pytest.raises(ValueError, match=r"must be a whole number from 0 to \d+; got "):
            call()


@pytest.mark.parametrize("bad", [-1, 5, True, 1.0, float("nan"), "1", None])
def test_hostile_indices_are_refused(bad):
    calls = [lambda: estimate(1, 1, in_force=bad, variant_name=V), lambda: plasticity.terms(bad),
             lambda: forward_score(bad, 1, (0, 0), (1, 1)), lambda: forward_score(3, bad, (0, 0), (1, 1)),
             lambda: stage_one(estimate(5, 5, variant_name=V), excluded=[bad]), lambda: plasticity.regret_score(bad, (0, 0), (1, 1))]
    for call in calls:
        with pytest.raises(ValueError, match="must be a grid index of beliefs.reading_error"):
            call()


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf"), True, "2", None])
def test_hostile_scores_are_refused(bad):
    with pytest.raises(ValueError, match="must be a finite number of nats"):
        stage_two(bad)


@pytest.mark.parametrize("bad", [("camera", 1), ("radio", 1, 1), ("reference", 1, 1), "camera", None, (1, 1, 1)])
def test_hostile_pool_scopes_are_refused(bad):
    with pytest.raises(ValueError, match="A pool scope must be"):
        pooled_prior([bad], variant_name=V)


@pytest.mark.parametrize("bad", [(1,), (1, 2, 3), "12", None, 5])
def test_hostile_count_pairs_are_refused(bad):
    with pytest.raises(ValueError, match="must be a pair of counts"):
        forward_score(3, 1, bad, (5, 5))


def test_counts_that_go_backwards_are_refused():
    with pytest.raises(ValueError, match="only grow"):
        forward_score(3, 1, (5, 5), (9, 4))
    with pytest.raises(ValueError, match="only grow"):
        forward_score(3, 1, (5, 5), (4, 9))


def test_other_hostile_arguments():
    with pytest.raises(ValueError, match="not a registered variant"):
        estimate(1, 1, variant_name="V9")
    with pytest.raises(ValueError, match="kind must be"):
        pooled_prior((), kind="radio", variant_name=V)
    with pytest.raises(ValueError, match="must be a plasticity.Prior"):
        posterior(1, 1, prior=None)
    with pytest.raises(ValueError, match="must be a plasticity.Prior"):
        posterior(1, 1, prior="pi0")
    with pytest.raises(ValueError, match="needs a plasticity.Posterior"):
        stage_one(None)


# ---- the band: every gate against exact arithmetic over small ranges ------------------------------------------------

def _distance(ratio, threshold):
    """|ln ratio - ln threshold| to 50 digits, for an exact Fraction ratio."""
    with localcontext() as ctx:
        ctx.prec = 50
        return abs(Decimal(ratio.numerator).ln() - Decimal(ratio.denominator).ln() - Decimal(threshold).ln())


def _odds(a, b, c):
    """Omega with no pool, exactly."""
    base = prior0(c)
    return sum(base[i] * lik(a, b, E[i]) for i in range(5) if i != c) / (base[c] * lik(a, b, E[c]))


def _ratio(to, c, before, after):
    """exp(F) of `to` against `c` from `before` to `after`, exactly."""
    return lik(*after, E[to]) * lik(*before, E[c]) / (lik(*after, E[c]) * lik(*before, E[to]))


def test_the_deficiency_gates_agree_with_exact_arithmetic():
    inside = []
    for a, b in itertools.product(range(0, 31), repeat=2):
        for c in range(5):
            post, omega = estimate(a, b, in_force=c, variant_name=V), _odds(a, b, c)
            for threshold, code, exact in ((4, plasticity.opens(post), omega >= 4),
                                           (1, plasticity.closes(post), omega < 1)):
                if _distance(omega, threshold) < BAND:
                    inside.append((a, b, c, threshold))
                else:
                    assert code is exact, (a, b, c, threshold)
    # inside the band: only a scope with at most one reading, whose odds are exactly 1 (a first reading says
    # nothing about e: l(1, 0) = l(0, 1) = ln 1/2 for every e). An open deficiency there closes, the side that stops.
    assert sorted(inside) == sorted((a, b, c, 1) for a, b in ((0, 0), (0, 1), (1, 0)) for c in range(5))


def test_the_forward_gates_agree_with_exact_arithmetic_one_shot_and_pass_by_pass():
    named = [(a, b) for a in range(6) for b in range(6) if a + b <= 5]
    for c, to in PAIRS:
        for a0, b0 in named:
            for da in range(0, 11):
                for db in range(0, 11 - da):
                    after = (a0 + da, b0 + db)
                    ratio = _ratio(to, c, (a0, b0), after)
                    exact = "supported" if ratio >= 5 else "unsupported" if ratio <= Fraction(1, 5) else None
                    assert min(_distance(ratio, 5), _distance(1 / ratio, 5)) >= BAND   # nothing here is in the band
                    one_shot = stage_two(forward_score(to, c, (a0, b0), after))
                    path = [(a0 + i, b0) for i in range(da + 1)] + [(a0 + da, b0 + j) for j in range(1, db + 1)]
                    by_pass = stage_two(sum(forward_score(to, c, x, y) for x, y in zip(path, path[1:])))
                    assert one_shot == exact == by_pass, (c, to, a0, b0, after)


def test_the_regret_gate_agrees_with_exact_arithmetic_and_only_the_limit_case_is_in_the_band():
    inside = []
    for applied in (0, 2, 3, 4):
        for a0, b0 in itertools.product(range(0, 25), repeat=2):
            for da in range(0, 5):
                for db in range(0, 5 - da):
                    at_apply, now = (a0, b0), (a0 + da, b0 + db)
                    ratio = _ratio(1, applied, at_apply, now)
                    code = plasticity.regret(applied, at_apply, now)
                    if abs(float(ratio) / 8 - 1) < 1e-6 and _distance(ratio, 8) < BAND:
                        inside.append((applied, at_apply, now, ratio > 8, code))
                    else:
                        assert code is (ratio >= 8), (applied, at_apply, now)
    # every state inside the band is the limit case: 0.05 applied, three readings of the minority value after a run
    # of at least 13 more of the other; exactly it lies above ln 8, so the rule and the code both roll back
    assert inside
    for applied, (a0, b0), (a1, b1), above, code in inside:
        assert applied == 0 and above and code
        assert {(a1 - a0, b1 - b0), (b1 - b0, a1 - a0)} == {(3, 0), (0, 3)}
        assert (a1 - a0 == 3 and b0 - a0 >= 13) or (b1 - b0 == 3 and a0 - b0 >= 13)


# ---- the pool, further -----------------------------------------------------------------------------------------------

@pytest.mark.parametrize("c", range(5))
def test_the_pooled_prior_for_every_value_in_force(c):
    counts = [(30, 18), (25, 15)]
    _, w, pi, post, omega, mean = by_hand(2, 1, counts, c=c)
    prior = pooled_prior(POOL_E, in_force=c, variant_name=V)
    assert prior.in_force == c and prior.weight == pytest.approx(w, abs=1e-15)
    assert close([math.exp(v) for v in prior.log_prior], pi, 1e-12)
    result = estimate(2, 1, pool=POOL_E, in_force=c, variant_name=V)
    assert close(result.probabilities, post, 1e-12)
    assert abs(result.log_odds - math.log(omega)) <= 1e-9 and abs(result.mean - mean) <= 1e-12


def test_the_equal_weight_pool_drops_a_scope_with_no_reading():
    pool = [("camera", 300, 30), ("word", 0, 0), ("camera", 1, 0)]
    prior = pooled_prior(pool, variant_name="V6")
    assert prior.scopes == 2 and prior.readings == 331                   # |O| = 2: the empty scope is not counted
    lam, _, pi, post, _, _ = by_hand(4, 1, [(300, 30), (1, 0)], equal=True)   # shares 16/660 and 1
    assert close(prior.pool_scores, lam, 1e-9)
    assert close([math.exp(v) for v in prior.log_prior], pi, 1e-12)
    assert close(estimate(4, 1, pool=pool, variant_name="V6").probabilities, post, 1e-12)


def test_the_within_kind_pool_with_no_scope_of_the_kind_is_the_scope_alone():
    pool = [("camera", 30, 18), ("camera", 25, 15)]
    prior = pooled_prior(pool, kind="word", variant_name="V5")
    assert (prior.weight, prior.scopes, prior.readings) == (0.0, 0, 0)
    assert estimate(2, 1, pool=pool, kind="word", variant_name="V5").probabilities == \
        estimate(2, 1, kind="word", variant_name="V5").probabilities


# ---- precision at large counts ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("top, bound", [(10**3, 1e-12), (10**6, 1e-9), (10**9, 1e-6), (10**12, 2e-3)])
def test_scores_against_60_digit_arithmetic_at_large_counts(top, bound):
    """The module docstring's tolerance: about 1e-9 nats at a million readings, about 1e-3 at MAX_COUNT. Bounded
    here with margin against the same model at 60 digits (the grid values as the floats the code uses)."""
    grid = [Decimal(e) for e in GRID]
    rng = random.Random(top)
    cases = [(rng.randint(0, top), rng.randint(0, top)) for _ in range(12)] + \
        [(rng.randint(0, top), rng.randint(0, max(1, top // 1000))) for _ in range(6)] + [(top, 0), (top, top)]
    for a, b in cases:
        for i, value in enumerate(scores(a, b)):
            assert abs(Decimal(value) - ell_60(a, b, grid[i])) <= Decimal(bound), (a, b, i)


def test_thresholds_are_rounded_toward_the_side_that_keeps_comparisons_exact():
    """plasticity._threshold gives the largest float at or below the exact threshold (for > and <=) or the
    smallest at or above it (for >=), for any odds, not only the registered ones."""
    for odds in [*range(2, 40), Fraction(1, 5), Fraction(1, 8)]:
        for sign in (-1, 0, 1):
            exact = exact_threshold(odds, sign)
            argument = Decimal(odds.numerator) / Decimal(odds.denominator) if isinstance(odds, Fraction) else odds
            down = plasticity._threshold(argument, sign, False)
            up = plasticity._threshold(argument, sign, True)
            assert Decimal(down) <= exact < Decimal(math.nextafter(down, math.inf)), (odds, sign)
            assert Decimal(math.nextafter(up, -math.inf)) < exact <= Decimal(up), (odds, sign)
