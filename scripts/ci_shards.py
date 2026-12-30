"""The quality gate's tests as CI runs them: as jobs side by side.

    python scripts/ci_shards.py tests    the matrix of the workflow's `tests` job, as JSON on one line
    python scripts/ci_shards.py e2e      the matrix of its `e2e` job
    python scripts/ci_shards.py          both, one job per line, to read

Why. `bash scripts/check.sh` runs every test outside tests/e2e in one pytest run. On the reference host that is about
70 minutes; a GitHub runner is about three times slower on the MCS acceptance tests, and the one job was cancelled at
its 60-minute limit with about 500 of 13 575 tests done (run 47355674897, 2026-12-04; tests/acceptance/
test_mcs_final.py alone needs about an hour there). So the workflow runs the same tests as the jobs below, each well
inside the hour, and scripts/check.sh stays the one command for a person.

Each row is one pytest run cut into `slices` jobs by NSF_TEST_SLICE (tests/ci_slices.py): by test file, or by test
for the one file that is too long by itself. tests/test_ci_shards.py fails when a test file of the gate is in no
row or in two, so a new folder under tests/ cannot stay out of CI unnoticed. The times are the reference host's, to
judge a row's size; a runner needs about three times as long."""
import json
import re
import sys

# name, pytest arguments, slices, what a slice counts, seconds on the reference host (2026-12-04)
TESTS = [
    ("acceptance, MCS final", ["tests/acceptance/test_mcs_final.py"], 3, "tests", 1306),
    ("acceptance", ["tests/acceptance", "--ignore=tests/acceptance/test_mcs_final.py"], 2, "files", 717),
    ("mcs", ["tests/mcs"], 2, "files", 614),
    ("webcortex", ["tests/webcortex"], 2, "files", 523),
    # 5,181 cases together reached the runner's hour at 94% (50095957184). Keep the files intact.
    ("artifacts, instance", ["tests/artifacts", "tests/instance", "tests/sleep", "tests/learning"], 3, "files", 265),
    ("console, inference, presence, uat", ["tests/console", "tests/inference", "tests/presence", "tests/uat"], 2,
     "files", 542),
    ("top level, voice", ["tests/test_*.py", "tests/voice"], 1, "files", 337),
    ("nervous, machine, foresight, dialogue", ["tests/nervous", "tests/machine", "tests/foresight", "tests/dialogue"], 1,
     "files", 110),
    # Apart from the row above: with these two folders in it, one process passed 10 GB. 409 s is an upper bound,
    # measured with tests/dialogue in the same process (2026-12-29).
    ("growth, rest", ["tests/growth", "tests/rest"], 1, "files", 409),
]
E2E = [
    ("browser", ["tests/e2e"], 4, "files", 2400),
]


def jobs(rows: list) -> list:
    """One {id, name, args, slice} per job; `slice` is NSF_TEST_SLICE, empty for a row that is one job; `id` is
    the name in a form an artifact may carry."""
    out = []
    for name, args, slices, unit, _seconds in rows:
        for part in range(1, slices + 1):
            out.append({
                "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") + (f"-{part}of{slices}" if slices > 1 else ""),
                "name": name if slices == 1 else f"{name}, {part} of {slices}",
                "args": " ".join(args),
                "slice": "" if slices == 1 else f"{part}/{slices}" + (":tests" if unit == "tests" else ""),
            })
    return out


def matrix(rows: list) -> str:
    return json.dumps({"include": jobs(rows)}, separators=(",", ":"))


if __name__ == "__main__":
    which = sys.argv[1] if len(sys.argv) > 1 else ""
    if which == "tests":
        print(matrix(TESTS))
    elif which == "e2e":
        print(matrix(E2E))
    elif which == "":
        for label, rows in (("tests", TESTS), ("e2e", E2E)):
            for job in jobs(rows):
                print(f"{label}: {job['name']}: NSF_TEST_SLICE={job['slice'] or '(none)'} pytest -q {job['args']}")
    else:
        sys.exit(f"usage: {sys.argv[0]} [tests|e2e]")
