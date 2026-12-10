"""Benchmark adapters (NERVOUS SPEC 17.7): OSWorld, WebArena and AndroidWorld tasks driven through the product, each
benchmark's OWN evaluator deciding success. Evaluator code: it imports the product; the product never imports it.

  common.py        the task, the evaluator's verdict, the result record (no score without the evaluator), the
                   driver (orchestrator.submit -> nervous.runner.run with Policy(learning=...)), the dry run
  osworld.py       OSWorld's example files and meta files; DesktopEnv.evaluate
  webarena.py      WebArena's config files; evaluation_harness.evaluator_router
  androidworld.py  run.py's flags (absl flag file); the task class's is_successful

One command (`python -m neuroscifi.acceptance.nervous.bench BENCHMARK TASK_FILE ...`, see `main`): `--dry-run` reads
and checks the task file and prints the plan, running and importing nothing of the benchmark; without it each task is
driven and one line per result is printed (`common.line`), appended to `--out` as JSON lines when given. A run on a
machine the benchmark does not support stops with its reason before anything is written.
"""

from __future__ import annotations

import argparse
import json
import sys

from . import androidworld, common, osworld, webarena

ADAPTERS = {"osworld": osworld.OSWorld, "webarena": webarena.WebArena, "androidworld": androidworld.AndroidWorld}


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m neuroscifi.acceptance.nervous.bench",
                                     description="Run benchmark tasks through the product; the benchmark's own "
                                                 "evaluator decides success.")
    parser.add_argument("benchmark", choices=sorted(ADAPTERS))
    parser.add_argument("task_file")
    parser.add_argument("--dry-run", action="store_true", help="check the task file and print the plan only")
    parser.add_argument("--learning", choices=("on", "off"), default="on")
    parser.add_argument("--subset", default=None, help="task ids, comma-separated")
    parser.add_argument("--individual", default=None, help="an existing individual (default: a scratch one)")
    parser.add_argument("--options", default=None, help="adapter options as JSON (sites, logged_in, applications, "
                                                        "cua, provider, path_to_vm, packages)")
    parser.add_argument("--out", default=None, help="append results here as JSON lines")
    return parser


def main(argv=None) -> int:
    args = _parser().parse_args(argv)
    adapter = ADAPTERS[args.benchmark]()
    subset = [s for s in (args.subset or "").split(",") if s] or None
    options = json.loads(args.options) if args.options else {}
    learning = args.learning == "on"
    try:
        tasks = adapter.load(args.task_file, subset)
    except common.FormatError as error:
        print(f"not a {args.benchmark} task file: {error}", file=sys.stderr)
        return 2
    if args.dry_run:
        print("\n".join(common.plan(adapter, tasks, options, learning=learning)))
        return 0
    reason = adapter.supported()
    if reason is not None:
        print(reason, file=sys.stderr)
        return 3
    individual = args.individual or common.scratch()
    print(f"individual: {individual}")
    for task in tasks:
        result = common.drive(adapter, task, options=options, learning=learning, individual=individual)
        print(common.line(result))
        if args.out:
            common.write(result, args.out)
    return 0


__all__ = ["ADAPTERS", "main"]
