"""The benchmark adapters (NERVOUS SPEC 17.7; acceptance/nervous/bench): OSWorld, WebArena and AndroidWorld task files
in each benchmark's own published format (fixtures written for these tests: tests/nervous/fixtures/organs/bench), the
dry run, the refusal of any score the benchmark's evaluator did not produce, the labels, the learning switch, and one
fixture run of the driver: a WebArena-format task handed to the product's runner through `orchestrator.submit`, on a
loopback page in headless Chromium, with a scripted stand-in for the answer model (no model server is called). No
benchmark is installed here and none is downloaded: every benchmark run stops with its reason."""
from __future__ import annotations

import dataclasses
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

import pytest

from neuroscifi.acceptance.nervous import bench
from neuroscifi.acceptance.nervous.bench import androidworld, common, osworld, webarena
from neuroscifi.inference.gateway import ChatResult
from neuroscifi.instance import store
from neuroscifi.nervous import record
from neuroscifi.webcortex import browser

ROOT = Path(__file__).resolve().parents[2]
FIXTURES = ROOT / "tests" / "nervous" / "fixtures" / "organs" / "bench"
PAGE = (ROOT / "tests" / "nervous" / "fixtures" / "web" / "form.html").read_bytes()
BROWSER, BROWSER_REASON = browser.BrowserRenderer(None).available()
T0 = 1_800_000_000.0
AARCH64 = common.host() == ("linux", "aarch64")


# ---- the task files ------------------------------------------------------------------------------------------------
def test_osworld_meta_and_example_files_are_read_and_mapped(tmp_path):
    adapter = osworld.OSWorld()
    tasks = adapter.load(FIXTURES / "osworld" / "test_small.json")
    assert [t.id[:8] for t in tasks] == ["0f7c3a1e", "5b2e9c47", "a3c1d2e4"]
    chrome, multi, os_task = tasks
    assert chrome.environment == "desktop" and chrome.objective.startswith("Make the browser open with a blank page")
    assert adapter.grants(chrome, {}) == [{"environment": "desktop", "scope_value": "Google Chrome",
                                           "risk_max": "irreversible", "origins": ["cli"], "live_session": True,
                                           "note": f"OSWorld task {chrome.id}"}]
    cua = {"cua": "http://127.0.0.1:8000/mcp", "cua_secret": "osworld_vm"}
    assert adapter.blockers(chrome, cua) == []                  # a grant names the Cua computer: no gap is left
    assert adapter.blockers(chrome, {}) == ["no Cua computer endpoint given (cua: the loopback MCP URL of the "
                                            "driver inside the VM)"]
    spec, = adapter.grants(chrome, cua)
    assert spec["cua"] == cua["cua"] and spec["cua_secret"] == "osworld_vm"
    assert common.grant_argv(spec)[-4:] == ["--cua", cua["cua"], "--cua-secret", "osworld_vm"]
    store.create(tmp_path / "i.sqlite", T0).close()             # the owner's command writes it as the driver does
    gid = common.owner(common.grant_argv(spec), tmp_path / "i.sqlite")["id"]
    db = store.open_existing(tmp_path / "i.sqlite")
    try:
        detail = json.loads(db.execute("SELECT detail FROM nervous_grants WHERE id=?", (gid,)).fetchone()[0])
        assert (detail["cua"], detail["cua_secret"]) == (cua["cua"], "osworld_vm")
    finally:
        db.close()
    assert any("not one application" in b for b in adapter.blockers(multi, {}))
    assert osworld.INFEASIBLE in adapter.blockers(os_task, {})
    single = adapter.load(FIXTURES / "osworld" / "examples" / "chrome" / f"{chrome.id}.json")
    assert single == [chrome] or single[0].raw == chrome.raw
    assert [t.id for t in adapter.load(FIXTURES / "osworld" / "test_small.json", [multi.id])] == [multi.id]


def test_webarena_configs_are_read_and_mapped(monkeypatch):
    adapter = webarena.WebArena()
    tasks = adapter.load(FIXTURES / "webarena" / "test.raw.json")
    assert [t.id for t in tasks] == ["9001", "9002", "9003"]
    url_task, answer_task, multi = tasks
    assert adapter.blockers(url_task, {})[-1].startswith("a site address is not set")
    monkeypatch.setenv("SHOPPING_ADMIN", "http://127.0.0.1:7780")
    assert adapter.blockers(url_task, {}) == []
    assert adapter.grants(url_task, {}) == [{"environment": "web", "scope_value": "127.0.0.1:7780",
                                             "risk_max": "irreversible", "origins": ["cli"],
                                             "note": "WebArena task 9001", "loopback": True}]
    assert adapter.objective(url_task, {}) == "Open the order form"                 # never the address itself
    deep = dataclasses.replace(url_task, raw=dict(url_task.raw, start_url="__SHOPPING_ADMIN__/admin/sales/order/"))
    assert adapter.objective(deep, {}) == "Open the order form. Start at the page /admin/sales/order/ of the site."
    assert webarena.NO_ANSWER in adapter.blockers(answer_task, {}) and webarena.LOGIN in adapter.blockers(
        answer_task, {})
    assert webarena.LOGIN not in adapter.blockers(answer_task, {"logged_in": True})
    found = adapter.blockers(multi, {"sites": {"gitlab": "http://127.0.0.1:8023", "reddit": "http://127.0.0.1:9999"}})
    assert webarena.FUZZY in found and webarena.MULTI_SITE in found


def test_androidworld_flags_are_read_and_mapped():
    adapter = androidworld.AndroidWorld()
    tasks = adapter.load(FIXTURES / "androidworld" / "tasks.flags")
    assert [t.id for t in tasks] == ["ContactsAddContact#0", "ContactsAddContact#1", "SimpleCalendarAddOneEvent#0",
                                     "SimpleCalendarAddOneEvent#1"]
    assert tasks[0].raw["seed"] == 30 and tasks[0].environment == "mobile"
    assert adapter.blockers(tasks[0], {})[0].startswith("no app package given for ContactsAddContact")
    options = {"packages": {"ContactsAddContact": ["com.android.contacts"]}}
    assert adapter.blockers(tasks[0], options) == []
    assert adapter.grants(tasks[0], options) == [{"environment": "mobile", "scope_value": "com.android.contacts",
                                                  "risk_max": "irreversible", "origins": ["cli"],
                                                  "note": "AndroidWorld ContactsAddContact#0"}]
    assert [t.id for t in adapter.load(FIXTURES / "androidworld" / "tasks.flags", ["SimpleCalendarAddOneEvent"])] \
        == ["SimpleCalendarAddOneEvent#0", "SimpleCalendarAddOneEvent#1"]


@pytest.mark.parametrize("name,body", [
    ("osworld", {"id": "x", "instruction": "y", "config": [{"type": "launch"}], "evaluator": {"func": "f",
                                                                                            "result": {}}}),
    ("osworld", {"id": "x", "instruction": "y", "config": [], "evaluator": {"func": []}}),
    ("webarena", [{"sites": ["shop"], "task_id": 1, "require_login": False, "start_url": "", "intent": "i",
                   "eval": {"eval_types": ["url_match"], "reference_url": ""}}]),
    ("webarena", [{"sites": ["reddit"], "task_id": True, "require_login": False, "start_url": "", "intent": "i",
                   "eval": {"eval_types": ["url_match"], "reference_url": ""}}]),
    ("webarena", [{"sites": ["reddit"], "task_id": 1, "require_login": False, "start_url": "", "intent": "i",
                   "eval": {"eval_types": ["string_match"]}}]),
    ("androidworld", "--tasks=contacts_add\n"),
    ("androidworld", "--tasks=ContactsAddContact\n--rm_rf=1\n"),
    ("androidworld", "--tasks=ContactsAddContact\n--suite_family=miniwob\n"),
])
def test_a_file_not_in_the_benchmark_format_is_refused(tmp_path, name, body):
    path = tmp_path / "tasks"
    path.write_text(body if isinstance(body, str) else json.dumps(body))
    with pytest.raises(common.FormatError):
        bench.ADAPTERS[name]().load(path)


# ---- the dry run and the machine ---------------------------------------------------------------------------------
def test_dry_runs_print_the_plan_and_run_nothing(capsys, monkeypatch):
    monkeypatch.setenv("SHOPPING_ADMIN", "http://127.0.0.1:7780")
    for name, file in (("osworld", "osworld/test_small.json"), ("webarena", "webarena/test.raw.json"),
                       ("androidworld", "androidworld/tasks.flags")):
        assert bench.main([name, str(FIXTURES / file), "--dry-run", "--learning", "off"]) == 0
        out = capsys.readouterr().out
        assert out.splitlines()[0].startswith(f"{name}: ") and "learning: off" in out
        assert common.SELF_RUN in out and "this machine: " in out
    assert ("    grant: nsf nervous grant web 127.0.0.1:7780 --up-to irreversible --yes-irreversible --origins cli "
            "--note 'WebArena task 9001' --loopback") in common.dry_run(webarena.WebArena(),
                                                                       FIXTURES / "webarena" / "test.raw.json")
    assert bench.main(["webarena", str(FIXTURES / "osworld" / "test_small.json"), "--dry-run"]) == 2


@pytest.mark.parametrize("name", sorted(bench.ADAPTERS))
def test_a_benchmark_run_here_stops_with_its_reason(name, tmp_path, capsys):
    adapter = bench.ADAPTERS[name]()
    reason = adapter.supported()
    assert reason is not None                                  # nothing of any benchmark is installed here
    if AARCH64:
        assert reason == {"osworld": osworld.UNSUPPORTED_HERE, "webarena": webarena.UNSUPPORTED_HERE,
                          "androidworld": androidworld.UNSUPPORTED_HERE}[name]
    task = adapter.load({"osworld": FIXTURES / "osworld" / "test_small.json",
                         "webarena": FIXTURES / "webarena" / "test.raw.json",
                         "androidworld": FIXTURES / "androidworld" / "tasks.flags"}[name])[0]
    with pytest.raises(common.Unsupported, match="cannot run on this machine|not installed"):
        common.drive(adapter, task, workdir=tmp_path)
    file = {"osworld": "osworld/test_small.json", "webarena": "webarena/test.raw.json",
            "androidworld": "androidworld/tasks.flags"}[name]
    assert bench.main([name, str(FIXTURES / file), "--out", str(tmp_path / "r.jsonl")]) == 3
    assert reason in capsys.readouterr().err and not (tmp_path / "r.jsonl").exists()
    assert list(tmp_path.iterdir()) == []                      # no individual was made


# ---- no score without the benchmark's evaluator ------------------------------------------------------------------
def test_a_score_comes_only_from_the_benchmarks_evaluator(tmp_path):
    with pytest.raises(ValueError):
        common.Evaluation("osworld", "x.f", "desktop_env", None, 1.0)          # cannot be made by hand

    def mine():
        return 1.0
    with pytest.raises(ValueError, match="must come from desktop_env"):
        common.evaluate("osworld", mine)

    def theirs():
        return 0.5
    theirs.__module__ = "desktop_env.desktop_env"                              # as OSWorld's own method reports it
    ev = common.evaluate("osworld", theirs)
    assert ev.score == 0.5 and ev.function.startswith("desktop_env.desktop_env.") and ev.package == "desktop_env"

    def too_much():
        return 7
    too_much.__module__ = "android_world.task_evals"
    with pytest.raises(ValueError, match="not a score"):
        common.evaluate("androidworld", too_much)
    with pytest.raises(ValueError, match="fixture run has no score"):
        common.Result("osworld", "t", "fixture", True, "verified", None, T0, T0, evaluation=ev)
    with pytest.raises(ValueError, match="this benchmark"):
        common.Result("webarena", "t", "benchmark", True, "verified", None, T0, T0, evaluation=ev)
    scored = common.Result("osworld", "t", "benchmark", False, "verified", "ne_x", T0, T0 + 1, evaluation=ev)
    assert scored.to_json()["score"] == 0.5 and scored.to_json()["label"] == common.SELF_RUN
    assert "score 0.5 (desktop_env.desktop_env." in common.line(scored) and "learning off" in common.line(scored)
    common.write(scored, tmp_path / "r.jsonl")
    with pytest.raises(TypeError):
        common.write({"score": 1.0}, tmp_path / "r.jsonl")
    assert [json.loads(x)["score"] for x in (tmp_path / "r.jsonl").read_text().splitlines()] == [0.5]


# ---- the driver: one fixture run through the product ---------------------------------------------------------------
class Shop:
    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                data = PAGE if self.path.split("?")[0] in ("/", "/form.html") else b""
                self.send_response(200 if data else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.origin = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


class Stand:
    """The answer model's stand-in: the plan, then `go_to` the granted origin, then `finish`. Its goal is the order
    form itself on the site (its heading), not only an address of the site: an address alone does not show that the
    order form is what opened, so the request would not be fully checked (Day 1, LIVE-01)."""

    def __init__(self, origin):
        self.plan = {"intentions": [{"verb": "navigate", "object": "order form", "expect": [], "parameters": {}}],
                     "goal": [{"p": "url_matches", "pattern": origin + "/*"},
                              {"p": "exists", "target": {"role": "heading", "name": "Order a notebook"}}]}
        self.turns = [[("act", {"intention": 0, "how": "go_to", "target": None, "value": {"origin": "127.0.0.1"}})],
                      [("finish", {"summary": "opened"})]]

    def _result(self, text="", calls=()):
        tool_calls = [{"id": f"c{i}", "type": "function", "function": {"name": n, "arguments": json.dumps(a)}}
                      for i, (n, a) in enumerate(calls)]
        return ChatResult(text=text, model="stand-in", tool_calls=tool_calls, prompt_tokens=10, completion_tokens=5)

    def structured(self, messages, schema, *, name, purpose, **kwargs):
        return self.plan, [self._result(json.dumps(self.plan))]

    def chat(self, messages, *, purpose, tools=None, **kwargs):
        return self._result("", self.turns.pop(0) if self.turns and tools else ())


@pytest.mark.skipif(not BROWSER, reason=f"no browser for the web level here: {BROWSER_REASON}")
@pytest.mark.parametrize("learning", [True, False])
def test_a_fixture_run_goes_through_the_products_runner_and_has_no_score(tmp_path, learning):
    shop = Shop()
    try:
        path = tmp_path / "i.sqlite"
        store.create(path, T0).close()
        adapter = webarena.WebArena()
        task = adapter.load(FIXTURES / "webarena" / "test.raw.json", ["9001"])[0]
        options = {"sites": {"shopping_admin": shop.origin}}
        result = common.drive(adapter, task, options=options, learning=learning, individual=path, fixture=True,
                              gateway=Stand(shop.origin))
    finally:
        shop.close()
    assert result.run == "fixture" and result.label == common.FIXTURE_LABEL and result.score is None
    assert result.evaluation is None and result.outcome == "verified" and result.episode
    assert "no score" in common.line(result) and common.FIXTURE_LABEL in common.line(result)
    db = store.open_existing(path)
    try:
        episode = record.episode(db, result.episode)
        assert (episode["policy"] is None) is learning                       # Policy(learning=False) is stored
        if not learning:
            assert json.loads(episode["policy"])["learning"] is False
        assert [s["op"] for s in record.steps(db, result.episode)] == ["navigate"]
        rows = db.execute("SELECT environment, scope_value, risk_max, created_by, revoked_by FROM nervous_grants"
                          ).fetchall()                                        # written and revoked by the owner's CLI
        assert rows == [("web", shop.origin.split("//")[1], "irreversible", "owner_cli", "owner_cli")]
        task_row = db.execute("SELECT objective, mode, origin FROM web_tasks").fetchone()
        assert task_row == ("Open the order form", "act", "cli")
    finally:
        db.close()


def test_the_product_never_imports_the_adapters():
    product = ROOT / "src" / "neuroscifi"
    offenders = [str(p.relative_to(product)) for p in product.rglob("*.py")
                 if not p.relative_to(product).as_posix().startswith("acceptance/")
                 and "acceptance.nervous.bench" in p.read_text(encoding="utf-8")]
    assert offenders == []
