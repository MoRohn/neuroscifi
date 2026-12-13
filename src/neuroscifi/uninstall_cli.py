"""`nsf uninstall`: remove NeuroSciFi from your machine (the owner's request of 2026-12-12).

Two levels; the first is the default:
  remove NeuroSciFi          the app and everything it downloaded; kept, where they are: the individual (your Neuro
                             agent's memory) and every file beside it, Pocket's pairings, your settings and keys
                             (~/.config/neuroscifi: Pocket's certificate among them) and anything else of yours in
                             ~/.local/share/neuroscifi. Reinstalling later finds them.
  --everything               all of that too: you type "everything" to confirm (--yes with --everything does not ask)

Every item is shown with its path and size before the question. What is removed, in this order, each named by the
code that makes it (never guessed):
  1. a systemd user unit of NeuroSciFi, if any (disabled and stopped first); the processes of this app's environment
     (`nsf start` first: it stops its research worker, console and Pocket itself; then any other `nsf`); then the stack
     services (services.stop) and the practice phone (services.phone_stop)
  2. the Docker containers stack/services.py names, then the images it names (the vLLM image, about 39 GB; SearXNG;
     the voice images; the practice phone's). A container or image NeuroSciFi does not name is never touched, and an
     image another container uses is kept. No Docker volume: the deploy scripts mount folders, removed in 3
  3. the paths of PATHS: the model weights (a weights folder your settings put elsewhere is listed and kept), the
     practice phone's downloads, the caches, the installer's record, the nsf link, uv (only when the installer's
     record says the installer put it there), then the app folder with its .venv: the one the installer's record
     names (or --dir), removed whole only when the installer made it (its mark), else only the .venv it made
A hardened system install (deploy/install.sh: units under /etc/systemd/system, /opt/neuroscifi) is never changed: the
exact administrator commands are printed instead.

Safety: nothing outside the known roots is removed (an odd path such as /, your home folder or one with .. is
refused), no link is followed (a link is removed, never what it leads to), and a second run says there is nothing
left. The removal log is written outside what is removed: ~/.local/state/neuroscifi/uninstall.log, or
~/.local/state/neuroscifi-uninstall.log with --everything. Exit code 0: done (or nothing to do, or cancelled); 2: an
error, or an item that could not be removed (the message says which and why); 130: stopped with Ctrl-C.
"""
from __future__ import annotations

import argparse
import contextlib
from dataclasses import asdict, dataclass
import fnmatch
import json
import os
import re
from pathlib import Path
import shlex
import shutil
import signal
import stat
import subprocess
import sys
import time

from .agent_words import words
from .paths import home as account_home

APP, EVERYTHING, KEPT, ADMIN = "app", "everything", "kept", "admin"
WORD = "everything"
PAGE_COMMAND = "curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh"
STOP_GRACE = 12.0           # nsf start's own grace for its services is 8 s (start_cli.STOP_GRACE)
COMMAND_TIMEOUT = 120.0

# What NeuroSciFi puts in an account's home, each with the code that puts it there. "path" is a template over the
# roots ({home}, {data}, {config}, {state}, {cache}, {bin}); its last part may hold a * (each match is one item).
# "level": APP is removed at both levels, EVERYTHING only with --everything. "when": a Where attribute that must be
# true. "kind": "path" (the default), "unit" (a systemd user unit: disabled and stopped first) or "launchd" (a
# launchd agent's plist: booted out first). A later package adds its own entries here, before `nsf uninstall` runs
# (the Mac's launchd agents and providers, MS-33).
PATHS = [
    {"key": "unit", "kind": "unit", "what": "a systemd user unit named for NeuroSciFi", "level": KEPT,
     "path": "{config}/systemd/user/neuroscifi-*", "by": "none: nsf setup installs no systemd user unit",
     "note": "kept: nsf makes no systemd user unit, so this one is yours"},
    {"key": "models", "what": "the model weights", "level": APP, "path": "{data}/neuroscifi/models",
     "by": "stack/weights.py models_root"},
    {"key": "phone", "what": "the practice phone's downloads", "level": APP, "path": "{data}/neuroscifi/mobile",
     "by": "deploy/mobile/mobile.env NSF_MOBILE_DATA"},
    {"key": "cache", "what": "the services' caches", "level": APP, "path": "{cache}/neuroscifi",
     "by": "deploy/*/*.env NSF_*_CACHE_DIR"},
    {"key": "install-record", "what": "the installer's record of this install", "level": APP,
     "path": "{state}/neuroscifi/install.json", "by": "scripts/install/install.sh STATE_FILE"},
    {"key": "install-log", "what": "the installer's log", "level": APP, "path": "{state}/neuroscifi/install.log",
     "by": "scripts/install/install.sh LOG"},
    {"key": "weights-stamp", "what": "the record of the weights already checked", "level": APP,
     "path": "{state}/neuroscifi/weights-verified.json", "by": "stack/weights.py stamp_path"},
    {"key": "nsf-link", "what": "the nsf command", "level": APP, "path": "{bin}/nsf", "when": "link_ours",
     "by": "scripts/install/install.sh link_nsf"},
    {"key": "uv", "what": "uv, which the installer put here", "level": APP, "path": "{bin}/uv", "when": "uv_ours",
     "by": "scripts/install/install.sh install_uv"},
    {"key": "uvx", "what": "uvx, which came with uv", "level": APP, "path": "{bin}/uvx", "when": "uv_ours",
     "by": "astral's uv installer"},
    {"key": "uv-receipt", "what": "uv's install receipt", "level": APP, "path": "{config}/uv/uv-receipt.json",
     "when": "uv_ours", "by": "astral's uv installer (its receipt)"},
    {"key": "state", "what": "the installer's folder (and the removal's log)", "level": EVERYTHING, "path": "{state}/neuroscifi",
     "by": "scripts/install/install.sh STATE_DIR"},
    {"key": "config", "what": "your settings and keys (Pocket's certificate and its authority among them)",
     "level": EVERYTHING, "path": "{config}/neuroscifi", "by": "nsf setup (setup_cli._run, pocket/tls.py)"},
    {"key": "data", "what": words("{agent's} memory: the individual, Pocket's pairings and your files there"),
     "level": EVERYTHING, "path": "{data}/neuroscifi", "by": "nsf setup (the individual's default place)"},
]
# What a Mac provider puts on the computer is deploy/macos/providers.json's `installs` (one source: machine/providers.py
# reads it, machine/darwin/memory.py installs from it); the removal derives its entries from there. The role says what
# is done at the default level: the app (agents, venvs, the conversion environment, caches, sockets, pids, logs) goes, APP; the settings, the key
# and the weights are covered by the entries of PATHS above ("config", "models") and so stay at this level. A role this
# list does not know is shown, kept. A "vm" (the search engine's virtual machine, MS-19) is deleted with its own colima
# first (delete_vm), then its folder goes like any other.
INSTALL_ROLES = {"agent": APP, "venv": APP, "convert": APP, "cache": APP, "sockets": APP, "pid": APP, "log": APP,
                 "vm": APP, "runtime": APP, "record": APP}
INSTALL_COVERED = ("config", "key", "weights")


def install_entries(w=None) -> list[dict]:
    """PATHS-shaped entries for every `installs` item of every provider in providers.json (the running app's, else
    the app folder's); [] when the file cannot be read."""
    from .machine import providers
    from .machine.darwin.providers import REPO
    for base in (REPO, w.app if w else None):
        path = base and Path(base) / "deploy" / "macos" / "providers.json"
        if not path or not path.is_file():
            continue
        try:
            found = providers.read(path)
        except (OSError, ValueError):
            continue
        out, seen = [], set()
        for service, candidates in found.items():
            for provider in candidates:
                for n, item in enumerate(provider.installs):
                    if item["role"] in INSTALL_COVERED or item["path"] in seen:
                        continue                # a path two providers share (the local model's agents) is one entry
                    seen.add(item["path"])
                    template = "{home}/" + item["path"][2:]
                    entry = {"key": f"install:{provider.id}:{item['role']}:{n}", "what": item["what"],
                             "level": INSTALL_ROLES.get(item["role"], KEPT), "path": template,
                             "by": f"deploy/macos/providers.json {provider.id} installs"}
                    if item["role"] == "agent":
                        entry["kind"] = "launchd"
                    if entry["level"] == KEPT:
                        entry["note"] = f"kept: this removal does not know a {item['role']!r}"
                    out.append(entry)
                    if item["role"] == "log":         # its older part, exactly named
                        out.append(dict(entry, key=entry["key"] + ".1", path=entry["path"] + ".1"))
        return out
    return []


def entries(w) -> list[dict]:
    """PATHS with the providers' installs just before the EVERYTHING-level entries (the folders that hold them)."""
    first = next((i for i, e in enumerate(PATHS) if e["level"] == EVERYTHING), len(PATHS))
    return [*PATHS[:first], *install_entries(w), *PATHS[first:]]


# uv's Python that the app's environment runs (`home =` in <app>/.venv/pyvenv.cfg, made by `uv venv -p 3.12` in
# install.sh install_python) is removed with the installer's uv; the rest of uv's folders, which other projects of yours
# may use, are listed and kept (plan: _uv_python).
UV_PYTHONS = "{data}/uv/python"
UV_KEPT = (("{data}/uv", "uv's other Pythons and tools", "other projects of yours may use them; to remove them: "
            "rm -rf {path}"),
           ("{cache}/uv", "uv's download cache", "shared with other projects of yours; to empty it: uv cache clean "
            "(once uv is removed: rm -rf {path})"))
# Containers the stack's code names besides the ones of the current settings (stack/services.py _containers): the
# memory models' other layout (deploy/memory/memory.env), so a layout used before is removed too.
OTHER_CONTAINERS = ("neuroscifi-memory", "neuroscifi-memory-embed", "neuroscifi-memory-rerank",
                    "neuroscifi-memory-ports")
# Docker volumes NeuroSciFi names: none today (every deploy script mounts folders). A later package adds its own.
VOLUMES: list[str] = []
# The hardened system install (deploy/install.sh): looked at, never changed. Under NSF_UNINSTALL_SYSROOT in tests.
SYSTEM_UNITS = "etc/systemd/system"
SYSTEM_PATHS = ("opt/neuroscifi", "etc/neuroscifi", "var/lib/neuroscifi-wake",
                "etc/polkit-1/rules.d/49-neuroscifi-idle.rules")
SYSTEM_DATA = "var/lib/neuroscifi"
SYSTEM_USER = "neuroscifi"


class Ask:
    """Where questions go (tests replace it)."""

    @staticmethod
    def line(prompt):
        return input(prompt)


ASK = Ask()


def register(sub):
    p = sub.add_parser("uninstall", help="remove NeuroSciFi from your machine (keeps your Neuro agent's memory unless "
                                         "--everything)",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--everything", action="store_true", help="remove everything, your Neuro agent's memory, settings "
                                                             "and keys included")
    p.add_argument("--yes", action="store_true", help="go ahead without asking (with --everything: remove everything "
                                                      "without asking)")
    p.add_argument("--dry-run", action="store_true", help="show what would be removed; change nothing")
    p.add_argument("--json", action="store_true", help="print the report as JSON (asks nothing: --yes or --dry-run)")
    p.add_argument("--dir", type=Path, help="the app folder (default: the one the installer recorded)")
    p.set_defaults(handler=_main)


# ---- where things are ------------------------------------------------------------------------------------------------

@dataclass
class Where:
    home: Path
    data: Path
    config: Path
    state: Path
    cache: Path
    bin: Path
    app: Path
    is_app: bool               # a NeuroSciFi folder
    app_made: bool             # the installer made it (its mark): removed whole
    venv_made: bool            # the installer made its .venv (its mark)
    uv_ours: bool              # the installer's record says the installer put uv here
    link_ours: bool            # ~/.local/bin/nsf is a link to this app's nsf
    db: Path | None            # the individual the setup record names
    record_unread: Path | None = None    # a setup record that is there but cannot be read: where the individual is
                                         # is not known, so the app folder is never removed whole

    def roots(self) -> dict:
        return {"home": self.home, "data": self.data, "config": self.config, "state": self.state,
                "cache": self.cache, "bin": self.bin}

    def log_path(self, level) -> Path:
        if level == EVERYTHING:
            return self.state / "neuroscifi-uninstall.log"
        return self.state / "neuroscifi" / "uninstall.log"


def _real(path) -> Path:
    """`path` as the file system has it: links followed, // /. and .. resolved, no trailing / (the paths compared to
    decide what is kept, so that no spelling of a folder passes for another)."""
    return Path(os.path.realpath(path))


def _xdg(name, default) -> Path:
    value = os.environ.get(name)
    return _real(value if value and value.startswith("/") and "\n" not in value else default)


def is_app(path) -> bool:
    try:
        if not stat.S_ISDIR(os.lstat(path).st_mode):
            return False
        text = (Path(path) / "pyproject.toml").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return any(line.strip() == 'name = "neuroscifi"' for line in text.splitlines()) and \
        (Path(path) / "src" / "neuroscifi" / "cli.py").is_file()


def _own_file(path) -> bool:
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()


def read_install_record(state: Path) -> dict:
    """install.json, read only from a regular file of this account; {} otherwise."""
    path = state / "neuroscifi" / "install.json"
    if not _own_file(path):
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


class Refused(Exception):
    """A removal that cannot go ahead safely: nothing is changed (exit 2)."""


def where(dir_arg=None) -> Where:
    home = _real(account_home())
    data = _xdg("XDG_DATA_HOME", home / ".local" / "share")
    config = _xdg("XDG_CONFIG_HOME", home / ".config")
    state = _xdg("XDG_STATE_HOME", home / ".local" / "state")
    cache = _xdg("XDG_CACHE_HOME", home / ".cache")
    bin_dir = home / ".local" / "bin"
    record = read_install_record(state)
    choices = record.get("choices") if isinstance(record.get("choices"), dict) else {}
    recorded = choices.get("dir") if isinstance(choices.get("dir"), str) and choices.get("dir") else None
    if recorded and not dir_arg and (not recorded.startswith("/") or "\n" in recorded):
        raise Refused(f"the installer's record names the app folder as {recorded!r}, not a plain absolute path; "
                      "name the folder with --dir")
    app = _real(os.path.expanduser(str(dir_arg or recorded or data / "neuroscifi" / "app")))
    done = record.get("done") if isinstance(record.get("done"), list) else []
    uv_ours = record.get("uv_by_installer") is True or "uv" in done
    link = bin_dir / "nsf"
    try:
        link_ours = link.is_symlink() and _real(link) == _real(app / ".venv" / "bin" / "nsf")
    except OSError:
        link_ours = False
    db, unread = None, None
    from .setup_record import read_setup_record, setup_record_path
    record_path = setup_record_path()
    if os.path.lexists(record_path):          # none: setup's default place, which is kept with the data folder
        try:
            found = read_setup_record(record_path)
        except Exception:      # another account's, writable by others, not JSON: what it names is not known
            found = None
        value = found.get("db", "") if isinstance(found, dict) else None
        if isinstance(value, str) and value.startswith("/") and "\n" not in value:
            db = _real(value)
        elif value != "":
            unread = record_path
    made = is_app(app)
    return Where(home=home, data=data, config=config, state=state, cache=cache, bin=bin_dir, app=app, is_app=made,
                 app_made=made and ((app / ".git" / "neuroscifi-installed").is_file()
                                    or (app / ".neuroscifi-archive").is_file()),
                 venv_made=made and (app / ".venv" / ".neuroscifi-installer").is_file(),
                 uv_ours=uv_ours, link_ours=link_ours, db=db, record_unread=unread)


# ---- safety ----------------------------------------------------------------------------------------------------------

def _inside(path: Path, root: Path) -> bool:
    return path == root or root in path.parents


def allowed_roots(w: Where) -> list[Path]:
    """The folders (and files) a removal may touch: NeuroSciFi's own under each root, the app when it is a NeuroSciFi
    folder, the nsf link and uv's pieces (only when the installer put uv here), the user units and launchd agents."""
    roots = [w.data / "neuroscifi", w.config / "neuroscifi", w.state / "neuroscifi", w.cache / "neuroscifi",
             w.config / "systemd" / "user", w.home / "Library" / "LaunchAgents", w.home / "Library" / "Logs" /
             "neuroscifi", w.home / "Library" / "Caches" / "neuroscifi", w.home / ".local" / "share" / "neuroscifi",
             w.home / ".local" / "state" / "neuroscifi"]
    if w.is_app:
        roots.append(w.app)
    if w.link_ours:
        roots.append(w.bin / "nsf")
    if w.uv_ours:
        roots += [w.bin / "uv", w.bin / "uvx", w.data / "uv" / "python", w.config / "uv" / "uv-receipt.json"]
    return roots


def refused(path, w: Where) -> str | None:
    """Why `path` may not be removed; None when it may. Never /, the home folder or a folder above it, a relative path
    or one with .., or anything outside the known roots; nor a path reached through a link below its root."""
    text = str(path)
    if not text.startswith("/") or ".." in Path(text).parts or "\n" in text:
        return f"{text} is not a plain absolute path"
    path = Path(os.path.normpath(text))
    if path == Path("/") or path == w.home or path in w.home.parents:
        return f"{text} is the home folder or a folder above it"
    for root in allowed_roots(w):
        if root == Path("/") or root == w.home or root in w.home.parents:
            continue
        if not _inside(path, root):
            continue
        step = path.parent
        while _inside(step, root) and step != root.parent:       # every folder from the root down is a real one
            if os.path.islink(step):
                return f"{step} is a link: nothing is removed through it"
            if step == root:
                break
            step = step.parent
        return None
    return f"{text} is outside NeuroSciFi's folders"


def size_of(path, exclude=()) -> int:
    """Bytes under `path` (a link counts as itself, never what it leads to), without the paths in `exclude`."""
    path = Path(path)
    exclude = {Path(p) for p in exclude}
    try:
        info = os.lstat(path)
    except OSError:
        return 0
    if path in exclude:
        return 0
    if not stat.S_ISDIR(info.st_mode):
        return info.st_blocks * 512 if hasattr(info, "st_blocks") else info.st_size
    total = info.st_blocks * 512 if hasattr(info, "st_blocks") else 0
    for top, dirs, files in os.walk(path, followlinks=False):
        here = Path(top)
        dirs[:] = [d for d in dirs if here / d not in exclude]
        for name in [*dirs, *files]:
            if here / name in exclude:
                continue
            try:
                one = os.lstat(here / name)
            except OSError:
                continue
            total += one.st_blocks * 512 if hasattr(one, "st_blocks") else one.st_size
    return total


def _remove(path: Path, keep=()) -> None:
    """Remove `path` without following a link: a link or a file is unlinked, a folder removed with what it holds. A
    path in `keep` (or a folder holding one) stays: what is beside it goes, and its folder with it once empty."""
    keep = [Path(p) for p in keep]
    if path in keep:
        return
    info = os.lstat(path)
    if not stat.S_ISDIR(info.st_mode):
        os.unlink(path)
        return
    holding = [k for k in keep if k == path or path in k.parents]
    if not holding:
        shutil.rmtree(path)
        return
    if path in holding:
        return
    for child in os.listdir(path):
        _remove(path / child, keep)
    try:
        os.rmdir(path)
    except OSError:
        pass                   # it still holds what is kept


# ---- the plan --------------------------------------------------------------------------------------------------------

@dataclass
class Item:
    key: str
    kind: str                  # unit | launchd | process | service | container | image | volume | path | emptydir | final
    what: str
    target: str                # a path, a container or image name, process ids
    level: str                 # APP, EVERYTHING, KEPT or ADMIN
    bytes: int = 0
    note: str = ""
    status: str = "planned"    # planned | removed | kept | failed
    keep: tuple = ()           # paths inside `target` that stay
    service: str = ""          # a container's: the stack service (or the practice phone) it belongs to


def _glob(template: str, roots: dict) -> list[Path]:
    path = Path(template.format(**roots))
    if "*" not in path.name:
        return [path] if os.path.lexists(path) else []
    try:
        names = os.listdir(path.parent)
    except OSError:
        return []
    return [path.parent / n for n in sorted(names) if fnmatch.fnmatchcase(n, path.name)]


def _host():
    from .stack import services
    return services.Host()


def _docker_items(host, notes) -> tuple[list[Item], dict]:
    """The containers, images and volumes NeuroSciFi names that exist, and {container: service} for the stop step."""
    from .stack import services
    found = host.docker()
    if found["code"] == "no_docker":
        return [], {}
    if found["code"] != "ok":
        notes.append(f"{found['detail']}: if the standard install was set up, its containers and images are still "
                     "there (start Docker, then run the removal again)")
        return [], {}
    owner = {}
    for name in (*services.NAMES, *services.ON_DEMAND):
        try:
            boxes = services._containers(name, host)
        except Exception:          # settings that cannot be read: the names of the table are still looked at
            boxes = list(dict.fromkeys(svc.container for svc in services._parts(name)))
        for box in boxes:
            owner.setdefault(box, name)
    for box in OTHER_CONTAINERS:
        owner.setdefault(box, "memory")
    for box in services.ON_DEMAND_DEVICES["phone"].containers:
        owner.setdefault(box, "phone")
    names = list(owner)
    existing = host.containers(names)
    items = [Item(f"container:{box}", "container", f"the container of {_label(owner[box])}", box, APP,
                  service=owner[box]) for box in names if box in existing]
    users, bases = {}, {}           # {ref: the services that run it}, {ref: the image it is built on}
    named = {}                      # {ref: the line of your settings that names it instead of NeuroSciFi's default}
    for name in services.STACK:
        try:
            found = services.images(name, host)
        except Exception:
            continue
        for key, _, _ in services.IMAGE_SETTINGS.get(name, ()):
            try:
                said = host.setting(services._env_files(name, host), key)
            except Exception:
                continue
            if said.get("value") and said.get("where") and str(host.repo / "deploy") not in said["where"]:
                named.setdefault(said["value"], said["where"])
        base = next((image["ref"] for image in found if image.get("base")), None)
        for image in found:
            users.setdefault(image["ref"], [])
            if not image.get("base"):
                users[image["ref"]].append(_label(name))
                if base and base != image["ref"]:
                    bases[image["ref"]] = base
    env = services._phone_env(host)
    for key in ("NSF_MOBILE_ORGANS_IMAGE", "NSF_MOBILE_DEVICE_IMAGE"):
        if env.get(key):
            users.setdefault(env[key], []).append(_label("phone"))
    # the images built on another first (voice), then the one they are built on
    refs = sorted(users, key=lambda ref: ref in bases.values())
    ours, sizes = set(names), {}
    for ref in refs:
        if host.has_image(ref):
            number = (host.run(["docker", "image", "inspect", "--format", "{{.Size}}", ref], 30).stdout or "").strip()
            sizes[ref] = int(number) if number.isdigit() else 0
    for ref in refs:
        if ref not in sizes:
            continue
        used = host.run(["docker", "ps", "-a", "--filter", f"ancestor={ref}", "--format", "{{.Names}}"], 30)
        others = sorted({n.strip() for n in (used.stdout or "").splitlines() if n.strip()} - ours)
        size = sizes[ref]
        if ref in bases and bases[ref] in sizes:      # what it adds on top of the image it is built on
            size = max(0, size - sizes[bases[ref]])
        labels = list(dict.fromkeys(users[ref])) or ["voice"]
        what = "the container image of " + (", ".join(labels[:-1]) + " and " + labels[-1] if len(labels) > 1
                                            else labels[0])
        item = Item(f"image:{ref}", "image", what, ref, KEPT if others else APP, size)
        if ref in named:
            item.note = f"named in your settings ({named[ref]}), not NeuroSciFi's own choice"
        if others:
            item.note = f"kept: used by your container {', '.join(others)}" if len(others) == 1 else \
                f"kept: used by your containers {', '.join(others)}"
        items.append(item)
    for volume in VOLUMES:
        if host.run(["docker", "volume", "inspect", volume], 30).returncode == 0:
            items.append(Item(f"volume:{volume}", "volume", "a Docker volume of NeuroSciFi", volume, APP))
    return items, owner


def _label(name) -> str:
    from .stack import services
    if name == "phone":
        return services.ON_DEMAND_DEVICES["phone"].label
    return services.STACK[name].label


def find_processes(venv: Path) -> list[dict]:
    """[{"pid", "argv", "start"}]: this account's processes run by `venv`'s Python (its argv[0]), never this one or
    the ones that started it. "start": an `nsf start`, which stops its own services."""
    prefix = str(venv / "bin") + "/"
    me, skip, out = os.getuid(), _ancestors(), []
    for pid, uid, argv in _processes():
        if uid != me or pid in skip or not argv or not argv[0].startswith(prefix):
            continue
        rest = argv[1:]
        command = next((rest[i + 1] for i, a in enumerate(rest[:-1]) if a == "neuroscifi.cli"
                        or a.endswith("/nsf")), None)
        out.append({"pid": pid, "argv": argv, "start": command == "start"})
    return out


def _processes():
    if Path("/proc/self/cmdline").exists():
        for entry in os.listdir("/proc"):
            if not entry.isdigit():
                continue
            try:
                uid = os.stat(f"/proc/{entry}").st_uid
                with open(f"/proc/{entry}/cmdline", "rb") as fh:
                    argv = [a.decode(errors="replace") for a in fh.read().split(b"\0") if a]
            except OSError:
                continue
            yield int(entry), uid, argv
        return
    done = subprocess.run(["ps", "-axww", "-o", "pid=,uid=,command="], capture_output=True, text=True, timeout=30)
    for line in done.stdout.splitlines():
        parts = line.split(None, 2)
        if len(parts) == 3 and parts[0].isdigit() and parts[1].isdigit():
            yield int(parts[0]), int(parts[1]), parts[2].split()


def _parent(pid) -> int:
    try:
        with open(f"/proc/{pid}/stat", "rb") as fh:
            return int(fh.read().rsplit(b")", 1)[1].split()[1])
    except (OSError, IndexError, ValueError):
        pass
    try:
        done = subprocess.run(["ps", "-o", "ppid=", "-p", str(pid)], capture_output=True, text=True, timeout=10)
        return int(done.stdout.strip() or 0)
    except (OSError, ValueError, subprocess.SubprocessError):
        return 0


def _ancestors() -> set:
    out, pid = set(), os.getpid()
    while pid > 1 and pid not in out:
        out.add(pid)
        pid = _parent(pid)
    return out


def _system_items(level) -> list[Item]:
    """The hardened system install (deploy/install.sh), never changed here: one item with the administrator's steps."""
    root = Path(os.environ.get("NSF_UNINSTALL_SYSROOT") or "/")
    units = _glob(str(root / SYSTEM_UNITS / "neuroscifi-*"), {})
    paths = [root / p for p in SYSTEM_PATHS if os.path.lexists(root / p)]
    data = root / SYSTEM_DATA
    try:
        account = any(line.startswith(SYSTEM_USER + ":")
                      for line in (root / "etc" / "passwd").read_text(encoding="utf-8", errors="replace").splitlines())
    except OSError:
        account = False
    members = []          # accounts deploy/install.sh --idle-access added to the service account's group (gpasswd -a)
    try:
        for line in (root / "etc" / "group").read_text(encoding="utf-8", errors="replace").splitlines():
            fields = line.split(":")
            if len(fields) == 4 and fields[0] == SYSTEM_USER:
                members = [m for m in fields[3].split(",") if re.fullmatch(r"[A-Za-z0-9._-]+", m)]
    except OSError:
        pass
    if not units and not paths and not os.path.lexists(data) and not account:
        return []
    steps = []
    names = [u.name for u in units if u.suffix in (".service", ".timer", ".path")]
    if names:
        steps.append("sudo systemctl disable --now " + " ".join(names))
    if units:
        steps.append("sudo rm -rf " + " ".join(shlex.quote(str(u)) for u in units))
        steps.append("sudo systemctl daemon-reload")
    if paths:
        steps.append("sudo rm -rf " + " ".join(shlex.quote(str(p)) for p in paths))
    steps += [f"sudo gpasswd -d {m} {SYSTEM_USER}" for m in members]
    out = []
    if level == EVERYTHING:
        if os.path.lexists(data):
            steps.append(f"sudo rm -rf {shlex.quote(str(data))}")
        if account:
            steps.append(f"sudo userdel {SYSTEM_USER}")
    elif os.path.lexists(data) or account:
        out.append(Item("system-data", "admin", words("the system install's individual ({agent's} memory there)"),
                        str(data), KEPT, note="kept: the removal of everything lists the administrator's steps"))
    if steps:
        out.insert(0, Item("system", "admin", "the hardened system install (deploy/install.sh)", "\n".join(steps),
                           ADMIN, note="needs an administrator: nothing here uses sudo. Installed with a --prefix or "
                           "--unit-dir of its own, those folders are not found here: remove them too"))
    return out


def kept_paths(w: Where, level, extra=()) -> list[Path]:
    """What a removal at `level` keeps, wherever it lies: no item that holds one of them is removed whole. Always the
    removal's log and `extra` (what is kept at both levels); at level APP also the individual with the files beside it
    (its name's stem: Pocket's pairings, its write-ahead log) and the data, settings and state folders."""
    out = [w.log_path(level), *map(Path, extra)]
    if w.db and (level == APP or not _inside(w.db, w.data / "neuroscifi")):
        out.append(w.db)
        try:
            out += [w.db.parent / n for n in sorted(os.listdir(w.db.parent))
                    if n.startswith(w.db.stem) and n != w.db.name]
        except OSError:
            pass
    if level == APP:
        out += [w.data / "neuroscifi", w.config / "neuroscifi", w.state / "neuroscifi",
                w.home / ".local" / "share" / "neuroscifi", w.home / ".local" / "state" / "neuroscifi"]
    return list(dict.fromkeys(out))


DATABASE_NAMES = ("*.sqlite", "*.sqlite3", "*.sqlite-wal", "*.sqlite-shm", "*.db")


def _databases(folder: Path, going=()) -> list[Path]:
    """SQLite files inside `folder` (never inside its .venv or .git, never through a link): an individual no setup
    record names any more (a later setup chose another place) is still someone's memory. NeuroSciFi's sources hold
    none. One inside a folder of `going` (removed at this level in any case) does not count."""
    found = []
    for top, dirs, files in os.walk(folder, followlinks=False):
        if Path(top) == folder:
            dirs[:] = [d for d in dirs if d not in (".venv", ".git")]
        found += [Path(top) / n for n in files if any(fnmatch.fnmatchcase(n, g) for g in DATABASE_NAMES)
                  and not any(_inside(Path(top) / n, g) for g in going)]
        if found:
            break
    return found


def _uv_python(w: Where) -> list[Path]:
    """The folder under uv's Pythons that the app's environment runs (pyvenv.cfg's `home =`), and the folder it leads
    to when it is uv's link for the minor version; [] when the environment names none there."""
    root = Path(UV_PYTHONS.format(**w.roots()))
    try:
        text = (w.app / ".venv" / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    home = next((line.split("=", 1)[1].strip() for line in text.splitlines()
                 if line.split("=", 1)[0].strip() == "home" and "=" in line), "")
    if not home.startswith(str(root) + "/") or ".." in Path(home).parts:
        return []
    parts = Path(home).relative_to(root).parts
    if not parts:
        return []
    first = root / parts[0]
    out = [first] if os.path.lexists(first) else []
    if os.path.islink(first):
        target = Path(os.path.normpath(root / os.readlink(first)))
        if target.parent == root and target.is_dir() and not target.is_symlink():
            out.append(target)
    return out


def plan(w: Where, level, host=None, notes=None) -> list[Item]:
    """Every item, in the order it is removed, with its level: APP (removed at both levels), EVERYTHING (only with
    --everything), KEPT or ADMIN. Sizes are measured now."""
    notes = [] if notes is None else notes
    items: list[Item] = []
    roots = w.roots()
    system = _system_items(level)
    for entry in entries(w):
        if entry.get("kind") in ("unit", "launchd"):
            for path in _glob(entry["path"], roots):
                items.append(Item(f"{entry['key']}:{path.name}", entry["kind"], entry["what"], str(path),
                                  entry["level"], size_of(path), note=entry.get("note", "")))
    processes = find_processes(w.app / ".venv") if w.is_app else []
    if processes:
        starts = [p for p in processes if p["start"]]
        what = "nsf start (its research worker, console and Pocket)" if starts else "nsf"
        if len(processes) > len(starts) and starts:
            what += " and other nsf processes"
        items.append(Item("processes", "process", what, " ".join(str(p["pid"]) for p in processes), APP))
    host = host or _host()
    docker, owner = _docker_items(host, notes)
    services = sorted({owner[i.target] for i in docker if i.kind == "container"}, key=list(owner.values()).index)
    if system:       # the hardened system install runs the same services: a removal for this account never stops them
        for item in docker:
            item.level, item.note = KEPT, "kept: used by the hardened system install"
    elif services:
        items.append(Item("services", "service", "the stack services that run", " ".join(services), APP))
    items += docker
    from .stack import services as stack, weights
    models = w.data / "neuroscifi" / "models"
    for folder in weights.catalog():
        try:
            base = stack.weights_dir(folder, host)
        except Exception:
            continue
        if not _inside(base, models) and os.path.lexists(base):
            items.append(Item(f"weights:{folder}", "path", f"the weights of {folder}, in a folder your settings name",
                              str(base), KEPT, size_of(base), note="kept: outside NeuroSciFi's folders"))
    individual_outside = w.db and not _inside(w.db, w.data / "neuroscifi")
    protected = kept_paths(w, level, [i.target for i in items if i.key.startswith("weights:")]
                           + ([str(w.db)] if individual_outside else []))
    for entry in entries(w):
        if entry.get("kind") in ("unit", "launchd") or (entry.get("when") and not getattr(w, entry["when"])):
            continue
        removed_here = entry["level"] == APP or level == EVERYTHING
        for path in _glob(entry["path"], roots):
            real = _real(path.parent) / path.name      # as the kept paths are: a linked folder above it resolved
            keep = [path / p.relative_to(real) for p in (protected if removed_here else [w.log_path(level)])
                    if _inside(p, real)]
            if w.is_app and _inside(w.app, path):
                keep.append(w.app)          # removed last and apart (it holds the running program), or yours: kept
            exclude = [Path(i.target) for i in items if i.kind in ("path", "final") and i.level == APP
                       and _inside(Path(i.target), path)] + keep
            item = Item(entry["key"], "path", entry["what"], str(path), entry["level"], size_of(path, exclude),
                        note=entry.get("note", ""), keep=tuple(str(k) for k in keep))
            if removed_here and entry["level"] != KEPT and real in protected:
                item.level, item.note = KEPT, "kept: it is what stays (your individual, its files or the removal's log)"
            if entry["key"] == "data" and w.db and _inside(w.db, path):
                item.note = f"your individual: {_short(w.db)}"
            items.append(item)
    items += _empty_parents(w, items)
    if individual_outside:
        items.append(Item("individual", "path", words("{agent's} memory, the individual"), str(w.db), KEPT,
                          size_of(w.db), note="kept at both levels: it is outside NeuroSciFi's folders (to remove "
                          f"it: delete {w.db} and the files beside it whose names start with {w.db.stem}.)"))
    # last, apart: the app (it holds the running program) and uv's Python, which runs it. An app folder that holds
    # something kept (the individual, the settings or the state folder: --dir ~/.local/share/neuroscifi, or a db
    # typed inside it) is never removed whole: only the environment the installer made goes.
    going = [w.data / "neuroscifi", w.config / "neuroscifi", w.state / "neuroscifi"] if level == EVERYTHING else []
    holds = ([p for p in protected if _inside(p, w.app)] or _databases(w.app, going)
             or ([w.record_unread] if w.record_unread else [])) if w.is_app else []
    shown = [p for p in holds if not (w.db and p != w.db and p.parent == w.db.parent and p.name.startswith(w.db.stem))]
    venv = w.app / ".venv"
    if w.is_app and w.app_made and not holds:
        items.append(Item("app", "final", "the app folder, with its Python environment", str(w.app), APP,
                          size_of(w.app)))
    elif w.is_app:
        if (w.venv_made or w.app_made) and not any(_inside(p, venv) for p in holds):
            items.append(Item("venv", "final", "the app's Python environment", str(venv), APP, size_of(venv)))
        why = "kept: the installer did not make it" if not w.app_made else \
            (f"kept: the setup record {_short(w.record_unread)} cannot be read (it must be yours, readable JSON, "
             "writable by you alone: chmod 600), so where the individual is is not known; only its Python "
             "environment is removed") if holds == [w.record_unread] else \
            "kept: it holds what stays (" + ", ".join(_short(p) for p in shown[:3]) + \
            (", …" if len(shown) > 3 else "") + "); only its Python environment is removed"
        items.append(Item("app", "path", "the app folder" if w.app_made else "your own NeuroSciFi folder",
                          str(w.app), KEPT, 0, note=why))
    if w.uv_ours:
        pythons = _uv_python(w)
        for path in pythons:
            if not any(_inside(p, path) for p in protected):
                items.append(Item("uv-python", "final", "the Python 3.12 uv downloaded for NeuroSciFi", str(path),
                                  APP, size_of(path), note="other uv environments of yours made with Python 3.12 "
                                  "may use it too: they would need `uv python install 3.12` again"))
        for template, what, note in UV_KEPT:
            path = Path(template.format(**roots))
            if os.path.lexists(path):
                items.append(Item(f"uv-kept:{path.name}", "path", what, str(path), KEPT,
                                  size_of(path, pythons), note="kept: " + note.format(path=_short(path))))
    for item in items:          # uv's Python and the uv command are removed last too
        if item.key in ("uv", "uvx"):
            item.kind = "final"
    items += system
    return items


def _empty_parents(w: Where, items) -> list[Item]:
    """The folders that only held what the providers installed (a venvs folder, a Library cache folder): each goes
    once empty, never before. Never a folder that holds what is kept (the data, settings and state folders)."""
    stop = {w.home, w.data / "neuroscifi", w.config / "neuroscifi", w.state / "neuroscifi", w.cache / "neuroscifi",
            w.home / ".local" / "share" / "neuroscifi", w.home / ".local" / "state" / "neuroscifi",
            w.config / "systemd" / "user", w.home / "Library" / "LaunchAgents"}
    out: dict[Path, Item] = {}
    for item in items:
        if not item.key.startswith("install:") or item.kind not in ("path", "launchd") or item.level != APP:
            continue
        parent = Path(item.target).parent
        while parent not in stop and refused(parent, w) is None and not os.path.islink(parent) \
                and os.path.isdir(parent):
            out.setdefault(parent, Item(f"emptydir:{parent}", "emptydir", "a folder that held only what was removed",
                                        str(parent), APP, note="removed only if it ends up empty"))
            parent = parent.parent
    return list(out.values())


def chosen(items, level) -> list[Item]:
    """The items removed at `level`."""
    wanted = (APP,) if level == APP else (APP, EVERYTHING)
    return [i for i in items if i.level in wanted]


# ---- the removal -----------------------------------------------------------------------------------------------------

def _gone(pid) -> bool:
    try:
        with open(f"/proc/{pid}/stat", "rb") as fh:
            return fh.read().rsplit(b")", 1)[1].split()[0] in (b"Z", b"X")
    except OSError:
        pass
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return True
    except PermissionError:
        return False
    return False


def _wait_gone(pids, seconds) -> list[int]:
    deadline = time.monotonic() + seconds
    left = [p for p in pids if not _gone(p)]
    while left and time.monotonic() < deadline:
        time.sleep(0.2)
        left = [p for p in left if not _gone(p)]
    return left


def _signal(pids, sig) -> None:
    for pid in pids:
        try:
            os.kill(pid, sig)
        except (ProcessLookupError, PermissionError):
            pass


def stop_processes(w: Where) -> str | None:
    """`nsf start` first (it stops its research worker, console and Pocket in order, as on Ctrl-C), then the rest;
    a process still there after its grace is killed. None, or why one is left."""
    found = find_processes(w.app / ".venv")
    starts = [p["pid"] for p in found if p["start"]]
    _signal(starts, signal.SIGTERM)
    _wait_gone(starts, STOP_GRACE)
    rest = [p["pid"] for p in find_processes(w.app / ".venv")]
    _signal(rest, signal.SIGTERM)
    left = _wait_gone(rest, 5.0)
    still = {p["pid"] for p in find_processes(w.app / ".venv")}      # a process id reused since is left alone
    _signal([pid for pid in left if pid in still], signal.SIGKILL)
    left = _wait_gone(left, 5.0)
    return f"process {', '.join(map(str, left))} did not stop" if left else None


def _tail(done) -> str:
    text = " ".join(((done.stderr or "") + " " + (done.stdout or "")).split())
    return text[-300:] or f"exit {done.returncode}"


def _mac_model_strays(host) -> None:
    """Once the local model's launchd agent is stopped (a Mac's: only there is launchctl): kill what still runs under
    vllm-metal's sandbox (a vLLM that outlived its launcher or left its process group: model_metal.kill_strays)."""
    from .machine.darwin import model_metal
    from .machine.darwin.providers import FromData
    data = FromData(choice=dict)
    for provider in data.for_service("model"):
        if provider.id == "vllm-metal":
            model_metal.kill_strays(Path.home(), data.runner(provider, home=Path.home()), run=host.run)


def _act(item, host, w, stopped, services) -> str | None:
    """Remove one item; None when done, else why not."""
    if item.kind in ("path", "final", "unit", "launchd", "emptydir"):
        why = refused(item.target, w)
        if why:
            return f"refused: {why}"
    if item.kind == "unit":
        if host.which("systemctl"):
            host.run(["systemctl", "--user", "disable", "--now", Path(item.target).name], COMMAND_TIMEOUT)
        _remove(Path(item.target))
        if host.which("systemctl"):
            host.run(["systemctl", "--user", "daemon-reload"], COMMAND_TIMEOUT)
        return None
    if item.kind == "launchd":
        if host.which("launchctl"):
            label = Path(item.target).name.removesuffix(".plist")
            host.run(["launchctl", "bootout", f"gui/{os.getuid()}/{label}"], COMMAND_TIMEOUT)
            if label == "neuroscifi.model":
                _mac_model_strays(host)
        _remove(Path(item.target))
        return None
    if item.kind == "emptydir":
        path = Path(item.target)
        if os.path.islink(path):
            return "kept: it is a link"
        if not os.path.isdir(path):
            return None
        try:
            os.rmdir(path)
        except OSError:
            return "kept: it holds other files"
        return None
    if item.kind == "process":
        return stop_processes(w)
    if item.kind == "service":
        problems = []
        for name in item.target.split():
            done = services.phone_stop(host) if name == "phone" else services.stop(name, host)
            stopped[name] = done
            if done["status"] == "needs attention":
                problems.append(f"{_label(name)}: {done['detail']}")
        return "; ".join(problems) or None
    if item.kind == "container":
        problem = (stopped.get(item.service) or {}).get("detail") \
            if (stopped.get(item.service) or {}).get("status") == "needs attention" else None
        if problem:
            return f"not removed: its service could not be stopped ({problem})"
        now = host.containers([item.target])
        if item.target not in now:
            return None
        if item.target == "neuroscifi-searxng":
            look = host.run(["docker", "inspect", "--type", "container", "--format",
                             "{{index .Config.Labels \"neuroscifi.component\"}}", item.target], 30)
            if (look.stdout or "").strip() != "searxng":
                return "kept: a container of that name that NeuroSciFi did not start (no neuroscifi.component label)"
        if (now[item.target] or {}).get("status") in ("running", "restarting", "paused"):
            host.run(["docker", "stop", "-t", "30", item.target], COMMAND_TIMEOUT)
        done = host.run(["docker", "rm", item.target], COMMAND_TIMEOUT)
        return None if done.returncode == 0 or item.target not in host.containers([item.target]) else _tail(done)
    if item.kind == "image":
        if not host.has_image(item.target):
            return None
        done = host.run(["docker", "image", "rm", "--", item.target], COMMAND_TIMEOUT)
        return None if done.returncode == 0 else _tail(done)
    if item.kind == "volume":
        done = host.run(["docker", "volume", "rm", "--", item.target], COMMAND_TIMEOUT)
        return None if done.returncode == 0 else _tail(done)
    if item.kind in ("path", "final"):
        path = Path(item.target)
        if not os.path.lexists(path):
            return None
        if item.key.split(":")[2:3] == ["vm"]:      # the search engine's machine: stopped and deleted by colima first
            delete_vm(path)
        if item.kind == "final":   # the program runs from here: removed by rm, with nothing left to import
            done = subprocess.run(["rm", "-rf", "--", str(path)], capture_output=True, text=True,
                                  timeout=COMMAND_TIMEOUT, cwd="/")
            return None if not os.path.lexists(path) else _tail(done)
        _remove(path, item.keep)
        return None
    return f"no way to remove a {item.kind}"


VM_DELETE_TIMEOUT = 300.0


def delete_vm(folder: Path) -> str | None:
    """`colima delete --force --data` of every profile in NeuroSciFi's own Colima folder (`folder`, its COLIMA_HOME),
    with NeuroSciFi's own colima (runtimes/search/bin beside it) and only its own folders in the environment, so a
    Colima, Lima or Docker of the person's own is never touched. None when done or nothing to do, else why not (the
    folder is removed after it either way: the machine's files go with it)."""
    colima = folder.parent / "runtimes" / "search" / "bin" / "colima"
    if not folder.is_dir() or folder.is_symlink():
        return None
    profiles = sorted(p.name for p in folder.iterdir() if not p.name.startswith("_") and p.is_dir()
                      and not p.is_symlink() and (p / "colima.yaml").is_file())
    if not profiles:
        return None
    if not colima.is_file():
        return f"{colima} is not there, so the machine was not stopped first; its folder is removed"
    from .machine.darwin.container_runtime import vm_env
    env = vm_env(folder, colima.parent, account_home())
    problems = []
    for profile in profiles:
        try:
            done = subprocess.run([str(colima), "delete", "--profile", profile, "--force", "--data"], env=env, cwd="/",
                                  capture_output=True, text=True, timeout=VM_DELETE_TIMEOUT, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError) as error:
            problems.append(f"colima delete {profile}: {type(error).__name__}")
            continue
        if done.returncode != 0:
            problems.append(f"colima delete {profile}: {_tail(done)}")
    return "; ".join(problems) or None


def _short(path) -> str:
    text, home = str(path), str(_real(account_home()))
    return "~" + text[len(home):] if home not in ("", "/") and (text == home or text.startswith(home + "/")) else text


def _size(n) -> str:
    if n >= 1e9:
        return f"{n / 1e9:.1f} GB"
    if n >= 1e6:
        return f"{n / 1e6:.0f} MB"
    if n >= 1e3:
        return f"{n / 1e3:.0f} KB"
    return f"{n} bytes" if n else ""


def _log(path: Path, lines) -> str | None:
    """Append `lines` to the removal log (0600, never through a link); its path, or None when it cannot be written."""
    try:
        path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        return str(path)
    except OSError:
        return None


def execute(w: Where, items, level, host=None) -> list[Item]:
    """Remove the items of `level` in order, the app and uv's pieces last: everything this needs is imported first,
    as the program runs from them."""
    from .stack import services
    host = host or _host()
    stopped = {}
    os.chdir("/")              # the app folder may be the current one: it is removed
    for item in sorted(chosen(items, level), key=lambda i: i.kind == "final"):
        try:
            why = _act(item, host, w, stopped, services)
        except OSError as error:
            why = f"{type(error).__name__}: {error}"
        if why is None:
            item.status = "removed"
        elif why.startswith("kept:"):
            item.status, item.note = "kept", why
        else:
            item.status, item.note = "failed", why
    for item in chosen(items, level):   # a folder that held the app, removed last: gone too once it is empty
        if item.keep and item.status == "removed" and os.path.isdir(item.target) \
                and not os.path.islink(item.target) and not os.listdir(item.target):
            os.rmdir(item.target)
        if item.key == "uv-receipt" and item.status == "removed":     # the folder uv's installer made for it, if empty
            with contextlib.suppress(OSError):
                os.rmdir(os.path.dirname(item.target))
    for item in items:
        if item.status == "planned":
            item.status = "kept" if item.level in (KEPT, EVERYTHING) else item.status
    return items


# ---- what is said ----------------------------------------------------------------------------------------------------

def _row(item) -> str:
    target = item.target if item.kind in ("container", "image", "volume", "process", "service") \
        else _short(item.target)
    if item.kind == "process":
        target = f"process {target}"
    size = _size(item.bytes)
    return f"  {item.what}: {target}" + (f"  ({size})" if size else "")


LEVEL_WORDS = {APP: words("Remove NeuroSciFi, keep {agent's} memory"),
               EVERYTHING: words("Remove everything, including {agent's} memory, settings and keys")}


def show_plan(items, level=None) -> None:
    app = chosen(items, APP)
    extra = [i for i in items if i.level == EVERYTHING]
    kept = [i for i in items if i.level == KEPT]
    admin = [i for i in items if i.level == ADMIN]
    if app:
        print("NeuroSciFi on your machine:")
        for item in app:
            print(_row(item) + (f"\n    {item.note}" if item.note else ""))
    if extra:
        print(words("\n{Agent's} memory, settings and keys:") if level == EVERYTHING else
              words("\n{Agent's} memory, settings and keys (kept unless you remove everything):"))
        for item in extra:
            print(_row(item) + (f"\n    {item.note}" if item.note else ""))
    if kept:
        print("\nKept in any case:")
        for item in kept:
            print(_row(item) + (f"\n    {item.note}" if item.note else ""))
    for item in admin:
        print(f"\n{item.what[0].upper() + item.what[1:]} needs an administrator (nothing here uses sudo). "
              "To remove it, run:")
        for line in item.target.splitlines():
            print(f"  {line}")
        print("  (Installed with a --prefix or --unit-dir of its own, those folders are not found here: remove them "
              "too.)")


def _freed(items) -> int:
    return sum(i.bytes for i in items if i.status == "removed")


def show_end(items, level, log) -> None:
    removed = [i for i in items if i.status == "removed"]
    failed = [i for i in items if i.status == "failed"]
    kept = [i for i in items if i.status == "kept"]
    if removed:
        print("\nRemoved:")
        for item in removed:
            print(_row(item))
        print(f"Space freed: about {_size(_freed(items)) or '0 bytes'}.")
    if failed:
        print("\nNot removed:")
        for item in failed:
            print(_row(item) + f"\n    {item.note}")
    if kept:
        print("\nKept, where they are:")
        for item in kept:
            print(_row(item) + (f"\n    {item.note}" if item.note and not item.note.startswith("your ") else ""))
    for item in [i for i in items if i.level == ADMIN]:
        print(f"\n{item.what[0].upper() + item.what[1:]} is still there: an administrator removes it with")
        for line in item.target.splitlines():
            print(f"  {line}")
    if level == APP:
        print(words("\nReinstalling later finds the kept memory of {agent} in place: open the installer you "
                    "downloaded again, or run:"))
        print(f"  {PAGE_COMMAND}")
        if kept:
            print("To remove the kept memory, settings and keys too:")
            print(f"  {PAGE_COMMAND} -s -- --uninstall --everything")
    elif any(i.status == "kept" and (i.key == "individual" or (i.key == "app" and "only its Python" in i.note))
             for i in items):
        print(words("\n{Agent's} memory may still be in what is kept above; nothing else of the memory was kept."))
    else:
        print(words("\nNothing of {agent's} memory was kept: a new install starts afresh."))
    print("\nOn your phone: Pocket cannot reach your machine any more, and a phone cannot be reached from the computer."
          " Remove Pocket from the phone's home screen yourself (touch and hold its icon, then remove it)"
          + (", and, if you installed NeuroSciFi's certificate there, remove that certificate in the phone's "
             "settings." if level == EVERYTHING else "."))
    if log:
        print(f"Log: {_short(log)}")


# ---- the command -----------------------------------------------------------------------------------------------------

def _tty() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def _choose(items) -> str | None:
    """The level the person picks (APP, EVERYTHING) or None for Cancel."""
    app = _size(sum(i.bytes for i in chosen(items, APP)))
    every = _size(sum(i.bytes for i in chosen(items, EVERYTHING)))
    print("\nWhat should go?")
    print(f"  1) {LEVEL_WORDS[APP]}" + (f" (frees about {app})" if app else ""))
    print(f"  2) {LEVEL_WORDS[EVERYTHING]}" + (f" (frees about {every})" if every else ""))
    print("  3) Cancel")
    answer = ASK.line("Choose [1/2/3]: ").strip().lower()
    return {"1": APP, "2": EVERYTHING}.get(answer)


def _confirm_everything() -> bool:
    answer = ASK.line(words("This removes {agent's} memory for good. Type ") + WORD + " to confirm: ").strip()
    return answer.lower() == WORD


def run(a, host=None) -> tuple[dict, int]:
    w = where(a.dir)
    level = EVERYTHING if a.everything else APP
    notes: list[str] = []
    items = plan(w, level, host, notes)
    report = {"level": level, "dry_run": bool(a.dry_run), "app": str(w.app), "notes": notes, "log": None}
    asking = not a.yes and not a.dry_run and not a.json
    menu = asking and not a.everything          # the menu offers both levels
    left = chosen(items, EVERYTHING if menu else level)
    if not a.json:
        print("NeuroSciFi removal")
        if a.dry_run:
            print("Dry run: every item is shown, nothing is changed.\n")
        if not left:
            print("Nothing of NeuroSciFi is left to remove on your machine.")
        show_plan(items, None if menu else level)
        for note in notes:
            print(f"\nNote: {note}.")
    if not left:
        if not a.json and chosen(items, EVERYTHING):
            print("\nTo remove the kept memory, settings and keys too:\n"
                  f"  {PAGE_COMMAND} -s -- --uninstall --everything")
        report.update(items=[asdict(i) for i in items], freed_bytes=0)
        return report, 0
    if asking:
        if not _tty():
            print("\nNothing was changed: there is no terminal to ask in. Run it again with --yes (or "
                  "--everything --yes to remove everything).")
            return report, 2
        if not a.everything:
            level = _choose(items)
            if level is None:
                print("Cancelled. Nothing was changed.")
                return {**report, "level": None}, 0
        else:
            print(f"\n{LEVEL_WORDS[EVERYTHING]}.")
        if level == EVERYTHING and not _confirm_everything():
            print("Not confirmed. Nothing was changed.")
            return {**report, "level": None}, 0
        if level != (EVERYTHING if a.everything else APP):
            items = plan(w, level, host, [])    # the log's place and the administrator's steps follow the level
    report["level"] = level
    if a.dry_run:
        report.update(items=[asdict(i) for i in items], freed_bytes=0, would_free_bytes=sum(
            i.bytes for i in chosen(items, level)))
        if not a.json:
            print(f"\nDry run: \u201c{LEVEL_WORDS[level]}\u201d would free about "
                  f"{_size(report['would_free_bytes']) or '0 bytes'}. Nothing was changed.")
        return report, 0
    if not a.json:
        print(f"\n{LEVEL_WORDS[level]}: removing\u2026", flush=True)
    started = time.strftime("%Y-%m-%d %H:%M:%S")
    try:
        execute(w, items, level, host)
    except KeyboardInterrupt:
        _log(w.log_path(level), [f"==== {started} nsf uninstall ({level}): stopped with Ctrl-C"] +
             [f"{i.status} {i.kind} {i.target}" for i in items if i.status != "planned"])
        print("\nStopped (Ctrl-C). What was removed is gone; run the removal again to finish.", file=sys.stderr)
        return report, 130
    log = _log(w.log_path(level), [f"==== {started} nsf uninstall ({level})"] +
               [f"{i.status} {i.kind} {i.target}" + (f" ({i.bytes} bytes)" if i.bytes else "")
                + (f": {i.note}" if i.note and i.status != "removed" else "") for i in items])
    failed = [i for i in items if i.status == "failed"]
    report.update(items=[asdict(i) for i in items], freed_bytes=_freed(items), log=log)
    if not a.json:
        show_end(items, level, log)
    return report, 2 if failed else 0


def _main(a):
    if a.json and not (a.yes or a.dry_run):
        print("nsf uninstall: --json asks nothing, so it needs --yes or --dry-run", file=sys.stderr)
        return 2
    try:
        report, code = run(a)
    except Refused as why:
        print(f"nsf uninstall: {why}. Nothing was changed.", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\nnsf uninstall: stopped (Ctrl-C).", file=sys.stderr)
        return 130
    if a.json:
        print(json.dumps({**report, "exit": code}, indent=2, sort_keys=True, default=str))
    return code
