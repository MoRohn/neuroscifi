"""Owner decision D-N7 (2026-12-10): actions stop needing the web switch (lane N21).

An action task needs a live grant and readable, not-halted nervous settings; web research on is no longer one of its
conditions. With web access off: the owner's ask that is an action is accepted (orchestrator.prepare), the worker runs
it (scheduler.work claims action tasks alone), and it is reported; every other ask is refused with web access's own
Conflict, exactly as before; without a grant nothing changes; halted, nothing runs. What stays as it was is tested
here with web access off: the privacy screen, family and MCP origins (D-N6), the closed model path of kind choice, the
refusals of authority.decide, and that an action task never reaches the research path.
"""
from dataclasses import replace
import re
import types
from pathlib import Path

import pytest

from nervous_loopkit import T0, Clock, Scripted, act, call, handle
from neuroscifi import cli, self_description
from neuroscifi.agent_words import words
from neuroscifi.console import server
from neuroscifi.dialogue import danger_help, turn
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import authority, cli as nervous_cli, config, intake, loop, status, vocab
from neuroscifi.webcortex import cli as web_cli, kind_choice, orchestrator, scheduler, state

RENAME = "Rename notes.txt to ideas.txt in my workspace"
RESEARCH = "Where does the okapi live?"
PLAN = {"intentions": [{"verb": "organize", "object": "notes.txt", "expect": [],
                        "parameters": {"path": "notes.txt", "to": "ideas.txt"}}],
        "goal": [{"p": "file_exists", "path": "ideas.txt"}, {"p": "file_absent", "path": "notes.txt"}]}
SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"


def _rename_model():
    return Scripted(PLAN, [lambda m: [act(0, "move", handle(m, "notes.txt"))], [call("finish", summary="renamed")]])


class Product:
    """One scratch individual with web access OFF, a clock every entry point reads, and the scripted model the loop
    is given in place of the individual's answer model (no model server is called)."""

    def __init__(self, tmp_path, monkeypatch, *, web=False):
        self.clock = Clock(T0 + 10)
        self.path = tmp_path / "i.sqlite"
        self.db = store.create(self.path, T0)
        state.set_config(self.db, {"enabled": web, "kind_choice": False}, T0)
        self.ws = tmp_path / "workspace"
        self.ws.mkdir()
        (self.ws / "notes.txt").write_text("hello")
        self.model = None
        monkeypatch.setattr(nervous_cli, "_now", self.clock)
        monkeypatch.setattr(loop, "gateway_for", lambda db, db_path, task_id: self.model)
        monkeypatch.setitem(web_cli.SERVICES_OPTIONS, "clock", self.clock)

    def nsf(self, *argv):
        return cli.main(["nervous", *argv, "--db", str(self.path)])

    def grant_workspace(self, risk="persistent"):
        assert self.nsf("grant", "files", str(self.ws), "--up-to", risk) == 0
        (g,) = authority.load(self.db)
        return g.id

    def console(self):
        return types.SimpleNamespace(db=self.db, now=self.clock(), path=self.path, server=None)

    def submit(self, objective=RENAME):
        """The console's own submit route (POST /api/web/tasks)."""
        return server._web_submit(self.console(), (), {}, {"objective": objective})

    def work(self, model=None):
        """The real worker loop, once: its own connection, its own services, until nothing is claimable."""
        self.model = model
        return scheduler.work(str(self.path), once=True, idle=False, clock=self.clock)

    def halt(self, on=True):
        loaded = config.load(self.db)
        with store.write(self.db):
            config.write_row(self.db, replace(loaded.config, halted=on), self.clock(), by="owner_cli")

    def task(self, task_id):
        return state.task(self.db, task_id)

    def queue_research(self):
        """A research task queued as if web access had been on (orchestrator.insert, no screen)."""
        with store.write(self.db):
            return orchestrator.insert(self.db, {"objective": RESEARCH, "mode": "quick_lookup", "proposed": False,
                                                 "origin": "console", "family": None, "parent": None,
                                                 "budget": {"max_steps": 1}, "initial": {}, "clamped": None,
                                                 "disclosure_authorized": False}, self.clock())


@pytest.fixture
def product(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    try:
        yield p
    finally:
        p.db.close()


def _no_model_choice(monkeypatch):
    def refuse(*a, **k):
        raise AssertionError("the model was asked to choose a kind")
    monkeypatch.setattr(kind_choice, "choose", refuse)


def _web_off_message(db):
    return state.disabled_message(state.closed_settings(db))


# ---- (a) web off + a grant: an action runs ---------------------------------------------------------------------------
def test_web_off_and_a_grant_a_files_task_runs_through_the_real_worker_and_is_reported(product, monkeypatch, capsys):
    p = product
    _no_model_choice(monkeypatch)
    p.grant_workspace()
    assert server._web_status(p.console(), (), {}, None)["actions"] is True
    research = p.queue_research()                       # queued while web access was on
    task = p.submit()
    assert task["mode"] == "act" and task["status"] == "queued" and task["choice"]["by"] == "rules", task
    model = _rename_model()
    out = p.work(model)
    assert [d["task_id"] for d in out["processed"]] == [task["id"]]          # the action alone: research waits
    offered = {t["function"]["name"] for r in model.requests for t in r.get("tools") or ()}
    assert offered == {"observe", "act", "finish"}                           # no research tool in an action task
    assert p.task(research)["status"] == "queued"
    done = p.task(task["id"])
    assert done["status"] == "completed", done
    assert (p.ws / "ideas.txt").read_text() == "hello" and not (p.ws / "notes.txt").exists()
    assert done["result"]["action"]["outcome"] == "verified"
    shown = server._web_task(p.console(), [task["id"]], {}, None)
    assert shown["result"]["answer"][0]["text"].startswith("Your Neuro agent did what was asked and checked")
    # what the owner reads: the status says actions do not need web research; no limit says they do
    assert p.nsf("status") == 0
    said = capsys.readouterr().out
    assert words(status.WEB_OFF) in said and "nothing acts until" not in said
    owner = self_description.build(p.db, p.path, p.clock(), scope="owner")
    assert owner["can"]["act"] and "actions" not in owner["can"]["limits"]


def test_web_off_and_a_grant_nsf_web_ask_runs_the_action_and_the_worker_says_so(product, monkeypatch, capsys):
    """The command line: `nsf web ask` submits and runs an action with web access off (its run no longer requires web
    access for an action), and `nsf web work` says it runs action tasks only."""
    p = product
    p.grant_workspace()
    task = orchestrator.submit(p.db, RENAME, p.clock(), origin="cli")
    assert task["mode"] == "act"
    p.model = _rename_model()
    out = web_cli._run_task(p.db, types.SimpleNamespace(db=str(p.path)), task["id"])
    assert out["status"] == "completed" and (p.ws / "ideas.txt").exists()
    research = types.SimpleNamespace(db=str(p.path))
    other = p.queue_research()
    with pytest.raises(Conflict, match=re.escape(_web_off_message(p.db))):
        web_cli._run_task(p.db, research, other)                              # research still needs it
    assert cli.main(["web", "work", "--once", "--db", str(p.path)]) == 0
    assert "only action tasks run until it is enabled" in capsys.readouterr().err
    assert state.task(p.db, other)["status"] == "queued"


# ---- (a, b) a research ask with web off is refused exactly as before ---------------------------------------------------
@pytest.mark.parametrize("granted", [True, False])
def test_web_off_a_research_ask_is_refused_as_before_with_or_without_a_grant(product, monkeypatch, granted):
    p = product
    _no_model_choice(monkeypatch)
    if granted:
        p.grant_workspace()
    before = p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
    for objective in (RESEARCH, "Rename the moon to Selene"):        # no granted place named: no action
        if objective == RESEARCH:
            with pytest.raises(Conflict) as refused:
                p.submit(objective)
            assert str(refused.value) == _web_off_message(p.db)
        else:           # Day 1 package 1: a request is never a search; without a model one true sentence, nothing queued
            assert p.submit(objective)["said"] == danger_help.where_to_turn(objective, turn.NO_MODEL_NO_WEB)
        with pytest.raises(Conflict, match=re.escape(_web_off_message(p.db))):
            orchestrator.submit(p.db, objective, p.clock(), origin="cli")
    assert p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == before


def test_web_off_and_no_grant_an_action_ask_is_refused_as_before_and_the_worker_waits(product, monkeypatch):
    p = product
    _no_model_choice(monkeypatch)
    assert server._web_status(p.console(), (), {}, None)["actions"] is False
    assert p.submit(RENAME)["said"] == danger_help.where_to_turn(RENAME, turn.NO_MODEL_NO_WEB)
    with pytest.raises(Conflict, match=re.escape(_web_off_message(p.db))):
        orchestrator.submit(p.db, RENAME, p.clock(), origin="cli")
    assert intake.actions_open(p.db, p.clock()) is False
    assert p.work() == {"processed": []}
    # a grant revoked: the same as none
    gid = p.grant_workspace()
    assert p.nsf("revoke", gid) == 0
    assert p.submit(RENAME)["said"] == danger_help.where_to_turn(RENAME, turn.NO_MODEL_NO_WEB)
    assert p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


# ---- halted: nothing runs --------------------------------------------------------------------------------------------
def test_web_off_and_halted_nothing_is_accepted_and_nothing_runs(product, monkeypatch):
    p = product
    p.grant_workspace()
    task = p.submit()
    assert task["mode"] == "act"
    p.halt()
    assert intake.actions_open(p.db, p.clock()) is False
    assert server._web_status(p.console(), (), {}, None)["actions"] is False
    before = p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
    assert p.submit("Rename ideas.txt to plans.txt in my workspace")["said"] == danger_help.where_to_turn(
        "Rename ideas.txt to plans.txt in my workspace", turn.NO_MODEL_NO_WEB)
    assert p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == before
    assert p.work(_rename_model()) == {"processed": []}
    assert p.task(task["id"])["status"] == "queued" and (p.ws / "notes.txt").exists()
    # damaged settings: inert, the same
    p.halt(False)
    with store.write(p.db):
        p.db.execute("UPDATE meta SET value='{not json' WHERE key='nervous'")
    assert intake.actions_open(p.db, p.clock()) is False and p.work() == {"processed": []}


# ---- what stays as it was, with web access off -----------------------------------------------------------------------
def test_web_off_the_privacy_screen_refuses_an_action_ask_as_with_web_on(tmp_path, monkeypatch):
    asks = "Rename notes.txt to jo@example.org.txt in my workspace"
    said = {}
    for web in (True, False):
        (tmp_path / str(web)).mkdir()
        p = Product(tmp_path / str(web), monkeypatch, web=web)
        try:
            p.grant_workspace()
            said[web] = p.submit(asks)
            with pytest.raises(ValidationError, match="private data"):
                orchestrator.submit(p.db, asks, p.clock(), origin="cli")
            assert p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0
        finally:
            p.db.close()
    assert said[False] == said[True] and said[False]["kind"] == "refused" and said[False]["kinds"] == ["email"]


@pytest.mark.parametrize("origin, family", [("pocket", "a" * 64), ("pocket-voice", "b" * 64), ("mcp", None),
                                            ("curiosity", None), ("monitor:1", None)])
def test_web_off_family_mcp_and_autonomous_origins_still_cannot_start_an_action(product, monkeypatch, origin, family):
    p = product
    _no_model_choice(monkeypatch)
    p.grant_workspace()                        # its origins: every grant origin, Pocket's too
    with pytest.raises(Conflict, match=re.escape(_web_off_message(p.db))):
        orchestrator.submit(p.db, RENAME, p.clock(), origin=origin, family=family)
    with pytest.raises(Conflict):
        orchestrator.submit(p.db, RENAME, p.clock(), mode="act", origin=origin, family=family)
    assert p.db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


def test_web_off_a_model_tool_still_cannot_start_an_action(product):
    """`nervous_offer=False` (the model tool `web_research`): refused with web access off, as before."""
    p = product
    p.grant_workspace()
    with pytest.raises(Conflict, match=re.escape(_web_off_message(p.db))):
        orchestrator.submit(p.db, RENAME, p.clock(), origin="cli", nervous_offer=False)


def test_the_model_path_of_kind_choice_stays_closed_and_the_refusals_are_unchanged():
    assert kind_choice.model_offers_act() is False
    assert vocab.REFUSALS == ("halted", "settings_unreadable", "cancelled", "no_grant", "grant_expired",
                              "device_not_granted", "origin_not_granted", "out_of_scope", "verb_not_in_plan",
                              "how_not_in_verb", "value_not_in_plan", "risk_above_verb", "risk_above_objective",
                              "risk_above_grant", "network_not_granted", "live_session_not_granted", "budget_task",
                              "budget_day", "level_unavailable", "sandbox_unavailable", "secret_unknown",
                              "secret_not_granted")
    decide = (SRC / "nervous" / "authority.py").read_text()                       # never reads web access
    assert not re.search(r"get_config|require_enabled|import state|webcortex import [^\n]*state", decide)


def test_web_off_a_refused_action_is_refused_for_the_same_reason_as_with_web_on(tmp_path, monkeypatch):
    seen = {}
    for web in (True, False):
        (tmp_path / str(web)).mkdir()
        p = Product(tmp_path / str(web), monkeypatch, web=web)
        try:
            p.grant_workspace(risk="observe")
            task = p.submit()
            assert task["mode"] == "act"
            p.work(_rename_model())
            done = p.task(task["id"])
            seen[web] = (done["status"], done["result"]["action"]["outcome"], done["result"]["action"]["reason"],
                         [list(r) for r in p.db.execute("SELECT decision, refusal, result FROM nervous_steps")])
        finally:
            p.db.close()
    assert seen[False] == seen[True]
    assert seen[False][3] == [["refused", "risk_above_grant", "not_performed"]]
    assert (tmp_path / "False" / "workspace" / "notes.txt").exists()


def test_an_action_task_never_reaches_the_research_path():
    """The worker's services carry the research fetcher and providers; no nervous module reads them, imports the
    research orchestration or the product's model tools (whose `web_research` queues research), so web research inside
    an action task stays off (the tools a task offers are pinned in the first test of this file)."""
    for path in sorted((SRC / "nervous").rglob("*.py")):
        text = path.read_text()
        assert not re.search(r"services\.(fetcher|registry|renderer|cache)\b", text), path
        assert not re.search(r"from \.+webcortex import [^\n]*\b(orchestrator|scheduler|discovery|reader)\b", text), path
        assert not re.search(r"inference\.tools import [^\n]*\bTOOLS\b|web_research|nervous_offer", text), path
