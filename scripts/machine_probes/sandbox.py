"""Probe: is `sandbox-exec` present, and does a profile that denies network make a loopback connect fail while a
profile that allows it lets the same connect through? (The negative control the sandbox profiles of DESIGN.md §8
rest on, for CPU processes.) Safe: a listener on 127.0.0.1 in this process, and two child processes."""
import shutil
import socket
import sys

from _common import emit, not_applicable, run, tail

NAME = "sandbox"
PROFILES = {
    "deny_network": "(version 1)(allow default)(deny network*)",
    "allow_default": "(version 1)(allow default)",
}
CLIENT = """
import socket, sys
try:
    socket.create_connection(("127.0.0.1", int(sys.argv[1])), timeout=5).close()
    print("connected")
except OSError as e:
    print(f"failed {type(e).__name__} errno={e.errno}")
"""


def main():
    if sys.platform != "darwin":
        not_applicable(NAME, "sandbox-exec is a macOS command")
        return
    tool = shutil.which("sandbox-exec")
    if tool is None:
        emit(NAME, "unsupported", {"sandbox_exec_present": False})
        return
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(8)                          # connections wait in the backlog: nothing needs to accept them
    port = listener.getsockname()[1]
    facts = {"sandbox_exec_present": True}
    try:
        for name, profile in PROFILES.items():
            done = run([tool, "-p", profile, sys.executable, "-c", CLIENT, str(port)], timeout=60)
            facts[name] = {"returncode": done["returncode"], "connect": done["stdout"].strip()[:120] or None}
            if done["returncode"] != 0:
                facts[name]["error"] = tail(done)
    finally:
        listener.close()
    facts["deny_blocks_and_allow_connects"] = (facts["deny_network"]["connect"] != "connected"
                                               and facts["allow_default"]["connect"] == "connected")
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
