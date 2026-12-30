"""Everyday use after `nsf setup` (ADR-043).

nsf start       run everything `nsf setup` configured (research worker, owner console, Pocket bridge with its phone
                setup page) in one terminal, open the console in the browser, and stop all of it with Ctrl-C. The stack
                services setup included (the search engine, the local model, memory by meaning, voice) are started
                when they are not running, beside the three, and keep running after Ctrl-C (`nsf services stop`
                stops them). The vision model, which setup also installs, is named but never started here: a step
                that needs it starts it, and the idle pass stops it once idle. While it runs it also does what two
                systemd timers do for an installed deployment: the
                research timer pass (`nsf web tick --queue`, every 15 minutes) and, while an idle timeout is set, the
                idle-unloading pass (`nsf resources tick`, every minute); and always the sleep pass (`nsf sleep
                tick`, every 15 minutes), which reads the sleep setting each time and does nothing while it is off
nsf add-phone   print the two QR codes of the console's "Add a device" in the terminal and wait until the phone pairs

Both read the setup record `nsf setup` writes (~/.config/neuroscifi/setup.json); `--record PATH` names another. A
record of version 1 (written before the stack services were part of setup) is read as a core install.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import threading
import time
import webbrowser

SERVICES = ("research", "console", "pocket")
STOP_GRACE = 8.0
WEB_TICK = 15 * 60.0      # neuroscifi-webcortex-tick.timer: OnCalendar=*:0/15
IDLE_TICK = 60.0          # neuroscifi-idle.timer: OnUnitActiveSec=1min
SLEEP_TICK = 15 * 60.0    # `nsf sleep tick`: always scheduled (sleep spec 16.5); it reads the setting each time
FIRST_TICK = 120.0        # neuroscifi-idle.timer: OnBootSec=2min; the first research pass waits as long (worker up)
REST_BEAT = 60.0          # without the research worker, which else keeps Rest's watch (rest/run.py)
TICK_GRACE = 5.0
WATCH_POLL = 5.0          # seconds between two looks at a stack service that is starting
WATCH_LIMIT = 1800.0      # the longest a stack service is watched (the local model's own wait is 20 minutes)
WATCH_GRACE = 60.0        # a unit's container may not exist yet this long after `systemctl start` (stack.START_GRACE)
OLD_RECORD = ("this setup is from an earlier version, without the search engine, the local model, memory by meaning "
              "and voice: run `nsf setup` to add them")
# The bridge's start-up code line: in this terminal the QR codes of Add a device replace it.
_CODE_LINE = re.compile(r"^One-use pairing code \(5 minutes\): \S+$")


RESTARTS = 3              # Day 1 (OPS-07): a part that stops is started again this many times within RESTART_WINDOW,
RESTART_WINDOW = 300.0    # then everything stops with plain words (no endless restart loop)
ACTIVE = ("discovering", "reading", "evaluating", "synthesizing", "acting")     # a task stopped in mid-work


class StartError(Exception):
    pass


# ---- Day 1 package 7: before anything starts, and what the next start says ------------------------------------------
def _single(db) -> tuple[object | None, str | None]:
    """(the held lock, None), or (None, the second_start sentence) while another `nsf start` of this individual runs.
    An flock (never a PID file): a crash releases it, so a stale lock never blocks the next start (OPS-11)."""
    import fcntl
    try:
        fd = os.open(f"{db}.start.lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW | os.O_CLOEXEC, 0o600)
    except OSError:
        return None, None                   # the folder cannot be written: the file check below says so
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        os.close(fd)
        from . import trouble
        return None, trouble.said("second_start", file=f"{db}".removesuffix(".sqlite") + ".console.url")
    return fd, None


def _file_trouble(db, *, deep=False, missing_too=False) -> str | None:
    """The plain words for an individual's file that cannot be used, or None: missing (with checkpoints to restore
    from), damaged (unreadable, empty, or with `deep` a failing quick check), its folder not writable, its disk full.
    Read-only and quick: the whole quick check runs only with `deep` (after a part stopped at once)."""
    import shutil
    import sqlite3
    from contextlib import closing

    from . import trouble
    from .instance.checkpoints import default_dir
    from .instance.store import InstanceConfig
    path = Path(db)
    if not path.exists():
        if trouble.newest_archive(default_dir(path)) is None and not missing_too:
            return None                     # nothing was ever kept here: setup's own words stand
        return trouble.said("missing", file=path, restore=trouble.restore_words(path, missing=True))
    damaged = trouble.said("damaged", file=path, restore=trouble.restore_words(path, missing=False))
    try:
        if path.stat().st_size == 0:
            return damaged
        with closing(sqlite3.connect(f"{path.resolve().as_uri()}?mode=ro", uri=True)) as con:
            con.execute("PRAGMA user_version").fetchone()
            if con.execute("SELECT count(*) FROM sqlite_master").fetchone()[0] == 0:
                return damaged
            if deep and con.execute("PRAGMA quick_check(1)").fetchone()[0] != "ok":
                return damaged
    except (sqlite3.Error, UnicodeDecodeError):
        return damaged
    except OSError:
        pass
    if not (os.access(path.parent, os.W_OK) and os.access(path, os.W_OK)):
        return trouble.said("read_only", folder=path.parent)
    try:
        if shutil.disk_usage(path.parent).free < InstanceConfig().min_free_bytes:
            return trouble.said("disk_full")
    except OSError:
        pass
    return None


def _settle_sandbox() -> None:
    """Security re-review P4-5: what a command cut off earlier left is settled now, and said (sandbox.recover)."""
    from .webcortex import orchestrator
    try:
        for line in orchestrator.settle_sandbox():
            print(line, flush=True)
    except OSError as error:
        print(f"nsf start: the records of earlier commands could not be read ({error})", file=sys.stderr)


def _interrupted(db) -> str | None:
    """One line in the agent's own voice when the last run was stopped in mid-work (OPS-04, DAY1-R08): the tasks left
    in a working stage and the messages kept without an answer (DAY1-R05). None when nothing was interrupted. Read only;
    called while this start holds the individual's lock, so no other worker is on them."""
    import sqlite3
    from contextlib import closing

    from . import trouble
    try:
        with closing(sqlite3.connect(f"{Path(db).resolve().as_uri()}?mode=ro", uri=True)) as con:
            work = [r[0] for r in con.execute(
                f"SELECT objective FROM web_tasks WHERE status IN ({','.join('?' * len(ACTIVE))}) "
                "ORDER BY updated_at DESC LIMIT 3", ACTIVE)]
            talk = []
            if con.execute("SELECT 1 FROM sqlite_master WHERE name='dialogue_turns'").fetchone():
                # the owner's own messages only: a phone family's words are never shown in the owner's terminal
                talk = [r[0] for r in con.execute(
                    "SELECT said FROM dialogue_turns WHERE person='owner' AND json_valid(detail) AND "
                    "json_extract(detail,'$.pending')=1 ORDER BY at DESC LIMIT 2")]
    except (sqlite3.Error, OSError, UnicodeDecodeError):
        return None
    if not work and not talk:
        return None
    doing = []
    if work:
        doing.append(trouble.said("interrupted_work", what=" and ".join(trouble.quoted(w) for w in work)))
    if talk:
        doing.append(trouble.said("interrupted_talk", what=" and ".join(trouble.quoted(t) for t in talk)))
    following = [trouble.said("interrupted_next")] if work else []
    if talk:
        following.append(trouble.said("interrupted_next_talk"))
    line = trouble.said("interrupted", doing=" and ".join(doing), next="; ".join(following))
    from .dialogue import cues, danger_help
    risk = next((t for t in talk if "risk" in cues.read(t).cues), None)
    # a message about danger gets its help text first, before anything else is said about it
    return line if risk is None else danger_help.text_for(risk) + "\n" + line


def load_record(path=None) -> dict:
    """The setup record. `nsf start` runs the commands in it, so it must be a file of this user that others cannot
    write."""
    from .setup_record import RecordRefused, read_setup_record, setup_record_path
    path = Path(path) if path else setup_record_path()
    try:
        record = read_setup_record(path)
    except RecordRefused as error:
        raise StartError(str(error)) from None
    except FileNotFoundError:
        raise StartError("NeuroSciFi is not set up yet: run `nsf setup` once, then `nsf start`") from None
    except (OSError, ValueError) as error:
        raise StartError(f"cannot read the setup record {path}: {error}") from None
    if not isinstance(record, dict) or record.get("version") not in (1, 2) or \
            not isinstance(record.get("services"), list):
        raise StartError(f"{path} is not a setup record of this version; run `nsf setup` again")
    return record


def stack_of(record) -> list[str]:
    """The stack services a record includes: its "stack" (version 2); none for version 1 (a core install)."""
    from .stack import NAMES
    stack = record.get("stack") if record.get("version") == 2 else None
    return [name for name in NAMES if isinstance(stack, list) and name in stack]


def on_demand_of(record) -> list[str]:
    """The on-demand services a record installed (its "on_demand", version 2: the vision model). `nsf start` names
    them and never starts them: a step that needs one starts it, and the idle pass stops it once idle."""
    from .stack.services import ON_DEMAND
    listed = record.get("on_demand") if record.get("version") == 2 else None
    return [name for name in ON_DEMAND if isinstance(listed, list) and name in listed]


ON_DEMAND_LINE = "{label} is not started now: it starts when a step needs it, and stops once idle"
# where the idle policy does not run it (the vision model on a Mac: its launchd agents do, package mac-vision)
ON_DEMAND_HERE = "{label} is not started by nsf start: on this computer it runs while its launchd agents are loaded " \
    "(nsf services status {name})"


def on_demand_line(name, label) -> str:
    from .resources import idle
    return (ON_DEMAND_LINE if idle.contained(name) else ON_DEMAND_HERE).format(label=label, name=name)


def _and(words) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


# ---- the stack services and the timer passes under nsf start ----------------------------------------------------
def _watch(names, db, say, stop, *, host=None, poll=None, limit=None, monotonic=time.monotonic, seen=None):
    """Start each stack service of the record that is not running, never downloading and never one the idle policy
    unloaded (stack.ensure without consent or wake), the model servers first, each one's preflight counting the
    memory of those started before it; then say once per service when it is ready, or what is wrong and the command
    that fixes it. `say(name, text)`; `stop` (an Event) ends the watch; `seen` ({name: state}) is kept up to date
    with what was last seen of each (ready, starting, or what else). An error never ends the watch unsaid."""
    from . import stack
    from .setup_cli import stack_host
    seen = {} if seen is None else seen
    try:
        host = host or stack_host()
        if hasattr(host, "has_record"):
            host.has_record = True     # nsf start runs from the setup record: a missing download's fix is setup's
    except Exception as error:     # a computer that cannot be asked: one line, the three services run on
        for name in names:
            seen[name] = "unknown"
            say(name, f"{stack.STACK[name].label} could not be checked ({type(error).__name__}: {error}). See: nsf "
                "services")
        return
    poll = WATCH_POLL if poll is None else poll
    limit = WATCH_LIMIT if limit is None else limit
    pending, reserved, grace = [], 0, {}
    for name in sorted(names, key=lambda n: not stack.STACK[n].gpu):
        if stop.is_set():
            return
        label = stack.STACK[name].label
        web_off = _web_off(db) if name == "search" and db else None
        if web_off:                     # `nsf web searxng start` refuses then: not tried
            seen[name] = "skipped"
            say(name, f"{label} is not started: web access is off{web_off[0]} ({web_off[1]})")
            continue
        emptied = _address_emptied(db) if name == "search" and db else None
        if emptied is not None and _stopped(name, host, db):
            # its start command writes the individual's search address whenever that is empty: an address the owner
            # emptied by hand would come back (nsf setup leaves it alone for the same reason)
            seen[name] = "skipped"
            say(name, f"{label} is not started: research does not use it{emptied} (use it: nsf web searxng start)")
            continue
        try:
            out = stack.ensure(name, host, db=db, consent=False, wait_ready=False, reserved=reserved)
        except Exception as error:
            out = {"status": "needs attention", "detail": f"{label} could not be started ({type(error).__name__}: "
                   f"{error})", "fix": f"nsf services start {name}"}
        seen[name] = out.get("state") or "unknown"
        if out["status"] == "needs attention":
            say(name, out["detail"] + (f". Run: {out['fix']}" if out.get("fix") else ""))
        elif out.get("state") == "ready":
            say(name, f"{label} is ready: {stack.STACK[name].gives}")
        elif out.get("state") == "unloaded":
            say(name, out["detail"])
        else:
            reserved += out.get("held_bytes") or 0
            if out.get("by_unit"):     # its unit creates the container a moment after it was asked to start
                grace[name] = monotonic() + WATCH_GRACE
            pending.append(name)
    began = monotonic()
    while pending and not stop.wait(poll):
        for name in list(pending):
            label = stack.STACK[name].label
            try:
                now = stack.status(name, host, db=db)
            except Exception as error:
                pending.remove(name)
                seen[name] = "unknown"
                say(name, f"{label} could not be checked ({type(error).__name__}: {error}). See: nsf services")
                continue
            if now["state"] == "starting" or (now["state"] == "stopped" and monotonic() < grace.get(name, 0)):
                continue
            pending.remove(name)
            seen[name] = now["state"]
            if now["state"] == "ready":
                say(name, f"{label} is ready: {stack.STACK[name].gives}")
            else:
                said = now["detail"] if now["detail"].startswith(label) else f"{label} is {now['plain']}: " \
                    f"{now['detail']}"
                say(name, said + (f". Run: {now['fix']}" if now.get("fix") else ""))
        if pending and monotonic() - began > limit:
            for name in pending:
                say(name, f"{stack.STACK[name].label} is still starting after {int(limit // 60)} minutes. See: nsf "
                    "services")
            return


def _web_off(db) -> tuple[str, str] | None:
    """(why, how to turn it on) while the individual's web access is off, in setup's own words (setup_cli._web_off:
    "as you chose" only where the owner's turn-off is recorded, a restore's or a damaged value's reason where that is
    why, else no reason), read through a read-only connection (the watcher changes nothing); None while it is on or
    cannot be told (the search engine's own start then says what is wrong)."""
    import sqlite3
    from .setup_cli import WEB_ON, _web_off as why_off
    from .webcortex import state
    try:
        conn = sqlite3.connect(f"{Path(db).absolute().as_uri()}?mode=ro", uri=True)
        try:
            if state.get_config(conn).enabled:
                return None
            return (why_off(conn) or (None, "", WEB_ON))[1:]
        finally:
            conn.close()
    except Exception:              # an unreadable individual: not this check's to report
        return None


def _address_emptied(db) -> str | None:
    """Why the individual's search address is empty (setup_cli._why_off: ", as you chose" where the owner's change
    is recorded, else "") when someone other than setup emptied it by hand (setup_cli._search_left), read through a
    read-only connection; None when it is not, or cannot be told."""
    import sqlite3
    from .setup_cli import _search_left, _why_off
    try:
        conn = sqlite3.connect(f"{Path(db).absolute().as_uri()}?mode=ro", uri=True)
        try:
            return _why_off(conn, "searxng_url") if _search_left(conn, True) == "emptied" else None
        finally:
            conn.close()
    except Exception:              # an unreadable individual: not this check's to report
        return None


def _stopped(name, host, db) -> bool:
    """Whether the service would have to be started (a running one is left as it is, and nothing is written)."""
    from . import stack
    try:
        return stack.status(name, host, db=db)["state"] not in ("ready", "starting")
    except Exception:
        return True


def _spawn_tick(argv):
    """One timer pass as a process of its own (its own session: Ctrl-C reaches the supervisor, which stops it); its
    error output is kept for the one line a failure gets."""
    import tempfile
    errors = tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace")
    try:
        proc = subprocess.Popen([sys.executable, "-P", "-m", "neuroscifi.cli", *argv], stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=errors, start_new_session=True)
    except OSError:
        errors.close()
        raise
    proc.errors = errors
    return proc


def _idle_on(db) -> bool:
    """Whether an idle timeout is set (the idle-unloading pass does nothing otherwise)."""
    from .resources import idle
    try:
        return any(seconds is not None for seconds in idle.Idle(db).timeouts().values())
    except Exception:              # an unreadable policy file: the pass is not run, nothing else is affected
        return False


class _Ticks:
    """The timer passes `nsf start` runs while it supervises, where systemd timers run them for an installed
    deployment: `nsf web tick --queue` at the cadence of neuroscifi-webcortex-tick.timer (the owner's due monitors and,
    with research on its own on, prediction refreshes and curiosity research, queued for the research worker it runs),
    and `nsf resources tick` at the cadence of neuroscifi-idle.timer while an idle timeout is set, and always `nsf sleep
    tick` every 15 minutes (it does nothing while sleep is off). Each pass checks the owner's quiet itself
    (background.py). One that fails is one line; the next comes at its time. The sleep pass ends with Rest's; between
    two of them, and only without a research worker, `poll` keeps Rest's watch, so that 15 minutes without a pass do not
    read as a machine nobody watched (with Rest off it reads one row)."""

    def __init__(self, record, say, *, clock=time.monotonic, spawn=None, idle_on=_idle_on):
        db = record.get("db")
        names = {s.get("name") for s in record["services"] if isinstance(s, dict)}
        self.say, self.clock, self.spawn = say, clock, spawn or _spawn_tick
        self.jobs = []
        if isinstance(db, str) and db:
            if "research" in names:
                self.jobs.append({"what": "research timer pass", "argv": ["web", "tick", "--queue", "--db", db],
                                  "every": WEB_TICK, "when": None})
            self.jobs.append({"what": "idle-unloading pass", "argv": ["resources", "tick", "--db", db],
                              "every": IDLE_TICK, "when": lambda: idle_on(db)})
            self.jobs.append({"what": "sleep pass", "argv": ["sleep", "tick", "--db", db], "every": SLEEP_TICK,
                              "when": None})
        first = clock() + FIRST_TICK
        self.watched = db if isinstance(db, str) and db and "research" not in names else None
        self.watch_next = first
        for job in self.jobs:
            job.update(next=first, proc=None)

    def lines(self) -> list[str]:
        return [f"{job['what']}: nsf {' '.join(job['argv'])}, every "
                + ("15 minutes" if job["every"] == WEB_TICK else "minute while an idle timeout is set")
                + (" (it does nothing while sleep is off)" if job["argv"][0] == "sleep" else "")
                for job in self.jobs]

    def _finished(self, job, proc):
        job["proc"] = None
        if proc.returncode == 0:
            return
        last = ""
        errors = getattr(proc, "errors", None)
        if errors is not None:
            try:
                errors.seek(0)
                text = errors.read()[-4000:].strip()
                last = text.splitlines()[-1][:200] if text else ""
            except (OSError, ValueError):
                pass
            errors.close()
        self.say("timer", f"the {job['what']} did not finish (exit {proc.returncode})" + (f": {last}" if last else "")
                 + f". It runs again in {'15 minutes' if job['every'] == WEB_TICK else 'a minute'}; to see it now: "
                 f"nsf {' '.join(job['argv'])}")

    def poll(self):
        now = self.clock()
        if self.watched is not None and now >= self.watch_next:
            from .rest import run
            self.watch_next = now + REST_BEAT
            run.beat_file(self.watched)
        for job in self.jobs:
            proc = job["proc"]
            if proc is not None:
                if proc.poll() is None:
                    continue
                self._finished(job, proc)
            if now < job["next"]:
                continue
            job["next"] = now + job["every"]
            if job["when"] is not None and not job["when"]():
                continue
            try:
                job["proc"] = self.spawn(job["argv"])
            except OSError as error:
                self.say("timer", f"the {job['what']} could not start ({error}); it is tried again at its next time")

    def stop(self):
        running = [job["proc"] for job in self.jobs if job["proc"] is not None and job["proc"].poll() is None]
        for proc in running:
            proc.terminate()
        deadline = time.monotonic() + TICK_GRACE
        for proc in running:
            try:
                proc.wait(max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


# ---- nsf start -------------------------------------------------------------------------------------------------
def _pump(name, stream, lock):
    for line in iter(stream.readline, ""):   # the pipe decodes with errors="replace": one odd byte never stalls it
        line = line.rstrip("\n")
        if _CODE_LINE.match(line):
            line = 'Pairing: in the console choose "Add a device", or run: nsf add-phone'
        with lock:
            print(f"[{name}] {line}", flush=True)


def _graphical() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY")) or sys.platform == "darwin"


def _opener(url: str, near: Path) -> Path:
    """A 0600 page in a new 0700 folder next to the console URL file, forwarding to the console: the browser gets a
    file path on its command line, never the session token (other local users can read command lines). Random names
    created exclusively, so nobody can prepare the file in advance."""
    import html
    import tempfile
    folder = Path(tempfile.mkdtemp(prefix="nsf-console-", dir=near))
    fd, name = tempfile.mkstemp(dir=folder, suffix=".html")
    with os.fdopen(fd, "w") as out:
        out.write('<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
                  f'<meta http-equiv="refresh" content="0;url={html.escape(url, quote=True)}">'
                  '<title>NeuroSF &middot; Owner console</title>\n')
    return Path(name)


def _wait_for_url(url_file: Path, procs, since: float, seconds=20.0) -> str | None:
    """The console URL once this run's console has written it: a regular file of this user, written after `since`
    (a stale file of a killed console holds a dead token)."""
    import stat
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        try:
            info = os.stat(url_file, follow_symlinks=False)
            if stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and info.st_mtime >= since - 1:
                text = url_file.read_text().strip()
                if re.fullmatch(r"http://(?:127\.0\.0\.1|neurosf\.localhost):\d{1,5}/#token=[A-Za-z0-9_-]{16,128}", text):
                    return text
        except OSError:
            pass
        if any(p.poll() is not None for _, p in procs):
            return None
        time.sleep(0.2)
    return None


def _orphan_guard():
    """For each service (Linux): a new session (Ctrl-C reaches the supervisor only), and SIGTERM when `nsf start`
    itself dies, even by SIGKILL, so no bridge or setup page is left on the network without its supervisor. prctl is
    resolved here, before any fork; the child only calls it."""
    try:
        import ctypes
        prctl = ctypes.CDLL(None, use_errno=True).prctl
    except (OSError, AttributeError):
        prctl = None

    def child():
        os.setsid()
        if prctl is not None:
            prctl(1, signal.SIGTERM)   # PR_SET_PDEATHSIG
    return child


def _stop(procs):
    for sig in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):   # a second Ctrl-C cannot cut it short
        try:
            signal.signal(sig, signal.SIG_IGN)
        except ValueError:
            pass
    for _, p in procs:
        if p.poll() is None:
            p.send_signal(signal.SIGTERM)
    deadline = time.monotonic() + STOP_GRACE
    for _, p in procs:
        try:
            p.wait(max(0.1, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()


def _pocket_start_args(argv, say):
    """A lost LAN address must not bring down the owner console. A setup-created
    bridge can still serve its certified loopback address for this run only."""
    from .pocket.server import certificate_names
    from .pocket.tls import bindable
    if argv[:2] != ["pocket", "serve"] or "--bind" not in argv or "--cert" not in argv:
        return argv
    pos = argv.index("--bind") + 1
    cert = argv.index("--cert") + 1
    if max(pos, cert) >= len(argv) or bindable(argv[pos]):
        return argv
    allowed = [v for k, v in zip(argv, argv[1:]) if k == "--allowed-host"]
    if "127.0.0.1" not in allowed or "127.0.0.1" not in certificate_names(argv[cert]):
        return argv
    say("pocket", f"The saved address {argv[pos]} is unavailable. Pocket is local only for this run. "
                  "Reconnect to the original network and restart, or run nsf setup to check this network.")
    return [*argv[:pos], "127.0.0.1", *argv[pos + 1:]]


def _start(a):
    try:
        record = load_record(a.record)
    except StartError as error:
        print(f"nsf start: {error}", file=sys.stderr)
        return 2
    if record.get("version") == 1:
        print(f"nsf start: {OLD_RECORD}", file=sys.stderr)
    services = [s for s in record["services"] if s.get("name") in SERVICES and isinstance(s.get("argv"), list)]
    names = stack_of(record)
    on_demand = on_demand_of(record)
    lock = threading.Lock()

    def say(name, text):
        with lock:
            print(f"[{name}] {text}", flush=True)
    ticks = _Ticks(record, say)
    if a.dry_run:
        import shlex
        from .stack import STACK
        for s in services:
            print(f"{s['name']}: nsf {shlex.join(s['argv'])}")
        for name in names:
            print(f"{name}: {STACK[name].label}, started when it is not running (nsf services start {name})")
        for name in on_demand:
            print(f"{name}: " + on_demand_line(name, STACK[name].label))
        for line in ticks.lines():
            print(line)
        return 0
    if on_demand:
        from .stack import STACK
        for name in on_demand:
            line = on_demand_line(name, STACK[name].label)
            say(name, line[:1].upper() + line[1:])
    url_file = Path(record["console_url_file"])
    db = record.get("db")
    # K-6: one start at a time, also when the record names no database (the console's link file names the lock)
    held, second = _single(db if isinstance(db, str) and db else str(url_file).removesuffix(".console.url"))
    if second is not None:
        print(second, file=sys.stderr)
        return 1
    if isinstance(db, str) and db:
        found = _file_trouble(db)
        if found is not None:
            print(found, file=sys.stderr)
            if held is not None:
                os.close(held)
            return 1
        line = _interrupted(db)
        if line:
            print(line, flush=True)
    _settle_sandbox()
    procs, opener = [], None
    started = time.time()
    watching = threading.Event()
    seen = {}               # what the watcher last saw of each stack service
    try:
        # a closed terminal, `kill` or a service manager's stop end the services as Ctrl-C does (no orphans)
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGQUIT):
            signal.signal(sig, signal.default_int_handler)
    except ValueError:
        pass   # not the main thread (tests)
    try:
        guard = _orphan_guard()

        def spawn(s):
            # -P: never import from the current folder. Own session: Ctrl-C reaches this supervisor only, which then
            # stops every service in order; _orphan_guard ends a service if the supervisor dies.
            argv = _pocket_start_args(s["argv"], say) if s["name"] == "pocket" else s["argv"]
            return subprocess.Popen([sys.executable, "-P", "-m", "neuroscifi.cli", *argv], stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, encoding="utf-8",
                                    errors="replace", bufsize=1, preexec_fn=guard)
        for s in services:
            procs.append((s, spawn(s)))
        for s, p in procs:   # reader threads only after every fork (preexec_fn and threads do not mix)
            threading.Thread(target=_pump, args=(s["name"], p.stdout, lock), daemon=True).start()
        if names:            # the stack services are started beside the three, never delaying them
            threading.Thread(target=_watch, args=(names, record.get("db"), say, watching), kwargs={"seen": seen},
                             daemon=True).start()
        url = _wait_for_url(url_file, procs, started) if any(s["name"] == "console" for s in services) else None
        if any(p.poll() is not None for _, p in procs):
            # a part stopped at once: a damaged file is the usual cause, and it is said in plain words (OPS-05); "is
            # running" only once every part is up
            found = _file_trouble(db, deep=True) if isinstance(db, str) and db else None
            if found is not None:
                print(found, file=sys.stderr)
                return 1
        with lock:
            if all(p.poll() is None for _, p in procs):   # K-6: a part that stopped is started again and said below
                print("\nNeuroSciFi is running.")
            if url:
                opened = False
                if not a.no_browser and _graphical():
                    opener = _opener(url, url_file.parent)
                    opened = webbrowser.open(opener.as_uri())
                print("  Owner console:  " + ("opened in your browser. " if opened else "")
                      + f"Its link (with the session token) is in {url_file}")
            print('  Add a device:    in the console choose "Add a device", or run: nsf add-phone')
            print("  Stop:           press Ctrl-C here\n", flush=True)
        from . import trouble
        stops: dict[str, list] = {}
        while True:
            for i, (s, p) in enumerate(procs):
                if p.poll() is None:
                    continue
                # Day 1 (OPS-07): a part that stops is started again, a few times, then named; only these parts of
                # NeuroSciFi itself (never a service of the owner's)
                now = time.monotonic()
                recent = [t for t in stops.get(s["name"], ()) if now - t < RESTART_WINDOW] + [now]
                stops[s["name"]] = recent
                if len(recent) > RESTARTS:
                    found = _file_trouble(db, deep=True) if isinstance(db, str) and db else None
                    print(found or trouble.said("stopped_again", what=s["what"]), file=sys.stderr)
                    return 1
                say(s["name"], trouble.said("stopped_part", what=s["what"]))
                p = spawn(s)            # its preexec only calls setsid and the prctl resolved before any thread
                procs[i] = (s, p)
                threading.Thread(target=_pump, args=(s["name"], p.stdout, lock), daemon=True).start()
            ticks.poll()
            time.sleep(0.5)
    except KeyboardInterrupt:
        print("\nStopping NeuroSciFi…", flush=True)
        return 0
    finally:
        watching.set()
        try:
            _stop(procs)           # first: it switches the signals off, so a second Ctrl-C cannot cut what follows
            ticks.stop()
            up = [name for name in names if seen.get(name) in ("ready", "starting")]
            if up:
                from .stack import STACK
                with lock:
                    print(f"{_and([STACK[name].label for name in up]).capitalize()} "
                          f"{'keeps' if len(up) == 1 else 'keep'} running (a cold start of the local model takes "
                          "minutes). To stop them too: nsf services stop", flush=True)
        finally:
            if held is not None:
                os.close(held)
            if opener is not None:
                for path in (opener, opener.parent):
                    try:
                        path.unlink() if path.is_file() else path.rmdir()
                    except OSError:
                        pass


# ---- nsf add-phone ---------------------------------------------------------------------------------------------
def qr_text(rows, color=True, border=2) -> str:
    """A QR code for a terminal: two module rows per text line (half blocks). With colour it is black on white
    whatever the terminal's theme; without, light modules are drawn as blocks (right on dark terminals)."""
    width = len(rows[0]) + 2 * border
    grid = ["0" * width] * border + ["0" * border + r + "0" * border for r in rows] + ["0" * width] * border
    if len(grid) % 2:
        grid.append("0" * width)
    on = "1" if color else "0"
    lines = []
    for y in range(0, len(grid), 2):
        line = "".join("█" if t == on and b == on else "▀" if t == on else "▄" if b == on else " "
                       for t, b in zip(grid[y], grid[y + 1]))
        lines.append(f"\x1b[30;107m{line}\x1b[0m" if color else line)
    return "\n".join(lines)


def _color() -> bool:
    return sys.stdout.isatty() and not os.environ.get("NO_COLOR") and os.environ.get("TERM") != "dumb"


def _ask_own(db, ident):
    """"Is this your own phone?" in a terminal (Day 1 package 2): yes sets what `nsf pocket own` sets. Without a person at
    the keyboard nothing is asked and the phone keeps its own history."""
    from .pocket import server as bridge
    if not sys.stdin.isatty():
        return
    try:
        answer = input("Is this your own device? Your own device talks as you: it knows what you told your Neuro agent and "
                       "follows your work. Someone else's keeps its own history. [y/N] ").strip().lower()
    except EOFError:
        return
    mine = answer in ("y", "yes")
    try:
        done = bridge.mark_own(db, ident, mine)
    except OSError:
        done = False
    print(("Set: this device talks as you." if mine else "Set: this device keeps its own private history.") if done else
          "That could not be set now; `nsf pocket own` sets it later.")


def _add_phone(a):
    from .console.phones import grouped, qr_rows
    from .pocket import server as bridge
    from .pocket.setup_page import fingerprint_groups
    db = a.pocket_db
    if db is None:
        try:
            record = load_record(a.record)
            db = record["pocket_db"]
            if record.get("version") == 1:
                print(f"nsf add-phone: {OLD_RECORD}", file=sys.stderr)
        except StartError as error:
            print(f"nsf add-phone: {error} (or name the bridge's database with --pocket-db)", file=sys.stderr)
            return 2
    try:
        reply = bridge.request_invitation(db)
    except OSError:
        print("nsf add-phone: Pocket is not running. Start NeuroSciFi with `nsf start`, then run `nsf add-phone` "
              "again.", file=sys.stderr)
        return 2
    color = _color()
    if not reply.get("app_url"):
        print("No address matches the Pocket certificate and allowed hosts. Run nsf check.", file=sys.stderr)
        return 2
    if reply.get("local_only"):
        print("These addresses work only on this computer. To connect other devices, check the LAN with nsf check.")
    print("Add a device on your private network. Scan or open the addresses in a browser.\n")
    if reply.get("setup_url"):
        rows = None if reply.get("local_only") else qr_rows(reply["setup_url"])
        print("1  Trust your machine (once per device). Follow the steps in the browser.")
        if rows:
            print(qr_text(rows, color))
        print(f"   Open {reply['setup_url']} on the device.\n")
    rows = None if reply.get("local_only") else qr_rows(reply["pair_url"])
    print(("2  " if reply.get("setup_url") else "") + "Pair this device. Choose Pair in the browser.")
    if rows:
        print(qr_text(rows, color))
    print(f"   Open {reply['app_url']} and enter: {grouped(reply.get('manual_code') or reply['code'])}")
    if reply.get("ca_sha256"):
        print(f"\nCheck the certificate’s SHA-256 fingerprint before trusting it: "
              f"{fingerprint_groups(reply['ca_sha256'])}")
    if a.no_wait:
        return 0
    print("\nThe pairing code works once for 5 minutes. Waiting for your device… (Ctrl-C to stop waiting)", flush=True)
    try:
        while True:
            time.sleep(2)
            try:
                state = bridge.invitation_status(db, reply.get("id", ""))
            except OSError:
                print("nsf add-phone: Pocket stopped.", file=sys.stderr)
                return 2
            if state == "used":
                print("Paired.")
                _ask_own(db, reply.get("id", ""))
                print("Open Pocket on the device to ask your first question.")
                return 0
            if state != "pending":
                print("These codes expired or were replaced. Run `nsf add-phone` again when the phone is ready.")
                return 1
    except KeyboardInterrupt:
        print()
        return 130


def register(sub):
    p = sub.add_parser("start", help="run NeuroSciFi as `nsf setup` configured it (research worker, console, Pocket) "
                                     "and open the console; Ctrl-C stops everything")
    p.add_argument("--record", type=Path, help="the setup record (default ~/.config/neuroscifi/setup.json)")
    p.add_argument("--no-browser", action="store_true", help="do not open the console in a browser")
    p.add_argument("--dry-run", action="store_true", help="print the services it would run (the stack services and "
                                                          "timer passes too), and exit")
    p.set_defaults(handler=_start)
    q = sub.add_parser("add-phone", help="pair a phone, tablet or computer and wait for it to connect")
    q.add_argument("--record", type=Path, help="the setup record (default ~/.config/neuroscifi/setup.json)")
    q.add_argument("--pocket-db", type=Path, help="the Pocket database the running bridge serves (default: from the "
                                                  "setup record)")
    q.add_argument("--no-wait", action="store_true", help="print the codes and exit")
    q.set_defaults(handler=_add_phone)
