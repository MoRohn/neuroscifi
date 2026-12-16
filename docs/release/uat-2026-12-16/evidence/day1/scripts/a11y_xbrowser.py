"""I3: the Day 1 path in WebKit or Firefox (Playwright 1.64.1 browsers in the official image, run-server in container
uat-day1-pw, --network host). ONE neutral question is sent per browser. Open (entity drawn and moving?), axe dark+light,
keyboard: tab cycle, type + Enter, answer shown, the hidden part of the answer scrolled by the keyboard, fold, full report,
menu (Ctrl+K), a page, back; Pocket unpaired and the setup page: axe + entity drawn. Screenshots dark.
Usage: a11y_xbrowser.py webkit|firefox ws://127.0.0.1:39555/ [nosend]  -> raw/a11y_xbrowser_<browser>[_nosend].json
nosend: skips the question and the answer-state steps (the question budget is three for the whole lane)."""
import sys, time, re
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from a11y_common import *
from playwright.sync_api import sync_playwright

BR, WS = sys.argv[1], sys.argv[2]
NOSEND = len(sys.argv) > 3 and sys.argv[3] == "nosend"
TAG = f"xbrowser_{BR}" + ("_nosend" if NOSEND else "")
Q = "What is the capital of France?"
out = SCR / f"x-{BR}"; out.mkdir(parents=True, exist_ok=True)
res = {"browser": BR, "errors": [], "console": [], "steps": []}
FOOT = "() => { const f = document.querySelector('.ask-composer .ask-foot-in'); return f && {top: Math.round(f.scrollTop), sh: f.scrollHeight, ch: f.clientHeight, tabIndex: f.tabIndex}; }"
ENTITY = """() => { const b = document.querySelector('button.pc-toggle'); const s = b && b.querySelector('svg'); const r = s && s.getBoundingClientRect();
  return {svg: !!s, w: r && Math.round(r.width), h: r && Math.round(r.height), paths: s ? s.querySelectorAll('path').length : 0,
    geom: s ? [...s.querySelectorAll('path')].map(p => p.getAttribute('d') || '').join('|').length + ':' + [...s.querySelectorAll('path')].map(p => (p.getAttribute('d') || '').slice(0, 30)).join('') : ''}; }"""


def g(fn):
    def w(*a, **k):
        if NOSEND and fn.__name__ in ("ask", "scroll_hidden_part", "fold_report"):
            return None
        try:
            return fn(*a, **k)
        except Exception as e:
            res["errors"].append(f"{fn.__name__}: {e}"[:400]); print("ERROR", fn.__name__, str(e)[:300], flush=True)
        finally:
            save(TAG, res)   # progressive: a later hang keeps what was measured
    return w


def step(pg, name, **extra):
    f = focus_info(pg); res["steps"].append({"step": name, "focus": f, **extra})
    print(name, "->", f.get("el"), repr(f.get("name")), extra, flush=True)
    return f


def entity_moves(pg):
    a = pg.evaluate(ENTITY); time.sleep(1.0); b = pg.evaluate(ENTITY)
    return {**{k: a[k] for k in ("svg", "w", "h", "paths")}, "moved_in_1s": a["geom"] != b["geom"]}


with sync_playwright() as p:
    bt = getattr(p, BR)
    b = bt.connect(WS)
    res["version"] = b.version
    ctx = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    pg = ctx.new_page()
    pg.on("console", lambda m: res["console"].append(f"{m.type}: {m.text}"[:240]) if m.type in ("error", "warning") else None)
    pg.on("pageerror", lambda e: res["errors"].append(f"pageerror: {e}"[:300]))

    @g
    def first():
        t0 = time.time(); pg.goto(URL); wait_field(pg); res["ready_s"] = round(time.time() - t0, 2); time.sleep(3)
        res["entity_first"] = entity_moves(pg)
        pg.screenshot(path=str(out / "first-dark.png"))
        res["axe_first"] = {}
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.6)
            res["axe_first"][s] = axe(pg); res["axe_first"][s]["theme"] = theme_probe(pg)
        pg.emulate_media(color_scheme="dark")
        res["aria_first"] = pg.locator("body").aria_snapshot()
    first()

    @g
    def tab_cycle():
        seq = []   # keyboard only: from the freshly loaded document
        for i in range(14):
            pg.keyboard.press("Tab"); time.sleep(0.15)
            f = focus_info(pg); seq.append((f.get("el"), (f.get("name") or "")[:28], f.get("focusVisible"), f.get("outline")))
        res["tab_cycle"] = seq
        print("tab cycle:", [s[1] or s[0] for s in seq], flush=True)
        pg.keyboard.press("Escape")
    tab_cycle()

    @g
    def ask():
        fld = pg.get_by_role("textbox", name=FIELD)
        for i in range(12):   # reach the field by Tab from where the cycle left focus
            if focus_info(pg).get("el", "").startswith("textarea"):
                break
            pg.keyboard.press("Tab"); time.sleep(0.12)
        if not focus_info(pg).get("el", "").startswith("textarea"):
            res["errors"].append("field not reached by Tab in 12 presses"); fld.focus()
        pg.keyboard.type(Q, delay=25); pg.keyboard.press("Enter"); t0 = time.time()
        time.sleep(0.4); step(pg, "after Enter", value=fld.input_value())
        done = None; live = []
        while time.time() - t0 < 150:
            st = pg.evaluate("() => ({reply: (document.querySelector('.ask-composer .ask-reply:not([hidden])')||{}).innerText || '', say: (document.querySelector('.ask-say')||{}).textContent || ''})")
            if not live or live[-1]["say"] != st["say"]:
                live.append({"t": round(time.time() - t0, 1), "say": st["say"][:160]})
            if st["reply"] and not re.search(r"(?i)queued|working|searching|reading", st["reply"] + st["say"]) and time.time() - t0 > 4:
                done = done or time.time()
                if time.time() - done > 3:
                    break
            time.sleep(0.5)
        res["answer_after_s"] = round((done or time.time()) - t0, 1); res["answer_reply"] = st["reply"]; res["say_log"] = live
        step(pg, "answer arrived")
        pg.screenshot(path=str(out / "answer-dark.png"))
        res["entity_answer"] = entity_moves(pg)
        res["axe_answer"] = {}
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.6); res["axe_answer"][s] = axe(pg)
        pg.emulate_media(color_scheme="dark")
        res["foot_before"] = pg.evaluate(FOOT)
    ask()

    @g
    def scroll_hidden_part():
        # keyboard: from the field Shift+Tab to the fold button, then arrows / PageDown; Firefox also puts scrollers in the tab order
        pg.get_by_role("textbox", name=FIELD).focus(); pg.keyboard.press("Shift+Tab"); time.sleep(0.3)
        f = step(pg, "Shift+Tab from field")
        keys = []
        for k in ("ArrowDown", "ArrowDown", "PageDown"):
            pg.keyboard.press(k); time.sleep(0.4); keys.append({"key": k, "foot": pg.evaluate(FOOT), "focus": focus_info(pg).get("name")})
        res["scroll_keys"] = keys
        pg.evaluate("() => { const f = document.querySelector('.ask-composer .ask-foot-in'); if (f) f.scrollTop = 0; }")
    scroll_hidden_part()

    @g
    def fold_report():
        pg.get_by_role("textbox", name=FIELD).focus()
        for i in range(6):
            pg.keyboard.press("Shift+Tab"); time.sleep(0.15)
            if re.search(r"(?i)sources and details", focus_info(pg).get("name") or ""):
                break
        pg.keyboard.press("Enter"); time.sleep(1)
        step(pg, "Enter on fold", expanded=pg.evaluate("() => document.querySelector('.ask-toggle')?.getAttribute('aria-expanded')"))
        pg.screenshot(path=str(out / "fold-dark.png"))
        for i in range(12):
            pg.keyboard.press("Tab"); time.sleep(0.15)
            if re.search(r"(?i)full report", focus_info(pg).get("name") or ""):
                break
        pg.keyboard.press("Enter"); time.sleep(2.5)
        step(pg, "Enter on Full report", hash=pg.evaluate("() => location.hash"))
        pg.screenshot(path=str(out / "report-dark.png"))
        res["axe_report_dark"] = axe(pg)
    fold_report()

    @g
    def menu_page_back():
        pg.keyboard.press("Control+k"); time.sleep(0.8)
        step(pg, "Ctrl+K", dialog=pg.evaluate("() => !!document.querySelector('dialog[open]')"))
        pg.screenshot(path=str(out / "menu-dark.png"))
        res["axe_menu_dark"] = axe(pg)
        for i in range(30):
            if re.search(r"^Overview", focus_info(pg).get("name") or ""):
                break
            pg.keyboard.press("Tab"); time.sleep(0.1)
        step(pg, "on Overview")
        pg.keyboard.press("Enter"); time.sleep(2)
        step(pg, "Enter -> page", hash=pg.evaluate("() => location.hash"))
        pg.screenshot(path=str(out / "page-overview-dark.png"))
        res["axe_page_dark"] = axe(pg)
        pg.keyboard.press("Control+k"); time.sleep(0.6); pg.keyboard.press("Escape"); time.sleep(0.5)
        step(pg, "Ctrl+K then Escape", dialog=pg.evaluate("() => !!document.querySelector('dialog[open]')"))
        pg.evaluate("() => { location.hash = '#presence'; }"); time.sleep(1.5)
        step(pg, "back to Presence (hash)", reply=pg.evaluate("() => (document.querySelector('.ask-composer .ask-reply:not([hidden])')||{}).innerText || null"))
    menu_page_back()

    @g
    def reflow320():
        pg.set_viewport_size({"width": 320, "height": 640}); time.sleep(1)
        res["reflow_320"] = reflow(pg); pg.screenshot(path=str(out / "answer-320-dark.png"))
        pg.set_viewport_size({"width": 1280, "height": 800})
    reflow320()
    ctx.close()

    @g
    def pocket_and_setup():
        c2 = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark", ignore_https_errors=True,
                           service_workers="block")   # with the CA untrusted and SW allowed, WebKit hangs and the Chromium shell crashes
        p2 = c2.new_page(); p2.on("pageerror", lambda e: res["errors"].append(f"pocket pageerror: {e}"[:300]))
        p2.set_default_timeout(25000); p2.goto(POCKET, wait_until="commit", timeout=25000); time.sleep(5)
        res["pocket_entity"] = entity_moves(p2); res["pocket_axe_dark"] = axe(p2)
        p2.screenshot(path=str(out / "pocket-dark.png"))
        c2.close()
    pocket_and_setup()

    @g
    def setup_page():
        c3 = b.new_context(viewport={"width": 390, "height": 844}, color_scheme="dark")
        p3 = c3.new_page(); p3.set_default_timeout(25000); p3.goto(SETUP, timeout=25000); time.sleep(3)
        res["setup_axe_dark"] = axe(p3); p3.screenshot(path=str(out / "setup-dark.png"), full_page=True)
        res["setup_text"] = p3.locator("body").inner_text()[:600]
        c3.close()
    setup_page()
    b.close()
save(TAG, res)
print("errors:", res["errors"]); print("console:", res["console"][:8])
