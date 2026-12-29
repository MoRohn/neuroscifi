"""Derived values (lane N18): where a file or folder moves to, computed by code, never written by the model.

An `act` may give `{"derived": "<transform>"}` or `{"derived": "<transform>:<word>"}` (vocab.DERIVED_TRANSFORMS; the
transforms of vocab.DERIVED_TAKES_WORD take a word) for a move of one file or folder of the latest percept. The new
path is computed here from two inputs only: the target entity's own name (a path relative to the granted folder, as
the percept lists it) and, for a word, a word that occurs literally in the owner's objective (bounded by characters
that are not letters or digits, case kept). Nothing else, and no free string from the model, reaches the result:

  swap_extension:W   <folder>/<stem>.W           (W given with or without its leading dot)
  stem               <folder>/<stem>
  lowercase          <folder>/<name lowercased>
  prefix:W           <folder>/W<name>
  suffix:W           <folder>/<stem>W.<extension>
  month_folder       <folder>/<YYYY-MM>/<name>   (the first date YYYY-MM-DD or YYYYMMDD, with `-`, `_` or `.`
                                                  between the parts or none, in the name itself)

<folder> is the entity's own folder: a result never leaves it (month_folder adds one folder level inside it). A word
is 1-32 letters, digits, `_` or `-` (no `/`, no dot), so it can name no other place; it starts with a letter or digit
except for `suffix` (`_v2`, `-old`), so no name is made to start with `-`.
`derive` returns None when the reference is not one of these forms, its word is not in the objective, the name has no
date for month_folder, or the result would equal the name. The caller (loop.attempt) refuses a derived value on an
entity whose text carries an injection flag, and the result still goes through the level's own path normalisation
(levels/cli.py `_contained`) and `authority.decide`'s scope check; authority admits the source only for a cli
`move_path` of the organize verb in a files place (A4).

Derived CONTENT (ruling R-19, lane N22): what code can check, code can produce. `{"derived": "<transform>[:<word>...]"}`
(vocab.DERIVED_CONTENT; the words fill the arguments vocab.DERIVED_CONTENT_ARGS names) gives the content of ONE file
write in a files place, computed here from the text of one SOURCE file and the words, each transform mirroring the
relation of the same name (verify.relate) that checks the result:

  sorted_unique          the sorted unique non-empty lines of the source, one per line
  column_of:COLUMN       the cells of one CSV column of the source (its header, exact or else case-folded), in order
  rows_as_json           the CSV rows of the source as a JSON list of objects keyed by its header
  counted:WORD           the number of lines of the source that contain WORD
  ini_value:SECTION:KEY:VALUE   the source (an INI file) with KEY under [SECTION] set to VALUE, nothing else changed

`parse_content` reads the reference; `content_said` says whether every word occurs in the objective as the mirrored
relation's argument must (`verify.relate`: WORD as written, the others case-folded, a column also as its plural);
`produce(transform, words, text)` gives the content, or None when the source does not have the form the transform
reads or the result is one the relation could not confirm (a ragged CSV, a cell holding a line break, a last cell that
is empty, an INI file whose other settings would change). A word is 1-64 letters, digits or `_.@+-` (no `:`, no
space). The caller reads the source (loop.derive_content: an authority-decided read; trials: the trial's own copy),
refuses a source over MAX_SOURCE bytes, not UTF-8, or whose text carries an injection flag, and never writes more than
MAX_OUTPUT bytes. The model's own text cannot reach the result: only the source's bytes, the transform and the
objective's words do.

A typed task (typed.py) writes text of its own. At its end `Loop.derived_write` compares the bytes with `produce` for the
relation its goal states and keeps the write as derived content when they are equal (CONTINUAL L17), so that a skill can be
learned from it. `asks_only(transform, said)` can only keep it from being so: ordinary tasks can end verified with a part
of the request undone, so the request, its values masked (skills.masked), must be one of the sentences of ASKED, each of
which asks for the transform and nothing else. English only; any other sentence is not learned from.
"""
from __future__ import annotations

import configparser
import csv
import io
import json
import posixpath
import re

from .vocab import DERIVED_CONTENT, DERIVED_CONTENT_ARGS, DERIVED_TAKES_WORD, DERIVED_TRANSFORMS

MAX_REF = 64
WORD = re.compile(r"[A-Za-z0-9_-]{1,32}")
_LEADS = re.compile(r"[A-Za-z0-9]")
_DATE = re.compile(r"(?<![0-9])((?:19|20)[0-9]{2})[-_.]?(0[1-9]|1[0-2])[-_.]?(0[1-9]|[12][0-9]|3[01])(?![0-9])")
_SLOT = re.compile(r"\{[A-Za-z_][A-Za-z0-9_]{0,31}\}")         # a skill's parameter placeholder (predicates)
MAX_CONTENT_REF = 240
CONTENT_WORD = re.compile(r"[A-Za-z0-9_.@+-]{1,64}")
MAX_SOURCE = 1 << 20                  # verify.READ_TEXT_MAX: a source larger than the read-back reads is refused
MAX_OUTPUT = 1 << 20                  # the same cap for what is written: the read-back can still check it


def parse(ref, *, template: bool = False) -> tuple[str, str | None] | None:
    """(transform, word or None) of a derived reference, or None when it is not one of the closed forms. `template`:
    the word may be a skill's parameter placeholder (a skill body; bound before use)."""
    if not isinstance(ref, str) or not 0 < len(ref) <= MAX_REF:
        return None
    transform, sep, word = ref.partition(":")
    if transform not in DERIVED_TRANSFORMS:
        return None
    if transform not in DERIVED_TAKES_WORD:
        return (transform, None) if not sep else None
    if template and sep and _SLOT.fullmatch(word):
        return transform, word
    if transform == "swap_extension":
        word = word.removeprefix(".")
    if transform != "suffix" and not _LEADS.match(word):
        return None                     # a name never starts with `-` or `_` because of a word (an option's look)
    return (transform, word) if sep and WORD.fullmatch(word) else None


def parse_content(ref, *, template: bool = False) -> tuple[str, tuple[str, ...]] | None:
    """(transform, words) of a derived CONTENT reference (module doc), or None. `template` as `parse`'s."""
    if not isinstance(ref, str) or not 0 < len(ref) <= MAX_CONTENT_REF:
        return None
    transform, *words = ref.split(":")
    if transform not in DERIVED_CONTENT or len(words) != len(DERIVED_CONTENT_ARGS.get(transform, ())):
        return None
    if not all(CONTENT_WORD.fullmatch(w) or (template and _SLOT.fullmatch(w)) for w in words):
        return None
    return transform, tuple(words)


def _bounded(needle: str, haystack: str, *, fold: bool) -> bool:
    """verify._bounded's rule: `needle` occurs in `haystack` (whitespace collapsed) with no letter or digit beside it."""
    a, b = " ".join(needle.split()), " ".join((haystack or "").split())
    if fold:
        a, b = a.casefold(), b.casefold()
    return bool(a) and re.search(rf"(?<![^\W_]){re.escape(a)}(?![^\W_])", b) is not None


def content_said(transform: str, words, objective: str) -> bool:
    """Whether every word of a content reference occurs in the objective as verify.relate asks of the mirrored
    relation's argument (module doc)."""
    for arg, word in zip(DERIVED_CONTENT_ARGS.get(transform, ()), words):
        fold = arg != "word"
        if not (_bounded(word, objective, fold=fold) or (arg == "column" and _bounded(word + "s", objective,
                                                                                         fold=True))):
            return False
    return True


def _lines(text: str) -> list:
    return [line.rstrip("\r") for line in text.replace("\r\n", "\n").split("\n")]


def _rows(text: str):
    """(header, rows) of a CSV text, or None with no header or a ragged row."""
    try:
        reader = csv.DictReader(io.StringIO(text))
        rows = list(reader)
    except csv.Error:
        return None
    if not reader.fieldnames or any(None in r or any(v is None for v in r.values()) for r in rows):
        return None
    return list(reader.fieldnames), rows


def _ini(text: str):
    parser = configparser.ConfigParser(interpolation=None)
    try:
        parser.read_string(text)
    except (configparser.Error, ValueError):
        return None
    return {(s, k): v for s in parser.sections() for k, v in parser.items(s, raw=True)}


_SECTION = re.compile(r"\s*\[([^\]]+)\]\s*")
_KEY = re.compile(r"([^=:\s][^=:]*?)\s*[=:]")


def _set_ini(text: str, section: str, key: str, value: str) -> str | None:
    was = _ini(text)
    if was is None or section == configparser.DEFAULTSECT:
        return None
    lines, current, done, last = text.replace("\r\n", "\n").split("\n"), None, False, None
    for n, line in enumerate(lines):
        head = _SECTION.fullmatch(line)
        if head is not None:
            current = head.group(1)
            if current == section:
                last = n
            continue
        if current != section:
            continue
        if line.strip():
            last = n
        found = _KEY.match(line)
        if not done and found is not None and not line[:1].isspace() and found.group(1).strip().lower() == key.lower():
            lines[n], done = f"{key} = {value}", True
    if not done and last is not None:
        lines.insert(last + 1, f"{key} = {value}")
    elif not done:
        while lines and lines[-1] == "":
            lines.pop()
        lines += ([""] if lines else []) + [f"[{section}]", f"{key} = {value}"]
    out = "\n".join(lines)
    out = out if out.endswith("\n") else out + "\n"
    now = _ini(out)                      # what the relation will check: the key set, every other setting as it was
    want = (section, key.lower())
    if now is None or now.get(want) != value or {k: v for k, v in now.items() if k != want} != \
            {k: v for k, v in was.items() if k != want}:
        return None
    return out


def produce(transform: str, words, text: str) -> str | None:
    """The content of a derived write (module doc), or None."""
    if transform not in DERIVED_CONTENT or not isinstance(text, str):
        return None
    if transform == "sorted_unique":
        kept = sorted({line for line in _lines(text) if line.strip()})
        return "\n".join(kept) + ("\n" if kept else "")
    if transform == "counted":
        return f"{sum(1 for line in _lines(text) if words[0] in line)}\n"
    if transform == "ini_value":
        return _set_ini(text, *words)
    found = _rows(text)
    if found is None:
        return None
    header, rows = found
    if transform == "rows_as_json":
        return json.dumps(rows, indent=1, ensure_ascii=False) + "\n"
    columns = [h for h in header if h == words[0]] or [h for h in header if h.casefold() == words[0].casefold()]
    if len(columns) != 1:
        return None
    cells = [r[columns[0]].strip() for r in rows]
    if any("\n" in c or "\r" in c for c in cells) or (cells and cells[-1] == ""):
        return None                      # the relation reads lines: a break inside a cell or a last empty one
    return "\n".join(cells) + ("\n" if cells else "")


_WORDS = {"put": "(?:write|save|put)", "into": "(?:into|to)", "of": "(?:of|from|in)",
          "that_contain": "(?:that contain|containing|with)", **{k: f"\x00{k}\x00" for k in (
              "path", "source", "column", "word", "section", "key", "value")}}
ASKED = {
    "sorted_unique": ("{put} the (?:sorted unique|unique sorted) lines {of} {source} {into} {path}",
                      "sort the unique lines {of} {source} {into} {path}",
                      "sort the lines {of} {source} {into} {path} and (?:remove|drop) (?:the )?duplicates"),
    "column_of": ("(?:extract|{put}) the {column} (?:column|values|addresses) {of} {source} {into} {path}",),
    "rows_as_json": ("{put} the rows {of} {source} as json {into} {path}",
                     "(?:turn|convert) the rows {of} {source} (?:into|to) json in {path}"),
    "counted": ("count the lines {that_contain} {word} in {source} and {put} the (?:number|count) {into} {path}",
                "count the lines {of} {source} {that_contain} {word} and {put} the (?:number|count) {into} {path}",
                "{put} the number of lines {that_contain} {word} in {source} {into} {path}",
                "{put} the number of lines {of} {source} {that_contain} {word} {into} {path}"),
    "ini_value": (r"set {key} in the \[?{section}\]? section of {path} to {value}",
                  r"set {key} (?:in|under) \[?{section}\]? (?:in|of) {path} to {value}"),
}
_ASKED = {name: re.compile("(?:please )?(?:" + "|".join(s.format(**_WORDS) for s in sentences) + ")", re.IGNORECASE)
          for name, sentences in ASKED.items()}


def asks_only(transform: str, said: str | None) -> bool:
    """Whether a request, its values masked by the relation's argument names (None: it cannot be), asks for this transform
    and nothing else (module doc)."""
    return said is not None and _ASKED[transform].fullmatch(said) is not None


def in_objective(word: str, objective: str) -> bool:
    """Whether `word` occurs in the objective as it is written, not inside a longer word or number."""
    return re.search(rf"(?<![A-Za-z0-9]){re.escape(word)}(?![A-Za-z0-9])", objective or "") is not None


def derive(ref, name, objective: str) -> str | None:
    """The new relative path for the entity named `name` (module doc), or None."""
    found = parse(ref)
    if found is None or not isinstance(name, str) or not name or name.startswith("/") or "\x00" in name:
        return None
    transform, word = found
    if word is not None and not in_objective(word, objective):
        return None
    folder, base = posixpath.split(name)
    if base in ("", ".", ".."):
        return None
    stem, dot, extension = base.rpartition(".")
    if not stem:                                     # no extension (or a name that starts with its only dot)
        stem, dot, extension = base, "", ""
    if transform == "month_folder":
        date = _DATE.search(base)
        return posixpath.join(folder, f"{date.group(1)}-{date.group(2)}", base) if date else None
    new = {"swap_extension": f"{stem}.{word}", "stem": stem, "lowercase": base.lower(), "prefix": f"{word}{base}",
           "suffix": f"{stem}{word}{dot}{extension}"}[transform]
    if new == base or new in (".", ".."):
        return None
    return posixpath.join(folder, new)


__all__ = ["ASKED", "CONTENT_WORD", "MAX_CONTENT_REF", "MAX_OUTPUT", "MAX_REF", "MAX_SOURCE", "WORD", "asks_only",
           "content_said", "derive", "in_objective", "parse", "parse_content", "produce"]
