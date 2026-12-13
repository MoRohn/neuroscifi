"""The services a provider runs without containers (machine/ providers whose `containers` is false): on a Mac, memory by
meaning (deploy/macos/providers.json `memory-server-mps`, run by machine/darwin/memory.py, MS-20; here), voice
(stack/native_voice.py, MS-21, MS-22), the local model (stack/native_model.py, MS-24b) and the vision model
(stack/native_vision.py, mac-vision).

stack.services hands each call over to the function of the same name here when `runner(name, host)` finds one; on
Linux it never does (every Linux provider runs today's containers), so nothing of the Spark's path passes here. The
results have the shapes stack.services gives (status, preflight, ensure, wait, stop, lacking, fetch), so setup,
`nsf start`, `nsf services` and `nsf check` read them unchanged. Its Python packages are reported as an "image" of
their own (RUNTIME): one more download, sized and fetched with the owner's yes like an image."""
from __future__ import annotations

from .. import machine

RUNTIME = "the memory server's Python packages"
EMBED, RERANK = "qwen3-embedding-0.6b", "qwen3-reranker-0.6b"


def runner(name, host):
    """The machine's runner of `name`'s provider when that provider runs without containers, else None."""
    from . import services
    found = services.provider(name)
    if not found.ok or found.provider is None or found.provider.containers:
        return None
    make = getattr(machine.current().providers, "runner", None)
    return make(found.provider, repo=host.repo, home=host._home()) if make is not None else None


def where(host) -> dict:
    """The model folders, ports, key, served names and the catalog's file lines, as deploy/memory/run.sh resolves
    them (its env files and the owner's override, never the environment alone), and the owner's NSF_MEMORY_MAC_STEP."""
    from . import services, weights
    found = services._memory_settings(host)
    files = services._env_files("memory", host)

    def named(key, default):
        return host.setting(files, key)["value"] or default
    catalog = weights.catalog()
    return {"embed_model": services.weights_dir(EMBED, host), "rerank_model": services.weights_dir(RERANK, host),
            "key_file": found["key_file"], "bind": found["bind"], "error": found["error"],
            "embed_port": found["embed_port"], "rerank_port": found["rerank_port"],
            "embed_name": named("NSF_MEMORY_EMBED_SERVED_NAME", EMBED),
            "rerank_name": named("NSF_MEMORY_RERANK_SERVED_NAME", RERANK),
            "files": {"embed": catalog[EMBED]["files"], "rerank": catalog[RERANK]["files"]},
            "step": host.setting(files, "NSF_MEMORY_MAC_STEP")["value"] or None}


def _refusal(found, native) -> str | None:
    if found["error"]:
        return found["error"]
    if found["bind"] != "127.0.0.1":
        return f"on a Mac its forwarder listens on 127.0.0.1 only (NSF_MEMORY_BIND is {found['bind']})"
    if found["step"] and found["step"] not in native.STEPS:
        return f"NSF_MEMORY_MAC_STEP is {found['step']!r}, not one of {', '.join(native.STEPS)}"
    return None


# ---- read only ------------------------------------------------------------------------------------------------------

def status(name, host, native, *, db=None) -> dict:
    if name == "vision":
        from . import native_vision
        return native_vision.status(name, host, native, db=db)
    if name == "model":
        from . import native_model
        return native_model.status(name, host, native, db=db)
    if name == "search":
        from . import native_search
        return native_search.status(name, host, native, db=db)
    if name == "voice":
        from . import native_voice
        return native_voice.status(name, host, native, db=db)
    from . import services as s
    stack = s.STACK[name]
    home = host._home()
    chosen = native.step(home)
    out = {"service": name, "label": stack.label, "gives": stack.gives, "containers": {}, "provider": native.provider.id,
           "memory_bytes": int((chosen[0] if chosen else native.LADDER[0]).cap_gib * native.GIB)}
    found = where(host)
    refused = _refusal(found, native)
    if refused:
        return s._with_state(out, "cannot_run", refused, None, reason="no_provider")
    weights = s._missing_weights(name, host)
    runtime = native.runtime_missing(home)
    if weights or runtime:
        fetch = sum(weights.values())
        out["missing"] = {"weights": sorted(weights), "images": [RUNTIME] if runtime else [],
                          "download_bytes": fetch, "image_bytes": runtime,
                          "image_sizes": {RUNTIME: runtime} if runtime else {}}
        sizes = ([f"{s._gb(fetch)} of weights"] if fetch else []) + \
            ([f"its Python packages (about {s._gb(runtime)})"] if runtime else [])
        return s._with_state(out, "not_installed", f"it needs {' and '.join(sizes)} from the internet",
                             host.download_fix(name), missing_what=(["the weights"] if weights else [])
                             + ([RUNTIME] if runtime else []))
    if chosen is None or not native.installed(home):
        return s._with_state(out, "stopped", f"{stack.label} is installed and not started yet",
                             f"nsf services start {name}")
    step, why = chosen
    if step.args is None:
        return s._with_state(out, "cannot_run", f"memory is ranked by its words on this Mac: {why}",
                             f"nsf setup --without {name}", reason="low_memory", step=step.name)
    now = native.state(home, found)
    out["step"] = step.name
    said = f"{native.describe(step)} ({why})"
    if now["refused"]:
        return s._with_state(out, "failing", f"{stack.label} was not started: {now['refused']}",
                             f"nsf services fetch {name} --yes")
    unread = [v for v in (now["server"], now["forward"]) if isinstance(v, machine.Unreadable)]
    if unread:
        return s._with_state(out, "failing", f"whether {stack.label} runs cannot be told: {unread[0].reason}",
                             f"nsf services restart {name}")
    running = [part for part in ("server", "forward") if now[part] == "running"]
    if len(running) == 2 and now["answers"] and all(now["answers"].values()):
        return s._with_state(out, "ready", f"{stack.label} runs and answers, {said}", None)
    if running:
        # a launcher that has not written its pid file yet is still starting (launchd starts the two one by one)
        if now["started"] is None or now["started"] < native.START_WINDOW:
            return s._with_state(out, "starting", f"{stack.label} is starting, {said}", f"nsf services wait {name}")
        log = next(i["path"] for i in native.provider.installs if i["role"] == "log")
        return s._with_state(out, "failing", f"{stack.label} runs but does not answer; see {log}",
                             f"nsf services restart {name}")
    return s._with_state(out, "stopped", f"{stack.label} is stopped", f"nsf services start {name}")


def preflight(name, host, native, *, run=None) -> dict:
    """Whether it can be installed and run here: its settings, and the disk the downloads take on each disk they
    land on (the weights, and the Python packages in their own folder)."""
    if name == "vision":
        from . import native_vision
        return native_vision.preflight(name, host, native, run=run)
    if name == "model":
        from . import native_model
        return native_model.preflight(name, host, native, run=run)
    if name == "search":
        from . import native_search
        return native_search.preflight(name, host, native, run=run)
    if name == "voice":
        from . import native_voice
        return native_voice.preflight(name, host, native, run=run)
    from . import services as s
    label = s.STACK[name].label
    found = where(host)
    refused = _refusal(found, native)
    if refused:
        return s._verdict(name, host, "no_provider", refused, [{"check": "provider", "ok": False, "detail": refused}])
    checks = [{"check": "provider", "ok": True, "detail": f"{label} can be served by {native.provider.runtime}"}]
    home = host._home()
    need = [{"path": s.weights_dir(folder, host), "bytes": size, "what": "the weights"}
            for folder, size in s._missing_weights(name, host).items() if size]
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
    return {"ok": True, "code": "ok", "detail": f"{label} can run here", "fix": None, "checks": checks}


def lacking(name, host, native) -> dict:
    if name == "vision":
        from . import native_vision
        return native_vision.lacking(name, host, native)
    if name == "model":
        from . import native_model
        return native_model.lacking(name, host, native)
    if name == "search":
        from . import native_search
        return native_search.lacking(name, host, native)
    if name == "voice":
        from . import native_voice
        return native_voice.lacking(name, host, native)
    from . import services as s
    runtime = native.runtime_missing(host._home())
    return {"unsure": _refusal(where(host), native), "weights": s._missing_weights(name, host),
            "images": [{"ref": RUNTIME, "bytes": runtime}] if runtime else [], "docker": None}


# ---- what changes the computer --------------------------------------------------------------------------------------

def _runtime(name, host, native, progress):
    """Install the Python packages when they are missing: None, else a result that needs attention."""
    from . import services as s
    if not native.runtime_missing(host._home()):
        return None
    s._say(progress, name, "image", f"installing {RUNTIME} (about {s._gb(native.RUNTIME_DOWNLOAD)} from the internet)",
           image=RUNTIME)
    why = native.install_runtime(host._home(), run=host.run, which=host.which)
    if why:
        return s._result(name, "needs attention", f"{RUNTIME} could not be installed: {why}", host.download_fix(name))
    return None


def fetch(name, host, native, *, progress=None, images=True) -> dict:
    """`nsf services fetch`: the weights, and (unless `images` is False) the Python packages; nothing is started."""
    if name == "vision":
        from . import native_vision
        return native_vision.fetch(name, host, native, progress=progress, images=images)
    if name == "model":
        from . import native_model
        return native_model.fetch(name, host, native, progress=progress, images=images)
    if name == "search":
        from . import native_search
        return native_search.fetch(name, host, native, progress=progress, images=images)
    if name == "voice":
        from . import native_voice
        return native_voice.fetch(name, host, native, progress=progress, images=images)
    from . import services as s
    label = s.STACK[name].label
    found = lacking(name, host, native)
    if found["unsure"]:
        return s._result(name, "needs attention", f"nothing was fetched for {label}: {found['unsure']}", None)
    if not found["weights"] and not (images and found["images"]):
        return s._result(name, "already done", f"{label} has everything it needs on this computer", fetched_bytes=0)
    check = preflight(name, host, native)
    if not check["ok"]:
        return s._result(name, "needs attention", check["detail"], None, reason=check["code"])
    got = s._fetch(name, host, progress, images=False)
    if got is not None and got.get("status"):
        return {**got, "fix": f"nsf services fetch {name}"}
    fetched = (got or {}).get("fetched_bytes", 0)
    if images:
        failed = _runtime(name, host, native, progress)
        if failed is not None:
            return {**failed, "fetched_bytes": fetched}
    return s._result(name, "done", f"{label} has everything it needs on this computer"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), fetched_bytes=fetched)


def ensure(name, host, native, *, db=None, consent=False, progress=None, timeout=None, wait_ready=True,
           **_) -> dict:
    """As stack.services.ensure: fetched only with `consent`; then the launcher's settings and the two launchd
    agents are written for the step this Mac gets (each time it is brought up: the step follows the Mac), started,
    and, with `wait_ready`, waited for and checked against its contract rows (M1-M5, X1, X2, X4, X5)."""
    if name == "vision":
        from . import native_vision
        return native_vision.ensure(name, host, native, db=db, consent=consent, progress=progress, timeout=timeout,
                                    wait_ready=wait_ready)
    if name == "model":
        from . import native_model
        return native_model.ensure(name, host, native, db=db, consent=consent, progress=progress, timeout=timeout,
                                   wait_ready=wait_ready)
    if name == "search":
        from . import native_search
        return native_search.ensure(name, host, native, db=db, consent=consent, progress=progress, timeout=timeout,
                                    wait_ready=wait_ready)
    if name == "voice":
        from . import native_voice
        return native_voice.ensure(name, host, native, db=db, consent=consent, progress=progress, timeout=timeout,
                                   wait_ready=wait_ready)
    from . import services as s
    label = s.STACK[name].label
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
            return s._result(name, "needs attention", f"{label} is not installed: it needs a download of about "
                             f"{s._gb(size)} from the internet, which needs your yes", host.download_fix(name),
                             state=state, download_bytes=missing["download_bytes"],
                             image_bytes=missing["image_bytes"])
        got = fetch(name, host, native, progress=progress)
        if got["status"] == "needs attention":
            return {**got, "state": "not_installed"}
        fetched = got.get("fetched_bytes", 0)
    if state != "starting":
        if native.metal(home, run=host.run) is None and not where(host)["step"]:
            s._say(progress, name, "start", "checking whether Apple's GPU works under the memory server's sandbox "
                   "profile (once)")
        chosen = native.configure(home, where(host), run=host.run, override=where(host)["step"])
        if chosen["step"].args is None:
            return s._result(name, "needs attention", f"memory is ranked by its words on this Mac: {chosen['why']}",
                             f"nsf setup --without {name}", state="cannot_run", reason="low_memory",
                             fetched_bytes=fetched)
        s._say(progress, name, "start", f"starting {label}, {native.describe(chosen['step'])}")
        started = native.start(run=host.run)
        if not started["ok"]:
            return s._result(name, "needs attention", f"{label} did not start: {started['detail']}",
                             f"nsf services start {name}", state=status(name, host, native)["state"],
                             fetched_bytes=fetched)
    if not wait_ready:
        return s._result(name, "done", f"{label} is starting", state="starting", fetched_bytes=fetched,
                         held_bytes=0 if state == "starting" else now.get("memory_bytes") or 0, by_unit=True)
    waited = wait(name, host, native, timeout=timeout, progress=progress, db=db, started=True)
    if waited["status"] == "needs attention":
        return {**waited, "fetched_bytes": fetched}
    checked = contract_rows(name)
    if checked["code"] != 0:
        return s._result(name, "needs attention", f"{waited['detail']}, but {checked['said']}",
                         f"nsf services probe {name}", state="ready", fetched_bytes=fetched,
                         contract=checked["rows"])
    return s._result(name, "done", f"{waited['detail']}; {checked['said']}"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), state="ready", fetched_bytes=fetched,
                     contract=checked["rows"])


def contract_rows(name) -> dict:
    """{"code": contract.exit_code, "rows": {row: status, ...}, "said"}: the service's contract rows run now."""
    from . import contract
    try:
        report = contract.probe([name])
    except (OSError, ValueError) as error:
        return {"code": 2, "rows": {}, "said": f"its contract rows could not be run ({type(error).__name__})"}
    rows = {}
    for r in report["services"][0]["results"]:
        key = r["row"]
        if rows.get(key) in (None, "pass", "not_applicable", "skipped"):
            rows[key] = r["status"]
    code = contract.exit_code(report)
    passed = sorted(k for k, v in rows.items() if v == "pass")
    if code == 0:
        said = f"its contract rows pass ({', '.join(passed)})"
    else:
        bad = sorted(f"{k} {v.replace('_', ' ')}" for k, v in rows.items()
                     if v not in ("pass", "skipped", "not_applicable"))
        said = f"of its contract rows, {', '.join(bad)}"
    return {"code": code, "rows": rows, "said": said}


def wait(name, host, native, *, timeout=None, progress=None, db=None, started=False) -> dict:
    if name == "vision":
        from . import native_vision
        return native_vision.wait(name, host, native, timeout=timeout, progress=progress, db=db, started=started)
    if name == "model":
        from . import native_model
        return native_model.wait(name, host, native, timeout=timeout, progress=progress, db=db, started=started)
    if name == "search":
        from . import native_search
        return native_search.wait(name, host, native, timeout=timeout, progress=progress, db=db, started=started)
    if name == "voice":
        from . import native_voice
        return native_voice.wait(name, host, native, timeout=timeout, progress=progress, db=db, started=started)
    from . import services as s
    label = s.STACK[name].label
    now = status(name, host, native, db=db)
    if now["state"] == "ready":
        return s._result(name, "already done", now["detail"], state="ready")
    if now["state"] != "starting" and not (started and now["state"] == "stopped"):
        return s._result(name, "needs attention", s._is(label, now), now["fix"], state=now["state"])
    s._say(progress, name, "wait", f"waiting for {label}")
    limit = float(timeout) if timeout is not None else native.START_WINDOW
    began = host.monotonic()
    while host.monotonic() - began < limit:
        now = status(name, host, native, db=db)
        if now["state"] in ("ready", "failing", "cannot_run"):
            break
        host.sleep(s.POLL)
    now = status(name, host, native, db=db)
    if now["state"] != "ready":
        return s._result(name, "needs attention", s._is(label, now), now["fix"] or f"nsf services restart {name}",
                         state=now["state"])
    return s._result(name, "done", now["detail"].replace(" runs and answers", " is ready", 1), state="ready")


def stop(name, host, native, *, db=None) -> dict:
    if name == "vision":
        from . import native_vision
        return native_vision.stop(name, host, native, db=db)
    if name == "model":
        from . import native_model
        return native_model.stop(name, host, native, db=db)
    if name == "search":
        from . import native_search
        return native_search.stop(name, host, native, db=db)
    if name == "voice":
        from . import native_voice
        return native_voice.stop(name, host, native, db=db)
    from . import services as s
    label = s.STACK[name].label
    now = status(name, host, native, db=db)
    if now["state"] in ("stopped", "not_installed") or (now["state"] == "cannot_run" and not now.get("step")):
        return s._result(name, "already done", f"{label} is not running", state=now["state"])
    done = native.stop(run=host.run)
    if not done["ok"]:
        return s._result(name, "needs attention", f"{label} did not stop: {done['detail']}",
                         f"nsf services stop {name}", state=status(name, host, native)["state"])
    return s._result(name, "done", f"{label} is stopped", state="stopped")
