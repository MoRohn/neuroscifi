#!/usr/bin/env python3
"""Evaluate public-fixture cache trials. This command cannot change runtime settings."""
import argparse
import json
import math
from pathlib import Path


def break_even(*, build, refresh, validation, baseline, candidate):
    """All costs in GPU-seconds. No finite payback when a query saves no time."""
    if any(type(n) not in (int, float) or not math.isfinite(n) or n < 0
           for n in (build, refresh, validation, baseline, candidate)):
        raise ValueError("costs must be finite and nonnegative")
    if baseline <= candidate:
        return None
    return math.ceil((build + refresh + validation) / (baseline - candidate))


def compare(baseline, candidate, costs=None):
    """Conservative screen before any larger trial. Match equivalent public workloads."""
    reasons = set()
    for key in ("model", "seed", "runs", "records", "limit", "workload_sha256"):
        if not baseline.get(key) or baseline.get(key) != candidate.get(key):
            reasons.add("unmatched_" + key)
    if baseline["runs"] < 20:
        reasons.add("insufficient_samples")
    old_kv, new_kv = (d.get("peak_kv_bytes") for d in (baseline, candidate))
    saved_kv = bool(old_kv and new_kv and 0 < new_kv <= .75 * old_kv)
    def index(data):
        return {(r["path"], r["users"], r["phase"]): r for r in data["profiles"]}
    before, after = index(baseline), index(candidate)
    changes = []
    for path in ("gateway", "endpoint"):
        for users in (1, 4):
            for phase in ("fresh", "repeat"):
                key = (path, users, phase)
                if key not in before or key not in after:
                    reasons.add("incomplete")
                    continue
                a, b = before[key], after[key]
                if any(r["errors"] or r["underestimated"] or r["calls"] != baseline["runs"] * users
                       or r["correct"] != r["calls"] or r["first_token_ms"]["n"] != r["calls"] for r in (a, b)):
                    reasons.add("quality_or_coverage")
                x, y = a["first_token_ms"]["p95"], b["first_token_ms"]["p95"]
                if not x or not y:
                    reasons.add("missing_latency")
                    continue
                ratio = y / x
                changes.append({"path": path, "users": users, "phase": phase, "ttft_ratio": round(ratio, 4)})
                if phase == "fresh" and ratio > 1.05:
                    reasons.add("cold_regression")
                if phase == "repeat" and path == "gateway" and ratio > .80 and not saved_kv:
                    reasons.add("insufficient_warm_gain")
    payback = None
    if costs is not None:
        payback = break_even(**{k: costs[k] for k in ("build", "refresh", "validation", "baseline", "candidate")})
        if payback is None or type(costs["reuse"]) is not int or costs["reuse"] < payback:
            reasons.add("no_payback")
    else:
        reasons.add("missing_costs")
    return {"warm_and_fresh": changes, "break_even_queries": payback, "blocks": sorted(reasons),
            "decision": "stop" if reasons else "proceed_to_device_and_safety_trials"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("candidate", type=Path)
    parser.add_argument("--costs", type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(json.loads(args.baseline.read_text()), json.loads(args.candidate.read_text()),
                             json.loads(args.costs.read_text()) if args.costs else None), indent=2))
