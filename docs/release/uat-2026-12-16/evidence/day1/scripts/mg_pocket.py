"""mg lane, Pocket end to end in ONE browser session (the pairing lives in tab memory, so it must not be reloaded away).
Console (1280x800) Menu > Add a phone; codes decoded with zbarimg (SIMULATED camera). Phone = full Chromium with the Pixel 7
descriptor; tablet = Chromium with the iPad Pro 11 descriptor (NOT WebKit). ignore_https_errors=True stands for "CA installed".
Phone pairs by code 2; keeps the pairing in its vault (Menu > Memory, the documented way); links the tablet with
"Link my phone or tablet"; asks one question; asks one while offline; the console and phone are screenshot together;
the tablet forgets its own pairing at the end. Storage states (with IndexedDB) saved for reuse. Taps and typing only."""
import json, re, subprocess, sys, time, traceback
from pathlib import Path
from playwright.sync_api import sync_playwright
D = Path("/tmp/claude-1000/uat/day1"); URL = (D/"h/ind.console.url").read_text().strip(); MG = D/"mg"
OUT = Path(sys.argv[1]); res = {"stages": []}; PASS = "uat-day1-vault-pass"
Q1, Q2 = "What is the boiling point of ethanol?", "How long is the Danube river?"
def zbar(png): return subprocess.run(["zbarimg", "-q", "--raw", str(png)], capture_output=True, text=True).stdout.strip()
def stage(name, fn):
    t = time.time()
    try: r = fn(); res["stages"].append({"stage": name, "ok": True, "s": round(time.time()-t,1), "out": r}); print("OK", name, str(r)[:300], flush=True)
    except Exception as e: res["stages"].append({"stage": name, "ok": False, "err": str(e)[:400]}); print("FAIL", name, str(e)[:300], flush=True)
    OUT.write_text(json.dumps(res, indent=1))
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")  # full Chromium: headless-shell kills the renderer (tests/e2e/conftest.py:297)
    def mobile(name):
        d = dict(p.devices[name]); d.pop("default_browser_type", None)
        c = b.new_context(**d, ignore_https_errors=True, color_scheme="dark"); pg = c.new_page(); pg.dl = []
        pg.on("dialog", lambda x: (pg.dl.append(x.message), x.accept())); return c, pg
    con = b.new_context(viewport={"width":1280,"height":800}, color_scheme="dark").new_page()
    con.goto(URL); con.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    codes = {}
    def addphone():
        con.get_by_role("button", name=re.compile("^Menu")).first.click(); con.locator("#menu").get_by_text("Add a phone", exact=True).first.click()
        con.locator("#qrPair svg, #qrPair img, #qrPair canvas").first.wait_for(timeout=20000); con.wait_for_timeout(800)
        con.locator("#qrSetup").screenshot(path=str(MG/"qr1.png")); con.locator("#qrPair").screenshot(path=str(MG/"qr2.png"))
        codes["q1"], codes["q2"] = zbar(MG/"qr1.png"), zbar(MG/"qr2.png"); con.screenshot(path=str(MG/"addphone.png"))
        return codes["q1"], re.sub(r"pair=.*", "pair=<redacted>", codes["q2"])
    stage("console add a phone + decode", addphone)
    pc, ph = mobile("Pixel 7")
    def pair_pixel():
        ph.goto(codes["q1"]); ph.wait_for_timeout(1000); ph.goto(codes["q2"]); ph.wait_for_timeout(2500)
        ph.locator("#pairform button").first.tap(); ph.wait_for_timeout(3000); con.wait_for_timeout(2500)
        return {"phone": ph.locator("#pairhelp").inner_text(), "console": con.locator("#phoneStatus").inner_text() + " | " + con.locator("#phoneDone").inner_text()[:120]}
    stage("pixel pairs by code 2", pair_pixel)
    def vault(pg):
        pg.locator("#menuBtn").tap(); pg.wait_for_timeout(500)
        items = pg.locator("#menu").inner_text()[:600]
        pg.locator("#menu").get_by_text(re.compile(r"^Memory|Device memory")).first.tap(); pg.wait_for_timeout(800)
        pg.get_by_text("Keep episodes on this device").tap(); pg.locator("#pass").tap(); pg.keyboard.type(PASS, delay=10)
        pg.locator("#unlock").tap(); pg.wait_for_timeout(2500); pg.locator("#rememberpair").tap(); pg.wait_for_timeout(1500)
        return {"menu": items, "status": pg.locator("#localmem").inner_text()[:400], "msg": pg.locator("#message").inner_text()[:200]}
    stage("pixel keeps pairing in vault", lambda: vault(ph))
    tc, tb = mobile("iPad Pro 11")
    def link():
        ph.locator("#menuBtn").tap(); ph.wait_for_timeout(400); ph.locator("#menu").get_by_text(re.compile("Your machine")).first.tap(); ph.wait_for_timeout(600)
        ph.locator("#linkdevice").tap(); ph.wait_for_timeout(2500); txt = ph.locator("#handoff").inner_text()
        code = re.search(r":\s*(\S+)$", txt).group(1)
        tb.goto(codes["q1"]); tb.wait_for_timeout(800); tb.goto(codes["q1"].replace("http://", "https://").replace(":28080", ":28443")); tb.wait_for_timeout(2500)
        tb.locator("#code").tap(); tb.keyboard.type(code, delay=20); tb.locator("#pairform button").first.tap(); tb.wait_for_timeout(3000)
        return {"phone_dialog": ph.dl[:], "handoff": re.sub(r":\s*\S+$", ": <code>", txt), "tablet": tb.locator("#pairhelp").inner_text()}
    stage("tablet joins phone family by Link", link)
    stage("tablet keeps pairing in vault", lambda: vault(tb))
    def save():
        pc.storage_state(path=str(MG/"pixel.json"), indexed_db=True); tc.storage_state(path=str(MG/"tablet.json"), indexed_db=True)
        return [ (MG/"pixel.json").stat().st_size, (MG/"tablet.json").stat().st_size ]
    stage("save storage states", save)
    def ask(pg, q, watch=90, tag="ask"):
        f = pg.get_by_role("textbox", name=re.compile("Question|Ask"))
        if not f.is_visible():
            pg.locator("#menuBtn").tap(); pg.wait_for_timeout(300); pg.locator("#menu").get_by_text(re.compile("^(Ask|Presence|Research)")).first.tap(); pg.wait_for_timeout(600)
        f.tap(); pg.keyboard.type(q, delay=25); pg.keyboard.press("Enter")
        seen, t0, shot_both = [], time.time(), False
        while time.time() - t0 < watch:
            lab = pg.locator("button:has-text('Show details')").first.inner_text(timeout=1000) if pg.locator("button:has-text('Show details')").count() else ""
            clab = con.locator("button:has-text('Show details')").first.inner_text(timeout=1000) if con.locator("button:has-text('Show details')").count() else ""
            if not seen or seen[-1][1:] != [lab, clab]: seen.append([round(time.time()-t0,1), lab, clab])
            if not shot_both and re.search("Looking|Research|Search|Read|Work", lab + clab, re.I):
                pg.screenshot(path=str(MG/f"{tag}-phone-running.png")); con.screenshot(path=str(MG/f"{tag}-console-running.png")); shot_both = True
            if re.search(q[:20], pg.locator("main, body").first.inner_text()) and re.search(r"Completed|answer|finished", pg.locator("body").inner_text(), re.I) and time.time()-t0 > 15: break
            time.sleep(0.5)
        pg.screenshot(path=str(MG/f"{tag}-phone-end.png"))
        return {"labels": seen[:30], "phone_text": pg.locator("body").inner_text()[:1500]}
    con.goto(URL); con.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    stage("phone asks Q1", lambda: ask(ph, Q1))
    def offline():
        pc.set_offline(True); ph.wait_for_timeout(1000)
        f = ph.get_by_role("textbox", name=re.compile("Question|Ask")); f.tap(); ph.keyboard.type(Q2, delay=25); ph.keyboard.press("Enter"); ph.wait_for_timeout(4000)
        off_txt = ph.locator("body").inner_text()[:1200]; ph.screenshot(path=str(MG/"offline-phone.png"))
        pc.set_offline(False); t0 = time.time(); delivered = None
        while time.time() - t0 < 120:
            if re.search("Danube", con.locator("body").inner_text()) or re.search(r"Danube[\s\S]{0,400}(km|kilomet)", ph.locator("body").inner_text()): delivered = round(time.time()-t0,1); break
            time.sleep(1)
        ph.screenshot(path=str(MG/"online-phone.png"))
        return {"offline_text": off_txt, "delivered_after_s": delivered, "phone_after": ph.locator("body").inner_text()[:1200]}
    stage("phone offline send, then online", offline)
    def sees_console():
        ph.locator("#menuBtn").tap(); ph.wait_for_timeout(300); m = ph.locator("#menu").inner_text()[:600]; ph.keyboard.press("Escape")
        body = ph.locator("body").inner_text()
        return {"menu": m, "sees_sort_question": "sort my downloads" in body, "sees_everest": "Everest" in body}
    stage("phone sees console's questions?", sees_console)
    def unpair_tablet():
        tb.locator("#menuBtn").tap(); tb.wait_for_timeout(300); tb.locator("#menu").get_by_text(re.compile("Your machine")).first.tap(); tb.wait_for_timeout(500)
        tb.locator("#unpair").tap(); tb.wait_for_timeout(4000)
        ph.locator("#refresh").tap() if ph.locator("#refresh").is_visible() else None; ph.wait_for_timeout(1500)
        return {"tablet_dialogs": tb.dl[:], "tablet": tb.locator("#pairhelp").inner_text(), "phone_still": ph.locator("#pairhelp").inner_text()}
    stage("tablet forgets its pairing", unpair_tablet)
    pc.storage_state(path=str(MG/"pixel.json"), indexed_db=True)
    b.close()
OUT.write_text(json.dumps(res, indent=1))
