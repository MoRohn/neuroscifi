"""The controlled evaluation that decides whether a proposed skill becomes `eligible` (NERVOUS SPEC 11.3, AMENDMENTS
F3). Every trial is a `nervous_trials` row of figures, counted on its skill (nervous/record.py).

- `replay(db, body, episode_id)`: no effect on anything. The skill bound to that episode's plan must, at every step,
  select on the recorded `before` summary the very entity the episode acted on (same handle) with the same level and
  operation, and its expectations must pass on the recorded `after` summary; its `post` on the final summary.
- `sandbox(db, row, variant, db_path, now)` (files environments only): a fresh folder
  `<stem>.nervous/trials/<nt id>/` rebuilt from a source episode's first listing (file contents are not kept, so each
  file holds its own path), the variant's parameters bound (variant v < number of sources: that episode's own; past
  them, every path parameter renamed with a token of sha256(body digest, v), and what the skill should not depend on
  moved: the other files renamed or not, one maybe left out, new ones sorting before and after the target (`distract`,
  lane N18): fixed seeds, so the same body meets the same variants), the steps run through the cli level's provider
  in that folder with no model, each step verified on
  an independent read of the files, then `post`; and no change outside the paths `post` names (and their folders):
  zero collateral change. The folder is deleted after. Never on web, service, desktop, mobile or terminal places:
  their skills are checked by replay only, and labelled so (`evidence.replay_only`).
- `regression`: every other active skill of the same environment class replayed on its newest source episode. A
  skill composes no other in this landing (`uses` is empty), so a candidate cannot change their result: the trial
  records that they still hold.
- `trivial(db, body)` (F3): the predicates that decide the skill (`post`, else the last step's expectations) pass on a
  source's first percept, before anything ran, or there are none. Such a skill is retired, never eligible.
- `evaluate(db, skill_id, now, cfg=..., db_path=..., stop=...)`: trivial check, the replays of the held-back
  episodes, sandbox variants until the interval rule decides (at most MAX_TRIALS trials in all; `stop()`, asked
  before each sandbox trial, ends it early: the next call goes on from the trials recorded), the regressions; then
  `settle`.
- The interval rule (`settle`, the lead's ruling R-13): passes = trials_passed, failures = trials_failed, n = passes +
  failures, lower = `wilson_lower(passes, n)` (z = 1.96). Retired (`regression_failed`) on a failed regression.
  Retired (`trial_failed`) at the second failed trial (failures > MAX_FAILURES = 1), whatever the counts: testing a
  skill again and again until its bound reaches the floor inflates false acceptance (under the earlier ruling, which
  retired only once the floor was out of reach within MAX_TRIALS, the planted over-general skill became eligible at
  37 of 40, lower 0.8014). Otherwise `eligible` when n >= trial_variants and lower >= promotion_floor; else still
  proposed (`insufficient`): with one failure the trials go on until lower reaches the floor or MAX_TRIALS are given,
  and a skill not eligible then stays proposed. With the defaults (floor 0.80, 5 variants, MAX_TRIALS 80):
  0 failures -> 16 passes of 16 (lower 0.8064); 1 failure -> 24 passes of 25 (lower 0.8046); 2 failures -> retired.
  The figures are written to the skill's `evidence` (numbers only) whatever the decision.
"""

from __future__ import annotations

import copy
from dataclasses import replace
import hashlib
import math
import os
import posixpath
import shutil
import time

from ..instance.errors import Conflict, NotFound
from . import config, environments, record, skills, verify
from . import predicates as pr
from .intent import Intention
from .levels import cli as cli_level

Z = 1.96
MAX_TRIALS = 80
MAX_FAILURES = 1                      # R-13: the second failed trial retires a proposed skill
SANDBOX_ENVIRONMENTS = ("files",)
TRIALS_DIR = "trials"


def wilson_lower(passes: int, n: int, z: float = Z) -> float:
    """The Wilson score interval's lower bound of passes/n (0 when n is 0)."""
    if n <= 0:
        return 0.0
    p = passes / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return max(0.0, (centre - margin) / (1 + z * z / n))


def wilson_upper(passes: int, n: int, z: float = Z) -> float:
    """The Wilson score interval's upper bound of passes/n (1 when n is 0)."""
    if n <= 0:
        return 1.0
    p = passes / n
    centre = p + z * z / (2 * n)
    margin = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return min(1.0, (centre + margin) / (1 + z * z / n))


def reachable(passes: int, n: int, floor: float) -> bool:
    """Whether the skill can still become eligible: at most MAX_FAILURES failures (R-13), and the floor within reach
    of MAX_TRIALS trials with every remaining one passing."""
    if n - passes > MAX_FAILURES:
        return False
    return wilson_lower(passes + max(0, MAX_TRIALS - n), max(n, MAX_TRIALS)) >= floor


def decided(passes: int, n: int, cfg) -> bool:
    """Whether no more trial is given a skill with these counts: retired (failures > MAX_FAILURES), eligible,
    MAX_TRIALS given, or the floor out of reach (the last two leave it proposed)."""
    if n >= MAX_TRIALS or n - passes > MAX_FAILURES:
        return True
    return (n >= cfg.trial_variants and wilson_lower(passes, n) >= cfg.promotion_floor) \
        or not reachable(passes, n, cfg.promotion_floor)


def needed(floor: float, variants: int) -> int:
    """The fewest trials that can make a skill eligible: the fewest n >= `variants` for which n passes of n reach
    `floor` (MAX_TRIALS at most). With the defaults (0.80, 5) that is 16 (the evidence's `needed`)."""
    for n in range(max(1, int(variants)), MAX_TRIALS + 1):
        if wilson_lower(n, n) >= floor:
            return n
    return MAX_TRIALS


# ---- replay ----------------------------------------------------------------------------------------------------------

def replay(db, body: dict, episode_id: str) -> tuple[bool, int | None, dict]:
    """(passed, failed step, figures) of one replay trial (see the module docstring)."""
    ep = record.episode(db, episode_id)
    found = skills.material(db, ep) if ep is not None else None
    bound = skills.bindings(body, found["plan"]) if found is not None else None
    if bound is None:
        return False, None, {"usable": 0}
    try:
        steps = skills.bind_steps(body, bound)
        post = skills.bind_all(body["post"], bound)
    except pr.PredicateError:
        return False, None, {"usable": 0}
    rows = found["steps"]
    for k, step in enumerate(steps, 1):
        if k > len(rows):
            return False, k, {"steps": len(steps), "reached": k - 1}
        row = rows[k - 1]
        before, after = skills.seen(db, row["before_digest"]), skills.seen(db, row["after_digest"])
        ok, h = skills.resolve(step["target"], before) if before is not None else (False, None)
        if not ok or h != row["target"] or (row["level"], row["op"]) != (step["level"], step["op"]):
            return False, k, {"steps": len(steps), "reached": k - 1, "grounding": 0}
        if any(verify.evaluate(p, before, after) != "pass" for p in step["expect"]):
            return False, k, {"steps": len(steps), "reached": k - 1, "expect": 0}
    final = skills.seen(db, ep["final_digest"])
    if any(verify.evaluate(p, None, final) != "pass" for p in post):
        return False, len(steps), {"steps": len(steps), "reached": len(steps), "post": 0}
    return True, None, {"steps": len(steps), "reached": len(steps)}


# ---- sandbox ---------------------------------------------------------------------------------------------------------

def _bases(db, body: dict) -> list[dict]:
    out = []
    for episode_id in list(body["held"]) + list(body["sources"]):
        ep = record.episode(db, episode_id)
        found = skills.material(db, ep) if ep is not None else None
        summary = record.percept_summary(db, found["initial"]) if found is not None else None
        files = ((summary or {}).get("facts") or {}).get("files")
        if found is not None and isinstance(files, dict) and not summary.get("cut"):
            out.append(dict(found, files=files))
    return out


def _renamed(path: str, renames: dict) -> str:
    for old, new in renames.items():
        if path == old or path.startswith(old + "/"):
            return new + path[len(old):]
    return path


def variant(body: dict, digest: str, base: dict, v: int, first: int) -> tuple[dict, dict]:
    """(plan, listing) of variant `v`: the base episode's own for v < `first`, else each path parameter renamed with a
    token of sha256(digest:v:name) (the whole of that value, wherever the plan's parameters hold it), and what the
    skill should NOT depend on moved (`distract`, lane N18)."""
    plan, files = copy.deepcopy(base["plan"]), dict(base["files"])
    if v < first:
        return plan, files
    renames = {}
    for p in body["params"]:
        old = base["params"].get((p["i"], p["key"]))
        if p["type"] != "path" or not old:
            continue
        token = hashlib.sha256(f"{digest}:{v}:{p['name']}".encode("utf-8")).hexdigest()[:4]
        head, tail = posixpath.split(old)
        renames[old] = posixpath.join(head, f"{token}-{tail}") if tail else old
    ordered = dict(sorted(renames.items(), key=lambda kv: -len(kv[0])))
    for it in plan["intentions"]:
        it["parameters"] = {k: (_swap(val, ordered) if isinstance(val, str) else val)
                            for k, val in (it.get("parameters") or {}).items()}
    named = {_swap(val, ordered) for (i, key), val in base["params"].items()
             if any(p["i"] == i and p["key"] == key and p["type"] == "path" for p in body["params"])}
    names, contains = _literals(body)
    return plan, distract({_renamed(rel, ordered): kind for rel, kind in files.items()}, named | names, contains,
                          f"{digest}:{v}")


def _literals(body: dict) -> tuple[set, set]:
    """The literal names and paths a body names (no placeholder), and its literal `name_contains` parts: what its
    variants keep in place."""
    names, contains = set(), set()

    def walk(value):
        if isinstance(value, dict):
            for key, item in value.items():
                if isinstance(item, str) and "{" not in item and key in ("name", "path"):
                    names.add(item)
                elif isinstance(item, str) and "{" not in item and key == "name_contains":
                    contains.add(item)
                else:
                    walk(item)
        elif isinstance(value, list):
            for item in value:
                walk(item)
    walk([body.get("pre"), body.get("steps"), body.get("post")])
    return names, contains


def distract(files: dict, keep: set, contains: set, seed: str) -> dict:
    """The listing with what a skill should not depend on moved (lane N18), deterministically from `seed`: every other
    file (not a kept path, inside or around one, nor holding a kept `name_contains` part) is renamed with a token
    prefix or not (its NAME, and so its place in the sorted order), one of them may be left out and up to two new
    files are added in the root and in each kept path's folder, sorting before or after (the COUNT and ORDER around
    the target). A skill that picks its target by position or by another file's name fails here; one bound to its
    parameters does not notice."""
    def kept(rel: str) -> bool:
        return any(rel == k or rel.startswith(k.rstrip("/") + "/") or k.startswith(rel + "/") for k in keep if k) \
            or any(c in rel for c in contains if c)

    def token(*parts) -> str:
        return hashlib.sha256(":".join((seed, *parts)).encode("utf-8")).hexdigest()

    others = sorted(rel for rel, kind in files.items() if kind not in ("dir", "link") and not kept(rel))
    out = {rel: kind for rel, kind in files.items() if rel not in others}
    t = token("count")
    dropped = others[int(t[:4], 16) % len(others)] if others and int(t[4], 16) % 2 else None
    for rel in others:
        if rel == dropped:
            continue
        t = token("name", rel)
        head, tail = posixpath.split(rel)
        new = posixpath.join(head, f"{t[:3]}-{tail}") if int(t[3], 16) % 2 else rel
        out[new if new not in out else rel] = files[rel]
    for folder in sorted({posixpath.dirname(k) for k in keep if k} | {""}):
        if folder and files.get(folder) != "dir":
            continue
        t = token("add", folder)
        for n, prefix in enumerate(["0"] * (int(t[0], 16) % 3) + ["zz"] * (int(t[1], 16) % 3)):
            new = posixpath.join(folder, f"{prefix}{t[2 + 4 * n:6 + 4 * n]}.txt")
            if new not in out and not kept(new):
                out[new] = "0" * 64
    return out


def _swap(value: str, renames: dict) -> str:
    for old, new in renames.items():
        if old in value:
            return value.replace(old, new)
    return value


def _build(root: str, files: dict) -> None:
    os.makedirs(root, mode=0o700)
    for rel, kind in sorted(files.items()):
        if kind == "link" or ".." in rel.split("/") or os.path.isabs(rel):
            continue
        full = os.path.join(root, rel)
        if kind == "dir":
            os.makedirs(full, exist_ok=True)
        else:
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "w", encoding="utf-8") as handle:
                handle.write(rel + "\n")


def _paths(preds) -> set:
    out = set()
    for p in preds:
        if p["p"] in pr.FILE_PREDICATES:
            parts = p["path"].split("/")
            out.update("/".join(parts[:n]) for n in range(1, len(parts) + 1))
    return out


def _value(step: dict, it: Intention):
    """The value in the form the cli level grounds (a parameter's literal), or False when it takes none here."""
    value = step["value"]
    if value is None:
        return None
    (kind, ref), = value.items()
    if kind == "param" and isinstance(it.parameters.get(ref), str):
        return it.parameters[ref]
    return False


def _run(body: dict, plan: dict, root: str, now: float) -> tuple[bool, int | None, dict]:
    started = time.monotonic()
    bound = skills.bindings(body, plan)
    if bound is None:
        return False, None, {"bound": 0}
    steps = skills.bind_steps(body, bound)
    post, pre = skills.bind_all(body["post"], bound), skills.bind_all(body["pre"], bound)
    env = environments.Environment("files", "files:trial", "home", "trial", root=root)
    provider = cli_level.CliProvider({"clock": lambda: now, "secrets": {}})
    try:
        p = provider.perceive(env)
        first = dict(p.facts.get("files") or {})
        if any(verify.evaluate(q, None, p) != "pass" for q in pre):
            return False, None, {"pre": 0}
        for k, step in enumerate(steps, 1):
            intention = plan["intentions"][step["i"]]
            it = Intention(step["i"], step["verb"], intention.get("object") or "", dict(intention.get("parameters")
                                                                                       or {}))
            ok, h = skills.resolve(step["target"], p)
            value = _value(step, it)
            op = provider.ground(it, step["how"], h, value, p) if ok and value is not False else None
            if op is None or (op.level, op.kind) != (step["level"], step["op"]):
                return False, k, {"steps": len(steps), "reached": k - 1, "grounding": 0}
            if step["value"] and "param" in step["value"] and op.value_source == "text":
                op = replace(op, value_source="param", value_ref=step["value"]["param"],
                             args=dict(op.args, content=op.value_ref))
            effect = provider.perform(op, env, stop=lambda: False)
            if effect.result != "performed":
                return False, k, {"steps": len(steps), "reached": k - 1, "performed": 0}
            after = provider.perceive(env)
            preds = list(op.predicates) + [q for q in step["expect"] if q not in op.predicates]
            files = verify.read_files(root, sorted(_paths(preds)))
            verdict = verify.verify(preds, (), p, after, channel="independent", target=op.target, op=op.kind,
                                    files=files)
            if verdict.verdict != "pass":
                return False, k, {"steps": len(steps), "reached": k - 1, "expect": 0}
            p = after
        files = verify.read_files(root, sorted(_paths(post)))
        if any(verify.evaluate(q, None, p, files=files) != "pass" for q in post):
            return False, len(steps), {"steps": len(steps), "reached": len(steps), "post": 0}
        last = dict(p.facts.get("files") or {})
        allowed = _paths(post) or _paths(q for s in steps for q in s["expect"])
        changed = {rel for rel in set(first) | set(last) if first.get(rel) != last.get(rel)}
        collateral = len(changed - allowed)
        figures = {"steps": len(steps), "reached": len(steps), "collateral": collateral,
                   "ms": int((time.monotonic() - started) * 1000)}
        return collateral == 0, (None if collateral == 0 else len(steps)), figures
    finally:
        provider.close()


def sandbox(db, row: dict, v: int, db_path, now: float, bases=None) -> str | None:
    """Run sandbox variant `v` of a skill (see the module docstring) and record it; the trial id, or None when the
    skill's place cannot be copied (not a files place, no individual file, no usable source)."""
    body = row["body"]
    if body is None or body["environment"] not in SANDBOX_ENVIRONMENTS or db_path is None:
        return None
    bases = _bases(db, body) if bases is None else bases
    if not bases:
        return None
    plan, files = variant(body, row["body_digest"], bases[v % len(bases)], v, len(bases))
    trial_id = record.new_id("trial")
    root = str(environments.nervous_dir(db_path) / TRIALS_DIR / trial_id)
    try:
        _build(root, files)
        try:
            passed, failed_step, figures = _run(body, plan, root, now)
        except pr.PredicateError:
            passed, failed_step, figures = False, None, {"bound": 0}
    finally:
        shutil.rmtree(root, ignore_errors=True)
    record.add_trial(db, row["id"], "sandbox", "sandbox", passed, failed_step, dict(figures, variant=v), now,
                     trial_id=trial_id)
    return trial_id


# ---- regression, triviality, the decision ----------------------------------------------------------------------------

def regression(db, row: dict, now: float) -> int:
    """Replay every other active skill of the class on its newest source episode, recording each on `row`; how many
    failed."""
    failed = 0
    for other in record.skills(db, state="active", env_class=row["env_class"]):
        if other["lineage"] == row["lineage"] or other["body"] is None:
            continue
        newest = next((e for e in other["body"]["sources"] if record.episode(db, e) is not None), None)
        if newest is None:
            continue
        passed, step, figures = replay(db, other["body"], newest)
        record.add_trial(db, row["id"], "regression", newest, passed, step, figures, now)
        failed += int(not passed)
    return failed


def trivial(db, body: dict) -> bool:
    """F3: whether the predicates that decide the skill pass before anything runs (see the module docstring)."""
    deciding = list(body["post"]) or list(body["steps"][-1]["expect"])
    if not deciding:
        return True
    for episode_id in list(body["sources"]) + list(body["held"]):
        ep = record.episode(db, episode_id)
        found = skills.material(db, ep) if ep is not None else None
        bound = skills.bindings(body, found["plan"]) if found is not None else None
        first = skills.seen(db, found["initial"]) if found is not None else None
        if bound is None or first is None:
            continue
        try:
            preds = skills.bind_all(deciding, bound)
        except pr.PredicateError:
            continue
        if all(verify.evaluate(p, None, first) == "pass" for p in preds):
            return True
    return False


def _subjects(db, skill_id: str) -> set:
    return {r[0] for r in db.execute("SELECT subject FROM nervous_trials WHERE skill_id=?", (skill_id,))}


def settle(db, skill_id: str, now: float, cfg=None, *, replay_only: bool = False, trivial_found: bool = False) -> dict:
    """The interval rule of the module docstring: writes the figures and moves the skill when it is decided.
    Returns {"state", "word", "evidence"}."""
    cfg = config.load(db).config if cfg is None else cfg
    with record.transaction(db):
        row = record.skill(db, skill_id)
        if row is None:
            raise NotFound(f"no skill {skill_id}")
        if row["state"] != "proposed":
            raise Conflict(f"skill {skill_id} is {row['state']}, not proposed")
        passes, n = row["trials_passed"], row["trials_passed"] + row["trials_failed"]
        lower = wilson_lower(passes, n)
        most = needed(cfg.promotion_floor, cfg.trial_variants)
        evidence = {"trials": n, "passed": passes, "lower": round(lower, 4), "regressions": row["regressions_failed"],
                    "needed": most, "variants": cfg.trial_variants, "floor": cfg.promotion_floor,
                    "replay_only": int(replay_only), "trivial": int(trivial_found)}
        record.count_skill(db, skill_id, now, lower=round(lower, 6), evidence=evidence)
        if trivial_found:
            move = ("retired", "trial_failed", "trivial")
        elif row["regressions_failed"]:
            move = ("retired", "regression_failed", "regression")
        elif row["trials_failed"] > MAX_FAILURES:
            move = ("retired", "trial_failed", "below_floor")
        elif n >= cfg.trial_variants and lower >= cfg.promotion_floor:
            move = ("eligible", "trials_passed", "eligible")
        else:
            return {"state": "proposed", "word": "insufficient", "evidence": evidence}
        record.move_skill(db, skill_id, "proposed", move[0], move[1], now)
    return {"state": move[0], "word": move[2], "evidence": evidence}


def evaluate(db, skill_id: str, now: float, *, cfg=None, db_path=None, stop=None) -> dict:
    """The trials of one proposed skill (see the module docstring), then `settle`. What lane N12 calls after
    `skills.propose` to measure how many planted skills reach `eligible`. `stop()`, asked before each sandbox trial,
    ends the sandbox trials when true (a budget spent); the skill is then settled on what was recorded."""
    cfg = config.load(db).config if cfg is None else cfg
    row = record.skill(db, skill_id)
    if row is None:
        raise NotFound(f"no skill {skill_id}")
    if row["state"] != "proposed" or row["body"] is None:
        raise Conflict(f"skill {skill_id} is {row['state']}: only a proposed skill is tried")
    body = row["body"]
    if trivial(db, body):
        return settle(db, skill_id, now, cfg, trivial_found=True)
    done = _subjects(db, skill_id)
    for episode_id in body["held"]:
        if episode_id not in done:
            passed, step, figures = replay(db, body, episode_id)
            record.add_trial(db, skill_id, "replay", episode_id, passed, step, figures, now)
    copyable = body["environment"] in SANDBOX_ENVIRONMENTS and db_path is not None
    bases = _bases(db, body) if copyable else []
    v = db.execute("SELECT count(*) FROM nervous_trials WHERE skill_id=? AND kind='sandbox'", (skill_id,)).fetchone()[0]
    while bases:
        row = record.skill(db, skill_id)
        passes, n = row["trials_passed"], row["trials_passed"] + row["trials_failed"]
        if decided(passes, n, cfg) or (stop is not None and stop()):
            break                       # decided (eligible, out of reach, or MAX_TRIALS given), or the budget ended
        sandbox(db, row, v, db_path, now, bases)
        v += 1
    if "regression" not in {r[0] for r in db.execute("SELECT kind FROM nervous_trials WHERE skill_id=?",
                                                     (skill_id,))}:
        regression(db, record.skill(db, skill_id), now)
    return settle(db, skill_id, now, cfg, replay_only=not bases)


def evaluate_due(db, now: float, *, cfg=None, db_path=None, stop=None) -> list[dict]:
    """Every proposed skill tried (what a background pass runs after `skills.induce`); `stop` as `evaluate`'s, and
    once it is true no further skill is started."""
    out = []
    for row in record.skills(db, state="proposed"):
        if stop is not None and stop():
            break
        if row["body"] is not None:
            out.append({"skill": row["id"], **evaluate(db, row["id"], now, cfg=cfg, db_path=db_path, stop=stop)})
    return out


__all__ = ["MAX_FAILURES", "MAX_TRIALS", "SANDBOX_ENVIRONMENTS", "Z", "decided", "distract", "evaluate", "evaluate_due",
           "needed", "reachable",
           "regression", "replay", "sandbox", "settle", "trivial", "variant", "wilson_lower", "wilson_upper"]
