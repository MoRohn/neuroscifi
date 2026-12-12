"""The macOS adapter set (Apple silicon). Only the seams listed in SEAMS are built; every other seam is "not built
for a Mac yet" (Machine.outside() names the package that builds it). Nothing here claims the Spark's behaviour: a
seam is a Mac seam only once its package has landed and its controls ran on a Mac."""
from __future__ import annotations

from .. import Machine
from .facts import Facts
from .isolation import Isolation
from .launchd import Launchd
from .listeners import Listeners
from .providers import FromData

SEAMS = ("facts", "isolation", "supervision", "providers")       # listeners: only the table (MS-20's slice of MS-10)


def machine(kernel: str) -> Machine:
    return Machine(kernel=kernel, adapters="darwin", facts=Facts(), isolation=Isolation(), supervision=Launchd(),
                   providers=FromData(), seams=SEAMS, listeners=Listeners())
