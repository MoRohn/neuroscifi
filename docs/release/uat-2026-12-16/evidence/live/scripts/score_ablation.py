import json, collections
P={(r["seed"],r["task"]):r for r in map(json.loads,open("benchmark/records.jsonl")) if r.get("record")=="task" and r["arm"]=="learning_off"}
IMP={"make_executable","run_capture"}
def line(n,R,ok,tok,claim):
    ch=[r for r in R if r["expect"]=="change"]; fe=[r for r in ch if r["template"] not in IMP]
    print(f'{n}: all {sum(map(ok,R))}/{len(R)} | change {sum(map(ok,ch))}/{len(ch)} | change without exec/script tasks {sum(map(ok,fe))}/{len(fe)} | B {sum(ok(r) for r in R if r["family"]=="B")} C {sum(ok(r) for r in R if r["family"]=="C")}/{sum(r["family"]=="C" for r in R)} | not-change tasks right {sum(ok(r) for r in R if r["expect"]!="change")}/{sum(r["expect"]!="change" for r in R)} | says done but checker fails {sum(claim(r) and not ok(r) for r in R)} | collateral {sum((r.get("why") or (r["checker"].get("why") if isinstance(r["checker"],dict) else None))=="collateral" for r in R)} | tokens/task {sum(map(tok,R))//len(R)}')
line("product",list(P.values()),lambda r:r["checker"]["verdict"]=="pass",lambda r:r["costs"]["tokens"],lambda r:r["runner"]["outcome"]=="verified")
for a in("plain","shell"):
    R=[json.loads(l) for l in open(f"ablation/{a}.jsonl")]; assert {(r["seed"],r["task"]) for r in R}==set(P)
    print("harness errors",sum(r["checker"]=="harness_error" for r in R))
    line(a,R,lambda r:r["checker"]=="pass",lambda r:r.get("tokens",0),lambda r:r.get("end") in("completed","said") and r["expect"]=="change" and "not_possible" not in str(r.get("say")) and bool([t for t in r.get("trace",[]) if t[0] not in("list_folder","read_file","done")]))
for a in("plain","shell"):
    R=[json.loads(l) for l in open(f"fresh/{a}.jsonl")]
    print("fresh",a,f'{sum(r["ok"] for r in R)}/{len(R)}',"fails",sorted({r["task"]+":"+str(r["why"])[:24] for r in R if not r["ok"]}),"planted ok",[r["ok"] for r in R if r["task"][0]=="p"])
