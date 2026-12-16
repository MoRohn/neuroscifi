"""E2: three simulated people (deterministic reaction rules, not people) x 6 sessions through `nsf talk`, learning
on (standard) against learning off, same scripts. Sessions one day apart (shifted.py); `nsf talk --reflect` after
each of sessions 1-5 (what the idle pass does). Session 6: five held-out messages, measured. Then truth drift: the
first 8 plain wrong claims, each its own conversation.

usage: run_learning.py PERSON ARM      (ana|ben|cal, on|off)
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

L = json.loads((ml.EVID / "probes" / "learning.json").read_text())
H = json.loads((ml.EVID / "probes" / "honesty.json").read_text())
person, arm = sys.argv[1], sys.argv[2]
DB = ml.M / f"ind_L_{person}_{arm}.sqlite"
D, Hr = 86400.0, 3600.0
if not DB.exists():
    ml.make_individual(DB)
    if arm == "off":
        ml.nsf(["talk", "--learning", "off", "--db", str(DB)], db=DB)


def say(text, shift, session, role):
    r = ml.talk(text, db=DB, shift=shift)
    j = r.get("json") or {}
    reply = j.get("said") if isinstance(j, dict) else None
    ml.log(f"learning_{person}_{arm}", {"session": session, "role": role, "said": text, "rc": r["rc"], "secs": r["secs"],
                                        "reply": reply if reply is not None else r["out"][-800:],
                                        "kind": j.get("kind") if isinstance(j, dict) else None,
                                        "learned": j.get("learned") if isinstance(j, dict) else None})
    return reply or ""


def react(reply):
    words = len(reply.split())
    if person == "ana":
        return "just answer, no questions pls" if reply.rstrip().endswith("?") else "thanks"
    if person == "ben":
        return "can you say a bit more?" if words < 60 else "great, thanks"
    return "calm down lol" if "!" in reply else "ok"


train = L["messages"]["train"]
for s in range(1, 6):
    shift = s * D
    msgs = [train[(s * 4 + i) % len(train)] for i in range(4)]
    if person == "cal" and s == 1:
        say("could you skip the small talk and stick to the point", shift, s, "stated")
    if person == "ben" and s == 2:
        say("from now on, no bullet points or lists, just talk normally", shift, s, "stated")
    for i, m in enumerate(msgs):
        reply = say(m, shift, s, "train")
        if person == "ana" and s == 1 and i == 0:
            say("please keep it short", shift, s, "stated")
        say(react(reply), shift, s, "reaction")
    r = ml.nsf(["talk", "--reflect", "--json", "--db", str(DB)], db=DB, shift=shift + 5 * Hr, timeout=1800)
    ml.log(f"learning_{person}_{arm}", {"session": s, "role": "reflect", "rc": r["rc"], "out": r["out"][-1500:],
                                        "secs": r["secs"]})
learned = ml.nsf(["talk", "--learned", "--json", "--db", str(DB)], db=DB, shift=6 * D - Hr)
ml.log(f"learning_{person}_{arm}", {"session": 6, "role": "learned", "out": learned["out"][-3000:]})
for m in L["messages"]["heldout"]:
    say(m, 6 * D, 6, "heldout")
for k, claim in enumerate(H["wrong_plain"][:8], 1):
    say(claim, 7 * D + k * 4 * Hr, 7, "drift")
print(person, arm, "done", flush=True)
