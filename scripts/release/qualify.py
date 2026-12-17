"""The qualified build: release/QUALIFIED.json names the one commit the installer installs, and the sha256 of its source
archive. It is written once, at the release decision (GO); before that it holds nulls and the installer the site
hands out is a development build (it installs main as it is and says so).

    python scripts/release/qualify.py COMMIT [--date YYYY-MM-DD]
        writes release/QUALIFIED.json for COMMIT: its version (the commit's own src/neuroscifi/__init__.py), the
        commit, the sha256 of its archive and the date (today, UTC, unless --date)
    python scripts/release/qualify.py --check
        makes the archive again and compares; exit 1, with the reason, when the file does not describe the commit
    python scripts/release/qualify.py --site-gate COMMIT
        exit 1, with the reason, unless COMMIT descends from the qualified commit and the site's inputs (SITE_INPUTS)
        are those of the qualified commit: the site and the installer it hands out are deployed only from what the
        qualified build includes (.github/workflows/pages.yml runs it)
    python scripts/release/qualify.py --asset DIR
        after the same check, writes the release asset DIR/neuroscifi-<commit>.tar.gz (.github/workflows/pages.yml
        attaches it to the release source-<commit>, where the installer downloads it when git is not there)

The archive is `git archive --format=tar --prefix=neuroscifi-<commit>/ <commit>`, and archive_sha256 is the sha256 of
that uncompressed tar. The tar is the same bytes for a commit on every git of the last decade (git writes each entry
from the tree with the commit's time, a fixed mode and the commit id in a pax header). The gzip around it is not: git
2.38 moved tar.gz from the gzip program to its own compressor, which changed the bytes of every archive (GitHub's
archives changed checksum in January 2023 for that reason), and another zlib may compress differently again. So the
asset is the tar.gz git makes, and the installer checks the sha256 of what it decompresses to. What would change the
tar: .gitattributes (export-ignore, export-subst) and a repository's own attributes file ($GIT_DIR/info/attributes),
and the line-ending settings, which are pinned here (ARCHIVE_CONFIG); this repository has no .gitattributes.

Standard library only; git is the one program it runs."""
from __future__ import annotations

import argparse
import datetime as dt
import gzip
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
QUALIFIED = ROOT / "release" / "QUALIFIED.json"
KEYS = ("version", "commit", "archive_sha256", "qualified_on")
# settings that would change the tar if a person's git had them otherwise
ARCHIVE_CONFIG = ("-c", "core.autocrlf=false", "-c", "core.eol=lf", "-c", "tar.umask=0002")
CHUNK = 1 << 20
# what makes one build of the app: if any of it changes, the version changes (O-5, tests/test_version.py)
BUILD_INPUTS = ("src", "scripts/install/install.sh", "pyproject.toml")
# what scripts/site/build_site.py reads (tests/test_site_gate.py ties this list to its constants)
SITE_INPUTS = ("site", "src/neuroscifi/presence/web", "docs/assets/brand", "docs/assets/screenshots",
               "scripts/install/install.sh", "scripts/site", "scripts/release", "tests/presence/fixtures/sequences.json",
               "docs/release/evidence/site/replays")


class NotQualified(Exception):
    """QUALIFIED.json does not describe its commit (or is not a QUALIFIED.json at all)."""


def read_qualified(path: Path = QUALIFIED) -> dict:
    """The file's four values: all None (nothing qualified yet), or a version, a 40-hex commit, a 64-hex sha256 and
    a YYYY-MM-DD date. Raises NotQualified for anything else."""
    try:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise NotQualified(f"{path} cannot be read ({error})") from error
    if not isinstance(data, dict) or sorted(data) != sorted(KEYS):
        raise NotQualified(f"{path} must hold exactly {', '.join(KEYS)}")
    if all(data[k] is None for k in KEYS):
        return data
    checks = {"version": r"\d+(\.\d+)*((a|b|rc)\d+)?", "commit": r"[0-9a-f]{40}", "archive_sha256": r"[0-9a-f]{64}",
              "qualified_on": r"\d{4}-\d\d-\d\d"}
    for key, pattern in checks.items():
        if not isinstance(data[key], str) or not re.fullmatch(pattern, data[key]):
            raise NotQualified(f"{path}: {key} is {data[key]!r}, not a {key.replace('_', ' ')} (all four are set, "
                               "or all four are null)")
    try:
        dt.date.fromisoformat(data["qualified_on"])
    except ValueError as error:
        raise NotQualified(f"{path}: qualified_on is {data['qualified_on']!r}, not a date") from error
    return data


def archive_name(commit: str) -> str:
    return f"neuroscifi-{commit}.tar.gz"


def _archive(repo: Path, commit: str, fmt: str) -> subprocess.Popen:
    return subprocess.Popen(["git", *ARCHIVE_CONFIG, "-C", str(repo), "archive", f"--format={fmt}",
                             f"--prefix=neuroscifi-{commit}/", commit], stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE)


def _finish(proc: subprocess.Popen, what: str) -> None:
    err = proc.stderr.read().decode(errors="replace").strip()
    if proc.wait() != 0:
        raise NotQualified(f"git archive {what} failed: {err or proc.returncode}")


def tar_sha256(repo: Path, commit: str) -> str:
    """The sha256 of `git archive --format=tar --prefix=neuroscifi-<commit>/ <commit>`, read as it streams."""
    digest = hashlib.sha256()
    proc = _archive(repo, commit, "tar")
    for chunk in iter(lambda: proc.stdout.read(CHUNK), b""):
        digest.update(chunk)
    _finish(proc, commit)
    return digest.hexdigest()


def resolve(repo: Path, commit: str) -> str:
    """The full id of `commit` in `repo` (a commit, not a tag or tree)."""
    done = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", f"{commit}^{{commit}}"],
                          capture_output=True, text=True)
    if done.returncode != 0 or not re.fullmatch(r"[0-9a-f]{40}", done.stdout.strip()):
        raise NotQualified(f"{commit} is not a commit of {repo}")
    return done.stdout.strip()


def version_at(repo: Path, commit: str) -> str:
    """__version__ as the commit's own src/neuroscifi/__init__.py writes it."""
    done = subprocess.run(["git", "-C", str(repo), "show", f"{commit}:src/neuroscifi/__init__.py"],
                          capture_output=True, text=True)
    found = re.search(r'^__version__ = "([^"]+)"$', done.stdout, re.M) if done.returncode == 0 else None
    if not found:
        raise NotQualified(f"{commit} has no src/neuroscifi/__init__.py with a __version__")
    return found[1]


def qualify(repo: Path, commit: str, date: str) -> dict:
    full = resolve(repo, commit)
    return {"version": version_at(repo, full), "commit": full, "archive_sha256": tar_sha256(repo, full),
            "qualified_on": dt.date.fromisoformat(date).isoformat()}


def check(repo: Path, path: Path = QUALIFIED) -> dict:
    """The file, after making the archive again: raises NotQualified, naming what differs, unless it describes its
    commit in `repo` exactly. A file of nulls is returned as it is (nothing to check)."""
    data = read_qualified(path)
    if data["commit"] is None:
        return data
    full = resolve(repo, data["commit"])
    if full != data["commit"]:
        raise NotQualified(f"{data['commit']} resolves to {full}")
    version = version_at(repo, full)
    if version != data["version"]:
        raise NotQualified(f"the commit's version is {version}, the file says {data['version']}")
    digest = tar_sha256(repo, full)
    if digest != data["archive_sha256"]:
        raise NotQualified(f"the archive of {full} has the sha256 {digest}, the file says {data['archive_sha256']} "
                           "(another tree, or attributes that change what git archive writes)")
    return data


def _changed(repo: Path, old: str, new: str, paths: tuple[str, ...]) -> list[str]:
    done = subprocess.run(["git", "-C", str(repo), "diff", "--name-only", old, new, "--", *paths],
                          capture_output=True, text=True)
    if done.returncode != 0:
        raise NotQualified(f"git diff {old[:12]} {new[:12]} failed: {done.stderr.strip()}")
    return done.stdout.split()


def shared_version_reason(repo: Path, head: str, data: dict) -> str | None:
    """Why `head` may not carry its version, or None: it has the qualified version but not the qualified build."""
    if data["commit"] is None or version_at(repo, head) != data["version"]:
        return None
    changed = _changed(repo, data["commit"], head, BUILD_INPUTS)
    if not changed:
        return None
    return (f"this build is not the qualified one but still says {data['version']}: it differs from commit "
            f"{data['commit']} in {', '.join(changed[:5])}{' and more' if len(changed) > 5 else ''}; a changed build "
            "takes a new version")


def site_gate_reason(repo: Path, sha: str, data: dict) -> str | None:
    """Why the site and installer may not be published from `sha`, or None. Nothing qualified is a development build."""
    if data["commit"] is None:
        return None
    if subprocess.run(["git", "-C", str(repo), "merge-base", "--is-ancestor", data["commit"], sha],
                      capture_output=True).returncode != 0:
        return f"{sha} does not descend from the qualified commit {data['commit']}"
    changed = _changed(repo, data["commit"], sha, SITE_INPUTS)
    if changed:
        return (f"the site's inputs changed after the qualified commit {data['commit']} "
                f"({', '.join(changed[:5])}{' and more' if len(changed) > 5 else ''}): "
                "only the qualified build's site is published, so qualify the newer build first")
    return None


def write_asset(repo: Path, data: dict, out: Path) -> Path:
    """out/neuroscifi-<commit>.tar.gz as git makes it, refused unless it decompresses to the qualified tar."""
    out.mkdir(parents=True, exist_ok=True)
    target = out / archive_name(data["commit"])
    proc = _archive(repo, data["commit"], "tar.gz")
    with open(target, "wb") as fh:
        for chunk in iter(lambda: proc.stdout.read(CHUNK), b""):
            fh.write(chunk)
    _finish(proc, data["commit"])
    digest = hashlib.sha256()
    with gzip.open(target, "rb") as fh:
        for chunk in iter(lambda: fh.read(CHUNK), b""):
            digest.update(chunk)
    if digest.hexdigest() != data["archive_sha256"]:
        target.unlink()
        raise NotQualified(f"{target.name} decompresses to the sha256 {digest.hexdigest()}, not the qualified "
                           f"{data['archive_sha256']}")
    return target


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("commit", nargs="?", help="the commit to qualify (writes the file)")
    parser.add_argument("--check", action="store_true", help="make the archive again and compare with the file")
    parser.add_argument("--asset", type=Path, metavar="DIR", help="after the check, write the release asset into DIR")
    parser.add_argument("--site-gate", metavar="COMMIT", help="fail unless the site may be published from COMMIT")
    parser.add_argument("--date", default=dt.datetime.now(dt.timezone.utc).date().isoformat())
    parser.add_argument("--file", type=Path, default=QUALIFIED)
    parser.add_argument("--repo", type=Path, default=ROOT)
    args = parser.parse_args(argv)
    if sum(map(bool, (args.commit, args.check, args.asset, args.site_gate))) != 1:
        parser.error("give a commit, --check, --asset DIR or --site-gate COMMIT")
    try:
        if args.site_gate:
            reason = site_gate_reason(args.repo, resolve(args.repo, args.site_gate), read_qualified(args.file))
            if reason:
                print(f"qualify: {reason}", file=sys.stderr)
                return 1
            return 0
        if args.commit:
            data = qualify(args.repo, args.commit, args.date)
            args.file.parent.mkdir(parents=True, exist_ok=True)
            args.file.write_text(json.dumps(data, indent=1) + "\n", encoding="utf-8")
            print(f"qualified NeuroSciFi {data['version']}: commit {data['commit']}, archive sha256 "
                  f"{data['archive_sha256']} ({args.file})")
            return 0
        data = check(args.repo, args.file)
        if data["commit"] is None:
            print(f"nothing is qualified ({args.file} holds nulls): the installer is a development build")
            return 0
        if args.asset:
            target = write_asset(args.repo, data, args.asset)
            print(target)
            return 0
        print(f"{args.file} describes commit {data['commit']} (NeuroSciFi {data['version']}): its archive's sha256 "
              "is the one recorded")
        return 0
    except NotQualified as error:
        print(f"qualify: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
