"""What the learning process noticed, works on, learned and left alone, in plain words, for `nsf growth`, `nsf rest
summary`, the morning report and the voice. Read only: nothing here writes, and no word of a request is held by the
stores it reads, so none is shown.

`WHY` has one sentence for every fixed reason word a stored row can carry (tests/growth/test_growth_cli.py holds the
list of the places those words come from)."""
from __future__ import annotations

import json

from ..agent_words import words
from ..instance import learning_gate
from . import forecasts, methods, process, queue, store

WHY = {
    # the gate (instance/learning_gate.py tier)
    "validated": "It passed its trials, so it was put to use.",
    "within_limits": "It stayed inside the fixed limits, so it was put to use.",
    "forbidden": "It would change something that learning is never allowed to touch.",
    "unclassified": "It could not be checked for safety, so it was not used.",
    "widens": "It would let your Neuro agent do more than it may, so it was not used.",
    "irreversible": "It could not be taken back, so it was not used.",
    "not_own_source": "It did not come from your own requests and their checked results.",
    "sensitive": "It touches something private about a person, so it was left alone.",
    "undone": "You took this back before, so it is not learned again.",
    "at_limit": "It reached the limit of how far it may change on its own.",
    "support": "There is not enough evidence for it yet.",
    "unsupported": "It was not shown to work better than the way your Neuro agent learns now, so nothing was changed and "
                   "there is nothing you need to do.",
    "too_far": "It would change too much at once.",
    "one_on_trial": "Another new habit is being tried first.",
    "adoption_rate": "Another new habit was taken up recently, so this one waits.",
    "reach": "It would reach beyond your Neuro agent's own work.",
    # putting a skill to use (nervous/learn.py)
    "not_home_only": "It does not rest only on work done on your machine.",
    "refused_source": "It rests on a request you took back.",
    "no_sandbox_trials": "No trial on a copy was passed, so it was not used.",
    "component_inactive": "A procedure it is built from is no longer in use as it was.",
    "component_unsupported": "A procedure it is built from has not enough checked examples or passed trials itself.",
    "incomplete_run": "The trials of the whole on copies were not enough to use it.",
    "duplicate": "A procedure in use already does the same.",
    # building one from others (nervous/compose.py WORDS)
    "no_cover": "The procedures in use do not do all of it together.",
    "unmet_pre": "One of the procedures needs something that is not there.",
    "incompatible": "One procedure leaves a file in a form the next one cannot read.",
    "input_changed": "One procedure would read what another has just made, and that cannot be checked yet.",
    "conflict": "The procedures would undo each other's work.",
    "privilege": "Together the procedures would do more than each may alone, so it was not built.",
    "replay_only": "It cannot be tried on a copy, so it waits for you.",
    "insufficient": "There were not enough passed trials to use it.",
    # planning and doing (growth/process.py)
    "covered": "A procedure already does this.",
    "no_transfer": "Nothing learned here would carry over to new requests.",
    "missing_primitive": "Your Neuro agent has no action that could do this.",
    "step_failed": "A learning step failed too often.",
    "cut_off": "A learning step was cut off too often before it could finish.",
    "forgotten": "What it rested on was forgotten.",
    "revoked": "The permission for that place was taken away.",
    "expired": "Its time ran out before it was finished.",
    # drawing a procedure from the lessons (nervous/skills.py WORDS)
    "not_enough": "There are not enough checked examples yet.",
    "not_aligned": "The examples did not follow the same steps.",
    "unbound_parameter": "A part that changes between examples could not be worked out.",
    "value_not_recorded": "A value it would need was not kept.",
    "no_name": "The changing part could not be told apart from the request.",
    "same_body": "The same procedure already exists.",
    "no_plan": "There is no record of the steps to learn from.",
    "induced": "A procedure was drawn from the examples.",
    "not_inducible": "No procedure could be drawn from these examples.",
    "goal_incomplete": "What was checked did not name everything the procedure needs, so it could never have been used.",
    # a skill's own reasons (nervous/vocab.py SKILL_REASONS)
    "trial_failed": "A trial on a copy did not pass.",
    "regression_failed": "It no longer passed on earlier examples.",
    "owner": "You took it back.",
    "live_failure": "It failed when used, so it was stopped.",
    "source_forgotten": "A task it was learned from was forgotten.",
    "decayed": "It was not used for a long time.",
    "superseded_by_version": "A newer version replaced it.",
    "restored_by_rollback": "An earlier version was put back.",
    "trials_passed": "It passed its trials on copies.",
    "dependency": "Something it builds on changed.",
    "review": "A second look stopped it.",
    "restore": "A restore of a checkpoint changed it.",
    "revalidated": "It was checked again and still works.",
    "consolidated": "It was joined into another procedure.",
    "obsolete": "It is no longer needed.",
    "recovered": "It was brought back and is being tried again.",
    # why a piece of work waits (vocab.HOLDS)
    "budget": "Today's allowance is used up, so it waits.",
    "evidence": "It waits for more checked examples.",
    "grant": "It waits until you allow the place (see: nsf nervous grant).",
    "sleep_reserved": "It is kept for Sleep, which goes first.",
    "suppressed": "It was turned down before, and nothing new has appeared since.",
    "research_off": "Looking things up is off.",
}
STATES = {
    "noted": "noticed", "screened": "noticed", "planned": "being worked on", "building": "being worked on",
    "testing": "being tried on copies", "gated": "waiting for the last check", "active": "in use", "retained": "kept",
    "rejected": "left alone", "inactive": "left alone", "expired": "left alone", "withdrawn": "left alone",
    "lapsed": "no longer used",
}
GROUPS = (("learned", "Learned:"), ("working", "Working on:"), ("noticed", "Noticed:"), ("left", "Left alone:"))
_GROUP_OF = {"noted": "noticed", "screened": "noticed", "planned": "working", "building": "working",
             "testing": "working", "gated": "working", "active": "learned", "retained": "learned"}
NEEDS = {
    "repeat_success": "you asked for this more than once and it worked",
    "slow_path": "doing this took long", "failure": "this went wrong before", "correction": "you corrected it",
    "retry": "you had to ask again", "abandoned": "a task was given up", "rejected_candidate": "an earlier try was turned down",
    "near_match": "a procedure nearly fitted", "composition_gap": "two procedures almost join up",
    "one_off": "it was needed once", "forecast": "it is likely to be asked again", "external": "something was found outside",
    "lifecycle": "it was time to look at it again", "method": "a way of learning could be better",
}
KINDS = {
    "atomic": "A procedure", "composite": "A procedure built from others", "upgrade": "A better version of a procedure",
    "consolidate": "Joining two procedures", "retire": "Retiring a procedure", "review": "A second look at a procedure",
    "research": "Something to look up", "method": "A change in how it learns",
}
STEPS = {
    "review": "looked at it again", "plan": "made a plan", "induce": "drew a procedure from your examples",
    "compose": "joined procedures", "trial": "tried it on copies", "gate": "did the last check",
    "research": "looked something up", "harvest": "read what was found", "settle": "checked it again later",
    "locate": "looked for the place", "challenge": "proposed a change in how it learns", "compare": "compared two ways",
    "lifecycle": "decided what to do with it",
}
STEPS_NOW = {                                       # STEPS, for the step in hand (Presence)
    "review": "looking at something again", "plan": "making a plan",
    "induce": "drawing a procedure from your examples", "compose": "joining procedures",
    "trial": "trying a procedure on copies", "gate": "doing the last check", "research": "looking something up",
    "harvest": "reading what was found", "settle": "checking a procedure again", "locate": "looking for the place",
    "challenge": "proposing a change in how it learns", "compare": "comparing two ways",
    "lifecycle": "deciding what to do with a procedure",
}
RETENTION = {"held": "Checked again later: it still works.", "lost": "Checked again later: it no longer works.",
             "unknown": "The later check could not be made."}
# What a source kept with an acquisition was to it (vocab.REF_ROLES, `hint`), and when each half of a look was done.
SOURCE_ROLE = {"hint": "It only decided which made-up cases were tried first. What was learned rests on your own requests, "
                       "not on it."}
WHEN = {"rest": "while you were away", "sleep": "during Sleep"}
STAGES = {
    "discovery": "What it works on first", "development": "What a new procedure is built from",
    "validation": "Which made-up cases it is tried on", "retention": "When a learned procedure is checked again",
    "selection": "Which step it takes first",
}
RULES = {
    "evidence_count": "the most examples", "failure_first": "what went wrong first",
    "demand_weighted": "what you ask for most", "goal_order": "in the order of the goal",
    "fewest_components": "the fewest parts", "most_used": "the most used parts", "seeded": "a fixed mix of cases",
    "edge_first": "awkward cases first", "failed_first": "earlier failures first", "fixed_30": "after 30 days",
    "use_scaled": "later the surer it is", "failure_scaled": "sooner when it failed",
    "fixed_value": "by a fixed score", "thompson": "by trying and learning which steps pay off",
}
NO_METHOD_CHANGE = "No way of learning has been changed; the built-in ones are in use."


def why(word: str) -> str:
    """The sentence of a fixed reason word; "" for none."""
    if not word:
        return ""
    return words(WHY.get(word, "For a reason this version has no words for (WORD).").replace("WORD", word))


def subject(held: dict, skill: dict | None = None) -> str:
    """"A procedure to create and rename in your folders"."""
    if held["kind"] == "method":
        way = held["shape"]
        return KINDS["method"] + (f" ({STAGES[way['stage']]}: {RULES[way['rule']]})" if way else "")
    verbs = sorted(json.loads(skill["verbs"]) if skill else held["shape"].get("verbs") or ())
    doing = f" to {' and '.join(verbs)}" if verbs else ""
    place = learning_gate.PLACE_WORDS.get(held["environment"], held["environment"])
    return f"{KINDS[held['kind']]}{doing} in {place}"


def _skill(db, held: dict) -> dict | None:
    """The version that was decided on, and None when nothing was built (or its body is gone)."""
    made = held["decided_by"]
    return process._skill(db, made) if made.startswith("skill:") else None


def in_use(db, skill: dict | None) -> str | None:
    """The id of the version of a skill's lineage that is in use now."""
    if skill is None:
        return None
    row = db.execute("SELECT id FROM nervous_skills WHERE state='active' AND lineage=?", (skill["lineage"],)).fetchone()
    return row[0] if row else None


def item(db, held: dict) -> dict:
    """One opportunity as shown: {id, group, words, state, reason, why, skill, undo}."""
    skill = _skill(db, held)
    group, state, reason = _GROUP_OF.get(held["state"], "left"), STATES[held["state"]], held["decision_reason"]
    used = in_use(db, skill)
    if held["kind"] == "method" and held["decided_by"]:             # (listed until the version left use)
        way = methods.get(db, held["decided_by"].removeprefix("method:"))
        used = way["id"] if way and way["state"] == "adopted" else None
    if held["state"] in ("active", "retained") and used is None:
        group, state, reason = "left", "no longer used", skill["reason"] if skill else "obsolete"
    if held["kind"] == "method" and held["decided_by"] and used is None:
        reason = "superseded_by_version" if way and way["state"] == "superseded" else "live_failure" if way and store.refs(
            db, "method", way["id"], "against") else "owner"
    reason = reason if group != "learned" else ""
    if group in ("noticed", "working"):
        reason = held["hold"]
    return {"id": held["id"], "group": group, "words": subject(held, skill), "state": state, "reason": reason,
            "why": why(reason), "skill": used if group == "learned" else None,
            "undo": bool(used and group == "learned")}


def listing(db, limit: int = 200) -> list[dict]:
    """Every opportunity, newest first."""
    if not store.present(db):
        return []
    return [item(db, held) for held in store.opportunities(db, limit=limit)]


def show(db, opportunity_id: str) -> dict | None:
    """One opportunity with its history: why it was noticed, what it rests on (counts, never words), its steps,
    forecasts and sources. None for an id the individual does not hold."""
    held = store.get(db, opportunity_id) if store.present(db) else None
    if held is None:
        return None
    refs = store.refs(db, "opportunity", opportunity_id)
    evidence = [kind for role, kind, _ in refs if role == "evidence"]
    sources = [dict(zip(("type", "url", "license", "state", "evidence", "role"), row)) | _looked(db, source_id)
               for source_id, *row in db.execute(
        "SELECT s.id, s.type, s.url, s.license, s.status, s.evidence, r.role FROM growth_sources s JOIN growth_refs r ON "
        "r.kind='source' AND r.ref=s.id WHERE r.owner_kind='opportunity' AND r.owner_id=? ORDER BY r.rowid",
        (opportunity_id,)).fetchall()]
    return item(db, held) | {
        "noticed_at": held["created_at"], "noticed_because": NEEDS[held["source"]],
        "rests_on": {kind: evidence.count(kind) for kind in sorted(set(evidence))},
        "steps": [{"kind": s["kind"], "state": s["state"], "mode": s["mode"]} for s in queue.steps(db, opportunity_id=opportunity_id)],
        "forecasts": [{"check": f["check_word"], "outcome": f["outcome"] or "open", "probability": f["probability"]}
                      for f in forecasts.forecasts(db) if f["opportunity_id"] == opportunity_id],
        "sources": sources, "retention": RETENTION.get(held["retention"], ""),
    }


def _looked(db, source_id: str) -> dict:
    """In which mode the look that found a source was asked for, and in which it was read; "" when that is not held."""
    modes = {s["kind"]: s["mode"] for role, kind, ref in store.refs(db, "source", source_id, "result")
             for s in queue.steps(db, opportunity_id=ref, state="done")}
    return {"asked_in": modes.get("research", ""), "read_in": modes.get("harvest", "")}


def ways(db) -> list[dict]:
    """The stored versions of the ways of learning that are in force, and what each replaced."""
    if not store.present(db, "growth_methods"):
        return []
    out = []
    for v in methods.versions(db):
        if v["state"] != "adopted" or v["parent"] is None:       # (a baseline a revert put back is no change)
            continue
        before = methods.get(db, v["parent"]) if v["parent"] else None
        out.append({"id": v["id"], "what": STAGES[v["stage"]], "now": RULES[v["rule"]],
                    "before": RULES[before["rule"]] if before else ""})
    return out


VERSION_STATES = {"baseline": "built in", "challenger": "being compared", "adopted": "in use", "rejected": "turned down",
                  "reverted": "taken back", "superseded": "replaced"}


def versions(db) -> list[dict]:
    """Every stored version of a way of learning, oldest first; `code`: the digest of its rule."""
    if not store.present(db, "growth_methods"):
        return []
    return [{k: v[k] for k in ("id", "stage", "slot", "rule", "params", "parent", "state")} | {
        "code": v["design"].get("rule", ""), "words": f"{STAGES[v['stage']]}: {RULES[v['rule']]}",
        "said": VERSION_STATES["baseline"] if v["parent"] is None else VERSION_STATES[v["state"]]}
        for v in methods.versions(db)]


def since(db, start: float, end: float) -> list[dict]:
    """What the learning process did between `start` (exclusive) and `end`: {"word": "learned"|"left"|"steps", "n", and
    for "learned" the "id" and "words"}. Empty when there is nothing to say."""
    if not store.present(db):
        return []
    out, left = [], 0
    for (opportunity_id,) in db.execute("SELECT id FROM growth_opportunities WHERE decided_at>? AND decided_at<=? "
                                        "ORDER BY decided_at, rowid", (start, end)).fetchall():
        held = store.get(db, opportunity_id)
        shown = item(db, held)
        if shown["group"] == "learned":
            out.append({"word": "learned", "n": 1, "id": shown["id"], "words": shown["words"]})
        elif shown["group"] == "left" and held["kind"] != "review":      # (a second look is no possible procedure)
            left += 1
    if left:
        out.append({"word": "left", "n": left})
    (steps,) = db.execute("SELECT count(*) FROM growth_steps WHERE state='done' AND finished_at>? AND finished_at<=?",
                          (start, end)).fetchone()
    if steps:
        out.append({"word": "steps", "n": steps})
    return out


def said(found: list) -> list[str]:
    """The sentences of `since`'s answer."""
    out = []
    for f in found:
        n = f["n"]
        if f["word"] == "learned":
            out.append(f"Learned: {f['words']}. To take it back: nsf growth undo {f['id']}")
        elif f["word"] == "left":
            out.append(f"{n} possible procedure{'s were' if n != 1 else ' was'} left alone (see nsf growth list).")
        else:
            out.append(f"{n} learning step{'s were' if n != 1 else ' was'} done.")
    return out
