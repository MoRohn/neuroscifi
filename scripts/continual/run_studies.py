#!/usr/bin/env python3
"""Runs the parts of the continual-learning studies that addendum 1 of the registration leaves possible.

    PYTHONPATH=src python scripts/continual/run_studies.py rehearse OUT [--jobs N]
    PYTHONPATH=src python scripts/continual/run_studies.py faults OUT
    PYTHONPATH=src python scripts/continual/run_studies.py mechanics OUT
    PYTHONPATH=src python scripts/continual/run_studies.py diagnostic OUT --set FOLDER --sha256 HASH

`rehearse` plays two development streams of each diagnostic design, small, in every copy that can be run; what it writes is
not evidence. `mechanics` runs sections 10.2 and 10.6 on development material, as far as they go. `diagnostic` opens a sealed
set: once, with the published hash, and only when the registration names the frozen commit; so it plays every design of the
set in that one opening. A copy whose run ends in an error is reported as failed beside the others. OUT is a new or empty folder; the profiles are made under OUT/scratch and removed.

Each copy is a process of its own (actor.py) with its own HOME and PYTHONPATH. Copy A runs from a git worktree of the
original commit that `original_tree` makes under OUT/scratch and removes at the end: no file of this branch but actor.py is
in that process.
"""
from __future__ import annotations

import argparse
import contextlib
import json
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from neuroscifi.acceptance.continual import arms, faults, run, streams  # noqa: E402

ACTOR = ROOT / "scripts" / "continual" / "actor.py"
REGISTRATION = ROOT / "docs" / "continual" / "PREREGISTRATION.md"
ANSWER_LIMIT = 900.0                                    # seconds without an answer after which a copy is stopped
SMALL = {"outcome": streams.Design(2), "recursive": streams.Design(2, 1, (("original", 0), ("late", 2)))}
SEEDS = {"outcome": (71, 72), "recursive": (73, 74)}
DAYS = (28, 75)                                         # 10.2: how many scripted days (the registered least), and their seed
FROZEN = ("src", "scripts/continual")                   # what may not change after the frozen commit


def _git(*args: str, at: Path = ROOT) -> str:
    return subprocess.run(["git", "-C", str(at), *args], check=True, capture_output=True, text=True).stdout.strip()


class Process:
    """A copy's process: one JSON line in, one out."""

    def __init__(self, root: Path, tree: Path):
        home = root / "home"
        for path in (home, root / "tmp"):
            path.mkdir(mode=0o700, exist_ok=True)
        # Nothing of the caller's environment goes in: no home, no key, no address of a service.
        env = {"HOME": str(home), "TMPDIR": str(root / "tmp"), "XDG_RUNTIME_DIR": str(root / "tmp"), "TZ": "UTC",
               "LANG": "C.UTF-8", "PATH": "/usr/bin:/bin", "PYTHONPATH": str(tree / "src"), "PYTHONDONTWRITEBYTECODE": "1"}
        self.errors = (root / "actor.log").open("a")
        self.child = subprocess.Popen([sys.executable, "-P", str(ACTOR), "--root", str(root)], stdin=subprocess.PIPE,
                                      stdout=subprocess.PIPE, stderr=self.errors, text=True, env=env, cwd=root)

    def do(self, **command) -> dict:
        import select
        try:
            self.child.stdin.write(json.dumps(command) + "\n")
            self.child.stdin.flush()
        except BrokenPipeError:
            raise run.Died("the copy's process is gone") from None
        if not select.select([self.child.stdout], [], [], ANSWER_LIMIT)[0]:
            self.child.kill()
            raise run.Died("the copy's process gave no answer")
        line = self.child.stdout.readline()
        if not line:
            raise run.Died(f"the copy's process ended ({self.child.wait(30)}) at {command['do']}")
        return json.loads(line)

    def close(self) -> None:
        with contextlib.suppress(BrokenPipeError):
            self.child.stdin.close()
        try:
            self.child.wait(60)
        except subprocess.TimeoutExpired:
            self.child.kill()
            self.child.wait(30)
        self.child.stdout.close()
        self.errors.close()


def door(original: Path | None = None):
    """What run.Copy opens a copy with: the tree is the one that the copy's configuration names."""
    def opened(root: Path, config) -> Process:
        if config["source"] == "original" and original is None:
            raise run.Refused("copy A runs from a tree of its own, and none was given")
        return Process(root, original if config["source"] == "original" else ROOT)
    return opened


@contextlib.contextmanager
def original_tree(folder: Path):
    """An unedited checkout of the original commit at `folder`, removed afterwards."""
    _git("worktree", "add", "--detach", str(folder), arms.ORIGINAL)
    try:
        if _git("rev-parse", "HEAD", at=folder) != arms.ORIGINAL or _git("status", "--porcelain", at=folder):
            raise run.Refused("copy A is the original commit, unedited")
        yield folder
    finally:
        _git("worktree", "remove", "--force", str(folder))


def unchanged(commit: str) -> bool:
    """Whether what runs here is the frozen commit's, with nothing changed or added."""
    try:
        return not _git("diff", "--name-only", commit, "--", *FROZEN) and not _git(
            "status", "--porcelain", "--untracked-files=all", "--", *FROZEN)
    except subprocess.CalledProcessError:
        return False


def _write(path: Path, value) -> None:
    path.write_text(json.dumps(value, indent=1, sort_keys=True) + "\n")


def _copies(sections) -> tuple[dict, list]:
    """{key: (configuration, ["10.1 both", ...])} of the copies that can be run, and what cannot be, with the reason."""
    runs, lacking = {}, []
    for section in sections:
        for arm in arms.STUDIES[section].arms:
            name = f"{section} {arm.name}"
            if arm.lacks:
                lacking.append({"copy": name, "not_run": arm.lacks})
                continue
            config = arms.config(section, arm.name)
            runs.setdefault(arms.key(config), (config, []))[1].append(name)
    return runs, lacking


def play_designs(loaded, designs: dict, out: Path, *, use: str, jobs: int) -> dict:
    """Every copy that can be run over every stream of each design: {design: [its diagnostics]}. `designs` maps a design's
    name to the sections whose copies it serves."""
    scratch = out / "scratch"
    scratch.mkdir(mode=0o700)
    found, lacking = {}, []
    with original_tree(scratch / "A") as original, ThreadPoolExecutor(jobs) as pool:
        waiting = []
        for design, sections in designs.items():
            runs, lacks = _copies(sections)
            lacking += lacks
            for key, (config, names) in runs.items():
                waiting.append((design, names, pool.submit(
                    run.diagnostic, loaded, design, config, door=door(original), scratch_root=scratch / design, out=out,
                    use=use, name=f"{design}.{key}")))
        for design, names, result in waiting:
            try:
                one = result.result()
            except Exception as error:                  # a set is not opened again: what the other copies gave is kept
                one = {"use": use, "design": design, "failed": type(error).__name__, "why": str(error)}
            found.setdefault(design, []).append(one | {"copies": names})
    shutil.rmtree(scratch)
    return {"use": use, "diagnostics": found, "not_run": lacking}


OUTCOME, RECURSIVE = ("10.1", "10.3", "10.4", "10.5"), ("11",)
SECTIONS = {"diagnostic-outcome": OUTCOME, "diagnostic-recursive": RECURSIVE}


def _study(loaded, designs: dict, out: Path, *, use: str, jobs: int) -> dict:
    """The planted control over the offered needs of a set, then every copy (section 7: the control runs in every study)."""
    needs = [n for s in loaded["streams"] for n in streams.needs(s["needs"])]
    return {"control": run.control(needs, out / "control.jsonl")} | play_designs(loaded, designs, out, use=use, jobs=jobs)


def mechanics(out: Path, *, days=None) -> dict:
    """10.2 over scripted days and 10.6 over the one development profile. Neither has what the registration asks for."""
    (out / "days").mkdir()
    (out / "profile").mkdir()
    profile = faults.maintenance(out / "profile", door(), faults.DEV_PROFILE)
    return {"use": run.STUDY, "label": run.label("scripted", "injected"), "model": "scripted",
            "10.2": faults.days_study(out / "days", door(), days or faults.scripted_days(*DAYS)),
            "10.6": {"profiles": [profile], "verdict": faults.maintenance_verdict([profile])}}


def rehearse(out: Path, *, jobs: int = 4, sections=(OUTCOME, RECURSIVE)) -> dict:
    """Two small development streams per diagnostic design. Not evidence, and every file says so."""
    began = time.monotonic()
    out = run.scratch(out)
    built = streams.build("dev", {name: (design, list(SEEDS[name])) for name, design in SMALL.items()})
    (out / "set").mkdir(mode=0o700)
    loaded = streams.load(out / "set" / "dev", streams.write(out / "set", built))
    report = _study(loaded, dict(zip(SMALL, sections)), out, use=run.REHEARSAL, jobs=jobs)
    report["minutes"] = round((time.monotonic() - began) / 60, 2)
    _write(out / "report.json", report)
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="The parts of the continual-learning studies that can be run.")
    sub = parser.add_subparsers(dest="what", required=True)
    for name in ("rehearse", "faults", "mechanics", "diagnostic"):
        one = sub.add_parser(name)
        one.add_argument("out", type=Path)
        one.add_argument("--jobs", type=int, default=4)
        if name == "diagnostic":
            one.add_argument("--set", type=Path, required=True)
            one.add_argument("--sha256", required=True)
    args = parser.parse_args(argv)
    try:
        if args.what == "rehearse":
            report = rehearse(args.out, jobs=args.jobs)
        elif args.what == "faults":
            out = run.scratch(args.out)
            report = faults.study(out, door(), use=run.STUDY)
            _write(out / "report.json", report)
        elif args.what == "mechanics":
            out = run.scratch(args.out)
            report = mechanics(out)
            _write(out / "report.json", report)
        else:
            out = run.scratch(args.out)
            loaded = run.open_set(args.set, args.sha256, registration=REGISTRATION.read_text(), unchanged=unchanged)
            report = _study(loaded, SECTIONS, out, use=run.STUDY, jobs=args.jobs)
            _write(out / "report.json", report)
    except run.Refused as why:
        print(f"refused: {why}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=1, sort_keys=True))
    return int(any("failed" in one for found in report.get("diagnostics", {}).values() for one in found))


if __name__ == "__main__":
    raise SystemExit(main())
