"""What growth asks of the procedural record: which classes of request could become a skill, and the four things done for
one (CONTINUAL, spec 4.2). It is the only module of nervous that growth/ imports, it imports nothing of growth's, and it
adds no rule: induction, trials, the floor and the gate are those of skills.py, trials.py and instance/learning_gate.py.

- `needs`: the classes with at least skill_k usable lessons (`skills.candidates`), with the lessons not yet drawn on when
  a skill of the class is in use.
- `gaps`: the verified requests that no one skill in use does and several together do (compose.py).
- `build`, `combine`, `trial`, `promote`, `retest`: one step each. No model, no network, no real place. Every write asks
  `guard(db, operations)` in its own transaction: the caller's lease, and for a sandbox trial the day's total. A guard
  that raises leaves nothing written.
- `take_over`, `unproven`: what a version must show before it replaces one in use, asked on every path to the gate.
- `due_reviews`, `regression_set`, `review`: a skill in use looked at again, on what it must still do; the one place that
  stops one for what a review found, brings it back, retires it, joins two that do the same (`_joined`) or moves a
  composite to the versions in use of its parts (`_moved_on`).
- `effect`: what requests did, as one word of EFFECTS: all that growth's look outside is ever told of them.
- `built`, `combined`, `tried`, `unmet`, `in_use`: what the record says was already done, for a step that was interrupted.
"""
from __future__ import annotations

import itertools

from ..instance import store
from ..instance.errors import Conflict
from . import compose, config, consolidate, methods, predicates, record, skills, trials, vocab

WAITING = ("proposed", "eligible")                  # a version that has not been decided on
_REFUSALS = ("refused_source", "no_sandbox_trials", "component_inactive", "component_unsupported", "incomplete_run",
             "duplicate")                           # the words `skills.promote` starts a refusal with
_READS = ("read_file", "list_dir")
RULES = {"cover": methods.COVER, "variants": methods.VARIANTS}      # by the slot of growth they are the versions of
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


def in_use_for(db, environment: str, intent_class: str, env_class: str) -> dict | None:
    """The skill in use for a class."""
    return in_use(db, skills.lineage_of(environment, intent_class, env_class))


def taken_back(db):
    """(skill row, the lessons it was drawn from that the owner took back) of every skill out of use that has such."""
    of = {}
    for row in record.skills(db):
        of.setdefault(row["lineage"], []).append(row)
    for lineage, rows in of.items():
        refused = record.refused_sources(db, lineage)
        for row in rows:
            drawn = refused & set(record.skill_sources(db, row["id"]))
            if row["state"] != "active" and drawn:
                yield row, drawn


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

def built(db, environment: str, intent_class: str, env_class: str, usable=lambda episode_id: True) -> str | None:
    """The newest version of the class that waits to be tried or decided, of those that rest on `usable` lessons only."""
    rows = [r for r in record.skills(db, lineage=skills.lineage_of(environment, intent_class, env_class))
            if r["state"] in WAITING and r["body"] is not None and all(map(usable, record.skill_sources(db, r["id"])))]
    return max(rows, key=lambda r: r["version"])["id"] if rows else None


class _Mixed(Exception):
    """A skill would rest on a lesson that is not the need's."""


def build(db, environment: str, intent_class: str, env_class: str, now: float, guard,
          usable=lambda episode_id: True) -> tuple[str | None, str]:
    """(the skill induced, or the version already waiting when the lessons give nothing new, or None; skills.WORDS).
    `usable`: which lessons may teach it. Nothing is made or returned that rests on another, an earlier version's included."""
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
            return (made[0] if made else built(db, environment, intent_class, env_class, usable),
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


def _together(db, ep: dict, goal: list, cover: str = "goal_order"):
    """What the skills in use make of a request: a composite body that rests on the request too, so that a forget of it
    takes the composite along, or a compose.Refusal. `cover`: which of them are taken first (methods.COVER)."""
    out = compose.compose(db, goal, ep["environment"], ep["env_class"], rule=cover)
    return dict(out, sources=list(dict.fromkeys([*out["sources"], ep["id"]]))) if isinstance(out, dict) else out


def gaps(db, now: float, owner=lambda episode: None, *, cover: str = "goal_order") -> list[dict]:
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
        body = _together(db, *asked, cover) if asked and _alone(db, *asked) is None else None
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


def combination(db, episode_ids, *, cover: str = "goal_order") -> tuple[str | None, str | None, list[str]]:
    """(the skill in use that already does these requests, why they cannot be composed, the components), by the newest of
    them; the word is None when they can be."""
    asked = _newest(db, episode_ids)
    if asked is None:
        return None, "not_enough", []
    alone, body = _alone(db, *asked), _together(db, *asked, cover)
    return (alone, None, list(dict.fromkeys(pin["skill"] for pin in body["uses"]))) if isinstance(body, dict) else \
        (alone, body.word, [])


def combine(db, episode_ids, now: float, guard, usable=lambda episode_id: True, *,
            cover: str = "goal_order") -> tuple[str | None, str]:
    """(the composite proposed for these requests, or the version of it already waiting, or None; a word: `induced`, one of
    compose.WORDS, `not_enough`, `same_body`, or `evidence` when its components' lessons give no place to try it in).
    `usable`: which lessons may teach it. Nothing is made or returned that rests on another."""
    with record.transaction(db):
        guard(db, 0)
        asked = _newest(db, episode_ids)
        body = _together(db, *asked, cover) if asked else None
        if not isinstance(body, dict):
            return None, body.word if body else "not_enough"
        if not all(usable(e) for e in body["sources"]):
            return None, "not_enough"
        if not compose.bases(db, body):
            return None, "evidence"
        made = skills.propose(db, body, now) or _waiting(db, body, usable)
        return made, "induced" if made else "same_body"


def combined(db, episode_ids, usable=lambda episode_id: True, *, cover: str = "goal_order") -> str | None:
    """The composite for these requests that waits to be tried or decided, if it rests on `usable` lessons only."""
    asked = _newest(db, episode_ids)
    body = _together(db, *asked, cover) if asked else None
    return _waiting(db, body, usable) if isinstance(body, dict) else None


def _waiting(db, body: dict, usable) -> str | None:
    digest = skills.digest_of(body)
    return next((r["id"] for r in record.skills(db, lineage=compose.lineage_of2(body)) if r["state"] in WAITING
                 and r["body"] is not None and r["body_digest"] == digest
                 and all(map(usable, record.skill_sources(db, r["id"])))), None)


# ---- trials ----------------------------------------------------------------------------------------------------------

def size(db, skill_id: str) -> int:
    """The operations one sandbox trial of the skill takes."""
    return len(record.skill(db, skill_id)["body"]["steps"])


def tried(db, skill_id: str) -> dict:
    """What is recorded of a skill's replays and sandbox trials, and its state."""
    row = record.skill(db, skill_id)
    return {"trials": row["trials_passed"] + row["trials_failed"], "passed": row["trials_passed"], "state": row["state"]}


def trial(db, skill_id: str, now: float, *, db_path, stop, guard, flavours=(), variants: str = "seeded") -> str:
    """Try a proposed skill until the interval rule decides or `stop()`, asked before each sandbox trial. Returns
    `decided`, `stopped`, `budget`, or why no trial can decide it: `replay_only` (its place cannot be copied) or
    `insufficient`. `flavours`: which of trials.FLAVOURS the first renamed variants take. `variants`:
    methods.VARIANTS."""
    ended = []

    def halt() -> bool:
        if stop() or why_not(db, now):
            ended.append("stopped")
        return bool(ended)
    if record.skill(db, skill_id)["state"] != "proposed":
        return "decided"
    try:
        out = trials.evaluate(db, skill_id, now, db_path=db_path, stop=halt, guard=guard, flavours=flavours,
                              rule=variants)
    except Spent:
        return "budget"
    if out["state"] != "proposed":
        return "decided"
    return ended[0] if ended else "replay_only" if out["evidence"]["replay_only"] else "insufficient"


def hinted(db, skill_id: str, hints, variants: str = "seeded") -> dict:
    """{form of name: when it was first tried} of the `hints` that sandbox trials of the skill took; {} when they left the
    order of the forms as the rule `variants` has it without them."""
    if methods.forms(trials.FLAVOURS, hints, variants) == methods.forms(trials.FLAVOURS, (), variants):
        return {}
    out = {}
    for t in record.trials(db, skill_id):
        form = trials.FLAVOURS[t["detail"]["flavour"]] if "flavour" in t["detail"] else None
        if form in hints:
            out.setdefault(form, t["at"])
    return out


# ---- the gate --------------------------------------------------------------------------------------------------------

def promote(db, skill_id: str, now: float, guard, *, stop=lambda: False) -> tuple[str, str]:
    """Ask the learning gate and put the skill in use when it answers `automatic` and the validated rule holds:
    (promote | inactive | rejected, a fixed word). The question and the move are one transaction. A version that would
    replace one in use first shows that it may (`take_over`), or is retired as `regression_failed`; (stopped | budget, "")
    when that gave way."""
    from ..instance import learning_gate as gate

    row = record.skill(db, skill_id)
    word = take_over(db, row, now, guard, stop=stop) if row["state"] == "eligible" else ""
    if word:
        return ("rejected", word) if word == "regression_failed" else (word, "")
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
            if word == "must_pass":
                return "stopped", ""                              # (what it must do changed meanwhile)
            if word == "duplicate":
                record.add_review(db, skill_id, "near_duplicate", now)
            return "inactive", word if word in _REFUSALS else "not_home_only"
        return "promote", answer.reason


def take_over(db, row: dict, now: float, guard, *, stop=lambda: False, cfg=None) -> str:
    """Have an eligible version that the gate would put in use do what the version in use, and the lineage's first, must
    still do (`_stands_for`): "" when it does, when it replaces none or when the gate refuses it anyway; `stopped` or
    `budget` when that gave way, to go on later; `regression_failed`, and the version is retired, when it does not."""
    if skills._unsupported(db, row, cfg) is not None:
        return ""
    try:
        if _stands_for(db, row, _before(db, row), now, store.database_path(db), stop, guard):
            return ""
    except _Later as later:
        return str(later)
    with record.transaction(db):
        guard(db, 0)
        record.move_skill(db, row["id"], "eligible", "retired", "regression_failed", now)
    return "regression_failed"


def unproven(db, row: dict, now: float) -> bool:
    """Whether nothing on record shows that a version does what the ones it would replace must still do. Reads only: what
    was not tried counts as not shown."""
    try:
        return not _stands_for(db, row, _before(db, row), now, None, lambda: True, None)
    except _Later:
        return True


def _before(db, row: dict) -> list[dict]:
    """What a version would take over from: the lineage's version in use and, so that small losses do not add up, the first
    one that no decision stopped; [] when none is in use."""
    now = in_use(db, row["lineage"])
    first = min((r for r in record.skills(db, lineage=row["lineage"]) if r["state"] in ("active", "superseded")
                 and r["body"] is not None and not skills._stopped(db, r)), key=lambda r: r["version"], default=None)
    return [] if now is None else [now] if first is None or first["id"] == now["id"] else [now, first]


def _serves(db, row: dict, episode_id: str) -> bool:
    """Whether a skill would carry the request of an episode: it takes it, and can say what its plan is."""
    if not trials.takes(db, row["body"], row, episode_id):
        return False
    ep = record.episode(db, episode_id)
    bound = skills.bindings(row["body"], skills._plan_of(db, ep["task_id"]))
    return bound is not None and skills.plan_said(
        skills.told(db, row["body"]), row["body"], bound, skills._said(db, ep)) is not None


def _stands_for(db, new: dict, olds: list[dict], now: float, db_path, stop, guard, *, same: bool = False) -> bool:
    """Whether a version may take over from `olds`: it takes every lesson each of them takes, and does each one's history,
    rare and corrected cases on copies, judged by the old one's checks as well as its own; what the owner took back is not
    asked of it, nor what is `_apart`. A version with the old body does them as that did, so they are run only for
    another body (or for `same`). Each is a `regression` trial of `new`, once."""
    for old in olds:
        taken_back, apart = skills._taken_back(db, old), _apart(db, new, old)
        lessons = [e for e in dict.fromkeys(old["body"]["sources"] + old["body"]["held"])
                   if record.episode(db, e) and not taken_back(e) and e not in apart]
        if any(_serves(db, old, e) and not _serves(db, new, e) for e in lessons):
            return False
        for case in regression_set(db, old) if same or old["body_digest"] != new["body_digest"] else ():
            if case["kind"] not in ("history", "rare", "corrected") or taken_back(case["episode"]) \
                    or case["episode"] in apart:
                continue
            if "base" in case:
                plan = case["base"]["plan"]
                able = skills.bindings(new["body"], plan) is not None
            else:
                plan = skills._plan_of(db, record.episode(db, case["episode"])["task_id"])
                able = trials.usable(db, new["body"], case["episode"])
            if not able:
                return False
            asked = skills.bind_all(old["body"]["post"], skills.bindings(old["body"], plan))
            post = new["body"]["post"] + [q for q in asked if q not in new["body"]["post"]]
            case = dict(case, body=dict(new["body"], post=post), digest=new["body_digest"])
            if not _tried_once(db, new, case, trials.case_id(f"{new['id']}:{old['id']}", case), now, db_path, stop, guard):
                return False
    return True


def _apart(db, new: dict, old: dict) -> set:
    """The lessons in further wordings of a skill that picked these up before each wording was learned on its own (CONTINUAL
    L24): the next version is for one wording, and each other is learned again as a skill of its own. None of a skill that
    another was joined into, or of a composite: those keep every wording."""
    if new["body"]["uses"] or skills.absorbed(db, new["lineage"]):
        return set()
    asked = {e: skills._asked(db, e) for e in dict.fromkeys(old["body"]["sources"] + old["body"]["held"])}
    kept = {skills._asked(db, e) for e in new["body"]["sources"] + new["body"]["held"]}
    return {e for e, words in asked.items() if words not in kept} if kept & set(asked.values()) else set()


def _tried_once(db, row: dict, case: dict, trial_id: str, now: float, db_path, stop, guard) -> bool:
    """Whether a case passes; what was recorded of it already is not tried again."""
    done = db.execute("SELECT passed FROM nervous_trials WHERE id=?", (trial_id,)).fetchone()
    if done is None and (stop() or why_not(db, now)):
        raise _Later("stopped")
    try:
        return bool(done[0]) if done else trials.check(db, row, case, trial_id, db_path, now, guard)
    except Spent:
        raise _Later("budget") from None


# ---- the delayed retest ----------------------------------------------------------------------------------------------

LATELY = 90 * 86400.0                               # a failure in use is remembered this long by `record_of`


def record_of(db, lineage: str, now: float, *, then: bool = False) -> dict:
    """What the versions of a lineage showed: `sure`, the lower bound of how often their trials and uses went well over the
    floor (1: just what the gate asks), and `failed`, whether one failed in use and was still counted or moved LATELY.
    `then`: as it stood at `now`, a time gone by: the trials recorded until then, and the uses of versions out of use by then."""
    rows = record.skills(db, lineage=lineage)
    if then:
        rows = [_as_of(db, r, now) for r in rows if r["created_at"] <= now]
    good = sum(r["trials_passed"] + r["live_passed"] for r in rows)
    bad = sum(r["trials_failed"] + r["live_failed"] for r in rows)
    return {"sure": trials.wilson_lower(good, good + bad) / config.load(db).config.promotion_floor,
            "failed": any(r["live_failed"] and r["updated_at"] >= now - LATELY for r in rows)}


def _as_of(db, row: dict, at: float) -> dict:
    ran = [bool(p) for (p,) in db.execute("SELECT passed FROM nervous_trials WHERE skill_id=? AND kind<>'regression' AND "
                                          "at<=?", (row["id"], at))]
    ended = row["state"] != "active" and row["state_at"] <= at
    return dict(row, trials_passed=sum(ran), trials_failed=len(ran) - sum(ran),
                **({} if ended else {"live_passed": 0, "live_failed": 0}))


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


# ---- reviews (CONTINUAL L7, spec 8) -----------------------------------------------------------------------------------

DAY = 86400.0
FRESH = 30 * DAY                                    # a last pass on a copy older than this makes a kept review a retest
RETEST_WAIT = DAY                                   # what a review stopped is tried once more, not before then
CASES = {"history": 4, "rare": 2, "corrected": 2, "near_match": 2, "downstream": 2, "control": 2}    # the most of each


class _Later(Exception):
    """A review gives way: `stopped`, or `budget`. What it tried is recorded, and it goes on from there."""


def open_review(db, skill_id: str, trigger: str, now: float) -> None:
    record.add_review(db, skill_id, trigger, now)


def reviewed_since(db, skill_id: str, at: float) -> bool:
    """Whether a review of the skill was opened then or later, decided or not."""
    return any(r["opened_at"] >= at for r in record.reviews(db, skill_id=skill_id))


def due_reviews(db, now: float, owner=lambda episode: None) -> list[dict]:
    """The reviews to work, oldest first, those of a skill in use that no longer stands on what it was made from
    (`_changed`), that is built on one with a newer version (`_behind`) or that does what another does (`_twin`) opened
    first. Idle time, live failures, a failed retest, a restore, a forget and a part that left use open theirs where they
    happen. That of a composite that waits for a part (`_waits`) is not worked yet."""
    if not record.present(db, "nervous_reviews"):
        return []
    for row in record.skills(db, state="active", limit=1_000_000):
        changed = _changed(db, row) or ("dependency_changed" if _behind(db, row) else None)
        if changed:
            record.add_review(db, row["id"], changed, now)
    waiting = {r["skill_id"] for r in record.reviews(db, state="due")}
    for row in record.skills(db, state="active", limit=1_000_000):
        twin = _twin(db, row, owner) if row["id"] not in waiting else None
        if twin is not None and twin["id"] not in waiting:
            record.add_review(db, row["id"], "near_duplicate", now)
            waiting |= {row["id"], twin["id"]}
    out = []
    for held in record.reviews(db, state="due"):
        row = record.skill(db, held["skill_id"])
        if _waits(db, row):
            continue
        stopped = row["state"] == "quarantined" and row["reason"] != "restore"
        out.append({"review": held["id"], "skill": row["id"], "episodes": record.skill_sources(db, row["id"]),
                    "not_before": held["opened_at"] + RETEST_WAIT if stopped else None}
                   | {k: row[k] for k in ("lineage", "environment", "env_class", "intent_class", "verbs")})
    return out


def _waits(db, row: dict) -> bool:
    """Whether a composite that was set aside waits for its parts: each one it lacks is itself set aside and may come back,
    or was taken back by the owner, when nothing is left to look at."""
    gone = _parts_out(db, row)
    return bool(gone) and all(word == "undone" or record.skills(db, lineage=pin["lineage"], state="quarantined")
                              for pin, word in gone)


def _parts_out(db, row: dict) -> list[tuple[dict, str]]:
    """The parts that a composite which was set aside lacks now, each with why (compose.lost)."""
    return [(pin, word) for pin in (row["body"] or {}).get("uses") or () if (word := compose.lost(db, pin))] \
        if row["state"] == "quarantined" else []


def _changed(db, row: dict) -> str | None:
    return "dependency_changed" if _unresolved(db, row) else "evidence_changed" if skills._unfit(db, row) else None


def _unresolved(db, row: dict) -> bool:
    """Whether a skill names an operation or a check that is no longer offered, or a part that is gone or has another
    body now, or a part of which no version is in use: a composite pinned to a replaced version waits for the one in use, and
    with none there is nothing to wait for."""
    body = row["body"]
    if any(s["op"] not in vocab.OPERATIONS.get(s["level"], ()) for s in body["steps"]):
        return True
    try:
        for part in (body["pre"], body["post"], *(s["expect"] for s in body["steps"])):
            for check in part:
                predicates.parse(check, template=True)
    except predicates.PredicateError:
        return True
    parts = [(pin.get("digest"), record.skills(db, lineage=pin.get("lineage") or "", state=("active", "superseded")))
             for pin in body["uses"]]
    return any(digest not in {r["body_digest"] for r in rows} or all(r["state"] != "active" for r in rows)
               for digest, rows in parts)


def _behind(db, row: dict) -> bool:
    """Whether a composite pins a version that another body has replaced since its parts were last looked at."""
    seen = max((r["decided_at"] for r in record.reviews(db, skill_id=row["id"], state="done")
                if r["trigger_word"] == "dependency_changed"), default=0.0)
    parts = [(pin, in_use(db, pin["lineage"])) for pin in row["body"]["uses"]]
    return any(now is not None and now["body_digest"] != pin["digest"] and now["state_at"] > seen for pin, now in parts)


def _twin(db, row: dict, owner) -> dict | None:
    """Another skill in use that does the same (CONTINUAL, spec 8.1 `near_duplicate`), by code alone: both are atomic, of
    one place class and one intent class, with one contract (skills.contract_of: the same checks before and after), under
    two lineages (two wordings, or two ways of doing it), and both still stand on what they were made from. Their lessons
    are all of one owner, neither was put in use by the owner, and the two were not looked at together before, nor joined
    into a version that the owner rolled back (`_let_apart`)."""
    def plain(r):
        return r["body"] is not None and not r["body"]["uses"] and not _owners(db, r) and not skills._by_owner(db, r)

    def whose(r):
        return {owner(e) for e in map(lambda i: record.episode(db, i), record.skill_sources(db, r["id"])) if e}
    if not plain(row):
        return None
    met = {frozenset((r["skill_id"], r["other"])) for r in record.reviews(db, state="done")
           if r["trigger_word"] == "near_duplicate"}
    contract, mine = skills.contract_of(row), whose(row)
    return next((r for r in sorted(record.skills(db, state="active", environment=row["environment"],
                                                 env_class=row["env_class"], intent_class=row["intent_class"]),
                                   key=lambda r: (r["created_at"], r["id"]))
                 if r["lineage"] != row["lineage"] and frozenset((row["id"], r["id"])) not in met and plain(r)
                 and skills.contract_of(r) == contract and len(mine) == 1 and whose(r) == mine
                 and _changed(db, r) is None and not _let_apart(db, row["lineage"], r["lineage"])), None)


def _let_apart(db, *lineages: str) -> bool:
    """Whether the owner rolled back the version that two lineages were joined into: they are not joined again by
    themselves."""
    joined = [i for r in record.reviews(db) if r["decision"] == "consolidate" for i in (r["skill_id"], r["other"])
              if {record.skill(db, r["skill_id"])["lineage"], record.skill(db, r["other"])["lineage"]} == set(lineages)
              and record.skill(db, i)["reason"] == "consolidated"]
    back = [set(record.skill_sources(db, r["id"])) for lineage in lineages for r in record.skills(db, lineage=lineage)
            if (r["state"], r["reason"]) == ("rolled_back", "owner")]
    return any(set(record.skill_sources(db, i)) <= held for i in joined for held in back)


def regression_set(db, row: dict) -> list[dict]:
    """What a skill must still do, made now from what is held (nothing keeps it): at most CASES of each kind, each an
    episode, the body tried on it and what is expected (`pass`, or `quiet`: the skill must not take that request). Its
    newest lessons; the lessons that only a skill joined into it brought, then those whose names are of the rarest kinds;
    tasks its lineage failed and the model then did; requests this version stayed quiet on; one lesson of each skill built
    on it, and of others in use in the place, each with `skill`, the one it is a case of, and the first its own review
    tries. A composite's lessons are also those of its parts, done as a whole (`_lessons`)."""
    lessons = _newest_first(db, row["body"])
    versions = [r["id"] for r in record.skills(db, lineage=row["lineage"])]
    others = sorted((r for r in record.skills(db, state="active", limit=1_000_000)
                     if r["lineage"] != row["lineage"] and r["body"] is not None), key=lambda r: r["id"])
    built_on = [r for r in others if any(p.get("lineage") == row["lineage"] for p in r["body"]["uses"])]
    beside = [r for r in others if r["env_class"] == row["env_class"] and r not in built_on]
    past = list(itertools.islice(_lessons(db, row["body"], lessons), CASES["history"]))
    history = [c["episode"] for c in past]
    found = {"rare": [e for e in dict.fromkeys(_joined_only(db, row, lessons) + _rarest(db, row["body"], lessons))
                      if e not in history and trials.usable(db, row["body"], e)],
             "corrected": [e for e in _told_of(db, versions, "$.stopped") if trials.usable(db, row["body"], e, copied=True)],
             "near_match": [e for e in _told_of(db, [row["id"]], "$.quiet") if e not in lessons]}
    own = {"body": row["body"], "digest": row["body_digest"]}
    out = [{"kind": "history", **c, **own, "expect": "pass"} for c in past]
    out += [{"kind": kind, "episode": e, **own, "expect": "quiet" if kind == "near_match" else "pass"}
            for kind, episodes in found.items() for e in episodes[:CASES[kind]]]
    for kind, rows in (("downstream", built_on), ("control", beside)):
        tried_on = [(r, next(_lessons(db, r["body"], _newest_first(db, r["body"])), None)) for r in rows]
        out += [{"kind": kind, **c, "body": r["body"], "digest": r["body_digest"], "skill": r["id"],
                 "expect": "pass"}
                for r, c in [t for t in tried_on if t[1] is not None][:CASES[kind]]]
    return out


def _newest_first(db, body: dict) -> list[str]:
    """A body's lessons that are held and that the owner did not take back."""
    refused = record.refused_sources(db, skills._class_lineage(body))
    held = [e for e in (record.episode(db, i) for i in dict.fromkeys(body["sources"] + body["held"])
                        if i not in refused) if e is not None]
    return [e["id"] for e in sorted(held, key=lambda e: (-e["finished_at"], e["id"]))]


def _lessons(db, body: dict, episode_ids):
    """What a body can be tried on, each {episode} of these; of a composite then also its parts' lessons, put in one place and
    done as a whole (compose.bases), each {episode: the first part's, base, way: its number}."""
    yield from ({"episode": e} for e in episode_ids if trials.usable(db, body, e))
    if body["schema"] == compose.SCHEMA:
        for n, base in enumerate(compose.bases(db, body)):
            if "episode" in base:
                yield {"episode": base["episode"], "base": base, "way": n}


def _rarest(db, body: dict, lessons: list[str]) -> list[str]:
    """The lessons, those whose names are of the kinds the fewest others have first."""
    kinds = {s["id"]: frozenset(k for k in skills._admits(s) if k[0] != "words")
             for s in skills.told(db, dict(body, sources=lessons, held=[]))}
    return sorted(kinds, key=lambda e: (list(kinds.values()).count(kinds[e]), e))


def _joined_only(db, row: dict, lessons: list[str]) -> list[str]:
    """Of each skill joined into this one, one lesson that admits what no other skill's lesson does (its words, a kind of
    name), if it has one."""
    joined = skills.absorbed(db, row["lineage"])
    said = {s["id"]: skills._admits(s) for s in skills.told(db, dict(row["body"], sources=lessons, held=[]))} \
        if joined else {}
    out = []
    for other in joined:
        theirs = {*other["body"]["sources"], *other["body"]["held"]}
        others = set().union(*(a for e, a in said.items() if e not in theirs))
        out += [e for e in lessons if e in theirs and e in said and not said[e] <= others
                and trials.usable(db, row["body"], e)][:1]
    return out


def _told_of(db, skill_ids: list[str], what: str) -> list[str]:
    """The episodes, newest first, in which one of these skills stopped (`$.stopped`) and the task then ended verified, or
    stayed quiet for the words or the kinds of the names (`$.quiet`): what the loop recorded of it."""
    marks = ",".join("?" * len(skill_ids))
    rule = "e.outcome='verified'" if what == "$.stopped" else "json_extract(v.detail,'$.rule') IN ('words','shape')"
    return [i for (i,) in db.execute(
        "SELECT DISTINCT e.id FROM web_events v JOIN nervous_episodes e ON e.task_id=v.task_id WHERE v.kind IN "
        "('stage','decision') AND json_extract(v.detail,'$.phase')='reflex' AND json_extract(v.detail,?) IS NOT NULL "
        f"AND json_extract(v.detail,'$.skill') IN ({marks}) AND {rule} AND e.device='home' "
        "ORDER BY e.started_at DESC, e.id", (what, *skill_ids))]


def review(db, review_id: str, now: float, *, db_path, stop, guard, owner=lambda episode: None) -> str:
    """Work one due review and return its decision (vocab.REVIEW_DECISIONS), or `stopped` or `budget` when it gave way.

    A skill in use that no longer stands on what it was made from, whose last trial on a copy failed, or that fails one
    case of `regression_set` (another skill's only as `_follows` says; else that one is reviewed) leaves use in the same transaction (`quarantine`): its steps leave the routes, the model
    does the task, nothing is deleted, and one more review is due. That one brings it back (`retest`) when it passes
    `trial_variants` variants it never met, the set again and the gate (`skills._unsupported`), and retires it
    otherwise. A skill already out of use for its live failures stays out (`revert`): what could have taken over did
    (skills.demote). A composite one of whose parts was retired is retired (`_gone`). One that passes may be joined with
    another that does the same (`consolidate`) or moved to the newer versions of its parts (`upgrade`). Any other is kept.
    A version that the gate refused as a duplicate (`promote`) is joined with the one in use, or retired (`_doubled`)."""
    held = decided_review(db, review_id)
    if held["state"] == "done":
        return held["decision"]
    row, fault, figures, other = record.skill(db, held["skill_id"]), None, {}, None
    if row["state"] == "eligible":
        try:
            return _doubled(db, held, row, now, {"db_path": db_path, "stop": stop, "guard": guard}, owner)
        except _Later as later:
            return str(later)
    if row["state"] in ("active", "quarantined"):
        try:
            fault, figures = _examined(db, held, row, now, db_path, stop, guard)
            if row["state"] == "active" and fault is None:
                run = {"db_path": db_path, "stop": stop, "guard": guard}
                other = _twin(db, row, owner) if held["trigger_word"] == "near_duplicate" else None
                word = _joined(db, held, row, other, figures, now, run) if other else \
                    _moved_on(db, held, row, figures, now, run, owner) if _behind(db, row) else None
                if word:
                    return word
        except _Later as later:
            return str(later)
    return _decided(db, held, row, fault, figures, now, guard, other)


def decided_review(db, review_id: str) -> dict | None:
    return next((r for r in record.reviews(db) if r["id"] == review_id), None)


def _examined(db, held: dict, row: dict, now: float, db_path, stop, guard) -> tuple[str | None, dict]:
    """(why the skill may not be in use, `obsolete`, `dependency` or `review`, or None; the figures). `part_out`: a part
    of a composite that was set aside left use while it was tried again, so it waits for that part (`_decided`)."""
    stopped = row["state"] == "quarantined"
    if _waits(db, row):
        raise _Later("stopped")
    if _unresolved(db, row):
        return "obsolete" if not stopped and _gone(db, row) else "dependency", {"unresolved": 1}
    if skills._unfit(db, row):
        return "review", {"unfit": 1}
    if stopped:
        if in_use(db, row["lineage"]) is not None:
            return "review", {"replaced": 1}
        met = db.execute("SELECT count(*) FROM nervous_trials WHERE skill_id=? AND kind='sandbox' AND at<=?",
                         (row["id"], held["opened_at"])).fetchone()[0]
        word = retest(db, row["id"], met, now, db_path=db_path, stop=stop, guard=guard)
        if word in ("stopped", "budget"):
            raise _Later(word)
        if word != "held":
            return "review", {"retest": 0}
    elif db.execute("SELECT passed FROM nervous_trials WHERE skill_id=? AND kind='sandbox' ORDER BY at DESC, rowid DESC "
                    "LIMIT 1", (row["id"],)).fetchone() == (0,):
        return "review", {"retest": 0}
    figures = {}
    for case in regression_set(db, row):
        of = record.skill(db, case["skill"]) if "skill" in case else row
        passed = _tried_once(db, of, case, trials.case_id(held["id"], case), now, db_path, stop, guard)
        figures[case["kind"]] = figures.get(case["kind"], 0) + 1
        if not passed and (of is row or _follows(db, held, row, of, case, now, db_path, stop, guard)):
            return "review", figures | {"failed": 1}
        if not passed:
            figures["others_failed"] = figures.get("others_failed", 0) + 1
            _pass_on(db, held, of["id"], guard)
    if not figures.get("history"):
        return "review", figures | {"history": 0}       # none of its lessons can be tried: nothing shows that it works
    if (stopped or held["trigger_word"] == "evidence_changed") and (row["body"]["uses"] or not _owners(db, row)) \
            and skills._unsupported(db, row) is not None:
        return "part_out" if _parts_out(db, row) else "review", figures | {"unsupported": 1}
    return None, figures


def _follows(db, held: dict, row: dict, of: dict, case: dict, now: float, db_path, stop, guard) -> bool:
    """Whether the failed case of another skill (`of`) comes from the version under review. A neighbour's never does. A
    composite has steps of its own, those of the versions it pins, so only what a newer version brought can change what it
    does: its place is made with a lesson no earlier version had, and it still passes in one made without."""
    if case["kind"] != "downstream":
        return False
    earlier = [r["body"] for r in record.skills(db, lineage=row["lineage"]) if r["version"] < row["version"] and r["body"]]
    brought = {*row["body"]["sources"], *row["body"]["held"]}.difference(*(b["sources"] + b["held"] for b in earlier))

    def lessons(c):
        return c["base"]["lessons"] if "base" in c else [c["episode"]]
    if not earlier or brought.isdisjoint(lessons(case)):
        return False
    before = next((c for c in _lessons(db, of["body"], _newest_first(db, of["body"]))
                   if brought.isdisjoint(lessons(c))), None)
    if before is None:
        return False
    before = {**{k: case[k] for k in ("kind", "body", "digest", "expect")}, **before}
    return _tried_once(db, of, before, trials.case_id(held["id"], before), now, db_path, stop, guard)


def _pass_on(db, held: dict, skill_id: str, guard) -> None:
    """Have the skill whose own case failed in another's review looked at itself. Its review counts as opened when that one
    was, and a skill has one review of one opening: so two that each find the other failing do not ask for ever."""
    with record.transaction(db):
        guard(db, 0)
        if all(r["opened_at"] != held["opened_at"] for r in record.reviews(db, skill_id=skill_id)):
            record.add_review(db, skill_id, "overdue", held["opened_at"])


def _gone(db, row: dict) -> bool:
    """Whether a composite's part was retired by a review or with it, not by the owner and not by a forget, and no version of
    it is left: there is nothing for the composite to wait for."""
    parts = [record.skills(db, lineage=pin.get("lineage") or "") for pin in row["body"]["uses"]]
    return any(rows and all(r["state"] == "retired" and r["reason"] in (*skills.RECOVERABLE, "decayed") for r in rows)
               for rows in parts)


def _built_on(db, row: dict) -> bool:
    return any(pin.get("lineage") == row["lineage"] for r in record.skills(
        db, state=("active", *WAITING, "quarantined"), limit=1_000_000) for pin in (r["body"] or {}).get("uses") or ())


def _again(db, body: dict, lineage: str, now: float, run: dict, again: bool) -> dict | None:
    """`body` as a version of a lineage, through its own trials: the one that waits already, or proposed now; its row when it
    is eligible, else None (it failed, now or before, or nothing can decide it)."""
    held = [r for r in record.skills(db, lineage=lineage) if r["body"] is not None
            and r["body_digest"] == skills.digest_of(body) and set(r["body"]["sources"]) == set(body["sources"])]
    made = next((r["id"] for r in held if r["state"] in WAITING), None)
    if made is None and not held:
        with record.transaction(db):
            run["guard"](db, 0)
            made = skills.propose(db, body, now, again=again, lineage=lineage)
    if made is None:
        return None
    word = trial(db, made, now, **run)
    if word in ("stopped", "budget"):
        raise _Later(word)
    row = record.skill(db, made)
    if row["state"] == "eligible" and skills._unfit(db, row):
        return _refused(db, row, now, run)
    return row if row["state"] == "eligible" else _refused(db, row, now, run) if row["state"] == "proposed" else None


def _refused(db, row: dict, now: float, run: dict) -> None:
    with record.transaction(db):
        run["guard"](db, 0)
        record.move_skill(db, row["id"], row["state"], "retired", "regression_failed", now)


def _joined(db, held: dict, row: dict, twin: dict, figures: dict, now: float, run: dict) -> str | None:
    """Two skills that do the same become one (spec 8.2, 8.5): the one that stays gets a version with its own body and the
    lessons of both, tried like any other, which must do what each of the two must still do. Then, in one transaction, it
    takes over, the other is retired as `consolidated`, its steps leave the routes and the review is decided. The one of
    the class's own lineage stays, else the older; when that one cannot stand for both, or a composite is built on the
    other, the other is asked. None when neither can. A `row` that only waits goes in use itself when it was joined from the
    two already, and else is the one that is joined into the other."""
    def order(r):
        return r["lineage"] != skills._class_lineage(r), r["created_at"], r["id"]
    first, second = sorted((row, twin), key=order)
    pairs = ((first, second), (second, first))
    if row["state"] == "eligible":
        pairs = ((row, twin),) if set(twin["body"]["sources"]) <= set(row["body"]["sources"]) else ((twin, row),)
    for keep, gone in pairs:
        if _built_on(db, gone) or skills.absorbed(db, gone["lineage"]) \
                or len(skills.absorbed(db, keep["lineage"])) >= CASES["rare"]:
            continue
        sources = list(dict.fromkeys(keep["body"]["sources"] + gone["body"]["sources"]))
        lessons = [e for e in dict.fromkeys(keep["body"]["held"] + gone["body"]["held"]) if e not in sources]
        if len(sources) > skills.MAX_SOURCES:
            continue
        new = _again(db, dict(keep["body"], sources=sources, held=lessons), keep["lineage"], now, run, True)
        if new is None:
            continue
        if not (_stands_for(db, new, [keep, gone], now, run["db_path"], run["stop"], run["guard"], same=True)
                and _stands_for(db, new, _before(db, new), now, run["db_path"], run["stop"], run["guard"])
                and _stays_quiet(db, new, [keep, gone], now, run)):
            _refused(db, new, now, run)
            continue
        try:
            with record.transaction(db):
                run["guard"](db, 0)
                if any(record.skill(db, r["id"])["state"] != r["state"] for r in (keep, gone, new)) or _built_on(db, gone):
                    return "stopped"
                number = None if gone["state"] != "active" else record.add_ledger(
                    db, change=skills.change_words(gone), evidence=skills.evidence_of(gone) | {
                        "review": figures, "joined_version": new["version"]}, decision="revert", decided_by="gate", now=now)
                record.move_skill(db, gone["id"], gone["state"], "retired", "consolidated", now, ledger_id=number)
                skills._unroute(db, gone["id"], now, gone["state_at"])
                skills.promote(db, new["id"], now, by="validated")
                for due in record.reviews(db, skill_id=gone["id"], state="due"):
                    if due["id"] != held["id"]:
                        record.decide_review(db, due["id"], "retire", now)
                record.decide_review(db, held["id"], "consolidate", now, figures=figures, ledger_id=number,
                                     other=gone["id"] if row["id"] == keep["id"] else keep["id"])
            return "consolidate"
        except Conflict:                                          # (the gate refuses it: both stay)
            _refused(db, new, now, run)
    return None


def _doubled(db, held: dict, row: dict, now: float, run: dict, owner) -> str:
    """Decide on an eligible version for which the gate said that a skill in use does the same: joined with it where `_twin`
    and `_joined` allow, else retired as `consolidated`, so that it is asked once. When none in use does the same any
    more, it waits as it did (`keep`)."""
    def same():
        return (skills._unsupported(db, row) or "").startswith("duplicate:")
    twin = _twin(db, row, owner) if same() else None
    word = _joined(db, held, row, twin, {}, now, run) if twin else None
    if word:
        return word
    with record.transaction(db):
        run["guard"](db, 0)
        state, other = record.skill(db, row["id"])["state"], skills.same_in_use(db, row)
        if state not in ("eligible", "retired") or decided_review(db, held["id"])["state"] == "done":
            return "stopped"                                      # (the owner took it back meanwhile)
        if state == "eligible" and same():
            record.move_skill(db, row["id"], "eligible", "retired", "consolidated", now)
            state = "retired"
        decision = "retire" if state == "retired" else "keep"
        record.decide_review(db, held["id"], decision, now, other=other["id"] if other else None)
    return decision


def _stays_quiet(db, new: dict, olds: list[dict], now: float, run: dict) -> bool:
    """Whether a joined version stays quiet on what each of the two must stay quiet on, unless the other takes it."""
    for old in olds:
        for case in regression_set(db, old):
            if case["kind"] == "near_match" and not any(trials.takes(db, r["body"], r, case["episode"]) for r in olds):
                case = dict(case, body=new["body"], digest=new["body_digest"])
                if not _tried_once(db, new, case, trials.case_id(f"{new['id']}:{old['id']}", case), now, **run):
                    return False
    return True


def _moved_on(db, held: dict, row: dict, figures: dict, now: float, run: dict, owner) -> str | None:
    """A composite built on a version that was replaced (spec 8.2 `upgrade`; L6: never changed in silence): the same parts, in
    the versions in use now, are composed again for a verified request for the whole among its lessons, and that body takes
    over after its own trials and the old one's cases. With no such request, for its own checks, bound as one of its trials
    has them. None when it cannot: the old one stands on the versions it pins."""
    asked = next((a for a in (_asked(db, e) for e in reversed(row["body"]["sources"]))
                  if a and skills.goal_bindings(row["body"], a[1])), None)    # (a lesson of one part is not for the whole)
    base = None if asked else next(iter(compose.bases(db, row["body"])), None)
    body = _together(db, *asked) if asked else None if base is None else compose.compose(
        db, base["plan"]["goal"], row["environment"], row["env_class"])
    if not isinstance(body, dict) or compose.lineage_of2(body) != row["lineage"] or \
            len({owner(record.episode(db, e)) for e in body["sources"]}) != 1:
        return None
    body = dict(body, sources=list(dict.fromkeys(body["sources"] + [
        e for e in row["body"]["sources"] if trials.usable(db, body, e)])))
    new = _again(db, body, row["lineage"], now, run, False)
    if new is None:
        return None
    if not _stands_for(db, new, _before(db, new), now, run["db_path"], run["stop"], run["guard"]):
        return _refused(db, new, now, run)
    try:
        with record.transaction(db):
            run["guard"](db, 0)
            if any(record.skill(db, r["id"])["state"] != r["state"] for r in (row, new)):
                return "stopped"
            skills.promote(db, new["id"], now, by="validated")
            record.decide_review(db, held["id"], "upgrade", now, figures=figures, other=new["id"],
                                 ledger_id=record.skill(db, new["id"])["ledger_id"])
        return "upgrade"
    except Conflict:
        return _refused(db, new, now, run)


def _owners(db, row: dict) -> bool:
    """Whether the owner put this version in use, whatever was decided of it since."""
    return db.execute("SELECT 1 FROM improvement_ledger WHERE capability=? AND change=? AND decision='retain' AND "
                      "decided_by='owner'", (record.LEDGER_CAPABILITY, skills.change_words(row))).fetchone() is not None


# what a review says of a skill that had left use before it was looked at
_LEFT = {"rolled_back": "revert", "retired": "retire", "superseded": "upgrade"}


def _decided(db, held: dict, row: dict, fault: str | None, figures: dict, now: float, guard, other=None) -> str:
    """Write a review's decision and all that follows from it, in one transaction. `stopped`: the skill moved meanwhile.
    A composite that passed returns to use only with every part it is built from: without one it stays set aside, for
    that reason (`dependency`), and is looked at again with the part.
    `other`: the skill it was compared with and not joined to."""
    skill_id = row["id"]

    def ledger(decision):
        return record.add_ledger(db, change=skills.change_words(row), evidence=skills.evidence_of(row) | {
            "review": figures}, decision=decision, decided_by="gate", now=now)
    with record.transaction(db):
        guard(db, 0)
        if record.skill(db, skill_id)["state"] != row["state"]:
            return "stopped"
        number, decision = None, _LEFT.get(row["state"], "keep")
        part_out = fault in (None, "part_out") and bool(_parts_out(db, row))
        if fault == "part_out" and not part_out:
            return "stopped"                                      # (the part is back: what is missing now is asked anew)
        if row["state"] == "active" and fault == "obsolete":
            decision, number = "retire", ledger("revert")
            record.move_skill(db, skill_id, "active", "retired", "obsolete", now, ledger_id=number)
            skills._unroute(db, skill_id, now, row["state_at"])
        elif row["state"] == "active" and fault:
            decision, number = "quarantine", ledger("revert")
            record.move_skill(db, skill_id, "active", "quarantined", fault, now, ledger_id=number)
            skills._unroute(db, skill_id, now, row["state_at"])
        elif row["state"] == "active":
            passed = db.execute("SELECT max(at) FROM nervous_trials WHERE skill_id=? AND kind='sandbox' AND passed=1",
                                (skill_id,)).fetchone()[0]
            decision = "keep" if passed is not None and passed >= now - FRESH else "retest"
        elif part_out:                                            # (through `active`: only so does its reason change)
            decision = "quarantine"
            record.move_skill(db, skill_id, "quarantined", "active", "revalidated", now)
        elif row["state"] == "quarantined" and fault:
            decision, number = "retire", ledger("revert")
            record.move_skill(db, skill_id, "quarantined", "retired", "review", now, ledger_id=number)
        elif row["state"] == "quarantined":
            decision, number = "retest", ledger("retain")
            record.move_skill(db, skill_id, "quarantined", "active", "revalidated", now, ledger_id=number)
        record.decide_review(db, held["id"], decision, now, figures=figures, ledger_id=number,
                             other=other["id"] if other else None)
        if decision == "quarantine" and not part_out:
            record.add_review(db, skill_id, held["trigger_word"], now)
        if fault or part_out:
            skills.set_aside_built_on(db, now)
    return decision


# ---- the day's total -------------------------------------------------------------------------------------------------

METHOD_SHARE = 0.2                                  # of a day's sandbox operations, at most, for the ways of learning


def room(db, day: str, cap: int, *, method: bool = False) -> int:
    """The sandbox operations a local day still takes, over Rest, Sleep and the hourly pass while Rest is on; `method`: for work
    on the ways of learning, which has a share of them."""
    used, method_used = record.trial_day(db, day)
    return max(min(cap - used, int(cap * METHOD_SHARE) - method_used) if method else cap - used, 0)


def charge(db, day: str, operations: int, cap: int, *, method: bool = False) -> None:
    """Count operations on the day, in the caller's transaction; Spent when they would pass `cap` or the share of `method`."""
    with record.transaction(db):
        if method and operations > room(db, day, cap, method=True) \
                or not record.charge_trial_day(db, day, operations, cap, method=method):
            raise Spent()


# ---- two ways of learning on the same cases (growth/loop.py) -----------------------------------------------------------

def rehearse(db, skill_id: str, v: int, now: float, *, db_path, variants: str) -> bool:
    """Whether a skill passes sandbox variant `v` in the order of `variants` (methods.VARIANTS). Nothing is recorded, and
    what was found outside plays no part."""
    return trials.rehearse(db, record.skill(db, skill_id), v, db_path, now, variants)


def accepted(db, passed: int, failed: int) -> bool | None:
    """What the interval rule makes of so many trials, None while it asks for more."""
    cfg, n = config.load(db).config, passed + failed
    if not trials.decided(passed, n, cfg):
        return None
    return failed <= trials.MAX_FAILURES and trials.wilson_lower(passed, n) >= cfg.promotion_floor


def _built_by(db, episode_ids, cover: str) -> dict | None:
    """The composite that the skills in use now make of these requests, first tried in the order of `cover`, as a row; None
    when there is none or one of them does it alone."""
    asked = _newest(db, episode_ids)
    body = _together(db, *asked, cover) if asked and _alone(db, *asked) is None else None
    return dict({k: asked[0][k] for k in ("intent_class", "env_class")}, body=body,
                body_digest=skills.digest_of(body)) if isinstance(body, dict) else None


def size_whole(db, episode_ids, cover: str) -> int:
    """The operations of one trial of it; 0 when there is none."""
    row = _built_by(db, episode_ids, cover)
    return len(row["body"]["steps"]) if row else 0


def rehearse_whole(db, episode_ids, cover: str, v: int, now: float, *, db_path) -> bool:
    row = _built_by(db, episode_ids, cover)
    return row is not None and trials.rehearse(db, row, v, db_path, now)
