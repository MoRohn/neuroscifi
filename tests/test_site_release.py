"""The release binding of the site (spec v1, section 5.8): scripts/site/build_site.py stamps release/QUALIFIED.json into
the installer it serves, scripts/site/releases.py makes the installer release's SHA256SUMS and the qualified commit's
source release, and .github/workflows/pages.yml publishes nothing from a commit ci has not passed. The workflow cannot
run here: it is read as YAML (a small reader below: PyYAML is not a dependency) and its gate asserted; it is
"unverified until a push" (docs/install/VALIDATION.md)."""
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import zipfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
STAND_IN = ROOT / "tests" / "data" / "site" / "install.sh"
BASE = "https://example.test/neuroscifi/"


def _load(name, rel):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


build_site = _load("site_build_site_release", "scripts/site/build_site.py")
releases = _load("site_releases_release", "scripts/site/releases.py")
NULLS = {"version": None, "commit": None, "archive_sha256": None, "qualified_on": None}
CHOSEN = {"version": "1.0.0", "commit": "c" * 40, "archive_sha256": "d" * 64, "qualified_on": "2026-12-20"}


def _qualified(tmp_path, data):
    path = tmp_path / f"QUALIFIED-{hashlib.sha256(json.dumps(data).encode()).hexdigest()[:8]}.json"
    path.write_text(json.dumps(data))
    return path


def _lines(script: bytes, *keys):
    text = script.decode()
    return {k: re.search(rf"^{k}=(.*)$", text, re.M)[1] for k in keys}


# ---- the stamp --------------------------------------------------------------------------------------------------------

def test_with_nothing_qualified_the_served_installer_is_a_development_build(tmp_path):
    out = tmp_path / "site"
    build_site.build(out, BASE, qualified=_qualified(tmp_path, NULLS))
    committed = build_site.INSTALLER.read_bytes()
    served = (out / "install.sh").read_bytes()
    assert _lines(served, "INSTALLER_VERSION", "RELEASE_VERSION", "APP_COMMIT", "APP_ARCHIVE_SHA256") == {
        "INSTALLER_VERSION": hashlib.sha256(committed).hexdigest()[:12], "RELEASE_VERSION": "", "APP_COMMIT": "",
        "APP_ARCHIVE_SHA256": ""}
    changed = [a for a, b in zip(served.splitlines(), committed.splitlines()) if a != b]
    assert changed == [f"INSTALLER_VERSION={hashlib.sha256(committed).hexdigest()[:12]}".encode()]   # one line


def test_a_qualified_build_is_stamped_into_the_installer_its_zips_and_its_release(tmp_path, capsys):
    path = _qualified(tmp_path, CHOSEN)
    out = tmp_path / "site"
    build_site.build(out, BASE, qualified=path)
    served = (out / "install.sh").read_bytes()
    assert _lines(served, "RELEASE_VERSION", "APP_COMMIT", "APP_ARCHIVE_SHA256") == {
        "RELEASE_VERSION": "1.0.0", "APP_COMMIT": "c" * 40, "APP_ARCHIVE_SHA256": "d" * 64}
    for zip_name, inner in build_site.DOWNLOADS.values():
        with zipfile.ZipFile(out / zip_name) as z:
            info = z.getinfo(inner)
            assert info.date_time == (2026, 12, 20, 0, 0, 0)                            # the day it was qualified
            assert z.read(info) == served.replace(b"\nFROM_DOWNLOAD=0\n", b"\nFROM_DOWNLOAD=1\n")
    dev = tmp_path / "dev"
    build_site.build(dev, BASE, qualified=_qualified(tmp_path, NULLS))
    assert (dev / "install.sh").read_bytes() != served                                    # another release tag, then
    assert releases.main(["files", "--out", str(tmp_path / "rel"), "--qualified", str(path)]) == 0
    tag, title = capsys.readouterr().out.splitlines()
    assert title == f"Installer of NeuroSciFi 1.0.0 ({tag.removeprefix('installer-')})"
    assert (tmp_path / "rel" / "install.sh").read_bytes() == served
    notes = (tmp_path / "rel" / "notes.md").read_text()
    assert f"commit `{'c' * 40}`" in notes and f"`source-{'c' * 40}`" in notes


def test_a_qualified_build_needs_an_installer_that_can_pin_and_a_valid_file(tmp_path):
    with pytest.raises(SystemExit, match="one line RELEASE_VERSION="):
        build_site.build(tmp_path / "a", BASE, installer=STAND_IN, qualified=_qualified(tmp_path, CHOSEN))
    build_site.build(tmp_path / "b", BASE, installer=STAND_IN, qualified=_qualified(tmp_path, NULLS))   # control
    assert (tmp_path / "b" / "install.sh").read_bytes() == STAND_IN.read_bytes()
    for bad in ({**CHOSEN, "commit": None}, {**CHOSEN, "archive_sha256": "x" * 64}, {"commit": "c" * 40}):
        with pytest.raises(SystemExit, match="build_site: "):
            build_site.build(tmp_path / "c", BASE, qualified=_qualified(tmp_path, bad))


def test_the_installer_repository_copy_carries_the_three_empty_lines_and_no_date():
    script = build_site.INSTALLER.read_text()
    for key in ("RELEASE_VERSION", "APP_COMMIT", "APP_ARCHIVE_SHA256"):
        assert script.count(f"\n{key}=\n") == 1, key
    assert script.count("\nINSTALLER_VERSION=unstamped\n") == 1


# ---- the source release -------------------------------------------------------------------------------------------------

def _git(*args, cwd):
    env = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@example.org", "GIT_COMMITTER_NAME": "t",
           "GIT_COMMITTER_EMAIL": "t@example.org"}
    return subprocess.run(["git", *args], cwd=cwd, env=env, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def qualified_repo(tmp_path):
    repo = tmp_path / "repo"
    (repo / "src" / "neuroscifi").mkdir(parents=True)
    (repo / "src" / "neuroscifi" / "__init__.py").write_text('__version__ = "1.0.0"\n')
    _git("init", "-q", "-b", "main", cwd=repo)
    _git("add", "-A", cwd=repo)
    _git("commit", "-qm", "one", cwd=repo)
    commit = _git("rev-parse", "HEAD", cwd=repo)
    path = tmp_path / "QUALIFIED.json"
    assert build_site.qualify.main([commit, "--file", str(path), "--repo", str(repo)]) == 0
    return repo, path, json.loads(path.read_text())


def _api(files, body, **over):
    return {"tag_name": "t", "draft": False, "body": body, **over, "assets": [
        {"name": n, "size": len(d), "state": "uploaded", "digest": "sha256:" + hashlib.sha256(d).hexdigest()}
        for n, d in files.items()]}


def test_the_source_release_holds_the_qualified_archive_and_names_its_sha256(qualified_repo, tmp_path, capsys):
    repo, path, chosen = qualified_repo
    out = tmp_path / "source"
    assert releases.main(["source", "--out", str(out), "--qualified", str(path), "--repo-dir", str(repo)]) == 0
    tag, title = capsys.readouterr().out.splitlines()
    commit = chosen["commit"]
    assert tag == f"source-{commit}" and title == f"NeuroSciFi 1.0.0 source ({commit[:12]})"
    asset = out / f"neuroscifi-{commit}.tar.gz"
    assert (out / "SHA256SUMS").read_text() == f"{hashlib.sha256(asset.read_bytes()).hexdigest()}  {asset.name}\n"
    notes = (out / "notes.md").read_text()
    assert chosen["archive_sha256"] in notes and commit in notes
    files = {asset.name: asset.read_bytes(), "SHA256SUMS": (out / "SHA256SUMS").read_bytes()}
    release = tmp_path / "release.json"
    release.write_text(json.dumps(_api(files, notes)))
    assert releases.main(["verify-source", "--release", str(release), "--dir", str(out), "--qualified", str(path)]) == 0
    capsys.readouterr()
    regzipped = {**files, asset.name: files[asset.name] + b"\0"}         # another gzip of the same tar: a warning
    release.write_text(json.dumps(_api(regzipped, notes)))
    assert releases.main(["verify-source", "--release", str(release), "--dir", str(out), "--qualified", str(path)]) == 0
    assert "::warning::" in capsys.readouterr().out
    release.write_text(json.dumps(_api(files, notes.replace(chosen["archive_sha256"], "0" * 64))))
    assert releases.main(["verify-source", "--release", str(release), "--dir", str(out), "--qualified", str(path)]) == 1
    assert f"its notes do not name {chosen['archive_sha256']}" in capsys.readouterr().out
    release.write_text(json.dumps(_api({asset.name: files[asset.name]}, notes)))
    assert releases.main(["verify-source", "--release", str(release), "--dir", str(out), "--qualified", str(path)]) == 1


def test_no_source_release_before_a_build_is_qualified_and_none_for_an_archive_that_is_not_the_qualified_one(
        qualified_repo, tmp_path, capsys):
    repo, path, chosen = qualified_repo
    nulls = _qualified(tmp_path, NULLS)
    assert releases.main(["source", "--out", str(tmp_path / "s"), "--qualified", str(nulls), "--repo-dir", str(repo)]) == 0
    assert capsys.readouterr().out == "" and not (tmp_path / "s").exists()
    path.write_text(json.dumps({**chosen, "archive_sha256": "0" * 64}))
    assert releases.main(["source", "--out", str(tmp_path / "s"), "--qualified", str(path), "--repo-dir", str(repo)]) == 1
    assert "::error::" in capsys.readouterr().out and not list((tmp_path / "s").glob("*.tar.gz"))


def test_only_installer_releases_are_counted_not_the_source_release():
    listed = [{"id": 1, "tag_name": "source-" + "c" * 40, "draft": False, "published_at": "2026-12-20T00:00:00Z",
               "assets": [{"name": "NeuroSF-Installer-Linux.zip", "download_count": 50}]}]
    assert releases.count_downloads(listed, build_site.dt.datetime(2026, 12, 21, tzinfo=build_site.dt.timezone.utc)) is None


# ---- the workflow ------------------------------------------------------------------------------------------------------

def _scalar(text):
    text = text.strip()
    if text[:1] in "\"'":
        return text[1:text.index(text[0], 1)]
    text = re.sub(r"\s+#.*$", "", text)
    if text.startswith("[") and text.endswith("]"):
        return [part.strip() for part in text[1:-1].split(",") if part.strip()]
    return text


def read_yaml(text):
    """The block YAML GitHub workflows are written in: mappings, "- " lists, | and > blocks, [a, b] lists, quoted
    and plain scalars, comments. Enough for .github/workflows/*.yml; not a general reader."""
    raw = text.splitlines()

    def indent_of(line):
        return len(line) - len(line.lstrip(" "))

    def skip(i):
        while i < len(raw) and (not raw[i].strip() or raw[i].lstrip().startswith("#")):
            i += 1
        return i

    def block_scalar(i, parent, style):
        out = []
        while i < len(raw) and (not raw[i].strip() or indent_of(raw[i]) > parent):
            out.append(raw[i])
            i += 1
        width = min((indent_of(line) for line in out if line.strip()), default=0)
        lines = [line[width:] for line in out]
        while lines and not lines[-1].strip():
            lines.pop()
        return (" ".join(lines) if style.startswith(">") else "\n".join(lines) + "\n"), i

    def node(i, indent):
        i = skip(i)
        if raw[i].lstrip().startswith("- "):
            items = []
            while i < len(raw) and indent_of(raw[i]) == indent and raw[i].lstrip().startswith("- "):
                rest = raw[i][indent + 2:]
                if re.match(r"[\w.-]+:(\s|$)", rest):
                    raw[i] = " " * (indent + 2) + rest
                    value, i = mapping(i, indent + 2)
                else:
                    value, i = _scalar(rest), i + 1
                items.append(value)
                i = skip(i)
            return items, i
        return mapping(i, indent)

    def mapping(i, indent):
        out = {}
        while True:
            i = skip(i)
            if i >= len(raw) or indent_of(raw[i]) != indent or raw[i].lstrip().startswith("- "):
                return out, i
            key, _, rest = raw[i].strip().partition(":")
            rest = rest.strip()
            if rest and rest[0] in "|>":
                out[key], i = block_scalar(i + 1, indent, rest)
            elif rest and not rest.startswith("#"):
                out[key], i = _scalar(rest), i + 1
            else:
                j = skip(i + 1)
                if j < len(raw) and (indent_of(raw[j]) > indent or
                                     (indent_of(raw[j]) == indent and raw[j].lstrip().startswith("- "))):
                    out[key], i = node(j, indent_of(raw[j]))
                else:
                    out[key], i = None, i + 1

    return node(0, 0)[0]


def test_the_yaml_reader_reads_the_constructs_the_workflows_use():
    doc = read_yaml('on:\n  push:\n    branches: [main]   # c\njobs:\n  a:\n    if: >-\n      x &&\n      y\n'
                    '    steps:\n      - uses: o/r@abc # v1\n        with:\n          k: "v # not a comment"\n'
                    '      - run: |\n          echo one\n\n          echo two\n')
    assert doc == {"on": {"push": {"branches": ["main"]}}, "jobs": {"a": {"if": "x && y", "steps": [
        {"uses": "o/r@abc", "with": {"k": "v # not a comment"}}, {"run": "echo one\n\necho two\n"}]}}}
    for path in sorted((ROOT / ".github" / "workflows").glob("*.yml")):
        assert isinstance(read_yaml(path.read_text(encoding="utf-8"))["jobs"], dict), path.name


def test_pages_publishes_nothing_from_a_commit_ci_has_not_passed():
    """Unverified until a push (docs/install/VALIDATION.md): what is checked here is the workflow as written."""
    flow = read_yaml((ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8"))
    on = flow["on"]
    assert "push" not in on and on["workflow_run"] == {"workflows": ["ci"], "types": ["completed"], "branches": ["main"]}
    assert on["schedule"] == [{"cron": "7,22,37,52 * * * *"}] and "workflow_dispatch" in on     # the counter's refresh
    jobs = flow["jobs"]
    gate = jobs["ci"]
    assert "github.event.workflow_run.conclusion == 'success'" in gate["if"]
    assert "github.event.workflow_run.event == 'push'" in gate["if"]
    assert gate["permissions"] == {"actions": "read", "contents": "read"}
    step = next(s for s in gate["steps"] if s.get("id") == "green")
    assert step["env"]["SHA"] == "${{ github.event.workflow_run.head_sha || github.sha }}"
    script = re.sub(r"\s*\\\n\s*", " ", step["run"])                       # shell continuations joined
    for words in ('gh run list --repo "$GITHUB_REPOSITORY" --workflow ci.yml --commit "$1" --event push --branch main '
                  '--status success', 'green "$SHA" ||', 'green "$qualified" ||', 'echo "sha=$SHA" >> "$GITHUB_OUTPUT"'):
        assert words in script, words
    assert script.index('green "$SHA"') < script.index('echo "sha=$SHA"')
    assert gate["outputs"]["sha"] == "${{ steps.green.outputs.sha }}"
    # everything that releases or deploys hangs on the gate's commit
    release, build = jobs["release"], jobs["build"]
    assert release["needs"] == "ci" and "needs.ci.outputs.sha != ''" in release["if"]
    assert release["env"]["SITE_SHA"] == "${{ needs.ci.outputs.sha }}"
    for job in (release, build):
        assert job["steps"][0]["with"]["ref"] == "${{ needs.ci.outputs.sha }}"
    assert build["needs"] == ["ci", "release"] and jobs["deploy"]["needs"] == "build"
    assert jobs["smoke"]["needs"] == "deploy"


def test_pages_release_carries_sha256sums_and_install_sh_and_the_qualified_source_archive():
    flow = read_yaml((ROOT / ".github" / "workflows" / "pages.yml").read_text(encoding="utf-8"))
    steps = flow["jobs"]["release"]["steps"]
    installer = next(s for s in steps if s.get("id") == "release")["run"]
    assert '"$dir/install.sh" "$dir/SHA256SUMS"' in installer and '--target "$SITE_SHA"' in installer
    source = next(s for s in steps if "source release" in s.get("name", ""))
    assert source["if"] == "steps.release.outputs.tag != ''"
    run = source["run"]
    assert run.index("jq -r '.commit // empty' release/QUALIFIED.json") < run.index("releases.py source") < run.index(
        "gh release create") < run.index("releases.py verify-source")
    assert 'git fetch -q --depth 1 origin "$qualified"' in run and '--target "$qualified"' in run
    assert '"$dir/neuroscifi-$qualified.tar.gz" "$dir/SHA256SUMS"' in run
