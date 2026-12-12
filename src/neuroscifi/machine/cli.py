"""`nsf machine`: what NeuroSciFi detects about your machine (reads only; runs nothing that changes anything).

  nsf machine facts [--json]   the operating system, the processor, the memory, the accelerators, the runtimes found,
                               which adapter set NeuroSciFi chose for it and which of its parts are not built for it
"""
from __future__ import annotations

import argparse
import json

GB = 1e9


def register(sub):
    p = sub.add_parser("machine", help="what NeuroSciFi detects about your machine (reads only)",
                       description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    msub = p.add_subparsers(dest="machine_command", required=True, metavar="COMMAND")
    facts = msub.add_parser("facts", help="the detected operating system, processor, memory and accelerators")
    facts.add_argument("--json", action="store_true", help="print the facts as JSON")
    facts.set_defaults(handler=_facts)


def report(m=None, *, run=None, which=None) -> dict:
    from . import current
    m = m or current()
    described = m.facts.describe(run=run, which=which)
    return {"adapters": m.adapters, "kernel": m.kernel, "facts": described.as_dict(),
            "outside": m.outside()}


def _value(value) -> str:
    if isinstance(value, dict) and "unreadable" in value:
        return f"cannot be read ({value['unreadable']})"
    return str(value)


def lines(out: dict) -> list[str]:
    f = out["facts"]
    memory = f["memory_total_bytes"]
    said = {"linux": "Linux", "darwin": "macOS"}.get(out["adapters"], f"not supported ({out['kernel']})")
    rows = [f"Your machine: {f['os']} {f['os_version'] or ''}".rstrip() + f", {f['arch']} ({f['arch_normalised']})",
            f"  System: {_value(f['system'])}",
            f"  Processor: {_value(f['chip'])}, {f['cpus'] or 'an unknown number of'} processors",
            "  Memory: " + (f"{memory / GB:.0f} GB" if isinstance(memory, int) else _value(memory))]
    if f["accelerators"]:
        for acc in f["accelerators"]:
            size = f", {acc['memory_bytes'] / GB:.0f} GB" if acc.get("memory_bytes") else ""
            rows.append(f"  Accelerator: {acc['name']} ({acc['kind']}{size}, memory {acc['memory_semantics']}; "
                        f"from {acc['source']})")
    else:
        rows.append("  Accelerator: none found")
    found = [name for name, path in f["runtimes"].items() if path]
    rows.append("  Runtimes found: " + (", ".join(found) if found else "none of the ones NeuroSciFi looks for"))
    rows.append(f"  NeuroSciFi's adapters: {said}")
    if out["outside"]:
        where = {"linux": "Parts that work as before, outside the adapters so far",
                 "darwin": "Parts not built for a Mac yet"}.get(out["adapters"], "Parts not built for it")
        rows.append(f"  {where}: " + ", ".join(seam.replace("_", " ") for seam in out["outside"]))
    return rows


def _facts(args) -> int:
    out = report()
    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
    else:
        print("\n".join(lines(out)))
    return 0
