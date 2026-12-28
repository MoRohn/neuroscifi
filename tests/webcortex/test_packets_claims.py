"""Nearby inputs that could still end `completed` without the claim being established. Every host is invented."""
import pytest

import test_packets_identity as identity
import test_packets_meetings as base
from neuroscifi.webcortex import assistance, navigation

ask = base.ask
paper, publish, rows, said, separate, used = base.paper, base.publish, base.rows, base.said, base.separate, base.used
lines, one = identity.lines, identity.one
PACKET, LATEST, LIST = identity.PACKET, identity.LATEST, identity.LIST
AGENDA = "Elm City Council Agenda December 8, 2026"


# ---- nothing beside the files vanishes ----

@pytest.mark.parametrize("extra,sentence", [
    ('<a href="/doc/2">Public hearing report</a>', "1 of 2 listed attachments retrieved."),
    ('<a href="/2.pdf">Agenda item 2 contract</a>', "1 of 2 listed attachments retrieved."),
    ('<a href="/doc/2">Public comment letters</a>', "could not tie to the set: Public comment letters"),
    ('<a href="/x?token=abc">Ferry contract</a>', "Ferry contract (not opened)"),
    ('<a href="javascript:openDoc(2)">Ferry contract</a>', "Ferry contract (not opened)"),
    ('<a href="#" onclick="openDoc(2)">Ferry contract</a>', "Ferry contract (not opened)"),
    ('<aside><h2>Supporting documents</h2><a href="/doc/2">Ferry contract</a></aside>', "could not tie to the set: Ferry contract"),
    ('<a style="display:none" href="/2.pdf">Ferry contract</a>', "Ferry contract (not opened)"),
    ('<a href="/2.pdf">Planning Commission agenda</a>', "could not tie to the set: Planning Commission agenda"),
])
def test_a_link_on_the_meetings_page_never_vanishes(ask, web, extra, sentence):
    separate(web, ("/1.pdf", "Item 1 staff report"), files={"/1.pdf": paper("Report")}, extra=f"<div>{extra}</div>")
    for path in ("/doc/2", "/2.pdf"):
        web.add("records.example", path, "x", status=404)
    task = ask(LATEST)
    assert task["status"] == "partial" and "complete set" not in said(task) and sentence in said(task), said(task)


@pytest.mark.parametrize("path,label", [("/2.pdf", "Approval of previous minutes"), ("/doc/2", "Ferry contract")])
def test_a_link_in_the_meetings_row_never_vanishes(ask, web, path, label):
    publish(web, "records.example", rows(("December 8, 2026", "Regular Meeting", ("/a.pdf", "Agenda"), ("/1.pdf", "Item 1 staff report"), (path, label))),
            {"/a.pdf": paper(AGENDA), "/1.pdf": paper("Report"), path: 404})
    task = ask(LATEST)
    assert task["status"] == "partial" and label in said(task) and "complete set" not in said(task), said(task)


def test_site_links_beside_the_files_do_not_open_the_set(ask, web):
    links = "".join(f'<a href="/{n}">{t}</a> ' for n, t in enumerate((
        "Watch online", "Accessibility", "Contact us", "Privacy", "Translate this page", "Back to all meetings", "Share", "Minutes")))
    separate(web, *base.THREE, files={p: paper(t) for p, t in base.THREE}, extra=f"<p>{links}</p>")
    task = ask(LATEST)
    assert task["status"] == "completed" and "3 of 3 listed attachments retrieved." in said(task), said(task)
    assert not web.requests_to("records.example", "/0")


def test_the_plain_table_of_a_meeting_is_complete(ask, web):
    publish(web, "records.example", '''<table><tr><th>Date</th><th>Agenda</th><th>Packet</th><th>Minutes</th></tr>
        <tr><td>December 8, 2026</td><td><a href="/a.pdf">Agenda</a></td><td><a href="/p.pdf">Packet</a></td><td><a href="/m.pdf">Minutes</a></td></tr>
        </table>''', {"/p.pdf": paper(PACKET), "/a.pdf": paper(AGENDA)})
    task = ask(LATEST)
    assert task["status"] == "completed" and used(task) == "http://records.example/p.pdf", said(task)


# ---- a place inside a longer place ----

VIRGINIA = f"Find the latest meeting packet for Elm City Council, Virginia at {LIST}."


@pytest.mark.parametrize("cover,name", [
    ("Elm City Council, West Virginia Agenda Packet December 8, 2026", "Meeting"), (PACKET, "Elm City Council (West Virginia)"),
    ("Elm City Council Agenda Packet December 8, 2026, City Hall, Virginia Beach", "Meeting"),
])
def test_a_place_inside_a_longer_place_is_not_that_place(ask, web, cover, name):
    one(web, cover, name=name)
    task = ask(VIRGINIA)
    assert task["status"] == "partial", said(task)


@pytest.mark.parametrize("cover", ["Elm City Council, Virginia Agenda Packet December 8, 2026",
                                   "Elm City Council, State of Virginia Agenda Packet December 8, 2026",
                                   "Elm City Council Agenda Packet December 8, 2026, 1 Main St, Elm Virginia 12345"])
def test_the_named_place_is_recognized(ask, web, cover):
    one(web, cover)
    assert ask(VIRGINIA)["status"] == "completed"


# ---- what the cover says ----

@pytest.mark.parametrize("sentence", ["The agenda packet is available for inspection at City Hall.",
                                      "Copies of the agenda packet may be obtained from the clerk."])
def test_a_stock_sentence_does_not_make_an_agenda_the_packet(ask, web, sentence):
    web.add("records.example", "/a.pdf", lines(AGENDA, sentence), content_type="application/pdf")
    task = ask("Find the latest meeting packet for Elm City Council at http://records.example/a.pdf.")
    assert task["status"] == "partial" and "The full meeting packet is unconfirmed." in said(task), said(task)
    one(web, lines(AGENDA, sentence))
    assert "The cover says agenda; the publisher's listing calls this file the packet." in said(ask(LATEST))


def test_one_items_report_is_not_the_packet(ask, web):
    one(web, lines("Elm City Council Staff Report", "Agenda Item 4, Meeting of December 8, 2026"))
    task = ask(LATEST)
    assert task["status"] == "partial" and "The full meeting packet is unconfirmed." in said(task), said(task)


# ---- the latest of a longer listing ----

def listing(web, days, link=""):
    publish(web, "records.example", rows(*((d, "Meeting", (f"/{n}.pdf", "Agenda packet")) for n, d in enumerate(days))) + link,
            {f"/{n}.pdf": paper(f"Elm City Council Agenda Packet {d}") for n, d in enumerate(days)})


@pytest.mark.parametrize("link", ['<a href="/p2">2</a> <a href="/p3">3</a>', '<a href="/p9">Last</a>',
                                  '<a href="/p2" aria-label="Next page"><i></i></a>', '<a href="/p2"><img alt="Next page" src="/n.png"></a>',
                                  '<a href="/2026">2026 Meetings</a>', '<a href="#">Next</a>'])
def test_every_kind_of_pager_is_seen(ask, web, link):
    listing(web, ("December 1, 2025",), link)
    task = ask(LATEST)
    assert task["status"] == "partial" and "Later pages of the listing were not read." in said(task), said(task)


def test_an_old_latest_meeting_is_a_limit_without_any_pager(ask, web):
    listing(web, ("April 7, 2020", "March 3, 2020"))
    task = ask(LATEST)
    assert task["status"] == "partial" and "The latest meeting listed here is from 2020-04-07, more than six months before you asked" in said(task), said(task)


def test_an_oldest_first_listing_says_where_it_ends(ask, web):
    listing(web, ("November 3, 2026", "December 8, 2026"))
    task = ask(LATEST)
    assert task["status"] == "completed" and "The listing runs oldest first and ends at 2026-12-08; I saw no link to a later page." in said(task), said(task)
    listing(web, ("November 3, 2026", "December 8, 2026"), '<a href="/p2">2</a>')
    task = ask(LATEST)
    assert task["status"] == "partial" and "Later pages of the listing were not read." in said(task), said(task)
    listing(web, ("March 3, 2020", "April 7, 2020"))
    task = ask(LATEST)
    assert task["status"] == "partial" and "more than six months before you asked" in said(task), said(task)
    listing(web, ("November 3, 2026", "December 8, 2026", "January 5, 2027"))
    task = ask(LATEST)
    assert task["status"] == "completed" and "oldest first" not in said(task), said(task)


# ---- the words ----

def test_a_council_of_governments_is_another_body():
    assert not navigation.names("Elm County Council of Governments Agenda", "Elm County Council")
    assert navigation.names("Elm County Council of December 8", "Elm County Council")


def test_a_language_that_orders_dates_is_still_a_guess(ask, web):
    web.add("records.example", "/list", f'<html lang="es"><body>{rows(("8/12/2026", "Meeting", ("/a.pdf", "Agenda packet")))}</body></html>')
    web.add("records.example", "/a.pdf", paper("Elm City Council Agenda Packet 8/12/2026"), content_type="application/pdf")
    task = ask(LATEST)
    assert task["status"] == "partial" and "can be read two ways" in said(task), said(task)


@pytest.mark.parametrize("words", ["the latest council meeting packet", "the latest city council packet", "the latest school board packet"])
def test_a_kind_of_body_is_not_a_named_body(ask, web, words):
    one(web, PACKET)
    assert assistance.goal(f"Find {words} at {LIST}.")["body"] == ""
    task = ask(f"Find {words} at {LIST}.")
    assert task["status"] == "partial" and "You did not name the public body" in said(task), said(task)


def test_a_day_named_after_the_packet_is_not_dropped():
    g = assistance.goal(f"Find the latest Elm City Council packet at {LIST} and check the 3/4/2026 meeting.")
    assert g["when"] == ["unclear", "3/4/2026"]
    g = assistance.goal(f"Find the Elm City Council packet at {LIST} and check the December 8, 2026 meeting.")
    assert g["when"] == ["on", "2026-12-08"]


def test_a_readable_agenda_is_not_called_unreadable(ask, web):
    publish(web, "records.example", rows(("December 8, 2026", "Meeting", ("/a.pdf", "Agenda"), ("/1.pdf", "Item 1 staff report"))),
            {"/a.pdf": paper("Oak Water Board Agenda December 8, 2026"), "/1.pdf": paper("Report")})
    task = ask(LATEST)
    assert task["status"] == "partial" and "The agenda could not be read" not in said(task) and "does not name Elm City Council" in said(task), said(task)
