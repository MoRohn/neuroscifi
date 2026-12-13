"""Speech synthesis on a Mac, the second unit of the stack service `voice` (deploy/macos/providers.json
`kokoro-tts-cpu-mps`, run by machine/darwin/tts.py, MS-22). stack/native_voice.py puts it beside speech recognition
(stack/native_voice.py's own unit, MS-21): the two are one service to setup, `nsf start` and `nsf services`, and each
is its own launchd agent, venv, weights and port.

What this module gives native_voice is one unit's side of each call (status, preflight, lacking, fetch, start, stop),
in the shapes stack.services uses; native_voice combines them. Its Python packages are reported as an "image" of their
own (RUNTIME), sized and fetched with the owner's yes like an image; its weights are the catalog's `kokoro-82m`, the
same files as the Spark's."""
from __future__ import annotations

from .. import machine

PROVIDER = "kokoro-tts-cpu-mps"
RUNTIME = "the speech synthesis server's Python packages"
WEIGHTS = "kokoro-82m"
LABEL = "speech synthesis"


def runner(host):
    """The machine's TtsServer when this computer's providers hold the built speech synthesis provider, else None."""
    adapter = machine.current().providers
    try:
        found = [p for p in adapter.for_service("voice") if p.id == PROVIDER and p.built]
    except (machine.NotOnThisMachine, OSError, ValueError):
        return None
    make = getattr(adapter, "runner", None)
    return make(found[0], repo=host.repo, home=host._home()) if found and make is not None else None


def where(host) -> dict:
    """The Kokoro folder, port, key and the catalog's file lines, as deploy/voice/run.sh resolves them (its env files and
    the owner's override, never the environment alone), and the owner's NSF_VOICE_TTS_DEVICE when it is mps or cpu."""
    from . import services, weights
    files = services._env_files("voice", host)

    def named(key):
        return host.setting(files, key)
    bind, port, folder = named("NSF_VOICE_BIND"), named("NSF_VOICE_TTS_PORT"), named("NSF_VOICE_DIR")
    error = next((f"the setting {n} cannot be read for certain ({s['problem']}); write it plainly, as {n}=value"
                  for n, s in (("NSF_VOICE_BIND", bind), ("NSF_VOICE_TTS_PORT", port), ("NSF_VOICE_DIR", folder))
                  if s["problem"]), None)
    voice_dir = folder["value"] or str(host._home() / ".config" / "neuroscifi" / "voice")
    device = named("NSF_VOICE_TTS_DEVICE")["value"]
    return {"model": services.weights_dir(WEIGHTS, host), "key_file": f"{voice_dir}/api_key", "error": error,
            "bind": bind["value"] or "127.0.0.1", "port": int(port["value"] or 18432),
            "files": weights.catalog()[WEIGHTS]["files"], "device": device if device in ("mps", "cpu") else None}


def refusal(found) -> str | None:
    if found["error"]:
        return found["error"]
    if found["bind"] != "127.0.0.1":
        return f"on a Mac speech synthesis listens on 127.0.0.1 only (NSF_VOICE_BIND is {found['bind']})"
    return None


def missing_weights(host) -> int:
    from . import weights
    found = where(host)
    return weights.still_to_fetch(WEIGHTS, base=found["model"]) if weights.missing(WEIGHTS, base=found["model"]) else 0


def cap(tts) -> float:
    from ..machine.darwin import tts as mac
    return mac.STEPS["gpu"].cap_gib * tts.GIB


def status(name, host, tts) -> dict:
    """This unit's state: {"state", "detail", "fix", "memory_bytes", "missing"?, "reason"?, "step"?}."""
    from . import services as s
    home = host._home()
    out = {"memory_bytes": int(cap(tts))}
    found = where(host)
    refused = refusal(found)
    if refused:
        return s._with_state(out, "cannot_run", refused, None, reason="no_provider")
    weights = missing_weights(host)
    runtime = tts.runtime_missing(home)
    if weights or runtime:
        out["missing"] = {"weights": [WEIGHTS] if weights else [], "images": [RUNTIME] if runtime else [],
                          "download_bytes": weights, "image_bytes": runtime,
                          "image_sizes": {RUNTIME: runtime} if runtime else {}}
        sizes = ([f"{s._gb(weights)} of weights"] if weights else []) + \
            ([f"its Python packages (about {s._gb(runtime)} to download)"] if runtime else [])
        return s._with_state(out, "not_installed", f"{LABEL} needs {' and '.join(sizes)} from the internet",
                             host.download_fix(name), missing_what=(["the weights"] if weights else [])
                             + ([RUNTIME] if runtime else []))
    config = tts.read_config(home)
    if not tts.installed(home) or config is None:
        return s._with_state(out, "stopped", f"{LABEL} is installed and not started yet", f"nsf services start {name}")
    now = tts.state(home, found["port"])
    step = tts.step(home)
    said = f"{step[0].said}" if step else "on the processor"
    if now["refused"]:
        return s._with_state(out, "failing", f"{LABEL} was not started: {now['refused']}",
                             f"nsf services fetch {name} --yes")
    if isinstance(now["server"], machine.Unreadable):
        return s._with_state(out, "failing", f"whether {LABEL} runs cannot be told: {now['server'].reason}",
                             f"nsf services restart {name}")
    if now["server"] == "running" and now["ready"]:
        return s._with_state(out, "ready", f"{LABEL} runs and answers, {said}", None)
    if now["server"] == "running":
        if now["started"] is None or now["started"] < tts.START_WINDOW:
            return s._with_state(out, "starting", f"{LABEL} is starting, {said}", f"nsf services wait {name}")
        log = next(i["path"] for i in tts.provider.installs if i["role"] == "log")
        return s._with_state(out, "failing", f"{LABEL} runs but does not answer; see {log}",
                             f"nsf services restart {name}")
    return s._with_state(out, "stopped", f"{LABEL} is stopped", f"nsf services start {name}")


def need(host, tts) -> list:
    """The disk this unit's downloads take: [{"path", "bytes", "what"}]."""
    found = where(host)
    out = []
    if missing_weights(host):
        out.append({"path": found["model"], "bytes": missing_weights(host), "what": "the weights"})
    if tts.runtime_missing(host._home()):
        out.append({"path": tts.place("venv", host._home()), "bytes": tts.RUNTIME_DISK, "what": RUNTIME})
    return out


def lacking(host, tts) -> dict:
    runtime = tts.runtime_missing(host._home())
    weights = missing_weights(host)
    return {"unsure": refusal(where(host)), "weights": {WEIGHTS: weights} if weights else {},
            "images": [{"ref": RUNTIME, "bytes": runtime}] if runtime else []}


def fetch_weights(name, host, progress):
    """Download the Kokoro files when missing: {"fetched_bytes"}, or a result that needs attention (it has "status")."""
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


def install_runtime(name, host, tts, progress):
    """Make the venv when it is missing: None, else a result that needs attention."""
    from . import services as s
    if not tts.runtime_missing(host._home()):
        return None
    s._say(progress, name, "image", f"installing {RUNTIME} (about {s._gb(tts.RUNTIME_DOWNLOAD)} from the internet)",
           image=RUNTIME)
    why = tts.install_runtime(host._home(), run=host.run, which=host.which)
    if why:
        return s._result(name, "needs attention", f"{RUNTIME} could not be installed: {why}", host.download_fix(name))
    return None


def start(name, host, tts, progress) -> dict | None:
    """Write the launcher's settings and the agent and start it: None when started, else a result that needs
    attention."""
    from . import services as s
    found = where(host)
    tts.configure(host._home(), found, run=host.run, override=found["device"])
    s._say(progress, name, "start", f"starting {LABEL}")
    started = tts.start(run=host.run)
    if not started["ok"]:
        return s._result(name, "needs attention", f"{LABEL} did not start: {started['detail']}",
                         f"nsf services start {name}")
    return None
