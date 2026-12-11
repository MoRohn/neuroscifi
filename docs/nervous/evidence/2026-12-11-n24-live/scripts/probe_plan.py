"""Plan calls through the product gateway with the loop's own PLAN_SYSTEM, sample, PLAN_SCHEMA and retry note, as
Loop.understand makes them (at most PLAN_TRIES, one at a time): what does the owner's model answer, and what does
intent.faults say of it? Diagnosis only."""
import json
import sys

from neuroscifi.inference.gateway import Gateway
from neuroscifi.instance import store
from neuroscifi.nervous import intent, loop

db_path, kind, objective = sys.argv[1], sys.argv[2], sys.argv[3]
request, sample = loop.PLAN_SAMPLES[kind]
system = loop.PLAN_SYSTEM + f"\n\nA correct plan for the {kind} request {json.dumps(request)}: {loop._canonical(sample)}"
user = loop._canonical({"objective": objective, "environment": {"kind": kind, "class": "0123456789abcdef"},
                        "controls_by_role": {}})
db = store.open_existing(db_path)
refused = None
try:
    g = Gateway.from_db(db, db_path, task_id=None)
    for _ in range(loop.PLAN_TRIES):
        messages = [{"role": "system", "content": system}, {"role": "user", "content": user}]
        if refused:
            messages.append({"role": "user", "content": refused})
        plan, results = g.structured(messages, loop.PLAN_SCHEMA, name="plan", purpose="nervous_plan",
                                     max_tokens=loop.PLAN_TOKENS, temperature=0)
        found = intent.faults(plan, objective)
        print(json.dumps({"plan": plan, "faults": found, "prompt": [r.prompt_tokens for r in results]},
                         ensure_ascii=False))
        if not found:
            break
        refused = intent.refusal_note(found)
finally:
    db.close()
