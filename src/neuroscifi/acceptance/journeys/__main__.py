"""`python -m neuroscifi.acceptance.journeys OUT [--seeds S ...] [--only NAME ...]`: run the journeys on the evidence
seeds and write, under OUT (docs/release/evidence/journeys/ in the repository), one JSON per journey (assertion x seed,
each cell met / not met with its evidence), the sanitized recordings of journey A and journey B on the brief's seed
(for the website, lane j2) and README.md, the table in words. Nothing here judges: the cells are the journeys' checks.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import time

from . import harness, journey_a, journey_b, journey_c, together, updates

JOURNEYS = {"journey_a": journey_a, "journey_b": journey_b, "journey_c": journey_c, "journeys_together": together}
TITLES = {"journey_a": 'A, "What changed for my project?"',
          "journey_b": 'B, "Update the report and leave my other work alone"',
          "journey_c": 'C, "You\'ve done this before. Can you do it again?"',
          "journeys_together": "A, B and C on one individual, and the sentence composed from its records"}
PRIVATE = ("/tmp/", "/home/rohn", "claude-1000")


def table(name: str, runs: dict) -> dict:
    """{"assertions": {check: {seed: met}}, "met_on_every_seed": [...], "runs": {seed: {checks, metrics}}}."""
    names = list(JOURNEYS[name].CHECKS)
    cells = {c: {str(s): bool((r["checks"].get(c) or {}).get("met")) for s, r in runs.items()} for c in names}
    return {"journey": name, "title": TITLES[name], "simulated": True, "label": harness.RECORDING_LABEL,
            "seeds": [int(s) for s in runs], "assertions": cells,
            "met_on_every_seed": [c for c in names if all(cells[c].values())],
            "runs": {str(s): {"checks": r["checks"], "metrics": r.get("metrics")} for s, r in runs.items()}}


def scrub(text: str, workdir) -> str:
    """The evidence's form: the scratch folder as /scratch, this checkout as /repo, the home folder as /home/owner."""
    import os
    import tempfile
    for real in {str(Path(workdir).resolve()) if workdir else "", tempfile.gettempdir()} - {""}:
        text = text.replace(real, "/scratch")
    text = text.replace(str(Path(__file__).resolve().parents[4]), "/repo")
    return text.replace(os.path.expanduser("~"), "/home/owner")


def _private(text: str) -> list:
    return [w for w in PRIVATE if w in text]


def readme(tables: dict, seconds: dict) -> str:
    lines = ["# v1 acceptance journeys: evidence", "",
             "Written by `python -m neuroscifi.acceptance.journeys docs/release/evidence/journeys` (lane j1). "
             "Every run is **simulated: stand-in model**: a throwaway individual, synthetic sources on fixture hosts "
             "(`.example`), and the repository's deterministic stand-in for the answer model. No live model was "
             "called, nothing left the machine.", "",
             "The answer key (`src/neuroscifi/acceptance/journeys/updates.py`) was written before the journeys were "
             "run and is held by the checker; the product never reads it. A cell is *met* only when the check held "
             "on that seed; a failing check is reported with its evidence in the JSON file, never weakened.", ""]
    for name, t in tables.items():
        seeds = t["seeds"]
        lines += [f"## {t['title']}", "", f"`{name}.json`, seeds {', '.join(map(str, seeds))}"
                  f" ({seconds.get(name, 0):.0f} s). Met on every seed: {len(t['met_on_every_seed'])} of "
                  f"{len(t['assertions'])}.", "", "| assertion | " + " | ".join(map(str, seeds)) + " |",
                  "|---|" + "---|" * len(seeds)]
        for c, row in t["assertions"].items():
            lines.append(f"| {c} | " + " | ".join("met" if row[str(s)] else "**not met**" for s in seeds) + " |")
        if name == "journey_a":
            lines += ["", "Planted updates against the key (found = became a classed source; classed right = the "
                          "class equals the key's; false alarm = an update the key does not count as changing or "
                          "confirming, or a page the key does not hold, classed as one):", "", "| seed | planted | found | classed right | false alarms |",
                      "|---|---|---|---|---|"]
            for s in seeds:
                m = (t["runs"][str(s)]["metrics"] or {}).get("measured") or {}
                lines.append(f"| {s} | {m.get('planted', '-')} | {m.get('found', '-')} | "
                             f"{m.get('classed_right', '-')} | {m.get('false_alarms', '-')} |")
        lines.append("")
    lines += ["## Recordings", "", "`recording-a.json` and `recording-b.json`: the brief's seed "
              f"({updates.BRIEF_SEED}), the ordered Presence states from `presence/aggregator.derive()` in the form "
              "of `tests/presence/fixtures/sequences.json`, with what was shown at each step. Paths, hosts and names "
              "are synthetic; marked \"simulated: stand-in model\".", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.journeys")
    ap.add_argument("out", type=Path)
    ap.add_argument("--seeds", type=int, nargs="+", default=list(updates.EVIDENCE_SEEDS))
    ap.add_argument("--only", nargs="+", choices=list(JOURNEYS), default=list(JOURNEYS))
    ap.add_argument("--workdir", default=None)
    args = ap.parse_args(argv)
    args.out.mkdir(parents=True, exist_ok=True)
    tables, seconds = {}, {}
    for name in args.only:
        runs, began = {}, time.monotonic()
        for seed in args.seeds:
            runs[seed] = JOURNEYS[name].run(seed, workdir=args.workdir)
            if seed == updates.BRIEF_SEED and name in ("journey_a", "journey_b") and runs[seed].get("recording"):
                text = scrub(json.dumps(runs[seed]["recording"], indent=1, sort_keys=True), args.workdir) + "\n"
                leaked = _private(text)
                if leaked:
                    print(f"recording of {name} holds {leaked}: not written", file=sys.stderr)
                    return 1
                (args.out / f"recording-{name[-1]}.json").write_text(text)
            print(f"{name} seed {seed}: {sum(c['met'] for c in runs[seed]['checks'].values())} of "
                  f"{len(runs[seed]['checks'])} met", file=sys.stderr)
        seconds[name] = time.monotonic() - began
        tables[name] = table(name, runs)
        (args.out / f"{name}.json").write_text(scrub(json.dumps(tables[name], indent=1, sort_keys=True, default=str),
                                                     args.workdir) + "\n")
    (args.out / "README.md").write_text(readme(tables, seconds))
    return 0


if __name__ == "__main__":
    sys.exit(main())
