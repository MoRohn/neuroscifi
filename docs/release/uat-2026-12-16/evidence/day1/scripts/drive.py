"""Day 1 driver: a person at the console, through a real Chromium only (typing, clicking, keys). Beside the page it
polls, read only, the console's own GET /api/presence (the server's view) and the scratch DB's event tables, so the
page's words can be laid beside what really ran. Nothing is set by script; nothing internal is called.

Usage: drive.py SCENARIO_FILE OUTDIR    SCENARIO_FILE: JSON list of steps
  {"say": "text", "watch": 60, "until": "regex on main text", "shot": "name"}
  {"click": "role=button[name=/Menu/]"} | {"key": "Escape"} | {"wait": 3} | {"shot": "name"} | {"goto": "console"}
Env: SCHEME=dark|light, VW, VH, HEADED=0
Writes OUTDIR/log.jsonl (one line per change: t, step, page label, main text tail, server presence summary) and
OUTDIR/steps.json (per step: sent at, first change at, settled at, final text)."""
import json, os, re, sqlite3, sys, time, urllib.request
from pathlib import Path
from playwright.sync_api import sync_playwright

D = Path("/tmp/claude-1000/uat/day1")
URL = (D / "h/ind.console.url").read_text().strip()
TOKEN = URL.split("#token=")[1]
BASE = URL.split("/#")[0]
DB = D / "h/ind.sqlite"


def server_presence():
    try:
        req = urllib.request.Request(BASE + "/api/presence?since=0&wait=0", headers={"Authorization": "Bearer " + TOKEN})
        with urllib.request.urlopen(req, timeout=3) as r:
            j = json.loads(r.read())
    except Exception as e:  # noqa
        return {"err": str(e)[:120]}
    s = j.get("state") or j
    acts = s.get("activities") or s.get("running") or []
    return {"v": j.get("version"), "mode": s.get("mode") or s.get("state"),
            "acts": [(a.get("kind"), a.get("phase") or a.get("stage"), (a.get("label") or "")[:60]) for a in acts][:6]
            if isinstance(acts, list) else str(acts)[:200]}


def db_counts():
    try:
        c = sqlite3.connect(f"file:{DB}?mode=ro", uri=True, timeout=1)
        out = {}
        for t in ("web_tasks", "dialogue_turns", "web_events"):
            try:
                out[t] = c.execute(f"select count(*) from {t}").fetchone()[0]
            except sqlite3.Error:
                pass
        try:
            r = c.execute("select id,status from web_tasks order by rowid desc limit 1").fetchone()
            out["last_task"] = r
        except sqlite3.Error:
            pass
        c.close()
        return out
    except Exception as e:  # noqa
        return {"err": str(e)[:80]}


def label(page):
    try:
        return page.locator("button[aria-label^='Your '], button:has-text('Show details')").first.get_attribute(
            "aria-label", timeout=500) or page.locator("button:has-text('Show details')").first.inner_text(timeout=500)
    except Exception:
        try:
            return page.get_by_role("button", name=re.compile("Show details")).first.inner_text(timeout=500)
        except Exception:
            return None


def main_text(page):
    try:
        return page.locator("main").inner_text(timeout=1000)
    except Exception:
        return ""


def run(steps, out):
    out.mkdir(parents=True, exist_ok=True)
    log = open(out / "log.jsonl", "a")
    results = []
    t0 = time.time()
    with sync_playwright() as p:
        b = p.chromium.launch(headless=os.environ.get("HEADED") != "1")
        ctx = b.new_context(viewport={"width": int(os.environ.get("VW", 1280)), "height": int(os.environ.get("VH", 800))},
                            color_scheme=os.environ.get("SCHEME", "dark"))
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)[:200]))
        page.on("console", lambda m: m.type == "error" and errs.append(m.text[:200]))
        page.goto(URL)
        field = page.get_by_role("textbox", name=re.compile("Question|Ask"))
        field.wait_for(timeout=15000)
        for i, st in enumerate(steps):
            rec = {"i": i, **{k: v for k, v in st.items()}}
            if "goto" in st:
                page.goto(URL); field.wait_for(timeout=15000)
            if "click" in st:
                sel = st["click"]
                if sel.startswith("role="):
                    m = re.match(r"role=(\w+)\[name=/(.+)/\]", sel)
                    page.get_by_role(m.group(1), name=re.compile(m.group(2))).first.click(timeout=8000)
                else:
                    page.locator(sel).first.click(timeout=8000)
            if "key" in st:
                page.keyboard.press(st["key"])
            if "say" in st:
                before = main_text(page)
                field.click()
                page.keyboard.type(st["say"], delay=25)
                rec["sent"] = round(time.time() - t0, 2)
                page.keyboard.press("Enter")
                last, first, settled_at = before, None, None
                lab_last = None
                end = time.time() + st.get("watch", 30)
                while time.time() < end:
                    txt, lab = main_text(page), label(page)
                    now = round(time.time() - t0, 2)
                    if txt != last or lab != lab_last:
                        if first is None and txt != before:
                            first = now
                        log.write(json.dumps({"t": now, "i": i, "label": lab, "text": txt[-600:],
                                              "server": server_presence(), "db": db_counts()}) + "\n"); log.flush()
                        last, lab_last, settled_at = txt, lab, now
                    if st.get("until") and re.search(st["until"], txt, re.S):
                        break
                    time.sleep(0.25)
                rec.update(first_change=first, last_change=settled_at, final=last[-1500:], label=lab_last)
            if "wait" in st:
                time.sleep(st["wait"])
            if "shot" in st:
                page.screenshot(path=str(out / f"{st['shot']}.png"))
            rec["errors"] = errs[:]; errs.clear()
            results.append(rec)
            (out / "steps.json").write_text(json.dumps(results, indent=1))
            print(i, json.dumps({k: rec.get(k) for k in ("say", "sent", "first_change", "last_change", "label")}),
                  flush=True)
        ctx.close(); b.close()


if __name__ == "__main__":
    run(json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2]))
