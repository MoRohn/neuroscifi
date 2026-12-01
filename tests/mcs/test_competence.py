"""The competence registry, calibration and retention (mcs/competence.py; docs/mcs/ARCHITECTURE.md 5, 9), and the
exit check of Wave 1 (ARCHITECTURE 19.3): on a staged individual every figure `nsf mcs competencies` prints is
reproduced by an independent count written out here, from the raw tables (evidence, changepoints, mcs_predictions,
pending, web_predictions), never through the ledger or the registry."""
import json
import math

import pytest

from neuroscifi.cli import main
from neuroscifi.instance import store
from neuroscifi.mcs import competence, contracts
from _ledger_world import T0
from _surface_world import stage

Z = 1.6448536269514722              # the standard normal quantile at 0.95, written out
E = 0.10                            # the shipped reading error


@pytest.fixture(scope="module")
def rich(tmp_path_factory):
    path = tmp_path_factory.mktemp("rich") / "rich.sqlite"
    stage("rich", path)
    return path


def _mean(values):
    n = len(values)
    m = sum(values) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))
    return m, [m - Z * sd / math.sqrt(n), m + Z * sd / math.sqrt(n)]


def _wilson(k, n):
    p = k / n
    centre = (p + Z * Z / (2 * n)) / (1 + Z * Z / n)
    half = Z / (1 + Z * Z / n) * math.sqrt(p * (1 - p) / n + Z * Z / (4 * n * n))
    return p, [max(0.0, centre - half), min(1.0, centre + half)]


def _readings_by_hand(db, since=None, until=None):
    """{kind: [(log score, p of a 1, corrected reading, recorded_at)]}: every camera and word reading of its scope's
    current segment (from the latest confirmed change of the scope or of the mechanism on), each predicted from the
    segment's readings before it under the shipped error and a uniform hidden bit."""
    starts = {}
    for epoch, scope, since_seq in db.execute("SELECT epoch, scope, since_seq FROM changepoints WHERE confirmed=1"):
        starts[(epoch, scope)] = max(starts.get((epoch, scope), 0), since_seq)
    counts, out = {}, {}
    for epoch, seq, channel, root, action, bit, at in db.execute(
            "SELECT epoch, seq, channel, root, action, bit, recorded_at FROM evidence WHERE channel IN "
            "('camera','word') ORDER BY epoch, seq"):
        scope = ("camera:" if channel == "camera" else "partner:") + root
        if seq < max(starts.get((epoch, scope), 0), starts.get((epoch, "mechanism"), 0)):
            continue
        ones, zeros = counts.get((epoch, channel, root), (0, 0))
        like1, like0 = (1 - E) ** ones * E ** zeros, E ** ones * (1 - E) ** zeros
        hidden = like1 / (like1 + like0)
        p = hidden * (1 - E) + (1 - hidden) * E
        value = int(bit != action)
        if (since is None or at >= since) and (until is None or at <= until):
            out.setdefault(channel, []).append((math.log(p if value else 1 - p), p, value, at))
        counts[(epoch, channel, root)] = (ones + value, zeros + 1 - value)
    return out


def _alarms_by_hand(db, family="change.alarm"):
    """{kind: [(p, outcome, settled_at)]} of the settled rows of a stored family, the kind from the question's scope."""
    kinds = {"partner": "word", "camera": "camera", "mechanism": "mechanism", "epoch": "epoch"}
    out = {}
    for distribution, outcome, at, scope in db.execute(
            "SELECT p.distribution, p.outcome, p.settled_at, q.scope FROM mcs_predictions p JOIN pending q ON "
            "q.id = CAST(p.target_ref AS INTEGER) WHERE p.family=? AND p.status='settled' ORDER BY p.settled_at",
            (family,)):
        out.setdefault(kinds[scope.split(":")[0]], []).append(
            (json.loads(distribution)["p"], json.loads(outcome)["value"], at))
    return out


def _printed(capsys, *argv):
    capsys.readouterr()
    assert main(["mcs", *argv]) == 0
    return capsys.readouterr().out


# ---- the exit check of Wave 1 ---------------------------------------------------------------------------------------

def test_every_figure_of_nsf_mcs_competencies_is_reproduced_by_an_independent_count(rich, capsys):
    printed = json.loads(_printed(capsys, "competencies", "--db", str(rich), "--json"))
    with store.connect(rich) as db:
        readings = _readings_by_hand(db)
        alarms = _alarms_by_hand(db)
        matches = _alarms_by_hand(db, "epoch.match")
        own = dict(db.execute("SELECT CASE WHEN knowledge_id IS NULL THEN 'hypothesis' ELSE 'retest.still_holds' END, "
                              "count(*) FROM web_predictions WHERE outcome IN ('confirmed','error') AND probability IS "
                              "NOT NULL GROUP BY 1").fetchall())
    strata = {(s["family"], s["stratum"]): s for s in printed["strata"]}
    assert set(strata) == {("reading.next", "camera"), ("reading.next", "word"), ("change.alarm", "word"),
                           ("epoch.match", "epoch")}
    for kind, rows in readings.items():
        s = strata[("reading.next", kind)]
        logs = [r[0] for r in rows]
        mean, ci = _mean(logs)
        assert (s["capability"], s["outcome_source"], s["measure"]) == ("reading_prediction", "later_reading",
                                                                        "log_score")
        assert s["n"] == len(rows) >= contracts.MIN_OUTCOMES
        assert (s["first_settled"], s["last_settled"]) == (min(r[3] for r in rows), max(r[3] for r in rows))
        assert s["score"]["value"] == pytest.approx(mean, abs=1e-12)
        assert s["score"]["interval"] == pytest.approx(ci, abs=1e-12) and s["score"]["n"] == len(rows)
        assert s["reference"]["coin"] == pytest.approx(math.log(.5), abs=1e-15)
        assert s["reference"]["shipped"]["value"] == pytest.approx(mean, abs=1e-12)      # the value in force is 0.10
        assert s["reference"]["shipped"]["interval"] == pytest.approx(ci, abs=1e-12)
    rows = alarms["word"]
    s = strata[("change.alarm", "word")]
    n, k = len(rows), sum(y for _, y, _ in rows)
    assert (n, k) == (21, 11)
    briers = [(p - y) ** 2 for p, y, _ in rows]
    mean, ci = _mean(briers)
    share, wilson = _wilson(k, n)
    assert (s["capability"], s["outcome_source"], s["measure"], s["n"]) == ("change_detection", "owner", "brier", n)
    assert (s["first_settled"], s["last_settled"]) == (rows[0][2], rows[-1][2])
    assert s["score"]["value"] == pytest.approx(mean, abs=1e-12)
    assert s["score"]["interval"] == pytest.approx(ci, abs=1e-12)
    assert s["successes"]["k"] == k and s["successes"]["n"] == n
    assert s["successes"]["value"] == pytest.approx(share, abs=1e-15)
    assert s["successes"]["interval"] == pytest.approx(wilson, abs=1e-12)
    assert s["reference"]["base_rate"] == pytest.approx(share * (1 - share), abs=1e-12)
    s = strata[("epoch.match", "epoch")]
    assert list(matches) == ["epoch"] and len(matches["epoch"]) == 1 and matches["epoch"][0][1] == 0   # "new setup"
    assert (s["n"], s["status"], s["first_settled"], s["last_settled"]) == \
        (1, contracts.NOT_ENOUGH, matches["epoch"][0][2], matches["epoch"][0][2])
    assert "score" not in s and "successes" not in s
    assert {f["family"]: f["n"] for f in printed["families"]} == {
        "reading.next": sum(len(r) for r in readings.values()), "change.alarm": 21, "epoch.match": 1}
    assert printed["settled_by_the_system_itself"] == {"retest.still_holds": own["retest.still_holds"],
                                                       "hypothesis": own["hypothesis"]} == \
        {"retest.still_holds": 2, "hypothesis": 1}


def test_the_printed_words_carry_the_same_figures(rich, capsys):
    text = _printed(capsys, "competencies", "--db", str(rich))
    value = json.loads(_printed(capsys, "competencies", "--db", str(rich), "--json"))
    assert text.startswith("What NeuroSciFi has shown it can predict, measured only against outcomes it did not "
                           "produce itself")
    for s in value["strata"]:
        if "score" in s:
            low, high = s["score"]["interval"]
            assert f"{s['score']['value']:.2f} (90% interval {low:.2f} to {high:.2f})" in text
        else:
            assert f"{s['n']} outcome" in text and f"{s['n']} so far" in text
    assert "You confirmed a change 11 of 21 times" in text
    assert "Settled by the system itself, never counted as competence: retest.still_holds 2, hypothesis 1." in text


# ---- the registry's shape --------------------------------------------------------------------------------------------

def test_no_aggregate_no_single_number_and_never_the_system_s_own_settlements(rich):
    with store.connect(rich) as db:
        out = competence.registry(db)
    assert set(out) == {"as_of", "min_outcomes", "families", "strata", "no_external_outcome",
                        "settled_by_the_system_itself"}
    assert {s["family"] for s in out["strata"]}.isdisjoint(contracts.OWN_PIPELINE_FAMILIES)
    assert {f["family"] for f in out["families"]} == set(competence.EXTERNAL_FAMILIES)
    assert all(set(f) == {"capability", "family", "outcome_source", "n"} for f in out["families"])
    assert all(s["stratum"] in contracts.STRATUM_KINDS for s in out["strata"])
    assert [d["dimension"] for d in out["no_external_outcome"]] == [
        "knowledge_coverage", "retrieval_effectiveness", "reasoning_competency", "contextual_generalisation"]
    assert all("benchmark" in d["reason"] for d in out["no_external_outcome"])


def test_as_of_gives_the_registry_as_it_stood(rich):
    cut = T0 + 10_000 + 100 * 9 + 1          # after the tenth answer, before the eleventh
    with store.connect(rich) as db:
        before = competence.registry(db, as_of=cut)
        readings = _readings_by_hand(db, until=cut)
        alarms = [a for a in _alarms_by_hand(db)["word"] if a[2] <= cut]
    assert len(alarms) == 10
    families = {f["family"]: f["n"] for f in before["families"]}
    assert families == {"reading.next": sum(len(r) for r in readings.values()), "change.alarm": 10, "epoch.match": 1}
    alarm = next(s for s in before["strata"] if s["family"] == "change.alarm")
    assert (alarm["n"], alarm["status"], alarm["last_settled"]) == (10, contracts.NOT_ENOUGH, alarms[-1][2])
    assert before["as_of"] == cut


@pytest.mark.parametrize("state", ["empty", "three", "sparse"])
def test_a_new_or_sparse_individual_has_counts_and_no_figure(tmp_path, state):
    path = tmp_path / f"{state}.sqlite"
    stage(state, path)
    with store.connect(path) as db:
        out = competence.registry(db)
        hand = _readings_by_hand(db)
    for s in out["strata"]:
        assert s["n"] < contracts.MIN_OUTCOMES and s["status"] == contracts.NOT_ENOUGH
        assert not {"score", "successes", "reference", "measure"} & set(s)
    totals = {f["family"]: f["n"] for f in out["families"]}
    assert totals["reading.next"] == sum(len(r) for r in hand.values())
    assert totals["change.alarm"] == (1 if state == "sparse" else 0)
    assert out["settled_by_the_system_itself"] == {"retest.still_holds": 0, "hypothesis": 0}


# ---- calibration --------------------------------------------------------------------------------------------------

def _bins_by_hand(pairs):
    groups = {}
    for p, y in pairs:
        groups.setdefault(min(int(p * 10), 9), []).append((p, y))
    return {b: (len(g), sum(p for p, _ in g) / len(g), _wilson(sum(y for _, y in g), len(g))) for b, g in
            groups.items()}


@pytest.mark.parametrize("family", ["reading.next", "change.alarm"])
def test_calibration_bins_match_an_independent_count(rich, family):
    with store.connect(rich) as db:
        out = competence.calibration(db, family)
        if family == "reading.next":
            pairs = [(p, y) for rows in _readings_by_hand(db).values() for _, p, y, _ in rows]
        else:
            pairs = [(p, y) for p, y, _ in _alarms_by_hand(db)["word"]]
    hand = _bins_by_hand(pairs)
    assert out["n"] == len(pairs)
    assert [round(b["lower"] * 10) for b in out["bins"]] == sorted(hand)
    for b in out["bins"]:
        n, mean, (share, wilson) = hand[round(b["lower"] * 10)]
        assert b["n"] == n and b["upper"] == pytest.approx(b["lower"] + .1)
        assert b["mean_forecast"] == pytest.approx(mean, abs=1e-12)
        assert b["observed"]["value"] == pytest.approx(share, abs=1e-15)
        assert b["observed"]["interval"] == pytest.approx(wilson, abs=1e-12) and b["observed"]["n"] == n
    assert ("reliability" in out) == (family != "reading.next")
    if family == "change.alarm":
        rel = sum(n * (mean - share) ** 2 for n, mean, (share, _) in hand.values()) / len(pairs)
        assert out["reliability"]["value"] == pytest.approx(rel, abs=1e-12)


def test_calibration_below_twenty_and_for_the_system_s_own_families(rich):
    with store.connect(rich) as db:
        assert competence.calibration(db, "epoch.match") == {"family": "epoch.match", "n": 1,
                                                             "status": contracts.NOT_ENOUGH}
        for family in (*contracts.OWN_PIPELINE_FAMILIES, "knowledge.review"):
            with pytest.raises(ValueError):
                competence.calibration(db, family)


# ---- retention ------------------------------------------------------------------------------------------------------

def test_retention_compares_the_same_strata_in_two_periods(rich):
    a, b = (T0, T0 + 600), (T0 + 601, T0 + 5_000)
    with store.connect(rich) as db:
        out = competence.retention(db, a=a, b=b)
        first, second = _readings_by_hand(db, *a), _readings_by_hand(db, *b)
    assert out["a"] == list(a) and out["b"] == list(b)
    items = {(s["family"], s["stratum"]): s for s in out["strata"]}
    assert set(items) == {("reading.next", "camera"), ("reading.next", "word")}   # no alarm settled in either
    for kind in ("camera", "word"):
        item = items[("reading.next", kind)]
        ma, ca = _mean([r[0] for r in first[kind]])
        mb, cb = _mean([r[0] for r in second[kind]])
        assert (item["a"]["n"], item["b"]["n"]) == (len(first[kind]), len(second[kind]))
        se = math.sqrt(((ca[1] - ca[0]) / (2 * Z)) ** 2 + ((cb[1] - cb[0]) / (2 * Z)) ** 2)
        assert item["change"]["value"] == pytest.approx(mb - ma, abs=1e-12)
        assert item["change"]["interval"] == pytest.approx([mb - ma - Z * se, mb - ma + Z * se], abs=1e-12)
        assert item["change"]["n"] == [len(first[kind]), len(second[kind])]


def test_retention_with_too_few_outcomes_in_a_period_gives_no_change(rich):
    with store.connect(rich) as db:
        out = competence.retention(db, a=(T0 + 10_000, T0 + 10_950), b=(T0 + 10_951, T0 + 30_000))
    alarm = next(s for s in out["strata"] if s["family"] == "change.alarm")
    assert (alarm["a"]["n"], alarm["b"]["n"]) == (10, 11)
    assert alarm["change"] == {"status": contracts.NOT_ENOUGH}


@pytest.mark.parametrize("period", [(2, 1), (1,), None, (0, math.inf), (True, 3), ("a", "b")])
def test_retention_refuses_a_period_that_is_not_one(rich, period):
    with store.connect(rich) as db, pytest.raises(ValueError):
        competence.retention(db, a=period, b=(0, 1))


def test_the_registry_writes_nothing(rich):
    with store.connect(rich) as db:
        version = store.state_version(db)
        changes = db.total_changes
        competence.registry(db)
        competence.calibration(db, "change.alarm")
        competence.retention(db, a=(0, T0 + 600), b=(T0 + 601, T0 + 30_000))
        assert (db.total_changes, store.state_version(db), db.in_transaction) == (changes, version, False)
