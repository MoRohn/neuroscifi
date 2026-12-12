"""The installer's GitHub releases and the downloads counter of the guided page (docs/site/README.md, "The downloads
counter"). .github/workflows/pages.yml runs it; GitHub itself is reached only through `gh` in that workflow.

    python scripts/site/releases.py files --out DIR
        the release's four files (each zip and its .sha256, the bytes the site serves) and notes.md into DIR; prints
        the tag, then the title
    python scripts/site/releases.py verify --release RELEASE.json --dir DIR [--annotate warning]
        RELEASE.json is GET /repos/OWNER/NAME/releases/tags/TAG: its assets must be exactly DIR's four files, uploaded,
        each of the same size and, where GitHub gives one, the same sha256 digest. Nothing is downloaded.
    python scripts/site/releases.py page-tag --page get.html --repo OWNER/NAME
        the tag both Download buttons of a built guided page point at (they must agree); prints it
    python scripts/site/releases.py drafts --releases PAGES.json --tag TAG
        warns (::warning::) about draft releases named TAG: what a `gh release create` stopped halfway leaves behind
    python scripts/site/releases.py count --releases PAGES.json --out downloads.json
        PAGES.json is `gh api --paginate repos/OWNER/NAME/releases?per_page=100`; exits 1 when nothing was counted
    python scripts/site/releases.py decide --event EVENT [--new _site/downloads.json] [--live FILE]
        prints deploy=true or deploy=false, then reason="...": a scheduled run deploys only when the live site's
        downloads.json shows another count, another tag or other site inputs, or was counted more than STALE ago

A release is made once per installer and kept: replacing an asset would reset GitHub's count of it. The tag is
build_site.release_tag(), so the page and the release always agree. Standard library only."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_site  # noqa: E402  (beside this file)

ASSET = re.compile(r"^NeuroSF-Installer-([A-Za-z0-9]+)\.zip$")
# a scheduled run deploys a count this old even when it is unchanged, so "Counted" is never more than about a day old
# while counting works (the schedule runs every 15 minutes, so the page's time stays under about 23 h 15 min)
STALE = dt.timedelta(hours=23)


def release_title(script: bytes, tag: str) -> str:
    """"Installer 2026-12-11 (a1b2c3d4e5f6)": the installer's own INSTALLER_VERSION date and the tag's hash."""
    stamp = re.search(rb"^INSTALLER_VERSION=(\S+)$", script, re.M)
    version = stamp[1].decode() if stamp else "undated"
    return f"Installer {version} ({tag.removeprefix(build_site.TAG_PREFIX)})"


def release_notes(files: dict[str, bytes], base_url: str = build_site.DEFAULT_BASE) -> str:
    sums = "".join(files[f"{zip_name}.sha256"].decode() for zip_name, _ in build_site.DOWNLOADS.values())
    return (f"The installer the guided page hands out: {base_url}get/\n\n"
            "- `NeuroSF-Installer-Linux.zip` holds `Install-NeuroSF.sh`, for a 64-bit Linux computer.\n"
            "- `NeuroSF-Installer-Mac.zip` holds `Install-NeuroSF.command`, for a Mac with Apple silicon "
            "(Beta only on Mac Studio: not yet verified on a real one, no guarantee).\n\n"
            "Each is `scripts/install/install.sh` with one line changed, `FROM_DOWNLOAD=1`. sha256:\n\n"
            f"```\n{sums}```\n\n"
            "Made by `.github/workflows/pages.yml` and never replaced: a changed installer gets a new release, so "
            "GitHub's download count of each file is kept, and the page's counter adds up every installer release.\n")


def check_release(release: dict, files: dict[str, bytes]) -> list[str]:
    """What is wrong with `release` (the API's release object) for these files; [] when it carries exactly them."""
    problems = []
    assets = {a.get("name"): a for a in release.get("assets") or []}
    for name in sorted(set(assets) - set(files)):
        problems.append(f"{name}: on the release, not in this build")
    for name, data in sorted(files.items()):
        asset = assets.get(name)
        if asset is None:
            problems.append(f"{name}: missing from the release")
            continue
        if asset.get("state", "uploaded") != "uploaded":
            problems.append(f"{name}: not fully uploaded (state {asset.get('state')!r})")
        if asset.get("size") != len(data):
            problems.append(f"{name}: {asset.get('size')} bytes on the release, {len(data)} in this build")
        digest = asset.get("digest")
        want = "sha256:" + hashlib.sha256(data).hexdigest()
        if digest is not None and digest != want:
            problems.append(f"{name}: digest {digest} on the release, {want} in this build")
    if release.get("draft"):
        problems.append("the release is a draft")
    return problems


class _Buttons(HTMLParser):
    """The href of every <a> whose class list holds btn-dl, whatever the order of its attributes."""

    def __init__(self, html: str):
        super().__init__(convert_charrefs=True)
        self.hrefs: list[str] = []
        self.feed(html)

    def handle_starttag(self, tag, attrs):
        a = {k: v or "" for k, v in attrs}
        if tag == "a" and "btn-dl" in a.get("class", "").split():
            self.hrefs.append(a.get("href", ""))


def page_release_tag(html: str, repo: str) -> str:
    """The tag both Download buttons point at, https://github.com/REPO/releases/download/TAG/ZIP."""
    address = re.compile(r"https://github\.com/" + re.escape(repo) + r"/releases/download/("
                         + re.escape(build_site.TAG_PREFIX) + r"[0-9a-f]{12})/(.+)")
    hrefs = _Buttons(html).hrefs
    tags = set()
    for zip_name, _ in build_site.DOWNLOADS.values():
        found = [m[1] for m in map(address.fullmatch, hrefs) if m and m[2] == zip_name]
        if len(found) != 1:
            raise SystemExit(f"releases: the page has {len(found)} Download buttons for {zip_name} on {repo}'s releases")
        tags.update(found)
    if len(tags) != 1:
        raise SystemExit(f"releases: the Download buttons point at different releases: {sorted(tags)}")
    return tags.pop()


def draft_warnings(releases: list[dict], tag: str) -> list[str]:
    """Draft releases named `tag`. `gh release create` makes a draft, uploads the files, then publishes it; stopped in
    between, it leaves a draft that GET .../releases/tags/TAG does not see (a draft has no tag yet), so the next run
    makes the release again and the draft stays behind, uncounted, until someone deletes it."""
    return [f"a draft release named {tag} (id {r.get('id')}) is left over from a creation that stopped halfway: "
            "it is not counted; delete it on GitHub" for r in releases if r.get("draft") and r.get("tag_name") == tag]


def parse_pages(text: str) -> list[dict]:
    """Every release in `gh api --paginate` output: one JSON array per page, written one after the other."""
    decoder, releases, at = json.JSONDecoder(), [], 0
    while True:
        while at < len(text) and text[at].isspace():
            at += 1
        if at == len(text):
            return releases
        page, at = decoder.raw_decode(text, at)
        if not isinstance(page, list):
            raise ValueError(f"a page of releases is a JSON array, not {type(page).__name__}")
        releases.extend(page)


def count_downloads(releases: list[dict], now: dt.datetime) -> dict | None:
    """GitHub's download_count summed over the NeuroSF-Installer-*.zip assets of every published release whose tag
    starts with "installer-" (each release once, however the pages fell); the Linux and Mac parts; when the first
    counted release was published; when this was counted. None when no such release exists: nothing was counted."""
    total = linux = mac = 0
    first: str | None = None
    seen: set = set()
    for release in releases:
        key = release.get("id", release.get("tag_name"))
        if (key in seen or release.get("draft") or not release.get("published_at")
                or not str(release.get("tag_name", "")).startswith(build_site.TAG_PREFIX)):
            continue
        assets = [(ASSET.match(str(a.get("name", ""))), a) for a in release.get("assets") or []]
        assets = [(m[1], a) for m, a in assets if m]
        if not assets:
            continue
        seen.add(key)
        first = min(first or release["published_at"], release["published_at"])
        for system, asset in assets:
            n = asset.get("download_count") or 0
            if not isinstance(n, int) or n < 0:
                raise ValueError(f"{asset.get('name')}: download_count {n!r}")
            total += n
            linux += n if system == "Linux" else 0
            mac += n if system == "Mac" else 0
    if not seen:
        return None
    return {"total": total, "linux": linux, "mac": mac, "releases": len(seen), "since": first,
            "counted_at": now.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")}


def should_deploy(event: str, new: dict | None, live: dict | None, now: dt.datetime) -> tuple[bool, str]:
    """A push or a run by hand always deploys. A scheduled run (new: the downloads.json it built) deploys only when the
    live site's downloads.json shows no count, another release tag, other site inputs (a commit that changed nothing
    the site is made from does not count; a push whose deployment failed does), another count, or a count older than
    STALE."""
    if event != "schedule":
        return True, f"a {event} run always deploys"
    if new is None:
        return False, "nothing was counted: the live site keeps what it shows"
    if not isinstance(live, dict) or "total" not in live:
        return True, "the live site shows no count"
    if live.get("tag") != new["tag"]:
        return True, f"the live site points at {live.get('tag')}, this build at {new['tag']}"
    if live.get("inputs") != new["inputs"]:
        return True, "the site's inputs changed since the live site was built"
    shown = tuple(live.get(k) for k in ("total", "linux", "mac"))
    counted = tuple(new[k] for k in ("total", "linux", "mac"))
    if shown != counted:
        return True, f"the count changed: {shown} -> {counted}"
    try:
        age = now - build_site._when(live.get("counted_at"))
    except ValueError:
        return True, "the live site's count has no readable time"
    if age > STALE:
        return True, f"the live count is {age.total_seconds() / 3600:.1f} h old"
    return False, f"the live site already shows {new['total']}, counted {age.total_seconds() / 60:.0f} min ago"


def _json_or_none(path: Path | None) -> dict | None:
    if path is None or not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except ValueError:
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("files")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--installer", type=Path, default=build_site.INSTALLER)
    p = sub.add_parser("verify")
    p.add_argument("--release", type=Path, required=True)
    p.add_argument("--dir", type=Path, required=True)
    p.add_argument("--annotate", choices=("error", "warning"), default="error",
                   help="how a mismatch is annotated (a scheduled run warns)")
    p = sub.add_parser("page-tag")
    p.add_argument("--page", type=Path, required=True)
    p.add_argument("--repo", required=True)
    p = sub.add_parser("drafts")
    p.add_argument("--releases", type=Path, required=True)
    p.add_argument("--tag", required=True)
    p = sub.add_parser("count")
    p.add_argument("--releases", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("decide")
    p.add_argument("--event", required=True)
    p.add_argument("--new", type=Path)
    p.add_argument("--live", type=Path)
    args = parser.parse_args(argv)

    if args.cmd == "files":
        script = args.installer.read_bytes()
        files = build_site.installer_files(script)
        tag = build_site.release_tag(files)
        args.out.mkdir(parents=True, exist_ok=True)
        for name, data in files.items():
            (args.out / name).write_bytes(data)
        (args.out / "notes.md").write_text(release_notes(files), encoding="utf-8")
        print(tag)
        print(release_title(script, tag))
        return 0
    if args.cmd == "verify":
        release = json.loads(args.release.read_text(encoding="utf-8"))
        names = [f for zip_name, _ in build_site.DOWNLOADS.values() for f in (zip_name, f"{zip_name}.sha256")]
        files = {name: (args.dir / name).read_bytes() for name in names}
        problems = check_release(release, files)
        for problem in problems:
            print(f"::{args.annotate}::release {release.get('tag_name')}: {problem}")
        unchecked = [a["name"] for a in release.get("assets") or [] if a.get("name") in files and a.get("digest") is None]
        for name in unchecked:
            print(f"::warning::release {release.get('tag_name')}: GitHub gives no digest for {name}; its size matched")
        if not problems:
            print(f"release {release.get('tag_name')}: its {len(files)} files are this build's")
        return 1 if problems else 0
    if args.cmd == "page-tag":
        print(page_release_tag(args.page.read_text(encoding="utf-8"), args.repo))
        return 0
    if args.cmd == "drafts":
        for warning in draft_warnings(parse_pages(args.releases.read_text(encoding="utf-8")), args.tag):
            print(f"::warning::{warning}")
        return 0
    if args.cmd == "count":
        counts = count_downloads(parse_pages(args.releases.read_text(encoding="utf-8")), dt.datetime.now(dt.timezone.utc))
        if counts is None:
            print("no installer release to count", file=sys.stderr)
            return 1
        args.out.write_text(json.dumps(counts, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        print(f"{counts['total']} downloads ({counts['linux']} Linux, {counts['mac']} Mac) over "
              f"{counts['releases']} release(s) since {counts['since']}")
        return 0
    deploy, reason = should_deploy(args.event, _json_or_none(args.new), _json_or_none(args.live),
                                   dt.datetime.now(dt.timezone.utc))
    print(f"deploy={'true' if deploy else 'false'}")
    print(f"reason={json.dumps(' '.join(reason.split()))}")      # one line, quoted: a safe step output
    return 0


if __name__ == "__main__":
    sys.exit(main())
