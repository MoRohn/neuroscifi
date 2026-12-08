"""The accelerated autonomy soak (scripts/soak_sim.py) over three simulated days: the real scheduler, worker and
SQLite with an injected clock, a provider outage, a daily worker restart and a crash in the middle of a task.

The soak runs as the script runs, in a process of its own. Its growth check reads the whole interpreter's heap, and
inside a test run that heap is not the soak's alone: one resize of the interpreter's table of interned strings
(3.8 MB, charged to whichever line interned the string that tipped it, here pathlib's) fell in the last simulated
day and read as growth, depending only on which tests had run before."""
import json
import os
from pathlib import Path
import subprocess
import sys

import neuroscifi

ROOT = Path(__file__).resolve().parents[2]


def test_three_simulated_days_stay_inside_the_budgets_with_no_stuck_leases(tmp_path):
    out = tmp_path / "report.json"
    dbs = tmp_path / "dbs"
    dbs.mkdir()
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join(
        [str(Path(neuroscifi.__file__).resolve().parents[1])] + [p for p in [env.get("PYTHONPATH")] if p])
    done = subprocess.run([sys.executable, str(ROOT / "scripts" / "soak_sim.py"), "--days", "3", "--out", str(out),
                           "--db-dir", str(dbs)], env=env, capture_output=True, text=True, timeout=900)
    assert out.exists(), done.stderr[-2000:]
    report = json.loads(out.read_text())
    assert report["checks"] == {name: "ok" for name in ("budget", "reset", "drift", "growth", "leases", "decisions")}
    assert done.returncode == 0, done.stderr[-2000:]
    days = report["days"]
    assert days and all(b["autonomous"].get("searches", 0) <= 20 and b["autonomous"].get("pages", 0) <= 60
                        for b in days.values())
    assert report["faults"]["worker_crash"] == 1 and report["faults"]["provider_search_failures"] > 0
    assert report["worker_starts"] >= 4
