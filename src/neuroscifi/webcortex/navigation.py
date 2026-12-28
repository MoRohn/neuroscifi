"""Bounded, anonymous document navigation. Re-read each selected destination via the task's network gate."""
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import re
from urllib.parse import urljoin, urlsplit, urldefrag

from . import assistance, draft, extract, safety, temporal
from .types import FetchError

REVISED = re.compile(r"\b(?:revised|amended|updated|corrected)\b", re.I)
PACKAGE = re.compile(r"\b(?:packet|package|agenda book|full agenda|agenda with attachments)\b", re.I)
CLOSED = re.compile(r"\b(?:register|login|logout|sign in|subscribe|delete|vote|reply|submit|share|"
                    r"comment|apply|cancel|stream|minutes only|video|speaker)\b", re.I)
ACCESS = re.compile(r"\b(?:verify you are human|enter your verification code|sign in to continue|captcha required)\b", re.I)
DATE = re.compile(r"\b(?:20\d\d-\d\d-\d\d|[A-Za-z]{3,9}\.? +\d{1,2},? +20\d\d|\d{1,2} +[A-Za-z]{3,9} +20\d\d)\b")


def revised(text):
    # A negative statement or an unanswered question is not a revision witness.
    return bool(REVISED.search(text) and not re.search(
        r"\b(?:not|never|no|unconfirmed|pending|whether|if)\b.{0,35}\b(?:revised|amended|updated|corrected)\b"
        r"|\b(?:revised|amended|updated|corrected)\b\s*(?:[?]|[:=-]\s*(?:no|unknown|pending)\b)", text, re.I))


def dates(text):
    stamps = [temporal.parse_date(m[0]) for m in DATE.finditer(text[:4000])]
    return list(dict.fromkeys(datetime.fromtimestamp(t, timezone.utc).date().isoformat() for t in stamps if t))


def words(text):
    return set(re.findall(r"[\w]{3,}", text.casefold())) - {"the", "and", "for", "pdf", "csv", "from"}


# Drop an opaque hidden state value before *any* markup parser. No other long tag is excused.
_OPAQUE = re.compile(rb'<input\s+type="hidden"\s+(?:[a-z]+="[\w$:-]{1,100}"\s+){1,4}'
                     rb'value="[A-Za-z0-9+/=]{60000,}"\s*/?>', re.I)


def links(body, url, g):
    """Labels and row context, including document hosts and frame entry points. Ignore forms and hidden controls."""
    extract._refuse_hostile_markup(body.decode("utf-8", "replace"), url)
    from lxml import html, etree
    try:
        tree = html.fromstring(body, parser=html.HTMLParser(no_network=True, encoding="utf-8"))
    except (ValueError, etree.ParserError):
        return []
    for el in tree.xpath('//script|//style|//template|//*[@hidden or @aria-hidden="true"]'):
        el.drop_tree()
    out = {}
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
        row = next((r for r in node.iterancestors() if r.tag in ('tr', 'li', 'article') or r.get('role') == 'row'), None)
        if row is not None:
            context = " ".join(row.text_content().split())
            if len(context) <= 350 and len(row.xpath('.//a')) == 1:
                label += " " + context
        label = " ".join(label.split())
        if CLOSED.search(label) or safety.scan_injection(label):
            continue
        host = parts.hostname.lower()
        slug = parts.path.replace("-", " ").replace("_", " ")
        info = label + " " + slug
        if urlsplit(url).hostname == "en.wikipedia.org":
            if not (host.endswith(".gov") and g["locality"].lower().replace(" ", "") in host
                    and parts.path in ("", "/") and not parts.query):
                continue
            target = "https://" + host + "/"
            score = 80
        else:
            score = 3*len(words(info) & words(g["query"]))
            if g["packet"]:
                if re.search(r"\bcommittee\b", info, re.I) and "committee" not in g["query"].lower():
                    continue
                score += 15 * bool(re.search(r"\bagendas?\b", info, re.I))
                score += 14 * bool(re.search(r"\bcouncil\b", info, re.I))
                score += 35 * bool(PACKAGE.search(info))
            score += 70 * frame + 4 * bool(re.search(r"\b(?:next|more results|meetings?|documents?)\b", info, re.I))
            if re.search(r"\b" + g["kind"] + r"\b", info, re.I):
                score += 45
            if score < 4 or (g["packet"] and score < 18 and not frame and "meeting" not in info.lower()):
                continue
        days = dates(label)
        rank = (score, days[0] if days else "", revised(label))
        if target not in out or rank > out[target][0]:
            out[target] = (rank, target, label, frame)
    return sorted(out.values(), key=lambda x: x[0], reverse=True)


def candidates(run, g):
    if g["urls"]:
        return g["urls"]
    out = []
    for result in run.checkpoint.get("results", []):
        if result["provider"] == "wikipedia":
            continue
        if words(g["query"]) & words(result["title"] + " " + result["url"]):
            if g.get("paper"):
                full = result.get("metadata", {}).get("open_access_url")
                if isinstance(full, str) and full.startswith("https://") and not safety.privacy_screen(full):
                    out.append(full)
            out.append(result["url"])
    if g["locality"] and "wikipedia" in {p.name for p in run.services.registry.providers}:
        from .providers.structured import WikipediaProvider
        out.append(WikipediaProvider.page_url(g["locality"]))
    return list(dict.fromkeys(out))[:8]


def _fate(error):
    """What a failed read says about a listed file: the publisher withdrew it (404, 410) or it could not be read."""
    if error.status in (404, 410):
        return ("gone", f"HTTP {error.status}")
    return ("failed", f"HTTP {error.status}" if error.status else error.code.replace("_", " "))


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
    if g["packet"]:
        if not re.search(r"\b(?:agenda|packet|meeting|council)\b", cover, re.I):
            return None
        # the whole name: "Elm" is not "Elmwood" (another body's record with a similar title)
        if g["locality"] and not re.search(r"(?<!\w)" + re.escape(g["locality"]) + r"(?!\w)", cover, re.I):
            return None
        if not g["urls"] and not official:
            obstacles.append("No official public listing established for this packet.")
            return None
        if not index.get("package") and not PACKAGE.search(cover):
            limits.append("The full meeting packet is unconfirmed.")
        if index.get("date") not in dates(cover) or index.get("multiple_dates"):
            index.pop("date", None)
            limits.append("Meeting date did not match the index and cover.")
    if g["latest"] and not index.get("date"):
        limits.append("Most recent listing not established.")
    listed, covered = bool(index.pop("revised", None)), revised(cover[:1500])
    index["cover_revised"] = covered
    if listed and covered:
        index["revised"] = True
    elif listed:
        limits.append("The listing marks a revision that the cover of the document does not show.")
    elif g["revision"]:
        where = "the listing or the cover" if index.get("source") else "the cover"
        index["notes"] = [("The cover is marked revised; the listing does not say so." if index.get("source")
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
            return None, [f"Two different packets are listed for {own.get('date') or 'that meeting'}. Which one should I use?"]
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
    queue = [(u, -1 if not g["urls"] and urlsplit(u).hostname == "en.wikipedia.org" else 0, {})
             for u in candidates(run, g)]
    seen, states, obstacles, fates = set(), set(), [], {}
    while queue and run.usage.pages < run.budget.max_pages:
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
            official = index.get("official") or (
                urlsplit(result.final_url).scheme == "https" and
                (urlsplit(result.final_url).hostname or "").endswith(".gov"))
            if g["kind"] == "pdf" and result.body.startswith(b"%PDF-"):
                if g["packet"] and index and not index.get("package"):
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
            static_links = links(result.body, result.final_url, g)
            doc = safety.quarantine(extract.extract(result)) if static_links else run.finish(url, result)
            active = run.document_render or result
            if ACCESS.search(doc.text[:1000]):
                obstacles.append("A login or human check is required. Continue after resolving access.")
                continue
            options = static_links if active is result else links(active.body, active.final_url, g)
            gated = b"aria-controls=" in result.body.lower()
            if (not options or (gated and not any(x[3] or x[0][0] >= 45 for x in options))) and not run.document_render and b"<script" in result.body.lower():
                doc = run.escalate(url, result, None, doc, "document_links")
                if run.document_render:
                    active = run.document_render
                    options = links(active.body, active.final_url, g)
            if active is result:
                doc.content_sha256 = signature.hex()
            run.record(doc, provider="navigation", api=False)
            run.event("decision", {"document_links": len(options), "depth": depth}, "reading")
            if depth == run.budget.max_depth and not g.get("document_step"):
                continue
            if depth == run.budget.max_depth and run.budget.max_depth and g.get("document_step"):
                # One final document retrieval from a listing. It cannot discover further pages.
                options = [x for x in options if g["kind"] in (x[2]+" "+x[1]).lower()]
            if not options and g["packet"] and index.get("frame"):
                return None, ["No published packet link was available in the public meeting frame."]
            if not options or depth > run.budget.max_depth or not run.budget.max_depth:
                continue
            packages = [x for x in options if PACKAGE.search(x[2]) and x[0][1] and
                        ("pdf" in x[2].lower() or x[1].lower().endswith(".pdf"))]
            if packages and g["packet"]:
                best = max(p[0][1:] for p in packages)
                options = [p for p in packages if p[0][1:] == best]
                queue.clear()  # no silent downgrade to an older meeting on a failed read
            more, group = [], {}
            for rank, target, label, frame in options[:12]:
                if target not in seen:
                    ref = {"official": official, "multiple_dates": len(dates(label)) > 1,
                           "source": doc.canonical_url, "frame": frame, "date": rank[1], "revised": rank[2],
                           "package": bool(PACKAGE.search(label)),
                           "ambiguous": not (packages and g["packet"]) and sum(other[0] == rank for other in options) > 1}
                    if packages and g["packet"] and len(options) > 1:
                        ref["siblings"] = group     # every file the listing gives for this meeting, read before one is used
                        group[target] = ref
                    if ref["ambiguous"]:
                        alternatives = [u for r, u, _, _ in options if r == rank and u != target]
                        if len(alternatives) == 1 and not g["packet"]:
                            ref["alternative"] = alternatives[0]
                    more.append((target, depth + 1, ref))
            queue = more + queue
        except FetchError as error:
            run.failures.append({"stage": "reading", **error.to_json()})
            run.event("decision", {"document_read_failed": error.code}, "reading")
            fates[url] = _fate(error)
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
    return None, list(dict.fromkeys(obstacles))[:3]
