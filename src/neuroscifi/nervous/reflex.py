"""Reflex execution: an active skill carries a task with no model call for its steps (NERVOUS SPEC 8.7, 11.5).

`attempt(loop)` is called by `Loop._run` between the plan (`understand`) and the tool loop. It applies when the
policy and the settings allow skills and reflexes, and `skills.applicable` finds an active skill for the task: the
same environment and class, the plan's verbs (so the same intent class), every parameter bound from the plan with
its type and naming the kind of thing the skill was learned on, the request in the words of one of the skill's sources
(a skill tool, below, is offered under the same rules), and every precondition passing on the first percept. A typed
task (typed.py) has no plan: the skill is found by the task's goal (`skills.applicable`) and the loop is given the
skill's own intentions, so the authority's checks of a step against the plan (its verb, its values) agree by
construction there and guard nothing: what limits a typed reflex is the task's grant and the request's risk ceiling, as
for any typed call, whose intention is its own too. A skill that would have applied but for the words, the kind of a name or a second fit leaves
one `decision` event (phase `reflex`, `quiet`: `near_match`, the skill's id and the rule, skills.QUIET; `limit` and the
limit's word when none was looked for), and the task runs the ordinary way. The episode is marked (`reflex`,
`skill_id`) and each step then runs as an ordinary operation of the loop (`Loop.attempt`, `execute`, `conclude`): routed to the skill's
level only, grounded on the target the skill's descriptor selects in the current percept (one entity, never a
flagged one), decided by `authority.decide` against the task's grant and plan (a skill can never widen what they
allow), predicted (the grounder's checks and the step's expectations), committed `performing` before it runs (D3),
performed, observed and verified, the routes moved, and no recovery ladder. Then the skill's `post` and the plan's
goal on ONE final check of the loop (lane N22: `Loop.check_goal(extra=post)`, its fresh look and its read-back of the
files and records each decided by authority at `observe`, ruling R-18; the post's relations by verify.relate against
the reading `Loop.baseline_read(extra=post)` made before the first step), and the task is `verified` only by the
goal's claims, as any task (R-12, R-15: no shortcut for a skill). In the `post`, `file_exists` means a file: a folder
read back there fails it, whatever the goal says (CONTINUAL L23). A derived step (a move's place, a write's content)
runs as the deliberate loop runs it (`Loop.attempt`, `derive`, `derive_content`).

The first mismatch (a step whose intention, target or operation does not match), refusal, failed or unknown verdict,
failed `post` or failed goal stops the reflex: the live failure is counted (`skills.record_use`: two in a row, or a
low upper bound after five uses, demote the skill and restore the previous version) and the task goes on in the
deliberate loop from where it is, with the steps done recorded and in its history. A success counts a live pass once the
task has ended `verified` (`Loop.ended`); a task that ends `unverified` is counted on its own (two in a row demote the
skill too; not when the place could not be compared or all of it was so before), and any other end counts nothing. A stop word (halted, cancelled, budget,
lease) ends the task as it would anywhere and counts neither way.

A composite (compose.py) runs its components' steps the same way, when a typed request is, clause by clause, what its
components were learned from (`compose.fitting`) and no single skill does it or was in doubt. Before each step of any skill
it is asked again whether it and its components still stand (`compose.still`: one taken back meanwhile hands the task over
as `withdrawn` and counts nothing, and the step it was taken back in moves no route, `Loop.conclude`), and after each but the last that component's own checks are read back (`Loop.check_goal(midway=True)`) before the next begins.
A failure is the composite's alone, not a component's; what was verified stays and is told to the model, which does the
rest. The end says how the first attempt ended and whether the task was recovered, apart (`account`).

What a reflex used is recorded as measured numbers, never as a gain: a `stage` event with phase `reflex` holds the
task's model calls, tokens and seconds and the means of the same over the skill's source episodes.

`tools(loop)` is the skills offered to the model in the tool loop (`channels.registry(..., skills=...)`, at most
channels.MAX_SKILLS): active skills that apply, and eligible ones only when the task's setup allows trial in use
(`Setup.trial_in_use`, default False). A skill tool runs the same steps (`run`) from inside the tool loop.
"""

from __future__ import annotations

from ..inference.tools import Tool
from . import channels, compose, intent, record, skills
from . import predicates as pr
from .levels import Effect

LADDER = frozenset(("retry_same", "switch_level", "reperceive", "replan"))
TOOL_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {}}


def _fail(loop, row: dict, word: str, k: int) -> dict:
    loop.event("stage", {"phase": "reflex", "skill": row["id"], "stopped": word, "step": k})
    loop.foresight("skill_surprise", None, row["id"])   # PREDICTIVE: the surprise resolves the decision to use the skill
    with record.transaction(loop.db):
        out = skills.record_use(loop.db, row["id"], False, loop.now(), loop.s.cfg)
    return {"skill": row["id"], "outcome": "escalate", "stopped": word, "step": k, "demoted": out["demoted"]}


def _not_passed(loop, row: dict, word: str, k: int, performed: bool = False) -> dict:
    """A step that did not pass: the skill's failure, unless the task was stopped (then Stop, and nothing counts)."""
    loop.stopped_midway(performed)
    return _fail(loop, row, word, k)


def run(loop, row: dict, body: dict, bound: dict) -> dict:
    """Run a skill's steps in the task (see the module docstring). Returns {"skill", "outcome": "pass" or
    "escalate", "stopped", "step", "demoted"}. A stop word raises the loop's Stop."""
    try:
        steps = skills.bind_steps(body, bound)
        post = skills.bind_all(body["post"], bound)
    except pr.PredicateError:
        return _fail(loop, row, "unbound_parameter", 0)
    parts = compose.parts(body, post)
    loop.reflex = row["id"]
    try:
        for k, step in enumerate(steps, 1):
            loop.check()
            if not compose.still(loop.db, row):
                loop.event("stage", {"phase": "reflex", "skill": row["id"], "withdrawn": True, "step": k})
                return {"skill": row["id"], "outcome": "escalate", "stopped": "withdrawn", "step": k, "demoted": False}
            it = loop.intentions.get(step["i"])
            if it is None or it.verb != step["verb"] or step["level"] not in loop.s.providers:
                return _fail(loop, row, "mismatch", k)
            ok, target = skills.resolve(step["target"], loop.percept)
            if not ok:
                return _fail(loop, row, "mismatch", k)
            exclude = {(lv, loop.env.device) for lv in loop.s.providers if lv != step["level"]}
            answer = loop.attempt(it, step["how"], target, step["value"], list(step["expect"]), ladder=set(LADDER),
                                  exclude=exclude)
            pending, loop.pending = loop.pending, None
            if pending is None:
                return _not_passed(loop, row, "refused" if "refused" in answer else "mismatch", k)
            if pending.op.kind != step["op"]:
                pending.effect = Effect("not_performed", None, 0)
                loop.conclude(pending)
                return _fail(loop, row, "mismatch", k)
            loop.execute(pending)
            out = loop.conclude(pending)
            if out["verdict"] != "pass":
                return _not_passed(loop, row, out["verdict"], k, pending.effect.result == "performed")
            own = next((own for _first, last, own in parts if k == last < len(steps)), None)
            if own is not None:             # a component's result is read back before the next begins
                loop.check_goal(extra=own, midway=True)
                if loop.post != "pass":
                    return _not_passed(loop, row, "post", k, True)
        # N22: the skill's post on the loop's own final check (R-18: a fresh look and a read-back of the files and
        # records, each decided by authority at `observe`), with the plan's goal on the same read-back; the outcome
        # rests on the goal's claims alone (R-12, R-15): no shortcut for a skill
        loop.check_goal(extra=post)
        if post and loop.post != "pass":
            return _not_passed(loop, row, "post", len(steps), True)
        if loop.plan["goal"]:
            goal = loop.finish({})
            if goal["goal"] == "fail":
                return _fail(loop, row, "goal", len(steps))
    finally:
        loop.reflex = None
    loop.carried.append(row["id"])
    loop.event("stage", {"phase": "reflex", "skill": row["id"], "steps": len(steps), **measured(loop, body)})
    return {"skill": row["id"], "outcome": "pass", "stopped": None, "step": len(steps), "demoted": False}


def measured(loop, body: dict) -> dict:
    """This task's model calls, tokens and seconds so far, and the means over the skill's source episodes still
    held (numbers as recorded; no comparison is drawn)."""
    marks = ",".join("?" * len(body["sources"]))
    row = loop.db.execute(f"SELECT count(*), avg(model_calls), avg(tokens), avg(seconds) FROM nervous_episodes "
                          f"WHERE id IN ({marks})", list(body["sources"])).fetchone()
    out = {"model_calls": int(loop.usage["model_calls"]), "tokens": int(loop.usage["tokens"]),
           "seconds": loop.seconds(), "sources": row[0]}
    if row[0]:
        out.update(source_model_calls=round(row[1], 3), source_tokens=round(row[2], 3),
                   source_seconds=round(row[3], 3))
    return out


def _veto(loop):
    """The loop's veto, and that of each skill the setup leaves out by its lineage (`Setup.ablate`)."""
    veto = loop.veto()
    return veto if not loop.off else lambda row: row["lineage"] in loop.off or veto is not None and veto(row)


def _asked(loop) -> dict:
    """What a skill must fit: the task's plan and the words of its request."""
    return dict(loop.plan, objective=loop.objective)


def attempt(loop) -> str | None:
    """The reflex call site (see the module docstring): the stop word that ends the task (`goal_verified` or
    `goal_unknown` after a success), or None when the deliberate loop carries the task on."""
    if not (loop.s.policy.skills and loop.s.cfg.reflexes) or loop.plan is None or loop.percept is None:
        return None
    if loop.typed and loop.n:
        return None                        # a resumed typed task that already acted: its goal is half done
    plan, veto = _asked(loop), _veto(loop)
    found = None if loop.typed and "typed_skills" in loop.off else \
        skills.applicable(loop.db, loop.env.kind, loop.percept, plan, veto=veto)
    held = skills.quiet(loop.db, loop.env.kind, loop.percept, plan, veto=veto) \
        if found is None and not (loop.typed and "typed_skills" in loop.off) else []
    whole = None
    if loop.typed and found is None and "ambiguous" not in (rule for _id, rule in held):
        whole, more = compose.fitting(loop.db, loop.env.kind, loop.percept, plan, veto=veto, off=loop.off, cfg=loop.s.cfg)
        held += more
        if whole is not None:
            found = whole.row, whole.row["body"], whole.bound
    # PREDICTIVE: the decision at skill matching, before the skill runs
    loop.foresight("skill_match", None, found[0]["id"] if found is not None else None)
    if found is None:
        for skill_id, rule in held:
            loop.event("decision", {"phase": "reflex", "quiet": "near_match", "skill": skill_id, "rule": rule}
                       if skill_id is not None else {"phase": "reflex", "quiet": "limit", "rule": rule})
        return None
    row, body, bound = found
    if loop.typed:                         # the skill's own calls, as an ordinary typed call is its own intention
        loop.intentions = {it.i: it for it in intent.intentions(
            {"intentions": whole.intentions} if whole is not None else
            skills.plan_said(skills.told(loop.db, body), body, bound, loop.objective))}
    mark(loop, row)
    try:                                   # N22: the reading the post's relations compare with, before any step
        loop.baseline_read(extra=skills.bind_all(body["post"], bound))
    except pr.PredicateError:
        pass                               # `run` stops it as unbound
    out = run(loop, row, body, bound)
    loop.tried.add(row["id"])
    if out["outcome"] == "pass":
        return loop.word or "goal_unknown"
    loop.word = None if loop.word in ("goal_verified", "goal_unknown") else loop.word
    if loop.typed:                         # what the skill did not do is no intention of the task
        loop.intentions = {i: it for i, it in loop.intentions.items()
                           if loop.status.get(i, {}).get("status") == "verified"}
    return None


def mark(loop, row: dict) -> None:
    """The episode and the checkpoint name the skill (`reflex` 1, `skill_id`)."""
    loop.skill_id = row["id"]
    with record.transaction(loop.db):
        record.update_episode(loop.db, loop.episode_id, reflex=1, skill_id=row["id"])
        loop.write(checkpoint=loop.checkpoint("reflex"))


def account(loop, outcome: str) -> None:
    """Of a task a composite was used for: how its first attempt ended and whether the task was recovered, apart, from
    the recorded events, so a resumed task's says the same."""
    row = record.skill(loop.db, loop.skill_id) if loop.skill_id else None
    if row is None or not (row["body"] or {}).get("uses"):
        return
    said = loop.db.execute(
        "SELECT max(json_extract(detail,'$.stopped') IS NOT NULL), max(json_extract(detail,'$.withdrawn') IS NOT NULL) FROM "
        "web_events WHERE task_id=? AND kind='stage' AND json_extract(detail,'$.skill')=?", (loop.task_id, row["id"])).fetchone()
    first = "fail" if said[0] else "withdrawn" if said[1] else "pass" if outcome == "verified" else outcome
    loop.event("stage", {"phase": "reflex", "skill": row["id"], "first_attempt": first,
                         "recovered": first in ("fail", "withdrawn") and outcome == "verified"})


def use(loop, skill_id: str) -> dict:
    """A skill tool's handler: the skill's steps from inside the tool loop, when it still applies."""
    if skill_id in loop.tried:
        return {"skill": skill_id, "outcome": "not_applicable"}
    states = ("active", "eligible") if loop.s.trial_in_use else ("active",)
    veto = loop.veto()
    found = next((f for f in skills.matching(loop.db, loop.env.kind, loop.percept, _asked(loop), states=states,
                                             veto=veto) if f[0]["id"] == skill_id), None)
    loop.foresight("skill_match", None, found[0]["id"] if found is not None else None)
    if found is None:
        return {"skill": skill_id, "outcome": "not_applicable"}
    loop.tried.add(skill_id)
    mark(loop, found[0])
    out = run(loop, *found)
    if loop.percept is not None:
        out["percept"] = loop.fit(lambda b: loop.summary_for_model(loop.percept, b))
    return out


def tools(loop) -> list:
    """The skill tools of the task (see the module docstring)."""
    if not loop.s.policy.skills or loop.plan is None or loop.percept is None:
        return []
    states = ("active", "eligible") if loop.s.trial_in_use else ("active",)
    out = []
    veto = loop.veto()
    for row, body, _bound in skills.matching(loop.db, loop.env.kind, loop.percept, _asked(loop), states=states,
                                             veto=veto):
        if row["id"] in loop.tried or len(out) >= channels.MAX_SKILLS:
            continue
        words = (f"A verified procedure: {' '.join(body['verbs'])} in {body['environment']} "
                 f"({row['live_passed']} verified uses)")
        if row["state"] == "eligible":
            words += ", on trial"
        out.append(Tool(f"skill_{row['lineage']}", words, TOOL_SCHEMA, channels.PERMISSION,
                        lambda arguments, ctx, skill_id=row["id"]: use(ctx, skill_id)))
    return out


__all__ = ["LADDER", "account", "attempt", "mark", "measured", "run", "tools", "use"]
