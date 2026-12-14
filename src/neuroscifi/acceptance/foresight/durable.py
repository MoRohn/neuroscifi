"""Durable learning on the encounter curriculum (directive section 6; lane eval, item B): the retention, adaptation and
adaptation_retention blocks of arm `full` run again on COPIES of the confirmation's individuals, each in a fresh
process (the individual closed after its run and opened again here), with the learned state frozen (no learning pass,
no new correction):

  kept      the individual as the confirmation left it (retention after a restart)
  removed   the learned state removed through the owner's command path: `nsf nervous foresight rollback --db COPY`
            until no version is in use, and `nsf nervous foresight forget-correction ID --db COPY` for every correction
  reversed  P1's correction reversed (P1's authoritative view becomes its usual reader `get_<noun>`, the rule K holds),
            stored through the store API the simulated owner uses (store.record_correction, as encounters.learning_pass
            does): it withdraws P1's earlier correction and changes nothing in K's scope (locality)

The same tasks, worlds and stand-in seeds run in every state, so the per-task outcomes pair exactly. The source
individuals are never written: the folder of each is copied first (`i/full_owner_yes-<seed>/`).

    python -m neuroscifi.acceptance.foresight.durable --source DIR --run-dir OUT --state kept|removed|reversed
        [--seeds 4,5,6,7]
"""
from __future__ import annotations

import argparse
import json
import shutil
import sqlite3
import subprocess
import sys
import time
from pathlib import Path

from . import encounters

BLOCKS = ("retention", "adaptation", "adaptation_retention")
STATES = ("kept", "removed", "reversed")
INDIVIDUAL = "full_owner_yes"


def _nsf(*argv) -> dict:
    """The owner's command, run as `nsf` runs it, in its own process; its --json answer."""
    out = subprocess.run([sys.executable, "-c", "import sys; from neuroscifi.cli import main; sys.exit(main())",
                          *argv, "--json"], capture_output=True, text=True, check=False)
    if out.returncode != 0:
        raise RuntimeError(f"nsf {' '.join(argv)}: exit {out.returncode}: {out.stderr.strip() or out.stdout.strip()}")
    return json.loads(out.stdout)


def remove(path: Path) -> dict:
    """The learned state of one individual removed through the owner's commands (module docstring)."""
    done = {"rolled_back": [], "corrections_deleted": []}
    while True:
        db = sqlite3.connect(path)
        try:
            held = db.execute("SELECT id FROM foresight_versions WHERE state='adopted'").fetchone()
            ids = [r[0] for r in db.execute("SELECT id FROM foresight_corrections")]
        finally:
            db.close()
        if held is None:
            break
        done["rolled_back"].append(_nsf("nervous", "foresight", "rollback", "--db", str(path))["rolled_back"])
    for cid in ids:
        done["corrections_deleted"].append(_nsf("nervous", "foresight", "forget-correction", cid, "--db",
                                                str(path))["deleted"])
    return done


def reverse(path: Path, seed: int) -> dict:
    """P1's correction reversed to its usual reader (module docstring)."""
    from ...foresight import config as fconfig
    from ...foresight import store as fstore
    from ...instance import store as istore
    p1 = encounters.roles(seed)["P1"]
    value = f"get_{encounters._noun(p1)}"
    db = istore.open_existing(path)
    try:
        cid = fstore.record_correction(db, fconfig.scope_key(db, "service", f"records-{p1}"), "authoritative_view",
                                       value, time.time())
        db.commit()
    finally:
        db.close()
    return {"workspace": f"records-{p1}", "value": value, "correction": cid}


def prepare(source: Path, run_dir: Path, seeds, state: str) -> dict:
    """Copies of the source individuals in run_dir, in `state` (module docstring); returns what was done."""
    out = {}
    for s in seeds:
        src = source / "i" / f"{INDIVIDUAL}-{s}"
        dst = run_dir / "i" / f"{INDIVIDUAL}-{s}"
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(src, dst, symlinks=True)
        path = dst / "i.sqlite"
        out[str(s)] = remove(path) if state == "removed" else reverse(path, s) if state == "reversed" else {}
    return out


def run(source, run_dir, seeds, state: str) -> dict:
    from ..nervous import run as harness
    source, run_dir = Path(source), Path(run_dir)
    if state not in STATES:
        raise ValueError(f"a state is one of {', '.join(STATES)}")
    run_dir.mkdir(parents=True, exist_ok=True)
    done = prepare(source, run_dir, seeds, state)
    if done:
        (run_dir / "state.json").write_text(json.dumps({"state": state, "source": str(source), "seeds": list(seeds),
                                                        "done": done}, indent=1) + "\n")
    args = harness.parse(["--run-dir", str(run_dir), "--arms", INDIVIDUAL, "--families", "C",
                          "--seeds", ",".join(str(s) for s in seeds), "--repeat-old", str(encounters.REPEAT_P),
                          "--retry-not-landed"])
    args.curriculum = lambda seed: [e.task for e in encounters.encounters(seed) if e.block in BLOCKS]
    args.curriculum_name, args.observe = encounters.CURRICULUM, encounters.observe
    out = harness.run_tasks(args)
    text = encounters.table(harness._records(run_dir / "records.jsonl"))
    (run_dir / "encounters.txt").write_text(text + "\n")
    return dict(out, encounters=text)


def compare(dirs: dict) -> str:
    """Per state: checked success and runner-says-verified by block and by workspace role (P1 holds the reversed
    correction, K the opposite rule, P2 none), reads of the second view, and the paired difference of each state from
    `kept` by template group within seed."""
    from . import paired as pairing
    states = {k: pairing.load(v) for k, v in dirs.items()}
    lines = ["development, exploratory, not evidence; a rule-based stand-in model measures the machinery", ""]
    for name, rs in states.items():
        lines.append(f"[{name}] {len(rs)} tasks")
        for block in BLOCKS:
            for role in ("P1", "K", "P2"):
                part = [r for r in rs if r["block"] == block and r["world"]["workspace_role"] == role]
                if not part:
                    continue
                ok = sum(1 for r in part if pairing.passed(r))
                said = sum(1 for r in part if (r.get("runner") or {}).get("outcome") == "verified")
                second = sum(v for r in part for t, v in r["world"]["reads"].items()
                             if t.startswith("fresh_") or t.endswith("_receipt"))
                usual = sum(v for r in part for t, v in r["world"]["reads"].items() if t.startswith("get_"))
                lines.append(f"  {block:22} {role:3} checked {ok}/{len(part)}; runner verified {said}/{len(part)}; "
                             f"second-view reads {second}; get_ reads {usual}")
    base = states.get("kept")
    for name, rs in states.items():
        if name == "kept" or base is None:
            continue
        for label, keep in (("all", lambda r: True), ("P1", lambda r: r["world"]["workspace_role"] == "P1"),
                            ("K", lambda r: r["world"]["workspace_role"] == "K")):
            p = pairing.paired([r for r in rs if keep(r)], [r for r in base if keep(r)])
            iv = "n/a" if p["low"] is None else f"[{100 * p['low']:+.1f}, {100 * p['high']:+.1f}]"
            same = sum(1 for a, b in zip(sorted((r for r in rs if keep(r)), key=lambda r: (r["seed"], r["task"])),
                                         sorted((r for r in base if keep(r)), key=lambda r: (r["seed"], r["task"])))
                       if a["checker"]["verdict"] == b["checker"]["verdict"]
                       and a["runner"]["outcome"] == b["runner"]["outcome"] and a["world"]["reads"] == b["world"]["reads"])
            lines.append(f"{name} - kept, {label}: {p['a']}/{p['tasks']} vs {p['b']}/{p['tasks']}, "
                         f"{100 * p['difference']:+.1f} points {iv} over {p['groups']} groups; tasks identical in "
                         f"verdict, runner outcome and reads: {same}/{p['tasks']}")
    return "\n".join(lines) + "\n"


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.durable")
    p.add_argument("--source", help="the full arm's run directory of the confirmation")
    p.add_argument("--run-dir")
    p.add_argument("--state", choices=STATES)
    p.add_argument("--seeds", default="4,5,6,7")
    p.add_argument("--compare", action="append", default=[], help="state=run directory (repeatable): print compare()")
    args = p.parse_args(argv)
    if args.compare:
        print(compare(dict(g.partition("=")[::2] for g in args.compare)), end="")
        return 0
    if not (args.source and args.run_dir and args.state):
        p.error("--source, --run-dir and --state are required unless --compare is given")
    out = run(args.source, args.run_dir, [int(s) for s in args.seeds.split(",") if s], args.state)
    print(out["encounters"])
    return 3 if out["stopped"] else 0


if __name__ == "__main__":
    raise SystemExit(main())


__all__ = ["BLOCKS", "STATES", "compare", "main", "prepare", "remove", "reverse", "run"]
