"""mg lane: a person opens each Menu page in turn (click Menu, click the item) and reads what it offers;
then types words in the Menu's Go to field and reads what it lists. Browser only; nothing is clicked inside pages."""
import json, re, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
D = Path("/tmp/claude-1000/uat/day1"); URL = (D/"h/ind.console.url").read_text().strip()
OUT = Path(sys.argv[1]); MG = D/"mg"
PAGES = ["Overview","Autonomy","Checkpoints","Add a phone","Privacy and web","Memory log","Knowledge","Teach & beliefs","Questions","Appearance","Research","Made and kept","Evidence","Growth"]
res = {"pages": {}, "goto": {}}
def menu(pg):
    if not pg.locator("#menu[open]").count():
        pg.get_by_role("button", name=re.compile("^Menu")).first.click(); pg.wait_for_timeout(400)
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1280,"height":800}, color_scheme="dark")
    pg = ctx.new_page(); pg.goto(URL); pg.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    for name in PAGES:
        menu(pg)
        pg.locator("#menu").get_by_text(name, exact=True).first.click(); pg.wait_for_timeout(2500)
        v = pg.locator("section.view:not([hidden])").first
        txt = v.inner_text() if v.count() else pg.locator("main").inner_text()
        btns = [t.strip()[:50] for t in v.locator("button:visible, summary:visible, a:visible").all_inner_texts()] if v.count() else []
        res["pages"][name] = {"hash": pg.url.split("#")[-1][:40], "text": txt[:1800], "buttons": btns[:60], "terminal_cmds": sorted(set(re.findall(r"nsf [a-z\-]+(?: [a-z\-]+)?", txt)))}
        pg.screenshot(path=str(MG/f"page-{re.sub('[^a-z]','',name.lower())}.png"), full_page=True)
    for w in ["forget","privacy","phone","backup","update","export","remove","uninstall","talk","permission","folder","places","about me"]:
        menu(pg); g = pg.get_by_label("Go to"); g.fill(""); g.type(w, delay=15); pg.wait_for_timeout(400)
        box = pg.locator("#menu")
        res["goto"][w] = (box.inner_text() if box.count() else "")[:400]
        pg.keyboard.press("Escape")
    b.close()
OUT.write_text(json.dumps(res, indent=1))
