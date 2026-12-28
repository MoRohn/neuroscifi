"""Live public CSV to a signed, disposable loopback recipient. Does not use the owner's instance."""
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import tempfile
import time
from types import SimpleNamespace
from unittest.mock import patch

from neuroscifi.console import server
from neuroscifi.nervous.levels import sandbox
from neuroscifi.webcortex import net, orchestrator, services, state

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tests/nervous/mesh"))
from mesh_testkit import make_pair, close_pair  # noqa: E402

CASES = [
    ("mwaskom/seaborn-data/master/iris.csv", "species", "setosa"),
    ("plotly/datasets/master/2014_usa_states.csv", "State", "Alaska"),
    ("vega/vega-datasets/main/data/seattle-weather.csv", "weather", "drizzle"),
    ("cs109/2014_data/master/countries.csv", "Region", "AFRICA"),
    ("mwaskom/seaborn-data/master/penguins.csv", "island", "Torgersen"),
    ("mwaskom/seaborn-data/master/tips.csv", "day", "Sun"),
]


def workflow(case, path, column, value, *, listing=None, witness=None):
    url = listing or "https://raw.githubusercontent.com/" + path
    question = f"Find the CSV at {url} where {column} = {value} and save it in my work folder on laptop."
    oracle = net.SafeFetcher(net.NetPolicy()).fetch(path if listing else url)
    rows = list(csv.reader(io.StringIO(oracle.body.decode("utf-8-sig"), newline="")))
    expected = [rows[0]] + [r for r in rows[1:] if r[rows[0].index(column)] == value]
    with tempfile.TemporaryDirectory() as tmp, patch.object(sandbox, "available", return_value=None):
        pair = make_pair(Path(tmp).resolve())
        try:
            pair.ready()
            pair.run_device(wait=.2)
            state.set_config(pair.db, {"enabled": True}, time.time())
            svc = services.build(pair.db, pair.home_path)
            try:
                start = time.monotonic()
                task = server._web_submit(SimpleNamespace(db=pair.db, now=time.time()), {}, {}, {"objective": question})
                if "id" not in task:
                    return {"case": case, "status": task.get("kind"), "verified": False}
                done = orchestrator.run(pair.db, task["id"], svc)
                seconds = time.monotonic()-start
                report = done.get("result") or {}
                files = list(pair.workspace.iterdir())
                data = files[0].read_bytes() if len(files) == 1 else b""
                digest = hashlib.sha256(data).hexdigest()
                physical = list(csv.reader(io.StringIO(data.decode("utf8"), newline="")))
                passed = (physical == expected and len(expected) > 1 and any(
                    s["url"] in (oracle.final_url, oracle.url) and s.get("cited") for s in report.get("sources", [])))
                evidence = report.get("assistance", {})
                if listing:
                    print(json.dumps({"question": question, "data_source": evidence.get("url"),
                                      "file": files[0].name if data else None, "result": physical[:2]}))
                    passed = passed and physical == [["Name", "Code"], ["New Zealand", "NZ"]] and any(
                        s["url"] == listing and s.get("cited") for s in report.get("sources", []))
                targets = [d for d, in pair.db.execute("SELECT device FROM nervous_requests")]
                if (listing and witness and passed and done["status"] == "completed"
                        and targets == [pair.device_id] and evidence.get("sha256") == digest):
                    with Path(witness).open("xb") as proof:
                        proof.write(data)
                return {"case": case, "status": done["status"], "verified": passed, "seconds": round(seconds, 3),
                        "first_ms": evidence.get("first_ms"), "usage": done["usage"], "rows": len(expected)-1,
                        "observed": max(0, len(physical)-1), "wrong_target": any(d != pair.device_id for d in targets),
                        "sha256": digest if data else None, "operations": len(targets),
                        "answer": (report.get("answer") or [{}])[0].get("text", "")[:235]}
            finally:
                svc.close()
        finally:
            close_pair(pair)


if __name__ == "__main__":
    if sys.argv[1:2] == ["--demo"]:
        outcome = workflow(7, "https://datahub.io/core/country-list/_r/-/data.csv", "Code", "NZ",
                           listing="https://datahub.io/core/country-list", witness=sys.argv[2] if len(sys.argv) == 3 else None)
        print(json.dumps(outcome))
        raise SystemExit(0 if outcome["verified"] and not outcome["wrong_target"] else 1)
    for i, row in enumerate(CASES, 1):
        print(json.dumps(workflow(i, *row)), flush=True)
