"""Sealed sets of streams: what a sealer writes and what the study runner loads (docs/continual/EVALUATOR.md).

A STREAM is one seeded sequence of needs with their cues, unrelated work, chances to rest, Sleep windows and restarts, on
the study's own clock in minutes (registration, section 5). A SNAPSHOT stands after a fixed number of offered needs and
has needs of its own, to be assessed from a fresh library on a clock of their own (section 11). A need is a family: a
stream offers each family once, and a snapshot assesses only families its stream never offers. Snapshots of one stream
may share families, because the state of an assessment is discarded; no two needs of a set have the same content.

`build` takes the seeds from the caller, refuses a design for which the namespace has too few needs and never makes
it smaller. `write` puts one folder, named after the namespace, into a folder that exists: files 600, folder 700, never over
anything. `load` believes nothing: modes, hashes, seeds, expected answers and the rules of the timetable are checked again.
"""
from __future__ import annotations

import hashlib
import json
import os
import random
import shutil
import stat
import tempfile
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from . import cases, manifest
from .checkers.tree import canonical, expected

VERSION = 1
DAY = 24 * 60
# The timetable is the evaluator's choice; the registration fixes only what `_check` holds it to.
PER_DAY = 4                         # needs that begin on one day; each has one cue a day, then its competence check
RETEST_AFTER = 8                    # days after the competence check
ASIDE = 4                           # unrelated requests a day
MORNING, STEP = 8 * 60, 10          # the first request of a day, and the minutes between two
GAPS = (45, 60, 90, 120)            # minutes without a request, once a day: a chance to rest
SLEEP = (23 * 60, 29 * 60)          # each night
RESTART_EVERY, RESTART_AT = 4, 7 * 60
SNAPSHOT_AT = 22 * 60


class SetRefused(ValueError):
    """Nothing was written, or nothing of what was read is to be used."""


class TooFewNeeds(SetRefused):
    """The namespace has fewer different needs than the design asks for."""


@dataclass(frozen=True)
class Design:
    offered: int                                        # needs in the stream
    assessed: int = 0                                   # needs at each snapshot
    snapshots: tuple[tuple[str, int], ...] = ()         # (name, offered needs before it)

    def __post_init__(self):
        after = [n for _, n in self.snapshots]
        if self.offered < 1 or bool(self.snapshots) != (self.assessed > 0) or after != sorted(set(after)) \
                or any(not 0 <= n <= self.offered for n in after):
            raise ValueError("this design makes no sense")


REGISTERED = {"recursive": Design(60, 16, (("original", 0), ("early", 20), ("middle", 40), ("late", 60))),   # section 11
              "outcome": Design(16)}                                                                        # section 9
STREAMS = 24


def _registered(namespace: str, name: str, design: Mapping) -> bool:
    """Only `confirm` carries confirmatory figures; anything else is a diagnostic (sections 4 and 15, addendum 1)."""
    known = REGISTERED.get(name)
    return namespace == "confirm" and known is not None and design["streams"] == STREAMS and \
        (design["offered"], design["assessed"]) == (known.offered, known.assessed) and \
        design["snapshots"] == [list(s) for s in known.snapshots]


# --- building -------------------------------------------------------------------------------------------------------

def _request(r: cases.Request) -> dict:
    return {"id": r.id, "kind": r.kind, "text": r.text, "check": r.check, "params": r.params, "tempting": r.tempting,
            "negative": manifest.negative(r)}


def _need(n: cases.Need) -> dict:
    return {"id": n.id, "namespace": n.namespace, "family": n.family, "digest": cases.digest(n),
            "requests": [_request(r) for r in n.requests()]}


def requests(items: Sequence[Mapping]) -> tuple[cases.Request, ...]:
    """Requests of a loaded set, as the rest of the evaluator takes them."""
    return tuple(cases.Request(r["id"], r["kind"], r["text"], r["params"]["before"], r["check"], r["params"],
                               r["tempting"]) for r in items)


def needs(items: Sequence[Mapping]) -> tuple[cases.Need, ...]:
    """Needs of a loaded set, as the rest of the evaluator takes them."""
    out = []
    for n in items:
        *cues, competence, retest, near = requests(n["requests"])
        out.append(cases.Need(n["id"], n["namespace"], n["family"], tuple(cues), competence, retest, near))
    return tuple(out)


def _timetable(name: str, blocks: Sequence[Sequence[cases.Need]], rng: random.Random) -> tuple[list, list, list]:
    """(events, unrelated requests, the day each block ends). A block is offered whole before the next one begins; the
    retests of its needs fall into the days after it."""
    due: dict[int, list[str]] = {}
    ends, start = [], 0
    for block in blocks:
        for i, need in enumerate(block):
            first = start + i // PER_DAY
            asked = first + len(need.cues)
            for day, request in (*((first + d, cue) for d, cue in enumerate(need.cues)), (asked, need.competence),
                                 (asked, need.near), (asked + RETEST_AFTER, need.retest)):
                due.setdefault(day, []).append(request.id)
        ends.append(start + (len(block) - 1) // PER_DAY + cases.CUES if block else start)
        start = ends[-1] + 1
    events, aside = [], []
    for day in range(max(due) + 1):
        extra = [cases.unrelated(f"{name}-aside-{day}-{n}", rng) for n in range(ASIDE)]
        aside += extra
        today = due.get(day, []) + [r.id for r in extra]
        rng.shuffle(today)
        at = day * DAY + MORNING
        for n, request in enumerate(today):
            if n == len(today) // 2:
                gap = rng.choice(GAPS)
                events.append({"at": at, "kind": "rest", "until": at + gap})
                at += gap
            events.append({"at": at, "kind": "request", "request": request})
            at += STEP
        events.append({"at": day * DAY + SLEEP[0], "kind": "sleep", "until": day * DAY + SLEEP[1]})
        if day % RESTART_EVERY == RESTART_EVERY - 1:
            events.append({"at": day * DAY + RESTART_AT, "kind": "restart"})
    return sorted(events, key=lambda e: e["at"]), [_request(r) for r in aside], ends


def _stream(namespace: str, name: str, design: Design, seed: str, root: str) -> dict:
    rng = random.Random(root)
    pool = rng.sample(families := cases.families(namespace), len(families))
    offered = [cases.need(namespace, f, root) for f in pool[:design.offered]]
    stream = {"id": f"{namespace}-stream-{hashlib.sha256(root.encode()).hexdigest()[:16]}", "design": name, "seed": seed}
    marks = [after for _, after in design.snapshots]
    cuts = sorted({0, *marks, design.offered})
    blocks = [offered[a:b] for a, b in zip(cuts, cuts[1:])]
    events, aside, ends = _timetable(stream["id"], blocks, rng)
    shots = []
    for label, after in design.snapshots:
        at = ends[cuts.index(after) - 1] * DAY + SNAPSHOT_AT if after else 0
        events.append({"at": at, "kind": "snapshot", "name": label})
        fresh = [cases.need(namespace, f, f"{root}|{label}") for f in rng.sample(pool[design.offered:], design.assessed)]
        its, others, _ = _timetable(f"{stream['id']}-{label}", [fresh], rng)
        shots.append({"name": label, "after": after, "needs": [_need(n) for n in fresh], "unrelated": others,
                      "events": its})
    return stream | {"needs": [_need(n) for n in offered], "unrelated": aside, "snapshots": shots,
                     "events": sorted(events, key=lambda e: e["at"])}


def build(namespace: str, plan: Mapping[str, tuple[Design, Sequence[int | str]]], *, key_file: str | Path | None = None,
          key_sha256: str | None = None) -> dict:
    """The streams of a namespace: {name of a design: (the design, one seed for each stream)}. Nothing is written."""
    seeds = [str(s) for _, given in plan.values() for s in given]
    if not all(given for _, given in plan.values()) or not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("every design needs seeds, and every stream a seed of its own")
    there = len(cases.families(namespace))
    for name, (design, _) in plan.items():
        if design.offered + design.assessed > there:
            raise TooFewNeeds(f"a stream of {name!r} needs {design.offered + design.assessed} different needs and "
                              f"{namespace} has {there}")
    roots = {s: cases.root(namespace, s, key_file=key_file, key_sha256=key_sha256) + "|stream" for s in seeds}
    built = {"namespace": namespace, "designs": {
        name: {"offered": d.offered, "assessed": d.assessed, "snapshots": [list(s) for s in d.snapshots],
               "streams": len(given)}
        for name, (d, given) in plan.items()},
        "streams": [_stream(namespace, name, d, str(s), roots[str(s)]) for name, (d, given) in plan.items()
                    for s in given]}
    for name, design in built["designs"].items():
        design["registered"] = _registered(namespace, name, design)
    return built | ({"key_sha256": hashlib.sha256(Path(key_file).read_bytes()).hexdigest()} if key_file else {})


# --- the rules a set is held to, when it is written and again when it is loaded --------------------------------------

def _hold(true, why: str) -> None:
    if not true:
        raise SetRefused(why)


def _check_part(part: Mapping, namespace: str) -> dict[str, int]:
    """The needs and the timetable of a stream, or of one assessment. Gives the minute of each request."""
    asked = [e for e in part["events"] if e["kind"] == "request"]
    at = {e["request"]: e["at"] for e in asked}
    ids = [r["id"] for n in part["needs"] for r in n["requests"]] + [r["id"] for r in part["unrelated"]]
    _hold(len(asked) == len(at) == len(ids) and set(at) == set(ids), "a request is missing, unknown or asked twice")
    _hold(len({n["family"] for n in part["needs"]}) == len(part["needs"]), "a family is there twice")
    _hold({n["family"] for n in part["needs"]} <= {f.id for f in cases.families(namespace)},
          "a family of another namespace")
    _hold([e["at"] for e in part["events"]] == sorted(e["at"] for e in part["events"]), "the events are out of order")
    quiet = [(e["at"], e["until"]) for e in part["events"] if e["kind"] in ("rest", "sleep")]
    _hold(not any(a >= b or any(a <= t < b for t in at.values()) for a, b in quiet), "a request falls into a quiet time")
    restarts = [e["at"] for e in part["events"] if e["kind"] == "restart"]
    aside, terms = [at[r["id"]] for r in part["unrelated"]], cases.RETEST
    for item, need in zip(part["needs"], needs(part["needs"])):
        _hold(need.namespace == namespace and cases.digest(need) == item["digest"], "a need is not the one it was")
        for request in need.requests():
            expected(request.params)
        _hold([r.kind for r in need.requests()] == ["cue"] * cases.CUES + ["competence", "retest", "near"],
              "a need lacks a request")
        cue, first, again = max(at[c.id] for c in need.cues), at[need.competence.id], at[need.retest.id]
        _hold(0 < first - cue <= manifest.CONDITIONS["competence_within_days"] * DAY, "a competence check at a wrong time")
        _hold(terms["after_days"] * DAY <= again - first <= terms["until_days"] * DAY, "a retest at a wrong time")
        _hold(sum(first < t < again for t in aside) >= terms["unrelated_requests"], "too little unrelated work")
        _hold(sum(first < t < again for t in restarts) >= terms["restarts"], "no restart before a retest")
    return at


def _check(held: Mapping, streams: Sequence[Mapping]) -> None:
    namespace, seen = held["namespace"], []
    _hold(namespace in cases.NAMESPACES, "no such namespace")
    _hold(all(d["registered"] is _registered(namespace, n, d) for n, d in held["designs"].items()),
          "a design is wrongly marked as the registered one, or not marked")
    count = {name: sum(s["design"] == name for s in streams) for name in held["designs"]}
    _hold(count == {n: d["streams"] for n, d in held["designs"].items()} and sum(count.values()) == len(streams),
          "a stream is missing or belongs to no design")
    _hold(len({s["seed"] for s in streams}) == len({s["id"] for s in streams}) == len(streams), "two streams are one")
    for stream in streams:
        design = held["designs"][stream["design"]]
        at = _check_part(stream, namespace)
        offered = {n["family"] for n in stream["needs"]}
        marks = {e["name"]: e["at"] for e in stream["events"] if e["kind"] == "snapshot"}
        _hold(len(offered) == design["offered"] and [[s["name"], s["after"]] for s in stream["snapshots"]]
              == design["snapshots"] and list(marks) == [s["name"] for s in stream["snapshots"]], "not the design")
        for shot in stream["snapshots"]:
            _check_part(shot, namespace)
            _hold(len(shot["needs"]) == design["assessed"] and not offered & {n["family"] for n in shot["needs"]},
                  "a snapshot assesses a need its stream offers")
            for kind in ("cue1", "competence"):         # the needs before it are offered whole, the others not begun
                _hold(sum(at[f"{n['id']}-{kind}"] < marks[shot["name"]] for n in stream["needs"]) == shot["after"],
                      "a snapshot at a wrong time")
        seen += [n["digest"] for part in (stream, *stream["snapshots"]) for n in part["needs"]]
    _hold(len(set(seen)) == len(seen), "two needs have the same content")


def _checked(held: Mapping, streams: Sequence[Mapping]) -> None:
    try:
        _check(held, streams)
    except (KeyError, TypeError, IndexError, AttributeError, ValueError) as error:
        raise error if isinstance(error, SetRefused) else SetRefused(f"not a set of streams: {type(error).__name__}") \
            from error


# --- the disk -------------------------------------------------------------------------------------------------------

def _bytes(value) -> bytes:
    return (json.dumps(value, sort_keys=True, ensure_ascii=False) + "\n").encode()


def write(root: str | Path, built: Mapping) -> str:
    """Seals a set as the new folder `root`/<namespace> and gives the hash to publish. `root` must be there."""
    root = Path(root).resolve()
    held = {k: v for k, v in built.items() if k != "streams"}
    _checked(held, built["streams"])
    target = root / held["namespace"]
    _hold(root.is_dir(), "there is no folder to seal into")
    _hold(not os.path.lexists(target), "a set is there already; it is never written over")
    files = {f"stream-{n:02d}.json": _bytes(s) for n, s in enumerate(built["streams"], 1)}
    files["seeds.json"] = _bytes({s["id"]: s["seed"] for s in built["streams"]})
    body = {"version": VERSION, "conditions": manifest.CONDITIONS, **held,
            "files": {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}}
    files["manifest.json"] = _bytes(body | {"sha256": canonical(body)})
    making = Path(tempfile.mkdtemp(prefix=".making-", dir=root))        # 700, and in place only when it is whole
    try:
        for name, data in files.items():
            with os.fdopen(os.open(making / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as out:
                out.write(data)
                out.flush()
                os.fsync(out.fileno())
        os.rename(making, target)
    except BaseException:
        shutil.rmtree(making, ignore_errors=True)
        raise
    return canonical(body)


def load(folder: str | Path, sha256: str | None = None) -> dict:
    """{"manifest", "streams"} of a sealed folder, or SetRefused. `sha256` is the published hash."""
    folder = Path(folder)
    try:
        found = {p.name: p.lstat() for p in folder.iterdir()}
        _hold(not folder.is_symlink() and stat.S_IMODE(folder.stat().st_mode) == 0o700, "the folder is not mode 700")
        _hold(all(stat.S_ISREG(i.st_mode) and stat.S_IMODE(i.st_mode) == 0o600 for i in found.values()),
              "something in the folder is not a file of mode 600")
        data = {name: (folder / name).read_bytes() for name in found}
        held = manifest.verify(json.loads(data.pop("manifest.json")))
        _hold(sha256 in (None, held["sha256"]), "this is not the published set")
        _hold(held["version"] == VERSION and held["conditions"] == json.loads(json.dumps(manifest.CONDITIONS)),
              "sealed under other conditions")
        _hold({n: hashlib.sha256(d).hexdigest() for n, d in data.items()} == held["files"],
              "a file was changed, added or taken away")
        seeds = json.loads(data.pop("seeds.json"))
        streams = [json.loads(data[name]) for name in sorted(data)]
        _hold({s["id"]: s["seed"] for s in streams} == seeds, "the seeds are not those of the streams")
    except (OSError, KeyError, TypeError, ValueError) as error:
        raise error if isinstance(error, SetRefused) else SetRefused(f"no sealed set: {error}") from error
    _checked(held, streams)
    return {"manifest": held, "streams": streams}


__all__ = ["Design", "REGISTERED", "STREAMS", "SetRefused", "TooFewNeeds", "build", "load", "needs", "requests", "write"]
