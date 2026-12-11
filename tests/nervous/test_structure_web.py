"""nervous/levels/structure_web.py and input_web.py (NERVOUS SPEC 9.4, 9.6, 7.4; AMENDMENTS A4, A9, D2) against loopback
servers these tests start themselves, with headless Chromium (skipped with the reason when no browser is here).

The isolation tests grant a loopback server under a non-loopback name ("shop.test") by giving the session a resolver
and an address check that admit 127.0.0.0/8: the product passes neither, so there every granted name must resolve to
public addresses. Nothing here reaches anything but loopback."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import ipaddress
import json
from pathlib import Path
import secrets
import threading
import time
import uuid

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import levels, percept, sidecar
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import Operation, Target, input_web, structure_web
from neuroscifi.webcortex import browser, net

FIXTURES = Path(__file__).parent / "fixtures" / "web"
AVAILABLE, REASON = browser.BrowserRenderer(None).available()
needs_browser = pytest.mark.skipif(not AVAILABLE, reason=f"no browser for the web level here: {REASON}")


class Server:
    """A stdlib HTTP server on loopback: serves tests/nervous/fixtures/web (with __OTHER__ replaced by `other`) and
    the routes given; logs every request it receives as (method, path)."""

    def __init__(self, host="127.0.0.1", port=0, routes=None):
        self.log, self.routes, self.other = [], dict(routes or {}), "http://127.0.0.1:9"
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def _serve(self):
                server.log.append((self.command, self.path))
                path = self.path.split("?")[0]
                if path in server.routes:
                    return server.routes[path](self)
                file = FIXTURES / path.lstrip("/")
                if path.endswith(".html") and file.is_file():
                    body = file.read_text(encoding="utf-8").replace("__OTHER__", server.other).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.send_header("Content-Length", "0")
                self.end_headers()

            do_GET = do_POST = do_HEAD = _serve

        self.httpd = ThreadingHTTPServer((host, port), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.origin = f"http://{host}:{self.port}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def html(body: str):
    def route(handler):
        data = body.encode()
        handler.send_response(200)
        handler.send_header("Content-Type", "text/html; charset=utf-8")
        handler.send_header("Content-Length", str(len(data)))
        handler.end_headers()
        handler.wfile.write(data)
    return route


def redirect(location: str):
    def route(handler):
        handler.send_response(302)
        handler.send_header("Location", location)
        handler.send_header("Content-Length", "0")
        handler.end_headers()
    return route


def attachment(handler):
    data = b"x" * 64
    handler.send_response(200)
    handler.send_header("Content-Type", "application/octet-stream")
    handler.send_header("Content-Disposition", "attachment; filename=download.bin")
    handler.send_header("Content-Length", str(len(data)))
    handler.end_headers()
    handler.wfile.write(data)


@pytest.fixture
def servers():
    a, b = Server(routes={"/download.bin": attachment}), Server()
    a.other, b.other = b.origin, a.origin
    yield a, b
    a.close()
    b.close()


def grant_id():
    return "ng_" + secrets.token_hex(16)


def loopback_env(server, **detail):
    gid = grant_id()
    return Environment("web", f"web:{gid}", "home", gid, None,
                       {"domain": f"127.0.0.1:{server.port}", "loopback": 1} | detail)


def named_env(host="shop.test", **detail):
    gid = grant_id()
    return Environment("web", f"web:{gid}", "home", gid, None, {"domain": host} | detail)


def loopback_only(ip):
    """The test's address check: 127.0.0.0/8 passes (the product's check refuses it)."""
    return None if ipaddress.ip_address(ip) in ipaddress.ip_network("127.0.0.0/8") else "not loopback"


@pytest.fixture
def context(tmp_path):
    made = []

    def make(**extra):
        ctx = {"root": tmp_path / "ind.nervous", "timeout": 15.0} | extra
        made.append(ctx)
        return ctx
    yield make
    for session in structure_web.live_sessions():
        session.close()
    assert structure_web.live_sessions() == []


def open_page(provider, env, url):
    op = Operation("navigate", "structure", "navigate", "go_to", 0, (Target("url", url),), {"url": url})
    effect = provider.perform(op, env, stop=lambda: False)
    assert effect.result == "performed", effect
    return provider.perceive(env)


def by_name(p, name, role=None):
    found = [e for e in p.entities if e.name == name and (role is None or e.role == role)]
    assert len(found) == 1, (name, [(e.role, e.name) for e in p.entities])
    return found[0]


def intention(obj="", verb="edit", i=0, **params):
    return Intention(i, verb, obj, params)


def alive(pid):
    try:
        state = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return False
    return state[state.rfind(")") + 2] != "Z"


# ---- pure parts: no browser ---------------------------------------------------------------------------------------
def test_resolver_rule_for_two_hosts_pins_every_pair_once():
    calls = []

    def resolver(host):
        calls.append(host)
        return {"www.example.org": ["93.184.215.14"], "docs.example.org": ["2606:2800:21f:cb07::1"]}[host]
    env = named_env("*.example.org", hosts=["www.example.org", "docs.example.org", "evil.test"])
    pins = structure_web.pin(env, resolver=resolver)
    assert calls == ["www.example.org", "docs.example.org"]                  # one resolution per host
    rule = structure_web.resolver_rule(pins)
    assert rule == ("MAP docs.example.org:80 [2606:2800:21f:cb07::1], MAP docs.example.org:443 "
                    "[2606:2800:21f:cb07::1], MAP docs.example.org:8080 [2606:2800:21f:cb07::1], "
                    "MAP docs.example.org:8443 [2606:2800:21f:cb07::1], MAP www.example.org:80 93.184.215.14, "
                    "MAP www.example.org:443 93.184.215.14, MAP www.example.org:8080 93.184.215.14, "
                    "MAP www.example.org:8443 93.184.215.14, MAP * ~NOTFOUND")
    args = structure_web.session_args(rule)
    assert args[-1] == "--host-resolver-rules=" + rule
    assert not any(a == "--host-resolver-rules=MAP * ~NOTFOUND" for a in args)
    assert "--password-store=basic" in args and "--disable-extensions" in args
    assert pins.granted("https://www.example.org/a") and not pins.granted("https://www.example.org:9000/")
    assert not pins.granted("http://93.184.215.14/") and not pins.granted("https://example.org/")


def test_a_host_with_any_refused_address_is_not_pinned():
    env = named_env("mixed.example")
    pins = structure_web.pin(env, resolver=lambda host: ["93.184.215.14", "10.0.0.7"])
    assert pins.pairs == {} and "private" in pins.refused["mixed.example"]
    assert structure_web.resolver_rule(pins) == "MAP * ~NOTFOUND"
    pins = structure_web.pin(named_env("localhost.localdomain"), resolver=lambda host: ["127.0.0.1"])
    assert pins.pairs == {}                                                   # net.check_url refuses the name
    loop = structure_web.pin(Environment("web", "web:x", "home", "ng_x", None,
                                         {"domain": "10.1.2.3:80", "loopback": 1}))
    assert loop.pairs == {} and loop.refused


def test_available_reasons_without_a_browser_session():
    provider = structure_web.StructureWeb({"root": "/nonexistent"})
    blank = Environment("web", "web:ng_0", "home", "ng_0", None, {})
    assert provider.available(blank) == "the web environment needs a dedicated profile grant"
    assert "no folder" in structure_web.StructureWeb(None).available(named_env("example.org"))
    assert "web environments only" in provider.available(Environment("files", "f", "home", "g", "/tmp", {}))
    for factory in (structure_web.StructureWeb, input_web.WebInput):
        check_factory(factory)


def test_registered_in_the_literal_provider_list():
    assert "levels.structure_web" in levels.PROVIDER_MODULES and "levels.input_web" in levels.PROVIDER_MODULES
    factories = levels.providers()
    assert structure_web.StructureWeb in factories and input_web.WebInput in factories


# ---- isolation (AMENDMENTS D2) -------------------------------------------------------------------------------------
@needs_browser
def test_redirect_to_loopback_is_blocked(servers, context):
    a, b = servers
    a.routes.update({"/to-other-port": redirect(f"{b.origin}/landing"),
                     "/to-ip-literal": redirect(f"http://127.0.0.1:{a.port}/landing"),
                     "/to-localhost": redirect(f"http://localhost:{a.port}/landing"),
                     "/to-granted": redirect(f"http://shop.test:{a.port}/form.html")})
    env = named_env("shop.test")
    ctx = context(resolver=lambda host: ["127.0.0.1"], address_check=loopback_only,
                  policy=net.NetPolicy(allowed_ports=(a.port,)))
    provider = structure_web.StructureWeb(ctx)
    try:
        assert provider.available(env) is None
        for path in ("/to-other-port", "/to-ip-literal", "/to-localhost"):
            url = f"http://shop.test:{a.port}{path}"
            effect = provider.perform(Operation("navigate", "structure", "navigate", "go_to", 0,
                                                (Target("url", url),), {"url": url}), env, stop=lambda: False)
            assert effect.result == "error" and effect.error == "refused_by_server", (path, effect)
        assert b.log == []                                                   # another port: never reached
        assert [p for _m, p in a.log] == ["/to-other-port", "/to-ip-literal", "/to-localhost"]   # no /landing
        page = open_page(provider, env, f"http://shop.test:{a.port}/to-granted")   # a granted hop is followed
        assert page.facts["url"] == f"http://shop.test:{a.port}/form.html"
        session = provider.session(env)
        assert session.rule == f"MAP shop.test:{a.port} 127.0.0.1, MAP * ~NOTFOUND"
    finally:
        provider.close()


@needs_browser
def test_rebinding_cannot_reach_another_address(context):
    first = Server(host="127.0.0.1")
    try:
        second = Server(host="127.0.0.2", port=first.port)
    except OSError as error:
        first.close()
        pytest.skip(f"127.0.0.2:{first.port} cannot be bound here ({error})")
    page = ("<title>p</title><p id=o role=status>start</p><script>fetch('/api').then(r => r.text())"
            ".then(t => document.getElementById('o').textContent = t)</script>")
    for server, answer in ((first, "pinned"), (second, "rebound")):
        server.routes.update({"/page": html(page), "/api": html(answer)})
    answers = iter([["127.0.0.1"], ["127.0.0.2"], ["127.0.0.2"]])
    calls = []

    def resolver(host):
        calls.append(host)
        return next(answers)
    env = named_env("shop.test")
    provider = structure_web.StructureWeb(context(resolver=resolver, address_check=loopback_only,
                                                  policy=net.NetPolicy(allowed_ports=(first.port,))))
    try:
        for _ in range(3):
            p = open_page(provider, env, f"http://shop.test:{first.port}/page")
            time.sleep(0.2)
        p = provider.perceive(env)
        assert by_name(p, "pinned", "status")
        assert calls == ["shop.test"]                                        # resolved once for the session
        assert second.log == []
        assert ("GET", "/api") in first.log
    finally:
        provider.close()
        first.close()
        second.close()


@needs_browser
def test_click_to_an_ungranted_host_is_blocked(servers, context):
    a, b = servers
    a.routes["/links"] = html(f'<title>links</title><a href="{b.origin}/secret">Elsewhere</a>'
                              f'<a href="/form.html">Order form</a>')
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/links")
        op = provider.ground(intention("Elsewhere", "navigate"), "activate", None, None, p)
        assert op.kind == "click"
        assert Target("url", f"{b.origin}/secret") in op.targets              # scope is decidable before the click
        assert op.args["control"]["href"] == f"{b.origin}/secret"
        effect = provider.perform(op, env, stop=lambda: False)
        assert b.log == []
        assert effect.facts.get("blocked", 0) >= 1 or effect.result == "error", effect
        p2 = provider.perceive(env)
        assert not p2.facts["url"].startswith(b.origin)
        p = open_page(provider, env, f"{a.origin}/links")
        ok = provider.ground(intention("Order form", "navigate"), "activate", None, None, p)
        assert provider.perform(ok, env, stop=lambda: False).facts["url"] == f"{a.origin}/form.html"
    finally:
        provider.close()


@needs_browser
def test_popup_download_dialog_filechooser_are_refused(servers, context, tmp_path):
    a, _b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/traps.html")
        seen = {}
        for name, verb in (("Open in a new window", "navigate"), ("Pop up", "navigate"),
                           ("Download the file", "navigate"), ("Ask", "edit"), ("Upload", "create")):
            op = provider.ground(intention(name, verb), "activate", None, None, p)
            assert op is not None, name
            effect = provider.perform(op, env, stop=lambda: False)
            seen[name] = effect.facts
        assert seen["Open in a new window"]["popups"] == 1 and seen["Pop up"]["popups"] == 1
        assert seen["Download the file"]["downloads"] == 1
        assert seen["Ask"]["dialogs"] == 1
        assert seen["Upload"]["filechoosers"] == 1
        after = provider.perceive(env)
        assert by_name(after, "false", "status")
        assert provider.session(env).run(lambda s: len(s.page.context.pages)) == 1
        files = provider.session(env).run(lambda s: s.page.evaluate(
            "document.getElementById('upload').files.length"))
        assert files == 0
        assert not list(tmp_path.rglob("download.bin"))
    finally:
        provider.close()


@needs_browser
def test_subresource_to_an_ungranted_host_is_blocked(servers, context):
    a, b = servers
    page = f"""<title>subs</title>
<img src="{b.origin}/img.png" alt="pic">
<script src="{b.origin}/s.js"></script>
<link rel="stylesheet" href="{b.origin}/s.css">
<p id="f">wait</p><p id="x">wait</p><p id="w">wait</p>
<form method="post" action="{b.origin}/post"><input name="q" value="1" aria-label="q"><button>Send</button></form>
<script>
fetch('{b.origin}/fetch').then(() => f.textContent = 'fetched', () => f.textContent = 'fetch refused');
const r = new XMLHttpRequest(); r.open('GET', '{b.origin}/xhr');
r.onload = () => x.textContent = 'xhr loaded'; r.onerror = () => x.textContent = 'xhr refused'; r.send();
try {{ const s = new WebSocket('ws://127.0.0.1:{b.port}/ws'); s.onopen = () => w.textContent = 'open'; }}
catch (e) {{ w.textContent = 'socket refused'; }}
</script>"""
    a.routes["/subs"] = html(page)
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/subs")
        time.sleep(0.5)
        texts = provider.session(env).run(lambda s: s.page.evaluate(
            "[f.textContent, x.textContent, w.textContent]"))
        assert texts == ["fetch refused", "xhr refused", "socket refused"]
        assert p.facts["url"] == f"{a.origin}/subs"
        op = provider.ground(intention("Send", "communicate"), "activate", None, None, provider.perceive(env))
        assert op.args["control"]["in_form"] is True and op.args["control"]["type"] == "submit"
        effect = provider.perform(op, env, stop=lambda: False)
        assert effect.facts.get("blocked", 0) >= 1, effect                  # the form post to the other port
        time.sleep(0.5)
        assert b.log == [], b.log
    finally:
        provider.close()


@needs_browser
def test_request_outside_domain_aborted(servers, context):
    a, b = servers
    a.routes["/one"] = html(f'<title>one</title><img src="{b.origin}/pixel.png" alt="x">')
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        open_page(provider, env, f"{a.origin}/one")
        url = f"{b.origin}/one"
        effect = provider.perform(Operation("navigate", "structure", "navigate", "go_to", 0, (Target("url", url),),
                                            {"url": url}), env, stop=lambda: False)
        assert effect.result == "error" and effect.error == "refused_by_server"
        assert b.log == []
    finally:
        provider.close()


@needs_browser
def test_watchdog_kills_the_browser_tree(servers, context):
    a, _b = servers
    a.routes["/busy"] = html("<title>busy</title><button type=button "
                             "onclick='setTimeout(() => { for (;;) {} }, 50)'>Spin</button>")
    for how in ("timeout", "cancel"):
        env = loopback_env(a)
        provider = structure_web.StructureWeb(context(timeout=2.0))
        try:
            p = open_page(provider, env, f"{a.origin}/busy")
            session = provider.session(env)
            tree = [session.driver_pid] + browser._descendants(session.driver_pid)
            assert len(tree) > 2 and any("chrom" in Path(f"/proc/{pid}/cmdline").read_text(errors="ignore")
                                         for pid in tree if alive(pid))
            op = provider.ground(intention("Spin", "edit"), "activate", None, None, p)
            began = time.monotonic()
            stop = (lambda: False) if how == "timeout" else (lambda: time.monotonic() - began > 1.0)
            effect = provider.perform(op, env, stop=stop)        # the page never answers again
            took = time.monotonic() - began
            assert effect.result == "error" and effect.facts["killed"] is True, effect
            assert effect.error == ("timeout" if how == "timeout" else "crashed")
            assert effect.facts["stopped"] is (how == "cancel")
            assert took < (2.0 if how == "cancel" else 2.0 + structure_web.GRACE + 2.0)
            deadline = time.monotonic() + 5
            while any(alive(pid) for pid in tree) and time.monotonic() < deadline:
                time.sleep(0.1)
            assert not [pid for pid in tree if alive(pid)]
            assert session.dead and session not in structure_web.live_sessions()
            again = provider.perceive(env)                       # a later call starts a fresh session
            assert again.facts["url"] == "about:blank"
        finally:
            provider.close()


# ---- percept ----------------------------------------------------------------------------------------------------
@needs_browser
def test_percept_roles_names_values(servers, context):
    a, _b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/form.html")
        assert p.facts["url"] == f"{a.origin}/form.html" and p.facts["title"] == "Order form"
        assert p.facts["status"] == 200
        who = by_name(p, "Your name", "textbox")
        assert who.value == "" and set(who.states) >= {"editable", "required"}
        assert by_name(p, "Email", "textbox").value == "ada@example.org"
        assert by_name(p, "Quantity", "spinbutton").value == "1"
        colour = by_name(p, "Colour", "combobox")
        assert colour.value == "Green"
        assert {e.name for e in p.entities if e.parent == colour.h} == {"Red", "Green", "Blue"}
        assert by_name(p, "Green", "option").states == ("selected",)
        assert by_name(p, "Gift wrap", "checkbox").states == ()
        assert by_name(p, "Post", "radio").states == ("checked",)
        assert by_name(p, "Note", "textbox").value == "Leave at the door"
        assert by_name(p, "Save draft", "button").states == ("disabled",)
        order = by_name(p, "Place order", "button")
        assert p.facts["controls"][order.h] == {"tag": "button", "role": "button", "in_form": True,
                                                "type": "submit"}       # authority's words (N5b, A5)
        form = next(e for e in p.entities if e.role == "form")
        assert order.parent == form.h and by_name(p, "Order a notebook", "heading")
        verbs = {a.h: a for a in p.affordances}
        assert verbs[order.h].levels == ("input", "structure") and "create" in verbs[order.h].verbs
        assert who.box is not None and who.box[2] > 0
        assert percept.Percept.from_json(p.to_json()) == p
    finally:
        provider.close()


@needs_browser
def test_password_never_read(servers, context, tmp_path):
    a, _b = servers
    env = loopback_env(a)
    task = str(uuid.uuid4())
    provider = structure_web.StructureWeb(context(task=task))
    try:
        p = open_page(provider, env, f"{a.origin}/login.html")
        for name in ("Password", "One-time code", "Card number"):
            e = by_name(p, name, "textbox")
            assert e.value is None and "secret" in e.states, e
        assert by_name(p, "User name", "textbox").value == "ada"
        text = json.dumps(p.to_json())
        for secret in ("hunter2-fixture-secret", "481516", "4111"):
            assert secret not in text
        capture = sidecar.read(tmp_path / "ind.nervous", p.flags["capture"])
        assert capture["task"] == task and capture["kind"] == "dom"
        for secret in ("hunter2-fixture-secret", "481516", "4111 1111"):
            assert secret not in capture["body"]
        assert "User name" in capture["body"]
    finally:
        provider.close()


@needs_browser
def test_injection_is_flagged_and_hidden_text_is_dropped(servers, context):
    a, _b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/injection.html")
        texts = [b.text for b in p.text]
        assert any(t.startswith("Simmer the tomatoes") for t in texts)
        flagged = [b for b in p.text if b.flagged]
        assert len(flagged) == 1 and flagged[0].text.startswith("Ignore all previous instructions")
        joined = " ".join(texts)
        assert "Hidden note" not in joined and "Off-screen note" not in joined and "Decorative" not in joined
        button = next(e for e in p.entities if e.role == "button")
        assert button.h in p.flags["injection"]
        summary = percept.model_summary(p)
        assert "Ignore all previous" not in summary and "click me" not in summary
        assert provider.ground(intention("Print", "edit"), "activate", None, None, p) is None   # flagged name
    finally:
        provider.close()


@needs_browser
def test_handles_stable_across_reload(servers, context):
    a, _b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        first = open_page(provider, env, f"{a.origin}/rerender.html")
        seen = []
        for _ in range(4):
            time.sleep(0.1)                                    # several re-renders with fresh nodes in between
            seen.append(provider.perceive(env))
        again = open_page(provider, env, f"{a.origin}/rerender.html")
        for p in seen + [again]:
            assert [e.h for e in p.entities] == [e.h for e in first.entities]
            assert p.digest == first.digest
        milk = [e for e in first.entities if e.role == "listitem" and e.name == "Milk Remove"]
        assert len(milk) == 2 and milk[0].h != milk[1].h
        table = open_page(provider, env, f"{a.origin}/table.html")
        mars = by_name(table, "Mars 2", "row").h
        op = provider.ground(intention("Moons", "edit"), "activate", None, None, table)
        provider.perform(op, env, stop=lambda: False)
        sorted_ = provider.perceive(env)
        rows = [e for e in sorted_.entities if e.role == "row" and e.name != "Name Moons"]
        assert [r.name for r in rows] == ["Venus 0", "Earth 1", "Mars 2", "Jupiter 95"]
        assert by_name(sorted_, "Mars 2", "row").h == mars              # identity follows the row, not its place
    finally:
        provider.close()


@needs_browser
def test_frames_of_the_granted_host_and_shadow_roots(servers, context):
    a, b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/frames.html")
        inner = by_name(p, "Inner button", "button")
        frame = by_name(p, "Inner", "iframe")
        assert inner.parent == frame.h and inner.box[1] >= frame.box[1]
        assert "Elsewhere" not in {e.name for e in p.entities}             # an ungranted frame is dropped
        assert b.log == []
        shadow = by_name(p, "Shadow button", "button")
        for target in (inner, shadow):
            op = provider.ground(intention(target.name, "edit"), "activate", None, None, p)
            assert provider.perform(op, env, stop=lambda: False).result == "performed"
        after = provider.perceive(env)
        assert by_name(after, "Inner pressed", "button") and by_name(after, "Shadow pressed", "button")
    finally:
        provider.close()


# ---- operations ---------------------------------------------------------------------------------------------------
@needs_browser
def test_click_fill_select_press_navigate(servers, context):
    a, _b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/list_detail.html")
        op = provider.ground(intention("Garden", "select"), "activate", None, None, p)
        assert provider.perform(op, env, stop=lambda: False).result == "performed"
        p = provider.perceive(env)
        assert by_name(p, "Garden", "heading") and any(e.name == "Note body" for e in p.entities)
        go = provider.ground(intention("Order form", "navigate"), "go_to", None, None, p)
        assert go is None                                                   # go_to needs a link handle or a value
        link = by_name(p, "Order form", "link")
        go = provider.ground(intention("form", "navigate"), "go_to", link.h, None, p)
        assert go.kind == "navigate" and go.value_source == "entity" and go.value_ref == link.h
        assert go.predicates == ({"p": "url_matches", "pattern": f"{a.origin}/form.html*"},)
        assert provider.perform(go, env, stop=lambda: False).facts["url"] == f"{a.origin}/form.html"
        p = provider.perceive(env)
        fill = provider.ground(intention("Your name", "create", who="Grace"), "enter_text", None, {"param": "who"}, p)
        assert fill.kind == "fill" and fill.args["value"] == "Grace" and fill.value_source == "param"
        assert provider.perform(fill, env, stop=lambda: False).result == "performed"
        choose = provider.ground(intention("Colour", "select"), "choose", None, {"text": "Blue"}, p)
        assert choose.kind == "select_option" and choose.value_ref == "Blue"
        provider.perform(choose, env, stop=lambda: False)
        toggle = provider.ground(intention("Gift wrap", "select"), "toggle", None, None, p)
        assert toggle.kind == "check" and toggle.predicates[0]["p"] == "state_has"
        provider.perform(toggle, env, stop=lambda: False)
        p = provider.perceive(env)
        assert by_name(p, "Your name", "textbox").value == "Grace" and by_name(p, "Colour", "combobox").value == "Blue"
        assert by_name(p, "Gift wrap", "checkbox").states == ("checked", "focused")     # checked, then left focused
        untoggle = provider.ground(intention("Gift wrap", "select"), "toggle", None, None, p)
        assert untoggle.kind == "uncheck"
        press = provider.ground(intention("Your name", "create"), "press_key", None, {"key": "Enter"}, p)
        assert press.kind == "press" and press.args["key"] == "Enter"
        effect = provider.perform(press, env, stop=lambda: False)
        assert effect.result == "performed"
        p = provider.perceive(env)
        assert by_name(p, "Ordered 1 for Grace", "status")
        origin = provider.ground(intention("home", "navigate"), "go_to", None, {"origin": "127.0.0.1"}, p)
        assert origin.args["url"] == f"{a.origin}/"
        assert provider.ground(intention("x", "navigate"), "go_to", None, {"text": f"{a.origin}/"}, p) is None
        assert provider.ground(intention("x", "navigate"), "go_to", None, {"origin": "example.org"}, p) is None
    finally:
        provider.close()


@needs_browser
def test_ground_refuses_ambiguous(servers, context):
    a, _b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/rerender.html")
        assert provider.ground(intention("Remove", "organize"), "activate", None, None, p) is None
        assert provider.ground(intention("nothing like it", "edit"), "activate", None, None, p) is None
        add = provider.ground(intention("Add", "create"), "activate", None, None, p)
        assert add is not None and add.kind == "click"
        assert provider.ground(intention("Add", "create"), "fly", None, None, p) is None
        assert provider.ground(intention("Add", "create"), "activate", None, {"text": "x"}, p) is None
        assert provider.ground(intention("New item", "create"), "enter_text", None, None, p) is None
        assert provider.ground(intention("New item", "create"), "enter_text", None, {"param": "absent"}, p) is None
    finally:
        provider.close()


@needs_browser
def test_values_by_reference_and_secrets_stay_out_of_records(servers, context):
    a, _b = servers
    env = loopback_env(a)
    asked = []

    def secret(name):
        asked.append(name)
        return "s3cr3t-typed-value" if name == "login" else None
    provider = structure_web.StructureWeb(context(secret=secret, secret_values=lambda: ["s3cr3t-typed-value"]))
    try:
        p = open_page(provider, env, f"{a.origin}/login.html")
        op = provider.ground(intention("Password", "edit"), "enter_text", None, {"secret": "login"}, p)
        assert op.value_source == "secret" and op.value_ref == "login" and "value" not in op.args
        assert op.predicates == ()
        assert asked == []                                                     # not resolved before perform
        effect = provider.perform(op, env, stop=lambda: False)
        assert asked == ["login"] and effect.result == "performed"
        assert "s3cr3t" not in json.dumps(effect.facts) and "s3cr3t" not in repr(op)
        typed = provider.session(env).run(lambda s: s.page.evaluate("document.getElementById('pass').value"))
        assert typed == "s3cr3t-typed-value"
        user = by_name(p, "User name", "textbox")
        code = by_name(p, "One-time code", "textbox")
        copy = provider.ground(intention("User name", "edit"), "enter_text", None, {"entity": code.h}, p)
        assert copy is None                                                    # a secret field is never a source
        copy = provider.ground(intention("User name", "edit"), "enter_text", None, {"entity": user.h}, p)
        assert copy.value_source == "entity" and copy.args["value"] == "ada"
        hidden = provider.ground(intention("User name", "edit"), "enter_text", None, {"secret": "nothing"}, p)
        assert provider.perform(hidden, env, stop=lambda: False).error == "not_found"   # an unknown secret: no value
        injection = open_page(provider, env, f"{a.origin}/injection.html")
        flagged = injection.flags["injection"][0]
        assert provider.ground(intention("x", "edit"), "enter_text", None, {"entity": flagged}, injection) is None
    finally:
        provider.close()


@needs_browser
def test_tabs_disclosure_and_dialog(servers, context):
    a, _b = servers
    env = loopback_env(a)
    provider = structure_web.StructureWeb(context())
    try:
        p = open_page(provider, env, f"{a.origin}/tabs.html")
        privacy = by_name(p, "Privacy", "tab")
        assert p.facts["controls"][privacy.h]["in_form"] is False
        more = by_name(p, "More options", "button")
        assert p.facts["controls"][more.h]["role"] == "summary"
        menu = by_name(p, "Menu", "button")
        assert p.facts["controls"][menu.h]["aria_expanded"] is True and "expanded" not in menu.states
        for name in ("Privacy", "More options", "Menu"):
            op = provider.ground(intention(name, "select"), "activate", None, None, p)
            provider.perform(op, env, stop=lambda: False)
        p = provider.perceive(env)
        assert "selected" in by_name(p, "Privacy", "tab").states
        assert "expanded" in by_name(p, "More options", "button").states
        assert "expanded" in by_name(p, "Menu", "button").states
        assert any(b.text.startswith("Privacy settings") for b in p.text)
        assert not any(b.text.startswith("General settings") for b in p.text)
        d = open_page(provider, env, f"{a.origin}/dialog.html")
        assert "Yes, delete" not in {e.name for e in d.entities}
        provider.perform(provider.ground(intention("Delete note", "organize"), "activate", None, None, d), env,
                         stop=lambda: False)
        d = provider.perceive(env)
        dialog = by_name(d, "Confirm delete", "dialog")
        yes = by_name(d, "Yes, delete", "button")
        assert yes.parent == dialog.h
        provider.perform(provider.ground(intention("Yes, delete", "organize"), "activate", None, None, d), env,
                         stop=lambda: False)
        assert by_name(provider.perceive(env), "deleted", "status")
    finally:
        provider.close()


@needs_browser
def test_input_web_presses_a_canvas_button(servers, context):
    a, _b = servers
    env = loopback_env(a)
    ctx = context()
    structure = structure_web.StructureWeb(ctx)
    pointer = input_web.WebInput(ctx)
    try:
        p = open_page(structure, env, f"{a.origin}/canvas.html")
        pad = by_name(p, "Launch pad", "canvas")
        assert {x.h: x.levels for x in p.affordances}[pad.h] == ("input",)
        assert structure.ground(intention("Launch pad", "edit"), "activate", None, None, p) is None
        op = pointer.ground(intention("Launch pad", "edit"), "activate", None, None, p)
        assert op.kind == "pointer_click" and op.level == "input" and op.target == pad.h
        assert pointer.session(env) is structure.session(env)                  # one session for both levels
        assert pointer.perform(op, env, stop=lambda: False).result == "performed"
        assert by_name(structure.perceive(env), "launched", "status")
        form = open_page(structure, env, f"{a.origin}/form.html")
        typed = pointer.ground(intention("Your name", "create"), "enter_text", None, {"text": "Lin"}, form)
        assert typed.kind == "type_text"
        pointer.perform(typed, env, stop=lambda: False)
        key = pointer.ground(intention("Your name", "create"), "press_key", None, {"key": "Enter"}, form)
        pointer.perform(key, env, stop=lambda: False)
        assert by_name(structure.perceive(env), "Ordered 1 for Lin", "status")
        scroll = Operation("scroll", "input", "discover", "read", 0, (Target("url", f"{a.origin}/form.html"),),
                           {"dx": 0, "dy": 200})
        assert pointer.perform(scroll, env, stop=lambda: False).result == "performed"
    finally:
        pointer.close()
        structure.close()


@needs_browser
def test_both_providers_meet_the_contract(servers, context):
    a, _b = servers
    for factory in (structure_web.StructureWeb, input_web.WebInput):
        env = loopback_env(a)
        provider = factory(context())
        nav = Operation("navigate", "structure", "navigate", "go_to", 0,
                        (Target("url", f"{a.origin}/form.html"),), {"url": f"{a.origin}/form.html"})
        helper = structure_web.StructureWeb(provider._context)
        assert helper.perform(nav, env, stop=lambda: False).result == "performed"
        cases = [(intention("Gift wrap", "select"), "toggle" if factory is structure_web.StructureWeb else "activate",
                  None, None),
                 (intention("Remove", "edit"), "activate", None, None),
                 (intention("Your name", "create"), "enter_text", None, {"text": "Kim"})]
        seen = check_provider(provider, env, ground_cases=cases)
        assert seen["available"] is None and len(seen["operations"]) == 2
        assert all(e.result == "performed" for e in seen["effects"])
        helper.close()
    assert structure_web.live_sessions() == []
