"""Who pays for the MCS section of the self-description (docs/mcs/ARCHITECTURE.md 15; self_description.build's
`development`): it is computed only where it is shown. Pinned per caller twice: the call each caller makes, read from
its source (so a new caller, or a changed call, fails here by name), and what that call does (status.section called
or not). The console's own request is pinned in tests/console/test_console_self_mcs.py."""
import ast
import io
import json
from pathlib import Path
import types

import pytest

import neuroscifi
from neuroscifi import self_description
from neuroscifi.cli import main
from neuroscifi.instance import store
from neuroscifi.mcs import status
from neuroscifi.voice import bridge as vbridge
from neuroscifi.webcortex import mcp
from _surface_world import stage

SRC = Path(neuroscifi.__file__).parent
# Every call of self_description.build in the product and the harnesses, with the keywords it passes (as written).
CALLS = {
    "console/server.py": {"development": "False"},                       # the page lists every field: not built
    "instance/cli.py": {"development": "not args.short"},                # `nsf self` shows it; --short does not
    "voice/bridge.py": {"scope": "scope", "family": "None if principal.owner else principal.family"},   # short() only
    "pocket/server.py": {"scope": "'family'", "family": "digest"},       # never for a family
    "webcortex/mcp.py": {"scope": "'agent'"},                            # shows the counts
    "sleep/snapshot.py": {"development": "False", "scope": "'owner'"},   # the dated snapshot keeps numbers only: not built
    "acceptance/cognition/selfrecord.py": {},                            # owner scope, default: not built
    "acceptance/cognition/integrated.py": {},
    "acceptance/cognition/adversarial.py": {},
}


def _calls(source):
    out = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "build" and \
                isinstance(node.func.value, ast.Name) and node.func.value.id in ("self_description", "sd"):
            out.append({k.arg: ast.unparse(k.value) for k in node.keywords})
    return out


def test_every_caller_builds_the_record_as_the_table_says():
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        rel = str(path.relative_to(SRC))
        if rel in ("self_description.py", "mcs/status.py"):
            continue
        calls = _calls(path.read_text(encoding="utf-8"))
        if calls:
            assert len(calls) == 1, rel
            found[rel] = calls[0]
    assert found == CALLS


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "sparse.sqlite"
    now = stage("sparse", path)
    return path, now


@pytest.fixture
def calls(monkeypatch):
    seen = []
    real = status.section
    monkeypatch.setattr(status, "section", lambda *a, **k: seen.append(a[3]) or real(*a, **k))
    return seen


def test_nsf_self_computes_it_and_nsf_self_short_does_not(individual, calls, capsys):
    path, _ = individual
    assert main(["self", "--db", str(path)]) == 0
    record = json.loads(capsys.readouterr().out)
    assert calls == ["owner"] and record["development"]["value"]["summary"][0].startswith("NeuroSciFi ")
    calls.clear()
    assert main(["self", "--db", str(path), "--short"]) == 0
    assert calls == [] and json.loads(capsys.readouterr().out)["short"]


@pytest.mark.parametrize("owner", [True, False])
def test_the_voice_bridge_never_computes_it(individual, calls, owner):
    path, now = individual
    principal = vbridge.Principal(name="owner" if owner else "pocket:f", owner=owner, research=False,
                                  family=None if owner else "f" * 16)
    with store.connect(path) as db:
        reply = vbridge.Bridge._self_status(types.SimpleNamespace(clock=lambda: now), db, principal, {}, None)
    assert calls == [] and reply.text


def test_pocket_s_call_never_computes_it(individual, calls):
    path, now = individual
    with store.connect(path) as db:          # pocket/server.py's call, as written there
        record = self_description.build(db, path, now, scope="family", family="f" * 16)
    assert calls == [] and "development" not in record


def test_a_benchmark_harness_s_call_never_computes_it(individual, calls):
    path, now = individual
    with store.connect(path) as db:          # acceptance/cognition/selfrecord.py's call shape: owner scope, defaults
        record = self_description.build(db, path, now)
        self_description.consistency(db, path, record, now)
    assert calls == [] and "development" not in record


def test_mcp_self_status_computes_the_counts_only(individual, calls):
    path, now = individual
    lines = [json.dumps({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                         "params": {"name": "self_status", "arguments": {}}})]
    out = io.StringIO()
    mcp.serve(path, stdin=io.StringIO("\n".join(lines) + "\n"), stdout=out, stderr=io.StringIO(), clock=lambda: now)
    reply = json.loads(out.getvalue().splitlines()[0])
    record = json.loads(reply["result"]["content"][0]["text"].split("\n\n", 1)[1])
    assert calls == ["agent"]
    assert record["development"]["value"] == {"settled": {"reading.next": 13, "change.alarm": 1, "epoch.match": 0},
                                              "settled_by_the_system_itself": {"retest.still_holds": 0,
                                                                               "hypothesis": 0}}
