"""Move the line numbers of docs/ui/feature-parity.json back onto the code they cite, after code above them moved.

    python scripts/ui/reanchor_feature_parity.py                   dry run: print `row id: file old -> new`
    python scripts/ui/reanchor_feature_parity.py --write           save the new numbers
    python scripts/ui/reanchor_feature_parity.py --from-git HEAD   also move rows that cite a line without a `match`
    python scripts/ui/reanchor_feature_parity.py --file PATH ...   only rows citing PATH (repeatable) are looked at

Only `current.line` of a row (`destinations[]`) ever changes; every other byte of the file stays as it is (the
numbers are replaced in the text, and the result is checked to parse to the same inventory with only those numbers
changed). Afterwards run scripts/ui/render_feature_parity.py, which writes FEATURE_PARITY.md from the JSON.

Two kinds of row:

- A row with `current.match` (the limits): the gate (tests/console/test_feature_parity_inventory.py,
  test_limit_values_are_written_on_the_line_they_cite) requires the match on the cited line. When it is not there,
  the nearest line that holds it is taken. The tool refuses (exit 1, nothing written) when the match is nowhere in
  the file, or when two lines at the same distance hold it.
- A row without `match`: the gate only checks that the line is inside the file, so the text cannot say where the
  row belongs. With --from-git REF, such a row is moved by the hunks of `git diff REF` for its file, but only when the
  row cites the same file and line in REF's inventory (so it was written against REF's code) and that line is not
  itself changed; the line's text in REF and at the new number must be equal. A row whose cited line was changed or
  removed refuses; a row that is new or changed since REF, or whose file is new, is listed as not moved (its author
  anchored it against the working tree). Without --from-git these rows are not looked at.

A row with a `match` that occurs on more than one line of its file can be moved onto the wrong occurrence by "nearest
line". With --from-git such a row is moved by the diff as above (and must still hold its match there); without it,
by the nearest line. Either way it is listed as "check by hand".

With --file, only rows citing one of the given files are considered, moved, or able to refuse; the others are left
as they are and not reported.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = Path("docs/ui/feature-parity.json")
HUNK = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@", re.M)


def nearest(lines: list[str], match: str, line: int) -> tuple[int | None, str | None]:
    """The 1-based line nearest to `line` that holds `match`, or (None, why)."""
    hits = [i + 1 for i, text in enumerate(lines) if match in text]
    if not hits:
        return None, "the match is in no line of the file"
    best = min(abs(h - line) for h in hits)
    closest = [h for h in hits if abs(h - line) == best]
    if len(closest) > 1:
        return None, f"lines {closest[0]} and {closest[1]} hold the match at the same distance"
    return closest[0], None


def hunks(diff: str) -> list[tuple[int, int, int, int]]:
    """(old start, old count, new start, new count) of each hunk of a `git diff -U0`."""
    return [(int(a), int(b or 1), int(c), int(d or 1))
            for a, b, c, d in HUNK.findall(diff)]


def moved(line: int, parts: list[tuple[int, int, int, int]]) -> int | None:
    """Where old line `line` is after the hunks, or None when the hunks change or remove it."""
    shift = 0
    for old, old_n, _new, new_n in parts:
        if old_n == 0:                  # lines inserted after old line `old`
            if line <= old:
                break
            shift += new_n
            continue
        if line < old:
            break
        if line <= old + old_n - 1:
            return None
        shift += new_n - old_n
    return line + shift


def git(root: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout


def plan(doc: dict, root: Path, ref: str | None = None, ref_doc: dict | None = None, files=None):
    """(changes, refusals, not_moved, by_hand). changes: [(row index, id, file, old, new)]. `files`: the cited paths
    to consider (None: all)."""
    changes, refusals, skipped, by_hand = [], [], [], []
    cited_at_ref = {r["id"]: (r["current"]["file"], r["current"]["line"]) for r in (ref_doc or {}).get("destinations", [])}
    texts, diffs, old_texts = {}, {}, {}

    def by_diff(row, file, line, lines):
        """(new line, refusal, not-moved note) from the hunks of `git diff ref` for the file."""
        if cited_at_ref.get(row["id"]) != (file, line):
            return None, None, f"{row['id']}: {file}:{line}: not cited so at {ref} (new or changed since): not moved"
        if file not in diffs:
            try:
                old_texts[file] = git(root, "show", f"{ref}:{file}").splitlines()
            except subprocess.CalledProcessError:
                old_texts[file] = None
            diffs[file] = hunks(git(root, "diff", "--no-color", "--no-ext-diff", "-U0", ref, "--", file)) \
                if old_texts[file] is not None else None
        if diffs[file] is None:
            return None, None, f"{row['id']}: {file}:{line}: the file is not in {ref}: not moved"
        new = moved(line, diffs[file])
        if new is None:
            return None, f"{row['id']}: {file}:{line}: that line was changed or removed since {ref}", None
        old_text = old_texts[file][line - 1] if line <= len(old_texts[file]) else None
        if not (1 <= new <= len(lines)) or old_text is None or lines[new - 1] != old_text:
            return None, f"{row['id']}: {file}:{line} -> {new}: the text there is not the text cited at {ref}", None
        return new, None, None

    for index, row in enumerate(doc["destinations"]):
        cur = row["current"]
        file, line = cur["file"], cur["line"]
        if files is not None and Path(file) not in files:
            continue
        if file not in texts:
            texts[file] = (root / file).read_text().splitlines()
        lines = texts[file]
        if "match" in cur:
            hits = [i + 1 for i, text in enumerate(lines) if cur["match"] in text]
            if len(hits) > 1:
                by_hand.append(f"{row['id']}: {file}:{line}: {cur['match']!r} is on lines {', '.join(map(str, hits))}")
                if ref is not None and cited_at_ref.get(row["id"]) == (file, line):
                    new, refused, _ = by_diff(row, file, line, lines)
                    if refused is None and cur["match"] not in lines[new - 1]:
                        refused = f"{row['id']}: {file}:{line} -> {new}: the match is not on the line the diff gives"
                    if refused is not None:
                        refusals.append(refused)
                    elif new != line:
                        changes.append((index, row["id"], file, line, new))
                    continue
            if 1 <= line <= len(lines) and cur["match"] in lines[line - 1]:
                continue
            new, why = nearest(lines, cur["match"], line)
            if new is None:
                refusals.append(f"{row['id']}: {file}:{line}: {why} ({cur['match']!r})")
            else:
                changes.append((index, row["id"], file, line, new))
            continue
        if ref is None:
            continue
        new, refused, note = by_diff(row, file, line, lines)
        if note is not None:
            skipped.append(note)
        elif refused is not None:
            refusals.append(refused)
        elif new != line:
            changes.append((index, row["id"], file, line, new))
    return changes, refusals, skipped, by_hand


def patched(raw: str, doc: dict, changes) -> str:
    """The file's text with each changed row's `"line": old` replaced by the new number, nothing else."""
    starts = [m.start() for m in re.finditer(r'^    \{\n', raw, re.M)]
    head = raw.index('"destinations"')
    starts = [s for s in starts if s > head]
    if len(starts) != len(doc["destinations"]):
        raise SystemExit("reanchor: cannot find each row in the file's text; nothing written")
    out, last = [], 0
    for index, rid, _file, old, new in sorted(changes):
        start = starts[index]
        end = starts[index + 1] if index + 1 < len(starts) else len(raw)
        block = raw[start:end]
        if f'"id": {json.dumps(rid, ensure_ascii=False)}' not in block:
            raise SystemExit(f"reanchor: row {rid} is not where expected; nothing written")
        found = [m for m in re.finditer(rf'"line": {old}(?=[,\n])', block)]
        if len(found) != 1:
            raise SystemExit(f"reanchor: row {rid} cites line {old} {len(found)} times in its text; nothing written")
        at = start + found[0].start()
        out.append(raw[last:at] + f'"line": {new}')
        last = at + len(found[0].group(0))
    out.append(raw[last:])
    text = "".join(out)
    expect = json.loads(raw)
    for index, _rid, _file, _old, new in changes:
        expect["destinations"][index]["current"]["line"] = new
    if json.loads(text) != expect:
        raise SystemExit("reanchor: the patched text does not parse to the expected inventory; nothing written")
    return text


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--write", action="store_true", help="save the new numbers (default: dry run)")
    ap.add_argument("--from-git", metavar="REF", help="also move rows without a match by the hunks of git diff REF")
    ap.add_argument("--file", action="append", metavar="PATH",
                    help="only rows citing this file (repeatable; a path from the repository's root)")
    ap.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = ap.parse_args(argv)
    path = args.root / INVENTORY
    raw = path.read_text()
    doc = json.loads(raw)
    ref_doc = json.loads(git(args.root, "show", f"{args.from_git}:{INVENTORY}")) if args.from_git else None
    files = None
    if args.file:
        files = {Path(f).resolve().relative_to(args.root.resolve()) if Path(f).is_absolute() else Path(f)
                 for f in args.file}
        cited = {Path(r["current"]["file"]) for r in doc["destinations"]}
        unknown = sorted(str(f) for f in files - cited)
        if unknown:
            print(f"reanchor: no row cites {', '.join(unknown)}; nothing done", file=sys.stderr)
            return 2
    changes, refusals, skipped, by_hand = plan(doc, args.root, args.from_git, ref_doc, files)
    for _index, rid, file, old, new in changes:
        print(f"{rid}: {file} {old} -> {new}")
    for s in skipped:
        print(f"not moved: {s}")
    for h in by_hand:
        print(f"check by hand: {h}")
    for r in refusals:
        print(f"refused: {r}", file=sys.stderr)
    print(f"{len(changes)} to move, {len(skipped)} not moved, {len(refusals)} refused, {len(by_hand)} to check by hand"
          + ("" if args.write else " (dry run)"))
    if refusals:
        print("reanchor: refused; nothing written", file=sys.stderr)
        return 1
    if args.write and changes:
        path.write_text(patched(raw, doc, changes))
        print(f"wrote {path}; now run scripts/ui/render_feature_parity.py")
    elif changes:
        patched(raw, doc, changes)      # the dry run proves the text can be patched too
    return 0


if __name__ == "__main__":
    sys.exit(main())
