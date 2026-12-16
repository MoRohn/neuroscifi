"""Lane `mind`: drive the product only through what a person uses: the console's HTTP API as its page calls it,
`nsf talk`, `nsf web ask`, and Pocket's API (plain HTTP on loopback) for a paired device.

Nothing here imports product code; every call is HTTP or a subprocess of the `nsf` command.
"""
import json
import os
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

M = Path("/tmp/claude-1000/uat/mind")
PY = "/home/rohn/neuroscifi/.venv/bin/python"
SRC = "/home/rohn/neuroscifi/.claude/worktrees/uat/src"
EVID = Path(__file__).resolve().parent.parent
RAW = EVID / "raw"


def env(home=None, db=None, extra=None):
    home = Path(home or M / "h")
    e = dict(os.environ)
    e.update({"HOME": str(home), "XDG_CONFIG_HOME": f"{home}/.config", "XDG_DATA_HOME": f"{home}/.local/share",
              "XDG_STATE_HOME": f"{home}/.local/state", "XDG_CACHE_HOME": f"{home}/.cache", "TMPDIR": str(M / "t"),
              "PYTHONPATH": SRC, "NSF_DB": str(db or M / "ind.sqlite")})
    e.update(extra or {})
    return e


def nsf(args, *, db=None, home=None, timeout=600, shift=0.0, stdin=None):
    """Run `nsf ARGS`; shift (seconds) runs it through shifted.py (time.time + shift) to stand for a later day."""
    cmd = [PY, str(EVID / "scripts" / "shifted.py"), str(shift)] if shift else [PY, "-m", "neuroscifi.cli"]
    t0 = time.monotonic()
    p = subprocess.run(cmd + list(args), env=env(home, db), capture_output=True, text=True, timeout=timeout,
                       input=stdin)
    return {"rc": p.returncode, "out": p.stdout, "err": p.stderr[-2000:], "secs": round(time.monotonic() - t0, 2)}


def talk(text, **kw):
    r = nsf(["talk", text, "--json"], **kw)
    try:
        r["json"] = json.loads(r["out"])
    except ValueError:
        r["json"] = None
    return r


class Console:
    def __init__(self, url_file=M / "console.url"):
        url = Path(url_file).read_text().strip()
        # http://127.0.0.1:PORT/#token=XYZ (or ?token=)
        base, _, frag = url.partition("#")
        self.base = base.rstrip("/")
        tok = frag.split("token=", 1)[1] if "token=" in frag else url.split("token=", 1)[1]
        self.token = tok.split("&")[0]
        self.previous = None

    def call(self, method, path, body=None, timeout=300):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Authorization": "Bearer " + self.token,
                                              **({"Content-Type": "application/json"} if data else {})})
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                out = json.loads(r.read() or b"null")
                code = r.status
        except urllib.error.HTTPError as e:
            try:
                out = json.loads(e.read() or b"null")
            except ValueError:
                out = None
            code = e.code
        return code, out, round(time.monotonic() - t0, 3)

    def ask(self, text, route=None, disclose=False):
        """The ask box: POST /api/web/tasks with the page's body (ask-console.mjs requestBody)."""
        body = {"objective": text, "mode": "auto"}
        if disclose:
            body["authorization"] = "owner-approved-disclosure"
        if self.previous:
            body["previous"] = self.previous
        if route:
            body["route"] = route
        code, out, secs = self.call("POST", "/api/web/tasks", body)
        if code == 200 and isinstance(out, dict) and out.get("objective") and out.get("kind") != "talk":
            self.previous = out["objective"]                 # console.js accepted(t): web.previous = t.objective
        return {"code": code, "out": out, "secs": secs}

    def task(self, tid):
        return self.call("GET", f"/api/web/tasks/{tid}")[1]

    def wait(self, tid, limit=420, every=1.0):
        """Poll the task as the page does; times of first visible progress and of the end (seconds from now)."""
        t0, first, seen, last = time.monotonic(), None, None, None
        while time.monotonic() - t0 < limit:
            t = self.task(tid)
            last = t
            if isinstance(t, dict):
                st = t.get("status")
                prog = [e for e in (t.get("progress") or []) if e.get("kind") != "submitted"]
                if first is None and (st not in ("queued", None) or prog):
                    first = round(time.monotonic() - t0, 2)
                    seen = {"status": st, "event": prog[0] if prog else None}
                if st in ("completed", "partial", "failed", "cancelled") or t.get("proposed"):
                    return {"task": t, "first": first, "first_seen": seen, "end": round(time.monotonic() - t0, 2)}
            time.sleep(every)
        return {"task": last, "first": first, "first_seen": seen, "end": None, "timeout": True}


class Pocket:
    """A paired device over Pocket's API (plain HTTP on loopback; a phone uses the same routes over HTTPS)."""

    def __init__(self, base, key=None):
        self.base, self.key = base.rstrip("/"), key

    def post(self, route, body, timeout=300):
        data = json.dumps(body).encode()
        h = {"Content-Type": "application/json", "X-NSF-Nonce": uuid.uuid4().hex}
        if self.key:
            h["Authorization"] = "Bearer " + self.key
        req = urllib.request.Request(f"{self.base}/api/{route}", data=data, method="POST", headers=h)
        t0 = time.monotonic()
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.status, json.loads(r.read() or b"null"), round(time.monotonic() - t0, 3)
        except (ConnectionError, OSError) as e:
            if not isinstance(e, urllib.error.HTTPError):
                return 0, {"error": f"connection: {type(e).__name__}"}, round(time.monotonic() - t0, 3)
            raw = e.read()
            try:
                return e.code, json.loads(raw or b"null"), round(time.monotonic() - t0, 3)
            except ValueError:
                return e.code, None, round(time.monotonic() - t0, 3)

    def pair(self, code):
        c, out, _ = self.post("pair", {"code": code})
        if c == 201:
            self.key = out["key"]
        return c, out

    def ask(self, text):
        return self.post("research_submit", {"objective": text, "request": str(uuid.uuid4())})


def log(name, rec):
    RAW.mkdir(parents=True, exist_ok=True)
    with open(RAW / f"{name}.jsonl", "a") as f:
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")


def compact(out):
    """The parts of a console answer worth keeping."""
    if not isinstance(out, dict):
        return out
    keep = ("kind", "said", "label", "look_up", "turn", "situation", "learned", "id", "status", "mode", "objective",
            "clarify", "refused", "kinds", "error", "note", "answer", "topic", "replayed", "resolved_followup")
    return {k: out[k] for k in keep if k in out}


# ---- individuals configured as `nsf setup` configures them (search through the lane's counting proxy) -------------

KEY = "/home/rohn/.config/neuroscifi/inference/api_key"
MEMKEY = "/home/rohn/.config/neuroscifi/memory/api_key"


def make_individual(db):
    """nsf init, then the settings setup writes: web + Pocket research on, search, the local model (background
    priority 10, as setup sets for vLLM), memory by meaning (embedding + reranker), autonomy on, files step."""
    db = str(db)
    steps = [["init", "--db", db],
             ["web", "config", "--db", db, "--enable", "--pocket-research", "--set", 'searxng_url="http://127.0.0.1:18761"'],
             ["llm", "config", "--db", db, "--url", "http://127.0.0.1:8811/v1", "--model", "qwen3-30b-a3b-instruct-2507-fp8",
              "--key-file", KEY, "--set", "background_priority=10"],
             ["web", "memory", "config", "--db", db, "--enable", "--embed-url", "http://127.0.0.1:18441/v1", "--embed-model",
              "qwen3-embedding-0.6b", "--rerank-url", "http://127.0.0.1:18442/v1", "--rerank-model", "qwen3-reranker-0.6b",
              "--key-file", MEMKEY],
             ["web", "autonomy", "enable", "--db", db],
             ["config", "--db", db, "--console-artifact-upload", "on", "--form-learning", "record"]]
    for s in steps:
        r = nsf(s, db=db)
        if r["rc"] != 0:
            raise RuntimeError(f"{s[:3]}: {r['err'][-400:]}")


class Proc:
    """A background `nsf` process (console, worker, pocket), optionally on a shifted clock."""

    def __init__(self, args, *, db=None, shift=0.0, name="proc"):
        cmd = [PY, str(EVID / "scripts" / "shifted.py"), str(shift)] if shift else [PY, "-m", "neuroscifi.cli"]
        self.out = open(M / f"{name}.out", "a")
        self.p = subprocess.Popen(cmd + list(args), env=env(db=db), stdout=self.out, stderr=subprocess.STDOUT)

    def stop(self):
        if self.p.poll() is None:
            self.p.terminate()
            try:
                self.p.wait(20)
            except subprocess.TimeoutExpired:
                self.p.kill()
        self.out.close()


def console(db, port, shift=0.0, name="console"):
    url = M / f"{name}.url"
    url.unlink(missing_ok=True)
    proc = Proc(["console", "--db", str(db), "--port", str(port), "--url-file", str(url)], db=db, shift=shift, name=name)
    for _ in range(100):
        if url.exists() and url.read_text().strip():
            break
        time.sleep(0.2)
    return proc, Console(url)
