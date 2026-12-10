"""Host-only: the vision level's client code (nervous/levels/vision.py `locate`, through inference.gateway's image
path) against the real Holo-3.1-9B server, on 60 targets of the vision probe (20 per viewport, fixed seed), reporting
accuracy and latency; the phone targets are also grounded as sent, to measure what this module's nearest-neighbour
enlargement gives (the vision report measured 67.4 % as sent and 99.3 % with Lanczos).

Runs only with NSF_NERVOUS_HOST=1, NSF_VISION_PROBE_DIR (the probe folder: targets.json and images/) and
NSF_VISION_KEY_FILE (the server's key file), and only when the endpoint (NSF_VISION_URL, default
http://127.0.0.1:8826/v1) answers; otherwise it skips with the reason. It starts nothing: the server is started
and stopped by hand. With NSF_VISION_LIVE_OUT it writes every record there as JSON. Run with -s to see the summary."""

from __future__ import annotations

import json
import os
from pathlib import Path
import random
import statistics
import time

import pytest

SEED = 20261210
PER_VIEWPORT = 20


def _setup():
    if os.environ.get("NSF_NERVOUS_HOST") != "1":
        return None, "host-only: set NSF_NERVOUS_HOST=1"
    probe = os.environ.get("NSF_VISION_PROBE_DIR")
    if not probe or not (Path(probe) / "targets.json").is_file():
        return None, "NSF_VISION_PROBE_DIR does not name the vision probe folder (targets.json, images/)"
    key_file = os.environ.get("NSF_VISION_KEY_FILE")
    if not key_file or not Path(key_file).is_file():
        return None, "NSF_VISION_KEY_FILE does not name the vision server's key file"
    from neuroscifi.inference import config as iconfig
    from neuroscifi.inference.gateway import Gateway
    cfg = iconfig.InferenceConfig(base_url=os.environ.get("NSF_VISION_URL", "http://127.0.0.1:8826/v1"),
                                  model="holo-3.1-9b", key_file=key_file, read_timeout=120.0)
    gateway = Gateway(cfg, key=iconfig.read_key(cfg, "vision"))
    gateway.provider = "vision"
    health = gateway.health()
    if health["state"] != "ready":
        return None, f"the vision endpoint does not answer: {health['state']} ({health['reason']})"
    return (gateway, Path(probe)), None


def _pick(targets):
    rng = random.Random(SEED)
    chosen = []
    for viewport in ("desktop-1280", "desktop-1920", "phone-412"):
        pool = sorted((t for t in targets if t["viewport"] == viewport), key=lambda t: t["id"])
        chosen += sorted(rng.sample(pool, PER_VIEWPORT), key=lambda t: t["id"])
    return chosen


def _ground(gateway, png, target, min_pixels):
    from neuroscifi.nervous.levels import vision
    started = time.monotonic()
    found = vision.locate(gateway, png, target["instruction"], min_pixels=min_pixels)
    seconds = time.monotonic() - started
    x0, y0, x1, y1 = target["bbox"]
    loc = found["location"]
    hit = loc is not None and x0 <= loc.x <= x1 and y0 <= loc.y <= y1
    return {"id": target["id"], "viewport": target["viewport"], "status": found["status"], "raw": found["raw"],
            "x": None if loc is None else loc.x, "y": None if loc is None else loc.y, "hit": hit,
            "sent": found["sent"], "seconds": round(seconds, 3), "prompt_tokens": found["prompt_tokens"]}


@pytest.mark.live_services
def test_sixty_probe_targets_through_the_vision_level():
    ready, reason = _setup()
    if ready is None:
        pytest.skip(reason)
    gateway, probe = ready
    from neuroscifi.nervous.levels import vision
    data = json.loads((probe / "targets.json").read_text())
    records = []
    for target in _pick(data["targets"]):
        png = (probe / "images" / target["image"]).read_bytes()
        row = _ground(gateway, png, target, vision.MIN_PIXELS)
        row["mode"] = "enlarged" if row["sent"] != list(vision.png_size(png)) else "as sent"
        records.append(row)
        if target["viewport"] == "phone-412":
            plain = _ground(gateway, png, target, 0)
            plain["mode"] = "as sent (comparison)"
            records.append(plain)
    summary = {}
    for key in ("desktop-1280", "desktop-1920", "phone-412"):
        for mode in ("enlarged", "as sent", "as sent (comparison)"):
            rows = [r for r in records if r["viewport"] == key and r["mode"] == mode]
            if rows:
                seconds = sorted(r["seconds"] for r in rows)
                summary[f"{key} {mode}"] = {
                    "n": len(rows), "accuracy": round(sum(r["hit"] for r in rows) / len(rows), 4),
                    "malformed": sum(r["status"] == "malformed" for r in rows),
                    "infeasible": sum(r["status"] == "infeasible" for r in rows),
                    "latency_p50_s": round(statistics.median(seconds), 3),
                    "latency_p95_s": round(seconds[min(len(seconds) - 1, int(0.95 * len(seconds)))], 3)}
    product = [r for r in records if r["mode"] != "as sent (comparison)"]
    summary["all 60 (the product's path)"] = {"n": len(product),
                                              "accuracy": round(sum(r["hit"] for r in product) / len(product), 4)}
    print(json.dumps(summary, indent=1))
    out = os.environ.get("NSF_VISION_LIVE_OUT")
    if out:
        Path(out).write_text(json.dumps({"seed": SEED, "summary": summary, "records": records}, indent=1))
    assert len(product) == 3 * PER_VIEWPORT and all(r["status"] != "malformed" for r in product)
