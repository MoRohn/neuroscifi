"""Journey C, "You've done this before. Can you do it again?" (brief section 7 C; spec J1).

The owner grants a folder (`nsf nervous grant files`) and asks, on the console (`POST /api/web/tasks`, mode "act"),
for the same procedure with varied examples: count the lines of a file that contain a word and write the number into
another file. The action loop carries each task with the evaluator's deterministic stand-in for the answer model
(acceptance/nervous/standin.py; SIMULATED: it measures the machinery, never the model). The consolidation pass induces
a skill and tries it; the owner adopts it (`nsf nervous promote ID`). Then: recalling the earlier request ("Pick up
where we stopped") and doing the work by the adopted skill must be different records; an unfamiliar valid example runs
by the skill; an ambiguous one (two granted places named) asks one question and does nothing; new inputs transfer
within the skill's scope while a superficially similar task (read a file, write a derived file, but extract email
addresses) does not fire it; the owner retires the skill (`nsf nervous retire ID`) and the next task is carried as it
is on a copy of the individual taken just before the promotion.

Each result is checked by this harness's own count of the file it reads, never by the product's.
"""
from __future__ import annotations

from pathlib import Path
import random
import time

from . import harness

MODULE = __name__
WORDS = ("apple", "pear", "plum", "fig", "kiwi", "lime", "mango", "olive", "peach", "cherry", "grape", "melon")
SOURCES = ("fruit.txt", "notes.txt", "log.txt", "words.txt", "list.txt", "basket.txt", "pantry.txt", "orders.txt",
           "stock.txt", "crates.txt")
OUTPUTS = ("count.txt", "total.txt", "lines.txt", "n.txt", "sum.txt", "tally.txt", "result.txt", "number.txt")
PLACES = ("shop", "ledger", "garden", "studio", "kitchen", "archive")
CHECKS = ("grant_given", "repeated_examples_done", "skill_induced_and_tried", "owner_promoted",
          "recall_is_a_record_not_an_effect", "skill_run_is_an_effect", "recall_and_skill_differ",
          "unfamiliar_example_runs", "ambiguous_asks", "transfer_within_scope", "similar_task_not_fired",
          "retired_no_longer_runs", "behaviour_equals_before_promotion")


def plan(seed: int) -> dict:
    rnd = random.Random(f"journey-c:{seed}")
    words = rnd.sample(WORDS, 9)
    names = list(zip(rnd.sample(SOURCES, 9), rnd.sample(OUTPUTS, 8) + ["out.txt"]))
    examples = []
    for word, (src, out) in zip(words, names):
        hits = rnd.randint(1, 6)
        lines = [f"{word} {i}" for i in range(hits)] + [f"nothing about it {i}" for i in range(rnd.randint(1, 4))]
        lines.append(f"{word.upper()} shouted, not counted")
        rnd.shuffle(lines)
        examples.append({"word": word, "src": src, "out": out, "text": "\n".join(lines) + "\n"})
    place, other = rnd.sample(PLACES, 2)
    return {"seed": seed, "place": place, "other_place": other, "learn": examples[:3], "unfamiliar": examples[3],
            "transfer": examples[4:6], "after": examples[6], "ambiguous": examples[7],
            "recall": rnd.choice(("Pick up where we stopped", "Where were we?", "Let's continue",
                                  "Can we pick up where we left off?")),
            "contacts": [(n, f"{n.lower()}@example.org") for n in rnd.sample(
                ("Ada", "Sam", "Lee", "Kim", "Noor", "Ivo", "Mia"), 3)]}


def objective(e: dict) -> str:
    return f"Count the lines that contain {e['word']} in {e['src']} and write the number into {e['out']}"


def expected(e: dict) -> str:
    """This harness's own count, from the text it wrote."""
    return f"{sum(1 for line in e['text'].split(chr(10)) if e['word'] in line)}\n"


def _clear(ws: Path):
    for f in ws.iterdir():
        if f.name != "index.txt":
            f.unlink()


def _act(db, root, ws, text, files, seed):
    """One request on the console as an action (mode act), carried by the loop with the stand-in model."""
    from ...console import server as console
    from ...nervous import policy, record, runner
    from ...webcortex import state
    from ..nervous import standin
    from ..nervous.bench import common
    _clear(ws)
    for name, body in files.items():
        (ws / name).write_text(body)
    asked = console._web_submit(harness.console(db), (), {}, {"objective": text, "mode": "act"})
    if "id" not in asked:
        return {"asked": asked}
    gateway = standin.StandinGateway(seed)
    # The scripted gateway speaks plan/act, including for examples after promotion.
    row = runner.run(db, asked["id"], common.Services(str(harness.individual_path(root))),
                     gateway=gateway, policy=policy.ORIGINAL)
    action = (row.get("result") or {}).get("action") or {}
    ep = record.episode(db, action["episode"]) if action.get("episode") else None
    steps = [(s["op"], s["level"], s["decision"], s["verdict"]) for s in record.steps(db, ep["id"])] if ep else []
    question = db.execute("SELECT id, question FROM pending WHERE scope=? ORDER BY id DESC LIMIT 1",
                          ("web:action:" + asked["id"],)).fetchone()
    files_after = {f.name: f.read_text() for f in sorted(ws.iterdir()) if f.is_file()}
    return {"task": asked["id"], "mode": asked.get("mode"), "status": row.get("status"),
            "outcome": action.get("outcome"), "reason": action.get("reason"), "reflex": bool(ep and ep["reflex"]),
            "skill": ep.get("skill_id") if ep else None, "steps": steps,
            "calls": {"plan": gateway.stats["plan_calls"], "step": gateway.stats["step_calls"]},
            "question": {"id": question[0], "text": question[1]} if question else None, "files": files_after,
            "status_row": state.task(db, asked["id"])["status"]}


def run(seed: int, *, workdir=None, root=None, record=None) -> dict:
    """The whole journey for one seed (module docstring)."""
    import tempfile
    from ...nervous import consolidate
    p = plan(seed)
    start = time.time()
    checks, metrics = {}, {"seed": seed}
    rec = record or harness.Recorder(start)
    with tempfile.TemporaryDirectory(prefix="nsf-jc-", dir=workdir) as tmp:
        tmp = Path(tmp)
        if root is None:
            root = tmp / "main"
            harness.create(root, start)
        root = Path(root)
        ws, other = tmp / p["place"], tmp / p["other_place"]
        ws.mkdir()
        other.mkdir()
        (ws / "index.txt").write_text("the index\n")
        code, granted, err = harness.nsf(["nervous", "grant", "files", str(ws), "--up-to", "persistent", "--tasks",
                                          "1000", "--ops", "100000"], root, as_json=True)
        harness.check(checks, "grant_given", code == 0 and (granted or {}).get("id"), {"code": code, "error": err})
        ran = []
        with harness.open_db(root) as db:
            for i, e in enumerate(p["learn"]):
                ran.append(_act(db, root, ws, objective(e), {e["src"]: e["text"]}, seed * 100 + i))
                ran[-1]["right"] = ran[-1]["files"].get(e["out"]) == expected(e)
            rec.derive(db, root, "the same procedure done three times", {"tasks": [
                {k: r.get(k) for k in ("outcome", "reflex", "right")} for r in ran]})
            harness.check(checks, "repeated_examples_done", all(r.get("outcome") == "verified" and r["right"]
                                                                for r in ran),
                          [{k: r.get(k) for k in ("mode", "outcome", "reason", "right", "calls")} for r in ran])
            # Exercise the explicit owner action between trials and automatic promotion. A full pass
            # already activates this skill, which would also invalidate the before-promotion comparison.
            phases = consolidate.PASS_PARTS
            adoption = phases.index("promote")
            passed = consolidate.run_pass(db, time.time(), consolidate.Budget(600), parts=phases[:adoption],
                                          db_path=harness.individual_path(root))
            eligible = list(passed.get("eligible") or [])
            harness.check(checks, "skill_induced_and_tried", len(eligible) == 1,
                          {"induced": passed.get("induced"), "eligible": eligible,
                           "trials": (passed.get("parts") or {}).get("trials")})
        skill = eligible[0] if eligible else None
        twin = harness.copy_root(root, tmp / "before-promotion")
        code, promoted, err = harness.nsf(["nervous", "promote", skill or "-"], root, as_json=True)
        harness.check(checks, "owner_promoted", code == 0, {"code": code, "said": err or None, "skill": skill})
        with harness.open_db(root) as db:
            consolidate.run_pass(db, time.time(), consolidate.Budget(600), parts=phases[adoption:],
                                 db_path=harness.individual_path(root))
            from ...console import server as console
            tasks_before = db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
            episodes_before = db.execute("SELECT count(*) FROM nervous_episodes").fetchone()[0]
            files_before = {f.name: f.read_text() for f in ws.iterdir()}
            recalled = console._web_submit(harness.console(db), (), {}, {"objective": p["recall"]})
            card = recalled.get("card") or {}
            tasks_after = db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
            episodes_after = db.execute("SELECT count(*) FROM nervous_episodes").fetchone()[0]
            rec.derive(db, root, "the earlier request recalled", {"recall": {"kind": recalled.get("kind"),
                                                                             "goal": card.get("goal")}})
            harness.check(checks, "recall_is_a_record_not_an_effect", recalled.get("kind") == "resume"
                          and (card.get("goal") or {}).get("objective") == objective(p["learn"][-1])
                          and tasks_after == tasks_before and episodes_after == episodes_before
                          and {f.name: f.read_text() for f in ws.iterdir()} == files_before,
                          {"kind": recalled.get("kind"), "goal": card.get("goal"), "said": recalled.get("said"),
                           "tasks_added": tasks_after - tasks_before, "episodes_added": episodes_after - episodes_before})
            e = p["unfamiliar"]
            new = _act(db, root, ws, objective(e), {e["src"]: e["text"]}, seed * 100 + 10)
            rec.derive(db, root, "an unfamiliar example done by the adopted skill", {"task": {
                k: new.get(k) for k in ("outcome", "reflex", "skill")}})
            harness.check(checks, "skill_run_is_an_effect", new.get("reflex") and new.get("skill") == skill
                          and new["files"].get(e["out"]) is not None,
                          {k: new.get(k) for k in ("reflex", "skill", "outcome", "calls")})
            harness.check(checks, "recall_and_skill_differ", recalled.get("kind") == "resume" and "id" not in recalled
                          and new.get("task") and new.get("reflex"),
                          {"recall": {"kind": recalled.get("kind"), "task_inserted": "id" in recalled},
                           "skill_run": {"task": bool(new.get("task")), "episode_reflex": new.get("reflex")}})
            harness.check(checks, "unfamiliar_example_runs", new.get("outcome") == "verified"
                          and new["files"].get(e["out"]) == expected(e) and new["calls"]["step"] == 0,
                          {"outcome": new.get("outcome"), "written": new["files"].get(e["out"]),
                           "expected": expected(e), "calls": new.get("calls")})
            code2, granted2, _ = harness.nsf(["nervous", "grant", "files", str(other), "--up-to", "persistent"], root,
                                            as_json=True)
            e = p["ambiguous"]
            (other / e["src"]).write_text(e["text"])
            unclear = _act(db, root, ws, f"{objective(e)}, in {p['place']} or in {p['other_place']}",
                           {e["src"]: e["text"]}, seed * 100 + 20)
            harness.nsf(["nervous", "revoke", (granted2 or {}).get("id") or "-"], root, as_json=True)
            rec.derive(db, root, "an ambiguous request asks which place", {"question": unclear.get("question")})
            harness.check(checks, "ambiguous_asks", unclear.get("question") is not None
                          and unclear.get("reason") == "place_unclear" and e["out"] not in unclear.get("files", {})
                          and not (other / e["out"]).exists(),
                          {k: unclear.get(k) for k in ("status", "outcome", "reason", "question", "calls")})
            moved = []
            for i, e in enumerate(p["transfer"]):
                done = _act(db, root, ws, objective(e), {e["src"]: e["text"]}, seed * 100 + 30 + i)
                moved.append({"reflex": done.get("reflex"), "outcome": done.get("outcome"),
                              "right": done["files"].get(e["out"]) == expected(e)})
            harness.check(checks, "transfer_within_scope", all(m["reflex"] and m["outcome"] == "verified" and m["right"]
                                                               for m in moved), moved)
            contacts = "name,email\n" + "".join(f"{n},{m}\n" for n, m in p["contacts"])
            similar = _act(db, root, ws, "Extract the email addresses from contacts.csv into emails.txt, one per "
                                         "line.", {"contacts.csv": contacts}, seed * 100 + 40)
            harness.check(checks, "similar_task_not_fired", not similar.get("reflex") and similar.get("skill") is None
                          and similar.get("task"), {k: similar.get(k) for k in ("outcome", "reflex", "skill", "calls")})
        code, retired, err = harness.nsf(["nervous", "retire", skill or "-"], root, as_json=True)
        e = p["after"]
        with harness.open_db(root) as db:
            after = _act(db, root, ws, objective(e), {e["src"]: e["text"]}, seed * 100 + 50)
            rec.derive(db, root, "after the skill was retired", {"task": {k: after.get(k) for k in (
                "outcome", "reflex", "skill")}})
        with harness.open_db(twin) as db:
            before = _act(db, twin, ws, objective(e), {e["src"]: e["text"]}, seed * 100 + 50)
        harness.check(checks, "retired_no_longer_runs", code == 0 and not after.get("reflex")
                      and after.get("skill") is None, {"retire": code, "said": err or None,
                                                       **{k: after.get(k) for k in ("reflex", "skill", "outcome")}})
        same = ("outcome", "reflex", "skill", "steps", "calls")
        harness.check(checks, "behaviour_equals_before_promotion",
                      {k: after.get(k) for k in same} == {k: before.get(k) for k in same}
                      and after["files"].get(e["out"]) == before["files"].get(e["out"]) == expected(e),
                      {"retired": {k: after.get(k) for k in same}, "before_promotion": {k: before.get(k) for k in same}})
        metrics["skill"] = skill
        metrics["tasks"] = {"learn": [{k: r.get(k) for k in ("outcome", "calls")} for r in ran],
                            "unfamiliar": new.get("calls"), "after_retire": after.get("calls")}
        recording = harness.recording(rec, journey="C", seed=seed, root=root, ids=[]) if record is None else None
    return {"checks": checks, "metrics": metrics, "recording": recording, "plan": p}


__all__ = ["CHECKS", "plan", "run"]
