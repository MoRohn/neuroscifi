"""Speech on a Mac, as a service without containers: the functions stack/native.py hands the stack service `voice` to.
Speech recognition (deploy/macos/providers.json `whisper-cpp-asr`, run by machine/darwin/asr.py, MS-21) is the
provider the service's runner is made of; speech synthesis (`kokoro-tts-cpu-mps`, machine/darwin/tts.py, MS-22,
stack/native_tts.py) is the second unit: setup, `nsf start` and `nsf services` see one service `voice` of two units,
each its own launchd agent, environment and weights. Every function below does the recognition's part first, then the
synthesis's when this Mac's providers hold it built.

The results have the shapes stack.services gives (status, preflight, ensure, wait, stop, lacking, fetch), so setup,
`nsf start`, `nsf services` and `nsf check` read them unchanged. The program built from source is reported as an
"image" of its own (RUNTIME), sized and fetched with the owner's yes like an image; the weights are the catalog's
whisper.cpp file (entry WEIGHTS, marked "only": "macos", so a container install never reads it)."""
from __future__ import annotations

from .. import machine
from . import native_tts

RUNTIME = "the speech recognition program (built here from source)"
WEIGHTS = "whisper-large-v3-turbo-ggml"
LABEL = "speech recognition"
NO_TOOLS = "no_tools"


def where(host) -> dict:
    """The weights folder, port, key, served name and the catalog's file lines, as deploy/voice/run.sh resolves them
    (its env files and the owner's override, never the environment alone)."""
    from . import services, weights
    files = services._env_files("voice", host)

    def named(key, default):
        return host.setting(files, key)
    bind, port, folder = named("NSF_VOICE_BIND", None), named("NSF_VOICE_ASR_PORT", None), named("NSF_VOICE_DIR", None)
    error = next((f"the setting {n} cannot be read for certain ({s['problem']}); write it plainly, as {n}=value"
                  for n, s in (("NSF_VOICE_BIND", bind), ("NSF_VOICE_ASR_PORT", port), ("NSF_VOICE_DIR", folder))
                  if s["problem"]), None)
    entry = weights.catalog()[WEIGHTS]
    voice_dir = folder["value"] or str(host._home() / ".config" / "neuroscifi" / "voice")
    return {"model": services.weights_dir(WEIGHTS, host), "key_file": f"{voice_dir}/api_key", "error": error,
            "bind": bind["value"] or "127.0.0.1", "port": int(port["value"] or 18431), "served_name": entry["served"],
            "files": entry["files"]}


def _refusal(found) -> str | None:
    if found["error"]:
        return found["error"]
    if found["bind"] != "127.0.0.1":
        return f"on a Mac speech recognition listens on 127.0.0.1 only (NSF_VOICE_BIND is {found['bind']})"
    return None


def _missing_weights(host) -> int:
    from . import weights
    found = where(host)
    return weights.still_to_fetch(WEIGHTS, base=found["model"]) if weights.missing(WEIGHTS, base=found["model"]) else 0


# ---- read only ------------------------------------------------------------------------------------------------------

def _tts(host):
    return native_tts.runner(host)


def more_folders(host) -> list[str]:
    """The weights folders of the units beside speech recognition (speech synthesis reads Kokoro's)."""
    return [native_tts.WEIGHTS] if _tts(host) is not None else []


def status(name, host, native, *, db=None) -> dict:
    """The service's state: the worst of its units' (failing, cannot run, not installed, stopped, starting, ready);
    "units" holds each one's state."""
    from . import services as s
    asr = _asr_status(name, host, native, db=db)
    tts = _tts(host)
    if tts is None:
        return asr
    now = native_tts.status(name, host, tts)
    units = {"asr": asr["state"], "tts": now["state"]}
    order = ("failing", "cannot_run", "not_installed", "stopped", "starting", "ready")
    state = min(units.values(), key=order.index)
    out = {k: asr[k] for k in ("service", "label", "gives", "containers", "provider")}
    out["memory_bytes"] = asr["memory_bytes"] + now["memory_bytes"]
    out["units"] = units
    extra = {}
    if state == "not_installed":
        missing = [m for m in (asr.get("missing"), now.get("missing")) if m]
        extra["missing"] = {"weights": sorted({w for m in missing for w in m["weights"]}),
                            "images": [i for m in missing for i in m["images"]],
                            "download_bytes": sum(m["download_bytes"] for m in missing),
                            "image_bytes": sum(m["image_bytes"] for m in missing),
                            "image_sizes": {k: v for m in missing for k, v in m["image_sizes"].items()}}
        extra["missing_what"] = (["the weights"] if extra["missing"]["weights"] else []) + extra["missing"]["images"]
    if state == "ready":
        detail = "; ".join(u["detail"] for u in (asr, now))
    else:
        detail = "; ".join(u["detail"] for u in (asr, now) if u["state"] != "ready" or state == "starting")
    if state == "cannot_run":
        extra["reason"] = next(u.get("reason") for u in (asr, now) if u["state"] == "cannot_run")
    fix = next((u["fix"] for u in (asr, now) if u["state"] == state), None)
    return s._with_state(out, state, detail, fix, **extra)


def _asr_status(name, host, native, *, db=None) -> dict:
    from . import services as s
    stack = s.STACK[name]
    home = host._home()
    out = {"service": name, "label": stack.label, "gives": stack.gives, "containers": {}, "provider": native.provider.id,
           "memory_bytes": int(native_cap(native))}
    found = where(host)
    refused = _refusal(found)
    if refused:
        return s._with_state(out, "cannot_run", refused, None, reason="no_provider")
    weights = _missing_weights(host)
    runtime = native.runtime_missing(home)
    if weights or runtime:
        out["missing"] = {"weights": [WEIGHTS] if weights else [], "images": [RUNTIME] if runtime else [],
                          "download_bytes": weights, "image_bytes": runtime,
                          "image_sizes": {RUNTIME: runtime} if runtime else {}}
        sizes = ([f"{s._gb(weights)} of weights"] if weights else []) + \
            ([f"its program, built here from source (about {s._gb(runtime)} to download)"] if runtime else [])
        return s._with_state(out, "not_installed", f"{LABEL} needs {' and '.join(sizes)} from the internet",
                             host.download_fix(name), missing_what=(["the weights"] if weights else [])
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
    said = "on the processor"
    if now["server"] == "running" and now["front"] == "running" and now["answers"]:
        return s._with_state(out, "ready", f"{LABEL} runs and answers, {said}", None)
    if "running" in (now["server"], now["front"]):
        # a launcher that has not written its pid file yet is still starting (launchd starts the two one by one)
        if now["started"] is None or now["started"] < native.START_WINDOW:
            return s._with_state(out, "starting", f"{LABEL} is starting, {said}", f"nsf services wait {name}")
        log = next(i["path"] for i in native.provider.installs if i["role"] == "log")
        return s._with_state(out, "failing", f"{LABEL} runs but does not answer; see {log}",
                             f"nsf services restart {name}")
    return s._with_state(out, "stopped", f"{LABEL} is stopped", f"nsf services start {name}")


def native_cap(native) -> float:
    from ..machine.darwin import asr
    return asr.CAP_GIB * native.GIB


def preflight(name, host, native, *, run=None) -> dict:
    """Whether it can be installed and run here: its settings, Apple's command line tools when the program is still
    to be built, and the disk the downloads and the build take, on each disk they land on."""
    from . import services as s
    found = where(host)
    refused = _refusal(found)
    if refused:
        return s._verdict(name, host, "no_provider", refused, [{"check": "provider", "ok": False, "detail": refused}])
    checks = [{"check": "provider", "ok": True, "detail": f"{LABEL} can be served by {native.provider.runtime}"}]
    home = host._home()
    need = []
    if _missing_weights(host):
        need.append({"path": found["model"], "bytes": _missing_weights(host), "what": "the weights"})
    if native.runtime_missing(home):
        tools = native.tools_missing(run=host.run)
        checks.append({"check": "tools", "ok": tools is None,
                       "detail": tools or "Apple's command line tools (a compiler) are installed"})
        if tools:
            out = s._verdict(name, host, NO_TOOLS, tools, checks)
            return {**out, "fix": "xcode-select --install"}
        need.append({"path": native.place("venv", home), "bytes": native.RUNTIME_DISK, "what": RUNTIME})
    tts = _tts(host)
    if tts is not None:
        refused = native_tts.refusal(native_tts.where(host))
        if refused:
            return s._verdict(name, host, "no_provider", refused, checks + [{"check": "provider", "ok": False,
                                                                           "detail": refused}])
        checks.append({"check": "provider", "ok": True, "detail": f"{native_tts.LABEL} can be served by "
                                                                  f"{tts.provider.runtime}"})
        need += native_tts.need(host, tts)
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
    return {"ok": True, "code": "ok", "detail": f"{LABEL} can run here" if tts is None else
            f"{LABEL} and {native_tts.LABEL} can run here", "fix": None, "checks": checks}


def lacking(name, host, native) -> dict:
    runtime = native.runtime_missing(host._home())
    weights = _missing_weights(host)
    out = {"unsure": _refusal(where(host)), "weights": {WEIGHTS: weights} if weights else {},
           "images": [{"ref": RUNTIME, "bytes": runtime}] if runtime else [], "docker": None}
    tts = _tts(host)
    if tts is not None:
        more = native_tts.lacking(host, tts)
        out["unsure"] = out["unsure"] or more["unsure"]
        out["weights"].update(more["weights"])
        out["images"] += more["images"]
    return out


# ---- what changes the computer --------------------------------------------------------------------------------------

def _weights(name, host, progress):
    """Download the weights file when it is missing: None, else a result that needs attention. Bytes fetched in
    the result's "fetched_bytes" when it succeeded (a result with "status" is a failure)."""
    from . import services as s, weights
    found = where(host)
    if not weights.missing(WEIGHTS, base=found["model"]):
        return {"fetched_bytes": 0}
    size = weights.still_to_fetch(WEIGHTS, base=found["model"])
    s._say(progress, name, "download", f"downloading {LABEL} ({s._gb(size)})", folder=WEIGHTS, done_bytes=0,
           total_bytes=size)

    def relay(event):
        s._say(progress, name, "download", f"downloading {LABEL}: {s._gb(event['done_bytes'])} of "
               f"{s._gb(event['total_bytes'])}", folder=WEIGHTS, done_bytes=event["done_bytes"],
               total_bytes=event["total_bytes"])
    try:
        return {"fetched_bytes": weights.download(WEIGHTS, progress=relay, base=found["model"])["fetched_bytes"]}
    except (weights.WeightsError, OSError) as error:
        return s._result(name, "needs attention", f"the download of {LABEL} did not finish: {error}",
                         host.download_fix(name))


def _runtime(name, host, native, progress):
    """Build the program when it is missing: None, else a result that needs attention."""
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
    """`nsf services fetch`: the weights, and (unless `images` is False) the program built from source; nothing is
    started."""
    from . import services as s
    found = lacking(name, host, native)
    if found["unsure"]:
        return s._result(name, "needs attention", f"nothing was fetched for {LABEL}: {found['unsure']}", None)
    if not found["weights"] and not (images and found["images"]):
        return s._result(name, "already done", f"{LABEL} has everything it needs on this computer", fetched_bytes=0)
    check = preflight(name, host, native)
    if not check["ok"]:
        return s._result(name, "needs attention", check["detail"], check["fix"], reason=check["code"])
    got = _weights(name, host, progress)
    if got.get("status"):
        return {**got, "fix": f"nsf services fetch {name}"}
    fetched = got["fetched_bytes"]
    tts = _tts(host)
    if tts is not None:
        more = native_tts.fetch_weights(name, host, progress)
        if more.get("status"):
            return {**more, "fix": f"nsf services fetch {name}", "fetched_bytes": fetched}
        fetched += more["fetched_bytes"]
    if images:
        failed = _runtime(name, host, native, progress)
        if failed is None and tts is not None:
            failed = native_tts.install_runtime(name, host, tts, progress)
        if failed is not None:
            return {**failed, "fetched_bytes": fetched}
    return s._result(name, "done", f"{LABEL} has everything it needs on this computer"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), fetched_bytes=fetched)


def ensure(name, host, native, *, db=None, consent=False, progress=None, timeout=None, wait_ready=True, **_) -> dict:
    """As stack.services.ensure: fetched only with `consent`; then the launcher's settings and the two launchd agents
    are written, started, and, with `wait_ready`, waited for and checked against its contract rows (V1, V2, X1, X2,
    X4, X5)."""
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
    units = now.get("units") or {"asr": state}
    tts = _tts(host)
    if units["asr"] not in ("starting", "ready"):
        native.configure(home, where(host), run=host.run)
        s._say(progress, name, "start", f"starting {LABEL}, on the processor")
        started = native.start(run=host.run)
        if not started["ok"]:
            return s._result(name, "needs attention", f"{LABEL} did not start: {started['detail']}",
                             f"nsf services start {name}", state=status(name, host, native)["state"],
                             fetched_bytes=fetched)
    if tts is not None and units.get("tts") not in ("starting", "ready"):
        failed = native_tts.start(name, host, tts, progress)
        if failed is not None:
            return {**failed, "state": status(name, host, native)["state"], "fetched_bytes": fetched}
    if not wait_ready:
        return s._result(name, "done", f"{LABEL} is starting", state="starting", fetched_bytes=fetched,
                         held_bytes=0 if state == "starting" else now.get("memory_bytes") or 0, by_unit=True)
    waited = wait(name, host, native, timeout=timeout, progress=progress, db=db, started=True)
    if waited["status"] == "needs attention":
        return {**waited, "fetched_bytes": fetched}
    checked = contract_rows(tts is not None)
    if checked["code"] != 0:
        return s._result(name, "needs attention", f"{waited['detail']}, but {checked['said']}",
                         f"nsf services probe {name}", state="ready", fetched_bytes=fetched,
                         contract=checked["rows"])
    return s._result(name, "done", f"{waited['detail']}; {checked['said']}"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), state="ready", fetched_bytes=fetched,
                     contract=checked["rows"])


def contract_rows(with_tts=False) -> dict:
    """{"code", "rows", "said"}: the rows of the speech recognition endpoint (V1, V2, X1, X2, X4, X5) and, when this Mac
    runs it, of speech synthesis (V3, V4, V5, X1, X2, X5; rows "tts.V3" ...), run now."""
    from . import contract
    ends = ("asr", "tts") if with_tts else ("asr",)
    try:
        report = contract.probe(["voice"], only=("V1", "V2", "X1", "X2", "X4", "X5") + (("V3", "V4", "V5") if with_tts
                                                                                          else ()))
    except (OSError, ValueError) as error:
        return {"code": 2, "rows": {}, "said": f"its contract rows could not be run ({type(error).__name__})"}
    found = [r for r in report["services"][0]["results"] if r["endpoint"] in ends]
    rows = {(r["row"] if r["endpoint"] == "asr" else f"{r['endpoint']}.{r['row']}"): r["status"] for r in found}
    code = contract.exit_code({"services": [{"results": found}]})
    passed = sorted(k for k, v in rows.items() if v == "pass")
    if code == 0:
        return {"code": 0, "rows": rows, "said": f"its contract rows pass ({', '.join(passed)})"}
    bad = sorted(f"{k} {v.replace('_', ' ')}" for k, v in rows.items() if v not in ("pass", "skipped", "not_applicable"))
    return {"code": code, "rows": rows, "said": f"of its contract rows, {', '.join(bad)}"}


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
    units = now.get("units") or {"asr": now["state"]}
    if all(v in ("stopped", "not_installed") or (v == "cannot_run" and not now.get("step")) for v in units.values()):
        return s._result(name, "already done", f"{LABEL} is not running", state=now["state"])
    tts = _tts(host)
    for unit, label, key in ((native, LABEL, "asr"), (tts, native_tts.LABEL, "tts")):
        idle = unit is None or units.get(key) in ("stopped", "not_installed")
        done = {"ok": True} if idle else unit.stop(run=host.run)
        if not done["ok"]:
            return s._result(name, "needs attention", f"{label} did not stop: {done['detail']}",
                             f"nsf services stop {name}", state=status(name, host, native)["state"])
    return s._result(name, "done", f"{LABEL} is stopped" if tts is None else
                     f"{LABEL} and {native_tts.LABEL} are stopped", state="stopped")
