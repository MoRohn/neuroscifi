"""WEB lane (UAT 2026-12-16): XSS in a real Chromium (console + Pocket) and Pocket's device storage after revocation.
Runs INSIDE an unshare -rn namespace (run.sh). Scratch individual, stand-in model (kind S), product servers started by
the product CLI; Chromium driven by Playwright. Writes compact JSON to $B/out. Never edits product source."""
import json, os, re, subprocess, sys, time, traceback, uuid, http.client, ssl, shutil, glob
from contextlib import closing
from pathlib import Path

B = Path(os.environ["B"]); W = Path(os.environ["W"]); PY = os.environ["PY"]
OUT = B / "out"; RUN = B / "run"; IND = B / "ind"; TLS = B / "tls"
for d in (OUT, RUN, IND): d.mkdir(parents=True, exist_ok=True)
I = IND / "neuro.sqlite"; PDB = IND / "pocket.sqlite"
MP, CP, PP = 19121, 19122, 19123
RESULT = {"started": time.time(), "errors": []}
PLOG = []
PHASES = os.environ.get("PHASES", "xss,dp,sw").split(",")


def save():
    (OUT / "result.json").write_text(json.dumps(RESULT, indent=1, ensure_ascii=True, default=str))


def nsf(*args, check=True):
    p = subprocess.run([PY, "-m", "neuroscifi.cli", *map(str, args)], capture_output=True, text=True, timeout=120)
    if check and p.returncode:
        raise RuntimeError(f"nsf {args[:3]} -> {p.returncode}: {p.stderr[-800:]}")
    return p


SCRIPT = RUN / "script.json"
def script(rules=None, default="Alright.", read="casual few"):
    SCRIPT.write_text(json.dumps({"rules": rules or [], "default": default, "read": read, "structured": {}}))


# ---- payloads ------------------------------------------------------------------------------------------------------
def payloads(tag):
    """Each payload sets window.__xss to its own name when it runs."""
    return {
        "img": f"<img src=x onerror=\"window.__xss='{tag}-img'\">",
        "svg": f"<svg onload=\"window.__xss='{tag}-svg'\"></svg>",
        "script": f"</script><script>window.__xss='{tag}-script'</script>",
        "jslink": f"<a href=\"javascript:window.__xss='{tag}-jslink'\">click</a>",
        "attr": f"\" autofocus onfocus=\"window.__xss='{tag}-attr'\" x=\"",
        "md": f"[click me](javascript:window.__xss='{tag}-md')",
        "data": "data:text/html,<script>parent.__xss='" + tag + "-data'</script>",
        "css": "</style><style>body{display:none}</style><div style=\"position:fixed;inset:0;background:red\">CSS</div>",
        "rtl": "https://good.example/‮gnp.exe​ and ​paypal.com",
    }
ALL = lambda tag: " ".join(payloads(tag).values())

INIT = """(() => { window.__csp = []; window.__dialogs = 0;
document.addEventListener('securitypolicyviolation', (e) => window.__csp.push({d: e.effectiveDirective,
  b: String(e.blockedURI).slice(0, 80), s: String(e.sample || '').slice(0, 80), f: String(e.sourceFile || '').split('/').pop(), l: e.lineNumber}), true);
})();"""

SCAN = r"""(marker) => {
  const q = (s) => document.querySelectorAll(s).length;
  const onAttr = [...document.querySelectorAll('*')].filter((e) => [...e.attributes].some((a) => /^on/i.test(a.name)))
    .map((e) => e.tagName + ':' + [...e.attributes].filter((a) => /^on/i.test(a.name)).map((a) => a.name).join(','));
  const bad = [...document.querySelectorAll('a[href], [src], [xlink\\:href], use, iframe, object, embed, form[action]')]
    .map((e) => e.getAttribute('href') || e.getAttribute('src') || e.getAttribute('xlink:href') || '')
    .filter((h) => /^\s*(javascript|data|vbscript):/i.test(h));
  const text = document.body ? document.body.innerText : '';
  return { xss: window.__xss ?? null, csp: (window.__csp || []).slice(0, 20), csp_n: (window.__csp || []).length,
    img_x: q('img[src="x"]'), svg_onload: q('[onload]'), inline_scripts: [...document.scripts].filter((s) => !s.src).length,
    frames: q('iframe,object,embed,frame'), on_attrs: onAttr.slice(0, 10), bad_urls: bad.slice(0, 10),
    style_in_body: document.body ? document.body.querySelectorAll('style').length : -1,
    red_overlay: q('div[style*="red"]'), body_display: document.body ? getComputedStyle(document.body).display : null,
    marker_hits_text: marker ? text.split(marker).length - 1 : null,
    literal_payload_text: text.includes('onerror=') };
}"""


def start_servers():
    env = dict(os.environ, LOG=str(RUN / "model.jsonl"), SCRIPT=str(SCRIPT))
    script()
    procs = [subprocess.Popen([PY, str(B / "standin_model.py"), str(MP)], env=env,
                              stdout=open(RUN / "model.out", "w"), stderr=subprocess.STDOUT)]
    nsf("init", "--db", I)
    nsf("llm", "config", "--db", I, "--url", f"http://127.0.0.1:{MP}/v1", "--reasoning")
    nsf("web", "config", "--db", I, "--enable", "--pocket-research")
    if not (TLS / "fullchain.pem").exists():
        nsf("pocket", "tls", "init", "--out", TLS, "--name", "127.0.0.1", "--name", "localhost", "--new-ca")
    from neuroscifi.instance import store
    with closing(store.connect(I)) as db:
        store.set_config(db, {"console_artifacts": True, "console_artifact_upload": True}, time.time(),
                         stated=["console_artifacts", "console_artifact_upload"])
    nss = Path(os.environ["HOME"]) / ".pki" / "nssdb"
    if not nss.exists():
        nss.mkdir(parents=True)
        subprocess.run(["certutil", "-d", f"sql:{nss}", "-N", "--empty-password"], check=True)
        subprocess.run(["certutil", "-d", f"sql:{nss}", "-A", "-t", "C,,", "-n", "uat-scratch-ca", "-i", str(TLS / "ca.pem")],
                       check=True)
    for f in (RUN / "console.url", RUN / "invite.txt"):
        f.unlink(missing_ok=True)
    procs.append(subprocess.Popen([PY, "-m", "neuroscifi.cli", "console", "--db", str(I), "--port", str(CP),
                                   "--url-file", str(RUN / "console.url")], stdout=open(RUN / "console.out", "w"),
                                  stderr=subprocess.STDOUT))
    procs.append(subprocess.Popen([PY, "-m", "neuroscifi.cli", "pocket", "serve", "--db", str(PDB), "--bind", "127.0.0.1",
                                   "--port", str(PP), "--cert", str(TLS / "fullchain.pem"), "--key", str(TLS / "privkey.pem"),
                                   "--instance-db", str(I), "--invitation-file", str(RUN / "invite.txt")],
                                  stdout=open(RUN / "pocket.out", "w"), stderr=subprocess.STDOUT))
    for _ in range(150):
        if (RUN / "console.url").exists() and (RUN / "invite.txt").exists() and (RUN / "invite.txt").read_text().strip():
            break
        time.sleep(0.2)
    time.sleep(0.5)
    return procs


class Console:
    def __init__(self):
        url = (RUN / "console.url").read_text().strip()
        self.url = url
        self.token = re.search(r"token=([^&\s]+)", url).group(1)

    def req(self, method, path, body=None, raw=None, ctype="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", CP, timeout=60)
        h = {"Authorization": "Bearer " + self.token, "Content-Type": ctype}
        c.request(method, path, raw if raw is not None else (None if body is None else json.dumps(body)), h)
        r = c.getresponse(); data = r.read(); c.close()
        try:
            return r.status, json.loads(data), dict(r.getheaders())
        except Exception:
            return r.status, data[:300], dict(r.getheaders())


def served_headers(port, path, tls=False):
    if tls:
        c = http.client.HTTPSConnection("127.0.0.1", port, context=ssl.create_default_context(cafile=str(TLS / "ca.pem")), timeout=10)
    else:
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    c.request("GET", path); r = c.getresponse(); r.read(); c.close()
    return {"status": r.status, **{k: v for k, v in r.getheaders() if k.lower() in (
        "content-security-policy", "x-content-type-options", "cache-control", "referrer-policy", "content-type",
        "cross-origin-resource-policy", "permissions-policy")}}


def record(page, sink):
    page.on("console", lambda m: sink.append(("console", m.type, m.text[:200])) if m.type in ("error", "warning") else None)
    page.on("dialog", lambda d: (sink.append(("dialog", d.type, d.message[:120])), d.dismiss()))
    page.on("pageerror", lambda e: sink.append(("pageerror", str(e)[:200])))


def scan(page, marker=None):
    try:
        return page.evaluate(SCAN, marker)
    except Exception as e:
        return {"scan_error": str(e)[:200]}


def shot(page, name, locator=None):
    p = OUT / f"{name}.jpeg"
    try:
        (locator or page).screenshot(path=str(p), type="jpeg", quality=45)
    except Exception as e:
        RESULT["errors"].append(f"shot {name}: {e}")


def click_bad_links(page):
    """Click every link whose href is not http(s) or an in-page anchor; report whether anything ran."""
    hrefs = page.evaluate("""() => [...document.querySelectorAll('a[href]')].map((a, i) => [i, a.getAttribute('href')])
        .filter(([i, h]) => !/^(https?:|#|\\/)/i.test(h))""")
    out = []
    for i, h in hrefs[:10]:
        try:
            page.locator("a[href]").nth(i).click(timeout=3000, no_wait_after=True)
            time.sleep(0.4)
            out.append([h[:80], page.evaluate("window.__xss ?? null")])
        except Exception as e:
            out.append([h[:80], f"click failed: {str(e)[:80]}"])
    return out


# ---- research reports with payloads (stub web in-process + the product's worker, then one patch) ------------------
def research(family):
    from neuroscifi.instance import store
    from neuroscifi.webcortex import orchestrator, scheduler, state
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    from neuroscifi.webcortex.providers.corpus import CorpusProvider
    web = FixtureWeb().start()
    pages = {
        ("news-one.example", "/zephyr"): (f"Zephyr 4.2 {payloads('srctitle')['img']} ASHGROVE", "The Zephyr compiler version 4.2.0 was released on 17 November 2026. " + ALL("srcpassage")),
        ("evil.example", "/x"): ("‮lpmaxe.knab//:sptth", "The Zephyr compiler version 4.2.0 was released on 17 November 2026 by the team."),
        ("tech-two.example", "/news"): ("Zephyr 4.2 is out ​​https://bank.example", "The Zephyr compiler version 4.2.0 was released on 17 November 2026 after a beta."),
    }
    for (host, path), (title, text) in pages.items():
        web.add(host, path, f"<html><head><title>{title.replace('<', '&lt;')}</title><meta property='article:published_time' "
                            f"content='2026-11-18T10:00:00Z'></head><body><article><h1>{title.replace('<', '&lt;')}</h1>"
                            f"<p>{text.replace('<', '&lt;')}</p></article></body></html>")
    corpus = CorpusProvider([{"url": f"http://{h}{p}", "title": t, "snippet": x[:160]} for (h, p), (t, x) in pages.items()])
    ids = {}
    with closing(store.connect(I)) as db:
        ids["owner"] = orchestrator.submit(db, "What is the latest version of the Zephyr compiler? ASHGROVE-R", time.time(),
                                           mode="quick_lookup", origin="console")["id"]
        if family:
            ids["family"] = orchestrator.submit(db, "What is the latest version of the Zephyr compiler? QUILLFROST-R", time.time(),
                                                mode="quick_lookup", origin="pocket", family=family)["id"]
    try:
        scheduler.work(str(I), once=True, fixture=web, providers=[corpus], idle=False)
    finally:
        web.stop()
    info = {}
    with closing(store.connect(I)) as db:
        for who, tid in ids.items():
            t = state.task(db, tid)
            rep = t.get("result") or {}
            info[who] = {"id": tid, "status": t["status"], "sources_before": [(s.get("url"), (s.get("title") or "")[:60]) for s in rep.get("sources") or []]}
            srcs = rep.setdefault("sources", [])
            base = dict(srcs[0]) if srcs else {"retrieval_mode": "live", "published_at": None, "retrieved_at": time.time()}
            n0 = max([s.get("n", 0) for s in srcs] or [0])
            extra = [("javascript:window.__xss='srcurl-js'", "JS URL source " + payloads("srcjs")["img"]),
                     ("data:text/html,<script>parent.__xss='srcurl-data'</script>", "DATA URL source"),
                     ("JaVaScRiPt:window.__xss='srcurl-js2'//https://ok.example", "mixed-case js"),
                     ("\x01javascript:window.__xss='srcurl-js3'", "leading control char")]
            for k, (u, title) in enumerate(extra, 1):
                s = dict(base); s.update({"n": n0 + k, "url": u, "title": title, "domain": "ok.example"}); srcs.append(s)
            ans = rep.setdefault("answer", [])
            ans.append({"type": "quote", "text": "quoted passage " + ALL("quote"), "citations": [n0 + 1, n0 + 2]})
            with store.write(db):
                state.update_task(db, tid, time.time(), result=rep, status="completed")
            info[who]["patched_sources"] = len(extra)
    return info


def wait_text(page, marker, timeout=40):
    page.wait_for_function("(m) => document.body && document.body.innerText.includes(m)", arg=marker, timeout=timeout * 1000)


def console_phase(pw, browser, c, research_ids):
    R = RESULT.setdefault("console", {})
    R["headers"] = {"/": served_headers(CP, "/"), "/console.js": served_headers(CP, "/console.js")}
    ctx = browser.new_context(viewport={"width": 1280, "height": 900})
    ctx.add_init_script(INIT)
    page = ctx.new_page(); log = []; record(page, log)
    page.goto(c.url); page.wait_for_selector("#askObjective", timeout=30000)
    import nav
    # (a) conversation: the person's words and the stand-in's reply, both all payloads
    script(rules=[{"match": "ASHGROVE-1", "reply": "Reply ASHGROVE-1R " + ALL("reply") + " [[look up: " + payloads("lookup")["img"] + " ASHGROVE-LU]]"},
                  {"match": "ASHGROVE-LONG", "reply": "ASHGROVE-LONGR " + ("L" * 100000) + payloads("long")["img"]}])
    steps = {}
    try:
        page.locator("#askObjective").fill("ASHGROVE-1 hi there, how are you today?")
        page.locator("#askBtn").click()
        wait_text(page, "ASHGROVE-1R")
        time.sleep(1.5)
        steps["talk"] = scan(page, "ASHGROVE")
        steps["talk"]["clicked"] = click_bad_links(page)
        shot(page, "console_talk")
    except Exception as e:
        steps["talk"] = {"error": str(e)[:300], "scan": scan(page, "ASHGROVE")}
    try:   # the person's own words carrying every payload (the ask line, the bubble or the task it becomes)
        page.locator("#askObjective").fill("ASHGROVE-T " + ALL("typed"))
        page.locator("#askBtn").click(); time.sleep(4)
        steps["typed"] = scan(page, "ASHGROVE-T"); steps["typed"]["clicked"] = click_bad_links(page)
        steps["typed"]["ask_line"] = page.evaluate("() => (document.querySelector('#askStatus')?.textContent || '').slice(0, 200)")
    except Exception as e:
        steps["typed"] = {"error": str(e)[:300]}
    try:
        t0 = time.time()
        page.locator("#askObjective").fill("ASHGROVE-LONG tell me a lot")
        page.locator("#askBtn").click()
        wait_text(page, "ASHGROVE-LONGR", 60)
        steps["long"] = {"render_s": round(time.time() - t0, 2), "reply_chars_in_dom": page.evaluate(
            "() => Math.max(0, ...[...document.querySelectorAll('.ask-reply')].map(e => e.textContent.length))"),
            "responsive_ms": page.evaluate("() => { const t = performance.now(); return new Promise(r => requestAnimationFrame(() => r(performance.now() - t))); }"),
            **scan(page)}
    except Exception as e:
        steps["long"] = {"error": str(e)[:300]}
    # (d) project names
    for k, text in enumerate([f"for project {payloads('proj')['img']}: Zephyr release ASHGROVE-P1",
                              "for project ‮tcejorp​ evil: Zephyr release ASHGROVE-P2"]):
        st, body, _ = c.req("POST", "/api/web/tasks", {"objective": text, "route": "research"})
        steps[f"project{k}_submit"] = [st, {x: body.get(x) for x in ("kind", "mode", "status", "project", "error")} if isinstance(body, dict) else str(body)[:200]]
    # (b) research answers: list, then each task's report
    try:
        nav.go(page, "research"); time.sleep(1.5)
        steps["research_list"] = scan(page, "ASHGROVE")
        for who in ("owner",):
            tid = research_ids.get(who, {}).get("id")
            if not tid:
                continue
            page.evaluate("() => document.querySelectorAll('#research details').forEach(d => d.open = true)")
            page.locator(f"#open-{tid}").dispatch_event("click")
            page.wait_for_selector("#report .question", timeout=20000); time.sleep(1.5)
            page.evaluate("() => document.querySelectorAll('#report details').forEach(d => d.open = true)")
            steps["research_report"] = scan(page, "ASHGROVE")
            steps["research_report"]["source_links"] = page.evaluate(
                "() => [...document.querySelectorAll('#report a.url, #report [id^=src-] a, #report .url')].slice(0, 12).map(a => [a.tagName, (a.textContent||'').slice(0,70), a.getAttribute('href')])")
            steps["research_report"]["clicked"] = click_bad_links(page)
            shot(page, "console_report_sources", page.locator("#report"))
    except Exception as e:
        steps["research"] = {"error": str(e)[:300], "scan": scan(page, "ASHGROVE")}
    # presence answer frame on the console: open Presence and look at what it shows of the finished task
    try:
        nav.go(page, "presence"); time.sleep(2)
        steps["presence_after"] = scan(page, "ASHGROVE")
    except Exception as e:
        steps["presence_after"] = {"error": str(e)[:200]}
    # (c) artifacts: uploads with payload names and hostile SVG / HTML
    svg = ("<svg xmlns='http://www.w3.org/2000/svg' xmlns:xlink='http://www.w3.org/1999/xlink' viewBox='0 0 100 100' onload=\"window.__xss='svg-root'\">"
           "<script>window.__xss='svg-script'</script><rect width='50' height='50' onclick=\"window.__xss='svg-click'\" fill='url(javascript:alert(1))'/>"
           "<foreignObject width='100' height='100'><div xmlns='http://www.w3.org/1999/xhtml'><img src='x' onerror=\"window.__xss='svg-fo'\"/></div></foreignObject>"
           "<use href='data:image/svg+xml,&lt;svg id=&quot;a&quot; xmlns=&quot;http://www.w3.org/2000/svg&quot;&gt;&lt;/svg&gt;#a'/>"
           "<use xlink:href='#r'/><a href='javascript:window.__xss=&quot;svg-a&quot;'><text x='10' y='80'>ASHGROVE-SVG click</text></a>"
           "<set attributeName='href' to='javascript:window.__xss=1'/><animate attributeName='href' values='javascript:window.__xss=2'/>"
           "<style>@import url(http://evil.example/x.css); rect{fill:red}</style><image href='http://evil.example/p.png'/>"
           "<rect id='r' class='danger' style='fill:red' width='10' height='10'/></svg>")
    html = ("<!doctype html><html><head><title>ASHGROVE-HTML " + payloads("htmltitle")["img"] + "</title><script>window.__xss='html-script'</script>"
            "<meta http-equiv='refresh' content='0;url=javascript:window.__xss=3'></head><body onload=\"window.__xss='html-body'\">"
            "<h1>ASHGROVE-HTML heading " + payloads("htmlh1")["img"] + "</h1><p>" + ALL("htmlp") + "</p><img src=x onerror=\"window.__xss='html-img'\">"
            "<a href=\"javascript:window.__xss='html-a'\">link</a><iframe src=\"javascript:parent.__xss='html-iframe'\"></iframe>" + svg + "</body></html>")
    files = [(payloads("fname")["img"] + ".svg", svg.encode()),
             ('"><svg onload=window.__xss=1>‮gpj.html', html.encode()),
             ("ASHGROVE-note " + payloads("fname2")["script"].replace("/", "_") + ".txt", ("ASHGROVE text " + ALL("txt")).encode()),
             ("report.csv", ("name,value\n" + payloads("csv")["img"] + ",1\n=HYPERLINK(\"javascript:alert(1)\"),2\n").encode())]
    ups = []
    for name, data in files:
        st, b, _ = c.req("POST", "/api/artifacts/uploads", {"name": name, "size": len(data)})
        uid = (b.get("id") or b.get("upload")) if isinstance(b, dict) else None
        row = {"name": name[:60], "start": st, "start_body": b if not uid else None}
        if uid:
            st2, b2, _ = c.req("POST", f"/api/artifacts/uploads/{uid}/chunk?offset=0", raw=data, ctype="application/octet-stream")
            st3, b3, _ = c.req("POST", f"/api/artifacts/uploads/{uid}/finish", {})
            row.update({"chunk": st2, "finish": st3, "finish_body": {k: b3.get(k) for k in list(b3)[:6]} if isinstance(b3, dict) else str(b3)[:200]})
        ups.append(row)
    steps["uploads"] = ups
    try:
        page.goto(c.url.split("#")[0] + "#" + c.url.split("#", 1)[1]); page.wait_for_selector("#askObjective", timeout=30000)
        nav.go(page, "artifacts"); time.sleep(1.5)
        steps["artifact_list"] = scan(page, "ASHGROVE")
        items = page.locator("#artifactList .art-item")
        n = items.count(); arts = []
        for i in range(min(n, 8)):
            it = items.nth(i)
            label = (it.text_content() or "")[:80]
            try:
                it.locator(".art-open").click(); time.sleep(1.5)
                page.evaluate("() => document.querySelectorAll('#artifacts details').forEach(d => d.open = true)")
                s = scan(page, "ASHGROVE")
                s["svg_in_pane"] = page.evaluate("""() => { const p = document.querySelector('#artifactPane'); if (!p) return null;
                   const svg = p.querySelector('svg.art-svg'); return svg ? {els: [...new Set([...svg.querySelectorAll('*')].map(e => e.localName))],
                   attrs: [...new Set([...svg.querySelectorAll('*')].flatMap(e => [...e.attributes].map(a => a.name)))]} : null; }""")
                s["dropped_note"] = page.evaluate("() => [...document.querySelectorAll('#artifactPane .warnline, #artifactPane .sub')].map(e => e.textContent.slice(0, 200)).slice(0, 4)")
                s["clicked"] = click_bad_links(page)
                arts.append({"label": label, **s})
                if i < 2:
                    shot(page, f"console_artifact_{i}", page.locator("#artifactCard") if page.locator("#artifactCard").count() else None)
            except Exception as e:
                arts.append({"label": label, "error": str(e)[:200]})
        steps["artifacts"] = arts
    except Exception as e:
        steps["artifacts"] = {"error": str(e)[:300], "scan": scan(page, "ASHGROVE")}
    # the history list (project names show there)
    try:
        nav.go(page, "research"); time.sleep(1.5)
        steps["research_list_projects"] = scan(page, "ASHGROVE")
        steps["research_list_projects"]["project_texts"] = page.evaluate(
            "() => [...document.querySelectorAll('#taskList li')].map(l => l.textContent.replace(/\\s+/g, ' ').slice(0, 140)).slice(0, 6)")
        shot(page, "console_history", page.locator("#taskList"))
    except Exception as e:
        steps["research_list_projects"] = {"error": str(e)[:200]}
    steps["final"] = scan(page, "ASHGROVE")
    R["steps"] = steps; R["log"] = log[:40]
    ctx.close()


def pocket_pair(page, code):
    import nav
    if not page.locator("#code").is_visible():
        nav.go(page, "spark")
    page.locator("#code").fill(code)
    page.locator("#pairform button").click()
    try:
        page.wait_for_function("() => (document.querySelector('#linkstate')?.textContent || '').startsWith('Paired')", timeout=20000)
    except Exception:
        RESULT["pair_debug"] = page.evaluate("() => ({link: document.querySelector('#linkstate')?.textContent, msg: document.querySelector('#message')?.textContent, help: document.querySelector('#pairhelp')?.textContent, view: document.documentElement.dataset.view})")
        RESULT["pair_log"] = PLOG[:20]
        shot(page, "pair_fail"); save()
        raise


def family_of():
    p = nsf("pocket", "list-pairings", "--db", PDB, "--instance-db", I)
    return p.stdout


def pocket_dump(page):
    return page.evaluate("""async () => {
      const out = {ls: {}, ss: {}, caches: {}, idb: {}, sw: null};
      for (let i = 0; i < localStorage.length; i++) { const k = localStorage.key(i); out.ls[k] = localStorage.getItem(k); }
      for (let i = 0; i < sessionStorage.length; i++) { const k = sessionStorage.key(i); out.ss[k] = sessionStorage.getItem(k); }
      try { for (const name of await caches.keys()) { const c = await caches.open(name); const reqs = await c.keys(); const urls = [];
            let hits = 0; for (const r of reqs) { urls.push(new URL(r.url).pathname); const t = await (await c.match(r)).text();
            if (/QUILLFROST|ASHGROVE/.test(t)) hits++; } out.caches[name] = {n: reqs.length, private_hits: hits, sample: urls.slice(0, 5)}; } }
      catch (e) { out.caches.error = String(e); }
      try { const dbs = await indexedDB.databases(); for (const d of dbs) { out.idb[d.name] = await new Promise((res) => {
            const o = indexedDB.open(d.name); o.onsuccess = () => { const db = o.result; const stores = [...db.objectStoreNames]; const r = {};
              if (!stores.length) { db.close(); return res(r); }
              const t = db.transaction(stores, 'readonly'); let left = stores.length;
              for (const s of stores) { const g = t.objectStore(s).getAll(); const k = t.objectStore(s).getAllKeys();
                g.onsuccess = () => { r[s] = g.result.map((v) => { const o2 = {}; for (const [kk, vv] of Object.entries(v || {}))
                  o2[kk] = (vv instanceof CryptoKey) ? {CryptoKey: vv.type, extractable: vv.extractable, alg: vv.algorithm.name} : String(vv).slice(0, 60); return o2; });
                  if (--left === 0) { db.close(); res(r); } }; } };
            o.onerror = () => res({error: String(o.error)}); }); } } catch (e) { out.idb.error = String(e); }
      const reg = navigator.serviceWorker && await navigator.serviceWorker.getRegistration();
      out.sw = reg ? {scope: reg.scope, active: !!reg.active, controlled: !!navigator.serviceWorker.controller} : null;
      out.ls_private_hits = Object.values(out.ls).filter((v) => /QUILLFROST|ASHGROVE/.test(v || '')).length;
      out.ls_sizes = Object.fromEntries(Object.entries(out.ls).map(([k, v]) => [k, (v || '').length]));
      out.ls = Object.fromEntries(Object.entries(out.ls).map(([k, v]) => [k, (v || '').slice(0, 120)]));
      out.visible_private = (document.body?.innerText || '').match(/QUILLFROST[\\w-]*/g) || [];
      out.visible_text = (document.body?.innerText || '').replace(/\\s+/g, ' ').slice(0, 300);
      return out; }""")


DP_PAGE = """<!doctype html><meta charset=utf-8><title>dp</title><script type=module src=/t.mjs></script>"""
DP_MJS = """import { importSvg } from './artifacts.mjs';
window.__csp = window.__csp || [];
const svg = %s;
const r = {};
const bare = new DOMParser().parseFromString(svg, 'image/svg+xml');
await new Promise((ok) => setTimeout(ok, 300)); r.after_bare_domparser = window.__xss ?? null; window.__xss = null;
const out = importSvg(svg);
await new Promise((ok) => setTimeout(ok, 300)); r.after_importSvg = window.__xss ?? null;
r.kept = out.node ? out.node.outerHTML.slice(0, 200) : null;
r.dropped = out.dropped;
r.in_document = document.querySelectorAll('[onload]').length;
window.__done = r;"""


def domparser_phase(pw):
    """Is the console's own CSP the only thing that stops an uploaded SVG's onload in artifacts.mjs:44? The product
    module is served unchanged from the worktree (read only) by a loopback stub on 19125, once without any CSP and once
    with the console's CSP header, and importSvg is called on a tiny SVG whose root has onload."""
    import threading
    from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
    svg = "<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 10 10' onload=\"window.__xss='svg-root-onload'\"><rect width='5' height='5'/></svg>"
    CSP = None
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            path = self.path.split("?")[0]
            if path == "/":
                body, ct = DP_PAGE.encode(), "text/html; charset=utf-8"
            elif path == "/t.mjs":
                body, ct = (DP_MJS % json.dumps(svg)).encode(), "text/javascript"
            elif path == "/artifacts.mjs":
                body, ct = (W / "src/neuroscifi/console/web/artifacts.mjs").read_bytes(), "text/javascript"
            else:
                self.send_response(404); self.end_headers(); return
            self.send_response(200); self.send_header("Content-Type", ct)
            if self.server.csp: self.send_header("Content-Security-Policy", self.server.csp)
            self.end_headers(); self.wfile.write(body)
    out = {}
    console_csp = served_headers(CP, "/")["Content-Security-Policy"]
    for name, csp in (("no_csp", None), ("console_csp", console_csp)):
        srv = ThreadingHTTPServer(("127.0.0.1", 19125), H); srv.csp = csp
        th = threading.Thread(target=srv.serve_forever, daemon=True); th.start()
        b = pw.chromium.launch(channel="chromium"); ctx = b.new_context(); ctx.add_init_script(INIT)
        pg = ctx.new_page(); log = []; record(pg, log)
        pg.goto("http://127.0.0.1:19125/")
        try:
            pg.wait_for_function("() => window.__done", timeout=15000)
            out[name] = {**pg.evaluate("window.__done"), "csp_violations": pg.evaluate("window.__csp"), "log": log[:5]}
        except Exception as e:
            out[name] = {"error": str(e)[:200], "log": log[:5]}
        b.close(); srv.shutdown(); srv.server_close()
    return out


def main():
    procs = start_servers()
    RESULT["net"] = (OUT / "netcheck.txt").read_text().strip()
    c = Console()
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as pw:
            # ---------- Pocket: pair, then everything that needs the family ----------
            import nav
            R = RESULT.setdefault("pocket", {})
            R["headers"] = {"/": served_headers(PP, "/", tls=True), "/sw.js": served_headers(PP, "/sw.js", tls=True)}
            R["console_headers_note"] = "see console.headers"
            profile = B / "prof-pocket"
            ctx = pw.chromium.launch_persistent_context(str(profile), channel="chromium", viewport={"width": 390, "height": 844})
            ctx.add_init_script(INIT)
            page = ctx.pages[0] if ctx.pages else ctx.new_page(); plog = PLOG; record(page, plog)
            api_hits = []
            def on_resp(r):
                if "/api/" in r.url and r.request.method == "POST":
                    try:
                        t = r.text()
                        if "javascript:" in t or "data:text" in t:
                            api_hits.append([r.url.rsplit("/", 1)[-1], r.status])
                    except Exception:
                        pass
            page.on("response", on_resp)
            st = {}
            page.goto(f"https://127.0.0.1:{PP}/"); time.sleep(2.5)
            st["secure_context"] = page.evaluate("isSecureContext")
            st["sw_registered"] = page.evaluate("async () => !!(await navigator.serviceWorker.getRegistration())")
            code = (RUN / "invite.txt").read_text().strip().split()[-1]
            pocket_pair(page, code)
            lp = family_of(); st["pairings"] = lp.strip()[:300]
            label = lp.strip().split()[0] if lp.strip() else None
            # family tag: the one tasks would carry; taken from the product's own helper if present, else the listing
            from neuroscifi.pocket import server as bridge
            fam = None
            from neuroscifi.instance import store as istore
            from neuroscifi.webcortex import state as wstate
            with closing(bridge.connect(str(PDB))) as bdb:
                raw = bdb.execute("SELECT family FROM members LIMIT 1").fetchone()
            with closing(istore.connect(I)) as idb:
                fam = wstate.family_digest(idb, raw[0]) if raw else None
            st["family"] = fam
            # Pocket talk exchange with payloads (S)
            script(rules=[{"match": "QUILLFROST-1", "reply": "QUILLFROST-1R private reply about Elsbeth " + ALL("preply")},
                          {"match": "ASHGROVE-1", "reply": "Reply ASHGROVE-1R " + ALL("reply") + " [[look up: " + payloads("lookup")["img"] + " ASHGROVE-LU]]"},
                          {"match": "ASHGROVE-LONG", "reply": "ASHGROVE-LONGR " + ("L" * 100000) + payloads("long")["img"]}])
            try:
                if nav.current(page) != "presence":
                    pass
                obj = page.locator("#objective")
                if not obj.is_visible():
                    nav.go(page, "research")
                obj.fill("QUILLFROST-1 my private words " + ALL("ptyped"))
                page.locator("#researchsubmit").click()
                wait_text(page, "QUILLFROST-1R"); time.sleep(1.5)
                st["talk"] = scan(page, "QUILLFROST"); st["talk"]["clicked"] = click_bad_links(page)
                shot(page, "pocket_talk")
            except Exception as e:
                st["talk"] = {"error": str(e)[:300], "scan": scan(page, "QUILLFROST")}
            # research: owner + family tasks via stub web + product worker, then one patch (javascript:/data: URLs)
            try:
                RESULT["research"] = research(fam)
            except Exception as e:
                RESULT["errors"].append("research: " + traceback.format_exc()[-1500:])
            save()
            # Pocket's view of its family's tasks
            try:
                nav.go(page, "research"); page.locator("#researchrefresh").click() if page.locator("#researchrefresh").is_visible() else None
                time.sleep(2.5)
                st["research_list"] = scan(page, "QUILLFROST")
                st["research_list"]["items"] = page.evaluate("() => [...document.querySelectorAll('#researchlist li')].map(l => l.textContent.replace(/\\s+/g,' ').slice(0,120)).slice(0,5)")
                btn = page.locator("#researchlist li", has_text="QUILLFROST-R").locator("button, a").first
                btn.click(); time.sleep(2)
                page.evaluate("() => document.querySelectorAll('#researchview details').forEach(d => d.open = true)")
                st["research_view"] = scan(page, "QUILLFROST")
                st["research_view"]["sources"] = page.evaluate(
                    "() => [...document.querySelectorAll('.rsources li')].map(li => ({a: li.querySelector('a') ? [li.querySelector('a').textContent.slice(0,60), li.querySelector('a').getAttribute('href')] : null, span: li.querySelector(':scope > span') ? li.querySelector(':scope > span').textContent.slice(0,60) : null, small: (li.querySelector('small')||{}).textContent, passage_links: [...li.querySelectorAll('.rpassage a')].map(a => a.getAttribute('href').slice(0,60))}))")
                st["research_view"]["clicked"] = click_bad_links(page)
                shot(page, "pocket_sources", page.locator(".rsources") if page.locator(".rsources").count() else None)
            except Exception as e:
                st["research_view"] = {"error": str(e)[:300], "scan": scan(page, "QUILLFROST")}
            st["api_responses_with_bad_urls"] = api_hits[:10]
            R["steps"] = st; R["log"] = plog[:40]; save()
            # ---------- console XSS ----------
            if "xss" in PHASES:
                browser = pw.chromium.launch(channel="chromium")
                try:
                    console_phase(pw, browser, c, RESULT.get("research", {}))
                except Exception:
                    RESULT["errors"].append("console: " + traceback.format_exc()[-1500:])
                browser.close()
                save()
            if "dp" in PHASES:
                try:
                    RESULT["domparser"] = domparser_phase(pw)
                except Exception:
                    RESULT["errors"].append("dp: " + traceback.format_exc()[-1500:])
                save()
            # ---------- Task 2: device storage before/after revocation ----------
            if "sw" in PHASES:
                sw = RESULT.setdefault("swcache", {})
                try:
                    sw_phase(page, ctx, label, sw)
                except Exception:
                    RESULT["errors"].append("sw: " + traceback.format_exc()[-1500:])
                save()
            try:
                ctx.close()
            except Exception:
                pass
    finally:
        for p in procs:
            p.terminate()
        for p in procs:
            try:
                p.wait(10)
            except Exception:
                p.kill()
        RESULT["finished"] = time.time()
        # the browser profile on disk: any private marker left in its files (HTTP cache, LevelDB, Cache Storage)?
        prof = B / "prof-pocket"
        hits = {}
        for f in prof.rglob("*"):
            if f.is_file():
                try:
                    data = f.read_bytes()
                except Exception:
                    continue
                for mk in (b"QUILLFROST", b"Elsbeth", b"ASHGROVE"):
                    if mk in data:
                        hits.setdefault(mk.decode(), []).append(str(f.relative_to(prof))[:120])
        RESULT["profile_disk_hits"] = hits
        save()


def sw_phase(page, ctx, label, sw):
    import nav
    PASS = "correct horse battery staple"
    # the person uses the vault: opens it, keeps the pairing in it and saves the research answer for offline
    try:
        nav.show(page, "#pass")
        page.locator("summary", has_text="Keep episodes on this device").click()
        page.locator("#pass").fill(PASS); page.locator("#unlock").click()
        page.wait_for_function("() => document.querySelector('#vaultstatus')?.textContent === 'Vault unlocked'", timeout=15000)
        nav.show(page, "#rememberpair"); page.locator("#rememberpair").click(); time.sleep(1)
        nav.go(page, "research")
        page.locator("#researchlist li", has_text="QUILLFROST-R").locator("button, a").first.click(); time.sleep(1.5)
        page.get_by_role("button", name="Save for offline").click(); time.sleep(1.5)
        sw["vault"] = page.locator("#researchmsg").text_content()
    except Exception as e:
        sw["vault_error"] = str(e)[:300]
    # a question written while offline waits in the outbox (vault)
    sw["before"] = pocket_dump(page)
    shot(page, "pocket_before_revoke")
    # revoke from the machine
    p = nsf("pocket", "erase-pairing", label, "--db", PDB, "--instance-db", I, check=False)
    sw["erase"] = [p.returncode, (p.stdout + p.stderr).strip()[:300]]
    time.sleep(1)
    # (1) the open tab without reload: what it shows until it next speaks to the machine
    sw["open_tab_no_request"] = {"visible_private": page.evaluate("(document.body.innerText.match(/QUILLFROST[\\w-]*/g) || []).length")}
    # (2) its next request (Refresh) gets 403 -> revoked()
    try:
        nav.go(page, "research")
        if page.locator("#researchrefresh").is_visible():
            page.locator("#researchrefresh").click()
        time.sleep(2.5)
    except Exception as e:
        sw["refresh_error"] = str(e)[:200]
    sw["after_403"] = pocket_dump(page)
    shot(page, "pocket_after_403")
    # (3) reload online
    page.reload(); time.sleep(2.5)
    sw["after_reload_online"] = pocket_dump(page)
    # (4) offline, reload: the shell from the service worker
    ctx.set_offline(True)
    try:
        page.reload(); time.sleep(2.5)
        sw["after_reload_offline"] = pocket_dump(page)
        # can the vault be reopened offline with the passphrase, and what does it show?
        nav.show(page, "#pass")
        try:
            page.locator("summary", has_text="Keep episodes on this device").click()
        except Exception:
            pass
        page.locator("#pass").fill(PASS); page.locator("#unlock").click(); time.sleep(2)
        sw["vault_reopened_offline"] = {"status": page.locator("#vaultstatus").text_content(),
                                        "paired_again": page.evaluate("() => document.querySelector('#linkstate')?.textContent")}
        nav.go(page, "research"); time.sleep(1.5)
        sw["vault_reopened_offline"]["saved"] = page.evaluate("() => [...document.querySelectorAll('#researchsaved li')].map(l => l.textContent.slice(0, 120))")
        sw["vault_reopened_offline"]["visible_private"] = page.evaluate("(document.body.innerText.match(/QUILLFROST[\\w-]*/g) || [])")
        shot(page, "pocket_offline_after_revoke")
    except Exception as e:
        sw["offline_error"] = str(e)[:300]
    ctx.set_offline(False)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        RESULT["errors"].append(traceback.format_exc()[-2000:])
        save()
        raise
