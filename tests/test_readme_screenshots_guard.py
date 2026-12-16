"""The README screenshot script refuses a capture that still shows the old ask box (scripts/ui/readme_screenshots.py,
old_box_words), and an Add a phone capture whose codes encode another address than the example name or loopback
(code_hosts_check). The script imports Playwright and the e2e helpers at load, so only the guards' constant and functions
are taken from its source and run here, without a browser."""
import ast
import re
from pathlib import Path

import pytest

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


class Page:
    """What code_hosts_check reads of the Add a phone page: the two addresses it writes out (#setupUrl, #appUrl)."""
    def __init__(self, setup, app):
        self.text = {"#setupUrl": setup, "#appUrl": app}

    def locator(self, field):
        return type("Field", (), {"text_content": lambda _: self.text[field]})()


def hosts_check(monkeypatch, me):
    import socket
    from urllib.parse import urlsplit
    tree = ast.parse(SCRIPT.read_text())
    keep = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "code_hosts_check"]
    assert len(keep) == 1, "the script defines code_hosts_check"
    monkeypatch.setattr(socket, "gethostname", lambda: me)
    space = {"socket": socket, "urlsplit": urlsplit}
    exec(compile(ast.Module(body=keep, type_ignores=[]), str(SCRIPT), "exec"), space)
    return space["code_hosts_check"]


def test_the_add_a_phone_codes_may_encode_only_the_example_name_or_loopback(monkeypatch):
    """The README check of package W found that the two codes in the Add a phone pictures decoded to the scratch
    bridge's example name, which the visible-text guard cannot see. The capture now fails when an address the codes
    encode names this computer or is not the helper's example name or loopback."""
    check = hosts_check(monkeypatch, "workbench-7")
    check(Page("http://mymachine.local:4100/", "https://mymachine.local:4101/"), "setup", "mymachine.local")
    check(Page("http://127.0.0.1:4100/", "https://localhost:4101/"), "setup", "mymachine.local")
    for setup, app in (("http://workbench-7.local:4100/", "https://mymachine.local:4101/"),     # this computer
                       ("http://mymachine.local:4100/", "https://192.168.1.20:4101/"),          # a LAN address
                       ("http://spark.local:4100/", "https://spark.local:4101/"),              # another name
                       ("not available (start Pocket with nsf start)", "https://mymachine.local:4101/")):
        with pytest.raises(RuntimeError, match="a code encodes"):
            check(Page(setup, app), "setup", "mymachine.local")
    with pytest.raises(RuntimeError, match="a code encodes"):          # the example name is this computer's
        hosts_check(monkeypatch, "mymachine")(Page("http://mymachine.local:1/", "https://mymachine.local:2/"),
                                               "setup", "mymachine.local")


def test_the_clips_conversation_is_the_websites():
    """The README's clip and the website's figure tell the body the same lines."""
    tree = ast.parse(SCRIPT.read_text())
    said = next(ast.literal_eval(n.value) for n in tree.body if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "TALK_LINES")
    page = (SCRIPT.parents[2] / "site" / "index.html").read_text()
    shown = re.findall(r'<li data-who="(\w+)"><b>[^<]+</b> ([^<]+)</li>', page)
    assert [(who, text) for who, text, _ in said] == shown and len(shown) == 5
