"""The report's foresight sentences (PREDICTIVE lane action 11): built from the facts foresight's consumer keeps
(nervous/forethought.py), in the product's plain words, with no emotion and no confidence claimed; nothing without
facts, so a report without foresight is the report as before."""
from neuroscifi.nervous import report

CHECKED = {"kind": "checked", "view": "list_contacts", "shows": "old", "noop": False}


def test_each_fact_has_its_sentence():
    assert report.foresight_words([]) == []
    assert report.foresight_words([{"kind": "checking", "view": "list_contacts"}]) == []
    assert report.foresight_words([CHECKED]) == [
        "The service accepted the update; your Neuro agent checked whether the record changed: list_contacts still "
        "shows the earlier value."]
    assert report.foresight_words([dict(CHECKED, shows="changed")], "Ada") == [
        "The service accepted the update; Ada checked whether the record changed: list_contacts shows the change."]
    assert report.foresight_words([{"kind": "paused"}]) == [
        "The two views disagree. Your Neuro agent paused before repeating the update."]
    assert report.foresight_words([{"kind": "suppressed"}]) == [
        "The record already held the value after the update, so your Neuro agent did not repeat the update."]
    assert report.foresight_words([{"kind": "not_landed", "view": "list_contacts"}, {"kind": "retried"}], "Ada") == [
        "The update did not land: the record still showed the earlier value.",
        "Ada made the update once more because the first one did not land."]
    assert report.foresight_words([{"kind": "identity_shifted", "view": "list_contacts"}]) == [
        "The record the request names was not the one read before the work began, so your Neuro agent read the "
        "record again before acting."]
    assert report.foresight_words([{"kind": "noop"}]) == [
        "The record already held that value before the update: nothing was changed."]
    assert report.foresight_words([{"kind": "uncertain", "contradiction": False}]) == [report.FORESIGHT["uncertain"]]
    assert report.foresight_words([{"kind": "uncertain", "contradiction": True}]) == [report.FORESIGHT["disputed"]]


def test_the_checks_said_are_capped_and_unknown_facts_say_nothing():
    many = [dict(CHECKED, view=f"view_{k}") for k in range(9)]
    assert len(report.foresight_words(many)) == report.FORESIGHT_SHOWN
    assert report.foresight_words([{"kind": "checked", "view": "x", "shows": "maybe"}, {"kind": "felt"}]) == []


def test_no_sentence_claims_a_feeling_or_a_confidence():
    for text in report.FORESIGHT.values():
        low = text.lower()
        assert not any(w in low for w in ("confident", "sure", "worried", "happy", "sorry", "feel", "probab", "%"))


def test_build_keeps_the_facts_and_says_them_and_without_them_nothing_changes():
    common = dict(objective="Update Ana: set status to on", outcome="unverified", channel="same_channel",
                  episode="ne_" + "0" * 32, steps=2, levels=["api"], reason=None)
    plain = report.build(**common)
    assert report.build(**common, foresight=()) == plain and "foresight" not in plain["action"]
    facts = [CHECKED, {"kind": "paused"}]
    said = report.build(**common, foresight=facts)
    assert said["action"]["foresight"] == facts
    assert said["limitations"][-2:] == report.foresight_words(facts)
