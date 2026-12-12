"""The platform probes of scripts/machine_probes/ (brief MS-05), tested where they can be: on Linux, and on the macOS
workflow's suite jobs. Every probe prints one record and exits 0; a probe that changes the machine refuses off a
GitHub-hosted macOS runner before it runs any command, and a test runs one ONLY through run_probe, with PATH an empty
folder (test_no_test_reaches_a_probe_but_through_the_listed_helpers checks this file's tree for any other route);
run_all.py fails when a probe crashes or passes its time limit, so a broken probe cannot pass as a recorded fact, and
stops it with SIGTERM first; the throwaway account is created and deleted only after two looks saw its name free (in
this process, with every command replaced); no probe prints the environment or names the machine; the JUnit summary,
the evidence collector and the workflow's machine.json step give what the maintainer reads."""
import ast
import importlib.util
import json
import os
import platform
import pwd
import re
import shutil
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[1]
FOLDER_NAME = "machine_probes"
PROBES = ROOT / "scripts" / FOLDER_NAME
DATA = ROOT / "tests" / "data" / "junit"
MACOS = (ROOT / ".github" / "workflows" / "macos.yml").read_text()
_spec = importlib.util.spec_from_file_location("machine_probes_common", PROBES / "_common.py")
common = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(common)

TOOLS = {"run_all", "junit_summary", "collect"}
ALL = sorted(p.stem for p in PROBES.glob("*.py") if not p.stem.startswith("_") and p.stem not in TOOLS)
SAFE = [name for name in ALL if name not in common.DESTRUCTIVE]
SECRET = "xyz-nsf-fake-secret-value"
REFUSAL_LEAD = ("this probe changes the machine (accounts, sudo, launchd jobs or the deploy scripts) and runs only on a "
                "GitHub-hosted macOS runner")
REASONS = {
    "GITHUB_ACTIONS": "GITHUB_ACTIONS is not true",
    "RUNNER_ENVIRONMENT": "RUNNER_ENVIRONMENT is not github-hosted",
    "platform": "not applicable on linux",
    "account": "the account is not the hosted runner's",
    "home": "the home folder is not the hosted runner's",
}


def probe_env(tmp_path: Path, **extra) -> dict:
    """A small environment built from nothing: no GITHUB_ACTIONS, no RUNNER_ENVIRONMENT, a fake secret."""
    (tmp_path / "home").mkdir(exist_ok=True)
    env = {"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "HOME": str(tmp_path / "home"), "LANG": "C.UTF-8",
           "NSF_FAKE_SECRET": SECRET}
    if os.environ.get("TMPDIR"):
        env["TMPDIR"] = os.environ["TMPDIR"]
    env.update(extra)
    return env


def empty_folder(tmp_path: Path, name: str) -> Path:
    folder = tmp_path / name
    folder.mkdir(exist_ok=True)
    return folder


def probe_text(name: str, suffix: str = "py") -> str:
    """The source of a file of the probe folder: read, never run."""
    return (PROBES / f"{name}.{suffix}").read_text()


def run_probe(name: str, env: dict, cwd: Path = ROOT):
    """The one way a test runs a real probe. A probe that changes the machine is run ONLY with PATH one empty folder
    and without the runner's variables: anything else is refused here, before anything runs, so a broken guard can
    never act on the machine the tests run on."""
    if name in common.DESTRUCTIVE:
        path = env.get("PATH", "")
        empty = bool(path) and os.pathsep not in path and Path(path).is_dir() and not any(Path(path).iterdir())
        if not empty or "GITHUB_ACTIONS" in env or "RUNNER_ENVIRONMENT" in env:
            raise AssertionError(f"{name} changes the machine: a test may run it only with PATH an empty folder")
    done = subprocess.run([sys.executable, str(PROBES / f"{name}.py")], capture_output=True, text=True, env=env,
                          cwd=cwd, timeout=300)
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    assert done.returncode == 0, done.stderr[-2000:]
    assert len(lines) == 1, done.stdout[:2000]
    return json.loads(lines[0]), done


def run_tool(tool: str, *args):
    """Runs junit_summary.py or collect.py, which read files and write one; any other name is refused."""
    if tool not in ("junit_summary", "collect"):
        raise AssertionError(f"{tool} is not a tool that only reads")
    return subprocess.run([sys.executable, str(PROBES / f"{tool}.py"), *map(str, args)], capture_output=True,
                          text=True, timeout=60)


def bash_guard(tmp_path: Path, variables: dict):
    """Sources bash32_guard.sh ALONE and calls hosted_runner_reasons. The body that runs the deploy scripts is in
    bash32.sh, which this never names, so it cannot run whatever the variables say."""
    env = {"PATH": str(empty_folder(tmp_path, "empty-path")), "HOME": str(tmp_path), **variables}
    return subprocess.run([shutil.which("bash"), "-c", '. "$1" && hosted_runner_reasons', "guard",
                           str(PROBES / "bash32_guard.sh")], capture_output=True, text=True, timeout=60, env=env,
                          cwd=tmp_path)


def run_bash32_unset(tmp_path: Path, with_guard: bool = True):
    """Runs bash32.sh itself, whose body runs the deploy scripts: ONLY with PATH an empty folder and none of the
    runner's variables (the environment is built here from nothing), in a folder without deploy scripts. Without the
    guard, a copy of bash32.sh alone runs."""
    script = PROBES / "bash32.sh"
    if not with_guard:
        alone = empty_folder(tmp_path, "alone")
        shutil.copy(script, alone)
        script = alone / script.name
    env = {"PATH": str(empty_folder(tmp_path, "empty-path")), "HOME": str(tmp_path)}
    return subprocess.run([shutil.which("bash"), str(script)], capture_output=True, text=True, timeout=60, env=env,
                          cwd=tmp_path)


def fake_folder(tmp_path: Path, probes: dict) -> Path:
    """A folder of fake probes (never a real one) with _common beside them."""
    folder = tmp_path / "probes"
    folder.mkdir()
    shutil.copy(PROBES / "_common.py", folder)
    for name, body in probes.items():
        (folder / f"{name}.py").write_text(body.format(name=name))
    return folder


def run_all(tmp_path: Path, probes: dict, *options):
    """run_all.py over a folder of fake probes: always with --dir."""
    folder = fake_folder(tmp_path, probes)
    out = tmp_path / "out"
    done = subprocess.run([sys.executable, str(PROBES / "run_all.py"), "--dir", str(folder), "--out", str(out),
                           "--timeout", "60", *options], capture_output=True, text=True, timeout=300,
                          env=probe_env(tmp_path))
    return done, json.loads((out / "run_all.json").read_text()), out


def start_fake(tmp_path: Path, body: str):
    """Starts one fake probe, written into a folder of the test's own, with _common beside it."""
    folder = fake_folder(tmp_path, {"fake": body})
    return subprocess.Popen([sys.executable, str(folder / "fake.py")], stdout=subprocess.DEVNULL,
                            stderr=subprocess.DEVNULL, env=probe_env(tmp_path))


def said(code, out: str = "", err: str = "") -> dict:
    """What common.run() returns for a command that answered `code` (None: no answer within its time limit)."""
    return {"returncode": code, "stdout": out, "stderr": err, "seconds": 0.0}


NOT_FOUND = said(56, err="<dscl_cmd> DS Error: -14136 (eDSRecordNotFound)\n")
OTHER_ERROR = said(1, err="<dscl_cmd> DS Error: -14987 (eDSServerTimeout)\n")
PRESENT = said(0, out="UniqueID: 502\n")
LISTED = said(0, out="_www\ndaemon\nrunner\nroot\n")
DONE = said(0)
KEYS = {"-read": "read", "-list": "list", "-addUser": "add", "-deleteUser": "delete"}


def fake_commands(monkeypatch, answers: dict) -> list:
    """In this process: common.run and common.spawn replaced, so nothing runs. `answers` maps a command (read, list,
    add, delete) to its answers, taken in turn, the last one repeated; an answer is a dict or a callable. Returns the
    commands asked, in order."""
    answers = {"add": [DONE], "delete": [DONE], **{key: list(value) for key, value in answers.items()}}
    asked = []

    def run(argv, timeout=15, redact=(), **kwargs):
        key = next(KEYS[arg] for arg in argv if arg in KEYS)
        asked.append(key)
        answer = answers[key].pop(0) if len(answers[key]) > 1 else answers[key][0]
        return answer() if callable(answer) else dict(answer)

    monkeypatch.setattr(common, "run", run)
    monkeypatch.setattr(common, "spawn", lambda argv: None)
    monkeypatch.setattr(common.time, "sleep", lambda seconds: None)
    return asked


@pytest.fixture
def sigterm():
    """SIGTERM's handler as it was before the test, put back after it."""
    before = signal.getsignal(signal.SIGTERM)
    yield before
    signal.signal(signal.SIGTERM, before)


def test_the_probes_are_the_briefs_and_five_of_them_change_the_machine():
    """MS-05's fifteen, MS-15.0's http_server_start (the 35 s server start of the first macOS run), MS-15.1's
    tmp_group (the group of a new folder in the temporary folder) and RECURSIVE R7-A's train_backend (can the
    optional adapter train here), which read only."""
    assert set(ALL) == {"rlimits", "flock_dirfd", "af_unix", "fullfsync", "start_method", "numerics", "memory_facts",
                        "sandbox", "metal", "hostname", "sudo_and_accounts", "listener_owner", "peer_credentials",
                        "launchd", "bash32", "http_server_start", "tmp_group", "train_backend"}
    assert len(ALL) == 18
    assert set(common.DESTRUCTIVE) == {"sudo_and_accounts", "listener_owner", "peer_credentials", "launchd", "bash32"}
    assert probe_text("bash32", "sh") and probe_text("bash32_guard", "sh")


def test_the_launchd_probe_renders_its_agents_with_neuroscifis_adapter_and_lints_them():
    """MS-17: the runner's restart facts are about the plists the launchd adapter writes
    (neuroscifi.machine.darwin.launchd), each checked by plutil -lint."""
    text = probe_text("launchd")
    assert "from neuroscifi.machine.darwin.launchd import Launchd" in text and '"plutil", "-lint"' in text
    assert "adapter.render(" in text and "plistlib.dump" not in text


@pytest.mark.parametrize("name", common.DESTRUCTIVE)
def test_run_probe_refuses_a_destructive_probe_with_a_path_that_finds_commands(name, tmp_path):
    for env in (probe_env(tmp_path),                                                   # the real PATH
                probe_env(tmp_path, PATH=f"{empty_folder(tmp_path, 'e')}{os.pathsep}/usr/bin"),
                probe_env(tmp_path, PATH=str(empty_folder(tmp_path, 'e')), GITHUB_ACTIONS="true")):
        with pytest.raises(AssertionError, match="only with PATH an empty folder"):
            run_probe(name, env)


# The H1 meta-test's rules, by top-level function of this file ("<module>": the statements outside any function).
STARTS_PROCESSES = {"run_probe", "run_tool", "bash_guard", "run_bash32_unset", "run_all", "start_fake",
                    "test_every_macos_job_first_records_its_machine_as_valid_json"}
NAMES_PROBE_FILES = {"<module>", "probe_text", "run_probe", "run_tool", "bash_guard", "run_bash32_unset",
                     "fake_folder", "run_all", "start_fake", "chmod_shim"}
IMPORTS = {"ast", "importlib.util", "json", "os", "platform", "pwd", "re", "shutil", "signal", "socket", "subprocess",
           "sys", "time", "pathlib", "types", "pytest"}
SUBPROCESS_DATA = {"PIPE", "DEVNULL", "STDOUT", "TimeoutExpired"}
COMMANDS_OF_COMMON = {"run", "spawn", "stop", "second_account", "_look", "_read", "_listed"}
NEVER = {"exec", "eval", "compile", "__import__", "globals", "vars", "pytester", "testdir"}
LOADING = {"_spec = importlib.util.spec_from_file_location('machine_probes_common', PROBES / '_common.py')",
           "common = importlib.util.module_from_spec(_spec)", "_spec.loader.exec_module(common)"}
BASH_BODY = "bash32.sh"
OS_STARTS = ("exec", "spawn", "posix_spawn", "fork", "system", "popen", "startfile")
FILE_ENDINGS = (".py", ".sh")


def _problems(tree: ast.Module) -> list:
    """Every node of this file's tree that could reach a probe (or a command of _common) outside the listed helpers."""
    parent = {child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    names = [getattr(top, "name", "<module>") for top in tree.body]
    problems = [f"defined twice: {name}" for name in set(names) if name != "<module>" and names.count(name) > 1]
    for top in tree.body:
        scope = getattr(top, "name", "<module>")
        faked_at = min((node.lineno for node in ast.walk(top) if isinstance(node, ast.Call)
                        and isinstance(node.func, ast.Name) and node.func.id == "fake_commands"), default=None)
        for node in ast.walk(top):
            where = f"{scope}:{getattr(node, 'lineno', '?')}: {ast.unparse(node)[:80]}"
            if isinstance(node, ast.Import):
                if any(alias.name not in IMPORTS or alias.asname for alias in node.names):
                    problems.append(where)
            elif isinstance(node, ast.ImportFrom) and node.module not in ("pathlib", "types"):
                problems.append(where)
            elif isinstance(node, ast.Name):
                if node.id in NEVER or (node.id == "PROBES" and scope not in NAMES_PROBE_FILES):
                    problems.append(where)
                loading = scope == "<module>" and ast.unparse(top) in LOADING      # common's two loading lines
                if node.id in ("subprocess", "os", "sys", "importlib", "common", "_spec") and not loading:
                    up = parent.get(node)
                    if isinstance(up, ast.Attribute) and up.value is node:
                        continue
                    setattr_call = (isinstance(up, ast.Call) and ast.unparse(up.func) == "monkeypatch.setattr"
                                    and node.id == "common" and up.args and up.args[0] is node)
                    if not setattr_call:
                        problems.append(where)
                    elif (len(up.args) > 1 and isinstance(up.args[1], ast.Constant)
                          and up.args[1].value in COMMANDS_OF_COMMON and scope != "fake_commands"):
                        problems.append(where)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value.endswith(FILE_ENDINGS) and scope not in NAMES_PROBE_FILES:
                    problems.append(where)
                if FOLDER_NAME in node.value and scope != "<module>":
                    problems.append(where)
            elif isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                owner, attr = node.value.id, node.attr
                if owner == "subprocess" and attr not in SUBPROCESS_DATA and scope not in STARTS_PROCESSES:
                    problems.append(where)
                elif owner == "os" and attr.startswith(OS_STARTS):
                    problems.append(where)
                elif owner == "sys" and attr in ("path", "modules", "meta_path"):
                    problems.append(where)
                elif owner in ("importlib", "_spec") and scope != "<module>":
                    problems.append(where)
                elif owner == "common" and attr in COMMANDS_OF_COMMON and (faked_at is None or faked_at > node.lineno):
                    problems.append(where)
            if isinstance(node, ast.Attribute) and node.attr == "exec_module" and scope != "<module>":
                problems.append(where)
    functions = {top.name: top for top in tree.body if isinstance(top, ast.FunctionDef)}
    guard = functions["run_probe"].body[1]                    # after the docstring: the refusal, before any process
    if not (isinstance(guard, ast.If) and any(isinstance(n, ast.Raise) for n in ast.walk(guard))):
        problems.append("run_probe does not refuse first")
    if "'--dir'" not in ast.unparse(functions["run_all"]):
        problems.append("run_all does not pass --dir")
    if repr(BASH_BODY) in ast.unparse(functions["bash_guard"]) or repr(BASH_BODY) not in ast.unparse(
            functions["run_bash32_unset"]):
        problems.append("bash_guard names the bash body, or run_bash32_unset does not")
    dicts = [n for n in ast.walk(functions["run_bash32_unset"]) if isinstance(n, ast.Dict)]
    stores = [n for n in ast.walk(functions["run_bash32_unset"])
              if isinstance(n, ast.Subscript) and isinstance(n.ctx, ast.Store)
              or isinstance(n, ast.Attribute) and n.attr in ("update", "setdefault")]
    if len(dicts) != 1 or [ast.literal_eval(k) for k in dicts[0].keys if k] != ["PATH", "HOME"] or None in \
            dicts[0].keys or stores:
        problems.append("run_bash32_unset's environment is not PATH and HOME alone")
    return problems


def chmod_shim(tmp_path: Path) -> Path:
    """A folder with a sitecustomize that makes os.chmod raise EPERM for a set-group mode, for a child's PYTHONPATH."""
    shim = empty_folder(tmp_path, "shim")
    (shim / "sitecustomize.py").write_text(
        "import os\nreal = os.chmod\n\n\ndef chmod(path, mode, *args, **kwargs):\n"
        "    if mode & 0o2000:\n        raise PermissionError(1, 'refused')\n"
        "    return real(path, mode, *args, **kwargs)\n\n\nos.chmod = chmod\n")
    return shim


def test_tmp_group_still_prints_its_record_when_chmod_answers_with_an_error(tmp_path):
    """A system may refuse the set-group chmod instead of dropping the bit silently. The child process gets
    chmod_shim's folder on PYTHONPATH, so os.chmod raises EPERM for a set-group mode: the probe records the errno name and still
    measures the other facts."""
    shim = chmod_shim(tmp_path)
    record, _ = run_probe("tmp_group", probe_env(tmp_path, PYTHONPATH=str(shim)))
    assert record["status"] == "ok"
    for scenario in ("in_the_temp_folder_as_it_comes", "after_chown_to_the_effective_group"):
        facts = record["facts"][scenario]
        assert facts["chmod_2770_error"] == "EPERM" and "set_group_bit_stays_after_chmod_2770" not in facts, facts
        assert isinstance(facts["file_has_the_folders_group"], bool)
        assert isinstance(facts["folder_group_is_the_temp_folders_group"], bool)


def test_no_test_reaches_a_probe_but_through_the_listed_helpers():
    """Structural, over this file's syntax tree: the probe folder and probe file names are named only by the helpers
    that read a probe's text (probe_text) or run one (run_probe, refusing first; the fake-probe runs, run_all with
    --dir; the two read-only tools; the bash guard sourced alone; bash32.sh with PATH and HOME alone); a process is
    started only by those helpers; nothing imports a probe, or loads code by name, or alters sys.path; a command of
    _common (run, spawn, second_account, ...) is called only after fake_commands replaced them."""
    problems = _problems(ast.parse(Path(__file__).read_text()))
    assert problems == [], "\n".join(problems)


def test_no_other_test_file_names_the_probe_folder():
    """A plain read of every file under tests/ (byte-compiled caches aside): only this file and test_ci_shards.py,
    which reads the workflow, may name the probe folder."""
    tests = ROOT / "tests"
    naming = [str(p.relative_to(tests)) for p in tests.rglob("*") if p.is_file() and "__pycache__" not in p.parts
              and p != Path(__file__).resolve() and not (p.parent == tests and p.stem == "test_ci_shards")
              and FOLDER_NAME.encode() in p.read_bytes()]
    assert naming == []


@pytest.mark.parametrize("name", ALL)
def test_every_probe_has_a_main_and_prints_one_record_and_nothing_of_the_environment_or_the_machine(name, tmp_path):
    tree = ast.parse(probe_text(name))
    assert any(isinstance(node, ast.FunctionDef) and node.name == "main" for node in tree.body)
    assert 'if __name__ == "__main__":\n    main()' in probe_text(name)
    if name in common.DESTRUCTIVE:
        record, done = run_probe(name, probe_env(tmp_path, PATH=str(empty_folder(tmp_path, "empty-path"))),
                                 cwd=empty_folder(tmp_path, "cwd"))
    else:
        record, done = run_probe(name, probe_env(tmp_path))
    assert set(record) == common.RECORD_KEYS and record["probe"] == name and isinstance(record["facts"], dict)
    assert record["status"] in (("refused",) if name in common.DESTRUCTIVE else ("ok", "unsupported"))
    out = done.stdout
    assert SECRET not in out and "NSF_FAKE_SECRET" not in out          # never the environment
    assert set(record["machine"]) <= {"platform", "system", "machine", "python", "ImageOS", "ImageVersion"}
    # A refusal's sentence is the program's own fixed words, and they say "runner" (GitHub's hosted account has that
    # name). It is held to be exactly those words and then left out of the search below, which is for values READ
    # from the machine: without this the search fails wherever the tests' own account is named "runner" (GitHub's
    # Linux runner: the five refusals failed there on the first push).
    searched = out
    if record["status"] == "refused":
        assert set(record["facts"]) == {"reason"}
        lead, colon, listed = record["facts"]["reason"].partition(": ")
        assert lead == REFUSAL_LEAD and colon and set(listed.split("; ")) <= set(REASONS.values()), record["facts"]
        assert out.count(record["facts"]["reason"]) == 1
        searched = out.replace(record["facts"]["reason"], "")
    # The same for a case a read-only probe did not run: its reason is one of the program's fixed sentences (it too
    # says "runner"; this failed on GitHub's Linux runner on the push that added http_server_start). It is held to
    # be exactly that sentence, once, and then left out of the search.
    for case, fact in record["facts"].items():
        if isinstance(fact, dict) and "not_run" in fact:
            assert fact == {"answered": False, "not_run": common.HOSTED_ONLY_CASES[case]}, fact
            assert searched.count(fact["not_run"]) == 1
            searched = searched.replace(fact["not_run"], "")
    # the whole record, `machine` included: never the account, its home or the host's name (any case)
    account = pwd.getpwuid(os.getuid())
    hosts = {n for full in (platform.node(), socket.gethostname()) for n in (full, full.split(".")[0])}
    for private in (account.pw_dir, str(tmp_path / "home"), account.pw_name, *hosts):
        if len(private) >= 4:                                         # a 1-3 letter name could match by chance
            assert private.lower() not in searched.lower(), f"{name} printed {private!r}"
    assert all(quad.startswith("127.") for quad in re.findall(r"\b\d{1,3}(?:\.\d{1,3}){3}\b", out))


HTTP_CASES = ("getfqdn_loopback", "getfqdn_own_name", "threading_http_server", "tcp_server")
HOSTED_EVIDENCE = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}
# A test-owned stand-in that every Python process started with its folder on PYTHONPATH loads (site imports it):
# it logs each name-service call of the socket module as loopback, OWN (this computer's own name, or none given) or
# other, and refuses, without making it, every call that is not about 127.0.0.1. The probe knows nothing of it.
RESOLVER_GUARD = "sitecustomize.py"
RESOLVER_GUARD_SOURCE = '''import os
import socket
from pathlib import Path

LOG = Path(__file__).with_name("resolver-calls.log")
OWN = {n.lower() for n in ("", "0.0.0.0", "::", socket.gethostname(), socket.gethostname().split(".")[0])}


def _kind(value):
    value = value[0] if isinstance(value, tuple) else value
    text = (value.decode() if isinstance(value, bytes) else "" if value is None else str(value)).strip()
    return "loopback" if text in ("127.0.0.1", "localhost") else "OWN" if text.lower() in OWN else "other"


def _guarded(name, real):
    def call(*args, **kwargs):
        kind = _kind(args[0] if args else "")
        with LOG.open("a") as log:
            log.write(f"{os.getpid()} {name} {kind}\\n")
        if kind != "loopback":
            raise OSError("the test's stand-in refused a name-service call that is not about 127.0.0.1")
        return real(*args, **kwargs)
    return call


for _name in ("getfqdn", "gethostbyaddr", "gethostbyname", "gethostbyname_ex", "getaddrinfo", "getnameinfo"):
    setattr(socket, _name, _guarded(_name, getattr(socket, _name)))
'''


def test_only_the_hosted_runners_evidence_adds_the_own_name_case():
    """The case list is a pure function of the evidence: the hosted runner's variables are shown to it here, never
    to a real run."""
    assert common.cases_to_run(HTTP_CASES, HOSTED_EVIDENCE) == list(HTTP_CASES)
    off = [case for case in HTTP_CASES if case != "getfqdn_own_name"]
    for evidence in ({}, {"GITHUB_ACTIONS": "true"}, {**HOSTED_EVIDENCE, "RUNNER_ENVIRONMENT": "self-hosted"}):
        assert common.cases_to_run(HTTP_CASES, evidence) == off, evidence
    assert set(common.HOSTED_ONLY_CASES) == {"getfqdn_own_name"}


def test_off_a_hosted_runner_the_http_server_probe_never_asks_for_this_computers_name(tmp_path):
    """One real run with the test's environment (no GITHUB_ACTIONS), under the resolver stand-in: the own-name case is
    recorded as not run, the only name-service calls of the probe and its children are about 127.0.0.1 (cases a and
    c, twice each: so the stand-in was in the children), and the run takes no longer than its measured cases and
    3 s (the own-name lookup took 5 s a call on the machine this was written on). The facts hold numbers and
    booleans only, but for that fixed reason: a name a lookup returned would be a string."""
    guard = empty_folder(tmp_path, "resolver-guard")
    (guard / RESOLVER_GUARD).write_text(RESOLVER_GUARD_SOURCE)
    start = time.monotonic()
    record, _ = run_probe("http_server_start", probe_env(tmp_path, PYTHONPATH=str(guard)))
    elapsed = time.monotonic() - start
    calls = [line.split()[1:] for line in (guard / "resolver-calls.log").read_text().splitlines()]
    assert calls.count(["getfqdn", "loopback"]) == 4 and all(kind == "loopback" for _, kind in calls), calls
    facts = record["facts"]
    assert record["status"] == "ok" and set(facts) == {"limit_s_per_child", *HTTP_CASES}
    assert facts["getfqdn_own_name"] == {"answered": False, "not_run": common.HOSTED_ONLY_CASES["getfqdn_own_name"]}
    measured = sum(facts[case]["child_ms"] for case in HTTP_CASES if case != "getfqdn_own_name") / 1000
    assert elapsed < measured + 3, (elapsed, measured)
    assert 4 * facts["limit_s_per_child"] < 300                               # run_all's limit for one probe
    # its worst case on the runner (four children at their limit) is in the sum the probe step's limit rests on
    assert f"http_server_start {4 * facts['limit_s_per_child']};" in " ".join(common.__doc__.split())

    def leaves(value):
        if isinstance(value, dict):
            for inner in value.values():
                yield from leaves(inner)
        else:
            yield value

    assert all(isinstance(leaf, (bool, int, float)) for leaf in leaves({**facts, "getfqdn_own_name": {}})), facts
    for case in HTTP_CASES:
        if case == "getfqdn_own_name":
            continue
        fact = facts[case]
        assert fact["answered"] is True and fact["stopped_at_limit"] is False, fact
        assert set(fact) == {"answered", "stopped_at_limit", "child_ms", "first", "second"}
        for step in ("first", "second"):
            expected = {"ms"} if case == "tcp_server" else {"ms", "result"}
            assert set(fact[step]) == expected and fact[step]["ms"] >= 0, fact
            if "result" in fact[step]:
                assert set(fact[step]["result"]) == {"is_the_address", "is_localhost", "is_gethostname", "has_a_dot",
                                                     "ends_with_local"}


def test_the_host_name_and_the_home_folder_are_scrubbed_from_machine_and_error_texts():
    node = platform.node()
    assert common.scrub(f"Linux-1.0-{node.upper()}-x {node.split('.')[0]}") == "Linux-1.0-<host>-x <host>"
    assert common.tail({"stderr": f"no file at {Path.home()}/lib/x.txt\n"}) == "no file at ~/lib/x.txt"
    if len(node) > 2:
        assert all(node.lower() not in value.lower() for value in common.machine().values())


PYTHON_VERSION = "3.12.8 (main, Dec  3 2024, 18:42:41) [Clang 18.1.8 ]"
MAC_PLATFORM = "macOS-26.1-arm64-arm-64bit"


def fake_host(monkeypatch, host: str, release: str = "25.1.0", text: str = MAC_PLATFORM, system: str = "Darwin"):
    """In this process: the host name, the platform strings and sys.version replaced by test values."""
    monkeypatch.setattr(common.platform, "node", lambda: host)
    monkeypatch.setattr(common.socket, "gethostname", lambda: host)
    monkeypatch.setattr(common.platform, "platform", lambda: text)
    monkeypatch.setattr(common.platform, "release", lambda: release)
    monkeypatch.setattr(common.platform, "system", lambda: system)
    monkeypatch.setattr(common.platform, "machine", lambda: "arm64")
    monkeypatch.setattr(common.sys, "version", PYTHON_VERSION)
    for key in ("ImageOS", "ImageVersion"):
        monkeypatch.delenv(key, raising=False)


@pytest.mark.parametrize("host", ["arm", "Mac", "main", "a", "clang"])
def test_a_host_named_like_part_of_the_machine_facts_damages_none_of_them(host, monkeypatch):
    """The reviewer's examples: a host called arm, Mac, main, a or clang leaves arm64, macOS-26.1-...-arm-64bit and
    `(main, ... [Clang ...` as they are (only the kernel release can carry the host name, and Darwin's is numeric)."""
    fake_host(monkeypatch, host)
    assert common.machine() == {"machine": "arm64", "python": PYTHON_VERSION, "platform": MAC_PLATFORM}
    assert common.machine(commands_allowed=False)["system"] == "Darwin 25.1.0"


@pytest.mark.parametrize("host, text, scrubbed", [
    ("arm", "arm64 armv8 farm", "arm64 armv8 farm"),
    ("Mac", "macOS-26.1 MacBook iMac", "macOS-26.1 MacBook iMac"),
    ("main", "domain mainline mainland", "domain mainline mainland"),
    ("a", "a file at /x/a.txt", "<host> file at /x/<host>.txt"),      # words holding `a` stay; a token that IS it goes
    ("kestrel", "Linux-7.3.0-3.1-KESTREL-x86_64 kestrel.lan", "Linux-7.3.0-3.1-<host>-x86_64 <host>.lan"),
])
def test_the_scrub_replaces_the_host_name_only_as_a_whole_token(host, text, scrubbed, monkeypatch):
    fake_host(monkeypatch, host)
    assert common.scrub(text) == scrubbed


@pytest.mark.parametrize("release, text, expected", [
    ("7.3.0-3.1-kestrel", "Linux-7.3.0-3.1-kestrel-x86_64-with-glibc2.42",
     "Linux-7.3.0-3.1-<host>-x86_64-with-glibc2.42"),
    ("7.3.0 kestrel", "Linux-7.3.0-kestrel-x86_64-with-glibc2.42", "Linux-7.3.0-<host>-x86_64-with-glibc2.42"),
])
def test_a_kernel_release_named_after_the_host_loses_the_name(release, text, expected, monkeypatch):
    """The case of this machine: the name between hyphens in the release; and a release platform() reshaped."""
    fake_host(monkeypatch, "kestrel", release=release, text=text, system="Linux")
    assert common.machine()["platform"] == expected
    assert common.machine(commands_allowed=False)["system"] == f"Linux {release.replace('kestrel', '<host>')}"


def test_a_uid_without_an_account_entry_is_not_the_runners_and_crashes_nothing(monkeypatch, capsys, sigterm):
    """A container started with --user 12345: pwd.getpwuid raises KeyError. The scrub knows no account home, a
    record is still written, and the guard refuses for the account and the home only."""
    def no_entry(uid):
        raise KeyError(f"getpwuid(): uid not found: {uid}")

    monkeypatch.setattr(common.pwd, "getpwuid", no_entry)
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    monkeypatch.setenv("RUNNER_ENVIRONMENT", "github-hosted")
    monkeypatch.setattr(common.sys, "platform", "darwin")
    monkeypatch.setattr(common, "COMMANDS", [])
    assert common.scrub("a fact") == "a fact"
    common.emit("x", "ok", {}, commands_allowed=False)
    assert json.loads(capsys.readouterr().out)["status"] == "ok"
    with pytest.raises(SystemExit) as stopped:
        common.require_hosted_runner("x")
    assert stopped.value.code == 0
    reason = json.loads(capsys.readouterr().out)["facts"]["reason"]
    assert [key for key in REASONS if REASONS[key] in reason] == ["account", "home"]


@pytest.mark.parametrize("name", common.DESTRUCTIVE)
def test_a_destructive_probe_off_a_hosted_runner_refuses_and_runs_no_command(name, tmp_path):
    """PATH is an empty folder and the working folder another: a command the probe tried would not be found, and
    it would show in `commands`."""
    record, done = run_probe(name, probe_env(tmp_path, PATH=str(empty_folder(tmp_path, "empty-path"))),
                             cwd=empty_folder(tmp_path, "cwd"))
    assert record["status"] == "refused" and record["commands"] == [] and done.stderr == ""
    assert REASONS["GITHUB_ACTIONS"] in record["facts"]["reason"]
    assert "platform" not in record["machine"]                         # platform.platform() asks `uname -p`


ALLOWED_FROM_COMMON = {"emit", "require_hosted_runner", "run", "tail", "scrub", "second_account", "spawn", "stop",
                       "SECOND_ACCOUNT", "OTHER_PYTHON"}


@pytest.mark.parametrize("name", common.DESTRUCTIVE)
def test_a_destructive_probe_asks_before_anything_else(name):
    """Its module imports only allowed names from _common and calls nothing at module level but main() under the
    __main__ guard; its main() calls require_hosted_runner(NAME) first."""
    tree = ast.parse(probe_text(name))
    imports = [node for node in tree.body if isinstance(node, (ast.Import, ast.ImportFrom))]
    assert [getattr(node, "module", None) for node in imports] == ["_common"]
    assert {alias.name for alias in imports[0].names} <= ALLOWED_FROM_COMMON
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
            continue
        if isinstance(node, ast.If) and ast.unparse(node.test) == "__name__ == '__main__'":
            assert ast.unparse(node).splitlines()[1:] == ["    main()"]
            continue
        assert not any(isinstance(inner, ast.Call) for inner in ast.walk(node)), ast.unparse(node)
    main = next(node for node in tree.body if isinstance(node, ast.FunctionDef) and node.name == "main")
    first = main.body[0]
    assert isinstance(first, ast.Expr) and isinstance(first.value, ast.Call)
    assert first.value.func.id == "require_hosted_runner" and first.value.args[0].id == "NAME"


def test_only_the_destructive_probes_call_the_refusal():
    calling = {name for name in ALL if "require_hosted_runner(NAME)" in probe_text(name)}
    assert calling == set(common.DESTRUCTIVE)


HOSTED = {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted", "platform": "darwin", "account": "runner",
          "home": "/Users/runner"}
WRONG = {"GITHUB_ACTIONS": None, "RUNNER_ENVIRONMENT": "self-hosted", "platform": "linux", "account": "someone",
         "home": "/Users/someone"}


@pytest.mark.parametrize("failing", [(), *[(key,) for key in HOSTED], ("account", "home"), tuple(HOSTED)])
def test_the_refusal_passes_only_a_github_hosted_macos_runner_and_names_each_failed_condition(
        failing, monkeypatch, capsys, sigterm):
    """In this process, with sys.platform and the account database patched: nothing is run either way. A refusal
    names exactly the conditions that failed, and no name or path of the machine."""
    settings = {key: (WRONG if key in failing else HOSTED)[key] for key in HOSTED}
    for key in ("GITHUB_ACTIONS", "RUNNER_ENVIRONMENT"):
        if settings[key] is None:
            monkeypatch.delenv(key, raising=False)
        else:
            monkeypatch.setenv(key, settings[key])
    monkeypatch.setattr(common.sys, "platform", settings["platform"])
    monkeypatch.setattr(common.pwd, "getpwuid",
                        lambda uid: SimpleNamespace(pw_name=settings["account"], pw_dir=settings["home"]))
    monkeypatch.setattr(common, "COMMANDS", [])
    if failing:
        with pytest.raises(SystemExit) as stopped:
            common.require_hosted_runner("x")
        assert stopped.value.code == 0
        record = json.loads(capsys.readouterr().out)
        assert record["status"] == "refused" and record["commands"] == []
        reason = record["facts"]["reason"]
        assert [key for key in HOSTED if REASONS[key] in reason] == list(failing)
        assert "someone" not in reason and "/Users" not in reason
        assert signal.getsignal(signal.SIGTERM) == sigterm
    else:
        assert common.require_hosted_runner("x") is None
        assert capsys.readouterr().out == ""
        assert signal.getsignal(signal.SIGTERM) is common._stop_on_sigterm       # SIGTERM -> cleanup


def expected_reasons(variables: dict) -> set:
    """What the bash guard names here, with `variables` set: the home always (HOME is a temporary folder)."""
    expected = {"home"} | {key for key in ("GITHUB_ACTIONS", "RUNNER_ENVIRONMENT") if key not in variables}
    if sys.platform != "darwin":
        expected.add("platform")
    if sys.platform != "darwin" or pwd.getpwuid(os.getuid()).pw_name != "runner":
        expected.add("account")
    return expected


@pytest.mark.parametrize("variables", [{}, {"GITHUB_ACTIONS": "true"}, {"RUNNER_ENVIRONMENT": "github-hosted"},
                                       {"GITHUB_ACTIONS": "true", "RUNNER_ENVIRONMENT": "github-hosted"}],
                         ids=["none", "actions", "environment", "both"])
def test_the_bash_guard_alone_refuses_off_a_hosted_runner_and_names_what_failed(variables, tmp_path):
    """The guard's own logic, sourced without bash32.sh: with both variables set, the platform, account and home
    conditions still refuse here."""
    done = bash_guard(tmp_path, variables)
    assert (done.returncode, done.stderr) == (1, "")
    assert {key for key in REASONS if REASONS[key] in done.stdout} == expected_reasons(variables)
    assert str(tmp_path) not in done.stdout


def test_the_bash_guard_file_defines_one_function_and_runs_nothing():
    lines = [line for line in probe_text("bash32_guard", "sh").splitlines()
             if line.strip() and not line.lstrip().startswith("#")]
    assert lines[0] == "hosted_runner_reasons() {" and lines[-1] == "}"
    assert [line for line in lines if not line.startswith(" ")] == [lines[0], lines[-1]]


@pytest.mark.parametrize("with_guard", [True, False], ids=["guard", "guard-missing"])
def test_bash32_sh_refuses_before_its_body_and_when_its_guard_cannot_run(with_guard, tmp_path):
    """bash32.sh itself, with none of the runner's variables and PATH an empty folder: refused, by its guard or,
    when the guard file is missing, because the guard could not run."""
    done = run_bash32_unset(tmp_path, with_guard)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith("refused\t") and done.stdout.count("\n") == 1
    if with_guard:
        assert {key for key in REASONS if REASONS[key] in done.stdout} == expected_reasons({})
    else:
        assert done.stdout.endswith(": the guard could not run\n")
    assert str(tmp_path) not in done.stdout


def _function(source: str, name: str) -> ast.FunctionDef:
    return next(node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef) and node.name == name)


ACCOUNT_CASES = {   # what dscl and sysadminctl answer; the commands asked; `created` in the end
    "free-twice": ({"read": [NOT_FOUND, PRESENT, NOT_FOUND], "list": [LISTED]},
                   ["read", "list", "add", "read", "delete", "read"], True),
    "read-other-error": ({"read": [OTHER_ERROR]}, ["read"] * 3, None),
    "read-no-answer": ({"read": [said(None)]}, ["read"] * 3, None),
    "read-exit-0-no-uid": ({"read": [said(0, out="RecordName: nsfprobe2\n")]}, ["read"] * 3, None),
    "read-finds-it": ({"read": [PRESENT]}, ["read"], None),
    "list-names-it": ({"read": [NOT_FOUND], "list": [said(0, out="daemon\nNSFprobe2\nrunner\n")]}, ["read", "list"],
                      None),
    "list-fails": ({"read": [NOT_FOUND], "list": [said(1, err="DS Error: -14987")]}, ["read", "list"], None),
    "list-not-whole": ({"read": [NOT_FOUND], "list": [said(0, out="daemon\n")]}, ["read", "list"], None),
    "sysadminctl-says-it-exists": ({"read": [NOT_FOUND], "list": [LISTED],
                                    "add": [said(0, err="### Error:-14135 eDSRecordAlreadyExists\n")]},
                                   ["read", "list", "add"], False),
}


@pytest.mark.parametrize("case", ACCOUNT_CASES)
def test_the_second_account_is_created_and_deleted_only_after_two_looks_saw_the_name_free(case, monkeypatch,
                                                                                          sigterm):
    """In this process, every command replaced (fake_commands): `absent` only from dscl's own not-found answer, a
    second look by `dscl -list`, no deletion when sysadminctl says the account existed, and the record says which."""
    answers, asked, created = ACCOUNT_CASES[case]
    commands = fake_commands(monkeypatch, answers)
    with common.second_account() as account:
        pass
    assert commands == asked
    assert account["created"] is created and account["steps"][0].startswith("before: dscl -read ")
    if case == "free-twice":
        assert account["uid"] == 502 and account["deletion_confirmed"] is True
        assert account["steps"] == ["before: dscl -read absent, dscl -list absent", "create: dscl -read present",
                                    "delete: dscl -read absent"]
    elif case == "sysadminctl-says-it-exists":
        assert account["steps"][1:] == ["create: sysadminctl says it exists already",
                                        "delete: not attempted, the account is not ours"]
    else:
        assert account["error"].endswith("nothing created or deleted") and len(account["steps"]) == 1


def test_a_sigterm_during_the_creation_still_deletes_what_it_made(monkeypatch, sigterm):
    """S2: SIGTERM arrives while sysadminctl -addUser runs (the handler's SystemExit, raised in common.run)."""
    def cut_short():
        raise SystemExit(143)

    commands = fake_commands(monkeypatch, {"read": [NOT_FOUND], "list": [LISTED], "add": [cut_short]})
    with pytest.raises(SystemExit):
        with common.second_account():
            pass
    assert commands == ["read", "list", "add", "delete", "read"]


def test_the_try_that_deletes_opens_before_the_creation():
    """S2, structurally: in second_account(), -addUser is inside the try whose finally runs -deleteUser, and nothing
    is called between the check that the name is free and that try; the finally first ignores SIGTERM."""
    function = _function(probe_text("_common"), "second_account")
    attempt = next(node for node in function.body if isinstance(node, ast.Try))
    inside = {id(node) for statement in attempt.body for node in ast.walk(statement)}
    adds = [node for node in ast.walk(function) if isinstance(node, ast.Constant) and node.value == "-addUser"]
    assert adds and all(id(node) in inside for node in adds)
    assert "'-deleteUser'" in ast.unparse(attempt.finalbody)
    free = max(k for k, node in enumerate(function.body) if isinstance(node, ast.If)
               and any(isinstance(inner, ast.Return) for inner in ast.walk(node)))
    between = function.body[free + 1:function.body.index(attempt)]
    assert not any(isinstance(node, ast.Call) for statement in between for node in ast.walk(statement))
    assert ast.unparse(attempt.finalbody[0]) == "signal.signal(signal.SIGTERM, signal.SIG_IGN)"


def test_the_sigterm_handler_first_ignores_every_later_sigterm(sigterm):
    assert ast.unparse(_function(probe_text("_common"), "_stop_on_sigterm").body[0]) == \
        "signal.signal(signal.SIGTERM, signal.SIG_IGN)"
    signal.signal(signal.SIGTERM, common._stop_on_sigterm)
    with pytest.raises(SystemExit) as stopped:
        common._stop_on_sigterm(signal.SIGTERM, None)
    assert stopped.value.code == 128 + signal.SIGTERM and signal.getsignal(signal.SIGTERM) == signal.SIG_IGN


def test_a_sigterm_during_the_deletion_does_not_cut_it_short(monkeypatch, sigterm):
    """S3: the handler a destructive probe has on the runner is installed, and SIGTERM arrives while
    sysadminctl -deleteUser runs: the deletion and its check still finish."""
    def terminated_meanwhile():
        os.kill(os.getpid(), signal.SIGTERM)
        return dict(DONE)

    commands = fake_commands(monkeypatch, {"read": [NOT_FOUND, PRESENT, NOT_FOUND], "list": [LISTED],
                                           "delete": [terminated_meanwhile]})
    signal.signal(signal.SIGTERM, common._stop_on_sigterm)
    try:
        with common.second_account() as account:
            pass
    except SystemExit:
        pytest.fail("SIGTERM cut the deletion short")
    assert commands == ["read", "list", "add", "read", "delete", "read"] and account["deletion_confirmed"] is True
    assert signal.getsignal(signal.SIGTERM) == signal.SIG_IGN


def test_the_probe_step_fits_its_limit_with_one_probe_stuck_and_the_longest_cleanup_fits_the_grace():
    """S3's sum: all probes' worst cases (_common's docstring) + one probe stuck for its limit and the grace <= the
    step's limit; the grace >= listener_owner's cleanup (two stops of 10 s, the deletion 60, the look 17 = 97 s)."""
    limit, grace = map(int, re.search(r"run_all\.py --out probe-out --timeout (\d+) --grace (\d+)", MACOS).groups())
    step = int(re.search(r"timeout-minutes: (\d+)\n {8}run: \|\n.*\n.*run_all\.py --out", MACOS).group(1))
    worst = {name: int(seconds) for name, seconds in re.findall(r"(\w+)\s+(\d+)", common.__doc__) if name in ALL}
    total = int(re.search(r"All\s+together\s+(\d+) s", common.__doc__).group(1))
    assert sum(worst.values()) == total and max(worst.values()) < limit
    assert grace >= 2 * 10 + 60 + 17
    assert total + limit + grace <= step * 60


FAKE_OK = "from _common import emit\nemit({name!r}, 'ok', {{'fact': 1}})\n"
FAKE_RAISES = "raise RuntimeError('a broken probe')\n"
FAKE_NOISY = "from _common import emit\nprint('hello')\nemit({name!r}, 'ok', {{}})\n"
FAKE_BAD_STATUS = "import json\nprint(json.dumps({{'probe': {name!r}, 'status': 'fine', 'facts': {{}}, " \
                  "'commands': [], 'date': '', 'machine': {{}}}}))\n"
FAKE_CLEANS_UP = ("import signal, time\nfrom pathlib import Path\nfrom _common import _stop_on_sigterm\n"
                  "signal.signal(signal.SIGTERM, _stop_on_sigterm)\ntry:\n    time.sleep(60)\nfinally:\n"
                  "    Path(__file__).with_suffix('.cleaned').write_text('yes')\n")
FAKE_IGNORES = "import signal, time\nsignal.signal(signal.SIGTERM, signal.SIG_IGN)\ntime.sleep(60)\n"
FAKE_TWO_SIGTERMS = ("import signal, time\nfrom pathlib import Path\nfrom _common import _stop_on_sigterm\n"
                     "here = Path(__file__)\nsignal.signal(signal.SIGTERM, _stop_on_sigterm)\ntry:\n"
                     "    here.with_suffix('.ready').write_text('yes')\n    time.sleep(60)\nfinally:\n"
                     "    here.with_suffix('.cleaning').write_text('yes')\n    time.sleep(3)\n"
                     "    here.with_suffix('.cleaned').write_text('yes')\n")


def wait_for(path: Path, seconds: float = 30) -> bool:
    end = time.monotonic() + seconds
    while not path.exists() and time.monotonic() < end:
        time.sleep(0.05)
    return path.exists()


def test_run_all_passes_when_every_probe_answers(tmp_path):
    done, summary, out = run_all(tmp_path, {"good": FAKE_OK, "other": FAKE_OK})
    assert done.returncode == 0, done.stdout + done.stderr
    assert summary["crashed"] == [] and summary["probes"] == {"good": {"status": "ok"}, "other": {"status": "ok"}}
    assert json.loads((out / "good.json").read_text())["facts"] == {"fact": 1}


@pytest.mark.parametrize("broken", [FAKE_RAISES, FAKE_NOISY, FAKE_BAD_STATUS])
def test_run_all_fails_when_a_probe_crashes_and_keeps_the_others(broken, tmp_path):
    done, summary, out = run_all(tmp_path, {"good": FAKE_OK, "broken": broken})
    assert done.returncode == 1, done.stdout + done.stderr
    assert summary["crashed"] == ["broken"] and summary["probes"]["good"] == {"status": "ok"}
    assert (out / "good.json").is_file() and (out / "broken.crash.txt").is_file()
    assert not (out / "broken.json").exists()


def test_run_all_only_safe_leaves_the_destructive_probes_out(tmp_path):
    done, summary, _ = run_all(tmp_path, {"good": FAKE_OK, "launchd": FAKE_RAISES}, "--only-safe")
    assert done.returncode == 0 and set(summary["probes"]) == {"good"}


def test_run_all_never_runs_a_file_whose_name_starts_with_an_underscore(tmp_path):
    done, summary, _ = run_all(tmp_path, {"good": FAKE_OK, "_helper": FAKE_RAISES})
    assert done.returncode == 0 and set(summary["probes"]) == {"good"}


def test_run_all_stops_a_probe_past_its_limit_with_sigterm_first_so_it_cleans_up(tmp_path):
    """One probe turns SIGTERM into its cleanup (as the destructive ones do, through _common), one ignores it: the
    first cleans up, the second is killed after the grace period; both are crashes, and the run fails."""
    start = time.monotonic()
    done, summary, out = run_all(tmp_path, {"cleaner": FAKE_CLEANS_UP, "stubborn": FAKE_IGNORES, "good": FAKE_OK},
                                 "--timeout", "2", "--grace", "2")
    assert time.monotonic() - start < 30                                 # not the probes' own 60 s
    assert done.returncode == 1 and summary["crashed"] == ["cleaner", "stubborn"], done.stdout
    assert (tmp_path / "probes" / "cleaner.cleaned").read_text() == "yes"
    assert summary["probes"]["cleaner"]["crashed"] == "no answer within 2 s; stopped with SIGTERM"
    assert summary["probes"]["stubborn"]["crashed"].endswith("still there 2 s after SIGTERM, killed")
    assert summary["probes"]["good"] == {"status": "ok"}


def test_a_second_sigterm_during_the_cleanup_does_not_cut_it_short(tmp_path):
    """A fake probe with _common's handler: SIGTERM, then a second SIGTERM while its `finally` cleans up (3 s);
    the cleanup still finishes, and the probe ends as SIGTERM's exit status says."""
    process = start_fake(tmp_path, FAKE_TWO_SIGTERMS)
    folder = tmp_path / "probes"
    try:
        assert wait_for(folder / "fake.ready")
        process.send_signal(signal.SIGTERM)
        assert wait_for(folder / "fake.cleaning")
        process.send_signal(signal.SIGTERM)
        process.wait(timeout=30)
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
    assert (folder / "fake.cleaned").is_file() and process.returncode == 128 + signal.SIGTERM


def test_the_record_keys_are_defined_once():
    for tool in ("run_all", "collect"):
        text = probe_text(tool)
        assert "RECORD_KEYS" in text and '"probe", "status", "facts"' not in text, tool


def junit_summary(*args) -> str:
    done = run_tool("junit_summary", *args)
    assert done.returncode == 0, done.stderr
    return done.stdout

def test_the_junit_summary_gives_each_rows_counts_and_the_failing_ids():
    matrix = json.dumps({"include": [{"id": "top-level-voice"}, {"id": "mcs-1of2"}, {"id": "webcortex-2of2"}]})
    text = junit_summary(DATA, "--matrix", matrix)
    assert "| top-level-voice | 2 | 2 | 1 | 1 |" in text
    assert "| mcs-1of2 | 2 | 0 | 0 | 0 |" in text
    assert "| **total** | 4 | 2 | 1 | 1 |" in text
    assert "No result (no JUnit file) from 1 row(s): webcortex-2of2" in text
    assert "Extras that did not install: mcs-1of2: research web-extract" in text
    failing = [line for line in text.splitlines() if line.startswith("- ")]
    assert failing == ["- failed `tests.test_alpha::test_fails` (top-level-voice)",
                       "- failed `tests.voice.test_beta.TestThing::test_param[a]` (top-level-voice)",
                       "- error `tests.voice.test_beta::test_setup_breaks` (top-level-voice)"]


def test_the_junit_summary_counts_a_case_with_captured_output_and_prints_none_of_that_output():
    """The macOS suite's JUnit file carries what failing (and skipped) tests printed, in system-out and system-err.
    The fixture's failed and skipped cases have such elements: they count as before, and the summary prints test
    names and counts only, never captured text (which may hold the machine's paths)."""
    raw = (DATA / "macos-suite-top-level-voice" / "junit-top-level-voice.xml").read_text()
    assert raw.count("<system-out>") == 2 and raw.count("<system-err>") == 1
    text = junit_summary(DATA)
    assert "| top-level-voice | 2 | 2 | 1 | 1 |" in text
    assert "CAPTURED" not in text and "Captured" not in text and "/Users/" not in text


def test_the_junit_summary_lists_at_most_200_failing_tests(tmp_path):
    cases = "".join(f'<testcase classname="tests.t" name="test_{k}"><failure message="x"/></testcase>'
                    for k in range(250))
    (tmp_path / "junit-many.xml").write_text(f"<testsuites><testsuite>{cases}</testsuite></testsuites>")
    failing = [line for line in junit_summary(tmp_path).splitlines() if line.startswith("- ")]
    assert len(failing) == 201 and failing[-1].startswith("- ... and 50 more")
    assert "| many | 0 | 250 | 0 | 0 |" in junit_summary(tmp_path)


def test_a_junit_file_cut_short_is_listed_as_unreadable_and_the_summary_goes_on(tmp_path):
    shutil.copytree(DATA, tmp_path / "run")
    (tmp_path / "run" / "macos-suite-cut").mkdir()
    (tmp_path / "run" / "macos-suite-cut" / "junit-cut.xml").write_text('<testsuites><testsuite><testcase classn')
    matrix = json.dumps({"include": [{"id": "cut"}, {"id": "mcs-1of2"}]})
    text = junit_summary(tmp_path / "run", "--matrix", matrix)
    assert "Unreadable JUnit file (cut short?) from 1 row(s): cut" in text and "No result" not in text
    assert "| mcs-1of2 | 2 | 0 | 0 | 0 |" in text


def test_the_junit_summary_of_an_empty_download_names_every_row(tmp_path):
    text = junit_summary(tmp_path / "nothing-downloaded", "--matrix", json.dumps({"include": [{"id": "a"}]}))
    assert "| **total** | 0 | 0 | 0 | 0 |" in text and "from 1 row(s): a" in text


def test_collect_merges_a_runs_probes_and_machines_into_one_evidence_file(tmp_path):
    folder = tmp_path / "run"
    machine = {"ImageOS": "macos26", "ImageVersion": "20261201.1", "ProductVersion": "26.1", "uname_m": "arm64",
               "date": "2026-12-05T03:17:00Z", "job": "probes", "python": PYTHON_VERSION}
    (folder / "macos-probes" / "probe-out").mkdir(parents=True)
    (folder / "macos-probes" / "machine.json").write_text(json.dumps(machine))
    (folder / "macos-suite-mcs-1of2").mkdir()
    (folder / "macos-suite-mcs-1of2" / "machine.json").write_text(json.dumps({**machine, "job": "suite mcs-1of2"}))
    record = {"probe": "af_unix", "status": "ok", "facts": {"longest_path_bytes_bind_accepts": 103},
              "commands": [], "date": "2026-12-05T03:18:00+00:00", "machine": {"ImageVersion": "20261201.1"}}
    (folder / "macos-probes" / "probe-out" / "af_unix.json").write_text(json.dumps(record))
    (folder / "macos-probes" / "probe-out" / "run_all.json").write_text(
        json.dumps({"only_safe": False, "probes": {"af_unix": {"status": "ok"}, "launchd": {"crashed": "x"}},
                    "crashed": ["launchd"]}))
    out = tmp_path / "evidence.json"
    done = run_tool("collect", folder, out)
    assert done.returncode == 0, done.stderr
    assert "docs/platform/evidence/macos-ci/2026-12-05-20261201.1.json" in done.stdout
    evidence = json.loads(out.read_text())
    assert set(evidence) == {"name", "date", "image", "machines", "images_differ", "probes", "statuses", "crashed",
                             "only_safe"}
    assert evidence["image"] == {"ImageOS": "macos26", "ImageVersion": "20261201.1"}
    assert set(evidence["machines"]) == {"macos-probes", "macos-suite-mcs-1of2"} and not evidence["images_differ"]
    assert evidence["machines"]["macos-probes"] == machine                  # every key carried, the venv's python too
    assert evidence["machines"]["macos-suite-mcs-1of2"]["python"] == PYTHON_VERSION
    assert evidence["probes"] == {"af_unix": record} and evidence["statuses"] == {"af_unix": "ok"}
    assert evidence["crashed"] == ["launchd"] and evidence["only_safe"] is False


def _machine_steps() -> list:
    """The run block of every "record the machine" step of macos.yml."""
    blocks = re.findall(r"      - name: record the machine[^\n]*\n(?:        (?!run:).*\n)*        run: \|\n"
                        r"((?:          .*\n)+)", MACOS)
    return [re.sub(r"^ {10}", "", block, flags=re.M) for block in blocks]


def test_every_macos_job_first_records_its_machine_as_valid_json(tmp_path):
    jobs = re.findall(r"^  (\w+):\n(?:    .*\n)*?    runs-on: macos-26.*\n(?:    .*\n)*?    steps:\n"
                      r"      - name: (.*)", MACOS, re.M)
    assert [job for job, _ in jobs] == ["probes", "sandboxes", "suite"] and MACOS.count("runs-on: macos") == 3
    assert all(step.startswith("record the machine") for _, step in jobs)          # the first step of each
    blocks = _machine_steps()
    assert len(blocks) == 3 and blocks[0] == blocks[1] == blocks[2]
    stubs = tmp_path / "bin"
    stubs.mkdir()
    for name, body in {"sw_vers": 'case "$1" in -productName) echo macOS;; -productVersion) echo 26.1;; '
                                  '-buildVersion) printf "%s\\n" \'25B"7\\x\';; esac',
                       "sysctl": '[ "$2" = hw.memsize ] && echo 7516192768 || echo "Apple M1 (Virtual)"',
                       "uname": "echo arm64"}.items():
        (stubs / name).write_text(f"#!/bin/sh\n{body}\n")
        (stubs / name).chmod(0o755)
    done = subprocess.run([shutil.which("bash"), "-e", "-o", "pipefail", "-c", blocks[0]], capture_output=True,
                          text=True, timeout=60, env={"PATH": f"{stubs}:/usr/bin:/bin", "RUNNER_TEMP": str(tmp_path),
                                                      "JOB": "suite x-1of2", "ImageOS": "macos26",
                                                      "ImageVersion": "20261201.1"})
    assert done.returncode == 0, done.stderr
    machine = json.loads((tmp_path / "machine.json").read_text())
    assert machine["ImageVersion"] == "20261201.1" and machine["ProductVersion"] == "26.1"
    assert machine["BuildVersion"] == "25B7x" and machine["cpu_brand_string"] == "Apple M1 (Virtual)"
    assert (machine["hw_memsize"], machine["uname_m"], machine["job"]) == ("7516192768", "arm64", "suite x-1of2")
    # Later in each job, after the checkout copied it into the workspace and the venv exists: the venv's Python
    # adds its sys.version as "python" (run here with this interpreter as .venv/bin/python).
    added = re.findall(r"^      - name: record the venv's Python in machine\.json\n        run: (.*)\n", MACOS, re.M)
    assert len(added) == 3 and added[0] == added[1] == added[2]
    (tmp_path / ".venv" / "bin").mkdir(parents=True)
    (tmp_path / ".venv" / "bin" / "python").symlink_to(sys.executable)
    done = subprocess.run([shutil.which("bash"), "-e", "-c", added[0]], capture_output=True, text=True, timeout=60,
                          cwd=tmp_path, env={"PATH": "/usr/bin:/bin"})
    assert done.returncode == 0, done.stderr
    assert json.loads((tmp_path / "machine.json").read_text()) == {**machine, "python": sys.version}
