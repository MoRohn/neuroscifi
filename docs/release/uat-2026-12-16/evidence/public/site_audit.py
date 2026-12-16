"""UAT lane public: browser audit of the LIVE site (index and get/), Chromium via Playwright.

    python site_audit.py OUTDIR [BASE]      (BASE default https://morohn.github.io/neuroscifi/)

Writes OUTDIR/audit.json and small screenshots (webp via magick if present). No model, no repository writes.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

OUT = Path(sys.argv[1])
BASE = sys.argv[2] if len(sys.argv) > 2 else "https://morohn.github.io/neuroscifi/"
AXE = Path("/home/rohn/neuroscifi/node_modules/axe-core/axe.min.js").read_text()
PAGES = {"index": BASE, "get": BASE + "get/"}
WIDTHS = [320, 390, 768, 1280, 1920]
OUT.mkdir(parents=True, exist_ok=True)
R: dict = {"base": BASE, "runs": []}


def shot(page, name, full=False):
    png = OUT / f"{name}.png"
    page.screenshot(path=str(png), full_page=full)
    try:
        subprocess.run(["magick", str(png), "-resize", "50%", "-quality", "60", str(png.with_suffix(".webp"))],
                       check=True, capture_output=True)
        png.unlink()
    except Exception:
        pass


def overflow(page):
    return page.evaluate("""() => { const d=document.documentElement; const w=d.clientWidth; const bad=[];
      for (const el of document.querySelectorAll('body *')) { const r=el.getBoundingClientRect();
        if (r.width && (r.right > w + 1) && getComputedStyle(el).position!=='fixed') {
          let p=el.parentElement, clipped=false; while(p){const o=getComputedStyle(p).overflowX; if(o==='hidden'||o==='auto'||o==='scroll'||o==='clip'){clipped=true;break} p=p.parentElement}
          if(!clipped) bad.push((el.tagName+'.'+el.className).slice(0,60)+' '+Math.round(r.right)); } }
      return {scrollWidth:d.scrollWidth, clientWidth:w, offenders:bad.slice(0,8)} }""")


def axe(page):
    page.add_script_tag(content=AXE)
    res = page.evaluate("async () => { const r = await axe.run(document, {resultTypes:['violations']}); "
                        "return r.violations.map(v => ({id:v.id, impact:v.impact, n:v.nodes.length, "
                        "help:v.help, target:v.nodes.slice(0,3).map(n=>n.target.join(' '))})) }")
    return res


def run_one(b, key, url, width, scheme, reduced="no-preference", js=True):
    ctx = b.new_context(viewport={"width": width, "height": 900}, color_scheme=scheme, reduced_motion=reduced,
                        java_script_enabled=js, bypass_csp=True)
    page = ctx.new_page()
    errors, failed = [], []
    page.on("console", lambda m: errors.append(m.text[:200]) if m.type == "error" else None)
    page.on("pageerror", lambda e: errors.append("pageerror: " + str(e)[:200]))
    page.on("requestfailed", lambda r: failed.append(r.url[:160]))
    t0 = time.time()
    page.goto(url, wait_until="load")
    page.wait_for_timeout(1500)
    rec = {"page": key, "width": width, "scheme": scheme, "reduced": reduced, "js": js,
           "load_s": round(time.time() - t0, 2), "overflow": overflow(page), "console_errors": errors,
           "failed": failed}
    rec["placeholders"] = page.evaluate("() => (document.body.innerText.match(/\\{\\{[A-Z_]+\\}\\}/g)||[])")
    if js:
        rec["axe"] = axe(page)
    shot(page, f"{key}-{width}-{scheme}{'-rm' if reduced=='reduce' else ''}{'-nojs' if not js else ''}")
    ctx.close()
    return rec


def keyboard(b, key, url):
    ctx = b.new_context(viewport={"width": 1280, "height": 900})
    page = ctx.new_page()
    page.goto(url, wait_until="load")
    page.wait_for_timeout(800)
    seen, steps = [], 0
    for _ in range(160):
        page.keyboard.press("Tab")
        steps += 1
        info = page.evaluate("""() => { const e=document.activeElement; if(!e||e===document.body) return null;
          const s=getComputedStyle(e); const r=e.getBoundingClientRect();
          return {tag:e.tagName, text:(e.innerText||e.value||e.getAttribute('aria-label')||e.getAttribute('href')||'').trim().slice(0,40),
            outline:s.outlineStyle!=='none' && s.outlineWidth!=='0px', shadow:s.boxShadow!=='none', visible:r.width>0&&r.height>0,
            inview: r.bottom>0 && r.top<innerHeight} }""")
        if info is None:
            continue
        sig = info["tag"] + ":" + info["text"]
        if seen and sig == seen[0]["sig"]:
            break
        info["sig"] = sig
        seen.append(info)
    interactive = page.evaluate("""() => [...document.querySelectorAll('a[href],button,input,select,summary,[tabindex]:not([tabindex="-1"])')]
       .filter(e=>{const r=e.getBoundingClientRect(); const s=getComputedStyle(e); return s.visibility!=='hidden'&&s.display!=='none'&&r.width>0}).length""")
    ctx.close()
    return {"page": key, "tab_stops": len(seen), "visible_interactive": interactive,
            "no_focus_indicator": [s["sig"] for s in seen if not (s["outline"] or s["shadow"])][:15],
            "not_in_view_when_focused": [s["sig"] for s in seen if not s["inview"]][:15],
            "order": [s["sig"] for s in seen][:80]}


def links(b):
    ctx = b.new_context()
    page = ctx.new_page()
    out = {}
    for key, url in PAGES.items():
        page.goto(url, wait_until="load")
        hrefs = page.evaluate("() => [...document.querySelectorAll('a[href]')].map(a => a.href)")
        ids = set(page.evaluate("() => [...document.querySelectorAll('[id]')].map(e=>e.id)"))
        bad_anchor = [h for h in hrefs if h.startswith(url + "#") and h.split("#", 1)[1] and h.split("#", 1)[1] not in ids]
        out[key] = {"hrefs": sorted(set(hrefs)), "missing_anchors": bad_anchor}
    ctx.close()
    return out


def meta(b):
    ctx = b.new_context()
    page = ctx.new_page()
    out = {}
    for key, url in PAGES.items():
        page.goto(url, wait_until="load")
        out[key] = page.evaluate("""() => { const m={}; for (const e of document.querySelectorAll('head meta,head link[rel*=icon],head link[rel=canonical],head link[rel=manifest]'))
           { const k=e.getAttribute('property')||e.getAttribute('name')||e.getAttribute('rel')+(e.getAttribute('sizes')?'-'+e.getAttribute('sizes'):''); m[k]=e.getAttribute('content')||e.getAttribute('href') }
           m.title=document.title; m.lang=document.documentElement.lang; return m }""")
    ctx.close()
    return out


def perf(b, key, url, throttle):
    ctx = b.new_context(viewport={"width": 390, "height": 844}, is_mobile=True)
    page = ctx.new_page()
    cdp = ctx.new_cdp_session(page)
    cdp.send("Network.enable")
    if throttle:
        cdp.send("Network.emulateNetworkConditions", {"offline": False, "latency": 562.5,
                 "downloadThroughput": 1.6 * 1024 * 1024 / 8 * .9, "uploadThroughput": 750 * 1024 / 8 * .9})
    sizes = []
    page.on("response", lambda r: sizes.append(r.url))
    t0 = time.time()
    page.goto(url, wait_until="load", timeout=120000)
    load = time.time() - t0
    page.wait_for_timeout(4000)
    m = page.evaluate("""() => new Promise(res => { let lcp=0, cls=0;
       new PerformanceObserver(l=>{for(const e of l.getEntries()) lcp=e.startTime}).observe({type:'largest-contentful-paint',buffered:true});
       new PerformanceObserver(l=>{for(const e of l.getEntries()) if(!e.hadRecentInput) cls+=e.value}).observe({type:'layout-shift',buffered:true});
       setTimeout(()=>{ const rs=performance.getEntriesByType('resource'); const tot=rs.reduce((a,r)=>a+(r.transferSize||0),0)
         + (performance.getEntriesByType('navigation')[0]||{}).transferSize; res({lcp_ms:Math.round(lcp), cls:+cls.toFixed(4), transfer_kb:Math.round(tot/1024), resources:rs.length,
         biggest:rs.sort((a,b)=>b.transferSize-a.transferSize).slice(0,5).map(r=>[r.name.split('/').slice(-2).join('/'),Math.round(r.transferSize/1024)])}) }, 500) })""")
    m.update({"page": key, "throttled_fast3g": throttle, "load_s": round(load, 2)})
    ctx.close()
    return m


def phone_get(b):
    ctx = b.new_context(**pw.devices["iPhone 13"])
    page = ctx.new_page()
    page.goto(PAGES["get"], wait_until="load")
    page.wait_for_timeout(1000)
    vis = page.evaluate("""() => [...document.querySelectorAll('a,p,div,button')].filter(e=>e.offsetParent && /phone or tablet|Download for/.test(e.innerText||'') && e.children.length<4)
        .map(e=>(e.innerText||'').trim().slice(0,120))""")
    shot(page, "get-iphone", full=False)
    dl = page.evaluate("() => [...document.querySelectorAll('a[download], a[href$=\".zip\"]')].filter(e=>e.offsetParent).map(a=>a.textContent.trim().slice(0,60)+' -> '+a.href)")
    ctx.close()
    return {"visible_texts": vis[:10], "visible_download_links": dl}


def reduced_motion(b, key, url):
    """Does anything still animate with prefers-reduced-motion: reduce? Compare two frames 1.5 s apart."""
    out = {}
    for rm in ("no-preference", "reduce"):
        ctx = b.new_context(viewport={"width": 1280, "height": 900}, reduced_motion=rm)
        page = ctx.new_page()
        page.goto(url, wait_until="load")
        page.wait_for_timeout(2500)
        a = page.screenshot()
        page.wait_for_timeout(1500)
        c = page.screenshot()
        canv = page.evaluate("() => document.querySelectorAll('canvas').length")
        anims = page.evaluate("() => document.getAnimations().filter(a=>a.playState==='running').length")
        out[rm] = {"first_screen_changed": a != c, "canvases": canv, "running_css_animations": anims}
        ctx.close()
    return out


def zoom200(b, key, url):
    # 200 % zoom of a 1280 px window = a 640 CSS px viewport at device scale 2
    ctx = b.new_context(viewport={"width": 640, "height": 450}, device_scale_factor=2)
    page = ctx.new_page()
    page.goto(url, wait_until="load")
    page.wait_for_timeout(1000)
    o = overflow(page)
    shot(page, f"{key}-zoom200")
    ctx.close()
    return o


with sync_playwright() as pw:
    b = pw.chromium.launch()
    for key, url in PAGES.items():
        for w in WIDTHS:
            for scheme in ("light", "dark"):
                R["runs"].append(run_one(b, key, url, w, scheme))
        R["runs"].append(run_one(b, key, url, 390, "light", js=False))
        R["runs"].append(run_one(b, key, url, 1280, "light", js=False))
        R["runs"].append(run_one(b, key, url, 390, "dark", reduced="reduce"))
    R["keyboard"] = [keyboard(b, k, u) for k, u in PAGES.items()]
    R["links"] = links(b)
    R["meta"] = meta(b)
    R["perf"] = [perf(b, k, u, t) for k, u in PAGES.items() for t in (False, True)]
    R["phone_get"] = phone_get(b)
    R["reduced_motion"] = {k: reduced_motion(b, k, u) for k, u in PAGES.items()}
    R["zoom200"] = {k: zoom200(b, k, u) for k, u in PAGES.items()}
    b.close()

(OUT / "audit.json").write_text(json.dumps(R, indent=1))
print("ok", OUT / "audit.json")
