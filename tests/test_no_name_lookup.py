"""No server the product starts looks a name up when it binds (MS-36).

http.server.HTTPServer.server_bind calls socket.getfqdn(host), a reverse name lookup that took 35 s once per process
on GitHub's macOS runner. Every product server carries neuroscifi.localserver.NoLookupBind. These tests run with the
stdlib's original server_bind back in place (the `real_http_server_bind` fixture of conftest.py), so a product server
without the helper would make the recorded call."""
import ast
import http.client
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
import socket
import subprocess
import threading

import pytest

from neuroscifi.console import server as console_server
from neuroscifi.instance import store
from neuroscifi.localserver import NoLookupBind
from neuroscifi.pocket import server as pocket_server
from neuroscifi.webcortex.fixtureweb import FixtureWeb

ROOT = Path(__file__).resolve().parents[1]
T0 = 1_800_000_000.0
HTTP_SERVERS = {"HTTPServer", "ThreadingHTTPServer"}
# Source text that builds a server and is allowed to: path -> why.
SCRIPT_TEXT_ALLOWED = {
    "src/neuroscifi/webcortex/providers/searxng.py":
        "_PROBE is a script text that runs inside the SearXNG container (Container.probe_headers) to see which headers "
        "its network layer sends to a listener on 127.0.0.1; a diagnostic that cannot import this package, never a "
        "server the product serves with",
}


@pytest.fixture
def lookups(monkeypatch, real_http_server_bind):
    """Every socket.getfqdn call of the test, as a list of arguments; a call raises."""
    calls = []

    def getfqdn(*args):
        calls.append(args)
        raise AssertionError(f"a server looked a name up: getfqdn{args}")
    monkeypatch.setattr(socket, "getfqdn", getfqdn)
    return calls


def has_ipv6_loopback():
    """Whether ::1 can be bound here: a bind of a probe socket, no name is looked up."""
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.bind(("::1", 0))
    except (OSError, AttributeError):
        return False
    return True


def answers_one_request(server, host):
    threading.Thread(target=server.serve_forever, daemon=True).start()
    conn = http.client.HTTPConnection(host, server.server_address[1], timeout=10)
    try:
        conn.request("GET", "/")
        return conn.getresponse().status
    finally:
        conn.close()
        server.shutdown()
        server.server_close()


def pocket(address, family=None):
    class Server(pocket_server.PocketServer):
        address_family = family or socket.AF_INET
    srv = Server(address, pocket_server.Handler)
    return srv


def test_console_server_starts_without_a_name_lookup(tmp_path, lookups):
    path = tmp_path / "individual.sqlite"
    store.create(path, T0).close()
    srv = console_server.ConsoleServer(path, 0, token="t" * 40)
    assert answers_one_request(srv, "127.0.0.1") == 200
    assert lookups == []


def test_the_mesh_home_starts_without_a_name_lookup(tmp_path, lookups):
    from neuroscifi.nervous.mesh import home as mesh_home
    path = tmp_path / "individual.sqlite"
    store.create(path, T0).close()
    srv = mesh_home.server(mesh_home.Home(path), "127.0.0.1", 0)
    assert answers_one_request(srv, "127.0.0.1") == 404              # a GET is an unknown path, refused
    assert lookups == []


def test_pocket_server_starts_without_a_name_lookup(tmp_path, lookups):
    srv = pocket(("127.0.0.1", 0))
    srv.store = pocket_server.Store(tmp_path / "db")
    srv.invitation, srv.pair_lock = "test", threading.Lock()
    assert answers_one_request(srv, "127.0.0.1") == 200
    assert lookups == []


def test_fixture_web_server_starts_without_a_name_lookup(lookups):
    web = FixtureWeb().start()
    try:
        conn = http.client.HTTPConnection("127.0.0.1", web.port, timeout=10)
        conn.request("GET", "/")
        assert conn.getresponse().status in (200, 404)
        conn.close()
    finally:
        web.stop()
    assert lookups == []


@pytest.mark.skipif(not has_ipv6_loopback(), reason="this machine has no IPv6 loopback (::1 cannot be bound)")
def test_pocket_server_starts_on_ipv6_loopback_without_a_name_lookup(tmp_path, lookups):
    srv = pocket(("::1", 0), socket.AF_INET6)
    srv.store = pocket_server.Store(tmp_path / "db")
    srv.invitation, srv.pair_lock = "test", threading.Lock()
    assert answers_one_request(srv, "::1") == 200
    assert lookups == []


@pytest.mark.parametrize("host, family", [
    ("127.0.0.1", socket.AF_INET),
    pytest.param("::1", socket.AF_INET6, marks=pytest.mark.skipif(
        not has_ipv6_loopback(), reason="this machine has no IPv6 loopback (::1 cannot be bound)"))])
def test_the_helper_sets_the_address_as_given_and_the_bound_port(lookups, host, family):
    class Server(NoLookupBind, HTTPServer):
        address_family = family
    srv = Server((host, 0), BaseHTTPRequestHandler)
    try:
        assert srv.server_name == host
        assert srv.server_port == srv.server_address[1] != 0
    finally:
        srv.server_close()
    assert lookups == []


def test_the_helper_keeps_the_name_it_was_given_even_when_it_is_not_an_address(lookups):
    class V4(NoLookupBind, HTTPServer):
        pass
    srv = V4(("localhost", 0), BaseHTTPRequestHandler)
    try:
        assert srv.server_name == "localhost"
    finally:
        srv.server_close()
    assert lookups == []


def test_a_plain_http_server_of_a_test_makes_no_lookup_either(monkeypatch):
    """The session fixture of conftest.py: a test's own stub server cannot stall on a slow name service."""
    calls = []
    monkeypatch.setattr(socket, "getfqdn", lambda *a: calls.append(a) or "x")
    srv = HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    try:
        assert srv.server_port == srv.server_address[1]
    finally:
        srv.server_close()
    assert calls == []


def test_the_fixture_exposes_the_real_bind_which_does_look_up(lookups):
    with pytest.raises(AssertionError, match="looked a name up"):
        HTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
    assert lookups == [("127.0.0.1",)]


def source_files():
    listed = subprocess.run(["git", "ls-files", "-z", "--", "src/neuroscifi/*.py", "src/neuroscifi/**/*.py",
                             ":!src/neuroscifi/acceptance"], cwd=ROOT, capture_output=True, text=True,
                            check=True).stdout
    return sorted(set(name for name in listed.split("\0") if name))


def named(node):
    return node.id if isinstance(node, ast.Name) else node.attr if isinstance(node, ast.Attribute) else None


def test_every_http_server_of_the_package_goes_through_the_helper():
    files = source_files()
    assert "src/neuroscifi/pocket/server.py" in files and len(files) > 50
    assert not any(name.startswith("src/neuroscifi/acceptance") for name in files)
    found, offenders = [], []
    for name in files:
        text = (ROOT / name).read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(text, name)):
            if isinstance(node, ast.ClassDef) and HTTP_SERVERS & {named(b) for b in node.bases}:
                found.append(f"{name}: class {node.name}")
                if "NoLookupBind" not in {named(b) for b in node.bases}:
                    offenders.append(f"{name}:{node.lineno} class {node.name} derives from an HTTP server directly")
            elif isinstance(node, ast.Call) and named(node.func) in HTTP_SERVERS:
                offenders.append(f"{name}:{node.lineno} calls {named(node.func)} directly")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and any(
                    f"{cls}(" in node.value for cls in HTTP_SERVERS) and name not in SCRIPT_TEXT_ALLOWED:
                offenders.append(f"{name}:{node.lineno} a text builds an HTTP server")
    assert offenders == []
    assert len(found) >= 3, found       # PocketServer, ConsoleServer, the fixture web's Server


def test_the_scan_allow_list_names_only_files_that_still_need_it():
    for name in SCRIPT_TEXT_ALLOWED:
        text = (ROOT / name).read_text(encoding="utf-8")
        assert any(f"{cls}(" in text for cls in HTTP_SERVERS), f"{name} no longer builds a server: drop it from the list"
