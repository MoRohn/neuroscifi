"""Lane FX7 (the fourth security review's M1): what the PDF cross-reference chain walk costs on flood files.

    PYTHONPATH=src python scripts/omnimind_fx7/evidence.py floods [--sizes 1,4,64] [--timeout 120] [--json OUT]
    PYTHONPATH=src python scripts/omnimind_fx7/evidence.py one NAME MIB
    PYTHONPATH=src python scripts/omnimind_fx7/evidence.py summary --floods AFTER.json [--before BEFORE.json]
        [--relater FX5.json] [--ordinary BEFORE.jsonl AFTER.jsonl] [--out PATH]

`floods` builds every construction of tests/artifacts/fx7_floods.py at each size (MiB) and times
`pdf.xref_chain_state` alone on it, each in its own child process (address space capped at 3 GiB, wall timeout), so
a slow or crashing walk is measured, not waited for. One line per construction and size: the state, the seconds of
the walk alone (building the file is not timed), the budget consumed and the budget's limit. `one` is the child.
Measured on this machine; nothing is extrapolated. `summary` writes docs/quality/evidence/omnimind_fx7.json from a
`floods` run after the change (and, when given, one before it at the sizes it could finish), the relater figures of
`scripts/omnimind_fx5/evidence.py --spent` and two runs of the same ordinary PDFs (one JSON line per file with its
chain state and decode outcome) before and after.
"""
from __future__ import annotations

import argparse
import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "artifacts"))


def one(name: str, mib: float) -> dict:
    resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
    import fx7_floods as F
    from neuroscifi.artifacts.adapters import pdf
    data = F.FLOODS[name][0](int(mib * (1 << 20)))
    used = []
    start = time.perf_counter()
    try:
        state = pdf.xref_chain_state(data, spent=used) if "spent" in pdf.xref_chain_state.__code__.co_varnames \
            else pdf.xref_chain_state(data)               # the walk before lane FX7 counts nothing
        error = None
    except Exception as exc:                      # measured: an old walk may crash on a long number
        state, error = None, type(exc).__name__
    seconds = time.perf_counter() - start
    return {"name": name, "mib": mib, "bytes": len(data), "state": state, "error": error,
            "seconds": round(seconds, 3), "spent": used[0] if used else None,
            "limit": pdf.walk_limit(len(data)) if hasattr(pdf, "walk_limit") else None}


def floods(sizes: list[float], timeout: float) -> list[dict]:
    import fx7_floods as F
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    out = []
    for name in F.FLOODS:
        for mib in sizes:
            start = time.perf_counter()
            try:
                proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "one", name, str(mib)],
                                      capture_output=True, text=True, timeout=timeout, env=env)
                row = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.returncode == 0 else \
                    {"name": name, "mib": mib, "error": f"exit {proc.returncode}", "stderr": proc.stderr[-300:]}
            except subprocess.TimeoutExpired:
                row = {"name": name, "mib": mib, "error": f"killed after {timeout:g} s"}
            row["wall"] = round(time.perf_counter() - start, 2)
            print(json.dumps(row), flush=True)
            out.append(row)
    return out


def summary(args) -> dict:
    import fx7_floods as F
    after = json.loads(Path(args.floods).read_text())
    before = json.loads(Path(args.before).read_text()) if args.before else []
    table = {}
    for name, (_, about) in F.FLOODS.items():
        row = {"about": about, "after": {}, "before": {}}
        for r in after:
            if r["name"] == name:
                row["after"][f"{r['mib']:g} MiB"] = {k: r.get(k) for k in ("state", "seconds", "spent", "limit", "error")}
        for r in before:
            if r["name"] == name:
                row["before"][f"{r['mib']:g} MiB"] = {k: r.get(k) for k in ("state", "seconds", "error")}
        table[name] = row
    at64 = [r["seconds"] for r in after if r.get("mib") == 64 and r.get("seconds") is not None]
    value = {"label": "OMNIMIND lane FX7: the PDF chain walk's cost on flood files (xref_chain_state alone, each in a "
                      "capped child, this machine) and the relater's count rule; development numbers",
             "floods": table, "constructions": len(table), "review_constructions": list(F.REVIEW),
             "max_seconds_at_64_mib": max(at64) if at64 else None,
             "every_64_mib_run_finished": len(at64) == len(table)}
    if args.relater:
        rel = json.loads(Path(args.relater).read_text())
        value["relater"] = {k: rel[k] for k in ("relater", "cross_development", "opened_cross") if k in rel}
    if args.ordinary:
        old = {json.loads(x)["f"]: json.loads(x) for x in Path(args.ordinary[0]).read_text().splitlines() if x}
        new = {json.loads(x)["f"]: json.loads(x) for x in Path(args.ordinary[1]).read_text().splitlines() if x}

        def strip(d):
            return {k: v for k, v in d.items() if k != "chain_s"}
        value["ordinary_pdfs"] = {"files": len(old), "identical": sum(strip(old[f]) == strip(new.get(f, {})) for f in old),
                                  "answered_after": sum(new[f]["out"] == "answered" for f in new),
                                  "refused_after": sum(new[f]["out"] == "refused" for f in new),
                                  "max_chain_seconds_after": max(x.get("chain_s", 0) for x in new.values())}
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    f = sub.add_parser("floods")
    f.add_argument("--sizes", default="1,4,64")
    f.add_argument("--timeout", type=float, default=120.0)
    f.add_argument("--json", default=None)
    m = sub.add_parser("summary")
    m.add_argument("--floods", required=True)
    m.add_argument("--before", default=None)
    m.add_argument("--relater", default=None)
    m.add_argument("--ordinary", nargs=2, default=None)
    m.add_argument("--out", default=str(ROOT / "docs" / "quality" / "evidence" / "omnimind_fx7.json"))
    o = sub.add_parser("one")
    o.add_argument("name")
    o.add_argument("mib", type=float)
    args = parser.parse_args(argv)
    if args.command == "one":
        print(json.dumps(one(args.name, args.mib)))
        return 0
    if args.command == "summary":
        text = json.dumps(summary(args), indent=1, sort_keys=True) + "\n"
        Path(args.out).write_text(text)
        print(f"wrote {args.out} ({len(text.encode())} bytes)")
        return 0
    rows = floods([float(x) for x in args.sizes.split(",")], args.timeout)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
