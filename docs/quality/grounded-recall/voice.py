"""Opt-in Omarchy check with a temporary user, loopback model and voice bridge."""

from contextlib import closing
from pathlib import Path
import json
import sqlite3
import subprocess
import sys
import tempfile
import time

UNKNOWN = "You haven't told me that, so I don't know."
EXPECTED = {
    "Where do I live?": ("Clearwater.", "You live in Clearwater."),
    "Where does Leon live?": (UNKNOWN,),
    "Where does Bay live?": (UNKNOWN,),
    "What is my favourite colour?": ("Plum.", "Your favourite colour is plum."),
    "What is my dog called?": ("Bay.", "Your dog's name is Bay."),
    "Where did I move to?": ("Clearwater.",),
    "Do you remember my dog's name?": ("Bay.", "Your dog's name is Bay."),
    "What city do I live in?": ("Clearwater.", "You live in Clearwater."),
    "How long have I lived there?": ("I don't know.",),
    "Did Bay move with me?": ("I don't know.",),
}


def run(path, phase):
    from neuroscifi.instance import store
    from neuroscifi.dialogue import turn, learn
    from neuroscifi.voice.bridge import Bridge, Principal
    from neuroscifi.inference import config, context

    at = time.time() - (3 - phase) * 86400
    with closing(store.connect(path) if phase else store.create(path, at)) as db:
        if phase == 0:
            config.set_config(
                db,
                {"base_url": "http://127.0.0.1:8811/v1", "model": context.SPARK_MODEL},
                at,
            )

        def tell(text):
            print(
                json.dumps(
                    [phase, text, turn.answer(db, text, at, surface="console")["said"]]
                ),
                flush=True,
            )

        def speak(text, person="owner", expected=None):
            reply = Bridge(lambda: at).handle(
                db, Principal(person, person == "owner", False, person=person), {}, text
            )
            print(
                json.dumps([phase, text, reply.text, reply.speech, reply.intent]),
                flush=True,
            )
            assert reply.intent == "talk" and reply.speech == [reply.text]
            assert reply.text.casefold() in [
                s.casefold() for s in (expected or EXPECTED[text])
            ]
            with closing(
                sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
            ) as proof:
                assert proof.execute(
                    "SELECT person,reply FROM dialogue_turns WHERE id=?",
                    (reply.record["turn"],),
                ).fetchone() == (person, reply.text)

        if phase == 0:
            tell("I live in Greyhaven.")
            tell("I moved to Clearwater.")
        elif phase == 1:
            tell("My brother is called Leon.")
            tell("I have a dog named Bay.")
            tell("My favorite color is plum.")
            learn.consolidate(db, at + 12)
        elif phase == 2:
            for q in EXPECTED:
                speak(q)
            speak("Where do I live?", "f" * 64, (UNKNOWN,))
        else:
            tell("My brother lives in Birchford.")
            speak(
                "Where does Leon live?",
                expected=("Birchford.", "Your brother lives in Birchford."),
            )
            speak("Where do I live?")


def verify():
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "other.sqlite"
        for phase in range(4):
            subprocess.run(
                [sys.executable, __file__, str(path), str(phase)], check=True
            )
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
            print(
                json.dumps(
                    db.execute(
                        "SELECT about,key,value,state FROM dialogue_facts ORDER BY at"
                    ).fetchall()
                )
            )
            assert db.execute(
                "SELECT about,value,state FROM dialogue_facts WHERE key='home' ORDER BY at"
            ).fetchall() == [
                ("me", "Greyhaven", "replaced"),
                ("me", "Clearwater", "current"),
                ("my brother", "Birchford", "current"),
            ]
            assert not db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]


if __name__ == "__main__":
    if len(sys.argv) > 1:
        run(Path(sys.argv[1]), int(sys.argv[2]))
    else:
        verify()
