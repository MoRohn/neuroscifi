"""The providers of a Mac with Apple silicon: deploy/macos/providers.json, read at every call (DESIGN §6.4: the
order can change after the first real run by an edit of that file, reviewed like a pin change). None of its Metal
providers is built yet (MS-19..MS-24b), so each says "not built yet" with its package; the search engine keeps
today's path first (the pinned image through a Docker already running on the Mac), so what a Mac installs does not
change in this package."""
from __future__ import annotations

import os
from pathlib import Path

from .. import providers as common

REPO = Path(os.environ.get("NSF_REPO") or Path(__file__).resolve().parents[4])   # as resources.idle.REPO
NOT_NVIDIA = {"ok": False, "how": "macOS",
              "detail": "a Mac has no NVIDIA GPU for a container (its GPU serves Metal programs, not containers)"}


class FromData:
    priority_by_probe = True

    def __init__(self, path=None):
        self.path = Path(path) if path is not None else REPO / "deploy" / "macos" / "providers.json"

    def _all(self) -> dict:
        return common.read(self.path)

    def for_service(self, name, host=None) -> tuple:
        return self._all().get(name, ())

    def availability(self, name, *, label, memory_total=None) -> common.Availability:
        """`memory_total`: a call that gives this computer's memory in bytes (or None), asked when a candidate has a
        memory minimum."""
        try:
            found = self.for_service(name)
        except (OSError, ValueError) as error:      # a broken or missing list serves nothing, and says why
            return common.Availability(common.NONE, f"{label} has no provider on a Mac: {self.path.name} cannot "
                                                    f"be used ({type(error).__name__}: {error})")
        needs = found and found[0].min_memory_gb
        return common.availability(found, label=label, machine="a Mac",
                                   memory_total_bytes=memory_total() if needs and memory_total else None)

    def gpu(self, info) -> dict:
        return dict(NOT_NVIDIA)
