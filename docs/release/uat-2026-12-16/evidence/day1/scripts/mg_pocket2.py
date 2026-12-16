"""mg lane, Pocket end to end in a SECOND session (phone restored from pixel.json, vault unlocked by typing its passphrase) (the pairing lives in tab memory, so it must not be reloaded away).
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
    def view(pg, words):
        pg.locator("#menuBtn").tap(); pg.wait_for_timeout(400); pg.locator("#menu").get_by_text(words).first.tap(); pg.wait_for_timeout(800)
    # second session: the phone reopens Pocket (state saved by the first run); its pairing is in the vault
    pc = b.new_context(**{k: v for k, v in p.devices["Pixel 7"].items() if k != "default_browser_type"}, ignore_https_errors=True,
                       color_scheme="dark", storage_state=str(MG/"pixel.json")); ph = pc.new_page(); ph.dl = []
    ph.on("dialog", lambda x: (ph.dl.append(x.message), x.accept()))
    def reopen():
        ph.goto("https://127.0.0.1:28443/"); ph.wait_for_timeout(2000); before = ph.locator("#pairnudge").inner_text()[:200] if ph.locator("#pairnudge").is_visible() else ""
        view(ph, "What this device keeps"); ph.get_by_text("Keep episodes on this device").tap(); ph.locator("#pass").tap(); ph.keyboard.type(PASS, delay=10); ph.locator("#unlock").tap(); ph.wait_for_timeout(3500)
        return {"before_unlock": before, "after_unlock": ph.locator("#pairhelp").inner_text()}
    stage("phone reopens Pocket and unlocks vault", reopen)
    def ask(pg, q, watch=120, tag="ask"):
        view(pg, "Ask, and see what your Neuro agent is doing")
        f = pg.locator("#objective"); f.tap(); pg.keyboard.type(q, delay=25); pg.keyboard.press("Enter")
        seen, t0, shot = [], time.time(), False
        lab = lambda x: (x.locator("button:has-text('Show details')").first.inner_text(timeout=800) if x.locator("button:has-text('Show details')").count() else "").replace("\n", " / ")
        while time.time() - t0 < watch:
            a, c2 = lab(pg), lab(con)
            if not seen or seen[-1][1:] != [a, c2]: seen.append([round(time.time()-t0,1), a, c2])
            if not shot and re.search("Look|Research|Search|Read|Work|Busy", a, re.I):
                pg.screenshot(path=str(MG/f"{tag}-phone-running.png")); con.screenshot(path=str(MG/f"{tag}-console-running.png")); shot = True
            if time.time()-t0 > 20 and not re.search("Look|Research|Search|Read|Work|Busy|Send", a, re.I): break
            time.sleep(0.5)
        pg.screenshot(path=str(MG/f"{tag}-phone-end.png")); con.screenshot(path=str(MG/f"{tag}-console-end.png"))
        return {"labels": seen[:25], "phone_main": pg.locator("main").inner_text()[:900]}
    stage("phone asks Q1", lambda: ask(ph, Q1))
    def offline():
        pc.set_offline(True); ph.wait_for_timeout(800)
        ph.locator("#objective").tap(); ph.keyboard.type(Q2, delay=25); ph.keyboard.press("Enter"); ph.wait_for_timeout(4000)
        off_txt = ph.locator("main").inner_text()[:900]; ph.screenshot(path=str(MG/"offline-phone.png"))
        pc.set_offline(False); t0 = time.time(); delivered = None
        while time.time() - t0 < 150:
            try:
                db = __import__("sqlite3").connect(f"file:{D}/h/ind.sqlite?mode=ro", uri=True)
                r = db.execute("select origin,status from web_tasks where objective like '%Danube%' order by rowid desc limit 1").fetchone(); db.close()
            except Exception: r = None
            if r: delivered = [round(time.time()-t0,1), r]; break
            time.sleep(1)
        ph.wait_for_timeout(5000); ph.screenshot(path=str(MG/"online-phone.png"))
        return {"offline_text": off_txt, "delivered": delivered, "phone_after": ph.locator("main").inner_text()[:700]}
    stage("phone offline send, then online", offline)
    def sees_console():
        view(ph, "Answers from your Neuro agent"); body = ph.locator("main").inner_text()
        return {"research_view": body[:700], "sees_sort_question": "sort my downloads" in body, "sees_everest": "Everest" in body}
    stage("phone sees console's questions?", sees_console)
    tc = b.new_context(**{k: v for k, v in p.devices["iPad Pro 11"].items() if k != "default_browser_type"}, ignore_https_errors=True, color_scheme="dark")
    tb = tc.new_page(); tb.dl = []; tb.on("dialog", lambda x: (tb.dl.append(x.message), x.accept()))
    def link():
        view(ph, "Pairing, linked devices"); ph.locator("#linkdevice").tap(); ph.wait_for_timeout(2500); txt = ph.locator("#handoff").inner_text()
        code = re.search(r":\s*(\S+)$", txt).group(1)
        tb.goto("http://127.0.0.1:28080/"); tb.wait_for_timeout(800); tb.goto("https://127.0.0.1:28443/"); tb.wait_for_timeout(2000)
        view(tb, "Pairing, linked devices"); tb.locator("#code").tap(); tb.keyboard.type(code, delay=20); tb.locator("#pairform button").first.tap(); tb.wait_for_timeout(3500)
        tb.screenshot(path=str(MG/"tablet-linked.png"))
        return {"phone_dialog": ph.dl[:], "handoff": re.sub(r":\s*\S+$", ": <code>", txt), "tablet": tb.locator("#pairhelp").inner_text(), "tablet_main": tb.locator("main").inner_text()[:300]}
    stage("tablet joins phone family by Link", link)
    def tablet_sees():
        view(tb, "Answers from your Neuro agent"); body = tb.locator("main").inner_text()
        return {"sees_Q1": "ethanol" in body, "sees_Q2": "Danube" in body, "text": body[:500]}
    stage("tablet sees family's questions", tablet_sees)
    tc.storage_state(path=str(MG/"tablet.json"), indexed_db=True)
    def unpair_tablet():
        view(tb, "Pairing, linked devices"); tb.locator("#unpair").tap(); tb.wait_for_timeout(4000)
        view(ph, "Pairing, linked devices"); ph.locator("#refresh").tap(); ph.wait_for_timeout(2000)
        return {"tablet_dialogs": tb.dl[:], "tablet": tb.locator("body").inner_text()[:300], "phone_still": ph.locator("#pairhelp").inner_text()}
    stage("tablet forgets its pairing", unpair_tablet)
    pc.storage_state(path=str(MG/"pixel.json"), indexed_db=True)
    b.close()
OUT.write_text(json.dumps(res, indent=1))
