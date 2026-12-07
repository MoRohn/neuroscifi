"""`nsf services probe` (brief MS-16): its exit codes, its one write (--out, a new file only), its plain lines and its
JSON. Every test points contract.endpoints at the stub servers of tests/contract_stubs.py."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

import contract_stubs
from neuroscifi import cli
from neuroscifi.stack import contract
from neuroscifi.stack.contract import model, render
from neuroscifi.webcortex.providers import searxng

MARK = "Cq2WzT8nMarkP4"
TOP = {"format", "rows_version", "neuroscifi", "date", "platform", "offline", "services", "tokenize", "summary",
       "required_not_passed", "limitations", "exit"}
SERVICE = {"service", "state", "endpoints", "results"}
RESULT = {"row", "endpoint", "status", "required", "detail", "shape", "ms"}
TOKENIZE = {"conversation", "count", "ids_sha256", "conversation_sha256", "blocks"}


@pytest.fixture
def world(tmp_path, monkeypatch, request):
    home = tmp_path / f"home-{MARK}"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / ".config"))
    keys = contract_stubs.key_files(home / "keys", monkeypatch, MARK)
    stubs = contract_stubs.Stubs(keys, marker=MARK)
    request.addfinalizer(stubs.close)
    found = stubs.endpoints()
    monkeypatch.setattr(contract, "endpoints", lambda names=contract.ENDPOINTS: {n: found[n] for n in names})
    return SimpleNamespace(stubs=stubs, home=home, tmp=tmp_path)


@pytest.fixture
def complete(world, monkeypatch):
    """What the stubs cannot stand for by themselves: the X6 reference and the search engine's patched files."""
    reference = world.stubs.reference()
    monkeypatch.setattr(render, "packaged_reference", lambda served: reference.get(served))
    folder = contract_stubs.searxng_folder(world.home / "searxng")
    monkeypatch.setattr(searxng, "default_config_dir", lambda: folder)
    return world


def nsf(capsys, *argv):
    code = cli.main(["services", "probe", *argv])
    out = capsys.readouterr()
    return code, out.out, out.err


def snapshot(root: Path) -> dict:
    return {str(p.relative_to(root)): (p.stat().st_size, p.stat().st_mtime_ns) for p in sorted(root.rglob("*"))}


# ---- 15. exit codes ---------------------------------------------------------------------------------------------------

def test_every_required_check_passed_is_exit_0(complete, capsys):
    code, out, _ = nsf(capsys, "search", "model", "memory", "voice")
    assert code == 0 and out.rstrip().endswith("Result: every required check passed.")


def test_a_failed_required_check_is_exit_3(world, capsys):
    world.stubs.breaks = {"L1"}
    code, out, _ = nsf(capsys, "model")
    assert code == 3 and "  model    " in out and "Failed: the service's list of models (/v1/models) is empty (L1)." in out
    assert out.rstrip().endswith("Result: at least one required check failed.")


def test_nothing_failed_but_not_everything_checked_is_exit_4(world, capsys):
    code, out, _ = nsf(capsys, "model")
    assert code == 4 and "Could not check: no reference is recorded for this model (X6)." in out
    assert out.rstrip().endswith("Result: nothing failed, but not everything could be checked.")


@pytest.mark.parametrize("argv, words", [
    (["nothing"], "unknown service nothing"),
    (["model", "--yes"], "probe takes no --yes, --timeout or --db"),
    (["model", "--timeout", "5"], "probe takes no --yes, --timeout or --db"),
    (["model", "--db", "x.sqlite"], "probe takes no --yes, --timeout or --db")])
def test_a_usage_error_is_exit_2(world, capsys, argv, words):
    code, out, err = nsf(capsys, *argv)
    assert code == 2 and words in err and out == ""
    assert sum(world.stubs.counts.values()) == 0


@pytest.mark.parametrize("flag", [["--offline"], ["--out", "report.json"]])
def test_out_and_offline_belong_to_probe(world, capsys, flag):
    code = cli.main(["services", "status", *flag])
    assert code == 2 and "--out and --offline belong to probe" in capsys.readouterr().err


def test_an_empty_stack_is_nothing_to_check(world, capsys):
    record = world.tmp / "setup.json"
    record.write_text(json.dumps({"version": 2, "stack": [], "profile": "core", "without": []}))
    os.chmod(record, 0o600)
    code, out, err = nsf(capsys, "--record", str(record))
    assert code == 2 and "nothing to check: name a service, for example nsf services probe model" in err
    assert sum(world.stubs.counts.values()) == 0


def test_an_existing_or_unwritable_out_file_is_exit_2_and_never_overwritten(world, capsys):
    existing = world.tmp / "report.json"
    existing.write_text("kept")
    code, _, err = nsf(capsys, "model", "--out", str(existing))
    assert code == 2 and "the file already exists" in err and existing.read_text() == "kept"
    assert sum(world.stubs.counts.values()) == 0
    code, _, err = nsf(capsys, "model", "--out", str(world.tmp / "no-such-folder" / "report.json"))
    assert code == 2 and "the file cannot be written" in err and "Traceback" not in err


def test_ctrl_c_is_exit_130_and_writes_no_file(world, capsys, monkeypatch):
    def interrupted(ctx):
        raise KeyboardInterrupt
    monkeypatch.setitem(model.CHECKS, "L11", interrupted)
    out_file = world.tmp / "report.json"
    code, out, err = nsf(capsys, "model", "--out", str(out_file))
    assert code == 130 and "nsf services: stopped (Ctrl-C). Nothing was changed." in err
    assert not out_file.exists() and out == ""


# ---- 16. --out is the only write -------------------------------------------------------------------------------------

def test_out_is_the_one_write_of_the_command(complete, capsys):
    out_file = complete.tmp / "report.json"
    with contract_stubs.audited(allow=[out_file]) as audit:
        code = cli.main(["services", "probe", "model", "voice", "--out", str(out_file)])
    capsys.readouterr()
    assert code == 0 and audit.refused == []
    assert audit.writes == [(str(out_file), "x")]
    report = json.loads(out_file.read_text())
    assert report["exit"] == 0 and set(report) == TOP
    assert MARK not in out_file.read_text() and str(complete.home) not in out_file.read_text()


def test_without_out_nothing_changes_in_the_scratch_tree(complete, capsys):
    before = snapshot(complete.tmp)
    with contract_stubs.audited() as audit:
        code = cli.main(["services", "probe"])
    capsys.readouterr()
    assert code == 0 and audit.writes == [] and audit.refused == []
    assert snapshot(complete.tmp) == before


# ---- 17. what it prints ---------------------------------------------------------------------------------------------

def test_the_plain_lines_hold_no_escape_path_or_traceback(world, capsys):
    world.stubs.breaks = {"L7", "M3"}
    code, out, err = nsf(capsys, "model", "memory")
    assert code == 3
    lines = out.splitlines()
    assert lines[:3] == ["Checking the services against what NeuroSciFi needs from them.",
                         "Nothing is started, stopped or changed. The checks move the services' counters and caches.",
                         ""]
    assert "\x1b" not in out + err and "Traceback" not in out + err
    assert str(world.tmp) not in out and MARK not in out and "\u2014" not in out
    assert any(line.startswith("  memory   ") for line in lines)
    assert "           Failed: asking for the list of models (/v1/models) gave code 404, not the 200 (OK) the client " \
           "needs (M3, rerank)." in lines
    assert "           Did not run: it needs check M3 to pass first, which checks that each memory model lists the " \
           "model it serves (X5, rerank)." in lines
    assert any(line.startswith("           Optional: ") and line.endswith("(L7).") for line in lines)
    assert contract.plain({"services": []})[-1] == "Result: nothing to check."


def test_json_has_the_closed_key_sets(complete, capsys):
    code, out, _ = nsf(capsys, "model", "search", "--json", "--offline")
    report = json.loads(out)
    assert code == 0 and set(report) == TOP and report["offline"] is True
    assert set(report["platform"]) == {"system", "machine"} and set(report["summary"]) == set(contract.STATUSES)
    assert report["date"].endswith("Z") and report["format"] == "nsf-services-probe/1"
    for service in report["services"]:
        assert set(service) == SERVICE
        for item in service["results"]:
            assert set(item) == RESULT and item["status"] in contract.STATUSES
    assert len(report["tokenize"]) == 40 and all(set(t) == TOKENIZE for t in report["tokenize"])
    assert MARK not in out
