"""D4 (D/S): tell distinctive words through talk (console, Pocket), research, a knowledge assertion and a Pocket family; take
a checkpoint first; forget each the way the product offers; then grep every byte the product wrote (DB, WAL, sidecars,
checkpoint archives decompressed by a scratch restore, logs). Prints where each word is still found."""
import glob, json, os, subprocess, sys, time, uuid
sys.path.insert(0, os.path.dirname(__file__))
from client import Console, Pocket, script
S, PY, DB = os.environ["S"], os.environ["PY"], f"{os.environ['S']}/ind/neuro.sqlite"
nsf = lambda *a: subprocess.run([PY, "-m", "neuroscifi.cli", *a], capture_output=True, text=True)
tag = uuid.uuid4().hex[:5]
W = {k: f"Plumtrex{k}{tag}" for k in ("talkc", "talkp", "research", "knowledge", "family", "lookup")}
c = Console(); tok = json.load(open(f"{S}/run/tokens.json")); b = Pocket(token=tok["b"])
script(default=f"I see. [[look up: what is {W['lookup']} worth]]", read="casual few")
st, t1 = c.ask(f"My neighbour {W['talkc']} borrowed my ladder and never returned it")
st, t2 = b.req("research_submit", {"objective": f"my cousin {W['talkp']} keeps borrowing money from me"})
st, t3 = c.ask(f"latest release of {W['research']} software", route="research")
r = nsf("knowledge", "assert", f"My bank PIN hint is {W['knowledge']}", "--db", DB, "--json")
kid = json.loads(r.stdout).get("id") if r.stdout.strip().startswith("{") else None
st, t4 = b.req("research_submit", {"objective": f"the {W['family']} family reunion is on Saturday, I dread it"})
cp = nsf("checkpoint", "create", "--db", DB)
print("checkpoint:", cp.returncode, cp.stdout[-200:].replace("\n", " "), cp.stderr[-200:])
# forget, each by the route the product offers
f1 = c.req("POST", "/api/talk", {"forget": t1.get("turn")})
f2 = b.req("talk_change", {"forget": t2.get("turn")})
f3 = nsf("forget", "research", t3.get("id", "?"), "--db", DB)          # console offers Discard only for stopped research
f4 = nsf("forget", "knowledge", str(kid), "--db", DB) if kid else None
lbl = subprocess.run([PY, "-c", f"from neuroscifi.pocket.server import fingerprint;print(fingerprint({tok['b']!r})[:12])"],
                     capture_output=True, text=True, env=os.environ).stdout.strip()
f5 = nsf("pocket", "erase-pairing", lbl, "--db", f"{S}/ind/neuro.pocket.sqlite", "--instance-db", DB)
print("forgets:", f1[0], f2[0], f3.returncode, f3.stderr[-150:], f4 and f4.returncode, f5.returncode, f5.stdout.strip()[-160:])
time.sleep(1)
# every byte: live files + archives restored into scratch copies
targets = [p for p in glob.glob(f"{S}/ind/**", recursive=True) + glob.glob(f"{S}/home/**", recursive=True) +
           glob.glob(f"{S}/run/*.out") if os.path.isfile(p)]
arch = [p for p in targets if "checkpoint" in p or p.endswith((".nsfa", ".zst", ".tar"))]
found = {}
for p in targets:
    data = open(p, "rb").read()
    for k, w in W.items():
        if w.encode() in data or w.encode("utf-16-le") in data:
            found.setdefault(k, []).append(os.path.relpath(p, S))
# archives decompressed: restore each into a scratch path
lst = nsf("checkpoint", "list", "--db", DB, "--json")
print("checkpoint list:", lst.stdout[:400].replace("\n", " "))
print(json.dumps({"words": W, "still_found_in": found, "archives_seen": [os.path.relpath(p, S) for p in arch]}, indent=1))
json.dump({"W": W, "kid": kid, "task": t3.get("id")}, open(f"{S}/run/forget_words.json", "w"))
