"""rs sub-lane driver (copy of live_drive.py, plus: "open" re-reads the console URL file and opens it as a person pastes the new link
(the token changes per start), "newpage"/"page"/"front" for a second tab, "metrics" = CDP Performance.getMetrics per tab (measurement only).
Day 1 live driver (from drive.py): a person at the console through a real Chromium only (typing with delay, clicks,
keys). Runs as a small server so the tester can act step by step like a person: commands are appended to OUT/cmd.jsonl
(by live_cmd.py), results go to OUT/res.jsonl. Between and during commands it polls, every 0.25 s, the page's entity
label and main text beside the console's own GET /api/presence (server's view, read only) and the scratch DB counts
(read only, mode=ro), and logs every change to OUT/log.jsonl with wall-clock time. Nothing is set by script; the only
page.evaluate is measurement (requestAnimationFrame deltas).

Commands: {"say": text} | {"until": regex, "timeout": s, "idle": bool} | {"click": {"role":..,"name":regex} or
{"text": regex} or {"css": sel}} | {"key": k} | {"shot": name, "el": css?} | {"rafs": secs} | {"reload": 1} |
{"text": 1} | {"ctx": {"scheme": dark|light, "vw":.., "vh":..}} | {"quit": 1}
Changes from drive.py: "until" is matched only on the newest answer region tail and may require the server to be idle
(no running/queued activity), so words like "Searching for sources" do not end a wait early."""
import json, os, re, sqlite3, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

D = Path("/tmp/claude-1000/uat/day1")
def _url():
    u = (D / "h/ind.console.url").read_text().strip()
    return u, u.split("#token=")[1], u.split("/#")[0]
URL, TOKEN, BASE = _url()
DB = D / "h/ind.sqlite"


def server():
    global URL, TOKEN, BASE
    try:
        URL, TOKEN, BASE = _url()
    except Exception:
        pass
    try:
        req = urllib.request.Request(BASE + "/api/presence?since=0&wait=0", headers={"Authorization": "Bearer " + TOKEN})
        with urllib.request.urlopen(req, timeout=3) as r:
            j = json.loads(r.read())
    except Exception as e:  # noqa
        return {"err": str(e)[:120]}
    p = j.get("primary") or {}
    sig = j.get("signals") or {}
    return {"act": p.get("activity"), "label": p.get("label"), "detail": (p.get("detail") or "")[:90],
            "step": p.get("step"), "task": (p.get("task_id") or "")[:8] or None, "run": sig.get("running"),
            "q": sig.get("queued"), "inf": sig.get("inflight_inference"), "n": len(j.get("activities") or []),
            "inter": [i.get("kind") if isinstance(i, dict) else i for i in (j.get("interaction") or [])][:3]}


def db():
    try:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=1)
        out = {}
        for t in ("web_tasks", "web_events", "dialogue_turns", "nervous_requests", "nervous_steps", "nervous_episodes"):
            try:
                out[t] = c.execute(f"select count(*) from {t}").fetchone()[0]
            except sqlite3.Error:
                pass
        try:
            out["last_ev"] = c.execute("select kind, round(created_at,1) from web_events order by rowid desc limit 1").fetchone()
        except sqlite3.Error:
            pass
        c.close()
        return out
    except Exception as e:  # noqa
        return {"err": str(e)[:80]}


def label(page):
    """The entity's own words (presence.mjs: root data-activity, the visually hidden name 'Your …: <word>. Show details')."""
    try:
        act = page.locator("#stageHero [data-activity], [data-activity]").first.get_attribute("data-activity", timeout=300)
    except Exception:
        act = None
    try:
        name = page.locator(".pc-vh").first.text_content(timeout=300)
    except Exception:
        name = None
    return f"{act}|{(name or '').replace('. Show details', '')}"


def main_text(page):
    try:
        return page.locator("main").inner_text(timeout=1000)
    except Exception:
        return ""


RAF_JS = """async (secs) => { const d=[]; let last=performance.now(); const end=last+secs*1000;
 await new Promise(res=>{ function f(t){ d.push(t-last); last=t; if(t<end) requestAnimationFrame(f); else res(); }
 requestAnimationFrame(f);}); d.shift(); d.sort((a,b)=>a-b); const q=p=>d[Math.min(d.length-1,Math.floor(p*d.length))];
 return {n:d.length, fps:+(d.length/secs).toFixed(1), p50:+q(.5).toFixed(1), p95:+q(.95).toFixed(1), p99:+q(.99).toFixed(1),
 max:+d[d.length-1].toFixed(1), over50:d.filter(x=>x>50).length}; }"""


def serve(out):
    out.mkdir(parents=True, exist_ok=True)
    log = open(out / "log.jsonl", "a")
    resf = open(out / "res.jsonl", "a")
    cmdf = out / "cmd.jsonl"
    cmdf.touch()
    done = len(cmdf.read_text().splitlines())
    state = {"txt": None, "lab": None, "srv": None}
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chromium", headless=os.environ.get("HEADED") != "1", args=os.environ.get("BARGS", "").split())
        pages = []; cdps = {}
        ctx = page = None
        errs = []

        def open_ctx(scheme="dark", vw=1280, vh=800):
            nonlocal ctx, page
            if ctx:
                ctx.close()
            ctx = b.new_context(viewport={"width": vw, "height": vh}, color_scheme=scheme)
            page = ctx.new_page()
            pages[:] = [page]
            page.on("pageerror", lambda e: errs.append(str(e)[:200]))
            page.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
            page.goto(URL)
            page.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)

        def poll(tag):
            txt, lab, srv = main_text(page), label(page), server()
            key = (srv.get("act"), srv.get("label"), srv.get("detail"), srv.get("run"), srv.get("q"))
            if txt != state["txt"] or lab != state["lab"] or key != state["srv"]:
                log.write(json.dumps({"t": round(time.time(), 2), "cmd": tag, "label": lab, "text": txt[-400:],
                                      "server": srv, "db": db()}) + "\n"); log.flush()
                state.update(txt=txt, lab=lab, srv=key)
            return txt, lab, srv

        open_ctx(os.environ.get("SCHEME", "dark"))
        while True:
            lines = cmdf.read_text().splitlines()
            if len(lines) <= done:
                poll(None); time.sleep(0.25); continue
            st = json.loads(lines[done]); done += 1
            tag = st.get("id", done)
            rec = {"id": tag, "cmd": {k: v for k, v in st.items() if k != "id"}, "t0": round(time.time(), 2)}
            try:
                if "quit" in st:
                    resf.write(json.dumps(rec) + "\n"); resf.flush(); break
                if "ctx" in st:
                    o = st["ctx"]; open_ctx(o.get("scheme", "dark"), o.get("vw", 1280), o.get("vh", 800))
                if "open" in st:
                    _url(); page.goto((D / "h/ind.console.url").read_text().strip())
                    try:
                        page.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000); rec["ready"] = True
                    except Exception as e:
                        rec["ready"] = str(e)[:100]
                if "newpage" in st:
                    np_ = ctx.new_page(); np_.on("pageerror", lambda e: errs.append(str(e)[:200]))
                    np_.goto(st["newpage"] if isinstance(st["newpage"], str) else (D / "h/ind.console.url").read_text().strip())
                    pages.append(np_); page = np_
                if "page" in st:
                    page = pages[st["page"]]
                if "front" in st:
                    page.bring_to_front()
                if "metrics" in st:
                    rec["metrics"] = []
                    for i, pg in enumerate(pages):
                        if i not in cdps:
                            cdps[i] = ctx.new_cdp_session(pg); cdps[i].send("Performance.enable")
                        m = {x["name"]: x["value"] for x in cdps[i].send("Performance.getMetrics")["metrics"]}
                        rec["metrics"].append({k: m.get(k) for k in ("Timestamp", "TaskDuration", "ScriptDuration", "LayoutCount", "RecalcStyleCount", "JSHeapUsedSize")})
                    rec["vis"] = [pg.evaluate("document.visibilityState") for pg in pages]
                if "reload" in st:
                    page.reload(); page.get_by_role("textbox", name=re.compile("Question|Ask")).wait_for(timeout=15000)
                if "click" in st:
                    c = st["click"]
                    if "role" in c:
                        loc = page.get_by_role(c["role"], name=re.compile(c["name"]))
                    elif "text" in c:
                        loc = page.get_by_text(re.compile(c["text"]))
                    else:
                        loc = page.locator(c["css"])
                    loc = loc.nth(c.get("nth", 0)) if c.get("nth") is not None else loc.first
                    loc.click(timeout=8000)
                if "type" in st:
                    f_ = page.get_by_role("textbox", name=re.compile("Question|Ask")); f_.click(); page.keyboard.type(st["type"], delay=25)
                if "key" in st:
                    page.keyboard.press(st["key"])
                if "say" in st:
                    before = main_text(page)
                    field = page.get_by_role("textbox", name=re.compile("Question|Ask"))
                    field.click()
                    rec["field_before"] = field.input_value()[:200]
                    if rec["field_before"]:   # a person clears what is left in the box before writing
                        page.keyboard.press("Control+a"); page.keyboard.press("Backspace")
                    page.keyboard.type(st["say"], delay=25)
                    rec["sent"] = round(time.time(), 2)
                    page.keyboard.press("Enter")
                    first = None
                    end = time.time() + st.get("first_timeout", 3)
                    while time.time() < end:
                        txt, _, _ = poll(tag)
                        if txt != before and first is None and st["say"][:30] not in txt[-200:]:
                            first = round(time.time(), 2)
                        if first:
                            break
                        time.sleep(0.2)
                    rec["first_change"] = first
                if "until" in st or st.get("idle"):
                    end = time.time() + st.get("timeout", 60)
                    rx = re.compile(st["until"], re.S) if st.get("until") else None
                    hit = None
                    stable_since, prev = time.time(), None
                    while time.time() < end:
                        txt, lab, srv = poll(tag)
                        if txt != prev:
                            stable_since, prev = time.time(), txt
                        ok_rx = rx is None or rx.search(txt[-st.get("tail", 1500):])
                        ok_idle = not st.get("idle") or (srv.get("run") == 0 and srv.get("q") == 0 and not srv.get("inf") and
                                                         time.time() - stable_since > st.get("stable", 3))
                        if ok_rx and ok_idle:
                            hit = round(time.time(), 2); break
                        time.sleep(0.25)
                    rec["hit"] = hit
                if "rafs" in st:
                    rec["raf"] = page.evaluate(RAF_JS, st["rafs"])
                    rec["srv"] = server()
                if "wait" in st:
                    end = time.time() + st["wait"]
                    while time.time() < end:
                        poll(tag); time.sleep(0.25)
                if "shot" in st:
                    path = str(out / f"{st['shot']}.png")
                    if st.get("el"):
                        page.locator(st["el"]).first.screenshot(path=path)
                    else:
                        page.screenshot(path=path, full_page=st.get("full", False))
                    rec["shot"] = path
                txt, lab, srv = poll(tag)
                rec.update(label=lab, srv=srv, text=txt[-st.get("tail_out", 900):])
            except Exception as e:  # noqa
                rec["error"] = str(e)[:300]
            rec["errors"] = errs[:]; errs.clear()
            rec["t1"] = round(time.time(), 2)
            resf.write(json.dumps(rec) + "\n"); resf.flush()
        ctx.close(); b.close()


if __name__ == "__main__":
    serve(Path(sys.argv[1]))
