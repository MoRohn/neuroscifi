"""Public documents. Only the person's words supply effects. No action strings come from navigation."""
import csv
import hashlib
import io
import re

from . import draft, extract, safety, synthesis
from .types import FetchError, Query, QueryPlan

URL = re.compile(r"https?://[^\s<>\"'\x60)\]]+", re.I)
REQUEST = re.compile(r"^(?:please |can you |could you |would you |help me )?(?:find|locate|show|get|download|save|"
                     r"open|look up|check|read|search|extract|pull|filter|take me to)\b", re.I)
DOCUMENT = re.compile(r"\b(?:pdfs?|csv|(?:meeting|agenda|council) (?:packets?|packages?)|agenda book)\b", re.I)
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


def follow(text):
    return bool(isinstance(text, str) and FOLLOW.fullmatch(" ".join(text.split())))


def effects(text):
    words = URL.sub("", text)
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
    packet = bool(re.search(r"\b(?:packet|package|agenda book)\b", words, re.I))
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
            "latest": bool(re.search(r"\b(?:latest|newest|most recent|current)\b", words, re.I)),
            **effects(text)}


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
        if index.get("revised"):
            lines.append("Marked revised.")
        if g["kind"] == "draft":
            lines.append("Local draft for review. Nothing entered or submitted. " + index["draft"])
        elif g["kind"] == "csv":
            count = index["count"]
            lines.append(f"{count} matching {'row' if count == 1 else 'rows'}. " + index["sample"])
        else:
            total = doc.metadata["pages"]
            lines.append(f"PDF verified ({total} {'page' if total == 1 else 'pages'}).")
            locked = bool(doc.flags.get("extraction_not_permitted"))
            if hits and (locked or len(hits) > 6):
                lines.append("Matching pages " + ", ".join(str(n) for n, _ in hits) + ".")
            if locked:
                lines.append("This document does not permit copying its text, so no passage is quoted.")
            else:
                lines.extend(f"p. {n} — {quote}" for n, quote in hits[:6])
            lines.extend(index.get("notes", []))
        run.event("decision", {"verified_document": digest, "matches": len(hits)}, "reading")
        if g.get("bound") and g["bound"] != digest:
            limits.append("The document changed since the last check. I did not use the replacement.")
        if index.get("alternative"):
            run.save(alternative=index["alternative"])
        if not limits and g["kind"] != "draft":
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
        else:
            limits.append("I couldn't verify the requested document.")
    run.stage("synthesizing")
    report = run.synthesize()
    if match:
        for source in report["sources"]:
            if source["url"] in (doc.canonical_url, index.get("source")):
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
