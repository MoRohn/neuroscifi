"""Recorded sequences of real Presence states for the state-fidelity checks (tests/presence/fidelity_check.mjs).

Each sequence is what `presence/aggregator.py derive()` returns, reading after reading, while one instance changes
the way the research worker, the model gateway and the owner change it: a task submitted, its stages, a streamed
model call whose token count changes three times a second, the run's consolidation question asked as it finishes,
a failure, a question, rest after ten quiet minutes. One fresh instance per sequence, a fixed clock per reading;
nothing is typed by hand. The browser's own signals (the channel's status, the ask box's events, a hidden page) are
added by the check itself, as cognitive_fixtures.py does with LOCAL.

Run as a script: `--write` regenerates tests/presence/fixtures/sequences.json, `--check` fails when it differs from
what the aggregator derives now (tests/presence/test_behavior_js.py runs the same comparison). The cognitive state
fixtures (cognitive_states.json) are not touched.
"""
from __future__ import annotations

from contextlib import ExitStack
import json
from pathlib import Path
import sys
import tempfile

import cognitive_fixtures as cf

SEQUENCES = Path(__file__).resolve().parent / "fixtures" / "sequences.json"
NOW = cf.NOW


class Recorder(cf.Scene):
    """One instance; derive(at) records the state the aggregator gives at that clock."""

    def __init__(self, m, folder):
        super().__init__(m, folder)
        self.out = []

    def derive_at(self, at, note):
        with cf._seams(self.m):
            state = self.m["aggregator"].derive(self.db, self.path, at)
        self.out.append({"at": at, "note": note, "state": state})

    def stage(self, task_id, status, at, events=()):
        self.db.execute("UPDATE web_tasks SET status=?, stage=?, started_at=COALESCE(started_at, ?), updated_at=?, "
                        "lease_holder='w:1', lease_expires_at=? WHERE id=?", (status, status, at, at, at + 600, task_id))
        self.m["state"].log_event(self.db, task_id, "stage", {"stage": status}, at, stage=status)
        for kind, detail in events:
            self.m["state"].log_event(self.db, task_id, kind, detail, at, stage=status)


def q_run_to_finish(r, m):
    """A question asked on the console, run through its four stages; the model streams its answer (three readings a
    second, only the token count changes); the run asks its consolidation question as it finishes, and the question
    leads at once (a question waiting for the person before a finish notice, as on main); the finish stays among the
    activities until its window ends."""
    t0 = NOW - 60
    task = r.submit("Can we bring our own lunch to Willow Park?", at=t0)
    r.derive_at(t0 + 0.5, "queued")
    r.stage(task, "discovering", t0 + 2, [("query", {"text": "Willow Park picnic rules"})])
    r.derive_at(t0 + 2.5, "searching, stage 1")
    r.stage(task, "reading", t0 + 10, [("fetch", {"url": "http://a.example/"})])
    r.derive_at(t0 + 10.5, "reading, stage 2")
    r.stage(task, "evaluating", t0 + 20, [("claim", {"n": 1})])
    r.derive_at(t0 + 20.5, "verifying, stage 3")
    r.stage(task, "synthesizing", t0 + 30)
    with m["activity"].track("generating", subsystem="reasoning", purpose="research_answer", task_id=task,
                             clock=lambda: t0 + 30.2) as tokens:
        for i in range(7):
            tokens(17)
            r.derive_at(t0 + 30.4 + i / 3, f"writing, the model streams ({17 * (i + 1)} tokens)")
    done = t0 + 34
    r.db.execute("UPDATE web_tasks SET status='completed', stage=NULL, finished_at=?, updated_at=?, lease_holder=NULL, "
                 "lease_expires_at=NULL WHERE id=?", (done, done, task))
    r.db.execute("INSERT INTO pending(kind,scope,question,created_at) VALUES('ask','web:knowledge:1',"
                 "'Accept as knowledge?',?)", (done,))
    r.derive_at(done + 0.3, "finished; its consolidation question asked at the same time: the question leads")
    r.derive_at(done + 3, "finished, a reading later")
    r.derive_at(done + 8.5, "the finished window has ended: the question still leads")
    r.derive_at(done + 9.5, "the question still waits")


def q_run_fails(r, m):
    t0 = NOW - 40
    task = r.submit(at=t0)
    r.stage(task, "discovering", t0 + 1, [("query", {"text": "q"})])
    r.derive_at(t0 + 1.5, "searching, stage 1")
    r.stage(task, "reading", t0 + 5, [("fetch", {"url": "http://a.example/"})])
    r.derive_at(t0 + 5.5, "reading, stage 2")
    r.db.execute("UPDATE web_tasks SET status='failed', stage=NULL, finished_at=?, updated_at=?, error='every read failed', "
                 "lease_holder=NULL, lease_expires_at=NULL WHERE id=?", (t0 + 9, t0 + 9, task))
    r.derive_at(t0 + 9.4, "failed")
    r.derive_at(t0 + 12, "failed, a reading later")


def q_finish_then_fail(r, m):
    """A run finishes; a second question is asked inside the finished window and fails within it (the tablet
    observation of the LIVING V0 baseline: the failure must lead from the first reading after it)."""
    t0 = NOW - 50
    first = r.submit(at=t0)
    r.stage(first, "discovering", t0 + 1, [("query", {"text": "q"})])
    r.derive_at(t0 + 1.5, "the first run searches")
    r.db.execute("UPDATE web_tasks SET status='completed', stage=NULL, finished_at=?, updated_at=?, lease_holder=NULL, "
                 "lease_expires_at=NULL WHERE id=?", (t0 + 10, t0 + 10, first))
    r.derive_at(t0 + 10.3, "the first run finished")
    second = r.submit(at=t0 + 11)
    r.stage(second, "discovering", t0 + 11.5, [("query", {"text": "q2"})])
    r.derive_at(t0 + 12, "a second run searches inside the finished window")
    r.db.execute("UPDATE web_tasks SET status='failed', stage=NULL, finished_at=?, updated_at=?, error='every read failed', "
                 "lease_holder=NULL, lease_expires_at=NULL WHERE id=?", (t0 + 13, t0 + 13, second))
    r.derive_at(t0 + 13.2, "the second run failed, inside the first one's finished window")
    r.derive_at(t0 + 15.2, "a reading later")


def q_stream_only(r, m):
    """A streamed model call and nothing else: the reading changes three times a second for three seconds."""
    with m["activity"].track("generating", subsystem="reasoning", purpose="presence_scene", clock=lambda: NOW - 5) as tk:
        for i in range(10):
            tk(9)
            r.derive_at(NOW - 4 + i / 3, f"a model call streams ({9 * (i + 1)} tokens)")


def q_question_arrives(r, m):
    task = r.submit(at=NOW - 100)
    r.finish(task, "completed", ago=90)
    r.derive_at(NOW - 20, "ready, nothing runs")
    r.question(ago=10, scope="web:research:x")
    r.derive_at(NOW - 9.5, "a question for the person")
    r.derive_at(NOW - 6, "the question still waits")
    r.db.execute("UPDATE pending SET resolved_at=?", (NOW - 3,))
    r.derive_at(NOW - 2.5, "answered")


def q_rest(r, m):
    task = r.submit(at=NOW - 700)
    r.finish(task, "completed", ago=650)
    r.derive_at(NOW - 640, "ready, nothing runs")
    r.derive_at(NOW - 45, "ten quiet minutes: resting")
    r.derive_at(NOW - 10, "resting")


SCENARIOS = {name[2:]: fn for name, fn in sorted(globals().items()) if name.startswith("q_") and callable(fn)}


def build(folder: Path) -> dict:
    m = cf._modules()
    out = {}
    for name, fn in SCENARIOS.items():
        sub = folder / name
        sub.mkdir(parents=True)
        with ExitStack() as stack:
            m["vstate"].reset()
            stack.callback(m["vstate"].reset)
            r = Recorder(m, sub)
            stack.callback(r.close)
            fn(r, m)
            ids = [row[0] for row in r.db.execute("SELECT id FROM web_tasks ORDER BY created_at, objective")]
        out[name] = [{"now": int(round(x["at"] * 1000)), "note": x["note"], "state": cf._normal(x["state"], ids)}
                     for x in r.out]
    return dict(sorted(out.items()))


def dumps(sequences) -> str:
    return json.dumps(sequences, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv) -> int:
    if argv not in (["--write"], ["--check"]):
        print("usage: sequence_fixtures.py --write | --check", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="nsf-sequences-") as tmp:
        text = dumps(build(Path(tmp)))
    if argv == ["--write"]:
        SEQUENCES.write_text(text, encoding="utf-8")
        return 0
    if not SEQUENCES.exists() or SEQUENCES.read_text(encoding="utf-8") != text:
        print(f"{SEQUENCES} differs from what the aggregator derives; run with --write", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
