"""Two console tabs + one paired Pocket page (one Chromium), each sends at once; do the answers land in the right place?
usage: three_surfaces.py CPORT PPORT DATADIR OUT.json   (evidence kind S)"""
import json, re, sqlite3, sys, time, urllib.request
from playwright.sync_api import sync_playwright

cport, pport, datadir, out = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
URL = open(f"{datadir}/individual.console.url").read().strip()
TOKEN = URL.split("#token=")[1]


def api(method, path, body=None):
    req = urllib.request.Request(f"http://127.0.0.1:{cport}{path}", method=method, data=json.dumps(body).encode() if body is not None else None,
                                 headers={"Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


report = {"rounds": []}
with sync_playwright() as pw:
    b = pw.chromium.launch(channel="chromium", headless=True)
    cctx = b.new_context()
    tabs = {"console1": cctx.new_page(), "console2": cctx.new_page()}
    errors = []
    for name, pg in tabs.items():
        pg.on("pageerror", lambda e, n=name: errors.append(f"{n}: {str(e)[:200]}"))
        pg.goto(URL)
    inv = api("POST", "/api/phones/invite", {})
    pctx = b.new_context(ignore_https_errors=True, viewport={"width": 390, "height": 844})
    pocket = pctx.new_page()
    pocket.on("pageerror", lambda e: errors.append("pocket: " + str(e)[:200]))
    pocket.on("dialog", lambda d: d.accept())
    pocket.goto(re.sub(r"https://[^/]+", f"https://127.0.0.1:{pport}", inv["pair_url"]))
    time.sleep(3)
    if pocket.locator("#code").is_visible():
        pocket.locator("#code").fill(inv["code"])
    if pocket.locator("#pairform button").is_visible():
        pocket.locator("#pairform button").click()
    time.sleep(4)
    report["paired"] = pocket.locator("#linkstate").inner_text(timeout=5000)
    tabs["pocket"] = pocket
    if not pocket.locator("#objective").is_visible():
        pocket.evaluate("document.dispatchEvent(new CustomEvent('pocketgo',{detail:'research'}))"); time.sleep(2)
    try:
        pocket.locator("#objective").wait_for(state="visible", timeout=20000)
    except Exception:  # noqa: BLE001
        report["pocket_not_ready_text"] = pocket.locator("body").inner_text()[:800]
        pocket.screenshot(path=out.replace(".json", "_pocket_not_ready.png"))
        json.dump(report, open(out, "w"), indent=1); print(json.dumps(report, indent=1)); sys.exit(2)
    seen = {n: [] for n in tabs}

    def hook(name, pg):
        def on_resp(r):
            if r.request.method == "POST" and ("/api/web/tasks" in r.url or "research_submit" in r.url):
                try:
                    body = r.json()
                except Exception:  # noqa: BLE001
                    body = {"_status": r.status}
                seen[name].append({"status": r.status, "url": r.url.split("?")[0][-40:], "post": (r.request.post_data or "")[:300],
                                   "body": {k: body.get(k) for k in ("kind", "turn", "id", "status", "error", "said")} if isinstance(body, dict) else str(body)[:200]})
        pg.on("response", on_resp)
    for n, pg in tabs.items():
        hook(n, pg)
    field = {"console1": "#askObjective", "console2": "#askObjective", "pocket": "#objective"}
    for rnd, (label, fmt) in enumerate((("remark", "I was out walking and thought of {m} again, nice day."),
                                        ("question", "What is {m}?"))):
        marks = {n: f"{n[:3]}{rnd}{'vexorquil' if n == 'console1' else 'plombaxite' if n == 'console2' else 'trunzelide'}" for n in tabs}
        for n, pg in tabs.items():
            pg.bring_to_front()
            pg.locator(field[n]).fill(fmt.format(m=marks[n]))
        t0 = time.time()
        for n, pg in tabs.items():            # three Enters within a few ms: the requests overlap (each takes ~1 s)
            pg.locator(field[n]).press("Enter")
        time.sleep(20 if label == "question" else 10)
        rr = {"label": label, "markers": marks, "pages": {}}
        for n, pg in tabs.items():
            txt = pg.locator("body").inner_text()
            rr["pages"][n] = {"own_marker_shown": marks[n] in txt,
                              "others_shown": [m for k, m in marks.items() if k != n and m in txt],
                              "responses": [s for s in seen[n] if marks[n] in s["post"] or any(m in s["post"] for m in marks.values())]}
            pg.screenshot(path=out.replace(".json", f"_{label}_{n}.png"), full_page=False)
        rr["sent_within_s"] = round(time.time() - t0, 2)
        report["rounds"].append(rr)
    report["page_errors"] = errors[:20]
    b.close()

db = sqlite3.connect(f"file:{datadir}/individual.sqlite?mode=ro", uri=True)
for rr in report["rounds"]:
    for n, p in rr["pages"].items():
        for s in p["responses"]:
            body = s["body"] if isinstance(s["body"], dict) else {}
            if body.get("turn"):
                row = db.execute("SELECT said, surface FROM dialogue_turns WHERE id=?", (body["turn"],)).fetchone()
                s["db_turn"] = {"said_has_own": bool(row and rr["markers"][n] in row[0]), "surface": row and row[1]}
            if body.get("id"):
                row = db.execute("SELECT objective, status, origin FROM web_tasks WHERE id=?", (body["id"],)).fetchone()
                s["db_task"] = {"objective_has_own": bool(row and rr["markers"][n] in row[0]), "status": row and row[1], "origin": row and row[2]}
        # Pocket's research_submit is signed; its body may not carry the ids: look the marker up directly
        p["db_rows_for_marker"] = {
            "turns": db.execute("SELECT count(*), group_concat(DISTINCT surface) FROM dialogue_turns WHERE said LIKE ?", (f"%{rr['markers'][n]}%",)).fetchone(),
            "tasks": db.execute("SELECT count(*), group_concat(DISTINCT origin), group_concat(DISTINCT status) FROM web_tasks WHERE objective LIKE ?", (f"%{rr['markers'][n]}%",)).fetchone()}
json.dump(report, open(out, "w"), indent=1)
print(json.dumps(report, indent=1)[:6000])
