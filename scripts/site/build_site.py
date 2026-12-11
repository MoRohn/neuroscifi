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

Standard library only. Every reference in the output is relative, so the site works under the repository's
/neuroscifi/ path on GitHub Pages and from any local folder; --base-url is used only for the absolute addresses that
social cards and the sitemap need."""
from __future__ import annotations

import argparse
import hashlib
import io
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


def size_words(n: int) -> str:
    """A download's size as the page says it: kB, rounded up (1 kB = 1000 bytes)."""
    return f"{-(-n // 1000)}\u00a0kB"


def build(out: Path, base_url: str, installer: Path = INSTALLER) -> list[str]:
    """Build the site into `out` (emptied first). `installer`: the install script to serve as install.sh and, with its
    FROM_DOWNLOAD line set to 1, as the two downloads; the build fails without it."""
    if not base_url.endswith("/"):
        base_url += "/"
    if not installer.is_file():
        raise SystemExit(f"build_site: {installer} is missing (the guided page's downloads are made from it)")
    script = installer.read_bytes()
    copy = downloadable(script)
    stamp = re.search(rb"^INSTALLER_VERSION=(\d{4})-(\d{2})-(\d{2})$", script, re.M)
    date = tuple(int(x) for x in stamp.groups()) if stamp else (1980, 1, 1)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written: list[str] = []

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

    def served(rel: str, data: bytes) -> str:
        """`data` at `rel`, with `rel`.sha256 beside it in the form sha256sum -c and shasum -a 256 -c read."""
        sha = hashlib.sha256(data).hexdigest()
        (out / rel).write_bytes(data)
        (out / f"{rel}.sha256").write_text(f"{sha}  {rel}\n", encoding="utf-8")
        written.extend([rel, f"{rel}.sha256"])
        return sha

    subs = {"{{BASE_URL}}": base_url, "{{INSTALL_SHA256}}": served("install.sh", script)}
    for key, (zip_name, inner) in DOWNLOADS.items():
        data = zip_one(inner, copy, date)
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
    return sorted(written)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=ROOT / "_site")
    parser.add_argument("--base-url", default=DEFAULT_BASE)
    args = parser.parse_args(argv)
    files = build(args.out.resolve(), args.base_url)
    print(f"built {len(files)} files into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
