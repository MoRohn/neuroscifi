"""The service contracts (src/neuroscifi/stack/contract, brief MS-16): rows.json keeps its rules, the probe passes a
correct service and fails exactly the row a broken one breaks, says honestly what it could not check, stays on
this computer, keeps to its time limits, writes nothing, starts and wakes nothing, never reaches the deployment's
own ports, and shows no secret. The probe runs only against the stub servers of tests/contract_stubs.py."""
import ast
import fnmatch
import importlib
import importlib.util
from importlib import resources
import json
import os
from pathlib import Path
import pwd
import re
import socket
import time
from types import SimpleNamespace
import tomllib
import uuid

import pytest

import contract_stubs
from neuroscifi.stack import contract, services
from neuroscifi.stack.contract import client, cross, memory, model, render, search, voice

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src" / "neuroscifi" / "stack" / "contract"
ALL = ("search", "model", "memory", "voice")
FAST = contract.Limits(connect=1.0, read=3.0, generate=3.0, budget=60.0, x3_window=1.0, l10_window=1.0, poll=0.05)
# markers no fixed sentence can contain (the lesson of b54b4b4: an account named "runner")
KEY_MARK, BODY_MARK, HOME_MARK = "Kq7ZvW3xMarkJ9", "Bd4QpL8tMarkR2", "Hm6YcN1sMarkF5"


@pytest.fixture
def world(tmp_path, monkeypatch, request):
    home = tmp_path / f"home-{HOME_MARK}"
    monkeypatch.setenv("HOME", str(home))
    keys = contract_stubs.key_files(home / "keys", monkeypatch, KEY_MARK)
    stubs = contract_stubs.Stubs(keys, marker=BODY_MARK)
    request.addfinalizer(stubs.close)
    return SimpleNamespace(stubs=stubs, keys=keys, home=home, config=contract_stubs.searxng_folder(home / "searxng"))


def run(world, names=ALL, **kw):
    options = {"endpoints": world.stubs.endpoints(), "listeners": world.stubs.listeners, "limits": FAST,
               "reference": world.stubs.reference(), "searxng_config_dir": world.config} | kw
    return contract.probe(names, **options)


def results(report) -> dict:
    return {(r["row"], r["endpoint"]): r for s in report["services"] for r in s["results"]}


def statuses(report) -> dict:
    return {k: r["status"] for k, r in results(report).items()}


def _symbol(use):
    module = importlib.import_module(use["file"].removeprefix("src/").removesuffix(".py").replace("/", "."))
    found = module
    for part in use["symbol"].split("."):
        found = getattr(found, part)
    return found


def _env(path, name):
    for line in (ROOT / path).read_text().splitlines():
        if line.startswith(f"{name}="):
            return line.split("=", 1)[1].strip().strip('"')
    return None


def _dependents(row, endpoint) -> set:
    """Every row that needs `row` on `endpoint`, directly or through another."""
    rows = contract.load_rows()["rows"]
    out, grew = set(), True
    while grew:
        grew = False
        for r in rows:
            if endpoint in r["endpoints"] and r["id"] not in out and set(contract._needs(r, endpoint)) & (out | {row}):
                out.add(r["id"])
                grew = True
    return out


# ---- 1. rows.json keeps its rules -----------------------------------------------------------------------------------

def test_the_rows_are_the_32_known_ones_each_with_its_own_check_and_a_use_that_still_exists():
    data = contract.load_rows()
    rows = data["rows"]
    assert sorted(r["id"] for r in rows) == sorted(contract.ROW_IDS) and len(rows) == 32
    assert contract.SERVICES == services.NAMES
    checks = contract._modules()
    assert sorted(r["check"] for r in rows) == sorted(checks), "a row without a check, or a check without a row"
    assert len({checks[r["check"]] for r in rows}) == 32
    for row in rows:
        for use in row["uses"]:
            assert _symbol(use) is not None, f"{row['id']}: {use} is gone"
    assert [r["id"] for r in rows if r["internet"]] == ["Q1"]
    assert [r["id"] for r in rows if r["offline"] == "skip"] == ["Q1"]
    assert [r["id"] for r in rows][-2:] == ["X3", "L10"]          # they cut a stream: last


def test_the_needs_have_no_cycle_and_each_needed_row_runs_first_on_the_same_endpoint():
    rows = contract.load_rows()["rows"]
    order = [r["id"] for r in rows]
    for row in rows:
        for endpoint in row["endpoints"]:
            for need in contract._needs(row, endpoint):
                needed = next(r for r in rows if r["id"] == need)
                assert order.index(need) < order.index(row["id"]) and endpoint in needed["endpoints"]
    assert contract._needs(next(r for r in rows if r["id"] == "X5"), "tts") == ["V4"]


def test_the_entries_are_the_catalogs_keys_and_the_served_names_of_the_deploy_files():
    from neuroscifi.stack import weights
    entries = contract.load_rows()["entries"]
    # every catalog model but the optional on-demand vision model, which has no contract rows (NERVOUS N4v), and the
    # Mac's own files (a Mac expects them in place of the Spark's: contract._provided_entries; the vision model's
    # two, mac-vision, have no contract rows either: stack/native_vision.py checks them, VM1-VM4)
    assert set(entries.values()) == set(weights.catalog()) - {"holo-3.1-9b", "whisper-large-v3-turbo-ggml",
                                                              "qwen3-30b-a3b-instruct-2507-q8_0",
                                                              "qwen3-30b-a3b-instruct-2507-bf16",
                                                              "qwen3-30b-a3b-instruct-2507-config",
                                                              "holo-3.1-9b-q8_0", "holo-3.1-9b-mmproj-f16"}
    assert entries["model"] == _env("deploy/vllm/vllm.env", "NSF_VLLM_SERVED_NAME")
    assert entries["embed"] == _env("deploy/memory/memory.env", "NSF_MEMORY_EMBED_SERVED_NAME")
    assert entries["rerank"] == _env("deploy/memory/memory.env", "NSF_MEMORY_RERANK_SERVED_NAME")
    assert entries["asr"] == _env("deploy/voice/voice.env", "NSF_VOICE_ASR_SERVED_NAME")
    assert {weights.catalog()[name]["service"] for name in entries.values()} == {"model", "memory", "voice"}


def test_a_rows_file_that_breaks_a_rule_is_refused_in_plain_words(tmp_path, monkeypatch):
    data = contract.load_rows()
    data["rows"][3]["needs"] = ["L10"]            # needs a row that runs after it
    (tmp_path / "rows.json").write_text(json.dumps(data))
    monkeypatch.setattr(contract.resources, "files", lambda package: tmp_path)
    with pytest.raises(ValueError, match=r"^the service rows are not valid: L2 needs L10, which does not run before"):
        contract.load_rows()
    data = json.loads((PACKAGE / "rows.json").read_text())
    data["rows"].pop()
    (tmp_path / "rows.json").write_text(json.dumps(data))
    with pytest.raises(ValueError, match="not exactly the 32 known ones"):
        contract.load_rows()


# ---- 2. a correct service passes every row ---------------------------------------------------------------------------

def test_every_row_passes_against_a_correct_service(world):
    report = run(world)
    found = statuses(report)
    assert {k: v for k, v in found.items() if v not in ("pass", "not_applicable")} == {}
    assert len(found) == 28 + 26 and sum(1 for (row, _) in found if row.startswith("X")) == 26
    assert report["exit"] == 0 and contract.exit_code(report) == 0 and report["required_not_passed"] == []
    assert len(report["tokenize"]) == 40 and report["summary"]["pass"] == 50
    assert {k for k, v in found.items() if v == "not_applicable"} == {("X2", "search"), ("X4", "tts"),
                                                                     ("X4", "search"), ("X5", "search")}


# ---- 3. a broken service fails exactly the row it breaks -----------------------------------------------------------

def test_each_row_has_its_own_break():
    assert sorted(contract_stubs.BREAKS) == sorted(contract.ROW_IDS)


def _exactly(world, name, row, endpoint) -> dict:
    """Break `name`: (row, endpoint) fails, what needs it did not run, everything else is as in the green run."""
    green = statuses(run(world))
    world.stubs.breaks = {name}
    report = run(world)
    found = results(report)
    assert set(found) == set(green)
    assert found[(row, endpoint)]["status"] == "fail", found[(row, endpoint)]
    after = _dependents(row, endpoint)
    for other in after:
        assert found[(other, endpoint)]["status"] == "not_run"
        assert found[(other, endpoint)]["detail"].startswith("needs ")
    rest = {k: r["status"] for k, r in found.items() if k != (row, endpoint) and not (k[1] == endpoint and k[0] in after)}
    assert rest == {k: v for k, v in green.items() if k in rest}
    assert [k for k, r in found.items() if r["status"] == "fail"] == [(row, endpoint)]
    return found[(row, endpoint)]


@pytest.mark.parametrize("row", contract.ROW_IDS)
def test_a_break_fails_exactly_its_row_and_what_needs_it(world, row):
    failed = _exactly(world, row, row, contract_stubs.BREAKS[row])
    if row == "L10":            # the row's own logic, not the run's catch-all for a request that never came back
        assert failed["detail"].startswith("the next request was not answered within 1 s after a client went away")


# every second half of a check (review F7), V4's readiness (F1) and the client's own reading of M1 / M2 (F13)
EXTRA_DETAILS = {
    "L4.schema": "the answer's JSON does not keep to the form (schema) the request gave",
    "L5.stream": "in a streamed answer: the request to use a tool came back as plain text in the answer, which the "
                 "client cannot act on",
    "L7.priority": "a request with priority 10 gave code 400, not the 200 (OK) the client needs",
    "M1.index": "the reply does not give each text its vector once (a wrong or repeated index)",
    "M2.order": "the unrelated text scored at least as high as the relevant one",
    "M2.extra": "the reply holds 3 scores for 2 texts",
    "V3.seconds": voice.NO_SECONDS,
    "V4.status": "the health check (/health) gave code 500, not the 200 (OK) the client needs, so the product counts "
                 "speech synthesis as not ready",
    "V4.ready": "the service does not say it is ready (its health status is not \"ready\"), so the product does not "
                "use it",
    "X5.name": "the service serves another-model, not qwen3-embedding-0.6b",
    "Q1.unresponsive": "the search's reply does not say which engines failed to answer (no list of unresponsive "
                       "engines), so the product cannot stop asking a failing engine"}


def test_each_second_half_has_its_break_and_its_words():
    assert sorted(EXTRA_DETAILS) == sorted(contract_stubs.EXTRA)


@pytest.mark.parametrize("name", sorted(contract_stubs.EXTRA))
def test_a_break_of_a_second_half_fails_exactly_its_row(world, name):
    row, endpoint = contract_stubs.EXTRA[name]
    assert _exactly(world, name, row, endpoint)["detail"] == EXTRA_DETAILS[name]


# ---- 4. the other statuses ------------------------------------------------------------------------------------------

def test_a_service_that_is_not_running_is_left_alone_and_its_rows_did_not_run(world):
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    report = run(world, ["model"], endpoints={"model": ("127.0.0.1", port)})
    assert report["services"][0]["state"] == "not running"
    assert {(r["status"], r["detail"]) for r in report["services"][0]["results"]} == {("not_run", "not running")}
    assert report["exit"] == 4
    assert "  model    Not running. Its checks did not run. Nothing was started." in contract.plain(report)


def test_a_service_that_is_loading_is_reported_loading(world):
    world.stubs.health["embed"] = 503
    report = run(world, ["memory"])
    assert report["services"][0]["state"] == "partly running"
    embed = [r for r in report["services"][0]["results"] if r["endpoint"] == "embed"]
    assert {(r["status"], r["detail"]) for r in embed} == {("not_run", "loading")}
    assert {r["status"] for r in report["services"][0]["results"] if r["endpoint"] == "rerank"} == {"pass"}
    assert report["exit"] == 4
    assert any("Not running or not ready: embed." in line for line in contract.plain(report))


def test_offline_skips_the_one_search_that_reaches_the_internet(world):
    report = run(world, ["search"], offline=True)
    found = results(report)
    assert found[("Q1", "search")]["status"] == "skipped" and report["exit"] == 0 and report["offline"] is True
    assert world.stubs.counts[("search", "GET", "/search")] == 0
    assert "skipped: it reaches the internet (Q1, --offline)." in contract.plain(report)[3]


def test_no_reference_no_hash_and_an_unreadable_listener_table_are_cannot_check(world):
    for reference in ({}, None):
        found = results(run(world, ["model"], reference=reference))
        assert (found[("X6", "model")]["status"], found[("X6", "model")]["detail"]) == \
            ("cannot_check", "no reference is recorded for this model")
    world.stubs.no_hash = True
    report = run(world, ["model", "memory", "voice"])
    for endpoint in ("model", "embed", "rerank", "asr", "tts"):
        assert results(report)[("X5", endpoint)] | {"ms": 0} == {
            "row": "X5", "endpoint": endpoint, "status": "cannot_check", "required": True,
            "detail": "the service does not report which weights it loaded", "shape": {}, "ms": 0}
    assert report["exit"] == 4 and "X5:tts" in report["required_not_passed"]
    found = results(run(world, ["memory"], listeners=lambda port: None))
    assert found[("X1", "embed")]["status"] == found[("X1", "rerank")]["status"] == "cannot_check"
    found = results(run(world, ["memory"], listeners=lambda port: []))
    assert (found[("X1", "rerank")]["status"], found[("X1", "rerank")]["detail"]) == ("not_run", cross.UNSEEN)


def test_an_unreadable_listener_table_keeps_every_key_back(world):
    """The safety property itself: who holds the port cannot be read, so no keyed request leaves the probe."""
    world.stubs.authorized.clear()
    report = run(world, ["model", "memory", "voice"], listeners=lambda port: None)
    keyed = {r["id"] for r in contract.load_rows()["rows"] if r["key"]}
    seen = [r for s in report["services"] for r in s["results"] if r["row"] in keyed and r["status"] != "not_applicable"]
    assert seen and all((r["status"], r["detail"]) == ("cannot_check", client.OWNER_REFUSED)
                        or (r["status"] == "not_run" and r["detail"].startswith("needs ")) for r in seen)
    assert {r["row"] for r in seen if r["status"] == "cannot_check"} == {"L9", "M3", "M1", "M2", "V1", "V2", "V3",
                                                                        "V4"}
    assert sum(world.stubs.authorized.values()) == 0
    assert sum(world.stubs.counts.values()) > 0                      # requests without a key did go out


def test_x3_that_never_sees_the_request_counted_cannot_tell(world):
    world.stubs.uncounted = True
    found = results(run(world, ["model"], only=("X3",)))
    assert (found[("X3", "model")]["status"], found[("X3", "model")]["detail"]) == (
        "cannot_check", "the service never counted the test request as running, so whether it stops it cannot be seen")


def test_l10_leaves_a_budget_stop_to_the_runner():
    """The run's budget ends before L10's window: the row does not call that its own failure (review F11)."""
    class Opened:
        status = 200

        def lines(self):
            yield b"data: {}"

        def close(self):
            pass

    class Silent:
        def stream(self, *a, **k):
            return Opened()

        def post_json(self, *a, **k):
            raise client.NoAnswer()
    ctx = client.Context(endpoint="model", service="model", http=Silent(), key="k", limits=FAST, results={},
                         expected={"model": "m"}, listeners=None, port=1)
    ctx.saved["served"] = "m"
    ctx.deadline = time.monotonic() + FAST.l10_window / 4
    with pytest.raises(client.NoAnswer):
        model.check_l10(ctx)
    ctx.deadline = time.monotonic() + 60
    assert model.check_l10(ctx).detail == "the next request was not answered within 1 s after a client went away"


def test_the_rows_that_do_not_apply_say_why(world):
    found = results(run(world))
    assert found[("X4", "tts")]["detail"] == "speech synthesis has no /metrics"
    assert found[("X2", "search")]["status"] == found[("X5", "search")]["status"] == "not_applicable"
    assert found[("X5", "tts")]["status"] == "pass"            # its name half does not apply; its hash half does
    assert world.stubs.counts[("tts", "GET", "/v1/models")] == 0


# ---- 5. only this computer -----------------------------------------------------------------------------------------

def test_an_endpoint_off_this_computer_is_cannot_check_and_never_contacted(world, monkeypatch):
    called = []
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: called.append(a))
    report = run(world, ["model"], endpoints={"model": ("192.0.2.10", 8811)})
    assert {(r["status"], r["detail"]) for r in report["services"][0]["results"]} == \
        {("cannot_check", contract.OFF_COMPUTER)}
    assert called == [] and report["services"][0]["endpoints"] == {"model": "not on this computer"}
    with pytest.raises(ValueError):
        client.Http("192.0.2.10", 8811, FAST)


@pytest.mark.parametrize("host, kind", [
    ("127.0.0.1", "here"), ("127.0.0.2", "here"), ("::1", "here"), ("[::1]", "here"), ("::ffff:127.0.0.1", "here"),
    ("0.0.0.0", "elsewhere"), ("::", "elsewhere"), ("192.0.2.10", "elsewhere"), ("", "elsewhere"),
    ("::1%lo", "elsewhere"), ("::1%1", "elsewhere"), ("fe80::1%eth0", "elsewhere"), ("127.0.0.1%lo", "elsewhere"),
    ("localhost", "name"), ("ip6-localhost", "name"), ("2130706433", "name"), ("0x7f000001", "name"),
    ("127.1", "name")])
def test_only_an_ip_address_of_this_computers_loopback_is_accepted(host, kind):
    assert client.where(host) == kind


def test_an_address_with_a_zone_id_is_sent_nothing(world, monkeypatch):
    """The listener table lists no zone, so the owner check would find no holder for ::1%lo (review R1)."""
    called = []
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: called.append(a))
    port = world.stubs.six("model")
    report = run(world, ["model"], endpoints={"model": ("::1%lo", port)})
    assert {(r["status"], r["detail"]) for r in report["services"][0]["results"]} == \
        {("cannot_check", contract.OFF_COMPUTER)}
    assert called == [] and sum(world.stubs.counts.values()) == 0 and sum(world.stubs.authorized.values()) == 0
    with pytest.raises(ValueError):
        client.Http("::1%lo", port, FAST)


@pytest.mark.parametrize("name", ["localhost", "ip6-localhost"])
def test_an_endpoint_given_as_a_name_is_sent_nothing(world, monkeypatch, name):
    """A name may resolve to another address than the one the owner check looks at (review F6)."""
    called = []
    monkeypatch.setattr(socket, "create_connection", lambda *a, **k: called.append(a))
    report = run(world, ["model"], endpoints={"model": (name, world.stubs.port("model"))})
    assert {(r["status"], r["detail"]) for r in report["services"][0]["results"]} == {("cannot_check", client.NAMED)}
    assert called == [] and sum(world.stubs.counts.values()) == 0
    assert report["services"][0]["state"] == "address is a name"
    assert "  model    Its address is a name, not a number such as 127.0.0.1. Nothing was sent." in \
        contract.plain(report)
    with pytest.raises(ValueError):
        client.Http(name, 8811, FAST)


def test_the_owner_check_looks_at_the_address_the_probe_connects_to(world, monkeypatch):
    from neuroscifi.resources import monitor
    asked, real = [], monitor.stranger

    def stranger(addresses, port, **kw):
        asked.append(tuple(addresses))
        return real(addresses, port, **kw)
    monkeypatch.setattr(monitor, "stranger", stranger)
    port = world.stubs.six("model")
    found = results(run(world, ["model"], endpoints={"model": ("::1", port)}, only=("L1",)))
    assert found[("L1", "model")]["status"] == found[("L9", "model")]["status"] == "pass"
    assert asked == [("::1",)] and world.stubs.authorized["model"] >= 2
    assert run(world, ["model"], endpoints={"model": ("::1", port)})["services"][0]["endpoints"] == \
        {"model": f"[::1]:{port}"}

# ---- 6. time limits, the budget, no retry -----------------------------------------------------------------------------

def test_a_service_that_never_answers_ends_the_row_in_time_and_is_asked_once(world):
    world.stubs.stall = {("embed", "/v1/embeddings")}
    started = time.monotonic()
    found = results(run(world, ["memory"]))
    assert (found[("M1", "embed")]["status"], found[("M1", "embed")]["detail"]) == ("fail", "no answer within 3 s")
    assert found[("M1", "embed")]["ms"] < (FAST.generate + 1.5) * 1000
    assert time.monotonic() - started < FAST.generate + 5
    assert world.stubs.counts[("embed", "POST", "/v1/embeddings")] == 1


@pytest.mark.parametrize("kind", ["headers", "chunk"])
def test_a_reply_dripping_one_byte_at_a_time_ends_at_the_rows_deadline(world, kind):
    """The socket timeout bounds one read; the deadline must bound them all (review F2)."""
    world.stubs.drip = {("embed", "/v1/embeddings"): kind}
    started = time.monotonic()
    found = results(run(world, ["memory"]))
    took = time.monotonic() - started
    assert (found[("M1", "embed")]["status"], found[("M1", "embed")]["detail"]) == ("fail", "no answer within 3 s")
    assert found[("M1", "embed")]["ms"] < (FAST.generate + 0.5) * 1000
    assert took < FAST.generate + 5
    assert world.stubs.counts[("embed", "POST", "/v1/embeddings")] == 1


def test_a_dripping_reply_cannot_outlast_the_runs_budget(world):
    world.stubs.drip = {("model", "/v1/chat/completions"): "headers"}
    started = time.monotonic()
    report = run(world, ["model"], limits=contract.Limits(connect=1.0, read=3.0, generate=30.0, budget=1.5))
    assert time.monotonic() - started < 1.5 + 1.0
    assert results(report)[("L2", "model")]["detail"] == contract.BUDGET


def test_the_budget_stops_the_run(world):
    world.stubs.stall = {("model", "/v1/chat/completions")}
    started = time.monotonic()
    report = run(world, ["model", "memory"], limits=contract.Limits(connect=1.0, read=3.0, generate=3.0, budget=1.0))
    assert time.monotonic() - started < 3.0
    found = results(report)
    assert (found[("L2", "model")]["status"], found[("L2", "model")]["detail"]) == ("not_run", contract.BUDGET)
    assert found[("L10", "model")]["detail"] == contract.BUDGET
    assert report["services"][1]["state"] == "not checked"
    assert world.stubs.counts[("model", "POST", "/v1/chat/completions")] == 1


# ---- 7. read-only --------------------------------------------------------------------------------------------------

def test_the_probe_writes_nothing_and_reads_nothing_of_the_owners(world, tmp_path):
    assert all(m.CHECKS for m in (cross, memory, model, render, search, voice))      # imported before the hook
    with contract_stubs.audited() as control, pytest.raises(PermissionError):
        open(tmp_path / "written", "w")
    assert control.refused and not (tmp_path / "written").exists()
    with contract_stubs.audited() as control, pytest.raises(PermissionError):     # a second kind of write
        os.symlink(tmp_path, tmp_path / "linked")
    assert control.refused == ["os.symlink"] and not (tmp_path / "linked").is_symlink()
    with contract_stubs.audited() as audit:
        report = run(world)
    assert audit.refused == [] and audit.writes == []
    assert report["exit"] == 0
    real = Path(pwd.getpwuid(os.getuid()).pw_dir)
    owners = [real / ".config" / "neuroscifi", real / ".local" / "share" / "neuroscifi",
              real / ".local" / "state" / "neuroscifi"]
    read = [Path(os.fsdecode(p)).resolve() for p in audit.reads if isinstance(p, (str, bytes, os.PathLike))]
    assert read and not [p for p in read if any(p.is_relative_to(o) for o in owners)]


def _unix(path):
    with socket.socket(socket.AF_UNIX) as sock:
        sock.connect(str(path))


def test_the_audit_refuses_every_kind_of_write_and_every_connection_off_loopback(tmp_path):
    target = tmp_path / "file"
    target.write_text("x")
    attempts = {
        "os.link": lambda: os.link(target, tmp_path / "hard"),
        "os.utime": lambda: os.utime(target),
        "os.chown": lambda: os.chown(target, os.getuid(), os.getgid()),
        "os.mkfifo": lambda: os.mkfifo(tmp_path / "fifo"),
        "os.mknod": lambda: os.mknod(tmp_path / "node"),
        "os.fork": os.fork,
        "os.posix_spawn": lambda: os.posix_spawn("/bin/true", ["true"], {}),
        "os.exec": lambda: os.execv("/bin/true", ["true"]),
        "socket.connect beyond this computer's loopback": lambda: _unix(tmp_path / "daemon.sock")}
    for event, attempt in attempts.items():
        with contract_stubs.audited() as audit, pytest.raises(PermissionError):
            attempt()
        assert audit.refused == [event]
    assert sorted(p.name for p in tmp_path.iterdir()) == ["file"]
    with contract_stubs.audited() as audit:                         # outside the block the stand-ins are gone
        pass
    assert os.mkfifo.__module__ in ("posix", "os", "nt") and audit.refused == []


def test_an_audited_block_cannot_be_nested():
    """A nested block would save the stand-ins as the originals and leave them in os afterwards (review R5)."""
    original = os.mkfifo
    with contract_stubs.audited():
        with pytest.raises(RuntimeError, match="cannot be nested"):
            with contract_stubs.audited():
                pass
    assert os.mkfifo is original and not hasattr(os, "_audited_mkfifo")


# ---- 8. nothing is started, stopped or woken ---------------------------------------------------------------------------

FORBIDDEN_CALLS = {"start", "stop", "restart", "ensure", "fetch", "using", "using_now", "wake", "asked_on_refusal",
                   "_request_wake", "Idle", "write_text", "write_bytes", "mkdir", "unlink", "rename", "chmod", "rmdir",
                   "touch", "print", "Popen", "Thread", "Timer", "serve_forever", "symlink", "link", "utime", "chown",
                   "mkfifo", "mknod", "fork", "forkpty", "posix_spawn", "spawnv", "spawnve", "spawnl", "execv",
                   "execve"}
FORBIDDEN_MODULES = {"sqlite3", "subprocess", "shutil", "threading", "logging", "concurrent", "multiprocessing",
                     "socket"}


def test_the_probe_starts_stops_and_wakes_nothing(world, monkeypatch):
    from neuroscifi.resources import idle
    called = []

    def fake(name):
        def refuse(*a, **k):
            called.append(name)
            raise AssertionError(f"the probe called {name}")
        return refuse
    for name in ("start", "stop", "restart", "ensure", "wait", "fetch"):
        monkeypatch.setattr(services, name, fake(f"services.{name}"))
    for name in ("using", "using_now", "wake", "asked_on_refusal", "_request_wake", "Idle"):
        monkeypatch.setattr(idle, name, fake(f"idle.{name}"))
    assert run(world)["exit"] == 0
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    assert run(world, ["model"], endpoints={"model": ("127.0.0.1", port)})["exit"] == 4
    world.stubs.health["model"] = 503
    assert run(world, ["model"])["exit"] == 4
    assert called == []


def test_the_package_names_no_start_wake_write_thread_or_print():
    for path in sorted(PACKAGE.glob("*.py")):
        source = path.read_text()
        tree = ast.parse(source)
        assert "text/html" not in source, path.name
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                func = node.func
                name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", None)
                assert name not in FORBIDDEN_CALLS, f"{path.name}:{node.lineno} calls {name}"
                assert not (name == "system" and getattr(func.value, "id", None) == "os"), path.name
                if name == "open":
                    modes = [a.value for a in node.args[1:2] if isinstance(a, ast.Constant)]
                    modes += [k.value.value for k in node.keywords if k.arg == "mode" and isinstance(k.value,
                                                                                                    ast.Constant)]
                    assert all(isinstance(m, str) and not set(m) & set("wax+") for m in modes), path.name
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names]
                module = node.module or "" if isinstance(node, ast.ImportFrom) else ""
                assert not ({module.split(".")[0], *(n.split(".")[0] for n in names)} & FORBIDDEN_MODULES), path.name
                assert "services" not in names and not module.endswith("services"), path.name
                if module.endswith("weights"):
                    assert names == ["catalog"], path.name
            if isinstance(node, ast.While):
                assert not any(isinstance(n, ast.Call) and getattr(n.func, "attr", getattr(n.func, "id", None))
                               in ("sleep", "wait", "select", "poll") for n in ast.walk(node)), path.name


# ---- 9. never the deployment's own ports ---------------------------------------------------------------------------

@pytest.fixture
def recorder(no_real_service_ports):
    """What a connection the guard lets through would reach: recorded instead of made."""
    calls = []
    no_real_service_ports.connect = lambda sock, address: calls.append(address)
    no_real_service_ports.connect_ex = lambda sock, address: calls.append(address) or 0
    return calls


def test_the_default_endpoints_are_the_deployments_ports_and_the_guard_stops_the_probe(
        monkeypatch, no_real_service_ports, recorder):
    real = no_real_service_ports.ports              # (not `from conftest`: that is whichever folder's was loaded last)
    for name in ("NSF_VLLM_PORT", "NSF_VOICE_ASR_PORT", "NSF_VOICE_TTS_PORT"):
        monkeypatch.delenv(name, raising=False)
    found = contract.endpoints()
    assert set(found) == set(contract.ENDPOINTS)
    assert all(host == "127.0.0.1" and port in real for host, port in found.values())
    for name in contract.SERVICES:
        with pytest.raises(pytest.fail.Exception, match="the port of"):
            contract.probe([name], listeners=lambda port: [], limits=FAST)
        assert recorder == []
        no_real_service_ports.hits.clear()


def test_the_voice_ports_follow_the_variables_the_deployment_reads(monkeypatch):
    monkeypatch.setenv("NSF_VOICE_ASR_PORT", "18901")
    monkeypatch.setenv("NSF_VOICE_TTS_PORT", "18902")
    assert contract.endpoints(["asr", "tts"]) == {"asr": ("127.0.0.1", 18901), "tts": ("127.0.0.1", 18902)}
    monkeypatch.setenv("NSF_VOICE_TTS_PORT", "not a port")
    assert contract.endpoints(["tts"]) == {"tts": ("127.0.0.1", 18432)}


# ---- 10. no secret, host name or home path in what the probe says ----------------------------------------------------

def _shown(report) -> str:
    return "\n".join(contract.plain(report)) + json.dumps(report)


def test_no_key_error_body_or_home_path_appears_in_any_output(world):
    reports = [run(world)]
    for row in ("L9", "X2", "M3", "Q1", "L2"):
        world.stubs.breaks = {row}
        reports.append(run(world))
    world.stubs.breaks = set()
    world.stubs.keys = world.keys | {"memory": "another key", "voice": "another key"}     # the key files' keys refused
    reports.append(run(world, ["memory", "voice"]))
    for report in reports:
        text = _shown(report)
        for mark in (KEY_MARK, BODY_MARK, HOME_MARK, str(world.home)):
            assert mark not in text
        for key in world.keys.values():
            assert not re.search(rf"key\D{{0,24}}\b{len(key)}\b|\b{len(key)}\D{{0,24}}key", text, re.I)
        assert set(report["platform"]) == {"system", "machine"}
    assert any("the service refused the key" in _shown(r) for r in reports)
    assert results(reports[-1])[("M1", "embed")]["detail"] == results(reports[-1])[("V3", "tts")]["detail"] == \
        "the service refused the key"


def test_the_key_readers_say_why_in_fixed_words(world, monkeypatch):
    path = Path(os.environ["NSF_INFERENCE_KEY_FILE"])
    os.chmod(path, 0o644)
    key, why = client.model_key()
    assert key is None and why == "the model's key file can be read by other accounts, so it was not used"
    monkeypatch.setenv("NSF_INFERENCE_KEY_FILE", str(path.parent / "missing"))
    assert client.model_key() == (None, "the model's key file is missing or empty")
    found = results(run(world, ["model"]))
    assert (found[("L9", "model")]["status"], found[("L9", "model")]["detail"]) == \
        ("fail", "the model's key file is missing or empty")
    assert found[("L1", "model")]["detail"] == "needs L9"
    voice_path = Path(os.environ["NSF_VOICE_KEY_FILE"])
    os.chmod(voice_path, 0o640)
    assert client.voice_key() == (None, "the voice key file can be read by other accounts, so it was not used")
    found = results(run(world, ["voice"]))
    assert (found[("V1", "asr")]["status"], found[("V1", "asr")]["detail"]) == \
        ("cannot_check", "the voice key file can be read by other accounts, so it was not used")


def test_a_port_held_by_another_account_is_sent_no_key(world):
    def stranger(port):
        return [("127.0.0.1", 4242)] if port == world.stubs.port("model") else world.stubs.listeners(port)
    found = results(run(world, ["model"], listeners=stranger))
    assert (found[("L9", "model")]["status"], found[("L9", "model")]["detail"]) == ("cannot_check", client.OWNER_REFUSED)
    assert found[("L11", "model")]["status"] == "pass"
    assert world.stubs.counts[("model", "GET", "/v1/models")] == 1          # X2's, without a key


def test_a_key_given_to_the_probe_is_used_by_the_same_rules_and_never_shown(world, monkeypatch, tmp_path):
    """For MS-18a: a key, or a key file, passed to probe() instead of the one the product reads."""
    monkeypatch.setenv("NSF_INFERENCE_KEY_FILE", str(tmp_path / "missing"))
    assert results(run(world, ["model"], only=("L9",)))[("L9", "model")]["status"] == "fail"
    found = results(run(world, ["model"], only=("L1",), keys={"model": world.keys["model"]}))
    assert found[("L9", "model")]["status"] == found[("L1", "model")]["status"] == "pass"
    given = tmp_path / "given_key"
    given.write_text(world.keys["model"] + "\n")
    os.chmod(given, 0o600)
    report = run(world, ["model"], only=("L1",), keys={"model": given})
    assert results(report)[("L1", "model")]["status"] == "pass" and KEY_MARK not in _shown(report)
    os.chmod(given, 0o644)
    found = results(run(world, ["model"], only=("L9",), keys={"model": given}))
    assert found[("L9", "model")]["detail"] == "the given key file can be read by other accounts, so it was not used"
    found = results(run(world, ["model"], only=("L1",), keys={"model": world.keys["model"]},
                        listeners=lambda port: None))
    assert found[("L9", "model")]["detail"] == client.OWNER_REFUSED          # the owner check still decides
    world.stubs.authorized.clear()
    os.chmod(given, 0o600)
    for text in (str(given), "~/keys/model"):                                # a path given as text is no key
        report = run(world, ["model"], only=("L9",), keys={"model": text})
        assert results(report)[("L9", "model")]["detail"] == ("the key given as text looks like a path; a key file "
                                                             "is given as a pathlib.Path, so it was not used")
        assert text not in _shown(report) and str(tmp_path) not in _shown(report)
    assert sum(world.stubs.authorized.values()) == 0


def test_a_tokenize_difference_says_where_it_starts(world):
    """For MS-00a: enough to explain a difference, not only to see it."""
    world.stubs.breaks = {"X6"}
    report = run(world, ["model"], only=("X6",))
    changed = [t for t in report["tokenize"] if "first_difference" in t]
    assert changed and all(t["first_difference"]["token"] == 0 for t in changed)
    assert all(len(t["first_difference"]["ids"]) == render.BLOCK for t in changed)
    assert all(len(t["blocks"]) == -(-t["count"] // render.BLOCK) for t in report["tokenize"])
    recorded = render.reference(report["tokenize"], "m", {"machine": "a", "date": "b", "commit": "c", "command": "d"})
    assert set(recorded["conversations"]) == {t["conversation"] for t in report["tokenize"]}
    assert all(set(item) == set(render.RECORDED) - {"blocks_total"} for item in recorded["conversations"].values())


def test_the_blocks_kept_per_conversation_are_capped_and_the_record_says_so(world, monkeypatch):
    """A service answering far more ids than a conversation holds gives a bounded record (review R4)."""
    monkeypatch.setattr(render, "MAX_BLOCKS", 3)
    report = run(world, ["model"], only=("X6",))
    items = report["tokenize"]
    assert len(items) == 40 and all(len(t["blocks"]) <= 3 for t in items)
    cut = [t for t in items if "blocks_total" in t]
    assert cut and all(t["blocks_total"] == -(-t["count"] // render.BLOCK) > 3 for t in cut)
    assert all(t["count"] <= 3 * render.BLOCK for t in items if "blocks_total" not in t)
    assert results(report)[("X6", "model")]["status"] == "pass"              # the digest still covers every id
    recorded = render.reference(items, "m", {"machine": "a", "date": "b", "commit": "c", "command": "d"})
    assert all(recorded["conversations"][t["conversation"]]["blocks_total"] == t["blocks_total"] for t in cut)


# ---- 11. V1 sends what the client sends -----------------------------------------------------------------------------

def test_v1_sends_the_clients_own_request_byte_for_byte(world, monkeypatch):
    from neuroscifi.voice import engines
    fixed = uuid.UUID("12345678123456781234567812345678")
    monkeypatch.setattr(uuid, "uuid4", lambda: fixed)
    engine = engines.WhisperASR(f"http://127.0.0.1:{world.stubs.port('asr')}", world.keys["voice"],
                                "whisper-large-v3-turbo")
    engine.listeners = world.stubs.listeners
    engine.transcribe(voice.SILENCE, voice.SILENCE_RATE)
    found = results(run(world, ["voice"], only=("V1",)))
    assert found[("V1", "asr")]["status"] == "pass"
    assert len(world.stubs.bodies) == 2 and world.stubs.bodies[0] == world.stubs.bodies[1]
    assert set(found) == {("V1", "asr")}


# ---- 12. the conversations ------------------------------------------------------------------------------------------

def _generator():
    spec = importlib.util.spec_from_file_location("contract_conversations", ROOT / "scripts" /
                                                  "contract_conversations.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_the_shipped_conversations_are_what_the_generator_makes_now():
    generator = _generator()
    shipped = (PACKAGE / "conversations.json").read_text(encoding="utf-8")
    assert generator.text(generator.generate()) == shipped, (
        "the product's prompts changed: run `python scripts/contract_conversations.py --write`; the X6 reference "
        "then needs a new recording on the reference machine (MS-00a)")
    found = render.conversations()
    assert len(found) == 40 and [c["kind"] for c in found] == ["tools"] * 20 + ["schema"] * 10 + ["plain"] * 10
    assert len({c["id"] for c in found}) == 40
    for conversation in found:
        assert _symbol(conversation["source"]) is not None
        assert conversation["sha256"] == render.digest(conversation["tokenize"])
        assert conversation["tokenize"]["add_generation_prompt"] is True
        assert ("tools" in conversation["tokenize"]) == (conversation["kind"] == "tools")


# ---- 13. package data -------------------------------------------------------------------------------------------------

def test_every_json_file_of_the_package_is_package_data():
    data = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["setuptools"]["package-data"]
    patterns = data["neuroscifi.stack.contract"]
    found = sorted(PACKAGE.rglob("*.json"))
    assert {p.name for p in found} >= {"rows.json", "conversations.json"}
    for path in found:
        rel = path.relative_to(PACKAGE).as_posix()
        assert any(fnmatch.fnmatch(rel, pattern) for pattern in patterns), f"{rel} is not package data"
        item = resources.files("neuroscifi.stack.contract")
        for part in rel.split("/"):
            item = item.joinpath(part)
        assert json.loads(item.read_text(encoding="utf-8"))


# ---- 14. the stub replies say where they come from -------------------------------------------------------------------

def test_every_stub_reply_has_a_source_of_a_known_kind():
    replies = contract_stubs.REPLIES
    assert replies["format"] == "nsf-contract-replies/1"
    kinds = {}
    for name, item in replies["replies"].items():
        source = item["source"]
        kinds[source["kind"]] = kinds.get(source["kind"], 0) + 1
        if source["kind"] == "documentation":
            assert source["ref"] and source["fetched"] is False, name
        elif source["kind"] == "code":
            assert re.fullmatch(r"deploy/[a-z/_]+\.py: [A-Za-z_.]+", source["ref"]), name
        else:
            assert source["kind"] == "recording", name
            assert all(isinstance(source.get(k), str) and source[k] for k in ("machine", "date", "commit",
                                                                                 "command")), name
    assert set(kinds) == {"documentation", "code", "recording"}
