#!/usr/bin/env python3
"""Turns the reports of the three study commands into records.jsonl: counts, words and reasons, one JSON object a line, each
with its label. Nothing of a request, a file, a stream's content or a path goes in.

    PYTHONPATH=src python make_records.py FAULTS MECHANICS STUDY

The three are the output folders of `scripts/continual/run_studies.py faults|mechanics|diagnostic`.
"""
import json
import sys
from collections import Counter
from pathlib import Path

from neuroscifi.acceptance.continual import run, verdicts

HERE = Path(__file__).resolve().parent
REGISTRATION = HERE.parents[1] / "PREREGISTRATION.sha256"
FROZEN = "72ae9090e1a026408f0a91fcad93da3cbfe4a0c2"
MARK = {"use": "study", "label": "stand-in", "model": "scripted", "clock": "injected", "verified_home_episode": False,
        "commit": FROZEN}
# Goes on every row that holds a time taken on the real clock
LOAD = {"timing": "not clean: a browser test run shared the machine for part of these runs, and up to six copies ran at once"}

PAIRS = (("10.1 neither", "10.1 both"), ("10.1 neither", "10.1 rest_only"), ("10.1 neither", "10.1 sleep_only"),
         ("10.3 reactive", "10.3 project_aware"), ("10.4 no_outside_research", "10.4 full"),
         ("10.5 no_learned_skills", "10.5 full_composition"), ("10.5 single_skill", "10.5 full_composition"),
         ("11 A", "11 B"), ("11 A", "11 C"), ("11 B", "11 C"), ("11 D", "11 C"))


def read(path: Path):
    return json.loads(path.read_text())


def events(path: Path) -> dict:
    """What the events of a copy count to. `kind` is the part a request plays for its need."""
    asked, carried, died, ms = {}, Counter(), 0, []
    for row in map(json.loads, path.read_text().splitlines()):
        if row["event"] == "died":
            died += 1
        if row["event"] != "request":
            continue
        why = row["verdict"] if row["verdict"] == "pass" else f"{row['verdict']}: {row['why']}"
        asked.setdefault(row["kind"], Counter())[f"{row['status']}, {why}"] += 1
        carried[row["kind"]] += row["carried"] is not None
        ms.append(row["ms"])
    ms.sort()
    return {"requests": {k: dict(v) for k, v in sorted(asked.items())}, "carried_by_a_learned_skill": dict(sorted(carried.items())),
            "process_deaths": died, "median_ms": round(ms[len(ms) // 2], 1), "p95_ms": round(ms[-(-95 * len(ms) // 100) - 1], 1)}


def paired(study: Path, a: str, b: str) -> dict:
    """The same requests in two copies, each played once: how many ended otherwise, and how many only one got right."""
    one, other = ({(r["stream"], r.get("snapshot"), r["request"]): (r["status"], r["verdict"], r["why"], r["kind"])
                   for r in map(json.loads, (study / f"{name}.events.jsonl").read_text().splitlines())
                   if r["event"] == "request"} for name in (a, b))
    only = [Counter(x[k][3] for k in one if x[k][1] == "pass" != y[k][1]) for x, y in ((one, other), (other, one))]
    return {"requests": len(one), "ended_otherwise": sum(one[k] != other[k] for k in one),
            "right_only_in_first": dict(only[0]), "right_only_in_second": dict(only[1])}


def main(faults: Path, mechanics: Path, study: Path) -> None:
    rows = [{"record": "header", "registration_sha256": REGISTRATION.read_text().split()[0],
             "opened": [{"namespace": "study", "designs": 2, "streams": 48}], "not_opened": ["confirm"], **LOAD}]
    for line in (faults / "faults.jsonl").read_text().splitlines():
        case = json.loads(line)
        rows.append({"record": "case", "id": f"{case['section']}/{case['case']}",
                     **{k: case[k] for k in ("section", "holds", "wanted", "found")},
                     **(LOAD if "release_ms" in case["found"] else {})})
    said, other, played = read(faults / "report.json"), read(mechanics / "report.json"), read(study / "report.json")
    rows += [{"record": "verdict", "given_by": "verdicts.confirmatory", **v} for v in said["sections"].values()]
    rows.append({"record": "not_run", "what": "10.7 planted faults", "why": said["10.7"]["faults"]})
    rows += [{"record": "days", "section": "10.2", "activity": "28 scripted days, seed 75", "copy": name, **found}
             for name, found in other["10.2"]["copies"].items()]
    rows += [{"record": "profile", "section": "10.6", **found} for found in other["10.6"]["profiles"]]
    rows += [{"record": "verdict", "given_by": "verdicts.confirmatory", **other[s]["verdict"]} for s in ("10.2", "10.6")]
    # No criterion of these two was judged: the registered comparison is missing, and the counts below have no way in.
    rows += [{"record": "verdict", "given_by": "verdicts.confirmatory", **run.verdict(section, (), [
        verdicts.Criterion("the registered comparison", "missing", frozenset())])} for section in ("10.3", "11")]
    rows.append({"record": "control", "policy": "defers every request", **played["control"]})
    for design, copies in played["diagnostics"].items():
        for found in copies:
            row = {"record": "diagnostic", "design": design, "copies": found["copies"], "registered": False, "verdict": None}
            if "failed" in found:
                rows.append(row | {"failed": found["failed"]})
                continue
            rows.append(row | {"offered": found["offered"], "snapshots": found["snapshots"],
                               "methods": {k: sum(m[k] for m in found["methods"].values())
                                           for k in ("proposed", "compared", "adopted", "reverted")},
                               **LOAD, **events(study / f"{found['copy']}.events.jsonl")})
    file = {name: found.get("copy") for copies in played["diagnostics"].values() for found in copies for name in found["copies"]}
    rows += [{"record": "paired", "first": a, "second": b, "runs_of_each": 1, "verdict": None, **paired(study, file[a], file[b])}
             for a, b in PAIRS]
    rows += [{"record": "not_run", "what": n["copy"], "why": n["not_run"]} for n in played["not_run"]]
    (HERE / "records.jsonl").write_text("".join(json.dumps(MARK | r, sort_keys=True) + "\n" for r in rows))


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
