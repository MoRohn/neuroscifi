"""Independent, public-only verifier. Run against either tree using PYTHONPATH. No owner DB, keys or models."""
import argparse
import datetime
import json
import math
from pathlib import Path
import re
import resource
import sys
import tempfile
import time
import urllib.request

from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, services, state


# Frozen before candidate tuning. These names do not appear in the development probes.
PYPI = "attrs blinker certifi click filelock flask httpx idna itsdangerous jinja2 markdown packaging platformdirs pygments six"
NPM = "axios dayjs debug dotenv express glob lodash mime minimist ms nanoid qs react semver uuid"


def cases():
    for python, node in zip(PYPI.split(), NPM.split(), strict=True):
        yield "PyPI", python, f"What is the latest version of {python} on PyPI?"
        yield "npm", node, f"What is the current version of {node} on npm?"


def truth(eco, name):
    url = (f"https://pypi.org/pypi/{name}/json" if eco == "PyPI" else
           f"https://registry.npmjs.org/{name}/latest")
    with urllib.request.urlopen(url, timeout=8) as response:
        record = json.load(response)
        info = record["info"] if eco == "PyPI" else record
        assert info["name"].lower() == name
        return dict(version=info["version"], url=url, checked_at=time.time(), server_date=response.headers.get("Date"))


def grade(report, eco, name, version):
    # First substantive claim only. A matching number elsewhere in the report earns nothing.
    claim = next((c for c in report.get("answer", []) if c.get("status") != "summary"), {})
    cited = [s for s in report.get("sources", []) if s["n"] in claim.get("citations", [])]
    target = f"https://pypi.org/project/{name}" if eco == "PyPI" else f"https://npmjs.com/package/{name}"
    source = any(s["url"].rstrip("/").lower().replace("www.", "") == target and
                 s["retrieval_mode"] == "api" and s.get("retrieved_at") for s in cited)
    text = claim.get("text", "")
    correct = (version and re.search(r'(?<![\w.])' + re.escape(version) + r'(?!\w|[.-]\w)', text)
               and name in text.lower() and eco.lower() in text.lower())
    return dict(cited=bool(source), correct=bool(correct and source and report.get("live") and
                                              (report.get("freshness") or {}).get("satisfied")),
                answered=bool(claim.get("citations")), claim=text[:180] if source else None)


def metrics(rows):
    def distribution(times):
        return {f"p{p}": sorted(times)[math.ceil(len(times)*p/100)-1] if times else None for p in (50, 95)}
    return dict(n=len(rows), **{k: sum(bool(r.get(k)) for r in rows) for k in
                               ("correct", "answered", "cited", "timeout", "truth_missing")},
                within_5s=sum(bool(r.get("correct")) and r["seconds"] <= 5 for r in rows),
                complete=distribution([r["seconds"] for r in rows]),
                verified=distribution([r["seconds"] for r in rows if r.get("correct")]),
                **{k: sum(r.get(k, 0) for r in rows) for k in ("requests", "browser_sessions", "queries")})


def run():
    rows = []
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "probe.sqlite"
        db = store.create(path, time.time())
        state.set_config(db, {"enabled": True, "daily_provider_queries": {"brave": 0}}, time.time())
        svc = services.build(db, path)
        try:
            for eco, name, q in cases():
                row = dict(question=q, registry=eco, start=time.time())
                t = time.monotonic()
                report = {}
                try:
                    task = orchestrator.submit(db, q, time.time(), origin="cli", budget={"max_seconds": 15})
                    done = orchestrator.run(db, task["id"], svc)
                    report = done.get("result") or {}
                    row.update(status=done["status"], **{k: done["usage"][k] for k in
                                                         ("requests", "browser_sessions", "queries")})
                except Exception as exc:
                    row.update(error=type(exc).__name__)
                row["seconds"] = round(time.monotonic()-t, 4)
                row["timeout"] = row["seconds"] >= 15
                try:
                    row["truth"] = truth(eco, name)
                except Exception as exc:
                    row.update(truth_missing=type(exc).__name__)
                row.update(grade(report, eco, name, row.get("truth", {}).get("version")))
                rows.append(row)
                print(name, row["seconds"], row["correct"], file=sys.stderr, flush=True)
        finally:
            svc.close()
            db.close()
    return {"at": datetime.datetime.now(datetime.UTC).isoformat(), "rows": rows,
            "peak_rss_bytes": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * (1 if sys.platform == "darwin" else 1024),
            "groups": {e: metrics([r for r in rows if not e or r["registry"] == e]) for e in ("PyPI", "npm", "")}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.write_text(json.dumps(run(), indent=2)+"\n")
