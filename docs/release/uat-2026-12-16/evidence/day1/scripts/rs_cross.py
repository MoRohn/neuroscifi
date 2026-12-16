"""rs sub-lane, L2/D1: one individual across console and Pocket (phone = full Chromium, Pixel 7 descriptor, state from mg/pixel.json,
vault unlocked by typing its passphrase; ignore_https_errors stands for the installed CA). Taps and typing only. Both surfaces'
entity words are sampled every 0.5 s while each message runs; screenshots of both at the same moment while work runs."""
import json, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
D = Path("/tmp/claude-1000/uat/day1"); URL = (D/"h/ind.console.url").read_text().strip(); MG = D/"mg"
OUT = Path(sys.argv[1]); SH = OUT.parent; res = {"steps": []}; PASS = "uat-day1-vault-pass"
STEPS = [("phone", "I'm making leek soup tonight."), ("phone", "How long is the River Thames?"),
         ("console", "What did I ask on my phone?"), ("console", "My favourite colour is teal."),
         ("phone", "What is my favourite colour?")]
import os
STEPS = json.loads(os.environ["STEPS"]) if os.environ.get("STEPS") else STEPS
lab = lambda x: (x.locator("button:has-text('Show details')").first.inner_text(timeout=800) if x.locator("button:has-text('Show details')").count() else "").replace("\n", " / ")
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    con = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark").new_page()
    con.goto(URL); con.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    pc = b.new_context(**{k: v for k, v in p.devices["Pixel 7"].items() if k != "default_browser_type"}, ignore_https_errors=True,
                       color_scheme="dark", storage_state=str(MG/"pixel.json")); ph = pc.new_page(); ph.on("dialog", lambda x: x.accept())
    def view(pg, words):
        pg.locator("#menuBtn").tap(); pg.wait_for_timeout(400); pg.locator("#menu").get_by_text(words).first.tap(); pg.wait_for_timeout(800)
    ph.goto("https://127.0.0.1:28443/"); ph.wait_for_timeout(2000)
    view(ph, "What this device keeps"); ph.get_by_text("Keep episodes on this device").tap(); ph.locator("#pass").tap()
    ph.keyboard.type(PASS, delay=10); ph.locator("#unlock").tap(); ph.wait_for_timeout(3500)
    res["unlock"] = ph.locator("#pairhelp").inner_text()[:200]
    view(ph, "Ask, and see what your Neuro agent is doing")
    for i, (where, text) in enumerate(STEPS):
        pg = ph if where == "phone" else con
        f = pg.locator("#objective") if where == "phone" else pg.get_by_role("textbox", name=re.compile("Question|Ask"))
        f.click(); pg.keyboard.type(text, delay=25); pg.keyboard.press("Enter")
        seen, t0, shot, quiet = [], time.time(), False, 0
        before = pg.locator("main").inner_text()
        while time.time() - t0 < 150:
            a, c = lab(ph), lab(con)
            if not seen or seen[-1][1:] != [a, c]:
                seen.append([round(time.time() - t0, 1), a, c])
            if not shot and re.search("Search|Read|Reason|Look", a + c, re.I):
                ph.screenshot(path=str(SH/f"cross{i}-phone.png")); con.screenshot(path=str(SH/f"cross{i}-console.png")); shot = True
            busy = re.search("Search|Read|Reason|Look|Work|Think|Writ|Send|Listen", a + c, re.I) or "Working" in pg.locator("main").inner_text()[-400:]
            quiet = quiet + 1 if not busy and time.time() - t0 > 6 else 0
            if quiet >= 8:
                break
            time.sleep(0.5)
        ph.screenshot(path=str(SH/f"cross{i}-phone-end.png")); con.screenshot(path=str(SH/f"cross{i}-console-end.png"))
        res["steps"].append({"where": where, "said": text, "s": round(time.time() - t0, 1), "labels": seen[:30],
                             "phone_main": ph.locator("main").inner_text()[-700:], "console_main": con.locator("main").inner_text()[-700:]})
        OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
    pc.storage_state(path=str(MG/"pixel.json"), indexed_db=True)
    b.close()
OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False))
