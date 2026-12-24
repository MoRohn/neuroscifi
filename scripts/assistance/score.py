"""Combine the public probes and selected independent test assertions. Exclude paths, excerpts and raw errors."""
import json
import math
from pathlib import Path
import sys
from xml.etree import ElementTree


def percentile(values):
    series = sorted(x for x in values if x is not None)
    return {"n": len(series), **({key: series[math.ceil(p * len(series))-1] for key, p in
                               (("p50", .50), ("p95", .95))} if series else {})}


def summary(rows):
    return {"cases": len(rows), "verified": sum(item["verified"] for item in rows),
            "seconds": percentile(item.get("seconds") for item in rows),
            "first_ms": percentile(item.get("first_ms") for item in rows)}


def public(path, count):
    traces = [json.loads(line) for line in path.read_text().splitlines()]
    assert [t["case"] for t in traces] == list(range(1, count+1))
    keys = ("case", "domain", "status", "verified", "first_ms", "seconds", "rows", "observed",
            "wrong_target", "sha256", "operations", "usage")
    return [{k: t[k] for k in keys if k in t} for t in traces]


def controlled(path, selector):
    outcomes = {}
    for test in ElementTree.parse(path).iter("testcase"):
        name = test.get("name")
        if name.startswith(selector + "["):
            outcomes[name.split("[", 1)[1][:-1]] = {"verified": len(test) == 0,
                                                    "seconds": float(test.get("time"))}
    return outcomes


def score(work):
    reports = {}
    for key, n, before, after in (("pdf", 15, "baseline.jsonl", "proofpdf"), ("csv", 6, "flow-before", "confirmedflow")):
        groups = [public(work / f, n) for f in (before, after)]
        reports[key] = {stage: {"summary": summary(group), "traces": group} for stage, group in
                        zip(("release", "candidate"), groups)}
    for key, selector, before, after in (
        ("device", "test_document_task", "desk-base.xml", "final3.xml"),
        ("pocket", "test_packet_from_paired_phone", "pocket-base.xml", "final3.xml"),
    ):
        old, new = [controlled(work / f, selector) for f in (before, after)]
        assert len(old) == 6 and old.keys() <= new.keys()
        reports[key] = {}
        for tag, cases in (("release", old), ("candidate", new)):
            selected = [{"case": name, **cases[name]} for name in old]
            reports[key][tag] = {"summary": summary(selected), "traces": selected}
    return reports


if __name__ == "__main__":
    print(json.dumps(score(Path(sys.argv[1])), indent=2))
