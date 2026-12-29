"""What the growth and Rest store tests share: an individual with an action task, its episode, a skill, knowledge, a
claim, and the calls that write a full set of growth rows. Times are the test's; nothing here reads a clock."""
from __future__ import annotations

import json

from neuroscifi.growth import discovery, forecasts, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import store
from neuroscifi.webcortex import projects

T0 = 1_800_000_000.0
DAY = 86400.0
BOOT = "boot-1"
OWNER = "h:1:1:rest"                            # (not a process of this host, so never "dead")
PERIOD = "period:rp_" + "1" * 32
CYCLE = "cycle:slc_" + "2" * 32
CLASS, EFFECT, SUBJECT = "a" * 16, "b" * 16, "c" * 16
FAMILY = "pocket:" + "d" * 16
WON = {"fixes": 6, "breaks": 0, "lost_correct": 0, "sound": 6, "defective": 6, "unstable": 0, "cost_ratio": 1.0}


def task_id(n: int) -> str:
    return f"{n:08x}-0000-4000-8000-000000000000"


def episode_id(n: int) -> str:
    return "ne_" + f"{n:032x}"


def skill_id(n: int) -> str:
    return "nk_" + f"{n:032x}"


def individual(path):
    return store.create(path, T0)


def write(db, sql, params=()):
    with store.write(db):
        return db.execute(sql, params)


def task(db, n: int) -> str:
    """An action task with a finished episode; returns the task's id."""
    write(db, "INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at) "
              "VALUES(?, ?, 'act', 'completed', 'cli', ?, ?)", (task_id(n), f"put file {n} in its folder", T0, T0))
    write(db, "INSERT INTO nervous_episodes(id, task_id, origin, device, environment, env_class, intent_class, verbs, "
              "objective_digest, ceiling, initial_digest, started_at) VALUES(?, ?, 'task', 'home', 'files', ?, ?, "
              "'[\"create\"]', ?, 'persistent', ?, ?)",
          (episode_id(n), task_id(n), CLASS, EFFECT, "0" * 64, "1" * 64, T0))
    return task_id(n)


def knowledge(db, n: int) -> int:
    write(db, "INSERT INTO web_knowledge(id, key, version, statement, status, confidence, uncertainty, freshness_class, "
              "first_verified_at, last_verified_at, created_at, updated_at) "
              "VALUES(?, ?, 1, 'Plover exists.', 'accepted', 0.5, 0.5, 'stable', ?, ?, ?, ?)",
          (n, f"plover {n}", T0, T0, T0, T0))
    return n


def claim(db, n: int, of: int) -> str:
    """Claim `n` as held by task `of` (one claim id may be held by several tasks)."""
    write(db, "INSERT INTO web_claims(id, task_id, text, key, kind, polarity, source_url, domain, retrieved_at, "
              "created_at) VALUES(?, ?, 'Plover exists.', 'plover', 'finding', 1, 'https://example.org/p', "
              "'example.org', ?, ?)", (f"{n:024x}", task_id(of), T0, T0))
    return f"{n:024x}"


def skill(db, n: int, *, source: int | None = None, state: str = "active", reason: str = "owner") -> str:
    """A skill, resting on the episode of task `source` when one is given."""
    write(db, "INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, intent_class, "
              "verbs, body, body_digest, support, origin_device, created_at, state_at, updated_at) "
              "VALUES(?, ?, 1, ?, ?, 'files', ?, ?, '[\"create\"]', ?, ?, 2, 'home', ?, ?, ?)",
          (skill_id(n), f"{n:016x}", state, reason, CLASS, EFFECT,
           json.dumps({"steps": [], "sources": [] if source is None else [episode_id(source)], "held": []}), f"{n:064x}",
           T0, T0, T0))
    if source is not None:
        write(db, "INSERT INTO nervous_refs(owner_kind, owner_id, kind, ref) VALUES('skill', ?, 'episode', ?)",
              (skill_id(n), episode_id(source)))
    return skill_id(n)


def tag(db, project: str, *tasks) -> None:
    """The owner's tag of tasks, in its stored form."""
    with store.write(db):
        for n in tasks:
            projects.tag(db, "task", task_id(n), projects.name(project))


def opportunity(db, evidence, *, now=T0, kind="atomic", effect_class=EFFECT, **kw) -> str:
    noted = growth.note(db, kind=kind, source="repeat_success", environment="files", env_class=CLASS,
                        effect_class=effect_class, shape={"verbs": ["create"], "slots": 2}, evidence=evidence, now=now,
                        **kw)
    assert noted.new
    return noted.id


def walk(db, oid: str, *states, now=T0) -> None:
    """Move an opportunity along `states`, from the state it is in."""
    for state in states:
        growth.advance(db, oid, growth.get(db, oid)["state"], state, now)


TO_GATED = ("screened", "planned", "building", "testing", "gated")


def lease(db, step: str, holder: str = OWNER, *, now=T0, mono=100.0, boot=BOOT, mode="rest", owner_ref=PERIOD, **kw):
    return queue.take(db, step, holder, mode=mode, owner_ref=owner_ref, now=now, mono=mono, boot=boot, **kw)


def forecast(db, *, now=T0, **kw) -> str:
    return forecasts.commit(db, **{"kind": "need", "subject": "files_create", "inputs": {"seen": 3},
                                   "version": "need_v1", "check_word": "request_matched", "now": now,
                                   "expires_at": now + DAY, "probability": 0.25} | kw)


def source(db, n: int, task: str, **kw) -> str:
    return discovery.add_source(db, **{"type": "repository", "upstream": f"{n:032x}", "version": "1.2.0",
                                       "url": f"https://example.org/{n}", "task_id": task,
                                       "content_digest": f"{n:064x}", "evidence": "live", "now": T0} | kw)


def rows(db, table: str) -> list:
    return db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()


def refs(db) -> set:
    return set(db.execute("SELECT owner_kind, role, kind, ref FROM growth_refs"))


def as_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))
