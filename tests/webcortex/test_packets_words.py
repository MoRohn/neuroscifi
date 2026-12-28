"""Which body, which session and which day a person asked for, and whose record a page is: words only, no network."""
from datetime import date

import pytest

from neuroscifi.webcortex import assistance, navigation


@pytest.mark.parametrize("words,body,locality", [
    ("Find the latest meeting packet for Marin County Board of Supervisors.", "Marin County Board of Supervisors", "Marin County"),
    ("Find the latest meeting packet for Stadtrat Zürich.", "Stadtrat Zürich", "Zürich"),
    ("Find the Wellington City Council agenda packet for last Tuesday's meeting", "Wellington City Council", "Wellington"),
    ("Find the packet for the March 3 2026 special meeting of the Peel District School Board and find the budget items.",
     "Peel District School Board", "Peel"),
    ("Find the packet for the Council of the City of Elm's March 3 work session at http://a.example/x. Check it.",
     "Council of the City of Elm", "Elm"),
    ("Find the Town of Elm Planning Board packet for March 2026", "Town of Elm Planning Board", "Elm"),
    ("Find the packet for the Transport Committee of the Parliament of Freedonia next Tuesday",
     "Transport Committee of the Parliament of Freedonia", "Freedonia"),
    ("Show the latest Metro Transit Authority board packet", "Metro Transit Authority board", "Metro"),
    ("Find the next St. Paul City Council meeting packet, and save it in my work folder on laptop.",
     "St. Paul City Council", "St. Paul"),
    ("find the latest meeting packet for bath and north east somerset council and save it in my work folder on laptop",
     "bath and north east somerset council", "bath and north east somerset"),
    ("Find the meeting packet for our council", "", ""), ("Find the meeting packet at http://x.example/a.pdf", "", ""),
])
def test_the_body_is_taken_from_the_words_and_never_defaulted(words, body, locality):
    g = assistance.goal(words)
    assert (g["body"], g["locality"]) == (body, locality) and g["packet"]


@pytest.mark.parametrize("words,when,session", [
    ("the March 3 2026 special meeting packet", ["on", "2026-03-03"], "special"),
    ("the packet for the 14 August 2026 work session", ["on", "2026-08-14"], "work session"),
    ("the packet for the March 3 meeting", ["day", 3, 3], ""), ("last Tuesday's meeting packet", ["weekday", 1, -1], ""),
    ("the packet for Tuesday's meeting", ["weekday", 1, 0], ""), ("yesterday's meeting packet", ["offset", -1], ""),
    ("the next regular meeting packet", ["next"], "regular"), ("the latest meeting packet", ["latest"], ""),
    ("the last emergency meeting packet", ["latest"], "emergency"), ("last week's meeting packet", ["week", -1], ""),
    ("the March 2026 meeting packet", ["months", 2026, 3], ""), ("the meeting packet", None, ""),
])
def test_day_and_session_come_from_the_words(words, when, session):
    g = assistance.goal(f"Find {words} for Elm City Council.")
    assert (g["when"], g["session"], g["body"]) == (when, session, "Elm City Council")


def test_a_place_after_the_name_is_kept_apart():
    g = assistance.goal("Find the meeting packet for Elm City Council, Westshire from yesterday")
    assert (g["body"], g["jurisdiction"], g["when"]) == ("Elm City Council", "Westshire", ["offset", -1])


@pytest.mark.parametrize("rule,expected", [
    (["latest"], ["2026-12-22"]), (["next"], ["2027-01-05"]), (["on", "2026-12-08"], ["2026-12-08"]),
    (["weekday", 1, -1], ["2026-12-22"]), (["weekday", 1, 1], []), (["weekday", 1, 0], ["2026-12-22"]),
    (["day", 1, 5], ["2027-01-05"]), (["month", 0], ["2026-12-08", "2026-12-22"]), (["week", -1], ["2026-12-22"]),
    (["months", None, 1], ["2027-01-05"]), (["offset", -1], []),
])
def test_day_rules_select_listed_days_only(rule, expected):
    listed = ["2027-01-05", "2026-12-08", "2026-12-22"]
    assert navigation._fitting(rule, date(2026, 12, 28), listed) == expected       # a Monday


@pytest.mark.parametrize("text,days", [
    ("Tuesday, March 3rd, 2026", ["2026-03-03"]), ("3. März 2026", ["2026-03-03"]), ("3 mars 2026", ["2026-03-03"]),
    ("03.03.2026", ["2026-03-03"]), ("8/14/2026", ["2026-08-14"]), ("14/8/2026", ["2026-08-14"]),
    ("3/4/2026", []), ("Room 12 2026", []), ("February 30, 2026", []),
])
def test_dates_as_publishers_write_them(text, days):
    assert navigation.dates(text) == days


def test_a_date_with_two_readings_is_settled_by_the_page_or_not_at_all():
    assert assistance.day_first("3/4/2026 and 25/4/2026") is True and assistance.day_first("3/4/2026") is None
    assert navigation.dates("3/4/2026", order=True) == ["2026-04-03"]


@pytest.mark.parametrize("cover,body,same", [
    ("Elm City Council Meeting Packet", "Elm City Council", True),
    ("COUNCIL OF THE CITY OF ELM\nRegular Meeting", "Elm City Council", True),
    ("COUNTY OF MARIN\nBOARD OF SUPERVISORS", "Marin County Board of Supervisors", True),
    ("Stadtrat von Zürich, Sitzung", "Stadtrat Zürich", True), ("STADTRAT ZURICH", "Stadtrat Zürich", True),
    ("Elmwood City Council Meeting", "Elm City Council", False), ("North Elm City Council", "Elm City Council", False),
    ("Elm-Park City Council", "Elm City Council", False), ("Elmwood City Council, Elm Room", "Elm City Council", False),
    ("Elm City Council Finance Committee", "Elm City Council", False), ("Elm Planning Commission", "Elm City Council", False),
    ("Elm School District Board, City Hall", "Elm City Council", False),
])
def test_the_whole_name_on_the_cover(cover, body, same):
    assert navigation.names(cover, body) is same
