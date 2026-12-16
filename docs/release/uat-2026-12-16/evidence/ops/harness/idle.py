"""H3 idle measure: console page open (headless full Chromium), no activity; CPU of each process over windows."""
import json, os, sys, time
UATI, SECONDS, OUT = sys.argv[1], float(sys.argv[2]), sys.argv[3]
URL = open(f"{UATI}/home/.local/share/neuroscifi/individual.console.url").read().strip()
HZ = os.sysconf("SC_CLK_TCK")
def tree():
    parent = {}
    for p in filter(str.isdigit, os.listdir("/proc")):
        try: parent[int(p)] = int(open(f"/proc/{p}/stat").read().rsplit(")",1)[1].split()[1])
        except Exception: pass
    return parent
def cpu(pid):
    try:
        f = open(f"/proc/{pid}/stat").read().rsplit(")",1)[1].split()
        return (int(f[11]) + int(f[12])) / HZ
    except Exception: return None
def procs():
    out, parent = {}, tree()
    for p in parent:
        try: line = open(f"/proc/{p}/cmdline","rb").read().replace(b"\0",b" ").decode(errors="replace")
        except Exception: continue
        if "neuroscifi.cli" in line and UATI in line:
            out[p] = next(k for k in ("web work","console","pocket serve","web tick","sleep tick","resources tick","cli") if k in line)
        else:
            q = p
            while q > 1:
                q = parent.get(q, 0)
                if q == os.getpid(): break
            if q == os.getpid() and ("chrom" in line):
                out[p] = "browser:" + ("renderer" if "--type=renderer" in line else "gpu" if "--type=gpu" in line else "main" if "--type=" not in line else "other")
    return out
from playwright.sync_api import sync_playwright
res = {}
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chromium")
    page = b.new_page(viewport={"width": 1440, "height": 900})
    t = time.time(); page.goto(URL); res["goto_load_s"] = round(time.time()-t, 3)
    res["nav"] = page.evaluate("JSON.stringify(performance.getEntriesByType('navigation')[0].toJSON())")
    res["paint"] = page.evaluate("JSON.stringify(performance.getEntriesByType('paint').map(e=>[e.name,e.startTime]))")
    time.sleep(30)
    windows = []
    for w in range(int(SECONDS // 60)):
        ps = procs(); a = {p: cpu(p) for p in ps}; t0 = time.time()
        time.sleep(60)
        dt = time.time() - t0
        row = {}
        for p, name in ps.items():
            c = cpu(p)
            if c is not None and a[p] is not None:
                row[name] = round(row.get(name, 0) + (c - a[p]) / dt * 100, 2)
        row["total_browser"] = round(sum(v for k, v in row.items() if k.startswith("browser")), 2)
        row["total_product"] = round(sum(v for k, v in row.items() if not k.startswith("browser") and k != "total_browser"), 2)
        windows.append(row)
        print(json.dumps(row), flush=True)
    res["windows"] = windows
    b.close()
json.dump(res, open(OUT, "w"), indent=1)
