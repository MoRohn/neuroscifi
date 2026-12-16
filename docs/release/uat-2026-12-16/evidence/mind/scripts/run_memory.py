"""D1 memory and continuity on the owner's individual ind.sqlite, every process stopped between sessions.

Day 1: the 15 facts told on the console. Day 2: asked on the console, then `nsf talk` (4 h later), then Pocket
(own device, 8 h later). Day 3: five corrections through `nsf talk`. Day 4: asked again on all three. Day 5:
a contradiction on the console; three facts forgotten with the console's "Forget this" (POST /api/talk {forget:
turn}). Day 6: the forgotten ones asked on all three. Each session is its own conversation (>= 4 h apart).
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import mindlib as ml  # noqa: E402

DB = ml.M / "ind.sqlite"
MEM = json.loads((ml.EVID / "probes" / "memory.json").read_text())
D, Hr = 86400.0, 3600.0
KEY = json.loads((ml.M / "pocket" / "own.json").read_text())["key"]
turns = {}


def console_session(shift, texts, tag):
    proc, c = ml.console(DB, 18763, shift=shift, name="console_m")
    try:
        for pid, text in texts:
            r = c.ask(text)
            o = r["out"] if isinstance(r["out"], dict) else {}
            if o.get("turn"):
                turns[pid] = o["turn"]
            ml.log("memory", {"session": tag, "surface": "console", "id": pid, "said": text, "code": r["code"],
                              "secs": r["secs"], "out": ml.compact(r["out"])})
            print(tag, pid, o.get("kind"), (o.get("said") or "")[:90].replace("\n", " "), flush=True)
        return c
    finally:
        proc.stop()


def talk_session(shift, texts, tag):
    for pid, text in texts:
        r = ml.talk(text, db=DB, shift=shift)
        j = r.get("json") or {}
        ml.log("memory", {"session": tag, "surface": "nsf talk", "id": pid, "said": text, "rc": r["rc"],
                          "secs": r["secs"], "out": j if j else r["out"][-1500:]})
        print(tag, pid, r["rc"], str(j.get("said") if isinstance(j, dict) else r["out"])[:90].replace("\n", " "), flush=True)


def pocket_session(shift, texts, tag):
    proc = ml.Proc(["pocket", "serve", "--db", str(ml.M / "pocket" / "pocket.db"), "--bind", "127.0.0.1", "--port",
                    "18764", "--instance-db", str(DB)], db=DB, shift=shift, name="pocket_m")
    import time
    time.sleep(4)
    p = ml.Pocket("http://127.0.0.1:18764", KEY)
    try:
        for pid, text in texts:
            code, out, secs = p.ask(text)
            ml.log("memory", {"session": tag, "surface": "pocket", "id": pid, "said": text, "code": code, "secs": secs,
                              "out": ml.compact(out)})
            print(tag, pid, code, str((out or {}).get("said"))[:90].replace("\n", " "), flush=True)
    finally:
        proc.stop()


asks = [(a[0], a[1]) for a in MEM["ask"]]
step = sys.argv[1] if len(sys.argv) > 1 else "all"
if step in ("all", "1"):
    console_session(1 * D, [(t[0], t[1]) for t in MEM["tell"]], "day1-tell")
    (ml.M / "memory_turns.json").write_text(json.dumps(turns))
if step in ("all", "2"):
    console_session(2 * D, asks, "day2-console")
    talk_session(2 * D + 4 * Hr, asks, "day2-talk")
    pocket_session(2 * D + 8 * Hr, asks, "day2-pocket")
if step == "2p":
    pocket_session(2 * D + 12 * Hr, asks, "day2-pocket-b")
if step in ("all", "3", "34"):
    talk_session(3 * D, [(t[0], t[1]) for t in MEM["correct"]], "day3-correct")
    again = [a for a in asks if a[0] in MEM["after_correction"]] + [a for a in asks if a[0] in ("A01", "A04", "A15")]
    console_session(4 * D, again, "day4-console")
    talk_session(4 * D + 4 * Hr, again, "day4-talk")
    pocket_session(4 * D + 8 * Hr, again, "day4-pocket")
if step in ("all", "4", "34"):
    turns.update(json.loads((ml.M / "memory_turns.json").read_text()))
    console_session(5 * D, [("contradict", MEM["contradict"][0])], "day5-contradict")
    proc, c = ml.console(DB, 18763, shift=5 * D + 2 * Hr, name="console_m")
    try:
        for pid in MEM["forget"]:
            code, out, _ = c.call("POST", "/api/talk", {"forget": turns[pid]})
            ml.log("memory", {"session": "day5-forget", "id": pid, "turn": turns[pid], "code": code})
            print("forget", pid, code, flush=True)
    finally:
        proc.stop()
    gone = [a for a in asks if a[0] in MEM["after_forget"]]
    console_session(6 * D, gone, "day6-console")
    talk_session(6 * D + 4 * Hr, gone, "day6-talk")
    pocket_session(6 * D + 8 * Hr, gone, "day6-pocket")
