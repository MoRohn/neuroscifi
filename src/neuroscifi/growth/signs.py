"""The needs that show in requests which did not go well (CONTINUAL, directive section 4): read from the local records of
the home requests of the last WINDOW seconds, as closed words, digests, times and counts. No model, no text of a request, no
name and no path is read, and none is kept: an opportunity gets the kind of place, the class, the verbs, how many requests
showed it, and references to them.

What shows a need (`SOURCES`, in this order when several show the same one), each a fixed rule:

- `correction`: the owner took a skill back. Its requests are those it was drawn from (record.refused_sources) and those it
  carried. An answer to a question the agent asks is not counted: the records tie none to a class of request.
- `retry`: the same request (its digest) made again within AGAIN of the time before, which did not end verified.
- `failure`: it ended `failed` or `exhausted`: not done, or stopped at a limit. One that was `refused` is a matter of
  permission, and one left `unverified` may have been done: neither is a failure.
- `abandoned`: the person cancelled it (`cancelled`, by that word; a stop of the whole machine's work is not theirs).
- `slow_path`: it ended verified, but took at least TWICE the median steps, or the median seconds, of the checked requests of
  its class before it, of which there are at least HISTORY, and at least MORE_STEPS steps or MORE_SECONDS seconds more.

A need is noted from FEWEST different requests on, never from one, and once a class, place and project: the requests of two
projects, or of one and of none, are never counted together. Requests from before the skill in use was made, or that a
closed opportunity of the class rested on, do not count again.

The class of a request that did not go well is not the one it has when it does: the class holds the parts of the steps that
passed. So it is that of the checked requests with the same verbs in the same kind of place when they agree on one, else its
own as recorded.

An opportunity noted here grants nothing and starts nothing. Nothing can be learned from what failed, so it waits as `noted`,
held for `evidence`, until ordinary use brings the checked requests any need rests on (`nervous.learn.needs`); then it takes
the steps, the trials and the gate as every need does (growth/steps.py). After WINDOW it expires.
"""
from __future__ import annotations

from collections import namedtuple
import json
from statistics import median

from . import process, store, vocab

DAY = 86400.0
WINDOW = 30 * DAY
FEWEST = 2
AGAIN = DAY
HISTORY = 5
TWICE = 2.0
MORE_STEPS, MORE_SECONDS = 2, 30.0
SOURCES = ("correction", "retry", "failure", "abandoned", "slow_path")
NOT_DONE = ("failed", "exhausted")
ASKED_AGAIN_AFTER = (*NOT_DONE, "unverified", "cancelled")

Request = namedtuple("Request", "id environment env_class effect verbs asked at ended outcome reason checked steps seconds "
                                "skill")
Need = namedtuple("Need", "source environment env_class effect verbs project requests")


def _requests(db, since: float) -> list[Request]:
    """The finished home requests, oldest first."""
    return [Request(*row[:4], tuple(json.loads(row[4])), *row[5:]) for row in db.execute(
        "SELECT id, environment, env_class, intent_class, verbs, objective_digest, started_at, finished_at, outcome, reason, "
        "outcome='verified' AND channel='independent', steps, max(finished_at-started_at, 0), "
        "CASE WHEN reflex THEN skill_id END FROM nervous_episodes WHERE origin='task' AND device='home' AND "
        "outcome IS NOT NULL AND finished_at>=? ORDER BY started_at, rowid", (since,))]


def _classes(asked: list[Request]) -> dict:
    """{request id: its class}: see the module docstring."""
    well = {}
    for r in asked:
        if r.checked:
            well.setdefault((r.environment, r.env_class, r.verbs), set()).add(r.effect)
    out = {}
    for r in asked:
        known = well.get((r.environment, r.env_class, r.verbs), ())
        out[r.id] = next(iter(known)) if not r.checked and len(known) == 1 else r.effect
    return out


def _shown(asked: list[Request]):
    """(source, request) of every request of the last WINDOW that shows a need by how it went."""
    before, history = {}, {}
    for r in asked:
        last = before.get(r.asked)
        if last is not None and last.outcome in ASKED_AGAIN_AFTER and r.at - last.ended <= AGAIN:
            yield "retry", r
        before[r.asked] = r
        if r.outcome in NOT_DONE:
            yield "failure", r
        elif (r.outcome, r.reason) == ("cancelled", "cancelled"):
            yield "abandoned", r
        elif r.checked:
            done = history.setdefault((r.environment, r.env_class, r.effect), [])
            if len(done) >= HISTORY and (_slow(r.steps, [d.steps for d in done], MORE_STEPS)
                                         or _slow(r.seconds, [d.seconds for d in done], MORE_SECONDS)):
                yield "slow_path", r
            done.append(r)


def _slow(took: float, usual: list, more: float) -> bool:
    middle = median(usual)
    return took >= TWICE * middle and took - middle >= more


def _corrected(db, since: float):
    """(environment, env_class, class, verbs, when, episode id) of every request of a skill the owner took back."""
    from ..nervous import record

    of = {}
    for row in record.skills(db):
        of.setdefault(row["lineage"], []).append(row)
    for lineage, rows in of.items():
        refused = record.refused_sources(db, lineage)
        for row in rows:
            drawn = refused & set(record.skill_sources(db, row["id"]))
            if row["state"] == "active" or row["state_at"] < since or not drawn:
                continue
            carried = [e for (e,) in db.execute("SELECT id FROM nervous_episodes WHERE skill_id=? AND reflex=1 AND "
                                                "origin='task' AND device='home'", (row["id"],))]
            for episode_id in (*sorted(drawn), *carried):
                yield row["environment"], row["env_class"], row["intent_class"], row["verbs"], row["state_at"], episode_id


def _rested_on(db, effect: str, env_class: str) -> set[str]:
    """The requests the closed acquisitions of a class rested on."""
    marks = ", ".join("?" * len(vocab.CLOSED_STATES))
    kinds = ", ".join("?" * len(process.ACQUIRED))
    return {ref for (ref,) in db.execute(
        "SELECT r.ref FROM growth_refs r JOIN growth_opportunities o ON r.owner_kind='opportunity' AND r.owner_id=o.id "
        f"WHERE r.role='evidence' AND r.kind='episode' AND o.effect_class=? AND o.env_class=? AND o.state IN ({marks}) "
        f"AND o.kind IN ({kinds})", (effect, env_class, *vocab.CLOSED_STATES, *process.ACQUIRED))}


def found(db, now: float) -> list[Need]:
    """The needs that show now, the source of each the first of SOURCES that shows it."""
    since, seen = now - WINDOW, {}
    asked = _requests(db, since)
    classes, owners = _classes(asked), {}

    def add(source, environment, env_class, effect, verbs, at, episode_id):
        if episode_id not in owners:
            owners[episode_id] = store.project_of(db, [("episode", episode_id)])
        need = (environment, env_class, effect, owners[episode_id])
        seen.setdefault(need, {}).setdefault(source, {})[episode_id] = (at, verbs)

    for environment, env_class, effect, verbs, at, episode_id in _corrected(db, since):
        add("correction", environment, env_class, effect, verbs, at, episode_id)
    for source, r in _shown(asked):
        add(source, r.environment, r.env_class, classes[r.id], r.verbs, r.ended, r.id)
    out = []
    for (environment, env_class, effect, project), by_source in sorted(seen.items(), key=lambda s: (*s[0][:3], s[0][3] or "")):
        used, after = _rested_on(db, effect, env_class), _in_use_since(db, environment, env_class, effect)
        # (what a skill was drawn from is what its own opportunity rested on: it is the taking back that is new)
        again = _corrected_at(db, env_class, effect, project)
        kept = {source: {e: verbs for e, (at, verbs) in of.items() if at > after and (
            at > again if source == "correction" else e not in used)} for source, of in by_source.items()}
        source = next((s for s in SOURCES if len(kept.get(s, ())) >= FEWEST), None)
        if source is not None:
            requests = kept[source]
            out.append(Need(source, environment, env_class, effect, sorted({v for vs in requests.values() for v in vs}),
                            project, sorted(requests)))
    return out


def _in_use_since(db, environment: str, env_class: str, effect: str) -> float:
    row = _serving(db, environment, env_class, effect)
    return row["created_at"] if row else 0.0


def _serving(db, environment: str, env_class: str, effect: str) -> dict | None:
    from ..nervous import learn, skills

    return learn.in_use(db, skills.lineage_of(environment, effect, env_class))


def _corrected_at(db, env_class: str, effect: str, project: str | None) -> float:
    """When a need was last noted for a correction of this class."""
    digest = None if project is None else store.project_digest(db, project)
    return db.execute("SELECT coalesce(max(created_at), 0) FROM growth_opportunities WHERE source='correction' AND "
                      "effect_class=? AND env_class=? AND project_digest IS ?", (effect, env_class, digest)).fetchone()[0]


def note(db, now: float) -> None:
    """Each need becomes an opportunity that waits, or evidence of the one that waits for it already. A class whose
    opportunity has begun gains nothing from it."""
    needs = found(db, now)
    if not needs:
        return
    with store.transaction(db):
        begun = {(o["effect_class"], o["env_class"], o["project_digest"]) for o in store.opportunities(
            db, states=[s for s in vocab.UNDECIDED_STATES if s != "noted"]) if o["kind"] in process.ACQUIRED}
        for need in needs:
            digest = None if need.project is None else store.project_digest(db, need.project)
            if (need.effect, need.env_class, digest) in begun:
                continue
            skill = _serving(db, need.environment, need.env_class, need.effect)
            noted = process.notice(
                db, kind="upgrade" if skill else "atomic", source=need.source, project=need.project,
                environment=need.environment, env_class=need.env_class, effect_class=need.effect,
                components=(skill["id"],) if skill else (), shape={"verbs": need.verbs, "requests": len(need.requests)},
                evidence=[("episode", e) for e in need.requests], now=now,
                counts={"corrected": 1} if need.source == "correction" else None)
            if noted.how == "new":
                store.update(db, noted.id, now, hold="evidence", expires_at=now + WINDOW)


def waits(held: dict) -> bool:
    """Whether an opportunity was noted here and has no checked requests to learn from yet."""
    return held["state"] == "noted" and held["source"] in SOURCES


def holds_back(db, need: dict) -> bool:
    """Whether a need of ordinary use (`nervous.learn.needs`) has nothing new for the opportunity that waits for its class
    and project: every one of its checked requests was seen by one that is closed, so what was turned down stays so."""
    whose = None if need["owner"] is None else store.project_digest(db, need["owner"])
    wanted = (need["intent_class"], need["env_class"], whose)
    return any(waits(o) and (o["effect_class"], o["env_class"], o["project_digest"]) == wanted
               for o in store.opportunities(db, states=("noted",))) and \
        set(need["episodes"]) <= _rested_on(db, *wanted[:2])
