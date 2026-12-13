"""The vision model on a Mac, as a service without containers: the functions stack/native.py hands the on-demand
service `vision` to when deploy/macos/providers.json's `llama-cpp-vision` serves it (machine/darwin/vision.py, package
mac-vision).

The results have the shapes stack.services gives (status, preflight, ensure, wait, stop, lacking, fetch), so setup,
`nsf services` and `nsf check` read them unchanged. The program built from source is reported as an "image" of its
own (RUNTIME). The two model files are made here, not downloaded (owner decision D3): H Company's own weights of
Holo-3.1-9B (18.8 GB, the Spark's files) are downloaded, converted to an 8-bit file of the language part (about
9.5 GB) and a 16-bit file of the image part (about 0.9 GB) by the pinned converter, checked, and deleted; the disk
needed at the peak is all of them together. The settings are the Spark's (deploy/vision/vision.env and the owner's
~/.config/neuroscifi/inference/vision.env): its port, key folder, KV cache figures, images per request and image
sizes, and on a Mac NSF_LLAMA_METAL=0, which runs it on the processor.

Unlike the Spark, where the idle policy starts it when a step needs it and stops it once idle, on a Mac it runs while
its launchd agents are loaded (setup starts it; `nsf services stop vision` stops it until the next login): the idle
policy reads containers (resources/idle.py `on_demand_here`). Its checks once it answers are its own rows (`rows`),
since the service contract (docs/platform/SERVICE_CONTRACTS.md) has none for the vision model:

  VM1  the front lists the served name with the key, and refuses a request without it (401)
  VM2  one screenshot and the grounding schema, sent by the product's own client (inference/gateway.py look, as the
       nervous system's vision level sends it): the answer is a point the vision level reads (x and y whole numbers
       from 0 to 1000), the schema held by llama-server's grammar
  VM3  more images than the Spark's limit in one request, or a video part, are refused (400) before llama-server
  VM4  the front's /health names the two files it serves (X-NSF-Loaded-Sha256: the digest of their checked lines)"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re

from .. import machine

RUNTIME = "the vision model's program, llama.cpp (built here from source)"
LABEL = "the vision model"
NO_TOOLS = "no_tools"
TIME = "an estimated 30 to 60 minutes (not measured on a Mac), most of it the download and the build"
ROWS = ("VM1", "VM2", "VM3", "VM4")
KV_BYTES, MAX_LEN, MAX_SEQS = 1610612736, 8192, 4            # deploy/vision/vision.env's, when a file leaves them out
MM_LIMIT = '{"image": 2, "video": 0}'
MM_KWARGS = '{"size": {"longest_edge": 4194304, "shortest_edge": 65536}}'


def where(host) -> dict:
    """The model folder, the source folder, port, key, served name, both files' checked lines, the KV cache plan and
    the image limits, as deploy/vision/run.sh reads its settings (its env files and the owner's override, never the
    environment alone)."""
    from . import services, weights
    from ..machine.darwin import model, vision
    files = services._env_files("vision", host)
    keys = ("NSF_VISION_BIND", "NSF_VISION_PORT", "NSF_INFERENCE_DIR", "NSF_VISION_KV_CACHE_BYTES",
            "NSF_VISION_MAX_LEN", "NSF_VISION_MAX_SEQS", "NSF_LLAMA_METAL")
    got = {k: host.setting(files, k) for k in keys}
    got |= {k: _quoted(files, k) for k in ("NSF_VISION_MM_LIMIT", "NSF_VISION_MM_KWARGS")}
    error = next((f"the setting {n} cannot be read for certain ({s['problem']}); write it plainly, as {n}=value"
                  for n, s in got.items() if s["problem"]), None)
    entry = weights.catalog()[vision.WEIGHTS]
    recipe = entry["converted"]
    folder = got["NSF_INFERENCE_DIR"]["value"] or str(host._home() / ".config" / "neuroscifi" / "inference")
    plan, images, low, high = None, 0, 0, 0
    if error is None:
        try:
            plan = model.kv_plan(int(got["NSF_VISION_KV_CACHE_BYTES"]["value"] or KV_BYTES),
                                 int(got["NSF_VISION_MAX_LEN"]["value"] or MAX_LEN),
                                 int(got["NSF_VISION_MAX_SEQS"]["value"] or MAX_SEQS), recipe["kv_bytes_per_token"])
            images = vision.image_limit(got["NSF_VISION_MM_LIMIT"]["value"] or MM_LIMIT)
            low, high = vision.image_tokens(got["NSF_VISION_MM_KWARGS"]["value"] or MM_KWARGS)
        except ValueError as refused:
            error = f"the vision model's settings do not fit a Mac: {refused}"
    metal = got["NSF_LLAMA_METAL"]["value"]
    if metal not in (None, "", "0", "1") and error is None:
        error = f"NSF_LLAMA_METAL is {metal!r}, not 0 or 1"
    port = got["NSF_VISION_PORT"]["value"] or "8826"
    if not port.isdigit() and error is None:
        error = f"NSF_VISION_PORT is {port!r}, not a port number"
    return {"model": services.weights_dir(vision.WEIGHTS, host), "source": services.weights_dir(vision.SOURCE_ENTRY,
                                                                                                 host),
            "file": recipe["file"], "projector": weights.converted(vision.PROJECTOR)["file"],
            "key_file": f"{folder}/vision_api_key", "error": error,
            "bind": got["NSF_VISION_BIND"]["value"] or "127.0.0.1", "port": int(port) if port.isdigit() else 0,
            "served_name": entry["served"], "files": weights.files_of(vision.WEIGHTS) + weights.files_of(
                vision.PROJECTOR), "metal": metal != "0", "max_images": images, "image_min_tokens": low,
            "image_max_tokens": high, **(plan or {"ctx": 0, "slots": 0, "max_len": 0})}


def _quoted(files, name) -> dict:
    """{"value", "problem"} of a setting whose value is JSON in one pair of single quotes, as deploy/vision/vision.env
    writes NSF_VISION_MM_LIMIT and NSF_VISION_MM_KWARGS (bash's `.` gives the text between the quotes as it is): the
    last of `files` that sets it wins, else the environment. Any other form of a line that names it leaves the value
    unknown ("problem" names the line); nothing is evaluated. (Host.setting reads every other setting, and takes no
    value with a space or a brace.)"""
    found = {"value": os.environ.get(name), "problem": None}
    assign = re.compile(rf"^(?:export\s+)?{re.escape(name)}='([^']{{0,512}})'\s*(?:#.*)?$")
    mention = re.compile(rf"(?<![$\w{{]){re.escape(name)}(?!\w)")
    for path in files:
        try:
            lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError:
            continue
        for number, line in enumerate(lines, 1):
            text = line.strip()
            if not text or text.startswith("#"):
                continue
            match = assign.match(text)
            if match:
                found = {"value": match.group(1), "problem": None}
            elif mention.search(text):
                found = {"value": None, "problem": f"line {number} of {path}"}
    return found


def served_name() -> str:
    from . import weights
    from ..machine.darwin import vision
    return weights.catalog()[vision.WEIGHTS]["served"]


def _refusal(found) -> str | None:
    if found["error"]:
        return found["error"]
    if found["bind"] != "127.0.0.1":
        return f"on a Mac the vision model listens on 127.0.0.1 only (NSF_VISION_BIND is {found['bind']})"
    return None


def _missing(host) -> dict:
    """{"file": bool (either file is not in place, checked), "download": bytes still to fetch for them (H Company's
    weights and the conversion's environment), "peak": disk the weights, both files and the conversion's environment
    take together, "made": both files' expected size}."""
    from . import weights
    from ..machine.darwin import model, vision
    found = where(host)
    made = sum(weights.converted(entry)["expected_bytes"] for entry in vision.MADE)
    if not any(weights.missing(entry, base=found["model"]) for entry in vision.MADE):
        return {"file": False, "download": 0, "peak": 0, "made": made}
    fetch = weights.still_to_fetch(vision.SOURCE_ENTRY, base=found["source"])
    return {"file": True, "download": fetch + model.CONVERT_DOWNLOAD, "peak": fetch + made + model.CONVERT_DISK,
            "made": made}


def sizes(host) -> dict:
    """What setup says before anything is fetched: {"file": whether the two files are still to be made, "download",
    "peak", "made", "build"} in bytes (0 when done)."""
    from ..machine.darwin import model
    native = runner(host)
    lack = _missing(host)
    build = native.runtime_missing(host._home()) if native is not None else model.RUNTIME_DOWNLOAD
    return {"file": lack["file"], "download": lack["download"] + build, "peak": lack["peak"] + (model.RUNTIME_DISK if build else 0),
            "made": lack["made"], "build": build}


def runner(host):
    from . import native
    return native.runner("vision", host)


# ---- read only ------------------------------------------------------------------------------------------------------

def status(name, host, native, *, db=None) -> dict:
    from . import services as s
    from ..machine.darwin import vision
    stack = s.STACK[name]
    home = host._home()
    out = {"service": name, "label": stack.label, "gives": stack.gives, "containers": {}, "provider": native.provider.id,
           "memory_bytes": int(vision.HOLD_GIB * native.GIB)}
    found = where(host)
    native.metal = found["metal"]
    refused = _refusal(found)
    if refused:
        return s._with_state(out, "cannot_run", refused, None, reason="no_provider")
    lack = _missing(host)
    runtime = native.runtime_missing(home)
    if lack["file"] or runtime:
        out["missing"] = {"weights": list(vision.MADE) if lack["file"] else [], "images": [RUNTIME] if runtime else [],
                          "download_bytes": lack["download"], "image_bytes": runtime,
                          "image_sizes": {RUNTIME: runtime} if runtime else {}}
        said = ([f"{s._gb(lack['download'])} from the internet (H Company's own weights, converted here to two files "
                 f"of about {s._gb(lack['made'])}, then deleted; {s._gb(lack['peak'])} of disk at the peak)"]
                if lack["file"] else []) + \
            ([f"its program, built here from source (about {s._gb(runtime)} to download)"] if runtime else [])
        return s._with_state(out, "not_installed", f"{LABEL} needs {' and '.join(said)}; {TIME}",
                             host.download_fix(name), missing_what=(["the weights"] if lack["file"] else [])
                             + ([RUNTIME] if runtime else []))
    if not native.installed(home) or native.read_config(home) is None:
        return s._with_state(out, "stopped", f"{LABEL} is installed and not started yet", f"nsf services start {name}")
    now = native.state(home, found)
    if now["refused"]:
        return s._with_state(out, "failing", f"{LABEL} was not started: {now['refused']}",
                             f"nsf services fetch {name} --yes")
    unread = [v for v in (now["server"], now["front"]) if isinstance(v, machine.Unreadable)]
    if unread:
        return s._with_state(out, "failing", f"whether {LABEL} runs cannot be told: {unread[0].reason}",
                             f"nsf services restart {name}")
    said = "on Apple's GPU" if native.metal else "on the processor"
    if now["server"] == "running" and now["front"] == "running" and now["answers"]:
        return s._with_state(out, "ready", f"{LABEL} runs and answers, {said}", None)
    if "running" in (now["server"], now["front"]):
        if now["started"] is None or now["started"] < native.START_WINDOW:
            return s._with_state(out, "starting", f"{LABEL} is starting, {said} (it checks its two files first)",
                                 f"nsf services wait {name}")
        log = next(i["path"] for i in native.provider.installs if i["role"] == "log")
        return s._with_state(out, "failing", f"{LABEL} runs but does not answer; see {log}",
                             f"nsf services restart {name}")
    return s._with_state(out, "stopped", f"{LABEL} is stopped (on a Mac it does not start on its own when a step "
                         "needs it)", f"nsf services start {name}")


def preflight(name, host, native, *, run=None) -> dict:
    """Whether it can be installed and run here: its settings, Apple's command line tools when the program is still
    to be built or the files made, and the disk at the peak (H Company's weights and the two files made from them
    together, the conversion's environment, the build), on each disk they land on."""
    from . import services as s
    from ..machine.darwin import model
    found = where(host)
    refused = _refusal(found)
    if refused:
        return s._verdict(name, host, "no_provider", refused, [{"check": "provider", "ok": False, "detail": refused}])
    checks = [{"check": "provider", "ok": True, "detail": f"{LABEL} can be served by {native.provider.runtime}"}]
    home = host._home()
    need = []
    lack = _missing(host)
    if lack["file"]:
        need.append({"path": found["model"], "bytes": lack["peak"] - model.CONVERT_DISK,
                     "what": "H Company's weights and the two files made from them (at the peak)"})
        need.append({"path": native.convert_env(home), "bytes": model.CONVERT_DISK,
                     "what": "the conversion's Python environment"})
    if native.runtime_missing(home) or lack["file"]:
        tools = native.tools_missing(run=host.run)
        checks.append({"check": "tools", "ok": tools is None,
                       "detail": tools or "Apple's command line tools (a compiler) are installed"})
        if tools:
            out = s._verdict(name, host, NO_TOOLS, tools, checks)
            return {**out, "fix": "xcode-select --install"}
    if native.runtime_missing(home):
        need.append({"path": native.place("venv", home), "bytes": native.RUNTIME_DISK, "what": RUNTIME})
    run = {} if run is None else run
    earlier = run.setdefault("disk", {})
    by_device = s._by_device(need)
    for device, entry in by_device.items():
        try:
            free = host.disk(entry["path"])
        except OSError:
            continue
        before = earlier.get(device, 0)
        ok = free - before - entry["bytes"] >= s.DISK_MARGIN
        detail = (f"{' and '.join(entry['what'])} need about {s._gb(entry['bytes'])} of disk; {s._gb(free)} is free"
                  + (f", and the services before it take about {s._gb(before)} of that" if before else ""))
        checks.append({"check": "disk", "ok": ok, "detail": detail, "need_bytes": entry["bytes"], "free_bytes": free})
        if not ok:
            return s._verdict(name, host, "low_disk", f"not enough free disk: {detail}", checks)
    for device, entry in by_device.items():
        earlier[device] = earlier.get(device, 0) + entry["bytes"]
    return {"ok": True, "code": "ok", "detail": f"{LABEL} can run here", "fix": None, "checks": checks}


def lacking(name, host, native) -> dict:
    from ..machine.darwin import vision
    runtime = native.runtime_missing(host._home())
    lack = _missing(host)
    return {"unsure": _refusal(where(host)), "weights": {vision.WEIGHTS: lack["download"]} if lack["file"] else {},
            "images": [{"ref": RUNTIME, "bytes": runtime}] if runtime else [], "docker": None}


# ---- what changes the computer --------------------------------------------------------------------------------------

def _make_files(name, host, native, progress):
    """Download H Company's weights, convert them, check both files, delete the download: {"fetched_bytes"}, else a
    result that needs attention (one with "status")."""
    from . import services as s, weights
    from ..machine.darwin import vision
    found = where(host)
    if not any(weights.missing(entry, base=found["model"]) for entry in vision.MADE):
        return {"fetched_bytes": 0}
    fetched = 0
    if weights.missing(vision.SOURCE_ENTRY, base=found["source"]):
        size = weights.still_to_fetch(vision.SOURCE_ENTRY, base=found["source"])
        s._say(progress, name, "download", f"downloading H Company's weights for {LABEL} ({s._gb(size)})",
               folder=vision.SOURCE_ENTRY, done_bytes=0, total_bytes=size)

        def relay(event):
            s._say(progress, name, "download", f"downloading H Company's weights: {s._gb(event['done_bytes'])} of "
                   f"{s._gb(event['total_bytes'])}", folder=vision.SOURCE_ENTRY, done_bytes=event["done_bytes"],
                   total_bytes=event["total_bytes"])
        try:
            fetched = weights.download(vision.SOURCE_ENTRY, progress=relay, base=found["source"])["fetched_bytes"]
        except (weights.WeightsError, OSError) as error:
            return s._result(name, "needs attention", f"the download of H Company's weights did not finish: {error}",
                             host.download_fix(name))
    # one conversion at a time, asked without waiting: a second setup stops at once rather than wait for the first
    try:
        with weights._locked(Path(found["model"]).parent, vision.WEIGHTS, wait=False):
            if not any(weights.missing(entry, base=found["model"]) for entry in vision.MADE):
                return {"fetched_bytes": fetched}
            done = _check_and_convert(name, host, native, progress, found, fetched)
    except weights.Busy:
        return s._result(name, "needs attention", "another conversion of the vision model is running; try again when "
                         "it has finished", host.download_fix(name), fetched_bytes=fetched)
    except (weights.WeightsError, OSError, ValueError) as error:
        return s._result(name, "needs attention", f"the vision model's files could not be made: {error}",
                         host.download_fix(name), fetched_bytes=fetched)
    if "status" in done:
        return done
    if done.get("stale"):
        s._say(progress, name, "convert", "this Mac's record of its first conversion was made with another converter, "
               "source or environment than the catalog's now, so it is stale: this conversion is recorded in its place")
    for entry in done.get("first") or ():
        s._say(progress, name, "convert", f"{weights.converted(entry)['file']} is made (sha256 "
               f"{done['files'][entry]['sha256']}): the catalog pins no reference conversion yet, so this one is "
               "recorded and a later conversion must match it")
    return {"fetched_bytes": fetched}


def _check_and_convert(name, host, native, progress, found, fetched) -> dict:
    """Under the conversion's lock: every file of H Company's weights read again against its pin (the first
    conversion's files become this Mac's record, so nothing unchecked may reach the converter), then both
    conversions. convert()'s answer, else a result that needs attention (one with "status")."""
    from . import services as s, weights
    from ..machine.darwin import vision
    s._say(progress, name, "verify", "checking H Company's weights against their pins", folder=vision.SOURCE_ENTRY)
    bad = weights.verify(vision.SOURCE_ENTRY, base=found["source"], force=True)["bad"]
    if bad:
        return s._result(name, "needs attention", f"{len(bad)} of H Company's weights files differ from their pins, "
                         f"so nothing was converted: {', '.join(bad)}; delete them and run setup again",
                         host.download_fix(name), fetched_bytes=fetched)
    s._say(progress, name, "convert", "converting H Company's weights to the vision model's two files",
           folder=vision.WEIGHTS)

    def checking(event):
        s._say(progress, name, "verify", f"checking the files made: {s._gb(event['done_bytes'])} of "
               f"{s._gb(event['total_bytes'])}", folder=vision.WEIGHTS, done_bytes=event["done_bytes"],
               total_bytes=event["total_bytes"])
    done = native.convert(host._home(), found["source"], found["model"], run=host.run, which=host.which,
                          weights=weights, progress=checking, locked=True, root=host.models_root())
    if not done["ok"]:
        return s._result(name, "needs attention", f"the vision model's files could not be made: {done['detail']}",
                         host.download_fix(name), fetched_bytes=fetched)
    return done


def _runtime(name, host, native, progress):
    from . import services as s
    if not native.runtime_missing(host._home()):
        return None
    s._say(progress, name, "image", f"building {RUNTIME} (about {s._gb(native.RUNTIME_DOWNLOAD)} from the internet, "
           "about 10 minutes)", image=RUNTIME)
    why = native.install_runtime(host._home(), run=host.run, which=host.which)
    if why:
        return s._result(name, "needs attention", f"{RUNTIME} could not be made: {why}", host.download_fix(name))
    return None


def fetch(name, host, native, *, progress=None, images=True) -> dict:
    """`nsf services fetch`: the two files (downloaded weights, converted here) and, unless `images` is False, the
    program built from source; nothing is started."""
    from . import services as s
    found = lacking(name, host, native)
    if found["unsure"]:
        return s._result(name, "needs attention", f"nothing was fetched for {LABEL}: {found['unsure']}", None)
    if not found["weights"] and not (images and found["images"]):
        return s._result(name, "already done", f"{LABEL} has everything it needs on this computer", fetched_bytes=0)
    check = preflight(name, host, native)
    if not check["ok"]:
        return s._result(name, "needs attention", check["detail"], check["fix"], reason=check["code"])
    if images:
        failed = _runtime(name, host, native, progress)
        if failed is not None:
            return {**failed, "fetched_bytes": 0}
    got = _make_files(name, host, native, progress)
    if got.get("status"):
        return {**got, "fix": f"nsf services fetch {name}"}
    fetched = got["fetched_bytes"]
    return s._result(name, "done", f"{LABEL} has everything it needs on this computer"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), fetched_bytes=fetched)


def ensure(name, host, native, *, db=None, consent=False, progress=None, timeout=None, wait_ready=True, **_) -> dict:
    """As stack.services.ensure: fetched (and converted) only with `consent`; then the launcher's settings and the two
    launchd agents are written, started, and, with `wait_ready`, waited for and checked against its rows (VM1-VM4)."""
    from . import services as s
    home = host._home()
    now = status(name, host, native, db=db)
    state = now["state"]
    if state == "ready":
        return s._result(name, "already done", now["detail"], state="ready")
    if state in ("failing", "cannot_run"):
        return s._result(name, "needs attention", now["detail"], now["fix"], state=state, reason=now.get("reason"))
    fetched = 0
    if state == "not_installed":
        missing = now["missing"]
        if not consent:
            size = missing["download_bytes"] + missing["image_bytes"]
            return s._result(name, "needs attention", f"{LABEL} is not installed: it needs a download of about "
                             f"{s._gb(size)} from the internet, which needs your yes", host.download_fix(name),
                             state=state, download_bytes=missing["download_bytes"],
                             image_bytes=missing["image_bytes"])
        got = fetch(name, host, native, progress=progress)
        if got["status"] == "needs attention":
            return {**got, "state": "not_installed"}
        fetched = got.get("fetched_bytes", 0)
    if state != "starting":
        found = where(host)
        native.metal = found["metal"]
        native.configure(home, found, run=host.run)
        s._say(progress, name, "start", f"starting {LABEL}, " + ("on Apple's GPU" if native.metal else
                                                                 "on the processor"))
        started = native.start(run=host.run)
        if not started["ok"]:
            return s._result(name, "needs attention", f"{LABEL} did not start: {started['detail']}",
                             f"nsf services start {name}", state=status(name, host, native)["state"],
                             fetched_bytes=fetched)
    if not wait_ready:
        return s._result(name, "done", f"{LABEL} is starting", state="starting", fetched_bytes=fetched,
                         held_bytes=0 if state == "starting" else now.get("memory_bytes") or 0, by_unit=True)
    waited = wait(name, host, native, timeout=timeout, progress=progress, db=db, started=True)
    if waited["status"] == "needs attention":
        return {**waited, "fetched_bytes": fetched}
    found = where(host)
    checked = rows(found["port"], found["key_file"], found["served_name"], found["files"],
                   max_images=found["max_images"])
    bad = sorted(k for k, v in checked.items() if v["status"] != "pass")
    if bad:
        return s._result(name, "needs attention", f"{waited['detail']}, but of its checks, "
                         + ", ".join(f"{k} {checked[k]['status'].replace('_', ' ')}" for k in bad),
                         f"nsf services restart {name}", state="ready", fetched_bytes=fetched,
                         contract={k: v["status"] for k, v in checked.items()})
    return s._result(name, "done", f"{waited['detail']}; its checks pass ({', '.join(ROWS)})"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), state="ready", fetched_bytes=fetched,
                     contract={k: v["status"] for k, v in checked.items()})


def wait(name, host, native, *, timeout=None, progress=None, db=None, started=False) -> dict:
    from . import services as s
    now = status(name, host, native, db=db)
    if now["state"] == "ready":
        return s._result(name, "already done", now["detail"], state="ready")
    if now["state"] != "starting" and not (started and now["state"] == "stopped"):
        return s._result(name, "needs attention", s._is(LABEL, now), now["fix"], state=now["state"])
    s._say(progress, name, "wait", f"waiting for {LABEL}")
    limit = float(timeout) if timeout is not None else native.START_WINDOW
    began = host.monotonic()
    while host.monotonic() - began < limit:
        now = status(name, host, native, db=db)
        if now["state"] in ("ready", "failing", "cannot_run"):
            break
        host.sleep(s.POLL)
    now = status(name, host, native, db=db)
    if now["state"] != "ready":
        return s._result(name, "needs attention", s._is(LABEL, now), now["fix"] or f"nsf services restart {name}",
                         state=now["state"])
    return s._result(name, "done", now["detail"].replace(" runs and answers", " is ready", 1), state="ready")


def stop(name, host, native, *, db=None) -> dict:
    from . import services as s
    now = status(name, host, native, db=db)
    if now["state"] in ("stopped", "not_installed", "cannot_run"):
        return s._result(name, "already done", f"{LABEL} is not running", state=now["state"])
    done = native.stop(run=host.run)
    if not done["ok"]:
        return s._result(name, "needs attention", f"{LABEL} did not stop: {done['detail']}",
                         f"nsf services stop {name}", state=status(name, host, native)["state"])
    return s._result(name, "done", f"{LABEL} is stopped", state="stopped")


# ---- its checks (VM1-VM4) -------------------------------------------------------------------------------------------

def _ask(port, path, *, key=None, body=None, timeout=30.0):
    """(status, headers, body bytes) of one request to the front on 127.0.0.1 (never through a proxy)."""
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", int(port), timeout=timeout)
    try:
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {"Host": f"127.0.0.1:{port}", **({"Authorization": f"Bearer {key}"} if key else {}),
                   **({"Content-Type": "application/json"} if data is not None else {})}
        conn.request("POST" if data is not None else "GET", path, body=data, headers=headers)
        answer = conn.getresponse()
        return answer.status, {k.lower(): v for k, v in answer.getheaders()}, answer.read(1 << 20)
    finally:
        conn.close()


# The nervous system's vision level's grounding request (nervous/levels/vision.py HOLO_SCHEMA and
# grounding_prompt, profile `holo`), written here because stack/ never imports nervous/ (its boundary, R2);
# tests/test_macos_vision.py holds the two equal.
SCHEMA = {
    "properties": {
        "x": {"description": "X coordinate as integer in [0, 1000]", "maximum": 1000, "minimum": 0, "title": "X",
              "type": "integer"},
        "y": {"description": "Y coordinate as integer in [0, 1000]", "maximum": 1000, "minimum": 0, "title": "Y",
              "type": "integer"},
    },
    "required": ["x", "y"], "title": "VisualLocalizerOutput", "type": "object",
}
PROMPT = ("Localize an element on the GUI image according to the provided target and output a click position.\n"
          " * You must output a valid JSON following the format: " + str(SCHEMA) + "\n Your target is:\n"
          "the dark button")


def _screenshot() -> bytes:
    """A 1280 x 800 PNG of a plain page with one dark button: what the rows send (the vision level's minimum size)."""
    import numpy as np
    from ..artifacts.make import png_write
    pixels = np.full((800, 1280, 3), 236, np.uint8)
    pixels[360:440, 540:740] = (40, 40, 40)
    return png_write.png(pixels)


def rows(port, key_file, served, files, *, max_images=2, timeout=600.0) -> dict:
    """{row: {"status": pass | fail | cannot_check, "detail"}} for VM1-VM4, asked of the front on 127.0.0.1:`port`
    now. Nothing is started or changed."""
    import base64
    from ..inference import config as iconfig
    from ..inference.gateway import Gateway, InferenceError
    out = {}
    try:
        key = Path(key_file).read_text(encoding="utf-8").strip()
    except OSError as error:
        return {row: {"status": "cannot_check", "detail": f"the key cannot be read ({type(error).__name__})"}
                for row in ROWS}

    def row(name, ok, detail):
        out[name] = {"status": "pass" if ok else "fail", "detail": detail}
    try:
        code, _, body = _ask(port, "/v1/models", key=key)
        listed = [m.get("id") for m in (json.loads(body).get("data") or [])] if code == 200 else []
        without, _, _ = _ask(port, "/v1/models")
        row("VM1", code == 200 and listed == [served] and without == 401,
            f"with the key: {code}, lists {listed}; without it: {without}")
    except (OSError, ValueError, AttributeError) as error:
        out["VM1"] = {"status": "cannot_check", "detail": f"the front did not answer ({type(error).__name__})"}
    png = _screenshot()
    try:
        cfg = iconfig.InferenceConfig(base_url=f"http://127.0.0.1:{port}/v1", model=served, key_file=str(key_file),
                                      max_retries=0, read_timeout=timeout)
        gw = Gateway(cfg, key=key)
        gw.provider = "vision"
        answer = gw.look(png, PROMPT, purpose="vision check", json_schema=SCHEMA, max_tokens=32, timeout=timeout)
        whole = False
        try:
            found = json.loads(answer.text)
            whole = isinstance(found, dict) and set(found) == {"x", "y"} and all(
                isinstance(found[k], int) and not isinstance(found[k], bool) and 0 <= found[k] <= 1000 for k in "xy")
        except ValueError:
            pass
        row("VM2", whole, f"answer {answer.text[:80]!r}" + (" is a point" if whole else " is not a point"))
    except InferenceError as error:
        out["VM2"] = {"status": "fail", "detail": f"the look failed: {error.code}: {str(error)[:160]}"}
    except (OSError, ValueError) as error:
        out["VM2"] = {"status": "cannot_check", "detail": f"the look could not be sent ({type(error).__name__})"}
    url = "data:image/png;base64," + base64.b64encode(png).decode("ascii")
    image = {"type": "image_url", "image_url": {"url": url}}
    try:
        many, _, _ = _ask(port, "/v1/chat/completions", key=key, body={
            "model": served, "max_tokens": 1, "messages": [{"role": "user", "content": [image] * (max_images + 1)
                                                            + [{"type": "text", "text": "x"}]}]})
        video, _, _ = _ask(port, "/v1/chat/completions", key=key, body={
            "model": served, "max_tokens": 1, "messages": [{"role": "user", "content": [
                {"type": "video_url", "video_url": {"url": "data:video/mp4;base64,AAAA"}},
                {"type": "text", "text": "x"}]}]})
        row("VM3", many == 400 and video == 400, f"{max_images + 1} images: {many}; a video part: {video}")
    except OSError as error:
        out["VM3"] = {"status": "cannot_check", "detail": f"the front did not answer ({type(error).__name__})"}
    try:
        import hashlib
        lines = "".join(f"{f['path']} {f['size']} {f['sha256']}\n" for f in sorted(files, key=lambda f: f["path"]))
        want = hashlib.sha256(lines.encode("utf-8")).hexdigest()
        code, headers, _ = _ask(port, "/health")
        said = headers.get("x-nsf-loaded-sha256")
        row("VM4", code == 200 and said == want and len(files) == 2, f"/health {code}, loaded {said}, expected {want}")
    except OSError as error:
        out["VM4"] = {"status": "cannot_check", "detail": f"the front did not answer ({type(error).__name__})"}
    return out
