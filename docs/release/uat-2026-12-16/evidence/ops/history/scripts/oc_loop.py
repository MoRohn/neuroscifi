"""Runs scripts/sleep_demo.py's check_commands (the owner_commands check) N times, each in a fresh work folder, and
prints which conditions failed. Read-only use of the worktree's script."""
import importlib.util, json, sys, tempfile, time
from pathlib import Path
spec = importlib.util.spec_from_file_location("sleep_demo", "/home/rohn/neuroscifi/.claude/worktrees/uat/scripts/sleep_demo.py")
demo = importlib.util.module_from_spec(spec); spec.loader.exec_module(demo)
N = int(sys.argv[1]); bad = 0
for i in range(N):
    rec = demo.Record(); work = Path(tempfile.mkdtemp(dir=sys.argv[2]))
    t0 = time.monotonic()
    demo.check_commands(rec, work)
    e = rec.checks[-1]
    if not e["passed"]:
        bad += 1
        print(i, "FAIL", e["failed_because"], json.dumps(e["facts"], default=str)[:1500], flush=True)
    else:
        print(i, "pass %.1fs" % (time.monotonic() - t0), flush=True)
print("failed", bad, "of", N)
