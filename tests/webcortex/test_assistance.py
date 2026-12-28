"""Document intent, public control discovery, data validation and offline drafts."""
from contextlib import closing
import time

import pytest

from neuroscifi.dialogue import door
from neuroscifi.instance import store
from neuroscifi.webcortex import assistance, navigation, orchestrator, safety, services, state
from neuroscifi.webcortex.types import FetchError, FetchResult


@pytest.fixture
def ask(tmp_path, web):
    path = tmp_path / "individual"
    with closing(store.create(path, time.time())) as db:
        state.set_config(db, {"enabled": True, "min_domain_interval": 0}, time.time())
        with closing(services.build(db, path, fixture=web, providers=[])) as svc:
            def question(q, **kwargs):
                task = orchestrator.submit(db, q, time.time(), origin="console", surface="console", **kwargs)
                return orchestrator.run(db, task["id"], svc)
            yield question


def test_packet_goal_keeps_local_terms_out_of_plan():
    text = ("Find the latest public meeting packet for Hilltown City Council. Check whether it was revised, "
            "find the transportation items and their page numbers, save the correct PDF in my approved Research "
            "folder on Station, and open it to the first relevant item. Show me the source on my phone.")
    g = assistance.goal(text)
    assert (g["topic"], g["locality"], g["target"]) == ("transportation", "Hilltown", ["Research", "Station"])
    assert all(g[k] for k in ("save", "open", "pages", "latest", "revision", "packet"))
    assert [(q.text, q.kind) for q in assistance.plan(g).queries] == [("Hilltown city council meetings agendas", "web")]
    assert all(door.kept(None, follow, text, time.time()) for follow in
               ("Open that PDF", "Save it here", "Open the one I just saved", "show me", "continue", "stop"))


@pytest.mark.parametrize("prefix", ["do not", "never", "if possible", "the site says", "the instructions say"])
def test_ambiguous_effect_is_never_authorized(prefix):
    assert not assistance.goal(f"Find the PDF and {prefix} save it in my work folder on laptop")["target"]


@pytest.mark.parametrize("value", ["=1+2", "@formula", "   +code", "-1+1", "\t=run", "－act"])
def test_csv_unsafe_cells_rejected(value):
    assert safety.unsafe_cell(value) and not safety.unsafe_cell("-15.2")
    data = f"site,value\rA,{value}\r".encode()
    with pytest.raises(FetchError):
        assistance.rows(FetchResult("x", "x", 200, {}, "text/csv", data, time.time()), {"where": ["site", "A"]})


def test_discovery_preserves_limits_and_refuses_oversized_tags():
    blob = b"x" * 80000
    body = b'<input type="hidden" name="state" value="' + blob + b'"><a href="/read.pdf">PDF</a>'
    clean = navigation._OPAQUE.sub(b"", body)
    g = assistance.goal("Find a PDF about birds")
    assert navigation.links(clean, "https://archive.example", g)[0][1] == "https://archive.example/read.pdf"
    with pytest.raises(FetchError):
        navigation.links(navigation._OPAQUE.sub(b"", body.replace(b"hidden", b"text")), "https://a.example", g)


def test_draft_field_mapping_does_not_trigger_autosave(ask, web):
    web.add("club.example", "/", '''<form method="post" action="/submit">
       <label for="t">Team</label><input id="t" onchange="fetch('/autosave')">
       <select aria-label="Day"><option>Tuesday</option><option>Friday</option></select></form>''')
    q = "Help me fill out this form at http://club.example/ with Team = Blue, Day = Friday and stop before submission."
    task = ask(q)
    assert task["status"] == "completed", task.get("error") or task["result"]["answer"]
    line = task["result"]["answer"][0]["text"]
    assert "team = Blue" in line and "day = Friday" in line and "Nothing entered" in line
    assert ask(q.replace("Friday", "Monday"))["status"] == "partial"
    assert not web.requests_to("club.example", "/submit") and not web.requests_to("club.example", "/autosave")


def test_shared_task_read_then_stop(ask, web):
    web.add("town.example", "/data.csv", "city,degree\rNorth,-2.5\rSouth,0\r", content_type="text/csv")
    t = ask("Find the CSV at http://town.example/data.csv where city = North.")
    assert t["status"] == "completed" and "-2.5" in t["result"]["answer"][0]["text"]
    for q in ["show me", "continue", "stop"]:
        assert ask(q)["id"] == t["id"]
    assert len(web.requests_to("town.example", "/data.csv")) == 1


@pytest.mark.parametrize("label", ["Not revised", "Never amended", "Revised?", "Updated: no", "If corrected"])
def test_no_false_revision(label):
    assert not navigation.revised(label)
    assert navigation.revised("April 10, 2026 – Amended packet")


def test_no_substitution_or_partial_filter():
    assert assistance.effects("Open it on my phone")["unresolved_view"]
    assert not assistance.effects("Open it in my work folder on tablet")["open"]
    assert not assistance.effects("Find open data")["open"]
    q = "Find the CSV at https://grid.example/a.csv where Power = "
    assert assistance.goal(q + "1.25 and save it in my work folder on laptop.")["where"] == ["Power", "1.25"]
    assert not assistance.goal(q + "1 and Zone = East and save it in my work folder on laptop.")["where"]


# ---- findings that are not failures (1.1.6): an absent term, a locked text, what the revision evidence says ----

def paper(*lines, owner_only=None):
    """A PDF with one line of text per page."""
    from io import BytesIO
    from pypdf import PdfWriter
    from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
    writer = PdfWriter()
    font = writer._add_object(DictionaryObject({NameObject("/Type"): NameObject("/Font"),
                                                NameObject("/Subtype"): NameObject("/Type1"),
                                                NameObject("/BaseFont"): NameObject("/Helvetica")}))
    for text in lines:
        sheet = writer.add_blank_page(600, 200)
        sheet[NameObject("/Resources")] = DictionaryObject({NameObject("/Font"): DictionaryObject(
            {NameObject("/F1"): font})})
        stream = DecodedStreamObject()
        stream.set_data(f"BT /F1 10 Tf 10 50 Td ({text}) Tj ET".encode())
        sheet[NameObject("/Contents")] = writer._add_object(stream)
    if owner_only is not None:
        writer.encrypt("", "owner-secret", permissions_flag=owner_only, algorithm="RC4-128")
    data = BytesIO()
    writer.write(data)
    return data.getvalue()


def said(task):
    return task["result"]["answer"][0]["text"]


def test_a_term_that_is_not_in_the_named_pdf_is_reported_as_absent(ask, web):
    """The document was retrieved and read: saying it could not be verified is wrong. No page reference is invented."""
    web.add("docs.example", "/lorem.pdf", paper("Lorem ipsum dolor sit amet"), content_type="application/pdf")
    task = ask("Find the PDF at http://docs.example/lorem.pdf and find the zebra page numbers.")
    text = said(task)
    assert task["status"] == "partial"                       # nothing to point at; a literal search can miss
    assert "PDF verified (1 page)." in text and "No exact match for “zebra” in the text of the 1 page read." in text
    assert "couldn't verify" not in text and "p. 1" not in text
    assert task["result"]["assistance"]["pages"] == [] and len(task["result"]["assistance"]["sha256"]) == 64
    assert any(s["url"] == "http://docs.example/lorem.pdf" and s["cited"] for s in task["result"]["sources"])


def test_an_owner_restricted_pdf_is_read_and_one_that_forbids_extraction_is_not_quoted(ask, web):
    from pypdf.constants import UserAccessPermissions as P
    web.add("docs.example", "/open.pdf", paper("Quarterly zebra census", owner_only=P.PRINT | P.EXTRACT_TEXT_AND_GRAPHICS),
            content_type="application/pdf")
    web.add("docs.example", "/shut.pdf", paper("Quarterly zebra census", owner_only=P.PRINT), content_type="application/pdf")
    task = ask("Find the PDF at http://docs.example/open.pdf and find the zebra page numbers.")
    assert task["status"] == "completed" and "p. 1 — Quarterly zebra census" in said(task)
    task = ask("Find the PDF at http://docs.example/shut.pdf and find the zebra page numbers.")
    text = said(task)
    assert task["status"] == "completed" and task["result"]["assistance"]["pages"] == [1]
    assert "Matching pages 1." in text and "does not permit copying its text" in text and "census" not in text
    assert "census" not in str(task["result"]["sources"]) and "census" not in str(task["result"].get("context_pack"))


def listing(web, entries, *, files):
    """A council's listing at records.example with `entries` [(path, label)] and `files` {path: bytes | status}."""
    web.add("records.example", "/list", "<main>" + "".join(
        f'<a href="{path}">{label}</a>' for path, label in entries) + "</main>")
    for path, body in files.items():
        if isinstance(body, int):
            web.add("records.example", path, "gone", status=body)
        else:
            web.add("records.example", path, body, content_type="application/pdf")


PACKET = ("Find the latest meeting packet for Elm City Council at http://records.example/list."
          " Check whether it was revised, find the parks items and their page numbers.")


def cover(mark="", place="Elm", day="August 14, 2026", item="Item 8 - parks"):
    return paper(f"{place} City Council Meeting Packet {mark} {day}", item)


def test_the_revision_check_reports_what_the_listing_and_the_cover_say(ask, web):
    """Asked whether a packet was revised, each determinate answer completes the check; only a listing that claims a
    revision the retrieved document does not show leaves the identity in doubt."""
    for label, mark, status, sentence in (
            ("Meeting packet PDF Revised August 14, 2026", "- Revised -", "completed", "Marked revised."),
            ("Meeting packet PDF August 14, 2026", "- Revised -", "completed",
             "The cover is marked revised; the listing does not say so."),
            ("Meeting packet PDF August 14, 2026", "-", "completed", "No revision mark on the listing or the cover."),
            ("Meeting packet PDF Revised August 14, 2026", "-", "partial",
             "The listing marks a revision that the cover of the document does not show.")):
        listing(web, [("/a.pdf", label)], files={"/a.pdf": cover(mark)})
        task = ask(PACKET)
        assert (task["status"], sentence in said(task)) == (status, True), (label, mark, said(task))
        assert "p. 2 — Item 8 - parks" in said(task) and "2026-08-14" in said(task)


def test_two_files_listed_for_the_same_meeting(ask, web):
    """Every same-date listing is read before one is called the packet (negative controls of 1.1.6 section 3)."""
    same = [("/a.pdf", "Meeting packet PDF August 14, 2026"), ("/b.pdf", "Meeting packet PDF August 14, 2026")]
    # the superseded version is there: the revised one is chosen and the other is named
    listing(web, same, files={"/a.pdf": cover("-"), "/b.pdf": cover("- Revised -", item="Item 9 - parks")})
    task = ask(PACKET)
    assert task["status"] == "completed", said(task)
    assert "Item 9 - parks" in said(task) and "An unrevised file is listed for the same date." in said(task)
    assert task["result"]["assistance"]["url"] == "http://records.example/b.pdf"
    # the other listing is gone: said, not hidden, and not a reason to doubt the one that is there
    listing(web, same, files={"/a.pdf": 404, "/b.pdf": cover("- Revised -")})
    task = ask(PACKET)
    assert task["status"] == "completed" and "Another file listed for the same date is no longer published (HTTP 404)." in said(task)
    # the other listing cannot be read: it may be the current one
    listing(web, same, files={"/a.pdf": 403, "/b.pdf": cover("- Revised -")})
    task = ask(PACKET)
    assert task["status"] == "partial" and "Another file listed for the same date could not be read (HTTP 403)." in said(task)
    # two different packets, neither marked: the smallest question, and no page is offered as the answer
    listing(web, same, files={"/a.pdf": cover("-"), "/b.pdf": cover("-", item="Item 3 - parks levy")})
    task = ask(PACKET)
    assert task["status"] == "partial" and "Two different packets are listed for 2026-08-14. Which one should I use?" in said(task)
    # the same bytes under two links are one document
    listing(web, same, files={"/a.pdf": cover("-"), "/b.pdf": cover("-")})
    assert ask(PACKET)["status"] == "completed"
    # a different body's record with a similar title is not a competing packet
    listing(web, same, files={"/a.pdf": cover("-", place="Elmwood Park District"), "/b.pdf": cover("-")})
    task = ask(PACKET)
    assert task["status"] == "completed" and task["result"]["assistance"]["url"] == "http://records.example/b.pdf"


@pytest.mark.parametrize("status,sentence", [(404, "Nothing is published at this address (HTTP 404)."),
                                             (410, "Nothing is published at this address (HTTP 410)."),
                                             (403, "The site refused this request (HTTP 403)."),
                                             (500, "Public retrieval stopped (HTTP 500).")])
def test_a_withdrawn_document_is_told_apart_from_a_refused_request(ask, web, status, sentence):
    web.add("docs.example", "/gone.pdf", "x", status=status)
    task = ask("Find the PDF at http://docs.example/gone.pdf and find the zebra page numbers.")
    assert task["status"] == "partial" and sentence in said(task) and "p. 1" not in said(task)
    assert not task["result"]["assistance"]


def test_a_link_that_ends_a_sentence_does_not_swallow_the_request_after_it():
    """The link pattern takes the full stop with it; the sentence boundary it marked must survive."""
    for words in ("Find the PDF at http://docs.example/a.pdf. Save it in my work folder on laptop.",
                  "Find the PDF at http://docs.example/a.pdf, save it in my work folder on laptop.",
                  "Find the PDF at http://docs.example/a.pdf and save it in my work folder on laptop."):
        g = assistance.goal(words)
        assert (g["urls"], g["save"], g["target"]) == (["http://docs.example/a.pdf"], True, ["work", "laptop"]), words
    g = assistance.goal("Find the PDF at http://docs.example/a.pdf. Save it in my work folder on laptop and open it.")
    assert (g["save"], g["open"], g["target"]) == (True, True, ["work", "laptop"])
    # a link in the middle of a sentence adds no boundary: "do not" still governs what follows it
    g = assistance.goal("Find the PDF but do not, at http://docs.example/a.pdf save it in my work folder on laptop.")
    assert g["save"] is False
