#!/usr/bin/env python3
"""Speech synthesis on a Mac (package MS-22): the steps the macOS runner takes, one command each, through the same
code a Mac's setup will call (src/neuroscifi/machine/darwin/tts.py). Each prints one JSON object and exits 0 when it did
what it says.

  tts_ci.py fetch            the Kokoro files into the models folder (the catalog's, sha256-checked) and the venv
  tts_ci.py start [--device cpu|mps]  write the settings and the agent, start the agent through launchd, wait for ready
  tts_ci.py probe --out FILE the contract rows V3-V5, X1, X2 and X5 of speech synthesis, from the product's own probe
  tts_ci.py refused          with the agent running: a Kokoro file moved away and the agent started again; each
                             connection to 18432 must be closed at once and the log must not grow (no start per
                             connection); the file put back, the server must come back ready (MS-26 review)
  tts_ci.py status | stop

Run inside the app's environment (`.venv/bin/python deploy/macos/voice/tts_ci.py ...`), on a Mac only."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

REPO = Path(__file__).resolve().parents[3]
ROWS = ("V3", "V4", "V5", "X1", "X2", "X5")
KOKORO = "kokoro-82m"


def _run(argv, timeout):
    return subprocess.run(argv, capture_output=True, text=True, timeout=timeout)


def _runner(home=None):
    from neuroscifi.machine import providers
    from neuroscifi.machine.darwin.launchd import Launchd
    from neuroscifi.machine.darwin.tts import TtsServer
    found = [p for p in providers.read(REPO / "deploy" / "macos" / "providers.json")["voice"]
             if p.id == "kokoro-tts-cpu-mps"]
    return TtsServer(found[0], repo=REPO, supervision=Launchd(home=home))


def _where(home):
    from neuroscifi.stack import weights
    return {"model": weights.models_root() / KOKORO, "key_file": Path(home) / ".config" / "neuroscifi" / "voice" / "api_key",
            "files": weights.catalog()[KOKORO]["files"]}


def fetch(home) -> dict:
    from neuroscifi.stack import weights
    tts = _runner(home)
    got = weights.download(KOKORO)
    why = tts.install_runtime(home, run=_run, which=lambda name: __import__("shutil").which(name))
    return {"weights": got, "venv": why or "done", "ok": why is None}


def start(home, device) -> dict:
    tts = _runner(home)
    done = tts.configure(home, _where(home), run=_run, override=device)
    started = tts.start(run=_run)
    if not started["ok"]:
        return {"ok": False, "detail": started["detail"], "step": done["step"].name}
    waited = time.time()
    while time.time() - waited < tts.START_WINDOW:
        state = tts.state(home)
        if state["ready"] or state["refused"]:
            break
        time.sleep(3)
    return {"ok": bool(state["ready"]), "step": done["step"].name, "why": done["why"], "metal": done["metal"],
            "seconds": round(time.time() - waited, 1), "state": {k: str(v) for k, v in state.items()}}


def _connect(port) -> dict:
    """One connection that asks for /health: what came back (nothing, when it was closed at once) and how fast."""
    started = time.monotonic()
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=10) as conn:
            conn.sendall(b"GET /health HTTP/1.0\r\nHost: 127.0.0.1:%d\r\n\r\n" % port)
            got = conn.recv(200)
        outcome = "closed" if got == b"" else "answered"
    except ConnectionRefusedError:
        outcome = "refused"
    except ConnectionResetError:
        outcome = "reset"
    except OSError as error:                    # a timeout: the connection waited, which must not happen
        outcome = f"failed: {type(error).__name__}"
    return {"outcome": outcome, "seconds": round(time.monotonic() - started, 3)}


def refused(home) -> dict:
    from neuroscifi.machine.darwin.tts import PART
    tts = _runner(home)
    where = _where(home)
    log = tts.supervision.logs_dir() / f"{PART}.log"
    item = min(where["files"], key=lambda f: f["size"])
    path = Path(where["model"]) / item["path"]
    aside = path.with_name(path.name + ".aside")
    out = {"file": item["path"], "stop": tts.stop(run=_run)["detail"]}
    waited = time.time()                        # bootout returns before launchd has let the agent go: a start
    while time.time() - waited < 60 and tts.supervision.loaded(tts.label(), run=_run) is not False:
        time.sleep(1)                           # meanwhile is a kickstart of the agent on its way out (the runner)
    out["unloaded_after"] = round(time.time() - waited, 1)
    path.rename(aside)
    try:
        out["start"] = tts.start(run=_run)["detail"]
        waited, held = time.time(), False
        while time.time() - waited < 300 and not held:
            time.sleep(2)
            held = "each connection to listen is closed at once" in log.read_text(errors="replace")
        out["held"], out["state"] = held, {k: str(v) for k, v in tts.state(home).items()}
        size = log.stat().st_size
        out["connections"] = [_connect(18432), _connect(18432)]
        time.sleep(25)                          # past two ThrottleIntervals: a launcher started per connection shows
        out["log_grew_bytes"] = log.stat().st_size - size
    finally:
        aside.rename(path)
    waited = time.time()
    while time.time() - waited < tts.START_WINDOW:
        state = tts.state(home)
        if state["ready"]:
            break
        time.sleep(3)
    out["back"] = {"ready": bool(state["ready"]), "seconds": round(time.time() - waited, 1)}
    prompt = all(c["outcome"] in ("closed", "reset", "refused") and c["seconds"] < 2 for c in out["connections"])
    out["ok"] = bool(held and prompt and out["log_grew_bytes"] == 0 and out["back"]["ready"])
    return out


def probe(out) -> dict:
    from neuroscifi.stack import contract
    report = contract.probe(["voice"], only=list(ROWS))
    mine = [r for s in report["services"] for r in s["results"] if r.get("endpoint") == "tts"]
    if out:
        Path(out).write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    bad = [r for r in mine if r["status"] != "pass" and r.get("row") in ROWS]
    return {"ok": bool(mine) and not bad, "rows": {r.get("row"): r["status"] for r in mine},
            "detail": {r.get("row"): r.get("detail") for r in bad}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n", 1)[0])
    ap.add_argument("what", choices=("fetch", "start", "probe", "refused", "status", "stop"))
    ap.add_argument("--device", choices=("cpu", "mps"), default=None)
    ap.add_argument("--out", default=None)
    a = ap.parse_args(argv)
    home = os.path.expanduser("~")
    if a.what == "fetch":
        out = fetch(home)
    elif a.what == "start":
        out = start(home, a.device)
    elif a.what == "probe":
        out = probe(a.out)
    elif a.what == "refused":
        out = refused(home)
    elif a.what == "stop":
        out = _runner(home).stop(run=_run)
    else:
        out = {k: str(v) for k, v in _runner(home).state(home).items()}
        out["ok"] = True
    print(json.dumps(out, sort_keys=True))
    return 0 if out.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
