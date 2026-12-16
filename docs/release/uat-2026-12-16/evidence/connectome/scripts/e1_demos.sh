#!/usr/bin/env bash
# UAT 2026-12-16, lane connectome E1: re-run the cheap deterministic / stand-in demos of the learning mechanisms and
# compare with the numbers the docs record. No model calls, no network (loopback worlds the harnesses start
# themselves only), scratch HOME (e1_env.sh), product files read only. SKIP_RUNS=1 redoes only the comparisons.
# Not run: scripts/dialogue/people.py (simulated people) - every reply needs the local model at 127.0.0.1:8811;
#          scripts/sleep_demo.py Part 2 - real-clock `nsf start` daemon for minutes (Part 1 only here).
set -u
EV=/home/rohn/neuroscifi/.claude/worktrees/uat/docs/release/uat-2026-12-16/evidence/connectome
source $EV/scripts/e1_env.sh
W=/home/rohn/neuroscifi/.claude/worktrees/uat
D=/tmp/claude-1000/uat/connectome/e1/demo
RAW=$EV/raw
CAPPED="env CAP=4G /home/rohn/neuroscifi/.omc/bin/capped"
mkdir -p $D $RAW
cd $W

if [ "${SKIP_RUNS:-0}" != 1 ]; then
  # 1 learning demo (D)
  mkdir -p $D/ld $D/s; $CAPPED $PY scripts/learning_demo.py --out $D/ld --scratch $D/s; echo "learning_demo exit $?" > $D/ld/exit.txt
  # 2 learning deferral audit (D): same calls as tests/learning/test_learning_deferral.py
  mkdir -p $D/py
  cat > $D/py/deferral_audit.py <<'EOF'
import json
from neuroscifi.learning import candidate
AUDIT = {"change_share": 0.6}
spec = {"seeds": list(range(1000, 1036)), "digests": [], "signature": AUDIT, "generic": False, "horizon": None,
        "costs": "V1", "train": [], "kept": []}
out = candidate._child(json.dumps(candidate.payload(candidate.DEFER_EVERYTHING, None, spec))) | {"failed": None}
kept = candidate.keep(out)
s = out["sets"][0]
print(json.dumps({"set": {k: s[k] for k in s if not isinstance(s[k], (list, dict))}, "keep": kept}, indent=1, default=str))
EOF
  (cd $D && $CAPPED $PY py/deferral_audit.py > $D/deferral.txt 2>&1)
  # 3 sleep demo Part 1 (D, injected clock; timings are wall clock)
  mkdir -p $D/sd; $CAPPED $PY scripts/sleep_demo.py --part 1 --out $D/sleep_demo_p1.json --scratch $D/sd > $D/sleep_p1.log 2>&1
  # 4 sleep bench, first 4 development instances, all arms (D per seed); tuning ledger copied to scratch
  cp docs/quality/evidence/sleep_tuning_ledger.jsonl $D/tuning.jsonl
  $CAPPED $PY scripts/bench_sleep.py run --split development --n 4 --cycles 14 --arms all --out $D/sb4.json \
      --tuning-ledger $D/tuning.jsonl > $D/sb4.log 2>&1
  # 5 nervous evaluator, lane n3's command, both stand-ins (S)
  $CAPPED $PY -m neuroscifi.acceptance.nervous.run --run-dir $D/nd --arms learning_off --families B,C --seeds 0,1 --error-rate 0 > $D/nd.log 2>&1
  $CAPPED $PY -m neuroscifi.acceptance.nervous.run --run-dir $D/nn --arms learning_off --families B,C --seeds 0,1 --standin naive --error-rate 0 > $D/nn.log 2>&1
  # 6 foresight encounters, confirmation-2 command (seeds 8-11), arms current, instincts_fixed, full (S); current twice
  for a in current instincts_fixed full current2; do
    X=""; case $a in instincts_fixed|full) X="--foresight $a";; esac
    $CAPPED $PY -m neuroscifi.acceptance.foresight.encounters --run-dir $D/fs/$a --arms full_owner_yes --seeds 8,9,10,11 \
        --repeat-old 0.5 $X > $D/fs_$a.out 2> $D/fs_$a.err
  done
  # 7 learning cycles bench, development (D)
  $CAPPED $PY scripts/bench_learning_cycles.py run --split development --out $D/lc_dev.json > $D/lc.log 2>&1
fi

# ---- comparisons -> raw files
{ echo "# scripts/learning_demo.py --out \$D/ld --scratch \$D/s ; $(cat $D/ld/exit.txt 2>/dev/null)"; cat $D/ld/transcript.txt
  echo "## diff of transcript against docs/quality/evidence/learning_demo/transcript.txt (ids differ only):"
  diff <(sed -E 's/(slc|lg)_[0-9a-f]+/ID/g' docs/quality/evidence/learning_demo/transcript.txt) <(sed -E 's/(slc|lg)_[0-9a-f]+/ID/g' $D/ld/transcript.txt) && echo IDENTICAL
} > $RAW/e1_demo_learning_demo.txt
{ echo "# deferral audit (learning STATUS item 1): DEFER_EVERYTHING vs rules-v1, change share 0.6, seeds 1000-1035"; cat $D/deferral.txt; } > $RAW/e1_demo_learning_deferral.txt
{ echo "# scripts/sleep_demo.py --part 1 (full, 20 measurement cycles)"; cat $D/sleep_p1.log; echo; $PY - <<'EOF'
import json
r=json.load(open("docs/quality/evidence/sleep_demo.json")); o=json.load(open("/tmp/claude-1000/uat/connectome/e1/demo/sleep_demo_p1.json"))
ch=lambda x:{c["name"]:c for c in x["part1"]["checks"]}
rc,oc=ch(r),ch(o)
for n in rc: print("check",n,"recorded",rc[n]["passed"],"observed",oc[n]["passed"])
for lab,c in (("recorded",rc),("observed",oc)):
    f=c["measurements"]["facts"]
    print(lab,"steps",f["step_time"]["all_steps"],"owner_write alone",f["owner_write_wait"]["alone"],"under cycles",f["owner_write_wait"]["while_cycles_worked"],"one cycle file_bytes",f["one_cycle_adds"]["file_bytes"],"quiet closing",c["quiet"]["facts"]["closing_steps"])
EOF
} > $RAW/e1_demo_sleep_demo_p1.txt
{ echo "# scripts/bench_sleep.py run --split development --n 4 --cycles 14 --arms all (vs the same 4 instances of docs/quality/evidence/sleep_dev_14.json.gz)"; tail -4 $D/sb4.log; $PY - <<'EOF'
import json,gzip,re,collections
r=json.load(gzip.open("docs/quality/evidence/sleep_dev_14.json.gz")); o=json.load(open("/tmp/claude-1000/uat/connectome/e1/demo/sb4.json"))
rec={(i["world"],i["seed"]):i for i in r["instances"]}; diffs=[]
def cmp(a,b,p=""):
    if isinstance(a,dict) and isinstance(b,dict):
        for k in set(a)|set(b):
            if re.search(r"second|wall|_ms$|elapsed|time|bytes|by_table",k): continue
            if k not in a or k not in b: diffs.append((p+"/"+k,"missing")); continue
            cmp(a[k],b[k],p+"/"+k)
    elif isinstance(a,list) and isinstance(b,list):
        if len(a)!=len(b): diffs.append((p,"len")); return
        for i,(x,y) in enumerate(zip(a,b)): cmp(x,y,f"{p}[{i}]")
    elif a!=b: diffs.append((p,a,b))
for i in o["instances"]: cmp(rec[(i["world"],i["seed"])],i,str((i["world"],i["seed"])))
print("digests equal:",r["digests"]==o["digests"]); print("leaf differences excluding bytes/wall time:",len(diffs))
for d in diffs[:5]: print(" ",d)
def tot(insts,arm):
    c=collections.Counter()
    for i in insts: c.update({k:v for k,v in i["arms"][arm]["sleep"]["discover"].items() if k.startswith("submit")})
    return dict(c)
keys={(i["world"],i["seed"]) for i in o["instances"]}; r4=[i for i in r["instances"] if (i["world"],i["seed"]) in keys]
print("S0 submissions all 60 recorded:",tot(r["instances"],"S0"))
for arm in ("S0","S+:recheck_order"): print(arm,"recorded(4)",tot(r4,arm),"observed(4)",tot(o["instances"],arm))
for i in o["instances"]:
    k=(i["world"],i["seed"]); R=rec[k]["arms"]; O=i["arms"]
    g=lambda A,a:A[a]["file_bytes_growth_per_cycle"]; pa=lambda A,a:A[a]["figures"]["all"]["measures"]["PA"]
    print(k,"growth S0/E rec %.4f obs %.4f; PA S0-E rec %.4f obs %.4f; S0 tasks rec %d obs %d"%(g(R,"S0")/g(R,"E"),g(O,"S0")/g(O,"E"),pa(R,"S0")-pa(R,"E"),pa(O,"S0")-pa(O,"E"),R["S0"]["autonomous_tasks"],O["S0"]["autonomous_tasks"]))
EOF
} > $RAW/e1_demo_sleep_bench_n4.txt 2>&1
{ for s in nd nn; do echo "# nervous.run $s (nd default stand-in, nn naive)"; $PY -I docs/nervous/evidence/2026-12-13-v1-naive-baseline/baseline.py $D/$s/records.jsonl --json $D/${s}_summary.json; done
  $PY - <<'EOF'
import json
E="docs/nervous/evidence/2026-12-14-v1-n3-standin/"; D="/tmp/claude-1000/uat/connectome/e1/demo/"
for rec,obs in ((E+"after-default-records.jsonl",D+"nd/records.jsonl"),(E+"after-naive-records.jsonl",D+"nn/records.jsonl")):
    R={(r["seed"],r["task"]):r for r in map(json.loads,open(rec))}; O={(r["seed"],r["task"]):r for r in map(json.loads,open(obs))}
    d=[k for k in sorted(R) if R[k]["runner"].get("outcome")!=O[k]["runner"].get("outcome") or R[k]["checker"]!=O[k]["checker"]]
    print(rec.split("/")[-1],"tasks",len(R),len(O),"differing",len(d))
    for k in d: print("  ",k,R[k]["runner"].get("outcome"),R[k]["runner"].get("reason"),"->",O[k]["runner"].get("outcome"),O[k]["runner"].get("reason"))
EOF
} > $RAW/e1_demo_nervous_standin.txt 2>&1
{ for a in current instincts_fixed full current2; do echo "# foresight encounters seeds 8-11 arm $a"; cat $D/fs_$a.out; done
  echo "# recorded (docs/foresight/evidence/2026-12-14-development/runs/confirmation2-*-encounters.txt), line 'all':"
  for a in current instincts_fixed full; do echo "$a: $(grep '^all ' docs/foresight/evidence/2026-12-14-development/runs/confirmation2-$a-encounters.txt)"; done
  echo "current vs current2 (determinism):"; diff $D/fs_current.out $D/fs_current2.out && echo IDENTICAL
} > $RAW/e1_demo_foresight_conf2.txt 2>&1
{ echo "# scripts/bench_learning_cycles.py run --split development"; $PY - <<'EOF'
import json,statistics as st
o=json.load(open("/tmp/claude-1000/uat/connectome/e1/demo/lc_dev.json")); c=o["configurations"]; R=o["references"]["worlds"]
for w in ("dev-steady","dev-churn"):
    m=lambda cfg:[s["mean.correct"] for s in c[cfg]["worlds"][w]["per_seed"]]
    nl,bl,al=m("reference:no-loop"),m("baseline"),m("all"); g=[b-a for a,b in zip(nl,bl)]
    print(w,"no-loop %.3f baseline %.3f (sd %.3f) gain %+.3f (%d of 3) all %.3f RR %.3f oracle %.3f"%(st.mean(nl),st.mean(bl),st.stdev(bl),st.mean(g),sum(x>0 for x in g),st.mean(al),R[w]["round_robin"]["mean_correct"]["mean"],R[w]["oracle"]["mean_correct"]["mean"]))
print("wall_seconds",o["wall_seconds"])
EOF
  echo "# recorded docs/mcs/BASELINE.md:133-134"; sed -n 133,134p docs/mcs/BASELINE.md
} > $RAW/e1_demo_learning_cycles.txt 2>&1
ls -la $RAW/e1_demo_*
