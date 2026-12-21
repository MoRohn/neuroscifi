"""Inject a cancel from a separate connection on each side of one real scratch move."""

from contextlib import closing, redirect_stdout
from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import sys
import pytest

sys.path[:0] = ["tests/nervous", "tests"]
import test_end_to_end as e
from voice.test_v1_f3_voice_continue import handle


def run(phase):
    with pytest.MonkeyPatch.context() as patch, TemporaryDirectory() as tmp:
        p = e.Product(Path(tmp), patch)
        with closing(p.db), redirect_stdout(io.StringIO()):
            p.grant_workspace()
            task = p.submit()

            def cancel():
                with closing(p.other()) as db:
                    e.orchestrator.cancel(db, task["id"], p.clock())

            concurrent = {}

            def step(messages):
                if phase == "voice":
                    with closing(p.other()) as db:
                        reply = handle(
                            db,
                            "keep researching that",
                            ctx={"last_task_id": task["id"]},
                        )
                        concurrent.update(
                            text=reply.text,
                            intent=reply.intent,
                            count=db.execute(
                                "select count(*) from web_tasks"
                            ).fetchone()[0],
                        )
                if phase == "before":
                    cancel()
                return [e.call("move_file", **{"from": "notes.txt", "to": "ideas.txt"})]

            real = e.cli_level.CliProvider.perform

            def perform(self, op, env, *, stop):
                effect = real(self, op, env, stop=stop)
                if phase == "after":
                    assert (p.ws / "ideas.txt").read_text() == "hello"
                    cancel()
                return effect

            patch.setattr(e.cli_level.CliProvider, "perform", perform)
            out = p.work(
                e.Scripted(
                    {"goal": [{"p": "moved", "from": "notes.txt", "to": "ideas.txt"}]},
                    [step, [e.call("done", outcome="completed", say="renamed")]],
                )
            )
            view = p.console_task(task["id"])
            action = out["result"]["action"]
            return dict(
                phase=phase,
                concurrent=concurrent,
                status=out["status"],
                console=view["status"],
                disk={f.name: f.read_text() for f in p.ws.iterdir()},
                action={
                    k: action.get(k)
                    for k in ("outcome", "channel", "reason", "steps", "operations")
                },
                answer=out["result"].get("answer"),
                limitations=out["result"].get("limitations"),
                events=e.kinds(p.db, task["id"]),
                lease=e.state.task(p.db, task["id"])["lease_holder"],
                rows=[s["result"] for s in e.record.steps(p.db, action["episode"])],
            )


print(json.dumps([run(k) for k in ("before", "after", "voice", "control")], indent=2))
