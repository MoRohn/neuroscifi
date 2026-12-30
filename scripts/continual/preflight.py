#!/usr/bin/env python3
"""Say, line by line, whether everything the five-night run needs is there. It installs, starts and changes nothing.

    PYTHONPATH=src python scripts/continual/preflight.py --db PROFILE --executable NSF --unit UNIT [--out FILE]

PROFILE is the test profile's database; this account's own profile is refused before anything of it is opened. Exit 0:
nothing is absent (a person still confirms what cannot be checked). 1: something is absent. 2: refused.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import ipaddress
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import urllib.error
from urllib.parse import urlsplit
import urllib.request

from neuroscifi.acceptance.continual import live

REPO = Path(__file__).resolve().parents[2]
TOOLS = ("preflight.py", "seal.py", "arm.py", "cycle_evidence.py", "verdict.py")
FOLDERS = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")   # the product reads them before HOME


def _git(repo: Path, *words) -> str | None:
    env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    done = subprocess.run(["git", "-C", str(repo), *words], capture_output=True, text=True, env=env)
    return done.stdout if done.returncode == 0 else None


def build(repo: Path, executable=None, frozen: str | None = None) -> dict:
    """What would run and what would judge it, as digests. `frozen_same`: since that commit only docs/ changed."""
    source, evaluator = repo / "src/neuroscifi", repo / "src/neuroscifi/acceptance/continual"
    judges = [p for p in evaluator.rglob("*") if p.suffix in (".py", ".json")]
    package = live.package_beside(executable) if executable else None
    status, since = _git(repo, "status", "--porcelain"), frozen and _git(repo, "diff", "--name-only", frozen, "HEAD")
    return {"commit": (_git(repo, "rev-parse", "HEAD") or "").strip() or None,
            "clean": None if status is None else not status.strip(),
            "frozen_same": since is not None and all(n.startswith("docs/") for n in since.splitlines()),
            "evaluator": live.digest_of(repo, [*judges, *(repo / "scripts/continual" / name for name in TOOLS)]),
            "package": live.digest_of(source, source.rglob("*.py")),
            "installed": live.digest_of(package, package.rglob("*.py")) if package else None,
            "qualification": live.digest_of(repo, [repo / "release/QUALIFIED.json"])}


def model_service(model: dict) -> tuple[str, str]:
    """Whether the profile's local model endpoint answers and lists its model. Only an address of this machine is asked."""
    url, name = str(model.get("url") or ""), model.get("name") or ""
    host = urlsplit(url).hostname or ""
    try:
        local = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        local = False
    if not local:
        return "absent", "the profile names no model on this machine"
    try:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        with opener.open(f"{url.rstrip('/')}/models", timeout=5) as answer:
            listed = [m["id"] for m in json.load(answer)["data"]]
    except urllib.error.HTTPError as error:
        if error.code in (401, 403):
            return "unchecked", "the endpoint answers but asks for its key; a person confirms the model"
        return "absent", f"the endpoint answers with status {error.code}"
    except (OSError, ValueError, KeyError, TypeError):
        return "absent", f"nothing answers at {url}"
    if not listed or name and name not in listed:
        return "absent", f"the endpoint does not serve {name or 'any model'}"
    return "present", name or listed[0]


def unit_gap(unit: Path | None, executable: Path, db: Path) -> str:
    """'' when the unit's file says what the run needs, else the gap. The user service manager hands its own FOLDERS to every
    unit, so each of them must be named in an UnsetEnvironment= line, or be set once, in an Environment= line of its own,
    to a full path that is not in one of the account's own homes. Only this file is read, no drop-in of it."""
    try:
        text = unit.read_text() if unit else None
    except OSError:
        text = None
    if text is None:
        return "no unit file at the path given"
    missing = [str(w) for w in (executable, db, "Restart=on-failure") if str(w) not in text]
    if missing:
        return f"the unit does not say: {', '.join(missing)}"
    home = re.findall(r'^Environment="?HOME=([^"\n]+)"?$', text, re.M)
    if len(home) != 1 or os.path.realpath(home[0]) in map(os.path.realpath, live.homes()):
        return "the unit sets no home folder of its own (Environment=HOME=...)"
    cleared: set[str] = set()
    for names in re.findall(r"^UnsetEnvironment=(.*)$", text, re.M):
        cleared = cleared | set(names.split()) if names.strip() else set()         # (an empty line takes back those before)
    kept = []
    for name in FOLDERS:
        values = re.findall(rf'^Environment="?{name}=(/[^"\s%]*)"?$', text, re.M)
        apart = len(values) == text.count(f"{name}=") == 1 and not any(
            Path(os.path.realpath(values[0])).is_relative_to(os.path.realpath(own)) for own in live.homes())
        if name not in cleared and not apart:
            kept.append(name)
    if kept:
        return f"the unit keeps the account's own {', '.join(kept)}: name them in UnsetEnvironment=, or set each to a " \
               "full path outside your own home"
    return ""


def look(db, executable, unit, clock: live.Clock, repo: Path = REPO):
    """The whole preflight: its lines, what was captured, the registration and the build."""
    db, executable = live.guard(db), live.guard(executable)
    said = live.registration(repo / "docs/continual")
    made = build(repo, executable, said["frozen"])
    with tempfile.TemporaryDirectory() as scratch:
        taken = live.take(db, Path(scratch)) if db.is_file() else None
        model = json.loads(live.settings(taken.profile).get("inference", "{}")) if taken else {}
        try:
            live.decision()
            undecided = ""
        except live.Refused as gap:
            undecided = str(gap)
        service = {"package": made["installed"], "unit_gap": unit_gap(unit, executable, db),
                   "running_gap": live.running(taken.beat if taken else None, clock.now, executable, db),
                   "model": model_service({"url": model.get("base_url"), "name": model.get("model")}),
                   "decision_gap": undecided}
        lines, captured = live.preflight(live.host_facts(db), made, said, service, taken, clock.now)
    return lines, captured, said, made


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check what the five-night run needs. Changes nothing.")
    parser.add_argument("--db", required=True, help="the test profile's database, never your own")
    parser.add_argument("--executable", required=True, help="the installed nsf the service runs")
    parser.add_argument("--unit", type=Path, help="the service's unit file")
    parser.add_argument("--simulated-now", type=float, help="rehearse at this time; the result is labelled simulated")
    parser.add_argument("--out", type=Path, help="write the lines and what was captured here as JSON")
    args = parser.parse_args(argv)
    clock = live.real_clock() if args.simulated_now is None else live.injected_clock(args.simulated_now)
    try:
        out = live.outside(args.out, args.db) if args.out else None
        lines, captured, _, _ = look(args.db, args.executable, args.unit, clock)
    except live.Refused as why:
        print(f"preflight: refused: {why}.", file=sys.stderr)
        return 2
    for x in lines:
        print(f"{x.state:<10} {x.name:<20} {x.says}")
    absent = [x.name for x in lines if x.state == "absent"]
    names = ", ".join(absent)
    print(f"\n{f'not ready: {len(absent)} absent ({names})' if absent else 'nothing is absent'}. Nothing was installed, started or changed.")
    if out:
        out.write_text(json.dumps({"label": "simulated" if clock.injected else "live", "lines": [asdict(x) for x in lines],
                                   "captured": captured}, indent=1, sort_keys=True) + "\n")
    return 1 if absent else 0


if __name__ == "__main__":
    raise SystemExit(main())
