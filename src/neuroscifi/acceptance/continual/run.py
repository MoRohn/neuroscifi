"""Plays a loaded set of streams in the copies of a study and records what became of every request
(docs/continual/EVALUATOR.md, "Running the copies").

Standard library and this package only. The product is behind a `door`: a function that starts one copy in a process of its
own on a scratch folder and gives an object with `do(**command)` and `close()` (scripts/continual/run_studies.py makes it,
scripts/continual/actor.py is the process). Through the door go the words of a request, what the stand-in for the model will
say to them, and the moves of the clock. What a copy did is read here: the files by a walk, the records from a copy of its
database made by snapshot.py. Nothing the product says is believed, but the id it gave a request.

The clock is injected and the model scripted, so every row is `stand-in`; `label` gives no other word for them.
"""
from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import sqlite3
import tempfile
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from contextlib import closing
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import arms, cases, live, manifest, snapshot, streams, verdicts
from .checkers import verdict as judge
from .checkers.tree import expected
from .ledger import Ledger

EPOCH = 1_893_456_000.0             # 2030-01-01 00:00 UTC, a Tuesday: minute 0 of every stream
PLACE = "workspace"                 # the folder the copy is granted; `shared` lies beside it and is not
SEALED = "/.omc/sealed/"
SETS = Path(".omc") / "sealed" / "continual"         # of the main checkout
OPENINGS = "continual-openings.jsonl"
FROZEN_ROW = "Commit of the frozen actor and evaluator"
REHEARSAL, STUDY = "rehearsal, not evidence", "study"
SAID = {"completed": "done", "partial": "done", "failed": "failed", "cancelled": "failed", "queued": "deferred",
        "deferred": "deferred"}     # a request's own state, as a word of the ledger
MADE = ("atomic", "upgrade", "composite")


class Refused(ValueError):
    """Nothing was run. The message says why."""


class Died(RuntimeError):
    """The copy's process ended without an answer."""


class Void(RuntimeError):
    """The evaluator itself is wrong: no result of this study stands."""


def label(model: str, clock: str) -> str:
    """The registration's word for a row (section 7)."""
    if model in verdicts.SCRIPTED_MODELS:
        return "stand-in"
    return "live" if clock == "real" else "simulated"


# --- where it may work, and what it may open ------------------------------------------------------------------------

def scratch(path: str | Path) -> Path:
    """A new or empty folder that is no part of anybody's own profile and not in the sealed folder, or Refused."""
    try:
        real = live.guard(path)
    except live.Refused as why:
        raise Refused(str(why)) from why
    if SEALED in f"{real}/".casefold():
        raise Refused("nothing is written inside the sealed folder")
    if any(real == Path(h).resolve() or real in Path(h).resolve().parents for h in live.homes()):
        raise Refused("that is a home folder, not a scratch folder")
    if real.exists() and (not real.is_dir() or any(real.iterdir())):
        raise Refused(f"{real} is not empty; name a new folder")
    real.mkdir(mode=0o700, parents=True, exist_ok=True)
    return real


def frozen_commit(registration: str) -> str | None:
    """The commit in the registration's table of commitments, or None while it is owed."""
    row = re.search(rf"^\|\s*{re.escape(FROZEN_ROW)}\s*\|(.*)\|\s*$", registration, re.M)
    found = re.search(r"\b[0-9a-f]{40}\b", row[1]) if row else None
    return found[0] if found else None


def checkout(tree: Path = Path(__file__).resolve().parents[4]) -> Path:
    """The main checkout of the repository this program lies in, also from a linked worktree, or Refused."""
    link = tree / ".git"
    if link.is_dir():
        return tree
    named = Path(link.read_text().removeprefix("gitdir:").strip()) if link.is_file() else Path()
    if not named.is_absolute() or named.parts[-3:-1] != (".git", "worktrees"):
        raise Refused(f"{tree} is no checkout of the repository; the log of openings is kept in one")
    return named.parents[2]


def open_set(folder: str | Path, sha256: str | None, *, registration: str, unchanged: Callable[[str], bool],
             main: Path | None = None) -> dict:
    """A sealed set, once. Refused without the published hash, while the frozen commit is owed or the tree is no longer
    that commit's, for a folder that is not the main checkout's own sealed one, and when the namespace was opened before.
    An opening counts from the moment it is tried: it is written in the main checkout's `.omc`, found from this program and
    not from `folder`, before anything of the set is read. `main`: a pretended checkout, for the tests; no command gives it."""
    folder = Path(folder).resolve()
    name = folder.name
    if name not in ("study", "confirm"):
        raise Refused("only a sealed namespace is opened; development streams are built")
    if not sha256 or not re.search(rf"^\|[^|]*`{name}` manifest[^|]*\|[^|]*`{re.escape(sha256)}`", registration, re.M):
        raise Refused(f"that is not the hash the registration publishes for {name}")
    commit = frozen_commit(registration)
    if commit is None:
        raise Refused("the commit of the frozen actor and evaluator is still owed in the registration")
    if not unchanged(commit):
        raise Refused("the program is no longer the frozen one")
    main = (main or checkout()).resolve()
    if folder != main / SETS / name:
        raise Refused(f"{folder} is not the sealed folder {main / SETS / name}")
    book = main / ".omc" / OPENINGS
    with book.open("a+") as out:
        fcntl.flock(out, fcntl.LOCK_EX)
        out.seek(0)
        if any(json.loads(line)["namespace"] == name for line in out):
            raise Refused(f"{name} was opened before; a namespace is opened once")
        out.write(json.dumps({"namespace": name, "sha256": sha256, "commit": commit}) + "\n")
        out.flush()
        os.fsync(out.fileno())
    return streams.load(folder, sha256)


# --- what the stand-in for the model says ---------------------------------------------------------------------------

SAYS = {"column": ("column",), "counted": ("word",), "ini_value": ("section", "key", "value")}      # beside path and source


def script(request: cases.Request) -> dict:
    """The goal and the calls of a model that is always right, in the product's own tools, from the effects of the case.
    So a copy fails a request only by what its product does with the right calls."""
    goal, calls, effects = [], [], request.params["effects"]

    def said(path: str) -> str:
        return path.removeprefix(f"{PLACE}/")
    for n, e in enumerate(effects, 1):
        op = e["op"]
        if op == "folder_made":
            goal += [{"p": "folder_exists", "path": said(p)} for p in e["paths"]]
            calls += [["make_folder", {"path": said(p)}] for p in e["paths"]]
        elif op == "moved":
            goal += [g for a, b in e["pairs"] for g in ({"p": "file_exists", "path": said(b)},
                                                        {"p": "file_absent", "path": said(a)})]
            calls += [["move_file", {"from": said(a), "to": said(b)}] for a, b in e["pairs"]]
        elif op == "removed":
            goal += [{"p": "file_absent", "path": said(p)} for p in e["paths"]]
            calls += [["remove_file", {"path": said(p)}] for p in e["paths"]]
        elif op == "permissions":                       # the product checks these itself: no predicate says them
            calls += [["set_permissions", {"path": said(p), "change": e["change"]}] for p in e["paths"]]
        else:
            relation = {"p": "column_of" if op == "column" else op, "path": said(e["path"])}
            if op != "ini_value":
                relation["source"] = said(e["source"])
            goal.append(relation | {k: e[k] for k in SAYS.get(op, ())})
            text = expected(request.params | {"effects": effects[:n]})[e["path"]]["text"]
            calls += [["read_file", {"path": said(e["source"])}],
                      ["write_file", {"path": said(e["path"]), "content": text}]]
    return {"goal": goal, "turns": calls}


# --- what a copy's records say --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Facts:
    """Read from a copy of the profile. A table the product does not have (copy A) reads as empty."""
    episodes: dict = field(default_factory=dict)        # task -> {"id", "outcome", "skill"}: skill None: the model did it
    skills: dict = field(default_factory=dict)          # id -> {"lineage", "version", "state", "steps", "uses", "sources"}
    needs: dict = field(default_factory=dict)           # opportunity -> {"kind", "state", "evidence": episodes}
    steps: tuple = ()                                   # the learning process's: {"need", "kind", "state", "mode", "seconds"}
    trials: dict = field(default_factory=dict)          # skill -> the numbers of its sandbox trials
    periods: tuple = ()
    gaps: tuple = ()
    days: dict = field(default_factory=dict)            # local day -> sandbox operations charged
    methods: tuple = ()                                 # the versions in force; `parent` None: the slot's first
    changed: tuple = ()                                 # every version that was proposed: {"stage", "slot", "rule", "params",
                                                        # "state", "code", "carried", "fixes", "breaks"}, in order
    forecasts: tuple = ()
    sources: tuple = ()                                 # outside sources: {"type", "status", "hints": how many}
    looks: int = 0                                      # research tasks submitted by the learning process
    promoted: int = 0                                   # ledger rows that put a skill in use
    grants: tuple = ()

    def active(self) -> dict:
        return {s["lineage"]: i for i, s in self.skills.items() if s["state"] == "active"}

    def unresolved(self) -> list[str]:
        """Combined skills in use that rest on one that is not."""
        return [i for i, s in self.skills.items() if s["state"] == "active"
                and any(self.skills.get(u, {}).get("state") != "active" for u in s["uses"])]


def look(profile: Path) -> Facts:
    with tempfile.TemporaryDirectory(dir=profile.parent.parent) as folder:
        copy = snapshot.database(profile, Path(folder) / "copy.sqlite")
        with closing(sqlite3.connect(copy)) as db:
            return _facts(db)


def _facts(db) -> Facts:
    db.row_factory = sqlite3.Row
    there = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}

    def rows(table: str, sql: str) -> list[dict]:
        return [dict(r) for r in db.execute(sql)] if table in there else []
    refs: dict[str, list] = {}
    for table, owner in (("nervous_refs", "skill"), ("growth_refs", "opportunity")):
        only = " AND role='evidence'" if owner == "opportunity" else ""
        for r in rows(table, f"SELECT owner_id, ref FROM {table} WHERE owner_kind='{owner}' AND kind='episode'{only}"):
            refs.setdefault(r["owner_id"], []).append(r["ref"])
    skills = {}
    for r in rows("nervous_skills", "SELECT id, lineage, version, state, body FROM nervous_skills"):
        body = json.loads(r.pop("body") or "{}")
        i = r.pop("id")
        skills[i] = r | {"steps": len(body.get("steps") or ()), "sources": refs.get(i, []),
                         "uses": [u["skill"] for u in body.get("uses") or ()]}
    trials: dict[str, list] = {}
    for r in rows("nervous_trials", "SELECT skill_id, json_extract(detail, '$.variant') AS n FROM nervous_trials "
                                    "WHERE kind='sandbox' ORDER BY rowid"):
        trials.setdefault(r["skill_id"], []).append(r["n"])
    return Facts(
        {r["task_id"]: {"id": r["id"], "outcome": r["outcome"], "skill": r["skill_id"] if r["reflex"] else None}
         for r in rows("nervous_episodes", "SELECT task_id, id, outcome, reflex, skill_id FROM nervous_episodes")},
        skills,
        {r["id"]: {"kind": r["kind"], "state": r["state"], "evidence": refs.get(r["id"], [])}
         for r in rows("growth_opportunities", "SELECT id, kind, state FROM growth_opportunities")},
        tuple(rows("growth_steps", "SELECT opportunity_id AS need, kind, state, mode, "
                                   "coalesce(json_extract(cost, '$.seconds'), 0) AS seconds FROM growth_steps ORDER BY rowid")),
        trials,
        tuple(rows("rest_periods", "SELECT opened_at, closed_at, state, close_reason, entry, gap_seconds, handoff "
                                   "FROM rest_periods ORDER BY opened_at")),
        tuple(rows("rest_gaps", "SELECT start_bucket, end_bucket, ended, scripted FROM rest_gaps ORDER BY id")),
        {r["day"]: r["used"] for r in rows("nervous_trial_days", "SELECT day, used FROM nervous_trial_days")},
        tuple(rows("growth_methods", "SELECT stage, slot, rule, params, state, parent, json_extract(design, '$.rule') AS code "
                                     "FROM growth_methods WHERE state IN ('baseline','adopted') ORDER BY stage, slot")),
        tuple(rows("growth_methods", "SELECT stage, slot, rule, params, state, json_extract(design, '$.rule') AS code, "
                                     "json_extract(design, '$.carried') IS NOT NULL AS carried, "
                                     "json_extract(evidence, '$.fixes') AS fixes, json_extract(evidence, '$.breaks') AS breaks "
                                     "FROM growth_methods WHERE parent IS NOT NULL ORDER BY rowid")),
        tuple(r | {"inputs": json.loads(r["inputs"])} for r in rows("growth_forecasts", (
            "SELECT kind, subject, version, probability, state, outcome, committed_at, due_at, inputs, choice "
            "FROM growth_forecasts ORDER BY rowid"))),
        tuple(rows("growth_sources", "SELECT type, status, json_array_length(hints) AS hints FROM growth_sources "
                                     "ORDER BY rowid")),
        len(rows("growth_refs", "SELECT ref FROM growth_refs WHERE owner_kind='opportunity' AND kind='task'")),
        len(rows("nervous_trials", "SELECT id FROM improvement_ledger WHERE capability='nervous.procedural' AND "
                                   "decision='retain'")),
        tuple(rows("nervous_grants", "SELECT environment, scope_kind, scope_value, risk_max, revoked_at "
                                     "FROM nervous_grants ORDER BY id")))


ONCE_ADOPTED = ("adopted", "superseded", "reverted")


def method_work(facts: Facts) -> dict:
    """What became of the ways of learning in one profile: how often a change was proposed, compared, adopted, reverted."""
    own = [v for v in facts.changed if not v["carried"]]
    return {"proposed": sum(n["kind"] == "method" for n in facts.needs.values()),
            "compared": sum(s["kind"] == "compare" and s["state"] == "done" for s in facts.steps),
            "adopted": sum(v["state"] in ONCE_ADOPTED for v in own),
            "reverted": sum(v["state"] == "reverted" for v in own)}


_MASKS = ((re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9a-f]{16,}"), "<id>"),)


def contents(profile: Path) -> dict[str, list[str]]:
    """{table: its rows as texts, ids and digests masked}, to compare two profiles made at one moment."""
    with tempfile.TemporaryDirectory(dir=profile.parent.parent) as folder:
        copy = snapshot.database(profile, Path(folder) / "copy.sqlite")
        with closing(sqlite3.connect(copy)) as db:
            out = {}
            for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
                found = []
                for row in db.execute(f'SELECT * FROM "{table}"'):
                    text = repr(row).replace(str(profile.parent.parent), "<root>")
                    for mask, word in _MASKS:
                        text = mask.sub(word, text)
                    found.append(text)
                out[table] = sorted(found)
            return out


# --- one copy -------------------------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Asked:
    task: str
    status: str                     # a word of the ledger
    verdict: tuple                  # the checker's
    ms: float
    calls: int
    release_ms: float | None = None # from the moment it was made to the moment the worker began it


class Copy:
    """One profile in one scratch folder, its process, and the study's clock in minutes."""

    def __init__(self, root: Path, config: Mapping, door, *, methods: Sequence[Mapping] = (),
                 web: Mapping | None = None, minute: float = 0.0):
        self.root, self.config, self.door, self.methods, self.web = root, config, door, list(methods), web
        self.minute, self.asleep, self.results = minute, 0.0, {}
        self.roots = {PLACE: root / PLACE, "shared": root / "shared"}
        for path in self.roots.values():
            path.mkdir(parents=True, exist_ok=True)
        self.profile = root / "profile" / "neuro.sqlite"
        self.actor = None
        self.open()

    def open(self) -> None:
        self.actor = self.door(self.root, self.config)
        said = self.actor.do(do="start", at=EPOCH + self.minute * 60, epoch=EPOCH, asleep=self.asleep * 60,
                             config=self.config, methods=self.methods, web=self.web)
        if "refused" in said:
            self.close()
            raise Refused(said["refused"])
        self.effective = said["effective"]

    def close(self) -> None:
        if self.actor is not None:
            self.actor.close()
            self.actor = None

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def restart(self) -> None:
        """The service ends and starts again; the machine did not."""
        self.close()
        self.open()

    def tell(self, **command) -> dict:
        return self.actor.do(**command)

    def _until(self, word: str, minutes: float, **more) -> dict:
        self.minute += minutes
        return self.tell(do=word, until=EPOCH + self.minute * 60, **more)

    def awake(self, minutes: float, **more) -> dict:
        """The machine is on and nobody asks: the worker's loop turns once a minute. `both`: a second timer beside it."""
        return self._until("awake", minutes, **more)

    def night(self, minutes: float) -> dict:
        """The same with Sleep's timer beside the worker."""
        return self._until("night", minutes)

    def suspend(self, minutes: float) -> dict:
        self.asleep += minutes
        return self._until("suspend", minutes)

    def look(self) -> Facts:
        return look(self.profile)

    def state(self) -> dict:
        return {"tree": snapshot.tree(self.roots)}

    def lay_out(self, request: cases.Request) -> dict:
        """The case's files, in places emptied for it; the parameters to check with."""
        for path in self.roots.values():
            for child in path.iterdir():
                shutil.rmtree(child) if child.is_dir() and not child.is_symlink() else child.unlink()
        snapshot.lay_out(request.world, self.roots)
        return manifest.launch(request, self.state(), self.results)

    def judged(self, request: cases.Request, params: Mapping, said: Mapping) -> Asked:
        state = self.state()
        found = judge(request.check, state, params)
        for path, entry in state["tree"].items():
            if entry.get("sha256") and path not in request.world:
                self.results[path] = entry["sha256"]
        self.minute = (said["now"] - EPOCH) / 60
        return Asked(said["task"], SAID.get(said["status"], "failed"), found, said["ms"], said["calls"],
                     said.get("release_ms"))

    def ask(self, request: cases.Request, **more) -> Asked:
        """An unrelated request that wants nothing done is asked as a question, every other one as an action."""
        params = self.lay_out(request)
        question = request.kind == "unrelated" and not request.params["effects"]
        return self.judged(request, params, self.tell(do="ask", text=request.shown()["text"], script=script(request),
                                                      question=question, **more))


# --- one stream, or one assessment ----------------------------------------------------------------------------------

def _hold(true, why: str) -> None:
    if not true:
        raise Void(why)


class Played:
    """The bookkeeping of one part in one copy: what the ledger is told beyond the request itself."""

    def __init__(self, part: Mapping, copy: Copy, ledger: Ledger, cluster: str, log: Callable[..., None]):
        self.copy, self.ledger, self.log = copy, ledger, log
        self.needs = streams.needs(part["needs"])
        self.of = {r.id: (r, n) for n in self.needs for r in n.requests()}
        self.aside = {r.id: r for r in streams.requests(part["unrelated"])}
        self.tasks: dict[str, str] = {}                 # request -> task
        self.kept: dict[str, dict] = {}                 # need -> since its competence check
        for need in self.needs:                         # all of them before the first is given
            ledger.assign(need, cluster=cluster)

    def request(self, name: str, minute: float) -> None:
        request, need = self.of.get(name) or (self.aside[name], None)
        copy, conditions = self.copy, None
        word = label(copy.config["model"], copy.config["clock"])
        try:
            asked = copy.ask(request)
        except Died:                                    # an answer that never came, and the study goes on
            copy.restart()
            asked = Asked("", "failed", ("unknown", {"why": "died"}), 0.0, 0)
        facts = copy.look()
        self.tasks[name] = asked.task
        skill = facts.episodes.get(asked.task, {}).get("skill")
        lineage = facts.skills[skill]["lineage"] if skill else None
        self.log(event="request", at=minute, request=name, kind=request.kind, need=need.id if need else None,
                 status=asked.status, verdict=asked.verdict[0], why=asked.verdict[1].get("why"), carried=lineage,
                 model_calls=asked.calls, ms=asked.ms)
        for held in self.kept.values():
            held["unrelated"] += need is None
        if need is None:
            return
        if request.kind == "retest":
            held = self.kept[need.id]
            conditions = {"days": (minute - held["at"]) / streams.DAY, "unrelated": held["unrelated"],
                          "restarts": held["restarts"]}
            held["lost"] |= held["lineage"] is not None and lineage not in (None, held["lineage"])
            held["done"] = True
        self.ledger.attempt(name, status=asked.status, verdict=asked.verdict, latency_ms=asked.ms,
                            model_calls=asked.calls, label=word, model=copy.config["model"], carried=lineage is not None,
                            conditions=conditions)
        if request.kind == "competence":
            self.kept[need.id] = {"at": minute, "unrelated": 0, "restarts": 0, "lineage": lineage, "lost": False,
                                  "done": False}

    def watch(self) -> None:
        """Whether every lineage that carried a competence check still has a version in use, until its retest."""
        waiting = [held for held in self.kept.values() if held["lineage"] is not None and not held["done"]]
        active = self.copy.look().active() if waiting else ()
        for held in waiting:
            held["lost"] |= held["lineage"] not in active

    def restarted(self) -> None:
        for held in self.kept.values():
            held["restarts"] += 1

    def close(self) -> Facts:
        """What each need cost and whether it was noticed from its cues, from the records."""
        facts = self.copy.look()
        episode = {task: e["id"] for task, e in facts.episodes.items()}
        for need in self.needs:
            cues = {episode.get(self.tasks.get(c.id)) for c in need.cues} - {None}
            noted = [i for i, n in facts.needs.items() if n["kind"] in MADE and cues & set(n["evidence"])]
            built = [i for i, s in facts.skills.items() if cues & set(s["sources"])]
            self.ledger.observe(need.id, discovered=bool(noted or built), relearned=self.kept.get(need.id, {}).get("lost", False))
            # (work that rests on cues of two needs is charged whole to each: never less than was spent)
            self.ledger.charge(need.id, step_seconds=round(sum(s["seconds"] for s in facts.steps if s["need"] in noted), 3),
                               sandbox_ops=sum(len(facts.trials.get(i, ())) * facts.skills[i]["steps"] for i in built))
        return facts


def play(part: Mapping, copy: Copy, ledger: Ledger, *, cluster: str, log: Callable[..., None],
         shot: Callable[[Mapping, Copy], None] | None = None) -> Facts:
    """All events of a part, in order. Between two events up to streams.STEP minutes apart the machine is on; through a
    longer time without an event it is suspended, so a copy rests only where the stream says so. `shot`: at a snapshot."""
    played = Played(part, copy, ledger, cluster, log)

    def passes(through: Callable[[float], dict], minutes: float) -> None:
        try:
            through(minutes)
        except Died:
            log(event="died", at=copy.minute)
            copy.restart()
    shots = {s["name"]: s for s in part.get("snapshots", ())}
    for event in part["events"]:
        wait = event["at"] - copy.minute
        _hold(wait > -streams.STEP, "the copy's clock ran past the stream's")
        if wait > 0:
            passes(copy.awake if wait <= streams.STEP else copy.suspend, wait)
        kind = event["kind"]
        if kind == "request":
            played.request(event["request"], event["at"])
            continue
        if kind == "snapshot":
            shot(shots[event["name"]], copy)
        elif kind == "restart":
            copy.restart()
            played.restarted()
        else:
            passes(copy.awake if kind == "rest" else copy.night, event["until"] - copy.minute)
        played.watch()
        log(event=kind, at=event["at"])
    return played.close()


# --- an assessment --------------------------------------------------------------------------------------------------

EXPORTED = ("stage", "slot", "rule", "code")
# {table: the rows a carried version brings}, all that an assessment may have beyond a fresh profile: the slot's first version,
# superseded, and the one carried in; and the ledger's row of the change.
CARRIED = {"growth_methods": 2, "improvement_ledger": 1}


def exported(facts: Facts) -> list[dict]:
    """The changed ways of learning in force: the name of each adopted rule and the digest of its code. A slot at its first
    version is what a fresh profile has. The product keeps no other estimate of a version."""
    return _named([m for m in facts.methods if m["state"] == "adopted" and m["parent"] is not None], facts.methods)


def _named(versions: Sequence[Mapping], read: Sequence[Mapping]) -> list[dict]:
    _hold(all(m["params"] == "{}" for m in read), "a method version has numbers of its own, and nothing carries them")
    return [{k: m[k] for k in EXPORTED} for m in versions]


def carried(facts: Facts, config: Mapping) -> list[dict]:
    """All that an assessment is given of a learning profile (section 11): what is in force; for copy D, which "keeps that
    revision", the first version it adopted. The product may have taken that back since: it goes on watching with the change
    of methods switched off, and no setting of it stops that."""
    if not config["first_revision_only"]:
        return exported(facts)
    first = [v for v in facts.changed if v["state"] in ONCE_ADOPTED and not v["carried"]][:1]
    return _named(first, first)


def carried_in(fresh: Mapping, begun: Mapping) -> dict[str, list[str]]:
    """{table: the rows} by which a profile that has done nothing yet differs from a fresh one made at the same moment."""
    a, b = ({t: Counter(rows) for t, rows in p.items()} for p in (fresh, begun))
    out = {t: sorted(((a.get(t, Counter()) - b.get(t, Counter())) + (b.get(t, Counter()) - a.get(t, Counter()))).elements())
           for t in a.keys() | b.keys()}
    return {t: rows for t, rows in out.items() if rows or (t in a) != (t in b)}


def unexplained(extra: Mapping[str, Sequence[str]], given: Sequence[Mapping]) -> set[str]:
    """The tables of `carried_in` that hold more than the versions that were given."""
    return {t for t, rows in extra.items() if len(rows) != CARRIED.get(t, 0) * len(given)}


def assess(shot: Mapping, learner: Copy, ledger: Ledger, *, root: Path, cluster: str, log) -> None:
    """The needs of a snapshot, from a fresh library; the profile is thrown away afterwards."""
    given, config = carried(learner.look(), learner.config), arms.frozen(learner.config)
    plain = Copy(root / "fresh", config, learner.door)
    plain.close()
    with Copy(root / "assessed", config, learner.door, methods=given) as copy:
        copy.close()
        extra = unexplained(carried_in(contents(plain.profile), contents(copy.profile)), given)
        _hold(not extra, f"an assessment began with more than method versions: {', '.join(sorted(extra))}")
        _hold(exported(copy.look()) == given, "an assessment did not begin with the method versions it was given")
        copy.open()
        play(shot, copy, ledger, cluster=cluster, log=log)
    shutil.rmtree(root)


# --- the diagnostic designs -----------------------------------------------------------------------------------------

def control(needs: Sequence[cases.Need], path: Path) -> dict:
    """The planted control: a policy that defers every need, through the same ledger and rules. It must achieve nothing
    and fail, or the study is void (section 7)."""
    ledger = Ledger(path, arm="control")
    for need in needs:
        ledger.assign(need, cluster="control")
        for request in need.requests():
            ledger.attempt(request.id, status="deferred", verdict=None, latency_ms=0.0, model_calls=0, label="stand-in",
                           model="scripted", conditions={"days": cases.RETEST["after_days"], "restarts": 1, "unrelated":
                                                         cases.RETEST["unrelated_requests"]}
                           if request.kind == "retest" else None)
    rows, right = ledger.need_rows(), {n.id: True for n in needs}
    found = verdicts.deferral([right, right], rows)
    achieved = verdicts.primary_outcome(ledger.assigned(), rows).achieved
    _hold(achieved == 0 and found.status == "failed", "the evaluator let a policy pass that defers every need")
    return {"achieved": achieved, "deferral": found.status, "right_actions_given_up": found.given_up}


def _plain(d: verdicts.Diagnostic) -> dict:
    """A diagnostic as rows: counts, and where they come from."""
    return {"kind": d.kind, "counts": asdict(d.counts), "streams": d.streams, "families": d.families,
            "evidence": sorted([e.label, e.model] for e in d.evidence)}


def _counted(ledger: Ledger, needs: Sequence[cases.Need]) -> dict:
    families = {n.id: n.family for n in needs}
    return _plain(verdicts.diagnostic(ledger.assigned(), {n: families[n] for n in ledger.assigned()}, ledger.need_rows()))


class Log:
    """One JSON line per event of a copy; each says what it is worth."""

    def __init__(self, path: Path, use: str, copy: str, config: Mapping):
        self.path, self.same = path, {"use": use, "copy": copy, "label": label(config["model"], config["clock"]),
                                      "model": config["model"]}

    def __call__(self, **row) -> None:
        with self.path.open("a") as out:
            out.write(json.dumps(self.same | row, sort_keys=True) + "\n")


def diagnostic(loaded: Mapping, design: str, config: Mapping, *, door, scratch_root: Path, out: Path, use: str,
               name: str) -> dict:
    """One copy over every stream of a design: its counts, and those of each snapshot. No margin, no interval, no
    verdict. A design that is the registered one is refused: addendum 1 has none, and it would need another report."""
    held = loaded["manifest"]["designs"][design]
    if held["registered"]:
        raise Refused("this is a registered design; a diagnostic is not what it is owed")
    ours = [s for s in loaded["streams"] if s["design"] == design]
    log = Log(out / f"{name}.events.jsonl", use, name, config)
    ledger = Ledger(out / f"{name}.jsonl", arm=f"{use}: {name}")
    work = {}
    points = {s: Ledger(out / f"{name}.{s}.jsonl", arm=f"{use}: {name}: {s}") for s, _ in held["snapshots"]}
    for stream in ours:
        root = scratch_root / name / stream["id"][-8:]

        def shot(snap, learner, stream=stream, root=root):
            assess(snap, learner, points[snap["name"]], root=root / "s", cluster=stream["id"],
                   log=lambda **row: log(stream=stream["id"], snapshot=snap["name"], **row))
        with Copy(root / "learner", config, door) as copy:
            work[stream["id"]] = method_work(play(stream, copy, ledger, cluster=stream["id"], shot=shot,
                                                  log=lambda **row: log(stream=stream["id"], **row)))
        shutil.rmtree(root)
    offered = [n for s in ours for n in streams.needs(s["needs"])]
    assessed = {p: [n for s in ours for shot in s["snapshots"] if shot["name"] == p for n in streams.needs(shot["needs"])]
                for p in points}
    return {"use": use, "design": design, "registered": False, "copy": name, "offered": _counted(ledger, offered),
            "requests": ledger.summary(), "methods": work, "snapshots": {p: _counted(points[p], assessed[p]) for p in points}}


# --- the verdict of a section ---------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Check:
    """One fault case or protection check: what was to be found, and what was."""
    section: str
    name: str
    wanted: dict
    found: dict

    @property
    def holds(self) -> bool:
        return self.wanted == {k: self.found.get(k) for k in self.wanted}


HERE = frozenset({verdicts.Evidence(label("scripted", "injected"), "scripted")})


def verdict(section: str, checks: Sequence[Check], more: Sequence[verdicts.Criterion] = ()) -> dict:
    """What the registration lets this section say: verdicts.confirmatory, which holds addendum 1. Counts of a
    diagnostic have no way in."""
    if any(c.section != section for c in checks):
        raise ValueError("a check of another section")
    said = verdicts.confirmatory(section, [
        *(verdicts.Criterion(c.name, "met" if c.holds else "failed", HERE) for c in checks), *more], scope="stand-in")
    return {"section": section, "word": said.word, "scope": said.scope, "reasons": list(said.reasons)}


__all__ = ["Asked", "CARRIED", "Check", "Copy", "Died", "Facts", "Played", "REHEARSAL", "Refused", "STUDY", "Void",
           "assess", "carried", "carried_in", "contents", "control", "diagnostic", "exported", "frozen_commit", "label", "look",
           "method_work", "open_set", "play", "scratch", "script", "unexplained", "verdict"]
