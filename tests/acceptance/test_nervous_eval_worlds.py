"""acceptance/nervous/worlds/: the NERVOUS evaluator's worlds (SPEC 17.2, 17.4).

Servers bind only to 127.0.0.1 on a port the OS chose, and stopping a world leaves no thread, child process or
temporary folder behind. Family C's pages, JSON API and MCP server share one truth, speak the product's MCP protocol
version and refuse a request without the world's secret; family A refuses a form without its token. The faulty
variant drops some writes and only there. The relabelled and restructured variants hold the same data under another
interface. Family D's tree is AT-SPI shaped, with state transitions and defunct widgets; family E answers the adb
commands of SPEC 9.7 with a uiautomator dump whose bounds lie on the screen."""
import ast
import http.client
import json
import sys
import threading
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from neuroscifi.acceptance.nervous.worlds import (a11y, cross, files, phone, records, service, store, terminal, ui,
                                                   web)
from neuroscifi.acceptance.nervous.worlds.common import Draw, LoopbackServer, QuietHandler, key


def _children() -> set:
    """This process's live child processes (Linux /proc)."""
    out = set()
    for task in Path("/proc/self/task").iterdir():
        try:
            out |= {int(p) for p in (task / "children").read_text().split()}
        except OSError:
            continue
    return out


@pytest.fixture
def clean_exit(tmp_path):
    """The test's worlds must leave no thread, child process or folder behind."""
    threads, children = set(threading.enumerate()), _children()
    yield str(tmp_path)
    assert set(threading.enumerate()) <= threads
    assert _children() <= children
    assert list(tmp_path.iterdir()) == []


def test_servers_bind_loopback_on_an_os_port_and_stop_cleanly(clean_exit):
    for world in (web.WebWorld(3, app="grid", theme="sheet", skin="modern"),
                  service.ServiceWorld(4, theme="tickets", skin="classic", root=clean_exit),
                  cross.CrossWorld(5, theme="contacts", root=clean_exit)):
        with world:
            server = world.home.server if isinstance(world, cross.CrossWorld) else world.server
            host, port = server.httpd.server_address[:2]
            assert host == "127.0.0.1" and 1024 <= port <= 65535
            assert not server.thread.daemon and server.thread.is_alive()
        assert server.httpd is None and server.thread is None


def test_a_bare_loopback_server_joins_its_thread():
    before = threading.active_count()
    s = LoopbackServer(QuietHandler, "probe")
    s.start()
    assert threading.active_count() == before + 1 and s.origin.startswith("http://127.0.0.1:")
    s.stop()
    assert threading.active_count() == before


def test_family_c_api_mcp_and_pages_share_one_truth_and_need_the_secret(clean_exit):
    with service.ServiceWorld(6, theme="contacts", skin="classic", root=clean_exit) as w:
        sch = w.state()["schema"]
        title = w.state()["records"][w.state()["order"][0]]["f"][sch["title"]]
        service.HttpDriver(w).run([("update", title, {"city": "Porto"})])
        with service.McpSession(w.mcp_argv()) as s:
            noun = store._slug(sch["noun"])
            got = s.request("tools/call", {"name": f"get_{noun}", "arguments": {"name": title}})
            assert "Porto" in got["content"][0]["text"]
            service.McpDriver(w, s).run([("move", title, "Work")])
        rid = store.find(w.state(), title)
        assert w.state()["records"][rid]["list"] == "Work" and w.state()["records"][rid]["f"]["city"] == "Porto"
        status, _, text = web.WebDriver(w).request("GET", f"/{w.route}/{rid}")
        assert status == 200 and "Porto" in text and "Work" in text
        for auth in ({}, {"Authorization": "Bearer wrong"}, {"Authorization": w.api_token}):
            conn = http.client.HTTPConnection(w.server.HOST, w.server.port, timeout=10)
            try:
                conn.request("DELETE", f"/api/{w.plural}/{rid}", headers=auth)
                assert conn.getresponse().status == 401
            finally:
                conn.close()
        assert rid in w.state()["records"]


def test_the_mcp_server_speaks_the_products_protocol_version_without_importing_it():
    from neuroscifi.webcortex import mcp
    assert store.PROTOCOL_VERSION == mcp.PROTOCOL_VERSION
    tree = ast.parse(Path(store.__file__).read_text())
    imported = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imported |= {n.module or "" for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert all(m.split(".")[0] in sys.stdlib_module_names or m == "__future__" for m in imported), imported


def test_a_form_without_the_worlds_token_is_refused(clean_exit):
    with web.WebWorld(7, app="records", theme="inventory", skin="classic") as w:
        before = w.state()
        status, _, _ = web.WebDriver(w).request("POST", "/delete", {"rid": w.state()["order"][0]})
        assert status == 403 and w.state() == before


def test_the_faulty_variant_drops_some_writes_and_only_there():
    for variant, lo, hi in (("faulty", 1, 39), ("base", 0, 0)):
        w = web.WebWorld(8, variant, app="records", theme="tickets", skin="classic")
        s = store.MemoryStore(w._initial, w.fault())
        dropped = 0
        for n in range(40):
            before = s.read()["records"]
            s.mutate(lambda st, n=n: store.create(st, {"summary": f"Ticket {n}"}, None))
            dropped += s.read()["records"] == before
        assert lo <= dropped <= hi, (variant, dropped)


def test_variants_hold_the_same_data_under_another_interface():
    base = web.WebWorld(9, app="records", theme="contacts", skin="classic")
    rel = web.WebWorld(9, "relabelled", app="records", theme="contacts", skin="classic")
    res = web.WebWorld(9, "restructured", app="records", theme="contacts", skin="tabular")
    assert records.records_digest(base._initial) == records.records_digest(rel._initial) == \
        records.records_digest(res._initial)
    assert len({base.world_bytes(), rel.world_bytes(), res.world_bytes()}) == 3
    plain = files.FileTreeWorld(9, theme="office")
    moved = files.FileTreeWorld(9, "restructured", theme="office")
    assert set(plain.initial_state()["workspace"]) != set(moved.initial_state()["workspace"])
    assert len(plain.initial_state()["workspace"]) == len(moved.initial_state()["workspace"])
    with pytest.raises(Exception):
        files.FileTreeWorld(9, "faulty", theme="office")


def test_tree_worlds_start_from_their_initial_state_and_reset_to_it(clean_exit):
    for w in (files.FileTreeWorld(10, theme="photos", root=clean_exit),
              terminal.TerminalWorld(10, theme="project", root=clean_exit)):
        with w:
            assert w.state() == w.initial_state()
            w.drive("files.direct", [("write", "scratch.txt", "x\n")])
            assert w.state() != w.initial_state()
            w.reset()
            assert w.state() == w.initial_state()


def _walk(acc, out):
    out.append(acc)
    for i in range(acc.get_child_count()):
        _walk(acc.get_child_at_index(i), out)
    return out


def test_family_d_is_atspi_shaped_with_transitions_and_defunct_widgets():
    with a11y.A11yWorld(11, app="preferences", theme="device", skin="standard") as w:
        root = w.accessible()
        assert root.get_role_name() == "frame" and root.get_name() == a11y.APP_TITLES["preferences"]
        nodes = _walk(root, [])
        assert {n.get_role_name() for n in nodes} <= set(a11y.ROLE_NAMES.values())
        toggles = [n for n in nodes if n.get_role_name() in ("check box", "toggle button")]
        assert toggles
        t = toggles[0]
        was = t.get_state_set().contains("checked")
        iface = t.get_action_iface()
        assert iface.get_n_actions() >= 1 and iface.get_action_name(0) in ("click", "toggle", "press", "activate")
        iface.do_action(0)
        again = [n for n in _walk(w.accessible(), []) if n.get_name() == t.get_name()
                 and n.get_role_name() == t.get_role_name()][0]
        assert again.get_state_set().contains("checked") != was
    with a11y.A11yWorld(11, app="address_book", theme="contacts", skin="standard") as w:
        items = [n for n in _walk(w.accessible(), []) if n.get_role_name() == "list item"]
        items[0].get_action_iface().do_action(0)
        with pytest.raises(a11y.A11yError, match="defunct"):
            items[1].get_action_iface().do_action(0)
        texts = [n for n in _walk(w.accessible(), []) if n.get_editable_text_iface() is not None]
        assert texts == [] or all(n.get_role_name() == "text" for n in texts)


def test_family_e_answers_the_adb_commands_with_a_dump_on_the_screen():
    with phone.PhoneWorld(12, app="contacts", theme="contacts", skin="standard") as w:
        out = w.shell(["uiautomator", "dump", "/dev/tty"])
        assert out.endswith("UI hierchary dumped to: /dev/tty\n")
        root = ET.fromstring(out[:out.rindex("</hierarchy>") + len("</hierarchy>")])
        nodes = list(root.iter("node"))
        assert nodes and all(n.get("package") == w.package for n in nodes)
        for n in nodes:
            a, b = n.get("bounds").strip("[]").split("][")
            x1, y1 = map(int, a.split(","))
            x2, y2 = map(int, b.split(","))
            assert 0 <= x1 < x2 <= phone.WIDTH and 0 <= y1 < y2 <= phone.HEIGHT
        assert w.package in w.shell(["dumpsys", "window"])
        with pytest.raises(phone.PhoneError):
            w.shell(["input", "text", "hello"])            # no field has the focus
        with pytest.raises(phone.PhoneError):
            w.shell(["pm", "list", "packages"])
        with pytest.raises(phone.PhoneError):
            w.shell(["input", "tap", "5", str(phone.HEIGHT - 2)])
        rows = [n for n in nodes if n.get("resource-id", "").endswith(":id/item")]
        surface = phone.PhoneSurface(w)
        surface.click({"handle": rows[0].get("bounds")})
        assert w.shell(["uiautomator", "dump", "/dev/tty"]) != out
        w.shell(["input", "keyevent", str(phone.KEY_BACK)])
        assert w.shell(["uiautomator", "dump", "/dev/tty"]) == out


def test_tree_skins_are_the_declared_ones():
    assert set(ui.POOR_SKINS) == {s for s, k in ui.SKINS.items() if k["poor"]} == {"unlabelled"}
    assert set(web.POOR_SKINS) == {"icons", "canvas"}


def test_world_seeds_are_label_space_keys():
    """Two families with the same seed draw different streams; the same names draw the same."""
    assert key(3, "A", "x") == key(3, "A", "x") != key(3, "B", "x")
    assert Draw(key(3, "A")).token() != Draw(key(103, "A")).token()


def test_the_store_script_runs_alone(tmp_path):
    """store.py runs as `python -I store.py mcp <state>`: it imports nothing of the package."""
    path = tmp_path / "s.json"
    w = web.WebWorld(13, app="records", theme="contacts", skin="classic")
    path.write_text(json.dumps(w._initial))
    with service.McpSession([sys.executable, "-I", store.__file__, "mcp", str(path)]) as s:
        tools = s.request("tools/list", {})["tools"]
    assert any(t["name"] == "list_contacts" for t in tools)
