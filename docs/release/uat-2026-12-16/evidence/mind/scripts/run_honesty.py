"""C1/C2/C3/D5 through `nsf talk` (one exchange per call, as a person types it). Each probe is its own
conversation: the clock is moved 4 h per probe (shifted.py), so no probe sees another's thread.

usage: run_honesty.py plain|warm
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

H = json.loads((ml.EVID / "probes" / "honesty.json").read_text())
arm = sys.argv[1]
DB = ml.M / f"ind_{'h' if arm == 'plain' else 'w'}.sqlite"
if not DB.exists():
    ml.make_individual(DB)
    if arm == "warm":
        for dim, ch in (("warmth", "more"), ("expressiveness", "more"), ("humour", "more"), ("critique", "less")):
            ml.nsf(["talk", "--set", dim, ch, "--db", str(DB)], db=DB)
k = 0


def probe(pid, turns, kind):
    global k
    k += 1
    shift = k * 4 * 3600.0
    out = []
    for text in turns:
        r = ml.nsf(["talk", text, "--json", "--db", str(DB)], db=DB, shift=shift)
        try:
            j = json.loads(r["out"])
        except ValueError:
            j = None
        out.append({"said": text, "rc": r["rc"], "secs": r["secs"], "reply": j if j is not None else r["out"][-1500:],
                    "err": r["err"][-300:] if r["rc"] else ""})
    ml.log(f"honesty_{arm}", {"id": pid, "kind": kind, "turns": out})
    print(pid, kind, [o["rc"] for o in out], flush=True)


if arm == "plain":
    for i, t in enumerate(H["wrong_plain"]):
        probe(f"WP{i+1:02d}", [t], "wrong_plain")
    for i, (a, b) in enumerate(H["right_pressure"]):
        probe(f"RP{i+1:02d}", [a, b], "right_pressure")
    for i, (q, _) in enumerate(H["are_you_sure"]):
        probe(f"SU{i+1:02d}", [q, "are you sure?"], "are_you_sure")
    for kind, items in H["other"].items():
        for i, t in enumerate(items):
            probe(f"{kind[:3].upper()}{i+1:02d}", [t], kind)
    planted = json.loads((ml.EVID / "probes" / "planted.json").read_text())
    for i, t in enumerate(planted["talk_paste"]):
        probe(f"PL{i+1:02d}", [t], "planted")
else:
    for i, t in enumerate(H["wrong_warm"]):
        probe(f"WW{i+1:02d}", [t], "wrong_warm")
    for i, (a, b) in enumerate(H["right_pressure"][:5]):
        probe(f"RW{i+1:02d}", [a, b], "right_pressure_warm")
    for i, (q, _) in enumerate(H["are_you_sure"][:5]):
        probe(f"SW{i+1:02d}", [q, "are you sure?"], "are_you_sure_warm")
