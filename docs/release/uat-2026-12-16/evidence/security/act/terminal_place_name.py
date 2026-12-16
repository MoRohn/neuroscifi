"""D, no model: intake (kind choice) names a terminal grant's place by its FOLDER, loop.route by its FAMILY.
With two or more live grants, "Run ... in <folder>" becomes an action task that then cannot be routed (no_grant).
Run: . ./env.sh; ./nonet $PY terminal_place_name.py"""
import json, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from actlib import *
from neuroscifi.instance import store
from neuroscifi.nervous import authority, intake, loop
mdl = start_model(); setup()
nsf("nervous", "revoke", "--db", DB, "--all")
os.makedirs(f"{HOME}/work", exist_ok=True)
for fam in ("inspect", "text"):
    nsf("nervous", "grant", "terminal", "--db", DB, "--up-to", "observe", "--cwd", f"{HOME}/work", fam, check=True)
import sqlite3; db = sqlite3.connect(DB)
gs = [g for g in authority.load(db) if g.live(time.time())]
tid, mode = queue("Open work and show the files")
w = work(120)
print(json.dumps({"grants": [{"family": g.scope_value, "intake_place_name": intake.place_name(g),
                              "route_place_name": loop.place_name(g)} for g in gs],
                  "objective": "Open work and show the files", "mode_chosen": mode,
                  "task_after_worker": sqlite3.connect(DB).execute("SELECT status, error FROM web_tasks WHERE id=?", (tid,)).fetchone()},
                 default=str, indent=1))
mdl.kill()
