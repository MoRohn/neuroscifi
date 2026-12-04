"""CI runs the gate's tests as jobs side by side (scripts/ci_shards.py, .github/workflows/ci.yml) because one job
cannot finish them within its hour on a runner. These tests keep that from losing a test: every test file of the
gate is in exactly one row of the list, a row's slices are the whole row, and the workflow takes its jobs from the
list and nowhere else."""
import importlib.util
import json
from pathlib import Path

import pytest

import ci_slices

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("ci_shards", ROOT / "scripts" / "ci_shards.py")
ci_shards = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ci_shards)

WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text()
CHECK = (ROOT / "scripts" / "check.sh").read_text()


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
