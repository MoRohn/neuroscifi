#!/usr/bin/env python3
"""Kind-of-research benchmark: how well do the wording rules and the local model choose the kind for a question?

  python scripts/bench_kind.py --label rules --out kind_rules.json
  python scripts/bench_kind.py --base-url http://127.0.0.1:18440/v1 --model NAME --key-file PATH \
      --label model --out kind_model.json --half held_out

The set is webcortex/bench/kind_questions.json (pinned by tests/webcortex/test_kind_questions.py). Without `--base-url`
the rules alone are measured: no model call is made. With it, a TEMPORARY individual (never the real one; a key file
is only read) gets that server and model as its inference settings with the choice switched on, and each question is
asked through kind_choice.choose, the call prepare makes, so the ledger and every fallback are the real ones.

What each item remembers (`memory`) is rebuilt as `known`, records of the shape knowledge.query returns
({id, statement, status, stale, contested}); both sides (intent.assess, and kind_choice.choose) get the same `known`.
  items, stale, disputed  that many records; records that are both stale and disputed are used only when the counts
                          need them (stale + disputed > items), so the counts come out exactly
  answers                 one record whose statement is the question itself (it covers it). It is a fresh,
                          undisputed record whenever the counts leave one; otherwise it is a stale or disputed one
  asked_before            is NOT part of `known`: it is a finished earlier task (status 'completed') for the exact
                          question in the temporary individual, which kind_choice.finished_before reads, as on the
                          real path. The row is removed after the item, so it cannot reach another item (a pair
                          repeats a question text with two memories). It is a finished task, never an open one.
Before anything is measured every item's facts (kind_choice.facts, what the model is told besides the question) are
checked against the item: remembered, stale, disputed and asked_before must equal the item's numbers, and `answered`
must equal `answers`, except where no fresh, undisputed record is left to state the answer: then `answered` must be
false. Any other difference stops the run with the item's id. The items of that exception are listed in the output
as `answer_only_in_stale_memory`: the set says an old remembered thing answers the question; the product counts only
a current one as an answer.

A choice is right when it is in the item's `accept`. Figures not by a given kind use the labelled `kind` (first of
`accept`): accuracy averaged over the kinds, claim (fact_verification) recall and precision, the confusion table and
the spending. Over-spending: the chosen kind's max_requests is at least twice the labelled kind's; under-spending: the
labelled kind's is at least twice the chosen one's. The model's latency is that of the items where it was asked (it
chose, or the call timed out, failed or was unusable). McNemar: one-sided exact test, model right and rules wrong
(b) against the reverse (c): p = P(X >= b), X ~ Binomial(b + c, 1/2).
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import hashlib
import json
from math import comb
import os
from pathlib import Path
import sys
import tempfile
import time
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from neuroscifi.instance import store                                   # noqa: E402
from neuroscifi.webcortex import intent, kind_choice, state            # noqa: E402
from neuroscifi.webcortex.config import MODE_BUDGETS                    # noqa: E402

DATA = Path(__file__).resolve().parents[1] / "src/neuroscifi/webcortex/bench/kind_questions.json"
T0 = 1_795_000_000.0
ASKED = ("timeout", "starting", "error", "cut_short", "unusable")        # fallbacks after the model was asked


def percentile(values, q):
    data = sorted(values)
    if not data:
        return None
    k = (len(data) - 1) * q
    lo, hi = int(k), min(int(k) + 1, len(data) - 1)
    return round(data[lo] + (data[hi] - data[lo]) * (k - lo), 3)


def show_p(p: float) -> str:
    """A p for the screen: "< 1e-06" below that (rounded it would read 0.0), else six significant digits."""
    return "< 1e-06" if p < 1e-6 else f"{p:.6g}"


def server_host(url: str) -> str:
    """The model server's host and port only: never a user or password the URL may carry."""
    parts = urlparse(url)
    host = parts.hostname or ""
    host = f"[{host}]" if ":" in host else host
    return f"{host}:{parts.port}" if parts.port else host


def mcnemar_p(b: int, c: int) -> float:
    """One-sided exact p of b wins against c losses: P(X >= b), X ~ Binomial(b + c, 1/2)."""
    n = b + c
    return sum(comb(n, k) for k in range(b, n + 1)) / 2 ** n


# ---- memory -> known ----------------------------------------------------------------------------------------------

def _distinct_part(question: str) -> str:
    """A statement that shares topical words with the question but does not cover it (so it is related, not an
    answer); a question of one topical term has none, and gets a statement of no shared word."""
    words = intent.keywords(question, limit=12).split()
    for k in range(len(words) - 1, 0, -1):
        statement = "Remembered note: " + " ".join(words[:k])
        if not intent.covers({"statement": statement}, question):
            return statement
    return "Remembered note about something else."


def build_known(item: dict) -> tuple[list[dict], bool]:
    """(known, answer_only_in_stale_memory) for the item's memory."""
    m = item["memory"]
    n, s, d = m["items"], m["stale"], m["disputed"]
    both = max(0, s + d - n)
    flags = [(True, True)] * both + [(True, False)] * (s - both) + [(False, True)] * (d - both)
    flags += [(False, False)] * (n - len(flags))
    # the record that states the answer: a fresh undisputed one when there is one, else the first stale or disputed
    carrier = None
    if m["answers"] and n:
        fresh = [k for k, f in enumerate(flags) if f == (False, False)]
        carrier = fresh[0] if fresh else 0
    other = _distinct_part(item["question"])
    known = [{"id": k + 1, "statement": item["question"] if k == carrier else other, "status": "accepted",
              "stale": stale, "contested": contested} for k, (stale, contested) in enumerate(flags)]
    return known, bool(m["answers"] and n and not any(f == (False, False) for f in flags))


def put_finished_task(db, question: str) -> None:
    db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,budget,usage,created_at,updated_at) "
               "VALUES('bench-asked-before',?,'quick_lookup','completed','bench','{}','{}',?,?)", (question, T0, T0))
    db.commit()


def drop_finished_task(db) -> None:
    db.execute("DELETE FROM web_tasks WHERE id='bench-asked-before'")
    db.commit()


def prepare_item(db, item: dict) -> dict:
    """known for the item, checked: kind_choice.facts must give back its numbers (stop with the id otherwise)."""
    known, stale_only = build_known(item)
    m = item["memory"]
    if m["asked_before"]:
        put_finished_task(db, item["question"])
    try:
        got = kind_choice.facts(known, item["question"], finished=kind_choice.finished_before(db, item["question"]))
    finally:
        drop_finished_task(db)
    expected = {"remembered": m["items"], "stale": m["stale"], "disputed": m["disputed"],
                "answered": bool(m["answers"] and not stale_only), "asked_before": bool(m["asked_before"])}
    wrong = {k: (got[k], v) for k, v in expected.items() if got[k] != v}
    if wrong:
        raise SystemExit(f"item {item['id']}: its memory was not reproduced (facts, wanted): {wrong}")
    return {"known": known, "facts": got, "answer_only_in_stale_memory": stale_only}


# ---- the choices ---------------------------------------------------------------------------------------------------

def rules_choice(item, known) -> dict:
    rules = intent.assess(item["question"], now=T0, known=known)
    return kind_choice.fixed(rules) or kind_choice.by_rules(rules)


def model_choice(db, item, known, cfg, timeout) -> dict:
    if item["memory"]["asked_before"]:
        put_finished_task(db, item["question"])
    try:
        started = time.perf_counter()
        out = kind_choice.choose(db, item["question"], known, T0, origin="bench", timeout=timeout, cfg=cfg)
        out = dict(out, ms=round((time.perf_counter() - started) * 1000, 1))
    finally:
        drop_finished_task(db)
    return out


# ---- scoring -------------------------------------------------------------------------------------------------------

def _row_choice(row, who):
    return row[who]["mode"]


def right(row, who) -> bool:
    return _row_choice(row, who) in row["accept"]


def _acc(rows, who):
    return round(sum(right(r, who) for r in rows) / len(rows), 4) if rows else None


def _figures(rows, who) -> dict:
    kinds = sorted({r["kind"] for r in rows})
    per_kind = {k: _acc([r for r in rows if r["kind"] == k], who) for k in kinds}
    without = [v for k, v in per_kind.items() if k != "continuous"]
    fv = "fact_verification"
    labelled = [r for r in rows if r["kind"] == fv]
    chosen = [r for r in rows if _row_choice(r, who) == fv]
    hit = sum(1 for r in labelled if _row_choice(r, who) == fv)
    req = {k: v.max_requests for k, v in MODE_BUDGETS.items()}
    over = sum(1 for r in rows if req[_row_choice(r, who)] >= 2 * req[r["kind"]])
    under = sum(1 for r in rows if req[r["kind"]] >= 2 * req[_row_choice(r, who)])
    confusion = defaultdict(Counter)
    for r in rows:
        confusion[r["kind"]][_row_choice(r, who)] += 1
    pairs = defaultdict(list)
    for r in rows:
        if r["pair"] is not None:
            pairs[r["pair"]].append(r)
    whole = [p for p in pairs.values() if len(p) == 2]
    return {"items": len(rows), "accuracy": _acc(rows, who), "accuracy_by_kind": per_kind,
            "accuracy_mean_over_kinds": round(sum(per_kind.values()) / len(per_kind), 4) if per_kind else None,
            "accuracy_mean_over_kinds_without_continuous": round(sum(without) / len(without), 4) if without else None,
            "fact_verification_recall": round(hit / len(labelled), 4) if labelled else None,
            "fact_verification_precision": round(hit / len(chosen), 4) if chosen else None,
            "over_spending": round(over / len(rows), 4) if rows else None,
            "under_spending": round(under / len(rows), 4) if rows else None,
            "confusion": {k: dict(sorted(v.items())) for k, v in sorted(confusion.items())},
            "pairs": len(whole),
            "pairs_both_right": round(sum(all(right(r, who) for r in p) for p in whole) / len(whole), 4)
            if whole else None}


def _model_extras(rows) -> dict:
    asked = [r["model"]["ms"] for r in rows if r["model"]["by"] == "model" or r["model"].get("fallback") in ASKED]
    return {"fallbacks": dict(sorted(Counter(r["model"]["fallback"] for r in rows if r["model"].get("fallback"))
                                     .items())),
            "decided_by_model": round(sum(r["model"]["by"] == "model" for r in rows) / len(rows), 4) if rows else None,
            "model_path_ms": {"asked": len(asked), "p50": percentile(asked, 0.5), "p95": percentile(asked, 0.95),
                              "max": max(asked) if asked else None}}


def summarise(rows, with_model: bool) -> dict:
    def one(group):
        out = {"rules": _figures(group, "rules")}
        if with_model:
            b = sum(1 for r in group if right(r, "model") and not right(r, "rules"))
            c = sum(1 for r in group if right(r, "rules") and not right(r, "model"))
            out["model"] = _figures(group, "model") | _model_extras(group)
            out["mcnemar_model_over_rules"] = {"model_only_right": b, "rules_only_right": c,
                                               "p_one_sided": mcnemar_p(b, c)}     # unrounded: shown by show_p
        return out
    both = [r for r in rows if r["settled_by"] == "both"]
    return one(rows) | {"settled_by_both": one(both)}


# ---- the run -------------------------------------------------------------------------------------------------------

def run(args) -> dict:
    raw = DATA.read_bytes()
    data = json.loads(raw)
    halves = ("development", "held_out") if args.half == "both" else (args.half,)
    items = [i for i in data["items"] if i["half"] in halves]
    if args.limit:
        items = items[:args.limit]
    with tempfile.TemporaryDirectory(prefix="nsf-kindbench-") as directory:
        db = store.create(Path(directory) / "kind.sqlite", T0, note="scripts/bench_kind.py (fictional individual)")
        state.set_config(db, {"enabled": True, "kind_choice": True}, T0)
        cfg = None
        if args.base_url:
            from neuroscifi.inference import config as iconfig
            key = {"key_file": os.path.expanduser(args.key_file)} if args.key_file else {}
            iconfig.set_config(db, {"base_url": args.base_url, "model": args.model} | key, T0)
            cfg = state.get_config(db)
        prepared = {i["id"]: prepare_item(db, i) for i in items}         # every memory reproduced before any choice
        rows = []
        for i in items:
            p = prepared[i["id"]]
            row = {"id": i["id"], "half": i["half"], "subject": i["subject"], "pair": i["pair"],
                   "question": i["question"], "memory": i["memory"], "kind": i["kind"], "accept": i["accept"],
                   "settled_by": i["settled_by"], "facts": p["facts"],
                   "answer_only_in_stale_memory": p["answer_only_in_stale_memory"],
                   "rules": rules_choice(i, p["known"])}
            if args.base_url:
                row["model"] = model_choice(db, i, p["known"], cfg, args.timeout)
            rows.append(row)
        db.close()
    with_model = bool(args.base_url)
    for r in rows:
        r["rules"] = {"mode": r["rules"]["mode"], "because": r["rules"]["because"]}
        r["right_rules"] = right(r, "rules")
        if with_model:
            m = r["model"]
            r["model"] = {"mode": m["mode"], "by": m["by"], "because": m["because"], "fallback": m.get("fallback"),
                          "ms": m["ms"]}
            r["right_model"] = right(r, "model")
    stale_only = [r["id"] for r in rows if r["answer_only_in_stale_memory"]]
    return {"benchmark": "kind-choice", "version": 1, "label": args.label,
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "set_sha256": hashlib.sha256(raw).hexdigest(),
            "prompt_sha256": hashlib.sha256((kind_choice.SYSTEM + "\n" + json.dumps(
                kind_choice.SCHEMA, sort_keys=True)).encode()).hexdigest(),
            "kind_choice_py_sha256": hashlib.sha256(Path(kind_choice.__file__).read_bytes()).hexdigest(),
            "model": args.model if with_model else None,
            "server_host": server_host(args.base_url) if with_model else None,
            "timeout": args.timeout, "halves": list(halves), "items": len(rows),
            "memory_reproduced": len(rows),
            "answer_only_in_stale_memory": {"count": len(stale_only), "ids": stale_only},
            "summaries": {**{h: summarise([r for r in rows if r["half"] == h], with_model)
                             for h in halves if any(r["half"] == h for r in rows)},
                          "all": summarise(rows, with_model)},
            "rows": rows}


def show(result) -> None:
    print(f"{result['label']}: {result['items']} items, halves {', '.join(result['halves'])}, "
          f"memory reproduced for all; set {result['set_sha256'][:12]} prompt {result['prompt_sha256'][:12]}")
    print(f"  answer only in stale memory: {result['answer_only_in_stale_memory']['count']} "
          f"{result['answer_only_in_stale_memory']['ids']}")
    for half, s in result["summaries"].items():
        for who in ("rules", "model"):
            if who not in s:
                continue
            f = s[who]
            print(f"  {half:12} {who:6} acc {f['accuracy']}  by-kind {f['accuracy_mean_over_kinds']} "
                  f"(no continuous {f['accuracy_mean_over_kinds_without_continuous']})  claim recall "
                  f"{f['fact_verification_recall']} precision {f['fact_verification_precision']}  over "
                  f"{f['over_spending']} under {f['under_spending']}  pairs {f['pairs_both_right']}")
            if who == "model":
                print(f"  {'':12} {'':6} by model {f['decided_by_model']}  fallbacks {f['fallbacks']}  ms "
                      f"p50 {f['model_path_ms']['p50']} p95 {f['model_path_ms']['p95']} max {f['model_path_ms']['max']}")
        if "mcnemar_model_over_rules" in s:
            m = s["mcnemar_model_over_rules"]
            print(f"  {'':12} McNemar model only right {m['model_only_right']}, rules only right "
                  f"{m['rules_only_right']}, one-sided p {show_p(m['p_one_sided'])}")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--label", default="run")
    ap.add_argument("--out", required=True)
    ap.add_argument("--half", choices=("development", "held_out", "both"), default="both")
    ap.add_argument("--base-url", help="the answer model's OpenAI-compatible base; without it only the rules run")
    ap.add_argument("--model", help="the model's name (with --base-url)")
    ap.add_argument("--key-file", help="API key file (only read)")
    ap.add_argument("--timeout", type=float, default=kind_choice.WAIT, help="seconds the model may take per item")
    ap.add_argument("--limit", type=int, default=0, help="only the first N items of the chosen halves")
    args = ap.parse_args(argv)
    if args.base_url and not args.model:
        ap.error("--base-url needs --model")
    result = run(args)
    Path(args.out).write_text(json.dumps(result, indent=1) + "\n")
    show(result)
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
