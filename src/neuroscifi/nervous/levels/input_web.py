"""Pointer and keys by coordinates inside the Playwright session (NERVOUS SPEC section 9.6, row `input_web`).

The fallback level in a `web` environment when a control has no usable structure (a button drawn on a canvas, a
widget whose element takes no `click`): `pointer_click`, `pointer_move`, `key_press`, `type_text` and `scroll`
through `page.mouse` / `page.keyboard` of the SAME session `structure_web` holds for (grant, task), so every rule of
that session applies unchanged (the route guard, the pinned resolver rules, popups, downloads, dialogs, file choosers,
the watchdog). Availability is `structure_web`'s.

- `perceive` is `structure_web`'s percept: affordances name `input` for every rendered control with a box (and only
  `input` for a canvas).
- `ground`: `activate` -> `pointer_click` at the entity's box centre, `enter_text` -> `type_text` (a click at the
  entity's centre focuses it, then the keyboard types the value), `press_key` -> `key_press` (a click on the entity
  first when one is named). Values follow AMENDMENTS A4 exactly as in `structure_web` (a secret is resolved only
  inside `perform`). None when not exactly one entity able to take `how` at the input level matches.
- `perform` re-reads the element the handle names, scrolls it into view and takes its fresh box, so the coordinates
  are the page's current ones. An operation built by the caller with integer `args.x`/`args.y` (a later vision
  level's location) acts at those viewport coordinates instead; `scroll` reads `args.dx`/`args.dy`.
"""

from __future__ import annotations

from .. import predicates
from . import Operation
from . import structure_web as _web

KINDS = {"activate": "pointer_click", "enter_text": "type_text", "press_key": "key_press"}


class WebInput(_web.StructureWeb):
    """The `input` level in a `web` environment."""
    level = "input"
    environments = ("web",)

    def ground(self, intention, how, target, value, p) -> Operation | None:
        if p.env_kind != "web" or how not in KINDS:
            return None
        entity, ok = _web.pick(intention, how, target, p, level=self.level)
        if not ok or entity is None:
            return None
        source = _web.value_source(value, intention, p)
        if source is None:
            return None
        kind_of_value, ref, literal = source
        kind = KINDS[how]
        allowed = {"pointer_click": ("none",), "type_text": ("param", "secret", "entity", "text"),
                   "key_press": ("key",)}[kind]
        if kind_of_value not in allowed:
            return None
        control = (p.facts.get("controls") or {}).get(entity.h) or {}
        args = {"page": _web._redact_url(p.facts.get("url") or ""), "handle": entity.h, "role": entity.role,
                "name": (entity.name or "")[:_web.MAX_NAME], "control": control}
        if kind_of_value in ("param", "entity"):
            args["value"] = literal
        if kind_of_value == "key":
            args["key"] = ref
        targets = list(_web._page_target(p))
        preds = []
        href = control.get("href")
        if kind == "pointer_click" and entity.role == "link" and _web._http(href):
            targets.append(_web.Target("url", href))
            preds.append({"p": "url_matches", "pattern": href[:predicates.MAX_PATTERN]})
        try:
            return Operation(kind, self.level, intention.verb, how, intention.i, tuple(targets), args,
                             kind_of_value, ref, target=entity.h, predicates=_web._pred(*preds), idempotent=False)
        except (ValueError, predicates.PredicateError):
            return None

    def perform(self, op, env, *, stop):
        return self._perform(op, env, stop, "act_input")


PROVIDERS = [WebInput]

__all__ = ["KINDS", "PROVIDERS", "WebInput"]
