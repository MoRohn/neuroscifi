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
                                        `not_observed` while the owner's mcs_observe is off
                 operations (pure)      research tasks of the period by state, refusals, verified items per task,
                                        model calls and latency from the inference ledger (read only)
  B consolidate  sweep (safe)           governance.sweep, the existing expiry and consolidation
                 lists (pure)           the duplicate and contradiction lists (claim links, open hypotheses from
                                        conflicts, contested knowledge)
                 growth (pure)          the file's bytes and rows against GROWTH_BOUND since the last snapshot;
                                        exceeding it ends phase C for this cycle (`growth_bound`)
  C discover     gate (pure)            web access on, a fresh worker heartbeat (`no_worker`), the growth bound
                 recheck.1-3 (probed)   only while the owner's idle_recheck is on: recheck.select (the owner's
                                        recheck_order) and recheck.submit, each sized to what the cycle has left
                 submit.1-12 (probed)   autonomy.admission(path="sleep"); the first admitted subject not handled in
                                        this cycle is submitted as a `curiosity` task with the admission's mode and
                                        request=ctx.tag, its decision event (autonomy.decision_inputs) and its agenda
                                        link in the same transaction
                 harvest (own)          finished linked tasks become agenda outcomes; waits (cycle.Wait) while one
                                        still runs
  D synthesise   read (pure)            hypotheses and contradictions this cycle's tasks produced
                 write (own)            follow-up agenda items with their parent (the guard of spec 8)
  E improve      read (pure)            sentinel.check, M1's standing (mcs.status.plasticity_view) and the shipped
                                        verdicts (report.policies()); applies nothing
  close          outcomes (own)         the agenda outcomes of tasks that finished before closing
  (F validate)   validate.records (pure)  the cycle's tasks by state, the own-output counter, knowledge that went
                                        stale or disputed since the last cycle, the growth bound
                 validate.mcs (pure)    retention between the last two snapshots, sentinel findings
                 snapshot.read (pure)   the day's snapshot record (snapshot.build)
                 snapshot.write (own)   the day's row of sleep_snapshots
                 report (own)           the wake report (report.build) into the cycle's report

Phase F's steps are closing steps, so they run on every end path except a cancel (window end included).

Services: no fresh worker heartbeat -> `skipped: no_worker` (scheduler.worker_status reads the heartbeat file
against the wall clock). A model, search or memory service that cannot be reached (OSError, ConnectionError,
TimeoutError) -> `skipped: unavailable`; the cycle goes on.
"""

from __future__ import annotations

from contextlib import closing
import json
import sqlite3

from ..instance import store
from . import agenda, cycle, refs, report, snapshot
from .cycle import Step, Wait, register

DAY = 86400.0
SUBMITS = 12  # submission steps: the deep intensity's task budget (config.BUDGETS)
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
            sqlite3.connect(f"file:{ledger}?mode=ro", uri=True, timeout=2)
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
        if refs.allowed(k, key=True)
        and isinstance(v, (int, float))
        and not isinstance(v, bool)
    }
    if isinstance(swept.get("epochs"), list):
        counts["epochs"] = len(swept["epochs"])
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
    if gate.get("stop"):
        return gate["stop"]
    left = cycle.left(ctx.cycle)
    if left["tasks"] <= 0 or left["requests"] <= 0 or left["bytes"] <= 0:
        return "cycle_budget_spent"
    if _any_forgotten(ctx.db, ctx.cycle["id"]):
        return "forgotten"
    return None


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
    held = json.loads(row[0])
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


def _submit(ctx) -> dict:
    """One submission: the first subject autonomy.admission(path="sleep") admits, in its order, that this cycle has
    not handled. Admission's gate, its cooldown (re-read here as the tick does) and the owner's caps decide; sleep
    adds no order of its own."""
    from ..instance.errors import Conflict, ValidationError, WritesPaused
    from ..webcortex import autonomy, orchestrator, scheduler, state

    db, now, cycle_id = ctx.db, ctx.now, ctx.cycle["id"]
    why = _stopped(ctx)
    if why:
        return _skip(why)
    cfg = state.get_config(db)
    try:
        admitted = autonomy.admission(db, now, path="sleep")
    except UNAVAILABLE:
        return _skip("unavailable")
    if admitted["gate"]:
        return _skip("allowance_spent" if autonomy.enabled(db) else "autonomy_off")
    handled = _handled(db, cycle_id)
    picks = [
        p for p in admitted["chosen"] if agenda.digest(db, p["key"]) not in handled
    ]
    if not picks:
        return _skip("nothing_admitted")
    left = cycle.left(ctx.cycle)
    screened, elsewhere = [], []
    for pick in picks:
        cap = scheduler._over_cap(db, now, cfg)
        if cap:
            return _noting(_skip("cap_reached"), screened, elsewhere)
        if pick["key"] in autonomy._recent(
            db, now, float(autonomy.policy(db)["cooldown"])
        ):
            continue  # investigated since the ranking was read: the existing cooldown
        subject, ref = agenda.digest(db, pick["key"]), _ref_of(db, pick)
        if ref is None:
            continue
        base = cfg.budget_for(pick["mode"])
        budget = {
            "max_requests": min(base.max_requests, left["requests"]),
            "max_bytes": min(base.max_bytes, left["bytes"]),
        }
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
        except ValidationError:  # the privacy screen: never sent anywhere
            with store.write(db):
                item = agenda.place(
                    db, cycle_id, "question", ref, subject, now, status="dropped"
                )
            screened += [item] if item else []
            continue
        except (Conflict, WritesPaused):
            return _noting(_skip("refused_at_submit"), screened, elsewhere)
        except UNAVAILABLE:
            return _noting(_skip("unavailable"), screened, elsewhere)
        prepared["request"] = ctx.tag
        try:
            done = _queue(ctx, prepared, pick, admitted, ref, subject)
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
    return _noting(_skip("nothing_admitted"), screened, elsewhere)


def _queue(ctx, prepared, pick, admitted, ref, subject) -> dict:
    """The submission, its decision event, its agenda item and link and the cycle's mark: ONE write transaction (the
    orchestrator's own insert, as recheck.submit does). A task of this tag already queued is linked (a resume); an
    identical task already in flight is not linked (`already_queued`)."""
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
                db, now
            )  # the day's count, inside the inserting transaction
            found = orchestrator.insert(db, prepared, now)
            state.log_event(
                db,
                found,
                "decision",
                {"autonomy": autonomy.decision_inputs(pick, admitted)},
                now,
            )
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
    left, base = cycle.left(ctx.cycle), cfg.budget_for("fact_verification")
    if base.max_requests > left["requests"] or base.max_bytes > left["bytes"]:
        return _skip("cycle_budget_spent", "rechecked")
    if scheduler._over_cap(db, now, cfg):
        return _skip("cap_reached", "rechecked")
    chosen = recheck.select(db, now, limit=RECHECKS)
    if chosen["admitted"]["gate"]:
        return _skip(
            "allowance_spent" if autonomy.enabled(db) else "autonomy_off", "rechecked"
        )
    handled = _handled(db, cycle_id)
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
        task = recheck.submit(db, pick, chosen["admitted"], now)
    except Conflict:
        with store.write(db):
            agenda.settle(db, item, "dropped", now)
        return _skip("already_queued", "rechecked") | {"refused": [item]}
    except autonomy.BudgetRefused:
        return _skip("allowance_spent", "rechecked")
    except (NotFound, ValidationError, WritesPaused):
        with store.write(db):
            agenda.settle(db, item, "dropped", now)
        return _skip("refused_at_submit", "rechecked") | {"refused": [item]}
    return _link_recheck(ctx, item, task["id"])


def _link_recheck(ctx, item, task_id) -> dict:
    """recheck.submit is its own transaction: the link and the mark follow in the next one (the probe repairs a
    crash between the two)."""
    with store.write(ctx.db):
        if not agenda.link(ctx.db, item, task_id, ctx.now):
            return _skip("forgotten", "rechecked")
        _mark(ctx.db, ctx.cycle["id"], ctx.holder, "recheck", _number(ctx), item)
    return _submitted(item, task_id, "fact_verification", "rechecked")


def _recheck_probe(ctx) -> dict | None:
    db, cycle_id = ctx.db, ctx.cycle["id"]
    mark = _mark_of(db, cycle_id, "recheck", _number(ctx))
    if mark is not None:
        if _gone(db, mark):
            return _skip("forgotten", "rechecked")
        task_id = db.execute(
            "SELECT task_id FROM sleep_agenda WHERE id=?", (mark[2],)
        ).fetchone()[0]
        return _submitted(mark[2], task_id, "fact_verification", "rechecked")
    pending = agenda.pending_intent(db, cycle_id, "recheck")
    if pending is None:
        return None
    kid = pending["ref"].partition(":")[2]
    row = db.execute(
        "SELECT id FROM web_tasks t WHERE origin=? AND created_at>=? AND NOT EXISTS (SELECT 1 FROM "
        "sleep_agenda a WHERE a.task_id=t.id) ORDER BY created_at DESC LIMIT 1",
        (f"refresh:{kid}", ctx.cycle["opened_at"]),
    ).fetchone()
    return None if row is None else _link_recheck(ctx, pending["id"], row[0])


def _outcome(status, result) -> str | None:
    """The agenda outcome of a linked task in `status` (None: not finished). A cancelled task (window end, the
    owner) is `deferred`, never an outcome."""
    if status in ("completed", "partial"):
        found = (json.loads(result or "{}") or {}).get("consolidation") or {}
        if found.get("provisional") or found.get("strengthened"):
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
    that produced it (its parent) and its subject's digest."""
    db, out = ctx.db, []
    rows = db.execute(
        "SELECT h.id, h.key, a.id FROM web_hypotheses h JOIN sleep_agenda a ON a.task_id=h.task_id "
        "WHERE a.last_cycle=? ORDER BY h.id",
        (ctx.cycle["id"],),
    ).fetchall()
    for hid, key, parent in rows:
        out.append(
            {
                "kind": "hypothesis",
                "ref": refs.ref("hypothesis", hid),
                "digest": agenda.digest(db, key),
                "parent": parent,
            }
        )
    rows = db.execute(
        "SELECT DISTINCT c.id, c.key, a.id FROM web_claim_links l JOIN sleep_agenda a ON "
        "a.task_id=l.task_id JOIN web_claims c ON c.id=l.src WHERE l.kind='contradicts' AND "
        "l.src_kind='claim' AND a.last_cycle=? ORDER BY c.id",
        (ctx.cycle["id"],),
    ).fetchall()
    for cid, key, parent in rows:
        if _valid("claim", cid):
            out.append(
                {
                    "kind": "question",
                    "ref": refs.ref("claim", cid),
                    "digest": agenda.digest(db, key),
                    "parent": parent,
                }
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
    made, guarded = [], 0
    for entry in read["items"]:
        if not all(
            isinstance(entry.get(k), str) for k in ("kind", "ref", "digest", "parent")
        ):
            continue
        item = agenda.follow_up(
            ctx.db,
            ctx.cycle["id"],
            entry["kind"],
            entry["ref"],
            entry["digest"],
            entry["parent"],
            ctx.now,
        )
        if item is None:
            guarded += 1
        else:
            made.append(item)
    return {
        "lines": [
            _line("synthesise", "follow_ups", len(made), made),
            _line("synthesise", "guarded", guarded),
            _line("synthesise", "predictions", read.get("predictions", 0)),
        ]
    }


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
    shipped = report.policies()
    verdicts = {}
    for p in shipped["policies"]:
        verdicts[p["verdict"]] = verdicts.get(p["verdict"], 0) + 1
    lines.append(
        _line(
            "improve",
            "policies",
            len(shipped["policies"]),
            counts=verdicts,
            word=refs.word(shipped["evidence"]),
        )
    )
    supported = shipped["supported"]
    lines.append(
        _line("improve", "candidate_supported", len(supported))
        if supported
        else _line("improve", "no_candidate_supported", 0)
    )
    return {
        "lines": lines,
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
register(Step("reflect", "competence", "pure", _reflect_competence))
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
register(Step("close", "outcomes", "own", _outcomes))
register(Step("close", "validate.records", "pure", _validate_records))
register(Step("close", "validate.mcs", "pure", _validate_mcs))
register(Step("close", "snapshot.read", "pure", _snapshot_read, local=False))
register(Step("close", "snapshot.write", "own", _snapshot_write))
register(Step("close", "report", "own", _report))
