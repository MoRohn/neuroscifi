"""`nsf setup`: everything NeuroSciFi needs on this computer, set up once, in order; every step can run again.

By default it also sets up and starts the four services NeuroSciFi uses beside it: the search engine, the local
model, memory by meaning and voice; and it installs and sets up the vision model, which it does not start (a step
that needs it starts it, and it stops once idle). In a terminal it asks at most four things: where to keep your
individual (only when nothing names it), whether to go ahead once it has shown what it will do, an optional Brave
Search key, and (only while no place is allowed) an optional folder your Neuro agent may act in.

 1 individual  create it with Sleep on: --db, else the setup record's, else $NSF_DB, else
               ${XDG_DATA_HOME:-~/.local/share}/neuroscifi/individual.sqlite
 2 web         turn on web access and Pocket research. Kept off when you turned it off
 3 pocket_tls  the private CA and a server certificate for this machine's names and every LAN address
 4 ca_export   the CA for phones, as DER (Android) and PEM (iOS), with its SHA-256 fingerprint
 5 search      the search engine (SearXNG): start it, and let research use it
 6 model       the local model (vLLM): start it, then configure it when it answers at --model-url
 7 memory      memory by meaning: start the memory models, then let memory find a fact asked in other words when
               both (or the embedding model alone) pass a real request. A memory setting made by hand is never changed
 8 voice       speech recognition and speech synthesis: start them
 9 vision      the vision model, which finds a control on a screen by its look: its files put in place (checked once
               when they are already in the models folder; moved there from ~/.cache/neuroscifi/nervous/vision, where
               an earlier version put them; else downloaded, 18.8 GB, after your yes), its key file made
               (deploy/vision/run.sh key) and its settings written (nsf llm config --provider vision). It uses the
               local model's container image. It is not started: a step that needs it starts it, and it stops once
               idle (nsf resources). A vision setting you made by hand is never changed
10 brave       store a Brave Search API key: asked in a terminal, or --brave-key-file / --brave-key-stdin (never on
               argv, never printed); --brave-daily-cap sets daily_provider_queries
11 push        create the Pocket push (VAPID) key, only with --push
12 autonomy    turn on research on its own (nsf web autonomy), unless --no-autonomy. Kept off when you turned it off,
               and while web access is off
13 files       let you hand files to your Neuro agent from the console, and record which results you keep
               (nsf config --console-artifact-upload on, --form-learning record; never "apply"), unless --without
               files. A setting you changed by hand is kept as you set it; with the "Made and kept" view off, upload
               stays off. --without files is remembered in the individual too, so it holds without the setup record.
               Hand over only files you trust
14 actions     only in a terminal, and only when the folder question was asked (no grant in force): the one
               folder you typed is allowed for actions up to lasting changes (nsf nervous grant files FOLDER
               --up-to persistent, through the same grant writer); Enter skips and allows nothing. Never a default
               folder; your home folder, a folder holding it and system folders are refused with the reason
15 idle        only with --idle: unload the model servers when they are not used (the suggested timeouts of
               nsf resources idle)

Starting a service never restarts one that runs and answers. What comes from the internet (model weights from
huggingface.co, container images) is fetched only after a yes: the question in a terminal, or --yes. Without it, or
where a service cannot run (no Docker, no NVIDIA GPU, too little memory or disk), that part "needs attention", with
the reason and the command that fixes it; the other steps go on. --core leaves the four services as they are: the
model and memory are configured when they already answer, nothing is started; it leaves the vision model as it is
too. Files of the weights that setup did not download itself are checked against their pinned sha256 once
(remembered under ~/.local/state/neuroscifi).

What you leave out is remembered: a later `nsf setup` keeps the core install, and every part left out with --without
(search, model, memory, voice, vision, autonomy, files) or --no-autonomy, until --with NAME brings one back or --full
brings back everything.

Each step reports "done", "already done", "skipped" or "needs attention" (with --dry-run: "would do"). Exit code 0:
everything included is done; 3: NeuroSciFi is set up and can be started, but a part needs attention; 2: an error.
The run records what it chose in ~/.config/neuroscifi/setup.json (0600), so `nsf start` runs everything with one
command and `nsf add-phone` finds the Pocket bridge; `--json` also lists the exact command of each service, for
running them separately. Every step reuses the function the matching `nsf` command runs, so the rules (file modes,
name constraints, key checks) are the same.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shlex
import sqlite3
import sys
import time

from .agent_words import words
from .instance.errors import InstanceError
from .setup_record import setup_record_path

DEFAULT_MODEL_URL = "http://127.0.0.1:8811/v1"
DEFAULT_PORT = 8765
MODEL_PROBE_SECONDS = 2.0
# On a Mac (beta) the local model is a service added with `nsf setup --with model` (llama.cpp, MS-24b, on a Mac with
# at least 96 GiB): it answers at DEFAULT_MODEL_URL, asked first when this Mac's providers serve it. Else setup uses a
# server the person already runs, on its usual loopback address, when --model-url is not given; nothing is downloaded
# or installed for that one.
MAC_MODEL_SERVERS = (("Ollama", "http://127.0.0.1:11434/v1"), ("LM Studio", "http://127.0.0.1:1234/v1"))
MAC_NO_MODEL = ("no local model server runs on this Mac (Ollama at 127.0.0.1:11434, LM Studio at 127.0.0.1:1234), "
                "so your Neuro agent's answers quote your own sources (extractive) meanwhile; an Ollama or LM Studio "
                "you start later is picked up by running nsf setup again")
BACKGROUND_PRIORITY = 10       # the `priority` of autonomous model calls on a vLLM server (lower is served first)
MEMORY_PROBE_SECONDS = 5.0     # one real request per memory model (its first one after a start is the slowest)
MEMORY_SETUP_KEY = "semantic_setup"     # meta: what this command wrote, so a later run can tell the owner's edits
MODEL_SETUP_KEY = "model_setup"         # meta: the answer model setup picked itself on a Mac (url, model, key file)
MODEL_PROVIDERS = {"llama-cpp": "llama.cpp",     # --model-provider: the local model's providers on a Mac (MS-24b,
                   "vllm-metal": "vLLM with its Metal plugin, beta"}                                       # MS-24a)
MEMORY_START = "bash deploy/memory/run.sh start"
RENEW_DAYS = 30
WITHOUT = ("search", "model", "memory", "voice", "vision", "autonomy", "files")
DOWNLOAD_RATE = 25e6           # bytes per second the plan screen's time assumes (about 200 Mbit/s)


class SetupError(Exception):
    pass


class Ask:
    """The wizard's questions (tests replace them): a line typed, and a secret typed without echo."""

    @staticmethod
    def line(prompt):
        return input(prompt)

    @staticmethod
    def secret(prompt):
        import getpass
        return getpass.getpass(prompt)


ASK = Ask()


def _tty() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def stack_host():
    """The computer the stack services run on (tests give a Host a fake runner)."""
    from . import stack
    return stack.Host()


def _cap(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"expected an integer from 0 to 100000, got {text!r}") from None
    if not 0 <= value <= 100_000:
        raise argparse.ArgumentTypeError(f"expected an integer from 0 to 100000 (0 switches Brave off), got {value}")
    return value


def register(sub):
    p = sub.add_parser("setup", help="guided one-time setup: the individual, web, Pocket HTTPS, the search engine, "
                                     "the local model, memory by meaning, voice, the vision model, research on its "
                                     "own and files in the console",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--db", type=Path, help="the individual's database (default: the setup record's, else $NSF_DB, "
                                           "else ~/.local/share/neuroscifi/individual.sqlite); for real use, a path "
                                           "on an encrypted volume")
    p.add_argument("--yes", action="store_true", help="accept every default without asking, downloads included")
    profile = p.add_mutually_exclusive_group()
    profile.add_argument("--core", action="store_true", help="set up NeuroSciFi without the search engine, the local "
                                                             "model, memory by meaning, voice and the vision model "
                                                             "(nothing is started or installed); later runs keep it so "
                                                             "until --full or --with NAME")
    profile.add_argument("--full", action="store_true", help="set up everything, bringing back every part left out "
                                                             "before (what a first setup does)")
    p.add_argument("--without", action="append", choices=WITHOUT, metavar="NAME", default=[],
                   help="leave one part out: search, model, memory, voice, vision, autonomy or files (repeatable; "
                        "later runs keep it out until --with NAME or --full)")
    p.add_argument("--with", dest="with_", action="append", choices=WITHOUT, metavar="NAME", default=[],
                   help="bring back one part left out before: search, model, memory, voice, vision, autonomy or files "
                        "(repeatable)")
    p.add_argument("--no-autonomy", action="store_true", help="do not turn on research on its own (= --without "
                                                              "autonomy)")
    p.add_argument("--idle", action="store_true", help="also unload the model servers when they are not used, with "
                                                       "the suggested timeouts of nsf resources idle")
    model = p.add_mutually_exclusive_group()
    model.add_argument("--model-url", default=DEFAULT_MODEL_URL,
                       help=f"local model endpoint to probe and configure (default {DEFAULT_MODEL_URL})")
    model.add_argument("--no-model", action="store_true", help="skip the model step (= --without model)")
    p.add_argument("--model-provider", choices=list(MODEL_PROVIDERS), metavar="NAME",
                   help="on a Mac: how the local model runs, llama-cpp (the default) or vllm-metal (vLLM with its "
                        "Metal plugin; beta); kept for later runs until chosen again")
    p.add_argument("--name", action="append", metavar="HOST",
                   help="host name phones use (repeatable); default: this machine's name and NAME.local")
    p.add_argument("--ip", action="append", metavar="ADDR",
                   help="LAN address phones use (repeatable); default: every detected LAN address")
    p.add_argument("--bind", metavar="ADDR", help="address the Pocket bridge listens on (default: the first LAN "
                                                  "address on the certificate)")
    p.add_argument("--port", type=int, default=DEFAULT_PORT, help=f"Pocket bridge port (default {DEFAULT_PORT})")
    p.add_argument("--setup-port", type=int, metavar="PORT",
                   help="plain-HTTP port of the phone setup page, which offers the CA certificate to phones being "
                        "added (default: the Pocket port minus one; 0 turns the page off)")
    p.add_argument("--ca-dir", type=Path, help="CA key folder (default as `nsf pocket tls`: $NSF_POCKET_CA_DIR or "
                                               "~/.config/neuroscifi/pocket-ca)")
    p.add_argument("--pocket-dir", type=Path, help="folder for the server certificate, the exported CA and the push "
                                                   "key (default ~/.config/neuroscifi/pocket)")
    p.add_argument("--pocket-db", type=Path, help="the Pocket pairing database (default: next to the individual, "
                                                  "DB_NAME.pocket.sqlite)")
    p.add_argument("--no-memory", action="store_true", help="skip the memory step (= --without memory)")
    p.add_argument("--memory-embed-url", metavar="URL", help="the embedding model's endpoint (default: deploy/memory "
                                                             "on this computer, http://127.0.0.1:18441/v1)")
    p.add_argument("--memory-rerank-url", metavar="URL", help="the reranker's endpoint (default: deploy/memory on "
                                                              "this computer, http://127.0.0.1:18442/v1)")
    p.add_argument("--memory-key-file", type=Path, metavar="PATH",
                   help="the memory models' API key file (default: ~/.config/neuroscifi/memory/api_key, written by "
                        "deploy/memory/run.sh)")
    brave = p.add_mutually_exclusive_group()
    brave.add_argument("--brave-key-file", metavar="PATH", help="store the Brave Search API key from this file "
                                                                "(0600, owned by you; others are refused)")
    brave.add_argument("--brave-key-stdin", action="store_true", help="store the Brave Search API key read from "
                                                                      "standard input (prompted without echo)")
    p.add_argument("--brave-daily-cap", type=_cap, metavar="N", help="Brave queries per UTC day (default 30; 0 "
                                                                    "switches Brave off)")
    p.add_argument("--push", action="store_true", help="create the Pocket push (VAPID) key and add --push-key to the "
                                                       "bridge command")
    p.add_argument("--dry-run", action="store_true", help="show what would be done; change nothing")
    p.add_argument("--json", action="store_true", help="print the report as JSON")
    p.set_defaults(handler=_main)


# ---- steps -----------------------------------------------------------------------------------------------------

def _step(report, name, status, detail, **extra):
    report["steps"].append({"step": name, "status": status, "detail": detail, **extra})


def _individual(report, a, db_path):
    from .instance import store
    if db_path.exists():
        store.open_existing(db_path).close()          # refuses a file that is not an individual
        _step(report, "individual", "already done", f"{db_path} exists")
        return
    if a.dry_run:
        _step(report, "individual", "would do", f"create {db_path}")
        return
    db_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    from .sleep import config as sleep_config
    now = time.time()
    db = store.create(db_path, now)
    try:
        # Seed only an individual we just created. A missing row on an older file still means off.
        sleep_config.save(db, sleep_config.SleepConfig(enabled=True), now, by="setup")
        instance_id = store.inventory(db)["birth"]["instance_id"]
    finally:
        db.close()
    note = _disk_note(db_path)
    _step(report, "individual", "done", f"created {db_path}", instance_id=instance_id, **({"note": note} if note else {}))


def _disk_note(path) -> str | None:
    """One plain line on whether the individual's folder is on an encrypted disk, when `nsf doctor`'s kernel check
    can tell (dm-crypt or not); None when it cannot (no mount information, a memory-backed folder)."""
    try:
        from .disk import encryption
        check = encryption(path)[1]
    except Exception:              # a check that cannot run must never stop setup
        return None
    if check["status"] == "ok":
        return "Its folder is on an encrypted disk."
    if check["detail"].startswith("unknown: no dm-crypt evidence"):
        return ("Its folder is not on a disk this computer shows as encrypted; for real use keep it on one "
                "(nsf doctor checks it).")
    return None


def _changed_by(db, name, kind=None) -> str | None:
    """Who changed a web setting last (the deletion log holds each change with who made it: webcortex.state.set_config,
    `by`), or with `kind` store.SETTING_KIND an instance setting (store.set_config; its own kind, so the two kinds'
    names are never mixed up); None when it was never changed, "unknown" when the entry names no one (an instance
    setting changed with nsf config) or cannot be read."""
    if kind is None:
        from .webcortex import state
        kind = state.SETTING_KIND
    row = db.execute("SELECT effects FROM deletion_log WHERE target_kind=? AND target_id=? ORDER BY id DESC LIMIT 1",
                     (kind, name)).fetchone()
    if row is None:
        return None
    try:
        return (json.loads(row[0]) or {}).get("by") or "unknown"
    except (ValueError, TypeError, AttributeError):
        return "unknown"


RESTORED_OFF_BY = "restore:damaged-live-setting"   # checkpoints.RESTORED_OFF_BY


def _restored_off(db, name) -> list | None:
    """The saved web settings whose damage made a restore turn `name` off in this copy (checkpoints._carry_rows: the
    last row of who changed it is the restore's), else None."""
    from .webcortex import state
    if db is None:
        return None
    last = store_last(db, name, state.SETTING_KIND)
    if not last or last.get("by") != RESTORED_OFF_BY:
        return None
    return [str(n) for n in last.get("damaged") or []] or ["a web setting"]


def store_last(db, name, kind):
    from .instance import store
    return store.last_setting_change(db, name, kind)


def _why_off(db, name) -> str:
    """Why setup leaves the web setting `name` as it is (a switch off, the search address empty), in plain words with
    its leading comma: a restore that found the original's saved settings damaged (the owner did not choose it, and
    the damage is what to repair), or the owner's choice where the record names the owner; "" where it names no one
    or cannot be read (no choice is claimed then: the sentence says only that it is off and how to change it)."""
    damaged = _restored_off(db, name)
    if damaged is not None:
        return (f", because this file was restored while {', '.join(damaged)} was damaged in the saved web settings "
                "of the instance it was restored from, so the restore turned it off (check them: nsf web status)")
    return ", as you chose" if (_changed_by(db, name) or "").startswith("owner") else ""


def _unreadable_row(db, key) -> bool:
    """Whether the individual holds the settings row `key` and it cannot be read as a JSON object (damaged). Setup
    then leaves it as it is and says so (review 7 M3): any write would start the row again, and what the owner set
    (the private terms among them) may still be recovered from the damaged one."""
    if db is None:
        return False
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    if row is None:
        return False
    try:
        return not isinstance(json.loads(row[0]), dict)
    except (TypeError, ValueError, RecursionError):
        return True


def _unreadable(report, name, what, check, repair):
    """The step `name` needs attention: the saved `what` cannot be read, so setup changes nothing there."""
    _step(report, name, "needs attention", f"the saved {what} cannot be read (they are damaged), so setup leaves them "
          f"as they are and changes nothing there; what you set may still be in the damaged row (check: {check})",
          fix=repair)


WEB_UNREADABLE_FIX = ("check them with nsf web status; then set web access and your private terms and denied domains "
                      "again with nsf web config (that starts the saved web settings again), or restore a checkpoint "
                      "archive taken before the damage (nsf checkpoint list)")


WEB_ON = "to turn web access on: nsf web config --enable"


def _web_off(db):
    """(how it is said, why, how to change it) when setup leaves web access off, else None: the saved web settings
    cannot be read; a damaged saved value keeps it off whatever the switch says; the owner (or a restore that found
    the original's settings damaged) turned it off (review 7 L2: every step says the one true reason)."""
    if _unreadable_row(db, "webcortex"):
        return "unreadable", ", because the saved web settings cannot be read (they are damaged)", WEB_UNREADABLE_FIX
    kept = _turned_off(db)
    closing, stored_on = _closing(db)
    repair = f"nsf web config --set {closing[0]}=... (nsf web status says what is wrong)" if closing else ""
    if closing and (stored_on or "enabled" not in kept):
        return "closing", f", because the saved {', '.join(closing)} is damaged", f"repair it: {repair}"
    if "enabled" in kept and closing:       # both are true, and turning it on alone would not help (review 8 L2)
        return ("kept", f"{_why_off(db, 'enabled')}, and the saved {', '.join(closing)} is damaged",
                f"repair it first: {repair}; then turn web access on: nsf web config --enable")
    if "enabled" in kept:
        return "kept", _why_off(db, "enabled"), WEB_ON
    return None


def _closing(db) -> tuple[list, bool]:
    """(the saved web settings whose damage keeps web access off whatever its switch says, by name: webcortex.config.
    FAILS_CLOSED, a damaged deny list, private terms, interval, budget ceiling or document size; whether the saved
    switch itself is on)."""
    from .webcortex import config as wconfig
    row = db.execute("SELECT value FROM meta WHERE key=?", (wconfig.META_KEY,)).fetchone()
    try:
        raw = json.loads(row[0]) if row else {}
    except (TypeError, ValueError, RecursionError):
        return [], False
    if not isinstance(raw, dict):
        return [], False
    return wconfig.closed_by(raw | {"enabled": True}), raw.get("enabled") is True


def _turned_off(db) -> set:
    """The web switches (enabled, pocket_research) that are off because someone other than setup turned them off. A
    switch never changed is off by default, and setup turns it on."""
    from .webcortex import state
    cfg = state.get_config(db)
    return {name for name in ("enabled", "pocket_research")
            if not getattr(cfg, name) and _changed_by(db, name) not in (None, "owner:setup")}


def _web(report, a, db, ctx):
    from .webcortex import state
    off = _web_off(db) if db is not None else None
    if off is not None:
        ctx["web_on"], ctx["web_off"] = False, off
        kind, why, how = off
        if kind == "unreadable":        # never written over: the owner's terms may be recovered (review 7 M3)
            _step(report, "web", "needs attention", "web access stays off: the saved web settings cannot be read "
                  "(they are damaged), so setup does not write them; the private terms and denied domains you set may "
                  "still be in that damaged row", fix=WEB_UNREADABLE_FIX, enabled=False)
        elif kind == "closing":         # turning it on would change nothing (review 6 M-1)
            closing = _closing(db)[0]
            _step(report, "web", "skipped", f"web access stays off while the saved {', '.join(closing)} is damaged (nsf "
                  f"web status says how); repair it with nsf web config --set {closing[0]}=..., then run nsf setup "
                  "again", enabled=False)
        else:
            _step(report, "web", "already done", f"web access is kept off{why} ({how})", enabled=False)
        return
    cfg = state.get_config(db) if db is not None else None
    kept = _turned_off(db) if db is not None else set()
    ctx["web_on"] = True
    want = {"enabled": True, **({} if "pocket_research" in kept else {"pocket_research": True})}
    said = "web access and Pocket research are on" if "pocket_research" not in kept else \
        (f"web access is on; Pocket research is kept off{_why_off(db, 'pocket_research')} (to turn this on: nsf web config "
         "--pocket-research)")
    row = db.execute("SELECT value FROM meta WHERE key='webcortex'").fetchone() if db is not None else None
    raw = json.loads(row[0]) if row else {}         # readable here: an unreadable row was answered above
    damaged = [f"{name} ({raw[name]!r})" for name in want if name in raw and not isinstance(raw[name], bool)]
    if damaged:                                     # review 8: setup replaces a damaged switch, and says so
        said += f" (the saved {' and '.join(damaged)} was damaged; setup replaced it)"
    if cfg is not None and all(getattr(cfg, name) for name in want):
        _step(report, "web", "already done", said)
    elif a.dry_run:
        _step(report, "web", "would do", "turn on " + ("web access and Pocket research" if len(want) == 2 else
                                                     f"web access (Pocket research is kept off"
                                                     f"{_why_off(db, 'pocket_research')})"))
    else:
        state.set_config(db, want, time.time(), by="owner:setup")
        _step(report, "web", "done", said)


def _model(report, a, db):
    from .inference import config as iconfig
    from .inference.gateway import Gateway, InferenceError
    if a.no_model:
        _step(report, "model", "skipped", getattr(a, "skip_why", {}).get("model", "--no-model"))
        return
    if _unreadable_row(db, iconfig.META_KEY):
        _unreadable(report, "model", "answer model settings", "nsf llm status",
                    "set them again with nsf llm config --url URL (that starts them again), then nsf setup")
        return
    mac = sys.platform == "darwin" and a.model_url == DEFAULT_MODEL_URL
    # this Mac's own local model first, when its providers serve it here (llama.cpp, MS-24b)
    candidates = ([DEFAULT_MODEL_URL] if _chosen_providers(["model"]) else []) + [u for _, u in MAC_MODEL_SERVERS] \
        if mac else [a.model_url]
    current = iconfig.get_config(db) if db is not None else None
    # a server setup chose itself on a Mac (and nobody changed since) gives way to this Mac's own local model once
    # that answers here; until it does, it is kept, and a server or model the owner set is never replaced
    own = mac and candidates[0] == DEFAULT_MODEL_URL and current is not None and current.configured and \
        current.base_url in [u for _, u in MAC_MODEL_SERVERS] and _model_pick(db) == _pick_of(current)
    here = DEFAULT_MODEL_URL.rstrip("/")
    # this Mac's own model, served now (its name), when another server answers instead
    ready = _answers(DEFAULT_MODEL_URL) if mac and candidates[0] == DEFAULT_MODEL_URL and current is not None and \
        current.configured and current.base_url.rstrip("/") != here else None
    if current is not None and current.configured and not (own and ready):
        same = current.base_url in ([u.rstrip("/") for u in candidates] if mac else [a.model_url.rstrip("/")])
        _step(report, "model", "already done", f"configured: {current.base_url}"
              + ("" if same else " (kept; change it with nsf llm config --url URL)")
              + (f"; this Mac's own local model is ready; to use it: nsf llm config --url {here} --model {shlex.quote(ready)}"
                 if ready else ""), model=current.model or None)
        return
    if own:
        candidates = [DEFAULT_MODEL_URL]
    for url in candidates:
        try:
            cfg = iconfig.InferenceConfig(base_url=iconfig._validate("base_url", url), max_retries=0,
                                          connect_timeout=MODEL_PROBE_SECONDS, read_timeout=MODEL_PROBE_SECONDS)
            served = Gateway(cfg, key=iconfig.read_key(cfg)).models(retries=0)
        except InferenceError as err:
            if mac:
                continue
            hint = ("; put the endpoint's API key in ~/.config/neuroscifi/inference/api_key (0600) and run setup "
                    "again") if err.code == "unauthorised" else ""
            _step(report, "model", "skipped", f"no model answered at {url} ({err.code}){hint}; answers stay "
                  "extractive until `nsf llm config --url URL`")
            return
        if served:
            break
        if not mac:
            _step(report, "model", "skipped", f"{url} serves no model")
            return
    else:
        _step(report, "model", "skipped", MAC_NO_MODEL)
        return
    model = served[0]["id"]
    if mac:    # Ollama lists its embedding models beside the chat models: one of those cannot write an answer
        model = next((m["id"] for m in served if "embed" not in str(m.get("id", "")).lower()), model)
    if a.dry_run:
        _step(report, "model", "would do", f"configure {cfg.base_url} with model {model}", model=model)
        return
    changes = {"base_url": cfg.base_url, "model": model}
    replaced = f"{current.base_url} with model {current.model or 'its first'}" if own else ""
    if own:
        changes["key_file"] = ""        # the default key file (this Mac's own model's), not the replaced server's
    # A vLLM server says so in /models. deploy/vllm runs it with priority scheduling, and vLLM accepts the request's
    # `priority` under either policy, so background research is sent behind the owner's questions. Any other
    # server is sent nothing it may not know (nsf llm config --set background_priority=N to change either way).
    # Where the machine's providers ask for it (a Mac: vLLM's Metal plugin may not read it), the endpoint must also
    # pass the service contract's L7 row; a provider's declaration never replaces the endpoint's answer (MS-18a).
    vllm = str(served[0].get("owned_by") or "").lower() == "vllm"
    if vllm and _priority_by_probe():
        vllm = _reads_priority(cfg)
    if vllm:
        changes["background_priority"] = BACKGROUND_PRIORITY
    saved = iconfig.set_config(db, changes, time.time())
    if mac:
        _remember_pick(db, saved)
    _step(report, "model", "done", f"configured {cfg.base_url} with model {model}"
          + (f" (this Mac's own local model, in place of {replaced}, which setup chose earlier)" if own else "")
          + (f"; background research is sent with priority {BACKGROUND_PRIORITY}, behind your questions" if vllm else ""),
          model=model)


def _pick_of(cfg) -> dict:
    return {"base_url": cfg.base_url, "model": cfg.model, "key_file": cfg.key_file}


def _model_pick(db) -> dict | None:
    """What setup itself configured as the answer model on a Mac (MODEL_SETUP_KEY), or None."""
    if db is None:
        return None
    row = db.execute("SELECT value FROM meta WHERE key=?", (MODEL_SETUP_KEY,)).fetchone()
    try:
        found = json.loads(row[0]) if row else None
    except (TypeError, ValueError, RecursionError):
        return None
    return found if isinstance(found, dict) else None


def _remember_pick(db, cfg) -> None:
    from .instance import store
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (MODEL_SETUP_KEY, json.dumps(_pick_of(cfg), sort_keys=True)))


def _answers(url) -> str | None:
    """The first model a model server at `url` lists now (one short try, the key setup would send), else None."""
    from .inference import config as iconfig
    from .inference.gateway import Gateway, InferenceError
    try:
        cfg = iconfig.InferenceConfig(base_url=iconfig._validate("base_url", url), max_retries=0,
                                      connect_timeout=MODEL_PROBE_SECONDS, read_timeout=MODEL_PROBE_SECONDS)
        served = Gateway(cfg, key=iconfig.read_key(cfg)).models(retries=0)
    except InferenceError:
        return None
    return str(served[0].get("id") or "") or None if served else None


def _served_here(name):
    """Whether a provider serves `name` on this computer (stack.provider: the machine layer's one rule), with the
    sentence that says why not (on a Mac: not built yet, blocked, or too little memory)."""
    from . import stack
    return stack.provider(name)


def _chosen_providers(names) -> dict:
    """{service: provider id} for the services served here by a provider other than today's containers (machine/,
    MS-18a), by the one rule `nsf services` uses (stack.provider: available here); empty on Linux, and on a Mac until
    a Metal provider is built."""
    out = {}
    for name in names:
        found = _served_here(name)
        if found.ok and not found.provider.containers:
            out[name] = found.provider.id
    return out


def _priority_by_probe() -> bool:
    from . import machine
    try:
        return bool(machine.current().providers.priority_by_probe)
    except machine.NotOnThisMachine:
        return True                    # no adapters for this computer: proven by the probe, or not sent


def _reads_priority(cfg) -> bool:
    """Whether the configured endpoint passes the contract's L7 row (it reads a request's priority and refuses one
    that is not a number), asked of that endpoint alone. False when it cannot be asked (a host name rather than an
    address, the probe failing): nothing is sent that a server may not know."""
    import ipaddress
    from urllib.parse import urlsplit
    from .inference import config as iconfig
    from .stack import contract
    try:
        parts = urlsplit(cfg.base_url)
        host = "127.0.0.1" if parts.hostname == "localhost" else parts.hostname
        ipaddress.ip_address(host or "")
        port = parts.port or (443 if parts.scheme == "https" else 80)
        key = iconfig.read_key(cfg)
        report = contract.probe(["model"], endpoints={"model": (host, port)}, only=["L7"],
                                keys={"model": key} if key else None)
    except Exception:                  # a probe that cannot run proves nothing
        return False
    rows = [r for s in report.get("services", ()) for r in s.get("results", ()) if r.get("row") == "L7"]
    return bool(rows) and all(r.get("status") == "pass" for r in rows)


def _names(a):
    """(names for the certificate, detected or given LAN addresses). Host names, localhost and 127.0.0.1 always."""
    from .pocket import tls
    hosts = a.name or tls.host_names()
    lan = a.ip if a.ip else tls.lan_addresses()
    dns, ips = tls._split([*hosts, "localhost", *lan, "127.0.0.1"])
    return dns + [str(ip) for ip in ips], lan


def _tls(report, a, ca_dir, out):
    """Issue (or keep) the server chain. A name the existing CA was not created for is left off with a warning: the
    CA stays, so devices keep trusting it; adding the name needs a new CA that every device installs again."""
    from .pocket import tls
    wanted, lan = _names(a)
    seen = tls.status(out, ca_dir=ca_dir)
    has_ca = (ca_dir / "ca.key").exists() and "ca" in seen
    allowed = set(seen["ca"]["limited_to"]) if has_ca else None
    names = [n for n in wanted if allowed is None or n in allowed]
    outside = [n for n in wanted if n not in names]
    warnings = []
    if outside:
        warnings.append(f"{', '.join(outside)} not on the certificate: the CA was created for "
                        f"{', '.join(sorted(allowed))}. Phones must use one of those names. To add them, replace the "
                        f"CA (every device installs it again): nsf pocket tls init --out {shlex.quote(str(out))} "
                        f"--ca-dir {shlex.quote(str(ca_dir))} --new-ca "
                        + " ".join(f"--name {shlex.quote(n)}" for n in wanted))
    server = seen.get("server") or {}
    valid = (server.get("verifies_against_ca") is True and set(names) <= set(server.get("names") or ())
             and server.get("expires_in_days", 0) > RENEW_DAYS and (out / "privkey.pem").is_file())
    if valid:
        _step(report, "pocket_tls", "already done", f"certificate in {out} covers {', '.join(names)}",
              names=server["names"], lan_addresses=lan, warnings=warnings)
        return server["names"]
    if a.dry_run:
        _step(report, "pocket_tls", "would do", f"{'issue' if has_ca else 'create the CA in ' + str(ca_dir) + ' and issue'}"
              f" a certificate into {out} for {', '.join(names)}", names=names, lan_addresses=lan, warnings=warnings)
        return names
    made = tls.init(out, names, ca_dir=ca_dir)
    warnings += [w for w in made.get("warnings", ()) if "No LAN address" in w]
    _step(report, "pocket_tls", "done", ("created the CA and " if made["ca_created"] else "")
          + f"issued a certificate for {', '.join(made['names'])} (valid until {made['server_not_after'][:10]})",
          names=made["names"], lan_addresses=lan, warnings=warnings)
    return made["names"]


def _export_ca(report, a, ca_dir, pocket_dir):
    """The CA certificate for phones: DER (.crt, Android) and PEM (iPhone and iPad accept both)."""
    from .pocket import tls
    files = {"der": pocket_dir / "neuroscifi-ca.crt", "pem": pocket_dir / "neuroscifi-ca.pem"}
    if not (ca_dir / "ca.pem").is_file():
        _step(report, "ca_export", "would do", f"export the CA to {files['der']} and {files['pem']}",
              files={k: str(v) for k, v in files.items()})
        return None
    before = {k: v.read_bytes() if v.is_file() else None for k, v in files.items()}
    if a.dry_run:
        info = tls.export_ca(None, ca_dir=ca_dir)
        status = "already done" if before["pem"] == info["pem"].encode() and before["der"] else "would do"
    else:
        for kind, path in files.items():
            info = tls.export_ca(path, ca_dir=ca_dir, der=kind == "der")
        status = "already done" if all(before[k] == files[k].read_bytes() for k in files) else "done"
    fingerprint = info["fingerprints"]["sha256"]
    _step(report, "ca_export", status, f"CA for phones: {files['der']} (Android) and {files['pem']}; SHA-256 "
          f"{fingerprint}", files={k: str(v) for k, v in files.items()}, sha256=fingerprint)
    return fingerprint


def _brave(report, a, db, pasted=None):
    """`pasted`: the key the wizard's question was answered with (checked already), else None."""
    from .webcortex import state
    from .webcortex.cli import KEY_SOURCE_MAX, _read_key_source
    from .webcortex.providers import keys
    if a.brave_key_file or a.brave_key_stdin or pasted:
        if a.brave_key_stdin and a.dry_run:
            text = None
        elif pasted:
            text = pasted
        elif a.brave_key_file:
            text = _read_key_source(a.brave_key_file)      # the same checks as `nsf web provider set-key`
        elif sys.stdin.isatty():
            import getpass
            text = getpass.getpass("Brave Search API key (not echoed): ")
        else:
            text = sys.stdin.read(KEY_SOURCE_MAX)
        if text is not None:
            try:
                new = keys.normalise_key(text)
            except keys.KeyProblem as exc:
                raise SetupError(f"Brave key not stored: {exc.detail}") from None
            try:
                same = keys.read_key("brave") == new
            except keys.KeyProblem:
                same = False
        if text is not None and same:
            _step(report, "brave", "already done", "key configured (unchanged)", key="configured")
        elif a.dry_run:
            _step(report, "brave", "would do", f"store the key in {keys.key_path('brave')} (0600)")
        else:
            try:
                path = keys.write_key("brave", new)
            except keys.KeyProblem as exc:
                raise SetupError(f"Brave key not stored: {exc.detail}") from None
            _step(report, "brave", "done", f"key configured in {path} (0600; never printed)", key="configured")
    else:
        found = keys.key_state("brave")["key"]
        _step(report, "brave", "already done" if found == "configured" else "skipped",
              f"key {found}" + ("" if found == "configured" else
                                " (optional: nsf setup --brave-key-stdin, or nsf web provider set-key brave --stdin)"),
              key=found)
    if a.brave_daily_cap is not None:
        current = state.get_config(db).daily_provider_queries.get("brave") if db is not None else None
        if _unreadable_row(db, "webcortex"):
            _unreadable(report, "brave_cap", "web settings", "nsf web status", WEB_UNREADABLE_FIX)
        elif current == a.brave_daily_cap:
            _step(report, "brave_cap", "already done", f"daily cap {current}")
        elif a.dry_run:
            _step(report, "brave_cap", "would do", f"set the daily cap to {a.brave_daily_cap}")
        else:
            state.set_config(db, {"daily_provider_queries": {"brave": a.brave_daily_cap}}, time.time(),
                             by="owner:setup")
            _step(report, "brave_cap", "done", f"daily cap {a.brave_daily_cap}"
                  + (" (Brave off)" if a.brave_daily_cap == 0 else ""))


def _push(report, a, path):
    if not a.push:
        _step(report, "push", "skipped", "optional: nsf setup --push")
        return
    if path.exists():
        status = "already done"
    elif a.dry_run:
        status = "would do"
    else:
        status = "done"
    if not a.dry_run:
        try:
            from .pocket import push
            push.load_key(path)       # creates a 0600 key on first use; checks an existing one
        except ImportError:
            raise SetupError("push needs the crypto extra: pip install 'neuroscifi[crypto]'") from None
    _step(report, "push", status, f"VAPID key {path} (0600)")


# ---- memory by meaning (webcortex/semantic.py; deploy/memory) -----------------------------------------------------

def memory_defaults(a=None) -> dict:
    """Where deploy/memory puts the two memory models and their key, as its run.sh resolves them
    (resources.idle.memory_settings: memory.env and the owner's override, never the environment alone)."""
    from .resources import idle
    found = idle.memory_settings()
    host = f"[{found['bind']}]" if ":" in found["bind"] else found["bind"]
    urls = {"embed": f"http://{host}:{found['embed_port']}/v1", "rerank": f"http://{host}:{found['rerank_port']}/v1"}
    key_file, error = found["key_file"], found["error"]
    if a is not None:
        if getattr(a, "memory_embed_url", None) and getattr(a, "memory_rerank_url", None):
            error = None                  # both addresses given on the command line: the files' address is not used
        urls["embed"] = getattr(a, "memory_embed_url", None) or urls["embed"]
        urls["rerank"] = getattr(a, "memory_rerank_url", None) or urls["rerank"]
        key_file = getattr(a, "memory_key_file", None) or key_file
    return {"urls": urls, "key_file": Path(key_file).expanduser().absolute(), "error": error,
            "ignored": list(found["ignored"])}


def _memory_probe(provider, url, key_file):
    """(served model name, None) when the endpoint answers a real request of its kind, else (None, why). One
    request with a fixed, meaningless text: nothing of the individual is sent."""
    from .inference import config as iconfig
    from .inference.gateway import Gateway, InferenceError
    from .instance.errors import ValidationError
    try:
        cfg = iconfig.InferenceConfig(base_url=iconfig._validate("base_url", url), key_file=str(key_file),
                                      max_retries=0, connect_timeout=MODEL_PROBE_SECONDS,
                                      read_timeout=MEMORY_PROBE_SECONDS)
        from .webcortex import semantic
        refused = semantic.key_refusal(cfg.base_url, str(key_file))       # before anything carries the key
        if refused:
            return None, refused
        gateway = Gateway(cfg, key=iconfig.read_key(cfg, provider))
        gateway.provider = provider
        served = gateway.models(retries=0)
        if not served:
            return None, "it serves no model"
        cfg.model = gateway._model = served[0]["id"]
        if provider == "embed":
            gateway.embed(["memory check"], purpose="setup_probe", timeout=MEMORY_PROBE_SECONDS)
        else:
            gateway.rerank("memory check", ["memory check"], purpose="setup_probe", timeout=MEMORY_PROBE_SECONDS)
    except InferenceError as err:
        return None, err.code
    except (ValidationError, OSError, ValueError) as err:
        # Permission errors often begin with a long absolute path. Keep the reason at the end.
        reason = str(err)
        return None, reason if len(reason) <= 120 else "…" + reason[-119:]
    return cfg.model, None


def _memory_written(db) -> dict | None:
    row = db.execute("SELECT value FROM meta WHERE key=?", (MEMORY_SETUP_KEY,)).fetchone()
    try:
        value = json.loads(row[0]) if row else None
    except (TypeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None       # a damaged note is no note (review 8 B)


def _memory_now(db) -> dict:
    """The individual's memory settings in the shape this command records them."""
    from .inference import config as iconfig
    from .webcortex import semantic
    out = {"settings": semantic.get_config(db).to_json()}
    for provider in ("embed", "rerank"):
        cfg = iconfig.get_config(db, provider)
        out[provider] = {"base_url": cfg.base_url, "model": cfg.model, "key_file": cfg.key_file} \
            if cfg.configured else None
    return out


def _memory_touched(db) -> bool:
    """Whether the individual has any memory-retrieval setting at all (its own switch or an endpoint)."""
    from .inference import config as iconfig
    from .webcortex import semantic
    keys = (semantic.META_KEY, iconfig.meta_key("embed"), iconfig.meta_key("rerank"))
    return db.execute(f"SELECT 1 FROM meta WHERE key IN ({','.join('?' * len(keys))})", keys).fetchone() is not None


def _memory(report, a, db):
    if a.no_memory:
        _step(report, "memory", "skipped", getattr(a, "skip_why", {}).get("memory", "--no-memory"))
        return
    where = memory_defaults(a)
    # setup's own note of what it wrote (review 8 B): not the owner's, so a damaged one is started again, never left to
    # stop the step for good (no other command writes it); read as no note, the owner's memory settings stay as they are
    restarted = _unreadable_row(db, MEMORY_SETUP_KEY)
    if restarted and not a.dry_run:
        from .instance import store
        with store.write(db):
            db.execute("DELETE FROM meta WHERE key=?", (MEMORY_SETUP_KEY,))
    _memory_step(report, a, db, where)
    last = report["steps"][-1] if report["steps"] else None
    if restarted and last is not None and last["step"] == "memory":
        last["detail"] += (f" (setup's own note of what it set up for memory could not be read, so setup "
                           f"{'would start' if a.dry_run else 'started'} it again; your memory settings are as they were)")
    if where["ignored"] and last is not None and last["step"] == "memory":
        # said once, with the step: a settings line this command could not read the way run.sh does
        last["settings_ignored"] = where["ignored"][:8]
        last["detail"] += (f" (memory.env: {len(where['ignored'])} line(s) in a form this command does not read "
                           f"were ignored, first {where['ignored'][0]})")


def _memory_step(report, a, db, where):
    from .inference import config as iconfig
    from .webcortex import semantic
    urls, key_file = where["urls"], where["key_file"]
    rows = (semantic.META_KEY, iconfig.meta_key("embed"), iconfig.meta_key("rerank"))
    if any(_unreadable_row(db, key) for key in rows):       # never written over (review 7 M3)
        _unreadable(report, "memory", "memory settings", "nsf web memory",
                    "set them again with nsf web memory config (that starts them again), then nsf setup")
        return
    if where["error"]:
        _step(report, "memory", "skipped", f"memory is ranked by its words: {where['error']}")
        return

    def start(part=""):
        """How the owner starts the memory models: setup itself where they run without containers (a Mac, MS-20;
        its step on the ladder decides the reranker), else the deploy script."""
        served = _served_here("memory")
        if served.ok and served.provider is not None and not served.provider.containers:
            return "nsf setup --with memory"
        return f"{MEMORY_START}{' ' + part if part else ''}, then nsf setup again"
    written = _memory_written(db) if db is not None else None
    touched = db is not None and _memory_touched(db)
    ours = touched and written is not None and written == _memory_now(db)
    if touched and not ours:
        # the owner changed it by hand (nsf web memory config), or set it up before this command could: kept
        now = semantic.get_config(db)
        _step(report, "memory", "already done", "kept as it is, because setup did not set it (memory by meaning is "
              f"{'on' if now.enabled else 'off'}); see nsf web memory, change it with nsf web memory config",
              enabled=now.enabled)
        return
    if ours and written["rerank"] is not None:
        _step(report, "memory", "already done", "memory finds a fact asked in other words (embedding model and "
              "reranker on this computer)", models={k: written[k]["model"] for k in ("embed", "rerank")})
        return
    if not key_file.is_file():
        if ours:
            _step(report, "memory", "already done", "memory is ranked by the embedding model alone")
        else:
            served = _served_here("memory")
            _step(report, "memory", "skipped", "memory is ranked by its words: the memory models are not installed "
                  + (f"here (optional: {start()})" if served.ok else f"here: {served.detail}"))
        return
    found = {}
    for provider in (("rerank",) if ours else ("embed", "rerank")):
        found[provider] = _memory_probe(provider, urls[provider], key_file)
    if ours:                       # embedding alone so far: add the reranker once it answers
        model, why = found["rerank"]
        if model is None:
            _step(report, "memory", "already done", "memory is ranked by the embedding model alone; the reranker "
                  f"does not answer at {urls['rerank']} ({why}). With it, memory also leaves out what is not about "
                  f"the question: {start('rerank')}")
            return
        todo = {"rerank": model}
    elif found["embed"][0] is None:
        other = "; the reranker answers, but it needs the embedding model" if found["rerank"][0] else ""
        _step(report, "memory", "skipped", f"memory is ranked by its words: no embedding model answered at "
              f"{urls['embed']} ({found['embed'][1]}){other} (optional: {start()})")
        return
    else:
        todo = {provider: model for provider, (model, _) in found.items() if model is not None}
    if ours or "rerank" in todo:
        did = ("memory now finds a fact asked in other words, and leaves out what is not about the question "
               "(embedding model and reranker on this computer)")
        would = ("let memory find a fact asked in other words, and leave out what is not about the question "
                 "(embedding model and reranker on this computer)")
    else:
        missing = (f"The reranker did not answer at {urls['rerank']} ({found['rerank'][1]}), so nothing unrelated is "
                   f"left out yet: {start('rerank')}")
        did = f"memory now finds a fact asked in other words (embedding model on this computer). {missing}"
        would = f"let memory find a fact asked in other words (embedding model on this computer). {missing}"
    if a.dry_run:
        _step(report, "memory", "would do", would, models=todo)
        return
    stamp = time.time()
    for provider, model in todo.items():
        iconfig.set_config(db, {"base_url": urls[provider].rstrip("/"), "model": model, "key_file": str(key_file)},
                           stamp, provider=provider)
    changes = {"enabled": True}
    if "rerank" in todo and "qwen3" not in todo["rerank"].lower():
        changes["rerank_template"] = "plain"       # the built-in prompt form is Qwen3-Reranker's own
    semantic.set_config(db, changes, stamp)
    from .instance import store
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (MEMORY_SETUP_KEY, json.dumps(_memory_now(db), sort_keys=True)))
    _step(report, "memory", "done", did, models=todo, key_file=str(key_file))


# ---- the stack services (neuroscifi.stack: the search engine, the local model, memory by meaning, voice) ----------

def _size(n) -> str:
    return f"about {max(1, round(n / 1e9))} GB" if n >= 1e9 else f"about {max(1, round(n / 1e6))} MB"


def _cap_first(text) -> str:
    return text[:1].upper() + text[1:]


def _look(name, host, db, run=None) -> dict:
    """What setup would do for one service, read only: {"status", "detail", "fix", "state", "todo" (the plan
    screen's words), "download" (bytes), "weights" (bytes of it that are weights), "images" ({ref: bytes}: one image
    several services run is downloaded once), "memory" (bytes it holds once up)}. `run`: shared by the looks of one
    run (stack.preflight: the disk earlier services take, each image counted once)."""
    from . import stack
    label = stack.STACK[name].label
    now = stack.status(name, host, db=db)
    state = now["state"]
    out = {"service": name, "state": state, "fix": None, "download": 0, "weights": 0, "images": {},
           "memory": now.get("memory_bytes") or 0,
           "now": now["plain"] if state == "not_installed" else stack.STATES[state],
           **({"reason": now["reason"]} if now.get("reason") else {})}
    if state == "ready":
        out.update(status="already done", detail=f"{label} runs and answers", todo="nothing to do")
    elif state == "unloaded":
        out.update(status="already done", detail=now["detail"], todo="nothing to do (it starts again when it is used)")
    elif state == "starting":
        out.update(status="would do", detail=f"wait until {label} answers", todo="will wait until it answers")
    elif state == "stopped":
        out.update(status="would do", detail=f"start {label}", todo="will start it")
    elif state == "not_installed" and now.get("unsure"):
        out.update(status="needs attention", detail=f"{label} is not started: {now['unsure']}",
                   todo="leaves it as it is (a setting cannot be read)", memory=0)
    elif state == "not_installed":
        check = stack.preflight(name, host, db=db, run=run)
        if not check["ok"]:
            out.update(status="needs attention", detail=f"{label} cannot be installed here: {check['detail']}",
                       fix=check["fix"], todo="leaves it out for now; NeuroSciFi works without it", memory=0,
                       reason=check["code"])
        else:
            size = now["missing"]["download_bytes"] + now["missing"]["image_bytes"]
            out.update(status="would do", download=size, weights=now["missing"]["download_bytes"],
                       images=dict(now["missing"].get("image_sizes") or {}),
                       todo=f"will download {_size(size)}, then start it",
                       detail=f"download {_size(size)} from the internet (after your yes), then start {label}")
    elif state == "failing":
        out.update(status="needs attention", detail=now["detail"], fix=now["fix"], todo="leaves it as it is")
    else:
        out.update(status="needs attention", detail=f"{label} cannot run here: {now['detail']}", fix=now["fix"],
                   todo="leaves it out for now; NeuroSciFi works without it", memory=0)
        out["now"] = f"{out['now']} ({now['detail']})"
    return out


class _Progress:
    """One line per service while it comes up, fed by stack.ensure's progress events: updated in place on a
    terminal, plain lines otherwise (a download only every tenth of the way)."""

    def __init__(self, stream, tty):
        self.stream, self.tty = stream, tty
        self.name, self.shown, self.last = None, False, None

    def begin(self, name):
        self.name, self.shown, self.last = name, False, None

    def _write(self, text, end=False):
        line = f"  {self.name:<7} {text}"
        if self.tty:
            self.stream.write("\r\x1b[K" + line + ("\n" if end else ""))
        else:
            self.stream.write(line + "\n")
        self.stream.flush()

    def __call__(self, event):
        total = event.get("total_bytes") or 0
        key = (event.get("stage"), event.get("folder"), int(10 * event.get("done_bytes", 0) / total) if total else 0)
        if not self.tty and key == self.last:
            return
        self.last = key
        self._write(event.get("text") or "")
        self.shown = True

    def end(self, result):
        if self.shown:
            self._write(f"{result['status']}: {result['detail']}", end=True)


def _bring_up(name, a, ctx) -> dict:
    """The service brought up (stack.ensure), or with --dry-run what would be done (_look). Never raises: a service
    that fails needs attention, and the other steps go on."""
    from . import stack
    try:
        if a.dry_run:
            return _look(name, ctx["host"], str(ctx["db_path"]) if ctx["db_path"].exists() else None,
                         ctx.setdefault("run", {}))
        ctx["progress"].begin(name)
        # weights setup did not download itself are checked against the catalog's sha256 first (once: remembered),
        # where the service can run at all
        checked = None
        if stack.weights.folders(name) and stack.status(name, ctx["host"])["state"] != "cannot_run":
            checked = stack.verify(name, ctx["host"], progress=ctx["progress"])
        if checked is not None and checked.get("bad"):
            ctx["progress"].end(checked)
            return {**checked, "state": None}
        out = stack.ensure(name, ctx["host"], db=str(ctx["db_path"]), consent=ctx["consent"],
                           progress=ctx["progress"])
        ctx["progress"].end(out)
        return out
    except (OSError, ValueError, stack.WeightsError) as error:
        return {"service": name, "status": "needs attention", "state": None, "fix": f"nsf services start {name}",
                "detail": f"{stack.STACK[name].label} could not be brought up: {type(error).__name__}: {error}"}


def _fix(fix, ctx) -> str | None:
    """A fix that reruns setup keeps the parts this run left out."""
    if not fix or not fix.startswith("nsf setup"):
        return fix
    words = fix.split()
    for name in ctx["left_out"]:
        if f"--without {name}" not in fix:
            words += ["--without", name]
    return " ".join(words)


def _service_step(report, name, result, ctx, **extra):
    attention = result["status"] == "needs attention"
    _step(report, name, result["status"], result["detail"], service=result.get("state"),
          **({"fix": _fix(result.get("fix"), ctx)} if attention else {}),
          **({"reason": result["reason"]} if attention and result.get("reason") else {}), **extra)


def _stack_step(report, a, name, ctx):
    """voice: the service only (nothing of the individual to configure)."""
    if name not in ctx["included"]:
        _step(report, name, "skipped", ctx["why"][name])
        return
    _service_step(report, name, _bring_up(name, a, ctx), ctx)


SEARCH_OFF = "web access is off{why}, so the search engine is not started ({how}, then nsf setup)"


def _search_left(db, web_on) -> str | None:
    """Why setup leaves the search engine as it is, decided before anything is started: "web_off" (web access is
    off as the owner set it, and `nsf web searxng start` refuses then), "emptied" (the owner emptied searxng_url by
    hand: research does not use it, and starting the container would write the address again); else None."""
    from .webcortex import state
    if not web_on:
        return "web_off"
    if db is not None and not state.get_config(db).searxng_url and \
            _changed_by(db, "searxng_url") not in (None, "owner:setup"):
        return "emptied"
    return None


def _search_step(report, a, db, ctx):
    """search: bring the service up, then point the individual's research at it. `nsf web searxng start` writes that
    setting only when it starts the container itself, so a search engine that already runs would otherwise be left
    unused; it is pointed at only when the container publishes the address research would use. An address the
    individual has is kept; so is an empty one the owner set by hand (the container is then not started), and with
    web access kept off nothing is started."""
    if "search" not in ctx["included"]:
        _step(report, "search", "skipped", ctx["why"]["search"])
        return
    from . import stack
    from .webcortex import state
    from .webcortex.cli import _searxng_container
    from .webcortex.providers.searxng import CONTAINER_NAME
    left = _search_left(db, ctx.get("web_on", True))
    if left == "web_off":
        _, why, how = ctx.get("web_off") or _web_off(db) or ("kept", "", WEB_ON)
        _step(report, "search", "skipped", SEARCH_OFF.format(why=why, how=how))
        return
    if left == "emptied":
        why = _why_off(db, "searxng_url")
        if stack.status("search", ctx["host"])["state"] == "ready":
            _step(report, "search", "already done", "the search engine runs and answers; research does not use "
                  f"it{why} (use it: nsf web searxng start)", service="ready", searxng_url="")
        else:
            _step(report, "search", "skipped", f"research does not use the search engine{why}, so setup does not "
                  "start it (use it: nsf web searxng start)", searxng_url="")
        return
    result = _bring_up("search", a, ctx)
    cfg = state.get_config(db) if db is not None else None
    if result["status"] == "needs attention" or (cfg is not None and cfg.searxng_url):
        _service_step(report, "search", result, ctx, **({"searxng_url": cfg.searxng_url} if cfg is not None else {}))
        return
    if a.dry_run or cfg is None:
        _service_step(report, "search", {**result, "status": "would do",
                                         "detail": f"{result['detail']}, and let research use it"}, ctx)
        return
    container = _searxng_container(cfg)
    native = stack.services._native("search", ctx["host"])
    if native is not None:                   # a Mac (MS-19): asked of its own runtime, not of a Docker on the PATH
        from .stack import native_search
        published = native_search.published(ctx["host"], native)
    else:
        published = (ctx["host"].containers([CONTAINER_NAME]).get(CONTAINER_NAME) or {}).get("published") or []
    if f"{container.host}:{container.port}" not in published:
        _service_step(report, "search", {**result, "status": "needs attention", "detail": "the search engine runs on "
                                         "another port; research is not pointed at it",
                                         "fix": "nsf services restart search"}, ctx,
                      published=published, searxng_url="")
        return
    url = container.base_url
    state.set_config(db, {"searxng_url": url}, time.time(), by="owner:setup")
    _service_step(report, "search", {**result, "status": "done", "detail": f"{result['detail']}; research now uses it"},
                  ctx, searxng_url=url)


def _configured_step(report, a, db, name, ctx, configure):
    """model and memory: bring the service up, then the existing configure logic, against whatever answers (with
    --core, or the service left out, the configure logic alone, as before the stack existed)."""
    if name not in ctx["included"]:
        configure(report, a, db)
        return
    from . import stack
    label = stack.STACK[name].label
    service = _bring_up(name, a, ctx)
    configure(report, a, db)
    conf = report["steps"].pop()
    status, detail, fix, warnings = conf["status"], conf["detail"], None, list(conf.get("warnings") or ())
    if conf["status"] == "needs attention":             # the individual's own settings cannot be read (review 7 M3)
        fix = conf.get("fix")
    elif service["status"] == "needs attention":         # the included part is not there, whatever was configured
        status, detail, fix = "needs attention", service["detail"], service.get("fix")
        if conf["status"] in ("done", "already done", "would do"):
            warnings.append(f"the individual's setting: {conf['detail']}")
    elif conf["status"] in ("done", "already done", "would do"):
        if service["status"] != "already done":
            status = "would do" if a.dry_run else "done"
            detail = f"{service['detail']}; {conf['detail']}"
    elif service["status"] == "would do":
        status, detail = "would do", f"{service['detail']}, then set it up for NeuroSciFi"
    elif service.get("state") == "ready":
        status, detail, fix = "needs attention", f"{label} runs, but NeuroSciFi could not use it: {conf['detail']}", \
            "nsf setup"
    else:
        status, detail = service["status"], f"{service['detail']}; {conf['detail']}"
    extra = {k: v for k, v in conf.items() if k not in ("step", "status", "detail", "warnings", "fix")}
    _service_step(report, name, {**service, "status": status, "detail": detail, "fix": fix}, ctx,
                  **extra, **({"warnings": warnings} if warnings else {}))


# ---- the vision model (deploy/vision): installed and set up here, started only when a step needs it --------------

VISION = "vision"
VISION_FOLDER = "holo-3.1-9b"
VISION_SETUP_KEY = "vision_setup"       # meta: the vision model's settings as setup wrote them (the memory step's rule)
OLD_VISION = (".cache", "neuroscifi", "nervous", "vision", VISION_FOLDER)  # where it was put before setup installed it
VISION_LATER = "it is not started now: it starts when a step needs it, and stops once idle"
# a Mac (beta, package mac-vision): its launchd agents run it; nothing starts it on demand or stops it while idle there
VISION_MAC_LATER = "beta: on a Mac it runs while you are logged in (nsf services stop vision stops it until the next " \
    "login)"


def _vision_settings(host) -> dict:
    """What deploy/vision/run.sh uses, read as it reads its settings (vision.env, then the owner's override of it):
    {"base_url", "model", "key_file", "problem"}; "problem" says why one cannot be used, else None."""
    from .stack import services
    files = services._env_files(VISION, host)
    found = {key: host.setting(files, key) for key in ("NSF_VISION_BIND", "NSF_VISION_PORT", "NSF_VISION_SERVED_NAME",
                                                        "NSF_INFERENCE_DIR")}
    problem = next((f"the setting {key} cannot be read for certain ({value['problem'] or 'it is not set'}); write it "
                    f"plainly, as {key}=value" for key, value in found.items()
                    if value["problem"] or not value["value"]), None)
    bind, port = found["NSF_VISION_BIND"]["value"] or "", found["NSF_VISION_PORT"]["value"] or ""
    folder = found["NSF_INFERENCE_DIR"]["value"] or ""
    if problem is None and bind not in ("127.0.0.1", "::1"):
        problem = f"the setting NSF_VISION_BIND={bind} is not this machine's own address (127.0.0.1)"
    elif problem is None and not port.isdigit():
        problem = f"the setting NSF_VISION_PORT={port} is not a port number"
    elif problem is None and not folder.startswith("/"):
        problem = f"the setting NSF_INFERENCE_DIR={folder} names no absolute folder"
    where = f"[{bind}]" if ":" in bind else bind
    return {"base_url": f"http://{where}:{port}/v1", "model": found["NSF_VISION_SERVED_NAME"]["value"] or "",
            "key_file": str(Path(folder or "/") / "vision_api_key"), "problem": problem}


def _vision_row(db) -> dict | None:
    """The individual's vision model settings in the shape setup records them; None when it has none."""
    from .inference import config as iconfig
    if db is None or db.execute("SELECT 1 FROM meta WHERE key=?", (iconfig.meta_key(VISION),)).fetchone() is None:
        return None
    cfg = iconfig.get_config(db, VISION)
    return {"base_url": cfg.base_url, "model": cfg.model, "key_file": cfg.key_file}


def _vision_note(db) -> dict | None:
    """What setup wrote for the vision model last time (a damaged note is no note)."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (VISION_SETUP_KEY,)).fetchone() if db is not None else None
    try:
        value = json.loads(row[0]) if row else None
    except (TypeError, ValueError, RecursionError):
        return None
    return value if isinstance(value, dict) else None


def _private_file(path) -> bool:
    import stat
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid() and not stat.S_IMODE(info.st_mode) & 0o077


def _vision_look(a, ctx, db, *, first=False) -> dict:
    """What the vision step finds and would do, read only (the plan screen, --dry-run, and the step before it acts):
    {"status", "detail", "fix", "reason", "now", "todo" (the plan screen's words), "download" (bytes of weights),
    "act": "fetch" | "move" | "configure" | None, "kept" (settings the owner made by hand), "target" (the settings
    setup writes), "base" and "old" (the folders), "check" (bytes of files still to check once)}. `first`: before any
    step has run (the plan screen and --dry-run), so the local model's step still brings the shared image."""
    from .inference import config as iconfig
    from .stack import services, weights
    host = ctx["host"]
    label = services.STACK[VISION].label
    out = {"status": "would do", "fix": None, "reason": None, "download": 0, "act": None, "kept": False,
           "target": None, "check": 0, "now": "", "todo": ""}

    def attention(detail, now, todo, fix=None, reason=None):
        out.update(status="needs attention", detail=detail, now=now, todo=todo, fix=fix, reason=reason, act=None)
        return out
    if _unreadable_row(db, iconfig.meta_key(VISION)):        # never written over (review 7 M3)
        return attention(f"the saved settings of {label} cannot be read (they are damaged), so setup leaves them as "
                         "they are (check: nsf llm status --provider vision)", "its settings cannot be read",
                         "leaves it as it is (its settings cannot be read)",
                         "set them again with nsf llm config --provider vision, then nsf setup")
    settings = _vision_settings(host)
    unsure = services._unsure(VISION, host) or settings["problem"]
    if unsure:
        return attention(f"{label} is not set up: {unsure}", "not installed (a setting cannot be read)",
                         "leaves it as it is (a setting cannot be read)")
    if services._native(VISION, host) is not None:     # a Mac: llama.cpp, made and run here (mac-vision)
        return _vision_look_mac(ctx, db, settings, out, attention, first=first)
    db_path = str(ctx["db_path"]) if ctx["db_path"].exists() else None
    check = services.on_demand_preflight(VISION, host, db=db_path)
    if not check["ok"]:
        return attention(f"{label} cannot run here: {check['detail']}", f"cannot run here ({check['detail']})",
                         "leaves it out for now; NeuroSciFi works without it", check["fix"], check["code"])
    model_brings = "model" in ctx["included"]
    if services._missing_images(VISION, host) and not (first and model_brings):
        return attention(f"{label} uses the local model's container image, which is not on your machine yet"
                         + (", and it comes with the local model" if model_brings else ""),
                         "not installed (missing the image)", "leaves it as it is",
                         _fix(services.SETUP_FIX, ctx) if model_brings else f"nsf services fetch {VISION} --yes",
                         "no_image")
    base = services.weights_dir(VISION_FOLDER, host)
    old = host._home().joinpath(*OLD_VISION)
    out.update(base=base, old=old)
    lacking = weights.missing(VISION_FOLDER, base=base)
    later = f"; {VISION_LATER}"

    def free_disk(path):
        try:
            return host.disk(path)
        except OSError:            # cannot be told: not checked here (a full disk stops the copy with the reason)
            return None
    if lacking and old.is_dir() and not weights.missing(VISION_FOLDER, base=old):
        need = sum(item["size"] for item in lacking)
        where = services._existing(base)
        if not weights._same_disk(old, where):
            free = free_disk(where)
            if free is not None and free - need < services.DISK_MARGIN:
                verdict = services._verdict(VISION, host, "low_disk", "", [])
                return attention(f"{label} cannot be installed here: not enough free disk: its files need about "
                                 f"{services._gb(need)} of disk; {services._gb(free)} is free",
                                 "its files are in the folder they were first put in", "leaves it as it is",
                                 verdict["fix"], "low_disk")
        out.update(act="move", now="its files are in the folder they were first put in", check=need,
                   detail=f"move the files of {label} into place, check them and set it up{later}",
                   todo="will move its files into place, check them and set it up (it starts only when a step "
                        "needs it)")
        return out
    if lacking:
        size = weights.still_to_fetch(VISION_FOLDER, base=base)
        free = free_disk(services._existing(base))
        if free is not None and free - size < services.DISK_MARGIN:
            verdict = services._verdict(VISION, host, "low_disk", "", [])
            return attention(f"{label} cannot be installed here: not enough free disk: it needs about "
                             f"{services._gb(size)} of disk; {services._gb(free)} is free",
                             f"cannot run here (not enough free disk for {services._gb(size)})",
                             "leaves it out for now; NeuroSciFi works without it", verdict["fix"], "low_disk")
        if not first and not ctx["consent"]:
            return attention(f"{label} is not installed: it needs a download of about {services._gb(size)} from the "
                             "internet, which needs your yes", "not installed (missing the weights)",
                             "leaves it out for now", _fix(services.SETUP_FIX, ctx), "no_consent")
        out.update(act="fetch", download=size, now="not installed (missing the weights)",
                   detail=f"download {_size(size)} from the internet (after your yes), then set up {label}{later}",
                   todo=f"will download {_size(size)}, then set it up (it starts only when a step needs it)")
        return out
    target = {"base_url": settings["base_url"], "model": settings["model"], "key_file": settings["key_file"]}
    row, note = _vision_row(db), _vision_note(db)
    check = services.unverified(VISION, host)
    out.update(target=target, check=check, now="installed")
    once = " (its files are checked once)" if check and first else ""
    if row is not None and row != note and row != target:     # the owner's own settings (nsf llm config): kept
        out.update(status="already done", kept=True, todo="keeps the settings you made for it",
                   detail=f"{label} is installed, with the settings you made for it (kept; see them: nsf llm status "
                          f"--provider vision){once}{later}")
    elif row == target and Path(settings["key_file"]).is_file():
        out.update(status="already done", now="set up", todo="nothing to do (it starts when a step needs it)",
                   detail=f"{label} is set up{once}{later}")
    else:
        out.update(act="configure", detail=f"set up {label}{once}{later}",
                   todo="will set it up (it starts only when a step needs it)")
    if once:                                   # a real run reads the files once more: it does something
        out["status"] = "would do"
    return out


def _vision_look_mac(ctx, db, settings, out, attention, *, first) -> dict:
    """_vision_look on a Mac (beta, package mac-vision): its own provider builds llama.cpp, makes the two model files
    from H Company's weights and runs them with launchd (stack/native_vision.py). Before anything is fetched it says
    the download, the free disk at the peak and the time, and checks the disk and Apple's command line tools. "act":
    "fetch" (all of it, after the owner's yes), "start" (installed, not running), "configure" (running, the settings
    not written yet), else None. The settings point at the Mac's served name; settings the owner made are kept."""
    from .stack import native_vision, services
    host = ctx["host"]
    label = services.STACK[VISION].label
    now = services.status(VISION, host)
    if now["state"] == "cannot_run":
        return attention(f"{label} cannot run here: {now['detail']}", f"cannot run here ({now['detail']})",
                         "leaves it out for now; NeuroSciFi works without it", now["fix"], now.get("reason"))
    if now["state"] == "failing":
        return attention(f"{label} is installed but {now['detail']}", "installed, not answering",
                         "leaves it as it is", now["fix"], "failing")
    if now["state"] == "not_installed":
        check = services.preflight(VISION, host)
        if not check["ok"]:
            return attention(f"{label} cannot be installed here: {check['detail']}",
                             f"cannot run here ({check['detail']})",
                             "leaves it out for now; NeuroSciFi works without it", check["fix"], check["code"])
        size = native_vision.sizes(host)
        said = f"{_size(size['download'])} to download" + (
            f" (H Company's own weights of Holo-3.1-9B, which your Mac turns into two files of {_size(size['made'])} "
            f"and then deletes, and llama.cpp's source), {_size(size['peak'])} of free disk at the peak"
            if size["file"] else " (llama.cpp's source, built here)") + f", {native_vision.TIME}"
        if not first and not ctx["consent"]:
            return attention(f"{label} (beta) is not installed: it needs {said}, which needs your yes",
                             "not installed", "leaves it out for now", _fix(services.SETUP_FIX, ctx), "no_consent")
        out.update(act="fetch", download=size["download"], now="not installed",
                   detail=f"{label} (beta): {said}; after your yes it is made here and started; {VISION_MAC_LATER}",
                   todo=f"will download {_size(size['download'])}, make its files here and start it (beta; "
                        f"{_size(size['peak'])} of free disk at the peak, {native_vision.TIME})")
        return out
    target = {"base_url": settings["base_url"], "model": native_vision.served_name(), "key_file": settings["key_file"]}
    row, note = _vision_row(db), _vision_note(db)
    kept = row is not None and row != note and row != target       # the owner's own settings (nsf llm config): kept
    running = now["state"] in ("ready", "starting")
    out.update(target=target, kept=kept, now="installed and running" if running else "installed, stopped")
    if not running:
        out.update(act="start", detail=f"start {label}{' (your settings for it are kept)' if kept else ''}; "
                                       f"{VISION_MAC_LATER}", todo="will start it (beta)")
    elif kept:
        out.update(status="already done", todo="keeps the settings you made for it",
                   detail=f"{label} runs, with the settings you made for it (kept; see them: nsf llm status "
                          f"--provider vision); {VISION_MAC_LATER}")
    elif row == target and Path(settings["key_file"]).is_file():
        out.update(status="already done", now="set up and running", todo="nothing to do",
                   detail=f"{label} is set up; {VISION_MAC_LATER}")
    else:
        out.update(act="configure", detail=f"set up {label}; {VISION_MAC_LATER}", todo="will set it up (beta)")
    return out


def _vision_key(host) -> str:
    """The vision model's API key file: made 0600 by `deploy/vision/run.sh key` when it is missing (the one key
    format; the script prints the file's path, never the key)."""
    from .stack import services
    done = host.run(["bash", host.repo / "deploy" / "vision" / "run.sh", "key"], services.COMMAND_TIMEOUT)
    lines = (done.stdout or "").strip().splitlines()
    path = lines[-1].strip() if done.returncode == 0 and lines else ""
    if not path.startswith("/") or not _private_file(path):
        raise OSError(f"its key could not be made ({services._tail(done) if done.returncode else 'no key file'})")
    return path


def _vision(report, a, db, ctx):
    """vision: the vision model installed and set up for the individual, never started (resources.idle starts it
    when a step needs it and stops it once idle). Its weights: checked once where they are already in place; moved
    into place from the folder they were first put in; else downloaded after the owner's yes (`nsf services fetch`'s
    code, the weights only: the image is the local model's). Its key file is made by deploy/vision/run.sh key. Its
    settings (nsf llm config --provider vision) are written as setup's, and settings the owner made by hand are kept.
    With --core it is left as it is; left out, it is skipped."""
    from .inference import config as iconfig
    from .stack import services, weights
    label = services.STACK[VISION].label
    if ctx["vision"] is None:
        _step(report, VISION, "skipped", ctx["why"][VISION])
        return
    if ctx["vision"] == "core":                 # left as it is: set up only where it was already
        if _vision_row(db) is not None and iconfig.get_config(db, VISION).configured:
            _step(report, VISION, "already done", f"{label} is set up, and --core leaves it as it is; {VISION_LATER}")
        else:
            _step(report, VISION, "skipped", ctx["why"][VISION])
        return
    look = _vision_look(a, ctx, db, first=a.dry_run)
    if look["status"] == "needs attention" or a.dry_run:
        _service_step(report, VISION, {**look, "state": None}, ctx)
        return
    host, progress = ctx["host"], ctx["progress"]
    progress.begin(VISION)
    did, configured = [], False
    mac = services._native(VISION, host) is not None
    try:
        if mac and look["act"] in ("fetch", "start"):
            # a Mac: fetched and made (the owner's yes is the plan screen's), started, waited for and checked (VM1-4)
            got = services.ensure(VISION, host, consent=True, progress=progress)
            if got["status"] == "needs attention":
                progress.end(got)
                _service_step(report, VISION, {**got, "state": None}, ctx)
                return
            did.append((f"downloaded {_size(got['fetched_bytes'])}, " if got.get("fetched_bytes") else "")
                       + "started and checked")
            look = _vision_look(a, ctx, db)
            if look["status"] == "needs attention":
                progress.end(look)
                _service_step(report, VISION, {**look, "state": None}, ctx)
                return
        elif look["act"] == "fetch":
            got = services.fetch(VISION, host, progress=progress, images=False)
            if got["status"] == "needs attention":
                progress.end(got)
                _service_step(report, VISION, {**got, "state": None, "fix": _fix(services.SETUP_FIX, ctx)}, ctx)
                return
            did.append(f"downloaded {_size(got.get('fetched_bytes') or 0)}")
        elif look["act"] == "move":
            weights.adopt(VISION_FOLDER, look["old"], base=look["base"],
                          progress=lambda e: progress({**e, "text": f"moving the files of {label} into place: "
                                                       f"{services._gb(e['done_bytes'])} of "
                                                       f"{services._gb(e['total_bytes'])}"}))
            did.append("its files moved into place")
        # on a Mac the launcher checks both files at every start, and the conversion checked them as they were made
        checked = services.verify(VISION, host, progress=progress) if not mac else {"status": "already done"}
        if checked["status"] == "needs attention":
            progress.end(checked)
            _service_step(report, VISION, {**checked, "state": None}, ctx)
            return
        if checked["status"] == "done" and look["act"] == "move":
            did[-1] += " and checked"
        elif checked["status"] == "done":
            did.append("its files checked")
        if look["act"] in ("fetch", "move") and not mac:
            look = _vision_look(a, ctx, db)       # the files are in place now: what is left is its settings
            if look["status"] == "needs attention":
                progress.end(look)
                _service_step(report, VISION, {**look, "state": None}, ctx)
                return
        if look["act"] == "configure":
            if mac and not _private_file(look["target"]["key_file"]):     # made 0600 by the provider's configure
                raise OSError(f"its key file {look['target']['key_file']} is not this account's alone (0600)")
            target = {**look["target"], "key_file": look["target"]["key_file"] if mac else _vision_key(host)}
            iconfig.set_config(db, target, time.time(), provider=VISION)
            from .instance import store
            with store.write(db):
                db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET "
                           "value=excluded.value", (VISION_SETUP_KEY, json.dumps(_vision_row(db), sort_keys=True)))
            configured = True
    except (OSError, ValueError, weights.WeightsError) as error:
        result = {"status": "needs attention", "state": None, "fix": "nsf setup",
                  "detail": f"{label} could not be set up: {type(error).__name__}: {error}"}
        progress.end(result)
        _service_step(report, VISION, result, ctx)
        return
    done = " (" + ", ".join(did) + ")" if did else ""
    later = VISION_MAC_LATER if mac else VISION_LATER
    if look["kept"]:
        detail = (f"{label} is installed, with the settings you made for it (kept; see them: nsf llm status "
                  f"--provider vision){done}; {later}")
    else:
        detail = f"{label} is set up{done}; {later}"
    result = {"status": "done" if did or configured else "already done", "detail": detail}
    progress.end(result)
    _service_step(report, VISION, {**result, "state": None}, ctx)


# ---- research on its own and idle unloading -------------------------------------------------------------------

def _autonomy_what(db) -> str:
    from .webcortex import autonomy
    searches = autonomy.policy(db)["autonomous_daily"]["searches"] if db is not None else \
        autonomy.DEFAULTS["autonomous_daily"]["searches"]
    return words("when idle, {agent} looks into open questions from your own records, ") + \
        f"at most {searches} searches a day"


def _autonomy(report, a, db, ctx):
    from .webcortex import autonomy, state
    off = "To stop this: nsf web autonomy disable"
    if "autonomy" not in ctx["wanted"]:
        now = db is not None and autonomy.enabled(db)
        _step(report, "autonomy", "skipped", f"{ctx['why']['autonomy']}: research on its own is left "
              f"{'on' if now else 'off'}" + ("" if now else " (to turn this on: nsf web autonomy enable)"), enabled=now)
        return
    web_off = ctx.get("web_off") or ("kept", "", WEB_ON)
    owner_off = db is not None and not _unreadable_row(db, "webcortex") and not state.get_config(db).autonomous \
        and _changed_by(db, "autonomous") not in (None, "owner:setup")
    if _unreadable_row(db, autonomy.META_KEY):      # never written over (review 7 M3)
        _unreadable(report, "autonomy", "budgets and thresholds of research on its own", "nsf web status",
                    f"set them again with {autonomy._repair('min_gain')} (that starts them again), then nsf setup")
    elif db is not None and autonomy.policy(db)["record"].get("disabled_at"):
        _step(report, "autonomy", "already done", "research on its own is kept off, as you chose (to turn this on: nsf "
              "web autonomy enable)", enabled=False)
    elif not ctx.get("web_on", True) and db is not None and autonomy.enabled(db):     # review 7 L2: true words
        _step(report, "autonomy", "already done", f"research on its own is switched on, but it does nothing while web "
              f"access is off{web_off[1]} ({web_off[2]}). {off}", enabled=False)
    elif db is not None and autonomy.enabled(db):
        _step(report, "autonomy", "already done", f"research on its own is on: {_autonomy_what(db)}. {off}",
              enabled=True)
    elif not ctx.get("web_on", True):        # never turned on while web access is off: the blocker is said first
        _step(report, "autonomy", "skipped", f"research on its own is kept off: web access is off{web_off[1]} "
              f"({web_off[2]}, then nsf web autonomy enable)" + (f"; research on its own is also off"
                                                                 f"{_why_off(db, 'autonomous')}" if owner_off else ""),
              enabled=False)
    elif owner_off:     # the switch's own log, as _turned_off: a repaired row has no record of the owner's off (review 8 A)
        _step(report, "autonomy", "already done", f"research on its own is kept off{_why_off(db, 'autonomous')} "
              "(to turn this on: nsf web autonomy enable)", enabled=False)
    elif a.dry_run:
        _step(report, "autonomy", "would do", f"turn on research on its own: {_autonomy_what(db)}")
    else:
        autonomy.enable(db, time.time(), by="owner:setup")
        _step(report, "autonomy", "done", f"research on its own is on: {_autonomy_what(db)}. {off}", enabled=True)


# ---- files in, results out (OMNIMIND: console/artifacts.py, artifacts/learn.py) -------------------------------------

UPLOAD, LEARNING, VIEW = "console_artifact_upload", "form_learning", "console_artifacts"
FILES_TARGET = {UPLOAD: True, LEARNING: "record"}
FILES_UPLOAD = words("you can hand files to {agent} from the console")
FILES_LEARNING = "the results you keep are remembered"
FILES_TRUST = "Hand over only files you trust."
FILES_UPLOAD_ON = f"{FILES_UPLOAD}. {FILES_TRUST} To stop this: nsf config --console-artifact-upload off"
FILES_LEARNING_ON = words("{agent} remembers which results you keep (to stop this: nsf config --form-learning off)")
SETUP_BY = "owner:setup"
DECLINED_BY = "owner:setup:declined"     # the owner left the step out (--without files), recorded in the individual
REPAIR_BY = "owner:setup:repair"         # setup put the owner's own value back over a damaged one: still the owner's
# The individual's settings row cannot be read at all (not JSON): every nsf command on it stops, so none repairs it
FILES_UNREADABLE = ("your individual's saved settings cannot be read (they are damaged), so setup leaves files in the "
                    "console as they are. No nsf command repairs settings that cannot be read; a checkpoint archive "
                    "taken before the damage holds the settings then in force")


def _files_look(db, back=False) -> dict:
    """What the files step finds, read only: {"todo": {setting: the value setup writes}, "by": {setting: who it is
    written as}, "free": [settings setup would turn on, the view aside], "now": {setting: value}, "kept": [settings
    kept as the owner set them], "declined": [those of them kept off because the owner left the step out],
    "put_back": [settings whose damaged value gets the owner's back], "upload"/"learning": the plain words for one
    that is not simply on, else None}.

    Each is decided on its own. One the owner set (the deletion log's last row of it is not setup's, and its "to" is
    the saved value) is left as it is, whatever its value; one the owner left out (DECLINED_BY) stays off unless
    `back` (--with files or --full: the owner bringing it back; never over a change made by hand). With the "Made
    and kept" view off, upload is not turned on. Form learning is never set to "apply" (the learner's examination is
    void: using what was learned stays the owner's choice). A damaged saved value whose last row is the owner's gets
    that row's value back; one with no row or setup's row gets setup's.

    "unreadable" is True when the settings row as a whole cannot be read (not JSON, or not a JSON object): nothing
    is decided then (every list and map empty), and the step needs attention (FILES_UNREADABLE)."""
    from .instance import store
    try:
        cfg = store.config(db) if db is not None else store.InstanceConfig()
        raw = json.loads(store._meta(db, "config")) if db is not None else {}
    except ValueError:
        return {"todo": {}, "by": {}, "free": [], "kept": [], "declined": [], "put_back": [], "upload": None,
                "learning": None, "now": {}, "unreadable": True}
    todo, by, free, kept, declined, put_back, state, now = {}, {}, [], [], [], [], {}, {}
    for name, target in FILES_TARGET.items():
        value = now[name] = getattr(cfg, name)
        bad = name in raw and not store.valid_setting(name, raw[name])
        last = store.last_setting_change(db, name) if db is not None else None
        who = None
        if last and "to" in last and last.get("by") != SETUP_BY:
            who = "declined" if last.get("by") == DECLINED_BY else "hand"
            if bad and store.valid_setting(name, last["to"]):
                value, todo[name], by[name] = last["to"], last["to"], DECLINED_BY if who == "declined" else REPAIR_BY
                put_back.append(name)
            elif bad or not store.same_setting(last["to"], value):
                who = None                   # a row that is not what is saved is no one's choice of it
        if who == "declined" and back:
            who = None
            todo.pop(name, None)
            by.pop(name, None)
            put_back = [n for n in put_back if n != name]
        if who is None and name == LEARNING and value == "apply":
            who = "hand"                     # never set by setup, so the owner chose it
        if who is not None and value != target:
            kept.append(name)
            if who == "declined":
                declined.append(name)
            state[name] = who
        elif value != target:
            free.append(name)
            todo[name], by[name] = target, SETUP_BY
    upload = learning = None
    if not cfg.console_artifacts:
        kept.insert(0, VIEW)
        if by.get(UPLOAD) == SETUP_BY:
            del todo[UPLOAD], by[UPLOAD]
        upload = ("the \"Made and kept\" view of the console is kept off, as you chose, so files cannot be handed in "
                  "there (to turn this on: nsf config --console-artifacts on, then nsf setup)")
    elif state.get(UPLOAD) == "hand":
        upload = words("handing files to {agent} from the console is kept off, as you chose (to turn this on: nsf "
                       "config --console-artifact-upload on)")
    elif state.get(UPLOAD) == "declined":
        upload = words("handing files to {agent} from the console is kept off: you left this out (to bring this back: "
                       "nsf setup --with files)")
    if state.get(LEARNING) == "hand" and (todo.get(LEARNING, now[LEARNING]) == "apply"):
        learning = words("{agent} remembers which results you keep and uses them when making new results, as you "
                         "chose (to only remember them: nsf config --form-learning record)")
    elif state.get(LEARNING) == "hand":
        learning = words("{agent} does not remember which results you keep, as you chose (to turn remembering on: nsf "
                         "config --form-learning record)")
    elif state.get(LEARNING) == "declined":
        learning = ("remembering which results you keep is kept off: you left this out (to bring this back: nsf "
                    "setup --with files)")
    for name in put_back:
        said = (f"the saved {name} ({raw[name]!r}) is damaged, so setup puts back the value you set: "
                + ((upload or FILES_UPLOAD_ON) if name == UPLOAD else (learning or FILES_LEARNING_ON)))
        upload, learning = (said, learning) if name == UPLOAD else (upload, said)
    return {"todo": todo, "by": by, "free": free, "kept": kept, "declined": declined, "put_back": put_back,
            "upload": upload, "learning": learning, "now": now, "unreadable": False}


def _files_said(look) -> str:
    """The step's words once it is done (or found done)."""
    if look["upload"] is None and look["learning"] is None:
        return f"{FILES_UPLOAD}, and {FILES_LEARNING}. {FILES_TRUST} To stop this: nsf config --console-artifact-upload off"
    return "; ".join([look["upload"] or FILES_UPLOAD_ON, look["learning"] or FILES_LEARNING_ON])


def _files_left(cfg) -> tuple[str, bool, bool]:
    """(the words, upload usable, form learning on) for a step that changes nothing because the owner left it out."""
    up, learn = cfg.console_artifacts and cfg.console_artifact_upload, cfg.form_learning != "off"
    return (words("handing files to {agent} from the console is left ") + f"{'on' if up else 'off'}, and remembering "
            f"which results you keep is left {'on' if learn else 'off'}"), up, learn


def _files(report, a, db, ctx):
    """files: upload from the console on, and the console's kept / dismissed / replaced buttons recorded (form
    learning "record"), as `nsf config` sets them, recorded as setup's (by "owner:setup"). The built-in default of an
    individual stays off; this step is the owner turning it on. Left out (--without files, or the record's), the
    decline is recorded in the individual too (DECLINED_BY, once, a stated row per setting setup would have turned
    on), so a later run that finds no usable record keeps both off; --with files and --full bring it back."""
    from .instance import store
    trust = f". {FILES_TRUST}"
    look = _files_look(db, back=bool(a.full or "files" in a.with_))
    if look["unreadable"]:              # left out or not: nothing can be read, decided or recorded
        _step(report, "files", "needs attention", FILES_UNREADABLE)
        return
    if "files" not in ctx["wanted"]:
        cfg = store.config(db) if db is not None else store.InstanceConfig()
        left, up, learn = _files_left(cfg)
        why = ctx["why"]["files"]
        if db is not None and not a.dry_run:
            free = _files_look(db)["free"]
            if free:
                store.set_config(db, {name: getattr(cfg, name) for name in free}, time.time(), by=DECLINED_BY,
                                 stated=free)
        _step(report, "files", "skipped", f"{why}: {left}"
              + ("" if (up and learn) or "nsf setup --with" in why else " (turn them on: nsf setup --with files)")
              + (trust if up else ""), upload=cfg.console_artifact_upload, form_learning=cfg.form_learning)
        return
    after = {**look["now"], **look["todo"]}
    extra = {"kept": look["kept"]}
    if not look["todo"] and look["declined"]:
        cfg = store.config(db)
        left, up, _ = _files_left(cfg)
        _step(report, "files", "skipped", f"left out as you chose (nsf setup --with files brings it back): {left}"
              + (trust if up else ""), upload=cfg.console_artifact_upload, form_learning=cfg.form_learning, **extra)
    elif not look["todo"]:
        _step(report, "files", "already done", _files_said(look), upload=after[UPLOAD],
              form_learning=after[LEARNING], **extra)
    elif a.dry_run:                       # nothing is written: the values as they are
        would = " and ".join(([] if look["by"].get(UPLOAD) != SETUP_BY else [words("let you hand files to {agent} from "
                                                                                    "the console")])
                             + ([] if look["by"].get(LEARNING) != SETUP_BY else ["remember which results you keep"]))
        # upload already on (and not setup's to write): said as on, so the line says to hand over only trusted files
        upload = look["upload"] or (FILES_UPLOAD_ON if look["now"][UPLOAD] is True and UPLOAD not in look["by"]
                                    else None)
        _step(report, "files", "would do", "; ".join(w for w in (would, upload, look["learning"]) if w)
              + (trust if look["by"].get(UPLOAD) == SETUP_BY else ""), upload=look["now"][UPLOAD],
              form_learning=look["now"][LEARNING], **extra)
    else:
        for who in sorted(set(look["by"].values())):
            names = [name for name, writer in look["by"].items() if writer == who]
            store.set_config(db, {name: look["todo"][name] for name in names}, time.time(), by=who)
        _step(report, "files", "done", _files_said(look), upload=after[UPLOAD], form_learning=after[LEARNING],
              **extra)


def _idle(report, a, db_path, ctx):
    """--idle: the suggested idle timeouts (resources.idle) for the parts of the included services that have one,
    set as `nsf resources idle --set` sets them; a timeout already set (by the owner or a run before) is kept."""
    from . import stack
    from .resources import idle
    services = idle._services()
    wanted = {}
    for name in ctx["included"]:
        for part in stack.STACK[name].parts:
            if services[part].suggested_minutes:
                wanted[part] = (name, services[part].suggested_minutes)
    if not wanted:
        _step(report, "idle", "skipped", f"{'--core' if a.core else 'no model server is included'}: nothing to "
              "unload")
        return
    policy = idle.Idle(db_path)
    current = policy.timeouts()
    todo = {part: minutes * 60.0 for part, (_, minutes) in wanted.items() if current.get(part) is None}
    by_minutes = {}
    for part, (name, minutes) in wanted.items():
        minutes = round((current.get(part) or minutes * 60.0) / 60)
        label = stack.STACK[name].label
        if label not in by_minutes.setdefault(minutes, []):
            by_minutes[minutes].append(label)
    said = ", ".join(f"{' and '.join(labels)} after {minutes} minutes"
                     for minutes, labels in sorted(by_minutes.items(), reverse=True))
    detail = (f"unused model servers are unloaded: {said}; each loads again when it is next used. Change it: nsf "
              "resources idle")
    if not todo:
        _step(report, "idle", "already done", detail)
    elif a.dry_run:
        _step(report, "idle", "would do", detail)
    else:
        policy.configure(todo)
        _step(report, "idle", "done", detail, timeouts=todo)


# ---- the wizard's questions -------------------------------------------------------------------------------------

def _default_db() -> Path:
    data_home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return data_home / "neuroscifi" / "individual.sqlite"


def _db_path(a, interactive) -> Path:
    """--db, else the setup record's, else $NSF_DB, else the usual place (asked in a terminal)."""
    from .stack.cli import read_record
    if a.db:
        return a.db.expanduser().absolute()
    found = read_record(setup_record_path())["db"]
    if found:
        return Path(found).expanduser().absolute()
    if os.environ.get("NSF_DB"):
        return Path(os.environ["NSF_DB"]).expanduser().absolute()
    default = _default_db()
    if not interactive:
        return default
    shown = str(default).replace(str(Path.home()), "~", 1)
    print(words("Everything {agent} learns and remembers is kept in one file, called your individual."))
    try:
        answer = ASK.line(f"Where should it be kept? Press Enter for the usual place ({shown}), or type another: ")
    except EOFError:
        answer = ""
    print()
    answer = answer.strip()
    if not answer:
        return default
    path = Path(answer).expanduser().absolute()
    return path / "individual.sqlite" if answer.endswith("/") or path.is_dir() else path


def _read_only(db_path, read, default):
    """`read(connection)` of the individual for the plan screen, through a read-only connection: before the owner's
    yes nothing is changed, not even the schema version an ordinary open brings up to date. `default` when there is
    no individual yet or it cannot be read."""
    if not db_path.is_file():
        return default
    try:
        db = sqlite3.connect(f"{db_path.as_uri()}?mode=ro", uri=True)
        try:
            return read(db)
        finally:
            db.close()
    except (sqlite3.Error, InstanceError, ValueError):
        return default


def _autonomy_now(db_path) -> tuple[bool, bool, str | None]:
    """(turned off by the owner, on, why web access is kept off (_why_off) or None while it is not) for the plan
    screen (read only)."""
    from .webcortex import autonomy
    return _read_only(db_path, lambda db: (bool(autonomy.policy(db)["record"].get("disabled_at")),
                                           autonomy.enabled(db),
                                           _why_off(db, "enabled") if "enabled" in _turned_off(db) else None),
                      (False, False, None))


# What runs where, said on the plan screen before anything is downloaded (v1 R-d; the installer's Prepare screen says
# the same). "What may leave": checked against the code (v1 R-d): research is the only default path out (search
# providers, webcortex/config.py `providers`, and the pages read, webcortex/net.py); a model elsewhere needs the owner's
# remote_allowed (inference/config.py), Pocket's Web Push needs --push (pocket/push.py), an action needs the owner's
# grant (nervous/); the model weights and images come only after the yes below.
WHAT_RUNS_WHERE = (
    "  On your machine: your individual and everything it remembers, the owner console, Pocket, and the services "
    "setup starts (the model included).",
    "  What may leave it: only web research. Its searches go to search engines and public catalogues (such as "
    "Wikipedia, arXiv and GitHub) and it reads the sites they find. Research on its own is on by default: decline it "
    "with --no-autonomy (or later nsf web autonomy disable); nsf web config --disable turns web access off. Nothing "
    "else leaves unless you turn it on (a model elsewhere, phone notifications, an action you allow).",
    "  Sleep is on for new individuals (23:00 to 06:00 local time). Turn it off with nsf sleep config --off.",
    "  Optional: each service (leave one out with --without NAME, or all with --core) and a Brave Search key.",
    "  Works right away: nsf check runs an example task on your machine, with no model, key, phone or service.")


def _plan_screen(a, ctx, db) -> tuple[list[str], list[dict]]:
    """The plan screen's lines and the services' looks (read only)."""
    from . import stack
    lines = ["This is what setup will do:", "",
             "  NeuroSciFi itself: your individual, the owner console and Pocket for your phones.",
             "      Setup: " + ("will check it." if ctx["db_path"].exists() else "will set it up.")]
    looks, run = [], {}
    search_left, search_why = _read_only(
        ctx["db_path"], lambda conn: (left := _search_left(conn, "enabled" not in _turned_off(conn)),
                                      _why_off(conn, "enabled" if left == "web_off" else "searxng_url")), (None, ""))
    for name in stack.NAMES:
        if name not in ctx["included"]:
            continue
        if name == "search" and search_left:        # decided before anything is started (_search_step)
            why = f"web access is off{search_why}" if search_left == "web_off" else \
                f"research does not use it{search_why}"
            look = {"service": name, "state": None, "status": "skipped", "download": 0, "weights": 0, "images": {},
                    "memory": 0, "now": stack.status(name, ctx["host"])["plain"],
                    "todo": f"leaves it as it is ({why})"}
        else:
            look = _look(name, ctx["host"], db, run)
        looks.append(look)
        lines += [f"  {_cap_first(stack.STACK[name].label)}: {stack.STACK[name].gives}.",
                  f"      Now: {look['now']}. Setup: {look['todo']}."]
        if look["status"] != "skipped":
            lines += _provider_lines(name)
    vision = {"download": 0, "check": 0}
    if ctx["vision"] == "full":                  # set up, never started (_vision)
        vision = _read_only(ctx["db_path"], lambda conn: _vision_look(a, ctx, conn, first=True), None) or \
            _vision_look(a, ctx, None, first=True)
        lines += [f"  {_cap_first(stack.STACK[VISION].label)}: {stack.STACK[VISION].gives}.",
                  f"      Now: {vision['now']}. Setup: {vision['todo']}.", *_provider_lines(VISION)]
    left = [stack.STACK[name].label for name in (*stack.NAMES, VISION)
            if name not in ctx["included"] and not (name == VISION and ctx["vision"] == "full")]
    if left:
        lines.append(f"  Left out ({'the core install' if a.core else 'as you chose'}): {', '.join(left)}"
                     " (nsf setup --with NAME brings one back, --full all).")
    if "autonomy" in ctx["wanted"]:
        kept_off, on, web_off = _autonomy_now(ctx["db_path"])
        lines.append(f"  Research on its own: {_autonomy_what(None)}.")
        lines.append("      Setup: " + ("keeps it off, as you chose." if kept_off else "nothing to do, it is on."
                                       if on else f"keeps it off: web access is off{web_off}." if web_off is not None
                                       else "will turn it on (you can turn it off at any time)."))
    if "files" in ctx["wanted"]:
        back = bool(a.full or "files" in a.with_)
        look = _read_only(ctx["db_path"], lambda conn: _files_look(conn, back), None) or _files_look(None)
        rest = [name for name, who in look["by"].items() if who == SETUP_BY]
        # the trust sentence where upload is on, or this run turns it on (ADR-083)
        up = look["todo"].get(UPLOAD) is True or (look["now"].get(UPLOAD) is True and VIEW not in look["kept"])
        lines.append(f"  Files in, results out: {FILES_UPLOAD}, and {FILES_LEARNING}." + (f" {FILES_TRUST}" if up
                                                                                           else ""))
        lines.append("      Setup: " + (
            "cannot read your individual's saved settings (they are damaged), so it leaves this part as it is; it "
            "will need attention." if look["unreadable"] else
            "keeps it off: you left it out (nsf setup --with files brings it back)." if look["declined"] and not rest
            and look["kept"] == look["declined"] else
            ("keeps what you set" + ("; it turns on the rest." if rest else ".")) if look["kept"] or look["put_back"] else
            "will turn it on (you can turn it off at any time)." if rest else "nothing to do, it is on."))
    images = {}
    for look in looks:
        images.update(look["images"])
    download = sum(look["weights"] for look in looks) + sum(images.values()) + vision["download"]   # an image once
    memory = sum(look["memory"] for look in looks)
    lines += ["", *WHAT_RUNS_WHERE, ""]
    lines.append(f"  To download: {_size(download)} from the internet." if download else "  Nothing to download.")
    if memory:
        free = None
        try:
            free = (ctx["host"].read_memory() or {}).get("available_bytes")
        except Exception:          # a measurement must never stop the plan
            pass
        to_load = sum(look["memory"] for look in looks if look["status"] == "would do")
        if to_load:
            lines.append(f"  Memory: all of them together hold {_size(memory)}. What setup starts now needs "
                         f"{_size(to_load)}" + (f"; {_size(free).removeprefix('about ')} is free." if free else "."))
        else:
            lines.append(f"  Memory: all of them together hold {_size(memory)}, and they are loaded already.")
    starts = any(look["status"] == "would do" for look in looks)
    # the one-time sha256 check of the weights already here (_bring_up), where it is due; no duration is guessed
    checks = any(look["state"] not in (None, "cannot_run") and stack.unverified(look["service"], ctx["host"])
                 for look in looks) or bool(vision["check"])
    also = "; it also checks the model files already here, once" if checks else ""
    if download:
        minutes = download / DOWNLOAD_RATE / 60 + 5
        took = "about an hour" if 55 <= minutes < 90 else f"about {round(minutes / 60)} hours" if minutes >= 90 \
            else f"about {max(10, round(minutes / 10) * 10)} minutes"
        lines.append(f"  Time: {took}, most of it the download{also}.")
    else:
        lines.append(f"  Time: {'a few minutes' if starts else 'about a minute'}{also}.")
    return lines, looks


def _second_units(name, first) -> list:
    """The built providers beside `first` that run with it, each its own program: on a Mac, `voice` is speech
    recognition (the first) and speech synthesis (MS-22). Nothing for any other service."""
    from . import machine
    if name != "voice":
        return []
    try:
        every = machine.current().providers.for_service(name)
    except (machine.NotOnThisMachine, OSError, ValueError, AttributeError):
        return []
    return [p for p in every if p.id == "kokoro-tts-cpu-mps" and p.built and not p.containers and first.id != p.id]


def _provider_lines(name) -> list[str]:
    """The plan screen's lines of the provider that serves `name` here (machine/, MS-18b), by the one rule
    `nsf services` uses (stack.provider: available here): what runs and its licence, what it needs first, what it
    cannot promise, and that setup does not move to another runtime on its own (owner decision D23). None for today's
    containers without such data (Linux), nor where no provider is available (the service's own line says why)."""
    found = _served_here(name)
    if not found.ok:
        return []
    first, lines = found.provider, []
    for k, one in enumerate((first, *_second_units(name, first))):
        if not one.containers:
            lines.append(f"      {'Runs on' if k == 0 else 'Also runs'}: {one.runtime} (licence: {one.licence}).")
        for need in one.prerequisites:
            lines.append(f"      Needs first: {need.what}" + ("" if need.pinned else ", its current version (not pinned)")
                         + (", which asks for an administrator's password" if need.admin else "")
                         + f". Licence: {need.licence}.")
        lines += [f"      Limitation: {text}." for text in one.limitations]
    if found.others and lines:
        lines.append("      If it does not work here, setup says why and leaves it out; it never moves to another "
                     "way of running it on its own.")
        lines += _other_ways(name, first)
    return lines


def _other_ways(name, first) -> list[str]:
    """The plan's line for each other built way of running the local model on a Mac, with the setup choice that
    takes it (--model-provider): never taken on setup's own (owner decision D23)."""
    from . import machine
    if name != "model":
        return []
    try:
        every = machine.current().providers.for_service(name)
    except (machine.NotOnThisMachine, OSError, ValueError, AttributeError):
        return []
    return [f"      Another way to run it, only if you choose it: {MODEL_PROVIDERS[p.id]} (nsf setup --with model "
            f"--model-provider {p.id})." for p in every if p.built and not p.containers and p.id != first.id
            and p.id in MODEL_PROVIDERS]


def _ask_plan(a, ctx) -> bool:
    """The plan screen and its one question; True to go ahead."""
    db = str(ctx["db_path"]) if ctx["db_path"].exists() else None
    lines, _ = _plan_screen(a, ctx, db)
    print("\n".join(lines) + "\n", flush=True)
    try:
        answer = ASK.line("Continue? [Y/n] ")
    except EOFError:
        return False
    return answer.strip().lower() in ("", "y", "yes")


def _ask_brave(a) -> str | None:
    """The Brave key question, only when no key is stored and no --brave-key-* option was given; Enter skips."""
    from .webcortex.providers import keys
    if a.brave_key_file or a.brave_key_stdin or keys.key_state("brave")["key"] == "configured":
        return None
    print("\nOptional: a Brave Search API key lets research also search with Brave.")
    try:
        text = ASK.secret("Paste it and press Enter (it is not shown), or just press Enter to skip: ")
    except EOFError:
        return None
    if not text.strip():
        return None
    try:
        return keys.normalise_key(text)
    except keys.KeyProblem as exc:
        print(f"That is not a Brave key ({exc.detail}); it was not stored. Add it later with: nsf web provider "
              "set-key brave --stdin")
        return None


# ---- the run ---------------------------------------------------------------------------------------------------

def _q(path) -> str:
    return shlex.quote(str(path))


def _next(report, a, paths, cert_names, fingerprint):
    # A still-valid certificate can list last week's address. Never bind to a stale SAN.
    lan = next(step["lan_addresses"] for step in report["steps"] if step["step"] == "pocket_tls")
    ips = [n for n in lan if n in cert_names and _is_ip(n) and n not in ("127.0.0.1", "::1")]
    bind = a.bind or next((n for n in ips if ":" not in n), ips[0] if ips else "127.0.0.1")
    setup_port = a.port - 1 if a.setup_port is None else a.setup_port
    db = str(paths["db"])
    serve = ["pocket", "serve", "--bind", bind, "--port", str(a.port), "--cert", str(paths["tls"] / "fullchain.pem"),
             "--key", str(paths["tls"] / "privkey.pem"), "--db", str(paths["pocket_db"]), "--instance-db", db]
    serve += ["--push-key", str(paths["push_key"])] if a.push else []
    # only the certificate's names and addresses in Host (421 otherwise): a page elsewhere cannot reach the bridge or
    # its setup page through DNS rebinding
    for name in cert_names:
        serve += ["--allowed-host", f"[{name}]" if ":" in name else name]
    serve += ["--setup-port", str(setup_port), "--ca-file", str(paths["ca_der"])] if setup_port else []
    services = [{"name": "research", "what": "research worker", "argv": ["web", "work", "--db", db]},
                {"name": "console", "what": "owner console (open the URL written to the file, on this computer)",
                 "argv": ["console", "--db", db, "--url-file", str(paths["console_url"]),
                          "--pocket-db", str(paths["pocket_db"])]},
                {"name": "pocket", "what": "Pocket bridge", "argv": serve}]
    commands = [{"what": s["what"], "command": "nsf " + shlex.join(s["argv"])} for s in services]
    host = f"[{bind}]" if ":" in bind else bind
    urls = [f"https://{host}:{a.port}/neurosf"]
    report["next"] = {"start": "nsf start", "add_phone": "nsf add-phone", "commands": commands, "phone": {
        "urls": urls, "setup_url": f"http://{host}:{setup_port}/neurosf/setup" if setup_port else None,
        "ca_file": str(paths["ca_der"]), "ca_file_pem": str(paths["ca_pem"]), "ca_sha256": fingerprint,
        "text": "Choose Add a device in the console. Scan the QR code or open the setup address in a browser."}}
    if bind == "127.0.0.1" and not a.bind:
        report["next"]["note"] = ("Pocket is local only. The current network address is outside the saved "
                                  "certificate. Reconnect to the original network and run nsf setup again." if lan else
                                  "No LAN address was found. Connect to your private network and run nsf setup again.")
    record = {"version": 2, "db": db, "pocket_db": str(paths["pocket_db"]),
              "console_url_file": str(paths["console_url"]), "services": services, "profile": report["profile"],
              "stack": list(report["stack"]), "on_demand": list(report["on_demand"]), "without": list(report["without"])}
    chosen = _chosen_providers([*report["stack"], *report["on_demand"]])
    if chosen:                     # written only when a service runs other than as today's containers (never on Linux)
        record["providers"] = chosen
    report["record"] = str(setup_record_path())
    if not a.dry_run:
        _write_record(setup_record_path(), record)


def _write_record(path: Path, record: dict):
    """Write the setup record (0600, atomically, through a new temporary file of our own); an identical record is left
    untouched. `nsf start` runs the commands in it, so its folder must be ours and closed to others. It keeps the
    version and commit of the app that wrote it ("app", setup_record.app_identity)."""
    import stat
    import tempfile
    from . import setup_record
    record = {**record, "app": setup_record.app_identity()}
    data = (json.dumps(record, indent=2, sort_keys=True) + "\n").encode()
    try:
        if path.read_bytes() == data:
            return
    except OSError:
        pass
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    info = os.lstat(path.parent)
    if stat.S_ISDIR(info.st_mode) and info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) & 0o022:
        os.chmod(path.parent, stat.S_IMODE(info.st_mode) & ~0o022)    # our own folder, left group-writable by a umask
        info = os.lstat(path.parent)
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or stat.S_IMODE(info.st_mode) & 0o022:
        raise OSError(f"{path.parent} must be a folder of this user that others cannot write")
    fd, temp = tempfile.mkstemp(dir=path.parent, prefix=".setup.", suffix=".tmp")   # O_EXCL, 0600
    try:
        with os.fdopen(fd, "wb") as out:
            out.write(data)
        os.replace(temp, path)
    finally:
        try:
            os.unlink(temp)
        except FileNotFoundError:
            pass


def _is_ip(text) -> bool:
    import ipaddress
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def _context(a) -> dict:
    """The run's choices: the services it includes, why each other part is left out, and the parts of the
    individual's own settings it turns on. A later run keeps what the setup record (version 2) chose, the core
    install and the parts left out, unless --full (everything back), --with NAME (one back), --core or --without
    say otherwise; a record of an earlier version chose nothing."""
    from . import stack
    from .stack.cli import read_record
    _choose_model_provider(a)
    found = read_record(setup_record_path())
    flag_core = a.core
    chosen = found["version"] == 2 and not found.get("problem")
    recorded = [name for name in (found["without"] or ()) if name in WITHOUT] if chosen else []
    back = set(a.with_)
    for name in back & set(a.without):
        raise SetupError(f"--with {name} and --without {name} do not go together")
    if a.full:
        core, kept = False, []
    elif a.core:                   # --with NAME brings back its step of the core install (the model and memory are
        core, kept = True, recorded    # configured when they answer); no service is started
    else:
        core, kept = chosen and found["profile"] == "core", recorded
        if core and back & {*stack.NAMES, VISION}:   # one service added to a core install: the others stay left out
            core, kept = False, sorted(set(kept) | ({*stack.NAMES, VISION} - back))
    kept = [name for name in kept if name not in back]
    flags = {"model": "--no-model" if a.no_model else None, "memory": "--no-memory" if a.no_memory else None,
             "autonomy": "--no-autonomy" if a.no_autonomy else None}
    why = {}                       # a part left out: its step is skipped
    for name in WITHOUT:
        if name in a.without:
            why[name] = f"--without {name}"
        elif flags.get(name):
            if name in back:
                raise SetupError(f"--with {name} and {flags[name]} do not go together")
            why[name] = flags[name]
        elif name in kept and not (core and name in ("model", "memory")):
            # a core install configures the model and memory when they answer, as it always did: only this run's
            # --without (or --no-model, --no-memory) skips that, not a service left out of an earlier full install
            why[name] = f"left out as you chose (nsf setup --with {name} brings it back)"
    a.core = core
    a.no_model, a.no_memory = "model" in why, "memory" in why
    a.skip_why = dict(why)
    # recorded: later runs keep them out (a core install still records the model and memory left out before)
    without = [name for name in WITHOUT if name in why or (core and name in kept)]
    left_out = [name for name in (*stack.NAMES, VISION) if name in why]
    # the vision model: set up with the full install ("full"), left as it is by the core install ("core"), or left out
    vision = None if VISION in why else "core" if core else "full"
    if core:                       # the model and memory are still configured when they answer
        said = "--core: not part of the core install" if flag_core else "not part of the core install you chose"
        for name in ("search", "voice", VISION):
            if name not in why:
                served = _served_here(name)
                why[name] = f"{said} (nsf setup --full adds it, or nsf setup --with {name})" if served.ok \
                    else f"{said}: {served.detail}"
    included = [] if core else [name for name in stack.NAMES if name not in why]
    host = stack_host() if included or vision == "full" else None
    if host is not None:
        host.has_record = True     # this run writes the record: a missing download's fix is `nsf setup --yes`
    return {"included": included, "wanted": [name for name in ("autonomy", "files") if name not in why], "why": why,
            "without": without, "left_out": [] if core else left_out, "consent": bool(a.yes), "vision": vision,
            "host": host, "brave": None, "place": None, "record_problem": found.get("problem")}


def _ask_place(ctx) -> str | None:
    """The optional question of letting the agent act, only while no grant is in force: the folder typed, "" when
    Enter skips it, None when it is not asked. Nothing is written here; the "actions" step grants the folder."""
    now = time.time()
    if _read_only(ctx["db_path"], lambda db: db.execute(
            "SELECT count(*) FROM nervous_grants WHERE revoked_at IS NULL AND (expires_at IS NULL OR expires_at > ?)",
            (now,)).fetchone()[0], 0):
        return None
    print(words("\nOptional: {agent} can also do things for you, but only in places you allow."))
    print(words("Allowing a folder lets {agent} create, rename, move and change files inside that folder when you "
                "ask, and move files to that folder's own trash; nothing outside the folder, and nothing sent out of "
                "your machine."))
    print("You can see what was done with nsf nervous status, and stop all of it at once with nsf nervous stop.")
    try:
        answer = ASK.line("Type a folder to allow, or just press Enter to skip: ")
    except EOFError:
        return ""
    return answer.strip()


def _actions(report, db, folder):
    """The folder typed at `_ask_place`, granted for files up to `persistent` by the owner's grant writer (by
    "owner_setup"), or skipped. A folder the grant writer refuses (the home folder, a folder holding it, a system
    folder, the individual's own files, a path that is not a folder) needs attention, with the plain reason."""
    from .instance.errors import ValidationError
    later = "nsf nervous grant files FOLDER --up-to persistent"
    if not folder:
        _step(report, "actions", "skipped", "no folder is allowed, so nothing acts (to allow one later: " + later
              + ")")
        return
    from .nervous import grants
    try:
        grant_id = grants.grant(db, {"environment": "files", "scope_kind": "path_prefix", "scope_value": folder,
                                     "risk_max": "persistent"}, time.time(), by="owner_setup")
    except ValidationError as exc:
        _step(report, "actions", "needs attention", f"{folder} was not allowed: {exc}. Nothing was allowed",
              fix=later)
        return
    (shown,) = db.execute("SELECT scope_value FROM nervous_grants WHERE id=?", (grant_id,)).fetchone()
    _step(report, "actions", "done", f"{shown} is allowed, up to lasting changes, when you ask (see: nsf nervous "
          "status; stop everything: nsf nervous stop)", grant=grant_id)


def _choose_model_provider(a) -> None:
    """--model-provider: the person's choice of how a Mac runs the local model (owner decision D23: setup never moves
    to another provider on its own, so only this choice does). Made for this run first (the plan shows it), and
    written by _run (_keep_model_provider) unless --dry-run. Refused on a computer whose providers offer no choice."""
    if not getattr(a, "model_provider", None):
        return
    from . import machine
    try:
        providers = machine.current().providers
    except machine.NotOnThisMachine as refused:
        raise SetupError(f"--model-provider: {refused}") from None
    choose = getattr(providers, "choose", None)
    if choose is None:
        raise SetupError("--model-provider chooses how a Mac runs the local model; this computer runs it in its "
                         "container (deploy/vllm)")
    why = choose("model", a.model_provider)
    if why:
        raise SetupError(f"--model-provider {a.model_provider}: {why}")


def _keep_model_provider(a, report) -> None:
    if not getattr(a, "model_provider", None):
        return
    from . import machine
    runtime = MODEL_PROVIDERS[a.model_provider]
    if a.dry_run:
        _step(report, "model provider", "would do", f"run the local model through {a.model_provider} ({runtime})")
        return
    machine.current().providers.keep("model")
    other = next(p for p in MODEL_PROVIDERS if p != a.model_provider)
    _step(report, "model provider", "done", f"the local model runs through {a.model_provider}, as you chose "
          f"({runtime}); to go back: nsf setup --with model --model-provider {other}")


def _run(a, report, ctx):
    from .instance import store
    from .pocket import tls
    db_path = ctx["db_path"]
    config_home = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    pocket_dir = (a.pocket_dir or config_home / "neuroscifi" / "pocket").expanduser().absolute()
    paths = {"db": db_path, "ca_dir": (a.ca_dir or tls.DEFAULT_CA_DIR).expanduser().absolute(),
             "tls": pocket_dir / "tls", "ca_der": pocket_dir / "neuroscifi-ca.crt",
             "ca_pem": pocket_dir / "neuroscifi-ca.pem", "push_key": pocket_dir / "vapid.pem",
             "pocket_db": (a.pocket_db or db_path.with_name(db_path.stem + ".pocket.sqlite")).expanduser().absolute(),
             "console_url": db_path.with_name(db_path.stem + ".console.url")}
    report["db"] = str(db_path)
    report["paths"] = {k: str(v) for k, v in paths.items()}
    current = "individual"
    try:
        _keep_model_provider(a, report)
        _individual(report, a, db_path)
        db = store.open_existing(db_path) if db_path.exists() else None
        try:
            current = "web"
            _web(report, a, db, ctx)
            current = "pocket_tls"
            if not a.dry_run:
                pocket_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
            names = _tls(report, a, paths["ca_dir"], paths["tls"])
            current = "ca_export"
            fingerprint = _export_ca(report, a, paths["ca_dir"], pocket_dir)
            current = "search"
            _search_step(report, a, db, ctx)
            current = "model"
            _configured_step(report, a, db, "model", ctx, _model)
            current = "memory"
            _configured_step(report, a, db, "memory", ctx, _memory)
            current = "voice"
            _stack_step(report, a, "voice", ctx)
            current = VISION
            _vision(report, a, db, ctx)
            current = "brave"
            _brave(report, a, db, ctx["brave"])
            current = "push"
            _push(report, a, paths["push_key"])
            current = "autonomy"
            _autonomy(report, a, db, ctx)
            current = "files"
            _files(report, a, db, ctx)
            if ctx["place"] is not None:
                current = "actions"
                _actions(report, db, ctx["place"])
            if a.idle:
                current = "idle"
                _idle(report, a, db_path, ctx)
        finally:
            if db is not None:
                db.close()
    except (InstanceError, OSError, sqlite3.Error, tls.TLSError) as exc:
        raise SetupError(f"{current}: {exc}") from None
    from . import stack
    report["idle_hint"] = not a.idle and any(stack.STACK[name].gpu for name in ctx["included"])
    _next(report, a, paths, names, fingerprint)


def _print_human(report):
    print(f"nsf setup{' --dry-run' if report['dry_run'] else ''}: {report.get('db', '')}")
    for i, step in enumerate(report["steps"], 1):
        print(f"  {i:>2}. {step['step']:<11} {step['status']:<16}{step['detail']}")
        if step.get("note"):
            print(f"      {step['note']}")
        for warning in step.get("warnings") or ():
            print(f"      warning: {warning}")
    nxt = report.get("next")
    if not nxt:
        return
    attention = [step for step in report["steps"] if step["status"] == "needs attention"]
    if report["dry_run"]:
        print("\nNothing was changed (--dry-run)." + (" These parts would need attention:" if attention else ""))
    elif attention:
        print("\nNeuroSciFi is set up, and you can start it now. These parts need attention:")
    else:
        print("\nNeuroSciFi is set up.", end="")
    host_wide = _host_wide(report, attention)
    for step in attention:
        if host_wide and step["step"] in host_wide["steps"]:
            continue
        print(f"  {step['step']:<9} {step['detail']}")
        if step.get("fix"):
            print(f"            Run: {step['fix']}")
    if host_wide:
        print(f"  {_cap_first(host_wide['labels'])}: {host_wide['detail']}.")
        print(f"            {host_wide['fix']}")
        print("            Or set NeuroSciFi up without them: nsf setup --core")
    print(" Next:" if not attention and not report["dry_run"] else "Next:")
    print("  1. Start it:     nsf start")
    print("                   (runs the research worker, the owner console and Pocket, and opens the console)")
    print('  2. Pair a phone, tablet or computer. In the console choose "Add a device" (or run nsf add-phone).')
    print("     Scan the QR codes or open the addresses in a browser on the same private network.")
    if nxt.get("note"):
        print(f"  Note: {nxt['note']}.")
    if report.get("idle_hint"):
        print(words("  The model servers stay loaded while {agent} is idle. To unload them when they are not used:"))
        print("                   nsf setup --idle")
    print("\nTo run the services separately (for example as system services), use these commands:")
    for item in nxt["commands"]:
        print(f"  {item['what']}:\n    {item['command']}")


HOST_WIDE = {"no_docker": "Install Docker, then run: nsf setup",
             "docker_denied": "Run: sudo usermod -aG docker $USER   (then log out and in again, and run: nsf setup)",
             "docker_down": "Run: sudo systemctl start docker   (then: nsf setup)"}


def _host_wide(report, attention) -> dict | None:
    """When one reason of this computer (no Docker, Docker closed to this account, or not running) stops every
    included stack service (and the vision model, when it is set up here), one fix for all of them: {"steps",
    "labels", "detail", "fix"}; None otherwise (a reason of one service, such as no GPU, memory or disk, keeps its own
    `nsf setup --without NAME`)."""
    from . import stack
    included = list(report.get("stack") or ()) + list(report.get("on_demand") or ())
    steps = {step["step"]: step for step in attention if step["step"] in included}
    reasons = {step.get("reason") for step in steps.values()}
    if len(included) < 2 or set(steps) != set(included) or len(reasons) != 1 or not reasons <= set(HOST_WIDE):
        return None
    reason = reasons.pop()
    first = steps[included[0]]["detail"]
    detail = first.split(": ", 1)[1] if ": " in first else first
    return {"steps": set(steps), "labels": _and_words([stack.STACK[name].label for name in included]),
            "detail": detail, "fix": HOST_WIDE[reason]}


def _and_words(words) -> str:
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _main(a):
    from . import stack
    # What setup creates must not be writable by others, whatever the account's umask: with Ubuntu's usual 002, the
    # folders that mkdir(parents=True) makes would be group-writable, and the record's own check would then refuse them.
    os.umask(os.umask(0o077) | 0o022)
    try:
        ctx = _context(a)
    except SetupError as exc:
        print(f"nsf setup: {exc}", file=sys.stderr)
        return 2
    report = {"ok": True, "dry_run": bool(a.dry_run), "steps": [], "profile": "core" if a.core else "full",
              "stack": ctx["included"], "on_demand": [VISION] if ctx["vision"] == "full" else [],
              "without": ctx["without"]}
    if ctx["record_problem"]:
        report["record_problem"] = ctx["record_problem"]
        print(f"nsf setup: {ctx['record_problem']}; what it chose is not kept", file=sys.stderr)
    interactive = not (a.yes or a.json or a.dry_run) and _tty()
    tty = sys.stdout.isatty() if not a.json else sys.stderr.isatty()
    ctx["progress"] = _Progress(sys.stderr if a.json else sys.stdout, tty)
    try:
        ctx["db_path"] = _db_path(a, interactive)
        if interactive:
            if not _ask_plan(a, ctx):
                print("Setup stopped. Nothing was changed.")
                return 0
            ctx["consent"] = True
            ctx["brave"] = _ask_brave(a)
            ctx["place"] = _ask_place(ctx)
            print(flush=True)
        _run(a, report, ctx)
    except SetupError as exc:
        report.update(ok=False, error=str(exc), complete=False)
        if a.json:
            print(json.dumps(report, indent=2, sort_keys=True))
        print(f"nsf setup: {exc}", file=sys.stderr)
        return 2
    except stack.WeightsError as exc:      # never expected outside a service's step; said plainly all the same
        report.update(ok=False, error=str(exc), complete=False)
        print(f"nsf setup: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:              # at a question or during a download: one line, what is done is kept
        print("\nnsf setup: stopped (Ctrl-C). What was done is kept, and a download continues where it stopped "
              "when you run nsf setup again.", file=sys.stderr, flush=True)
        return 130
    report["complete"] = not any(step["status"] == "needs attention" for step in report["steps"])
    if a.json:
        print(json.dumps(report, indent=2, sort_keys=True, default=str))
    else:
        _print_human(report)
    return 0 if report["complete"] else 3


# ---- the Allowed places page (Day 1 package 5, item 6) ---------------------------------------------------------------
# The console's page reaches the grant writer only through these owner functions (console/server.py names nothing of
# the action system). A folder is named by its place inside the home folder, chosen from what `place_folders` showed;
# every rule is checked again here when it is allowed, whatever the page sent: inside the home folder and never the
# home folder itself, no hidden folder on the way, symlinks resolved before the check and again at the moment of
# writing, and the grant writer's own refusals (the app's data, keys, system folders). Two reaches, never removal for
# good (that stays a command); four times, "a week" first.
PLACE_REACH = {"look": "observe", "change": "persistent"}
PLACE_REACH_WORDS = {"observe": "Look only", "persistent": "Change files (what is removed goes to the trash)"}
PLACE_RUN_WORDS = "Change files and run a script there when you ask (what is removed goes to the trash)"   # O-9
PLACE_UNTIL = ("week", "hour", "today", "removed")
PLACE_USUAL = ("Documents", "Downloads", "Desktop", "Pictures", "Music", "Videos")
PLACE_SHOWN = 200                   # sub-folders listed at most, by name


def _home() -> str:
    return os.path.realpath(os.path.expanduser("~"))


def place_folder(rel, roots=()) -> str:
    """The real folder of `rel` (a path inside the home folder, as `place_folders` gives it), or ValidationError with the
    plain reason. Symlinks are resolved first; the result is checked, not the words. `roots` (the protected folders,
    `_protected`): a folder that is one, lies inside one or holds one is refused here too (security review, low: a link
    to the data folder was offered, then refused when allowed)."""
    from .instance.errors import ValidationError
    if not isinstance(rel, str) or not 0 < len(rel) <= 400 or "\x00" in rel or os.path.isabs(rel):
        raise ValidationError("choose a folder from the list")
    home = _home()
    real = os.path.realpath(os.path.join(home, rel))
    inside = os.path.relpath(real, home)
    if real == home or inside == os.curdir:
        raise ValidationError("your whole home folder cannot be allowed; choose a folder inside it")
    if inside.startswith(os.pardir) or os.path.isabs(inside):
        raise ValidationError("that folder leads outside your home folder")
    if any(part.startswith(".") for part in inside.split(os.sep)):
        raise ValidationError("hidden folders cannot be allowed here")
    if not os.path.isdir(real):
        raise ValidationError("that folder is not there any more")
    if any(real == r or real.startswith(r.rstrip(os.sep) + os.sep) or r.startswith(real + os.sep) for r in roots):
        raise ValidationError("that folder is, or holds, NeuroSciFi's own program or data, your start-up settings or "
                              "your keys; it cannot be allowed")
    return real


def _protected(db=None) -> tuple:
    from .nervous import grants
    return grants.protected(db) if db is not None else grants.home_protected()


def place_folders(rel=None, db=None) -> dict:
    """What the page shows to choose from: with no `rel`, the usual folders that exist; with one, its sub-folders that
    could be allowed (none hidden, none leading outside the home folder), by name, at most PLACE_SHOWN."""
    home, roots = _home(), _protected(db)
    if rel is None:
        found = [{"name": n, "rel": n} for n in PLACE_USUAL if _allowable(n, roots)]
        return {"at": None, "folders": found}
    real = place_folder(rel)
    try:
        names = sorted(e.name for e in os.scandir(real) if not e.name.startswith(".") and e.is_dir())
    except OSError:
        names = []
    inside = os.path.relpath(real, home)
    found = [{"name": n, "rel": os.path.join(inside, n)} for n in names if _allowable(os.path.join(inside, n), roots)]
    return {"at": {"name": os.path.basename(real), "rel": inside, "shown": "~/" + inside.replace(os.sep, "/")},
            "folders": found[:PLACE_SHOWN], "more": max(0, len(found) - PLACE_SHOWN)}


def _allowable(rel, roots=()) -> bool:
    from .instance.errors import ValidationError
    try:
        place_folder(rel, roots)
    except ValidationError:
        return False
    return True


def place_until(choice, now) -> float | None:
    """When a grant chosen on the page ends: in an hour, at the end of today (local time), in a week, or never (None:
    until it is removed)."""
    from .instance.errors import ValidationError
    if not isinstance(choice, str) or choice not in PLACE_UNTIL:       # a list once gave a 500
        raise ValidationError("choose how long: an hour, today, a week or until you remove it")
    if choice == "removed":
        return None
    if choice == "today":
        day = time.localtime(now)
        end = time.mktime((day.tm_year, day.tm_mon, day.tm_mday + 1, 0, 0, 0, 0, 0, -1))
        return end if end > now + 60 else now + 3600
    return now + (3600 if choice == "hour" else 7 * 86400)


def places_allowed(db, now) -> list:
    """The folders allowed now (live files grants, wherever they were made): id, folder as shown, reach, until."""
    from .nervous import grants
    home = _home()
    out = []
    for g in grants.live_folders(db, now):
        folder = g["folder"]
        shown = "~/" + os.path.relpath(folder, home) if folder.startswith(home + os.sep) else folder
        changes = g["risk_max"] in ("persistent", "irreversible")
        out.append({"id": g["id"], "folder": shown, "name": os.path.basename(folder),
                    "reach": PLACE_RUN_WORDS if g["run"] and g["risk_max"] == "persistent" else
                    PLACE_REACH_WORDS.get(g["risk_max"], g["risk_max"]), "until": g["expires_at"],
                    "run": g["run"], "offer_run": changes and not g["run"]})    # O-9: offered, never given in silence
    return out


def place_allow(db, rel, reach, until, now) -> dict:
    """Allow the folder `rel` (place_folder) with `reach` (PLACE_REACH) until `until` (PLACE_UNTIL), by
    "owner_console". The folder is resolved and checked again inside the write, at the moment it is written."""
    from .instance.errors import ValidationError
    from .nervous import grants
    if not isinstance(reach, str) or reach not in PLACE_REACH:          # a list once gave a 500
        raise ValidationError("choose how far: look only, or change files")
    from .instance import store
    expires = place_until(until, now)
    place_folder(rel)
    with store.write(db):                        # checked again inside the write: a link changed meanwhile is refused
        real = place_folder(rel)
        spec = {"environment": "files", "scope_kind": "path_prefix", "scope_value": real,
                "risk_max": PLACE_REACH[reach]} | ({"expires_at": expires} if expires is not None else {}) | \
            ({"run": 1} if reach == "change" else {})      # decision O-9: changing files there runs what is asked
        same = [g["id"] for g in grants.live_folders(db, now) if g["folder"] == real]
        grant_id = grants.grant(db, spec, now, by="owner_console")
        for old in same:            # allowed again (a second press, another reach): one folder, one allowance
            grants.revoke(db, old, now, by="owner_console")
        (stored,) = db.execute("SELECT scope_value FROM nervous_grants WHERE id=?", (grant_id,)).fetchone()
        if stored != real or place_folder(rel) != real:
            raise ValidationError("that folder changed while it was being allowed; nothing was allowed")
    return next(p for p in places_allowed(db, now) if p["id"] == grant_id)


def place_run(db, grant_id, now) -> dict:
    """Decision O-9: a folder allowed to change files before runs a script there when asked too, once the person
    chooses it on the page: the same folder, reach and time, by "owner_console"; the old allowance ends."""
    from .instance import store
    from .instance.errors import ValidationError
    from .nervous import grants
    with store.write(db):
        old = next((g for g in grants.live_folders(db, now) if g["id"] == grant_id), None)
        if old is None or old["run"] or old["risk_max"] not in ("persistent", "irreversible"):
            raise ValidationError("that folder is not one where files may be changed without running a script")
        (detail,) = db.execute("SELECT detail FROM nervous_grants WHERE id=?", (grant_id,)).fetchone()
        spec = {"environment": "files", "scope_kind": "path_prefix", "scope_value": old["folder"],
                "risk_max": old["risk_max"], "run": 1} | \
            ({"expires_at": old["expires_at"]} if old["expires_at"] is not None else {}) | \
            ({"trash": 0} if json.loads(detail or "{}").get("trash") == 0 else {})
        new = grants.grant(db, spec, now, by="owner_console")
        grants.revoke(db, grant_id, now, by="owner_console")
    return next(p for p in places_allowed(db, now) if p["id"] == new)


def place_remove(db, grant_id, now) -> None:
    """Remove an allowed folder at once (a running action's next step finds it gone), by "owner_console"."""
    from .instance.errors import ValidationError
    from .nervous import grants
    live = grants.live_folders(db, now)
    folder = next((g["folder"] for g in live if g["id"] == grant_id), None)
    if folder is None:
        raise ValidationError("that folder is not allowed now")
    for g in live:                  # every allowance of that folder, wherever it was made: removed means not allowed
        if g["folder"] == folder:
            grants.revoke(db, g["id"], now, by="owner_console")
