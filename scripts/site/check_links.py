"""Check the relative links of the README and the guide: every file a link names exists, and every #anchor is a
heading of the file it points into (GitHub's anchor rule). External links are not fetched.

    python scripts/site/check_links.py [FILE.md ...]     default: README.md, docs/README.md, docs/guide/*.md

Exit status 1 and one line per broken link when any is broken."""
from __future__ import annotations

import re
import sys
from pathlib import Path
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[2]
LINK = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)|(?:src|srcset|href)=\"([^\"]+)\"")


def slug(text: str) -> str:
    text = re.sub(r"<[^>]+>", "", text).strip().lower().replace("`", "")
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


def anchors(path: Path) -> set[str]:
    seen: dict[str, int] = {}
    out: set[str] = set()
    fence = False
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.startswith("```"):
            fence = not fence
        m = None if fence else re.match(r"^#{1,6} (.*)$", line)
        if m:
            s = slug(m.group(1))
            n = seen.get(s, 0)
            out.add(s if n == 0 else f"{s}-{n}")
            seen[s] = n + 1
    out.update(re.findall(r'<a (?:id|name)="([^"]+)"', path.read_text(encoding="utf-8")))
    return out


def check(files: list[Path]) -> list[str]:
    bad: list[str] = []
    for f in files:
        text = f.read_text(encoding="utf-8")
        text = re.sub(r"```.*?```", "", text, flags=re.S)
        for m in LINK.finditer(text):
            raw = m.group(1) or m.group(2)
            for target in raw.split(","):
                target = target.strip().split(" ")[0]
                if not target or re.match(r"^(https?:|mailto:|data:)", target):
                    continue
                path, _, frag = target.partition("#")
                dest = f if not path else (f.parent / unquote(path)).resolve()
                if not dest.exists():
                    bad.append(f"{f.relative_to(ROOT)}: missing {target}")
                    continue
                if frag and dest.suffix == ".md" and frag not in anchors(dest):
                    bad.append(f"{f.relative_to(ROOT)}: no heading #{frag} in {dest.relative_to(ROOT)}")
    return bad


def main(argv: list[str]) -> int:
    files = [Path(a).resolve() for a in argv] or [ROOT / "README.md", ROOT / "docs" / "README.md",
                                                 *sorted((ROOT / "docs" / "guide").glob("*.md"))]
    bad = check(files)
    for line in bad:
        print(line)
    print(f"{len(files)} files, {len(bad)} broken links")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
