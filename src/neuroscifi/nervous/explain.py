"""The sentences of `nsf nervous explain [TASK | EPISODE | SKILL]` (NERVOUS SPEC 16.3) and the trace of 16.4: the
causal chain of an action task, from its stored rows and real ids only (nervous/observe.py).

explain(db, ident, now, *, name=None) -> (the rows as one object, the sentences). The chain, in order:
  objective    the task's own words (web_tasks.objective, cut to 120 characters) and its status
  ceiling      how far the objective allows actions to go (the episode's `ceiling`, computed once at intake from the
               objective's words alone, AMENDMENTS A3)
  percept      the first look: the episode's `initial_digest` and its stored summary's entity count
  per step     what was wanted (the intention's verb and object), the prediction (how many expected things), the
               operation (level, operation kind, risk) or its refusal, the observation (the step's `after_digest`),
               the verdict and the channel that checked it, and the recovery rung taken next
  outcome      the episode's outcome, channel, reason and costs
  learned      what the routing record holds now for the (verb, level) pairs the episode performed (decayed counts:
               this is the record as it stands, not what this episode added), and the skills that name the episode as
               a source (none before migration 31)
  question     the pending question the task opened (scope `web:action:<task id>`, SPEC 6.5), if any
Without an id: the newest action task. An episode id explains its task's chain. A skill id is answered once skills
exist (migration 31); before that the answer says so.

trace(db, task_id) -> one dict per event of the task (16.4), with exactly TRACE_KEYS: fixed words, numbers, digests
and handles only, never text. An event names its phase in `detail.phase` (SPEC 8.8; the end events `completed`,
`partial`, `failed`, `cancelled` read as `done`); a field the event does not carry is filled from the step row it
names (level, device, operation, risk), else null. `trace_lines` renders it as JSON lines (`--trace`).

No sentence claims that anything improved; every id shown is a real row's.
"""

from __future__ import annotations

import json
import re

from . import observe, vocab
from .status import LEVEL_WORDS, number, plural, when

TRACE_KEYS = ("at", "phase", "step", "level", "device", "op", "risk", "predicates", "verdict", "channel", "failed",
              "unexpected", "error", "rung")
END_KINDS = ("completed", "partial", "failed", "cancelled")
OBJECT = 120
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ID = re.compile(r"(ne|nk)_[0-9a-f]{32}")

# One plain phrase per give-up reason and refusal (vocab.GIVE_UP_REASONS, vocab.REFUSALS).
REASON_WORDS = {
    "budget_steps": "the task's step budget was spent", "budget_seconds": "the task's time budget was spent",
    "budget_tokens": "the task's model budget was spent", "budget_rounds": "the task's rounds were spent",
    "refused_repeatedly": "three operations in a row were refused",
    "same_failure_twice": "the same operation failed its check twice",
    "ladder_exhausted": "every way to recover was tried", "no_plan": "no plan could be made from what was asked",
    "no_level": "no level could act there", "settings_unreadable": "the nervous settings could not be read",
    "halted": "you stopped every action", "grant_revoked": "the grant was revoked",
    "environment_lost": "the place to act in was lost", "model_unavailable": "the model could not be reached",
    "interrupted_action": "an operation was interrupted and is never run again by itself",
    "cancelled": "the task was cancelled", "no_grant": "no grant allows acting there",
    "grant_expired": "the grant has expired", "device_not_granted": "no grant names that device",
    "origin_not_granted": "no grant allows a task from where this one came",
    "out_of_scope": "the target is outside every grant", "verb_not_in_plan": "the plan has no such step",
    "how_not_in_verb": "that kind of action does not belong to the step",
    "value_not_in_plan": "the value did not come from what was asked",
    "risk_above_verb": "the step's kind allows less than that",
    "risk_above_objective": "what was asked allows less than that",
    "risk_above_grant": "the grant allows less than that",
    "network_not_granted": "the grant does not allow the network",
    "live_session_not_granted": "the grant does not allow your live session",
    "budget_task": "the task's budget was spent", "budget_day": "the day's budget of the grant was spent",
    "level_unavailable": "the level could not act on your machine",
    "sandbox_unavailable": "the sandbox could not run on your machine",
    "secret_unknown": "the secret named is not stored", "secret_not_granted": "the grant does not list that secret",
}
OUTCOME_WORDS = {"verified": "done and checked", "unverified": "done but not checked", "failed": "not done",
                 "refused": "refused, nothing was done", "cancelled": "stopped as you asked",
                 "exhausted": "stopped before finishing"}
CHANNEL_WORDS = {"independent": "checked another way", "same_channel": "checked in the same place the action used",
                 "none": "not checked"}
RUNG_WORDS = {"retry_same": "tried once more", "switch_level": "tried another level",
              "reperceive": "looked again first", "replan": "made a new plan", "give_up": "gave up"}
RESULT_WORDS = {"error": "the operation did not complete", "not_performed": "the operation was not performed",
                "performing": "the operation was under way when the record ends; nothing says how it ended"}

TASK = "Task TASK (STATUS): OBJECTIVE"
EPISODE = "Episode EPISODE in KIND on DEVICE; what was asked allows at most RISK."
REFLEX = "Episode EPISODE ran skill SKILL without the model."
FIRST_LOOK = "First look: ENTITIES seen (percept DIGEST)."
FIRST_LOOK_GONE = "First look: percept DIGEST (its summary is no longer kept)."
STEP = "Step NUMBER: wanted to VERB 'OBJECT'; "
STEP_REFUSED = "refused: REASON; nothing was done."
STEP_DONE = "acted through LEVEL (OP, RISK); expected EXPECTED; HELD; CHANNEL"
LOOKED_AGAIN = "; looked again (percept DIGEST)"
UNEXPECTED = "; UNEXPECTED"
NEXT = "; next: RUNG"
OUTCOME = "Outcome: OUTCOMEHOWWHY; STEPS, CALLS, TOKENS, RECOVERIES, SECONDS s."
RUNNING = "Outcome: not settled yet; the episode is still running."
LEARNED = "What the routing record holds now for these levels (recent results weigh more): LINES."
LEARNED_LINE = "VERB through LEVEL: OPS, PASSED passed, FAILED failed"
LEARNED_NONE = "Nothing was added to the routing record: no operation was performed."
LEARNED_EMPTY = "The routing record holds nothing for these levels."
SKILL_FROM = "Skills made from this episode: SKILLS."
SKILL_NONE = "No skill was made from this episode."
QUESTION_OPEN = "Question QUESTION is open for you (since WHEN)."
QUESTION_DONE = "Question QUESTION was answered at WHEN."
QUESTION_NONE = "No question was opened."
NO_EPISODE = "No episode is recorded for this task."
NO_TASK = "No action task yet: nothing to explain."
NO_SKILLS = "Skills are not part of this version yet: no skill can be explained."
TEMPLATES = (TASK, EPISODE, REFLEX, FIRST_LOOK, FIRST_LOOK_GONE, STEP, STEP_REFUSED, STEP_DONE, LOOKED_AGAIN,
             UNEXPECTED, NEXT, OUTCOME, RUNNING, LEARNED, LEARNED_LINE, LEARNED_NONE, LEARNED_EMPTY, SKILL_FROM,
             SKILL_NONE,
             QUESTION_OPEN, QUESTION_DONE, QUESTION_NONE, NO_EPISODE, NO_TASK, NO_SKILLS)


class Unknown(LookupError):
    """The id names nothing explain can read (one plain sentence)."""


def short(digest) -> str:
    return (digest or "")[:16]


def cut(text, n=OBJECT) -> str:
    text = " ".join(str(text or "").split())
    return text if len(text) <= n else text[: n - 1] + "…"


def _held(step) -> str:
    k, failed = len(step["predicates"]), len(step["failed"])
    if step["verdict"] == "unknown":
        return "could not be checked"
    if step["verdict"] == "pass":
        return f"{k} of {k} held" if k else "the check passed"
    return f"{failed} of {k} did not hold" if k else "the check failed"


def step_sentence(step) -> str:
    intention = step["intention"]
    head = (STEP.replace("NUMBER", str(step["n"])).replace("VERB", str(intention.get("verb", "act")))
            .replace("OBJECT", cut(intention.get("object", ""), 80)))
    if step["decision"] == "refused":
        return head + STEP_REFUSED.replace("REASON", REASON_WORDS.get(step["refusal"], step["refusal"]))
    if step["result"] != "performed":
        body = (STEP_DONE.split(";")[0].replace("LEVEL", LEVEL_WORDS[step["level"]]).replace("OP", step["op"])
                .replace("RISK", vocab.RISK_WORDS[step["risk"]]) + "; " + RESULT_WORDS[step["result"]])
    else:
        body = (STEP_DONE.replace("LEVEL", LEVEL_WORDS[step["level"]]).replace("OP", step["op"])
                .replace("RISK", vocab.RISK_WORDS[step["risk"]])
                .replace("EXPECTED", plural(len(step["predicates"]), "thing"))
                .replace("HELD", _held(step)).replace("CHANNEL", CHANNEL_WORDS[step["channel"]]))
    if step["after_digest"]:
        body += LOOKED_AGAIN.replace("DIGEST", short(step["after_digest"]))
    if step["unexpected"]:
        body += UNEXPECTED.replace("UNEXPECTED", plural(step["unexpected"], "unexpected change"))
    if step["recovery"]:
        body += NEXT.replace("RUNG", RUNG_WORDS[step["recovery"]])
    return head + body + "."


def _episode_lines(db, ep) -> tuple[dict, list]:
    lines = []
    if ep["reflex"] and ep["skill_id"]:
        lines.append(REFLEX.replace("EPISODE", ep["id"]).replace("SKILL", ep["skill_id"]))
    lines.append(EPISODE.replace("EPISODE", ep["id"]).replace("KIND", ep["environment"])
                 .replace("DEVICE", "your machine" if ep["device"] == "home" else "device " + ep["device"])
                 .replace("RISK", vocab.RISK_WORDS[ep["ceiling"]]))
    first = observe.percept(db, ep["initial_digest"])
    lines.append(FIRST_LOOK.replace("ENTITIES", plural(first["entities"], "thing")).replace(
        "DIGEST", short(ep["initial_digest"])) if first else FIRST_LOOK_GONE.replace("DIGEST", short(
            ep["initial_digest"])))
    rows = observe.steps(db, ep["id"])
    lines += [step_sentence(s) for s in rows]
    if ep["outcome"] is None:
        lines.append(RUNNING)
    else:
        why = "" if not ep["reason"] else ", " + REASON_WORDS.get(ep["reason"], ep["reason"])
        how = "" if ep["channel"] in (None, "none") else " (" + CHANNEL_WORDS[ep["channel"]] + ")"
        lines.append(OUTCOME.replace("OUTCOME", OUTCOME_WORDS[ep["outcome"]]).replace("HOW", how)
                     .replace("WHY", why).replace("STEPS", plural(ep["steps"], "step"))
                     .replace("CALLS", plural(ep["model_calls"], "model call"))
                     .replace("TOKENS", plural(ep["tokens"], "token"))
                     .replace("RECOVERIES", plural(ep["recoveries"], "recovery", "recoveries"))
                     .replace("SECONDS", f"{ep['seconds']:.1f}"))
    pairs = list(dict.fromkeys((s["intention"].get("verb"), s["level"]) for s in rows
                               if s["decision"] == "allowed" and s["result"] in ("performed", "error")))
    routes = observe.routes_for(db, ep["environment"], pairs, ep["device"])
    if routes:
        lines.append(LEARNED.replace("LINES", "; ".join(
            LEARNED_LINE.replace("VERB", r["verb"]).replace("LEVEL", LEVEL_WORDS[r["level"]])
            .replace("PASSED", number(r["passed"])).replace("FAILED", number(r["failed"]))
            .replace("OPS", plural(r["operations"], "operation")) for r in routes)))
    else:
        lines.append(LEARNED_EMPTY if pairs else LEARNED_NONE)
    made = observe.skills_from(db, ep["id"])
    lines.append(SKILL_FROM.replace("SKILLS", ", ".join(f"{k['id']} ({k['state']})" for k in made)) if made
                 else SKILL_NONE)
    out = {"episode": ep, "steps": rows, "routes": routes, "skills": made,
           "percept": first}
    return out, lines


def resolve(db, ident):
    """(task row, episode id or None) for `ident`, or Unknown."""
    if ident is None:
        row = observe.latest_act_task(db)
        return row, None
    if _UUID.fullmatch(ident):
        row = observe.task(db, ident)
        if row is None:
            raise Unknown(f"no task {ident}")
        if row["mode"] != "act":
            raise Unknown(f"{ident} is a research task, not an action: `nsf web status {ident}` explains it")
        return row, None
    match = _ID.fullmatch(ident)
    if match and match.group(1) == "nk":
        if not observe.present(db, "nervous_skills"):
            raise Unknown(NO_SKILLS)
        raise Unknown("explaining a skill is `nsf nervous skills`")
    if match:
        ep = observe.episode(db, ident)
        if ep is None:
            raise Unknown(f"no episode {ident}")
        row = observe.task(db, ep["task_id"]) if ep["task_id"] else None
        return row, ep["id"]
    raise Unknown(f"{ident} is not a task id (uuid), an episode id (ne_…) or a skill id (nk_…)")


def explain(db, ident: str | None, now: float, *, name: str | None = None) -> tuple[dict, list]:
    """The rows (for `--json`) and the sentences of the causal chain (module doc). Unknown when `ident` names
    nothing explain can read. `name`: the agent's chosen name (no sentence here holds a token today)."""
    row, only = resolve(db, ident)
    if row is None and only is None:
        return {"task": None}, [NO_TASK]
    lines, out = [], {"task": row, "episodes": [], "question": None}
    if row is not None:
        lines.append(TASK.replace("TASK", row["id"]).replace("STATUS", row["status"])
                     .replace("OBJECTIVE", cut(row["objective"])) + ("" if cut(row["objective"]).endswith(".")
                                                                     else "."))
    episodes = [observe.episode(db, only)] if only else observe.episodes_of(db, row["id"])
    if not episodes:
        lines.append(NO_EPISODE)
    for ep in episodes:
        part, said = _episode_lines(db, ep)
        out["episodes"].append(part)
        lines += said
    if row is not None:
        asked = observe.question(db, row["id"])
        out["question"] = asked
        if asked is None:
            lines.append(QUESTION_NONE)
        else:
            said, at = (QUESTION_OPEN, asked["created_at"]) if asked["resolved_at"] is None else \
                (QUESTION_DONE, asked["resolved_at"])
            lines.append(said.replace("QUESTION", f"#{asked['id']}").replace("WHEN", when(at)))
    return out, lines


def trace(db, task_id: str) -> list[dict]:
    """One dict per event of the task (SPEC 16.4), with exactly TRACE_KEYS (module doc)."""
    by_step = {}
    for ep in observe.episodes_of(db, task_id):
        for s in observe.steps(db, ep["id"]):
            by_step.setdefault(s["n"], s)
    out = []
    for event in observe.events(db, task_id):
        d = event["detail"]
        step_n = d.get("step") if isinstance(d.get("step"), int) and not isinstance(d.get("step"), bool) else None
        step = by_step.get(step_n, {})
        phase = d.get("phase") if d.get("phase") in vocab.LOOP_PHASES else "done" if event["kind"] in END_KINDS \
            else None
        item = {"at": event["at"], "phase": phase, "step": step_n}
        for key, column in (("level", "level"), ("device", "device"), ("op", "op"), ("risk", "risk")):
            value = d.get(key)
            item[key] = value if isinstance(value, str) else step.get(column)
        for key in ("predicates", "failed", "unexpected"):
            value = d.get(key)
            item[key] = value if isinstance(value, int) and not isinstance(value, bool) else None
        for key, words in (("verdict", vocab.VERDICTS), ("channel", vocab.CHANNELS), ("rung", vocab.RECOVERY_RUNGS)):
            item[key] = d.get(key) if d.get(key) in words else None
        error = d.get("error")
        item["error"] = error if isinstance(error, (str, int)) and not isinstance(error, bool) else None
        out.append({k: item[k] for k in TRACE_KEYS})
    return out


def trace_lines(db, task_id: str) -> list[str]:
    return [json.dumps(item, sort_keys=False, separators=(",", ":"), allow_nan=False) for item in trace(db, task_id)]


__all__ = ["CHANNEL_WORDS", "OUTCOME_WORDS", "REASON_WORDS", "RUNG_WORDS", "TEMPLATES", "TRACE_KEYS", "Unknown",
           "explain", "resolve", "step_sentence", "trace", "trace_lines"]
