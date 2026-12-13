"""Supervision on macOS: launchd user agents (DESIGN §3.2 and §11; package MS-17).

One agent per service part, `~/Library/LaunchAgents/neuroscifi.<part>.plist`, in the person's own login domain
(gui/<uid>): no administrator step, and an agent runs only while its person is logged in (owner decision D26).
  KeepAlive {SuccessfulExit: false}   restarted after a non-zero exit or a kill, not after a clean exit: Docker's
                                      `--restart unless-stopped` on the Spark. Seen on GitHub's macOS runner (probe
                                      launchd, docs/platform/evidence/macos-ci/2026-12-05-*.json): exit 0 stays down,
                                      exit 1 and SIGKILL start again about 10 s later.
  ThrottleInterval 10                 at most one start per 10 s (launchd's own default, made explicit).
  logs                                ~/Library/Logs/neuroscifi/<part>.log, the folder created 0700; kept to
                                      LOG_KEEP bytes by rotate(), which copies the log to <log>.1 and then empties
                                      it in place: launchd keeps the file it opened, so a rename would not rotate a
                                      running agent's log. Lines written between the copy and the emptying are lost.
start(): `launchctl kickstart` when the agent is loaded, else `launchctl bootstrap` (an "already loaded" answer
counts as started). stop(): `launchctl bootout` whenever the plist is installed (a "not loaded" answer counts as
stopped). A stop is kept for this login session only: KeepAlive does not restart a booted-out agent, but RunAtLoad
starts it again at the next login while its plist stays installed. Whether an agent is loaded is asked of
`launchctl print gui/<uid>/<label>`, by its exit status only (0 loaded, 113 not found), never its text and never for
"running": whether a part runs is read from its launcher's pid file (<state>/neuroscifi/run/<label>.pid, <state>
being $XDG_STATE_HOME or ~/.local/state, written by the launcher) and that process being alive; a part with no pid
file reads as not running, and one that cannot be read is Unreadable, never "running". Until process start times
move into the layer (MS-12), a pid the system has reused for another process of this account reads as running:
named, not hidden.

Nothing here starts a service on its own: the providers that own launchers (MS-19..MS-24) render their agents with
plist(), install() them and call start() and stop()."""
from __future__ import annotations

import os
from pathlib import Path
import plistlib
import shutil

from .. import Unreadable

PREFIX = "neuroscifi."
THROTTLE = 10
LOG_KEEP = 16 << 20                   # bytes of a part's log kept before rotate() copies it to <log>.1
ASK = 10                              # seconds for one launchctl call
LOOPBACK = "127.0.0.1"                # the only address an agent's Sockets entry binds
NOT_FOUND = 113                       # launchctl print / bootout: no such service in the domain


def label(part: str) -> str:
    return PREFIX + part


def is_label(name) -> bool:
    return isinstance(name, str) and name.startswith(PREFIX) and len(name) > len(PREFIX) and "/" not in name


class Launchd:
    kind = "launchd"
    said = "launchd"

    def __init__(self, *, uid=None, home=None, state=None):
        self.uid = os.getuid() if uid is None else uid
        self.home = Path(home) if home is not None else None
        self.state_home = Path(state) if state is not None else None

    # ---- where ----------------------------------------------------------------------------------------------
    def _home(self) -> Path:
        return self.home or Path.home()

    @property
    def domain(self) -> str:
        return f"gui/{self.uid}"

    def agents_dir(self) -> Path:
        return self._home() / "Library" / "LaunchAgents"

    def logs_dir(self) -> Path:
        return self._home() / "Library" / "Logs" / "neuroscifi"

    def _state(self, home=None) -> Path:
        if self.state_home is not None:
            return self.state_home
        given = os.environ.get("XDG_STATE_HOME", "")
        if given.startswith("/") and home is None and self.home is None:
            return Path(given)
        return Path(home or self._home()) / ".local" / "state"

    def pid_file(self, name, *, home=None) -> Path:
        return self._state(home) / "neuroscifi" / "run" / f"{name}.pid"

    def plist_path(self, name) -> Path:
        return self.agents_dir() / f"{name}.plist"

    # ---- the agent ------------------------------------------------------------------------------------------
    def plist(self, part: str, argv, *, environment=None, sockets=None, exit_timeout=None) -> dict:
        """The agent of one service part: `argv` is its launcher in the foreground (it must not daemonise).
        `sockets` ({name: port}): TCP ports launchd binds on 127.0.0.1 for it (the Sockets entry; MS-26), which its
        launcher takes with launch_activate_socket(name) and hands to the sandboxed program, whose profile lets it
        bind none. launchd holds them while the agent is loaded, so no other program can take the port between two
        starts; a connection that comes while the part is down starts it (at most once per ThrottleInterval).
        `exit_timeout`: seconds launchd waits after its SIGTERM before it kills the launcher (ExitTimeOut), for a
        launcher that needs longer than launchd's own default to stop what it runs."""
        log = str(self.logs_dir() / f"{part}.log")
        out = {"Label": label(part), "ProgramArguments": [str(a) for a in argv], "RunAtLoad": True,
               "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": THROTTLE, "ProcessType": "Standard",
               "WorkingDirectory": "/", "StandardOutPath": log, "StandardErrorPath": log}
        if environment:
            out["EnvironmentVariables"] = {str(k): str(v) for k, v in sorted(environment.items())}
        if sockets:
            out["Sockets"] = {str(name): {"SockNodeName": LOOPBACK, "SockServiceName": str(_port(port)),
                                          "SockType": "stream", "SockFamily": "IPv4", "SockPassive": True}
                              for name, port in sorted(sockets.items())}
        if exit_timeout is not None:
            out["ExitTimeOut"] = int(exit_timeout)
        return out

    @staticmethod
    def render(agent: dict) -> bytes:
        return plistlib.dumps(agent, fmt=plistlib.FMT_XML, sort_keys=True)

    def install(self, part: str, argv, *, environment=None, sockets=None, exit_timeout=None) -> Path:
        """Write the part's agent (0644, replaced whole) and its log folder (0700). Nothing is loaded."""
        logs = self.logs_dir()
        logs.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(logs, 0o700)
        folder = self.agents_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = self.plist_path(label(part))
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(self.render(self.plist(part, argv, environment=environment, sockets=sockets,
                                               exit_timeout=exit_timeout)))
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
        return path

    def rotate(self, part: str, keep: int = LOG_KEEP) -> bool:
        """Copy a part's log past `keep` bytes to <log>.1 (one older file kept), then empty it in place, so the
        agent launchd keeps writing goes on in the same file; True when it did."""
        log = self.logs_dir() / f"{part}.log"
        try:
            if log.stat().st_size <= keep:
                return False
            older = log.with_name(log.name + ".1")
            tmp = log.with_name(log.name + ".1.tmp")
            shutil.copyfile(log, tmp)
            os.chmod(tmp, 0o600)
            os.replace(tmp, older)
            os.truncate(log, 0)
        except OSError:
            return False
        return True

    # ---- loading, starting and stopping ----------------------------------------------------------------------
    def start_argv(self, name) -> list:
        """Load and start an installed agent (RunAtLoad starts it); start() chooses between this and kickstart."""
        return ["launchctl", "bootstrap", self.domain, str(self.plist_path(name))]

    def kickstart_argv(self, name) -> list:
        return ["launchctl", "kickstart", f"{self.domain}/{name}"]

    def restart_argv(self, name) -> list:
        return ["launchctl", "kickstart", "-k", f"{self.domain}/{name}"]

    def stop_argv(self, name) -> list:
        """Unload the agent: KeepAlive does not restart it; RunAtLoad does at the next login (module text)."""
        return ["launchctl", "bootout", f"{self.domain}/{name}"]

    def loaded(self, name, *, run):
        """True | False | Unreadable: whether launchd has the agent loaded in this login domain, from the exit
        status of `launchctl print` alone (never its text, never whether it runs)."""
        done = run(["launchctl", "print", f"{self.domain}/{name}"], ASK)
        code = getattr(done, "returncode", None)
        if code == 0:
            return True
        if code == NOT_FOUND:
            return False
        return Unreadable(f"launchctl print {self.domain}/{name} gave exit status {code}")

    def start(self, name, *, run) -> dict:
        """{"ok", "did", "detail"}: kickstart a loaded agent, bootstrap one that is not; an agent that is loaded
        after a failed bootstrap (it was already) counts as started."""
        if not self.is_enabled(name):
            return {"ok": False, "did": None, "detail": f"{name} is not installed ({self.plist_path(name)})"}
        if self.loaded(name, run=run) is True:
            done = run(self.kickstart_argv(name), ASK)
            ok = getattr(done, "returncode", 1) == 0
            return {"ok": ok, "did": "kickstart", "detail": "started" if ok else _said(done, "kickstart")}
        done = run(self.start_argv(name), ASK)
        if getattr(done, "returncode", 1) == 0:
            return {"ok": True, "did": "bootstrap", "detail": "loaded and started"}
        if self.loaded(name, run=run) is True:
            return {"ok": True, "did": "bootstrap", "detail": "already loaded"}
        return {"ok": False, "did": "bootstrap", "detail": _said(done, "bootstrap")}

    def stop(self, name, *, run) -> dict:
        """{"ok", "did", "detail"}: bootout whenever the plist is installed; an agent that was not loaded counts as
        stopped. Nothing is asked of launchd for an agent that is not installed."""
        if not self.is_enabled(name):
            return {"ok": True, "did": None, "detail": "not installed"}
        done = run(self.stop_argv(name), ASK)
        code = getattr(done, "returncode", 1)
        if code == 0:
            return {"ok": True, "did": "bootout", "detail": "stopped"}
        if code == NOT_FOUND or self.loaded(name, run=run) is False:
            return {"ok": True, "did": "bootout", "detail": "was not loaded"}
        return {"ok": False, "did": "bootout", "detail": _said(done, "bootout")}

    def logs_argv(self, name) -> list:
        return ["tail", "-n", "200", str(self.logs_dir() / f"{name.removeprefix(PREFIX)}.log")]

    # ---- state ----------------------------------------------------------------------------------------------
    def state(self, name, *, alive=None, home=None):
        """"running" | "stopped" | Unreadable: from the launcher's pid file and that process being alive. `home`
        (a Host's) replaces where the pid file is looked for; nothing is asked of launchd."""
        if not is_label(name):
            return "stopped"                    # not a launchd agent of NeuroSciFi's (a systemd unit name, None)
        try:
            text = self.pid_file(name, home=home).read_text(encoding="ascii").split()
        except FileNotFoundError:
            return "stopped"
        except (OSError, UnicodeError) as error:
            return Unreadable(f"the pid file of {name} cannot be read ({type(error).__name__})")
        if not text or not text[0].isdigit() or int(text[0]) <= 1:
            return Unreadable(f"the pid file of {name} holds no process number")
        alive = alive or _alive
        found = alive(int(text[0]))
        if found is None:
            return Unreadable(f"whether process {text[0]} of {name} runs cannot be told here")
        return "running" if found else "stopped"

    def is_active(self, name, *, run=None, home=None) -> bool:
        """Running, from the pid file under `home` (the caller's) or this adapter's; `run` is never used."""
        return self.state(name, home=home) == "running"

    def is_enabled(self, name, *, run=None, home=None) -> bool:
        if not is_label(name):
            return False
        folder = Path(home) / "Library" / "LaunchAgents" if home is not None else self.agents_dir()
        return (folder / f"{name}.plist").is_file()


def _port(port) -> int:
    if isinstance(port, bool) or not isinstance(port, int) or not 0 < port < 65536:
        raise ValueError(f"a socket's port is a whole number from 1 to 65535, not {port!r}")
    return port


def _said(done, what) -> str:
    why = ((getattr(done, "stderr", "") or "").strip().splitlines() or [""])[-1][:160]
    return f"launchctl {what} gave exit status {getattr(done, 'returncode', None)}" + (f" ({why})" if why else "")


def _alive(pid: int) -> bool | None:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return None                             # another account's process: not ours, and not told apart here
    except OSError:
        return None
    return True
