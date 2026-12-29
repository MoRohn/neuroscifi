"""What growth asks of the procedural record: which classes of request could become a skill, and the four things done for
one (CONTINUAL, spec 4.2). It is the only module of nervous that growth/ imports, it imports nothing of growth's, and it
adds no rule: induction, trials, the floor and the gate are those of skills.py, trials.py and instance/learning_gate.py.

- `needs`: the classes with at least skill_k usable lessons (`skills.candidates`), with the lessons not yet drawn on when
  a skill of the class is in use.
- `gaps`: the verified requests that no one skill in use does and several together do (compose.py).
- `build`, `combine`, `trial`, `promote`, `retest`: one step each. No model, no network, no real place. Every write asks
  `guard(db, operations)` in its own transaction: the caller's lease, and for a sandbox trial the day's total. A guard
  that raises leaves nothing written.
- `effect`: what requests did, as one word of EFFECTS: all that growth's look outside is ever told of them.
- `built`, `combined`, `tried`, `unmet`, `in_use`: what the record says was already done, for a step that was interrupted.
"""
from __future__ import annotations

from ..instance.errors import Conflict
from . import compose, config, consolidate, record, skills, trials, vocab

WAITING = ("proposed", "eligible")                  # a version that has not been decided on
_REFUSALS = ("refused_source", "no_sandbox_trials", "component_inactive", "component_unsupported", "incomplete_run",
             "duplicate")                           # the words `skills.promote` starts a refusal with
_READS = ("read_file", "list_dir")
GAP_DAYS, GAPS = 90, 32                             # how old, and how many of the newest, requests `gaps` looks at
EFFECTS = ("move_path", "make_dir", "remove_path", *vocab.DERIVED_CONTENT)


class Spent(Exception):
    """The day's total of sandbox operations does not take the trial."""


def why_not(db, now: float) -> str | None:
    """Why nothing may be learned now, as a word: no live grant, settings that cannot be read, halted, or an action task
    queued or acting."""
    return consolidate.why_not(db, now) or ("act_task" if consolidate.acting(db) else None)


def in_use(db, lineage: str) -> dict | None:
    return next(iter(record.skills(db, state="active", lineage=lineage)), None)


def serving(db, environment: str, intent_class: str, env_class: str) -> str | None:
    """The id of the skill in use for a class."""
    return (in_use(db, skills.lineage_of(environment, intent_class, env_class)) or {}).get("id")


def reason(db, skill_id: str) -> str:
    """The word a skill's state was given for."""
    return record.skill(db, skill_id)["reason"]


def needs(db, now: float, owner=lambda episode: None) -> list[dict]:
    """The classes a skill could be drawn from: {environment, env_class, intent_class, verbs, episodes, skill, owner}.
    `skill`: the id of the one in use, and then `episodes` are the lessons that came after it and are not among its
    sources. `owner`: whose a lesson is, any word; lessons of two owners are never counted together."""
    cfg = config.load(db).config
    k, out = max(skills.MIN_SOURCES, int(cfg.skill_k)), []
    for intent_class, env_class in skills.due(db, cfg):
        owned = {}
        for found in skills.candidates(db, intent_class, env_class, k):
            lesson = record.episode(db, found["id"])
            owned.setdefault(owner(lesson), []).append(lesson)
        for whose, lessons in owned.items():
            if len(lessons) < k:
                continue
            need = {"environment": lessons[0]["environment"], "env_class": env_class, "intent_class": intent_class,
                    "verbs": sorted(set(lessons[0]["verbs"])), "skill": None, "owner": whose}
            active = in_use(db, skills.lineage_of(need["environment"], intent_class, env_class))
            if active is not None:
                drawn = set(record.skill_sources(db, active["id"]))
                lessons = [e for e in lessons if e["id"] not in drawn and e["finished_at"] > active["created_at"]]
                need["skill"] = active["id"]
            if lessons:
                out.append(need | {"episodes": [e["id"] for e in lessons]})
    return out


def requests(db, intent_class: str, env_class: str, since: float) -> list[dict]:
    """The class's finished requests since then: which, when, how long, how many model calls, by a skill or not, verified
    or not."""
    return [dict(zip(("id", "at", "seconds", "calls", "reflex", "verified"), r)) for r in db.execute(
        "SELECT id, finished_at, max(finished_at-started_at, 0), model_calls, reflex, outcome='verified' FROM "
        "nervous_episodes WHERE intent_class=? AND env_class=? AND device='home' AND finished_at>=? ORDER BY finished_at",
        (intent_class, env_class, since))]


def effect(db, episode_ids) -> str | None:
    """The one word of EFFECTS for what every one of these requests did, from the closed words of their records; None when
    they did several things, something else, or cannot be read."""
    did = set()
    for episode_id in episode_ids:
        ep = record.episode(db, episode_id)
        found = skills.material(db, ep) if ep is not None else None
        if found is None:
            return None
        did |= {g["p"] for g in found["plan"].get("goal") or () if g.get("p") in vocab.DERIVED_CONTENT} or {
            step["op"] for step in found["steps"] if step["op"] not in _READS}
    return next((word for word in EFFECTS if did == {word}), None)


def needed(db) -> dict:
    """What the gate will ask of a skill: the fewest trials that can reach the floor, and the floor."""
    cfg = config.load(db).config
    return {"trials": trials.needed(cfg.promotion_floor, cfg.trial_variants), "floor": cfg.promotion_floor}


# ---- induction -------------------------------------------------------------------------------------------------------

def built(db, environment: str, intent_class: str, env_class: str) -> str | None:
    """The newest version of the class that waits to be tried or decided."""
    rows = [r for r in record.skills(db, lineage=skills.lineage_of(environment, intent_class, env_class))
            if r["state"] in WAITING and r["body"] is not None]
    return max(rows, key=lambda r: r["version"])["id"] if rows else None


class _Mixed(Exception):
    """A skill would rest on a lesson that is not the need's."""


def build(db, environment: str, intent_class: str, env_class: str, now: float, guard,
          usable=lambda episode_id: True) -> tuple[str | None, str]:
    """(the skill induced, or the version already waiting when the lessons give nothing new, or None; skills.WORDS).
    `usable`: which lessons may teach it. Nothing is made that rests on another, an earlier version's included."""
    k = max(skills.MIN_SOURCES, int(config.load(db).config.skill_k))
    try:
        with record.transaction(db):
            guard(db, 0)
            asked = {}                              # (each wording alone, as skills.induce has them)
            for lesson in skills.candidates(db, intent_class, env_class, k):
                if usable(lesson["id"]):
                    asked.setdefault(lesson["asked"], []).append(lesson)
            done = [skills._induce(db, lessons, intent_class, env_class, now, k)
                    for lessons in asked.values() if len(lessons) >= k]
            made = [d["skill"] for d in done if d["skill"] is not None]
            if not all(usable(e) for skill_id in made for e in record.skill_sources(db, skill_id)):
                raise _Mixed()
            return (made[0] if made else built(db, environment, intent_class, env_class),
                    "induced" if made else done[0]["word"] if done else "not_enough")
    except _Mixed:
        return None, "not_enough"


# ---- composition -----------------------------------------------------------------------------------------------------

def _asked(db, episode_id: str) -> tuple[dict, list] | None:
    """(episode, goal) of a verified request that no skill carried, or None for one that may not teach."""
    ep = record.episode(db, episode_id)
    if ep is None or ep["reflex"] or (ep["outcome"], ep["channel"]) != ("verified", skills.SOURCE_CHANNEL):
        return None
    goal = (skills._plan_of(db, ep["task_id"]) or {}).get("goal") or []
    if len(goal) < 2 or skills.material(db, ep) is None or skills._taken_back(db, ep)(ep["id"]):
        return None
    return ep, goal


def _alone(db, ep: dict, goal: list) -> str | None:
    """The skill in use that does the whole of a request by itself."""
    return next((r["id"] for r in record.skills(db, state="active", environment=ep["environment"], env_class=ep["env_class"])
                 if r["body"] is not None and skills.goal_bindings(r["body"], goal)), None)


def _together(db, ep: dict, goal: list):
    """What the skills in use make of a request: a composite body that rests on the request too, so that a forget of it
    takes the composite along, or a compose.Refusal."""
    out = compose.compose(db, goal, ep["environment"], ep["env_class"])
    return dict(out, sources=list(dict.fromkeys([*out["sources"], ep["id"]]))) if isinstance(out, dict) else out


def gaps(db, now: float, owner=lambda episode: None) -> list[dict]:
    """The recent verified requests that skills in use do together and none does alone, as `needs` gives a class, with
    `skills`: the components. Lessons of two owners are never put together: the components' are all the request's."""
    out = []
    if sum(r["environment"] in skills.GOAL_PLACES for r in record.skills(db, state="active")) < 2:
        return out
    marks = ",".join("?" * len(skills.GOAL_PLACES))
    for (episode_id,) in db.execute(
            f"SELECT id FROM nervous_episodes WHERE outcome='verified' AND channel=? AND reflex=0 AND device='home' AND "
            f"environment IN ({marks}) AND finished_at>=? ORDER BY finished_at DESC, rowid DESC LIMIT ?",
            (skills.SOURCE_CHANNEL, *skills.GOAL_PLACES, now - GAP_DAYS * 86400, GAPS)).fetchall():
        asked = _asked(db, episode_id)
        body = _together(db, *asked) if asked and _alone(db, *asked) is None else None
        if not isinstance(body, dict):
            continue
        ep, whose = asked[0], owner(asked[0])
        if all(owner(record.episode(db, e)) == whose for e in body["sources"]):
            out.append({"environment": ep["environment"], "env_class": ep["env_class"], "intent_class": ep["intent_class"],
                        "verbs": sorted(set(ep["verbs"])), "episodes": [episode_id], "owner": whose,
                        "skills": sorted({pin["skill"] for pin in body["uses"]})})
    return out


def _newest(db, episode_ids) -> tuple[dict, list] | None:
    return next((a for a in (_asked(db, e) for e in reversed(episode_ids)) if a), None)


def combination(db, episode_ids) -> tuple[str | None, str | None, list[str]]:
    """(the skill in use that already does these requests, why they cannot be composed, the components), by the newest of
    them; the word is None when they can be."""
    asked = _newest(db, episode_ids)
    if asked is None:
        return None, "not_enough", []
    alone, body = _alone(db, *asked), _together(db, *asked)
    return (alone, None, list(dict.fromkeys(pin["skill"] for pin in body["uses"]))) if isinstance(body, dict) else \
        (alone, body.word, [])


def combine(db, episode_ids, now: float, guard, usable=lambda episode_id: True) -> tuple[str | None, str]:
    """(the composite proposed for these requests, or the version of it already waiting, or None; a word: `induced`, one of
    compose.WORDS, `not_enough`, `same_body`, or `evidence` when its components' lessons give no place to try it in)."""
    with record.transaction(db):
        guard(db, 0)
        asked = _newest(db, episode_ids)
        body = _together(db, *asked) if asked else None
        if not isinstance(body, dict):
            return None, body.word if body else "not_enough"
        if not all(usable(e) for e in body["sources"]):
            return None, "not_enough"
        if not compose.bases(db, body):
            return None, "evidence"
        made = skills.propose(db, body, now) or _waiting(db, body)
        return made, "induced" if made else "same_body"


def combined(db, episode_ids) -> str | None:
    """The composite for these requests that waits to be tried or decided."""
    asked = _newest(db, episode_ids)
    body = _together(db, *asked) if asked else None
    return _waiting(db, body) if isinstance(body, dict) else None


def _waiting(db, body: dict) -> str | None:
    digest = skills.digest_of(body)
    return next((r["id"] for r in record.skills(db, lineage=compose.lineage_of2(body)) if r["state"] in WAITING
                 and r["body"] is not None and r["body_digest"] == digest), None)


# ---- trials ----------------------------------------------------------------------------------------------------------

def size(db, skill_id: str) -> int:
    """The operations one sandbox trial of the skill takes."""
    return len(record.skill(db, skill_id)["body"]["steps"])


def tried(db, skill_id: str) -> dict:
    """What is recorded of a skill's replays and sandbox trials, and its state."""
    row = record.skill(db, skill_id)
    return {"trials": row["trials_passed"] + row["trials_failed"], "passed": row["trials_passed"], "state": row["state"]}


def trial(db, skill_id: str, now: float, *, db_path, stop, guard, flavours=()) -> str:
    """Try a proposed skill until the interval rule decides or `stop()`, asked before each sandbox trial. Returns
    `decided`, `stopped`, `budget`, or why no trial can decide it: `replay_only` (its place cannot be copied) or
    `insufficient`. `flavours`: which of trials.FLAVOURS the first renamed variants take."""
    ended = []

    def halt() -> bool:
        if stop() or why_not(db, now):
            ended.append("stopped")
        return bool(ended)
    if record.skill(db, skill_id)["state"] != "proposed":
        return "decided"
    try:
        out = trials.evaluate(db, skill_id, now, db_path=db_path, stop=halt, guard=guard, flavours=flavours)
    except Spent:
        return "budget"
    if out["state"] != "proposed":
        return "decided"
    return ended[0] if ended else "replay_only" if out["evidence"]["replay_only"] else "insufficient"


# ---- the gate --------------------------------------------------------------------------------------------------------

def promote(db, skill_id: str, now: float, guard) -> tuple[str, str]:
    """Ask the learning gate and put the skill in use when it answers `automatic` and the validated rule holds:
    (promote | inactive | rejected, a fixed word). The question and the move are one transaction."""
    from ..instance import learning_gate as gate

    with record.transaction(db):
        guard(db, 0)
        row = record.skill(db, skill_id)
        if row["state"] == "active":
            return "promote", "validated"
        if row["state"] != "eligible":
            return "rejected", row["reason"]
        answer = gate.tier(db, gate.skill_change(db, row), now=now)
        if answer.tier != "automatic":
            return "inactive", answer.reason
        if (row["evidence"] or {}).get("replay_only"):
            return "inactive", "replay_only"
        try:
            skills.promote(db, skill_id, now, by="validated")
        except Conflict as no:
            word = str(no).split(":")[0]
            if word == "duplicate":
                record.add_review(db, skill_id, "near_duplicate", now)
            return "inactive", word if word in _REFUSALS else "not_home_only"
        return "promote", answer.reason


# ---- the delayed retest ----------------------------------------------------------------------------------------------

def unmet(db, skill_id: str) -> int:
    """The first sandbox variant a skill has not met."""
    return db.execute("SELECT count(*) FROM nervous_trials WHERE skill_id=? AND kind='sandbox'",
                      (skill_id,)).fetchone()[0]


def retest(db, skill_id: str, first: int, now: float, *, db_path, stop, guard) -> str:
    """Try a skill in use on the `trial_variants` variants from `first` on, each once however often this is called:
    `held`, `lost`, `stopped`, `budget`, or `unknown` when nothing can be tried (no lesson of it is held)."""
    row = record.skill(db, skill_id)

    def passed(trial_id):
        found = db.execute("SELECT passed FROM nervous_trials WHERE id=?", (trial_id,)).fetchone()
        return None if found is None else bool(found[0])
    for v in range(first, first + config.load(db).config.trial_variants):
        answer = passed(trials.sandbox_id(skill_id, v))
        if answer is None:
            if stop() or why_not(db, now):
                return "stopped"
            try:
                done = trials.sandbox(db, row, v, db_path, now, guard=guard)
            except Spent:
                return "budget"
            if done is None:
                return "unknown"
            answer = passed(done)
        if not answer:
            return "lost"
    return "held"


# ---- the day's total -------------------------------------------------------------------------------------------------

def room(db, day: str, cap: int) -> int:
    """The sandbox operations a local day still takes, over Rest, Sleep and the hourly pass."""
    return max(cap - record.trial_day(db, day)[0], 0)


def charge(db, day: str, operations: int, cap: int) -> None:
    """Count operations on the day, in the caller's transaction; Spent when they would pass `cap`."""
    if not record.charge_trial_day(db, day, operations, cap):
        raise Spent()
