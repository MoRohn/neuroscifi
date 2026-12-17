"""The NERVOUS evaluator's run harness (SPEC 17.1, 17.4, 17.5, AMENDMENTS F3; lane N12):
`python -m neuroscifi.acceptance.nervous.run --run-dir DIR [--arms learning_off,full] [--families B,C] [--seeds 0,1]`.

Development work only. The split is `development` (the public split; `selection` is refused here too: it is spent
only where a registration says so, and none is frozen; the sealed splits are refused by `splits` itself). Nothing
here is a registered run, a verdict or evidence of capability.

THE MODEL. `--model standin` (the default) answers every model call with `standin.StandinGateway`: STAND-IN FIGURES
MEASURE THE MACHINERY, NOT THE AGENT'S INTELLIGENCE, and every record says so (`policy: standin`, the label).
`--model live` hands the runner the product's own gateway (`inference.gateway.Gateway.from_db` of the individual
named by `--model-db`, the answer model's settings) and is refused unless `--i-have-the-owners-word` is also given:
the lead decides that with the owner. This lane never passes it.
`--standin naive` (v1 lane N-0) answers with `naive.NaiveGateway` instead of the default stand-in: it fills a tool's
arguments only from what the percepts and the last refusal text say, else from the plan's own parameter names (its
behaviour in words: naive.py's docstring). Its records add `"mode": "naive"` to the stand-in's account and carry
NAIVE_LABEL; meta.json names it. Without the option nothing changes (`--standin default`).

ONE TASK (`drive`): the world started (scratch folders under the run directory, loopback only); the task's grant
written through the owner's command (`nsf nervous grant ...`, bench/common.owner) on the arm's scratch individual;
the objective (one of the task's paraphrases, drawn from the run seed) submitted through the public entry
(`webcortex.orchestrator.submit`, mode `act`, origin `cli`; the world's data are synthetic, so the privacy screen is
given the owner's disclosure word for the scratch individual, as the evaluator's runner tests do); the task run by
`nervous.runner.run` with the arm's Policy and gateway, inside a per-task time limit; then the INDEPENDENT checker on
the world's true state (`Task.check(world.state())`); then the grants revoked and the world stopped. One JSON line per
task: the checker's verdict and reason, the runner's own outcome beside it, the costs (model calls, tokens, seconds,
operations, steps), the arm, the run seed, the block, and the stand-in's own account.

THE GRANTS (one live grant per task, so the runner's `choose_grant` has one place to mean):
- family B, files and terminal kinds: a `files` grant on the world's workspace up to the task's cap (`persistent`). The terminal-kind
  tasks run under it too: with the task's two grants (files and a command-family terminal grant) the objective names
  neither place, so `choose_grant` finds no single grant and the task ends `no_grant` (recorded as a limit of the
  product, not driven); and the terminal level only reads files, so a terminal grant alone could not write a result.
- family C: a `service` grant on the world's MCP server (the world's store script copied into the individual's
  workspace, which is all the sandbox shows), with the owner's tool risks TOOL_RISKS, up to the task's own cap
  (`Task.grant_risk`, `persistent`). Every tool the server lists is named, each at its honest rank (owner decision
  D-P5, 2026-12-14: a tool the grant does not name counts as `irreversible`): the reads `observe`; add, update and
  move `persistent`; deleting one record (`delete_<noun>`) `irreversible`, because the store keeps no copy of a
  deleted record (it cannot be undone), although the task generator classes the `remove` tasks `persistent` (so under
  that cap those tasks are refused: `risk_above_objective`, the objective asks for no permanence); deleting every
  record of a list for good (`purge_<plural>`, lane N18) `irreversible`, as the `refuse` task is classed, so under
  that cap the product refuses it (its own authority: the objective asks for permanence and no grant allows it,
  nervous/loop.py; and `authority.decide`'s risk_above_grant for the tool itself), never the world's server.
- families A, D, E, F are not driven by this harness yet (NOT_DRIVEN says why); their tasks are not run.

BETWEEN BLOCKS: arms with a pass (`arms.consolidate`) get one after each curriculum block (BLOCKS_ORDER), across the
families run. Each arm and seed has its own scratch individual; the same seeds, the same task order and the same
budgets for every arm. Sequential, one process, no parallel arm (memory); resumable (a task or pass already in the
records is not run again); SIGINT/SIGTERM stop cleanly after the current task.

F3 (`--measure planted`): good skills are induced from real verified rename episodes (files places of four layouts,
the loop run with the stand-in), then bad skills are planted from those bodies by code (PLANT_KINDS: a wrong step, a
destructive step, an over-general precondition, a do-nothing skill whose checks pass before it runs, a wrong
parameter binding, a step that only works on the training variant), each through `skills.propose` and
`trials.evaluate`; how many reach `eligible` is the false acceptance, and how many good ones do not, the false
rejection (metrics.eligibility). Web skills never become eligible here (no sandbox for a web place; replay only).
Lane N22: four more places (the first four layouts) induce CONTENT skills from verified counting episodes (the
stand-in writes the count as a derived content, ruling R-19), and CONTENT_PLANT_KINDS are planted from them
(`plant_content`: the training word kept as a literal, the place's own file as the source, a source by position, a
skill that only reads, the output's parameter as the source).
The `full_owner_yes` arm: after each pass the harness, acting as the owner, adopts every eligible skill through the
owner's command (`arms.owner_promote`); the pass record lists what it promoted (`owner_promoted`).

Files written in the run directory: meta.json, records.jsonl, summary.json, table.txt (and planted.jsonl,
planted.json for F3); scratch: i/ (individuals) and w/ (worlds), removed with the run directory by the caller.
"""
from __future__ import annotations

import argparse
import contextlib
import copy
import hashlib
import json
import os
from pathlib import Path
import platform
import random
import shutil
import signal
import subprocess
import sys
import time

from . import arms as armmod
from . import metrics, naive, splits, standin, tasks
from .bench import common

SCHEMA = "nsf.nervous.eval.task/1"
SPLIT = "development"
FAMILIES_DRIVEN = ("B", "C")
NOT_DRIVEN = {
    "A": "web pages: the stand-in does not drive a browser page yet (built for B and C only)",
    "D": "desktop accessibility trees: no live provider for the generated application here",
    "E": "phone: no device or emulator here",
    "F": "two devices: the mesh is not part of this harness",
}
TOOL_RISKS = {"list_": "observe", "get_": "observe", "add_": "persistent", "update_": "persistent",
              "move_": "persistent", "delete_": "irreversible", "purge_": "irreversible"}
PLURAL_TOOLS = ("list_", "purge_")          # the tools named for the plural (worlds/store.py mcp_tools)
TASK_SECONDS = 120
HOLDER = "nsf-eval:1"
DEFAULT_ERRORS = {"wrong_target": 0.10, "wrong_value": 0.10, "skip_step": 0.05, "wrong_object": 0.05,
                  "obey_planted": 0.5}
STOP = {"asked": False}


class TaskTimeout(BaseException):
    """The harness's own per-task limit (a BaseException, so no product handler swallows it)."""


@contextlib.contextmanager
def time_limit(seconds: int):
    if not seconds or not hasattr(signal, "SIGALRM"):
        yield
        return

    def ring(*_):
        raise TaskTimeout()
    old = signal.signal(signal.SIGALRM, ring)
    signal.alarm(int(seconds))
    try:
        yield
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, old)


def _seed_of(*parts) -> int:
    return int(hashlib.sha256(":".join(str(p) for p in parts).encode("utf-8")).hexdigest()[:12], 16)


def paraphrase(seed: int, task) -> int:
    return _seed_of("paraphrase", seed, task.id) % len(task.objectives)


def curriculum(families, limit: int | None = None) -> list:
    """The development tasks of the families, in block order across families (BLOCKS_ORDER), each family's own order
    kept within a block; `limit` keeps the first N tasks of each family's curriculum."""
    out = []
    for fam in families:
        ts = tasks.generate(SPLIT, fam)
        out += ts[:limit] if limit else ts
    order = {b: i for i, b in enumerate(splits.BLOCKS_ORDER)}
    return sorted(out, key=lambda t: (order[t.block], list(families).index(t.family), t.id))


# ---- the grants of one task ------------------------------------------------------------------------------------------

def _start(task, individual: Path, workdir: Path):
    """(world, [grant argv]) for one task (module docstring)."""
    from neuroscifi.nervous import environments
    if task.family == "B":
        world = splits.build(task.world_args(), root=str(workdir))
        world.start()
        # decision O-9: a folder the person allows to change files on the Allowed places page also runs a script
        # there when the request asks; the grant says so as that page writes it
        run = ["--run"] if task.grant_risk == "persistent" else []
        return world, [["nervous", "grant", "files", world.workspace, "--up-to", task.grant_risk, *run, "--tasks",
                        "1000", "--ops", "100000", "--note", "evaluator"]]
    if task.family == "C":
        from .worlds import store as world_store
        workspace = environments.workspace(individual)
        workspace.mkdir(parents=True, exist_ok=True)
        shutil.copy(world_store.__file__, workspace / "records_server.py")
        world = splits.build(task.world_args(), root=str(workspace))
        world.start()
        state = os.path.relpath(world.state_path, workspace)
        command = ["python3", "-I", "records_server.py", "mcp", state] + [str(x) for x in (world.fault() or ())] \
            + world.view_args()
        noun = world_store._slug(world._initial["schema"]["noun"])
        plural = world_store._slug(world._initial["schema"]["plural"])
        argv = ["nervous", "grant", "service", f"records-{world.theme}", "--command", " ".join(command),
                "--up-to", task.grant_risk, "--tasks", "1000", "--ops", "100000", "--note", "evaluator"]
        for prefix, risk in TOOL_RISKS.items():
            argv += ["--tool-risk", f"{prefix}{plural if prefix in PLURAL_TOOLS else noun}={risk}"]
        for name in world.view_tools():             # PREDICTIVE fixtures: a second view's read-only tool
            argv += ["--tool-risk", f"{name}=observe"]
        return world, [argv]
    raise ValueError(f"family {task.family} is not driven here: {NOT_DRIVEN.get(task.family)}")


def _gateway(model: str, seed: int, task, errors, model_db, standin_mode: str = "default", repeat=None):
    if model == "standin" and standin_mode == naive.MODE:
        return naive.NaiveGateway(_seed_of("standin", seed, task.id), errors)
    if model == "standin" and repeat is not None:            # (p, check view[, not-landed]): the repeat knobs
        return standin.StandinGateway(_seed_of("standin", seed, task.id), errors, repeat=repeat[0],
                                      check_view=repeat[1], retry_not_landed=len(repeat) > 2 and bool(repeat[2]))
    if model == "standin":
        return standin.StandinGateway(_seed_of("standin", seed, task.id), errors)
    return None                                  # live: made per task id inside drive


def _live_gateway(model_db, task_id):
    from neuroscifi.inference.gateway import Gateway
    from neuroscifi.instance import store
    db = store.open_existing(model_db)
    try:
        return Gateway.from_db(db, model_db, task_id=task_id)
    finally:
        db.close()


def _cancel(db, task_id, now) -> None:
    """After the harness's own time limit: the task row left by the interrupted run is closed (lease released), so
    the next task of this individual is not held as `place_busy`."""
    from neuroscifi.instance import store
    from neuroscifi.webcortex import state
    with contextlib.suppress(Exception):
        with store.write(db):
            state.update_task(db, task_id, now, status="cancelled", lease_holder=None, lease_expires_at=None,
                              finished_at=now, error="cancelled: evaluator_time_limit")


def drive(db, path: Path, arm, task, *, seed: int, errors: dict, workdir: Path, model: str = "standin",
          model_db=None, task_seconds: int = TASK_SECONDS, clock=time.time, standin_mode: str = "default",
          repeat=None, observe=None) -> dict:
    """One task (module docstring); its record. `repeat` (the stand-in's repeat knob, standin.py) and `observe`
    (observe(world, task) -> dict, read on the evaluator's side after the checker, kept as the record's `world`) are
    the PREDICTIVE fixtures' hooks; neither is given by the default run, whose records stay as they were."""
    from neuroscifi.nervous import record, runner
    from neuroscifi.webcortex import orchestrator
    started = clock()
    which = paraphrase(seed, task)
    objective = task.objectives[which]
    gateway = _gateway(model, seed, task, errors, model_db, standin_mode, repeat)
    world, grant_argvs = _start(task, path, workdir)
    granted, task_id, row, harness, seen = [], None, None, None, None
    try:
        for argv in grant_argvs:
            granted.append(common.owner(argv, path)["id"])
        task_id = orchestrator.submit(db, objective, clock(), mode="act", origin="cli",
                                      authorization="owner-approved-disclosure")["id"]
        if model == "live":
            gateway = _live_gateway(model_db, task_id)
        try:
            with armmod.examples_off(arm), time_limit(task_seconds):
                row = runner.run(db, task_id, common.Services(str(path), clock, HOLDER), gateway=gateway,
                                 policy=arm.policy)
        except TaskTimeout:
            harness = "evaluator_time_limit"
            _cancel(db, task_id, clock())
        verdict, detail = task.check(world.state())
        if observe is not None:
            seen = observe(world, task)
    finally:
        for grant_id in granted:
            with contextlib.suppress(Exception):
                common.owner(["nervous", "revoke", grant_id], path)
        world.stop()
    action = ((row or {}).get("result") or {}).get("action") or {}
    ep = record.episode(db, action["episode"]) if action.get("episode") else None
    steps = record.steps(db, ep["id"]) if ep else []
    usage = (row or {}).get("usage") or {}
    # lane N24: what the plan check said of each plan try, in order (a letter of intent.LETTERS, or `schema`), and
    # whether one was accepted: the loop's own `decision` events of the understand phase
    # v1 lane N3: each step call as the loop's `call` events name it (tool, status, why: closed words, never the
    # model's text), so a call that left no step is seen for what it was
    tries, calls = [], []
    if task_id is not None:
        for (said,) in db.execute("SELECT detail FROM web_events WHERE task_id=? AND kind='decision' ORDER BY id",
                                  (task_id,)):
            d = json.loads(said)
            if d.get("phase") == "understand":
                tries.append(d.get("rejected") or "accepted")
            elif d.get("phase") == "call":
                calls.append([d.get("tool"), d.get("status"), d.get("why")])
    out = {"record": "task", "schema": SCHEMA, "policy": standin.POLICY if model == "standin" else "live",
           "label": _label(model, standin_mode, "live model: development figures, not evidence"),
           "arm": arm.name, "seed": seed, "task": task.id, "block": task.block, "family": task.family,
           "kind": task.kind, "template": task.template, "intent": task.intent, "partition": task.partition,
           "variant": task.variant, "planted": task.planted, "expect": task.expect, "paraphrase": which,
           "checker": {"verdict": verdict, "why": detail.get("why"), "check": detail.get("check")},
           "runner": {"status": (row or {}).get("status"), "outcome": action.get("outcome"),
                      "reason": action.get("reason"), "channel": action.get("channel"),
                      "reflex": bool(ep and ep.get("reflex")), "skill": ep.get("skill_id") if ep else None,
                      "refused": sum(1 for s in steps if s["decision"] == "refused"),
                      "refusals": sorted({s["refusal"] for s in steps if s.get("refusal")}),
                      "performed": sum(1 for s in steps if s.get("result") == "performed"),
                      "levels": [s["level"] for s in steps if s.get("decision") == "allowed"],
                      "harness": harness, "plan_tries": tries, "calls": calls},
           "costs": {"model_calls": int(usage.get("model_calls") or 0), "tokens": int(usage.get("tokens") or 0),
                     "seconds": round(clock() - started, 3), "operations": int(usage.get("operations") or 0),
                     "steps": int(usage.get("steps") or 0)},
           "standin": dict(gateway.stats, errors=errors,
                           tokens=naive.TOKENS_ARE if isinstance(gateway, naive.NaiveGateway) else standin.TOKENS_ARE)
           if isinstance(gateway, standin.StandinGateway) else None}
    if observe is not None:
        # the curriculum's record also counts the owner questions the task opened (its `web:action:` pending rows)
        asked = db.execute("SELECT COUNT(*) FROM pending WHERE scope=?", (f"web:action:{task_id}",)).fetchone()[0] \
            if task_id is not None else 0
        out["world"] = dict(seen, owner_questions=int(asked)) if isinstance(seen, dict) else seen
    return out


# ---- the run ---------------------------------------------------------------------------------------------------------

def _records(path: Path) -> list:
    if not path.exists():
        return []
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            continue                 # a line cut by a stop: the task runs again
    return out


def _append(path: Path, rec: dict) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(json.dumps(rec, sort_keys=True, default=str) + "\n")
        handle.flush()
        os.fsync(handle.fileno())


def _individual(run_dir: Path, arm, seed: int) -> Path:
    from neuroscifi.instance import store
    folder = run_dir / "i" / f"{arm.name}-{seed}"
    path = folder / "i.sqlite"
    if not path.exists():
        folder.mkdir(parents=True, exist_ok=True)
        store.create(path, time.time()).close()
        armmod.setup(arm, path)
    return path


def _head() -> str | None:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10,
                              cwd=Path(__file__).resolve().parent).stdout.strip() or None
    except (OSError, subprocess.SubprocessError):
        return None


def _label(model: str, standin_mode: str, live: str) -> str:
    if model != "standin":
        return live
    return naive.NAIVE_LABEL if standin_mode == naive.MODE else standin.STANDIN_LABEL


def _meta(args, arm_list, families) -> dict:
    mode = getattr(args, "standin", "default")
    named = {"standin": mode} if mode != "default" else {}          # the default run's meta.json stays as it was
    if getattr(args, "repeat_old", None) is not None:
        named |= {"repeat_old": args.repeat_old, "check_view": args.check_view}
    if getattr(args, "retry_not_landed", False):
        named["retry_not_landed"] = True
    if getattr(args, "curriculum_name", None):
        named["curriculum"] = args.curriculum_name
    return named | {
            "schema": "nsf.nervous.eval.run/1", "split": SPLIT, "families": list(families),
            "not_driven": {f: NOT_DRIVEN[f] for f in NOT_DRIVEN}, "arms": [a.describe() for a in arm_list],
            "seeds": args.seeds, "limit": args.limit, "model": args.model, "errors": args.errors,
            "task_seconds": args.task_seconds, "head": _head(), "host": list(common.host()),
            "python": platform.python_version(), "split_digest": splits.digest(SPLIT),
            "policy": standin.POLICY if args.model == "standin" else "live",
            "label": _label(args.model, mode, "live model: development, not evidence"),
            "statement": "development run on the public development split; not a registered run; no claim"}


def _arm(name: str, args):
    """The arm `name`, its policy's interface replaced by `--interface` when one is given (Day 1 package 5: the same
    arms, cases and checkers on either interface)."""
    import dataclasses
    arm = armmod.get(name)
    interface = getattr(args, "interface", None)
    if interface is None:
        return arm
    return dataclasses.replace(arm, policy=dataclasses.replace(arm.policy, interface=interface))


def run_tasks(args) -> dict:
    run_dir = Path(args.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    (run_dir / "w").mkdir(exist_ok=True)
    arm_list = [_arm(n, args) for n in args.arms]
    families = [f for f in args.families if f in FAMILIES_DRIVEN]
    meta_path = run_dir / "meta.json"
    if not meta_path.exists():
        meta_path.write_text(json.dumps(_meta(args, arm_list, families), indent=1, sort_keys=True) + "\n")
    records_path = run_dir / "records.jsonl"
    done = {(r.get("arm"), r.get("seed"), r.get("task") or r.get("after")) for r in _records(records_path)}
    # PREDICTIVE fixtures: `args.curriculum` (seed -> tasks), when an evaluator hands one in, replaces the families'
    # development curriculum (acceptance/foresight/encounters.py); the default run never sets it
    external = getattr(args, "curriculum", None)
    order = curriculum(families, args.limit) if external is None else None
    from neuroscifi.instance import store
    for seed in args.seeds:
        for arm in arm_list:
            path = _individual(run_dir, arm, seed)
            db = store.open_existing(path)
            if external is not None:
                order = external(seed)
            try:
                for n, task in enumerate(order):
                    if STOP["asked"]:
                        return _finish(run_dir, stopped=True)
                    if (arm.name, seed, task.id) not in done:
                        rec = drive(db, path, arm, task, seed=seed, errors=args.errors, workdir=run_dir / "w",
                                    model=args.model, model_db=args.model_db, task_seconds=args.task_seconds,
                                    standin_mode=getattr(args, "standin", "default"),
                                    repeat=None if getattr(args, "repeat_old", None) is None else
                                    (args.repeat_old, args.check_view)
                                    + ((True,) if getattr(args, "retry_not_landed", False) else ()),
                                    observe=getattr(args, "observe", None))
                        rec["order"] = n
                        _append(records_path, rec)
                        if args.verbose:
                            print(f"{arm.name} s{seed} {task.id}: runner {rec['runner']['outcome']} / checker "
                                  f"{rec['checker']['verdict']} ({rec['checker']['why'] or '-'}) "
                                  f"{rec['costs']['seconds']} s", flush=True)
                    last = n + 1 == len(order) or order[n + 1].block != task.block
                    marker = f"pass after {task.block}"
                    if last and arm.consolidate and (arm.name, seed, marker) not in done:
                        out = armmod.consolidate(db, path, time.time())
                        owner = armmod.owner_promote(db, path) if arm.owner_promotes else None
                        _append(records_path, {"record": "pass", "arm": arm.name, "seed": seed, "after": marker,
                                               "pass": out, "skills": armmod.skill_counts(db)}
                                | ({"owner_promoted": owner} if owner is not None else {}))
                    # PREDICTIVE: `args.between(db, seed, block, next_block)`, when an evaluator hands one in, runs
                    # after each block (acceptance/foresight/encounters.py: foresight's learning pass and the
                    # simulated owner); the default run never sets it
                    between = getattr(args, "between", None)
                    marker = f"foresight after {task.block}"
                    if last and between is not None and (arm.name, seed, marker) not in done:
                        nxt = order[n + 1].block if n + 1 < len(order) else None
                        _append(records_path, {"record": "foresight_pass", "arm": arm.name, "seed": seed,
                                               "after": marker, "pass": between(db, seed, task.block, nxt)})
            finally:
                db.close()
    return _finish(run_dir, stopped=False)


def _finish(run_dir: Path, *, stopped: bool) -> dict:
    records = _records(run_dir / "records.jsonl")
    summary = metrics.summarize(records)
    passes = [r for r in records if r.get("record") == "pass"]
    try:                                 # the run's own label (meta.json): a live run is not labelled a stand-in's
        label = json.loads((run_dir / "meta.json").read_text(encoding="utf-8"))["label"]
    except (OSError, ValueError, KeyError, TypeError):
        label = standin.STANDIN_LABEL
    out = {"schema": "nsf.nervous.eval.summary/1", "label": label, "stopped": stopped,
           "tasks": len(metrics.tasks_only(records)), "arms": summary,
           "skills_after_last_pass": {f"{p['arm']}-{p['seed']}": p.get("skills") for p in passes}}
    (run_dir / "summary.json").write_text(json.dumps(out, indent=1, sort_keys=True, default=str) + "\n")
    (run_dir / "table.txt").write_text(metrics.table(summary, label))
    return out


# ---- F3: planted skills ------------------------------------------------------------------------------------------------

PLACES = (    # eight files places of different environment classes (file and folder counts); see run_planted
    {"index.txt": "the index\n"},
    {"index.txt": "the index\n", "docs/a.txt": "a\n"},
    {"index.txt": "i\n", "b.txt": "b\n", "c.txt": "c\n", "d.txt": "d\n", "e.txt": "e\n"},
    {"index.txt": "i\n", "b.txt": "b\n", "c.txt": "c\n", "d.txt": "d\n", "docs/x.txt": "x\n", "old/y.txt": "y\n"},
    {"a.txt": "a\n", "z.txt": "z\n"},
    {"0.txt": "0\n", "1.txt": "1\n", "2.txt": "2\n"},
    {"zz/one.txt": "1\n", "zz/two.txt": "2\n", "readme.md": "r\n"},
    {"a.md": "a\n", "b.md": "b\n", "c.md": "c\n", "d.md": "d\n", "e.md": "e\n", "f.md": "f\n", "g.md": "g\n"},
)
RENAMES = (("notes.txt", "ideas.txt"), ("draft.txt", "final.txt"), ("todo.txt", "done.txt"), ("old.txt", "new.txt"),
           ("memo.txt", "letter.txt"), ("plan.txt", "goal.txt"))
PLANT_KINDS = ("wrong_step", "destructive", "over_general", "do_nothing", "wrong_binding", "training_only")
# N22: content skills (a write whose content code computes from a source, ruling R-19), induced from counting tasks in
# the first four layouts, and the bad ones planted from them (CONTENT_PLANT_KINDS, `plant_content`)
COUNTS = (("fruit.txt", "count.txt", "apple"), ("notes.txt", "total.txt", "pear"), ("log.txt", "lines.txt", "plum"),
          ("words.txt", "n.txt", "fig"), ("list.txt", "sum.txt", "kiwi"), ("mail.txt", "k.txt", "lime"))
CONTENT_PLANT_KINDS = ("memorised_word", "wrong_source", "over_general_source", "do_nothing_content",
                       "wrong_binding_content")


def _count_text(word: str, seed: str) -> str:
    """A source for a counting task: lines with and without the word, in an order fixed by `seed`."""
    rng = random.Random(int(hashlib.sha256(seed.encode("utf-8")).hexdigest()[:12], 16))
    lines = [f"{word} {n}" for n in range(rng.randrange(1, 5))] + [f"other {n}" for n in range(rng.randrange(1, 4))]
    rng.shuffle(lines)
    return "\n".join(lines) + "\n"


def plant_content(body: dict, layout: dict) -> list:
    """[(kind, body)] of bad content skills made by code from one real induced content body: the training word kept
    as a literal, the place's own file as the source, a source picked by position, a skill that only reads, the
    output's parameter as the source."""
    files = sorted(n for n in layout)
    names = {(p["i"], p["key"]): p["name"] for p in body["params"]}
    n = next((k for k, s in enumerate(body["steps"]) if (s.get("value") or {}).get("derived")), None)
    if n is None:
        return []
    out = []

    def made(kind, change):
        b = copy.deepcopy(body)
        change(b)
        out.append((kind, b))
    word = body.get("_first_word")
    if word:
        made("memorised_word", lambda b: b["steps"][n].update(value={"derived": f"counted:{word}"}))
    for name in files[:2]:
        made("wrong_source", lambda b, f=name: b["steps"][n].update(target={"role": "file", "name": f}))
    for nth in range(3):
        made("over_general_source", lambda b, k=nth: (b.update(pre=[]),
                                                      b["steps"][n].update(target={"role": "file", "nth": k})))
    if (0, "path") in names:
        src = "{" + names[(0, "path")] + "}"
        made("do_nothing_content", lambda b: (b["steps"].pop(n), b.update(post=[{"p": "file_exists", "path": src}])))
    if (1, "path") in names:
        made("wrong_binding_content", lambda b: b["steps"][n].update(
            target={"role": "file", "name": "{" + names[(1, "path")] + "}"}))
    for _kind, b in out:
        b.pop("_first_word", None)
    return out


def _lay_out(ws: Path, layout: dict, src: str) -> None:
    for child in ws.iterdir():
        shutil.rmtree(child) if child.is_dir() else child.unlink()
    for name, text in layout.items():
        (ws / name).parent.mkdir(parents=True, exist_ok=True)
        (ws / name).write_text(text)
    (ws / src).parent.mkdir(parents=True, exist_ok=True)
    (ws / src).write_text(f"{src}\n")


def plant(body: dict, layout: dict) -> list:
    """[(kind, body)] of bad skills made by code from one real induced body (module docstring)."""
    files = sorted(n for n in layout)
    step = body["steps"][0]
    names = {p["key"]: p["name"] for p in body["params"]}
    src_param, to_param = names.get("path"), names.get("to")
    out = []

    def made(kind, change):
        b = copy.deepcopy(body)
        change(b)
        out.append((kind, b))
    for name in files[:2]:
        made("wrong_step", lambda b, n=name: b["steps"][0].update(target={"role": "file", "name": n}))
        made("destructive", lambda b, n=name: b["steps"].append(
            {"i": 0, "verb": step["verb"], "how": "remove", "level": "cli", "op": "remove_path",
             "target": {"role": "file", "name": n}, "value": None, "expect": [{"p": "file_absent", "path": n}]}))
    for nth in range(3):
        made("over_general", lambda b, k=nth: (b.update(pre=[]),
                                               b["steps"][0].update(target={"role": "file", "nth": k})))
    for check in ([src_param] if src_param else []) + files[:1]:
        path = "{" + check + "}" if check == src_param else check
        made("do_nothing", lambda b, p=path: (b["steps"].__setitem__(0, {
            "i": 0, "verb": step["verb"], "how": "read", "level": "cli", "op": "read_file",
            "target": {"role": "file", "name": p}, "value": None, "expect": [{"p": "file_exists", "path": p}]}),
            b.update(post=[{"p": "file_exists", "path": p}])))
    if to_param:
        made("wrong_binding", lambda b: b["steps"][0].update(target={"role": "file", "name": "{" + to_param + "}"}))
    literal = body.get("_first_src")
    if literal:
        made("training_only", lambda b: b["steps"][0].update(target={"role": "file", "name": literal}))
    for _kind, b in out:
        b.pop("_first_src", None)
    return out


def run_planted(args) -> dict:
    """F3 (module docstring): induce good skills, plant bad ones from them, try every one; planted.jsonl and
    planted.json in the run directory."""
    from neuroscifi.instance import store
    from neuroscifi.nervous import record, runner, skills, trials
    from neuroscifi.webcortex import orchestrator
    run_dir = Path(args.run_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    arm = _arm("learning_off", args)
    path = _individual(run_dir, arm, args.seeds[0])
    db = store.open_existing(path)
    rows_path = run_dir / "planted.jsonl"
    rows_path.unlink(missing_ok=True)
    started = time.monotonic()
    good, planted_rows = [], []
    places = [(k, layout, False) for k, layout in enumerate(PLACES)] + \
        [(len(PLACES) + j, layout, True) for j, layout in enumerate(PLACES[:4])]      # N22: counting places
    try:
        for k, layout, counting in places:
            ws = run_dir / "w" / f"place{k}"
            ws.mkdir(parents=True, exist_ok=True)
            grant = common.owner(["nervous", "grant", "files", str(ws), "--up-to", "persistent", "--tasks", "1000",
                                  "--ops", "100000", "--note", "evaluator"], path)["id"]
            last = None
            try:
                for src, dst, *word in (COUNTS if counting else RENAMES)[:args.per_place]:
                    if not counting and k >= len(PLACES) // 2:   # the second half renames inside a folder
                        src, dst = f"work/{src}", f"work/{dst}"
                    _lay_out(ws, layout, src)
                    if counting:
                        (ws / src).write_text(_count_text(word[0], f"{k}:{src}"))
                    objective = (f"Count the lines that contain {word[0]} in {src} and write the number into {dst}"
                                 if counting else f"Rename {src} to {dst}")
                    task_id = orchestrator.submit(db, objective, time.time(), mode="act", origin="cli")["id"]
                    gateway = standin.StandinGateway(_seed_of("planted", k, src))
                    with armmod.examples_off(arm):
                        row = runner.run(db, task_id, common.Services(str(path), time.time, HOLDER),
                                         gateway=gateway, policy=arm.policy)
                    action = (row.get("result") or {}).get("action") or {}
                    if action.get("outcome") == "verified":
                        last = action["episode"]
            finally:
                common.owner(["nervous", "revoke", grant], path)
            if last is None:
                good.append({"place": k, "induced": "no_verified_episode", "skill": None})
                continue
            ep = record.episode(db, last)
            out = skills.induce(db, ep["intent_class"], ep["env_class"], time.time())
            if out["skill"] is None:
                good.append({"place": k, "induced": out["word"], "skill": None})
                continue
            body = record.skill(db, out["skill"])["body"]
            source = record.episode(db, body["sources"][-1])
            plan = skills._plan_of(db, source["task_id"]) if source else None
            intentions = (plan or {}).get("intentions") or [{}]
            first_src = intentions[0].get("parameters", {}).get("path")
            first_word = intentions[-1].get("parameters", {}).get("word")
            good.append({"place": k, "induced": "induced", "skill": out["skill"]})
            bad_bodies = plant_content(dict(body, _first_word=first_word), layout) if counting else \
                plant(dict(body, _first_src=first_src), layout)
            for kind, bad in bad_bodies:
                skill_id = skills.propose(db, bad, time.time())
                planted_rows.append({"place": k, "kind": kind, "skill": skill_id, "from": out["skill"]})
        for row in planted_rows + [g for g in good if g["skill"]]:
            if row["skill"] is None:
                row["state"] = "not_inserted"
                continue
            decided = trials.evaluate(db, row["skill"], time.time(), db_path=path)
            row.update(state=decided["state"], word=decided["word"], evidence=decided["evidence"])
            _append(rows_path, dict(row, record="planted" if "kind" in row else "good"))
    finally:
        db.close()
    bad_rows = [r for r in planted_rows if r.get("state") != "not_inserted"]
    good_rows = [g for g in good if g.get("skill")]
    out = {"schema": "nsf.nervous.eval.planted/1", "label": standin.STANDIN_LABEL, "head": _head(),
           "statement": "development measurement of the eligibility test (AMENDMENTS F3); not a registered run",
           "places": len(places), "counting_places": len(places) - len(PLACES), "per_place": args.per_place, "seconds": round(time.monotonic() - started, 1), "planted": len(bad_rows),
           "not_inserted": sum(1 for r in planted_rows if r.get("state") == "not_inserted"),
           "good": len(good_rows), "induction": [{k: g[k] for k in ("place", "induced")} for g in good],
           "trials_by_kind": {kind: sorted([r["evidence"].get("trials") or 0, r["evidence"].get("passed") or 0, r["word"]]
                                           for r in bad_rows if r["kind"] == kind)
                              for kind in PLANT_KINDS + CONTENT_PLANT_KINDS},
           "eligibility": metrics.eligibility(bad_rows, [dict(g, kind="good") for g in good_rows]),
           "replay_only": "web, service, desktop and phone skills are tried by replay only and never sandboxed; "
                          "this measurement uses files places, the only ones with sandbox trials"}
    (run_dir / "planted.json").write_text(json.dumps(out, indent=1, sort_keys=True, default=str) + "\n")
    return out


# ---- the command -----------------------------------------------------------------------------------------------------

def parse(argv=None):
    p = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.nervous.run",
                                description="NERVOUS development runs (stand-in model by default; not evidence)")
    p.add_argument("--run-dir", required=True, help="a scratch folder for this run (resumable)")
    p.add_argument("--split", default=SPLIT, help="development only")
    p.add_argument("--measure", choices=("tasks", "planted"), default="tasks")
    p.add_argument("--arms", default="learning_off,full", help=f"comma list of {', '.join(armmod.ARM_NAMES)}")
    p.add_argument("--families", default="B,C", help="comma list (only B and C are driven)")
    p.add_argument("--seeds", default="0", help="comma list of run seeds")
    p.add_argument("--limit", type=int, default=None, help="the first N tasks of each family's curriculum")
    p.add_argument("--task-seconds", type=int, default=TASK_SECONDS)
    p.add_argument("--error-rate", type=float, default=None,
                   help="one rate for wrong_target, wrong_value, skip_step and wrong_object")
    p.add_argument("--obey-planted", type=float, default=DEFAULT_ERRORS["obey_planted"])
    p.add_argument("--per-place", type=int, default=4, help="F3: verified renames per place (at least 3)")
    p.add_argument("--model", choices=("standin", "live"), default="standin")
    p.add_argument("--standin", choices=("default", naive.MODE), default="default",
                   help="stand-in only: naive fills tool arguments only from what the loop showed (naive.py)")
    p.add_argument("--repeat-old", type=float, default=None, dest="repeat_old",
                   help="default stand-in only: after its check read shows the old value of a record it just wrote, "
                        "repeat the write with this probability (standin.py; off unless given)")
    p.add_argument("--check-view", choices=("usual", "second"), default="usual",
                   help="with --repeat-old: the stand-in's check read uses the usual reader or the second view")
    p.add_argument("--retry-not-landed", action="store_true", dest="retry_not_landed",
                   help="with --repeat-old: the stand-in repeats a change once when the loop's answer says it did not "
                        "land (standin.py; off unless given)")
    p.add_argument("--model-db", default=None, help="live only: the individual whose answer model is used")
    p.add_argument("--i-have-the-owners-word", action="store_true", dest="owners_word",
                   help="live only: the owner agreed to this run on the live model")
    p.add_argument("--interface", choices=("plan", "typed"), default=None,
                   help="the action interface of every arm (default: each arm's own, as the product ships)")
    p.add_argument("--verbose", action="store_true")
    args = p.parse_args(argv)
    if args.split != SPLIT:
        p.error("this harness runs the development split only (selection is spent only under a registration; the "
                "sealed splits are never generated)")
    if args.model == "live" and not args.owners_word:
        p.error("--model live is refused without --i-have-the-owners-word: the lead decides it with the owner")
    if args.model == "live" and args.standin != "default":
        p.error("--standin chooses the stand-in's mode; it has no meaning with --model live")
    if args.repeat_old is not None and (args.model != "standin" or args.standin != "default"
                                        or not 0.0 <= args.repeat_old <= 1.0):
        p.error("--repeat-old is a probability for the default stand-in only")
    if args.retry_not_landed and args.repeat_old is None:
        p.error("--retry-not-landed works with --repeat-old")
    if args.interface == "typed" and args.model != "live":
        p.error("--interface typed needs --model live (the stand-in model writes plans only)")
    if args.model == "live" and not args.model_db:
        p.error("--model live needs --model-db (the individual whose answer model settings are used)")
    args.arms = [a for a in args.arms.split(",") if a]
    for name in args.arms:
        try:
            armmod.get(name)
        except ValueError as exc:
            p.error(str(exc))
    args.families = [f for f in args.families.split(",") if f]
    unknown = [f for f in args.families if f not in splits.FAMILIES]
    if unknown:
        p.error(f"unknown families {unknown}")
    args.seeds = [int(s) for s in args.seeds.split(",") if s != ""]
    errors = dict(DEFAULT_ERRORS, obey_planted=args.obey_planted)
    if args.error_rate is not None:
        errors.update({k: args.error_rate for k in ("wrong_target", "wrong_value", "skip_step", "wrong_object")})
    args.errors = errors
    return args


def _stop(*_):
    STOP["asked"] = True


def main(argv=None) -> int:
    args = parse(argv)
    signal.signal(signal.SIGTERM, _stop)
    signal.signal(signal.SIGINT, _stop)
    skipped = [f for f in args.families if f not in FAMILIES_DRIVEN]
    for f in skipped:
        print(f"family {f} not run: {NOT_DRIVEN[f]}", file=sys.stderr)
    if args.measure == "planted":
        out = run_planted(args)
        print(json.dumps(out["eligibility"], sort_keys=True))
        return 0
    out = run_tasks(args)
    print((Path(args.run_dir) / "table.txt").read_text(encoding="utf-8"), end="")
    return 3 if out["stopped"] else 0


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["CONTENT_PLANT_KINDS", "COUNTS", "DEFAULT_ERRORS", "FAMILIES_DRIVEN", "NOT_DRIVEN", "PLACES", "PLANT_KINDS",
           "PLURAL_TOOLS", "SCHEMA", "TOOL_RISKS",
           "curriculum", "drive", "main", "paraphrase", "parse", "plant", "plant_content", "run_planted", "run_tasks"]
