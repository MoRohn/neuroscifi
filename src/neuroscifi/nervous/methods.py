"""The rules of the learning process that belong to the procedural record (CONTINUAL, spec 11.1; growth's vocab.SLOTS, the
baseline first): which component and which cover is tried first (`cover`), and which lesson a sandbox trial starts from and
which forms the new names take (`variants`).

A rule is a pure function of one fact sheet, some figures of ONE thing, and answers how early that thing comes: the higher
the earlier, equal ones in the order they had. It sees no other thing, no table, no limit and no word of a request; the
functions below it sort by its answer, so whatever it answers nothing is added or dropped but a form of name (`forms`, 0:
not taken), of which each is one a sound skill takes. How many trials there are, the floor and the gate are not here."""
from __future__ import annotations

from typing import NamedTuple


class Part(NamedTuple):
    """A skill in use that may be a component."""
    lower: float                        # how sure its record is
    uses: int                           # how often it was used


class Cover(NamedTuple):
    """One way to do the whole of a goal."""
    parts: int                          # how many components


class Base(NamedTuple):
    """A lesson a trial may start from."""
    corrected: bool                     # the request of its class just before it had failed


class Form(NamedTuple):
    """A form a new name may take."""
    hinted: bool                        # something found outside named it


def surest(part: Part):
    return part.lower


def most_used(part: Part):
    return part.uses, part.lower


def fewest(cover: Cover):
    return -cover.parts


def after_failure(base: Base):
    return base.corrected


def hinted(form: Form):
    return form.hinted


def every(form: Form):
    return 1 + form.hinted


# rule -> (which component first, which cover first), and (which lesson first, which form first); None: as they come
COVER = {"goal_order": (surest, None), "fewest_components": (surest, fewest), "most_used": (most_used, None)}
VARIANTS = {"seeded": (None, hinted), "edge_first": (None, every), "failed_first": (after_failure, hinted)}


def cover(rows: list[dict], rule: str = "goal_order") -> list[dict]:
    """The components, those to try first for each check of the goal first; of equal ones the older."""
    rows = sorted(rows, key=lambda r: (r["created_at"], r["id"]))
    return sorted(rows, reverse=True, key=lambda r: COVER[rule][0](
        Part(r["lower"] or 0.0, r.get("live_passed", 0) + r.get("live_failed", 0))))


def covers(found, rule: str = "goal_order"):
    """The covers `found` (an iterator of lists of components), the one to build first first."""
    first = COVER[rule][1]
    return found if first is None else sorted(found, key=lambda parts: first(Cover(len(parts))), reverse=True)


def bases(places, corrected, rule: str = "seeded") -> list:
    """The starting places, the one of the first trial first. `corrected`: Base.corrected of each."""
    first = VARIANTS[rule][0]
    if first is None:
        return list(places)
    return [place for place, _ in sorted(zip(places, corrected), key=lambda p: first(Base(bool(p[1]))), reverse=True)]


def forms(offered, hints, rule: str = "seeded") -> list:
    """Of the forms `offered`, those the first renamed variants take, one each, in this order."""
    said = [(form, VARIANTS[rule][1](Form(form in hints))) for form in offered]
    return [form for form, early in sorted(said, key=lambda s: s[1], reverse=True) if early]
