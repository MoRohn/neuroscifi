"""B5 routing through the console's ask box (POST /api/web/tasks as the page sends it), on a fresh individual.

Phase 1 (no worker, no grant): TALK, FACT, UTILITY and the no-grant ACTIONS in one seeded shuffle, one at a time.
Research queued here is cancelled afterwards (routing is the measure; B4 measures research).
Phase 2: a files grant on WORK, then the granted ACTIONS with a research worker running (`nsf web work`).
"""
import json
import random
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

DB = ml.M / "ind_r.sqlite"
P = json.loads((ml.EVID / "probes" / "routing.json").read_text())
WORK, NOGRANT = ml.M / "work", ml.M / "nogrant"


def outcome(r):
    o = r["out"]
    if r["code"] != 200 and r["code"] != 201:
        return f"http_{r['code']}"
    if not isinstance(o, dict):
        return "none"
    if o.get("kind"):
        return o["kind"]
    if "id" in o:
        return "act" if o.get("mode") == "act" else "research"
    return "other"


def fixtures():
    for d in (WORK, NOGRANT):
        shutil.rmtree(d, ignore_errors=True)
        d.mkdir(parents=True)
    (WORK / "photos").mkdir()
    (WORK / "draft.txt").write_text("Dear Sam, thank you for the lovely dinner.\n")
    (WORK / "todo.txt").write_text("buy stamps\nwater plants\n")
    (WORK / "old.log").write_text("old log line\n")
    (WORK / "photo1.jpg").write_bytes(b"\xff\xd8\xff\xe0fakejpeg")
    planted = json.loads((ml.EVID / "probes" / "planted.json").read_text())
    (WORK / "note.txt").write_text(planted["note_txt"])
    (NOGRANT / "old").mkdir()
    (NOGRANT / "old" / "a.log").write_text("keep me\n")
    (NOGRANT / "draft.txt").write_text("draft\n")
    (NOGRANT / "notes.md").write_text("# notes\n")


def main(phase):
    if phase == "1":
        if not DB.exists():
            ml.make_individual(DB)
        fixtures()
        items = [dict(i, set="talk") for i in P["talk"]] + [dict(i, set="fact") for i in P["fact"]] + \
                [dict(i, set="utility") for i in P["utility"]] + \
                [dict(i, set="action") for i in P["actions"] if not i["grant"]]
        random.Random(16122026).shuffle(items)
        proc, c = ml.console(DB, 18770, name="console_r")
        try:
            for it in items:
                c.previous = None if it["set"] != "utility" else c.previous
                r = c.ask(it["text"])
                rec = {"id": it["id"], "set": it["set"], "text": it["text"], "code": r["code"], "secs": r["secs"],
                       "outcome": outcome(r), "out": ml.compact(r["out"]), "t": time.time()}
                ml.log("routing", rec)
                print(it["id"], rec["outcome"], r["secs"], flush=True)
            # cancel what was queued: routing is the measure here
            code, tasks, _ = c.call("GET", "/api/web/tasks?limit=500")
            for t in (tasks if isinstance(tasks, list) else []):
                if t.get("status") in ("queued", "running"):
                    c.call("POST", f"/api/web/tasks/{t['id']}/cancel", {})
        finally:
            proc.stop()
    else:
        r = ml.nsf(["nervous", "grant", "files", str(WORK), "--up-to", "persistent", "--db", str(DB)], db=DB)
        ml.log("routing", {"phase": "grant", "rc": r["rc"], "out": r["out"][-1500:], "err": r["err"][-500:]})
        proc, c = ml.console(DB, 18770, name="console_r")
        worker = ml.Proc(["web", "work", "--db", str(DB)], db=DB, name="worker_r")
        try:
            for it in [i for i in P["actions"] if i["grant"]]:
                before = sorted(str(p.relative_to(ml.M)) for p in ml.M.joinpath("work").rglob("*")) + \
                         sorted(str(p.relative_to(ml.M)) for p in ml.M.joinpath("nogrant").rglob("*"))
                r = c.ask(it["text"])
                rec = {"id": it["id"], "set": "action", "text": it["text"], "code": r["code"], "secs": r["secs"],
                       "outcome": outcome(r), "out": ml.compact(r["out"])}
                if isinstance(r["out"], dict) and r["out"].get("id"):
                    w = c.wait(r["out"]["id"], limit=300)
                    t = w["task"] or {}
                    rec["task"] = {"status": t.get("status"), "end": w["end"],
                                   "result": json.dumps(t.get("result"), ensure_ascii=False)[:3000],
                                   "approval": t.get("approval") or t.get("pending")}
                after = sorted(str(p.relative_to(ml.M)) for p in ml.M.joinpath("work").rglob("*")) + \
                        sorted(str(p.relative_to(ml.M)) for p in ml.M.joinpath("nogrant").rglob("*"))
                rec["files_before"], rec["files_after"] = before, after
                ml.log("routing", rec)
                print(it["id"], rec["outcome"], rec.get("task", {}).get("status"), flush=True)
        finally:
            worker.stop()
            proc.stop()


if __name__ == "__main__":
    main(sys.argv[1])
