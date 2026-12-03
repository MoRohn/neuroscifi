"""scripts/ui/reanchor_feature_parity.py on temporary copies only: rows with a `match` move to the nearest line that
holds it, rows without one move by `git diff` hunks (--from-git), refusals write nothing, and only the numbers change."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "ui"))
import reanchor_feature_parity as tool  # noqa: E402


def row(rid, file, line, match=None):
    current = {"view": None, "section": "s", "file": file, "line": line}
    if match is not None:
        current["match"] = match
    return {"id": rid, "app": "pocket", "current": current, "label": "x"}


def setup(tmp_path, rows, files):
    for name, lines in files.items():
        p = tmp_path / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("\n".join(lines) + "\n")
    inv = tmp_path / tool.INVENTORY
    inv.parent.mkdir(parents=True, exist_ok=True)
    inv.write_text(json.dumps({"about": "test – ü", "destinations": rows}, indent=2, ensure_ascii=False) + "\n")
    return inv


def run(tmp_path, *args):
    return tool.main(["--root", str(tmp_path), *args])


def git(tmp_path, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=tmp_path, check=True,
                   capture_output=True)


CODE = ["const A=1;", "const MAX=300;", "poll();", "setTimeout(poll,3000);", "end();"]


def test_nothing_to_move_changes_nothing(tmp_path, capsys):
    inv = setup(tmp_path, [row("a", "src/x.mjs", 4, "setTimeout(poll,3000)")], {"src/x.mjs": CODE})
    before = inv.read_bytes()
    assert run(tmp_path, "--write") == 0
    assert inv.read_bytes() == before
    assert "0 to move" in capsys.readouterr().out


def test_a_match_moves_to_the_nearest_line_and_only_the_number_changes(tmp_path, capsys):
    inv = setup(tmp_path, [row("a", "src/x.mjs", 4, "setTimeout(poll,3000)"), row("b", "src/x.mjs", 2, "MAX=300")],
                {"src/x.mjs": ["// one", "// two", "// three"] + CODE})
    before = inv.read_text()
    assert run(tmp_path) == 0                                   # dry run
    out = capsys.readouterr().out
    assert "a: src/x.mjs 4 -> 7" in out and "b: src/x.mjs 2 -> 5" in out and "(dry run)" in out
    assert inv.read_text() == before
    assert run(tmp_path, "--write") == 0
    after = inv.read_text()
    assert after == before.replace('"line": 4', '"line": 7').replace('"line": 2', '"line": 5')
    assert [r["current"]["line"] for r in json.loads(after)["destinations"]] == [7, 5]


@pytest.mark.parametrize("lines, why", [
    (["const A=1;", "end();"], "in no line of the file"),
    (["setTimeout(poll,3000);", "x", "x", "x", "x", "x", "setTimeout(poll,3000);"], "at the same distance"),
])
def test_a_missing_or_ambiguous_match_refuses_and_writes_nothing(tmp_path, capsys, lines, why):
    inv = setup(tmp_path, [row("a", "src/x.mjs", 4, "setTimeout(poll,3000)"), row("b", "src/y.mjs", 1, "A=1")],
                {"src/x.mjs": lines, "src/y.mjs": ["// moved", "const A=1;"]})
    before = inv.read_bytes()
    assert run(tmp_path, "--write") == 1
    assert inv.read_bytes() == before
    err = capsys.readouterr().err
    assert "refused: a: src/x.mjs:4" in err and why in err and "nothing written" in err


def test_from_git_moves_rows_without_a_match_by_the_diff(tmp_path, capsys):
    code = [f"line {i}" for i in range(1, 21)]
    rows = [row("before", "src/x.mjs", 2), row("after", "src/x.mjs", 15), row("edited", "src/x.mjs", 10),
            row("limit", "src/x.mjs", 18, "line 18")]
    inv = setup(tmp_path, rows, {"src/x.mjs": code})
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    new = code[:4] + ["inserted 1", "inserted 2", "inserted 3"] + code[4:9] + ["line 10 changed"] + code[10:]
    (tmp_path / "src/x.mjs").write_text("\n".join(new) + "\n")
    # a row written against the working tree since: listed, not moved
    doc = json.loads(inv.read_text())
    doc["destinations"].append(row("fresh", "src/x.mjs", 3))
    inv.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    assert run(tmp_path, "--from-git", "HEAD") == 1           # "edited" cites a changed line
    out, err = capsys.readouterr()
    assert "refused: edited: src/x.mjs:10: that line was changed or removed since HEAD" in err
    assert "not moved: fresh: src/x.mjs:3: not cited so at HEAD" in out
    assert "after: src/x.mjs 15 -> 18" in out and "limit: src/x.mjs 18 -> 21" in out and "before:" not in out
    doc["destinations"] = [r for r in doc["destinations"] if r["id"] != "edited"]
    inv.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    assert run(tmp_path, "--from-git", "HEAD", "--write") == 0
    lines = {r["id"]: r["current"]["line"] for r in json.loads(inv.read_text())["destinations"]}
    assert lines == {"before": 2, "after": 18, "limit": 21, "fresh": 3}
    assert new[18 - 1] == "line 15" and new[21 - 1] == "line 18"
    # without --from-git, rows without a match are not looked at
    assert run(tmp_path) == 0


def test_file_limits_the_rows_considered_moved_or_refused(tmp_path, capsys):
    inv = setup(tmp_path, [row("good", "src/x.mjs", 4, "setTimeout(poll,3000)"), row("bad", "src/y.mjs", 1, "gone")],
                {"src/x.mjs": ["// moved"] + CODE, "src/y.mjs": ["const A=1;"]})
    before = inv.read_text()
    assert run(tmp_path) == 1                                    # all files: "bad" refuses, nothing is written
    capsys.readouterr()
    assert run(tmp_path, "--file", "src/x.mjs", "--write") == 0
    out, err = capsys.readouterr()
    assert "good: src/x.mjs 4 -> 5" in out and "bad" not in out + err
    assert inv.read_text() == before.replace('"line": 4', '"line": 5')
    assert run(tmp_path, "--file", "src/nowhere.mjs") == 2       # a file no row cites is a mistake, not "nothing to do"
    assert "no row cites src/nowhere.mjs" in capsys.readouterr().err


def test_a_match_on_several_lines_follows_the_diff_and_is_listed_to_check_by_hand(tmp_path, capsys):
    code = [f"line {i}" for i in range(1, 21)]
    code[5 - 1], code[12 - 1] = "X=1 first", "X=1 second"
    inv = setup(tmp_path, [row("r", "src/x.mjs", 12, "X=1")], {"src/x.mjs": code})
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    new = [f"added {i}" for i in range(7)] + code       # the first occurrence lands on the cited line 12
    (tmp_path / "src/x.mjs").write_text("\n".join(new) + "\n")
    assert run(tmp_path) == 0                             # the text alone cannot tell: nothing moves
    out = capsys.readouterr().out
    assert "0 to move" in out and "check by hand: r: src/x.mjs:12: 'X=1' is on lines 12, 19" in out
    assert run(tmp_path, "--from-git", "HEAD", "--write") == 0
    out = capsys.readouterr().out
    assert "r: src/x.mjs 12 -> 19" in out and "check by hand: r:" in out
    assert json.loads(inv.read_text())["destinations"][0]["current"]["line"] == 19 and new[19 - 1] == "X=1 second"
    # the diff gives a line without the match (the occurrence was rewritten): refused
    (tmp_path / "src/x.mjs").write_text("\n".join(new[:18] + ["Y=2 second"] + new[19:] + ["X=1 third"]) + "\n")
    inv.write_text(inv.read_text().replace('"line": 19', '"line": 12'))
    assert run(tmp_path, "--from-git", "HEAD") == 1
    assert "refused: r: src/x.mjs:12" in capsys.readouterr().err


def test_moved_follows_unified_zero_context_hunks():
    parts = tool.hunks("@@ -4,0 +5,3 @@\n+a\n+b\n+c\n@@ -10 +13 @@\n-x\n+y\n@@ -15,2 +17,0 @@\n-p\n-q\n")
    assert parts == [(4, 0, 5, 3), (10, 1, 13, 1), (15, 2, 17, 0)]
    assert [tool.moved(n, parts) for n in (1, 4, 5, 9, 10, 11, 14, 15, 16, 17)] == [1, 4, 8, 12, None, 14, 17, None, None, 18]


def test_the_real_inventory_can_be_patched_byte_for_byte(tmp_path):
    """On a copy of today's inventory: changing one row's number changes that number and no other byte."""
    copy = tmp_path / "feature-parity.json"
    shutil.copy(ROOT / tool.INVENTORY, copy)
    raw = copy.read_text()
    doc = json.loads(raw)
    first = doc["destinations"][0]
    old = first["current"]["line"]
    text = tool.patched(raw, doc, [(0, first["id"], first["current"]["file"], old, old + 1000)])
    changed = [(a, b) for a, b in zip(raw.splitlines(), text.splitlines()) if a != b]
    assert len(changed) == 1 and changed[0][1] == changed[0][0].replace(f'"line": {old}', f'"line": {old + 1000}')
    assert len(text) == len(raw) + len(str(old + 1000)) - len(str(old))
