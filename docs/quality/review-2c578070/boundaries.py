"""Development probes for state transitions in the dialogue subsystem."""

import json
import tempfile
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from threading import Barrier

from behavior import (
    T,
    DAY,
    ask,
    config,
    store,
    turn,
    learn,
    instance,
    Model,
    TALK,
    three_conversations,
)


def trial(path, masked):
    db = instance.create(path, T)
    three_conversations(db)
    learn.consolidate(db, T + 4 * DAY)
    if masked:
        store.set_preference(db, "owner", "length", -1, T + 4 * DAY + 1)
    count = 0
    for i in range(60):
        r, _ = ask(db, "hello again", T + 5 * DAY + i * 12000)
        count += bool(r["applied"])
        if not store.habits(db, "owner", states=("trial",)):
            break
    db.close()
    with closing(instance.connect(path)) as db:
        (h,) = store.habits(db, "owner", states=("trial", "adopted", "retired"))
        return dict(turns=i + 1, applied=count, state=h["state"], basis=h["basis"])


def preference(path, switch):
    db = instance.create(path, T)
    config.set_(db, {"learn": switch}, T)
    for i in range(3):
        ask(db, "hello again", T + i * DAY)
        ask(db, "too long", T + i * DAY + 2)
    before = [e["source"] for e in store.evidence(db, "owner")]
    result = learn.consolidate(db, T + 4 * DAY)
    db.close()
    with closing(instance.connect(path)) as db:
        new = [ask(db, "hello again", T + 5 * DAY + i * 12000)[0] for i in range(42)]
        return dict(
            feedback=before,
            result=result,
            applied=sum(bool(r["applied"]) for r in new),
            state=[
                h["state"]
                for h in store.habits(
                    db, "owner", states=("trial", "adopted", "retired")
                )
            ],
        )


def duplicate(path):
    barrier = Barrier(2, timeout=5)

    class Wait(Model):
        def chat(self, *a, **kw):
            barrier.wait()
            return super().chat(*a, **kw)

    def client(i):
        with closing(instance.connect(path)) as db:
            try:
                return turn.answer(
                    db,
                    "good evening",
                    T,
                    surface="pocket",
                    request="dup",
                    gateway=Wait("Fine.", read=TALK),
                )["kind"]
            except Exception as err:
                return str(err)

    with closing(instance.create(path, T)) as db, ThreadPoolExecutor(2) as pool:
        outcomes = list(pool.map(client, range(2)))
        replay = turn.answer(db, "good evening", T + 1, surface="pocket", request="dup")
        return dict(
            simultaneous=outcomes,
            later=replay.get("replayed"),
            rows=len(store.turns(db, "owner")),
        )


def stop(path):
    class Stop(Model):
        def chat(self, *a, **kw):
            raise KeyboardInterrupt()

    with closing(instance.create(path, T)) as db:
        try:
            turn.answer(
                db,
                "good evening",
                T,
                surface="pocket",
                request="restart",
                gateway=Stop(read=TALK),
            )
        except KeyboardInterrupt:
            pass
    with closing(instance.connect(path)) as db:
        count = db.execute(
            "select count(*) from dialogue_turns where json_extract(detail,'$.pending')=1"
        ).fetchone()[0]
        try:
            result = turn.answer(
                db,
                "good evening",
                T + 1,
                surface="pocket",
                request="restart",
                gateway=Model("Fine.", read=TALK),
            )["kind"]
        except Exception as e:
            result = str(e)
        return dict(pending=count, retry=result, answered=len(store.turns(db, "owner")))


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        print(
            json.dumps(
                dict(
                    masked=trial(root / "m", True),
                    control=trial(root / "u", False),
                    off=preference(root / "off", False),
                    on=preference(root / "on", True),
                    duplicate=duplicate(root / "dup"),
                    interrupted=stop(root / "stop"),
                ),
                indent=2,
            )
        )
