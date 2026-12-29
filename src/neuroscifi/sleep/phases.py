"""The working and closing steps of a sleep cycle: phases A to F of spec section 7 (with section 16), registered
through cycle.register when cycle.plan() imports this module.

Every step's result is a JSON object of counts, fixed words and references (refs.checked strict, through
cycle._dumps); a result that carries report lines holds them under "lines" (report.line's shape), and a step that did
not do its work says why under "skipped" (a word of refs.SKIPS). Nothing here calls a model, writes a support row,
or writes an evidence-side or knowledge record of its own: research is queued as `curiosity` tasks through the
orchestrator, and every other write is to sleep's own tables (sleep_agenda, sleep_snapshots, the cycle's report).

The plan (phase, step word, kind):

  A reflect      report (pure)          reflection.report over the period since the last cycle: lines per kind
                                        with their references; deficiencies of a fixed vocabulary (DEFICIENCIES)
                 competence (pure)      mcs.competence registry and calibration, the system's own settlement apart;
                                        `not_observed` while the owner's mcs_observe is off; no local deadline (its
                                        reads grow with the measurement records: seconds on a large individual)
                 operations (pure)      research tasks of the period by state, refusals, verified items per task,
                                        model calls and latency from the inference ledger (read only)
                 nervous.review (pure)  only while an action grant is live (nervous/consolidate.py present, Step.when):
                                        the action episodes of the last day by outcome and the refusals (counts)
  B consolidate  sweep (safe)           governance.sweep, the existing expiry and consolidation; the learning
                                        record's storage caps (learning/cycle.py prune) unless learning is off
                 lists (pure)           the duplicate and contradiction lists (claim links, open hypotheses from
                                        conflicts, contested knowledge)
                 growth (pure)          the file's bytes and rows against GROWTH_BOUND since the last snapshot;
                                        exceeding it ends phase C for this cycle (`growth_bound`)
                 nervous.induce         only while an action grant is live: the nervous record's sweep and caps,
                   (probed)             the routes' decay, and skills induced from verified episodes (NERVOUS SPEC
                                        14.1, AMENDMENTS F1); the probe is the sub-step's own pass record. While
                                        Rest is on, growth's steps instead, which may submit one look outside as a
                                        task of this cycle (_Night), taken in by phase C's harvest; the first
                                        nervous.trial after it reads what came, then tries what it may give a hint to
                 foresight.consolidate  only while the individual's foresight mode is not off (absent reads off;
                   (probed)             PREDICTIVE): foresight's consolidation (foresight/learn.py sleep_step) turns
                                        the resolved decision records into a candidate version and moves it to shadow,
                                        within FORESIGHT_SECONDS and learn.PASS_RECORDS records; the skill exceptions
                                        of skills no longer usable go; nothing is adopted. The probe: a version made
                                        since the cycle opened (learn.sleep_probe)
                 dialogue.consolidate   only while the individual holds conversation (RELATIONAL; one that never
                   (safe)               talked has the plan it had): what was said and has outlived keep_days goes
                                        (dialogue/store.py expire), and, with no answer model set up, the slow
                                        learning pass (dialogue/learn.py consolidate); with one, the habits wait for
                                        the worker's idle pass, which tests them by replay (Sleep makes no model
                                        call); within DIALOGUE_SECONDS, ended between people as soon as the owner's
                                        activity or a cancel is seen; safe to run twice
  C discover     gate (pure)            web access on, a fresh worker heartbeat (`no_worker`), the growth bound
                 recheck.1-3 (probed)   only while the owner's idle_recheck is on: recheck.select (the owner's
                                        recheck_order) and recheck.submit(request=ctx.tag), each sized to what the
                                        cycle has left; the probe finds its task by that tag only
                 submit.1-12 (probed)   autonomy.admission(path="sleep"); the first of the top ADMITTED subjects not
                                        handled in this cycle is submitted as a `curiosity` task with the admission's
                                        mode and request=ctx.tag, its decision event (autonomy.decision_inputs) and
                                        its agenda link in the same transaction; the owner's allowance division is
                                        honoured as autonomy.idle does (held places kept from refreshing only, the
                                        path recorded in the decision event); a pick that cannot be submitted is
                                        skipped for the next one; each task's requests and bytes are its share of
                                        what is left (left // the tasks the cycle may still queue), and with
                                        non-zero prices its queries and pages are bounded by the money left
                 (both)                 what the cycle has left is cycle.left_now: its caps less what its linked
                                        tasks hold (a running task its own budget), so tasks queued together fit;
                                        with non-zero prices a cycle whose money is spent queues nothing
                 harvest (own)          finished linked tasks become agenda outcomes; waits (cycle.Wait) while one
                                        still runs
                 nervous.explore        only while an action grant is live and the nervous night_operations is above
                   (probed)             0: what is least known in the granted places, and read-only practice in a
                                        copy of a files or terminal place (NERVOUS SPEC 14.1); its pass record is
                                        the probe
  D synthesise   read (pure)            hypotheses and contradictions this cycle's tasks produced (kind, reference
                                        and parent only: no subject digest is stored in a step result)
                 write (own)            follow-up agenda items with their parent (the guard of spec 8), each key
                                        read again from its reference inside this step's transaction
  E improve      read (pure)            sentinel.check and M1's standing (mcs.status.plasticity_view); applies
                                        nothing
                 learn.1-11 (probed)    only while learning is at `propose` (Step.when): the learning cycle's night
                                        step (learning/cycle.py), one stage each: detect, the practice sets, search
                                        slices, the fresh-process test; the probe is the sub-step's own row
                 nervous.trial.1-3      only while an action grant is live: one proposed skill's controlled trials
                   (probed)             each (replays; sandbox trials in a copied folder for a files place), the owner
                                        asked once about a skill made eligible; the probe is its pass record
                 nervous.promote (own)  only under the nervous promotion policy `validated`: eligible skills made
                                        active (ledger decided_by gate)
  validate       nervous.regress        only while an action grant is live: demotion, reviews opened for idle skills, `insufficient`
                   (probed)             retirements, replays of the active skills; the probe is its pass record
                 nervous.regulate (own) only while an action grant is live: one regulation turn (NERVOUS SPEC 13)
                                        (the working phase `validate`, before closing)
  close          outcomes (own)         the agenda outcomes of tasks that finished before closing
  (F validate)   validate.records (pure)  the cycle's tasks by state, the own-output counter, knowledge that went
                                        stale or disputed since the last cycle, the growth bound
                 validate.mcs (pure)    retention between the last two snapshots, sentinel findings (no local
                                        deadline, as competence)
                 policies (pure)        the shipped verdicts (report.policies()) and the neutral improvement line,
                                        reported under phase E, so a cycle that ends before E still has them
                 snapshot.read (pure)   the day's snapshot record (snapshot.build; no local deadline)
                 snapshot.write (own)   the day's row of sleep_snapshots
                 report (own)           the wake report (report.build) into the cycle's report

Phase F's steps are closing steps, so they run on every end path except a cancel (window end included); the wake
report names each working phase that did not run (`not_run`, with the close reason).

Services: no fresh worker heartbeat -> `skipped: no_worker` (scheduler.worker_status reads the heartbeat file
against the wall clock). A model, search or memory service that cannot be reached (OSError, ConnectionError,
TimeoutError) -> `skipped: unavailable`; the cycle goes on.
"""

from __future__ import annotations

from contextlib import closing
from pathlib import Path
import json
import math
import sqlite3
import time

from ..instance import store
from ..learning import cycle as learning
from . import agenda, cycle, refs, report, snapshot
from .cycle import Step, Wait, register

DAY = 86400.0
SUBMITS = 12  # submission steps: the deep intensity's task budget (config.BUDGETS)
ADMITTED = 5  # the subjects admission is asked for (its default), plus those this cycle already handled
RECHECKS = 3  # re-verification steps, at most
GROWTH_BOUND = {
    "file_bytes": 256 * 10**6,
    "rows": 250_000,
}  # growth since the last snapshot that ends phase C
DEFICIENCIES = (
    "prediction_failed",
    "sentences_refused",
    "changed_nothing",
    "unsettled_past_due",
    "mode_underperformed",
)
UNAVAILABLE = (OSError, ConnectionError, TimeoutError)
MAX_REFS = report.MAX_REFS
FORESIGHT_SECONDS = 120.0  # foresight.consolidate's time (a probed step, well inside the lease's 600 s)
DIALOGUE_SECONDS = 120.0  # dialogue.consolidate's time (a safe step, well inside the lease's 600 s)


class _Forgotten(Exception):
    """A record the submission stands on was forgotten between the read and the write: roll back."""


def _line(*args, **kwargs) -> dict:
    return report.line(*args, **kwargs)


def _done(db, cycle_id, phase, step) -> dict | None:
    """The result of a step of this cycle that is done, else None."""
    row = db.execute(
        "SELECT result FROM sleep_steps WHERE cycle_id=? AND phase=? AND step=? AND state='done'",
        (cycle_id, phase, step),
    ).fetchone()
    return None if row is None else json.loads(row[0])


def _since(db, cycle_row) -> float:
    """The start of the period a cycle reads: the end of the last cycle that closed before it, else a day before it
    opened."""
    row = db.execute(
        "SELECT max(closed_at) FROM sleep_cycles WHERE id!=? AND state IN ('completed','cancelled') "
        "AND closed_at<=?",
        (cycle_row["id"], cycle_row["opened_at"]),
    ).fetchone()
    return row[0] if row[0] is not None else cycle_row["opened_at"] - DAY


def _observing(db) -> bool:
    return bool(store.config(db).mcs_observe)


def _db_path(db):
    from ..resources.policy import db_file

    return db_file(db)


# ---- A. reflect -----------------------------------------------------------------------------------------------------


def _reflect_report(ctx) -> dict:
    from ..webcortex import reflection

    if not reflection.present(db := ctx.db):
        return {"skipped": "not_recorded"}
    read = reflection.report(
        db, _since(db, ctx.cycle), max(ctx.now, _since(db, ctx.cycle))
    )
    lines, deficient = [], {}
    for section in reflection.SECTIONS:
        by_kind = {}
        for entry in read.get(section) or []:
            kind = refs.word(entry.get("kind"))
            found = [
                refs.ref(k, i)
                for k, i in entry.get("refs") or []
                if k in refs.KINDS and _valid(k, i)
            ]
            slot = by_kind.setdefault(kind, {"n": 0, "refs": []})
            slot["n"] += 1
            slot["refs"] += found
        for kind, slot in sorted(by_kind.items()):
            lines.append(_line("reflect", section, slot["n"], slot["refs"], word=kind))
            if kind in DEFICIENCIES:
                deficient[kind] = deficient.get(kind, 0) + slot["n"]
    for kind in sorted(deficient):
        lines.append(_line("reflect", "deficiency", deficient[kind], word=kind))
    return {"lines": lines, "n": len(lines)}


def _valid(kind, rid) -> bool:
    try:
        refs.ref(kind, rid)
    except ValueError:
        return False
    return True


def _reflect_competence(ctx) -> dict:
    if not _observing(ctx.db):
        return {
            "lines": [_line("reflect", "competence", 0, word="not_observed")],
            "observing": False,
        }
    from ..mcs import competence

    reg = competence.registry(ctx.db, as_of=ctx.now)
    families = {
        f["family"]: f["n"]
        for f in reg.get("families", [])
        if refs.allowed(f.get("family"), key=True)
    }
    lines = [_line("reflect", "competence", sum(families.values()), counts=families)]
    for family in refs.MCS_EXTERNAL:
        cal = competence.calibration(ctx.db, family, as_of=ctx.now)
        lines.append(
            _line(
                "reflect",
                "calibration",
                cal.get("n", 0),
                word=refs.word(family),
                counts={
                    "measured": int("bins" in cal),
                    "not_enough": int("status" in cal),
                },
            )
        )
    own = {
        k: v
        for k, v in (reg.get("settled_by_the_system_itself") or {}).items()
        if refs.allowed(k, key=True)
    }
    lines.append(_line("reflect", "system_settled", sum(own.values()), counts=own))
    return {"lines": lines, "observing": True}


def _reflect_operations(ctx) -> dict:
    db, since = ctx.db, _since(ctx.db, ctx.cycle)
    period = (since, max(ctx.now, since))
    states = {
        refs.word(s): n
        for s, n in db.execute(
            "SELECT status, count(*) FROM web_tasks WHERE created_at BETWEEN ? AND ? GROUP BY status ORDER BY status",
            period,
        )
    }
    failed = [
        refs.ref("task", t)
        for (t,) in db.execute(
            "SELECT id FROM web_tasks WHERE status='failed' AND created_at BETWEEN ? AND ? ORDER BY created_at LIMIT ?",
            (*period, MAX_REFS),
        )
    ]
    refused = db.execute(
        "SELECT count(*) FROM web_events WHERE kind='decision' AND created_at BETWEEN ? AND ? AND "
        "json_extract(detail,'$.autonomy')='refused'",
        period,
    ).fetchone()[0]
    verified, tasks = db.execute(
        "SELECT count(*), count(DISTINCT task_id) FROM web_knowledge WHERE provenance='verified_conclusion' AND "
        "created_at BETWEEN ? AND ?",
        period,
    ).fetchone()
    lines = [
        _line("reflect", "tasks", sum(states.values()), counts=states),
        _line("reflect", "failures", states.get("failed", 0), failed),
        _line("reflect", "refusals", refused),
        _line(
            "reflect",
            "verified_items",
            verified,
            counts={
                "tasks": tasks,
                "items_per_task": round(verified / tasks, 3) if tasks else 0,
            },
        ),
    ]
    lines.append(_model_calls(db, period))
    return {"lines": lines}


def _model_calls(db, period) -> dict:
    """Model calls of the period and their mean latency, from the inference ledger opened read only (never
    created): `not_recorded` without one, `unavailable` when it cannot be read."""
    from ..inference.ledger import ledger_path

    path = _db_path(db)
    if not path:
        return _line("reflect", "model_calls", 0, word="not_recorded")
    try:
        ledger = ledger_path(path)
        if not ledger.exists():
            return _line("reflect", "model_calls", 0, word="not_recorded")
        with closing(
            sqlite3.connect(
                Path(ledger).resolve().as_uri() + "?mode=ro", uri=True, timeout=2
            )
        ) as led:
            n, avg = led.execute(
                "SELECT count(*), avg(latency_ms) FROM calls WHERE at BETWEEN ? AND ?",
                period,
            ).fetchone()
    except (sqlite3.Error, *UNAVAILABLE):
        return _line("reflect", "model_calls", 0, word="unavailable")
    return _line(
        "reflect",
        "model_calls",
        n,
        counts={"calls": n, "avg_latency_ms": round(avg or 0.0, 1)},
    )


# ---- B. consolidate -------------------------------------------------------------------------------------------------


def _sweep(ctx) -> dict:
    from ..instance import governance

    try:
        swept = governance.sweep(ctx.db, ctx.now)
    except UNAVAILABLE:
        return {
            "skipped": "unavailable",
            "lines": [_line("consolidate", "swept", 0, word="unavailable")],
        }
    counts = {
        k: v
        for k, v in swept.items()
        if k in refs.SWEEP_KEYS
        and isinstance(v, (int, float))
        and not isinstance(v, bool)
    }
    if isinstance(swept.get("epochs"), list):
        counts["epochs"] = len(swept["epochs"])
    learning.prune(ctx.db, ctx.now)  # the learning record's caps (spec RECURSIVE 15.12): nothing at learning off
    return {
        "lines": [_line("consolidate", "swept", sum(counts.values()), counts=counts)]
    }


def _lists(ctx) -> dict:
    db = ctx.db
    dup = db.execute(
        "SELECT src, dst FROM web_claim_links WHERE kind='duplicates' AND src_kind='claim' AND "
        "dst_kind='claim' ORDER BY id DESC LIMIT ?",
        (MAX_REFS,),
    ).fetchall()
    n_dup = db.execute(
        "SELECT count(*) FROM web_claim_links WHERE kind='duplicates'"
    ).fetchone()[0]
    con = db.execute(
        "SELECT src, dst FROM web_claim_links WHERE kind='contradicts' AND src_kind='claim' AND "
        "dst_kind='claim' ORDER BY id DESC LIMIT ?",
        (MAX_REFS,),
    ).fetchall()
    n_con = db.execute(
        "SELECT count(*) FROM web_claim_links WHERE kind='contradicts'"
    ).fetchone()[0]
    hyps = [
        refs.ref("hypothesis", h)
        for (h,) in db.execute(
            "SELECT id FROM web_hypotheses WHERE status='open' AND origin IN ('conflicting','disputed') ORDER BY id DESC "
            "LIMIT ?",
            (MAX_REFS,),
        )
    ]
    contested = [
        refs.ref("knowledge", k)
        for (k,) in db.execute(
            "SELECT id FROM web_knowledge WHERE contradicting NOT IN ('[]','') AND superseded_by IS NULL ORDER BY id DESC "
            "LIMIT ?",
            (MAX_REFS,),
        )
    ]
    return {
        "lines": [
            _line("consolidate", "duplicates", n_dup, _claims(dup)),
            _line(
                "consolidate",
                "contradictions",
                n_con,
                _claims(con) + hyps + contested,
                counts={
                    "claim_links": n_con,
                    "open_hypotheses": len(hyps),
                    "contested_knowledge": len(contested),
                },
            ),
        ]
    }


def _claims(pairs) -> list:
    out = []
    for pair in pairs:
        out += [refs.ref("claim", c) for c in pair if _valid("claim", c)]
    return out


def _growth(ctx) -> dict:
    now_size = snapshot.size(ctx.db)
    rows = sum(now_size["rows"].values())
    before = snapshot.previous(ctx.db)
    if before is None:
        grown = {"file_bytes": 0, "rows": 0}
    else:
        size = before["record"].get("cycle", {}).get("size", {})
        grown = {
            "file_bytes": max(
                0,
                now_size["file_bytes"] - size.get("file_bytes", now_size["file_bytes"]),
            ),
            "rows": max(
                0,
                rows - sum((size.get("rows") or {}).values())
                if size.get("rows")
                else 0,
            ),
        }
    exceeded = any(grown[k] > GROWTH_BOUND[k] for k in GROWTH_BOUND)
    return {
        "growth": grown,
        "bound": dict(GROWTH_BOUND),
        "exceeded": exceeded,
        "lines": [
            _line(
                "consolidate",
                "growth",
                grown["file_bytes"],
                word="over_bound" if exceeded else "within_bound",
                counts={
                    "file_bytes": now_size["file_bytes"],
                    "rows": rows,
                    "growth": grown["file_bytes"],
                },
            )
        ],
    }


# ---- C. discover ----------------------------------------------------------------------------------------------------


def _gate(ctx) -> dict:
    """Why phase C does not run in this cycle (`stop`, a word), or stop None."""
    from ..webcortex import scheduler, state

    stop = None
    growth = _done(ctx.db, ctx.cycle["id"], "consolidate", "growth") or {}
    if not state.get_config(ctx.db).enabled:
        stop = "web_off"
    elif growth.get("exceeded"):
        stop = "growth_bound"
    else:
        try:
            path = _db_path(ctx.db)
            running = bool(path) and scheduler.worker_status(path)["running"]
        except UNAVAILABLE:
            running = False
        if not running:
            stop = "no_worker"
    return {
        "stop": stop,
        "lines": [_line("discover", "gate", 0 if stop else 1, word=stop or "open")],
    }


def _stopped(ctx) -> str | None:
    """Why this submission step does nothing: the gate's word, a spent cycle budget, or a forgotten submission."""
    gate = _done(ctx.db, ctx.cycle["id"], "discover", "gate") or {"stop": "gate_closed"}
    return gate.get("stop") or _spent(ctx)


def _spent(ctx) -> str | None:
    """`cycle_budget_spent` or `forgotten`, or None while this cycle may submit one more task."""
    left = cycle.left_now(ctx.db, ctx.cycle)
    if left["tasks"] <= 0 or left["requests"] <= 0 or left["bytes"] <= 0:
        return "cycle_budget_spent"
    # paid research (non-zero prices): nothing past the cycle's money
    cheapest = _cheapest(ctx.db)
    if cheapest is not None and left["money"] < cheapest:
        return "cycle_budget_spent"
    if _any_forgotten(ctx.db, ctx.cycle["id"]):
        return "forgotten"
    return None


def _prices(db) -> tuple[float, float]:
    """(search, page) of the autonomy policy's price model (prices_usd; 0.0 each by default)."""
    from ..webcortex import autonomy

    prices = autonomy.policy(db)["prices_usd"]
    return float(prices.get("search", 0.0)), float(prices.get("page", 0.0))


def _cheapest(db) -> float | None:
    """The cheapest non-zero price, or None when research costs nothing (the default)."""
    return min([p for p in _prices(db) if p > 0], default=None)


def _task_budget(db, base, left) -> dict:
    """The budget of one submitted task (VAL_CODE 3, 8): its mode's budget, with requests and bytes no more than its
    share of what the cycle has left (left // the tasks it may still queue), so the cycle can queue its whole task
    count and the tasks' own caps still sum within its caps; with non-zero prices, its queries and then its pages are
    bounded by the cycle's money left, as autonomy.admit bounds them by the day's."""
    tasks = max(1, left["tasks"])
    out = {
        "max_requests": min(base.max_requests, left["requests"] // tasks),
        "max_bytes": min(base.max_bytes, left["bytes"] // tasks),
    }
    ps, pp = _prices(db)
    money = left["money"]
    if ps > 0:
        out["max_queries"] = min(base.max_queries, int(math.floor(money / ps + 1e-9)))
        money -= out["max_queries"] * ps
    if pp > 0:
        out["max_pages"] = min(
            base.max_pages, int(math.floor(max(0.0, money) / pp + 1e-9))
        )
    return out


def _marks(db, cycle_id) -> list:
    """The submissions this cycle made: [family word, step number, agenda id] each, kept in the cycle's report (the
    agenda id goes with a forget, which is how a forgotten submission is told from one never made)."""
    row = db.execute(
        "SELECT report FROM sleep_cycles WHERE id=?", (cycle_id,)
    ).fetchone()
    return list(json.loads(row[0]).get("submissions") or []) if row else []


def _mark(db, cycle_id, holder, family, n, item) -> None:
    """Record a submission in the cycle's report, INSIDE the submission's transaction (merged into the stored row)."""
    row = db.execute(
        "SELECT report FROM sleep_cycles WHERE id=? AND holder=?", (cycle_id, holder)
    ).fetchone()
    if row is None:
        raise cycle.LostLease(cycle_id)
    # what the strict writer refuses now is dropped, never raised (VAL_ARCH 2)
    held = cycle._readable(row[0])
    marks = [m for m in held.get("submissions") or [] if m[:2] != [family, n]] + [
        [family, n, item]
    ]
    db.execute(
        "UPDATE sleep_cycles SET report=? WHERE id=? AND holder=?",
        (cycle._dumps(held | {"submissions": marks}), cycle_id, holder),
    )


def _mark_of(db, cycle_id, family, n):
    return next((m for m in _marks(db, cycle_id) if m[:2] == [family, n]), None)


def _gone(db, mark) -> bool:
    """Whether a submission's item or task is no longer held (the owner forgot the task or the record)."""
    if len(mark) < 3:
        return True
    row = db.execute(
        "SELECT a.task_id, t.id FROM sleep_agenda a LEFT JOIN web_tasks t ON t.id=a.task_id WHERE "
        "a.id=?",
        (mark[2],),
    ).fetchone()
    return row is None or row[0] is None or row[1] is None


def _any_forgotten(db, cycle_id) -> bool:
    return any(_gone(db, m) for m in _marks(db, cycle_id))


def _handled(db, cycle_id) -> set:
    """The subject digests this cycle already handled (submitted, dropped or queued elsewhere)."""
    return {
        d
        for (d,) in db.execute(
            "SELECT subject_digest FROM sleep_agenda WHERE last_cycle=? AND status!='intent'",
            (cycle_id,),
        )
    }


def _ref_of(db, pick) -> str | None:
    """The record an admitted subject stands on: its knowledge item, hypothesis or prediction, else a claim or a
    contested-feedback row of its key."""
    for field, kind in (
        ("knowledge_id", "knowledge"),
        ("hypothesis_id", "hypothesis"),
        ("prediction_id", "prediction"),
    ):
        if pick.get(field) is not None and _valid(kind, pick[field]):
            return refs.ref(kind, pick[field])
    row = db.execute(
        "SELECT id FROM web_claims WHERE key=? ORDER BY created_at DESC LIMIT 1",
        (pick.get("key"),),
    ).fetchone()
    if row is not None and _valid("claim", row[0]):
        return refs.ref("claim", row[0])
    row = db.execute(
        "SELECT id FROM web_feedback WHERE key=? ORDER BY id DESC LIMIT 1",
        (pick.get("key"),),
    ).fetchone()
    return None if row is None else refs.ref("feedback", row[0])


def _number(ctx) -> int:
    return int(ctx.step.step.rsplit(".", 1)[1])


def _skip(word, line="submitted") -> dict:
    return {"skipped": word, "lines": [_line("discover", line, 0, word=word)]}


def _noting(result, screened, elsewhere) -> dict:
    """`result` with the lines of the admitted subjects this step did not queue: refused by the privacy screen
    (`refused_at_submit`), or already queued by an identical task in flight (`already_queued`, not linked)."""
    notes = [
        _line("discover", "submitted", 0, found, word=word)
        for found, word in (
            (screened, "refused_at_submit"),
            (elsewhere, "already_queued"),
        )
        if found
    ]
    return result | {"lines": result.get("lines", []) + notes} if notes else result


def _submitted(item, task_id, mode, line="submitted") -> dict:
    task = refs.ref("task", task_id)
    return {
        "task": task,
        "item": item,
        "lines": [_line("discover", line, 1, [task, item], word=refs.word(mode))],
    }


def _division(db, now, cfg) -> dict | None:
    """The owner's allowance division as autonomy.idle reads it (ADR-064, S1C_REVIEW M2): autonomy.division's record
    with `refresh_room`, the room left for refreshing once the places held for reaching (`held`) are kept. None under
    "race" (the default, which reads nothing) or when the division cannot be read (it then holds nothing, as in
    idle)."""
    from ..webcortex import autonomy, scheduler

    if (
        cfg.allowance_division not in autonomy.DIVISIONS
        or cfg.allowance_division == "race"
    ):
        return None
    try:
        split = autonomy.division(db, now, cfg)
        held = split["held"]
        if not isinstance(held, int) or isinstance(held, bool) or held < 0:
            raise TypeError("the division held no count")
    except Exception:  # noqa: BLE001 - as idle(): a division that cannot be read holds nothing
        return None
    room = (
        int(cfg.daily_autonomous.get("tasks", 0))
        - scheduler.autonomous_usage(db, now)["tasks"]
    )
    return split | {"refresh_room": max(0, room - held)}


def _refused(db, now, cfg, objective) -> str:
    """Why prepare refused a submission with a ValidationError (S1C_REVIEW M4): `refused_at_submit` for a privacy
    finding (the subject is then dropped), `allowance_spent` when what is left of the daily allowance is held by
    running tasks, else `refused_at_submit`."""
    from ..webcortex import orchestrator, scheduler

    if orchestrator.screen(db, objective, orchestrator.screening(db, cfg, "curiosity"), fence=True):
        return "private"
    if min(scheduler.autonomous_remaining(db, now, cfg).values()) < 1:
        return "allowance_spent"
    return "refused_at_submit"


def _submit(ctx) -> dict:
    """One submission: the first subject autonomy.admission(path="sleep") admits, in its order, that this cycle has
    not handled. Admission's gate, its cooldown (re-read here as the tick does), the owner's allowance division (as
    the idle path reads it) and the owner's caps decide; sleep adds no order of its own. Admission is asked for as
    many more subjects as this cycle already handled, so the handled ones never keep its top places (S1C_REVIEW
    L7)."""
    from ..instance.errors import Conflict, ValidationError, WritesPaused
    from ..webcortex import autonomy, orchestrator, scheduler, state

    db, now, cycle_id = ctx.db, ctx.now, ctx.cycle["id"]
    why = _stopped(ctx)
    if why:
        return _skip(why)
    cfg = state.get_config(db)
    split = _division(db, now, cfg)
    held, refresh_room = (
        (0, None) if split is None else (split["held"], split["refresh_room"])
    )
    handled = _handled(db, cycle_id)
    try:
        admitted = autonomy.admission(
            db,
            now,
            path="sleep",
            limit=ADMITTED + len(handled)
            if refresh_room is None
            else autonomy.MAX_CANDIDATES,
        )
    except UNAVAILABLE:
        return _skip("unavailable")
    if admitted["gate"]:
        return _skip("allowance_spent" if autonomy.enabled(db) else "autonomy_off")
    picks = [
        p for p in admitted["chosen"] if agenda.digest(db, p["key"]) not in handled
    ]
    if (
        refresh_room is not None and refresh_room <= 0
    ):  # refreshing may not take the places held for reaching
        kept = [p for p in picks if autonomy.reaching(p)]
        if picks and not kept:
            return _skip("held_for_reaching")
        picks = kept
    picks = picks[:ADMITTED]
    if not picks:
        return _skip("nothing_admitted")
    left = cycle.left_now(db, ctx.cycle)
    screened, elsewhere, refused = [], [], False
    for pick in picks:
        # as autonomy.idle: the held places are kept from refreshing only; a reaching
        # pick may take any room (VAL_CODE 4)
        cap = scheduler._over_cap(
            db, now, cfg, held=0 if autonomy.reaching(pick) else held
        )
        if cap:
            return _noting(_skip("cap_reached"), screened, elsewhere)
        if pick["key"] in autonomy._recent(
            db, now, float(autonomy.policy(db)["cooldown"])
        ):
            continue  # investigated since the ranking was read: the existing cooldown
        subject, ref = agenda.digest(db, pick["key"]), _ref_of(db, pick)
        if ref is None:
            continue
        budget = _task_budget(db, cfg.budget_for(pick["mode"]), left)
        context = (
            {"hypothesis": pick["hypothesis_id"]} if pick.get("hypothesis_id") else None
        )
        try:
            prepared = orchestrator.prepare(
                db,
                pick["objective"],
                now,
                mode=pick["mode"],
                budget=budget,
                origin="curiosity",
                context=context,
            )
        except autonomy.BudgetRefused:
            return _noting(_skip("allowance_spent"), screened, elsewhere)
        except ValidationError:
            why = _refused(db, now, cfg, pick["objective"])
            # held by running tasks: no item, nothing dropped
            if why == "allowance_spent":
                return _noting(_skip(why), screened, elsewhere)
            # this pick only: the next one is tried, as idle does (VAL_CODE 10)
            if why != "private":
                refused = True
                continue
            with store.write(db):  # the privacy screen: never sent anywhere
                item = agenda.place(
                    db, cycle_id, "question", ref, subject, now, status="dropped"
                )
            screened += [item] if item else []
            continue
        except Conflict:  # this pick only, as idle does
            refused = True
            continue
        except WritesPaused:
            return _noting(_skip("refused_at_submit"), screened, elsewhere)
        except UNAVAILABLE:
            return _noting(_skip("unavailable"), screened, elsewhere)
        prepared["request"] = ctx.tag
        try:
            done = _queue(ctx, prepared, pick, admitted, ref, subject, split)
        except autonomy.BudgetRefused:
            return _noting(_skip("allowance_spent"), screened, elsewhere)
        except _Forgotten:
            return _noting(_skip("forgotten"), screened, elsewhere)
        except WritesPaused:
            return _noting(_skip("refused_at_submit"), screened, elsewhere)
        if done.get("skipped") == "already_queued":
            elsewhere.append(done["item"])
            continue
        return _noting(done, screened, elsewhere)
    return _noting(
        _skip("refused_at_submit" if refused else "nothing_admitted"),
        screened,
        elsewhere,
    )


def _queue(ctx, prepared, pick, admitted, ref, subject, split=None) -> dict:
    """The submission, its decision event, its agenda item and link and the cycle's mark: ONE write transaction (the
    orchestrator's own insert, as recheck.submit does). A task of this tag already queued is linked (a resume); an
    identical task already in flight is not linked (`already_queued`). Under a division (`split`), the decision event
    records which path the place went to and the division it was decided under, as autonomy.idle records it, so
    autonomy._reach_tasks counts sleep's reaching tasks."""
    from ..webcortex import autonomy, orchestrator, state

    db, now, cycle_id = ctx.db, ctx.now, ctx.cycle["id"]
    with store.write(db):
        found = orchestrator.by_request(db, None, ctx.tag)
        if found is None and orchestrator.duplicate(db, prepared) is not None:
            item = agenda.place(
                db, cycle_id, "question", ref, subject, now, status="dropped"
            )
            if item is None:
                raise _Forgotten()
            return {
                "skipped": "already_queued",
                "item": item,
                "lines": [
                    _line("discover", "submitted", 0, [item], word="already_queued")
                ],
            }
        if found is None:
            orchestrator._within_task_count(
                db, now, path="sleep"
            )  # the day's count, inside the inserting transaction (Sleep's own path: R1-C)
            found = orchestrator.insert(db, prepared, now)
            inputs = autonomy.decision_inputs(pick, admitted)
            if split is not None:
                path = "reach" if autonomy.reaching(pick) else "refresh"
                inputs["division"] = split | {"path": path}
            state.log_event(db, found, "decision", {"autonomy": inputs}, now)
        item = agenda.place(db, cycle_id, "question", ref, subject, now)
        if item is None or not agenda.link(db, item, found, now):
            raise _Forgotten()
        _mark(db, cycle_id, ctx.holder, "submit", _number(ctx), item)
        store.bump_state_version(db)
    return _submitted(item, found, pick["mode"])


def _submit_probe(ctx) -> dict | None:
    """Did this step's submission happen? Its task, found by the request tag whatever its state; a forgotten one
    (the cycle's mark is there, the task or its item is not) ends the step `forgotten` with nothing submitted again."""
    from ..webcortex import orchestrator

    db, cycle_id = ctx.db, ctx.cycle["id"]
    task_id = orchestrator.by_request(db, None, ctx.tag)
    mark = _mark_of(db, cycle_id, "submit", _number(ctx))
    if task_id is not None:
        row = db.execute(
            "SELECT id FROM sleep_agenda WHERE task_id=?", (task_id,)
        ).fetchone()
        if row is not None:
            mode = db.execute(
                "SELECT mode FROM web_tasks WHERE id=?", (task_id,)
            ).fetchone()[0]
            return _submitted(row[0], task_id, mode)
        return None if mark is None else _skip("forgotten")
    return None if mark is None else _skip("forgotten")


def _recheck(ctx) -> dict:
    """One re-verification, only while the owner's idle_recheck is on, in the owner's recheck_order (recheck.select),
    within its daily share, and only when its whole budget fits what the cycle has left."""
    from ..instance.errors import Conflict, NotFound, ValidationError, WritesPaused
    from ..webcortex import autonomy, recheck, scheduler, state

    db, now, cycle_id = ctx.db, ctx.now, ctx.cycle["id"]
    why = _stopped(ctx)
    if why:
        return _skip(why, "rechecked")
    if not recheck.enabled(db):
        return _skip("recheck_off", "rechecked")
    cfg = state.get_config(db)
    if recheck.used_today(db, now) >= int(cfg.recheck_daily):
        return _skip("recheck_share", "rechecked")
    left, base = cycle.left_now(db, ctx.cycle), cfg.budget_for("fact_verification")
    ps, pp = _prices(db)
    if (
        base.max_requests > left["requests"]
        or base.max_bytes > left["bytes"]
        or base.max_queries * ps + base.max_pages * pp > left["money"]
    ):
        return _skip("cycle_budget_spent", "rechecked")
    split = _division(db, now, cfg)
    if (
        split is not None and split["refresh_room"] <= 0
    ):  # a re-check refreshes: never a place held for reaching
        return _skip("held_for_reaching", "rechecked")
    if scheduler._over_cap(db, now, cfg, held=0 if split is None else split["held"]):
        return _skip("cap_reached", "rechecked")
    handled = _handled(db, cycle_id)
    chosen = recheck.select(db, now, limit=RECHECKS + len(handled))
    if chosen["admitted"]["gate"]:
        return _skip(
            "allowance_spent" if autonomy.enabled(db) else "autonomy_off", "rechecked"
        )
    cooling = autonomy._recent(db, now, float(autonomy.policy(db)["cooldown"]))
    picks = [
        p
        for p in chosen["picks"]
        if agenda.digest(db, p["key"]) not in handled and p["key"] not in cooling
    ]
    if not picks:
        return _skip("nothing_admitted", "rechecked")
    pick = picks[0]
    item = agenda.intend(
        db,
        cycle_id,
        "recheck",
        refs.ref("knowledge", pick["knowledge_id"]),
        agenda.digest(db, pick["key"]),
        now,
    )
    if item is None:
        return _skip("forgotten", "rechecked")
    try:
        task = recheck.submit(db, pick, chosen["admitted"], now, request=ctx.tag, path="sleep")
    except Conflict:
        why = "already_queued"
    except autonomy.BudgetRefused:
        why = "allowance_spent"
    except ValidationError:
        why = _refused(db, now, cfg, pick.get("statement") or "")
        why = "refused_at_submit" if why == "private" else why
    except (NotFound, WritesPaused):
        why = "refused_at_submit"
    else:
        return _link_recheck(ctx, item, task["id"])
    with store.write(
        db
    ):  # the intent is settled: no later step or pass can take it over (S1C_REVIEW M1)
        agenda.settle(db, item, "dropped", now)
    return _skip(why, "rechecked") | {"refused": [item]}


def _link_recheck(ctx, item, task_id) -> dict:
    """recheck.submit is its own transaction: the link and the mark follow in the next one (the probe repairs a
    crash between the two)."""
    with store.write(ctx.db):
        if not agenda.link(ctx.db, item, task_id, ctx.now):
            return _skip("forgotten", "rechecked")
        _mark(ctx.db, ctx.cycle["id"], ctx.holder, "recheck", _number(ctx), item)
    return _submitted(item, task_id, "fact_verification", "rechecked")


def _recheck_probe(ctx) -> dict | None:
    """Did this step's re-check happen? Its mark; else the task recheck.submit queued with this step's tag (never
    another task of the same item: S1C_REVIEW M1), linked to this cycle's intent on that item (the repair of a
    crash between the submission and the link)."""
    from ..webcortex import orchestrator

    db, cycle_id = ctx.db, ctx.cycle["id"]
    mark = _mark_of(db, cycle_id, "recheck", _number(ctx))
    if mark is not None:
        if _gone(db, mark):
            return _skip("forgotten", "rechecked")
        task_id = db.execute(
            "SELECT task_id FROM sleep_agenda WHERE id=?", (mark[2],)
        ).fetchone()[0]
        return _submitted(mark[2], task_id, "fact_verification", "rechecked")
    task_id = orchestrator.by_request(db, None, ctx.tag)
    if task_id is None:
        return None
    origin = db.execute(
        "SELECT origin FROM web_tasks WHERE id=?", (task_id,)
    ).fetchone()[0]
    kid = int(origin.partition(":")[2]) if origin.partition(":")[2].isdigit() else -1
    with store.write(
        db
    ):  # the item of the task's knowledge (its intent, or placed again), held now
        key = db.execute("SELECT key FROM web_knowledge WHERE id=?", (kid,)).fetchone()
        item = None
        if key is not None and _valid("knowledge", kid):
            item = agenda.place(
                db,
                cycle_id,
                "recheck",
                refs.ref("knowledge", kid),
                agenda.digest(db, key[0]),
                ctx.now,
            )
    return (
        _skip("forgotten", "rechecked")
        if item is None
        else _link_recheck(ctx, item, task_id)
    )


def _outcome(status, result) -> str | None:
    """The agenda outcome of a linked task in `status` (None: not finished). A cancelled task (window end, the
    owner) is `deferred`, never an outcome. Knowledge kept (provisional), strengthened or kept as a new version
    (superseded: S1C_REVIEW L8) is `kept_provisional`."""
    if status in ("completed", "partial"):
        found = (json.loads(result or "{}") or {}).get("consolidation") or {}
        if (
            found.get("provisional")
            or found.get("strengthened")
            or found.get("superseded")
        ):
            return "kept_provisional"
        if found.get("contested"):
            return "disputed"
        return "unresolved"
    if status == "failed":
        return "unresolved"
    if status == "cancelled":
        return "deferred"
    return None


def settle_finished(db, cycle_id, now) -> dict:
    """The cycle's submitted items whose task finished get their outcome. Inside the caller's transaction.
    {"harvested": [item ids], "unfinished": n, "outcomes": {status: n}}."""
    rows = db.execute(
        "SELECT a.id, t.status, t.result FROM sleep_agenda a JOIN web_tasks t ON t.id=a.task_id WHERE "
        "a.last_cycle=? AND a.status='submitted' ORDER BY a.created_at, a.id",
        (cycle_id,),
    ).fetchall()
    harvested, unfinished, outcomes = [], 0, {}
    for item, status, result in rows:
        outcome = _outcome(status, result)
        if outcome is None:
            unfinished += 1
            continue
        agenda.settle(db, item, outcome, now)
        harvested.append(item)
        outcomes[outcome] = outcomes.get(outcome, 0) + 1
    return {"harvested": harvested, "unfinished": unfinished, "outcomes": outcomes}


def _harvest(ctx):
    done = settle_finished(ctx.db, ctx.cycle["id"], ctx.now)
    result = {
        "harvested": done["harvested"][:MAX_REFS],
        "unfinished": done["unfinished"],
        "outcomes": done["outcomes"],
    }
    if done["unfinished"]:
        return Wait(result)
    return result | {
        "lines": [
            _line(
                "discover",
                "harvested",
                len(done["harvested"]),
                done["harvested"],
                counts=done["outcomes"],
            )
        ]
    }


# ---- D. synthesise --------------------------------------------------------------------------------------------------


def _synth_read(ctx) -> dict:
    """The hypotheses and the contradicted claims this cycle's tasks produced, each with the agenda item of the task
    that produced it (its parent). No subject digest: a step result keeps references only, and synthesise.write
    reads each key again where it writes (S1C_REVIEW M3)."""
    db, out = ctx.db, []
    rows = db.execute(
        "SELECT h.id, a.id FROM web_hypotheses h JOIN sleep_agenda a ON a.task_id=h.task_id "
        "WHERE a.last_cycle=? ORDER BY h.id",
        (ctx.cycle["id"],),
    ).fetchall()
    for hid, parent in rows:
        out.append(
            {"kind": "hypothesis", "ref": refs.ref("hypothesis", hid), "parent": parent}
        )
    rows = db.execute(
        "SELECT DISTINCT c.id, a.id FROM web_claim_links l JOIN sleep_agenda a ON "
        "a.task_id=l.task_id JOIN web_claims c ON c.id=l.src WHERE l.kind='contradicts' AND "
        "l.src_kind='claim' AND a.last_cycle=? ORDER BY c.id",
        (ctx.cycle["id"],),
    ).fetchall()
    for cid, parent in rows:
        if _valid("claim", cid):
            out.append(
                {"kind": "question", "ref": refs.ref("claim", cid), "parent": parent}
            )
    predictions = db.execute(
        "SELECT count(*) FROM web_predictions p JOIN web_hypotheses h ON h.id=p.hypothesis_id "
        "JOIN sleep_agenda a ON a.task_id=h.task_id WHERE a.last_cycle=?",
        (ctx.cycle["id"],),
    ).fetchone()[0]
    return {"items": out[:50], "predictions": predictions}


def _synth_write(ctx) -> dict:
    read = _done(ctx.db, ctx.cycle["id"], "synthesise", "read") or {
        "items": [],
        "predictions": 0,
    }
    db, cycle_id = ctx.db, ctx.cycle["id"]
    made, guarded, known = [], 0, 0
    for entry in read["items"]:
        if not all(isinstance(entry.get(k), str) for k in ("kind", "ref", "parent")):
            continue
        key = _key_of(
            db, entry["ref"]
        )  # read here, inside this step's write transaction
        if key is None:  # forgotten since the read
            continue
        subject = agenda.digest(db, key)
        if (
            agenda.by_digest(db, subject) is not None
        ):  # the agenda already holds this subject (S1C_REVIEW L2)
            known += 1
            continue
        if not agenda.guard_allows(db, cycle_id, entry["parent"]):
            guarded += 1
            continue
        item = agenda.follow_up(
            db, cycle_id, entry["kind"], entry["ref"], subject, entry["parent"], ctx.now
        )
        if item is not None:
            made.append(item)
    return {
        "lines": [
            _line("synthesise", "follow_ups", len(made), made),
            _line("synthesise", "guarded", guarded),
            _line("synthesise", "known", known),
            _line("synthesise", "predictions", read.get("predictions", 0)),
        ]
    }


def _key_of(db, ref) -> str | None:
    """The subject key of a hypothesis or a claim reference, or None when the record is no longer held."""
    kind, _, rid = ref.partition(":")
    if kind == "hypothesis":
        row = db.execute("SELECT key FROM web_hypotheses WHERE id=?", (rid,)).fetchone()
    elif kind == "claim":
        row = db.execute(
            "SELECT key FROM web_claims WHERE id=? LIMIT 1", (rid,)
        ).fetchone()
    else:
        row = None
    return None if row is None else row[0]


# ---- E. improve -----------------------------------------------------------------------------------------------------


def _sentinel(db, now) -> dict:
    from ..mcs import sentinel

    found = {}
    for finding in sentinel.check(db, now):
        found[refs.word(finding.check)] = found.get(refs.word(finding.check), 0) + 1
    return found


def _improve(ctx) -> dict:
    from ..mcs import status

    lines = []
    if _observing(ctx.db):
        found = _sentinel(ctx.db, ctx.now)
        lines.append(_line("improve", "sentinel", sum(found.values()), counts=found))
    else:
        lines.append(_line("improve", "sentinel", 0, word="not_observed"))
    view = status.plasticity_view(ctx.db, ctx.now)
    proposals = {
        k: v
        for k, v in (view.get("proposals") or {}).items()
        if refs.allowed(k, key=True) and isinstance(v, int) and not isinstance(v, bool)
    }
    lines.append(
        _line(
            "improve",
            "m1",
            len(view.get("holds") or []),
            word=refs.word(view.get("mode")),
            counts={
                "promoted": int(bool(view.get("promoted"))),
                "reverted": int(bool(view.get("reverted"))),
                "active": int(bool(view.get("active"))),
                "deficiencies": len(view.get("deficiencies") or []),
                **proposals,
            },
        )
    )
    return {"lines": lines}


def _learn(ctx) -> dict:
    """Sub-step learn.N of the learning cycle's night step (learning/cycle.py): one stage, its row written in one
    transaction; {"n": simulated decisions}, or skipped (cycle_budget_spent, gate_closed). The test's fresh process
    is ended as soon as the owner's activity (foreground.active) or a cancel of the cycle is seen, not only at the
    next step boundary."""
    from . import foreground

    def stop() -> bool:
        asked = ctx.db.execute("SELECT request FROM sleep_cycles WHERE id=?", (ctx.cycle["id"],)).fetchone()
        return (asked is not None and asked[0] == "cancel") or foreground.active(ctx.db, ctx.now) is not None

    return learning.step(ctx.db, ctx.cycle["id"], _number(ctx), now=ctx.now, stop=stop)


def _learn_probe(ctx) -> dict | None:
    return learning.probe(ctx.db, ctx.cycle["id"], _number(ctx))


def _nervous_active(db) -> bool:
    """`when` of the nervous sub-steps (NERVOUS SPEC 14.1, AMENDMENTS F1): a live action grant, readable nervous
    settings, not halted."""
    from ..nervous import consolidate

    return consolidate.present(db)


def _nervous_exploring(db) -> bool:
    """`when` of nervous.explore (NERVOUS SPEC 14.1): _nervous_active, and night_operations above 0."""
    from ..nervous import consolidate

    return consolidate.exploring(db)


def _nervous_validated(db) -> bool:
    """`when` of nervous.promote: _nervous_active, and the nervous promotion policy is `validated`."""
    from ..nervous import consolidate

    return consolidate.validated(db)


class _Night:
    """What growth is given so that its look outside may be submitted in this cycle (growth/outside.py; it may not import
    Sleep). Sleep only coordinates: the look is a research task as any other of the cycle, run by the research worker, out
    of the cycle's own tasks, requests, bytes and money, and one of the night's exploration limit (nervous
    night_operations, whose 0 means none). What growth asks for itself (the owner's switch, the day's count that Rest and
    Sleep share, the allowance, the screen) it asks here as in Rest."""

    def __init__(self, ctx):
        self.ctx = ctx

    def open(self) -> bool:
        """Whether a look may be submitted now: before the cycle has taken in its tasks, so that this one is waited for."""
        from ..nervous import config, consolidate, explore

        db = self.ctx.db
        return (
            consolidate.exploring(db)
            and explore.spent_today(db, self.ctx.now) < config.load(db).config.night_operations
            and self.waits()
            and _gate(self.ctx)["stop"] is None
            and _spent(self.ctx) is None
        )

    def waits(self) -> bool:
        """Whether this cycle has still to wait for its tasks (phase C's harvest), so that a sub-step comes after it."""
        return _done(self.ctx.db, self.ctx.cycle["id"], "discover", "harvest") is None

    def budget(self, base) -> dict:
        return _task_budget(self.ctx.db, base, cycle.left_now(self.ctx.db, self.ctx.cycle))

    def take(self, opportunity_id, key, task_id, now) -> str:
        """INSIDE the submission's transaction: the cycle's item for the look, linked to its task, and the night's limit
        charged. "", or why not: `budget` when one of them cannot be, `unavailable` when another holds the cycle now; the
        caller then takes everything back."""
        from ..nervous import explore

        db, cycle_id = self.ctx.db, self.ctx.cycle["id"]
        item = agenda.place(db, cycle_id, "question", refs.ref("opportunity", opportunity_id), agenda.digest(db, key), now)
        if item is None or not agenda.link(db, item, task_id, now) or not explore.charge_look(db, now):
            return "budget"
        try:
            _mark(db, cycle_id, self.ctx.holder, "research", 1 + len(_marks(db, cycle_id)), item)
        except cycle.LostLease:
            return "unavailable"
        return ""


def _nervous(ctx) -> dict:
    """A nervous sub-step (nervous/consolidate.py sleep_step): its part of the pass and its record; ended within a
    part as soon as the owner's activity (foreground.active) or a cancel of the cycle is seen. While the `rest` setting is
    on, what the learning sub-steps induced, tried and promoted is the one learning process's to do (rest/work.py, `cycle`),
    under this cycle; the pass record is written after it, so a sub-step cut short goes on from the process's records. Its
    result names the opportunities advanced, and counts the times it went on with what Rest had begun. That process may
    submit its look outside as a task of this cycle (`_Night`). An `own` sub-step
    runs inside Sleep's transaction, where no step of that process may be done: it leaves them to the next that can."""
    from ..nervous import consolidate
    from ..rest import work
    from . import foreground

    def stop(now=ctx.now) -> bool:
        asked = ctx.db.execute("SELECT request FROM sleep_cycles WHERE id=?", (ctx.cycle["id"],)).fetchone()
        return (asked is not None and asked[0] == "cancel") or foreground.active(ctx.db, now) is not None

    name = ctx.step.step
    learns = set(consolidate.STEP_PARTS.get(name, ())) & set(consolidate.LEARNING_PARTS)
    if not learns or not work.on(ctx.db) or not consolidate.present(ctx.db):
        return consolidate.sleep_step(ctx.db, ctx.cycle["id"], name, ctx.now, stop=stop)
    from ..webcortex import services

    began, done = time.monotonic(), {"trials": 0, "steps": 0, "promoted": 0, "opportunities": [], "handoffs": 0}

    def clock() -> float:                           # (a model call begun since the sub-step did is seen)
        return ctx.now + time.monotonic() - began

    if ctx.step.kind != "own":
        (since,) = ctx.db.execute("SELECT max(finished_at) FROM sleep_steps WHERE cycle_id=?", (ctx.cycle["id"],)).fetchone()
        done = work.cycle(ctx.db, ctx.cycle["id"], name, holder=services.holder_id(), clock=clock,
                          stop=lambda: stop(clock()), since=ctx.cycle["opened_at"] if since is None else since,
                          seconds=min(work.NIGHT, consolidate.STEP_SECONDS[name]), night=_Night(ctx))
    consolidate.sleep_step(ctx.db, ctx.cycle["id"], name, ctx.now, stop=stop, without=consolidate.LEARNING_PARTS)
    out = {"n": done["trials"], "done": done["steps"], "promoted": done["promoted"]}
    if done["opportunities"]:
        out["opportunities"] = [refs.ref("opportunity", o) for o in done["opportunities"][:MAX_REFS]]
    if done["handoffs"]:
        out["handoffs"] = done["handoffs"]
    return out


def _nervous_probe(ctx) -> dict | None:
    from ..nervous import consolidate

    return consolidate.sleep_probe(ctx.db, ctx.cycle["id"], ctx.step.step)


def _foresight_on(db) -> bool:
    """`when` of foresight.consolidate (PREDICTIVE): the individual's foresight mode is observe, shadow or active."""
    from ..foresight import config as foresight_config

    return foresight_config.mode(db) != "off"


def _foresight(ctx) -> dict:
    """foresight.consolidate (foresight/learn.py sleep_step), bounded by FORESIGHT_SECONDS and ended between records as
    soon as the owner's activity (foreground.active) or a cancel of the cycle is seen. The skills still usable are the
    nervous record's (consolidate.live_skills), so the exceptions of the others go."""
    from ..foresight import learn as foresight_learn
    from ..nervous import consolidate
    from . import foreground

    deadline = time.monotonic() + FORESIGHT_SECONDS

    def stop() -> bool:
        if time.monotonic() >= deadline:
            return True
        asked = ctx.db.execute("SELECT request FROM sleep_cycles WHERE id=?", (ctx.cycle["id"],)).fetchone()
        return (asked is not None and asked[0] == "cancel") or foreground.active(ctx.db, ctx.now) is not None

    return foresight_learn.sleep_step(ctx.db, ctx.now, live_skills=consolidate.live_skills(ctx.db), stop=stop)


def _foresight_probe(ctx) -> dict | None:
    from ..foresight import learn as foresight_learn

    return foresight_learn.sleep_probe(ctx.db, ctx.cycle["opened_at"])


def _dialogue_held(db) -> bool:
    """`when` of dialogue.consolidate (RELATIONAL): the individual holds something said in conversation or learned
    from it."""
    return db.execute("SELECT 1 FROM dialogue_turns UNION ALL SELECT 1 FROM dialogue_evidence LIMIT 1").fetchone() \
        is not None


def _dialogue(ctx) -> dict:
    """dialogue.consolidate: the expiry of what was said, and the slow learning pass when no answer model is set up
    (with one, the worker's idle pass replays the candidates; Sleep makes no model call). Ended between people as soon
    as the owner's activity (foreground.active) or a cancel of the cycle is seen, or DIALOGUE_SECONDS pass."""
    from ..dialogue import learn as dialogue_learn
    from . import foreground

    deadline = time.monotonic() + DIALOGUE_SECONDS

    def stop() -> bool:
        if time.monotonic() >= deadline:
            return True
        asked = ctx.db.execute("SELECT request FROM sleep_cycles WHERE id=?", (ctx.cycle["id"],)).fetchone()
        return (asked is not None and asked[0] == "cancel") or foreground.active(ctx.db, ctx.now) is not None

    return dialogue_learn.asleep(ctx.db, ctx.now, stop=stop)


def _policies(ctx) -> dict:
    """Phase E's shipped verdicts and the neutral improvement line, read at closing (pure, cheap, no task), so they
    are in every wake report, a window that ends during harvest included (S1C_REVIEW L3)."""
    shipped = report.policies()
    verdicts = {}
    for p in shipped["policies"]:
        verdicts[p["verdict"]] = verdicts.get(p["verdict"], 0) + 1
    supported = shipped["supported"]
    return {
        "lines": [
            _line(
                "improve",
                "policies",
                len(shipped["policies"]),
                counts=verdicts,
                word=refs.word(shipped["evidence"]),
            ),
            _line("improve", "candidate_supported", len(supported))
            if supported
            else _line("improve", "no_candidate_supported", 0),
        ],
        "policies": [[p["policy"], p["verdict"]] for p in shipped["policies"]],
    }


# ---- closing: outcomes, F validate, the snapshot, the report -----------------------------------------------------


def _outcomes(ctx) -> dict:
    done = settle_finished(ctx.db, ctx.cycle["id"], ctx.now)
    return {"harvested": done["harvested"][:MAX_REFS], "outcomes": done["outcomes"]}


def _validate_records(ctx) -> dict:
    db, cycle_id = ctx.db, ctx.cycle["id"]
    since = _since(db, ctx.cycle)
    from ..webcortex import emitted

    states = {}
    for _task, status, _usage in cycle.linked_tasks(db, cycle_id):
        states[refs.word(status)] = states.get(refs.word(status), 0) + 1
    stale = [
        refs.ref("knowledge", k)
        for (k,) in db.execute(
            "SELECT id FROM web_knowledge WHERE status='stale' AND updated_at>=? ORDER BY id LIMIT ?",
            (since, MAX_REFS),
        )
    ]
    disputed = [
        refs.ref("knowledge", k)
        for (k,) in db.execute(
            "SELECT id FROM web_knowledge WHERE contradicting NOT IN ('[]','') AND updated_at>=? ORDER BY id LIMIT ?",
            (since, MAX_REFS),
        )
    ]
    growth = _done(db, cycle_id, "consolidate", "growth") or {}
    return {
        "lines": [
            _line("validate", "tasks", sum(states.values()), counts=states),
            _line("validate", "own_output", emitted.stored(db)),
            _line("validate", "knowledge_stale", len(stale), stale),
            _line("validate", "knowledge_disputed", len(disputed), disputed),
            _line(
                "validate",
                "growth",
                (growth.get("growth") or {}).get("file_bytes", 0),
                word="over_bound"
                if growth.get("exceeded")
                else "within_bound"
                if growth
                else "not_measured",
            ),
        ]
    }


def _validate_mcs(ctx) -> dict:
    db = ctx.db
    if not _observing(db):
        return {
            "lines": [
                _line("validate", "retention", 0, word="not_observed"),
                _line("validate", "sentinel", 0, word="not_observed"),
            ]
        }
    from ..mcs import competence

    days = snapshot.listing(db, 2)
    lines = []
    if len(days) < 2:
        lines.append(_line("validate", "retention", 0, word="not_measured"))
    else:
        b_cycle, a_cycle = (
            cycle.get(db, days[0]["cycle"]),
            cycle.get(db, days[1]["cycle"]),
        )
        if a_cycle is None or b_cycle is None:
            lines.append(_line("validate", "retention", 0, word="not_measured"))
        else:
            kept = competence.retention(
                db,
                a=(_since(db, a_cycle), a_cycle["closed_at"] or a_cycle["opened_at"]),
                b=(_since(db, b_cycle), b_cycle["closed_at"] or ctx.now),
            )
            strata = kept.get("strata") or []
            lines.append(
                _line(
                    "validate",
                    "retention",
                    len(strata),
                    counts={
                        "compared": sum(
                            1
                            for s in strata
                            if "change" in s
                            and isinstance(s["change"], dict)
                            and "status" not in s["change"]
                        ),
                        "not_enough": sum(
                            1
                            for s in strata
                            if not isinstance(s.get("change"), dict)
                            or "status" in s["change"]
                        ),
                    },
                )
            )
    found = _sentinel(db, ctx.now)
    lines.append(_line("validate", "sentinel", sum(found.values()), counts=found))
    return {"lines": lines}


def _snapshot_read(ctx) -> dict:
    return {
        "day": snapshot.day_of(ctx.db, ctx.cycle),
        "record": snapshot.build(ctx.db, ctx.cycle, ctx.now),
    }


def _snapshot_write(ctx) -> dict:
    read = _done(ctx.db, ctx.cycle["id"], "close", "snapshot.read")
    if read is None:
        return {
            "skipped": "not_recorded",
            "lines": [_line("close", "snapshot", 0, word="not_recorded")],
        }
    done = snapshot.write(ctx.db, ctx.cycle["id"], read["day"], read["record"], ctx.now)
    return {"day": read["day"], "lines": [_line("close", "snapshot", 1, word=done)]}


def _report(ctx) -> dict:
    wake = report.build(ctx.db, cycle.get(ctx.db, ctx.cycle["id"]))
    report.write(ctx.db, ctx.cycle["id"], ctx.holder, wake)
    return {"n": len(wake["lines"])}


# ---- the plan ---------------------------------------------------------------------------------------------------------

register(Step("reflect", "report", "pure", _reflect_report))
# the measurement core's reads grow with the evidence (about 10 s at a million rows: S1-C fix round, L5); a pure step
# that calls them has no local deadline (it reads a snapshot and holds no lock), so a large individual never fails it
register(Step("reflect", "competence", "pure", _reflect_competence, local=False))
register(Step("reflect", "operations", "pure", _reflect_operations))
register(Step("consolidate", "sweep", "safe", _sweep))
register(Step("consolidate", "lists", "pure", _lists))
register(Step("consolidate", "growth", "pure", _growth))
register(Step("discover", "gate", "pure", _gate))
for _n in range(1, RECHECKS + 1):
    register(
        Step(
            "discover",
            f"recheck.{_n}",
            "probed",
            _recheck,
            probe=_recheck_probe,
            local=False,
        )
    )
for _n in range(1, SUBMITS + 1):
    register(
        Step(
            "discover",
            f"submit.{_n}",
            "probed",
            _submit,
            probe=_submit_probe,
            local=False,
        )
    )
register(Step("discover", "harvest", "own", _harvest))
register(Step("synthesise", "read", "pure", _synth_read))
register(Step("synthesise", "write", "own", _synth_write))
register(Step("improve", "read", "pure", _improve))
for _n in range(1, learning.N + 1):  # in the plan only while learning is at propose (learning/cycle.py)
    register(
        Step(
            "improve",
            f"learn.{_n}",
            "probed",
            _learn,
            probe=_learn_probe,
            local=False,
            when=learning.active,
        )
    )
# NERVOUS SPEC 14.1 with AMENDMENTS F1: in the plan only while an action grant is live (nervous/consolidate.py)
register(Step("reflect", "nervous.review", "pure", _nervous, when=_nervous_active))
register(Step("consolidate", "nervous.induce", "probed", _nervous, probe=_nervous_probe, local=False,
              when=_nervous_active))
for _n in range(1, 4):
    register(Step("improve", f"nervous.trial.{_n}", "probed", _nervous, probe=_nervous_probe, local=False,
                  when=_nervous_active))
register(Step("improve", "nervous.promote", "own", _nervous, when=_nervous_validated))
register(Step("discover", "nervous.explore", "probed", _nervous, probe=_nervous_probe, local=False,
              when=_nervous_exploring))
register(Step("validate", "nervous.regress", "probed", _nervous, probe=_nervous_probe, local=False,
              when=_nervous_active))
register(Step("validate", "nervous.regulate", "own", _nervous, when=_nervous_active))
# PREDICTIVE: foresight's consolidation, in the plan only while the foresight mode is not off (absent reads off)
register(Step("consolidate", "foresight.consolidate", "probed", _foresight, probe=_foresight_probe, local=False,
              when=_foresight_on))
# RELATIONAL: conversation's expiry and slow pass, in the plan only while the individual holds conversation
register(Step("consolidate", "dialogue.consolidate", "safe", _dialogue, local=False, when=_dialogue_held))
register(Step("close", "outcomes", "own", _outcomes))
register(Step("close", "validate.records", "pure", _validate_records))
register(Step("close", "validate.mcs", "pure", _validate_mcs, local=False))
register(Step("close", "policies", "pure", _policies))
register(Step("close", "snapshot.read", "pure", _snapshot_read, local=False))
register(Step("close", "snapshot.write", "own", _snapshot_write))
register(Step("close", "report", "own", _report))
