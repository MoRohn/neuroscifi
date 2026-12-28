"""Bounded, anonymous document navigation. Re-read each selected destination via the task's network gate."""
from dataclasses import replace
from datetime import date, datetime, timedelta
import hashlib
from itertools import islice
import re
from urllib.parse import urljoin, urlsplit, urldefrag

from . import assistance, draft, extract, safety
from .types import FetchError

REVISED = re.compile(r"\b(?:revised|amended|updated|corrected)\b", re.I)
PACKAGE = re.compile(r"\b(?:packets?|packages?|(?:agenda|board|meeting) (?:book|pack)|reports pack|full agenda|"
                     r"agenda with attachments|sitzungsunterlagen)\b", re.I)
CLOSED = re.compile(r"\b(?:register|login|logout|sign in|subscribe|delete|vote|reply|submit|share|"
                    r"comment|apply|cancel|stream|minutes only|video|speaker)\b", re.I)
ACCESS = re.compile(r"\b(?:verify you are human|enter your verification code|sign in to continue|captcha required)\b", re.I)
MINUTES = re.compile(r"\b(?:minutes|protokoll|proc[eè]s[- ]verbal|notulen|verbale)\b", re.I)
AGENDA = re.compile(r"\b(?:agenda|tagesordnung|traktandenliste|ordre du jour|orden del d[ií]a|ordine del giorno|pauta)\b", re.I)
ATTACHMENT = re.compile(r"\b(?:attachment|exhibit|appendix|annex|enclosure|staff report)\b", re.I)
GATHERING = re.compile(r"\b(?:meetings?|sessions?|hearings?|agendas?|packets?|sitzung\w*|s[eé]ances?|sesi[oó]n(?:es)?|"
                       r"sedut[ae]|vergadering\w*|council|board|commission|committee)\b", re.I)
OFF = re.compile(r"\b(?:cancell?ed|cancellation|postponed|rescheduled|abgesagt|verschoben|annul[eé]e?|report[eé]e|"
                 r"cancelad[ao]|aplazad[ao]|suspendid[ao])\b", re.I)
CLOCK = re.compile(r"\b(\d{1,2}(?::\d\d)?) ?([ap])\.?m\b", re.I)
# Words around a body's name on a cover or in a label which are not part of any name.
_PLAIN = assistance._LINKING | frozenset("""meeting meetings agenda agendas packet package regular special ordinary session
    sessions minutes notice public hearing work study closed executive emergency annual joint extraordinary final draft
    revised amended updated tentative official welcome full complete pdf download view open read see approved adopted past
    current upcoming latest next materials documents for sitzung sitzungsunterlagen january february march april may june july
    august september october november december monday tuesday wednesday thursday friday saturday sunday""".split())
_COMPASS = frozenset("north south east west new old upper lower greater great little san santa saint st fort port mount lake".split())
RESERVE_PAGES = 2       # kept for a meeting already found while other pages of a listing are read


def revised(text):
    # A negative statement or an unanswered question is not a revision witness.
    return bool(REVISED.search(text) and not re.search(
        r"\b(?:not|never|no|unconfirmed|pending|whether|if)\b.{0,35}\b(?:revised|amended|updated|corrected)\b"
        r"|\b(?:revised|amended|updated|corrected)\b\s*(?:[?]|[:=-]\s*(?:no|unknown|pending)\b)", text, re.I))


def dates(text, order=None, both=False):
    return assistance.days(text[:4000], order, both)


def words(text):
    return set(re.findall(r"[\w]{3,}", text.casefold())) - {"the", "and", "for", "pdf", "csv", "from"}


def names(text, body):
    """Whether `text` carries the whole name of `body`: every significant word, whole, close together, and neither a
    longer place name ("North Elm", "Elm-Park") nor a part of the body ("Elm City Council Finance Committee")."""
    need = [w for w, *_ in assistance.tokens(body) if w not in assistance._LINKING]
    need = list(dict.fromkeys(need))
    found = assistance.tokens(text)
    if not need:
        return True
    for i, (word, start, _, _) in enumerate(found):
        if word not in need:
            continue
        got, other, j = [], 0, i
        while j < len(found) and len(got) < len(need) and other <= 4:
            if found[j][0] in need:
                if found[j][0] not in got:
                    got.append(found[j][0])
            elif found[j][0] in _PLAIN:
                other += 1
            else:
                break
            j += 1
        if len(got) < len(need):
            continue
        before = found[i-1] if i and not re.search(r"[\n\r|:;.]", text[found[i-1][2]:start]) else None
        if before and before[0] in _COMPASS and before[3][:1].isupper():
            continue
        if got != need:       # "Council of the City of Elm" is the body; "Elmwood City Council, Elm Room" is not
            inside = text[start:found[j-1][2]]
            if not (re.search(r"[\n\r,–-]", inside) or any(f[0] in assistance._LINKING for f in found[i:j])):
                continue
            if before and before[3][:1].isupper() and before[0] not in _PLAIN:
                continue
        if not _part(text, found, j, need):
            return True
    return False


def _part(text, found, j, need):
    """A committee or board named straight after the body's name: its record is not the body's."""
    end = found[j-1][2]
    for word, start, stop, raw in found[j:j+4]:
        if re.search(r"[\n\r/;:.&]", text[end:start]) or word in _PLAIN or raw.isdigit():
            return False
        if word in assistance._ORGANS and word not in need:
            return not re.search(r"\bjoint\b", text[stop:stop+40], re.I)
        end = stop
    return False


def organs(text):
    """The public bodies a label names, as written ("Planning Commission")."""
    found, out = assistance.tokens(text), []
    for i, (word, _, stop, raw) in enumerate(found):
        if word in assistance._ORGANS and raw[:1].isupper():
            j = i
            while j and found[j-1][0] in assistance._KINDS | {"finance", "audit"} and found[j-1][3][:1].isupper():
                j -= 1
            if i + 1 < len(found) and found[i+1][0] in assistance._ORGANS and found[i+1][3][:1].isupper():
                continue
            out.append(" ".join(f[3] for f in found[j:i+1]))
    return list(dict.fromkeys(out))


def foreign(text, body):
    """A label that names another body than the one asked for. A label that names none says nothing."""
    need = {w for w, *_ in assistance.tokens(body)}
    mine = need & assistance._ORGANS
    if not mine or names(text, body) or re.search(r"\bjoint\b", text, re.I):
        return False
    found = assistance.tokens(text)
    for i, (word, _, _, raw) in enumerate(found):
        if word not in assistance._ORGANS or not raw[:1].isupper():
            continue
        if word not in need:
            return True
        j = i - 1
        while j >= 0 and found[j][0] in assistance._KINDS | need:
            j -= 1
        if j >= 0 and found[j][3][:1].isupper() and found[j][0] not in _PLAIN and not found[j][0][0].isdigit():
            return True
    return False


def _qualifier(text, body):
    """The words that place a body after its name: "Elm City Council (Westshire)" -> "Westshire"."""
    last = assistance.tokens(body)[-1][3] if body else ""
    m = re.search(re.escape(last) + r"\s*[,(–-]\s*([^\W\d_][\w.' ]{2,40}?)\s*(?:[),–-]|$)", text, re.I) if last else None
    if not m or fold_words(m[1]) & _PLAIN or dates(m[1]) or assistance.fold(m[1]) in assistance._MONTH_WORDS:
        return ""
    return m[1]


def fold_words(text):
    return {w for w, *_ in assistance.tokens(text)}


def _clean(tree):
    for el in tree.xpath('//script|//style|//template|//*[@hidden or @aria-hidden="true"]'):
        el.drop_tree()


def _status(text, order):
    """(day it is held or listed, day it was first set for, off) for text that marks a meeting cancelled or moved."""
    found = dates(text, order)
    if not OFF.search(text):
        return (found[0] if len(found) == 1 else "", "", False)
    to = re.search(r"\b(?:rescheduled|postponed|moved) (?:to|until)\b", text, re.I)
    frm = re.search(r"\brescheduled from\b", text, re.I)
    if to and (new := dates(text[to.end():], order)):
        old = [d for d in found if d != new[0]]
        return new[0], old[0] if old else "", False
    if frm and (old := dates(text[frm.end():], order)) and len(found) > 1:
        return next(d for d in found if d != old[0]), old[0], False
    return (found[0] if len(found) == 1 else "", "", True)


def _headings(tree, order):
    """{link element: day of the heading it stands under}."""
    out, open_ = {}, []
    for el in tree.iter():
        if not isinstance(el.tag, str):
            continue
        level = {"h1": 1, "h2": 2, "h3": 3, "h4": 4, "h5": 5, "h6": 6, "dt": 7, "summary": 7, "caption": 7}.get(el.tag)
        if level:
            text = " ".join(el.text_content().split())[:300]
            open_ = [h for h in open_ if h[0] < level] + [(level, text)]
        if el.tag in ("a", "iframe"):
            out[el] = next((text for _, text in reversed(open_) if len(dates(text, order)) == 1), "")
    return out


def _column(node):
    """The heading of the table column a link stands in."""
    cell = next((c for c in node.iterancestors() if c.tag in ("td", "th")), None)
    table = next((t for t in node.iterancestors() if t.tag == "table"), None)
    if cell is None or table is None:
        return ""
    head = next((r for r in islice(table.iter("tr"), 5) if r.xpath("./th") and not r.xpath("./td")), None)
    at = len(cell.xpath("preceding-sibling::td|preceding-sibling::th"))
    cells = head.xpath("./th") if head is not None else []
    return " ".join(cells[at].text_content().split())[:60] if at < len(cells) else ""


def _kind(label, slug, pdf):
    """What the publisher calls a listed file."""
    for text in (label, slug):
        if PACKAGE.search(text):
            return "packet"
        if MINUTES.search(text) and not re.search(r"\bagendas\b", text, re.I) and not AGENDA.search(text):
            return "minutes"
        if AGENDA.search(text) and not MINUTES.search(text):
            return "agenda"
    return "attachment" if pdf or ATTACHMENT.search(label) else "page"


def _around(box, node):
    """The text of `box` without its other rows that carry links of their own: their dates are not this link's. None
    when it is too long to be about one link."""
    path, out, stack, size, rows = {node, *node.iterancestors()}, [], [box], 0, 0
    while stack:
        part = stack.pop()
        if isinstance(part, str):
            out.append(part)
            size += len(" ".join(part.split()))
        elif isinstance(part.tag, str):
            if part not in path and part.tag in ("tr", "li", "article") and part.find(".//a") is not None:
                rows += 1
            else:
                inner = [part.text or ""]
                for child in part:
                    inner += [child, child.tail or ""]
                stack.extend(reversed(inner))
        if size > 400 or rows > 40:
            return None
    return " ".join(" ".join(out).split())


def _facts(node, label, slug, heading, order, page, meeting):
    """What a listing says about one link: the meeting's day and kind, and what the file is called."""
    pdf = slug.lower().endswith(".pdf") or bool(re.search(r"\bpdf\b", label, re.I))
    column = _column(node)
    kind = _kind(label, slug, pdf)
    if column and not any(rx.search(label) for rx in (PACKAGE, MINUTES, AGENDA)):
        named = _kind(column, "", False)
        kind = named if named != "page" else kind
    context = label
    if not dates(label, order):
        for box in list(node.iterancestors())[:6]:
            text = _around(box, node)
            if text is None:
                break
            if dates(text, order, both=True):
                context = text
                break
        if context == label and heading:
            context = heading + " " + label
    day, was, off = _status(context, order)
    inherited = False
    aside = any(a.tag in ("nav", "header", "footer", "aside") or a.get("role") in ("navigation", "banner", "contentinfo")
                for a in node.iterancestors())
    if not dates(context, order) and not aside and (page["date"] or meeting):
        day, inherited = page["date"] or meeting, True
    if kind == "attachment" and aside:
        kind = "page"
    if kind == "page" and not aside and day and day == (page["date"] or meeting) and not dates(label, order):       # on the meeting's own page, but only reading it can tell what it is
        kind = "linked"
    kinds = assistance.sessions(CLOCK.sub(" ", context)) or (page["sessions"] if inherited else [])
    clock = CLOCK.search(context)
    return {"kind": kind, "date": day, "was": was, "off": off, "inherited": inherited, "context": context, "pdf": pdf,
            "session": kinds[0] if kinds else "", "time": f"{clock[1]} {clock[2].lower()}.m." if clock else "",
            "several": len(dates(label, order)) > 1 and not was,
            "unclear": next((m[0] for m in assistance.DAY.finditer(context) if m["a"] and not dates(m[0], order)), "")}


def _page(tree, g, order):
    """What a page says about itself, and the rows that mark a meeting cancelled or moved without linking a file."""
    titles = [" ".join(e.text_content().split())[:300] for e in tree.xpath("//h1|//title")]
    own = list(dict.fromkeys(d for t in titles if GATHERING.search(t) for d in dates(t, order)))
    moved = {}
    for row in tree.xpath('//tr|//li|//article|//p|//*[@role="row"]')[:1800]:
        text = " ".join(" ".join(row.itertext()).split())
        if len(text) <= 400 and OFF.search(text) and not foreign(text, g.get("body", "")):
            day, was, off = _status(text, order)
            if day and (off or was):
                moved[day if off else was] = "" if off else day
    return {"date": own[0] if len(own) == 1 else "", "moved": moved,
            "sessions": assistance.sessions(" ".join(titles[-1:])),
            "which": bool(tree.xpath('//*[@id="disambigbox"]'))}


def _official_site(tree):
    """The website an encyclopedia article declares for its subject: the infobox row or the official-website mark,
    never another external link."""
    for a in tree.xpath('//table[contains(@class,"infobox")]//tr[th[contains(translate(normalize-space(.),'
                        '"ABCDEFGHIJKLMNOPQRSTUVWXYZ","abcdefghijklmnopqrstuvwxyz"),"website")]]//td//a[@href]'
                        '|//*[contains(@class,"official-website")]//a[@href]'):
        try:
            parts = urlsplit(urljoin("https://en.wikipedia.org/", a.get("href").strip()))
            host = (parts.hostname or "").lower()
        except ValueError:
            continue
        if (parts.scheme in ("http", "https") and "." in host and parts.username is None and not parts.query
                and not re.search(r"(?:^|\.)(?:wiki[a-z]+|archive)\.org$", host)):
            return urldefrag(parts.geturl())[0]
    return None


# Drop an opaque hidden state value before *any* markup parser. No other long tag is excused.
_OPAQUE = re.compile(rb'<input\s+type="hidden"\s+(?:[a-z]+="[\w$:-]{1,100}"\s+){1,4}'
                     rb'value="[A-Za-z0-9+/=]{60000,}"\s*/?>', re.I)


def links(body, url, g):
    return read(body, url, g)[0]


def read(body, url, g, meeting=""):
    """(links, page). Labels and row context, including document hosts and frame entry points. Ignore forms and hidden
    controls. `meeting` is the day of the listed meeting whose own page this is."""
    extract._refuse_hostile_markup(body.decode("utf-8", "replace"), url)
    from lxml import html, etree
    try:
        tree = html.fromstring(body, parser=html.HTMLParser(no_network=True, encoding="utf-8"))
    except (ValueError, etree.ParserError):
        return [], {}
    _clean(tree)
    wiki, page, order, under = urlsplit(url).hostname == "en.wikipedia.org", {}, None, {}
    if g["packet"]:
        order = assistance.day_first(" ".join(tree.itertext())[:200000])
        if order is None and re.fullmatch(r"[a-z]{2}(?:-[a-z]{2,4})?", lang := (tree.get("lang") or "").lower()):
            order = False if lang == "en-us" else None if lang in ("en", "en-ca", "en-ph") else True      # both orders in use
        page, under = _page(tree, g, order), _headings(tree, order)
        page["skipped"] = []
    out = {}
    if wiki and g["packet"] and (site := _official_site(tree)):
        out[site] = ((90, "", False), site, "Official website", False, {"kind": "page", "landing": True})
    for node in tree.xpath('//a[@href]|//iframe[@src]')[:1800]:
        if extract._is_hidden(node, node.tag) or any(extract._is_hidden(a, a.tag) for a in node.iterancestors()):
            continue
        frame = node.tag == 'iframe'
        href = node.get('src' if frame else 'href', '').strip()
        if not href or href.startswith('#'):
            continue
        try:
            target = urldefrag(urljoin(url, href))[0]
            parts = urlsplit(target)
            if (parts.scheme not in ("http", "https") or not parts.hostname or parts.username is not None
                    or len(target) > 1500 or re.search(r"(?:token|password|signature|auth|session)=", parts.query, re.I)):
                continue
        except ValueError:
            continue
        label = " ".join((node.get('aria-label', ''), node.get('title', ''), node.text_content()[:300]))
        if g["packet"] and not label.strip():
            label = " ".join(i.get("alt", "") for i in node.iter("img"))
        row = next((r for r in node.iterancestors() if r.tag in ('tr', 'li', 'article') or r.get('role') == 'row'), None)
        if row is not None:
            context = " ".join((" ".join(row.itertext()) if g["packet"] else row.text_content()).split())
            if len(context) <= 350 and len(row.xpath('.//a')) == 1:
                label += " " + context
        label = " ".join(label.split())
        if g["packet"] and tree.get("lang") and node.get("hreflang", tree.get("lang"))[:2].lower() != tree.get("lang")[:2].lower():
            continue        # the same page in another language
        slug = parts.path.replace("-", " ").replace("_", " ")
        facts = _facts(node, label, slug, under.get(node, ""), order, page, meeting) if g["packet"] and not wiki else {}
        facts["name"] = " ".join(node.text_content().split())[:300] or label
        unsafe = bool(safety.scan_injection(label))
        if CLOSED.search(label) or unsafe:
            if facts.get("date") and (facts["kind"] == "attachment" or (unsafe and facts["pdf"])):     # listed, so a complete set would hold it
                page["skipped"].append((target, "one file whose label was set aside" if unsafe else facts["name"], facts))
            continue
        host = parts.hostname.lower()
        info = label + " " + slug
        if wiki:
            if not (host.endswith(".gov") and g["locality"].lower().replace(" ", "") in host
                    and parts.path in ("", "/") and not parts.query):
                continue
            target = "https://" + host + "/"
            score = 80
            facts.update(kind="page", landing=True)
        else:
            score = 3*len(words(info) & words(g["query"]))
            if g["packet"]:
                if facts["kind"] != "attachment" and (foreign(label, g.get("body", "")) or
                                                      foreign(facts["context"], g.get("body", ""))):
                    continue
                if (facts["kind"] == "page" and re.search(r"\bcommittee\b", info, re.I)
                        and "committee" not in g["query"].lower()):
                    continue
                score += 8 * bool(GATHERING.search(info))
                score += 20 * any(part in info for part in _period(g.get("when")))
                score += 15 * bool(re.search(r"\bagendas?\b", info, re.I))
                score += 14 * bool(re.search(r"\bcouncil\b", info, re.I))
                score += 35 * bool(PACKAGE.search(info))
            score += 70 * frame + 4 * bool(re.search(r"\b(?:next|more results|meetings?|documents?)\b", info, re.I))
            if re.search(r"\b" + g["kind"] + r"\b", info, re.I):
                score += 45
            listed = g["packet"] and facts["date"] and (facts["kind"] != "page" or GATHERING.search(facts["context"]))
            if not listed and (score < 4 or (g["packet"] and score < 18 and not frame and not GATHERING.search(info))):
                continue
        days = [facts["date"]] if facts.get("date") else [] if facts else dates(label)
        rank = (score, days[0] if days else "", revised(label))
        if target not in out or rank > out[target][0]:
            out[target] = (rank, target, label, frame, facts)
    return sorted(out.values(), key=lambda x: x[0], reverse=True), page


def _period(when):
    """The year of an exact day as an archive link would name it."""
    return (when[1][:4],) if when and when[0] == "on" else (str(when[1]),) if when and when[0] == "months" and when[1] else ()


def candidates(run, g):
    if g["urls"]:
        return g["urls"]
    out, articles = [], []
    for result in run.checkpoint.get("results", []):
        if result["provider"] == "wikipedia":
            articles.append(result["title"])
            continue
        if words(g["query"]) & words(result["title"] + " " + result["url"]):
            if g.get("paper"):
                full = result.get("metadata", {}).get("open_access_url")
                if isinstance(full, str) and full.startswith("https://") and not safety.privacy_screen(full):
                    out.append(full)
            # a search result alone never makes a host official: it is read once the body's own site vouches for its host
            if not g["packet"]:
                out.append(result["url"])
    if g["locality"] and "wikipedia" in {p.name for p in run.services.registry.providers}:
        from .providers.structured import WikipediaProvider
        body, place = g.get("body") or "", g["locality"]
        titles = [body] if g["packet"] and body != place else []
        titles += [f"{place}, {g['jurisdiction']}"] if g.get("jurisdiction") else []
        if g["packet"]:
            titles += [t for t in articles if fold_words(place) <= fold_words(t) and fold_words(t) & assistance._ORGANS
                       and not foreign(t, body)][:1]
        if not g.get("jurisdiction"):
            titles.append(place)
        pages = [WikipediaProvider.page_url(t) for t in dict.fromkeys(titles)]
        out = pages + out if g["packet"] else out + pages       # the public record first: it names the body's own site
    return list(dict.fromkeys(out))[:8]


def _vouched(run, host):
    """Search results on the body's own website, the ones that speak of meetings first."""
    host = host.removeprefix("www.")
    found = [r for r in run.checkpoint.get("results", []) if r["provider"] != "wikipedia" and
             ((h := (urlsplit(r["url"]).hostname or "").lower()) == host or h.endswith("." + host))
             and GATHERING.search(r["title"] + " " + r["url"])]
    found.sort(key=lambda r: not re.search(r"meeting|agenda|sitzung", r["title"] + " " + r["url"], re.I))
    return [(r["url"], 0, {"official": True, "landing": True}) for r in found][:3]


def _fate(error):
    """What a failed read says about a listed file: the publisher withdrew it (404, 410) or it could not be read."""
    if error.status in (404, 410):
        return ("gone", f"HTTP {error.status}")
    return ("failed", f"HTTP {error.status}" if error.status else error.code.replace("_", " "))


UNOFFICIAL = "No official public listing established for this packet."


def _misfit(run, g, cover, index):
    """Why this file is not the requested meeting's record, from its own first page; None when it fits. A date the
    listing did not give is taken from the cover."""
    body, head = g.get("body") or g["locality"], cover[:1500]
    if not GATHERING.search(cover):
        return "A listed file is not a meeting record."
    if MINUTES.search(cover[:300]) and not (PACKAGE.search(cover) or AGENDA.search(cover)):
        return "A listed file is the minutes, not the packet."
    if not names(cover, body):
        return f"The cover of a listed file does not name {body}."
    on_cover, sure = dates(cover, both=True), dates(cover, assistance.day_first(cover))
    if not index.get("date") and not index.get("multiple_dates") and on_cover:
        when = g.get("when")
        fits = _fitting(when, _asked(run), on_cover) if when and when[0] not in ("latest", "next") else on_cover[:1]
        if not fits:
            return f"The file is dated {on_cover[0]} on its cover, not the day you asked for."
        if len(on_cover) == 1 or (when and when[0] == "on"):
            index["date"] = fits[0]
            if fits[0] not in sure:
                index["unclear"] = next(m[0] for m in assistance.DAY.finditer(cover) if fits[0] in dates(m[0], both=True))
            if when and when[0] != "latest" and _relative(when):
                index["notes"] = index.get("notes", []) + [_asof(run)]
            if when and when[0] == "next" and not _fitting(when, _asked(run), on_cover):
                return f"The file is dated {on_cover[0]} on its cover, so it is not for the next meeting."
    elif index.get("date") and on_cover and index["date"] not in on_cover:
        return f"The file listed for {index['date']} is dated {on_cover[0]} on its cover."
    kinds = assistance.sessions(head)
    if g.get("session") and kinds and g["session"] not in kinds:
        return f"The cover of a listed file says {_named(kinds[0])}, not {_named(g['session'])}."
    return None


def _named(session):
    return session if session.endswith("session") else session + (
        " session" if session in ("morning", "afternoon", "evening") else " meeting")


def _asked(run):
    """The day the person asked, on this computer's calendar."""
    return datetime.fromtimestamp(run.asked_at or run.clock()).astimezone().date()


def _relative(when):
    """Whether a day rule depends on the day it was said."""
    return (when or ["latest"])[0] != "on" and not (when and when[0] == "months" and when[1])


def _asof(run):
    return f"Dates read as of {_asked(run).isoformat()} in this computer's time zone."


def _fitting(when, today, listed):
    """The listed days that a day rule selects, seen from `today`."""
    listed = sorted(set(listed))
    rule, *rest = when or ["latest"]
    if rule == "latest":
        return [d for d in listed if d <= today.isoformat()][-1:]
    if rule == "next":
        return [d for d in listed if d >= today.isoformat()][:1]
    if rule == "on":
        wanted = {rest[0]}
    elif rule == "day":
        near = []
        for year in (today.year - 1, today.year, today.year + 1):
            try:
                near.append(date(year, *rest))
            except ValueError:
                continue
        wanted = {min(near, key=lambda d: abs(d - today)).isoformat()} if near else set()
    elif rule == "weekday":
        ahead = (rest[0] - today.weekday()) % 7
        after, back = today + timedelta(ahead or 7), today - timedelta(7 - ahead)
        wanted = {d.isoformat() for d, ways in ((back, (-1, 0)), (after, (1, 0))) if rest[1] in ways}
        if not ahead and rest[1] == 0:
            wanted = {today.isoformat()}
    elif rule == "offset":
        wanted = {(today + timedelta(rest[0])).isoformat()}
    elif rule == "week":
        monday = today - timedelta(today.weekday()) + timedelta(7*rest[0])
        wanted = {(monday + timedelta(i)).isoformat() for i in range(7)}
    else:       # a month, named or counted from this one
        month = today.year*12 + today.month - 1 + (rest[0] if rule == "month" else 0)
        year, number = (month // 12, month % 12 + 1) if rule == "month" else (rest[0], rest[1])
        if year is None:
            year = min((today.year - 1, today.year, today.year + 1), key=lambda y: abs(date(y, number, 15) - today))
        return [d for d in listed if d.startswith(f"{year}-{number:02d}-")]
    return [d for d in listed if d in wanted]


def _which(options):
    return "Which meeting should I use: " + " or ".join(options[:4]) + "?"


def _select(run, g, options, page, index, trip, source, official, depth, upcoming=False):
    """Choose the one meeting on this listing that the person's words select, and what to read for it. Returns
    {"ask": question}, {"queue": entries}, or None when this page lists no meeting that fits."""
    today, when = _asked(run), g.get("when")
    asof = _asof(run)
    records = [o for o in options if o[4].get("date") and (
        o[4]["kind"] in ("packet", "agenda", "minutes") or
        (o[4]["kind"] == "page" and GATHERING.search(o[2] + " " + o[4]["context"])) or
        (o[4]["kind"] == "linked" and not index.get("meeting") and GATHERING.search(o[2])))]
    held = [o for o in records if not o[4]["off"]]
    wanted, notes = g.get("session"), []
    if wanted:
        named = [o for o in held if o[4]["session"] == wanted]
        others = [o for o in held if o[4]["session"]]
        held = named or [o for o in held if not o[4]["session"]]
        if others and not held:
            trip["reasons"].append(f"The listing names no {_named(wanted)}.")
    listed = {o[4]["date"] for o in held}
    off = {o[4]["date"] for o in records if o[4]["off"]} - listed
    moved = page["moved"] | {o[4]["was"]: o[4]["date"] for o in held if o[4]["was"]}
    off |= {d for d in moved if d not in listed}
    trip["days"] |= listed
    unclear = next((o[4]["unclear"] for o in options if o[4].get("unclear") and o[4]["kind"] in ("packet", "agenda")), "")
    if unclear and not index.get("meeting"):
        return {"ask": f"Which day do you mean? The listing writes dates like {unclear}, which can be read two ways."}
    if index.get("meeting"):
        chosen = [index["meeting"]] if index["meeting"] in {o[4].get("date") for o in options} else []
    else:
        # what a stated day was moved to is that meeting
        asked_off = _fitting(when, today, off) if when and when[0] not in ("latest", "next") else []
        chosen = _fitting(when, today, listed | set(asked_off))
        for day in asked_off:
            new = moved.get(day)
            if new and new in listed:
                notes.append(f"The meeting of {day} is listed as moved to {new}.")
                chosen = [new if d == day else d for d in chosen]
            elif chosen == [day]:
                trip["reasons"].append(f"The listing marks the meeting of {day} as cancelled or moved" +
                                       (f" to {new}." if new else "."))
                return {"queue": []}
            else:
                chosen = [d for d in chosen if d != day]
        chosen = list(dict.fromkeys(chosen))
        if upcoming:
            chosen = _fitting(["next"], today, listed)
            if len(ahead := [d for d in sorted(listed) if d >= today.isoformat()]) > 1:
                return {"ask": _which(ahead) + " " + asof}
        if len(chosen) > 1:
            return {"ask": _which(chosen) + " " + asof}
        if not chosen:
            if (when or ["latest"]) == ["latest"] and any(o[4]["kind"] in ("packet", "agenda") for o in held):
                trip["upcoming"] = trip["upcoming"] or (options, page, index, source, official, depth)
            return None
        rule = (when or ["latest"])[0]
        if rule not in ("on",) and not upcoming:
            near = {d for shift in (-1, 1) for d in _fitting(when, today + timedelta(shift), listed)} - set(chosen)
            if near:
                return {"ask": _which(sorted(set(chosen) | near)) + " " + asof + " One day's difference changes the answer."}
        if _relative(when) or upcoming:
            notes.append(asof)
        if when is None:
            notes.append("You named no date; this is the latest meeting listed.")
        if rule == "latest":
            notes += [f"The meeting of {d} is marked cancelled or moved in the listing." for d in sorted(off)
                      if chosen[0] < d <= today.isoformat()][:3]
            if upcoming:
                notes.append("This meeting is still to come; no earlier one is listed on the pages read.")
            elif later := [d for d in sorted(listed) if d > today.isoformat()]:
                notes.append(f"A later meeting, {later[0]}, is also listed.")
        elif rule == "next":
            notes += [f"The meeting of {d} is marked cancelled or moved in the listing." for d in sorted(off)
                      if today.isoformat() <= d < chosen[0]][:3]
        notes += [f"A page dated {d} is also listed; no packet was found through it." for d in sorted(trip["bare"])
                  if (rule == "latest" and chosen[0] < d <= today.isoformat()) or
                  (rule == "next" and today.isoformat() <= d < chosen[0])][:3]
    if not chosen:
        return None
    day = chosen[0]
    here = [o for o in options if o[4].get("date") == day and not o[4]["off"]
            and (not wanted or o[4]["session"] in ("", wanted) or not any(x is o for x in records))]
    def kind(name):
        return [o for o in here if o[4]["kind"] == name]
    files = kind("packet") or kind("agenda") or kind("page")
    if question := _rivals(g, files, held, day):
        return {"ask": question}
    session = next((o[4]["session"] for o in files if o[4]["session"]), "")
    ref = {"official": official, "source": source, "date": day, "session": session, "notes": notes or index.get("notes", [])}
    attachments, linked = kind("attachment"), kind("linked")
    listed_only = [x for x in page["skipped"] if x[2]["date"] == day]
    if packets := kind("packet"):
        best = max(p[0][1:] for p in packets)
        if not best[1] and any(o[0][2] for o in kind("agenda")):
            ref["notes"] = ref["notes"] + ["An amended agenda is listed separately for this meeting."]
        packets = [p for p in packets if p[0][1:] == best]
        extra = len(attachments) + len(listed_only)
        ref["notes"] = ref["notes"] + ["The listing gives one consolidated packet" + (
            f" and {extra} separate {'file' if extra == 1 else 'files'}." if extra else ".")] if len(packets) == 1 else ref["notes"]
        entries, group = [], {}
        for rank, target, label, frame, facts in packets:
            own = ref | {"notes": list(ref["notes"]), "revised": rank[2], "package": True, "kind": "packet", "frame": frame}
            if len(packets) > 1:
                own["siblings"] = group     # every file the listing gives for this meeting, read before one is used
                group[target] = own
            entries.append((target, depth + 1, own))
        trip["set"] = None
        return {"queue": entries}
    agendas = kind("agenda")
    if (agendas or attachments or listed_only) and (
            not trip["set"] or len(attachments) + len(listed_only) + len(linked) >=
            len(trip["set"]["attachments"]) + len(trip["set"]["linked"])):
        older = [o[4]["date"] for o in held if o[4]["kind"] == "packet" and o[4]["date"] < day]
        trip["set"] = {"date": day, "agendas": agendas or (trip["set"] or {}).get("agendas", []), "ref": ref,
                       "attachments": attachments, "linked": linked, "skipped": listed_only, "older": max(older, default="")}
    further = kind("page") + [o for o in linked if GATHERING.search(o[2])]
    onward = [o for o in agendas + further if not o[1].lower().endswith(".pdf")]
    if onward and not attachments and not index.get("meeting") and depth < run.budget.max_depth:
        keep = not (agendas or kind("minutes"))       # a dated page may be news: the other pages stay in reach
        if keep:
            trip["bare"].add(day)
        return {"queue": [(o[1], depth + 1, ref | {"meeting": day, "kind": o[4]["kind"], "revised": o[0][2]}) for o in onward[:3]],
                "keep": keep}
    if trip["set"]:
        return {"queue": []}
    if kind("minutes"):
        trip["reasons"].append(f"Only the minutes are listed for {day}.")
        return {"queue": []}
    return None


def _rivals(g, files, held, day):
    """The smallest question when the listing gives more than one meeting for what the person said, else None."""
    if not (assistance._ORGANS & fold_words(g.get("body") or "")):
        bodies = list(dict.fromkeys(name for o in held if o[4]["kind"] in ("packet", "agenda")
                                    for name in organs(o[4]["context"])[:1] if not safety.scan_injection(o[4]["context"])))
        if len(bodies) > 1:
            return "Which body's meeting should I use: " + " or ".join(bodies[:4]) + "?"
    elif not g.get("jurisdiction"):
        places = list(dict.fromkeys(q for o in held if o[4]["kind"] in ("packet", "agenda")
                                    if (q := _qualifier(o[4]["context"], g["body"])) and not safety.scan_injection(o[4]["context"])))
        if len(places) > 1:
            return f"Which {g['body']} should I use: " + " or ".join(places[:4]) + "?"
    if g.get("session"):
        files = [o for o in files if o[4]["session"] == g["session"]] or files
    told = [(o[4]["session"], o[4]["time"]) for o in files]
    if any(t != ("", "") for t in told):        # a file marked only as a revision belongs to the meeting beside it
        told = [t for t, o in zip(told, files) if t != ("", "") or not o[0][2]]
    told = list(dict.fromkeys(told))
    if len({s for s, _ in told}) > 1 or len({t for _, t in told if t}) > 1:
        return f"Several meetings are listed for {day}. " + _which(
            [("the " + _named(s) if s else "the one with no stated type") + (f" at {t}" if t else "") for s, t in told])
    return None


def _collection(run, g, trip, cache):
    """No consolidated packet is published: the agenda and the separate attachments the listing names for the meeting,
    each read on its own and counted. They are never merged and never called a packet."""
    held, limits, notes = trip["set"], [], []
    ref, day = held["ref"], held["date"]
    best = max((o[0][1:] for o in held["agendas"]), default=None)
    primary, texts = None, []
    if best:
        group = {}
        for rank, target, label, frame, facts in [o for o in held["agendas"] if o[0][1:] == best]:
            group[target] = ref | {"notes": list(ref["notes"]), "kind": "agenda", "revised": rank[2]}
        refused = []
        for target, own in group.items():
            result, reason = _get(run, target, cache)
            found = _document(run, g, result, own, own["official"], refused) if result and result.body.startswith(b"%PDF-") else None
            if found:
                if len(group) > 1:
                    own["siblings"] = group
                    unread = {t: _fate(FetchError("http_error", t, "", status=int(w[5:]))) if (w := cache[t][1]).startswith("HTTP ")
                              else ("failed", w) for t in group if t in cache and cache[t][1]}
                    found = _same_date(run, g, found, own, own["official"], unread, set())
                    if found[0] is None:
                        return found
                primary, texts = found[0], [x for x in found[1] if not x.startswith("No exact match")]
                break
            refused.append("The agenda could not be read" + (f" ({reason})." if reason else "."))
        if not primary:
            limits += list(dict.fromkeys(refused))[:2]
    if not g["urls"] and not ref["official"]:
        return None, [UNOFFICIAL]
    linked = []
    for o in held["linked"]:       # a document, or one that could not be read, belongs to the set; another page does not
        result, _ = _get(run, o[1], cache)
        if not result or (result.body.startswith(b"%PDF-") and not (primary and result.body == primary[1])):
            linked.append(o)
    total = len(held["attachments"]) + len(held["skipped"]) + len(linked)
    if not total:
        limits.append(f"The listing gives only an agenda for {day}: no packet and no attachments are listed.")
        if held["older"]:
            limits.append(f"The latest packet listed is for {held['older']}.")
        if primary:
            primary[3]["agenda_only"] = True
        return primary, texts + limits
    files, missing, digests = [], [(label, "not opened") for _, label, _ in held["skipped"]], {}
    for _, target, _, _, facts in held["attachments"] + linked:
        label = _short(facts["name"])
        result, reason = _get(run, target, cache)
        if result and result.body.startswith(b"%PDF-"):
            digest = hashlib.sha256(result.body).hexdigest()
            if digest in digests:
                notes.append(f"{label} is the same file as {digests[digest]}.")
                files.append(None)
                continue
            try:
                doc, hits, _ = assistance.pdf(result, g, run)
            except FetchError as error:
                reason = error.detail or error.code
            else:
                if not doc.flags.get("injection"):
                    run.record(doc, provider="document", api=False)
                    digests[digest] = label
                    files.append({"label": label, "doc": doc, "hits": hits, "sha256": digest, "body": result.body})
                    continue
                reason = "quarantined"
        missing.append((label, reason or "not a PDF"))
    got = [f for f in files if f]
    if not primary and not got:
        return None, limits + ["None of the separately listed files could be read."]
    if primary:
        doc, body, hits, own = primary
    else:
        doc, body, hits, own = got[0]["doc"], got[0]["body"], [], ref | {"notes": list(ref["notes"])}
        if not held["agendas"]:
            limits.append("No agenda is listed with these files.")
    limits += texts
    own["notes"] = list(dict.fromkeys(own.get("notes", []) + notes))
    own["set"] = {"files": got, "agenda": bool(primary), "listed": total, "retrieved": len(files),
                  "missing": [f"{_short(label)} ({why})" for label, why in missing]}
    if missing:
        limits.append(f"{len(missing)} of {total} listed attachments missing: " + "; ".join(own["set"]["missing"][:8]) + ".")
    if g["topic"] and not (hits or any(f["hits"] for f in got)):
        limits.append(f"No exact match for “{g['topic']}” in the text of the files read.")
    return (doc, body, hits, own), limits


def _short(label):
    return label if len(label) <= 80 else label[:77].rstrip() + "..."


def _get(run, url, cache):
    """(result, None) for one listed file, or (None, why not). The page and time budgets of the task hold."""
    if url in cache:
        return cache[url]
    if run.usage.pages >= run.budget.max_pages:
        return None, "page budget"
    if run.elapsed() > run.budget.max_seconds * .85:
        return None, "time budget"
    run.check()
    run.usage.charge(run.budget, pages=1)
    try:
        result = run.fetch(url)
        cache[url] = (result, None) if result.status == 200 and not result.truncated else (None, "incomplete response")
    except FetchError as error:
        run.failures.append({"stage": "reading", **error.to_json()})
        cache[url] = (None, _fate(error)[1])
    return cache[url]


def _shown(url):
    """An address as it can be said in an answer: website text, so nothing but the address goes through."""
    parts = urlsplit(url)
    text = url if re.fullmatch(r"[\w./:?=&%~+,;@!()-]{1,200}", url) else f"{parts.scheme}://{parts.hostname}/"
    return text if not safety.scan_injection(re.sub(r"[\W_]+|%[0-9a-f]{2}", " ", text)) else f"{parts.scheme}://{parts.hostname}/"


def _document(run, g, result, index, official, obstacles):
    """((doc, bytes, hits, index), limits) for a retrieved PDF that is the requested document, else None with the
    reason in `obstacles`. A term that is absent and what the revision evidence says are findings about a verified
    document; only doubt about which document this is, or about how much of it was read, is a limit."""
    doc, hits, cover = assistance.pdf(result, g, run)
    run.record(doc, provider="document", api=False)
    if not cover.strip() or doc.flags.get("injection"):
        obstacles.append("Unreadable or quarantined PDF.")
        return None
    limits = []
    absent = bool(g["topic"] and not hits)
    if absent and not g["packet"] and (index or not g["urls"]):
        # found by its words on a listing or in a search: the term is how it is told apart, so look further
        obstacles.append("No verified topic match on the pages read.")
        return None
    if g["pages"] and not g["topic"]:
        limits.append("Which topic should I locate?")
    dated = bool(index.get("date"))
    if g["packet"]:
        reason = _misfit(run, g, cover, index)
        if reason is not None:
            obstacles.extend([reason] if reason else [])
            return None
        if not g["urls"] and not official:
            obstacles.append(UNOFFICIAL)
            return None
        if index.get("kind") != "agenda" and not index.get("package") and not PACKAGE.search(cover):
            limits.append("The full meeting packet is unconfirmed.")
        if index.get("date") not in dates(cover, both=True) or index.get("multiple_dates"):
            index.pop("date", None)
            limits.append("Meeting date did not match the index and cover.")
        if g.get("session") and g["session"] not in assistance.sessions(cover[:1500]):
            limits.append(f"The cover does not say that this is the {_named(g['session'])}.")
        if unclear := index.pop("unclear", None):
            limits.append(f"The cover writes its date as {unclear}, which can be read two ways.")
        dated = dated and "date" in index
    if g["latest"] and not (dated if g["packet"] else index.get("date")):
        limits.append("Most recent listing not established.")
    listed, covered = bool(index.pop("revised", None)), revised(cover[:1500])
    index["cover_revised"] = covered
    if listed and covered:
        index["revised"] = True
    elif listed:
        limits.append("The listing marks a revision that the cover of the document does not show.")
    elif g["revision"]:
        where = "the listing or the cover" if index.get("source") else "the cover"
        index["notes"] = index.get("notes", []) + [
            ("The cover is marked revised; the listing does not say so." if index.get("source")
             else "The cover is marked revised.") if covered else f"No revision mark on {where}."]
    if not doc.metadata["index_complete"] and g["pages"]:
        limits.append(f"Only the first {doc.metadata['pages_scanned']} pages were checked.")
    if not g["urls"] and not g["packet"]:
        terms = words(g["query"]) - {"paper", "study", "document", "about"}
        if not terms or len(terms & words(cover)) < max(1, len(terms)*.6):
            return None
    if index.get("ambiguous"):
        limits.append("Multiple documents match that listing.")
    if absent:
        n = doc.metadata["pages_scanned"]
        limits.append(f"No exact match for “{g['topic']}” in the text of the {n} {'page' if n == 1 else 'pages'} read.")
    return (doc, result.body, hits, index), limits


def _same_date(run, g, found, index, official, fates, seen):
    """A listing gave several files for the meeting. Read each before one is used: a withdrawn file (404, 410) is said
    and set aside, the same bytes under two links are one document, a revised cover supersedes an unrevised one, and
    two different packets that nothing tells apart are a question for the person, not a choice made for them."""
    (doc, body, hits, own), limits = found
    notes, rivals = own.setdefault("notes", []), []
    for url, ref in index["siblings"].items():
        if ref is index:
            continue
        if url not in fates and url not in seen and run.usage.pages < run.budget.max_pages:
            run.check()
            seen.add(url)
            run.usage.charge(run.budget, pages=1)
            try:
                result = run.fetch(url)
                if result.truncated or result.status != 200:
                    raise FetchError("decode_error", url, "Incomplete response")
                other = _document(run, g, result, ref, official, []) if result.body.startswith(b"%PDF-") else None
                fates[url] = ("valid", other) if other else ("invalid", None)
            except FetchError as error:
                run.failures.append({"stage": "reading", **error.to_json()})
                fates[url] = _fate(error)
        kind, detail = fates.get(url, ("failed", "page budget"))
        if kind == "gone":
            notes.append(f"Another file listed for the same date is no longer published ({detail}).")
        elif kind == "failed":
            limits.append(f"Another file listed for the same date could not be read ({detail}).")
        elif kind == "valid" and detail[0][1] != body:
            rivals.append(detail)
    for rival in rivals:
        theirs = rival[0][3]
        if theirs["cover_revised"] == own["cover_revised"]:
            return None, [f"Two different {'agendas' if own.get('kind') == 'agenda' else 'packets'} are listed for {own.get('date') or 'that meeting'}. Which one should I use?"]
        if theirs["cover_revised"]:          # the other file is the revision: it is the packet, with its own findings
            (doc, body, hits, own), limits = rival[0], rival[1] + [x for x in limits if x.startswith("Another file")]
            notes = own.setdefault("notes", []) + [n for n in notes if n.startswith("Another file")]
            own["notes"] = notes
        notes.append("An unrevised file is listed for the same date.")
    own["notes"] = list(dict.fromkeys(notes))
    return (doc, body, hits, own), list(dict.fromkeys(limits))


def find(run, g):
    if len(g["urls"]) > 1:
        return None, ["Which document should I use?"]
    queue = [(u, -1, {}) if not g["urls"] and urlsplit(u).hostname == "en.wikipedia.org" else
             (u, 0, {"landing": True} if g["packet"] and not g["urls"] else {}) for u in candidates(run, g)]
    seen, states, obstacles, fates = set(), set(), [], {}
    trip = {"set": None, "upcoming": None, "days": set(), "bare": set(), "reasons": [], "which": False, "site": False, "last": "", "failed": ""}
    cache = {}
    if g["packet"] and not g["urls"] and not g["locality"]:
        return None, ["Which public body's meeting?"]
    while (queue or trip["upcoming"]) and run.usage.pages < run.budget.max_pages:
        if trip["upcoming"] and (not queue or run.usage.pages >= run.budget.max_pages - RESERVE_PAGES):
            options, page, index, source, official, depth = trip["upcoming"]    # only meetings still to come are listed
            trip["upcoming"] = None
            move = _select(run, g, options, page, index, trip, source, official, depth, upcoming=True) or {"queue": []}
            if "ask" in move:
                return None, [move["ask"]]
            queue = move["queue"]
            continue
        url, depth, index = queue.pop(0)
        if url in seen:
            continue
        run.check()
        seen.add(url)
        run.usage.charge(run.budget, pages=1)
        try:
            result = run.fetch(url)
            run.check()
            if result.truncated or result.status != 200:
                raise FetchError("decode_error", url, "Incomplete response")
            signature = hashlib.sha256(result.body).digest()
            if signature in states:
                continue
            states.add(signature)
            seen.add(result.final_url)
            cache[url] = cache[result.final_url] = (result, None)
            official = index.get("official", False)
            if g["kind"] == "pdf" and result.body.startswith(b"%PDF-"):
                if g["packet"] and index and not index.get("package"):
                    if not trip["set"]:
                        obstacles.append("A file is listed, but not as the packet.")
                    continue
                found = _document(run, g, result, index, official, obstacles)
                if found is None:
                    fates[url] = ("invalid", None)
                    continue
                if g["packet"] and index.get("siblings"):
                    return _same_date(run, g, found, index, official, fates, seen)
                return found
            if g["kind"] == "csv" and result.content_type in ("text/csv", "text/plain"):
                data, rows = assistance.rows(result, g)
                doc = safety.quarantine(extract.extract(result))
                if doc.flags.get("injection"):
                    continue
                run.record(doc, provider="document", api=False)
                if not g["urls"] or index.get("ambiguous"):
                    return None, ["Identify the dataset by its public source URL."]
                index.update(count=len(rows)-1, sample=" / ".join(", ".join(r) for r in rows[:2])[:240])
                return (doc, data, [], index), [] if g["where"] else ["Specify a filter as where column = value."]
            if result.content_type not in extract.HTML_TYPES:
                continue
            result = replace(result, body=_OPAQUE.sub(b"", result.body))
            if g["kind"] == "draft":
                doc = safety.quarantine(extract.extract(result))
                fields = draft.prepare(result.body, url, run.objective)
                if not fields or doc.flags.get("injection") or ACCESS.search(doc.text[:1000]):
                    return None, []
                run.record(doc, provider="navigation", api=False)
                return (doc, result.body, [], {"draft": fields}), []
            run.document_render = None
            # Avoid a render on an index that already exposes a useful control.
            static_links, page = read(result.body, result.final_url, g, index.get("meeting", ""))
            doc = safety.quarantine(extract.extract(result)) if static_links else run.finish(url, result)
            active = run.document_render or result
            if ACCESS.search(doc.text[:1000]):
                obstacles.append("A login or human check is required. Continue after resolving access.")
                continue
            if active is result:
                options = static_links
            else:
                options, page = read(active.body, active.final_url, g, index.get("meeting", ""))
            gated = b"aria-controls=" in result.body.lower() or (
                g["packet"] and doc.flags.get("js_suspected") and not any(x[4].get("date") for x in options))
            if (not options or (gated and not any(x[3] or x[0][0] >= 45 for x in options))) and not run.document_render and b"<script" in result.body.lower():
                doc = run.escalate(url, result, None, doc, "document_links")
                if run.document_render:
                    active = run.document_render
                    options, page = read(active.body, active.final_url, g, index.get("meeting", ""))
            if active is result:
                doc.content_sha256 = signature.hex()
            run.record(doc, provider="navigation", api=False)
            run.event("decision", {"document_links": len(options), "depth": depth}, "reading")
            if g["packet"]:
                if depth >= 0:
                    trip["last"] = active.final_url
                else:
                    trip["which"] = trip["which"] or page.get("which", False)
                    trip["site"] = trip["site"] or any(x[4].get("landing") for x in options)
                if index.get("landing"):
                    place = " ".join(w for w, *_ in assistance.tokens(g["locality"]))
                    said = " ".join(w for w, *_ in assistance.tokens(doc.title + " " + doc.text if doc.title else doc.text))
                    if not (names(doc.text, g["body"]) or f" {place} " in f" {said} "):
                        obstacles.append(f"The website found for this body does not name {g['locality']}.")
                        continue
                    if index.get("official"):
                        queue = _vouched(run, urlsplit(active.final_url).hostname or "") + queue
                if not options and doc.flags.get("js_suspected") and not run.document_render:
                    obstacles.append("The page fills in its list with scripts, and I could not read it that way.")
            if index.get("meeting") and not any(x[4]["kind"] in ("packet", "agenda", "minutes") for x in options):
                trip["reasons"].append(f"No packet or agenda was recognized on the page for {index['meeting']}.")
            if depth == run.budget.max_depth and not g.get("document_step"):
                continue
            if depth == run.budget.max_depth and run.budget.max_depth and g.get("document_step"):
                # One final document retrieval from a listing. It cannot discover further pages.
                options = [x for x in options if g["kind"] in (x[2]+" "+x[1]).lower() or
                           x[4].get("kind") in ("packet", "agenda", "attachment", "linked")]
            if not options and g["packet"] and index.get("frame"):
                return None, ["No published packet link was available in the public meeting frame."]
            if not (options or page.get("moved")) or depth > run.budget.max_depth or not run.budget.max_depth:
                continue
            ahead = []
            if g["packet"] and depth >= 0:
                move = _select(run, g, options, page, index, trip, doc.canonical_url, official, depth)
                if move and "ask" in move:
                    return None, [move["ask"]]
                if move:
                    ahead = [q for q in move["queue"] if q[0] not in seen]
                    trip["upcoming"] = None
                    if not move.get("keep"):        # no silent downgrade to an older meeting
                        queue = ahead
                        continue
                if index.get("meeting"):
                    continue
                # nothing here fits: other pages of the same publisher, not the records of other meetings
                options = [x for x in options if x[3] or (not x[4]["date"] and (
                    x[4]["kind"] == "page" or x[4]["kind"] == "packet" or (x[4]["kind"] == "agenda" and not x[4]["pdf"])))]
            more = []
            for rank, target, label, frame, facts in options[:12]:
                if target not in seen:
                    ref = {"official": official or bool(facts.get("landing")), "multiple_dates": facts.get("several", len(dates(label)) > 1),
                           "source": doc.canonical_url, "frame": frame, "date": rank[1], "revised": rank[2],
                           "package": facts.get("kind") == "packet" or bool(PACKAGE.search(label)),
                           "ambiguous": sum(other[0] == rank for other in options) > 1}
                    if facts.get("landing"):
                        ref["landing"] = True
                    if ref["ambiguous"]:
                        alternatives = [u for r, u, *_ in options if r == rank and u != target]
                        if len(alternatives) == 1 and not g["packet"]:
                            ref["alternative"] = alternatives[0]
                    more.append((target, depth + 1, ref))
            queue = ahead + more + queue
        except FetchError as error:
            run.failures.append({"stage": "reading", **error.to_json()})
            run.event("decision", {"document_read_failed": error.code}, "reading")
            fates[url] = _fate(error)
            cache[url] = (None, fates[url][1])
            if g["packet"] and depth < 0:       # an encyclopedia without this article says nothing about the body
                continue
            trip["failed"] = url
            if index.get("landing") and index.get("official"):      # its front page failed; a found page of the same site may not
                queue = _vouched(run, urlsplit(url).hostname or "") + queue
            if error.detail in ("encrypted PDF", "Incomplete PDF", "No safe matching CSV rows"):
                obstacles.append(error.detail + ".")
            elif error.detail.startswith("unreadable PDF"):
                obstacles.append("The PDF could not be decoded.")
            elif error.status in (404, 410):        # the publisher's own answer: nothing is published here
                obstacles.append(f"Nothing is published at this address (HTTP {error.status}).")
            elif error.status in (401, 403):        # access was refused to this client; the document may exist
                obstacles.append(f"The site refused this request (HTTP {error.status}).")
            elif error.code in ("http_error", "timeout", "blocked_policy", "blocked_robots", "rate_limited"):
                obstacles.append("Public retrieval stopped (" + (f"HTTP {error.status}" if error.status else error.code) + ").")
            if index.get("package"):
                obstacles.append("The listed packet could not be retrieved.")
    if not g["packet"]:
        return None, list(dict.fromkeys(obstacles))[:3]
    if trip["set"]:
        return _collection(run, g, trip, cache)
    if trip["which"] and not trip["site"] and not trip["last"]:
        return None, [f"“{g['locality']}” names more than one place. Which state, region or country?"]
    if trip["days"] and not trip["reasons"] and not obstacles:
        trip["reasons"].append("No meeting that fits is listed on the pages read.")
    if not g["urls"] and not trip["last"]:
        obstacles.append(UNOFFICIAL)
    out = list(dict.fromkeys(trip["reasons"] + obstacles))[:4]
    if queue and run.usage.pages >= run.budget.max_pages:
        out.append(f"I stopped at the limit of {run.budget.max_pages} pages; other pages I found were not read.")
    if trip["last"]:
        out.append(f"Last page read: {_shown(trip['last'])}")
    if trip["failed"]:
        out.append(f"Not read: {_shown(trip['failed'])}")
    return None, out
