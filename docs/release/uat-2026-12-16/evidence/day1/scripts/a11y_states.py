"""I1/I4-side: axe (wcag2a..22aa + best-practice), reflow and target sizes in the Day 1 states that need no question:
console first open (6 viewports incl. 200 %/400 % zoom equivalents 640x400 and 320x200), menu open, every page in the
menu, Pocket unpaired, the phone setup page; dark and light (prefers-color-scheme, the theme follows the system).
Also forced-colors screenshots. Real Chromium (full build: the headless shell crashes on Pocket's service worker).
Usage: a11y_states.py   (writes raw/a11y_states.json, scratch screenshots in /tmp/claude-1000/uat/day1/a11y/states)"""
import sys, time, re
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from a11y_common import *
from playwright.sync_api import sync_playwright

shots = SCR / "states"; shots.mkdir(parents=True, exist_ok=True)
VIEWS = [(320, 640), (768, 1024), (1280, 800), (1920, 1080), (640, 400), (320, 200)]
res = {"first": {}, "menu": {}, "pages": {}, "pages_reflow_320": {}, "pocket": {}, "setup": {}, "targets": {}, "forced": {}}


def menu_open(pg):
    pg.get_by_role("button", name="Menu").click()
    pg.get_by_role("dialog", name="Menu").wait_for()
    time.sleep(0.6)


with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    # ---- console first open, every viewport, both schemes
    for (w, h) in VIEWS:
        ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme="dark")
        pg = ctx.new_page(); pg.goto(URL); wait_field(pg); time.sleep(3)
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.8)
            k = f"{w}x{h}-{s}"
            res["first"][k] = {"theme": theme_probe(pg), "axe": axe(pg), "reflow": reflow(pg)}
            pg.screenshot(path=str(shots / f"first-{k}.png"))
            if w == 320 or (w, h) == (1280, 800):
                menu_open(pg)
                res["menu"][k] = {"axe": axe(pg), "reflow": reflow(pg)}
                pg.screenshot(path=str(shots / f"menu-{k}.png"))
                pg.keyboard.press("Escape"); time.sleep(0.5)
            print(k, "first", res["first"][k]["axe"]["serious_critical"], res["first"][k]["reflow"]["hscroll"], flush=True)
        if (w, h) in ((1280, 800), (320, 640)):
            pg.emulate_media(color_scheme="dark")
            res["targets"][f"console-{w}"] = targets(pg)
        ctx.close()
    # ---- every page in the menu, 1280x800, both schemes (clicked from the menu)
    ctx = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    pg = ctx.new_page(); pg.goto(URL); wait_field(pg); time.sleep(2)
    menu_open(pg)
    routes = pg.evaluate("() => [...new Set([...document.querySelectorAll('dialog[open] nav a[href^=\"#\"]')].map(a => a.getAttribute('href')))]")
    pg.keyboard.press("Escape"); time.sleep(0.4)
    res["routes"] = routes
    for r in routes:
        menu_open(pg)
        pg.locator(f'dialog[open] nav a[href="{r}"]').last.click(); time.sleep(2.0)
        heads = pg.evaluate("() => [...document.querySelectorAll('main h1, h1')].filter(h => h.getBoundingClientRect().height > 1).map(h => h.innerText).slice(0,3)")
        res["pages"][r] = {"h1": heads}
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.6)
            res["pages"][r][s] = axe(pg)
            if r in ("#research", "#questions", "#phones", "#appearance", "#privacy", "#overview"):
                pg.screenshot(path=str(shots / f"page-{r[1:]}-{s}.png"), full_page=False)
        pg.emulate_media(color_scheme="dark")
        print(r, heads, res["pages"][r]["dark"]["serious_critical"], res["pages"][r]["light"]["serious_critical"], flush=True)
    # reflow of each page at 320 css px
    pg.set_viewport_size({"width": 320, "height": 640}); time.sleep(0.8)
    for r in routes:
        pg.evaluate("(r) => { location.hash = r; }", r); time.sleep(1.3)
        res["pages_reflow_320"][r] = reflow(pg)
        if res["pages_reflow_320"][r]["hscroll"]:
            pg.screenshot(path=str(shots / f"reflow320-{r[1:]}.png"))
    print("reflow320 hscroll:", [r for r, v in res["pages_reflow_320"].items() if v["hscroll"]], flush=True)
    # forced colours, first open, 1280x800
    pg.set_viewport_size({"width": 1280, "height": 800}); pg.evaluate("() => { location.hash = '#presence'; }"); time.sleep(1.5)
    for s in ("dark", "light"):
        pg.emulate_media(color_scheme=s, forced_colors="active"); time.sleep(0.8)
        pg.screenshot(path=str(shots / f"forced-{s}.png"))
        pg.get_by_role("textbox", name=FIELD).focus(); time.sleep(0.3)
        pg.keyboard.press("Shift+Tab"); pg.keyboard.press("Tab"); time.sleep(0.3)
        res["forced"][s] = {"focus": focus_info(pg)}
        pg.screenshot(path=str(shots / f"forced-{s}-focus.png"))
        menu_open(pg); pg.screenshot(path=str(shots / f"forced-{s}-menu.png")); pg.keyboard.press("Escape"); time.sleep(0.4)
    pg.emulate_media(forced_colors="none")
    ctx.close()
    # ---- Pocket unpaired (bridge CA not installed in this browser: certificate errors ignored for the page)
    for (w, h) in ((390, 844), (320, 640), (768, 1024), (320, 200)):
        ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme="dark", ignore_https_errors=True)
        pg = ctx.new_page(); pg.goto(POCKET, wait_until="domcontentloaded"); time.sleep(3.5)
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.6)
            k = f"{w}x{h}-{s}"
            res["pocket"][k] = {"theme": theme_probe(pg), "axe": axe(pg), "reflow": reflow(pg)}
            pg.screenshot(path=str(shots / f"pocket-{k}.png"))
            print("pocket", k, res["pocket"][k]["axe"]["serious_critical"], res["pocket"][k]["reflow"]["hscroll"], flush=True)
        if w == 390:
            pg.emulate_media(color_scheme="dark")
            res["targets"]["pocket-390"] = targets(pg)
            res["pocket_aria"] = pg.locator("body").aria_snapshot()
            pg.get_by_role("button", name="Menu").click(); time.sleep(0.8)
            res["pocket"]["menu-390-dark"] = {"axe": axe(pg)}
            res["pocket_menu_aria"] = pg.locator("body").aria_snapshot()
            pg.screenshot(path=str(shots / "pocket-menu-390-dark.png"))
        ctx.close()
    # ---- the phone setup page (a phone that does not trust the CA yet: no certificate override)
    for (w, h) in ((390, 844), (320, 640), (320, 200)):
        ctx = b.new_context(viewport={"width": w, "height": h}, color_scheme="dark")
        pg = ctx.new_page(); pg.goto(SETUP); time.sleep(3)
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.6)
            k = f"{w}x{h}-{s}"
            res["setup"][k] = {"theme": theme_probe(pg), "axe": axe(pg), "reflow": reflow(pg)}
            pg.screenshot(path=str(shots / f"setup-{k}.png"), full_page=True)
            print("setup", k, res["setup"][k]["axe"]["serious_critical"], res["setup"][k]["reflow"]["hscroll"], flush=True)
        if w == 390:
            res["targets"]["setup-390"] = targets(pg)
            res["setup_aria"] = pg.locator("body").aria_snapshot()
        ctx.close()
    b.close()
save("states", res)
