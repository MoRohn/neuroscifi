"""The website's recorded replays (lane j2; brief section 9, parts 3 and 4): what the product's own code records while
one throwaway individual goes through two short journeys, with deterministic stand-ins and no model server.

  journey-a.json   a project's held facts, then a set of dated updates that carries one correction, then the owner's
                   correction: each state the "What changed?" answer (webcortex/whatchanged.py build, the structure
                   the console draws through the revision form), the items held (knowledge rows), the updates as triage
                   classed them, and what changed and what remained from the state before
  permission.json  a permitted folder and one action asked in the console: once with the permission, once with it
                   withdrawn while the action runs (`nsf nervous revoke GRANT`); each state the console's task JSON
                   (GET /api/web/tasks/{id}, the structure the console draws through the outcome form) and the folder's
                   files before and after

The stand-ins: the update set is planted (tests/webcortex/test_update_triage.py's generator, seed 0, written out
here with its own counter); the answer model of the action is the scripted gateway of the nervous tests
(nervous_loopkit.Scripted), whose plan names the rename and whose one step moves the file; the clock is fixed.
Everything else is the product: consolidation, triage, the What changed? builder, knowledge, the grant command, the
console's submit and task routes, the scheduler's claim, the action loop, its file level and its independent
read-back.

Sanitized: the scratch folder is written as "~/Lists", random ids are numbered in order of appearance, and the
host the worker ran on (`executed_on`) is left out. Nothing else is changed.

Run as a script: `--write` records them again into docs/release/evidence/site/replays/, `--check` fails when the
recordings differ from what the code records now (tests/test_site_replays.py runs the same comparison)."""
from __future__ import annotations

import contextlib
import io
import json
from pathlib import Path
import random
import re
import sys
import tempfile

HERE = Path(__file__).resolve().parent
for sub in ("webcortex", "nervous"):
    if str(HERE / sub) not in sys.path:
        sys.path.insert(0, str(HERE / sub))

REPLAYS = HERE.parent / "docs" / "release" / "evidence" / "site" / "replays"
LABEL = "Recorded replay (simulated: stand-in model)"
DAY = 86400.0
PROJECT = "willow"
PICNIC_DATE = "The Willow Park picnic is on 14 March 2027."
START_TIME = "The Willow Park picnic starts at 11 am."
OTHER = "The Lakeside picnic is on 2 May 2027."
CORRECTION = "The Willow Park picnic is on 21 March 2027."
QUESTION = "When is the Willow Park picnic?"
OWNER_FILES = {"guests.txt": "Sam and Jesse\n", "recipes.txt": "Lemonade and pasta salad\n"}
REQUEST = "Rename shopping.txt to picnic.txt in my Lists folder"
PLAN = {"intentions": [{"verb": "organize", "object": "shopping.txt", "expect": [],
                        "parameters": {"path": "shopping.txt", "to": "picnic.txt"}}],
        "goal": [{"p": "file_exists", "path": "picnic.txt"}, {"p": "file_absent", "path": "shopping.txt"}]}


def _source(db, task_id, host, sentence, at, n, event_at=None):
    """One dated update read by a monitor task: its source row and its one claim (as the research worker stores them)."""
    from neuroscifi.webcortex import claims, state, text
    url = f"https://{host}/item/{n}"
    sid = db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,published_at,retrieved_at,"
                     "retrieval_mode,content_sha256,created_at) VALUES(?,?,?,?,'page',?,?,'live',?,?)",
                     (task_id, url, url, host, at, at + 60, f"{n:064x}", at)).lastrowid
    db.execute("INSERT INTO web_claims(id,task_id,source_id,text,key,kind,polarity,claim_values,source_url,domain,"
               "retrieved_at,event_at,sentence_index,created_at) VALUES(?,?,?,?,?,'statement',?,?,?,?,?,?,0,?)",
               (f"{n:024x}", task_id, sid, sentence, claims.claim_key(sentence), claims.polarity(sentence),
                state.dumps(text.values(sentence)), url, host, at + 60, event_at, at))
    return sid


def _updates(db, t0, seed=0):
    """The planted update set of tests/webcortex/test_update_triage.py (seed 0): the correction first, its syndicated
    copies, then a confirmation of the start time, a near-match for the Lakeside picnic, a source about an older period, a new
    item and unrelated news, in a seeded order."""
    from neuroscifi.instance import store
    from neuroscifi.webcortex import orchestrator, scheduler
    rnd = random.Random(seed)
    topic = "Willow Park picnic news"       # a project's subject: only a monitor the owner added may follow it
    monitor = scheduler.monitor_add(db, topic, t0 - 1500, interval=DAY, authorized_by="owner")["id"]
    task = orchestrator.submit(db, topic, t0 - 1500, origin=f"monitor:{monitor}")["id"]
    hosts = iter(rnd.sample([f"{w}{i}.example" for w in ("wire", "daily", "post", "news", "blog") for i in range(9)], 40))
    plan = [CORRECTION, rnd.choice(["The Willow Park picnic begins at 11 am.", START_TIME]),
            (OTHER.replace("2 May", rnd.choice(["9 May", "16 May"])), None),
            ("The Willow Park picnic is on 30 March 2026.", t0 - 400 * DAY),
            rnd.choice(["The Willow Park picnic has a new meeting point.",
                        "The Willow Park picnic now has a welcome table."])]
    plan = [p if isinstance(p, tuple) else (p, None) for p in plan]
    plan += [(s, None) for s in rnd.sample(
        ["The city marathon starts at 9 am on Sunday.", "A new bakery opened near the central station.",
         "Local rainfall was above average in November.", "The museum extends its opening hours in winter.",
         "Two ferries were added to the harbour timetable.", "The library lends board games from next month."],
        rnd.randint(2, 6))]
    copies = rnd.randint(1, 3)
    order = list(range(1, len(plan)))
    rnd.shuffle(order)
    n, at = 0, t0 - 1400
    with store.write(db):
        n += 1
        _source(db, task, next(hosts), plan[0][0], at, n)
        for c in range(copies):
            n += 1
            _source(db, task, next(hosts), plan[0][0], at + 100 + c, n)
        for i in order:
            n += 1
            _source(db, task, next(hosts), plan[i][0], at + 1000 + i, n, plan[i][1])
    return task


def _held(db):
    """The knowledge items held, as the store keeps them (every project)."""
    return [{"id": r[0], "statement": r[1], "version": r[2], "status": r[3], "project": r[4]} for r in db.execute(
        "SELECT k.id, k.statement, k.version, k.status, (SELECT p.project FROM web_projects p WHERE p.kind='knowledge' "
        "AND p.ref=CAST(k.id AS TEXT)) FROM web_knowledge k ORDER BY k.id")]


def _classed(db, subject):
    """The updates since the task, as triage classed them: class, the claim's sentence, its address."""
    from neuroscifi.webcortex import triage
    out = []
    for r in triage.rows(db, subject):
        url, sentence = db.execute("SELECT source_url, text FROM web_claims WHERE source_id=? ORDER BY sentence_index "
                                   "LIMIT 1", (r["source_id"],)).fetchone()
        out.append({"source_id": r["source_id"], "class": r["class"], "knowledge_id": r["knowledge_id"],
                    "repeat_of": r["repeat_of"], "url": url, "statement": sentence})
    return out


def _diff(before, after):
    """By item id: what changed (an item new, or its status or version different) and what remained the same."""
    old = {i["id"]: i for i in before}
    changed = [i["id"] for i in after if old.get(i["id"]) != i]
    return {"changed": changed, "remained": [i["id"] for i in after if i["id"] not in changed]}


def journey_a(folder: Path) -> dict:
    from neuroscifi.instance import store
    from neuroscifi.webcortex import knowledge, premises, state, whatchanged
    from test_consolidate import T0
    from test_orchestrator import open_individual
    from test_projects_resume import produced
    opened = open_individual(folder)
    db, _path = next(opened)
    try:
        picnic_date, subject = produced(db, PICNIC_DATE, PROJECT, T0 - 3000, 1)
        start_time, _ = produced(db, START_TIME, PROJECT, T0 - 2900, 2)
        produced(db, OTHER, "lakeside", T0 - 2800, 3)
        with store.write(db):
            db.execute("UPDATE web_knowledge SET event_at=? WHERE id=?", (T0 - 12 * DAY, picnic_date))
            db.execute("UPDATE web_tasks SET objective=?, finished_at=? WHERE id=?", (QUESTION, T0 - 2000, subject))
            premises.record_task(db, subject, {"memory": {"knowledge_ids": [picnic_date, start_time]}})
        states = []

        def keep(key, what, wc, updates):
            held = _held(db)
            states.append({"id": key, "what": what, "what_changed": wc, "held": held, "updates": updates,
                           **_diff(states[-1]["held"] if states else held, held)})
        keep("left", "You saved the picnic date and start time.",
             None, [])
        _updates(db, T0)
        keep("arrives", "The organizers have moved the picnic back a week. You can review the new date.",
             whatchanged.build(db, subject, T0), [])
        states[-1]["updates"] = _classed(db, subject)
        knowledge.assert_fact(db, CORRECTION, T0 + 5, project=PROJECT)
        keep("accepted", "You accept March 21. The start time and the Lakeside picnic stay the same.",
             whatchanged.build(db, subject, T0 + 6), _classed(db, subject))
        return {"label": LABEL, "question": state.task(db, subject)["objective"], "project": PROJECT,
                "task_id": subject, "states": states}
    finally:
        opened.close()


def _files(folder: Path):
    return sorted(p.name for p in folder.iterdir())


def permission(folder: Path) -> dict:
    import pytest
    from nervous_loopkit import Scripted, act, call, handle
    import test_end_to_end as e2e
    from neuroscifi.nervous import loop, policy
    states = []
    for key, withdraw in (("permitted", False), ("withdrawn", True)):
        place = folder / key
        place.mkdir()
        with pytest.MonkeyPatch.context() as mp, contextlib.redirect_stdout(io.StringIO()):
            # This recording uses the same plan/act Scripted model as tests/nervous.
            # Direct script execution does not load those tests' conftest fixture.
            mp.setattr(loop, "DEFAULT_POLICY", policy.ORIGINAL)
            p = e2e.Product(place, mp)
            try:
                p.ws = p.ws.rename(place / "Lists")         # the folder the request names is the one that is granted
                (p.ws / "notes.txt").rename(p.ws / "shopping.txt")
                for name, body in OWNER_FILES.items():      # the owner's other work in the same folder
                    (p.ws / name).write_text(body)
                gid = p.grant_workspace()
                before = _files(p.ws)
                task = p.submit(REQUEST)

                def step(messages):
                    if withdraw:
                        assert p.nsf("revoke", gid) == 0          # the owner withdraws the permission mid-task
                    return [act(0, "move", handle(messages, "shopping.txt"))]
                p.work(Scripted(PLAN, [step, [call("finish", summary="renamed")]]))
                shown = p.console_task(task["id"])
                after = _files(p.ws)
            finally:
                p.db.close()
        shown.pop("executed_on", None)
        states.append({"id": key, "place": str(p.ws), "files_before": before, "files_after": after, "task": shown,
                       "what": ("You let Neuro rename your shopping list so it’s easier to find."
                                if not withdraw else
                                "This time you change your mind and turn off access to Lists.")})
    return {"label": LABEL, "objective": REQUEST, "states": states}


UUID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b")
TOKEN = re.compile(r"\b(n[eg])_([0-9a-f]{32})\b")


def sanitized(record: dict, scratch: Path) -> dict:
    """The record with the scratch folder written as ~/Lists, random ids numbered in order of appearance."""
    text = json.dumps(record, sort_keys=True, ensure_ascii=False)
    for place in sorted({s.get("place", "") for s in record.get("states", [])} - {""}, key=len, reverse=True):
        text = text.replace(place, "~/Lists")
    text = text.replace(str(scratch), "~")
    seen: dict[str, str] = {}
    counts: dict[str, int] = {}

    def number(original, kind, shape):
        if original not in seen:
            counts[kind] = counts.get(kind, 0) + 1
            seen[original] = shape(counts[kind])
        return seen[original]
    text = UUID.sub(lambda m: number(m.group(0), "uuid", lambda n: f"00000000-0000-4000-8000-{n:012d}"), text)
    text = TOKEN.sub(lambda m: number(m.group(0), m.group(1), lambda n: f"{m.group(1)}_{n:032x}"), text)
    return json.loads(text)


def record_all() -> dict[str, dict]:
    with tempfile.TemporaryDirectory(prefix="nsf-site-") as scratch:
        root = Path(scratch)
        (root / "a").mkdir()
        (root / "b").mkdir()
        return {"journey-a": sanitized(journey_a(root / "a"), root),
                "permission": sanitized(permission(root / "b"), root)}


def dumped(record: dict) -> str:
    return json.dumps(record, indent=1, sort_keys=True, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    if argv not in (["--write"], ["--check"]):
        print("usage: site_replays.py --write | --check", file=sys.stderr)
        return 2
    records = record_all()
    if argv == ["--write"]:
        REPLAYS.mkdir(parents=True, exist_ok=True)
        for name, record in records.items():
            (REPLAYS / f"{name}.json").write_text(dumped(record), encoding="utf-8")
        return 0
    differ = [name for name, record in records.items()
              if not (REPLAYS / f"{name}.json").is_file()
              or (REPLAYS / f"{name}.json").read_text(encoding="utf-8") != dumped(record)]
    print("differ: " + ", ".join(differ) if differ else "the recordings are what the code records now")
    return 1 if differ else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
