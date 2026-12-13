"""The words of `nsf nervous status`, `explain` and `probe` (NERVOUS SPEC 16.3; lane N7): the templates are pinned
here (a change of wording is a change of this file), the agent is a token rendered by agent_words (tests/
test_agent_tokens.py holds G2 over the whole source), the machine is "your machine", and nothing claims an
improvement."""
from contextlib import closing
import re

import pytest

from neuroscifi.agent_words import words
from neuroscifi.instance import store
from neuroscifi.nervous import cli as nervous_cli, explain, grants, status
from neuroscifi.webcortex import state

import nervous_rowkit as kit

T0 = 1_800_000_000.0
NOW = T0 + 120
CLAIMS = re.compile(r"\b(better|improv\w*|faster|smarter|learns?\b|getting|grows?|Spark|this machine|the machine)\b",
                    re.I)

STATUS = {
    "CAN_ACT": "{Agent} can act in COUNT you allowed: PLACES.",
    "NO_GRANT": "No grant: {agent} does not act anywhere.",
    "STOPPED": "Stopped by you: nothing acts until `nsf nervous resume` (the settings were last written WHEN).",
    "TODAY": "Today: TASKS, OPERATIONS; PASSED checked another way and passed, FAILED failed, REFUSED refused.",
    "TODAY_SAME": " SAME of the operations passed only a check made in the same place they changed.",                           # v1 N2
    "TODAY_CUT": " CUT cut off midway, so whether they happened is not known.",
    "ENDED": "Action tasks that ended today: ITEMS.",
    "TODAY_NOTHING": "Today: no action task and no operation.",
    "RESULTS": "Results by level so far (recent results weigh more): LINES.",
    "RESULTS_NONE": "Results by level: nothing has acted yet.",
    "SKILLS_NONE": "Skills: none yet.",
    "POLICY": "Last change to a setting: FIELD from BEFORE to AFTER, by WHO on WHEN; STATE.",     # N17 D4
    "DEVICES_NONE": "Devices: none enrolled besides your machine.",
    "PROBE": "What each level can do on your machine right now: nsf nervous probe.",
}
EXPLAIN = {
    "EPISODE": "Episode EPISODE in KIND on DEVICE; what was asked allows at most RISK.",
    "STEP": "Step NUMBER: wanted to VERB 'OBJECT'; ",
    "STEP_REFUSED": "refused: REASON; nothing was done.",
    "OUTCOME": "Outcome: OUTCOMEHOWWHY; STEPS, CALLS, TOKENS, RECOVERIES, SECONDS s.",
    "NO_TASK": "No action task yet: nothing to explain.",
}


@pytest.mark.parametrize("module,pinned", [(status, STATUS), (explain, EXPLAIN)])
def test_templates_are_pinned(module, pinned):
    for name, text in pinned.items():
        assert getattr(module, name) == text, name
    assert all(t in module.TEMPLATES for t in pinned.values())


def test_every_template_says_your_machine_and_claims_nothing():
    for template in status.TEMPLATES + explain.TEMPLATES + (
            nervous_cli.PROBE_READY, nervous_cli.PROBE_NOT, nervous_cli.PROBE_NO_GRANT,
            nervous_cli.PROBE_NO_GRANT_NO_LEVEL, nervous_cli.PROBE_SANDBOX, nervous_cli.PROBE_NO_SANDBOX,
            nervous_cli.PROBE_PHONE, nervous_cli.PROBE_NO_PHONE):
        assert not CLAIMS.search(template), template
    words_of = " ".join(list(status.POLICY_BY.values()) + list(status.POLICY_STATE.values())
                        + list(explain.REASON_WORDS.values()) + list(explain.OUTCOME_WORDS.values())
                        + list(explain.CHANNEL_WORDS.values()) + list(explain.RUNG_WORDS.values())
                        + list(explain.RESULT_WORDS.values()) + list(status.LEVEL_WORDS.values()))
    assert not CLAIMS.search(words_of)


def test_every_reason_the_loop_can_give_has_words():
    from neuroscifi.nervous import vocab
    assert set(vocab.GIVE_UP_REASONS) <= set(explain.REASON_WORDS)
    assert set(vocab.REFUSALS) <= set(explain.REASON_WORDS)
    assert set(vocab.LEVELS) == set(status.LEVEL_WORDS)


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, T0)) as db:
        state.set_config(db, {"enabled": True}, T0)
    notes = tmp_path / "Notes"
    notes.mkdir()
    db = store.connect(path)
    yield db, notes
    db.close()


def test_the_rendered_words_name_the_agent_and_claim_nothing(individual):
    db, notes = individual
    _, lines = status.build(db, NOW, web_on=True)
    assert lines[0] == words(status.NO_GRANT) == "No grant: your Neuro agent does not act anywhere."
    _, lines = status.build(db, NOW, web_on=True, name="Ada")
    assert lines[0] == "No grant: Ada does not act anywhere."
    gid = grants.grant(db, {"environment": "files", "scope_kind": "path_prefix", "scope_value": str(notes),
                            "risk_max": "persistent"}, T0 + 1, by="owner_cli")
    verified, refused = kit.two_tasks(db, gid, T0 + 2)
    said = status.build(db, NOW, web_on=False)[1]
    said += explain.explain(db, verified, NOW)[1] + explain.explain(db, refused, NOW)[1]
    text = "\n".join(said)
    assert not CLAIMS.search(text) and "{" not in text
    assert said[0] == "Your Neuro agent can act in 1 place you allowed: the folder Notes (lasting changes)."
    assert said[1] == words(status.WEB_OFF) == ("Web research is off. Actions do not need it: your Neuro agent still "
                                                "acts in the places you allowed (a site you allowed included), and an "
                                                "action never searches the web.")       # owner decision D-N7
    assert "your machine" in text


def test_a_damaged_settings_row_is_said_first(individual):
    db, _ = individual
    with store.write(db):
        db.execute("INSERT INTO meta(key, value) VALUES('nervous', '{not json')")
    _, lines = status.build(db, NOW, web_on=True)
    assert lines[0] == ("The nervous settings could not be read (unreadable); your Neuro agent does nothing in your "
                        "environments until you run `nsf nervous config reset`.")
    assert lines[1] == words(status.NO_GRANT)
