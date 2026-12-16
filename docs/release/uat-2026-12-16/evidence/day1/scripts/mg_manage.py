"""mg lane, Manage tasks as a person at the console (1280x800, Chromium): every click is counted from first open.
Non-destructive paths are carried out; destructive ones go to the final confirmation, are screenshot and cancelled;
one single forget (a knowledge item) is confirmed. Browser only."""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
D = Path("/tmp/claude-1000/uat/day1"); URL = (D/"h/ind.console.url").read_text().strip()
OUT = Path(sys.argv[1]); MG = D/"mg"; res = []
def rec(task, path, clicks, note, **kw): res.append({"task": task, "path": path, "clicks": clicks, "note": note, **kw}); print(task, clicks, note[:150], flush=True)
with sync_playwright() as p:
    b = p.chromium.launch(); ctx = b.new_context(viewport={"width":1280,"height":800}, color_scheme="dark")
    pg = ctx.new_page(); errs=[]; pg.on("pageerror", lambda e: errs.append(str(e)[:200]))
    def fresh():
        pg.goto(URL); pg.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000); pg.wait_for_timeout(800)
    def go(name):
        pg.get_by_role("button", name=re.compile("^Menu")).first.click(); pg.wait_for_timeout(300)
        pg.locator("#menu").get_by_text(name, exact=True).first.click(); pg.wait_for_timeout(2000)
    def dlg():
        d = pg.locator("dialog[open]").last
        return d.inner_text()[:600] if d.count() else None
    # (a)+(f)+(d): Privacy and web -> How we talk
    import os
    if os.environ.get("SKIP_A") != "1":
     fresh(); go("Privacy and web")
     card = pg.locator("#h-talk").locator("xpath=..")
     rec("a see what it knows (How we talk)", "Menu > Privacy and web > How we talk card", 2, card.inner_text()[:700])
     card.get_by_text("Choose for yourself", exact=True).click(); pg.wait_for_timeout(800)
     rec("f change how it talks", "Menu > Privacy and web > Choose for yourself", 3, card.inner_text()[:900])
     pg.screenshot(path=str(MG/"f-choose.png"))
     card.get_by_text("Forget our conversations", exact=True).click(); pg.wait_for_timeout(600)
     rec("d forget everything (talk)", "Menu > Privacy and web > Forget our conversations", 3, str(dlg())); pg.screenshot(path=str(MG/"d-forget-confirm.png"))
     pg.get_by_role("button", name="Cancel").last.click(); pg.wait_for_timeout(500)
     rec("d cancel", "Cancel", 4, "dialog after cancel: " + str(dlg()))
    # (h): Autonomy switch -> off, then on again
    fresh(); go("Autonomy")
    sw = pg.get_by_role("switch", name=re.compile("Autonomous research|research", re.I))
    if not sw.count(): sw = pg.get_by_role("checkbox", name=re.compile("Autonomous research", re.I))
    rec("h research on its own off: control found", "Menu > Autonomy", 2, f"switches={sw.count()} names={[x.get_attribute('aria-label') or x.evaluate('e=>e.labels&&e.labels[0]&&e.labels[0].innerText') for x in sw.all()]}")
    tog = sw.first.locator("xpath=(ancestor::label[1] | parent::*)[1]")
    if sw.count():
        tog.click(); pg.wait_for_timeout(1500)
        rec("h switched off", "Menu > Autonomy > switch", 3, f"checked={sw.first.is_checked()} dialog={dlg()} status={pg.locator('section.view:not([hidden])').inner_text()[:400]}")
        if dlg(): pg.get_by_role("button", name=re.compile("Confirm|Switch off|Turn off")).last.click(); pg.wait_for_timeout(1200)
        tog.click(); pg.wait_for_timeout(1200); d = dlg()
        if d:
            pg.screenshot(path=str(MG/"h-on-confirm.png")); pg.locator("dialog[open] button.danger, #confirmOk").last.click(); pg.wait_for_timeout(1500)
        rec("h switched back on", "switch + confirm", 5, f"dialog={d} checked={sw.first.is_checked()}")
    # (e): Checkpoints -> Create checkpoint
    fresh(); go("Checkpoints"); v = pg.locator("section.view:not([hidden])")
    pg.get_by_role("button", name="Create checkpoint").click(); pg.wait_for_timeout(500); d = dlg()
    if d: pg.locator("#confirmOk").click()
    pg.wait_for_timeout(8000)
    rec("e export/backup", "Menu > Checkpoints > Create checkpoint", 3, f"dialog={d} page={v.inner_text()[:900]}"); pg.screenshot(path=str(MG/"e-checkpoint.png"))
    # (c): Knowledge -> Forget one item (confirmed)
    fresh(); go("Knowledge"); v = pg.locator("section.view:not([hidden])")
    first = v.get_by_role("button", name=re.compile("^Forget")).first
    lab = first.get_attribute("aria-label"); first.click(); pg.wait_for_timeout(700); d = dlg()
    pg.screenshot(path=str(MG/"c-forget-confirm.png"))
    if d: pg.locator("#confirmOk").click(); pg.wait_for_timeout(3000)
    rec("c forget one item (knowledge)", "Menu > Knowledge > Forget (on an item) > Forget/Confirm", 4, f"label={lab} dialog={d} after={v.inner_text()[:700]} toast={pg.locator('#announce').inner_text()[:300]}")
    pg.screenshot(path=str(MG/"c-forget-after.png"))
    # (g): Autonomy approvals -> look for grants / ask again
    fresh(); go("Autonomy"); t = pg.locator("section.view:not([hidden])").inner_text()
    rec("g revoke a permission", "Menu > Autonomy", 2, "grant/place mentions: " + " | ".join(l for l in t.split("\n") if re.search(r"grant|place|folder|revoke|Ask again|nsf ", l, re.I))[:900],
        buttons=[x[:40] for x in pg.locator("section.view:not([hidden]) button:visible").all_inner_texts()][:40])
    res.append({"errors": errs})
    b.close()
OUT.write_text(json.dumps((json.loads(OUT.read_text()) if OUT.exists() else []) + res, indent=1))
