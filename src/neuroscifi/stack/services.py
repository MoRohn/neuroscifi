"""The four stack services, the on-demand vision model, and how to tell, start, stop and wait for them.

  search  the search engine (SearXNG)              resources.idle's `searxng`
  model   the local model (vLLM)                   resources.idle's `vllm`
  memory  memory by meaning (embedding + reranker) resources.idle's `embed` and `rerank` (one container by default)
  voice   voice (speech recognition + synthesis)   resources.idle's `asr` and `tts`
  vision  the vision model (Holo-3.1-9B on vLLM)   resources.idle's `vision`: ON_DEMAND, not in NAMES (never in a
                                                   setup record's stack, never started by `nsf setup` or `nsf
                                                   start`); `nsf setup` installs and configures it (its record's
                                                   "on_demand"); started by the call that needs it

The commands are resources.idle's table (`_build_services`): its start, stop and wait commands, containers and units,
and its memory need per service. This module adds what a first install needs: whether the service can run here
(`preflight`), what it is now (`status`, read only: `docker info`, `docker inspect`, `docker image inspect`), and
`ensure`, which brings it up without ever restarting a healthy container and fetches weights or images only when the
caller passes consent.

Everything that runs a command goes through `Host.run` (tests give a Host a fake runner).

On demand, apart from the four (never started by default, nothing downloaded without consent): the practice phone
(`ON_DEMAND_DEVICES`, `phone_preflight`, `phone_status`, `phone_ensure`, `phone_stop`; deploy/mobile/run.sh).
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
import fcntl
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import time

from .. import machine
from ..agent_words import words
from ..resources import idle, monitor
from . import weights

GIB = 1024 ** 3
DISK_MARGIN = 2 * GIB          # free disk that must remain after a download
INFO_TIMEOUT = 15.0
COMMAND_TIMEOUT = 120.0
IMAGE_TIMEOUT = 7200.0         # a pull or a build of a 39 GB image
POLL = 2.0
HEALTH_LAG = 45.0              # docker's health check of the deploy containers runs every 30 s (--health-interval): a
#                                service that already answers reads "starting" until its first check has passed
SEARCH_WAIT = 90.0             # SearXNG has no wait command: its health check runs every 30 s
START_GRACE = 60.0             # a unit (Type=simple) creates its container after `systemctl start` returns: as the
                               # deploy scripts' wait (NSF_WAIT_GONE_GRACE), a missing container is "not yet" so long
SETUP_FIX = "nsf setup --yes"  # what fetches a missing download without a question (a terminal's `nsf setup` asks).
                               # Setup keeps the parts the owner left out (its record), so it never adds one back.
PINNED = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:-]*@sha256:[0-9a-f]{64}$")     # an image pulled: by digest only
LOCAL_TAG = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._/:-]*$")                      # an image built here (voice)


@dataclass(frozen=True)
class Stack:
    name: str
    label: str                 # what it is, in plain words
    gives: str                 # what it gives NeuroSciFi
    parts: tuple               # resources.idle service names
    gpu: bool


STACK = {
    "search": Stack("search", "the search engine", "research looks things up on the web through your own search "
                    "engine", ("searxng",), False),
    "model": Stack("model", "the local model", "answers and research are written on this computer",
                   ("vllm",), True),
    "memory": Stack("memory", "memory by meaning", "memory finds a fact asked in other words", ("embed", "rerank"),
                    True),
    "voice": Stack("voice", "voice", words("you can talk to {agent} and hear the answers"), ("asr", "tts"), True),
    "vision": Stack("vision", "the vision model", "a step on a screen with nothing to read but its picture can find "
                    "a control by its look", ("vision",), True),
}
# On-demand services: never part of a setup record's stack and never started by `nsf setup` or `nsf start`;
# resources.idle starts one when a call needs it and stops it once idle. `nsf setup` installs and configures them as
# part of the standard install (setup_cli._vision; the record's "on_demand", which `nsf services` lists), and they can
# be named (`nsf services fetch vision`, `nsf services status vision`).
ON_DEMAND = ("vision",)
NAMES = tuple(name for name in STACK if name not in ON_DEMAND)

# Disk an image takes once pulled or built (`docker image inspect -f {{.Size}}` on the reference host): the vLLM
# image the model and memory use, SearXNG's, and what each voice image adds on top of the vLLM image it is built on.
IMAGE_BYTES = {"vllm": 38_664_287_829, "searxng": 394_997_623, "asr": 293_488_203, "tts": 374_183_315}

STATES = {"ready": "ready", "starting": "starting", "stopped": "stopped", "unloaded": "unloaded while idle",
          "failing": "not answering", "not_installed": "not installed", "cannot_run": "cannot run here"}


# ---- the host ------------------------------------------------------------------------------------------------------

def _run(argv, timeout, *, cancel=False):
    """One command, stdout and stderr apart, never raising but on Ctrl-C (tests replace it: tests/conftest.py). It
    runs in a session of its own, from "/" (never a module of the current folder), with nothing on its input: a
    Ctrl-C reaches the caller only. By default the command is then left to finish on its own: a `run.sh start` is
    never cut between its `docker rm -f` and its `docker run` (subprocess.run would kill it). With `cancel` (a
    `docker pull` or an image build: the owner's yes withdrawn) the Ctrl-C ends the command, its whole process
    group, before it reaches the caller."""
    try:
        proc = subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                text=True, errors="replace", cwd="/", start_new_session=True)
    except OSError as error:
        return subprocess.CompletedProcess(argv, 127, "", f"{type(error).__name__}: {error}")
    try:
        out, err = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired as error:
        if cancel:                 # a pull or a build that ran out of time: its whole group, not the shell alone
            _end_group(proc)
        else:
            proc.kill()
        proc.communicate()
        return subprocess.CompletedProcess(argv, 127, "", f"{type(error).__name__}: {error}")
    except KeyboardInterrupt:
        if cancel:
            _end_group(proc)
        raise
    return subprocess.CompletedProcess(argv, proc.returncode, out, err)


def _end_group(proc, grace=5.0) -> None:
    """End a command started in a session of its own and everything it started: SIGTERM to its process group
    (docker cancels a pull or a build whose client goes), SIGKILL after `grace` seconds."""
    for sig in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.killpg(proc.pid, sig)
        except OSError:            # gone already
            return
        try:
            proc.wait(grace)
            return
        except subprocess.TimeoutExpired:
            continue


class Host:
    """What this computer offers the stack. Every argument replaces one fact source (tests pass fakes)."""

    def __init__(self, *, runner=None, which=None, memory=None, disk=None, sleep=None, monotonic=None, repo=None,
                 models=None, home=None, verifier=None):
        self.runner = runner
        self.verify_weights = verifier or weights.verify
        self.which = which or shutil.which
        self.read_memory = memory or (lambda: monitor.memory())
        self.disk = disk or (lambda path: shutil.disk_usage(path).free)
        self.sleep = sleep or time.sleep
        self.monotonic = monotonic or time.monotonic
        self.repo = Path(repo or idle.REPO)
        self.models = Path(models) if models else None
        self.home = Path(home) if home else None
        self.has_record = False    # whether a setup record chose this stack (nsf setup, nsf start, nsf services say)
        self._docker = None

    def run(self, argv, timeout=COMMAND_TIMEOUT, *, cancel=False):
        """`cancel`: a Ctrl-C ends the command (a download), else it finishes on its own (_run)."""
        argv = [str(a) for a in argv]
        if self.runner is not None:
            return self.runner(argv, timeout)
        return _run(argv, timeout, cancel=cancel)

    def download_fix(self, name) -> str:
        """The one command that fetches what `name` lacks without a question: `nsf setup --yes` where setup has run
        (its record keeps the parts the owner left out), else `nsf services fetch NAME --yes` (a system install
        has no setup record)."""
        if name in ON_DEMAND:       # fetches it whether or not the setup record left it out (`nsf setup --yes`
            return f"nsf services fetch {name} --yes"     # fetches it only where it is included)
        return SETUP_FIX if self.has_record else f"nsf services fetch {name} --yes"

    def models_root(self) -> Path:
        """Where the weights go when the deploy settings name no folder of their own."""
        if self.models:
            return self.models
        return self.home / ".local" / "share" / "neuroscifi" / "models" if self.home else weights.models_root()

    def _home(self) -> Path:
        return self.home or Path.home()

    def docker(self) -> dict:
        """{"code", "detail", "info"}: code ok | no_docker | docker_denied | docker_down. One `docker info` per
        Host."""
        if self._docker is not None:
            return self._docker
        if not self.which("docker"):
            out = {"code": "no_docker", "detail": "Docker is not installed on this computer", "info": {}}
        else:
            done = self.run(["docker", "info", "--format", "{{json .}}"], INFO_TIMEOUT)
            try:
                info = json.loads((done.stdout or "").strip() or "{}")
            except ValueError:
                info = {}
            info = info if isinstance(info, dict) else {}
            problem = " ".join(str(e) for e in info.get("ServerErrors") or ()) or (done.stderr or "")
            if done.returncode == 0 and not info.get("ServerErrors") and info.get("ServerVersion"):
                out = {"code": "ok", "detail": f"Docker {info['ServerVersion']} answers", "info": info}
            elif "permission denied" in problem.lower():
                out = {"code": "docker_denied", "detail": "Docker is installed, but this account may not use it",
                       "info": info}
            else:
                out = {"code": "docker_down", "detail": "Docker is installed, but it is not running", "info": info}
        self._docker = out
        return out

    def gpu(self) -> dict:
        """{"ok", "detail", "how"}: whether Docker can give a container the NVIDIA GPU as the deploy scripts ask for
        it (CDI: --device nvidia.com/gpu=all); asked of the machine's providers (machine/, MS-18a)."""
        return machine.current().providers.gpu(self.docker()["info"])

    def containers(self, names) -> dict:
        """{name: {"status", "health", "restarts", "published": ["host:port", ...]}} for the containers that exist
        (one `docker inspect`)."""
        if not names:
            return {}
        done = self.run(["docker", "inspect", "--type", "container", *names], 30)
        try:
            items = json.loads(done.stdout or "[]")
        except ValueError:
            items = []
        out = {}
        for item in items if isinstance(items, list) else ():
            state = (item or {}).get("State") or {}
            ports = ((item or {}).get("NetworkSettings") or {}).get("Ports") or {}
            published = sorted({f"{p.get('HostIp')}:{p.get('HostPort')}"
                                for bound in (ports.values() if isinstance(ports, dict) else ())
                                if isinstance(bound, list) for p in bound if isinstance(p, dict)})
            out[str(item.get("Name", "")).lstrip("/")] = {
                "status": state.get("Status"), "health": (state.get("Health") or {}).get("Status"),
                "restarts": item.get("RestartCount"), "published": published}
        return out

    def has_image(self, ref) -> bool:
        return self.run(["docker", "image", "inspect", "--format", "{{.Id}}", ref], 30).returncode == 0

    def setting(self, files, name) -> dict:
        """{"value", "where", "problem"}: NAME as the deploy scripts' `set -a; . FILE` gives it, the last of `files`
        that sets it winning, else the environment they inherit. Each value is read by resources.idle's reader of the
        memory settings (`_memory_value`: one pair of quotes, a trailing comment, $HOME, ${HOME}), so this and the
        idle policy read a file alike. A line that sets or changes NAME in any other form ($(...), a variable, a
        space, `~`, `unset`) leaves the value unknown: "value" None and "problem" names the line ("file:line").
        Nothing is evaluated."""
        home = str(self._home())
        found = {"value": os.environ.get(name), "where": "the environment" if name in os.environ else None,
                 "problem": None}
        assign = re.compile(rf"^(?:export\s+)?{re.escape(name)}=(.*)$")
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
                where = f"line {number} of {path}"
                match = assign.match(text)
                if match:
                    value = idle._memory_value(match.group(1), {name: found["value"] or ""}, {"HOME": home})
                    if value is not None and value.startswith("~"):
                        value = None                  # bash expands a leading ~ here; not read
                    found = {"value": value, "where": where, "problem": None if value is not None else where}
                elif mention.search(text):
                    found = {"value": None, "where": where, "problem": where}
        return found

    def env_path(self, files, name) -> Path | None:
        """A folder NAME names in the deploy settings, as their run.sh reads it (`setting`); None when no file names
        an absolute one (`_unsure` tells the owner why)."""
        value = self.setting(files, name)["value"]
        return Path(value) if value and value.startswith("/") else None


# ---- what each service is made of ---------------------------------------------------------------------------------

def _parts(name) -> list:
    services = idle._services()
    return [services[part] for part in STACK[name].parts]


def _containers(name, host) -> list[str]:
    """Every container the service runs as (once each, in order)."""
    out = []
    for svc in _parts(name):
        if svc.container not in out:
            out.append(svc.container)
    if name == "memory":
        # the idle policy's own reading of the memory settings (resources.idle.memory_settings): one model server
        # for both names is one container, and with no egress the forwarder that publishes its ports beside it
        found = _memory_settings(host)
        boxes = {svc.container for svc in _parts("memory")}
        if len(boxes) == 1 and found["egress"] == "none":
            out.append(found["ports_container"])
    return out


def _memory_settings(host) -> dict:
    return idle.memory_settings({**os.environ, "HOME": str(host._home())}, repo=host.repo)


def _memory_unsure(host) -> str | None:
    """Why the containers of the memory models cannot be told for certain: a setting that decides them cannot be
    read (resources.idle.memory_settings "unsure"), or the settings now name another way of serving them than the
    idle policy's table this program built when it started."""
    found = _memory_settings(host)
    for key, why in found["unsure"].items():
        return f"the setting {key} cannot be read for certain ({why}); write it plainly, as {key}=value"
    boxes = {svc.container for svc in _parts("memory")}
    if boxes != ({found["container"]} if found["server"] == "single" else
                 {"neuroscifi-memory-embed", "neuroscifi-memory-rerank"}):
        return ("the memory settings changed while this program runs (NSF_MEMORY_SERVER or NSF_MEMORY_CONTAINER); "
                "run the command again")
    return None


def _env_files(kind, host) -> list[Path]:
    home = host._home()
    if kind == "model":
        return [host.repo / "deploy" / "vllm" / "vllm.env", home / ".config" / "neuroscifi" / "inference" / "vllm.env"]
    if kind == "voice":
        return [host.repo / "deploy" / "voice" / "voice.env", home / ".config" / "neuroscifi" / "voice" / "voice.env"]
    if kind == "vision":
        return [host.repo / "deploy" / "vision" / "vision.env",
                home / ".config" / "neuroscifi" / "inference" / "vision.env"]
    folder = Path(os.environ.get("NSF_MEMORY_DIR") or home / ".config" / "neuroscifi" / "memory")
    return [host.repo / "deploy" / "memory" / "memory.env", folder / "memory.env"]


IMAGE_SETTINGS = {"model": (("NSF_VLLM_IMAGE", "vllm", "pull"),),
                  "memory": (("NSF_MEMORY_IMAGE", "vllm", "pull"),),
                  "vision": (("NSF_VISION_IMAGE", "vllm", "pull"),),
                  "voice": (("NSF_VOICE_ASR_IMAGE", "asr", "build"), ("NSF_VOICE_TTS_IMAGE", "tts", "build"),
                            ("NSF_VOICE_BASE_IMAGE", "vllm", "base"))}


def _pull(ref) -> list[str]:
    """The one way an image is fetched: `docker pull` of a reference pinned by digest (the deploy scripts run with
    --pull=never)."""
    return ["docker", "pull", "--", ref]


def images(name, host) -> list[dict]:
    """[{"ref", "bytes", "fetch"}]: the images the service runs, the disk each takes, the command that gets it. A
    reference the settings do not give for certain, or one that is not pinned by digest where it is pulled, is left
    out (`_unsure` says why)."""
    if name == "search":
        from ..webcortex.providers.searxng import IMAGE
        return [{"ref": IMAGE, "bytes": IMAGE_BYTES["searxng"], "fetch": _pull(IMAGE)}]
    files = _env_files(name, host)
    build = ["bash", str(host.repo / "deploy" / "voice" / "run.sh"), "build"]
    out = []
    for key, size, how in IMAGE_SETTINGS[name]:
        ref = host.setting(files, key)["value"]
        if not ref or not (LOCAL_TAG if how == "build" else PINNED).match(ref):
            continue
        out.append({"ref": ref, "bytes": IMAGE_BYTES[size], "fetch": _pull(ref) if how == "pull" else build,
                    **({"base": True} if how == "base" else {})})
    return out


def _unsure(name, host) -> str | None:
    """Why the deploy settings of `name` cannot be read for certain, in plain words naming the line; None when they
    can. Such a service is never started and nothing is fetched for it: what would run is not known."""
    if name == "search":
        return None
    if name == "memory" and _memory_unsure(host):
        return _memory_unsure(host)
    files = _env_files(name, host)
    for key, _, how in IMAGE_SETTINGS[name]:
        found = host.setting(files, key)
        if found["problem"]:
            return (f"the setting {key} cannot be read for certain ({found['problem']}); write it plainly, as "
                    f"{key}=value")
        ref = found["value"] or ""
        if how != "build" and not PINNED.match(ref):
            return (f"the image is not pinned by digest ({key}={ref[:80] or 'nothing'}, {found['where'] or 'unset'})"
                    "; write it as name@sha256: and its 64 hexadecimal digits")
        if how == "build" and not LOCAL_TAG.match(ref):
            return f"the image name {key}={ref[:80] or 'nothing'} ({found['where'] or 'unset'}) is not one to use"
    if host.models:
        return None
    for folder in weights.folders(name):
        key = FOLDER_SETTINGS[folder]
        found = host.setting(files, key)
        if found["problem"]:
            return (f"the setting {key} cannot be read for certain ({found['problem']}); write it plainly, as "
                    f"{key}=/a/folder")
        if found["value"] is not None and not found["value"].startswith("/"):
            return f"the setting {key} ({found['where']}) names no absolute folder; write it as {key}=/a/folder"
    return None


def _missing_images(name, host) -> list[dict]:
    found = images(name, host)
    if name == "voice":
        derived = [image for image in found if not image.get("base")]
        absent = [image for image in derived if not host.has_image(image["ref"])]
        base = [image for image in found if image.get("base")]
        # the base is needed only to build what is missing
        return absent + ([b for b in base if not host.has_image(b["ref"])] if absent else [])
    return [image for image in found if not host.has_image(image["ref"])]


# The setting of each model folder in the deploy env files (the folder run.sh mounts into the container).
FOLDER_SETTINGS = {"qwen3-30b-a3b-instruct-2507-fp8": "NSF_VLLM_MODEL_DIR",
                   "qwen3-embedding-0.6b": "NSF_MEMORY_EMBED_MODEL_DIR",
                   "qwen3-reranker-0.6b": "NSF_MEMORY_RERANK_MODEL_DIR",
                   "whisper-large-v3-turbo": "NSF_VOICE_ASR_MODEL_DIR", "kokoro-82m": "NSF_VOICE_TTS_MODEL_DIR",
                   "holo-3.1-9b": "NSF_VISION_MODEL_DIR"}


def weights_dir(folder, host) -> Path:
    """Where the service's run.sh looks for `folder`: the folder its env files (or the owner's override of them)
    name, else <models root>/<folder>, or the folder a catalog entry names for itself ("folder": the Mac's two vision
    files share one, which its sandbox profile reads). A Host given its own models root (tests) uses that."""
    if not host.models and folder in FOLDER_SETTINGS:
        named = host.env_path(_env_files(weights.catalog()[folder]["service"], host), FOLDER_SETTINGS[folder])
        if named is not None:
            return named
    return host.models_root() / ((weights.catalog().get(folder) or {}).get("folder") or folder)


def _missing_weights(name, host, folders=None) -> dict:
    """{folder: bytes still to fetch} for the folders that lack a file."""
    out = {}
    for folder in folders if folders is not None else weights.folders(name):
        base = weights_dir(folder, host)
        if weights.missing(folder, base=base):
            out[folder] = weights.still_to_fetch(folder, base=base)
    return out


def _gb(n) -> str:
    return f"{n / 1e9:.1f} GB"


# ---- preflight ------------------------------------------------------------------------------------------------------

def _need_memory(name, host, db, running) -> int:
    """Bytes the parts that are not running would take when loaded: the idle policy's footprint (measured when
    the instance has one, else the documented figure), once per container."""
    total, seen = 0, set()
    policy = idle.Idle(db) if db else None
    for svc in _parts(name):
        if svc.container in seen or svc.container in running:
            continue
        seen.add(svc.container)
        if policy is not None:
            found = policy.footprint(svc.name)
            total += found["bytes"] if found else 0
        elif svc.documented_gib:
            total += int(svc.documented_gib * GIB)
    return total


def _disk_need(name, host, counted=(), *, images=True) -> list[dict]:
    """[{"path", "bytes"}]: what a download would add, per file system it lands on; an image in `counted` (one
    another service of the same run gets: the model, the memory models and the voice base are one image) is not
    counted again. `images` False: the weights alone (Docker cannot be asked)."""
    out = [{"path": weights_dir(folder, host), "bytes": size, "what": "the weights"}
           for folder, size in _missing_weights(name, host).items() if size]
    pull = sum(image["bytes"] for image in _missing_images(name, host) if image["ref"] not in counted) \
        if images else 0
    if pull:
        root = host.docker()["info"].get("DockerRootDir") or "/var/lib/docker"
        out.append({"path": Path(root), "bytes": pull, "what": "the image"})
    return out


def _by_device(need) -> dict:
    """{device: {"path", "bytes", "what"}}: `_disk_need`'s items summed per disk they land on."""
    out = {}
    for item in need:
        where = _existing(item["path"])
        try:
            device = where.stat().st_dev
        except OSError:
            device = str(where)
        entry = out.setdefault(device, {"path": where, "bytes": 0, "what": []})
        entry["bytes"] += item["bytes"]
        if item["what"] not in entry["what"]:
            entry["what"].append(item["what"])
    return out


def _existing(path) -> Path:
    path = Path(path)
    while not path.exists() and path != path.parent:
        path = path.parent
    return path


def provider(name):
    """Whether this computer has a provider for `name` (machine.providers.Availability; machine/, MS-18a), re-read at
    every call: on Linux, today's containers, always; on a Mac, deploy/macos/providers.json's first candidate (a Metal
    one says "not built yet"; a memory minimum is weighed against the Mac's own memory). The one rule setup and
    `nsf services` use for whether a provider serves here."""
    from ..machine import providers
    try:
        return machine.current().providers.availability(name, label=STACK[name].label)
    except machine.NotOnThisMachine as refused:
        return providers.Availability(providers.NONE, str(refused))


def _native(name, host):
    """The runner of `name` when its provider runs without containers (stack/native.py: memory by meaning on a Mac,
    MS-20), else None: always None on Linux, whose providers are today's containers."""
    from . import native
    return native.runner(name, host)


def preflight(name, host=None, *, db=None, running=None, reserved=0, run=None) -> dict:
    """Can `name` run here? {"ok", "code", "detail", "fix", "checks": [{"check", "ok", "detail"}]}.
    code: ok | not_built | off | blocked | no_provider | no_docker | docker_denied | docker_down | no_gpu |
    low_memory | low_disk (the first four: this computer has no provider for it yet, machine/ MS-18a; never on Linux).
    `reserved`: memory the services started just before (still loading, so not yet missing from the free memory)
    will take. `run`: a dict shared by the looks of one run ({} to begin): the disk and the images earlier services
    of the run would take are counted once, with this one's added when it fits."""
    host = host or Host()
    found = provider(name)
    if not found.ok:
        return _verdict(name, host, found.code, found.detail, [{"check": "provider", "ok": False,
                                                                "detail": found.detail}])
    native = _native(name, host)
    if native is not None:
        from . import native as without_containers
        return without_containers.preflight(name, host, native, run=run)
    checks = []
    docker = host.docker()
    checks.append({"check": "docker", "ok": docker["code"] == "ok", "detail": docker["detail"]})
    if docker["code"] != "ok":
        return _verdict(name, host, docker["code"], docker["detail"], checks)
    if STACK[name].gpu:
        gpu = host.gpu()
        checks.append({"check": "gpu", "ok": gpu["ok"], "detail": gpu["detail"], "how": gpu["how"]})
        if not gpu["ok"]:
            return _verdict(name, host, "no_gpu", gpu["detail"], checks)
    running = running if running is not None else {
        box for box, state in host.containers(_containers(name, host)).items() if state["status"] == "running"}
    need = _need_memory(name, host, db, running)
    mem = None
    try:
        mem = host.read_memory()
    except Exception:                 # a measurement must never stop the report
        pass
    if need and mem and mem.get("available_bytes") is not None:
        floor = monitor.thresholds(mem.get("total_bytes"))["critical_below_bytes"]
        avail = mem["available_bytes"]
        ok = avail - reserved - need >= floor
        detail = (f"{_gb(avail)} of memory free; {STACK[name].label} needs about {_gb(need)} and {_gb(floor)} "
                  "must stay free" + (f", and the services started just before will take about {_gb(reserved)}"
                                      if reserved else ""))
        checks.append({"check": "memory", "ok": ok, "detail": detail, "need_bytes": need, "available_bytes": avail,
                       "reserved_bytes": reserved})
        if not ok:
            return _verdict(name, host, "low_memory", f"not enough free memory: {detail}", checks)
    run = {} if run is None else run
    counted = run.setdefault("images", set())
    earlier = run.setdefault("disk", {})
    by_device = _by_device(_disk_need(name, host, counted))
    for device, entry in by_device.items():
        try:
            free = host.disk(entry["path"])
        except OSError:
            continue
        before = earlier.get(device, 0)
        ok = free - before - entry["bytes"] >= DISK_MARGIN
        detail = (f"{' and '.join(entry['what'])} need about {_gb(entry['bytes'])} of disk; {_gb(free)} is free"
                  + (f", and the services before it take about {_gb(before)} of that" if before else ""))
        checks.append({"check": "disk", "ok": ok, "detail": detail, "need_bytes": entry["bytes"],
                       "free_bytes": free})
        if not ok:
            return _verdict(name, host, "low_disk", f"not enough free disk: {detail}", checks)
    for device, entry in by_device.items():
        earlier[device] = earlier.get(device, 0) + entry["bytes"]
    counted.update(image["ref"] for image in _missing_images(name, host))
    return {"ok": True, "code": "ok", "detail": f"{STACK[name].label} can run here", "fix": None, "checks": checks}


def on_demand_preflight(name, host=None, *, db=None) -> dict:
    """Can the on-demand service `name` run on your machine at all, whenever a step asks for it? Nothing is started
    now, so the memory it takes while it runs is weighed against the machine's whole memory (what is free when it
    starts is resources.idle's check then, which refuses with the reason). {"ok", "code", "detail", "fix", "checks"};
    code: ok | not_built | off | blocked | no_provider | no_docker | docker_denied | docker_down | no_gpu |
    low_memory."""
    host = host or Host()
    label = STACK[name].label
    found = provider(name)
    if not found.ok:
        return _verdict(name, host, found.code, found.detail, [{"check": "provider", "ok": False,
                                                                "detail": found.detail}])
    native = _native(name, host)
    if native is not None:            # a provider without containers (the vision model on a Mac): not started on
        from . import native as without_containers          # demand there, so its own check is the one that counts
        return without_containers.preflight(name, host, native)
    checks = []
    docker = host.docker()
    checks.append({"check": "docker", "ok": docker["code"] == "ok", "detail": docker["detail"]})
    if docker["code"] != "ok":
        return _verdict(name, host, docker["code"], docker["detail"], checks)
    if STACK[name].gpu:
        gpu = host.gpu()
        checks.append({"check": "gpu", "ok": gpu["ok"], "detail": gpu["detail"], "how": gpu["how"]})
        if not gpu["ok"]:
            return _verdict(name, host, "no_gpu", gpu["detail"], checks)
    need = _need_memory(name, host, db, set())
    total = None
    try:
        total = (host.read_memory() or {}).get("total_bytes")
    except Exception:                 # a measurement must never stop the report
        pass
    if need and total:
        floor = monitor.thresholds(total)["critical_below_bytes"]
        ok = total - floor >= need
        detail = (f"your machine has {_gb(total)} of memory; {label} needs about {_gb(need)} while it runs, and "
                  f"{_gb(floor)} must stay free")
        checks.append({"check": "memory", "ok": ok, "detail": detail, "need_bytes": need, "total_bytes": total})
        if not ok:
            return _verdict(name, host, "low_memory", f"not enough memory: {detail}", checks)
    return {"ok": True, "code": "ok", "detail": f"{label} can run here", "fix": None, "checks": checks}


def _verdict(name, host, code, detail, checks) -> dict:
    """The fix of a code: the machine's own (its providers' container runtime: on Linux `sudo systemctl start
    docker` and the like; machine/, MS-18a), else leaving the service out."""
    try:
        fix = machine.current().providers.fix(code, which=host.which)
    except machine.NotOnThisMachine:
        fix = None
    return {"ok": False, "code": code, "detail": detail, "fix": fix or f"nsf setup --without {name}",
            "checks": checks}


# ---- status ---------------------------------------------------------------------------------------------------------

def _part_state(box) -> str:
    if box is None or box["status"] in ("exited", "created", "dead", "removing", "paused", None):
        return "stopped"
    if box["status"] == "restarting" or box["health"] == "unhealthy":
        return "failing"
    if box["health"] == "starting":
        return "starting"
    return "ready"


def status(name, host=None, *, db=None) -> dict:
    """What `name` is now, read only: {"service", "state", "plain", "label", "gives", "detail", "fix",
    "containers", "missing"?, "reason"?}. state: ready | starting | stopped | unloaded | failing | not_installed |
    cannot_run (reason: a preflight code, such as not_built on a Mac)."""
    host = host or Host()
    stack = STACK[name]
    out = {"service": name, "label": stack.label, "gives": stack.gives, "containers": {},
           "memory_bytes": _need_memory(name, host, db, set())}
    found = provider(name)
    if not found.ok:
        verdict = _verdict(name, host, found.code, found.detail, [])
        return _with_state(out, "cannot_run", found.detail, verdict["fix"], reason=found.code)
    native = _native(name, host)
    if native is not None:
        from . import native as without_containers
        return without_containers.status(name, host, native, db=db)
    docker = host.docker()
    if docker["code"] != "ok":
        verdict = _verdict(name, host, docker["code"], docker["detail"], [])
        return _with_state(out, "cannot_run", docker["detail"], verdict["fix"], reason=docker["code"])
    if name == "memory" and _memory_unsure(host):
        # which containers it is cannot be told for certain: the ones this program's table names (resources.idle,
        # built when it started) are looked at for what is shown, and nothing is started, stopped or fetched
        why = _memory_unsure(host)
        boxes = list(dict.fromkeys(svc.container for svc in _parts(name)))
        found = host.containers(boxes)
        out["containers"] = {box: found.get(box) or {"status": "missing"} for box in boxes}
        if all(_part_state(found.get(box)) == "ready" for box in boxes):
            return _with_state(out, "ready", f"{stack.label} runs and answers, but {why}; until then it is not "
                               "started, stopped or fetched", None, unsure=why)
        return _unreadable(out, why)
    boxes = _containers(name, host)
    found = host.containers(boxes)
    out["containers"] = {box: found.get(box) or {"status": "missing"} for box in boxes}
    states = {box: _part_state(found.get(box)) for box in boxes}
    for state in ("failing", "stopped", "starting"):
        if state in states.values():
            break
    else:
        state = "ready"
    if state == "failing":
        bad = [box for box, s in states.items() if s == "failing"]
        return _with_state(out, "failing", f"{', '.join(bad)} runs but does not answer; see: docker logs {bad[0]}",
                           f"nsf services restart {name}")
    if state == "starting":
        return _with_state(out, "starting", f"{stack.label} is starting", f"nsf services wait {name}")
    if state == "ready":
        return _with_state(out, "ready", f"{stack.label} runs and answers", None)
    if stack.gpu:
        gpu = host.gpu()
        if not gpu["ok"]:
            verdict = _verdict(name, host, "no_gpu", gpu["detail"], [])
            return _with_state(out, "cannot_run", gpu["detail"], verdict["fix"], reason="no_gpu")
    unsure = _unsure(name, host)
    if unsure:
        return _unreadable(out, unsure)
    lacking_weights = _missing_weights(name, host)
    lacking_images = _missing_images(name, host)
    if lacking_weights or lacking_images:
        what = (["the weights"] if lacking_weights else []) + (["the image"] if lacking_images else [])
        fetch = sum(lacking_weights.values())
        disk = sum(image["bytes"] for image in lacking_images)
        out["missing"] = {"weights": sorted(lacking_weights), "images": [i["ref"] for i in lacking_images],
                          "download_bytes": fetch, "image_bytes": disk,
                          "image_sizes": {i["ref"]: i["bytes"] for i in lacking_images}}
        sizes = ([f"{_gb(fetch)} of weights"] if fetch else []) + ([f"an image of about {_gb(disk)}"] if disk else [])
        return _with_state(out, "not_installed", f"it needs {' and '.join(sizes)} from the internet",
                           host.download_fix(name), missing_what=what)
    stopped = [svc.name for svc in _parts(name) if states.get(svc.container) == "stopped"]
    if db and stopped:
        policy = idle.Idle(db)
        if all(policy.unloaded_by_policy(part) for part in stopped):
            return _with_state(out, "unloaded", f"{stack.label} was unloaded while idle; it starts again when "
                               "it is used", f"nsf services start {name}")
    running = {box for box, s in states.items() if s != "stopped"}
    check = preflight(name, host, db=db, running=running)
    if not check["ok"]:
        return _with_state(out, "cannot_run", check["detail"], check["fix"], reason=check["code"])
    parts = [idle._services()[part].label for part in stopped] if len(STACK[name].parts) > 1 else []
    detail = f"{stack.label} is stopped" if not parts or len(parts) == len(STACK[name].parts) else \
        f"{' and '.join(parts)} stopped"
    if name in ON_DEMAND:           # stopped is its resting state: the step that needs it starts it
        return _with_state(out, "stopped", f"{detail}; it starts when a step needs it and stops once idle", None)
    return _with_state(out, "stopped", detail, f"nsf services start {name}")


def _unreadable(out, why) -> dict:
    """Not installed, for certain: a deploy setting cannot be read, so nothing is fetched or started for it."""
    return _with_state(out, "not_installed", why, None, missing_what=["a setting it can read"], unsure=why)


def _with_state(out, state, detail, fix, **extra) -> dict:
    plain = STATES[state]
    if state == "not_installed":
        plain += f" (missing {' and '.join(extra.pop('missing_what'))})"
    elif state == "cannot_run":
        plain += f" ({detail})"
    out.update(state=state, plain=plain, detail=detail, fix=fix, **extra)
    return out


# ---- bring-up -------------------------------------------------------------------------------------------------------

def _result(name, status_word, detail, fix=None, **extra) -> dict:
    return {"service": name, "status": status_word, "detail": detail, "fix": fix, **extra}


def _say(progress, name, stage, text, **extra) -> None:
    if progress is None:
        return
    try:
        progress({"service": name, "stage": stage, "text": text, **extra})
    except Exception:     # a closed terminal must not stop the bring-up
        pass


def _argv(argv, db, host) -> list[str]:
    return [str(a).format(repo=host.repo, db=db, py=sys.executable) for a in argv]


def _supervision():
    """The machine's supervisor of units (systemd on Linux, launchd on a Mac; machine/, MS-17)."""
    return machine.current().supervision


def _enabled(host, svc) -> bool:
    try:
        return _supervision().is_enabled(svc.unit, run=host.run, home=host._home())
    except machine.NotOnThisMachine:       # no supervisor on this computer: no unit, as without systemctl
        return False


def _active(host, svc) -> bool:
    try:
        return _supervision().is_active(svc.unit, run=host.run, home=host._home())
    except machine.NotOnThisMachine:
        return False


def _tail(done) -> str:
    text = ((done.stderr or "") + "\n" + (done.stdout or "")).strip()
    return text.splitlines()[-1][:300] if text else f"exit code {done.returncode}"


def _wait_argv(svc, timeout) -> list | None:
    if not svc.wait:
        return None
    argv = list(svc.wait)
    if timeout is not None and argv and str(argv[-1]).isdigit():
        argv[-1] = str(int(timeout))
    return argv


def _wait_seconds(svc, timeout) -> float:
    if timeout is not None:
        return float(timeout)
    last = str(svc.wait[-1]) if svc.wait else ""
    return float(last) if last.isdigit() else SEARCH_WAIT


def _fetch(name, host, progress, *, images=True) -> dict | None:
    """Download the missing weights and (unless `images` is False) get the missing images. None when all is there
    now, else a result. A Ctrl-C ends an image's pull or build (the owner's yes withdrawn); a weights download keeps
    its partial file for the next run."""
    fetched = 0
    for folder in weights.folders(name):
        base = weights_dir(folder, host)
        if not weights.missing(folder, base=base):
            continue
        size = weights.still_to_fetch(folder, base=base)
        _say(progress, name, "download", f"downloading {STACK[name].label} ({_gb(size)})", folder=folder,
             done_bytes=0, total_bytes=size)

        def relay(event, folder=folder):
            _say(progress, name, "download", f"downloading {STACK[name].label}: {_gb(event['done_bytes'])} of "
                 f"{_gb(event['total_bytes'])}", folder=folder, done_bytes=event["done_bytes"],
                 total_bytes=event["total_bytes"])
        try:
            fetched += weights.download(folder, progress=relay, base=base)["fetched_bytes"]
        except (weights.WeightsError, OSError) as error:
            return _result(name, "needs attention", f"the download of {STACK[name].label} did not finish: {error}",
                           host.download_fix(name), fetched_bytes=fetched)
    done_commands = []
    for image in _missing_images(name, host) if images else ():
        if image["fetch"] in done_commands:
            continue
        done_commands.append(image["fetch"])
        verb = "building" if "build" in image["fetch"] else "downloading"
        _say(progress, name, "image", f"{verb} the container image of {STACK[name].label} (about "
             f"{_gb(image['bytes'])})", image=image["ref"])
        done = host.run(image["fetch"], IMAGE_TIMEOUT, cancel=True)
        if done.returncode != 0:
            return _result(name, "needs attention", f"the container image of {STACK[name].label} could not be "
                           f"got: {_tail(done)}", host.download_fix(name), fetched_bytes=fetched)
    return None if not fetched else {"fetched_bytes": fetched}


@contextmanager
def _load_lock(svc, db, waiting=None):
    """The idle policy's load lock of `svc`'s container while it is started, when the policy is on for it (a
    timeout set, or unloaded): an idle reload and this start never run `run.sh start` at once (it removes the
    container it then runs). Nothing is created where the policy is off. When a reload holds it, `waiting()` is
    called once before this waits for it."""
    policy = idle.Idle(db) if db else None
    if policy is None or not policy.policy_on(svc.name):
        yield None
        return
    path = policy._file(f"idle-load-{policy.group(svc.name)[0]}.lock")
    with ExitStack() as held:
        try:
            held.enter_context(idle._flock(path, fcntl.LOCK_EX | fcntl.LOCK_NB))
        except BlockingIOError:
            if waiting is not None:
                waiting()
            held.enter_context(idle._flock(path, fcntl.LOCK_EX))
        yield policy


def _mark_started(policy, svc):
    """A start the owner asked for ends the idle policy's "unloaded": its state says so no longer (Idle.load's
    own record of a load)."""
    if policy is None or not (svc.on_demand or any((policy.read()["services"].get(other) or {}).get("state")
                                                   == "unloaded" for other in policy.group(svc.name))):
        return           # an on-demand service (vision) is recorded whenever it is started: the idle pass stops it
    with policy._state() as data:
        for other in policy.group(svc.name):
            data["services"].setdefault(other, {}).update(state="loaded", by="owner: nsf services start",
                                                         at=policy.clock())


def _start_parts(name, host, db, progress) -> tuple[dict | None, bool]:
    """Start every part that is not running (each container once): (None on success, else a result; whether a unit
    was asked to start it, which creates its container a moment later). A part whose unit is active is the unit's:
    systemd brings its container back, and only a missing port forwarder beside a running model server is started
    with the deploy's own start (which keeps a running server)."""
    boxes = _containers(name, host)
    found = host.containers(boxes)
    # the memory models' port forwarder is no part of its own: the model server's start brings it up too
    extras = [box for box in boxes if box not in {svc.container for svc in _parts(name)}]
    started, by_unit = set(), False
    for svc in _parts(name):
        if svc.container in started:
            continue
        mine = [svc.container, *([] if started else extras)]
        started.add(svc.container)
        if "stopped" not in [_part_state(found.get(box)) for box in mine]:
            continue
        with _load_lock(svc, db, lambda: _say(progress, name, "start", "waiting for the reload already under way")) \
                as policy:
            now = host.containers(mine)          # under the lock: an idle reload may have started it meanwhile
            if "stopped" not in [_part_state(now.get(box)) for box in mine]:
                continue
            if _active(host, svc):
                if _part_state(now.get(svc.container)) == "stopped":
                    by_unit = True               # its unit is bringing it back
                    continue
                argv = _argv(svc.start, db, host)
            elif _enabled(host, svc):
                argv, by_unit = _supervision().start_argv(svc.unit), True
            else:
                argv = _argv(svc.start, db, host)
            _say(progress, name, "start", f"starting {svc.label}")
            done = host.run(argv, COMMAND_TIMEOUT)
            if done.returncode != 0:
                return _result(name, "needs attention", f"{svc.label} did not start: {_tail(done)}",
                               f"nsf services start {name}"), by_unit
            _mark_started(policy, svc)
    return None, by_unit


def _is(label, now) -> str:
    """"<label> is <state>: <detail>", without saying the same twice."""
    detail = now["detail"]
    return detail if detail.startswith(label) else f"{label} is {now['plain']}: {detail}"


def wait(name, host=None, *, timeout=None, progress=None, db=None, started=False) -> dict:
    """Wait until every part answers: the deploy's wait command, or (SearXNG) its container's health. `started`:
    it was started a moment ago, so a container that is not there yet is waited for (the deploy's wait commands
    allow START_GRACE for it) rather than reported stopped."""
    host = host or Host()
    label = STACK[name].label
    native = _native(name, host)
    if native is not None:
        from . import native as without_containers
        return without_containers.wait(name, host, native, timeout=timeout, progress=progress, db=db, started=started)
    now = status(name, host, db=db)
    if now["state"] == "ready":
        return _result(name, "already done", now["detail"], state="ready")
    runs = any(box.get("status") in ("running", "restarting") for box in now["containers"].values())
    if not started and not (now["state"] == "starting" or (now["state"] == "stopped" and runs)):
        return _result(name, "needs attention", _is(label, now), now["fix"], state=now["state"])
    _say(progress, name, "wait", f"waiting for {label}")
    for svc in _parts(name):
        argv = _wait_argv(svc, timeout)
        if argv is None:
            continue
        done = host.run(_argv(argv, db, host), _wait_seconds(svc, timeout) + 60)
        if done.returncode != 0:
            return _result(name, "needs attention", f"{svc.label} did not become ready: {_tail(done)}",
                           f"nsf services restart {name}", state=status(name, host, db=db)["state"])
    # A part without a wait command (SearXNG) is polled for its whole limit. The others have answered a real request
    # by now, but docker's own health check runs every 30 s, so the container still reads "starting" for up to that
    # long: poll it out (HEALTH_LAG) instead of reporting a service that answers as not ready.
    limit = HEALTH_LAG if all(svc.wait for svc in _parts(name)) else _wait_seconds(_parts(name)[0], timeout)
    began = host.monotonic()
    while host.monotonic() - began < limit:
        state = status(name, host, db=db)["state"]
        if state != "starting" and not (started and state == "stopped"
                                        and host.monotonic() - began < START_GRACE):
            break
        host.sleep(POLL)
    final = status(name, host, db=db)
    if final["state"] != "ready":
        return _result(name, "needs attention", _is(label, final), final["fix"], state=final["state"])
    return _result(name, "done", f"{label} is ready", state="ready")


def ensure(name, host=None, *, db=None, consent=False, progress=None, wake_unloaded=False, timeout=None,
           wait_ready=True, reserved=0) -> dict:
    """Bring `name` up, idempotently: {"service", "status": done | already done | needs attention, "detail",
    "fix", "state", "fetched_bytes"?}. A running healthy container is never restarted; a stopped one is started and
    waited for; missing weights or images are fetched only with `consent` (the plan screen's yes, or --yes).
    `progress(event)` hears {"service", "stage": download | image | start | wait, "text", ...}. A service the idle
    policy unloaded is left so ("already done") unless `wake_unloaded`. With `wait_ready` False it returns once
    the start command has run ("done", state "starting", "held_bytes": the memory it will take, "by_unit": whether
    a unit creates its container a moment later): `nsf start` watches the service come up itself and passes the
    memory of what it started before as `reserved`."""
    host = host or Host()
    label = STACK[name].label
    native = _native(name, host)
    if native is not None:
        from . import native as without_containers
        return without_containers.ensure(name, host, native, db=db, consent=consent, progress=progress,
                                         timeout=timeout, wait_ready=wait_ready, reserved=reserved)
    now = status(name, host, db=db)
    state = now["state"]
    if state == "ready":
        return _result(name, "already done", f"{label} runs and answers", state="ready")
    if state == "failing":
        return _result(name, "needs attention", now["detail"], now["fix"], state=state)
    if state == "cannot_run":
        return _result(name, "needs attention", f"{label} cannot run here: {now['detail']}", now["fix"],
                       state=state, reason=now.get("reason"))
    if now.get("unsure"):
        return _result(name, "needs attention", f"{label} is not started: {now['unsure']}", None, state=state)
    if state == "unloaded" and not wake_unloaded:
        return _result(name, "already done", now["detail"], state=state)
    if name == "search" and not db and state != "starting":
        return _result(name, "needs attention", "the search engine needs the individual's database to start (it "
                       "records where research finds it)", "nsf services start search --db PATH", state=state)
    fetched = 0
    if state == "not_installed":
        missing = now["missing"]
        if not consent:
            size = missing["download_bytes"] + missing["image_bytes"]
            return _result(name, "needs attention", f"{label} is not installed: it needs a download of about "
                           f"{_gb(size)} from the internet, which needs your yes", host.download_fix(name), state=state,
                           download_bytes=missing["download_bytes"], image_bytes=missing["image_bytes"])
        check = preflight(name, host, db=db, reserved=reserved)
        if not check["ok"]:
            return _result(name, "needs attention", f"{label} cannot be installed here: {check['detail']}",
                           check["fix"], state="cannot_run", reason=check["code"])
        got = _fetch(name, host, progress)
        if got is not None and got.get("status"):
            return {**got, "state": "not_installed"}
        fetched = (got or {}).get("fetched_bytes", 0)
    elif state in ("stopped", "unloaded"):
        check = preflight(name, host, db=db, reserved=reserved)
        if not check["ok"]:
            return _result(name, "needs attention", f"{label} cannot start: {check['detail']}", check["fix"],
                           state="cannot_run", reason=check["code"])
    by_unit = False
    if state != "starting":
        failed, by_unit = _start_parts(name, host, db, progress)
        if failed is not None:
            return {**failed, "state": status(name, host, db=db)["state"], "fetched_bytes": fetched}
    if not wait_ready:
        return _result(name, "done", f"{label} is starting", state="starting", fetched_bytes=fetched,
                       held_bytes=0 if state == "starting" else now.get("memory_bytes") or 0, by_unit=by_unit)
    waited = wait(name, host, timeout=timeout, progress=progress, db=db, started=state != "starting")
    if waited["status"] == "needs attention":
        return {**waited, "fetched_bytes": fetched}
    return _result(name, "done", f"{label} is ready" + (f" (downloaded {_gb(fetched)})" if fetched else ""),
                   state="ready", fetched_bytes=fetched)


def start(name, host=None, *, db=None, progress=None, timeout=None) -> dict:
    """`nsf services start`: ensure without downloading; a service the idle policy unloaded is started too."""
    return ensure(name, host, db=db, consent=False, progress=progress, wake_unloaded=True, timeout=timeout)


def lacking(name, host=None) -> dict:
    """What `nsf services fetch` would get for `name`, from what is missing and not from whether it can run here
    (status says "cannot run here" before it looks at the weights): {"unsure": why the settings cannot be read, or
    None; "weights": {folder: bytes still to fetch}; "images": [{"ref", "bytes", ...}] missing; "docker": None, or
    Docker's problem ({"code", "detail"}) when the images cannot be looked at}. Read only."""
    host = host or Host()
    native = _native(name, host)
    if native is not None:
        from . import native as without_containers
        return without_containers.lacking(name, host, native)
    unsure = _unsure(name, host)
    if unsure:
        return {"unsure": unsure, "weights": {}, "images": [], "docker": None}
    docker = host.docker()
    ok = docker["code"] == "ok"
    return {"unsure": None, "weights": _missing_weights(name, host), "images": _missing_images(name, host) if ok
            else [], "docker": None if ok or not images(name, host) else docker}


def fetch(name, host=None, *, progress=None, images=True) -> dict:
    """`nsf services fetch`: download the missing weights and get the missing images of `name`, and nothing else
    (no start, no individual). The caller has the owner's yes. The weights are downloaded whether or not the service
    can run here yet (no NVIDIA GPU, no Docker); an image needs Docker, so without it the image needs attention once
    the weights are here. The free disk is checked per disk the downloads land on. `images` False: the weights only
    (`nsf setup`'s vision step: its image is the local model's, never pulled for it alone)."""
    host = host or Host()
    label = STACK[name].label
    native = _native(name, host)
    if native is not None:
        from . import native as without_containers
        return without_containers.fetch(name, host, native, progress=progress, images=images)
    found = lacking(name, host)
    if not images:
        found = {**found, "images": [], "docker": None}
    if found["unsure"]:
        return _result(name, "needs attention", f"nothing was fetched for {label}: {found['unsure']}", None)
    docker = found["docker"]
    no_docker = None
    if docker is not None:
        verdict = _verdict(name, host, docker["code"], docker["detail"], [])
        no_docker = _result(name, "needs attention", f"the container image of {label} needs Docker: "
                            f"{docker['detail']}", verdict["fix"], reason=docker["code"])
    everything = f"{label} has everything it needs on this computer" if images else \
        f"the files of {label} are on this computer"
    if not found["weights"] and not found["images"]:
        if no_docker is not None:
            return {**no_docker, "detail": f"nothing was fetched for {label}: {docker['detail']}", "fetched_bytes": 0}
        return _result(name, "already done", everything, fetched_bytes=0)
    pulls = images and docker is None
    for entry in _by_device(_disk_need(name, host, images=pulls)).values():
        try:
            free = host.disk(entry["path"])
        except OSError:
            continue
        if free - entry["bytes"] < DISK_MARGIN:
            return _result(name, "needs attention", f"not enough free disk for {label}: {' and '.join(entry['what'])}"
                           f" need about {_gb(entry['bytes'])}; {_gb(free)} is free", None, reason="low_disk")
    got = _fetch(name, host, progress, images=pulls)
    if got is not None and got.get("status"):
        return {**got, "fix": f"nsf services fetch {name}"}
    fetched = (got or {}).get("fetched_bytes", 0)
    if no_docker is not None:
        return {**no_docker, "detail": f"the weights of {label} are on this computer"
                + (f" (downloaded {_gb(fetched)})" if fetched else "") + f"; {no_docker['detail']}",
                "fetched_bytes": fetched}
    return _result(name, "done", everything + (f" (downloaded {_gb(fetched)})" if fetched else ""),
                   fetched_bytes=fetched)


def _folders(name, host) -> list[str]:
    """The model folders `name` reads here: those of the provider that runs it without containers when it names its
    own (`FOLDERS`: speech recognition on a Mac reads whisper.cpp's file, MS-21), else the catalog's for the service."""
    native = _native(name, host)
    folders = list(getattr(native, "FOLDERS", None) or weights.folders(name))
    if native is not None and name == "voice":          # speech synthesis, the second unit (MS-22), reads Kokoro's
        from . import native_voice
        folders += native_voice.more_folders(host)
    return folders


def unverified(name, host=None) -> int:
    """Bytes of weights in place that setup's one-time sha256 check would read now (weights.unverified; stat only):
    0 when the settings cannot be read (nothing is checked then)."""
    host = host or Host()
    folders = _folders(name, host)
    if not folders or _unsure(name, host):
        return 0
    return sum(weights.unverified(folder, base=weights_dir(folder, host)) for folder in folders)


def verify(name, host=None, *, progress=None, force=False) -> dict:
    """Check the sha256 of every weights file of `name` that is in place at its size against the catalog (weights.
    verify: a file checked before and unchanged since, by path, size, mtime, inode, device and ctime, is not read
    again unless `force`; one in a folder others may write to is read every time).
    {"service", "status": done | already done | needs attention, "detail", "fix", "checked_bytes", "bad"}."""
    host = host or Host()
    label = STACK[name].label
    unsure = _unsure(name, host)
    if unsure:
        return _result(name, "needs attention", f"the files of {label} were not checked: {unsure}", None,
                       checked_bytes=0, bad=[])
    checked, bad = 0, []
    for folder in _folders(name, host):
        def relay(event, folder=folder):
            _say(progress, name, "verify", f"checking the files of {label}: {_gb(event['done_bytes'])} of "
                 f"{_gb(event['total_bytes'])}", folder=folder, done_bytes=event["done_bytes"],
                 total_bytes=event["total_bytes"])
        out = host.verify_weights(folder, base=weights_dir(folder, host), progress=relay, force=force)
        checked += out["checked_bytes"]
        bad += out["bad"]
    if bad:
        return _result(name, "needs attention", f"{bad[0]} does not match the pinned sha256 (it is damaged or was "
                       f"changed){f', and {len(bad) - 1} more' if len(bad) > 1 else ''}; delete it, then run: nsf "
                       f"services fetch {name}", f"nsf services fetch {name}", checked_bytes=checked, bad=bad)
    missing = {} if checked else _missing_weights(name, host, _folders(name, host))   # nothing read: were they there?
    if missing:
        return _result(name, "needs attention", f"the files of {label} are not all on this computer "
                       f"({_gb(sum(missing.values()))} still to fetch)", f"nsf services fetch {name}",
                       checked_bytes=0, bad=[])
    if not checked:
        return _result(name, "already done", f"the files of {label} were checked before", checked_bytes=0, bad=[])
    return _result(name, "done", f"the files of {label} match the pinned sha256 ({_gb(checked)} checked)",
                   checked_bytes=checked, bad=[])


def stop(name, host=None, *, db=None) -> dict:
    """Stop every part that runs, with its unit when that is active, else the deploy's stop command."""
    host = host or Host()
    native = _native(name, host)
    if native is not None:
        from . import native as without_containers
        return without_containers.stop(name, host, native, db=db)
    now = status(name, host, db=db)
    if now["state"] == "cannot_run" and now.get("reason") in ("no_docker", "docker_denied", "docker_down"):
        return _result(name, "needs attention", now["detail"], now["fix"], state=now["state"])
    if name == "memory" and now.get("unsure"):        # which containers to stop cannot be told
        return _result(name, "needs attention", f"{STACK[name].label} was not stopped: {now['unsure']}", None,
                       state=now["state"])
    if not any(s.get("status") not in ("missing", "exited", "created", "dead") for s in now["containers"].values()):
        return _result(name, "already done", f"{STACK[name].label} is not running", state=now["state"])
    stopped = set()
    for svc in _parts(name):
        if svc.container in stopped:
            continue
        stopped.add(svc.container)
        if _active(host, svc):
            done = host.run(_supervision().stop_argv(svc.unit), COMMAND_TIMEOUT)
        elif name == "search" and not db:
            done = _stop_search(host)
        else:
            done = host.run(_argv(svc.stop, db, host), COMMAND_TIMEOUT)
        if done.returncode != 0:
            return _result(name, "needs attention", f"{svc.label} did not stop: {_tail(done)}",
                           f"nsf services stop {name}", state=status(name, host, db=db)["state"])
    return _result(name, "done", f"{STACK[name].label} is stopped", state="stopped")


def _stop_search(host):
    """`nsf web searxng stop` without a database: the container only (it is found by its name and label)."""
    from ..webcortex.providers.searxng import Container

    def runner(argv, **kw):
        return host.run(argv, kw.get("timeout") or COMMAND_TIMEOUT)
    out = Container(runner=runner).stop()
    return subprocess.CompletedProcess([], 0, json.dumps(out), "")


def restart(name, host=None, *, db=None, progress=None, timeout=None) -> dict:
    """Stop, then start (the owner asked for it; nothing is downloaded)."""
    host = host or Host()
    stopped = stop(name, host, db=db)
    if stopped["status"] == "needs attention":
        return stopped
    return start(name, host, db=db, progress=progress, timeout=timeout)


# ---- on demand: the practice phone (NERVOUS; deploy/mobile) ------------------------------------------------------
#
# Not one of the four stack services: it is in neither STACK nor NAMES, so `nsf setup` and `nsf start` never start
# it, and nothing is downloaded without the caller's consent. `phone_preflight` tells in plain sentences when this
# machine cannot host a practice phone (its images are for 64-bit ARM; it needs KVM and its virtual network devices,
# Docker, 21 GiB of free memory as deploy/mobile/run.sh checks, and disk for the downloads).

@dataclass(frozen=True)
class OnDemand:
    name: str
    label: str
    gives: str
    script: str                # relative to the repository
    containers: tuple


ON_DEMAND_DEVICES = {"phone": OnDemand("phone", "the practice phone",
                               words("{agent} can practise phone tasks on a virtual phone on your machine"),
                               "deploy/mobile/run.sh", ("neuroscifi-mobile-device", "neuroscifi-mobile-organs"))}
PHONE_SERIAL = "127.0.0.1:6520"
PHONE_MEMORY = 21 * GIB        # deploy/mobile/mobile.env NSF_MOBILE_MIN_AVAILABLE_GB (`free -g`: GiB)
PHONE_MACHINES = ("aarch64", "arm64")
PHONE_DEVICES = ("/dev/kvm", "/dev/vhost-vsock", "/dev/vhost-net", "/dev/net/tun")
ORGANS_IMAGE = "the organs image (adb and Appium)"
# What the downloads take, measured on the reference host (bytes on disk; the container image as `docker image ls`
# gives it), and the disk the phone takes once unpacked and copied for a run.
PHONE_DOWNLOADS = (("the virtual phone's system images", 1_314_229_765), ("its host tools", 785_835_680),
                   ("the phone's container image", 2_470_000_000), (ORGANS_IMAGE, 600_000_000),
                   ("the Mobilerun Portal app", 54_084_279))
PHONE_UNPACKED = 2 * 3_708_074_275


def _phone_env(host) -> dict:
    """The literal settings of deploy/mobile/mobile.env (`NAME=value`; `NAME=${NAME:-default}` is the environment's
    value, else the default)."""
    out = {}
    try:
        text = (host.repo / "deploy" / "mobile" / "mobile.env").read_text(encoding="utf-8")
    except OSError:
        return out
    for line in text.splitlines():
        match = re.fullmatch(r"(NSF_MOBILE_[A-Z0-9_]+)=(\S*)", line.strip())
        if not match:
            continue
        name, value = match.groups()
        default = re.fullmatch(r"\$\{" + name + r":-(.*)\}", value)
        if default:
            value = os.environ.get(name) or default.group(1)
        out[name] = value.replace("$HOME", str(host._home()))
    return out


def phone_data(host) -> Path:
    return Path(_phone_env(host).get("NSF_MOBILE_DATA") or host._home() / ".local" / "share" / "neuroscifi" /
                "mobile")


def phone_lacking(host=None) -> list[str]:
    """What the practice phone still needs downloaded or built (plain words); [] when everything is here."""
    host = host or Host()
    env, data = _phone_env(host), phone_data(host)
    out = []
    cf = data / "cf"
    if not (cf / "product" / "super.img").is_file() or not (cf / "host" / "bin" / "launch_cvd").is_file():
        out.append("the virtual phone's system images and host tools")
    if not env.get("NSF_MOBILE_DEVICE_IMAGE") or not host.has_image(env["NSF_MOBILE_DEVICE_IMAGE"]):
        out.append("the phone's container image")
    if not env.get("NSF_MOBILE_ORGANS_IMAGE") or not host.has_image(env["NSF_MOBILE_ORGANS_IMAGE"]):
        out.append(ORGANS_IMAGE)
    version = env.get("NSF_MOBILE_PORTAL_VERSION", "")
    if not (data / "apks" / f"com.mobilerun.portal-{version}.apk").is_file():
        out.append("the Mobilerun Portal app")
    return out


def phone_preflight(host=None, *, machine=None, access=None) -> dict:
    """Can this machine host a practice phone? {"ok", "code", "detail", "fix", "checks"}. code: ok | wrong_machine |
    no_kvm | no_docker | docker_denied | docker_down | low_memory | low_disk. `machine` and `access(path)` replace
    platform.machine() and the read-write check of a device (tests)."""
    host = host or Host()
    label = ON_DEMAND_DEVICES["phone"].label
    cannot = "your machine cannot host a practice phone"
    checks = []

    def verdict(code, detail, fix=None):
        return {"ok": False, "code": code, "detail": detail, "fix": fix, "checks": checks}
    arch = (machine or platform.machine() or "unknown").lower()
    ok = arch in PHONE_MACHINES
    checks.append({"check": "machine", "ok": ok, "detail": arch})
    if not ok:
        return verdict("wrong_machine", f"{cannot}: its system images are made for 64-bit ARM computers, and this "
                                        f"one is {arch}")
    access = access or (lambda path: os.access(path, os.R_OK | os.W_OK))
    for device in PHONE_DEVICES:
        ok = access(device)
        checks.append({"check": device, "ok": ok, "detail": "open" if ok else "missing or not open to this account"})
        if not ok:
            why = ("it needs hardware virtualisation (KVM), and /dev/kvm is missing or not open to this account"
                   if device == "/dev/kvm" else f"it needs {device}, which is missing or not open to this account")
            return verdict("no_kvm", f"{cannot}: {why}")
    docker = host.docker()
    checks.append({"check": "docker", "ok": docker["code"] == "ok", "detail": docker["detail"]})
    if docker["code"] != "ok":
        fix = _verdict("phone", host, docker["code"], "", [])["fix"]
        return verdict(docker["code"], f"{cannot} yet: {docker['detail']}", fix)
    mem = None
    try:
        mem = host.read_memory()
    except Exception:                 # a measurement must never stop the report
        pass
    if mem and mem.get("available_bytes") is not None:
        avail = mem["available_bytes"]
        ok = avail >= PHONE_MEMORY
        checks.append({"check": "memory", "ok": ok, "need_bytes": PHONE_MEMORY, "available_bytes": avail,
                       "detail": f"{_gb(avail)} of memory free; {label} needs {_gb(PHONE_MEMORY)} free to start"})
        if not ok:
            return verdict("low_memory", f"{cannot} right now: it has {_gb(avail)} of memory free, and {label} needs "
                                         f"{_gb(PHONE_MEMORY)} free to start",
                           "stop a service you are not using (nsf services stop NAME), then ask again")
    need = (sum(b for _what, b in PHONE_DOWNLOADS) if phone_lacking(host) else 0) + PHONE_UNPACKED
    try:
        free = host.disk(_existing(phone_data(host)))
    except OSError:
        free = None
    if free is not None:
        ok = free - need >= DISK_MARGIN
        checks.append({"check": "disk", "ok": ok, "need_bytes": need, "free_bytes": free,
                       "detail": f"{label} needs about {_gb(need)} of disk; {_gb(free)} is free"})
        if not ok:
            return verdict("low_disk", f"{cannot} right now: it needs about {_gb(need)} of disk, and {_gb(free)} is "
                                       "free")
    return {"ok": True, "code": "ok", "detail": f"{label} can run here", "fix": None, "checks": checks}


def phone_status(host=None) -> dict:
    """What the practice phone is now, read only: {"service", "state", "plain", "detail", "containers", "lacking"}.
    state: ready | starting | stopped | not_installed."""
    host = host or Host()
    phone = ON_DEMAND_DEVICES["phone"]
    boxes = host.containers(list(phone.containers))
    running = [n for n in phone.containers if (boxes.get(n) or {}).get("status") == "running"]
    lacking = phone_lacking(host)
    if len(running) == len(phone.containers):
        state, detail = "ready", f"{phone.label} is running"
    elif running:
        state, detail = "starting", f"{phone.label} is partly running ({', '.join(running)})"
    elif lacking:
        state, detail = "not_installed", f"{phone.label} is not installed (missing {' and '.join(lacking)})"
    else:
        state, detail = "stopped", f"{phone.label} is stopped"
    return {"service": "phone", "state": state, "plain": STATES[state], "detail": detail, "containers": boxes,
            "lacking": lacking}


def _phone_step(host, args, timeout, *, cancel=False):
    return host.run(["bash", str(host.repo / ON_DEMAND_DEVICES["phone"].script), *args], timeout, cancel=cancel)


def phone_ensure(host=None, *, consent=False, progress=None, machine=None, access=None) -> dict:
    """Bring the practice phone up: never by default, and nothing downloaded without `consent`. Steps (each through
    deploy/mobile/run.sh): fetch and build what is missing (consent), device-start (the egress block goes in before
    the phone boots), organs-start, connect 127.0.0.1:6520, portal. A failed step after fetching stops what started.
    """
    host = host or Host()
    phone = ON_DEMAND_DEVICES["phone"]
    now = phone_status(host)
    if now["state"] == "ready":
        return _result("phone", "already done", now["detail"])
    pre = phone_preflight(host, machine=machine, access=access)
    if not pre["ok"]:
        return _result("phone", "cannot run here", pre["detail"], pre["fix"], code=pre["code"])
    lacking = now["lacking"]
    if lacking and not consent:
        size = sum(b for _what, b in PHONE_DOWNLOADS)
        return _result("phone", "needs consent", f"{phone.label} needs downloads of about {_gb(size)} first: "
                                                 f"{' and '.join(lacking)}", None, lacking=lacking)
    steps = []
    if any(what != ORGANS_IMAGE for what in lacking):
        steps.append((("fetch",), IMAGE_TIMEOUT, True, "downloading the practice phone"))
    if ORGANS_IMAGE in lacking:
        steps.append((("build",), IMAGE_TIMEOUT, True, "building the organs image"))
    steps += [(("device-start",), 600.0, False, "starting the virtual phone"),
              (("organs-start",), COMMAND_TIMEOUT, False, "starting adb and Appium"),
              (("connect", PHONE_SERIAL), 600.0, False, "waiting for the phone to finish starting"),
              (("portal", PHONE_SERIAL), 600.0, False, "putting the Mobilerun Portal on the phone")]
    for args, timeout, cancel, text in steps:
        _say(progress, "phone", args[0], text)
        done = _phone_step(host, args, timeout, cancel=cancel)
        if done.returncode != 0:
            if args[0] not in ("fetch", "build"):
                phone_stop(host)
            return _result("phone", "needs attention", f"{phone.label} did not start ({text}): {_tail(done)}")
    return _result("phone", "done", f"{phone.label} is running; adb on {PHONE_SERIAL}, Appium on 127.0.0.1:4723")


def phone_stop(host=None) -> dict:
    """Stop the organs and the phone (and remove the phone's runtime copies)."""
    host = host or Host()
    failed = [args[0] for args in (("organs-stop",), ("device-stop",))
              if _phone_step(host, args, COMMAND_TIMEOUT).returncode != 0]
    if failed:
        return _result("phone", "needs attention", f"{ON_DEMAND_DEVICES['phone'].label} did not stop ({', '.join(failed)})")
    return _result("phone", "done", f"{ON_DEMAND_DEVICES['phone'].label} is stopped")
