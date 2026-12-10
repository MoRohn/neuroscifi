"""What the platform probes share (scripts/machine_probes/, the macOS workflow's `probes` job; brief MS-05).

Every probe prints exactly one JSON object on stdout and exits 0:
    {"probe", "status": "ok" | "unsupported" | "refused", "facts", "commands", "date", "machine"}
`facts` holds the probe's allow-listed fields only. A probe never prints os.environ, a token, an address other than
loopback, or a value that names the machine it runs on off a GitHub-hosted runner: `machine` and every error text
have this machine's host name replaced by <host> and its home folder by ~. A probe that raises, or prints anything
else, CRASHED: run_all.py fails the job, so a broken probe cannot pass as a recorded fact.

The probes in DESTRUCTIVE change the machine (accounts, sudo, launchd jobs, the deploy scripts). Each calls
require_hosted_runner() first in its main(), before any other import of its own and before any command: off a
GitHub-hosted macOS runner it prints a "refused" record and exits 0, so a contributor who runs the folder on their own
Mac gets no second account. On the runner it turns SIGTERM (run_all.py's timeout) into the probe's normal cleanup,
and ignores every SIGTERM after the first, so a second one cannot cut the cleanup short.

Worst cases, in seconds, with the timeouts below (run_all.py's per-probe limit is 300): second_account() 176 (three
looks of at most 17, one list 5, create 60, delete 60); sudo_and_accounts 191; listener_owner 266; peer_credentials
241; launchd 225; bash32 240; http_server_start 288; rlimits 180; sandbox 120; memory_facts 75; hostname 15;
train_backend 10; the others run no command. All together 1851 s."""
import json
import os
import platform
import pwd
import re
import secrets
import signal
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from datetime import datetime, timezone

STATUSES = ("ok", "unsupported", "refused")
RECORD_KEYS = frozenset({"probe", "status", "facts", "commands", "date", "machine"})
DESTRUCTIVE = ("bash32", "launchd", "listener_owner", "peer_credentials", "sudo_and_accounts")
RUNNER_ACCOUNT, RUNNER_HOME = "runner", "/Users/runner"    # GitHub's hosted macOS runner
SECOND_ACCOUNT = "nsfprobe2"          # the throwaway account the destructive probes compare users with
OTHER_PYTHON = "/usr/bin/python3"     # an interpreter root and the second account can run (the venv is under a home)
COMMANDS: list = []                   # every argv run, in order, as the record shows it
NOT_FOUND = re.compile(r"eDSRecordNotFound|(?<!\d)-14136(?!\d)")              # dscl: no such record
ALREADY_EXISTS = re.compile(r"already exists|eDSRecordAlreadyExists|(?<!\d)-14135(?!\d)", re.I)


def _account():
    """This uid's entry in the account database, or None when it has none (a container started with --user 12345)."""
    try:
        return pwd.getpwuid(os.getuid())
    except KeyError:
        return None


def scrub(text: str) -> str:
    """The text with this machine's home folder replaced by ~ and its host name (full and first label, any case) by
    <host>. The name is replaced only as a whole token, bounded by characters a host name label cannot hold (or the
    text's ends), at every length: a host called `arm`, `Mac` or `a` leaves `arm64`, `macOS` and `file` alone, while
    `7.3.0-3.1-<name>` still loses the name. A token that IS the name cannot be told from it and is replaced."""
    account = _account()
    homes = {os.environ.get("HOME", ""), account.pw_dir if account else ""}
    for home in sorted(homes, key=len, reverse=True):
        if len(home) > 1:
            text = text.replace(home, "~")
    names = {n for full in (platform.node(), socket.gethostname()) for n in (full, full.split(".")[0]) if n}
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<![A-Za-z0-9]){re.escape(name)}(?![A-Za-z0-9])", "<host>", text, flags=re.I)
    return text


def machine(commands_allowed: bool = True) -> dict:
    """Where the record was made. platform.platform() asks `uname -p` in a subprocess, so a refusal, which runs no
    command, names the system without it. Of these values only the kernel's release string can carry the host's name
    (a distribution may name its kernel after the host): it alone is scrubbed. sys.version and platform.machine() are
    fixed when Python is built and by the hardware, so a host called `main` or `arm` leaves `(main, …` and `arm64`."""
    release = platform.release()
    clean = scrub(release)
    record = {"machine": platform.machine(), "python": sys.version}
    if not commands_allowed:
        record["system"] = f"{platform.system()} {clean}"
    elif clean == release:                             # the release names no host: nothing here can
        record["platform"] = platform.platform()
    else:                                              # platform() may have reshaped the release: then all of it
        text = platform.platform()
        record["platform"] = text.replace(release, clean) if release in text else scrub(text)
    for key in ("ImageOS", "ImageVersion"):            # the runner image, which changes weekly
        if os.environ.get(key):
            record[key] = scrub(os.environ[key])
    return record


def emit(probe: str, status: str, facts: dict, commands_allowed: bool = True) -> None:
    if status not in STATUSES:
        raise ValueError(f"status {status!r} is not one of {STATUSES}")
    print(json.dumps({
        "probe": probe, "status": status, "facts": facts, "commands": COMMANDS,
        "date": datetime.now(timezone.utc).isoformat(timespec="seconds"), "machine": machine(commands_allowed),
    }, sort_keys=True))


def not_applicable(probe: str, why: str) -> None:
    emit(probe, "unsupported", {"reason": f"not applicable on {sys.platform}: {why}"})


def hosted_runner(environ=None) -> bool:
    """The two variables GitHub sets on its hosted runners; `environ` defaults to this process's environment."""
    environ = os.environ if environ is None else environ
    return environ.get("GITHUB_ACTIONS") == "true" and environ.get("RUNNER_ENVIRONMENT") == "github-hosted"


# Cases of a read-only probe that would send something of this computer out of it (http_server_start's
# socket.getfqdn() asks the network's name service for this computer's own name): they run only on a GitHub-hosted
# runner, a throwaway machine; anywhere else the case is recorded as not run, with this reason.
HOSTED_ONLY_CASES = {
    "getfqdn_own_name": "asks the network's name service for this computer's name; run only on a GitHub-hosted runner",
}


def cases_to_run(cases, environ=None) -> list:
    """`cases` less the HOSTED_ONLY_CASES, unless the evidence (`environ`, default this process's) is a hosted
    runner's. A pure function of its arguments."""
    hosted = hosted_runner(environ)
    return [case for case in cases if hosted or case not in HOSTED_ONLY_CASES]


def _stop_on_sigterm(signum, frame):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)   # a second SIGTERM must not cut the cleanup below short
    sys.exit(128 + signum)                 # SystemExit: every `finally` (bootout, account deletion, stop) runs


def require_hosted_runner(probe: str) -> None:
    """Returns only on a GitHub-hosted macOS runner: the two variables GitHub sets, macOS, and, independent of the
    environment, the runner's account and its home folder (from the account database, not $HOME). Anywhere else
    prints a "refused" record naming each failed condition, without a name or path of this machine, and exits 0.
    Runs no command. On the runner, SIGTERM from then on ends the probe through its cleanup. A uid with no entry in
    the account database is not the runner's account and has not its home."""
    reasons = []
    if os.environ.get("GITHUB_ACTIONS") != "true":
        reasons.append("GITHUB_ACTIONS is not true")
    if os.environ.get("RUNNER_ENVIRONMENT") != "github-hosted":
        reasons.append("RUNNER_ENVIRONMENT is not github-hosted")
    if sys.platform != "darwin":
        reasons.append(f"not applicable on {sys.platform}")
    account = _account()
    if account is None or account.pw_name != RUNNER_ACCOUNT:
        reasons.append("the account is not the hosted runner's")
    if account is None or account.pw_dir != RUNNER_HOME:
        reasons.append("the home folder is not the hosted runner's")
    if reasons:
        emit(probe, "refused", {"reason": "this probe changes the machine (accounts, sudo, launchd jobs or the deploy "
                                          "scripts) and runs only on a GitHub-hosted macOS runner: "
                                          + "; ".join(reasons)}, commands_allowed=False)
        sys.exit(0)
    signal.signal(signal.SIGTERM, _stop_on_sigterm)


def _shown(argv: list, redact: tuple) -> list:
    return ["python" if a == sys.executable else "<redacted>" if a in redact else scrub(str(a)) for a in argv]


def run(argv: list, timeout: float = 15, redact: tuple = (), **kwargs) -> dict:
    """Runs a command and records it. Never raises for the command's sake: a missing command, a timeout or an exit
    status is a fact. The caller picks what of stdout and stderr becomes a fact (see tail())."""
    COMMANDS.append(_shown(argv, redact))
    start = time.monotonic()
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, **kwargs)
    except subprocess.TimeoutExpired:
        return {"returncode": None, "error": f"no answer within {timeout} s", "stdout": "", "stderr": "",
                "seconds": round(time.monotonic() - start, 3)}
    except OSError as e:
        return {"returncode": None, "error": f"{type(e).__name__} (errno {e.errno})", "stdout": "", "stderr": "",
                "seconds": round(time.monotonic() - start, 3)}
    return {"returncode": done.returncode, "stdout": done.stdout, "stderr": done.stderr,
            "seconds": round(time.monotonic() - start, 3)}


def spawn(argv: list):
    """Starts a long-running helper (a listener, a client) and records it; None when it cannot start."""
    COMMANDS.append(_shown(argv, ()))
    try:
        return subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    except OSError:
        return None


def stop(process) -> None:
    """At most 10 s."""
    if process is None or process.poll() is not None:
        return
    process.terminate()                    # sudo passes the signal on to the command it runs
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def tail(result: dict, lines: int = 3, width: int = 200) -> str:
    """The last lines of a command's stderr (or its error), short and scrubbed: what went wrong, not the output."""
    text = result.get("error") or result.get("stderr") or ""
    return scrub(" | ".join(line.strip() for line in text.strip().splitlines()[-lines:]))[:width]


def _read() -> tuple:
    """One `dscl . -read` of SECOND_ACCOUNT, which reads the local directory node itself, past the cache that `id`
    asks: ("present", uid) with a UniqueID; ("absent", None) ONLY when dscl itself says the record was not found
    (eDSRecordNotFound, -14136); ("unknown", None) for anything else (a timeout, another error, an exit status 0
    without a UniqueID). An unknown answer never leads to a creation or a deletion."""
    done = run(["dscl", ".", "-read", f"/Users/{SECOND_ACCOUNT}", "UniqueID"], timeout=5)
    uid = re.search(r"UniqueID:\s*(-?\d+)", done["stdout"])
    if done["returncode"] == 0 and uid:
        return "present", int(uid.group(1))
    if done["returncode"] not in (None, 0) and NOT_FOUND.search(done["stdout"] + done["stderr"]):
        return "absent", None
    return "unknown", None


def _look(expected: str, settled: tuple = ()) -> tuple:
    """Up to three reads (at most 17 s) until the answer is `expected` or one of `settled`; the last answer."""
    seen = ("unknown", None)
    for attempt in range(3):
        if attempt:
            time.sleep(1)
        seen = _read()
        if seen[0] == expected or seen[0] in settled:
            break
    return seen


def _listed() -> str:
    """The second, independent look before a creation (at most 5 s): `dscl . -list /Users`. "absent" only from an
    answer that is a whole list (exit status 0, the runner's own account in it) without SECOND_ACCOUNT."""
    done = run(["dscl", ".", "-list", "/Users"], timeout=5)
    names = {line.split()[0].lower() for line in done["stdout"].splitlines() if line.strip()}
    if done["returncode"] != 0 or RUNNER_ACCOUNT not in names:
        return "unknown"
    return "present" if SECOND_ACCOUNT in names else "absent"


@contextmanager
def second_account():
    """A throwaway local account (SECOND_ACCOUNT). It is created only when two independent looks (dscl -read says
    not found, dscl -list does not list it) saw the name free; an account of that name that exists already, or a
    look that gives no clear answer, means nothing is created, used or deleted. From the moment the name was seen
    free, the deletion is ALWAYS attempted at the end (a creation cut short by SIGTERM or its timeout may still have
    made the account) and checked, unless sysadminctl says the account existed already. Yields a dict that the end
    completes: created True / False / None (unknown), uid, deletion_confirmed, and `steps`, what happened in order."""
    account = {"name": SECOND_ACCOUNT, "created": None, "uid": None, "steps": []}
    steps = account["steps"]
    read, _ = _look("absent", settled=("present",))
    listed = _listed() if read == "absent" else "not asked"
    steps.append(f"before: dscl -read {read}, dscl -list {listed}")
    if (read, listed) != ("absent", "absent"):
        account["error"] = ("an account of that name exists already; nothing created or deleted"
                            if "present" in (read, listed)
                            else "could not tell for sure that the name is free; nothing created or deleted")
        yield account
        return
    ours = True                   # the name was free twice: what sysadminctl makes from here on is ours to delete
    try:                          # opened before the creation, so a SIGTERM during it still deletes what it made
        password = secrets.token_urlsafe(24)
        made = run(["sudo", "-n", "sysadminctl", "-addUser", SECOND_ACCOUNT, "-password", password], timeout=60,
                   redact=(password,))
        account["create_seconds"] = made["seconds"]
        if ALREADY_EXISTS.search(made["stdout"] + made["stderr"]):
            ours = False
            account.update(created=False, error="sysadminctl says the account exists already; not used, not deleted")
            steps.append("create: sysadminctl says it exists already")
        else:
            seen, uid = _look("present")          # sysadminctl's exit status is not trusted: look it up
            account.update(created={"present": True, "absent": False}.get(seen), uid=uid)
            steps.append(f"create: dscl -read {seen}")
            if not account["created"]:
                account["error"] = tail(made)
        yield account
    finally:
        signal.signal(signal.SIGTERM, signal.SIG_IGN)     # SIGTERM cannot cut the deletion and its check short
        if not ours:
            steps.append("delete: not attempted, the account is not ours")
        else:
            gone = run(["sudo", "-n", "sysadminctl", "-deleteUser", SECOND_ACCOUNT], timeout=60)
            account["delete_seconds"] = gone["seconds"]
            after, _ = _look("absent")
            account["deletion_confirmed"] = {"absent": True, "present": False}.get(after)
            steps.append(f"delete: dscl -read {after}")
