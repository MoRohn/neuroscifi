"""The Linux adapter set (the DGX Spark's). Its adapters are today's code, moved verbatim by each seam's package;
until a seam's package lands, that seam is today's code outside the layer (Machine.outside())."""
from __future__ import annotations

from .. import Machine
from .facts import Facts
from .isolation import Isolation
from .supervise import Systemd
from .providers import Containers

SEAMS = ("facts", "isolation", "supervision", "providers")


def machine(kernel: str) -> Machine:
    return Machine(kernel=kernel, adapters="linux", facts=Facts(), isolation=Isolation(), supervision=Systemd(),
                   providers=Containers(), seams=SEAMS)
