"""The rules of the learning process that belong to the procedural record, as pure functions: which component is tried first
(`cover`) and which base and form of name a sandbox trial takes (`variants`). Each is one place of growth's
vocab.SLOTS; only the baseline of each is here. A rule changes an order, never a count, a floor or a gate."""
from __future__ import annotations


def goal_order(rows: list[dict]) -> list[dict]:
    """The goal's checks in their own order, each by the component with the surest record first, the older on a tie."""
    return sorted(rows, key=lambda r: (-(r["lower"] or 0.0), r["created_at"], r["id"]))


def seeded(v: int, bases: int, flavours=()) -> tuple[int, str]:
    """(which base, which form of name) of variant `v`: the bases in turn, and the forms for the first renamed ones."""
    renamed = v - bases
    return v % bases, flavours[renamed] if 0 <= renamed < len(flavours) else ""


COVER = {"goal_order": goal_order}
VARIANTS = {"seeded": seeded}


def cover(rows: list[dict], rule: str = "goal_order") -> list[dict]:
    return COVER[rule](rows)


def variants(v: int, bases: int, flavours=(), rule: str = "seeded") -> tuple[int, str]:
    return VARIANTS[rule](v, bases, flavours)
