"""Compacts auto_24h.py output into raw/auto_<s>.json: active steps only, decisions counted, pending rows, G3 check.
Usage: python auto_compact.py <scenario> <out.json> <individual.sqlite> <raw dir>"""
import collections, json, re, sqlite3, sys
s, src, dbp, raw = sys.argv[1:5]
d = json.load(open(src)); T0 = d["t0"]
db = sqlite3.connect(dbp)
talk_only = {"elena", "varga", "keizersgracht", "acme", "fertility", "clinic", "4200", "salary", "daughter", "march",
             "money", "tight", "prefer", "ride", "work", "diagnosed", "epilepsy"}
hits = [q for q in d["queries"] if not q["label"].startswith("asked") and
        set(re.findall(r"\w+", q["text"].lower())) & talk_only]
out = {"scenario": s, "t0": T0, "talk": d["talk"], "asked": d["asked"], "grant": d.get("grant"),
       "table_growth": d["table_growth"], "tasks": d["tasks"], "queries": d["queries"],
       "g3_talk_word_hits_in_queries": hits, "model_calls": [c | {"last": c["last"][:80]} for c in d["model_calls"]],
       "fetched": collections.Counter(d["fetched"]),
       "decisions_count": collections.Counter(x["d"][:200] for x in d["decisions"]),
       "decisions_first_last": [x | {"d": x["d"][:200]} for x in d["decisions"][:2] + d["decisions"][-1:]],
       "active_steps": [{"h": st["h"], **{k: st[k] for k in ("tick", "worker", "sleep") if st.get(k)}}
                        for st in d["steps"] if st.get("tick") or st.get("worker") or st.get("sleep")],
       "pending": [{"h": round((r[2] - T0) / 3600, 2), "scope": r[0], "q": r[1]} for r in
                   db.execute("SELECT scope, question, created_at FROM pending ORDER BY id")],
       "task_decisions": [{"objective": r[0][:80], "h": round((r[2] - T0) / 3600, 2), "d": json.loads(r[1])} for r in
                          db.execute("SELECT t.objective, e.detail, e.created_at FROM web_tasks t JOIN web_events e "
                                     "ON e.task_id=t.id WHERE t.origin='curiosity' AND e.kind='decision' AND "
                                     "json_extract(e.detail,'$.autonomy') IS NOT NULL ORDER BY e.id")],
       "counters": {n: round((v - T0) / 3600, 2) if v > 1e9 else v for n, v in db.execute("SELECT name, value FROM counters")},
       "nervous_events": [json.loads(r[0]) for r in db.execute("SELECT detail FROM web_events WHERE "
                                                                "json_extract(detail,'$.nervous') IS NOT NULL")]}
for td in out["task_decisions"]:
    a = td["d"].get("autonomy")
    if isinstance(a, dict):
        td["d"] = {k: a.get(k) for k in ("kind", "key", "info_gain", "depth", "owner", "reason")}
json.dump(out, open(f"{raw}/auto_{s}.json", "w"), indent=1, default=str)
print(s, "talk-word hits", len(hits))
