"""One scripted stretch of ordinary use and everything the learning process then chose, for the tests of the method
versions: the same requests and the same calls whatever versions are in force. No network, no model."""
import json

import chainkit as ck
import growthkit as kit
import nervous_typedkit as typed
from neuroscifi.growth import forecasts, methods, queue
from neuroscifi.growth import store as growth
from neuroscifi.nervous import record

RENAMES = (*typed.PAIRS, ("plan.txt", "goal.txt"), ("one.txt", "two.txt"), ("red.txt", "blue.txt"))
GOAL = [typed.there("trips"), typed.exists("trips/a.txt"), typed.absent("a.txt")]


def in_place(ask):
    said, files, goal, calls = ask
    return said, [*files, "keep/old.txt"], goal, calls


def put_in_force(db, stage, slot, rule):
    """As the method loop would, on figures that win; the slot's version in force."""
    mid = methods.challenge(db, stage, slot, rule, {}, basis="1" * 32, design={}, now=kit.T0)
    methods.adopt(db, mid, kit.WON, kit.T0)
    return mid


def failed(world, like: dict) -> None:
    """One more request of the class of this episode, at the same time, that failed."""
    row = dict(like, id=kit.episode_id(1), outcome="failed", channel="none", verbs=json.dumps(like["verbs"]))
    row = {k: v for k, v in row.items() if k in record.EPISODE_COLUMNS and k != "policy"}
    kit.write(world.db, f"INSERT INTO nervous_episodes({', '.join(row)}) VALUES({', '.join('?' * len(row))})",
              tuple(row.values()))


def ordinary_use(world):
    """Six renames that went well; then a new folder asked for four times, of which one failed."""
    for ask in [typed.renaming(*pair) for pair in RENAMES] + [typed.folder(n) for n in typed.FOLDERS]:
        done = world.ask(*in_place(ask))
        assert done.outcome == "verified", done.events
    failed(world, done.episode)


def whole(world):
    done = world.ask("Create a folder named trips and move a.txt to trips/a.txt", ["a.txt", "keep/old.txt"], GOAL,
                     [typed.make("trips"), typed.move("a.txt", "trips/a.txt")])
    assert (done.outcome, done.fired) == ("verified", False), done.events


def choices(world) -> dict:
    """What was chosen, without the ids and the measured seconds, which differ from run to run."""
    db = world.db
    does = {s["id"]: "+".join(sorted({step["op"] for step in s["body"]["steps"]})) for s in record.skills(db) if s["body"]}
    of = {o["id"]: (o["kind"], "/".join(o["shape"].get("verbs", ()))) for o in growth.opportunities(db)}
    steps = {s["id"]: s for s in queue.steps(db)}
    took = [[*of[f["opportunity_id"]], f["choice"], f["version"], f["inputs"]["score"], f["probability"],
             sorted(f["inputs"]), [[a.get("kind") or a["way"], a["score"]] for a in f["alternatives"] if "score" in a]]
            for f in forecasts.forecasts(db, kind="step_choice") if steps[f["subject"]]["kind"] == f["choice"]]
    tried = {does[s["id"]]: [[t["kind"], t["passed"], {k: v for k, v in t["detail"].items() if k != "ms"}]
                             for t in record.trials(db, s["id"])] for s in record.skills(db)}
    again = sorted([does[f["subject"]], f["version"], f["inputs"], f["due_at"] - f["committed_at"]]
                   for f in forecasts.forecasts(db, kind="hypothesis"))
    built = [[does[pin["skill"]] for pin in s["body"]["uses"]] for s in record.skills(db) if s["body"]["uses"]]
    return {"took": took, "tried": tried, "again": again, "built": built}


def stretch(tmp_path, monkeypatch, *in_force) -> tuple:
    """(the world, its choices) of the stretch under these (stage, slot, rule) versions, the baselines elsewhere."""
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    for way in in_force:
        put_in_force(world.db, *way)
    ordinary_use(world)
    ck.advance(world, cap=10_000)
    whole(world)
    ck.advance(world, cap=10_000)
    return world, choices(world)
