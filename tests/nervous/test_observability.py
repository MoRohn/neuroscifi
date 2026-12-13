"""What the owner can see of actions (NERVOUS SPEC 16, 19; lane N7): the Presence vocabularies are unchanged, the
readers of nervous/observe.py return only what the rows hold, `nsf nervous status`, `explain` (with `--trace`) and
`probe` work from the stored rows and the providers' own answers, and the import rules hold (observe imports only
config and vocab; the pinned modules reach it by a lazy literal import; since N17 no nervous module tolerates an
absent one with find_spec)."""
import ast
from contextlib import closing
import json
import os
from pathlib import Path

import pytest

from neuroscifi import cli as nsf
from neuroscifi.instance import store
from neuroscifi.nervous import cli as nervous_cli, explain, grants, observe, vocab
from neuroscifi.presence import aggregator
from neuroscifi.webcortex import orchestrator, state

import nervous_rowkit as kit

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "neuroscifi"
T0 = 1_800_000_000.0
NOW = T0 + 120

# The four Presence vocabularies at 470a70f7, copied: an action task says what it does in these words only (I4).
ACTIVITIES = ("idle", "listening", "interpreting", "reasoning", "planning", "searching", "reading", "analyzing",
              "verifying", "comparing", "learning", "consolidating", "predicting", "simulating", "executing",
              "generating", "responding", "waiting", "recovering", "resting")
SECONDARY = ("web_research", "tool_execution", "audio_streaming", "memory_retrieval", "evidence_verification",
             "knowledge_consolidation", "background_investigation", "device_sync")
CONDITIONS = ("healthy", "busy", "resource_constrained", "network_degraded", "disconnected", "recovering",
              "awaiting_permission", "error")
INTERACTIONS = ("user_speaking", "user_typing", "responding", "user_interruption", "tool_awaiting_confirmation",
                "autonomous_research", "voice_muted", "text_only", "background_task_completed")


def test_no_new_words():
    assert aggregator.ACTIVITIES == ACTIVITIES and aggregator.SECONDARY == SECONDARY
    assert aggregator.CONDITIONS == CONDITIONS and aggregator.INTERACTIONS == INTERACTIONS
    assert set(aggregator._NERVOUS_PHASE.values()) <= set(ACTIVITIES)
    assert set(aggregator._NERVOUS_DETAIL) <= set(ACTIVITIES)
    assert set(aggregator._NERVOUS_PHASE) <= set(vocab.LOOP_PHASES)


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, T0)) as db:
        state.set_config(db, {"enabled": True}, T0)
    notes = tmp_path / "Notes"
    notes.mkdir()
    db = store.connect(path)
    yield db, path, notes
    db.close()


def grant(db, notes, **kw):
    spec = {"environment": "files", "scope_kind": "path_prefix", "scope_value": str(notes), "risk_max": "persistent"}
    return grants.grant(db, spec | kw, T0 + 1, by="owner_cli")


def run(path, *words, json_out=False, capsys):
    code = nsf.main(["nervous", *words, "--db", str(path), *(["--json"] if json_out else [])])
    out = capsys.readouterr()
    return code, (json.loads(out.out) if json_out and code == 0 else out.out), out.err


# ---- the readers -----------------------------------------------------------------------------------------------------

def test_readers_say_nothing_without_a_grant(individual):
    db, _, _ = individual
    assert observe.act(db, NOW) is None and observe.figures(db, NOW) is None
    assert observe.today(db, NOW) == {"tasks": 0, "operations": 0, "passed": 0, "failed": 0, "unchecked": 0,
                                      "refused": 0, "performing": 0, "same_place": 0, "cut_off": 0, "ended": {}}
    assert observe.verified_step_rate(db) is None and observe.reliability(db) == {}
    assert observe.latest_act_task(db) is None and observe.acting(db) == 0


def test_readers_count_only_what_the_rows_hold(individual):
    db, _, notes = individual
    gid = grant(db, notes)
    verified, refused = kit.two_tasks(db, gid, T0 + 2)
    assert observe.today(db, NOW) == {"tasks": 2, "operations": 2, "passed": 2, "failed": 0, "unchecked": 0,
                                      "refused": 1, "performing": 0, "same_place": 0, "cut_off": 0, "ended": {}}
    assert observe.verified_step_rate(db) == 1.0
    kit.step(db, kit.EPISODE_R, 2, at=T0 + 70, verdict="fail", failed=[0], grant_id=gid)
    assert observe.verified_step_rate(db) == round(2 / 3, 4)
    assert observe.latest_act_task(db)["id"] == refused
    assert observe.question(db, refused)["resolved_at"] is None and observe.question(db, verified) is None
    assert [e["kind"] for e in observe.events(db, refused)] == ["started", "decision", "failed"]
    assert observe.usage(db, NOW) == {gid: {"tasks": 1, "operations": 2, "outward": 0}}
    tomorrow = NOW + 86_400
    assert observe.today(db, tomorrow)["tasks"] == 0 and observe.usage(db, tomorrow) == {}


def test_act_lists_at_most_twelve_environments_and_no_research_task(individual):
    db, path, notes = individual
    for i in range(14):
        (notes / str(i)).mkdir()
        grant(db, notes / str(i), risk_max="observe")
    value = observe.act(db, NOW)
    assert len(value["environments"]) == observe.ENVIRONMENTS_SHOWN == 12
    orchestrator.submit(db, "a research question", T0 + 3)
    assert observe.latest_act_task(db) is None and observe.acting(db) == 0


def test_observe_imports_only_config_and_vocab():
    tree = ast.parse((SRC / "nervous" / "observe.py").read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            names.add((node.level, node.module, tuple(a.name for a in node.names)))
        elif isinstance(node, ast.Import):
            names.update((0, a.name, ()) for a in node.names)
    inner = {n for n in names if n[0] > 0}
    assert inner == {(1, None, ("config", "vocab"))}, inner
    assert {n[1] for n in names if n[0] == 0} <= {"datetime", "json", "os", "__future__"}


@pytest.mark.parametrize("relative", ["presence/aggregator.py", "self_description.py", "internal_state.py"])
def test_the_pinned_modules_reach_observe_lazily_and_literally(relative):
    """R2/C2: nothing at module level imports the nervous package; inside a function only `from .nervous import
    observe`, a literal statement (never importlib, never find_spec)."""
    text = (SRC / relative).read_text()
    tree = ast.parse(text)
    for node in tree.body:
        if isinstance(node, ast.ImportFrom):
            assert "nervous" not in (node.module or ""), relative
    found = [n for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and "nervous" in (n.module or "")]
    assert all(n.level == 1 and n.module == "nervous" and [a.name for a in n.names] == ["observe"] for n in found)
    assert "find_spec" not in text and "import_module" not in text
    if relative == "presence/aggregator.py":
        assert not found        # Presence reads web_tasks and web_events itself


def test_find_spec_is_tolerated_nowhere_in_nervous():
    """N17: every module of CLI_MODULES is merged, so the nervous cli's tolerance of an absent one is gone too."""
    hits = [p.relative_to(SRC).as_posix() for p in (SRC / "nervous").rglob("*.py") if "find_spec" in p.read_text()]
    assert hits == []


def test_cli_modules_match_the_literal_imports():
    tree = ast.parse((SRC / "nervous" / "cli.py").read_text())
    (fn,) = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "_later_modules"]
    imported = [("neuroscifi.nervous." + (n.module + "." if n.module else "") + a.name)
                for n in ast.walk(fn) if isinstance(n, ast.ImportFrom) for a in n.names]
    assert imported == list(nervous_cli.CLI_MODULES)
    assert [m.__name__ for m in nervous_cli._later_modules()] == list(nervous_cli.CLI_MODULES)


# ---- the commands ----------------------------------------------------------------------------------------------------

def test_status_explain_probe_without_a_grant(individual, capsys, monkeypatch):
    db, path, _ = individual
    monkeypatch.setattr(nervous_cli, "_now", lambda: NOW)
    code, out, _ = run(path, "status", capsys=capsys)
    assert code == 0 and out.splitlines()[0] == "No grant: your Neuro agent does not act anywhere."
    code, out, _ = run(path, "explain", capsys=capsys)
    assert code == 0 and out == explain.NO_TASK + "\n"
    code, value, _ = run(path, "probe", json_out=True, capsys=capsys)
    assert code == 0 and [v["provider"] for v in value] == ["sandbox"]


def test_status_and_explain_of_two_tasks(individual, capsys, monkeypatch):
    db, path, notes = individual
    monkeypatch.setattr(nervous_cli, "_now", lambda: NOW)
    gid = grant(db, notes)
    verified, refused = kit.two_tasks(db, gid, T0 + 2)
    code, out, _ = run(path, "status", capsys=capsys)
    assert code == 0
    assert "Your Neuro agent can act in 1 place you allowed: the folder Notes (lasting changes)." in out
    assert "Today: 2 action tasks, 2 operations; 2 checked another way and passed, 0 failed, 1 refused." in out
    assert "files through the command level: 2 operations, 2 passed, 0 failed" in out
    code, out, _ = run(path, "explain", verified, capsys=capsys)
    lines = out.splitlines()
    assert code == 0 and lines[0] == f"Task {verified} (completed): create a file named todo.txt in Notes."
    assert lines[3].startswith("Step 1: wanted to discover 'the Notes folder'; acted through the command level "
                               "(list_dir, look only); expected 1 thing; 1 of 1 held")
    assert lines[5].startswith("Outcome: done and checked (checked another way); 2 steps, 3 model calls, 900 tokens")
    code, out, _ = run(path, "explain", refused, capsys=capsys)
    assert "Step 1: wanted to organize 'the photos'; refused: the action reached outside the allowed place; nothing was done." \
        in out
    assert "Question #1 is open for you" in out and "Nothing was added to the routing record" in out
    code, out, _ = run(path, "explain", kit.EPISODE_V, capsys=capsys)
    assert code == 0 and out.splitlines()[1].startswith("Episode " + kit.EPISODE_V) and kit.EPISODE_R not in out


def test_explain_refuses_what_it_cannot_explain(individual, capsys):
    db, path, _ = individual
    research = orchestrator.submit(db, "a research question", T0 + 3)
    research_id = research["id"] if isinstance(research, dict) else research
    for ident in ("nonsense", research_id, "33333333-3333-4333-8333-333333333333"):
        code, _, err = run(path, "explain", ident, capsys=capsys)
        assert code == 2 and err, ident
    code, _, err = run(path, "explain", "nk_" + "0" * 32, capsys=capsys)
    assert code == 2 and "nsf nervous skill nk_" in err               # schema 31 holds skills: their own command
    code, _, err = run(path, "explain", "--trace", capsys=capsys)
    assert code == 2 and "no action task" in err


def test_trace_is_one_json_line_per_event_with_the_16_4_keys(individual, capsys):
    db, path, notes = individual
    gid = grant(db, notes)
    verified, _ = kit.two_tasks(db, gid, T0 + 2)
    code, out, _ = run(path, "explain", verified, "--trace", capsys=capsys)
    rows = [json.loads(line) for line in out.splitlines()]
    assert code == 0 and len(rows) == len(observe.events(db, verified)) == 12
    assert all(tuple(r) == explain.TRACE_KEYS for r in rows)
    assert [r["phase"] for r in rows] == ["perceive", "perceive", "understand", "decide", "predict", "act", "verify",
                                          "decide", "predict", "act", "verify", "done"]
    assert rows[6]["verdict"] == "pass" and rows[6]["op"] == "list_dir" and rows[6]["risk"] == "observe"
    assert all(r["phase"] in vocab.LOOP_PHASES + ("done",) for r in rows)
    assert str(notes) not in out and "todo.txt" not in out           # digests and handles only


class FakeProvider:
    closed = []

    def __init__(self, context=None):
        self.context = context

    def available(self, env):
        return None if env.root and Path(env.root).is_dir() else "the folder is not there"

    def close(self):
        FakeProvider.closed.append(self.level)


class FakeCli(FakeProvider):
    level, environments = "cli", ("files",)


class FakeStructure(FakeProvider):
    level, environments = "structure", ("files", "desktop")

    def available(self, env):
        return "no structure for files here"


def test_probe_asks_every_provider_and_closes_it(individual, monkeypatch):
    db, path, notes = individual
    grant(db, notes)
    FakeProvider.closed = []
    from neuroscifi.nervous.levels import sandbox
    monkeypatch.setattr(sandbox, "available", lambda: "bubblewrap is not installed")
    value, lines = nervous_cli.probe(db, NOW, factories=(FakeCli, FakeStructure))
    assert lines[0] == "the folder Notes (lasting changes), level cli (FakeCli): ready."
    assert lines[1] == ("the folder Notes (lasting changes), level structure (FakeStructure): not available here: "
                        "no structure for files here.")
    assert "desktop (levels structure): no grant, so nothing acts there." in lines
    assert "web (no level is built for it yet): no grant, so nothing acts there." in lines
    assert lines[-1] == "The sandbox for commands and services: not available here: bubblewrap is not installed."
    assert sorted(FakeProvider.closed) == ["cli", "structure"]
    assert value[-1] == {"grant": None, "environment": None, "level": None, "provider": "sandbox",
                         "reason": "bubblewrap is not installed"}
    FakeProvider.closed = []
    value, lines = nervous_cli.probe(db, NOW, level="cli", factories=(FakeCli, FakeStructure))
    assert [v["provider"] for v in value] == ["FakeCli", "sandbox"]
    assert sorted(FakeProvider.closed) == ["cli", "structure"]     # made by availability, closed all the same
    (notes / "gone").mkdir()
    grant(db, notes / "gone", risk_max="observe")
    (notes / "gone").rmdir()
    value, _ = nervous_cli.probe(db, NOW, level="cli", factories=(FakeCli,))
    assert sorted(str(v["reason"]) for v in value if v["provider"] == "FakeCli") == ["None", "the folder is not there"]


def test_probe_gives_providers_the_context_keys_they_read(individual, monkeypatch):
    """S1/L6: the probe's context carries what the levels read (the cli and MCP levels: sidecar_root, db_path, hide;
    the web level: root), from the one helper `environments.provider_context`; never `decided`, so the MCP level
    starts no server for a probe (M4)."""
    db, path, notes = individual
    grant(db, notes)
    seen = []

    class Recording(FakeCli):
        def __init__(self, context=None):
            seen.append(context)
    from neuroscifi.nervous import environments
    from neuroscifi.nervous.levels import sandbox
    monkeypatch.setattr(sandbox, "available", lambda: "bubblewrap is not installed")
    nervous_cli.probe(db, NOW, factories=(Recording,))
    path = store.database_path(db)
    side = str(environments.nervous_dir(path))
    # B5 (N5b): plus the individual's db, for the vision level's endpoint settings; N17 D3: and `wake` False, so the
    # vision level's check leaves no wake request
    assert seen and all(c == environments.provider_context(path) | {"db": db, "wake": False} for c in seen)
    assert seen[0]["sidecar_root"] == seen[0]["root"] == side and seen[0]["db_path"] == str(path)
    assert side in seen[0]["hide"] and os.path.dirname(os.path.abspath(path)) in seen[0]["hide"]
    assert "decided" not in seen[0]


def test_environment_puts_the_scope_where_each_provider_reads_it(individual):
    """The probe builds each place with the runner's one Environment builder, places.environment (N5b, B1)."""
    db, _, notes = individual
    from neuroscifi.nervous import authority, places
    gid = grant(db, notes)
    (g,) = [x for x in authority.load(db) if x.id == gid]
    assert not hasattr(nervous_cli, "environment")
    env = places.environment(g)
    assert (env.kind, env.id, env.root, env.grant_id) == ("files", f"files:{gid}", str(notes), gid)
    assert env.detail["network"] == 0 and env.detail["live_session"] == 0
