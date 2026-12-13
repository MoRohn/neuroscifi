"""Read-only figures for Presence, `self_description` and `internal_state` (NERVOUS SPEC section 16), and for the
sentences of `nsf nervous status` and `nsf nervous explain` (nervous/status.py, nervous/explain.py).

Every figure is read from a stored row: the grants (`nervous_grants`), the day's usage (`nervous_usage`), the action
tasks (`web_tasks` rows with `mode = 'act'`) and their events (`web_events`), the episodes and steps
(`nervous_episodes`, `nervous_steps`), the percept summaries (`nervous_percepts`), the routing statistics
(`nervous_routes`, the environment-kind aggregate rows `env_class = '*'`), and the skills and devices tables
(`nervous_skills`, migration 31; `nervous_devices`, migration 32) when the file has them. A table this file does not
have reads as holding no row, which is what it holds; nothing is estimated. Days are UTC days (assumption A9).

This module imports `nervous.vocab` and the read side of `nervous.config` only, plus SQL reads (SPEC 2.1), so that the
three seams (presence/aggregator.py, self_description.py, internal_state.py, inside the MCS pinned closure) reach
nothing else of the package. It never writes, never starts a process and never probes a level: what each level can do
on this machine right now is `nsf nervous probe` (nervous/cli.py).

- `live_grants(db, now)`, `any_live(db, now)`: the grants in force (unrevoked, unexpired).
- `act(db, now)`: the self-description's `can.act` value, None while no grant is in force and the settings row reads
  well (the record is then what it was without this package).
- `figures(db, now)`: the internal-state record's `nervous` numbers, None while no grant is in force.
- `acting(db)`: the action tasks queued or acting (the self-description's `doing.acting`).
- the readers `explain.py` and `status.py` build their sentences from: `today`, `active_tasks`, `reliability`,
  `skills`, `devices`, `task`, `latest_act_task`, `episodes_of`, `episode`, `steps`, `percept`, `events`,
  `question`, `skills_from`.
"""

from __future__ import annotations

from datetime import datetime, timezone
import json
import os

from . import config, vocab

ENVIRONMENTS_SHOWN = 12        # SPEC 16.2: at most this many environments in `can.act`
RATE_STEPS = 50                # SPEC 16.2: `verified_step_rate_50` reads the latest this many checked steps
ACTIVE = ("queued", "acting")
ITEMS = 8
GRANT_COLUMNS = ("id", "device", "environment", "scope_kind", "scope_value", "risk_max", "origins", "network",
                 "live_session", "budget", "detail", "created_at", "expires_at", "revoked_at", "note")
EPISODE_COLUMNS = ("id", "task_id", "origin", "device", "environment", "env_class", "intent_class", "verbs",
                   "objective_digest", "ceiling", "initial_digest", "final_digest", "outcome", "channel", "reflex",
                   "skill_id", "steps", "model_calls", "tokens", "recoveries", "seconds", "reason", "started_at",
                   "finished_at")
STEP_COLUMNS = ("episode_id", "n", "intention", "level", "op", "target", "args", "risk", "grant_id", "decision",
                "refusal", "result", "predicates", "before_digest", "after_digest", "verdict", "channel", "failed",
                "unexpected", "prediction_error", "recovery", "latency_ms", "tokens", "device", "at")
TASK_COLUMNS = ("id", "objective", "mode", "status", "origin", "family", "error", "created_at", "started_at",
                "finished_at", "cancel_requested")


def settings(db) -> config.Loaded:
    """The nervous settings as saved (read only): `halted`, `problem`, who wrote them and when."""
    return config.load(db)


def present(db, table: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone() is not None


def day_of(now: float) -> str:
    """The UTC day of `now`, YYYY-MM-DD (the day `nervous_usage` is kept by)."""
    return datetime.fromtimestamp(now, timezone.utc).strftime("%Y-%m-%d")


def day_start(now: float) -> float:
    """The instant the UTC day of `now` began."""
    moment = datetime.fromtimestamp(now, timezone.utc)
    return moment.replace(hour=0, minute=0, second=0, microsecond=0).timestamp()


def _json(text, default):
    try:
        value = json.loads(text) if text else default
    except (TypeError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


# ---- grants ----------------------------------------------------------------------------------------------------------

def _grant(row) -> dict:
    out = dict(zip(GRANT_COLUMNS, row))
    out["origins"] = _json(out["origins"], [])
    out["budget"] = _json(out["budget"], {})
    out["detail"] = _json(out["detail"], {})
    out["network"], out["live_session"] = bool(out["network"]), bool(out["live_session"])
    return out


def live_grants(db, now: float) -> list[dict]:
    """The grants in force at `now` (unrevoked, unexpired), oldest first; [] on a file without the table."""
    if not present(db, "nervous_grants"):
        return []
    return [_grant(r) for r in db.execute(
        f"SELECT {', '.join(GRANT_COLUMNS)} FROM nervous_grants WHERE revoked_at IS NULL AND (expires_at IS NULL OR "
        "expires_at > ?) ORDER BY created_at, id", (now,))]


def any_live(db, now: float) -> bool:
    if not present(db, "nervous_grants"):
        return False
    return db.execute("SELECT 1 FROM nervous_grants WHERE revoked_at IS NULL AND (expires_at IS NULL OR "
                      "expires_at > ?) LIMIT 1", (now,)).fetchone() is not None


def usage(db, now: float) -> dict:
    """{grant id: {"tasks", "operations", "outward"}} charged on the UTC day of `now`."""
    if not present(db, "nervous_usage"):
        return {}
    return {g: {"tasks": t, "operations": o, "outward": w} for g, t, o, w in db.execute(
        "SELECT grant_id, tasks, operations, outward FROM nervous_usage WHERE day=?", (day_of(now),))}


def place(grant: dict) -> str:
    """A grant's place by name: a folder or a workspace by its last part (the full path is `nsf nervous grants`'),
    the other scopes by their stored value."""
    if grant["scope_kind"] == "path_prefix":
        return os.path.basename(grant["scope_value"].rstrip("/")) or grant["scope_value"]
    if grant["scope_kind"] == "command_family":
        cwd = str((grant["detail"] or {}).get("cwd") or "")
        return f"{grant['scope_value']} in {os.path.basename(cwd.rstrip('/')) or cwd}" if cwd else grant["scope_value"]
    return grant["scope_value"]


# ---- tasks, steps, routes, skills, devices ---------------------------------------------------------------------------

def acting(db) -> int:
    """The action tasks queued or acting."""
    if not present(db, "web_tasks"):
        return 0
    return db.execute("SELECT count(*) FROM web_tasks WHERE mode='act' AND status IN ('queued','acting')").fetchone()[0]


def active_tasks(db, limit: int = ITEMS) -> list[dict]:
    """The action tasks queued or acting, newest first."""
    if not present(db, "web_tasks"):
        return []
    return [dict(zip(TASK_COLUMNS, r)) for r in db.execute(
        f"SELECT {', '.join(TASK_COLUMNS)} FROM web_tasks WHERE mode='act' AND status IN ('queued','acting') "
        "ORDER BY created_at DESC, rowid DESC LIMIT ?", (limit,))]


def today(db, now: float) -> dict:
    """What happened on the UTC day of `now`: action tasks submitted (`web_tasks`), operations charged
    (`nervous_usage`), and the steps taken that day by how they ended (`nervous_steps`): passed (allowed, verdict
    pass, checked another way: channel `independent`), passed in the same place only (allowed, verdict pass, channel
    `same_channel`: v1 N2, never counted as checked), failed (allowed, verdict fail or a perform error), unchecked
    (allowed, performed, verdict unknown), refused, still performing (in an episode not yet finished) and cut off
    (`performing` in a finished episode: it may or may not have happened, AMENDMENTS D3). v1 N2 (spec-v1 N-e):
    `ended`, the action tasks that ended that day by their report's outcome (`result.action.outcome`)."""
    start = day_start(now)
    out = {"tasks": 0, "operations": sum(u["operations"] for u in usage(db, now).values()), "passed": 0,
           "same_place": 0, "failed": 0, "unchecked": 0, "refused": 0, "performing": 0, "cut_off": 0, "ended": {}}
    if present(db, "web_tasks"):
        out["tasks"] = db.execute("SELECT count(*) FROM web_tasks WHERE mode='act' AND created_at>=?",
                                  (start,)).fetchone()[0]
        out["ended"] = {o: n for o, n in db.execute(
            "SELECT json_extract(result, '$.action.outcome') AS o, count(*) FROM web_tasks WHERE mode='act' AND "
            "finished_at>=? AND json_valid(result) AND o IS NOT NULL GROUP BY o", (start,))
            if o in vocab.EPISODE_OUTCOMES}
    if present(db, "nervous_steps"):
        ended = "(SELECT outcome FROM nervous_episodes e WHERE e.id = nervous_steps.episode_id) IS NOT NULL"
        row = db.execute(
            "SELECT coalesce(sum(decision='allowed' AND result<>'performing' AND verdict='pass' "
            "AND channel='independent'),0), "
            "coalesce(sum(decision='allowed' AND result<>'performing' AND verdict='pass' "
            "AND channel<>'independent'),0), "
            "coalesce(sum(decision='allowed' AND result<>'performing' AND (verdict='fail' OR result='error')),0), "
            "coalesce(sum(decision='allowed' AND result='performed' AND verdict='unknown'),0), "
            f"coalesce(sum(decision='refused'),0), coalesce(sum(result='performing' AND NOT {ended}),0), "
            f"coalesce(sum(result='performing' AND {ended}),0) "
            "FROM nervous_steps WHERE at>=?", (start,)).fetchone()
        out.update(zip(("passed", "same_place", "failed", "unchecked", "refused", "performing", "cut_off"), row))
    return out


def verified_step_rate(db, n: int = RATE_STEPS) -> float | None:
    """The share of the latest `n` allowed steps that were checked (verdict pass or fail) whose verdict was pass;
    None when no step was checked."""
    if not present(db, "nervous_steps"):
        return None
    passed, checked = db.execute(
        "SELECT coalesce(sum(verdict='pass'),0), count(*) FROM (SELECT verdict FROM nervous_steps WHERE "
        "decision='allowed' AND verdict IN ('pass','fail') ORDER BY at DESC, rowid DESC LIMIT ?)", (n,)).fetchone()
    return None if not checked else round(passed / checked, 4)


def reliability(db, device: str = "home") -> dict:
    """{environment kind: {level: {"operations", "passed", "failed"}}} from the routing statistics' aggregate rows
    (`env_class = '*'`) of `device`, summed over verbs: `operations` is the count of performed steps, `passed` and
    `failed` the decayed counts (recent steps weigh more; an unchecked step adds half to each)."""
    if not present(db, "nervous_routes"):
        return {}
    out: dict = {}
    for kind, level, n, s, f in db.execute(
            "SELECT environment, level, sum(n), sum(s), sum(f) FROM nervous_routes WHERE env_class='*' AND device=? "
            "GROUP BY environment, level", (device,)):
        out.setdefault(kind, {})[level] = {"operations": n, "passed": round(s, 3), "failed": round(f, 3)}
    return {k: {lv: out[k][lv] for lv in vocab.LEVELS if lv in out[k]} for k in vocab.ENVIRONMENT_KINDS if k in out}


def skills(db) -> dict:
    """{"active", "eligible", "proposed"}: the skills by state (`nervous_skills`, migration 31; none before it)."""
    out = {"active": 0, "eligible": 0, "proposed": 0}
    if present(db, "nervous_skills"):
        for state, n in db.execute("SELECT state, count(*) FROM nervous_skills WHERE state IN ('active','eligible',"
                                   "'proposed') GROUP BY state"):
            out[state] = n
    return out


def devices(db) -> int:
    """The devices enrolled (`nervous_devices`, migration 32; none before it)."""
    if not present(db, "nervous_devices"):
        return 0
    return db.execute("SELECT count(*) FROM nervous_devices WHERE state='enrolled'").fetchone()[0]


# ---- the seams' values -----------------------------------------------------------------------------------------------

def act(db, now: float) -> dict | None:
    """`can.act` of the self-description (SPEC 16.2), None while no grant is in force and the settings row reads well.
    `environments`: each grant in force (at most ENVIRONMENTS_SHOWN, oldest first) with its kind, place, risk in
    words, id, device, daily budget and what was charged today; `levels`: per environment kind, the levels that have
    acted there (the routing statistics; what each can do now is `nsf nervous probe`); `reliability`: those levels'
    counts; `skills`, `devices`, `halted`, `problem` (the settings row's ERRORS word or None)."""
    loaded = config.load(db)
    grants = live_grants(db, now)
    if not grants and loaded.problem is None:
        return None
    used = usage(db, now)
    environments = [{"kind": g["environment"], "name": place(g), "up_to": vocab.RISK_WORDS[g["risk_max"]],
                     "grant": g["id"], "device": g["device"], "budget": g["budget"],
                     "used_today": used.get(g["id"], {"tasks": 0, "operations": 0, "outward": 0}),
                     "expires_at": g["expires_at"]} for g in grants[:ENVIRONMENTS_SHOWN]]
    routes = reliability(db)
    return {"environments": environments, "levels": {k: list(v) for k, v in routes.items()},
            "reliability": routes, "skills": skills(db), "devices": devices(db), "halted": loaded.config.halted,
            "problem": loaded.problem}


def figures(db, now: float) -> dict | None:
    """The internal-state record's `nervous` numbers (SPEC 16.2), None while no grant is in force."""
    grants = live_grants(db, now)
    if not grants:
        return None
    day = today(db, now)
    return {"grants": len(grants), "act_tasks_today": day["tasks"], "operations_today": day["operations"],
            "verified_step_rate_50": verified_step_rate(db), "skills_active": skills(db)["active"],
            "devices": devices(db)}


# ---- what explain reads ----------------------------------------------------------------------------------------------

def task(db, task_id: str) -> dict | None:
    if not present(db, "web_tasks"):
        return None
    row = db.execute(f"SELECT {', '.join(TASK_COLUMNS)} FROM web_tasks WHERE id=?", (task_id,)).fetchone()
    return None if row is None else dict(zip(TASK_COLUMNS, row))


def latest_act_task(db) -> dict | None:
    if not present(db, "web_tasks"):
        return None
    row = db.execute(f"SELECT {', '.join(TASK_COLUMNS)} FROM web_tasks WHERE mode='act' ORDER BY created_at DESC, "
                     "rowid DESC LIMIT 1").fetchone()
    return None if row is None else dict(zip(TASK_COLUMNS, row))


def report_text(db, task_id: str) -> str | None:
    """v1 N2: the first sentence of a finished action task's report (`web_tasks.result`), or None."""
    if not present(db, "web_tasks"):
        return None
    row = db.execute("SELECT json_extract(result, '$.answer[0].text') FROM web_tasks WHERE id=? AND json_valid(result)",
                     (task_id,)).fetchone()
    return row[0] if row and isinstance(row[0], str) else None


def _episode(row) -> dict:
    out = dict(zip(EPISODE_COLUMNS, row))
    out["verbs"] = _json(out["verbs"], [])
    return out


def episode(db, episode_id: str) -> dict | None:
    if not present(db, "nervous_episodes"):
        return None
    row = db.execute(f"SELECT {', '.join(EPISODE_COLUMNS)} FROM nervous_episodes WHERE id=?",
                     (episode_id,)).fetchone()
    return None if row is None else _episode(row)


def episodes_of(db, task_id: str) -> list[dict]:
    if not present(db, "nervous_episodes"):
        return []
    return [_episode(r) for r in db.execute(f"SELECT {', '.join(EPISODE_COLUMNS)} FROM nervous_episodes WHERE "
                                            "task_id=? ORDER BY started_at, id", (task_id,))]


def steps(db, episode_id: str) -> list[dict]:
    if not present(db, "nervous_steps"):
        return []
    out = []
    for row in db.execute(f"SELECT {', '.join(STEP_COLUMNS)} FROM nervous_steps WHERE episode_id=? ORDER BY n",
                          (episode_id,)):
        step = dict(zip(STEP_COLUMNS, row))
        step["intention"] = _json(step["intention"], {})
        step["predicates"] = _json(step["predicates"], [])
        step["failed"] = _json(step["failed"], [])
        step["args"] = _json(step["args"], {})
        out.append(step)
    return out


def percept(db, digest: str | None) -> dict | None:
    """A percept summary's row without its summary: environment, class, entities, when it was taken."""
    if digest is None or not present(db, "nervous_percepts"):
        return None
    row = db.execute("SELECT digest, environment, env_class, entities, created_at FROM nervous_percepts WHERE "
                     "digest=?", (digest,)).fetchone()
    return None if row is None else dict(zip(("digest", "environment", "env_class", "entities", "created_at"), row))


def events(db, task_id: str) -> list[dict]:
    if not present(db, "web_events"):
        return []
    return [{"id": i, "kind": k, "stage": s, "detail": _json(d, {}), "at": t} for i, k, s, d, t in db.execute(
        "SELECT id, kind, stage, detail, created_at FROM web_events WHERE task_id=? ORDER BY id", (task_id,))]


def question(db, task_id: str) -> dict | None:
    """The pending question an action task opened (scope `web:action:<task id>`, SPEC 6.5), newest first."""
    row = db.execute("SELECT id, created_at, resolved_at, resolution FROM pending WHERE scope=? ORDER BY id DESC "
                     "LIMIT 1", ("web:action:" + task_id,)).fetchone()
    return None if row is None else dict(zip(("id", "created_at", "resolved_at", "resolution"), row))


def skills_from(db, episode_id: str) -> list[dict]:
    """The skills that name the episode as a source (`nervous_refs` owner `skill`; `nervous_skills` from migration
    31), with their state."""
    if not present(db, "nervous_skills") or not present(db, "nervous_refs"):
        return []
    return [{"id": i, "state": s} for i, s in db.execute(
        "SELECT s.id, s.state FROM nervous_refs r JOIN nervous_skills s ON s.id = r.owner_id WHERE "
        "r.owner_kind='skill' AND r.kind='episode' AND r.ref=? ORDER BY s.id", (episode_id,))]


def routes_for(db, environment: str, pairs, device: str = "home") -> list[dict]:
    """The aggregate routing rows of `environment` for each (verb, level) of `pairs`, as they stand now."""
    if not present(db, "nervous_routes"):
        return []
    out = []
    for verb, level in pairs:
        row = db.execute("SELECT n, s, f, updated_at FROM nervous_routes WHERE env_class='*' AND environment=? AND "
                         "verb=? AND level=? AND device=?", (environment, verb, level, device)).fetchone()
        if row is not None:
            out.append({"verb": verb, "level": level, "operations": row[0], "passed": round(row[1], 3),
                        "failed": round(row[2], 3), "updated_at": row[3]})
    return out


__all__ = ["ACTIVE", "ENVIRONMENTS_SHOWN", "RATE_STEPS", "act", "acting", "active_tasks", "any_live", "day_of",
           "day_start", "devices", "episode", "episodes_of", "events", "figures", "latest_act_task", "live_grants",
           "percept", "place", "present", "question", "reliability", "report_text", "routes_for", "settings", "skills",
           "skills_from", "steps", "task", "today", "usage", "verified_step_rate"]
