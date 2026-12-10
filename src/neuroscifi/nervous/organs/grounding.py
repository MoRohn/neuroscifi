"""Grounding by agreement of two sources before an input-level action (the mixture-of-grounding idea of Agent-S,
tech-research section 1: an action described in words is grounded by more than one grounder; here the structure
percept and the vision level's located point must agree before a pointer acts). Pure: it reads percepts and
operations and acts on nothing.

Why: on a poor-accessibility screen (unnamed icon buttons, controls drawn on a canvas) the structure level cannot tell
which control an intention means (`ground` refuses: several unnamed candidates), and the vision level gives only a
point, a model's reading whose confidence is not calibrated (vision.CONFIDENCE). Neither alone is enough to press a
lasting button. A point that falls inside exactly one interactive element of the structure percept names that element
in both sources; a point that falls on nothing, or on two unrelated elements, is not acted on.

- `agree(structure_candidate, vision_point, tolerance=TOLERANCE)`: whether the point lies inside the candidate's box
  grown by `tolerance` pixels on every side. A candidate is an Entity with a box, or a box (x, y, w, h); a point is
  (x, y), a `vision.Location`, or a dict with `x` and `y`. A candidate without a box never agrees.
- `candidates(p, point, how=None, level="input", tolerance=TOLERANCE)`: the entities of `p` that agree with the
  point and can take `how` at `level` (an affordance naming the level; `how` checked through the affordance's verbs),
  never one the injection scan flagged.
- `resolve(p, point, ...)`: the one candidate, or None (refuse, don't guess). Nested candidates (a button inside a
  toolbar that is itself clickable) resolve to the innermost when every other candidate is one of its ancestors;
  overlapping unrelated candidates resolve to nothing.
- `confirm(op, p, tolerance=TOLERANCE)` -> (operation or None, AGREEMENT word): for an `input` operation at a located
  point (`args.x`, `args.y`, as `vision.input_operation` makes it), the operation with its `target` set to the one
  agreeing entity and `args["agreement"]` the word:
  - `agreed`: exactly one interactive element contains the point; if the operation already names a target, it must
    be that element;
  - `vision_only`: the point lies on a drawing surface (SURFACE_ROLES: a canvas, an image map, the vision level's own
    screen entity) and on no other interactive element: the structure cannot confirm which control the point means;
  - `disagreed` (operation None): no element, several unrelated ones, or another element than the one named.
  The caller decides what `vision_only` may do; the proposal for the loop lane is in docs/nervous/ASSIMILATION.md.
"""

from __future__ import annotations

from dataclasses import replace

from .. import percept
from ..vocab import VERB_HOWS

TOLERANCE = 4
AGREEMENT = ("agreed", "vision_only", "disagreed")
SURFACE_ROLES = ("canvas", "img", "image", "graphics-document", "svg", "vision.screen", "document", "application",
                 "frame", "window", "drawing_area")


def _point(value) -> tuple[int, int] | None:
    if isinstance(value, dict):
        x, y = value.get("x"), value.get("y")
    elif isinstance(value, (tuple, list)) and len(value) == 2:
        x, y = value
    else:
        x, y = getattr(value, "x", None), getattr(value, "y", None)
    if isinstance(x, bool) or isinstance(y, bool) or not isinstance(x, (int, float)) \
            or not isinstance(y, (int, float)):
        return None
    return int(x), int(y)


def _box(candidate):
    box = getattr(candidate, "box", candidate)
    if isinstance(box, (tuple, list)) and len(box) == 4 and all(isinstance(v, int) and not isinstance(v, bool)
                                                                for v in box):
        return tuple(box)
    return None


def agree(structure_candidate, vision_point, tolerance: int = TOLERANCE) -> bool:
    """Whether the vision point lies inside the structure candidate's box grown by `tolerance` pixels."""
    box, point = _box(structure_candidate), _point(vision_point)
    if box is None or point is None or not isinstance(tolerance, int) or tolerance < 0:
        return False
    x, y, w, h = box
    if w <= 0 or h <= 0:
        return False
    px, py = point
    return x - tolerance <= px < x + w + tolerance and y - tolerance <= py < y + h + tolerance


def _able(p, how: str | None, level: str) -> dict:
    """handle -> True for the entities able to take `how` at `level` by their affordance."""
    out = {}
    for a in p.affordances:
        if level not in a.levels:
            continue
        if how is not None and not any(how in VERB_HOWS.get(v, ()) for v in a.verbs):
            continue
        out[a.h] = True
    return out


def candidates(p: percept.Percept, point, how: str | None = None, level: str = "input",
               tolerance: int = TOLERANCE) -> list:
    flagged = set(p.flags.get("injection") or ())
    able = _able(p, how, level)
    return [e for e in p.entities if e.h in able and e.h not in flagged and agree(e, point, tolerance)]


def _ancestors(p: percept.Percept, h: str) -> set:
    parents = {e.h: e.parent for e in p.entities}
    seen: set = set()
    while parents.get(h) is not None and parents[h] not in seen:
        h = parents[h]
        seen.add(h)
    return seen


def _innermost(p: percept.Percept, found: list):
    if len(found) == 1:
        return found[0]
    for e in found:
        if all(other.h == e.h or other.h in _ancestors(p, e.h) for other in found):
            return e
    return None


def resolve(p: percept.Percept, point, how: str | None = None, level: str = "input", tolerance: int = TOLERANCE):
    """The one entity the point names in the structure percept, or None (see the module docstring)."""
    found = candidates(p, point, how, level, tolerance)
    return _innermost(p, found) if found else None


def confirm(op, p: percept.Percept, tolerance: int = TOLERANCE, *, not_before: float | None = None):
    """(operation or None, AGREEMENT word) for an input operation at a located point (module docstring).
    `not_before` (lane S2b, review 2 note N1): the instant of the screenshot the point was found on; a structure
    percept taken before it may show boxes the screen no longer has, so it is `disagreed`. None: not compared (the
    loop passes none today: a located operation carries no capture time, and the structure is not looked at again
    after the screenshot)."""
    point = _point(op.args) if op is not None and op.level == "input" else None
    if point is None or (not_before is not None and p.at < not_before):
        return None, "disagreed"
    found = candidates(p, point, op.how, "input", tolerance)
    controls = [e for e in found if e.role not in SURFACE_ROLES]
    chosen = _innermost(p, controls) if controls else None
    if chosen is None:
        if controls or not found:
            return None, "disagreed"
        surface = _innermost(p, found)
        if surface is None or (op.target is not None and op.target != surface.h):
            return None, "disagreed"
        return replace(op, target=surface.h, args=dict(op.args, agreement="vision_only")), "vision_only"
    if op.target is not None and op.target != chosen.h:
        return None, "disagreed"
    args = dict(op.args, agreement="agreed", handle=chosen.h, role=chosen.role)
    if chosen.name:
        args["name"] = chosen.name[:200]
    return replace(op, target=chosen.h, args=args), "agreed"


__all__ = ["AGREEMENT", "SURFACE_ROLES", "TOLERANCE", "agree", "candidates", "confirm", "resolve"]
