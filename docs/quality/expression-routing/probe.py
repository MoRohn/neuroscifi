"""Copy into tests/e2e/test_expression_probe.py in each disposable checkout.
Run with pytest -m live_services and a fresh PROOF directory. Local model and speech only.
"""
import json
import os
from pathlib import Path
import sqlite3

import pytest
from conftest import launch_chromium
from test_voice_e2e import Console, start_session
import nav

TRACE = """() => {
 const v = window.__nsfVoice.client;
 window.probe = {spoken:[], replies:[], frames:[], raw:[], start:performance.now()};
 const p = window.probe;
 v.addEventListener('spoken', e=>p.spoken.push({...e.detail, observed:performance.now()}));
 v.addEventListener('reply', e=>p.replies.push({...e.detail, observed:performance.now()}));
 const synth = v.t.speech.bind(v.t);
 v.t.speech = async (...args) => {
    const bytes = await synth(...args);
    p.raw.push(bytes.slice(0));
    return bytes;
 };
 const frame = t => {
    const s = window.__nsfPresence.living();
    p.frames.push([performance.now(),s.delivery,s.dims.growth,s.cost,s.failures,s.worn]);
    requestAnimationFrame(frame);
 };
 requestAnimationFrame(frame);
}"""


@pytest.mark.live_services
def test_expression(browser, tmp_path):
    folder = Path(os.environ["PROOF"]).resolve()
    folder.mkdir(exist_ok=True)
    console = Console(tmp_path, llm=True)
    b = launch_chromium(browser.browser_type, ["--autoplay-policy=no-user-gesture-required"])
    ctx = b.new_context(viewport={"width": 1100, "height": 800}, record_video_dir=str(folder),
                        record_video_size={"width": 1100, "height": 800})
    page = ctx.new_page()
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    try:
        page.goto(console.url)
        page.locator("#askObjective").fill("I finally finished my painting!")
        page.locator("#askBtn").click()
        page.locator(".ask-reply").wait_for(timeout=40000)
        page.wait_for_function("() => !document.querySelector('#askObjective').value", timeout=40000)
        page.wait_for_timeout(240)
        print("typed", page.locator(".ask-reply").first.inner_text(), page.evaluate("window.__nsfPresence.living().delivery"))
        page.screenshot(path=folder / "typed.png")
        nav.go(page, "voice")
        start_session(page, mic=False)
        page.evaluate(TRACE)
        for i, text in enumerate(("Speak more slowly.", "I live in Stonebay.", "Less animation.", "Keep the humor, but be more direct.",
                                  "I finally finished my painting!", "Speak faster.", "I live in Stonebay.", "More animation.",
                                  "I finally finished my painting!", "That reaction was too much.")):
            page.evaluate("text=>window.__nsfVoice.client.say(text)", text)
            page.wait_for_function("n=>probe.replies.length>n", arg=i, timeout=45000)
            page.wait_for_function("n=>window.__nsfVoice.client.metrics.replies[n]?.first_audio", arg=i, timeout=20000)
            page.wait_for_timeout(430)
            if i in (4, 8):
                page.screenshot(path=folder / f"reply{i}.png")
            page.wait_for_function("()=>!window.__nsfVoice.client.speaking", timeout=60000)
            print(text, page.evaluate("probe.replies.at(-1).text.slice(0,120)"), flush=True)
        page.evaluate("window.__nsfVoice.client.setMuted(true)")
        page.evaluate("window.__nsfVoice.client.say('Thanks!')")
        page.wait_for_function("()=>probe.replies.length===11", timeout=30000)
        page.wait_for_timeout(400)
        data = page.evaluate("()=>({...probe,raw:probe.raw.length,metrics:window.__nsfVoice.client.metrics.replies})")
        data["errors"] = errors
        with sqlite3.connect(console.path) as db:
            data["turns"] = db.execute("select said,reply,situation,json_extract(detail,'$.delivery') from dialogue_turns order by at").fetchall()
            data["tasks"] = db.execute("select count(*) from web_tasks").fetchone()[0]
        (folder / "run.json").write_text(json.dumps(data))
        for i in range(data["raw"]):
            (folder / f"{i}.wav").write_bytes(bytes(page.evaluate("i=>Array.from(new Uint8Array(probe.raw[i]))", i)))
        assert not errors and not data["tasks"] and not data["metrics"][-1].get("first_audio")
    finally:
        ctx.close()
        b.close()
        console.close()
