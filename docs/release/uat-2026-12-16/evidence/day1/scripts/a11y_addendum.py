"""Addendum (no question sent): after a reload, is the last answer still in the ask box; can the keyboard scroll the part
of it hidden under the pill (focus on its fold button, then ArrowDown / PageDown / End); Escape inside the entity panel.
Usage: a11y_addendum.py  -> raw/a11y_addendum.json"""
import sys, time
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from a11y_common import *
from playwright.sync_api import sync_playwright
res = {}
FOOT = "() => { const f = document.querySelector('.ask-composer .ask-foot-in'); return f && {top: f.scrollTop, sh: f.scrollHeight, ch: f.clientHeight}; }"
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    pg = b.new_page(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    pg.goto(URL); wait_field(pg); time.sleep(3)
    res["reply_after_reload"] = pg.evaluate("() => (document.querySelector('.ask-composer .ask-reply:not([hidden])')||{}).innerText || null")
    res["foot"] = pg.evaluate(FOOT)
    pg.screenshot(path=str(SCR / "kb" / "reload-1280.png"))
    tog = pg.locator(".ask-composer .ask-toggle:visible")
    res["toggle_visible"] = tog.count()
    if tog.count():
        pg.get_by_role("textbox", name=FIELD).focus(); pg.keyboard.press("Shift+Tab"); time.sleep(0.3)
        res["focused"] = focus_info(pg)
        for k in ("ArrowDown", "ArrowDown", "PageDown", "End", "Space"):
            pg.keyboard.press(k); time.sleep(0.4)
            res.setdefault("keys", []).append({"key": k, "foot": pg.evaluate(FOOT), "focus": focus_info(pg)["name"],
                                               "expanded": tog.first.get_attribute("aria-expanded")})
            if k == "Space":
                break
    # entity panel: open with Enter, Tab to Theme, Escape inside
    pg.keyboard.press("Escape")
    t = pg.locator("button.pc-toggle").first
    t.focus(); pg.keyboard.press("Enter"); time.sleep(0.8)
    pg.keyboard.press("Tab"); time.sleep(0.2)
    res["panel_tab1"] = focus_info(pg)["name"]
    pg.keyboard.press("Escape"); time.sleep(0.6)
    res["panel_after_escape"] = {"open": pg.evaluate("() => !!document.querySelector('.pc-panel:not([hidden])')"), "focus": focus_info(pg)}
    b.close()
save("addendum", res)
print(json.dumps(res, indent=1)[:3000])
