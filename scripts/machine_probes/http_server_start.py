"""Probe: why the first HTTP server of a process took about 35 s on the runner (MACOS_RUN1_CAUSES R1). The hypothesis:
http.server.HTTPServer.server_bind asks socket.getfqdn(host), a reverse name lookup, and that lookup is slow there.
Each case runs in a fresh child process, twice in that process, within LIMIT seconds: getfqdn("127.0.0.1"),
getfqdn() (this computer's own name), a ThreadingHTTPServer and a plain socketserver.TCPServer (no lookup) on
127.0.0.1, port 0. It records milliseconds and yes-or-no facts only: never a name a lookup returns, the host's name
or an address other than 127.0.0.1. A child prints one line per call as it ends, so a child stopped at its limit
still gives its first time. Safe: reads only, and listens on 127.0.0.1 for a moment.

getfqdn() asks the network's name service for this computer's own name, so that case runs only on a GitHub-hosted
runner (_common.cases_to_run); anywhere else it is recorded as not run and no call looks the own name up. The other
three look up 127.0.0.1 only (ThreadingHTTPServer's server_bind calls getfqdn("127.0.0.1")), as every HTTP server
the product's tests start does: they run everywhere."""
import json
import subprocess
import sys
import time

from _common import HOSTED_ONLY_CASES, cases_to_run, emit, spawn, tail

NAME = "http_server_start"
LIMIT = 72               # two calls of the 35 s seen on the runner fit; 4 x 72 = 288 s at most, below run_all's 300
CASES = ("getfqdn_loopback", "getfqdn_own_name", "threading_http_server", "tcp_server")
CHILD = """
import json, socket, socketserver, sys, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
case = sys.argv[1]

def shape(name):
    # yes-or-no facts about a name; the name itself never leaves this process
    return {"is_the_address": name == "127.0.0.1", "is_localhost": name.lower() == "localhost",
            "is_gethostname": name == socket.gethostname(), "has_a_dot": "." in name,
            "ends_with_local": name.lower().rstrip(".").endswith(".local")}

def call():
    start = time.monotonic()
    if case == "getfqdn_loopback":
        name = socket.getfqdn("127.0.0.1")
    elif case == "getfqdn_own_name":
        name = socket.getfqdn()
    elif case == "threading_http_server":
        server = ThreadingHTTPServer(("127.0.0.1", 0), BaseHTTPRequestHandler)
        name = server.server_name
        server.server_close()
    else:
        server = socketserver.TCPServer(("127.0.0.1", 0), socketserver.BaseRequestHandler)
        name = None
        server.server_close()
    fact = {"ms": round((time.monotonic() - start) * 1000, 1)}
    if name is not None:
        fact["result"] = shape(name)
    return fact

for step in ("first", "second"):
    try:
        fact = call()
    except Exception as e:
        fact = {"error": type(e).__name__, "errno": getattr(e, "errno", None)}
    print(json.dumps({step: fact}), flush=True)
"""


def _records(stdout: str) -> dict:
    merged = {}
    for line in stdout.splitlines():
        try:
            merged.update(json.loads(line))
        except ValueError:
            continue                                   # a line cut short when the child was stopped
    return merged


def _measure(case: str) -> dict:
    start = time.monotonic()
    process = spawn([sys.executable, "-c", CHILD, case])
    if process is None:
        return {"answered": False, "error": "the child could not start"}
    stopped = False
    try:
        out, err = process.communicate(timeout=LIMIT)
    except subprocess.TimeoutExpired:
        stopped = True
        process.kill()
        out, err = process.communicate()               # what the child printed before it was stopped
    fact = {"child_ms": round((time.monotonic() - start) * 1000, 1), "stopped_at_limit": stopped,
            **{step: value for step, value in _records(out).items() if step in ("first", "second")}}
    fact["answered"] = not stopped and process.returncode == 0 and "second" in fact
    if not stopped and process.returncode != 0:
        fact.update(exit_status=process.returncode, error=tail({"stderr": err}))
    return fact


def main():
    run = cases_to_run(CASES)
    facts = {"limit_s_per_child": LIMIT,
             **{case: _measure(case) if case in run else {"answered": False, "not_run": HOSTED_ONLY_CASES[case]}
                for case in CASES}}
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
