"""Questions about the time and the date, answered by code from the machine's clock: a model has no clock, and the time it
says is a guess (UAT DAY1-R04). Only a message that is plainly such a question; anything more goes to talk as before.
A place is found among the time zone names the machine knows (Tokyo, New York, London); any other place is said to be
unknown, with the time here."""
from __future__ import annotations

from datetime import datetime
from functools import lru_cache
import re

_LEAD = r"^\W*(?:(?:hey|hi|ok|okay|so|and|neuro|please|sorry)\W+)*(?:(?:can|could) you (?:please )?tell me |do you know |tell me )?"
_WHEN = r"(?: (?:now|right now|at the moment|today|currently|here|there|please|exactly))*"
_TAIL = _WHEN + r"(?: (?:in|for) (?P<place>[^\W\d][\w.'-]*(?: [^\W\d][\w.'-]*){0,2}?))?" + _WHEN + r"\W*$"
_TIME = re.compile(_LEAD + r"(?:what(?:'s| is) the (?:time|current time|time now)|what time (?:is it|it is)|the time)" + _TAIL, re.IGNORECASE)
_DATE = re.compile(_LEAD + r"(?:what(?:'s| is) (?:the date|today'?s date|the day|today)|what (?:date|day|day of the week|month|year) "
                   r"(?:is it|it is|is today|is it today)|which day is (?:it|today))" + _TAIL, re.IGNORECASE)

_UNKNOWN = "I don't know the time zone of {place}."


@lru_cache(maxsize=1)
def _zones() -> dict:
    """{"tokyo": "Asia/Tokyo", "new york": "America/New_York", ...}: the last part of each zone name the machine knows."""
    try:
        from zoneinfo import available_timezones
        names = available_timezones()
    except Exception:  # noqa: BLE001 - no time zone data: only the time here can be told
        return {}
    out = {}
    for name in sorted(names):
        if "/" in name and not name.startswith(("Etc/", "SystemV/", "posix/", "right/")):
            out.setdefault(name.rsplit("/", 1)[1].replace("_", " ").lower(), name)
    return out


def _here(now) -> datetime:
    return datetime.fromtimestamp(now).astimezone()


def answer(text: str, now: float) -> str | None:
    """The answer to a question about the time or the date, or None when `text` is not plainly one."""
    said = " ".join((text or "").split())
    if len(said) > 120:
        return None
    asked = _TIME.match(said) or _DATE.match(said)
    if asked is None:
        return None
    place = (asked.group("place") or "").strip(" .'-")
    here = _here(now)
    date = f"{here:%A} {here.day} {here:%B %Y}"
    if asked.re is _DATE:
        if place:
            return f"{_there(place, now) or _UNKNOWN.format(place=place)} On your machine's clock it is {date}."
        return f"On your machine's clock it is {date}."
    mine = f"{here:%H:%M} on {date} ({here.tzname()})"
    if not place or place.lower() in ("here", "there"):
        return f"On your machine's clock it is {mine}."
    there = _there(place, now)
    if there is None:
        return f"{_UNKNOWN.format(place=place)} On your machine's clock it is {mine}."
    return f"{there} On your machine's clock it is {mine}."


def _there(place, now) -> str | None:
    zone = _zones().get(" ".join(place.lower().split()))
    if zone is None:
        return None
    from zoneinfo import ZoneInfo
    at = datetime.fromtimestamp(now, ZoneInfo(zone))
    return f"In {place[:1].upper() + place[1:]} it is {at:%H:%M} on {at:%A} {at.day} {at:%B} ({at.tzname()}), by your machine's clock."


__all__ = ["answer"]
