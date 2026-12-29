"""The one learning process above growth's stores: Rest, Sleep and ordinary use all go through it. It writes no table
itself (each store has its one writer), runs nothing by itself and calls no model.

- `notice`: a need becomes an opportunity, or evidence of the one that already stands for it, whoever found it.
- `queue_next` / `queue_step`: the next step of an opportunity, at most one unfinished at a time.
- `perform`: one step, once: take, ask the records about an intent left without an effect, check again, write the
  intent, do the work outside any transaction, complete. `take`, `recheck` and `complete` are its parts.
- `foresee_step`, `foresee_need`, `request_seen`, `settle`, `answer_retention`: what is expected is written before it
  can be known, and answered once. What was not observed is `unknown`, a choice that never ran `expired`, a window
  observed to its end `miss`; none of them is `failed`.
- `close`, `sweep`, `recover`: what rests on something forgotten, undone or no longer permitted stops, and its
  unfinished steps go. A closed opportunity is never opened again; only evidence not seen before makes a new one.

An atomic, composite or upgrade opportunity moves as its steps complete: `plan` -> planned, `induce` or `compose` ->
building, the first `trial` -> testing, `gate` -> gated and active, rejected or inactive. The steps of the other kinds
move nothing: the caller queues them (`queue_step`) and closes the opportunity.
"""
from __future__ import annotations

from collections import namedtuple
import json

from ..instance import learning_gate
from ..instance.errors import Conflict, LostLease, NotFound, ValidationError
from . import forecasts, methods, queue, store, vocab

Clock = namedtuple("Clock", "now mono boot")
Noticed = namedtuple("Noticed", "id how")            # how: new | merged | held | suppressed | gone (id is then "")
# What a planning step decided. `forecast`: probability, inputs, version, expires_at (and without) of the choice. `methods`: the
# versions in force that chose the need and the step, {"<stage>_<slot>": "method:<id>"}; the skill built is linked to them.
Plan = namedtuple("Plan", "chosen alternatives contract expires_at forecast methods parents predicted",
                  defaults=({}, [], {}))
# What a step's work found. `plan` is a plan step's; `why` a fixed word, for a step that failed.
Result = namedtuple("Result", "effect state why cost plan", defaults=(None, "done", "", None, None))

ACQUIRED = ("atomic", "composite", "upgrade")
BUILDS = {"induce": "induce", "adapt": "induce", "compose": "compose"}           # way -> the step that builds it
# A way that builds nothing closes the opportunity: (state, reason).
_ENDS = {"reuse": ("rejected", "covered"), "none": ("rejected", "no_transfer"),
         "primitive": ("inactive", "missing_primitive")}
# Why a proposal stays as it is, unused: what is there cannot support a promotion. It did not fail.
UNSUPPORTED = ("replay_only", "insufficient")
_LIVE = (*vocab.UNDECIDED_STATES, "active", "retained")


class Stopped(Exception):
    """Raised by a step's work that has to give way: the step goes back to the queue with its intent."""

    def __init__(self, why: str, not_before: float | None = None):
        super().__init__(why)
        self.why, self.not_before = why, not_before


def _marks(values) -> str:
    return ", ".join("?" * len(values))


def _opportunity(db, opportunity_id: str) -> dict:
    held = store.get(db, opportunity_id)
    if held is None:
        raise NotFound("no such opportunity")
    return held


def _skill(db, ref: str) -> dict | None:
    """The skill an id or a "skill:<id>" names, while it is held with its body."""
    cursor = db.execute("SELECT * FROM nervous_skills WHERE id=? AND body IS NOT NULL", (ref.removeprefix("skill:"),))
    row = cursor.fetchone()
    if row is None:
        return None
    found = dict(zip([c[0] for c in cursor.description], row))
    return dict(found, body=json.loads(found["body"]))


def _held(db, kind: str, ref: str) -> bool:
    return _skill(db, ref) is not None if kind == "skill" else store._names(db, kind, ref)


# ---- one need, one opportunity -----------------------------------------------------------------------------------------

def notice(db, *, kind: str, source: str, environment: str, env_class: str, effect_class: str, shape: dict, evidence,
           now: float, components=(), project: str | None = None, parent: str | None = None, depth: int = 0,
           counts: dict | None = None, again: bool = False) -> Noticed:
    """What Rest, Sleep or ordinary use found. The same kind, place, effect and component lineages (`components`:
    skill ids, any version) are the same need: an open opportunity gains the evidence it lacks. `suppressed`: closed
    before, and every reference was seen then (with `counts`: and was counted alike). `held`: another change of method
    is open. `gone`: the evidence, or a component, is no longer held; what was forgotten starts nothing. `again`:
    store.note's."""
    evidence = list(dict.fromkeys((k, str(r)) for k, r in evidence))
    for ref_kind, _ref in evidence:
        store.word(ref_kind, vocab.REF_KINDS, "a kind")
    with store.transaction(db):
        given, evidence = evidence, [e for e in evidence if _held(db, *e)]
        parts = [_skill(db, c) for c in components]
        if (given and not evidence) or None in parts:
            return Noticed("", "gone")
        lineages = sorted({p["lineage"] for p in parts})
        noted = store.note(db, kind=kind, source=source, environment=environment, env_class=env_class,
                           effect_class=effect_class, shape=shape, evidence=evidence, now=now, lineages=lineages,
                           project=project, parent=parent, depth=depth, counts=counts, again=again)
        if not noted.new:
            held = store.get(db, noted.id)
            same = held["digest"] == store.digest_of(db, kind, environment, env_class, effect_class, lineages,
                                                     store.project_of(db, evidence, project))
            return Noticed(noted.id, "suppressed" if held["state"] in vocab.CLOSED_STATES else
                           "merged" if same else "held")
        for part in parts:
            store.add_ref(db, "opportunity", noted.id, "component", "skill", part["id"])
        return Noticed(noted.id, "new")


# ---- what an opportunity rests on ---------------------------------------------------------------------------------------

def standing(db, opportunity: dict, now: float) -> str:
    """'' while what the opportunity rests on stands, else why not: `forgotten` (no evidence is left, or a skill it
    names lost its body), `undone` (the owner took one of those skills back), `revoked` (no live grant for the kind of
    place; a change of method needs none)."""
    refs = store.refs(db, "opportunity", opportunity["id"])
    named = {r for role, kind, r in refs if kind == "skill" and role in ("subject", "component")}
    named |= {r for r in (*opportunity["parents"], opportunity["decided_by"]) if r.startswith("skill:")}
    skills = [_skill(db, r) for r in named]
    if None in skills or not any(role == "evidence" and _held(db, kind, r) for role, kind, r in refs):
        return "forgotten"
    if any(learning_gate.tier(db, learning_gate.skill_change(db, s)).reason == "undone" and not learning_gate.spared(db, s)
           for s in skills):
        return "undone"
    if opportunity["kind"] != "method" and db.execute(
            "SELECT 1 FROM nervous_grants WHERE environment=? AND device='home' AND revoked_at IS NULL "
            "AND (expires_at IS NULL OR expires_at>?)", (opportunity["environment"], now)).fetchone() is None:
        return "revoked"
    return ""


def _stale(db, opportunity: dict) -> bool:
    """Whether a version the plan rests on left use with no active version of the same body in its place."""
    return any(db.execute("SELECT 1 FROM nervous_skills s JOIN nervous_skills p ON p.lineage=s.lineage "
                          "AND p.body_digest=s.body_digest WHERE p.id=? AND s.state='active'",
                          (r.removeprefix("skill:"),)).fetchone() is None
               for r in opportunity["parents"] if r.startswith("skill:"))


def close(db, opportunity_id: str, state: str, reason: str, now: float) -> bool:
    """End an opportunity as `rejected`, `inactive`, `expired`, `lapsed` or `withdrawn` (a retained one lapses), with
    `reason`, a fixed word, when it was not decided. Its unfinished steps go, so their holders write nothing more. A
    withdrawn one's open forecasts are answered `unknown`; otherwise only its choices of steps are. False when it was
    closed already."""
    with store.transaction(db):
        held = _opportunity(db, opportunity_id)
        if held["state"] not in _LIVE:
            return False
        if held["state"] in vocab.UNDECIDED_STATES and not held["decision"]:
            store.decide(db, opportunity_id, state, reason, now)
        _end_forecasts(db, opportunity_id, now, every=state == "withdrawn")
        store.advance(db, opportunity_id, held["state"],
                      "lapsed" if held["state"] == "retained" and state == "withdrawn" else state, now)
        if _unfinished(db, opportunity_id):
            queue.drop_unfinished(db, opportunity_id)
    return True


def sweep(db, now: float) -> dict:
    """Close what no longer stands: withdrawn, lapsed (no version of the skill's lineage is in use), or past its time
    (but not while a step is held or left an intent unanswered: `perform` asks first). Answers the forecasts of what a
    forget withdrew. Returns the counts that are not zero."""
    out = {"withdrawn": 0, "lapsed": 0, "expired": 0}
    with store.transaction(db):
        for (opportunity_id,) in db.execute(f"SELECT id FROM growth_opportunities WHERE state IN ({_marks(_LIVE)})",
                                            _LIVE).fetchall():
            held = store.get(db, opportunity_id)
            why = standing(db, held, now)
            if why and not (why == "revoked" and held["state"] == "noted"):      # (never permitted yet: it waits)
                out["withdrawn"] += close(db, opportunity_id, "withdrawn", why, now)
            elif held["state"] in ("active", "retained"):
                if held["decided_by"].startswith("skill:") and db.execute(
                        "SELECT 1 FROM nervous_skills WHERE state='active' AND lineage=(SELECT lineage FROM "
                        "nervous_skills WHERE id=?)", (held["decided_by"][6:],)).fetchone() is None:
                    out["lapsed"] += close(db, opportunity_id, "lapsed", "", now)
            elif held["expires_at"] is not None and held["expires_at"] <= now and not any(
                    s["state"] == "leased" or queue.probe_needed(s) for s in _unfinished(db, opportunity_id)):
                out["expired"] += close(db, opportunity_id, "expired", "expired", now)
        _answer_withdrawn(db, now)
    return {k: n for k, n in out.items() if n}


def end_undone(db, now: float) -> None:
    """The owner took a skill back (learning_gate.undo, in its transaction): the needs that a composite built on it served,
    or was to serve, end at once, as the next `sweep` would end them."""
    with store.transaction(db):
        for held in store.opportunities(db, states=_LIVE, limit=None):
            if held["kind"] == "composite" and standing(db, held, now) == "undone":
                close(db, held["id"], "withdrawn", "undone", now)


def recover(db, clock: Clock, *, clock_broke: bool = False) -> dict:
    """What a worker does before it takes a step, and after a restart: give back the steps whose holder is gone, end
    those past their time, `sweep`. `clock_broke`: the wall clock went back (the caller's watch says so); then nothing
    waits for a time that will not come, a plan keeps the length of time it had, and a forecast written in what is now
    the future is answered `unknown`."""
    with store.transaction(db):
        if clock_broke:
            ahead = db.execute("SELECT id, expires_at - updated_at FROM growth_opportunities WHERE updated_at>? "
                               f"AND expires_at IS NOT NULL AND state NOT IN ({_marks(vocab.CLOSED_STATES)})",
                               (clock.now, *vocab.CLOSED_STATES)).fetchall()
            queue.on_clock_break(db, clock.now)
            for opportunity_id, left in ahead:
                store.update(db, opportunity_id, clock.now, expires_at=clock.now + max(left, 0.0))
            for f in forecasts.forecasts(db, state="open"):
                if f["committed_at"] > clock.now:
                    _answer(db, f, "unknown", clock.now)
        out = {"reclaimed": queue.reclaim(db, clock.mono, clock.boot), "steps_expired": queue.expire(db, clock.now)}
        out |= sweep(db, clock.now)
    return {k: n for k, n in out.items() if n}


# ---- the planner ---------------------------------------------------------------------------------------------------------

def _unfinished(db, opportunity_id: str) -> list[dict]:
    return [s for s in queue.steps(db, opportunity_id=opportunity_id) if s["state"] in ("queued", "leased")]


def _built(db, opportunity_id: str) -> tuple[str | None, int, bool]:
    """(the skill the last build made, the trials recorded since, whether the last trial step left it undecided)."""
    made, trials, undecided = None, 0, False
    for step in queue.steps(db, opportunity_id=opportunity_id, state="done"):
        if step["kind"] in ("induce", "compose"):
            made, trials, undecided = step["effect"]["skill"], 0, False
        elif step["kind"] == "trial":
            trials += step["effect"]["trials"]
            undecided = bool(step["effect"].get("undecided"))
    return made, trials, undecided


def queue_step(db, opportunity_id: str, kind: str, now: float, *, inputs: dict | None = None, subject: str = "",
               not_before: float | None = None) -> str:
    """Queue one step of an open opportunity that stands. The one unfinished step it has is returned when it is of
    this kind; Conflict when it is of another, or the opportunity is closed or no longer stands."""
    with store.transaction(db):
        held = _opportunity(db, opportunity_id)
        why = held["state"] if held["state"] in vocab.CLOSED_STATES else standing(db, held, now)
        if why:
            raise Conflict(f"nothing is queued for this opportunity: {why}")
        for step in _unfinished(db, opportunity_id):
            if step["kind"] != kind:
                raise Conflict("the opportunity has another step to finish first")
            return step["id"]
        seq = 1 + max((s["seq"] for s in queue.steps(db, opportunity_id=opportunity_id)), default=0)
        step_id = queue.add(db, opportunity_id, kind, seq, inputs or {}, now, subject=subject, not_before=not_before)
        store.update(db, opportunity_id, now, next_step=kind, next_at=now if not_before is None else not_before)
        return step_id


def queue_next(db, opportunity_id: str, now: float) -> str | None:
    """Queue the step an atomic, composite or upgrade opportunity needs next, or return the one it has. None when it
    needs none: it is decided or closed, no longer stands (it is closed here), or no grant covers its kind of place yet
    (held `grant`)."""
    with store.transaction(db):
        held = _opportunity(db, opportunity_id)
        if held["kind"] not in ACQUIRED:
            raise ValidationError("the steps of this kind of opportunity are its caller's to queue")
        if held["state"] not in vocab.UNDECIDED_STATES:
            return None
        why = standing(db, held, now)
        if why == "revoked" and held["state"] == "noted":
            store.update(db, opportunity_id, now, hold="grant")
            return None
        if why:
            close(db, opportunity_id, "withdrawn", why, now)
            return None
        if held["state"] == "noted":
            store.advance(db, opportunity_id, "noted", "screened", now, hold="")
        for step in _unfinished(db, opportunity_id):
            return step["id"]
        if not held["chosen"]:
            return queue_step(db, opportunity_id, "plan", now)
        if held["state"] == "planned":
            return queue_step(db, opportunity_id, BUILDS[held["chosen"]], now)
        made, trials, undecided = _built(db, opportunity_id)
        return queue_step(db, opportunity_id, "trial" if undecided or trials < held["contract"]["trials"] else "gate",
                          now, subject=_skill(db, made)["lineage"])


# ---- one step, once ------------------------------------------------------------------------------------------------------

def take(db, step_id: str, holder: str, clock: Clock, *, mode: str, owner_ref: str,
         sleep_step: str | None = None) -> dict | None:
    """Lease a step and read it; None (busy) when it cannot be had, or its opportunity is closed."""
    with store.transaction(db):
        if not queue.take(db, step_id, holder, mode=mode, owner_ref=owner_ref, sleep_step=sleep_step, now=clock.now,
                          mono=clock.mono, boot=clock.boot):
            return None
        step = queue.get(db, step_id)
        held = store.get(db, step["opportunity_id"])
        if held is None or held["state"] in vocab.CLOSED_STATES:
            queue.finish(db, step_id, holder, "cancelled", why="cancelled", now=clock.now)
            return None
        return step


def recheck(db, step_id: str, holder: str, now: float) -> str:
    """'' when the held step may still be done, else why not, with what follows from it done: the opportunity is
    withdrawn (`forgotten`, `undone`, `revoked`) or `expired` and the step gone, or a version its plan rests on is out
    of use (`stale_version`): the step is cancelled and the opportunity planned again. A review whose grant ended is
    given back instead, and waits for the next (growth/lifecycle.py)."""
    with store.transaction(db):
        queue.assert_held(db, step_id, holder)
        held = _opportunity(db, queue.get(db, step_id)["opportunity_id"])
        why = standing(db, held, now)
        if why == "revoked" and held["kind"] == "review":
            queue.release(db, step_id, holder, why="grant")
        elif why:
            close(db, held["id"], "withdrawn", why, now)
        elif held["state"] in vocab.UNDECIDED_STATES and held["expires_at"] is not None and held["expires_at"] <= now:
            why = "expired"
            close(db, held["id"], "expired", why, now)
        elif held["state"] in vocab.UNDECIDED_STATES and not held["decision"] and _stale(db, held):
            why = "stale_version"
            _answer_step(db, queue.get(db, step_id), "unknown", now)
            queue.finish(db, step_id, holder, "cancelled", why=why, now=now)
            if held["state"] != "planned":
                store.advance(db, held["id"], held["state"], "planned", now)
            store.update(db, held["id"], now, chosen="", parents=[])
        return why


def complete(db, step_id: str, holder: str, now: float, result: Result) -> str:
    """End a held step with what its work found, answer the forecast of it, add its cost and move its opportunity, all
    in one transaction. Returns the opportunity's state. LostLease when the step is no longer this holder's."""
    if result.state not in ("done", "failed"):
        raise ValidationError("a step's work is done or failed")
    with store.transaction(db):
        queue.assert_held(db, step_id, holder)
        step = queue.get(db, step_id)
        held = _opportunity(db, step["opportunity_id"])
        effect = result.effect if result.plan is None else {"chosen": result.plan.chosen}
        queue.finish(db, step_id, holder, result.state, effect=effect, why=result.why, cost=result.cost, now=now)
        _answer_step(db, step, "hit" if result.state == "done" else "failed", now)
        spent = {k: held["cost"].get(k, 0) + (result.cost or {}).get(k, 0) for k in {*held["cost"], *(result.cost or {})}}
        store.update(db, held["id"], now, cost=spent, hold="")
        if held["kind"] in ACQUIRED and held["state"] in vocab.UNDECIDED_STATES:
            if result.state == "failed":
                close(db, held["id"], "inactive" if result.why in UNSUPPORTED else "rejected",
                      result.why or "step_failed", now)
            elif step["kind"] in _AFTER:
                _AFTER[step["kind"]](db, held, result, now)
        return store.get(db, held["id"])["state"]


def _after_plan(db, held: dict, result: Result, now: float) -> None:
    plan = result.plan
    if plan is None:
        raise ValidationError("a planning step ends with its plan")
    if plan.chosen in _ENDS:
        close(db, held["id"], *_ENDS[plan.chosen], now)
        return
    trials = plan.contract.get("trials")
    if plan.chosen not in BUILDS or isinstance(trials, bool) or not isinstance(trials, int) or trials < 1 \
            or plan.expires_at <= now:
        raise ValidationError("a plan names a way, how many trials its contract asks for, and a time still to come")
    fields = {"alternatives": plan.alternatives, "chosen": plan.chosen, "methods": plan.methods,
              "parents": plan.parents, "predicted": plan.predicted, "contract": plan.contract,
              "expires_at": plan.expires_at}
    if held["state"] == "planned":                       # (planned again: a version it rested on went out of use)
        store.update(db, held["id"], now, **fields)
    else:
        store.advance(db, held["id"], "screened", "planned", now, **fields)
    if _stale(db, store.get(db, held["id"])):
        raise Conflict("the plan rests on a version that is not in use")
    step_id = queue_next(db, held["id"], now)
    if step_id is not None:
        foresee_step(db, step_id, now, choice=plan.chosen, alternatives=plan.alternatives, **plan.forecast)


def _after_build(db, held: dict, result: Result, now: float) -> None:
    made = (result.effect or {}).get("skill")
    if not isinstance(made, str) or _skill(db, made) is None:
        raise ValidationError("a build names the skill it made")
    store.add_ref(db, "opportunity", held["id"], "subject", "skill", made.removeprefix("skill:"))
    for slot, version in held["methods"].items():
        methods.made_with(db, made.removeprefix("skill:"), *slot.split("_", 1), version.removeprefix("method:"))
    store.advance(db, held["id"], "planned", "building", now)


def _after_trial(db, held: dict, result: Result, now: float) -> None:
    trials = (result.effect or {}).get("trials")
    if isinstance(trials, bool) or not isinstance(trials, int) or trials < 1:
        raise ValidationError("a trial step says how many trials it recorded, at least one")
    if held["state"] != "testing":
        store.advance(db, held["id"], "building", "testing", now)


def _after_gate(db, held: dict, result: Result, now: float) -> None:
    effect = result.effect or {}
    made, trials, _undecided = _built(db, held["id"])
    if trials < held["contract"]["trials"]:
        raise Conflict("the trials the contract asks for are not recorded")
    decision, reason = effect.get("decision"), effect.get("reason", "")
    if decision == "promote":
        skill = _skill(db, made)
        if effect.get("skill") != made or skill is None or skill["state"] != "active":
            raise Conflict("what was promoted is the skill that was built and tried, in use")
        store.decide(db, held["id"], "promote", reason, now, by=made)
    elif decision not in ("rejected", "inactive"):
        raise ValidationError("a gate step promotes, or leaves the opportunity rejected or inactive")
    store.advance(db, held["id"], "testing", "gated", now)
    if decision == "promote":
        store.advance(db, held["id"], "gated", "active", now)
    else:
        close(db, held["id"], decision, reason, now)


_AFTER = {"plan": _after_plan, "induce": _after_build, "compose": _after_build, "trial": _after_trial,
          "gate": _after_gate}


def perform(db, step_id: str, holder: str, clock, *, mode: str, owner_ref: str, sleep_step: str | None = None,
            intent, probe, work, refuse=None) -> str:
    """Do one step, once. `clock()` gives a Clock. `probe(step)` asks the owning records whether the effect of the
    step's intent happened: its effect, or None; it is asked first whenever an intent has no effect, whatever brought
    the step back. `refuse(step)` answers '' or (why, not before): a budget spent, no time left. `intent(step)` is what
    will be done, as figures, words and references. `work(step, renew)` does it and returns a Result; it calls
    `renew()` before each part (LostLease: stop, another holds it) and raises Stopped to give way.

    Returns `done`, `failed`, `busy`, or the word it was refused or stopped with. Any other error of the work gives
    the step back (`error`) and is raised."""
    if db.in_transaction:
        raise ValidationError("a step's work is done outside any transaction")
    step = take(db, step_id, holder, clock(), mode=mode, owner_ref=owner_ref, sleep_step=sleep_step)
    if step is None:
        return "busy"
    try:
        found = probe(step) if queue.probe_needed(step) else None
        if found is not None:
            complete(db, step_id, holder, clock().now, Result(found))
            return "done"
        why = recheck(db, step_id, holder, clock().now)
        if why:
            return why
        refused = refuse(step) if refuse else ""
        if refused:
            raise Stopped(*refused)
        queue.intend(db, step_id, holder, intent(step))

        def renew() -> None:
            at = clock()
            queue.renew(db, step_id, holder, at.now, at.mono)

        result = work(step, renew)
        complete(db, step_id, holder, clock().now, result)
        return result.state
    except Stopped as stop:
        with store.transaction(db):
            queue.release(db, step_id, holder, not_before=stop.not_before, why=stop.why)
            if stop.why in vocab.HOLDS:
                store.update(db, step["opportunity_id"], clock().now, hold=stop.why)
        return stop.why
    except LostLease:
        raise
    except Exception:
        queue.release(db, step_id, holder, why="error")
        raise


# ---- what is expected, and what came of it ---------------------------------------------------------------------------------

def foresee_step(db, step_id: str, now: float, *, choice: str, probability: float, inputs: dict, version: str,
                 expires_at: float, alternatives=(), without: str = "") -> str:
    """Commit what a queued step is expected to do, once: the open forecast of it is returned if there is one.
    Conflict once it was begun, when its outcome may already exist."""
    with store.transaction(db):
        step = queue.get(db, step_id)
        if step is None:
            raise NotFound("no such step")
        for f in _of_step(db, step_id):
            return f["id"]
        if step["state"] != "queued" or step["intent"] is not None:
            raise Conflict("a step is forecast before it is begun")
        return forecasts.commit(db, kind="step_choice", subject=step_id, check_word="step_finished", now=now,
                                expires_at=expires_at, probability=probability, inputs=inputs, version=version,
                                alternatives=alternatives, choice=choice, without=without,
                                opportunity_id=step["opportunity_id"])


def foresee_need(db, effect_class: str, now: float, *, probability: float, inputs: dict, version: str,
                 expires_at: float, project: str | None = None, **values) -> str:
    """Commit that a request of this effect class will come, once per window and project: the open forecast whose
    window has not closed is returned if there is one. `values`: forecasts.commit's other columns."""
    with store.transaction(db):
        digest = None if project is None else store.project_digest(db, project)
        for f in forecasts.forecasts(db, kind="need", state="open", subject=effect_class):
            if f["project_digest"] == digest and f["expires_at"] > now:
                return f["id"]
        return forecasts.commit(db, kind="need", subject=effect_class, check_word="request_matched", now=now,
                                expires_at=expires_at, probability=probability, inputs=inputs, version=version,
                                project=project, **values)


def request_seen(db, effect_class: str, at: float, *, ready: bool, project: str | None = None,
                 ref: str | None = None) -> list[str]:
    """A request of this effect class came `at`: the open forecasts of it, committed before then and with their window
    still open, are answered `hit`. `ready`: a validated capability was in use before it came. Returns their ids. A
    forecast made for a project is answered by that project's requests only."""
    with store.transaction(db):
        _answer_withdrawn(db, at)
        digest = None if project is None else store.project_digest(db, project)
        hits = [f["id"] for f in forecasts.forecasts(db, kind="need", state="open", subject=effect_class)
                if f["committed_at"] < at < f["expires_at"] and f["project_digest"] in (None, digest)]
        for forecast_id in hits:
            forecasts.resolve(db, forecast_id, "hit", at, ready=ready, ref=ref)
        return hits


def settle(db, now: float, *, observed=lambda forecast: False) -> dict:
    """Answer the forecasts whose window has closed. A choice of a step: `expired` when it was never taken, `miss` when
    it was and did not end in time. An abstention or an availability: `expired`. Any other: `miss` when `observed`
    (watched to the end of its window, and it did not come), else `unknown`. Returns {outcome: how many}."""
    out = {}
    with store.transaction(db):
        _answer_withdrawn(db, now)
        for f in forecasts.past_due(db, now):
            if f["kind"] == "step_choice":
                step = queue.get(db, f["subject"])
                outcome = "unknown" if step is None else "miss" if step["tries"] else "expired"
            elif f["kind"] in ("abstain", "availability"):
                outcome = "expired"
            else:
                outcome = "miss" if observed(f) else "unknown"
            _answer(db, f, outcome, now)
            out[outcome] = out.get(outcome, 0) + 1
    return out


def answer_retention(db, opportunity_id: str, now: float) -> str:
    """Read an active opportunity's answered `delayed_success` forecast into it: `held` (retained) on a hit, `lost`
    (lapsed) on a failure. Any other answer decides nothing: '' and it stays active."""
    with store.transaction(db):
        if _opportunity(db, opportunity_id)["state"] != "active":
            return ""
        row = db.execute("SELECT outcome FROM growth_forecasts WHERE opportunity_id=? AND check_word='delayed_success' "
                         "AND outcome IN ('hit','failed') ORDER BY resolved_at DESC, rowid DESC", (opportunity_id,)
                         ).fetchone()
        if row is None:
            return ""
        answer, state = ("held", "retained") if row[0] == "hit" else ("lost", "lapsed")
        store.retain(db, opportunity_id, answer, now)
        store.advance(db, opportunity_id, "active", state, now)
        return answer


def _answer(db, forecast: dict, outcome: str, now: float) -> None:
    forecasts.resolve(db, forecast["id"], outcome, max(now, forecast["committed_at"]))


def _of_step(db, step_id: str) -> list[dict]:
    return forecasts.forecasts(db, kind="step_choice", state="open", subject=step_id)


def _answer_step(db, step: dict, outcome: str, now: float) -> None:
    """The step ended. After its window that is a `miss`, whether or not `settle` came first."""
    for f in _of_step(db, step["id"]):
        _answer(db, f, "miss" if outcome != "unknown" and now >= f["expires_at"] else outcome, now)


def _end_forecasts(db, opportunity_id: str, now: float, *, every: bool) -> None:
    for f in forecasts.forecasts(db, state="open"):
        if f["opportunity_id"] != opportunity_id:
            continue
        if every:
            _answer(db, f, "unknown", now)
        elif f["kind"] == "step_choice":
            step = queue.get(db, f["subject"])
            _answer(db, f, "expired" if step is not None and not step["tries"] else "unknown", now)


def _answer_withdrawn(db, now: float) -> None:
    """A forget withdraws an opportunity in the store (store.purge) and takes its steps: its open forecasts can no
    longer be observed."""
    for f in forecasts.forecasts(db, state="open"):
        if f["opportunity_id"] is not None:
            held = store.get(db, f["opportunity_id"])
            if held is None or held["state"] == "withdrawn" or not store.refs(db, "opportunity", held["id"], "evidence"):
                _answer(db, f, "unknown", now)
