"""The Cua organ (NERVOUS SPEC section 9.8; tech-research section 2): a Cua computer reached over MCP's Streamable HTTP
transport on loopback only, the pin checked on the wire, tools checked by their declared arguments, the tree turned
into a desktop percept, element and pointer operations, Cua's effect ladder, and the vision level's capture shape.

Every exchange here is with a loopback fake that serves the recorded exchanges in
tests/nervous/fixtures/organs/cua/computer.json (shapes from tech-research section 2 and the MCP 2025-06-18 framing).
No live Cua computer was reached: the organ is verified against these fixtures only."""
from __future__ import annotations

import base64
import copy
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import threading

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import levels
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import Operation, Target, vision
from neuroscifi.nervous.organs import cua

FIXTURE = json.loads((Path(__file__).parent / "fixtures" / "organs" / "cua" / "computer.json").read_text())


class Computer:
    """A loopback fake of a Cua computer's MCP endpoint, replaying the recorded exchanges: tools/call changes the
    window state by the fixture's transitions and answers with its effects. Every request is logged."""

    def __init__(self, fixture=None, *, sse=False):
        self.fx = copy.deepcopy(fixture or FIXTURE)
        self.state, self.sse, self.log, self.headers, self.deletes = self.fx["start"], sse, [], [], 0
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_DELETE(self):
                fake.deletes += 1
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                fake.headers.append(dict(self.headers))
                fake.log.append((body.get("method"), body.get("params")))
                if "id" not in body:
                    self.send_response(202)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                answer = {"jsonrpc": "2.0", "id": body["id"], "result": fake.answer(body["method"], body["params"])}
                if fake.sse:
                    data = f"event: message\ndata: {json.dumps(answer)}\n\n".encode()
                    kind = "text/event-stream"
                else:
                    data, kind = json.dumps(answer).encode(), "application/json"
                self.send_response(200)
                self.send_header("Content-Type", kind)
                if body["method"] == "initialize":
                    self.send_header("Mcp-Session-Id", "session-1")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}/mcp"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def answer(self, method, params):
        if method == "initialize":
            return self.fx["initialize"]
        if method == "tools/list":
            return {"tools": self.fx["tools"]}
        assert method == "tools/call", method
        name, args = params["name"], params["arguments"]
        if name == "get_window_state":
            return {"content": [{"type": "image", "data": self.fx["screenshot"], "mimeType": "image/png"}],
                    "structuredContent": self.fx["states"][self.state]}
        key = f"{name}:{args['element_token']}" if "element_token" in args else \
            f"{name}:@{args['x']},{args['y']}" if "x" in args else name
        self.state = self.fx["transitions"].get(key, self.state)
        effects = self.fx["effects"]
        effect = effects.get(key) or (effects.get(name + "@") if "x" in args and name == "click" else None) \
            or effects[name]
        return {"content": [{"type": "text", "text": effect["effect"]}], "structuredContent": effect}

    def calls(self, name=None):
        return [p for m, p in self.log if m == "tools/call" and (name is None or p["name"] == name)]

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.fixture
def computer():
    made = []

    def make(fixture=None, **kw):
        c = Computer(fixture, **kw)
        made.append(c)
        return c
    yield make
    for c in made:
        c.close()


def env_of(url, application="Settings", **detail):
    return Environment("desktop", "desktop:ng_cua", "home", "ng_cua", None,
                       {"application": application, "cua": url, "live_session": 1} | detail)


def it(obj="", verb="edit", i=0, **params):
    return Intention(i, verb, obj, params)


def by_name(p, name):
    found = [e for e in p.entities if e.name == name]
    assert len(found) == 1, [(e.role, e.name) for e in p.entities]
    return found[0]


def test_registered_and_static_contract():
    assert "organs.cua" in levels.PROVIDER_MODULES
    assert cua.CuaStructure in levels.providers() and cua.CuaInput in levels.providers()
    for factory in cua.PROVIDERS:
        check_factory(factory)
        assert factory.environments == ("desktop",)
    assert cua.PIN == "0.73.1" and cua.EXTRA == "nervous-cua"
    assert cua.installed_driver() is None or isinstance(cua.installed_driver(), str)


@pytest.mark.parametrize("url", ["http://10.0.0.5:8000/mcp", "https://127.0.0.1:8000/mcp", "http://127.0.0.1/mcp",
                                 "http://me@127.0.0.1:8000/mcp", "http://example.org:80/", "file:///tmp/x",
                                 "http://127.0.0.1:8000/mcp?x=1"])
def test_only_loopback_endpoints(url):
    assert not cua.loopback_url(url)
    for factory in cua.PROVIDERS:
        assert factory(context=None).available(env_of(url)) == cua.NOT_LOOPBACK
    with pytest.raises(cua.CuaError):
        cua.HttpTransport(url)


def test_available_names_each_missing_piece(computer):
    plain = Environment("desktop", "desktop:ng_a", "home", "ng_a", None, {"application": "Settings"})
    assert cua.CuaStructure().available(plain) == cua.NOT_CUA                 # an AT-SPI desktop, not a Cua one
    web = Environment("web", "web:ng_a", "home", "ng_a", None, {"cua": "http://127.0.0.1:1/"})
    assert cua.CuaStructure().available(web) == cua.NOT_SERVED
    c = computer()
    assert cua.CuaStructure().available(env_of(c.url, application="")) == cua.NO_APPLICATION
    closed = Computer()
    url = closed.url
    closed.close()
    assert cua.CuaStructure().available(env_of(url)) == cua.NO_COMPUTER.format(url=url)
    old = copy.deepcopy(FIXTURE)
    old["initialize"]["serverInfo"]["version"] = "0.48.0"
    c = computer(old)
    assert cua.CuaStructure().available(env_of(c.url)) == cua.VERSION_MISMATCH.format(url=c.url, version="0.48.0",
                                                                                      pin=cua.PIN)
    other = copy.deepcopy(FIXTURE)
    other["initialize"]["serverInfo"] = {"name": "some-mcp", "version": "1"}
    c = computer(other)
    assert "is not a Cua Driver" in cua.CuaStructure().available(env_of(c.url))
    keyless = copy.deepcopy(FIXTURE)
    keyless["tools"] = [t for t in keyless["tools"] if t["name"] != "press_key"]
    c = computer(keyless)
    assert cua.CuaStructure().available(env_of(c.url)) is None                # structure needs no keys
    assert cua.CuaInput().available(env_of(c.url)) == cua.MISSING_TOOLS.format(url=c.url, tools="press_key")
    unsupported = copy.deepcopy(FIXTURE)
    unsupported["initialize"]["protocolVersion"] = "1999-01-01"
    c = computer(unsupported)
    assert "unsupported MCP protocol version" in cua.CuaInput().available(env_of(c.url))


def test_structure_meets_the_provider_contract_and_acts_by_element_token(computer):
    c = computer()
    env = env_of(c.url)
    seen = check_provider(cua.CuaStructure(context={"secret": {"pw": "hunter2"}.get}), env, ground_cases=[
        (it("Dark mode", "select"), "toggle", None, None),
        (it("Display name", "edit", name="Grace"), "enter_text", None, {"param": "name"}),
        (it("Settings", "discover"), "read", None, None),
    ])
    assert seen["available"] is None
    p = seen["percept"]
    assert p.env_kind == "desktop" and p.facts == {"application": "Settings", "window": "Settings"}
    dark = by_name(p, "Dark mode")
    assert dark.role == "check_box" and dark.box == (40, 80, 160, 24) and "checked" not in dark.states
    assert [o.kind for o in seen["operations"]] == ["do_action", "set_text", "read"]
    assert [e.result for e in seen["effects"]] == ["performed"] * 3
    assert seen["effects"][0].facts["effect"] == "confirmed" and seen["effects"][0].facts["verified"] is True
    assert c.calls("click")[0]["arguments"] == {"element_token": "t-dark"}
    assert c.calls("type_text")[0]["arguments"] == {"element_token": "t-name", "text": "Grace"}
    assert c.state == "dark"
    after = cua.CuaStructure().perceive(env)
    assert "checked" in by_name(after, "Dark mode").states                    # the tree read again shows it
    assert {a.h: a.levels for a in p.affordances}[dark.h] == ("input", "structure")


def test_password_value_is_never_read(computer):
    leaky = copy.deepcopy(FIXTURE)
    leaky["states"]["light"]["tree"]["children"][2]["value"] = "hunter2"
    c = computer(leaky)
    p = cua.CuaStructure().perceive(env_of(c.url))
    pw = by_name(p, "Password")
    assert pw.value is None and "secret" in pw.states
    assert "hunter2" not in json.dumps(p.to_json())


def test_effect_ladder_refused_and_unverifiable(computer):
    c = computer()
    env = env_of(c.url)
    organ = cua.CuaStructure()
    p = organ.perceive(env)
    icon = next(e for e in p.entities if e.role == "push_button" and e.name is None)
    op = organ.ground(it("", "navigate"), "activate", icon.h, None, p)
    effect = organ.perform(op, env, stop=lambda: False)
    assert effect.result == "not_performed" and effect.facts["refused"] == "refused_by_computer"
    assert effect.facts["escalation"] == "foreground" and effect.facts["effect"] == "refused"
    organ.close()
    assert c.deletes == 1                                                      # the MCP session ended
    pointer = cua.CuaInput()
    p = pointer.perceive(env)
    op = pointer.ground(it("Dark mode", "select"), "activate", by_name(p, "Dark mode").h, None, p)
    assert op.kind == "pointer_click" and (op.args["x"], op.args["y"]) == (120, 92)
    effect = pointer.perform(op, env, stop=lambda: False)
    assert effect.result == "performed" and effect.facts["effect"] == "unverifiable"
    assert effect.facts["verified"] is False and c.state == "dark"
    pointer.close()


def test_input_keys_typing_and_scope(computer):
    c = computer()
    env = env_of(c.url)
    organ = cua.CuaInput(context={"secret": {"pw": "hunter2"}.get})
    p = organ.perceive(env)
    chord = organ.ground(it("", "edit"), "press_key", None, {"key": "Control+Enter"}, p)
    one = organ.ground(it("", "edit"), "press_key", None, {"key": "Tab"}, p)
    typed = organ.ground(it("Password", "edit"), "enter_text", by_name(p, "Password").h, {"secret": "pw"}, p)
    for op in (chord, one, typed):
        assert organ.perform(op, env, stop=lambda: False).result == "performed"
    assert c.calls("hotkey")[0]["arguments"] == {"keys": ["ctrl", "enter"]}
    assert c.calls("press_key")[0]["arguments"] == {"key": "tab"}
    assert c.calls("click")[-1]["arguments"] == {"x": 190, "y": 174}          # focus the field at its centre
    assert c.calls("type_text")[0]["arguments"] == {"text": "hunter2"}
    assert typed.value_source == "secret" and "hunter2" not in json.dumps(typed.args)
    assert organ.ground(it("", "edit"), "press_key", None, {"key": "Enter+Control"}, p) is None
    assert organ.ground(it("x"), "activate", None, None, p) is None             # a pointer needs a place
    elsewhere = Operation("pointer_click", "input", "edit", "activate", 0, (Target("application", "Terminal"),),
                          {"x": 1, "y": 1})
    assert organ.perform(elsewhere, env, stop=lambda: False).facts == {"refused": "out_of_scope"}
    located = Operation("pointer_click", "input", "edit", "activate", 0, (Target("application", "Settings"),),
                        {"x": 120, "y": 92, "located_by": "vision"})
    assert organ.perform(located, env, stop=lambda: False).result == "performed" and c.state == "dark"
    stopped = organ.perform(located, env, stop=lambda: True)
    assert stopped.result == "not_performed"
    organ.close()


def test_a_driver_whose_arguments_changed_is_not_called(computer):
    changed = copy.deepcopy(FIXTURE)
    for tool in changed["tools"]:
        if tool["name"] == "type_text":
            tool["inputSchema"]["properties"] = {"text": {}}                    # no element_token any more
    c = computer(changed)
    organ = cua.CuaStructure()
    env = env_of(c.url)
    p = organ.perceive(env)
    assert organ.ground(it("Display name", "edit", name="x"), "enter_text", None, {"param": "name"}, p) is None
    assert organ.ground(it("Dark mode", "select"), "toggle", None, None, p) is not None
    organ.close()


def test_event_stream_answers_and_session_header(computer):
    c = computer(sse=True)
    organ = cua.CuaStructure()
    p = organ.perceive(env_of(c.url))
    assert by_name(p, "Save").role == "push_button"
    after_init = [h for h in c.headers[1:]]
    assert after_init and all(h.get("Mcp-Session-Id") == "session-1" for h in after_init)
    assert all(h.get("MCP-Protocol-Version") == "2025-06-18" for h in c.headers[2:])
    assert c.headers[0].get("Accept") == "application/json, text/event-stream"
    organ.close()


def test_bearer_token_from_the_grants_secret(computer):
    c = computer()
    env = env_of(c.url, cua_secret="cua_token")
    organ = cua.CuaStructure(context={"secret": {"cua_token": "s3cr3t"}.get})
    assert organ.available(env) is None
    assert all(h.get("Authorization") == "Bearer s3cr3t" for h in c.headers)
    organ.close()


def test_capture_gives_the_vision_levels_shape(computer):
    c = computer()
    shot = cua.capture(env_of(c.url))
    assert shot["png"] == base64.b64decode(FIXTURE["screenshot"])
    assert vision.png_size(shot["png"]) == (64, 48)
    assert shot["facts"] == {"application": "Settings", "window": "Settings"}
    gone = Computer()
    url = gone.url
    gone.close()
    with pytest.raises(LookupError):
        cua.capture(env_of(url))
