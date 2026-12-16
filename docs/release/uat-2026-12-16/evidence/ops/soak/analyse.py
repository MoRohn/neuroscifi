"""F5 soak analysis (ops lane, UAT 2026-12-16).

usage: python3 analyse.py SAMPLES.jsonl LATENCY.jsonl OUT_DIR [WARMUP_S]
Writes OUT_DIR/summary.txt (the tables quoted in REPORT.md) and OUT_DIR/samples_compact.jsonl
(every 30 s sample: per process [RSS kB, PSS kB, fds, threads], product file sizes, page heap/nodes/listeners).
Process measures are kind H (this host, /proc); the model behind the load is the ops stand-in (kind S)."""
import json
import statistics
import sys

SAMPLES, LATENCY, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
WARM = float(sys.argv[4]) if len(sys.argv) > 4 else 1200.0
rows, head, tail = [], None, None
for line in open(SAMPLES):
    d = json.loads(line)
    if d.get("event") == "pocket":
        head = d
    elif d.get("event") == "end":
        tail = d
    elif "procs" in d:
        rows.append(d)
lat = [json.loads(x) for x in open(LATENCY)]
out = []


def p(*a):
    out.append(" ".join(str(x) for x in a))


def slope(ts, vs):
    """least-squares slope per hour."""
    n = len(ts)
    if n < 3:
        return float("nan")
    mt, mv = sum(ts) / n, sum(vs) / n
    den = sum((t - mt) ** 2 for t in ts)
    return sum((t - mt) * (v - mv) for t, v in zip(ts, vs)) / den * 3600 if den else float("nan")


def at(series, t):
    return min(series, key=lambda x: abs(x[0] - t))[1]


def pct(a, b):
    return (b - a) / a * 100 if a else float("nan")


def q(vs, f):
    vs = sorted(vs)
    return vs[min(len(vs) - 1, int(f * len(vs)))] if vs else float("nan")


T_END = rows[-1]["t"]
p(f"samples {len(rows)} (every ~30 s), t = {rows[0]['t']} .. {T_END} s ({T_END / 3600:.2f} h); warm-up cut at t = {WARM:.0f} s")
p(f"pocket pairing (first line): {head}")
p(f"end line: {json.dumps(tail)[:600] if tail else 'MISSING (driver did not write its end line)'}")
p(f"page errors counted in samples: first {rows[0]['errors']}, last {rows[-1]['errors']}")

# ---- processes
names = sorted({k for r in rows for k in r["procs"]})
p("\n## Processes (H): value at warm-up -> end, change %, least-squares slope per hour after warm-up (as % of warm-up value)")
p(f"{'process':34} {'n':>4} {'RSS MB w->e':>17} {'chg%':>6} {'slope%/h':>8} {'PSS MB w->e':>17} {'chg%':>6} {'slope%/h':>8} {'fds w->e':>9} {'thr w->e':>9}")
proc_summary = {}
for name in names:
    ser = [(r["t"], r["procs"][name]) for r in rows if name in r["procs"]]
    after = [(t, m) for t, m in ser if t >= WARM]
    if len(after) < 3:
        p(f"{name:34} {len(ser):>4} (too few samples after warm-up)")
        continue
    w, e = at(ser, WARM), ser[-1][1]
    ts = [t for t, _ in after]
    rs = slope(ts, [m["VmRSS"] for _, m in after])
    ps = slope(ts, [m["Pss"] for _, m in after])
    fmax = max(m["fds"] for _, m in after)
    tmax = max(m["Threads"] for _, m in after)
    proc_summary[name] = dict(rss_w=w["VmRSS"], rss_e=e["VmRSS"], pss_w=w["Pss"], pss_e=e["Pss"], fds_w=w["fds"], fds_e=e["fds"],
                              fds_max=fmax, thr_w=w["Threads"], thr_e=e["Threads"], thr_max=tmax,
                              rss_slope_pct_h=rs / w["VmRSS"] * 100, pss_slope_pct_h=ps / w["Pss"] * 100)
    p(f"{name:34} {len(ser):>4} {w['VmRSS'] / 1024:7.1f}->{e['VmRSS'] / 1024:7.1f} {pct(w['VmRSS'], e['VmRSS']):6.1f} "
      f"{rs / w['VmRSS'] * 100:8.2f} {w['Pss'] / 1024:7.1f}->{e['Pss'] / 1024:7.1f} {pct(w['Pss'], e['Pss']):6.1f} "
      f"{ps / w['Pss'] * 100:8.2f} {w['fds']:>4}->{e['fds']:<4} {w['Threads']:>4}->{e['Threads']:<4} (fd max {fmax}, thr max {tmax})")
p("first sample values (t~8 s) for reference: " + ", ".join(
    f"{k.split(':')[0]} RSS {v['VmRSS'] / 1024:.0f} MB" for k, v in rows[0]["procs"].items() if not k.startswith("browser")))
over = [k for k, v in proc_summary.items() if pct(v["pss_w"], v["pss_e"]) > 20 or pct(v["rss_w"], v["rss_e"]) > 20]
p(f"processes with RSS or PSS growth > 20 % warm-up -> end: {over or 'none'}")

# ---- files
p("\n## Files under the scratch HOME (bytes): first, warm-up, end, max, slope after warm-up (bytes/h), drops (= shrink events)")
files = sorted({k for r in rows for k in r["sizes"]})
for f in files:
    ser = [(r["t"], r["sizes"].get(f, 0)) for r in rows]
    after = [x for x in ser if x[0] >= WARM]
    drops = sum(1 for a, b in zip(ser, ser[1:]) if b[1] < a[1])
    p(f"{f.replace('.local/share/', ''):62} {ser[0][1]:>11} {at(ser, WARM):>11} {ser[-1][1]:>11} {max(v for _, v in ser):>11} "
      f"{slope([t for t, _ in after], [v for _, v in after]):>12.0f} drops {drops}")
db = "individual.sqlite"
main = [(r["t"], sum(v for k, v in r["sizes"].items() if k.endswith("neuroscifi/" + db) or k.endswith("neuroscifi/" + db + "-wal"))) for r in rows]
p(f"main DB + WAL: warm-up {at(main, WARM)} -> end {main[-1][1]} bytes, slope after warm-up {slope([t for t, v in main if t >= WARM], [v for t, v in main if t >= WARM]):.0f} bytes/h")
tot = [(r["t"], sum(v for k, v in r["sizes"].items() if "neuroscifi" in k)) for r in rows]
p(f"all product files: first {tot[0][1]} warm-up {at(tot, WARM)} end {tot[-1][1]} bytes; slope after warm-up {slope([t for t, v in tot if t >= WARM], [v for t, v in tot if t >= WARM]):.0f} bytes/h")

# ---- pages
p("\n## Pages (H, CDP Performance.getMetrics; JSHeapUsedSize is read without a forced GC)")
for label in ("console", "pocket"):
    for key in ("heap", "nodes", "listeners"):
        ser = [(r["t"], r[f"{key}_{label}"]) for r in rows if isinstance(r.get(f"{key}_{label}"), (int, float))]
        bad = sum(1 for r in rows if isinstance(r.get(f"{key}_{label}"), str))
        if not ser:
            p(f"{label} {key}: no numeric samples ({bad} errors)")
            continue
        after = [x for x in ser if x[0] >= WARM]
        vs = [v for _, v in after]
        w = at(ser, WARM)
        s = slope([t for t, _ in after], vs)
        p(f"{label:8} {key:9} first {ser[0][1]:>12.0f} warm-up {w:>12.0f} end {ser[-1][1]:>12.0f} min/median/max after warm-up "
          f"{min(vs):.0f}/{statistics.median(vs):.0f}/{max(vs):.0f}  slope {s:.0f}/h ({s / w * 100 if w else 0:.2f} %/h)  errors {bad}")

# ---- latency
p("\n## Requests (S model behind them): count by path and code")
paths = sorted({(x["m"], x["p"]) for x in lat})
for m, path in paths:
    xs = [x for x in lat if (x["m"], x["p"]) == (m, path)]
    codes = {}
    for x in xs:
        codes[x["code"]] = codes.get(x["code"], 0) + 1
    p(f"{m:4} {path:28} n={len(xs):4} codes={codes}")
kinds = {}
for x in lat:
    if x["m"] == "POST" and x["p"] == "/api/web/tasks":
        kinds[x["kind"]] = kinds.get(x["kind"], 0) + 1
p(f"POST /api/web/tasks returned kind: {kinds} (None = a queued research task)")
p("\n## Latency p50 / p95 / max (ms) per 30-min bucket")
nb = int(max(x["t"] for x in lat) // 1800) + 1
p(f"{'path':34} " + " ".join(f"{'b' + str(i) + ' ' + str(i * 30) + '-' + str(i * 30 + 30) + 'min':>22}" for i in range(nb)))
for m, path in paths:
    cells = []
    for i in range(nb):
        vs = [x["ms"] for x in lat if (x["m"], x["p"]) == (m, path) and i * 1800 <= x["t"] < (i + 1) * 1800 and x["code"] == 200]
        cells.append(f"{q(vs, .5):6.0f}/{q(vs, .95):6.0f}/{max(vs) if vs else float('nan'):7.0f}" if vs else f"{'-':>22}")
    p(f"{m + ' ' + path:34} " + " ".join(f"{c:>22}" for c in cells))
talk = [x for x in lat if x["kind"] == "talk"]
p(f"remark (kind talk) latency first 30 min vs last 30 min p50: {q([x['ms'] for x in talk if x['t'] < 1800], .5):.0f} vs "
  f"{q([x['ms'] for x in talk if x['t'] >= T_END - 1800], .5):.0f} ms")

open(f"{OUT}/summary.txt", "w").write("\n".join(out) + "\n")
print("\n".join(out))

# ---- compact copy
with open(f"{OUT}/samples_compact.jsonl", "w") as fh:
    if head:
        fh.write(json.dumps(head) + "\n")
    for r in rows:
        fh.write(json.dumps({"t": r["t"], "p": {k: [v["VmRSS"], v["Pss"], v["fds"], v["Threads"]] for k, v in r["procs"].items()},
                             "s": {k.split("/")[-1]: v for k, v in r["sizes"].items() if "neuroscifi" in k},
                             "pg": [r.get(f"{a}_{b}") for b in ("console", "pocket") for a in ("heap", "nodes", "listeners")],
                             "err": r["errors"]}, separators=(",", ":")) + "\n")
    if tail:
        fh.write(json.dumps(tail) + "\n")
