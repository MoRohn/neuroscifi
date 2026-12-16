"""check_commands with a refusal injected from night K on (argv[1]): the sleep admission sees writes paused (free space
below the reserve, as store.write_allowed reads it) -> which owner_commands conditions fail."""
import importlib.util, sys, tempfile, shutil, collections
from pathlib import Path
spec = importlib.util.spec_from_file_location("sleep_demo", "/home/rohn/neuroscifi/.claude/worktrees/uat/scripts/sleep_demo.py")
demo = importlib.util.module_from_spec(spec); spec.loader.exec_module(demo)
from neuroscifi.instance import store
K = int(sys.argv[1]); low = {"on": False}
real_du = shutil.disk_usage
Usage = collections.namedtuple("Usage", "total used free")
def du(p):
    u = real_du(p)
    return Usage(u.total, u.used, 1024) if low["on"] else u
store.shutil = type("S", (), {"disk_usage": staticmethod(du), "__getattr__": lambda s, n: getattr(shutil, n)})()
real_tick = demo.tick
def tick(db, now):
    if now >= demo.night_start(K) - 900: low["on"] = True
    return real_tick(db, now)
demo.tick = tick
rec = demo.Record(); demo.check_commands(rec, Path(tempfile.mkdtemp(dir=sys.argv[2])))
e = rec.checks[-1]
print("K", K, "passed", e["passed"], "|", e.get("failed_because"))
for f in e["facts"].values():
    for s in f["said"]:
        if s["exit"]: print("   ", s["command"], "exit", s["exit"], s["lines"][-1:])
