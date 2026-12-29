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
- Lane N22 (ruling R-19): a step whose value is derived runs as the loop runs it (a move's place from the target's
  name; a write's content from its SOURCE, the target file, read in the trial's own folder, by derived.produce), with
  the words of the variant's plan as the request (`objective_of`). For a skill that computes a file's content every
  file of the variant holds generated text of the form its transform reads (`contents`: lines with duplicates in no
  order, a CSV with other columns, an INI file with the setting at another value), and past the sources each word
  parameter of a derived value gets another word: a skill that memorised an output, reads another file or picks its
  source by position fails. A skill's `post` relations are evaluated by verify.relate on the trial's own read of the
  files after the steps and before them; a variant whose post already holds before the steps fails (`trivial`).
  On replay a relation passes only when the episode's own goal stated it, bound alike, and its final check passed
  (the episode `verified`, goal channel `independent`): a stored summary holds no file text.
- `regression`: every other active skill of the same environment class replayed on its newest source episode. A
  skill composes no other in this landing (`uses` is empty), so a candidate cannot change their result: the trial
  records that they still hold.
- `check`: one case of a review of a skill in use (learn.regression_set), recorded as a `regression` trial.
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
import errno
import hashlib
import math
import os
import posixpath
import random
import shutil
import sqlite3
import time

from ..instance.errors import Conflict, NotFound
from . import compose, config, derived, environments, hygiene, methods, record, skills, verify, vocab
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
    if body.get("uses"):
        return compose.replay(db, body, episode_id)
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
    # N22: a relation cannot be read off a stored summary (no file text is kept); it passes on replay only when the
    # episode's own goal stated it, bound alike, and the episode's final check passed it on the loop's own decided
    # read-back (outcome `verified`, goal channel `independent`, R-15)
    goal = set()
    for g in found["plan"].get("goal") or ():
        try:
            goal.add(pr.dumps(pr.parse(g, literal=True)))
        except (pr.PredicateError, TypeError):
            continue
    held = ep["outcome"] == "verified" and ep["channel"] == skills.SOURCE_CHANNEL

    def passes(p) -> bool:
        if p["p"] in pr.RELATIONS:
            return held and pr.dumps(p) in goal
        return verify.evaluate(p, None, final) == "pass"
    if not all(passes(p) for p in post):
        return False, len(steps), {"steps": len(steps), "reached": len(steps), "post": 0}
    return True, None, {"steps": len(steps), "reached": len(steps)}


# ---- sandbox ---------------------------------------------------------------------------------------------------------

def _bases(db, body: dict) -> list[dict]:
    if body.get("uses"):
        return compose.bases(db, body)
    out = []
    for episode_id in list(body["held"]) + list(body["sources"]):
        ep = record.episode(db, episode_id)
        found = skills.material(db, ep) if ep is not None else None
        summary = record.percept_summary(db, found["initial"]) if found is not None else None
        files = ((summary or {}).get("facts") or {}).get("files")
        if found is not None and isinstance(files, dict) and not summary.get("cut"):
            if found["typed_derived"]:          # CONTINUAL L17 (`objective_of`)
                found["plan"]["once"] = verify.asks_once(skills._said(db, ep))
            out.append(dict(found, files=files))
    return out


def _renamed(path: str, renames: dict) -> str:
    for old, new in renames.items():
        if path == old or path.startswith(old + "/"):
            return new + path[len(old):]
    return path


# The forms a renamed name may take, each one a sound skill takes like any other (CONTINUAL, growth's hints): a trial
# records the place of its own in this list.
FLAVOURS = ("space_in_name", "unicode_name", "leading_dot", "long_name")
_FORMS = {"": "{}-{}", "space_in_name": "{} {}", "unicode_name": "{}\u00e9-{}", "leading_dot": ".{}-{}",
          "long_name": "{}" + "x" * 80 + "-{}"}


def variant(body: dict, digest: str, base: dict, v: int, first: int, flavour: str = "") -> tuple[dict, dict]:
    """(plan, listing) of variant `v`: the base episode's own for v < `first`, else each path parameter renamed with a
    token of sha256(digest:v:name) (the whole of that value, wherever the plan's parameters hold it), and what the
    skill should NOT depend on moved (`distract`, lane N18). `flavour`: the form of the new names (FLAVOURS)."""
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
        if p.get("under"):                      # (of a composite: inside a folder it makes, which is renamed too)
            head = renames[skills.bindings(body, base["plan"])[p["under"]]]
        renames[old] = posixpath.join(head, _FORMS[flavour].format(token, tail)) if tail else old
    ordered = dict(sorted(renames.items(), key=lambda kv: -len(kv[0])))
    for it in plan["intentions"]:
        it["parameters"] = {k: (_swap(val, ordered) if isinstance(val, str) else val)
                            for k, val in (it.get("parameters") or {}).items()}
    for p in _word_params(body):                # N22: the words a derived value is made of change too
        token = hashlib.sha256(f"{digest}:{v}:{p['name']}:word".encode("utf-8")).hexdigest()
        new = str(10 + int(token[:4], 16) % 990) if p["type"] == "number" else f"w{token[:5]}"
        params = plan["intentions"][p["i"]].get("parameters") or {}
        if isinstance(params.get(p["key"]), str):
            params[p["key"]] = new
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


# ---- N22: derived values in the sandbox ------------------------------------------------------------------------------
def _derived_refs(body: dict) -> list:
    return [s["value"]["derived"] for s in body.get("steps") or () if isinstance(s.get("value"), dict)
            and isinstance(s["value"].get("derived"), str)]


def _content_post(body: dict) -> list:
    """The post relations a derived content mirrors (counted, column_of, ...: the transforms' own names)."""
    return [q for q in body.get("post") or () if q.get("p") in vocab.DERIVED_CONTENT]


def _word_params(body: dict) -> list:
    """The text and number parameters a derived value's words, or the arguments of the post relation it mirrors, are
    slots of: past the sources, a variant gives each another word (`variant`), so a skill that kept the training word
    as a literal writes the wrong thing."""
    used = {name for ref in _derived_refs(body) for name in pr.PLACEHOLDER.findall(ref)}
    used |= {name for q in _content_post(body) for k, v in q.items() if k != "p" and isinstance(v, str)
             for name in pr.PLACEHOLDER.findall(v)}
    return [p for p in body.get("params") or () if p["name"] in used and p["type"] in ("text", "number")]


def objective_of(plan: dict) -> str:
    """The words a trial's derived values and relations may use: the variant plan's own parameters (each was copied
    from the request it was made for, intent.check_plan, and changed with the variant), and, for a typed lesson whose
    write was kept as derived (CONTINUAL L17), the words of its request that ask for each line once (`once`): verify.relate
    asks the request for them, and no parameter holds them."""
    return " ".join([v for it in plan.get("intentions") or () for v in (it.get("parameters") or {}).values()
                     if isinstance(v, str)] + ([plan["once"]] if plan.get("once") else []))


_TOKENS = ("alpha", "beta", "gamma", "delta", "omega", "kappa", "sigma", "theta", "lambda", "zeta")


def contents(body: dict, plan: dict, files: dict, seed: str) -> dict:
    """rel -> the text of every file of a variant whose skill computes a file's content (a derived content step),
    generated from `seed` and the file's name in the form the transform reads (lines with duplicates in no order, a
    CSV whose wanted column sits among other columns, an INI file with the setting at another value or absent), so
    a skill that memorised an output, reads another file or picks its source by position writes the wrong thing.
    Empty for any other skill (each file then holds its own path, as before). The form and the words come from the
    post relation the content mirrors when the skill states one (what it is checked against, not what its own step
    says), else from the step's derived value."""
    bound = skills.bindings(body, plan)
    found = None
    for q in _content_post(body):
        try:
            q = pr.bind(q, bound or {})
        except pr.PredicateError:
            continue
        found = (q["p"], tuple(q.get(a) for a in vocab.DERIVED_CONTENT_ARGS.get(q["p"], ())))
        break
    for ref in _derived_refs(body) if found is None else ():
        try:
            found = derived.parse_content(skills._fill(ref, bound or {}))
        except pr.PredicateError:
            found = None
        if found is not None:
            break
    if found is None:
        return {}
    transform, words = found
    out = {}
    for rel, kind in sorted(files.items()):
        if kind in ("dir", "link"):
            continue
        rng = random.Random(int(hashlib.sha256(f"{seed}:{rel}:content".encode("utf-8")).hexdigest()[:16], 16))
        out[rel] = _generated(transform, words, rng)
    return out | compose.contents(body, plan, files, seed) if body.get("uses") else out


def _generated(transform: str, words, rng) -> str:
    if transform in ("sorted_unique", "counted"):
        pool = [f"{rng.choice(_TOKENS)} {rng.randrange(100)}" for _ in range(rng.randrange(3, 7))]
        lines = [rng.choice(pool) for _ in range(rng.randrange(6, 14))]
        lines += [lines[0], lines[-1]]                                   # duplicates, always
        if transform == "counted":
            lines = [f"{line} {words[0]}" if rng.random() < 0.4 else line for line in lines]
            lines.append(f"{rng.choice(_TOKENS)} {words[0]}")             # at least one line holds the word
        rng.shuffle(lines)
        if lines == sorted(lines):
            lines.reverse()
        return "\n".join(lines) + "\n"
    if transform in ("column_of", "rows_as_json"):
        column = words[0] if words else rng.choice(_TOKENS)
        header = [column] + rng.sample([t for t in _TOKENS if t != column], rng.randrange(1, 4))
        rng.shuffle(header)
        rows = [[f"{h[:2]}{rng.randrange(1000)}" for h in header] for _ in range(rng.randrange(2, 7))]
        return "\n".join(",".join(r) for r in [header] + rows) + "\n"
    section, key, value = words
    other = [f"[{rng.choice(_TOKENS)}]", f"{rng.choice(_TOKENS)} = {rng.randrange(100)}"]
    mine = [f"[{section}]", f"{rng.choice(_TOKENS)} = {rng.randrange(100)}"]
    if rng.random() < 0.7:
        mine.insert(rng.randrange(1, len(mine) + 1), f"{key} = {value}-old{rng.randrange(100)}")
    blocks = [other, mine]
    rng.shuffle(blocks)
    return "\n".join(line for block in blocks for line in block + [""])


def _derive_step(step: dict, it: Intention, h, p, root: str, objective: str):
    """(intention, target, value, content) to ground a derived step in the sandbox, or None when it cannot be: the
    same rules as the loop's (`Loop.derive`, `Loop.derive_content`) on the trial's own copy (an in-process read of
    the source in the sandbox folder; nothing of the owner's is read)."""
    ref = step["value"]["derived"]
    e = p.entity(h) if h is not None else None
    if e is None or not e.name or h in (p.flags.get("injection") or ()):
        return None
    found = derived.parse_content(ref)
    if found is None:
        to = derived.derive(ref, e.name, objective) if step["how"] == "move" else None
        return None if to is None else (replace(it, parameters=dict(it.parameters, to=to)), h, None, None)
    if step["how"] != "write" or e.role != "file" or not derived.content_said(*found, objective):
        return None
    read = verify.read_files(root, [e.name]).get(e.name)
    if not isinstance(read, dict) or read.get("text") is None or (read.get("size") or 0) > derived.MAX_SOURCE \
            or hygiene.flagged(read["text"]):
        return None
    content = derived.produce(*found, read["text"])
    if content is None or len(content.encode("utf-8")) > derived.MAX_OUTPUT:
        return None
    return it, None, content, content


def _build(root: str, files: dict, texts: dict | None = None) -> None:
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
                handle.write((texts or {}).get(rel, rel + "\n"))


def _paths(preds, listing: dict | None = None, objective: str = "") -> set:
    """Every path (and each of its folders) the file predicates of `preds` name, and (N22) the paths each relation
    reads after the acts."""
    named = []
    for p in preds:
        if p["p"] in pr.FILE_PREDICATES:
            named.append(p["path"])
        elif p["p"] in pr.RELATIONS:
            named += sorted(verify.relation_paths(p, listing, objective)[0])
    out = set()
    for path in named:
        parts = path.split("/")
        out.update("/".join(parts[:n]) for n in range(1, len(parts) + 1))
    return out


def _post(post, p, root: str, base, first: dict, objective: str) -> list:
    """The verdicts of a skill's post on the sandbox now: the plain predicates on a fresh look and an independent read
    of the files, the relations by verify.relate on that read and the reading before the steps (N22)."""
    files = verify.read_files(root, sorted(_paths(post, first, objective)))
    now = verify.Reads(files)
    return [verify.relate(q, now, base, first=first, objective=objective)[0] if q["p"] in pr.RELATIONS
            else verify.evaluate(q, None, p, files=files) for q in post]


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
    objective = objective_of(plan)
    env = environments.Environment("files", "files:trial", "home", "trial", root=root)
    provider = cli_level.CliProvider({"clock": lambda: now, "secrets": {}})
    try:
        p = provider.perceive(env)
        first = dict(p.facts.get("files") or {})
        if any(verify.evaluate(q, None, p) != "pass" for q in pre):
            return False, None, {"pre": 0}
        # N22: the reading the relations compare with, before any step; and F3 for this variant: a post that already
        # holds before the steps run proves nothing about them
        before = sorted({q for g in post if g["p"] in pr.RELATIONS
                         for q in verify.relation_paths(g, first, objective)[1]})
        base = verify.Reads(verify.read_files(root, before)) if before else None
        if post and all(v == "pass" for v in _post(post, p, root, base, first, objective)):
            return False, None, {"trivial": 1}
        parts = compose.parts(body, post)       # of a composite: each component is held to its own checks, too
        for k, step in enumerate(steps, 1):
            if any(k == start and all(v == "pass" for v in _post(own, p, root, base, first, objective))
                   for start, _end, own in parts):
                return False, k, {"steps": len(steps), "reached": k - 1, "trivial": 1}
            intention = plan["intentions"][step["i"]]
            it = Intention(step["i"], step["verb"], intention.get("object") or "", dict(intention.get("parameters")
                                                                                       or {}))
            ok, h = skills.resolve(step["target"], p)
            target, content = h, None
            if step["value"] and "derived" in step["value"]:
                found = _derive_step(step, it, h, p, root, objective) if ok else None
                if found is None:
                    return False, k, {"steps": len(steps), "reached": k - 1, "grounding": 0}
                it, target, value, content = found
            else:
                value = _value(step, it)
            op = provider.ground(it, step["how"], target, value, p) if ok and value is not False else None
            if op is None or (op.level, op.kind) != (step["level"], step["op"]):
                return False, k, {"steps": len(steps), "reached": k - 1, "grounding": 0}
            if step["value"] and "derived" in step["value"]:
                op = replace(op, value_source="derived", value_ref=step["value"]["derived"],
                             **({"target": h, "args": dict(op.args, content=content)} if content is not None else {}))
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
            for n, (_start, end, own) in enumerate(parts):
                if k == end and any(v != "pass" for v in _post(own, p, root, base, first, objective)):
                    return False, k, {"steps": len(steps), "reached": k, "components": n, "post": 0}
        if any(v != "pass" for v in _post(post, p, root, base, first, objective)):
            return False, len(steps), {"steps": len(steps), "reached": len(steps), "post": 0}
        last = dict(p.facts.get("files") or {})
        allowed = _paths(post, first, objective) or _paths(q for s in steps for q in s["expect"])
        changed = {rel for rel in set(first) | set(last) if first.get(rel) != last.get(rel)}
        collateral = len(changed - allowed)
        figures = {"steps": len(steps), "reached": len(steps), "collateral": collateral,
                   "ms": int((time.monotonic() - started) * 1000), **({"components": len(parts)} if parts else {})}
        return collateral == 0, (None if collateral == 0 else len(steps)), figures
    finally:
        provider.close()


def sandbox_id(skill_id: str, v: int) -> str:
    """The id of a skill's sandbox variant: one variant is recorded, and counted, once, whoever runs it."""
    return "nt_" + hashlib.sha256(f"{skill_id}:sandbox:{v}".encode("utf-8")).hexdigest()[:32]


def _guarded(guard, operations: int):
    return None if guard is None else lambda db: guard(db, operations)


def _on_a_copy(row: dict, v: int, db_path, now: float, bases: list[dict], flavour: str) -> tuple:
    """(passed, failed step, figures) of variant `v` on a fresh folder, which is deleted after."""
    body = row["body"]
    plan, files = variant(body, row["body_digest"], bases[v % len(bases)], v, len(bases), flavour)
    texts = contents(body, plan, files, f"{row['body_digest']}:{v}")
    # (a folder of its own: another worker may be trying the same variant, or a killed one have left its folder)
    root = str(environments.nervous_dir(db_path) / TRIALS_DIR / record.new_id("trial"))
    return _run_in(root, body, plan, files, texts, now)


def _run_in(root: str, body: dict, plan: dict, files: dict, texts: dict, now: float) -> tuple:
    """`_run` in a folder made for it and deleted after. A place that cannot be laid out, because a name is longer than the
    file system holds, is a trial that failed."""
    try:
        try:
            _build(root, files, texts)
        except OSError as error:
            if error.errno != errno.ENAMETOOLONG:
                raise
            return False, None, {"pre": 0}
        return _run(body, plan, root, now)
    except pr.PredicateError:
        return False, None, {"bound": 0}
    finally:
        shutil.rmtree(root, ignore_errors=True)


def rehearse(db, row: dict, v: int, db_path, now: float, rule: str = "seeded") -> bool:
    """Whether variant `v` passes, tried as `evaluate` would with `rule`, and recorded nowhere. False where nothing can be
    tried."""
    if row["body"] is None or not _copyable(row["body"], db_path):
        return False
    bases = _placed(db, row, _bases(db, row["body"]), rule)
    if not bases:
        return False
    return _on_a_copy(row, v, db_path, now, bases, _flavour(methods.forms(FLAVOURS, (), rule), v - len(bases)))[0]


def _flavour(flavours, renamed: int) -> str:
    """The form of name of the n-th renamed variant."""
    return flavours[renamed] if 0 <= renamed < len(flavours) else ""


def sandbox(db, row: dict, v: int, db_path, now: float, bases=None, guard=None, flavour: str = "") -> str | None:
    """Run sandbox variant `v` of a skill (see the module docstring) and record it; the trial id, or None when the
    skill's place cannot be copied (not a files place, no individual file, no usable source). `guard(db, operations)`
    is asked in the transaction that records the trial; what it raises leaves nothing recorded."""
    body = row["body"]
    if body is None or body["environment"] not in SANDBOX_ENVIRONMENTS or db_path is None:
        return None
    bases = _bases(db, body) if bases is None else bases
    if not bases:
        return None
    base, trial_id = bases[v % len(bases)], sandbox_id(row["id"], v)
    passed, failed_step, figures = _on_a_copy(row, v, db_path, now, bases, flavour)
    try:
        record.add_trial(db, row["id"], "sandbox", "sandbox", passed, failed_step, dict(
            figures, variant=v, **({"flavour": FLAVOURS.index(flavour)} if flavour else {}),
            **({"base": base["place"]} if "place" in base else {})), now,
                         trial_id=trial_id, guard=_guarded(guard, len(body["steps"])))
    except sqlite3.IntegrityError:
        if db.execute("SELECT 1 FROM nervous_trials WHERE id=?", (trial_id,)).fetchone() is None:
            raise                                           # (else another worker recorded this variant first)
    return trial_id


# ---- regression, triviality, the decision ----------------------------------------------------------------------------

def regression(db, row: dict, now: float, guard=None) -> int:
    """Replay every other active skill of the class on its newest source episode, recording them on `row` in one write
    (all or, for a worker that dies or lost its lease, none); how many failed."""
    ran = []
    for other in record.skills(db, state="active", env_class=row["env_class"]):
        if other["lineage"] == row["lineage"] or other["body"] is None:
            continue
        newest = next((e for e in other["body"]["sources"] if record.episode(db, e) is not None), None)
        if newest is None:
            continue
        ran.append((newest, *replay(db, other["body"], newest)))
    if ran:
        with record.transaction(db):
            for newest, passed, step, figures in ran:
                record.add_trial(db, row["id"], "regression", newest, passed, step, figures, now,
                                 guard=_guarded(guard, 0))
    return sum(not passed for _newest, passed, *_ in ran)


# ---- a review's cases (CONTINUAL, spec 8.4; learn.regression_set) ------------------------------------------------------

def _copyable(body: dict, db_path) -> bool:
    return body["environment"] in SANDBOX_ENVIRONMENTS and db_path is not None


def usable(db, body: dict, episode_id: str, *, copied: bool = False) -> bool:
    """Whether a body can be tried on an episode: its record is whole and its plan binds the body. `copied`: only where a
    copy of the place is made; elsewhere a replay asks for the body's own steps, which a task the model did has not."""
    ep = record.episode(db, episode_id)
    found = skills.material(db, ep) if ep is not None else None
    if found is None or [it.get("verb") for it in found["plan"]["intentions"]] != body["verbs"] \
            or skills.bindings(body, found["plan"]) is None:
        return False
    if body["environment"] in SANDBOX_ENVIRONMENTS:
        return bool(_bases(db, {"held": [], "sources": [episode_id]}))
    return not copied


def takes(db, body: dict, row: dict, episode_id: str) -> bool:
    """Whether a skill would now take the request of an episode, by its plan or by its goal, whatever its state."""
    ep = record.episode(db, episode_id)
    plan, percept = skills._plan_of(db, ep["task_id"]), skills.seen(db, ep["initial_digest"])
    if plan is None or percept is None or ep["env_class"] != body["env_class"]:
        return False
    plan = dict(plan, objective=skills._said(db, ep))
    ways = skills.goal_bindings(body, plan.get("goal") or [])
    if [it.get("verb") for it in plan["intentions"]] == body["verbs"]:
        ways.append(skills.bindings(body, plan))
    sources = skills.told(db, body)
    return any(skills._applies(row, body, ep["environment"], percept, plan, bound, None)
               and skills._of_kind(body, sources, plan.get("goal") or (), bound)
               and skills._worded(body, sources, plan["objective"], bound) and skills._shaped(body, sources, bound, percept)
               for bound in ways if bound is not None)


def case_id(review_id: str, case: dict) -> str:
    """The id of a review's case: tried and recorded once, however often the review is taken up."""
    way = f":{case['way']}" if "way" in case else ""
    return "nt_" + hashlib.sha256(f"{review_id}:{case['kind']}:{case['digest']}:{case['episode']}{way}".encode("utf-8")
                                  ).hexdigest()[:32]


def check(db, row: dict, case: dict, trial_id: str, db_path, now: float, guard=None) -> bool:
    """Try one case of a review and record it as a `regression` trial of the skill `row`: on a copy of the episode's own
    place, or of the case's own `base`, where one can be made (its steps are asked of `guard`), else by replay; a `quiet`
    case passes when the skill would not take the request."""
    body, episode_id, operations = case["body"], case["episode"], 0
    if case["expect"] == "quiet":
        passed, failed_step, figures = not takes(db, body, row, episode_id), None, {"quiet": 1}
    elif not _copyable(body, db_path):
        passed, failed_step, figures = replay(db, body, episode_id)
    else:
        base = case.get("base") or _bases(db, {"held": [], "sources": [episode_id]})[0]
        operations = len(body["steps"])
        root = str(environments.nervous_dir(db_path) / TRIALS_DIR / record.new_id("trial"))
        try:
            texts = contents(body, base["plan"], base["files"], f"{case['digest']}:{episode_id}")
            passed, failed_step, figures = _run_in(root, body, base["plan"], base["files"], texts, now)
        except pr.PredicateError:
            passed, failed_step, figures = False, None, {"bound": 0}
    record.add_trial(db, row["id"], "regression", episode_id, passed, failed_step, figures, now, trial_id=trial_id,
                     guard=_guarded(guard, operations))
    return passed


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


def settle(db, skill_id: str, now: float, cfg=None, *, replay_only: bool = False, trivial_found: bool = False,
           guard=None) -> dict:
    """The interval rule of the module docstring: writes the figures and moves the skill when it is decided.
    Returns {"state", "word", "evidence"}."""
    cfg = config.load(db).config if cfg is None else cfg
    with record.transaction(db):
        if guard is not None:
            guard(db, 0)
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


def _placed(db, row: dict, bases: list[dict], rule: str) -> list[dict]:
    """The starting places in the order the trials take them; `place`: which one it was, where a rule moved them."""
    corrected = [_put_right(db, row, base["id"]) if "id" in base else False for base in bases]
    order = methods.bases(range(len(bases)), corrected, rule)
    return bases if order == list(range(len(bases))) else [dict(bases[n], place=n) for n in order]


def _put_right(db, row: dict, episode_id: str) -> bool:
    """Whether the request of the class just before this lesson had failed."""
    before = db.execute("SELECT outcome FROM nervous_episodes WHERE intent_class=? AND env_class=? AND device='home' AND "
                        "finished_at<(SELECT started_at FROM nervous_episodes WHERE id=?) ORDER BY finished_at DESC, "
                        "rowid DESC LIMIT 1", (row["intent_class"], row["env_class"], episode_id)).fetchone()
    return before is not None and before[0] in ("failed", "unverified", "exhausted")


def evaluate(db, skill_id: str, now: float, *, cfg=None, db_path=None, stop=None, guard=None,
             flavours=(), rule: str = "seeded") -> dict:
    """The trials of one proposed skill (see the module docstring), then `settle`. What lane N12 calls after
    `skills.propose` to measure how many planted skills reach `eligible`. `stop()`, asked before each sandbox trial,
    ends the sandbox trials when true (a budget spent); the skill is then settled on what was recorded. `guard(db,
    operations)`: asked in every transaction that writes, with the operations of the sandbox trial it records, else 0.
    `flavours`: those of FLAVOURS the first renamed variants take, one each; `rule` (methods.VARIANTS):
    which of them, and which lesson's place, come first. Neither changes how many trials there are nor what decides."""
    flavours = methods.forms(FLAVOURS, flavours, rule)
    cfg = config.load(db).config if cfg is None else cfg
    row = record.skill(db, skill_id)
    if row is None:
        raise NotFound(f"no skill {skill_id}")
    if row["state"] != "proposed" or row["body"] is None:
        raise Conflict(f"skill {skill_id} is {row['state']}: only a proposed skill is tried")
    body = row["body"]
    if trivial(db, body):
        return settle(db, skill_id, now, cfg, trivial_found=True, guard=guard)
    done = _subjects(db, skill_id)
    for episode_id in body["held"]:
        if episode_id not in done:
            passed, step, figures = replay(db, body, episode_id)
            record.add_trial(db, skill_id, "replay", episode_id, passed, step, figures, now, guard=_guarded(guard, 0))
    copyable = body["environment"] in SANDBOX_ENVIRONMENTS and db_path is not None
    bases = _placed(db, row, _bases(db, body), rule) if copyable else []
    v = db.execute("SELECT count(*) FROM nervous_trials WHERE skill_id=? AND kind='sandbox'", (skill_id,)).fetchone()[0]
    while bases:
        row = record.skill(db, skill_id)
        passes, n = row["trials_passed"], row["trials_passed"] + row["trials_failed"]
        if decided(passes, n, cfg) or (stop is not None and stop()):
            break                       # decided (eligible, out of reach, or MAX_TRIALS given), or the budget ended
        flavour = _flavour(flavours, v - len(bases))
        sandbox(db, row, v, db_path, now, bases, guard, **({"flavour": flavour} if flavour else {}))
        v += 1
    if "regression" not in {r[0] for r in db.execute("SELECT kind FROM nervous_trials WHERE skill_id=?",
                                                     (skill_id,))}:
        regression(db, record.skill(db, skill_id), now, guard)
    return settle(db, skill_id, now, cfg, replay_only=not bases, guard=guard)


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


__all__ = ["MAX_FAILURES", "MAX_TRIALS", "SANDBOX_ENVIRONMENTS", "Z", "case_id", "check", "contents", "decided", "distract", "evaluate",
           "evaluate_due", "needed", "objective_of", "reachable",
           "regression", "rehearse", "replay", "sandbox", "settle", "takes", "trivial", "usable", "variant", "wilson_lower", "wilson_upper"]
