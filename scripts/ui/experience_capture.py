"""Run from the checkout with PYTHONPATH=src. All records and the console are disposable."""
from contextlib import closing
from pathlib import Path
import sys
import tempfile
import time

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests/e2e"))
from test_bubble_e2e import F, Uat, console_ask, finish, replied, unfold, CONSOLE  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.webcortex import knowledge  # noqa: E402
from readme_screenshots import leak_check  # noqa: E402


def capture(out):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        u = Uat(Path(folder))
        browser = pw.chromium.launch()
        try:
            ctx = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
            page = ctx.new_page()
            page.goto(u.url)
            page.locator("#askObjective").wait_for()

            def shot(name):
                page.wait_for_timeout(450)
                leak_check(page, name)
                page.screenshot(path=out / (name + ".png"))

            for w, h in [(390, 844), (1440, 900)]:
                page.set_viewport_size({"width": w, "height": h})
                shot("rest" + str(w))
            page.locator(".shell-menu-btn").click()
            shot("menu")
            page.keyboard.press("Escape")
            question = "How long is the Varnel River?"
            console_ask(page, question)
            shot("queued")
            finish(u.path, question, F.brief())
            replied(page, CONSOLE)
            shot("reply")
            unfold(page, CONSOLE)
            shot("evidence")
            page.set_viewport_size({"width": 390, "height": 844})
            page.emulate_media(color_scheme="dark")
            shot("phone")
            page.get_by_text("Full report", exact=True).first.click()
            page.locator("#report .question").wait_for()
            shot("reportphone")
            page.set_viewport_size({"width": 1440, "height": 900})
            shot("report")
        finally:
            browser.close()
            u.close()


def decision(out):
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        u = Uat(Path(folder))
        with closing(store.connect(u.path)) as db:
            knowledge.assert_fact(db, "Launch deadline is 2026-12-18.", time.time(), project="atlas")
        browser = pw.chromium.launch()
        try:
            ctx = browser.new_context(viewport={"width": 1280, "height": 820}, record_video_dir=folder,
                                      record_video_size={"width": 1280, "height": 820})
            page = ctx.new_page()
            page.goto(u.url)
            page.locator("#askObjective").wait_for()
            page.wait_for_timeout(800)
            page.locator("#askObjective").press_sequentially("We moved it to Monday.", delay=70)
            page.locator("#askBtn").click()
            page.get_by_label("Monday, Dec 21, 2026").check()
            page.wait_for_timeout(1000)
            page.get_by_text("Review change", exact=True).click()

            def shot(name):
                page.wait_for_timeout(1000)
                leak_check(page, name)
                page.screenshot(path=out / (name + ".png"))

            shot("proposal")
            page.get_by_text("View original source", exact=True).click()
            shot("original")
            page.get_by_text("View original source", exact=True).click()
            page.route("**/api/web/deadline", lambda r: r.fulfill(status=503, json={"error": "offline"}), times=1)
            page.get_by_text("Update deadline").click()
            expect(page.locator(".deadline [role=alert]")).to_contain_text("try again")
            shot("retry")
            page.wait_for_timeout(900)
            page.get_by_text("Update deadline").click()
            expect(page.locator(".deadline")).to_contain_text("now uses Monday")
            shot("verified")
            page.get_by_text("Original comparison").click()
            page.wait_for_timeout(1600)
            ctx.close()
            page.video.save_as(out / "decision.webm")
        finally:
            browser.close()
            u.close()



def inspect_layout(out):
    """Run with npm ci and Playwright Chromium installed. Never publish raw traces (local auth)."""
    from conftest import AXE, launch_chromium
    from test_pocket_composer_e2e import KEYBOARD

    out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder, sync_playwright() as pw:
        u = Uat(Path(folder))
        browser = launch_chromium(pw.chromium, [])
        try:
            page = browser.new_page(reduced_motion="reduce", bypass_csp=True)
            page.goto(u.url)
            page.locator("#askObjective").wait_for()
            page.add_script_tag(path=str(AXE))

            def audit(name):
                snapshot = page.locator("body").aria_snapshot()
                assert "Ask anything" in snapshot and "Send" in snapshot
                issues = page.evaluate("""async () => (await axe.run()).violations
                    .filter(x => ['serious', 'critical'].includes(x.impact))
                    .map(x => [x.id, x.nodes.map(n => n.target)])""")
                print(name, "axe", issues, flush=True)

            def shot(name):
                page.wait_for_timeout(300)
                leak_check(page, name)
                page.screenshot(path=out / (name + ".png"))

            for width in (320, 390, 479, 480, 481, 599, 600, 601, 819, 820, 821, 959, 960,
                          961, 1199, 1200, 1201, 1280, 1365, 1366, 1367, 1440):
                height = {320: 568, 390: 844, 820: 1180, 1280: 720}.get(width, 900)
                page.set_viewport_size({"width": width, "height": height})
                page.wait_for_timeout(150)
                assert page.locator(".nsf-presence:visible").count() == 1
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                if width in (320, 820, 1280):
                    shot("rest" + str(width))
            audit("light")
            page.emulate_media(reduced_motion="no-preference")
            session = page.context.new_cdp_session(page)
            events = []
            session.on("Tracing.dataCollected", lambda data: events.extend(data["value"]))
            session.send("Tracing.start", {"categories": "devtools.timeline,blink.user_timing"})
            for delay in (80, 35, 220):
                page.locator(".shell-menu-btn").click()
                page.wait_for_timeout(delay)
                page.keyboard.press("Escape")
                page.wait_for_timeout(270)
            session.send("Tracing.end")
            page.wait_for_timeout(500)
            layouts = [e["dur"] for e in events if e["name"] == "Layout" and "dur" in e]
            print("Layout events", len(layouts), "max ms", max(layouts, default=0) / 1000)
            page.emulate_media(color_scheme="dark", reduced_motion="reduce")
            question = "What is known about the Varnel River?"
            console_ask(page, question)
            finish(u.path, question, F.severe())
            replied(page, CONSOLE)
            shot("dispute")
            unfold(page, CONSOLE)
            shot("disputedetail")
            audit("conflict")
            page = browser.new_page(viewport={"width": 320, "height": 568}, has_touch=True,
                                    is_mobile=True, reduced_motion="reduce", color_scheme="dark")
            page.add_init_script(KEYBOARD.format(w=320, vvh=310))
            page.goto(u.url)
            page.locator("#askObjective").fill("Compare the two estimates for the river.")
            shot("keyboard")
        finally:
            browser.close()
            u.close()


if __name__ == "__main__":
    run = decision if "--decision" in sys.argv else inspect_layout if "--inspect" in sys.argv else capture
    run(Path(sys.argv[1]))
