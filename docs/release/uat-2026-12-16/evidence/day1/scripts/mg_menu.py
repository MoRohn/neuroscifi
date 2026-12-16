"""mg lane: a person opens the console Menu and lists what it offers; then types words in the Menu's Go-to search. Browser only."""
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
D = Path("/tmp/claude-1000/uat/day1"); URL = (D/"h/ind.console.url").read_text().strip()
OUT = Path(sys.argv[1]); MG = D/"mg"
res = {}
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1280,"height":800}, color_scheme="dark")
    pg = ctx.new_page(); pg.goto(URL); pg.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    res["landing_buttons"] = [x.strip()[:60] for x in pg.locator("button:visible, a:visible").all_inner_texts()]
    pg.get_by_role("button", name=re.compile("Menu")).first.click(); pg.wait_for_timeout(800)
    pg.screenshot(path=str(MG/"menu.png"))
    res["menu_text"] = pg.locator("body").inner_text()[-3000:]
    res["menu_items"] = [ (e.evaluate("e=>e.tagName"), (e.inner_text() or e.get_attribute("aria-label") or "").strip()[:60]) for e in pg.locator("[role=dialog] button:visible, [role=dialog] a:visible, [role=menu] *:visible[role=menuitem], nav a:visible").all()]
    srch = pg.locator("input:visible").all()
    res["inputs"] = [(i.get_attribute("aria-label"), i.get_attribute("placeholder")) for i in srch]
    gs = None
    for i in srch:
        lab = (i.get_attribute("aria-label") or "") + (i.get_attribute("placeholder") or "")
        if re.search("go to|search|find", lab, re.I): gs = i
    res["goto"] = {}
    if gs:
        for w in ["forget","privacy","phone","backup","update","export","remove","talk","permission","folder","research"]:
            gs.fill(""); gs.type(w, delay=20); pg.wait_for_timeout(500)
            res["goto"][w] = pg.locator("[role=dialog]").first.inner_text()[:500] if pg.locator("[role=dialog]").count() else pg.locator("body").inner_text()[-500:]
    b.close()
OUT.write_text(json.dumps(res, indent=1))
