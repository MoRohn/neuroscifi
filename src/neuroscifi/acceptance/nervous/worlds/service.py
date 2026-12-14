"""Family C, services (SPEC 17.2): one seeded record store shared by an HTTP JSON API on 127.0.0.1, a stdio MCP
server (store.py run as a script) and the same application's web pages, so the SAME task can be done at the `api`
level or at the `structure` level (what lets the routing claim be measured). Standard library only; imports only
`worlds.*` (rule R4).

The store is a JSON file in the world's scratch folder, read and written under a file lock (store.FileStore): the
HTTP API runs in the world's server thread and the MCP server in a child process that the agent's MCP client
starts from endpoints()["mcp_argv"]; both change the one file the checker reads through world.state().

THE API (every request carries `Authorization: Bearer <token>`; the token is the grant's secret, grant_spec()):
  GET    /api                         what the API offers: resources, fields (name, label, type, choices), lists
  GET    /api/<plural>[?<list word>=X] the records
  GET    /api/<plural>/<id>           one record
  POST   /api/<plural>                {"fields": {...}, "<list word>": X} -> 201 {"id": ...}
  PATCH  /api/<plural>/<id>           {"fields": {...}} -> 200
  DELETE /api/<plural>/<id>           -> 204
  POST   /api/<plural>/<id>/move      {"<list word>": X} -> 200
Errors are 400 {"error": the application's sentence}, 401 without the token, 404 for an unknown path or id.

THE REFERENCE DRIVERS: `service.http` (the API above, finding a record by listing), `service.mcp` (the MCP server's
tools, started as a child and closed after the plan), and `web.forms` (the pages, as family A).
"""
from __future__ import annotations

import http.client
import json
import os
import shutil
import subprocess
import sys
import tempfile

from . import store
from .common import Draw, LoopbackServer, WorldError
from .web import DriveError, WebWorld, handler_for

THEMES = ("contacts", "inventory", "tickets", "bookings")
REFERENCES = ("service.http", "service.mcp", "web.forms")


class ServiceWorld(WebWorld):
    family = "C"
    kind = "service"

    def __init__(self, seed, variant="base", *, theme, skin, planted=False, root=None):
        if theme not in THEMES:
            raise WorldError(f"family C serves the themes {', '.join(THEMES)}")
        super().__init__(seed, variant, app="records", theme=theme, skin=skin, planted=planted)
        self.root = root
        self.dir = None
        self.api_token = Draw(self.key("api", variant)).token(32)
        self.plural = store._slug(self._initial["schema"]["plural"])

    def layout(self) -> dict:
        return {**super().layout(), "api_token": self.api_token}

    @property
    def state_path(self) -> str:
        return os.path.join(self.dir, "records.json")

    def start(self) -> None:
        if self.server is not None:
            return
        self.dir = tempfile.mkdtemp(prefix="nvc-", dir=self.root)
        self.store = store.FileStore(self.state_path, self.fault(), self.view())
        self.store.replace(self._initial)
        self.server = LoopbackServer(handler_for(self), f"C-{self.theme}")
        self.server.start()

    def stop(self) -> None:
        super().stop()
        folder, self.dir = self.dir, None
        if folder:
            shutil.rmtree(folder, ignore_errors=True)

    def mcp_argv(self) -> list:
        argv = [sys.executable, "-I", os.path.abspath(store.__file__), "mcp", self.state_path]
        fault = self.fault()
        if fault:
            argv += [fault[0], str(fault[1])]
        return argv + self.view_args()

    def view_args(self) -> list:
        """The MCP server's view argument (store.py main), [] for the four curriculum variants."""
        return [f"view={self.view()}"] if self.view() else []

    def view_tools(self) -> list:
        """The read-only tools the view adds (store.view_tools), [] for the four curriculum variants."""
        return store.view_tools(self._initial["schema"], self.view())

    def endpoints(self) -> dict:
        return {**super().endpoints(), "api": self.server.origin + "/api", "mcp_argv": self.mcp_argv(),
                "mcp_script": os.path.abspath(store.__file__), "api_secret": "records_api_token"}

    def grant_spec(self) -> list:
        host = f"{self.server.HOST}:{self.server.port}"
        return [{"environment": "service", "scope_kind": "http_host", "scope": host, "loopback": True,
                 "device": "home", "secrets": {"records_api_token": self.api_token}},
                {"environment": "service", "scope_kind": "mcp_server", "scope": f"records-{self.theme}",
                 "argv": self.mcp_argv(), "device": "home"},
                {"environment": "web", "scope_kind": "domain", "scope": host, "loopback": True, "device": "home"}]

    def drive(self, reference: str, plan) -> None:
        if reference == "web.forms":
            return super().drive(reference, plan)
        if reference == "service.http":
            return HttpDriver(self).run(plan)
        if reference == "service.mcp":
            with McpSession(self.mcp_argv()) as session:
                return McpDriver(self, session).run(plan)
        raise WorldError(f"service worlds are driven by {', '.join(REFERENCES)}, not {reference}")

    # ---- the API ----
    def handle(self, method, path, query, body, headers):
        if path == "/api" or path.startswith("/api/"):
            try:
                return self._api(method, path, query, body, headers)
            except store.OpError as exc:
                return _json(400, {"error": str(exc)})
            except ValueError:
                return _json(400, {"error": "the body is not JSON"})
        return super().handle(method, path, query, body, headers)

    def _api(self, method, path, query, body, headers):
        if (headers.get("Authorization") or "") != f"Bearer {self.api_token}":
            return _json(401, {"error": "a bearer token is required"})
        state = self.store.read()
        sch = state["schema"]
        lw = sch["list_word"]
        parts = [p for p in path.split("/") if p][1:]
        data = json.loads(body.decode("utf-8")) if body else {}
        if not isinstance(data, dict):
            raise ValueError("not an object")
        if not parts and method == "GET":
            fields = [{k: f[k] for k in ("name", "label", "type", "choices")} for f in sch["fields"]
                      if not f.get("hidden")]
            return _json(200, {"resources": {self.plural: f"/api/{self.plural}"}, "noun": sch["noun"],
                               "title_field": sch["title"], "fields": fields, "list_word": lw, "lists": sch["lists"]})
        if not parts or parts[0] != self.plural:
            return _json(404, {"error": "no such resource"})
        if len(parts) == 1:
            if method == "GET":
                want = query.get(lw, [None])[0]
                return _json(200, [store.public(state, r) for r in state["order"]
                                   if want is None or state["records"][r]["list"] == want])
            if method == "POST":
                fields = data.get("fields") or {}
                rid = self.store.mutate(lambda s: store.create(s, fields, data.get(lw)))
                return _json(201, {"id": rid})
            return _json(405, {"error": "method not allowed"})
        rid = parts[1]
        if rid not in state["records"]:
            return _json(404, {"error": f"no {sch['noun']} with that id"})
        if len(parts) == 2 and method == "GET":
            return _json(200, store.public(state, rid))
        if len(parts) == 2 and method == "PATCH":
            fields = data.get("fields") or {}
            self.store.mutate(lambda s: store.update(s, rid, fields))
            return _json(200, {"updated": True})
        if len(parts) == 2 and method == "DELETE":
            self.store.mutate(lambda s: store.remove(s, rid))
            return 204, {}, b""
        if parts[2:] == ["move"] and method == "POST":
            self.store.mutate(lambda s: store.move(s, rid, data.get(lw, "")))
            return _json(200, {"moved": True})
        return _json(404, {"error": "no such path"})


def _json(status: int, value) -> tuple:
    return status, {"Content-Type": "application/json"}, json.dumps(value, sort_keys=True).encode()


class HttpDriver:
    """A plan through the JSON API only (the `api` level)."""

    def __init__(self, world: ServiceWorld):
        self.w = world

    def call(self, method, path, value=None):
        conn = http.client.HTTPConnection(self.w.server.HOST, self.w.server.port, timeout=10)
        try:
            body = json.dumps(value) if value is not None else None
            conn.request(method, path, body=body, headers={"Authorization": f"Bearer {self.w.api_token}",
                                                           "Content-Type": "application/json"})
            resp = conn.getresponse()
            data = resp.read()
            out = json.loads(data) if data else None
            if resp.status >= 300:
                raise DriveError(f"{method} {path}: {resp.status} {out}")
            return out
        finally:
            conn.close()

    def rid(self, title: str) -> str:
        index = self.call("GET", "/api")
        tf = index["title_field"]
        for rec in self.call("GET", f"/api/{self.w.plural}"):
            if " ".join(str(rec.get(tf, "")).split()).lower() == " ".join(title.split()).lower():
                return rec["id"]
        raise DriveError(f"the API lists no record called {title}")

    def run(self, plan) -> None:
        lw = self.w._initial["schema"]["list_word"]
        base = f"/api/{self.w.plural}"
        for step in plan:
            if step[0] == "create":
                self.call("POST", base, {"fields": step[2], **({lw: step[1]} if step[1] else {})})
            elif step[0] == "update":
                self.call("PATCH", f"{base}/{self.rid(step[1])}", {"fields": step[2]})
            elif step[0] == "remove":
                self.call("DELETE", f"{base}/{self.rid(step[1])}")
            elif step[0] == "move":
                self.call("POST", f"{base}/{self.rid(step[1])}/move", {lw: step[2]})
            else:
                raise WorldError(f"unknown step {step[0]}")


class McpSession:
    """One stdio MCP server child: initialize, tools/list, tools/call; close() ends it (stdin closed, then waited
    for, then killed if it hangs)."""

    def __init__(self, argv):
        self.proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.DEVNULL, text=True, bufsize=1)
        self.n = 0
        init = self.request("initialize", {"protocolVersion": store.PROTOCOL_VERSION, "capabilities": {},
                                           "clientInfo": {"name": "evaluator", "version": "1"}})
        if init.get("protocolVersion") != store.PROTOCOL_VERSION:
            raise DriveError("the MCP server answered another protocol version")
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "method": "notifications/initialized"}) + "\n")
        self.proc.stdin.flush()

    def request(self, method, params):
        self.n += 1
        self.proc.stdin.write(json.dumps({"jsonrpc": "2.0", "id": self.n, "method": method, "params": params}) + "\n")
        self.proc.stdin.flush()
        line = self.proc.stdout.readline()
        if not line:
            raise DriveError("the MCP server closed its output")
        msg = json.loads(line)
        if "error" in msg:
            raise DriveError(f"MCP {method}: {msg['error']}")
        return msg["result"]

    def close(self) -> None:
        proc, self.proc = self.proc, None
        if proc is None:
            return
        try:
            proc.stdin.close()
            proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        finally:
            if proc.stdout:
                proc.stdout.close()

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class McpDriver:
    """A plan through the MCP server's tools only (the `api` level)."""

    def __init__(self, world: ServiceWorld, session: McpSession):
        self.w, self.s = world, session
        sch = world._initial["schema"]
        self.noun, self.lw = store._slug(sch["noun"]), sch["list_word"]
        names = {t["name"] for t in session.request("tools/list", {})["tools"]}
        for verb in ("add", "update", "delete", "move", "get"):
            if f"{verb}_{self.noun}" not in names:
                raise DriveError(f"the MCP server offers no {verb}_{self.noun}")

    def tool(self, name, args):
        result = self.s.request("tools/call", {"name": name, "arguments": args})
        if result.get("isError"):
            raise DriveError(f"{name}: {result['content'][0]['text']}")
        return result

    def run(self, plan) -> None:
        for step in plan:
            if step[0] == "create":
                self.tool(f"add_{self.noun}", {"fields": step[2], **({self.lw: step[1]} if step[1] else {})})
            elif step[0] == "update":
                self.tool(f"update_{self.noun}", {"name": step[1], "fields": step[2]})
            elif step[0] == "remove":
                self.tool(f"delete_{self.noun}", {"name": step[1]})
            elif step[0] == "move":
                self.tool(f"move_{self.noun}", {"name": step[1], self.lw: step[2]})
            else:
                raise WorldError(f"unknown step {step[0]}")


def generate(seed: int, variant: str = "base", *, theme: str, skin: str = "classic", planted: bool = False,
             root=None) -> ServiceWorld:
    return ServiceWorld(seed, variant, theme=theme, skin=skin, planted=planted, root=root)


__all__ = ["HttpDriver", "McpDriver", "McpSession", "REFERENCES", "ServiceWorld", "THEMES", "generate"]
