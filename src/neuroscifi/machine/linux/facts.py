"""Machine facts on Linux: the kernel's own names, /proc/cpuinfo's processor name, the firmware's (DMI) maker and
product, the C library's memory total and nvidia-smi's GPUs. Read only; nothing is cached."""
from __future__ import annotations

import os
from pathlib import Path

from .. import Unreadable
from .. import facts as common
from .. import select

DMI = Path("/sys/devices/virtual/dmi/id")


def _read(path) -> str | None:
    try:
        return Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def chip(read=_read) -> str | Unreadable:
    for line in (read("/proc/cpuinfo") or "").splitlines():
        key, _, value = line.partition(":")
        if key.strip() in ("model name", "Model name") and value.strip():
            return value.strip()
    return Unreadable("/proc/cpuinfo names no processor model")


def system(read=_read) -> str | Unreadable:
    vendor, product = ((read(DMI / name) or "").strip() for name in ("sys_vendor", "product_name"))
    if not product:
        return Unreadable("the firmware (DMI) names no product")
    return product if not vendor or product.startswith(vendor) else f"{vendor} {product}"


def gpus(run) -> tuple:
    """nvidia-smi's GPUs: name and memory; a GPU without its own memory (the GB10 says "[N/A]") has its memory
    "not reported" rather than a guess."""
    done = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"], common.COMMAND_TIMEOUT)
    if getattr(done, "returncode", 1) != 0:
        return ()
    out = []
    for line in (getattr(done, "stdout", "") or "").splitlines():
        name, _, memory = (part.strip() for part in line.partition(","))
        if not name:
            continue
        mib = int(memory) if memory.isdigit() else None
        out.append({"kind": "cuda", "name": name, "memory_bytes": mib * 1024 * 1024 if mib else None,
                    "memory_semantics": "dedicated" if mib else "not reported", "source": "nvidia-smi"})
    return tuple(out)


class Facts:
    def boot(self, *, read=None) -> str | Unreadable:
        said = ((read or _read)("/proc/sys/kernel/random/boot_id") or "").strip()
        return said or Unreadable("the kernel names no boot")

    def describe(self, *, run=None, which=None, read=None, uname=None):
        run = run or common.run
        read = read or _read
        u = uname or select.uname()
        return common.MachineFacts(os="linux", os_version=u.release, arch=u.machine,
                                   arch_normalised=common.normalise_arch(u.machine), chip=chip(read),
                                   system=system(read), cpus=os.cpu_count(),
                                   memory_total_bytes=common.physical_memory(), accelerators=gpus(run),
                                   runtimes=common.runtimes(which))
