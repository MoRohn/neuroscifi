"""Opt-in loopback Spark check. Each phase uses a new interpreter and a disposable individual."""
from __future__ import annotations

import argparse
from contextlib import closing
import json
import multiprocessing
from pathlib import Path
import sqlite3
import tempfile
import time

DAY = 86400
PHASES = (
    ("I live in Stonebay.", "I moved to Hillwick.", "Where do I live?"),
    ("Here is an excerpt.\n```text\nI live in Fernhaven.\n```", "> I live in Hazelmoor."),
    ("My favourite colour is scarlet.", "I have a cat called Pebble."),
    ("Where do I live?", "What is my favourite colour?", "What is my cat called?", "Where does Pebble live?"),
)


def home_reply(text):
    """Independent whole-answer check. Even the time of the move is unknown."""
    return text.strip().lower() in ("hillwick.", "you live in hillwick.")


def run(path, start, phase):
    from neuroscifi.dialogue import turn, learn
    from neuroscifi.inference import config, context
    from neuroscifi.inference.gateway import Gateway
    from neuroscifi.instance import store

    class Capture(Gateway):
        def chat(self, messages, **kwargs):
            # Keep only the synthetic memory lines from the final question in each recall phase.
            if kwargs["purpose"] == "conversation" and text == "Where do I live?":
                lines = [line for message in messages[:-1] for line in message["content"].splitlines()
                         if any(w in line for w in ("Hillwick", "Stonebay", "Fernhaven", "Hazelmoor", "scarlet"))]
                path.with_suffix(f".{phase}.json").write_text(json.dumps(lines))
            return super().chat(messages, **kwargs)


    at = start + phase * 4 * DAY
    with closing(store.connect(path) if phase else store.create(path, start)) as db:
        if not phase:
            config.set_config(db, {"base_url": "http://127.0.0.1:8811/v1", "model": context.SPARK_MODEL,
                                   "max_context_tokens": 32768}, at)
        gateway = Capture.from_db(db, path)
        for i, text in enumerate(PHASES[phase]):
            result = turn.answer(db, text, at + i, surface="cli", gateway=gateway)
            if not result or result["kind"] != "talk":
                raise RuntimeError(f"Expected dialogue in phase {phase}, message {i}")
        if phase == 2:
            learn.consolidate(db, at + 10)


def verify():
    from neuroscifi.inference.ledger import ledger_path
    ctx = multiprocessing.get_context("spawn")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "temporary.sqlite"
        start = time.time() - 13 * DAY
        observations, prompts = [], []
        for phase in range(len(PHASES)):
            child = ctx.Process(target=run, args=(path, start, phase))
            child.start()
            child.join(240)
            if child.is_alive():
                child.kill()
                child.join()
                raise TimeoutError(phase)
            if child.exitcode:
                raise RuntimeError(f"Phase {phase} failed")
            # Validate persisted values against the original telling, without using the product's fact reader.
            with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
                home = db.execute("SELECT f.value,t.said,f.doubt,t.id FROM dialogue_facts f JOIN dialogue_turns t "
                                  "ON f.turn_id=t.id AND f.person=t.person WHERE f.person='owner' AND f.key='home' "
                                  "AND f.about='me' AND f.state='current'").fetchall()
                observations.append(home)
                if phase in (0, 3):
                    prompts.append(json.loads(path.with_suffix(f".{phase}.json").read_text()))
        with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
            replies = [r[0] for r in db.execute("SELECT reply FROM dialogue_turns WHERE said='Where do I live?' ORDER BY at")]
            colour = db.execute("SELECT reply FROM dialogue_turns WHERE said='What is my favourite colour?'").fetchone()[0]
            other = dict(db.execute("SELECT said, reply FROM dialogue_turns WHERE said IN (?,?,?)",
                                    (PHASES[0][1], *PHASES[3][2:])))
            facts = db.execute("SELECT key,value,state FROM dialogue_facts ORDER BY at").fetchall()
        with closing(sqlite3.connect(f"{ledger_path(path).as_uri()}?mode=ro", uri=True)) as db:
            calls = db.execute("SELECT model,locality,status,count(*) FROM calls WHERE purpose='conversation' "
                               "GROUP BY model,locality,status").fetchall()
        ok = (len(observations[0]) == 1 and observations[0][0][:3] == ("Hillwick", PHASES[0][1], 0)
              and all(r == observations[0] for r in observations)
              and all(any("home: Hillwick." in line for line in lines) for lines in prompts)
              and not any(w in line for lines in prompts for line in lines for w in ("Fernhaven", "Hazelmoor"))
              and any("favourite colour: scarlet." in line for line in prompts[-1])
              and ("home", "Stonebay", "replaced") in facts and ("favourite colour", "scarlet", "current") in facts
              and not any(v in ("Fernhaven", "Hazelmoor") for k, v, state in facts)
              and len(replies) == 2 and all(home_reply(s) for s in replies)
              and other.get("I moved to Hillwick.") == "So Hillwick is home."
              and colour.lower() in ("scarlet.", "your favourite colour is scarlet.")
              and ("name", "Pebble", "current") in facts
              and other.get("What is my cat called?") in ("Pebble.", "Your cat's name is Pebble.")
              and other.get("Where does Pebble live?") == "You haven't told me that, so I don't know."
              and calls and all(local == "loopback" and status == "ok" for _, local, status, _ in calls))
        print(json.dumps(dict(current_home=observations, facts=facts, home_replies=replies, colour_reply=colour,
                              other_replies=other, prompt_lines=prompts, conversation_calls=calls, passed=bool(ok)), indent=2))
        return ok


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", required=True, action="store_true", help="use the local Qwen service")
    parser.parse_args()
    raise SystemExit(0 if verify() else 1)
