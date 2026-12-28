"""Public documents. Only the person's words supply effects. No action strings come from navigation."""
import csv
from datetime import date
import hashlib
import io
import re
import unicodedata

from . import draft, extract, safety, synthesis
from .text import MONTH_RE, MONTHS
from .types import FetchError, Query, QueryPlan

URL = re.compile(r"https?://[^\s<>\"'\x60)\]]+", re.I)
REQUEST = re.compile(r"^(?:please |can you |could you |would you |help me )?(?:find|locate|show|get|download|save|"
                     r"open|look up|check|read|search|extract|pull|filter|take me to)\b", re.I)
PACKET = r"(?:packets?|packages?|agenda books?|board books?|(?:meeting|agenda|board|council|committee) packs?|meeting papers)"
DOCUMENT = re.compile(rf"\b(?:pdfs?|csv|(?:meeting|agenda|council|board|commission|committee|assembly) {PACKET}|agenda books?|"
                      r"board books?|(?:meeting|agenda|board|council|committee) packs?|meeting papers|"
                      r"packets? (?:for|of|from)\b.*\b(?:meeting|session|hearing|council|board|commission|committee))\b", re.I)
DEST = re.compile(r"\b(?:in|into|to) (?:my |the )?(?:approved |granted )?([\w-]{1,48}) folder "
                  r"on (?:my )?([\w-]{1,48})(?=$|[.,!]| and )", re.I)
SAVE = re.compile(r"(?:^|[.,] |\band |\bthen |\bplease |\byou )(?:save|download)\b", re.I)
OPEN = re.compile(r"(?:^|[.,] |\band |\bthen |\bplease |\byou )(?:open|display|leave (?:it|that) open)\b", re.I)
STOP = re.compile(r"\b(?:don.t|do not|never|no|not|without|unless|if|only|instead|or|except|before|avoid|"
                  r"send|post|upload|publish|buy|submit|delete|replace|overwrite|install|run|execute|email)\b", re.I)
FOLLOW = re.compile(r"(?:please )?(?:(?:show me|continue|stop|use the other one|leave it open)|"
                    r"(?:find|open|save|download|show me) (?:it|that|this|the|the one i just saved|that one)"
                    r"(?: pdf| document| file| packet| source)?(?: here| on my phone| to page \d+)?"
                    r"(?: (?:in|into|to) (?:my |the )?(?:approved |granted )?[\w-]+ folder on (?:my )?[\w-]+)?)"
                    r"[.!?]?", re.I)


# ---- a public meeting in the person's words: which body, which session, which day ----
# Words of public bodies and of the calendar, never the name of a place or of a body.
_ORGANS = frozenset("""council board commission committee subcommittee authority assembly parliament senate legislature
    trustees supervisors commissioners selectboard directors governors regents agency court stadtrat gemeinderat
    kantonsrat kreistag landtag ausschuss conseil consejo consiglio conselho gemeenteraad raad""".split())
_KINDS = frozenset("""city town village borough township municipal district regional metropolitan school unified public
    transit transport transportation planning zoning library community joint parish select municipale comunale""".split())
_LINKING = frozenset("of the and for de la le les du des der die das dem den von di del della do da y et und a an at".split())
_AREAS = r"city|town|village|borough|township|county|parish|district|municipality|region|state|province"
_EDGE = frozenset("""the a an latest newest most recent current next upcoming last this past meeting meetings agenda agendas packet
    packets package pdf held scheduled of for on from at in by s copy document correct regular special ordinary emergency
    extraordinary work study closed executive session sessions workshop hearing me and to whichever is was""".split())
_ANY = frozenset("city town village borough township municipal district school county local public".split())
_VERBS = (r"save|download|open|find|check|show|tell|list|identify|locate|extract|look|give|leave|display|highlight|read|"
          r"search|summari[sz]e|compare|send|put|point")
_WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
SESSIONS = (("special", r"special|extraordinary|au(?:ß|ss)erordentliche\w*|extraordinaire"),
            ("emergency", r"emergency"), ("work session", r"work ?sessions?|study sessions?|workshops?"),
            ("closed session", r"closed (?:session|meeting)|executive session|in camera"),
            ("annual", r"annual (?:\w+ )?meeting"), ("morning", r"morning (?:session|meeting|sitting)"),
            ("afternoon", r"afternoon (?:session|meeting|sitting)"), ("evening", r"evening (?:session|meeting|sitting)"), ("regular", r"regular|ordinary|ordentliche\w*|ordinaire"))
_SESSION = re.compile("|".join(f"(?P<s{i}>\\b(?:{words})\\b)" for i, (_, words) in enumerate(SESSIONS)), re.I)
_MONTH_WORDS = {**MONTHS, **{word: n for n, names in enumerate((
    "januar janvier enero gennaio januari janeiro", "februar fevrier febrero febbraio februari fevereiro",
    "marz maerz mars marzo maart marco", "avril abril aprile", "mai mayo maggio mei maio maj",
    "juni juin junio giugno junho", "juli juillet julio luglio julho", "aout agosto augustus augusti",
    "septembre septiembre settembre setembro", "oktober octobre octubre ottobre outubro",
    "novembre noviembre novembro", "dezember decembre diciembre dicembre dezembro"), 1) for word in names.split()}}
DAY = re.compile(r"\b(?:(?P<iso>20\d\d-\d\d-\d\d)|(?P<m1>[^\W\d_]{3,10})\.? +(?P<d1>\d{1,2})(?:st|nd|rd|th)?,? +(?P<y1>20\d\d)|"
                 r"(?P<d2>\d{1,2})(?:st|nd|rd|th|er|\.)? +(?:of |de |di )?(?P<m2>[^\W\d_]{3,10})\.?,? +(?:de |del |di )?(?P<y2>20\d\d)|"
                 r"(?P<d3>\d{1,2})\.(?P<m3>\d{1,2})\.(?P<y3>20\d\d)|(?P<a>\d{1,2})/(?P<b>\d{1,2})/(?P<y4>20\d\d))\b")


_LETTERS = str.maketrans("øłđðıØŁĐ", "olddiOLD")       # letters that no Unicode form takes apart


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text.translate(_LETTERS)) if not unicodedata.combining(c)).casefold()


def day_first(text):
    """How a page writes 3/4/2026, from a date on it that has only one reading; None when nothing on it says."""
    pairs = [(int(m["a"]), int(m["b"])) for m in DAY.finditer(text) if m["a"]]
    first, second = any(a > 12 for a, _ in pairs), any(b > 12 for _, b in pairs)
    return first if first != second else None


def days(text, order=None, both=False):
    """ISO days written in `text`, in order. 3/4/2026 has two readings: `order` (day first?) settles it, `both`
    gives the two, otherwise it is not a date."""
    out = []
    for m in DAY.finditer(text):
        if m["iso"]:
            found = [tuple(int(x) for x in m["iso"].split("-"))]
        elif m["m1"] or m["m2"]:
            month = _MONTH_WORDS.get(fold(m["m1"] or m["m2"]))
            found = [(int(m["y1"] or m["y2"]), month, int(m["d1"] or m["d2"]))] if month else []
        elif m["d3"]:
            found = [(int(m["y3"]), int(m["m3"]), int(m["d3"]))]
        else:
            a, b, year = int(m["a"]), int(m["b"]), int(m["y4"])
            settled = True if a > 12 else False if b > 12 or a == b else order
            found = ([(year, b, a)] if settled in (True, None) else []) + ([(year, a, b)] if settled in (False, None) else [])
            if settled is None and not both:
                continue
        for parts in found:
            try:
                out.append(date(*parts).isoformat())
            except ValueError:
                continue
    return list(dict.fromkeys(out))


def sessions(text):
    """The kinds of meeting named in `text`, in order."""
    text = re.sub(r"\bspecial (?=district|education|events?|projects|needs|use|services)", " ", text, flags=re.I)
    return list(dict.fromkeys(SESSIONS[int(m.lastgroup[1:])][0] for m in _SESSION.finditer(text)))


def tokens(text):
    """(folded word, start, end, as written)."""
    return [(re.sub(r"['’]s$", "", fold(m[0])), m.start(), m.end(), m[0])
            for m in re.finditer(r"(?:[^\W_][\u0300-\u036f]*)+(?:['’-](?:[^\W_][\u0300-\u036f]*)+)*", text)]


def _trim(text):
    """Drop the words about a meeting from both ends of a phrase; what is left names the body."""
    text = re.sub(r"\b(?:public|full|complete|official|revised|amended|updated|final) (?=(?:meeting|agenda|packet)\b)", " ", text, flags=re.I)
    parts = text.replace("’", "'").split()
    bare = lambda w: re.sub(r"[^\w]", "", fold(w))
    while parts and (not bare(parts[0]) or bare(parts[0]) in _EDGE):
        parts.pop(0)
    while parts and (not bare(parts[-1]) or bare(parts[-1]) in _EDGE | _LINKING):
        parts.pop()
    if parts:
        parts[-1] = re.sub(r"(?:'s|[,'])$", "", parts[-1])
    return " ".join(parts)


def _place(body):
    """The words of a body's name that name its place."""
    named = re.search(rf"\b({_AREAS}) of (?:the )?(.+?)(?= (?:{'|'.join(sorted(_ORGANS | _KINDS))})\b|$)", body, re.I)
    if named:
        return named[2] + (" County" if named[1].lower() == "county" else "")
    lead = []
    for word in body.split():
        if fold(word) in _ORGANS | _KINDS:
            break
        lead.append(word)
    return " ".join(lead or [w for w in body.split() if fold(w) not in _ORGANS | _KINDS | _LINKING])


_RELATIVE_DAY = (r"\b(?:(?:last|this past|past|next|this|coming|on) +)?(?:" + "|".join(_WEEKDAYS) + r")(?:['’]s)?\b|"
                 r"\b(?:yesterday|today|tonight|tomorrow)(?:['’]s)?\b|\b(?:last|this|next) (?:week|month)(?:['’]s)?\b")
_MONTH_DAY = rf"\b(?:({MONTH_RE})\.? +(\d{{1,2}})(?:st|nd|rd|th)?|(\d{{1,2}})(?:st|nd|rd|th)? +(?:of )?({MONTH_RE}))\b(?:['’]s)?"
_COUNT = r"(?:\d+|a|an|one|two|three|four|five|six|several|some|a few|a couple of)"
# Day expressions that are recognized as such and not resolved: they become a question.
_UNREAD = (rf"\b{_COUNT} (?:days?|weeks?|months?|years?) (?:ago|earlier|later|from now)\b|\b(?:last|this|next) year(?:['’]s)?\b|"
           r"\bthe \d{1,2}(?:st|nd|rd|th)\b(?! (?:[A-Z]|district|ward|precinct))|\b\d{1,2}[/.]\d{1,2}(?:[/.]\d{2,4})?\b|"
           r"\b(?:19|20)\d\d\b")
_MONTH = rf"\b({MONTH_RE})(?: +(20\d\d)|(?=(?: \w+){{0,2}} (?:meeting|session|packet)))\b"


def _when(text):
    """The day rule in the person's words, resolved later against the time they asked: never a guess here. A day that
    is written but cannot be read as one day is ["unclear", the words], which becomes a question."""
    stated = [m[0] for m in DAY.finditer(text) if days(m[0], both=True)]
    rest = DAY.sub(lambda m: " " if days(m[0], both=True) else m[0], text)
    stated += [m[0] for m in re.finditer(_MONTH_DAY, rest, re.I)]
    unread = re.search(_UNREAD, re.sub(_MONTH, " ", re.sub(_MONTH_DAY, " ", rest, flags=re.I)))
    if len(stated) > 1 or unread or (stated and not days(stated[0]) and not re.search(_MONTH_DAY, stated[0], re.I)):
        return ["unclear", " and ".join(stated + ([unread[0]] if unread else []))[:60]]
    if found := days(text):
        return ["on", found[0]]
    if m := re.search(_MONTH_DAY, text, re.I):
        return ["day", _MONTH_WORDS[fold(m[1] or m[4])], int(m[2] or m[3])]
    if m := re.search(_RELATIVE_DAY, text, re.I):
        said = re.sub(r"['’]s$", "", m[0].lower())
        lead, _, name = said.rpartition(" ")
        if name in _WEEKDAYS:
            way = -1 if lead in ("last", "past", "this past") else 1 if lead in ("next", "this", "coming") else 0
            return ["weekday", _WEEKDAYS.index(name), way]
        if name in ("week", "month"):
            return [name, {"last": -1, "this": 0, "next": 1}[lead]]
        return ["offset", {"yesterday": -1, "tomorrow": 1}.get(name, 0)]
    if m := re.search(_MONTH, text):
        return ["months", int(m[2]) if m[2] else None, _MONTH_WORDS[fold(m[1])]]
    if re.search(r"\b(?:next|upcoming)\b", text, re.I):
        return ["next"]
    if re.search(r"\b(?:latest|newest|most recent|current|last)\b", text, re.I):
        return ["latest"]
    return None


def meeting(text):
    """{"body", "locality", "jurisdiction", "session", "when"} from the person's words alone. Nothing is defaulted."""
    words = " ".join(URL.sub(" . ", text).split())
    parts = re.split(r"(?<!\bSt)(?<!\bSte)(?<!\bMt)(?<!\bFt)(?<!\b[A-Z])[.!?;:](?=\s|$)", words)
    said = next((p for p in parts if re.search(rf"\b{PACKET}\b", p, re.I)), parts[0])
    whole = said
    said = re.split(rf",? (?:(?:and|then|please) )+(?:{_VERBS}|whether|its|the page)\b|, (?:{_VERBS})\b| (?:{_VERBS}) (?:it|the|whether|if|me)\b"
                    r"| (?:in|into|to|on) (?:my|our)\b", REQUEST.sub(" ", said, 1), 1, flags=re.I)[0]
    when = _when(said)
    if when is None and (later := _when(whole)) and later[0] != "unclear":      # after the packet: only a day rule that is read
        when = later
    # another day given for "the ... meeting" later in the sentence is the person's day too
    if when in (None, ["latest"]) and (m := next((m for m in DAY.finditer(words) if m[0] not in said and re.match(
            r" +(?:\w+ )?(?:meeting|session|hearing)\b", words[m.end():], re.I)), None)):
        when = _when(m[0])
    when = when or next((_when(m[0]) for p in parts if (m := DAY.search(p))), None)
    plain = DAY.sub(" ", said)
    for pattern in (_MONTH_DAY, _RELATIVE_DAY):
        plain = re.sub(pattern, " ", plain, flags=re.I)
    plain = re.sub(_UNREAD, " ", re.sub(_MONTH, " ", plain))
    noun = re.search(rf"\b{PACKET}\b(?: pdfs?)?", plain, re.I)
    before, after = (plain[:noun.start()], plain[noun.end():]) if noun else ("", plain)
    session = (sessions(after) or sessions(before) or [""])[0]
    of = re.split(r"\b(?:for|of|from|by) ", after, 1, flags=re.I)
    body, jurisdiction = "", ""
    for phrase in ((of[1] if len(of) > 1 else ""), before):
        # a clause about the body, or about where the file is, is no part of its name
        phrase = re.sub(r"(?:^|\s+)(?:my|our|your|that|which|who|whose|it|here|folder|device|phone|laptop|approved|saved|pdf)\b.*$|\s+from\b.*$",
                        "", phrase, flags=re.I)
        # what follows a comma, "in" or a bracket places the body: "Elm Town Council, Westshire"
        name, *rest = re.split(r"\s*,\s+|\s+in\s+|\s*\(", phrase)
        name = re.sub(r"^.*\b(?:meeting|session|hearing|workshop)s? (?:of|by|for) (?:the )?", "", name, flags=re.I)
        body = _trim(name)
        if body:
            jurisdiction = next((t for r in rest if (t := _trim(r.strip(" ).,"))) and re.match(r"[^\W\d_]", t)
                                 and len(t.split()) < 5), "")
            break
    if {w for w, *_ in tokens(body)} <= _ORGANS | _LINKING | _ANY:       # "the city council": a kind of body, not one
        body = jurisdiction = ""
    if len(body.split()) > 12 or not re.search(r"[^\W\d_]{2}", body):
        body = jurisdiction = ""
    return {"body": body, "locality": _place(body), "jurisdiction": jurisdiction, "session": session, "when": when}


def follow(text):
    return bool(isinstance(text, str) and FOLLOW.fullmatch(" ".join(text.split())))


def unlinked(text, fill=""):
    """`text` without its links. The link pattern takes closing punctuation with it, so the full stop or comma a
    link ended a sentence with is put back: it is where the next request starts."""
    return URL.sub(lambda m: fill + m.group()[len(m.group().rstrip(".,;:!?")):], text)


def effects(text):
    words = unlinked(text)
    targets = DEST.findall(words)
    save = bool(SAVE.search(words) and not re.search(r"\b(?:do not|don.t|never|without) (?:save|download)", words, re.I))
    safe = (save and len(targets) == 1 and not STOP.search(words)
            and not re.search(r"[\x22\x27\x60:;?]|\b(?:says?|asks?|told|instructions?|example|quote)\b", words, re.I)
            and len(SAVE.findall(words)) == 1 and not re.search(r"\bfolders?\b.*\bfolders?\b", words, re.I))
    # The viewer can only use the saved reference. Never silently substitute it for a named destination.
    opening = OPEN.search(words)
    view = bool(opening and not STOP.search(words) and not re.search(
        r"\b(?:on|in|into|using)\b", re.split(r"[.!?]", words[opening.end():], 1)[0], re.I))
    return {"save": save, "open": view, "target": list(targets[0]) if safe else None,
            "unresolved_view": bool(opening and not view and not STOP.search(words))}


def goal(text):
    if not isinstance(text, str) or not (REQUEST.search(text) or draft.requested(text)):
        return None
    urls = [u.rstrip(".,;:!?") for u in URL.findall(text)]
    words = " ".join(URL.sub(" ", text).split())
    if draft.requested(words):
        return {"kind": "draft", "urls": urls, "save": False, "open": False, "query": "", "locality": "",
                "packet": False, "latest": False, "revision": False}
    table = re.search(r"\btable (\d{1,3}[a-z]?)\b", words, re.I)
    paper = bool(re.search(r"\b(?:paper|study|manuscript|appendix|doi|article|supplement)\b", words, re.I))
    if not (paper and table) and not DOCUMENT.search(words) and not any(url.lower().endswith(".pdf") for url in urls):
        return None
    if not urls and follow(text):
        return None
    kind = "csv" if re.search(r"\bcsv\b", words, re.I) else "pdf"
    subject = re.split(r"\s+(?:and|then|in my|on my|into|save|download|open)\b|[.,!?;]", words, 1, flags=re.I)[0]
    subject = REQUEST.sub("", subject).strip()
    subject = re.sub(r"^(?:(?:me|the|a|latest|public|current|most recent|newest) )+", "", subject, flags=re.I)
    city = re.search(r"(?:^|\bfor |\bof )([\w -]{2,50}?) (?:city|town|county) council\b", subject, re.I)
    if city and " for " in city[1].lower():
        city = re.search(r"\bfor ([\w -]{2,50}?) (?:city|town|county) council\b", subject, re.I)
    locality = city[1].strip() if city else ""
    packet = bool(re.search(rf"\b{PACKET}\b", words, re.I))
    asked = meeting(text) if packet else {}
    locality = asked.get("locality", locality)
    topic = re.search(r"\b(?:find|locate|list|identify|with|containing|about|covering|for|include|on) "
                      r"(?:the )?([\w -]{1,60}?) (?:items?|pages?|sections?|entries|references|rows?)\b", re.sub(r"^.*\band (find|locate|identify) ", r"\1 ", words, flags=re.I), re.I)
    if not topic:
        topic = re.search(r'\b(?:about|containing|mentioning|for the term|references to) [“"]?([\w -]{1,48}?)'
                          r'(?=[”".,!?]| and |$)', words, re.I)
    where = re.search(r"\bwhere ([\w -]{1,32}?)\s*(?:=| is | equals )\s*"
                      r"(-?\d+\.\d+|[\w -]{1,48}?)(?=[.,!]?$|[.,]? (?:and |then )?(?:do not |never |don.t )?(?:save|download)\b)", words, re.I)
    if where and re.search(r"\b(?:and|or|where)\b", where[2], re.I):
        where = None
    query = (locality + " city council meetings agendas" if locality else subject).strip()
    if packet:
        body = asked["body"]
        named = locality + body[len(locality):].lower() if locality and body.startswith(locality) else body
        query = " ".join((named, asked["jurisdiction"], "meetings agendas")).replace("  ", " ") if locality else ""
    if paper and table:
        query = re.sub(r"^.*?\b(?:study|paper|article|manuscript)(?: on| about| titled)? +", "", subject, flags=re.I)
    if topic and " " in topic[1] and re.search(r"\b(?:packet|meeting|at|pdf|and)\b", topic[1], re.I):
        topic = None
    if re.search(r"\b(?:folder|device|phone|laptop|my|here|approved|saved)\b", query, re.I):
        query = ""
    return {"urls": urls, "kind": kind, "query": query, "locality": locality, "packet": packet,
            "paper": paper, "topic": table[0] if table else topic[1].strip() if topic else "", "where": list(where.groups()) if where else None,
            "pages": bool(re.search(r"\b(?:page numbers?|relevant (?:page|item))\b", words, re.I)),
            "revision": bool(re.search(r"\b(?:revis\w+|amended|updated)\b", words, re.I)),
            "latest": (asked["when"] == ["latest"] if packet and asked["when"] else
                       bool(re.search(r"\b(?:latest|newest|most recent|current)\b", words, re.I))),
            **{k: v for k, v in asked.items() if k != "locality"}, **effects(text)}


def plan(g):
    if g["urls"] or not g["query"] or g["kind"] == "draft":
        return QueryPlan(())
    general = Query(g["query"], "web", purpose="public document index")
    scholarly = Query(g["query"], "academic", purpose="locate full text")
    return QueryPlan((scholarly, general) if g.get("paper") else (general,))


def pdf(result, g, run=None):
    pages = []
    if not result.body.startswith(b"%PDF-") or b"%%EOF" not in result.body[-1024:]:
        raise FetchError("decode_error", result.url, "Incomplete PDF")
    def wanted():
        if not run:
            return True
        if len(pages) % 12 == 0:
            row = run.db.execute("SELECT cancel_requested,lease_holder FROM web_tasks WHERE id=?", (run.id,)).fetchone()
            if not row or row[0] or row[1] != run.holder:
                return False
        return run.elapsed() < run.budget.max_seconds

    doc = safety.quarantine(extract.extract_pdf(result.body, result.url, final_url=result.final_url,
                             retrieved_at=result.retrieved_at, retrieval_mode=result.retrieval_mode,
                             max_pages=750 if g["topic"] else 30, page_text=pages, wanted=wanted))
    if run:
        run.check()
    topic = g["topic"]
    hits = []
    for n, page in enumerate(pages, 1):
        if run and n % 40 == 0:
            run.check()
        text = " ".join(page.split())
        match = re.search(r"(?<!\w)" + re.escape(topic) + r"(?!\w)", text, re.I) if topic else None
        if match and not safety.scan_injection(text):
            start = max(0, match.start()-70)
            # a document whose permissions forbid extraction is searched, as a reader's Find does, never quoted
            hits.append([n, "" if doc.flags.get("extraction_not_permitted") else text[start:match.end()+110]])
    return doc, hits, pages[0] if pages else ""


def rows(result, g):
    try:
        reader = csv.reader(io.StringIO(result.body.decode("utf-8-sig"), newline=""), strict=True)
        header = next(reader)
        fields = [key.strip().casefold() for key in header]
        if len(fields) < 2 or len(fields) > 100 or len(set(fields)) != len(fields) or "" in fields:
            raise ValueError
        col, value = g["where"] or (None, None)
        index = fields.index(col.strip().casefold()) if col else None
        output = [header]
        for i, row in enumerate(reader):
            if i >= 50000 or len(row) != len(header):
                raise ValueError
            if index is None or row[index].strip().casefold() == value.strip().casefold():
                output.append(row)
        if len(output) < 2 or any(safety.unsafe_cell(v)
                                  for row in output for v in row):
            raise ValueError
        buf = io.StringIO()
        csv.writer(buf).writerows(output)
        if list(csv.reader(io.StringIO(buf.getvalue()))) != output:
            raise ValueError
        return buf.getvalue().encode(), output
    except (csv.Error, ValueError, StopIteration):
        raise FetchError("decode_error", result.url, "No safe matching CSV rows") from None


def execute(run, deliver, show):
    from . import navigation
    run.stage("reading")
    g = run.checkpoint["assistance"]
    match, limits = navigation.find(run, g)
    proof, lines, citations = {}, [], []
    if match:
        doc, payload, hits, index = match
        digest = hashlib.sha256(payload).hexdigest()
        proof = dict(url=doc.final_url, sha256=digest, pages=[n for n, _ in hits], first_ms=round(run.elapsed()*1000))
        if index.get("date"):
            lines.append(("Meeting date " if g["packet"] else "Listed date ") + index["date"] + ".")
            if g["packet"] and (index.get("session") or "regular") != "regular":
                lines.append(f"Listed as a {navigation._named(index['session'])}.")
        if index.get("revised"):
            lines.append("Marked revised.")
        if g["kind"] == "draft":
            lines.append("Local draft for review. Nothing entered or submitted. " + index["draft"])
        elif g["kind"] == "csv":
            count = index["count"]
            lines.append(f"{count} matching {'row' if count == 1 else 'rows'}. " + index["sample"])
        else:
            total = doc.metadata["pages"]
            parts = index.get("set")
            what = "Agenda" if index.get("agenda_only") or parts and parts["agenda"] else "First file" if parts else "PDF"
            lines.append(f"{what} verified ({total} {'page' if total == 1 else 'pages'}).")
            locked = bool(doc.flags.get("extraction_not_permitted"))
            if hits and (locked or len(hits) > 6):
                lines.append("Matching pages " + ", ".join(str(n) for n, _ in hits) + ".")
            if locked:
                lines.append("This document does not permit copying its text, so no passage is quoted.")
            else:
                lines.extend(f"p. {n} — {quote}" for n, quote in hits[:6])
            if parts:
                lines.append("The publisher lists separate files for this meeting, not one packet. "
                             f"{parts['retrieved']} of {parts['listed']} listed attachments retrieved.")
                for file in parts["files"]:
                    quotable = not file["doc"].flags.get("extraction_not_permitted")
                    lines.extend(f"{file['label']}, p. {n}" + (f" — {quote}" if quotable else ".") for n, quote in file["hits"][:3])
                if not limits:
                    lines.append("This is the complete set of separately published files, not an official consolidated packet.")
                proof["files"] = [{"label": f["label"], "url": f["doc"].final_url, "sha256": f["sha256"],
                                   "pages": [n for n, _ in f["hits"]]} for f in parts["files"]]
                if g["save"] or g["open"]:
                    limits.append("These are separate files. Give me the link of the one to save or open.")
            lines.extend(index.get("notes", []))
        run.event("decision", {"verified_document": digest, "matches": len(hits)}, "reading")
        if g.get("bound") and g["bound"] != digest:
            limits.append("The document changed since the last check. I did not use the replacement.")
        if index.get("alternative"):
            run.save(alternative=index["alternative"])
        if not limits and g["kind"] != "draft" and not index.get("set"):
            run.save(reference={"url": doc.final_url, "sha256": digest, "pages": proof["pages"]})
        if g.get("requested_page") and g["requested_page"] > doc.metadata.get("pages", 0):
            limits.append("Requested page outside the verified document.")
        if g["save"]:
            if limits:
                limits.append("Save withheld until the requested evidence is verified.")
            elif g["target"] and not g.get("permit") and run.family is not None:
                limits.append("Saving from a paired device needs it to be marked as yours on the home computer "
                              "(nsf pocket own LABEL) and a folder allowed for Pocket.")
            elif not g.get("permit") or not g["target"]:
                limits.append("Saving requires an owner request naming one approved folder and device.")
            else:
                run.check()
                run.quiet_stop()
                saved, reason = deliver(run, g, payload, digest)
                if saved:
                    proof["saved"] = saved
                    lines.append(f"Verified {saved} in {g['target'][0]} on {g['target'][1]}.")
                else:
                    limits.append(reason)
        if g.get("unresolved_view"):
            limits.append("I can only open the verified file on the computer where I saved it.")
        if g["open"]:
            ref = run.checkpoint.get("saved_document")
            page = g.get("requested_page") or (proof["pages"][0] if proof["pages"] else 1)
            if (not limits and g.get("permit") and ref and digest == ref["sha256"] and show(run, ref, page)):
                proof["visible_page"] = page
                lines.append(f"Okular shows page {page}.")
            else:
                limits.append("I could not verify a visible viewer on the requested computer.")
    else:
        if g["kind"] == "draft":
            limits.append("I couldn't match every field. Nothing was entered or submitted.")
        elif not (g.get("packet") and limits and "Which" in limits[0] and "?" in limits[0]):      # a question is the whole answer
            limits.append("I couldn't verify the requested document.")
    run.stage("synthesizing")
    report = run.synthesize()
    if match:
        for source in report["sources"]:
            if source["url"] in (doc.canonical_url, index.get("source"),
                                 *(f["doc"].canonical_url for f in (index.get("set") or {}).get("files", ()))):
                source["cited"] = True
                citations.append(source["n"])
        if not citations:
            limits.append("Missing source reference.")
    limits = list(dict.fromkeys(limits + run.limitations))
    if not match and g.get("packet"):
        listings = [s for s in report["sources"] if s.get("kind") == "page" and "wikipedia." not in s["url"]]
        if listings:
            listings[-1]["cited"] = True
            citations.append(listings[-1]["n"])
            lines.append("Listing checked.")
    report.update(assistance=proof, limitations=limits, live=bool(match and doc.retrieval_mode == "live"),
                  answer=[{"text": " ".join(lines + limits), "type": "template", "citations": citations,
                           "confidence": None, "status": "incomplete" if limits else "supported"}])
    report["context_pack"] = synthesis.context_pack(report, max_tokens=run.budget.max_context_tokens)
    return report, "partial" if limits else "completed"
