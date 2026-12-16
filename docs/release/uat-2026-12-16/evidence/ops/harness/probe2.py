"""Ops lane follow-up (H, headless Chromium, SwiftShader): where the idle console page's renderer time goes.
CDP Performance metrics over 60 s idle (ScriptDuration, LayoutDuration, RecalcStyleDuration, TaskDuration) and the
page's animation frame rate (requestAnimationFrame callbacks in 5 s).
usage (inside `. env.sh NAME`): python -I probe2.py OUT.json"""
import json, os, sys, time
from playwright.sync_api import sync_playwright
URL = open(os.path.expanduser("~/.local/share/neuroscifi/individual.console.url")).read().strip()
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chromium")
    pg = b.new_context(viewport={"width": 1440, "height": 900}).new_page()
    pg.goto(URL); time.sleep(20)
    cdp = pg.context.new_cdp_session(pg); cdp.send("Performance.enable")
    get = lambda: {x["name"]: x["value"] for x in cdp.send("Performance.getMetrics")["metrics"]}
    a = get(); t = time.time(); time.sleep(60); z = get(); dt = time.time() - t
    keys = ("TaskDuration", "ScriptDuration", "LayoutDuration", "RecalcStyleDuration", "LayoutCount", "RecalcStyleCount")
    res = {k: round((z[k] - a[k]) / dt * (100 if "Duration" in k else 1), 2) for k in keys}
    res["units"] = "Duration keys: % of one core (seconds per second x 100); Count keys: per second"
    res["raf_per_s"] = pg.evaluate("new Promise(r=>{let n=0;const s=performance.now();const f=()=>{n++;if(performance.now()-s<5000)requestAnimationFrame(f);else r(n/5)};requestAnimationFrame(f)})")
    b.close()
json.dump(res, open(sys.argv[1], "w"), indent=1); print(res)
