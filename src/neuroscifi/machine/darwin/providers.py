"""The providers of a Mac with Apple silicon: deploy/macos/providers.json, read at every call (DESIGN §6.4: the
order can change after the first real run by an edit of that file, reviewed like a pin change). A provider not built
yet says "not built yet" with its package; the search engine (MS-19) runs in a small Linux virtual machine and stays
blocked until the M7 control passes on the Mac (owner decision D1). A memory minimum (D6) is weighed against the Mac's
own memory (sysctl hw.memsize, darwin/facts.py), read when a candidate has one; memory that cannot be read refuses.

The first candidate serves, unless the person chose another one at setup (`nsf setup --model-provider`, D23: setup
never moves to another on its own): the choice is CHOICE, written by setup alone (write_choice) and read at every call
(read_choice), only as it is written."""
from __future__ import annotations

import json
import os
from pathlib import Path
import stat

from .. import providers as common
from . import facts

REPO = Path(os.environ.get("NSF_REPO") or Path(__file__).resolve().parents[4])   # as resources.idle.REPO
CHOICE = Path(".config") / "neuroscifi" / "mac-providers.json"     # under the home folder: {service: provider id}
NOT_NVIDIA = {"ok": False, "how": "macOS",
              "detail": "a Mac has no NVIDIA GPU for a container (its GPU serves Metal programs, not containers)"}


class FromData:
    priority_by_probe = True

    def __init__(self, path=None, *, memory=None, choice=None):
        self.path = Path(path) if path is not None else REPO / "deploy" / "macos" / "providers.json"
        self.memory = memory or facts.memory          # () -> bytes | Unreadable
        self.choice = choice or read_choice           # () -> {service: provider id} the person chose at setup
        self.pending = {}                             # this process's choice, before setup writes it (choose)

    def _all(self) -> dict:
        return common.read(self.path)

    def for_service(self, name, host=None) -> tuple:
        """The candidates in the order setup tries them: the data's order, with the one the person chose at setup
        (when it is one of them) first."""
        found = tuple(self._all().get(name, ()))
        chosen = {**self.choice(), **self.pending}.get(name)
        first = [p for p in found if p.id == chosen]
        return tuple(first + [p for p in found if p.id != chosen]) if first else found

    def choose(self, service, provider_id) -> str | None:
        """The person's choice of `service`'s provider for this process (setup's, shown on its plan before it is
        written with write_choice): None when it is one of the service's built candidates, else why not in words."""
        try:
            found = self._all().get(service, ())
        except (OSError, ValueError) as error:
            return f"{self.path.name} cannot be used ({type(error).__name__}: {error})"
        built = [p.id for p in found if p.built]
        if provider_id not in built:
            return (f"{service} has no built provider {provider_id!r} on a Mac" +
                    (f" (one of: {', '.join(built)})" if built else ""))
        self.pending[service] = provider_id
        return None

    def keep(self, service, home=None) -> Path:
        """Write this process's choice of `service`'s provider (choose) for later runs: write_choice."""
        return write_choice(service, self.pending[service], home)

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
        MS-20; speech recognition, MS-21; speech synthesis, MS-22; the local model, MS-24b and MS-24a; the vision
        model, mac-vision).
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
        if provider.id == "vllm-metal":
            from .launchd import Launchd
            from .model_metal import VllmMetal
            return VllmMetal(provider, repo=repo or REPO, supervision=Launchd(home=home) if home is not None else None)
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


def read_choice(home=None) -> dict:
    """{service: provider id} the person chose at setup, read only as setup writes it: a regular file of this account
    (not a link) that no other account may write, holding a JSON object of names. Anything else counts as no choice
    (each service's first candidate serves)."""
    path = Path(home or Path.home()) / CHOICE
    try:
        fd = os.open(path, os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0))
    except OSError:
        return {}
    try:
        seen = os.fstat(fd)
        if not stat.S_ISREG(seen.st_mode) or seen.st_uid != os.getuid() or seen.st_mode & 0o022 or \
                seen.st_size > 4096:
            return {}
        with os.fdopen(fd, "rb", closefd=False) as fh:
            data = json.loads(fh.read().decode("utf-8"))
    except (OSError, ValueError, UnicodeError, RecursionError):
        return {}
    finally:
        os.close(fd)
    if not isinstance(data, dict):
        return {}
    return {k: v for k, v in data.items() if k in common.SERVICES and isinstance(v, str) and v}


def write_choice(service, provider_id, home=None) -> Path:
    """Record the person's choice of `service`'s provider (setup only): the file 0600 in a folder of this account,
    replaced whole; the other services' choices are kept."""
    if service not in common.SERVICES or not isinstance(provider_id, str) or not provider_id:
        raise ValueError(f"no choice of a provider for {service!r}")
    path = Path(home or Path.home()) / CHOICE
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    data = {**read_choice(home), service: provider_id}
    tmp = path.with_name(path.name + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | getattr(os, "O_NOFOLLOW", 0), 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, sort_keys=True)
        fh.write("\n")
    os.chmod(tmp, 0o600)
    os.replace(tmp, path)
    return path
