"""What a request says of the allowed folder itself: which of its words and paths mean the folder, and which a thing of
the same name inside it. Pure: no file is opened here; the caller gives the folder's listing.

The people who ask write "in the garden folder", and a model then writes `garden/plan.txt` for a file directly in the
allowed folder `garden`, which every reader of a path takes for `garden/garden/plan.txt`. `read` decides once, from the
request's words and the first look's listing and before anything is done, what the name means; `Placed.at` reads each
path a model writes by that decision. `Placed.doubts` is apart from both: it lets a result be "checked" only when the
request holds positive evidence for its place, whatever was corrected before.
"""

from __future__ import annotations

from dataclasses import dataclass
import posixpath
import re
import unicodedata

from . import intent, verify

# names that are ordinary words of a sentence as well: such a word followed by another word ("a folder", "one line") is
# no mention of a folder of that name
ORDINARY = frozenset("""a an the this that these those it its i me my we us our you your he his she her they them their
one two three four five six seven eight nine ten first second last next all any both each every some none no not
in on at to of for from by with up down out off as is are was be do go so if or and but new old other same
more""".split())
PATH_KEYS = ("path", "from", "to", "source", "folder")
WHOLE_PATH = "write each path as it is inside the place, without the place's own name before it"
HERE = "<>"                     # the place itself in `Placed.said`: never a word, a path token or a file's name
_EDGE = ".,;:!?)]}"
_FOLDER = r"(?:folder|directory)"
_THE = r"(?:the|my|our|your)"
_IN = r"(?:in|inside|into|within|under|to|from|of)"
_Q = "[\"'\u201c\u201d\u2018\u2019`]?"
_LIST = r"(?:[^\s,;]+(?:\s*,\s*(?:and\s+)?|\s+and\s+)){0,20}"
# where a folder's name ends: the clause does, or a word follows that is no part of a name ("garden tools" is another)
_ENDS = (r"(?=[\"'\u201d\u2019`)]*(?:\s*(?:$|[,;:!?)<]|\.(?:\s|$))|\s+(?:in|inside|into|within|under|at|on|to|from|and|then"
         r"|or|but|with|by|for|as|that|which|where|when|if|while|so|there|here|please|now|again|today|too|first|also"
         r"|called|named|titled|is|make|create|write|rename|move|delete|remove|put|add|save|append|sort|open|read|erase"
         r"|have|has|had|do|does|did|hold|holds|contain|contains|\w+ly)(?!\w)))")
# what stands before "called N" when a new thing is asked for: "a folder called", "make the two folders called"; never
# "my existing folder called", "in the place that is called"
_NEW = r"(?<!my\s)(?<!our\s)(?<!your\s)new"         # "my new folder" is one that is there
_PLAIN = (r"(?:(?!(?:in|inside|into|within|under|to|from|of|at|on|my|our|your|this|that|which|is|are|existing|called|named"
          r"|titled)(?!\w))[\w'-]+\s+){0,5}")
_NEW_ONE = re.compile(rf"(?<!\w)(?:(?:a|an|another|one)\s+{_PLAIN}|{_NEW}\s+{_PLAIN}|(?:make|create|add)\s+"
                      rf"{_PLAIN})$")
_ELSEWHERE = re.compile(r"(?<![\w:/.~-])(?:~/[^\s'\"<>]+|/[\w.-]+/[^\s'\"<>]*)")


def _same(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _own_words(text: str, name: str) -> str:
    """The request without its quoted parts (data), except one that holds nothing but `name`."""
    return intent._QUOTED.sub(lambda m: m.group(0) if _same(m.group(0).strip("\"'\u201c\u201d\u2018\u2019` ")) == name
                              else " ", text)


def mentions(name: str, text: str) -> list[str]:
    """How the request uses `name`, one word per place it stands as a whole word (letter case and Unicode form aside):

    - `asked`: as the name of a new thing: "called N" only after a, an, another, new or as what make, create or add makes
      ("a folder called N", never "my existing folder called N"), "a new folder N", "a new N folder" (not when N is an
      ordinary word: "a new folder"), "create the N folder", "the folders M and N" after make, "call it N", "rename x to N";
    - `nested`: each N of "in the N folder in N";
    - `twice`: a path that begins with `N/N`; `path`: one that begins with `N/`; `inside`: N further on in a relative
      path ("shed/N");
    - `bare`: "to N", "into the N", without the word folder; `place`: "in/inside/within/under/from/of [the] N", "[the]
      N folder", "folder N", "the folder called N", where the name ends there;
    - `unknown`: anything else ("for the N", "at N", "N tools", "N's").

    A name that is an ordinary word (ORDINARY) and is followed by another word is no mention unless one of the forms
    above holds."""
    name = _same(name)
    text = _own_words(_same(text), name)
    n = r"\s+".join(re.escape(part) for part in name.split()) or re.escape(name)
    one = rf"{_Q}(?P<n>{n}){_Q}"
    forms = (
        ("nested", rf"(?<!\w)(?:in|inside|into|within|to|from)\s+(?:{_THE}\s+)?(?:{_FOLDER}\s+(?P<n>{n})|(?P<m>{n})\s+"
                   rf"{_FOLDER})\s+(?:(?:that|which)\s+is\s+)?(?:in|inside|within|under)\s+(?:{_THE}\s+)?(?:{_FOLDER}\s+)?"
                   rf"(?P<o>{n})(?:\s+{_FOLDER}(?!\w)|{_ENDS})"),
        ("asked", rf"(?<!\w)(?:call|name)\s+(?:it|this|that)\s+{one}{_ENDS}"),
        ("asked", rf"(?<!\w)(?P<called>named|called|titled)\s+{_LIST}{one}{_ENDS}"),
        ("place", rf"(?<!\w)(?:{_FOLDER}|place)\s+(?:(?:that|which)\s+is\s+)?(?:named|called)\s+{one}{_ENDS}"),
        ("asked", rf"(?<!\w)(?:(?:a|an|another|{_NEW})\s+(?:new\s+|empty\s+)?(?:sub-?)?{_FOLDER}|sub-?{_FOLDER})\s+{one}{_ENDS}"),
        *([] if name in ORDINARY else [       # "a new folder" asks for no folder named `new`
            ("asked", rf"(?<!\w)(?:a|an|another|(?<!the\s){_NEW})\s+(?:new\s+|empty\s+)?{one}\s+{_FOLDER}(?!\w)"),
            ("asked", rf"(?<!\w)(?:make|create)\s+(?:(?:the|my|our)\s+)?(?:new\s+)?{one}\s+{_FOLDER}(?!\w)")]),
        ("asked", rf"(?<!\w)(?:make|create|add)\s+(?:(?:the|two|three|new)\s+){{0,3}}(?:folders?|director(?:y|ies))\s+"
                  rf"{_LIST}{one}{_ENDS}"),
        ("asked", rf"(?<!\w)rename\s(?:(?!\sto\s)[^,;!?\n]){{0,200}}\sto\s+{one}{_ENDS}"),
        ("place", rf"(?<!\w)(?:{_THE}|{_IN})\s+{one}\s+{_FOLDER}(?!\w)"),
        ("place", rf"(?<!\w){_FOLDER}\s+{one}{_ENDS}"),
        ("bare", rf"(?<!\w)(?:to|into)\s+(?:{_THE}\s+)?{one}{_ENDS}"),
        ("place", rf"(?<!\w){_IN}\s+(?:{_THE}\s+)?{one}{_ENDS}"))
    kinds: dict = {}
    for kind, form in forms:
        for m in re.finditer(form, text):
            if "called" in m.groupdict() and _NEW_ONE.search(
                    text[max(0, m.start("called") - 160):m.start("called")]) is None:
                continue
            for group in ("n", "m", "o") if kind == "nested" else ("n",):
                if m.group(group) is not None:
                    kinds.setdefault(m.start(group), kind)
    out = []
    for m in re.finditer(rf"(?<![\w-]){n}(?![\w-]|\.\w)", text):
        before, after = re.search(r"[^\s\"'<>]*$", text[:m.start()]).group(0).lstrip("([{"), text[m.end():]
        if before.endswith("."):
            continue                                    # ".garden", "my.garden": another name
        if before.endswith("/"):
            parts = before.rstrip("/").split("/")
            if parts == [name]:
                continue                                # the second of `N/N`, told with the first
            out.append("unknown" if any(p in ("", ".", "..", "~") for p in parts) else "inside")
        elif after.startswith("/"):
            out.append("twice" if re.match(rf"/+{n}(?![\w-]|\.\w)", after) else "path")
        elif m.start() in kinds:
            out.append(kinds[m.start()])
        elif name not in ORDINARY or re.match(r"\s+\w", after) is None or re.match(_ENDS, after):
            out.append("unknown")
    return out


def names_place(name: str, objective: str) -> bool:
    """Whether the request may name the folder `name`: as a whole word, or, when the name is an ordinary word too ("a",
    "one"), as any of `mentions`."""
    return bool(mentions(name, objective)) if _same(name) in ORDINARY else intent._whole_word(name, objective)


@dataclass(frozen=True)
class Place:
    """One place `places` found. `names`: what it may be called, the last as `shown`, the others with
    words beside it; `shown`: as the request writes it; `strong`: said with the word folder, or a path a file is said to
    be in; `source`: a path said after from, to or into (in a text to be written it is as often a value)."""
    names: tuple
    shown: str
    strong: bool = False
    source: bool = False


_BESIDE = re.compile(r"(?<!\w)(beside|next\s+to|outside(?:\s+of)?|out\s+of)\s+(?:(?:the|my|our|your)\s+)?")
_BEFORE = frozenset("in inside into within under to from of at on".split())
_DEFINITE = frozenset("the my our your this that".split())
_STOP = _BEFORE | _DEFINITE | frozenset("""a an another each every any no its their his her one some both all which what
and or then but with by for as called named is are""".split())
_GENERIC = frozenset("same current existing whole entire allowed granted own new".split())
# a word after "the folder" that is no name of it ("leave the folder alone", "in the folder structure")
_NO_NAME = frozenset("""alone untouched unchanged afterwards instead only together itself themselves each structure tree
list name names path i we you he she they""".split())
_KINDS = ("files|folders|directories|documents|docs|items|records|entries|contacts|tickets|things|tasks|lists|bookings"
          "|events|pages|forms")
_ONE_KIND = "file|document|doc|item|record|entry|contact|ticket|thing|task|list|booking|event|page|form"
_LAST = _EDGE + "\u201d\u2019`"


def _plain(token: str) -> str:
    """A path as it stands in a sentence, without the sentence's own end: "~/a." is "~/a", "..." is ".."."""
    if re.search(r"\w", token):
        return token.rstrip(_LAST)
    token = token.rstrip(",;:!?)]}\u201d\u2019`")
    return token[:-1] if len(token) > 1 and token.endswith(".") and token not in ("..", "/.") else token


def places(said: str, name: str) -> list[Place]:
    """Every place the request names, the folder itself included: "in [the/my] X folder", "[the] folder [called] X", a
    path after in, from, to ("~", "..", "docs/old", "/mnt/x"), and a bare word there that another reader takes for
    nothing ("in Documents", "in tasks", or a word of the folder's own stem: "in gardens"). Quoted text is data unless
    it is the X. In the text after "saying" only a place right after a file's name is `strong`."""
    text, held = unicodedata.normalize("NFC", said), []

    def mask(m) -> str:
        held.append(m.group(0).strip("\"'\u201c\u201d\u2018\u2019` "))
        return f"\x02{len(held) - 1}\x02"
    text = intent._QUOTED.sub(mask, text)

    def real(word: str) -> str:
        return re.sub("\x02(\\d+)\x02", lambda m: held[int(m.group(1))], word)
    data = [m.span() for m in intent._SAYS.finditer(text)]

    def owner(start: int) -> bool:
        return not any(a <= start < b for a, b in data) or re.search(r"\.\w{1,8}\s+$", text[:start]) is not None
    out = []
    for m in re.finditer(r"(?<![\w/-])(?:sub-?)?(?:folder|directory|(?P<many>folders|directories))(?![\w/-])", text,
                         re.IGNORECASE):
        clause = re.search(r"[^,;:!?()\n]*$", text[:m.start()])
        words = list(re.finditer(r"\S+", clause.group(0)))[-8:]
        k = len(words)
        while k and words[k - 1].group(0).casefold() not in _STOP:
            k -= 1
        stop = words[k - 1].group(0).casefold() if k else ""
        lead = words[k - 2].group(0).casefold() if k > 1 and stop in _DEFINITE else stop
        at = words[k - 2 if k > 1 and stop in _DEFINITE else k - 1].start() + clause.start() if k else m.start()
        x = [real(w.group(0)) for w in words[k:]]
        while x and x[0].casefold() in _GENERIC:
            x = x[1:]
        if stop and stop not in _BEFORE | _DEFINITE:
            continue                                        # "a new folder", "each folder", "its month folder"
        if not stop and x and intent._VERB_ANY.fullmatch(x[-1]):
            x = []                                          # "Rename folder shed"
        if x:
            if not k or stop not in _BEFORE | _DEFINITE:
                x = x[-1:]                                  # "Delete kitchen folder": the word before it
            wide = [real(w.group(0)) for w in words]
            names = tuple(dict.fromkeys([" ".join(wide[i:]) for i in range(len(wide) - len(x))] + [" ".join(x)]))
        else:
            after = text[m.end():]
            named = re.match(r"\s+(?:(?:that|which)\s+is\s+)?(?:named|called)\s+", after, re.IGNORECASE)
            rest = after[named.end():] if named else after
            got = re.match(rf"\s*((?:\x02\d+\x02|[^\s,;:!?()\x02]+)(?:\s+[^\s,;:!?()\x02]+){{0,{4 if named else 0}}}?)"
                           rf"{_ENDS}", rest, re.IGNORECASE)
            wide = [_plain(real(w)) for w in re.findall("\x02\\d+\x02|[^\\s,;:!?()\x02]+", rest)[:6]]
            if not wide or (wide[0].casefold() in ("after", "by", "like", "for", "as") if named else
                            got is None or wide[0].casefold() in _NO_NAME | _STOP
                            or re.match(rf"\s*(?:{_ENDS}|[,;:!?)])", after, re.IGNORECASE)):
                continue                                    # "in the folder", "folders named after the month"
            x = [_plain(real(got.group(1)))] if got is not None else wide[:1]
            names = tuple(dict.fromkeys([" ".join(wide[:i]) for i in range(len(wide), len(" ".join(x).split()), -1)] + x))
        out.append(Place(names, " ".join(x), lead in _BEFORE and m.group("many") is None and owner(at)))
    for m in re.finditer(rf"(?<![\w/-])(in|inside|within|under|from|to|into)\s+(?:{_THE}\s+)?"
                         rf"(\x02\d+\x02|[^\s,;\"'\x02]+)(?!\s+{_FOLDER})", text, re.IGNORECASE):
        token, prep = _plain(real(m.group(2))), m.group(1).casefold()
        if not token or re.search(r"\w\.\w{1,8}$", token) or token == HERE:
            continue                                        # a file, or the place itself
        after_file = re.search(r"\.\w{1,8}\s+$", text[:m.start()]) is not None or not text[:m.start()].strip()
        within = prep in ("in", "inside", "within", "under")
        if not re.search(r"\w", token):
            if not re.fullmatch(r"~/?|/\.?|\.{1,2}/?|(?:\.\./)+(?:\.\.)?", token):
                continue
            here = token in (".", "./")
            out.append(Place((token,), token, within and not here and owner(m.start()),
                             not within and not here and (prep == "from" or not token.startswith("/"))))
        elif token.startswith(("/", "~/", "../")):
            if within or prep == "from" or token.startswith("../"):
                out.append(Place((token,), token, within and owner(m.start()), not within))
        elif "/" in token and prep not in ("to", "into") and not re.fullmatch(r"[\d/]+", token):
            out.append(Place((token,), token, within and after_file, not within and after_file))
    count = len(name.split())
    stems = [verify._stem(w) for w in name.split()]
    for m in re.finditer(rf"(?<![\w/-])(?:in|inside|into|within|under|from|to)\s+(?:({_THE})\s+)?"
                         rf"(\x02\d+\x02|[^\W_][\w'-]*(?:\s+[\w'-]+){{{count - 1}}}){_ENDS}", text, re.IGNORECASE):
        word = real(m.group(2))
        if word != m.group(2) and re.fullmatch(_KINDS, word, re.IGNORECASE):
            out.append(Place((word,), word))
        if (_same(word) != _same(name) and [verify._stem(w) for w in word.split()] == stems
                and not (m.group(1) and re.fullmatch(_ONE_KIND, word, re.IGNORECASE))):
            out.append(Place((word,), word))
    for m in re.finditer(r"(?<![\w/-])(?:in|inside|into|within|under|from|to)\s+"
                         rf"(?:{_THE}\s+(?=(?:{_KINDS})(?!\w))|(?!\w+\s+{_FOLDER}))"
                         rf"({_KINDS}|{_ONE_KIND}){_ENDS}", text, re.IGNORECASE):
        out.append(Place((m.group(1),), m.group(1)))
    return out


@dataclass(frozen=True)
class Placed:
    """`read`'s decision. `said`: the request as the path gates read it: each path it writes inside the folder relative
    to it, and the folder's own whole path as HERE (a model, a digest and a check of written text read the request
    itself); `how`: what the name means (`read`); `sure`: every mention of the name is one `mentions` knows, and they
    agree; `inner`: the paths the request gives evidence for, in `inner`; `exact`: only `inner` itself, not what is in
    it; `held`: the listed paths whose last part is the name; `rewritten`: the new forms of the paths `said` changed;
    `outside`: the absolute paths the request names outside the folder."""
    name: str
    said: str
    how: str                    # "place" | "inner" | "unsaid" | "unclear"
    sure: bool = True
    inner: tuple = ()
    exact: bool = False
    held: frozenset = frozenset()
    rewritten: tuple = ()
    outside: tuple = ()

    def is_name(self, part: str) -> bool:
        return _same(part) == _same(self.name)

    def _written(self, path: str) -> bool:
        """The request writes `path`, or a path through it, in full."""
        return any("/" in t and (t.rstrip("/") == path or t.startswith(path + "/")) for t in intent.path_tokens(self.said))

    def _known(self, path: str) -> bool:
        """No part of `path` is the name, or each that is one is a folder the first look listed or the request writes."""
        parts = path.split("/")
        return all(not self.is_name(p) or "/".join(parts[:i + 1]) in self.held or self._written("/".join(parts[:i + 1]))
                   for i, p in enumerate(parts))

    def own_name(self, path: str) -> bool:
        """A path that begins with the folder's own name where the request means nothing of that name inside it: the
        request does not name it, though it says the word."""
        return self.how != "inner" and self.is_name(posixpath.normpath(path).split("/")[0])

    def at(self, path: str, *, looks: bool = False) -> str | None:
        """The path relative to the folder that `path` (normalised, relative, without "..") means, or None when that
        cannot be told. Only a leading part is ever taken off, so the result never leaves the folder.

        - `place`: one leading part that is the folder's own name is taken off ("garden/plan.txt" is "plan.txt",
          "garden" is "."); a path that still begins with the name, or holds it where neither the first look listed nor
          the request writes such a folder, is None.
        - `inner`: "garden/garden/x" is "garden/x"; every other path is as written.
        - `unsaid`, `unclear`: a path that begins with the name is None, except for a look (`looks`), which is as
          written; every other path is as written."""
        parts = path.split("/")
        if self.how == "place":
            if self.is_name(parts[0]):
                parts = parts[1:]
            rest = "/".join(parts) or "."
            return rest if not self.is_name(rest.split("/")[0]) and self._known(rest) else None
        if self.how == "inner":
            twice = len(parts) > 1 and self.is_name(parts[0]) and self.is_name(parts[1])
            return "/".join(parts[1:]) if twice else path
        return path if looks or not self.is_name(parts[0]) else None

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
        """Why a check (`goal` applied) is refused: a path that repeats the folder's own name where nothing of that name
        is meant, or a text that is one of the paths `said` rewrote (the request writes it longer). In `inner` no path
        is refused: either folder may be right, and `doubts` judges the result."""
        for key, value in pred.items():
            if not isinstance(value, str) or key == "p":
                continue
            if key in PATH_KEYS:
                if self._astray(value):
                    return WHOLE_PATH
            elif any(re.search(rf"(?<![\w/]){re.escape(r)}(?!\w)", value) for r in self.rewritten):
                return "the request writes that text as a longer path"
        return None

    def _astray(self, path: str) -> bool:
        path = posixpath.normpath(path)
        return self.own_name(path) or self.how == "place" and not self._known(path)

    def _backed(self, path: str) -> bool:
        """In `inner`: the request gives evidence for a result at `path`."""
        return self.sure and any(path == w or not self.exact and path.startswith(w + "/") for w in self.inner)

    def doubts(self, passed, before: dict | None, after: dict | None = None) -> list[str]:
        """The parts of a result that hold (`passed`: goal predicates) and are still not "checked", because the request
        gives no positive evidence that the place they were read in is the one it names:

        - a mention of the folder's name that is not one of the known forms, or mentions that do not agree (not `sure`);
        - in `inner`, a result that is not one of the paths the request gives evidence for;
        - else a path that begins with the name, in a check or among what is new in the folder (`after` against
          `before`, its listings), or that holds it where no such folder was listed or written;
        - a place the request names (`places`: "in my Documents folder", "in ..", "in tasks") that is neither the folder by
          its exact name, nor a folder that was there, nor part of a checked path, nor asked for as new;
        - "beside", "next to", "outside" or "out of" a folder;
        - a folder that was not there, that a result lies in, and that the request mentions otherwise than as a new one,
          in a path it writes, or only as a bare destination ("move x into kitchen");
        - no listing from before the acts, when the request says the name or a result lies in a folder;
        - an absolute path the request names outside the folder that is no value of a check."""
        paths = {posixpath.normpath(g[k]) for g in passed for k in PATH_KEYS if isinstance(g.get(k), str)}
        values = [str(v) for g in passed for k, v in g.items() if k not in PATH_KEYS and k != "p"]
        results = {posixpath.normpath(v) for g in passed if g["p"] != "file_absent"
                   and isinstance(v := g.get("to") or g.get("path"), str)}
        new = set(after or {}) - set(before or {}) if before is not None else set()
        out = []
        if not self.sure:
            out.append(f"which folder {self.name} means")
        elif self.how == "inner":
            stray = (results or paths) | {p for p in new if self.is_name(p.split("/")[0])}
            out += [f"whether {p} is in the folder meant" for p in sorted(stray) if not self._backed(p)]
        else:
            out += [f"whether {p} is in the folder meant" for p in sorted(
                {p for p in paths if self._astray(p)} | {p for p in new if self.own_name(p)})]
        within = {"/".join(p.split("/")[:k]) for p in results for k in range(1, len(p.split("/")))}
        if before is None:
            if within or self.how == "inner" or intent._whole_word(self.name, self.said) or HERE in self.said:
                out.append("whether the folder was there before")
        else:
            out += [f"whether the folder {d}, which was not there, is the one meant"
                    for d in sorted(within - set(before)) if not self.is_name(d) and not self._asked_or_written(d)]
        dirs = {_same(d) for d, kind in (before or {}).items() if kind == "dir"}
        parts = {_same(part) for p in results for part in p.split("/")}      # not of a "file_absent": it proves no folder
        out += [f"which folder {p.shown} means" for p in places(self.said, self.name)
                if not self._is_there(p, dirs, parts)]
        out += self._beside(passed, dirs)
        return list(dict.fromkeys(out + [p for p in self.outside if not any(p in v for v in values)]))

    def _is_there(self, place: "Place", dirs, parts) -> bool:
        """A place the request names is the folder itself by its exact name, a folder of `dirs` (casefolded listed
        paths), one of `parts` (of the paths a result or a step is about), or a new thing the request asks for."""
        # "in the new folder N" alone asks for none: something else must ("make a folder called N"), or the result is in N
        said = re.sub(r"(?<!\w)the\s+new\s+", "the ", self.said, flags=re.IGNORECASE)
        for name in place.names:                            # the longer ones only as a folder that is there ("my to do")
            n = _same(name).rstrip("/").removesuffix("'s")
            if n in (_same(self.name), _same(HERE)) or any(d == n or d.endswith("/" + n) for d in dirs) or n in parts \
                    or name == place.names[-1] and re.search(r"\w", n) and "/" not in n \
                    and "asked" in mentions(n, said):
                return True
        return False

    def missing(self, dirs, parts, *, writes: bool) -> str | None:
        """The first place the request plainly names (`Place.strong`) that is not there, before an existing file is
        removed, moved, renamed or written over (`writes`): no act here can be the one asked for."""
        dirs, parts = {_same(d) for d in dirs}, {_same(p) for p in parts}
        return next((p.shown for p in places(self.said, self.name)
                     if (p.strong or p.source and not writes) and not self._is_there(p, dirs, parts)), None)

    def _beside(self, passed, dirs) -> list[str]:
        """"Beside", "next to", "outside" or "out of" a folder is no place in it: not checked, except a move that took
        its file out of that folder."""
        text = _same(intent._QUOTED.sub(" ", self.said))
        names = {_same(self.name), _same(HERE), "folder", "directory"} | dirs | {d.rsplit("/", 1)[-1] for d in dirs}
        out = []
        for m in _BESIDE.finditer(text):
            rest = re.sub(rf"^{_FOLDER}\s+(?=\w)", "", text[m.end():])
            d = next((n for n in sorted(names, key=len, reverse=True)
                      if re.match(re.escape(n) + r"(?![\w/-]|\.\w)", rest)), None)
            if d is not None and not (m.group(1).startswith("out") and any(
                    g["p"] == "moved" and d in map(_same, str(g.get("from")).split("/")[:-1])
                    and d not in map(_same, str(g.get("to")).split("/")[:-1]) for g in passed)):
                out.append(" ".join((m.group(0) + d).split()))
        return out

    def _asked_or_written(self, folder: str) -> bool:
        name = folder.rsplit("/", 1)[-1]
        how = mentions(name, self.said)
        create = rf"(?<!\w)(?:make|create)\s+{re.escape(_same(name))}{_ENDS}"       # "create archive and move x into it"
        return "asked" in how or re.search(create, _own_words(_same(self.said), _same(name))) is not None \
            or self._written(folder) or all(h == "bare" for h in how)


def read(objective: str, name: str, roots, listing: dict | None, *, there: bool = False) -> Placed:
    """What the folder's own `name` means in the request. `roots`: the ways its absolute path may be written; `listing`:
    the first look's paths; `there`: an entry of that name is directly in the folder. The rule:

    1. An absolute path of the request inside the folder is that place in it, whatever else is there: `/x/garden/a.txt`
       is `a.txt`, `/x/garden` the folder itself, `/x/garden/garden/a.txt` is `garden/a.txt`. Quoted text is never
       touched, nor a path with "..", nor one that only starts with the same letters (`/x/garden+old`).
    2. The words mean something called the same INSIDE the folder (`inner`) only on evidence: they write `garden/garden`
       or its absolute path, ask for a new thing of that name ("a folder called garden", "rename x to garden"), or say
       "in the garden folder in garden" while such a folder is there.
    3. Otherwise, when nothing of that name is in the folder (directly, or in a folder the request also names), or the
       request names the folder only by its absolute path, the name is the folder itself (`place`), and a path that
       begins with it repeats the folder's own name.
    4. Otherwise something of that name is there and the words do not say which is meant: `unclear` when they say the
       name at all (the task asks and does nothing), `unsaid` when they do not (a change to a path that begins with the
       name is refused). The same (`unclear`) when a `garden/garden` is inside the folder and the words say the name
       other than in an absolute path.

    The reading is `sure`, and a result in its place can be "checked", only when every mention of the name is one of the
    forms `mentions` knows and they agree: `place` when each is a place form or a path; `inner` when each is the written
    path, or each the nested form, and the result lies in that path; or when a new thing of that name is asked for, every
    other mention is a place form, and that thing is the only result. A mention of any other form leaves the result
    unchecked. What cannot be told is never guessed: `Placed.at` answers None and `Placed.doubts` names the doubt."""
    listing = listing or {}
    n = _same(name)
    held = frozenset(k for k in listing if _same(k.rsplit("/", 1)[-1]) == n)
    rewritten, inner, state = [], [], {"whole": False, "itself": False}

    def swap(rx, text: str, how) -> str:
        """`rx` (whose last group is the path after the folder) replaced by `how(path)` outside quotes and `..`."""
        quoted = [m.span() for m in intent._QUOTED.finditer(text)]

        def one(m) -> str:
            if any(a <= m.start() < b for a, b in quoted) or ".." in m.group(1).split("/"):
                return m.group(0)
            path = m.group(1).rstrip(_EDGE)
            return how(posixpath.normpath(path.lstrip("/")) if path.strip("/") else "") + m.group(1)[len(path):]
        return rx.sub(one, text)

    def absolute(rest: str) -> str:
        state["whole"] = True
        state["itself"] |= not rest
        if rest:
            rewritten.append(rest)
        if _same(rest.split("/")[0]) == n:
            inner.append(rest)
        return rest or HERE

    said = bare = objective
    for root in sorted({r.rstrip("/") for r in roots if r and r.strip("/")}, key=len, reverse=True):
        rx = re.compile(r"(?<![\w:/.~-])" + re.escape(root) + r"((?:/[^\s'\"<>]*)?)"
                        "(?=[.,;:!?)\\]}'\"<>\u201d\u2019`]*(?:\\s|$))")
        said, bare = swap(rx, said, absolute), swap(rx, bare, lambda _rest: HERE)
    how_said = mentions(name, bare)
    kinds = set(how_said)
    top = there or n in {_same(k) for k in listing}
    tokens = intent.path_tokens(said)
    exists = top or any("/" in k and all(p in tokens for p in k.split("/")[:-1]) for k in held)
    written, nested, asked = bool(inner) or "twice" in kinds, "nested" in kinds and top, "asked" in kinds
    if any([_same(p) for p in k.split("/")] == [n, n] for k in held) and how_said:
        how = "unclear"
    elif written or nested or asked:
        how = "inner"
    elif not exists or (state["whole"] and not how_said):
        how = "place"
    else:
        how = "unclear" if how_said else "unsaid"

    def relative(rest: str) -> str:
        if rest:
            rewritten.append(rest)
        if how == "inner":
            inner.append(rest)
        return rest or HERE

    nm = re.escape(name)
    if how == "place" or "twice" in kinds and how == "inner":   # a path written with the folder's own name first
        again = rf"(?={nm}(?![\w-]|\.\w))" if how == "inner" else ""
        said = swap(re.compile(rf"(?<![\w./~-]){nm}/{again}([^\s'\"<>]*)", re.IGNORECASE), said, relative)
    if how == "inner":
        if written:
            sure = not state["itself"] and kinds <= {"twice"}
            inner = list(rewritten)
        elif nested:
            sure, inner = kinds == {"nested"} and not state["whole"], [name]
        else:
            sure, inner = kinds <= {"asked", "place", "bare"}, [name]
    else:
        sure = kinds <= {"place", "bare", "path", "inside"}
    outside = tuple(m.group(0).rstrip(_EDGE) for m in _ELSEWHERE.finditer(intent.unquoted(said)))
    return Placed(name, said, how, sure, tuple(inner), how == "inner" and not written and not nested, held,
                  tuple(rewritten), outside)


__all__ = ["HERE", "ORDINARY", "PATH_KEYS", "Place", "Placed", "WHOLE_PATH", "mentions", "names_place", "places", "read"]
