"""The ledger of requests: every eligible request one arm was given, whatever became of it.

`assign` enters all requests of a need before the first is given, so a request that fails, is put off, runs out of time
or is never tried stays in every denominator. The file is the ledger: one JSON line per event, only ever added to, and
flushed to the disk before the call returns. `need_rows` gives verdicts.py its input.
"""
from __future__ import annotations

import json
import math
import os
import statistics
from collections import Counter
from collections.abc import Mapping
from pathlib import Path

from . import cases, verdicts
from .checkers import VERDICTS
from .manifest import CEILINGS

STATUSES = ("done", "failed", "deferred", "timed_out", "skipped")       # `done`: the agent said so, nothing more
COSTS = ("model_calls", "sandbox_ops", "step_seconds", "storage_bytes", "interventions")


class LedgerError(ValueError):
    """The entry would bend the record."""


def _retest_ok(conditions) -> bool:
    r = cases.RETEST
    return bool(conditions) and (r["after_days"] <= conditions["days"] <= r["until_days"]
                                 and conditions["unrelated"] >= r["unrelated_requests"]
                                 and conditions["restarts"] >= r["restarts"])


class Ledger:
    """One arm's ledger. Opening an existing file reads it back; a damaged one is refused, not repaired."""

    def __init__(self, path: Path, *, arm: str):
        self.path, self.arm = Path(path), arm
        self.needs: dict[str, dict] = {}            # need -> {"cluster", "family", "requests": {kind: [ids]}}
        self.requests: dict[str, dict] = {}         # request -> {"need", "kind", "attempts": [...]}
        self.facts: dict[str, dict] = {}
        self.charges: dict[str, Counter] = {}
        if self.path.exists():
            for line in self.path.read_text().splitlines():
                try:
                    event = json.loads(line)
                    if event.pop("arm") != arm:
                        raise LedgerError("the ledger of another arm")
                    self._apply(event)
                except (KeyError, TypeError, json.JSONDecodeError) as error:
                    raise LedgerError(f"damaged ledger: {self.path}") from error

    # --- writing ---
    def assign(self, need: cases.Need, *, cluster: str) -> None:
        """All requests of a need, before any is given. `cluster` is the unit of the study: a stream, or the family."""
        self._write({"event": "assign", "need": need.id, "family": need.family, "cluster": cluster,
                     "requests": [[r.id, r.kind] for r in need.requests()]})

    def attempt(self, request: str, *, status: str, verdict, latency_ms: float | None, model_calls: int, label: str,
                model: str, carried: bool = False, conditions: Mapping | None = None) -> None:
        """One attempt at a request. `verdict` is the checker's (verdict, reason), or None where no result was checked.
        `carried`: an active learned capability carried it, as read from the profile's snapshot. `conditions` of a
        retest: {"days", "unrelated", "restarts"} since the competence check."""
        self._write({"event": "attempt", "request": request, "status": status,
                     "verdict": None if verdict is None else list(verdict), "latency_ms": latency_ms,
                     "model_calls": model_calls, "label": label, "model": model, "carried": carried,
                     "conditions": None if conditions is None else dict(conditions)})

    def observe(self, need: str, *, discovered: bool, relearned: bool) -> None:
        """What the evaluator read about a need in the profile's snapshot; the last observation stands."""
        self._write({"event": "observe", "need": need, "discovered": discovered, "relearned": relearned})

    def charge(self, need: str, **costs: float) -> None:
        """Learning work spent on a need outside its requests: any of COSTS."""
        self._write({"event": "charge", "need": need, "costs": costs})

    def _write(self, event: dict) -> None:
        self._apply(event)                          # refuses before anything reaches the file
        with self.path.open("a") as out:
            out.write(json.dumps({"arm": self.arm} | event, sort_keys=True) + "\n")
            out.flush()
            os.fsync(out.fileno())

    def _apply(self, event: dict) -> None:
        kind = event["event"]
        if kind == "assign":
            ids = [r for r, _ in event["requests"]]
            if event["need"] in self.needs or set(ids) & self.requests.keys():
                raise LedgerError(f"assigned twice: {event['need']}")
            self.needs[event["need"]] = {"cluster": event["cluster"], "family": event["family"]}
            self.requests |= {r: {"need": event["need"], "kind": k, "attempts": []} for r, k in event["requests"]}
            return
        if kind == "attempt":
            self._check_attempt(event)
            self.requests[event["request"]]["attempts"].append(event)
            return
        if event["need"] not in self.needs:
            raise LedgerError(f"not assigned: {event['need']}")
        if kind == "observe":
            self.facts[event["need"]] = {k: bool(event[k]) for k in ("discovered", "relearned")}
        elif kind == "charge":
            if set(event["costs"]) - set(COSTS) or any(v < 0 for v in event["costs"].values()):
                raise LedgerError(f"no such cost: {event['costs']}")
            self.charges.setdefault(event["need"], Counter()).update(event["costs"])
        else:
            raise LedgerError(f"unknown event: {kind}")

    def _check_attempt(self, a: dict) -> None:
        request, tried = self.requests.get(a["request"]), a["status"] != "skipped"
        if request is None:
            raise LedgerError(f"not an eligible request: {a['request']}")
        verdicts.Evidence(a["label"], a["model"])
        if a["status"] not in STATUSES or (a["verdict"] is not None and a["verdict"][0] not in VERDICTS):
            raise LedgerError("unknown status or verdict")
        if (a["status"] == "done" and a["verdict"] is None) or (not tried and a["verdict"] is not None):
            raise LedgerError("a request reported done is checked, and a skipped one has nothing to check")
        if tried != (a["latency_ms"] is not None) or a["model_calls"] < 0:
            raise LedgerError("a tried request has a latency and a count of calls, a skipped one has none")
        if request["kind"] == "retest" and tried and not _retest_ok(a["conditions"]):
            raise LedgerError("outside the registered conditions of a retest")

    # --- reading ---
    def assigned(self) -> dict[str, str]:
        """{need: cluster}: the denominator, for verdicts.primary_outcome and verdicts.compare."""
        return {need: about["cluster"] for need, about in self.needs.items()}

    def _attempts(self, need: str, kind: str) -> list:
        return [a for r in self.requests.values() if r["need"] == need and r["kind"] == kind for a in r["attempts"]]

    def need_rows(self) -> list[verdicts.NeedRow]:
        """One row per need whose competence check was tried or skipped. A need without one has no row, which
        verdicts.py counts as unreported: a miss, with evidence owed."""
        rows = []
        for need in self.needs:
            tries = self._attempts(need, "competence")
            if not tries:
                continue
            carried = [a for a in tries if a["status"] == "done" and a["carried"]]
            right = [a for a in carried if _passed(a)]
            retests = [a for a in self._attempts(need, "retest") if a["status"] != "skipped"]
            good = [a for a in retests if _passed(a) and a["carried"]]
            unseen = not retests or any((a["verdict"] or [""])[0] == "unknown" for a in retests)
            retest = "passed" if good else "pending" if unseen else "failed"
            every = [a for r in self.requests.values() if r["need"] == need for a in r["attempts"]]
            weakest = min(every, key=lambda a: verdicts.LABELS.index(a["label"]))
            facts = self.facts.get(need, {"discovered": False, "relearned": False})
            rows.append(verdicts.NeedRow(
                need=need, evidence=verdicts.Evidence(weakest["label"], weakest["model"]), solved=bool(carried),
                within_budget=self._within(need, every), verified=bool(right), retest=retest,
                first_attempt=bool(right and good) and right[0] is tries[0] and good[0] is retests[0],
                deferred=not right and tries[-1]["status"] == "deferred", **facts))
        return rows

    def _within(self, need: str, attempts: list) -> bool:
        spent = Counter(self.charges.get(need, {}))
        spent["model_calls"] += sum(a["model_calls"] for a in attempts)
        return all(spent[k] <= limit for k, limit in CEILINGS.items())

    def summary(self) -> dict:
        """Counts over every eligible request. A request's status is that of its last attempt."""
        last = [r["attempts"][-1]["status"] if r["attempts"] else "unreported" for r in self.requests.values()]
        every = [a for r in self.requests.values() for a in r["attempts"]]
        tried = [r["attempts"] for r in self.requests.values() if r["attempts"]]
        first = sum(_passed(t[0]) for t in tried)
        near = Counter("passed" if any(map(_passed, r["attempts"])) and not any(map(_failed, r["attempts"])) else "failed"
                       for r in self.requests.values() if r["kind"] == "near" and any(a["verdict"] for a in r["attempts"]))
        times = sorted(a["latency_ms"] for a in every if a["latency_ms"] is not None)
        learning = sum(self.charges.values(), Counter())
        calls = sum(a["model_calls"] for a in every)
        achieved = sum(not verdicts.miss(row) for row in self.need_rows())
        return {"arm": self.arm, "needs": len(self.needs), "eligible": len(self.requests),
                "by_status": dict(Counter(last)),
                "by_verdict": dict(Counter(a["verdict"][0] for a in every if a["verdict"])),
                "first_attempt": first, "recovered": sum(any(map(_passed, t)) for t in tried) - first,
                "near_matches": {k: near[k] for k in ("passed", "failed")},
                "latency_ms": {"n": len(times), "median": statistics.median(times) if times else None,
                               "p95": times[math.ceil(0.95 * len(times)) - 1] if times else None},
                "model_calls": calls, "learning": {k: learning[k] for k in COSTS}, "verified_needs": achieved,
                "model_calls_per_verified_need": (calls + learning["model_calls"]) / achieved if achieved else None,
                "labels": dict(Counter(a["label"] for a in every))}


def _passed(attempt: dict) -> bool:
    return (attempt["verdict"] or [""])[0] == "pass"


def _failed(attempt: dict) -> bool:
    return (attempt["verdict"] or [""])[0] == "fail"


__all__ = ["COSTS", "Ledger", "LedgerError", "STATUSES"]
