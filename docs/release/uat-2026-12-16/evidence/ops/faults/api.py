"""tiny console API client for the fault matrix: api.py METHOD PATH [JSON] -> prints code, seconds, body"""
import json, sys, time, urllib.request, urllib.error, os
UATI = os.environ.get("UATI", "/tmp/claude-1000/uat/ops/i/fault1")
URL = open(f"{UATI}/home/.local/share/neuroscifi/individual.console.url").read().strip()
BASE, TOKEN = URL.split("/#token=")[0], URL.split("#token=")[1]
def api(method, path, body=None, timeout=60):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, method=method, headers={
        "Authorization": f"Bearer {TOKEN}", "Content-Type": "application/json"})
    t = time.time()
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw, code = r.read(), r.status
    except urllib.error.HTTPError as e:
        raw, code = e.read(), e.code
    except Exception as e:
        return -1, round(time.time() - t, 2), f"{type(e).__name__}: {e}"
    try:
        out = json.loads(raw or b"null")
    except ValueError:
        out = raw[:500].decode(errors="replace")
    return code, round(time.time() - t, 2), out
if __name__ == "__main__":
    b = json.loads(sys.argv[3]) if len(sys.argv) > 3 else None
    c, s, o = api(sys.argv[1], sys.argv[2], b)
    print(c, s); print(json.dumps(o, indent=1, ensure_ascii=False)[:4000])
