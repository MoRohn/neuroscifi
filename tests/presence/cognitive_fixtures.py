"""Real Presence states for the cognitive-state checks (docs/presence/COGNITIVE_STATE_MAPPING.md).

Every fixture is what `presence/aggregator.py derive()` returns for a real row, lease, event, in-flight entry or voice
report, made in a fresh instance at a fixed clock; nothing is typed by hand except the browser's own local signals
(the connection status and an `nsf:voice` report, in the shape `presence.mjs voice()` stores). Run as a script:
`--write` regenerates tests/presence/fixtures/cognitive_states.json, `--check` fails when it differs from what the
aggregator derives now (tests/presence/test_cognitive_states.py runs the same comparison).

Determinism: the clock is NOW; three host readings are replaced at their seams (memory pressure, the disk check of
write regulation, the idle policy's loading services), task ids become task-1, task-2, ... in creation order, and the
voice hub's wall-clock `updated_at` becomes NOW. The reply's `version` (a digest), `seq` (its number, which depends on
what the process issued before) and `ts` are not part of a fixture.
"""
from __future__ import annotations

from contextlib import closing, contextmanager, ExitStack
import json
from pathlib import Path
import sys
import tempfile

NOW = 1_900_000_000.0
NOW_MS = int(NOW * 1000)
FIXTURES = Path(__file__).resolve().parent / "fixtures" / "cognitive_states.json"
Q = "Was the Zephyr compiler version 4.2.0 released?"
Q2 = "Okapi conservation status"


def _modules():
    from neuroscifi.instance import graphs, imagined, store
    from neuroscifi.inference import config as iconfig
    from neuroscifi.presence import activity, aggregator
    from neuroscifi.voice import state as vstate
    from neuroscifi.webcortex import orchestrator, state
    return dict(graphs=graphs, imagined=imagined, store=store, iconfig=iconfig, activity=activity,
                aggregator=aggregator, vstate=vstate, orchestrator=orchestrator, state=state)


@contextmanager
def _seams(m, *, memory="ok", writes=True):
    """Host readings replaced for the length of one derive: memory pressure, the disk check, loading services."""
    agg, store = m["aggregator"], m["store"]
    saved = (agg._resource_level, store.write_allowed, agg._starting)
    agg._resource_level = lambda: memory
    store.write_allowed = (lambda *a, **k: (True, None)) if writes else (lambda *a, **k: (False, "disk"))
    agg._starting = lambda db_path: []
    agg._cache.clear()
    try:
        yield
    finally:
        agg._resource_level, store.write_allowed, agg._starting = saved
        agg._cache.clear()


class Scene:
    """One fresh instance in `folder` with the helpers the tests in test_aggregator.py use."""

    def __init__(self, m, folder: Path):
        self.m = m
        self.path = folder / "individual.sqlite"
        with closing(m["store"].create(self.path, NOW - 7200)) as db:
            # The kind of research is not chosen by the model here (kind_choice off: the wording rules, as before
            # AUTO-KIND): model_on() names an answer model that is never asked, and the kind call would reach it.
            m["state"].set_config(db, {"enabled": True, "pocket_research": True, "kind_choice": False}, NOW - 7200)
        self.db = m["store"].connect(self.path)

    def submit(self, objective=Q, origin="console", at=NOW - 60):
        return self.m["orchestrator"].submit(self.db, objective, at, origin=origin)["id"]

    def run(self, task_id, status, events=(), lease=NOW + 600, at=NOW):
        """A task in a running stage as the worker puts it (tests/presence/test_aggregator.py run())."""
        self.db.execute("UPDATE web_tasks SET status=?, stage=?, started_at=?, updated_at=?, lease_holder='w:1', "
                        "lease_expires_at=? WHERE id=?", (status, status, at - 5, at, lease, task_id))
        self.m["state"].log_event(self.db, task_id, "stage", {"stage": status}, at - 4, stage=status)
        for kind, detail in events:
            self.m["state"].log_event(self.db, task_id, kind, detail, at - 1, stage=status)

    def finish(self, task_id, status, ago=2.0, error=None):
        self.db.execute("UPDATE web_tasks SET status=?, finished_at=?, updated_at=?, error=? WHERE id=?",
                        (status, NOW - ago, NOW - ago, error, task_id))

    def question(self, ago=30.0, scope="web:research:x"):
        self.db.execute("INSERT INTO pending(kind,scope,question,created_at) VALUES('ask',?,'May I?',?)",
                        (scope, NOW - ago))

    def model_on(self):
        # an address only: nothing in a scenario sends it a request (tests/conftest.py no_real_service_ports fails
        # any test that connects to 8811, the deployment's real model port)
        self.m["iconfig"].set_config(self.db, {"base_url": "http://127.0.0.1:8811/v1"}, NOW - 7200)

    def derive(self, **seams):
        with _seams(self.m, **seams):
            return self.m["aggregator"].derive(self.db, self.path, NOW)

    def close(self):
        self.db.close()


def _normal(state, ids):
    """The fixture form of a derived state: stable task ids, no reply digest or reply time, the hub's times at NOW."""
    out = {k: v for k, v in state.items() if k not in ("version", "seq", "ts")}
    text = json.dumps(out, sort_keys=True)
    for n, task_id in enumerate(ids, 1):
        text = text.replace(task_id, f"task-{n}")
    out = json.loads(text)
    if out.get("voice") and out["voice"].get("updated_at") is not None:
        out["voice"]["updated_at"] = NOW
    for c in [out["primary"], *out["activities"]]:
        if c.get("subsystem") == "voice":
            c["since"] = NOW
    return out


def _voice(m, **changes):
    m["vstate"].reset()
    m["vstate"].update("s1", owner=True, mode="voice_text", session_active=True, **changes)


# ---- the scenarios: one function each, returning the derived state ------------------------------------------------
def s_idle_resting(s, m):
    return s.derive()


def s_idle_ready(s, m):
    t = s.submit(at=NOW - 300)
    s.finish(t, "completed", ago=120)
    return s.derive()


def s_listening_server(s, m):
    _voice(m, mic_capturing=True, user_speaking=True)
    return s.derive()


def s_speaking_voice(s, m):
    _voice(m, speaking=True)
    return s.derive()


def s_reasoning_model(s, m):
    s.model_on()
    s.run(s.submit(), "synthesizing", events=[("synthesized", {})])
    return s.derive()


def s_planning_query(s, m):
    s.run(s.submit(), "discovering", events=[("decision", {"needs_web": True, "reasons": []})])
    return s.derive()


def s_interpreting_voice(s, m):
    with m["activity"].track("interpreting", subsystem="voice", purpose="voice request", priority="communication",
                             clock=lambda: NOW - 1):
        return s.derive()


def s_searching(s, m):
    s.run(s.submit(), "discovering", events=[("query", {"text": "q"})])
    return s.derive()


def s_reading(s, m):
    s.run(s.submit(), "reading", events=[("fetch", {"url": "http://a.example/"})])
    return s.derive()


def s_verifying(s, m):
    s.run(s.submit(), "evaluating", events=[("claim", {"n": 1})])
    return s.derive()


def s_research_background(s, m):
    s.run(s.submit(Q2, origin="curiosity"), "reading")
    return s.derive()


def s_reading_upload(s, m):
    with m["activity"].track("reading", subsystem="artifacts", purpose="console upload", priority="foreground",
                             clock=lambda: NOW - 1):
        return s.derive()


def s_analyzing_graph(s, m):
    with m["graphs"].lease(s.db, "ctx-a", "graphs.learn:1:2", NOW):
        return s.derive()


def s_predicting(s, m):
    m["state"].log_event(s.db, None, "prediction", {"prediction_id": 1}, NOW - 1)
    return s.derive()


def s_simulating(s, m):
    m["imagined"].record(s.db, now=NOW - 1, **m["imagined"].example(5))
    return s.derive()


def s_making_artifact(s, m):
    with m["activity"].track("generating", subsystem="artifacts", purpose="console make", priority="foreground",
                             clock=lambda: NOW - 1):
        return s.derive()


def s_writing_report(s, m):
    s.run(s.submit(), "synthesizing")
    return s.derive()


def s_model_call(s, m):
    with m["activity"].track("generating", subsystem="reasoning", purpose="presence_scene", clock=lambda: NOW - 1) as tk:
        tk(12)
        return s.derive()


def s_monitor_finding(s, m):
    m["state"].log_event(s.db, None, "finding", {"monitor": 1}, NOW - 1)
    return s.derive()


def s_consolidating(s, m):
    s.run(s.submit(), "synthesizing", events=[("synthesized", {}), ("decision", {"reasoning": "ok"})])
    return s.derive()


def s_comparing(s, m):
    t = s.submit()
    s.run(t, "evaluating")
    s.db.execute("INSERT INTO web_claim_links(task_id,src,dst,kind,created_at) VALUES(?,?,?,?,?)",
                 (t, "c1", "c2", "contradicts", NOW))
    return s.derive()


def s_writes_paused(s, m):
    s.run(s.submit(), "reading")
    return s.derive(writes=False)


def s_memory_pressure(s, m):
    return s.derive(memory="elevated")


def s_speech_engines_down(s, m):
    _voice(m)
    m["vstate"].set_engines({"asr": {"state": "unavailable"}, "tts": {"state": "unavailable"}})
    return s.derive()


def s_question_fresh(s, m):
    s.question(ago=30)
    return s.derive()


def s_question_newer(s, m):
    s.question(ago=30)
    s.question(ago=5)
    return s.derive()


def s_question_stale(s, m):
    s.question(ago=m["aggregator"].FRESH_QUESTION + 60)
    return s.derive()


def s_task_recovering(s, m):
    s.run(s.submit(), "reading", lease=NOW - 1)
    return s.derive()


def s_executing_tool(s, m):
    with m["activity"].track("executing", subsystem="reasoning", purpose="model tool knowledge_query",
                             secondary=("tool_execution",), clock=lambda: NOW - 1):
        return s.derive()


def s_queued(s, m):
    s.submit(at=NOW - 120)
    with _seams(m):
        return m["aggregator"].derive(s.db, s.path, NOW, worker_alive=False)


def s_task_finished(s, m):
    s.finish(s.submit(), "completed")
    return s.derive()


def s_task_finished_partial(s, m):
    s.finish(s.submit(), "partial")
    return s.derive()


def s_task_failed(s, m):
    s.finish(s.submit(), "failed", error="boom")
    return s.derive()


def s_tasks_finished_two(s, m):
    s.finish(s.submit(at=NOW - 90), "completed", ago=6)
    s.finish(s.submit(Q2, at=NOW - 60), "completed", ago=2)
    return s.derive()


def s_question_and_finished(s, m):
    s.finish(s.submit(), "completed")
    s.question(ago=1)
    return s.derive()


def s_background_finished(s, m):
    s.finish(s.submit(Q2, origin="curiosity"), "completed")
    return s.derive()


# blends: each with the real state that triggers it and the nearest real state that must not
def s_blend_research_reasoning(s, m):
    s.model_on()
    s.run(s.submit(Q2, at=NOW - 90), "synthesizing", events=[("synthesized", {})], at=NOW - 30)
    s.run(s.submit(), "discovering", events=[("query", {"text": "q"})])
    return s.derive()


def s_nearmiss_research_report(s, m):
    s.run(s.submit(Q2, at=NOW - 90), "synthesizing", at=NOW - 30)
    s.run(s.submit(), "discovering", events=[("query", {"text": "q"})])
    return s.derive()


def s_blend_research_consolidation(s, m):
    s.run(s.submit(Q2, at=NOW - 90), "synthesizing", events=[("synthesized", {}), ("consolidated", {})], at=NOW - 30)
    s.run(s.submit(), "reading", events=[("fetch", {"url": "http://a.example/"})])
    return s.derive()


def s_nearmiss_research_writing(s, m):
    """The consolidation blend's nearest miss: the same two tasks, the partner still writing its report."""
    s.run(s.submit(Q2, at=NOW - 90), "synthesizing", at=NOW - 30)
    s.run(s.submit(), "reading", events=[("fetch", {"url": "http://a.example/"})])
    return s.derive()


def s_nearmiss_research_finding(s, m):
    m["state"].log_event(s.db, None, "finding", {"monitor": 1}, NOW - 1)
    s.run(s.submit(), "reading", events=[("fetch", {"url": "http://a.example/"})])
    return s.derive()


def s_blend_background_beside(s, m):
    s.run(s.submit(Q2, origin="curiosity", at=NOW - 90), "reading", at=NOW - 30)
    s.run(s.submit(), "discovering", events=[("query", {"text": "q"})])
    return s.derive()


def s_nearmiss_two_foreground(s, m):
    s.run(s.submit(Q2, at=NOW - 90), "reading", at=NOW - 30)
    s.run(s.submit(), "discovering", events=[("query", {"text": "q"})])
    return s.derive()


SCENARIOS = {name[2:]: fn for name, fn in sorted(globals().items()) if name.startswith("s_") and callable(fn)}

# The browser's own signals (presence.mjs): the channel's status and an nsf:voice report as voice() stores it.
LOCAL_VOICE = {"mic_capturing": True, "speaking": False, "output_muted": False, "mode": "voice_text", "level": 0.4,
               "at": NOW_MS, "micSince": NOW_MS - 2000, "speakingSince": NOW_MS, "interruptedAt": 0,
               "interruptedSrc": None}
LOCAL = {
    "listening_local": ("idle_resting", {"connection": "ok", "voice": LOCAL_VOICE}),
    "connection_lost": ("searching", {"connection": "disconnected"}),
    "signed_out": ("idle_resting", {"connection": "locked"}),
}


def build(folder: Path) -> dict:
    """{name: {state, local, now}} for every scenario, each derived in its own fresh instance under `folder`."""
    m = _modules()
    out = {}
    for name, fn in SCENARIOS.items():
        sub = folder / name
        sub.mkdir(parents=True)
        with ExitStack() as stack:
            m["vstate"].reset()
            stack.callback(m["vstate"].reset)
            s = Scene(m, sub)
            stack.callback(s.close)
            state = fn(s, m)
            ids = [r[0] for r in s.db.execute("SELECT id FROM web_tasks ORDER BY created_at, objective")]
        out[name] = {"state": _normal(state, ids), "local": {"connection": "ok"}, "now": NOW_MS}
    for name, (base, local) in LOCAL.items():
        out[name] = {"state": out[base]["state"], "local": local, "now": NOW_MS}
    return dict(sorted(out.items()))


def dumps(fixtures) -> str:
    return json.dumps(fixtures, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv) -> int:
    if argv not in (["--write"], ["--check"]):
        print("usage: cognitive_fixtures.py --write | --check", file=sys.stderr)
        return 2
    with tempfile.TemporaryDirectory(prefix="nsf-cognitive-") as tmp:
        text = dumps(build(Path(tmp)))
    if argv == ["--write"]:
        FIXTURES.parent.mkdir(exist_ok=True)
        FIXTURES.write_text(text, encoding="utf-8")
        return 0
    if not FIXTURES.exists() or FIXTURES.read_text(encoding="utf-8") != text:
        print(f"{FIXTURES} differs from what the aggregator derives; run with --write", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
