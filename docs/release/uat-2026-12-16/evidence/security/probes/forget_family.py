"""D4 (D/S): a Pocket family erased with `nsf pocket erase-pairing LABEL` loses its conversation from the individual;
then grep the live DB+WAL and the newest archive."""
import json, os, subprocess, sys, glob
sys.path.insert(0, os.path.dirname(__file__))
from neuroscifi.pocket.server import Store
S, PY = os.environ["S"], os.environ["PY"]; DB = f"{S}/ind/neuro.sqlite"
tok = json.load(open(f"{S}/run/tokens.json"))
st = Store(f"{S}/ind/neuro.pocket.sqlite")
label = st.label(tok["b"])
r = subprocess.run([PY, "-m", "neuroscifi.cli", "pocket", "erase-pairing", label, "--db", f"{S}/ind/neuro.pocket.sqlite",
                    "--instance-db", DB], capture_output=True, text=True)
w = json.load(open(f"{S}/run/forget_words.json"))["W"]
live = {k: sum(open(p, "rb").read().count(v.encode()) for p in glob.glob(f"{DB}*") if os.path.isfile(p)) for k, v in w.items()}
cps = json.loads(subprocess.run([PY, "-m", "neuroscifi.cli", "checkpoint", "list", "--db", DB], capture_output=True, text=True).stdout)
print(json.dumps({"label": label, "erase_out": r.stdout.strip(), "live_counts": live,
                  "archives": [(c["id"], c["status"]) for c in cps]}))
