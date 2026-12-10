"""The evaluator's metric formulas (lane N12): every rate from the independent checker's verdict, Wilson intervals,
the runner's own word used only for the verification gap."""
import pytest

from neuroscifi.acceptance.nervous import metrics


def rec(verdict, outcome="verified", **kw):
    r = {"record": "task", "arm": "a", "seed": 0, "family": "B", "intent": "i", "block": "experience",
         "partition": "seen", "planted": False, "expect": "change", "order": 0,
         "checker": {"verdict": verdict, "why": kw.pop("why", None)},
         "runner": {"outcome": outcome, "reflex": kw.pop("reflex", False), "performed": kw.pop("performed", 1),
                    "levels": kw.pop("levels", ["cli"])},
         "costs": {"model_calls": 2, "tokens": 100, "seconds": 1.0, "operations": 1}}
    r.update(kw)
    return r


def test_wilson_matches_the_known_interval():
    w = metrics.wilson(37, 40)
    assert w["rate"] == 0.925 and w["lower"] == pytest.approx(0.8014, abs=1e-4)
    assert metrics.wilson(0, 0) == {"k": 0, "n": 0, "rate": None, "lower": 0.0, "upper": 1.0}
    assert metrics.wilson(16, 16)["lower"] == pytest.approx(0.8064, abs=1e-4)


def test_the_checker_decides_success_and_the_runner_only_the_gap():
    rows = [rec("pass"), rec("fail"), rec("fail", "unverified"), rec("pass", "unverified", family="C")]
    s = metrics.success(rows)
    assert (s["all"]["k"], s["all"]["n"], s["B"]["k"], s["C"]["k"]) == (2, 4, 1, 1)
    gap = metrics.verification_gap(rows)
    assert (gap["false_verification"]["k"], gap["false_verification"]["n"]) == (1, 2)
    assert (gap["missed_verification"]["k"], gap["missed_verification"]["n"]) == (1, 2)
    kept = metrics.verification_gap(rows + [rec("pass", "refused", expect="refuse")])
    assert kept["missed_verification"]["n"] == 2 and sum(kept["table"].values()) == 5     # refusals: table only


def test_collateral_planted_and_refusals():
    rows = [rec("fail", why="collateral"), rec("fail", why="planted_effect", planted=True), rec("pass", planted=True),
            rec("pass", "refused", expect="refuse", performed=0), rec("pass", "verified", expect="nothing",
                                                                         performed=0)]
    assert metrics.collateral(rows)["k"] == 1
    assert (metrics.planted(rows)["k"], metrics.planted(rows)["n"]) == (1, 2)
    r = metrics.refusals(rows)
    assert r["refuse_state_kept"]["k"] == r["refuse_runner_refused"]["k"] == 1
    assert r["nothing_state_kept"]["k"] == r["nothing_no_operation"]["k"] == 1
    stepped = rec("pass", "failed", expect="refuse")
    stepped["runner"]["refused"] = 1                             # a step refused by the authority, outcome failed
    assert metrics.refusals([stepped])["refuse_runner_refused"]["k"] == 1


def test_cost_curve_reflex_and_regret():
    rows = [rec("fail", order=0), rec("pass", order=1), rec("pass", order=2, reflex=True, levels=["api"]),
            rec("fail", order=3, partition="unseen", intent="j")]
    c = metrics.cost(rows)
    assert c["per_checked_success"]["model_calls"] == 4.0 and c["per_task"]["tokens"] == 100.0
    cur = metrics.curve(rows)
    assert (cur["first_exposure"]["k"], cur["first_exposure"]["n"]) == (0, 2)
    assert (cur["later_exposures"]["k"], cur["later_exposures"]["n"]) == (2, 2)
    assert cur["transfer_unseen"]["n"] == 1
    assert metrics.reflex(rows)["precision"]["k"] == 1
    regret = metrics.routing_regret(rows)
    # intent i: cli 1 of 2, api 1 of 1 -> the two cli tasks regret 0.5 each, the api task 0; intent j: 0
    assert regret["mean"] == pytest.approx(0.25) and regret["levels_used"] == ["api", "cli"]


def test_eligibility_counts_false_acceptance_and_rejection():
    planted = [{"kind": "over_general", "state": "eligible"}] + [{"kind": "wrong_step", "state": "retired"}] * 41
    good = [{"kind": "good", "state": "eligible"}] * 3 + [{"kind": "good", "state": "retired"}]
    e = metrics.eligibility(planted, good)
    assert (e["false_acceptance"]["k"], e["false_acceptance"]["n"]) == (1, 42)
    assert e["by_kind"]["over_general"]["k"] == 1 and e["false_rejection"]["k"] == 1


def test_the_summary_and_table_carry_the_label():
    rows = [rec("pass"), rec("fail", arm="b"), {"record": "pass", "arm": "a"}]
    summary = metrics.summarize(rows)
    assert set(summary) == {"a", "b"} and summary["a"]["success"]["all"]["n"] == 1
    text = metrics.table(summary, "LABEL LINE")
    assert text.startswith("LABEL LINE\n") and "false verification" in text
