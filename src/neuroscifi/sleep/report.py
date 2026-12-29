"""The wake report of a sleep cycle (spec sections 7 and 11), the candidate policies' recorded verdicts, and the read
functions of the CLI (`nsf sleep report`) and the console.

The report is written by the closing step `close.report` into sleep_cycles.report under the key "wake" (the other
keys of that column are the lifecycle's: seen, closing, opened_by, cancelled_by, ...). It holds counts, ids and fixed
words only (refs.checked strict): no text of the owner's, of a page or of a model. Its shape (WAKE):

  {"version": 1, "cycle": "slc_...", "trigger": "schedule|manual", "close_reason": a close reason,
   "phases": {phase: {"done": n, "skipped": n, "failed": n, "waiting": n}},
   "lines": [LINE, ...]}

and a LINE, the one shape every line of every phase has:

  {"phase": a phase word, "line": a line word (refs.LINES), "n": a number, "refs": [whole references or agenda ids],
   optional "word": a fixed word (why it was skipped, a status, a verdict, a mode), optional "counts": {word: number}}

Lines come from the step results of the cycle, in plan order (each step's result carries its own "lines"), then the
lines the report itself reads at closing: the agenda's outcomes (line "outcome", word = status, refs = the items), the
linked tasks by state (line "tasks", word = state, refs = the tasks) and, per finished task, the counts by source
class its sources were stored with (line "sources", counts {page|pdf|api|feed|text|json: n}, or word not_recorded).
A neutral improvement outcome is the normal line {"phase": "improve", "line": "no_candidate_supported", "n": 0}.

A cancelled cycle runs no closing step (spec 5), so it has no "wake" report: of() and last() say so with
"wake": None.

Read functions:
  of(db, cycle_id) -> CYCLE or None
  last(db) -> CYCLE or None          the newest cycle that closed (completed or cancelled)
  where CYCLE = {"cycle", "state", "trigger", "opened_at", "closed_at", "close_reason", "spent": {...},
                 "wake": WAKE or None, and "learning" (learning/cycle.py summary(): gaps opened, experiments run,
                 candidates that passed their own practice test or did not, the budget spent, the next question,
                 in plain fixed words) only for a cycle that ran phase E's learn.N steps,
                 "groups": groups()}
  policies() -> {"version", "evidence", "policies": [{"policy", "category", "verdict"}], "model_weights": [],
                 "supported": [policy words]}
  groups(db, view) -> [{"group": a word of GROUPS, "lines": [a LINE, or {"said": one plain sentence}]}]

The report as it is read is grouped under plain headings (spec v1 L4), in this order, a group with nothing in
it left out: `reviewed` (what was reviewed), `changed` (what changed: CHANGED lines), `away` (what the learning
process did in Rest and Sleep since the report before, read from the record when the report is read), `approval` (what needs your
approval, read from the record when the report is read: changes that passed their own practice test, self-adjustment
proposals their experiment supported, skills that passed their trials, and the questions the cycle asked you that are
still open) and `uncertain` (what is still uncertain: UNCERTAIN lines, the learning section's next question and its
practice sentences, changes found in practice not tested yet, self-adjustment proposals still being tried). A CHANGED
or UNCERTAIN line with nothing in it (n 0, no reference, no count) stays under `reviewed`: every line is somewhere.
"""

from __future__ import annotations

import json
from importlib import resources

from . import refs

VERSION = 1
MAX_REFS = 20  # references per line
GROUPS = ("reviewed", "changed", "away", "approval", "uncertain")
CHANGED = ("swept", "submitted", "rechecked", "harvested", "follow_ups", "snapshot")
UNCERTAIN = ("missing", "contradictions", "knowledge_disputed", "predictions", "sentinel")
# what waits for the owner (group `approval`) and what is not settled yet (group `uncertain`), counted in the record
# when the report is read (_waiting): the group, the sentence for one and the sentence for more
WAITING = {
    "eligible": ("approval", "{n} change passed its own practice test and waits for your decision (nsf learning status).",
                 "{n} changes passed their own practice test and wait for your decision (nsf learning status)."),
    "supported": ("approval", "{n} self-adjustment proposal was supported by its experiment and waits for your approval "
                  "(nsf mcs proposals).", "{n} self-adjustment proposals were supported by their experiments and wait "
                  "for your approval (nsf mcs proposals)."),
    "skills": ("approval", "{n} skill passed its trials and waits for you (nsf nervous skills).",
               "{n} skills passed their trials and wait for you (nsf nervous skills)."),
    "asked": ("approval", "{n} question the cycle asked you is still open.",
              "{n} questions the cycle asked you are still open."),
    "untested": ("uncertain", "{n} change found in practice is not tested yet.",
                 "{n} changes found in practice are not tested yet."),
    "trying": ("uncertain", "{n} self-adjustment proposal is still being tried.",
               "{n} self-adjustment proposals are still being tried."),
}
MAX_TASK_LINES = 24  # per-task source lines in one report
POLICY_FILE = ("data", "policy_verdicts.json")


def line(phase, name, n=0, found=(), *, word=None, counts=None) -> dict:
    """One report line (the module docstring's LINE). A count under a key outside refs.COUNT_KEYS is added to
    `other`, so every count key has plain words (cli.COUNT_WORDS)."""
    out = {
        "phase": phase,
        "line": name,
        "n": n,
        "refs": [r for r in found if refs.is_ref(r)][:MAX_REFS],
    }
    if word is not None:
        out["word"] = word
    if counts is not None:
        out["counts"] = {}
        for key, value in counts.items():
            key = key if key in refs.COUNT_KEYS else "other"
            out["counts"][key] = out["counts"].get(key, 0) + value
    return out


def policies() -> dict:
    """The candidate policies and their last harness verdicts, from the file shipped in the package
    (sleep/data/policy_verdicts.json, regenerated from committed harness evidence by a later package; today every
    verdict is not_run). A file that cannot be read, or holds a word outside refs' vocabulary, reads as no policy
    with evidence "unreadable": phase E then reports the neutral line."""
    try:
        text = (
            resources.files("neuroscifi.sleep")
            .joinpath(*POLICY_FILE)
            .read_text(encoding="utf-8")
        )
        raw = json.loads(text)
        listed = [
            {"policy": p["policy"], "category": p["category"], "verdict": p["verdict"]}
            for p in raw["policies"]
        ]
        if (
            any(
                p["verdict"] not in refs.VERDICTS
                or not refs.allowed(p["policy"])
                or not refs.allowed(p["category"])
                for p in listed
            )
            or raw.get("model_weights") != []
        ):
            raise ValueError("bad_policy")
        evidence = raw.get("evidence", "none")
        if not refs.allowed(evidence):
            raise ValueError("bad_policy")
    except (OSError, ValueError, KeyError, TypeError):
        return {
            "version": VERSION,
            "evidence": "unreadable",
            "policies": [],
            "model_weights": [],
            "supported": [],
        }
    return {
        "version": raw.get("version", VERSION),
        "evidence": evidence,
        "policies": listed,
        "model_weights": [],
        "supported": [p["policy"] for p in listed if p["verdict"] == "supported"],
    }


# ---- building (the closing step) ------------------------------------------------------------------------------------


def _order(db) -> dict:
    from . import cycle

    steps = cycle.plan(db) + list(cycle.CLOSING)
    return {(s.phase, s.step): n for n, s in enumerate(steps)}


def build(db, cycle_row) -> dict:
    """The wake report of `cycle_row` (cycle.get's dict) from its step rows, its agenda items and its linked tasks."""
    from . import cycle

    cycle_id = cycle_row["id"]
    order = _order(db)
    rows = db.execute(
        "SELECT phase, step, state, reason, result FROM sleep_steps WHERE cycle_id=?",
        (cycle_id,),
    ).fetchall()
    rows.sort(key=lambda r: (order.get((r[0], r[1]), len(order)), r[0], r[1]))
    phases, lines = {}, []
    for phase, _step, state, reason, result in rows:
        tally = phases.setdefault(
            phase, {"done": 0, "skipped": 0, "failed": 0, "waiting": 0}
        )
        value = json.loads(result or "{}")
        if state == "done" and "skipped" in value:
            tally["skipped"] += 1
        elif state == "done":
            tally["done"] += 1
        elif state == "failed":
            tally["failed"] += 1
        elif reason == "waiting":
            tally["waiting"] += 1
        for entry in value.get("lines", []):
            if isinstance(entry, dict) and not (
                _empty(entry) and entry in lines
            ):  # one line per repeated skip
                lines.append(entry)
    reason = cycle_row["report"].get("closing") or "work_done"
    for phase in dict.fromkeys(
        s.phase for s in cycle.plan(db)
    ):  # a working phase with no step row did not run
        if phase not in phases:  # (S1C_REVIEW L3): said, with why the cycle closed
            lines.append(line(phase, "not_run", 0, word=refs.word(reason)))
    lines += _outcomes(db, cycle_id)
    return {
        "version": VERSION,
        "cycle": cycle_id,
        "trigger": cycle_row["trigger"],
        "close_reason": reason,
        "phases": phases,
        "lines": lines,
    }


def _empty(entry) -> bool:
    return entry.get("n") == 0 and not entry.get("refs") and not entry.get("counts")


def _outcomes(db, cycle_id) -> list[dict]:
    """The agenda's outcomes, the linked tasks by state and the source classes of each finished task."""
    out = []
    items = db.execute(
        "SELECT id, status FROM sleep_agenda WHERE last_cycle=? ORDER BY created_at, id",
        (cycle_id,),
    ).fetchall()
    by_status = {}
    for item, status in items:
        by_status.setdefault(status, []).append(item)
    for status in sorted(by_status):
        out.append(
            line(
                "discover",
                "outcome",
                len(by_status[status]),
                by_status[status],
                word=status,
            )
        )
    tasks = db.execute(
        "SELECT t.id, t.status FROM sleep_agenda a JOIN web_tasks t ON t.id=a.task_id WHERE "
        "a.last_cycle=? ORDER BY a.created_at, a.id",
        (cycle_id,),
    ).fetchall()
    by_state = {}
    for task, status in tasks:
        by_state.setdefault(refs.word(status), []).append(refs.ref("task", task))
    for status in sorted(by_state):
        out.append(
            line(
                "discover",
                "tasks",
                len(by_state[status]),
                by_state[status],
                word=status,
            )
        )
    finished = [t for t, s in tasks if s in ("completed", "partial", "failed")][
        :MAX_TASK_LINES
    ]
    for task in finished:
        classes = {}
        for kind, n in db.execute(
            "SELECT kind, count(*) FROM web_sources WHERE task_id=? GROUP BY kind ORDER BY kind",
            (task,),
        ):
            classes[refs.word(kind)] = classes.get(refs.word(kind), 0) + n
        found = [refs.ref("task", task)]
        out.append(
            line("discover", "sources", sum(classes.values()), found, counts=classes)
            if classes
            else line("discover", "sources", 0, found, word="not_recorded")
        )
    return out


def write(db, cycle_id, holder, wake) -> bool:
    """Store `wake` as the cycle's report["wake"], INSIDE the caller's write transaction (the closing step's): the
    report is re-read in it and merged (no copy read earlier is written back), its references are checked as held
    in the same transaction, and the write is fenced on the holder. False when the holder no longer holds it."""
    from . import cycle

    row = db.execute(
        "SELECT report FROM sleep_cycles WHERE id=? AND holder=?", (cycle_id, holder)
    ).fetchone()
    if row is None:
        return False
    merged = json.loads(row[0]) | {"wake": refs.held(db, wake)}
    return bool(
        db.execute(
            "UPDATE sleep_cycles SET report=? WHERE id=? AND holder=?",
            (cycle._dumps(merged), cycle_id, holder),
        ).rowcount
    )


# ---- reading ----------------------------------------------------------------------------------------------------------


def _view(db, row) -> dict:
    out = {
        "cycle": row["id"],
        "state": row["state"],
        "trigger": row["trigger"],
        "opened_at": row["opened_at"],
        "closed_at": row["closed_at"],
        "close_reason": row["close_reason"] or None,
        "spent": row["spent"],
        "wake": row["report"].get("wake"),
    }
    if db.execute(  # the "Learning" section: only for a cycle that ran phase E's learn.N (learning at propose)
        "SELECT 1 FROM sleep_steps WHERE cycle_id=? AND phase='improve' AND step LIKE 'learn.%' LIMIT 1",
        (row["id"],),
    ).fetchone():
        from ..learning import cycle as learning

        out["learning"] = learning.summary(db, row["id"])
    out["groups"] = groups(db, out)
    return out


def groups(db, view) -> list[dict]:
    """The report `view` (_view's dict) under the four headings (module doc): its wake lines by their line word, the
    learning section's sentences by its own groups, and what waits for the owner and what is not settled, counted
    now."""
    out = {g: [] for g in GROUPS}
    for entry in (view.get("wake") or {}).get("lines", []):
        name = entry.get("line")
        group = "changed" if name in CHANGED else "uncertain" if name in UNCERTAIN else "reviewed"
        out["reviewed" if _empty(entry) else group].append(entry)
    learning = view.get("learning") or {}
    for group, said in (learning.get("groups") or {"reviewed": learning.get("lines", [])}).items():
        out[group] += [{"said": text} for text in said]
    out["away"] = [{"said": text} for text in _away(db, view)]
    for word, n in _waiting(db, view["opened_at"], view["closed_at"]).items():
        group, one, more = WAITING[word]
        if n:
            out[group].append({"said": (one if n == 1 else more).format(n=n)})
    return [{"group": g, "lines": out[g]} for g in GROUPS if out[g]]


def _away(db, view) -> list[str]:
    """What the learning process (Rest and Sleep) did since the report before this one; [] when there is nothing to say,
    and for a cycle that is still open."""
    from ..growth import view as growth

    if view["closed_at"] is None:
        return []
    (before,) = db.execute("SELECT max(closed_at) FROM sleep_cycles WHERE closed_at<=? AND id!=?",
                           (view["opened_at"], view["cycle"])).fetchone()
    return growth.said(growth.since(db, before or 0.0, view["closed_at"]))


def _waiting(db, opened_at, closed_at) -> dict:
    """WAITING's counts in the record now; `asked`: the skill questions the cycle opened (nervous/consolidate.py asks
    one per skill made eligible, scope web:action:<skill id>) that are still open."""
    row = db.execute(
        "SELECT (SELECT count(*) FROM learning_candidates WHERE state='eligible'), "
        "(SELECT count(*) FROM mcs_proposals WHERE state='supported'), "
        "(SELECT count(*) FROM nervous_skills WHERE state='eligible'), "
        "(SELECT count(*) FROM pending WHERE resolved_at IS NULL AND substr(scope, 1, 14) = 'web:action:nk_' AND "
        "created_at >= ? AND (? IS NULL OR created_at <= ?)), "
        "(SELECT count(*) FROM learning_candidates WHERE state='proposed'), "
        "(SELECT count(*) FROM mcs_proposals WHERE state='experimenting')",
        (opened_at, closed_at, closed_at),
    ).fetchone()
    return dict(zip(("eligible", "supported", "skills", "asked", "untested", "trying"), row))


def of(db, cycle_id) -> dict | None:
    """The report of one cycle (any state), or None when there is no such cycle."""
    from . import cycle

    row = cycle.get(db, cycle_id)
    return None if row is None else _view(db, row)


def last(db) -> dict | None:
    """The report of the newest cycle that closed (completed or cancelled; missed windows are not cycles that ran)."""
    from . import cycle

    found = db.execute(
        "SELECT id FROM sleep_cycles WHERE state IN ('completed','cancelled') ORDER BY closed_at DESC, "
        "opened_at DESC LIMIT 1"
    ).fetchone()
    return None if found is None else _view(db, cycle.get(db, found[0]))
