"""The ONE selection point (DESIGN §3.1): the only place in NeuroSciFi that reads `sys.platform` and `os.uname()`
(tests/machine/test_boundary.py holds every other module to that).

Level 1, cached once per process: the adapter set, chosen by the kernel alone (linux, darwin, anything else is
unsupported). Level 2 (which provider serves a service, machine/providers.py) is never cached here: whether a
provider can run depends on live state (Docker up, a GPU device, a model loaded), which is re-read at every call
exactly where today's code re-reads it."""
from __future__ import annotations

import os
import sys
import threading

ADAPTER_SETS = ("linux", "darwin", "unsupported")
_cached: dict = {}
_lock = threading.Lock()


def kernel() -> str:
    return sys.platform


def uname():
    """os.uname() (sysname, nodename, release, version, machine), for the facts readers of the layer."""
    return os.uname()


def adapter_set(kernel_name: str) -> str:
    """The adapter set for a kernel: "linux", "darwin" or "unsupported" (any other value, an empty one too)."""
    name = str(kernel_name or "")
    if name.startswith("linux"):
        return "linux"
    if name == "darwin":
        return "darwin"
    return "unsupported"


def build(kernel_name: str):
    """A Machine for `kernel_name` (tests build a darwin or an unsupported one on Linux this way)."""
    chosen = adapter_set(kernel_name)
    if chosen == "linux":
        from .linux import machine
    elif chosen == "darwin":
        from .darwin import machine
    else:
        from .unsupported import machine
    return machine(kernel_name)


def machine():
    """The Machine of this process, built once."""
    with _lock:
        if "machine" not in _cached:
            _cached["machine"] = build(kernel())
        return _cached["machine"]
