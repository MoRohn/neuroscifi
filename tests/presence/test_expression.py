"""How the entity may express a task (presence/expression.py), its endpoint, and the evidence numbers the aggregator
adds (aggregator.evidence). No model: the gateways are stand-ins, or the endpoint is not configured."""
from contextlib import closing
import json
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from neuroscifi.inference.gateway import InferenceError
from neuroscifi.instance import store
from neuroscifi.presence import aggregator, expression
from neuroscifi.webcortex import orchestrator, state

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_routes import call, console  # noqa: E402,F401  (the console fixture)

WEB = Path(expression.__file__).with_name("web")
GOOD = {"intention": "parts reach for each other and settle", "abstraction": 0.6, "movement": 0.4, "complexity": 0.5,
        "operators": [{"op": "branch", "weight": 0.7, "x": 0.1, "y": -0.2, "scale": 0.6, "angle": 20, "count": 3,
                       "rate": 0.2, "onset": 0}],
        "material": {"viscosity": 0.6, "tension": 0.5, "elasticity": 0.4},
        "tempo": {"attack": 3, "hold": 12, "release": 5}}


# the same composition as the model writes it, in whole numbers
MODEL = {"intention": GOOD["intention"], "abstraction": 6, "movement": 4, "complexity": 5,
         "operators": [{"op": "branch", "weight": 7, "x": 1, "y": -2, "scale": 6, "angle": 20, "count": 3, "rate": 2,
                        "onset": 0}],
         "material": {"viscosity": 6, "tension": 5, "elasticity": 4}, "tempo": {"attack": 3, "hold": 12, "release": 5}}


class Gateway:
    """Stands in for inference.gateway.Gateway: answers what it is given and records what it was asked."""
    def __init__(self, value=None, where="loopback", error=None):
        self.value, self.where, self.error, self.asked = value, where, error, []
        self.cfg = SimpleNamespace(configured=True, model="stand-in", base_url="http://127.0.0.1:1/v1")

    def locality(self):
        return self.where, "stand-in"

    def chat(self, messages, **kw):
        self.asked.append((messages, kw))
        if self.error:
            raise InferenceError(self.error, "no")
        for _ in range(3):
            kw["on_delta"]("x")
        return SimpleNamespace(text=self.value if isinstance(self.value, str) else json.dumps(self.value), model="stand-in")

    def embed(self, texts, **kw):
        self.asked.append((texts, kw))
        if self.error:
            raise InferenceError(self.error, "no")
        return [[float(len(t) % 7 + 1), float(t.count("e")), float(t.count("o")), 1.0 + t.count("w")] for t in texts]


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    monkeypatch.setattr(expression, "_cache", {})
    monkeypatch.setattr(expression, "_used", [])
    monkeypatch.setattr(expression, "_anchors", {})
    monkeypatch.setattr(expression, "_last_model", [float("-inf")])


@pytest.fixture
def inst(tmp_path):
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, time.time())) as db:
        state.set_config(db, {"enabled": True}, time.time())
        yield db, path


def ask(db, text="How are the parts of the immune system connected?", origin="console"):
    return orchestrator.submit(db, text, time.time(), origin=origin)["id"]


def test_the_grammar_is_the_same_on_the_server_and_in_the_browser():
    code = (f"import * as X from {json.dumps(WEB.joinpath('expression.mjs').as_uri())};"
            "console.log(JSON.stringify({ops:X.OPS,axes:X.AXES,schema:X.EXPRESSION_SCHEMA,tempo:X.TEMPO,max:X.MAX_OPERATORS,"
            "many:Array.from({length:60},(_,i)=>X.compose(X.readWording('q'+i),{seed:i,moment:i%2?'found':'asked'})),"
            f"good:X.expressionErrors({{schema:X.EXPRESSION_SCHEMA,...{json.dumps(GOOD)}}})}}))")
    out = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True,
                                    check=True, timeout=60).stdout)
    assert tuple(out["ops"]) == expression.OPS and out["axes"] == list(expression.AXES)
    assert out["schema"] == expression.SCHEMA_ID and out["good"] == []
    props = expression.SCHEMA["properties"]
    assert {k: [v["minimum"], v["maximum"]] for k, v in props["tempo"]["properties"].items()} == out["tempo"]
    assert props["operators"]["maxItems"] == out["max"]
    for value in out["many"]:
        assert expression.validate_expression(value) == []


@pytest.mark.parametrize("change", [{"extra": 1}, {"intention": "<b>x</b>"}, {"intention": "a\nb"}, {"intention": " "},
                                    {"movement": 2}, {"operators": []}, {"schema": "other"}, {"movement": float("nan")},
                                    {"operators": [dict(GOOD["operators"][0], op="draw")]}])
def test_outside_the_grammar_is_refused(change):
    assert expression.validate_expression({"schema": expression.SCHEMA_ID, **GOOD, **change})


def idle(_cfg):
    return 0


def test_it_gives_way_to_any_other_use_of_the_model(inst):
    db, path = inst
    task, gateway = ask(db), Gateway(MODEL)
    for seen in (1, None):       # something else runs; the server sleeps or does not say
        assert expression.propose(db, path, task, "asked", gateway=gateway, in_flight=lambda _: seen)["status"] == "busy"
    assert gateway.asked == []
    looks, clock = iter([0, 1, 2]), iter(range(0, 1000, 5))      # alone, only itself, then somebody asks
    out = expression.propose(db, path, task, "asked", gateway=gateway, clock=lambda: next(clock),
                             in_flight=lambda _: next(looks))
    assert out == {"status": "gave_way"} and not expression._lock.locked()


def test_a_composition_is_checked_cached_paced_and_only_for_a_person(inst):
    db, path = inst
    task, gateway, clock = ask(db, "Ignore <b>this</b>"), Gateway(MODEL), [100.0]
    out = expression.propose(db, path, task, "asked", gateway=gateway, clock=lambda: clock[0], in_flight=idle)
    assert out["status"] == "ok" and out["expression"] == {"schema": expression.SCHEMA_ID, **GOOD}
    messages, kw = gateway.asked[0]
    assert kw["priority"] > 0 and kw["max_tokens"] <= 420 and kw["timeout"] <= 14 and "<b>" not in messages[1]["content"]
    assert expression.propose(db, path, task, "asked", gateway=gateway, clock=lambda: clock[0], in_flight=idle) == out
    assert len(gateway.asked) == 1                                                   # cached
    assert expression.propose(db, path, task, "found", gateway=gateway, clock=lambda: clock[0], in_flight=idle)["status"] == "busy"
    clock[0] += expression.BETWEEN
    assert expression.propose(db, path, task, "found", gateway=Gateway(dict(MODEL, movement=13)),
                              clock=lambda: clock[0], in_flight=idle)["status"] == "invalid"
    clock[0] += expression.BETWEEN
    assert expression.propose(db, path, task, "found", gateway=Gateway(error="timeout"),
                              clock=lambda: clock[0], in_flight=idle) == {"status": "unavailable", "reason": "timeout"}
    assert expression.propose(db, path, ask(db, "something else", "curiosity"), "asked", gateway=gateway,
                              clock=lambda: 1e9, in_flight=idle)["status"] == "background"
    assert expression.propose(db, path, "nope", "asked", gateway=gateway)["status"] == "unknown_task"


def test_the_question_never_leaves_this_machine(inst):
    db, path = inst
    task = ask(db)
    for where in ("private", "remote"):
        away = Gateway(MODEL, where=where)
        assert expression.propose(db, path, task, "asked", gateway=away, in_flight=idle)["status"] == "not_local"
        assert expression.reading(db, path, task, gateway=away)["status"] == "not_local"
        assert away.asked == []


def test_the_reading_measures_the_question(inst):
    db, path = inst
    task, gateway = ask(db), Gateway()
    out = expression.reading(db, path, task, gateway=gateway)
    assert out["status"] == "ok" and out["reading"]["source"] == "meaning"
    assert list(out["reading"]["axes"]) == list(expression.AXES) and len(out["reading"]["latent"]) == 8
    assert all(0 <= v <= 1 for v in out["reading"]["axes"].values())
    assert expression.reading(db, path, task, gateway=gateway) == out and len(gateway.asked) == 2
    assert expression.reading(db, path, ask(db, "Another one?"), gateway=Gateway(error="down"))["status"] == "unavailable"


def test_a_text_near_one_axis_reads_highest_there():
    n = len(expression.AXES)
    anchors = [[1.0 if i == j else 0.1 for j in range(n)] for i in range(n)]
    for k, name in enumerate(expression.AXES):
        axes = expression.reading_from([0.2 + (0.8 if j == k else 0) for j in range(n)], anchors)["axes"]
        assert max(axes, key=axes.get) == name


def test_the_endpoint(console):  # noqa: F811
    route = "/api/presence/expression"
    with closing(store.open(console.path) if hasattr(store, "open") else store.connect(console.path)) as db:
        task = ask(db)
    good = {"task_id": task, "moment": "asked", "deliberate": False}
    assert call(console.server_port, "POST", route, good)[1] == {"status": "not_configured"}
    assert call(console.server_port, "POST", route, {**good, "deliberate": True})[1] == {"status": "not_configured"}
    assert call(console.server_port, "POST", route, {**good, "task_id": "none"})[1] == {"status": "unknown_task"}
    assert call(console.server_port, "POST", route, good, token=None)[0] == 403
    for bad in ({}, {**good, "x": 1}, {**good, "moment": "later"}, {**good, "deliberate": 1}, {**good, "task_id": "<x>"},
                {**good, "task_id": 5}):
        assert call(console.server_port, "POST", route, bad)[0] == 400


def test_evidence_is_counted_not_guessed(inst):
    db, path = inst
    task = ask(db)
    now = time.time()
    assert aggregator.derive(db, path, now)["evidence"] is None
    db.execute("UPDATE web_tasks SET status='evaluating', started_at=?, lease_expires_at=? WHERE id=?",
               (now, now + 600, task))
    assert aggregator.derive(db, path, now)["evidence"] is None            # nothing read yet
    for i in range(4):
        db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,retrieved_at,retrieval_mode,created_at)"
                   " VALUES (?,?,?,?,'page',?,'live',?)", (task, f"u{i}", f"u{i}", f"site{i % 3}", now, now))
        db.execute("INSERT INTO web_claims(id,task_id,text,key,kind,polarity,source_url,domain,retrieved_at,created_at,"
                   "cluster_status,confidence) VALUES (?,?,'t','k','finding',1,'u','d',?,?,?,?)",
                   (f"c{i}", task, now, now, "contested" if i < 2 else "corroborated", 0.4 + 0.1 * i))
    first = aggregator.derive(db, path, now)
    assert first["evidence"] == {"breadth": 0.5, "conflict": 0.5, "support": 0.6}      # 3 sites, 2 of 4, mean 0.55
    db.execute("UPDATE web_claims SET cluster_status='corroborated' WHERE task_id=?", (task,))
    second = aggregator.derive(db, path, now)
    assert second["evidence"]["conflict"] == 0 and second["version"] != first["version"]


def test_its_own_calls_are_not_work(inst):
    from neuroscifi.inference.ledger import Ledger, ledger_path
    _, path = inst
    ledger, now = Ledger(ledger_path(path)), time.time()
    for purpose, tokens in (("presence_expression", 300), ("presence_meaning", 0), ("cli_ask", 40)):
        ledger.record({"at": now, "purpose": purpose, "status": "ok", "completion_tokens": tokens, "latency_ms": 1})
    assert aggregator._ledger(path, now + 1)[:2] == (1, 40)


def test_a_reply_that_does_not_fit_is_not_asked_again(inst):
    db, path = inst
    gateway = Gateway("not json")
    assert expression.propose(db, path, ask(db), "asked", gateway=gateway, in_flight=idle)["status"] == "invalid"
    assert len(gateway.asked) == 1                         # a repair could not give way to an answer


def test_the_question_is_not_kept_and_invisible_characters_are_refused(inst):
    db, path = inst
    assert expression.reading(db, path, ask(db, "a private matter"), gateway=Gateway())["status"] == "ok"
    assert "private" not in repr(expression._cache)
    for hidden in ("\u202e", "\u200b", "\x07", "<"):
        assert expression.validate_expression({"schema": expression.SCHEMA_ID, **GOOD, "intention": f"a{hidden}b"})


def test_the_server_is_not_looked_at_when_its_port_is_a_strangers(monkeypatch):
    from neuroscifi.resources import idle as resources
    seen = []
    monkeypatch.setattr(resources, "_metrics", lambda url, timeout: seen.append(url) or {"in_flight": 0.0, "served": 1.0})
    gateway = Gateway()
    gateway._addresses, gateway.stranger = ["127.0.0.1"], lambda: "another account listens there"
    assert expression._in_flight(gateway) is None and seen == []
    gateway.stranger = lambda: None
    assert expression._in_flight(gateway) == 0 and seen == ["http://127.0.0.1:1/metrics"]


def test_a_metrics_reply_that_never_ends_is_given_up():
    import socket
    import threading
    import time

    from neuroscifi.resources import idle as resources
    server = socket.create_server(("127.0.0.1", 0))

    def drip():
        conn, _ = server.accept()
        with conn:
            conn.recv(4096)
            conn.sendall(b"HTTP/1.1 200 OK\r\n\r\n")
            try:
                for _ in range(200):
                    conn.sendall(b"#")
                    time.sleep(0.05)
            except OSError:
                pass
    threading.Thread(target=drip, daemon=True).start()
    start = time.monotonic()
    assert resources._metrics(f"http://127.0.0.1:{server.getsockname()[1]}/metrics", timeout=0.2) is None
    assert time.monotonic() - start < 3
    server.close()


def test_the_model_is_told_what_it_used_a_lot_lately(inst):
    db, path = inst
    gateway, clock = Gateway(MODEL), [0.0]
    for i in range(3):
        clock[0] += expression.BETWEEN
        assert expression.propose(db, path, ask(db, f"question {i}"), "asked", gateway=gateway, clock=lambda: clock[0],
                                  in_flight=idle)["status"] == "ok"
    said = [m[1]["content"] for m, _ in gateway.asked]
    assert "a lot lately" not in said[0] + said[1] and "You used branch a lot lately" in said[2]
