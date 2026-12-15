"""How the entity may express a task (presence/expression.py), its endpoint, and the evidence numbers the aggregator
adds (aggregator.evidence). No model: the gateways are stand-ins, or the endpoint is not configured."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time
from types import SimpleNamespace

import pytest

from neuroscifi.inference.gateway import InferenceError
from neuroscifi.instance import store
from neuroscifi.presence import aggregator, expression, words
from neuroscifi.webcortex import orchestrator, state

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_routes import call, console  # noqa: E402,F401  (the console fixture)

WEB = Path(expression.__file__).with_name("web")
GOOD = {"intention": "parts reach for each other and settle", "abstraction": 0.6, "movement": 0.4, "complexity": 0.5,
        "operators": [{"op": "branch", "weight": 0.7, "x": 0.1, "y": -0.2, "scale": 0.6, "angle": 20, "count": 3,
                       "rate": 0.2, "onset": 0}],
        "material": {"viscosity": 0.6, "tension": 0.5, "elasticity": 0.4},
        "tempo": {"attack": 3, "hold": 12, "release": 5}}


# a composition as the model writes it (expression.CODE): branch, at 4 on a keypad (left), size 5; tempo 4
CODE = "branch45 4"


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
        return SimpleNamespace(text=json.dumps(self.value), model="stand-in")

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
    monkeypatch.setattr(expression, "SETTLE", 0.0)
    monkeypatch.setattr(expression, "_failed", {})
    monkeypatch.setattr(expression, "_pending", {})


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
            "console.log(JSON.stringify({ops:X.OPS,does:X.OPERATORS,axes:X.AXES,schema:X.EXPRESSION_SCHEMA,tempo:X.TEMPO,max:X.MAX_OPERATORS,"
            "many:Array.from({length:60},(_,i)=>X.compose(X.readWording('q'+i),{seed:i,moment:i%2?'found':'asked'})),"
            f"good:X.expressionErrors({{schema:X.EXPRESSION_SCHEMA,...{json.dumps(GOOD)}}})}}))")
    out = json.loads(subprocess.run(["node", "--input-type=module", "-e", code], capture_output=True, text=True,
                                    check=True, timeout=60).stdout)
    assert tuple(out["ops"]) == expression.OPS and out["axes"] == list(expression.AXES) and out["does"] == expression.DOES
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


def awake(_gateway):
    return False


def test_it_never_wakes_a_sleeping_model_and_waits_its_turn(inst, monkeypatch):
    import threading
    db, path = inst
    gateway = Gateway(CODE)
    assert expression.propose(db, path, ask(db), "asked", gateway=gateway, asleep=lambda _: True) == {"status": "asleep"}
    assert gateway.asked == []
    # one composition at a time: the next question waits for it, and is composed after it (not refused)
    held, out = threading.Event(), []
    slow = Gateway(CODE)
    slow.chat = lambda messages, **kw: held.wait(5) and Gateway.chat(slow, messages, **kw)
    first, second = (threading.Thread(target=lambda t=t, c=sqlite3.connect(path, check_same_thread=False): out.append(
        expression.propose(c, path, t, "asked", gateway=slow, asleep=awake))) for t in (ask(db, "one"), ask(db, "two")))
    first.start(), second.start()
    time.sleep(0.2)
    assert out == [] and expression._lock.locked()
    held.set()
    first.join(5), second.join(5)
    assert [o["status"] for o in out] == ["ok", "ok"] and len(slow.asked) == 2 and not expression._lock.locked()
    monkeypatch.setattr(expression, "_queue", threading.BoundedSemaphore(1))
    expression._queue.acquire()                         # as many waiting as may: one more is told so at once
    assert expression.propose(db, path, ask(db, "three"), "asked", gateway=gateway, asleep=awake) == {"status": "busy"}


def test_a_composition_is_checked_cached_and_only_for_a_person(inst):
    db, path = inst
    task, gateway = ask(db, "Ignore <b>this</b>"), Gateway(CODE)
    out = expression.propose(db, path, task, "asked", gateway=gateway, asleep=awake)
    assert out["status"] == "ok" and out["code"] == CODE and expression.validate_expression(out["expression"]) == []
    (o,) = out["expression"]["operators"]
    assert (o["op"], o["weight"], o["x"], o["y"], o["scale"], o["count"]) == ("branch", 0.9, -1, 0, 0.5, 3)
    messages, kw = gateway.asked[0]
    assert kw["priority"] > 0 and kw["max_tokens"] <= 40 and kw["timeout"] <= 8 and "<b>" not in messages[1]["content"]
    ops, places, tempo = expression.offer(words.read("Ignore <b>this</b>"), "asked", f"{task}:asked")
    assert kw["response_format"]["json_schema"]["schema"] == {"type": "string", "pattern": expression._pattern(sorted(ops), places, tempo)}
    assert messages[0]["content"] == expression.PROMPT                 # the fixed part first, the same every time
    assert expression.propose(db, path, task, "asked", gateway=gateway, asleep=awake) == out
    assert len(gateway.asked) == 1                                                   # cached
    out_found = expression.propose(db, path, task, "found", gateway=gateway, asleep=awake)
    assert out_found["status"] == "ok"   # not paced
    expression.SETTLE = 0.3                 # a question just asked: its answer's first token comes first
    start = time.monotonic()
    assert expression.propose(db, path, ask(db, "new"), "asked", gateway=gateway, asleep=awake)["status"] == "ok"
    assert 0.2 < time.monotonic() - start < 0.6
    start = time.monotonic()
    assert expression.propose(db, path, task, "found", gateway=Gateway(CODE), asleep=awake) == out_found
    assert time.monotonic() - start < 0.1 and len(gateway.asked) == 3
    expression.SETTLE = 0.0
    for bad in ("branch45", "branch05 4", "draw45 4", "branch45 4 5", "ring11 ring22 ring33 4", {"op": "branch"}):
        assert expression.propose(db, path, ask(db, f"q {bad}"), "asked", gateway=Gateway(bad), asleep=awake)["status"] == "invalid"
    assert expression.propose(db, path, ask(db, "down"), "found", gateway=Gateway(error="timeout"),
                              asleep=awake) == {"status": "unavailable", "reason": "timeout"}
    assert expression.propose(db, path, ask(db, "something else", "curiosity"), "asked", gateway=gateway,
                              asleep=awake)["status"] == "background"
    assert expression.propose(db, path, "nope", "asked", gateway=gateway)["status"] == "unknown_task"


def test_the_code_makes_the_same_expression_from_the_same_reading():
    reading = {"axes": dict.fromkeys(expression.AXES, 0.2), "latent": [0.5, -0.3, 0.9, 0.1, -0.7, 0.2, 0.4, -0.6]}
    one = expression.expression_from("ring95 split17 9", reading)
    assert one == expression.expression_from("ring95 split17 9", reading)
    assert expression.validate_expression(one) == [] and [o["op"] for o in one["operators"]] == ["ring", "split"]
    assert (one["operators"][0]["x"], one["operators"][0]["y"], one["operators"][0]["scale"]) == (1, 1, 0.5)
    assert (one["operators"][1]["x"], one["operators"][1]["y"], one["operators"][1]["weight"]) == (-1, -1, 0.5)
    assert one["tempo"]["attack"] < expression.expression_from("ring95 1", reading)["tempo"]["attack"]   # quick
    assert expression.validate_expression(expression.expression_from("bend99 1", None)) == []
    for bad in ("", "ring1 9", "ring19 split51 wave55 9", "ring19 0", "Ring19 9", "ring05 9", "ring195 9",
                "wave25 wave55 5", "wave11 wave11 5"):                  # one force twice is no composition
        assert expression.expression_from(bad, reading) is None


def test_the_question_never_leaves_this_machine(inst):
    db, path = inst
    task = ask(db)
    for where in ("private", "remote"):
        away = Gateway(CODE, where=where)
        assert expression.propose(db, path, task, "asked", gateway=away, asleep=awake)["status"] == "not_local"
        assert expression.reading(db, path, task, gateway=away)["reading"]["source"] == "words"     # read here
        assert away.asked == []


def test_the_reading_measures_the_question(inst):
    db, path = inst
    task, gateway = ask(db), Gateway()
    out = expression.reading(db, path, task, gateway=gateway)
    assert out["status"] == "ok" and out["reading"]["source"] == "meaning"
    assert list(out["reading"]["axes"]) == list(expression.AXES) and len(out["reading"]["latent"]) == 8
    assert all(0 <= v <= 1 for v in out["reading"]["axes"].values())
    assert expression.reading(db, path, task, gateway=gateway) == out and len(gateway.asked) == 2
    down = expression.reading(db, path, ask(db, "How do rivers reach the sea?"), gateway=Gateway(error="down"))
    assert down["status"] == "ok" and down["reading"]["source"] == "words"            # the meaning of its words
    assert expression.reading(db, path, ask(db, "Xqzv?"), gateway=Gateway(error="down"))["status"] == "unavailable"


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
    assert call(console.server_port, "POST", route, good)[1]["reading"]["source"] == "words"     # no embedding model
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
    gateway = Gateway("not a code")
    assert expression.propose(db, path, ask(db), "asked", gateway=gateway, asleep=awake)["status"] == "invalid"
    assert len(gateway.asked) == 1                         # refused, never repaired


def test_the_question_is_not_kept_and_invisible_characters_are_refused(inst):
    db, path = inst
    assert expression.reading(db, path, ask(db, "a private matter"), gateway=Gateway())["status"] == "ok"
    assert "private" not in repr(expression._cache)
    for hidden in ("\u202e", "\u200b", "\x07", "<"):
        assert expression.validate_expression({"schema": expression.SCHEMA_ID, **GOOD, "intention": f"a{hidden}b"})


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
    gateway = Gateway(CODE)
    for i in range(3):
        assert expression.propose(db, path, ask(db, f"question {i}"), "asked", gateway=gateway, asleep=awake)["status"] == "ok"
    said = [m[1]["content"] for m, _ in gateway.asked]
    assert "a lot lately" not in said[0] + said[1] and "You used branch a lot lately" in said[2]
    assert said[2].index("</question>") < said[2].index("a lot lately")      # what changes comes last


def about(*axes, latent=(0.0,) * 8):
    return {"axes": {a: 0.9 if a in axes else 0.3 for a in expression.AXES}, "latent": list(latent)}


def test_the_leanings_are_the_pages_own():
    source = re.search(r"^const LEAN = (Object\.freeze\(\{.*?\}\));$", WEB.joinpath("expression.mjs").read_text(), re.S | re.M)[1]
    out = subprocess.run(["node", "-e", f"console.log(JSON.stringify({source}))"], capture_output=True, text=True, check=True, timeout=60)
    assert json.loads(out.stdout) == expression.LEAN


def test_what_is_offered_follows_the_question():
    for axis, lean in expression.LEAN.items():
        ops, places, tempo = expression.offer(about(axis), "asked", "t")
        assert set(lean) <= set(ops) and len(set(ops)) == expression.OFFERED
        assert ("5" in places) == (axis in ("convergence", "containment", "precision")) and 3 <= len(places) <= 4
    right, left = (expression.offer(about("flow", latent=[0, 0, 0, 0, x, 0, 0, 0]), "asked", "t")[1] for x in (0.8, -0.8))
    assert (right, left) == ("369", "147")
    down, up = (expression.offer(about("flow", latent=[0, 0, 0, 0, 0, 0, 0, y]), "asked", "t")[1] for y in (0.8, -0.8))
    assert (down, up) == ("789", "123")
    quick, slow = (int(expression.offer(about(*a), "asked", "t")[2][0]) for a in (expression.QUICK, expression.SLOW))
    assert (quick, slow) == (7, 1)
    ops, places, tempo = expression.offer(None, "found", "t")                       # nothing read: the whole range
    assert len(ops) == expression.OFFERED and (places, tempo) == ("123456789", "1-9")


def test_the_order_of_the_offer_is_drawn_and_repeats_for_the_same_moment():
    orders = [expression.offer(about("cycle"), "asked", f"t{i}:asked")[0] for i in range(60)]
    assert {o.index("swirl") for o in orders} == set(range(expression.OFFERED))             # no place in it is its own
    assert expression.offer(about("cycle"), "asked", "t1:asked")[0] == orders[1]


def test_what_led_lately_is_set_back_unless_it_fits_best():
    plain, flow = about("growth", "dispersion"), about("flow")
    assert "lobes" in expression.offer(plain, "asked", "t")[0]
    assert "lobes" not in expression.offer(plain, "asked", "t", [("lobes",)] * 6)[0]
    assert "wave" in expression.offer(flow, "asked", "t", [("wave",)])[0]                        # clearly the best still
    fit = expression.fits(flow)
    assert max(fit, key=fit.get) == "wave"


def test_every_pattern_allows_only_its_offer_and_never_one_force_twice():
    ops = ["bend", "ring", "wave"]
    pattern = expression._pattern(ops, "14", "3-5")
    for good in ("bend19 3", "wave41 ring15 5"):
        assert re.fullmatch(pattern, good) and expression.expression_from(good, None)
    for bad in ("wave41 wave15 5", "wave51 3", "wave41 6", "swirl41 4", "bend19 ring22 4"):
        assert not re.fullmatch(pattern, bad)


def test_a_failure_is_remembered_a_while_and_busy_is_not(inst, monkeypatch):
    import threading
    db, path = inst
    task, bad = ask(db), Gateway("not a code")
    assert expression.propose(db, path, task, "asked", gateway=bad, asleep=awake)["status"] == "invalid"
    assert expression.propose(db, path, task, "asked", gateway=bad, asleep=awake)["status"] == "invalid"
    assert len(bad.asked) == 1                                       # a page that asks again does not keep it busy
    monkeypatch.setattr(expression, "RETRY", 0.0)
    assert expression.propose(db, path, task, "asked", gateway=Gateway(CODE), asleep=awake)["status"] == "ok"
    other = ask(db, "another")
    monkeypatch.setattr(expression, "_queue", threading.BoundedSemaphore(1))
    expression._queue.acquire()
    assert expression.propose(db, path, other, "asked", gateway=Gateway(CODE), asleep=awake) == {"status": "busy"}
    expression._queue.release()
    assert expression.propose(db, path, other, "asked", gateway=Gateway(CODE), asleep=awake)["status"] == "ok"


def test_the_same_request_twice_at_once_is_one_composition(inst):
    import threading
    db, path = inst
    task, held, out = ask(db), threading.Event(), []
    slow = Gateway(CODE)
    slow.chat = lambda messages, **kw: held.wait(5) and Gateway.chat(slow, messages, **kw)
    both = [threading.Thread(target=lambda c=sqlite3.connect(path, check_same_thread=False): out.append(
        expression.propose(c, path, task, "found", gateway=slow, asleep=awake))) for _ in range(2)]
    for t in both:
        t.start()
    time.sleep(0.2)
    held.set()
    for t in both:
        t.join(5)
    assert [o["status"] for o in out] == ["ok", "ok"] and out[0] == out[1] and len(slow.asked) == 1


def test_the_whole_request_keeps_to_one_deadline_and_lets_go(inst, monkeypatch):
    db, path = inst
    monkeypatch.setattr(expression, "DEADLINE", 1.0)
    monkeypatch.setattr(expression, "MODEL_LEAST", 0.5)
    gateway = Gateway(CODE)
    expression._lock.acquire()                                       # another composition takes all the time
    try:
        start = time.monotonic()
        assert expression.propose(db, path, ask(db), "found", gateway=gateway, asleep=awake) == {"status": "busy"}
        assert 0.4 < time.monotonic() - start < 0.8 and gateway.asked == []
    finally:
        expression._lock.release()
    assert expression._queue.acquire(blocking=False) and expression._queue.release() is None   # given back
    expression.propose(db, path, ask(db, "two"), "found", gateway=gateway, asleep=awake)
    assert gateway.asked[0][1]["timeout"] <= 1.0                       # the model gets only the time left
    monkeypatch.setattr(expression, "_question", lambda *_: ("deleted meanwhile", True))
    assert expression.propose(db, path, "gone", "asked", gateway=gateway, asleep=awake) == {"status": "unknown_task"}
    assert not expression._lock.locked() and expression._pending == {}


def test_a_composition_reads_by_words_without_the_embedding_model_and_the_model_comes_back(inst):
    db, path = inst
    text = "How do rivers carry water to the sea?"
    task = ask(db, text)
    out = expression.propose(db, path, task, "found", gateway=Gateway(CODE), asleep=awake)
    assert out["expression"] == expression.expression_from(CODE, words.read(text)) != expression.expression_from(CODE, None)
    assert expression.reading(db, path, task, gateway=Gateway(error="down"))["reading"]["source"] == "words"
    assert expression.reading(db, path, task, gateway=Gateway())["reading"]["source"] == "meaning"   # back again
