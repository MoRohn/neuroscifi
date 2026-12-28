"""What the tests of growth/process.py share: a grant, an opportunity taken to a state by its own steps, and a worker
that performs one step. Times are the test's."""
import growthkit as kit
from growthkit import BOOT, DAY, OWNER, PERIOD, T0
from neuroscifi.growth import process, queue
from neuroscifi.growth import store as growth

CONTRACT = {"checker": "sandbox_post", "trials": 2, "floor": 0.7, "collateral": 0}
FORECAST = {"probability": 0.6, "inputs": {"uses_30d": 2.5}, "version": "fixed_value", "expires_at": T0 + DAY}
ACTIVE = "skill:" + kit.skill_id(1)


def clock(now=T0 + 10, mono=100.0, boot=BOOT):
    return process.Clock(now, mono, boot)


def grant(db, n=1, *, environment="files", scope=("path_prefix", "/home/x/letters"), expires_at=None):
    kit.write(db, "INSERT INTO nervous_grants(id, device, environment, scope_kind, scope_value, risk_max, origins, "
                  "network, live_session, budget, created_at, created_by, expires_at) VALUES(?, 'home', ?, ?, ?, "
                  "'persistent', '[\"cli\"]', 0, 0, "
                  "'{\"tasks_per_day\":9,\"operations_per_day\":99,\"outward_per_day\":0}', ?, 'owner_cli', ?)",
              (f"ng_{n:032x}", environment, *scope, T0 - DAY, expires_at))


def revoke(db, n=1, now=T0 + 20):
    kit.write(db, "UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE id=?", (now, f"ng_{n:032x}"))


def notice(db, *episodes, now=T0, **kw):
    return process.notice(db, **{"kind": "atomic", "source": "repeat_success", "environment": "files",
                                 "env_class": kit.CLASS, "effect_class": kit.EFFECT, "shape": {"slots": 2},
                                 "evidence": [("episode", kit.episode_id(n)) for n in episodes], "now": now} | kw)


def plan(chosen="induce", **kw):
    return process.Plan(**{"chosen": chosen, "alternatives": [{"way": chosen, "value": 9}, {"way": "none", "value": 0}],
                           "contract": CONTRACT, "expires_at": T0 + 30 * DAY, "forecast": FORECAST} | kw)


def lease(db, step, holder=OWNER, at=None, **kw):
    return process.take(db, step, holder, at or clock(), **{"mode": "rest", "owner_ref": PERIOD} | kw)


def finish(db, step, result, *, holder=OWNER, now=T0 + 10):
    """The step taken, intended and completed, with no work in between."""
    assert lease(db, step, holder, clock(now))
    queue.intend(db, step, holder, {"attempt": 1})
    process.complete(db, step, holder, now, result)


def promoted(db, n=1):
    """Skill `n`, proposed until here, enters routing as the gate would do it."""
    kit.write(db, "UPDATE nervous_skills SET state='eligible', reason='trials_passed' WHERE id=? AND state='proposed'",
              (kit.skill_id(n),))
    kit.write(db, "UPDATE nervous_skills SET state='active', reason='validated' WHERE id=?", (kit.skill_id(n),))


def to(db, oid, state):
    """Take an opportunity to `state` by completing its steps; skill 1 is what it builds."""
    results = {"plan": process.Result(plan=plan()), "induce": process.Result({"skill": ACTIVE}),
               "trial": process.Result({"trials": 1, "passed": 1}),
               "gate": process.Result({"decision": "promote", "reason": "validated", "skill": ACTIVE})}
    for _ in range(9):
        if growth.get(db, oid)["state"] == state:
            return
        step = process.queue_next(db, oid, T0 + 10)
        kind = queue.get(db, step)["kind"]
        if kind == "gate":
            promoted(db)
        finish(db, step, results[kind])
    assert growth.get(db, oid)["state"] == state
