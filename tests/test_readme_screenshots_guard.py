"""The README screenshot script refuses a capture that still shows the old ask box (scripts/ui/readme_screenshots.py,
old_box_words). The script imports Playwright and the e2e helpers at load, so only the guard's constant and function
are taken from its source and run here, without a browser."""
import ast
import re
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "ui" / "readme_screenshots.py"


def guard():
    tree = ast.parse(SCRIPT.read_text())
    keep = [n for n in tree.body if (isinstance(n, ast.Assign) and any(getattr(t, "id", "") == "OLD_BOX" for t in n.targets))
            or (isinstance(n, ast.FunctionDef) and n.name == "old_box_words")]
    assert len(keep) == 2, "the script defines OLD_BOX and old_box_words"
    space = {"re": re}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(SCRIPT), "exec"), space)
    return space["old_box_words"]


def test_every_sentence_of_the_old_box_fails_a_capture():
    words = guard()
    for text, found in (
            ("Question for your Spark", ["Question for your Spark"]),
            ("Kind of research Let your Spark choose", ["Kind of research", "Let your Spark choose"]),
            ("Type a question to enable Submit", ["Submit", "Type a question to enable Submit"]),
            ("Ask a question to research…", ["Ask a question to research"]),
            ("More Submit", ["Submit"])):
        assert words(text) == found, text


def test_the_new_box_and_other_words_pass():
    words = guard()
    for text in ("Ask anything… Talk Send", "Dictate Send", "Submitted 2 minutes ago", "Resubmit", "Completed",
                 "Questions from your linked devices", "Research", ""):
        assert words(text) == [], text
