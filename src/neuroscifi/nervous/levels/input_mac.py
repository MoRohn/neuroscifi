"""macOS CGEvent keys and pointer, declared and unverified (NERVOUS SPEC section 9.6).

Registered so it can be named, never available yet: on Linux (and anywhere not macOS) `available()` returns
NOT_MACOS; on macOS NO_EXTRA without pyobjc's Quartz module (the PyPI package pyobjc-framework-Quartz; no install
extra of this project carries it), else UNVERIFIED until a host probe on
the Mac Studio passes (wave W6). No pretend implementation: `perceive` raises with the reason, `ground` gives no
Operation, `perform` returns `not_performed` with the reason. Nothing macOS-specific is imported at module level.
"""

from __future__ import annotations

import sys

from . import Effect

NOT_MACOS = "macOS keyboard and pointer input is declared for macOS and has not been verified on this machine"
NO_EXTRA = ("macOS input needs the pyobjc-framework-Quartz package, which is not installed; it is not verified on a "
            "Mac yet")
UNVERIFIED = "macOS input is declared, not verified: no host probe has passed on a Mac yet"


def _extra_present() -> bool:
    try:
        import Quartz  # noqa: F401  (pyobjc, macOS only)
    except ImportError:
        return False
    return True


def reason(platform: str | None = None) -> str:
    """Why the provider is unavailable on `platform` (default: this machine's)."""
    if (platform or sys.platform) != "darwin":
        return NOT_MACOS
    return UNVERIFIED if _extra_present() else NO_EXTRA


class MacInput:
    """The `input` level in a `desktop` environment through CGEvent: declared, unverified."""
    level = "input"
    environments = ("desktop",)

    def __init__(self, context=None):
        self._context = context

    def available(self, env) -> str | None:
        return reason()

    def perceive(self, env):
        raise LookupError(reason())

    def ground(self, intention, how, target, value, p):
        return None

    def perform(self, op, env, *, stop) -> Effect:
        return Effect("not_performed", None, 0, {"reason": reason()})

    def close(self) -> None:
        pass


PROVIDERS = [MacInput]

__all__ = ["MacInput", "NOT_MACOS", "NO_EXTRA", "PROVIDERS", "UNVERIFIED", "reason"]
