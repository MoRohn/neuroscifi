"""One headless Chromium on the console (channel=chromium): ask a remark and a question in the ask box, record what
the page shows at 5/15/30/45 s, then open a finished task's report. usage: page.py LABEL OUT.jsonl [TASK_OBJECTIVE]"""
import json, os, sys, time
from playwright.sync_api import sync_playwright
UATI = os.environ.get("UATI", "/tmp/claude-1000/uat/ops/i/fault1")
URL = open(f"{UATI}/home/.local/share/neuroscifi/individual.console.url").read().strip()
label, out = sys.argv[1], sys.argv[2]
objective = sys.argv[3] if len(sys.argv) > 3 else None
rec = {"label": label, "at": time.strftime("%H:%M:%S")}

def new_lines(before, after):
    b = set(before.splitlines())
    return [l.strip()[:200] for l in after.splitlines() if l.strip() and l not in b][:25]

with sync_playwright() as pw:
    br = pw.chromium.launch(channel="chromium", headless=True)
    page = br.new_page(viewport={"width": 1280, "height": 900})
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)[:200]))
    t = time.time(); page.goto(URL, timeout=60000); page.wait_for_load_state("domcontentloaded")
    rec["load_s"] = round(time.time() - t, 2)
    time.sleep(3)
    for kind, text in (("remark", "I spent the evening reading with my quokkamarble dog"),
                       ("question", "What is the vellichor value reported by the fixture pages?")):
        before = page.inner_text("body")
        page.fill("#askObjective", text)
        page.click("#askBtn")
        t0, shots = time.time(), {}
        for mark in (5, 15, 30, 45):
            time.sleep(max(0, t0 + mark - time.time()))
            shots[mark] = new_lines(before, page.inner_text("body"))
        rec[kind] = shots
        page.screenshot(path=f"{os.path.dirname(out)}/page_{label.replace('/', '_')}_{kind}.png")
    if objective:
        page.evaluate("location.hash = '#research'")
        time.sleep(3)
        before = page.inner_text("body")
        try:
            page.get_by_text(objective, exact=False).first.click(timeout=10000)
            time.sleep(5)
            rec["report_view"] = new_lines(before, page.inner_text("body"))
        except Exception as e:
            rec["report_view"] = f"could not open: {type(e).__name__}: {str(e)[:200]}"
    rec["page_errors"] = errs[:10]
    br.close()
with open(out, "a") as f:
    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
print(json.dumps(rec, ensure_ascii=False, indent=1)[:6000])
