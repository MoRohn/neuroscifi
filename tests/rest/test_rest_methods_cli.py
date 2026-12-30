"""`nsf rest methods`: the owner's own switch for changes to the ways of learning (L28). Off by default, never turned on by
Rest, in plain words, and nobody else's: no paired device, MCP tool, voice command or console request reaches it."""
import json
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import growth_scans as scans  # noqa: E402
from neuroscifi import cli  # noqa: E402
from neuroscifi.growth import methods  # noqa: E402
from neuroscifi.instance import learning_gate as gate  # noqa: E402
from neuroscifi.rest import cli as rest_cli, config  # noqa: E402
from neuroscifi.webcortex import mcp  # noqa: E402

NAMES = ("method_changes", "methods_switch")
# Who names the setting: the settings, the owner's command and its sentences, what hands it
# to the learning process, and the evaluator, which sets its copies' own.
HOLDERS = {"rest/config.py", "rest/cli.py", "rest/view.py", "rest/work.py", "acceptance/continual/arms.py", "acceptance/continual/live.py"}


@pytest.fixture
def nsf(rest, machine, monkeypatch, capsys):
    monkeypatch.setattr(rest_cli, "_now", lambda: machine.now)

    def nsf(*argv):
        try:
            code = cli.main(["rest", *argv, "--db", rest.path])
        except SystemExit as stop:
            code = stop.code
        said = capsys.readouterr()
        return code, json.loads(said.out) if "--json" in argv else said.out + said.err
    return nsf


def allowed(rest):
    return config.load(rest.db).config.method_changes


def test_it_is_off_and_turning_rest_on_does_not_turn_it_on(rest, nsf):
    before = list(rest.db.iterdump())
    assert nsf("methods", "status", "--json") == (0, {"on": False, "rest": False, "works": False})
    assert "off unless you turn it on" in nsf("methods", "status")[1] and list(rest.db.iterdump()) == before
    nsf("on")
    assert config.load(rest.db).config.enabled and not allowed(rest)
    nsf("off"), nsf("on")
    assert not allowed(rest)


def test_on_says_plainly_what_it_can_and_cannot_change_and_how_to_take_a_change_back(rest, nsf):
    code, said = nsf("methods", "on")
    assert code == 0 and allowed(rest) and not config.load(rest.db).config.enabled
    for part in ("Your Neuro agent may now try other ways of learning", "It can change", "It cannot change",
                 "nsf growth methods", "nsf learned undo", "nsf rest methods off", "Rest is off"):
        assert part in said, part
    assert "?" not in said and "_" not in said                       # a statement: nothing is asked
    assert "already on" in nsf("methods", "on")[1]
    nsf("on")
    assert nsf("methods", "status", "--json")[1] == {"on": True, "rest": True, "works": True}
    assert "Rest is off" not in nsf("methods", "status")[1]


def test_off_keeps_the_other_settings_and_the_ways_in_use(rest, nsf):
    rest.on(gap_minutes=45, method_changes=True)
    mid = methods.challenge(rest.db, "retention", "due", "use_scaled", {}, basis="1" * 32, design={}, now=1.0)
    methods.adopt(rest.db, mid, {"fixes": 6, "breaks": 0, "lost_correct": 0, "sound": 6, "defective": 6, "unstable": 0,
                                 "cost_ratio": 1.0}, 2.0)
    code, said = nsf("methods", "off")
    assert code == 0 and "stay" in said
    assert config.load(rest.db).config == config.RestConfig(enabled=True, gap_minutes=45)
    assert methods.active(rest.db, "retention", "due", 3.0)[0] == mid
    assert "already off" in nsf("methods", "off")[1]


def test_damaged_settings_are_replaced_by_the_defaults_and_rest_stays_off(rest, nsf):
    rest.on()
    rest.write("UPDATE meta SET value='{' WHERE key='rest'")
    assert "could not be read" in nsf("methods", "on")[1]
    assert config.load(rest.db).config == config.RestConfig(method_changes=True)


def test_there_are_three_words(nsf):
    assert nsf("methods")[0] == 2 and nsf("methods", "maybe")[0] == 2


def test_nothing_but_the_owners_terminal_reaches_the_switch():
    """Not the console yet (owed), and never a paired device, MCP or voice."""
    everything = scans.sources()
    assert {rel for rel, source in everything.items() if any(name in source for name in NAMES)} == HOLDERS
    assert not any("method_changes" in json.dumps(tool) for tool in mcp._tools())
    assert "rest.settings" in gate.NEVER and "rest" in gate.NEVER_META
