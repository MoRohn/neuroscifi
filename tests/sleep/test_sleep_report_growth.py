"""The morning report's short section on what the learning process did: present only when there is something to say."""
from pathlib import Path
import sys

import sleep_testkit as sk

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from chainkit import WINDOW  # noqa: E402
from neuroscifi import cli  # noqa: E402
from neuroscifi.sleep import report  # noqa: E402


def away(found):
    return [e["said"] for g in found["groups"] if g["group"] == "away" for e in g["lines"]]


def test_a_night_that_learned_something_says_so_under_its_own_heading(tmp_path, monkeypatch, capsys):
    world = ck.in_reach_of_the_window(tmp_path, monkeypatch, idle=False)
    ck.until(world, WINDOW + 30)
    assert ck.night(world)["state"] == "completed"
    said = away(report.last(world.db))
    ident = world.opportunity["id"]
    assert any(line.startswith("Learned: A procedure to ") and f"nsf growth undo {ident}" in line for line in said)
    assert "4 learning steps were done." in said
    assert cli.main(["sleep", "report", "--db", str(world.path)]) == 0
    out = capsys.readouterr().out
    assert "Learned while you were away:" in out and said[0] in out


def test_a_night_with_nothing_learned_has_no_such_section(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch)
    sk.sleep_on(world.db)
    ck.until(world, WINDOW + 30)
    assert ck.night(world)["state"] == "completed"
    assert away(report.last(world.db)) == []
    assert [g["group"] for g in report.last(world.db)["groups"]].count("away") == 0
