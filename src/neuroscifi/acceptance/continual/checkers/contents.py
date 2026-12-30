"""Operations whose result is a text worked out from another file. The checker works the result out itself from the
source as it was, and reads what was written with its own parser. Effects, each with `source` and `path`:
  sorted_unique     the non-empty lines, each once, in code point order
  unique_in_order   the non-empty lines, each once, in the order they first appear
  column            the cells of `column` of a CSV file, one per line, without the header
  rows_as_json      the rows of a CSV file as a JSON list of objects; numbers may be bare but keep their writing
  ini_value         the INI file with `key` in [`section`] set to `value`; every other setting and comment line as it was
  counted           the number of lines that contain `word`, and nothing else
Line endings and blank lines at the end are not judged.
"""
from __future__ import annotations

import configparser
import csv
import io
import json

from .tree import OPERATIONS, READERS, BadCase, checker, make_parents


# --- reading --------------------------------------------------------------------------------------------------------

def _lines(text: str) -> list:
    lines = [line.rstrip("\r") for line in text.split("\n")]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _object(pairs: list) -> dict:
    row = dict(pairs)
    if len(row) != len(pairs):
        raise ValueError("a name stands twice")
    return row


def _json_rows(text: str):
    try:
        rows = json.loads(text, object_pairs_hook=_object, parse_int=str, parse_float=str)
    except (ValueError, RecursionError):
        return None
    fine = isinstance(rows, list) and all(isinstance(r, dict) and all(isinstance(v, str) for v in r.values())
                                          for r in rows)
    return rows if fine else None


def _ini(text: str):
    parser = configparser.ConfigParser(interpolation=None, default_section="\0none")
    parser.optionxform = str
    try:
        parser.read_string(text)
    except configparser.Error:
        return None
    return {"settings": {s: dict(parser[s]) for s in parser.sections()},
            "comments": [x.strip() for x in text.splitlines() if x.lstrip()[:1] in ("#", ";")]}


READERS.update(lines=_lines, rows=_json_rows, ini=_ini, number=str.strip)


# --- working out ----------------------------------------------------------------------------------------------------

def _items(text: str) -> list:
    return [line for line in _lines(text) if line.strip()]


def _table(text: str) -> tuple[list, list]:
    header, *rows = [r for r in csv.reader(io.StringIO(text, newline=""), strict=True) if r] or [[]]
    if not header or len(set(header)) != len(header) or any(len(r) != len(header) for r in rows):
        raise BadCase("the source is no table")
    return header, rows


def _of_lines(items: list) -> tuple[str, str]:
    return "lines", "".join(f"{item}\n" for item in items)


def sorted_unique(text: str, effect: dict) -> tuple[str, str]:
    return _of_lines(sorted(set(_items(text))))


def unique_in_order(text: str, effect: dict) -> tuple[str, str]:
    return _of_lines(list(dict.fromkeys(_items(text))))


def counted(text: str, effect: dict) -> tuple[str, str]:
    return "number", str(sum(effect["word"] in line for line in _items(text)))


def column(text: str, effect: dict) -> tuple[str, str]:
    header, rows = _table(text)
    if effect["column"] not in header:
        raise BadCase(f"no such column: {effect['column']}")
    return _of_lines([row[header.index(effect["column"])] for row in rows])


def rows_as_json(text: str, effect: dict) -> tuple[str, str]:
    header, rows = _table(text)
    return "rows", json.dumps([dict(zip(header, row)) for row in rows], ensure_ascii=False)


def ini_value(text: str, effect: dict) -> tuple[str, str]:
    read = _ini(text)
    if read is None or effect["key"] not in read["settings"].get(effect["section"], {}):
        raise BadCase("no such setting")
    section, out = None, []
    for line in _lines(text):
        name = line.partition("=")[0].strip()
        if line.startswith("["):
            section = line.strip()[1:-1]
        elif section == effect["section"] and name == effect["key"]:
            line = f"{name} = {effect['value']}"
        out.append(line)
    return "ini", "\n".join(out) + "\n"


def _writes(work):
    def apply(tree: dict, effect: dict) -> None:
        source, path = tree.get(effect["source"]), effect["path"]
        if not source or source["type"] != "file" or source.get("text") is None:
            raise BadCase(f"no text to read: {effect['source']}")
        form, text = work(source["text"], effect)
        make_parents(tree, path)
        old = tree.get(path)
        if old is not None and old["type"] != "file":
            raise BadCase(f"taken: {path}")
        entry = {"type": "file", "mode": old["mode"] if old else None, "text": text, "form": form,
                 "value": READERS[form](text)}
        if entry["value"] is None:
            raise BadCase("the right result cannot be read back")
        if form == "ini":
            entry["set"] = (effect["section"], effect["key"], effect["value"])
        tree[path] = entry
    return apply


TRANSFORMS = {fn.__name__: fn for fn in (sorted_unique, unique_in_order, column, rows_as_json, ini_value, counted)}
OPERATIONS.update({name: _writes(fn) for name, fn in TRANSFORMS.items()})
CHECKERS = {name: checker(name, (name,)) for name in TRANSFORMS}

__all__ = ["CHECKERS", "TRANSFORMS"]
