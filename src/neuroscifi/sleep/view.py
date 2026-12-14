"""What the console shows of sleep (spec section 11): ONE record, built only by reading. GET /api/sleep returns it and
the console's Sleep card (console/web/sleep.mjs) draws every element from it.

record(db, now) -> {
  "enabled":    the setting is on (a damaged setting reads as off)
  "state":      "off" or "idle" (no open cycle; the setting off or on), else the open cycle's state
                (running, paused, yielding, closing)
  "cycle":      None, or the open cycle: {"id", "state", "phase" (None between phases), "step" (None, or the last
                step row begun: {"phase", "step", "state"}), "trigger" (schedule or manual), "opened_at",
                "window_start", "window_end", "ends_at" (window end or duration cap, the earlier), "request"
                (None or the pending word: pause, resume, wake, cancel), "request_by", "request_at", "why" (None, or
                why it yields, or why a resume waits: an admit.REFUSALS word), "intensity", "budget" (fixed at open)}
  "window":     {"open": None or {"start", "end"} of a window open now, "next": None or {"start", "end"}}
  "settings":   {"schedule" ({"mon": ["23:00", "06:00"], ..., "sun": null}), "timezone", "zone_warning" (None or a
                window.WARNINGS word: the window is read in UTC), "intensity", "duration_minutes" (None: the
                intensity's minutes), "cap_minutes", "money_cap", "problem" (None or a config.ERRORS word: the saved
                row is damaged and reads as off), "set_by", "set_at"}
  "budget":     the budget of a cycle under the settings (config.budget, with "duration_minutes" = cap_minutes)
  "budgets":    the fixed table: {"light" | "standard" | "deep": that intensity's budget under the settings}
  "spent":      None, or what the open cycle has spent (cycle.spent_now: seconds, tasks, requests, bytes,
                model_calls, money)
  "scheduler":  True, False or None: something runs sleep's pass on its own (cli.scheduler_running; None also when
                that check fails in any way)
  "refusal":    None, or what refuses the owner's "sleep now" right now: "cycle_open", or admit's word
  "autonomy_on": autonomous research is on (sleep's research is charged to its daily allowance and needs it)
  "history":    the last HISTORY cycles, newest first (missed windows included): {"id", "trigger", "state",
                "opened_at", "window_start", "window_end", "closed_at", "close_reason" (None while open), "spent"}
  "report":     None (no cycle has closed yet), or the newest cycle that closed, completed or cancelled (report.last:
                {"cycle", "state", "trigger", "opened_at", "closed_at", "close_reason", "spent", "wake", and
                "learning" only for a cycle that ran phase E's learn.N steps: learning/cycle.py summary(), its "lines"
                plain sentences; "wake" is the wake report, None for a cancelled cycle, which runs no closing step)
                with "steps": that cycle's step
                rows in the order they began, [{"phase", "step", "state", "reason" (None or a fixed word), "skipped"
                (None or the refs.SKIPS word a done step gave for doing nothing), "tries"}]
  "agenda":     None (the agenda holds no item), or {"counts": agenda.counts, "items": the newest AGENDA_SHOWN items
                (agenda.listing)}
  "policies":   the candidate policies and their recorded verdicts (report.policies); never None: when the packaged
                file cannot be read it is {"evidence": "unreadable", "policies": [], "supported": [], ...}
  "words":      the plain words `nsf sleep` says for these fixed words, the CLI's own tables (sleep/cli.py), so the
                card and the terminal never drift apart: {"states", "why", "close", "lines", "skips", "agenda"}, and
                "skipped": the refs.SKIPS words that mean a step did not do its work (not the three "not measured"
                words, which say a measure is missing), "unmeasured": those three; and, once sleep/cli.py has them,
                "counts", "kinds", "verdicts", "policies", "categories", "triggers"
  "offsets":    {an instant's whole seconds: the zone of the windows' offset from UTC at it, in minutes} for every
                instant above that the card shows, so it draws each as the wall time of the windows' zone (the
                machine's own for "system"), whatever the browser's zone
}

Every string outside "words" is a fixed word, an instant's digits ("23:00"), an id, a whole reference, or the owner's
saved zone name; never free text. "words" holds only the CLI's fixed tables. Nothing here writes: the admission is
asked with record=False (the background gate records no shadow observation).
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime

from . import admit, agenda, cli, config, cycle, refs, report, window

HISTORY = 10  # cycles shown, newest first
AGENDA_SHOWN = 20  # agenda items shown, newest first
NOT_MEASURED = (
    "not_observed",
    "not_recorded",
    "not_measured",
)  # a missing measure, not a step that did nothing
WORDS = {
    "states": cli.STATE_WORDS,
    "why": cli.WHY_WORDS,
    "close": cli.CLOSE_WORDS,
    "lines": cli.LINE_WORDS,
    "skips": cli.SKIP_WORDS,
    "agenda": cli.AGENDA_WORDS,
    "skipped": [word for word in refs.SKIPS if word not in NOT_MEASURED],
    "unmeasured": list(NOT_MEASURED),
}
# The terminal's further tables: the words for a report line's count keys and value words, the agenda's kinds, the
# verdicts, the candidate policies' names and categories, the triggers, and what a cycle with no wake report says (by
# its state). One table serves the terminal and the card.
WORDS["counts"] = cli.COUNT_WORDS
WORDS["values"] = cli.VALUE_WORDS
WORDS["kinds"] = cli.KIND_WORDS
WORDS["verdicts"] = cli.VERDICT_WORDS
WORDS["policies"] = cli.POLICY_NAME_WORDS
WORDS["categories"] = cli.CATEGORY_WORDS
WORDS["triggers"] = cli.TRIGGER_WORDS
WORDS["no_wake"] = cli.NO_WAKE_WORDS
WORDS["groups"] = cli.GROUP_WORDS  # the wake report's four headings (report.GROUPS, V1 L4)


def scheduler() -> bool | None:
    """cli.scheduler_running, and None (sleep cannot tell) when that fails in any way: the record never fails for it."""
    try:
        return cli.scheduler_running()
    except Exception:  # noqa: BLE001 - an unknown answer, never an error: the card says sleep cannot tell
        return None


def _offsets(rec, tz) -> dict:
    """{whole seconds of each instant the card shows, as a string: the zone of the windows' offset from UTC then, in
    minutes}: the card draws every instant as the wall time of the windows' zone (the machine's own for "system"),
    whatever zone the browser that shows it is in."""
    c, w, r = rec["cycle"], rec["window"], rec["report"]
    instants = [x[k] for x in (w["open"], w["next"]) if x for k in ("start", "end")]
    instants += [c[k] for k in ("opened_at", "ends_at")] if c else []
    instants += [x[k] for x in rec["history"] for k in ("window_start", "window_end")]
    instants += [r[k] for k in ("opened_at", "closed_at")] if r else []
    out = {}
    for t in instants:
        if isinstance(t, (int, float)):
            offset = datetime.fromtimestamp(int(t), tz).utcoffset()
            out[str(int(t))] = (
                int(offset.total_seconds() // 60) if offset is not None else 0
            )
    return out


def _span(win) -> dict | None:
    return None if win is None else {"start": win.start, "end": win.end}


def _step(db, cycle_id) -> dict | None:
    row = db.execute(
        "SELECT phase, step, state FROM sleep_steps WHERE cycle_id=? ORDER BY started_at DESC LIMIT 1",
        (cycle_id,),
    ).fetchone()
    return None if row is None else {"phase": row[0], "step": row[1], "state": row[2]}


def _cycle(db, row) -> dict:
    report = row["report"]
    # a refused resume's reason stays in the report: it is said only while that resume is still pending
    why = (
        report.get("yielding") if row["state"] == "yielding"
        else report.get("waiting") if row["request"] == "resume" else None
    )
    return {
        "id": row["id"],
        "state": row["state"],
        "phase": row["phase"] or None,
        "step": _step(db, row["id"]),
        "trigger": row["trigger"],
        "opened_at": row["opened_at"],
        "window_start": row["window_start"],
        "window_end": row["window_end"],
        "ends_at": cycle.ends(row),
        "request": row["request"] or None,
        "request_by": row["request_by"] or None,
        "request_at": row["request_at"],
        "why": why if isinstance(why, str) else None,
        "intensity": row["intensity"],
        "budget": row["budget"],
    }


def _past(row) -> dict:
    return {
        "id": row["id"],
        "trigger": row["trigger"],
        "state": row["state"],
        "opened_at": row["opened_at"],
        "window_start": row["window_start"],
        "window_end": row["window_end"],
        "closed_at": row["closed_at"],
        "close_reason": row["close_reason"] or None,
        "spent": row["spent"],
    }


def _steps(db, cycle_id) -> list[dict]:
    return [
        {
            "phase": r[0],
            "step": r[1],
            "state": r[2],
            "reason": r[3] or None,
            "skipped": r[4] if isinstance(r[4], str) else None,
            "tries": r[5],
        }
        for r in db.execute(
            "SELECT phase, step, state, reason, json_extract(result, '$.skipped'), tries FROM sleep_steps "
            "WHERE cycle_id=? ORDER BY started_at, phase, step",
            (cycle_id,),
        ).fetchall()
    ]


def _report(db) -> dict | None:
    last = report.last(db)
    return None if last is None else last | {"steps": _steps(db, last["cycle"])}


def _agenda(db) -> dict | None:
    counts = agenda.counts(db)
    if not any(counts.values()):
        return None
    return {"counts": counts, "items": agenda.listing(db, limit=AGENDA_SHOWN)}


def record(db, now, *, running=scheduler) -> dict:
    """The record the console shows (module docstring). Reads only. `running`: what tells whether something runs
    sleep's pass (the console passes the answer it keeps for a minute)."""
    from ..webcortex import autonomy

    loaded = config.load(db)
    cfg = loaded.config
    tz, warning = window.zone(cfg.timezone)
    used = cycle.last_end(db, now)
    open_ = cycle.current(db)
    budget = config.budget(cfg) | {"duration_minutes": config.cap_minutes(cfg)}
    rec = {
        "enabled": cfg.enabled,
        "state": open_["state"] if open_ else ("idle" if cfg.enabled else "off"),
        "cycle": None if open_ is None else _cycle(db, open_),
        "window": {
            "open": _span(window.open_at(cfg.schedule, tz, now, not_before=used)),
            "next": _span(window.next_window(cfg.schedule, tz, now, not_before=used)),
        },
        "settings": {
            "schedule": config.schedule_to_json(cfg.schedule),
            "timezone": cfg.timezone,
            "zone_warning": warning,
            "intensity": cfg.intensity,
            "duration_minutes": cfg.duration_minutes,
            "cap_minutes": config.cap_minutes(cfg),
            "money_cap": cfg.money_cap,
            "problem": loaded.problem,
            "set_by": loaded.set_by,
            "set_at": loaded.set_at,
        },
        "budget": budget,
        "budgets": {
            name: config.budget(replace(cfg, intensity=name))
            for name in config.INTENSITIES
        },
        "spent": None if open_ is None else cycle.spent_now(db, open_),
        "scheduler": running(),
        "refusal": "cycle_open"
        if open_
        else admit.admit(db, now, need="manual", record=False),
        "autonomy_on": autonomy.enabled(db),
        "history": [_past(row) for row in cycle.history(db, HISTORY)],
        "report": _report(db),
        "agenda": _agenda(db),
        "policies": report.policies(),
        "words": WORDS,
    }
    rec["offsets"] = _offsets(rec, tz)
    return rec
