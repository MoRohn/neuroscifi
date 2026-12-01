"""The competence registry and the retention figures (docs/mcs/ARCHITECTURE.md 5, 9), computed on read from the
prediction ledger. Nothing here is stored and nothing is written: every figure is computed from the settled records
the ledger returns now (`as_of` gives the registry as it stood at an earlier time), so no statistic outlives the
records it came from.

Competence counts only outcomes the system did not produce itself (owner, later_reading, heldout_data,
host_measurement). Records settled by its own verification (own_pipeline: `retest.still_holds`, `hypothesis`) are
counted apart, "settled by the system itself", and never enter a figure here. There is no aggregate over
capabilities and no single number: each figure belongs to one (capability, family, stratum), and a stratum is a kind
(camera, word, mechanism, epoch), never one scope. Below contracts.MIN_OUTCOMES outcomes a stratum carries its n and
"not enough outcomes", and no figure.

    registry(db, *, as_of=None)          the registry: per (capability, family, stratum) n, successes or the mean
                                         score, a 90 % interval, the reference score, first and last settlement;
                                         the directive's dimensions with no external outcome, each with its reason
    calibration(db, family, *, as_of=None)  how the forecasts of one family matched what happened, in ten forecast bins
    retention(db, *, a, b)               the same strata in two periods a and b, and the change of score from a to b
"""
from __future__ import annotations

import math
from statistics import NormalDist

from . import contracts, ledger

# The capability each family of Wave 1 measures (section 5 groups by capability, family and stratum; the documents
# name no capability for a family, so these words are this module's). Only families with an external outcome.
CAPABILITIES = {"reading.next": "reading_prediction", "change.alarm": "change_detection",
                "epoch.match": "setup_recognition"}
EXTERNAL_FAMILIES = tuple(f for f in contracts.WAVE1_FAMILIES if f not in contracts.OWN_PIPELINE_FAMILIES)
# Where each external family's outcome comes from (section 4): the scope's next reading; the owner's answer.
SOURCES = {"reading.next": contracts.OUTCOME_SOURCES[1], "change.alarm": contracts.OUTCOME_SOURCES[0],
           "epoch.match": contracts.OUTCOME_SOURCES[0]}
# The stratum of a settled record whose kind is not recorded (a stored prediction whose question row is gone).
UNSTATED = "unstated"
# The directive's dimensions with no external outcome in the product (section 5): listed, never measured here.
_BENCHMARK = "measured only in the benchmark, against generator truth"
NO_EXTERNAL_OUTCOME = (
    ("knowledge_coverage", "no outcome in the product says what the individual should have known and did not (what "
                           "it holds is counted by the system itself); " + _BENCHMARK),
    ("retrieval_effectiveness", "whether a retrieval found the right item is judged only by the system's own pipeline "
                                "(the share of research answered from memory); " + _BENCHMARK),
    ("reasoning_competency", "no record holds an outside check of a reasoning step; " + _BENCHMARK),
    ("contextual_generalisation", "no record settles whether what was learned in one setting held in another; "
                                  + _BENCHMARK),
)
# `reading.next` is recomputed from each source's current stretch of readings (since its last confirmed change), so
# with `as_of` it counts the readings held now up to that time: not a snapshot of what the registry showed then.
HISTORY_NOTE = ("For predicting the next reading, this counts the readings held now up to that time, in each "
                "source's current stretch since its last confirmed change; it is not a copy of what was shown then.")
BINS = 10                                                   # equal-width forecast bins, as the ledger's decomposition
Z = NormalDist().inv_cdf(0.5 + contracts.INTERVAL_LEVEL / 2)   # a two-sided 90 % interval


def _stratum(record) -> str:
    kind = (record.strata or {}).get("kind")
    return kind if kind in contracts.STRATUM_KINDS else UNSTATED


def _groups(db, *, since=None, as_of=None) -> dict:
    """{(capability, family, stratum): [Settled]} of every settled record with an external outcome (only the external
    families are read: a family settled by the system itself is never among them)."""
    out = {}
    for family in EXTERNAL_FAMILIES:
        for record in ledger.settled(db, family, since=since, as_of=as_of):
            out.setdefault((CAPABILITIES[family], family, _stratum(record)), []).append(record)
    return out


def entry(key, rows) -> dict:
    """The figures of settled records of one family (`key`: capability, family, stratum): n, first and last
    settlement and, with at least MIN_OUTCOMES records, the measure, score, reference (and successes for a binary
    family), as registry() describes them."""
    capability, family, stratum = key
    times = [r.settled_at for r in rows if r.settled_at is not None]
    out = {"capability": capability, "family": family, "stratum": stratum, "outcome_source": SOURCES[family],
           "n": len(rows), "first_settled": min(times, default=None), "last_settled": max(times, default=None)}
    if len(rows) < contracts.MIN_OUTCOMES:
        return out | {"status": contracts.NOT_ENOUGH}
    scored = ledger.score(rows)
    if family == "reading.next":
        return out | {"measure": "log_score", "score": scored["log_score"],
                      "reference": {"coin": scored["references"]["coin"]["value"],
                                    "shipped": scored["references"]["shipped"]}}
    k = sum(1 for r in rows if r.outcome["value"] == 1)
    return out | {"measure": "brier", "successes": {"k": k} | scored["base_rate"], "score": scored["brier"],
                  "reference": {"base_rate": scored["reference_brier"]["value"]}}


def registry(db, *, as_of=None) -> dict:
    """The competence registry as it stands at `as_of` (seconds; None: now): {"as_of", "min_outcomes",
    "families": [{capability, family, outcome_source, n}] (every external family, also with n 0), "strata": [one
    entry per (capability, family, stratum) with at least one settled record, in that order], "no_external_outcome":
    [{dimension, reason}], "settled_by_the_system_itself": {family: n}}. A stratum entry: capability, family,
    stratum, outcome_source, n, first_settled, last_settled, and below MIN_OUTCOMES "status": "not enough outcomes";
    otherwise "measure" ("log_score": mean nats per reading of `reading.next`, beside "reference" coin and shipped;
    "brier": the mean Brier score of a binary family, beside "reference" base_rate, the Brier of always forecasting
    the observed rate, and "successes": the outcomes that were 1, k of n with its interval) and "score", each figure
    {"value", "interval" (90 %), "n"}. With `as_of`, "history_note" says what it is for `reading.next` (HISTORY_NOTE).
    Reads only."""
    groups = _groups(db, as_of=as_of)
    totals = {}
    for (_, family, _), rows in groups.items():
        totals[family] = totals.get(family, 0) + len(rows)
    own = {family: sum(1 for _ in ledger.settled(db, family, as_of=as_of)) for family in contracts.OWN_PIPELINE_FAMILIES}
    out = {"as_of": as_of, "min_outcomes": contracts.MIN_OUTCOMES,
            "families": [{"capability": CAPABILITIES[f], "family": f, "outcome_source": SOURCES[f],
                          "n": totals.get(f, 0)} for f in EXTERNAL_FAMILIES],
            "strata": [entry(key, rows) for key, rows in sorted(groups.items())],
            "no_external_outcome": [{"dimension": d, "reason": r} for d, r in NO_EXTERNAL_OUTCOME],
            "settled_by_the_system_itself": own}
    if as_of is not None:
        out["history_note"] = HISTORY_NOTE
    return out


def _wilson(k, n) -> dict:
    p = k / n
    centre = (p + Z ** 2 / (2 * n)) / (1 + Z ** 2 / n)
    half = Z / (1 + Z ** 2 / n) * math.sqrt(p * (1 - p) / n + Z ** 2 / (4 * n * n))
    return {"value": p, "interval": [max(0.0, centre - half), min(1.0, centre + half)], "n": n}


def calibration(db, family, *, as_of=None) -> dict:
    """How the stated chances of one external family matched what happened (sections 4, 5): {"family", "n"} and,
    with at least MIN_OUTCOMES settled records, "bins" (ten equal-width bins of the forecast p, only those holding a
    forecast: lower, upper, n, happened (how many outcomes were 1), mean_forecast, observed: the share of outcomes that were 1 with its 90 % Wilson
    interval) and, for a binary family, "reliability" (the ledger's Brier decomposition term with its interval);
    below it "status": "not enough outcomes". ValueError for a family settled by the system itself or not of Wave
    1. Reads only."""
    if family not in EXTERNAL_FAMILIES:
        raise ValueError(f"{family!r} is not a family with an external outcome {EXTERNAL_FAMILIES}")
    rows = [r for r in ledger.settled(db, family, as_of=as_of) if r.outcome_source != contracts.OUTCOME_SOURCES[4]]
    out = {"family": family, "n": len(rows)}
    if len(rows) < contracts.MIN_OUTCOMES:
        return out | {"status": contracts.NOT_ENOUGH}
    held = {}
    for r in rows:
        p = float(r.distribution["p"])
        held.setdefault(min(int(p * BINS), BINS - 1), []).append((p, r.outcome["value"]))
    bins = [{"lower": b / BINS, "upper": (b + 1) / BINS, "n": len(items),
             "happened": sum(1 for _, y in items if y == 1),
             "mean_forecast": math.fsum(p for p, _ in items) / len(items),
             "observed": _wilson(sum(1 for _, y in items if y == 1), len(items))}
            for b, items in sorted(held.items())]
    out["bins"] = bins
    if family != "reading.next":
        out["reliability"] = ledger.score(rows)["decomposition"]["reliability"]
    return out


def _period(name, value):
    try:
        since, until = value
        ok = all(isinstance(t, (int, float)) and not isinstance(t, bool) and math.isfinite(t) for t in (since, until))
    except (TypeError, ValueError):
        ok = False
    if not ok or since > until:
        raise ValueError(f"{name} must be a period (since, until) of two finite times in seconds, since <= until")
    return float(since), float(until)


def retention(db, *, a, b) -> dict:
    """The same strata on external outcomes in two periods (section 9): `a` and `b` are periods (since, until) in
    seconds, settlement times inclusive. {"a", "b", "strata": [{capability, family, stratum, "a": entry, "b": entry,
    "change"}]} for every stratum settled in either period, where an entry is the registry's for that period and
    "change" is the score of b minus the score of a with a 90 % interval (normal, the two periods' standard errors
    combined) when both periods hold at least MIN_OUTCOMES outcomes, else "status": "not enough outcomes". For
    `reading.next` a higher log score is better; for a Brier score a lower one. Reads only."""
    a, b = _period("a", a), _period("b", b)
    first = _groups(db, since=a[0], as_of=a[1])
    second = _groups(db, since=b[0], as_of=b[1])
    strata = []
    for key in sorted(set(first) | set(second)):
        ea, eb = entry(key, first.get(key, [])), entry(key, second.get(key, []))
        item = {"capability": key[0], "family": key[1], "stratum": key[2], "a": ea, "b": eb}
        if "score" in ea and "score" in eb:
            sa, sb = ea["score"], eb["score"]
            se = math.hypot((sa["interval"][1] - sa["interval"][0]) / (2 * Z),
                            (sb["interval"][1] - sb["interval"][0]) / (2 * Z))
            change = sb["value"] - sa["value"]
            item["change"] = {"value": change, "interval": [change - Z * se, change + Z * se],
                              "n": [sa["n"], sb["n"]]}
        else:
            item["change"] = {"status": contracts.NOT_ENOUGH}
        strata.append(item)
    return {"a": list(a), "b": list(b), "strata": strata}


__all__ = ["CAPABILITIES", "EXTERNAL_FAMILIES", "NO_EXTERNAL_OUTCOME", "calibration", "entry", "registry", "retention"]
