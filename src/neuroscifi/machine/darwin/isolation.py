"""Isolation on macOS: no decode bound yet. The kernel does not enforce RLIMIT_AS (DESIGN §5 row 4), so a handed-over
file is kept unread until MS-25's watchdog and sandbox profile pass their negative controls (owner decision D4)."""
from __future__ import annotations

from .. import MEMORY_BOUND_KERNELS

NO_BOUND = ("this Mac has no memory bound for the process that reads files you hand over yet (the bound is built by "
            "a later package and must pass its tests on a Mac first), so such files are kept unread")


class Isolation:
    def decode_bounds(self) -> dict:
        bounded = "darwin" in MEMORY_BOUND_KERNELS
        return {"memory": "rlimit" if bounded else None, "cpu": "rlimit", "fsize": "rlimit", "core": "rlimit",
                "reason": None if bounded else NO_BOUND}
