"""The agent's words in Python (src/neuroscifi/agent_words.py) against the shared contract tests/data/agent_words.json:
the same four forms as the JavaScript helper (presence/web/agent.mjs, tests/presence/test_agent_words_js.py), every
case and every error. Pure Python."""
import json
from pathlib import Path

import pytest

from neuroscifi import agent_words

VECTORS = json.loads((Path(__file__).resolve().parent / "data" / "agent_words.json").read_text(encoding="utf-8"))


def test_the_forms_are_the_contract():
    assert agent_words.FORMS == VECTORS["forms"]
    assert agent_words.ISOLATE == (VECTORS["isolate"]["open"], VECTORS["isolate"]["close"])
    assert set(VECTORS["forms"]["en"]) == {"{agent}", "{Agent}", "{agent's}", "{Agent's}"}


@pytest.mark.parametrize("case", VECTORS["cases"], ids=lambda c: f"{c['template'][:24]}|{c['name']}|{c['isolate']}")
def test_every_case(case):
    got = agent_words.words(case["template"], case["name"], lang=case["lang"], isolate=case["isolate"])
    assert got == case["out"]


@pytest.mark.parametrize("case", VECTORS["errors"], ids=lambda c: c["lang"])
def test_an_unknown_language_is_refused(case):
    with pytest.raises(ValueError):
        agent_words.words(case["template"], case["name"], lang=case["lang"])


def test_the_vectors_cover_the_contract():
    """Never fewer cases than the paper's 23; the default is never isolated; a name ending in '.' drops one '.'."""
    cases = VECTORS["cases"]
    assert len(cases) >= 23
    assert any(c["name"] is None and c["isolate"] for c in cases)
    assert any(c["name"] and c["name"].endswith(".") and c["template"].count("{agent}.") for c in cases)
    assert any(c["name"] and "$&" in c["name"] for c in cases)
