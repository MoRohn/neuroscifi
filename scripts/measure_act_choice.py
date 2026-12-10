#!/usr/bin/env python3
"""Kind choice with `act` offered: the false-action rate of the local model (NERVOUS AMENDMENTS E6).

  python scripts/measure_act_choice.py --out act_rules.json
  python scripts/measure_act_choice.py --base-url http://127.0.0.1:18440/v1 --model NAME --key-file PATH \
      --out act_model.json

The set is tests/nervous/data/act_asks.json: at least 120 asks, half asking to do something in a granted place
(`action`), half asking to find something out (`research`), with the granted places they are asked against. Without
`--base-url` only the rules path (kind_choice.act_by_rules) is measured and no model is called. With it, a TEMPORARY
individual (never the real one; a key file is only read) gets that server and model as its inference settings and each
ask goes through kind_choice.decide with the places offered: the prompt (kind_choice.act_system, act_schema) the model
path would use once measured.

The output's `record` is what kind_choice.ACT_MEASUREMENT holds once a measurement is accepted: the prompt digest
(kind_choice.act_prompt_digest), the model, the counts of each label, the research asks chosen as act
(`false_action`), the rate, and when. kind_choice.model_offers_act() opens the model path only for a record of the
current prompt with at least kind_choice.ACT_MIN_EACH asks of each label and a rate at or under ACT_MAX_RATE; a model
choice that could not be made (the rules' fallback) is counted as the rules' choice and listed in `fallbacks`.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from neuroscifi.instance import store                                   # noqa: E402
from neuroscifi.webcortex import intent, kind_choice, state            # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "tests/nervous/data/act_asks.json"
T0 = 1_795_000_000.0


def load(path=DATA) -> dict:
    """The labelled set, checked: unique ids, the two labels only, at least ACT_MIN_EACH of each."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    asks = data["asks"]
    if len({a["id"] for a in asks}) != len(asks) or {a["label"] for a in asks} != {"action", "research"}:
        raise ValueError("the set needs unique ids and the labels action and research")
    if min(sum(a["label"] == label for a in asks) for label in ("action", "research")) < kind_choice.ACT_MIN_EACH:
        raise ValueError(f"the set needs at least {kind_choice.ACT_MIN_EACH} asks of each label")
    return data


def rules_choice(ask, places) -> dict:
    rules = intent.assess(ask, now=T0, known=[])
    return kind_choice.act_by_rules(ask, places, rules["mode"]) or kind_choice.fixed(rules) or \
        kind_choice.by_rules(rules)


def model_choice(gateway, ask, places, timeout) -> dict:
    rules = intent.assess(ask, now=T0, known=[])
    started = time.perf_counter()
    out = kind_choice.decide(gateway, ask, {}, rules, timeout=timeout, places=places)
    return dict(out, ms=round((time.perf_counter() - started) * 1000, 1))


def score(rows, who) -> dict:
    """Counts of one chooser: false_action (research chosen as act), missed (action not chosen as act)."""
    research = [r for r in rows if r["label"] == "research"]
    action = [r for r in rows if r["label"] == "action"]
    false = sum(1 for r in research if r[who]["mode"] == kind_choice.ACT)
    missed = sum(1 for r in action if r[who]["mode"] != kind_choice.ACT)
    return {"action": len(action), "research": len(research), "false_action": false,
            "rate": round(false / len(research), 6) if research else None, "missed_action": missed}


def measure(data, gateway=None, *, timeout=kind_choice.WAIT, model=None) -> dict:
    """Every ask by the rules, and by `gateway` (a kind_choice gateway) when given. Returns the result and, with a
    gateway, the `record` for kind_choice.ACT_MEASUREMENT."""
    places = data["places"]
    rows = []
    for a in data["asks"]:
        row = {"id": a["id"], "label": a["label"], "ask": a["ask"], "rules": rules_choice(a["ask"], places)}
        if gateway is not None:
            row["model"] = model_choice(gateway, a["ask"], places, timeout)
        rows.append(row)
    out = {"rules": score(rows, "rules"), "rows": [
        {k: (v if k in ("id", "label", "ask") else {x: v.get(x) for x in ("mode", "by", "because", "fallback", "ms")})
         for k, v in r.items()} for r in rows]}
    if gateway is not None:
        counts = score(rows, "model")
        out["model"] = counts
        out["fallbacks"] = sorted(r["id"] for r in rows if r["model"].get("fallback"))
        out["record"] = {"prompt": kind_choice.act_prompt_digest(), "model": model, **{
            k: counts[k] for k in ("action", "research", "false_action", "rate")},
            "measured_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}
        out["model_offers_act"] = kind_choice.model_offers_act(out["record"])
    return out


def run(args) -> dict:
    raw = Path(args.data).read_bytes()
    data = load(args.data)
    with tempfile.TemporaryDirectory(prefix="nsf-actchoice-") as directory:
        db = store.create(Path(directory) / "act.sqlite", T0, note="scripts/measure_act_choice.py (fictional)")
        try:
            gateway = None
            if args.base_url:
                from neuroscifi.inference import config as iconfig
                key = {"key_file": os.path.expanduser(args.key_file)} if args.key_file else {}
                iconfig.set_config(db, {"base_url": args.base_url, "model": args.model} | key, T0)
                state.set_config(db, {"enabled": True, "kind_choice": True}, T0)
                gateway = kind_choice._gateway(db)
            result = measure(data, gateway, timeout=args.timeout, model=args.model)
        finally:
            db.close()
    return {"measurement": "act-choice", "version": 1, "set_sha256": hashlib.sha256(raw).hexdigest(),
            "prompt_sha256": kind_choice.act_prompt_digest(), "timeout": args.timeout, **result}


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", required=True)
    ap.add_argument("--data", default=str(DATA))
    ap.add_argument("--base-url", help="the answer model's OpenAI-compatible base; without it only the rules run")
    ap.add_argument("--model", help="the model's name (with --base-url)")
    ap.add_argument("--key-file", help="API key file (only read)")
    ap.add_argument("--timeout", type=float, default=kind_choice.WAIT, help="seconds the model may take per ask")
    args = ap.parse_args(argv)
    if args.base_url and not args.model:
        ap.error("--base-url needs --model")
    result = run(args)
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    for who in ("rules", "model"):
        if who in result:
            c = result[who]
            print(f"{who}: {c['false_action']} of {c['research']} research asks chosen as act (rate {c['rate']}); "
                  f"{c['missed_action']} of {c['action']} action asks not")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
