"""Sleep windows (sleep/window.py): the schedule's arithmetic in local time, across midnight, weekly schedules, the
changes of the clocks, a change of zone, and a host whose zone cannot be used. Expected instants are written out as
UTC times, not computed with the module."""

import importlib.resources
import os
import threading
import zoneinfo
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import pytest

from neuroscifi.sleep import window

UTC = timezone.utc
NY, PARIS, TOKYO = (
    ZoneInfo("America/New_York"),
    ZoneInfo("Europe/Paris"),
    ZoneInfo("Asia/Tokyo"),
)
DAILY = window.DEFAULT_SCHEDULE


def at(*args) -> float:
    """POSIX seconds of a UTC time."""
    return datetime(*args, tzinfo=UTC).timestamp()


def hm(hours, minutes=0) -> int:
    return hours * 60 + minutes


def only(weekday: str, start: int, end: int) -> window.Schedule:
    days = [None] * 7
    days[window.DAYS.index(weekday)] = window.Span(start, end)
    return window.Schedule(tuple(days))


# ---- the default window and midnight --------------------------------------------------------------------------------


def test_the_default_window_is_23_to_6_local_every_day_and_crosses_midnight():
    assert (
        DAILY.days == (window.Span(hm(23), hm(6)),) * 7
        and DAILY.days[0].crosses_midnight
    )
    # Tokyo is UTC+9 all year: 23:00 on 2026-12-07 is 14:00 UTC; 06:00 on the 8th is 21:00 UTC
    found = window.window_on(DAILY, TOKYO, date(2026, 12, 7))
    assert found == window.Window(
        at(2026, 12, 7, 14), at(2026, 12, 7, 21), "2026-12-07"
    )
    assert found.seconds == 7 * 3600


def test_a_window_that_crosses_midnight_belongs_to_the_day_it_starts_and_is_found_after_midnight():
    now = at(2026, 12, 7, 18)  # 03:00 on 2026-12-08 in Tokyo
    assert window.open_at(DAILY, TOKYO, now) == window.Window(
        at(2026, 12, 7, 14), at(2026, 12, 7, 21), "2026-12-07"
    )


def test_a_window_inside_one_day_does_not_cross_midnight():
    sched = window.Schedule.daily(hm(1, 30), hm(5))
    found = window.window_on(sched, TOKYO, date(2026, 12, 8))
    assert found == window.Window(
        at(2026, 12, 7, 16, 30), at(2026, 12, 7, 20), "2026-12-08"
    )


# ---- bounds ---------------------------------------------------------------------------------------------------------


def test_the_start_is_included_and_the_end_is_not():
    w = window.window_on(DAILY, TOKYO, date(2026, 12, 7))
    assert window.open_at(DAILY, TOKYO, w.start) == w
    assert window.open_at(DAILY, TOKYO, w.start - 1) is None
    assert window.open_at(DAILY, TOKYO, w.end - 0.001) == w
    assert window.open_at(DAILY, TOKYO, w.end) is None
    assert w.contains(w.start) and not w.contains(w.end)


def test_touching_windows_hand_over_at_the_shared_instant():
    days = (window.Span(hm(22), hm(2)), window.Span(hm(2), hm(4))) + (None,) * 5
    sched = window.Schedule(days)
    first = window.window_on(sched, TOKYO, date(2026, 12, 7))  # a Monday
    second = window.window_on(sched, TOKYO, date(2026, 12, 8))
    assert first.end == second.start
    assert window.open_at(sched, TOKYO, first.end) == second


# ---- next window ----------------------------------------------------------------------------------------------------


def test_the_next_window_is_the_one_starting_at_or_after_now():
    w = window.window_on(DAILY, TOKYO, date(2026, 12, 7))
    assert window.next_window(DAILY, TOKYO, w.start) == w
    assert window.next_window(DAILY, TOKYO, w.start + 1) == window.window_on(
        DAILY, TOKYO, date(2026, 12, 8)
    )
    assert window.next_window(DAILY, TOKYO, w.start - 3600) == w


def test_the_next_window_skips_days_without_sleep_and_none_comes_from_an_empty_schedule():
    sched = only("fri", hm(23), hm(6))
    now = at(2026, 12, 7, 0)  # Monday 09:00 in Tokyo
    assert window.next_window(sched, TOKYO, now) == window.Window(
        at(2026, 12, 11, 14), at(2026, 12, 11, 21), "2026-12-11"
    )
    assert window.next_window(window.Schedule((None,) * 7), TOKYO, now) is None
    assert window.open_at(window.Schedule((None,) * 7), TOKYO, now) is None


# ---- weekly schedule ------------------------------------------------------------------------------------------------


def test_a_weekly_schedule_gives_each_weekday_its_own_window_and_a_day_without_sleep_none():
    weekday = window.Span(hm(23), hm(6))
    sched = window.Schedule(
        (
            weekday,
            weekday,
            weekday,
            weekday,
            None,
            window.Span(hm(0, 30), hm(8)),
            window.Span(hm(22), hm(5)),
        )
    )
    # Monday 2026-12-07 00:00 to Monday 2026-12-14 00:00 in Tokyo
    found = window.windows(sched, TOKYO, at(2026, 12, 6, 15), at(2026, 12, 13, 15))
    assert [w.day for w in found] == [
        "2026-12-06",  # Sunday's window is still open at Monday 00:00
        "2026-12-07",
        "2026-12-08",
        "2026-12-09",
        "2026-12-10",
        "2026-12-12",  # Friday the 11th has none; Saturday's starts at 00:30
        "2026-12-13",  # Sunday's starts at 22:00, inside the range
    ]
    assert found[0] == window.Window(
        at(2026, 12, 6, 13), at(2026, 12, 6, 20), "2026-12-06"
    )
    assert found[-2] == window.Window(
        at(2026, 12, 11, 15, 30), at(2026, 12, 11, 23), "2026-12-12"
    )
    assert found[-1] == window.Window(
        at(2026, 12, 13, 13), at(2026, 12, 13, 20), "2026-12-13"
    )
    assert window.window_on(sched, TOKYO, date(2026, 12, 11)) is None


@pytest.mark.parametrize(
    "days,word",
    [
        (
            (window.Span(hm(20), hm(10)), window.Span(hm(8), hm(12))) + (None,) * 5,
            "schedule_overlap",
        ),
        ((None,) * 6 + (window.Span(hm(23), hm(7)),), None),
        (
            (window.Span(hm(6), hm(9)),) + (None,) * 5 + (window.Span(hm(23), hm(7)),),
            "schedule_overlap",
        ),
        (
            (window.Span(hm(6), hm(9)),) + (None,) * 5 + (window.Span(hm(23), hm(6)),),
            None,
        ),
        ((window.Span(1, 2),) * 6, "bad_schedule"),
        ([window.Span(1, 2)] * 7, "bad_schedule"),
        (("23:00",) * 7, "bad_schedule"),
    ],
)
def test_a_schedule_whose_windows_would_overlap_or_that_is_not_seven_days_is_refused(
    days, word
):
    if word is None:
        assert window.Schedule(days).days == tuple(days)
    else:
        with pytest.raises(ValueError, match=f"^{word}$"):
            window.Schedule(days)


@pytest.mark.parametrize(
    "start,end,word",
    [
        (0, 0, "empty_window"),
        (-1, 5, "bad_time"),
        (0, 1440, "bad_time"),
        (True, 5, "bad_time"),
    ],
)
def test_a_span_must_be_two_different_minutes_of_the_day(start, end, word):
    with pytest.raises(ValueError, match=f"^{word}$"):
        window.Span(start, end)


# ---- changes of the clocks ------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "tz,night,start,end",
    [
        # New York: clocks forward 2026-03-08 02:00 EST -> 03:00 EDT; back 2026-11-01 02:00 EDT -> 01:00 EST
        (NY, date(2026, 3, 7), at(2026, 3, 8, 4), at(2026, 3, 8, 10)),  # 6 hours
        (NY, date(2026, 10, 31), at(2026, 11, 1, 3), at(2026, 11, 1, 11)),  # 8 hours
        # Paris: forward 2026-03-29 02:00 CET -> 03:00 CEST; back 2026-10-25 03:00 CEST -> 02:00 CET
        (PARIS, date(2026, 3, 28), at(2026, 3, 28, 22), at(2026, 3, 29, 4)),
        (PARIS, date(2026, 10, 24), at(2026, 10, 24, 21), at(2026, 10, 25, 5)),
        # Tokyo keeps UTC+9: the same night is 7 hours
        (TOKYO, date(2026, 3, 28), at(2026, 3, 28, 14), at(2026, 3, 28, 21)),
    ],
)
def test_a_window_across_a_change_of_the_clocks_lasts_its_length_less_or_more_the_shift(
    tz, night, start, end
):
    assert window.window_on(DAILY, tz, night) == window.Window(
        start, end, night.isoformat()
    )


def test_a_start_in_the_skipped_hour_moves_to_the_moment_the_clocks_changed():
    # New York, Sunday 2026-03-08: 02:30 does not exist; the clocks moved at 07:00 UTC (02:00 EST = 03:00 EDT)
    sched = only("sun", hm(2, 30), hm(6))
    assert window.window_on(sched, NY, date(2026, 3, 8)) == window.Window(
        at(2026, 3, 8, 7), at(2026, 3, 8, 10), "2026-03-08"
    )
    # Paris, Sunday 2026-03-29: 02:15 does not exist; the clocks moved at 01:00 UTC
    sched = only("sun", hm(2, 15), hm(5))
    assert window.window_on(sched, PARIS, date(2026, 3, 29)) == window.Window(
        at(2026, 3, 29, 1), at(2026, 3, 29, 3), "2026-03-29"
    )


def test_an_end_in_the_skipped_hour_moves_to_the_same_moment():
    sched = only(
        "sat", hm(23), hm(2, 30)
    )  # ends Sunday 2026-03-08 02:30 in New York, which does not exist
    assert window.window_on(sched, NY, date(2026, 3, 7)) == window.Window(
        at(2026, 3, 8, 4), at(2026, 3, 8, 7), "2026-03-07"
    )


def test_a_window_wholly_inside_the_skipped_hour_lasts_nothing_and_is_left_out():
    sched = only("sun", hm(2, 10), hm(2, 40))
    assert window.window_on(sched, NY, date(2026, 3, 8)) is None
    assert window.window_on(sched, NY, date(2026, 3, 15)) == window.Window(
        at(2026, 3, 15, 6, 10), at(2026, 3, 15, 6, 40), "2026-03-15"
    )
    nxt = window.next_window(sched, NY, at(2026, 3, 8, 0))
    assert nxt.day == "2026-03-15"


def test_a_start_in_the_repeated_hour_is_its_first_occurrence():
    # New York, Sunday 2026-11-01: 01:30 happens at 05:30 UTC (EDT) and again at 06:30 UTC (EST)
    sched = only("sun", hm(1, 30), hm(5))
    assert window.window_on(sched, NY, date(2026, 11, 1)) == window.Window(
        at(2026, 11, 1, 5, 30), at(2026, 11, 1, 10), "2026-11-01"
    )
    # Paris, Sunday 2026-10-25: 02:30 happens at 00:30 UTC (CEST) and again at 01:30 UTC (CET)
    sched = only("sun", hm(2, 30), hm(4))
    assert window.window_on(sched, PARIS, date(2026, 10, 25)) == window.Window(
        at(2026, 10, 25, 0, 30), at(2026, 10, 25, 3), "2026-10-25"
    )


# ---- a change of zone or schedule -----------------------------------------------------------------------------------


def test_a_change_of_zone_gives_no_overlap_nor_a_window_that_goes_back_when_the_last_end_is_passed():
    recorded = window.window_on(DAILY, PARIS, date(2026, 12, 7))  # 22:00 to 05:00 UTC
    assert (recorded.start, recorded.end) == (at(2026, 12, 7, 22), at(2026, 12, 8, 5))
    now = at(
        2026, 12, 8, 4, 30
    )  # the owner moves the zone to New York while that window is open
    # New York's window of the 7th is 04:00 to 11:00 UTC: open now, and overlapping the recorded one
    unguarded = window.open_at(DAILY, NY, now)
    assert unguarded.start < recorded.end
    # given the last recorded end, nothing before it is offered
    assert window.open_at(DAILY, NY, now, not_before=recorded.end) is None
    following = window.next_window(DAILY, NY, now, not_before=recorded.end)
    assert following == window.Window(recorded.end, at(2026, 12, 8, 11), "2026-12-07")
    later = window.windows(DAILY, NY, now, at(2026, 12, 12), not_before=recorded.end)
    assert all(w.start >= recorded.end for w in later)
    assert all(a.end <= b.start for a, b in zip(later, later[1:]))
    # and missed windows counted from that end cannot include the overlapping one
    assert window.missed(DAILY, NY, recorded.end, at(2026, 12, 10, 12)) == later[1:3]


def test_a_change_back_to_an_earlier_zone_never_offers_a_window_that_ends_before_the_last_end():
    recorded = window.window_on(
        DAILY, NY, date(2026, 12, 7)
    )  # 04:00 to 11:00 UTC on the 8th
    now = recorded.end
    assert window.open_at(DAILY, PARIS, now, not_before=recorded.end) is None
    nxt = window.next_window(DAILY, PARIS, now, not_before=recorded.end)
    assert (
        nxt == window.window_on(DAILY, PARIS, date(2026, 12, 8))
        and nxt.start >= recorded.end
    )


def test_a_change_of_schedule_inside_an_open_window_is_clipped_to_the_last_end():
    recorded = window.window_on(DAILY, TOKYO, date(2026, 12, 7))  # 14:00 to 21:00 UTC
    longer = window.Schedule.daily(hm(22), hm(8))  # 13:00 to 23:00 UTC
    now = at(2026, 12, 7, 21)
    assert window.open_at(longer, TOKYO, now, not_before=recorded.end) == window.Window(
        recorded.end, at(2026, 12, 7, 23), "2026-12-07"
    )


# ---- missed windows -------------------------------------------------------------------------------------------------


def test_missed_windows_are_the_last_seven_that_passed_entirely():
    since = at(2026, 11, 1)
    now = at(
        2026, 12, 7, 18
    )  # 03:00 in Tokyo: the window of the 7th is open, so not missed
    found = window.missed(DAILY, TOKYO, since, now)
    assert len(found) == window.MISSED_LIMIT == 7
    assert [w.day for w in found] == [
        (date(2026, 11, 30) + timedelta(days=n)).isoformat() for n in range(7)
    ]
    assert all(w.end <= now and w.start >= since for w in found)
    assert window.missed(DAILY, TOKYO, since, now, limit=2) == found[-2:]


def test_a_window_open_at_since_or_at_now_is_not_missed_and_nothing_is_missed_before_since():
    w = window.window_on(DAILY, TOKYO, date(2026, 12, 7))
    assert window.missed(DAILY, TOKYO, w.start + 1, w.end + 1) == []
    assert window.missed(DAILY, TOKYO, w.start, w.end) == [w]
    assert window.missed(DAILY, TOKYO, w.start, w.end - 1) == []
    assert window.missed(DAILY, TOKYO, w.end, w.start) == []
    assert (
        window.missed(window.Schedule((None,) * 7), TOKYO, w.start - 86400 * 30, w.end)
        == []
    )
    assert window.missed(DAILY, TOKYO, w.start, w.end, limit=0) == []


def test_missed_windows_after_a_long_downtime_are_still_the_last_seven():
    since = at(2020, 1, 1)
    now = at(2026, 12, 7, 18)
    found = window.missed(only("wed", hm(23), hm(6)), PARIS, since, now)
    assert (
        len(found) == 7
        and found[-1].day == "2026-12-02"
        and found[0].day == "2026-10-21"
    )


# ---- manual window --------------------------------------------------------------------------------------------------


def test_a_manual_window_is_now_to_now_plus_the_duration_cap():
    now = at(2026, 12, 7, 16)  # 01:00 on the 8th in Tokyo
    assert window.manual(now, 90, TOKYO) == window.Window(now, now + 5400, "2026-12-08")
    assert window.manual(now, 90, NY).day == "2026-12-07"
    for bad in (0, -5, 1.5, True, "90"):
        with pytest.raises(ValueError, match="^bad_duration$"):
            window.manual(now, bad, TOKYO)


# ---- zones ----------------------------------------------------------------------------------------------------------


def test_a_known_zone_is_returned_without_a_warning():
    tz, warning = window.zone("Europe/Paris")
    assert tz == PARIS and warning is None


@pytest.mark.parametrize(
    "name", ["Mars/Olympus", "../etc/passwd", "", "Europe/Paris\x00"]
)
def test_an_unknown_zone_falls_back_to_utc_with_the_warning_word(name):
    tz, warning = window.zone(name)
    assert tz is timezone.utc and warning == window.ZONE_UNKNOWN


def test_a_host_without_a_zone_database_falls_back_to_utc_with_its_own_warning(
    monkeypatch, tmp_path
):
    class NoDatabase:
        def __init__(self, key):
            raise ZoneInfoNotFoundError(key)

        @classmethod
        def from_file(cls, fh, key=None):
            raise ValueError("no zone data")

    monkeypatch.setattr(window, "ZoneInfo", NoDatabase)
    assert window.zone("Europe/Paris") == (timezone.utc, window.NO_ZONE_DATABASE)
    monkeypatch.delenv("TZ", raising=False)
    assert window.zone(window.SYSTEM) == (timezone.utc, window.NO_ZONE_DATABASE)
    # the minimal host: no database, no TZ, no /etc/localtime; and an empty TZ there
    monkeypatch.setattr(window, "LOCALTIME", tmp_path / "absent")
    assert window.zone(window.SYSTEM) == (timezone.utc, window.NO_ZONE_DATABASE)
    monkeypatch.setenv("TZ", "")
    assert window.zone(window.SYSTEM) == (timezone.utc, window.NO_ZONE_DATABASE)
    # the arithmetic then runs in UTC
    tz, _ = window.zone("Europe/Paris")
    assert window.window_on(DAILY, tz, date(2026, 12, 7)) == window.Window(
        at(2026, 12, 7, 23), at(2026, 12, 8, 6), "2026-12-07"
    )


def _zone_file(key) -> bytes:
    """The compiled zone file of `key`, from the host's database or the tzdata package."""
    for base in zoneinfo.TZPATH:
        if (Path(base) / key).is_file():
            return (Path(base) / key).read_bytes()
    area, name = key.split("/")
    return (
        importlib.resources.files(f"tzdata.zoneinfo.{area}").joinpath(name).read_bytes()
    )


def _start(tz) -> float:
    return window.window_on(DAILY, tz, date(2026, 12, 7)).start


def test_the_system_zone_is_the_tz_variable_or_etc_localtime(monkeypatch, tmp_path):
    monkeypatch.setenv("TZ", "Asia/Tokyo")
    tz, warning = window.zone(window.SYSTEM)
    assert warning is None and _start(tz) == at(2026, 12, 7, 14)
    monkeypatch.setenv("TZ", ":Europe/Paris")
    tz, warning = window.zone(window.SYSTEM)
    assert warning is None and _start(tz) == at(2026, 12, 7, 22)
    monkeypatch.setenv("TZ", "Not/A_Zone")
    assert window.zone(window.SYSTEM) == (timezone.utc, window.ZONE_UNKNOWN)
    local = tmp_path / "localtime"  # a copy of New York's zone file
    local.write_bytes(_zone_file("America/New_York"))
    # TZ may name a zone file by its path
    for setting in (str(local), ":" + str(local)):
        monkeypatch.setenv("TZ", setting)
        tz, warning = window.zone(window.SYSTEM)
        assert warning is None and _start(tz) == at(2026, 12, 8, 4)
    # without TZ: /etc/localtime
    monkeypatch.delenv("TZ")
    monkeypatch.setattr(window, "LOCALTIME", local)
    tz, warning = window.zone(window.SYSTEM)
    assert warning is None and _start(tz) == at(2026, 12, 8, 4)
    local.write_bytes(b"not a zone file")
    assert window.zone(window.SYSTEM) == (timezone.utc, window.ZONE_UNKNOWN)


def test_a_host_that_names_no_zone_reads_as_utc_and_says_so(monkeypatch, tmp_path):
    """So the owner learns that 23:00 then means 23:00 UTC. An empty TZ is UTC, as the C library reads it, even
    where /etc/localtime names a zone; it is reported the same way."""
    monkeypatch.delenv("TZ", raising=False)
    monkeypatch.setattr(window, "LOCALTIME", tmp_path / "absent")
    assert window.zone(window.SYSTEM) == (timezone.utc, window.ZONE_NOT_SET)
    local = tmp_path / "localtime"
    local.write_bytes(_zone_file("America/New_York"))
    monkeypatch.setattr(window, "LOCALTIME", local)
    monkeypatch.setenv("TZ", "")
    assert window.zone(window.SYSTEM) == (timezone.utc, window.ZONE_NOT_SET)
    assert window.ZONE_NOT_SET in window.WARNINGS


def _zone_within(seconds):
    """window.zone(SYSTEM) run in a thread that must finish within `seconds` (a blocked read fails the test)."""
    out = []
    worker = threading.Thread(
        target=lambda: out.append(window.zone(window.SYSTEM)), daemon=True
    )
    worker.start()
    worker.join(seconds)
    assert out, "zone() blocked"
    return out[0]


def test_a_tz_or_localtime_that_is_not_a_regular_file_is_refused_without_reading_it(
    monkeypatch, tmp_path
):
    fifo = tmp_path / "fifo"
    os.mkfifo(fifo)
    for setting in (str(fifo), ":" + str(fifo), "/dev/null", str(tmp_path)):
        monkeypatch.setenv("TZ", setting)
        assert _zone_within(5) == (timezone.utc, window.ZONE_UNKNOWN), setting
    monkeypatch.delenv("TZ")
    monkeypatch.setattr(window, "LOCALTIME", fifo)
    assert _zone_within(5) == (timezone.utc, window.ZONE_UNKNOWN)


# ---- zones that skip a day, shift by two hours or by thirty minutes -------------------------------------------------

APIA, TROLL, LORD_HOWE = (
    ZoneInfo("Pacific/Apia"),
    ZoneInfo("Antarctica/Troll"),
    ZoneInfo("Australia/Lord_Howe"),
)


def test_a_skipped_day_splits_the_night_at_the_change_without_overlap():
    """Samoa skipped 2011-12-30: 2011-12-29 24:00 (UTC-10) became 2011-12-31 00:00 (UTC+14) at 10:00 UTC. The
    night of the 29th ends at the change (its 06:00 does not exist); the window of the day that never was starts
    there (its 23:00 does not exist) and ends at 06:00 on the 31st."""
    found = window.windows(DAILY, APIA, at(2011, 12, 29), at(2012, 1, 1))
    assert found == [
        window.Window(at(2011, 12, 29, 9), at(2011, 12, 29, 16), "2011-12-28"),
        window.Window(at(2011, 12, 30, 9), at(2011, 12, 30, 10), "2011-12-29"),
        window.Window(at(2011, 12, 30, 10), at(2011, 12, 30, 16), "2011-12-30"),
        window.Window(at(2011, 12, 31, 9), at(2011, 12, 31, 16), "2011-12-31"),
    ]
    assert all(a.end <= b.start for a, b in zip(found, found[1:]))


def test_a_two_hour_shift():
    """Troll: +00 in winter, +02 in summer; the clocks move at 01:00 UTC (2026-03-29 forward, 2026-10-25 back)."""
    assert window.window_on(DAILY, TROLL, date(2026, 3, 28)) == window.Window(
        at(2026, 3, 28, 23), at(2026, 3, 29, 4), "2026-03-28"
    )  # 5 hours
    assert window.window_on(DAILY, TROLL, date(2026, 10, 24)) == window.Window(
        at(2026, 10, 24, 21), at(2026, 10, 25, 6), "2026-10-24"
    )  # 9 hours
    # 02:00 on 2026-03-29 lies in the two skipped hours (01:00 to 03:00 local)
    assert window.window_on(only("sun", hm(2), hm(6)), TROLL, date(2026, 3, 29)) == (
        window.Window(at(2026, 3, 29, 1), at(2026, 3, 29, 4), "2026-03-29")
    )


def test_a_thirty_minute_shift():
    """Lord Howe: +10:30 in winter, +11 in summer; back on 2026-04-05 02:00, forward on 2026-10-04 02:00."""
    assert window.window_on(DAILY, LORD_HOWE, date(2026, 4, 4)) == window.Window(
        at(2026, 4, 4, 12), at(2026, 4, 4, 19, 30), "2026-04-04"
    )  # 7.5 hours
    assert window.window_on(DAILY, LORD_HOWE, date(2026, 10, 3)) == window.Window(
        at(2026, 10, 3, 12, 30), at(2026, 10, 3, 19), "2026-10-03"
    )  # 6.5 hours
    # 02:15 on 2026-10-04 does not exist: the change, 02:00 at +10:30
    assert window.window_on(
        only("sun", hm(2, 15), hm(6)), LORD_HOWE, date(2026, 10, 4)
    ) == window.Window(at(2026, 10, 3, 15, 30), at(2026, 10, 3, 19), "2026-10-04")
    # 01:45 on 2026-04-05 happens twice: the first, at +11
    assert window.window_on(
        only("sun", hm(1, 45), hm(6)), LORD_HOWE, date(2026, 4, 5)
    ) == window.Window(at(2026, 4, 4, 14, 45), at(2026, 4, 4, 19, 30), "2026-04-05")


# ---- the clock stepped back ------------------------------------------------------------------------------------------


def test_the_next_window_is_found_when_the_last_end_is_far_after_now():
    """After the clock stepped back (a dead clock battery) `not_before`, from a recorded window, lies weeks ahead:
    the next window is the first after it, never None."""
    now = 1.8e9  # 2027-01-15 08:00 UTC
    assert window.next_window(
        DAILY, timezone.utc, now, not_before=now + 30 * 86400
    ) == window.Window(at(2027, 2, 14, 23), at(2027, 2, 15, 6), "2027-02-14")
    # a `not_before` inside a window: that window, from it
    inside = at(2027, 2, 15, 2)
    assert window.next_window(DAILY, timezone.utc, now, not_before=inside) == (
        window.Window(inside, at(2027, 2, 15, 6), "2027-02-14")
    )


# ---- a year of days in several zones --------------------------------------------------------------------------------

SWEEP_ZONES = [
    "America/New_York",
    "Europe/Paris",
    "Asia/Tokyo",
    "Australia/Sydney",
    "Australia/Lord_Howe",
    "Antarctica/Troll",
    "UTC",
]
SWEEP_SCHEDULES = {
    "default": DAILY,
    "weekly": window.Schedule(
        (
            window.Span(hm(23), hm(6)),
            window.Span(hm(22, 30), hm(5, 45)),
            None,
            window.Span(hm(1), hm(4)),
            window.Span(hm(23, 59), hm(0, 1)),
            window.Span(hm(20), hm(1, 30)),
            # inside the skipped hour on the day the clocks go forward
            window.Span(hm(2, 30), hm(9)),
        )
    ),
}


def _expected(tz, day, minute) -> float:
    """The instant of a local wall time, from zoneinfo alone (not the module): the wall time read at its first
    offset when it exists; else the first whole minute whose local reading is at or after it (the change: the
    clocks of these zones change on whole minutes)."""
    wall = datetime.combine(day, datetime.min.time()) + timedelta(minutes=minute)
    first = wall.replace(tzinfo=tz)
    if first.astimezone(UTC).astimezone(tz).replace(tzinfo=None) == wall:
        return first.timestamp()
    instant = int(wall.replace(tzinfo=tz, fold=1).timestamp())  # before the change
    while datetime.fromtimestamp(instant, tz).replace(tzinfo=None) < wall:
        instant += 60
    return float(instant)


def _exists(tz, day, minute) -> bool:
    wall = datetime.combine(day, datetime.min.time()) + timedelta(minutes=minute)
    return (
        wall.replace(tzinfo=tz).astimezone(UTC).astimezone(tz).replace(tzinfo=None)
        == wall
    )


def _shift(tz, day, span) -> float:
    """The offset at the end's wall time less the offset at the start's, from zoneinfo alone."""
    end_day = day + timedelta(days=1) if span.crosses_midnight else day
    start = datetime.combine(day, datetime.min.time()) + timedelta(minutes=span.start)
    end = datetime.combine(end_day, datetime.min.time()) + timedelta(minutes=span.end)
    return (
        end.replace(tzinfo=tz).utcoffset() - start.replace(tzinfo=tz).utcoffset()
    ).total_seconds()


@pytest.mark.parametrize("name", SWEEP_ZONES)
@pytest.mark.parametrize("which", sorted(SWEEP_SCHEDULES))
def test_a_year_of_windows_is_ordered_never_overlaps_and_lasts_the_schedule_up_to_the_clock_shift(
    name, which
):
    tz, sched = ZoneInfo(name), SWEEP_SCHEDULES[which]
    since, until = at(2026, 1, 1), at(2027, 1, 1)
    found = window.windows(sched, tz, since, until)
    assert len(found) >= 300
    # ordered, never overlapping
    assert all(a.end <= b.start for a, b in zip(found, found[1:]))
    assert all(w.start < w.end for w in found)
    moved = 0
    for w in found:
        day = date.fromisoformat(w.day)
        span = sched.days[day.weekday()]
        end_day = day + timedelta(days=1) if span.crosses_midnight else day
        start, end = _expected(tz, day, span.start), _expected(tz, end_day, span.end)
        assert (w.start, w.end) == (start, end)
        shift = _shift(tz, day, span)
        assert shift in (0, 1800, -1800, 3600, -3600, 7200, -7200)
        if _exists(tz, day, span.start) and _exists(tz, end_day, span.end):
            assert w.seconds == span.minutes * 60 - shift
        else:  # an end point in the skipped hours moved to the change
            moved += 1
        # each window is the one open at its start and the next one at its start
        assert window.open_at(sched, tz, w.start) == w
        assert window.next_window(sched, tz, w.start) == w
    # Sunday's 02:30 start falls in the skipped hour once a year; in Troll's two skipped hours (01:00 to 03:00)
    # Saturday's 01:30 end does too
    gaps = {
        "America/New_York": 1,
        "Europe/Paris": 1,
        "Australia/Sydney": 1,
        "Antarctica/Troll": 2,
    }
    assert moved == (gaps.get(name, 0) if which == "weekly" else 0)
    # every scheduled day wholly inside the year is there (none of these windows lies wholly in a skipped hour)
    days = {w.day for w in found}
    first, last = (
        datetime.fromtimestamp(since, tz).date(),
        datetime.fromtimestamp(until, tz).date(),
    )
    inside = [first + timedelta(days=n) for n in range(1, (last - first).days)]
    assert {
        d.isoformat() for d in inside if sched.days[d.weekday()] is not None
    } <= days


@pytest.mark.parametrize(
    "name,shift",
    [
        ("America/New_York", 3600),
        ("Europe/Paris", 3600),
        ("Australia/Lord_Howe", 1800),
        ("Antarctica/Troll", 7200),
    ],
)
def test_the_clock_shifts_of_a_year_appear_exactly_twice_in_zones_that_change_their_clocks(
    name, shift
):
    found = window.windows(DAILY, ZoneInfo(name), at(2026, 1, 1), at(2027, 1, 1))
    lengths = sorted({w.seconds for w in found})
    assert lengths == [7 * 3600 - shift, 7 * 3600, 7 * 3600 + shift]
    assert sum(w.seconds != 7 * 3600 for w in found) == 2
