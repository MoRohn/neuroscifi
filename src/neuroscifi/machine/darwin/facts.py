"""Machine facts on macOS: sysctl for the chip, the model and the memory, the system's version, and the Apple-silicon
GPU (Metal, sharing the machine's memory). Read only. The GPU is named from the chip: it is not opened here, and
whether a runtime can use it is that runtime's own check (MS-05's metal probe found no Metal on GitHub's runner)."""
from __future__ import annotations

import os
import platform

from .. import Unreadable
from .. import facts as common
from .. import select


def _sysctl(run, name):
    return common.output(run, ["sysctl", "-n", name])


class Facts:
    def describe(self, *, run=None, which=None, uname=None):
        run = run or common.run
        u = uname or select.uname()
        arch = common.normalise_arch(u.machine)
        chip = _sysctl(run, "machdep.cpu.brand_string")
        model = _sysctl(run, "hw.model")
        memsize = _sysctl(run, "hw.memsize")
        memory = int(memsize) if isinstance(memsize, str) and memsize.isdigit() else \
            Unreadable(f"sysctl hw.memsize gave no number ({memsize.reason if isinstance(memsize, Unreadable) else memsize})")
        accelerators = ()
        if arch == "arm64":
            accelerators = ({"kind": "metal", "name": chip if isinstance(chip, str) else "Apple silicon GPU",
                             "memory_bytes": memory if isinstance(memory, int) else None,
                             "memory_semantics": "unified",
                             "source": "Apple silicon (its GPU shares the machine's memory; not opened here)"},)
        version = platform.mac_ver()[0] or None
        return common.MachineFacts(os="macos", os_version=version, arch=u.machine, arch_normalised=arch, chip=chip,
                                   system=model, cpus=os.cpu_count(), memory_total_bytes=memory,
                                   accelerators=accelerators, runtimes=common.runtimes(which))
