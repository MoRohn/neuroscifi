"""macOS AX provider, declared and unverified (NERVOUS SPEC section 9.4, "macOS AX").

The provider is registered so the router and `nsf nervous` can name it, and it is never available yet:
- on Linux (and anywhere not macOS) `available()` returns NOT_MACOS;
- on macOS it returns NO_EXTRA when pyobjc's ApplicationServices module (the PyPI package
  pyobjc-framework-ApplicationServices; no install extra of this project carries it) cannot be imported, and
  otherwise UNVERIFIED: the AX reader is declared and is not implemented until a host probe on the Mac Studio passes
  (wave W6). There is no pretend implementation: `perceive` raises with the reason, `ground` gives no Operation and
  `perform` returns `not_performed` with the reason.
Nothing macOS-specific is imported at module level (the pyobjc import is inside `_extra_present`).
"""

from __future__ import annotations

import sys

from . import Effect

NOT_MACOS = "macOS accessibility is declared for macOS and has not been verified on this machine"
NO_EXTRA = ("macOS accessibility needs the pyobjc-framework-ApplicationServices package, which is not installed; "
            "it is not verified on a Mac yet")
UNVERIFIED = "macOS accessibility is declared, not verified: no host probe has passed on a Mac yet"


def _extra_present() -> bool:
    try:
        import ApplicationServices  # noqa: F401  (pyobjc, macOS only)
    except ImportError:
        return False
    return True


def reason(platform: str | None = None) -> str:
    """Why the provider is unavailable on `platform` (default: this machine's)."""
    if (platform or sys.platform) != "darwin":
        return NOT_MACOS
    return UNVERIFIED if _extra_present() else NO_EXTRA


class AxStructure:
    """The `structure` level in a `desktop` environment through macOS AX: declared, unverified."""
    level = "structure"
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


PROVIDERS = [AxStructure]

__all__ = ["AxStructure", "NOT_MACOS", "NO_EXTRA", "PROVIDERS", "UNVERIFIED", "reason"]
