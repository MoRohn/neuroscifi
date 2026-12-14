"""What if? (V1 K11, brief 3.3 "Explore", spec 5.5): a reversible alternative on a task's conclusion, by exact arithmetic.

The stored records carry typed figures (each knowledge item's claim_values: dates, quantities with units, money,
percentages, plain numbers) but no formula: a task's report states its conclusion in words. So the owner states the
calculation with the request, and the figures come from the task's own records:

  figures  NAME -> "k:ID" (the one value knowledge item ID states; "k:ID.N" its N-th) or a typed value the owner states
           ("2027-01-14", "9 days", "1.2 kg", "USD 300", "15%", "3"). Only an item the task used or produced is a
           record of it (web_task_premises, web_knowledge.task_id): another task's or project's item is refused.
  result   an expression over the names: + - * / and parentheses.
  holds    the conclusion as a comparison of the result: "<= deadline", "> 2 kg" (optional).
  change   NAME -> a typed value: the alternative. Its unit must be the figure's kind (a time for a time).
  vary     the figure whose threshold is computed (default: the one changed figure).

Arithmetic is exact (fractions.Fraction; dates as days since 1970-01-01, datetime for display): a date minus a date is
a time, a date plus a time is a date (a month or a year has no fixed length and is refused there), quantities of one
kind add after conversion to the base unit (webcortex.text's unit table, its factors exact), a quantity times or over
a number keeps its unit, two quantities of one kind divide into a number. Nothing else is guessed: a mismatch is
refused. The threshold is the value of `vary` at which the comparison changes, solved exactly when the difference of
the two sides is linear in it (checked at three points), else null.

`calculate` reads the records into memory and computes there: it writes nothing (the run is on a copy). With
keep=True the calculation is stored as one imagined record of kind simulation (instance/imagined.py: quarantined,
never evidence, derived from the task and the items used, forgotten with them). The JSON for the page lane is
`calculation` = {task_id, assumptions[{name, value, unit, records[]}], result{value, unit}, conclusion,
threshold{name, value, unit}|null, flips, uncertain[]}: `assumptions` hold the alternative's figures (a changed
figure rests on no record), `uncertain` names every figure the result rests on that no record states (stated by the
owner, or without any value; then result, threshold are null and flips is false)."""
from __future__ import annotations

from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, localcontext
from fractions import Fraction
import re

from ..instance.errors import ValidationError
from . import state

MECHANISM, VERSION = "whatif", "1"
MAX_FIGURES, MAX_EXPRESSION = 16, 200
EPOCH = date(1970, 1, 1)
DAY = 86400
OPS = ("<=", ">=", "==", "!=", "<", ">")
_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,31}")
_TOKEN = re.compile(r"\s*(?:(?P<num>\d+(?:\.\d+)?)|(?P<name>[A-Za-z_][A-Za-z0-9_]*)|(?P<op>[-+*/()]))")
_RECORD = re.compile(r"k:(?P<id>\d+)(?:\.(?P<n>\d+))?")
_NUMBER = r"-?\d{1,3}(?:,\d{3})+(?:\.\d+)?|-?\d+(?:\.\d+)?"


@dataclass(frozen=True)
class Q:
    """A typed exact value: `amount` in the base unit of `dim` (days since 1970-01-01 for a date), shown as
    amount / factor `unit`."""
    dim: str
    amount: Fraction
    unit: str = ""
    factor: Fraction = Fraction(1)
    calendar: bool = False          # months or years: no fixed length


def _num(text) -> Fraction:
    return Fraction(text.replace(",", "").replace("−", "-"))


def parse_value(text) -> Q:
    """A typed value from an owner's string or a stored claim value (text.values' canonical forms)."""
    from . import text as wtext
    s = " ".join(str(text or "").split())
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        try:
            return Q("date", Fraction((date.fromisoformat(s) - EPOCH).days), "date")
        except ValueError:
            raise ValidationError(f"«{s}» is not a calendar date") from None
    m = re.fullmatch(rf"([A-Z]{{3}}) ({_NUMBER})", s)
    if m:
        return Q("money:" + m.group(1), _num(m.group(2)), m.group(1))
    m = re.fullmatch(rf"({_NUMBER})\s*%", s)
    if m:
        return Q("number", _num(m.group(1)) / 100, "%", Fraction(1, 100))
    m = re.fullmatch(rf"({_NUMBER})(?:\s+(.+))?", s.replace("−", "-"))
    if not m:
        raise ValidationError(f"«{s}» is not a date, a number or a quantity")
    n = _num(m.group(1))
    if not m.group(2):
        return Q("number", n)
    unit = wtext._unit(m.group(2))
    if unit in wtext._AFFINE:
        raise ValidationError(f"«{s}»: temperatures have no common zero and are not calculated with here")
    if unit in wtext._DIMENSION:
        dim, factor = wtext._DIMENSION[unit]
        factor = Fraction(repr(factor)).limit_denominator(10 ** 12)     # the table's factors are exact decimals
        return Q(dim, n * factor, unit, factor, unit in ("months", "years"))
    return Q("noun:" + unit, n, unit)


def _what(q) -> str:
    return "a date" if q.dim == "date" else "a number" if q.dim == "number" else q.unit or q.dim


def _add(a, b, sign):
    verb = "add" if sign > 0 else "subtract"
    if a.dim == "date" and b.dim == "date" and sign < 0:
        return Q("time", (a.amount - b.amount) * DAY, "days", Fraction(DAY))
    if a.dim == "date" and b.dim == "time" or (sign > 0 and a.dim == "time" and b.dim == "date"):
        day, span = (a, b) if a.dim == "date" else (b, a)
        if span.calendar:
            raise ValidationError(f"cannot {verb} {span.unit} and a date: a month or a year has no fixed length; "
                                  "state it in days")
        return Q("date", day.amount + sign * span.amount / DAY, "date")
    if a.dim != b.dim or a.dim == "date":
        raise ValidationError(f"cannot {verb} {_what(a)} and {_what(b)}")
    return Q(a.dim, a.amount + sign * b.amount, a.unit, a.factor, a.calendar or b.calendar)


def _mul(a, b):
    if "date" in (a.dim, b.dim) or "number" not in (a.dim, b.dim):
        raise ValidationError(f"cannot multiply {_what(a)} by {_what(b)}")
    if a.dim == "number" and b.dim != "number" or (a.dim == b.dim == "number" and a.unit == "" and b.unit):
        a, b = b, a
    return Q(a.dim, a.amount * b.amount, a.unit, a.factor, a.calendar)


def _div(a, b):
    if b.amount == 0:
        raise ValidationError("division by zero")
    if "date" in (a.dim, b.dim):
        raise ValidationError(f"cannot divide {_what(a)} by {_what(b)}")
    if b.dim == "number":
        return Q(a.dim, a.amount / b.amount, a.unit, a.factor, a.calendar)
    if a.dim == b.dim:
        return Q("number", a.amount / b.amount)
    raise ValidationError(f"cannot divide {_what(a)} by {_what(b)}")


def parse_expression(text):
    """(tree, names) of an expression: numbers, names, + - * / and parentheses."""
    if not isinstance(text, str) or not text.strip() or len(text) > MAX_EXPRESSION:
        raise ValidationError(f"an expression is at most {MAX_EXPRESSION} characters")
    tokens, pos = [], 0
    while pos < len(text.rstrip()):
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            raise ValidationError(f"cannot read the expression at «{text[pos:pos + 20]}»")
        tokens.append((m.lastgroup, m.group(m.lastgroup)))
        pos = m.end()
    names = []

    def atom(i):
        if i >= len(tokens):
            raise ValidationError("the expression ends too early")
        kind, value = tokens[i]
        if kind == "num":
            return ("num", Fraction(value)), i + 1
        if kind == "name":
            names.append(value)
            return ("name", value), i + 1
        if value == "(":
            tree, i = sum_(i + 1)
            if i >= len(tokens) or tokens[i][1] != ")":
                raise ValidationError("a parenthesis is not closed")
            return tree, i + 1
        if value == "-":
            tree, i = atom(i + 1)
            return ("neg", tree), i
        raise ValidationError(f"unexpected «{value}» in the expression")

    def product(i):
        tree, i = atom(i)
        while i < len(tokens) and tokens[i][1] in ("*", "/"):
            right, j = atom(i + 1)
            tree, i = (tokens[i][1], tree, right), j
        return tree, i

    def sum_(i):
        tree, i = product(i)
        while i < len(tokens) and tokens[i][1] in ("+", "-"):
            right, j = product(i + 1)
            tree, i = (tokens[i][1], tree, right), j
        return tree, i

    tree, i = sum_(0)
    if i != len(tokens):
        raise ValidationError(f"unexpected «{tokens[i][1]}» in the expression")
    return tree, list(dict.fromkeys(names))


def _evaluate(tree, env):
    kind = tree[0]
    if kind == "num":
        return Q("number", tree[1])
    if kind == "name":
        return env[tree[1]]
    if kind == "neg":
        inner = _evaluate(tree[1], env)
        if inner.dim == "date":
            raise ValidationError("a date cannot be negated")
        return replace(inner, amount=-inner.amount)
    a, b = _evaluate(tree[1], env), _evaluate(tree[2], env)
    return _add(a, b, 1) if kind == "+" else _add(a, b, -1) if kind == "-" else _mul(a, b) if kind == "*" \
        else _div(a, b)


def _exact(x: Fraction) -> str:
    """An exact decimal when the fraction has one, else "p/q"."""
    d = x.denominator
    while d % 2 == 0:
        d //= 2
    while d % 5 == 0:
        d //= 5
    if d != 1:
        return f"{x.numerator}/{x.denominator}"
    with localcontext() as ctx:
        ctx.prec = 80
        text = format(Decimal(x.numerator) / Decimal(x.denominator), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def show(q) -> dict:
    """{"value", "unit"} of a typed value."""
    if q.dim == "date":
        if q.amount.denominator == 1:
            return {"value": (EPOCH + timedelta(days=int(q.amount))).isoformat(), "unit": "date"}
        seconds = q.amount * DAY
        if seconds.denominator == 1:
            at = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=int(seconds))
            return {"value": at.strftime("%Y-%m-%dT%H:%M:%SZ"), "unit": "date"}
        return {"value": _exact(q.amount) + " days after 1970-01-01", "unit": "date"}
    return {"value": _exact(q.amount / q.factor), "unit": q.unit or None}


def _difference(left, right) -> Fraction:
    if left.dim != right.dim:
        raise ValidationError(f"cannot compare {_what(left)} with {_what(right)}")
    return left.amount - right.amount


def _holds(diff, op) -> bool:
    return {"<=": diff <= 0, "<": diff < 0, ">=": diff >= 0, ">": diff > 0, "==": diff == 0, "!=": diff != 0}[op]


def _task_records(db, task_id) -> set[int]:
    return {r[0] for r in db.execute("SELECT knowledge_id FROM web_task_premises WHERE task_id=? UNION SELECT id FROM "
                                     "web_knowledge WHERE task_id=?", (task_id, task_id))}


def _figure(db, task_id, name, spec, records):
    """(typed value or None, record ids) of one figure."""
    from . import knowledge
    spec = " ".join(str(spec or "").split())
    if spec in ("", "?"):
        return None, []
    m = _RECORD.fullmatch(spec)
    if not m:
        return parse_value(spec), []
    kid = int(m.group("id"))
    if kid not in records:
        raise ValidationError(f"knowledge item {kid} is not a record of task {task_id} (it neither used nor made it)")
    values = list(knowledge.row(db, kid)["claim_values"] or [])
    if m.group("n"):
        n = int(m.group("n"))
        if not 1 <= n <= len(values):
            raise ValidationError(f"knowledge item {kid} states {len(values)} value(s); there is no value {n}")
        return parse_value(values[n - 1]), [kid]
    if len(values) > 1:
        raise ValidationError(f"knowledge item {kid} states {len(values)} values ({', '.join(values)}): name one as "
                              f"k:{kid}.N")
    return (parse_value(values[0]) if values else None), [kid]


def _threshold(name, env, tree, rhs, op):
    """The value of `name` at which `tree op rhs` changes, or None (module docstring)."""
    if name not in env or env[name] is None:
        return None, None
    base = env[name]
    step = Fraction(1) if base.dim == "date" else base.factor

    def gap(x):
        moved = env | {name: replace(base, amount=x)}
        return _difference(_evaluate(tree, moved), _evaluate(rhs, moved))
    try:
        g0, g1, g2 = gap(base.amount), gap(base.amount + step), gap(base.amount + 2 * step)
    except ValidationError:
        return None, None
    slope = g1 - g0
    if slope == 0 or g2 - g1 != slope:
        return None, None
    at = replace(base, amount=base.amount - g0 * step / slope)
    rising = slope > 0
    rel = op if op in ("==", "!=") else ({"<=": "<=", "<": "<"} if rising else {"<=": ">=", "<": ">"}).get(op) or \
        ({">=": ">=", ">": ">"} if rising else {">=": "<=", ">": "<"})[op]
    return {"name": name, **show(at)}, rel


def calculate(db, task_id, *, figures, result, now, holds=None, change=None, vary=None, keep=False) -> dict:
    """The alternative and the threshold (module docstring). Writes nothing unless `keep`."""
    task = state.task(db, task_id)
    stated = {"figures": dict(figures or {}), "result": result, "holds": holds, "vary": vary}
    figures, change = dict(figures or {}), dict(change or {})
    if len(figures) > MAX_FIGURES or len(change) > MAX_FIGURES:
        raise ValidationError(f"at most {MAX_FIGURES} figures")
    for name in [*figures, *change, *([vary] if vary else [])]:
        if not isinstance(name, str) or not _NAME.fullmatch(name):
            raise ValidationError(f"«{name}» is not a figure name (letters, digits and _, at most 32)")
    tree, names = parse_expression(result)
    rhs, op = None, None
    if holds is not None:
        said = " ".join(str(holds).split())
        op = next((o for o in OPS if said.startswith(o)), None)
        if op is None:
            raise ValidationError(f"the conclusion starts with one of {' '.join(OPS)}, then what the result is "
                                  "compared with")
        rhs, more = parse_expression(said[len(op):])
        names += [n for n in more if n not in names]
    records = _task_records(db, task["id"])
    base, sources = {}, {}
    for name in dict.fromkeys([*figures, *names]):
        base[name], sources[name] = _figure(db, task["id"], name, figures.get(name), records)
    alt = dict(base)
    for name, value in change.items():
        q = parse_value(value)
        held = base.get(name)
        if held is not None:
            if q.dim != held.dim:
                raise ValidationError(f"the alternative of {name} must be {_what(held)}, like its figure")
            if held.dim != "date":
                q = replace(q, unit=held.unit, factor=held.factor)       # shown in the figure's own unit
        alt[name] = q
    used = [n for n in names]
    uncertain = [n for n in used if not sources.get(n) and n not in change]
    missing = [n for n in used if alt.get(n) is None]
    vary = vary if vary is not None else (next(iter(change)) if len(change) == 1 else None)
    assumptions = [{"name": n, **(show(alt[n]) if alt[n] is not None else {"value": None, "unit": None}),
                    "records": [] if n in change else list(sources[n])} for n in alt]
    out = {"task_id": task["id"], "assumptions": assumptions, "result": None, "conclusion": None, "threshold": None,
           "flips": False, "uncertain": uncertain}
    before = {"result": None, "holds": None,
              "assumptions": [{"name": n, **(show(base[n]) if base[n] is not None else {"value": None, "unit": None}),
                               "records": list(sources[n])} for n in base]}
    if missing:
        out["conclusion"] = (f"Not established: {', '.join(missing)} {'has' if len(missing) == 1 else 'have'} no "
                             "value in the records; nothing was guessed.")
    else:
        value = _evaluate(tree, alt)
        out["result"] = show(value)
        base_missing = [n for n in used if base.get(n) is None]
        prior = None if base_missing else _evaluate(tree, base)
        before["result"] = None if prior is None else show(prior)
        if rhs is not None:
            now_holds = _holds(_difference(value, _evaluate(rhs, alt)), op)
            then = None if prior is None else _holds(_difference(prior, _evaluate(rhs, base)), op)
            before["holds"] = then
            out["flips"] = then is not None and then != now_holds
            limit = show(_evaluate(rhs, alt))
            text = (f"{' '.join(result.split())} {op} {' '.join(said[len(op):].split())} "
                    f"{'holds' if now_holds else 'does not hold'} ({out['result']['value']} against {limit['value']})")
            if then is not None:
                text += "; it " + ("held" if then else "did not hold") + " with the recorded figures"
            threshold, rel = _threshold(vary, alt, tree, rhs, op) if vary else (None, None)
            out["threshold"] = threshold
            if threshold:
                text += (f". It holds while {vary} {rel} {threshold['value']}"
                         + (f" {threshold['unit']}" if threshold["unit"] and threshold["unit"] != "date" else ""))
            out["conclusion"] = text + "."
    kept = None
    if keep:
        kept = _keep(db, task["id"], out, before, change, sources, now, stated)
    return {"calculation": out, "base": before, "kept": kept,
            "note": "kept in the imagined store: a simulation, never evidence; accepted knowledge is unchanged"
            if kept else "computed on a copy of the records; nothing was written (keep stores it as imagined)"}


def _keep(db, task_id, calculation, base, change, sources, now, stated) -> str:
    from .. import provenance
    from ..instance import imagined
    said = ", ".join(f"{n} = {v}" for n, v in change.items()) or "the recorded figures"
    refs = [("task", task_id)] + [("knowledge", kid) for kid in sorted({k for ids in sources.values() for k in ids})]
    return imagined.record(
        db, provenance.SIMULATION, payload={"calculation": calculation, "base": base, "stated": stated | {
            "change": dict(change)}},
        assumptions=[f"{a['name']} = {a['value']}" + (f" {a['unit']}" if a["unit"] else "")
                     for a in calculation["assumptions"] if a["value"] is not None] or ["no figure has a value"],
        uncertainty="exact arithmetic on the stated figures; not from a record: "
                    + (", ".join(calculation["uncertain"]) or "none"),
        mechanism=MECHANISM, mechanism_version=VERSION, question=f"what if {said} (task {task_id})"[:2000], now=now,
        derived_from=refs)


# ---- the calculation on a page (V1 P-d): the kept one shown with its task, asked again with edited values ----------

def _kept(db, task_id, now):
    """The newest calculation the owner kept for the task, within its lifetime (an imagined record), or None."""
    from ..instance import imagined
    rows = [r for r in imagined.written_by(db, MECHANISM, derived_from=("task", task_id)) if r["expires_at"] > now]
    return rows[-1] if rows else None


def kept(db, task_id, now):
    """The `calculation` of the newest calculation the owner kept for the task, or None (read only)."""
    row = _kept(db, task_id, now)
    return row["payload"]["calculation"] if row else None


def _typed(value, unit):
    """A value with the unit the form shows apart from it, as parse_value reads it."""
    if unit in (None, "", "date"):
        return value
    if re.fullmatch(r"[A-Z]{3}", unit):
        return f"{unit} {value}"
    return f"{value}{unit}" if unit == "%" else f"{value} {unit}"


def _edited(value, held):
    """The owner's edited value of a figure, typed as the figure is (the unit typed with it or not)."""
    said = " ".join(str(value).split())
    kind = parse_value(_typed(held["value"], held["unit"])).dim
    for text in (_typed(said, held["unit"]), said):
        try:
            if parse_value(text).dim == kind:
                return text
        except ValidationError:
            continue
    raise ValidationError(f"«{said}» is not a value of the kind of {held['name']} ({held['value']}"
                          + (f" {held['unit']})" if held["unit"] and held["unit"] != "date" else ")"))


def reask(db, task_id, assumptions, now, *, keep=False) -> dict:
    """The task's kept calculation asked again with the values of `assumptions` ([{name, value}], the page's form):
    every value that differs from what the task's records state is the alternative; the rest stay the records'. The
    calculation the owner stated (figures, result, conclusion) is the kept one's. Writes nothing unless `keep`."""
    from ..instance.errors import NotFound
    task = state.task(db, task_id)
    row = _kept(db, task["id"], now)
    if row is None or not isinstance(row["payload"].get("stated"), dict):
        raise NotFound(f"no calculation of task {task['id']} was kept: state one with `nsf web whatif {task['id']} "
                       "... --keep`")
    if not isinstance(assumptions, list) or not 1 <= len(assumptions) <= MAX_FIGURES:
        raise ValidationError(f"assumptions must be a list of 1 to {MAX_FIGURES} {{name, value}}")
    stated = row["payload"]["stated"]
    asked = dict(figures=stated["figures"], result=stated["result"], holds=stated["holds"], vary=stated["vary"])
    recorded = {a["name"]: a for a in calculate(db, task["id"], now=now, **asked)["calculation"]["assumptions"]}
    change = {}
    for a in assumptions:
        if not isinstance(a, dict) or not isinstance(a.get("name"), str) or not isinstance(a.get("value"), str) \
                or len(a["value"]) > 100:
            raise ValidationError("each assumption is {name, value} with a value of at most 100 characters")
        held = recorded.get(a["name"])
        if held is None or held["value"] is None:
            raise ValidationError(f"«{a['name']}» is not a figure of this calculation with a value")
        if " ".join(a["value"].split()) != held["value"]:
            change[a["name"]] = _edited(a["value"], held)
    return calculate(db, task["id"], now=now, change=change, keep=keep, **asked)
