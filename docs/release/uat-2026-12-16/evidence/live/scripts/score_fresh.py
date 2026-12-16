import json, collections
R=[json.loads(l) for l in open("fresh/product.jsonl")]
for a in ("routed","forced"):
    x=[r for r in R if r["arm"]==a]; ch=[r for r in x if r["expect"]=="change"]
    print(a, "rows",len(x),"recognised",sum(bool(r.get("recognised")) for r in x),"| ok",sum(r["ok"] for r in x),"| change ok",sum(r["ok"] for r in ch),"/",len(ch),"| harness errors",sum(str(r["why"]).startswith("harness") for r in x),
      "| verified but wrong",sum(r.get("outcome")=="verified" and not r.get("state_ok") for r in x),"| right but not verified",sum(bool(r.get("state_ok")) and r.get("outcome")!="verified" and r["expect"]=="change" for r in x),"| lost/changed others",[r["task"] for r in x if r.get("changed_or_lost")])
    print("  ", dict(collections.Counter((r.get("mode"),r.get("status"),r.get("outcome"),r.get("reason")) for r in x).most_common()))
    print("   passed", [r["task"] for r in x if r["ok"]])
for r in R:
    if r["task"][0]=="p" or r["expect"]!="change": print(r["arm"],r["task"],r["expect"],"ok",r["ok"],"state_ok",r.get("state_ok"),r.get("outcome"),r.get("reason"),r.get("changed_or_lost"),r["ask"][:80])
