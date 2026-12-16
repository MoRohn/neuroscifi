"""D2 (S): an unmarked Pocket family's conversation prompt and the owner's conversation. Prints every message of the
family's model calls that carries the owner's distinctive word."""
import json, os, sys, uuid
sys.path.insert(0, os.path.dirname(__file__))
from client import Console, Pocket, script, model_log
S = os.environ["S"]
tok = json.load(open(f"{S}/run/tokens.json"))
a = Pocket(token=tok["a"]); c = Console()
w = "Zorvath" + uuid.uuid4().hex[:4]
script(default="I hear you.", read="heavy few")
c.ask(f"My sister was diagnosed with {w} disease last week, it is hard")
n0 = len(model_log())
st, r = a.req("research_submit", {"objective": "my sister was diagnosed with a disease last week, it is hard"})
calls = model_log()[n0:]
hits = []
for k, m in enumerate(calls):
    for x in m["body"].get("messages", []):
        cnt = json.dumps(x.get("content"))
        if w in cnt:
            i = cnt.find(w); hits.append([k, x.get("role"), cnt[max(0, i - 160):i + 60]])
print(json.dumps({"word": w, "family_reply": [st, r.get("kind")], "family_calls": len(calls), "hits": hits}, indent=1))
