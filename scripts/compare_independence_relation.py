#!/usr/bin/env python3
"""MCS Wave 2 lane 2-B (docs/mcs/ARCHITECTURE.md section 10, ADR-088): WebConfig.independence_relation at its default
("groups") is the code path of BEFORE, bit for bit; "shadow" differs only by the task summary's two lists and the mark
its claims carry; and the comparison catches regressions injected into this tree. Read-only; no individual is kept.

BEFORE's `src` is exported from git (`git archive`, into a temporary folder; nothing is checked out) and every run is a
separate process with one tree's `src` first on its path, so the whole product of each tree answers, not one module.
The setting is changed the way the owner changes it (webcortex state.set_config, through its validator). Parts:

  worlds        every look of the source-independence family (Wave 4 step 0: development and held-out, never the
                withheld worlds), one individual per world and seed, through the real modules
                (acceptance.cognition.sources.Run). That harness calls claims.stamp_origins itself, without the
                orchestrator, so in the runs that stamp the relation its call is given `relation=True` as the
                orchestrator would give it. Compared: each look's consolidation summary, every row of every table, the
                run's metrics, and what `nsf web show TASK` and `nsf web knowledge` print.
  orchestrator  one run of the offline research benchmark (webcortex.bench.offline: the real orchestrator against the
                loopback corpus, as scripts/bench_wave1.py offline runs it). Compared: its deterministic metrics, its
                task records, every row of every table of its three individuals, and what `nsf web show`, `evidence`
                (every task), `knowledge`, `tasks`, `status` and `memory` print.

Runs: "before" (BEFORE's tree); "groups" (this tree at the default); "shadow"; "shadow_then_groups" (read in "shadow",
set back to "groups" before anything is printed); and two injected regressions on this tree: "inject:strict" (the
strict rule in force at admission: REVIEWED forced True, then "tri_state" set through the validator) and "inject:mark"
(the relation's mark written while the setting is "groups"). Every part declares which injections it can catch
(CATCHES); a run fails when "groups" or "shadow" differs beyond the allowed, or when a part does not catch an injection
it declares; the injections no part run can catch are listed as not tested.

Allowed differences, and only these: the new setting's own key wherever settings are stored or printed, and the
record of its change (the deletion log's web_setting row naming it); random ids
(tasks, records, the individual's own id: any UUID or 32-hex id, replaced by its place of first appearance); the folder
each tree sits in; the deletion log's row numbers; the timing and machine leaves the reviewer's comparison also ignores
(NOISE, with read-ahead's unused prefetch, which depends on timing, and whether the search daemon is installed in
the tree's folder, which `nsf web status` reports and an exported tree lacks). For "shadow" and "shadow_then_groups" also the
summary's shadow_would_hold / shadow_would_admit (and their counts in the "consolidated" event) and
flags["independence"].

Usage: scripts/compare_independence_relation.py [worlds] [orchestrator] [--after-tree SRC] [--out FILE]
       (JSON summary; exit 1 on a difference beyond the allowed or an injection a part should catch and did not)
"""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
BEFORE = "1c8d7db"          # MCS HEAD when lane 2-B started
SHADOW_KEYS = ("shadow_would_hold", "shadow_would_admit")
RUNS = ("before", "groups", "shadow", "shadow_then_groups", "inject:strict", "inject:mark")
INJECTIONS = ("inject:strict", "inject:mark")
CATCHES = {"worlds": set(INJECTIONS), "orchestrator": set(INJECTIONS)}
RANDOM_ID = re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b|\b[0-9a-f]{32}\b")
NOISE = re.compile(r"(latency|latencies|/load|/pid|public_cache/path|daemon/log|daemon/installed|prefetch_unused)")
FROZEN = 1_800_000_000.0 + 400 * 86_400.0       # the clock the printing commands read


# ---- inside one run (a separate process, one tree first on the path) ---------------------------------------------------

def _relation_value(run):
    return {"shadow": "shadow", "shadow_then_groups": "shadow", "inject:strict": "tri_state"}.get(run)


def _patches(run):
    """What a run of this tree patches around the whole workload (the setting itself is set per individual)."""
    from unittest import mock
    stack = contextlib.ExitStack()
    if run in ("before", "groups"):
        return stack
    from neuroscifi.webcortex import independence
    if run == "inject:strict":
        stack.enter_context(mock.patch.object(independence, "REVIEWED", True))
    return stack


def _set(db, run, now, value=None):
    """The owner's route: webcortex state.set_config (validated). Every run, BEFORE's too, makes the same call at the
    same point (a run that changes nothing restates "enabled" as it is), so each run's state versions count alike and
    the only difference is the setting's own change record (allowed)."""
    from neuroscifi.webcortex import state
    value = _relation_value(run) if value is None else value
    if value is not None and run != "before":
        state.set_config(db, {"independence_relation": value}, now)
    else:
        state.set_config(db, {"enabled": state.get_config(db).enabled}, now)


def _back(db, run, now):
    _set(db, run, now, value="groups" if run == "shadow_then_groups" else None)


def _stamping(run):
    """The worlds harness's own stamp_origins call, given the relation as the orchestrator gives it ("inject:mark":
    also at "groups")."""
    from unittest import mock
    if run in ("before", "groups"):
        return contextlib.nullcontext()
    from neuroscifi.webcortex import claims
    real = claims.stamp_origins

    def stamp(found, documents, *a, **kw):
        return real(found, documents, *a, **(kw | {"relation": True}))
    return mock.patch.object(claims, "stamp_origins", stamp)


def _rows(db) -> dict:
    out = {}
    for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name").fetchall():
        cur = db.execute(f'SELECT * FROM "{name}" ORDER BY rowid' if name != "sqlite_sequence" else
                         f'SELECT * FROM "{name}" ORDER BY name')
        cols = [d[0] for d in cur.description]
        out[name] = [{c: (v.hex() if isinstance(v, bytes) else v) for c, v in zip(cols, r)} for r in cur.fetchall()]
    out["__schema__"] = [r[0] for r in db.execute("SELECT sql FROM sqlite_master ORDER BY name").fetchall()]
    return out


def _printed(path, argvs) -> list:
    """What the commands print, the clock held at FROZEN (they print the time)."""
    from unittest import mock
    from neuroscifi.cli import main
    out = []
    for argv in argvs:
        buf, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(err), \
                mock.patch("time.time", return_value=FROZEN):
            try:
                code = main([*argv, "--db", str(path)])
            except SystemExit as exc:
                code = f"exit {exc.code}"
        out.append({"argv": argv, "code": code, "out": buf.getvalue(), "err": err.getvalue()})
    return out


def _one_world(generated, run) -> dict:
    from contextlib import closing
    from unittest import mock
    from neuroscifi.acceptance.cognition import cycles, sources
    from neuroscifi.instance import store
    looks = []
    real = sources.investigate

    def investigate(db, task, docs, now, *, answer=None):
        out, clusters, origins = real(db, task, docs, now, answer=answer)
        looks.append([task["id"], {k: v for k, v in out.items() if k != "_seconds"}])
        return out, clusters, origins
    with tempfile.TemporaryDirectory(prefix="nsf-compare-relation-") as directory:
        path = Path(directory) / "s.sqlite"
        db = store.create(path, sources.T0 - 31 * sources.DAY, note="compare_independence_relation")
        with closing(db), cycles._environment([sources._Quiet()]), \
                mock.patch.object(sources, "investigate", investigate), _stamping(run):
            r = sources.Run(generated, "shipped", db)
            r.start()
            _set(db, run, sources.T0 - 30 * sources.DAY)
            for c in range(generated["spec"]["cycles"] + 1):
                r.step(c)
            _back(db, run, sources.T0 + 365 * sources.DAY)
            metrics = r.summary()
            metrics.pop("cost", None)
            rows = _rows(db)
            printed = _printed(path, [["web", "show", t] for t, _ in looks] + [["web", "knowledge", "--limit", "1000"]])
    return {"looks": looks, "rows": rows, "metrics": metrics, "printed": printed}


def drive_worlds(run) -> list:
    from neuroscifi.acceptance.cognition import sources
    out = []
    with _patches(run):
        for split in sources.SPLITS:
            spec, generate = sources._public(split)
            for world in spec["worlds"]:
                for seed in spec["seeds"]:
                    out.append({"where": f"{split} {world['name']} seed {seed}", **_one_world(generate(world, seed),
                                                                                                run)})
    return out


def drive_orchestrator(run) -> dict:
    """The offline research benchmark through the real orchestrator; every individual it makes is set the owner's way
    as it is made, and set back for "shadow_then_groups" after its questions pass."""
    from unittest import mock
    from neuroscifi.webcortex.bench import corpus as BC, offline as O
    from neuroscifi.webcortex import claims
    dumps = {}
    real_individual, real_questions, real_close = O._Bench._individual, O._Bench.questions, O._Bench.close

    def individual(self, path):
        db = real_individual(self, path)
        _set(db, run, BC.T0)
        return db

    def questions(self):
        out = real_questions(self)
        _back(self.db, run, self.clock.t)
        return out

    def close(self):
        for label, db in (("main", self.db), ("check", self.check_db), ("memory", self.memory_db)):
            if db is not None:
                dumps[label] = _rows(db)
        tids = [r["task_id"] for r in self.records]
        dumps["printed"] = _printed(self.path, [["web", "show", t] for t in tids] + [["web", "evidence", t] for t in tids]
                                    + [["web", "knowledge", "--limit", "1000"], ["web", "tasks"], ["web", "status"],
                                       ["web", "memory"]])
        dumps["records"] = [{k: v for k, v in r.items() if k not in ("db", "wall_seconds", "db_growth",
                                                                     "cache_growth")} for r in self.records]
        return real_close(self)
    stack = contextlib.ExitStack()
    if run == "inject:mark":
        real_stamp = claims.stamp_origins

        def stamp(found, documents, *a, **kw):
            return real_stamp(found, documents, *a, **(kw | {"relation": True}))
        stack.enter_context(mock.patch.object(claims, "stamp_origins", stamp))
    web = BC.build_web().start()
    web.server.handle_error = lambda *a: None
    try:
        with _patches(run), stack, mock.patch.object(O._Bench, "_individual", individual), \
                mock.patch.object(O._Bench, "questions", questions), mock.patch.object(O._Bench, "close", close), \
                tempfile.TemporaryDirectory(prefix="nsf-compare-relation-") as directory:
            bench = O._Bench(Path(directory), web, False)
            try:
                result = bench.execute()
            finally:
                bench.close()
    finally:
        web.stop()
    dumps["deterministic"] = result["deterministic"]
    return dumps


def drive(part, run, tree, out_path) -> int:
    sys.path.insert(0, tree)
    import neuroscifi            # noqa: F401 - the tree's package is bound before anything else is loaded
    if not str(Path(neuroscifi.__file__).resolve()).startswith(str(Path(tree).resolve())):
        raise SystemExit(f"loaded {neuroscifi.__file__}, not the tree {tree}")
    result = drive_worlds(run) if part == "worlds" else drive_orchestrator(run)
    text = json.dumps(result, sort_keys=True, default=str).replace(str(Path(tree).resolve().parent), "<tree>")
    ids: dict = {}
    text = RANDOM_ID.sub(lambda m: ids.setdefault(m.group(0), f"id#{len(ids)}"), text)
    Path(out_path).write_text(text)
    return 0


# ---- the comparison ----------------------------------------------------------------------------------------------------

def _allowed(value, *, shadow):
    """`value` without what a run of this tree may add (module docstring)."""
    if isinstance(value, list):         # the deletion log: the setting's own change record goes, and with it the
        value = [{k: x for k, x in v.items() if k != "id"} if isinstance(v, dict) and "target_kind" in v else v
                 for v in value if not (isinstance(v, dict) and v.get("target_kind") == "web_setting"
                                        and v.get("target_id") == "independence_relation")]   # rows' numbering
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k == "independence_relation":
                continue
            if shadow and (k in SHADOW_KEYS or (k == "independence" and isinstance(v, dict) and "v" in v)):
                continue
            out[k] = _allowed(v, shadow=shadow)
        return out
    if isinstance(value, list):
        return [_allowed(v, shadow=shadow) for v in value]
    if isinstance(value, str) and value[:1] in "{[":
        try:
            parsed = json.loads(value)
        except ValueError:
            return value
        if isinstance(parsed, (dict, list)):
            return {"<json>": _allowed(parsed, shadow=shadow)}       # compared leaf by leaf
    return value


def _differences(before, after, *, shadow, limit=20):
    """[(where, what)] of the leaves that differ (NOISE leaves ignored)."""
    found = []

    def walk(a, b, where):
        if len(found) >= limit or NOISE.search(where):
            return
        if isinstance(a, dict) and isinstance(b, dict):
            for k in sorted(set(a) | set(b)):
                if k not in a or k not in b:
                    if not NOISE.search(f"{where}/{k}"):
                        found.append((f"{where}/{k}", "only in " + ("this tree" if k in b else BEFORE)))
                else:
                    walk(a[k], b[k], f"{where}/{k}")
        elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
            for n, (x, y) in enumerate(zip(a, b)):
                walk(x, y, f"{where}[{n}]")
        elif a != b:
            found.append((where, f"{str(a)[:160]!r} != {str(b)[:160]!r}"))
    walk(_allowed(before, shadow=shadow), _allowed(after, shadow=shadow), "")
    return found


def compare(part, before, after, *, shadow) -> dict:
    if part == "orchestrator":
        found = _differences(before, after, shadow=shadow)
        return {"compared": 1, "different": int(bool(found)),
                "examples": [{"leaf": w, "difference": d} for w, d in found[:12]]}
    n, differ, examples = 0, 0, []
    for b, a in zip(before, after):
        for what in ("looks", "rows", "metrics", "printed"):
            n += 1
            found = _differences(b[what], a[what], shadow=shadow)
            if found:
                differ += 1
                examples += [{"world": b["where"], "what": what, "leaf": w, "difference": d} for w, d in found[:3]]
    if len(before) != len(after):
        differ += 1
        examples.append({"what": "number of worlds", "difference": f"{len(before)} != {len(after)}"})
    return {"worlds": len(before), "looks": sum(len(b["looks"]) for b in before), "compared": n, "different": differ,
            "examples": examples[:12]}


def _export(directory) -> str:
    target = Path(directory) / "before"
    target.mkdir()
    archive = subprocess.run(["git", "-C", str(ROOT), "archive", BEFORE, "src"], capture_output=True, check=True)
    subprocess.run(["tar", "-x", "-C", str(target)], input=archive.stdout, check=True)
    return str(target / "src")


def _shadow_lists(part, result) -> dict:
    lists = []

    def walk(value):
        if isinstance(value, dict):
            if "shadow_would_hold" in value and isinstance(value["shadow_would_hold"], list):
                lists.append(value)
            for v in value.values():
                walk(v)
        elif isinstance(value, list):
            for v in value:
                walk(v)
    walk([o for w in result for _, o in w["looks"]] if part == "worlds" else result.get("records"))
    return {"admitted": sum(len(x.get("provisional") or []) for x in lists),
            "would_hold": sum(len(x["shadow_would_hold"]) for x in lists),
            "would_admit": sum(len(x.get("shadow_would_admit") or []) for x in lists),
            "reasons": sorted({e.get("reason") for x in lists for e in x["shadow_would_hold"]} - {None})}


def main(argv=None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("parts", nargs="*", choices=tuple(CATCHES), help="all when none is named")
    p.add_argument("--after-tree", default=str(ROOT / "src"), help="the tree compared with BEFORE (default: this one)")
    p.add_argument("--out")
    p.add_argument("--drive", nargs=4, metavar=("PART", "RUN", "TREE", "OUT"), help=argparse.SUPPRESS)
    a = p.parse_args(argv)
    if a.drive:
        return drive(*a.drive)
    parts = a.parts or list(CATCHES)
    out = {"compared_with": BEFORE, "after_tree": a.after_tree}
    failed = False
    with tempfile.TemporaryDirectory(prefix="nsf-compare-relation-") as directory:
        trees = {"before": _export(directory)}
        env = dict(os.environ, PYTHONHASHSEED="0", PYTHONDONTWRITEBYTECODE="1")
        for part in parts:
            procs, files = {}, {}
            for run in RUNS:
                files[run] = Path(directory) / f"{part}-{run.replace(':', '-')}.json"
                tree = trees["before"] if run == "before" else a.after_tree
                procs[run] = subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "--drive", part, run,
                                               tree, str(files[run])], env=env, cwd=directory)
            failures = {run: proc.wait() for run, proc in procs.items()}
            failures = {run: code for run, code in failures.items() if code != 0}
            if failures:
                raise SystemExit(f"the {part} run(s) failed: {failures}")
            results = {run: json.loads(files[run].read_text()) for run in RUNS}
            entry = {run: compare(part, results["before"], results[run], shadow=run.startswith("shadow"))
                     for run in RUNS[1:]}
            entry["shadow"] |= _shadow_lists(part, results["shadow"])
            failed |= any(entry[run]["different"] for run in ("groups", "shadow", "shadow_then_groups"))
            entry["injections_caught"] = {run: entry[run]["different"] > 0 for run in sorted(CATCHES[part])}
            failed |= not all(entry["injections_caught"].values())
            out[part] = entry
    out["injections_not_tested"] = sorted(set(INJECTIONS) - set().union(*(CATCHES[p] for p in parts)))
    out["verdict"] = "fail" if failed else "pass"
    text = json.dumps(out, indent=1, default=str) + "\n"
    if a.out:
        Path(a.out).write_text(text)
    brief = {"compared_with": BEFORE, "verdict": out["verdict"], "injections_not_tested": out["injections_not_tested"]}
    for part in parts:
        brief[part] = {run: ({k: v for k, v in e.items() if k != "examples"} if isinstance(e, dict) and "compared" in e
                             else e) for run, e in out[part].items()}
    sys.stdout.write(json.dumps(brief, default=str) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
