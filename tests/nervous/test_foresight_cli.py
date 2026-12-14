"""`nsf nervous foresight` (nervous/cli_foresight.py; PREDICTIVE lane learn, items 2 and 3): the owner's status, mode,
adopt, rollback and forget-correction, in plain words that claim nothing; only this command adopts; the version on
trial is shown checked against the decisions that did not build it, or said to be unchecked with no figure; the
corrections are shown by place as counts and ids, never a view's name."""
from pathlib import Path
import json
import re
import sys

import pytest

from neuroscifi import cli as nsf
from neuroscifi.foresight import config, learn, store
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import store as instance_store
from neuroscifi.nervous import cli as nervous_cli, cli_foresight

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "foresight"))
import synthetic  # noqa: E402
from synthetic import T0  # noqa: E402

CLAIMS = re.compile(r"\b(better|improv\w*|faster|smarter|learns?\b|getting|grows?|Spark|this machine|the machine)\b",
                    re.I)
STALE = cues("stale")
SCOPE, ELSEWHERE = synthetic.scope("records"), synthetic.scope("mail")
ALLOWED = ("fresh_read", "retry", "ask", "finish")
CHEAP = synthetic.Situation(STALE, "fresh_read", effects={"target_changed": 1.0}, allowed=ALLOWED)
COSTLY = synthetic.Situation(STALE, "retry", p_unresolved=1.0, retries=3, seconds=300, allowed=ALLOWED)
NOW = T0 + 10_000


@pytest.fixture
def individual(tmp_path, monkeypatch):
    path = tmp_path / "i.sqlite"
    instance_store.create(path, T0).close()
    monkeypatch.setattr(nervous_cli, "_now", lambda: NOW)
    db = instance_store.connect(path)
    yield db, path
    db.close()


def run(path, *words, json_out=False, capsys):
    code = nsf.main(["nervous", "foresight", *words, "--db", str(path), *(["--json"] if json_out else [])])
    out = capsys.readouterr()
    return code, (json.loads(out.out) if json_out and code == 0 else out.out), out.err


def test_the_templates_say_nothing_they_cannot_back():
    for template in cli_foresight.TEMPLATES + tuple(cli_foresight.MODES.values()) + tuple(
            cli_foresight.STATES.values()):
        assert not CLAIMS.search(template), template


def test_status_of_a_new_individual_says_off_and_nothing_drawn(individual, capsys):
    db, path = individual
    code, out, _ = run(path, "status", capsys=capsys)
    assert code == 0
    assert out.splitlines() == [
        "Foresight is off: no decision is recorded and nothing drawn from decisions is used.",
        "No version yet: nothing has been drawn from decisions.", "Corrections you gave: none."]
    assert config.mode(db) == "off" and store.versions(db) == []        # status writes nothing


def test_the_owner_sets_the_mode_and_a_wrong_one_is_refused(individual, capsys):
    db, path = individual
    code, out, _ = run(path, "mode", "observe", capsys=capsys)
    assert code == 0 and out.startswith("Foresight is now observing") and config.mode(db) == "observe"
    with pytest.raises(SystemExit):
        run(path, "mode", "on", capsys=capsys)
    assert config.mode(db) == "observe"


def test_adopt_rollback_and_the_trial_figures(individual, capsys):
    db, path = individual
    config.set_mode(db, "shadow")
    synthetic.write(db, synthetic.stream(0, 16, [CHEAP, COSTLY], scope=SCOPE))
    first = learn.consolidation_pass(db, T0 + 3000)["version"]
    code, out, _ = run(path, "status", capsys=capsys)
    assert f"Version {first} has not been checked yet" in out and "Brier" not in out
    # later decisions check it; status shows the figures and the sparse warning
    synthetic.write(db, synthetic.stream(1, 6, [COSTLY], scope=SCOPE, start=T0 + 4000))
    code, out, _ = run(path, "status", capsys=capsys)
    assert f"Version {first} checked against 6 decisions it was not drawn from" in out
    assert "another choice in 6" in out and "Brier score" in out and "Few decisions so far (6)" in out
    code, shown, _ = run(path, "status", json_out=True, capsys=capsys)
    assert shown["trial"]["changed"] == 6 and shown["versions"][0]["state"] == "shadow"
    # only the version on trial can be adopted, and only by this command
    code, _, err = run(path, "adopt", store.new_id("version"), capsys=capsys)
    assert code == 2 and "no version" in err
    code, out, _ = run(path, "adopt", first, capsys=capsys)
    assert code == 0 and out.splitlines()[0] == (f"Version {first} is now in use. It changes a choice only while "
                                                 "foresight is active (now: shadow).")
    assert store.current(db, "adopted") == first
    code, _, err = run(path, "adopt", first, capsys=capsys)
    assert code == 2 and "only the version on trial can be adopted" in err
    # a second version, adopted unchecked, then rolled back to the first, then to none
    second = learn.consolidation_pass(db, T0 + 5000)["version"]
    code, out, _ = run(path, "adopt", second, capsys=capsys)
    assert "It was adopted before any decision it was not drawn from had ended." in out
    assert f"Version {first} is no longer used." in out
    code, out, _ = run(path, "rollback", capsys=capsys)
    assert out.splitlines() == [f"Version {second} was rolled back.", f"Version {first} is in use again."]
    assert store.current(db, "adopted") == first
    code, out, _ = run(path, "rollback", capsys=capsys)
    assert out.splitlines()[1] == "No earlier version is in use now: nothing drawn from decisions is used."
    assert store.current(db, "adopted") is None and store.estimators(db, SCOPE).version is None
    code, _, err = run(path, "rollback", capsys=capsys)
    assert code == 2 and "nothing to roll back" in err


def test_corrections_are_shown_by_place_without_their_content_and_one_is_forgotten(individual, capsys):
    db, path = individual
    mine = store.record_correction(db, SCOPE, "authoritative_view", "fresh_view", T0)
    other = store.record_correction(db, ELSEWHERE, "authoritative_view", "inbox_mirror", T0 + 1)
    store.count_correction(db, mine, supported=True)
    code, out, _ = run(path, "status", capsys=capsys)
    assert "Corrections you gave: 2, in 2 places; each place keeps its own." in out
    assert f"Place {SCOPE[:12]}: correction {mine}" in out and "agreed 1 times" in out
    assert "fresh_view" not in out and "inbox_mirror" not in out
    code, out, _ = run(path, "forget-correction", mine, capsys=capsys)
    assert code == 0 and out.strip() == f"Correction {mine} was deleted."
    assert store.corrections(db, SCOPE) == [] and [c["id"] for c in store.corrections(db, ELSEWHERE)] == [other]
    code, _, err = run(path, "forget-correction", mine, capsys=capsys)
    assert code == 2 and "no correction" in err
    code, _, err = run(path, "forget-correction", "not-an-id", capsys=capsys)
    assert code == 2


def test_nothing_in_setup_or_the_cli_module_list_sets_the_mode():
    src = Path(nsf.__file__).resolve().parent
    assert "neuroscifi.nervous.cli_foresight" in nervous_cli.CLI_MODULES
    assert "set_mode" not in (src / "setup_cli.py").read_text()
