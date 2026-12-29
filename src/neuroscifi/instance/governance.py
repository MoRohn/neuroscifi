"""Forgetting, expiry and promotion with a dependency cascade.

Every destructive operation runs in one `write()` transaction: the evidence rows are deleted, only a
payload-free tombstone remains, checkpoints that may contain the rows are marked stale, a belief revision
records that conclusions changed, and the effects are written to `deletion_log`. Open questions are not
closed here: the executive closes questions whose premise disappeared on its next recorded decision.

Derived memory is scrubbed in the same transaction. A camera or word root with no evidence row left is
replaced in belief_revisions, pending and decisions by `camera:#<digest>` or `partner:#<digest>`
(digest = sha256(instance_id ":" root)[:16], recorded in forgotten_roots), its changepoints rows are
deleted (a change of a root with no evidence is meaningless), epoch_links naming it in a segment are deleted,
and revision causes naming a removed event id become `evidence:#forgotten`. Forgetting an epoch also deletes
that epoch's changepoints, every link from or to it, its graph-context association and its population streams
(a deleted stream marks every checkpoint stale; sweep also expires streams). An epoch that continues an epoch losing evidence pools
fewer events on its next read; it gets a belief revision too. After the commit the WAL is checkpointed and truncated so no
old frame keeps the payload; a reader that blocks this is reported as effects["wal_checkpoint"] = "busy".
Every forget also removes, in its transaction, the imagined records (ADR-049) derived from what it removed
(imagined.purge_orphans; effects["imagined_removed"], absent while zero).
"""
from contextlib import closing
import hashlib
import json
import os
import re
from pathlib import Path
import secrets
import sqlite3

from ..mcs import lineage
from . import imagined, store
from .errors import Gone, NotFound, ValidationError
from .schema import SLEEP_INTEGER_KINDS, SLEEP_REF_ID, SLEEP_REF_TABLES, has_consolidated

REASONS = ("forgotten", "expired", "epoch_forgotten", "partner_forgotten")
MAX_ROWID = 2 ** 63 - 1       # SQLite's largest integer: a larger id cannot be bound, let alone exist
# Forgets whose deletion_log row names a scope by its digest label and which delete that scope's changepoints in
# every epoch; checkpoints._replay deletes them in an older copy too (replay_scope_forgets).
SCOPE_KINDS = ("camera", "partner")
FORGOTTEN_CAUSE = "evidence:#forgotten"
_KIND = {"camera": "camera", "word": "partner"}  # evidence channel -> label kind
_LABEL = r"(?:camera|partner):#[0-9a-f]{16}"
_MAP_KIND = {"sensors": "camera", "partners": "partner"}  # compute() maps keyed by root


def root_digest(instance_id, root):
    """Stable, instance-salted pseudonym of a root. It hides the name from a reader who does not know it, but the salt
    (the instance id, in `meta` birth) is in the same file: anyone holding the file can confirm a guessed name by
    computing its digest (forget_rules GAPS relabels_confirmable_by_guess). A bare hash would be confirmable without
    the file."""
    return hashlib.sha256(f"{instance_id}:{root}".encode()).hexdigest()[:16]


def _dump(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def name_forms(root):
    """The spellings of a root the prose scrub matches: as taught, with its first letter capitalised, in title case
    and in capitals: the ways a text writes a name. Not lowercase (unless taught so): a name that is also a common
    word ("Will", "May", "Python") is written lowercase where it is that word, and the scrub must not rewrite it
    there. Keys hold the lowercase forms (_key_forms) and entities are compared casefolded (_named_entities)."""
    return sorted({root, root[:1].upper() + root[1:], root.title(), root.upper()}, key=lambda f: (f != root, f))


def _scrubber(roots, *, scoped=False, any_case=False, spellings=None):
    """roots: {root: (kind, digest)}. Returns text -> text replacing each root by its label; given a dict `found`
    (text, found), it also records there each spelling it relabelled, with its root.

    `camera:<root>` / `partner:<root>` keep their own prefix; a bare root takes the kind it was forgotten as.
    Matches need a non-word boundary on both sides so a short root does not rewrite unrelated words, and
    existing labels are left untouched. A bare root is matched in its name_forms (as taught, capitalised, title case,
    capitals) and in `spellings` ({spelling: root}, exactly as written: a registry's own spelling of the root in its
    record's text, _RegistryCopies.prose_of); any_case=True matches it in any case (an entity's name, whose identity
    is its casefolded form: _named_entities).

    scoped: only the root's forgotten kind goes, because the other channel still holds the name: `<kind>:<root>`
    (and, for a partner, the executive's "partner <root>"); a bare root is left, since it may name the other one.
    """
    alternatives = "|".join(re.escape(r) for r in sorted(roots, key=len, reverse=True))
    if scoped:
        pattern = re.compile(rf"{_LABEL}|(?<![\w-])(camera:|partner:|partner )({alternatives})(?![\w-])")

        def label(match):
            if match.group(2) is None:
                return match.group(0)
            kind, digest = roots[match.group(2)]
            prefix = match.group(1)
            if prefix[:-1] != kind:
                return match.group(0)
            return f"{kind}:#{digest}" if prefix.endswith(":") else f"partner {kind}:#{digest}"

        return lambda text: pattern.sub(label, text)
    spelled = {}            # each spelling -> its root (a root's own spelling first, when two roots share one)
    for root in sorted(roots):
        spelled[root] = root
    for root in sorted(roots):
        for form in name_forms(root):
            spelled.setdefault(form, root)
    for spelling, root in sorted((spellings or {}).items()):
        spelled.setdefault(spelling, root)
    folded = {}
    for root in sorted(roots):
        folded.setdefault(root.casefold(), root)
    alternatives = "|".join(re.escape(r) for r in sorted(spelled, key=len, reverse=True))
    pattern = re.compile(rf"{_LABEL}|(?<![\w-])(?:(camera|partner):)?({alternatives})(?![\w-])",
                         re.IGNORECASE if any_case else 0)

    def root_of(match):
        return None if match.group(2) is None else spelled.get(match.group(2)) or folded.get(match.group(2).casefold())

    def label(match):
        root = root_of(match)
        if root is None:
            return match.group(0)
        kind, digest = roots[root]
        return f"{match.group(1) or kind}:#{digest}"

    def scrub(text, found=None):
        if found is None:
            return pattern.sub(label, text)

        def noted(match):
            if (root := root_of(match)) is not None:
                found[match.group(2)] = root
            return label(match)
        return pattern.sub(noted, text)

    return scrub


def _scrub_value(value, roots, sub, kind=None, *, scoped=False, keyed=None, skip=()):
    """keyed: the key relabelling (_key_scrubber) for a "key" field, where the product copies a subject key; skip:
    fields left as they are (a source's URL and domain: _SOURCE_FIELDS)."""
    if isinstance(value, dict):
        out = {}
        for key, item in value.items():
            if kind is not None and key in roots and (not scoped or roots[key][0] == kind):
                new_key = f"{kind}:#{roots[key][1]}"
            else:
                new_key = sub(key)
            if key in skip:
                out[new_key] = item
            elif key == "key" and keyed is not None and isinstance(item, str):
                out[new_key] = keyed(item)
            else:
                out[new_key] = _scrub_value(item, roots, sub, _MAP_KIND.get(key), scoped=scoped, keyed=keyed,
                                            skip=skip)
        return out
    if isinstance(value, list):
        return [_scrub_value(item, roots, sub, scoped=scoped, keyed=keyed, skip=skip) for item in value]
    if isinstance(value, str):
        prefix, _, rest = value.partition(":")
        if prefix in ("camera", "partner") and rest in roots and (not scoped or roots[rest][0] == prefix):
            return f"{prefix}:#{roots[rest][1]}"
        if value in roots and not scoped:
            return f"{roots[value][0]}:#{roots[value][1]}"
        return sub(value)
    return value


def _scrub_text(text, roots, sub, *, as_json=False, scoped=False, keyed=None, skip=(), rules=None):
    """A JSON object or array is scrubbed value by value and written back only when a value changed (a value naming
    nothing keeps its bytes); rules: a column's own rules for a JSON object (_flags_scrubber, _baseline_scrubber).
    Text that is not a JSON object or array (a damaged JSON value too) is scrubbed as prose."""
    if text is None:
        return None
    if as_json:
        try:
            parsed = json.loads(text)
        except ValueError:
            parsed = None
        if isinstance(parsed, (dict, list)):
            new = rules(parsed) if rules is not None and isinstance(parsed, dict) else \
                _scrub_value(parsed, roots, sub, scoped=scoped, keyed=keyed, skip=skip)
            return text if new == parsed else _dump(new)
    return _scrub_value(text, roots, sub, scoped=scoped)


def _relabel_tokens(tokens, roots, forms, partial=()):
    """tokens (a list) with each root whose key forms (_key_forms; forms: {root: groups}) all appear among them
    relabelled: one label where the first of them stood, the others dropped. A root in `partial` (its claim held the
    whole name: _partial_keys) is relabelled by the groups that are there, however few."""
    for root, groups in forms.items():
        hit = [next((i for i, t in enumerate(tokens) if isinstance(t, str) and t in group), None) for group in groups]
        if root in partial:
            hit = [i for i in hit if i is not None]
        if not hit or None in hit:
            continue
        drop = set(hit)
        tokens = [f"{roots[root][0]}:#{roots[root][1]}" if i == min(drop) else t
                  for i, t in enumerate(tokens) if i not in drop or i == min(drop)]
    return tokens


def _bare(text):
    """An outlet key's form of text (webcortex.claims._name_key without its prefix), a label kept whole."""
    return "".join(part if re.fullmatch(_LABEL, part) else re.sub(r"[^a-z0-9]", "", part.lower())
                   for part in re.split(f"({_LABEL})", text))


def _credited_runs(text, wanted, sub):
    """{outlet key: relabelled key} for the outlet keys in `wanted` that a credit in `text` (the claim's own sentence,
    before the text scrub) built from a run of words naming a forgotten root at word boundaries inside a longer
    outlet name: "according to Zqkestrel Labs" -> `name:zqkestrellabs` -> `name:partner:#<digest>labs`. The run is
    found as webcortex.claims.attribution_keys makes its key (up to five words, a possessive 's dropped)."""
    words = list(re.finditer(r"[\w&'’-]+", text or ""))
    out = {}
    for i in range(len(words)):
        for j in range(i, min(i + 5, len(words))):
            run = text[words[i].start():words[j].end()]
            run = re.sub(r"['’]s$", "", run)
            key = "name:" + re.sub(r"[^a-z0-9]", "", run.lower())
            if key in wanted and key not in out and (named := sub(run)) != run:
                out[key] = "name:" + _bare(named)
    return out


def _flags_scrubber(roots, sub, folded, site_named, record_ids):
    """(parsed flags, row) -> flags with each forgotten root relabelled, for a claim's flags (webcortex.claims
    extract_claims and stamp_origins write them); row: the claim's stored values before this scrub (and, as "prose",
    its registry record's prose scrub: _RegistryCopies.prose_of). Each holds a root in the form the product wrote it
    in:
      subject        the question's word stems the statement's key holds: tokens of the key, relabelled as the key's
                     are (_relabel_tokens over _key_forms, after `sub`; partially when the key is: _partial_keys);
      origin, credited  outlet keys "name:<normalised name>" (an attribution line's or a credit's outlet: words the
                     page wrote): the root's own normalised form (claims._name_key, so case, hyphens and spaces are
                     gone) becomes "name:<kind>:#<digest>", a credited key the claim's sentence built from the root
                     inside a longer outlet name the same in its place (_credited_runs), any other through `sub`. Kept
                     as it is: a key that is the site name of a stored source (`site_named`: that source's domain
                     keeps the name, and so the credit keeps grouping with it), an origin key "site:<host>" or
                     "doc:<url>" (a source's identity, as URLs and domains);
      package        a registry record's name (the registry's own spelling) in a registry record's statement
                     (claims.REGISTRY_RECORDS): the root in any case with the scrub's word boundaries (`folded`, as an
                     entity's normalised name); in any other claim's flags, as prose;
      record_id      a record's identity, as every copy of it is (`record_ids`: _RecordIds);
      derivation     stays: its "cites" are other pages' site labels (a host's identity) and "echo" a boolean;
      anything else  (primary_subject, a provider's words) as prose, through `sub` (the claim's registry record's
                     prose scrub for a claim of a registry record).
    What stays of a root without word boundaries: forget_rules GAPS names_without_word_boundaries."""
    from ..webcortex import claims
    forms = {root: groups for root in sorted(roots) if (groups := _key_forms(root))}
    names = {}
    for root in sorted(roots):
        if key := _outlet_key(root):
            names.setdefault(f"name:{key}", f"name:{roots[root][0]}:#{roots[root][1]}")
    bodies = sorted({key[len("name:"):] for key in names})

    def scrub(parsed, row):
        runs = {}
        credited = parsed.get("credited")
        if isinstance(credited, list):
            wanted = {v for v in credited if isinstance(v, str) and v not in names and
                      any(b in v[len("name:"):] for b in bodies) and v.startswith("name:")}
            if wanted:
                runs = _credited_runs(row.get("text"), wanted, sub)

        def outlet(value):
            if not isinstance(value, str) or value.startswith(("site:", "doc:")):
                return value
            new = names.get(value) or runs.get(value)
            if new is None:
                return sub(value)
            return value if site_named(value) else new

        out = {}
        prose = row.get("prose") or sub
        for key, value in parsed.items():
            if key == "subject" and isinstance(value, list):
                out[key] = _relabel_tokens([_scrub_value(t, roots, sub) for t in value], roots, forms,
                                           row.get("partial", ()))
            elif key in ("origin", "credited") and isinstance(value, list):
                out[key] = [outlet(v) for v in value]
            elif key == "record_id":
                out[key] = record_ids(value)
            elif key == "package":
                out[key] = _scrub_value(value, roots, folded if parsed.get("record") in claims.REGISTRY_RECORDS
                                        else sub)
            elif key == "derivation":
                out[key] = value
            else:       # a key the product does not write is a string like any other
                out[sub(key)] = _scrub_value(value, roots, prose)
        return out

    return scrub


def _record_names(record):
    """The identifier fields of a registry's provider record (_RECORD_NAMES), as its provider writes them
    (webcortex/providers/structured.py): a GitHub release's `name` is the release's title, prose, not one."""
    provider = record.get("provider") or record.get("source")
    github = isinstance(provider, str) and provider.strip().lower() == "github"
    return tuple(k for k in _RECORD_NAMES if not (github and k == "name"))


def _identifiers(record):
    """The values of a registry's provider record's identifier fields (_record_names; a list's items one by one)."""
    values = [record.get(key) for key in _record_names(record)]
    return {v for value in values for v in (value if isinstance(value, list) else [value]) if isinstance(v, str) and v}


def _record_scrubber(roots, sub, folded):
    """(parsed provider record, row) -> record, for a registry source's metadata (webcortex.claims.registry_record):
    its identifiers (_record_names: package, name, repository, tag, advisory id, aliases) and a value equal to one
    of them (a release named as its tag) in any case with the scrub's word boundaries, as a registry claim's are; its
    URL and domain fields stay; a provider label (`provider`, `source`) that is not one the product's providers write
    (_provider_label) in any case, as a statement's is; anything else as the record's prose (`sub(text, ids)`:
    _RegistryCopies.sub)."""
    def scrub(parsed, row):
        names, ids = _record_names(parsed), _identifiers(parsed)

        def prose(text):
            return sub(text, ids)

        def any_case(key, value):
            return key in names or isinstance(value, str) and (value in ids or key in ("provider", "source") and
                                                               not _provider_label(value))
        return {sub(key): value if key in _SOURCE_FIELDS else
                _scrub_value(value, roots, folded if any_case(key, value) else prose) for key, value in parsed.items()}
    return scrub


def _baseline_scrubber(roots, keyed, record_ids):
    """(parsed baseline, row) -> baseline with each forgotten root relabelled, for a monitor's baseline
    (webcortex.scheduler snapshot, merge_baseline): its "claims" map and "seen_keys" list are keyed by a claim's subject
    key, relabelled as every copy of the key is (`keyed`), or by "record:<record id>", relabelled as a claim's
    record_id is (`record_ids`: _RecordIds); its "urls" are sources' identities and stay, and so does anything else. Each key it relabels is
    listed in the baseline's "relabelled" map ({key: {label: n}}; an earlier forget's entries move with their keys):
    n is how many of the key's tokens the label stands for (a subject key: those holding a key form of its root,
    _key_forms; a record id: the root's words), a number, not the name. scheduler.compare takes a label only where
    this map lists it, for that many tokens of the next run's key, and merge_baseline keeps the map for the keys the
    baseline still holds."""
    by_label = {f"{kind}:#{digest}": root for root, (_, digest) in roots.items() for kind in ("camera", "partner")}
    forms = {root: {form for group in _key_forms(root) for form in group} for root in roots}

    def key(value):
        if not isinstance(value, str):
            return value
        if value.startswith("record:"):
            return "record:" + record_ids(value[len("record:"):])
        return keyed(value)

    def widths(old, new):
        return {label: len(by_label[label].split(" ")) if old.startswith("record:") else
                sum(1 for token in old.split(" ") if token in forms[by_label[label]])
                for label in set(re.findall(_LABEL, new)) - set(re.findall(_LABEL, old)) if label in by_label}

    def scrub(parsed, row):
        out = dict(parsed)
        keys = []
        if isinstance(parsed.get("claims"), dict):
            out["claims"] = {key(k): v for k, v in parsed["claims"].items()}
            keys += parsed["claims"]
        if isinstance(parsed.get("seen_keys"), list):
            out["seen_keys"] = [key(k) for k in parsed["seen_keys"]]
            keys += parsed["seen_keys"]
        earlier = parsed.get("relabelled") if isinstance(parsed.get("relabelled"), dict) else {}
        marks = {}
        for k in keys:
            if isinstance(k, str) and ((new := key(k)) != k or k in earlier):
                kept = earlier.get(k) if isinstance(earlier.get(k), dict) else {}
                marks[new] = {**kept, **marks.get(new, {}), **widths(k, new)}
        if marks:
            out["relabelled"] = marks
        return out

    return scrub


class _RecordIds:
    """id -> the id relabelled, for every copy of a record's id (webcortex.claims._record_ids): a claim's flags
    record_id and a monitor's baseline key "record:<id>". An identifier (a registry record's package:, advisory: or
    release: id; an academic record's DOI, arXiv, PubMed or OpenAlex id) holds the name in its provider's spelling,
    lowercased: the root in any case with the scrub's word boundaries (`folded`). An academic record's title id
    (`title:<its title's words, lowercased>`) is prose: the root goes from it where the record's title writes it in a
    written form (`sub`), so "Notes by May on how cells may divide" gives "title:notes by <label> on how cells may
    divide". That is decided from the title of the claims holding the id (`read`, before any of them is rewritten),
    the same for every copy: each claim whose title gives the id adds its relabels to the id as decided so far, so the
    name goes where any of those titles writes it as the name (two papers whose titles share their first 200
    characters, "May" in one where the other has "may"); a title id no claim's title gives is prose as it stands."""

    def __init__(self, roots, sub, folded):
        self.roots, self.sub, self.folded, self.titled = roots, sub, folded, {}

    def read(self, flags_text, title):
        """Decide each title id of a claim's stored flags by the claim's stored title (the record's title), read as
        claims._norm_title reads it (an earlier forget's label there is two words, as in an id made from a title that
        held it), and lined up word by word (_aligned) with the id as decided so far: an earlier claim's labels stand
        for this title's words there."""
        from ..webcortex import text as T
        try:
            flags = json.loads(flags_text or "{}")
        except ValueError:
            return
        ids = flags.get("record_id") if isinstance(flags, dict) else None
        ids = [v for v in (ids if isinstance(ids, list) else [ids]) if isinstance(v, str) and v.startswith("title:")]
        tokens = T.tokens(title, keep_case=True) if ids and isinstance(title, str) else []
        for value in ids:
            body = self.titled.get(value, value)[len("title:"):]
            if (cased := _aligned(tokens, body.split(" "))) is not None:
                self.titled[value] = "title:" + self.sub(cased).lower()        # a label is lowercase

    def __call__(self, value):
        if isinstance(value, list):
            return [self(v) for v in value]
        if isinstance(value, str) and value.startswith("title:"):
            return self.titled.get(value) or self.sub(value)
        return _scrub_value(value, self.roots, self.folded)


def _aligned(tokens, body):
    """The text a title id was made from, recovered from the claim's title (`tokens`: its words as claims._norm_title
    reads them, case kept: an earlier forget's label there is two words) and the id (`body`: its words), or None
    where they do not line up. They line up word for word in lowercase, cut where the id was cut, except:
      - a label in the id stands for one or more words of the title: the label an earlier forget wrote in both (two
        words in the title), or in the id alone, where that forget did not relabel the title: a name joined by a
        hyphen ("Velmora-Smith": claims._norm_title splits it into two words, the prose scrub of the title does not
        see the name there);
      - where the title is longer than the id's 200 characters (in lowercase: "İ" is two characters there), the id's
        last word may be the start of the title's word there, and the title goes on after it. That start keeps the
        title's case, so where it is written as the name ("Mayfield" cut to "May") the prose scrub relabels it: the
        end of an id never reads as the name. Where an earlier forget relabelled that word in the title but not in
        the id (the cut fell inside the name: "Velmora" cut to "velmor", which is not the name), the id's last word
        stands for that label as it is.
    A title that only begins with the id, short of 200 characters, does not give it. Lining the words up keeps the
    case the title writes them in, so a common word equal to the name ("cells may divide") stays even when an earlier
    label stands in the id; matching the name in any case wherever the title and id differ would rewrite it there.
    Of a title longer than 200 characters only the words that start within the id's 200 characters can line up (an
    earlier forget's label counted as a one-letter name, the shortest it can stand for): the rest are not read."""
    lowered = [token.lower() for token in tokens]
    cut = len(" ".join(lowered)) > 200
    if cut:
        keep, start = 0, 0          # the words kept; where the next one starts
        while keep < len(tokens) and start <= 200:
            label = re.fullmatch(_LABEL, ":#".join(lowered[keep:keep + 2])) is not None
            start, keep = start + (2 if label else len(lowered[keep]) + 1), keep + (2 if label else 1)
        tokens, lowered = tokens[:keep], lowered[:keep]
    layer = {0: ()}             # title words lined up -> the text so far, for the id's words read so far
    for j, word in enumerate(body):
        last, after = j == len(body) - 1, {}
        for i, done in layer.items():
            if i < len(tokens) and lowered[i] == word:
                after.setdefault(i + 1, done + (tokens[i],))
            elif cut and last and i < len(tokens) and lowered[i].startswith(word):
                after.setdefault(i + 1, done + (next((tokens[i][:n] for n in range(len(tokens[i]) + 1)
                                                      if tokens[i][:n].lower() == word), word),))
            elif cut and last and re.fullmatch(_LABEL, ":#".join(lowered[i:i + 2])):
                after.setdefault(i + 2, done + (word,))
            if re.fullmatch(_LABEL, word):
                for k in range(i, len(tokens)):
                    after.setdefault(k + 1, done + (word,))
        layer = after
    ends = [i for i in layer if i == len(tokens) or cut]
    return " ".join(layer[min(ends)]) if ends else None


def _registry_claim(flags_text):
    """Whether a claim's stored flags mark a registry record's templated statement (claims.REGISTRY_RECORDS)."""
    from ..webcortex import claims
    try:
        flags = json.loads(flags_text or "{}")
    except ValueError:
        return False
    return isinstance(flags, dict) and flags.get("record") in claims.REGISTRY_RECORDS


def _registry_source(metadata_text):
    """Whether a source's stored provider record is a registry's (as webcortex.claims.registry_record reads it)."""
    from ..webcortex import claims
    try:
        md = json.loads(metadata_text or "{}")
    except ValueError:
        return False
    if not isinstance(md, dict):
        return False
    provider = md.get("provider") or md.get("source")
    return (isinstance(provider, str) and provider.strip().lower() in {p.lower() for p in claims.REGISTRY_PROVIDERS}) \
        or any(md.get(k) for k in claims.REGISTRY_KEYS)


# A registry record's templated statement (webcortex.claims._metadata_statements): its identifier slots (the
# package, an advisory's id and aliases, a release's tag and repository) hold names in the registry's own spelling;
# the rest (an advisory's summary, the dates) is prose.
_RECORD_SLOTS = (
    re.compile(r"^\S+ reports (?P<id>\S+) latest version "),
    re.compile(r"^\S+ lists release (?P<tag>\S+) of (?P<id>\S+?)(?=, published|\.$)"),
    re.compile(r"^\S+ lists advisory (?P<adv>\S+?)(?: \((?P<al>[^)]*)\))?(?: for (?P<id>\S+?))?(?=: |; |\.$)"),
)


# A registry record's title as webcortex/providers/structured.py writes it: a package's "<package> <version> (PyPI)"
# or "(npm)", a release's "<owner>/<repo> <tag>[: <release name>]"; an advisory's is its summary (or its id).
_TITLE_SLOTS = (
    re.compile(r"^(?P<id>\S+) \S+ \(\w+\)$"),
    re.compile(r"^(?P<repo>\S+) (?P<tag>\S+)(?=: |$)"),
)


def _slotted(text, match, roots, folded, sub):
    """`text` as a template (`match`) parsed it: its identifier slots in any case with the scrub's word boundaries
    (`folded`), the text between and after them as prose (`sub`: the record's prose, _RegistryCopies.prose_of), and
    the text before the first slot (a statement's "<provider> reports" or "lists ...") as it is where its first word
    is a label the product's own providers write (_provider_label): such a label is not a partner, even one named
    like it. Any other label came from a provider record's free text ("provider" or "source") and may be the name:
    it is matched in any case."""
    out, at = [], 0
    for name in sorted((n for n, v in match.groupdict().items() if v is not None), key=match.start):
        head = text[at:match.start(name)]
        if not out and not _provider_label(label := head.split(" ", 1)[0]):
            head = folded(label) + head[len(label):]
        out += [sub(head) if out else head, _scrub_value(match.group(name), roots, folded)]
        at = match.end(name)
    return "".join(out + [sub(text[at:])])


def _provider_label(word):
    """Whether `word` is a label the product's own providers write: the label webcortex.claims._provider gives each
    provider of webcortex/providers/structured.py ("PyPI", "npm", "OSV", "GitHub", "OpenAlex", ...:
    claims._PROVIDER_LABELS), in any case, as _provider reads a provider record's `provider`."""
    from ..webcortex import claims
    return word.strip().lower() in {label.lower() for _, label in claims._PROVIDER_LABELS}


def _registry_statement(text, roots, folded, sub):
    """A registry record's templated statement relabelled by its template (_RECORD_SLOTS, _slotted), so a lowercase
    word of an advisory's summary that is also the name stays. A statement in no template's shape (a provider's
    label or a repository with a space) is matched in any case throughout: a common word equal to the name goes
    too."""
    for pattern in _RECORD_SLOTS:
        if (m := pattern.match(text)) is not None:
            return _slotted(text, m, roots, folded, sub)
    return folded(text)


def _registry_title(title, ids, roots, folded, sub):
    """A registry record's title relabelled: in any case where it equals one of the record's identifiers (`ids`), or
    by its provider's template (_TITLE_SLOTS) where every slot does; otherwise (an advisory's summary, which OSV makes
    its title) as prose."""
    if title in ids:
        return _scrub_value(title, roots, folded)
    for pattern in _TITLE_SLOTS:
        if (m := pattern.match(title)) is not None and all(v in ids for v in m.groupdict().values()):
            return _slotted(title, m, roots, folded, sub)
    return sub(title)


def _claim_identifiers(text, flags_text):
    """The identifiers a registry claim holds: its flags' package and its statement's slots (_RECORD_SLOTS), an
    advisory's aliases one by one."""
    flags = json.loads(flags_text)
    ids = {flags["package"]} if isinstance(flags.get("package"), str) else set()
    for pattern in _RECORD_SLOTS:
        if (m := pattern.match(text or "")) is not None:
            ids |= {v for name, value in m.groupdict().items() if value
                    for v in (value.split(", ") if name == "al" else [value])}
            break
    return ids


def _sentence_identifiers(db, rowid, flags_text):
    """The identifiers of the registry record a claim other than its templated statement came from (a sentence of the
    record's body or details, its provider's text: webcortex.claims.extract_claims gives such a claim the record's
    ids), read from its source's provider record; empty for any other claim."""
    from ..webcortex import claims
    try:
        flags = json.loads(flags_text or "{}")
    except ValueError:
        return set()
    ids = flags.get("record_id") if isinstance(flags, dict) else None
    if not isinstance(ids, list) or not any(isinstance(v, str) and v.split(":", 1)[0] in claims.REGISTRY_RECORDS
                                            for v in ids):
        return set()
    found = db.execute("SELECT s.metadata FROM web_claims c JOIN web_sources s ON s.id=c.source_id WHERE c.rowid=?",
                       (rowid,)).fetchone()
    return _identifiers(json.loads(found[0])) if found and _registry_source(found[0]) else set()


class _RegistryCopies:
    """The registry records' statements and titles met in this scrub's pass (sources and claims come first in
    _SCRUB_TABLES), mapped to their relabelled form: a statement is replaced wherever it is copied whole or as
    knowledge.quote cuts it (a checkpoint, a knowledge item, a prediction, a question, a link), a title where a whole
    value is that title (a knowledge item's source list: forgetting "Will" relabels a package named "will" there too),
    never a lowercase word elsewhere. `sub(text)`: these replacements, and the prose scrub of the rest; `sub(text,
    ids)`: the same within a record's own text, whose prose is the record's (prose_of). `found`: each spelling of a
    root relabelled in an identifier, a statement or a title so far (the scrub's pre-filter looks for them in the
    tables that copy them: a spelling that is neither a written form nor a key form, "may" of a package "may")."""

    def __init__(self, roots, sub, folded):
        self.roots, self.prose, self.folded = roots, sub, folded
        self.statements, self.titles, self.ids, self.pattern, self.compiled = {}, {}, {}, None, 0
        self.spelled, self.found = {}, {}

    def noting(self, text):
        return self.folded(text, self.found)

    def prose_of(self, ids):
        """The prose scrub of a registry record's own text (its title when prose, its summary, details, release name
        and body, its statements' text around their slots, and their copies): the name's written forms and also each
        exact spelling that this scrub relabels in one of the record's identifiers (`ids`: "zqmay" of the package
        "zqmay", "may" of the package "may"), as whole words."""
        ids = frozenset(ids)
        if ids not in self.spelled:
            found = {}
            for value in sorted(ids):
                self.folded(value, found)
            self.found.update(found)
            found = tuple(sorted((s, root) for s, root in found.items() if s not in name_forms(root)))
            if found and found not in self.spelled:
                self.spelled[found] = _scrubber(self.roots, spellings=dict(found))
            self.spelled[ids] = self.spelled[found] if found else self.prose
        return self.spelled[ids]

    def title(self, title, ids):
        """A record's title, with the identifiers of its record (a title met again adds its record's to them)."""
        if title:
            ids = self.ids[title] = self.ids.get(title, set()) | ids
            if (new := _registry_title(title, ids, self.roots, self.folded, self.prose_of(ids))) != title:
                self.titles[title] = new

    def statement(self, text, ids):
        """A record's templated statement (with its record's identifiers), kept even when nothing in it changes: its
        copies are replaced by it, not read as prose (its provider's label stays)."""
        if text:
            self._copied(text, _registry_statement(text, self.roots, self.noting, self.prose_of(ids)))

    def sentence(self, text, ids):
        """Another claim of a registry record (a sentence of its body, its provider's text): its copies are replaced
        by it where the record's prose relabels more than the name's written forms do."""
        if text and (prose := self.prose_of(ids)) is not self.prose:
            self._copied(text, prose(text))

    def _copied(self, text, new):
        from ..webcortex import knowledge
        self.statements[text] = new
        if knowledge.quote(text) != text:
            self.statements.setdefault(knowledge.quote(text), knowledge.quote(new))

    def sub(self, text, ids=()):
        if text in self.titles:
            return self.titles[text]
        prose = self.prose_of(ids) if ids else self.prose
        if self.statements and self.compiled != len(self.statements):
            self.pattern = re.compile("|".join(map(re.escape, sorted(self.statements, key=len, reverse=True))))
            self.compiled = len(self.statements)
        if self.pattern is None:
            return prose(text)
        out, at = [], 0
        for m in self.pattern.finditer(text):
            out += [prose(text[at:m.start()]), self.statements[m.group(0)]]
            at = m.end()
        return "".join(out + [prose(text[at:])])


def _partial_keys(rows, roots, forms, partial):
    """Add to `partial` ({subject key: roots}) the keys of the claims in `rows` ((key, text) as stored, before this
    scrub) whose sentence names a forgotten root whole, at the scrub's word boundaries, while claim_key kept only some
    of the root's tokens ("Lumen ... Alice-zq9 says." -> `alic latest lumen releas`): such a key is relabelled by the
    tokens it holds (_relabel_tokens partial). The choice is per key string: every copy of the key, and every other
    claim with that same key (one about another Alice too, whose text still names her), carries the label. A key no
    such claim produced is left (another Alice's own key keeps `alic`)."""
    for root, groups in forms.items():
        if len(groups) < 2:
            continue
        one = _scrubber({root: roots[root]})
        for key, text in rows:
            tokens = set((key or "").split(" "))
            present = sum(1 for group in groups if tokens & group)
            if 0 < present < len(groups) and text and one(text) != text:
                partial.setdefault(key, set()).add(root)


def _key_forms(root):
    """The forms a subject key (webcortex.claims.claim_key: lowercased, stemmed tokens, stopwords and numbers left
    out) holds of a root: one group per token of the root that claim_key keeps, each the token casefolded and its
    stem, derived with claim_key's own tokenizer and stemmer. Empty when claim_key keeps none (a name that is a
    stopword never reaches a key)."""
    from ..webcortex import claims, text as T
    kept = set(claims.claim_key(root).split())
    groups = []
    for token in T.tokens(root):
        if T.stem(token) in kept and {token, T.stem(token)} not in groups:
            groups.append({token, T.stem(token)})
    return groups


def _outlet_key(root):
    """What an outlet key "name:<...>" holds of a root (webcortex.claims._name_key: lowercased, only a-z and 0-9
    kept). Empty when that drops a letter of the name ("Zoë" -> "zo"): such a key no longer holds the name, and it is
    another outlet's key too ("Zo")."""
    from ..webcortex import claims
    key = claims._name_key(root)[len("name:"):]
    return key if key == re.sub(r"[\W_]", "", root.casefold()) else ""


def _key_scrubber(db, roots, sub, instance_id, partial=None):
    """key -> key with each forgotten root relabelled, for the subject keys the product makes (claim_key) and copies
    (web_claims, web_knowledge, web_feedback, web_hypotheses, and every JSON "key" field: claim-link details,
    prediction criteria, task checkpoints and reports, events). The root as taught goes as in prose (`sub`); its key
    forms (_key_forms) go as whole space-separated tokens, all of a root's groups present, replaced by one label where
    the first stood. A key that changed gets the suffix ` #<digest>` of the key as it was (instance-salted: it shows no
    name, though a person holding the file can confirm a guessed key by its digest, root_digest): two keys that
    differed only in the name's form stay two keys. Every copy of a key is relabelled by the
    same function in one pass, so the copies stay equal, live and in a replayed copy. A relabelled key holds no root
    form, so a second pass leaves it.

    One case is not decided by the key alone: a name forgotten, taught again and researched again under the same
    subject gives the same key a second time, which the first forget already relabelled. Relabelled alike, the
    second item would take the first one's key and, being version 1 too, collide on web_knowledge's UNIQUE(key,
    version), failing the forget. So the digest is of the key and a generation, the first one no knowledge item holds
    yet (one pass: the choice is made once per key and kept for all its copies). A copy replayed from an archive holds
    the same items as the live file did when the forget ran, so it makes the same choice; only an item the live file
    had forgotten before this forget, which the copy still holds while its roots are scrubbed, can push the copy to
    the next generation.

    partial: {key: roots} whose tokens go even when claim_key kept only some of them (_partial_keys)."""
    forms = {root: groups for root in sorted(roots) if (groups := _key_forms(root))}
    partial = {} if partial is None else partial
    chosen = {}

    def relabel(key):
        if key in chosen:
            return chosen[key]
        new = " ".join(_relabel_tokens(sub(key).split(" "), roots, forms, partial.get(key, ())))
        if new != key:
            generation = 1
            while True:
                subject = f"key:{key}" if generation == 1 else f"key:{key}:{generation}"
                candidate = f"{new} #{root_digest(instance_id, subject)}"
                if db.execute("SELECT 1 FROM web_knowledge WHERE key=?", (candidate,)).fetchone() is None:
                    break
                generation += 1
            new = candidate
        chosen[key] = new
        return new

    return relabel


_SCRUB_TABLES = (  # table, scrubbed columns, columns stored as JSON
    # Web Cortex text (migration 6): an owner-authorised task may name a partner (ADR-019, ADR-029). Claims and
    # sources first: their pass finds the registry records whose statements and titles other tables copy
    # (_RegistryCopies), a claim's first (its statement names the record's identifiers, its title among them).
    # A source's flags (injection findings quote the page) and its provider's record (a package's or author's name).
    ("web_claims", ("text", "title", "key", "flags"), ("flags",)),
    ("web_sources", ("title", "flags", "metadata"), ("flags", "metadata")),
    ("belief_revisions", ("summary", "cause"), ("summary",)),
    ("pending", ("scope", "question", "resolution"), ()),
    ("decisions", ("scope", "reason"), ()),
    ("web_tasks", ("objective", "result", "checkpoint", "error"), ("result", "checkpoint")),
    ("web_events", ("detail",), ("detail",)),
    ("web_claim_links", ("detail",), ("detail",)),
    ("web_knowledge", ("statement", "key", "contradicting", "note", "sources"), ("contradicting", "sources")),
    # ... and reaches the hypotheses, feedback keys and predictions made from it, a monitor's topic (a name taught
    # after the monitor was set: a held name is refused there) and, by voice (migration 9), what was said.
    ("web_hypotheses", ("statement", "key", "note"), ()),
    ("web_feedback", ("key",), ()),
    # A prediction's detail keeps the observations that did not settle it (each with its statement and key).
    ("web_predictions", ("expectation", "criteria", "detail"), ("criteria", "detail")),
    ("web_monitors", ("topic", "baseline"), ("baseline",)),
    ("voice_sessions", ("context",), ("context",)),
    ("voice_segments", ("text", "corrected_text", "detail"), ("detail",)),
)
# Subject keys (claim_key and its copies): relabelled by _key_scrubber.
_KEY_COLUMNS = {("web_claims", "key"), ("web_knowledge", "key"), ("web_feedback", "key"), ("web_hypotheses", "key")}
# A source's URL and domain stay in these JSON columns: they are the source's identity, which a forget of the source
# (or its replay into an older copy) looks for; relabelling a URL that holds the name would hide it from that forget.
_SOURCE_FIELDS = ("url", "final_url", "canonical_url", "domain")
# A registry record's identifiers in its provider record (webcortex.claims._metadata_statements reads them).
_RECORD_NAMES = ("package", "name", "repo", "repository", "tag", "tag_name", "advisory_id", "osv_id", "id", "aliases")
_SKIP_FIELDS = {("web_knowledge", "sources"): _SOURCE_FIELDS, ("voice_segments", "detail"): _SOURCE_FIELDS,
                ("web_sources", "flags"): _SOURCE_FIELDS, ("web_sources", "metadata"): _SOURCE_FIELDS}
# JSON columns with rules of their own (_flags_scrubber, _baseline_scrubber): they hold a root also in the forms the
# product normalised it to (lowercased, an outlet key, a subject key).
_RULED_COLUMNS = {("web_claims", "flags"), ("web_monitors", "baseline"), ("web_sources", "metadata"),
                  ("web_claims", "text"), ("web_claims", "title"), ("web_sources", "title")}
# Every scrubbed column whose CHECK caps its length (read from the schema; tests/instance/test_forget_rules.py
# checks this list against it): a label is longer than most names, so a scrubbed value is cut to the cap rather than
# failing the forget (and a restore's replay of it).
_SCRUB_LIMITS = {("web_monitors", "topic"): 2000, ("web_tasks", "objective"): 2000, ("voice_segments", "text"): 20000}


def _drop_in_process_copies():
    """Drop the statement text this process keeps outside the file: knowledge.query's lexical index and the
    semantic vectors (review F6). Called by every forget that removes or rewrites knowledge text, so nothing
    forgotten stays in memory; another process drops its copies at its own next query. A cache cannot fail a
    forget."""
    try:
        from ..webcortex import knowledge, semantic
        knowledge.clear_index()
        semantic.clear()
    except Exception:
        pass


def scrub_roots(db, roots, *, scoped=False, now=None):
    """Replace forgotten roots in belief_revisions, pending, decisions, the Web Cortex text columns (task
    objectives, reports and checkpoints, events, source titles, flags and provider records, claims and their flags,
    claim-link details, knowledge and the titles of its source lists, hypotheses, feedback keys, predictions with their
    criteria and tracked observations, monitor topics and baselines) and the voice transcripts (detail included) and
    session contexts (_SCRUB_TABLES): a bare root in its name_forms, in subject keys and their copies also in its key
    forms (_key_scrubber; a key that kept part of a root a claim named whole: _partial_keys), in a claim's flags, a
    registry's record and a monitor's baseline also in the forms the product normalised it to (_flags_scrubber,
    _record_scrubber, _baseline_scrubber), a registry record's identifiers in its title and statement in any case and
    its own text (and its other claims') also in the spelling its identifiers give the root, wherever they are copied
    (_RegistryCopies, _registry_title, _registry_statement), a record id alike in every copy (_RecordIds); a value
    with a CHECK on its length is cut to it (_SCRUB_LIMITS). Delete their changepoints and links; delete the named
    entities that are one of them and relabel those that contain one (_named_entities); delete every exchange of
    conversation, and what was learned from it, that names one (dialogue.store.forget_naming, at `now`).

    Caller owns the transaction. roots: {root: (kind, digest)} with kind 'camera' or 'partner'. Returns the
    number of rows rewritten or deleted. Works on any migrated connection to an instance file (also a
    restore's staged copy). A root has no evidence left in any channel, so both its camera:<root> and
    partner:<root> changepoints go, and so does every epoch link with a segment of that root.

    scoped=True: the root has no evidence left in its kind's channel, but the other channel still holds the same
    name (a camera forgotten while a partner of that name is held, or the reverse). Only that kind goes: its
    `<kind>:<root>` scope everywhere, its key in the summaries' `sensors` or `partners` map, its changepoints and
    the epoch links with a segment of it, and, in a question or decision about that very scope, the bare name too
    (the executive writes a partner's name bare there). A bare name anywhere else may be the other one, and stays.
    """
    rewritten, names = 0, sorted(roots)
    kinds = ("camera", "partner")
    links = db.execute("SELECT epoch, segments FROM epoch_links").fetchall() if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='epoch_links'").fetchone() else []
    for epoch, segments in links:
        if any(f"{prefix}:{root}" in json.loads(segments) for root in roots
               for prefix in ((roots[root][0],) if scoped else kinds)):
            rewritten += db.execute("DELETE FROM epoch_links WHERE epoch=?", (epoch,)).rowcount
    for start in range(0, len(names), 32):  # bounded SQL expression size; labels survive a second pass
        chunk = {root: roots[root] for root in names[start:start + 32]}
        scopes = [f"{prefix}:{root}" for root in chunk for prefix in ((chunk[root][0],) if scoped else kinds)]
        rewritten += db.execute(f"DELETE FROM changepoints WHERE scope IN ({','.join('?' * len(scopes))})",
                                scopes).rowcount
        sub = _scrubber(chunk, scoped=scoped)
        own = {f"{chunk[root][0]}:{root}": root for root in chunk} if scoped else {}
        forms = {root: groups for root in sorted(chunk) if (groups := _key_forms(root))}
        partial = {}            # filled from the claims' own rows before any key is relabelled (_partial_keys)
        # A scoped forget leaves bare names, and a key holds bare names only.
        keyed = None if scoped else _key_scrubber(db, chunk, sub, store.birth(db)["instance_id"], partial)
        # Summaries are written with ensure_ascii, so a non-ASCII root is stored in its escaped form; keys hold the
        # root's key forms (_key_forms).
        needles = sorted({escaped for root in chunk for form in ((root,) if scoped else name_forms(root))
                          for escaped in (form, json.dumps(form)[1:-1])} | (
            set() if scoped else {f for root in chunk for group in _key_forms(root) for f in group}))
        # The forms the product normalised a root to: lowercased (a registry's spelling, a record id, a key), as an
        # outlet key. A claim's flags, a monitor's baseline and a registry record hold them (_RULED_COLUMNS); a
        # scoped forget leaves bare names, so it reads none of them and leaves a baseline as it is.
        normalised = [] if scoped else sorted({escaped for root in chunk for form in (
            root.casefold(), _outlet_key(root), *(f for group in forms.get(root, ()) for f in group)) if form
            for escaped in (form, json.dumps(form)[1:-1])} - set(needles))
        folded = _scrubber(chunk, any_case=True)
        copies = _RegistryCopies(chunk, sub, folded)
        text_sub = sub if scoped else copies.sub
        sites = {}

        def site_named(key):
            """Whether an outlet key is the site name of a stored source (a web_sources row, of any task: the identity
            key claims._identity_keys gives its claims), among the domains that hold the key's letters. Looked up
            only for a key the scrub would otherwise relabel, once per key."""
            if key not in sites:
                from ..webcortex import claims
                found = db.execute("SELECT DISTINCT domain FROM web_sources WHERE "
                                   "instr(replace(lower(domain),'-',''),?)>0", (key[len("name:"):],)).fetchall()
                sites[key] = any(claims._name_key(claims.site_label(d)) == key for (d,) in found if d)
            return sites[key]

        record_ids = _RecordIds(chunk, sub, folded)
        rules = {("web_monitors", "baseline"): lambda parsed, row: parsed} if scoped else {
            ("web_claims", "flags"): _flags_scrubber(chunk, sub, folded, site_named, record_ids),
            ("web_sources", "metadata"): _record_scrubber(chunk, text_sub, folded),
            ("web_monitors", "baseline"): _baseline_scrubber(chunk, keyed, record_ids)}
        of_record = {}          # a registry record's claim (rowid) -> its record's identifiers
        for table, columns, json_columns in _SCRUB_TABLES:
            # a registry record's statement, title or own text copied with a spelling the needles do not hold
            copied = sorted({e for s in copies.found for e in (s, json.dumps(s)[1:-1])} - set(needles))
            wanted = {c: needles + normalised + [e for e in copied if e not in normalised]
                      if (table, c) in _RULED_COLUMNS else needles + copied for c in columns}
            match = " OR ".join(f"instr({c},?)>0" for c in columns for _ in wanted[c])
            params = [n for c in columns for n in wanted[c]]
            found = db.execute(f"SELECT rowid,{','.join(columns)} FROM {table} WHERE {match}", params).fetchall()
            if table == "web_claims" and not scoped:     # before any key or statement of them is rewritten
                _partial_keys([(row[3], row[1]) for row in found], chunk, forms, partial)
                for row in found:
                    record_ids.read(row[4], row[2])
                    if _registry_claim(row[4]):
                        of_record[row[0]] = _claim_identifiers(row[1], row[4])
                        copies.statement(row[1], of_record[row[0]])
                    elif ids := _sentence_identifiers(db, row[0], row[4]):
                        of_record[row[0]] = ids
                        copies.sentence(row[1], ids)
                    if row[0] in of_record:
                        copies.title(row[2], of_record[row[0]])
            for row in found:
                old = list(row[1:])
                new = old
                stored = dict(zip(columns, old))
                registry = not scoped and table == "web_sources" and _registry_source(stored["metadata"])
                ids = set()
                if registry:
                    ids = _identifiers(json.loads(stored["metadata"]))
                    copies.title(stored["title"], ids)
                if table == "web_claims" and not scoped:
                    stored["partial"] = partial.get(stored["key"], ())
                    ids = of_record.get(row[0], set())
                    stored["prose"] = copies.prose_of(ids)
                row_sub = text_sub if not ids else (lambda text, ids=ids: copies.sub(text, ids))
                if own and columns[0] == "scope" and old[0] in own:
                    # A question or decision about the forgotten scope itself: every mention of the name is it.
                    root = own[old[0]]
                    one = {root: chunk[root]}
                    whole = _scrubber(one)
                    new = [_scrub_text(text, one, whole, as_json=column in json_columns)
                           for column, text in zip(columns, new)]
                scrubbed = []
                for column, text in zip(columns, new):
                    rule = rules.get((table, column))
                    if (table, column) == ("web_sources", "metadata") and not registry:
                        rule = None         # another provider's record: prose, its URL fields kept
                    if keyed is not None and text is not None and (table, column) in _KEY_COLUMNS:
                        text = keyed(text)
                    else:       # a registry record's statement, title and own text: _RegistryCopies
                        text = _scrub_text(text, chunk, row_sub, as_json=column in json_columns, scoped=scoped,
                                           keyed=keyed, skip=_SKIP_FIELDS.get((table, column), ()),
                                           rules=None if rule is None else (lambda parsed, f=rule: f(parsed, stored)))
                    scrubbed.append(text)
                new = scrubbed
                new = [text[:_SCRUB_LIMITS[(table, column)]] if (table, column) in _SCRUB_LIMITS and text else text
                       for column, text in zip(columns, new)]
                if new != old:
                    db.execute(f"UPDATE {table} SET {','.join(c + '=?' for c in columns)} WHERE rowid=?",
                               (*new, row[0]))
                    rewritten += 1
        if not scoped:      # a scoped forget leaves bare names, and an entity's name is bare
            rewritten += _named_entities(db, chunk)
    if rewritten:
        _drop_in_process_copies()      # a knowledge statement may have held the forgotten name
    # Conversation (schema 39) goes whole where it names the root: an exchange is not relabelled. A scoped camera
    # leaves it (the bare name there may be the partner still held); a scoped partner takes it, as a person's name.
    spoken = [root for root in names if not scoped or roots[root][0] == "partner"]
    if spoken and db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dialogue_turns'").fetchone():
        import time
        from ..dialogue import store as dialogue      # lazy: the instance does not depend on dialogue at import time
        rewritten += dialogue.forget_naming(db, spoken, time.time() if now is None else now)
    return rewritten


def _entity_form(name):
    """An entity's normalised form, as consolidate._entities writes `normalized`."""
    return " ".join(name.split()).strip(".,;:").casefold()


def _named_entities(db, roots):
    """The named entities (web_entities, the index of names the claims mention) that hold a forgotten root, matched in
    the entity table's own normalised form (casefolded, so `ALICE` and `alice` are the root `Alice`) with the scrub's
    word boundaries. An entity that IS the root (its normalised form equals the root's) is deleted with its mentions
    and co-mention edges: relabelled it would be the label alone, a name of nothing. One whose name only contains the
    root ("Alice Labs") keeps its mentions and edges and is relabelled ("partner:#<digest> Labs"); when another entity
    already has that normalised form (unique), it is merged into that one: its mentions and edges move there and its
    row goes. So a forget never deletes more of the index than the name itself. Caller owns the txn. Returns the rows
    changed or deleted."""
    names = sorted(roots)
    forms = {_entity_form(r): r for r in names}
    sub = _scrubber(roots, any_case=True)
    found = db.execute(f"SELECT id, name, normalized FROM web_entities WHERE "
                       f"{' OR '.join('instr(normalized,?)>0' for _ in forms)} ORDER BY id", sorted(forms)).fetchall()
    doomed, changed = [], 0
    for eid, name, normalized in found:
        if normalized in forms:
            doomed.append(eid)
            continue
        new = sub(name)
        if new == name:
            continue
        form = _entity_form(new)
        other = db.execute("SELECT id FROM web_entities WHERE normalized=? AND id!=?", (form, eid)).fetchone()
        if other is None:
            db.execute("UPDATE web_entities SET name=?, normalized=? WHERE id=?", (new, form, eid))
        else:
            target = other[0]
            db.execute("UPDATE web_mentions SET entity_id=? WHERE entity_id=?", (target, eid))
            for end in ("src", "dst"):
                db.execute(f"UPDATE web_claim_links SET {end}=? WHERE {end}_kind='entity' AND {end}=?",
                           (str(target), str(eid)))
            db.execute("DELETE FROM web_claim_links WHERE src_kind='entity' AND dst_kind='entity' AND src=dst")
            db.execute("UPDATE web_entities SET first_seen=min(first_seen, (SELECT first_seen FROM web_entities "
                       "WHERE id=?)), last_seen=max(last_seen, (SELECT last_seen FROM web_entities WHERE id=?)) "
                       "WHERE id=?", (eid, eid, target))
            db.execute("DELETE FROM web_entities WHERE id=?", (eid,))
        changed += 1
    if doomed:
        _drop_node_links(db, ("entity",), doomed)
        for part in _chunks(doomed):
            changed += db.execute(f"DELETE FROM web_mentions WHERE entity_id IN ({_in(part)})", part).rowcount
            changed += db.execute(f"DELETE FROM web_entities WHERE id IN ({_in(part)})", part).rowcount
    return changed


def _forget_causes(db, event_ids):
    """Rewrite belief_revisions causes (and the summary's copy) that name a removed event id."""
    names = sorted({f"{prefix}:{i}" for i in event_ids for prefix in ("evidence", "forget")})
    rewritten = 0
    for start in range(0, len(names), 400):
        part = names[start:start + 400]
        rows = db.execute(f"SELECT id,cause,summary FROM belief_revisions WHERE cause IN ({','.join('?' * len(part))})",
                          part).fetchall()
        for rid, cause, summary in rows:
            try:
                parsed = json.loads(summary)
            except ValueError:
                parsed = None
            if isinstance(parsed, dict) and parsed.get("cause") == cause:
                summary = _dump(parsed | {"cause": FORGOTTEN_CAUSE})
            db.execute("UPDATE belief_revisions SET cause=?, summary=? WHERE id=?", (FORGOTTEN_CAUSE, summary, rid))
            rewritten += 1
    return rewritten


def root_held(db, root, channel=None):
    """Whether any evidence of the root is left, as a raw event or as a consolidated reading (ADR-044); with
    `channel`, in that channel only."""
    where, params = ("root=?", (root,)) if channel is None else ("root=? AND channel=?", (root, channel))
    if db.execute(f"SELECT 1 FROM evidence WHERE {where} LIMIT 1", params).fetchone() is not None:
        return True
    return has_consolidated(db) and db.execute(f"SELECT 1 FROM evidence_consolidated WHERE {where} LIMIT 1",
                                               params).fetchone() is not None


def held_roots(db):
    """Every camera and word root the individual holds evidence of: the journal's, then those held only as
    consolidated readings (ADR-044). Private names: the Web Cortex never sends one out (orchestrator.private_terms)."""
    roots = [r for (r,) in db.execute("SELECT DISTINCT root FROM evidence WHERE channel IN ('camera','word')")]
    if has_consolidated(db):
        # One index seek per root, not a pass over every reading (the table only grows, and this runs for every web
        # query): the next root after the last one found, then whether it has a camera or word reading.
        roots += [r for (r,) in db.execute(
            "WITH RECURSIVE r(root) AS (SELECT min(root) FROM evidence_consolidated UNION ALL "
            "SELECT (SELECT min(c.root) FROM evidence_consolidated c WHERE c.root>r.root) FROM r "
            "WHERE r.root IS NOT NULL) SELECT root FROM r WHERE root IS NOT NULL AND EXISTS (SELECT 1 FROM "
            "evidence_consolidated c WHERE c.root=r.root "
            "AND c.channel IN ('camera','word'))")]
    return list(dict.fromkeys(roots))


def drop_consolidated(db, where, params, now, reason):
    """Delete the consolidated readings matching `where` (a predicate on evidence_consolidated) because the owner
    forgot them. Caller owns the transaction. Returns the deleted rows as (seq, None, epoch, channel, root).

    The tombstone that recorded the event's expiry (same seq and epoch) now says it was forgotten: a restore
    consults it to decide whether a copy may keep the reading (checkpoints._replay), and an 'expired' reason
    means "kept as a consolidated reading".
    """
    if reason not in REASONS or reason == "expired":
        raise ValidationError("a consolidated reading is only ever removed by a forget")
    if not has_consolidated(db):
        return []
    rows = db.execute(f"SELECT seq, NULL, epoch, channel, root FROM evidence_consolidated WHERE {where} ORDER BY seq",
                      params).fetchall()
    db.executemany("DELETE FROM evidence_consolidated WHERE seq=?", [(r[0],) for r in rows])
    db.executemany("UPDATE tombstones SET reason=?, deleted_at=? WHERE seq=? AND epoch=? AND reason='expired'",
                   [(reason, now, r[0], r[2]) for r in rows])
    return rows


def naming_forms(roots, *, scoped=False):
    """What an imagined record that names these forgotten roots holds (imagined.remove_naming): the root, or for a
    scoped forget (scrub_roots scoped) only `<kind>:<root>`, since the bare name may be the other kind's."""
    return [f"{roots[root][0]}:{root}" if scoped else root for root in sorted(roots)]


def _forget_roots(db, rows, now):
    """Scrub each camera/word root of the removed rows that has no evidence left, raw or consolidated; and, for a
    root the other channel still holds, the kind that has none left (scrub_roots scoped, recorded in
    forgotten_scopes so a restore does the same). Caller owns the txn. Returns (roots forgotten, scopes forgotten,
    rows rewritten, the forms an imagined record naming them holds: naming_forms)."""
    instance_id = store.birth(db)["instance_id"]
    roots, scopes = {}, {"camera": {}, "partner": {}}   # a root may lose both kinds and still be a reference root
    held = {}       # each root is looked up once, however many of its rows went (a sweep removes thousands)
    for _, _, _, channel, root in rows:
        if channel not in _KIND:
            continue
        if root not in held:
            held[root] = root_held(db, root)
            if not held[root]:
                roots[root] = (_KIND[channel], root_digest(instance_id, root))
        if held[root] and (channel, root) not in held:
            held[(channel, root)] = root_held(db, root, channel)
            if not held[(channel, root)]:
                scopes[_KIND[channel]][root] = (_KIND[channel], root_digest(instance_id, root))
    db.executemany("INSERT OR IGNORE INTO forgotten_roots(digest,kind,forgotten_at) VALUES(?,?,?)",
                   [(digest, kind, now) for kind, digest in roots.values()])
    db.executemany("INSERT OR IGNORE INTO forgotten_scopes(digest,kind,forgotten_at) VALUES(?,?,?)",
                   [(digest, kind, now) for part in scopes.values() for kind, digest in part.values()])
    scrubbed = scrub_roots(db, roots, now=now) + sum(scrub_roots(db, part, scoped=True, now=now)
                                                     for part in scopes.values() if part)
    forms = naming_forms(roots) + [f for part in scopes.values() for f in naming_forms(part, scoped=True)]
    if roots or any(scopes.values()):
        # The files beside the individual (schedule_cleanup): the search daemon's log may hold a query made with the
        # name, whichever forget took its last evidence (a partner or camera, an epoch, an event, expiry); the
        # public cache drops the pages naming a root no channel holds any more.
        urls, unread = _cached_naming(db, roots)
        schedule_cleanup(db, now, {"urls": urls}, log=True, pages=unread)
    return len(roots), sum(map(len, scopes.values())), scrubbed, forms


def _cached_naming(db, roots):
    """The public-cache URLs whose page names a forgotten root in a form the prose scrub matches (_scrubber: as
    taught, capitalised, in title case, in capitals, as a whole word): in its body (read as UTF-8) or in its URL, final
    URL or validators. The cache is a disposable copy of public pages, so such a page goes whole, through the
    forget's clean-up and its retries (schedule_cleanup). Read inside the forget's transaction, from the cache beside
    the individual opened read-only (never created), while the name is in hand: the record keeps only the URLs'
    salted digests. Returns (urls, unread): unread when the cache exists but could not be read; then every cached page
    goes (schedule_cleanup pages)."""
    path = store.database_path(db)
    if not path or not roots:
        return [], False
    from ..webcortex.services import cache_path
    cache = Path(cache_path(path)).resolve()
    if not cache.exists():
        return [], False
    sub = _scrubber(roots)

    def names(*values):
        texts = [v if isinstance(v, str) else bytes(v).decode("utf-8", "replace") for v in values if v is not None]
        return any(sub(text) != text for text in texts)
    try:
        with closing(sqlite3.connect(f"{cache.as_uri()}?mode=ro", uri=True, timeout=SHORT_WAIT)) as reader:
            bodies = {sha for sha, body in reader.execute("SELECT sha256, body FROM documents") if names(body)}
            urls = sorted({url for url, final, sha, etag, modified in reader.execute(
                "SELECT url, final_url, sha256, etag, last_modified FROM urls")
                if sha in bodies or names(url, final, etag, modified)})
    except (sqlite3.Error, OSError):
        return [], True
    return urls, False


def drop_epoch_rows(db, epoch, now=None):
    """Delete the epoch's derived rows: belief_revisions, decisions, pending, changepoints, every epoch link from
    or to it, its graph context and its streams, its consolidated readings (ADR-044; their tombstones then say
    'epoch_forgotten'), and clear the owner's free-text note. The epochs row itself stays: tombstones and
    deletion_log name it, and evidence rows reference it. Caller owns the transaction. Returns {table: rows deleted}
    (epoch_note: 1 when a note was cleared; evidence_consolidated only when any was deleted).

    Shared by forget_epoch and checkpoints._replay, so a restored copy loses exactly what the live forget removed.
    The owner's answers about the epoch stop counting for beliefs.answer_prior first (_uncount_answers).
    """
    answers = _uncount_answers(db, epoch)
    derived = {table: db.execute(f"DELETE FROM {table} WHERE epoch=?", (epoch,)).rowcount
               for table in ("belief_revisions", "decisions", "pending", "changepoints")}
    if has_consolidated(db):
        stamp = "" if now is None else ", deleted_at=?"
        db.execute(f"UPDATE tombstones SET reason='epoch_forgotten'{stamp} WHERE epoch=? AND reason='expired' AND seq IN "
                   "(SELECT seq FROM evidence_consolidated WHERE epoch=?)",
                   (epoch, epoch) if now is None else (now, epoch, epoch))
        folded = db.execute("DELETE FROM evidence_consolidated WHERE epoch=?", (epoch,)).rowcount
        if folded:
            derived["evidence_consolidated"] = folded
    derived["epoch_links"] = db.execute("DELETE FROM epoch_links WHERE epoch=? OR source_epoch=?",
                                        (epoch, epoch)).rowcount
    for table in ("epoch_contexts", "epoch_streams"):
        derived[table] = db.execute(f"DELETE FROM {table} WHERE epoch=?", (epoch,)).rowcount
    derived["epoch_note"] = db.execute("UPDATE epochs SET note=NULL WHERE name=? AND note IS NOT NULL",
                                       (epoch,)).rowcount
    if answers:
        derived["counters"] = answers       # the answers' records (beliefs.ANSWER_MARK) and links went above
    return derived


def _uncount_answers(db, epoch):
    """The owner's answers to 'epoch:' questions asked in `epoch` or about it (scope 'epoch:<epoch>') stop counting
    for beliefs.answer_prior (owner decision 2026-11-30: "Stop counting them"): each answer's own record
    (beliefs.ANSWER_MARK, written with the answer by executive.resolve) says which count it is in; the count goes
    down by one and the record goes, so no answer is taken back twice and a later answer is counted again. An answer
    given before those records were written is known only by its "continue there" link (epoch_links.pending_id), which
    goes with either epoch: that one goes down from 'continue'. Never below zero. Caller owns the txn; runs before the
    questions and links are deleted, in the live forget and in every checkpoint replay (drop_epoch_rows). Returns
    how many answers stopped counting."""
    from . import beliefs       # lazy: beliefs is the reader, governance only takes its answers back
    taken = 0
    for (pending_id,) in db.execute("SELECT id FROM pending WHERE scope LIKE 'epoch:%' AND resolved_at IS NOT NULL "
                                    "AND (epoch=? OR scope=?) ORDER BY id", (epoch, f"epoch:{epoch}")).fetchall():
        mark = f"{beliefs.ANSWER_MARK}{pending_id}"
        row = db.execute("SELECT value FROM counters WHERE name=?", (mark,)).fetchone()
        if row is not None:
            answer = bool(row[0])
            db.execute("DELETE FROM counters WHERE name=?", (mark,))
        elif db.execute("SELECT 1 FROM epoch_links WHERE pending_id=?", (pending_id,)).fetchone():
            answer = True
        else:
            continue
        db.execute("UPDATE counters SET value=max(value-1, 0) WHERE name=?", (beliefs.ANSWER_COUNTERS[answer],))
        taken += 1
    return taken


def _remove(db, where, params, now, *, reason, cause, kind, target, drop_epoch=None, consolidated=None,
            consolidate=False, scopes=()):
    """Caller owns the transaction. Returns the effects dict, or None when nothing matched.

    drop_epoch: also delete that epoch's derived rows (drop_epoch_rows; forget_epoch).
    scopes: also delete the confirmed and rejected changes of these scopes in every epoch (forget_camera: a camera
    without evidence must not stay in the beliefs as an empty segment).
    consolidated: (where, params) on evidence_consolidated: a forget also deletes those consolidated readings.
    consolidate: the sweep's expiry with InstanceConfig.consolidation on: each matched event with consent 'learn'
    leaves a consolidated reading (ADR-044), every copy of a sample its own: which copy counts is decided when
    beliefs are read (the earliest), so a forgotten first copy gives way to the next. Every matched event is deleted
    and tombstoned either way. Under a limit (InstanceConfig.max_consolidated_rows) only as many readings are added
    as it leaves room for, the oldest events first by their place in the journal; the others expire to nothing, and
    effects["not_consolidated"] counts them. No reading already kept is ever removed for the limit.
    """
    rows = db.execute(f"SELECT seq,id,epoch,channel,root FROM evidence WHERE {where} ORDER BY seq", params).fetchall()
    folded_rows = drop_consolidated(db, *consolidated, now, reason) if consolidated is not None else []
    sources = sorted({r[2] for r in rows + folded_rows} | ({drop_epoch} if drop_epoch is not None else set()))
    linked = [e for (e,) in db.execute(f"SELECT epoch FROM epoch_links WHERE source_epoch IN "
                                       f"({','.join('?' * len(sources))}) ORDER BY epoch", sources)
              if e != drop_epoch and e not in sources]
    # the owner's questions the epoch's forget deletes (MCS rows naming one go with it: _mcs_forgotten)
    questions = [i for (i,) in db.execute("SELECT id FROM pending WHERE epoch=?", (drop_epoch,))] \
        if drop_epoch is not None else []
    derived = drop_epoch_rows(db, drop_epoch, now) if drop_epoch is not None else {}
    if scopes:
        derived = derived | {"changepoints": derived.get("changepoints", 0) + db.execute(
            f"DELETE FROM changepoints WHERE scope IN ({','.join('?' * len(scopes))})", tuple(scopes)).rowcount}
    # what the owner named, tested for MCS rows even when no reading went with it (an epoch, a camera or a partner
    # that holds none): the rows naming it go too, and the forget is recorded like any other. Whether it touches one is
    # tested here and undone: the call below removes them, with the catch-up, as one event counted once.
    named = {"epochs": [drop_epoch] if drop_epoch is not None else [],
             "roots": [({"partner": "word"}.get(k, k), root) for k, _, root in (s.partition(":") for s in scopes)]}
    if not rows and not folded_rows and not any(derived.values()):
        early = {}
        db.execute("SAVEPOINT mcs_named")
        try:
            _mcs_forgotten(db, early, [], questions, False, **named, linked=linked, expiry=kind == "sweep")
        finally:
            if db.in_transaction:
                db.execute("ROLLBACK TO mcs_named")
                db.execute("RELEASE mcs_named")
        if not early:
            return None
    kept, turned_away = set(), 0
    if consolidate and rows and has_consolidated(db) and db.execute(
            f"SELECT 1 FROM evidence WHERE ({where}) AND consent='learn' LIMIT 1", params).fetchone():
        # (only a sweep that meets a learning event counts the readings for the limit)
        # A seq is issued once (AUTOINCREMENT; a restore raises the counter past the live file's,
        # checkpoints._replay), so no reading can hold it already; OR IGNORE only keeps a file that broke that rule
        # sweepable.
        room = store.consolidation_room(db)             # None: no limit
        if room is None or room >= len(rows):
            limit, limit_params = "", ()
        else:                                           # the limit may bite: the oldest events first, by seq
            limit, limit_params = " ORDER BY seq LIMIT ?", (room,)
            turned_away = db.execute(f"SELECT count(*) FROM evidence WHERE ({where}) AND consent='learn'",
                                     params).fetchone()[0]
        db.execute(
            "INSERT OR IGNORE INTO evidence_consolidated(seq,epoch,channel,root,value,sample_id,consolidated_at) "
            f"SELECT seq, epoch, channel, root, bit<>action, sample_id, ? FROM evidence WHERE ({where}) "
            f"AND consent='learn'{limit}", (now, *params, *limit_params))
        kept = {r[0] for r in rows} & {seq for (seq,) in db.execute(
            "SELECT seq FROM evidence_consolidated WHERE seq BETWEEN ? AND ?", (rows[0][0], rows[-1][0]))}
        turned_away = max(0, turned_away - len(kept))
    # the learning readings among what goes (MCS rows computed from an epoch's readings go when one of those leaves
    # it: a memory-only event never taught them); read only for a file that holds MCS rows
    learning = {seq for (seq,) in db.execute(f"SELECT seq FROM evidence WHERE ({where}) AND consent='learn'",
                                            params)} | {r[0] for r in folded_rows} if lineage.held(db) else None
    db.executemany("DELETE FROM evidence WHERE seq=?", [(r[0],) for r in rows])
    db.executemany("INSERT OR IGNORE INTO tombstones(id,seq,epoch,deleted_at,reason) VALUES(?,?,?,?,?)",
                   [(i, seq, epoch, now, reason) for seq, i, epoch, _, _ in rows])
    stale = []
    if rows:
        first = min(r[0] for r in rows)
        stale = [r[0] for r in db.execute(
            "SELECT id FROM checkpoints WHERE status='valid' AND max_evidence_seq>=? ORDER BY id", (first,))]
        db.executemany("UPDATE checkpoints SET status='stale' WHERE id=?", [(i,) for i in stale])
    if any(derived.values()) or folded_rows:
        # A derived row carries no evidence seq (and may outlive its expired evidence), so any checkpoint may hold it.
        # The same goes for a consolidated reading: a checkpoint's max_evidence_seq says nothing about it.
        stale = _stale_all(db, stale)
    rows = sorted(rows + folded_rows)
    epochs = sorted({r[2] for r in rows})
    # The MCS rows this removal leaves unsupported (a scope's profile in force among them) go before any belief
    # summary of it is computed, so none is computed with what it takes. Its log row is written below; the catch-up
    # mark is set after that row (mcs_checked), so the next removal does not take this one for a missed one.
    mcs = {}
    mcs_ran = _mcs_forgotten(db, mcs, [(r[0], r[2], r[3], r[4]) for r in rows], questions, True, **named,
                             learning=learning, linked=linked, expiry=kind == "sweep")
    version = store.bump_state_version(db)
    from .beliefs import compute  # lazy: governance must not depend on inference at import time
    for epoch in epochs + linked:
        if epoch == drop_epoch:
            continue
        count = sum(1 for r in rows if r[2] == epoch)
        # Always record a revision: the post-deletion belief state is part of the semantic history (MEM-03/08).
        summary = compute(db, epoch) | {"removed": count, "cause": cause}
        if kept:
            summary["consolidated_now"] = sum(1 for r in rows if r[2] == epoch and r[0] in kept)
        if turned_away:
            summary["consolidation_limit_reached"] = True   # some of this sweep's learning events left no reading
        db.execute("INSERT INTO belief_revisions(epoch,state_version,created_at,cause,summary) VALUES(?,?,?,?,?)",
                   (epoch, version, now, cause, _dump(summary)))
    causes = _forget_causes(db, [r[1] for r in rows if r[1] is not None])
    forgotten, scoped, scrubbed, forms = _forget_roots(db, rows, now)
    effects = {"deleted": len(rows) - len(folded_rows), "epochs": epochs, "checkpoints_stale": stale,
               "state_version": version, "roots_forgotten": forgotten, "derived_rows_scrubbed": scrubbed + causes}
    if scoped:
        effects["scopes_forgotten"] = scoped    # a camera or partner gone while the other channel keeps its name
    if folded_rows:
        effects["consolidated_deleted"] = len(folded_rows)
    if kept:
        effects["consolidated"] = len(kept)
    if turned_away:
        effects["not_consolidated"] = turned_away       # learning events the limit on readings left nothing of
    if linked:
        effects["linked_epochs_revised"] = linked
    if drop_epoch is not None or any(derived.values()):
        effects["derived_deleted"] = derived
    logged = db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                        (kind, target, now, json.dumps(effects, sort_keys=True))).lastrowid
    _mcs_removed(effects, mcs.get("mcs_removed", {}))
    if mcs_ran:
        mcs_checked(db)                 # every removal logged so far reached the MCS rows, this one's row included
    # after the log row: an epoch's row outlives its forget, so that row is what says the epoch is gone
    cascaded = _imagined_cascade(db, effects, now, forms)
    if cascaded.get("imagined_removed") or cascaded.get("mcs_removed"):
        db.execute("UPDATE deletion_log SET effects=? WHERE id=?", (json.dumps(effects, sort_keys=True), logged))
    return effects


def _artifacts():
    """The artifact store (OMNIMIND, ADR-071), imported when a forget of a root needs it: it removes every artifact
    whose label, index, text layer or bytes name the root (artifacts/store.py scan_root, forget_found, finish)."""
    from ..artifacts import store as artifact_store
    return artifact_store


def _imagined_cascade(db, effects, now, forms=()):
    """Remove the imagined records (ADR-049) derived from anything this forget removed and then, a record being
    never rewritten, those whose text holds a forgotten root (`forms`: naming_forms), as stored or inside a base64,
    zlib or gzip value (imagined.remove_naming, which states its bounds; archives written since the oldest of those
    become stale too). effects["imagined_removed"] counts both (absent while zero). Caller owns the transaction."""
    removed = imagined.purge_orphans(db, now)
    named, stale = imagined.remove_naming(db, forms, now)
    if named:
        removed += named
        effects["checkpoints_stale"] = sorted({*effects.get("checkpoints_stale", ()), *stale})
    if removed:
        effects["imagined_removed"] = removed
    return effects


# The MCS rows (mcs.lineage, ARCHITECTURE 3.3). Every forget of readings and the sweep's expiry pass lineage what they
# removed (_remove); web, dataset and conversation forgets remove nothing an MCS row rests on. MCS_CHECKED_KEY (meta)
# holds the id of the last deletion_log row whose removal the MCS rows were brought up to: a forget of readings logged
# after it by another hand (software older than schema 22, still running on the file) makes the next forget or sweep
# test every MCS row once (mcs_catch_up).
MCS_CHECKED_KEY = "mcs_lineage"
_MCS_KINDS = ("evidence", "consolidated", "partner", "camera", "epoch", "sweep")     # _remove's deletion_log kinds


def _mcs_removed(effects, removed):
    """Add the MCS rows a lineage call removed ({table: rows}) to effects["mcs_removed"] (absent while none)."""
    for table, count in removed.items():
        effects.setdefault("mcs_removed", {})
        effects["mcs_removed"][table] = effects["mcs_removed"].get(table, 0) + count


def _mcs_missed(db):
    """Whether a removal of readings was logged after MCS_CHECKED_KEY without reaching the MCS rows."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (MCS_CHECKED_KEY,)).fetchone()
    try:
        checked = int(row[0]) if row else 0
    except (TypeError, ValueError):
        checked = 0
    return db.execute(f"SELECT 1 FROM deletion_log WHERE id>? AND target_kind IN "
                      f"({','.join('?' * len(_MCS_KINDS))}) LIMIT 1", (checked, *_MCS_KINDS)).fetchone() is not None


def mcs_checked(db):
    """Record that the MCS rows are consistent with every removal logged so far. Caller owns the transaction."""
    db.execute("INSERT INTO meta(key,value) VALUES(?, (SELECT coalesce(max(id),0) FROM deletion_log)) "
               "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (MCS_CHECKED_KEY,))


def _mcs_missed_epochs(db):
    """{epoch: the state version of the latest removal} of the removals logged after MCS_CHECKED_KEY that took readings without reaching the MCS rows, as their deletion_log rows name them (the epochs of the removed
    readings, those revised as continuing them, a forgotten epoch). A removal reaches back only to the rows issued
    before it: a log row's state version is its place in the file's own order of writes, the same counter a
    prediction's issued_state_version holds (a log row without one is taken as after every row). Conservative: an
    epoch a removal only expired memory-only events of, or kept consolidated, is named too."""
    lost, linked, _ = _mcs_missed_removals(db)
    return {e: max(lost.get(e, -1), linked.get(e, -1)) for e in {**lost, **linked}}


def _mcs_missed_removals(db):
    """_mcs_missed_epochs apart: ({epoch: version} of the epochs the missed removals took readings from or forgot,
    {epoch: version} of those revised as continuing one, whether every missed removal was an expiry). The Wave 4 rows
    of a scope go only for the first (mcs.lineage: the scope may have lost a reading); a continuing epoch's open
    proposals are ended."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (MCS_CHECKED_KEY,)).fetchone()
    try:
        checked = int(row[0]) if row else 0
    except (TypeError, ValueError):
        checked = 0
    lost, linked, kinds = {}, {}, set()
    for kind, target, effects in db.execute(
            f"SELECT target_kind, target_id, effects FROM deletion_log WHERE id>? AND target_kind IN "
            f"({','.join('?' * len(_MCS_KINDS))})", (checked, *_MCS_KINDS)):
        try:
            effects = json.loads(effects)
        except (TypeError, ValueError):
            effects = {}
        effects = effects if isinstance(effects, dict) else {}
        version = effects.get("state_version")
        version = version if isinstance(version, int) and not isinstance(version, bool) else float("inf")
        kinds.add(kind)
        for epochs, named in ((lost, [*(effects.get("epochs") or []), *([target] if kind == "epoch" else [])]),
                              (linked, effects.get("linked_epochs_revised") or [])):
            for e in named:
                if isinstance(e, str):
                    epochs[e] = max(epochs.get(e, version), version)
    return lost, linked, kinds == {"sweep"}


def _mcs_forgotten(db, effects, readings, questions, catch_up, *, epochs=(), roots=(), learning=None, linked=(),
                   expiry=False):
    """What this removal of readings (and of a forgotten epoch's questions, and the epoch, camera or partner the owner
    named) leaves unsupported among the MCS rows, tested on what it removed (`learning`: which removed seqs were
    learning readings; `linked`: the epochs that continued a source of the removal); and, with `catch_up`, every row
    once that a removal logged after the mark (MCS_CHECKED_KEY) did not reach, after this removal's own rule. The
    mark is the caller's to set (mcs_checked), after this removal's own deletion_log row. _remove's test of what the
    owner named (not `catch_up`, undone) leaves the catch-up to the logged call or to the sweep's mcs_catch_up. The
    whole call is one event for mcs_counts (`expiry`: the sweep's), the catch-up counted under the word of what it
    caught up (lineage.readings_forgotten). Caller owns the txn. Returns whether there were MCS rows to test
    (lineage.held)."""
    if not lineage.held(db):
        return False
    lost, lost_linked, lost_expiry = _mcs_missed_removals(db) if catch_up and _mcs_missed(db) else (None, {}, False)
    _mcs_removed(effects, lineage.readings_forgotten(db, readings, questions=questions, epochs=epochs, roots=roots,
                                                     learning=learning, linked=linked, lost=lost,
                                                     lost_linked=lost_linked, lost_expiry=lost_expiry, expiry=expiry))
    return True


def mcs_catch_up(db):
    """At the sweep: when a removal of readings was logged that did not reach the MCS rows, test every row once.
    Caller owns the transaction. Returns ({table: rows deleted}, the checkpoint ids it made stale): ({}, []) after one
    or two indexed reads, and no write, when it removes nothing. When it removes rows it ends that earlier forget as a
    forget that removes MCS rows does: the state version goes up once and every valid archive is stale (one written
    between the earlier forget and now holds the rows just removed)."""
    if not lineage.held(db) or not _mcs_missed(db):
        return {}, []
    lost, linked, expiry = _mcs_missed_removals(db)
    removed = lineage.purge_orphans(db, lost=lost, linked=linked, expiry=expiry)
    mcs_checked(db)
    if not removed:
        return removed, []
    store.bump_state_version(db)
    return removed, _stale_all(db)


def _stale_all(db, stale=()):
    """Mark every valid checkpoint stale. Caller owns the transaction. Returns the ids now stale (sorted)."""
    more = [r[0] for r in db.execute("SELECT id FROM checkpoints WHERE status='valid' ORDER BY id")]
    db.executemany("UPDATE checkpoints SET status='stale' WHERE id=?", [(i,) for i in more])
    return sorted({*stale, *more})


REBUILD_HINT = ("{n} checkpoint archive(s) still hold the forgotten data and are now marked stale: rebuild them "
                "with `nsf checkpoint rebuild` (console: Checkpoints, Rebuild stale archives)")


def _result(db, effects, *, cleanup=True):
    """The forget result. When checkpoint archives became stale, `next_steps` says how to rebuild them (a stale
    archive keeps the forgotten payload until it is rebuilt or pruned). cleanup: first finish what an earlier forget
    left in the files beside the individual (clear_sidecars; its report only when there was something to do); a web
    forget runs clear_sidecars itself."""
    sidecars = clear_sidecars(db, report=False) if cleanup else {}
    if effects:
        effects = effects | {"wal_checkpoint": store.truncate_wal(db)}
    out = {"status": "forgotten" if effects else "absent", "effects": effects or {}}
    stale = (effects or {}).get("checkpoints_stale") or []
    if stale:
        out["next_steps"] = [REBUILD_HINT.format(n=len(stale))]
    path = store.database_path(db)
    return out | sidecars | (unknown_archives(db, path) if effects and path is not None else {})


def unknown_archives(db, path):
    """{"archives_not_in_registry": {"files", "note"}} when the checkpoint folder holds archive files this
    individual's registry does not list (a forget does not reach them: checkpoints.NOT_IN_REGISTRY), else {}."""
    from . import checkpoints       # lazy: checkpoints imports this module
    names = checkpoints.unknown_archives(db, path)
    return {"archives_not_in_registry": {"files": names, "note": checkpoints.NOT_IN_REGISTRY}} if names else {}


def forget_evidence(db, event_id, now, *, reason="forgotten"):
    if reason not in REASONS:
        raise ValidationError(f"reason must be one of {', '.join(REASONS)}")
    if not isinstance(event_id, str) or not event_id:
        raise ValidationError("event id must be a non-empty string")
    # The event id is caller-chosen and may carry meaning, so the revision cause does not repeat it.
    with store.write(db):
        # An event whose lifetime ended may live on as a consolidated reading (ADR-044). It has no id any more: its
        # tombstone, which keeps the id with the seq, finds it, so the owner can still forget exactly that event.
        # The tombstone is looked up first (by its key), then the one reading (by its key): nothing is scanned,
        # whether the id is a journal event's, a consolidated one's or unknown.
        expired = None if reason == "expired" else db.execute(
            "SELECT seq, epoch FROM tombstones WHERE id=? AND reason='expired'", (event_id,)).fetchone()
        effects = _remove(db, "id=?", (event_id,), now, reason=reason, cause=FORGOTTEN_CAUSE, kind="evidence",
                          target=event_id, consolidated=("seq=? AND epoch=?", tuple(expired)) if expired else None)
    return _result(db, effects)


def forget_epoch(db, epoch, now):
    """Forget every evidence row of the epoch, its belief revisions, decisions, questions and changepoints, every
    epoch link from or to it, its graph-context association, its population streams and the owner's note."""
    with store.write(db):
        if db.execute("SELECT 1 FROM epochs WHERE name=?", (epoch,)).fetchone() is None:
            raise NotFound(f"Unknown epoch '{epoch}'")
        effects = _remove(db, "epoch=?", (epoch,), now, reason="epoch_forgotten",
                          cause=f"forget:epoch:{epoch}", kind="epoch", target=epoch, drop_epoch=epoch,
                          consolidated=("epoch=?", (epoch,)))
    return _result(db, effects)


def forget_partner(db, root, now):
    if not isinstance(root, str) or not root:
        raise ValidationError("partner root must be a non-empty string")
    found = _artifacts().scan_root(db, root)        # the artifacts naming it, found outside the transaction
    with store.write(db):
        # The root is the partner's payload, so the log keeps only its instance-salted label.
        label = "partner:#" + root_digest(store.birth(db)["instance_id"], root)
        effects = _remove(db, "channel='word' AND root=?", (root,), now, reason="partner_forgotten",
                          cause=f"forget:{label}", kind="partner", target=label,
                          consolidated=("channel='word' AND root=?", (root,)), scopes=(f"partner:{root}",))
        effects = _artifacts().forget_found(db, found, now, effects, label)
        if effects:
            schedule_cleanup(db, now, log=True)     # a query made before the name was taught may hold it
    return _artifacts().finish(db, found, _result(db, effects))


def replay_scope_forgets(copy, forgets, version):
    """In a restore's staged copy: delete the changepoints of every camera or partner the live file forgot after the
    copy was written. Caller owns the transaction. Returns the number of changepoints deleted.

    forgets: [(kind, label, state version of the forget, requested_at, effects JSON)] from the live deletion_log,
    kind in SCOPE_KINDS and label '<kind>:#<digest>'. The log holds no name, so the copy's own changepoint scopes are
    matched by their instance-salted digest. Only a copy older than the forget (state version) is touched: in a newer
    one a scope of that name is a later camera or partner. The copy takes the record over, dated after its own state
    version as a replayed epoch forget is, so an older archive restored FROM the copy loses the changepoints too.
    Without this, forget_camera (or forget_partner) of a root that a partner (or camera) of the same name still
    holds left the forgotten scope in a restored copy as an empty segment: listed as a sensor, counted by the
    executive, and a new camera of that name landed in the old segment (second-pass review S2).
    """
    pending = [f for f in forgets if version < f[2]]
    if not pending:
        return 0
    instance_id = store.birth(copy)["instance_id"]
    scopes = {}
    for (scope,) in copy.execute("SELECT DISTINCT scope FROM changepoints").fetchall():
        kind, _, root = scope.partition(":")
        if kind in SCOPE_KINDS and root:
            scopes[f"{kind}:#{root_digest(instance_id, root)}"] = scope
    removed = 0
    for kind, label, _, requested_at, effects_json in pending:
        if label in scopes:
            removed += copy.execute("DELETE FROM changepoints WHERE scope=?", (scopes[label],)).rowcount
        if not copy.execute("SELECT 1 FROM deletion_log WHERE target_kind=? AND target_id=? AND requested_at=?",
                            (kind, label, requested_at)).fetchone():
            carried = {k: v for k, v in json.loads(effects_json).items() if k != "checkpoints_stale"} \
                | {"state_version": version + 1, "replayed": True}
            copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                         (kind, label, requested_at, json.dumps(carried, sort_keys=True)))
            copy.execute("UPDATE checkpoints SET status='stale' WHERE status='valid'")
    return removed


def forget_camera(db, root, now):
    """Forget everything a camera root taught, in every epoch: its events in the journal, its consolidated readings
    (ADR-044) and the changes confirmed or rejected for it. The mirror of forget_partner for the camera channel: a
    camera root is a private name too, and since consolidation it no longer leaves on its own after the lifetime.
    The root is scrubbed from the history when no evidence of that name is left in any channel; the log keeps only
    its instance-salted label. Tombstones say 'forgotten'.
    """
    if not isinstance(root, str) or not root:
        raise ValidationError("camera root must be a non-empty string")
    found = _artifacts().scan_root(db, root)        # the artifacts naming it, found outside the transaction
    with store.write(db):
        label = "camera:#" + root_digest(store.birth(db)["instance_id"], root)
        effects = _remove(db, "channel='camera' AND root=?", (root,), now, reason="forgotten",
                          cause=f"forget:{label}", kind="camera", target=label,
                          consolidated=("channel='camera' AND root=?", (root,)), scopes=(f"camera:{root}",))
        effects = _artifacts().forget_found(db, found, now, effects, label)
        if effects:
            schedule_cleanup(db, now, log=True)     # a query made before the name was taught may hold it
    return _artifacts().finish(db, found, _result(db, effects))


def forget_consolidated(db, seq, now):
    """Forget one consolidated reading by its journal position, the id `nsf memory consolidated` and the console
    show for it (the event's own id is known only to its tombstone, which no listing shows). Everything else is as
    for forget_evidence on an expired event: the tombstone then says 'forgotten', a belief revision and a
    deletion_log row are written, every checkpoint is stale, and a restore removes the reading from any copy.
    A seq that names no consolidated reading (an event still in the journal is forgotten by its id) is 'absent'.
    """
    if isinstance(seq, bool) or not isinstance(seq, int) or not 1 <= seq <= MAX_ROWID:
        raise ValidationError(f"the reading's seq must be an integer from 1 to {MAX_ROWID}")
    with store.write(db):
        effects = _remove(db, "0", (), now, reason="forgotten", cause=FORGOTTEN_CAUSE, kind="consolidated",
                          target=str(seq), consolidated=("seq=?", (seq,)))
    return _result(db, effects)


def forget_dataset(db, dataset_id, now):
    """Drop a dataset blob, its note and its digest, delete the graph effects measured on it, invalidate graphs
    trained on it and erase what they learned (weights, the digest of the weights, metrics, the scores of their
    decisions, effects measured on them; ADR-048), and mark every existing checkpoint stale.

    A dataset forgotten before, by an earlier version that kept what graphs learned from it, has that finished now
    ("completed"; the owner already named it, and a restore of any archive finishes it in its copy too). Nothing
    left to do: "absent"."""
    from .graphs import erase_learned_from, invalidate_dependents  # W2-B; imported lazily to keep modules decoupled
    if isinstance(dataset_id, bool) or not isinstance(dataset_id, int) or not -MAX_ROWID - 1 <= dataset_id <= MAX_ROWID:
        raise ValidationError("the dataset id must be an integer SQLite can hold")
    failure = None
    with store.write(db):
        row = db.execute("SELECT deleted_at FROM datasets WHERE id=?", (dataset_id,)).fetchone()
        if row is None:
            raise NotFound(f"Unknown dataset {dataset_id}")
        if row[0] is not None:
            effects = _finish_dataset_forget(db, dataset_id, now, by="forget_dataset")
            status = "completed"
        else:
            # the note is the owner's free text about the data (as an epoch's note, forget_epoch): it goes with the
            # blob. The digest goes too: with it, a guessed dataset could be checked against the file (ADR-048).
            db.execute("UPDATE datasets SET blob=NULL, note=NULL, sha256='', deleted_at=? WHERE id=?",
                       (now, dataset_id))
            effects_deleted = db.execute("DELETE FROM graph_effects WHERE dataset_id=?", (dataset_id,)).rowcount
            cascade = invalidate_dependents(db, dataset_id, now)
            erased = erase_learned_from(db, dataset_id, now)
            stale = _stale_checkpoints(db)
            version = store.bump_state_version(db)
            effects = {"dataset": dataset_id, "invalidated": cascade.get("invalidated", []),
                       "reactivated": cascade.get("reactivated"), "checkpoints_stale": stale,
                       "graph_effects_deleted": effects_deleted + erased["effects_deleted"],
                       "graphs_erased": erased["erased"], "decisions_redacted": erased["decisions_redacted"],
                       "state_version": version}
            _imagined_cascade(db, effects, now)
            status, failure = "forgotten", cascade.get("failure")
            db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects,failure) "
                       "VALUES('dataset',?,?,?,?)",
                       (str(dataset_id), now, json.dumps(effects, sort_keys=True), failure))
    sidecars = clear_sidecars(db, report=False)         # what an earlier forget left beside the individual
    if effects is None:
        return {"status": "absent", "effects": {}} | sidecars
    effects["wal_checkpoint"] = store.truncate_wal(db)
    return {"status": status, "effects": effects, "failure": failure} | sidecars


def _stale_checkpoints(db):
    stale = [r[0] for r in db.execute("SELECT id FROM checkpoints WHERE status='valid' ORDER BY id")]
    db.executemany("UPDATE checkpoints SET status='stale' WHERE id=?", [(i,) for i in stale])
    return stale


# Deleted datasets of which something learned is still held: the digest, effects measured on them, or a revision
# trained or validated on them that is not fully erased (a forget by a version before ADR-048, or by schema 15's
# first build, which kept the weights' digest).
_UNFINISHED = (
    "SELECT d.id FROM datasets d WHERE d.deleted_at IS NOT NULL AND (d.sha256!='' "
    "OR EXISTS(SELECT 1 FROM graph_effects e WHERE e.dataset_id=d.id) "
    "OR EXISTS(SELECT 1 FROM graph_lineage l JOIN graph_revisions r ON r.id=l.revision_id WHERE l.dataset_id=d.id "
    "AND l.role IN ('train','validation') AND r.status='invalidated' AND (r.blob!=X'' OR r.sha256!='erased'))) "
    "ORDER BY d.id")


def _finish_dataset_forget(db, dataset_id, now, *, by):
    """For a dataset already deleted: remove its digest and the effects measured on it, erase what invalidated
    revisions learned from it (graphs.erase_learned_from), mark checkpoints stale when something was removed
    (archives taken since the first forget hold it), and log it. Caller owns the transaction. None when nothing
    was left to remove."""
    from .graphs import erase_learned_from
    digest = db.execute("UPDATE datasets SET sha256='' WHERE id=? AND sha256!=''", (dataset_id,)).rowcount
    effects_deleted = db.execute("DELETE FROM graph_effects WHERE dataset_id=?", (dataset_id,)).rowcount
    erased = erase_learned_from(db, dataset_id, now)
    if not (digest or effects_deleted or erased["erased"] or erased["effects_deleted"]):
        return None
    stale = _stale_checkpoints(db)
    version = store.bump_state_version(db)
    effects = {"dataset": dataset_id, "completed": True, "by": by, "digest_removed": bool(digest),
               "graph_effects_deleted": effects_deleted + erased["effects_deleted"],
               "graphs_erased": erased["erased"], "decisions_redacted": erased["decisions_redacted"],
               "checkpoints_stale": stale, "state_version": version}
    _imagined_cascade(db, effects, now)
    db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES('dataset',?,?,?)",
               (str(dataset_id), now, json.dumps(effects, sort_keys=True)))
    return effects


def finish_earlier_forgets(db, now):
    """At an open (store.open_existing): finish, once, the forgets of datasets an earlier version left unfinished
    (ADR-048), so the live file holds what every restored copy holds. Read first without the write lock; done only
    when this connection can write, and skipped for this open when the file is busy (store.optional_write). Returns
    the effects per dataset, or None when there was nothing to do or it could not be done now."""
    if not db.execute(_UNFINISHED).fetchone() or not store.can_write(db):
        return None

    def run(db):
        done = [effects for (dataset_id,) in db.execute(_UNFINISHED).fetchall()
                if (effects := _finish_dataset_forget(db, dataset_id, now, by="upgrade")) is not None]
        return done or None
    done = store.optional_write(db, run)
    if done:
        store.truncate_wal(db)
    return done


def promote(db, event_id, now):
    """Explicitly keep one episode beyond the short default lifetime."""
    with store.write(db):
        row = db.execute("SELECT retention,expires_at FROM evidence WHERE id=?", (event_id,)).fetchone()
        if row is None:
            if db.execute("SELECT 1 FROM tombstones WHERE id=?", (event_id,)).fetchone():
                raise Gone(f"Event '{event_id}' was forgotten or expired and cannot be promoted")
            raise NotFound(f"Unknown event '{event_id}'")
        retention, expires_at = row
        if retention == "promoted":
            return {"status": "unchanged", "id": event_id, "retention": "promoted"}
        if expires_at is not None and expires_at <= now:
            raise Gone(f"Event '{event_id}' has expired and awaits sweep; it cannot be promoted")
        db.execute("UPDATE evidence SET retention='promoted', expires_at=NULL WHERE id=?", (event_id,))
        version = store.bump_state_version(db)
    return {"status": "promoted", "id": event_id, "retention": "promoted", "state_version": version}


def sweep(db, now, *, wait=None):
    """Expire unpromoted evidence and epoch streams whose lifetime ended, and imagined records (ADR-049) past
    theirs ("imagined_expired", absent while zero).

    With InstanceConfig.consolidation on (the default, ADR-044) an expiring learning event leaves a consolidated
    reading: its seq, epoch, channel, root, corrected reading and sample id, which beliefs keep counting. Its id,
    actor, action and bit, provenance and timestamps go, as do memory-only events and later copies of a sample;
    "consolidated" in the result counts the readings kept. With it off an expired event leaves nothing.

    The file keeps at most InstanceConfig.max_consolidated_rows readings (0 = no limit). A sweep that would pass the
    limit consolidates the oldest of its learning events, by their place in the journal, until the limit is reached;
    the rest expire to nothing, as with consolidation off, and "not_consolidated" counts them. "warnings" then says
    what happened and what the owner can do; from 80 % of the limit it says how close the limit is. The limit never
    removes a reading that is kept.

    Last, it finishes what a forget's clean-up of the files beside the individual left (clear_sidecars). `wait`: how
    long a busy file there is waited for; a sweep made on the way to answering a request (every `nsf` command, every
    console request) passes SHORT_WAIT, so a busy cache or ledger costs it at most that; the explicit `nsf sweep`, the
    nightly timer's, waits as a forget does (None) and finishes what the requests left.
    """
    with store.write(db):
        effects = _remove(db, "expires_at IS NOT NULL AND expires_at<=? AND retention!='promoted'", (now,), now,
                          reason="expired", cause="expired", kind="sweep", target=f"{now:.0f}",
                          consolidate=store.config(db).consolidation)
        streams = db.execute("DELETE FROM epoch_streams WHERE expires_at IS NOT NULL AND expires_at<=?",
                             (now,)).rowcount
        expired_imagined = imagined.expire(db, now)
        repaired = repair_if_owed(db)           # what a forget could not reach in its moment (review 6 M-3, 7 M2)
        mcs = dict((effects or {}).get("mcs_removed") or {})
        caught, caught_stale = mcs_catch_up(db)     # MCS rows a forget by older software did not reach
        retained = lineage.retain(db, now)      # MCS retention, whatever the setting ({} after one read with no row)
        for table, count in caught.items():
            mcs[table] = mcs.get(table, 0) + count
        stale = effects["checkpoints_stale"] if effects else []
        if caught_stale:                        # the catch-up ended an earlier forget: the archives since are stale
            stale = sorted({*stale, *caught_stale})
        if streams:
            stale = _stale_all(db, stale)
            version = store.bump_state_version(db)
            db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                       ("sweep_streams", f"{now:.0f}", now,
                        json.dumps({"streams_expired": streams, "checkpoints_stale": stale, "state_version": version},
                                   sort_keys=True)))
    out = {"expired": effects["deleted"] if effects else 0,
           "epochs": effects["epochs"] if effects else [],
           "checkpoints_stale": stale, "streams_expired": streams}
    if effects and effects.get("consolidated"):
        out["consolidated"] = effects["consolidated"]       # absent while zero
    if effects and effects.get("not_consolidated"):
        out["not_consolidated"] = effects["not_consolidated"]   # absent while zero
    if expired_imagined:
        out["imagined_expired"] = expired_imagined          # absent while zero
    if repaired:
        out["transcript_lines_repaired"] = repaired         # absent while zero
    if mcs:
        out["mcs_removed"] = mcs                            # absent while none (as in the deletion log)
    if retained:
        out["mcs_retained"] = retained                      # absent while none: closed or deleted by age
    problems = [p for p in store.setting_problems(db) if "consolidat" in p or "settings" in p] + cleanup_problems(db)
    if effects and (effects.get("consolidated") or effects.get("not_consolidated")):
        # Only a sweep that met learning events looks at the limit: the usual sweep, which expires nothing, costs
        # no count of the readings.
        problems += store.consolidation_warnings(db)
    if problems:
        out["warnings"] = problems                          # absent for sound settings below the warning share
    if effects or streams or expired_imagined or repaired or mcs:
        out["wal_checkpoint"] = store.truncate_wal(db)
    left = clear_sidecars(db, now=now, wait=wait, report=False)     # what a forget's clean-up left beside it
    path = store.database_path(db)
    if path is not None:
        from . import checkpoints       # lazy: checkpoints imports this module
        unfinished = checkpoints.remove_unfinished(db, path)
        if unfinished.get("removed"):
            out["unfinished_archives_removed"] = unfinished["removed"]      # one a killed checkpoint began here
        if unfinished.get("left"):              # ... or in another folder: named, never removed
            out["unfinished_archives_elsewhere"] = {"files": unfinished["left"],
                                                    "note": checkpoints.UNFINISHED_ELSEWHERE}
        out |= unknown_archives(db, path)
    if left:
        out["forget_cleanup"] = left                        # absent while nothing was left
    return out


# ---- Web Cortex (migrations 6-7, ADR-029) ---------------------------------------------------------------------
# A forgotten research task leaves no copy of its objective, queries, events, sources or claims: the task row is
# deleted and the deletion_log names only the task id. Knowledge that rested only on removed claims is deleted
# with its questions, predictions and feedback; knowledge that keeps other support loses the removed references
# and becomes 'stale' (it needs re-verification). When a version in the middle of a supersession chain is deleted,
# its predecessor points at the nearest surviving successor; only when none survives does the predecessor become
# the latest version again, as 'stale'. Questions about removed knowledge are closed and their text rewritten.
#
# Every web forget also records payload-free tombstones in web_forgotten (kind, web_digest): the task id, each
# removed knowledge version (id and key), each removed source URL (as requested, original, final and canonical)
# or the domain. checkpoints.restore replays them on the restored copy (replay_web_forgets) so nothing forgotten
# comes back. deletion_log never holds a forgotten URL or domain (only its digest label); the public-cache keys
# to drop are returned in effects["cache"] and recorded only as salted digests until the clean-up beside the
# individual is done (schedule_cleanup, clear_sidecars).

WEB_FORGOTTEN = "forgotten: the web memory it referred to was removed"
WEB_FORGOTTEN_KINDS = ("task", "knowledge", "source_url", "source_domain")   # + VOICE_KIND (migration 11)
_WEB_QUESTION = "#forgotten"
_WEB_SCRUBBED = "#forgotten"


def web_digest(instance_id, kind, value):
    """Instance-salted digest of a forgotten web subject (kind in WEB_FORGOTTEN_KINDS), like root_digest."""
    return root_digest(instance_id, f"web:{kind}:{value}")


def _knowledge_subject(knowledge_id, key):
    return f"{knowledge_id}:{key}"


def _web_tombstones(db, kind, values, now):
    """Record payload-free tombstones for forgotten web subjects. Caller owns the txn. Returns the digests."""
    instance_id = store.birth(db)["instance_id"]
    digests = sorted({web_digest(instance_id, kind, v) for v in values if v not in (None, "")})
    db.executemany("INSERT OR IGNORE INTO web_forgotten(kind,digest,forgotten_at) VALUES(?,?,?)",
                   [(kind, d, now) for d in digests])
    return digests


def _ids(db, sql, params=()):
    return [r[0] for r in db.execute(sql, params)]


def _in(values):
    return ",".join("?" * len(values))


def _chunks(values, size=300):
    values = list(values)
    for start in range(0, len(values), size):
        yield values[start:start + size]


def _forget_pending(db, scopes, prefixes, now):
    """Close and rewrite web questions whose scope is in `scopes` or starts with a prefix. Caller owns the txn."""
    rows = []
    for scope in scopes:
        rows += db.execute("SELECT id,resolved_at FROM pending WHERE scope=?", (scope,)).fetchall()
    for prefix in prefixes:
        rows += db.execute("SELECT id,resolved_at FROM pending WHERE substr(scope,1,?)=?",
                           (len(prefix), prefix)).fetchall()
    for pid, resolved in rows:
        if resolved is None:
            db.execute("UPDATE pending SET question=?, resolved_at=?, resolution=? WHERE id=?",
                       (_WEB_QUESTION, now, WEB_FORGOTTEN, pid))
        else:
            db.execute("UPDATE pending SET question=?, resolution=? WHERE id=?", (_WEB_QUESTION, WEB_FORGOTTEN, pid))
    return sorted({pid for pid, _ in rows})


def _has_evolution(db):
    """Migration 8 (knowledge evolution, ADR-038) is present."""
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_hypotheses'").fetchone() is not None


def _drop_node_links(db, kinds, ids):
    """Delete the typed knowledge-graph edges touching nodes (kind in `kinds`, id in `ids`). Caller owns the txn."""
    for part in _chunks(sorted({str(i) for i in ids})):
        marks, kmarks = _in(part), _in(kinds)
        db.execute(f"DELETE FROM web_claim_links WHERE (src_kind IN ({kmarks}) AND src IN ({marks})) OR "
                   f"(dst_kind IN ({kmarks}) AND dst IN ({marks}))", (*kinds, *part, *kinds, *part))


def _drop_predictions(db, where, params):
    """Delete predictions (and their prediction/error graph nodes). Caller owns the txn."""
    ids = _ids(db, f"SELECT id FROM web_predictions WHERE {where}", params)
    if ids:
        _drop_node_links(db, ("prediction", "error"), ids)
        for part in _chunks(ids):
            db.execute(f"DELETE FROM web_predictions WHERE id IN ({_in(part)})", part)
    return ids


def _drop_hypotheses(db, ids):
    """Delete hypotheses with their predictions and graph edges; revisions of them lose the parent link (their own
    statement rests on other evidence). Caller owns the txn. Returns the ids."""
    ids = sorted(set(ids))
    for part in _chunks(ids):
        marks = _in(part)
        _drop_predictions(db, f"hypothesis_id IN ({marks})", part)
        db.execute(f"UPDATE web_hypotheses SET parent_id=NULL WHERE parent_id IN ({marks})", part)
        db.execute(f"DELETE FROM web_hypotheses WHERE id IN ({marks})", part)
        db.execute(f"DELETE FROM web_events WHERE json_extract(detail,'$.hypothesis_id') IN ({marks})", part)
    if ids:
        _drop_node_links(db, ("hypothesis",), ids)
    return ids


def _scrub_observations(db, task_id):
    """Predictions settled or tracked by a forgotten task keep their outcome but lose what the task observed."""
    for pid, detail in db.execute("SELECT id, detail FROM web_predictions WHERE task_id=? OR detail LIKE ?",
                                  (task_id, f"%{task_id}%")).fetchall():
        value = json.loads(detail or "{}")
        obs = value.get("observation") or {}
        changed = False
        if obs.get("task_id") == task_id or value.get("task_id") == task_id:
            for k in ("observation", "error_analysis", "attribution", "task_id"):
                changed |= value.pop(k, None) is not None
            value["observation"] = {"forgotten": True}
        kept = [o for o in value.get("observations") or [] if o.get("task_id") != task_id]
        if kept != (value.get("observations") or []):
            value["observations"], changed = kept, True
        if changed:
            db.execute("UPDATE web_predictions SET detail=? WHERE id=?", (_dump(value), pid))


def _drop_counter_support(db, ids):
    """A hypothesis opened against a knowledge item counts that item's supporting claims as evidence against it
    (evolution._describe). When the item is forgotten its support is no longer evidence against anything: remove those
    claims from the counter-evidence of the hypotheses opened against it (review1 CM2). Caller owns the txn."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_hypothesis_details'").fetchone() is None:
        return
    for part in _chunks(ids):
        marks = _in(part)
        support = {}
        for kid, supporting in db.execute(f"SELECT id, supporting FROM web_knowledge WHERE id IN ({marks})", part):
            support[kid] = set(json.loads(supporting or "[]"))
        for hid, kid, counter in db.execute(
                "SELECT h.id, h.knowledge_id, d.counter_evidence FROM web_hypotheses h JOIN web_hypothesis_details d "
                f"ON d.hypothesis_id=h.id WHERE h.knowledge_id IN ({marks})", part).fetchall():
            held = json.loads(counter or "[]")
            kept = [c for c in held if c not in support.get(kid, set())]
            if kept != held:
                db.execute("UPDATE web_hypothesis_details SET counter_evidence=? WHERE hypothesis_id=?",
                           (_dump(kept), hid))


def _drop_knowledge(db, ids, now):
    """Delete knowledge rows and everything derived from them, recording a tombstone per version. Caller owns the
    txn. Returns effects."""
    ids = sorted(set(ids))
    if not ids:
        return {"knowledge_deleted": [], "versions_restored": [], "versions_relinked": [], "pending_closed": []}
    doomed = set(ids)
    rows = []
    for part in _chunks(ids):
        rows += db.execute(f"SELECT id,key,superseded_by FROM web_knowledge WHERE id IN ({_in(part)})", part).fetchall()
    successor = {kid: sup for kid, _, sup in rows}
    restored, relinked = [], []
    for kid in ids:
        nearest, seen = successor.get(kid), set()
        while nearest is not None and nearest in doomed and nearest not in seen:
            seen.add(nearest)
            nearest = successor.get(nearest)
        if nearest is not None and (nearest in doomed or db.execute(
                "SELECT 1 FROM web_knowledge WHERE id=?", (nearest,)).fetchone() is None):
            nearest = None
        for (older,) in db.execute("SELECT id FROM web_knowledge WHERE superseded_by=?", (kid,)).fetchall():
            if older in doomed:
                continue
            if nearest is not None:   # the chain closes over the gap: the older version stays superseded
                db.execute("UPDATE web_knowledge SET superseded_by=?, updated_at=? WHERE id=?", (nearest, now, older))
                relinked.append(older)
                continue
            db.execute("UPDATE web_knowledge SET superseded_by=NULL, valid_until=NULL, status=CASE WHEN "
                       "status='superseded' THEN 'stale' ELSE status END, note=?, updated_at=? WHERE id=?",
                       ("its successor version was forgotten; needs re-verification", now, older))
            restored.append(older)
    _web_tombstones(db, "knowledge", [_knowledge_subject(kid, key) for kid, key, _ in rows], now)
    if _has_evolution(db):
        _drop_node_links(db, ("knowledge", "interval"), ids)
    _drop_counter_support(db, ids)
    reports = _scrub_report_ids(db, ids)
    lines = _forget_learned(db, ids)        # the rows are still there to read (a reply written before its links)
    said = _what_changed_on(db, knowledge=ids) if db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_segments'").fetchone() else set()
    lines += _delete_segments(db, said) if said else 0
    for part in _chunks(ids):
        marks = _in(part)
        db.execute(f"DELETE FROM web_knowledge WHERE id IN ({marks})", part)
        if _has_evolution(db):
            _drop_predictions(db, f"knowledge_id IN ({marks})", part)
            db.execute(f"UPDATE web_hypotheses SET knowledge_id=NULL WHERE knowledge_id IN ({marks})", part)
        db.execute(f"DELETE FROM web_predictions WHERE knowledge_id IN ({marks})", part)
        db.execute(f"DELETE FROM web_feedback WHERE knowledge_id IN ({marks})", part)
        db.execute(f"DELETE FROM web_mentions WHERE knowledge_id IN ({marks})", part)
        db.execute(f"DELETE FROM web_events WHERE json_extract(detail,'$.knowledge_id') IN ({marks})", part)
    named = {str(k) for k in ids}           # V1 K5: a web:replaces:<new>:<old> question quotes both items
    replaces = [scope for (scope,) in db.execute("SELECT DISTINCT scope FROM pending WHERE substr(scope, 1, 13) = "
                                                 "'web:replaces:'").fetchall() if set(scope[13:].split(":")) & named]
    closed = _forget_pending(db, [f"web:knowledge:{k}" for k in ids] + replaces, [], now)
    _forget_replaced_statements(db, ids)
    _drop_in_process_copies()
    return {"knowledge_deleted": ids, "versions_restored": sorted(restored), "versions_relinked": sorted(relinked),
            "pending_closed": closed, **({"transcript_lines_removed": lines} if lines else {}),
            **({"reports_marked": reports} if reports else {})}


def _scrub_report_ids(db, ids):
    """V1 K6: a stored report that drew on a forgotten knowledge item loses its id (memory.knowledge_ids and
    provisional_ids, an answer line's knowledge_id) and is marked memory.quotes_forgotten: its text may still quote the
    item (the owner is told: forget_knowledge's `remains`). Live and in a restore's replay (_drop_knowledge). Caller
    owns the txn. Returns the task ids changed."""
    doomed, changed = set(ids), []
    for part in _chunks(sorted(doomed)):
        for task_id, raw in db.execute(
                "SELECT id, result FROM web_tasks WHERE EXISTS (SELECT 1 FROM json_each(CASE WHEN json_valid(result) "
                "AND json_type(result, '$.memory.knowledge_ids') = 'array' THEN json_extract(result, "
                f"'$.memory.knowledge_ids') END) j WHERE j.value IN ({_in(part)}))", part).fetchall():
            if task_id in changed:
                continue
            report = json.loads(raw)
            memory = report["memory"]
            for key in ("knowledge_ids", "provisional_ids"):
                if isinstance(memory.get(key), list):
                    memory[key] = [i for i in memory[key] if i not in doomed]
            memory["quotes_forgotten"] = True
            for line in report.get("answer") or []:
                if isinstance(line, dict) and line.get("knowledge_id") in doomed:
                    del line["knowledge_id"]
            db.execute("UPDATE web_tasks SET result=? WHERE id=?", (_dump(report), task_id))
            changed.append(task_id)
    return sorted(changed)


def _remains(db, task_ids):
    """V1 K6: what a knowledge forget leaves in reports, for the owner: the tasks still held whose report the item was
    found in or quoted, and the command that removes each. {} when none."""
    held = [t for t in sorted(set(task_ids)) if db.execute("SELECT 1 FROM web_tasks WHERE id=?", (t,)).fetchone()]
    if not held:
        return {}
    return {"remains": {"tasks": held, "says": " ".join(
        f"The report of research task {t} still holds text the forgotten item was found in or quoted; "
        f"`nsf forget research {t}` removes that task with its report." for t in held)}}


def _forget_replaced_statements(db, ids):
    """ADR-061 (security review M1): the supersession rule's question, recorded under the NEW version's scope, quotes
    the statement it replaced. When that replaced version is forgotten, the question loses its text (the record
    keeps only the replaced id, a number). Caller owns the txn."""
    for part in _chunks(sorted(set(ids))):
        for (kid,) in db.execute("SELECT id FROM web_knowledge WHERE json_extract(verification, "
                                 f"'$.supersession.replaced') IN ({_in(part)})", part).fetchall():
            db.execute("UPDATE pending SET question=? WHERE scope=? AND resolution LIKE 'answered by the supersession "
                       "rule%'", (_WEB_QUESTION, f"web:knowledge:{kid}"))


def _scrub_rule_records(db):
    """ADR-061 (security review M1): a supersession record written before the fix lane kept the replaced row's
    sources and supporting claims; every web forget (live or replayed) cuts such a record down to the columns the
    replacement changed (consolidate.RESTORE_COLUMNS), so a forgotten source is neither kept there nor written back by
    a revert. Caller owns the txn. Returns the records changed."""
    from ..webcortex.consolidate import RESTORE_COLUMNS
    changed = 0
    for kid, raw in db.execute("SELECT id, verification FROM web_knowledge WHERE json_extract(verification, "
                               "'$.supersession.previous') IS NOT NULL").fetchall():
        value = json.loads(raw)
        previous = value["supersession"]["previous"]
        if isinstance(previous, dict) and set(previous) - set(RESTORE_COLUMNS):
            value["supersession"]["previous"] = {k: v for k, v in previous.items() if k in RESTORE_COLUMNS}
            db.execute("UPDATE web_knowledge SET verification=? WHERE id=?", (_dump(value), kid))
            changed += 1
    return changed


def _web_cascade(db, removed_claims, now):
    """Re-check knowledge after claims were removed. Caller owns the txn. Returns effects."""
    removed = set(removed_claims)
    surviving = lambda cid: db.execute("SELECT 1 FROM web_claims WHERE id=? LIMIT 1",  # noqa: E731
                                       (cid,)).fetchone() is not None
    gone = {cid for cid in removed if not surviving(cid)}
    doomed, weakened = [], []
    if gone:
        for kid, supporting, contradicting, status in db.execute(
                "SELECT id,supporting,contradicting,status FROM web_knowledge").fetchall():
            support = json.loads(supporting or "[]")
            against = json.loads(contradicting or "[]")
            kept = [c for c in support if c not in gone]
            kept_against = [c for c in against if (c.get("claim") if isinstance(c, dict) else c) not in gone]
            if support and not kept:
                doomed.append(kid)
            elif kept != support or kept_against != against:
                new_status = "stale" if status in ("provisional", "accepted") and kept != support else status
                db.execute("UPDATE web_knowledge SET supporting=?, contradicting=?, status=?, note=?, updated_at=? "
                           "WHERE id=?", (_dump(kept), _dump(kept_against), new_status,
                                          f"lost {len(support) - len(kept)} supporting claim(s) to a forget; "
                                          "needs re-verification" if kept != support else None, now, kid))
                weakened.append(kid)
        for part in _chunks(sorted(gone)):
            marks = _in(part)
            db.execute(f"DELETE FROM web_claim_links WHERE src IN ({marks}) OR dst IN ({marks})", (*part, *part))
            db.execute(f"DELETE FROM web_mentions WHERE claim_id IN ({marks})", part)
            if _has_evolution(db):   # entity co-mention edges cite the claim; hypotheses state a claim's text
                db.execute(f"DELETE FROM web_claim_links WHERE json_extract(detail,'$.claim') IN ({marks})", part)
                hypotheses = _ids(db, f"SELECT DISTINCT h.id FROM web_hypotheses h, json_each(h.claims) j "
                                      f"WHERE j.value IN ({marks})", part)
                _drop_hypotheses(db, hypotheses)
    effects = _drop_knowledge(db, doomed, now)
    effects["knowledge_stale"] = sorted(set(weakened) - set(doomed))
    effects["claims_removed"] = len(gone)
    db.execute("DELETE FROM web_entities WHERE id NOT IN (SELECT entity_id FROM web_mentions)")
    return effects


def _premise_cascade(db, effects, now):
    """Lane K (ADR-055): premise rows and re-check marks naming what this forget removed go; what rested on it is
    marked "to re-check" (webcortex.premises.purge); reflection lines naming it go (reflection.purge).
    effects["premises"] only when something changed."""
    from ..webcortex import premises, reflection     # lazy, as the other webcortex imports here
    found = premises.purge(db, now)
    found["reflection_lines_removed"] = reflection.purge(db)
    if any(found.values()):
        effects["premises"] = found
    grown = purge_growth(db, now)
    if grown:
        effects["growth"] = grown
    sleep = purge_sleep(db, now)
    if sleep:
        effects["sleep"] = sleep
    return effects


# Every reference schema.SLEEP_REF_ID describes, found anywhere in a string, kind and hex in any case: an integer kind
# and its digits (groups 1, 2; with a leading zero or more digits than a rowid has, too), a claim (3, 4), a task (5, 6)
# or an agenda id (7). And the bare ids of a task and a claim (S1R_CODE_1 N3: "tasks:<uuid>", "x-<uuid>",
# "claims:<24 hex>"): a uuid (8) or a run of exactly 24 hex (9) anywhere, not inside a longer hex run (a 32-hex cycle
# or agenda id, a digest), read as the id of a task and of a claim. Last an opportunity (10, 11; schema 42).
_HEX = "0-9a-fA-F"
_SLEEP_REF_IN = re.compile(rf"(?i)({'|'.join(SLEEP_INTEGER_KINDS)}):([0-9]+)|(claim):({SLEEP_REF_ID['claim']})"
                           rf"|(task):({SLEEP_REF_ID['task']})|(sla_[0-9a-f]{{32}})"
                           rf"|(?<![{_HEX}])([{_HEX}]{{8}}-[{_HEX}]{{4}}-[{_HEX}]{{4}}-[{_HEX}]{{4}}-[{_HEX}]{{12}})"
                           rf"(?![{_HEX}])|(?<![{_HEX}])([{_HEX}]{{24}})(?![{_HEX}])"
                           rf"|(opportunity):({SLEEP_REF_ID['opportunity']})")
# SQL: the JSON text `{c}` may hold something _SLEEP_REF_IN finds in a string it decodes to (L3: only such rows are
# parsed). A superset, never fewer, cheapest first: a kind's marker in any ASCII case (LIKE; its "_" and "%" only
# widen it), a uuid's last four groups (GLOB anchored on its "-"), a backslash escape, a character outside ASCII (a
# case-insensitive match of a non-ASCII letter such as the Kelvin sign: byte length above character length), and any
# run of 24 hex (a claim's id; an agenda id's 32 hex hold one too).
_SLEEP_HEX = "[0-9a-fA-F]"
_SLEEP_MAY_REFER = " OR ".join(
    [f"{{c}} LIKE '%{kind}:%'" for kind in (*SLEEP_INTEGER_KINDS, "claim", "task", "opportunity")]
    + ["{c} GLOB '*-" + "-".join(_SLEEP_HEX * n for n in (4, 4, 4, 12)) + "*'", "instr({c}, '\\') > 0",
       "length(CAST({c} AS BLOB)) > length({c})", "{c} GLOB '*" + _SLEEP_HEX * 24 + "*'"])


def _sleep_scrub(db):
    """(held, kept) of one scrub, sharing one cache of lookups: held(kind, id) whether the record is held now;
    kept(value) the value without every string and key that contains a reference to something not held."""
    known = {}

    def held(kind, rid):
        if (kind, rid) not in known:
            if kind == "agenda":
                found = db.execute("SELECT 1 FROM sleep_agenda WHERE id=?", (rid,)).fetchone()
            elif kind in SLEEP_INTEGER_KINDS:
                digits = rid.lstrip("0") or "0"                 # (int() of thousands of digits would raise)
                found = (rid.isascii() and rid.isdigit() and len(digits) <= 19 and int(digits) <= MAX_ROWID
                         and db.execute(f"SELECT 1 FROM {SLEEP_REF_TABLES[kind]} WHERE id=?", (int(digits),)).fetchone())
            else:
                found = db.execute(f"SELECT 1 FROM {SLEEP_REF_TABLES[kind]} WHERE id=? LIMIT 1", (rid,)).fetchone()
            known[(kind, rid)] = bool(found)
        return known[(kind, rid)]

    def clean(text):
        if len(text) < 24 and ":" not in text and "-" not in text:     # no match fits: a fixed word, a key
            return True
        for m in _SLEEP_REF_IN.finditer(text):
            i = m.lastindex
            kind, rid = {7: ("agenda", m[7]), 8: ("task", m[8]), 9: ("claim", m[9])}.get(i) or (m[i - 1], m[i])
            if not held(kind.lower(), rid.lower()):
                return False
        return True

    def kept(value):
        if isinstance(value, dict):
            return {k: kept(v) for k, v in value.items() if clean(k) and not (isinstance(v, str) and not clean(v))}
        if isinstance(value, list):
            return [kept(v) for v in value if not (isinstance(v, str) and not clean(v))]
        return value

    return held, kept


def sleep_held(db, value):
    """`value` (a JSON value about to be stored in a sleep table) without every string and object key that contains a
    reference to something no longer held, by purge_sleep's rule (step 2). Called inside the write transaction that
    stores the value (S1R_CODE_1 N4), so a forget committed before it is never undone by the write: a reference read
    before the forget is dropped here. A string at the top level that is not held gives None."""
    _, kept = _sleep_scrub(db)
    if isinstance(value, str):
        return value if kept([value]) else None
    return kept(value)


def purge_growth(db, now=None) -> dict:
    """After records were forgotten, as purge_sleep and before it: what growth could learn from what is gone is
    withdrawn, with its unfinished steps (growth.store.purge; the references went by schema 42's triggers). Caller owns
    the txn. Returns what changed, {} when nothing did."""
    from ..growth import store as growth     # lazy, as the webcortex imports here
    if now is None:
        import time
        now = time.time()
    return growth.purge(db, now)


def purge_sleep(db, now=None) -> dict:
    """After records were forgotten (a live web forget or a restore's replay, through _premise_cascade).

    1. An agenda item whose `ref` or research task (`task_id`) names a record no longer held is deleted; an item it
       led to keeps its own `ref` and loses the link (cleared here, also in a copy opened without foreign keys).
       When its own `ref` went but its research task is still held and not finished, that task's cancel is requested
       first (orchestrator.cancel_within, at `now`: the task stopped by the forget's item no longer runs outside the
       cycle's window and budget, S1R_CODE_1 N6).
    2. In the step results, the cycle reports and the day snapshots, a string or an object key is removed (a list
       loses the element, an object the member) when it CONTAINS a reference to something no longer held: a match,
       anywhere in it and in any case, of "<kind>:<id>" with a kind of schema.SLEEP_REF_TABLES and an id of the shape
       schema.SLEEP_REF_ID gives that kind (digits for the four integer kinds, with or without a leading zero, any
       number of them: more than a rowid holds names nothing held; 24 hex for a claim; a uuid for a task), or of an
       agenda id. So a whole reference ("task:<uuid>") and a sentence holding one go alike when the record went.
       A bare id inside any string is found too (S1R_CODE_1 N3): a uuid ("x-<uuid>", "tasks:<uuid>") is read as a
       task's id and a run of exactly 24 hex ("claims:<24 hex>") as a claim's, and goes when no such record is held.
       Everything else is kept: numbers, booleans, null, and a string or key with no such match, such as a fixed word
       of the form "<kind>:<word>" whose word cannot be an id of that kind ("knowledge:accepted", "task:skipped").
       A bare integer cannot be told from a count: the writers never write one as an id (sleep/refs.py).
       Only the rows whose text may hold such a match are parsed (_SLEEP_MAY_REFER, a superset: L3 of
       S1R_SECURITY_1); a row of numbers and fixed words only is not read again at every forget.
    3. The forget always wins: a value that may hold a reference (step 2's prefilter) and cannot be read or walked
       (not JSON Python reads, nested too deep), or whose rewrite a CHECK refuses, is replaced by '{}' and counted in
       "unreadable". A value whose text holds no marker, no escape and no character outside printable ASCII cannot
       decode to a string holding a reference, so it is left as it is.
    Caller owns the txn. Returns {"agenda_removed", "tasks_cancelled", "steps", "cycles", "snapshots", "unreadable"}
    of what changed, {} when nothing did (always for an individual that never slept: four empty tables)."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='sleep_agenda'").fetchone() is None:
        return {}
    held, kept = _sleep_scrub(db)
    out = {"agenda_removed": 0, "tasks_cancelled": 0, "unreadable": 0}
    for aid, ref, task_id in db.execute("SELECT id, ref, task_id FROM sleep_agenda").fetchall():
        kind, _, rid = ref.partition(":")
        if not held(kind, rid) or (task_id is not None and not held("task", task_id)):
            if task_id is not None and held("task", task_id):
                from ..webcortex import orchestrator     # lazy, as the other webcortex imports here
                if now is None:
                    import time
                    now = time.time()
                db.execute("SAVEPOINT sleep_task_cancel")
                try:
                    asked = orchestrator.cancel_within(db, task_id, now)
                except Exception:   # the forget always wins: a cancel that fails (a usage its settlement cannot read)
                    db.execute("ROLLBACK TO sleep_task_cancel")      # becomes the flag its next stop check reads
                    asked = db.execute(
                        f"UPDATE web_tasks SET cancel_requested=1, updated_at=? WHERE id=? AND status NOT IN "
                        f"({_in(orchestrator.TERMINAL_STATES)})", (now, task_id, *orchestrator.TERMINAL_STATES)
                    ).rowcount > 0
                db.execute("RELEASE sleep_task_cancel")
                out["tasks_cancelled"] += bool(asked)
            db.execute("UPDATE sleep_agenda SET parent=NULL WHERE parent=?", (aid,))   # also where keys are off
            out["agenda_removed"] += db.execute("DELETE FROM sleep_agenda WHERE id=?", (aid,)).rowcount
    for name, table, column, key in (("steps", "sleep_steps", "result", "rowid"),
                                     ("cycles", "sleep_cycles", "report", "id"),
                                     ("snapshots", "sleep_snapshots", "record", "day")):
        out[name] = 0
        may = _SLEEP_MAY_REFER.format(c=column)
        for row_key, text in db.execute(f"SELECT {key}, {column} FROM {table} WHERE {may}").fetchall():
            try:
                value = json.loads(text)
                left = kept(value)
                new = None if left == value else json.dumps(left, ensure_ascii=False, separators=(",", ":"),
                                                            allow_nan=False)
            except (ValueError, TypeError, RecursionError):
                new = "{}"
                out["unreadable"] += 1
            if new is None:
                continue
            try:
                db.execute(f"UPDATE {table} SET {column}=? WHERE {key}=?", (new, row_key))
            except sqlite3.IntegrityError:          # the rewrite is longer than the stored text (a number written out)
                db.execute(f"UPDATE {table} SET {column}='{{}}' WHERE {key}=?", (row_key,))
                out["unreadable"] += 1
            out[name] += 1
    return {k: v for k, v in out.items() if v}


# effects key of a web forget's core: the earliest creation time of the research it removed (popped by _web_finish,
# never logged); a metrics snapshot written before it cannot count that research (rebuild_metrics)
METRICS_FROM = "_metrics_from"


def _earliest(*times):
    held = [t for t in times if t is not None]
    return min(held) if held else None


def _task_times(db, task_ids):
    """The earliest creation time of these tasks (None when none is held)."""
    found = []
    for part in _chunks(sorted({t for t in task_ids if t})):
        found += [t for (t,) in db.execute(f"SELECT min(created_at) FROM web_tasks WHERE id IN ({_in(part)})", part)]
    return _earliest(*found)


def rebuild_metrics(db, since, now):
    """The Web Cortex metrics snapshots (web_metrics) after a forget that removed research created at `since` or
    later (owner decision 2026-11-30: "Rebuild after a forget"). A snapshot written before `since` cannot count it
    and stays as it is. Of the later ones, by kind:
    - calibration (evolution.record_calibration): computed from the settled predictions held, so the points are
      replaced by one point recomputed from what remains (evolution.record_calibration, now);
    - evolution (evolution.metrics with record) and procedural (evolution.update_research_policy): their inputs were
      not kept (evolution counts records as they stood at `as_of`; a procedural weight moved from the weights before
      it, step by step, each step from the records of its day), so they cannot be recomputed: the points are deleted,
      and the procedural policy in force is the last point left (revert_research_policy reads it as before);
    - adaptation (evolution.model_adaptation_guard): the guard's decisions about a weight-changing request, names and
      booleans only, never from research: kept.
    Caller owns the txn. Runs in the live forget (_web_finish) and in every checkpoint replay (replay_web_forgets),
    so a restored or rewritten copy ends with the same points. Returns {kind: {"removed": n[, "recomputed": 1]}} of
    the kinds that changed."""
    if since is None:
        return {}
    out = {}
    for kind in ("calibration", "evolution", "procedural"):
        removed = db.execute("DELETE FROM web_metrics WHERE kind=? AND computed_at>=?", (kind, since)).rowcount
        if removed:
            out[kind] = {"removed": removed}
    if "calibration" in out:
        from ..webcortex import evolution      # lazy, as the other webcortex imports here
        evolution.record_calibration(db, now)
        out["calibration"]["recomputed"] = 1
    return out


def _web_finish(db, kind, target, effects, now):
    """Stale checkpoints, state version and deletion_log. Caller owns the txn. `target` is persisted: it must
    not carry forgotten payload (a URL or domain goes in as its digest label)."""
    _scrub_rule_records(db)
    owe_repair(db)      # what this forget's moment may have left in a transcript: the next sweep repairs it
    _premise_cascade(db, effects, now)
    _imagined_cascade(db, effects, now)
    rebuilt = rebuild_metrics(db, effects.pop(METRICS_FROM, None), now)
    if rebuilt:
        effects["web_metrics"] = rebuilt
    effects["checkpoints_stale"] = _stale_all(db)
    effects["state_version"] = store.bump_state_version(db)
    db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
               (kind, target, now, json.dumps(effects, sort_keys=True)))
    return effects


def _unreferenced(db, urls, shas):
    """Of a removed task's public-cache keys, those no remaining web_sources row still references."""
    still = set()
    for part in _chunks(sorted(urls)):
        marks = _in(part)
        for row in db.execute(f"SELECT url,final_url,canonical_url FROM web_sources WHERE canonical_url IN ({marks}) "
                              f"OR url IN ({marks}) OR final_url IN ({marks})", (*part, *part, *part)):
            still.update(u for u in row if u)
    kept_shas = set()
    for part in _chunks(sorted(shas)):
        kept_shas.update(_ids(db, f"SELECT content_sha256 FROM web_sources WHERE content_sha256 IN ({_in(part)})",
                              part))
    return sorted(set(urls) - still), sorted(set(shas) - kept_shas)


def _claim_texts(db, claim_ids):
    """The texts of the claims (read before they are deleted: _forget_quoted)."""
    texts = set()
    for part in _chunks(sorted(claim_ids)):
        texts.update(t for (t,) in db.execute(f"SELECT text FROM web_claims WHERE id IN ({_in(part)})", part) if t)
    return texts


def _forget_quoted(db, texts):
    """review3b N6: a contradiction question (the ask path under the held item's scope, and the supersession rule's
    answered one) quotes the sentence of the claim that contradicted, «...». When that claim is forgotten its quote is
    replaced by «#forgotten» (the question keeps its state: the contradiction may still stand on other sources), so
    the forgotten sentence stays nowhere. A quote of the same sentence from a source that is kept is replaced too
    (the safe side); the held item's own statement ("known «...»") is the item's and stays while the item does.
    Caller owns the txn; a restore replays it with the forget. Returns the questions changed."""
    from ..webcortex import consolidate, knowledge
    quotes = set()
    for t in texts:
        for variant in (t, consolidate.safe_text(t)):
            if variant and variant != consolidate.WITHHELD:
                quotes.add(f"«{knowledge.quote(variant)}»")
    changed = []
    if not quotes:
        return changed
    for pid, question in db.execute("SELECT id, question FROM pending WHERE substr(scope,1,4)='web:' AND "
                                    "instr(question,'«')>0").fetchall():
        known = re.match(r"(.*?known «[^»]*»)(.*)", question, re.DOTALL)
        head, rest = (known.group(1), known.group(2)) if known else ("", question)
        redacted = rest
        for q in quotes:
            redacted = redacted.replace(q, "«" + _WEB_QUESTION + "»")
        if redacted != rest:
            db.execute("UPDATE pending SET question=? WHERE id=?", (head + redacted, pid))
            changed.append(pid)
    return changed


def _sourcing_plan(db, claim_ids):
    """{digit token: (earliest time a claim stating it was read, the subject names of those claims)} of the specific
    values of the claims (security review M3's mark). A claim that names no subject marks nothing (review3b N9: the
    mark needs a shared subject name, as echo recognition's own source check does)."""
    from ..webcortex import consolidate
    plan = {}
    for part in _chunks(sorted(claim_ids)):
        for values, at, text in db.execute(
                f"SELECT claim_values, retrieved_at, text FROM web_claims WHERE id IN ({_in(part)})", part).fetchall():
            try:
                listed = json.loads(values or "[]")
            except ValueError:
                continue
            names = consolidate._name_set(text or "")
            if not names or not isinstance(at, (int, float)):
                continue
            for v in listed if isinstance(listed, list) else ():
                if isinstance(v, str) and consolidate._specific(v):
                    for token in consolidate._DIGITS.findall(v):
                        first, known = plan.get(token, (at, set()))
                        plan[token] = (min(first, at), known | names)
    return plan


def _task_versions(db):
    """{rowid: (status, updated_at)} of every task, read from the covering index web_tasks_status (no result is
    read): a task whose result was written since an earlier reading shows here as changed."""
    return {rowid: (status, at) for rowid, status, at in db.execute("SELECT rowid, status, updated_at FROM web_tasks")}


def _answer_rows(db, tokens, rowids=None):
    """rowids of tasks with a model-written result one of whose digit runs is a token: ONE pass over the results
    (or over `rowids`), whatever the number of tokens (review3b N2: one LIKE scan per 100 tokens before)."""
    from ..webcortex import consolidate
    found = set()
    if rowids is None:
        rows = db.execute("SELECT rowid, result FROM web_tasks WHERE result LIKE '%model:%'")
    else:
        rows = (r for part in _chunks(sorted(rowids)) for r in db.execute(
            f"SELECT rowid, result FROM web_tasks WHERE rowid IN ({_in(part)}) AND result LIKE '%model:%'", part))
    for rowid, raw in rows:
        if isinstance(raw, str) and not tokens.isdisjoint(consolidate._DIGITS.findall(raw)):
            found.add(rowid)
    return found


def prepare_sourced_marks(db, claim_ids):
    """The read-only half of _mark_sourced_answers, run BEFORE the forget's write transaction (review3b N2: the scan
    of every task result held the write lock, 6.9 s for one page at 10,000 tasks, so other writers met their busy
    timeout): the tokens, the candidate answers and every task's version at the time of the scan."""
    plan = _sourcing_plan(db, claim_ids)
    if not plan:
        return {"tokens": frozenset(), "rows": frozenset(), "seen": {}}
    seen = _task_versions(db)
    return {"tokens": frozenset(plan), "rows": frozenset(_answer_rows(db, set(plan))), "seen": seen}


def _mark_sourced_answers(db, claim_ids, prepared=None):
    """ADR-061 (security review M3): before claims are forgotten, every stored model-written answer sentence that
    states a specific value of one of them (a digit run equal to the value's), names a subject the claim named, and
    was written at or after that claim was read is marked as having had a source (reasoning["sourced"]: indexes of
    its text's sentences; answer[i]["sourced"]: true). The mark names no forgotten content. Without it, echo
    recognition would take the answer for the individual's own unsourced text once its source is gone, and later
    honest pages stating the value would be discarded as its echoes for ever.
    Caller owns the txn (the live forget and every checkpoint replay). With `prepared` (prepare_sourced_marks, made
    before the transaction for these claims) only its candidate answers and the tasks changed since it was made are
    read here; without it (or when the claims now state a token it did not plan for) one pass over every result.
    Returns the answers marked."""
    from ..webcortex import consolidate, text as T
    plan = _sourcing_plan(db, claim_ids)
    if not plan:
        return 0
    tokens = set(plan)
    if prepared is not None and tokens <= prepared["tokens"]:
        now_seen = _task_versions(db)
        changed = {r for r, v in now_seen.items() if prepared["seen"].get(r) != v}
        rowids = (set(prepared["rows"]) & set(now_seen)) | _answer_rows(db, tokens, changed)
    else:
        rowids = _answer_rows(db, tokens)
    marked = set()

    def hit(sentence, stated):
        runs = set(consolidate._DIGITS.findall(sentence))
        return any(t in runs for t in stated) and bool(consolidate._name_set(sentence) &
                                                        set().union(*(plan[t][1] for t in stated if t in runs)))
    for part in _chunks(sorted(rowids)):
        for rowid, at, raw in db.execute(f"SELECT rowid, coalesce(finished_at, updated_at, created_at), result FROM "
                                         f"web_tasks WHERE rowid IN ({_in(part)})", part).fetchall():
            try:
                result = json.loads(raw)
            except (TypeError, ValueError):
                continue
            reasoning = result.get("reasoning") if isinstance(result, dict) else None
            if not isinstance(reasoning, dict) or not str(reasoning.get("generated_by") or "").startswith("model:"):
                continue
            stated = [t for t in tokens if plan[t][0] <= (at or 0)]
            if not stated:
                continue
            changed = False
            if isinstance(reasoning.get("text"), str):
                hits = {i for i, s in enumerate(T.sentences(reasoning["text"])) if hit(s, stated)}
                if hits - set(reasoning.get("sourced") or ()):
                    reasoning["sourced"] = sorted(hits | set(reasoning.get("sourced") or ()))
                    changed = True
            for a in reasoning.get("answer") or ():
                if isinstance(a, dict) and isinstance(a.get("text"), str) and not a.get("sourced") and \
                        hit(a["text"], stated):
                    a["sourced"] = True
                    changed = True
            if changed:
                db.execute("UPDATE web_tasks SET result=? WHERE rowid=?", (_dump(result), rowid))
                marked.add(rowid)
    return len(marked)


def _forget_research_core(db, task_id, now, marks=None, transcript=None):
    """Remove one task and what rested only on it. Caller owns the txn. Returns (effects, cache) or None. `marks`:
    prepare_sourced_marks for its claims, made before the transaction (review3b N2); `transcript`: transcript_reads, for
    a caller that forgets many tasks (_forget_task_transcript)."""
    if db.execute("SELECT 1 FROM web_tasks WHERE id=?", (task_id,)).fetchone() is None:
        return None
    claim_ids = _ids(db, "SELECT DISTINCT id FROM web_claims WHERE task_id=?", (task_id,))
    _mark_sourced_answers(db, claim_ids, marks)
    quoted = _claim_texts(db, claim_ids)
    sources = db.execute("SELECT url,final_url,canonical_url,content_sha256 FROM web_sources WHERE task_id=?",
                         (task_id,)).fetchall()
    _uncount_mode(db, task_id)          # reads the task's finish events, so before they go
    deleted = {table: db.execute(f"DELETE FROM {table} WHERE task_id=?", (task_id,)).rowcount
               for table in ("web_events", "web_sources", "web_claims", "web_claim_links", "web_mentions",
                             "web_feedback")}
    if _has_evolution(db):
        _drop_hypotheses(db, _ids(db, "SELECT id FROM web_hypotheses WHERE task_id=?", (task_id,)))
        _drop_node_links(db, ("observation",), [task_id])
        _scrub_observations(db, task_id)
    db.execute("UPDATE web_predictions SET task_id=NULL WHERE task_id=?", (task_id,))
    db.execute("UPDATE web_tasks SET parent_id=NULL WHERE parent_id=?", (task_id,))
    db.execute("UPDATE web_monitors SET last_task_id=NULL WHERE last_task_id=?", (task_id,))
    db.execute("UPDATE web_knowledge SET task_id=NULL WHERE task_id=?", (task_id,))
    _unlink_ledger(db, task_id)
    _drop_node_session(db, task_id)
    _scrub_voice_context(db, task_id)
    lines = _forget_task_transcript(db, task_id, transcript)
    _forget_emissions(db, task_id)
    created, mode = db.execute("SELECT created_at, mode FROM web_tasks WHERE id=?", (task_id,)).fetchone()
    _before_nervous(db, task_id, now)
    db.execute("DELETE FROM web_tasks WHERE id=?", (task_id,))     # an action task's episodes go by trigger (30)
    _web_tombstones(db, "task", [task_id], now)
    _forget_nervous(db, task_id, mode, now)
    effects = _web_cascade(db, claim_ids, now)
    effects["pending_closed"] = sorted(set(effects["pending_closed"]) | set(_forget_task_questions(db, task_id, now)))
    effects["questions_redacted"] = _forget_quoted(db, quoted)
    effects["deleted"] = deleted
    effects["transcript_lines_removed"] = lines + effects.get("transcript_lines_removed", 0)
    effects[METRICS_FROM] = created
    urls, shas = _unreferenced(db, {u for r in sources for u in r[:3] if u}, {r[3] for r in sources if r[3]})
    return effects, {"urls": urls, "sha256": shas}


def _before_nervous(db, task_id, now):
    """What the nervous record must do while the task's episodes are still held (CONTINUAL: the routes)."""
    from ..nervous import record
    record.before_forget(db, task_id, now)


def _forget_nervous(db, task_id, mode, now):
    """NERVOUS AMENDMENTS E2: the nervous record's references naming the task and every orphan reference go (in the
    forget's transaction, live and in a replayed copy); an action task's captures go from the sidecar folder (a copy
    without one has none). The episodes, steps and orphan percept summaries went with the task row by trigger."""
    from ..nervous import record
    uuid_shaped = re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", task_id)
    if record.present(db, "nervous_refs"):
        record.invalidate_for_forget(db, now, tasks=[task_id] if uuid_shaped else [])
    path = store.database_path(db)
    if mode == "act" and uuid_shaped and path:
        from ..nervous import sidecar
        try:
            sidecar.forget_task(sidecar.folder(path), task_id)
        except (OSError, ValueError):       # the row is gone; a capture left behind is pruned by capture_days
            pass


def _forget_emissions(db, task_id):
    """ADR-067: the fingerprints of what the task's answer emitted (webcortex/emitted.py), removed with the task in the
    live forget and in every checkpoint replay (primary-key lookups only; rows exist only while own_text_provenance
    was on)."""
    from ..webcortex import emitted
    emitted.forget_task(db, task_id)


def _forget_emitted_knowledge(db, ids):
    """ADR-067: the fingerprints of a forgotten knowledge item's subject names and values (read before the rows go),
    in the live forget and in every checkpoint replay."""
    from ..webcortex import emitted
    emitted.forget_knowledge(db, ids)


def _unlink_ledger(db, task_id):
    """R6 D11: the task's daily-budget row (autonomy_ledger) keeps its numbers, so forgetting never refunds a budget,
    but no longer names the task: its key becomes a random 'forgotten:' id and its open and settle times the start of
    its UTC day (the day is all a budget reads). Runs in the live forget and in every checkpoint replay."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='autonomy_ledger'").fetchone() is None:
        return
    db.execute("UPDATE autonomy_ledger SET task_id=?, opened_at=CAST(strftime('%s', day) AS REAL), "
               "settled_at=CASE WHEN settled_at IS NULL THEN NULL ELSE CAST(strftime('%s', day) AS REAL) END "
               "WHERE task_id=?", ("forgotten:" + secrets.token_hex(12), task_id))


def _drop_node_session(db, task_id):
    """A research session is named by its root task's id (webcortex/nodes.py): a forgotten root task takes the row of
    which node drives that session with it (its continuations, roots of their own now, are not owned by it). Runs in
    the live forget and in every checkpoint replay."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='autonomy_sessions'").fetchone() is None:
        return
    db.execute("DELETE FROM autonomy_sessions WHERE session=?", (task_id,))


_FINISHES = ("completed", "partial", "failed", "cancelled")     # webcortex.types.TERMINAL_STATES
_MODE_TOTALS = ("requests", "pages", "bytes")


def _uncount_mode(db, task_id):
    """Take a forgotten task out of its mode's statistics (web_strategies 'mode:<mode>', state.record_mode_outcome:
    shown, never rewarded). Every run the record counted wrote the task's finish event in the same transaction (kind:
    the status; detail: the run's `limitations`, which no other event of those kinds carries), so the finish events
    say exactly which runs and statuses to take back, in the live file and in any older copy; the request, page and
    byte totals go back by the task's own usage (a run's usage includes the runs before it, so a task that failed and
    ran again gives back the last run's). Never below zero; a status no run holds any more leaves the record, and so
    does the record when no run is left. Runs in the live forget and in every checkpoint replay (before the events
    go). Caller owns the txn."""
    task = db.execute("SELECT mode, usage FROM web_tasks WHERE id=?", (task_id,)).fetchone()
    finishes = {}
    for kind, detail in db.execute(f"SELECT kind, detail FROM web_events WHERE task_id=? AND kind IN "
                                   f"({_in(_FINISHES)})", (task_id, *_FINISHES)).fetchall():
        try:
            parsed = json.loads(detail or "{}")
        except (TypeError, ValueError):
            parsed = None
        counted = isinstance(parsed, dict) and "limitations" in parsed
        if counted:
            finishes[kind] = finishes.get(kind, 0) + 1
    name = f"mode:{task[0]}" if task else None
    row = db.execute("SELECT state FROM web_strategies WHERE name=?", (name,)).fetchone() if finishes else None
    try:
        stats = json.loads(row[0]) if row else None
    except (TypeError, ValueError):
        stats = None
    if not isinstance(stats, dict):
        return
    try:
        usage = json.loads(task[1] or "{}")
    except (TypeError, ValueError):
        usage = {}
    usage = usage if isinstance(usage, dict) else {}

    def less(key, amount):
        held = stats.get(key)
        if isinstance(held, (int, float)) and not isinstance(held, bool):
            stats[key] = max(0, held - amount)

    less("runs", sum(finishes.values()))
    for status, n in finishes.items():
        less(status, n)
        if stats.get(status) == 0:
            del stats[status]
    for key in _MODE_TOTALS:
        try:
            amount = int(usage.get(key, 0) or 0)       # as the record added it
        except (TypeError, ValueError):
            amount = 0
        less(f"total_{key}", amount)
    if stats.get("runs") == 0:
        db.execute("DELETE FROM web_strategies WHERE name=?", (name,))
    else:
        db.execute("UPDATE web_strategies SET state=? WHERE name=?", (_dump(stats), name))


_VOICE_TASK_KEYS = {"last_task_id": ("last_task_id", "last_objective", "last_instruction"),
                    "follow_task_id": ("follow_task_id", "follow_by")}


# The fixed wording in which voice/bridge.py quotes a research question in a reply that is not about one task by id
# (Bridge._confirm, _forget, _remember, _history; the hub's "Not done: <summary>" of a declined confirmation; the
# clarifying reply of a follow-up whose previous question names no subject, webcortex.intent.followup). Every
# rendering of a question comes from _rendered, and every quoted question is read back by _quoted_question: the two
# functions decide both whether a line quotes the forgotten task and whether another task has the same question.
_CONFIRM_ASK = " (Say 'confirm' or press Confirm within "        # Bridge._confirm: the end of a prompt's text
_FORGET_ASK = ("Forget the research on ", ", its sources and the knowledge that rests only on it?")
_REMEMBER_ASK = re.compile(r"Accept \d+ conclusions? from the research on (.*) into memory\?", re.DOTALL)
_HISTORY_STATES = ("finished", "finished with a partial result", "failed", "cancelled", "waiting to start",
                   "still in progress")                         # Bridge._history's state words, a closed set
_QUOTING_INTENTS = ("forget", "remember", "deny", "history", "clarify")
_HISTORY_HEAD = "Your recent research, newest first:"
_SAID_LAST = "In this conversation you last asked about "      # Bridge._history's spoken sentences that quote
_SAID_RECENT = "Your most recent research is "                 # the conversation line and the first listed task
_LEGACY_PROMPTS = ("That question contains private data (", 'I heard "')   # prompts that can start research
_CLARIFY_QUOTE = ("your previous question (“", "”) names no ")             # voice.bridge.QUOTED_PREVIOUS ...
_CLARIFY_LIMIT = 80                                                         # webcortex.intent.followup's _cap
# The replies to a research ask that start no task (voice.bridge.Bridge._submit_locked): the confirmation private data
# needs, a refusal, a limit. Each records the question it was asked ("asks", voice.bridge.asked_digest); one written
# before that is known by the line it answers (_earlier_asks).
_ASK_INTENTS = ("research", "refused", "rate_limited")
_LEARNED_STATES = ("provisional", "accepted", "stale")          # Bridge._learned_since's state words (its listing)
_LEARNED_EXAMPLE = "For example, "                              # voice.bridge.LEARNED_EXAMPLE


def _rendered(objective, limit, strip=False):
    """A research question as the bridge renders it in a quote: its first `limit` characters, and for the
    conversation's last question (a session context value, stripped) without the spaces at its ends; strip="cap":
    as a clarifying reply quotes it (the context value, its first 300 characters, whitespace joined, cut to `limit`
    with an ellipsis: webcortex.intent._cap)."""
    if strip == "cap":
        text = " ".join(str(objective or "")[:300].split())
        return text if len(text) <= limit else text[:limit - 1] + "…"
    text = str(objective or "")[:limit]
    return text.strip() if strip else text


def _summary_question(summary):
    """(limit, strip, question) a forget or remember confirmation's summary quotes, else None."""
    head, tail = _FORGET_ASK
    if summary.startswith(head) and summary.endswith(tail) and len(summary) >= len(head) + len(tail):
        return 100, False, summary[len(head):len(summary) - len(tail)]
    found = _REMEMBER_ASK.fullmatch(summary)
    return (100, False, found.group(1)) if found else None


def _quoted_question(intent, line):
    """(limit, strip, question) when `line` (the whole text of a forget, remember or declined confirmation; one line
    of a list of recent research) is the bridge's fixed wording quoting one research question, else None."""
    if intent in ("forget", "remember"):
        if _CONFIRM_ASK not in line or not line.endswith(" seconds.)"):
            return None
        return _summary_question(line[:line.rindex(_CONFIRM_ASK)])
    if intent == "deny":
        return _summary_question(line[len("Not done: "):]) if line.startswith("Not done: ") else None
    if intent == "history":
        if line.startswith("This conversation: "):
            return 300, True, line[len("This conversation: "):]
        for state in _HISTORY_STATES:
            if line.startswith("- ") and line.endswith(f" ({state})"):
                return 300, False, line[2:len(line) - len(state) - 3]
    if intent == "clarify":
        head, tail = _CLARIFY_QUOTE
        start = line.find(head)
        end = line.rfind(tail)
        if start >= 0 and end >= start + len(head):
            return _CLARIFY_LIMIT, "cap", line[start + len(head):end]
    return None


def transcript_reads(db):
    """What _forget_task_transcript looks through, read in one pass each: [(id, text)] of the replies whose wording
    can quote a research question (_QUOTING_INTENTS), {task id: [segment ids]} of the segments carrying a task id
    (voice_segments has no index on it), and [(id, digest of the question asked or None)] of the replies to a research
    ask that started no task (_ASK_INTENTS, no task id). Read once per forget, and once per replay or voice session
    forget for all of its task forgets (a scan of every reply's detail per task made a replay of 50 task forgets over
    50,000 segments 20 times slower). A segment a later forget removed or rewrote is read again by its id before it
    is used."""
    quoting = db.execute(f"SELECT id, text FROM voice_segments WHERE speaker='neuroscifi' AND json_valid(detail) AND "
                         f"json_extract(detail, '$.intent') IN ({_in(_QUOTING_INTENTS)})", _QUOTING_INTENTS).fetchall()
    by_task = {}
    for seg_id, task_id in db.execute("SELECT id, task_id FROM voice_segments WHERE task_id IS NOT NULL"):
        by_task.setdefault(task_id, []).append(seg_id)
    asks = db.execute(f"SELECT id, json_extract(detail, '$.asks') FROM voice_segments WHERE speaker='neuroscifi' AND "
                      f"task_id IS NULL AND json_valid(detail) AND json_extract(detail, '$.intent') IN "
                      f"({_in(_ASK_INTENTS)})", _ASK_INTENTS).fetchall()
    return quoting, by_task, asks


def _others_held(db, task_id, objective, limit, strip, question, at):
    """Whether a task other than `task_id`, created at or before `at`, has a question that renders as `question`."""
    prefix = question[:-1] if strip == "cap" and question.endswith("…") else question
    return any(_rendered(other, limit, strip) == question for (other,) in db.execute(
        "SELECT objective FROM web_tasks WHERE id<>? AND created_at<=? AND substr(objective, 1, ?)=?",
        (task_id, at, len(prefix), prefix)))


def _quotes_task(db, task_id, objective, created, quoted, at):
    """Whether the quote `quoted` ((limit, strip, question) of a line written at `at`) is of the forgotten task and of
    no task still held: the last task with that question takes the line. A line can quote only a task that existed
    when it was written, so a task created later never keeps it; that makes the outcome the same in the live file and
    in every replayed copy, whatever the order of the forgets and whether they or the tasks came before or after the
    archive."""
    limit, strip, question = quoted
    if created is None or created > at or question != _rendered(objective, limit, strip):
        return False
    return not _others_held(db, task_id, objective, limit, strip, question, at)


def _detail(text):
    """A segment's detail as a dict ({} when it cannot be read as one)."""
    try:
        parsed = json.loads(text or "{}")
    except (ValueError, TypeError):
        return {}
    return parsed if isinstance(parsed, dict) else {}


def _legacy_prompt(db, session_id, before):
    """The confirmation prompt a research reply written before the hub linked them (detail.confirmed_id) carried out:
    the conversation's last prompt before `before` (its seq), when that is one that starts research (a private-data
    question, a command heard only approximately) and has no confirm_id. A session has one pending confirmation, the
    last prompt, so that is the one carried out. Its id, or None."""
    for seg_id, text, detail in db.execute(
            "SELECT id, text, detail FROM voice_segments WHERE session_id=? AND speaker='neuroscifi' AND seq<? AND "
            "task_id IS NULL AND instr(text, ?)>0 ORDER BY seq DESC LIMIT 1", (session_id, before, _CONFIRM_ASK)):
        if "confirm_id" not in _detail(detail) and text.startswith(_LEGACY_PROMPTS):
            return seg_id
    return None


def _task_exchange(db, task_id, held=None):
    """The segments of a forgotten task's own exchange, found by the hub's links (voice/hub.py _deliver), never by
    text: every reply carrying the task's id but a list of recent research (_forget_quotes reads that one); the user's
    line each of them answers (detail.responding_to); and, when one carried out a confirmation (detail.confirmed_id),
    the prompt with that confirm_id and the user's line the prompt answers: the question whose sending had to be
    confirmed (reply -> "confirm" -> prompt -> question). A reply written before the hub linked confirmations finds
    its prompt as _legacy_prompt says, when it answers a spoken "confirm" or, carried out by the Confirm button, no
    line. A user's line another reply still held with a task id answers too stays: it is that research's question as
    well. `held`: the ids of the segments carrying the task's id (transcript_reads), else read here. Returns (segment
    ids, ids of the lists of recent research that carry the task's id)."""
    from ..voice import commands as vcommands     # lazy: the instance does not depend on voice at import time
    doomed, lists, answered, confirms, prompts = set(), set(), set(), set(), set()
    rows = db.execute("SELECT id, session_id, seq, detail FROM voice_segments WHERE task_id=?", (task_id,)).fetchall() \
        if held is None else [row for part in _chunks(sorted(held)) for row in db.execute(
            f"SELECT id, session_id, seq, detail FROM voice_segments WHERE task_id=? AND id IN ({_in(part)})",
            (task_id, *part))]
    for seg_id, session_id, seq, detail in rows:
        parsed = _detail(detail)
        if parsed.get("intent") == "history":
            lists.add(seg_id)
            continue
        doomed.add(seg_id)
        asked = parsed.get("responding_to")
        if isinstance(asked, str):
            answered.add((session_id, asked))
        if isinstance(parsed.get("confirmed_id"), str):
            confirms.add((session_id, parsed["confirmed_id"]))
        elif "confirmed_id" not in parsed and parsed.get("intent") in _VOICE_RESEARCH_INTENTS:
            line = db.execute("SELECT seq, text FROM voice_segments WHERE session_id=? AND utterance=? AND "
                              "speaker='user'", (session_id, asked)).fetchone() if isinstance(asked, str) else None
            if asked is None or (line is not None and vcommands.parse(line[1]).kind == "confirm"):
                prompts.add((session_id, _legacy_prompt(db, session_id, line[0] if line else seq)))
    for session_id, confirm_id in sorted(confirms):
        prompts.update((session_id, i) for (i,) in db.execute(
            "SELECT id FROM voice_segments WHERE session_id=? AND speaker='neuroscifi' AND task_id IS NULL AND "
            "json_valid(detail) AND json_extract(detail, '$.confirm_id')=?", (session_id, confirm_id)))
    for session_id, prompt in sorted(p for p in prompts if p[1] is not None):
        doomed.add(prompt)
        asked = _detail(db.execute("SELECT detail FROM voice_segments WHERE id=?",
                                   (prompt,)).fetchone()[0]).get("responding_to")
        if isinstance(asked, str):
            answered.add((session_id, asked))
    for session_id, utterance in sorted(answered):
        for (line,) in db.execute("SELECT id FROM voice_segments WHERE session_id=? AND utterance=? AND "
                                  "speaker='user'", (session_id, utterance)).fetchall():
            if not any(other not in doomed for (other,) in db.execute(
                    "SELECT id FROM voice_segments WHERE session_id=? AND speaker='neuroscifi' AND task_id IS NOT "
                    "NULL AND task_id<>? AND json_valid(detail) AND json_extract(detail, '$.responding_to')=?",
                    (session_id, task_id, utterance))):
                doomed.add(line)
    return doomed, lists


def _forget_quotes(db, task_id, objective, quoting, lists=()):
    """The replies that quote the forgotten task's question in the bridge's fixed wording (_quoted_question), each
    line only while _quotes_task says it is this task's and no held task's: a forget, remember or declined
    confirmation, or a clarification of a follow-up (which also records the task it quotes: detail.quotes), goes
    whole; a list of recent research loses the lines quoting it (and the spoken sentence of each, also from the rest
    of it said after "go on": _rewrite_rests), and goes whole when no research is left in it; a kept list that carried
    the task's id (`lists`) no longer does, nor a kept clarification its link. `quoting`: transcript_reads' replies.
    Returns (segment ids to delete, segments rewritten)."""
    created = db.execute("SELECT created_at FROM web_tasks WHERE id=?", (task_id,)).fetchone()
    created = created[0] if created else None
    needle = _rendered(objective, _CLARIFY_LIMIT - 1).strip()       # what every rendering of it starts with
    linked = {seg_id for (seg_id,) in db.execute("SELECT id FROM voice_segments WHERE speaker='neuroscifi' AND "
                                                 "json_valid(detail) AND json_extract(detail, '$.quotes')=?",
                                                 (task_id,))}
    candidates = {seg_id for seg_id, cached in quoting if needle and needle in cached} | set(lists) | linked
    doomed, rewritten = set(), 0
    for seg_id in sorted(candidates):
        row = db.execute("SELECT text, detail, task_id, created_at FROM voice_segments WHERE id=?",
                         (seg_id,)).fetchone()
        if row is None:
            continue
        text, detail, holder, at = row
        parsed = _detail(detail)
        intent = parsed.get("intent")
        if intent != "history":
            quoted = _quoted_question(intent, text)
            if (quoted is not None and _quotes_task(db, task_id, objective, created, quoted, at)) or \
                    (quoted is None and parsed.get("quotes") == task_id):
                doomed.add(seg_id)
            elif parsed.get("quotes") == task_id:     # kept: an earlier task held has the question it quotes
                del parsed["quotes"]
                db.execute("UPDATE voice_segments SET detail=? WHERE id=?", (json.dumps(parsed, sort_keys=True),
                                                                             seg_id))
                rewritten += 1
            continue
        lines = text.split("\n")
        listed = [i for i, line in enumerate(lines) if line.startswith("- ")]
        gone = {i for i, line in enumerate(lines) if (quoted := _quoted_question(intent, line)) is not None and
                _quotes_task(db, task_id, objective, created, quoted, at)}
        if not gone and holder != task_id:
            continue
        kept = [line for i, line in enumerate(lines) if i not in gone]
        if not any(_quoted_question(intent, line) for line in kept):
            doomed.add(seg_id)
            continue
        if not any(line.startswith("- ") for line in kept):
            kept = [line for line in kept if line != _HISTORY_HEAD]
        spoken = [s for s in parsed.get("speech") or [] if isinstance(s, str)]
        if any(lines[i].startswith("This conversation: ") for i in gone):
            spoken = [s for s in spoken if not s.startswith(_SAID_LAST)]
        if listed and listed[0] in gone:
            spoken = [s for s in spoken if not s.startswith(_SAID_RECENT)]
        dropped = [s for s in parsed.get("speech") or [] if isinstance(s, str) and s not in spoken]
        if dropped:         # before the list changes: a rest written before `resumes` is found by the list's speech
            rewritten += _rewrite_rests(db, seg_id, dropped, doomed)
        parsed["speech"] = spoken
        db.execute("UPDATE voice_segments SET text=?, detail=?, task_id=? WHERE id=?",
                   ("\n".join(kept), json.dumps(parsed, sort_keys=True), None if holder == task_id else holder,
                    seg_id))
        rewritten += 1
    return doomed, rewritten


def _legacy_rest(db, session_id, seq, parsed):
    """The rest of an interrupted reply said after "go on" by a hub that did not yet link it (detail.resumes): the
    first reply after it that is a rest no line asked for and no link names, whose text is exactly the reply's
    sentences from where it was cut (the hub's own rendering: voice.hub.sentences, detail.spoken_until), unless
    another reply was cut short before it (then "go on" continued that one). Its id, or None."""
    from ..voice.hub import sentences     # lazy: the instance does not depend on voice at import time
    cut, speech = parsed.get("spoken_until"), parsed.get("speech")
    if isinstance(cut, bool) or not isinstance(cut, int) or not isinstance(speech, list):
        return None
    text = " ".join(sentences([s for s in speech if isinstance(s, str)])[cut:])
    if not text:
        return None
    for seg_id, status, said, detail in db.execute(
            "SELECT id, status, text, detail FROM voice_segments WHERE session_id=? AND seq>? AND "
            "speaker='neuroscifi' ORDER BY seq", (session_id, seq)):
        rest = _detail(detail)
        if rest.get("intent") == "resume_speaking" and "resumes" not in rest and rest.get("responding_to") is None \
                and said == text:
            return seg_id
        if status == "interrupted":
            return None
    return None


def _rests(db, seg_id):
    """[(id, linked)] of the replies that say the rest of reply `seg_id` after "go on": linked by detail.resumes,
    or (written before the hub linked them) found by _legacy_rest."""
    row = db.execute("SELECT session_id, utterance, seq, status, detail FROM voice_segments WHERE id=?",
                     (seg_id,)).fetchone()
    if row is None:
        return []
    session_id, utterance, seq, status, detail = row
    found = [(i, True) for (i,) in db.execute("SELECT id FROM voice_segments WHERE session_id=? AND json_valid(detail) "
                                              "AND json_extract(detail, '$.resumes')=?", (session_id, utterance))]
    if status == "interrupted":
        legacy = _legacy_rest(db, session_id, seq, _detail(detail))
        if legacy is not None and legacy not in {i for i, _ in found}:
            found.append((legacy, False))
    return found


def _rewrite_rests(db, seg_id, dropped, doomed):
    """A reply loses spoken sentences (`dropped`, its speech items: a list's sentence quoting a forgotten question,
    a knowledge item's example): the rest of it said after "go on" loses the same sentences (as the hub split them),
    and goes when nothing is left (added to `doomed`); a rest found without a link gets one (detail.resumes), so a
    later forget finds it by the link. The same for the rest of a rest. Caller owns the txn. Returns the rests
    rewritten."""
    from ..voice.hub import sentences
    gone = set(sentences(dropped))
    utterance = db.execute("SELECT utterance FROM voice_segments WHERE id=?", (seg_id,)).fetchone()[0]
    rewritten = 0
    for rest_id, linked in _rests(db, seg_id):
        if rest_id in doomed:
            continue
        rewritten += _rewrite_rests(db, rest_id, dropped, doomed)    # first: its own rest is found by its speech
        parsed = _detail(db.execute("SELECT detail FROM voice_segments WHERE id=?", (rest_id,)).fetchone()[0])
        speech = [s for s in parsed.get("speech") or [] if isinstance(s, str)]
        kept = [s for s in speech if s not in gone]
        if not kept:
            doomed.add(rest_id)
            continue
        if kept == speech and linked:
            continue
        parsed.update(speech=kept, resumes=utterance)
        db.execute("UPDATE voice_segments SET text=?, detail=? WHERE id=?",
                   (" ".join(kept), json.dumps(parsed, sort_keys=True), rest_id))
        rewritten += kept != speech
    return rewritten


def _carried_out(db, session_id, seg_id, seq, text, confirm_id):
    """Whether a reply with a task id carried out the prompt `seg_id`: by its link (detail.confirmed_id), or, for a
    prompt the hub wrote before it linked them, as _task_exchange finds such a prompt (_legacy_prompt)."""
    from ..voice import commands as vcommands
    if isinstance(confirm_id, str):
        return db.execute("SELECT 1 FROM voice_segments WHERE session_id=? AND task_id IS NOT NULL AND "
                          "json_valid(detail) AND json_extract(detail, '$.confirmed_id')=?",
                          (session_id, confirm_id)).fetchone() is not None
    if _CONFIRM_ASK not in text:
        return False            # a refusal: nothing to carry out
    for reply_seq, detail in db.execute("SELECT seq, detail FROM voice_segments WHERE session_id=? AND seq>? AND "
                                        "task_id IS NOT NULL", (session_id, seq)).fetchall():
        parsed = _detail(detail)
        if "confirmed_id" in parsed or parsed.get("intent") not in _VOICE_RESEARCH_INTENTS:
            continue
        asked = parsed.get("responding_to")
        line = db.execute("SELECT seq, text FROM voice_segments WHERE session_id=? AND utterance=? AND "
                          "speaker='user'", (session_id, asked)).fetchone() if isinstance(asked, str) else None
        if (asked is None or (line is not None and vcommands.parse(line[1]).kind == "confirm")) and \
                _legacy_prompt(db, session_id, line[0] if line else reply_seq) == seg_id:
            return True
    return False


def _earlier_asks(db, task_id, objective, asks, doomed):
    """The asks of the forgotten task's question that started no task (review 5 M1): the reply to such an ask (the
    confirmation its private data needed, a refusal, a limit) records the question as a salted digest
    (detail.asks); one written before that is known by the line it answers, read as the bridge reads a research
    question (voice.commands.parse), equal to the task's question exactly. Each goes with the line it answers, and
    a declined confirmation with its "Not done" and the "no" that declined it (detail.confirmed_id), while no task
    held that was created at or before the ask has the same question (the shared-question rule of _quotes_task:
    the last such task takes them) and no task was started from it (that task's exchange: _carried_out). A user's
    line a held task's reply also answers stays. `asks`: transcript_reads' replies. Returns segment ids."""
    from ..voice import commands as vcommands
    question = " ".join(objective.split())
    if not question:
        return set()
    digest = web_digest(store.birth(db)["instance_id"], "question", question)
    found, lines = set(), set()
    for seg_id, recorded in asks:
        if seg_id in doomed or (recorded is not None and recorded != digest):
            continue
        row = db.execute("SELECT session_id, seq, text, detail, created_at FROM voice_segments WHERE id=? AND "
                         "task_id IS NULL", (seg_id,)).fetchone()
        if row is None:
            continue
        session_id, seq, text, detail, at = row
        parsed = _detail(detail)
        line = parsed.get("responding_to")
        if recorded is None:
            said = db.execute("SELECT text FROM voice_segments WHERE session_id=? AND utterance=? AND speaker='user'",
                              (session_id, line)).fetchone() if isinstance(line, str) else None
            intent = vcommands.parse(said[0]) if said else None
            if intent is None or intent.kind != "research" or " ".join(str(intent.arg or "").split()) != question:
                continue
        if db.execute("SELECT 1 FROM web_tasks WHERE id<>? AND created_at<=? AND objective=?",
                      (task_id, at, objective)).fetchone() is not None:
            continue
        if _carried_out(db, session_id, seg_id, seq, text, parsed.get("confirm_id")):
            continue
        found.add(seg_id)
        if isinstance(line, str):
            lines.add((session_id, line))
        if isinstance(parsed.get("confirm_id"), str):
            for answer, answered in db.execute(
                    "SELECT id, json_extract(detail, '$.responding_to') FROM voice_segments WHERE session_id=? AND "
                    "task_id IS NULL AND json_valid(detail) AND json_extract(detail, '$.confirmed_id')=?",
                    (session_id, parsed["confirm_id"])).fetchall():
                found.add(answer)
                if isinstance(answered, str):
                    lines.add((session_id, answered))
    for session_id, utterance in sorted(lines):
        for (said,) in db.execute("SELECT id FROM voice_segments WHERE session_id=? AND utterance=? AND "
                                  "speaker='user'", (session_id, utterance)).fetchall():
            if db.execute("SELECT 1 FROM voice_segments WHERE session_id=? AND speaker='neuroscifi' AND task_id IS NOT "
                          "NULL AND task_id<>? AND json_valid(detail) AND json_extract(detail, '$.responding_to')=?",
                          (session_id, task_id, utterance)).fetchone() is None:
                found.add(said)
    return found


def _delete_segments(db, doomed):
    """Delete transcript segments with their retained audio, and with them the rest of each said after "go on"
    (_rests, transitively); a kept reply that answered a removed line, or carried out or declined a removed prompt,
    loses that link, so no segment names one that does not exist. Caller owns the txn. Returns the number deleted."""
    doomed = set(doomed)
    frontier = sorted(doomed)
    while frontier:
        frontier = sorted({rest for seg_id in frontier for rest, _ in _rests(db, seg_id)} - doomed)
        doomed |= set(frontier)
    gone, prompts = [], set()
    for part in _chunks(sorted(doomed)):
        for session_id, utterance, detail in db.execute(
                f"SELECT session_id, utterance, detail FROM voice_segments WHERE id IN ({_in(part)})", part):
            gone.append((session_id, utterance))
            confirm_id = _detail(detail).get("confirm_id")
            if isinstance(confirm_id, str):
                prompts.add((session_id, confirm_id))
        db.execute(f"DELETE FROM voice_audio WHERE segment_id IN ({_in(part)})", part)
        db.execute(f"DELETE FROM voice_segments WHERE id IN ({_in(part)})", part)
    for links, session_id, value in [("responding_to", *g) for g in gone] + [("confirmed_id", *p) for p in prompts]:
        for seg_id, detail in db.execute(f"SELECT id, detail FROM voice_segments WHERE session_id=? AND "
                                         f"json_valid(detail) AND json_extract(detail, '$.{links}')=?",
                                         (session_id, value)).fetchall():
            kept = {k: v for k, v in json.loads(detail).items() if k != links}
            db.execute("UPDATE voice_segments SET detail=? WHERE id=?", (json.dumps(kept, sort_keys=True), seg_id))
    return len(doomed)


def _forget_task_transcript(db, task_id, transcript=None):
    """What the voice transcript holds about a forgotten research task (owner decision 2026-11-30: "Yes, remove
    them"), deleted with its retained audio. Caller owns the txn; the task row is still there to read its question
    from. Runs in every forget of a task (research, a knowledge item's refreshes, a voice session's research) and in
    every checkpoint replay (_forget_research_core). Removed: the task's own exchange, found by the hub's links
    (_task_exchange: its replies, the rest of one said after "go on", the lines they answer, a confirmation it needed
    with the question asked); each reply that quotes its question in the bridge's fixed wording, or that line of a
    list (_forget_quotes), while no held task that existed when it was written has the same question; and the asks of
    its question that started no task (_earlier_asks), under the same rule. The rest of the conversation stays; a kept
    reply that answered a removed line, or carried out a removed prompt, loses that link (_delete_segments).
    `transcript`: transcript_reads, when the caller forgets many tasks. Returns the segments removed or rewritten."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_segments'").fetchone() is None:
        return 0
    row = db.execute("SELECT objective FROM web_tasks WHERE id=?", (task_id,)).fetchone()
    objective = str(row[0] or "") if row else ""
    quoting, by_task, asks = transcript_reads(db) if transcript is None else transcript
    doomed, lists = _task_exchange(db, task_id, by_task.get(task_id, ()))
    quoted, rewritten = _forget_quotes(db, task_id, objective, quoting, lists)
    doomed |= quoted
    doomed |= _earlier_asks(db, task_id, objective, asks, doomed)
    doomed |= _what_changed_on(db, tasks={task_id})
    return (_delete_segments(db, doomed) if doomed else 0) + rewritten


def _what_changed_on(db, *, tasks=(), knowledge=()):
    """The ids of the voice replies to "What changed?" that quote one of `tasks` (a source or claim it read) or of
    `knowledge` (v1 F3): each records what it rests on besides its own task (detail.changed, from whatchanged's
    `rests_on`), and goes whole with any of them. Reads only."""
    tasks, knowledge = set(tasks), set(knowledge)
    out = set()
    for seg_id, detail in db.execute("SELECT id, detail FROM voice_segments WHERE speaker='neuroscifi' AND "
                                     "instr(detail, '\"changed\"')>0 AND json_valid(detail) AND "
                                     "json_type(detail, '$.changed')='object'"):
        changed = _detail(detail).get("changed") or {}
        if tasks & set(t for t in changed.get("tasks") or () if isinstance(t, str)) or \
                knowledge & set(k for k in changed.get("knowledge") or () if isinstance(k, int)):
            out.add(seg_id)
    return out


REPAIR_KEY = "transcript_repair"    # meta: {"done": 1} while no transcript repair is owed (review 7 M2)
_REPAIR_DONE = {"done": 1}


def owe_repair(db):
    """Record, in the forget's own transaction, that the transcripts owe a repair (repair_if_owed): durable, so a
    process that stops between the forget and the repair still leaves it owed. Caller owns the txn."""
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (REPAIR_KEY, '{"owed": true}'))


def repair_owed(db) -> bool:
    """Whether a transcript repair is owed: after any forget until a repair completed, and once for an individual
    written by a build before the record existed (its first sweep repairs it; no record means owed)."""
    row = db.execute("SELECT value FROM meta WHERE key=?", (REPAIR_KEY,)).fetchone()
    try:
        value = json.loads(row[0]) if row else None
        # True and 1.0 equal 1 in Python: a mark that is not exactly {"done": 1} is damaged, so owed (review 8)
        return value != _REPAIR_DONE or type(value["done"]) is not int
    except (TypeError, ValueError, RecursionError):
        return True


def repair_if_owed(db):
    """repair_transcripts when one is owed, then record it done; nothing else (one read of one meta row) when none
    is: the regular sweep before every `nsf` command and console request, and the voice hub's sweep, pay nothing
    measurable in an individual where nothing was forgotten since the last repair (review 7 M2). Caller owns the
    txn. Returns the segments removed or rewritten."""
    if not repair_owed(db):
        return 0
    count = repair_transcripts(db)
    db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
               (REPAIR_KEY, json.dumps(_REPAIR_DONE)))
    return count


def links_held(db, session_id, task_id, detail) -> bool:
    """Whether everything a segment about to be written links to still exists: its task, the task it quotes, the
    reply whose rest it says, the knowledge it lists (a handful of lookups by key: voice.transcripts.upsert)."""
    detail = detail or {}
    tasks = [t for t in (task_id, detail.get("quotes")) if isinstance(t, str)]
    if any(db.execute("SELECT 1 FROM web_tasks WHERE id=?", (t,)).fetchone() is None for t in tasks):
        return False
    resumed = detail.get("resumes")
    if isinstance(resumed, str) and db.execute("SELECT 1 FROM voice_segments WHERE session_id=? AND utterance=?",
                                               (session_id, resumed)).fetchone() is None:
        return False
    listed = [k for k in detail.get("knowledge") or [] if isinstance(k, int) and not isinstance(k, bool)]
    return all(db.execute("SELECT 1 FROM web_knowledge WHERE id=?", (k,)).fetchone() for k in listed) and \
        _changed_held(db, detail.get("changed"))


def repair_transcripts(db, session_id=None):
    """Review 6 M-3: what the transcripts still hold of research or knowledge the individual no longer holds, taken as
    the forget would have taken it. A reply can be written in the moment between a forget's commit and the write (the
    follower's answer, read before the forget), by a build before voice.transcripts.upsert refused such a write, or
    into an archive made then. A segment carrying the id of a task no longer held goes with that task's exchange
    (_task_exchange; a list of recent research carrying it goes whole: its lines cannot be read back without the
    question); a clarification quoting such a task goes; the rest of a reply that is gone goes with it; a list of what
    was learned loses the lines of knowledge no longer held. Owed after every web forget (_web_finish: owe_repair) and
    run by the next regular or voice hub sweep (repair_if_owed), by a linked write whose links are gone (upsert) and by
    every restore or rewrite (checkpoints._replay). Review 7 M2: the leftovers are found by one set-based query per
    kind of link, never one lookup per segment. `session_id`: one conversation only. Caller owns the txn. Returns the
    segments removed or rewritten."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_segments'").fetchone() is None:
        return 0
    where, params = ("g.session_id=? AND ", (session_id,)) if session_id else ("", ())
    tasks = [t for (t,) in db.execute(
        f"SELECT DISTINCT g.task_id FROM voice_segments g WHERE {where}g.task_id IS NOT NULL AND NOT EXISTS "
        "(SELECT 1 FROM web_tasks t WHERE t.id=g.task_id)", params)]
    doomed = {i for (i,) in db.execute(
        f"SELECT g.id FROM voice_segments g WHERE {where}instr(g.detail, '\"quotes\"')>0 AND json_valid(g.detail) "
        "AND json_type(g.detail, '$.quotes')='text' AND NOT EXISTS (SELECT 1 FROM web_tasks t WHERE "
        "t.id=json_extract(g.detail, '$.quotes'))", params)}
    doomed |= {i for (i,) in db.execute(
        f"SELECT g.id FROM voice_segments g WHERE {where}instr(g.detail, '\"resumes\"')>0 AND json_valid(g.detail) "
        "AND json_type(g.detail, '$.resumes')='text' AND NOT EXISTS (SELECT 1 FROM voice_segments u WHERE "
        "u.session_id=g.session_id AND u.utterance=json_extract(g.detail, '$.resumes'))", params)}
    knowledge = {k for (k,) in db.execute(
        f"SELECT DISTINCT j.value FROM (SELECT g.detail FROM voice_segments g WHERE {where}"
        "instr(g.detail, '\"knowledge\"')>0 AND json_valid(g.detail) AND json_extract(g.detail, '$.intent')="
        "'learned_since' AND json_type(g.detail, '$.knowledge')='array') s, json_each(s.detail, '$.knowledge') j "
        "WHERE j.type='integer' AND NOT EXISTS (SELECT 1 FROM web_knowledge w WHERE w.id=j.value)", params)}
    for task_id in sorted(tasks):
        exchange, lists = _task_exchange(db, task_id)
        doomed |= exchange | lists
    for seg_id, detail in db.execute(           # a "What changed?" reply quoting a task or item no longer held (v1 F3)
            f"SELECT g.id, g.detail FROM voice_segments g WHERE {where}instr(g.detail, '\"changed\"')>0 AND "
            "json_valid(g.detail) AND json_type(g.detail, '$.changed')='object'", params).fetchall():
        if not _changed_held(db, _detail(detail).get("changed")):
            doomed.add(seg_id)
    count = _delete_segments(db, doomed) if doomed else 0
    return count + (_forget_learned(db, knowledge) if knowledge else 0)


def _changed_held(db, changed) -> bool:
    """Whether every task and knowledge item a "What changed?" reply quotes (detail.changed) is still held."""
    changed = changed if isinstance(changed, dict) else {}
    return all(db.execute("SELECT 1 FROM web_tasks WHERE id=?", (t,)).fetchone()
               for t in changed.get("tasks") or () if isinstance(t, str)) and \
        all(db.execute("SELECT 1 FROM web_knowledge WHERE id=?", (k,)).fetchone()
            for k in changed.get("knowledge") or () if isinstance(k, int) and not isinstance(k, bool))


def _forget_learned(db, ids):
    """The replies to "what have you learned since ..." that list forgotten knowledge items (review 5 H1): each loses
    the lines of those items and, when the first is among them, its spoken example (also from the rest of it said
    after "go on"), and goes whole when no item is left. A reply records the ids it lists (detail.knowledge, in line
    order); one written before that loses a line that is exactly the bridge's rendering of a forgotten item
    ("- [<state>] <statement>") unless a knowledge item held that was created at or before the reply renders the same,
    and its example (always the first item's) with the first line. Runs in every forget of knowledge (_drop_knowledge: a
    research forget's cascade, a knowledge or source forget) and in every replay; the rows are still there to read.
    Caller owns the txn. Returns the segments removed or rewritten."""
    if not ids or db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_segments'").fetchone() \
            is None:
        return 0
    ids = set(ids)
    statements = {}
    for part in _chunks(sorted(ids)):
        statements.update(db.execute(f"SELECT id, statement FROM web_knowledge WHERE id IN ({_in(part)})", part))
    doomed, rewritten = set(), 0
    for seg_id, text, detail, at in db.execute(
            "SELECT id, text, detail, created_at FROM voice_segments WHERE speaker='neuroscifi' AND json_valid(detail) "
            "AND json_extract(detail, '$.intent')='learned_since'").fetchall():
        parsed = _detail(detail)
        head, *items = text.split("\n")
        listed = parsed.get("knowledge")
        speech = [s for s in parsed.get("speech") or [] if isinstance(s, str)]
        if isinstance(listed, list) and len(listed) == len(items):
            gone = {i for i, kid in enumerate(listed) if kid in ids}
        elif "knowledge" in parsed:
            continue
        else:
            def held(rendered):
                return any(f"- [{state}] {other[:300]}" == rendered for (other,) in db.execute(
                    f"SELECT statement FROM web_knowledge WHERE created_at<=? AND id NOT IN ({_in(ids)})",
                    (at, *sorted(ids))) for state in _LEARNED_STATES)
            renders = {f"- [{state}] {s[:300]}" for s in statements.values() for state in _LEARNED_STATES}
            gone = {i for i, line in enumerate(items) if line in renders and not held(line)}
        if not gone:
            continue
        kept = [line for i, line in enumerate(items) if i not in gone]
        if not kept:
            doomed.add(seg_id)
            continue
        # the example is the first item listed (a new one): it goes with that item
        dropped = [s for s in speech if 0 in gone and s.startswith(_LEARNED_EXAMPLE)]
        if dropped:
            rewritten += _rewrite_rests(db, seg_id, dropped, doomed)
        parsed["speech"] = [s for s in speech if s not in dropped]
        if isinstance(listed, list):
            parsed["knowledge"] = [kid for i, kid in enumerate(listed) if i not in gone]
        db.execute("UPDATE voice_segments SET text=?, detail=? WHERE id=?",
                   ("\n".join([head, *kept]), json.dumps(parsed, sort_keys=True), seg_id))
        rewritten += 1
    return (_delete_segments(db, doomed) if doomed else 0) + rewritten


def _scrub_voice_context(db, task_id):
    """Every voice session's context that names the task (the last research asked, the one whose answer a session
    awaits: voice/hub.py) or quotes its question loses those keys, so a forgotten question is not carried into the
    next session (review1 S3). Runs inside the forget's transaction and in every checkpoint replay
    (_forget_research_core); the task row is still there to read its question from."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_sessions'").fetchone() is None:
        return
    row = db.execute("SELECT objective FROM web_tasks WHERE id=?", (task_id,)).fetchone()
    objective = row[0] if row else None
    rows = db.execute("SELECT id, context FROM voice_sessions WHERE json_valid(context) AND "
                      "(json_extract(context,'$.last_task_id')=? OR json_extract(context,'$.follow_task_id')=? OR "
                      "json_extract(context,'$.last_objective')=?)", (task_id, task_id, objective)).fetchall()
    for sid, text in rows:
        context = json.loads(text)
        doomed = {k for key, keys in _VOICE_TASK_KEYS.items() if context.get(key) == task_id for k in keys}
        if objective is not None and context.get("last_objective") == objective:
            doomed |= set(_VOICE_TASK_KEYS["last_task_id"])
        context = {k: v for k, v in context.items() if k not in doomed}
        db.execute("UPDATE voice_sessions SET context=? WHERE id=?", (json.dumps(context, sort_keys=True), sid))


def _forget_task_questions(db, task_id, now):
    """The task's own questions: its proposal, contested subjects, review aggregate, monitor findings and autonomy
    finding (its text quotes the objective). Their scope named the task, so it becomes 'web:forgotten' (R6 D11;
    deletion_log alone names a forgotten task)."""
    scopes = [f"web:research:{task_id}", f"web:review:{task_id}", f"web:autonomy:{task_id}",
              f"web:action:{task_id}"]                                  # an action task's question (NERVOUS E2)
    scopes += [s for (s,) in db.execute("SELECT DISTINCT scope FROM pending WHERE scope LIKE 'web:finding:%' "
                                        "AND substr(scope, -?) = ?", (len(task_id) + 1, ":" + task_id))]
    closed = _forget_pending(db, scopes, [f"web:contested:{task_id}:"], now)
    for part in _chunks(closed):
        db.execute(f"UPDATE pending SET scope='web:forgotten' WHERE id IN ({_in(part)})", part)
    return closed


def forget_research(db, task_id, now):
    """Forget a research task: its row, events, sources, claims, links, mentions, feedback, questions and the
    knowledge that rested only on it. The objective is kept nowhere (deletion_log names the task id only). Its
    autonomy_ledger row keeps the day's usage numbers under a random id (_unlink_ledger).
    effects["cache"] = {"urls", "sha256"}: the task's public-cache keys no other task references (returned, and
    recorded as digests until done: schedule_cleanup), dropped from the public cache after the commit (clear_sidecars,
    as the task's id from the model-call ledger; the search daemon's log is emptied). A task forgotten while it runs
    stops at its next fenced write and then drops what it wrote meanwhile (forgotten_run_cleanup)."""
    if not isinstance(task_id, str) or not task_id:
        raise ValidationError("task id must be a non-empty string")
    marks = prepare_sourced_marks(db, _ids(db, "SELECT DISTINCT id FROM web_claims WHERE task_id=?", (task_id,)))
    with store.write(db):
        running = _running(db, [task_id])
        out = _forget_research_core(db, task_id, now, marks)
        if out is None:
            return {"status": "absent", "effects": {}}
        effects, cache = out
        _web_finish(db, "research", task_id, effects, now)
        schedule_cleanup(db, now, cache, tasks=True, running=running, log=True)
    effects["cache"] = cache
    sidecars = clear_sidecars(db, cache, now=now)
    return _result(db, effects, cleanup=False) | sidecars


def _knowledge_chain(db, knowledge_id):
    chain, frontier = set(), [knowledge_id]
    while frontier:
        kid = frontier.pop()
        if kid in chain:
            continue
        row = db.execute("SELECT superseded_by FROM web_knowledge WHERE id=?", (kid,)).fetchone()
        if row is None:
            continue
        chain.add(kid)
        if row[0] is not None:
            frontier.append(row[0])
        frontier += _ids(db, "SELECT id FROM web_knowledge WHERE superseded_by=?", (kid,))
    return sorted(chain)


_OPEN_TASK = ("queued", "discovering", "reading", "evaluating", "synthesizing", "acting")   # acting: NERVOUS E2


def _refresh_tasks(db, chain):
    """Unfinished refresh tasks of the knowledge rows in `chain`: origin 'refresh-owner:<id>' (the owner's) or
    'refresh:<id>' (a due prediction), and the owner refreshes recorded before those origins existed (origin cli or
    console, fact_verification of the item's statement, parent = the item's task). Their objective is the
    forgotten statement."""
    items = []
    for part in _chunks(sorted(chain)):
        items += db.execute(f"SELECT id, statement, task_id FROM web_knowledge WHERE id IN ({_in(part)})",
                            part).fetchall()
    origins = {f"{prefix}{kid}" for kid, _, _ in items for prefix in ("refresh:", "refresh-owner:")}
    legacy = {(statement, parent) for _, statement, parent in items}
    found = []
    for task_id, origin, mode, objective, parent in db.execute(
            f"SELECT id, origin, mode, objective, parent_id FROM web_tasks WHERE status IN ({_in(_OPEN_TASK)}) "
            "ORDER BY rowid", _OPEN_TASK).fetchall():
        if origin in origins or (origin in ("cli", "console") and mode == "fact_verification"
                                 and (objective, parent) in legacy):
            found.append(task_id)
    return found


def _forget_knowledge_core(db, knowledge_id, now, marks=None):
    """Caller owns the txn. Returns effects or None when absent. Unfinished refresh tasks of the chain (their
    objective is the forgotten statement) are forgotten with it (a worker running one stops at its next fenced
    write); effects["refresh_tasks_forgotten"] lists them and effects["cache"] their unshared public-cache keys."""
    chain = _knowledge_chain(db, knowledge_id)
    if not chain:
        return None
    refreshes, cache, lines = [], {"urls": [], "sha256": []}, 0
    since = _knowledge_times(db, chain)
    for task_id in _refresh_tasks(db, chain):
        out = _forget_research_core(db, task_id, now, marks)
        if out is not None:
            refreshes.append(task_id)
            cache = {k: sorted(set(cache[k]) | set(out[1].get(k) or [])) for k in cache}
            lines += out[0]["transcript_lines_removed"]
            since = _earliest(since, out[0][METRICS_FROM])
    chain = [kid for kid in chain if db.execute("SELECT 1 FROM web_knowledge WHERE id=?", (kid,)).fetchone()]
    _forget_emitted_knowledge(db, chain)
    effects = _drop_knowledge(db, chain, now)
    db.execute("DELETE FROM web_entities WHERE id NOT IN (SELECT entity_id FROM web_mentions)")
    effects["refresh_tasks_forgotten"] = refreshes
    if refreshes:
        effects["cache"] = cache
    if refreshes or effects.get("transcript_lines_removed"):
        effects["transcript_lines_removed"] = lines + effects.get("transcript_lines_removed", 0)
    effects[METRICS_FROM] = since
    return effects


def _knowledge_times(db, ids):
    """The earliest creation time of these knowledge versions (None when none is held)."""
    found = []
    for part in _chunks(sorted(ids)):
        found += [t for (t,) in db.execute(f"SELECT min(created_at) FROM web_knowledge WHERE id IN ({_in(part)})",
                                           part)]
    return _earliest(*found)


def forget_knowledge(db, knowledge_id, now):
    """Forget a knowledge item and every version in its supersession chain (claims stay with their tasks), and the
    queued or running refresh tasks of that chain (C-08: the statement is their objective)."""
    if isinstance(knowledge_id, bool) or not isinstance(knowledge_id, int):
        raise ValidationError("knowledge id must be an integer")
    marks = prepare_sourced_marks(db, [c for task_id in _refresh_tasks(db, _knowledge_chain(db, knowledge_id))
                                       for c in _ids(db, "SELECT DISTINCT id FROM web_claims WHERE task_id=?",
                                                     (task_id,))])
    with store.write(db):
        running = _running(db, _refresh_tasks(db, _knowledge_chain(db, knowledge_id)))
        found = []                          # V1 K6: the tasks whose report the item was found in
        for part in _chunks(_knowledge_chain(db, knowledge_id)):
            found += _ids(db, f"SELECT DISTINCT task_id FROM web_knowledge WHERE id IN ({_in(part)}) AND task_id IS "
                              "NOT NULL", part)
        effects = _forget_knowledge_core(db, knowledge_id, now, marks)
        if effects is None:
            return {"status": "absent", "effects": {}}
        remains = _remains(db, found + effects.get("reports_marked", []))
        cache = effects.pop("cache", None)
        _web_finish(db, "knowledge", str(knowledge_id), effects, now)
        tasks = bool(effects["refresh_tasks_forgotten"])
        schedule_cleanup(db, now, cache, tasks=tasks, running=running, log=tasks)
    if cache is not None:
        effects["cache"] = cache
    sidecars = clear_sidecars(db, cache, now=now)
    return _result(db, effects, cleanup=False) | sidecars | remains


def _source_target(url_or_domain):
    """(canonical url or None, domain or None, the target as given)."""
    if not isinstance(url_or_domain, str) or not url_or_domain.strip():
        raise ValidationError("source must be a URL or a domain")
    target = url_or_domain.strip()
    if "://" not in target:
        return None, target.lower().strip("."), target
    try:
        from ..webcortex.extract import canonical_url  # lazy: the canonical form the orchestrator stores
        canonical = canonical_url(target)
    except ImportError:
        canonical = target
    except Exception:   # an unparsable URL is matched as given
        canonical = target
    return canonical, None, target


def _mentions(text, needles):
    return isinstance(text, str) and any(n in text for n in needles)


def _prune_json(value, needles, *, root=False):
    """Drop every record (a dict with a string value naming a needle, or such a string in a list) and every map
    entry keyed by a needle. At the root, a string naming a needle is replaced instead."""
    if isinstance(value, dict):
        if not root and any(_mentions(v, needles) for v in value.values()):
            return _GONE
        out = {}
        for key, item in value.items():
            if _mentions(key, needles):
                continue
            if root and _mentions(item, needles):
                out[key] = _WEB_SCRUBBED
                continue
            pruned = _prune_json(item, needles)
            if pruned is not _GONE:
                out[key] = pruned
        return out
    if isinstance(value, list):
        return [p for p in (_prune_json(v, needles) for v in value) if p is not _GONE]
    if _mentions(value, needles):
        return _WEB_SCRUBBED if root else _GONE
    return value


_GONE = object()


_MENTIONING = (("web_tasks", "rowid", ("result", "checkpoint")), ("web_monitors", "id", ("baseline",)),
               ("voice_segments", "id", ("detail",)))


def _scrub_web_mentions(db, needles):
    """Remove a forgotten source's URL/domain from episodic events (deleted), task reports and checkpoints, monitor
    baselines and the details of voice replies (their `sources`: records naming it dropped). Caller owns the txn.
    Returns rows changed."""
    forms = sorted({form for n in needles if n for form in (n, json.dumps(n)[1:-1])})
    if not forms:
        return 0
    changed = 0
    match = lambda column: " OR ".join(f"instr({column},?)>0" for _ in forms)  # noqa: E731
    changed += db.execute(f"DELETE FROM web_events WHERE {match('detail')}", forms).rowcount
    for table, key, columns in _MENTIONING:
        where = " OR ".join(f"({match(c)})" for c in columns)
        for row in db.execute(f"SELECT {key},{','.join(columns)} FROM {table} WHERE {where}",
                              forms * len(columns)).fetchall():
            new = []
            for text in row[1:]:
                try:
                    parsed = json.loads(text) if text is not None else None
                except ValueError:
                    parsed = None
                new.append(text if parsed is None else _dump(_prune_json(parsed, forms, root=True)))
            db.execute(f"UPDATE {table} SET {','.join(c + '=?' for c in columns)} WHERE {key}=?", (*new, row[0]))
            changed += 1
    return changed


def _source_selection(db, target):
    """What forgetting one source URL or every source of a domain reaches (read only)."""
    canonical, domain, given = _source_target(target)
    if domain is None:
        rows = db.execute("SELECT id,url,final_url,canonical_url,content_sha256 FROM web_sources WHERE "
                          "canonical_url=? OR url=? OR final_url=? OR url=? OR final_url=?",
                          (canonical, given, given, canonical, canonical)).fetchall()
        urls = sorted({canonical, given} | {u for r in rows for u in r[1:4] if u})
        source_ids = [r[0] for r in rows]
        clauses, params = [], []
        for part in _chunks(urls):
            clauses.append(f"canonical_url IN ({_in(part)}) OR source_url IN ({_in(part)})")
            params += [*part, *part]
        for part in _chunks(source_ids):
            clauses.append(f"source_id IN ({_in(part)})")
            params += part
        claim_where = " OR ".join(f"({c})" for c in clauses)
        claim_rows = db.execute(f"SELECT DISTINCT id, source_url, canonical_url FROM web_claims WHERE {claim_where}",
                                params).fetchall()
        urls = sorted(set(urls) | {u for r in claim_rows for u in r[1:] if u})
        needles = urls
    else:
        like = "%." + domain
        rows = db.execute("SELECT id,url,final_url,canonical_url,content_sha256 FROM web_sources WHERE "
                          "domain=? OR domain LIKE ?", (domain, like)).fetchall()
        source_ids = [r[0] for r in rows]
        clauses, params = ["domain=? OR domain LIKE ?"], [domain, like]
        for part in _chunks(source_ids):
            clauses.append(f"source_id IN ({_in(part)})")
            params += part
        claim_where = " OR ".join(f"({c})" for c in clauses)
        claim_rows = db.execute(f"SELECT DISTINCT id, source_url, canonical_url FROM web_claims WHERE {claim_where}",
                                params).fetchall()
        urls = sorted({u for r in rows for u in r[1:4] if u} | {u for r in claim_rows for u in r[1:] if u})
        needles = [domain]
    return canonical, domain, rows, source_ids, claim_where, params, urls, needles, sorted({r[0] for r in claim_rows})


def _forget_source_core(db, target, now, marks=None):
    """Forget one source URL or every source of a domain. Caller owns the txn. Returns (effects, cache, label) or
    None when nothing in the file names it: no source row, no claim, and no knowledge source list, report,
    checkpoint, event, monitor baseline or voice reply mentioning it ("absent": nothing written, no tombstone; an
    older archive's rows of it belonged to tasks or sources whose own forgets, replayed, remove them). A source whose
    rows went with a task forgotten earlier is still forgotten wherever it is mentioned, with its tombstone, so a
    restore removes those mentions from an older copy too. `marks`: prepare_sourced_marks for its claims, made before
    the transaction (N2)."""
    canonical, domain, rows, source_ids, claim_where, params, urls, needles, claim_ids = _source_selection(db, target)
    since = None
    if rows or claim_ids:
        tasks = set()
        for part in _chunks(source_ids):
            tasks.update(t for (t,) in db.execute(f"SELECT task_id FROM web_sources WHERE id IN ({_in(part)})", part))
        for part in _chunks(claim_ids):
            tasks.update(t for (t,) in db.execute(f"SELECT task_id FROM web_claims WHERE id IN ({_in(part)})", part))
        since = _task_times(db, tasks)
        _mark_sourced_answers(db, claim_ids, marks)
        quoted = _claim_texts(db, claim_ids)
        db.execute(f"DELETE FROM web_claims WHERE {claim_where}", params)
        for part in _chunks(source_ids):
            db.execute(f"DELETE FROM web_sources WHERE id IN ({_in(part)})", part)
        effects = _web_cascade(db, claim_ids, now)
        effects["questions_redacted"] = _forget_quoted(db, quoted)
    else:
        effects = None
    dropped = 0
    for kid, sources in db.execute("SELECT id,sources FROM web_knowledge").fetchall():
        listed = json.loads(sources or "[]")
        kept = [s for s in listed if not (s.get("url") in urls or (domain and (
            s.get("domain") == domain or str(s.get("domain", "")).endswith("." + domain))))]
        if kept != listed:
            db.execute("UPDATE web_knowledge SET sources=? WHERE id=?", (_dump(kept), kid))
            dropped += 1
    scrubbed = _scrub_web_mentions(db, needles)
    if effects is None:
        if not dropped and not scrubbed:
            return None
        effects = {"knowledge_deleted": [], "versions_restored": [], "versions_relinked": [], "pending_closed": [],
                   "knowledge_stale": [], "claims_removed": 0, "questions_redacted": []}
    if domain is None:
        digests = _web_tombstones(db, "source_url", urls, now)
        label = "source_url:#" + web_digest(store.birth(db)["instance_id"], "source_url", canonical)
    else:
        digests = _web_tombstones(db, "source_domain", [domain], now)
        label = "source_domain:#" + digests[0]
    effects.update({"sources_deleted": len(rows), "knowledge_sources_dropped": dropped,
                    "derived_rows_scrubbed": scrubbed, METRICS_FROM: since})
    cache = {"urls": urls if domain is None else sorted({u for r in rows for u in r[1:4] if u}), "domain": domain,
             "sha256": sorted({r[4] for r in rows if r[4]})}
    return effects, cache, label


def forget_source(db, url_or_domain, now):
    """Forget one source URL (as requested, original, final or canonical) or every source of a registrable domain,
    with the claims taken from it and the knowledge that rested only on them; reports, checkpoints, events and
    monitor baselines lose the records naming it. deletion_log keeps only a digest label. effects["cache"] names
    the public-cache keys ({"urls": [...], "domain": d|None, "sha256": [...]}) dropped from the public cache after
    the commit (clear_sidecars; recorded as digests until then: schedule_cleanup). A source no row holds any more
    (its tasks were forgotten) is still forgotten wherever it is mentioned (_forget_source_core); "absent" means
    nothing in the individual names it."""
    _source_target(url_or_domain)
    marks = prepare_sourced_marks(db, _source_selection(db, url_or_domain)[-1])     # read only, before the lock
    with store.write(db):
        out = _forget_source_core(db, url_or_domain, now, marks)
        if out is None:
            return {"status": "absent", "effects": {}}
        effects, cache, label = out
        _web_finish(db, "source", label, effects, now)
        schedule_cleanup(db, now, cache, log=True)
    effects["cache"] = cache
    sidecars = clear_sidecars(db, cache, now=now)
    return _result(db, effects, cleanup=False) | sidecars


CLEANUP_KEY = "forget_cleanup"     # meta row: what the files beside the individual still hold of earlier forgets
SHORT_WAIT = 0.25       # seconds a clean-up may wait for a busy file where a person waits (a voice reply, the sweep
#                         before every `nsf` command and console request); a forget and `nsf sweep` wait longer


# The fields of the clean-up record (schedule_cleanup) and the type each holds: salted digests, a switch, a time, and
# `written`, a random mark each write of the record changes (so a clean-up can tell that the record changed after it
# read it: _settle_cleanup).
_CLEANUP_FIELDS = {"urls": "digests", "domains": "digests", "ledger": "switch", "ledger_until": "time", "log": "switch",
                   "pages": "switch", "written": "mark"}


def _sound_field(kind, value):
    if kind == "digests":
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    if kind == "switch":
        return isinstance(value, bool)
    if kind == "mark":
        return isinstance(value, str)
    return store.sound_number(value)


def _record_text(db):
    row = db.execute("SELECT value FROM meta WHERE key=?", (CLEANUP_KEY,)).fetchone()
    return None if row is None else row[0]


def _cleanup_record(db, text=False):
    """(the clean-up record's sound fields, the names of those that are damaged: of another type than
    _CLEANUP_FIELDS says, or unknown; "the whole record" when it is not a JSON object). A value that cannot be
    decoded at all (not JSON, nested too deeply for the decoder: review 5 L3, bytes that are no text) is the whole
    record damaged, never an error. With `text`, the stored text is returned as a third item (_settle_cleanup)."""
    raw = _record_text(db)
    if raw is None:
        return ({}, [], None) if text else ({}, [])
    try:
        pending = json.loads(raw)
    except (TypeError, ValueError, RecursionError, MemoryError):
        pending = None
    if not isinstance(pending, dict):
        return ({}, ["the whole record"], raw) if text else ({}, ["the whole record"])
    sound = {k: v for k, v in pending.items() if k in _CLEANUP_FIELDS and _sound_field(_CLEANUP_FIELDS[k], v)}
    damaged = sorted(set(pending) - set(sound))
    return (sound, damaged, raw) if text else (sound, damaged)


def _write_record(db, pending):
    """Write the clean-up record (`pending` without its empty fields; none left: no record), with a fresh `written`
    mark. Caller owns the txn."""
    pending = {k: v for k, v in pending.items() if v and k != "written"}
    if pending:
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (CLEANUP_KEY, _dump(pending | {"written": secrets.token_hex(8)})))
    else:
        db.execute("DELETE FROM meta WHERE key=?", (CLEANUP_KEY,))


def _cleanup_pending(db):
    """The clean-up record (schedule_cleanup) with only its sound fields: a damaged one (a hand edit, a damaged disk)
    is left out, never used as it stands, so no forget, sweep or request fails on it; cleanup_problems says so, and
    the next write of the record leaves it out for good. Its `written` mark is not part of what is pending."""
    return {k: v for k, v in _cleanup_record(db)[0].items() if k != "written"}


def cleanup_problems(db):
    """The damaged parts of the clean-up record, as a sentence for the owner (store.setting_problems, sweep)."""
    damaged = _cleanup_record(db)[1]
    if not damaged:
        return []
    return [f"the record of what earlier forgets still have to remove from the files beside the individual "
            f"(forget_cleanup) has a damaged part ({', '.join(damaged)}): it is left out, so what it recorded is not "
            "removed by a later clean-up (a cached page stays until it ages out, a forgotten task's id in the "
            "model-call ledger until the next research forget, the search log until the next forget that empties it)"]


def schedule_cleanup(db, now, cache=None, *, tasks=False, running=False, log=False, pages=False):
    """Record, inside the forget's transaction (so a process that dies after the commit leaves the record), what the
    files beside the individual must still let go of: the public-cache URLs of effects["cache"] and the domain, as
    instance-salted digests (the record shows no URL; root_digest says what a salted digest does not hide); that the
    model-call ledger must clear the ids of forgotten
    tasks (`tasks`), again and again until a task that was running when it was forgotten can have made its last call
    (`running`: until its lease, orchestrator.LEASE_SECONDS, has run out); that the search daemon's log must be
    emptied (`log`); that every cached page must go (`pages`: a root forget could not read the cache to find the
    pages naming the root, _cached_naming). clear_sidecars does it after the commit and removes what it finished; what it could not do (a
    busy or damaged file, a process that died first) is done by the next forget of any kind and by the regular sweep
    (sweep), idempotently. Caller owns the txn. Kept in `meta` (key CLEANUP_KEY): no schema change. A restore or
    rewrite never puts it into a copy (checkpoints._replay): the clean-up belongs to the live file's own files, and in
    an archive the digests would only be there to confirm a guessed URL. Nothing for an individual held only in
    memory."""
    if not store.database_path(db):
        return
    from ..webcortex.orchestrator import LEASE_SECONDS
    pending = _cleanup_pending(db)
    instance_id = store.birth(db)["instance_id"]
    keys = cache or {}
    urls = set(pending.get("urls") or ()) | {web_digest(instance_id, "cache_url", u) for u in keys.get("urls") or ()}
    domains = set(pending.get("domains") or ())
    if keys.get("domain"):
        domains.add(web_digest(instance_id, "source_domain", keys["domain"]))
    pending.update({"urls": sorted(urls), "domains": sorted(domains)})
    if tasks or running:
        pending["ledger"] = True
    if running:     # never later than this lease can run (review 5 L5: a damaged 1e308 repeated the clear-up forever)
        pending["ledger_until"] = min(max(pending.get("ledger_until", 0), now + LEASE_SECONDS), now + LEASE_SECONDS)
    elif "ledger_until" in pending:
        pending["ledger_until"] = min(pending["ledger_until"], now + LEASE_SECONDS)
    if log:
        pending["log"] = True
    if pages:
        pending["pages"] = True
    _write_record(db, pending)


def _running(db, task_ids):
    """Whether one of these tasks is held by a worker now (its run may still call a model or fetch a page)."""
    return any(db.execute(f"SELECT 1 FROM web_tasks WHERE id=? AND status IN ({_in(_OPEN_TASK)}) AND "
                          "lease_holder IS NOT NULL", (t, *_OPEN_TASK)).fetchone() for t in task_ids)


def clear_sidecars(db, cache=None, *, now=None, wait=None, report=True):
    """After a forget committed (never inside its transaction), the files kept beside the individual let go of what it
    removed, and of whatever an earlier clean-up left (schedule_cleanup's record):

    - the public cache (`<stem>.webcache.sqlite`) drops the pages and URLs of `cache` ({"urls", "domain"}: those no
      remaining task read), then every URL whose digest the record holds (a URL, or one under a recorded domain);
      and every copy of it renamed `.corrupt-<stamp>` (a damaged cache set aside, which kept every page it held) is
      deleted: the cache is disposable, so nothing of value goes with it;
    - the model-call ledger (`<stem>.inference.sqlite`) clears the task id of every call made for a research task
      forgotten so far (its web_forgotten digest), checkpoints its WAL with truncate and says when a reader kept old
      ids in the `-wal` file;
    - the open-webSearch daemon's log (`<stem>.websearch/openwebsearch.log`, which can hold queries made from
      questions) is emptied in place: the daemon keeps it open for appending, so its next line starts the file again.

    What was done is removed from the record (store.optional_write: a busy file keeps it for the next try); what was
    not stays for the next forget of any kind and the regular sweep. Every forget calls it (forget_research,
    forget_knowledge, forget_source, voice/transcripts.forget_session, and through _result every forget of evidence,
    an epoch, a partner, a camera or a reading; forget_dataset), and sweep does. Neither file is in an archive, so a
    restore has nothing to replay there. A file that does not exist is not created; one that is busy or damaged fails
    neither the forget, which has happened, nor this: the result says what was left. `wait`: how long a busy file is
    waited for (None: each file's own default; SHORT_WAIT in a voice reply and a request's sweep). The window that stays: a page a
    forgotten task fetched in a process that died before it noticed the forget stays until the cache prunes it by age
    (cache_max_age_days, default 30); a model call such a task made later than its lease keeps its id until the next
    forget. Returns {"public_cache": ..., "inference_ledger": ... (only when that file exists), "search_log": ...
    (only when emptied)}; with report=False only what was done or left of an earlier forget ({} when nothing was
    pending), and {} for an individual held only in memory. It never raises: the forget it follows has committed, so a
    failure here (a damaged file, a bug) is reported as {"cleanup_error": ...} and the record stays for the next try."""
    try:
        return _clear_sidecars(db, cache, now=now, wait=wait, report=report)
    except Exception as error:      # noqa: BLE001 - nothing after a commit may fail the forget, a sweep or a request
        return {"cleanup_error": f"the clean-up of the files beside the individual failed ({type(error).__name__}): "
                                 "what it had to do stays recorded, and the next forget or the regular sweep does it"}


def _clear_sidecars(db, cache=None, *, now=None, wait=None, report=True):
    import time
    path = store.database_path(db)
    if not path:
        return {}
    now = time.time() if now is None else now
    sound, _, read = _cleanup_record(db, text=True)
    pending = {k: v for k, v in sound.items() if k != "written"}
    if not report and not pending and not cache:
        return {}
    from ..inference.ledger import ledger_path
    from ..webcortex.orchestrator import LEASE_SECONDS
    from ..webcortex.services import cache_path
    instance_id = store.birth(db)["instance_id"]
    keys = cache or {}
    direct = {web_digest(instance_id, "cache_url", u) for u in keys.get("urls") or ()}
    wanted = {"urls": set(pending.get("urls") or ()) - direct, "domains": set(pending.get("domains") or ()),
              "pages": pending.get("pages", False)}
    if keys.get("domain"):
        wanted["domains"].discard(web_digest(instance_id, "source_domain", keys["domain"]))
    out, done = {}, {}
    cached = _drop_cached(cache_path(path), keys, wanted, instance_id, wait)
    if "error" not in cached:
        done["urls"], done["domains"] = set(pending.get("urls") or ()), set(pending.get("domains") or ())
        done["pages"] = pending.get("pages", False)
    if report or cached["entries_removed"] or cached.get("corrupt_copies_removed") or "error" in cached:
        out["public_cache"] = cached
    if report or pending.get("ledger") or pending.get("ledger_until"):
        ledger = _clear_ledger(db, ledger_path(path), wait)
        if ledger is not None:
            out["inference_ledger"] = ledger
        if ledger is None or ("error" not in ledger and "wal" not in ledger):
            # a running task's last call can come no later than its lease, so a time beyond now + the lease (a
            # damaged record) is read as that: the clear-up then ends one lease from now (review 5 L5)
            until = min(pending.get("ledger_until", 0), now + LEASE_SECONDS)
            done["ledger"] = until <= now
            if until < pending.get("ledger_until", 0):
                done["ledger_until"] = until
    if pending.get("log"):
        emptied = _empty_search_log(path)
        if emptied is not None:
            out["search_log"] = emptied
        done["log"] = emptied is None or "error" not in emptied
    if pending and any(done.values()):
        _settle_cleanup(db, done, read)
    return out


def _settle_cleanup(db, done, read):
    """Remove from the record what clear_sidecars finished, only if the record is still the one it read (`read`, its
    stored text, compared inside the write transaction): a forget that wrote to it meanwhile (each write changes its
    `written` mark) may have set again a flag this clean-up saw done, so nothing is settled then, and the next clean-up
    (that forget's own, or the sweep) repeats the work, which is idempotent (review 5 L6). A busy file keeps the
    record as it was."""
    def settle(db):
        if _record_text(db) != read:
            return True
        pending = _cleanup_pending(db)
        for name in ("urls", "domains"):
            if name in done:
                pending[name] = sorted(set(pending.get(name) or ()) - done[name])
        if done.get("ledger"):
            pending.pop("ledger", None)
            pending.pop("ledger_until", None)
        elif "ledger_until" in done:
            pending["ledger_until"] = done["ledger_until"]
        for name in ("log", "pages"):
            if done.get(name):
                pending.pop(name, None)
        _write_record(db, pending)
        return True
    waited = db.execute("PRAGMA busy_timeout").fetchone()[0]
    try:
        store.optional_write(db, settle)
    finally:
        db.execute(f"PRAGMA busy_timeout={int(waited)}")     # the caller's (a console request sets its own)


def _drop_cached(path, keys, wanted=None, instance_id=None, wait=None):
    """Drop URLs, or every URL of a domain, from the public cache, which holds bodies and validators only (ADR-023),
    then the URLs whose digest is in wanted["urls"] or whose host is under a domain whose digest is in
    wanted["domains"] (schedule_cleanup), or every page when wanted["pages"] (a root forget that could not read the
    cache: _cached_naming), and delete the copies of the cache set aside as corrupt. The file is opened only if it
    exists."""
    dropped = {"path": str(path), "exists": path.exists(), "entries_removed": 0}
    urls, domain = sorted(set(keys.get("urls") or ())), keys.get("domain")
    wanted = wanted or {}
    if dropped["exists"] and (urls or domain or wanted.get("urls") or wanted.get("domains") or wanted.get("pages")):
        from ..webcortex.cache import PublicCache
        try:
            cache = PublicCache(path, timeout=30 if wait is None else wait)
            try:
                dropped["entries_removed"] = cache.forget_domain(domain) if domain else \
                    sum(cache.forget_url(u) for u in urls)
                if wanted.get("urls") or wanted.get("domains"):
                    stored, hosts = cache.keys()
                    for url in stored:
                        if web_digest(instance_id, "cache_url", url) in wanted.get("urls", ()):
                            dropped["entries_removed"] += cache.forget_url(url)
                    for name in sorted({s for h in hosts for s in _suffixes(h)}):
                        if web_digest(instance_id, "source_domain", name) in wanted.get("domains", ()):
                            dropped["entries_removed"] += cache.forget_domain(name)
                if wanted.get("pages"):
                    dropped["entries_removed"] += cache.forget_all()
            finally:
                cache.close()
        except (sqlite3.Error, OSError) as error:
            dropped["error"] = (f"the public cache could not be changed ({type(error).__name__}): it keeps these pages "
                                "until the next forget or the regular sweep removes them")
    removed = 0
    for copy in sorted(path.parent.glob(f"{path.name}.corrupt-*")):
        try:
            copy.unlink()
            removed += 1
        except OSError as error:
            dropped["error"] = (f"a damaged copy of the public cache set aside as {copy.name} could not be deleted "
                                f"({type(error).__name__}): it is tried again at the next forget or sweep")
    if removed:
        dropped["corrupt_copies_removed"] = removed
    return dropped


LEDGER_WAIT = 5.0      # seconds a forget waits for a busy model-call ledger (the gateway's writes are short)


def _clear_ledger(db, path, wait=None):
    """Clear, in the model-call ledger, the task id of every call made for a forgotten research task (the ledger holds
    no text: inference/ledger.py), then checkpoint its WAL with truncate: out["wal"] says when a reader kept frames
    with old ids in the `-wal` file (the next clean-up checkpoints again). None when the file does not exist."""
    if not path.exists():
        return None
    out = {"path": str(path), "calls_unlinked": 0}
    forgotten = {d for (d,) in db.execute("SELECT digest FROM web_forgotten WHERE kind='task'")}
    if not forgotten:
        return out
    instance_id = store.birth(db)["instance_id"]
    try:
        with closing(sqlite3.connect(path, timeout=LEDGER_WAIT if wait is None else wait,
                                     isolation_level=None)) as ledger:
            ledger.execute("PRAGMA secure_delete=ON")
            ledger.execute("BEGIN IMMEDIATE")
            try:
                ids = [t for (t,) in ledger.execute("SELECT DISTINCT task_id FROM calls WHERE task_id IS NOT NULL")
                       if web_digest(instance_id, "task", t) in forgotten]
                for part in _chunks(ids):
                    out["calls_unlinked"] += ledger.execute(
                        f"UPDATE calls SET task_id=NULL WHERE task_id IN ({_in(part)})", part).rowcount
                ledger.execute("COMMIT")
            except BaseException:
                if ledger.in_transaction:
                    ledger.execute("ROLLBACK")
                raise
            busy = ledger.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]   # no frame keeps an old id
            if busy:
                out["wal"] = ("busy: a reader of the model-call ledger kept its -wal file, which may still hold the "
                              "ids of forgotten tasks until the next forget or the regular sweep checkpoints it")
    except sqlite3.Error as error:
        out["error"] = (f"the model-call ledger could not be changed ({type(error).__name__}): the ids of forgotten "
                        "tasks stay there until the next forget or the regular sweep clears them")
    return out


def _empty_search_log(path):
    """Empty the open-webSearch daemon's log beside the individual in place (truncate: the daemon holds it open for
    appending, so a rename or delete would leave its lines in a file it keeps writing). None when there is none."""
    from ..webcortex.providers.openwebsearch import log_path
    log = log_path(path)
    if not log.is_file():
        return None
    out = {"path": str(log), "bytes_removed": log.stat().st_size}
    try:
        os.truncate(log, 0)
    except OSError as error:
        out["error"] = (f"the search daemon's log could not be emptied ({type(error).__name__}): it is tried again at "
                        "the next forget or sweep")
    return out


def forgotten_run_cleanup(db, urls, now):
    """A run that finds its task forgotten (orchestrator._lost_lease) lets go of what it wrote after the forget's own
    clean-up: the pages it read that no remaining task read leave the public cache, and the ledger loses its calls'
    task id (clear_sidecars, retried as any clean-up). Returns clear_sidecars' result."""
    unshared, _ = _unreferenced(db, {u for u in urls if u}, set())
    with store.write(db):
        schedule_cleanup(db, now, {"urls": unshared}, tasks=True)
    return clear_sidecars(db, {"urls": unshared}, now=now, report=False)


def _suffixes(domain):
    parts = (domain or "").lower().strip(".").split(".")
    return [".".join(parts[i:]) for i in range(len(parts)) if parts[i]]


def _replay_targets(db, forgotten):
    """wanted(kind, value): whether a web tombstone in `forgotten` ({(kind, digest)}) names it (replay_web_forgets)."""
    instance_id = store.birth(db)["instance_id"]
    return lambda kind, value: (kind, web_digest(instance_id, kind, value)) in forgotten


def prepare_replay_marks(db, forgotten):
    """The read-only half of replay_web_forgets' answer marks: prepare_sourced_marks for every claim the replay may
    forget (its tasks', and those of its source URLs and domains; a superset is harmless, the mark re-reads each
    claim's plan inside). Run on the copy BEFORE the restore's write transaction (Wave 4 lane D; review3c F6: the one
    pass over every task result ran inside it, 1.5-1.7 s at 10,000 answers of 20 kB). None without tombstones."""
    if not forgotten:
        return None
    wanted = _replay_targets(db, forgotten)
    ids = set()
    for (task_id,) in db.execute("SELECT id FROM web_tasks").fetchall():
        if wanted("task", task_id):
            ids.update(_ids(db, "SELECT DISTINCT id FROM web_claims WHERE task_id=?", (task_id,)))
    urls = {u for row in db.execute("SELECT url, final_url, canonical_url FROM web_sources") for u in row if u}
    urls |= {u for row in db.execute("SELECT source_url, canonical_url FROM web_claims") for u in row if u}
    domains = {d for (d,) in db.execute("SELECT domain FROM web_sources UNION SELECT domain FROM web_claims") if d}
    for target in [u for u in sorted(urls) if wanted("source_url", u)] + \
            [d for d in sorted({s for d in domains for s in _suffixes(d)}) if wanted("source_domain", d)]:
        ids.update(_source_selection(db, target)[-1])
    return prepare_sourced_marks(db, ids)


def _mentioned_sources(db):
    """(URLs, domains) a source forget's reach could find in the copy beyond the source and claim rows: every string
    holding "://" and every "domain" value in knowledge source lists, task reports and checkpoints, events, monitor
    baselines and voice reply details (_MENTIONING), with each URL's host. Read only."""
    from urllib.parse import urlsplit
    urls, domains = set(), set()

    def walk(value, field=None):
        if isinstance(value, dict):
            for key, item in value.items():
                walk(item, key)
        elif isinstance(value, list):
            for item in value:
                walk(item, field)
        elif isinstance(value, str):
            if field == "domain" and value:
                domains.add(value.lower())
            for word in value.split() if "://" in value else ():
                if "://" in word:
                    url = word.strip("()[]<>\"',;")
                    urls.add(url)
                    try:
                        host = urlsplit(url).hostname
                    except ValueError:
                        host = None
                    if host:
                        domains.add(host.lower())
    columns = [("web_knowledge", "sources"), ("web_events", "detail")] + [
        (table, column) for table, _, names in _MENTIONING for column in names]
    for table, column in columns:
        for (text,) in db.execute(f"SELECT {column} FROM {table} WHERE instr({column}, '://')>0 OR "
                                  f"instr({column}, '\"domain\"')>0"):
            try:
                walk(json.loads(text))
            except (TypeError, ValueError):
                continue
    return urls, domains


def replay_web_forgets(db, forgotten, now, marks=None, *, keys_before=None):
    """Re-apply web tombstones to a restored copy: every task, knowledge version and source (URL or domain) whose
    digest is in `forgotten` ({(kind, digest)}) is forgotten again with the same cascade as the live forget.
    Caller owns the transaction. `marks`: prepare_replay_marks, made before it (else the mark scans every answer
    inside it). `keys_before`: {knowledge id: key} as the copy held them before a root scrub of this replay relabelled
    them (checkpoints._replay): a knowledge item forgotten before the root was is found by the key it had then.
    Returns counts.

    Sources go first. A source forget is found in the copy by its rows (sources and claims) and by its mentions (a URL
    or domain in a report, event, baseline, knowledge source list or voice reply: _mentioned_sources, as the live
    forget reaches them when no row is left) and does more than delete them: events, reports, monitor baselines,
    knowledge source lists and voice replies lose the records naming it. A task forget deletes the task's rows of
    every source, so when the live file forgot a source and later the task that held its only rows, replaying the
    task first left nothing to find the source by. Both remove the same rows in either order; only the source forget's
    reach depends on its rows still being there, and first they all are."""
    out = {"tasks": 0, "knowledge": 0, "sources": 0}
    if not forgotten:
        return out
    wanted = _replay_targets(db, forgotten)
    since, lines = None, 0

    mentioned_urls, mentioned_domains = _mentioned_sources(db) if any(
        kind in ("source_url", "source_domain") for kind, _ in forgotten) else (set(), set())
    urls = {u for row in db.execute("SELECT url, final_url, canonical_url FROM web_sources") for u in row if u}
    urls |= {u for row in db.execute("SELECT source_url, canonical_url FROM web_claims") for u in row if u}
    for url in sorted(urls | mentioned_urls):
        found = _forget_source_core(db, url, now, marks) if wanted("source_url", url) else None
        if found is not None:
            out["sources"] += 1
            since = _earliest(since, found[0][METRICS_FROM])
    domains = {d for (d,) in db.execute("SELECT domain FROM web_sources UNION SELECT domain FROM web_claims") if d}
    for domain in sorted({s for d in domains | mentioned_domains for s in _suffixes(d)}):
        found = _forget_source_core(db, domain, now, marks) if wanted("source_domain", domain) else None
        if found is not None:
            out["sources"] += 1
            since = _earliest(since, found[0][METRICS_FROM])
    tasks = [t for (t,) in db.execute("SELECT id FROM web_tasks ORDER BY rowid").fetchall() if wanted("task", t)]
    transcript = transcript_reads(db) if tasks and db.execute(   # once for all of them (_forget_task_transcript)
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='voice_segments'").fetchone() else None
    for task_id in tasks:
        found = _forget_research_core(db, task_id, now, marks, transcript)
        if found is not None:
            out["tasks"] += 1
            lines += found[0]["transcript_lines_removed"]
            since = _earliest(since, found[0][METRICS_FROM])
    keys_before = keys_before or {}
    doomed = [kid for kid, key in db.execute("SELECT id, key FROM web_knowledge").fetchall()
              if wanted("knowledge", _knowledge_subject(kid, key)) or (
                  kid in keys_before and wanted("knowledge", _knowledge_subject(kid, keys_before[kid])))]
    if doomed:
        since = _earliest(since, _knowledge_times(db, doomed))
        _forget_emitted_knowledge(db, doomed)
        _drop_knowledge(db, doomed, now)
        db.execute("DELETE FROM web_entities WHERE id NOT IN (SELECT entity_id FROM web_mentions)")
        out["knowledge"] = len(doomed)
    if any(out.values()):
        _scrub_rule_records(db)
        _premise_cascade(db, {}, now)       # lane K: premises and re-check marks of what the replay removed
        rebuilt = rebuild_metrics(db, since, now)
        if rebuilt:
            out["web_metrics"] = rebuilt
    if lines:
        out["transcript_lines_removed"] = lines
    return out


# ---- Voice (migration 9, ADR-037; tombstone kind: migration 11) -------------------------------------------------
# Forgetting a voice session deletes its row, its transcript segments (corrections included) and any retained raw
# audio. Like a web forget it records a payload-free tombstone in web_forgotten (kind 'voice_session'), so
# checkpoints.restore drops the session again from an older archive (replay_voice_forgets). The digest is the one
# software before migration 11 wrote under kind 'task' for the subject "voice:<session id>" (voice_digest): a salted
# hash cannot be recomputed in SQL, so migration 11 relabels those rows without rehashing, and replay also accepts a
# 'task' row with that digest (research task ids are UUIDs, so the namespaces cannot collide). deletion_log keeps
# only the digest label, never the session id or any transcript text. Raw audio swept on expiry leaves no tombstone:
# restore drops every voice_audio row the live instance no longer holds (checkpoints.restore), as it does for epoch
# streams.

VOICE_KIND = "voice_session"
_VOICE_LEGACY_KIND = "task"


def voice_digest(instance_id, session_id):
    """Digest of a forgotten voice session (frozen to the pre-migration-11 form, see above)."""
    return web_digest(instance_id, _VOICE_LEGACY_KIND, f"voice:{session_id}")


def _delete_voice_session(db, session_id):
    """Delete a voice session, its segments and their audio explicitly (a restored copy may not enforce foreign
    keys). Caller owns the txn. Returns (segments, audio rows) deleted."""
    audio = db.execute("DELETE FROM voice_audio WHERE segment_id IN "
                       "(SELECT id FROM voice_segments WHERE session_id=?)", (session_id,)).rowcount
    segments = db.execute("DELETE FROM voice_segments WHERE session_id=?", (session_id,)).rowcount
    spoken = db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='dialogue_turns'").fetchone() and \
        db.execute("SELECT 1 FROM dialogue_turns WHERE voice_session=? LIMIT 1", (session_id,)).fetchone()
    db.execute("DELETE FROM voice_sessions WHERE id=?", (session_id,))
    if spoken:              # its exchanges went with it (trigger dialogue_turns_voice_gone): so does a habit only they carried
        import time
        from ..dialogue import learn
        learn.recheck(db, time.time())
    return segments, audio


_VOICE_RESEARCH_INTENTS = ("research", "continue_research")


def _voice_research_tasks(db, session_id):
    """Research tasks this voice session created from its utterances: the tasks its research / continue replies
    name, created while the session ran (a reply that points at an older task did not create it)."""
    started = db.execute("SELECT started_at FROM voice_sessions WHERE id=?", (session_id,)).fetchone()
    if started is None:
        return []
    found = []
    for task_id, detail in db.execute("SELECT task_id, detail FROM voice_segments WHERE session_id=? AND "
                                      "task_id IS NOT NULL ORDER BY seq", (session_id,)).fetchall():
        try:
            intent = json.loads(detail or "{}").get("intent")
        except (ValueError, AttributeError):
            intent = None
        if intent in _VOICE_RESEARCH_INTENTS and task_id not in found and db.execute(
                "SELECT 1 FROM web_tasks WHERE id=? AND created_at>=?", (task_id, started[0])).fetchone():
            found.append(task_id)
    return found


def voice_marks(db, session_id):
    """prepare_sourced_marks for the research tasks a voice session created (read only; before the transaction)."""
    return prepare_sourced_marks(db, [c for task_id in _voice_research_tasks(db, session_id) for c in _ids(
        db, "SELECT DISTINCT id FROM web_claims WHERE task_id=?", (task_id,))])


def forget_voice_session(db, session_id, now, marks=None):
    """Delete one voice session with its transcript and retained audio, and the research tasks it created from
    what was said (their objective is the spoken sentence; forgotten like forget_research, a running one stops at
    its next fenced write: UAT T5-C02), record its tombstone, stale the checkpoints and log the digest label.
    Caller owns the txn (voice/transcripts.forget_session, which drops effects["cache"], the public-cache keys of
    that research, after the commit: clear_sidecars). Returns the effects."""
    research = _voice_research_tasks(db, session_id)
    running = _running(db, research)
    segments, audio = _delete_voice_session(db, session_id)
    forgotten, cache, lines, since = [], {"urls": [], "sha256": []}, 0, None
    transcript = transcript_reads(db) if research else None
    for task_id in research:
        out = _forget_research_core(db, task_id, now, marks, transcript)
        if out is not None:
            forgotten.append(task_id)
            cache = {k: sorted(set(cache[k]) | set(out[1].get(k) or [])) for k in cache}
            lines += out[0]["transcript_lines_removed"]
            since = _earliest(since, out[0][METRICS_FROM])
    digest = voice_digest(store.birth(db)["instance_id"], session_id)
    db.execute("INSERT OR IGNORE INTO web_forgotten(kind,digest,forgotten_at) VALUES(?,?,?)", (VOICE_KIND, digest, now))
    effects = {"segments": segments, "audio": audio, "research_tasks_forgotten": forgotten, METRICS_FROM: since}
    if lines:       # what other conversations held about that research
        effects["transcript_lines_removed"] = lines
    effects = _web_finish(db, "voice_session", "voice_session:#" + digest, effects, now)
    if forgotten:
        schedule_cleanup(db, now, cache, tasks=True, running=running, log=True)
        effects["cache"] = cache        # after the log row: returned (and recorded as digests: schedule_cleanup)
    return effects


def replay_voice_forgets(db, forgotten, now):
    """Re-apply voice tombstones ({(kind, digest)}, as replay_web_forgets) to a restored copy: kind 'voice_session',
    or a pre-migration-11 'task' row with a voice digest. Caller owns the txn. Returns the number of sessions
    removed again."""
    if not forgotten:
        return 0
    instance_id = store.birth(db)["instance_id"]
    removed = 0
    for (session_id,) in db.execute("SELECT id FROM voice_sessions").fetchall():
        digest = voice_digest(instance_id, session_id)
        if (VOICE_KIND, digest) in forgotten or (_VOICE_LEGACY_KIND, digest) in forgotten:
            _delete_voice_session(db, session_id)
            removed += 1
    return removed
