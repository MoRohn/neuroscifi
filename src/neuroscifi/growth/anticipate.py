"""What a project will probably need next (CONTINUAL, spec 9): from the requests made in that project alone, which kind of
request comes next, written before anything is prepared for it and answered once. A fixed rule over typed references: the
effect class of each checked home request, their order and their times. No model, no text of a request, no name: a project
is its salted digest. Only requests the owner tagged to a project are read, each project by itself.

- `foresee(db, now, tomorrow, scripted=)`: per project, the classes `likely` names, as `need` forecasts for HORIZON (one open
  a class), or one abstention a local day when it names none.
- `likely(asked, now)`: the rule. Recurrence: a class asked at least FEWEST times in HISTORY has probability
  (k + 0.5) / (w + 1), k of the w weeks in which anything was asked holding it. Sequence: when the newest request is at most
  FOLLOWS old, a class that came within FOLLOWS after at least PAIRS of the last BEFORE earlier requests of its class has
  (follows + 0.5) / (those + 1). The higher counts; under LEAST nothing is foreseen; the best MOST are kept.
- `answer(db, now)`: read the finished requests against the open forecasts. `hit`: one of the class was made in the project
  after the forecast and within its window, however it ended and however late this is read. Its `ready` is 1 only when a
  skill of the class came into use before the request was made, and none was held back from it (its words, say, were not
  ones the skill answers). A near match (the same procedure in other words, reflex.py's event) is kept as `against` the
  forecast, and noticed as such.
- `observed(db, forecast)`: whether a window that passed was seen whole, for process.settle: then it is a `miss`.

A forecast grants nothing. What is prepared, and whether it is used, is decided by the lessons, the trials and the gate as
for any need, and no step asks what was foreseen. Only growth/steps.py and rest/work.py call this, with Rest on.
"""
from __future__ import annotations

from collections import namedtuple
import json

from . import forecasts, process, store

VERSION = "anticipate_v1"
DAY = 86400.0
WEEK = 7 * DAY
HISTORY = 30 * DAY                                  # how far back requests are read
HORIZON = 7 * DAY                                   # the window of a forecast
FEWEST = 3                                          # requests of a class before it can recur
FOLLOWS, BEFORE, PAIRS = DAY, 5, 2
LEAST = 0.3
MOST = 3                                            # forecasts a project may be given at once
SUBJECT = "need"                                    # of an abstention

Asked = namedtuple("Asked", "project id task effect env_class environment verbs at checked skill")
Guess = namedtuple("Guess", "effect probability rule good bad seen last evidence")


def _asked(db, since: float) -> list[Asked]:
    """The finished requests made after `since` in a project, oldest first, a request once. `checked`: verified at home by
    an independent look; `skill`: the one that carried it."""
    rows = db.execute(
        "SELECT p.project, e.id, t.id, e.intent_class, e.env_class, e.environment, e.verbs, t.created_at, "
        "e.outcome='verified' AND e.channel='independent' AND e.device='home', CASE WHEN e.reflex THEN e.skill_id END "
        "FROM web_projects p JOIN web_tasks t ON p.kind='task' AND t.id=p.ref JOIN nervous_episodes e ON e.task_id=t.id "
        "WHERE e.origin='task' AND e.outcome IS NOT NULL AND t.created_at>? ORDER BY t.created_at, e.rowid", (since,))
    return list({row[2]: Asked(*row) for row in rows}.values())


# ---- what comes next -------------------------------------------------------------------------------------------------

def likely(asked: list[Asked], now: float) -> list[Guess]:
    """The classes the checked requests of one project, oldest first, say will be asked, most probable first."""
    if not asked:
        return []
    weeks = {int((now - a.at) // WEEK) for a in asked}
    of = {}
    for a in asked:
        of.setdefault(a.effect, []).append(a)
    found = {}
    for effect, mine in of.items():
        if len(mine) >= FEWEST:
            good = len({int((now - a.at) // WEEK) for a in mine})
            found[effect] = Guess(effect, (good + 0.5) / (len(weeks) + 1), "recurrence", good, len(weeks) - good,
                                  len(mine), mine[-1].at, [a.id for a in mine])
    newest = asked[-1]
    if now - newest.at <= FOLLOWS:
        before = [n for n, a in enumerate(asked[:-1]) if a.effect == newest.effect][-BEFORE:]
        for effect in of.keys() - {newest.effect}:
            pairs = [(asked[n], b) for n in before for b in [next(
                (b for b in asked[n + 1:] if b.effect == effect and b.at - asked[n].at <= FOLLOWS), None)] if b]
            chance = (len(pairs) + 0.5) / (len(before) + 1)
            if len(pairs) >= PAIRS and (effect not in found or chance > found[effect].probability):
                found[effect] = Guess(effect, chance, "sequence", len(pairs), len(before) - len(pairs), len(of[effect]),
                                      of[effect][-1].at, [a.id for pair in pairs for a in pair])
    return sorted((g for g in found.values() if g.probability >= LEAST),
                  key=lambda g: (-g.probability, -g.last, g.effect))[:MOST]


def _open(db, digest: str, now: float) -> set[str]:
    """The classes foreseen in a project whose window has not closed."""
    return {f["subject"] for f in forecasts.forecasts(db, kind="need", state="open")
            if f["project_digest"] == digest and f["expires_at"] > now}


def expected(db, project: str | None, effect_class: str, now: float) -> bool:
    return project is not None and effect_class in _open(db, store.project_digest(db, project), now)


def foresee(db, now: float, tomorrow: float, *, scripted: bool) -> None:
    """`tomorrow`: when the local day ends. `scripted`: the requests of this profile are not a person's own."""
    with store.transaction(db):
        projects = {}
        for a in _asked(db, now - HISTORY):
            if a.checked and a.at <= now:
                projects.setdefault(a.project, []).append(a)
        for project, asked in sorted(projects.items()):
            digest = store.project_digest(db, project)
            waiting, guesses = _open(db, digest, now), likely(asked, now)
            for rank, g in enumerate(guesses, 1):
                if g.effect not in waiting:
                    _commit(db, project, g, rank, [o for o in guesses if o is not g], now, scripted)
            if not guesses and not waiting and not any(
                    f["project_digest"] == digest and f["version"] == VERSION and f["expires_at"] > now
                    for f in forecasts.forecasts(db, kind="abstain")):
                forecasts.commit(db, kind="abstain", subject=SUBJECT, check_word="request_matched", now=now,
                                 expires_at=tomorrow, inputs={"seen": len(asked)}, version=VERSION, project=project)


def _commit(db, project, g: Guess, rank: int, others: list[Guess], now: float, scripted: bool) -> None:
    evidence = [("episode", e) for e in dict.fromkeys(g.evidence)]
    store.project_of(db, evidence, project)         # (refused when any of it is not this project's)
    made = process.foresee_need(
        db, g.effect, now, probability=round(g.probability, 4), version=VERSION, expires_at=now + HORIZON,
        due_at=now + HORIZON, project=project, rank=rank, operation=g.effect,
        demand="solicited" if scripted else "spontaneous",
        alternatives=[{"effect": o.effect, "score": round(o.probability, 4)} for o in others],
        inputs={"rule": g.rule, "evidence_for": g.good, "evidence_against": g.bad, "seen": g.seen,
                "horizon_s": int(HORIZON)})
    for kind, ref in evidence:
        store.add_ref(db, "forecast", made, "evidence", kind, ref)


# ---- what came -------------------------------------------------------------------------------------------------------

def _of_projects(db) -> list[dict]:
    return [f for f in forecasts.forecasts(db, kind="need", state="open") if f["project_digest"] is not None]


def answer(db, now: float) -> None:
    with store.transaction(db):
        for f in _of_projects(db):
            if not store.refs(db, "forecast", f["id"], "evidence"):     # (all it rested on was forgotten)
                forecasts.resolve(db, f["id"], "unknown", max(now, f["committed_at"]))
        waiting = _of_projects(db)
        for a in _asked(db, min([now - HISTORY, *(f["committed_at"] for f in waiting)])):
            quiet = () if a.skill else _quiet(db, a.task)
            near = "near_match" in quiet
            digest, hits = store.project_digest(db, a.project), []
            if any((f["subject"], f["project_digest"]) == (a.effect, digest) for f in waiting):
                hits = process.request_seen(db, a.effect, a.at, ready=not quiet and _ready(db, a), project=a.project,
                                            ref=f"episode:{a.id}")
            if near:
                for forecast_id in hits:
                    store.add_ref(db, "forecast", forecast_id, "against", "episode", a.id)
                _notice(db, a, now)


def _quiet(db, task_id: str) -> set[str]:
    """Why no skill was used for a request, as nervous/reflex.py recorded it: `near_match`, one fitted but for its words,
    the kind of a name or a second fit; `limit`, none was looked for."""
    return {word for (word,) in db.execute(
        "SELECT json_extract(detail,'$.quiet') FROM web_events WHERE task_id=? AND kind='decision' AND "
        "json_extract(detail,'$.phase')='reflex' AND json_extract(detail,'$.quiet') IS NOT NULL", (task_id,))}


def _ready(db, a: Asked) -> bool:
    """Whether a skill of the class and kind of place was in use before the request was made: by when a skill in use came
    into use, or when the one that carried the request was decided on (it may have left use since)."""
    since = [at for (at,) in db.execute("SELECT state_at FROM nervous_skills WHERE state='active' AND intent_class=? AND "
                                        "env_class=?", (a.effect, a.env_class))]
    since += [at for (at,) in db.execute("SELECT decided_at FROM growth_opportunities WHERE decision='promote' AND "
                                         "decided_by=?", (f"skill:{a.skill}",))]
    return any(at < a.at for at in since)


def _notice(db, a: Asked, now: float) -> None:
    """A checked near match is a need of its own project, once. Where a skill of the class is in use its plan ends
    `covered`: it changes no skill."""
    if a.checked and db.execute("SELECT 1 FROM growth_refs WHERE owner_kind='opportunity' AND role='evidence' AND "
                                "kind='episode' AND ref=?", (a.id,)).fetchone() is None:
        process.notice(db, kind="atomic", source="near_match", environment=a.environment, env_class=a.env_class,
                       effect_class=a.effect, shape={"verbs": sorted(set(json.loads(a.verbs)))},
                       evidence=[("episode", a.id)], now=now, project=a.project)


def observed(db, forecast: dict) -> bool:
    """Whether nothing of a project's forecast's window is missing: nothing was forgotten since it was written, and every
    request made in the project within the window has finished."""
    if forecast["kind"] != "need" or forecast["project_digest"] is None or db.execute(
            "SELECT 1 FROM deletion_log WHERE target_kind NOT IN ('checkpoint','web_setting') AND requested_at>=?",
            (forecast["committed_at"],)).fetchone():
        return False
    unfinished = db.execute(
        "SELECT DISTINCT p.project FROM web_projects p JOIN web_tasks t ON p.kind='task' AND t.id=p.ref WHERE "
        "t.mode='act' AND t.created_at>? AND t.created_at<? AND NOT EXISTS (SELECT 1 FROM nervous_episodes e WHERE "
        "e.task_id=t.id AND e.outcome IS NOT NULL)", (forecast["committed_at"], forecast["expires_at"]))
    return forecast["project_digest"] not in {store.project_digest(db, p) for (p,) in unfinished}
