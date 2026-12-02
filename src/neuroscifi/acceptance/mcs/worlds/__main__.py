"""python -m neuroscifi.acceptance.mcs.worlds [--family F ...] [--instances N] [--split S] [--index I]

Prints, for each family (default B-mixed and B-sparse) over the first N instances (default 200) of a public split
(default development): the counts; the realised coverage of every meta-range (how many instances' draws fall in each
tenth of it) and the per-instance parameters; the readings per scored scope at 14, 30 and 100 cycles (the exposure
arithmetic of EVALUATION_PLAN 5); the change points per instance and their relation to the reading rate; the mean
segment length in readings; and the digest of instance I. Writes nothing.
"""
from __future__ import annotations

import argparse
import math

import numpy as np

from . import draws
from .streams import PUBLIC_SPLITS, Domain

BANDS = ((0, 48, "under 48 (sparse)"), (48, 240, "48 to 239 (moderate)"), (240, 10**9, "240 and more (dense)"))


def _q(values) -> str:
    v = np.asarray(values, dtype=float)
    if not len(v):
        return "none"
    p = np.percentile(v, [0, 10, 50, 90, 100])
    return (f"min {p[0]:.4g}  p10 {p[1]:.4g}  median {p[2]:.4g}  mean {v.mean():.4g}  p90 {p[3]:.4g}  "
            f"max {p[4]:.4g}  (n {len(v)})")


def _coverage(worlds: list) -> list[str]:
    """Per drawn quantity: instances per tenth of its meta-range, and the per-instance values."""
    lines = []
    for name in worlds[0].truth["positions"]:
        pos = [w.truth["positions"][name] for w in worlds]
        draws_ = [p for item in pos for p in (item if isinstance(item, list) else [item])]
        tenths = np.bincount(np.minimum(9, (np.asarray(draws_) * 10).astype(int)), minlength=10)
        key = "stable" if name == "stable_share" else name
        values = [w.truth["ranges"]["regime_weights"]["stable"] if key == "stable" else w.truth["ranges"][key]
                  for w in worlds]
        if isinstance(values[0], list):
            shown = f"lower {_q([v[0] for v in values])}; upper {_q([v[1] for v in values])}"
        else:
            shown = _q(values)
        lines.append(f"    {name:20} per tenth {' '.join(f'{c:2d}' for c in tenths)} | {shown}")
    return lines


def summary(family: str, worlds: list) -> list[str]:
    lines = [f"== {family}: {len(worlds)} instances of {worlds[0].truth['tag']}, horizon {worlds[0].horizon} =="]
    scopes = [s for w in worlds for s in w.truth["scopes"]]
    for channel in ("camera", "word", "reference"):
        per = [sum(s["channel"] == channel for s in w.truth["scopes"]) for w in worlds]
        lines.append(f"  {channel:9} per instance: {_q(per)}")
    lines.append(f"  readings per instance: {_q([len(w.readings) for w in worlds])}")
    variants = sorted({w.truth['variant'] for w in worlds if w.truth['variant']})
    if variants:
        lines.append("  variants: " + ", ".join(f"{v} {sum(w.truth['variant'] == v for w in worlds)}" for v in variants))
    if worlds[0].truth["positions"] is not None:
        lines.append("  coverage of each meta-range (instances' draws per tenth) | the per-instance values:")
        lines += _coverage(worlds)
    scored = [s for s in scopes if s["scored"]]
    lines.append(f"  realised error (scored scopes): {_q([s['error'] for s in scored])}")
    lines.append(f"  realised rate per cycle (scored): {_q([s['rate'] for s in scored])}")
    lines.append("  regimes (scored): " + ", ".join(f"{r} {sum(s['regime'] == r for s in scored)}"
                                                    for r in draws.REGIMES))
    lines.append(f"  late-born scored scopes: {sum(s['late_born'] for s in scored)} of {len(scored)}; dormant "
                 f"{sum(s['dormant'] is not None for s in scored)}")
    lines.append(f"  rate x 100 cycles (readings if present and awake throughout): "
                 f"{_q([s['rate'] * 100 for s in scored])}")
    horizon = worlds[0].horizon
    for h in draws.HORIZONS:
        if h > horizon:
            continue
        counts, total = [], 0
        for w in worlds:
            per = {s["root"]: 0 for s in w.truth["scopes"] if s["scored"]}
            for r in w.readings:
                if r["cycle"] <= h and r["root"] in per:
                    per[r["root"]] += 1
            counts += per.values()
            total += sum(per.values())
        c = np.asarray(counts)
        bands = "; ".join(f"{name} {np.mean((c >= lo) & (c < hi)):.3f} of scopes, "
                          f"{c[(c >= lo) & (c < hi)].sum() / max(1, total):.3f} of readings" for lo, hi, name in BANDS)
        lines.append(f"  readings per scored scope at {h:3} cycles: {_q(counts)}")
        lines.append(f"      zero readings: {np.mean(c == 0):.3f} of scopes; {bands}")
    lines.append(f"  change points per instance: {_q([len(w.truth['change_points']) for w in worlds])}")
    rows = []                                         # changing scored scopes: (rate, alive cycles, changes, readings)
    for w in worlds:
        changes, reads = {}, {}
        for c in w.truth["change_points"]:
            changes[c["root"]] = changes.get(c["root"], 0) + 1
        for r in w.readings:
            reads[r["root"]] = reads.get(r["root"], 0) + 1
        for s in w.truth["scopes"]:
            if s["scored"] and s["regime"] in draws.CHANGING:
                rows.append((s["rate"], horizon - s["birth"] + 1, changes.get(s["root"], 0), reads.get(s["root"], 0)))
    if len(rows) > 2:
        rate, alive, ch, rd = (np.asarray(x, dtype=float) for x in zip(*rows))
        x, y = np.log(rate), ch / alive
        slope = np.polyfit(x, y, 1)[0]
        resid = y - np.polyval(np.polyfit(x, y, 1), x)
        se = math.sqrt(resid.var(ddof=2) / ((x - x.mean()) ** 2).sum())
        lines.append(f"  changes per alive cycle against log reading rate (changing scored scopes, n {len(rows)}): "
                     f"slope {slope:.5f} (se {se:.5f}, t {slope / se:.2f}); correlation of the change count with the "
                     f"rate {np.corrcoef(rate, ch)[0, 1]:.3f}")
        segment = rd / (ch + 1)
        order = np.argsort(rd)
        dense = order[int(0.8 * len(rd)):]
        middle = order[int(0.4 * len(rd)):max(int(0.6 * len(rd)), int(0.4 * len(rd)) + 1)]
        lines.append(f"  mean segment length in readings (readings / (changes + 1)), changing scored scopes: dense "
                     f"fifth {segment[dense].mean():.1f} (readings {rd[dense].mean():.1f}, changes "
                     f"{ch[dense].mean():.2f}); median scopes (40th to 60th percentile) {segment[middle].mean():.1f} "
                     f"(readings {rd[middle].mean():.1f}, changes {ch[middle].mean():.2f}); all {segment.mean():.1f}")
    return lines


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.mcs.worlds", description=__doc__)
    parser.add_argument("--family", action="append", choices=draws.FAMILIES,
                        help="a family (repeatable; default B-mixed and B-sparse)")
    parser.add_argument("--instances", type=int, default=200)
    parser.add_argument("--split", default="development", choices=PUBLIC_SPLITS)
    parser.add_argument("--horizon", type=int, default=draws.MAX_HORIZON)
    parser.add_argument("--index", type=int, default=0, help="the instance whose digest is printed")
    args = parser.parse_args(argv)
    if args.instances < 1:
        parser.error("--instances is at least 1")
    domain = Domain.public(args.split)
    print(f"per-cycle hazard meta-range {draws.HAZARD_PER_CYCLE} (K = {draws.READINGS_PER_CYCLE} readings per alive "
          f"cycle at the centre); pair gap {draws.PAIR_GAP_CYCLES} cycles; ramp {draws.RAMP_CYCLES} cycles")
    for family in args.family or ["B-mixed", "B-sparse"]:
        worlds = [draws.draw(domain, family, i, horizon=args.horizon) for i in range(args.instances)]
        print("\n".join(summary(family, worlds)))
        one = draws.draw(domain, family, args.index, horizon=args.horizon)
        print(f"  instance {args.index}: digest {draws.digest(one)}  evidence digest {draws.evidence_digest(one)}  "
              f"readings {len(one.readings)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
