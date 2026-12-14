"""What the nervous loop can observe, as foresight's relation words (PREDICTIVE brief, lane action 2). Pure: no
database, no clock, no I/O; it imports only the vocabulary, the percept and foresight's shared relation words
(tests/nervous/test_contract_imports.py).

THE VIEWS. A view is a granted reading tool of a service: a tool the owner's grant declares at `observe` whose input
schema has no required argument (a lister: it shows every record) or exactly one required string argument (it reads one
record by its title), as `Loop.read_records` chooses its reader by shape, never by name. `views(...)` lists them without
the acting tool; `final_reader(...)` is the one the loop's own final check reads through (the single lister, else the
single one-record reader, else none); `instinct_order(...)` is the fixed order the fixed priorities read in: the final
reader first, then the others (listers before one-record readers, each by name: a fixed order, not a judgement).
`choice_word` is the decision record's word for reading through a view: `fresh_read` for the final reader, `other_view`
for any other. `view_class(scope, tool)` is the 16-hex digest that stands for a view in the ego model's key: a tool name
is local to its scope and never becomes a key word.

WHAT A READING SHOWS of an acknowledged write (`shows`): the write's arguments say what it set (`written`): an update's
`fields`, any other plain argument but the title (`name`: a move's list), nothing for a removal (the record should be
gone), and an addition's `fields` (no `name`: the record should be there). A reading is one of READINGS:
  changed    a record-shaped value (a JSON object with the title and at least one other plain value) shows every
             written value (a removal: no record with the title in a whole listing or a one-record read that says none);
  old        it shows the value the reading before the acts showed (or, with no such reading, not the written one);
  other      it shows a value that is neither the written one nor the one before: the state changed outside the act;
  not_shown  it shows no record-shaped value with the title holding a written field: a receipt that repeats the
             service's acknowledgement shows nothing of the record (its JSON holds the write's own answer: `echoes`).
`settle(readings, authoritative, demoted)` is what the readings after a write say together: `landed`, `not_landed`,
`changed_outside` or `unknown`, and whether two record-shaped readings of views not demoted disagree
(`contradiction`). The owner's authoritative view decides when it read the record; a demoted view (its ego estimate
below the floor) counts only when nothing else read the record; otherwise a reading that shows the written value outweighs one that shows the old value
(the old value is what a lagging copy still holds; the written one was not there before the act), and the two
readings are a contradiction all the same (the loop asks; it never declares which view is right).

THE CUES (`cues`): `acknowledged_only` (a performed write whose step verdict rests on the service's own answer,
`same_channel`, and no reading has shown the record yet), `independent_observation` (a view other than the acting
tool HAS shown the record after the write: foresight's relation word means an observation made, and with a mere
"a reader exists" every service write would lose `redundant_confirmation`, the word the domains share),
`contradiction` (two views of one record disagree), `stale` (a view showed the pre-write value after an acknowledged
write, or the view's ego estimate is below the floor), `common_origin` (a view whose reading only repeats the
acknowledgement), `identity_shifted` (the target a plan bound is not the one acted on: `identities` of the title in
the reading before the acts against the latest reading that showed it, `shifted`), `reversible` (the operation's
risk is at most reversible). relations.cues derives `redundant_confirmation`.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json

from ..foresight.relations import Cues
from ..foresight.relations import cues as relation_cues
from . import vocab

READINGS = ("changed", "old", "other", "not_shown")
TRUTHS = ("landed", "not_landed", "changed_outside", "unknown")
TITLE_ARG = "name"
# A risk at most this is `reversible` (vocab.RISK_CLASSES order).
_REVERSIBLE = vocab.RISK_CLASSES[:vocab.RISK_CLASSES.index("reversible") + 1]


@dataclass(frozen=True)
class View:
    """A granted reading tool: its name and the one required argument it reads a record by (None: a lister)."""
    tool: str
    arg: str | None

    @property
    def lister(self) -> bool:
        return self.arg is None


def views(listed: dict, risks: dict, acting: str | None = None) -> list:
    """The granted views (module docstring) of a server's tool list ({name: {"usable", "schema"}}) under the grant's
    tool risks, without `acting`, listers first, each by name."""
    out = []
    for name, rec in sorted((listed or {}).items()):
        schema = rec.get("schema") if isinstance(rec, dict) and rec.get("usable") else None
        if name == acting or (risks or {}).get(name) != "observe" or not isinstance(schema, dict):
            continue
        required = schema.get("required") or []
        props = schema.get("properties") or {}
        if not required:
            out.append(View(name, None))
        elif len(required) == 1 and isinstance(props.get(required[0]), dict) \
                and props[required[0]].get("type") == "string":
            out.append(View(name, required[0]))
    return sorted(out, key=lambda v: (not v.lister, v.tool))


def final_reader(found) -> View | None:
    """The view the loop's final check reads through (Loop.read_records' rule): the single lister, else the single
    one-record reader, else none."""
    listers = [v for v in found if v.lister]
    ones = [v for v in found if not v.lister]
    if len(listers) == 1:
        return listers[0]
    if not listers and len(ones) == 1:
        return ones[0]
    return None


def instinct_order(found, final: View | None) -> list:
    """The fixed order of the fixed priorities: the final reader first, then the others as `views` lists them."""
    return ([final] if final is not None else []) + [v for v in found if v != final]


def choice_word(view: View, final: View | None) -> str:
    """The decision record's word for reading through `view`."""
    return "fresh_read" if final is not None and view == final else "other_view"


def view_class(scope: str, tool: str) -> str:
    """The 16-hex digest that stands for a view of a scope in the ego model's key."""
    return hashlib.sha256(f"view\x00{scope}\x00{tool}".encode("utf-8")).hexdigest()[:16]


def arguments_of(text) -> dict | None:
    """The JSON object an act's `{"text": ...}` value carried as a tool's arguments, or None."""
    try:
        value = json.loads(text) if isinstance(text, str) else text
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _plain(v) -> bool:
    return isinstance(v, (str, int, float, bool)) and v is not None


def written(args: dict) -> tuple:
    """(title, kind, values) of a write's arguments: kind `update` (values set on the record named), `remove` (only
    the title: the record should be gone) or `add` (no title argument: a record holding the values should be there)."""
    fields = args.get("fields") if isinstance(args.get("fields"), dict) else {}
    values = {k: v for k, v in fields.items() if _plain(v)}
    values.update({k: v for k, v in args.items() if k not in (TITLE_ARG, "fields") and _plain(v)})
    title = args.get(TITLE_ARG) if isinstance(args.get(TITLE_ARG), str) else None
    if title is None:
        return None, "add", values
    return title, ("update" if values else "remove"), values


def _collapse(text) -> str:
    return " ".join(str(text).split()).casefold()


def _same(a, b) -> bool:
    if isinstance(a, str) and isinstance(b, str):
        return _collapse(a) == _collapse(b)
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    return a == b


def record_shaped(value) -> bool:
    """A JSON object with at least two plain values (a receipt holding the title and the service's answer is not)."""
    return isinstance(value, dict) and sum(1 for v in value.values() if _plain(v)) >= 2


def find(records, title: str | None, values: dict | None = None) -> list:
    """The record-shaped records whose plain values hold `title` (or, with no title, every written value)."""
    out = []
    for r in records or ():
        if not record_shaped(r):
            continue
        if title is not None and any(isinstance(v, str) and _same(v, title) for v in r.values()):
            out.append(r)
        elif title is None and values and all(k in r and _same(r[k], v) for k, v in values.items()):
            out.append(r)
    return out


def shows(args: dict, records, *, whole: bool, before: dict | None = None) -> str:
    """What a reading (`records`: verify.answer_records' list; `whole`: a listing of every record, or a one-record read
    that answered none) shows of the write `args` (module docstring); `before`: the record as the reading before the
    acts showed it, or None."""
    title, kind, values = written(args)
    found = find(records, title, values if kind == "add" else None)
    if kind == "add":
        if found:
            return "changed"
        return "old" if whole else "not_shown"
    if kind == "remove":
        if found:
            return "old"
        return "changed" if whole or records == [] else "not_shown"
    holding = [r for r in found if any(k in r for k in values)]
    if not holding:
        return "not_shown"
    r = holding[0]
    if all(k in r and _same(r[k], v) for k, v in values.items()):
        return "changed"
    if before is not None and all(_same(r.get(k), before.get(k)) for k in values if k in r):
        return "old"
    if before is not None:
        return "other"
    return "old"


def shown_values(args: dict, records) -> dict:
    """{field: value} of what a reading (`records`) shows of the fields the update `args` set, in the record's own
    field words (the record holding the title, as `shows` finds it); {} for another kind of write or none shown."""
    title, kind, values = written(args)
    if kind != "update":
        return {}
    holding = [r for r in find(records, title) if any(k in r for k in values)]
    return {k: holding[0][k] for k in values if k in holding[0] and _plain(holding[0][k])} if holding else {}


def identities(records, title: str | None) -> tuple:
    """The identities of the records a reading shows with `title`, sorted: each one's plain `id` value ("" for a
    record without one, so only their number can tell)."""
    if title is None:
        return ()
    return tuple(sorted(str(r["id"]) if _plain(r.get("id")) else "" for r in find(records, title)))


def shifted(before: tuple, now: tuple) -> bool:
    """`identity_shifted`: the records a title names now are not the ones it named in the reading before the acts
    (another record, or two records now)."""
    return bool(before) and bool(now) and (len(now) > 1 or now != before)


def echoes(value, answer) -> bool:
    """Whether a reading's JSON holds the write's own answer (`answer`, a JSON object) somewhere inside it: a view that
    repeats the acknowledgement."""
    if not isinstance(answer, dict) or not answer:
        return False
    if isinstance(value, dict):
        if value == answer:
            return True
        return any(echoes(v, answer) for v in value.values())
    if isinstance(value, list):
        return any(echoes(v, answer) for v in value)
    return False


def settle(readings: dict, authoritative: str | None = None, demoted=()) -> tuple:
    """(truth, contradiction) of the readings after a write ({tool: a word of READINGS}; module docstring)."""
    shown = {t: w for t, w in readings.items() if w in ("changed", "old", "other")}
    trusted = {t: w for t, w in shown.items() if t not in set(demoted)} or shown
    kept = set(trusted.values())
    contradiction = len(kept) > 1
    if authoritative is not None and authoritative in shown:
        return _truth(shown[authoritative]), contradiction
    if not kept:
        return "unknown", contradiction
    if "changed" in kept:
        return "landed", contradiction
    if "other" in kept:
        return "changed_outside", contradiction
    return "not_landed", contradiction


def _truth(word: str) -> str:
    return {"changed": "landed", "old": "not_landed", "other": "changed_outside"}[word]


def cues(*, acknowledged: bool = False, independent: bool = False, contradiction: bool = False,
         stale: bool = False, common_origin: bool = False, identity_shifted: bool = False,
         risk: str | None = None) -> Cues:
    """The relation words of what the loop observed (module docstring)."""
    words = [w for w, on in (("acknowledged_only", acknowledged and not independent),
                             ("independent_observation", independent), ("contradiction", contradiction),
                             ("stale", stale), ("common_origin", common_origin),
                             ("identity_shifted", identity_shifted),
                             ("reversible", risk in _REVERSIBLE)) if on]
    return relation_cues(*words)


__all__ = ["READINGS", "TITLE_ARG", "TRUTHS", "View", "arguments_of", "canonical", "choice_word", "cues", "echoes",
           "final_reader", "find", "identities", "instinct_order", "record_shaped", "settle", "shifted", "shown_values",
           "shows", "view_class", "views", "written"]
