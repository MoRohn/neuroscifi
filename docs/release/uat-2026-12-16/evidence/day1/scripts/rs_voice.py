"""rs sub-lane, voice on the console with SIMULATED audio: Chromium's fake capture device plays WAV (owner's TTS saying
"What time is it in Tokyo?", padded with silence, looped by Chromium). The person presses the microphone button; the page is
sampled every 0.5 s (entity words, main text tail) for 60 s. Usage: rs_voice.py OUT.json WAV"""
import json, os, re, sys, time
from pathlib import Path
from playwright.sync_api import sync_playwright
D = Path("/tmp/claude-1000/uat/day1"); URL = (D/"h/ind.console.url").read_text().strip()
OUT, WAV = Path(sys.argv[1]), sys.argv[2]; res = {"seen": [], "errors": []}
with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium", args=["--use-fake-device-for-media-stream", "--use-fake-ui-for-media-stream",
                                                     f"--use-file-for-fake-audio-capture={WAV}", "--autoplay-policy=no-user-gesture-required"])
    ctx = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark", permissions=["microphone"])
    pg = ctx.new_page(); pg.on("console", lambda m: m.type == "error" and res["errors"].append(m.text[:200]))
    pg.on("pageerror", lambda e: res["errors"].append(str(e)[:200]))
    pg.goto(URL); pg.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
    btns = pg.locator("button.nsfv-talk")   # the microphone icon in the ask box; its accessible name is "Talk"
    res["buttons"] = [btns.nth(i).get_attribute("aria-label") or btns.nth(i).inner_text() for i in range(btns.count())]
    btns.first.click(); t0 = time.time(); shot = 0
    while time.time() - t0 < 75:
        try:
            a = pg.locator(".pc-vh").first.text_content(timeout=500).replace(". Show details", "")
        except Exception:
            a = None
        txt = pg.locator("main").inner_text(timeout=1000); i = txt.find("Microphone"); txt = re.sub(r"Mode / Voice and text.*?Type instead", "[settings]", txt[max(0, i - 400):].replace("\n", " / "), flags=re.S)[:1500]
        if not res["seen"] or res["seen"][-1][1:] != [a, txt]:
            res["seen"].append([round(time.time() - t0, 1), a, txt])
            if shot < 3 and len(res["seen"]) in (3, 8, 15):
                pg.screenshot(path=str(OUT.with_suffix(f".{shot}.png"))); shot += 1
        if os.environ.get("SESSION") == "1" and "started" not in res and time.time() - t0 > 3:
            # a person who sees the Voice view and "Microphone off" presses "Start voice session"
            sb = pg.get_by_role("button", name="Start voice session")
            res["started"] = round(time.time() - t0, 1) if sb.count() and sb.first.is_enabled() else "no button"
            if sb.count() and sb.first.is_enabled():
                sb.first.click()
        if os.environ.get("SESSION") == "1" and "mic_on" not in res and time.time() - t0 > 6:
            mb = pg.get_by_role("button", name="Turn microphone on")
            res["mic_on"] = round(time.time() - t0, 1) if mb.count() and mb.first.is_enabled() else "no button"
            if mb.count() and mb.first.is_enabled():
                mb.first.click()
        if res.get("mic_on") and "allow" not in res and time.time() - t0 > 8:
            ab = pg.get_by_role("button", name="Allow microphone")   # the first-capture notice; a person reads it and allows
            res["allow"] = round(time.time() - t0, 1) if ab.count() and ab.first.is_visible() else "no button"
            if ab.count() and ab.first.is_visible():
                ab.first.click()
        time.sleep(0.5)
    pg.screenshot(path=str(OUT.with_suffix(".end.png")))
    res["end"] = pg.locator("main").inner_text()[-900:]
    OUT.write_text(json.dumps(res, indent=1, ensure_ascii=False)); b.close()
