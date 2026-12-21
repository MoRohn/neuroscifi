"""Synthetic sessions. Run against an isolated checkout with the Spark loopback model."""

import json
import argparse
from pathlib import Path
import tempfile
from contextlib import closing
import time
import sqlite3
import subprocess
import sys
from neuroscifi.dialogue import store as ds, turn, learn
from neuroscifi.instance import store
from neuroscifi.inference import config, context, ledger
from neuroscifi.inference.gateway import Gateway


def session(path, words, at, arm, spoken):
    with closing(store.connect(path)) as db:
        gateway = Gateway.from_db(db, path)
        assert gateway.locality()[0] == "loopback" and gateway.cfg.model == context.SPARK_MODEL
        output = []
        for word in words:
            at += 1
            if word.startswith("@forget:"):
                ds.forget_learned(db, "owner", at, dimension=word.split(":")[1])
                learn.consolidate(db, at + 0.1)
                continue
            if word == "@history":
                with store.write(db):
                    for i in range(420):
                        ds.add_turn(
                            db,
                            person="owner",
                            surface="cli",
                            thread=f"dh_{i // 6:032x}",
                            said=f"Practice entry {i}: I tried a different chord.",
                            reply="OK.",
                            situation="casual",
                            detail={},
                            now=at + i,
                        )
                continue
            before = time.monotonic()
            try:
                response = turn.answer(
                    db,
                    word,
                    at,
                    surface="voice" if spoken else "console",
                    spoken=spoken,
                    gateway=gateway,
                    options={"learned": arm != "plain"},
                ) or {"kind": "research"}
            except Exception as e:
                response = {"kind": type(e).__name__}
            elapsed = round(time.monotonic() - before, 3)
            row = db.execute("select detail from dialogue_turns where id=?", (response.get("turn"),)).fetchone()
            detail = json.loads(row[0]) if row else {}
            output.append(
                dict(
                    user=word,
                    reply=response.get("said"),
                    kind=response["kind"],
                    offer=bool(response.get("look_up")),
                    seconds=elapsed,
                    style=detail.get("style"),
                    move=detail.get("move"),
                    drafts=detail.get("drafts"),
                    evidence=[
                        [e["dimension"], e["direction"], e["scope"], e["source"]] for e in ds.evidence(db, "owner")
                    ],
                )
            )
        print(json.dumps(output))


def run(case, arm):
    name, goal, *script = case
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "companion.sqlite"
        at = 1780000000
        with closing(store.create(path, at)) as db:
            config.set_config(
                db,
                {"base_url": "http://127.0.0.1:8811/v1", "model": context.SPARK_MODEL, "max_context_tokens": 32768},
                at,
            )
        sessions = [[]]
        for word in script:
            if word == "@restart":
                sessions.append([])
            elif word != "@spoken":
                sessions[-1].append(word)
        rows = []
        for i, words in enumerate(sessions):
            child = subprocess.check_output(
                [
                    sys.executable,
                    __file__,
                    "--session",
                    json.dumps([str(path), words, at + i * 345600, arm, "@spoken" in script]),
                ],
                text=True,
                timeout=240,
            )
            rows += json.loads(child)
        stats = None
        if ledger.ledger_path(path).exists():
            with closing(sqlite3.connect(ledger.ledger_path(path))) as conn:
                stats = conn.execute(
                    "select count(*),sum(prompt_tokens),sum(completion_tokens),sum(status!='ok') from calls"
                ).fetchone()
        return dict(case=name, arm=arm, turns=rows, usage=stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--session")
    p.add_argument("--live", action="store_true")
    p.add_argument("--set", choices=("held", "dev", "confirm"), default="dev")
    p.add_argument("--arm", choices=("baseline", "plain", "personal", "both"), default="baseline")
    a = p.parse_args()
    if a.session:
        path, *args = json.loads(a.session)
        session(Path(path), *args)
    elif a.live:
        for i, case in enumerate(json.loads(Path(__file__).with_name(a.set + ".json").read_text())):
            arms = (["personal", "plain"] if i % 2 else ["plain", "personal"]) if a.arm == "both" else [a.arm]
            for arm in arms:
                print(json.dumps(run(case, arm), ensure_ascii=False), flush=True)
    else:
        p.error("Use --live with the local model")
