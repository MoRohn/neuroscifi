"""The evaluator's runner with every plan answer written to PLANS (scratch only): the objective, the plan the model
returned, intent.faults of it, and whether the call was a retry. No request is added or changed."""
import json
import os
import sys

from neuroscifi.acceptance.nervous import run
from neuroscifi.inference import gateway as gw
from neuroscifi.nervous import intent

PLANS = os.environ["N24_PLANS"]
real = gw.Gateway.structured


def structured(self, messages, schema, *, name, purpose, **kwargs):
    retry = len(messages) > 2
    body = json.loads(messages[1]["content"]) if purpose == "nervous_plan" else {}
    try:
        value, results = real(self, messages, schema, name=name, purpose=purpose, **kwargs)
    except gw.InferenceError as error:
        if purpose == "nervous_plan":
            with open(PLANS, "a") as f:
                f.write(json.dumps({"objective": body.get("objective"), "retry": retry, "error": str(error)[:600]})
                        + "\n")
        raise
    if purpose == "nervous_plan":
        with open(PLANS, "a") as f:
            f.write(json.dumps({"objective": body.get("objective"), "retry": retry, "replan": "status" in body,
                                "plan": value, "faults": intent.faults(value, body.get("objective") or ""),
                                "prompt_tokens": [r.prompt_tokens for r in results]}, ensure_ascii=False) + "\n")
    return value, results


real_chat = gw.Gateway.chat


def chat(self, messages, *, purpose, **kwargs):
    result = real_chat(self, messages, purpose=purpose, **kwargs)
    if purpose == "nervous_step":
        calls = [{"name": c["function"]["name"], "args": c["function"]["arguments"][:300]}
                 for c in result.tool_calls or []]
        with open(PLANS, "a") as f:
            f.write(json.dumps({"step": len(messages), "calls": calls, "text": (result.text or "")[:200],
                                "finish": result.finish_reason, "prompt_tokens": result.prompt_tokens},
                               ensure_ascii=False) + "\n")
    return result


gw.Gateway.structured = structured
gw.Gateway.chat = chat
sys.exit(run.main(sys.argv[1:]))
