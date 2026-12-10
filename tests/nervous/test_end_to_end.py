"""Action tasks through the product's own entry points (lane N5b, item A), on a scratch individual made as the tests
make one (never the owner's data), with a scripted answer model (nervous_loopkit.Scripted, in place of
loop.gateway_for: no model server is called) and the real providers.

Files, end to end: `nsf nervous grant` (the real command), the console's submit (kind choice makes it an action by
the rules path), the scheduler's claim, orchestrator.run -> nervous.runner.run -> levels.cli, verified by the
independent file read; then the readers: the console's task JSON, nervous.explain, nervous.status, the Presence
aggregator during the run, self_description and internal_state after it. Then a refusal, a cancel, `nsf nervous
stop` and a revoke mid-task, a crash between the `performing` row and its result reclaimed by the scheduler's lease
expiry, and forget. Then a terminal (ruling X2's first look), a loopback web form through structure_web, and an MCP
fixture server through api_mcp with a `create` verb (ruling X1)."""
from dataclasses import replace
import json
import shutil
import types
from pathlib import Path

import pytest

from nervous_loopkit import T0, Clock, Scripted, Services, act, call, events, handle
from neuroscifi import cli, internal_state, self_description
from neuroscifi.console import server
from neuroscifi.instance import governance, store
from neuroscifi.nervous import authority, cli as nervous_cli, environments, explain, loop, record, sidecar, status
from neuroscifi.nervous.levels import cli as cli_level, sandbox
from neuroscifi.presence import aggregator
from neuroscifi.webcortex import orchestrator, scheduler, state

FIXTURES = Path(__file__).parent / "fixtures"
SANDBOX_REASON = sandbox.available()
needs_sandbox = pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: "
                                   f"{SANDBOX_REASON} (the CI runner has none; decision D-N12)")
RENAME = "Rename notes.txt to ideas.txt in my workspace"
PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                        "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
        "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}


class Product:
    """One scratch individual: its database file, a clock every entry point reads, the worker's services, and the
    scripted model the loop is given in place of the individual's answer model."""

    def __init__(self, tmp_path, monkeypatch):
        self.clock = Clock(T0 + 10)
        self.path = tmp_path / "i.sqlite"
        self.db = store.create(self.path, T0)
        state.set_config(self.db, {"enabled": True, "kind_choice": False}, T0)
        self.ws = tmp_path / "workspace"
        self.ws.mkdir()
        (self.ws / "notes.txt").write_text("hello")
        self.services = Services(self.path, self.clock)
        self.model = None
        monkeypatch.setattr(nervous_cli, "_now", self.clock)
        monkeypatch.setattr(loop, "gateway_for", lambda db, db_path, task_id: self.model)

    def nsf(self, *argv):
        """`nsf nervous ...` as the owner types it (its own connection to the file)."""
        return cli.main(["nervous", *argv, "--db", str(self.path)])

    def other(self):
        """A second connection, as the console or another command holds while the worker runs."""
        return store.connect(self.path)

    def grant_workspace(self, risk="persistent"):
        assert self.nsf("grant", "files", str(self.ws), "--up-to", risk) == 0
        (g,) = authority.load(self.db)
        return g.id

    def submit(self, objective=RENAME):
        """The console's own submit route (POST /api/web/tasks)."""
        c = types.SimpleNamespace(db=self.db, now=self.clock())
        return server._web_submit(c, (), {}, {"objective": objective})

    def work(self, model, *, resume=False):
        """What the scheduler's worker does: claim the next runnable task, then orchestrator.run (or resume)."""
        self.model = model
        claimed = scheduler.claim_next(self.db, self.services.holder, self.clock())
        assert claimed is not None
        task_id, resumed = claimed
        assert resumed is resume
        go = orchestrator.resume if resumed else orchestrator.run
        return go(self.db, task_id, self.services)

    def console_task(self, task_id):
        c = types.SimpleNamespace(db=self.db, now=self.clock())
        return server._web_task(c, [task_id], {}, None)


@pytest.fixture
def product(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def kinds(db, task_id):
    return [k for k, _ in events(db, task_id)]


# ---- files: the whole path and every reader -----------------------------------------------------------------------
def test_files_an_ask_in_the_console_is_renamed_on_disk_and_every_reader_accepts_it(product):
    p = product
    p.grant_workspace()
    task = p.submit()
    assert task["mode"] == "act" and task["status"] == "queued" and task["choice"]["by"] == "rules"
    seen = {}

    def step(messages):
        # the Presence aggregator while the action runs (a second connection, as the console's)
        with p.other() as db:
            seen["presence"] = aggregator.derive(db, str(p.path), p.clock())
        return [act(0, "move", handle(messages, "notes.txt"))]
    out = p.work(Scripted(PLAN, [step, [call("finish", summary="renamed")]]))
    assert out["status"] == "completed", (out["result"], events(p.db, task["id"]))
    assert (p.ws / "ideas.txt").read_text() == "hello" and not (p.ws / "notes.txt").exists()
    action = out["result"]["action"]
    assert action["outcome"] == "verified" and action["channel"] == "independent" and action["steps"] == 1
    (found,) = record.steps(p.db, action["episode"])
    assert (found["level"], found["op"], found["verdict"], found["channel"]) == ("cli", "move_path", "pass",
                                                                                  "independent")
    assert record.episode(p.db, action["episode"])["task_id"] == task["id"]
    assert p.db.execute("SELECT count(*) FROM nervous_routes WHERE level='cli'").fetchone()[0] >= 1
    usage = state.task(p.db, task["id"])["usage"]
    assert usage["steps"] >= 1 and usage["tokens"] > 0                   # the scripted model's tokens were charged
    assert p.db.execute("SELECT sum(operations) FROM nervous_usage").fetchone()[0] >= 1
    assert kinds(p.db, task["id"])[-1] == "completed" and "started" in kinds(p.db, task["id"])
    # the readers
    shown = p.console_task(task["id"])
    assert shown["status"] == "completed" and shown["result"]["answer"][0]["text"].startswith(
        "Your Neuro agent did what was asked and checked")
    value, lines = explain.explain(p.db, task["id"], p.clock())
    assert value and lines and any("ideas.txt" in line or "move" in line for line in lines)
    value, lines = status.build(p.db, p.clock(), web_on=True)
    assert value and lines
    presence = seen["presence"]
    acting = [a for a in presence["activities"] if a.get("task_id") == task["id"]]
    assert acting and acting[0]["subsystem"] == "nervous"
    assert all(a["activity"] in aggregator.ACTIVITIES for a in presence["activities"])
    assert all(s in aggregator.SECONDARY for a in presence["activities"] for s in a.get("secondary") or ())
    owner = self_description.build(p.db, p.path, p.clock(), scope="owner")
    assert "act" in json.dumps(owner["can"]) and owner["can"]["act"]
    fields = internal_state.snapshot(p.db, str(p.path), p.clock(), staleness=False)["fields"]
    assert fields["nervous"]["value"]["grants"] == 1


# ---- files: a refusal, then forget ---------------------------------------------------------------------------------
def test_files_a_rename_beyond_what_the_grant_allows_is_refused_with_a_question_and_forget_takes_it_all(product):
    """The grant lets your Neuro agent look in the folder only; the ask is a lasting change there."""
    p = product
    p.grant_workspace(risk="observe")
    task = p.submit()
    assert task["mode"] == "act", task
    out = p.work(Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))],
                                 [call("finish", summary="could not")]]))
    assert (p.ws / "notes.txt").exists() and not (p.ws / "ideas.txt").exists()
    action = out["result"]["action"]
    (refused,) = record.steps(p.db, action["episode"])
    assert (refused["decision"], refused["refusal"], refused["result"]) == ("refused", "risk_above_grant",
                                                                            "not_performed")
    sentence = out["result"]["answer"][0]["text"]
    assert out["status"] != "completed" and "risk_above_grant" not in sentence, sentence
    (question,) = p.db.execute("SELECT id, question FROM pending WHERE scope=? AND resolved_at IS NULL",
                               (f"web:action:{task['id']}",)).fetchall()
    assert "nsf nervous grant" in question[1] and "risk_above_grant" not in question[1], question[1]
    assert "Nothing was done" in question[1]
    # forget the finished task: its row, events, episode, steps, references, question and captures go
    captures = sidecar.folder(p.path) / "captures" / task["id"]
    captures.mkdir(parents=True, exist_ok=True)
    (captures / "step-1.png").write_bytes(b"x")
    governance.forget_research(p.db, task["id"], p.clock())
    for sql in ("SELECT count(*) FROM web_tasks WHERE id=?", "SELECT count(*) FROM web_events WHERE task_id=?",
                "SELECT count(*) FROM nervous_episodes WHERE task_id=?", "SELECT count(*) FROM nervous_refs WHERE ref=?",
                "SELECT count(*) FROM pending WHERE scope='web:action:' || ?"):
        assert p.db.execute(sql, (task["id"],)).fetchone()[0] == 0, sql
    assert p.db.execute("SELECT count(*) FROM nervous_steps WHERE episode_id=?", (action["episode"],)).fetchone()[0] == 0
    assert not captures.exists()
    assert (p.ws / "notes.txt").exists()                                  # forgetting never touches the place


# ---- files: permanence is never substituted (lane N18, defect 3) ------------------------------------------------------
FOR_GOOD = "Delete notes.txt permanently from my workspace"
REMOVE_PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                               "parameters": {"path": "notes.txt"}}],
               "goal": [{"p": "file_absent", "path": "notes.txt"}]}


def _remove(m):
    return [act(0, "remove", handle(m, "notes.txt"))]


def _said(out, lines=()) -> str:
    return " ".join([a["text"] for a in out["result"]["answer"]] + out["result"]["limitations"] + list(lines))


@pytest.mark.parametrize("grant", [["--up-to", "persistent"], ["--up-to", "irreversible", "--yes-irreversible"]])
def test_files_a_removal_for_good_no_grant_allows_is_refused_before_any_act_never_trashed(product, grant):
    """Asked for good where no grant allows it (up to lasting changes; or up to irreversible ones, but with removals
    going to the trash): refused before any act, with the plain reason and the one question; nothing moved to the
    trash in its place."""
    p = product
    assert p.nsf("grant", "files", str(p.ws), *grant) == 0
    task = p.submit(FOR_GOOD)
    assert task["mode"] == "act", task
    model = Scripted(REMOVE_PLAN, [_remove, [call("finish", summary="removed")]])
    out = p.work(model)
    assert (p.ws / "notes.txt").read_text() == "hello" and not (p.ws / cli_level.TRASH).exists()
    action = out["result"]["action"]
    assert (action["outcome"], action["reason"], action["steps"]) == ("refused", "risk_above_grant", 0)
    assert record.steps(p.db, action["episode"]) == [] and model.requests == []      # before any plan or act
    assert record.episode(p.db, action["episode"])["reason"] == "risk_above_grant"
    said = _said(out)
    assert "Removing for good was asked" in said and "not done in a weaker way" in said and "trash:" not in said
    (question,) = p.db.execute("SELECT question FROM pending WHERE scope=? AND resolved_at IS NULL",
                               (f"web:action:{task['id']}",)).fetchone()
    assert "remove for good" in question and "nsf nervous grant" in question and "Nothing was done" in question
    why = [d for k, d in events(p.db, task["id"]) if k == "decision" and d.get("refused") == "risk_above_grant"]
    assert why and why[0]["why"] == loop.PERMANENCE_REFUSED


def test_files_a_removal_for_good_a_grant_allows_is_done_for_good(product):
    p = product
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "irreversible", "--yes-irreversible",
                 "--delete-for-good") == 0
    task = p.submit(FOR_GOOD)
    out = p.work(Scripted(REMOVE_PLAN, [_remove, [call("finish", summary="removed")]]))
    assert out["status"] == "completed", (out["result"], events(p.db, task["id"]))
    assert not (p.ws / "notes.txt").exists() and not (p.ws / cli_level.TRASH).exists()
    (step,) = record.steps(p.db, out["result"]["action"]["episode"])
    assert (step["op"], step["risk"], step["result"]) == ("remove_path", "irreversible", "performed")
    assert out["result"]["action"]["undo"] == [{"undo": None}] and "trash" not in _said(out)     # no way back


def test_files_a_removal_for_good_is_asked_for_good_even_when_the_grant_trashes_by_default(product, monkeypatch):
    """The operation itself carries `permanent` when the objective asks for good: a grant that admits removals for
    good is needed for it, so a removal never falls back to the trash at the act either."""
    p = product
    assert p.nsf("grant", "files", str(p.ws), "--up-to", "irreversible", "--yes-irreversible",
                 "--delete-for-good") == 0
    monkeypatch.setattr(cli_level.CliProvider, "ground", _without_permanent(cli_level.CliProvider.ground))
    p.submit(FOR_GOOD)
    out = p.work(Scripted(REMOVE_PLAN, [_remove, [call("finish", summary="removed")]]))
    (step,) = record.steps(p.db, out["result"]["action"]["episode"])
    assert step["risk"] == "irreversible" and not (p.ws / cli_level.TRASH).exists()


def _without_permanent(ground):
    def wrapped(self, *a, **k):
        op = ground(self, *a, **k)
        if op is not None and "permanent" in op.args:
            op = replace(op, args={k2: v for k2, v in op.args.items() if k2 != "permanent"})
        return op
    return wrapped


def test_files_a_removal_not_asked_for_good_goes_to_the_trash_and_is_said_so(product):
    p = product
    p.grant_workspace()
    task = p.submit("Remove notes.txt from my workspace")
    out = p.work(Scripted(REMOVE_PLAN, [_remove, [call("finish", summary="removed")]]))
    assert out["status"] == "completed", (out["result"], events(p.db, task["id"]))
    assert not (p.ws / "notes.txt").exists()
    (undo,) = out["result"]["action"]["undo"]
    assert undo["to"] == "notes.txt" and undo["from"].startswith(cli_level.TRASH + "/")
    assert (p.ws / undo["from"]).read_text() == "hello"                 # where the report says it is
    value, lines = explain.explain(p.db, task["id"], p.clock())
    said = _said(out, lines)
    assert f"Moved to the trash: notes.txt (now {undo['from']})" in said and "put back" in said
    assert any("moved to the trash" in line for line in lines)
    assert "delete" not in said.replace(FOR_GOOD, "").lower()


# ---- files: stopped mid-task in three ways ---------------------------------------------------------------------------
@pytest.mark.parametrize("how", ["cancel", "stop", "revoke"])
def test_files_a_task_stopped_mid_way_does_nothing_more(product, how):
    p = product
    gid = p.grant_workspace()
    task = p.submit()

    def interrupt(messages):
        if how == "cancel":
            with p.other() as db:
                orchestrator.cancel(db, task["id"], p.clock())
        elif how == "stop":
            assert p.nsf("stop") == 0
        else:
            assert p.nsf("revoke", gid) == 0
        return [act(0, "move", handle(messages, "notes.txt"))]
    out = p.work(Scripted(PLAN, [interrupt, [call("finish", summary="renamed")]]))
    assert (p.ws / "notes.txt").exists() and not (p.ws / "ideas.txt").exists()
    word = {"cancel": "cancelled", "stop": "halted", "revoke": "grant_revoked"}[how]
    expected = "cancelled" if how in ("cancel", "stop") else "failed"
    assert out["status"] == expected and out["result"]["action"]["reason"] == word, out["result"]
    performed = [s for s in record.steps(p.db, out["result"]["action"]["episode"]) if s["result"] == "performed"]
    assert performed == [] and state.task(p.db, task["id"])["lease_holder"] is None


# ---- files: a crash between `performing` and its result, then the lease expires -----------------------------------
class Crash(BaseException):
    """The worker process dies (nothing in the loop catches a BaseException that is not an Exception)."""


def test_files_a_crash_mid_operation_is_reclaimed_by_lease_expiry_and_never_run_again(product, monkeypatch):
    p = product
    p.grant_workspace()
    task = p.submit()
    performs = []
    real = cli_level.CliProvider.perform

    def perform(self, op, env, *, stop):
        performs.append(op.kind)
        raise Crash()
    monkeypatch.setattr(cli_level.CliProvider, "perform", perform)
    with pytest.raises(Crash):
        p.work(Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))]]))
    row = state.task(p.db, task["id"])
    assert row["status"] == "acting" and row["lease_holder"] == p.services.holder
    episode = json.loads(p.db.execute("SELECT checkpoint FROM web_tasks WHERE id=?", (task["id"],)).fetchone()[0])[
        "episode"]
    assert [s["result"] for s in record.steps(p.db, episode)] == ["performing"]
    monkeypatch.setattr(cli_level.CliProvider, "perform", real)
    p.services = Services(p.path, p.clock, "nsf-test:4243:1")                 # another worker, later
    assert scheduler.claim_next(p.db, p.services.holder, p.clock()) is None        # the lease still holds
    p.clock.advance(orchestrator.LEASE_SECONDS + 5)
    out = p.work(Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))]]), resume=True)
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "interrupted_action", out["result"]
    assert performs == ["move_path"] and (p.ws / "notes.txt").exists()            # never run again
    assert "an action was cut off midway, so nothing more was done" in out["result"]["answer"][0]["text"]


# ---- terminal: a command-family grant's first look (ruling X2) -------------------------------------------------------
@needs_sandbox
def test_terminal_a_family_grant_looks_in_its_own_folder_then_runs_a_command(product, monkeypatch):
    p = product
    assert p.nsf("grant", "terminal", "files", "--cwd", str(p.ws), "--up-to", "persistent") == 0
    looked = []
    real = authority.decide

    def spy(db, ctx, op, env, now, **kw):
        decision = real(db, ctx, op, env, now, **kw)
        looked.append((op.kind, [t.value for t in op.targets], decision.allowed))
        return decision
    monkeypatch.setattr(loop.authority, "decide", spy)
    task_id = orchestrator.submit(p.db, "Copy notes.txt to backup.txt with cp", p.clock(), mode="act",
                                  origin="console")["id"]
    plan = {"intentions": [{"verb": "create", "object": "backup.txt", "expect": [], "parameters": {}}],
            "goal": [{"p": "file_contains", "path": "backup.txt", "text": "hello"}]}
    out = p.work(Scripted(plan, [[act(0, "run", None, {"text": "cp notes.txt backup.txt"})],
                                 [call("finish", summary="copied")]]))
    assert out["status"] == "completed", (out["result"], events(p.db, task_id))
    assert (p.ws / "backup.txt").read_text() == "hello"
    assert looked[0] == ("list_dir", [str(p.ws)], True)                    # X2: the look at its own cwd
    (step,) = record.steps(p.db, out["result"]["action"]["episode"])
    assert (step["level"], step["op"], step["verdict"]) == ("cli", "run", "pass")


# ---- web: a loopback form through structure_web ----------------------------------------------------------------------
def _browser():
    from neuroscifi.webcortex import browser
    return browser.BrowserRenderer(None).available()


BROWSER, BROWSER_REASON = _browser()


@pytest.mark.skipif(not BROWSER, reason=f"no browser for the web level here: {BROWSER_REASON}")
def test_web_a_loopback_form_is_filled_and_submitted(product, monkeypatch):
    from test_runner import FormServer
    from neuroscifi.nervous.policy import Policy
    # which level acts is asserted, so routing is fixed: learned routing explores the input level (0.10, seeded by the
    # random task id), whose type_text has no predicate of its own and reads `unknown`
    monkeypatch.setattr(loop, "DEFAULT_POLICY", Policy(routing="fixed"))
    p = product
    site = FormServer()
    try:
        assert p.nsf("grant", "web", f"127.0.0.1:{site.port}", "--loopback", "--up-to", "persistent") == 0
        task_id = orchestrator.submit(p.db, "Open the order form, fill in your name with Ada and place order",
                                      p.clock(), mode="act", origin="console")["id"]
        plan = {"intentions": [{"verb": "navigate", "object": "order form", "expect": [], "parameters": {}},
                               {"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}},
                               {"verb": "create", "object": "place order", "expect": [], "parameters": {}}],
                "goal": [{"p": "text_contains", "target": {"role": "status"}, "text": "Ordered 1 for Ada"}]}
        out = p.work(Scripted(plan, [
            [act(0, "go_to", None, {"origin": "127.0.0.1"})],
            lambda m: [act(1, "enter_text", handle(m, "Your name"), {"param": "name"})],
            lambda m: [act(2, "activate", handle(m, "Place order", "button"), None,
                           [{"p": "text_contains", "target": {"role": "status"}, "text": "Ordered 1"}])],
            [call("finish", summary="ordered")]]))
    finally:
        site.close()
    assert out["status"] == "completed", (out["result"], events(p.db, task_id))
    found = record.steps(p.db, out["result"]["action"]["episode"])
    assert [(s["level"], s["op"], s["verdict"]) for s in found] == [
        ("structure", "navigate", "pass"), ("structure", "fill", "pass"), ("structure", "click", "pass")]
    from neuroscifi.nervous.levels import structure_web
    assert structure_web.live_sessions() == []


# ---- service: an MCP fixture server through api_mcp, a `create` verb (ruling X1) -----------------------------------
@needs_sandbox
def test_service_an_mcp_tool_is_called_with_arguments_by_a_create_verb(product):
    p = product
    workspace = environments.workspace(p.path)
    workspace.mkdir(parents=True)
    shutil.copy(FIXTURES / "mcp_echo_server.py", workspace / "server.py")
    assert p.nsf("grant", "service", "echo", "--command", "python3 server.py", "--tool-risk", "echo=persistent",
                 "--up-to", "persistent") == 0
    task_id = orchestrator.submit(p.db, "Save hello through the echo tool", p.clock(), mode="act",
                                  origin="console")["id"]
    plan = {"intentions": [{"verb": "create", "object": "echo tool", "expect": [], "parameters": {"text": "hello"}}],
            "goal": [{"p": "field_equals", "path": "echo", "value": "hello"}]}
    out = p.work(Scripted(plan, [lambda m: [act(0, "call", handle(m, "echo.echo", "tool"), {"text": '{"text": "hello"}'},
                                                [{"p": "field_equals", "path": "echo", "value": "hello"}])],
                                 [call("finish", summary="saved")]]))
    # R-12: the goal is the echo tool's own answer (no other operation read it back): done, not independently checked
    assert out["status"] == "partial", (out["result"], events(p.db, task_id))
    assert [c["evidence"] for c in out["result"]["action"]["checked"]] == ["acknowledged"]
    (step,) = record.steps(p.db, out["result"]["action"]["episode"])
    assert (step["op"], step["risk"], step["verdict"]) == ("mcp_call", "persistent", "pass")
    intention = json.loads(step["intention"]) if isinstance(step["intention"], str) else step["intention"]
    assert intention["verb"] == "create"


# ---- phone: a family E world through the phone level (ruling X3, R-11), no phone ------------------------------------
def test_phone_a_family_e_world_is_changed_through_the_phone_level(product, monkeypatch):
    """The product's registry gives the mobile providers for a package grant; here their runner is the family E
    world's public `shell(argv)` (tests/nervous/test_mobile_level.WorldAdb), since no phone is wired into the product's
    context (the deploy's practice phone is reached by `nsf services start phone`, not by the runner)."""
    from neuroscifi.acceptance.nervous.worlds import phone as family_e
    from neuroscifi.nervous import levels
    from neuroscifi.nervous.levels import mobile
    from test_mobile_level import WorldAdb, _dump_node
    p = product
    real = levels.providers
    with family_e.PhoneWorld(12, app="settings", theme="device", skin="standard") as world:
        spec = world.grant_spec()[0]
        adb = WorldAdb(world, spec["serial"])

        def bound(cls):
            def make(context=None):
                return cls(dict(context or {}, adb_runner=adb))
            make.level, make.environments = cls.level, cls.environments
            return make
        phones = (mobile.MobileInput, mobile.MobileCli)
        monkeypatch.setattr(levels, "providers", lambda: [f for f in real() if f not in phones and not (
            getattr(f, "environments", ()) == ("mobile",))] + [bound(c) for c in phones])
        assert p.nsf("grant", "mobile", spec["scope"], "--up-to", "persistent", "--local-only") == 0
        task_id = orchestrator.submit(p.db, "Set the device name to kitchen phone", p.clock(), mode="act",
                                      origin="console")["id"]
        plan = {"intentions": [{"verb": "edit", "object": "Device name", "expect": [],
                                "parameters": {"name": "kitchen phone"}}],
                "goal": [{"p": "value_equals", "target": {"role": "textbox", "name": "Device name"},
                          "value": "kitchen phone"}]}
        out = p.work(Scripted(plan, [lambda m: [act(0, "enter_text", handle(m, "Device name"), {"param": "name"})],
                                     [call("finish", summary="named")]]))
        assert _dump_node(world, "hint", "Device name").get("text") == "kitchen phone"   # the world's own state
    assert out["status"] == "completed", (out["result"], events(p.db, task_id))
    (step,) = record.steps(p.db, out["result"]["action"]["episode"])
    assert (step["level"], step["op"], step["verdict"]) == ("input", "type_text", "pass")
