"""mg lane, Pocket pairing by the real flow. Console (1280x800): Menu > Add a phone; the two QR codes are screenshot and
decoded with zbarimg (SIMULATED phone camera). Phone = Chromium with the Pixel 7 descriptor; tablet = Chromium with the
iPad Pro 11 viewport/UA/touch (engine is NOT WebKit). ignore_https_errors=True stands for "the CA was installed".
The tablet joins the phone's family through Pocket's own "Link my phone or tablet". Browser only; taps and typing."""
import json, re, subprocess, sys
from pathlib import Path
from playwright.sync_api import sync_playwright
D = Path("/tmp/claude-1000/uat/day1"); URL = (D/"h/ind.console.url").read_text().strip(); MG = D/"mg"
OUT = Path(sys.argv[1]); res = {}
def zbar(png):
    r = subprocess.run(["zbarimg", "-q", "--raw", str(png)], capture_output=True, text=True); return r.stdout.strip()
def mobile(p, b, name):
    d = dict(p.devices[name]); d.pop("default_browser_type", None)
    return b.new_context(**d, ignore_https_errors=True, color_scheme="dark")
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")  # full Chromium: headless-shell kills the renderer on SpeechRecognition.available() (tests/e2e/conftest.py:297)
    con = b.new_context(viewport={"width":1280,"height":800}, color_scheme="dark").new_page()
    con.goto(URL); con.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    con.get_by_role("button", name=re.compile("^Menu")).first.click(); con.locator("#menu").get_by_text("Add a phone", exact=True).first.click()
    con.locator("#qrPair svg, #qrPair img, #qrPair canvas").first.wait_for(timeout=20000); con.wait_for_timeout(1000)
    con.screenshot(path=str(MG/"addphone.png"), full_page=True)
    con.locator("#qrSetup").screenshot(path=str(MG/"qr1.png")); con.locator("#qrPair").screenshot(path=str(MG/"qr2.png"))
    q1, q2 = zbar(MG/"qr1.png"), zbar(MG/"qr2.png")
    res["console_addphone_text"] = con.locator("#phones").inner_text()[:1500]
    res["qr1"], res["qr2_redacted"] = q1, re.sub(r"pair=.*", "pair=<redacted>", q2)
    print("qr", q1, res["qr2_redacted"], flush=True)
    # phone: code 1 then code 2
    pc = mobile(p, b, "Pixel 7"); ph = pc.new_page(); dlg = []
    ph.on("dialog", lambda d: (dlg.append(d.message), d.accept()))
    ph.goto(q1); ph.wait_for_timeout(1500); res["setup_page_text"] = ph.locator("body").inner_text()[:1500]
    ph.screenshot(path=str(MG/"pixel-setup.png"), full_page=True)
    res["setup_links"] = [(a.inner_text()[:40], a.get_attribute("href")) for a in ph.locator("a").all()][:10]
    ph.goto(q2); ph.wait_for_timeout(2500); ph.screenshot(path=str(MG/"pixel-invited.png"))
    res["pixel_invited_text"] = ph.locator("body").inner_text()[:800]
    btn = ph.locator("#pairform button").first; btn.tap(); ph.wait_for_timeout(3000)
    res["pixel_after_pair"] = ph.locator("#spark").inner_text()[:600]; ph.screenshot(path=str(MG/"pixel-paired.png"))
    con.wait_for_timeout(3000); res["console_after_pair"] = con.locator("#phones").inner_text()[:500]
    # does the pairing survive a reload (closing and opening Pocket)?
    ph.reload(); ph.wait_for_timeout(3000); res["pixel_after_reload"] = ph.locator("#spark").inner_text()[:500]
    res["pixel_paired_visible_after_reload"] = ph.locator("#paired").is_visible()
    pc.storage_state(path=str(MG/"pixel.json"), indexed_db=True)
    res["dialogs"] = dlg
    b.close()
OUT.write_text(json.dumps(res, indent=1))
