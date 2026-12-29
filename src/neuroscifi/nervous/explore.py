"""Discover and Explore, the first two parts of the learning cycle (NERVOUS SPEC 14.1 `nervous.explore`, with what
sections 11-13 say of under-observed affordances, `exploration_share` and `night_operations`; lane N19).

`discover(db, now, cfg=None, most=DISCOVER_MOST)` reads the record only (no model, no place, no write) and returns
what is least known inside the places the owner has ALREADY granted (live grants of the home device):

  never_tried       an affordance (environment class, verb, level) seen in a kept percept summary that no route row
                    has observed (n = 0: the figure regulation's `night_operations` signal reads)
  few_observations  observed fewer than OBSERVATION_MIN times (n < 5: the figure of `exploration_share`'s signal),
                    and what is still known of it is below OBSERVATION_MIN
  faded             observed OBSERVATION_MIN times or more once, but what is still known of it fell below
                    OBSERVATION_MIN (rediscovery: route figures decayed)
  retired_skill     an intent class whose skill was retired `decayed` or rolled back `live_failure` and that has no
                    proposed, eligible or active version (rediscovery: a skill lost)
  failing_class     an intent class with a failed, unverified or exhausted task episode in the last WINDOW_DAYS days
                    and no proposed, eligible or active skill

"What is still known" of a route pair is its live evidence after decay (s + f decayed to now by
retention_half_life_days, SPEC 12.1's decay, as routing.update and the pass's `routes` part apply it) plus the
sandbox observations of the last half-life (the pass records' `explored` lists). Sandbox observations add to `n`
only, never to s or f, so they never count as a live success; they age out after one half-life and the pair returns
to the ranking. Only the places of live home grants count: a summary names its place by its environment id
("<kind>:<grant id>", "service:<server>"). The ranking is deterministic and bounded: by GAPS order, then the least
known (route gaps) or the most failures (class gaps), then the classes, verbs and levels as words; at most `most`
gaps, with the total as `found`.

`practise(db, now, cfg, gaps, db_path=..., allowance=..., stop=...)` is Explore. It never touches a live place and
never calls a model (SPEC 14.1: no model call in any nervous step; risk `observe` only):
- only `files` and `terminal` places can be copied (as sandbox trials copy them, nervous/trials.py): a fresh folder
  `<stem>.nervous/explore/<run>/place<n>/` rebuilt from the place's newest kept summary (the listing: file contents are
  not kept, so each file holds its own relative path; links, absolute paths and `..` are left out), deleted at the
  end of the run. web, service, desktop and mobile places have no sandbox copy: `no_sandbox`, nothing is done;
- only the verbs PRACTISED (discover, verify) at the `cli` level, how `read`: `list_dir` / `read_file`, risk
  `observe`, each target an entity of the copy's own percept; any other verb is `above_observe`; an intent class
  is practised only by a task of the owner's (`needs_a_task`);
- every operation goes through `authority.decide`. Only the owner's surfaces may create a grant
  (tests/nervous/test_nervous_boundaries.py), so the copy has no grant of its own: a scratch in-memory individual
  made for the run holds the live file's grants, devices and usage carried verbatim (`record.carry`, as a restore
  carries them), and each operation is decided there as the same read of the same relative path in the place, under
  the place's own grant (origin `owner`, objective ceiling `observe`); allowed, it is performed on the copy's path.
  The real individual is never written (its usage is not charged: the night's budget is `night_operations`; the
  scratch one's is, so a day's grant budget already spent refuses exploration too). `level_reason` is the cli
  provider's availability for the copy; `sandbox_reason` is the copy itself (a read in this process, as a sandbox
  trial's file operations are; bwrap is not started for it). The risk is `observe` three times over: the task's
  objective ceiling, the verbs' ceiling and a check of the decision's risk before performing;
- before every operation the gap's own grant must still be live (else `no_grant` for that gap) and `stop()` is
  asked (it returns a word: the pass's budget, the owner, an action task, the stop switch, no live grant at all);
  `allowance` operations at most;
- what it writes: one observation (n + 1, s and f only decayed to now, never increased, the running means kept) on
  the route row of (class, verb, cli, home) and its `*` aggregate for each operation performed. Nothing else: no
  episode, step or percept row (an exploration has no task, so no episode of it could be an induction source,
  `skills.material`; and a row naming a task's percept would keep it after the owner forgets the task), no setting,
  grant, ceiling or skill state, and nothing in the place.

Returns the figures for the pass record: practised (operations allowed and run), observed (performed), errors,
refused, places (copies made), skipped {word: count}, explored [[class, verb, level, count]], stopped (word or None).
"""

from __future__ import annotations

import dataclasses
import json
import math
import os
import shutil
import uuid

from ..instance import store
from . import authority, config, environments, places, record, vocab
from .intent import Intention
from .levels import cli as cli_level

DAY = 86400.0
OBSERVATION_MIN = 5                   # SPEC 13: a pair with fewer than 5 observations is under-observed
DISCOVER_MOST = 20                    # gaps returned at most
SCAN_MOST = 500                       # the newest kept percept summaries read at most
WINDOW_DAYS = 14                      # SPEC 13's signal window: failed task episodes counted over it
GAPS = vocab.EXPLORE_GAPS
SKIPS = vocab.EXPLORE_SKIPS
SANDBOXED = ("files", "terminal")     # the places a copy can be made of (as trials.SANDBOX_ENVIRONMENTS, plus terminal)
PRACTISED = ("discover", "verify")    # the verbs whose how `read` is `observe` (VERB_RISK_CEILING)
LEVEL = "cli"
READS = ("list_dir", "read_file")     # the only operation kinds a practice performs
REDISCOVER = ("decayed", "live_failure", "review")
EXPLORE_DIR = "explore"


# ---- discover --------------------------------------------------------------------------------------------------------

def _places(db, now: float) -> dict:
    """{grant id: Grant} of the live grants of the home device."""
    return {g.id: g for g in authority.load(db, device="home") if g.live(now)}


def _place_of(env: dict, live: dict) -> str | None:
    """The live grant a summary's environment names, or None."""
    kind, _, rest = str(env.get("id") or "").partition(":")
    if rest in live and live[rest].environment == kind:
        return rest
    if kind == "service":
        return next((g.id for g in live.values() if g.scope_kind == "mcp_server" and g.scope_value == rest), None)
    return None


def _recent_sandbox(db, since: float) -> dict:
    """{(class, verb, level): sandbox observations} from the pass records since `since`."""
    out: dict = {}
    for (text,) in db.execute("SELECT detail FROM web_events WHERE kind='decision' AND task_id IS NULL AND "
                              "created_at>=? AND json_extract(detail,'$.nervous.explored') IS NOT NULL", (since,)):
        try:
            for env_class, verb, level, count in json.loads(text)["nervous"]["explored"]:
                key = (env_class, verb, level)
                out[key] = out.get(key, 0) + int(count)
        except (ValueError, KeyError, TypeError):
            continue
    return out


def _survey(db, now: float, cfg) -> tuple[list, dict]:
    """(every gap ranked, {env_class: its place}) from the record."""
    if not record.present(db, "nervous_percepts"):
        return [], {}
    live = _places(db, now)
    classes: dict = {}
    pairs: set = set()
    for digest, environment, env_class, text in db.execute(
            "SELECT digest, environment, env_class, summary FROM nervous_percepts ORDER BY used_at DESC, digest "
            "LIMIT ?", (SCAN_MOST,)):
        try:
            summary = json.loads(text)
        except ValueError:
            continue
        grant_id = _place_of(summary.get("env") or {}, live)
        if grant_id is None:
            continue
        classes.setdefault(env_class, {"grant": grant_id, "environment": environment, "source": digest})
        for a in summary.get("affordances") or ():
            for verb in a.get("verbs") or ():
                for level in a.get("levels") or ():
                    if verb in vocab.VERBS and level in vocab.LEVELS:
                        pairs.add((env_class, verb, level))
    if not classes:
        return [], {}
    marks = ",".join("?" * len(classes))
    half = cfg.retention_half_life_days * DAY
    routes = {(c, v, lv): (n, (s + f) * 0.5 ** (max(0.0, now - at) / half)) for c, v, lv, n, s, f, at in db.execute(
        f"SELECT env_class, verb, level, n, s, f, updated_at FROM nervous_routes WHERE device='home' AND env_class IN "
        f"({marks})", list(classes))}
    pairs |= set(routes)
    recent = _recent_sandbox(db, now - half)
    out = []
    for env_class, verb, level in pairs:
        n, live_weight = routes.get((env_class, verb, level), (0, 0.0))
        known = live_weight + recent.get((env_class, verb, level), 0)
        if n == 0:
            word = "never_tried"
        elif known >= OBSERVATION_MIN:
            continue
        else:
            word = "few_observations" if n < OBSERVATION_MIN else "faded"
        place = classes[env_class]
        out.append({"gap": word, "environment": place["environment"], "env_class": env_class, "verb": verb,
                    "level": level, "intent_class": None, "grant": place["grant"], "source": place["source"],
                    "observations": int(n), "known": round(float(known), 3), "failures": 0})
    held = set()
    if record.present(db, "nervous_skills"):
        held = {(i, c) for i, c in db.execute("SELECT intent_class, env_class FROM nervous_skills WHERE state IN "
                                              "('proposed','eligible','active')")}
        lost = db.execute(f"SELECT intent_class, env_class, count(*) FROM nervous_skills WHERE state IN "
                          f"('retired','rolled_back') AND reason IN ({','.join('?' * len(REDISCOVER))}) AND "
                          f"env_class IN ({marks}) GROUP BY intent_class, env_class", (*REDISCOVER, *classes))
        for intent_class, env_class, count in lost:
            if (intent_class, env_class) not in held:
                held.add((intent_class, env_class))          # one gap per class: the retirement says the most
                out.append(_class_gap("retired_skill", intent_class, env_class, classes[env_class], count))
    failing = db.execute(f"SELECT intent_class, env_class, count(*) FROM nervous_episodes WHERE task_id IS NOT NULL "
                         f"AND outcome IN ('failed','unverified','exhausted') AND finished_at>=? AND env_class IN "
                         f"({marks}) GROUP BY intent_class, env_class", (now - WINDOW_DAYS * DAY, *classes))
    for intent_class, env_class, count in failing:
        if (intent_class, env_class) not in held:
            out.append(_class_gap("failing_class", intent_class, env_class, classes[env_class], count))
    out.sort(key=lambda g: (GAPS.index(g["gap"]), g["known"], -g["failures"], g["observations"], g["env_class"],
                            g["verb"] or "", g["level"] or "", g["intent_class"] or ""))
    return out, classes


def _class_gap(word, intent_class, env_class, place, count) -> dict:
    return {"gap": word, "environment": place["environment"], "env_class": env_class, "verb": None, "level": None,
            "intent_class": intent_class, "grant": place["grant"], "source": place["source"], "observations": 0,
            "known": 0.0, "failures": int(count)}


def discover(db, now: float, cfg=None, *, most: int = DISCOVER_MOST) -> dict:
    """What is least known in the granted places (the module docstring): {"found": every gap, "gaps": the first
    `most` in ranking order}. Reads the record only."""
    cfg = config.load(db).config if cfg is None else cfg
    gaps, _ = _survey(db, now, cfg)
    return {"found": len(gaps), "gaps": gaps[:max(0, int(most))]}


# ---- explore ---------------------------------------------------------------------------------------------------------

def _listing(summary: dict | None, environment: str) -> dict | None:
    """{relative path: "dir" | "file"} to rebuild from a kept summary, or None when it cannot be (cut, or none)."""
    if not isinstance(summary, dict) or summary.get("cut") or summary.get("truncated"):
        return None
    files = (summary.get("facts") or {}).get("files")
    if environment == "files" and isinstance(files, dict):
        return {rel: ("dir" if kind == "dir" else "file") for rel, kind in files.items() if kind != "link"}
    if environment == "terminal":
        return {e["name"]: ("dir" if e["role"] == "folder" else "file") for e in summary.get("entities") or ()
                if e.get("role") in ("file", "folder") and isinstance(e.get("name"), str)}
    return None


def _build(root: str, listing: dict) -> None:
    """The copy: folders, and files that hold their own relative path (nothing of the place's content)."""
    os.makedirs(root, mode=0o700)
    for rel, kind in sorted(listing.items()):
        parts = rel.split("/") if isinstance(rel, str) else [""]
        if not rel or "\x00" in rel or os.path.isabs(rel) or any(p in ("", ".", "..") for p in parts):
            continue
        full = os.path.join(root, rel)
        if not environments.within(root, full):
            continue
        try:
            if kind == "dir":
                os.makedirs(full, exist_ok=True)
            else:
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "x", encoding="utf-8") as handle:
                    handle.write(rel + "\n")
        except OSError:
            continue                                  # a name this disk refuses: the copy then differs (no_material)


class _Copies:
    """The copies of one run: a run folder under `<stem>.nervous/explore/`, a scratch in-memory individual holding
    the live file's grants (carried), and the provider; `close()` removes everything."""

    def __init__(self, db_path, now: float):
        self.now = now
        self.run = str(environments.nervous_dir(db_path) / EXPLORE_DIR / uuid.uuid4().hex)
        self.scratch = None
        self.provider = cli_level.CliProvider({"clock": lambda: now, "secrets": {}})
        self.made: dict = {}
        self.ops = 0                      # operations the scratch individual allowed (the task's usage, for `decide`)

    def get(self, db, source: str, environment: str, grant_id: str):
        """(copy env, copy percept, copy root, place env) of the copy of `source` in the place of `grant_id`, or None
        when it cannot be made."""
        key = (source, grant_id)
        if key in self.made:
            return self.made[key]
        self.made[key] = None
        listing = _listing(record.percept_summary(db, source), environment)
        if not listing:
            return None
        if self.scratch is None:
            self.scratch = store.create(":memory:", self.now)
            record.carry(record.held(db), self.scratch)         # the live grants, verbatim; nothing new granted
        grant = next((g for g in authority.load(self.scratch) if g.id == grant_id), None)
        if grant is None:
            return None
        place = places.environment(grant)
        if not place.root:
            return None
        root = os.path.join(self.run, f"place{len(self.made)}")
        _build(root, listing)
        env = dataclasses.replace(place, root=root)
        self.made[key] = (env, self.provider.perceive(env), os.path.realpath(root), place)
        return self.made[key]

    def close(self) -> None:
        self.provider.close()
        if self.scratch is not None:
            self.scratch.close()
        shutil.rmtree(self.run, ignore_errors=True)
        try:
            os.rmdir(os.path.dirname(self.run))           # the `explore` folder, when no other run holds it
        except OSError:
            pass


def _why_not_practised(gap: dict) -> str | None:
    if gap["intent_class"] is not None:
        return "needs_a_task"
    if gap["environment"] not in SANDBOXED or gap["level"] != LEVEL:
        return "no_sandbox"
    if gap["verb"] not in PRACTISED:
        return "above_observe"
    return None


def observe_route(db, env_class: str, environment: str, verb: str, level: str, now: float, half_life_days) -> None:
    """One sandbox observation on the route row of (class, verb, level, home) and its `*` aggregate: n + 1, s and f
    decayed to now (SPEC 12.1's decay) and nothing added to either, the running means unchanged."""
    with record.transaction(db):
        for cls in (env_class, "*"):
            key = (cls, environment, verb, level, "home")
            row = record.route(db, key)
            if row is None:
                values = {"s": 0.0, "f": 0.0, "n": 1, "latency_ms": 0.0, "tokens": 0.0, "updated_at": now}
            else:
                factor = 0.5 ** (max(0.0, now - row["updated_at"]) / (half_life_days * DAY))
                values = dict(row, s=row["s"] * factor, f=row["f"] * factor, n=row["n"] + 1,
                              updated_at=max(now, row["updated_at"]))
            record.put_route(db, key, values)


def practise(db, now: float, cfg, gaps, *, db_path, allowance: int, stop) -> dict:
    """Explore (the module docstring): practise the gaps in their order within `allowance` operations, asking
    `stop()` (a word, or None to go on) before each."""
    out = {"practised": 0, "observed": 0, "errors": 0, "refused": 0, "places": 0, "skipped": {}, "explored": [],
           "stopped": None}
    skipped = out["skipped"]

    def skip(word):
        skipped[word] = skipped.get(word, 0) + 1
    if allowance <= 0:                                # nothing allowed, or the day's operations spent
        for _ in gaps:
            skip("no_operations" if cfg.night_operations == 0 else "operations_spent")
        return out
    copies = _Copies(db_path, now) if db_path is not None else None
    explored: dict = {}
    try:
        for gap in gaps:
            why = _why_not_practised(gap) or (None if copies is not None else "no_sandbox")
            if why is not None:
                skip(why)
                continue
            if out["stopped"] is not None or out["practised"] >= allowance:
                skip(out["stopped"] or "operations_spent")
                continue
            if not _still_granted(db, gap["grant"], now):
                skip("no_grant")                      # this place's grant was revoked or expired since discover
                continue
            made = copies.get(db, gap["source"], gap["environment"], gap["grant"])
            if made is None or made[1].env_class != gap["env_class"]:
                skip("no_material")                  # the kept listing does not rebuild this class
                continue
            env, seen, root, place = made
            need = max(1, math.ceil(OBSERVATION_MIN - gap["known"]))
            handles = sorted(a.h for a in seen.affordances if gap["verb"] in a.verbs and LEVEL in a.levels)
            for h in handles[:need]:
                if not _still_granted(db, gap["grant"], now):
                    skip("no_grant")                  # this place's grant was revoked or expired meanwhile
                    break
                word = stop() if out["practised"] < allowance else "operations_spent"
                if word is not None:
                    out["stopped"] = word
                    skip(word)
                    break
                done = _one(copies, env, seen, root, place, gap, h, now)
                if done in vocab.REFUSALS:
                    out["refused"] += 1
                    skip(done)
                    break                             # the place's grant refused it: the rest would be too
                if done is None:
                    continue                          # nothing to ground (not a read of this copy)
                out["practised"] += 1
                if done == "performed":
                    out["observed"] += 1
                    observe_route(db, gap["env_class"], gap["environment"], gap["verb"], LEVEL, now,
                                  cfg.retention_half_life_days)
                    key = (gap["env_class"], gap["verb"], LEVEL)
                    explored[key] = explored.get(key, 0) + 1
                else:
                    out["errors"] += 1
    finally:
        if copies is not None:
            out["places"] = sum(1 for v in copies.made.values() if v is not None)
            copies.close()
    out["explored"] = [[c, v, lv, n] for (c, v, lv), n in sorted(explored.items())]
    return out


def _still_granted(db, grant_id: str, now: float) -> bool:
    return db.execute("SELECT 1 FROM nervous_grants WHERE id=? AND revoked_at IS NULL AND (expires_at IS NULL OR "
                      "expires_at > ?)", (grant_id, now)).fetchone() is not None


def _one(copies: _Copies, env, seen, root: str, place, gap: dict, h: str, now: float) -> str | None:
    """One read of entity `h` in the copy, decided as the same read in the place under the place's grant (the
    scratch individual's carried copy of it): the effect's result, a REFUSALS word, or None when no read of the copy
    could be grounded."""
    it = Intention(0, gap["verb"], "explore", {})
    op = copies.provider.ground(it, "read", h, None, seen)
    if op is None or op.kind not in READS or not op.targets or not all(
            t.kind == "path" and environments.within(root, t.value) for t in op.targets):
        return None
    mirrored = tuple(dataclasses.replace(t, value=os.path.normpath(os.path.join(
        place.root, os.path.relpath(os.path.realpath(t.value), root)))) for t in op.targets)

    def copy_is_the_sandbox():
        return None if os.path.isdir(root) else "the copy is gone"
    # No task is created (only the decision's context). The origin is the grant's `owner`, written out literally: Sleep's
    # step runs this, so it is no background launch of its own (tests/webcortex/test_background.py's scan).
    task = authority.TaskContext(task_id=str(uuid.uuid4()), origin="owner", family=None,
                                 objective_digest="0" * 64, ceiling="observe", intentions={0: gap["verb"]},
                                 usage={"operations": copies.ops})
    decision = authority.decide(copies.scratch, task, dataclasses.replace(op, targets=mirrored), place, now,
                                level_reason=lambda o, e: copies.provider.available(env),
                                sandbox_reason=copy_is_the_sandbox, secret_names=())
    if not decision.allowed:
        return decision.reason
    copies.ops += 1
    if decision.risk != "observe":                    # never reached: a read is `observe` under any grant
        return "risk_above_grant"
    return copies.provider.perform(op, env, stop=lambda: False).result


def spent_today(db, now: float) -> int:
    """What the UTC day of `now` has used of night_operations: the operations exploration ran (the pass records), and one
    for each look outside that Sleep submitted (`charge_look`)."""
    start = now - (now % DAY)
    row = db.execute("SELECT coalesce(sum(coalesce(json_extract(detail,'$.nervous.parts.explore.practised'),0) + "
                     "coalesce(json_extract(detail,'$.growth.night_look'),0)),0) FROM "
                     "web_events WHERE kind='decision' AND task_id IS NULL AND created_at>=? AND created_at<?",
                     (start, start + DAY)).fetchone()
    return int(row[0] or 0)


def charge_look(db, now: float) -> bool:
    """Count one look outside of Sleep's against the night's limit, in the transaction that submits it. False, and nothing
    is counted, when the limit is 0 or used up. The record names no task, so that forgetting one gives nothing back."""
    from ..webcortex import state
    from . import config

    if spent_today(db, now) >= config.load(db).config.night_operations:
        return False
    state.log_event(db, None, "decision", {"growth": {"night_look": 1}}, now)
    return True


def last_practice(db) -> dict | None:
    """The newest pass record that practised something: {"at", "practised", "observed"}, or None."""
    row = db.execute("SELECT created_at, json_extract(detail,'$.nervous.parts.explore.practised'), "
                     "json_extract(detail,'$.nervous.parts.explore.observed') FROM web_events WHERE kind='decision' "
                     "AND task_id IS NULL AND json_extract(detail,'$.nervous.parts.explore.practised') > 0 "
                     "ORDER BY created_at DESC, id DESC LIMIT 1").fetchone()
    return None if row is None else {"at": row[0], "practised": int(row[1]), "observed": int(row[2] or 0)}


__all__ = ["DISCOVER_MOST", "GAPS", "OBSERVATION_MIN", "PRACTISED", "SANDBOXED", "SKIPS", "charge_look", "discover", "last_practice",
           "observe_route", "practise", "spent_today"]
