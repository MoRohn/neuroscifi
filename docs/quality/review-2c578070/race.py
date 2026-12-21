"""Force a real second-connection change inside a scripted generation."""

import json
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from behavior import ask, instance, learn, store, turn, T, Long


def scenario(path, change, projection):
    with (
        closing(instance.create(path, T)) as db,
        closing(instance.connect(path)) as writer,
    ):
        prior, _ = ask(db, "good evening", long=True)
        tid = prior["turn"]

        def mutate():
            if change == "sweep":
                learn.consolidate(writer, T + 1)
            elif change == "forget":
                store.forget_turns(writer, "owner", T + 1, turn_id=tid)
            elif change == "edit":
                with instance.write(writer):
                    writer.execute(
                        "update dialogue_turns set said='edited' where id=?", (tid,)
                    )

        raw = store.turns

        def projected(*a, **kw):
            rows = raw(*a, **kw)
            for row in rows:
                row.pop("examined", None)
            return rows

        with patch.object(store, "turns", projected if projection else raw):
            try:
                ask(db, "hello again", T + 2, long=True, model=Long(action=mutate))
                return "answered"
            except turn.Unanswered as e:
                return str(e)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        print(
            json.dumps(
                {
                    str(k): {
                        name: scenario(Path(d) / (str(k) + name), name, k)
                        for name in ["none", "sweep", "forget", "edit"]
                    }
                    for k in [False, True]
                },
                indent=2,
            )
        )
