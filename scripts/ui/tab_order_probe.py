"""Tab-order probe (LIVING package S2a): on the real console and Pocket pages, with a research task running from the
offline fixtures of the browser tests, record every tab stop from the ask field to the first Cancel control, forward
(Tab) and backward (Shift+Tab), and from that Cancel back to the field; and whether each Cancel control on the page is
inside the visible part of the screen with the on-screen keyboard's height taken away. Chromium only; numbers only;
no page is changed.

Sizes: 1440x900 (no on-screen keyboard) and 320x568 with a keyboard of KEYBOARD_320 px, emulated as the browser tests
do (tests/e2e/test_pocket_composer_e2e.py KEYBOARD: a visual viewport of the remaining height on a touch device).

Usage: PYTHONPATH=src .venv/bin/python scripts/ui/tab_order_probe.py OUT.json
"""
from __future__ import annotations

import json
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "tests" / "e2e"), str(ROOT / "tests" / "inference")]

KEYBOARD_320 = 253          # an iPhone SE (1st generation) portrait keyboard with its suggestion bar, in CSS px
SIZES = [(1440, 900, 0), (320, 568, KEYBOARD_320)]
LIMIT = 400                 # tab stops walked before giving up in one direction

DESCRIBE = """() => { const e = document.activeElement; if (!e || e === document.body) return null;
  const r = e.getBoundingClientRect();
  const name = (e.getAttribute('aria-label') || e.textContent || e.value || e.getAttribute('placeholder') || '').trim().replace(/\\s+/g, ' ').slice(0, 60);
  return { tag: e.tagName.toLowerCase(), id: e.id || null, cls: (e.className && e.className.baseVal === undefined ? e.className : '').slice(0, 60) || null,
    name, inFoot: !!e.closest('.ask-foot'), top: Math.round(r.top), bottom: Math.round(r.bottom) }; }"""
CANCELS = """vvh => [...document.querySelectorAll('button, a, [role=button]')].filter(e => /^cancel/i.test((e.getAttribute('aria-label') || e.textContent || '').trim()))
  .map(e => { const r = e.getBoundingClientRect(); const s = getComputedStyle(e);
    const shown = r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && !e.closest('[hidden]');
    return { name: (e.getAttribute('aria-label') || e.textContent).trim().slice(0, 60), id: e.id || null, inFoot: !!e.closest('.ask-foot'),
      shown, top: Math.round(r.top), bottom: Math.round(r.bottom), onScreen: shown && r.top >= 0 && r.bottom <= vvh }; })"""


def is_cancel(stop):
    return bool(stop) and stop["name"].lower().startswith("cancel")


def walk(page, field, key):
    """Stops from the field in one direction until a Cancel control (or the field again, or LIMIT)."""
    page.locator(field).focus()
    stops = []
    for _ in range(LIMIT):
        page.keyboard.press(key)
        stop = page.evaluate(DESCRIBE)
        stops.append(stop)
        if is_cancel(stop) or (stop and stop["id"] == field.lstrip("#")):
            break
    reached = is_cancel(stops[-1]) if stops else False
    return {"reached_cancel": reached, "stops": len(stops) if reached else None, "walked": len(stops),
            "cancel": stops[-1] if reached else None, "path": stops}


def back(page, cancel, field, key):
    """From the Cancel control just reached (focus is still on it), back to the field in the other direction."""
    if not cancel:
        return None
    for n in range(1, LIMIT + 1):
        page.keyboard.press(key)
        stop = page.evaluate(DESCRIBE)
        if stop and stop["id"] == field.lstrip("#"):
            return n
    return None


def measure(page, field, height, keyboard):
    vvh = height - keyboard
    page.locator(field).focus()
    page.wait_for_timeout(300)
    cancels = page.evaluate(CANCELS, vvh)
    out = {"visible_height": vvh, "keyboard": keyboard, "keyboard_attr": page.evaluate(
        "document.documentElement.dataset.keyboard || null"), "cancels": cancels}
    out["forward"] = walk(page, field, "Tab")
    out["back_from_forward_cancel"] = back(page, out["forward"]["cancel"], field, "Shift+Tab")
    out["backward"] = walk(page, field, "Shift+Tab")
    out["back_from_backward_cancel"] = back(page, out["backward"]["cancel"], field, "Tab")
    return out


def page_for(browser, width, height, keyboard):
    from test_pocket_composer_e2e import KEYBOARD
    phone = keyboard > 0
    context = browser.new_context(viewport={"width": width, "height": height}, has_touch=phone, is_mobile=phone)
    page = context.new_page()
    if phone:
        page.add_init_script(KEYBOARD.format(w=width, vvh=height - keyboard))
    return context, page


def console_probe(browser, folder, width, height, keyboard):
    import nav
    import test_console_research as R
    from playwright.sync_api import expect
    R.paced = lambda per_page, pages: 20.0          # the okapi pages answer slowly: the task reads for about a minute
    research = R.Research(folder)
    context, page = page_for(browser, width, height, keyboard)
    try:
        page.goto(research.url)
        from test_console import landed
        landed(page)
        nav.go(page, "research")
        R.enable_web(page)
        R.ask(page, "Where does the okapi live?")
        expect(page.locator(".ask-foot .ask-action", has_text="Cancel")).to_be_visible(timeout=20_000)
        result = {"page": "console", "size": f"{width}x{height}", "destination": "research",
                  **measure(page, "#askObjective", height, keyboard)}
        nav.go(page, "presence")
        page.wait_for_timeout(300)
        result["on_presence"] = measure(page, "#askObjective", height, keyboard)
        return result
    finally:
        context.close()
        research.close()


def pocket_probe(browser, folder, width, height, keyboard):
    import nav
    from conftest import pair
    from playwright.sync_api import expect
    import test_pocket_research_e2e as P
    spark = P.Spark(folder, delay=20.0)
    context, page = page_for(browser, width, height, keyboard)
    try:
        page.goto(spark.url)
        pair(page)
        P.ask(page)
        spark.work(background=True)
        expect(page.locator("#researchmsg")).to_contain_text("Reading", timeout=30_000)   # the thread's line (LIVING S1)
        result = {"page": "pocket", "size": f"{width}x{height}", "destination": "research",
                  **measure(page, "#objective", height, keyboard)}
        nav.go(page, "presence")
        page.wait_for_timeout(300)
        result["on_presence"] = measure(page, "#objective", height, keyboard)
        return result
    finally:
        context.close()
        spark.close()


def main(argv=None) -> int:
    from playwright.sync_api import sync_playwright
    out = Path((argv or sys.argv[1:])[0])
    results = []
    with sync_playwright() as pw:
        from conftest import FAKE_MEDIA, launch_chromium
        browser = launch_chromium(pw.chromium, FAKE_MEDIA)     # as the browser tests launch it (tests/e2e/conftest.py)
        try:
            for probe in (console_probe, pocket_probe):
                for width, height, keyboard in SIZES:
                    with tempfile.TemporaryDirectory(prefix="nsf-tab-", dir="/tmp/claude-1000") as folder:
                        results.append(probe(browser, Path(folder), width, height, keyboard))
        finally:
            browser.close()
    out.write_text(json.dumps(results, indent=1))
    def reached(w):
        c = w["cancel"]
        return f"{c['name']}{' in the ask foot' if c['inFoot'] else ''}" if c else f"no Cancel in {w['walked']}"
    for r in results:
        for where in (r, r["on_presence"]):
            f, b = where["forward"], where["backward"]
            print(f"{r['page']:8} {r['size']:9} {'research' if where is r else 'presence':9} forward {f['stops']} "
                  f"({reached(f)}), backward {b['stops']} ({reached(b)}); back "
                  f"{where['back_from_forward_cancel']}/{where['back_from_backward_cancel']}; cancels "
                  + "; ".join(f"{c['name']} foot={c['inFoot']} shown={c['shown']} on-screen={c['onScreen']} "
                              f"{c['top']}-{c['bottom']}/{where['visible_height']}" for c in where["cancels"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
