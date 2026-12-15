"""nervous/runner.py end to end (NERVOUS SPEC 10.3, 8.3, 11.1, 12; AMENDMENTS D3, E2) with a scripted gateway (no model
server is called) and the real levels: (a) a files workspace through `levels.cli` (rename, create, organise), each
verified by the independent file read; (b) a loopback web form through `structure_web` (headless Chromium; skipped
with the reason when there is none); (c) an MCP call through `api_mcp` with the fixture server (bwrap; skipped with the
reason when there is no working sandbox). Each ends `verified` with an episode, its steps, updated routes and a
report; then the claim's fences, the daily cap, the crash during an action (D3) and the resume."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import threading

import pytest

from nervous_loopkit import Clock, Scripted, act, act_task, call, events, grant, handle, individual, rows, run
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import authority, environments, levels, record, runner
from neuroscifi.nervous.levels import cli, sandbox
from neuroscifi.nervous.policy import Policy
from neuroscifi.webcortex import browser, state

FIXTURES = Path(__file__).parent / "fixtures"
BROWSER, BROWSER_REASON = browser.BrowserRenderer(None).available()
SANDBOX_REASON = sandbox.available()


@pytest.fixture
def world(tmp_path):
    db, path = individual(tmp_path)
    ws = tmp_path / "ws"
    ws.mkdir()
    try:
        yield db, path, ws
    finally:
        db.close()


def files_grant(db, ws, risk="persistent"):
    return grant(db, environment="files", scope_value=str(ws), risk_max=risk)


def assert_verified(db, task_id, *, steps, channel="independent"):
    task = state.task(db, task_id)
    assert task["status"] == "completed", (task["result"], events(db, task_id))
    action = task["result"]["action"]
    assert action["outcome"] == "verified" and action["channel"] == channel and action["steps"] == steps
    episode = record.episode(db, action["episode"])
    assert episode["outcome"] == "verified" and episode["task_id"] == task_id and episode["steps"] == steps
    found = record.steps(db, action["episode"])
    assert len(found) == steps and all(s["result"] == "performed" and s["verdict"] == "pass" for s in found)
    assert rows(db, "nervous_routes"), "routes were updated"
    assert db.execute("SELECT count(*) FROM nervous_percepts").fetchone()[0] >= 2
    assert task["lease_holder"] is None and task["finished_at"] is not None
    kinds = [k for k, _ in events(db, task_id)]
    assert kinds[0] == "started" and kinds[-1] == "completed"
    assert not {"prediction", "prediction_error", "finding"} & set(kinds)
    return task, episode, found


# ---- (a) files through levels.cli --------------------------------------------------------------------------------
def test_files_rename_end_to_end(world):
    db, path, ws = world
    (ws / "notes.txt").write_text("hello")
    files_grant(db, ws)
    task_id = act_task(db, "Rename notes.txt to ideas.txt")
    plan = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                            "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
            "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}
    gateway = Scripted(plan, [lambda m: [act(0, "move", handle(m, "notes.txt"))], [call("finish", summary="done")]])
    run(db, path, task_id, gateway)
    task, episode, found = assert_verified(db, task_id, steps=1)
    assert (ws / "ideas.txt").read_text() == "hello" and not (ws / "notes.txt").exists()
    assert found[0]["op"] == "move_path" and found[0]["level"] == "cli" and found[0]["channel"] == "independent"
    assert episode["verbs"] == ["organize"] and episode["model_calls"] == 3
    assert task["result"]["answer"][0]["text"].startswith("Your Neuro agent did what was asked and checked")
    assert [r["level"] for r in rows(db, "nervous_routes")] == ["cli", "cli"]       # the class row and '*'
    assert {r["env_class"] for r in rows(db, "nervous_routes")} == {"*", episode["env_class"]}
    plan_request = gateway.requests[0]
    sent = json.loads(plan_request["messages"][1]["content"])
    assert set(sent) == {"objective", "environment", "controls_by_role"}          # A5: the objective alone
    assert plan_request["purpose"] == "nervous_plan" and plan_request["max_tokens"] == 800
    assert gateway.requests[1]["purpose"] == "nervous_step" and gateway.requests[1]["max_tokens"] == 400


def test_the_tasks_usage_counts_every_model_call_up_to_the_end(world):
    """Lane V1 (live model): a task whose plan was rejected twice showed one model call and the first call's tokens
    in its row, because the usage was written before each call and not at the end; the episode had both. The row's
    usage now counts every call the run made."""
    db, path, ws = world
    files_grant(db, ws)
    task_id = act_task(db, "Rename notes.txt to done.txt")
    unsaid = {"intentions": [{"verb": "organize", "object": "the quarterly ledger", "expect": [], "parameters": {}}],
              "goal": []}                                              # words the request never says: rejected (b)
    gateway = Scripted(unsaid, tokens=(10, 5))
    out = run(db, path, task_id, gateway)
    assert out["result"]["action"]["reason"] == "no_plan" and gateway.plan_calls == 2
    episode = record.episode(db, out["result"]["action"]["episode"])
    assert (episode["model_calls"], episode["tokens"]) == (2, 30)
    usage = state.task(db, task_id)["usage"]
    usage = json.loads(usage) if isinstance(usage, str) else usage
    assert (usage["model_calls"], usage["tokens"]) == (2, 30)


def test_files_create_end_to_end(world):
    db, path, ws = world
    files_grant(db, ws)
    task_id = act_task(db, "Create todo.txt with the text buy milk")
    plan = {"intentions": [{"verb": "create", "object": "todo.txt", "expect": [],
                            "parameters": {"path": "todo.txt", "text": "buy milk"}}],
            "goal": [{"p": "file_contains", "path": "todo.txt", "text": "buy milk"}]}
    gateway = Scripted(plan, [[act(0, "write", None, {"param": "text"})], [call("finish", summary="written")]])
    run(db, path, task_id, gateway)
    _task, _episode, found = assert_verified(db, task_id, steps=1)
    assert (ws / "todo.txt").read_text() == "buy milk"
    args = found[0]["args"]
    assert args["value"] == {"source": "param", "ref": "text"} and "buy milk" not in json.dumps(args)


def test_files_organise_end_to_end(world):
    db, path, ws = world
    (ws / "old.txt").write_text("x")
    files_grant(db, ws)
    task_id = act_task(db, "Make a folder called archive and move old.txt to archive/old.txt")
    plan = {"intentions": [{"verb": "create", "object": "folder archive", "expect": [],
                            "parameters": {"path": "archive"}},
                           {"verb": "organize", "object": "old.txt", "expect": [],
                            "parameters": {"path": "old.txt", "to": "archive/old.txt"}}],
            "goal": [{"p": "file_exists", "path": "archive/old.txt"}, {"p": "file_absent", "path": "old.txt"}]}
    gateway = Scripted(plan, [[act(0, "make_dir")], lambda m: [act(1, "move", handle(m, "old.txt"))],
                              [call("finish", summary="filed")]])
    run(db, path, task_id, gateway)
    _task, episode, found = assert_verified(db, task_id, steps=2)
    assert (ws / "archive" / "old.txt").exists() and [s["op"] for s in found] == ["make_dir", "move_path"]
    assert episode["verbs"] == ["create", "organize"]


# ---- (b) a loopback web form through structure_web -------------------------------------------------------------
class FormServer:
    def __init__(self):
        body = (FIXTURES / "web" / "form.html").read_bytes()

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *args):
                pass

            def do_GET(self):
                data = body if self.path.split("?")[0] in ("/", "/form.html") else b""
                self.send_response(200 if data else 404)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()


@pytest.mark.skipif(not BROWSER, reason=f"no browser for the web level here: {BROWSER_REASON}")
def test_web_form_end_to_end(world):
    db, path, _ws = world
    server = FormServer()
    try:
        grant(db, environment="web", scope_value=f"127.0.0.1:{server.port}", loopback=True, risk_max="persistent")
        task_id = act_task(db, "Open the order form, fill in your name with Ada and place order", ceiling="outward")
        plan = {"intentions": [{"verb": "navigate", "object": "order form", "expect": [], "parameters": {}},
                               {"verb": "edit", "object": "your name", "expect": [], "parameters": {"name": "Ada"}},
                               {"verb": "create", "object": "place order", "expect": [], "parameters": {}}],
                "goal": [{"p": "text_contains", "target": {"role": "status"}, "text": "Ordered 1 for Ada"}]}
        gateway = Scripted(plan, [
            [act(0, "go_to", None, {"origin": "127.0.0.1"})],
            lambda m: [act(1, "enter_text", handle(m, "Your name"), {"param": "name"})],
            lambda m: [act(2, "activate", handle(m, "Place order", "button"), None,
                           [{"p": "text_contains", "target": {"role": "status"}, "text": "Ordered 1"}])],
            [call("finish", summary="ordered")]])
        run(db, path, task_id, gateway, policy=Policy(routing="fixed"))      # the structure level, not sampled
        # R-12: each step's fresh look at the page is another operation than its act: a read-back
        _task, _episode, found = assert_verified(db, task_id, steps=3, channel="independent")
        assert [s["op"] for s in found] == ["navigate", "fill", "click"]
        assert {s["level"] for s in found} == {"structure"}
        from neuroscifi.nervous.levels import structure_web
        assert structure_web.live_sessions() == []                                 # closed with the task
    finally:
        server.close()


# ---- (c) an MCP call through api_mcp ---------------------------------------------------------------------------
@pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: {SANDBOX_REASON} "
                                                       "(the CI runner has none; decision D-N12)")
def test_mcp_call_end_to_end(world):
    db, path, _ws = world
    workspace = environments.workspace(path)
    workspace.mkdir(parents=True)
    shutil.copy(FIXTURES / "mcp_echo_server.py", workspace / "server.py")
    # ruling X1 (lane N5b): a `create` verb calls a tool with arguments under a persistent ceiling; neither the
    # `communicate` verb nor an outward ceiling is needed when the owner gave the tool's risk
    grant(db, environment="service", scope_kind="mcp_server", scope_value="echo", risk_max="persistent",
          command=["python3", "server.py"], tool_risks={"echo": "observe"}, budget={"outward_per_day": 2})
    task_id = act_task(db, "Save hello through the echo tool", ceiling="persistent")
    plan = {"intentions": [{"verb": "create", "object": "echo tool", "expect": [],
                            "parameters": {"text": "hello"}}],
            "goal": [{"p": "field_equals", "path": "echo", "value": "hello"}]}
    gateway = Scripted(plan, [lambda m: [act(0, "call", handle(m, "echo.echo", "tool"), {"text": '{"text": "hello"}'},
                                             [{"p": "field_equals", "path": "echo", "value": "hello"}])],
                              [call("finish", summary="sent")]])
    run(db, path, task_id, gateway)
    # R-12: the goal rests on the echo tool's own answer to the one call that was the act: done, not independently
    # checked (the task ends `partial`, its episode `unverified`)
    task = state.task(db, task_id)
    action = task["result"]["action"]
    assert (task["status"], action["outcome"], action["channel"]) == ("partial", "unverified", "same_channel")
    assert [c["evidence"] for c in action["checked"]] == ["acknowledged"]
    assert "the result was not checked another way" in task["result"]["answer"][0]["text"]
    found = record.steps(db, action["episode"])
    assert len(found) == 1 and found[0]["verdict"] == "pass"
    assert found[0]["op"] == "mcp_call" and found[0]["args"]["tool"] == "echo"
    assert found[0]["args"]["value"] == {"source": "text", "ref": None, "chars": 17}
    assert authority.rank(found[0]["risk"]) <= authority.rank("persistent")


@pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: {SANDBOX_REASON} "
                                                       "(the CI runner has none; decision D-N12)")
def test_mcp_call_of_a_tool_the_grant_does_not_describe_is_refused_and_says_how_to_allow_it(world):
    db, path, _ws = world
    workspace = environments.workspace(path)
    workspace.mkdir(parents=True)
    shutil.copy(FIXTURES / "mcp_echo_server.py", workspace / "server.py")
    # owner decision D-P5 (2026-12-14): the same grant as above without the echo tool's risk; the tool then counts
    # as irreversible, above the request's ceiling, whatever its name or what the server says of it
    grant(db, environment="service", scope_kind="mcp_server", scope_value="echo", risk_max="persistent",
          command=["python3", "server.py"], budget={"outward_per_day": 2})
    task_id = act_task(db, "Save hello through the echo tool", ceiling="persistent")
    plan = {"intentions": [{"verb": "create", "object": "echo tool", "expect": [],
                            "parameters": {"text": "hello"}}],
            "goal": [{"p": "text_contains", "target": "page", "text": "hello was saved"}]}   # fails, not unknown
    gateway = Scripted(plan, [lambda m: [act(0, "call", handle(m, "echo.echo", "tool"), {"text": '{"text": "hello"}'},
                                             [{"p": "field_equals", "path": "echo", "value": "hello"}])],
                              [call("finish", summary="not allowed")]])
    run(db, path, task_id, gateway)
    task = state.task(db, task_id)
    action = task["result"]["action"]
    assert (action["outcome"], action["reason"]) == ("refused", "tool_risk_unstated")
    assert "foresight" not in action                         # foresight's mode is absent (off): nothing of it ran
    text = task["result"]["answer"][0]["text"]
    assert "has no risk stated in your permission" in text and "--tool-risk TOOL=RISK" in text, text
    found = record.steps(db, action["episode"])
    assert [(s["op"], s["decision"], s["refusal"], s["risk"]) for s in found] == \
        [("mcp_call", "refused", "risk_above_objective", "irreversible")]
    from neuroscifi.nervous import explain
    _value, lines = explain.explain(db, task_id, Clock()())
    assert any("refused: the service's tool has no risk stated" in line for line in lines), lines


@pytest.mark.skipif(SANDBOX_REASON is not None, reason=f"no working bwrap sandbox on this machine: {SANDBOX_REASON} "
                                                       "(the CI runner has none; decision D-N12)")
def test_a_tool_stated_on_another_grant_of_the_same_server_is_not_said_to_be_unstated(world):
    db, path, _ws = world
    workspace = environments.workspace(path)
    workspace.mkdir(parents=True)
    shutil.copy(FIXTURES / "mcp_echo_server.py", workspace / "server.py")
    # two grants on one server, the second stating the tool irreversible; the task's place is the first, which states
    # nothing: the authority classified the call under both and saw its risk stated, so the refusal is the ordinary one
    first = grant(db, environment="service", scope_kind="mcp_server", scope_value="echo", risk_max="persistent",
                  command=["python3", "server.py"], budget={"outward_per_day": 2})
    grant(db, environment="service", scope_kind="mcp_server", scope_value="echo", risk_max="irreversible",
          command=["python3", "server.py"], tool_risks={"echo": "irreversible"}, budget={"outward_per_day": 2})
    task_id = act_task(db, "Save hello through the echo tool", ceiling="persistent", grant=first)
    plan = {"intentions": [{"verb": "create", "object": "echo tool", "expect": [],
                            "parameters": {"text": "hello"}}],
            "goal": [{"p": "text_contains", "target": "page", "text": "hello was saved"}]}
    gateway = Scripted(plan, [lambda m: [act(0, "call", handle(m, "echo.echo", "tool"), {"text": '{"text": "hello"}'},
                                             [{"p": "field_equals", "path": "echo", "value": "hello"}])],
                              [call("finish", summary="not allowed")]])
    run(db, path, task_id, gateway)
    action = state.task(db, task_id)["result"]["action"]
    assert (action["outcome"], action["reason"]) == ("refused", "risk_above_objective")
    assert "has no risk stated" not in state.task(db, task_id)["result"]["answer"][0]["text"]


# ---- the claim ---------------------------------------------------------------------------------------------------
def test_claim_fences_and_finished_tasks_stay_finished(world):
    db, path, ws = world
    files_grant(db, ws)
    task_id = act_task(db, "Rename a.txt to b.txt")
    with store.write(db):
        state.update_task(db, task_id, Clock()(), lease_holder="other:1:1", lease_expires_at=Clock()() + 60)
    with pytest.raises(Conflict):
        run(db, path, task_id, Scripted({}))
    with store.write(db):
        state.update_task(db, task_id, Clock()(), status="failed", lease_holder=None, lease_expires_at=None)
    assert run(db, path, task_id, Scripted({}), resume=True)["status"] == "failed"      # never queued again (D3)


def test_origin_not_granted_and_no_grant_are_refused_with_a_question(world):
    db, path, ws = world
    task_id = act_task(db, "Rename a.txt to b.txt", origin="mcp")
    out = run(db, path, task_id, Scripted({}))
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "origin_not_granted"
    task_id = act_task(db, "Rename a.txt to b.txt")
    out = run(db, path, task_id, Scripted({}))
    assert out["result"]["action"]["outcome"] == "refused" and out["result"]["action"]["reason"] == "no_grant"
    question = db.execute("SELECT question FROM pending WHERE scope=?", (f"web:action:{task_id}",)).fetchall()
    assert len(question) == 1 and question[0][0].startswith("Your Neuro agent was asked to act")
    assert out["error"] == "refused: no_grant"                        # what lane N7's explain reads


def test_a_refusal_over_the_question_limit_ends_with_the_reason_and_no_question(world):
    db, path, _ws = world
    from nervous_loopkit import QUESTION_LIMIT
    ids = [act_task(db, f"Rename a{i}.txt to b.txt") for i in range(QUESTION_LIMIT + 1)]
    outs = [run(db, path, task_id, Scripted({})) for task_id in ids]
    assert all(o["result"]["action"]["reason"] == "no_grant" and o["status"] == "failed" for o in outs)
    open_now = db.execute("SELECT count(*) FROM pending WHERE scope LIKE 'web:action:%'").fetchone()[0]
    assert open_now == QUESTION_LIMIT
    assert outs[-1]["result"]["answer"][0]["text"] == (
        f"Your Neuro agent did not do what was asked (Rename a{QUESTION_LIMIT}.txt to b.txt) because no permission "
        "covers that place. Nothing was changed.")                                     # S2b: what, in its words


def test_daily_cap_fails_the_task_and_never_holds_it(world):
    db, path, ws = world
    files_grant(db, ws)
    from neuroscifi.nervous import config
    with store.write(db):
        config.write_row(db, config.NervousConfig(daily_tasks=1), Clock()(), by="owner_cli")
    first = act_task(db, "Rename a.txt to b.txt")
    with store.write(db):
        state.update_task(db, first, Clock()(), started_at=Clock()())
    task_id = act_task(db, "Rename a.txt to b.txt")
    out = run(db, path, task_id, Scripted({}))
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "budget_day"


# ---- D3: a crash during an action -------------------------------------------------------------------------------
class Crash(BaseException):
    """The worker process dying in the middle of an operation."""


def crashing_cli(performed):
    class CrashingCli(cli.CliProvider):
        def perform(self, op, env, *, stop):
            performed.append(op.kind)
            raise Crash()
    return CrashingCli


def test_crash_during_a_lasting_action_ends_the_task_on_resume_and_never_reruns_it(world):
    db, path, ws = world
    (ws / "notes.txt").write_text("x")
    files_grant(db, ws)
    task_id = act_task(db, "Rename notes.txt to ideas.txt")
    plan = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                            "parameters": {"path": "notes.txt", "to": "ideas.txt"}}], "goal": []}
    performed = []
    with pytest.raises(Crash):
        run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "notes.txt"))]]),
            factories=[crashing_cli(performed)])
    episode = state.task(db, task_id)["checkpoint"]["episode"]
    step = record.steps(db, episode)[0]
    assert step["result"] == "performing" and step["risk"] == "persistent"          # committed before perform
    later = Clock(Clock()() + runner.LEASE_SECONDS + 1)                               # the lease expired
    gateway = Scripted(plan, [lambda m: [act(0, "move", handle(m, "notes.txt"))]])
    out = run(db, path, task_id, gateway, clock=later, resume=True, factories=[crashing_cli(performed)])
    assert out["status"] == "failed" and out["result"]["action"]["reason"] == "interrupted_action"
    assert performed == ["move_path"] and gateway.requests == []                    # never re-planned or re-run
    assert record.steps(db, episode)[0]["result"] == "performing"                    # the honest unknown stays
    assert db.execute("SELECT count(*) FROM pending WHERE scope=?", (f"web:action:{task_id}",)).fetchone()[0] == 1
    assert record.episode(db, episode)["reason"] == "interrupted_action"


def test_resume_continues_from_the_last_verified_step(world):
    db, path, ws = world
    (ws / "a.txt").write_text("a")
    (ws / "c.txt").write_text("c")
    files_grant(db, ws)
    task_id = act_task(db, "Rename a.txt to b.txt and c.txt to d.txt")
    plan = {"intentions": [{"verb": "organize", "object": "a.txt", "expect": [],
                            "parameters": {"path": "a.txt", "to": "b.txt"}},
                           {"verb": "organize", "object": "c.txt", "expect": [],
                            "parameters": {"path": "c.txt", "to": "d.txt"}}],
            "goal": [{"p": "file_exists", "path": "b.txt"}, {"p": "file_exists", "path": "d.txt"}]}

    class Stops(Exception):
        pass

    def die(messages):
        raise Stops()                    # the worker dies between two steps (after step 1 was verified)
    with pytest.raises(Stops):
        run(db, path, task_id, Scripted(plan, [lambda m: [act(0, "move", handle(m, "a.txt"))], die]))
    gateway = Scripted(plan, [lambda m: [act(1, "move", handle(m, "c.txt"))], [call("finish", summary="ok")]])
    out = run(db, path, task_id, gateway, clock=Clock(Clock()() + runner.LEASE_SECONDS + 1), resume=True)
    assert out["status"] == "completed", out["result"]
    assert gateway.plan_calls == 0 and [s["op"] for s in record.steps(db, out["result"]["action"]["episode"])] == \
        ["move_path", "move_path"]
    assert [k for k, _ in events(db, task_id)].count("resumed") == 1


def test_one_environment_builder_for_every_scope(world):
    db, path, ws = world
    from neuroscifi.nervous import authority, places
    ids = {"files": files_grant(db, ws),
           "web": grant(db, environment="web", scope_value="127.0.0.1:8000", loopback=True, risk_max="observe"),
           "mcp": grant(db, environment="service", scope_kind="mcp_server", scope_value="echo", risk_max="observe",
                        command=["python3", "server.py"], tool_risks={"echo": "observe"})}
    by_id = {g.id: g for g in authority.load(db)}
    files = places.environment(by_id[ids["files"]], path)
    assert (files.kind, files.id, files.root) == ("files", f"files:{ids['files']}", str(ws))
    assert "trash" not in files.detail and files.detail["network"] == 0 and files.detail["live_session"] == 0
    web = places.environment(by_id[ids["web"]])
    assert web.detail["domain"] == "127.0.0.1:8000" and web.detail["loopback"] == 1 and web.root is None
    mcp = places.environment(by_id[ids["mcp"]], path)
    assert mcp.id == "service:echo" and mcp.detail["server"] == "echo" and mcp.root is None   # no workspace yet
    assert mcp.detail["tool_risks"] == {"echo": "observe"} and mcp.detail["secrets"] == []


def test_providers_are_found_through_the_registry():
    assert any(f is cli.CliProvider for f in levels.providers())
