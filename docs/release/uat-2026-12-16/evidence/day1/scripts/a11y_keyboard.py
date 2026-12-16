"""I1 keyboard path + answer state, keyboard only (no mouse), real Chromium 1280x800 dark. ONE neutral question is sent.
Skip link -> tab cycle -> type + Enter -> live regions polled until the answer -> answer state: axe dark/light, geometry of
the answer under the entity vs the ask pill, every viewport -> fold (details) -> full report -> menu (trap test) -> a page
-> back -> microphone button focused (not pressed) -> entity panel -> Escape.
Usage: a11y_keyboard.py   (writes raw/a11y_keyboard.json; focus crops in /tmp/claude-1000/uat/day1/a11y/kb)"""
import sys, time, re
sys.path.insert(0, str(__import__("pathlib").Path(__file__).parent))
from a11y_common import *
from playwright.sync_api import sync_playwright

Q = "What is the capital of France?"
kb = SCR / "kb"; kb.mkdir(parents=True, exist_ok=True)
res = {"steps": [], "live": [], "errors": []}
n = [0]


def crop(pg, tag):
    f = focus_info(pg)
    if f.get("el") != "body" and f.get("w"):
        vw, vh = pg.viewport_size["width"], pg.viewport_size["height"]
        x, y = max(0, f["x"] - 14), max(0, f["y"] - 14)
        w, h = min(vw - x, f["w"] + 28), min(vh - y, f["h"] + 28)
        if w > 4 and h > 4:
            n[0] += 1
            pg.screenshot(path=str(kb / f"{n[0]:03d}-{tag}.png"), clip={"x": x, "y": y, "width": w, "height": h})
            f["crop"] = f"{n[0]:03d}-{tag}.png"
    return f


def step(name, pg, **extra):
    f = crop(pg, re.sub(r"\W+", "_", name)[:30])
    res["steps"].append({"step": name, "focus": f, **extra})
    print(name, "->", f.get("el"), repr(f.get("name")), "visible" if f.get("focusVisible") else "", "inView" if f.get("inView") else "OUT", flush=True)
    return f


def tab_walk(pg, label, until=None, maxn=40, back=False):
    seq = []
    for i in range(maxn):
        pg.keyboard.press("Shift+Tab" if back else "Tab"); time.sleep(0.15)
        f = crop(pg, f"{label}{i}")
        seq.append({k: f.get(k) for k in ("el", "name", "inView", "focusVisible", "inDialog", "crop", "outline", "shadow")})
        if until and re.search(until, (f.get("name") or "") + " " + (f.get("el") or "")):
            break
    res["steps"].append({"step": f"tabwalk:{label}", "seq": seq})
    print(f"tabwalk {label}:", [s["name"][:22] if s["name"] else s["el"] for s in seq], flush=True)
    return seq


def guarded(fn):
    def w(*a, **k):
        try:
            return fn(*a, **k)
        except Exception as e:  # keep going: every later state is still worth recording
            res["errors"].append(f"{fn.__name__}: {e}"[:400]); print("ERROR", fn.__name__, str(e)[:300], flush=True)
    return w


def geometry(pg):
    return pg.evaluate("""() => { const q = (s) => document.querySelector(s); const R = (e) => e && (({x, y, width, height, bottom}) => ({x: Math.round(x), y: Math.round(y), w: Math.round(width), h: Math.round(height), bottom: Math.round(bottom)}))(e.getBoundingClientRect());
      const foot = q('.ask-composer .ask-foot-in'), bar = q('.ask-composer .ask-bar') || q('.ask-composer form'), reply = q('.ask-composer .ask-reply');
      const lines = [...document.querySelectorAll('.ask-composer .ask-foot-in p, .ask-composer .ask-foot-in li, .ask-composer .ask-foot-in button')]
        .filter(e => e.getBoundingClientRect().height > 2 && getComputedStyle(e).visibility !== 'hidden')
        .map(e => { const r = e.getBoundingClientRect(); const cx = r.x + Math.min(20, r.width / 2), cy = r.y + Math.min(8, r.height / 2);
          const top = document.elementFromPoint(cx, cy); const footR = foot.getBoundingClientRect();
          return {t: (e.innerText || '').trim().slice(0, 60), top: Math.round(r.top), bottom: Math.round(r.bottom),
            hiddenBelowFoot: r.top >= footR.bottom - 2, covered: !!top && !e.contains(top) && !top.contains(e) ? (top.className || top.tagName).toString().slice(0, 40) : null}; });
      return {foot: R(foot), footScrollH: foot && foot.scrollHeight, footClientH: foot && foot.clientHeight, footScrollTop: foot && foot.scrollTop,
        footTabbable: foot && foot.tabIndex, bar: R(bar), reply: R(reply), vh: innerHeight, docScrollH: document.documentElement.scrollHeight, lines}; }""")


with sync_playwright() as p:
    b = p.chromium.launch(channel="chromium")
    ctx = b.new_context(viewport={"width": 1280, "height": 800}, color_scheme="dark")
    pg = ctx.new_page()
    pg.on("pageerror", lambda e: res["errors"].append(f"pageerror: {e}"[:300]))
    pg.goto(URL); wait_field(pg); time.sleep(3)

    @guarded
    def first_cycle():
        pg.keyboard.press("Tab"); time.sleep(0.3)
        step("Tab 1 (skip link)", pg)
        pg.keyboard.press("Enter"); time.sleep(0.4)
        step("Enter on skip link", pg)
        tab_walk(pg, "cycle", maxn=16)
    first_cycle()

    @guarded
    def ask():
        pg.get_by_role("textbox", name=FIELD).focus()   # the tab walk proved it is reachable; this resets the walk's position only
        step("field focused", pg)
        pg.keyboard.type(Q, delay=25); time.sleep(0.3)
        pg.keyboard.press("Enter"); res["sent_at"] = time.time()
        time.sleep(0.4); step("0.4 s after Enter", pg)
        res["field_value_after_send"] = pg.get_by_role("textbox", name=FIELD).input_value()
    ask()

    @guarded
    def wait_answer():
        last = None; t0 = res.get("sent_at", time.time()); done_at = None
        while time.time() - t0 < 180:
            lr = live_regions(pg)
            key = json.dumps(lr, ensure_ascii=False)
            if key != last:
                res["live"].append({"t": round(time.time() - t0, 1), "regions": lr, "focus": focus_info(pg).get("el")}); last = key
            st = pg.evaluate("() => ({reply: (document.querySelector('.ask-composer .ask-reply:not([hidden])')||{}).innerText || '',"
                             " status: (document.querySelector('.ask-composer .ask-status')||{}).innerText || '', send: document.querySelector('#askBtn')?.innerText})")
            if st["reply"] and not re.search(r"(?i)queued|working|searching|reading", st["reply"] + st["status"]) and time.time() - t0 > 4:
                done_at = done_at or time.time()
                if time.time() - done_at > 4:
                    break
            time.sleep(0.5)
        res["answer_after_s"] = round((done_at or time.time()) - t0, 1)
        res["answer_text"] = st
        step("answer arrived (no key pressed)", pg)
    wait_answer()

    @guarded
    def answer_state():
        pg.screenshot(path=str(SCR / "kb" / "answer-1280-dark.png"))
        res["answer_aria"] = pg.locator("body").aria_snapshot()
        res["answer_geometry_1280"] = geometry(pg)
        res["answer_axe"] = {}
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.6)
            res["answer_axe"][s] = axe(pg)
            pg.screenshot(path=str(SCR / "kb" / f"answer-1280-{s}.png"))
        pg.emulate_media(color_scheme="dark")
        res["answer_views"] = {}
        for (w, h) in ((320, 640), (768, 1024), (1920, 1080), (640, 400), (320, 200), (1280, 720), (1366, 768)):
            pg.set_viewport_size({"width": w, "height": h}); time.sleep(1.0)
            res["answer_views"][f"{w}x{h}"] = {"axe": axe(pg)["serious_critical"], "reflow": reflow(pg), "geometry": geometry(pg)}
            pg.screenshot(path=str(SCR / "kb" / f"answer-{w}x{h}-dark.png"))
        pg.set_viewport_size({"width": 1280, "height": 800}); time.sleep(1.0)
        # can the hidden part be brought into view? wheel over the box, then keyboard focus in it
        g0 = geometry(pg)
        pg.mouse.move(g0["foot"]["x"] + 40, g0["foot"]["y"] + 20) if g0.get("foot") else None
        pg.mouse.wheel(0, 400); time.sleep(0.6)
        res["answer_geometry_after_wheel"] = geometry(pg)
        pg.screenshot(path=str(SCR / "kb" / "answer-1280-after-wheel.png"))
        pg.evaluate("() => { const f = document.querySelector('.ask-composer .ask-foot-in'); if (f) f.scrollTop = 0; }")
    answer_state()

    @guarded
    def fold_and_report():
        pg.get_by_role("textbox", name=FIELD).focus(); time.sleep(0.2)
        seq = tab_walk(pg, "toFold", until=r"(?i)show details|more about|sources|details", maxn=12, back=True)
        f = focus_info(pg)
        if not re.search(r"(?i)details|sources", f.get("name") or ""):
            seq = tab_walk(pg, "toFoldFwd", until=r"(?i)show details|sources|details", maxn=12)
        pg.keyboard.press("Enter"); time.sleep(1.2)
        step("Enter on fold/details", pg)
        pg.screenshot(path=str(SCR / "kb" / "fold-1280-dark.png"))
        res["fold_aria"] = pg.locator("body").aria_snapshot()
        res["fold_axe"] = {}
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.5); res["fold_axe"][s] = axe(pg)
        pg.emulate_media(color_scheme="dark")
        res["fold_geometry"] = geometry(pg)
        seq = tab_walk(pg, "toReport", until=r"(?i)full report|report|open", maxn=15)
        pg.keyboard.press("Enter"); time.sleep(2.5)
        step("Enter on full report", pg, url=pg.url.split("#")[-1][:40])
        res["report_url_hash"] = pg.evaluate("() => location.hash")
        pg.screenshot(path=str(SCR / "kb" / "report-1280-dark.png"))
        res["report_aria"] = pg.locator("body").aria_snapshot()[:20000]
        res["report_axe"] = {}
        for s in ("dark", "light"):
            pg.emulate_media(color_scheme=s); time.sleep(0.5); res["report_axe"][s] = axe(pg)
            pg.screenshot(path=str(SCR / "kb" / f"report-1280-{s}.png"))
        pg.emulate_media(color_scheme="dark")
        pg.keyboard.press("Escape"); time.sleep(0.6)
        step("Escape on report", pg, hash=pg.evaluate("() => location.hash"))
    fold_and_report()

    @guarded
    def menu_and_page():
        pg.keyboard.press("Control+k"); time.sleep(0.8)
        f = step("Ctrl+K (menu shortcut)", pg)
        if not f.get("inDialog"):
            tab_walk(pg, "toMenu", until=r"^Menu|menuBtn", maxn=40, back=True)
            pg.keyboard.press("Enter"); time.sleep(0.8)
            step("Enter on Menu", pg)
        res["menu_open"] = pg.evaluate("() => !!document.querySelector('dialog[open]')")
        seq = tab_walk(pg, "menuTrap", maxn=34)
        res["menu_focus_left_dialog"] = any(not s["inDialog"] for s in seq)
        # walk to Overview, go there
        for i in range(40):
            if re.search(r"Overview", focus_info(pg).get("name") or ""):
                break
            pg.keyboard.press("Tab"); time.sleep(0.1)
        step("on Overview link", pg)
        pg.keyboard.press("Enter"); time.sleep(2)
        step("Enter on Overview (page)", pg, hash=pg.evaluate("() => location.hash"))
        pg.screenshot(path=str(SCR / "kb" / "page-overview.png"))
        # back to Presence with the keyboard: the emblem link (Back to Presence)
        tab_walk(pg, "toEmblem", until=r"NeuroSciFi|emblem", maxn=60, back=True)
        pg.keyboard.press("Enter"); time.sleep(2)
        step("Enter on emblem (back)", pg, hash=pg.evaluate("() => location.hash"))
        res["answer_still_shown_after_return"] = pg.evaluate("() => (document.querySelector('.ask-composer .ask-reply:not([hidden])')||{}).innerText || null")
        pg.screenshot(path=str(SCR / "kb" / "back-presence.png"))
    menu_and_page()

    @guarded
    def mic_and_entity():
        pg.get_by_role("textbox", name=FIELD).focus()
        tab_walk(pg, "toMic", until=r"Talk|nsfv|[Mm]icrophone|[Vv]oice", maxn=6)
        step("microphone button focused (not pressed)", pg)
        tab_walk(pg, "toEntity", until=r"pc-toggle|Your Neuro agent", maxn=40, back=True)
        pg.keyboard.press("Enter"); time.sleep(1)
        step("Enter on entity (details panel)", pg)
        pg.screenshot(path=str(SCR / "kb" / "entity-panel.png"))
        res["panel_text"] = pg.evaluate("() => (document.querySelector('.pc-panel:not([hidden])')||{}).innerText || null")
        tab_walk(pg, "inPanel", maxn=5)
        pg.keyboard.press("Escape"); time.sleep(0.6)
        step("Escape in panel", pg, panelOpen=pg.evaluate("() => !!document.querySelector('.pc-panel:not([hidden])')"))
        # the attention chip's dialog, closed with Escape
        tab_walk(pg, "toChip", until=r"question", maxn=40, back=True)
        pg.keyboard.press("Enter"); time.sleep(0.8)
        step("Enter on attention chip", pg, dialog=pg.evaluate("() => !!document.querySelector('dialog[open],[role=dialog]:not([hidden])')"))
        pg.keyboard.press("Escape"); time.sleep(0.6)
        step("Escape on chip dialog", pg, dialog=pg.evaluate("() => !!document.querySelector('dialog[open]')"))
    mic_and_entity()
    b.close()
save("keyboard", res)
print("errors:", res["errors"])
