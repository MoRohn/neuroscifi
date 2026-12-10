"""The three traces of docs/nervous/TRACES.md: three action tasks through the product's own entry points on scratch
individuals, with the scripted answer model the tests use (tests/nervous/nervous_loopkit.Scripted in place of
`loop.gateway_for`; no model server is called) and the tests' fixed clock.

    python scripts/nervous_traces.py DIR

DIR must not exist; it is made and holds the three individuals and their workspaces (delete it after). Each task is
submitted as the console submits it (or through orchestrator.submit), claimed by the scheduler and run by
orchestrator.run -> nervous.runner.run with the real providers (the files level needs a working bubblewrap sandbox).
For each task it prints the report, `nsf nervous status`, `nsf nervous explain TASK`, `explain TASK --trace`,
`nsf nervous grants`, the task's event rows and its open question; DIR's path is printed as <DIR>.

1. files: "Rename notes.txt to ideas.txt in my workspace" under a folder grant up to lasting changes
   (verified: the files are read back after the move);
2. service: "Save hello through the echo tool" under an MCP grant (the fixture echo server): the goal rests on the
   tool's own answer only, so the task ends "done, not independently checked" (ruling R-12);
3. files: the same rename under a folder grant that allows looking only: refused, with its question."""
import argparse
import contextlib
import io
import json
import shutil
import sys
import types
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "tests" / "nervous"))
from nervous_loopkit import T0, Clock, Scripted, Services, act, call, handle  # noqa: E402

from neuroscifi import cli  # noqa: E402
from neuroscifi.console import server  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import cli as nervous_cli, environments, loop  # noqa: E402
from neuroscifi.webcortex import orchestrator, scheduler, state  # noqa: E402

RENAME = "Rename notes.txt to ideas.txt in my workspace"
PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                        "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
        "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}
ECHO_PLAN = {"intentions": [{"verb": "create", "object": "echo tool", "expect": [], "parameters": {"text": "hello"}}],
             "goal": [{"p": "field_equals", "path": "echo", "value": "hello"}]}


class Product:
    """One scratch individual with web access on, a workspace holding notes.txt, and the scripted model."""

    def __init__(self, root, name):
        base = root / name
        base.mkdir(parents=True)
        self.root = root
        self.clock = Clock(T0 + 10)
        self.path = base / "i.sqlite"
        self.db = store.create(self.path, T0)
        state.set_config(self.db, {"enabled": True, "kind_choice": False}, T0)
        self.ws = base / "workspace"
        self.ws.mkdir()
        (self.ws / "notes.txt").write_text("hello")
        self.services = Services(self.path, self.clock)
        self.model = None
        nervous_cli._now = self.clock
        loop.gateway_for = lambda db, db_path, task_id: self.model

    def shown(self, text):
        return text.replace(str(self.root), "<DIR>")

    def nsf(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = cli.main(["nervous", *argv, "--db", str(self.path)])
        return code, out.getvalue()

    def submit(self, objective):
        """The console's own submit route (POST /api/web/tasks); kind choice picks `act` by its rules path."""
        c = types.SimpleNamespace(db=self.db, now=self.clock())
        return server._web_submit(c, (), {}, {"objective": objective})["id"]

    def work(self, model):
        self.model = model
        task_id, _ = scheduler.claim_next(self.db, self.services.holder, self.clock())
        return orchestrator.run(self.db, task_id, self.services)

    def show(self, title, task_id, out):
        print(f"\n######## {title}")
        print("task status:", out["status"])
        print("report answer:", out["result"]["answer"][0]["text"])
        for line in out["result"].get("limitations") or ():
            print("report limitation:", line)
        print("report action:", json.dumps(out["result"]["action"], sort_keys=True))
        for argv in (["status"], ["explain", task_id], ["explain", task_id, "--trace"], ["grants"]):
            code, text = self.nsf(*argv)
            print(f"\n$ nsf nervous {' '.join(argv)}   (exit {code})")
            print(self.shown(text.rstrip()))
        print("\nevent rows (kind, detail):")
        for kind, detail in self.db.execute("SELECT kind, detail FROM web_events WHERE task_id=? ORDER BY id",
                                            (task_id,)):
            print(f"  {kind:<10} {self.shown(detail)}")
        for (text,) in self.db.execute("SELECT question FROM pending WHERE scope=?", (f"web:action:{task_id}",)):
            print("pending question:", self.shown(text))
        print("in the workspace now:", sorted(p.name for p in self.ws.iterdir()))
        self.db.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("dir", type=Path, help="a folder that does not exist yet")
    a = parser.parse_args(argv)
    root = a.dir.absolute()
    if root.exists():
        parser.error(f"{root} exists")

    p = Product(root, "one")
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "persistent")[0] == 0
    task_id = p.submit(RENAME)
    out = p.work(Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                 [call("finish", summary="renamed")]]))
    p.show("1 files: a rename, verified by a read-back", task_id, out)

    p = Product(root, "two")
    workspace = environments.workspace(p.path)
    workspace.mkdir(parents=True)
    shutil.copy(BASE / "tests" / "nervous" / "fixtures" / "mcp_echo_server.py", workspace / "server.py")
    assert p.nsf("grant", "service", "echo", "--command", "python3 server.py", "--tool-risk", "echo=persistent",
                 "--up-to", "persistent")[0] == 0
    task_id = orchestrator.submit(p.db, "Save hello through the echo tool", p.clock(), mode="act",
                                  origin="console")["id"]
    expect = [{"p": "field_equals", "path": "echo", "value": "hello"}]
    out = p.work(Scripted(ECHO_PLAN, [lambda m: [act(0, "call", handle(m, "echo.echo", "tool"),
                                                     {"text": '{"text": "hello"}'}, expect)],
                                      [call("finish", summary="saved")]]))
    p.show("2 service: the tool's own answer only", task_id, out)

    p = Product(root, "three")
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "observe")[0] == 0
    task_id = p.submit(RENAME)
    out = p.work(Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                 [call("finish", summary="could not")]]))
    p.show("3 files: refused, with its question", task_id, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
