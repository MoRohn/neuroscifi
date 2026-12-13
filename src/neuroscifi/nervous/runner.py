"""The worker side of an action task: claim, run the loop, settle (NERVOUS SPEC section 10.3, AMENDMENTS D3, E2).

`run(db, task_id, services, *, resume=False, gateway=None, factories=None, policy=None)` is what the orchestrator's
dispatch calls for a `mode = 'act'` task (lane N6). It returns the task's row (`state.task`) when it ends.

1. Claim, with the fencing of `orchestrator._claim` (no admission, no autonomous check: an action's origin is never
   autonomous): a finished task is left as it is (a `failed` action is never queued or run again, D3); a lease held by
   another worker that has not expired is a Conflict; then `lease_holder`, `lease_expires_at` (now + LEASE_SECONDS),
   `executed_on`, `started_at` and status `acting`, and the event `started` or `resumed` `{"holder", "phase", "step"}`.
   Before the loop: an origin outside the grant origins or a family task ends `refused` (`origin_not_granted`);
   settings `daily_tasks` reached (action tasks started this UTC day) ends `failed` (`budget_day`), not held, because
   an action asked for today should not run tomorrow unannounced; `halted` ends `cancelled`; unreadable settings end
   `failed`; no grant that the objective can mean ends `refused` (`no_grant`, with the one question of SPEC 6.5 when
   the limit of open action questions allows one).
2. The loop (`loop.Loop`), with the environment of the chosen grant (`places.environment`), its available providers,
   the objective's ceiling as intake stored it (the checkpoint's `ceiling` and `ceiling_reason`; absent: `observe`
   and `cue`, so nothing beyond looking is allowed) and the default policy. A phone grant that names no serial gets
   the practice phone's loopback serial and adb while it runs (levels/mobile.py practice_phone; N17 D2). Every write of the loop
   renews the lease through `state.update_task(..., holder=...)` in the same transaction (E2); a lost lease stops it
   with nothing more written.
3. Settle: the episode is finished by the loop; the report (`report.build`) is written to `result`, the status from
   `TASK_STATUS_OF` (`exhausted` with no goal predicate passed is `failed`), `error` `"<outcome>: <reason>"` when the
   task did not complete for a reason (a refused task: `"refused: <refusal>"`), `finished_at` set and the lease cleared,
   the terminal event `completed`/`partial`/`failed`/`cancelled` `{"outcome", "episode", "reason"}` logged and the
   state version bumped. Providers are closed and the task's browser sessions with them. Neither
   `record_mode_outcome` nor `autonomy.settle` is called. Under the owner's quiet the task keeps `acting` with its
   lease released, to be claimed again.
"""

from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os

from ..instance import store
from ..instance.errors import Conflict, ValidationError
from ..webcortex import state
from . import authority, config, loop, places, report, vocab

LEASE_SECONDS = loop.LEASE_SECONDS
TERMINAL = ("completed", "partial", "failed", "cancelled")
END_EVENTS = {"completed": "completed", "partial": "partial", "failed": "failed", "cancelled": "cancelled"}


def executed_on() -> dict:
    """Where the task runs (as orchestrator.executed_on: a digest of the host name, the processor count, the load)."""
    try:
        load = [round(x, 2) for x in os.getloadavg()]
    except OSError:
        load = None
    return {"host": hashlib.sha256(os.uname().nodename.encode()).hexdigest()[:12], "cpus": os.cpu_count(),
            "load": load}


def _day_start(now: float) -> float:
    day = datetime.fromtimestamp(now, timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    return day.timestamp()


def _claim(db, task_id, services, *, resume: bool):
    """The task after its lease was taken, or None when it is finished; (task, word) when it must end before the
    loop."""
    now = float(services.clock())
    with store.write(db):
        task = state.task(db, task_id)
        if task["mode"] != "act":
            raise ValidationError(f"task {task_id} is not an action task")
        if task["status"] in TERMINAL:
            return None
        holder = task["lease_holder"]
        if holder and holder != services.holder and (task["lease_expires_at"] or 0) > now:
            raise Conflict(f"Action task {task_id} is being run by another worker")
        checkpoint = task["checkpoint"] or {}
        state.update_task(db, task_id, now, status="acting", lease_holder=services.holder,
                          lease_expires_at=now + LEASE_SECONDS, executed_on=executed_on(),
                          started_at=task["started_at"] or now)
        state.log_event(db, task_id, "resumed" if resume else "started",
                        {"holder": services.holder.split(":")[0], "phase": checkpoint.get("phase"),
                         "step": checkpoint.get("step")}, now)
        word = None
        loaded = config.load(db)
        if task.get("family") is not None or task.get("origin") not in vocab.GRANT_ORIGINS \
                or task.get("origin") not in loaded.config.origins:
            word = "origin_not_granted"
        elif loaded.config.halted:
            word = "halted"
        elif loaded.problem is not None:
            word = "settings_unreadable"
        elif not task["started_at"] and db.execute(
                "SELECT count(*) FROM web_tasks WHERE mode='act' AND id<>? AND started_at>=?",
                (task_id, _day_start(now))).fetchone()[0] >= loaded.config.daily_tasks:
            word = "budget_day"
    return state.task(db, task_id), word


def _ceiling(task) -> tuple[str, str]:
    """The objective's ceiling as intake stored it: the checkpoint's `ceiling` and `ceiling_reason` (lane N6; the loop
    keeps them in every checkpoint it writes); absent, `observe` and `cue`."""
    held = task.get("checkpoint") or {}
    if held.get("ceiling") not in vocab.RISK_CLASSES:
        return "observe", "cue"
    reason = held.get("ceiling_reason")
    return held["ceiling"], reason if reason in vocab.CEILING_REASONS else "cue"


def _overlaps(a, b) -> bool:
    if not a or not b:
        return False
    a, b = os.path.realpath(a), os.path.realpath(b)
    return a == b or a.startswith(b.rstrip("/") + "/") or b.startswith(a.rstrip("/") + "/")


def _hold_place(db, task, services, env, now: float) -> str | None:
    """Before any provider is made (O7): the word that stops the task (halted, cancelled, the grant no longer live,
    `place_busy` when another action task holds the same grant or a folder inside or around this one, O6, its lease
    expired or not), or None
    with the place written into the checkpoint (`grant`, `root`) in the same transaction as the check."""
    task_id = task["id"]
    with store.write(db):
        if config.load(db).config.halted:
            return "halted"
        if db.execute("SELECT cancel_requested FROM web_tasks WHERE id=?", (task_id,)).fetchone()[0]:
            return "cancelled"
        if not any(g.id == env.grant_id and g.live(now) for g in authority.load(db)):
            return "grant_revoked"
        # an acting task whose lease expired still holds its place until the scheduler has resolved it (its claim
        # ends it or runs it on): it may have died mid-operation, and its place may be half changed (N5b, B8a)
        for other_id, held in db.execute(
                "SELECT id, checkpoint FROM web_tasks WHERE mode='act' AND status='acting' AND id<>? "
                "AND lease_holder IS NOT NULL", (task_id,)):
            other = json.loads(held) if held else {}
            if other.get("grant") == env.grant_id or _overlaps(other.get("root"), env.root):
                return "place_busy"
        checkpoint = dict(task.get("checkpoint") or {}, grant=env.grant_id, root=env.root)
        try:
            state.update_task(db, task_id, now, holder=services.holder, checkpoint=checkpoint)
        except state.LostLease:
            return "lost_lease"
    return None


def settle(db, task, services, result: loop.Result) -> dict:
    """Write the task's end (see the module docstring); the task's row after."""
    now = float(services.clock())
    task_id = task["id"]
    if result.lost:
        return state.task(db, task_id)
    if result.paused:
        with store.write(db):
            try:
                state.update_task(db, task_id, now, holder=services.holder, lease_holder=None, lease_expires_at=None)
            except state.LostLease:
                pass
        return state.task(db, task_id)
    status = vocab.TASK_STATUS_OF[result.outcome]
    if result.outcome == "exhausted" and not result.goal_passed:
        status = "failed"
    rep = report.build(objective=task["objective"], outcome=result.outcome, channel=result.channel,
                       episode=result.episode, steps=result.steps, levels=result.levels, reason=result.reason,
                       performed=result.performed, undo=result.undo, checked=result.checked,
                       unchecked=result.unchecked, not_checked=result.not_checked, not_found=result.not_found,
                       place=result.place, other_changes=result.other_changes,
                       place_unchecked=result.place_unchecked,
                       reflex=result.skill is not None, skill=result.skill)
    error = None if status == "completed" or result.reason is None else f"{result.outcome}: {result.reason}"
    usage = {"usage": result.usage} if result.usage is not None else {}
    with store.write(db):
        try:
            state.update_task(db, task_id, now, holder=services.holder, status=status, result=rep, finished_at=now,
                              lease_holder=None, lease_expires_at=None, error=error, stage=None, **usage)
        except state.LostLease:
            return state.task(db, task_id)
        state.log_event(db, task_id, END_EVENTS[status], {"outcome": result.outcome, "episode": result.episode,
                                                          "reason": result.reason}, now)
        store.bump_state_version(db)
    return state.task(db, task_id)


def run(db, task_id, services, *, resume: bool = False, gateway=None, factories=None, policy=None) -> dict:
    """Claim, loop, settle one action task (see the module docstring). `gateway` and `factories` stand in for the
    answer model and the level providers in tests; `policy` is the evaluator's (products pass none: the default)."""
    claimed = _claim(db, task_id, services, resume=resume)
    if claimed is None:
        return state.task(db, task_id)
    task, word = claimed
    if word is not None:
        outcome = "cancelled" if word == "halted" else "refused" if word == "origin_not_granted" else "failed"
        return settle(db, task, services, loop.Result(outcome, reason=word))
    clock = services.clock
    cfg = config.load(db).config
    now = float(clock())
    grant, refusal, meant = loop.route(db, task, now)
    if grant is None:                       # ruling R-14: more than one place meant is the one question, never a guess
        pending = loop.question(db, task_id, task["objective"], loop.WHICH_PLACE if meant else loop.QUESTION, now,
                                verb="act", target="; ".join(meant) if meant else task["objective"], reason=refusal)
        return settle(db, task, services, loop.Result("refused", reason=refusal, question=pending))
    env = places.environment(grant, services.db_path)
    word = _hold_place(db, task, services, env, now)
    if word == "lost_lease":
        return state.task(db, task_id)
    if word is not None:
        return settle(db, task, services, loop.Result("cancelled" if word in ("halted", "cancelled") else "failed",
                                                      reason=word))
    task = state.task(db, task_id)
    secrets = loop.secret_values(db)
    granted = {name: secrets[name] for name in grant.secrets if name in secrets}     # O4: the grant's alone
    current: list = []
    context = loop.provider_context(services.db_path, task_id, granted, clock,
                                    lambda: bool(current) and current[0].stop_word(performing=True) is not None)
    context["decided"] = True               # O7: the checks above passed before any provider is made or asked
    # B2: what the vision level reads: the individual's vision endpoint (built from db), and on a phone the phone
    # level's own screen capture (the web page's screenshot is the structure_web session's; never a desktop capture)
    context["db"] = db
    if env.kind == "mobile":
        context["screencap"] = lambda e: next(p for p in providers.values() if hasattr(p, "capture")
                                              and p.level != "vision").capture(e)
        # D2: a grant naming no phone uses the practice phone while it runs (its loopback serial and adb); given
        # factories stand in for the real levels, which then never read a phone of this machine
        if not (env.detail or {}).get("serial") and factories is None:
            from .levels import mobile
            context.update(mobile.practice_phone(context)[0])
    skipped: dict = {}
    providers = loop.providers_for(env, context, factories, skipped)
    try:
        ceiling, ceiling_reason = _ceiling(task)
        setup = loop.Setup(db, services.db_path, task, env, providers,
                           gateway if gateway is not None else loop.gateway_for(db, services.db_path, task_id),
                           clock, services.holder, cfg, ceiling, ceiling_reason,
                           policy if policy is not None else loop.DEFAULT_POLICY, secrets=secrets, skipped=skipped)
        current.append(loop.Loop(setup))
        result = current[0].run(resume=resume)
    finally:
        loop.close(providers, env, task_id)
    if result.outcome is None and not (result.lost or result.paused):
        result = loop.Result("failed", reason="environment_lost")
    return settle(db, task, services, result)


__all__ = ["END_EVENTS", "LEASE_SECONDS", "TERMINAL", "executed_on", "run", "settle"]
