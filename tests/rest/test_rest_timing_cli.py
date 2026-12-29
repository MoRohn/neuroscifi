"""`nsf rest timing` and `nsf rest summary`: what is kept of a person's breaks is shown, turned off and deleted per
person, and the summary is said only when asked."""
import json

import pytest

import restkit
from neuroscifi import cli
from neuroscifi.instance import checkpoints, store
from neuroscifi.rest import cli as rest_cli, config, observe, view

OTHER_PERSON = "pocket:" + "d" * 16


@pytest.fixture
def nsf(rest, machine, monkeypatch, capsys):
    monkeypatch.setattr(rest_cli, "_now", lambda: machine.now)

    def nsf(*argv):
        code = cli.main(["rest", *argv, "--db", rest.path])
        said = capsys.readouterr()
        return code, json.loads(said.out) if "--json" in argv else said.out + said.err
    return nsf


@pytest.fixture
def lived(rest):
    rest.on()
    restkit.lived(rest.db, 5)
    restkit.lived(rest.db, 3, person=OTHER_PERSON)
    return rest


def people(db):
    return {p for (p,) in db.execute("SELECT person FROM rest_gaps")}


def test_show_says_what_is_kept_and_why_the_plain_delay_is_used_and_writes_nothing(lived, nsf):
    before = list(lived.db.iterdump())
    code, said = nsf("timing", "show")
    assert code == 0 and "Timing is on" in said
    assert "You: it waits 30 minutes, because too few of your own gaps are known yet (thin_history)." in said
    assert f"A family member ({OTHER_PERSON}): it waits 30 minutes" in said
    assert "Kept: 10 breaks you came back from" in said
    assert {p["person"] for p in nsf("timing", "show", "--json")[1]["people"]} == {"owner", OTHER_PERSON}
    assert list(lived.db.iterdump()) == before


def test_off_records_no_new_break_keeps_the_old_ones_and_on_brings_it_back(lived, nsf):
    kept = lived.db.execute("SELECT count(*) FROM rest_gaps").fetchone()
    code, said = nsf("timing", "off")
    assert code == 0 and "Timing is off." in said and "nsf rest timing forget" in said
    assert config.load(lived.db).config.observe is False and config.load(lived.db).config.enabled
    lived.tick()
    lived.rested(31)
    assert lived.db.execute("SELECT count(*) FROM rest_gaps").fetchone() == kept
    assert "Timing is off:" in nsf("timing", "show")[1] and "already off" in nsf("timing", "off")[1]
    assert "Timing is on." in nsf("timing", "on")[1] and config.load(lived.db).config.observe


def test_forget_deletes_one_persons_breaks_and_leaves_the_others(lived, nsf):
    code, said = nsf("timing", "forget")
    assert code == 0 and said.startswith("Deleted your timing: ")
    assert people(lived.db) == {OTHER_PERSON}
    assert not lived.db.execute("SELECT 1 FROM growth_forecasts WHERE subject='owner'").fetchone()
    assert "nothing of your timing" in nsf("timing", "forget")[1]
    assert nsf("timing", "forget", "--person", OTHER_PERSON)[0] == 0 and people(lived.db) == set()


def test_forget_all_and_a_restore_does_not_bring_them_back(lived, nsf, tmp_path, machine):
    archived = checkpoints.create(lived.db, lived.path, tmp_path / "cps", machine.now)["id"]
    assert nsf("timing", "forget", "--person", "all")[0] == 0
    assert people(lived.db) == set() and observe.marks(lived.db) == []
    dest = tmp_path / "restored.sqlite"
    checkpoints.restore(lived.db, archived, dest, machine.now + 100)
    copy = store.open_existing(dest)
    try:
        assert people(copy) == set()
    finally:
        copy.close()


def test_the_summary_is_given_only_when_asked_and_says_when_there_is_nothing(rest, nsf):
    code, said = nsf("summary")
    assert code == 0 and said.strip() == "Nothing to report: Rest has not run in the last 7 days."
    rest.on()
    rest.tick()
    rest.rested(31)
    before = list(rest.db.iterdump())
    assert "Rest ran 1 time, with 0 learning steps." in nsf("summary")[1]
    assert list(rest.db.iterdump()) == before


def test_the_record_for_a_card_names_the_mode_and_asks_nothing(rest, machine):
    assert view.record(rest.db, machine.now, machine())["mode"] == "off"
    rest.on()
    rest.tick()
    card = view.record(rest.db, machine.now, machine())
    assert (card["mode"], card["reason"], card["questions"], card["undo"]) == ("waiting", "gap_short", [], [])
    assert card["calibrated"] is False
