"""Run at repository root with .venv/bin/python. Synthetic data only."""

import json
import os
import sys
import tempfile
from pathlib import Path
from unittest.mock import patch

from neuroscifi.dialogue import config, facts, learn, store, turn, style
from neuroscifi.instance import store as instance
from neuroscifi.webcortex import projects

sys.path[:0] = ["tests/dialogue", "tests/learning"]
from test_core import Model, TALK
from test_long_context import Model as Long
from test_storage import three_conversations
from test_learning_deferral import _recount, _spec, AUDIT, candidate

T, DAY = 1800000000, 86400


def ask(db, text, at=T, *, long=False, model=None, **kw):
    model = model or (Long() if long else Model("All right.", read=TALK))
    with patch.dict(os.environ, NSF_LONG_CONTEXT=str(int(long))):
        res = turn.answer(db, text, at, gateway=model, **kw)
    messages = model.requests if long else model.seen
    return res, json.dumps(messages[-1][:-1]) if messages else ""


def values(db):
    return [r["value"] for r in facts.known(db, "owner", replaced=False)]


def exercise(root):
    out = {}
    for i, text in enumerate(
        (
            "> I live in Amberton.",
            "Here is a note.\n```\nI live in Amberton.\n```",
            "I live in Amberton.",
            "These are the notes.\n" + "More notes.\n" * 12 + "I live in Amberton.",
        )
    ):
        db = instance.create(root / str(i), T)
        ask(db, "I live in Roseford.")
        ask(db, text, T + DAY)
        _, msg = ask(db, "Where do I live?", T + 14 * DAY)
        out[i] = [values(db), "Amberton" in msg]
        db.close()
    for switch in [False, True]:
        path = root / str(switch)
        db = instance.create(path, T)
        config.set_(db, {"learn": switch, "keep_days": 30}, T)
        ask(db, "I live in Amberton.")
        ask(db, "I live in Roseford now.", T + DAY)
        ask(db, "From now on keep your answers short", T + DAY + 1)
        row = dict(
            current=values(db),
            evidence=[r["source"] for r in store.evidence(db, "owner")],
        )

        def read(at, **kw):
            reply, prompt = ask(db, "Where do I live?", T + DAY * at, **kw)
            return [
                v for v in ["Amberton", "Roseford", "indigo"] if v in prompt
            ], reply["applied"]

        row["immediate"] = read(1.01)
        db.close()
        db = instance.connect(path)
        row["reopen"] = read(10)
        ask(db, "My favourite colour is indigo.", T + 11 * DAY)
        row["other_learning"] = read(20)
        row["family"] = read(21, person="0123456789abcdef")
        row["nohistory"] = read(22, options={"history": False})
        row["extended"] = read(23, long=True)
        row["expired_short"] = read(60)
        row["expired_long"] = read(61, long=True)
        learn.consolidate(db, T + 62 * DAY)
        row["swept"] = read(63)
        out["learn_" + str(switch)] = row
        db.close()
    for long in [False, True]:
        db = instance.create(root / ("scope" + str(long)), T)
        with instance.write(db):
            projects.remember(db, projects.surface_of("console"), T, project="red")
        ask(db, "Our marble violin uses a topaz clasp.", long=True)
        with instance.write(db):
            projects.remember(db, projects.surface_of("console"), T + 4, project="blue")
        _, msg = ask(db, "hello again", T + 5, long=long)
        out["red_in_blue_" + str(long)] = "topaz" in msg
        db.close()
    db = instance.create(root / "forget", T)
    ask(db, "I live in Amberton.")
    facts.forget(db, "owner", facts.known(db, "owner")[0]["id"], T + 1)
    out["fact_only"] = [values(db), "Amberton" in ask(db, "Where do I live?", T + 2)[1]]
    store.forget_turns(db, "owner", T + 3)
    out["full_forget"] = "Amberton" in ask(db, "Where do I live?", T + 4)[1]
    db.close()
    db = instance.create(root / "habit", T)
    three_conversations(db)
    out["summary"] = learn.consolidate(db, T + 4 * DAY)
    db.close()
    db = instance.connect(root / "habit")
    habits = store.habits(db, "owner", states=("trial", "adopted"))
    out["states"] = [h["state"] for h in habits]
    out["uses_in_100"] = sum(
        "length"
        in style.resolve(
            store.evidence(db, "owner"), habits, thread=str(i), situation="casual"
        )
        for i in range(100)
    )
    db.close()
    return out


def gate(start):
    seeds = list(range(start, start + 36))
    rows = {}
    for name, params in (
        ("defer", candidate.DEFER_EVERYTHING),
        ("identical", candidate.RULES_LIKE),
    ):
        parent = None if name == "defer" else params
        ids = [candidate.practice.environment(AUDIT, i)["digest"] for i in seeds]
        result = candidate.test(params, parent, dict(_spec(seeds, AUDIT), digests=ids))
        assert not result["failed"], result["failed"]
        verdict = candidate.keep(result)
        given, rights, defers, days = _recount(AUDIT, seeds, params, parent)
        first = result["sets"][0]
        assert (given, defers, days) == tuple(
            first[k] for k in ["given_up", "candidate_defers", "decisions"]
        )
        rows[name] = dict(
            given=given,
            rights=rights,
            defers=defers,
            days=days,
            original=verdict,
            diagnostic="abstain"
            if rights < 30
            else "veto"
            if given > 0.1 * rights
            else verdict["word"],
            equal=first["candidate"] == first["parent"],
        )
    return rows


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        print(
            json.dumps(
                gate(int(sys.argv[1])) if sys.argv[1:] else exercise(Path(folder)),
                indent=2,
            )
        )
