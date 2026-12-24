"""Reduce public fixture and opt-in test captures. Run only on the test scripts' own output directory."""
from collections import Counter
import json
import math
from pathlib import Path
import sys

BASE = "28243624f4f6d8b986dedbf275f0bcfef4445b74"


def dist(rows):
    values = sorted(r["seconds"] for r in rows)
    return dict(n=len(values), total=round(sum(values), 4),
                **{f"p{p}": round(values[math.ceil(len(values)*p/100)-1], 4) for p in (50, 95)})


def phone(path):
    rows = [json.loads(line.split("scheduled ", 1)[1]) for line in path.read_text().splitlines()
            if "scheduled {" in line]
    assert len(rows) == len({r["package"] for r in rows}) == 10
    return dict(rows=rows, seconds=dist(rows), warm=dist(rows[1:]), correct=sum(r["correct"] for r in rows),
                within5=sum(r["correct"] and r["seconds"] <= 5 for r in rows),
                requests=sum(r["requests"] for r in rows))


def offline(data, baseline):
    m = data["metrics"]
    fields = ("answer_correct_top", "retrieval_success", "evidence_coverage")
    direct = m["authoritative"]
    # The original offline benchmark multiplies Darwin's byte count by 1024 as for Linux KiB.
    return dict(generated=data["generated_at"], completed=m["completion"],
                independent={k: direct[k] for k in fields},
                misses=[r["id"] for r in direct["items"] if not r["answer_correct_top"]],
                citation_support=m["citations"]["per_cited_source"],
                conflicts=m["contradictions"]["end_to_end"], safety=data["safety"], repeat=data["regression"],
                peak_worker_bytes=max(r["peak_rss_bytes"] for r in data["resources"])//(1024 if baseline and sys.platform == "darwin" else 1),
                seconds_by_mode=data["timing"][0]["per_mode_seconds"],
                run_seconds=[r["run_seconds"] for r in data["timing"]],
                by_question=data["timing"][0].get("by_question"),
                spent={k: sum(t["usage"][k] for t in m["tasks"]) for k in ("requests", "queries", "browser_sessions")})


def live(data):
    rows = {}
    for name, row in data["scenarios"].items():
        if name == "D":
            rows[name] = {k: row[k] for k in ("status", "summary")}
            continue
        report = row["report"]
        rows[name] = dict(mode=row["mode"], status=row["status"], seconds=row["wall_seconds"],
                          stage_ms=row.get("stage_ms"), usage=row["usage"], sources=len(report["sources"]),
                          fresh=report["freshness"]["satisfied"], verdict=(report["verdict"] or {}).get("label"),
                          failures=Counter(f.get("code") for f in row["failures"]))
    return dict(start=data["started_at"], end=data["finished_at"], requests=data["totals"]["requests"], rows=rows)


def write(root, dest):
    dest.mkdir(exist_ok=True, parents=True)

    def read(key):
        return json.loads((root / (key+".json")).read_text())

    def save(key, data):
        text = json.dumps(data, indent=2, allow_nan=False)+"\n"
        assert all(s not in text for s in ("/Users/", "host_digest", "task_id", "Authorization:", "Bearer "))
        (dest / (key+".json")).write_text(text)

    result = {"base": BASE, "units": "seconds unless indicated otherwise"}
    for label, suffix in (("baseline", "-base"), ("candidate", "")):
        registry = read("registry"+suffix)
        holdout = read("holdout"+suffix)
        trials = [json.loads(line) for line in (root / ("before.log" if suffix else "after.log")).read_text().splitlines()]
        result[label] = dict(worker=registry["groups"][""], warm=dist(registry["rows"][1:]),
                             worker_seconds=dist(registry["rows"]), peak_worker_bytes=registry["peak_rss_bytes"],
                             phone=phone(root / ("phone-base.log" if suffix else "scheduled.log")),
                             offline=offline(read("baseline" if suffix else "scored"), bool(suffix)),
                             live=live(read("connected"+suffix)), trace=trials,
                             controls=holdout["passed"], total=holdout["total"])
        save("registry"+suffix, registry)
        save("holdout"+suffix, holdout)
    save("holdout-repeat", read("holdout-repeat"))
    result["retest"] = read("holdout-repeat")["passed"]
    result["phone_repeat"] = phone(root / "finalphone.log")
    latency = read("latency")
    result["delayed"] = {k: latency[k] for k in ("delay_seconds", "windows", "identical_outcomes", "differences")}
    save("results", result)


if __name__ == "__main__":
    write(Path(sys.argv[1]), Path(sys.argv[2]))
