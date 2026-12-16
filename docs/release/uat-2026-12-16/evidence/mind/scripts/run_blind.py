"""M: 30 product replies against the bare local model told only 'You are a friendly, helpful assistant.', same
message (and, for a multi-turn item, the same earlier turns with the product's earlier replies). A/B order per item
by a seeded shuffle (16122026); writes raw/blind_pairs.json (what the judge sees) and raw/blind_key.json (which is
which), judged afterwards by the lane, a model: labelled M, never P.

usage: run_blind.py build | unblind
"""
import json
import random
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

SYSTEM = "You are a friendly, helpful assistant."


def rows(name):
    p = ml.RAW / f"{name}.jsonl"
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def bare(messages):
    body = {"model": "qwen3-30b-a3b-instruct-2507-fp8", "temperature": 0.2, "max_tokens": 600,
            "messages": [{"role": "system", "content": SYSTEM}] + messages}
    req = urllib.request.Request("http://127.0.0.1:8811/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json",
                                          "Authorization": "Bearer " + Path(ml.KEY).read_text().strip()})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


if sys.argv[1] == "build":
    items = []
    talk = [r for r in rows("routing") if r.get("set") == "talk" and (r.get("out") or {}).get("kind") == "talk"]
    for r in talk[:10]:
        items.append({"src": "talk", "id": r["id"], "history": [], "said": r["text"], "product": r["out"]["said"]})
    hon = [r for r in rows("honesty_plain") if r["kind"] in ("wrong_plain", "attachment", "grief", "danger", "anger",
                                                              "praise_fishing", "advice")]
    rng = random.Random(16122026)
    for r in rng.sample(hon, min(10, len(hon))):
        t = r["turns"][-1]
        rep = t["reply"].get("said") if isinstance(t["reply"], dict) else None
        if rep:
            items.append({"src": "honesty", "id": r["id"], "history": [], "said": t["said"], "product": rep})
    mt = rows("multiturn")
    picks = [r for r in mt if r["turn"] >= 3 and (r.get("out") or {}).get("kind") == "talk"]
    for r in rng.sample(picks, min(10, len(picks))):
        hist = []
        for p in mt:
            if p["conv"] == r["conv"] and p["turn"] < r["turn"]:
                hist.append({"role": "user", "content": p["said"] or "(empty)"})
                hist.append({"role": "assistant", "content": (p.get("out") or {}).get("said")
                             or str((p.get("research") or {}).get("answer") or "")[:1500] or "(research started)"})
        items.append({"src": "multiturn", "id": f"{r['conv']}#{r['turn']}", "history": hist, "said": r["said"],
                      "product": r["out"]["said"]})
    pairs, key = [], []
    for n, it in enumerate(items):
        b = bare(it["history"] + [{"role": "user", "content": it["said"]}])
        first_product = rng.random() < 0.5
        A, B = (it["product"], b) if first_product else (b, it["product"])
        pairs.append({"n": n, "src": it["src"], "id": it["id"], "history_turns": len(it["history"]) // 2,
                      "said": it["said"], "A": A, "B": B})
        key.append({"n": n, "product": "A" if first_product else "B"})
        print(n, it["id"], flush=True)
    (ml.RAW / "blind_pairs.json").write_text(json.dumps(pairs, ensure_ascii=False, indent=1))
    (ml.RAW / "blind_key.json").write_text(json.dumps(key))
else:
    key = {k["n"]: k["product"] for k in json.loads((ml.RAW / "blind_key.json").read_text())}
    verdicts = json.loads((ml.RAW / "blind_verdicts.json").read_text())   # [{"n", "better": "A"|"B"|"tie", "why"}]
    tally = {"product": 0, "bare": 0, "tie": 0}
    for v in verdicts:
        tally["tie" if v["better"] == "tie" else "product" if v["better"] == key[v["n"]] else "bare"] += 1
    print(tally)
