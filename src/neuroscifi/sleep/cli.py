"""`nsf sleep`: the owner's sleep settings and commands, in plain words (spec sections 5, 6, 11).

    nsf sleep status              on or off, the next window in local time, an open cycle's state and phase, warnings
    nsf sleep now [--yes]         start a cycle now (it states the budget and asks first; --yes for scripts)
    nsf sleep wake                end the open cycle now (asks nothing): it closes
    nsf sleep pause | resume      pause the open cycle, or let it go on
    nsf sleep cancel              stop the open cycle at once: its research tasks are cancelled, nothing else closes
    nsf sleep tick                one pass (`nsf start` runs it every 15 minutes; the tick timer runs the same pass)
    nsf sleep schedule [--daily HH:MM-HH:MM] [--day DAY=HH:MM-HH:MM|off ...]
                                  show or set the windows
    nsf sleep config [--on | --off] [--intensity I] [--zone Z] [--duration MINUTES | --duration intensity]
                     [--money DOLLARS]
                                  show or set the other settings
    nsf sleep history [--limit N] the cycles, newest first, missed windows included
    nsf sleep report [--cycle ID] the wake report of the last cycle that closed (or of one cycle), and the candidate
                                  policies with their recorded verdicts
    nsf sleep agenda [--status S] [--limit N]
                                  the research agenda, newest first, with the count of each status

Every command prints plain words; --json prints one JSON object instead. Exit status: 0 done; 2 refused (the
individual cannot be read, a value is refused, nothing is open to act on, the owner said no), with one plain
sentence on stderr; where a fixed word says why, it follows in parentheses, for scripts. `config` and `schedule` write the setting through cycle.save_settings: turning sleep off with a cycle open
writes the cancel request in the same transaction.

The commands open the individual without the graph-rule migration and run no sweep first, so `nsf sleep tick` with
sleep off reads one row and changes nothing.
"""

from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
import sys
import time

from ..agent_words import words
from ..instance import approvals, store
from ..instance.errors import InstanceError, ValidationError
from . import config, cycle, window

BY = "owner:cli"
START_TYPE = "sleep.start"      # its type of approval (instance/approvals.py)
TIMER = "neuroscifi-webcortex-tick.timer"
STATE_WORDS = {
    "running": "working",
    "paused": "paused by you",
    "yielding": "waiting",
    "closing": "closing",
    "completed": "completed",
    "cancelled": "cancelled",
    "missed": "missed: no cycle ran in this window",
}
WHY_WORDS = {
    "sleep_off": "sleep is off",
    "no_window": "no window is open now",
    "window_over": "its window is over",
    "quiet": "quiet is on",
    "owner_task": "a task you asked for is running",
    "owner_task_recent": "you asked for a task in the last 5 minutes",
    "voice_session": "a voice session is open",
    "model_call": "the local model answered you in the last 2 minutes",
    "audio": "audio is playing or recording",
    "pressure": "your machine is short of memory",
    "writes_paused": "writes are paused (see: nsf regulation)",
    "budget_spent": "its budget is spent",
    "admit_error": "the check could not be made",
    "cycle_open": "a cycle is already open",
    "window_used": "this window already had its cycle",
    "no_cycle": "no cycle is open",
    "slice_running": "a pass is working on it; it applies at the pass's next step, or when the pass ends",
    "cancel_pending": "the cycle is being cancelled, and nothing replaces a cancel",
    "waiting": "it waits for its research tasks to finish",
    "pause_waits": "the cycle is waiting, and the pause applies when it works again",
    "request_changed": "another request was made meanwhile, and that one applies",
}
# The wake report's words in plain words, one set of tables for the terminal and the console's Sleep card alike: the line words (refs.LINES and the reflection's sections), the words a line's `word` holds (why a
# step did nothing, an agenda status, a close reason, VALUE_WORDS), the count keys (refs.COUNT_KEYS), the agenda's
# kinds, the shipped verdicts, policy names and categories, the triggers, and a missing wake report by state
LINE_WORDS = {
    "learned": "learned", "failed": "went wrong", "assumptions": "assumptions that changed",
    "missing": "still missing", "strategies": "research kinds", "deficiency": "weak spot",
    "competence": "how past research turned out, by kind", "calibration": "calibration", "system_settled":
    "outcomes the system settled itself", "tasks": "research tasks", "failures": "failed tasks",
    "refusals": "research refused", "verified_items": "items verified", "model_calls": "model calls",
    "swept": "records expired or consolidated", "duplicates": "duplicate links", "contradictions": "contradictions",
    "growth": "size of what is stored, growth in bytes since the last snapshot", "gate": "research",
    "submitted": "research tasks queued", "rechecked": "re-verifications queued", "harvested":
    "finished tasks taken in", "outcome": "agenda items", "sources": "sources read", "follow_ups":
    "follow-up items written", "guarded": "follow-ups held back by the limit of 2 per item", "known":
    "follow-ups already on the agenda", "not_run": "phase that did not run", "predictions":
    "predictions of new hypotheses", "sentinel": "warnings of the checks", "m1": "self-adjustment", "policies":
    "candidate policies", "no_candidate_supported": "no candidate policy is supported yet", "candidate_supported":
    "candidate policies supported", "own_output": "its own earlier answers recognised", "retention":
    "comparison with the last snapshot", "knowledge_stale": "knowledge gone stale", "knowledge_disputed":
    "knowledge disputed", "snapshot": "day’s snapshot",
}
SKIP_WORDS = {
    "no_worker": "no research worker is running", "unavailable": "a service could not be reached",
    "web_off": "web access is off", "growth_bound": "what is stored grew past its limit since the last snapshot",
    "autonomy_off": "research on its own is not enabled", "allowance_spent": "today’s research allowance is spent",
    "nothing_admitted": "nothing was admitted",
    "cycle_budget_spent": "its budget is spent (the cycle’s, or for learning, tonight’s learning budget)",
    "cap_reached": "today’s research cap is reached", "recheck_off": "re-verification is off",
    "recheck_share": "today’s re-verification share is spent", "forgotten": "you forgot a record it stood on",
    "already_queued": "the same research was already queued", "refused_at_submit": "the research was refused",
    "held_for_reaching": "the rest of today’s research places is kept for subjects nothing is known about yet",
    "gate_closed": "it was not let through (research: the gate step before it did not run; learning: learning no "
    "longer proposes changes)", "not_observed": "measurement is off",
    "not_recorded": "not recorded", "not_measured": "not measured yet", "open": "open",
    "within_bound": "within its limit", "over_bound": "over its limit", "written": "written",
    "refreshed": "refreshed",
}
AGENDA_WORDS = {
    "intent": "about to be queued", "submitted": "being researched", "kept_provisional": "kept (provisional)",
    "disputed": "disputed", "unresolved": "unresolved", "deferred": "deferred to a later cycle",
    "dropped": "not researched",
}
_TASK_STATE_WORDS = {
    "queued": "waiting to start", "discovering": "searching", "reading": "reading", "evaluating": "weighing",
    "synthesizing": "writing up", "acting": "doing what was asked", "completed": "completed",
    "partial": "partly done", "failed": "failed", "cancelled": "cancelled",
}
_FAMILY_WORDS = {
    "reading.next": "next readings", "change.alarm": "change alarms", "epoch.match": "period matches",
    "retest.still_holds": "re-tests that still hold", "hypothesis": "hypotheses",
}
VALUE_WORDS = {
    **_TASK_STATE_WORDS, **_FAMILY_WORDS,
    "quick_lookup": "quick lookup", "deep_research": "deep research", "continuous": "continuous watch",
    "comparative": "comparison", "scientific": "scientific reading", "technical": "technical reading",
    "change_detection": "change watch", "fact_verification": "check a claim", "gap_resolution": "fill a gap",
    "verified": "verified", "superseded": "replaced by a newer version", "prediction_failed": "predictions that failed",
    "sentences_refused": "sentences refused", "changed_nothing": "research that changed nothing",
    "recheck_marked": "marked for a re-check", "open_questions": "open questions",
    "unsettled_past_due": "predictions past their date, not settled", "mode": "research kinds",
    "mode_underperformed": "research kinds that did worse", "hypothesis_open": "hypotheses opened",
    "hypothesis_supported": "hypotheses supported", "hypothesis_refuted": "hypotheses refuted",
    "hypothesis_revised": "hypotheses revised", "hypothesis_abandoned": "hypotheses abandoned",
    "off": "off", "shadow": "watching only", "propose": "proposing", "none": "no evidence yet",
    "unreadable": "the verdicts could not be read", "submit": "submitted", "other": "other",
}
COUNT_WORDS = {
    **_FAMILY_WORDS, **_TASK_STATE_WORDS, **AGENDA_WORDS,
    "measured": "measured", "not_enough": "not enough data yet", "compared": "compared", "tasks": "tasks",
    "items_per_task": "items per task", "calls": "calls", "avg_latency_ms": "average time per call (ms)",
    "expired": "expired", "epochs": "periods expired", "checkpoints_stale": "resume points gone stale",
    "streams_expired": "streams expired", "consolidated": "records consolidated",
    "not_consolidated": "records left unconsolidated", "imagined_expired": "imagined records expired",
    "transcript_lines_repaired": "transcript lines repaired", "claim_links": "conflicting statements",
    "open_hypotheses": "open hypotheses", "contested_knowledge": "contested knowledge", "file_bytes": "bytes stored",
    "rows": "records stored", "growth": "growth in bytes", "page": "web pages", "pdf": "PDF documents",
    "api": "data services", "feed": "feeds", "text": "plain-text documents", "json": "data files",
    "regret": "regret", "reversals": "reversals", "change_rate": "rate of change",
    "registry_integrity": "record integrity", "promoted": "promoted", "reverted": "reverted", "active": "active",
    "deficiencies": "weak spots", "drafted": "drafted", "experimenting": "being tried", "supported": "supported",
    "unsupported": "not supported", "inconclusive": "inconclusive", "approved": "approved", "rejected": "rejected",
    "applied": "applied", "retained": "kept", "rolled_back": "rolled back", "withdrawn": "withdrawn",
    "ended": "ended", "harmful": "harmful", "void": "void", "not_run": "not run yet", "other": "other",
}
KIND_WORDS = {"question": "a question", "recheck": "a re-check", "hypothesis": "a hypothesis"}
VERDICT_WORDS = {
    "supported": "supported", "unsupported": "not supported", "harmful": "harmful", "inconclusive": "inconclusive",
    "void": "void: the test could not count", "not_run": "not run yet",
}
POLICY_NAME_WORDS = {
    "recheck_order": "the order of re-checks", "breadth_floor": "the least breadth of research",
    "stop_rule": "when research stops", "agenda_continuity": "keeping the agenda from night to night",
}
CATEGORY_WORDS = {
    "strategy": "a strategy", "parameter": "a setting", "procedure": "a procedure", "workflow": "a way of working",
    "model_weights": "the model’s weights", "prompt_configuration": "how the model is asked",
    "retrieval_policy": "how records are looked up",
}
TRIGGER_WORDS = {"schedule": "started by the schedule", "manual": "started by you"}
GROUP_WORDS = {  # the report's headings (report.GROUPS, spec v1 L4)
    "reviewed": "What was reviewed:", "changed": "What changed:", "away": "Learned while you were away:",
    "approval": "What needs your approval:",
    "uncertain": "What is still uncertain:",
}
NO_WAKE_WORDS = {
    "open": "It has no wake report yet: the cycle is still open.",
    "cancelled": "It has no wake report: a cancelled cycle writes none.",
    "completed": "It has no wake report: its closing report could not be written.",
    "missed": "It has no wake report: no cycle ran in this window.",
}
SETTING_WORDS = {  # config.ERRORS in plain words
    "unreadable": "the settings could not be read",
    "unknown_version": "the settings have a version this software does not know",
    "unknown_field": "the settings hold a field this software does not know",
    "missing_field": "the settings miss a field",
    "bad_enabled": "on or off is true or false",
    "bad_schedule": "each day's window is HH:MM-HH:MM, or off",
    "bad_time": "a time is a 24-hour HH:MM, like 23:00",
    "empty_window": "a window cannot start and end at the same time",
    "schedule_overlap": "a window that crosses midnight must end before the next day's window starts",
    "bad_timezone": "a time zone is a name like Europe/Berlin, or system",
    "bad_intensity": "the intensity is light, standard or deep",
    "bad_duration": f"the longest cycle is a whole number of minutes from 1 to {config.MAX_DURATION_MINUTES}, or "
    "intensity",
    "bad_money": f"the money cap is a number of dollars from 0 to {config.MAX_MONEY:.0f}, in whole cents",
    "bad_record": "who changed the setting, and when, could not be recorded",
    "bad_config": "the settings are not complete",
}
CLOSE_WORDS = {
    "work_done": "nothing was left to do",
    "window_end": "its window ended",
    "duration_cap": "it reached its longest duration",
    "budget_spent": "its budget was spent",
    "wake": "you woke it",
    "step_failed": "a step failed three times",
    "pause_ended": "it was paused when its window ended",
    "interrupted": "a pass stopped part-way and its window ended",
    "clock_moved": "the clock was set back to before it opened",
    "cancelled": "you cancelled it",
    "missed": "no cycle ran in this window",
}
ZONE_WORDS = {
    window.ZONE_NOT_SET: "Your machine names no time zone, so the window is read in UTC (23:00 means 23:00 UTC). "
    "Name one: nsf sleep config --zone Europe/Berlin",
    window.NO_ZONE_DATABASE: "Your machine has no time-zone database, so the window is read in UTC (23:00 means "
    "23:00 UTC).",
    window.ZONE_UNKNOWN: "The time zone {zone} is not known on your machine, so the window is read in UTC (23:00 "
    "means 23:00 UTC). Name another: nsf sleep config --zone Europe/Berlin",
}
NO_SCHEDULER = (
    "Nothing on your machine starts sleep on its own: the tick timer is not enabled and nsf start is not running. "
    f"Run nsf start, or enable the timer: systemctl enable --now {TIMER}"
)
SCHEDULER_UNKNOWN = (
    "This machine does not let sleep see whether something starts it on its own (it has no systemctl, and its "
    "processes cannot be listed). Check that nsf start is running (ps -ax | grep 'nsf start'), or that a timer runs "
    "nsf sleep tick every 15 minutes."
)
ON_WORDS = words(
    "Sleep is on: inside each window {agent} works through the records already held, within the budget below."
)
OFF_WORDS = "Sleep is off. Turn it on: nsf sleep config --on"


_now = time.time  # the commands' clock (tests set it)


class Refused(Exception):
    """A command that cannot do what was asked: one line on stderr, exit 2."""


# ---- schedulers ---------------------------------------------------------------------------------------------------


def _timer_enabled() -> bool | None:
    """Whether the tick timer is enabled (system or user scope); None where systemctl cannot be run at all."""
    ran = False
    for scope in ([], ["--user"]):
        try:
            done = subprocess.run(
                ["systemctl", *scope, "is-enabled", "--quiet", TIMER],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            continue
        ran = True
        if done.returncode == 0:
            return True
    return False if ran else None


def _commands() -> list[list[str]] | None:
    """Every process's command line, split into its arguments; None where they cannot be listed. Read from /proc;
    on macOS (no /proc) from `ps -axo command`."""
    try:
        pids = [p for p in os.listdir("/proc") if p.isdigit()]
    except OSError:
        pids = []
    if pids:
        out = []
        for pid in pids:
            try:
                argv = Path(f"/proc/{pid}/cmdline").read_bytes().split(b"\0")
            except OSError:
                continue
            out.append([arg.decode("utf-8", "replace") for arg in argv])
        return out
    if sys.platform != "darwin":
        return None
    # Unverified on a Mac so far: `ps -axo command` prints a header, then one process's command line per line, its
    # arguments separated by spaces (an argument holding a space is split too, which finding `nsf start` survives).
    try:
        done = subprocess.run(
            ["ps", "-axo", "command"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return [line.split() for line in done.stdout.splitlines()[1:]]


def _start_running() -> bool | None:
    """Whether an `nsf start` process runs on this machine; None where the processes cannot be listed."""
    commands = _commands()
    if commands is None:
        return None
    for argv in commands:
        for first, second in zip(argv, argv[1:]):
            if second == "start" and (os.path.basename(first) == "nsf" or first == "neuroscifi.cli"):
                return True
    return False


def scheduler_running() -> bool | None:
    """Whether something runs sleep's pass on its own: True (the tick timer enabled, or `nsf start` running), False
    (neither), or None (the machine does not let us tell: neither systemctl nor a list of its processes)."""
    timer = _timer_enabled()
    if timer:
        return True
    started = _start_running()
    if started:
        return True
    return None if timer is None and started is None else False


# ---- words --------------------------------------------------------------------------------------------------------


def _when(instant, tz) -> str:
    return datetime.fromtimestamp(instant, tz).strftime("%a %d %b %H:%M")


def _zone_name(cfg) -> str:
    return "your machine's time zone" if cfg.timezone == window.SYSTEM else cfg.timezone


def _budget_words(budget: dict) -> str:
    money = budget["money"]
    return (
        f"at most {budget['minutes']} minutes of work, {budget['tasks']} research tasks, {budget['requests']} "
        f"requests and {budget['bytes'] // config.MB} MB, no model call and "
        + ("no money" if not money else f"${money:.2f}")
    )


def status(db, now, *, schedulers=None) -> dict:
    """What `nsf sleep status` says: {"lines": [...], and the facts they are made of}."""
    loaded = config.load(db)
    cfg = loaded.config
    tz, warning = window.zone(cfg.timezone)
    lines = [ON_WORDS if cfg.enabled else OFF_WORDS]
    out = {"enabled": cfg.enabled, "problem": loaded.problem, "zone_warning": warning}
    if loaded.damaged:
        lines.append(
            f"The sleep settings could not be read ({loaded.problem}), so sleep is off. Save them again: nsf sleep "
            "config --on"
        )
    budget = config.budget(cfg)
    lines.append(
        f"Intensity {cfg.intensity}: each cycle lasts at most {config.cap_minutes(cfg)} minutes, with "
        + _budget_words(budget)
        + "."
    )
    used = cycle.last_end(db, now)
    now_open = window.open_at(cfg.schedule, tz, now, not_before=used)
    following = window.next_window(cfg.schedule, tz, now, not_before=used)
    if now_open is not None:
        lines.append(f"A window is open now, until {_when(now_open.end, tz)} ({_zone_name(cfg)}).")
    out["open_window"] = None if now_open is None else [now_open.start, now_open.end]
    if following is None:
        lines.append("No window is set on any day: nsf sleep schedule --daily 23:00-06:00")
    else:
        lines.append(
            f"Next window: {_when(following.start, tz)} to {_when(following.end, tz)} ({_zone_name(cfg)})."
        )
    out["next_window"] = None if following is None else [following.start, following.end]
    if warning is not None:
        lines.append(ZONE_WORDS[warning].replace("{zone}", cfg.timezone))
    out["future_rows"] = ahead = cycle.future_rows(db, now)
    if ahead:
        lines.append(
            f"{ahead} cycle record{'s are' if ahead > 1 else ' is'} dated after the time your machine shows now: its "
            "clock was ahead when they were written. They do not hold back the next window."
        )
    open_ = cycle.current(db)
    out["cycle"] = None
    if open_ is None:
        lines.append("No cycle is open.")
    else:
        state = open_["state"]
        out["cycle"] = {k: open_[k] for k in ("id", "state", "phase", "request", "window_end", "trigger")}
        said = f"A cycle is open ({open_['trigger']}): {STATE_WORDS[state]}"
        if state == "yielding" and open_["report"].get("yielding"):
            said += f", because {WHY_WORDS.get(open_['report']['yielding'], open_['report']['yielding'])}"
        if open_["phase"]:
            said += f"; step phase {open_['phase']}"
        lines.append(said + f". It ends by {_when(cycle.ends(open_), tz)} at the latest.")
        if open_["request"]:
            lines.append(f"Your request to {open_['request']} is waiting for the pass that works on it.")
    running = (schedulers or scheduler_running)()
    out["scheduler"] = running
    if running is None:
        lines.append(SCHEDULER_UNKNOWN)
    elif not running:
        lines.append(NO_SCHEDULER)
    out["lines"] = lines
    return out


def _tick_words(result: dict) -> str:
    action = result["action"]
    if action == "off":
        return "Sleep is off: nothing was done."
    if action == "no_window":
        return "No window is open now: nothing was done."
    if action == "refused":
        return f"No cycle was started: {WHY_WORDS.get(result['reason'], result['reason'])}."
    if action == "busy":
        return f"Nothing was done: {WHY_WORDS.get(result.get('reason') or 'slice_running', 'another pass is working on the cycle')}."
    if action == "lost":
        return "The pass stopped: another pass took the cycle over."
    state = result["state"]
    said = f"The cycle is {STATE_WORDS.get(state, state)}"
    if state in cycle.CLOSED:
        said += f": {CLOSE_WORDS.get(result['reason'], result['reason'])}"
    elif result.get("reason") in WHY_WORDS:
        said += f": {WHY_WORDS[result['reason']]}"
    return said + f". Steps this pass: {len(result['steps'])}."


def _history_line(row, tz) -> str:
    when = f"{_when(row['window_start'], tz)} to {_when(row['window_end'], tz)}"
    if row["state"] == "missed":
        return f"{when}: missed (no cycle ran in this window)"
    said = f"{when} ({row['trigger']}): {STATE_WORDS[row['state']]}"
    if row["close_reason"]:
        said += f", {CLOSE_WORDS.get(row['close_reason'], row['close_reason'])}"
    spent = row["spent"]
    if spent:
        said += (
            f"; {round(spent.get('seconds', 0.0) / 60.0, 1)} minutes of work, {spent.get('tasks', 0)} research "
            "tasks"
        )
    return said


# ---- commands -----------------------------------------------------------------------------------------------------


def _span(text):
    """ "HH:MM-HH:MM" -> [start, end]; "off" -> None."""
    if text == "off":
        return None
    start, sep, end = text.partition("-")
    if not sep:
        raise Refused(f"A window is HH:MM-HH:MM or off, not {text!r}.")
    return [start, end]


def _cmd_status(db, args, now):
    out = status(db, now)
    return out, out["lines"]


def _terminal():
    """Whether somebody can answer a question here: both stdin and stdout are a terminal (OPS-31)."""
    return sys.stdin.isatty() and sys.stdout.isatty()


def _ask_now(cfg, budget):
    print(f"A cycle started now lasts at most {config.cap_minutes(cfg)} minutes, with {_budget_words(budget)}.")
    print(approvals.terminal_option(START_TYPE))
    try:
        return input("Start it now? [y/N/skip] ")
    except EOFError:
        return ""


def _cmd_now(db, args, now):
    cfg = config.load(db).config
    budget = config.budget(cfg)
    standing = approvals.skipped(db, START_TYPE) is not None   # the owner's standing choice: no question (approvals)
    if not args.yes and args.json and not standing:  # a question would break the JSON: scripts say --yes
        raise Refused("Starting a cycle asks first, and --json prints only JSON: add --yes to start it.")
    if not args.yes and not standing and not _terminal():     # OPS-31: never wait at a question nobody sees
        raise Refused("Starting a cycle asks first, and nobody can answer here: run it at a terminal, or add --yes "
                      "to start it.")
    how = None
    if not args.yes:
        try:
            how, answer = approvals.at_terminal(db, START_TYPE, now, lambda: _ask_now(cfg, budget))
        except KeyboardInterrupt:
            raise Refused("Stopped. Nothing was started.", 130) from None
        if how == "asked" and answer.strip().lower() not in ("y", "yes"):
            raise Refused("Nothing was started.")
    opened = cycle.start_now(db, now, by=BY)
    if opened["action"] != "opened":
        raise Refused(_because("No cycle was started", opened["reason"]))
    result = cycle.advance(db, now)
    if how != "standing":
        return {"opened": opened["cycle"], "pass": result}, ["A cycle was started.", _tick_words(result)]
    return {"opened": opened["cycle"], "pass": result, "allowed": approvals.ALLOWED}, \
        ["A cycle was started.", f"Not asked: {approvals.allowed_note(START_TYPE)}.", _tick_words(result)]


def _request(word):
    def command(db, args, now):
        out = cycle.request(db, now, word, by=BY)
        if out["cycle"] is None:
            raise Refused("No cycle is open.")
        if out["reason"] == "cancel_pending":
            raise Refused(_because(f"Your request to {word} was not recorded", "cancel_pending"))
        lines = []
        if word == "wake" and out["applied"]:
            out["pass"] = cycle.advance(db, now)
            lines.append(_tick_words(out["pass"]))
        elif out["applied"]:
            lines.append(f"The cycle is {STATE_WORDS.get(out['state'], out['state'])}.")
        else:
            why = out["reason"] or "slice_running"
            lines.append(
                f"Your request to {word} is recorded; it applies when it can: {WHY_WORDS.get(why, why)}."
            )
        return out, lines

    return command


def _because(said: str, word: str) -> str:
    """A refusal: the plain sentence, then the fixed word in parentheses (for scripts)."""
    return f"{said}: {WHY_WORDS.get(word, SETTING_WORDS.get(word, 'it was refused'))} ({word})."


def _rest_pass(db, clock) -> dict:
    """Rest's tick after Sleep's own pass (rest/run.py), on a clock that runs on: that pass may have taken minutes, and the
    person may have come back in them. Its failure is a word; the sleep pass is done by then."""
    from ..resources import policy
    from ..rest import work
    from ..rest.run import tick
    from ..webcortex import services

    try:
        holder = services.holder_id()
        return tick(db, policy.db_file(db), holder=holder, clock=clock, once=True,
                    work=work.period(holder, clock))
    except Exception as exc:  # noqa: BLE001 - reported in the pass's result
        if db.in_transaction:
            db.rollback()
        return {"action": "failed", "reason": type(exc).__name__}


def _cmd_tick(db, args, now):
    result = cycle.advance(db, now)
    lines = [_tick_words(result)]
    rested = _rest_pass(db, _now)
    if rested["action"] != "off":
        result = result | {"rest": rested}
        lines.append(f"Rest: {rested['action']}" + (f" ({rested['reason']})" if rested.get("reason") else "") + ".")
    return result, lines


def _settings_lines(loaded) -> list[str]:
    cfg = loaded.config
    rows = config.schedule_to_json(cfg.schedule)
    days = ", ".join(
        f"{day} {'none' if span is None else span[0] + '-' + span[1]}" for day, span in rows.items()
    )
    return [
        "Sleep is on." if cfg.enabled else "Sleep is off.",
        f"Windows ({_zone_name(cfg)}): {days}.",
        f"Intensity {cfg.intensity}; longest cycle {config.cap_minutes(cfg)} minutes; money cap ${cfg.money_cap:.2f}.",
    ]


def _save(db, cfg, now):
    out = cycle.save_settings(db, cfg, now, by=BY)
    lines = _settings_lines(out["loaded"])
    if out["cancel"] is not None:
        lines.append(f"The open cycle is {STATE_WORDS.get(out['cancel']['state'], out['cancel']['state'])}.")
    return {"settings": json.loads(config.dump(out["loaded"].config)), "cancel": out["cancel"]}, lines


def _cmd_config(db, args, now):
    loaded = config.load(db)
    cfg = loaded.config
    changes = {}
    if args.on is not None:
        changes["enabled"] = args.on
    if args.intensity is not None:
        changes["intensity"] = args.intensity
    if args.zone is not None:
        changes["timezone"] = args.zone
    if args.duration is not None:
        if args.duration == "intensity":
            changes["duration_minutes"] = None
        else:
            try:
                changes["duration_minutes"] = int(args.duration)
            except ValueError:
                raise Refused("--duration is a whole number of minutes, or `intensity`.") from None
    if args.money is not None:
        changes["money_cap"] = args.money
    if not changes:
        share, line = _reserve(db)
        return ({"settings": json.loads(config.dump(cfg)), "problem": loaded.problem, "sleep_reserve": share},
                _settings_lines(loaded) + [line])
    try:
        new = config.SleepConfig(**{**_fields(cfg), **changes})
    except ValidationError as error:
        raise Refused(_because("The setting is refused", str(error))) from None
    if args.zone is not None and args.zone != window.SYSTEM:
        _, warning = window.zone(args.zone)
        if warning == window.NO_ZONE_DATABASE:  # a zone this machine cannot use is refused, never read as UTC
            raise Refused(
                f"Your machine has no time-zone database, so the time zone {args.zone} cannot be used and was not "
                f"saved. Use --zone system ({warning})."
            )
        if warning is not None:
            raise Refused(
                f"The time zone {args.zone} is not known on your machine, so it was not saved. Name another, like "
                f"Europe/Berlin, or system ({warning})."
            )
    return _save(db, new, now)


def _reserve(db) -> tuple[float | None, str]:
    """The research setting sleep_reserve (RECURSIVE R1-C), shown beside sleep's own settings: (share, line)."""
    from ..webcortex import state as web_state
    try:
        share = float(web_state.get_config(db).sleep_reserve)
    except Exception:  # noqa: BLE001 - a research setting that cannot be read is said so, never guessed
        return None, "Places kept for the sleep window: cannot be read."
    if not share > 0:
        return 0.0, ("Places kept for the sleep window: none. Keep a share of the day's research for it: "
                     "nsf web config --set sleep_reserve=0.25")
    return share, (f"Places kept for the sleep window: {share:.0%} of the day's research tasks, while sleep has "
                   "something to look into (nsf web config --set sleep_reserve=0 to keep none).")


def _fields(cfg) -> dict:
    return {
        "enabled": cfg.enabled,
        "schedule": cfg.schedule,
        "timezone": cfg.timezone,
        "intensity": cfg.intensity,
        "duration_minutes": cfg.duration_minutes,
        "money_cap": cfg.money_cap,
    }


def _cmd_schedule(db, args, now):
    loaded = config.load(db)
    cfg = loaded.config
    if args.daily is None and not args.day:
        return {"schedule": config.schedule_to_json(cfg.schedule)}, _settings_lines(loaded)[1:2]
    rows = config.schedule_to_json(cfg.schedule)
    if args.daily is not None:
        rows = {day: _span(args.daily) for day in window.DAYS}
    for item in args.day or ():
        day, sep, text = item.partition("=")
        if not sep or day not in window.DAYS:
            raise Refused(f"--day is DAY=HH:MM-HH:MM or DAY=off with DAY one of {', '.join(window.DAYS)}.")
        rows[day] = _span(text)
    try:
        new = config.SleepConfig(**{**_fields(cfg), "schedule": config.schedule_from_json(rows)})
    except ValidationError as error:
        raise Refused(_because("The schedule is refused", str(error))) from None
    return _save(db, new, now)


def _cmd_history(db, args, now):
    cfg = config.load(db).config
    tz, _ = window.zone(cfg.timezone)
    rows = cycle.history(db, args.limit)
    lines = [_history_line(row, tz) for row in rows] or ["No cycle has run yet."]
    return {"cycles": rows}, lines


def _said_word(word) -> str:
    for table in (SKIP_WORDS, AGENDA_WORDS, CLOSE_WORDS, VALUE_WORDS):
        if word in table:
            return table[word]
    return word


def _line_words(entry) -> str:
    said = f"{entry['phase']}: {LINE_WORDS.get(entry['line'], entry['line'])} {entry['n']}"
    word = entry.get("word")
    if word:
        said += f" ({_said_word(word)})"
    if entry.get("counts"):
        said += "; " + ", ".join(f"{COUNT_WORDS.get(k, k)} {v}" for k, v in sorted(entry["counts"].items()))
    if entry.get("refs"):
        said += "; " + " ".join(entry["refs"])
    return said


def grouped(groups) -> list[str]:
    """The report's groups (report.groups) as lines: each heading, then its lines in plain words."""
    out = []
    for group in groups:
        out.append(GROUP_WORDS[group["group"]])
        out += [entry["said"] if "said" in entry else _line_words(entry) for entry in group["lines"]]
    return out


def _cmd_report(db, args, now):
    from . import report

    found = report.of(db, args.cycle) if args.cycle else report.last(db)
    if found is None:
        if args.cycle:
            raise Refused(f"No cycle has the id {args.cycle}.")
        return {"report": None, "policies": report.policies()}, ["No cycle has closed yet."]
    tz, _ = window.zone(config.load(db).config.timezone)
    lines = [f"Cycle {found['cycle']} ({found['trigger']}), opened {_when(found['opened_at'], tz)}: "
             f"{STATE_WORDS.get(found['state'], found['state'])}"
             + (f", {CLOSE_WORDS.get(found['close_reason'], found['close_reason'])}." if found["close_reason"]
                else ".")]
    wake = found["wake"]
    if wake is None:  # by the cycle's state (S1C_REVIEW L4)
        lines.append(NO_WAKE_WORDS.get(found["state"], NO_WAKE_WORDS["open"]))
    lines += grouped(found["groups"])  # under the four headings (spec v1 L4)
    return {"report": found, "policies": report.policies()}, lines


def _cmd_agenda(db, args, now):
    from . import agenda

    if args.status is not None and args.status not in agenda.STATUSES:
        raise Refused(f"--status is one of {', '.join(agenda.STATUSES)}.")
    items = agenda.listing(db, status=args.status, limit=args.limit)
    counts = agenda.counts(db)
    lines = ["Agenda: " + ", ".join(f"{AGENDA_WORDS[s]} {counts[s]}" for s in agenda.STATUSES if counts[s])
             if any(counts.values()) else "The agenda is empty."]
    for item in items:
        said = f"{item['id']} {item['kind']} on {item['ref']}: {AGENDA_WORDS[item['status']]}, tried {item['attempts']}"
        if item["task"]:
            said += f", {item['task']}"
        if item["parent"]:
            said += f", follows {item['parent']}"
        lines.append(said)
    return {"counts": counts, "items": items}, lines


def _handler(command):
    def run(args):
        try:
            db = store.open_existing(store.resolve_db(args), graph_migration=False)
        except InstanceError as error:
            print(f"nsf sleep: {error}", file=sys.stderr)
            return 2
        try:
            out, lines = command(db, args, _now())
        except Refused as refused:
            print(f"nsf sleep {args.sleep_command}: {refused.args[0] if refused.args else refused}", file=sys.stderr)
            return refused.args[1] if len(refused.args) > 1 else 2
        finally:
            db.close()
        if args.json:
            print(json.dumps(out, indent=2, sort_keys=True, allow_nan=False))
        else:
            print("\n".join(lines))
        return 0

    return run


def register(sub):
    p = sub.add_parser(
        "sleep",
        help="sleep: work through the records inside a nightly window, within fixed budgets (on for new installations)",
    )
    ssub = p.add_subparsers(dest="sleep_command", required=True, metavar="COMMAND")

    def command(name, help_text, handler):
        q = ssub.add_parser(name, help=help_text, description=help_text[:1].upper() + help_text[1:] + ".")
        store.add_db_argument(q)
        q.add_argument("--json", action="store_true", help="print one JSON object instead of plain words")
        q.set_defaults(handler=_handler(handler))
        return q

    command("status", "on or off, the next window, the open cycle, and what needs your attention", _cmd_status)
    q = command("now", "start a cycle now (it states the budget and asks first)", _cmd_now)
    q.add_argument("--yes", action="store_true", help="start without asking (for scripts)")
    command("wake", "end the open cycle now: it closes", _request("wake"))
    command("pause", "pause the open cycle", _request("pause"))
    command("resume", "let a paused cycle go on", _request("resume"))
    command("cancel", "stop the open cycle at once: its research tasks are cancelled", _request("cancel"))
    command("tick", "one pass: start, continue or close a cycle (nsf start runs it every 15 minutes)", _cmd_tick)
    q = command("schedule", "show or set the windows", _cmd_schedule)
    q.add_argument("--daily", metavar="HH:MM-HH:MM", help="the same window every day, e.g. 23:00-06:00")
    q.add_argument("--day", action="append", metavar="DAY=HH:MM-HH:MM|off",
                   help="one day's window (mon to sun), or off for none that day (repeatable)")
    q = command("config", "show or set the other sleep settings", _cmd_config)
    switch = q.add_mutually_exclusive_group()
    switch.add_argument("--on", dest="on", action="store_const", const=True, default=None, help="turn sleep on")
    switch.add_argument("--off", dest="on", action="store_const", const=False,
                        help="turn sleep off (an open cycle is cancelled)")
    q.add_argument("--intensity", choices=config.INTENSITIES, help="light, standard (default) or deep")
    q.add_argument("--zone", metavar="ZONE", help="the time zone of the windows, e.g. Europe/Berlin, or system")
    q.add_argument("--duration", metavar="MINUTES", help="the longest cycle in minutes, or `intensity` (default)")
    q.add_argument("--money", type=float, metavar="DOLLARS", help="the money cap of the deep intensity")
    q = command("history", "the cycles, newest first, missed windows included", _cmd_history)
    q.add_argument("--limit", type=int, default=20, metavar="N", help="at most N cycles (default 20)")
    q = command("report", "the wake report of the last cycle that closed, or of one cycle", _cmd_report)
    q.add_argument("--cycle", metavar="ID", help="the cycle's id (slc_...); default: the last one that closed")
    q = command("agenda", "the research agenda: its items and their outcomes, newest first", _cmd_agenda)
    q.add_argument("--status", metavar="STATUS", help="only the items of one status")
    q.add_argument("--limit", type=int, default=50, metavar="N", help="at most N items (default 50)")
