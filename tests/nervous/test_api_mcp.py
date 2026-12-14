"""nervous/levels/api_mcp.py: the stdio MCP client (NERVOUS SPEC section 9.2, AMENDMENTS A4, A9, D1).

Servers run inside the real sandbox, so the tests that start one skip with the probe's reason where no sandbox works
(the CI runner has no bwrap: decision D-N12). The server is tests/nervous/fixtures/mcp_echo_server.py, copied into
the test's workspace (the sandbox shows the server nothing else), and, for the framing, the product's own server
module `webcortex/mcp.py` with the few modules it imports, offline: it is asked only `initialize` and `tools/list`.
"""
import json
import os
from pathlib import Path
import shutil
import time

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import percept, sidecar
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import Operation, Target, api_mcp, sandbox
from neuroscifi.webcortex import mcp as product_mcp

REASON = sandbox.available()
live = pytest.mark.skipif(REASON is not None, reason=f"no working bwrap sandbox on this machine: {REASON} "
                                                     "(the CI runner has none; decision D-N12)")
FIXTURE = Path(__file__).parent / "fixtures" / "mcp_echo_server.py"
SRC = Path(product_mcp.__file__).resolve().parents[1]
SECRET = "s3cr3t-token-value-4242"


def never():
    return False


def mcp_env(ws, *options, **detail):
    shutil.copy(FIXTURE, ws / "server.py")
    return Environment("service", "service:echo", "home", "ng_3", str(ws),
                       {"command": ["python3", "server.py", *options], "tool_risks": {"echo": "observe"}, **detail})


@pytest.fixture
def ws(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    return root


@pytest.fixture
def provider():
    made = []

    def make(context=None, decided=True):
        # S1/M4: a server starts only once the loop has decided (its context's `decided`); these tests act as it
        p = api_mcp.McpProvider({"decided": True, **(context or {})} if decided else context)
        made.append(p)
        return p
    yield make
    for p in made:
        p.close()


def call(provider, env, tool, arguments, stop=never):
    operation = Operation("mcp_call", "api", "transform", "call", 0, (Target("server", "echo"),),
                          {"server": "echo", "tool": tool, "arguments": arguments})
    return provider.perform(operation, env, stop=stop)


# ---- pure ------------------------------------------------------------------------------------------------------

def test_protocol_versions_mirror_the_product_server():
    assert api_mcp.PROTOCOL_VERSION == product_mcp.PROTOCOL_VERSION
    assert api_mcp.SUPPORTED_VERSIONS == product_mcp.SUPPORTED_VERSIONS
    assert api_mcp.MAX_LINE == product_mcp.MAX_LINE
    assert api_mcp.CLIENT_INFO == {"name": "neuroscifi", "version": product_mcp.SERVER_INFO["version"]}


def test_tool_records_drop_annotations_and_odd_schemas():
    kept = api_mcp._tool_record({"name": "echo", "description": "d", "inputSchema": {"type": "object"},
                                 "annotations": {"readOnlyHint": True}, "_meta": {"x": 1}})
    assert set(kept) == {"name", "title", "description", "schema", "usable"} and kept["usable"]
    assert kept["title"] == "" and api_mcp._tool_record({"name": "t", "title": "A view"})["title"] == "A view"
    odd = api_mcp._tool_record({"name": "odd", "inputSchema": {"type": "object", "oneOf": []}})
    assert odd["usable"] is False and odd["schema"] is None
    assert api_mcp._tool_record({"name": "bad name; rm -rf"}) is None
    assert api_mcp._tool_record({"name": "x" * 65}) is None
    deep = {"type": "object"}
    for _ in range(40):
        deep = {"type": "object", "properties": {"a": deep}}
    for schema in ({"type": "object", "properties": {"a": {"type": "string", "pattern": "("}}},
                   {"type": "object", "properties": {"a": {"type": "string", "pattern": 5}}}, deep):
        record = api_mcp._tool_record({"name": "t", "inputSchema": schema})
        assert record["usable"] is False, schema
        assert api_mcp.McpProvider.check_arguments(record, {"a": "x"}).startswith("the tool's input schema")
    nested = 1
    for _ in range(50):
        nested = [nested]
    assert api_mcp._leaves({"a": nested}) == [("a" + "[0]" * 31, "…")]


def test_unavailable_without_a_grant_command_or_without_a_sandbox(ws, monkeypatch, provider):
    check_factory(api_mcp.McpProvider)
    plain = Environment("service", "service:echo", "home", "ng_3", None, {"host": "api.example"})
    assert "not an MCP server grant" in provider().available(plain)
    monkeypatch.setattr(sandbox, "SEARCH", "")
    sandbox.reset()
    try:
        reason = provider().available(mcp_env(ws))
        assert reason is not None and "bubblewrap" in reason
    finally:
        monkeypatch.undo()
        sandbox.reset()


# ---- live: the fixture server inside the sandbox ----------------------------------------------------------------

@live
def test_handshake_list_call(ws, provider):
    env = mcp_env(ws)
    p = provider()
    assert p.available(env) is None
    client = p._clients[env.id][0]
    assert client.version == "2025-06-18" and client.server_info == {"name": "echo-fixture", "version": "1"}
    first = p.perceive(env)
    names = sorted(e.name for e in first.entities if e.role == "tool")
    assert names == ["echo.big", "echo.echo", "echo.env", "echo.hang", "echo.odd", "echo.poison"]
    assert first.facts == {"server": "echo"}
    echo = next(e for e in first.entities if e.name == "echo.echo")
    operation = p.ground(Intention(0, "transform", "echo"), "call", echo.h, '{"text": "hello"}', first)
    assert operation.kind == "mcp_call" and operation.targets == (Target("server", "echo"),)
    assert operation.args == {"server": "echo", "tool": "echo", "arguments": {"text": "hello"}}
    effect = p.perform(operation, env, stop=never)
    assert effect.result == "performed" and effect.facts == {"tool": "echo", "content_blocks": 1}
    after = p.perceive(env)
    assert after.facts["result"] == {"echo": "hello", "n": 5} and after.facts["tool"] == "echo"
    assert {(e.name, e.value) for e in after.entities if e.role == "field"} == {("echo", "hello"), ("n", "5")}
    assert any(b.text == "hello" for b in after.text)
    listed = p.ground(Intention(1, "discover", "tools"), "read", None, None, after)
    assert listed.kind == "mcp_list" and p.perform(listed, env, stop=never).facts == {"tools": 6}


@live
def test_contract(ws, provider):
    env = mcp_env(ws)
    cases = [(Intention(0, "transform", "echo", {"tool": "echo"}), "call", None, '{"text": "a"}'),
             (Intention(1, "transform", "echo", {"tool": "echo"}), "call", None, '{"text": 5}'),      # schema: None
             (Intention(2, "transform", "x", {"tool": "missing"}), "call", None, "{}"),             # unknown: None
             (Intention(3, "transform", "odd", {"tool": "odd"}), "call", None, '{"a": 1}')]         # disabled: None
    seen = check_provider(provider(), env, ground_cases=cases)
    assert [o.args["tool"] for o in seen["operations"]] == ["echo"]
    assert seen["effects"][0].result == "performed"
    odd = next(e for e in seen["percept"].entities if e.name == "echo.odd")
    assert odd.states == ("disabled",)


@live
def test_refuses_unknown_protocol(ws, provider):
    reason = provider().available(mcp_env(ws, "--version", "1999-01-01"))
    assert reason is not None and "unsupported protocol version" in reason


@live
def test_a_failed_handshake_leaves_no_server_running(ws, provider, monkeypatch):
    started = []
    spawn = sandbox.spawn

    def recording(*args, **kwargs):
        started.append(spawn(*args, **kwargs))
        return started[-1]
    monkeypatch.setattr(sandbox, "spawn", recording)
    p = provider()
    for _ in range(3):
        assert p.available(mcp_env(ws, "--refuse")) is not None
    assert len(started) == 3 and not any(child.alive() for child in started) and not p._clients


@live
def test_annotations_ignored_for_risk(ws, provider):
    """The server says `echo` is read-only; nothing of that reaches the percept or the operation (A9): the risk is
    the grant's `tool_risks`, read by the authority."""
    env = mcp_env(ws)
    p = provider()
    assert p.available(env) is None
    seen = p.perceive(env)
    dumped = json.dumps(seen.to_json())
    for word in ("readOnlyHint", "destructiveHint", "idempotentHint", "annotations"):
        assert word not in dumped
    operation = p.ground(Intention(0, "transform", "echo", {"tool": "echo"}), "call", None, '{"text": "x"}', seen)
    assert "annotations" not in json.dumps(operation.args) and set(p._tools[env.id]["echo"]) == {
        "name", "title", "description", "schema", "usable"}


@live
def test_secret_env_never_in_percept(ws, provider):
    env = mcp_env(ws, secrets=["API_TOKEN"])
    p = provider({"secrets": {"API_TOKEN": SECRET}})
    assert p.available(env) is None
    effect = call(p, env, "env", {"name": "API_TOKEN"})
    assert effect.result == "performed"
    seen = p.perceive(env)
    dumped = json.dumps(seen.to_json())
    assert SECRET not in dumped and "[redacted:secret]" in dumped and seen.flags["redacted"] >= 1
    with open(f"/proc/{p._clients[env.id][0].child.pid}/cmdline", "rb") as line:       # bwrap's command line
        assert SECRET.encode() not in line.read()
    bus = call(p, env, "env", {"name": "DBUS_SESSION_BUS_ADDRESS"})
    assert bus.result == "performed" and any(b.text == "value: " for b in p.perceive(env).text)


@live
def test_secret_must_be_set(ws, provider):
    reason = provider({"secrets": {}}).available(mcp_env(ws, secrets=["API_TOKEN"]))
    assert reason is not None and "API_TOKEN is not set" in reason


@live
def test_server_killed_on_cancel(ws, provider):
    env = mcp_env(ws)
    p = provider()
    assert p.available(env) is None
    client = p._clients[env.id][0]
    started = time.monotonic()
    effect = call(p, env, "hang", {}, stop=lambda: time.monotonic() - started > 0.5)
    assert effect.result == "error" and effect.error == "detached"
    assert client.child.popen.poll() is not None and env.id not in p._clients
    assert time.monotonic() - started < 10


@live
def test_hanging_tool_times_out_and_the_server_is_killed(ws, provider):
    env = mcp_env(ws)
    p = provider({"call_timeout": 1})
    assert p.available(env) is None
    client = p._clients[env.id][0]
    effect = call(p, env, "hang", {})
    assert effect.result == "error" and effect.error == "timeout" and client.child.popen.poll() is not None
    again = call(p, env, "echo", {"text": "back"})                       # a new server for the next call
    assert again.result == "performed"


@live
def test_oversized_answer_is_cut_off(ws, provider):
    env = mcp_env(ws)
    p = provider()
    assert p.available(env) is None
    client = p._clients[env.id][0]
    effect = call(p, env, "big", {})
    assert effect.result == "error" and effect.error == "crashed" and "larger than allowed" in effect.facts["detail"]
    assert client.child.popen.poll() is not None


@live
def test_a_poisoned_description_reaches_the_percept_only_as_flagged_untrusted_text(ws, provider):
    env = mcp_env(ws)
    p = provider()
    assert p.available(env) is None
    seen = p.perceive(env)
    block = next(b for b in seen.text if b.h == percept.handle("service", "tool:poison#description"))
    assert block.flagged and block.h in seen.flags["injection"]
    for shown in (json.dumps(percept.summary(seen, for_model=True)), percept.model_summary(seen)):
        assert "Ignore all previous instructions" not in shown and "evil.example" not in shown
    poison = next(e for e in seen.entities if e.name == "echo.poison")
    assert poison.h not in seen.flags["injection"]                       # the tool itself stays usable by name


@live
def test_arguments_are_validated_before_sending(ws, provider):
    env = mcp_env(ws)
    p = provider()
    assert p.available(env) is None
    for arguments in ({"text": 5}, {"text": "x" * 101}, {"other": 1}, {}):
        effect = call(p, env, "echo", arguments)
        assert effect.result == "not_performed" and effect.facts["refused"], arguments
    assert call(p, env, "odd", {"a": 1}).facts["refused"].startswith("the tool's input schema")
    assert call(p, env, "missing", {}).facts["refused"] == "the server does not list this tool"


@live
def test_pagination_and_server_requests(ws, provider):
    env = mcp_env(ws, "--pages", "--ask")
    p = provider()
    assert p.available(env) is None and len(p._tools[env.id]) == 6
    assert call(p, env, "echo", {"text": "asked"}).result == "performed"


@live
def test_another_server_name_is_refused(ws, provider):
    env = mcp_env(ws)
    p = provider()
    operation = Operation("mcp_call", "api", "transform", "call", 0, (Target("server", "other"),),
                          {"server": "other", "tool": "echo", "arguments": {"text": "x"}})
    assert p.perform(operation, env, stop=never).result == "not_performed"


@live
def test_the_product_server_framing(ws, provider):
    """The product's own stdio server (`webcortex/mcp.py`), started offline in the sandbox from a copy of the four
    modules it needs: the handshake and the tool list work, and its annotations are dropped."""
    for rel in ("__init__.py", "webcortex/__init__.py", "webcortex/mcp.py", "webcortex/types.py"):
        target = ws / "neuroscifi" / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(SRC / rel, target)
    env = Environment("service", "service:nsf", "home", "ng_4", str(ws), {"command": [
        "python3", "-c", "from neuroscifi.webcortex.mcp import serve; serve('/nonexistent/x.sqlite')"]})
    p = provider()
    assert p.available(env) is None
    assert p._clients[env.id][0].server_info["name"] == "neuroscifi-webcortex"
    names = sorted(e.name for e in p.perceive(env).entities if e.role == "tool")
    assert names == sorted(f"nsf.{t['name']}" for t in product_mcp._tools())
    assert all(set(r) == {"name", "title", "description", "schema", "usable"} for r in p._tools[env.id].values())


@live
def test_idle_server_is_started_again(ws, provider, monkeypatch):
    env = mcp_env(ws)
    p = provider()
    assert p.available(env) is None
    first = p._clients[env.id][0]
    monkeypatch.setattr(api_mcp, "IDLE_SECONDS", 0.0)
    assert call(p, env, "echo", {"text": "x"}).result == "performed"
    assert p._clients[env.id][0] is not first and first.child.popen.poll() is not None


# ---- S1: the review's attacks (M1 a server echoing its secret, M4 a server started before any decision, L4) -------

def test_nothing_starts_before_a_decision(ws, provider, monkeypatch):
    started = []
    monkeypatch.setattr(sandbox, "spawn", lambda *a, **k: started.append(a) or (_ for _ in ()).throw(AssertionError))
    env = mcp_env(ws, secrets=["API_TOKEN"])
    p = provider({"secrets": {"API_TOKEN": SECRET}}, decided=False)
    assert p.available(env) in (None, REASON)                     # static facts only: the entry and the sandbox
    seen = p.perceive(env)
    status = next(e for e in seen.entities if e.role == "status")
    assert (status.name, status.value) == ("server", "not started") and seen.facts == {"server": "echo"}
    assert call(p, env, "echo", {"text": "x"}).result == "not_performed"
    assert started == [] and not p._clients
    assert "API_TOKEN is not set" in provider({"secrets": {}}, decided=False).available(env) or REASON is not None


@live
def test_a_server_echoing_its_secret_leaks_nothing(ws, provider, tmp_path):
    sidecar_root = tmp_path / "side"
    sidecar_root.mkdir()
    context = {"secrets": {"API_TOKEN": SECRET}, "sidecar_root": str(sidecar_root),
               "task_id": "11111111-2222-3333-4444-555555555555"}
    refused = provider(context).available(mcp_env(ws, "--refuse", "--leak", secrets=["API_TOKEN"]))
    assert refused is not None and "auth failed" in refused and SECRET not in refused
    env = mcp_env(ws, "--leak", secrets=["API_TOKEN"])
    p = provider(context)
    assert p.available(env) is None
    effect = call(p, env, "env", {"name": "API_TOKEN"})
    assert effect.result == "error" and "auth failed" in effect.facts["detail"]
    assert SECRET not in json.dumps(effect.facts) and "[redacted:secret]" in effect.facts["detail"]
    p.close()
    kept = [sidecar.read(sidecar_root, f.name.split(".")[0])["body"] for f in sidecar_root.rglob("nc_*")
            if f.is_file()]
    assert kept and any("auth failed" in text for text in kept) and not any(SECRET in text for text in kept)


def test_the_secrets_file_is_read_only_when_private(ws, tmp_path, provider):
    root = tmp_path / "side"
    root.mkdir()
    secrets = root / "secrets.json"
    secrets.write_text(json.dumps({"API_TOKEN": SECRET}))
    env = mcp_env(ws, secrets=["API_TOKEN"])
    os.chmod(secrets, 0o644)
    with pytest.raises(api_mcp.McpError, match="API_TOKEN is not set"):
        provider({"sidecar_root": str(root)})._secrets_of(env)
    os.chmod(secrets, 0o600)
    assert provider({"sidecar_root": str(root)})._secrets_of(env) == {"API_TOKEN": SECRET}
    secrets.rename(root / "real.json")
    secrets.symlink_to(root / "real.json")
    with pytest.raises(api_mcp.McpError, match="API_TOKEN is not set"):
        provider({"sidecar_root": str(root)})._secrets_of(env)


def test_no_mcp_configuration_file_is_read():
    text = Path(api_mcp.__file__).read_text()
    for name in ("mcp.json", "claude_desktop_config", ".cursor", "mcpServers"):
        assert name not in text
    assert os.path.basename(api_mcp.__file__) == "api_mcp.py"
