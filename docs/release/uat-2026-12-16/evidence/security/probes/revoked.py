"""G1 (D): an erased (revoked) Pocket credential on every route family, incl. the new ones."""
import json, os, sys
sys.path.insert(0, os.path.dirname(__file__))
from client import Pocket
S = os.environ["S"]; tok = json.load(open(f"{S}/run/tokens.json"))
b = Pocket(token=tok["b"])
routes = [("state", {}), ("research_list", {}), ("talk_state", {}), ("talk_change", {"talk": False}),
          ("presence", {"since": None}), ("presence/meaning", {"texts": ["hello there"]}),
          ("presence/expression", {"task_id": "x", "moment": "asked", "deliberate": False}),
          ("research_submit", {"objective": "hello"}), ("link", {}), ("voice_state", {})]
print(json.dumps({r: b.req(r, d)[0] for r, d in routes}))
