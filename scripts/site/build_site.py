"""Build the NeuroSciFi product website (GitHub Pages) into one static folder.

    python scripts/site/build_site.py [--out _site] [--base-url https://morohn.github.io/neuroscifi/] [--require-installer]

The site is the files under site/ plus what it borrows from the product itself, copied here so that the two never
drift apart:

- the Presence entity: the production ES modules of src/neuroscifi/presence/web (planner, motion engine, renderer and
  every module they import), copied unchanged into app/; the page drives them with illustrative states;
- the design system: ui.css (tokens, type, controls), theme.css (the entity's colours and the emblem) and
  theme-boot.js (light or dark before first paint), copied unchanged into app/;
- the brand: the brain emblem and favicons from docs/assets/brand;
- the screenshots: the README's own pictures from docs/assets/screenshots (taken from the real console and Pocket);
- the installer: scripts/install/install.sh, served at the site root as install.sh beside install.sh.sha256; its
  sha256 is written into the guided page (get/) in place of {{INSTALL_SHA256}}. Without the script the page is built
  with its checksum line hidden, unless --require-installer is given (the deployment gives it): then the build fails.

Standard library only. Every reference in the output is relative, so the site works under the repository's
/neuroscifi/ path on GitHub Pages and from any local folder; --base-url is used only for the absolute addresses that
social cards and the sitemap need."""
from __future__ import annotations

import argparse
import hashlib
import re
import shutil
import sys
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


def build(out: Path, base_url: str, installer: Path | None = INSTALLER, require_installer: bool = False) -> list[str]:
    """Build the site into `out` (emptied first). `installer`: the install script to serve as install.sh (None or a
    missing file: the guided page hides its checksum line; with `require_installer`, a missing file is an error)."""
    if not base_url.endswith("/"):
        base_url += "/"
    script = installer.read_bytes() if installer is not None and installer.is_file() else None
    if script is None and require_installer:
        raise SystemExit(f"build_site: {installer} is missing (--require-installer: the guided page needs it)")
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

    sha = hashlib.sha256(script).hexdigest() if script is not None else ""
    subs = {"{{BASE_URL}}": base_url, "{{INSTALL_SHA256}}": sha, "{{INSTALL_SHA_HIDDEN}}": "" if sha else "hidden"}
    if script is not None:
        (out / "install.sh").write_bytes(script)
        (out / "install.sh.sha256").write_text(f"{sha}  install.sh\n", encoding="utf-8")   # sha256sum -c reads it
        written += ["install.sh", "install.sh.sha256"]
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
    parser.add_argument("--require-installer", action="store_true",
                        help="fail when scripts/install/install.sh is missing (the deployment passes it)")
    args = parser.parse_args(argv)
    files = build(args.out.resolve(), args.base_url, require_installer=args.require_installer)
    print(f"built {len(files)} files into {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
