"""The adapter set of a kernel NeuroSciFi has no adapters for (neither Linux nor macOS): every seam refuses with a
plain sentence ("on this computer, <what the seam does> is not supported yet ..."); the facts are the portable ones
only."""
from __future__ import annotations

import os

from .. import SEAMS, Machine, NotOnThisMachine, Unreadable
from .. import facts as common
from .. import select

WHAT = {"facts": "reading its processor, memory and accelerators",
        "listeners": "telling who listens on a local port before a key is sent to it",
        "peer_credentials": "telling which account is on the other end of a local socket",
        "process_control": "ending helper processes when NeuroSciFi ends, and telling processes apart",
        "durability": "making sure a write has reached the disk",
        "isolation": "bounding the memory of the process that reads files you hand over",
        "supervision": "starting, stopping and watching the services",
        "desktop": "recording and playing sound in the terminal",
        "providers": "running the local model, memory by meaning, voice and the search engine"}


def sentence(kernel: str, seam: str) -> str:
    return (f"on this computer ({kernel or 'an unnamed system'}), {WHAT[seam]} is not supported yet: NeuroSciFi has no "
            "adapter for its operating system")


class _Refuses:
    """Every method of a seam refuses with the sentence. The seams' plain attributes are values, never a callable
    (which would read as true): no supervisor kind, and the "send priority?" answer needs the probe (nothing is sent
    that a server may not know)."""
    kind = said = "unsupported"
    priority_by_probe = True

    def __init__(self, kernel, seam):
        self._kernel, self._seam = kernel, seam

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)

        def refuse(*args, **kwargs):
            raise NotOnThisMachine(sentence(self._kernel, self._seam))
        return refuse


class Facts(_Refuses):
    """The portable facts (kernel name, version, architecture, processor count, memory from the C library); the
    rest is unreadable, with the sentence."""

    def boot(self) -> Unreadable:
        return Unreadable(sentence(self._kernel, "facts"))

    def describe(self, *, run=None, which=None, uname=None):
        u = uname or select.uname()
        why = Unreadable(sentence(self._kernel, "facts"))
        return common.MachineFacts(os=u.sysname.lower() or self._kernel, os_version=u.release, arch=u.machine,
                                   arch_normalised=common.normalise_arch(u.machine), chip=why, system=why,
                                   cpus=os.cpu_count(), memory_total_bytes=common.physical_memory(),
                                   accelerators=(), runtimes=common.runtimes(which))


def refusers(kernel: str) -> dict:
    """{seam: adapter} for every seam of the design, each refusing with its sentence (facts: the portable ones)."""
    return {seam: (Facts if seam == "facts" else _Refuses)(kernel, seam) for seam in SEAMS}


def machine(kernel: str) -> Machine:
    seams = refusers(kernel)
    return Machine(kernel=kernel, adapters="unsupported", facts=seams["facts"], isolation=seams["isolation"],
                   supervision=seams["supervision"], providers=seams["providers"], seams=tuple(SEAMS))
