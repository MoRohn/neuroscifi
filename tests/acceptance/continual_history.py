"""A hand-written past of one scratch profile in which the first way of deciding when a skill is tried again kept losing:
every rule is the product's own, only the rows are written here. It gives the method loop something to find, so that a test
can see it work, or see that it does not. It is no evidence of any kind, and no case of section 10.7: no faulty method is
planted, and none can be."""
import json
import sqlite3
from contextlib import closing

from neuroscifi.growth import cases, forecasts, methods
from neuroscifi.instance import store

DAY = 86400.0
SLOT = ("retention", "due")
BODY = {"schema": "skill1", "environment": "files", "env_class": "a" * 16, "verbs": ["organize"], "params": [], "steps": [
    {"i": 0, "verb": "organize", "level": "cli", "op": "move_path", "expect": []}], "pre": [], "post": [], "uses": [],
    "sources": [], "held": []}


def losing_retention(profile, now, *, each=40, first=1):
    """`each` skills that had shown nothing and failed 20 days after they were put in use, before their check at 30; `each`
    that had passed 20 trials and were still good at that check. A profile draws by its own random id which lineage may show a
    fault and which is held out, so each lineage is numbered to fall where it is wanted: every second one is held out, in
    every profile. `first`: the number of the first, for a second past in one profile."""
    with closing(store.open_existing(profile)) as db:
        version = methods.active(db, *SLOT, now)[0]
        for n in range(2 * each):
            lost, skill = n < each, f"nk_{n + first:032x}"
            lineage = next(name for k in range(1000) if cases.half(
                db, *SLOT, name := f"{(n + first) * 1000 + k:016x}") == n % 2)
            made, end = now - 100 * DAY, now - (80 if lost else 70) * DAY
            if lost:                                            # (a fault is looked for in the last 30 days)
                made, end = now - 25 * DAY, now - 5 * DAY
            with store.write(db):
                db.execute(
                    "INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, intent_class, verbs, "
                    "body, body_digest, support, origin_device, trials_passed, live_passed, live_failed, created_at, state_at, "
                    "updated_at) VALUES(?, ?, 1, ?, ?, 'files', ?, ?, '[\"organize\"]', ?, ?, 2, 'home', ?, ?, ?, ?, ?, ?)",
                    (skill, lineage, "rolled_back" if lost else "superseded",
                     "live_failure" if lost else "superseded_by_version", "a" * 16, f"{n + first:016x}", json.dumps(BODY),
                     f"{n + first:064x}", 0 if lost else 20, 8, 2 if lost else 0, made, end, end))
                for v in range(0 if lost else 20):
                    db.execute("INSERT INTO nervous_trials(id, skill_id, kind, subject, passed, detail, at) "
                               "VALUES(?, ?, 'sandbox', 'sandbox', 1, ?, ?)",
                               (f"nt_{(n + first) * 1000 + v:032x}", skill, json.dumps({"variant": v}), made))
                methods.link(db, skill, *SLOT, version)
            due = made + 30 * DAY
            said = forecasts.commit(db, kind="hypothesis", subject=skill, check_word="delayed_success", now=made, due_at=due,
                                    expires_at=due + 60 * DAY, probability=0.9, inputs={"after_s": int(30 * DAY)},
                                    version="fixed_30")
            if not lost:
                forecasts.resolve(db, said, "hit", due)


def stored(profile, sql):
    with closing(sqlite3.connect(profile)) as db:
        return db.execute(sql).fetchall()
