"""The night step of the learning cycle: Sleep's phase E sub-steps `learn.1` .. `learn.N` (spec RECURSIVE 10, 15.10,
15.12, 16.4; ADR-122).

sleep/phases.py registers the N sub-steps, kind `probed`, in the plan only while learning is at `propose` (active();
at `off` or `observe` the plan, every row Sleep writes and the report are what they were without this module). Each
sub-step does the next stage of one small state machine, in memory, and writes what it did as ONE `learning_experiments`
row keyed by (cycle, sub-step) in one transaction, its probe being "that row exists" (probe()): running a sub-step
again changes nothing, and a crash between sub-steps resumes at the cursor the last row holds. Sleep's own checks
between sub-steps (foreground, admit, a cancel, the setting) stop the night within one sub-step.

The stages, the row of each saying what it did (`ran`) and what comes next (`stage`):

  detect  learn.1 only. The startup sweep (sweep()); then, in one write transaction, what the records allow settled
          (trace.settle for every epoch), the gap rule (diagnose.open_or_update) and the night's work chosen: a search
          an earlier night left unfinished (its cursor carried over), else the gap with the most support (trace
          references) whose cause allows a change (not diagnose.NO_CHANGE; `open`, or `investigating` with a next
          question other than wait_for_outcomes), moved to `investigating` with the next question `search`.
  sets    the gap's signature (signature()) and candidate.search begun with the decisions left tonight: its practice
          sets drawn, the nearest-state probes when they fit, the fresh-process test's reserve set aside, no
          evaluation yet. One write transaction (it holds the write lock while the sets are drawn: about 4 s).
  slice   candidate.search resumed for at most LEARN_SLICE simulated decisions (and never into the test's reserve),
          computed inside a deferred transaction: no lock is held until it writes. When the search ends: its
          candidate (`proposed`) moves the gap to `candidate` (next: `test`); none beating the parent closes the gap
          (next: wait_for_outcomes, so the gap rule takes it up again only on outcomes settled later); a search that
          could not evaluate anything leaves it `investigating` (next: `search`).
  test    candidate.trial: the fresh-process test on unseen variants and the one keep rule. `eligible` moves the gap
          to `eligible` (next: wait_for_outcomes: the owner decides; nothing is applied); a rejection for
          `new_outcomes` closes it (next: wait_for_outcomes); any other rejection, or a test that did not complete,
          sends it back to `investigating` (next: `search`). trial() writes in its own transactions around the
          child process (a transaction could not be held open across a test of up to candidate.TEST_TIMEOUT); a try
          that crashed in between is recovered: its orphaned test experiment is stopped, a candidate already judged
          is not tested again.
  done    nothing is left tonight.

A search's cursor is the candidate.search state, written as the row's result in the record's fixed words (_encode):
ids never enter it (the gap is the row's gap_id; the search experiment and the candidate are found again by their
gap and their digests; the parent by the digest of its numbers, so a change of the candidate in force since the
search began stops the search). The row's `cursor` column holds how many evaluations the search has done.

The night's budget (config `night`: simulated decisions, updates, CPU seconds, wall seconds, bytes) is the sum of
this cycle's rows' costs, each the sub-step's own spending, recorded as spent: decisions to the unit (the search is
given the decisions left tonight and never spends the test's reserve; a stage starts only when what is left holds
it, the test's reserve included); updates are 0 (the plain search updates nothing); CPU seconds (this process and its
children, os.times) and wall seconds are checked before each stage against its estimate at tonight's measured rate
per simulated decision (DEFAULT_RATE before anything is measured); bytes, the JSON text the sub-step wrote to the
learning record (its row's result and budget, and the experiment and candidate rows it created or finished), are
checked against BYTES_MOST per sub-step. A stage that does not fit ends the sub-step `cycle_budget_spent` with
nothing written: the cursor stays for the next night.

Each sub-step returns Sleep's step result in Sleep's fixed words: {"n": simulated decisions spent},
{"skipped": "cycle_budget_spent"} or {"skipped": "gate_closed"} (learning is no longer at `propose`).

prune(db, now) applies the storage caps of spec 15.12 (record.prune) from Sleep's phase B while learning observes or
proposes. summary(db, cycle_id) is the report's "Learning" section, in plain fixed words.
"""

from __future__ import annotations

import json
import os
import shutil
import tempfile
import time
from pathlib import Path

from ..instance import store
from . import config, record

LEARN_SLICE = 300               # simulated decisions of one search slice, at most (about 1.5 s on the reference host)
SEARCH_SLICES = 8               # slices one night holds: SEARCH_EVALUATIONS (15) at two or more per slice
N = 1 + 1 + SEARCH_SLICES + 1   # detect, sets, the slices, test: Sleep's learn.1 .. learn.N
STAGES = ("detect", "sets", "slice", "test", "done")
DEFAULT_RATE = 0.01             # seconds per simulated decision before tonight measured its own (about 0.007 here)
BYTES_MOST = 4 * record._JSON_MAX   # bytes of the learning record one sub-step writes, at most
GRACE = 60.0                    # seconds: a scratch folder this young may belong to a test whose process is starting
SCRATCH = "learning-scratch-"
# the fewest observations behind a figure of estimate.signature before it shapes the practice variants
SIGNATURE_MIN = {"noise": 20, "change_rate": 50, "reference_reliability": 5}
_PART = ("stratum", "noise", "change_rate", "reference_reliability")
_VERIFIER = "verify-v1"
_TESTED = {"eligible": "as_predicted", "rejected": "not_as_predicted", "abstained": "not_run"}


def active(db) -> bool:
    """Whether the night step is in Sleep's plan: learning at `propose` (a damaged setting reads as off)."""
    return config.load(db).config.mode == "propose"


def plan(db) -> list[str]:
    """The sub-steps' words in Sleep's plan for this individual now: learn.1 .. learn.N at `propose`, else none."""
    return [f"learn.{n}" for n in range(1, N + 1)] if active(db) else []


def _row(db, cycle_id, n):
    return db.execute("SELECT gap_id, cost, result FROM learning_experiments WHERE cycle_id=? AND substep=?",
                      (cycle_id, n)).fetchone()


def probe(db, cycle_id, n) -> dict | None:
    """Sleep's probe of learn.n: its result when the sub-step's row exists, else None."""
    row = _row(db, cycle_id, n)
    return None if row is None else {"n": json.loads(row[1])["decisions"]}


# ---- the night's budget ---------------------------------------------------------------------------------------------

def spent(db, cycle_id) -> dict:
    """What this cycle's sub-steps spent, by budget field."""
    out = dict.fromkeys(config.NIGHT, 0)
    for (text,) in db.execute("SELECT cost FROM learning_experiments WHERE cycle_id=? AND cost IS NOT NULL",
                              (cycle_id,)):
        for key, value in json.loads(text).items():
            if key in out:
                out[key] += value
    return out


def _rates(used) -> tuple:
    """Tonight's CPU and wall seconds per simulated decision, measured once a slice's worth is spent."""
    if used["decisions"] < LEARN_SLICE:
        return DEFAULT_RATE, DEFAULT_RATE
    return used["cpu_seconds"] / used["decisions"], used["wall_seconds"] / used["decisions"]


def _fits(used, budget, decisions, work) -> bool:
    """Whether a stage fits what is left of the night: `decisions` more simulated decisions within the budget, and
    the seconds of `work` simulated decisions at tonight's rates."""
    cpu, wall = _rates(used)
    return (used["decisions"] + decisions <= budget["decisions"] and used["updates"] <= budget["updates"]
            and used["cpu_seconds"] + cpu * work <= budget["cpu_seconds"]
            and used["wall_seconds"] + wall * work <= budget["wall_seconds"]
            and used["bytes"] + BYTES_MOST <= budget["bytes"])


def _clocks() -> tuple:
    times = os.times()
    return sum(times[:4]), time.monotonic()


def _cost(began, decisions, written) -> dict:
    cpu, wall = _clocks()
    return {"decisions": int(decisions), "updates": 0, "cpu_seconds": round(max(0.0, cpu - began[0]), 3),
            "wall_seconds": round(max(0.0, wall - began[1]), 3), "bytes": int(written)}


def _text(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _written(db, table, row_id, columns) -> int:
    """The JSON text `columns` of one row hold."""
    if row_id is None:
        return 0
    total = " + ".join(f"coalesce(length({c}), 0)" for c in columns)
    sql = {"learning_experiments": f"SELECT {total} FROM learning_experiments WHERE id=?",
           "learning_candidates": f"SELECT {total} FROM learning_candidates WHERE id=?"}[table]
    row = db.execute(sql, (row_id,)).fetchone()
    return row[0] if row else 0


_BEGUN = ("design", "budget")               # what a search's or a test's experiment holds when it begins
_ENDED = ("cost", "result")                 # and when it ends
_PROPOSED = ("payload", "lineage")          # a candidate when proposed
_JUDGED = ("training", "test", "reconsider")    # and when judged


def _write(db, cycle_id, n, gap, now, budget, began, *, ran, stage, cursor=None, decisions=0, written=0,
           word="not_run", evaluations=0) -> dict:
    """The sub-step's row, inside the caller's transaction; returns Sleep's step result."""
    result = {"ran": ran, "stage": stage} | (cursor or {})
    written += len(_text(result)) + len(_text(budget))
    eid = record.add_experiment(db, gap, kind="search", execution="search", design=None, verifier=_VERIFIER,
                                budget=budget, now=now, cycle_id=cycle_id, substep=n)
    record.start_experiment(db, eid, now)
    db.execute("UPDATE learning_experiments SET cursor=? WHERE id=?", (int(evaluations), eid))
    record.finish_experiment(db, eid, cost=_cost(began, decisions, written), result=result, result_word=word, now=now)
    return {"n": int(decisions)}


# ---- the step -------------------------------------------------------------------------------------------------------

def step(db, cycle_id, n, budget=None, *, now=None) -> dict:
    """Sub-step learn.n of sleep cycle `cycle_id` (module doc) within the night's `budget` (config `night`'s fields;
    None: the saved settings'). Returns Sleep's step result."""
    now = time.time() if now is None else now
    cfg = config.load(db).config
    if cfg.mode != "propose":
        return {"skipped": "gate_closed"}
    budget = dict(cfg.night if budget is None else budget)
    done = probe(db, cycle_id, n)
    if done is not None:
        return done
    began = _clocks()
    if n == 1:
        sweep()
        return _detect(db, cycle_id, now, budget, began)
    last = db.execute("SELECT gap_id, result FROM learning_experiments WHERE cycle_id=? AND substep<? "
                      "ORDER BY substep DESC LIMIT 1", (cycle_id, n)).fetchone()
    if last is None:
        return {"n": 0}
    gap, cursor = last[0], json.loads(last[1])
    stage = cursor.pop("stage")
    cursor.pop("ran")
    used = spent(db, cycle_id)
    if stage == "done":
        return {"n": 0}
    if stage == "sets":
        from . import candidate, practice
        if not _fits(used, budget, 1, candidate.POOL * (candidate.TRAIN_VARIANTS + candidate.TEST_VARIANTS)
                     * practice.MAX_HORIZON):
            return {"skipped": "cycle_budget_spent"}
        return _sets(db, cycle_id, n, gap, now, budget, used, began)
    if stage == "slice":
        if not _fits(used, budget, cursor["reserve"] + 1, LEARN_SLICE):
            return {"skipped": "cycle_budget_spent"}
        return _slice(db, cycle_id, n, gap, cursor, now, budget, used, began)
    if not _fits(used, budget, cursor["reserve"], cursor["reserve"]):
        return {"skipped": "cycle_budget_spent"}
    return _test(db, cycle_id, n, gap, cursor, now, budget, began)


def _detect(db, cycle_id, now, budget, began) -> dict:
    from . import diagnose, trace

    with store.write(db):
        for (epoch,) in db.execute("SELECT name FROM epochs ORDER BY name").fetchall():
            trace.settle(db, epoch, now, at_decision=False)
        diagnose.open_or_update(db, now)
        carried = db.execute(
            "SELECT e.gap_id, e.result FROM learning_experiments e JOIN learning_gaps g ON g.id = e.gap_id "
            "WHERE e.cycle_id IS NOT NULL AND e.cycle_id != ? AND g.status IN ('investigating','candidate') "
            "ORDER BY e.created_at DESC, e.substep DESC LIMIT 1", (cycle_id,)).fetchone()
        cursor = json.loads(carried[1]) if carried else {}
        if carried and cursor.get("stage") in ("slice", "test"):
            gap, stage = carried[0], cursor.pop("stage")
            cursor.pop("ran")
            return _write(db, cycle_id, 1, gap, now, budget, began, ran="detect", stage=stage, cursor=cursor,
                          evaluations=cursor.get("evaluations", 0))
        gap = _choose(db)
        if gap is None:
            return {"n": 0}
        status = db.execute("SELECT status FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
        _move(db, gap, status, "investigating", "search", now)
        return _write(db, cycle_id, 1, gap, now, budget, began, ran="detect", stage="sets")


def _choose(db):
    """The gap with the most support whose cause allows a change, waiting for an experiment."""
    from . import diagnose

    causes = tuple(diagnose.NO_CHANGE)
    row = db.execute(
        f"SELECT g.id FROM learning_gaps g WHERE g.capability=? AND g.reduced=0 AND g.cause NOT IN "
        f"({','.join('?' * len(causes))}) AND (g.status='open' OR (g.status='investigating' AND "
        "coalesce(g.next_word, '') != 'wait_for_outcomes')) ORDER BY (SELECT count(*) FROM learning_refs r WHERE "
        "r.gap_id = g.id AND r.kind='trace') DESC, g.opened_at, g.id LIMIT 1",
        (record.CAPABILITY, *causes)).fetchone()
    return row[0] if row else None


def _move(db, gap, old, new, next_word, now):
    """Move the gap with its next question, keeping its figures (or the numbers its next values hold)."""
    if old == new:
        return
    held = db.execute("SELECT next_values FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
    figures = record.gap_figures(held)
    record.move_gap(db, gap, old, new, now, next_word=next_word, figures=figures,
                    next_values=None if figures is not None or held is None else json.loads(held))


def _status(db, gap):
    row = db.execute("SELECT status FROM learning_gaps WHERE id=?", (gap,)).fetchone()
    return row[0] if row else None


def _seed(cycle_id) -> int:
    return int(cycle_id[-8:], 16) % 1_000_000


def _sets(db, cycle_id, n, gap, now, budget, used, began) -> dict:
    from . import candidate

    with store.write(db):
        if _status(db, gap) != "investigating":       # moved or invalidated since tonight chose it
            return _write(db, cycle_id, n, gap, now, budget, began, ran="sets", stage="done")
        found = candidate.search(db, gap, budget["decisions"] - used["decisions"], _seed(cycle_id),
                                 signature=signature(db, gap), now=now, slice_budget=0)
        return _searched(db, cycle_id, n, gap, found, now, budget, began, ran="sets",
                         written=_written(db, "learning_experiments", found["experiment"], _BEGUN))


def _slice(db, cycle_id, n, gap, cursor, now, budget, used, began) -> dict:
    from . import candidate

    state = _decode(db, gap, cursor)
    if state is None:
        return _stop(db, cycle_id, n, gap, now, budget, began, "slice")
    allowance = budget["decisions"] - used["decisions"] - state["reserve"]     # tonight must still hold the test
    db.execute("BEGIN")             # deferred: the slice's work holds no lock; its writes, if any, come at the end
    try:
        found = candidate.search(db, gap, state["budget"], state["seed"], now=now,
                                 slice_budget=max(0, min(LEARN_SLICE, allowance)), resume=state)
        if not found["done"] and found["spent_here"] == 0:
            db.execute("ROLLBACK")
            return {"skipped": "cycle_budget_spent"}
        out = _searched(db, cycle_id, n, gap, found, now, budget, began, ran="slice", decisions=found["spent_here"])
        db.execute("COMMIT")
        return out
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def _searched(db, cycle_id, n, gap, found, now, budget, began, *, ran, decisions=None, written=0) -> dict:
    """The row of a sets or slice sub-step, and the gap's move when the search ended."""
    state = found["state"]
    decisions = found["spent"] if decisions is None else decisions
    stage = "slice"
    if found["done"]:
        written += _written(db, "learning_experiments", state["experiment"], _ENDED) \
            + _written(db, "learning_candidates", state.get("candidate"), _PROPOSED)
        if state.get("candidate"):
            _move(db, gap, "investigating", "candidate", "test", now)
            stage = "test"
        elif state["utility"] is not None:          # evaluated, and nothing beat the parent
            _move(db, gap, "investigating", "closed", "wait_for_outcomes", now)
            stage = "done"
        else:
            stage = "done"
    return _write(db, cycle_id, n, gap, now, budget, began, ran=ran, stage=stage,
                  cursor=None if stage == "done" else _encode(state), decisions=decisions, written=written,
                  evaluations=state["evaluations"])


def _stop(db, cycle_id, n, gap, now, budget, began, ran) -> dict:
    """End a search that cannot go on (its gap moved, its experiment is gone, or the candidate in force changed):
    its experiment stopped, the gap left for a fresh search."""
    with store.write(db):
        for (eid,) in db.execute("SELECT id FROM learning_experiments WHERE gap_id=? AND cycle_id IS NULL AND "
                                 "kind='search' AND state='running'", (gap,)).fetchall():
            record.finish_experiment(db, eid, cost={"decisions": 0, "updates": 0}, result={"n": 0},
                                     result_word="not_run", now=now, stopped=True)
        status = _status(db, gap)
        if status == "candidate":
            _move(db, gap, "candidate", "investigating", "search", now)
        return _write(db, cycle_id, n, gap, now, budget, began, ran=ran, stage="done")


def _test(db, cycle_id, n, gap, cursor, now, budget, began) -> dict:
    from . import candidate

    state = _decode(db, gap, cursor, searching=False)
    mine = [] if state is None else [
        (cid, word) for cid, word, payload in db.execute(
            "SELECT id, rule_word, payload FROM learning_candidates WHERE gap_id=? AND payload IS NOT NULL "
            "ORDER BY created_at DESC, id", (gap,)).fetchall()
        if json.loads(payload).get("parameters") == state["parameters"]]
    if not mine or _status(db, gap) != "candidate":
        return _stop(db, cycle_id, n, gap, now, budget, began, "test")
    cid, judged = mine[0]
    with store.write(db):           # a try that crashed inside trial() left its test experiment running
        for (eid,) in db.execute("SELECT id FROM learning_experiments WHERE gap_id=? AND kind='test' AND "
                                 "state IN ('planned','running')", (gap,)).fetchall():
            record.finish_experiment(db, eid, cost={"decisions": 0, "updates": 0}, result={"n": 0},
                                     result_word="not_run", now=now, stopped=True)
    if judged is None:
        state["candidate"] = cid
        kept = candidate.trial(db, {"done": True, "state": state}, now=now)
        word, observation, decisions, experiment = kept["word"], kept["observation"], kept["decisions"], \
            kept["experiment"]
    else:                           # judged by a try that crashed before its row: not tested again
        word = judged
        reconsider = db.execute("SELECT reconsider FROM learning_candidates WHERE id=?", (cid,)).fetchone()[0]
        observation = json.loads(reconsider)["observation"] if reconsider else None
        row = db.execute("SELECT id, cost FROM learning_experiments WHERE gap_id=? AND kind='test' AND state='done' "
                         "ORDER BY created_at DESC, id LIMIT 1", (gap,)).fetchone()
        experiment, decisions = (row[0], json.loads(row[1])["decisions"]) if row else (None, 0)
    with store.write(db):
        if word == "eligible":
            _move(db, gap, "candidate", "eligible", "wait_for_outcomes", now)
        elif observation == "new_outcomes":
            _move(db, gap, "candidate", "closed", "wait_for_outcomes", now)
        else:
            _move(db, gap, "candidate", "investigating", "search", now)
        return _write(db, cycle_id, n, gap, now, budget, began, ran="test", stage="done", decisions=decisions,
                      written=_written(db, "learning_experiments", experiment, _BEGUN + _ENDED)
                      + _written(db, "learning_candidates", cid, _JUDGED), word=_TESTED[word],
                      evaluations=state["evaluations"])


# ---- the cursor -----------------------------------------------------------------------------------------------------

def _encode(state) -> dict:
    """candidate.search's state in the learning record's fixed words: no id, no owner's text."""
    from . import policy

    out = {"seed": state["seed"], "budget": state["budget"], "cost_vector": state["costs"].lower(),
           "generic": int(state["generic"]), "seeded": int(state["seeded"]), "reserve": state["reserve"],
           "most": state["most"], "decisions": state["spent"], "evaluations": state["evaluations"],
           "cpu_seconds": state["cpu_seconds"], "wall_seconds": max(0.0, time.time() - state["wall_started"]),
           "steps": state["steps"], "cursor": state["cursor"], "sign": state["sign"], "size": state["step"],
           "gained": int(state["gained"]),
           "train": {"seed": list(state["train"]["seeds"]), "variants": list(state["train"]["digests"])},
           "test": {"seed": list(state["test"]["seeds"]), "variants": list(state["test"]["digests"])},
           "retention": [{"seed": list(k["seeds"]), "generic": int(k["generic"])} | dict(k["signature"])
                         | ({} if k["horizon"] is None else {"horizon": k["horizon"]}) for k in state["kept"]]}
    out |= dict(state["signature"])
    if state["horizon"] is not None:
        out["horizon"] = state["horizon"]
    if state["parent"] is not None:
        out["sha256"] = policy.digest(state["parent"])
    if state["utility"] is not None:
        out |= {"utility": state["utility"], "parameters": list(state["parameters"])}
    if state["start"] is not None:
        out["control"] = state["start"]
    if state["deferred"]:
        out["arm"] = "defer_everything"
    if state["parent_utility"] is not None:
        out["baseline"] = state["parent_utility"]
    if state.get("training") is not None:
        out |= {"training": dict(state["training"]), "divergence": state["divergence"]}
    return out


def _decode(db, gap, r, *, searching=True) -> dict | None:
    """candidate.search's state from a cursor (_encode), or None when the search cannot go on: the candidate in force
    is not the parent it began from, or (`searching`) its experiment is not running."""
    from . import candidate, policy

    parent_id, parent = candidate._parent(db)
    if (parent is None) != ("sha256" not in r) or (parent is not None and policy.digest(parent) != r["sha256"]):
        return None
    experiment = None
    if searching:
        experiment = next((eid for eid, design in db.execute(
            "SELECT id, design FROM learning_experiments WHERE gap_id=? AND kind='search' AND cycle_id IS NULL AND "
            "state='running' AND design IS NOT NULL ORDER BY created_at DESC, id", (gap,)).fetchall()
            if json.loads(design).get("variants") == r["train"]["variants"]), None)
        if experiment is None:
            return None
    costs = r["cost_vector"].upper()
    starts = [("parent", None if parent is None else list(parent)),
              ("defer_everything", list(candidate.DEFER_EVERYTHING)), ("rules-v1", list(candidate.RULES_LIKE))]
    state = {"gap": gap, "seed": r["seed"], "budget": r["budget"], "costs": costs, "generic": bool(r["generic"]),
             "horizon": r.get("horizon"), "signature": {k: r[k] for k in _PART if k in r},
             "seeded": bool(r["seeded"]), "experiment": experiment, "reserve": r["reserve"],
             "kept": [{"seeds": k["seed"], "signature": {p: k[p] for p in _PART if p in k},
                       "generic": bool(k["generic"]), "horizon": k.get("horizon"), "costs": costs}
                      for k in r["retention"]],
             "most": r["most"], "parent_id": parent_id, "parent": None if parent is None else list(parent),
             "train": {"seeds": r["train"]["seed"], "digests": r["train"]["variants"]},
             "test": {"seeds": r["test"]["seed"], "digests": r["test"]["variants"]},
             "starts": starts[r["evaluations"]:], "spent": r["decisions"], "evaluations": r["evaluations"],
             "cpu_seconds": r["cpu_seconds"], "wall_started": time.time() - r["wall_seconds"],
             "steps": r["steps"], "cursor": r["cursor"], "sign": r["sign"], "step": r["size"],
             "gained": bool(r["gained"]), "utility": r.get("utility"), "parameters": r.get("parameters"),
             "start": r.get("control"), "deferred": r.get("arm") == "defer_everything",
             "parent_utility": r.get("baseline"), "done": False}
    if "training" in r:
        state |= {"training": dict(r["training"]), "divergence": r["divergence"], "done": True}
    return state


# ---- the gap's signature --------------------------------------------------------------------------------------------

def signature(db, gap) -> dict:
    """The gap's signature as practice.signature and candidate.search take it (a flat dict of
    practice.SIGNATURE_KEYS), from estimate.signature's nested figures of the gap's stratum, this individual's own
    records only. Field by field:

      stratum                the gap's stratum (estimate's "stratum"): it tilts the changed factor and the structure
      noise                  noise.value, the share of readings against their stretch's majority (practice's "share
                             of readings that disagree with the relation held"), cut to 0.5; when noise.n, the
                             readings it rests on, is at least SIGNATURE_MIN["noise"]
      change_rate            change_rate.value, changes the owner confirmed per 100 learning readings (the same unit
                             as practice's); when change_rate.readings is at least SIGNATURE_MIN["change_rate"]
      reference_reliability  reference_reliability.arrived_share, the share of reference requests a reading served
                             (practice's q); when reference_reliability.requested is at least
                             SIGNATURE_MIN["reference_reliability"]
      cost_vector            estimate's cost_vector, the name of the costs in force (the search reads the vector by
                             name)
      states                 the feature vectors of the gap's failing traces (candidate's nearest-state seeding)
      patterns               practice.recorded_patterns: the pattern digests of the recorded streams, refused as
                             variants

    A figure resting on fewer observations is left out, so the generator's default range applies to it. Left out
    always: kind (the stratum says it), costs (the vector's numbers: the name carries them), counts (the gap's
    figures hold how many outcomes were wrong), informative_share and open (practice draws whether a reference
    arrives, not whether it changes a decision). Nothing of the owner's text, names or ids enters it: numbers, fixed
    words and digests only."""
    from . import candidate, estimate, practice

    stratum = db.execute("SELECT stratum FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0]
    nested = estimate.signature(db, stratum)
    flat = {"stratum": stratum, "cost_vector": nested["cost_vector"], "states": candidate._failing_states(db, gap),
            "patterns": set(practice.recorded_patterns(db))}
    noise = nested["noise"]
    if noise["value"] is not None and noise["n"] >= SIGNATURE_MIN["noise"]:
        flat["noise"] = min(0.5, noise["value"])
    rate = nested["change_rate"]
    if rate["value"] is not None and rate["readings"] >= SIGNATURE_MIN["change_rate"]:
        flat["change_rate"] = rate["value"]
    reliability = nested["reference_reliability"]
    if reliability["arrived_share"] is not None and reliability["requested"] >= SIGNATURE_MIN["reference_reliability"]:
        flat["reference_reliability"] = reliability["arrived_share"]
    return flat


# ---- scratch and caps -------------------------------------------------------------------------------------------------

def _in_use() -> set | None:
    """The working directories of this host's processes (/proc), or None where they cannot be read."""
    proc = Path("/proc")
    if not proc.is_dir():
        return None
    out = set()
    for entry in proc.iterdir():
        if entry.name.isdigit():
            try:
                out.add(os.readlink(entry / "cwd"))
            except OSError:
                continue
    return out


def sweep(now=None) -> int:
    """The startup sweep (spec 15.12): remove this user's `learning-scratch-*` directories in the temporary directory
    that a crash left: no live process works in one (its working directory, read from /proc) and it is older than
    GRACE; where /proc cannot be read, older than candidate.TEST_TIMEOUT (what candidate.test sweeps). Returns how
    many went."""
    from . import candidate

    now = time.time() if now is None else now
    root = Path(tempfile.gettempdir())
    try:
        entries = [p for p in root.iterdir() if p.name.startswith(SCRATCH)]
    except OSError:
        return 0
    used = _in_use() if entries else set()
    gone = 0
    for path in entries:
        try:
            info = path.lstat()
        except OSError:
            continue
        if path.is_symlink() or not path.is_dir() or info.st_uid != os.getuid():
            continue
        age = now - info.st_mtime
        if used is None:
            stale = age > candidate.TEST_TIMEOUT
        else:
            real = os.path.realpath(path)
            stale = age > GRACE and not any(u == real or u.startswith(real + os.sep) for u in used)
        if stale:
            shutil.rmtree(path, ignore_errors=True)
            gone += not path.exists()
    return gone


def prune(db, now) -> dict | None:
    """The storage caps of spec 15.12 (record.prune) while learning observes or proposes; None at `off` (learning
    then reads and writes none of its tables)."""
    if config.load(db).config.mode == "off":
        return None
    return record.prune(db, now)


# ---- the report section ---------------------------------------------------------------------------------------------

NEXT_WORDS = {
    "replay": "replay the recorded decisions",
    "environment": "practise on generated situations like the ones that went wrong",
    "search": "search again for a better choice in practice",
    "local_rl": "practise by trial and error",
    "teach": "be taught by the owner",
    "test": "test the candidate on unseen practice situations",
    "wait_for_outcomes": "wait for more outcomes",
    None: "nothing is waiting",
}
BUDGET_WORDS = {"decisions": "simulated decisions", "updates": "updates", "cpu_seconds": "CPU seconds",
                "wall_seconds": "seconds", "bytes": "bytes"}


def _amount(value) -> str:
    return f"{value:g}" if isinstance(value, float) and not value.is_integer() else f"{int(value)}"


def summary(db, cycle_id) -> dict:
    """The "Learning" section of a cycle's report: gaps opened while it ran, experiments run (searches begun or
    continued and tests), candidates that passed their own practice test or did not, the budget spent, and the next
    question of the gap it worked on; numbers, fixed words and one plain sentence per line."""
    rows = db.execute("SELECT e.result, e.result_word, e.cost, e.budget, e.gap_id FROM learning_experiments e "
                      "WHERE e.cycle_id=? ORDER BY e.substep", (cycle_id,)).fetchall()
    opened_at, closed_at = db.execute("SELECT opened_at, closed_at FROM sleep_cycles WHERE id=?",
                                      (cycle_id,)).fetchone()
    opened = db.execute("SELECT count(*) FROM learning_gaps WHERE opened_at>=? AND (? IS NULL OR opened_at<=?)",
                        (opened_at, closed_at, closed_at)).fetchone()[0]
    results = [json.loads(r[0]) for r in rows]
    experiments = sum(1 for r in results if r["ran"] in ("sets", "test")) \
        + sum(1 for r in results if r["ran"] == "detect" and r["stage"] in ("slice", "test"))
    tested = [r[1] for r, x in zip(rows, results) if x["ran"] == "test"]
    passed, failed = tested.count("as_predicted"), tested.count("not_as_predicted")
    used = spent(db, cycle_id)
    budget = json.loads(rows[-1][3]) if rows else dict(config.load(db).config.night)
    gap = rows[-1][4] if rows else None
    word = db.execute("SELECT next_word FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0] if gap else None
    lines = [
        f"Learning: {opened} gap{'' if opened == 1 else 's'} opened, {experiments} experiment"
        f"{'' if experiments == 1 else 's'} run.",
        f"{passed} candidate{'' if passed == 1 else 's'} passed {'its' if passed == 1 else 'their'} own practice test; "
        f"{failed} did not pass {'its' if failed == 1 else 'their'} own practice test. Nothing was applied: the owner "
        "decides.",
        "Budget spent: " + ", ".join(f"{_amount(used[k])} of {_amount(budget[k])} {BUDGET_WORDS[k]}"
                                     for k in config.NIGHT) + ".",
        f"Next question: {NEXT_WORDS.get(word, NEXT_WORDS[None])}.",
    ]
    return {"gaps_opened": opened, "experiments": experiments, "passed": passed, "not_passed": failed,
            "spent": used, "budget": budget, "next": word, "lines": lines}


__all__ = ["BYTES_MOST", "DEFAULT_RATE", "GRACE", "LEARN_SLICE", "N", "SEARCH_SLICES", "SIGNATURE_MIN", "STAGES",
           "active", "plan", "probe", "prune", "signature", "spent", "step", "summary", "sweep"]
