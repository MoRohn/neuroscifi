"""The sentences of `nsf nervous explain [TASK | EPISODE | SKILL]` (NERVOUS SPEC 16.3) and the trace of 16.4: the
causal chain of an action task, from its stored rows and real ids only (nervous/observe.py).

explain(db, ident, now, *, name=None) -> (the rows as one object, the sentences). The chain, in order:
  objective    the task's own words (web_tasks.objective, cut to 120 characters) and its status
  ceiling      how far the objective allows actions to go (the episode's `ceiling`, computed once at intake from the
               objective's words alone, AMENDMENTS A3)
  percept      the first look: the episode's `initial_digest` and its stored summary's entity count
  per step     what was wanted (the intention's verb and object), the prediction (how many expected things), the
               operation (level, operation kind, risk) or its refusal (a removal not classified irreversible "moved
               to the trash", lane N18), the observation (the step's `after_digest`),
               the verdict and the channel that checked it, and the recovery rung taken next
  outcome      the episode's outcome, channel, reason and costs
  learned      what the routing record holds now for the (verb, level) pairs the episode performed (decayed counts:
               this is the record as it stands, not what this episode added), and the skills that name the episode as
               a source
  checked      what the final check read (ruling R-12: each passed goal predicate and what it rests on: read back
               after the action, only the text that was written, only the action's own answer, or already so before),
               from the task's last `verify` decision event; a goal that passed on no read-back is "done, not
               independently checked"; then (ruling R-18) each relation of the goal code could not check, and why
  question     the pending question the task opened (scope `web:action:<task id>`, SPEC 6.5), if any
  foresight    (PREDICTIVE) what foresight checked after an update only the service acknowledged, why it paused before
               repeating one, and what stays uncertain: report.foresight_words of the facts the task's report keeps
Without an id: the newest action task. An episode id explains its task's chain. A skill id is answered by
`nsf nervous skill ID` (cli_skills.py); a file older than skills (migration 31) says it holds none.

trace(db, task_id) -> one dict per event of the task (16.4), with exactly TRACE_KEYS: fixed words, numbers, digests
and handles only, never text. An event names its phase in `detail.phase` (SPEC 8.8; the end events `completed`,
`partial`, `failed`, `cancelled` read as `done`); a field the event does not carry is filled from the step row it
names (level, device, operation, risk), else null. `trace_lines` renders it as JSON lines (`--trace`).

No sentence claims that anything improved; every id shown is a real row's.
"""

from __future__ import annotations

import json
import re

from . import observe, report, vocab, words
from .status import LEVEL_WORDS, number, plural, when

TRACE_KEYS = ("at", "phase", "step", "level", "device", "op", "risk", "predicates", "verdict", "channel", "failed",
              "unexpected", "error", "rung")
END_KINDS = ("completed", "partial", "failed", "cancelled")
OBJECT = 120
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
_ID = re.compile(r"(ne|nk)_[0-9a-f]{32}")

# One plain phrase per reason word: the one table (nervous/words.py), also read by report.py
REASON_WORDS = words.REASON_WORDS
OUTCOME_WORDS = words.OUTCOME_WORDS              # v1 N2: one table with `nsf nervous status`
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
TRASHED = "; moved to the trash (the .nervous-trash folder inside the allowed folder), from where it can be put back"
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
REPORT = "The task's report says: TEXT"                  # v1 N2: the history says what the report says
NO_EPISODE = "No episode is recorded for this task."
NO_TASK = "No action task yet: nothing to explain."
NO_SKILLS = "This file was made before skills existed: it holds no skill to explain."
SKILL_ELSEWHERE = "A skill is explained by `nsf nervous skill ID`."
CHECKED = "What the final check read: CLAIMS."
NOT_CHECKED = "Not checked: ITEMS."                       # ruling R-18
UNCHECKED = words.NOT_INDEPENDENT
TEMPLATES = (TASK, EPISODE, REFLEX, FIRST_LOOK, FIRST_LOOK_GONE, STEP, STEP_REFUSED, STEP_DONE, LOOKED_AGAIN, TRASHED,
             UNEXPECTED, NEXT, OUTCOME, RUNNING, LEARNED, LEARNED_LINE, LEARNED_NONE, LEARNED_EMPTY, SKILL_FROM,
             SKILL_NONE,
             QUESTION_OPEN, QUESTION_DONE, QUESTION_NONE, NO_EPISODE, NO_TASK, NO_SKILLS, SKILL_ELSEWHERE, CHECKED,
             NOT_CHECKED, REPORT)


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


def step_sentence(step, *, schema: bool = False, unstated: bool = False) -> str:
    """One step in plain words; `schema` (v1 N2): a refusal of arguments that fail the tool's input schema (n1, stored
    with the step word `value_not_in_plan`), said in its own words; `unstated` (D-P5): a service tool refused for its
    risk because the permission states none, said with how to state it."""
    intention = step["intention"]
    head = (STEP.replace("NUMBER", str(step["n"])).replace("VERB", str(intention.get("verb", "act")))
            .replace("OBJECT", cut(intention.get("object", ""), 80)))
    if step["decision"] == "refused":
        said = words.SCHEMA_REFUSED if schema and step["refusal"] == "value_not_in_plan" else \
            words.TOOL_RISK_REFUSED if unstated and step["refusal"].startswith("risk_above_") else \
            REASON_WORDS.get(step["refusal"], step["refusal"])
        return head + STEP_REFUSED.replace("REASON", said)
    if step["result"] != "performed":
        body = (STEP_DONE.split(";")[0].replace("LEVEL", LEVEL_WORDS[step["level"]]).replace("OP", step["op"])
                .replace("RISK", vocab.RISK_WORDS[step["risk"]]) + "; " + RESULT_WORDS[step["result"]])
    else:
        body = (STEP_DONE.replace("LEVEL", LEVEL_WORDS[step["level"]]).replace("OP", step["op"])
                .replace("RISK", vocab.RISK_WORDS[step["risk"]])
                .replace("EXPECTED", plural(len(step["predicates"]), "thing"))
                .replace("HELD", _held(step)).replace("CHANNEL", CHANNEL_WORDS[step["channel"]]))
        if step["op"] == "remove_path" and step["risk"] != "irreversible":      # N18: to the trash, said so
            body += TRASHED
    if step["after_digest"]:
        body += LOOKED_AGAIN.replace("DIGEST", short(step["after_digest"]))
    if step["unexpected"]:
        body += UNEXPECTED.replace("UNEXPECTED", plural(step["unexpected"], "unexpected change"))
    if step["recovery"]:
        body += NEXT.replace("RUNG", RUNG_WORDS[step["recovery"]])
    return head + body + "."


def _claims(db, task_id) -> tuple[list | None, list]:
    """(the claims, the relations not checked) of the task's last goal check (its last `verify` decision event that
    holds claims); (None, []) when there is none."""
    if not task_id:
        return None, []
    for event in reversed(observe.events(db, task_id)):
        d = event["detail"]
        if event["kind"] == "decision" and d.get("phase") == "verify" and isinstance(d.get("claims"), list):
            unchecked = d.get("not_checked") if isinstance(d.get("not_checked"), list) else []
            return ([c for c in d["claims"] if isinstance(c, dict) and c.get("evidence") in vocab.EVIDENCE],
                    [c for c in unchecked if isinstance(c, dict) and c.get("why") in vocab.NOT_CHECKED])
    return None, []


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
    schema = {e["detail"].get("step") for e in observe.events(db, ep["task_id"]) if ep["task_id"]
              and e["kind"] == "decision" and e["detail"].get("why") == "arguments"} if ep["task_id"] else set()
    unstated = {e["detail"].get("step") for e in observe.events(db, ep["task_id"]) if ep["task_id"]
                and e["kind"] == "decision" and e["detail"].get("why") == words.TOOL_RISK_REASON} \
        if ep["task_id"] else set()
    lines += [step_sentence(s, schema=s["n"] in schema, unstated=s["n"] in unstated) for s in rows]
    if ep["outcome"] is None:
        lines.append(RUNNING)
    claims, not_checked = _claims(db, ep["task_id"]) if ep["outcome"] is not None else (None, [])
    if ep["outcome"] not in ("verified", "unverified"):
        claims = None
    if ep["outcome"] is not None:
        why = "" if not ep["reason"] else ", " + REASON_WORDS.get(ep["reason"], ep["reason"])
        how = "" if ep["channel"] in (None, "none") else " (" + CHANNEL_WORDS[ep["channel"]] + ")"
        said = OUTCOME_WORDS[ep["outcome"]]
        if ep["outcome"] == "unverified" and claims and not any(c["evidence"] == "read_back" for c in claims):
            said = UNCHECKED                                  # R-12: the goal passed on no read-back
        lines.append(OUTCOME.replace("OUTCOME", said).replace("HOW", how)
                     .replace("WHY", why).replace("STEPS", plural(ep["steps"], "step"))
                     .replace("CALLS", plural(ep["model_calls"], "model call"))
                     .replace("TOKENS", plural(ep["tokens"], "token"))
                     .replace("RECOVERIES", plural(ep["recoveries"], "recovery", "recoveries"))
                     .replace("SECONDS", f"{ep['seconds']:.1f}"))
        if claims:
            lines.append(CHECKED.replace("CLAIMS", "; ".join(words.check_words(c) for c in claims)))
        if not_checked:                                       # R-18: what code could not check, and why
            lines.append(NOT_CHECKED.replace("ITEMS", "; ".join(words.not_checked_words(c) for c in not_checked)))
    pairs =list(dict.fromkeys((s["intention"].get("verb"), s["level"]) for s in rows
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
           "percept": first, "checked": claims or []}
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
        raise Unknown(SKILL_ELSEWHERE.replace("ID", ident))
    if match:
        ep = observe.episode(db, ident)
        if ep is None:
            raise Unknown(f"no episode {ident}")
        row = observe.task(db, ep["task_id"]) if ep["task_id"] else None
        return row, ep["id"]
    raise Unknown(f"{ident} is not a task id (uuid), an episode id (ne_…) or a skill id (nk_…)")


def foresight_facts(db, task_id: str) -> list:
    """PREDICTIVE: the facts foresight's consumer kept in a finished action task's report (`action.foresight` of
    `web_tasks.result`), or none."""
    if not observe.present(db, "web_tasks"):
        return []
    row = db.execute("SELECT json_extract(result, '$.action.foresight') FROM web_tasks WHERE id=? AND "
                     "json_valid(result)", (task_id,)).fetchone()
    try:
        facts = json.loads(row[0]) if row and isinstance(row[0], str) else []
    except ValueError:
        return []
    return [f for f in facts if isinstance(f, dict)] if isinstance(facts, list) else []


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
    said = observe.report_text(db, row["id"]) if row is not None else None
    if said:
        lines.append(REPORT.replace("TEXT", said))
    if row is not None:
        asked = observe.question(db, row["id"])
        out["question"] = asked
        if asked is None:
            lines.append(QUESTION_NONE)
        else:
            said, at = (QUESTION_OPEN, asked["created_at"]) if asked["resolved_at"] is None else \
                (QUESTION_DONE, asked["resolved_at"])
            lines.append(said.replace("QUESTION", f"#{asked['id']}").replace("WHEN", when(at)))
        lines += report.foresight_words(foresight_facts(db, row["id"]), name)   # PREDICTIVE (module doc)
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
        for key, allowed in (("verdict", vocab.VERDICTS), ("channel", vocab.CHANNELS), ("rung", vocab.RECOVERY_RUNGS)):
            item[key] = d.get(key) if d.get(key) in allowed else None
        error = d.get("error")
        item["error"] = error if isinstance(error, (str, int)) and not isinstance(error, bool) else None
        out.append({k: item[k] for k in TRACE_KEYS})
    return out


def trace_lines(db, task_id: str) -> list[str]:
    return [json.dumps(item, sort_keys=False, separators=(",", ":"), allow_nan=False) for item in trace(db, task_id)]


__all__ = ["CHANNEL_WORDS", "OUTCOME_WORDS", "REASON_WORDS", "RUNG_WORDS", "TEMPLATES", "TRACE_KEYS", "Unknown",
           "explain", "resolve", "step_sentence", "trace", "trace_lines"]
