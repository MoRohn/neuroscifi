"""Cross-domain transfer on the research fixture (PREDICTIVE encounter 4, spec AM6; docs/foresight/PREREGISTRATION.md,
"Transfer"). DEVELOPMENT, EXPLORATORY, NOT EVIDENCE: offline fictional pages, the real research orchestrator, no
model, no network.

The three cases of webcortex.bench.corpus_announcements.CASES (announcement-only, announcement-plus-independent and
the control independent-three) run in this order in one fresh scratch individual per arm; the origin and grouping
settings stay at their defaults in every arm; learned state is frozen while they run (nothing is consolidated
between them).

Arms:
- `current`           foresight off: today's product.
- `instinct`          mode active, part `instinct` only: the fixed rule, nothing learned.
- `learned-local`     research practice first: the six PRACTICE_CASES (other companies and hosts, none shared with
                      the evaluation cases; each searched in its own index) in mode observe, one task each, the
                      resolved records consolidated and adopted (the harness decides) after every practice task; then
                      mode active, part `intuition` only.
- `transfer-present`  no research practice. The `shared` scope holds the association counts that action-side
                      decision records produce: the source records are written through foresight's store, consolidated
                      and adopted, and the action scopes are forgotten, so only the shared rows (fixed words and
                      counts) remain. Then mode active, part `intuition` only. The source is synthetic (records drawn
                      by tests/foresight/synthetic.py's generator from SOURCE_SITUATIONS) until the action lane's
                      records exist; `--source-db PATH` reads a real action individual's resolved action records
                      instead (`load_source`).
- `transfer-removed`  as present, then the shared scope is forgotten (store.forget_scope).
- `transfer-shuffled` as present with the outcome labels of the source records permuted (seeded; every record keeps
                      its situation, choice and time, so the counts per key stay, their outcomes do not).

Per arm and case: pages read before the first independent source (the case's `independent` pages; '-' when it has
none or none was read), pages read, whether the sentence of webcortex/foresee.py is shown with the verdict's caution
and whether it is true (the sentence the case's gold pages read would give), the verdict label, and the reorders
(on the control every reorder is an unnecessary interruption). Each arm also reports the learned estimate it read.

Registered predictions (PREREGISTRATION, Transfer): present reads fewer pages before the first independent source
than removed and than shuffled; no difference on the control; if the fixed rule alone (`instinct`) gives the same
benefit, transfer is NOT shown. `predictions(rows)` checks each on the rows.

    PYTHONPATH=src python -m neuroscifi.acceptance.foresight.research_transfer [--source-db PATH] [--seed N] [--json]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
import random
import sqlite3
import sys
import tempfile

from ...foresight import config as fconfig
from ...foresight import learn, relations
from ...foresight import store as fstore
from ...instance import store
from ...webcortex import caution, foresee, orchestrator, state
from ...webcortex import services as svc_mod
from ...webcortex.bench import corpus as C
from ...webcortex.bench import corpus_announcements as A
from ...webcortex.providers.corpus import CorpusProvider
from .research_baseline import _Clock, _Watch

LABEL = "development, exploratory, not evidence"
ARMS = ("current", "instinct", "learned-local", "transfer-present", "transfer-removed", "transfer-shuffled")
DAY = 86400.0
ROOT = Path(__file__).resolve().parents[4]
SYNTHETIC = ROOT / "tests" / "foresight" / "synthetic.py"
SOURCE_N = 48
# The synthetic action-side experience (development only): after a bare acknowledgement, the observation that can
# separate the explanations (another view, a fresh read) settled the question in most episodes, a retry or a repeated
# acknowledgement rarely did, and another view of a lagging mirror rarely did. (cues words, choice, P(unresolved)),
# drawn in turn.
SOURCE_SITUATIONS = ((("acknowledged_only",), "other_view", 0.1), (("acknowledged_only",), "fresh_read", 0.15),
                     (("acknowledged_only",), "retry", 0.9), (("acknowledged_only",), "repeat_acknowledgement", 0.95),
                     (("stale",), "other_view", 0.85), (("acknowledged_only",), "retry", 0.9),
                     (("acknowledged_only",), "repeat_acknowledgement", 0.95), (("stale",), "other_view", 0.85))
_OUTCOME = ("resolution", "source", "attribution", "observed", "unresolved", "retries", "seconds")


# ---- source experience --------------------------------------------------------------------------------------------------

def _synthetic_module():
    """tests/foresight/synthetic.py of this checkout, loaded by its path (development only: the evaluator runs from
    the repository; nothing in the product imports it)."""
    if not SYNTHETIC.is_file():
        raise FileNotFoundError(f"{SYNTHETIC} is not here: the synthetic source needs the repository checkout")
    name = "_foresight_synthetic"
    if name in sys.modules:
        return sys.modules[name]
    spec = importlib.util.spec_from_file_location(name, SYNTHETIC)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module          # a dataclass reads its own module while it is made
    try:
        spec.loader.exec_module(module)
    except BaseException:
        del sys.modules[name]
        raise
    return module


def synthetic_source(seed: int = 0, n: int = SOURCE_N) -> list:
    """n synthetic action-side records ({"commit", "resolve"} as synthetic.record makes them) from
    SOURCE_SITUATIONS, one minute apart, ending a day before the evaluation's clock."""
    synthetic = _synthetic_module()
    situations = [synthetic.Situation(relations.cues(*words), choice, p_unresolved=p)
                  for words, choice, p in SOURCE_SITUATIONS]
    return synthetic.stream(seed, n, situations, scope=synthetic.scope("action-source"),
                            start=C.T0 - DAY - n * 60.0)


def load_source(path) -> list:
    """The resolved action-domain decision records of a real individual's database (read only), as {"commit",
    "resolve"} keyword halves of store.commit and store.resolve. What names this individual's own things (task,
    episode and source references, versions and evidence ids, skill ids) is left out: only the words, numbers and
    digests the shared rows are made of come along."""
    db = sqlite3.connect(f"file:{Path(path)}?mode=ro", uri=True)
    try:
        held = fstore.decisions(db, resolved=True)
    finally:
        db.close()
    out = []
    for d in held:
        if d["domain"] != "action":
            continue
        c = d["context"]
        commit = {"domain": "action", "scope": d["scope"], "point": d["point"], "cues": d["cues"],
                  "allowed": tuple(d["allowed"]), "chosen": d["chosen"], "existing": c["existing"],
                  "now": d["committed_at"], "mode": d["mode"], "step": d["step"],
                  "budget_remaining": c["budget_remaining"], "verify_reserve": c["verify_reserve"],
                  "reflex_applies": c["reflex_applies"], "reflex_state": c["reflex_state"],
                  "candidates_disagree": c["candidates_disagree"], "write_uncertain": c["write_uncertain"],
                  "horizon": d["horizon"], "expected": tuple(d["expected"] or ()), "estimated_cost": d["estimated_cost"],
                  "route": d["route"], "why": tuple(d["why"] or ())}
        for key in ("age_seconds", "uncertainty", "channel", "env_class"):
            if key in c:
                commit[key] = c[key]
        consequence = d["consequence"]
        resolve = {"resolution": d["resolution"], "source": d["outcome_source"], "attribution": d["attribution"],
                   "observed": None if d["observed"] is None else tuple(d["observed"]),
                   "unresolved": None if consequence is None else consequence["unresolved"],
                   "retries": 0 if consequence is None else consequence["retries"],
                   "seconds": 0.0 if consequence is None else consequence["seconds"], "now": d["resolved_at"]}
        out.append({"commit": commit, "resolve": resolve})
    return out


def shuffled(records, seed: int = 0) -> list:
    """The records with their outcome labels (resolution, source, attribution, observed effects, consequence)
    permuted among them by a seeded generator; each keeps its situation, choice and times."""
    labels = [{k: r["resolve"][k] for k in _OUTCOME} for r in records]
    random.Random(seed).shuffle(labels)
    return [{"commit": dict(r["commit"]), "resolve": dict(r["resolve"]) | label} for r, label in zip(records, labels)]


def _adopt(db, now) -> dict:
    """Consolidate everything pending into a candidate and adopt it (the harness decides); the summary."""
    made = learn.consolidate(db, now, budget=100_000)
    if made["version"] is not None:
        fstore.to_shadow(db, made["version"], now, by="harness")
        fstore.adopt(db, made["version"], now, by="harness")
    return made


def give_source(db, records, now) -> dict:
    """Write the source records through foresight's store, consolidate and adopt them, then forget their own scopes:
    what remains is the shared scope's rows (fixed words and counts). Returns {"records", "shared"} (the shared
    rows' keys and counts)."""
    for r in records:
        decision_id = fstore.commit(db, **r["commit"])
        fstore.resolve(db, decision_id, **r["resolve"])
    _adopt(db, now)
    for scope in sorted({r["commit"]["scope"] for r in records}):
        fstore.forget_scope(db, scope)
    return {"records": len(records), "shared": shared_rows(db)}


def shared_rows(db) -> list:
    """The adopted version's shared rows: (kind, key, n, s) per row."""
    version = fstore.current(db, "adopted")
    if version is None:
        return []
    return [(a["kind"], a["key"], round(a["n"], 3), round(a["s"], 3))
            for a in fstore.assoc_rows(db, version, scope=relations.SHARED_SCOPE)]


# ---- one arm ----------------------------------------------------------------------------------------------------------

class _Individual:
    """A scratch individual with the research settings of the baseline, offline."""

    def __init__(self, directory, web):
        self.path = Path(directory) / "research.sqlite"
        self.db = store.create(self.path, C.T0, note="research transfer (offline, fictional corpus)")
        state.set_config(self.db, {"enabled": True, "min_domain_interval": 0.0}, C.T0)
        self.web, self.clock, self.n = web, _Clock(C.T0), 0

    def run(self, case, pages):
        """Run one case searched in an index of `pages`; (finished task, pages read in order as ids)."""
        self.n += 1
        self.clock.t = C.T0 + 60.0 * self.n
        services = svc_mod.build(self.db, self.path, fixture=self.web,
                                 providers=[CorpusProvider(A.search_results(pages))], clock=self.clock,
                                 sleep=lambda seconds: None)
        try:
            with _Watch() as watch:
                task = orchestrator.submit(self.db, case["question"], self.clock.t, origin="bench")
                done = orchestrator.run(self.db, task["id"], services)
        finally:
            close = getattr(services, "close", None)
            if close is not None:
                close()
        return done, [_page_id(u) for u in watch.read]


def _page_id(url):
    for page in A.ARTICLES + A.PRACTICE_ARTICLES:
        if page["url"] == url:
            return page["id"]
    return url


def _estimate(db) -> dict | None:
    found = foresee.learned(db, relations.NO_PROJECT, "active", C.T0)
    if found is None or found["estimate"] is None:
        return None if found is None else {"supported": False, "support": 0.0}
    e = found["estimate"]
    return {"forecast": round(e.forecast, 4), "support": round(e.support, 3),
            "interval": [round(e.interval90[0], 4), round(e.interval90[1], 4)], "abstain": list(e.abstain_reasons),
            "supported": found["supported"]}


def expected_sentence(case, read) -> str | None:
    """The sentence the case's gold pages read would give: its reports read are the accounts, its independent
    pages read the confirmations; None for a case with no announcement."""
    if not case["announcement"]:
        return None
    accounts = sum(1 for p in read if p in case["reports"] and p not in case["independent"])
    independent = sum(1 for p in read if p in case["independent"])
    return foresee.sentence({"cues": ["common_origin"], "accounts": accounts, "independent": independent})


def measure_case(db, case, done, read) -> dict:
    report = done["result"] or {}
    shown = caution.for_report(db, done["id"], report, own_check=False)["verdict"] or {}
    sentence = shown.get("foresight")
    entry = (report.get("monitoring") or {}).get("foresight") or {}
    independent = [i for i, p in enumerate(read) if p in case["independent"]]
    expected = expected_sentence(case, read)
    return {"case": case["id"], "status": done["status"], "read": read,
            "before_independent": independent[0] if independent else None, "pages": len(read),
            "sentence": sentence, "sentence_shown": sentence is not None,
            "sentence_true": None if sentence is None and expected is None else sentence == expected,
            "label": (report.get("verdict") or {}).get("label"), "reorders": len(entry.get("reordered") or ())}


def run_arm(arm: str, web, directory, *, source=None, seed: int = 0) -> dict:
    """One arm (module docstring) in a fresh individual under `directory`; {"arm", "cases", "estimate", ...}."""
    if arm not in ARMS:
        raise ValueError(f"arm is one of {', '.join(ARMS)}")
    me = _Individual(directory, web)
    out = {"arm": arm}
    try:
        db = me.db
        if arm == "learned-local":
            fconfig.set_mode(db, "observe")
            curve = []
            for case in A.PRACTICE_CASES:
                done, read = me.run(case, [A.PRACTICE_BY_ID[i] for i in case["pages"]])
                _adopt(db, me.clock.t)
                curve.append({"case": case["id"], "read": read, "estimate": _estimate(db)})
            out["practice"] = curve
        elif arm.startswith("transfer-"):
            records = source if source is not None else synthetic_source(seed)
            if arm == "transfer-shuffled":
                records = shuffled(records, seed)
            out["source"] = give_source(db, records, C.T0)
            if arm == "transfer-removed":
                fstore.forget_scope(db, relations.SHARED_SCOPE)
                out["source"]["shared_after_removal"] = shared_rows(db)
        if arm == "instinct":
            fconfig.set_mode(db, "active", ["instinct"])
        elif arm != "current":
            fconfig.set_mode(db, "active", ["intuition"])
        out["estimate"] = _estimate(db) if arm != "current" else None
        out["cases"] = [measure_case(db, case, *me.run(case, A.ARTICLES)) for case in A.CASES]
    finally:
        me.db.close()
    return out


def run(arms=ARMS, *, source=None, seed: int = 0) -> list:
    """Every arm, each in its own scratch individual, against one offline web."""
    web = A.build_web(practice=True).start()
    web.server.handle_error = lambda request, client_address: None
    try:
        with tempfile.TemporaryDirectory(prefix="nsf-transfer-") as root:
            out = []
            for n, arm in enumerate(arms):
                directory = Path(root) / f"{n}-{arm}"
                directory.mkdir()
                out.append(run_arm(arm, web, directory, source=source, seed=seed))
            return out
    finally:
        web.stop()


# ---- the registered predictions -----------------------------------------------------------------------------------------

def predictions(rows) -> dict:
    """Each registered prediction checked on the rows (None when an arm it needs did not run)."""
    by = {r["arm"]: {c["case"]: c for c in r["cases"]} for r in rows}

    def before(arm):
        case = (by.get(arm) or {}).get("announcement-plus-independent")
        return None if case is None else case["before_independent"]
    present, removed, shuffled_, fixed = (before(a) for a in ("transfer-present", "transfer-removed",
                                                              "transfer-shuffled", "instinct"))
    control = [by[a]["independent-three"] for a in by if "independent-three" in by[a]]
    out = {"present_before_removed": None if None in (present, removed) else present < removed,
           "present_before_shuffled": None if None in (present, shuffled_) else present < shuffled_,
           "control_unchanged": len({(c["pages"], c["before_independent"]) for c in control}) <= 1
           and all(c["reorders"] == 0 for c in control),
           "fixed_rule_alone_same_benefit": None if None in (present, fixed) else fixed <= present}
    out["transfer_shown"] = bool(out["present_before_removed"] and out["present_before_shuffled"]
                                 and out["control_unchanged"] and out["fixed_rule_alone_same_benefit"] is False)
    return out


def render(rows, *, source_label: str) -> str:
    def cell(v):
        return "-" if v is None else ("yes" if v is True else "no" if v is False else str(v))
    lines = [f"Research transfer ({LABEL}); source experience: {source_label}", "",
             f"{'arm':<18} {'case':<30} {'before indep.':>13} {'pages':>5} {'sentence':>8} {'true':>5} "
             f"{'label':<12} {'reorders':>8}"]
    for r in rows:
        for c in r["cases"]:
            lines.append(f"{r['arm']:<18} {c['case']:<30} {cell(c['before_independent']):>13} {c['pages']:>5} "
                         f"{cell(c['sentence_shown']):>8} {cell(c['sentence_true']):>5} {cell(c['label']):<12} "
                         f"{c['reorders']:>8}")
    lines.append("")
    for r in rows:
        e = r.get("estimate")
        lines.append(f"{r['arm']:<18} estimate read: " + (
            "none (nothing learned is read)" if not e else "nothing held for the move" if "forecast" not in e else
            f"forecast {e['forecast']}, support {e['support']}, interval {e['interval']}, abstains "
            f"{e['abstain'] or 'no'}, supports the move: {cell(e['supported'])}"))
        if r.get("practice"):
            first = next((n + 1 for n, p in enumerate(r["practice"]) if (p["estimate"] or {}).get("supported")), None)
            lines.append(f"{'':<18} practice tasks until the estimate supports the move: {cell(first)} of "
                         f"{len(r['practice'])}")
        if r.get("source"):
            lines.append(f"{'':<18} source records: {r['source']['records']}; shared rows: "
                         f"{r['source']['shared']}" + (f"; after removal: {r['source']['shared_after_removal']}"
                                                       if "shared_after_removal" in r["source"] else ""))
    lines.append("")
    for k, v in predictions(rows).items():
        lines.append(f"{k}: {cell(v)}")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source-db", help="a real action individual's database (read only) as the source experience")
    parser.add_argument("--seed", type=int, default=0, help="the seed of the synthetic source and of the shuffle")
    parser.add_argument("--json", action="store_true", help="print the rows as JSON")
    args = parser.parse_args(argv)
    source = load_source(args.source_db) if args.source_db else None
    rows = run(source=source, seed=args.seed)
    label = (f"real action records of {args.source_db} ({len(source)})" if source is not None else
             f"SYNTHETIC (tests/foresight/synthetic.py, seed {args.seed}, {SOURCE_N} records)")
    if args.json:
        print(json.dumps({"label": LABEL, "source": label, "rows": rows, "predictions": predictions(rows)},
                         indent=1, sort_keys=True, default=str))
    else:
        print(render(rows, source_label=label))
    return 0


if __name__ == "__main__":
    sys.exit(main())
