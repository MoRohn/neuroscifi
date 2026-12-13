"""scripts/release/qualify.py and release/QUALIFIED.json (spec v1, section 5.8): the qualified commit and the sha256 of
its archive, written once at GO, checked again by --check, and the release asset made from the same tar."""
import gzip
import hashlib
import importlib.util
import json
import os
import subprocess
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]


def _load():
    spec = importlib.util.spec_from_file_location("release_qualify", ROOT / "scripts" / "release" / "qualify.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


qualify = _load()


def _git(*args, cwd):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


def _commit(repo: Path, version: str, extra: str = "") -> str:
    (repo / "src" / "neuroscifi").mkdir(parents=True, exist_ok=True)
    (repo / "src" / "neuroscifi" / "__init__.py").write_text(f'__version__ = "{version}"\n')
    (repo / "notes.txt").write_text(f"notes {extra}\n")
    _git("add", "-A", cwd=repo)
    _git("commit", "-qm", f"v{version} {extra}", cwd=repo)
    return _git("rev-parse", "HEAD", cwd=repo)


@pytest.fixture
def repo(tmp_path):
    repo = tmp_path / "repo"
    repo.mkdir()
    _git("init", "-q", "-b", "main", cwd=repo)
    return repo


def test_qualify_records_the_commit_its_version_and_the_sha256_of_its_uncompressed_tar(repo, tmp_path, capsys):
    commit = _commit(repo, "1.0.0rc1")
    out = tmp_path / "QUALIFIED.json"
    assert qualify.main([commit[:10], "--date", "2026-12-20", "--file", str(out), "--repo", str(repo)]) == 0
    tar = subprocess.run(["git", "-C", str(repo), "archive", "--format=tar", f"--prefix=neuroscifi-{commit}/", commit],
                         capture_output=True, check=True).stdout
    assert json.loads(out.read_text()) == {"version": "1.0.0rc1", "commit": commit,
                                           "archive_sha256": hashlib.sha256(tar).hexdigest(),
                                           "qualified_on": "2026-12-20"}
    assert list(json.loads(out.read_text())) == ["version", "commit", "archive_sha256", "qualified_on"]
    assert qualify.tar_sha256(repo, commit) == qualify.tar_sha256(repo, commit)      # the same bytes every time


def test_qualify_check_passes_for_its_commit_after_main_moves_on(repo, tmp_path, capsys):
    commit = _commit(repo, "1.0.0")
    out = tmp_path / "QUALIFIED.json"
    assert qualify.main([commit, "--file", str(out), "--repo", str(repo)]) == 0
    _commit(repo, "1.0.1", "later")                        # control: main moves on, the qualified commit does not
    assert qualify.main(["--check", "--file", str(out), "--repo", str(repo)]) == 0
    assert f"describes commit {commit}" in capsys.readouterr().out


def test_qualify_check_detects_a_changed_tree(repo, tmp_path, capsys):
    commit = _commit(repo, "1.0.0")
    out = tmp_path / "QUALIFIED.json"
    assert qualify.main([commit, "--file", str(out), "--repo", str(repo)]) == 0
    recorded = json.loads(out.read_text())
    other = _commit(repo, "1.0.0", "another tree, same version")
    out.write_text(json.dumps({**recorded, "commit": other}))                        # another tree under the digest
    assert qualify.main(["--check", "--file", str(out), "--repo", str(repo)]) == 1
    assert f"the archive of {other} has the sha256" in capsys.readouterr().err
    out.write_text(json.dumps(recorded))
    (repo / ".git" / "info").mkdir(exist_ok=True)
    (repo / ".git" / "info" / "attributes").write_text("notes.txt export-ignore\n")   # what git archive writes changes
    assert qualify.main(["--check", "--file", str(out), "--repo", str(repo)]) == 1
    assert "attributes that change what git archive writes" in capsys.readouterr().err
    (repo / ".git" / "info" / "attributes").unlink()
    out.write_text(json.dumps({**recorded, "version": "1.0.1"}))
    assert qualify.main(["--check", "--file", str(out), "--repo", str(repo)]) == 1
    assert "the commit's version is 1.0.0, the file says 1.0.1" in capsys.readouterr().err


def test_qualify_asset_is_gits_tar_gz_and_decompresses_to_the_qualified_tar(repo, tmp_path):
    commit = _commit(repo, "1.0.0")
    out = tmp_path / "QUALIFIED.json"
    assert qualify.main([commit, "--file", str(out), "--repo", str(repo)]) == 0
    assert qualify.main(["--asset", str(tmp_path / "dist"), "--file", str(out), "--repo", str(repo)]) == 0
    asset = tmp_path / "dist" / f"neuroscifi-{commit}.tar.gz"
    assert hashlib.sha256(gzip.decompress(asset.read_bytes())).hexdigest() == json.loads(out.read_text())["archive_sha256"]
    with tarfile.open(asset) as tar:
        assert f"neuroscifi-{commit}/src/neuroscifi/__init__.py" in tar.getnames()
    asset.unlink()
    out.write_text(json.dumps({**json.loads(out.read_text()), "archive_sha256": "0" * 64}))
    assert qualify.main(["--asset", str(tmp_path / "dist"), "--file", str(out), "--repo", str(repo)]) == 1
    assert not asset.exists()


def test_qualify_with_nulls_is_a_development_build_and_a_half_filled_file_is_refused(repo, tmp_path, capsys):
    out = tmp_path / "QUALIFIED.json"
    out.write_text(json.dumps({"version": None, "commit": None, "archive_sha256": None, "qualified_on": None}))
    assert qualify.main(["--check", "--file", str(out), "--repo", str(repo)]) == 0
    assert "nothing is qualified" in capsys.readouterr().out
    assert qualify.main(["--asset", str(tmp_path / "dist"), "--file", str(out), "--repo", str(repo)]) == 0
    assert not (tmp_path / "dist").exists()
    for bad in ({"version": "1.0.0", "commit": None, "archive_sha256": None, "qualified_on": None},
                {"version": "1.0.0", "commit": "main", "archive_sha256": "0" * 64, "qualified_on": "2026-12-20"},
                {"version": None, "commit": None, "archive_sha256": None}):
        out.write_text(json.dumps(bad))
        with pytest.raises(qualify.NotQualified):
            qualify.read_qualified(out)


def test_the_committed_qualified_file_is_valid_and_describes_its_commit_when_set():
    data = qualify.read_qualified(ROOT / "release" / "QUALIFIED.json")
    if data["commit"] is not None:
        assert qualify.check(ROOT)["commit"] == data["commit"]
