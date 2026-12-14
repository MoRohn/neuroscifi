"""Selective consolidation (PREDICTIVE spec 1.2, 1.3 "Consolidation", AM6, AM11; directive section 5.3-5.4): resolved
decision records become a new candidate version of the associations.

`consolidate(db, now, *, budget, order)` takes the resolved records no version has consumed yet, makes a candidate
whose parent is the newest live version (its active associations copied), and spends at most `budget` records on it,
in one of two orders, so the two can be compared under the same budget:

- `priority`: highest first by
      priority(r) = w(r) * min(1, |v - m| / ((n + 3) * (margin + MARGIN_EPS))) * (k + 1) / (N + K)
  the estimated decision change times the likelihood of meeting the situation again. v is the record's measured
  later cost (estimate.critic_cost); m and n are the parent's critic forecast and support for (point, cues, chosen) in
  the record's scope (m = 0.5, n = 0 when the parent has none), so |v - m| / (n + 3) is how far one more outcome moves the
  smoothed estimate (surprises move it most); margin is the distance from m to the nearest critic forecast of
  another allowed choice in the same cues, an untried or abstaining one counted at deliberate.UNKNOWN_COST (0.5) as
  deliberation counts it (1 when no other choice is allowed: nothing can change), so a near-miss, an estimate close
  to changing the decision, scores high; k is how many pending records share the record's (scope, cues) situation, N the pending
  records and K the distinct situations (recurrence). w = REPLAY_WEIGHT (2) for a successful exception (a decision
  taken under a learned reflex exception that was supported) and for a regression case (an outcome at least SURPRISE,
  0.5, from the parent's supported forecast: a previously reliable estimate failing), else 1. A record
  with a replay or self-generated source, or no observed consequence, has priority 0; the loop's own read-back
  (`internal_readback`) is usable for the scope's local estimates and has a priority like any other.
- `uniform`: a fixed pseudo-random order (the SHA-256 of the record's id), blind to content.

Each processed record updates only the keys it touches, in its scope (the `shared` scope gets only fixed-word keys
of SHARED_KINDS): `world` (each effect observed or not, unless the result was missing or attributed to an
observation error: then counted missing), `critic` (the measured cost at the record's decision point: the key is (point, cues, choice), so after_write and
before_retry consequences never mix; missing when not observed), `ego` (when the
record names a channel and an environment class: the channel agreed unless the attribution is `observation_error`;
an unknown resolution is missing), `cue` (for each cue word: was the later cost above COSTLY, also in `shared`),
`order` (an observing choice: did it settle the question; in `shared` the association of AM6,
relations.SHARED_ORDER_KEY, for records whose cues hold `redundant_confirmation`, and the choice word alone,
relations.SHARED_POOLED_KEY, for every observing record: the rate of observing pooled over all cues, which a
learned cue preference must beat, with 90 % intervals apart, before webcortex/foresee.learned moves a candidate).
Counts decay by the half-life as they are added (estimate.Table).

Outcome sources. An external source (the owner, a checker, an authoritative or independent reading) is competence
evidence: counted in the scope and, for the kinds that cross, in `shared`. The loop's own read-back
(`internal_readback`: the readings the loop itself made, its views and the runner's final check, which can lag) is
counted as an outcome in its OWN scope's keys, so the scope's local estimates can use it, and marked in each key's
`internal` count; it is never counted in the `shared` scope (no competence evidence crosses scopes) and the summary
reports it in `internal`, not `counted`. A replay or self-generated example is counted only in the keys' `internal`
count, never as an outcome. `_external` is the competence rule, `_local` what local estimates may use. The critic keys
carry the decision point: the adopted version built before the point was added holds keys without it, which nothing
reads and which decay; the next consolidation passes rebuild the critic from new records (and the owner adopts the
version they make).

Contradiction. A key whose estimate was supported before the pass and receives an outcome at least
CONTRADICTION_GAP (0.8) from that forecast (an outcome it gave at most a one-in-five chance) counts a contradiction;
any other outcome resets the count. At CONTRADICTION_LIMIT (3) in a row the association is retired (state `retired`: no estimator reads it, and
the next candidate starts the key afresh): a familiar estimate that stopped holding is dropped, while a calibrated
forecast of 0.8 is retired by chance once in 125 runs of three outcomes at most.

Irreducible noise (the stop rule). A key is noise when the parent's critic estimate has support >= NOISE_SUPPORT
(40), a 90 % interval narrower than NOISE_WIDTH (0.25) and outcomes whose standard deviation is at least NOISE_SPREAD
(0.25): the cues and the choice do not determine the outcome, its mean is already known to within the interval, and
more records would only narrow the estimate of a mixed outcome, not reveal what decides it (that takes a new cue, not
more of the same records). Its pending records are marked consumed without being counted and without spending budget (`noise` in the summary); as
the counts decay the interval widens and the key is counted again.

Contrast (skill boundaries). For each skill whose `use_reflex` decisions in a scope have at least EXCEPTION_MIN (3)
supported and EXCEPTION_MIN contradicted outcomes from external sources, the cue words present in every failure and
in no success form a `skill_exception` association (key: the skill's digest and those cues; counts: failures among
all). Outcomes independent of the cues leave that set empty, and nothing is written.

Where it runs (`consolidation_pass`, only while foresight.mode is not off): the part `foresight` of the nervous idle
pass (nervous/consolidate.py) and Sleep's sub-step `foresight.consolidate` (sleep/phases.py, body `sleep_step`, probe
`sleep_probe`). A pass counts at most PASS_RECORDS records in priority order, stops between records when its caller's
stop check holds, drops the exceptions of skills no longer usable (`drop_skill_exceptions`: a forget through a dependent
artifact), and moves its candidate to shadow. It never adopts: only the owner's command does (`nsf nervous foresight
adopt`). `shadow_report` compares a version, on the resolved decisions that did not build it, with what was chosen and
how it ended (its docstring).
"""
from __future__ import annotations

import hashlib
import math

from ..instance.errors import NotFound
from . import config, relations, store
from . import select as selection
from .deliberate import UNKNOWN_COST
from .estimate import (HALF_LIFE_DAYS, Z90, Cell, Table, binary_estimate, brier, critic_cost,
                       mean_estimate)

ORDERS = ("priority", "uniform")
SHARED_KINDS = ("world", "critic", "cue", "order")
SUMMARY_KEYS = ("records", "counted", "internal", "missing", "noise", "keys", "retired", "exceptions", "budget",
                "spent", "order")
MARGIN_EPS = 0.05
REPLAY_WEIGHT = 2.0
COSTLY = 0.5
CONTRADICTION_LIMIT = 3
CONTRADICTION_GAP = 0.8
SURPRISE = 0.5
NOISE_SUPPORT = 40
NOISE_WIDTH = 0.25
NOISE_SPREAD = 0.25
EXCEPTION_MIN = 3


def _cost(record):
    c = record["consequence"]
    return None if c is None else critic_cost(c["unresolved"], c["retries"], c["seconds"])


def _external(record):
    return record["outcome_source"] in relations.EXTERNAL_SOURCES


def _local(record):
    """Usable for the scope's own estimates: external evidence or the loop's own read-back."""
    return _external(record) or record["outcome_source"] == "internal_readback"


class _Parent:
    """The parent version's critic estimates, read per scope once."""

    def __init__(self, db, version, half_life_days):
        self.db, self.version, self.half_life_days, self.cache = db, version, half_life_days, {}

    def critic(self, scope):
        if scope not in self.cache:
            self.cache[scope] = (store.estimators(self.db, scope, version=self.version,
                                                  half_life_days=self.half_life_days).critic
                                 if self.version else store.empty().critic)
        return self.cache[scope]


def _noise(estimate) -> bool:
    if estimate is None or estimate.support < NOISE_SUPPORT:
        return False
    lo, hi = estimate.interval90
    return hi - lo < NOISE_WIDTH and _spread(estimate) >= NOISE_SPREAD


def _spread(estimate):
    # The interval of a smoothed mean is mean +- Z90 * sd / sqrt(n + 2): the outcomes' own spread is read back from it.
    lo, hi = estimate.interval90
    return (hi - lo) / (2 * Z90) * math.sqrt(estimate.support + 2)


def priority(record, parent_critic, recurrence: float, now: float) -> float:
    """The priority of one record (module docstring); `recurrence` = (k + 1) / (N + K)."""
    v = _cost(record)
    if v is None or not _local(record):
        return 0.0
    e = parent_critic.estimate(record["point"], record["cues"], record["chosen"], now)
    m, n = (0.5, 0.0) if e is None else (e.forecast, e.support)
    others = [parent_critic.estimate(record["point"], record["cues"], c, now) for c in record["allowed"] if c != record["chosen"]]
    others = [UNKNOWN_COST if o is None or o.abstained else o.forecast for o in others]
    margin = min(abs(m - o) for o in others) if others else 1.0
    change = min(1.0, abs(v - m) / ((n + 3) * (margin + MARGIN_EPS)))
    exception = record["context"].get("reflex_state") == "learned_exception" and record["resolution"] == "supported"
    regression = e is not None and not e.abstained and abs(v - m) >= SURPRISE
    return (REPLAY_WEIGHT if exception or regression else 1.0) * change * recurrence


def _uniform(record):
    return hashlib.sha256(record["id"].encode()).hexdigest()


class _Work:
    """The candidate's touched associations, in memory until written back."""

    def __init__(self, db, version, half_life_days):
        self.db, self.version, self.half_life_days = db, version, half_life_days
        self.tables, self.rows = {}, {}

    def _table(self, scope, kind):
        return self.tables.setdefault((scope, kind), Table(self.half_life_days))

    def _load(self, scope, kind, key, at, binary):
        if (scope, kind, key) not in self.rows:
            held = store.assoc_row(self.db, self.version, scope, kind, key)
            base = None
            if held is not None and held["state"] == "active":
                self._table(scope, kind).load(key, store.cell_of(held))
                cell = self._table(scope, kind).cell(key, at)
                if cell is not None and cell.n > 0:
                    e = (binary_estimate if binary else mean_estimate)(cell, at)
                    base = None if e.abstained else e.forecast
                self.rows[(scope, kind, key)] = [held["contradictions"], "active", base]
            else:
                self.rows[(scope, kind, key)] = [0, "active", None]
        return self.rows[(scope, kind, key)]

    def add(self, scope, kind, key, value, at, *, internal=False, own=False, binary=True):
        """Count one outcome; an outcome (external or the loop's own, not a replay's) far from the key's supported
        forecast as it stood before this pass counts a contradiction (module docstring). `own`: the loop's own
        read-back (estimate.Table.add)."""
        mark = self._load(scope, kind, key, at, binary)
        if mark[1] == "retired":
            return
        if value is not None and not internal and mark[2] is not None:
            mark[0] = mark[0] + 1 if abs(value - mark[2]) >= CONTRADICTION_GAP else 0
            if mark[0] >= CONTRADICTION_LIMIT:
                mark[1] = "retired"
        self._table(scope, kind).add(key, value, at, internal=internal, own=own)

    def write(self):
        retired = 0
        for (scope, kind, key), (contradictions, state, _) in sorted(self.rows.items()):
            cell = self._table(scope, kind).raw(key) or Cell()
            store.put_assoc(self.db, self.version, scope, kind, key, cell, contradictions=contradictions, state=state)
            retired += state == "retired"
        return len(self.rows), retired


def _count(work, record, at):
    """Update the keys one record touches (module docstring). The loop's own read-back counts in its own scope only."""
    source = record["outcome_source"]
    own = source == "internal_readback"
    internal = source in relations.INTERNAL_SOURCES and not own     # a missing result is counted missing
    scope, cues, chosen = record["scope"], record["cues"], record["chosen"]
    trusted = record["observed"] is not None and record["attribution"] != "observation_error"
    where_shared = () if own else (relations.SHARED_SCOPE,)         # no competence evidence crosses scopes
    for effect in relations.EFFECTS:
        value = float(effect in record["observed"]) if trusted else None
        work.add(scope, "world", relations.key(cues, chosen, effect), value, at, internal=internal, own=own)
    cost = _cost(record)
    work.add(scope, "critic", relations.key(record["point"], cues, chosen), cost, at, internal=internal, own=own,
             binary=False)
    context = record["context"]
    if "channel" in context and "env_class" in context:
        agreed = None if record["resolution"] == "unknown" else float(record["attribution"] != "observation_error")
        work.add(scope, "ego", relations.key(context["env_class"], context["channel"]), agreed, at,
                 internal=internal, own=own)
    if cost is not None:
        for word in cues.words:
            for where in (scope, *where_shared):
                work.add(where, "cue", relations.key(word), float(cost > COSTLY), at, internal=internal, own=own)
    if chosen in relations.OBSERVING:
        settled = None if record["resolution"] == "unknown" else float(record["resolution"] == "supported")
        work.add(scope, "order", relations.key(cues, chosen), settled, at, internal=internal, own=own)
        for where in where_shared:
            work.add(where, "order", relations.SHARED_POOLED_KEY, settled, at, internal=internal)
            if "redundant_confirmation" in cues:
                work.add(where, "order", relations.SHARED_ORDER_KEY, settled, at, internal=internal)


def _exceptions(db, version, scopes_skills):
    """The skill_exception associations of the contrast rule, for the (scope, skill) pairs touched."""
    written = 0
    for scope, skill in sorted(scopes_skills):
        outcomes = [d for d in store.decisions(db, scope=scope, resolved=True)
                    if d["context"].get("skill") == skill and d["chosen"] == "use_reflex" and _local(d)
                    and d["resolution"] in ("supported", "contradicted")]
        failures = [set(d["cues"].words) for d in outcomes if d["resolution"] == "contradicted"]
        successes = [set(d["cues"].words) for d in outcomes if d["resolution"] == "supported"]
        if len(failures) < EXCEPTION_MIN or len(successes) < EXCEPTION_MIN:
            continue
        boundary = relations.cues(*(set.intersection(*failures) - set.union(*successes)))
        if not boundary.words:
            continue
        at = max(d["resolved_at"] for d in outcomes)
        n = float(len(failures) + len(successes))
        store.put_assoc(db, version, scope, "skill_exception", relations.key(store.skill_key(skill), boundary),
                        Cell(n=n, s=float(len(failures)), ss=float(len(failures)), hi=float(len(failures)), at=at,
                             last_at=at))
        written += 1
    return written


def consolidate(db, now: float, *, budget: int, order: str = "priority",
                half_life_days: float = HALF_LIFE_DAYS, stop=None) -> dict:
    """Make a candidate version from the pending resolved records (module docstring). Returns the summary
    (SUMMARY_KEYS), the candidate's id (`version`, None when nothing was pending), the ids processed in order
    (`processed`) and whether `stop` ended it early (`stopped`). `stop()` (the caller's time bound and stop check) is
    asked before the candidate is made and before each record is counted; once it holds, the records not yet counted
    stay pending for the next pass (they are within the budget's top records, counted in time order)."""
    relations.check_word(order, ORDERS, "order")
    if isinstance(budget, bool) or not isinstance(budget, int) or budget < 0:
        raise ValueError("budget is a whole number of records >= 0")
    with store.transaction(db):
        pending = store.decisions(db, pending=True)
        summary = dict.fromkeys(SUMMARY_KEYS, 0) | {"records": len(pending), "budget": budget, "order": order}
        if not pending:
            return summary | {"version": None, "processed": [], "stopped": False}
        if stop is not None and stop():
            return summary | {"version": None, "processed": [], "stopped": True}
        parent = _Parent(db, store.newest(db), half_life_days)
        candidate = store.create_version(db, now)
        noise, live = [], []
        for r in pending:
            critic = parent.critic(r["scope"])
            (noise if _noise(critic.estimate(r["point"], r["cues"], r["chosen"], now)) else live).append(r)
        if order == "priority":
            situations = {}
            for r in live:
                situations[(r["scope"], r["cues"].text())] = situations.get((r["scope"], r["cues"].text()), 0) + 1
            total, kinds = len(live), len(situations)
            ranked = sorted(live, key=lambda r: (
                -priority(r, parent.critic(r["scope"]), (situations[(r["scope"], r["cues"].text())] + 1)
                          / (total + kinds), now), r["resolved_at"], r["id"]))
        else:
            ranked = sorted(live, key=_uniform)
        chosen = ranked[:budget]
        work = _Work(db, candidate, half_life_days)
        skills, done, stopped = set(), [], False
        for r in sorted(chosen, key=lambda r: (r["resolved_at"], r["id"])):     # counted in time order (decay)
            if stop is not None and stop():
                stopped = True
                break
            done.append(r)
            _count(work, r, r["resolved_at"])
            if r["outcome_source"] in relations.INTERNAL_SOURCES:
                summary["internal"] += 1
            elif not _external(r) or (r["consequence"] is None and r["observed"] is None):
                summary["missing"] += 1
            else:
                summary["counted"] += 1
            if r["point"] == "skill_match" and r["context"].get("skill") and _local(r):
                skills.add((r["scope"], r["context"]["skill"]))
        summary["keys"], summary["retired"] = work.write()
        summary["exceptions"] = _exceptions(db, candidate, skills)
        summary["noise"], summary["spent"] = len(noise), len(done)
        store.mark_consolidated(db, [r["id"] for r in done + noise], candidate)
        store.set_summary(db, candidate, summary)
    counted = {r["id"] for r in done}
    return summary | {"version": candidate, "processed": [r["id"] for r in chosen if r["id"] in counted],
                      "stopped": stopped}


def skill_exceptions(db, scope: str, skill_id: str, *, version: str | None = None, which: str = "adopted") -> tuple:
    """The cue sets under which the skill failed while it succeeded without them, in `scope` (Cues values), from
    `version` or the version in state `which`. A context holding every word of one of them is an exception."""
    if version is None:
        version = store.current(db, which)
        if version is None:
            return ()
    digest = store.skill_key(skill_id)
    out = []
    for a in store.assoc_rows(db, version, scope=scope, kind="skill_exception"):
        parts = relations.parse_key(a["key"])
        if parts[0] == digest:
            out.append(parts[1])
    return tuple(out)


def exception_applies(exceptions, cues: relations.Cues) -> bool:
    """Whether `cues` hold every word of one of `exceptions` (the veto's check: pure)."""
    return any(set(e.words) <= set(cues.words) for e in exceptions)


# ---- the consolidation pass (the nervous idle pass's part `foresight` and Sleep's `foresight.consolidate`) -----------

PASS_RECORDS = 500                 # records one pass counts at most
PASS_KEYS = ("records", "spent", "made", "shadow", "retired", "exceptions", "dropped")
TASK_SECONDS = 3600.0              # the longest a task can run: nervous/config.py INTS["max_seconds"]'s upper bound (the
                                   # owner may set a task's seconds up to it; tests/nervous/test_foresight_orphans.py
                                   # keeps the two equal); foresight cannot import nervous, so the number is copied


def consolidation_pass(db, now: float, *, live_skills=None, budget: int = PASS_RECORDS, stop=None) -> dict:
    """One bounded consolidation: only while `foresight.mode` is observe, shadow or active (off: nothing is read or
    written, `ran` False). In one transaction: the pending records become a candidate (`consolidate`, priority order,
    at most `budget` records, `stop` asked before each), the skill_exception associations of skills not among
    `live_skills` go from every version (`drop_skill_exceptions`; None: the caller cannot tell, nothing is dropped),
    and the candidate moves to shadow (the shadow version before it is retired). First, a decision still open after
    a task's longest lifetime (TASK_SECONDS: its lease was lost before the task ended, or it crashed) is resolved
    `unknown` with a missing outcome (`store.resolve_orphans`), so that nothing learns from it. Nothing is adopted
    here: only the owner's command adopts. Returns the counts of PASS_KEYS, `ran`, `stopped`, `orphans` (the
    decisions just resolved; not a PASS_KEY, which the Sleep record pins) and the shadow version's id (`version`,
    None when nothing was made)."""
    out = dict.fromkeys(PASS_KEYS, 0) | {"ran": False, "stopped": False, "version": None, "orphans": 0}
    if not store.present(db) or config.mode(db) == "off":
        return out
    with store.transaction(db):
        out["orphans"] = store.resolve_orphans(db, now, TASK_SECONDS)
        found = consolidate(db, now, budget=budget, order="priority", stop=stop)
        if live_skills is not None:
            out["dropped"] = drop_skill_exceptions(db, live_skills)
        if found["version"] is not None:
            store.to_shadow(db, found["version"], now, "consolidation")
            out |= {"made": 1, "shadow": 1, "version": found["version"]}
    return out | {"ran": True, "stopped": found["stopped"], "records": found["records"], "spent": found["spent"],
                  "retired": found["retired"], "exceptions": found["exceptions"]}


def drop_skill_exceptions(db, live_skills) -> int:
    """Forgetting through a dependent artifact (directive 5.4): a skill_exception names a skill, so when that skill can
    no longer be used (retired, rolled back, its steps cleared when a task it came from was forgotten, or gone) its
    exceptions go from every version. `live_skills`: the ids of the skills that may still be used. Returns how many
    associations went."""
    return store.drop_skill_exceptions(db, {store.skill_key(s) for s in live_skills})


def sleep_step(db, now: float, *, live_skills=None, stop=None, budget: int = PASS_RECORDS) -> dict:
    """The body of Sleep's `foresight.consolidate` (sleep/phases.py): one consolidation_pass; Sleep's result {"n":
    records counted, "made": versions made}, or {"skipped": "gate_closed"} when the mode was switched off meanwhile."""
    out = consolidation_pass(db, now, live_skills=live_skills, budget=budget, stop=stop)
    if not out["ran"]:
        return {"skipped": "gate_closed"}
    return {"n": out["spent"], "made": out["made"]}


def sleep_probe(db, since: float) -> dict | None:
    """The probe of `foresight.consolidate`: Sleep's result when a pass made a version at or after `since` (the cycle's
    opening), else None (nothing made: running the step again only finds what is pending)."""
    held = store.made_since(db, since)
    return None if held is None else {"n": int(held["summary"].get("spent", 0)), "made": 1}


# ---- shadow evaluation (directive 5.4: candidates evaluated in shadow before the owner adopts) ---------------------

SPARSE = 20                         # fewer out-of-sample decisions (or forecasts) than this: the figures are sparse
REPORT_WARNINGS = ("no_out_of_sample", "sparse", "few_forecasts", "nothing_replayable")


def lineage(db, version_id: str) -> tuple:
    """The version and its ancestors, newest first: the versions whose records built it."""
    out, at = [], version_id
    while at is not None and at not in out:
        held = store.version(db, at)
        if held is None:
            break
        out.append(at)
        at = held["parent"]
    return tuple(out)


def _ended():
    return {"supported": 0, "contradicted": 0, "unknown": 0, "cost": None, "_costs": []}


def shadow_report(db, version_id: str, *, half_life_days: float = HALF_LIFE_DAYS) -> dict:
    """What version `version_id` would have done on the resolved decisions that did not build it (records consumed by
    neither it nor an ancestor: later ones, and those beyond a pass's budget), against what was chosen and how it
    ended. Per decision with a local outcome (external or the loop's own read-back): its world forecasts of the chosen option's effects against the
    effects observed (Brier score; an abstaining or absent estimate counts in `no_forecast`, never as a forecast);
    for the four action decision points, select.decide re-run on the stored inputs with this version's associations
    (route `existing`: it gives no choice of its own, `abstained`; else `same` or `changed`), and for each of `same`
    and `changed` how the choice actually made ended (resolution counts, mean measured cost). Decisions whose
    outcome came from the loop's own read-back are out-of-sample like external ones (they are what a scope's local
    estimates learn from); those with replay or self-generated outcomes (`internal`) or missing ones are counted
    apart. With no out-of-sample decision every figure is None and `warnings` says
    `no_out_of_sample`: no figure stands for a candidate nothing has checked."""
    held = store.version(db, store.check_id(version_id, "version"))
    if held is None:
        raise NotFound(f"no version {version_id}")
    built = set(lineage(db, version_id))
    out = {"version": version_id, "state": held["state"], "out_of_sample": 0, "internal": 0, "missing": 0,
           "replayed": 0, "other_points": 0, "same": 0, "changed": 0, "abstained": 0, "agreement": None,
           "forecasts": 0, "no_forecast": 0, "brier": None, "ended": {"same": _ended(), "changed": _ended()},
           "warnings": []}
    found, forecasts, outcomes = {}, [], []
    for d in store.decisions(db, resolved=True):
        if d["consolidated_in"] in built:
            continue
        if d["outcome_source"] in relations.INTERNAL_SOURCES and d["outcome_source"] != "internal_readback":
            out["internal"] += 1
            continue
        if not _local(d):
            out["missing"] += 1
            continue
        out["out_of_sample"] += 1
        if d["scope"] not in found:
            found[d["scope"]] = store.estimators(db, d["scope"], version=version_id, half_life_days=half_life_days)
        est, at = found[d["scope"]], max(d["committed_at"], held["created_at"])
        if d["observed"] is not None and d["attribution"] != "observation_error":
            for effect in relations.EFFECTS:
                e = est.world.estimate(d["cues"], d["chosen"], effect, at)
                if e is None or e.abstained:
                    out["no_forecast"] += 1
                else:
                    forecasts.append(e.forecast)
                    outcomes.append(effect in d["observed"])
        if d["point"] not in relations.ACTION_POINTS:
            out["other_points"] += 1
            continue
        c = d["context"]
        made = selection.decide(d["point"], d["cues"], tuple(d["allowed"]), c["existing"], world=est.world,
                                critic=est.critic, now=at, budget_remaining=c["budget_remaining"],
                                verify_reserve=c["verify_reserve"], reflex_applies=c["reflex_applies"],
                                reflex_state=c["reflex_state"], candidates_disagree=c["candidates_disagree"],
                                write_uncertain=c["write_uncertain"])
        out["replayed"] += 1
        if made.route.kind == "existing":
            out["abstained"] += 1
            continue
        which = "same" if made.choice == d["chosen"] else "changed"
        out[which] += 1
        out["ended"][which][d["resolution"]] += 1
        cost = _cost(d)
        if cost is not None:
            out["ended"][which]["_costs"].append(cost)
    for ended in out["ended"].values():
        costs = ended.pop("_costs")
        ended["cost"] = round(math.fsum(costs) / len(costs), 4) if costs else None
    chose = out["same"] + out["changed"]
    if chose:
        out["agreement"] = round(out["same"] / chose, 4)
    out["forecasts"] = len(forecasts)
    if forecasts:
        out["brier"] = round(brier(forecasts, outcomes), 4)
    n = out["out_of_sample"]
    out["warnings"] = [w for w, on in (("no_out_of_sample", n == 0), ("sparse", 0 < n < SPARSE),
                                       ("few_forecasts", n > 0 and len(forecasts) < SPARSE),
                                       ("nothing_replayable", n > 0 and out["replayed"] == 0)) if on]
    return out
