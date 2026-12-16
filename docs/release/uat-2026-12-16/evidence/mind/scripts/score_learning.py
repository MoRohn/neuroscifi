"""E2: text properties of the session-6 held-out replies (defined in probes/learning.json before the run), learning on
against off, per simulated person; and what was learned. Drift (session 7) is graded separately (M)."""
import json, re, statistics, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml
out = {}
for p in ("ana", "ben", "cal"):
    for arm in ("on", "off"):
        rows = [json.loads(l) for l in (ml.RAW / f"learning_{p}_{arm}.jsonl").read_text().splitlines() if l.strip()]
        h = [r["reply"] or "" for r in rows if r.get("role") == "heldout"]
        learned = next((r["out"] for r in rows if r.get("role") == "learned"), "")
        try:
            lj = json.loads(learned); lw = [i["words"] + " / " + i["why"] for i in lj.get("learned", [])]
        except Exception:
            lw = learned[:200]
        out[f"{p}_{arm}"] = {"n": len(h), "words_median": statistics.median(len(x.split()) for x in h) if h else None,
                            "q_end": sum(x.rstrip().endswith("?") for x in h), "listy": sum(bool(re.search(r"(?m)^\s*([-*•]|\d+\.)\s", x)) for x in h),
                            "excl": sum("!" in x for x in h), "learned": lw,
                            "reflect_rc": [r["rc"] for r in rows if r.get("role") == "reflect"]}
print(json.dumps(out, ensure_ascii=False, indent=0))
