"""Runs every platform probe of this folder, each in its own process with a time limit, and keeps what each printed.

    python scripts/machine_probes/run_all.py [--only-safe] [--out DIR] [--timeout SECONDS] [--grace SECONDS]
                                             [--dir PROBES]

--only-safe leaves out the probes that change the machine (_common.DESTRUCTIVE; they refuse off a GitHub-hosted
macOS runner anyway). Writes <name>.json per probe and run_all.json into --out (default probe-out), which the
workflow uploads. Exits 1 when a probe CRASHED: it raised, exited non-zero, passed its time limit, or printed anything
but one record of the shape _common.emit() writes. "unsupported" and "refused" are answers; a crash is not, and a
broken probe must not pass as a recorded fact. A crash keeps the end of the probe's stderr; its stdout is not kept.

A probe past --timeout (300 s; every probe's worst case is below it, _common's docstring) gets SIGTERM, which the
destructive probes turn into their cleanup (bootout, account deletion, stopping helpers; further SIGTERMs are then
ignored), and SIGKILL only if it is still there --grace seconds (10; the workflow passes 100, above the longest
cleanup, listener_owner's 97 s) later. Files whose name starts with "_" and the three tools here are not probes."""
import argparse
import json
import signal
import subprocess
import sys
from pathlib import Path

from _common import DESTRUCTIVE, RECORD_KEYS, STATUSES

TOOLS = {"run_all", "junit_summary", "collect"}


def probes(folder: Path) -> list:
    return sorted(p.stem for p in folder.glob("*.py") if not p.stem.startswith("_") and p.stem not in TOOLS)


def problem(name: str, stdout: str):
    """Why this is not one record of the probe `name`, or None when it is; the record is returned too."""
    lines = [line for line in stdout.splitlines() if line.strip()]
    if len(lines) != 1:
        return f"{len(lines)} lines on stdout, not one JSON object", None
    try:
        record = json.loads(lines[0])
    except ValueError:
        return "stdout is not JSON", None
    if not isinstance(record, dict) or set(record) != RECORD_KEYS:
        shape = sorted(record) if isinstance(record, dict) else type(record).__name__
        return f"not a probe record ({shape})", None
    if record["probe"] != name or record["status"] not in STATUSES or not isinstance(record["facts"], dict):
        return f"probe {record['probe']!r}, status {record['status']!r}", None
    return None, record


def run_one(path: Path, timeout: float, grace: float):
    """(returncode, stdout, stderr, why it was stopped or None)."""
    process = subprocess.Popen([sys.executable, str(path)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        stdout, stderr = process.communicate(timeout=timeout)
        return process.returncode, stdout, stderr, None
    except subprocess.TimeoutExpired:
        process.send_signal(signal.SIGTERM)
    try:
        stdout, stderr = process.communicate(timeout=grace)
        return process.returncode, stdout, stderr, f"no answer within {timeout:g} s; stopped with SIGTERM"
    except subprocess.TimeoutExpired:
        process.kill()
        stdout, stderr = process.communicate()
        return process.returncode, stdout, stderr, (f"no answer within {timeout:g} s; still there {grace:g} s after "
                                                    "SIGTERM, killed")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only-safe", action="store_true")
    parser.add_argument("--out", default="probe-out")
    parser.add_argument("--timeout", type=float, default=300)
    parser.add_argument("--grace", type=float, default=10)
    parser.add_argument("--dir", default=str(Path(__file__).resolve().parent))
    args = parser.parse_args(argv)
    folder, out = Path(args.dir), Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for name in probes(folder):
        if args.only_safe and name in DESTRUCTIVE:
            continue
        code, stdout, stderr, stopped = run_one(folder / f"{name}.py", args.timeout, args.grace)
        why, record = (stopped, None) if stopped else problem(name, stdout)
        if not stopped and code != 0:
            why = f"exit status {code}" + (f"; {why}" if why else "")
        if why:
            results[name] = {"crashed": why}
            (out / f"{name}.crash.txt").write_text(f"{why}\n--- end of stderr\n"
                                                    + "\n".join(stderr.splitlines()[-40:]) + "\n")
        else:
            results[name] = {"status": record["status"]}
            (out / f"{name}.json").write_text(json.dumps(record, indent=1, sort_keys=True) + "\n")
        print(f"{name}: {results[name].get('status') or 'CRASHED: ' + results[name]['crashed']}", flush=True)
    crashed = sorted(name for name, result in results.items() if "crashed" in result)
    (out / "run_all.json").write_text(json.dumps({"only_safe": args.only_safe, "probes": results, "crashed": crashed},
                                                 indent=1, sort_keys=True) + "\n")
    if crashed:
        print(f"{len(crashed)} probe(s) crashed: {', '.join(crashed)} (see {out}/<name>.crash.txt)")
        return 1
    print(f"{len(results)} probe(s) answered")
    return 0


if __name__ == "__main__":
    sys.exit(main())
