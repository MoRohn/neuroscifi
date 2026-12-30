"""The owner's projects (V1 K3, spec section 5.3) and what each surface last talked about (K4, owner decision D-V1).

A project is a tag the owner gives, never inferred: "for project Atlas: ..." at the start of the one ask box (or
`nsf web ask --project Atlas`) names it, and it stays active on that surface for follow-ups until the owner names another
or says "no project". Names match exactly after trimming, case-insensitively (`name`): "Atlas" and "Atlas2" are two
projects, however similar. The prefix is stripped before the objective goes anywhere else (prepare, the privacy screen,
any provider, the task row).

A task records the project active when it was asked; what it makes (knowledge, questions) inherits it. An item with no
project is standing knowledge, recalled in every project (assumption A4: items made before v1 are standing).
knowledge.query(project=...) recalls standing items and the project's own, nothing of another project.

When a request names no project and none is active, and the knowledge it would recall disagrees across projects (or a
standing item disagrees with a project item), nothing is queued: one "which project" question is returned instead
(`which_project`), as the runner's "which place".

Research nobody asked for (orchestrator.is_autonomous) stays out of projects, by two guards: a record of a project is
no candidate (`held`, `is_held`; the refusal says ITEM and carries no words of the record), and the projects' names are
private terms of every autonomous request and planned query (`names`, orchestrator.screening). A task made from a
project's task or item is the project's (`of_origin`, `of_task`): the owner's runs and what it finds stays there; one
nobody asked for is refused at submission, or closed when it is claimed if it was queued already (orchestrator._claim).
A model's tool and an outside client (MCP) can read what a project keeps, and nothing tells the owner's own request
through them from one made up from what was read: a request that `repeats` a project's words or holds one of its
distinctive tokens (`holds_token`, asked of autonomous requests and of every query planned for one of these too) is refused
(orchestrator.refuse_project_words, orchestrator.screen), and the projects' names are private terms of it too.

web_surfaces (migration 36) holds, per surface, the active project and the task last talked about (D-V1: the console
may keep it in the individual's database; it falls under forget and checkpoints like any other row: a forgotten task
leaves it through the table's trigger)."""
from __future__ import annotations

from bisect import bisect_left
from dataclasses import dataclass
from functools import cached_property, lru_cache
import hashlib
import html
from itertools import accumulate, takewhile
import json
import re
from typing import NamedTuple
import unicodedata

from ..instance.errors import ValidationError

MAX_NAME = 64
_FOR = re.compile(r"^\s*for\s+(?:the\s+)?project\s+(?P<name>[^:\n]{1,80}?)\s*:\s*(?P<rest>.*)$", re.I | re.S)
_NONE = re.compile(r"^\s*(?:no|without(?:\s+a)?)\s+project\s*(?:[:.,!]\s*(?P<rest>.*))?$", re.I | re.S)
KEEP = object()
ITEM = "project_item: it belongs to one of your projects, so it is researched only when you ask"


def name(text) -> str | None:
    """The stored form of a project name: trimmed, single spaces, casefolded; None for a blank one."""
    if text is None:
        return None
    if not isinstance(text, str):
        raise ValidationError("project must be a string")
    out = " ".join(text.split()).casefold()
    if not out:
        return None
    if len(out) > MAX_NAME or any(ord(c) < 32 or 127 <= ord(c) < 160 for c in out):
        raise ValidationError(f"project must be a name of at most {MAX_NAME} characters without control characters")
    return out


def parse(objective) -> dict:
    """{"named": True, "project": name or None, "rest": the objective without the prefix} when the text starts with
    "for project NAME:" or says "no project" (alone or before a colon); else {"named": False, "rest": objective}."""
    text = objective if isinstance(objective, str) else ""
    m = _FOR.match(text)
    if m:
        return {"named": True, "project": name(m.group("name")), "rest": " ".join(m.group("rest").split())}
    m = _NONE.match(text)
    if m:
        return {"named": True, "project": None, "rest": " ".join((m.group("rest") or "").split())}
    return {"named": False, "rest": objective}


def surface_of(origin, family=None) -> str:
    """The surface a request came from: a Pocket family's own ("pocket:<digest>"), else its origin ("console", "cli").
    The console's own voice session is the console (v1 F3): a spoken request follows the console's active project and
    names it for the console's line, so what it finds is never standing knowledge by mistake."""
    if family:
        return f"pocket:{family}"
    return "console" if origin == "voice" else str(origin or "cli")[:128]


def surface(db, surface_name) -> dict:
    """{"project", "task_id"} kept for the surface ({None, None} when nothing is)."""
    row = db.execute("SELECT project, task_id FROM web_surfaces WHERE surface=?", (surface_name,)).fetchone()
    return {"project": row[0], "task_id": row[1]} if row else {"project": None, "task_id": None}


def remember(db, surface_name, now, *, project=KEEP, task_id=KEEP) -> None:
    """Keep the surface's active project and/or last subject (KEEP leaves one as it is). Caller owns the txn."""
    held = surface(db, surface_name)
    project = held["project"] if project is KEEP else project
    task_id = held["task_id"] if task_id is KEEP else task_id
    db.execute("INSERT INTO web_surfaces(surface, project, task_id, updated_at) VALUES(?,?,?,?) ON CONFLICT(surface) "
               "DO UPDATE SET project=excluded.project, task_id=excluded.task_id, updated_at=excluded.updated_at",
               (surface_name, project, task_id, now))


def tag(db, kind, ref, project) -> None:
    """Tag a task, knowledge item or question with `project` (nothing for None: standing). Caller owns the txn."""
    if project is not None:
        db.execute("INSERT OR REPLACE INTO web_projects(kind, ref, project) VALUES(?,?,?)", (kind, str(ref), project))


def of(db, kind, ref) -> str | None:
    row = db.execute("SELECT project FROM web_projects WHERE kind=? AND ref=?", (kind, str(ref))).fetchone()
    return row[0] if row else None


def names(db) -> list[str]:
    """Every project name held now: of a tagged item or active on a surface. Read each time, never kept."""
    return [n for (n,) in db.execute("SELECT project FROM web_projects UNION SELECT project FROM web_surfaces "
                                     "WHERE project IS NOT NULL ORDER BY 1")]


DELETION_KIND = "project"        # the deletion_log kind of a removed project (instance/forgetting.py), logged without its name
_TAGGED = {"task": "web_tasks", "knowledge": "web_knowledge", "pending": "pending"}


def read_removals(db) -> dict | None:
    """What a restore needs to take the projects the owner removed out of an older copy (`replay`): the log names none,
    so the removals (state version, requested_at, effects JSON) come with what the live file holds now: its project
    names, the project (or None) of every record that can have one, and of every surface. None: none was removed."""
    removals = [(json.loads(effects).get("state_version", float("inf")), at, effects) for at, effects in db.execute(
        "SELECT requested_at, effects FROM deletion_log WHERE target_kind=? ORDER BY id", (DELETION_KIND,))]
    if not removals:
        return None
    return {"removals": removals, "names": set(names(db)),
            "tags": {(kind, ref): project for kind, table in _TAGGED.items() for ref, project in db.execute(
                f"SELECT CAST(t.id AS TEXT), p.project FROM {table} t LEFT JOIN web_projects p ON p.kind=? AND "
                "p.ref=CAST(t.id AS TEXT)", (kind,))},
            "surfaces": dict(db.execute("SELECT surface, project FROM web_surfaces")),
            "classes": {(t, s): p for t, s, p in db.execute("SELECT task_id, source_id, project FROM web_update_classes")}}


def replay(copy, live, version) -> int:
    """In a restore's or rewrite's copy (checkpoints._replay): when a project was removed after the copy was written (a
    removal newer than the copy's state `version`), every tag, class and surface has the project the live file gives it,
    and no name the live file no longer holds stays. The copy's log takes the removal over (state version + 1), so an
    older archive restored from the copy loses the name too. Caller owns the transaction. Returns the rows changed."""
    newer = [r for r in live["removals"] if version < r[0]] if live else []
    if not newer:
        return 0

    def now(held, key, project):        # (a record only the copy holds keeps a name that is still in use)
        current = held.get(key, project)
        return current if current in live["names"] else None
    changed = 0
    for kind, ref, project in copy.execute("SELECT kind, ref, project FROM web_projects").fetchall():
        current = now(live["tags"], (kind, ref), project)
        if current is None:
            changed += copy.execute("DELETE FROM web_projects WHERE kind=? AND ref=?", (kind, ref)).rowcount
        elif current != project:
            changed += copy.execute("UPDATE web_projects SET project=? WHERE kind=? AND ref=?",
                                    (current, kind, ref)).rowcount
    for task, source, project in copy.execute(
            "SELECT task_id, source_id, project FROM web_update_classes WHERE project IS NOT NULL").fetchall():
        current = now(live["classes"], (task, source), project)
        if current != project:
            changed += copy.execute("UPDATE web_update_classes SET project=? WHERE task_id=? AND source_id=?",
                                    (current, task, source)).rowcount
    for name_, project in copy.execute("SELECT surface, project FROM web_surfaces WHERE project IS NOT NULL").fetchall():
        current = live["surfaces"].get(name_)
        if current != project:
            changed += copy.execute("UPDATE web_surfaces SET project=? WHERE surface=?", (current, name_)).rowcount
    for _, at, effects in newer:
        if copy.execute("SELECT 1 FROM deletion_log WHERE target_kind=? AND requested_at=?", (DELETION_KIND, at)).fetchone():
            continue
        carried = {k: v for k, v in json.loads(effects).items() if k != "checkpoints_stale"} \
            | {"state_version": version + 1, "replayed": True}
        copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                     (DELETION_KIND, DELETION_KIND, at, json.dumps(carried, sort_keys=True)))
        copy.execute("UPDATE checkpoints SET status='stale' WHERE status='valid'")
    return changed


def held(db) -> dict:
    """The records whose words belong to a project, each with the project: {"knowledge": by id, "hypothesis": by id,
    "key": by subject key}. A hypothesis is held through its task, its knowledge item or the hypothesis it revises; a
    subject key through any claim or outcome of a project's task. A refresh of a project's item queued before
    refreshes carried the tag has none of its own, but its words are the item's, so it counts as a task of the
    project."""
    tasks = ("SELECT ref, project FROM web_projects WHERE kind='task' UNION SELECT t.id, p.project FROM web_tasks t JOIN "
             "web_projects p ON p.kind='knowledge' AND t.origin IN ('refresh:' || p.ref, 'refresh-owner:' || p.ref)")
    return {"knowledge": {int(r): p for r, p in db.execute(
                "SELECT ref, project FROM web_projects WHERE kind='knowledge'")},
            "hypothesis": dict(db.execute(
                f"WITH RECURSIVE tasks(id, project) AS ({tasks}), found(id, project) AS (SELECT h.id, t.project FROM "
                "web_hypotheses h JOIN tasks t ON h.task_id=t.id UNION SELECT h.id, p.project FROM web_hypotheses h "
                "JOIN web_projects p ON p.kind='knowledge' AND p.ref=CAST(h.knowledge_id AS TEXT) UNION SELECT h.id, "
                "f.project FROM web_hypotheses h JOIN found f ON h.parent_id=f.id) SELECT id, project FROM found")),
            "key": dict(db.execute(
                f"WITH tasks(id, project) AS ({tasks}) SELECT c.key, t.project FROM web_claims c JOIN tasks t ON "
                "c.task_id=t.id UNION SELECT f.key, t.project FROM web_feedback f JOIN tasks t ON f.task_id=t.id"))}


def is_held(found, *, knowledge_id=None, hypothesis_id=None, key=None) -> bool:
    """Whether a candidate belongs to a project, given `held`'s answer: by the record it was made from, and by its
    subject key only when there is none (a standing item keeps its own words whatever a project says of the subject)."""
    if knowledge_id is None and hypothesis_id is None:
        return key in found["key"]
    return knowledge_id in found["knowledge"] or hypothesis_id in found["hypothesis"]


def of_words(db, text) -> str | None:
    """The project of the knowledge item `text` states or has the subject key of, for a text kept without a record (a
    monitor's topic, a proposal's objective); None when a live standing item has the same words."""
    from . import claims
    from .state import LIVE_KNOWLEDGE
    found = db.execute("SELECT p.project, k.status FROM web_knowledge k LEFT JOIN web_projects p ON p.kind='knowledge' "
                       "AND p.ref=CAST(k.id AS TEXT) WHERE k.statement=? OR (k.key=? AND k.key<>'') ORDER BY k.id DESC",
                       (text, claims.claim_key(text))).fetchall()
    if any(project is None and status in LIVE_KNOWLEDGE for project, status in found):
        return None
    return next((project for project, _ in found if project is not None), None)


def _standing(db) -> list[str]:
    """The statements of the live items outside every project."""
    from .state import LIVE_KNOWLEDGE
    return [s for (s,) in db.execute(
        "SELECT statement FROM web_knowledge WHERE id NOT IN (SELECT CAST(ref AS INTEGER) FROM web_projects WHERE "
        f"kind='knowledge') AND status IN ({','.join('?' * len(LIVE_KNOWLEDGE))})", LIVE_KNOWLEDGE)]


def _kept(db) -> dict[str, bool]:
    """What the projects keep in words: their statements, tasks' questions, claims found and hypotheses; each with whether
    the owner wrote it. A page wrote every claim, and with it the conclusions of consolidation, the hypotheses not the
    owner's own, and the question of a task that asks one of these again (a refresh, curiosity, a device's monitor, and the
    owner's continuation of such a task: the same question under it). An outside client's question is not the owner's either.
    The topic of a monitor `authorized_by` the owner is: scheduler.monitor_add alone stores one, and says "owner" only for
    what was typed in the console's form or given to `nsf web monitor add`."""
    from .orchestrator import MCP_ORIGIN, USER_ORIGINS
    asked = tuple(o for o in USER_ORIGINS if o != MCP_ORIGIN)
    marks = ",".join("?" * len(asked))
    kept = db.execute(
        "WITH RECURSIVE line(task, objective, origin, up) AS (SELECT t.id, t.objective, t.origin, t.parent_id FROM web_tasks t "
        "JOIN web_projects p ON p.kind='task' AND p.ref=t.id UNION SELECT l.task, l.objective, a.origin, a.parent_id FROM "
        "line l JOIN web_tasks a ON a.id=l.up AND a.objective=l.objective) "
        "SELECT k.statement, k.provenance='user_asserted' FROM web_knowledge k JOIN web_projects p ON p.kind='knowledge' AND "
        "p.ref=CAST(k.id AS TEXT) "
        f"UNION SELECT objective, min(origin IN ({marks}) OR origin IN (SELECT 'monitor:' || id FROM web_monitors WHERE "
        "authorized_by='owner')) FROM line GROUP BY task "
        "UNION SELECT c.text, 0 FROM web_claims c JOIN web_projects p ON p.kind='task' AND p.ref=c.task_id", asked).fetchall()
    hypotheses = held(db)["hypothesis"]
    kept += [(s, own) for i, s, own in db.execute("SELECT id, statement, origin='owner' FROM web_hypotheses")
             if i in hypotheses]
    texts = {s: False for s, _ in kept}
    return texts | {s: True for s, own in kept if own}


_EDGE = ".,;:!?*'\"`()[]{}<>«»“”„…–—-"
_JOINS = re.compile(r"[/@:=?&#;|()\[\]{}<>\"«»“”+]+|(?<!\d),|,(?!\d)")
_DOTTED = re.compile(r"(?:[\w-]{3,}\.[^\W\d_]|[\w-]+\.[^\W\d_]\w)\w{0,9}$")       # a file name or a host, not "e.g" or "U.S"
_NAME_WORD = re.compile(r"[^\W_]+(?:'[^\W_]+)*")
_TOKENS: dict = {}          # {(digest of a kept text, whether the owner wrote it): its distinctive tokens}, only of the texts kept at the last call
_ESCAPED = re.compile(r"(?:%[0-9A-Fa-f]{2})+")
_UTF16 = re.compile(r"(?:(?:\\+|%)[uU][0-9A-Fa-f]{4})+")                    # \u0020 and %u0020, a surrogate pair as one
_UTF32 = re.compile(r"\\+(?:U([0-9A-Fa-f]{8})|u\{([0-9A-Fa-f]{1,8})\})")
_BYTES = re.compile(r"(?:\\+x[0-9A-Fa-f]{2})+")
_ROUNDS = 8                 # how often escapes are decoded: one inside another; deeper is refused (holds_token)
_TAG = re.compile("[\U000E0000-\U000E007F]")                             # a second, invisible ASCII
_WORD = re.compile(r"[^\W_]+")
_PARTS = re.compile(r"[^\W_]+(?:\|[^\W_]+)*")
_LETTERS = re.compile(r"[^\W\d_]+")
_ENOUGH = 8                 # the shortest skeleton looked for in a text's: a name of two common words lies across the word
#                             edges of 1 million words of prose 0.08 times at 8 characters, 0.8 at 7, 0.5 at 6. One of just 8
#                             begins and ends with words, or lies in one: "Market Ed" is not in "how to market education"
_ENDING = ("", True)        # in a skeleton: up to two endings "s" or "es", which are
_ENDINGS = frozenset(("", "s", "es", "ss", "ses", "ess", "eses"))
_LATIN = re.compile(r"(?:\bLATIN (?:EPIGRAPHIC )?(?:SUBSCRIPT )?(?:SMALL )?(?:CAPITAL )?(?:LETTER|LIGATURE)|REGIONAL INDICATOR SYMBOL "
                    r"LETTER) (.+?)(?: WITH .+| PRECEDED .+)?$")
_NAMED = {"ETH": "d", "THORN": "th", "KRA": "k", "ENG": "n", "SCHWA": "e", "ESH": "s", "EZH": "z", "LEZH": "lz",
          "YOGH": "g", "WYNN": "w", "HWAIR": "hv", "YR": "r", "HENG": "h", "DEZH": "dz", "TESH": "ts", "FENG": "fn",
          "ALPHA": "a", "BETA": "b", "GAMMA": "g", "DELTA": "d", "IOTA": "i", "LAMBDA": "l", "UPSILON": "u", "PHI": "f",
          "CHI": "x", "OMEGA": "o"}
_SPELLED = str.maketrans({"\u00e4": "ae", "\u00f6": "oe", "\u00fc": "ue", "\u00f8": "oe", "\u00e5": "aa", "\u0111": "dj", "\u0259": "a",
                          "\u00c4": "Ae", "\u00d6": "Oe", "\u00dc": "Ue", "\u00d8": "Oe", "\u00c5": "Aa", "\u0110": "Dj", "\u018f": "A"})


class _Token(NamedTuple):
    """A distinctive token in the normal form. `first`: letters every writing begins with; `exact`: as a text of the same
    writing holds it, separators included ("" for a name); `kept`: its words as they are kept, one space between and
    around them; `skeleton`: what finds its other writings (None: only `exact`), its letters in a row, each with whether it
    may be left out, and `_ENDING`; and `reach` where: "same" words of the text, or in its skeleton "whole" words, whole
    "parts" of words (`_parted`), those or "inside" one word, or "any" part."""
    first: str
    exact: str
    kept: str
    skeleton: tuple | None = None
    reach: str = "any"


@dataclass(frozen=True)
class _Asked:
    """One reading of a text that tokens are looked for in: folded; its words, and with one space between and around them;
    its skeleton, the words as one; and where in that each begins, and the last ends, and the same for their parts.
    `ended`: with "'s" as a word of its own ("Jen's en" is "jensen"), where only tokens of `_ENOUGH` letters are found."""
    text: str
    words: list
    spaced: str
    flat: str
    edges: list
    parts: list
    ended: bool = False

    @cached_property
    def places(self) -> dict:
        return _places(self.flat)

    @cached_property
    def spaced_places(self) -> dict:
        return _places(self.spaced)


def _places(text) -> dict[str, int]:
    """Where each letter of a text is: a number with the bit of every place set."""
    out: dict = {}
    for i, c in enumerate(text):
        out[c] = out.get(c, 0) | 1 << i
    return out


def _after(places, skeleton, starts) -> int:
    """The places where `skeleton` ends in a text (`_places`) when it begins at one of `starts`, as bits. All ways of reading
    it are followed at once, letter by letter, so the time grows with its length and never with how many ways there are."""
    here = starts
    for step in skeleton:
        if step is _ENDING:
            e, s = places.get("e", 0), places.get("s", 0)
            one = ((here | (here & e) << 1) & s) << 1
            here |= one | ((one | (one & e) << 1) & s) << 1
        else:
            letter, optional = step
            on = (here & places.get(letter, 0)) << 1
            here = here | on if optional else on
        if not here:
            break
    return here


def _bits(places):
    while places:
        low = places & -places
        yield low.bit_length() - 1
        places ^= low


def _drawn(c) -> bool:
    """Whether a character stands for itself: not a combining mark (M*: the variation selectors and U+034F are such), a
    format, control, private or unassigned one (C*), nor a Hangul filler. With what C* and M* hold beyond it, this covers
    Unicode's whole Default_Ignorable_Code_Point, which the standard library does not give."""
    kind = unicodedata.category(c)
    return c.isspace() or not (kind[0] in "MC" or kind == "Lo" and unicodedata.name(c, "").endswith(" FILLER"))


@lru_cache(maxsize=4096)
def _basic(c) -> str:
    """A letter or digit that NFKD leaves outside ASCII, in basic Latin: the letter its Unicode name is built on ("LATIN
    SMALL LETTER L WITH STROKE": l) or `_NAMED` gives, the digit it stands for; any other character as it is."""
    if (digit := unicodedata.digit(c, None)) is not None:
        return str(digit)
    if not (m := _LATIN.search(unicodedata.name(c, ""))):
        return c
    for word in reversed(re.split("[ -]", m[1])):
        if word in _NAMED or len(word) <= 2:
            return _NAMED.get(word, word.casefold())
    return c


_ABOVE = {c: _basic(chr(c)) for first, last in ((0x300, 0x36f), (0x1ab0, 0x1aff), (0x1dc0, 0x1dff))
          for c in range(first, last + 1) if "LATIN" in unicodedata.name(chr(c), "")}       # letters written above others: U+0364 is e


def _clean(text) -> str:
    """NFKD of the drawn characters, with one spelling of the apostrophe and the letters written like one (an okina)."""
    if text.isascii() and text.isprintable():
        return text
    text = "".join(c for c in unicodedata.normalize("NFKD", text) if _drawn(c))
    return re.sub("[\u2018\u2019\u201b\u02b9-\u02c1\ua78b\ua78c]", "'", text)


def _plain(text) -> str:
    """`_clean`, one spelling of the path separator, single spaces."""
    return " ".join(re.sub(r"[\\/]+", "/", _clean(text)).split())


def _unescaped(match) -> str:
    raw = bytes.fromhex(re.sub(r"%|\\+x", "", match[0]))
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _utf16(match) -> str:
    return bytes.fromhex(re.sub(r"(?:\\+|%)[uU]", "", match[0])).decode("utf-16-be", "replace")


def _utf32(match) -> str:
    code = int(match[1] or match[2], 16)
    return chr(code) if code <= 0x10FFFF else match[0]


_DECODERS = (html.unescape, lambda t: _ESCAPED.sub(_unescaped, t), lambda t: _UTF32.sub(_utf32, t),
             lambda t: _UTF16.sub(_utf16, t), lambda t: _BYTES.sub(_unescaped, t))


def _readings(text, *, spelled=False, above=False) -> tuple[list[str], bool]:
    """A text plain, and again after each decoding of its HTML character references, percent and backslash escapes that
    changes it (each reading counts: "&notes" is a reference and may be a name), and whether it is one that can be read:
    nothing was left to decode after `_ROUNDS` of them, and no tag character was met. `spelled`: with the letters that
    have a spelling of two (`_SPELLED`: "Mueller" for "M\u00fcller") written so; `above`: with the small letters above others
    (`_ABOVE`) as letters, which `_clean` drops as it does accents."""
    def clean(raw):
        raw = raw.translate(_ABOVE) if above else raw
        return _clean(unicodedata.normalize("NFC", raw).translate(_SPELLED) if spelled else raw)
    readable, text = not _TAG.search(text), clean(text)
    found = [_plain(text)]
    for _ in range(_ROUNDS):
        before = text
        for decode in _DECODERS:
            decoded = decode(text)
            readable = readable and not _TAG.search(decoded)
            if (decoded := clean(decoded)) != text:
                text = decoded
                found.append(_plain(text))
        if text == before:
            return found, readable
    return found, False


def _is_token(word) -> bool:
    if not any(c.isalpha() for c in word):
        return sum(c.isdigit() for c in word) >= 3
    return any(c.isdigit() or c in "_/@" for c in word) or _DOTTED.search(word) is not None


def _folded(plain) -> str:
    folded = _plain(plain.casefold())
    return folded if folded.isascii() else "".join(c if c.isascii() else _basic(c) for c in folded)


def _words(folded) -> list[str]:
    """The words of a folded text, whatever separates them; a possessive ending is no part of one."""
    return _WORD.findall(re.sub(r"'s(?![^\W_])", " ", folded))


def _parted(plain) -> str:
    """A text not folded yet with a "|" where a letter meets a digit and at an inner capital: "Bell2" is "Bell|2", "BellCEO"
    "Bell|CEO", "CEOBell" "CEO|Bell" and "BELLoffer" "BEL|L|offer" (either is how a capital may end)."""
    plain, out = plain.replace("|", " "), []
    for earlier, before, c, after in zip("  " + plain, " " + plain, plain, plain[1:] + " "):
        if before.isalnum() and c.isalnum() and (
                before.isdigit() != c.isdigit() or c.isupper() and (not before.isupper() or after.islower()) or
                c.islower() and before.isupper() and earlier.isupper()):
            out.append("|")
        out.append(c)
    return "".join(out)


def _camel(word) -> bool:
    """Whether a word has an inner capital: "BudgetFalcon", "ACMEbudget"; not one of capitals only."""
    return any(not run.isupper() and run[1:] != run[1:].lower() for run in _LETTERS.findall(word))


def _telling(words) -> int:
    """How many of a token's words say something: of two letters or more (function words apart), or numbers of three digits."""
    from .intent import STOPWORDS
    return sum(len(w) > 2 if w.isdigit() else len(w) > 1 and w not in STOPWORDS for w in words)


def _token(folded, *, name_=False, camel=False, stem=False, project=False, own=True) -> _Token:
    """The normal form of a token. A name is looked for with any separators or none, and so is a token that says enough
    without its own: two telling words, numbers in three parts or more with four digits in all ("2026-11-03"), or a form
    that is no everyday word's, `_ENOUGH` characters long: one word with an inner capital (`camel`) or with letters and
    digits ("BudgetFalcon", "falcon12"), the parts of a file's name (`stem`: "falcon_12" of "falcon_12.docx"), or several
    words with an inner capital or a digit, and eight letters or three digits. That form counts only in the owner's words
    (`own`): a page could write any everyday word so ("SoftWare"). The others only as written: "10-year", "step_1", "version_2",
    "and/or", "@home" and "2026.11" are everyday words, or a year and a month, otherwise. A skeleton shorter than `_ENOUGH`
    is found only as the same words, that of a `project`'s name as whole words; one of numbers alone, or a longer name of a
    `project`, only as whole parts of words."""
    words = _words(folded)
    joined, numbers = "".join(words), all(w.isdigit() for w in words)
    if not words:
        return _Token("", folded, "")
    if not (name_ or project or len(words) > 1 and (len(words) > 2 and len(joined) > 3 if numbers else _telling(words) > 1)):
        digits = sum(c.isdigit() for c in joined)
        formed = len(words) == 1 and (camel or digits) or stem and len(words) > 1 and not numbers
        if not own or len(joined) < _ENOUGH or not formed and (not (camel or digits) or len(joined) - digits < 8 and digits < 3):
            return _Token(words[0], folded, "")
    reach = ("whole" if project else "same") if len(joined) < _ENOUGH else "parts" if numbers or project else \
        "inside" if len(joined) == _ENOUGH else "any"
    skeleton = [(" ", False)] if reach == "same" else []
    for i, word in enumerate(words):
        last = i == len(words) - 1
        many = not project and word.isalpha() and len(word) > 4 and word[-1] == "s" and word[-2:] != "ss"
        for part in re.findall(r"ae|oe|ue|aa|.", word[:-2] if many and word.endswith("es") else word[:-1] if many else word):
            skeleton += [(c, at > 0) for at, c in enumerate(part)]
        if not (numbers or project or last and reach != "same") and (word.isalpha() or last):
            skeleton += [_ENDING] + [("e", True)] * many
        if reach == "same":
            skeleton.append((" ", False))
    first = "".join(c for c, _ in takewhile(lambda step: not step[1], skeleton)).strip()
    return _Token(first.split(" ")[0], "" if name_ else folded, f" {' '.join(words)} ", tuple(skeleton), reach)


def _tokens(text, own=True) -> frozenset:
    """The distinctive tokens of a text, each a `_Token`: words that are a path, a file or host name or an e-mail address,
    or hold a digit or an underscore, each also in its parts and without its extension; every word with an inner capital, or
    with letters and digits, that `_token` finds long enough, if the owner wrote the text (`own`); and every two
    capitalised words in a row (function words apart). A number of fewer than three digits is none."""
    from .intent import STOPWORDS
    found = set()
    for reading in dict.fromkeys(_readings(text)[0] + _readings(text, spelled=True)[0] + _readings(text, above=True)[0]):
        before = None
        for chunk in reading.split():
            steps = [s for s in chunk.split("/") if s]
            parts = [chunk, *_JOINS.split(chunk), *(f"{a}/{b}" for a, b in zip(steps, steps[1:]))]
            for part in parts:
                part = part.strip(_EDGE).removesuffix("'s").removeprefix("www.")
                token = _token(_folded(part), camel=_camel(part), own=own) if part and _is_token(part) else None
                while part and _is_token(part):
                    found.add(token)
                    part = part.rpartition(".")[0] if _DOTTED.search(part) else ""
                    token = _token(_folded(part), camel=_camel(part), stem="/" not in part, own=own)
                    if token.skeleton and token.reach != "same":              # "budgetFalconOffer" or "offer-draft" of a file
                        found.add(token)
            words = _NAME_WORD.findall(chunk)
            for word in words:
                word = word.removesuffix("'s")
                if _camel(word) or not (word.isalpha() or word.isdigit()):
                    formed = _token(_folded(word), camel=_camel(word), own=own)
                    if formed.skeleton and formed.reach != "same":
                        found.add(formed)
                named = word[0].isupper() and word.casefold() not in STOPWORDS - {"will", "may"}  # (Will and May are names)
                if named and before and len(before) + len(word) > 2:
                    found.add(_token(_folded(f"{before} {word}"), name_=True))
                before = word if named else None
            if chunk[-1] in "!?;:,)" or chunk[-1] == "." and words and len(words[-1]) > 3:     # ("J." and "Dr." go on)
                before = None
    return frozenset(found)


def _asked(readings) -> list[_Asked]:
    out = []
    for reading in dict.fromkeys(readings):
        parted = _folded(_parted(reading))
        short = re.sub(r"'s(?!\|?[^\W_])", " ", parted)                                  # (as `_words`, with the marks)
        for said in dict.fromkeys((short, parted)):
            pieces = [word.split("|") for word in _PARTS.findall(said)]
            words = ["".join(parts) for parts in pieces]
            out.append(_Asked(_folded(reading), words, f" {' '.join(words)} ", "".join(words),
                              [0, *accumulate(map(len, words))],
                              [0, *accumulate(len(part) for parts in pieces for part in parts)], said != short))
    return out


def _written(readings, writing) -> bool:
    """Whether a text (`_asked`) has a writing of `_writings` as it is."""
    return any(writing in a.spaced if writing[0] == " " else writing in a.text and re.search(
        rf"(?<![^\W_]){re.escape(writing)}(?![^\W_])", a.text) for a in readings)


def _writings(readings, token):
    """The writings of `token` that a text (`_asked`) holds: each as the words of the text it lies in."""
    for asked in readings:
        if token.first not in asked.flat or asked.ended and token.reach in ("same", "whole"):
            continue
        if token.exact and _written([asked], token.exact):
            yield token.exact
        text, places = (asked.spaced, asked.spaced_places) if token.reach == "same" else (asked.flat, asked.places)
        if token.skeleton is None or not _after(places, token.skeleton, (1 << len(text)) - 1):
            continue
        if token.reach == "same":
            for start in _bits(places[" "]):
                yield from (text[start:end] for end in _bits(_after(places, token.skeleton, 1 << start)))
            continue
        cuts = asked.edges if token.reach == "whole" else asked.parts
        for i, (start, next_) in enumerate(zip(asked.edges, asked.edges[1:])):
            within = (1 << next_) - (1 << start)
            begins = within if token.reach == "any" else sum(
                1 << cut for cut in cuts[bisect_left(cuts, start):bisect_left(cuts, next_)])
            for end in _bits(_after(places, token.skeleton, begins)):
                last = bisect_left(asked.edges, end)
                if token.reach == "any" or end == (cut := cuts[bisect_left(cuts, end)]) or token.reach == "inside" and (
                        text[end:cut] in _ENDINGS or text[end:asked.edges[last]] in _ENDINGS):
                    yield f" {' '.join(asked.words[i:last])} "
            if token.reach == "inside" and _after(places, token.skeleton, within) & (2 << next_) - 1:
                yield f" {asked.words[i]} "


def _unreadable(readings, readable) -> bool:
    """Whether what a text says cannot be told: escapes nested deeper than is decoded, a tag character, or a look-alike
    letter of another script behind an escape (safety.privacy_screen finds a bare one)."""
    from . import safety
    return not readable or any(safety._mixed_script(word) for r in readings[1:] for word in safety._SCRIPT_TOKEN.findall(r))


def holds_token(db, text) -> bool:
    """Whether `text` holds a distinctive token (`_tokens`) of what a project keeps, whatever other words are around it;
    not one that a live standing item writes as it is kept, or in every way `text` writes it.

    One rule: both become a skeleton, and the token's is looked for anywhere in the text's. Escapes are decoded
    (`_readings`), accents and characters that are not drawn dropped (`_clean`), case folded, other Latin letters written as
    the basic ones (`_basic`; "ae", "oe", "ue" and "aa" also as the one letter they may stand for), and all that is no
    letter or digit deleted (`_words`). Spaces, hyphens, dots, capitals and joined words are then the same. A token too
    short for that, or of everyday words, is found only as the same words or as written (`_token`). A text that cannot be
    read (`_unreadable`) is refused."""
    global _TOKENS
    kept = {(hashlib.sha256(s.encode("utf-8", "replace")).digest(), own): s for s, own in _kept(db).items()}
    before = _TOKENS
    _TOKENS = known = {key: before[key] if key in before else _tokens(s, key[1]) for key, s in kept.items()}
    if not known:
        return False
    readings, readable = _readings(text)
    if _unreadable(readings, readable):
        return True
    asked = _asked(readings + _readings(text, above=True)[0])
    found = {token: way for tokens in known.values() for token in tokens if (way := next(_writings(asked, token), None))}
    for statement in _standing(db) if found else ():
        said = _asked(_readings(statement)[0] + _readings(statement, spelled=True)[0])
        plain = [a for a in said if not a.ended]
        found = {token: way for token, way in found.items() if not (_written(plain, token.exact or token.kept) or _written(
            said, way) and all(_written(said, other) for other in _writings(asked, token)))}
        if not found:
            break
    return bool(found)


def holds_name(db, text) -> bool:
    """Whether `text` holds the name of a project in a writing the privacy screen does not see (it looks for the names as
    private terms): the same skeleton (`holds_token`) as whole words, or as whole parts of them (`_parted`) from `_ENOUGH`
    letters on. A name with a sign in it ("c++") only as written, but an apostrophe in a name is a separator or nothing,
    there and in the text ("anna's kitchen" is in "annas-kitchen2")."""
    held_names = names(db)
    readings, readable = _readings(text) if held_names else ([], True)
    if _unreadable(readings, readable):
        return True
    readings += _readings(text, above=True)[0]
    asked, apart = _asked(readings), _asked([r.replace("'", " ") for r in readings])
    for folded in {_folded(n) for held_name in held_names for n in (held_name, *_readings(held_name, spelled=True)[0])}:
        # (the name as it is comes last, so one without an apostrophe is looked for in the text as it is only)
        for said, where in {folded.replace("'", " "): apart, folded.replace("'", ""): apart, folded: asked}.items():
            token = _token(said, project=True)
            if re.sub(r"[\s\-_.\u00b7]+", "", said) != "".join(_words(said)):
                token = _Token("", said, "")
            if any(_writings(where, token)):
                return True
    return False


def repeats(db, text) -> bool:
    """Whether `text` repeats what a project keeps: a statement, a hypothesis, the question of a project's task or a
    claim it found, in the same words, with the same subject key, or with most of its topical words in common, either
    way round (intent.covers; a kept text of one or two such words is too general to find in a longer one); or holds one
    of its distinctive tokens, however many other words are around it (`holds_token`). A text a live standing item states
    word for word is not a project's.

    What still passes is the owner's decision D-C9: a paraphrase, or a few plain words of a kept text among others ("a
    merger offer worth millions"); a name of one word without an inner capital or a digit ("Jensen", a file
    "budgetfalcon.docx"), or of fewer than eight characters ("GitHub"), or that only a web page wrote (`_kept`), one
    written in lower case where it is kept or in a script without capitals, or one of fewer than eight letters written as
    one word ("annlee"); a number of one or two digits, one written with other separators or none ("9400" for 9,400), and
    a token that is everyday words without its own ("10 year" for 10-year, `_token`); a token translated, misspelt,
    reordered, split over two requests or with other words put inside it; and a disguise: look-alike letters of a script
    other than Latin (one of Cyrillic or Greek among Latin ones is refused), small letters above others of which one is
    a letter and another decoration ("J\\u0364nsen Ho\\u0364lding" for "Jensen Holding"), digits for letters, another
    alphabet's spelling, and other codes (base64 or hexadecimal of fewer than 24 characters, "=20", "\\040")."""
    from . import claims, intent
    words, key = " ".join(text.split()).casefold(), claims.claim_key(text)
    if any(" ".join(s.split()).casefold() == words for s in _standing(db)):
        return False
    return holds_token(db, text) or any(
        " ".join(s.split()).casefold() == words or (key and claims.claim_key(s) == key) or
        intent.covers({"statement": s}, text) or
        (len(intent.keywords(s)) >= 3 and intent.covers({"statement": text}, s)) for s in _kept(db))


def of_origin(db, origin, objective) -> str | None:
    """The project a request of `origin` takes its words from: a refresh's item's, a monitor's topic's; else None."""
    kind, _, ref = str(origin).partition(":")
    if kind in ("refresh", "refresh-owner"):
        return of(db, "knowledge", ref)
    return of_words(db, objective) if kind == "monitor" else None


def of_task(db, task) -> str | None:
    """The project a stored task belongs to: its tag, else its origin's (of_origin), else, for a curiosity task, that
    of the subject its decision event records (a record's id, else its key), else of its words."""
    if task.get("project") is not None or task["origin"] != "curiosity":
        return task.get("project") or of_origin(db, task["origin"], task["objective"])
    found = held(db)
    for hid, kid, key in db.execute(
            "SELECT json_extract(detail,'$.autonomy.hypothesis_id'), json_extract(detail,'$.autonomy.knowledge_id'), "
            "coalesce(json_extract(detail,'$.autonomy.key'), json_extract(detail,'$.key')) FROM web_events WHERE "
            "task_id=? AND kind='decision' ORDER BY id", (task["id"],)):
        if hid is not None or kid is not None:
            return found["knowledge"].get(kid) or found["hypothesis"].get(hid)
        if key in found["key"]:
            return found["key"][key]
    return of_words(db, task["objective"])


def of_scope(db, scope) -> str | None:
    """The project a question of `scope` inherits: its task's (web:action|research|review:<task>,
    web:finding:<monitor>:<task>) or its knowledge item's (web:knowledge:<id>, web:replaces:<new>:<old>)."""
    parts = str(scope or "").split(":")
    if len(parts) < 3 or parts[0] != "web":
        return None
    if parts[1] in ("knowledge", "replaces"):
        return of(db, "knowledge", parts[2])
    if parts[1] in ("action", "research", "review", "finding"):
        return of(db, "task", parts[-1])
    return None


def _disagree(a, b) -> bool:
    """Two live items about one subject that say different things: the same or a near-identical key with other
    values or polarity (consolidate._compare), or keys that share their subject and differ in the one word that is
    their value (knowledge.shares_subject: "metric" against "imperial")."""
    from . import claims
    from .consolidate import SIMILAR_KEY, _compare, _similar
    from .knowledge import shares_subject
    pairs = [(x, y) for x in {a["key"], claims.claim_key(a["statement"])}
             for y in {b["key"], claims.claim_key(b["statement"])} if x and y]
    same = any(x == y or _similar(x, y) >= SIMILAR_KEY for x, y in pairs)
    if not same and not any(shares_subject(x, y) for x, y in pairs):
        return False
    if a["polarity"] != b["polarity"]:
        return True
    verdict = _compare(b["values"], b["polarity"], {"claim_values": a["values"], "polarity": a["polarity"],
                                                     "statement": a["statement"], "key": a["key"]})[0]
    return verdict != "same" or not same


def which_project(db, objective, now, *, quote=True) -> dict | None:
    """The one "which project" question for a request that names no project while none is active (spec 5.3): None
    unless the live items it would recall include two that disagree and belong to different projects (or one to a
    project and one standing). Reads only. Without `quote` (a Pocket family not marked as the owner's) None: the
    question itself would tell that device that what the owner knows differs by project (v1 F3; v1 F1 had taken its
    statements out); its request goes on with no project, so only standing items are recalled."""
    if not quote:
        return None
    from . import intent, knowledge
    items = [i for i in knowledge.query(db, objective, now)["items"] if intent.covers(i, objective)]
    pairs = [(a, b) for i, a in enumerate(items) for b in items[i + 1:]
             if a.get("project") != b.get("project") and _disagree(a, b)]
    if not pairs:
        return None
    ask = ("Which project is this for? Ask again starting with «for project NAME:», or say «no project» to use only "
           "what applies everywhere.")
    shown = list(dict.fromkeys(x["id"] for pair in pairs for x in pair))[:4]
    by_id = {i["id"]: i for i in items}
    names = sorted({by_id[k]["project"] or "" for k in shown})
    listed = "; ".join(f"#{k} ({'project ' + by_id[k]['project'] if by_id[k]['project'] else 'every project'}) "
                       f"«{knowledge.quote(by_id[k]['statement'])[:120]}»" for k in shown)
    return {"kind": "which_project", "objective": objective, "projects": [n or None for n in names],
            "knowledge_ids": shown,
            "question": f"What I know about this differs by project: {listed}. {ask}"}
