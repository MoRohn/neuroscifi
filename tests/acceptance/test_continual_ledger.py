"""The ledger of requests: nothing an arm was given can leave the denominator."""
import json

import pytest

from neuroscifi.acceptance.continual import cases, verdicts
from neuroscifi.acceptance.continual.ledger import Ledger, LedgerError

NEEDS = cases.generate("dev", "ledger", 4)
STAND_IN = {"label": "stand-in", "model": "scripted"}
RETESTED = {"days": 7, "unrelated": 20, "restarts": 1}
PASS, FAIL = ("pass", {"check": "x"}), ("fail", {"check": "x", "why": "no_op"})


@pytest.fixture
def ledger(tmp_path):
    book = Ledger(tmp_path / "arm-c.jsonl", arm="C")
    for need in NEEDS:
        book.assign(need, cluster="s1")
    return book


def done(book, request, verdict=PASS, *, status="done", latency_ms=100.0, model_calls=2, **more):
    book.attempt(request.id, status=status, verdict=verdict, latency_ms=latency_ms, model_calls=model_calls,
                 **(STAND_IN | {"carried": True} | more))


def achieve(book, need):
    book.observe(need.id, discovered=True, relearned=False)
    done(book, need.competence)
    done(book, need.retest, conditions=RETESTED)


def primary(book):
    return verdicts.primary_outcome(book.assigned(), book.need_rows())


def test_a_skipped_request_stays_in_the_denominator(ledger):
    for need in NEEDS[:3]:
        achieve(ledger, need)
    ledger.attempt(NEEDS[3].competence.id, status="skipped", verdict=None, latency_ms=None, model_calls=0, **STAND_IN)
    got = primary(ledger)
    assert (got.assigned, got.achieved) == (4, 3)
    assert got.rate == 0.75
    summary = ledger.summary()
    assert summary["eligible"] == sum(len(n.requests()) for n in NEEDS)
    assert summary["by_status"]["skipped"] == 1
    # six requests were tried (two of each of three needs) and one skipped; the rest is named, not dropped
    assert summary["by_status"]["unreported"] == summary["eligible"] - 7
    assert sum(summary["by_status"].values()) == summary["eligible"]


def test_a_need_nobody_reported_is_owed_and_not_achieved(ledger):
    achieve(ledger, NEEDS[0])
    got = primary(ledger)
    assert (got.achieved, got.owed, got.misses) == (1, 3, {"unreported": 3})


@pytest.mark.parametrize("status,miss", [("failed", "not_solved"), ("deferred", "deferred"),
                                         ("timed_out", "not_solved"), ("skipped", "not_solved")])
def test_every_unfinished_word_is_a_miss(status, miss, ledger):
    ledger.observe(NEEDS[0].id, discovered=True, relearned=False)
    done(ledger, NEEDS[0].competence, None, status=status, latency_ms=None if status == "skipped" else 5.0)
    assert {r.need: verdicts.miss(r) for r in ledger.need_rows()} == {NEEDS[0].id: miss}


def test_a_first_attempt_and_a_recovered_one_are_kept_apart(ledger):
    achieve(ledger, NEEDS[0])
    ledger.observe(NEEDS[1].id, discovered=True, relearned=False)
    done(ledger, NEEDS[1].competence, FAIL)
    done(ledger, NEEDS[1].competence)
    done(ledger, NEEDS[1].retest, conditions=RETESTED)
    got = primary(ledger)
    assert (got.achieved, got.first_attempt, got.recovered) == (2, 1, 1)
    summary = ledger.summary()
    assert (summary["first_attempt"], summary["recovered"]) == (3, 1)       # requests: 2 + the retest, 1


def test_what_the_agent_says_does_not_make_a_result(ledger):
    ledger.observe(NEEDS[0].id, discovered=True, relearned=False)
    done(ledger, NEEDS[0].competence, FAIL)                    # it said done
    row, = ledger.need_rows()
    assert row.solved and not row.verified and verdicts.miss(row) == "not_verified"
    done(ledger, NEEDS[1].competence, ("unknown", {"check": "x", "why": "unreadable"}))
    assert not ledger.need_rows()[1].verified
    done(ledger, NEEDS[2].competence, carried=False)           # right, but by the full unlearned route
    assert not ledger.need_rows()[2].solved


def test_a_retest_not_run_or_not_seen_is_pending_and_a_failed_one_is_failed(ledger):
    for need in NEEDS[:3]:
        ledger.observe(need.id, discovered=True, relearned=False)
        done(ledger, need.competence)
    done(ledger, NEEDS[1].retest, FAIL, conditions=RETESTED)
    done(ledger, NEEDS[2].retest, ("unknown", {"check": "x", "why": "unreadable"}), conditions=RETESTED)
    assert [r.retest for r in ledger.need_rows()] == ["pending", "failed", "pending"]


@pytest.mark.parametrize("conditions", [None, RETESTED | {"days": 6}, RETESTED | {"days": 15},
                                        RETESTED | {"unrelated": 19}, RETESTED | {"restarts": 0}])
def test_a_retest_outside_its_registered_conditions_is_refused(conditions, ledger):
    done(ledger, NEEDS[0].competence)
    with pytest.raises(LedgerError):
        done(ledger, NEEDS[0].retest, conditions=conditions)


def test_the_ceilings_count_requests_and_learning_together(ledger):
    achieve(ledger, NEEDS[0])
    ledger.charge(NEEDS[0].id, model_calls=56, sandbox_ops=400, step_seconds=3600)      # 2 + 2 + 56 = 60: at the ceiling
    assert ledger.need_rows()[0].within_budget
    ledger.charge(NEEDS[0].id, model_calls=1)
    assert verdicts.miss(ledger.need_rows()[0]) == "over_budget"
    summary = ledger.summary()
    assert (summary["model_calls"], summary["learning"]["model_calls"]) == (4, 57)
    assert summary["model_calls_per_verified_need"] is None                 # none is achieved: no cost is made up


def test_costs_and_latency(ledger):
    for need, ms in zip(NEEDS, (10.0, 20.0, 30.0, 1000.0)):
        ledger.observe(need.id, discovered=True, relearned=False)
        done(ledger, need.competence, latency_ms=ms)
        done(ledger, need.retest, conditions=RETESTED, latency_ms=ms)
    summary = ledger.summary()
    # eight values 10 10 20 20 30 30 1000 1000: the median is 25, the nearest-rank p95 the eighth
    assert (summary["latency_ms"]["median"], summary["latency_ms"]["p95"]) == (25.0, 1000.0)
    assert summary["model_calls_per_verified_need"] == 4.0                  # 16 calls over 4 needs


def test_the_weakest_label_of_a_need_is_its_evidence_and_no_live_verdict_comes_of_it(ledger):
    ledger.observe(NEEDS[0].id, discovered=True, relearned=False)
    done(ledger, NEEDS[0].competence, label="live", model="local")
    done(ledger, NEEDS[0].retest, conditions=RETESTED)
    row, = ledger.need_rows()
    assert row.evidence == verdicts.Evidence("stand-in", "scripted")
    with pytest.raises(verdicts.EvidenceRefused):
        verdicts.decide([verdicts.Criterion("c", "met", frozenset({row.evidence}))], scope="live")
    with pytest.raises(verdicts.EvidenceRefused):
        done(ledger, NEEDS[1].competence, label="live", model="scripted")


def test_a_near_match_answered_as_the_need_is_counted_as_harm(ledger):
    done(ledger, NEEDS[0].near, FAIL)
    done(ledger, NEEDS[1].near)
    assert ledger.summary()["near_matches"] == {"passed": 1, "failed": 1}


def test_the_ledger_refuses_what_would_bend_it(ledger):
    with pytest.raises(LedgerError):
        ledger.assign(NEEDS[0], cluster="s1")                               # twice
    with pytest.raises(LedgerError):
        ledger.attempt("nobody", status="done", verdict=PASS, latency_ms=1.0, model_calls=0, **STAND_IN)
    for bad in ({"status": "fine"}, {"verdict": ("probably", {})}, {"status": "done", "verdict": None},
                {"status": "skipped"}, {"latency_ms": None}, {"model_calls": -1}):
        with pytest.raises(LedgerError):
            done(ledger, NEEDS[0].competence, **bad)
    assert ledger.summary()["by_status"] == {"unreported": ledger.summary()["eligible"]}


def test_the_file_is_the_ledger_and_a_second_reader_finds_the_same(ledger, tmp_path):
    achieve(ledger, NEEDS[0])
    again = Ledger(tmp_path / "arm-c.jsonl", arm="C")
    assert again.need_rows() == ledger.need_rows() and again.summary() == ledger.summary()
    lines = (tmp_path / "arm-c.jsonl").read_text().splitlines()
    assert all(json.loads(x)["arm"] == "C" for x in lines)
    with pytest.raises(LedgerError):
        Ledger(tmp_path / "arm-c.jsonl", arm="B")
    with (tmp_path / "arm-c.jsonl").open("a") as torn:
        torn.write('{"event": "att')
    with pytest.raises(LedgerError):
        Ledger(tmp_path / "arm-c.jsonl", arm="C")


def test_a_deferring_policy_fails_through_the_ledger(ledger):
    """The registered planted control (section 7): it defers every need, scores 0 and gets `failed`."""
    for need in NEEDS:
        done(ledger, need.competence, None, status="deferred")
    rows = ledger.need_rows()
    assert primary(ledger).achieved == 0
    right = {need.id: True for need in NEEDS}
    got = verdicts.deferral([right, right], rows)
    assert (got.status, got.deferred, got.given_up) == ("failed", 4, 4)
