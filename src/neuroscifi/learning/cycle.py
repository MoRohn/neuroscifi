"""The night step of the learning cycle: Sleep's phase E sub-steps `learn.1` .. `learn.N` (spec RECURSIVE 10, 15.10,
15.12, 16.4; ADR-122).

sleep/phases.py registers the N sub-steps, kind `probed`, in the plan only while learning is at `propose` (active();
at `off` or `observe` the plan, every row Sleep writes and the report are what they were without this module). Each
sub-step does the next stage of one small state machine and writes what it did as ONE `learning_experiments` row keyed
by (cycle, sub-step), its probe being "that row exists" (probe()): running a sub-step again changes nothing, and a
crash between sub-steps resumes at the cursor the last row holds. Sleep's own checks between sub-steps (foreground,
admit, a cancel, the setting) stop the night within one sub-step; the test and the sets, the long stages, also stop
on them (the sets between two variants, spec v1 L3).

No stage holds the write lock while it computes. Its reads run outside any transaction (_Late) and its writes, with
its row, come in one short write transaction at its end, which first checks again that its gap is where the stage
found it. Every stage starts by checking its gap's state: a gap a forget invalidated, or one the owner or the gap rule
moved, stops the stage cleanly (its experiments stopped, the row `stopped` with a fixed word, Sleep's step a normal
result). The lead accepted in writing (RECURSIVE R3-A3 review) that `sets` (about 650 simulated decisions) and the
test (about 930) exceed LEARN_SLICE, on condition that neither holds the write lock while computing and that the test
is bounded: its timeout is the least of candidate.TEST_TIMEOUT, half of Sleep's LEASE_SECONDS (the lease is not
renewed while a step runs) and the night's wall seconds left.

The stages, the row of each saying what it did (`ran`) and what comes next (`stage`):

  detect  learn.1 only. The startup sweep (sweep()); what the records allow settled (trace.settle), SETTLE_BATCH
          epochs per write transaction; then, in one write transaction, the gap rule (diagnose.open_or_update) and
          the night's work chosen: a search an earlier night left unfinished (its cursor carried over), else the gap
          with the most support (trace references) whose cause allows a change (not diagnose.NO_CHANGE; `open`, or
          `investigating` with a next question other than wait_for_outcomes), moved to `investigating` with the next
          question `search`. A gap searched on SEARCH_LIMIT earlier nights without a kept candidate is closed instead
          (next: wait_for_outcomes; `stopped` search_limit): the gap rule reopens it only on outcomes settled later.
  sets    the gap's signature (signature()) and candidate.search begun with the decisions left tonight: its practice
          sets drawn, the nearest-state probes when they fit, the fresh-process test's reserve set aside, no
          evaluation yet. At practice `own` (spec 20, RECURSIVE R4-B) practice is matched to the individual's own
          decisions first: below `match_min` retained traces (the setting, default 60), or when its record lacks a figure practice is drawn from
          (estimate.world: camera roots' rates and noise, reference roots), nothing is searched ("practice cannot
          match yet"); else the parent
          lives the search's pool variants (candidate.pool_lives), whose cells give the weights table and whose
          figures the fidelity gate (practice.fidelity); a failed gate proposes nothing ("practice does not match
          your situations"), and the gap waits for `match_min` new traces; either row is `stopped`
          practice_unmatched and its night does not count toward SEARCH_LIMIT. A passed gate hands the table, in the
          signature, to the explanations' experiments and to the search, and the pool lives to the search in place of
          its probes. The night's split at the default budget (2,500 simulated decisions): experiments before the
          search at most hypotheses.PLAN_MOST (300), the pool lives about 200 (counted in the search's spent), the
          test's reserve about 900, the search's evaluations the rest (about 1,100 to 1,300, at most
          SEARCH_EVALUATIONS evaluations). At the setting practice `generic` (config.PRACTICES) the search is begun
          in its generic mode
          instead: no signature, no recorded state (design generic=1, unseeded); the gap, the lineage, the test and
          the keep rule are the same. Nothing searches without a gap at either setting: an evaluator that wants a
          night's practice with no gap of the individual's own opens one itself (record.open_gap). Sleep's stop
          (the owner's activity, a cancel) is asked before each variant the pool lives and the explanations'
          experiments live, and before the search begins (spec v1 L3; the local reinforcement experiment's own
          loop does not ask it). When it is true nothing is written but the row: `stopped` interrupted, its stage
          still `sets`, charged the decisions lived; the next sub-step, or a later night, draws the sets afresh
          (its search then holds that much less of tonight's budget). The search here begins with no evaluation.
  slice   candidate.search resumed for at most LEARN_SLICE simulated decisions (and never into the test's reserve).
          When the search ends: its candidate (`proposed`) moves the gap to `candidate` (next: `test`); none beating
          the parent closes the gap (next: wait_for_outcomes, so the gap rule takes it up again only on outcomes
          settled later); a search that could not evaluate anything leaves it `investigating` (next: `search`).
  test    candidate.trial: the fresh-process test on unseen variants and the one keep rule; the experiment finished,
          the candidate judged, the gap moved and this row written in ONE transaction after the child. `eligible`
          moves the gap to `eligible` (next: wait_for_outcomes: the owner decides; nothing is applied); a rejection
          for `new_outcomes` closes it (next: wait_for_outcomes); any other rejection, or a test that ran out its own
          TEST_TIMEOUT, sends it back to `investigating` (next: `search`). A test INTERRUPTED from outside (the
          owner's activity, a cancel, the lease's or the night's bound) saw nothing: the candidate stays `proposed`,
          the gap `candidate`, the row keeps the cursor at `test` (`stopped` interrupted, charged the elapsed share of
          the reserve, an estimate), and the same candidate is tested on the SAME variants before any new search; such
          a night does not count toward SEARCH_LIMIT; after INTERRUPTED_MOST interrupted tests it is judged `abstained`
          (observation `interrupted`). A candidate whose result was seen is never tested twice on the same variants:
          on resume, a test experiment still `planned` (no child ran) is stopped and the test runs; one `running` (a
          child ran to its end or died on its own, its result never written) is stopped, charged its reserve, and the
          candidate judged `abstained` (`stopped` test_lost); one finished but not judged (a try of the code before
          these fixes) is judged from its result. A stage stopped on its gap (a forget, the search limit) or on a new
          parent withdraws every candidate of the gap still `proposed` (judged `abstained`, the observation its word),
          in the same transaction. A slice re-checks under the write lock that the candidate in force is still the
          search's parent; if not, nothing is proposed (`stopped` parent_changed).
  done    nothing is left tonight.

A search's cursor is the candidate.search state, written as the row's result in the record's fixed words (_encode):
ids never enter it (the gap is the row's gap_id; the search experiment and the candidate are found again by their
gap and their digests; the parent by the digest of its numbers, so a change of the candidate in force since the
search began stops the search). The row's `cursor` column (record.set_cursor) holds how many evaluations the search
has done; its `cost` holds the sub-step's simulated decisions and its elapsed CPU and wall seconds.

The night's budget (config `night`: simulated decisions, updates, CPU seconds, wall seconds, bytes) is per NIGHT
(spent()): the costs of the rows of every cycle of the same night (_night: windows that start on the same local day
counted from noon to noon, in Sleep's zone; a cancel followed by "sleep now" gets no fresh budget), each written in
the transaction that records its sub-step's result, plus every try of a sub-step that failed or crashed before its
row (Sleep's tries), charged at its stage's most (LOST; a lost test is charged by the test experiment it left).
Decisions are held to the unit (the search is given the decisions left tonight and never spends the test's reserve; a
stage starts only when what is left holds it, the test's reserve included); updates are 0 (the plain search updates
nothing); CPU seconds (this process and its children, os.times) and wall seconds are checked before each stage
against its estimate at tonight's measured rate per simulated decision (DEFAULT_RATE before anything is measured);
bytes, the JSON text the sub-step wrote to the learning record, are checked against BYTES_MOST per sub-step. A stage
that does not fit ends the sub-step `cycle_budget_spent` with nothing written: the cursor stays for the next night.

Each sub-step returns Sleep's step result in Sleep's fixed words: {"n": simulated decisions spent},
{"skipped": "cycle_budget_spent"} or {"skipped": "gate_closed"} (learning is no longer at `propose`).

prune(db, now) applies the storage caps of spec 15.12 (record.prune: the learning tables only) from Sleep's phase B
while learning observes or proposes; at `off` it reads the setting and nothing else. summary(db, cycle_id) is the
report's "Learning" section, in plain fixed words.
"""

from __future__ import annotations

from datetime import datetime, timedelta
import json
import os
import re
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
SETTLE_BATCH = 4                # epochs detect settles in one write transaction
MATCH_MIN = config.MATCH_MIN    # the setting match_min's default (config.py); the night reads the setting (_match_min)
SEARCH_LIMIT = 3                # nights of search on one gap without a kept candidate; then it waits for new outcomes
INTERRUPTED_MOST = 3            # tests of one candidate interrupted from outside; then it is judged `abstained`
# the experiments before the search: at most hypotheses.PLAN_MOST by their estimate, EXPERIMENTS_MOST at the longest
# variants (RECURSIVE R4-A); they run only when the night still holds a search of one evaluation after them (R4-B third)
EXPERIMENTS_MOST = 400
# simulated decisions charged for a try of a stage that failed or crashed before its row (its work was rolled back or
# lost, but it was computed): a sets try draws about 600 to 690 here, and the experiments; a slice at most LEARN_SLICE
LOST = {"detect": 0, "sets": 700 + EXPERIMENTS_MOST, "slice": LEARN_SLICE}
# the fewest observations behind a figure of estimate.signature before it shapes the practice variants
SIGNATURE_MIN = {"noise": 20, "change_rate": 50, "reference_reliability": 5}
_PART = ("stratum", "noise", "noises", "rates", "warmup_days", "reference_rate", "reference_flip", "change_share",
         "change_rate", "reference_reliability")       # practice.GENERATOR_KEYS
_VERIFIER = "verify-v1"
_TESTED = {"eligible": "as_predicted", "rejected": "not_as_predicted", "abstained": "not_run"}
_JUDGED_AS = {"as_predicted": "eligible", "not_as_predicted": "rejected", "not_run": "abstained"}
_NEEDS = {"sets": "investigating", "slice": "investigating", "test": "candidate"}    # the gap's state a stage needs
_WRITE = re.compile(r"\s*(INSERT|UPDATE|DELETE|REPLACE)\b", re.IGNORECASE)
_NOON = timedelta(hours=12)


def active(db) -> bool:
    """Whether the night step is in Sleep's plan: learning at `propose` (a damaged setting reads as off)."""
    return config.load(db).config.mode == "propose"


def plan(db) -> list[str]:
    """The sub-steps' words in Sleep's plan for this individual now: learn.1 .. learn.N at `propose`, else none."""
    return [f"learn.{n}" for n in range(1, N + 1)] if active(db) else []


def probe(db, cycle_id, n) -> dict | None:
    """Sleep's probe of learn.n: its result when the sub-step's row exists, else None."""
    row = db.execute("SELECT cost FROM learning_experiments WHERE cycle_id=? AND substep=?", (cycle_id, n)).fetchone()
    return None if row is None else {"n": json.loads(row[0])["decisions"]}


class _Late:
    """The connection as a stage's computing sees it: reads run at once, outside any transaction (no lock held, no
    snapshot kept while it computes); the first write opens the write transaction (BEGIN IMMEDIATE), which the stage
    ends with its checks, its row and COMMIT. record's writes take it for the caller's transaction."""

    def __init__(self, db):
        self.db, self.open = db, False

    in_transaction = True

    def begin(self):
        if not self.open:
            self.db.execute("BEGIN IMMEDIATE")
            self.open = True

    def execute(self, sql, *args):
        if not self.open and _WRITE.match(sql):
            self.begin()
        return self.db.execute(sql, *args)

    def __getattr__(self, name):
        return getattr(self.db, name)


# ---- the night and its budget -----------------------------------------------------------------------------------------

def _night_day(instant, tz):
    return (datetime.fromtimestamp(instant, tz) - _NOON).date()


def _zone(db):
    from ..sleep import config as sleep_config, window

    return window.zone(sleep_config.load(db).config.timezone)[0]


def _night(db, cycle_id) -> list[str]:
    """The cycles of the same night as `cycle_id`: their windows start on the same local day counted from noon to
    noon in Sleep's zone (a scheduled window and a "sleep now" after it, before or after midnight, are one night)."""
    row = db.execute("SELECT window_start FROM sleep_cycles WHERE id=?", (cycle_id,)).fetchone()
    if row is None:
        return [cycle_id]
    tz = _zone(db)
    day = _night_day(row[0], tz)
    return [cid for cid, start in db.execute(
        "SELECT id, window_start FROM sleep_cycles WHERE window_start BETWEEN ? AND ? ORDER BY window_start, id",
        (row[0] - 2 * record.DAY, row[0] + 2 * record.DAY)) if _night_day(start, tz) == day]


def _stage_of(db, cycle_id, n):
    """The stage sub-step learn.n of a cycle works on (the row before it says), with that row's cursor."""
    if n == 1:
        return "detect", {}
    last = db.execute("SELECT result FROM learning_experiments WHERE cycle_id=? AND substep<? ORDER BY substep DESC "
                      "LIMIT 1", (cycle_id, n)).fetchone()
    if last is None:
        return "done", {}
    cursor = json.loads(last[0])
    return cursor.pop("stage"), cursor


def _lost(db, cycle_id) -> int:
    """The simulated decisions of the tries of this cycle's sub-steps that failed or crashed before their row: each
    learn.n step row's tries but the one that wrote its row or runs now (all of them when Sleep failed the step),
    charged at its stage's LOST (a test try's spending is charged by the test experiment it left)."""
    out = 0
    for step, state, tries in db.execute("SELECT step, state, tries FROM sleep_steps WHERE cycle_id=? AND step "
                                         "LIKE 'learn.%'", (cycle_id,)).fetchall():
        lost = tries - (0 if state == "failed" else 1)
        if lost > 0:
            out += lost * LOST.get(_stage_of(db, cycle_id, int(step.split(".")[1]))[0], 0)
    return out


def spent(db, cycle_id) -> dict:
    """What tonight's sub-steps spent, by budget field: every cycle of the night (_night), their rows' costs and
    their lost tries (_lost, at DEFAULT_RATE seconds per decision)."""
    out = dict.fromkeys(config.NIGHT, 0)
    for cid in _night(db, cycle_id):
        for (text,) in db.execute("SELECT cost FROM learning_experiments WHERE cycle_id=? AND cost IS NOT NULL",
                                  (cid,)):
            for key, value in json.loads(text).items():
                if key in out:
                    out[key] += value
        lost = _lost(db, cid)
        out["decisions"] += lost
        out["cpu_seconds"] += lost * DEFAULT_RATE
        out["wall_seconds"] += lost * DEFAULT_RATE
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
           word="not_run", evaluations=0, stopped=None) -> dict:
    """The sub-step's row, inside the caller's transaction; returns Sleep's step result."""
    result = {"ran": ran, "stage": stage} | (cursor or {}) | ({} if stopped is None else {"stopped": stopped})
    written += len(_text(result)) + len(_text(budget))
    eid = record.add_experiment(db, gap, kind="search", execution="search", design=None, verifier=_VERIFIER,
                                budget=budget, now=now, cycle_id=cycle_id, substep=n)
    record.start_experiment(db, eid, now)
    record.set_cursor(db, eid, int(evaluations))
    record.finish_experiment(db, eid, cost=_cost(began, decisions, written), result=result, result_word=word, now=now)
    return {"n": int(decisions)}


# ---- the step -------------------------------------------------------------------------------------------------------

def step(db, cycle_id, n, budget=None, *, now=None, stop=None) -> dict:
    """Sub-step learn.n of sleep cycle `cycle_id` (module doc) within the night's `budget` (config `night`'s fields;
    None: the saved settings'). `stop()`, asked while the test's fresh process runs and between the variants the sets
    stage lives, ends it when true (Sleep's own checks: the owner's activity, a cancel). Returns Sleep's step
    result."""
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
    stage, cursor = _stage_of(db, cycle_id, n)
    if stage == "done":
        return {"n": 0}
    gap = db.execute("SELECT gap_id FROM learning_experiments WHERE cycle_id=? AND substep<? ORDER BY substep DESC "
                     "LIMIT 1", (cycle_id, n)).fetchone()[0]
    cursor.pop("ran")
    cursor.pop("stopped", None)
    if _status(db, gap) != _NEEDS[stage]:           # forgotten, or moved since the row before
        return _stop(db, cycle_id, n, gap, now, budget, began, stage, "gap_moved")
    used = spent(db, cycle_id)
    if stage == "sets":
        from . import candidate, practice
        if not _fits(used, budget, 1, candidate.POOL * (candidate.TRAIN_VARIANTS + candidate.TEST_VARIANTS)
                     * practice.MAX_HORIZON):
            return {"skipped": "cycle_budget_spent"}
        return _sets(db, cycle_id, n, gap, now, budget, used, began, stop)
    if stage == "slice":
        if not _fits(used, budget, cursor["reserve"] + 1, LEARN_SLICE):
            return {"skipped": "cycle_budget_spent"}
        return _slice(db, cycle_id, n, gap, cursor, now, budget, used, began)
    if not _fits(used, budget, cursor["reserve"], cursor["reserve"]):
        return {"skipped": "cycle_budget_spent"}
    return _test(db, cycle_id, n, gap, cursor, now, budget, used, began, stop)


def _detect(db, cycle_id, now, budget, began) -> dict:
    from . import diagnose, trace

    epochs = [e for (e,) in db.execute("SELECT name FROM epochs ORDER BY name").fetchall()]
    for at in range(0, len(epochs), SETTLE_BATCH):
        with store.write(db):
            for epoch in epochs[at:at + SETTLE_BATCH]:
                trace.settle(db, epoch, now, at_decision=False)
    with store.write(db):
        diagnose.open_or_update(db, now)
        carried = db.execute(
            "SELECT e.gap_id, e.result FROM learning_experiments e JOIN learning_gaps g ON g.id = e.gap_id "
            "WHERE e.cycle_id IS NOT NULL AND e.cycle_id != ? AND g.status IN ('investigating','candidate') "
            "ORDER BY e.created_at DESC, e.substep DESC LIMIT 1", (cycle_id,)).fetchone()
        cursor = json.loads(carried[1]) if carried else {}
        if carried and cursor.get("stage") in ("slice", "test") \
                and _status(db, carried[0]) == _NEEDS[cursor["stage"]]:
            gap = carried[0]
        else:
            gap, cursor = _choose(db), {}
        if gap is None:
            return {"n": 0}
        if len(_nights(db, gap) - {_night_day(_window(db, cycle_id), _zone(db))}) >= SEARCH_LIMIT:
            _end_experiments(db, gap, now, "search_limit")
            _move(db, gap, _status(db, gap), "closed", "wait_for_outcomes", now)
            return _write(db, cycle_id, 1, gap, now, budget, began, ran="detect", stage="done",
                          stopped="search_limit")
        if cursor:
            stage = cursor.pop("stage")
            cursor.pop("ran")
            cursor.pop("stopped", None)
            return _write(db, cycle_id, 1, gap, now, budget, began, ran="detect", stage=stage, cursor=cursor,
                          evaluations=cursor.get("evaluations", 0))
        _move(db, gap, _status(db, gap), "investigating", "search", now)
        from . import hypotheses
        hypotheses.ensure(db, gap, now)     # the gap's explanations, before any experiment (RECURSIVE R4-A)
        return _write(db, cycle_id, 1, gap, now, budget, began, ran="detect", stage="sets")


def _window(db, cycle_id):
    return db.execute("SELECT window_start FROM sleep_cycles WHERE id=?", (cycle_id,)).fetchone()[0]


def _nights(db, gap) -> set:
    """The nights the gap was searched on since its nights last reached SEARCH_LIMIT: the night days of the cycles
    whose rows drew its sets, ran a slice or tested its candidate; a night whose last such row is a test interrupted
    from outside (nothing seen), or a sets stage practice could not match (spec 20.2, 20.4), is not counted."""
    since = db.execute("SELECT max(created_at) FROM learning_experiments WHERE gap_id=? AND cycle_id IS NOT NULL AND "
                       "json_extract(result, '$.stopped') = 'search_limit'", (gap,)).fetchone()[0]
    tz, last = _zone(db), {}
    for start, stopped in db.execute(
            "SELECT c.window_start, json_extract(e.result, '$.stopped') FROM learning_experiments e JOIN sleep_cycles c "
            "ON c.id = e.cycle_id WHERE e.gap_id=? AND e.created_at > ? AND json_extract(e.result, '$.ran') IN "
            "('sets','slice','test') ORDER BY e.created_at, c.window_start, e.substep",
            (gap, -1.0 if since is None else since)):
        last[_night_day(start, tz)] = stopped
    return {day for day, stopped in last.items() if stopped not in ("interrupted", "practice_unmatched")}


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


def _searching(db, gap, digests):
    """The running search experiment of the gap that drew these training variants, or None."""
    return next((eid for eid, design in db.execute(
        "SELECT id, design FROM learning_experiments WHERE gap_id=? AND kind='search' AND cycle_id IS NULL AND "
        "state='running' AND design IS NOT NULL ORDER BY created_at DESC, id", (gap,)).fetchall()
        if json.loads(design).get("variants") == digests), None)


def _late(db, work):
    """Run `work(late)` (a stage: it computes with no lock, its writes come at the end) and commit what it wrote; a
    failure rolls everything back."""
    late = _Late(db)
    try:
        out = work(late)
        if db.in_transaction:
            db.execute("COMMIT")
        return out
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


def _unmatched(db, cycle_id, n, gap, now, budget, began, figures, decisions=0) -> dict:
    """The row of a sets stage that practice could not match (spec 20.2, 20.4): `stopped` practice_unmatched with its
    figures ("n": the traces; "fidelity": the checks that failed), nothing proposed, the gap left as it is."""
    with store.write(db):
        return _write(db, cycle_id, n, gap, now, budget, began, ran="sets", stage="done", cursor=figures,
                      decisions=decisions, stopped="practice_unmatched")


def _match_min(db):
    """The setting `match_min` (config.py): the retained traces the matching step needs, and the new ones a gap waits
    for after a failed gate."""
    return config.load(db).config.match_min


def _waiting(db, gap):
    """After a failed fidelity gate the gap waits for `match_min` (the setting) new traces: (the failed checks, the traces since) while
    it waits, else None. The gate's own row is the one that spent the pool lives (a waiting night's row spends
    nothing and does not restart the wait)."""
    row = db.execute("SELECT created_at, result FROM learning_experiments WHERE gap_id=? AND cycle_id IS NOT NULL AND "
                     "json_extract(result, '$.stopped') = 'practice_unmatched' AND json_extract(result, '$.fidelity') "
                     "IS NOT NULL AND json_extract(cost, '$.decisions') > 0 ORDER BY created_at DESC, substep DESC "
                     "LIMIT 1", (gap,)).fetchone()
    if row is None:
        return None
    since = db.execute("SELECT count(*) FROM learning_traces WHERE issued_at > ?", (row[0],)).fetchone()[0]
    return None if since >= _match_min(db) else (json.loads(row[1])["fidelity"], since)


def _lacking(db):
    """RECURSIVE R4-B second: practice is drawn from the record's own figures (estimate.world) or not at all: the
    words of what the record lacks, `camera` (camera roots' rates and noise) and `reference` (the reference roots'
    inverted share), and (R4-B review) `act` when none of its recent acts has a label from later readings yet (the
    fidelity gate's F3 has nothing of the individual's to compare); none when it holds them all."""
    from . import estimate

    world = estimate.world(db)
    out = [word for word, keys in (("camera", ("rates", "noises")), ("reference", ("reference_flip",)))
           if any(world[k] is None for k in keys)]
    return out + (["act"] if not estimate.mix(db)["suspect"][1] else [])


def _match(conn, gap, sig, seed, mixed, stop=None):
    """Spec 20.2, 20.4: the parent lives the search's pool variants (candidate.pool_lives, `stop` asked between them);
    their cells and the individual's `mixed` give the weights table, put in `sig`, and the fidelity gate is checked on
    them. Returns (the pool lives, None), or (None, (the failed checks, the decisions the pool lives spent))."""
    from . import candidate, practice

    pool = candidate.pool_lives(conn, gap, sig, seed, candidate._parent(conn)[1], stop=stop)
    table, unmatched = practice.weights(mixed["shares"], [r["cell"] for life in pool["lives"] for r in life])
    gate = practice.fidelity(mixed, pool["lives"], table, unmatched)
    if not gate["passed"]:
        return None, (gate["failed"], pool["decisions"])
    sig["weights"] = table
    return pool, None


def _sets(db, cycle_id, n, gap, now, budget, used, began, stop=None) -> dict:
    from . import candidate, estimate, hypotheses

    generic = config.load(db).config.practice == "generic"
    left = budget["decisions"] - used["decisions"]
    mixed = None
    if not generic:             # spec 20: practice matched to the individual's own decisions
        mixed = estimate.mix(db)
        if mixed["n"] < _match_min(db):
            return _unmatched(db, cycle_id, n, gap, now, budget, began, {"n": mixed["n"]})
        missing = _lacking(db)
        if missing:
            return _unmatched(db, cycle_id, n, gap, now, budget, began, {"n": mixed["n"], "missing": missing})
        waiting = _waiting(db, gap)
        if waiting is not None:
            return _unmatched(db, cycle_id, n, gap, now, budget, began, {"fidelity": waiting[0], "n": waiting[1]})

    def work(late):
        sig = None if generic else signature(db, gap)
        pool, spent_pool = None, 0
        try:                    # spec v1 L3: Sleep's stop, asked between variants; nothing is written before the search
            if not generic:     # the parent's pool lives: the weights, the fidelity gate, the early states
                pool, failed = _match(late, gap, sig, _seed(cycle_id), mixed, stop)
                if failed is not None:
                    return ("practice_unmatched", *failed)
            spent_pool = 0 if pool is None else pool["decisions"]
            # RECURSIVE R4-A: the experiment the gap's explanations call for before the search (none: the search as
            # it was); an explanation held ends the night's work on the gap; else the search runs, its starts the
            # explanations' shapes too (_decode)
            # RECURSIVE R4-B third: the experiments only when the search still evaluates once after them (else none:
            # the explanations' starts and a held explanation as before, with nothing to spend)
            fits = left - spent_pool - EXPERIMENTS_MOST >= candidate.least(late, gap)
            planned = hypotheses.plan(late, gap, left - spent_pool if fits else 0, _seed(cycle_id), now,
                                      signature=sig, generic=generic, stop=stop)
            if stop is not None and stop():
                raise candidate.Interrupted(planned["spent"])
        except candidate.Interrupted as cut:
            return ("interrupted", spent_pool + cut.decisions)
        found = None if planned["no_change"] else candidate.search(
            late, gap, left - planned["spent"], _seed(cycle_id), signature=sig, now=now, slice_budget=0,
            generic=generic, pool=pool)
        late.begin()                # the write lock, for the checks and the writes only
        if _status(db, gap) != "investigating":
            db.execute("ROLLBACK")
            return "gap_moved", planned["spent"] + (spent_pool if found is None else found["spent"])
        written = sum(_written(db, "learning_experiments", e, _BEGUN + _ENDED)
                      for e in hypotheses.write(db, gap, planned, now))
        if found is None:           # held: closed with the explanation's odds, reopened by the gap rule later
            held = planned["no_change"]
            record.move_gap(db, gap, "investigating", "closed", now, next_word="wait_for_outcomes",
                            figures=hypotheses.figures(db, gap, held, planned["odds"][held]))
            return _write(db, cycle_id, n, gap, now, budget, began, ran="sets", stage="done",
                          decisions=planned["spent"] + spent_pool, written=written, stopped=held)
        return _searched(db, cycle_id, n, gap, found, now, budget, began, ran="sets",
                         decisions=found["spent"] + planned["spent"],
                         written=written + _written(db, "learning_experiments", found["experiment"], _BEGUN))
    out = _late(db, work)
    if isinstance(out, tuple) and out[0] == "practice_unmatched":     # the fidelity gate failed: nothing proposed
        return _unmatched(db, cycle_id, n, gap, now, budget, began, {"fidelity": out[1], "n": mixed["n"]}, out[2])
    if isinstance(out, tuple) and out[0] == "interrupted":    # stopped between variants: the next sub-step draws again
        with store.write(db):
            return _write(db, cycle_id, n, gap, now, budget, began, ran="sets", stage="sets", decisions=out[1],
                          stopped="interrupted")
    return _stop(db, cycle_id, n, gap, now, budget, began, "sets", *out) if isinstance(out, tuple) else out


def _slice(db, cycle_id, n, gap, cursor, now, budget, used, began) -> dict:
    from . import candidate

    state = _decode(db, gap, cursor)
    if state is None:           # a forget took the figures its practice was drawn from: the next night draws afresh
        why = "practice_unmatched" if "missing" in cursor else "parent_changed"
        return _stop(db, cycle_id, n, gap, now, budget, began, "slice", why)
    allowance = budget["decisions"] - used["decisions"] - state["reserve"]     # tonight must still hold the test

    def work(late):
        found = candidate.search(late, gap, state["budget"], state["seed"], now=now,
                                 slice_budget=max(0, min(LEARN_SLICE, allowance)), resume=state)
        if not found["done"] and found["spent_here"] == 0:
            return {"skipped": "cycle_budget_spent"}
        late.begin()                # re-checked under the write lock: the gap, the experiment, the parent
        if _status(db, gap) != "investigating" or (
                not found["done"] and _searching(db, gap, state["train"]["digests"]) != state["experiment"]):
            db.execute("ROLLBACK")
            return "gap_moved"
        if _digest(candidate._parent(db)[1]) != _digest(state["parent"]):   # adopted or rolled back mid-night
            db.execute("ROLLBACK")
            return "parent_changed"
        return _searched(db, cycle_id, n, gap, found, now, budget, began, ran="slice", decisions=found["spent_here"])
    out = _late(db, work)
    return _stop(db, cycle_id, n, gap, now, budget, began, "slice", out) if isinstance(out, str) else out


def _digest(parameters):
    from . import policy

    return None if parameters is None else policy.digest(parameters)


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


def _end_experiments(db, gap, now, why):
    """Stop the gap's search and test experiments that are planned or running, and withdraw its candidates still
    `proposed` (judged `abstained`, the observation `why`), inside the caller's transaction: a search or a gap that
    ends here leaves nothing waiting for a test."""
    for (eid,) in db.execute("SELECT id FROM learning_experiments WHERE gap_id=? AND cycle_id IS NULL AND kind IN "
                             "('search','test') AND state IN ('planned','running')", (gap,)).fetchall():
        record.finish_experiment(db, eid, cost={"decisions": 0, "updates": 0}, result={"stopped": why},
                                 result_word="not_run", now=now, stopped=True)
    for (cid,) in db.execute("SELECT id FROM learning_candidates WHERE gap_id=? AND state='proposed'",
                             (gap,)).fetchall():
        record.judge(db, cid, training={"n": 0}, divergence=0, test={"n": 0}, rule_word="abstained", now=now,
                     reconsider={"observation": why})


def _stop(db, cycle_id, n, gap, now, budget, began, ran, why, decisions=0) -> dict:
    """End a stage that cannot go on, `why` a fixed word (gap_moved: the gap was forgotten or moved; parent_changed:
    the candidate in force is not the search's parent, or its experiment is gone): the gap's experiments stopped, a
    gap still waiting on this search left for a fresh one, the row `stopped` and charged the simulated `decisions` the
    stage computed. Sleep's step result is a normal one."""
    with store.write(db):
        _end_experiments(db, gap, now, why)
        if _status(db, gap) == "candidate":
            _move(db, gap, "candidate", "investigating", "search", now)
        return _write(db, cycle_id, n, gap, now, budget, began, ran=ran, stage="done", stopped=why,
                      decisions=decisions)


def _test(db, cycle_id, n, gap, cursor, now, budget, used, began, stop) -> dict:
    from ..sleep.cycle import LEASE_SECONDS
    from . import candidate

    state = _decode(db, gap, cursor, searching=False)
    mine = [] if state is None else [
        (cid, word) for cid, word, payload in db.execute(
            "SELECT id, rule_word, payload FROM learning_candidates WHERE gap_id=? AND payload IS NOT NULL "
            "ORDER BY created_at DESC, id", (gap,)).fetchall()
        if json.loads(payload).get("parameters") == state["parameters"]]
    if not mine:
        why = "practice_unmatched" if "missing" in cursor else "parent_changed"
        return _stop(db, cycle_id, n, gap, now, budget, began, "test", why)
    cid, judged = mine[0]
    state["candidate"] = cid
    tests = [(eid, st, json.loads(result) if result else None, word, json.loads(cost) if cost else None)
             for eid, design, st, result, word, cost in db.execute(
                 "SELECT id, design, state, result, result_word, cost FROM learning_experiments WHERE gap_id=? AND "
                 "kind='test' AND cycle_id IS NULL ORDER BY created_at, id", (gap,)).fetchall()
             if design and json.loads(design).get("variants") == state["test"]["digests"]]
    if judged is not None or any(t[1] in ("running", "done") for t in tests):
        return _judged(db, cycle_id, n, gap, cid, judged, state, tests, now, budget, began)
    if sum(1 for t in tests if t[1] == "stopped" and (t[2] or {}).get("stopped") == "interrupted") \
            >= INTERRUPTED_MOST:    # interrupted too often: judged, and the gap goes back to a search
        with store.write(db):
            record.judge(db, cid, training=state["training"], divergence=state["divergence"], test={"n": 0},
                         rule_word="abstained", now=now, reconsider={"observation": "interrupted"})
            _after_test(db, gap, "abstained", "interrupted", now)
            return _write(db, cycle_id, n, gap, now, budget, began, ran="test", stage="done",
                          evaluations=state["evaluations"], stopped="interrupted")
    with store.write(db):           # a try that crashed before its child left its test experiment planned
        for eid, st, *_ in tests:
            if st == "planned":
                record.finish_experiment(db, eid, cost={"decisions": 0, "updates": 0}, result={"n": 0},
                                         result_word="not_run", now=now, stopped=True)
    timeout = min(candidate.TEST_TIMEOUT, LEASE_SECONDS / 2, budget["wall_seconds"] - used["wall_seconds"])

    def then(kept):
        if kept["interrupted"]:     # nothing seen: unjudged, its cursor kept to test it on the same variants again
            return _write(db, cycle_id, n, gap, now, budget, began, ran="test", stage="test", cursor=cursor,
                          decisions=kept["decisions"], evaluations=state["evaluations"], stopped="interrupted",
                          written=_written(db, "learning_experiments", kept["experiment"], _BEGUN + _ENDED))
        _after_test(db, gap, kept["word"], kept["observation"], now)
        return _write(db, cycle_id, n, gap, now, budget, began, ran="test", stage="done", decisions=kept["decisions"],
                      written=_written(db, "learning_experiments", kept["experiment"], _BEGUN + _ENDED)
                      + _written(db, "learning_candidates", cid, _JUDGED), word=_TESTED[kept["word"]],
                      evaluations=state["evaluations"])
    return candidate.trial(db, {"done": True, "state": state}, now=now, timeout=max(0.0, timeout), stop=stop,
                           then=then, rate=_rates(used)[1])["then"]


def _after_test(db, gap, word, observation, now):
    if word == "eligible":
        _move(db, gap, "candidate", "eligible", "wait_for_outcomes", now)
    elif observation == "new_outcomes":
        _move(db, gap, "candidate", "closed", "wait_for_outcomes", now)
    else:
        _move(db, gap, "candidate", "investigating", "search", now)


def _judged(db, cycle_id, n, gap, cid, judged, state, tests, now, budget, began) -> dict:
    """Resume a test that a crash cut short without testing the candidate again on its test variants: judged already
    (by the code before these fixes), judged from its finished experiment, or, when a child ran and left no result
    (`running`), stopped, charged its reserve and judged `abstained`."""
    with store.write(db):
        decisions, stopped, figures = 0, None, None
        for eid, st, result, word, cost in tests:
            if st == "running":
                record.finish_experiment(db, eid, cost={"decisions": state["reserve"], "updates": 0},
                                         result={"n": 0}, result_word="not_run", now=now, stopped=True)
                decisions, stopped = decisions + state["reserve"], "test_lost"
            elif st == "done" and judged is None:
                figures, judged = result, _JUDGED_AS[word]
                decisions += cost["decisions"]
        observation = None
        if judged is None:          # only a child that left no result: the test did not complete
            judged, observation = "abstained", "test_completes"
            record.judge(db, cid, training=state["training"], divergence=state["divergence"], test={"n": 0},
                         rule_word="abstained", now=now, reconsider={"observation": observation})
        elif figures is not None:
            observation = figures.pop("observation", None)
            reconsider = None if observation is None else {"observation": observation} | {
                k: v for k, v in figures.items() if k in ("gain", "gain_low", "n")}
            record.judge(db, cid, training=state["training"], divergence=state["divergence"], test=figures,
                         rule_word=judged, now=now, reconsider=reconsider)
        else:
            reconsider = db.execute("SELECT reconsider FROM learning_candidates WHERE id=?", (cid,)).fetchone()[0]
            observation = json.loads(reconsider)["observation"] if reconsider else None
        _after_test(db, gap, judged, observation, now)
        return _write(db, cycle_id, n, gap, now, budget, began, ran="test", stage="done", decisions=decisions,
                      word=_TESTED[judged], evaluations=state["evaluations"], stopped=stopped)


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
    if state.get("weights") is not None:
        out["weights"] = list(state["weights"])
    if state.get("frames") is not None:         # the parent's cells, day by day (-1: an untraced day)
        out["frames"] = [[-1 if c is None else c for c in f] for f in state["frames"]]
    if state.get("parent_right") is not None:   # deferral, reported only (spec v1 L2): the parent's right days on
        defer = {"act": [list(d) for d in state["parent_right"]]}     # each training variant, its counts and the best's
        for key, side in (("baseline", "parent_deferral"), ("decisions", "deferral")):
            if state.get(side) is not None:
                defer[key] = [state[side][k] for k in ("defers", "decisions", "given_up")]
        out["defer"] = defer
    if state.get("training") is not None:
        out |= {"training": dict(state["training"]), "divergence": state["divergence"]}
    return out


def _decode(db, gap, r, *, searching=True) -> dict | None:
    """candidate.search's state from a cursor (_encode), or None when the search cannot go on: the candidate in force
    is not the parent it began from, or (`searching`) its experiment is not running."""
    from . import candidate, hypotheses, policy

    if "missing" in r:          # a forget stripped the figures its variants were drawn from (schema _lstripped)
        return None
    parent_id, parent = candidate._parent(db)
    if (parent is None) != ("sha256" not in r) or (parent is not None and policy.digest(parent) != r["sha256"]):
        return None
    experiment = None
    if searching:
        experiment = _searching(db, gap, r["train"]["variants"])
        if experiment is None:
            return None
    costs = r["cost_vector"].upper()
    # the explanations' shapes join the starts (RECURSIVE R4-A); every start carries a learned parent's frozen values
    starts = candidate.starts(parent, () if r["generic"] else hypotheses.starts(db, gap), bool(r["generic"]))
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
             "parent_utility": r.get("baseline"), "done": False, "weights": r.get("weights"),
             "frames": None if "frames" not in r else [[None if c < 0 else c for c in f] for f in r["frames"]],
             "local": None if r.get("weights") is None else candidate.local_of(db, gap)}
    defer = r.get("defer") or {}
    if "act" in defer:
        state["parent_right"] = [list(d) for d in defer["act"]]
        for key, side in (("baseline", "parent_deferral"), ("decisions", "deferral")):
            if key in defer:
                state[side] = dict(zip(("defers", "decisions", "given_up"), defer[key]))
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
                             readings it rests on, is at least SIGNATURE_MIN["noise"], and no per-root figure
      noises, rates,         spec 20.2 and RECURSIVE R4-B second: the individual's own world, estimate.world (each
      warmup_days,           camera root's noise and readings a day, most readings first, no root named; its days
      reference_rate,        since the last change it saw at its decisions; its reference readings a day; the share
      reference_flip,        of its reference roots reading inverted; its share of decisions in a change situation),
      change_share           each left out when the record lacks it (_sets then does not search)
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
    world = estimate.world(db)
    flat |= {k: v for k, v in world.items() if v is not None}
    if world["noises"]:
        flat["noises"] = [min(0.5, v) for v in world["noises"]]
    elif noise["value"] is not None and noise["n"] >= SIGNATURE_MIN["noise"]:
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
            candidate._remove(path)
            gone += not path.exists()
    return gone


def prune(db, now) -> dict | None:
    """The storage caps of spec 15.12 (record.prune: it writes the learning tables only) while learning observes or
    proposes (traces are written at `observe`, so they are capped there too); None at `off`, having read the setting
    and nothing else."""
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
NOT_KEPT = "Learning: the detail of this night is no longer kept (the learning record's storage limits removed it)."


def _amount(value) -> str:
    return f"{value:g}" if isinstance(value, float) and not value.is_integer() else f"{int(value)}"


def summary(db, cycle_id) -> dict:
    """The "Learning" section of a cycle's report: gaps opened while it ran, experiments run (searches begun or
    continued and tests), candidates that passed their own practice test or did not, the night's budget spent (every
    cycle of the night), and the next question of the gap it worked on; numbers, fixed words and one plain sentence
    per line. When the storage caps have removed the cycle's rows since (Sleep's learn steps spent simulated
    decisions, none of their rows is left), it says only that the detail is no longer kept ("kept": False)."""
    rows = db.execute("SELECT e.result, e.result_word, e.cost, e.budget, e.gap_id FROM learning_experiments e "
                      "WHERE e.cycle_id=? ORDER BY e.substep", (cycle_id,)).fetchall()
    if not rows and any(json.loads(r).get("n", 0) > 0 for (r,) in db.execute(
            "SELECT result FROM sleep_steps WHERE cycle_id=? AND step LIKE 'learn.%' AND state='done' AND result "
            "IS NOT NULL", (cycle_id,))):
        return {"kept": False, "lines": [NOT_KEPT]}
    opened_at, closed_at = db.execute("SELECT opened_at, closed_at FROM sleep_cycles WHERE id=?",
                                      (cycle_id,)).fetchone()
    opened = db.execute("SELECT count(*) FROM learning_gaps WHERE opened_at>=? AND (? IS NULL OR opened_at<=?)",
                        (opened_at, closed_at, closed_at)).fetchone()[0]
    results = [json.loads(r[0]) for r in rows]
    experiments = sum(1 for r in results if r["ran"] == "test" or (r["ran"] == "sets" and r.get("stopped") !=
                                                                   "interrupted")) \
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
        "Budget spent tonight: " + ", ".join(f"{_amount(used[k])} of {_amount(budget[k])} {BUDGET_WORDS[k]}"
                                             for k in config.NIGHT) + ".",
        f"Next question: {NEXT_WORDS.get(word, NEXT_WORDS[None])}.",
    ]
    from . import diagnose

    for x in results:           # spec 20.2, 20.4: practice could not be matched to the owner's decisions
        if x.get("stopped") == "practice_unmatched":
            lines.append(unmatched_sentence(x, _match_min(db)))
    for (cause,) in db.execute("SELECT DISTINCT cause FROM learning_gaps WHERE opened_at>=? AND (? IS NULL OR "
                               "opened_at<=?) ORDER BY cause", (opened_at, closed_at, closed_at)):
        if diagnose.evidence_sentence(cause):      # a gap from the scopes' own later readings (spec 19.3)
            lines.append(diagnose.evidence_sentence(cause))
    uncertain = [lines[3]] + [x for x in lines[4:] if x.startswith("Practice ")]   # spec v1 L4: the report's groups
    return {"kept": True, "gaps_opened": opened, "experiments": experiments, "passed": passed, "not_passed": failed,
            "spent": used, "budget": budget, "next": word, "lines": lines,
            "groups": {"reviewed": [x for x in lines if x not in uncertain], "uncertain": uncertain}}


def unmatched_sentence(result, match_min=config.MATCH_MIN) -> str:
    """The plain sentence of a sets row `stopped` practice_unmatched (spec 20.2, 20.4); `match_min` the setting in
    force."""
    if "missing" in result:
        readings = [w for w in result["missing"] if w != "act"]
        parts = (["your record holds too few " + " or ".join(f"{w} readings" for w in readings)
                  + " to draw practice from"] if readings else []) \
            + (["too few of your acts have later readings yet"] if "act" in result["missing"] else [])
        return "Practice cannot match yet: " + "; ".join(parts) + "."
    if "fidelity" not in result:
        return f"Practice cannot match yet: {result['n']} of {match_min} of your decisions."
    checks = ", ".join(f"F{k}" for k in result["fidelity"])
    return (f"Practice does not match your situations ({checks}): nothing is proposed until {match_min} more of your "
            "decisions are recorded.")


__all__ = ["BYTES_MOST", "DEFAULT_RATE", "EXPERIMENTS_MOST", "GRACE", "INTERRUPTED_MOST", "LEARN_SLICE", "LOST", "MATCH_MIN", "N",
           "NOT_KEPT", "SEARCH_LIMIT", "SEARCH_SLICES", "SETTLE_BATCH", "SIGNATURE_MIN", "STAGES", "active", "plan",
           "probe", "prune", "signature", "spent", "step", "summary", "sweep", "unmatched_sentence"]
