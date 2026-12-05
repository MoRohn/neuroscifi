"""The macOS suite's results as Markdown, for the job summary ($GITHUB_STEP_SUMMARY) of the macOS workflow.

    python3 scripts/machine_probes/junit_summary.py <folder> [--matrix '<output of scripts/ci_shards.py tests>']

Reads every junit-<row id>.xml under <folder> (the downloaded artifacts) and writes passed, failed, errors and
skipped per row, then the failing test ids: at most MAX_LINES of them; the full list is in the JUnit files. A row of
--matrix with no JUnit file is listed as having no result (its job stopped before pytest wrote one), a JUnit file
that does not parse as unreadable; an
extras-failed.txt beside a JUnit file names the extras that did not install for that row. Standard library only."""
import argparse
import json
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

MAX_LINES = 200
COLUMNS = ("passed", "failed", "errors", "skipped")


def read(path: Path):
    """Counts and failing ids of one JUnit file. A test case with a failure is failed (even with a teardown error
    too); with an error only, an error; skipped, skipped; else passed."""
    counts, failing = dict.fromkeys(COLUMNS, 0), []
    for case in ET.parse(path).getroot().iter("testcase"):
        tags = {child.tag for child in case}
        test_id = f"{case.get('classname', '')}::{case.get('name', '')}"
        if "failure" in tags:
            counts["failed"] += 1
            failing.append(("failed", test_id))
        elif "error" in tags:
            counts["errors"] += 1
            failing.append(("error", test_id))
        elif "skipped" in tags:
            counts["skipped"] += 1
        else:
            counts["passed"] += 1
    return counts, failing


def summary(folder: Path, expected: list) -> str:
    rows, failing, extras, unreadable = {}, [], {}, []
    for path in sorted(folder.rglob("junit-*.xml")):
        row = path.stem[len("junit-"):]
        missing = path.parent / "extras-failed.txt"
        if missing.is_file():
            extras[row] = " ".join(missing.read_text().split())
        try:
            rows[row], failed = read(path)
        except ET.ParseError:                   # cut short (a job stopped while pytest wrote it): listed, not fatal
            unreadable.append(row)
            continue
        failing += [(kind, test_id, row) for kind, test_id in failed]
    out = ["## macOS suite (informational)", "", "| row | " + " | ".join(COLUMNS) + " |",
           "|---" * (len(COLUMNS) + 1) + "|"]
    for row, counts in rows.items():
        out.append(f"| {row} | " + " | ".join(str(counts[c]) for c in COLUMNS) + " |")
    total = {c: sum(counts[c] for counts in rows.values()) for c in COLUMNS}
    out.append("| **total** | " + " | ".join(str(total[c]) for c in COLUMNS) + " |")
    if unreadable:
        out += ["", f"Unreadable JUnit file (cut short?) from {len(unreadable)} row(s): " + ", ".join(unreadable)]
    absent = [row for row in expected if row not in rows and row not in unreadable]
    if absent:
        out += ["", f"No result (no JUnit file) from {len(absent)} row(s): " + ", ".join(absent)]
    if extras:
        out += ["", "Extras that did not install: " + "; ".join(f"{row}: {names}" for row, names in extras.items())]
    if failing:
        out += ["", f"### Failing tests ({len(failing)})", ""]
        out += [f"- {kind} `{test_id}` ({row})" for kind, test_id, row in failing[:MAX_LINES]]
        if len(failing) > MAX_LINES:
            out.append(f"- ... and {len(failing) - MAX_LINES} more: the full list is in the junit-*.xml files of "
                       "this run's artifacts")
    return "\n".join(out) + "\n"


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("folder")
    parser.add_argument("--matrix", default="", help="the matrix JSON; its rows' ids are the rows expected")
    args = parser.parse_args(argv)
    expected = [job["id"] for job in json.loads(args.matrix)["include"]] if args.matrix else []
    sys.stdout.write(summary(Path(args.folder), expected))
    return 0


if __name__ == "__main__":
    sys.exit(main())
