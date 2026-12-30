"""One interface per seam (DESIGN §3.2). Every method returns the shapes today's functions return, so call sites and
tests do not change; a fact that cannot be read is `Unreadable(reason)`, never an exception. An adapter set supplies
the seams it has moved into the layer (Machine.seams); `unsupported/` supplies every one, each refusing with a plain
sentence (NotOnThisMachine).

Helpers the existing tests patch (a runner, `which`) are passed in at call time (`run=`, `which=`), so a test that
replaces `idle._run` or a Host's runner still replaces what runs (PACKAGES.md §0.3 rule 2)."""
from __future__ import annotations

from typing import Protocol


class Facts(Protocol):
    def describe(self, *, run=None, which=None):
        """MachineFacts of this computer (machine/facts.py)."""

    def boot(self):
        """The name of the boot the machine is in (another after each start), or Unreadable."""


class Listeners(Protocol):                 # MS-10
    attribution: str                       # "negative" (every listener visible) | "positive" (only trusted ones)

    def table(self, port):
        """[(address, uid)] of the listeners on `port`, or Unreadable."""


class NetworkFacts(Protocol):              # MS-10
    def lan_addresses(self) -> list: ...

    def host_names(self) -> list: ...


class PeerCredentials(Protocol):           # MS-11
    def uid(self, conn) -> int:
        """The peer's effective uid; raises PeerUnknown when it cannot be told."""


class ProcessControl(Protocol):            # MS-12
    def lifeline(self): ...

    def start_time(self, pid): ...

    def descendants(self, pid): ...

    def lock_holders(self, paths): ...


class Durability(Protocol):                # MS-13
    def fsync(self, fd) -> None: ...

    def fsync_dir(self, path) -> None: ...

    def sqlite_pragmas(self) -> tuple: ...

    def runtime_dir(self): ...


class Isolation(Protocol):
    def decode_bounds(self) -> dict:
        """{"memory": "rlimit" | "watchdog" | None, "cpu", "fsize", "core", "reason"}: how a decode child is bounded
        here (artifacts/guarded.py)."""


class Supervision(Protocol):               # MS-17
    kind: str                              # "systemd" | "launchd"

    def is_active(self, label, *, run=None, home=None) -> bool:
        """Whether it runs, asked with the caller's runner (systemd) or from the pid file under the caller's home
        (launchd, which never runs a command for it)."""

    def is_enabled(self, label, *, run=None, home=None) -> bool: ...

    def start_argv(self, label) -> list: ...

    def stop_argv(self, label) -> list: ...


class Desktop(Protocol):                   # MS-14
    def has_display(self) -> bool: ...

    def recorder(self): ...

    def player(self): ...


class ServiceProviders(Protocol):          # MS-18a
    def for_service(self, name, host=None):
        """The provider chosen for stack service `name` on this computer, re-read at every call."""
