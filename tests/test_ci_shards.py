"""CI runs the gate's tests as jobs side by side (scripts/ci_shards.py, .github/workflows/ci.yml) because one job
cannot finish them within its hour on a runner. These tests keep that from losing a test: every test file of the
gate is in exactly one row of the list, a row's slices are the whole row, and the workflow takes its jobs from the
list and nowhere else."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

import ci_slices

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ci_shards", ROOT / "scripts" / "ci_shards.py")
ci_shards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ci_shards)

WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
CHECK = (ROOT / "scripts" / "check.sh").read_text()
MACOS = (ROOT / ".github" / "workflows" / "macos.yml").read_text()


def files_of(args: list) -> set:
    """The test files pytest collects for these arguments: folders in depth, files, shell patterns, less --ignore."""
    found, ignored = set(), set()
    for arg in args:
        if arg.startswith("--ignore="):
            ignored.add(ROOT / arg.split("=", 1)[1])
        else:
            assert not arg.startswith("-"), f"an option the coverage check does not understand: {arg}"
            for path in sorted(ROOT.glob(arg)):
                found |= set(path.rglob("test_*.py")) if path.is_dir() else {path}
    return {f for f in found if "__pycache__" not in f.parts and not any(i == f or i in f.parents for i in ignored)}


def gate_files() -> set:
    """What `pytest --ignore=tests/e2e` collects from: every test file under tests/ outside e2e and js."""
    return {f for f in (ROOT / "tests").rglob("test_*.py")
            if "__pycache__" not in f.parts and f.relative_to(ROOT / "tests").parts[0] not in ("e2e", "js")}


def test_every_test_file_of_the_gate_is_in_exactly_one_row():
    rows = {name: files_of(args) for name, args, *_ in ci_shards.TESTS}
    assert all(rows.values()), [name for name, files in rows.items() if not files]
    seen = {}
    for name, files in rows.items():
        for f in files:
            seen.setdefault(f, []).append(name)
    twice = {str(f.relative_to(ROOT)): names for f, names in seen.items() if len(names) > 1}
    missing = sorted(str(f.relative_to(ROOT)) for f in gate_files() - set(seen))
    extra = sorted(str(f.relative_to(ROOT)) for f in set(seen) - gate_files())
    assert (twice, missing, extra) == ({}, [], []), "add the folder to TESTS in scripts/ci_shards.py"


def test_no_test_beside_the_folders_takes_a_name_from_conftest():
    """`conftest` is whichever folder's was loaded last, so in one run with tests/rest the name came from there. What a
    test beside the folders needs of tests/conftest.py it gets from a fixture."""
    found = [f"{path.name}:{n}" for path in sorted((ROOT / "tests").glob("test_*.py"))
             for n, line in enumerate(path.read_text().splitlines(), 1) if re.match(r"\s*(from|import) conftest\b", line)]
    assert found == []


def test_the_browser_row_is_the_whole_browser_folder():
    files = set().union(*(files_of(args) for _name, args, *_ in ci_shards.E2E))
    assert files == {f for f in (ROOT / "tests" / "e2e").glob("test_*.py")}


@pytest.mark.parametrize("rows", [ci_shards.TESTS, ci_shards.E2E])
def test_a_rows_jobs_are_all_of_its_slices_and_every_job_has_its_own_name(rows):
    jobs = ci_shards.jobs(rows)
    assert len({j["id"] for j in jobs}) == len({j["name"] for j in jobs}) == len(jobs)
    assert all(set(j["id"]) <= set("abcdefghijklmnopqrstuvwxyz0123456789-") for j in jobs)   # an artifact's name
    for name, args, slices, unit, _seconds in rows:
        mine = [j for j in jobs if j["args"] == " ".join(args)]
        if slices == 1:
            assert [j["slice"] for j in mine] == [""], name
        else:
            parsed = [ci_slices.parse(j["slice"]) for j in mine]
            assert parsed == [(part, slices, unit == "tests") for part in range(1, slices + 1)], name
    assert json.loads(ci_shards.matrix(rows)) == {"include": jobs}
    assert "\n" not in ci_shards.matrix(rows)                       # one line: it is written to $GITHUB_OUTPUT


def test_the_workflow_takes_its_test_jobs_from_the_list_and_the_gate_keeps_its_one_command():
    assert 'echo "tests=$(python3 scripts/ci_shards.py tests)" >> "$GITHUB_OUTPUT"' in WORKFLOW
    assert 'echo "e2e=$(python3 scripts/ci_shards.py e2e)" >> "$GITHUB_OUTPUT"' in WORKFLOW
    assert "matrix: ${{ fromJSON(needs.plan.outputs.tests) }}" in WORKFLOW
    assert "matrix: ${{ fromJSON(needs.plan.outputs.e2e) }}" in WORKFLOW
    assert WORKFLOW.count("NSF_TEST_SLICE: ${{ matrix.slice }}") == 2          # the tests jobs and the browser jobs
    assert "PYTEST_ARGS: ${{ matrix.args }}" in WORKFLOW and "pytest -q $PYTEST_ARGS" in WORKFLOW
    # the one job that still calls the gate's script leaves the tests to the jobs above, and says so
    assert WORKFLOW.count("bash scripts/check.sh") == 1 and 'NSF_CHECK_NO_PYTEST: "1"' in WORKFLOW
    # for a person the gate is still one command that runs every test
    assert '"$PY" -m pytest -q --ignore=tests/e2e' in CHECK and '[ -z "${NSF_CHECK_NO_PYTEST:-}" ]' in CHECK


# The macOS workflow (brief MS-05) is informational: it runs the same test jobs on macOS, keeps no credentials, uses
# no secrets, and cannot turn a commit red until its gate is switched on. ci.yml is the gate and stays Linux only.
def test_the_macos_workflow_takes_its_test_jobs_from_the_same_list_and_passes_them_as_ci_does():
    assert 'echo "tests=$(python3 scripts/ci_shards.py tests)" >> "$GITHUB_OUTPUT"' in MACOS
    assert "matrix: ${{ fromJSON(needs.plan.outputs.tests) }}" in MACOS
    assert "ci_shards.py e2e" not in MACOS and "needs.plan.outputs.e2e" not in MACOS     # the browser row: Linux only
    assert MACOS.count("NSF_TEST_SLICE: ${{ matrix.slice }}") == 1
    assert "PYTEST_ARGS: ${{ matrix.args }}" in MACOS and "pytest -q $PYTEST_ARGS" in MACOS


def test_every_checkout_of_the_macos_workflow_keeps_no_credentials_and_it_uses_no_secrets():
    code = re.sub(r"(?m)(^|\s)#.*$", "", MACOS)                            # without the comments
    checkouts = code.count("uses: actions/checkout@")
    kept_out = re.findall(r"- uses: actions/checkout@v4\n {8}with:\n {10}persist-credentials: false\n", code)
    assert checkouts == len(kept_out) == code.count("persist-credentials: false") >= 3
    assert "secrets." not in MACOS
    assert "\npermissions:\n  contents: read\nconcurrency:" in MACOS and MACOS.count("permissions:") == 1


def macos_job(job: str) -> str:
    """One job of macos.yml, from its key to the blank line after it."""
    return MACOS.split(f"\n  {job}:\n", 1)[1].split("\n\n  ", 1)[0]


def test_the_macos_workflow_cannot_turn_a_commit_red_until_its_gate_is_switched_on():
    assert not re.search(r"^ {4}continue-on-error:", MACOS, re.M)          # never at job level
    assert re.search(r"^ {8}continue-on-error: \$\{\{ env\.MACOS_SUITE_GATES != '1' \}\}\n {8}timeout-minutes: \d+.*\n"
                     r" {8}run: .*pytest -q", MACOS, re.M)                 # the suite's test step
    assert 'MACOS_SUITE_GATES: "0"' in MACOS


def test_a_hung_test_or_probe_ends_its_step_before_its_job_ends():
    """A job that passes its timeout fails whatever its steps' continue-on-error says: the test step and the probe
    step each have a limit below their job's, so the step ends first and the uploads still run."""
    for job, step in (("suite", r"continue-on-error: \$\{\{ env\.MACOS_SUITE_GATES != '1' \}\}\n {8}"
                                r"timeout-minutes: (\d+).*\n {8}run: .*pytest -q"),
                      ("probes", r"timeout-minutes: (\d+).*\n {8}run: \|\n.*\n.*run_all\.py")):
        text = macos_job(job)
        job_limit = int(re.search(r"^    timeout-minutes: (\d+)", text, re.M).group(1))
        step_limit = re.search(step, text)
        # ten minutes below the job's limit, so the upload that follows still runs after a step that hit its own
        assert step_limit and job_limit - int(step_limit.group(1)) >= 10, job


def test_no_run_on_main_cancels_another_and_other_branches_keep_only_the_newest():
    block = MACOS.split("\nconcurrency:\n", 1)[1].split("\nenv:\n", 1)[0]
    assert block == ("  group: macos-${{ github.ref }}-${{ github.ref == 'refs/heads/main' && github.run_id || "
                     "'latest' }}\n  cancel-in-progress: ${{ github.ref != 'refs/heads/main' }}")


def test_no_expression_is_spliced_into_a_shell_command():
    """Values reach `run:` through `env:` only, so no branch name, commit message or matrix value becomes code."""
    runs, lines = [], MACOS.splitlines()
    for k, line in enumerate(lines):
        found = re.match(r"^( *)(?:- )?run: ?(.*)$", line)
        if not found:
            continue
        indent, body = len(found.group(1)), [found.group(2)]
        if found.group(2).strip() == "|":                                  # a block: its deeper-indented lines
            for deeper in lines[k + 1:]:
                if deeper.strip() and len(deeper) - len(deeper.lstrip()) <= indent:
                    break
                body.append(deeper)
        runs.append("\n".join(body))
    assert len(runs) >= 10
    for body in runs:
        assert "${{" not in body, body
    assert not re.search(r"github\.event\.|github\.head_ref|github\.ref_name", MACOS)


def test_the_macos_workflow_runs_the_probes_on_every_push_and_the_suite_only_nightly_and_by_hand():
    """A push, to main too, starts the one probe job: when every push to main also started 13 suite jobs, GitHub
    cancelled some for lack of a macOS machine and the run ended "failure" for that alone (MS-15.0)."""
    on = MACOS.split("\non:\n", 1)[1].split("\npermissions:", 1)[0]
    assert re.findall(r"^  (\w+):", on, re.M) == ["push", "schedule", "workflow_dispatch"]   # no pull_request
    assert "pull_request" not in MACOS
    def head(job):                                                         # a job's keys before its steps
        return MACOS.split(f"\n  {job}:\n", 1)[1].split("\n    steps:\n", 1)[0]

    nightly_or_by_hand = "github.event_name == 'schedule' || github.event_name == 'workflow_dispatch'"
    assert "if:" not in head("probes")
    assert f"    if: {nightly_or_by_hand}\n" in head("plan") and f"    if: {nightly_or_by_hand}\n" in head("suite")
    assert f"    if: always() && ({nightly_or_by_hand})\n" in head("summary") and "    needs: suite\n" in head("summary")
    assert "refs/heads/main" not in "".join(head(job) for job in ("probes", "plan", "suite", "summary"))
    assert set(re.findall(r"runs-on: (\S+)", MACOS)) == {"macos-26", "ubuntu-latest"}   # named, not macos-latest
    assert "`gh workflow run macos.yml --ref main`" in MACOS                 # the head comment's one-merge evidence


def test_both_macos_jobs_make_the_venv_from_the_python_setup_python_installed():
    """`uv venv -p 3.12` picks an interpreter by uv's own search; the run's venv must be the one setup-python
    installed (its python-path output, through env:), and machine.json then names its sys.version."""
    assert "uv venv .venv -p 3.12" not in MACOS
    for job in ("probes", "suite"):
        text = macos_job(job)
        setup = text.index("- uses: actions/setup-python@v5\n        id: python\n        with:\n")
        venv = text.index('- run: uv venv .venv -p "${SETUP_PYTHON:?setup-python gave no python-path}"\n'
                          "        env:\n          SETUP_PYTHON: ${{ steps.python.outputs.python-path }}\n")
        copied = text.index('- run: cp "$RUNNER_TEMP/machine.json" machine.json\n')
        recorded = text.index("- name: record the venv's Python in machine.json\n")
        install = text.index("- id: install\n")
        assert copied < setup < venv < recorded < install, job
        assert text.count("- run: uv venv") == 1, job


def macos_suite_step() -> str:
    """The suite job's test step, from its name to the end of its env block."""
    return macos_job("suite").split('      - name: the suite (informational', 1)[1].split("\n      - ", 1)[0]


def test_the_macos_suite_runs_under_a_short_temporary_folder_of_its_own_group():
    """macOS binds a local socket path of at most 103 bytes (probe af_unix). pytest resolves --basetemp (on macOS
    /tmp is a link to /private/tmp), names a test's folder by at most 30 characters of its name and a number, and the
    deepest socket of the first run's failures sat at <test folder>/run/neuroscifi/pocket-<16 hex>.sock. A new entry
    takes the group of the folder it is made in (probe tmp_group), so an earlier step of the same job gives the
    suite's folder the account's own group; /tmp itself has a system group."""
    job = macos_job("suite")
    step = macos_suite_step()
    base = re.search(r"pytest -q .*--basetemp=(\S+)", step).group(1)
    tmpdir = re.search(r"\n {10}TMPDIR: (\S+)\n", step + "\n").group(1)
    assert re.fullmatch(r"/tmp/\w+", tmpdir), tmpdir
    assert base.startswith(tmpdir + "/"), (base, tmpdir)
    before, found, after = job.partition("\n      - name: make the suite's own short folder")
    assert found, "no step makes the suite's folder"
    assert "      - name: the suite (informational" not in before, "the folder is made after the suite step"
    made, _, rest = after.partition("\n      - ")
    assert "      - name: the suite (informational" in "\n      - " + rest
    end = r"(?=\s|&&|$)"                      # the folder exactly: /tmp/nx is not /tmp/n
    mkdir = re.search(rf"mkdir -p {re.escape(tmpdir)}{end}", made)
    chgrp = re.search(rf'chgrp "\$\(id -gn\)" {re.escape(tmpdir)}{end}', made)
    assert mkdir and chgrp and mkdir.start() < chgrp.start(), made
    longest = len("/private" + base) + 1 + 30 + 2 + len("/run/neuroscifi/pocket-0123456789abcdef.sock")
    assert longest <= 103, longest


def test_the_macos_junit_file_carries_the_output_of_failing_tests_only():
    """On the suite step's command line, not in pyproject.toml: the Linux gate's runs stay as they are."""
    run = re.search(r"\n {8}run: (.*pytest -q.*)\n", macos_suite_step()).group(1)
    assert "-o junit_logging=all -o junit_log_passing_tests=False" in run and '--junitxml="$JUNIT"' in run
    assert "junit_" not in (ROOT / "pyproject.toml").read_text() and "junit_" not in WORKFLOW


def test_ci_yml_stays_linux_only():
    assert set(re.findall(r"runs-on: (\S+)", WORKFLOW)) == {"ubuntu-latest"} and "macos" not in WORKFLOW


class Item:
    def __init__(self, file, name):
        self.file, self.name = file, name

    def __repr__(self):
        return f"{self.file}::{self.name}"


ITEMS = [Item(f, f"t{k}") for f, count in (("a.py", 3), ("b.py", 1), ("c.py", 4), ("d.py", 2), ("e.py", 1))
         for k in range(count)]


@pytest.mark.parametrize("unit", ["", ":tests"])
@pytest.mark.parametrize("n", [1, 2, 3, 4, 7, 12])
def test_the_slices_of_a_run_are_disjoint_and_together_the_whole_run_in_order(n, unit):
    kept = [ci_slices.split(ITEMS, f"{i}/{n}{unit}", lambda item: item.file) for i in range(1, n + 1)]
    for mine, dropped in kept:
        assert sorted(mine + dropped, key=ITEMS.index) == ITEMS                # nothing lost, nothing twice
        assert mine == sorted(mine, key=ITEMS.index)                           # collection order kept
    assert sorted((item for mine, _ in kept for item in mine), key=ITEMS.index) == ITEMS


def test_a_slice_by_file_keeps_each_files_tests_together_and_a_slice_by_test_does_not():
    first, _ = ci_slices.split(ITEMS, "1/2", lambda item: item.file)
    assert [repr(item) for item in first] == ["a.py::t0", "a.py::t1", "a.py::t2", "c.py::t0", "c.py::t1", "c.py::t2",
                                              "c.py::t3", "e.py::t0"]
    second, _ = ci_slices.split(ITEMS, "2/2", lambda item: item.file)
    assert {item.file for item in second} == {"b.py", "d.py"}
    by_test, _ = ci_slices.split(ITEMS, "2/3:tests", lambda item: item.file)
    assert [repr(item) for item in by_test] == ["a.py::t1", "c.py::t0", "c.py::t3", "e.py::t0"]


@pytest.mark.parametrize("spec", ["", "0/3", "4/3", "1/0", "2", "1/3:files", "a/b", "1/3 tests", "-1/3"])
def test_a_slice_that_is_not_a_part_of_a_whole_is_refused_in_words(spec):
    with pytest.raises(ValueError, match="NSF_TEST_SLICE must look like"):
        ci_slices.parse(spec)


def test_the_hook_slices_only_when_asked(monkeypatch):
    """tests/conftest.py's hook, called as pytest calls it: no variable, nothing changes; a slice, the rest is
    reported as deselected; a bad value stops the run as a usage error."""
    hook = _root_conftest().pytest_collection_modifyitems
    dropped = []

    class Config:
        class hook:                                                            # noqa: N801 (pytest's own name)
            @staticmethod
            def pytest_deselected(items):
                dropped.extend(items)

    class Collected(Item):
        @property
        def path(self):
            return Path(self.file)

    items = [Collected(i.file, i.name) for i in ITEMS]
    monkeypatch.delenv("NSF_TEST_SLICE", raising=False)
    run = list(items)
    hook(Config, run)
    assert run == items and dropped == []
    monkeypatch.setenv("NSF_TEST_SLICE", "2/2")
    hook(Config, run)
    assert {i.file for i in run} == {"b.py", "d.py"} and len(run) + len(dropped) == len(items)
    monkeypatch.setenv("NSF_TEST_SLICE", "3/2")
    with pytest.raises(pytest.UsageError, match="NSF_TEST_SLICE must look like"):
        hook(Config, list(items))


def _root_conftest():
    spec = importlib.util.spec_from_file_location("nsf_root_conftest", ROOT / "tests" / "conftest.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
