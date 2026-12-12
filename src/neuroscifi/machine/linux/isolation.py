"""Isolation on Linux: a decode child bounds its memory with RLIMIT_AS (artifacts/guarded.py sets it in the child)."""
from __future__ import annotations

from .. import MEMORY_BOUND_KERNELS


class Isolation:
    def decode_bounds(self) -> dict:
        return {"memory": "rlimit" if "linux" in MEMORY_BOUND_KERNELS else None, "cpu": "rlimit",
                "fsize": "rlimit", "core": "rlimit", "reason": None}
