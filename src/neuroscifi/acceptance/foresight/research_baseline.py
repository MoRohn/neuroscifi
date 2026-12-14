"""What the research path does TODAY with reports that repeat one company announcement (PREDICTIVE, encounter 4).

Runs the three cases of `webcortex.bench.corpus_announcements` through the real research orchestrator with no
network: FixtureWeb behind the real SafeFetcher, BM25 CorpusProvider for search. Nothing in the product is changed;
two methods of the orchestrator's run object are wrapped for the length of a measurement (and restored) only to
read what `select` returned and the order in which pages were recorded.

    PYTHONPATH=src python -m neuroscifi.acceptance.foresight.research_baseline [--json]

`measure()` returns one dict per case (see `_measure_case`); `main()` prints them.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
import tempfile

from ...instance import store
from ...webcortex import caution, claims as claims_mod, orchestrator, state
from ...webcortex import services as svc_mod
from ...webcortex.providers.corpus import CorpusProvider
from ...webcortex.bench import corpus as C
from ...webcortex.bench import corpus_announcements as A


class _Clock:
    def __init__(self, t: float):
        self.t = t

    def __call__(self) -> float:
        return self.t


class _Watch:
    """Wraps _Run.select and _Run.record while active: what was selected, in order, and what was recorded, in order."""

    def __init__(self):
        self.selected: list[str] = []
        self.read: list[str] = []

    def __enter__(self):
        run_class = orchestrator._Run
        self._select, self._record = run_class.select, run_class.record
        watch = self

        def select(run, assessment):
            picked = watch._select(run, assessment)
            watch.selected = [r.url for r, _ in picked]
            return picked

        def record(run, doc, **kwargs):
            watch.read.append(doc.url)
            return watch._record(run, doc, **kwargs)
        run_class.select, run_class.record = select, record
        return self

    def __exit__(self, *exc):
        orchestrator._Run.select, orchestrator._Run.record = self._select, self._record


def _origin_of(url: str) -> str:
    for page in A.ARTICLES:
        if page["url"] == url:
            return page["id"]
    return url


def _supporting_groups(db, task_id, verdict) -> list[dict]:
    """The verdict's supporting claims grouped as independence_groups groups them (the stored claims carry the
    origin keys stamped at reading time): per group the pages and the origin / credit keys the code sees."""
    ids = [i for i in verdict.get("supporting") or () if isinstance(i, str)]
    if not ids:
        return []
    rows = [dict(zip(state.CLAIM_COLUMNS, r)) for r in db.execute(
        f"SELECT {','.join(state.CLAIM_COLUMNS)} FROM web_claims WHERE task_id=? AND id IN ({','.join('?' * len(ids))})"
        " ORDER BY rowid", (str(task_id), *ids))]
    claims = [state.claim_from_row(r, state.get_config(db)) for r in rows]
    by_id = {c.id: c for c in claims}
    out = []
    for group in claims_mod.independence_groups(claims):
        members = [by_id[i] for i in group if i in by_id]
        out.append({"pages": sorted({_origin_of(m.source_url) for m in members}),
                    "origin_keys": sorted({k for m in members for k in (m.flags or {}).get("origin") or ()}),
                    "credited": sorted({k for m in members for k in (m.flags or {}).get("credited") or ()})})
    return out


def _measure_case(db, services, clock, case, n) -> dict:
    clock.t = C.T0 + 60.0 * (n + 1)
    with _Watch() as watch:
        task = orchestrator.submit(db, case["question"], clock.t, origin="bench")
        done = orchestrator.run(db, task["id"], services)
    report = done["result"] or {}
    verdict = report.get("verdict") or {}
    urls = {p["id"]: p["url"] for p in A.ARTICLES}
    independent = [urls[i] for i in case["independent"]]
    before = None
    if independent and case["announcement"]:       # pages read before the first independent page
        before = next((n for n, u in enumerate(watch.read) if u in independent), None)
    cautions = {}
    for label, detail in (("detail_off", False), ("detail_on", True)):
        state.set_config(db, {"caution_detail": detail}, clock.t)
        shown = (caution.for_report(db, task["id"], report, own_check=False).get("verdict") or {})
        cautions[label] = shown.get("text")
    state.set_config(db, {"caution_detail": False}, clock.t)
    independence = ((report.get("monitoring") or {}).get("signals") or {}).get("independence") or {}
    return {"case": case["id"], "question": case["question"], "status": done["status"],
            "selected": [_origin_of(u) for u in watch.selected], "read": [_origin_of(u) for u in watch.read],
            "pages_read_before_independent": before,
            "groups": _supporting_groups(db, task["id"], verdict),
            "verdict": {"label": verdict.get("label"), "state": verdict.get("state"),
                        "basis": verdict.get("basis"), "independent_groups": verdict.get("independent_groups"),
                        "reasons": verdict.get("reasons")},
            "caution": cautions,
            "monitoring": {"effective_groups": independence.get("effective_groups"),
                           "groups": independence.get("groups"), "circular": independence.get("circular"),
                           "one_family": independence.get("one_family"),
                           "supporting_groups": ((report.get("monitoring") or {}).get("signals") or {})
                           .get("supporting_groups"),
                           "decision": (report.get("monitoring") or {}).get("decision")}}


def measure(foresight_mode: str | None = None, parts=None) -> list[dict]:
    """One measurement per case of corpus_announcements.CASES, in one scratch instance, offline. `foresight_mode`
    (None: the row absent, as shipped) and `parts` set the scratch individual's foresight mode."""
    web = A.build_web().start()
    web.server.handle_error = lambda request, client_address: None
    try:
        with tempfile.TemporaryDirectory(prefix="nsf-fore-") as directory:
            path = Path(directory) / "research.sqlite"
            db = store.create(path, C.T0, note="research baseline (offline, fictional corpus)")
            try:
                state.set_config(db, {"enabled": True, "min_domain_interval": 0.0}, C.T0)
                if foresight_mode is not None:
                    from ...foresight import config as foresight_config
                    foresight_config.set_mode(db, foresight_mode, parts)
                clock = _Clock(C.T0)
                services = svc_mod.build(db, path, fixture=web, providers=[CorpusProvider(A.search_results())],
                                         clock=clock, sleep=lambda seconds: None)
                return [_measure_case(db, services, clock, case, n) for n, case in enumerate(A.CASES)]
            finally:
                db.close()
    finally:
        web.stop()


def render(rows: list[dict]) -> str:
    lines = []
    for r in rows:
        lines += [f"== {r['case']}: {r['question']}", f"status: {r['status']}",
                  f"select order : {' '.join(r['selected'])}", f"read order   : {' '.join(r['read'])}"]
        if r["pages_read_before_independent"] is not None:
            lines.append(f"pages read before the independent page: {r['pages_read_before_independent']}")
        lines.append(f"supporting groups: {len(r['groups'])}")
        for i, g in enumerate(r["groups"], 1):
            lines.append(f"  group {i}: pages={g['pages']} origin_keys={g['origin_keys']} credited={g['credited']}")
        v = r["verdict"]
        lines += [f"verdict: label={v['label']} state={v['state']} basis={v['basis']} "
                  f"independent_groups={v['independent_groups']}"]
        lines += [f"  reason: {x}" for x in v["reasons"] or ()]
        lines += [f"caution (caution_detail off): {r['caution']['detail_off']}",
                  f"caution (caution_detail on) : {r['caution']['detail_on']}",
                  f"monitoring: {json.dumps(r['monitoring'], sort_keys=True)}", ""]
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--json", action="store_true", help="print the measurements as JSON")
    args = parser.parse_args(argv)
    rows = measure()
    print(json.dumps(rows, indent=1, sort_keys=True) if args.json else render(rows))
    return 0


if __name__ == "__main__":
    sys.exit(main())
