"""What growth asks of the procedural record: which classes of request could become a skill, and the four things done for
one (CONTINUAL, spec 4.2). It is the only module of nervous that growth/ imports, it imports nothing of growth's, and it
adds no rule: induction, trials, the floor and the gate are those of skills.py, trials.py and instance/learning_gate.py.

- `needs`: the classes with at least skill_k usable lessons (`skills.candidates`), with the lessons not yet drawn on when
  a skill of the class is in use.
- `gaps`: the verified requests that no one skill in use does and several together do (compose.py).
- `build`, `combine`, `trial`, `promote`, `retest`: one step each. No model, no network, no real place. Every write asks
  `guard(db, operations)` in its own transaction: the caller's lease, and for a sandbox trial the day's total. A guard
  that raises leaves nothing written.
- `due_reviews`, `regression_set`, `review`: a skill in use looked at again, on what it must still do; the one place that
  stops one for what a review found, brings it back, or retires it.
- `effect`: what requests did, as one word of EFFECTS: all that growth's look outside is ever told of them.
- `built`, `combined`, `tried`, `unmet`, `in_use`: what the record says was already done, for a step that was interrupted.
"""
from __future__ import annotations

from ..instance.errors import Conflict
from . import compose, config, consolidate, predicates, record, skills, trials, vocab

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


# ---- reviews (CONTINUAL L7, spec 8) -----------------------------------------------------------------------------------

DAY = 86400.0
FRESH = 30 * DAY                                    # a last pass on a copy older than this makes a kept review a retest
RETEST_WAIT = DAY                                   # what a review stopped is tried once more, not before then
CASES = {"history": 4, "rare": 2, "corrected": 2, "near_match": 2, "downstream": 2, "control": 2}    # the most of each


class _Later(Exception):
    """A review gives way: `stopped`, or `budget`. What it tried is recorded, and it goes on from there."""


def open_review(db, skill_id: str, trigger: str, now: float) -> None:
    record.add_review(db, skill_id, trigger, now)


def due_reviews(db, now: float) -> list[dict]:
    """The reviews to work, oldest first, those of a skill in use that no longer stands on what it was made from opened
    first (`_changed`). Idle time, live failures, a failed retest, a restore and a forget open theirs where they happen."""
    if not record.present(db, "nervous_reviews"):
        return []
    for row in record.skills(db, state="active", limit=1_000_000):
        changed = _changed(db, row)
        if changed:
            record.add_review(db, row["id"], changed, now)
    out = []
    for held in record.reviews(db, state="due"):
        row = record.skill(db, held["skill_id"])
        stopped = row["state"] == "quarantined" and row["reason"] != "restore"
        out.append({"review": held["id"], "skill": row["id"], "episodes": record.skill_sources(db, row["id"]),
                    "not_before": held["opened_at"] + RETEST_WAIT if stopped else None}
                   | {k: row[k] for k in ("lineage", "environment", "env_class", "intent_class", "verbs")})
    return out


def _changed(db, row: dict) -> str | None:
    return "dependency_changed" if _unresolved(db, row) else "evidence_changed" if skills._unfit(db, row) else None


def _unresolved(db, row: dict) -> bool:
    """Whether a skill names an operation or a check that is no longer offered, or a part that is gone or has another
    body now."""
    body = row["body"]
    if any(s["op"] not in vocab.OPERATIONS.get(s["level"], ()) for s in body["steps"]):
        return True
    try:
        for part in (body["pre"], body["post"], *(s["expect"] for s in body["steps"])):
            for check in part:
                predicates.parse(check, template=True)
    except predicates.PredicateError:
        return True
    return any(not any(r["body_digest"] == pin.get("digest") for r in record.skills(
        db, lineage=pin.get("lineage") or "", state=("active", "superseded"))) for pin in body["uses"])


def regression_set(db, row: dict) -> list[dict]:
    """What a skill must still do, made now from what is held (nothing keeps it): at most CASES of each kind, each an
    episode, the body tried on it and what is expected (`pass`, or `quiet`: the skill must not take that request). Its
    newest lessons; the lessons whose names are of the rarest kinds; tasks its lineage failed and the model then did;
    requests this version stayed quiet on; one lesson of each skill built on it, and of others in use in the place."""
    lessons = [e for e in (record.episode(db, i) for i in dict.fromkeys(row["body"]["sources"] + row["body"]["held"]))
               if e is not None]
    lessons = [e["id"] for e in sorted(lessons, key=lambda e: (-e["finished_at"], e["id"]))]
    versions = [r["id"] for r in record.skills(db, lineage=row["lineage"])]
    others = sorted((r for r in record.skills(db, state="active", limit=1_000_000)
                     if r["lineage"] != row["lineage"] and r["body"] is not None), key=lambda r: r["id"])
    built_on = [r for r in others if any(p.get("lineage") == row["lineage"] for p in r["body"]["uses"])]
    beside = [r for r in others if r["env_class"] == row["env_class"] and r not in built_on]
    history = [e for e in lessons if trials.usable(db, row["body"], e)][:CASES["history"]]
    found = {"history": history,
             "rare": [e for e in _rarest(db, row["body"], lessons)
                      if e not in history and trials.usable(db, row["body"], e)],
             "corrected": [e for e in _told_of(db, versions, "$.stopped") if trials.usable(db, row["body"], e, copied=True)],
             "near_match": [e for e in _told_of(db, [row["id"]], "$.quiet") if e not in lessons]}
    out = [{"kind": kind, "episode": e, "body": row["body"], "digest": row["body_digest"],
            "expect": "quiet" if kind == "near_match" else "pass"}
           for kind, episodes in found.items() for e in episodes[:CASES[kind]]]
    for kind, rows in (("downstream", built_on), ("control", beside)):
        tried_on = [(r, next((e for e in r["body"]["sources"] if trials.usable(db, r["body"], e)), None)) for r in rows]
        out += [{"kind": kind, "episode": e, "body": r["body"], "digest": r["body_digest"], "expect": "pass"}
                for r, e in [t for t in tried_on if t[1] is not None][:CASES[kind]]]
    return out


def _rarest(db, body: dict, lessons: list[str]) -> list[str]:
    """The lessons, those whose names are of the kinds the fewest others have first."""
    kinds = {s["id"]: frozenset(k for k in skills._admits(s) if k[0] != "words")
             for s in skills.told(db, dict(body, sources=lessons, held=[]))}
    return sorted(kinds, key=lambda e: (list(kinds.values()).count(kinds[e]), e))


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


def review(db, review_id: str, now: float, *, db_path, stop, guard) -> str:
    """Work one due review and return its decision (vocab.REVIEW_DECISIONS), or `stopped` or `budget` when it gave way.

    A skill in use that no longer stands on what it was made from, whose last trial on a copy failed, or that fails one
    case of `regression_set` leaves use in the same transaction (`quarantine`): its steps leave the routes, the model
    does the task, nothing is deleted, and one more review is due. That one brings it back (`retest`) when it passes
    `trial_variants` variants it never met, the set again and the gate (`skills._unsupported`), and retires it
    otherwise. A skill already out of use for its live failures stays out (`revert`): what could have taken over did
    (skills.demote). Any other is kept."""
    held = decided_review(db, review_id)
    if held["state"] == "done":
        return held["decision"]
    row, fault, figures = record.skill(db, held["skill_id"]), None, {}
    if row["state"] in ("active", "quarantined"):
        try:
            fault, figures = _examined(db, held, row, now, db_path, stop, guard)
        except _Later as later:
            return str(later)
    return _decided(db, held, row, fault, figures, now, guard)


def decided_review(db, review_id: str) -> dict | None:
    return next((r for r in record.reviews(db) if r["id"] == review_id), None)


def _examined(db, held: dict, row: dict, now: float, db_path, stop, guard) -> tuple[str | None, dict]:
    """(why the skill may not be in use, `dependency` or `review`, or None; the figures)."""
    stopped = row["state"] == "quarantined"
    if _unresolved(db, row):
        return "dependency", {"unresolved": 1}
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
        trial_id = trials.case_id(held["id"], case)
        done = db.execute("SELECT passed FROM nervous_trials WHERE id=?", (trial_id,)).fetchone()
        if done is None and (stop() or why_not(db, now)):
            raise _Later("stopped")
        try:
            passed = done[0] if done else trials.check(db, row, case, trial_id, db_path, now, guard)
        except Spent:
            raise _Later("budget") from None
        figures[case["kind"]] = figures.get(case["kind"], 0) + 1
        if not passed:
            return "review", figures | {"failed": 1}
    if not figures.get("history"):
        return "review", figures | {"history": 0}       # none of its lessons can be tried: nothing shows that it works
    if (stopped or held["trigger_word"] == "evidence_changed") and not _owners(db, row) \
            and skills._unsupported(db, row) is not None:
        return "review", figures | {"unsupported": 1}
    return None, figures


def _owners(db, row: dict) -> bool:
    """Whether the owner put this version in use, whatever was decided of it since."""
    return db.execute("SELECT 1 FROM improvement_ledger WHERE capability=? AND change=? AND decision='retain' AND "
                      "decided_by='owner'", (record.LEDGER_CAPABILITY, skills.change_words(row))).fetchone() is not None


def _decided(db, held: dict, row: dict, fault: str | None, figures: dict, now: float, guard) -> str:
    """Write a review's decision and all that follows from it, in one transaction. `stopped`: the skill moved meanwhile."""
    skill_id = row["id"]

    def ledger(decision):
        return record.add_ledger(db, change=skills.change_words(row), evidence=skills.evidence_of(row) | {
            "review": figures}, decision=decision, decided_by="gate", now=now)
    with record.transaction(db):
        guard(db, 0)
        if record.skill(db, skill_id)["state"] != row["state"]:
            return "stopped"
        number, decision = None, "revert" if row["state"] == "rolled_back" else "keep"
        if row["state"] == "active" and fault:
            decision, number = "quarantine", ledger("revert")
            record.move_skill(db, skill_id, "active", "quarantined", fault, now, ledger_id=number)
            skills._unroute(db, skill_id, now, row["state_at"])
        elif row["state"] == "active":
            passed = db.execute("SELECT max(at) FROM nervous_trials WHERE skill_id=? AND kind='sandbox' AND passed=1",
                                (skill_id,)).fetchone()[0]
            decision = "keep" if passed is not None and passed >= now - FRESH else "retest"
        elif row["state"] == "quarantined" and fault:
            decision, number = "retire", ledger("revert")
            record.move_skill(db, skill_id, "quarantined", "retired", "review", now, ledger_id=number)
        elif row["state"] == "quarantined":
            decision, number = "retest", ledger("retain")
            record.move_skill(db, skill_id, "quarantined", "active", "revalidated", now, ledger_id=number)
        record.decide_review(db, held["id"], decision, now, figures=figures, ledger_id=number)
        if decision == "quarantine":
            record.add_review(db, skill_id, held["trigger_word"], now)
    return decision


# ---- the day's total -------------------------------------------------------------------------------------------------

def room(db, day: str, cap: int) -> int:
    """The sandbox operations a local day still takes, over Rest, Sleep and the hourly pass."""
    return max(cap - record.trial_day(db, day)[0], 0)


def charge(db, day: str, operations: int, cap: int) -> None:
    """Count operations on the day, in the caller's transaction; Spent when they would pass `cap`."""
    if not record.charge_trial_day(db, day, operations, cap):
        raise Spent()
