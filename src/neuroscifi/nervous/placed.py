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
    words beside it; `shown`: as the request writes it; `strong`: said with the word folder, a path, or a folder that is
    there, and not as where something goes; `source`: a path said after from (in a text to be written it is as often a
    value); `inside`: something is said to be in it (it is not the thing itself: "delete the shed folder"); `before`,
    `after`: the request's words around it; `goes_on`: they say at once whose or where it is (_GOES_ON)."""
    names: tuple
    shown: str
    strong: bool = False
    source: bool = False
    inside: bool = True
    before: str = ""
    after: str = ""
    goes_on: bool = False

    def said_of(self, path: str, request: str) -> bool:
        """The request says this place of the file `path`: right after its name ("a.txt in X", "a.txt and b.txt, which
        are in X", "rename a.txt to b.txt in X"), before the act on it ("in X, delete a.txt", "delete from X a.txt"), or
        of all the files of the one act there is, when it names none ("delete all the pdf files in X")."""
        file = "|".join(re.escape(n) for n in dict.fromkeys((path, path.rsplit("/", 1)[-1])))
        file = rf"(?<![\w./-])[\"'\u201c\u2018`]?(?:{file})(?![\w/-]|\.\w)"
        before, after = self.before[-400:], re.split(r"[.!?;\n](?=\s|$)", self.after, maxsplit=1)[0]
        link = r"[\"'\u201d\u2019`)]*\s*[,(]?\s*(?:(?:from|that|which|is|are|located|stored|found|saved|kept|file|document|folder" \
               r"|currently|right|here|now|please|again|the\s+one|\w+ly)\s+)*$"
        others = rf"(?:[\"'\u201d\u2019`]*\s*(?:,\s*(?:and\s+)?|and\s+|or\s+|&\s*)(?:the\s+)?(?:file\s+)?{_FILE})*"
        if re.search(file + others + link, before, re.IGNORECASE) or re.search(
                rf"(?<!\w)rename\s+(?:the\s+)?(?:file\s+)?{file}[\"'\u201d\u2019`]*\s+to\s+\S+\s*" + link, before, re.IGNORECASE):
            return True
        verb = intent._VERB_ANY.pattern
        named = re.search(file + r"(?![\"'\u201d\u2019`]*\s+(?:in|inside|within|under|from|at)\s)", after, re.IGNORECASE)
        if named and re.search(r"(?:^|[.!?;\n])\s*(?:(?:please|now|then|ok|hi|hello)[\s,]+)*$", before, re.IGNORECASE) \
                and re.match(rf"\s*[,:]?\s*(?:(?:please|now|then|can\s+you|could\s+you)\s+)*{verb}", after, re.IGNORECASE):
            return True
        if re.search(verb + r"\s+$", before, re.IGNORECASE) and re.match(
                rf"\s*,?\s*(?:the\s+)?(?:file\s+)?(?:(?:called|named)\s+)?{file}", after, re.IGNORECASE):
            return True
        acts = list(intent._VERB_ANY.finditer(self.before))
        return re.search(file, request, re.IGNORECASE) is None and len(acts) == 1 \
            and len(intent._VERB_ANY.findall(self.after)) == 0 and re.search(_FILE, self.before) is None \
            and re.search(r"(?<!\w)(?:files?|images|pictures|photos|documents|everything|anything|all|every|each)(?!\w)",
                          self.before[acts[0].end():], re.IGNORECASE) is not None


_FILE = r"(?:[^\s,;:!?()\"']*\w\.\w{1,8}(?![\w/])|\"[^\"\n]+\"|'[^'\n]+')"
_BESIDE = re.compile(r"(?<!\w)(beside|next\s+to|outside(?:\s+of)?|out\s+of)\s+(?:(?:the|my|our|your)\s+)?")
_NAME_ENDS = re.compile(r"(?![\w/-]|\.\w)")
_BEFORE = frozenset("in inside into within under to from of at on for".split())
_GOES = frozenset("to into for".split())          # where something goes, or what it is for: no word of where a file is
_DEFINITE = frozenset("the my our your this that".split())
_STOP = _BEFORE | _DEFINITE | frozenset("""a an another each every any no its their his her one some both all which what
and or then but with by as called named is are""".split())
_GENERIC = frozenset("same current existing whole entire allowed granted own new".split())
# a word after "the folder" that is no name of it ("leave the folder alone", "in the folder structure")
_NO_NAME = frozenset("""alone untouched unchanged afterwards instead only together itself themselves each structure tree
list name names path i we you he she they""".split())
_KINDS = ("files|folders|directories|documents|docs|items|records|entries|contacts|tickets|things|tasks|lists|bookings"
          "|events|pages|forms")
_ONE_KIND = "file|document|doc|item|record|entry|contact|ticket|thing|task|list|booking|event|page|form"
# everyday uses of a word of _KINDS that is a folder's name too, none of which says a place: "the other files", "both
# documents", "the files a.txt and b.txt", "the tasks in todo.txt"
_WHICH = r"(?:other|both|all|these|those|some|any|every|each|no|\d+|two|three|four|five|six|seven|eight|nine|ten)"
_COUNTED = re.compile(rf"(?<!\w){_WHICH}\s+$", re.IGNORECASE)
_WHERE = re.compile(rf"(?<!\w)(in|inside(?:\s+of)?|within|under|from|at)\s+(?:{_THE}\s+)?(?:(?:own|{_WHICH})\s+)?$",
                    re.IGNORECASE)
_A_FILE = r"(?:\x02\d+\x02|[^\s,;:!?()\"'\x02]*\w\.\w{1,8}(?![\w/]))"
_THESE = re.compile(rf"\s+(?:(?:called|named)\s+)?({_A_FILE}(?:\s*(?:,\s*(?:and\s+)?|&\s*|and\s+)\s*{_A_FILE})+)", re.IGNORECASE)
_IN_A_FILE = re.compile(rf"\s+(?P<to>in|inside|of|to|into)\s+(?:{_THE}\s+)?(?:file\s+)?{_A_FILE}", re.IGNORECASE)
MANY_NAMED = "one of the many it names"
MANY = 40                       # places a request may name before it is no longer certain which is meant
_FILES = "files|documents|docs|items|records|lists|pages|forms"
# what is to stay as it is, right before its name, where a part of the sentence begins and on one line: no place of what is
# changed ("the one I keep in X", "keep a copy in X", "keep it in X" and "keep in X" are)
_KEPT = re.compile(r"(?:^|[,.;:!?(\n]|(?<!\w)(?:and|but|please|then|also))[^\S\n]*"
                   r"(?:(?P<stay>leave|keep)|except|(?:don['\u2019]?t|do[^\S\n]+not|never|without)[^\S\n]+touch(?:ing)?)"
                   r"(?P<what>[^\S\n]+(?:everything|anything|what[^\S\n]+is|(?:the[^\S\n]+|my[^\S\n]+)?"
                   r"(?:(?:other[^\S\n]+)?files|other[^\S\n]+one|one))(?:[^\S\n]+(?:in|inside|within|under|from))?)?"
                   rf"(?:[^\S\n]+{_THE})?[^\S\n]*\Z", re.IGNORECASE)
# right after a vague name or an end of the folder's path: whose or where it is, so another ("the root folder of my stick")
_GOES_ON = r"\s*(?:of|on|in|inside|from|at)\s+\w"
# other names for the allowed folder, alone or with its own name ("the main folder", "the garden project folder"), and what
# is said of it with its name ("my little garden folder"); never old, new, other or parent
_TOP = frozenset("main root top base project".split())
_SAID_OF_IT = frozenset("""little small tiny big large great nice lovely beautiful pretty dear favourite favorite personal
private messy""".split())
_LAST = _EDGE + "\u201d\u2019`"


def _plain(token: str) -> str:
    """A path as it stands in a sentence, without the sentence's own end: "~/a." is "~/a", "..." is ".."."""
    if re.search(r"\w", token):
        return token.rstrip(_LAST)
    token = token.rstrip(",;:!?)]}\u201d\u2019`")
    return token[:-1] if len(token) > 1 and token.endswith(".") and token not in ("..", "/.") else token


def _name(text: str) -> str:
    """A folder's name as people say it: "meeting-notes" and "meeting_notes" are "meeting notes"."""
    return " ".join(re.split(r"[\s_-]+", _same(text).rstrip("/").removesuffix("'s"))).strip()


def _written_as(said: str, name: str) -> bool:
    """`said` is `name`, a space for its "-" or "_" allowed: "my garden" is "my_garden", "my-garden" is another name."""
    said, name = (" ".join(_same(x).split()).rstrip("/").removesuffix("'s") for x in (said, name))
    return len(said) == len(name) and all(a == b or a == " " and b in "-_" for a, b in zip(said, name))


def _plural(a: str, b: str) -> bool:
    """One of the two names is the plain plural of the other."""
    return any(y in (x + "s", x + "es", x[:-1] + "ies" if x.endswith("y") else None) for x, y in ((a, b), (b, a)))


def by_name(dirs) -> dict:
    """What each name of a folder of `dirs` (listed paths) means: its last part, or its whole path."""
    out: dict = {}
    for d in dirs:
        for n in {_name(d), _name(d.rsplit("/", 1)[-1])} - {""}:
            out.setdefault(n, []).append(d)
    return out


def _held(place: "Place", named: dict) -> tuple:
    """The listed folders (`by_name`) that the first of the place's names which is one there means."""
    return tuple(next((named[n] for x in place.names if (n := _name(x)) in named), ()))


def places(said: str, name: str, dirs=(), listing=()) -> list[Place]:
    """Every place the request names, the folder itself included: "in [the/my] X folder", "[the] folder [called] X", a
    path after in, from, to ("~", "..", "docs/old", "/mnt/x"), and a bare word there that another reader takes for
    nothing ("in Documents", "in tasks", or a word of the folder's own stem: "in gardens") or that names a folder there (`dirs`: `by_name`).
    None where the word is an everyday one (`everyday`; `listing`: the paths there), or what is to stay as it is (_KEPT).
    Quoted text is data unless it is the X. In the text after "saying" only a place right after a file's name is `strong`."""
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
    out, seen = [], set()

    def add(m_start: int, end: int, names, shown: str, strong=False, source=False, inside=True) -> None:
        kept = _KEPT.search(text[:m_start])
        what = kept.group("what") or "" if kept is not None else ""
        if kept is not None and kept.group("stay") and not re.search(r"(?<!\w)(?:one|other\s+files)(?!\w)", what, re.IGNORECASE) \
                and (re.search(rf"\s{_IN}$", what, re.IGNORECASE) or re.match(rf"{_IN}\s", text[m_start:], re.IGNORECASE)) \
                and not re.match(rf"(?:\s+{_FOLDER})?\s+(?:alone|untouched|unchanged|as)(?!\w)", text[end:], re.IGNORECASE):
            # "keep in X" and "keep my files in X" say where a thing goes, "leave everything in X alone" does not
            kept = None
        if m_start not in seen and kept is None:
            seen.add(m_start)
            out.append(Place(tuple(names), shown, strong, source, inside, real(text[:m_start]), real(text[end:]),
                             text[end - 1] not in _LAST and re.match(_GOES_ON, text[end:], re.IGNORECASE) is not None))

    def everyday(w, start: int, end: int) -> bool:
        before, after = text[:start], text[end:]
        place = _WHERE.search(before)
        if place is not None:                       # "from documents a.txt and b.txt", "in these documents"
            x = _IN_A_FILE.match(after)             # "from the tasks in todo.txt"
            return place.group(1).casefold() == "from" and x is not None and x.group("to").casefold() in ("in", "inside")
        if _COUNTED.search(before) or re.search(rf"(?<!\w)for\s+(?:{_THE}\s+)?$", before, re.IGNORECASE):
            return True
        if _IN_A_FILE.match(after) and not re.search(r"\.\w{1,8}\s+(?:of|in|from)\s+(?:\w+\s+){0,3}$", before):
            return True
        these = _THESE.match(after) if re.fullmatch(_FILES, w, re.IGNORECASE) else None
        if these is None:
            return False                        # (one file may be the one in it: "the tasks plan.txt")
        names = [real(x).strip() for x in re.findall(_A_FILE, these.group(1))]
        return not any(f"{d}/{n}" in listing for d in dirs[_name(w)] for n in names)
    for m in re.finditer(r"(?<![\w/-])(?:sub-?)?(?:folder|directory|(?P<many>folders|directories))(?![\w/-])", text,
                         re.IGNORECASE):
        clause = re.search(r"[^,;:!?()\n]*$", text[:m.start()])
        words = list(re.finditer(r"\S+", clause.group(0)))[-8:]
        k = len(words)
        while k and words[k - 1].group(0).casefold() not in _STOP:
            k -= 1
        stop = words[k - 1].group(0).casefold() if k else ""
        lead = words[k - 2].group(0).casefold() if k > 1 and stop in _DEFINITE else stop
        at = words[k - 2 if k > 1 and stop in _DEFINITE and lead in _BEFORE else k - 1].start() + clause.start() if k else m.start()
        if lead == "of" and k > 1 and (of := next((w for w in reversed(words[:k]) if w.start() + clause.start() < at), None)) \
                and of.group(0).casefold() in ("inside", "out", "outside"):
            at, lead = of.start() + clause.start(), "beside" if of.group(0).casefold() == "outside" else lead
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
            names, end = dict.fromkeys([" ".join(wide[i:]) for i in range(len(wide) - len(x))] + [" ".join(x)]), m.end()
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
            names = dict.fromkeys([" ".join(wide[:i]) for i in range(len(wide), len(" ".join(x).split()), -1)] + x)
            end = m.end() + (named.end() if named else 0) + (got.end() if got is not None else len(wide[0]) + 1)
        add(at, end, names, " ".join(x), lead in _BEFORE - _GOES and m.group("many") is None and owner(at),
            inside=lead in _BEFORE)
    lead = r"(?<![\w/-])(?P<prep>in|inside(?:\s+of)?|within|under|at|from|to|into|for)\s+"
    for m in re.finditer(rf"{lead}(?:{_THE}\s+)?(\x02\d+\x02|[^\s,;\"'\x02]+)(?!\s+{_FOLDER})", text, re.IGNORECASE):
        token, prep = _plain(real(m.group(2))), m.group("prep").casefold()
        if not token or re.search(r"\w\.\w{1,8}$", token) or token == HERE:
            continue                                        # a file, or the place itself
        within = prep not in _GOES and prep != "from"
        if not re.search(r"\w", token):
            if not re.fullmatch(r"~/?|/\.?|\.{1,2}/?|(?:\.\./)+(?:\.\.)?", token):
                continue
            if token not in (".", "./"):                    # (the folder itself)
                add(m.start(), m.end(), (token,), token, within and owner(m.start()), prep == "from")
        elif token.startswith(("/", "~/", "../")):
            if within or prep == "from" or token.startswith("../"):
                add(m.start(), m.end(), (token,), token, within and owner(m.start()), prep == "from")
        elif "/" in token and prep not in _GOES and not re.fullmatch(r"[\d/]+", token):
            add(m.start(), m.end(), (token,), token, within, prep == "from")
    # (a listed folder whose name another reader takes for nothing is a place wherever it stands: "the tasks plan.txt")
    for m in re.finditer(r"(?<![\w./-])\w+(?![\w/-]|\.\w)", text) if dirs else ():
        w = m.group(0)
        if _name(w) in dirs and _same(w) != _same(name) and (
                re.fullmatch(_KINDS, w, re.IGNORECASE) or verify._stem(w) == verify._stem(name)) \
                and not everyday(w, m.start(), m.end()):
            add(m.start(), m.end(), (w,), w, inside=False)
    for m in re.finditer(rf"{lead}(?:(?P<the>{_THE})\s+)?", text, re.IGNORECASE):
        if m.group("prep").casefold() == "for":
            continue                                        # what it is for, unless it says folder or is a path
        prep, words = m.group("prep").casefold(), re.match(r"(?:(?:\x02\d+\x02|[\w'-]+)\s*){0,4}", text[m.end():]).group(0)
        for w in reversed(list(re.finditer(r"\S+", words))):    # the longest name first: "in old things", "in old"
            word = real(words[:w.end()])
            if re.match(_ENDS, text[m.end() + w.end():], re.IGNORECASE) is None or _same(word) == _same(name):
                continue
            if re.fullmatch(_KINDS, word, re.IGNORECASE) and (x := _IN_A_FILE.match(text[m.end() + w.end():])) \
                    and x.group("to").casefold() in ("in", "inside") and prep in ("from", "to", "into"):
                break                                       # "add milk to the tasks in todo.txt"
            listed = _name(word) in dirs
            kind = re.fullmatch(_KINDS, word, re.IGNORECASE) or \
                not m.group("the") and re.fullmatch(_ONE_KIND, word, re.IGNORECASE)
            stem = [verify._stem(x) for x in _name(word).split()] == [verify._stem(x) for x in _name(name).split()] \
                and _name(word) != _name(name) and not (m.group("the") and re.fullmatch(_ONE_KIND, word, re.IGNORECASE))
            if listed or kind or stem:
                add(m.start(), m.end() + w.end(), (word,), word, listed and prep not in _GOES and owner(m.start()))
                break
    return out


@dataclass(frozen=True)
class Placed:
    """`read`'s decision. `said`: the request as the path gates read it: each path it writes inside the folder relative
    to it, and the folder's own whole path as HERE (a model, a digest and a check of written text read the request
    itself); `how`: what the name means (`read`); `sure`: every mention of the name is one `mentions` knows, and they
    agree; `inner`: the paths the request gives evidence for, in `inner`; `exact`: only `inner` itself, not what is in
    it; `held`: the listed paths whose last part is the name; `rewritten`: the new forms of the paths `said` changed;
    `outside`: the absolute paths the request names outside the folder; `above`: the folders the folder is in, by name and
    by whole path; `tails`: the ends of the folder's own path ("Documents/garden"); `listing`: the first look's paths."""
    name: str
    said: str
    how: str                    # "place" | "inner" | "unsaid" | "unclear"
    sure: bool = True
    inner: tuple = ()
    exact: bool = False
    held: frozenset = frozenset()
    rewritten: tuple = ()
    outside: tuple = ()
    above: frozenset = frozenset()
    tails: frozenset = frozenset()
    listing: dict | None = None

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
                if key in ("path", "from") and (held := self.meant(
                        posixpath.normpath(value), self.listing or {}, posixpath.normpath(str(pred.get("to") or ".")))):
                    return f"the request says that file is {held}"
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
        - a place the request names (`places`: "in my Documents folder", "in ..", "in tasks"): a folder that was there is
          evidence only when a result that changed is in it, and is that of each thing said to be in it; any other must
          be the folder itself by its name (a space, "-" and "_" alike) or, right after that name, a folder it is in,
          part of a result's path, or asked for as new;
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
        dirs = {d for d, kind in (before or {}).items() if kind == "dir"}
        out += self._elsewhere(passed, before or {}, after, dirs, {_same(x) for p in results for x in p.split("/")})
        out += self._beside(passed, {_same(d) for d in dirs})
        return list(dict.fromkeys(out + [p for p in self.outside if not any(p in v for v in values)]))

    def _elsewhere(self, passed, before: dict, after: dict | None, dirs, parts) -> list[str]:
        """The places the request names that no result shows to be the right ones (`doubts`)."""
        def changed(p: str) -> bool:
            if after is None or p not in before and p not in after:     # (a name the look redacted is in neither)
                return True
            return any(before.get(k) != after.get(k) for k in before.keys() | after.keys() if k == p or k.startswith(p + "/"))
        shown = []                      # each passed check's paths that show where a result is
        for g in passed:
            at = {posixpath.normpath(g[k]) for k in PATH_KEYS if isinstance(g.get(k), str)}
            if g["p"] == "file_absent":
                at = {p for p in at if p in before}         # what was never there shows nothing
            shown.append({p for p in at if changed(p) or p in (g.get("source"), g.get("folder"), g.get("from"))})
        out, named_there = [], by_name(dirs)
        said = self._places(named_there, before)
        if said is None:
            return ["which of the many folders the request names is meant"]
        for place in said:
            held = () if self._itself(place) else _held(place, named_there)
            if not held:
                if not self._settled(place, parts, sure=True):
                    out.append(f"which folder {place.shown} means")
                continue

            def within(p: str) -> bool:
                return any(p.startswith(d + "/") or p == d and (not place.inside or any(d in (g.get("folder"), g.get("source"))
                                                                                       for g in passed)) for d in held)
            files = {p for at in shown for p in at}
            named = {posixpath.basename(p) for p in files if place.inside and place.said_of(p, self.said)}
            if not any(map(within, files)) or any(not any(within(p) for p in files if posixpath.basename(p) == n) for n in named):
                out.append(f"whether the result is in the folder {place.shown}")
        return out

    def _places(self, named: dict, listing=()) -> list[Place] | None:
        """`places` of the request; None when it names more than MANY: then none is looked at further."""
        if len(re.findall(r"(?<!\w)(?:folder|folders|directory|directories)(?!\w)", self.said, re.IGNORECASE)) > MANY:
            return None
        found = places(self.said, self.name, named, listing)
        return found if len(found) <= MANY else None

    def _itself(self, place: Place) -> bool:
        return any(_same(n).rstrip("/").removesuffix("'s") in (_same(self.name), _same(HERE)) for n in place.names)

    def _settled(self, place: Place, parts, *, sure: bool) -> bool:
        """A place that is no folder listed is the folder itself, one the step or result makes (`parts` of its paths), or
        one asked for; `sure`: for a checked result, else enough to go on: also the plural of the folder's name,
        any folder the folder is in, the end of the folder's own path, and the vague names of it (_TOP, _SAID_OF_IT)."""
        n = _name(place.shown)
        if self._itself(place) or any(_written_as(x, self.name) for x in place.names) or _same(place.shown) in parts:
            return True
        if not sure and any(_name(x) == _name(self.name) for x in place.names):
            return True                     # "my-garden" for `my_garden`
        above = _same(place.shown).rstrip("/")
        if above in self.above:
            if self.how == "place" and re.search(rf"(?<!\w){re.escape(self.name)}(?:\s+{_FOLDER})?\s*,?\s*(?:(?:that|which)\s+is\s+)?$",
                                                 place.before, re.IGNORECASE):
                return True                 # "in the garden folder in my Documents folder"
            if not sure and "/" not in above and above != "~":
                return True
        if not sure and (_plural(n, _name(self.name)) or above in self.tails and not place.goes_on):
            return True
        own = f" {_name(self.name)} "
        rest = set(f" {n} ".replace(own, " ", 1).split())
        if not sure and not place.goes_on and rest and rest <= (_TOP | _SAID_OF_IT if own in f" {n} " else _TOP):
            return True
        # "in the new folder N" alone asks for none: something else must ("make a folder called N"), or the result is in N
        said = re.sub(r"(?<!\w)the\s+new\s+", "the ", self.said, flags=re.IGNORECASE)
        return re.search(r"\w", n) is not None and "/" not in place.shown and "asked" in mentions(place.shown, said)

    def _against(self, dirs, paths, *, writes: bool, goes: str | None = None):
        """(place, path, the listed folders it means) for the first place the request plainly says one of `paths` is in,
        and it is not. A place said of another file, or of where something goes (a move's `goes` is in it: "put a.txt in
        X"), is no reason to stop; more places than can be told apart are: (None, None, ())."""
        parts, named_there = {_same(x) for p in (*paths, goes or "") for x in p.split("/")}, by_name(dirs)
        said = self._places(named_there)
        if said is None:
            return None, None, ()
        for place in said:
            if not (place.strong or place.source and not writes) or self._itself(place):
                continue
            held = _held(place, named_there)
            if not held and self._settled(place, parts, sure=False) or goes and any(goes.startswith(d + "/") for d in held):
                continue
            for path in paths:
                if place.said_of(path, self.said) and not any(path.startswith(d + "/") for d in held):
                    return place, path, held
        return None

    def missing(self, dirs, paths, *, writes: bool, goes: str | None = None) -> str | None:
        """The place the request says one of `paths` is in and that it is not in, before an existing file is removed,
        moved, renamed or written over (`writes`): no act on that path can be the one asked for. MANY_NAMED when it names
        too many to tell."""
        found = self._against(dirs, paths, writes=writes, goes=goes)
        return None if found is None else MANY_NAMED if found[0] is None else posixpath.basename(found[2][0]) if found[2] else found[0].shown

    def meant(self, path: str, listing: dict, goes: str | None = None) -> str | None:
        """The file of the same name in the folder the request says `path` is in, when it is there and `path` is not it."""
        found = self._against({d for d, kind in listing.items() if kind == "dir"}, [path], writes=True, goes=goes)
        return next((p for d in found[2] if (p := f"{d}/{posixpath.basename(path)}") in listing), None) if found else None

    def _beside(self, passed, dirs) -> list[str]:
        """"Beside", "next to", "outside" or "out of" a folder is no place in it: not checked, except a move that took
        its file out of that folder."""
        text = _same(intent._QUOTED.sub(" ", self.said))
        names = {_same(self.name), _same(HERE), "folder", "directory"} | dirs | {d.rsplit("/", 1)[-1] for d in dirs}
        sizes, out = sorted({len(n) for n in names}, reverse=True), []
        for m in _BESIDE.finditer(text):
            rest = re.sub(rf"^{_FOLDER}\s+(?=\w)", "", text[m.end():])
            d = next((rest[:k] for k in sizes if rest[:k] in names and _NAME_ENDS.match(rest, k)), None)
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


def read(objective: str, name: str, roots, listing: dict | None, *, there: bool = False, cut: bool = False) -> Placed:
    """What the folder's own `name` means in the request. `roots`: the ways its absolute path may be written; `listing`:
    the first look's paths; `there`: an entry of that name is directly in the folder; `cut`: the listing may lack some. The rule:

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

    # the end of that path ("Documents/garden") is the folder too, unless such a path may be in the folder itself, or the
    # request goes on to say whose or where it is
    ends = {"/".join(_same(r).strip("/").split("/")[k:]) for r in roots if r.startswith("/") for k in range(_same(r).strip("/").count("/"))}
    tops = {_same(k.split("/")[0]) for k in listing} | {n}
    inside = tuple(_same("/" + k) for k in listing)
    tails = set() if cut else {e for e in ends if e.split("/")[0] not in tops and not any(k.endswith("/" + e) for k in inside)}
    said = bare = objective
    for root in sorted({r.rstrip("/") for r in roots if r and r.strip("/")} | tails,
                       key=len, reverse=True):
        rx = re.compile(r"(?<![\w:/.~-])" + re.escape(root) + r"((?:/[^\s'\"<>]*)?)"
                        "(?=[.,;:!?)\\]}'\"<>\u201d\u2019`]*(?:\\s|$))" + (rf"(?!(?:\s+{_FOLDER})?{_GOES_ON})" if root in tails else ""), re.IGNORECASE if root in tails else 0)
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
    up = {posixpath.dirname(_same(r).rstrip("/")) for r in roots if r}
    up |= {"/".join(u.split("/")[:k]) for u in up for k in range(1, len(u.split("/")))}
    above = frozenset(x for u in up for x in (u, u.rsplit("/", 1)[-1]) if x)
    outside = tuple(m.group(0).rstrip(_EDGE) for m in _ELSEWHERE.finditer(intent.unquoted(said)))
    return Placed(name, said, how, sure, tuple(inner), how == "inner" and not written and not nested, held,
                  tuple(rewritten), outside, above, frozenset(ends), listing)


__all__ = ["HERE", "ORDINARY", "PATH_KEYS", "Place", "Placed", "WHOLE_PATH", "mentions", "names_place", "places", "read"]
