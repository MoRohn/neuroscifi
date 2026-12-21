"""Three fresh processes, one disposable individual, loopback inference, no web."""
from contextlib import closing
import json
from multiprocessing import get_context
from pathlib import Path
import sqlite3
import tempfile
import time


def phase(path, start, n):
    from neuroscifi.dialogue import cli, learn, store as dialogue, turn
    from neuroscifi.inference import config, context
    from neuroscifi.inference.gateway import Gateway
    from neuroscifi.instance import store
    at = start + n * 86400
    with closing(store.connect(path) if n else store.create(path, start)) as db:
        if not n:
            config.set_config(db, {"base_url": "http://127.0.0.1:8811/v1", "model": context.SPARK_MODEL}, at)
        gateway = Gateway.from_db(db, path)
        def ask(words, person=dialogue.OWNER):
            out = turn.answer(db, words, at, person=person, surface="voice" if n else "console",
                              spoken=bool(n), gateway=gateway)
            print(json.dumps([n, words, out["said"], out.get("delivery")]), flush=True)
            return out["delivery"]

        if not n:
            ask("Speak faster.")
            ask("Speak more slowly.")
            ask("Less animation.")
            ask("Keep the humor, but be more direct.")
            ask("Be calmer when we’re working.")
        else:
            regular = ask("Hello.")
            assert regular["pace"] < 1 and regular["motion"] < .3
            assert ask("How do I sort a list in Python?")["motion"] < regular["motion"]
            if n == 1:
                ask("I live in Stonebay.")
                ask("I moved to Hillwick.")
                learn.consolidate(db, at + 10)
            else:
                guest = ask("Hello.", "b" * 64)
                assert guest["pace"] == 1 and guest["motion"] >= .5
                cli.change(db, dialogue.OWNER, {"reset": True}, at)
                assert ask("Hello.")["pace"] == 1


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        path, start = Path(d) / "new.sqlite", time.time()
        for n in range(3):
            child = get_context("spawn").Process(target=phase, args=(path, start, n))
            child.start()
            child.join()
            assert child.exitcode == 0
            with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
                assert not db.execute("select count(*) from web_tasks").fetchone()[0]
                notes = db.execute("select said,source,state,turn_id from dialogue_evidence "
                                   "where dimension='note' order by rowid").fetchall()
                print(json.dumps(notes), flush=True)
                if n < 2:
                    assert [r[2] for r in notes] == ["withdrawn", "active", "active"]
                    assert all(r[1] == "said" and r[3] for r in notes)
                else:
                    assert not notes
