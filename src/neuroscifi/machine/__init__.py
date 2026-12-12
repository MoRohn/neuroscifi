"""The machine layer: every place NeuroSciFi touches the operating system, the accelerator or a machine-specific tool
belongs here (the Mac Studio design, .omc/handoffs/macstudio/DESIGN.md §2-§4; package MS-06).

  current()          the Machine of this process: its adapter set (linux, darwin or unsupported) and one adapter per
                     seam that has moved into the layer. Chosen in ONE place (select.py), by the kernel only, once per
                     process; what can run on it (providers, MS-18a) is re-read at every call, never cached.
  use(fake)          a context manager that makes `current()` return `fake` (tests).
  Sealed()           a Machine whose every adapter raises AssertionError when a test reaches it: run the tests of a
                     moved module under `use(Sealed())` and a patch that stopped biting fails loudly.
  Unreadable(reason) a value, never an exception: a fact that could not be read, and why.
  NotOnThisMachine   raised by a seam this computer has no adapter for, with a plain sentence.

Feature code keeps calling the functions it calls today (`monitor.memory()`, `idle.SERVICES`, `stack.services.Host`);
those functions ask the layer. Nothing here imports feature code, and importing this package runs no command.
"""
from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
import threading

# The kernels on which a decode child's address-space limit (RLIMIT_AS) is known to bound its memory
# (artifacts/guarded.py, MS-04): decided by this allow-list, never by setrlimit happening to succeed.
MEMORY_BOUND_KERNELS = ("linux",)

# The seams of DESIGN §3.2, and the package that moves each into the layer. A seam that is not an attribute of a
# Machine yet is still today's code outside the layer (Linux), or not built (darwin).
SEAMS = {"facts": "MS-09", "listeners": "MS-10", "peer_credentials": "MS-11", "process_control": "MS-12",
         "durability": "MS-13", "isolation": "MS-25", "supervision": "MS-17", "desktop": "MS-14",
         "providers": "MS-18a"}


class NotOnThisMachine(RuntimeError):
    """A seam this computer has no adapter for. str() is the plain sentence the person is shown."""


@dataclass(frozen=True)
class Unreadable:
    """A fact that could not be read on this computer, and why (a value, never an exception)."""
    reason: str

    def __bool__(self) -> bool:
        return False


@dataclass(frozen=True)
class Machine:
    """The machine this process runs on: `kernel` as read (sys.platform), `adapters` the adapter set chosen for it,
    and the adapters of the seams already in the layer. `seams` names the seams this set supplies."""
    kernel: str
    adapters: str                       # "linux" | "darwin" | "unsupported"
    facts: object
    isolation: object
    supervision: object = None
    providers: object = None
    seams: tuple = field(default=())
    listeners: object = None            # a table of listeners of its own (darwin: lsof, MS-20's slice of MS-10);
    #                                     None: resources.monitor reads /proc/net

    def outside(self) -> dict:
        """{seam: package} of the seams this set does not supply yet."""
        return {seam: package for seam, package in SEAMS.items() if seam not in self.seams}


class _SealedAdapter:
    def __init__(self, seam):
        self._seam = seam

    def __getattr__(self, name):
        raise AssertionError(f"a test reached the real machine ({self._seam}.{name}); give the code a fake instead")


def Sealed(kernel: str = "sealed") -> Machine:
    """A Machine every fact read of which raises AssertionError("a test reached the real machine ...")."""
    return Machine(kernel=kernel, adapters="sealed", facts=_SealedAdapter("facts"),
                   isolation=_SealedAdapter("isolation"), supervision=_SealedAdapter("supervision"),
                   providers=_SealedAdapter("providers"), seams=tuple(SEAMS))


_override: list = []
_lock = threading.Lock()


def current() -> Machine:
    """The Machine of this process (a fake inside `use`)."""
    if _override:
        return _override[-1]
    from . import select
    return select.machine()


@contextmanager
def use(fake: Machine):
    """Make `current()` return `fake` inside the block (tests: a fake darwin, a Sealed machine)."""
    with _lock:
        _override.append(fake)
    try:
        yield fake
    finally:
        with _lock:
            _override.remove(fake)
