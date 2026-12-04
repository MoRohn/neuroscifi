"""The quality gate collects every folder under tests/ except e2e and js in ONE pytest run (scripts/check.sh, CI).
The test folders are not packages, so pytest imports each test file under its bare name: two files with the same
name in two folders cannot both be collected ("import file mismatch"), and the whole run stops before a single test.
That is how tests/mcs/test_cli.py beside tests/webcortex/test_cli.py kept CI red from the MCS merge (dc64085) until
this test: run folder by folder, as on the reference host, nothing shows it."""
from pathlib import Path

TESTS = Path(__file__).resolve().parent
NOT_IN_THE_GATE = ("e2e", "js")          # pyproject.toml norecursedirs; e2e has its own run (scripts/e2e.sh)


def clashes(root: Path) -> dict:
    """{file name: [folders]} for the test files of the gate that share a name across folders that are not packages."""
    folders = {}
    for path in sorted(root.rglob("test_*.py")):
        rel = path.relative_to(root)
        if rel.parts[0] in NOT_IN_THE_GATE or "__pycache__" in rel.parts or (path.parent / "__init__.py").exists():
            continue
        folders.setdefault(path.name, []).append(str(rel.parent))
    return {name: where for name, where in folders.items() if len(where) > 1}


def test_no_two_test_files_of_the_gate_share_a_name():
    assert clashes(TESTS) == {}, "rename one of each pair: pytest cannot collect both in one run"


def test_a_shared_name_is_found_and_a_package_or_a_folder_outside_the_gate_is_not(tmp_path):
    for folder in ("a", "b", "e2e", "pkg"):
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "test_same.py").write_text("")
    (tmp_path / "pkg" / "__init__.py").write_text("")
    (tmp_path / "a" / "test_only_here.py").write_text("")
    assert clashes(tmp_path) == {"test_same.py": ["a", "b"]}
