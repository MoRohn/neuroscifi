"""I2: does the entity move under prefers-reduced-motion: reduce? Console first open, 1280x800 dark, real Chromium.
For each condition (no-preference; reduce; reduce + the panel's Motion intensity Low) the entity's element is screenshotted
twice per second for 10 s; pixel change between consecutive frames and against frame 0 (ImageMagick raw RGB + numpy), and
the number of distinct SVG geometries (hash of every path's d attribute). Also: is any CSS animation still running, and
what the panel and the Appearance page say about motion. Pocket unpaired is measured the same way (reduce only and none).
Usage: a11y_motion.py -> raw/a11y_motion.json"""
import sys, time, subprocess, hashlib
import numpy as np
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from a11y_common import *
from playwright.sync_api import sync_playwright

mo = SCR / "motion"; mo.mkdir(parents=True, exist_ok=True)
GEOM = "() => { const s = document.querySelector('button.pc-toggle svg'); return s ? [...s.querySelectorAll('path,circle,ellipse,polygon')].map(p => (p.getAttribute('d')||'') + (p.getAttribute('transform')||'') + (p.getAttribute('cx')||'') + (p.getAttribute('cy')||'')).join('|') : ''; }"


def raw(path):
    out = subprocess.run(["magick", str(path), "-depth", "8", "rgb:-"], capture_output=True, check=True).stdout
    return np.frombuffer(out, dtype=np.uint8).astype(np.int16)


def measure(pg, tag):
    el = pg.locator("button.pc-toggle").first
    frames, geoms = [], []
    for i in range(20):
        f = mo / f"{tag}-{i:02d}.png"
        el.screenshot(path=str(f), animations="allow")
        frames.append(raw(f)); geoms.append(hashlib.sha1(pg.evaluate(GEOM).encode()).hexdigest()[:10])
        time.sleep(0.5)
    def frac(a, b):
        d = np.abs(a - b).reshape(-1, 3).max(axis=1)
        return float((d > 16).mean())
    consec = [frac(frames[i], frames[i + 1]) for i in range(len(frames) - 1)]
    vs0 = [frac(frames[0], f) for f in frames[1:]]
    return {"frames": len(frames), "changed_px_consecutive_mean": round(float(np.mean(consec)), 4),
            "changed_px_consecutive_max": round(max(consec), 4), "changed_px_vs_first_max": round(max(vs0), 4),
            "frames_identical_to_previous": sum(1 for c in consec if c == 0), "distinct_svg_geometries": len(set(geoms))}


res = {}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    for tag, rm, low in (("console-none", "no-preference", False), ("console-reduce", "reduce", False), ("console-reduce-low", "reduce", True)):
        ctx = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark", reduced_motion=rm)
        pg = ctx.new_page(); pg.goto(URL); wait_field(pg); time.sleep(3)
        if low:   # the panel's Motion intensity, set by the keyboard as a person would
            pg.locator("button.pc-toggle").first.focus(); pg.keyboard.press("Enter"); time.sleep(0.6)
            pg.locator("select[id$='-intensity']").first.select_option("low"); time.sleep(0.3)
            pg.keyboard.press("Escape"); time.sleep(1.5)
        r = measure(pg, tag)
        r["matchMedia_reduce"] = pg.evaluate("() => matchMedia('(prefers-reduced-motion: reduce)').matches")
        r["running_css_animations"] = pg.evaluate("() => document.getAnimations().filter(a => a.playState === 'running').length")
        if tag == "console-reduce":
            pg.locator("button.pc-toggle").first.focus(); pg.keyboard.press("Enter"); time.sleep(0.6)
            r["panel_text"] = pg.locator(".pc-panel").first.inner_text()
            r["panel_controls"] = pg.evaluate("() => [...document.querySelectorAll('.pc-panel select, .pc-panel input, .pc-panel button')].map(e => e.id + ':' + (e.options ? [...e.options].map(o => o.text).join('/') : e.innerText || e.type))")
            pg.keyboard.press("Escape"); time.sleep(0.4)
            pg.evaluate("() => { location.hash = '#appearance'; }"); time.sleep(1.5)
            r["appearance_page_text"] = pg.locator("#appearance").first.inner_text()[:1200] if pg.locator("#appearance").count() else None
            r["any_visible_text_mentions_reduced_motion"] = pg.evaluate("() => /reduc\\w* motion|motion.*(continue|always)|always moves/i.test(document.body.innerText)")
        res[tag] = r
        print(tag, {k: v for k, v in r.items() if not k.endswith("text")}, flush=True)
        ctx.close()
    for tag, rm in (("pocket-none", "no-preference"), ("pocket-reduce", "reduce")):
        ctx = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark", reduced_motion=rm, ignore_https_errors=True)
        pg = ctx.new_page(); pg.goto(POCKET, wait_until="domcontentloaded"); time.sleep(3.5)
        res[tag] = measure(pg, tag)
        print(tag, res[tag], flush=True)
        ctx.close()
    b.close()
save("motion", res)
