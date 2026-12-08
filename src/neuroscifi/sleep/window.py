"""Sleep windows: pure arithmetic over the owner's schedule.

An instant is a float of POSIX seconds, the `now` every scheduler function is given (webcortex.scheduler.tick). A
window is half-open: it is open from its start, included, to its end, excluded, so a window that ends at 06:00 is
no longer open at 06:00 and the next one may start at that instant.

The schedule gives each weekday its own window in local wall-clock time, or none ("no sleep that day"); the default
is 23:00 to 06:00 every day. A window whose end is earlier than its start ends on the next day, and it belongs to
the weekday on which it starts. Local times are read in a zone with zoneinfo:
- a local time that does not exist (the hour skipped when the clocks go forward) moves to the next valid instant,
  the moment the clocks changed;
- a local time that happens twice (the hour repeated when the clocks go back) is taken at its first occurrence.
So a window that spans a change of the clocks lasts its scheduled length less or more exactly the shift, and a
window whose start and end both fall inside the skipped hour lasts nothing and is left out.

Nothing here reads the clock, the database or writes a log. zone() is the one function that looks at the host: it
loads the zone database and, for the zone "system", reads the TZ variable or /etc/localtime. An unknown zone, a host
that names no zone, or a host without a zone database never raises: zone() returns UTC with a fixed warning word
(WARNINGS) for the caller to report, so the owner learns that 23:00 then means 23:00 UTC.

The functions keep nothing between calls. When the owner changes the zone or the schedule, windows computed before
and after the change can overlap or lie before one already used. The caller therefore passes `not_before`, the end
of the last window it recorded (a cycle's window is fixed when the cycle opens): a window that ends at or before it
is dropped, and one that starts before it starts at it. For missed windows the caller passes that end as `since`.
With that, windows never overlap and never go backwards whatever changed between two calls.
"""

from __future__ import annotations

import os
import stat
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone, tzinfo
from pathlib import Path
from zoneinfo import ZoneInfo

DAYS = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")  # in datetime.weekday() order
SYSTEM = "system"  # the zone name that means the host's own zone
ZONE_UNKNOWN = "zone_unknown"  # the zone is not in the database, or the host's zone cannot be read: UTC is used
NO_ZONE_DATABASE = (
    "no_zone_database"  # the host has no zone database at all: UTC is used
)
ZONE_NOT_SET = "zone_not_set"  # "system", and the host names no zone (TZ empty or unset, no /etc/localtime): UTC
WARNINGS = (ZONE_UNKNOWN, NO_ZONE_DATABASE, ZONE_NOT_SET)
MISSED_LIMIT = 7  # at most this many missed windows are returned: the last ones
LOCALTIME = Path("/etc/localtime")
DAY_MINUTES = 1440
_UTC = timezone.utc


@dataclass(frozen=True)
class Span:
    """One weekday's window in local wall-clock minutes after midnight (0 to 1439). An end earlier than the start
    is on the next day (23:00 to 06:00 is Span(1380, 360)). Start and end differ. ValueError with a fixed word
    ("bad_time", "empty_window") otherwise."""

    start: int
    end: int

    def __post_init__(self):
        for value in (self.start, self.end):
            if (
                isinstance(value, bool)
                or not isinstance(value, int)
                or not 0 <= value < DAY_MINUTES
            ):
                raise ValueError("bad_time")
        if self.start == self.end:
            raise ValueError("empty_window")

    @property
    def crosses_midnight(self) -> bool:
        return self.end < self.start

    @property
    def minutes(self) -> int:
        """The scheduled length in wall-clock minutes (before any change of the clocks)."""
        return (self.end - self.start) % DAY_MINUTES


@dataclass(frozen=True)
class Schedule:
    """Seven entries, Monday first: each a Span or None (no sleep that day). A window that crosses midnight must
    end no later than the next day's window starts (they may touch: windows are half-open). ValueError with a fixed
    word ("bad_schedule", "schedule_overlap") otherwise."""

    days: tuple

    def __post_init__(self):
        if (
            not isinstance(self.days, tuple)
            or len(self.days) != 7
            or not all(day is None or isinstance(day, Span) for day in self.days)
        ):
            raise ValueError("bad_schedule")
        for weekday, span in enumerate(self.days):
            following = self.days[(weekday + 1) % 7]
            if (
                span is not None
                and following is not None
                and span.crosses_midnight
                and span.end > following.start
            ):
                raise ValueError("schedule_overlap")

    @classmethod
    def daily(cls, start: int, end: int) -> Schedule:
        """The same window every day."""
        return cls((Span(start, end),) * 7)

    @property
    def empty(self) -> bool:
        """No window on any day."""
        return all(day is None for day in self.days)


DEFAULT_SCHEDULE = Schedule.daily(23 * 60, 6 * 60)


@dataclass(frozen=True)
class Window:
    """One window: open from `start` (included) to `end` (excluded), POSIX seconds; `day` is the local date
    (YYYY-MM-DD) it belongs to: the day of its scheduled start, or of `now` for a manual window."""

    start: float
    end: float
    day: str

    def contains(self, now: float) -> bool:
        return self.start <= now < self.end

    @property
    def seconds(self) -> float:
        return self.end - self.start


# ---- zones ---------------------------------------------------------------------------------------------------------


def zone(name: str) -> tuple[tzinfo, str | None]:
    """(the zone, None) for a zone name or SYSTEM; (UTC, a warning word) when it cannot be used: NO_ZONE_DATABASE
    when the host has no zone database at all; otherwise ZONE_NOT_SET for SYSTEM on a host that names no zone, and
    ZONE_UNKNOWN for a name the database does not hold or a host zone that cannot be read. Never raises."""
    try:
        return (_system() if name == SYSTEM else ZoneInfo(name)), None
    except _NotSet:
        return _UTC, _why(ZONE_NOT_SET)
    except Exception:
        return _UTC, _why(ZONE_UNKNOWN)


class _NotSet(Exception):
    """The host names no zone."""


def _system() -> tzinfo:
    """The host's zone: the TZ variable when set (a name, or a zone file's path, with or without a leading ':'),
    else /etc/localtime. An empty TZ means UTC, as the C library reads it; that, and a host with neither, raise
    _NotSet (UTC, reported). A value that cannot be loaded raises (reported as unknown)."""
    if "TZ" in os.environ:
        setting = os.environ["TZ"]
        if not setting:
            raise _NotSet()
        key = setting[1:] if setting.startswith(":") else setting
        return _from_file(key) if key.startswith("/") else ZoneInfo(key)
    if not LOCALTIME.exists():
        raise _NotSet()
    return _from_file(LOCALTIME)


def _from_file(path) -> tzinfo:
    """A zone from a file. Anything that is not a regular file is refused before it is read (opened without
    blocking, so a FIFO cannot hold the caller)."""
    fd = os.open(path, os.O_RDONLY | os.O_NONBLOCK)
    try:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError("not a regular file")
        with os.fdopen(fd, "rb") as fh:
            fd = None
            return ZoneInfo.from_file(fh, key=SYSTEM)
    finally:
        if fd is not None:
            os.close(fd)


def _why(otherwise: str) -> str:
    try:
        ZoneInfo("UTC")
    except Exception:
        return NO_ZONE_DATABASE
    return otherwise


# ---- local time to instants -----------------------------------------------------------------------------------------


def _offset(tz: tzinfo, instant: int) -> timedelta:
    return datetime.fromtimestamp(instant, tz).utcoffset()


def _instant(day: date, minute: int, tz: tzinfo) -> float:
    """The instant of a local wall-clock time: its first occurrence when it happens twice; the moment the clocks
    changed when it does not exist."""
    wall = datetime.combine(day, time(minute // 60, minute % 60))
    first = wall.replace(tzinfo=tz)  # fold 0: the first occurrence of a repeated time
    if first.astimezone(_UTC).astimezone(tz).replace(tzinfo=None) == wall:
        return first.timestamp()
    # The time does not exist. Read with the offsets before and after the change it gives two instants on either
    # side of the change; the change is the first second carrying the later offset (zone data is in whole seconds).
    low, high = sorted(
        (int(first.timestamp()), int(wall.replace(tzinfo=tz, fold=1).timestamp()))
    )
    after = _offset(tz, high)
    while high - low > 1:
        middle = (low + high) // 2
        if _offset(tz, middle) == after:
            high = middle
        else:
            low = middle
    return float(high)


def _local_day(instant: float, tz: tzinfo) -> date:
    return datetime.fromtimestamp(instant, tz).date()


def window_on(schedule: Schedule, tz: tzinfo, day: date) -> Window | None:
    """The scheduled window that starts on local date `day`; None on a day without sleep, or when the window lasts
    nothing (its start and end both inside the skipped hour)."""
    span = schedule.days[day.weekday()]
    if span is None:
        return None
    start = _instant(day, span.start, tz)
    end = _instant(
        day + timedelta(days=1) if span.crosses_midnight else day, span.end, tz
    )
    if end <= start:
        return None
    return Window(start, end, day.isoformat())


def _clipped(found: Window | None, not_before: float | None) -> Window | None:
    if found is None or not_before is None or found.start >= not_before:
        return found
    if found.end <= not_before:
        return None
    return Window(float(not_before), found.end, found.day)


# ---- the questions a caller asks --------------------------------------------------------------------------------------


def windows(
    schedule: Schedule,
    tz: tzinfo,
    since: float,
    until: float,
    *,
    not_before: float | None = None,
) -> list[Window]:
    """Every window that is open at some instant from `since` (included) to `until` (excluded), in order."""
    first, last = (
        _local_day(since, tz) - timedelta(days=2),
        _local_day(until, tz) + timedelta(days=1),
    )
    out = []
    for n in range((last - first).days + 1):
        found = _clipped(window_on(schedule, tz, first + timedelta(days=n)), not_before)
        if found is not None and found.end > since and found.start < until:
            out.append(found)
    return out


def open_at(
    schedule: Schedule, tz: tzinfo, now: float, *, not_before: float | None = None
) -> Window | None:
    """The window open at `now` (start <= now < end), or None."""
    for found in windows(schedule, tz, now, now + 1, not_before=not_before):
        if found.contains(now):
            return found
    return None


def next_window(
    schedule: Schedule, tz: tzinfo, now: float, *, not_before: float | None = None
) -> Window | None:
    """The first window that starts at or after `now` (a window starting exactly at `now` is that window) and ends
    after `not_before`; None only when the schedule has no window."""
    if schedule.empty:
        return None
    # from the later of `now` and `not_before`: after the clock stepped back, `not_before` may be far ahead
    first = _local_day(
        max(now, now if not_before is None else not_before), tz
    ) - timedelta(days=2)
    # two weeks and margins: every weekday's window comes round at least twice
    for n in range(17):
        found = _clipped(window_on(schedule, tz, first + timedelta(days=n)), not_before)
        if found is not None and found.start >= now:
            return found
    return None


def missed(
    schedule: Schedule,
    tz: tzinfo,
    since: float,
    now: float,
    *,
    limit: int = MISSED_LIMIT,
) -> list[Window]:
    """The windows that passed entirely from `since` to `now` (since <= start, end <= now), the last `limit` of
    them, in order. The caller passes as `since` the later of the moment sleep was turned on and the end of the
    last window it recorded. Only the last (limit + 2) weeks are looked at: every weekday with a window has one in
    each week, so the last `limit` windows lie in them."""
    if limit <= 0 or schedule.empty or now <= since:
        return []
    start = max(since, now - (limit + 2) * 7 * 86400.0)
    found = [
        w
        for w in windows(schedule, tz, start, now)
        if w.start >= since and w.end <= now
    ]
    return found[-limit:]


def manual(now: float, minutes: int, tz: tzinfo) -> Window:
    """The owner's "sleep now": from `now` to `now` plus the duration cap; it belongs to the local date of `now`.
    ValueError("bad_duration") for a cap that is not a positive whole number of minutes."""
    if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
        raise ValueError("bad_duration")
    return Window(
        float(now), float(now) + minutes * 60.0, _local_day(now, tz).isoformat()
    )
