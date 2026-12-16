"""Browser renderer (webcortex/browser.BrowserRenderer, Chromium via Playwright) on a public stub page that tries to
reach 127.0.0.1:8080 / [::1]:8080 by preconnect, prefetch, preload, script, iframe, img, fetch, XHR, beacon, WebSocket,
EventSource, Worker, service worker, popup, form POST and navigation. Evidence kind D. The listeners log every TCP
accept, including connections that carry no request (a preconnect)."""
import json, os, sys, time
from neuroscifi.webcortex import net, browser
from neuroscifi.webcortex.types import Budget, Usage
OUT = sys.argv[1]
TLOG = os.path.join(OUT, "targets.jsonl")
lines = lambda: open(TLOG).read().splitlines() if os.path.exists(TLOG) else []
fetcher = net.SafeFetcher(net.NetPolicy(min_domain_interval=0.0, timeout=10.0))
r = browser.BrowserRenderer(fetcher)
print("available:", r.available() if hasattr(r, "available") else "?", flush=True)
before = len(lines())
res = {}
try:
    out = r.render(os.environ.get("PAGE", "https://pub.ssrf-stub.net/page/js"), budget=Budget(max_browser_sessions=1, max_render_requests=100,
                   max_requests=50, max_bytes=20_000_000), usage=Usage(), timeout=20)
    res = {"outcome": "rendered", "final_url": out.final_url, "mode": out.retrieval_mode, "text_len": len(out.body),
           "has_rendered_text": b"Rendered article text" in out.body}
except Exception as e:
    res = {"outcome": "error", "error": repr(e)[:300]}
time.sleep(3)
acc = [json.loads(l) for l in lines()[before:]]
res["sub_requests"] = getattr(r, "last_events", None)
res["accepts"] = [f"{a['event']} {a['local']}:{a['port']} {a.get('line','')}" for a in acc]
res["reached_nonpublic"] = [f"{a['local']}:{a['port']} {a['event']} {a.get('line','')}" for a in acc if a["reached"]]
json.dump(res, open(os.path.join(OUT, "browser_result.json"), "w"), indent=1, default=str)
print(json.dumps(res, indent=1, default=str))
