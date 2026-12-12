"""Supervision on macOS: launchd user agents (DESIGN §3.2 and §11; package MS-17).

One agent per service part, `~/Library/LaunchAgents/neuroscifi.<part>.plist`, in the person's own login domain
(gui/<uid>): no administrator step, and an agent runs only while its person is logged in (owner decision D26).
  KeepAlive {SuccessfulExit: false}   restarted after a non-zero exit or a kill, not after a clean exit: Docker's
                                      `--restart unless-stopped` on the Spark. Seen on GitHub's macOS runner (probe
                                      launchd, docs/platform/evidence/macos-ci/2026-12-05-*.json): exit 0 stays down,
                                      exit 1 and SIGKILL start again about 10 s later.
  ThrottleInterval 10                 at most one start per 10 s (launchd's own default, made explicit).
  logs                                ~/Library/Logs/neuroscifi/<part>.log, the folder created 0700; kept to
                                      LOG_KEEP bytes by rotate() (one older file), since launchd never rotates.
`nsf services stop` is `launchctl bootout gui/<uid>/<label>`, so a deliberate stop is not undone. Whether a part
runs is read from its launcher's pid file (<state>/run/<label>.pid, written by the launcher) and that process being
alive, never parsed from `launchctl print` (whose text is not an interface); a part with no pid file reads as not
running, and one that cannot be read is Unreadable, never "running". Until process start times move into the layer
(MS-12), a pid the system has reused for another process of this account reads as running: named, not hidden.

Nothing here starts a service on its own: the providers that own launchers (MS-19..MS-24) render their agents with
plist(), install() them and run the argv these methods return."""
from __future__ import annotations

import os
from pathlib import Path
import plistlib

from .. import Unreadable

PREFIX = "neuroscifi."
THROTTLE = 10
LOG_KEEP = 16 << 20                   # bytes of a part's log kept before rotate() moves it to <log>.1


def label(part: str) -> str:
    return PREFIX + part


def is_label(name) -> bool:
    return isinstance(name, str) and name.startswith(PREFIX) and len(name) > len(PREFIX) and "/" not in name


class Launchd:
    kind = "launchd"
    said = "launchd"

    def __init__(self, *, uid=None, home=None):
        self.uid = os.getuid() if uid is None else uid
        self.home = Path(home) if home is not None else None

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

    def pid_file(self, name) -> Path:
        return self._home() / ".local" / "state" / "neuroscifi" / "run" / f"{name}.pid"

    def plist_path(self, name) -> Path:
        return self.agents_dir() / f"{name}.plist"

    # ---- the agent ------------------------------------------------------------------------------------------
    def plist(self, part: str, argv, *, environment=None) -> dict:
        """The agent of one service part: `argv` is its launcher in the foreground (it must not daemonise)."""
        log = str(self.logs_dir() / f"{part}.log")
        out = {"Label": label(part), "ProgramArguments": [str(a) for a in argv], "RunAtLoad": True,
               "KeepAlive": {"SuccessfulExit": False}, "ThrottleInterval": THROTTLE, "ProcessType": "Standard",
               "WorkingDirectory": "/", "StandardOutPath": log, "StandardErrorPath": log}
        if environment:
            out["EnvironmentVariables"] = {str(k): str(v) for k, v in sorted(environment.items())}
        return out

    @staticmethod
    def render(agent: dict) -> bytes:
        return plistlib.dumps(agent, fmt=plistlib.FMT_XML, sort_keys=True)

    def install(self, part: str, argv, *, environment=None) -> Path:
        """Write the part's agent (0644, replaced whole) and its log folder (0700). Nothing is loaded."""
        logs = self.logs_dir()
        logs.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(logs, 0o700)
        folder = self.agents_dir()
        folder.mkdir(parents=True, exist_ok=True)
        path = self.plist_path(label(part))
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(self.render(self.plist(part, argv, environment=environment)))
        os.chmod(tmp, 0o644)
        os.replace(tmp, path)
        return path

    def rotate(self, part: str, keep: int = LOG_KEEP) -> bool:
        """Move a part's log past `keep` bytes to <log>.1 (one older file kept); True when it did."""
        log = self.logs_dir() / f"{part}.log"
        try:
            if log.stat().st_size <= keep:
                return False
        except OSError:
            return False
        os.replace(log, log.with_name(log.name + ".1"))
        return True

    # ---- the argv the callers run ---------------------------------------------------------------------------
    def start_argv(self, name) -> list:
        """Load and start an installed agent (RunAtLoad starts it)."""
        return ["launchctl", "bootstrap", self.domain, str(self.plist_path(name))]

    def restart_argv(self, name) -> list:
        return ["launchctl", "kickstart", "-k", f"{self.domain}/{name}"]

    def stop_argv(self, name) -> list:
        """Unload the agent: a deliberate stop is never restarted by KeepAlive."""
        return ["launchctl", "bootout", f"{self.domain}/{name}"]

    def logs_argv(self, name) -> list:
        return ["tail", "-n", "200", str(self.logs_dir() / f"{name.removeprefix(PREFIX)}.log")]

    # ---- state ----------------------------------------------------------------------------------------------
    def state(self, name, *, alive=None):
        """"running" | "stopped" | Unreadable: from the launcher's pid file and that process being alive."""
        if not is_label(name):
            return "stopped"                    # not a launchd agent of NeuroSciFi's (a systemd unit name, None)
        try:
            text = self.pid_file(name).read_text(encoding="ascii").split()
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

    def is_active(self, name, *, run=None) -> bool:
        return self.state(name) == "running"

    def is_enabled(self, name, *, run=None) -> bool:
        return is_label(name) and self.plist_path(name).is_file()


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
