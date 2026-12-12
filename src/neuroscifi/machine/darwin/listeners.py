"""Who listens on a loopback port on a Mac: a narrow slice of the listeners seam (MS-10), built by MS-20 because memory
by meaning on a Mac sends its key to 127.0.0.1:18441 and :18442 only after resources.monitor.stranger has looked.

macOS has no /proc/net. `lsof -nP -a -iTCP:<port> -sTCP:LISTEN -F pun`, run as the person's own account, lists the
listening sockets of that account's processes; another account's are not visible to it (proc_pidinfo refuses them
without root). So the attribution is POSITIVE: what is seen is trusted, and what is not seen may be a stranger.
resources.monitor reads `attribution` and, with "positive", refuses to send a key when no listener of this account
would accept the connection (a stranger that took the port while the service was down is not seen, and is refused
for that reason). That a process of another account cannot bind the same address and port beside this account's
listener, or a more specific address under its wildcard, is XNU's own rule in in_pcbbind (the uid check for a port
already bound): MS-10 is to confirm it with a control on a Mac.

Never raises: a reading that cannot be had, for any reason (lsof missing, it timed out, its output not in its format,
any exception in this reader), is an Unreadable, which resources.monitor.stranger takes as a refusal. Its output is
decoded with errors="replace", so bytes that are not UTF-8 give a name this reader then refuses, never an exception.

An assumption left to MS-10: resources.monitor.accepting counts a listener on the IPv6 wildcard (::) as taking a
connection to 127.0.0.1, which holds for a dual-stack socket (IPV6_V6ONLY off, the macOS default). A socket of this
account on :: with IPV6_V6ONLY set would be counted although it does not take IPv4: whether to read that option
(lsof does not show it) is MS-10's to decide. The forwarder binds 127.0.0.1, so memory by meaning does not rely on it."""
from __future__ import annotations

import ipaddress
import subprocess

from .. import Unreadable

LSOF = "/usr/sbin/lsof"
TIMEOUT = 5.0
NOTHING = 1                         # lsof's exit status when it found nothing (and printed nothing)


def _run(argv, timeout):
    return subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=timeout,
                          stdin=subprocess.DEVNULL)


def _address(name: str, kind: str) -> str | None:
    """lsof's name of a listening socket ("127.0.0.1:18441", "[::1]:18441", "*:18441") as an address: the wildcard
    as 0.0.0.0 or ::, by the socket's family."""
    host, sep, port = name.rpartition(":")
    if not sep or not port.isdigit():
        return None
    if host == "*":
        return "::" if kind == "IPv6" else "0.0.0.0"
    try:
        return str(ipaddress.ip_address(host.strip("[]").split("%", 1)[0]))
    except ValueError:                          # not an address: the reading is refused, never guessed
        return None


class Listeners:
    attribution = "positive"

    def __init__(self, run=None):
        self.run = run or _run

    def argv(self, port) -> list:
        return [LSOF, "-nP", "-a", f"-iTCP:{int(port)}", "-sTCP:LISTEN", "-F", "ptun"]

    def table(self, port):
        """[(address, uid)] of this account's processes listening on TCP `port` ([] when none), or Unreadable."""
        try:
            return self._table(port)
        except Exception as error:                  # never a reason to send: Unreadable is a refusal
            return Unreadable(f"the listeners could not be read ({type(error).__name__})")

    def _table(self, port):
        done = self.run(self.argv(port), TIMEOUT)
        text = done.stdout or ""
        if not isinstance(text, str):
            return Unreadable("lsof's output is not text")
        if done.returncode == NOTHING and not text.strip():
            return []
        if done.returncode != 0:
            return Unreadable(f"lsof gave exit status {done.returncode}")
        out, uid, kind = [], None, ""
        for line in text.splitlines():
            field, value = line[:1], line[1:]
            if field == "p":
                uid, kind = None, ""
            elif field == "u":
                uid = int(value) if value.isdigit() else None
            elif field == "t":
                kind = value
            elif field == "n":
                address = _address(value, kind)
                if address is None or uid is None:
                    return Unreadable("lsof's output is not in the form this reader knows")
                if (address, uid) not in out:
                    out.append((address, uid))
        return out
