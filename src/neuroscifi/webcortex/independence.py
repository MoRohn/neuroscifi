"""The three-state source relation (docs/mcs/ARCHITECTURE.md section 10, ADR-088). Ships off.

For two pages that support one statement, `relation(a, b)` is
  "dependent"    a positive signal joins them within the task they were read in: the same host or site name (a
                 registry's short name included: "npm" for npmjs), a near-identical sentence or document, a named
                 origin or credit, a link (in the page's links or a web address in its text) or name of another page
                 read with it, a chain of such citations, records of one project on several registries, or an echo of
                 the individual's own answer;
  "independent"  only on positive evidence. Of the two kinds section 10 names, neither is available in the product:
                 two registries' records of one release are that project's own publications (ruling of the lane 2-B
                 review, round 2), and the owner's declaration of independent publishers is stored nowhere (not built).
                 So nothing here produces "independent" today, as ADR-066 expected; `count` keeps the requirement's
                 rule (k groups, pairwise independent) for evidence a later, reviewed change may add;
  "unresolved"   everything else: different classes of one task, marks from different readings, a missing or damaged
                 mark, a page not read whole.
Publication order gives the direction of a possible dependence (`assess(...)["earlier"]`) and never confirms
independence. The relation is symmetric in its state.

No new table and no stored record of its own. `stamp` (called by claims.stamp_origins with `relation=True`) has every
document of the task in hand: it joins the task's claims into dependence classes and writes into each claim's
flags[MARK] only numbers and booleans (MARK_KEYS): never a name, host, address, key or digest of one, so a forget has
nothing of it to reach. A claim loaded while the setting is "groups" has the mark dropped (state.claim_from_row).

WebConfig.independence_relation (`mode`):
  "groups"    (default) today's code path: nothing here runs but `mode`;
  "shadow"    the relation is computed and the task summary notes which admissions it would have held;
  "tri_state" a requirement of k independent groups is met only by k groups that are pairwise independent
              (`shortfall`). Refused by state._validate while REVIEWED is False, and read as "groups" here too.

No model call, no network, no import of neuroscifi.mcs or neuroscifi.acceptance (tests/webcortex/test_independence.py).
"""
from __future__ import annotations

import random
import re

from . import claims as C
from . import text as T

# Changes only by a commit naming the independent review and the owner's decision (ARCHITECTURE section 10).
REVIEWED = False

GROUPS, SHADOW, TRI_STATE = "groups", "shadow", "tri_state"
MODES = (GROUPS, SHADOW, TRI_STATE)
DEPENDENT, INDEPENDENT, UNRESOLVED = "dependent", "independent", "unresolved"
STATES = (DEPENDENT, INDEPENDENT, UNRESOLVED)

MARK = "independence"           # the key in a claim's flags
MARK_VERSION = 2
# The mark's whole schema: {"v": MARK_VERSION, "stamping": a random number drawn once per stamping (it names nothing),
# "class": the claim's dependence class within that stamping (a random label drawn once per class: it carries no reading
# order and no count), "complete": every bound
# held, "echo": an echo of the individual's own answer}
MARK_KEYS = ("v", "stamping", "class", "complete", "echo")
# Why a "shadow" entry or a held reason says the requirement is not met (a closed list of fixed words)
REASONS = ("no_evidence", "not_checked", "budget", "error", "not_supported")
# A registry's names besides its site name: a page saying "npm" or linking to npmjs.com names the npm registry
REGISTRY_NAMES = (("pypi", "pythonhosted"), ("npm", "npmjs"), ("github", "githubusercontent"))
# Bounds: a page, link list or text beyond them makes the mark incomplete; past MAX_PAIRS compared claim pairs a
# requirement check stops and the groups not yet compared count as not independent (deterministic: a count, no clock)
MAX_PAGES = 200
MAX_LINKS = 400
MAX_PAIRS = 4000

_LABEL = re.compile(r"[^a-z0-9]")
_ADDRESS = re.compile(r"https?://[^\s<>\"'()\[\]]+", re.IGNORECASE)
_WORD = re.compile(r"[a-z0-9]+")
_STAMPINGS = random.SystemRandom()


def mode(cfg) -> str:
    """The setting in force: "shadow" as stored; "tri_state" only while REVIEWED is True; anything else "groups"."""
    value = getattr(cfg, "independence_relation", GROUPS)
    if value == SHADOW:
        return SHADOW
    if value == TRI_STATE and REVIEWED is True:
        return TRI_STATE
    return GROUPS


# ---- the per-claim mark ----------------------------------------------------------------------------------------------

def _label(host: str) -> str:
    return _LABEL.sub("", C.site_label(host or ""))


def _names(label: str) -> set:
    """A site's names: its site label, and a registry's other names."""
    out = {label} if label else set()
    for names in REGISTRY_NAMES:
        if label in names:
            out |= set(names)
    return out


def _projects(claim, doc) -> set:
    """The project a registry record is about: its package name, its repository and the repository's last part."""
    if claim.kind != "metadata" or doc is None or not C.registry_record(doc):
        return set()
    md = doc.metadata or {}
    out = set()
    for value in (md.get("package"), md.get("name"), md.get("repo"), md.get("repository")):
        if isinstance(value, str) and value.strip():
            full = C._norm_id(value)
            out |= {full, full.rsplit("/", 1)[-1]}
    return out - {""}


class _Join:
    def __init__(self, n):
        self.parent = list(range(n))

    def find(self, i):
        while self.parent[i] != i:
            self.parent[i] = self.parent[self.parent[i]]
            i = self.parent[i]
        return i

    def union(self, i, j):
        ri, rj = self.find(i), self.find(j)
        if ri != rj:
            self.parent[max(ri, rj)] = min(ri, rj)


def stamp(claims, documents, origins=None) -> None:
    """Join the task's claims into dependence classes by every dependent signal (module docstring; transitively, which
    can only hold more) and write each claim's mark (MARK_KEYS: numbers and booleans only). `origins`: the task's
    claims.document_origins when the caller has them. All marks are computed before any is written: an error leaves
    the claims as they were (the caller logs it), and a claim without a mark is "unresolved" with every other."""
    claims = list(claims)
    docs = [d for d in documents or () if d is not None]
    complete = len(docs) <= MAX_PAGES
    docs = docs[:MAX_PAGES]
    hosts = [(d.domain or C._host(d.final_url or d.url or "")).lower() for d in docs]
    labels = [_label(h) for h in hosts]
    names = [_names(label) for label in labels]
    urls = [{d.canonical_url, d.final_url, d.url} - {None, ""} for d in docs]
    copies = C.document_origins(docs) if origins is None else origins
    nd = len(docs)
    join = _Join(nd + len(claims))
    whole = []
    for i, d in enumerate(docs):
        text = d.text or ""
        links = [x for x in (d.links or ()) if isinstance(x, str)] + _ADDRESS.findall(text)
        whole.append(len(links) <= MAX_LINKS and len(text.split()) <= C.DERIVATION_SCAN_WORDS)
        linked = set()
        for link in links[:MAX_LINKS]:
            linked |= {link.rstrip(".,;:"), C._host(link)}
        linked_names = {_label(h) for h in linked if h and "/" not in h} - {""}
        capitalised = C._capitalised_keys(text)
        words = set(_WORD.findall(text.lower()))
        for j in range(nd):
            if j == i or not hosts[j]:
                continue
            if hosts[j] == hosts[i] or (labels[j] and labels[j] == labels[i]) or hosts[j] in linked or \
                    urls[j] & linked or names[j] & linked_names:
                join.union(i, j)
            elif any(len(n) >= C.DERIVATION_MIN_KEY and n not in C._CALENDAR and n in capitalised for n in names[j]):
                join.union(i, j)
            elif any(n in words for n in names[j] for registry in REGISTRY_NAMES if n in registry):
                join.union(i, j)
    page_of: dict = {}
    for i, us in enumerate(urls):
        for u in sorted(us):
            page_of.setdefault(u, i)
    owners: dict = {}               # key -> nodes that own it (a page's site and names) or point to it (named origins,
    for i in range(nd):             # copies, credits): every node of one key is one class
        for key in {"site:" + hosts[i], *("name:" + n for n in names[i])}:
            owners.setdefault(key, set()).add(i)
        for key in set(C.origin_keys(docs[i])) | {k for u in urls[i] for k in copies.get(u) or ()}:
            owners.setdefault(key, set()).add(i)
    shingles, projects, full = [], [], []
    for n, c in enumerate(claims):
        node = nd + n
        i = page_of.get(c.source_url)
        if i is not None:
            join.union(node, i)
        flags = c.flags or {}
        for key in set(flags.get("origin") or ()) | set(C.attribution_keys(c.text)) | C._identity_keys(c):
            owners.setdefault(key, set()).add(node)
        shingles.append(T.shingles(c.text or "", C.SHINGLE_K))
        projects.append(_projects(c, docs[i] if i is not None else None))
        full.append(complete and i is not None and whole[i])
    for nodes in owners.values():
        first = min(nodes)
        for other in nodes:
            join.union(first, other)
    for a in range(len(claims)):
        for b in range(a + 1, len(claims)):
            if projects[a] & projects[b] or T.jaccard(shingles[a], shingles[b]) >= C.DUPLICATE_SHINGLE:
                join.union(nd + a, nd + b)
    stamping = _STAMPINGS.randrange(1, 2 ** 53)
    number: dict = {}           # a random label per class: no reading order, no count (a forget leaves no gap to see)
    marks = []
    for n, c in enumerate(claims):
        root = join.find(nd + n)
        while root not in number:
            label = _STAMPINGS.randrange(0, 2 ** 53)
            if label not in number.values():
                number[root] = label
        cls = number[root]
        marks.append({"v": MARK_VERSION, "stamping": stamping, "class": cls, "complete": bool(full[n]),
                      "echo": C.derivation_echo(c)})
    for c, m in zip(claims, marks):
        c.flags = dict(c.flags or {}, **{MARK: m})


def mark(claim) -> dict | None:
    """The claim's mark when it has exactly MARK_KEYS with their types, else None."""
    m = (getattr(claim, "flags", None) or {}).get(MARK)
    if not isinstance(m, dict) or set(m) != set(MARK_KEYS) or m["v"] != MARK_VERSION or isinstance(m["v"], bool):
        return None
    for key in ("stamping", "class"):
        if not isinstance(m[key], int) or isinstance(m[key], bool) or m[key] < 0:
            return None
    if not isinstance(m["complete"], bool) or not isinstance(m["echo"], bool):
        return None
    return m


def without_mark(flags):
    """`flags` without the mark (the same object when it holds none)."""
    if isinstance(flags, dict) and MARK in flags:
        return {k: v for k, v in flags.items() if k != MARK}
    return flags


# ---- the relation of two claims --------------------------------------------------------------------------------------

def _earlier(a, b):
    def date(claim):
        value = getattr(claim, "published_at", None)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or \
                value in (float("inf"), float("-inf")):
            return None
        return float(value)
    da, db = date(a), date(b)
    return None if da is None or db is None or da == db else ("a" if da < db else "b")


def assess(a, b) -> dict:
    """{"state": one of STATES, "signals": [plain words], "earlier": "a" | "b" | None} for two claims, from their marks
    alone. Never raises: an error is "unresolved"."""
    try:
        earlier = _earlier(a, b)
        ma, mb = mark(a), mark(b)
        if ma is None or mb is None:
            return {"state": UNRESOLVED, "signals": ["not checked"], "earlier": earlier}
        if ma["stamping"] != mb["stamping"]:
            return {"state": UNRESOLVED, "signals": ["read at different times"], "earlier": earlier}
        if ma["echo"] or mb["echo"]:
            return {"state": DEPENDENT, "signals": ["an echo of the individual's own answer"], "earlier": earlier}
        if ma["class"] == mb["class"]:
            return {"state": DEPENDENT, "signals": ["a shared source"], "earlier": earlier}
        if not (ma["complete"] and mb["complete"]):
            return {"state": UNRESOLVED, "signals": ["a page was not read whole"], "earlier": earlier}
        return {"state": UNRESOLVED, "signals": ["no evidence of independence"], "earlier": earlier}
    except Exception:           # noqa: BLE001 - fail closed: an error never confirms independence
        return {"state": UNRESOLVED, "signals": ["the check failed"], "earlier": None}


def relation(a, b) -> str:
    """The state of `assess`: "dependent", "independent" or "unresolved"."""
    return assess(a, b)["state"]


# ---- a requirement of k independent groups ---------------------------------------------------------------------------

def _clique(candidates, adjacent, size) -> int:
    """The largest number (at most `size`) of `candidates` that are pairwise adjacent."""
    best = 0

    def grow(depth, pool):
        nonlocal best
        best = max(best, depth)
        for n, j in enumerate(pool):
            if best >= size or depth + len(pool) - n <= best:
                return
            grow(depth + 1, [k for k in pool[n + 1:] if k in adjacent[j]])
    grow(0, list(candidates))
    return min(best, size)


def _count(groups, need) -> tuple[int, bool]:
    """(the size of the largest set of `groups` found pairwise independent, at most `need`; whether MAX_PAIRS stopped
    the comparison). Two groups are independent when every claim of one is "independent" of every claim of the other.
    Stops as soon as `need` groups are found."""
    groups = [list(g) for g in groups if g]
    need = int(need)
    if not groups or need <= 1:
        return min(len(groups), max(need, 0)), False
    adjacent = {i: set() for i in range(len(groups))}
    best, pairs = 1, 0
    for i in range(len(groups)):
        for j in range(i + 1, len(groups)):
            ok = True
            for x in groups[i]:
                for y in groups[j]:
                    pairs += 1
                    if pairs > MAX_PAIRS:
                        return best, True
                    if relation(x, y) != INDEPENDENT:
                        ok = False
                        break
                if not ok:
                    break
            if ok:
                adjacent[i].add(j)
                adjacent[j].add(i)
                best = max(best, 2 + _clique(sorted(adjacent[i] & adjacent[j]), adjacent, need - 2))
                if best >= need:
                    return need, False
    return best, False


def count(groups, need) -> int:
    """The size of the largest set of `groups` (lists of claims) that are pairwise independent, searched up to `need`
    (so at most `need`): 0 for no group, 1 when none is independent of another. Past MAX_PAIRS the groups not yet
    compared count as not independent."""
    return _count(groups, need)[0]


_WHY = {"not_checked": "some of its sources were stored before this check was switched on, so they were not checked",
        "budget": "it has too many sources to compare them all",
        "error": "the check could not be completed",
        "not_supported": "its sources do not support it on their own"}


def shortfall(cluster, verdict, decision, *, need=0) -> tuple[str, str] | None:
    """Whether the requirement of k independent groups (k: the verdict's min_groups or `need`, the larger) is met for a
    consolidation verdict: None when it is, or when the verdict does not rest on a number of groups (an authority
    supports it: what the authority alone admits, this admits too); else (one of REASONS, a plain clause). `decision`:
    what evolution.cluster_verdict(decision=...) filled in (the authority and the supporting groups it counted). A
    verdict that is not "supported" is "not_supported"; any error is "error" (fail closed)."""
    if not isinstance(verdict, dict) or verdict.get("state") != "supported":
        return "not_supported", _WHY["not_supported"]
    if verdict.get("basis") != "corroboration":
        return None
    try:
        if not isinstance(decision, dict) or "supporting_ids" not in decision:
            raise TypeError("no decision")
        if decision.get("authority") is not None:
            return None
        k = max(int(verdict.get("min_groups") or 0), int(need or 0))
        by_id = {c.id: c for c in cluster.claims}
        groups = [[by_id[i] for i in ids] for ids in decision["supporting_ids"]]
        members = [c for g in groups for c in g]
        if any(MARK not in (c.flags or {}) for c in members):
            return "not_checked", _WHY["not_checked"]
        if any(mark(c) is None for c in members):
            raise TypeError("a damaged mark")
        found, stopped = _count(groups, k)
        found = min(found, int((verdict.get("independent_groups") or {}).get("supporting", 0) or 0))
    except Exception:           # noqa: BLE001 - fail closed: an error never meets the requirement
        return "error", _WHY["error"]
    if found >= k:
        return None
    if stopped:
        return "budget", _WHY["budget"]
    what = "no two of its sources are" if found <= 1 else f"only {found} of its sources are"
    return "no_evidence", f"{what} known to be independent of each other ({k} are needed)"
