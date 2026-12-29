"""The five-night run, seen from outside: what must be there before it, what one night left behind, and what five nights
come to. docs/continual/FIVE_NIGHTS.md says how the tools of scripts/continual/ use it.

Standard library and this package only. It starts nothing, asks the product nothing and writes nothing but copies: a
profile is read from a copy made by snapshot.py, and `guard` refuses the account's own profile before anything of it is
opened. A time that was not read from this machine's clock makes everything built on it `simulated`, and verdicts.py
gives no live verdict on that.
"""
from __future__ import annotations

import hashlib
import json
import os
import pwd
import re
import shutil
import sqlite3
import stat
import time
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import snapshot
from .checkers.tree import canonical
from .verdicts import LABELS, SCRIPTED_MODELS, Criterion, Evidence, EvidenceRefused, Verdict, decide

VERSION = 1
NIGHTS = 5
RESTART_AFTER = 3               # the one restart lies between this window and the next
EVIDENCE_AFTER = 1800.0         # seconds from a window's end to the reading of its evidence
SLACK = 300.0                   # seconds a planned request, or a clock, may be off
FRESH = 120.0                   # seconds after which a worker's heartbeat says nothing
MIN_FREE = 10 * 2**30           # bytes free beside the profile (a number of this tool, not of the registration)
MIN_PLACES = 3                  # two projects to learn in and a third to transfer to
MIN_HOME = 3                    # verified requests a procedure is learned from
DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
REST_ON = {"enabled": True, "idle": True, "observe": True, "scripted": True, "method_changes": True}
SETTING_ROWS = ("config", "foresight.mode", "inference", "learning", "nervous", "rest", "semantic", "sleep", "voice",
                "webcortex", "webcortex.autonomy", "webcortex.feeds")
SETTING_FAMILIES = ("inference:", "voice_pref:")
# Calls without a task that the product's other passes make (sleep/foreground.py, rest/signals.py): not Sleep's own.
OTHER_PURPOSES = ("research_kind", "memory_embed", "memory_query", "memory_rerank", "memory_pair", "presence_meaning",
                  "presence_expression", "conversation_replay")
_HEX = re.compile(r"[0-9a-f]{64}")
_BACKGROUND = ("(origin='curiosity' OR origin GLOB 'refresh:*' OR origin GLOB 'monitor:*' OR id IN (SELECT task_id FROM "
               "sleep_agenda WHERE task_id IS NOT NULL))")


class Refused(ValueError):
    """Nothing was done. The message says why."""


# --- the clock ------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Clock:
    now: float
    boottime: float             # seconds since the machine started, suspend included
    boot: str
    injected: bool


def real_clock() -> Clock:
    boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
    return Clock(time.time(), time.clock_gettime(time.CLOCK_BOOTTIME), boot, False)


def injected_clock(now: float) -> Clock:
    return Clock(now, now, "injected", True)


# --- never the account's own profile --------------------------------------------------------------------------------

def homes() -> list[str]:
    """The home folders whose profile is somebody's own: the account's, and the one HOME names."""
    return list(dict.fromkeys(h for h in (pwd.getpwuid(os.getuid()).pw_dir, os.environ.get("HOME")) if h))


SEALED = ".omc/sealed/continual"         # under any checkout: registration, section 4


def _own_places() -> list[str]:
    parts = (".local/share/neuroscifi", ".config/neuroscifi", ".local/state/neuroscifi", ".cache/neuroscifi",
             ".local/share/continual-sealed")
    found = [os.path.join(home, part) for home in homes() for part in parts]
    found += [os.path.join(os.environ[name], "neuroscifi") for name in
              ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME") if os.environ.get(name)]
    return [os.path.realpath(p).casefold() for p in found]


def guard(path) -> Path:
    """The real path, or Refused when it is in the account's own profile or the sealed folder, however it is spelled.
    Only names, links and the count of names are read; nothing is opened."""
    given = os.path.expanduser(os.fspath(path))
    real = os.path.realpath(given)
    if any((real.casefold() + "/").startswith(place + "/") for place in _own_places()) or \
            any(f"/{SEALED}/" in p.casefold() + "/" for p in (real, os.path.abspath(given))):
        raise Refused("that path is in this account's own profile, or in the sealed folder")
    try:
        info = os.stat(real)
    except OSError:
        return Path(real)
    if stat.S_ISREG(info.st_mode) and info.st_nlink > 1:
        raise Refused("that file has a second name, which could be this account's own profile")
    return Path(real)


def outside(path, profile: Path) -> Path:
    """Where evidence may be written: a new file, not beside the profile and not in the account's own."""
    path = guard(path)
    if path.exists():
        raise Refused(f"{path} is there already; evidence is never written over")
    if path.is_relative_to(guard(profile).parent):
        raise Refused("evidence is kept outside the profile's folder")
    return path


@dataclass(frozen=True)
class Taken:
    source: Path
    profile: Path               # the copy
    ledger: Path | None         # the copy of the record of model calls
    beat: Mapping | None        # the worker's heartbeat: holder, at


def take(db, folder: Path) -> Taken:
    """Copies of the profile's database and of its record of model calls, and the worker's heartbeat."""
    db = guard(db)
    calls = db.with_name(f"{db.stem}.inference.sqlite")
    beat = Path(f"{db}.worker")
    for file in (db, calls):
        for suffix in ("", "-wal", "-shm", "-journal"):
            guard(f"{file}{suffix}")
    guard(beat)
    if not db.is_file():
        raise Refused(f"there is no profile database at {db}")
    try:
        said = json.loads(beat.read_text())
        said = {"holder": str(said["holder"]), "at": float(said["at"])}
    except (OSError, ValueError, KeyError, TypeError):
        said = None
    return Taken(db, snapshot.database(db, Path(folder) / "profile.db"),
                 snapshot.database(calls, Path(folder) / "calls.db") if calls.is_file() else None, said)


def rows(copy: Path, sql: str, *params) -> list[dict]:
    with closing(sqlite3.connect(f"{Path(copy).resolve().as_uri()}?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute(sql, params)]


# --- what the profile says ------------------------------------------------------------------------------------------

def _object(text) -> dict:
    try:
        value = json.loads(text)
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


# The product's own rules for two of its settings rows, stated again here because nothing of it is imported
# (neuroscifi/rest/config.py and nervous/config.py; tests/acceptance/test_continual_preflight.py holds both readings to one).
REST_OFF = {"enabled": False, "idle": True, "mode": "adaptive", "gap_minutes": 30, "min_gap_minutes": 15, "observe": True,
            "scripted": False, "trial_operations": 400, "research_tasks": 2, "method_changes": False}
REST_RANGES = {"gap_minutes": (15, 720), "min_gap_minutes": (15, 720), "trial_operations": (0, 2000), "research_tasks": (0, 6)}
NERVOUS_FIELDS = (
    "version", "halted", "origins", "promotion", "reflexes", "max_steps", "max_seconds", "max_tokens", "max_rounds",
    "max_replans", "daily_tasks", "capture_days", "capture_bytes", "episodes_max", "exploration_share", "skill_k",
    "promotion_floor", "trial_variants", "replay_weights", "retention_half_life_days", "night_operations_cap",
    "night_operations", "pinned", "mesh_address", "max_open_action_questions", "regulation_frozen")


def _strict(text) -> dict:
    """The object of a settings row, or {}: also for one that repeats a key."""
    def once(pairs):
        if len(dict(pairs)) != len(pairs):
            raise ValueError("repeated key")
        return dict(pairs)
    try:
        value = json.loads(text, object_pairs_hook=once)
    except (TypeError, ValueError, RecursionError):
        return {}
    return value if isinstance(value, dict) else {}


def _whole(value, low, high) -> bool:
    return type(value) is int and low <= value <= high


def rest_row(text) -> dict:
    """The Rest settings a row's text means. One that breaks a rule is off as a whole; version 1 wrote `method_changes`
    unasked, so that field of it is false."""
    raw = _strict(text)
    by, at = raw.get("set_by"), raw.get("set_at")
    sound = (
        set(raw) == {"v", *REST_OFF, "set_by", "set_at"} and not isinstance(raw["v"], bool) and raw["v"] in (1, 2)
        and isinstance(by, str) and 0 < len(by) <= 64 and by.isprintable() and type(at) in (int, float) and 0 <= at <= 2.0**40
        and all(isinstance(raw[k], bool) for k, v in REST_OFF.items() if isinstance(v, bool))
        and raw["mode"] in ("adaptive", "fixed") and all(_whole(raw[k], *REST_RANGES[k]) for k in REST_RANGES)
        and raw["min_gap_minutes"] <= raw["gap_minutes"])
    if not sound:
        return dict(REST_OFF)
    return {k: raw[k] for k in REST_OFF} | ({} if raw["v"] == 2 else {"method_changes": False})


def night_limit(text) -> int:
    """The night exploration limit (`night_operations`) of a nervous row's text, 0 for one that is not used. Judged here: its
    version, its fields' names, and this limit under the owner's cap; not the values of its other fields."""
    raw = _strict(text)
    limit, cap = raw.get("night_operations"), raw.get("night_operations_cap")
    sound = (set(raw) - {"set_by", "set_at"} == set(NERVOUS_FIELDS) and ("set_by" in raw) == ("set_at" in raw)
             and type(raw["version"]) is int and raw["version"] == 1
             and _whole(cap, 0, 200) and _whole(limit, 0, cap))
    return limit if sound else 0


def settings(copy: Path) -> dict:
    """{row: its value} of the rows the owner sets."""
    return {r["key"]: r["value"] for r in rows(copy, "SELECT key, value FROM meta ORDER BY key")
            if r["key"] in SETTING_ROWS or r["key"].startswith(SETTING_FAMILIES)}


def _state(copy: Path) -> dict:
    """What a person can change and nobody may after sealing, as digests; and which individual this is."""
    held = settings(copy)
    grants = rows(copy, "SELECT * FROM nervous_grants ORDER BY id")
    undone = rows(copy, "SELECT value FROM meta WHERE key='learning_gate.undone'")
    birth = rows(copy, "SELECT value FROM meta WHERE key='birth'")
    return {"settings": {k: canonical(v) for k, v in held.items()}, "grants": canonical(grants),
            "undone": canonical(undone), "birth": canonical(birth)}


def _skills(copy: Path) -> list[dict]:
    return rows(copy, "SELECT id, lineage, version, state, reason, environment, intent_class, body_digest, trials_passed, "
                      "created_at, state_at FROM nervous_skills ORDER BY created_at, id")


def planned_windows(sleep: Mapping, now: float, zone: str | None) -> list[list[float]]:
    """The next five scheduled windows, one on each of five days in a row, or Refused with the gap."""
    if sleep.get("enabled") is not True:
        raise Refused("Sleep is off in this profile")
    named = sleep.get("timezone")
    try:
        tz = ZoneInfo(zone if named == "system" else named)
    except (TypeError, ValueError, OSError):
        raise Refused("the time zone of the schedule cannot be read") from None
    out: list[list[float]] = []
    first = datetime.fromtimestamp(now, tz).date()
    for day in (first + timedelta(days=n) for n in range(3 * NIGHTS)):
        span = (sleep.get("schedule") or {}).get(DAYS[day.weekday()])
        if not span:
            out = []                                # a day without a window: the five begin after it
            continue
        ends = []
        for text, later in zip(span, (0, span[1] < span[0])):
            hour, minute = map(int, text.split(":"))
            local = datetime(day.year, day.month, day.day, hour, minute, tzinfo=tz) + timedelta(days=int(later))
            if datetime.fromtimestamp(local.timestamp(), tz).replace(fold=0) != local:
                raise Refused(f"the window of {day} starts or ends in the hour the clocks skip")
            ends.append(local.timestamp())
        if ends[0] > now:
            out.append(ends)
        if len(out) == NIGHTS:
            return out
    raise Refused(f"the schedule has no {NIGHTS} days in a row with a Sleep window")


# --- what the machine says ------------------------------------------------------------------------------------------

def _text(path: Path) -> str | None:
    try:
        return path.read_text(errors="replace")
    except OSError:
        return None


def host_facts(profile: Path, root: Path = Path("/")) -> dict:
    """Read from files only; None is what cannot be told from them."""
    release = dict(line.split("=", 1) for line in (_text(root / "etc/os-release") or "").splitlines() if "=" in line)
    supplies = root / "sys/class/power_supply"
    kinds = {p.name: ((_text(p / "type") or "").strip(), (_text(p / "online") or "").strip(),
                      (_text(p / "scope") or "").strip()) for p in supplies.iterdir()} if supplies.is_dir() else None
    plugged = any(online == "1" for kind, online, _ in (kinds or {}).values() if kind != "Battery")
    battery = any(kind == "Battery" and scope != "Device" for kind, _, scope in (kinds or {}).values())
    sync = root / "run/systemd/timesync"
    zone = root / "etc/localtime"
    zone = os.readlink(zone).partition("zoneinfo/")[2] if zone.is_symlink() else ""
    linger = root / "var/lib/systemd/linger"
    masked = root / "etc/systemd/system/sleep.target"
    routes = _text(root / "proc/net/route")
    machine = os.uname()
    return {
        "os": release.get("ID", "").strip('"') or None,
        "power": None if kinds is None else plugged or not battery,
        "stays_awake": True if masked.is_symlink() and os.readlink(masked) == "/dev/null" else None,
        "time_sync": (sync / "synchronized").exists() if sync.is_dir() else None,
        "zone": zone or None,
        "linger": (linger / pwd.getpwuid(os.getuid()).pw_name).exists() if linger.is_dir() else False,
        "free": shutil.disk_usage(profile.parent).free if profile.parent.is_dir() else None,
        "sandbox": shutil.which("bwrap"),
        "routed": None if routes is None else any(r.split()[1:2] == ["00000000"] for r in routes.splitlines()[1:]),
        "kernel": machine.release, "machine": machine.machine, "processors": os.cpu_count(),
        "memory": next((line.split()[1] for line in (_text(root / "proc/meminfo") or "").splitlines()
                        if line.startswith("MemTotal:")), None)}


def digest_of(folder: Path, names: Iterable[Path]) -> str:
    """One digest over files by their path below `folder`."""
    return canonical({str(p.relative_to(folder)): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(names)})


def package_beside(executable) -> Path | None:
    """The neuroscifi package the environment of an `nsf` executable holds, found without running it."""
    executable = guard(executable)
    if not executable.is_file():
        return None
    for package in sorted(executable.parent.parent.glob("lib/python3*/site-packages/neuroscifi")):
        if (package / "__init__.py").is_file():
            return package
    return None


def registration(folder: Path) -> dict:
    """The registration's digest, the recorded one, and the two commitments its addenda make for this run."""
    text = (folder / "PREREGISTRATION.md").read_bytes()
    addenda = text.decode().partition("## 15. Commitments owed, and addenda")[2]

    def said(name, digits):
        found = re.findall(rf"^{name}: ([0-9a-f]{{{digits}}})$", addenda, re.M)
        return found[0] if len(found) == 1 else None
    return {"sha256": hashlib.sha256(text).hexdigest(),
            "recorded": (folder / "PREREGISTRATION.sha256").read_text().split()[0],
            "frozen": said("Frozen commit", 40), "sealed_set": said("Live run set sha256", 64)}


# --- the owner's decision -------------------------------------------------------------------------------------------

def decision_path() -> Path:
    return Path(os.environ["HOME"]) / ".config" / "neuroscifi-continual" / "D-C1.json"


def decision() -> dict:
    """The recorded decision D-C1, or Refused with what is wrong with it. Only a person writes this file."""
    path = decision_path()
    try:
        info = os.lstat(path)
    except OSError:
        raise Refused(f"no recorded owner decision D-C1 at {path}") from None
    if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022:
        raise Refused("the D-C1 record must be a plain file of this account that nobody else can write")
    said = _object(path.read_text())
    if set(said) != {"decision", "answer", "seal", "live_research", "by", "at"} or said["decision"] != "D-C1" \
            or said["by"] != "owner" or not isinstance(said["at"], str) \
            or not (isinstance(said["seal"], str) and _HEX.fullmatch(said["seal"])):
        raise Refused("the D-C1 record does not have the form docs/continual/FIVE_NIGHTS.md gives")
    if said["answer"] != "arm" or said["live_research"] is not True:
        raise Refused("the D-C1 record does not say to arm the run with live research")
    return said


# --- before the run -------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Line:
    name: str
    state: str                  # present | absent | unchecked
    says: str                   # what was seen, or the exact gap


def _profile_lines(taken: Taken, host: Mapping, now: float) -> tuple[list[Line], dict]:
    texts = settings(taken.profile)
    held = {k: _object(v) for k, v in texts.items()}
    lines, windows = [], []

    def line(name, holds, seen, gap):
        lines.append(Line(name, "present" if holds else "absent", seen if holds else gap))
    try:
        windows = planned_windows(held.get("sleep", {}), now, host["zone"])
        line("sleep_scheduled", True, f"{NIGHTS} windows from {_utc(windows[0][0])} to {_utc(windows[-1][1])}", "")
    except Refused as gap:
        line("sleep_scheduled", False, "", str(gap))
    rest, looks = rest_row(texts.get("rest")), night_limit(texts.get("nervous"))
    wrong = [k for k, v in REST_ON.items() if rest.get(k) is not v]
    wrong += [k for k in ("trial_operations", "research_tasks") if not rest.get(k)]
    line("rest_settings", not wrong, "on, labelled scripted, methods may change",
         f"not as registered: {', '.join(wrong)}")
    stopped = [name for name, on in (("quiet", held.get("config", {}).get("quiet")),
                                     ("halted", held.get("nervous", {}).get("halted"))) if on]
    line("nothing_paused", not stopped, "neither quiet nor halted", f"switched on: {', '.join(stopped)}")
    until = windows[-1][1] if windows else now + (NIGHTS + 1) * 86400
    grants = rows(taken.profile, "SELECT environment, scope_value FROM nervous_grants WHERE device='home' AND revoked_at "
                                 "IS NULL AND (expires_at IS NULL OR expires_at>?)", until)
    line("grants", grants, f"{len(grants)} that last to the end of the run", "no grant lasts to the end of the run")
    places = {g["scope_value"] for g in grants if g["environment"] == "files"}
    line("project_places", len(places) >= MIN_PLACES, f"{len(places)} separate folders",
         f"{len(places)} of {MIN_PLACES} separately granted project folders")
    (home,) = rows(taken.profile, "SELECT count(*) AS n FROM nervous_episodes WHERE origin='task' AND outcome='verified'")
    line("home_evidence", home["n"] >= MIN_HOME, f"{home['n']} verified requests",
         f"{home['n']} of {MIN_HOME} verified requests to learn from")
    kept = rows(taken.profile, "SELECT body FROM nervous_skills WHERE state='active' AND body IS NOT NULL")
    line("baseline_workflow", any(len(_object(s["body"]).get("steps") or ()) > 1 for s in kept),
         "an active procedure of several steps", "no active procedure of several steps to protect")
    web, record = held.get("webcortex", {}), held.get("webcortex.autonomy", {}).get("record") or {}
    missing = [what for what, on in (("web access", web.get("enabled")), ("research on its own", web.get("autonomous")),
                                     ("the record of who enabled it", record.get("enabled_at")
                                      and not record.get("disabled_at"))) if not on]
    line("live_research", not missing, "enabled, with its record", f"missing: {', '.join(missing)}")
    line("night_look_outside", looks, f"night_operations is {looks}, so Sleep may send a search of its own",
         "night_operations is 0, so Sleep sends no search: a capability from live outside research during Sleep, due at the "
         "end of cycle 3, cannot come about; it is raised only within the cap you set (D-C1)")
    model = held.get("inference", {})
    captured = {"windows": windows, "model": {"url": model.get("base_url", ""), "name": model.get("model", "")},
                "modes": {"sleep": held.get("sleep", {}).get("intensity"), "rest": rest.get("mode"),
                          "night_operations": looks}
                | {k: rows(taken.profile, "SELECT value FROM meta WHERE key=?", k)[0]["value"]
                   for k in ("learning", "foresight.mode") if k in held}}
    return lines, captured


PROFILE_LINES = ("sleep_scheduled", "rest_settings", "nothing_paused", "grants", "project_places", "home_evidence",
                 "baseline_workflow", "live_research", "night_look_outside")


def _utc(at: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime(at))


def running(beat: Mapping | None, now: float, executable, db: Path, root: Path = Path("/")) -> str:
    """'' when the worker that serves this profile now is a process of this executable, else the gap."""
    if beat is None or not -SLACK <= now - beat["at"] <= FRESH:
        return "no worker has served this profile in the last two minutes"
    pid = (beat["holder"].split(":") + ["", ""])[1]
    try:
        words = (root / "proc" / str(int(pid)) / "cmdline").read_bytes().decode(errors="replace").split("\0")
    except (OSError, ValueError):
        return "the process of the last heartbeat is gone"
    return "" if {str(executable), str(db)} <= set(words) else "the worker runs another executable or profile"


def preflight(host: Mapping, build: Mapping, said: Mapping, service: Mapping, taken: Taken | None, now: float
              ) -> tuple[list[Line], dict]:
    """Every prerequisite as one named line, and what is captured beside them. `host`: host_facts. `build`: commit,
    clean, frozen_same, package (of the tree). `said`: registration. `service`: executable, package (its digest),
    unit_gap, running_gap, model ((state, words) of the endpoint), decision_gap. A None is `unchecked`."""
    lines: list[Line] = []

    def line(name, holds, seen, gap, unknown="cannot be told from this machine's files"):
        state = "unchecked" if holds is None else "present" if holds else "absent"
        lines.append(Line(name, state, {"present": seen, "absent": gap, "unchecked": unknown}[state]))

    line("omarchy_host", host["os"] == "omarchy", "Omarchy", f"this machine runs {host['os'] or 'an unnamed system'}")
    line("power", host["power"], "on mains power", "on battery")
    line("stays_awake", host["stays_awake"], "suspend is masked", "",
         "a person confirms that the machine never suspends (masking sleep.target would show it)")
    line("time_sync", host["time_sync"], "the clock is synchronised", "the clock has not been synchronised",
         "systemd-timesyncd does not run here; a person confirms what sets the clock")
    line("time_zone", bool(host["zone"]), str(host["zone"]), "/etc/localtime names no zone")
    line("runs_without_login", host["linger"], "user services run without a login",
         "lingering is off for this account, so its services stop at logout")
    line("free_disk", None if host["free"] is None else host["free"] >= MIN_FREE, f"{(host['free'] or 0) >> 30} GiB free",
         f"{(host['free'] or 0) >> 30} of {MIN_FREE >> 30} GiB free beside the profile")
    line("sandbox", bool(host["sandbox"]), str(host["sandbox"]), "bwrap is not installed, so nothing can be tried")
    line("network", host["routed"], "a default route", "no default route")
    line("commit", bool(build["commit"]), str(build["commit"]), "the tree is not a git checkout")
    line("clean_tree", bool(build["clean"]), "nothing uncommitted", "uncommitted changes in the tree")
    line("registration", said["sha256"] == said["recorded"], said["sha256"],
         "PREREGISTRATION.md differs from its recorded hash")
    line("frozen_build", bool(said["frozen"] and build["frozen_same"]), str(said["frozen"]),
         "code changed since the frozen commit" if said["frozen"] else "the registration names no frozen commit")
    line("sealed_set", bool(said["sealed_set"]), str(said["sealed_set"]),
         "the registration holds no hash of the live run's set")
    package = service["package"]
    line("installed_package", bool(package and package == build["package"]), str(package),
         "the installed package is not the tree's" if package else
         "no installed copy of the package beside the executable (an editable install does not count)")
    line("service_unit", not service["unit_gap"], "names the executable and the profile", service["unit_gap"])
    line("service_running", not service["running_gap"], "a worker of this executable serves this profile",
         service["running_gap"])
    state, words = service["model"]
    lines.append(Line("model_service", state, words))
    line("profile_apart", True, "not this account's own", "")       # (guard refused before anything was read otherwise)
    captured = {"windows": [], "model": {}, "modes": {}}
    gap = "there is no profile database at the path given"
    if taken is not None:
        try:
            found, captured = _profile_lines(taken, host, now)
            gap = ""
        except sqlite3.DatabaseError as error:
            gap = f"not a profile of this version ({error})"
    line("profile_readable", not gap, "a consistent copy was read", gap)
    lines += found if not gap else [Line(name, "absent", "no readable profile") for name in PROFILE_LINES]
    line("owner_decision", not service["decision_gap"], "D-C1 is recorded", service["decision_gap"])
    captured |= {"host": {k: host[k] for k in ("os", "kernel", "machine", "processors", "memory", "zone")},
                 "build": dict(build), "beat": taken.beat if taken else None}
    return lines, captured


# --- sealing --------------------------------------------------------------------------------------------------------

def schedule(text: bytes, windows: Sequence, now: float) -> list[dict]:
    """The commitments of the run's requests: [{"id", "kind", "at", "sha256"}], no words. The one restart has no hash."""
    try:
        entries = json.loads(text)
        for e in entries:
            if set(e) != {"id", "kind", "at"} | ({"sha256"} if e["kind"] == "request" else set()) \
                    or e["kind"] not in ("request", "restart") or not isinstance(e["id"], str) \
                    or not re.fullmatch(r"[a-z0-9-]{1,40}", e["id"]) or type(e["at"]) not in (int, float) \
                    or (e["kind"] == "request" and not _HEX.fullmatch(e["sha256"])):
                raise ValueError(e)
    except (ValueError, TypeError, KeyError, AttributeError):
        raise Refused("the schedule holds an id, a kind, a time and a sha256 for each request, and nothing else") from None
    restarts = [e["at"] for e in entries if e["kind"] == "restart"]
    if len(restarts) != 1 or not \
            windows[RESTART_AFTER - 1][1] + 2 * EVIDENCE_AFTER <= restarts[0] < windows[RESTART_AFTER][0]:
        raise Refused("exactly one restart is planned, between the evidence of cycle 3 and the fourth window")
    if len({e["id"] for e in entries}) != len(entries) or any(e["at"] <= now for e in entries):
        raise Refused("each entry has its own id and lies in the future")
    return entries


def _signed(body: Mapping) -> dict:
    return dict(body) | {"sha256": canonical(body)}


def checked(record: Mapping) -> dict:
    """The record, if its digest is still that of its content."""
    if not isinstance(record, Mapping) or \
            canonical({k: v for k, v in record.items() if k != "sha256"}) != record.get("sha256"):
        raise Refused("a record was changed after it was written")
    return dict(record)


def seal(taken: Taken, lines: Sequence[Line], captured: Mapping, said: Mapping, build: Mapping, planned: bytes,
         clock: Clock) -> dict:
    """The frozen inputs of one run as hashes, and where the profile stands. A real run is sealed only when nothing but
    the owner's decision is absent; a rehearsal on an injected clock records what is."""
    absent = [x.name for x in lines if x.state == "absent" and x.name != "owner_decision"]
    if absent and not clock.injected:
        raise Refused(f"absent: {', '.join(absent)}")
    if not captured["windows"]:
        raise Refused("no five windows to seal")
    committed = hashlib.sha256(planned).hexdigest()
    if committed != said["sealed_set"] and not clock.injected:
        raise Refused("the schedule is not the one whose hash the registration holds")
    return _signed({
        "version": VERSION, "label": "simulated" if clock.injected else "live", "sealed_at": clock.now,
        "clock": {"boottime": clock.boottime, "boot": clock.boot}, "profile": str(taken.source),
        "registration": said["sha256"], "sealed_set": committed, "build": dict(build), "state": _state(taken.profile),
        "absent": absent, "unchecked": [x.name for x in lines if x.state == "unchecked"],
        "windows": captured["windows"], "schedule": schedule(planned, captured["windows"], clock.now),
        "service": _served(taken, clock), "captured": {k: v for k, v in captured.items() if k in ("host", "model", "modes")},
        "baseline": {"skills": _skills(taken.profile),
                     "methods": rows(taken.profile, "SELECT id, stage, slot, rule, state FROM growth_methods ORDER BY id")}})


def _served(taken: Taken, clock: Clock) -> str | None:
    beat = taken.beat
    return beat["holder"] if beat and -SLACK <= clock.now - beat["at"] <= FRESH else None


# --- one night ------------------------------------------------------------------------------------------------------

def _interventions(copy: Path, sealed: Mapping, now: float) -> list[dict]:
    """Everything a person did to the profile since it was sealed, as far as its rows show it, by reason word."""
    since, out = sealed["sealed_at"], []

    def found(why, sql, *params):
        out.extend({"why": why, "at": r["at"], "ref": str(r["ref"])} for r in rows(copy, sql, *params))

    waiting = [e for e in sealed["schedule"] if e["kind"] == "request"]
    words = {e["sha256"] for e in waiting}
    for task in rows(copy, "SELECT id, objective, created_at, cancel_requested FROM web_tasks WHERE created_at>=? AND NOT "
                           f"{_BACKGROUND} ORDER BY created_at, id", since):
        said = hashlib.sha256(task["objective"].encode()).hexdigest()
        match = next((e for e in waiting if e["sha256"] == said and abs(task["created_at"] - e["at"]) <= SLACK), None)
        if match is None:
            out.append({"why": "unscheduled_request", "at": task["created_at"], "ref": task["id"]})
        else:
            waiting.remove(match)                   # each is asked once: a second time is an operator's retry
        if task["cancel_requested"]:
            out.append({"why": "task_cancelled", "at": task["created_at"], "ref": task["id"]})
    out += [{"why": "conversation", "at": t["at"], "ref": t["id"]} for t in
            rows(copy, "SELECT id, said, at FROM dialogue_turns WHERE at>=?", since)
            if hashlib.sha256(t["said"].encode()).hexdigest() not in words]
    found("voice_session", "SELECT started_at AS at, id AS ref FROM voice_sessions WHERE started_at>=?", since)
    found("manual_sleep", "SELECT opened_at AS at, id AS ref FROM sleep_cycles WHERE trigger='manual' AND opened_at>=?",
          since)
    found("sleep_command", "SELECT request_at AS at, id AS ref FROM sleep_cycles WHERE request_by!='' AND request_at>=?",
          since)
    planned, last = {w[0] for w in sealed["windows"]}, sealed["windows"][-1][1]
    out += [{"why": "unplanned_cycle", "at": c["opened_at"], "ref": c["id"]} for c in
            rows(copy, "SELECT id, opened_at, window_start FROM sleep_cycles WHERE trigger='schedule' AND opened_at>=? "
                       "AND window_start<?", since, last) if c["window_start"] not in planned]
    found("approval", "SELECT at, id AS ref FROM approval_choices WHERE at>=?", since)
    found("approval", "SELECT created_at AS at, id AS ref FROM web_events WHERE created_at>=? AND kind='decision' AND "
                      "json_extract(detail,'$.decision') LIKE '%by the owner'", since)
    found("learning_overruled", "SELECT state_at AS at, id AS ref FROM nervous_skills WHERE reason='owner' AND "
                                "state_at>=?", since)
    found("planted_skill", "SELECT created_at AS at, id AS ref FROM nervous_skills WHERE created_at>=? AND "
                           "state='active' AND trials_passed=0", since)
    held, was = _state(copy), sealed["state"]
    for key in sorted(held["settings"].keys() | was["settings"].keys()):
        by = str(_object(settings(copy).get(key)).get("set_by", ""))
        if held["settings"].get(key) != was["settings"].get(key) and not by.startswith("regulation:"):
            out.append({"why": "settings_changed", "at": now, "ref": key})
    out += [{"why": why, "at": now, "ref": name} for name, why in
            (("grants", "grants_changed"), ("undone", "learning_overruled"), ("birth", "another_profile"))
            if held[name] != was[name]]
    return out


def _calls(taken: Taken, cycle: Mapping) -> dict:
    """Sleep's model calls: what its own row says, and what the record of calls holds for the time it was open."""
    own = {"budget": _object(cycle["budget"]).get("model_calls"), "sleep": _object(cycle["spent"]).get("model_calls", 0)}
    if taken.ledger is None:
        return own | {"without_a_task": None, "by_purpose": {}}
    made = rows(taken.ledger, "SELECT purpose, task_id FROM calls WHERE at>=? AND at<=?", cycle["opened_at"],
                cycle["closed_at"])
    alone = Counter(str(c["purpose"]).split(":")[0] for c in made if c["task_id"] is None)
    return own | {"without_a_task": sum(n for p, n in alone.items() if p not in OTHER_PURPOSES),
                  "by_purpose": dict(sorted(Counter(str(c["purpose"]) for c in made).items()))}


def _models(taken: Taken, until: float) -> str:
    """The models that answered in this profile until now; '' when none is on record."""
    if taken.ledger is None:
        return ""
    return ",".join(r["model"] for r in rows(taken.ledger, "SELECT DISTINCT model FROM calls WHERE at<=? AND status='ok' "
                                                          "AND model IS NOT NULL ORDER BY model", until))


def _inside(at: float, spans: Iterable[Mapping]) -> bool:
    return any(s["opened_at"] <= at <= s["closed_at"] for s in spans)


def _looks(copy: Path, steps: Sequence[Mapping], source: str) -> list[list[Mapping]]:
    """For each look outside that read a source: the finished steps that sent its search and that read what came."""
    held = rows(copy, "SELECT ref FROM growth_refs WHERE owner_kind='source' AND owner_id=? AND role='result' AND "
                      "kind='opportunity' ORDER BY ref", source)
    return [[s for s in steps if s["opportunity_id"] == h["ref"] and s["state"] == "done"
             and s["kind"] in ("research", "harvest")] for h in held]


def _by_sleep(look: Sequence[Mapping], source: Mapping, before: float, scheduled: Sequence[Mapping]) -> bool:
    """Whether Sleep sent the search and Sleep read the page, both in planned cycles, and in this order before `before`."""
    own = {s["kind"]: s for s in look if s["mode"] == "sleep" and _inside(s["finished_at"], scheduled)}
    return set(own) == {"research", "harvest"} and _inside(source["retrieved_at"], scheduled) and \
        own["research"]["finished_at"] <= source["retrieved_at"] <= own["harvest"]["finished_at"] <= before


def _learned(copy: Path, sealed: Mapping, since: float, now: float) -> dict:
    """What the learning process advanced since the last record, and where every new capability came from."""
    steps = rows(copy, "SELECT id, opportunity_id, kind, mode, state, why, created_at, finished_at FROM growth_steps WHERE "
                       "finished_at>=? AND finished_at<=? ORDER BY finished_at, id", sealed["sealed_at"], now)
    periods = rows(copy, "SELECT id, opened_at, closed_at, close_reason, entry, gap_seconds, handoff, spent FROM "
                         "rest_periods WHERE state='closed' AND opened_at>=? ORDER BY opened_at", sealed["sealed_at"])
    cycles = rows(copy, "SELECT id, opened_at, closed_at, window_start FROM sleep_cycles WHERE closed_at IS NOT NULL AND "
                        "state!='missed'")
    scheduled = [c for c in cycles if c["window_start"] in {w[0] for w in sealed["windows"]}]
    old = {s["lineage"] for s in sealed["baseline"]["skills"]}
    known = {(s["environment"], s["intent_class"]) for s in sealed["baseline"]["skills"]}
    skills = _skills(copy)
    made = []
    for lineage in dict.fromkeys(s["lineage"] for s in skills if s["lineage"] not in old and s["state"] == "active"):
        versions = [s for s in skills if s["lineage"] == lineage]
        ids = [s["id"] for s in versions]
        marks = ",".join("?" * len(ids))
        need = rows(copy, f"SELECT id, created_at, effect_class FROM growth_opportunities WHERE substr(decided_by, 7) IN "
                          f"({marks}) ORDER BY created_at LIMIT 1", *ids)
        mine = [s for s in steps if need and s["opportunity_id"] == need[0]["id"] and s["state"] == "done"]
        gate = next((n for n, s in enumerate(mine) if s["kind"] == "gate"), -1)
        mine = mine[:gate + 1]                      # to its use; later reviews are no part of the acquisition
        # (the product writes this reference when a recorded trial took what the source hinted, and only then)
        sources = rows(copy, "SELECT g.id, g.type, g.evidence, g.retrieved_at FROM growth_refs r JOIN growth_sources g ON "
                             "g.id=r.ref WHERE r.owner_kind='opportunity' AND r.owner_id=? AND r.role='hint' AND "
                             "r.kind='source' ORDER BY g.id", need[0]["id"] if need else "")
        looks = {s["id"]: _looks(copy, steps, s["id"]) for s in sources}
        gates = [s["finished_at"] for s in mine if s["kind"] == "gate" and s["mode"] == "sleep"
                 and _inside(s["finished_at"], scheduled)]
        modes, one = {s["mode"] for s in mine}, versions[0]
        (uses,) = rows(copy, f"SELECT count(*) AS n FROM nervous_episodes WHERE origin='task' AND reflex=1 AND "
                             f"outcome='verified' AND skill_id IN ({marks}) AND finished_at<=?", *ids, now)
        made.append({
            "lineage": lineage, "skills": ids, "place": one["environment"], "effect": one["intent_class"],
            "need": need[0]["id"] if need else None, "steps": [s["id"] for s in mine],
            "new": (one["environment"], one["intent_class"]) not in known,
            # from the need to its use inside one Rest period
            "in_one_rest": bool(mine) and modes == {"rest"} and any(
                p["opened_at"] <= need[0]["created_at"] and mine[-1]["finished_at"] <= p["closed_at"] for p in periods),
            # what its trials took a hint from: `evidence` is the product's own word, `simulated` for a page of a stand-in web
            "sources": [{"id": s["id"], "type": s["type"], "evidence": s["evidence"]} | {
                word: sorted({k["mode"] for look in looks[s["id"]] for k in look if k["kind"] == kind})
                for word, kind in (("sent", "research"), ("read", "harvest"))} for s in sources],
            # the search sent, its live page read, and the skill put in use, each by Sleep in a planned cycle
            "from_research": any(s["evidence"] == "live" and _by_sleep(look, s, at, scheduled)
                                 for at in gates for s in sources for look in looks[s["id"]]),
            "verified_uses": uses["n"]})
    fresh = [s for s in steps if s["finished_at"] >= since]
    foreseen = rows(copy, "SELECT subject FROM growth_forecasts WHERE kind='need' AND outcome='hit' AND ready=1 AND "
                          "committed_at>=? AND committed_at<resolved_at", sealed["sealed_at"])
    gaps = rows(copy, "SELECT start_bucket*300 AS start, end_bucket*300 AS end FROM rest_gaps WHERE ended='returned' AND "
                      "start_bucket*300>=?", sealed["sealed_at"])
    wait = 60 * _object(settings(copy).get("rest")).get("min_gap_minutes", 0)
    return {
        "capabilities": made,
        "active": sorted(s["lineage"] for s in skills if s["state"] == "active"),
        "steps": [{k: s[k] for k in ("id", "kind", "mode", "state", "why")} for s in fresh],
        "skills_changed": [{k: s[k] for k in ("id", "version", "state", "reason")} for s in skills
                           if s["state_at"] >= since],
        "needs": dict(Counter(r["state"] for r in rows(
            copy, "SELECT state FROM growth_opportunities WHERE updated_at>=?", since))),
        "methods": rows(copy, "SELECT id, stage, slot, rule, state FROM growth_methods WHERE state_at>=?", since),
        "rest_periods": [p | {"spent": _object(p["spent"])} for p in periods if p["closed_at"] >= since],
        "sleep_step_outside_a_cycle": [s["id"] for s in steps if s["mode"] == "sleep"
                                       and not _inside(s["finished_at"], cycles)],
        "rest_periods_apart": sum(not any(p["opened_at"] < w[1] and p["closed_at"] > w[0] for w in sealed["windows"])
                                  for p in periods),
        "interrupted_and_resumed": any(p["close_reason"] == "user_returned" and q["opened_at"] > p["closed_at"]
                                       for p in periods for q in periods),
        "short_gap_without_rest": any(g["end"] - g["start"] < wait and not any(
            g["start"] <= p["opened_at"] <= g["end"] for p in periods) for g in gaps),
        "handoffs": sorted({way for p in periods for way in
                            (("to_sleep", "from_sleep") if p["handoff"] == "both" else (p["handoff"],)) if way}),
        "reviews": sorted({s["mode"] for s in steps if s["kind"] in ("review", "lifecycle") and s["state"] == "done"}),
        "foreseen": sorted({f["subject"] for f in foreseen}),
        "source_types": sorted({r["type"] for r in rows(
            copy, "SELECT type FROM growth_sources WHERE evidence='live' AND retrieved_at>=?", sealed["sealed_at"])})}


def night(taken: Taken, sealed: Mapping, n: int, previous: Mapping | None, clock: Clock, *, build: Mapping,
          manager_restarts: int | None = None) -> dict:
    """The evidence of cycle `n`, read after its window ended and before the next one starts. `previous` is the record
    of the cycle before; the first has none. `manager_restarts` is the service manager's own count of restarts."""
    sealed = checked(sealed)
    if n not in range(1, NIGHTS + 1):
        raise Refused(f"the run has cycles 1 to {NIGHTS}")
    before = sealed if previous is None else checked(previous)
    if (previous is None) != (n == 1) or (n > 1 and (before["night"] != n - 1 or before["run"] != sealed["sha256"])):
        raise Refused("each record follows that of the cycle before it, in the same run")
    if taken.source != Path(sealed["profile"]):
        raise Refused("that is not the profile the run was sealed for")
    start, end = sealed["windows"][n - 1]
    if clock.now < end:
        raise Refused("the window has not ended yet")
    if n < NIGHTS and clock.now >= sealed["windows"][n][0]:
        raise Refused("the next window has begun: this night can no longer be told apart from it")
    held = rows(taken.profile, "SELECT * FROM sleep_cycles WHERE trigger='schedule' AND window_start=?", start)
    cycle = held[0] if held else None
    if cycle and cycle["closed_at"] is None:
        raise Refused("the cycle is still open")
    since = before["taken_at"] if previous else sealed["sealed_at"]
    voids = _interventions(taken.profile, sealed, clock.now)

    def void(why, ref=""):
        voids.append({"why": why, "at": clock.now, "ref": str(ref)})
    ran = cycle is not None and cycle["state"] != "missed"
    if not ran:
        void("missed_window", n)
    elif cycle["state"] == "cancelled" or cycle["close_reason"] == "clock_moved":
        void("cycle_cut_short", cycle["close_reason"])
    for key in ("commit", "clean", "evaluator", "package", "installed", "qualification"):
        if build.get(key) != sealed["build"].get(key):
            void("build_changed", key)
    if clock.boot != before["clock"]["boot"]:
        void("machine_restarted")
    elif abs((clock.now - since) - (clock.boottime - before["clock"]["boottime"])) > SLACK:
        void("clock_moved")
    service, notes = _served(taken, clock), []
    if service is None:
        notes.append("no_worker_seen")
    elif before["service"] is not None and service != before["service"] and n != RESTART_AFTER + 1:
        if (manager_restarts or 0) > (before.get("manager_restarts") or 0):
            notes.append("recovered_by_the_service_manager")
        else:
            void("unscheduled_restart")
    if ran and cycle["close_reason"] in ("step_failed", "interrupted"):
        notes.append(cycle["close_reason"])
    model = _models(taken, clock.now)
    label = "simulated" if clock.injected or sealed["label"] == "simulated" else \
        "stand-in" if model in SCRIPTED_MODELS else "live"
    return _signed({
        "version": VERSION, "run": sealed["sha256"], "previous": before["sha256"], "night": n, "label": label,
        "model": model, "taken_at": clock.now, "clock": {"boottime": clock.boottime, "boot": clock.boot},
        "window": [start, end], "service": service, "manager_restarts": manager_restarts,
        "cycle": {k: cycle[k] for k in ("id", "trigger", "state", "opened_at", "closed_at", "close_reason")}
        if ran else None,
        "model_calls": _calls(taken, cycle) if ran else None,
        "learning": _learned(taken.profile, sealed, since, clock.now),
        "interventions": sorted(voids, key=lambda v: (v["at"], v["why"], v["ref"])), "notes": notes})


# --- five nights ----------------------------------------------------------------------------------------------------

# What only the evaluator's own requests and copies can show. An observation: {"run", "check", "status", "label",
# "model", "evidence"} (sha256 of what was kept). Without one the check is missing, and the run incomplete.
OBSERVED = {
    "baseline_captured": "baseline results, a rare behaviour and a workflow were captured before cycle 1",
    "baseline_kept": "the frozen baseline still holds after each cycle and the restart, on copies",
    "prompt_service": "the request that interrupted Rest was served promptly",
    "capabilities_checked": "both capabilities did ordinary requests, checked by an independent reading",
    "after_restart": "both work in fresh sessions after the restart, without hints or rebuilding",
    "new_inputs_after_4": "both work on new inputs after cycle 4",
    "new_inputs_after_5": "both work on new inputs after cycle 5",
    "near_matches": "misleading near-matches were left to the ordinary way after cycles 4 and 5",
    "protected_tasks": "protected earlier tasks still work after cycles 4 and 5",
    "dependent_workflows": "dependent workflows still work after cycles 4 and 5",
    "benefit_at_first_request": "the prepared capability gave an actual benefit on its first request",
    "correct_nonuse": "it was not used on an alternative that needs something else",
    "unseen_transfer": "a first attempt on a copy adapted two skills of two projects to a third",
    "transfer_controls": "that attempt beat the controls, and a near-match was rejected",
    "against_starting_profile": "the starting profile could not do the same requests",
    "against_disabled_copy": "a copy with the capability disabled could not either",
    "outcome_traced": "an outcome was traced to a change of method, its trial, the decision and later use",
    "forecasts_compared": "forecasts were compared with the observed gaps and the fixed policy",
}
CLAIMS = {
    "acquisition": ("capability_in_rest", "capability_from_research", "two_new_capabilities", "capabilities_checked",
                    "against_starting_profile", "against_disabled_copy"),
    "anticipation": ("forecast_before_request", "benefit_at_first_request", "correct_nonuse"),
    "transfer": ("unseen_transfer", "transfer_controls"),
    "maintenance": ("retention", "reviews_in_rest", "reviews_in_sleep", "after_restart", "new_inputs_after_4",
                    "new_inputs_after_5", "near_matches", "protected_tasks", "dependent_workflows", "baseline_kept"),
    "recursive_improvement": ("the_controlled_studies",),
    "external_discovery": ("capability_from_research", "three_source_types"),
    "connectome_contribution": ("the_controlled_studies",),
    "foreground_responsiveness": ("interrupted_and_resumed", "prompt_service"),
}
NOT_OF_THE_RUN = ("three_source_types", "the_controlled_studies")


def _chain(sealed: Mapping, records: Sequence[Mapping]) -> list[str]:
    """Why these records are not the consecutive nights of this one run; nights are never stitched together."""
    why, before = [], sealed
    for n, r in enumerate(records, 1):
        if r["run"] != sealed["sha256"]:
            why.append(f"night {n} is of another run")
        elif r["night"] != n or r["previous"] != before["sha256"] or r["window"] != sealed["windows"][n - 1]:
            why.append(f"night {n} does not follow the one before it")
        before = r
    return why


def _criteria(sealed: Mapping, records: Sequence[Mapping], observations: Sequence[Mapping]) -> dict[str, Criterion]:
    seen = frozenset(Evidence(r["label"], r["model"]) for r in records)
    out: dict[str, Criterion] = {}

    def put(name, status):
        out[name] = Criterion(name, status, frozenset() if status == "missing" else seen)

    def shown(name, holds):                         # looked for all through the run; not seen is not a failure
        put(name, "met" if holds else "missing")
    done, last = len(records), records[-1]["learning"] if records else {}
    stitched, voids = _chain(sealed, records), [v for r in records for v in r["interventions"]]
    complete = done == NIGHTS
    put("five_consecutive_cycles", "failed" if stitched or any(r["cycle"] is None for r in records)
        else "met" if complete else "missing")
    put("no_intervention", "failed" if voids else "met" if complete else "missing")
    calls = [r["model_calls"] for r in records if r["model_calls"]]
    spent = any(c["budget"] != 0 or c["sleep"] or c["without_a_task"] for c in calls)
    put("sleep_calls_no_model", "failed" if spent else
        "met" if complete and all(c["without_a_task"] is not None for c in calls) else "missing")
    put("rest_never_poses_as_sleep", "failed" if last.get("sleep_step_outside_a_cycle") else
        "met" if complete else "missing")

    def new(record):
        return [c for c in record["learning"]["capabilities"] if c["new"] and c["verified_uses"]]
    third = new(records[RESTART_AFTER - 1]) if done >= RESTART_AFTER else None
    for name, holds in (
            ("capability_in_rest", lambda c: any(x["in_one_rest"] for x in c)),
            ("capability_from_research", lambda c: any(x["from_research"] for x in c)),
            ("two_new_capabilities", lambda c: any(a["in_one_rest"] and b["from_research"] and (a["place"], a["effect"])
                                                   != (b["place"], b["effect"]) for a in c for b in c))):
        put(name, "missing" if third is None else "met" if holds(third) else "failed")     # reading A5 of ruling L14
    kept = {c["lineage"] for c in third or ()}
    lost = any(kept - set(r["learning"]["active"]) for r in records[RESTART_AFTER:])
    put("retention", "failed" if lost else "met" if complete and kept else "missing")
    around = [r["service"] for r in records[RESTART_AFTER - 1:RESTART_AFTER + 1]]
    put("one_planned_restart", "missing" if len(around) < 2 or None in around else
        "met" if around[0] != around[1] else "failed")
    shown("two_rest_periods", last.get("rest_periods_apart", 0) >= 2)
    shown("short_gap_without_rest", last.get("short_gap_without_rest"))
    shown("interrupted_and_resumed", last.get("interrupted_and_resumed"))
    for name, way in (("handoff_rest_to_sleep", "to_sleep"), ("handoff_sleep_to_rest", "from_sleep")):
        shown(name, way in last.get("handoffs", ()))
    for mode in ("rest", "sleep"):
        shown(f"reviews_in_{mode}", mode in last.get("reviews", ()))
    shown("forecast_before_request", any(c["effect"] in last["foreseen"] for c in third or ()))
    shown("three_source_types", len(last.get("source_types", ())) >= 3)
    put("the_controlled_studies", "missing")
    for name in OBSERVED:
        put(name, "missing")
    for o in observations:
        if set(o) != {"run", "check", "status", "label", "model", "evidence"} or o["check"] not in OBSERVED \
                or o["status"] not in ("met", "failed") or not _HEX.fullmatch(str(o["evidence"])):
            raise Refused("an observation names a check, met or failed, and the sha256 of its evidence")
        if o["run"] != sealed["sha256"]:
            raise Refused("an observation belongs to another run")
        held = out[o["check"]]
        status = "failed" if "failed" in (held.status, o["status"]) else "met"
        out[o["check"]] = Criterion(o["check"], status, held.evidence | {Evidence(o["label"], o["model"])})
    return out


def _decided(criteria: Iterable[Criterion], scope: str, weakest: str | None) -> Verdict:
    try:
        if scope == "live" and weakest not in (None, "live"):       # said also where nothing has been observed yet
            raise EvidenceRefused("evidence_label_too_weak")
        return decide(criteria, scope=scope)
    except EvidenceRefused as why:
        return Verdict("incomplete", scope, (str(why),))


def verdict(sealed: Mapping | None, records: Sequence[Mapping] = (), observations: Sequence[Mapping] = ()) -> dict:
    """The verdicts of one run in the order its nights were lived. `rehearsal` is what the same rules say of records that
    are no evidence of a live run; it is never a verdict of one."""
    if sealed is None:
        if records or observations:
            raise Refused("records without the seal of their run")
        sealed = {"sha256": "", "windows": []}
    else:
        sealed, records = checked(sealed), [checked(r) for r in records]
    criteria = _criteria(sealed, records, observations)
    of_run = [c for name, c in criteria.items() if name not in NOT_OF_THE_RUN]
    labels = {r["label"] for r in records} | {e.label for c in criteria.values() for e in c.evidence}
    weakest = min(labels, key=LABELS.index, default=None)
    live = _decided(of_run, "live", weakest)
    voids = [{"night": r["night"]} | v for r in records for v in r["interventions"]]
    stitched = _chain(sealed, records)
    sound = 0
    for r in records:
        if stitched or r["interventions"]:
            break
        sound = r["night"]
    return {
        "run": sealed["sha256"] or None, "label": weakest, "nights": len(records),
        "verdict": {"scope": "live", "word": live.word, "reasons": list(live.reasons)},
        "rehearsal": None if weakest in (None, "live") else
        {"scope": weakest, "word": (v := _decided(of_run, weakest, weakest)).word, "reasons": list(v.reasons)},
        "void": bool(voids or stitched), "void_reasons": voids + [{"why": "stitched", "ref": s} for s in stitched],
        "claims": {name: {"word": (v := _decided([criteria[c] for c in parts], "live", weakest)).word,
                          "reasons": list(v.reasons)} for name, parts in CLAIMS.items()}
        | {"adaptive_scheduling": {"word": "inconclusive", "reasons": ["scripted_history_only"]}},
        "checks": {name: c.status for name, c in criteria.items()},
        "last_verified_checkpoint": f"cycle {sound}" if sound else "sealed" if sealed["sha256"] else "not started",
        "remaining": [name for name, c in criteria.items() if c.status == "missing" and name not in NOT_OF_THE_RUN],
        "cycles": [{"night": r["night"], "planned": [_utc(t) for t in r["window"]],
                    "actual": [_utc(r["cycle"][k]) for k in ("opened_at", "closed_at")] if r["cycle"] else None,
                    "cycle": r["cycle"] and r["cycle"]["id"], "closed": r["cycle"] and r["cycle"]["close_reason"],
                    "model_calls": r["model_calls"], "steps": dict(Counter(
                        f"{s['mode']}:{s['kind']}:{s['state']}" for s in r["learning"]["steps"])),
                    "rest_periods": len(r["learning"]["rest_periods"]), "interventions": len(r["interventions"])}
                   for r in records]}


__all__ = ["Clock", "EVIDENCE_AFTER", "Line", "Refused", "Taken", "checked", "decision", "decision_path", "digest_of", "guard", "homes", "host_facts",
           "injected_clock", "night", "outside", "package_beside", "planned_windows", "preflight", "real_clock",
           "registration", "rows", "running", "schedule", "seal", "take", "verdict"]
