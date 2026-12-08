#!/usr/bin/env python3
"""The snapshot-based longitudinal report of one individual (package S2-B; docs/sleep/PREREGISTRATION.md section 8,
"What the snapshot-based longitudinal report will and will not show").

  python scripts/sleep_longitudinal.py PATH/TO/INDIVIDUAL.sqlite [--json OUT]

It opens the individual's database READ ONLY and reads its `sleep_snapshots` (one dated row a day while sleep is on:
numbers, counts and ids the product's own builders returned) and the states of its `sleep_cycles`. It reports each
day, and the 7, 14 and 30-day windows that end on the newest snapshot's day. A window the snapshots do not reach back
over (its first day is before the oldest snapshot) prints "not run": no number is written for it. For each window:
the days with a snapshot, the cycles of those days by state and close reason, the windows recorded as missed, and for
every number the snapshots hold the first and last value in the window, the change, the least and the greatest.

It computes nothing it has no data for. It scores no probe and reads no truth (a live individual has no generator),
compares with no other arm, and says nothing of gain, durable or not, or of any held-out set: its numbers describe one
individual and its owner.
"""

from __future__ import annotations

import argparse
from contextlib import closing
import datetime
import json
from pathlib import Path
import sqlite3
import sys

HORIZONS = (7, 14, 30)


def _leaves(value, path=()):
    """(dotted path, number) for every number of a snapshot record (booleans are not numbers here)."""
    if isinstance(value, dict):
        for k in sorted(value):
            yield from _leaves(value[k], path + (str(k),))
    elif isinstance(value, list):
        for i, v in enumerate(value):
            yield from _leaves(v, path + (str(i),))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        yield ".".join(path), value


def _tables(db) -> set:
    return {
        name
        for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }


def read(path) -> dict:
    """{"days": [...], "cycles": {cycle_id: (state, close_reason)}, "missed": [window_start, ...]} of one individual,
    read only."""
    path = Path(path)
    if not path.is_file():
        raise SystemExit(f"{path}: no such individual file")
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        tables = _tables(db)
        days = []
        if "sleep_snapshots" in tables:
            for day, cycle_id, created_at, record in db.execute(
                "SELECT day, cycle_id, created_at, record FROM sleep_snapshots ORDER BY day"
            ):
                days.append(
                    {
                        "day": day,
                        "cycle_id": cycle_id,
                        "created_at": created_at,
                        "record": json.loads(record),
                    }
                )
        cycles, missed = {}, []
        if "sleep_cycles" in tables:
            for cid, state, reason, start in db.execute(
                "SELECT id, state, close_reason, window_start FROM sleep_cycles"
            ):
                cycles[cid] = (state, reason)
                if state == "missed":
                    missed.append(start)
    return {"days": days, "cycles": cycles, "missed": missed}


def report(data) -> dict:
    """The per-day lines and the windows (HORIZONS); a window the snapshots do not cover is "not run"."""
    days = data["days"]
    out = {"snapshots": len(days), "days": [], "windows": {}}
    for d in days:
        state, reason = data["cycles"].get(d["cycle_id"], (None, None))
        out["days"].append(
            {"day": d["day"], "cycle_state": state, "close_reason": reason}
        )
    if not days:
        out["windows"] = {f"{h}-day": "not run" for h in HORIZONS}
        return out
    newest = datetime.date.fromisoformat(days[-1]["day"])
    oldest = datetime.date.fromisoformat(days[0]["day"])
    for h in HORIZONS:
        first = newest - datetime.timedelta(days=h - 1)
        if first < oldest:
            out["windows"][f"{h}-day"] = "not run"
            continue
        inside = [
            d for d in days if first <= datetime.date.fromisoformat(d["day"]) <= newest
        ]
        states, reasons = {}, {}
        for d in inside:
            state, reason = data["cycles"].get(d["cycle_id"], (None, None))
            if state is not None:
                states[state] = states.get(state, 0) + 1
            if reason is not None:
                reasons[reason] = reasons.get(reason, 0) + 1
        start = datetime.datetime.combine(
            first, datetime.time(), datetime.UTC
        ).timestamp()
        end = datetime.datetime.combine(
            newest + datetime.timedelta(days=1), datetime.time(), datetime.UTC
        ).timestamp()
        numbers = {}
        for d in inside:
            for key, value in _leaves(d["record"]):
                numbers.setdefault(key, []).append(value)
        out["windows"][f"{h}-day"] = {
            "from": first.isoformat(),
            "to": newest.isoformat(),
            "days_with_snapshot": len(inside),
            "cycles_by_state": states,
            "close_reasons": reasons,
            "missed_windows_utc": sum(
                1 for s in data["missed"] if s is not None and start <= s < end
            ),
            "numbers": {
                k: {
                    "first": v[0],
                    "last": v[-1],
                    "change": v[-1] - v[0],
                    "least": min(v),
                    "greatest": max(v),
                    "days": len(v),
                }
                for k, v in sorted(numbers.items())
            },
        }
    return out


def lines(rep) -> list:
    out = [f"snapshots: {rep['snapshots']}"]
    for d in rep["days"]:
        out.append(
            f"  {d['day']}: cycle {d['cycle_state'] or 'unknown'}"
            + (f" ({d['close_reason']})" if d["close_reason"] else "")
        )
    for name, w in rep["windows"].items():
        if w == "not run":
            out.append(f"{name} window: not run")
            continue
        out.append(
            f"{name} window {w['from']} to {w['to']}: {w['days_with_snapshot']} days with a snapshot; cycles "
            f"{json.dumps(w['cycles_by_state'], sort_keys=True)}; close reasons "
            f"{json.dumps(w['close_reasons'], sort_keys=True)}; missed windows (UTC days) "
            f"{w['missed_windows_utc']}"
        )
        for key, v in w["numbers"].items():
            out.append(
                f"  {key}: first {v['first']:g}, last {v['last']:g}, change {v['change']:+g}, least "
                f"{v['least']:g}, greatest {v['greatest']:g} ({v['days']} days)"
            )
    return out


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("individual", help="the individual's database file")
    p.add_argument("--json", help="also write the report as JSON to this file")
    args = p.parse_args(argv)
    rep = report(read(args.individual))
    print("\n".join(lines(rep)))
    if args.json:
        Path(args.json).write_text(json.dumps(rep, indent=1) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
