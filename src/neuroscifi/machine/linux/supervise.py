"""Supervision on Linux: systemd units, asked and driven exactly as stack/services.py and resources/idle.py did
before the move (the same argv, the same limits). A service without a unit, or whose unit is not active, is run by
its deploy script (run.sh); that choice stays with the callers, which pass their own runner at every call so a test
that replaces a Host's runner or `idle._run` still replaces what runs (PACKAGES.md §0.3)."""
from __future__ import annotations

ASK_TIMEOUT = 10        # is-active / is-enabled


def _ok(done) -> bool:
    return getattr(done, "returncode", 1) == 0


class Systemd:
    kind = "systemd"
    said = "systemd"

    def is_active(self, unit, *, run, home=None) -> bool:
        return bool(unit) and _ok(run(["systemctl", "is-active", "--quiet", unit], ASK_TIMEOUT))

    def is_enabled(self, unit, *, run, home=None) -> bool:
        return bool(unit) and _ok(run(["systemctl", "is-enabled", "--quiet", unit], ASK_TIMEOUT))

    def start_argv(self, unit) -> list:
        return ["systemctl", "--no-ask-password", "start", unit]

    def stop_argv(self, unit) -> list:
        return ["systemctl", "--no-ask-password", "stop", unit]

    def logs_argv(self, unit) -> list:
        return ["journalctl", "--no-pager", "-u", unit]
