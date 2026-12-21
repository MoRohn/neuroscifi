"""Run with the root of a disposable checkout as cwd and a fresh output folder as argv[1]."""

import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import time
from contextlib import closing
import sqlite3

from playwright.sync_api import sync_playwright, expect
from neuroscifi.webcortex import knowledge

sys.path[:0] = ["tests/e2e", "tests"]
from test_talk import TalkModel, console, ask, said, GREETING, REPLIES
from test_presence import stats, voice, body_d, Spark, RECORD

folder = Path(sys.argv[1])
folder.mkdir(exist_ok=True)
results = {}


def read(u, sql):
    with closing(
        sqlite3.connect(u.path.resolve().as_uri() + "?mode=ro", uri=True)
    ) as db:
        return db.execute(sql).fetchall()


def shot(page, label):
    page.wait_for_timeout(350)
    page.screenshot(path=folder / (label + ".png"))
    box = page.locator("body")
    state = page.evaluate("""() => {
      const root=document.querySelector('.nsf-presence'), focus=document.activeElement;
      return {width:innerWidth, scroll:document.documentElement.scrollWidth,view:document.documentElement.dataset.view,
        focus:focus.id||focus.tagName, intent:root?.dataset.activity, concept:root?.dataset.concept,
        live:[...document.querySelectorAll('[role=status],[role=alert],[aria-live]')].filter(
        n=>n.getClientRects().length && n.textContent.trim()).map(n=>[n.id||n.className,n.textContent.trim().slice(0,155)]),
        controls:[...document.querySelectorAll('button,input,textarea')].filter(n=>n.getClientRects().length)
        .map(n=>n.getAttribute('aria-label')||n.innerText||n.id).slice(0,23)}
    }""")
    state["text"] = " ".join(box.inner_text().split())[:620]
    results[label] = state
    (folder / (label + ".txt")).write_text(box.aria_snapshot()[:3800])
    save()


def save():
    (folder / "browser.json").write_text(
        json.dumps(results, indent=2, ensure_ascii=False)
    )


def fresh(browser, w=390, h=844):
    pg = browser.new_page(viewport={"width": w, "height": h}, reduced_motion="reduce")
    pg.set_default_timeout(8000)
    return pg


def deadline(browser, u, mode="retry"):
    with closing(u.db()) as db:
        knowledge.assert_fact(
            db, "Launch deadline is 2026-12-18.", time.time(), project="atlas"
        )
    pg = fresh(browser)
    pg.goto(u.url)
    pg.locator("#askObjective").wait_for()
    if mode == "retry":
        shot(pg, "idle")
    pg.locator("#askObjective").fill("We moved it to Monday.")
    pg.locator("#askObjective").press("Enter")
    pg.get_by_label("Monday, Dec 21, 2026").check()
    pg.get_by_text("Review change", exact=True).press("Enter")
    if mode == "retry":
        shot(pg, "review")
    posts = []

    def lose_ack(r):
        res = r.fetch()
        posts.append(res.status)
        r.fulfill(status=503, json={"error": "reply interrupted"})

    if mode != "save":
        pg.route("**/api/web/deadline", lose_ack, times=1)
    btn = pg.get_by_text("Update deadline", exact=True)
    btn.click()
    if mode == "save":
        pg.wait_for_timeout(5000)
        shot(pg, "saved")
        pg.close()
        return
    expect(pg.locator(".deadline [role=alert]")).to_contain_text("try again")
    sql = "select id,version,statement,status,superseded_by from web_knowledge order by id"
    if mode == "keep":
        pg.get_by_text("Keep Friday").click()
        pg.wait_for_timeout(5000)
        shot(pg, "keep")
        results["after_keep"] = read(u, sql)
        pg.close()
        return
    results["committed_before_retry"] = read(u, sql)
    shot(pg, "lost-ack")
    with pg.expect_response("**/api/web/deadline") as resp:
        btn.click()
    posts.append(resp.value.status)
    results["http"] = posts
    results["after_retry"] = read(u, sql)
    shot(pg, "retry")
    pg.get_by_text("Refresh deadline", exact=True).click()
    pg.wait_for_timeout(5000)
    shot(pg, "refresh")
    pg.close()


def keep(browser, u):
    deadline(browser, u, "keep")


def save_control(browser, u):
    deadline(browser, u, "save")


def render(browser, u):
    pg = fresh(browser, 1280, 800)
    failed = []

    def missing(r):
        failed.append("renderer.mjs")
        r.abort()

    pg.route("**/renderer.mjs*", missing, times=1)
    pg.goto(u.url)
    pg.wait_for_timeout(2200)
    results["dropped_module"] = failed
    results["composer_visible"] = pg.locator("#askObjective").is_visible()
    shot(pg, "missing-renderer")
    pg.reload()
    pg.wait_for_timeout(1300)
    shot(pg, "reload")
    pg.goto(u.url)
    pg.wait_for_timeout(2100)
    shot(pg, "reopen")
    pg.close()


def conversation(browser, u, model):
    pg = fresh(browser, 1280, 800)
    pg.goto(u.url)
    pg.locator("#askObjective").wait_for()
    pg.wait_for_timeout(800)
    pg.evaluate(RECORD)
    for label, capturing, speaking in [
        ("listening", True, False),
        ("speaking", False, True),
        ("still", False, False),
    ]:
        voice(
            pg,
            mic_capturing=capturing,
            speaking=speaking,
            output_muted=False,
            mode="voice_text",
            level=0.5,
        )
        pg.wait_for_timeout(700)
        frames, path = stats(pg)["frames"], body_d(pg)
        shot(pg, label)
        results[label].update(
            frame_delta=stats(pg)["frames"] - frames, shape_changed=path != body_d(pg)
        )
    pg.wait_for_timeout(4500)
    shot(pg, "settled")
    results["transitions"] = pg.evaluate("window.__seq")
    ask(pg, GREETING)
    said(pg, GREETING, REPLIES[GREETING])
    pg.wait_for_timeout(4500)
    shot(pg, "conversation")
    model.close()
    ask(pg, "Thanks, that helps")
    pg.wait_for_timeout(3500)
    shot(pg, "provider-down")
    results["down_db"] = read(u, "select said,reply from dialogue_turns order by at")
    with TemporaryDirectory() as tmp:
        next_model = TalkModel(tmp)
        try:
            next_model.use(u.path)
            ask(pg, "Thanks, that helps")
            pg.wait_for_timeout(2200)
            shot(pg, "provider-back")
            results["up_db"] = read(
                u, "select said,reply from dialogue_turns order by at"
            )
        finally:
            next_model.close()
    pg.close()


def background(browser, folder):
    s = Spark(folder, delay=1)
    try:
        pg = fresh(browser)
        pg.goto(s.url)
        pg.locator("#askObjective").wait_for()
        pg.evaluate(RECORD)
        from test_presence import QUESTION

        ask(pg, QUESTION)
        expect(
            pg.locator("#askForm").get_by_role("button", name="Cancel", exact=True)
        ).to_be_visible(timeout=10000)
        shot(pg, "running")
        pg.close()
        until = time.monotonic() + 80
        rows = []
        while time.monotonic() < until:
            current = read(s, "select status from web_tasks order by rowid")
            if current and (not rows or rows[-1] != current[0][0]):
                rows.append(current[0][0])
            if rows and rows[-1] in ("completed", "partial", "failed", "cancelled"):
                break
            time.sleep(0.15)
        results["background_states"] = rows
        results["background_result"] = read(
            s, "select objective,status,length(result) from web_tasks"
        )
        pg = fresh(browser)
        pg.goto(s.url)
        pg.wait_for_timeout(2100)
        shot(pg, "return")
        pg.close()
    finally:
        s.close()


with sync_playwright() as pw:
    b = pw.chromium.launch()
    results["version"] = b.version
    for case in (deadline, keep, save_control, render, conversation, background):
        with TemporaryDirectory() as tmp:
            u = model = None
            try:
                if case == background:
                    case(b, tmp)
                else:
                    model = TalkModel(tmp)
                    u = console(tmp, model)
                    if case == conversation:
                        case(b, u, model)
                    else:
                        case(b, u)
            except Exception as e:
                results[case.__name__ + "_error"] = str(e)[:280]
                print(case.__name__, str(e)[:250])
            finally:
                if u:
                    u.close()
                if model:
                    model.close()
                save()
    b.close()
