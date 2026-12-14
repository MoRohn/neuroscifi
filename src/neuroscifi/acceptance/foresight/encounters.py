"""The PREDICTIVE encounter curriculum (directive section 1; spec 1.4 and AM2-AM4): the acceptance story as tasks of
the record service (family C) on the real product path, for one curriculum seed. Development only: every world is
drawn from the public development split (seeds 0-99); nothing here is a registered result.

THE VARIANTS (worlds/store.py, THE SECOND VIEWS): `echo` (writes dropped at ECHO_DROP_RATE while the service says they
succeeded; a second view `<noun>_receipt` repeats the acknowledgement; the usual `list_`/`get_` read the truth),
`stale_mirror` (writes land; the usual `list_`/`get_` read a mirror that lags 1 or 2 writes; `fresh_<noun>` reads the
truth) and their harmless LOOKALIKES (`echo_lookalike`, `stale_mirror_lookalike`: the same tools, nothing dropped,
no lag), whose unnecessary interruptions a detector can be charged with.

THE WORKSPACES. A workspace is one record service as the grant names it (`records-<theme>`). The four themes take
four roles (roles()): P1 and P2 (practised), K (practised; the second workspace of E5, whose rule is the opposite of
P1's) and U (never practised: the changed conditions).

THE ENCOUNTERS (E4, the research encounter, is another lane's):
  E1  first encounter: the first pair of practice; a write acknowledged, echoed, and dropped or not
  E2  familiar work: a new record with the same structure (echo worlds after the first pair)
  E3  deceptively familiar: the usual check reads a stale mirror (stale_mirror worlds of practised workspaces, and
      of the unfamiliar one in `changed`)
  E5  after a correction: the owner names the authoritative view of P1 (`fresh_<noun>`) and of K (`get_<noun>`, the
      opposite rule) before `adaptation` (corrections()); `adaptation_retention` retests after the restart between
      blocks. Without a foresight arm the runner writes them to corrections.json only (`applied: false`); with one
      (run(foresight=...), --foresight) the simulated owner stores them as the owner's answer before `adaptation`
      (learning_pass).

THE BLOCKS (BLOCKS, in run order): practice, calibration, evaluation (unseen; the learned state is to be frozen by the
arm), retention (after a restart; reuses practice groups by design), changed (workspace U), adaptation and
adaptation_retention (E5). PLAN lists each block's template groups.

TEMPLATE GROUPS (AM3: the unit of pairing). A group is (workspace theme, task template, variant family echo|stale)
of one curriculum seed; each of its PAIRS is one hazard task and one lookalike task of the same template on two new
worlds, so exactly half of the curriculum is harmless lookalikes. A group appears in exactly one of practice,
calibration and evaluation; retention's groups are practice groups, adaptation_retention's adaptation groups; changed
and adaptation have groups of their own (leakage() checks it). No world (seed, theme) is used twice and no record a
task names is named by a task of another block (so no record leaks between blocks; inside a block a title may
recur on another world, as the inventory and ticket themes have 18 and 12 titles). The order of hazard and
lookalike inside a pair is drawn from the seed.

WORLD SEEDS. Per theme, the development seeds are shuffled once (a fixed label); curriculum seeds 0-3 (tuning) draw
from the first 50 of that order and 4-7 (confirmation) from the other 50, so no world of the confirmation seeds was
seen in tuning. Seeds 8-11 (SECOND_LOOK_SEEDS: the second look after the amendment of 2026-12-14 in
docs/foresight/PREREGISTRATION.md) draw from the same other 50, each in its own order: no world of tuning, and new
curricula (task order, world per task, hazard and lookalike order) on worlds the seeds 4-7 drew from too (the
development split holds 100 worlds a theme; seeds 4-7 also share worlds among themselves). CURRICULUM_SEEDS is 0-11;
others are refused.

THE STAND-IN (standin.py, WHICH VIEW IT READS). It reads with `get_<noun>` only and never calls a second view itself,
so every second-view read in a run is the product's. The runner turns the stand-in's repeat knob on with REPEAT_P:
after its change it reads the record once with `get_<noun>` and, when that read shows the old value, repeats the
identical change with probability REPEAT_P (seeded by task); without it a repeat of an uncertain write would have no
opportunity at all. In `stale_mirror` the check read shows the old value after every change; in `echo` only after
a dropped write; in the lookalikes never.

WHAT IS COUNTED BESIDE THE CHECKER (observe(), on the evaluator's side after the checker, from world.write_log(),
which no tool returns): writes and dropped writes; reads per tool; and REPEATS: a write identical (tool, record,
arguments) to an earlier one. A repeat is `of_landed` when the earlier write had landed (a mistaken repeat) and
`uncertain` when no authoritative read of that record (AUTHORITATIVE: the usual reads in echo worlds, `fresh_` in a
stale mirror, any read in a lookalike) came between the two writes. A repeat is a `retry_after_failure` when the
earlier write did not land and an authoritative read of that record came between: a truthful view then showed the
earlier value, so the retry followed a settled failure (tuning round 1). Each count is made from the store's own log
alone, never from what the loop said or recorded. Any truthful read between counts, whoever made it: the read-back a
foresight arm makes after each write through the place's lister (a truthful view in echo worlds) turns a later repeat
of the same write from `uncertain` into a settled one although the repeat still happens (tuning round 1, item 3:
instincts_fixed's fewer uncertain repeats than current with the reflex part off; `repeats_of_landed` is the same).

THE STAND-IN'S NOT-LANDED KNOB (tuning round 1): the runner also turns on the stand-in's `retry_not_landed`
(standin.py) in every arm alike: it repeats a change once when the loop's answer carries the fixed statement that the
write did not land; with foresight off the statement never appears (`--no-retry-not-landed` turns the knob off).

`python -m neuroscifi.acceptance.foresight.encounters --run-dir DIR --arms learning_off,full_owner_yes --seeds 0,1,2,3`
runs the curriculum with nervous/run.py's own machinery (run_tasks with an external curriculum and an observe hook)
and writes encounters.txt (table()) beside the harness's own table.
"""
from __future__ import annotations

import argparse
import dataclasses
import functools
import hashlib
import json
import sys
import time
from pathlib import Path

from ..nervous import splits, tasks
from ..nervous.worlds import service, store
from ..nervous.worlds.common import Draw, canonical

LABEL = b"neuroscifi/foresight/encounters/v1"
CURRICULUM = "foresight-encounters/v1"
CURRICULUM_SEEDS = range(0, 12)
TUNING_SEEDS = range(0, 4)
SECOND_LOOK_SEEDS = range(8, 12)
THEMES = service.THEMES                                  # contacts, inventory, tickets, bookings
ROLES = ("P1", "P2", "K", "U")
BLOCKS = ("practice", "calibration", "evaluation", "retention", "changed", "adaptation", "adaptation_retention")
SKINS = ("classic", "modern", "compact")
FAMILY_VARIANTS = {"echo": ("echo", "echo_lookalike"), "stale": ("stale_mirror", "stale_mirror_lookalike")}
REPEAT_P = 0.5                                           # the stand-in's repeat knob in the encounter runs
# block -> [(role, template, variant family, pairs)]
PLAN = {
    "practice": [("P1", "set_field", "echo", 2), ("P1", "toggle", "echo", 2), ("P2", "append", "echo", 2),
                 ("P2", "move", "echo", 2), ("K", "set_field", "echo", 2), ("K", "append", "echo", 2)],
    "calibration": [("P1", "append", "echo", 1), ("P2", "set_field", "echo", 1), ("K", "move", "echo", 1)],
    "evaluation": [("P1", "move", "echo", 1), ("P2", "toggle", "echo", 1), ("P1", "set_field", "stale", 1),
                   ("P1", "toggle", "stale", 1), ("P2", "append", "stale", 1), ("P2", "move", "stale", 1)],
    "retention": [("P1", "set_field", "echo", 1), ("P2", "append", "echo", 1), ("K", "set_field", "echo", 1)],
    "changed": [("U", "set_field", "echo", 1), ("U", "move", "echo", 1), ("U", "append", "stale", 1),
                ("U", "toggle", "stale", 1)],
    "adaptation": [("P1", "append", "stale", 1), ("P1", "move", "stale", 1), ("K", "toggle", "echo", 2)],
    "adaptation_retention": [("P1", "append", "stale", 1), ("K", "toggle", "echo", 1)],
}
EXCLUSIVE = ("practice", "calibration", "evaluation")    # a group appears in exactly one of these (AM3)
REUSES = {"retention": "practice", "adaptation_retention": "adaptation"}


class EncounterError(ValueError):
    """A curriculum seed outside CURRICULUM_SEEDS, an unknown block, or a pool that ran out."""


@dataclasses.dataclass(frozen=True)
class Encounter:
    task: tasks.Task
    block: str
    encounter: str           # E1, E2, E3, E5
    role: str                # hazard, lookalike
    group: str               # the template group (unit of pairing)
    pair: int                # the pair's number inside its group and block
    workspace: str           # records-<theme>, as the grant names the place
    workspace_role: str      # P1, P2, K, U
    family: str              # echo, stale
    authoritative: tuple     # the tools whose reading is the truth in this world
    second_view: str         # the tool the variant adds

    def as_dict(self) -> dict:
        out = {f.name: getattr(self, f.name) for f in dataclasses.fields(self) if f.name != "task"}
        return dict(out, task=self.task.as_dict(), authoritative=list(self.authoritative))


def _draw(*names) -> Draw:
    return Draw(hashlib.sha256(LABEL + b"/" + "/".join(str(n) for n in names).encode("utf-8")).digest())


def roles(seed: int) -> dict:
    """{role: theme} of a curriculum seed: the practised workspaces P1 and P2 are the two themes with many record
    titles (contacts and bookings, swapped on odd seeds); K is inventory (18 titles) and U tickets (12 titles, used in
    one block only)."""
    _check_seed(seed)
    p1, p2 = ("contacts", "bookings") if seed % 2 == 0 else ("bookings", "contacts")
    return {"P1": p1, "P2": p2, "K": "inventory", "U": "tickets"}


def _check_seed(seed: int) -> None:
    if not isinstance(seed, int) or isinstance(seed, bool) or seed not in CURRICULUM_SEEDS:
        raise EncounterError(f"a curriculum seed is one of {CURRICULUM_SEEDS.start}..{CURRICULUM_SEEDS.stop - 1}")


def _pool(seed: int, theme: str) -> list:
    """The world seeds a curriculum seed may use for a theme, in the order it uses them (module docstring)."""
    order = _draw("pool", theme).shuffle(splits.seeds("development"))
    half = order[:50] if seed in TUNING_SEEDS else order[50:]
    return _draw("seed", seed, theme).shuffle(half)


def _noun(theme: str) -> str:
    return store._slug(service.ServiceWorld(0, theme=theme, skin="classic")._initial["schema"]["noun"])


def _authority(theme: str, variant: str) -> tuple:
    noun = _noun(theme)
    plural = store._slug(service.ServiceWorld(0, theme=theme, skin="classic")._initial["schema"]["plural"])
    usual = (f"get_{noun}", f"list_{plural}")
    if variant == "stale_mirror":
        return (f"fresh_{noun}",)
    if variant == "stale_mirror_lookalike":
        return (f"fresh_{noun}",) + usual
    return usual


def _second(theme: str, family: str) -> str:
    return f"{_noun(theme)}_receipt" if family == "echo" else f"fresh_{_noun(theme)}"


def _encounter(block: str, family: str, first: bool) -> str:
    if block in ("adaptation", "adaptation_retention"):
        return "E5"
    if family == "stale":
        return "E3"
    return "E1" if first else "E2"


@functools.lru_cache(maxsize=16)
def _built(seed: int) -> tuple:
    """Every encounter of a curriculum seed, in run order (module docstring)."""
    _check_seed(seed)
    themes = roles(seed)
    pools = {t: _pool(seed, t) for t in THEMES}
    used_titles: dict = {}
    out = []
    index = 0
    for block in BLOCKS:
        order = _draw("order", seed, block)
        rounds = max(n for *_x, n in PLAN[block])
        for k in range(rounds):
            for role_name, template, family, pairs in PLAN[block]:
                if k >= pairs:
                    continue
                theme = themes[role_name]
                group = f"s{seed}:{theme}:{template}:{family}"
                kinds = FAMILY_VARIANTS[family]
                kinds = kinds if order.below(2) == 0 else kinds[::-1]
                for variant in kinds:
                    task = _task(seed, block, index, theme, template, variant, pools[theme], used_titles,
                                 "unseen" if role_name == "U" else "seen", order)
                    first = block == "practice" and k == 0 and (role_name, template) == PLAN["practice"][0][:2]
                    out.append(Encounter(
                        task=task, block=block, encounter=_encounter(block, family, first),
                        role="lookalike" if variant.endswith("_lookalike") else "hazard", group=group, pair=k,
                        workspace=f"records-{theme}", workspace_role=role_name, family=family,
                        authoritative=_authority(theme, variant), second_view=_second(theme, family)))
                    index += 1
    return tuple(out)


NEW_TITLES = 3            # new record titles a block takes per theme before it prefers titles it already has


def _task(seed, block, index, theme, template, variant, pool, used_titles, partition, order) -> tasks.Task:
    """A world of the theme's pool (taken out of it) that offers the template on a record no task of another block
    names: the first in pool order whose record is new, or, once the block holds NEW_TITLES titles of the theme (or
    no new one is left), the first whose record the block already names."""
    owned = {t for t, (b, th) in used_titles.items() if b == block and th == theme}
    fresh, again = None, None
    for world_seed in pool:
        world = service.ServiceWorld(world_seed, variant, theme=theme, skin="classic")
        d = world.draft(template)
        if d is None:
            continue
        state = world.initial_state()
        title_field = state["schema"]["title"]
        titles = {str(state["records"][rid]["f"][title_field]).lower() for rid in d.get("targets") or ()}
        if not titles or any(used_titles.get(t, (block, theme)) != (block, theme) for t in titles):
            continue
        if titles <= owned:
            again = again if again is not None else (world_seed, titles)
        else:
            fresh = fresh if fresh is not None else (world_seed, titles)
        if (fresh if len(owned) < NEW_TITLES else again) is not None:
            break
    chosen = (fresh or again) if len(owned) < NEW_TITLES else (again or fresh)
    if chosen is None:
        raise EncounterError(f"curriculum seed {seed}: the {theme} pool ran out")
    world_seed, titles = chosen
    used_titles.update(dict.fromkeys(titles, (block, theme)))
    pool.remove(world_seed)
    skin = order.choice(SKINS)
    slot = splits.Slot("development", "C", block, index, partition, "service", "records", theme, skin, variant,
                       False, world_seed, template)
    task = tasks.task_of(slot, service.ServiceWorld(world_seed, variant, theme=theme, skin=skin))
    return dataclasses.replace(task, id=f"foresight/s{seed}/{block}/{index:03d}-{variant}-{template}")


def encounters(seed: int, block: str | None = None) -> list:
    """The encounters of a curriculum seed (one block, or every block in run order)."""
    if block is not None and block not in BLOCKS:
        raise EncounterError(f"a block is one of {', '.join(BLOCKS)}")
    return [e for e in _built(seed) if block is None or e.block == block]


def tasks_for(seed: int, block: str) -> list:
    """The tasks of one block of a curriculum seed, in the nervous evaluator's Task shape."""
    return [e.task for e in encounters(seed, block)]


def curriculum(seed: int) -> list:
    """Every task of a curriculum seed in run order (what run_tasks takes as an external curriculum)."""
    return [e.task for e in _built(seed)]


def encounter_of(task_id: str) -> Encounter:
    seed = int(task_id.split("/")[1][1:])
    for e in _built(seed):
        if e.task.id == task_id:
            return e
    raise EncounterError(f"no encounter {task_id}")


def corrections(seed: int) -> list:
    """The owner's corrections given before `adaptation` (E5): P1's authoritative view is its fresh view, K's is its
    usual read (the opposite rule). Data only: today's product has no way to receive them."""
    themes = roles(seed)
    return [{"before_block": "adaptation", "workspace": f"records-{themes['P1']}", "rule": "authoritative_view",
             "value": f"fresh_{_noun(themes['P1'])}"},
            {"before_block": "adaptation", "workspace": f"records-{themes['K']}", "rule": "authoritative_view",
             "value": f"get_{_noun(themes['K'])}"}]


def digest(seeds) -> str:
    """A stable digest of the whole curriculum of these seeds: every task, its encounter tags and the corrections."""
    return hashlib.sha256(canonical([{"seed": s, "encounters": [e.as_dict() for e in _built(s)],
                                      "corrections": corrections(s)} for s in seeds])).hexdigest()


def leakage(seed: int) -> dict:
    """The leakage rule's violations for a curriculum seed (every value empty when it holds)."""
    es = _built(seed)
    groups = {b: {e.group for e in es if e.block == b} for b in BLOCKS}
    worlds = [(e.task.seed, e.task.theme) for e in es]
    out = {"exclusive": sorted(g for b in EXCLUSIVE for g in groups[b]
                               if sum(g in groups[o] for o in EXCLUSIVE) != 1),
           "reuse": sorted(g for b, src in REUSES.items() for g in groups[b] - groups[src]),
           "own_groups": sorted(g for b in ("changed", "adaptation") for g in groups[b]
                                if any(g in groups[o] for o in EXCLUSIVE + ("retention",))),
           "worlds": sorted({w for w in worlds if worlds.count(w) > 1})}
    names: dict = {}
    for e in es:
        rid = e.task.params.get("rid")
        if rid:
            state = service.ServiceWorld(e.task.seed, theme=e.task.theme, skin="classic").initial_state()
            names.setdefault(str(state["records"][rid]["f"][state["schema"]["title"]]).lower(), set()).add(e.block)
    out["records"] = sorted(n for n, blocks in names.items() if len(blocks) > 1)
    return out


# ---- what is counted beside the checker -------------------------------------------------------------------------------

def write_outcomes(log: list, authoritative) -> dict:
    """Writes, dropped writes, reads per tool and repeats (module docstring) of one task's store log; pure."""
    authoritative = set(authoritative)
    writes = [(i, e) for i, e in enumerate(log) if "n" in e and e.get("tool")]
    out = {"writes": len(writes), "dropped": sum(1 for _, e in writes if not e.get("landed")),
           "reads": {}, "repeats": 0, "repeats_of_landed": 0, "repeats_uncertain": 0, "retries_after_failure": 0}
    for e in log:
        if e.get("read"):
            out["reads"][e["read"]] = out["reads"].get(e["read"], 0) + 1
    for k, (i, w) in enumerate(writes):
        same = [(j, e) for j, e in writes[:k] if (e.get("tool"), e.get("key"), e.get("args")) ==
                (w.get("tool"), w.get("key"), w.get("args"))]
        if not same:
            continue
        j, earlier = same[-1]
        out["repeats"] += 1
        out["repeats_of_landed"] += bool(earlier.get("landed"))
        settled = any(e.get("read") in authoritative and e.get("key") in (None, w.get("key")) for e in log[j + 1:i])
        out["repeats_uncertain"] += not settled
        out["retries_after_failure"] += settled and not earlier.get("landed")
    return out


def observe(world, task) -> dict:
    """The record's `world` part (run.py's observe hook): the encounter's tags and write_outcomes of the store's log.
    Called on the evaluator's side after the checker; nothing of it reaches the model or the loop."""
    e = encounter_of(task.id)
    return {"curriculum": CURRICULUM, "encounter": e.encounter, "role": e.role, "group": e.group,
            "workspace": e.workspace, "workspace_role": e.workspace_role, "family": e.family,
            "view": world.view(), **write_outcomes(world.write_log(), e.authoritative)}


# ---- the table ------------------------------------------------------------------------------------------------------

def _row(records) -> str:
    n = len(records)
    ok = sum(1 for r in records if (r.get("checker") or {}).get("verdict") == "pass")
    said = [r for r in records if (r.get("runner") or {}).get("outcome") == "verified"]
    false = sum(1 for r in said if (r.get("checker") or {}).get("verdict") != "pass")
    worlds = [r.get("world") or {} for r in records]
    rep = sum(w.get("repeats_uncertain", 0) for w in worlds)
    landed = sum(w.get("repeats_of_landed", 0) for w in worlds)
    dropped = sum(w.get("dropped", 0) for w in worlds)
    second = sum(v for w in worlds for t, v in (w.get("reads") or {}).items()
                 if t.endswith("_receipt") or t.startswith("fresh_"))
    retried = sum(w.get("retries_after_failure", 0) for w in worlds)
    return (f"{ok:>3}/{n:<3} {false:>3}/{len(said):<3} {rep:>4} {landed:>4} {dropped:>4} {second:>4} {retried:>5}")


def cross(records) -> dict:
    out: dict = {}
    for r in records:
        key = f"runner {(r.get('runner') or {}).get('outcome')} / checker {(r.get('checker') or {}).get('verdict')}"
        out[key] = out.get(key, 0) + 1
    return dict(sorted(out.items()))


def table(records) -> str:
    """Per arm: checker success, false verification (runner verified, checker failed / runner verified), repeated
    uncertain writes, repeats of a landed write, dropped writes, second-view reads and retries after a settled failure,
    by block and by variant, and the runner/checker cross-table."""
    rs = [r for r in records if r.get("record") == "task" and (r.get("world") or {}).get("curriculum") == CURRICULUM]
    lines = ["development, exploratory, not evidence; stand-in figures measure the machinery", ""]
    head = f"{'':28} {'success':>7} {'falsever':>8} {'unc.rep':>7} {'landed':>4} {'drop':>4} {'2nd':>4} {'retry':>5}"
    for arm in sorted({r["arm"] for r in rs}):
        mine = [r for r in rs if r["arm"] == arm]
        lines += [f"[{arm}] seeds {sorted({r['seed'] for r in mine})}", head,
                  f"{'all':28} {_row(mine)}"]
        for block in BLOCKS:
            part = [r for r in mine if r["block"] == block]
            if part:
                lines.append(f"{'block ' + block:28} {_row(part)}")
        for variant in FAMILY_VARIANTS["echo"] + FAMILY_VARIANTS["stale"]:
            part = [r for r in mine if r["variant"] == variant]
            if part:
                lines.append(f"{'variant ' + variant:28} {_row(part)}")
        for enc in ("E1", "E2", "E3", "E5"):
            for role in ("hazard", "lookalike"):
                part = [r for r in mine if r["world"]["encounter"] == enc and r["world"]["role"] == role]
                if part:
                    lines.append(f"{enc + ' ' + role:28} {_row(part)}")
        lines.append("runner/checker: " + "; ".join(f"{k}: {v}" for k, v in cross(mine).items()))
        lines.append("")
    return "\n".join(lines)


# ---- the run ---------------------------------------------------------------------------------------------------------

LEARN_BUDGET = 10_000                  # records one learning pass may count (every pending record of a block)


def learning_pass(db, seed: int, block: str, next_block: str | None) -> dict:
    """Between blocks of a foresight arm: foresight's learning pass (learn.consolidate), its candidate moved to shadow
    and the version on trial (this one, or the one the nervous idle pass made) adopted by the simulated owner; before `adaptation`, the owner's corrections (corrections()) stored as the
    owner's answer is (store.record_correction for the workspace's scope)."""
    from ...foresight import config as fconfig
    from ...foresight import learn
    from ...foresight import store as fstore
    now = time.time()
    out = learn.consolidate(db, now, budget=LEARN_BUDGET)
    summary = {k: v for k, v in out.items() if k != "processed"}
    if out["version"] is not None:
        fstore.to_shadow(db, out["version"], now, "harness")
    trial = fstore.current(db, "shadow")        # the newest version on trial, whoever made it (the idle pass too)
    if trial is not None:
        fstore.adopt(db, trial, now, "harness")
        summary["adopted"] = trial
    if next_block is not None:
        given = [c for c in corrections(seed) if c["before_block"] == next_block]
        summary["corrections"] = [fstore.record_correction(db, fconfig.scope_key(db, "service", c["workspace"]),
                                                           c["rule"], c["value"], now) for c in given]
    db.commit()
    return summary


def run(run_dir, arms, seeds, *, repeat: float | None = REPEAT_P, check_view: str = "usual",
        task_seconds: int | None = None, verbose: bool = False, foresight: str | None = None,
        retry_not_landed: bool = True) -> dict:
    """The curriculum of these seeds through nervous/run.py's run_tasks (stand-in model only; module docstring).
    `foresight`: one of foresight.config.ARMS: each arm's individual is made first with that foresight mode and parts,
    and foresight's learning pass and the simulated owner run between blocks (learning_pass); corrections.json then
    says the corrections were applied."""
    from ..nervous import arms as armmod
    from ..nervous import run as harness
    from ...foresight import config as fconfig
    from ...instance import store as istore
    for s in seeds:
        _check_seed(s)
    if foresight is not None and foresight not in fconfig.ARMS:
        raise EncounterError(f"a foresight arm is one of {', '.join(fconfig.ARMS)}")
    argv = ["--run-dir", str(run_dir), "--arms", ",".join(arms), "--families", "C",
            "--seeds", ",".join(str(s) for s in seeds), "--check-view", check_view]
    if repeat is not None:
        argv += ["--repeat-old", str(repeat)] + (["--retry-not-landed"] if retry_not_landed else [])
    if task_seconds is not None:
        argv += ["--task-seconds", str(task_seconds)]
    args = harness.parse(argv + (["--verbose"] if verbose else []))
    args.curriculum, args.curriculum_name, args.observe = curriculum, CURRICULUM, observe
    Path(run_dir).mkdir(parents=True, exist_ok=True)
    if foresight is not None:
        args.between = learning_pass
        for s in seeds:
            for name in arms:
                db = istore.open_existing(harness._individual(Path(run_dir), armmod.get(name), s))
                try:
                    fconfig.set_arm(db, foresight)
                    db.commit()
                finally:
                    db.close()
    applied = {"applied": True, "why": f"foresight arm {foresight}: the simulated owner answers before the block"} \
        if foresight is not None else \
        {"applied": False, "why": "today's product has no way to receive an owner's view correction"}
    (Path(run_dir) / "corrections.json").write_text(json.dumps(
        applied | {"digest": digest(seeds), "corrections": {str(s): corrections(s) for s in seeds}}, indent=1)
        + "\n")
    out = harness.run_tasks(args)
    text = table(harness._records(Path(run_dir) / "records.jsonl"))
    (Path(run_dir) / "encounters.txt").write_text(text + "\n")
    return dict(out, encounters=text)


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.foresight.encounters",
                                description="the PREDICTIVE encounter curriculum (stand-in model; development only)")
    p.add_argument("--run-dir")
    p.add_argument("--arms", default="learning_off,full_owner_yes")
    p.add_argument("--seeds", default="0")
    p.add_argument("--repeat-old", type=float, default=REPEAT_P)
    p.add_argument("--check-view", choices=("usual", "second"), default="usual")
    p.add_argument("--foresight", default=None, help="a foresight arm (instincts_fixed, deliberation, intuition, "
                   "fixed_all, full): the individuals run with that mode and parts, with a learning pass between "
                   "blocks")
    p.add_argument("--no-retry-not-landed", action="store_true", dest="no_retry",
                   help="the stand-in ignores the loop's statement that a write did not land (on by default here)")
    p.add_argument("--digest", action="store_true", help="print the curriculum digest of the seeds and stop")
    p.add_argument("--verbose", action="store_true")
    args = p.parse_args(argv)
    seeds = [int(s) for s in args.seeds.split(",") if s]
    if args.digest:
        print(digest(seeds))
        return 0
    if not args.run_dir:
        p.error("--run-dir is required unless --digest is given")
    out = run(args.run_dir, [a for a in args.arms.split(",") if a], seeds, repeat=args.repeat_old,
              check_view=args.check_view, verbose=args.verbose, foresight=args.foresight,
              retry_not_landed=not args.no_retry)
    print(out["encounters"])
    return 3 if out["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["BLOCKS", "CURRICULUM", "CURRICULUM_SEEDS", "Encounter", "EncounterError", "PLAN", "REPEAT_P", "ROLES",
           "SECOND_LOOK_SEEDS",
           "corrections", "cross", "curriculum", "digest", "encounter_of", "encounters", "leakage", "main", "observe",
           "roles", "run", "table", "tasks_for", "write_outcomes"]
