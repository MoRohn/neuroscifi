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


def rebase_repo(tmp_path):
    """REF: rows a, b, c, m and e anchored right. Then three lines are added at the top, line 10 is edited, the match
    row's line is edited (it keeps its match), and the inventory is re-anchored by hand, partly wrong."""
    code = [f"line {i}" for i in range(1, 31)]
    code[15 - 1] = "const MAX=3; // x"
    rows = [row("a", "src/x.mjs", 5), row("b", "src/x.mjs", 20), row("c", "src/x.mjs", 10),
            row("m", "src/x.mjs", 15, "MAX=3"), row("e", "src/y.mjs", 2)]
    inv = setup(tmp_path, rows, {"src/x.mjs": code, "src/y.mjs": ["y 1", "y 2"]})
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "base")
    new = ["// one", "// two", "// three"] + code
    new[3 + 10 - 1] = "line 10;"
    new[3 + 15 - 1] = "const MAX=3; // y"
    (tmp_path / "src/x.mjs").write_text("\n".join(new) + "\n")
    doc = json.loads(inv.read_text())
    by_id = {r["id"]: r for r in doc["destinations"]}
    by_id["a"]["current"]["line"] = 7            # wrong: line 5 is now at 8
    by_id["b"]["current"]["line"] = 23           # right
    by_id["c"]["current"]["line"] = 13
    by_id["m"]["current"]["line"] = 15           # wrong, and the match is not on it
    by_id["e"]["current"] = {**by_id["e"]["current"], "file": "src/x.mjs", "line": 9}   # now cites another file
    doc["destinations"].append(row("d", "src/x.mjs", 4))                                 # new since REF
    inv.write_text(json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    return inv, new


def test_rebase_numbers_rows_from_ref_and_lists_what_it_cannot_tell(tmp_path, capsys):
    inv, new = rebase_repo(tmp_path)
    before = inv.read_text()
    assert run(tmp_path, "--rebase", "HEAD") == 0                       # dry run
    out = capsys.readouterr().out
    assert inv.read_text() == before
    assert "a: src/x.mjs 7 -> 8" in out and "m: src/x.mjs 15 -> 18" in out
    assert "b:" not in out.replace("by hand", "")                      # already right: not listed
    assert "check by hand: c: src/x.mjs:13 (left as it is): HEAD:10 read 'line 10'" in out
    assert "most similar now: 13 'line 10;' (0.93)" in out               # the edited line comes first
    assert "new since HEAD: anchored by hand: d: src/x.mjs:4: 'line 1' (new)" in out
    assert "new since HEAD: anchored by hand: e: src/x.mjs:9: 'line 6' (cited another file)" in out
    assert "2 to move, 1 already right, 1 to check by hand, 2 new since HEAD, 0 refused (dry run)" in out
    assert run(tmp_path, "--rebase", "HEAD", "--write") == 0
    assert inv.read_text() == before.replace('"line": 7', '"line": 8').replace('"line": 15', '"line": 18')
    lines = {r["id"]: r["current"]["line"] for r in json.loads(inv.read_text())["destinations"]}
    assert lines == {"a": 8, "b": 23, "c": 13, "m": 18, "e": 9, "d": 4} and new[8 - 1] == "line 5"
    capsys.readouterr()
    assert run(tmp_path, "--rebase", "HEAD", "--file", "src/y.mjs") == 2   # no row cites y now


def test_rebase_refuses_a_match_it_cannot_place_and_writes_nothing(tmp_path, capsys):
    inv, new = rebase_repo(tmp_path)
    new[3 + 15 - 1] = "const LIMIT=4;"                                  # the match is gone from the file
    (tmp_path / "src/x.mjs").write_text("\n".join(new) + "\n")
    before = inv.read_bytes()
    assert run(tmp_path, "--rebase", "HEAD", "--write") == 1
    assert inv.read_bytes() == before
    assert "refused: m: src/x.mjs:15: the match is in no line of the file" in capsys.readouterr().out


def test_verify_lists_rows_whose_line_does_not_read_as_at_ref(tmp_path, capsys):
    inv, _new = rebase_repo(tmp_path)
    before = inv.read_bytes()
    assert run(tmp_path, "--verify", "HEAD") == 1
    out = capsys.readouterr().out
    assert inv.read_bytes() == before
    assert "differs: a: src/x.mjs:7 reads 'line 4'; at HEAD:5 it read 'line 5'" in out
    assert "differs: c: src/x.mjs:13" in out and "differs: m: src/x.mjs:15" in out and "differs: b:" not in out
    assert "4 rows checked against HEAD, 3 differ, 2 new since HEAD" in out
    run(tmp_path, "--rebase", "HEAD", "--write")
    capsys.readouterr()
    assert run(tmp_path, "--verify", "HEAD") == 1                       # the edited lines stay: c and m
    out = capsys.readouterr().out
    assert "differs: a:" not in out and "differs: c:" in out and "differs: m: src/x.mjs:18" in out
    # only lines moved, none edited: rebase, then verify is clean
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "now")
    text = (tmp_path / "src/x.mjs").read_text()
    (tmp_path / "src/x.mjs").write_text("// added\n// added\n" + text)
    assert run(tmp_path, "--verify", "HEAD") == 1
    assert run(tmp_path, "--rebase", "HEAD", "--write") == 0
    capsys.readouterr()
    assert run(tmp_path, "--verify", "HEAD") == 0
    assert "6 rows checked against HEAD, 0 differ, 0 new since HEAD" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        run(tmp_path, "--verify", "HEAD", "--write")


def test_similar_ranks_lines_by_difflib_ratio():
    lines = ["const a = takeToken();", "", "function takeToken() {", "takeToken();"]
    best = tool.similar(lines, "  takeToken();  ")
    assert [i for _r, i in best] == [4, 1, 3] and best[0][0] == 1.0


def test_holding_names_the_lines_with_the_rarest_word():
    lines = ["function taskTone(t) {", "function takeToken(hash = location.hash) {", "  takeToken(hash);",
             "function other() {"]
    assert tool.holding(lines, "function takeToken() {") == "'takeToken' is on lines 2, 3"
    assert tool.holding(lines, "nothing() {") == "no word of it is in the file now"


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
