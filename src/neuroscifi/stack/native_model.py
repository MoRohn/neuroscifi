"""The local model on a Mac, as a service without containers: the functions stack/native.py hands the stack service
`model` to when deploy/macos/providers.json's `llama-cpp` (machine/darwin/model.py, MS-24b and MS-23) or, chosen at
setup, `vllm-metal` (machine/darwin/model_metal.py, MS-24a) serves it. Both serve the same 8-bit file on the same port
under the same agents; what differs is read from the runner (`native`): its program, whether it needs a compiler and
can run on the processor, its memory cap, and the further folder vllm-metal reads (the model's config and tokenizer).

The results have the shapes stack.services gives (status, preflight, ensure, wait, stop, lacking, fetch), so setup,
`nsf start`, `nsf services` and `nsf check` read them unchanged. The program built from source is reported as an
"image" of its own (RUNTIME). The model file is made here, not downloaded (owner decision D3): Qwen's BF16 weights
(61 GB) are downloaded, converted to the 8-bit file (about 32.5 GB) by the pinned converter, checked, and deleted;
the disk needed at the peak is both together. The settings are the Spark's (deploy/vllm/vllm.env and the owner's
~/.config/neuroscifi/inference/vllm.env): its port, key folder and KV cache figures, and on a Mac NSF_LLAMA_METAL=0,
which runs llama.cpp on the processor when Apple's GPU does not work under its sandbox profile (vllm-metal runs on
Apple's GPU only)."""
from __future__ import annotations

from pathlib import Path

from .. import machine

RUNTIME = "the local model's program, llama.cpp (built here from source)"      # llama-cpp's (its RUNTIME_LABEL)
LABEL = "the local model"
NO_TOOLS = "no_tools"
TIME = "an estimated 1 to 3 hours (not measured on a Mac), most of it the download and the conversion"
# Rows a Mac cannot pass yet, named rather than failed: X5 while the catalog pins no reference conversion (D3), X6
# while no reference rendering is packaged (MS-00a not run).
KNOWN_GAPS = ("X5", "X6")


def where(host) -> dict:
    """The model folders, port, key, served name, the file's checked line and the KV cache plan, as deploy/vllm/run.sh
    reads its settings (its env files and the owner's override, never the environment alone)."""
    from . import services, weights
    from ..machine.darwin import model
    files = services._env_files("model", host)

    def named(key):
        return host.setting(files, key)
    keys = ("NSF_VLLM_BIND", "NSF_VLLM_PORT", "NSF_INFERENCE_DIR", "NSF_VLLM_KV_CACHE_BYTES", "NSF_VLLM_MAX_LEN",
            "NSF_VLLM_MAX_SEQS", "NSF_LLAMA_METAL", "NSF_VLLM_SCHEDULING", "NSF_VLLM_BATCHED_TOKENS",
            "NSF_VLLM_TOOL_PARSER")
    got = {k: named(k) for k in keys}
    error = next((f"the setting {n} cannot be read for certain ({s['problem']}); write it plainly, as {n}=value"
                  for n, s in got.items() if s["problem"]), None)
    entry = weights.catalog()[model.WEIGHTS]
    recipe = entry["converted"]
    folder = got["NSF_INFERENCE_DIR"]["value"] or str(host._home() / ".config" / "neuroscifi" / "inference")
    plan, sizes = None, {"kv_bytes": 0, "max_seqs": 0}
    if error is None:
        try:
            sizes = {"kv_bytes": int(got["NSF_VLLM_KV_CACHE_BYTES"]["value"] or 13958643712),
                     "max_seqs": int(got["NSF_VLLM_MAX_SEQS"]["value"] or 8)}
            plan = model.kv_plan(sizes["kv_bytes"], int(got["NSF_VLLM_MAX_LEN"]["value"] or 32768),
                                 sizes["max_seqs"], recipe["kv_bytes_per_token"])
        except ValueError as refused:
            error = f"the KV cache settings do not fit a Mac: {refused}"
    metal = got["NSF_LLAMA_METAL"]["value"]
    if metal not in (None, "", "0", "1") and error is None:
        error = f"NSF_LLAMA_METAL is {metal!r}, not 0 or 1"
    # vLLM's own settings, read by vllm-metal only (a wrong one refuses that provider, never llama.cpp)
    scheduling = got["NSF_VLLM_SCHEDULING"]["value"] or "fcfs"
    batched = got["NSF_VLLM_BATCHED_TOKENS"]["value"] or None
    parser = got["NSF_VLLM_TOOL_PARSER"]["value"] or "hermes"
    vllm_error = (f"NSF_VLLM_SCHEDULING is {scheduling!r}, not fcfs or priority"
                  if scheduling not in ("fcfs", "priority") else
                  f"NSF_VLLM_BATCHED_TOKENS is {batched!r}, not a number of tokens"
                  if batched is not None and not batched.isdigit() else
                  f"NSF_VLLM_TOOL_PARSER is {parser!r}, not a parser's name" if not parser.isidentifier() else None)
    from ..machine.darwin import model_metal
    return {"model": services.weights_dir(model.WEIGHTS, host), "source": services.weights_dir(model.SOURCE_ENTRY, host),
            "file": recipe["file"], "key_file": f"{folder}/api_key", "error": error,
            "bind": got["NSF_VLLM_BIND"]["value"] or "127.0.0.1", "port": int(got["NSF_VLLM_PORT"]["value"] or 8811),
            "served_name": entry["served"], "files": weights.files_of(model.WEIGHTS), "metal": metal != "0",
            "config_dir": services.weights_dir(model_metal.CONFIG_ENTRY, host),
            "config_files": weights.catalog()[model_metal.CONFIG_ENTRY]["files"], **sizes,
            "scheduling": scheduling, "batched_tokens": int(batched) if batched and batched.isdigit() else None,
            "tool_parser": parser, "vllm_error": vllm_error, **(plan or {"ctx": 0, "slots": 0, "max_len": 0})}


def _refusal(found, native=None) -> str | None:
    if found["error"]:
        return found["error"]
    if native is not None and not getattr(native, "CAN_CPU", True) and found["vllm_error"]:
        return found["vllm_error"]
    if found["bind"] != "127.0.0.1":
        return f"on a Mac the local model listens on 127.0.0.1 only (NSF_VLLM_BIND is {found['bind']})"
    return None


def _missing(host, native=None) -> dict:
    """{"file": bool (the 8-bit file is not in place, checked), "download": bytes still to fetch for it (the BF16
    weights and the conversion's environment), "peak": disk the BF16 folder, the file and the conversion's environment
    take together, "made": the file's expected size, "config": bytes still to fetch of the config and tokenizer folder
    when the runner reads it (vllm-metal), else 0}."""
    from . import weights
    from ..machine.darwin import model, model_metal
    found = where(host)
    made = weights.converted(model.WEIGHTS)["expected_bytes"]
    config = weights.still_to_fetch(model_metal.CONFIG_ENTRY, base=found["config_dir"]) \
        if native is not None and model_metal.CONFIG_ENTRY in native.FOLDERS else 0
    if not weights.missing(model.WEIGHTS, base=found["model"]):
        return {"file": False, "download": 0, "peak": 0, "made": made, "config": config}
    fetch = weights.still_to_fetch(model.SOURCE_ENTRY, base=found["source"])
    return {"file": True, "download": fetch + model.CONVERT_DOWNLOAD, "peak": fetch + made + model.CONVERT_DISK,
            "made": made, "config": config}


def _runtime_label(native) -> str:
    return getattr(native, "RUNTIME_LABEL", RUNTIME)


def _use_settings(native, found) -> None:
    """The processor or Apple's GPU, from NSF_LLAMA_METAL, for a runner that can run on the processor (llama.cpp);
    vllm-metal runs on Apple's GPU only, whatever the setting."""
    native.metal = found["metal"] if getattr(native, "CAN_CPU", True) else True


# ---- read only ------------------------------------------------------------------------------------------------------

def status(name, host, native, *, db=None) -> dict:
    from . import services as s
    from ..machine.darwin import model
    stack = s.STACK[name]
    home = host._home()
    out = {"service": name, "label": stack.label, "gives": stack.gives, "containers": {}, "provider": native.provider.id,
           "memory_bytes": int(getattr(native, "CAP_GIB", model.CAP_GIB) * native.GIB)}
    found = where(host)
    _use_settings(native, found)
    refused = _refusal(found, native)
    if refused:
        return s._with_state(out, "cannot_run", refused, None, reason="no_provider")
    lack = _missing(host, native)
    runtime = native.runtime_missing(home)
    label = _runtime_label(native)
    if lack["file"] or lack["config"] or runtime:
        from ..machine.darwin import model_metal
        out["missing"] = {"weights": ([model.WEIGHTS] if lack["file"] else [])
                          + ([model_metal.CONFIG_ENTRY] if lack["config"] else []),
                          "images": [label] if runtime else [],
                          "download_bytes": lack["download"] + lack["config"], "image_bytes": runtime,
                          "image_sizes": {label: runtime} if runtime else {}}
        built = "built here from source" if getattr(native, "NEEDS_COMPILER", True) else "from pinned wheels"
        sizes = ([f"{s._gb(lack['download'])} from the internet (Qwen's own weights, converted here to an 8-bit file "
                  f"of about {s._gb(lack['made'])}, then deleted; {s._gb(lack['peak'])} of disk at the peak)"]
                 if lack["file"] else []) + \
            ([f"the model's config and tokenizer ({s._gb(lack['config'])})"] if lack["config"] else []) + \
            ([f"its program, {built} (about {s._gb(runtime)} to download)"] if runtime else [])
        return s._with_state(out, "not_installed", f"{LABEL} needs {' and '.join(sizes)}; {TIME}",
                             host.download_fix(name), missing_what=(["the weights"] if lack["file"] or lack["config"]
                                                                    else []) + ([label] if runtime else []))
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
    said = ("on Apple's GPU" if native.metal else "on the processor") + \
        ("" if getattr(native, "CAN_CPU", True) else " (vLLM with its Metal plugin)")
    if now["server"] == "running" and now["front"] == "running" and now["answers"]:
        return s._with_state(out, "ready", f"{LABEL} runs and answers, {said}", None)
    if "running" in (now["server"], now["front"]):
        if now["started"] is None or now["started"] < native.START_WINDOW:
            return s._with_state(out, "starting", f"{LABEL} is starting, {said} (it checks the 32 GB file first)",
                                 f"nsf services wait {name}")
        log = next(i["path"] for i in native.provider.installs if i["role"] == "log")
        return s._with_state(out, "failing", f"{LABEL} runs but does not answer; see {log}",
                             f"nsf services restart {name}")
    return s._with_state(out, "stopped", f"{LABEL} is stopped", f"nsf services start {name}")


def preflight(name, host, native, *, run=None) -> dict:
    """Whether it can be installed and run here: its settings, Apple's command line tools when the program is still
    to be built, and the disk at the peak (the BF16 weights and the file made from them together, the conversion's
    environment, the build), on each disk they land on."""
    from . import services as s
    from ..machine.darwin import model
    found = where(host)
    refused = _refusal(found, native)
    if refused:
        return s._verdict(name, host, "no_provider", refused, [{"check": "provider", "ok": False, "detail": refused}])
    checks = [{"check": "provider", "ok": True, "detail": f"{LABEL} can be served by {native.provider.runtime}"}]
    home = host._home()
    need = []
    lack = _missing(host, native)
    if lack["file"]:
        need.append({"path": found["model"], "bytes": lack["peak"] - model.CONVERT_DISK,
                     "what": "Qwen's weights and the 8-bit file made from them (at the peak)"})
        need.append({"path": native.convert_env(home), "bytes": model.CONVERT_DISK,
                     "what": "the conversion's Python environment"})
    if lack["config"]:
        need.append({"path": found["config_dir"], "bytes": lack["config"],
                     "what": "the model's config and tokenizer"})
    if getattr(native, "NEEDS_COMPILER", True) and (native.runtime_missing(home) or lack["file"]):
        tools = native.tools_missing(run=host.run)
        checks.append({"check": "tools", "ok": tools is None,
                       "detail": tools or "Apple's command line tools (a compiler) are installed"})
        if tools:
            out = s._verdict(name, host, NO_TOOLS, tools, checks)
            return {**out, "fix": "xcode-select --install"}
    if native.runtime_missing(home):
        need.append({"path": native.place("venv", home), "bytes": native.RUNTIME_DISK, "what": _runtime_label(native)})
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
    from ..machine.darwin import model, model_metal
    runtime = native.runtime_missing(host._home())
    lack = _missing(host, native)
    return {"unsure": _refusal(where(host), native),
            "weights": ({model.WEIGHTS: lack["download"]} if lack["file"] else {})
            | ({model_metal.CONFIG_ENTRY: lack["config"]} if lack["config"] else {}),
            "images": [{"ref": _runtime_label(native), "bytes": runtime}] if runtime else [], "docker": None}


# ---- what changes the computer --------------------------------------------------------------------------------------

def _make_file(name, host, native, progress):
    """Download Qwen's BF16 weights, convert them, check the file, delete the download: {"fetched_bytes"}, else a
    result that needs attention (one with "status")."""
    from . import services as s, weights
    from ..machine.darwin import model
    found = where(host)
    if not weights.missing(model.WEIGHTS, base=found["model"]):
        return {"fetched_bytes": 0}
    fetched = 0
    if weights.missing(model.SOURCE_ENTRY, base=found["source"]):
        size = weights.still_to_fetch(model.SOURCE_ENTRY, base=found["source"])
        s._say(progress, name, "download", f"downloading Qwen's weights for {LABEL} ({s._gb(size)})",
               folder=model.SOURCE_ENTRY, done_bytes=0, total_bytes=size)

        def relay(event):
            s._say(progress, name, "download", f"downloading Qwen's weights: {s._gb(event['done_bytes'])} of "
                   f"{s._gb(event['total_bytes'])}", folder=model.SOURCE_ENTRY, done_bytes=event["done_bytes"],
                   total_bytes=event["total_bytes"])
        try:
            fetched = weights.download(model.SOURCE_ENTRY, progress=relay, base=found["source"])["fetched_bytes"]
        except (weights.WeightsError, OSError) as error:
            return s._result(name, "needs attention", f"the download of Qwen's weights did not finish: {error}",
                             host.download_fix(name))
    # one conversion of the model at a time, asked without waiting: a second setup stops at once rather than read
    # 61 GB again and then wait for the first
    model_root = Path(found["model"]).parent
    try:
        with weights._locked(model_root, model.WEIGHTS, wait=False):
            if not weights.missing(model.WEIGHTS, base=found["model"]):     # made while this run downloaded
                return {"fetched_bytes": fetched}
            done = _check_and_convert(name, host, native, progress, found, fetched)
    except weights.Busy:
        return s._result(name, "needs attention", "another conversion of this model is running; try again when it "
                         "has finished", host.download_fix(name), fetched_bytes=fetched)
    except (weights.WeightsError, OSError, ValueError) as error:
        return s._result(name, "needs attention", f"the 8-bit file could not be made: {error}",
                         host.download_fix(name), fetched_bytes=fetched)
    if "status" in done:
        return done
    if done.get("stale"):
        s._say(progress, name, "convert", "this Mac's record of its first conversion was made with another converter, "
               "source or environment than the catalog's now, so it is stale: this conversion is recorded in its place")
    if done.get("first"):
        s._say(progress, name, "convert", f"the 8-bit file is made (sha256 {done['sha256']}): the catalog pins no "
               "reference conversion yet, so this one is recorded and a later conversion must match it")
    return {"fetched_bytes": fetched}


def _check_and_convert(name, host, native, progress, found, fetched) -> dict:
    """Under the conversion's lock: every BF16 file read again against its pin, whether downloaded now or found in
    place (the first conversion's file becomes this Mac's record, so nothing unchecked may reach the converter), then
    the conversion. convert()'s answer, else a result that needs attention (one with "status")."""
    from . import services as s, weights
    from ..machine.darwin import model
    s._say(progress, name, "verify", "checking Qwen's weights against their pins", folder=model.SOURCE_ENTRY)
    bad = weights.verify(model.SOURCE_ENTRY, base=found["source"], force=True)["bad"]
    if bad:
        return s._result(name, "needs attention", f"{len(bad)} of Qwen's weights files differ from their pins, so "
                         f"nothing was converted: {', '.join(bad)}; delete them and run setup again",
                         host.download_fix(name), fetched_bytes=fetched)
    s._say(progress, name, "convert", f"converting Qwen's weights to the 8-bit file ({TIME})", folder=model.WEIGHTS)

    def checking(event):
        s._say(progress, name, "verify", f"checking the 8-bit file: {s._gb(event['done_bytes'])} of "
               f"{s._gb(event['total_bytes'])}", folder=model.WEIGHTS, done_bytes=event["done_bytes"],
               total_bytes=event["total_bytes"])
    done = native.convert(host._home(), found["source"], found["model"], run=host.run, which=host.which,
                          weights=weights, progress=checking, locked=True, root=host.models_root())
    if not done["ok"]:
        return s._result(name, "needs attention", f"the 8-bit file could not be made: {done['detail']}",
                         host.download_fix(name), fetched_bytes=fetched)
    return done


def _runtime(name, host, native, progress):
    from . import services as s
    if not native.runtime_missing(host._home()):
        return None
    label = _runtime_label(native)
    doing = "building" if getattr(native, "NEEDS_COMPILER", True) else "installing"
    s._say(progress, name, "image", f"{doing} {label} (about {s._gb(native.RUNTIME_DOWNLOAD)} from the internet, "
           "about 10 minutes)", image=label)
    why = native.install_runtime(host._home(), run=host.run, which=host.which)
    if why:
        return s._result(name, "needs attention", f"{label} could not be made: {why}", host.download_fix(name))
    return None


def _config(name, host, native, progress):
    """The model's config and tokenizer folder (vllm-metal reads it), downloaded and checked when missing:
    {"fetched_bytes"}, else a result that needs attention."""
    from . import services as s, weights
    from ..machine.darwin import model_metal
    found = where(host)
    if model_metal.CONFIG_ENTRY not in native.FOLDERS or \
            not weights.missing(model_metal.CONFIG_ENTRY, base=found["config_dir"]):
        return {"fetched_bytes": 0}
    size = weights.still_to_fetch(model_metal.CONFIG_ENTRY, base=found["config_dir"])
    s._say(progress, name, "download", f"downloading the model's config and tokenizer ({s._gb(size)})",
           folder=model_metal.CONFIG_ENTRY, done_bytes=0, total_bytes=size)
    try:
        got = weights.download(model_metal.CONFIG_ENTRY, base=found["config_dir"])
    except (weights.WeightsError, OSError) as error:
        return s._result(name, "needs attention", f"the download of the model's config and tokenizer did not finish: "
                         f"{error}", host.download_fix(name))
    return {"fetched_bytes": got["fetched_bytes"]}


def fetch(name, host, native, *, progress=None, images=True) -> dict:
    """`nsf services fetch`: the 8-bit file (downloaded weights, converted here) and, unless `images` is False, the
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
    got = _make_file(name, host, native, progress)
    if got.get("status"):
        return {**got, "fix": f"nsf services fetch {name}"}
    fetched = got["fetched_bytes"]
    more = _config(name, host, native, progress)
    if more.get("status"):
        return {**more, "fix": f"nsf services fetch {name}", "fetched_bytes": fetched}
    fetched += more["fetched_bytes"]
    return s._result(name, "done", f"{LABEL} has everything it needs on this computer"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), fetched_bytes=fetched)


def ensure(name, host, native, *, db=None, consent=False, progress=None, timeout=None, wait_ready=True, **_) -> dict:
    """As stack.services.ensure: fetched (and converted) only with `consent`; then the launcher's settings and the two
    launchd agents are written, started, and, with `wait_ready`, waited for and checked against its contract rows."""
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
        _use_settings(native, found)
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
    checked = contract_rows(name)
    if checked["code"] != 0:
        return s._result(name, "needs attention", f"{waited['detail']}, but {checked['said']}",
                         f"nsf services probe {name}", state="ready", fetched_bytes=fetched,
                         contract=checked["rows"])
    return s._result(name, "done", f"{waited['detail']}; {checked['said']}"
                     + (f" (downloaded {s._gb(fetched)})" if fetched else ""), state="ready", fetched_bytes=fetched,
                     contract=checked["rows"])


def contract_rows(name) -> dict:
    """{"code", "rows", "said"}: the model's contract rows run now. A row of KNOWN_GAPS that could not be checked is
    named in the sentence and does not hold the service back; any other row that is not passed does."""
    from . import contract
    try:
        report = contract.probe([name])
    except (OSError, ValueError) as error:
        return {"code": 2, "rows": {}, "said": f"its contract rows could not be run ({type(error).__name__})"}
    found = report["services"][0]["results"]
    rows = {r["row"]: r["status"] for r in found}
    held = [r for r in found if not (r["row"] in KNOWN_GAPS and r["status"] == "cannot_check")]
    code = contract.exit_code({"services": [{"results": held}]}) if held else 2
    passed = sorted(k for k, v in rows.items() if v == "pass")
    gaps = sorted(k for k, v in rows.items() if k in KNOWN_GAPS and v == "cannot_check")
    if code == 0:
        return {"code": 0, "rows": rows, "said": f"its contract rows pass ({', '.join(passed)})"
                + (f"; not checked yet: {', '.join(gaps)}" if gaps else "")}
    bad = sorted(f"{k} {v.replace('_', ' ')}" for k, v in rows.items()
                 if v not in ("pass", "skipped", "not_applicable") and k not in gaps)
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
    if now["state"] in ("stopped", "not_installed") or now["state"] == "cannot_run":
        return s._result(name, "already done", f"{LABEL} is not running", state=now["state"])
    done = native.stop(run=host.run)
    if not done["ok"]:
        return s._result(name, "needs attention", f"{LABEL} did not stop: {done['detail']}",
                         f"nsf services stop {name}", state=status(name, host, native)["state"])
    return s._result(name, "done", f"{LABEL} is stopped", state="stopped")
