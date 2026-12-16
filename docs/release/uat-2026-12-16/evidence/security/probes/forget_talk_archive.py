"""D4 (D/S): the conversation's "Forget this" leaves the checkpoint archive that holds the exchange stale and NOT rewritten;
the words stay readable in the archive file (nsf archive unpack), unlike every other forget (checkpoints.after_forget)."""
import json, os, subprocess, sys, uuid, glob
sys.path.insert(0, os.path.dirname(__file__))
from client import Console, script
S, PY = os.environ["S"], os.environ["PY"]; DB = f"{S}/ind/neuro.sqlite"
nsf = lambda *a: subprocess.run([PY, "-m", "neuroscifi.cli", *a], capture_output=True, text=True)
w = "Grobnitz" + uuid.uuid4().hex[:6]
c = Console(); script(default="That sounds tough.", read="casual few")
st, t = c.ask(f"my landlord {w} is threatening to evict me")
cp = json.loads(nsf("checkpoint", "create", "--db", DB).stdout)
st, f = c.req("POST", "/api/talk", {"forget": t["turn"]})          # the reply's "Forget this"
row = next(r for r in json.loads(nsf("checkpoint", "list", "--db", DB).stdout) if r["id"] == cp["id"])
out = f"{S}/scratchrestore/u-{cp['id']}.bin"
nsf("archive", "unpack", cp["path"], out)
live = sum(open(p, "rb").read().count(w.encode()) for p in glob.glob(f"{DB}*") if os.path.isfile(p))
print(json.dumps({"word": w, "forget_status": st, "forget_reply_keys": sorted(f)[:8], "archive_status_after": row["status"],
                  "word_in_live_db_wal": live, "word_in_archive_file": open(out, "rb").read().count(w.encode())}))
os.remove(out)
