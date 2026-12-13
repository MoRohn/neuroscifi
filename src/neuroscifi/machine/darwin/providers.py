"""The providers of a Mac with Apple silicon: deploy/macos/providers.json, read at every call (DESIGN §6.4: the
order can change after the first real run by an edit of that file, reviewed like a pin change). A provider not built
yet says "not built yet" with its package; the search engine (MS-19) runs in a small Linux virtual machine and stays
blocked until the M7 control passes on the Mac (owner decision D1). A memory minimum (D6) is weighed against the Mac's
own memory (sysctl hw.memsize, darwin/facts.py), read when a candidate has one; memory that cannot be read refuses."""
from __future__ import annotations

import os
from pathlib import Path

from .. import providers as common
from . import facts

REPO = Path(os.environ.get("NSF_REPO") or Path(__file__).resolve().parents[4])   # as resources.idle.REPO
NOT_NVIDIA = {"ok": False, "how": "macOS",
              "detail": "a Mac has no NVIDIA GPU for a container (its GPU serves Metal programs, not containers)"}


class FromData:
    priority_by_probe = True

    def __init__(self, path=None, *, memory=None):
        self.path = Path(path) if path is not None else REPO / "deploy" / "macos" / "providers.json"
        self.memory = memory or facts.memory          # () -> bytes | Unreadable

    def _all(self) -> dict:
        return common.read(self.path)

    def for_service(self, name, host=None) -> tuple:
        return self._all().get(name, ())

    def availability(self, name, *, label) -> common.Availability:
        try:
            found = self.for_service(name)
        except (OSError, ValueError) as error:      # a broken or missing list serves nothing, and says why
            return common.Availability(common.NONE, f"{label} has no provider on a Mac: {self.path.name} cannot "
                                                    f"be used ({type(error).__name__}: {error})")
        needs = found and found[0].min_memory_gb
        return common.availability(found, label=label, machine="a Mac", this="this Mac",
                                   memory_total_bytes=self.memory() if needs else None)

    def fix(self, code, *, which) -> str | None:
        """On a Mac, Docker is an app of the person's own account (no system service, no docker group)."""
        if code in ("docker_down", "docker_denied"):
            return "start Docker Desktop (or run: colima start), then run the same command again"
        return None

    def gpu(self, info) -> dict:
        return dict(NOT_NVIDIA)

    def runner(self, provider, *, repo=None, home=None):
        """What runs a provider that is not today's containers, or None (the search engine, MS-19; memory by meaning,
        MS-20; speech recognition, MS-21; speech synthesis, MS-22; the local model, MS-24b; the vision model,
        mac-vision).
        `home`: the account folder its agents, logs and settings go under (a Host's)."""
        if provider.id == "memory-server-mps":
            from .launchd import Launchd
            from .memory import MemoryServer
            return MemoryServer(provider, repo=repo or REPO, memory=self.memory,
                                supervision=Launchd(home=home) if home is not None else None)
        if provider.id == "whisper-cpp-asr":
            from .asr import AsrServer
            from .launchd import Launchd
            return AsrServer(provider, repo=repo or REPO,
                             supervision=Launchd(home=home) if home is not None else None)
        if provider.id == "llama-cpp":
            from .launchd import Launchd
            from .model import LlamaServer
            return LlamaServer(provider, repo=repo or REPO,
                               supervision=Launchd(home=home) if home is not None else None)
        if provider.id == "llama-cpp-vision":
            from .launchd import Launchd
            from .vision import VisionServer
            return VisionServer(provider, repo=repo or REPO,
                                supervision=Launchd(home=home) if home is not None else None)
        if provider.id == "searxng-vm":
            from .container_runtime import SearchVm
            from .launchd import Launchd
            return SearchVm(provider, repo=repo or REPO, supervision=Launchd(home=home) if home is not None else None)
        if provider.id == "kokoro-tts-cpu-mps":
            from .launchd import Launchd
            from .tts import TtsServer
            return TtsServer(provider, repo=repo or REPO, supervision=Launchd(home=home) if home is not None else None)
        return None
