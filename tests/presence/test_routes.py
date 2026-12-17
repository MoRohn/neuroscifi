"""Presence endpoints over real HTTP: the console long-poll (token, Host/Origin checks kept), Pocket's family-scoped
conditional poll (no other family's activity), Tier C proposals through the inference gateway (fake local server)."""
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
import subprocess
import sys
import threading
import time

import pytest

from neuroscifi.console import server as console_server
from neuroscifi.instance import store
from neuroscifi.pocket import server as bridge
from neuroscifi.presence import expression, scene_spec
from neuroscifi.webcortex import orchestrator, state

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "inference"))
from fake_openai import FakeOpenAI  # noqa: E402

TOKEN = "presence-token-" + "p" * 30


def call(port, method, route, body=None, *, token=TOKEN, headers=None, timeout=30):
    c = HTTPConnection("127.0.0.1", port, timeout=timeout)
    sent = {"Authorization": f"Bearer {token}"} if token else {}
    if body is not None:
        sent["Content-Type"] = "application/json"
    sent.update(headers or {})
    c.request(method, route, json.dumps(body).encode() if body is not None else None, sent)
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, json.loads(data) if data else None


@pytest.fixture
def console(tmp_path):
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, time.time())) as db:
        state.set_config(db, {"enabled": True}, time.time())
    srv = console_server.ConsoleServer(path, 0, token=TOKEN)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    srv.path = path
    yield srv
    srv.shutdown()
    srv.server_close()


def test_console_presence_requires_token_and_trusted_origin(console):
    port = console.server_port
    assert call(port, "GET", "/api/presence", token=None)[0] == 403
    assert call(port, "GET", "/api/presence", token="wrong-" + "x" * 30)[0] == 403
    assert call(port, "GET", "/api/presence", headers={"Origin": "http://evil.example"})[0] == 403
    assert call(port, "GET", "/api/presence", headers={"Host": "attacker.example"})[0] == 403
    assert call(port, "GET", "/api/presence?wait=99")[0] == 400
    assert call(port, "GET", "/api/presence?since=<script>")[0] == 400
    assert call(port, "GET", "/api/presence?bogus=1")[0] == 400
    status, body = call(port, "GET", "/api/presence")
    assert status == 200 and body["schema"] == "nsf.presence.state/1" and body["version"]


def test_console_long_poll_answers_unchanged_then_on_change(console):
    port = console.server_port
    _, first = call(port, "GET", "/api/presence")
    t0 = time.monotonic()
    status, body = call(port, "GET", f"/api/presence?since={first['version']}&wait=1")
    assert status == 200 and body == {"unchanged": True, "version": first["version"], "ts": body["ts"]}
    assert 0.9 <= time.monotonic() - t0 < 3
    result = {}

    def poll():
        result["t"] = time.monotonic()
        result["reply"] = call(port, "GET", f"/api/presence?since={first['version']}&wait=15")
        result["dt"] = time.monotonic() - result["t"]

    th = threading.Thread(target=poll)
    th.start()
    time.sleep(0.6)
    with closing(store.connect(console.path)) as db:
        orchestrator.submit(db, "Was the Zephyr compiler version 4.2.0 released?", time.time(), origin="console")
    th.join(20)
    status, body = result["reply"]
    assert status == 200 and body["version"] != first["version"] and body["primary"]["activity"] == "waiting"
    assert result["dt"] < 3   # answered by the change, not by the 15 s timeout


def test_static_presence_assets_carry_the_console_csp(console):
    for route in ("/presence/presence.mjs", "/presence/theme.css", "/presence/theme-boot.js", "/presence/gallery"):
        c = HTTPConnection("127.0.0.1", console.server_port, timeout=10)
        c.request("GET", route)
        r = c.getresponse()
        r.read()
        c.close()
        assert r.status == 200, route
        assert r.headers["Content-Security-Policy"] == console_server.HEADERS["Content-Security-Policy"]


def test_scene_proposal_not_configured_falls_back(console, monkeypatch):
    # the proposal cache is process-wide: an earlier test (e.g. the e2e Tier C run) may have cached this concept
    monkeypatch.setattr(scene_spec, "_results", {})
    status, body = call(console.server_port, "POST", "/api/presence/scene", {"concept": "untangling a timeline"})
    assert status == 200 and body["status"] == "not_configured" and body["fallback"] in scene_spec.CANONICAL
    assert call(console.server_port, "POST", "/api/presence/scene", {"concept": "<svg onload=x>"})[0] == 400
    assert call(console.server_port, "POST", "/api/presence/scene", {"concept": "a", "extra": 1})[0] == 400


GOOD = {"schema": "nsf.presence.scene/1", "concept": "whatever the model says", "body": "present", "eyes": "open",
        "motion": "drift", "elements": [{"primitive": "spiral", "x": 70, "y": 40, "size": 24, "rotation": 0,
                                         "tone": "ink"},
                                        {"primitive": "dot", "x": 86, "y": 70, "size": 6, "rotation": 0,
                                         "tone": "mint"}]}


@pytest.fixture
def fake():
    f = FakeOpenAI(key=None).start()
    yield f
    f.stop()


def gateway_for(fake, tmp_path):
    from neuroscifi.inference import config as iconfig
    from neuroscifi.inference.gateway import Gateway
    return Gateway(iconfig.InferenceConfig(base_url=fake.url))


def test_model_spec_is_validated_and_never_trusted(tmp_path, fake):
    scene_spec._results.clear()
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, time.time())) as db:
        fake.replies.append({"content": json.dumps(GOOD)})
        out = scene_spec.propose(db, path, "untangling a timeline", gateway=gateway_for(fake, tmp_path))
        assert out["status"] == "ok" and out["spec"]["concept"] == "untangling a timeline"   # requester's words
        assert fake.requests[-1]["response_format"]["type"] == "json_schema"
        # markup, out-of-palette colour, out-of-bounds geometry: schema/geometry rejection (after one repair)
        bad = dict(GOOD, elements=[dict(GOOD["elements"][0], tone="#ff0000")])
        fake.replies += [{"content": json.dumps(bad)}, {"content": "<svg><script>alert(1)</script></svg>"}]
        out = scene_spec.propose(db, path, "another idea", gateway=gateway_for(fake, tmp_path))
        assert out["status"] == "unavailable" and out["reason"] == "schema_invalid" and out["fallback"] == "ideation"
        crowded = dict(GOOD, elements=[dict(GOOD["elements"][0]), dict(GOOD["elements"][0], size=26)])
        fake.replies.append({"content": json.dumps(crowded)})
        out = scene_spec.propose(db, path, "stacked shapes", gateway=gateway_for(fake, tmp_path))
        assert out["status"] == "invalid" and "stacked" in out["errors"][0]


def test_validate_spec_rules():
    assert scene_spec.validate_spec(GOOD) == []
    many = dict(GOOD, elements=[dict(GOOD["elements"][1], tone=t, x=44 + 9 * i) for i, t in
                                enumerate(("mint", "pink", "blue", "purple"))])
    errors = scene_spec.validate_spec(many)
    assert any("accent" in e for e in errors)
    assert scene_spec.validate_spec(dict(GOOD, schema="nsf.presence.scene/2"))
    assert scene_spec.nearest("reading the manual") == "reading" and scene_spec.nearest("zzz qqq") == "present"


def test_validate_spec_rejects_non_finite_numbers():
    for bad in (float("nan"), float("inf"), float("-inf")):
        el = dict(GOOD["elements"][0], x=bad)
        assert scene_spec.validate_spec(dict(GOOD, elements=[el, GOOD["elements"][1]])), bad
        el = dict(GOOD["elements"][0], rotation=bad)
        assert scene_spec.validate_spec(dict(GOOD, elements=[el, GOOD["elements"][1]])), bad


def test_model_spec_with_nan_is_not_accepted(tmp_path, fake):
    scene_spec._results.clear()
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, time.time())) as db:
        nan = json.dumps(GOOD).replace('"x": 70', '"x": NaN')
        assert "NaN" in nan
        fake.replies += [{"content": nan}, {"content": nan}]
        out = scene_spec.propose(db, path, "a nan idea", gateway=gateway_for(fake, tmp_path))
        assert out["status"] != "ok"


# ---- Pocket ---------------------------------------------------------------------------------------------------

class Spark:
    def __init__(self, root, research=True):
        self.instance = root / "individual.sqlite"
        with closing(store.create(self.instance, time.time())) as db:
            state.set_config(db, {"enabled": True, "pocket_research": research}, time.time())
        self.server = bridge.PocketServer(("127.0.0.1", 0), bridge.Handler)
        self.server.store = bridge.Store(root / "mobile.sqlite")
        self.server.pair_lock = threading.Lock()
        self.server.invitation, self.server.invitation_deadline = "invite", time.monotonic() + 60
        self.server.instance_db = str(self.instance)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def req(self, route, data=None, token=""):
        return call(self.server.server_port, "POST", "/api/" + route, {} if data is None else data, token=token)

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path)
    yield s
    s.close()


def test_pocket_presence_is_family_scoped(spark):
    _, a = spark.req("pair", {"code": "invite"})
    c = spark.server.store.pair()
    assert spark.req("presence", {}, token="")[0] == 403
    assert spark.req("presence", {}, token="not-a-pairing")[0] == 403
    assert spark.req("research_submit", {"objective": "What is the Zephyr compiler?"}, a["key"])[0] == 201
    status, mine = spark.req("presence", {}, a["key"])
    assert status == 200 and mine["scope"] == "family" and mine["primary"]["activity"] == "waiting"
    assert "Zephyr" in mine["primary"]["label"]
    status, other = spark.req("presence", {}, c)
    assert status == 200 and other["activities"] == [] and "Zephyr" not in json.dumps(other)
    assert spark.req("presence", {"since": mine["version"]}, a["key"]) == (200, {"unchanged": True,
                                                                               "version": mine["version"]})
    assert spark.req("presence", {"since": "x" * 600}, a["key"])[0] == 400       # body over 512 bytes / invalid
    assert spark.req("presence", {"other": 1}, a["key"])[0] == 400


def test_pocket_presence_without_shared_research_is_idle(tmp_path):
    s = Spark(tmp_path, research=False)
    try:
        _, a = s.req("pair", {"code": "invite"})
        status, body = s.req("presence", {}, a["key"])
        assert status == 200 and body["primary"]["activity"] == "idle" and body["sources"]["webcortex"] == "off"
    finally:
        s.close()


EXPRESSION = "presence/expression"


def stand_ins(monkeypatch):
    """expression.py's two answers replaced by ones that record what they were asked; no model."""
    asked = []
    monkeypatch.setattr(expression, "reading", lambda db, path, task, **kw: asked.append((path, task)) or {"status": "ok", "reading": {}})
    monkeypatch.setattr(expression, "propose", lambda db, path, task, moment, **kw: asked.append((path, task, moment)) or {"status": "busy"})
    return asked


def test_pocket_expression_answers_about_the_familys_own_task_only(spark, monkeypatch):
    asked = stand_ins(monkeypatch)
    _, a = spark.req("pair", {"code": "invite"})
    other = spark.server.store.pair()
    task = spark.req("research_submit", {"objective": "What is the Zephyr compiler?"}, a["key"])[1]["id"]
    with closing(store.connect(spark.instance)) as db:
        owners = orchestrator.submit(db, "How do tides work?", time.time(), mode="quick_lookup", origin="console")["id"]
    good = {"task_id": task, "moment": "found", "deliberate": False}
    assert spark.req(EXPRESSION, good, a["key"]) == (200, {"status": "ok", "reading": {}})
    assert spark.req(EXPRESSION, {**good, "deliberate": True}, a["key"]) == (200, {"status": "busy"})
    assert asked == [(str(spark.instance), task), (str(spark.instance), task, "found")]
    for deliberate in (False, True):     # another family's task and the owner's: the reply of a task that never was
        for key, hidden in ((other, task), (a["key"], owners)):
            body = {**good, "deliberate": deliberate, "task_id": hidden}
            unknown = spark.req(EXPRESSION, {**body, "task_id": "never-was"}, key)
            assert spark.req(EXPRESSION, body, key) == unknown == (200, {"status": "unknown_task"})
    assert len(asked) == 2               # nothing was read about them


def test_pocket_expression_reads_through_to_the_real_answer(spark):
    _, a = spark.req("pair", {"code": "invite"})
    task = spark.req("research_submit", {"objective": "What is the Zephyr compiler?"}, a["key"])[1]["id"]
    ask = {"task_id": task, "moment": "asked", "deliberate": False}
    status, body = spark.req(EXPRESSION, ask, a["key"])     # no embedding model here: read from the question's words
    assert status == 200 and body["status"] == "ok" and body["reading"]["source"] == "words"
    assert set(body["reading"]["axes"]) == set(expression.AXES)
    assert spark.req(EXPRESSION, {**ask, "deliberate": True}, a["key"]) == (200, {"status": "not_configured"})


def test_pocket_expression_refuses_bad_credentials_and_bodies(spark, monkeypatch):
    asked = stand_ins(monkeypatch)
    _, a = spark.req("pair", {"code": "invite"})
    good = {"task_id": "task-1", "moment": "asked", "deliberate": False}
    assert spark.req(EXPRESSION, good, token="")[0] == 403
    assert spark.req(EXPRESSION, good, token="not-a-pairing")[0] == 403
    assert spark.req(EXPRESSION, {"x": 1}, token="not-a-pairing")[0] == 403      # the credential comes first
    for bad in ({}, {**good, "x": 1}, {k: v for k, v in good.items() if k != "moment"}, {**good, "moment": "later"},
                {**good, "moment": ["asked"]}, {**good, "deliberate": 1}, {**good, "deliberate": None},
                {**good, "task_id": "<x>"}, {**good, "task_id": 5}, {**good, "task_id": ""},
                {**good, "task_id": "x" * 201}, {**good, "task_id": "x" * 600}, [good]):
        assert spark.req(EXPRESSION, bad, a["key"])[0] == 400, bad
    port, route = spark.server.server_port, "/api/" + EXPRESSION
    padded = json.dumps(good) + " " * 500            # a valid body, over 512 bytes
    for body, kind in ((padded, "application/json"), (json.dumps(good), "text/plain")):
        c = HTTPConnection("127.0.0.1", port, timeout=30)
        c.request("POST", route, body, {"Authorization": f"Bearer {a['key']}", "Content-Type": kind})
        assert c.getresponse().status == 400
        c.close()
    assert call(port, "POST", route, good, token=a["key"], headers={"Origin": "http://elsewhere.example"})[0] == 403
    assert asked == []


def test_pocket_expression_without_shared_research_says_nothing_about_any_task(tmp_path, monkeypatch):
    asked = stand_ins(monkeypatch)
    s = Spark(tmp_path, research=False)
    try:
        _, a = s.req("pair", {"code": "invite"})
        with closing(store.connect(s.instance)) as db:
            real = orchestrator.submit(db, "How do tides work?", time.time(), mode="quick_lookup", origin="console")["id"]
        replies = [s.req(EXPRESSION, {"task_id": t, "moment": "asked", "deliberate": d}, a["key"])
                   for t in (real, "never-was") for d in (False, True)]
        assert replies == [(200, {"status": "unavailable", "reason": "not_shared"})] * 4 and asked == []
    finally:
        s.close()


def test_pockets_page_asks_with_its_own_credential_and_gets_null_on_failure():
    script = """
      const { PocketChannel } = await import(process.argv[1]);
      const sent = [], replies = [{ ok: true, json: async () => ({ status: 'busy' }) }, { ok: false }];
      globalThis.fetch = async (url, options) => { sent.push([url, options]); if (!replies.length) throw new Error('offline'); return replies.shift(); };
      let key = 'k';
      const channel = new PocketChannel({ token: () => key });
      const got = [];
      for (let i = 0; i < 3; i++) got.push(await channel.requestExpression('t1', 'found', true));
      key = null;
      got.push(await channel.requestExpression('t1', 'found', true));
      console.log(JSON.stringify({ got, count: sent.length, first: sent[0] }));
    """
    module = (Path(bridge.__file__).parents[1] / "presence" / "web" / "channel.mjs").as_uri()
    out = subprocess.run(["node", "--input-type=module", "-e", script, module], capture_output=True, text=True, timeout=60)
    assert out.returncode == 0, out.stderr
    said = json.loads(out.stdout)
    assert said["got"] == [{"status": "busy"}, None, None, None] and said["count"] == 3     # no credential: not asked
    url, options = said["first"]
    assert url == "/api/presence/expression" and options["method"] == "POST"
    assert options["credentials"] == "omit" and options["cache"] == "no-store"
    assert options["headers"]["Authorization"] == "Bearer k"
    assert json.loads(options["body"]) == {"task_id": "t1", "moment": "found", "deliberate": True}


SHELL_FILES = {"destinations.mjs": "text/javascript; charset=utf-8", "shell.mjs": "text/javascript; charset=utf-8",
               "shell.css": "text/css; charset=utf-8"}


def fetch(port, route):
    c = HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", route)
    r = c.getresponse()
    body = r.read()
    c.close()
    return r, body


def test_both_apps_serve_the_shell_modules_with_their_types(console, tmp_path):
    """Package 3A: the destination table, the shell and its stylesheet are served by both apps under /presence/, with
    the right content type and each app's own CSP, byte for byte the files on disk."""
    from neuroscifi import presence
    (tmp_path / "pocket").mkdir()
    pocket = Spark(tmp_path / "pocket")
    try:
        for name, mime in SHELL_FILES.items():
            assert name in presence.SHARED and name in presence.POCKET and name in presence.CONSOLE
            on_disk = (presence.WEB / name).read_bytes()
            for port, csp in ((console.server_port, console_server.HEADERS["Content-Security-Policy"]),
                              (pocket.server.server_port, None)):
                r, body = fetch(port, f"/presence/{name}")
                assert r.status == 200, (port, name)
                assert r.headers["Content-Type"] == mime, (name, r.headers["Content-Type"])
                assert body == on_disk, name
                if csp:
                    assert r.headers["Content-Security-Policy"] == csp
                else:
                    assert "script-src 'self'" in r.headers["Content-Security-Policy"]
    finally:
        pocket.close()


ASK_FILES = {"ask.mjs": "text/javascript; charset=utf-8", "ask-state.mjs": "text/javascript; charset=utf-8",
             "ask.css": "text/css; charset=utf-8", "agent.mjs": "text/javascript; charset=utf-8",
             "answer-model.mjs": "text/javascript; charset=utf-8"}
# LIVING L2b: the entity's behaviour engine, imported by presence.mjs on both apps
BEHAVIOUR_FILES = {"events.mjs": "text/javascript; charset=utf-8", "director.mjs": "text/javascript; charset=utf-8",
                   "behavior.mjs": "text/javascript; charset=utf-8",
                   # the living body (MORPHOGENESIS.md)
                   **{f"{n}.mjs": "text/javascript; charset=utf-8"
                      for n in ("morphology", "nerve", "expression", "organism", "living",
                                # what the conversation is about, as its form (SEMANTIC_FORM.md)
                                "discourse", "context", "form", "converse", "shared")}}


def test_both_apps_serve_the_composer_files_with_their_types(console, tmp_path):
    """Package 5A: the composer's component, its mappings and its stylesheet (and package W's agent words, which the
    mappings import, and package S2a's answer model) are served by both apps under /presence/, with the right content
    type and each app's own CSP, byte for byte the files on disk."""
    from neuroscifi import presence
    (tmp_path / "pocket").mkdir()
    pocket = Spark(tmp_path / "pocket")
    try:
        for name, mime in {**ASK_FILES, **BEHAVIOUR_FILES}.items():
            assert name in presence.SHARED and name in presence.POCKET and name in presence.CONSOLE
            on_disk = (presence.WEB / name).read_bytes()
            for port, csp in ((console.server_port, console_server.HEADERS["Content-Security-Policy"]),
                              (pocket.server.server_port, None)):
                r, body = fetch(port, f"/presence/{name}")
                assert r.status == 200, (port, name)
                assert r.headers["Content-Type"] == mime, (name, r.headers["Content-Type"])
                assert body == on_disk, name
                if csp:
                    assert r.headers["Content-Security-Policy"] == csp
                else:
                    assert "script-src 'self'" in r.headers["Content-Security-Policy"]
    finally:
        pocket.close()


def test_the_shell_modules_are_package_data():
    import fnmatch
    import tomllib
    from importlib import resources
    root = Path(__file__).resolve().parents[2]
    patterns = tomllib.loads((root / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"][
        "neuroscifi.presence"]
    for name in (*SHELL_FILES, *ASK_FILES, *BEHAVIOUR_FILES):
        assert any(fnmatch.fnmatch("web/" + name, p) for p in patterns), name
        assert (resources.files("neuroscifi.presence") / "web" / name).is_file(), name


def test_pocket_serves_presence_modules_and_not_the_gallery(spark):
    for route, want in (("/presence/presence.mjs", 200), ("/presence/pocket-boot.mjs", 200),
                        ("/presence/gallery", 404), ("/presence/console-boot.mjs", 404)):
        c = HTTPConnection("127.0.0.1", spark.server.server_port, timeout=10)
        c.request("GET", route)
        r = c.getresponse()
        r.read()
        c.close()
        assert r.status == want, route


def test_whatever_a_served_module_imports_is_served_too(console, tmp_path):
    """A module missing from the list of served files stops every page that imports it, and nothing but a browser or
    this test sees it."""
    import re
    (tmp_path / "pocket").mkdir()
    pocket = Spark(tmp_path / "pocket")
    web = Path(expression.__file__).with_name("web")
    try:
        for port in (console.server_port, pocket.server.server_port):
            todo, seen = ["presence.mjs", "ask.mjs"], set()
            while todo:
                name = todo.pop()
                if name in seen:
                    continue
                seen.add(name)
                c = HTTPConnection("127.0.0.1", port, timeout=30)
                c.request("GET", f"/presence/{name}")
                assert c.getresponse().status == 200, name
                c.close()
                todo += re.findall(r"(?:from|import)\s*\(?'\./([\w-]+\.mjs)'", (web / name).read_text())
            assert {"living.mjs", "converse.mjs", "discourse.mjs", "shared.mjs", "objects.mjs", "pose.mjs", "stage.mjs", "imagine.mjs"} <= seen
    finally:
        pocket.close()
