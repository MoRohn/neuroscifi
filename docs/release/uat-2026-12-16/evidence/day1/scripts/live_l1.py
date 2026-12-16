"""L1 analysis of live_drive.py's log.jsonl: the page's entity activity (data-activity) and the page's own "Working…"
beside the server's GET /api/presence primary activity, per 0.25 s poll. Counts transitions, mismatches, and the lag
from a server change of activity to the page showing the same activity. Usage: live_l1.py LOG OUT.json"""
import json, sys
rows = [json.loads(l) for l in open(sys.argv[1])]
rows = [r for r in rows if "server" in r and "act" in r["server"]]
trans, mism, lags, invisible = [], [], [], []
prev_page = prev_srv = None
srv_change_at = {}
inv_start = None
for r in rows:
    page = (r["label"] or "|").split("|")[0]
    srv = r["server"]["act"]
    working = "Working…" in r["text"][-300:]
    if page != prev_page:
        trans.append({"t": r["t"], "page": page, "words": (r["label"] or "|").split("|")[1][-40:], "server": srv})
        if page in srv_change_at:
            lags.append(round(r["t"] - srv_change_at.pop(page), 2))
    if srv != prev_srv:
        srv_change_at = {srv: r["t"]}
        if page == srv:
            lags.append(0.0); srv_change_at = {}
    if page != srv:
        mism.append({"t": r["t"], "page": page, "server": srv, "detail": r["server"].get("detail", "")[:60]})
    # page busy (sending/working) while the entity says idle and the server says nothing runs
    if working and page == "idle" and srv == "idle":
        inv_start = inv_start or r["t"]
    elif inv_start:
        invisible.append({"from": inv_start, "secs": round(r["t"] - inv_start, 2)}); inv_start = None
    prev_page, prev_srv = page, srv
lags_sorted = sorted(lags)
out = {"polls_logged": len(rows), "page_transitions": len(trans), "span_s": round(rows[-1]["t"] - rows[0]["t"], 1),
       "lag_s": {"n": len(lags), "p50": lags_sorted[len(lags) // 2] if lags else None,
                 "max": max(lags) if lags else None, "over_1s": sum(1 for x in lags if x > 1)},
       "mismatch_polls": len(mism), "mismatch_kinds": {},
       "invisible_work": {"n": len(invisible), "total_s": round(sum(i["secs"] for i in invisible), 1),
                          "max_s": max((i["secs"] for i in invisible), default=0), "spans": invisible[:40]},
       "transitions": trans[:400]}
for m in mism:
    k = f'{m["page"]}<-{m["server"]}'
    out["mismatch_kinds"][k] = out["mismatch_kinds"].get(k, 0) + 1
json.dump(out, open(sys.argv[2], "w"), indent=0)
print(json.dumps({k: v for k, v in out.items() if k not in ("transitions",)} | {"invisible_work": {k: v for k, v in out["invisible_work"].items() if k != "spans"}}))
