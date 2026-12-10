"""`nsf setup`, the step `actions` (NERVOUS lane N16; decision D-N1, the lead's recommendation (b)): in a terminal, and
only while no grant is in force, setup offers to allow ONE folder the owner types, for files up to lasting changes,
through the owner's grant writer (`nervous.grants.grant`, by "owner_setup"). Enter skips and allows nothing; a run that
asks nothing (--json, --yes, --dry-run, no terminal) has no such step and grants nothing; the home folder and system
folders are refused with the grant writer's plain reason. These run the core install (nothing is started)."""
import re
import sqlite3

import pytest

pytest.importorskip("cryptography")

from neuroscifi import cli, setup_cli  # noqa: E402
import test_setup_files  # noqa: E402
from test_setup_files import closed_url, setup  # noqa: E402

home = test_setup_files.home            # the same fixture: XDG folders, keys and the CA under tmp_path

PLACE = "Type a folder to allow, or just press Enter to skip: "


def grants(home):
    db = sqlite3.connect(home / "ind.sqlite")
    try:
        return db.execute("SELECT environment, scope_kind, scope_value, risk_max, created_by, revoked_at "
                          "FROM nervous_grants").fetchall()
    finally:
        db.close()


def interactive(monkeypatch, capsys, home, folder):
    """An interactive core run: yes to the plan, Enter for Brave, `folder` typed at the folder question."""
    prompts, answers = [], {"Continue? [Y/n] ": "", PLACE: folder}
    monkeypatch.setattr(setup_cli, "_tty", lambda: True)
    monkeypatch.setattr(setup_cli.ASK, "line", lambda prompt: prompts.append(prompt) or answers[prompt])
    monkeypatch.setattr(setup_cli.ASK, "secret", lambda prompt: "")
    code = cli.main(["setup", "--core", "--db", str(home / "ind.sqlite"), "--model-url", closed_url()])
    return code, capsys.readouterr().out, prompts


def test_a_run_that_asks_nothing_has_no_actions_step_and_grants_nothing(capsys, home):
    code, report, _ = setup(capsys, home)
    assert code in (0, 3) and "actions" not in [s["step"] for s in report["steps"]]
    assert grants(home) == []


def test_enter_skips_and_leaves_no_grant(capsys, home, monkeypatch):
    _, out, prompts = interactive(monkeypatch, capsys, home, "")
    assert prompts[-1] == PLACE
    assert "Optional: your Neuro agent can also do things for you, but only in places you allow." in out
    assert re.search(r"^ +\d+\. actions +skipped +no folder is allowed, so nothing acts", out, re.M)
    assert grants(home) == []


def test_a_typed_folder_makes_exactly_one_folder_grant_up_to_lasting_changes(capsys, home, monkeypatch):
    work = home / "work"
    work.mkdir()
    _, out, _ = interactive(monkeypatch, capsys, home, str(work))
    assert re.search(r"^ +\d+\. actions +done +" + re.escape(str(work.resolve())) + " is allowed", out, re.M)
    assert grants(home) == [("files", "path_prefix", str(work.resolve()), "persistent", "owner_setup", None)]
    _, out, prompts = interactive(monkeypatch, capsys, home, "never asked")     # a grant is in force: no question
    assert PLACE not in prompts and not re.search(r"^ +\d+\. actions", out, re.M)
    assert len(grants(home)) == 1


@pytest.mark.parametrize("which, reason", [
    ("home", "your home folder itself (or a folder holding it) cannot be granted; grant a folder inside it"),
    ("holding", "your home folder itself (or a folder holding it) cannot be granted; grant a folder inside it"),
    ("/usr/share", "nothing under /usr can be granted"),
    ("/etc", "nothing under /etc can be granted"),
])
def test_the_home_folder_and_system_folders_are_refused_with_the_plain_reason(capsys, home, monkeypatch, which,
                                                                              reason):
    own = home / "h"
    own.mkdir()
    monkeypatch.setenv("HOME", str(own))
    folder = {"home": str(own), "holding": str(home)}.get(which, which)
    code, out, _ = interactive(monkeypatch, capsys, home, folder)
    assert code == 3
    assert re.search(r"^ +\d+\. actions +needs attention +" + re.escape(f"{folder} was not allowed: {reason}. "
                                                                        "Nothing was allowed"), out, re.M)
    assert "Run: nsf nervous grant files FOLDER --up-to persistent" in out
    assert grants(home) == []
