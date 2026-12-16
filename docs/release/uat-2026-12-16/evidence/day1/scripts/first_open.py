"""First open of the console by a person: no instruction, 10 s of looking. Real Chromium, 1280x800, dark and light.
Writes the visible text, the accessibility tree, axe's serious/critical findings and a screenshot per scheme.
Usage: first_open.py OUTDIR [label]   (console URL read from the scratch individual's url file)"""
import json, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright

D = Path("/tmp/claude-1000/uat/day1")
URL = (D / "h/ind.console.url").read_text().strip()
AXE = Path("~/neuroscifi/.claude/worktrees/uat/node_modules/axe-core/axe.min.js").expanduser().read_text()
out = Path(sys.argv[1]); out.mkdir(parents=True, exist_ok=True)
label = sys.argv[2] if len(sys.argv) > 2 else "first"
res = {}
with sync_playwright() as p:
    b = p.chromium.launch()
    for scheme in ("dark", "light"):
        ctx = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme=scheme)
        page = ctx.new_page()
        logs = []
        page.on("console", lambda m: logs.append(f"{m.type}: {m.text}"[:300]))
        page.on("pageerror", lambda e: logs.append(f"pageerror: {e}"[:300]))
        t0 = time.time()
        page.goto(URL)
        page.locator("textarea:visible, [contenteditable=true]:visible").first.wait_for(timeout=15000)
        ready = time.time() - t0
        time.sleep(10)
        page.screenshot(path=str(out / f"{label}-{scheme}.png"))
        text = page.inner_text("body")
        aria = page.locator("body").aria_snapshot()
        page.evaluate(AXE)
        axe = page.evaluate("async () => (await axe.run(document, {resultTypes:['violations']})).violations"
                            ".map(v => ({id:v.id, impact:v.impact, n:v.nodes.length, help:v.help,"
                            " t:v.nodes.slice(0,3).map(n=>n.target.join(' '))}))")
        res[scheme] = {"ready_s": round(ready, 2), "visible_text": text, "axe": axe, "console": logs[:20]}
        (out / f"{label}-{scheme}.aria.txt").write_text(aria)
        ctx.close()
    b.close()
(out / f"{label}.json").write_text(json.dumps(res, indent=1))
for s, r in res.items():
    print(s, "ready", r["ready_s"], "axe", [(a["id"], a["impact"], a["n"]) for a in r["axe"]], "console", r["console"][:5])
print("TEXT(dark):", res["dark"]["visible_text"][:1500])
