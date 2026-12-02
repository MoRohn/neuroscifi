"""The ledger's scoring rules and its read interface (mcs/ledger.py; docs/mcs/ARCHITECTURE.md 4, last paragraph):
Brier with its decomposition and base-rate reference, the log score capped at ln(1/0.001), n and a 90 % interval on
every figure, "not enough outcomes" below 20; every figure checked against an independent count written out here.
And the families read on demand: the stored ones through `settled`, the web adapters as "settled by the system
itself" (own_pipeline)."""
import json
import math
import random

import pytest

from neuroscifi.instance import executive
from neuroscifi.mcs import contracts, ledger
from _ledger_world import DAY, T0, World, create

Z = 1.6448536269514722


def record(p, y, family="change.alarm", i=0):
    return ledger.Settled(f"r{i}", family, None, T0, {"p": p}, "beliefs.detect_change", "v1", "owner_answer",
                          {"value": y}, "owner", T0 + 1, {})


def _independent(ps, ys):
    """The figures by hand: plain loops, no numpy."""
    n = len(ps)
    brier = sum((p - y) ** 2 for p, y in zip(ps, ys)) / n
    base = sum(ys) / n
    groups = {}
    for p, y in zip(ps, ys):
        groups.setdefault(min(int(p * 10), 9), []).append((p, y))
    rel = sum(len(g) * (sum(p for p, _ in g) / len(g) - sum(y for _, y in g) / len(g)) ** 2 for g in groups.values())
    res = sum(len(g) * (sum(y for _, y in g) / len(g) - base) ** 2 for g in groups.values())
    logs = [max(math.log(max(p if y else 1 - p, .001)), math.log(.001)) for p, y in zip(ps, ys)]
    asserted = [y for p, y in zip(ps, ys) if p >= .5]
    return {"brier": brier, "base": base, "rel": rel / n, "res": res / n, "unc": base * (1 - base),
            "log": sum(logs) / n, "logs": logs, "precision": sum(asserted) / len(asserted) if asserted else None}


@pytest.mark.parametrize("seed", range(4))
def test_binary_figures_match_an_independent_count(seed):
    rng = random.Random(seed)
    ps = [rng.choice([0.0, 1.0, rng.random()]) for _ in range(rng.randrange(20, 300))]
    ys = [int(rng.random() < min(1, max(0, p + rng.uniform(-.3, .3)))) for p in ps]
    out = ledger.score(record(p, y, i=i) for i, (p, y) in enumerate(zip(ps, ys)))
    hand = _independent(ps, ys)
    n = len(ps)
    assert (out["family"], out["n"], out["own_pipeline"]) == ("change.alarm", n, False)
    assert out["brier"]["value"] == pytest.approx(hand["brier"], abs=1e-12)
    assert out["base_rate"]["value"] == pytest.approx(hand["base"], abs=1e-12)
    d = out["decomposition"]
    assert d["reliability"]["value"] == pytest.approx(hand["rel"], abs=1e-12)
    assert d["resolution"]["value"] == pytest.approx(hand["res"], abs=1e-12)
    assert d["uncertainty"]["value"] == pytest.approx(hand["unc"], abs=1e-12)
    assert d["reliability"]["value"] - d["resolution"]["value"] + d["uncertainty"]["value"] + \
        d["remainder"]["value"] == pytest.approx(hand["brier"], abs=1e-12)
    assert out["reference_brier"]["value"] == pytest.approx(hand["unc"], abs=1e-12)
    if hand["unc"]:
        assert out["skill"]["value"] == pytest.approx(1 - hand["brier"] / hand["unc"], abs=1e-12)
    assert out["log_score"]["value"] == pytest.approx(hand["log"], abs=1e-12)
    assert min(hand["logs"]) >= math.log(contracts.LOG_SCORE_FLOOR)     # the cap: a sure miss costs ln 1000 at most
    sd = math.sqrt(sum((x - hand["log"]) ** 2 for x in hand["logs"]) / (n - 1))
    assert out["log_score"]["interval"] == pytest.approx([hand["log"] - Z * sd / math.sqrt(n),
                                                          hand["log"] + Z * sd / math.sqrt(n)], abs=1e-12)
    if hand["precision"] is not None:
        assert out["precision"]["value"] == pytest.approx(hand["precision"], abs=1e-12)
    for figure in (out["brier"], out["base_rate"], out["log_score"], out["reference_brier"],
                   out["reference_log_score"], *d.values()):
        low, high = figure["interval"]
        assert figure["n"] == n and low <= high
        assert figure["value"] is None or low - 1e-9 <= figure["value"] <= high + 1e-9 or figure is d["remainder"]


def test_a_sure_miss_costs_ln_1000_and_the_wilson_interval_stays_in_0_1():
    rows = [record(1.0, 0, i=i) for i in range(20)]
    out = ledger.score(rows)
    assert out["log_score"]["value"] == pytest.approx(math.log(.001), abs=1e-12)
    assert out["base_rate"]["value"] == 0 and 0 <= out["base_rate"]["interval"][0] <= out["base_rate"]["interval"][1]
    assert out["precision"]["value"] == 0 and out["precision"]["n"] == 20


def test_below_twenty_outcomes_there_is_no_figure():
    for n in (0, 1, 19):
        out = ledger.score(record(.9, 1, i=i) for i in range(n))
        assert out == {"family": "change.alarm" if n else None, "n": n, "own_pipeline": False,
                       "status": "not enough outcomes"}
    assert "brier" in ledger.score(record(.9, 1, i=i) for i in range(20))


def test_one_family_at_a_time_and_only_wave_1_families():
    with pytest.raises(ValueError):
        ledger.score([record(.9, 1), record(.9, 1, family="epoch.match")])
    for family in ("knowledge.review", "graph.heldout", "resource.breach", "anything"):
        with pytest.raises(ValueError):
            ledger.settled(None, family)


def test_reading_next_figures_and_their_references():
    ys = [1, 1, 0, 1, 1, 1, 0, 1, 1, 1, 1, 1, 0, 1, 1, 1, 1, 1, 1, 1, 0, 1]
    rows, ones, zeros = [], 0, 0
    for i, y in enumerate(ys):
        d = 2 * (ones - zeros) * 0 + (ones - zeros) * math.log(.9 / .1)
        p = 1 / (1 + math.exp(-d))
        q = p * .9 + (1 - p) * .1
        rows.append(ledger.Settled(f"x{i}", "reading.next", "d", T0, {"p": q, "e": .1, "ones": ones, "zeros": zeros},
                                   "beliefs.reading_error", "v1", "next_reading", {"value": y}, "later_reading",
                                   T0 + i, {"kind": "camera"}))
        ones, zeros = ones + y, zeros + 1 - y
    out = ledger.score(rows)
    logs = [math.log(r.distribution["p"] if r.outcome["value"] else 1 - r.distribution["p"]) for r in rows]
    assert out["log_score"]["value"] == pytest.approx(sum(logs) / len(rows), abs=1e-12)
    assert out["references"]["coin"]["value"] == math.log(.5)
    assert out["references"]["shipped"]["value"] == pytest.approx(out["log_score"]["value"], abs=1e-15)
    assert out["brier"]["value"] == pytest.approx(
        sum((r.outcome["value"] - r.distribution["p"]) ** 2 for r in rows) / len(rows), abs=1e-12)


# ---- the stored families and the adapters, read back -------------------------------------------------------------

def test_settled_reads_the_stored_families_with_their_strata_and_skips_void_ones(tmp_path):
    db = create(tmp_path / "on.sqlite", observe=True)
    try:
        w = World(db)
        asked = w.remounted()
        executive.resolve(db, asked["pending_id"], "yes", T0 + 101, confirm=True)
        again = w.returned()
        executive.resolve(db, again["pending_id"], "just close it", T0 + 201)              # void
        alarms = list(ledger.settled(db, "change.alarm"))
        assert [(r.family, r.outcome, r.outcome_source, r.strata, r.settled_at) for r in alarms] == \
            [("change.alarm", {"value": 1}, "owner", {"kind": "word"}, T0 + 101)]
        assert list(ledger.settled(db, "epoch.match")) == []
        assert list(ledger.settled(db, "change.alarm", as_of=T0 + 100)) == []
        assert list(ledger.settled(db, "change.alarm", since=T0 + 102)) == []
        assert list(ledger.settled(db, "change.alarm", scope=alarms[0].scope_digest)) == alarms
        assert list(ledger.settled(db, "change.alarm", scope="0" * 16)) == []
    finally:
        db.close()


def test_the_web_adapters_are_settled_by_the_system_itself_and_never_competence(tmp_path):
    db = create(tmp_path / "web.sqlite", observe=False)
    try:
        h = db.execute("INSERT INTO web_hypotheses(key,statement,origin,status,created_at,updated_at) "
                       "VALUES('k','s','gap','open',?,?)", (T0, T0)).lastrowid
        mine = db.execute("INSERT INTO web_hypotheses(key,statement,origin,status,created_at,updated_at) "
                          "VALUES('k2','s','owner','open',?,?)", (T0, T0)).lastrowid
        insert = ("INSERT INTO web_predictions(knowledge_id,hypothesis_id,expectation,probability,check_after,"
                  "created_at,checked_at,outcome,detail) VALUES(?,?,'e',?,?,?,?,?,?)")
        for k, (knowledge, hyp, p, outcome, detail) in enumerate([
                (7, None, .8, "confirmed", "{}"), (8, None, .3, "error", "{}"), (9, None, .6, "inconclusive", "{}"),
                (10, None, None, "confirmed", "{}"), (11, None, .7, "confirmed", '{"observation":{"forgotten":true}}'),
                (None, h, .4, "error", "{}"), (None, mine, .9, "confirmed", "{}"), (None, h, .5, None, "{}")]):
            db.execute(insert, (knowledge, hyp, p, T0, T0 + k, T0 + 10 + k if outcome else None, outcome, detail))
        retest = list(ledger.settled(db, "retest.still_holds"))
        assert [(r.distribution, r.outcome, r.strata) for r in retest] == \
            [({"p": .8}, {"value": 1}, {"kind": "knowledge"}), ({"p": .3}, {"value": 0}, {"kind": "knowledge"})]
        hypotheses = list(ledger.settled(db, "hypothesis"))
        assert [(r.distribution, r.outcome, r.strata) for r in hypotheses] == \
            [({"p": .4}, {"value": 0}, {"kind": "hypothesis"}), ({"p": .9}, {"value": 1}, {"kind": "owner"})]
        assert {r.outcome_source for r in retest + hypotheses} == {"own_pipeline"}
        assert all(r.scope_digest is None and r.id.startswith("web_predictions:") for r in retest + hypotheses)
        assert list(ledger.settled(db, "hypothesis", scope="0" * 16)) == []
        assert ledger.score(retest * 10)["own_pipeline"] is True
        assert json.dumps([r.distribution for r in retest])          # numbers only
    finally:
        db.close()


def test_scoring_the_settled_alarms_of_a_real_individual(tmp_path):
    """Twenty-one remounts, each in its own epoch, answered alternately: the figures are those of the independent
    count."""
    db = create(tmp_path / "many.sqlite", observe=True)
    try:
        w = World(db)
        answers = []
        for k in range(21):
            asked = w.remounted(epoch=f"e{k:02d}", now=T0 + 10_000 + 100 * k)
            assert asked["decision"] == "ask", asked["reason"]
            executive.resolve(db, asked["pending_id"], "answer", T0 + 10_001 + 100 * k, confirm=bool(k % 2))
            answers.append(int(bool(k % 2)))
        rows = list(ledger.settled(db, "change.alarm"))
        ps, ys = [r.distribution["p"] for r in rows], [r.outcome["value"] for r in rows]
        assert ys == answers
        hand = _independent(ps, ys)
        out = ledger.score(rows)
        assert out["n"] == 21 and out["brier"]["value"] == pytest.approx(hand["brier"], abs=1e-12)
        assert out["base_rate"]["value"] == pytest.approx(10 / 21, abs=1e-12)
        assert out["precision"]["value"] == pytest.approx(10 / 21, abs=1e-12)      # every alarm asserts a change
        assert out["decomposition"]["reliability"]["value"] == pytest.approx(hand["rel"], abs=1e-12)
    finally:
        db.close()


def test_retention_days_are_those_of_the_contracts():
    assert (contracts.PREDICTION_SETTLED_DAYS * DAY, contracts.PREDICTION_OPEN_GRACE_DAYS * DAY) == \
        (400 * DAY, 30 * DAY)
