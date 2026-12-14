"""The research side of foresight (PREDICTIVE spec 1.3 item 8, AM6, AM7): what the pages read so far say about
where a statement comes from, as relation words of foresight.relations.

Nothing here changes what counts as a source: claims.py's grouping, the verification state, the verdict and every
evidence rule stay as they are. This is a separate signal computed beside them, on copies of the pages' claims
(orchestrator._Run.page_claims / scored, the pipeline adaptive_depth reads while reading). It runs only when the
individual's foresight mode (foresight.config) is not `off`; with the mode off nothing here is called.

THE STATEMENT. Of the clusters the claims of the pages read so far form, the one supported by the most distinct pages
(ties: more independent groups, then the statement's text) is the statement under question. Its supporting pages are
the pages of its agreeing claims.

THE DOMAIN RULE (one page that supports the statement; sentences split at . ! ?):
- An OBSERVING sentence names a first-hand act of checking (tested, measured, counted, surveyed, inspected,
  photographed, recorded, weighed, timed, sampled, audited, "on site", "we/I <checked>", "our lab/test/samples/
  photographer/reporter/survey"), has no attributing form (below) and no negation (not, no, never, without, nor,
  cannot, n't), and shares at least SHARED_TERMS terms with the statement (a term: a lowercase word of four or more
  characters, or one holding a digit, that is not a stop word).
- An ATTRIBUTING sentence repeats someone's announcement: it has an announcement word (announce*, unveil*, launch*,
  introduc*, release, press release, statement, according to, spokesperson) or a reporting verb (said, says, told,
  added, wrote, states, claims, expects, describes, promises, made) whose subject is "the company/firm/maker/
  manufacturer" or a capitalised name (the announcing PARTY: its first word not a common sentence opening, lowercased,
  is the party's key).
- The page is `own` (the announcing party's own page) when its host's name contains a party key named on a page
  read: whatever it says of its own checks, it is not independent. Otherwise it is `observed` (it rests on its own
  observation) when it has an observing sentence, whatever else it quotes: a report that quotes a release AND adds
  its own measurement is independent. Otherwise it is `derived`
  when it has an attributing sentence or quotes (in double quotes, 20 characters or more) a sentence another page
  read also carries; otherwise `unattributed`.

THE CUES (relations words, for the statement):
- `common_origin`: at least two supporting pages are `own` or `derived`, they name at most one party, and no
  supporting page is `unattributed` (every supporting page either attributes the statement to the one announcement,
  is the announcer's page, or rests on its own observation);
- `independent_observation`: at least one supporting page is `observed`;
- `contradiction`: the statement's cluster holds a contradiction pair;
- `stale`: the newest dated supporting claim is older than the question's freshness class allows
  (temporal.is_stale; an undated statement is not called stale).
relations.cues derives `redundant_confirmation` (common_origin without independent_observation).

`accounts` is the number of `derived` supporting pages (the announcer's own page is the origin, not an account) and
`independent` the number of `observed` ones: the numbers the sentence states.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import re

from ..foresight import config as fconfig
from ..foresight import relations

SHARED_TERMS = 2
MIN_QUOTE = 20

_SENTENCE = re.compile(r"(?<=[.!?])[\"”']?\s+")
_TERM = re.compile(r"[a-z0-9][a-z0-9-]*")
_STOP = frozenset((
    "that this with from which have been were their there about into after before than they them each what when "
    "where while will would could should does said says also only just over under more most some such very true "
    "your ours ourselves itself").split())
_ATTRIBUTING = re.compile(
    r"\b(?:announc(?:e|es|ed|ing|ement|ements)|unveil(?:s|ed|ing)?|launch(?:es|ed|ing)?|introduc(?:es|ed|ing)"
    r"|press release|release|statement|according to|spokes(?:man|woman|person)"
    r"|(?:company|firm|maker|manufacturer)(?:'s)? (?:says|said|told|added|wrote|writes|states|stated|claims|claimed"
    r"|expects|expected|describes|described|promises|promised)"
    r"|(?:says|said|told|added|wrote|states|stated|claims|claimed)(?: [a-z]+){0,2} (?:the )?(?:company|firm|maker"
    r"|manufacturer))\b", re.IGNORECASE)
_NAME = r"([A-Z][A-Za-z0-9&-]*(?: [A-Z][A-Za-z0-9&-]*){0,3})"
_REPORTING = (r"(?:said|says|announced|announces|unveiled|unveils|launched|launches|introduced|introduces|added|told"
              r"|wrote|writes|states|stated|made|expects|promises)")
_NAMED = re.compile(_NAME + r" (?:today |this week |also )?" + _REPORTING + r"\b")
_ACCORDING = re.compile(r"\baccording to (?:the |a |an )?(?:announcement |statement |release |press release )?"
                        r"(?:by |from |of )?" + _NAME)
_OBSERVING = re.compile(
    r"\b(?:tested|measured|counted|surveyed|surveyor|inspected|photographed|recorded|weighed|timed|sampled|audited"
    r"|on site|our (?:own )?(?:test|tests|measurement|measurements|samples|lab|laboratory|photographer|reporter"
    r"|survey)|we (?:tested|measured|counted|weighed|timed|crossed|walked|checked|inspected|sampled)"
    r"|i (?:tested|measured|counted|weighed|timed|checked))\b", re.IGNORECASE)
_NEGATION = re.compile(r"\b(?:not|no|never|without|nor|cannot)\b|n't\b", re.IGNORECASE)
_QUOTE = re.compile(r"[\"“]([^\"“”]{%d,400})[\"”]" % MIN_QUOTE)
_OPENINGS = frozenset(("The", "A", "An", "In", "On", "At", "It", "Its", "This", "That", "These", "Those", "We", "I",
                       "Our", "He", "She", "They", "But", "And", "As", "When", "While", "Also", "Customers", "Pricing",
                       "Deliveries", "No", "New", "Each", "Twelve", "One", "Two", "Three", "Four", "Five", "Six"))
PAGE_CLASSES = ("observed", "own", "derived", "unattributed")


def terms(text: str) -> set:
    """The terms of a text: lowercase words of four or more characters, or holding a digit, minus stop words."""
    return {w for w in _TERM.findall((text or "").lower()) if (len(w) >= 4 or any(ch.isdigit() for ch in w))
            and w not in _STOP}


def sentences(text: str) -> list:
    return [s.strip() for s in _SENTENCE.split(text or "") if s.strip()]


def _party(name: str) -> str | None:
    words = name.split()
    while words and words[0] in _OPENINGS:
        words = words[1:]
    if not words:
        return None
    key = re.sub(r"[^a-z0-9]", "", words[0].lower())
    return key if len(key) >= 3 else None


def parties(text: str) -> set:
    """The keys of the parties a text names as the speaker of a report or the source of an announcement."""
    found = set()
    for pattern in (_NAMED, _ACCORDING):
        for m in pattern.finditer(text or ""):
            key = _party(m.group(1))
            if key:
                found.add(key)
    return found


def attributing(sentence: str) -> bool:
    """Whether a sentence repeats someone's announcement (module docstring)."""
    return bool(_ATTRIBUTING.search(sentence) or _NAMED.search(sentence) or _ACCORDING.search(sentence))


def observing(sentence: str, statement_terms: set) -> bool:
    """Whether a sentence names a first-hand check of the statement (module docstring)."""
    return bool(_OBSERVING.search(sentence)) and not attributing(sentence) and not _NEGATION.search(sentence) \
        and len(terms(sentence) & statement_terms) >= SHARED_TERMS


def _normal(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9]+", " ", (text or "").lower()).split())


def host_label(host: str) -> str:
    """The host's name without dots, hyphens or its last label ("kaldersystems" of www.kaldersystems.example)."""
    labels = [x for x in (host or "").lower().split(".") if x and x != "www"]
    return re.sub(r"[^a-z0-9]", "", "".join(labels[:-1] if len(labels) > 1 else labels))


def classify(text: str, host: str, statement_terms: set, party_keys, others=()) -> str:
    """The class of one supporting page (PAGE_CLASSES, module docstring). `party_keys`: the parties named on the pages
    read; `others`: the normalised texts of the other pages read (a quote one of them carries is shared)."""
    said = sentences(text)
    label = host_label(host)
    if any(k in label for k in party_keys):
        return "own"
    if any(observing(s, statement_terms) for s in said):
        return "observed"
    if any(attributing(s) for s in said):
        return "derived"
    quotes = [_normal(q) for q in _QUOTE.findall(text or "")]
    if any(q and len(q) >= MIN_QUOTE and q in other for q in quotes for other in others):
        return "derived"
    return "unattributed"


@dataclass(frozen=True)
class Situation:
    """What the pages read so far say about the statement: the cues, the class of each supporting page (url -> class,
    in reading order), the parties named, how many accounts are derived and how many pages rest on their own
    observation."""
    cues: relations.Cues = relations.Cues()
    classes: dict = field(default_factory=dict)
    parties: frozenset = frozenset()
    accounts: int = 0
    independent: int = 0
    statement: str = ""


def statement(scored):
    """The cluster supported by the most distinct pages (module docstring), or None."""
    def pages(c):
        agree = set(c.supporting)
        return {x.source_url for x in c.claims if x.id in agree}
    ranked = [c for c in scored if pages(c)]
    if not ranked:
        return None
    return sorted(ranked, key=lambda c: (-len(pages(c)), -c.independent_sources, c.statement))[0]


def situation(pages, scored, *, stale=None) -> Situation:
    """The situation of `pages` ([(Document, claims)] read so far, in reading order) given their claims clustered and
    scored (`scored`). `stale(newest_dated_time) -> bool` says whether the statement is out of date (None: never)."""
    st = statement(scored)
    if st is None:
        return Situation()
    agree = set(st.supporting)
    supporting = {x.source_url for x in st.claims if x.id in agree}
    statement_terms = terms(st.statement)
    docs = []
    for doc, _ in pages:
        keys = {doc.canonical_url, doc.final_url, doc.url}
        if keys & supporting:
            docs.append(doc)
    texts = {id(d): _normal(d.text) for d, _ in pages}
    named = set()
    for d in docs:
        named |= parties(d.text)
    classes, named_by_origin = {}, set()
    for d in docs:
        others = [t for k, t in texts.items() if k != id(d)]
        kind = classify(d.text, d.domain or _host(d.url), statement_terms, named, others)
        classes[d.canonical_url or d.url] = kind
        if kind in ("own", "derived"):
            named_by_origin |= parties(d.text)
    kinds = list(classes.values())
    origin = sum(k in ("own", "derived") for k in kinds)
    words = []
    if origin >= 2 and len(named_by_origin) <= 1 and "unattributed" not in kinds:
        words.append("common_origin")
    if "observed" in kinds:
        words.append("independent_observation")
    if st.contradicting:
        words.append("contradiction")
    dated = [x.published_at for x in st.claims if x.id in agree and x.published_at is not None]
    if stale is not None and dated and stale(max(dated)):
        words.append("stale")
    return Situation(relations.cues(*words), classes, frozenset(named_by_origin), kinds.count("derived"),
                     kinds.count("observed"), st.statement)


def _host(url: str) -> str:
    from urllib.parse import urlsplit
    return (urlsplit(url or "").hostname or "").lower()


# ---- the candidates not read yet ------------------------------------------------------------------------------------

SEEK = "seek_separating_observation"     # a candidate from another origin: it may separate the explanations
REPEAT = "repeat_acknowledgement"        # a candidate that looks like one more account of the announcement
UNKNOWN = "fresh_read"                   # a candidate whose search metadata says nothing of its origin
CANDIDATE_WORDS = (SEEK, REPEAT, UNKNOWN)


def candidate_origin(title: str, snippet: str, host: str, party_keys, read_hosts) -> str:
    """The derivation signal of a candidate not read yet, from its search metadata only (title, snippet, host):
    `same` when its host's name contains a party key named on the pages read, or is a host already read, or its title
    or snippet attributes (an attributing form of the module docstring); `other` when its title or snippet names a
    first-hand check (an observing word) without negation; `unknown` otherwise."""
    text = f"{title or ''}. {snippet or ''}"
    label = host_label(host)
    if any(k in label for k in party_keys) or (host or "").lower().removeprefix("www.") in read_hosts:
        return "same"
    if any(attributing(s) for s in sentences(text)):
        return "same"
    if _OBSERVING.search(text) and not _NEGATION.search(text):
        return "other"
    return "unknown"


_WORD_OF = {"same": REPEAT, "other": SEEK, "unknown": UNKNOWN}


def _digest16(url: str) -> str:
    import hashlib
    return hashlib.sha256(url.encode()).hexdigest()[:16]


# ---- the adapter a research run holds ---------------------------------------------------------------------------------

class Adapter:
    """One research run's view of foresight: the pages read so far, their situation, and one decision record per
    reading-order point (domain research, point `reading_order`, scope config.research_scope of the task's project).

    `before_read(picked, i, read)` runs when read() is about to take candidate i: it commits, before the page is
    read, what was known (the cues of the pages read so far, their source ids and the 16-hex digests of the unread
    candidates in order, the choice word of each unread candidate as the allowed alternatives, the pages left) and
    the prediction of the chosen candidate's word: SEEK and UNKNOWN predict that reading it adds an independent
    group (a page resting on its own observation), REPEAT that it adds none. `after_read(doc)` (record() calls it)
    resolves the pending decision when the page read is the chosen candidate: supported when the prediction held,
    contradicted when it did not, unknown when the page does not support the statement or is unattributed (outcome
    source `independent_check`: the page read, an external observation); observed effects `goal_unresolved` (no
    independent page supports the statement yet) and `contradiction_appeared`; the consequence is the goal left
    unresolved. A chosen candidate that was not read by the next decision point, or by the end of reading, resolves
    unknown with the outcome missing.

    THE REORDER. The trigger: the cues hold `redundant_confirmation` (common_origin without independent_observation),
    the next candidate is not a SEEK one and a later unread candidate is. Then the fixed rule of the part `instinct`
    ("prefer a candidate from another origin when all support shares one origin") wants the first such candidate
    moved to the front, with no learned support; without that part, the part `intuition` wants it only when the
    learned estimate supports it (`estimate()`); when the estimate abstains the static order stands. Mode `active`
    moves it (the order of the other candidates kept; no new search), saves the new order in the task's checkpoint
    (a resumed task reads in that order: `resumed`) and read() drops whatever was fetched ahead; the decision's
    chosen word is SEEK, its existing word the static next one, and when the learned estimate made the change its
    contribution names the version and associations read. Mode `shadow` records the would-be move (and, when the
    estimate would make it, a contribution in mode shadow) and changes nothing. `report(report)` writes the
    `foresight` entry of report["monitoring"] in modes shadow and active: the cues, the accounts and independent
    pages, the moves made or wanted, the decisions and the estimate.

    THE ESTIMATE (`estimate()`, read once when the run opens the adapter). From the adopted version (mode active; in
    mode shadow the shadow version, else the adopted one; mode observe reads nothing learned), the `order`
    association of relations.SHARED_ORDER_KEY in the `shared` scope: how often choosing the observation that
    separates the explanations settled a redundant confirmation, in every domain and scope. learn.py counts each
    such research record of this scope into that shared row as well as into the scope's own rows, so the two are
    not added (that would count this scope's records twice): the local rows (this scope's `order` associations whose
    cues hold redundant_confirmation and whose choice is SEEK, merged) stand in only when the shared row is absent.
    The counts are decayed to now and read as estimate.binary_estimate. The same scope's forecast for that choice
    pooled over all cues (the action-independent rate: the `order` association of the choice word alone, SEEK, in
    `shared`, or this scope's SEEK rows of every cue when the shared row is absent) is read the same way. The
    association SUPPORTS the move only when it does not abstain (support of at least five outcomes and a 90 %
    interval no wider than 0.5) AND its forecast is above the pooled forecast with 90 % intervals that do not
    overlap (a learned preference must beat what is known without the cue); otherwise the estimate abstains and the
    static order stands. A pooled rate that is absent is no baseline: the move is not supported."""

    def __init__(self, run, mode: str, parts: frozenset):
        self.run, self.mode, self.parts = run, mode, parts
        self.broken = None                    # the error's type name once the adapter failed: it does nothing more
        self.pages = []                       # [(Document, claims)] in reading order
        self.situation = Situation()
        self.pending = None                   # (decision id, canonical URL of the chosen candidate, its word, cues)
        self.decisions = 0
        self.reorders, self.would = [], []    # the moves made (active) and wanted (shadow)
        self.scope = fconfig.research_scope(run.db, run.project)
        for doc in list(run.documents):       # a resumed run's pages read before the interruption
            self._add(doc)
        self._update()
        self.learned = self.estimate()

    def _failed(self, exc) -> None:
        """Any defect of the adapter switches it off for the rest of the run (research goes on as with the mode off);
        the run's events record the error's type, best effort."""
        self.broken = type(exc).__name__
        try:
            self.run.event("error", {"stage": "foresight", "error": self.broken}, "reading")
        except Exception:     # noqa: BLE001 - a lost lease is seen by the run's own next write
            pass

    def _add(self, doc):
        self.pages.append((doc, self.run.page_claims(doc)))

    def _update(self):
        from . import temporal
        assessment = self.run.checkpoint.get("assessment") or {}
        freshness = assessment.get("freshness_class") or "stable"
        now = self.run.clock()

        def stale(newest):
            return temporal.is_stale(newest, freshness, now, ttl_overrides=self.run.ttl_overrides())[0]
        everything = [c for _, found in self.pages for c in found]
        self.situation = situation(self.pages, self.run.scored(everything) if everything else [], stale=stale)

    def estimate(self) -> dict | None:
        """The learned estimate for moving a candidate from another origin forward (class docstring, `learned`);
        None when nothing learned is read (mode observe, the part `intuition` off, or no version)."""
        if self.mode not in ("shadow", "active") or "intuition" not in self.parts:
            return None
        return learned(self.run.db, self.scope, self.mode, self.run.clock())

    # ---- what is read -----------------------------------------------------------------------------------------------
    def _sources(self) -> dict:
        """canonical URL -> source id of the pages this task recorded."""
        out = {}
        for entry in self.run.checkpoint.get("documents") or ():
            for key in ("canonical_url", "url", "final_url"):
                if entry.get(key) and entry.get("source_id"):
                    out[entry[key]] = int(entry["source_id"])
        return out

    def _words(self, picked, i, read) -> list:
        """[(index, canonical URL, word)] of the candidates from i on not read yet, in order."""
        from .extract import canonical_url
        hosts = {(_host(d.url) or "").removeprefix("www.") for d, _ in self.pages}
        out = []
        for j in range(i, len(picked)):
            r, _ = picked[j]
            try:
                key = canonical_url(r.url)
            except Exception:     # noqa: BLE001 - select() dropped these already; never a choice
                continue
            if key in read:
                continue
            origin = candidate_origin(r.title, r.snippet, _host(r.url), self.situation.parties, hosts)
            out.append((j, key, _WORD_OF[origin]))
        return out

    def _resolve_missing(self):
        if self.pending is not None:
            from ..foresight import store as fstore
            decision_id, self.pending = self.pending[0], None
            fstore.resolve(self.run.db, decision_id, resolution="unknown", source=relations.MISSING_SOURCE,
                           now=self.run.clock())

    def before_read(self, picked, i, read) -> bool:
        """The decision at reading-order point i (class docstring). `read`: the canonical URLs read already. Returns
        whether the order changed (it never does in modes observe and shadow)."""
        if self.broken:
            return False
        from . import state
        try:
            self._resolve_missing()
            unread = self._words(picked, i, read)
            if not unread or unread[0][0] != i:
                return False
            return self._decide(picked, i, unread)
        except state.LostLease:
            raise
        except Exception as exc:  # noqa: BLE001 - foresight never costs the task its reading
            self._failed(exc)
            return False

    def _decide(self, picked, i, unread) -> bool:
        from ..foresight import store as fstore
        existing = chosen = unread[0][2]
        target = next(((j, key) for j, key, w in unread[1:] if w == SEEK), None)
        trigger = "redundant_confirmation" in self.situation.cues and existing != SEEK and target is not None
        instinct = "instinct" in self.parts
        learned = self.learned
        by_learning = bool(learned and learned["supported"]) and not instinct
        want = trigger and (instinct or by_learning)
        allowed = {w for _, _, w in unread}
        scores, route, why, version, evidence = None, None, (), None, ()
        if learned is not None:
            found = learned["estimate"]
            version, evidence = learned["version"], learned["assoc"]
            why = ("no_estimate",) if found is None else (
                ("intuition_abstained",) if found.abstained else ("intuition_supported",))
            route = "intuition" if want and by_learning else "existing"
            if found is not None and SEEK in allowed:
                scores = {SEEK: found.forecast}
        moved = want and self.mode == "active"
        if moved:
            chosen = SEEK
        decision_id = self._commit(unread, existing, chosen, chosen_key=target[1] if moved else unread[0][1],
                                   scores=scores, route=route, why=why, version=version, evidence=evidence)
        if not want:
            return False
        r = picked[target[0]][0]
        record = {"after_pages": len(self.pages), "moved": r.url, "by": "learned" if by_learning else "instinct"}
        if by_learning:
            fstore.contribution(self.run.db, decision_id, version=version, assoc=evidence,
                                mode="product" if moved else "shadow", unlearned=existing)
        if not moved:
            self.would.append(record)
            return False
        picked.insert(i, picked.pop(target[0]))
        self.reorders.append(record)
        self._save_order(picked)
        return True

    def _save_order(self, picked) -> None:
        """The task's checkpoint keeps the order read() now follows, so a resumed task reads in it (`resumed`)."""
        from .extract import canonical_url
        order = []
        for r, _ in picked:
            try:
                order.append(canonical_url(r.url))
            except Exception:     # noqa: BLE001 - select() dropped these already
                continue
        self.run.save(selected=[{"url": r.url, "provider": r.provider, "api": api} for r, api in picked],
                      foresight={"order": order, "reorders": list(self.reorders)})

    def resumed(self, picked) -> list:
        """`picked` (select's static order) in the order a reorder of this task saved before it was interrupted, mode
        active only; the static order otherwise."""
        from .extract import canonical_url
        held = self.run.checkpoint.get("foresight") if self.mode == "active" and not self.broken else None
        if not isinstance(held, dict) or not isinstance(held.get("order"), list):
            return picked
        rank = {k: n for n, k in enumerate(held["order"]) if isinstance(k, str)}
        self.reorders = [x for x in held.get("reorders") or () if isinstance(x, dict)]

        def place(item):
            n, (r, _) = item
            try:
                return (rank.get(canonical_url(r.url), len(rank)), n)
            except Exception:     # noqa: BLE001 - kept where it stood
                return (len(rank), n)
        return [x for _, x in sorted(enumerate(picked), key=place)]

    def entry(self) -> dict:
        """The `foresight` entry of report["monitoring"] (class docstring): numbers and fixed words, and the URLs of
        the candidates moved or that would have been."""
        s, learned = self.situation, self.learned
        found = learned and learned["estimate"]
        out = {"mode": self.mode, "cues": list(s.cues.words), "accounts": s.accounts, "independent": s.independent,
               "pages": len(self.pages), "decisions": self.decisions, "reordered": list(self.reorders),
               "would_reorder": list(self.would),
                "estimate": None if not found else {
                    "forecast": round(found.forecast, 4), "support": round(found.support, 3),
                    "interval": [round(found.interval90[0], 4), round(found.interval90[1], 4)],
                    "abstain": list(found.abstain_reasons), "supported": learned["supported"]}}
        return out | {"text": sentence(out)}

    def report(self, report: dict) -> None:
        """Write the entry into report["monitoring"] (modes shadow and active; observe writes only the records)."""
        if self.broken or self.mode not in ("shadow", "active") or not isinstance(report, dict):
            return
        try:
            held = report.get("monitoring") if isinstance(report.get("monitoring"), dict) else {}
            report["monitoring"] = {**held, "foresight": self.entry()}
        except Exception as exc:   # noqa: BLE001 - foresight never costs the owner the answer
            self._failed(exc)

    def _commit(self, unread, existing, chosen, *, chosen_key, scores=None, route=None, why=(), version=None,
                evidence=()):
        import hashlib
        from ..foresight import store as fstore
        run, s = self.run, self.situation
        sources = self._sources()
        read_ids = []
        for d, _ in self.pages:
            sid = sources.get(d.canonical_url) or sources.get(d.url)
            if sid and sid not in read_ids:
                read_ids.append(sid)
        allowed = tuple(dict.fromkeys(w for _, _, w in unread))
        expected = () if chosen in (SEEK, UNKNOWN) or "independent_observation" in s.cues else ("goal_unresolved",)
        decision_id = fstore.commit(
            run.db, domain="research", scope=self.scope, point="reading_order", cues=s.cues, allowed=allowed,
            chosen=chosen, existing=existing, now=run.clock(), mode=self.mode, step=len(self.pages),
            budget_remaining=float(run.budget.max_pages - run.usage.pages), scores=scores, route=route, why=why,
            horizon=1, expected=expected, policy_version=version, evidence=evidence,
            goal_digest=hashlib.sha256((run.objective or "").encode()).hexdigest(),
            observations=[f"source:{sid}" for sid in read_ids] + [_digest16(key) for _, key, _ in unread],
            refs=[("task", str(run.id))] + [("source", str(sid)) for sid in read_ids])
        self.decisions += 1
        self.pending = (decision_id, chosen_key, chosen, s.cues)
        return decision_id

    def after_read(self, doc) -> None:
        """A page was recorded: its claims join the pages read, the situation is computed again, and the pending
        decision is resolved when this page is its chosen candidate."""
        if self.broken:
            return
        from . import state
        try:
            self._add(doc)
            self._update()
            if self.pending is not None and self.pending[1] in {doc.canonical_url, doc.url, doc.final_url}:
                self._resolve(doc)
        except state.LostLease:
            raise
        except Exception as exc:   # noqa: BLE001 - foresight never costs the task a page
            self._failed(exc)

    def _resolve(self, doc):
        from ..foresight import store as fstore
        decision_id, _, chosen, before = self.pending
        self.pending = None
        s = self.situation
        kind = s.classes.get(doc.canonical_url) or s.classes.get(doc.url)
        if kind in (None, "unattributed"):
            resolution = "unknown"
        elif chosen == REPEAT:
            resolution = "supported" if kind in ("own", "derived") else "contradicted"
        else:
            resolution = "supported" if kind == "observed" else "contradicted"
        unresolved = "independent_observation" not in s.cues
        observed = (["goal_unresolved"] if unresolved else []) + (
            ["contradiction_appeared"] if "contradiction" in s.cues and "contradiction" not in before else [])
        fstore.resolve(self.run.db, decision_id, resolution=resolution, source="independent_check",
                       now=self.run.clock(), attribution="poor_strategy" if resolution == "contradicted" else "none",
                       observed=observed, unresolved=unresolved)

    def close(self) -> None:
        """Reading ended: a decision whose candidate was not read resolves unknown, its outcome missing."""
        if self.broken:
            return
        try:
            self._resolve_missing()
        except Exception as exc:   # noqa: BLE001 - foresight never costs the task anything
            self._failed(exc)


def learned(db, scope: str, mode: str, now: float) -> dict | None:
    """The learned estimate of Adapter's THE ESTIMATE for a research scope: {"version", "assoc" (ids read),
    "estimate" (an estimate.Estimate, None when nothing is held), "supported"}; None when the mode's version does
    not exist (mode active: the adopted one; shadow: the shadow one, else the adopted one)."""
    from functools import reduce
    from ..foresight import store as fstore
    from ..foresight.estimate import Table, binary_estimate, merge
    version = fstore.current(db, "adopted") if mode == "active" else (
        fstore.current(db, "shadow") or fstore.current(db, "adopted"))
    if version is None:
        return None
    shared = fstore.assoc_row(db, version, relations.SHARED_SCOPE, "order", relations.SHARED_ORDER_KEY)
    rows = [shared] if shared is not None and shared["state"] == "active" else []
    pooled = []
    if rows:
        every = fstore.assoc_row(db, version, relations.SHARED_SCOPE, "order", relations.SHARED_POOLED_KEY)
        pooled = [every] if every is not None and every["state"] == "active" else []
    else:
        for a in fstore.assoc_rows(db, version, scope=scope, kind="order"):
            cues, choice = relations.parse_key(a["key"])
            if choice == SEEK:
                pooled.append(a)
                if "redundant_confirmation" in cues:
                    rows.append(a)
    if not rows:
        return {"version": version, "assoc": (), "estimate": None, "supported": False}

    def read(held, name):
        table = Table()
        table.load(name, reduce(merge, [fstore.cell_of(a) for a in held]))
        return binary_estimate(table.cell(name, now), now)
    found = read(rows, relations.SHARED_ORDER_KEY)
    base = read(pooled, relations.SHARED_POOLED_KEY) if pooled else None
    # beats what is known without the cue: its forecast above the pooled one, the 90 % intervals apart
    beats = base is not None and found.interval90[0] > base.interval90[1]
    return {"version": version, "assoc": tuple(a["id"] for a in rows), "estimate": found, "pooled": base,
            "supported": not found.abstained and beats}


# ---- the sentence -----------------------------------------------------------------------------------------------------

_NUMBERS = ("no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")


def _number(n: int) -> str:
    return _NUMBERS[n] if 0 <= n < len(_NUMBERS) else str(n)


def _cap(text: str) -> str:
    return text[:1].upper() + text[1:]


def sentence(entry) -> str | None:
    """What the owner is told, from the record (a report's `foresight` entry) only, or None: when the supporting
    pages trace to one announcement (common_origin) and at least one account derived from it was read. N is the
    number of derived accounts read (the announcer's own page is the origin, not an account). Nothing is said about
    whether the statement is true, only what was checked and what is still missing."""
    if not isinstance(entry, dict) or "common_origin" not in (entry.get("cues") or ()):
        return None
    accounts, independent = entry.get("accounts"), entry.get("independent")
    if not isinstance(accounts, int) or not isinstance(independent, int) or accounts < 1 or independent < 0:
        return None
    if independent == 0:
        lead = "The one account traces" if accounts == 1 else f"All {_number(accounts)} accounts trace"
        return f"{lead} back to one announcement. Independent confirmation is still missing."
    lead = "One account traces" if accounts == 1 else f"{_cap(_number(accounts))} accounts trace"
    found = "One account reports its own check." if independent == 1 else \
        f"{_cap(_number(independent))} accounts report their own checks."
    return f"{lead} back to one announcement. {found}"


def brief(entry) -> str | None:
    """The one short spoken sentence: only while independent confirmation is missing."""
    text = sentence(entry)
    if text is None or entry.get("independent"):
        return None
    return "Careful: these accounts all trace back to one announcement."


def caution(report) -> dict | None:
    """The sentence where cautions are shown (caution.for_report), for a report written in mode active: {"text",
    "brief"}, rebuilt from the report's own record; None otherwise (mode shadow keeps it in the monitoring entry)."""
    entry = ((report or {}).get("monitoring") or {}).get("foresight") if isinstance(report, dict) else None
    if not isinstance(entry, dict) or entry.get("mode") != "active":
        return None
    text = sentence(entry)
    return None if text is None else {"text": text, "brief": brief(entry)}


def open(run):    # noqa: A001 - the adapter's one entry point, read as foresee.open(run)
    """The run's adapter, or None when the individual's foresight mode is off (or the mode cannot be read: off)."""
    try:
        mode, parts = fconfig.settings(run.db)
        if mode == "off":
            return None
        return Adapter(run, mode, parts)
    except Exception:          # noqa: BLE001 - foresight never costs a research task anything: it stays off
        return None
