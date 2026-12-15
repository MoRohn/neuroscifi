"""Owner decision D-P5 (2026-12-14, option A): a service tool whose risk the grant does not state counts as
`irreversible` (authority.classify). These are the words the owner reads about it: the refusal's own phrase in the
task's answer and in `nsf nervous explain`, and the help of the one option that states a tool's risk."""
import argparse

from neuroscifi.nervous import cli as nervous_cli
from neuroscifi.nervous import explain, report, vocab, words


def _refused_step(refusal):
    return {"n": 1, "intention": {"verb": "edit", "object": "the contact"}, "decision": "refused",
            "refusal": refusal, "result": "not_performed", "level": "api", "op": "mcp_call", "risk": "irreversible",
            "predicates": [], "failed": [], "verdict": "unknown", "channel": "none", "after_digest": None,
            "unexpected": 0, "recovery": None}


def test_the_reason_names_the_option_that_states_a_tool_s_risk():
    said = words.REASON_WORDS[words.TOOL_RISK_REASON]
    assert said == words.TOOL_RISK_REFUSED
    assert "nsf nervous grant service NAME --tool-risk TOOL=RISK" in said
    assert "cannot be undone" in said and "your permission" in said
    assert words.TOOL_RISK_REASON not in vocab.REFUSALS          # report-only: no step or episode row holds it
    text = report.sentence("refused", "none", "Change the phone number of Ada", words.TOOL_RISK_REASON)
    assert text == ("Your Neuro agent did not do what was asked (Change the phone number of Ada) because the "
                    "service's tool has no risk stated in your permission, so it counts as a change that cannot be "
                    "undone; to allow it, state its true risk in the permission (nsf nervous grant service NAME "
                    "--tool-risk TOOL=RISK). Nothing was changed.")
    assert report.sentence("refused", "none", "x", "risk_above_objective") == \
        "Your Neuro agent did not do what was asked (x) because the action went further than the request allows. " \
        "Nothing was changed."


def test_explain_says_an_unstated_tool_s_refusal_in_its_own_words_only_for_a_risk_refusal():
    for refusal in ("risk_above_verb", "risk_above_objective", "risk_above_grant"):
        assert words.TOOL_RISK_REFUSED in explain.step_sentence(_refused_step(refusal), unstated=True)
        assert words.TOOL_RISK_REFUSED not in explain.step_sentence(_refused_step(refusal))
        assert words.REASON_WORDS[refusal] in explain.step_sentence(_refused_step(refusal))
    other = explain.step_sentence(_refused_step("out_of_scope"), unstated=True)
    assert words.TOOL_RISK_REFUSED not in other and words.REASON_WORDS["out_of_scope"] in other


def test_the_tool_risk_option_says_an_unnamed_tool_counts_as_irreversible():
    parser = argparse.ArgumentParser(prog="nsf")
    nervous_cli.register(parser.add_subparsers(dest="command"))
    service = parser._subparsers._group_actions[0].choices["nervous"]._subparsers._group_actions[0] \
        .choices["grant"]._subparsers._group_actions[0].choices["service"]
    option = next(a for a in service._actions if "--tool-risk" in a.option_strings)
    assert ", ".join(vocab.RISK_CLASSES) in option.help
    assert "a tool not named here counts as irreversible" in option.help
