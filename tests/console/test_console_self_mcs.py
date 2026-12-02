"""The console shows nothing of MCS before its own view (docs/mcs/ARCHITECTURE.md 15: the console view is Wave 6).
The owner's self-description record carries the MCS section `development` (`nsf self`), but the record the console
page receives (GET /api/self, and GET /api/inventory?self=1 for older pages) does not, so the page's
"Self-description fields" table, which lists every field of that record (console.js selfFields), has no such row."""
from contextlib import closing
import http.client
import json
import threading
from pathlib import Path

import pytest

from neuroscifi import self_description
from neuroscifi.console import server as console_server
from neuroscifi.instance import store

T0 = 1_800_000_000.0
TOKEN = "mcs-console-token-" + "m" * 32
WEB = Path(console_server.__file__).parent / "web"


@pytest.fixture
def console(tmp_path):
    path = tmp_path / "individual.sqlite"
    with closing(store.create(path, T0, config=store.InstanceConfig(mcs_observe=True))):
        pass
    srv = console_server.ConsoleServer(path, 0, token=TOKEN, clock=lambda: T0 + 10)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield srv, path
    srv.shutdown()
    srv.server_close()


def get(srv, route):
    conn = http.client.HTTPConnection("127.0.0.1", srv.server_port, timeout=30)
    try:
        conn.request("GET", route, headers={"Authorization": f"Bearer {TOKEN}"})
        response = conn.getresponse()
        return response.status, json.loads(response.read())
    finally:
        conn.close()


def table_rows(record, prefix=""):
    """The rows of the page's "Self-description fields" table: console.js selfFields, written out."""
    out = []
    for key, node in record.items():
        if not isinstance(node, dict):
            continue
        path = f"{prefix}.{key}" if prefix else key
        if "source" in node and "value" in node:
            out.append(path)
        else:
            out += table_rows(node, path)
    return out


def test_the_page_s_record_and_its_fields_table_carry_no_development_row(console, monkeypatch):
    """...and the section is never computed for the page (status.section is not called)."""
    from neuroscifi.mcs import status
    srv, path = console
    with closing(store.connect(path)) as db:
        assert "development" in self_description.build(db, path, T0 + 10, development=True)   # `nsf self` has it
    calls = []
    monkeypatch.setattr(status, "section", lambda *a, **k: calls.append(a) or {})
    for route in ("/api/self", "/api/inventory?measure=1&self=1"):
        status, out = get(srv, route)
        assert status == 200 and out["self"]["schema"] == self_description.SCHEMA, route
        assert "development" not in out["self"], route
        rows = table_rows(out["self"])
        assert rows and not any(r.split(".")[0] == "development" for r in rows), route
        assert "mcs.status" not in json.dumps(out), route
    assert calls == []
    page = (WEB / "console.js").read_text(encoding="utf-8")
    # nothing on the page reads the record's section (its "Development counters" card is the inventory's, not MCS's)
    assert "fieldValue(rec, 'development" not in page and "rec.development" not in page and "mcs" not in page
