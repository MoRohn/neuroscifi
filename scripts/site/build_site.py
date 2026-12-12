"""Build the NeuroSciFi product website (GitHub Pages) into one static folder.

    python scripts/site/build_site.py [--out _site] [--base-url https://morohn.github.io/neuroscifi/]

The site is the files under site/ plus what it borrows from the product itself, copied here so that the two never
drift apart:

- the Presence entity: the production ES modules of src/neuroscifi/presence/web (planner, motion engine, renderer and
  every module they import), copied unchanged into app/; the page drives them with illustrative states;
- the design system: ui.css (tokens, type, controls), theme.css (the entity's colours and the emblem) and
  theme-boot.js (light or dark before first paint), copied unchanged into app/;
- the brand: the brain emblem and favicons from docs/assets/brand;
- the screenshots: the README's own pictures from docs/assets/screenshots (taken from the real console and Pocket);
- the installer: scripts/install/install.sh, served at the site root as install.sh beside install.sh.sha256 (the
  terminal way), and as the two downloads the guided page (get/) offers: NeuroSF-Installer-Linux.zip holding
  "Install-NeuroSF.sh" and NeuroSF-Installer-Mac.zip holding "Install-NeuroSF.command". Each is install.sh with one
  line changed, FROM_DOWNLOAD=0 to FROM_DOWNLOAD=1 (opened with a double-click, it finds itself a terminal window).
  The zips are byte-reproducible (fixed date, stored, mode 0755 recorded for Unix so Archive Utility and GNOME's
  extractor keep the file runnable), each with a <zip>.sha256 beside it. The guided page gets every sha256 and the
  zips' sizes in place of {{INSTALL_SHA256}}, {{LINUX_ZIP_SHA256}}, {{MAC_ZIP_SHA256}}, {{LINUX_ZIP_SIZE}} and
  {{MAC_ZIP_SIZE}}. The page's main action is a download, so a build without the installer fails.
- the release: the Download buttons do not point at the site's copies but at the same zips on the repository's GitHub
  release for this installer, https://github.com/<repo>/releases/download/<tag>/<zip>, where GitHub counts each
  download. The tag is release_tag(): "installer-" and the first 12 hex digits of the sha256 of the two .sha256 files,
  Linux then Mac (`cat NeuroSF-Installer-Linux.zip.sha256 NeuroSF-Installer-Mac.zip.sha256 | sha256sum`), so a change
  to the zips' bytes makes a new release and an old one is never replaced. scripts/site/releases.py makes and checks the
  release and counts the downloads (.github/workflows/pages.yml).
- the count (--downloads PATH, the JSON releases.py count writes): one line under the download, "N downloads of the
  installer since DATE", and a sentence in the terminal way; the same numbers, with the tag and the build's inputs
  digest, go to downloads.json at the site root. Without --downloads neither the line nor the sentence nor
  downloads.json is there. The inputs digest (inputs_digest()) covers every file the site is made from, this script,
  the address and the repository, but not the count: a scheduled run compares it with the live site's to tell whether
  the site itself would change. --release-tag names the tag the workflow's release job made and checked; the build
  fails if this build's own tag is another.

Standard library only. Every reference in the output is relative, so the site works under the repository's
/neuroscifi/ path on GitHub Pages and from any local folder; --base-url is used only for the absolute addresses that
social cards and the sitemap need."""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import re
import shutil
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SITE = ROOT / "site"
WEB = ROOT / "src" / "neuroscifi" / "presence" / "web"
BRAND = ROOT / "docs" / "assets" / "brand"
SHOTS = ROOT / "docs" / "assets" / "screenshots"
INSTALLER = ROOT / "scripts" / "install" / "install.sh"
DEFAULT_BASE = "https://morohn.github.io/neuroscifi/"
DEFAULT_REPO = "MoRohn/neuroscifi"
TAG_PREFIX = "installer-"

# The entity modules the page imports; their own imports are followed (import_closure).
ENTRY_MODULES = ("planner.mjs", "motion.mjs", "renderer.mjs", "behavior.mjs", "contracts.mjs", "theme.mjs")
APP_FILES = ("ui.css", "theme.css", "theme-boot.js")
BRAND_FILES = {
    "neuroscifi-emblem-light.svg": "emblem-light.svg",
    "neuroscifi-emblem-dark.svg": "emblem-dark.svg",
    "raster/favicon-32.png": "favicon-32.png",
    "raster/apple-touch-icon-180.png": "apple-touch-icon-180.png",
    "neuroscifi-icon.svg": "icon.svg",
    "raster/social-preview-1280x640.png": "social-preview.png",
}
# The README's pictures the site shows (webp: the smaller of the two encodings the screenshot script writes).
SHOT_NAMES = ("hero", "console-research", "voice", "pocket-phone", "pocket-tablet", "setup-console",
              "console-sleep-report", "omnimind-chart")
# The downloads: (zip, the file inside it). One line of install.sh differs in each.
DOWNLOADS = {"LINUX": ("NeuroSF-Installer-Linux.zip", "Install-NeuroSF.sh"),
             "MAC": ("NeuroSF-Installer-Mac.zip", "Install-NeuroSF.command")}
MARKER, MARKER_ON = b"\nFROM_DOWNLOAD=0\n", b"\nFROM_DOWNLOAD=1\n"
IMPORT = re.compile(r"""^\s*(?:import|export)\s[^;]*?\sfrom\s+['"](\./[^'"]+)['"]""", re.M)


def import_closure(entries: tuple[str, ...]) -> list[str]:
    """Every module under WEB that the entries import, directly or not (relative imports only), sorted."""
    seen: set[str] = set()
    todo = list(entries)
    while todo:
        name = todo.pop()
        if name in seen:
            continue
        path = WEB / name
        if not path.is_file():
            raise SystemExit(f"build_site: {path} is missing (imported by the entity)")
        seen.add(name)
        for spec in IMPORT.findall(path.read_text(encoding="utf-8")):
            todo.append(spec[2:])
    return sorted(seen)


def downloadable(script: bytes) -> bytes:
    """install.sh as the downloads carry it: its one FROM_DOWNLOAD=0 line set to 1, nothing else changed."""
    if script.count(MARKER) != 1:
        raise SystemExit("build_site: the installer must hold exactly one line FROM_DOWNLOAD=0 (the downloads set it to 1)")
    return script.replace(MARKER, MARKER_ON)


def zip_one(name: str, data: bytes, date: tuple[int, int, int]) -> bytes:
    """A zip holding one runnable file, the same bytes on every build: a fixed date, stored (no compressor whose output
    could change between zlib versions), and mode 0755 recorded for Unix (create_system 3)."""
    info = zipfile.ZipInfo(name, date_time=(*date, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (0o100755 << 16)        # a regular file, rwxr-xr-x
    info.compress_type = zipfile.ZIP_STORED
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(info, data)
    return buf.getvalue()


def installer_files(script: bytes) -> dict[str, bytes]:
    """The two downloads made from install.sh, each with its .sha256 (the form sha256sum -c reads): the four files the
    site serves beside install.sh and the installer's GitHub release carries, byte for byte."""
    copy = downloadable(script)
    stamp = re.search(rb"^INSTALLER_VERSION=(\d{4})-(\d{2})-(\d{2})$", script, re.M)
    date = tuple(int(x) for x in stamp.groups()) if stamp else (1980, 1, 1)
    files: dict[str, bytes] = {}
    for zip_name, inner in DOWNLOADS.values():
        data = zip_one(inner, copy, date)
        files[zip_name] = data
        files[f"{zip_name}.sha256"] = f"{hashlib.sha256(data).hexdigest()}  {zip_name}\n".encode()
    return files


def release_tag(files: dict[str, bytes]) -> str:
    """The release's tag: "installer-" and the first 12 hex digits of the sha256 of the two .sha256 files, Linux then
    Mac. Anyone can check it: cat NeuroSF-Installer-Linux.zip.sha256 NeuroSF-Installer-Mac.zip.sha256 | sha256sum."""
    sums = b"".join(files[f"{zip_name}.sha256"] for zip_name, _ in DOWNLOADS.values())
    return TAG_PREFIX + hashlib.sha256(sums).hexdigest()[:12]


def load_counts(path: Path) -> dict:
    """The count releases.py wrote: whole numbers total >= linux + mac, the first release's and the count's times."""
    try:
        counts = json.loads(path.read_text(encoding="utf-8"))
        numbers = [counts[k] for k in ("total", "linux", "mac", "releases")]
        for key in ("since", "counted_at"):
            _when(counts[key])
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f"build_site: {path} is not a downloads count ({error})") from error
    if not all(isinstance(n, int) and not isinstance(n, bool) and n >= 0 for n in numbers) or \
            counts["linux"] + counts["mac"] > counts["total"] or counts["releases"] < 1:
        raise SystemExit(f"build_site: {path} holds impossible numbers")
    return counts


def _when(stamp: str) -> dt.datetime:
    """A GitHub time (2026-12-12T14:07:31Z) as an aware UTC datetime."""
    if not isinstance(stamp, str) or not stamp.endswith("Z"):
        raise ValueError(f"not a UTC time: {stamp!r}")
    return dt.datetime.fromisoformat(stamp[:-1]).replace(tzinfo=dt.timezone.utc)


def _day(when: dt.datetime) -> str:
    return f"{when.day}\u00a0{when:%b}\u00a0{when:%Y}"


def downloads_words(n: int) -> str:
    """1 download, 2 downloads, 1,284 downloads (a comma between thousands)."""
    return f"{n:,} download{'' if n == 1 else 's'}"


def downloads_html(counts: dict | None) -> tuple[str, str]:
    """The line under the download and the sentence in the terminal way; both empty without a count."""
    if counts is None:
        return "", ""
    since, at = _when(counts["since"]), _when(counts["counted_at"])
    total = downloads_words(counts["total"])
    number, words = total.split(" ", 1)
    line = (f'<p class="dl-count" id="dl-count"><span class="dl-n">{number}</span> {words} of the installer since '
            f'<time datetime="{since:%Y-%m-%d}">{_day(since)}</time>'
            f' <span class="dl-at">Counted <time datetime="{at:%Y-%m-%dT%H:%MZ}">{_day(at)}, {at:%H:%M}\u00a0UTC</time>'
            f'</span></p>')
    note = (" The count under the button adds up GitHub's download count of every installer release, from the first one, "
            f"published on {_day(since)}. It is checked about every 15&nbsp;minutes (sometimes later), and the page "
            "is updated when it changes and at least once a day, so a <q>Counted</q> time more than a day old means "
            "counting has stopped. It counts downloads, not people or installs: repeated and automated downloads are "
            "in it, and downloads from this site before that first release are not.")
    return line, note


def size_words(n: int) -> str:
    """A download's size as the page says it: kB, rounded up (1 kB = 1000 bytes)."""
    return f"{-(-n // 1000)}\u00a0kB"


def inputs_digest(sources: dict[str, str], base_url: str, repo: str, tag: str) -> str:
    """One sha256 for what the site is made from: each output path with the sha256 of the bytes it was made from, this
    script's own bytes, the address, the repository and the release tag. The count is not part of it."""
    record = {"files": dict(sorted(sources.items())), "build_site.py": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              "base_url": base_url, "repo": repo, "tag": tag}
    return hashlib.sha256(json.dumps(record, sort_keys=True).encode()).hexdigest()


def build(out: Path, base_url: str, installer: Path = INSTALLER, downloads: Path | None = None,
          repo: str = DEFAULT_REPO, release: str | None = None) -> list[str]:
    """Build the site into `out` (emptied first). `installer`: the install script to serve as install.sh and, with its
    FROM_DOWNLOAD line set to 1, as the two downloads; the build fails without it. `downloads`: the count to show (none:
    no counter); `repo`: the GitHub repository whose release the Download buttons point at; `release`: the tag that
    release was checked under, which must be this build's own."""
    if not base_url.endswith("/"):
        base_url += "/"
    if not installer.is_file():
        raise SystemExit(f"build_site: {installer} is missing (the guided page's downloads are made from it)")
    if not re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", repo):
        raise SystemExit(f"build_site: {repo!r} is not a GitHub repository (OWNER/NAME)")
    script = installer.read_bytes()
    files = installer_files(script)
    tag = release_tag(files)
    if release is not None and release != tag:
        raise SystemExit(f"build_site: the release checked is {release}, but this build's downloads are {tag}")
    counts = load_counts(downloads) if downloads is not None else None
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written: list[str] = []
    sources: dict[str, str] = {}      # output path -> sha256 of what it was made from (inputs_digest)

    def put(src: Path, rel: str, text_sub: dict[str, str] | None = None) -> None:
        dst = out / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if text_sub is not None:
            text = src.read_text(encoding="utf-8")
            for key, value in text_sub.items():
                text = text.replace(key, value)
            dst.write_text(text, encoding="utf-8")
        else:
            shutil.copyfile(src, dst)
        written.append(rel)
        sources[rel] = hashlib.sha256(src.read_bytes()).hexdigest()

    def served(rel: str, data: bytes) -> str:
        """`data` at `rel`, with `rel`.sha256 beside it in the form sha256sum -c and shasum -a 256 -c read."""
        sha = hashlib.sha256(data).hexdigest()
        (out / rel).write_bytes(data)
        (out / f"{rel}.sha256").write_text(f"{sha}  {rel}\n", encoding="utf-8")
        written.extend([rel, f"{rel}.sha256"])
        sources[rel] = sha
        return sha

    line, note = downloads_html(counts)
    subs = {"{{BASE_URL}}": base_url, "{{INSTALL_SHA256}}": served("install.sh", script),
            "{{RELEASE_DOWNLOAD}}": f"https://github.com/{repo}/releases/download/{tag}/",
            "{{RELEASE_PAGE}}": f"https://github.com/{repo}/releases/tag/{tag}",
            "{{DOWNLOADS_LINE}}": line, "{{DOWNLOADS_NOTE}}": note}
    for key, (zip_name, _inner) in DOWNLOADS.items():
        data = files[zip_name]
        subs[f"{{{{{key}_ZIP_SHA256}}}}"] = served(zip_name, data)
        subs[f"{{{{{key}_ZIP_SIZE}}}}"] = size_words(len(data))
    for src in sorted(SITE.rglob("*")):
        if src.is_file():
            rel = src.relative_to(SITE).as_posix()
            textual = src.suffix in {".html", ".xml", ".txt", ".webmanifest", ".css", ".mjs", ".js", ".json"}
            put(src, rel, subs if textual else None)
    for name in import_closure(ENTRY_MODULES):
        put(WEB / name, f"app/{name}")
    for name in APP_FILES:
        put(WEB / name, f"app/{name}")
    for src_name, dst_name in BRAND_FILES.items():
        put(BRAND / src_name, f"brand/{dst_name}")
    for stem in SHOT_NAMES:
        for theme in ("light", "dark"):
            put(SHOTS / f"{stem}-{theme}.webp", f"img/{stem}-{theme}.webp")
    (out / ".nojekyll").write_text("", encoding="utf-8")   # serve app/ and every file as is
    written.append(".nojekyll")
    if counts is not None:
        record = {**counts, "tag": tag, "inputs": inputs_digest(sources, base_url, repo, tag)}
        (out / "downloads.json").write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        written.append("downloads.json")
    return sorted(written)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "_site")
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    parser.add_argument("--downloads", type=Path, help="the downloads count (scripts/site/releases.py count)")
    parser.add_argument("--repo", default=DEFAULT_REPO, help="OWNER/NAME of the repository with the releases")
    parser.add_argument("--release-tag", help="the tag of the release checked for this build (must be its own)")
    args = parser.parse_args(argv)
    files = build(args.out.resolve(), args.base_url, downloads=args.downloads, repo=args.repo, release=args.release_tag)
    print(f"built {len(files)} files into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
