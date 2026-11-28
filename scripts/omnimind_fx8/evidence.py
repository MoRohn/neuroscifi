"""Lane FX8 (the fifth security review's M1 and L2): what the PDF chain walk and the page-count search cost on flood
files, each run in its own child process (address space capped at 3 GiB, wall timeout).

    PYTHONPATH=src python scripts/omnimind_fx8/evidence.py floods [--sizes 1,4,64] [--timeout 120] [--src SRC]
                                                                   [--json OUT]
    PYTHONPATH=src python scripts/omnimind_fx8/evidence.py pages [--sizes 1,8,64] [--timeout 120] [--src SRC] [--json OUT]
    PYTHONPATH=src python scripts/omnimind_fx8/evidence.py one chain|facts|product NAME MIB
    PYTHONPATH=src python scripts/omnimind_fx8/evidence.py summary --floods AFTER.json [--before BEFORE.json]
        [--pages AFTER.json] [--pages-before BEFORE.json] [--extra EXTRA.json] [--out PATH]

`floods` times `pdf.xref_chain_state` alone on every construction of tests/artifacts/fx8_floods.py and
tests/artifacts/fx7_floods.py at each size (MiB): state, seconds of the walk alone (building the file is not timed),
the budget consumed and its limit. `pages` times `pdf.header_facts` alone and `adapters.decode` (the product path) on
page-count floods (`/Type/Pages ` repeated, the review's L2; and two alternations that match). `--src` runs the
children on another source tree (a copy of an earlier commit's `src`) for a before column. Measured on this machine;
nothing is extrapolated. `summary` writes docs/quality/evidence/omnimind_fx8.json.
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

HEAD = b"%PDF-1.7\n"
PAGES = {
    "pages_flood": (b"/Type/Pages ", "review L2: '/Type/Pages ' repeated, no /Count, no startxref"),
    "pages_count_pairs": (b"/Type/Pages /Count 1 endobj ", "own: every /Type/Pages followed by its /Count"),
    "count_pages_pairs": (b"/Count 1 obj /Type/Pages ", "own: every /Count followed by a /Type/Pages after 'obj'"),
    "pages_far_count": (b"/Type/Pages " + b" " * 2040 + b"/Count 7 ", "own: each /Count just inside the 2048-byte gap"),
}


def _builders() -> dict:
    import fx7_floods
    import fx8_floods
    out = {name: (b, about, "fx8") for name, (b, about) in fx8_floods.FLOODS.items()}
    out |= {name: (b, about, "fx7") for name, (b, about) in fx7_floods.FLOODS.items()}
    return out


def one(mode: str, name: str, mib: float) -> dict:
    resource.setrlimit(resource.RLIMIT_AS, (3 << 30, 3 << 30))
    size = int(mib * (1 << 20))
    if mode == "chain":
        data = _builders()[name][0](size)
    else:
        unit = PAGES[name][0]
        data = HEAD + unit * ((size - len(HEAD)) // len(unit))
    row = {"mode": mode, "name": name, "mib": mib, "bytes": len(data)}
    from neuroscifi.artifacts import adapters      # imported before the clock starts: only the call is timed
    from neuroscifi.artifacts.adapters import pdf
    start = time.perf_counter()
    if mode == "chain":
        used: list = []
        row["state"] = pdf.xref_chain_state(data, spent=used)
        row["spent"], row["limit"] = used[0], pdf.walk_limit(len(data))
    elif mode == "facts":
        row["pages"] = pdf.header_facts(data)["pages"]
    else:
        try:
            decoded = adapters.decode(data, name="f.pdf")
            row["outcome"] = "decoded " + decoded.detected.format
        except Exception as exc:                  # the product's named errors: the rule and reason are the result
            row["outcome"] = f"{type(exc).__name__}:{getattr(exc, 'rule', '')}:{getattr(exc, 'reason', '')}"
    row["seconds"] = round(time.perf_counter() - start, 3)
    return row


def _run(mode: str, names, sizes, timeout: float, src: str | None) -> list[dict]:
    env = dict(os.environ, PYTHONPATH=str(Path(src).resolve() if src else ROOT / "src"))
    out = []
    for name in names:
        for mib in sizes:
            start = time.perf_counter()
            try:
                proc = subprocess.run([sys.executable, str(Path(__file__).resolve()), "one", mode, name, str(mib)],
                                      capture_output=True, text=True, timeout=timeout, env=env)
                row = json.loads(proc.stdout.strip().splitlines()[-1]) if proc.returncode == 0 else \
                    {"mode": mode, "name": name, "mib": mib, "error": f"exit {proc.returncode}",
                     "stderr": proc.stderr[-300:]}
            except subprocess.TimeoutExpired:
                row = {"mode": mode, "name": name, "mib": mib, "error": f"killed after {timeout:g} s"}
            row["wall"] = round(time.perf_counter() - start, 2)
            print(json.dumps(row), flush=True)
            out.append(row)
    return out


def summary(args) -> dict:
    builders = _builders()
    after = json.loads(Path(args.floods).read_text())
    before = json.loads(Path(args.before).read_text()) if args.before else []
    table = {}
    for name, (_, about, lane) in builders.items():
        row = {"about": about, "lane": lane, "after": {}, "before": {}}
        for r in after:
            if r["name"] == name:
                row["after"][f"{r['mib']:g} MiB"] = {k: r.get(k) for k in ("state", "seconds", "spent", "limit", "error")}
        for r in before:
            if r["name"] == name:
                row["before"][f"{r['mib']:g} MiB"] = {k: r.get(k) for k in ("state", "seconds", "error")}
        table[name] = row
    at64 = [r["seconds"] for r in after if r.get("mib") == 64 and r.get("seconds") is not None]
    over = [r["name"] for r in after if r.get("spent") is not None and r["spent"] > r["limit"]]
    value = {"label": "OMNIMIND lane FX8: the PDF chain walk's and the page-count search's cost on flood files (each "
                      "in a capped child, this machine) and the relater's closed-world count rule; development numbers",
             "floods": table, "constructions": len(table), "review_constructions": ["dict_run_256x64",
                                                                                    "string_run_256x64",
                                                                                    "comment_run_256x64",
                                                                                    "dict_run_1x64"],
             "max_seconds_at_64_mib": max(at64) if at64 else None,
             "every_64_mib_run_finished": len(at64) == len(table), "runs_over_budget": over}
    if args.pages:
        pages_after = json.loads(Path(args.pages).read_text())
        pages_before = json.loads(Path(args.pages_before).read_text()) if args.pages_before else []
        value["page_count"] = {name: {"about": about,
                                      "after": {f"{r['mode']} {r['mib']:g} MiB": {k: r.get(k) for k in
                                                ("pages", "outcome", "seconds", "error")}
                                                for r in pages_after if r["name"] == name},
                                      "before": {f"{r['mode']} {r['mib']:g} MiB": {k: r.get(k) for k in
                                                 ("pages", "outcome", "seconds", "error")}
                                                 for r in pages_before if r["name"] == name}}
                               for name, (_, about) in PAGES.items()}
    if args.extra:
        value |= json.loads(Path(args.extra).read_text())
    return value


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    for cmd, sizes in (("floods", "1,4,64"), ("pages", "1,8,64")):
        f = sub.add_parser(cmd)
        f.add_argument("--sizes", default=sizes)
        f.add_argument("--timeout", type=float, default=120.0)
        f.add_argument("--src", default=None)
        f.add_argument("--only", default=None, help="comma-separated construction names")
        f.add_argument("--json", default=None)
    m = sub.add_parser("summary")
    m.add_argument("--floods", required=True)
    m.add_argument("--before", default=None)
    m.add_argument("--pages", default=None)
    m.add_argument("--pages-before", default=None)
    m.add_argument("--extra", default=None)
    m.add_argument("--out", default=str(ROOT / "docs" / "quality" / "evidence" / "omnimind_fx8.json"))
    o = sub.add_parser("one")
    o.add_argument("mode", choices=("chain", "facts", "product"))
    o.add_argument("name")
    o.add_argument("mib", type=float)
    args = parser.parse_args(argv)
    if args.command == "one":
        print(json.dumps(one(args.mode, args.name, args.mib)))
        return 0
    if args.command == "summary":
        text = json.dumps(summary(args), indent=1, sort_keys=True) + "\n"
        Path(args.out).write_text(text)
        print(f"wrote {args.out} ({len(text.encode())} bytes)")
        return 0
    sizes = [float(x) for x in args.sizes.split(",")]
    if args.command == "floods":
        names = args.only.split(",") if args.only else list(_builders())
        rows = _run("chain", names, sizes, args.timeout, args.src)
    else:
        names = args.only.split(",") if args.only else list(PAGES)
        rows = _run("facts", names, sizes, args.timeout, args.src) + _run("product", names, sizes, args.timeout,
                                                                           args.src)
    if args.json:
        Path(args.json).write_text(json.dumps(rows, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
