"""Host-side proof that the containerised WebKit server (scripts/ui/webkit_runtime.sh) can drive pages on the machine.

Serves a throwaway page from http.server on the host's 127.0.0.1 (ephemeral port), connects to the WebKit server,
checks the user agent, takes screenshots at 390x844 and 1440x900 in light and dark, registers a trivial service
worker, and prints what it found. Exits non-zero on any failure.

    .omc/bin/capped timeout 300 .venv/bin/python scripts/ui/webkit_probe.py --out <folder> [--endpoint ws://...]
"""
import argparse
import functools
import json
import os
import sys
import tempfile
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>webkit probe</title><style>
:root { color-scheme: light dark; }
body { margin: 0; font: 16px system-ui, sans-serif; background: #f4f4f4; color: #111; }
@media (prefers-color-scheme: dark) { body { background: #111; color: #eee; } }
main { padding: 24px; } .box { width: 50vw; height: 120px; border: 2px solid currentColor; border-radius: 16px; }
</style></head><body><main><h1>WebKit probe</h1><p id="ua"></p><div class="box"></div></main>
<script>document.getElementById("ua").textContent = navigator.userAgent;</script></body></html>
"""
WORKER = "self.addEventListener('install', () => self.skipWaiting());\n"
REGISTER = """async () => {
  if (!('serviceWorker' in navigator)) return {accepted: false, reason: 'navigator.serviceWorker is absent'};
  try {
    const reg = await navigator.serviceWorker.register('/sw.js');
    await navigator.serviceWorker.ready;
    return {accepted: true, scope: reg.scope, secure: window.isSecureContext};
  } catch (e) { return {accepted: false, reason: String(e), secure: window.isSecureContext}; }
}"""


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--endpoint", default=os.environ.get("NSF_WEBKIT_WS", "ws://127.0.0.1:29317/"))
    ap.add_argument("--out", required=True, type=Path, help="folder for the screenshots")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    failures, report = [], {"endpoint": args.endpoint}

    with tempfile.TemporaryDirectory(dir=args.out) as site:
        Path(site, "index.html").write_text(PAGE)
        Path(site, "sw.js").write_text(WORKER)
        server = ThreadingHTTPServer(("127.0.0.1", 0), functools.partial(Quiet, directory=site))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{server.server_port}/"
        report["page"] = url
        try:
            with sync_playwright() as pw:
                t0 = time.perf_counter()
                browser = pw.webkit.connect(args.endpoint, timeout=30_000)
                report["connect_ms"] = round((time.perf_counter() - t0) * 1000)
                report["webkit_version"] = browser.version
                try:
                    for scheme in ("light", "dark"):
                        for w, h in ((390, 844), (1440, 900)):
                            ctx = browser.new_context(viewport={"width": w, "height": h}, color_scheme=scheme)
                            page = ctx.new_page()
                            errors = []
                            page.on("pageerror", lambda e, errors=errors: errors.append(str(e)))
                            t0 = time.perf_counter()
                            page.goto(url, wait_until="load")
                            report.setdefault("page_load_ms", []).append(round((time.perf_counter() - t0) * 1000))
                            ua = page.evaluate("navigator.userAgent")
                            report["user_agent"] = ua
                            if "AppleWebKit" not in ua or "Safari" not in ua:
                                failures.append(f"user agent lacks AppleWebKit/Safari: {ua}")
                            dark = page.evaluate("matchMedia('(prefers-color-scheme: dark)').matches")
                            if dark != (scheme == "dark"):
                                failures.append(f"{scheme}: prefers-color-scheme dark={dark}")
                            size = page.evaluate("[innerWidth, innerHeight]")
                            if size != [w, h]:
                                failures.append(f"viewport {w}x{h} reported as {size}")
                            shot = args.out / f"webkit-probe-{w}x{h}-{scheme}.png"
                            page.screenshot(path=str(shot))
                            report.setdefault("screenshots", []).append(str(shot))
                            failures.extend(f"{scheme} {w}x{h}: page error {e}" for e in errors)
                            ctx.close()
                    ctx = browser.new_context()
                    page = ctx.new_page()
                    page.goto(url)
                    report["service_worker"] = page.evaluate(REGISTER)
                    ctx.close()
                finally:
                    browser.close()
        except Exception as e:  # report any failure plainly, then exit non-zero
            failures.append(f"{type(e).__name__}: {e}")
        finally:
            server.shutdown()
            server.server_close()

    report["failures"] = failures
    print(json.dumps(report, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
