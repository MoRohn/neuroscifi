"""Rows of an action task as lane N5's loop writes them (NERVOUS SPEC 4.3, 6.5, 8.8), inserted directly with SQL so the
readers of lane N7 (nervous/observe.py, status.py, explain.py, Presence, the self-description) are tested without
importing the loop. The shapes are the ones N7 assumes; the lead checks them against what N5 builds:

- `web_tasks`: mode `act`, status `queued`/`acting`/`completed`/`partial`/`failed`/`cancelled`, origin an owner word.
- `web_events` (8.8): `started` {"holder","phase","step"}; `stage` {"phase":"perceive","digest","entities","ms"};
  `decision` {"phase":"understand","intentions","goal"}; `decision` {"phase":"decide","step","level","device",
  "theta","explored"}; `decision` {"phase":"decide","step","refused"}; `stage` {"phase":"predict","step",
  "predicates"}; `stage` {"phase":"act","step","op","risk","ms"}; `stage` {"phase":"verify","step","verdict",
  "channel","failed","unexpected","error"}; `stage` {"phase":"adapt","step","rung"}; end `completed`/`partial`/
  `failed`/`cancelled` {"outcome","episode","reason"}.
- `nervous_episodes`, `nervous_steps`, `nervous_percepts`, `nervous_routes` (the `env_class = '*'` aggregate rows) as
  migration 30 defines them; `pending` with scope `web:action:<task id>` (6.5).
"""
import json

from neuroscifi.instance import store
from neuroscifi.nervous import record

ENV_CLASS = "0123456789abcdef"
INTENT_CLASS = "fedcba9876543210"


def digest(c: str) -> str:
    return c * 64


def task(db, task_id, *, status="completed", objective="create a file named todo.txt in Notes", at, origin="cli",
         error=None):
    finished = at + 30 if status in ("completed", "partial", "failed", "cancelled") else None
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, error, created_at, updated_at, "
                   "started_at, finished_at) VALUES(?, ?, 'act', ?, ?, ?, ?, ?, ?, ?)",
                   (task_id, objective, status, origin, error, at, finished or at, at + 1, finished))


def events(db, task_id, items, at):
    """items: [(kind, detail)], one second apart from `at`."""
    with store.write(db):
        for i, (kind, detail) in enumerate(items):
            db.execute("INSERT INTO web_events(task_id, kind, detail, created_at) VALUES(?, ?, ?, ?)",
                       (task_id, kind, json.dumps(detail), at + i))


def percept(db, d, *, environment="files", entities=3, at):
    with store.write(db):
        db.execute("INSERT INTO nervous_percepts(digest, environment, env_class, summary, entities, created_at, "
                   "used_at) VALUES(?, ?, ?, ?, ?, ?, ?)",
                   (d, environment, ENV_CLASS, json.dumps({"entities": []}), entities, at, at))


def episode(db, episode_id, task_id, *, at, outcome="verified", channel="independent", reason=None, steps=2,
            environment="files", initial=None, final=None, ceiling="persistent", verbs=("discover", "create"),
            model_calls=3, tokens=900, recoveries=0, seconds=12.5):
    with store.write(db):
        db.execute(
            "INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
            "objective_digest, ceiling, initial_digest, final_digest, outcome, channel, steps, model_calls, tokens, "
            "recoveries, seconds, reason, started_at, finished_at) VALUES(?, ?, 'task', 'home', ?, ?, ?, ?, ?, ?, ?, "
            "?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (episode_id, task_id, environment, ENV_CLASS, INTENT_CLASS, json.dumps(list(verbs)), digest("0"), ceiling,
             initial or digest("a"), final, outcome, channel if outcome else None, steps, model_calls, tokens,
             recoveries, seconds, reason, at, None if outcome is None else at + seconds))


def step(db, episode_id, n, *, at, verb="create", obj="a file named todo.txt", level="cli", op="write_file",
         risk="persistent", grant_id=None, refusal=None, result="performed", predicates=2, failed=(),
         verdict="pass", channel="independent", before=None, after=None, recovery=None, unexpected=0):
    decision = "refused" if refusal else "allowed"
    with store.write(db):
        db.execute(
            "INSERT INTO nervous_steps(episode_id, n, intention, level, op, target, args, risk, grant_id, decision, "
            "refusal, result, predicates, before_digest, after_digest, verdict, channel, failed, unexpected, "
            "recovery, latency_ms, tokens, device, at) VALUES(?, ?, ?, ?, ?, NULL, '{}', ?, ?, ?, ?, ?, ?, ?, ?, ?, "
            "?, ?, ?, ?, 40, 0, 'home', ?)",
            (episode_id, n, json.dumps({"i": n - 1, "verb": verb, "object": obj, "params": []}), level, op, risk,
             None if refusal else grant_id, decision, refusal, result,
             json.dumps([{"exists": {"path": f"p{i}"}} for i in range(predicates)]), before, after, verdict, channel,
             json.dumps(list(failed)), unexpected, recovery, at))


def route(db, *, environment="files", verb="create", level="cli", s=1.0, f=0.0, n=1, at):
    with store.write(db):
        db.execute("INSERT INTO nervous_routes(env_class, environment, verb, level, device, s, f, n, latency_ms, "
                   "tokens, updated_at) VALUES('*', ?, ?, ?, 'home', ?, ?, ?, 40, 0, ?)",
                   (environment, verb, level, s, f, n, at))


def question(db, task_id, *, at, text="Your Neuro agent was asked to organize in files (Photos), which no grant "
                                       "allows (the target is outside every grant). Nothing was done."):
    with store.write(db):
        return db.execute("INSERT INTO pending(epoch, kind, scope, question, created_at) VALUES(NULL, 'ask', ?, ?, ?)",
                          ("web:action:" + task_id, text, at)).lastrowid


def charge(db, grant_id, at, **counts):
    return record.charge(db, grant_id, record.day_of(at), **counts)


VERIFIED = "11111111-1111-4111-8111-111111111111"
REFUSED = "22222222-2222-4222-8222-222222222222"
EPISODE_V = "ne_" + "1" * 32
EPISODE_R = "ne_" + "2" * 32


def two_tasks(db, grant_id, at):
    """One finished, verified two-step action task in the granted folder and one refused at its first step (a target
    outside every grant), with their episodes, steps, percepts, routes, usage, events and the question the refusal
    opened. Returns (verified task id, refused task id)."""
    task(db, VERIFIED, at=at)
    percept(db, digest("a"), at=at + 2)
    percept(db, digest("b"), entities=4, at=at + 8)
    episode(db, EPISODE_V, VERIFIED, at=at + 1, final=digest("b"))
    step(db, EPISODE_V, 1, at=at + 4, verb="discover", obj="the Notes folder", op="list_dir", risk="observe",
         grant_id=grant_id, predicates=1, before=digest("a"), after=digest("a"))
    step(db, EPISODE_V, 2, at=at + 7, grant_id=grant_id, before=digest("a"), after=digest("b"))
    route(db, verb="discover", at=at + 5)
    route(db, verb="create", at=at + 8)
    charge(db, grant_id, at, tasks=1, operations=2)
    events(db, VERIFIED, [
        ("started", {"holder": "w1", "phase": "perceive", "step": 0}),
        ("stage", {"phase": "perceive", "digest": digest("a"), "entities": 3, "ms": 12}),
        ("decision", {"phase": "understand", "intentions": 2, "goal": 1}),
        ("decision", {"phase": "decide", "step": 1, "level": "cli", "device": "home", "theta": 0.81,
                      "explored": False}),
        ("stage", {"phase": "predict", "step": 1, "predicates": 1}),
        ("stage", {"phase": "act", "step": 1, "op": "list_dir", "risk": "observe", "ms": 3}),
        ("stage", {"phase": "verify", "step": 1, "verdict": "pass", "channel": "independent", "failed": 0,
                   "unexpected": 0, "error": 0}),
        ("decision", {"phase": "decide", "step": 2, "level": "cli", "device": "home", "theta": 0.77,
                      "explored": False}),
        ("stage", {"phase": "predict", "step": 2, "predicates": 2}),
        ("stage", {"phase": "act", "step": 2, "op": "write_file", "risk": "persistent", "ms": 5}),
        ("stage", {"phase": "verify", "step": 2, "verdict": "pass", "channel": "independent", "failed": 0,
                   "unexpected": 0, "error": 0}),
        ("completed", {"outcome": "verified", "episode": EPISODE_V, "reason": None}),
    ], at + 1)
    task(db, REFUSED, status="failed", objective="move my photos into Archive", at=at + 60,
         error="refused: out_of_scope")
    percept(db, digest("c"), at=at + 62)
    episode(db, EPISODE_R, REFUSED, at=at + 61, outcome="refused", channel="none", reason="out_of_scope", steps=1,
            initial=digest("c"), verbs=("organize",), model_calls=1, tokens=300, seconds=2.0)
    step(db, EPISODE_R, 1, at=at + 63, verb="organize", obj="the photos", op="move_path", refusal="out_of_scope",
         result="not_performed", predicates=0, verdict="unknown", channel="none", before=digest("c"))
    question(db, REFUSED, at=at + 63)
    events(db, REFUSED, [
        ("started", {"holder": "w1", "phase": "perceive", "step": 0}),
        ("decision", {"phase": "decide", "step": 1, "refused": "out_of_scope"}),
        ("failed", {"outcome": "refused", "episode": EPISODE_R, "reason": "out_of_scope"}),
    ], at + 61)
    return VERIFIED, REFUSED
