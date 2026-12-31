"""What a request says of the allowed folder itself: which of its words and paths mean the folder, and which a thing of
the same name inside it. Pure: no file is opened here; the caller gives the folder's listing.

The people who ask write "in the garden folder", and a model then writes `garden/plan.txt` for a file directly in the
allowed folder `garden`, which every reader of a path takes for `garden/garden/plan.txt`. `read` decides once, from the
request's words and the first look's listing and before anything is done, what the name means; `Placed.at` reads each
path a model writes by that decision, and `Placed.doubts` keeps a result whose place is not certain from being
"checked".
"""

from __future__ import annotations

from dataclasses import dataclass
import posixpath
import re

from . import intent

# names that are ordinary words of a sentence as well: a folder so named is meant only where the sentence uses it as one
ORDINARY = frozenset("""a an the this that these those it its i me my we us our you your he his she her they them their
one two three four five six seven eight nine ten first second last next all any both each every some none no not
in on at to of for from by with up down out off as is are was be do go so if or and but new old other same more""".split())
PATH_KEYS = ("path", "from", "to", "source", "folder")
WHOLE_PATH = "write each path as it is inside the place, without the place's own name before it"
_EDGE = ".,;:!?)]}"
_FOLDER = r"(?:folder|directory)"
_THE = r"(?:the|my|our|your)"
_NOT_IN_NAME = r"(?<![\w./~-])"
_NAME_ENDS = r"(?![\w-]|\.\w)"
_CLAUSE_ENDS = r"(?=\s*(?:$|[,;:!?)]|\.(?:\s|$))|\s+(?:to|and|then|into|as|from|with|by|but)(?!\w))"
_ELSEWHERE = re.compile(r"(?<![\w:/.~-])(?:~/[^\s'\"<>]+|/[\w.-]+/[^\s'\"<>]*)")


def _mentions(name: str) -> re.Pattern:
    """Where a sentence uses `name` as the name of a folder it speaks of: "folder N", "the N folder", "in N", "N/x"."""
    n, plain = re.escape(name), name.casefold() in ORDINARY
    return re.compile(
        rf"{_NOT_IN_NAME}(?:{_FOLDER}\s+{n}{_NAME_ENDS}|{_THE}\s+{_FOLDER}\s+(?:named|called)\s+{n}{_NAME_ENDS}"
        rf"|{_THE}\s+{n}\s+{_FOLDER}(?!\w)|(?:in|into|inside|within|under|from|to)\s+"
        + (rf"{n}{_NAME_ENDS}{_CLAUSE_ENDS}" if plain else rf"(?:{_THE}\s+)?{n}{_NAME_ENDS}") + rf"|{n}/)",
        re.IGNORECASE)


def _asks_for(name: str, text: str) -> bool:
    """Whether the request asks for a new thing called `name`: "a folder called N", "a new folder N", "make the folders
    M and N", "call it N", "rename x to N"; never "in the folder called N"."""
    inner = r"(?:(?!\s(?:in|into|inside|within|under)\s)[^.;!?\n]){0,200}?"
    return re.search(
        rf"(?<!\w)(?:(?<!the folder )(?<!the directory )(?:named|called|titled)|(?:call|name)\s+it"
        rf"|(?:a|an|another|new)\s+{_FOLDER}|sub-?folder|rename\s(?:(?!\sto\s)[^,;!?\n]){{0,200}}\sto"
        rf"|(?:make|create|add)\s{inner}(?:folders?|director(?:y|ies))\b{inner})\s+[\"'\u201c\u2018]?"
        rf"{re.escape(name)}(?![\w/-]|\.\w)", text, re.IGNORECASE) is not None


def names_place(name: str, objective: str) -> bool:
    """Whether the request names the folder `name`: as a whole word, or, when the name is an ordinary word too ("a",
    "one"), only where the sentence uses it as a folder's name ("folder a", "the one folder", "in a.")."""
    if name.casefold() in ORDINARY:
        return _mentions(name).search(objective) is not None
    return intent._whole_word(name, objective)


@dataclass(frozen=True)
class Placed:
    """`read`'s decision. `words`: the request with each path it writes inside the folder made relative to it; `how`:
    what the name means (`read`); `sure`: in `inner`, that no other place is spoken of; `held`: the listed paths whose
    last part is the name; `rewritten`: the new forms of the paths `words` changed; `outside`: the absolute paths the
    request names outside the folder."""
    name: str
    words: str
    how: str                    # "place" | "inner" | "unsaid" | "unclear"
    sure: bool = True
    held: frozenset = frozenset()
    rewritten: tuple = ()
    outside: tuple = ()

    def _is(self, part: str) -> bool:
        return part.casefold() == self.name.casefold()

    def _known(self, path: str) -> bool:
        """No part of `path` is the name, or each that is one is a folder the first look listed."""
        parts = path.split("/")
        return all(not self._is(p) or "/".join(parts[:i + 1]) in self.held for i, p in enumerate(parts))

    def at(self, path: str, *, looks: bool = False) -> str | None:
        """The path relative to the folder that `path` (normalised, relative, without "..") means, or None when that
        cannot be told. Only a leading part is ever taken off, so the result never leaves the folder.

        - `place`: one leading part that is the folder's own name is taken off ("garden/plan.txt" is "plan.txt",
          "garden" is "."); a path that still begins with the name, or holds it where the first look listed no such
          folder, is None.
        - `inner`: "garden/garden/x" is "garden/x"; every other path is as written.
        - `unsaid`, `unclear`: a path that begins with the name is None, except for a look (`looks`), which is as
          written; every other path is as written."""
        parts = path.split("/")
        if self.how == "place":
            if self._is(parts[0]):
                parts = parts[1:]
            rest = "/".join(parts) or "."
            return rest if not self._is(rest.split("/")[0]) and self._known(rest) else None
        if self.how == "inner":
            twice = len(parts) > 1 and self._is(parts[0]) and self._is(parts[1])
            return "/".join(parts[1:]) if twice else path
        return path if looks or not self._is(parts[0]) else None

    def goal(self, pred, inside):
        """One proposed check with its paths read by `at` (before the grammar reads it, which knows no absolute path);
        an absolute path is made relative by `inside` (None outside the folder) and means exactly what it says; a
        path `at` cannot tell stays as written, for `fault`. A move or copy to the folder itself keeps the name."""
        if not isinstance(pred, dict):
            return pred
        out = dict(pred)
        for key in PATH_KEYS:
            value = out.get(key)
            if not isinstance(value, str) or not value.strip() or ".." in value.split("/"):
                continue
            path = value.strip()
            out[key] = (inside(path) if path.startswith("/") else self.at(posixpath.normpath(path))) or value
        if out.get("p") in ("moved", "copied") and out.get("to") == "." and isinstance(out.get("from"), str):
            out["to"] = posixpath.basename(out["from"])
        return out

    def fault(self, pred: dict) -> str | None:
        """Why a check (`goal` applied) is refused: a path whose place cannot be told, or a text that is one of the
        paths `words` rewrote (the request writes it otherwise)."""
        for key, value in pred.items():
            if not isinstance(value, str) or key == "p":
                continue
            if key in PATH_KEYS:
                if self._doubtful(value):
                    return WHOLE_PATH
            elif any(re.search(rf"(?<!\w){re.escape(r)}(?!\w)", value) for r in self.rewritten):
                return "the request writes that text as a longer path"
        return None

    def _doubtful(self, path: str) -> bool:
        first, _, rest = posixpath.normpath(path).partition("/")
        if self.how == "place":
            return self._is(first) or not self._known(posixpath.normpath(path))
        return self._is(first) and (bool(rest) and not self.sure if self.how == "inner" else True)

    def doubts(self, passed, listing: dict | None) -> list[str]:
        """The parts of a result that hold (`passed`: goal predicates) and are still not "checked", because the place
        they were read in is not certainly the one the request names: a path `_doubtful` says; a folder a result lies
        in that the request speaks of as one that is there ("in the kitchen folder") while the first look (`listing`)
        shows none and the request asks for no new one of that name, so the task made it here (a bare destination,
        "move x into kitchen", may be a folder to make and is no such words); and each absolute path the request names
        outside the folder that is no value of a check."""
        paths = {g[k] for g in passed for k in PATH_KEYS if isinstance(g.get(k), str)}
        values = [str(v) for g in passed for k, v in g.items() if k not in PATH_KEYS and k != "p"]
        results = {g.get("to") or g.get("path") for g in passed if g["p"] != "file_absent"}
        within = {posixpath.dirname(p) for p in results if isinstance(p, str)} - {""}
        made = {"/".join(p.split("/")[:k]) for p in within for k in range(1, len(p.split("/")) + 1)} - set(listing or {})
        text = intent.unquoted(self.words)

        def taken_as_there(m) -> bool:
            bare = re.match(r"(?:into|to)\s", m.group(0), re.IGNORECASE) and \
                not re.match(rf"\s+{_FOLDER}(?!\w)", text[m.end():], re.IGNORECASE)
            return not m.group(0).endswith("/") and not bare

        made = {n for n in (p.rsplit("/", 1)[-1] for p in made if listing is not None and not self._is(p))
                if any(taken_as_there(m) for m in _mentions(n).finditer(text)) and not _asks_for(n, self.words)}
        return [f"whether {p} is in the folder meant" for p in sorted(paths) if self._doubtful(p)] + \
            [f"whether the folder {n}, which was not there, is the one meant" for n in sorted(made)] + \
            [p for p in self.outside if not any(p in v for v in values)]


def read(objective: str, name: str, roots, listing: dict | None, *, there: bool = False) -> Placed:
    """What the folder's own `name` means in the request. `roots`: the ways its absolute path may be written; `listing`:
    the first look's paths; `there`: an entry of that name is directly in the folder. The rule:

    1. An absolute path of the request inside the folder is that place in it, whatever else is there: `/x/garden/a.txt`
       is `a.txt`, `/x/garden` the folder itself, `/x/garden/garden/a.txt` is `garden/a.txt`. Quoted text is never
       touched, nor a path with "..".
    2. The words mean something called the same INSIDE the folder (`inner`) when they write `garden/garden`, ask for a
       new thing of that name ("a folder called garden", "a new folder garden", "rename x to garden") or name one in the
       other ("the garden folder in garden").
    3. Otherwise, when nothing of that name is in the folder (directly, or in a folder the request also names), or the
       request names the folder only by its absolute path, the name is the folder itself (`place`), and a path that
       begins with it repeats the folder's own name.
    4. Otherwise something of that name is there and the words do not say which is meant: `unclear` when they speak of a
       folder of that name (the task asks and does nothing), `unsaid` when they do not (a change to a path that begins
       with the name is refused). The same (`unclear`) when a `garden/garden` is inside the folder and the words say
       the name other than in an absolute path.

    What cannot be told is never guessed: `Placed.at` answers None and `Placed.doubts` keeps the result unchecked."""
    n = name.casefold()
    listing = listing or {}
    held = frozenset(k for k in listing if k.rsplit("/", 1)[-1].casefold() == n)
    rewritten, state = [], {"literal": False, "whole": False}
    quoted = [m.span() for m in intent._QUOTED.finditer(objective)]

    def outside_quotes(m) -> bool:
        return not any(a <= m.start() < b for a, b in quoted)

    def inside(m, to_words: bool) -> str:
        """An absolute path in the folder, as `words` writes it (`to_words`) or, for the counting of mentions, not."""
        if not outside_quotes(m) or ".." in m.group(1).split("/"):
            return m.group(0)
        said = m.group(1).rstrip(_EDGE)
        tail, rest = m.group(1)[len(said):], posixpath.normpath(said.lstrip("/")) if said.strip("/") else ""
        if to_words:
            state["whole"] = True
            state["literal"] |= rest.split("/")[0].casefold() == n
            rewritten.append(rest or name)
        return ((rest or name) if to_words else "it") + tail

    words = bare = objective
    for root in sorted({r.rstrip("/") for r in roots if r and r.strip("/")}, key=len, reverse=True):
        rx = re.compile(r"(?<![\w:/.~-])" + re.escape(root) + r"((?:/[^\s'\"<>]*)?)(?![\w-]|\.\w)")
        if rx.search(words) and any(outside_quotes(m) for m in rx.finditer(words)):
            words, bare = rx.sub(lambda m: inside(m, True), words), rx.sub(lambda m: inside(m, False), bare)
            quoted = [m.span() for m in intent._QUOTED.finditer(words)]
    said = intent.unquoted(bare)                # `_mentions` and the rest read the request without its quoted parts
    nm = re.escape(name)
    count = len(_mentions(name).findall(said))
    twice = re.search(rf"{_NOT_IN_NAME}{nm}/{nm}(?![\w-]|\.\w)", said, re.IGNORECASE) is not None
    nested = re.search(rf"{_NOT_IN_NAME}{nm}(?:\s+{_FOLDER})?\s+(?:(?:that|which)\s+is\s+)?(?:in|inside|within|under)\s+"
                       rf"(?:{_THE}\s+)?(?:{_FOLDER}\s+)?{nm}{_NAME_ENDS}", said, re.IGNORECASE) is not None
    asked = _asks_for(name, bare)
    top = there or n in {k.casefold() for k in listing}
    tokens = intent.path_tokens(words)
    exists = top or any("/" in k and all(p in tokens for p in k.split("/")[:-1]) for k in held)
    deep = any([p.casefold() for p in k.split("/")] == [n, n] for k in held)
    inner = state["literal"] or twice or nested or asked
    if deep and (count or twice or nested or asked):
        how = "unclear"
    elif inner:
        how = "inner"
    elif not exists or (state["whole"] and not count):
        how = "place"
    else:
        how = "unclear" if count else "unsaid"
    if how == "place" or twice and how == "inner":      # a path the request writes with the folder's own name first
        spans = [m.span() for m in intent._QUOTED.finditer(words)]

        def named(m) -> str:
            if any(a <= m.start() < b for a, b in spans) or ".." in m.group(1).split("/"):
                return m.group(0)
            rewritten.append(m.group(1).rstrip(_EDGE) or name)
            return m.group(1) if m.group(1).strip("/" + _EDGE) else name + m.group(1)

        words = re.sub(rf"{_NOT_IN_NAME}{nm}/" + (rf"(?={nm}(?![\w-]|\.\w))" if how == "inner" else "") + r"([^\s'\"<>]*)",
                       named, words, flags=re.IGNORECASE)
    outside = tuple(m.group(0).rstrip(_EDGE) for m in _ELSEWHERE.finditer(intent.unquoted(words)))
    return Placed(name, words, how, not count or (nested and count <= 2 and not asked) or (twice and count <= 1), held,
                  tuple(rewritten), outside)


__all__ = ["ORDINARY", "PATH_KEYS", "Placed", "WHOLE_PATH", "names_place", "read"]
