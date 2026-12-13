"""The six traces of docs/nervous/TRACES.md: six action tasks through the product's own entry points on scratch
individuals, with the scripted answer model the tests use (tests/nervous/nervous_loopkit.Scripted in place of
`loop.gateway_for`; no model server is called) and the tests' fixed clock (the fifth uses the real clock: the mesh's
signed messages must be fresh).

    python scripts/nervous_traces.py DIR

DIR must not exist; it is made and holds the individuals and their workspaces (delete it after). Each task is
submitted as the console submits it (or through orchestrator.submit), claimed by the scheduler and run by
orchestrator.run -> nervous.runner.run with the real providers (the files level needs a working bubblewrap sandbox,
the web level a Chromium for Playwright, the mesh the crypto extra). For each task it prints the report, `nsf nervous
status`, `nsf nervous explain TASK`, `explain TASK --trace`, `nsf nervous grants`, the task's event rows and its open
question; DIR's path is printed as <DIR>.

1. files: "Rename notes.txt to ideas.txt in my workspace" under a folder grant up to lasting changes
   (verified: the files are read back after the move);
2. service: "Save hello through the echo tool" under an MCP grant (the fixture echo server): the goal rests on the
   tool's own answer only, so the task ends "done, not independently checked" (ruling R-12);
3. files: the same rename under a folder grant that allows looking only: refused, with its question;
4. web, with web access OFF (owner decision D-N7): "Open the order form, fill in your name with Ada and place order"
   on a loopback page (tests/nervous/fixtures/web/form.html, served on 127.0.0.1) under a web grant with
   `--loopback`, through the structure level in headless Chromium; routing is fixed to the first available level
   (as tests/nervous/test_end_to_end.py fixes it), so the structure level acts rather than a sampled one;
5. a device: two scratch individuals on this machine, A the home with its mesh listener on 127.0.0.1 and B a device
   embodying it (tests/nervous/mesh/mesh_testkit.make_pair, as tests/nervous/mesh/test_two_instances.py does); B asks
   to enrol as "my-pc", the owner approves it as "laptop" (`nsf nervous approve FINGERPRINT --label laptop`), B's
   owner allows its folder `work`, the owner grants that folder on the laptop (`nsf nervous grant ... --device
   laptop`), and "Write hello from home into out.txt in the work folder on the laptop" names both the device's name
   and the place (ruling R-14), so the step is performed on B and the final check reads it back;
6. a reflex (lane N22, ruling R-19): three counting tasks ("Count the lines that contain W in SRC and write the number
   into OUT") under a folder grant up to lasting changes, each read then written as a derived content
   (`counted:W`) and verified by the loop's read-back; one background consolidation pass (induction and trials, as
   tests/nervous/test_n22_skills_cycle.py runs it); the owner's `nsf nervous promote ID`; then a fourth counting task,
   which the model only plans: the active skill carries its steps with no model call, and the final check reads the
   result back. Only the fourth task is shown in full. For each counting task the scripted model's calls are printed
   in two counts, planning (purpose nervous_plan) and execution (the step rounds), with the tokens of each (spec v1
   N-f: a reflex task's planning call is not set against its sources' planning and step calls taken together).

    python scripts/nervous_traces.py DIR --only 6

runs one trace (1 to 6) and none of the others."""
import argparse
import contextlib
import io
import json
import shutil
import sys
import time
import types
from pathlib import Path

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "tests" / "nervous"))
sys.path.insert(0, str(BASE / "tests" / "nervous" / "mesh"))
from nervous_loopkit import T0, Clock, Scripted, Services, act, call, handle  # noqa: E402

from neuroscifi import cli  # noqa: E402
from neuroscifi.console import server  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import cli as nervous_cli, consolidate, environments, loop, record  # noqa: E402
from neuroscifi.nervous.policy import Policy  # noqa: E402
from neuroscifi.webcortex import orchestrator, scheduler, state  # noqa: E402

RENAME = "Rename notes.txt to ideas.txt in my workspace"
PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                        "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
        "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}
ECHO_PLAN = {"intentions": [{"verb": "create", "object": "echo tool", "expect": [], "parameters": {"text": "hello"}}],
             "goal": [{"p": "field_equals", "path": "echo", "value": "hello"}]}
FORM = "Open the order form, fill in your name with Ada and place order"
FORM_PLAN = {"intentions": [{"verb": "navigate", "object": "order form", "expect": [], "parameters": {}},
                            {"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}},
                            {"verb": "create", "object": "place order", "expect": [], "parameters": {}}],
             "goal": [{"p": "text_contains", "target": {"role": "status"}, "text": "Ordered 1 for Ada"}]}
WRITE = "Write hello from home into out.txt in the work folder on the laptop"
WRITE_PLAN = {"intentions": [{"verb": "create", "object": "out.txt", "expect": [],
                              "parameters": {"path": "out.txt", "text": "hello from home"}}],
              "goal": [{"p": "file_exists", "path": "out.txt"}]}
COUNTS = (("fruit.txt", "count.txt", "apple"), ("notes.txt", "total.txt", "pear"), ("log.txt", "lines.txt", "plum"),
          ("words.txt", "n.txt", "fig"))


def count_plan(src, out, word):
    return {"intentions": [{"verb": "discover", "object": src, "expect": [], "parameters": {"path": src}},
                           {"verb": "create", "object": out, "expect": [], "parameters": {"path": out, "word": word}}],
            "goal": [{"p": "counted", "path": out, "source": src, "word": word}]}


class Product:
    """One scratch individual with web access on (or off), a workspace holding notes.txt, and the scripted model."""

    def __init__(self, root, name, web=True):
        base = root / name
        base.mkdir(parents=True)
        self.root = root
        self.clock = Clock(T0 + 10)
        self.path = base / "i.sqlite"
        self.db = store.create(self.path, T0)
        state.set_config(self.db, {"enabled": web, "kind_choice": False}, T0)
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

    def show(self, title, task_id, out, workspace=True):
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
        if workspace:
            print("in the workspace now:", sorted(p.name for p in self.ws.iterdir()))


class Home(Product):
    """The home of the two-instance mesh (mesh_testkit.make_pair: A under <DIR>/five/a, B under <DIR>/five/b), read
    and commanded as a Product, on the real clock (signed messages must be fresh). Web access as a new individual
    has it (off)."""

    def __init__(self, root, pair):
        self.root, self.pair = root, pair
        self.clock = time.time
        self.path, self.db, self.ws = pair.home_path, pair.db, pair.workspace
        self.services = Services(self.path, self.clock)
        self.model = None
        nervous_cli._now = self.clock
        loop.gateway_for = lambda db, db_path, task_id: self.model


def web_access(db):
    return "on" if state.get_config(db).enabled else "off"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("dir", type=Path, help="a folder that does not exist yet")
    parser.add_argument("--only", type=int, choices=range(1, 7), help="run this trace only")
    a = parser.parse_args(argv)
    root = a.dir.absolute()
    if root.exists():
        parser.error(f"{root} exists")
    for n, trace in enumerate((one, two, three, four, five, six), 1):
        if a.only in (None, n):
            trace(root)
    return 0


def calls(model) -> str:
    """The scripted model's calls of one task: planning and execution apart, each with its tokens."""
    plan = sum(r["purpose"] == loop.PLAN_PURPOSE for r in model.requests)
    step = len(model.requests) - plan
    per = sum(model.tokens)
    return (f"planning calls {plan} ({plan * per} tokens), execution calls {step} ({step * per} tokens), "
            f"purposes {[r['purpose'] for r in model.requests]}")


def one(root):
    p = Product(root, "one")
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "persistent")[0] == 0
    task_id = p.submit(RENAME)
    out = p.work(Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                 [call("finish", summary="renamed")]]))
    p.show("1 files: a rename, verified by a read-back", task_id, out)
    p.db.close()


def two(root):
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
    p.db.close()


def three(root):
    p = Product(root, "three")
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "observe")[0] == 0
    task_id = p.submit(RENAME)
    out = p.work(Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                 [call("finish", summary="could not")]]))
    p.show("3 files: refused, with its question", task_id, out)
    p.db.close()


def four(root):
    from test_runner import FormServer
    p = Product(root, "four", web=False)
    print("\nweb access of the fourth individual:", web_access(p.db))
    site = FormServer()
    loop.DEFAULT_POLICY = Policy(routing="fixed")
    try:
        assert p.nsf("grant", "web", f"127.0.0.1:{site.port}", "--loopback", "--up-to", "persistent")[0] == 0
        task_id = orchestrator.submit(p.db, FORM, p.clock(), mode="act", origin="console")["id"]
        out = p.work(Scripted(FORM_PLAN, [
            [act(0, "go_to", None, {"origin": "127.0.0.1"})],
            lambda m: [act(1, "enter_text", handle(m, "Your name"), {"param": "name"})],
            lambda m: [act(2, "activate", handle(m, "Place order", "button"), None,
                           [{"p": "text_contains", "target": {"role": "status"}, "text": "Ordered 1"}])],
            [call("finish", summary="ordered")]]))
        p.show(f"4 web, with web access {web_access(p.db)}: a loopback form", task_id, out, workspace=False)
    finally:
        site.close()
        p.db.close()
    loop.DEFAULT_POLICY = Policy()


def five(root):
    from mesh_testkit import close_pair, make_pair
    (root / "five").mkdir()
    pair = make_pair(root / "five")
    try:
        p = Home(root, pair)
        print("\nweb access of the home:", web_access(p.db))
        asked = pair.device.enrol(pair.invite(), "my-pc")
        code, text = p.nsf("approve", asked["fingerprint"], "--label", "laptop")
        print(f"\n$ nsf nervous approve FINGERPRINT --label laptop   (exit {code})\n{p.shown(text.rstrip())}")
        pair.allow("persistent")
        assert pair.device.send_advert() == {"ok": True}
        code, text = p.nsf("grant", "files", str(pair.workspace), "--up-to", "persistent", "--device", "laptop")
        print(f"\n$ nsf nervous grant files <DIR>/five/b/work --up-to persistent --device laptop   (exit {code})")
        print(p.shown(text.rstrip()))
        code, text = p.nsf("devices")
        print(f"\n$ nsf nervous devices   (exit {code})\n{p.shown(text.rstrip())}")
        pair.run_device(wait=0.5)
        task_id = orchestrator.submit(p.db, WRITE, p.clock(), mode="act", origin="console")["id"]
        out = p.work(Scripted(WRITE_PLAN, [[act(0, "write", None, {"param": "text"})],
                                           [call("finish", summary="written")]]))
        print("\nrequests at home (kind, state):", [tuple(r) for r in pair.db.execute(
            "SELECT kind, state FROM nervous_requests ORDER BY created_at, id")])
        print("out.txt on B:", repr((pair.workspace / "out.txt").read_text()))
        p.show("5 a device: the step performed on the laptop", task_id, out)
    finally:
        close_pair(pair)


def six(root):
    p = Product(root, "six")
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "persistent")[0] == 0
    for n, (src, dst, word) in enumerate(COUNTS):
        for child in p.ws.iterdir():
            child.unlink()
        (p.ws / "index.txt").write_text("the index\n")
        (p.ws / src).write_text(f"{word} one\nsomething else\n{word} two\n{word.upper()} not counted\nlast {word}\n")
        p.clock.advance(60)
        task_id = orchestrator.submit(p.db, f"Count the lines that contain {word} in {src} and write the number into "
                                      f"{dst}", p.clock(), mode="act", origin="console")["id"]
        turns = [] if n == len(COUNTS) - 1 else [
            lambda m, src=src: [act(0, "read", handle(m, src))],
            lambda m, src=src, word=word: [act(1, "write", handle(m, src), {"derived": f"counted:{word}"})],
            [call("finish", summary="done")]]
        model = Scripted(count_plan(src, dst, word), turns)
        out = p.work(model)
        print(f"\ncounting task {n + 1}: {out['result']['action']['outcome']}, {calls(model)}")
        if n == len(COUNTS) - 2:
            rec = consolidate.run_pass(p.db, p.clock(), consolidate.Budget(600), db_path=p.path)
            print("\nthe consolidation pass:", json.dumps({k: rec.get(k) for k in ("eligible", "parts")},
                                                          sort_keys=True))
            (skill,) = record.skills(p.db)
            p.db.commit()
            code, text = p.nsf("promote", skill["id"])
            print(f"\n$ nsf nervous promote ID   (exit {code})\n{p.shown(text.rstrip())}")
    print(f"{dst} now holds:", repr((p.ws / dst).read_text()))
    p.show("6 a reflex: the active skill carries the fourth counting task", task_id, out)
    p.db.close()


if __name__ == "__main__":
    sys.exit(main())
