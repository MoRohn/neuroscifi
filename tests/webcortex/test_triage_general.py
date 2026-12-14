"""V1 K7, lane f2 (code review of the v1 candidate, 2026-12-14): update triage judged as a general mechanism, not
fitted to the journeys' one sentence template per domain. Every sentence here is worded unlike the journey fixture
(acceptance/journeys/updates.py): other sentence shapes, value formats, frames and subjects. Each expected class is
reasoned from what the sentence means against what is held (spec 5.11), never read from the code's output:

- a frame year is the period a statement is about only when the clause carrying the value is about that past period
  (past tense, no present-state word): "Revised in 2026, ... is now 45000 euros" states the present value (a change),
  "was 30000 euros at the 2025 edition" states the 2025 one (an older period);
- the same value in other words confirms: values compared by normalised amount and currency or unit ("EUR 40,000" is
  40000 euros), the subject by what the held item is about, whatever verb or frame the source wraps it in;
- a longer, distinct name ("Atlas North") is another subject than the shorter one ("Atlas");
- an item the owner accepted (their own correction included) still has a period: an update about an earlier one is an
  older period, not a change.

Each case has a control: an irrelevant update stays irrelevant and nothing held moves.

The held-out style check at the end uses two subjects unrelated to Atlas and to the fixture's five domains; its score
on the first run of the new mechanism is reported by lane f2, not tuned here."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import claims, knowledge, orchestrator, temporal, triage
from test_consolidate import T0
from test_orchestrator import open_individual
from test_triage_repairs import HELD_BUDGET, HELD_DEADLINE, RAIN, held
from test_update_triage import _source

DEADLINE_DAY = 1804982400.0          # 14 March 2027, the date the held deadline states


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def said(db, task, host, sentence, at):
    """A source of `task` stating `sentence`, dated as extraction dates a claim (claims._event_at over
    temporal.event_dates, the page published at `at`)."""
    return _source(db, task, host, sentence, at, claims._event_at(temporal.event_dates(sentence, reference=at), at))


def atlas(db):
    """Atlas holds its review budget (40000 euros) and its report deadline (14 March 2027), both accepted; the
    deadline dated as extraction dates it (the one date its sentences state)."""
    budget, _ = held(db, [HELD_BUDGET, "Officials said that the Atlas review budget is 40000 euros."], "atlas",
                     T0 - 3000, 1)
    deadline, _ = held(db, [HELD_DEADLINE, "The Atlas report deadline is 14 March 2027, the office said."], "atlas",
                       T0 - 2900, 2)
    with store.write(db):
        db.execute("UPDATE web_knowledge SET event_at=? WHERE id=?", (DEADLINE_DAY, deadline))
    return budget, deadline


def judge(db, sentences, *, project="atlas", topic="Atlas review budget and report deadline", task="t-f2"):
    """{sentence: (class, knowledge id judged against)} for sources published one after another before T0."""
    mon = orchestrator.submit(db, "news", T0 - 1500, origin="monitor:1")["id"]
    with store.write(db):
        ids = [said(db, mon, f"h{i}.example", s, T0 - 1400 + 10 * i) for i, s in enumerate(sentences)]
        rows = {r["source_id"]: r for r in triage.classify(db, task, ids, project=project, topic=topic, now=T0)}
    return {s: (rows[i]["class"], rows[i]["knowledge_id"]) for s, i in zip(sentences, ids)}


def test_a_present_value_framed_by_a_revision_year_is_a_change(individual):
    db, _ = individual
    budget, _ = atlas(db)
    revised = "Revised in 2026, the Atlas review budget is now 45000 euros."
    got = judge(db, [revised, RAIN])
    assert got == {revised: ("changes", budget), RAIN: ("irrelevant", None)}
    assert knowledge.row(db, budget)["status"] == "accepted"                   # control: nothing held moved


def test_a_past_value_at_an_earlier_edition_is_an_older_period(individual):
    db, _ = individual
    budget, _ = atlas(db)
    edition = "The Atlas review budget was 30000 euros at the 2025 edition."
    got = judge(db, [edition, RAIN])
    assert got == {edition: ("older_period", budget), RAIN: ("irrelevant", None)}


@pytest.mark.parametrize("wording", ["The Atlas review budget remains at 40000 euros.",
                                     "The Atlas review budget is EUR 40,000."])
def test_the_held_value_in_other_words_or_another_currency_format_confirms(individual, wording):
    db, _ = individual
    budget, _ = atlas(db)
    other = wording.replace("40000", "48000").replace("40,000", "48,000")       # control: another value changes it
    got = judge(db, [wording, other, RAIN])
    assert got == {wording: ("confirms", budget), other: ("changes", budget), RAIN: ("irrelevant", None)}


def test_a_longer_distinct_name_is_not_the_held_subject(individual):
    db, _ = individual
    budget, _ = atlas(db)
    north = "The Atlas North review budget is 40000 euros."
    plain = "The Atlas review budget is 52000 euros."                          # control: the held subject itself
    got = judge(db, [north, plain, RAIN])
    assert got[north] == ("new", None)        # about the subject's words, about no held item (spec 5.11 "new")
    assert got[plain] == ("changes", budget) and got[RAIN] == ("irrelevant", None)


def test_a_deadline_first_set_in_an_earlier_year_and_now_moved_is_a_change(individual):
    db, _ = individual
    _, deadline = atlas(db)
    moved = "The Atlas report deadline, first set in 2026, is now 2 February 2027."
    got = judge(db, [moved, RAIN])
    assert got == {moved: ("changes", deadline), RAIN: ("irrelevant", None)}


@pytest.mark.parametrize("how", ["asserted", "reviewed"])
def test_after_the_owner_accepts_a_correction_an_older_period_update_stays_older(individual, how):
    """Found by lane s1: once the owner accepted a correction of the deadline, an update about an earlier period was
    classed as a change of the accepted correction."""
    db, _ = individual
    _, deadline = atlas(db)
    correction = "The Atlas report deadline is 21 March 2027."
    if how == "asserted":                       # the owner says it (nsf knowledge assert, the console's correction)
        new = knowledge.assert_fact(db, correction, T0 - 1450, project="atlas")["id"]
    else:                                       # a research found it and the owner accepted the new version
        new, _ = held(db, [correction, "The Atlas report deadline is 21 March 2027, the office said."], "atlas",
                      T0 - 1450, 3)
    with store.write(db):
        db.execute("UPDATE web_knowledge SET event_at=NULL WHERE id=?", (new,))
    assert knowledge.row(db, new)["status"] == "accepted"
    stale = "In 2025 the Atlas report deadline was 3 March 2025."
    later = "The Atlas report deadline is 28 March 2027."                     # control: a present value changes it
    got = judge(db, [stale, later, RAIN])
    assert got == {stale: ("older_period", new), later: ("changes", new), RAIN: ("irrelevant", None)}


def test_sources_from_before_the_owner_s_correction_that_say_its_value_confirm_it(individual):
    """Found when the site's replay was recorded again after the line above: a fact the owner stated is about when it
    was stated, but a source that merely appeared before the statement (the one the owner took it from, a copy) is not
    about an earlier period; only one that says its own earlier period is."""
    db, _ = individual
    budget, _ = atlas(db)
    first = "Officials put the Atlas review budget at 46000 euros after the audit."
    copy = first                                                               # the same story on another host
    stale = "The Atlas review budget was 30000 euros in 2024."                 # control: its own earlier period
    mon = orchestrator.submit(db, "news", T0 - 1500, origin="monitor:1")["id"]
    with store.write(db):
        ids = [said(db, mon, f"h{i}.example", s, T0 - 1400 + 10 * i) for i, s in enumerate([first, copy, stale, RAIN])]
    new = knowledge.assert_fact(db, "The Atlas review budget is 46000 euros.", T0 - 1000, project="atlas")["id"]
    assert knowledge.row(db, budget)["status"] != "accepted"                  # the correction replaced the held one
    with store.write(db):
        rows = triage.classify(db, "t-f2", ids, project="atlas", topic="Atlas review budget", now=T0)
    assert [(r["class"], r["knowledge_id"]) for r in rows] == [
        ("confirms", new), ("repeat", new), ("older_period", new), ("irrelevant", None)]


# ---- held-out style check: two subjects unrelated to Atlas and to the fixture's domains -----------------------------
# Written before the new mechanism was run on them. Each expected class is reasoned from meaning (spec 5.11 first match
# wins: other_project, older_period, repeat, changes, confirms, new, irrelevant). "Varga Kids" is held by its own
# project (a near name with an item: other_project); "Okafor Bay" by none (a near name without one: new).

VARGA = "The Varga clinic consultation fee is 60 euros."
OKAFOR = "The Okafor wind farm generates 120 megawatts."
HELD_OUT = {
    "varga": [
        ("From March the Varga clinic charges 75 euros for a consultation.", "changes"),
        ("A consultation at the Varga clinic still costs 60 euros.", "confirms"),
        ("The Varga clinic consultation fee was 50 euros in 2024.", "older_period"),
        ("Varga clinic consultation fee: EUR 60.", "confirms"),
        ("The Varga Kids clinic consultation fee is 40 euros.", "other_project"),
        ("The Varga clinic opened a second waiting room.", "new"),
        ("The Varga clinic consultation fee has risen to 70 euros.", "changes"),
        ("Parking near the station is free on Sundays.", "irrelevant"),
    ],
    "okafor": [
        ("The Okafor wind farm now generates 135 megawatts.", "changes"),
        ("The Okafor wind farm generated 90 megawatts in 2023.", "older_period"),
        ("Okafor's wind farm generates 120 MW, the operator said.", "confirms"),
        ("The Okafor Bay wind farm generates 300 megawatts.", "new"),
        ("Since the 2025 upgrade, the Okafor wind farm generates 150 megawatts.", "changes"),
        ("The Okafor wind farm does not generate 120 megawatts.", "changes"),
        ("Two new cafes opened on the harbour front.", "irrelevant"),
        ("As of 2022, the Okafor wind farm generated 80 megawatts.", "older_period"),
    ],
}


def held_out(db):
    """The two subjects held as accepted items, and the judged classes of every held-out sentence:
    [(sentence, expected, got)]."""
    held(db, [VARGA, "Patients said the Varga clinic consultation fee is 60 euros."], "varga", T0 - 3000, 11)
    held(db, ["The Varga Kids clinic consultation fee is 35 euros.",
              "The Varga Kids clinic consultation fee is 35 euros, the clinic said."], "varga kids", T0 - 2950, 12)
    held(db, [OKAFOR, "The Okafor wind farm generates 120 megawatts, the operator said."], "okafor", T0 - 2900, 13)
    out = []
    for project, topic in (("varga", "Varga clinic consultation fee"), ("okafor", "Okafor wind farm output")):
        sentences = [s for s, _ in HELD_OUT[project]]
        got = judge(db, sentences, project=project, topic=topic, task=f"t-{project}")
        out += [(s, want, got[s][0]) for s, want in HELD_OUT[project]]
    return out


def test_held_out_style_sentences_on_two_unrelated_subjects(individual):
    """First run of the new mechanism on these 16: 15 classed right (the code before lane f2: 13). The one miss is a
    limit, kept here as such and written in docs/CAPABILITIES.md: a source that rewords the fact with its own verb
    between the held subject's words ("charges 75 euros for a consultation" against "consultation fee") is not
    recognised as that fact; it is classed by its words alone (new). Nothing was adjusted after the first run."""
    db, _ = individual
    judged = held_out(db)
    assert len(judged) >= 12 and len({w for _, w, _ in judged}) == 6
    wrong = [(s, want, got) for s, want, got in judged if want != got]
    assert wrong == [("From March the Varga clinic charges 75 euros for a consultation.", "changes", "new")]
