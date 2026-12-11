"""nervous/organs/demonstration.py: the privacy-preserving demonstration recorder (OpenAdapt's recording idea, realised
natively). A scripted interaction stands in for the owner: Playwright's keyboard and mouse in headless Chromium on a
loopback fixture page (tests/nervous/fixtures/web), so the page receives trusted events as from a person; nothing
reaches the owner's desktop. The record must load through `percept` and `predicates`, and never hold a typed
password."""
from __future__ import annotations

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import secrets
import threading

import pytest

from neuroscifi.nervous import percept, predicates, verify
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.levels import Operation, Target, structure_web
from neuroscifi.nervous.organs import demonstration
from neuroscifi.webcortex import browser

FIXTURES = Path(__file__).parent / "fixtures" / "web"
AVAILABLE, REASON = browser.BrowserRenderer(None).available()
needs_browser = pytest.mark.skipif(not AVAILABLE, reason=f"no browser for the web level here: {REASON}")
TYPED_SECRET = "typed-Pa55word-never-kept"


class Pages:
    """A loopback server of the fixture pages."""

    def __init__(self):
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                file = FIXTURES / self.path.split("?")[0].lstrip("/")
                body = file.read_bytes() if file.suffix == ".html" and file.is_file() else b""
                self.send_response(200 if body else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.origin = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def web(tmp_path):
    pages = Pages()
    gid = "ng_" + secrets.token_hex(16)
    env = Environment("web", f"web:{gid}", "home", gid, None,
                      {"domain": pages.origin.split("//")[1], "loopback": 1})
    provider = structure_web.StructureWeb({"root": tmp_path / "ind.nervous", "timeout": 15.0})

    def open_page(name):
        url = f"{pages.origin}/{name}"
        op = Operation("navigate", "structure", "navigate", "go_to", 0, (Target("url", url),), {"url": url})
        assert provider.perform(op, env, stop=lambda: False).result == "performed"
        return demonstration.WebRecorder(provider, env)

    def drive(fn):
        return provider.session(env).run(lambda s: fn(s.page), timeout=15.0)
    yield open_page, drive
    provider.close()
    for session in structure_web.live_sessions():
        session.close()
    pages.close()


def by_how(record, how):
    return [s for s in record["steps"] if s["how"] == how]


@needs_browser
def test_a_scripted_order_is_recorded_as_descriptors_slots_and_passing_predicates(web):
    open_page, drive = web
    recorder = open_page("form.html")
    initial = recorder.start()

    def owner(page):
        page.click("#who")
        page.keyboard.type("Grace")
        page.click("#qty")
        page.keyboard.press("Control+a")
        page.keyboard.type("2")
        page.focus("#colour")
        page.keyboard.press("ArrowDown")                  # Green -> Blue: a trusted change, not a key step
        page.click("#gift")
        page.evaluate("document.querySelector('input[value=pickup]').click()")   # page script: not the owner
        page.click("text=Place order")
    drive(owner)
    rec = recorder.stop("Order 2 notebooks in blue for Grace, gift wrapped", "create")

    assert rec["schema"] == demonstration.SCHEMA and rec["source"] == "demonstration" and rec["provided_by"] == "owner"
    assert [(s["how"], s["target"]["role"], s["target"]["name"]) for s in rec["steps"]] == [
        ("enter_text", "textbox", "Your name"), ("enter_text", "spinbutton", "Quantity"),
        ("choose", "combobox", "Colour"), ("toggle", "checkbox", "Gift wrap"), ("activate", "button", "Place order")]
    name, qty, colour, gift, order = rec["steps"]
    assert name["value"] == {"param": "your_name"} and rec["parameters"] == {"your_name": "Grace", "quantity": "2",
                                                                           "colour": "Blue"}
    assert name["expect"] == [{"p": "value_equals", "target": {"role": "textbox", "name": "Your name"},
                               "value": "Grace"}]
    assert gift["op"] == "check" and gift["expect"] == [
        {"p": "state_has", "target": {"role": "checkbox", "name": "Gift wrap"}, "state": "checked"}]
    assert ["form", None] not in order["target"]["anchors"] and ["heading", "Order a notebook"] in order["target"][
        "anchors"]
    assert order["target"]["h"] == next(e.h for e in initial.entities if e.name == "Place order")   # the level's handle
    assert [s["verb"] for s in rec["steps"]] == ["create", "create", "create", "create", "create"]
    assert {"p": "text_contains", "target": {"role": "status"}, "text": "Ordered 2 for Grace"} in rec["goal"]
    assert not by_how(rec, "press_key")                 # the ArrowDown inside the select is the choice, not a step

    steps = demonstration.validate(rec)                 # what the skills lane calls
    assert steps == rec["steps"]
    for step in steps:
        assert predicates.validate(step["expect"], literal=True) == step["expect"]
    final = percept.Percept.from_json(rec["final"])
    assert percept.Percept.from_json(rec["initial"]).digest == rec["initial"]["digest"]
    assert all(verify.evaluate(p, None, final) == "pass" for p in rec["goal"])
    assert final.facts["url"].endswith("/form.html") and rec["env_class"] == initial.env_class


@needs_browser
def test_a_password_becomes_a_secret_slot_and_is_never_kept(web):
    open_page, drive = web
    recorder = open_page("login.html")
    recorder.start()

    def owner(page):
        page.click("#user")
        page.keyboard.press("Control+a")
        page.keyboard.type("grace")
        page.click("#pass")
        page.keyboard.press("Control+a")
        page.keyboard.type(TYPED_SECRET)
        page.click("#code")
        page.keyboard.press("Control+a")
        page.keyboard.type("271828")
        page.keyboard.press("Enter")
        page.evaluate(f"window['{recorder.binding}']({{kind: 'click', index: 99, records: [], url: 'x'}})")
    drive(owner)
    rec = recorder.stop("Sign in as grace")
    text = json.dumps(rec)
    assert TYPED_SECRET not in text and "hunter2-fixture-secret" not in text and "271828" not in text
    assert [(s["how"], s["target"] and s["target"]["name"], s["value"]) for s in rec["steps"]] == [
        ("enter_text", "User name", {"param": "user_name"}), ("enter_text", "Password", {"secret": "password"}),
        ("enter_text", "One-time code", {"secret": "one_time_code"}),
        ("press_key", "One-time code", {"key": "Enter"})]          # Enter's implicit submission click is not a step
    assert rec["secrets"] == ["password", "one_time_code"] and rec["parameters"] == {"user_name": "grace"}
    secret_steps = [s for s in rec["steps"] if isinstance(s["value"], dict) and "secret" in s["value"]]
    assert all(s["expect"] == [] for s in secret_steps)                       # a secret value is never checked
    assert rec["dropped"] == 1                                                # the page's forged report
    demonstration.validate(rec)
    bad = json.loads(text)
    bad["parameters"]["password"] = "x"
    with pytest.raises(ValueError):
        demonstration.validate(bad)


def test_workspace_operations_are_recorded_with_their_predicates(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    env = Environment("files", "files:ng_demo", "home", "ng_demo", str(root))
    recorder = demonstration.WorkspaceRecorder(env)
    token = "ghp_" + "A1b2C3d4" * 5
    assert recorder.do("make_dir", path="notes").result == "performed"
    assert recorder.do("write", path="notes/plan.txt", text=f"call at nine, key {token}").result == "performed"
    assert recorder.do("move", path="notes/plan.txt", to="notes/today.txt").result == "performed"
    with pytest.raises(ValueError):
        recorder.do("write", path="../outside.txt", text="no")
    rec = recorder.stop("File today's plan under notes", "organize")
    assert [(s["op"], s["args"]) for s in rec["steps"]] == [
        ("make_dir", {"path": "notes"}), ("write_file", {"path": "notes/plan.txt"}),
        ("move_path", {"path": "notes/plan.txt", "to": "notes/today.txt"})]
    assert rec["steps"][1]["value"] == {"param": "plan_txt"} and token not in json.dumps(rec)
    assert rec["parameters"]["plan_txt"].startswith("call at nine, key [redacted:")
    assert rec["steps"][2]["expect"] == [{"p": "file_absent", "path": "notes/plan.txt"},
                                         {"p": "file_exists", "path": "notes/today.txt"}]
    assert {"p": "file_exists", "path": "notes/today.txt"} in rec["goal"]
    assert {"p": "file_exists", "path": "notes"} in rec["goal"]
    assert not [p for p in rec["goal"] if p.get("path") == "notes/plan.txt" and p["p"] != "file_absent"]
    assert [s["verb"] for s in rec["steps"]] == ["organize", "edit", "organize"]
    demonstration.validate(rec)
    assert percept.Percept.from_json(rec["final"]).facts["files"].keys() == {"notes", "notes/today.txt"}
