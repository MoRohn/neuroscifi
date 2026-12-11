"""The nervous registry: the model's tools for one action task (NERVOUS SPEC section 8.2, AMENDMENTS A4).

`registry(run, hooks=..., skills=())` is an `inference.tools.ToolRegistry` whose tools carry PERMISSION
("act_in_environment"), granted as `Scoped(PERMISSION, authority_check)`:

- `observe`, arguments `{}`: a fresh perceive by the current level; the model summary.
- `act`, arguments `{"intention": 0..11, "how": HOW, "target": handle or null, "value": exactly one of
  {"param"}, {"secret"}, {"entity"}, {"key"}, {"text"}, {"origin"}, {"derived"} (lane N18: where the target file or
  folder moves to, computed by code, derived.py; ruling R-19, lane N22: or what a write puts in a file, computed by
  code from the target file as its source) or null, "expect": up to 8 predicates}`: the
  operation the `before` hook decided (route, ground, authority, predict) runs; the `after` hook observes, verifies
  and adapts, and its answer is the call's `verification`.
- `finish`, arguments `{"summary": up to 300 characters}`: the goal predicates on a fresh percept, `{"goal": verdict}`.

`skills` (lane N9) are more `Tool`s with the same permission, at most 8, one per active skill of the environment
class. `run` is the loop's task state (`nervous/loop.py`): the handlers call its `observe`, `perform` and `finish`,
and `authority_check` reads its plan and latest percept. The summary of `finish` is never evidence: only the goal
predicates decide.

`authority_check(name, arguments, run)` refuses before any hook: `verb_not_in_plan` for an `act` citing an intention
the plan does not hold, `out_of_scope` for a target handle absent from the latest percept, `value_not_in_plan` for a
value that is not exactly one of the seven forms. Every other refusal is `authority.decide`'s, in `before`, where the
operation is known. Each refusal here is counted toward the three refusals in a row that end a task.
"""

from __future__ import annotations

from ..inference.tools import Scoped, Tool, ToolRegistry
from .vocab import DERIVED_CONTENT, DERIVED_CONTENT_ARGS, DERIVED_TAKES_WORD, DERIVED_TRANSFORMS, HOW

PERMISSION = "act_in_environment"
VALUE_KEYS = ("param", "secret", "entity", "key", "text", "origin", "derived")
MAX_SKILLS = 8
MAX_VALUE = 2000
OBSERVE_SCHEMA = {"type": "object", "additionalProperties": False, "properties": {}}
ACT_SCHEMA = {
    "type": "object", "additionalProperties": False, "required": ["intention", "how"],
    "properties": {
        "intention": {"type": "integer", "minimum": 0, "maximum": 11,
                      "description": "the index of the plan intention this action carries out"},
        "how": {"type": "string", "enum": list(HOW)},
        "target": {"type": ["string", "null"], "pattern": "^[0-9a-f]{12}$",
                   "description": "a handle from the latest percept, or null"},
        "value": {"type": ["object", "null"], "additionalProperties": False,
                  "description": "exactly one of param (a parameter name of the intention), secret (a secret's "
                                 "name), entity (a handle whose value is copied), key (a key name), text, origin, "
                                 "derived (moving the target file or folder: where it goes, computed by code from its "
                                 "name, one of " + ", ".join(t + (":WORD" if t in DERIVED_TAKES_WORD else "")
                                                             for t in DERIVED_TRANSFORMS) +
                                 "; WORD copied from the request; or writing a file: its content computed by code "
                                 "from the target file, the source, one of " +
                                 ", ".join(":".join((t,) + tuple(a.upper() for a in DERIVED_CONTENT_ARGS.get(t, ())))
                                           for t in DERIVED_CONTENT) +
                                 ", each word copied from the request; cheaper and exact compared with composing the "
                                 "text)",
                  "properties": {k: {"type": "string", "minLength": 1, "maxLength": MAX_VALUE} for k in VALUE_KEYS}},
        "expect": {"type": "array", "maxItems": 8, "items": {"type": "object"},
                   "description": "predicates that should hold after the action"}}}
FINISH_SCHEMA = {"type": "object", "additionalProperties": False, "required": ["summary"],
                 "properties": {"summary": {"type": "string", "maxLength": 300}}}


def authority_check(name, arguments, run) -> str | None:
    """The refusal word of a call before its operation is known (see the module docstring), or None."""
    if name != "act":
        return None
    word = None
    value = arguments.get("value")
    if arguments["intention"] not in run.intentions:
        word = "verb_not_in_plan"
    elif arguments.get("target") is not None and arguments["target"] not in run.handles():
        word = "out_of_scope"
    elif value is not None and len(value) != 1:
        word = "value_not_in_plan"
    if word is not None:
        run.refused_before(word)
    return word


def registry(run, *, hooks, skills=()) -> ToolRegistry:
    """The tools of one action task (see the module docstring)."""
    skills = list(skills)
    if len(skills) > MAX_SKILLS or any(s.permission != PERMISSION for s in skills):
        raise ValueError(f"at most {MAX_SKILLS} skill tools, each with the act permission")
    tools = [
        Tool("observe", "Look at the place again and return what is there now (untrusted data).", OBSERVE_SCHEMA,
             PERMISSION, lambda arguments, ctx: ctx.observe()),
        Tool("act", "Carry out one plan intention on one control of the latest percept. Code decides how and "
                    "whether it runs; the answer says what was checked afterwards.", ACT_SCHEMA, PERMISSION,
             lambda arguments, ctx: ctx.perform(arguments)),
        Tool("finish", "Say the work is done; the goal checks are run on a fresh look.", FINISH_SCHEMA, PERMISSION,
             lambda arguments, ctx: ctx.finish(arguments)),
    ]
    return ToolRegistry(tools + skills, granted=[Scoped(PERMISSION, authority_check)], hooks=hooks)


__all__ = ["ACT_SCHEMA", "FINISH_SCHEMA", "MAX_SKILLS", "OBSERVE_SCHEMA", "PERMISSION", "VALUE_KEYS",
           "authority_check", "registry"]
