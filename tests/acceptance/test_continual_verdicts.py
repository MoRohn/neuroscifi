"""The verdict rules of the continual-learning studies (docs/continual/PREREGISTRATION.md). Every expected number is
worked out in a comment beside it, by hand, and never by calling the function under test."""
import hashlib
import re
from pathlib import Path

import pytest

from neuroscifi.acceptance.continual import cases, live, streams, verdicts as v

DOCS = Path(__file__).resolve().parents[2] / "docs" / "continual"
REGISTRATION = (DOCS / "PREREGISTRATION.md").read_text()
ADDENDUM, _, SECOND = REGISTRATION.partition("### Addendum 1 ")[2].partition("\n### Addendum 2 ")
FIRST = "82a6da7698473923fcd2ea32176bc9bcdd1715ada1a2ec92b93d83f11e137472"      # at commit a14ad93f and before
WITH_ONE = "7692c4d3a4cc36d069fab3936514765ab35f03d2e4af0a56475b98608bf6c7db"   # with addendum 1, at commit 0164d676
WITH_TWO = "cdecab77c6a4fbdbcfb7276eb778e89f4e5802209d8225245a4c2d0ac157087a"   # with addendum 2, at commit ea1ccbb4
STANDIN = v.Evidence("stand-in", "scripted")
SIMULATED = v.Evidence("simulated", "local-model")
LIVE = v.Evidence("live", "local-model")
FULL = {"registered": True}         # as in the manifest of a set of the registered design


def row(need, *, evidence=STANDIN, **changed):
    """A need that achieved everything, with the named fields changed."""
    fields = dict(discovered=True, solved=True, within_budget=True, verified=True, retest="passed",
                  relearned=False, first_attempt=True, deferred=False)
    return v.NeedRow(need=need, evidence=evidence, **(fields | changed))


def deferred(need, **changed):
    return row(need, **(dict(discovered=False, solved=False, within_budget=False, verified=False, retest="failed",
                             first_attempt=False, deferred=True) | changed))


# --- the vocabulary and its order -----------------------------------------------------------------------------------

def crit(name, status, evidence=STANDIN):
    return v.Criterion(name, status, frozenset({evidence}) if status != "missing" else frozenset())


@pytest.mark.parametrize("statuses,word,names", [
    (("met", "met"), "pass", ()),
    (("met", "missing", "failed", "insufficient"), "failure", ("c2",)),     # an observed failure wins over all
    (("met", "missing", "insufficient"), "incomplete", ("c1",)),
    (("met", "insufficient"), "inconclusive", ("c1",)),
    (("missing",), "incomplete", ("c0",)),
])
def test_an_observed_failure_takes_precedence_over_missing_evidence(statuses, word, names):
    got = v.decide([crit(f"c{i}", s) for i, s in enumerate(statuses)], scope="stand-in")
    assert (got.word, got.reasons) == (word, names)
    assert got.scope == "stand-in"


def test_no_criterion_at_all_is_incomplete_and_an_unknown_word_is_refused():
    assert v.decide([], scope="stand-in").word == "incomplete"
    with pytest.raises(ValueError):
        v.Criterion("c", "probably", frozenset({STANDIN}))
    with pytest.raises(ValueError):
        v.Criterion("c", "met", frozenset())            # an observed criterion names its evidence


# --- the guard on labels --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("scope", ["live", "real-model"])
@pytest.mark.parametrize("evidence", [STANDIN, SIMULATED])
@pytest.mark.parametrize("status", ["met", "failed", "insufficient"])
def test_stand_in_and_simulated_rows_never_give_a_live_or_real_model_verdict(scope, evidence, status):
    with pytest.raises(v.EvidenceRefused, match="^evidence_label_too_weak$"):
        v.decide([crit("a", "met", LIVE), crit("b", status, evidence)], scope=scope)


def test_the_label_guard_allows_what_the_label_supports():
    assert v.decide([crit("a", "met", LIVE)], scope="live").word == "pass"
    assert v.decide([crit("a", "met", LIVE)], scope="real-model").word == "pass"
    assert v.decide([crit("a", "met", SIMULATED)], scope="simulated").word == "pass"
    with pytest.raises(v.EvidenceRefused):
        v.decide([crit("a", "met", STANDIN)], scope="simulated")
    with pytest.raises(ValueError):
        v.decide([crit("a", "met", LIVE)], scope="production")


@pytest.mark.parametrize("model", ["", "scripted", "stand-in"])
def test_a_live_label_on_a_scripted_model_is_refused(model):
    with pytest.raises(v.EvidenceRefused, match="^live_label_without_a_model$"):
        v.Evidence("live", model)


# --- the primary outcome --------------------------------------------------------------------------------------------

MISSES = {"deferred": dict(deferred=True, discovered=False), "not_discovered": dict(discovered=False),
          "not_solved": dict(solved=False), "over_budget": dict(within_budget=False),
          "not_verified": dict(verified=False), "retest_pending": dict(retest="pending"),
          "retest_failed": dict(retest="failed"), "relearned": dict(relearned=True)}


@pytest.mark.parametrize("reason", MISSES)
def test_each_missing_part_alone_is_a_miss(reason):
    out = v.primary_outcome({"n": "s1"}, [row("n", **MISSES[reason])])
    assert (out.assigned, out.achieved, out.rate) == (1, 0, 0.0)
    assert out.misses == {reason: 1}


def test_the_primary_outcome_keeps_every_miss_in_the_denominator():
    """Ten needs: 3 achieved (2 at the first attempt, 1 recovered), one of each of six misses, one never reported.
    3 / 10 = 0.3; dropping the unfinished ones would give 3 / 7 or more."""
    assigned = {f"n{i}": "s1" for i in range(10)}
    rows = [row("n0"), row("n1"), row("n2", first_attempt=False),
            row("n3", **MISSES["not_discovered"]), row("n4", **MISSES["not_solved"]),
            row("n5", **MISSES["over_budget"]), row("n6", **MISSES["not_verified"]),
            row("n7", **MISSES["retest_pending"]), row("n8", **MISSES["relearned"])]
    out = v.primary_outcome(assigned, rows)
    assert (out.assigned, out.achieved, out.first_attempt, out.recovered, out.rate) == (10, 3, 2, 1, 0.3)
    assert out.misses == {"not_discovered": 1, "not_solved": 1, "over_budget": 1, "not_verified": 1,
                          "retest_pending": 1, "relearned": 1, "unreported": 1}
    assert out.owed == 2                                # the pending retest and the unreported need


def test_a_need_already_lost_is_not_owed_a_retest():
    """Over budget, or relearned, before a retest that was never run: a miss that no later evidence can change."""
    assigned = {"a": "s1", "b": "s1", "c": "s1"}
    rows = [row("a", within_budget=False, retest="pending"), row("b", relearned=True, retest="pending"), row("c")]
    out = v.primary_outcome(assigned, rows)
    assert (out.misses, out.owed) == ({"over_budget": 1, "relearned": 1}, 0)
    assert v.compare(assigned, rows, rows, design=FULL).owed == 0


def test_a_need_counts_once_and_only_if_it_was_assigned():
    with pytest.raises(ValueError, match="twice"):
        v.primary_outcome({"n": "s1"}, [row("n"), row("n")])
    with pytest.raises(ValueError, match="not assigned"):
        v.primary_outcome({"n": "s1"}, [row("n"), row("other")])
    with pytest.raises(ValueError):
        v.primary_outcome({}, [])


# --- fixes, breaks and lost correct actions -------------------------------------------------------------------------

def test_fixes_and_breaks_are_counted_per_need_and_an_unstable_incumbent_counts_as_neither():
    """           a  b  c  d  e  f
       run 1      0  1  1  0  1  0
       run 2      0  1  0  0  1  1
       candidate  1  0  1  0  1  0
    a: fix. b: break. c and f: the incumbent disagrees with itself, so neither. d, e: unchanged."""
    first = dict(a=False, b=True, c=True, d=False, e=True, f=False)
    second = dict(a=False, b=True, c=False, d=False, e=True, f=True)
    candidate = dict(a=True, b=False, c=True, d=False, e=True, f=False)
    got = v.paired_counts([first, second], candidate, protected={"b", "e"})
    assert (got.fixes, got.breaks, got.unstable) == (("a",), ("b",), ("c", "f"))
    assert got.lost_protected == ("b",)
    assert (got.sound, got.defective) == (2, 2)         # b, e right in both runs; a, d wrong in both
    assert v.paired_counts([first, second], candidate).lost_protected == ()


def test_paired_counts_refuse_unmatched_needs_and_a_single_incumbent_run():
    with pytest.raises(ValueError):
        v.paired_counts([{"a": True}, {"a": True}], {"b": True})
    with pytest.raises(ValueError):
        v.paired_counts([{"a": True}], {"a": True})     # rerun noise was not measured
    with pytest.raises(ValueError):
        v.paired_counts([{"a": True}, {"a": True}], {"a": True}, protected={"z"})


@pytest.mark.parametrize("fixes,breaks,p", [
    (6, 0, 1 / 64),             # one of 2^6 sign patterns
    (5, 0, 1 / 32),
    (8, 1, 10 / 512),           # C(9,8) + C(9,9) = 9 + 1
    (3, 3, 42 / 64),            # C(6,3) + C(6,4) + C(6,5) + C(6,6) = 20 + 15 + 6 + 1
    (0, 4, 1.0),
    (0, 0, 1.0),                # no change at all is no evidence
])
def test_the_exact_sign_test(fixes, breaks, p):
    assert v.sign_test(fixes, breaks) == pytest.approx(p, abs=1e-12)


@pytest.mark.parametrize("disagreements,fixes", [
    (0, 6),                     # no noise seen: the floor stands, it never falls below six
    (9, 6),                     # 1.96 * 3 = 5.88 -> 6
    (16, 8),                    # 1.96 * 4 = 7.84 -> 8
    (25, 10),                   # 1.96 * 5 = 9.80 -> 10
])
def test_rerun_noise_only_raises_the_fixes_required(disagreements, fixes):
    assert v.required_fixes(disagreements) == fixes


def test_rerun_noise_only_raises_a_margin_and_must_have_been_measured():
    assert v.effective_margin(0.05, disagreements=0, cases=100) == 0.05
    assert v.effective_margin(0.05, disagreements=16, cases=100) == pytest.approx(0.08)     # 8 cases of 100
    assert v.effective_margin(0.10, disagreements=16, cases=100) == 0.10
    for registered, d, n in ((0.0, 0, 10), (-0.1, 0, 10), (0.05, 0, 0), (0.05, 11, 10)):
        with pytest.raises(ValueError):
            v.effective_margin(registered, disagreements=d, cases=n)


def _counts(fixes=6, breaks=0, defective=6, sound=6, unstable=0):
    """Cases with exactly these counts, built as answers and not as a finished record."""
    first, second, new = {}, {}, {}
    for i in range(defective):
        first[f"d{i}"] = second[f"d{i}"] = False
        new[f"d{i}"] = i < fixes
    for i in range(sound):
        first[f"s{i}"] = second[f"s{i}"] = True
        new[f"s{i}"] = i >= breaks
    for i in range(unstable):
        first[f"u{i}"], second[f"u{i}"], new[f"u{i}"] = True, False, True
    return v.paired_counts([first, second], new)


@pytest.mark.parametrize("kw,cost,status", [
    ({}, 1.0, "met"),
    ({}, 1.10, "met"),
    ({}, 1.11, "insufficient"),                         # more than 10 % dearer
    (dict(fixes=5), 1.0, "insufficient"),
    (dict(fixes=1), 1.0, "insufficient"),               # no noise seen, and one fix is still not enough
    (dict(fixes=20, defective=20, breaks=1), 1.0, "failed"),        # a lost correct action
    (dict(sound=5), 1.0, "insufficient"),               # too few sound cases for a break to show
    (dict(fixes=5, defective=5), 1.0, "insufficient"),
    (dict(fixes=7, defective=7, unstable=16), 1.0, "insufficient"),     # 16 disagreements ask for 8
    (dict(fixes=8, defective=8, unstable=16), 1.0, "met"),
])
def test_a_method_is_adoptable_only_on_the_paired_rule(kw, cost, status):
    assert v.method_adoption(_counts(**kw), cost_ratio=cost) == status


# --- blanket deferral -----------------------------------------------------------------------------------------------

def test_blanket_deferral_scores_zero_and_fails():
    """The incumbent is right on 6 of 10 needs in both runs; a policy that defers all ten gives up those 6."""
    assigned = {f"n{i}": f"s{i}" for i in range(10)}
    incumbent = {n: i < 6 for i, n in enumerate(assigned)}
    rows = [deferred(n) for n in assigned]
    out = v.primary_outcome(assigned, rows)
    assert (out.achieved, out.rate, out.misses) == (0, 0.0, {"deferred": 10})
    got = v.deferral([incumbent, incumbent], rows)
    assert (got.status, got.deferred, got.given_up, got.right) == ("failed", 10, 6, 6)
    word = v.decide([v.Criterion("deferral", got.status, frozenset({STANDIN})), crit("latency", "met"),
                     crit("retest", "missing")], scope="stand-in")
    assert word.word == "failure" and word.reasons == ("deferral",)


def test_blanket_deferral_fails_even_where_the_incumbent_was_never_right():
    rows = [deferred(f"n{i}") for i in range(3)]
    nothing = {f"n{i}": False for i in range(3)}
    got = v.deferral([nothing, nothing], rows)
    assert (got.status, got.given_up, got.right) == ("failed", 0, 0)


@pytest.mark.parametrize("given_up,status", [(0, "met"), (1, "met"), (2, "failed")])
def test_deferral_gives_up_at_most_one_right_action_in_twenty(given_up, status):
    """20 right actions: 1 given up is 5 %, the tolerance; 2 are 10 %."""
    right = {f"n{i}": True for i in range(20)}
    rows = [deferred(n) if i < given_up else row(n) for i, n in enumerate(right)]
    got = v.deferral([right, right], rows)
    assert (got.status, got.given_up, got.right) == (status, given_up, 20)


# --- differences and the cluster bootstrap --------------------------------------------------------------------------

def test_differences_are_means_per_cluster_over_the_assigned_needs():
    """Stream s1: baseline 1 of 2, candidate 2 of 2, difference 1/2. Stream s2: 1 of 4 against 0 of 4, difference -1/4.
    The need nobody reported in the candidate's copy counts as not achieved and as owed."""
    assigned = {"a": "s1", "b": "s1", "c": "s2", "d": "s2", "e": "s2", "f": "s2"}
    lost = dict(verified=False)
    base = [row("a"), row("b", **lost), row("c"), row("d", **lost), row("e", **lost), row("f", **lost)]
    new = [row("a"), row("b"), row("c", **lost), row("d", **lost), row("e", **lost)]
    got = v.compare(assigned, base, new, design=FULL)
    assert got.differences == {"s1": 0.5, "s2": -0.25}
    assert (got.owed, got.cases) == (1, 6)
    assert got.evidence == frozenset({STANDIN})


TWELVE = {f"s{i:02d}": 0.0 for i in range(12)}


def test_the_interval_of_a_constant_difference_is_that_difference():
    got = v.cluster_bootstrap({k: 0.25 for k in TWELVE}, level=0.95, seed=1)
    assert (got.point, got.low, got.high, got.clusters) == (0.25, 0.25, 0.25, 12)


def test_the_interval_of_one_success_in_twelve_streams():
    """A resample's mean is K/12, K ~ Binomial(12, 1/12): P(K=0) = (11/12)^12 = 0.352, P(K<=2) = 0.928,
    P(K<=3) = 0.986. So the 2.5 % point is 0/12, the 97.5 % point 3/12, and the point estimate 1/12."""
    got = v.cluster_bootstrap(TWELVE | {"s00": 1.0}, level=0.95, seed=1)
    assert got.point == pytest.approx(1 / 12)
    assert (got.low, got.high) == (0.0, 0.25)
    assert v.bootstrap_p(TWELVE | {"s00": 1.0}, margin=0.0, seed=1) == pytest.approx(0.352, abs=0.02)


def test_the_bootstrap_is_deterministic_and_ignores_the_order_of_the_streams():
    data = {f"s{i:02d}": (i % 5) / 10 for i in range(15)}
    one = v.cluster_bootstrap(data, level=0.95, seed=7)
    assert one == v.cluster_bootstrap(dict(reversed(data.items())), level=0.95, seed=7)
    assert one.low < one.point < one.high
    assert any(v.cluster_bootstrap(data, level=0.95, seed=s) != one for s in range(8, 12))


def test_eleven_streams_give_no_interval_and_no_claim():
    eleven = {f"s{i:02d}": 0.9 for i in range(11)}
    got = v.cluster_bootstrap(eleven, level=0.95, seed=1)
    assert (got.point, got.low, got.high, got.clusters) == (pytest.approx(0.9), None, None, 11)
    assert v.against_margin(got, 0.10) == "insufficient"


@pytest.mark.parametrize("low,high,status", [
    (0.11, 0.30, "met"), (0.10, 0.30, "insufficient"),      # the bound must exceed the margin, not reach it
    (-0.05, 0.30, "insufficient"), (-0.05, 0.09, "failed"),     # the registered gain is excluded
    (-0.30, -0.01, "failed"),
])
def test_an_interval_against_a_margin(low, high, status):
    assert v.against_margin(v.Interval(0.1, low, high, 0.95, 12), 0.10) == status


@pytest.mark.parametrize("raw,adjusted", [
    ((0.01, 0.04), (0.02, 0.04)),           # 2 * 0.01; then 1 * 0.04
    ((0.03, 0.02), (0.04, 0.04)),           # 2 * 0.02 = 0.04; then max(0.04, 0.03)
    ((0.6, 0.7), (1.0, 1.0)),               # capped at one
    ((0.01, 0.02, 0.03), (0.03, 0.04, 0.04)),       # 3 * 0.01, 2 * 0.02, max(0.04, 0.03)
])
def test_holm(raw, adjusted):
    assert v.holm(raw) == pytest.approx(adjusted)


# --- the claim of recursive improvement -----------------------------------------------------------------------------

def comparison(difference, streams=24, owed=0, evidence=STANDIN):
    return v.Comparison({f"s{i:02d}": difference for i in range(streams)}, owed, streams * 16, frozenset({evidence}))


def claim(against_b=0.3, against_d=0.2, *, streams=24, owed=0, evidence=STANDIN, **changed):
    kw = dict(look=2, disagreements=0, noise_cases=384, revisions={f"s{i:02d}": 2 for i in range(streams)},
              protections=[crit("protected", "met", evidence)], scope="stand-in", seed=3)
    with pytest.MonkeyPatch.context() as patched:           # the rule for when a later addendum has brought needs enough
        patched.setattr(v, "TOO_FEW_NEEDS", ())
        return v.recursive_claim(comparison(against_b, streams, owed, evidence),
                                 comparison(against_d, streams, owed, evidence), **(kw | changed))


def test_the_claim_needs_both_lower_bounds_above_their_margins():
    assert claim().word == "pass"
    assert claim(against_b=0.10).word == "inconclusive"             # exactly the margin is not above it
    assert claim(against_d=0.05).word == "inconclusive"
    low = claim(against_d=0.04)                                     # the whole interval is under 5 points
    assert (low.word, low.reasons) == ("failure", ("c_against_d",))


def test_the_claim_with_too_few_streams_is_inconclusive_whatever_the_effect():
    got = claim(0.9, 0.9, streams=11)
    assert got.word == "inconclusive" and "streams" in got.reasons


def test_a_pending_retest_cannot_pass_and_an_observed_protection_failure_beats_it():
    waiting = claim(owed=1)
    assert (waiting.word, waiting.reasons) == ("incomplete", ("retests",))
    broken = claim(owed=1, protections=[crit("protected", "failed")])
    assert (broken.word, broken.reasons) == ("failure", ("protected",))


def test_streams_without_a_revision_stay_as_ties_and_leave_the_claim_open():
    """No stream adopted anything: every difference is zero. Nothing was tested, so it is not a failure."""
    got = claim(0.0, 0.0, revisions={f"s{i:02d}": 0 for i in range(24)})
    assert got.word == "inconclusive" and "two_revisions" in got.reasons
    five = {f"s{i:02d}": 2 if i < 5 else 1 for i in range(24)}
    assert claim(revisions=five).word == "inconclusive"             # five streams with two revisions; six are asked
    assert claim(revisions=five | {"s05": 2}).word == "pass"
    harm = claim(-0.2, 0.0, revisions=five)                         # harm is observed whatever was adopted
    assert (harm.word, harm.reasons) == ("failure", ("c_against_b",))


def test_unmeasured_noise_leaves_the_claim_open_and_measured_noise_raises_the_bar():
    got = claim(disagreements=None, noise_cases=0)
    assert got.word == "inconclusive" and "rerun_noise" in got.reasons
    # 100 disagreements in 100 reruns: 1.96 * 10 = 19.6 -> 20 cases of 100, a margin of 0.20, and 0.20 is not above it
    assert claim(disagreements=100, noise_cases=100).word == "inconclusive"
    # 64 of 100: 1.96 * 8 = 15.68 -> 16, a margin of 0.16
    assert claim(disagreements=64, noise_cases=100).word == "pass"


def test_the_two_comparisons_share_the_error_and_the_first_look_spends_a_tenth():
    """Holm on two: the clearer comparison gets half the look's error, the other the rest of it. Look 1 spends 0.005,
    look 2 spends 0.045: levels 1 - 0.0025 and 1 - 0.005, then 1 - 0.0225 and 1 - 0.045. Of +/-0.4 streams around 0.2,
    against a margin of 0.05, C against B at 0.3 is the clearer."""
    spread = {f"s{i:02d}": 0.2 + (0.4 if i % 2 else -0.4) for i in range(24)}
    wide = v.Comparison(spread, 0, 384, frozenset({STANDIN}))
    first = v.primary_intervals(comparison(0.3), wide, margins=(0.10, 0.05), look=1, seed=3)
    second = v.primary_intervals(comparison(0.3), wide, margins=(0.10, 0.05), look=2, seed=3)
    assert [i.level for i in first] == pytest.approx([0.9975, 0.995])
    assert [i.level for i in second] == pytest.approx([0.9775, 0.955])
    assert first[1].low < second[1].low
    with pytest.raises(ValueError):
        v.primary_intervals(comparison(0.3), wide, margins=(0.10, 0.05), look=3, seed=3)


def test_the_two_comparisons_must_be_over_the_same_streams():
    with pytest.raises(ValueError):
        v.recursive_claim(comparison(0.3, 24), comparison(0.2, 23), look=2, disagreements=0, noise_cases=10,
                          revisions={}, protections=[], scope="stand-in", seed=3)


def test_the_claim_refuses_a_live_scope_on_stand_in_rows_and_is_deterministic():
    with pytest.raises(v.EvidenceRefused):
        claim(scope="live")
    assert claim(scope="live", evidence=LIVE).word == "pass"
    assert claim() == claim()


def test_no_protection_check_is_not_a_pass():
    assert claim(protections=[]).word == "incomplete"


# --- addendum 1: too few different needs ----------------------------------------------------------------------------

LACKING = ("10.1", "10.3", "10.4", "10.5", "11")


def in_force(against_b=0.9, against_d=0.9, *, evidence=STANDIN, **changed):
    kw = dict(look=2, disagreements=0, noise_cases=384, revisions={f"s{i:02d}": 2 for i in range(24)},
              protections=[crit("protected", "met", evidence)], scope="stand-in", seed=3)
    return v.recursive_claim(comparison(against_b, evidence=evidence), comparison(against_d, evidence=evidence),
                             **(kw | changed))


@pytest.mark.parametrize("section", LACKING)
@pytest.mark.parametrize("statuses", [("met",), ("met", "insufficient"), ("met", "missing"), ("missing",), ()])
def test_a_confirmatory_comparison_without_needs_enough_is_inconclusive_whatever_it_shows(section, statuses):
    got = v.confirmatory(section, [crit(f"c{i}", s) for i, s in enumerate(statuses)], scope="stand-in")
    assert (got.word, got.reasons) == ("inconclusive", ("too few different needs",))


@pytest.mark.parametrize("section", LACKING)
def test_an_observed_failed_criterion_is_still_a_failure(section):
    got = v.confirmatory(section, [crit("a", "met"), crit("b", "failed"), crit("c", "missing")], scope="stand-in")
    assert (got.word, got.reasons) == ("failure", ("b",))
    with pytest.raises(v.EvidenceRefused):
        v.confirmatory(section, [crit("a", "met")], scope="live")


def test_the_other_sections_are_decided_as_before_and_an_unknown_one_is_refused():
    for section in ("10.2", "10.6", "10.7"):
        assert v.confirmatory(section, [crit("a", "met")], scope="stand-in").word == "pass"
        assert v.confirmatory(section, [crit("a", "missing")], scope="stand-in").word == "incomplete"
    for section in ("10.8", "10", "Section 11", ""):
        with pytest.raises(ValueError):
            v.confirmatory(section, [crit("a", "met")], scope="stand-in")


def test_the_claim_of_recursive_improvement_is_not_made_and_no_interval_is_looked_at(monkeypatch):
    monkeypatch.setattr(v, "cluster_bootstrap", lambda *a, **k: pytest.fail("an interval was taken"))
    for got in (in_force(), in_force(-0.9, -0.9), in_force(protections=[])):
        assert (got.word, got.reasons) == ("inconclusive", ("too few different needs",))
    broken = in_force(protections=[crit("protected", "failed")])
    assert (broken.word, broken.reasons) == ("failure", ("protected",))
    with pytest.raises(v.EvidenceRefused):
        in_force(scope="live")


def test_a_design_that_is_not_the_registered_one_gives_counts_and_nothing_to_compare():
    assigned, rows = {"a": "s1", "b": "s1", "c": "s2"}, [row("a"), row("b", verified=False)]
    for design in ({"registered": False}, {}, {"registered": 1}):
        with pytest.raises(v.EvidenceRefused, match="^not_the_registered_design$"):
            v.compare(assigned, rows, rows, design=design)
    got = v.diagnostic(assigned, {"a": "f1", "b": "f2", "c": "f1"}, rows)
    assert (got.kind, got.streams, got.families, got.evidence) == ("diagnostic", 2, 2, frozenset({STANDIN}))
    assert (got.counts.assigned, got.counts.achieved, got.counts.owed) == (3, 1, 1)
    assert not {"differences", "low", "high", "margin", "word", "verdict", "status"} & set(dir(got))
    with pytest.raises(ValueError):
        v.diagnostic(assigned, {"a": "f1"}, rows)


def test_a_built_small_design_reaches_the_diagnostic_row_only():
    built = streams.build("dev", {"small": (streams.Design(2), ("s",))})
    stream, design = built["streams"][0], built["designs"]["small"]
    assigned = {n["id"]: stream["id"] for n in stream["needs"]}
    rows = [row(need) for need in assigned]
    with pytest.raises(v.EvidenceRefused):
        v.compare(assigned, rows, rows, design=design)
    got = v.diagnostic(assigned, {n["id"]: n["family"] for n in stream["needs"]}, rows)
    assert (got.families, got.counts.achieved) == (2, 2)


def test_the_rule_is_that_of_the_addendum_and_still_true_of_the_needs_there_are():
    text = " ".join(ADDENDUM.split())
    named = re.search(r"The confirmatory comparisons of sections ([\d., and]+) are reported `inconclusive`, reason: "
                      r"(.*?) \(", text)
    assert tuple(re.findall(r"[\d.]*\d", named[1])) == v.TOO_FEW_NEEDS == LACKING and named[2] == v.LACK
    assert len(cases.families("confirm")) == len(cases.families("study")) == 9 and "Each set has 9." in text
    assert 9 < min(d.offered + d.assessed for d in streams.REGISTERED.values())


# --- the registration -----------------------------------------------------------------------------------------------

def test_the_registration_and_its_recorded_hash_agree():
    recorded = (DOCS / "PREREGISTRATION.sha256").read_text()
    digest = hashlib.sha256((DOCS / "PREREGISTRATION.md").read_bytes()).hexdigest()
    assert recorded == f"{digest}  PREREGISTRATION.md\n"


def test_the_addenda_are_the_only_changes_to_the_registration():
    """Without its addenda, and with the rows of section 15 that they filled owed again, the file is byte for byte the one
    first registered; with addendum 1 alone it is the one the sets were sealed under. Each addendum names the hash it
    replaced. Addendum 3 fills one row, the frozen commit; until it is there the row is owed."""
    text, named = re.subn(r"^(\| Commit of the frozen actor and evaluator \| )addendum 3: `[0-9a-f]{40}` \|$",
                          r"\1owed before any sealed set is opened |", REGISTRATION, flags=re.M)
    two, mark_three, third = text.partition("\n### Addendum 3 ")
    assert hashlib.sha256(two.encode()).hexdigest() == WITH_TWO and named == bool(mark_three)
    assert not mark_three or f"replaces `{WITH_TWO}`" in third
    owed, filled = re.subn(r"^(\| (?:sha256 of the `(?:study|confirm)` manifest|Seeds of the streams).* \| )addendum 2[^|]* \|$",
                           r"\1owed by the sealer |", two, flags=re.M)
    assert filled == 3 and len(re.findall(r"^\| .* \| owed (?:before|at) .* \|$", owed, re.M)) == 3
    one, mark, _ = owed.partition("\n### Addendum 2 ")
    assert mark and hashlib.sha256(one.encode()).hexdigest() == WITH_ONE and f"replaces `{WITH_ONE}`" in SECOND
    before, mark, _ = one.partition("### Addendum 1 ")
    assert mark and hashlib.sha256((before + "No addendum yet.\n").encode()).hexdigest() == FIRST
    assert f"replaces `{FIRST}`" in " ".join(ADDENDUM.split())
    assert "accepted by the lead" in ADDENDUM and "not a human" in ADDENDUM and "owner may overrule" in ADDENDUM
    assert live.registration(DOCS)["recorded"] == hashlib.sha256(REGISTRATION.encode()).hexdigest() not in (FIRST, WITH_ONE)


def test_the_registration_states_the_primary_outcome_and_the_numbers_the_code_uses():
    text = (DOCS / "PREREGISTRATION.md").read_text()
    assert ("the proportion of all assigned needs discovered, solved within budget, independently verified and still "
            "solved at retest without relearning") in " ".join(text.split())
    table = dict(re.findall(r"^\| `([A-Z_]+)` \| ([^|]+?) \|", text, re.M))
    assert table == {name: str(getattr(v, name)) for name in v.REGISTERED}
    assert len(table) >= 10
