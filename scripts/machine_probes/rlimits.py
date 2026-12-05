"""Probe: does the kernel accept RLIMIT_AS, RLIMIT_DATA and RLIMIT_RSS, and does it ENFORCE them? (MS-04's premise;
AUDIT.md PROC-06, "RLIMIT_AS on the current macOS".) For each limit a child process sets a 512 MiB soft limit, then
allocates and touches 1 GiB; the outcome is MemoryError, killed (by which signal) or succeeded. Safe: the limit is
the child's own."""
import json
import resource
import signal
import sys

from _common import emit, run, tail

NAME = "rlimits"
LIMIT = 512 << 20
SIZE = 1 << 30
CHILD = """
import json, resource, sys
name, limit, size = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
which = getattr(resource, name)
soft, hard = resource.getrlimit(which)
out = {"before": [soft, hard]}
if hard != resource.RLIM_INFINITY:
    limit = min(limit, hard)
try:
    resource.setrlimit(which, (limit, hard))
except (ValueError, OSError) as e:
    out.update(accepted=False, error=f"{type(e).__name__}: {e}")
    print(json.dumps(out), flush=True)
    sys.exit(0)
out.update(accepted=True, after=list(resource.getrlimit(which)))
print(json.dumps(out), flush=True)
try:
    block = b"\\x01" * size
    print(json.dumps({"allocation": "succeeded", "touched_bytes": len(block)}), flush=True)
except MemoryError:
    print(json.dumps({"allocation": "MemoryError"}), flush=True)
"""


def _records(stdout: str) -> dict:
    merged = {}
    for line in stdout.splitlines():
        try:
            merged.update(json.loads(line))
        except ValueError:
            continue                                   # a line cut short when the child was killed
    return merged


def main():
    limits = {}
    for name in ("RLIMIT_AS", "RLIMIT_DATA", "RLIMIT_RSS"):
        if not hasattr(resource, name):
            limits[name] = {"present": False}
            continue
        done = run([sys.executable, "-c", CHILD, name, str(LIMIT), str(SIZE)], timeout=60)   # 3 x 60 s at most
        fact = {"present": True, **_records(done["stdout"])}
        code = done["returncode"]
        if code is None:
            fact["outcome"] = done["error"]
        elif code < 0:
            try:
                signame = signal.Signals(-code).name
            except ValueError:                         # a signal number without a name is still a fact
                signame = "no name"
            fact["outcome"] = f"killed by signal {-code} ({signame})"
        elif not fact.get("accepted"):
            fact["outcome"] = "not accepted"
        elif "allocation" in fact:
            fact["outcome"] = fact["allocation"]
        else:                                          # e.g. the interpreter could not go on under the limit
            fact.update(outcome=f"exited {code} after the limit was set", error=tail(done))
        if not fact.get("accepted"):
            fact["enforced"] = None
        elif fact["outcome"] in ("MemoryError", "succeeded") or fact["outcome"].startswith("killed"):
            fact["enforced"] = fact["outcome"] != "succeeded"
        else:
            fact["enforced"] = True if "MemoryError" in done["stderr"] else None
        limits[name] = fact
    emit(NAME, "ok", {"limit_bytes": LIMIT, "allocation_bytes": SIZE, "limits": limits})


if __name__ == "__main__":
    main()
