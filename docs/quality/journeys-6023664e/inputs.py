"""Run in an isolated checkout with Chromium. Local HTTP and a scripted conversation model."""

from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
import json
import sys
import time

from playwright.sync_api import sync_playwright, expect
from neuroscifi.instance import store

sys.path[:0] = ["tests/e2e", "tests"]
import nav
from test_console_artifacts_e2e import png_bytes
from test_console_composer_e2e import ALLOWED, COUNT_CAPTURES
from test_talk import TalkModel, console, ask, said, GREETING, REPLIES

out = {}
with TemporaryDirectory() as tmp, sync_playwright() as pw:
    model = TalkModel(tmp)
    u = console(tmp, model)
    b = pw.chromium.launch(
        channel="chromium",
        args=[
            "--use-fake-device-for-media-stream",
            "--autoplay-policy=no-user-gesture-required",
        ],
    )
    try:
        with closing(u.db()) as db:
            store.set_config(
                db,
                {"console_artifact_upload": True, "artifact_max_bytes": 1048576},
                time.time(),
            )
        p = b.new_page(viewport={"width": 390, "height": 844})
        p.set_default_timeout(8000)
        p.context.grant_permissions([])
        p.add_init_script(
            """const gum=MediaDevices.prototype.getUserMedia; MediaDevices.prototype.getUserMedia=async function(c){try{return await gum.call(this,c)}catch(e){window.deniedName=e.name;throw e}}"""
        )
        p.add_init_script(f"({COUNT_CAPTURES})()")
        p.goto(u.url)
        p.locator("#askObjective").wait_for()
        ask(p, GREETING)
        said(p, GREETING, REPLIES[GREETING])
        nav.go(p, "artifacts")
        pick = p.locator("#uploadFile")
        status = p.locator("#uploadStatus")
        samples = [
            ("broken.png", png_bytes()[:22]),
            ("unknown.xyz", b"\0\1\2\3" * 20),
            ("over.bin", b"x" * 1048577),
            ("interrupted.csv", b"a,b\n0,9\n"),
            ("valid.csv", b"day,qty\nMon,20\nTue,57\n"),
            ("gradient.png", png_bytes()),
        ]
        for name, content in samples:
            if name == "interrupted.csv":
                p.route(
                    "**/api/artifacts/uploads/*/chunk?offset=0",
                    lambda r: r.fulfill(
                        status=400, json={"error": "chunk interrupted"}
                    ),
                    times=1,
                )
            pick.set_input_files(
                {
                    "name": name,
                    "buffer": content,
                    "mimeType": "application/octet-stream",
                }
            )
            p.wait_for_timeout(1200)
            with closing(u.db()) as db:
                out[name] = dict(
                    status=status.inner_text(),
                    kept=db.execute("select count(*) from artifacts").fetchone()[0],
                    can_retry=p.locator("#uploadPick").is_enabled(),
                )
        nav.go(p, "presence")
        p.locator("#askObjective").wait_for()
        p.locator("#askForm button.nsfv-talk").click()
        p.get_by_role("button", name="Type instead").click()
        p.evaluate(ALLOWED)
        talk = p.locator("#askForm button.nsfv-talk")
        talk.click()
        p.wait_for_timeout(1800)
        out["denied"] = p.evaluate("""() => ({captures: window.__captures,
          error:window.deniedName, permission: null, active:!!window.__nsfVoice.client.stream, text: document.body.innerText.slice(0,1400)})""")
        out["denied"]["permission"] = p.evaluate(
            "async()=> (await navigator.permissions.query({name:'microphone'})).state"
        )
        out["denied"]["tree"] = p.locator("main").aria_snapshot()[-780:]
        p.close()
        b.close()
        b = pw.chromium.launch(
            channel="chromium",
            args=[
                "--use-fake-device-for-media-stream",
                "--use-fake-ui-for-media-stream",
                "--autoplay-policy=no-user-gesture-required",
            ],
        )
        p = b.new_page(viewport={"width": 390, "height": 844})
        p.goto(u.url)
        p.locator("#askForm button.nsfv-talk").click()
        p.get_by_role("button", name="Type instead").click()
        p.evaluate(ALLOWED)
        out["switch"] = p.evaluate("""async () => {
            const c=window.__nsfVoice.client;
            try {await c.micOnNow();}catch(e){return {startError:e.name,message:e.message,stack:e.stack}}
            const old=c.stream.getAudioTracks()[0];
            let err;
            try {await c.setInput("disconnected-input");}catch(e){err=e.name;}
            const lost={err, active:c.micOn, prior:old.readyState,stream:!!c.stream};
            await c.setInput("");
            if(!c.micOn) try{ await c.micOnNow(); }catch(e){return {lost, restartError:e.name,message:e.message,stack:e.stack}}
            const activeAgain=c.stream?.getAudioTracks()[0].readyState;
            await c.micOff();
            return {lost,activeAgain,stopped:!c.stream};
        }""")
        if p.get_by_role("button", name="Type instead").is_visible():
            p.get_by_role("button", name="Type instead").click()
        ask(p, "Thanks, that helps")
        expect(p.locator(".ask-reply")).to_contain_text("Glad it helps.")
        with closing(u.db()) as db:
            out["turns"] = db.execute(
                "select said,reply from dialogue_turns order by at"
            ).fetchall()
            out["tasks"] = db.execute("select count(*) from web_tasks").fetchone()[0]
    finally:
        Path(sys.argv[1]).write_text(json.dumps(out, indent=2))
        b.close()
        u.close()
        model.close()
