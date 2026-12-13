"""The search engine on a Mac, as a service without today's containers on this computer (deploy/macos/providers.json
`searxng-vm`, run by machine/darwin/container_runtime.py, MS-19): the functions stack/native.py hands the stack
service `search` to.

The container is the Spark's: webcortex/providers/searxng.py's Container (the pinned image by digest, the same
run_args, the honest-User-Agent patch and its header probe), given the docker command and environment of the runtime
chosen on this Mac. What differs is where it runs (a small Linux virtual machine) and one gate: search is "ready" only
once the control M7 (deploy/macos/search/loopback.py) has passed on this Mac since its machine last started; a control
that fails, or cannot be run, leaves it blocked (state cannot_run, reason "blocked", decision D1) and its container
stopped. The results have the shapes stack.services gives, so setup, `nsf start`, `nsf services` and `nsf check` read
them unchanged. The three programs and the machine's disk are reported as an "image" of their own (RUNTIME)."""
from __future__ import annotations

import json

from .. import machine

RUNTIME = "the search engine's virtual machine (Colima, Lima and the docker command, and the machine's disk)"
LABEL = "the search engine"
D1 = "it stays off until the control M7 passes on this Mac (decision D1)"


def _image():
    from ..webcortex.providers.searxng import IMAGE
    return IMAGE


def _image_bytes() -> int:
    from . import services
    return services.IMAGE_BYTES["searxng"]


def container(host, native, *, url=None):
    """The Spark's Container, through this Mac's runtime (its docker command and environment)."""
    from urllib.parse import urlsplit
    from ..webcortex.providers.searxng import DEFAULT_URL, Container
    home = host._home()
    docker, env = native.docker(home)
    parts = urlsplit(url or DEFAULT_URL)

    def runner(argv, **kw):
        return native.container_run(argv, env=env, **kw)
    return Container(host=parts.hostname or "127.0.0.1", port=parts.port or 80, docker=docker, runner=runner)


def _desktop_down(native, home) -> str | None:
    from ..machine.darwin import container_runtime as cr
    if native.runtime(home) != cr.DOCKER_DESKTOP or native.engine_answers(home):
        return None
    return "Docker Desktop is installed on this Mac but does not run: start it, then run the same command again"


def _blocked(native, home, detail) -> str:
    from ..machine.darwin import container_runtime as cr
    said = f"{LABEL} is blocked on this Mac: {detail}; {D1}"
    if native.runtime(home) == cr.DOCKER_DESKTOP:
        said += (". Docker Desktop opens this Mac's own services to every container (host.docker.internal), and "
                 "NeuroSciFi cannot close that inside Docker Desktop; NeuroSciFi's own small virtual machine can run "
                 "it instead: NSF_SEARCH_RUNTIME=colima nsf setup --with search")
    return said


def _image_present(native, home) -> bool:
    return native.docker_run(home, ["image", "inspect", "--format", "{{.Id}}", _image()], 30).returncode == 0


def _container_state(native, home) -> str | None:
    """running | stopped | None (no container of NeuroSciFi's by that name)."""
    done = native.docker_run(home, ["inspect", "--type", "container", "--format",
                                    "{{.State.Running}} {{index .Config.Labels \"neuroscifi.component\"}}",
                                    "neuroscifi-searxng"], 30)
    words = (done.stdout or "").split() if done.returncode == 0 else []
    if len(words) != 2 or words[1] != "searxng":
        return None
    return "running" if words[0] == "true" else "stopped"


# ---- read only ------------------------------------------------------------------------------------------------------

def status(name, host, native, *, db=None) -> dict:
    from . import services as s
    stack = s.STACK[name]
    home = host._home()
    out = {"service": name, "label": stack.label, "gives": stack.gives, "containers": {}, "provider": native.provider.id,
           "runtime": native.runtime(home), "memory_bytes": native.pins()["vm"]["memory_gib"] * native.GIB}
    why = native.cannot_start(home, run=host.run)
    if why:
        return s._with_state(out, "cannot_run", why, None, reason="no_provider")
    down = _desktop_down(native, home)
    if down:
        return s._with_state(out, "cannot_run", down, None, reason="docker_down")
    runtime = native.runtime_missing(home)
    if runtime:
        size = runtime + _image_bytes()
        out["missing"] = {"weights": [], "images": [RUNTIME, _image()], "download_bytes": 0, "image_bytes": size,
                          "image_sizes": {RUNTIME: runtime, _image(): _image_bytes()}}
        return s._with_state(out, "not_installed", f"{LABEL} needs its virtual machine and its image, about "
                             f"{s._gb(size)} from the internet", host.download_fix(name),
                             missing_what=[RUNTIME, "its image"])
    if not native.installed(home):
        return s._with_state(out, "stopped", f"{LABEL} is installed and not started yet", f"nsf services start {name}")
    vm = native.vm_state(home)
    if isinstance(vm, machine.Unreadable):
        return s._with_state(out, "failing", f"whether its virtual machine runs cannot be told: {vm.reason}",
                             f"nsf services restart {name}")
    if vm != "running":
        return s._with_state(out, "stopped", f"{LABEL} and its virtual machine are stopped", f"nsf services start {name}")
    log = next((i["path"] for i in native.provider.installs if i["role"] == "log"), "its log")
    started = native.started(home)
    young = started is None or started < native.START_WINDOW
    if not native.engine_answers(home):
        if young:
            return s._with_state(out, "starting", f"{LABEL}'s virtual machine is starting", f"nsf services wait {name}")
        return s._with_state(out, "failing", f"{LABEL}'s virtual machine runs, but its Docker does not answer; see {log}",
                             f"nsf services restart {name}")
    if not _image_present(native, home):
        out["missing"] = {"weights": [], "images": [_image()], "download_bytes": 0, "image_bytes": _image_bytes(),
                          "image_sizes": {_image(): _image_bytes()}}
        return s._with_state(out, "not_installed", f"{LABEL} needs its image, about {s._gb(_image_bytes())} from the "
                             "internet", host.download_fix(name), missing_what=["the image"])
    record = native.read_record(home)
    state = _container_state(native, home)
    if state != "running":
        if record and record["verdict"] != "pass":
            return s._with_state(out, "cannot_run", _blocked(native, home, record.get("detail") or "the control failed"),
                                 f"nsf services start {name}", reason="blocked")
        return s._with_state(out, "stopped", f"{LABEL} is stopped (its virtual machine runs)",
                             f"nsf services start {name}")
    boot = native.boot_id(home)
    if record is None or not boot or record.get("boot_id") != boot:
        if young:
            return s._with_state(out, "starting", f"{LABEL} is being checked (control M7)", f"nsf services wait {name}")
        return s._with_state(out, "cannot_run", _blocked(native, home, "it has not been checked since its virtual "
                                                         "machine started"), f"nsf services start {name}",
                             reason="blocked")
    if record["verdict"] != "pass":
        return s._with_state(out, "cannot_run", _blocked(native, home, record.get("detail") or "the control failed"),
                             f"nsf services start {name}", reason="blocked")
    if container(host, native)._answers():
        return s._with_state(out, "ready", f"{LABEL} runs and answers, in a small Linux virtual machine; checked: it "
                             "cannot reach this Mac's own services", None)
    if young:
        return s._with_state(out, "starting", f"{LABEL} is starting", f"nsf services wait {name}")
    return s._with_state(out, "failing", f"{LABEL} runs but does not answer; see {log}", f"nsf services restart {name}")


def preflight(name, host, native, *, run=None) -> dict:
    """Whether it can be installed and run here: the machine can start on this Mac (or Docker Desktop runs), this
    Mac's disk for the programs and the machine's disks, and the engine's own free disk for the image."""
    from . import services as s
    home = host._home()
    why = native.cannot_start(home, run=host.run) or _desktop_down(native, home)
    if why:
        code = "docker_down" if why.startswith("Docker Desktop") else "no_provider"
        return s._verdict(name, host, code, why, [{"check": "provider", "ok": False, "detail": why}])
    checks = [{"check": "provider", "ok": True, "detail": f"{LABEL} can be served by {native.provider.runtime}"}]
    need = []
    if native.runtime_missing(home):
        need.append({"path": native.place("vm", home), "bytes": native.disk_need(), "what": RUNTIME})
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
        detail = (f"{' and '.join(entry['what'])} may take up to {s._gb(entry['bytes'])} of disk; {s._gb(free)} is "
                  "free" + (f", and the services before it take about {s._gb(before)} of that" if before else ""))
        checks.append({"check": "disk", "ok": ok, "detail": detail, "need_bytes": entry["bytes"], "free_bytes": free})
        if not ok:
            return s._verdict(name, host, "low_disk", f"not enough free disk: {detail}", checks)
    for device, entry in by_device.items():
        earlier[device] = earlier.get(device, 0) + entry["bytes"]
    return {"ok": True, "code": "ok", "detail": f"{LABEL} can run here", "fix": None, "checks": checks}


def lacking(name, host, native) -> dict:
    home = host._home()
    runtime = native.runtime_missing(home)
    images = [{"ref": RUNTIME, "bytes": runtime}, {"ref": _image(), "bytes": _image_bytes()}] if runtime else []
    return {"unsure": None, "weights": {}, "images": images, "docker": None}


# ---- what changes the computer --------------------------------------------------------------------------------------

def _engine(name, host, native, progress, timeout=None) -> dict | None:
    """Write the machine's settings and agent, start it, and wait for its Docker: None when it answers, else a result
    that needs attention."""
    from . import services as s
    from ..webcortex.providers.searxng import default_config_dir
    home = host._home()
    native.configure(home, default_config_dir())
    if native.engine_answers(home):
        return None
    s._say(progress, name, "start", f"starting {LABEL}'s virtual machine (the first start downloads its disk)")
    started = native.start(home, run=host.run)
    if not started["ok"]:
        return s._result(name, "needs attention", f"{LABEL}'s virtual machine did not start: {started['detail']}",
                         f"nsf services start {name}", state="stopped")
    limit = float(timeout) if timeout is not None else native.START_WINDOW
    began = host.monotonic()
    while not native.engine_answers(home):
        if host.monotonic() - began > limit:
            log = next((i["path"] for i in native.provider.installs if i["role"] == "log"), "its log")
            return s._result(name, "needs attention", f"{LABEL}'s virtual machine did not answer within "
                             f"{int(limit)} s; see {log}", f"nsf services restart {name}", state="starting")
        host.sleep(s.POLL)
    return None


def _pull(name, host, native, progress) -> dict | None:
    """Pull the pinned image into the engine, after asking the engine for its free disk."""
    from . import services as s
    home = host._home()
    if _image_present(native, home):
        return None
    free = native.engine_free(home)
    if free is not None and free - _image_bytes() < s.DISK_MARGIN:
        return s._result(name, "needs attention", f"not enough free disk in {LABEL}'s virtual machine: its image needs "
                         f"about {s._gb(_image_bytes())} and {s._gb(free)} is free there", None, reason="low_disk")
    s._say(progress, name, "image", f"downloading {LABEL}'s image ({s._gb(_image_bytes())})", image=_image())
    done = native.docker_run(home, ["pull", "--", _image()], 1800)
    if done.returncode != 0:
        why = ((done.stderr or "").strip().splitlines() or [""])[-1][:200]
        return s._result(name, "needs attention", f"{LABEL}'s image could not be downloaded" + (f" ({why})" if why
                                                                                              else ""),
                         host.download_fix(name))
    return None


def fetch(name, host, native, *, progress=None, images=True) -> dict:
    """`nsf services fetch search`: the three pinned programs, then (unless `images` is False) the machine (started
    for it, its disk downloaded by Colima) and the image pulled into it; a machine started here is stopped again."""
    from . import services as s
    home = host._home()
    found = lacking(name, host, native)
    if not found["images"] and (not images or _image_present(native, home)):
        return s._result(name, "already done", f"{LABEL} has everything it needs on this computer", fetched_bytes=0)
    check = preflight(name, host, native)
    if not check["ok"]:
        return s._result(name, "needs attention", check["detail"], check["fix"], reason=check["code"])
    fetched = 0
    if native.runtime_missing(home) - native.disk_image_missing(home):
        s._say(progress, name, "image", "downloading Colima, Lima and the docker command (about 64 MB), each checked "
               "against its sha256", image=RUNTIME)
        why = native.install_runtime(home)
        if why:
            return s._result(name, "needs attention", f"{RUNTIME} could not be installed: {why}", host.download_fix(name))
        fetched += sum(d["size"] for d in native.pins()["downloads"])
    if not images:
        return s._result(name, "done", f"{LABEL}'s programs are on this computer", fetched_bytes=fetched)
    was_running = native.vm_state(home) == "running"
    failed = _engine(name, host, native, progress) or _pull(name, host, native, progress)
    if not was_running:
        native.stop(home, run=host.run)
    if failed:
        return {**failed, "fetched_bytes": fetched}
    return s._result(name, "done", f"{LABEL} has everything it needs on this computer", fetched_bytes=fetched)


def control(host, native=None) -> dict | None:
    """The control M7 run now (deploy/macos/search/loopback.py, in a throwaway container of the pinned image), its
    record written: its report, or None on a computer whose search engine is not this provider's."""
    from . import services as s
    native = native or s._native("search", host)
    if native is None or not hasattr(native, "control_argv"):
        return None
    home = host._home()
    done = host.run(native.control_argv(home), 240)
    try:
        report = json.loads(done.stdout or "")
    except ValueError:
        report = None
    if not isinstance(report, dict) or report.get("verdict") not in ("pass", "fail", "cannot_check"):
        why = ((getattr(done, "stderr", "") or "").strip().splitlines() or [""])[-1][:200]
        return {"verdict": "cannot_check", "detail": "the control could not be run" + (f" ({why})" if why else "")}
    return report


def ensure(name, host, native, *, db=None, consent=False, progress=None, timeout=None, wait_ready=True, **_) -> dict:
    """As stack.services.ensure: fetched only with `consent`; then the machine started and the image pulled; then the
    control M7 runs FIRST, in a throwaway container of the pinned image (loopback.py), so that the search engine never
    runs unchecked; only on a pass for the machine's current boot is the container started (Container.start: the
    pinned image, today's flags, the honest-User-Agent check), its restart policy then set to "no" (on a Mac the
    launcher starts it after each start of the machine, once the control passed again: vm_launch.py). Otherwise a
    container left running is stopped and search is blocked (decision D1)."""
    from . import services as s
    from ..webcortex.search import ProviderError
    from ..instance.errors import ValidationError
    home = host._home()
    now = status(name, host, native, db=db)
    state = now["state"]
    if state == "ready":
        return s._result(name, "already done", now["detail"], state="ready")
    if state == "failing" or (state == "cannot_run" and now.get("reason") != "blocked"):
        return s._result(name, "needs attention", now["detail"], now["fix"], state=state, reason=now.get("reason"))
    fetched = 0
    if state == "not_installed":
        missing = now["missing"]
        if not consent:
            size = missing["download_bytes"] + missing["image_bytes"]
            return s._result(name, "needs attention", f"{LABEL} is not installed: it needs a download of about "
                             f"{s._gb(size)} from the internet, which needs your yes", host.download_fix(name),
                             state=state, download_bytes=missing["download_bytes"], image_bytes=missing["image_bytes"])
        got = fetch(name, host, native, progress=progress, images=False)
        if got["status"] == "needs attention":
            return {**got, "state": "not_installed"}
        fetched = got.get("fetched_bytes", 0)
    failed = _engine(name, host, native, progress, timeout) or _pull(name, host, native, progress)
    if failed:
        return {**failed, "fetched_bytes": fetched}
    s._say(progress, name, "wait", "checking, before it starts, that the search engine cannot reach this Mac's own "
           "services (control M7)")
    report = control(host, native)
    boot = native.boot_id(home)
    if report["verdict"] != "pass" or not boot or report.get("boot_id") != boot:
        if _container_state(native, home) == "running":
            native.docker_run(home, ["stop", "--time", "15", "neuroscifi-searxng"], 60)
        detail = report["detail"] if report["verdict"] != "pass" else "the control's report is not of this start of " \
            "its virtual machine"
        return s._result(name, "needs attention", _blocked(native, home, detail), f"nsf services probe {name}",
                         state="cannot_run", reason="blocked", fetched_bytes=fetched, control=report.get("verdict"))
    s._say(progress, name, "start", f"starting {LABEL} (the pinned image, the same settings as on the DGX Spark)")
    try:
        box = container(host, native, url=_url(db))
        box.start(timeout=float(timeout) if timeout is not None else 120.0)
    except (ProviderError, ValidationError, OSError) as error:
        return s._result(name, "needs attention", f"{LABEL} did not start: {getattr(error, 'detail', None) or error}"[:500],
                         f"nsf services restart {name}", state=status(name, host, native)["state"],
                         fetched_bytes=fetched)
    # Docker never starts it on its own on a Mac: after each start of the machine, the launcher does, once the
    # control passed again (vm_launch.py); with Docker Desktop, nsf services start search does
    updated = native.docker_run(home, ["update", "--restart", "no", "neuroscifi-searxng"], 30)
    if updated.returncode != 0:     # it would start unchecked with the machine: removed, never left so
        native.docker_run(home, ["rm", "--force", "neuroscifi-searxng"], 60)
        why = ((updated.stderr or "").strip().splitlines() or [""])[-1][:200]
        return s._result(name, "needs attention", f"{LABEL} was stopped and removed: its restart policy could not be "
                         f"set to \"no\"{' (' + why + ')' if why else ''}", f"nsf services restart {name}",
                         state=status(name, host, native)["state"], fetched_bytes=fetched)
    return s._result(name, "done", f"{LABEL} is ready, in a small Linux virtual machine; {report['detail']}"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), state="ready", fetched_bytes=fetched,
                     control="pass")


def _url(db) -> str | None:
    """The address research uses for SearXNG (the individual's searxng_url, read only), else the default."""
    if not db:
        return None
    try:
        from ..webcortex.cli import _shared_config
        return _shared_config(db).searxng_url or None
    except Exception:               # an individual that cannot be read: the default address
        return None


def published(host, native) -> list[str]:
    """The addresses the search engine's container publishes on, asked of this Mac's runtime."""
    done = native.docker_run(host._home(), ["inspect", "--type", "container", "--format",
                                            "{{json .NetworkSettings.Ports}}", "neuroscifi-searxng"], 30)
    try:
        ports = json.loads(done.stdout or "{}") if done.returncode == 0 else {}
    except ValueError:
        return []
    return sorted({f"{p.get('HostIp')}:{p.get('HostPort')}" for bound in (ports or {}).values()
                   if isinstance(bound, list) for p in bound if isinstance(p, dict)})


def wait(name, host, native, *, timeout=None, progress=None, db=None, started=False) -> dict:
    from . import services as s
    now = status(name, host, native, db=db)
    if now["state"] == "ready":
        return s._result(name, "already done", now["detail"], state="ready")
    if now["state"] != "starting" and not (started and now["state"] == "stopped"):
        return s._result(name, "needs attention", s._is(LABEL, now), now["fix"], state=now["state"],
                         reason=now.get("reason"))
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
                         state=now["state"], reason=now.get("reason"))
    return s._result(name, "done", f"{LABEL} is ready", state="ready")


def stop(name, host, native, *, db=None) -> dict:
    """The container stopped and removed (Container.stop: only NeuroSciFi's), then NeuroSciFi's own machine stopped
    (a Docker Desktop is left running)."""
    from . import services as s
    home = host._home()
    now = status(name, host, native, db=db)
    if now["state"] in ("stopped", "not_installed") or (now["state"] == "cannot_run"
                                                         and now.get("reason") in ("no_provider", "docker_down")):
        return s._result(name, "already done", f"{LABEL} is not running", state=now["state"])
    if native.engine_answers(home):
        container(host, native).stop()
    done = native.stop(home, run=host.run)
    if not done["ok"]:
        return s._result(name, "needs attention", f"{LABEL}'s virtual machine did not stop: {done['detail']}",
                         f"nsf services stop {name}", state=status(name, host, native)["state"])
    return s._result(name, "done", f"{LABEL} is stopped", state="stopped")
