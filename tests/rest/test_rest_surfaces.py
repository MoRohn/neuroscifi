"""O1: each surface where a person interacts says so once to Rest (rest/observe.py touch), and machine traffic never
does. One positive and one negative case for every write site of the observation table. Rest off: nothing is written."""
from contextlib import closing
import json
from pathlib import Path
import sys
import threading
import time
from http.client import HTTPConnection

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import restkit  # noqa: E402
from neuroscifi.console import server as console  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.rest import config, observe, run  # noqa: E402
from neuroscifi.webcortex import mcp, state  # noqa: E402
from test_pocket_research import Spark, submit  # noqa: E402

TOKEN = "surfaces-session-token"


def turn(path, **fields):
    with closing(store.connect(path)) as db, store.write(db):
        config.write_row(db, config.RestConfig(**{"enabled": True} | fields), time.time(), by="owner:cli")


def marks(path):
    with closing(store.connect(path)) as db:
        return {(k["person"], k["modality"]) for k in observe.marks(db)}


def tables(path):
    with closing(store.connect(path)) as db:
        return {t: db.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
                for t in ("rest_marks", "rest_gaps", "rest_watch")}


EMPTY = {"rest_marks": 0, "rest_gaps": 0, "rest_watch": 0}


@pytest.fixture(autouse=True)
def clocks(monkeypatch):
    machine = restkit.Machine(time.time())
    monkeypatch.setattr(run, "moment", lambda clock=None: machine())
    return machine


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "individual.sqlite"
    store.create(path, time.time()).close()
    return path


# ---- the call itself --------------------------------------------------------------------------------------------------

def test_touch_writes_one_mark_and_no_text_and_only_when_rest_is_on(individual, clocks):
    with closing(store.connect(individual)) as db:
        observe.touch(db, "owner", "typed")
    assert tables(individual) == EMPTY
    turn(individual, enabled=False)
    with closing(store.connect(individual)) as db:
        observe.touch(db, "owner", "typed")
    assert tables(individual) == EMPTY
    turn(individual)
    with closing(store.connect(individual)) as db:
        observe.touch(db, "owner", "typed")
        observe.touch(db, "owner", "typed")
        assert observe.marks(db) == [{"person": "owner", "modality": "typed", "at": clocks.now, "mono": clocks.mono,
                                      "boot": clocks.boot}]


def test_a_touch_ends_the_gap_at_once_for_admission(individual, clocks):
    """A running period asks admit between ticks, and admit reads the watch's gap start."""
    turn(individual)
    with closing(store.connect(individual)) as db:
        observe.put_watch(db, boot=clocks.boot, mono=clocks.mono, boottime=clocks.boottime, gap_mono=1.0,
                          uncertain="", next_mono=9e9, backoff=3, utc_offset=0)
        observe.touch(db, "owner", "typed")
        seen = observe.watch(db)
    assert (seen["gap_mono"], seen["next_mono"], seen["backoff"]) == (clocks.mono, clocks.mono, 0)


def test_a_touch_never_raises_into_the_request(individual, caplog):
    turn(individual)
    db = store.connect(individual)
    db.close()
    observe.touch(db, "owner", "typed")
    assert "typed" not in caplog.text


# ---- the console ------------------------------------------------------------------------------------------------------

@pytest.fixture
def desk(individual):
    srv = console.ConsoleServer(individual, 0, token=TOKEN)
    threading.Thread(target=srv.serve_forever, daemon=True).start()

    def call(method, path, body=None):
        c = HTTPConnection("127.0.0.1", srv.server_port, timeout=10)
        data = None if body is None else json.dumps(body).encode()
        c.request(method, path, data, {"Authorization": "Bearer " + TOKEN, "Content-Type": "application/json",
                                       "Host": f"127.0.0.1:{srv.server_port}"})
        response = c.getresponse()
        response.read()
        c.close()
        return response.status

    yield call
    srv.shutdown()
    srv.server_close()


def test_a_console_post_is_the_owner_at_the_desk(desk, individual):
    turn(individual)
    desk("POST", "/api/sleep/pause", {})
    assert marks(individual) == {("owner", "typed")}


@pytest.mark.parametrize("method,path,body", [
    ("GET", "/api/pending", None), ("GET", "/api/web/status", None), ("GET", "/api/sleep", None),
    ("POST", "/api/presence/scene", {}), ("POST", "/api/presence/expression", {}),
    ("POST", "/api/presence/meaning", {}), ("POST", "/api/phones/invite", {"renew": True}),
    ("POST", "/api/artifacts/artifact-" + "0" * 32 + "/image", {}),
    ("POST", "/api/artifacts/uploads/" + "0" * 32 + "/cancel", {}),
    ("POST", "/api/no/such/route", {}),
])
def test_what_the_console_page_sends_by_itself_is_nobody(desk, individual, method, path, body):
    turn(individual)
    desk(method, path, body)
    assert tables(individual) == EMPTY


def test_a_console_post_writes_nothing_with_rest_off(desk, individual):
    desk("POST", "/api/sleep/pause", {})
    assert tables(individual) == EMPTY


# ---- Pocket ------------------------------------------------------------------------------------------------------------

@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path)
    yield s
    s.close()


def phone(spark, own=False):
    status, reply = spark.req("pair", {"code": "invite"})
    assert status == 201
    if own:
        assert spark.server.store.own(spark.server.store.label(reply["key"]))
    return reply["key"]


def family(spark, token):
    with spark.owner() as db:
        return state.family_digest(db, spark.server.store.family(token))


def test_a_pocket_request_is_the_family_that_sent_it(spark):
    token = phone(spark)
    turn(spark.instance)
    assert spark.req("mute", {"channel": "sound"}, token)[0] == 200
    assert marks(spark.instance) == {(family(spark, token), "pocket")}


def test_the_owners_own_phone_is_the_owner(spark):
    token = phone(spark, own=True)
    turn(spark.instance)
    assert submit(spark, token, "Which plover nests here?")[0] == 201
    assert marks(spark.instance) == {("owner", "pocket")}


@pytest.mark.parametrize("route,body", [
    ("state", {}), ("episodes", {}), ("research_list", {}), ("research_resume", {}), ("self_status", {}),
    ("talk_state", {}), ("presence", {}), ("push", {"action": "status"}),
    ("push", {"action": "subscribe", "endpoint": "https://push.example/x"}), ("node_enrol", {"action": "status"}),
    ("save", {"id": "00000000-0000-4000-8000-000000000001", "channel": "sound", "value": "soft", "learn": True}),
])
def test_what_pocket_sends_by_itself_is_nobody(spark, route, body):
    token = phone(spark, own=True)
    turn(spark.instance)
    spark.req(route, body, token)
    assert tables(spark.instance) == EMPTY


def test_an_unpaired_caller_is_nobody(spark):
    turn(spark.instance)
    assert spark.req("mute", {"channel": "sound"}, "not-a-paired-key")[0] == 403
    assert tables(spark.instance) == EMPTY


def test_a_pocket_request_writes_nothing_with_rest_off(spark):
    token = phone(spark, own=True)
    assert spark.req("mute", {"channel": "sound"}, token)[0] == 200
    assert submit(spark, token, "Which plover nests here?")[0] == 201
    assert tables(spark.instance) == EMPTY


def test_unpairing_leaves_no_timing_behind(spark):
    token = phone(spark)
    turn(spark.instance)
    assert spark.req("unpair", {}, token)[0] == 200
    assert tables(spark.instance) == EMPTY


# ---- MCP ----------------------------------------------------------------------------------------------------------------

def test_an_mcp_research_request_is_the_owners_tool(individual):
    turn(individual)
    mcp.Server(individual, log=sys.stderr).call("web_research", {"objective": "Which plover nests here?"})
    assert marks(individual) == {("owner", "tool")}


@pytest.mark.parametrize("name,args", [("self_status", {}), ("web_knowledge", {"topic": "plover"}),
                                       ("web_search", {"query": "plover"}), ("web_task", {"task_id": "0" * 32}),
                                       ("web_evidence", {"task_id": "0" * 32}), ("web_research", {"nonsense": 1})])
def test_reads_searches_and_refused_arguments_are_nobody(individual, name, args):
    """An agent that polls a task or searches by itself says nothing about where its owner is."""
    turn(individual)
    mcp.Server(individual, log=sys.stderr).call(name, args)
    assert tables(individual) == EMPTY


def test_an_mcp_call_writes_nothing_with_rest_off(individual):
    mcp.Server(individual, log=sys.stderr).call("web_research", {"objective": "Which plover nests here?"})
    assert tables(individual) == EMPTY


# ---- the command line ----------------------------------------------------------------------------------------------

@pytest.fixture
def terminal(monkeypatch):
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)


def test_a_command_typed_in_a_terminal_is_the_owner(individual, terminal, capsys):
    from neuroscifi import cli
    turn(individual)
    cli.main(["regulation", "--db", str(individual)])
    assert marks(individual) == {("owner", "typed")}


def test_a_command_without_db_is_the_setup_records_individual(individual, terminal, monkeypatch, tmp_path):
    turn(individual)
    record = tmp_path / "setup.json"
    record.write_text(json.dumps({"db": str(individual)}))
    record.chmod(0o600)
    monkeypatch.setattr("neuroscifi.setup_record.setup_record_path", lambda: record)
    observe.command(["quiet"], None)
    assert marks(individual) == {("owner", "typed")}


@pytest.mark.parametrize("argv", [
    ["web", "tick"], ["web", "work"], ["web", "mcp"], ["web", "searxng", "start"], ["sleep", "tick"],
    ["rest", "tick"], ["resources", "tick"], ["resources", "wake"], ["resources", "load"], ["start"], ["check"],
    ["acceptance"], ["sweep"], ["console"], ["pocket", "serve"], ["checkpoint", "rebuild"], [],
])
def test_system_commands_are_nobody(individual, terminal, argv):
    turn(individual)
    observe.command(argv, str(individual))
    assert tables(individual) == EMPTY


def test_a_command_run_without_a_terminal_is_nobody(individual, monkeypatch):
    """A timer, a service or a script: no person typed it."""
    monkeypatch.setattr(sys.stdin, "isatty", lambda: False, raising=False)
    turn(individual)
    observe.command(["regulation"], str(individual))
    assert tables(individual) == EMPTY


def test_a_command_with_rest_off_leaves_the_file_as_it_was(individual, terminal):
    before = individual.read_bytes()
    observe.command(["regulation"], str(individual))
    assert individual.read_bytes() == before


def test_a_file_that_is_not_an_individual_is_left_alone(tmp_path, terminal, monkeypatch):
    import sqlite3
    monkeypatch.setattr("neuroscifi.setup_record.setup_record_path", lambda: tmp_path / "none.json")
    other = tmp_path / "pocket.sqlite"
    with closing(sqlite3.connect(other)) as db, db:
        db.execute("CREATE TABLE devices(key TEXT)")
    before = other.read_bytes()
    observe.command(["pocket", "own"], str(other))
    observe.command(["pocket", "own"], str(tmp_path / "missing.sqlite"))
    assert other.read_bytes() == before and not (tmp_path / "missing.sqlite").exists()
