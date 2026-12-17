"""Pocket as the entity-centred shell (package 3C; docs/ui/PRESENCE_ARCHITECTURE.md §3.1, §3.3, §4, §6): one
destination at a time from the address, a header with only the brain icon, the attention chip and the menu button, the
Presence page with the entity as its hero and the research form as its composer, and every page through one menu in
four groups. In a real browser under the real CSP; the engine comes from NSF_E2E_BROWSERS (ADR-107)."""
from contextlib import closing
import json
import re
import time
from urllib.parse import urljoin

import pytest
from playwright.sync_api import expect

import nav
from conftest import SHOTS, clear_kept_pairing, pair
from neuroscifi.instance import store
from neuroscifi.webcortex import state
from test_pocket_research_e2e import QUESTION, Spark, ask, unlock

POCKET = [e for e in nav.destinations() if e["app"] == "pocket"]
CONSOLE_ONLY = sorted({e["id"] for e in nav.destinations() if e["app"] == "console"} - {e["id"] for e in POCKET})
# What an unpaired Pocket may open: every destination but Research and Voice, which the Spark has to allow
OPEN = [e["id"] for e in POCKET if not e["needs"]]
NOT_ALLOWED = "Research is not available from your machine."
INVITE = "abcdefghijklmnop1234"

VISIBLE = r"""root => {
  const shown = e => { if (!e.checkVisibility({visibilityProperty: true, opacityProperty: true})) return false;
    const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1; };
  const name = e => e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + [...e.classList].join('.');
  return [...root.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]:not([tabindex="-1"]), span, p')]
    .filter(shown).filter(e => e.matches('a, button, input, select, textarea, summary, [tabindex]') || e.id).map(name);
}"""


def at(url, address):
    return urljoin(url, address)


def landed(page, dest):
    expect(page.locator(f"html[data-view='{dest}']")).to_have_count(1)


def section_of(dest):
    return next(e for e in POCKET if e["id"] == dest)["sections"][0]


def menu_closed(page):
    expect(page.locator("#menu")).to_be_hidden()
    expect(page.locator("html.shell-modal")).to_have_count(0)


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


def research_on(bridge, tmp_path):
    """The plain e2e bridge with an individual whose owner allows research from paired devices."""
    instance = tmp_path / "individual.sqlite"
    with closing(store.create(instance, time.time())) as db:
        state.set_config(db, {"enabled": True, "pocket_research": True}, time.time())
    bridge.server.instance_db = str(instance)


# ---- addresses (§3.1) ------------------------------------------------------------------------------------------------

ADDRESSES = [("", "presence", None), ("#", "presence", None), ("#presence", "presence", None),
             ("#workspace", "field", None), ("#sensor", "field", "sensor"), ("#mark", "field", "mark"),
             ("#review", "field", "review"), ("#localmem", "localmem", None), ("#evening", "evening", None),
             ("#spark", "spark", None), ("#appearance", "appearance", None), ("#goal", "field", "goal"),
             ("#main", "presence", None), ("#nosuch", "presence", None)]


@pytest.mark.parametrize("address,dest,anchor", ADDRESSES, ids=[a or "empty" for a, _, _ in ADDRESSES])
def test_every_old_address_opens_the_page_that_holds_it(bridge, new_page, address, dest, anchor):
    """Each destination's address, each old in-page anchor (#sensor, #mark, #review open the Field session at that
    section, its heading focused and clear of the band) and any id inside a page opens that page alone; #main (an
    old bookmark) and an unknown name open Presence, and the address says so."""
    page = new_page(reduced_motion="reduce")         # scrolled at once, so the place is measured where it stays
    page.goto(at(bridge.url, "/" + address))
    landed(page, dest)
    expect(page.locator(f"#{section_of(dest)}")).to_be_visible()
    for other in POCKET:
        if other["id"] != dest:
            for s in other["sections"]:
                expect(page.locator(f"#{s}")).to_be_hidden()
    if anchor:
        expect(page.locator(f"#{anchor}")).to_be_in_viewport()
    if anchor in PARTS:
        heading = page.locator(f"#{anchor} > h2")
        expect(heading).to_be_focused()
        band = page.locator("#stageAdjacent").bounding_box()
        assert heading.bounding_box()["y"] >= band["y"] + band["height"] - 0.5, (heading.bounding_box(), band)
    if address in ("#main", "#nosuch"):
        assert page.evaluate("location.hash") == "#presence"
    assert page.problems == [], page.problems


def test_the_installed_app_s_shortcuts_and_the_pair_nudge_land_on_their_pages(bridge, new_page):
    page = new_page()
    page.goto(bridge.url)
    manifest = page.evaluate("fetch('/manifest.webmanifest').then(r => r.json())")
    want = {"/#workspace": ("field", "workspace"), "/#mark": ("field", "mark"), "/#sensor": ("field", "sensor")}
    assert [s["url"] for s in manifest["shortcuts"]] == list(want)
    for url, (dest, section) in want.items():
        page.goto(at(bridge.url, url))
        landed(page, dest)
        expect(page.locator(f"#{section}")).to_be_in_viewport()
    page.goto(bridge.url)
    landed(page, "presence")
    page.locator("#pairnudge a[href='#spark']").click()       # "Enter it under Your machine"
    landed(page, "spark")
    expect(page.locator("#code")).to_be_visible()
    expect(page.locator("#h-spark")).to_be_focused()
    assert page.problems == [], page.problems


def test_a_query_string_is_not_a_route(bridge, new_page):
    page = new_page()
    page.goto(at(bridge.url, "/?utm=1#evening"))
    landed(page, "evening")
    assert page.evaluate("location.search") == "?utm=1"
    page.goto(at(bridge.url, "/?utm=1"))
    landed(page, "presence")
    assert page.problems == [], page.problems


@pytest.mark.parametrize("address", ["#research", "#researchview", "#voice"])
def test_an_unpaired_pocket_opens_presence_with_the_nudge_for_what_a_spark_must_allow(bridge, new_page, address):
    """§3.1: not paired, whether a Spark allows Research or Voice is not known (isAllowed null). Their addresses (a
    reload, a bookmark, the notification's /#research with Pocket closed) open Presence with the pairing nudge, the
    address says #presence, and nothing says that a Spark refused: none was asked."""
    page = new_page()
    page.goto(at(bridge.url, "/" + address))
    landed(page, "presence")
    assert page.evaluate("location.hash") == "#presence"
    expect(page.locator("#pairnudge")).to_be_visible()
    expect(page.locator("#researchmsg")).to_have_text("")
    expect(page.locator("#research")).to_be_hidden()
    expect(page.locator("#voice")).to_be_hidden()
    assert page.problems == [], page.problems


@pytest.mark.parametrize("address", ["#research", "#researchview"])
def test_research_asked_for_before_pairing_opens_once_the_pairing_allows_it(spark, new_page, address):
    """A reload, a bookmark or the notification's /#research before the pairing is made (or restored from the vault):
    Presence with the nudge, then Research once the Spark has allowed it, and no refusal is left behind."""
    page = new_page()
    page.goto(at(spark.url, "/" + address))
    landed(page, "presence")
    expect(page.locator("#researchnote")).to_have_text("")
    pair(page)                                         # on Your machine, where pairing happens
    landed(page, "research")
    assert page.evaluate("location.hash") == "#research"
    expect(page.locator("#researchnote")).not_to_have_text(NOT_ALLOWED)
    expect(page.locator("#researchmsg")).not_to_have_text(NOT_ALLOWED)
    assert page.problems == [], page.problems


def test_a_research_request_kept_before_pairing_is_dropped_on_any_other_page(spark, new_page):
    """The request an unpaired #research leaves behind holds only on the straight path (Presence, Your machine, Pair).
    Gone to Memory instead, unlocking the vault there (whose saved findings let Research open) keeps the person on
    Memory."""
    first = new_page()
    first.goto(spark.url)
    pair(first)
    ask(first)
    spark.work()
    expect(first.locator("#researchmsg")).to_contain_text("Completed", timeout=45_000)
    unlock(first)
    nav.go(first, "research")
    first.get_by_role("button", name="Save for offline").click()
    expect(first.locator("#researchsaved li")).to_have_count(1)
    clear_kept_pairing(first)                          # the browser cleared the pairing it kept (Day 1 O-3)
    page = first.context.new_page()                    # another tab of the same browser: the vault, not the pairing
    first.close()
    problems = []
    page.on("pageerror", lambda e: problems.append(str(e)))
    page.goto(at(spark.url, "/#research"))
    landed(page, "presence")
    expect(page.locator("#pairnudge")).to_be_visible()
    nav.go(page, "localmem")
    unlock(page)
    expect(page.locator("#researchsaved li")).to_have_count(1)                # the saved findings are back
    expect(page.locator("#menu [data-dest='research']")).to_have_count(1)    # and Research may open now
    page.wait_for_timeout(500)
    landed(page, "localmem")
    assert page.evaluate("location.hash") == "#localmem"
    assert problems == [], problems


def test_a_research_request_kept_before_pairing_is_dropped_when_the_spark_says_no(spark, new_page):
    """The Spark's refusal ends the request an unpaired #research left behind: when its owner turns research on later,
    Research is offered in the menu and nothing opens by itself."""
    with closing(store.connect(spark.instance)) as db:
        state.set_config(db, {"enabled": True, "pocket_research": False, "min_domain_interval": 0.0}, time.time())
    page = new_page()
    page.goto(at(spark.url, "/#research"))
    landed(page, "presence")
    pair(page)                                         # on Your machine; the Spark answers that research is off
    landed(page, "spark")
    page.locator("#menuBtn").click()
    expect(page.locator("#menu [data-dest='spark']")).to_be_visible()
    expect(page.locator("#menu [data-dest='research']")).to_be_hidden()
    page.keyboard.press("Escape")
    with closing(store.connect(spark.instance)) as db:
        state.set_config(db, {"enabled": True, "pocket_research": True, "min_domain_interval": 0.0}, time.time())
    page.locator("#refresh").click()
    page.locator("#menuBtn").click()
    expect(page.locator("#menu [data-dest='research']")).to_be_visible(timeout=20_000)
    page.keyboard.press("Escape")
    page.wait_for_timeout(500)
    landed(page, "spark")
    assert page.evaluate("location.hash") != "#research"
    # the only console lines are the browser's own reports of the Spark's refusals (research was off)
    assert all(p == "Failed to load resource: the server responded with a status of 404 (Not Found)"
               for p in page.problems), page.problems


def test_a_paired_spark_without_research_refuses_its_address_in_its_own_words(bridge, new_page):
    """Paired with a Spark whose owner has research off, the Spark has answered: #research opens Presence and the
    page's note where the ask box stands says the Spark's own words (the ask box itself is not shown: it cannot send).
    Forgetting the pairing and pairing again leaves none of them."""
    page = new_page()
    page.goto(bridge.url)
    pair(page)
    page.evaluate("location.hash = '#research'")
    landed(page, "presence")
    assert page.evaluate("location.hash") == "#presence"
    expect(page.locator("#researchnote")).to_have_text(NOT_ALLOWED)
    expect(page.locator("#researchnote")).to_be_visible()
    expect(page.locator("#researchform")).to_be_hidden()
    nav.go(page, "spark")
    with page.expect_navigation():                  # Forget reloads the page: pair again only after it has
        page.locator("#unpair").click()
    expect(page.locator("#linkstate")).to_have_text("Phone only")
    bridge.invite("test-only")
    pair(page)
    nav.go(page, "presence")
    expect(page.locator("#researchnote")).to_have_text("")
    expect(page.locator("#researchmsg")).to_have_text("")
    assert page.problems == [], page.problems


# the Field session's parts that an address opens at their own place (the manifest's shortcuts among them)
PARTS = ("sensor", "mark", "review")


def test_an_address_to_a_part_of_the_open_page_focuses_its_heading(bridge, new_page):
    """#sensor, #mark and #review while Field session is already open focus the part's heading, as they do from
    another page or on load (the shell only scrolls there when the page does not change)."""
    page = new_page(reduced_motion="reduce")
    page.goto(bridge.url)
    nav.go(page, "field")
    for part in PARTS:
        page.evaluate("id => { location.hash = '#' + id; }", part)
        expect(page.locator(f"#{part} > h2")).to_be_focused()
        expect(page.locator(f"#{part} > h2")).to_be_in_viewport()
        landed(page, "field")
    assert page.problems == [], page.problems


def test_an_unpaired_address_to_the_push_box_lands_on_spark_s_heading(bridge, new_page):
    """/#pushbox (the push switch's place) on load, not paired: Your machine opens, where pairing happens, and its heading
    has the focus, not the page's body (the box itself is not shown, so it cannot take the focus)."""
    page = new_page()
    page.goto(at(bridge.url, "/#pushbox"))
    landed(page, "spark")
    expect(page.locator("#pushbox")).to_be_hidden()
    expect(page.locator("#h-spark")).to_be_focused()
    assert page.problems == [], page.problems


def test_every_id_inside_a_page_routes_by_hashchange(bridge, new_page):
    """Each element id inside a destination's sections, set one after the other in one tab as a link or code would,
    opens its page: the sweep waits for each route before the next address (a page changed faster than it routes is
    not what a person does)."""
    page = new_page()
    page.goto(bridge.url)
    landed(page, "presence")
    ids = page.evaluate("""sections => sections.flatMap(([dest, s]) => [...(document.getElementById(s)?.querySelectorAll('[id]')
        ?? [])].map(e => [dest, e.id]))""", [[e["id"], s] for e in POCKET if not e["needs"] for s in e["sections"]])
    assert len(ids) >= 90, len(ids)                    # about ninety ids today
    for dest, anchor in ids:
        page.evaluate("id => { location.hash = '#' + id; }", anchor)
        landed(page, dest)
        assert page.evaluate("location.hash") == "#" + anchor
    assert page.problems == [], page.problems


def test_sense_and_the_notices_are_found_by_searching(bridge, new_page):
    """Sense has no menu entry of its own (decision PRESENCE-NAV-POCKET: it would open the same page as Field session):
    searching "sense" opens Field session, where it is. Searching "notify" opens Your machine, which holds the notices'
    switches (inventory rows pocket.research.notify and pocket.research.push, target #spark)."""
    page = new_page()
    page.goto(bridge.url)
    for query, dest, holds in (("sense", "field", "#sensor"), ("notify", "spark", "#spark #notifyswitch")):
        page.locator("#menuBtn").click()
        page.locator("#menuSearch").fill(query)
        page.keyboard.press("Enter")
        menu_closed(page)
        landed(page, dest)
        expect(page.locator(holds)).to_have_count(1)
        if query == "sense":
            expect(page.locator("#sensor")).to_be_visible()     # shown with Field session
    expect(page.locator("#menu [data-dest]")).not_to_have_count(0)
    expect(page.locator("#menu [data-dest]").get_by_text("Sense", exact=True)).to_have_count(0)   # no entry named Sense
    assert page.problems == [], page.problems


# ---- #pair= (§3.1 rule 2) --------------------------------------------------------------------------------------------

def test_a_pair_link_fills_the_code_opens_your_spark_and_leaves_no_code_behind(bridge, new_page):
    page = new_page()
    page.goto(at(bridge.url, "/#pair=" + INVITE))
    landed(page, "spark")
    expect(page.locator("#code")).to_have_value(INVITE)
    expect(page.locator("#pairform button")).to_be_focused()
    assert page.evaluate("location.hash") == "#spark"
    assert INVITE not in page.evaluate("location.href")
    page.go_back()                                    # the tab's only entry before it is the blank page, not the code
    assert INVITE not in page.url
    assert page.problems == [], page.problems


def test_a_pair_link_opened_while_pocket_is_open_does_the_same(bridge, new_page):
    page = new_page()
    page.goto(bridge.url)
    landed(page, "presence")
    page.evaluate("code => { location.hash = '#pair=' + code; }", INVITE)   # a QR code opened in the same tab
    landed(page, "spark")
    expect(page.locator("#code")).to_have_value(INVITE)
    expect(page.locator("#pairform button")).to_be_focused()
    expect(page.locator("#pairnudge")).to_be_hidden()
    assert page.evaluate("location.hash") == "#spark"
    page.go_back()
    landed(page, "presence")
    assert INVITE not in page.url
    page.go_forward()
    landed(page, "spark")
    assert INVITE not in page.url
    assert page.problems == [], page.problems


# ---- the header (§6.1) -----------------------------------------------------------------------------------------------

def test_the_header_holds_only_the_brain_icon_the_chip_and_the_menu(bridge, new_page):
    page = new_page()
    page.goto(bridge.url)
    landed(page, "presence")
    header = page.locator("header")
    assert header.evaluate(VISIBLE) == ["#emblem", "#menuBtn"]       # the entity is the page's hero, the chip unlit
    expect(page.locator("#emblem")).to_have_accessible_name("NeuroSciFi")
    expect(page.locator("#emblem")).to_have_accessible_description("Back to Presence")
    expect(page.locator("#emblem")).to_have_attribute("aria-current", "page")
    expect(page.get_by_role("heading", name="Pocket", level=1)).to_be_attached()
    box = page.locator("#linkstate").bounding_box()                  # the chip's words, read by tests and screen readers
    assert box["width"] <= 1 and box["height"] <= 1, box
    expect(page.locator("#linkstate")).to_have_text("Phone only")
    nav.go(page, "localmem")                                          # a Control page: the entity in the header
    assert header.evaluate(VISIBLE) == ["#emblem", "button.pc-toggle", "#menuBtn"]
    expect(page.locator("#emblem")).not_to_have_attribute("aria-current", "page")
    page.context.set_offline(True)                                    # the link state says something is wrong
    expect(page.locator("#attention")).to_be_visible()
    expect(page.locator("#attention")).to_contain_text("Phone only · offline")
    page.locator("#attention").click()
    page.locator("#attentionItems a", has_text="Go to Your machine").click()
    landed(page, "spark")
    page.context.set_offline(False)
    expect(page.locator("#attention")).to_be_hidden()
    assert page.problems == [], page.problems


def test_pocket_s_chip_refits_when_its_words_change_outside_the_shell(bridge, new_page):
    """REVIEW_CW2 H1, Pocket's header (the same shell.mjs as the console's): words that a page translation or an
    extension changes in place are measured again, and the chip keeps 8 px from the entity in the header without a
    "ResizeObserver loop" error."""
    page = new_page(820, 900, reduced_motion="reduce")
    page.add_init_script("window.__errors = []; addEventListener('error', (e) => window.__errors.push(String(e.message)));")
    page.goto(bridge.url)
    landed(page, "presence")
    nav.go(page, "localmem")                                          # a Control page: the entity in the header
    page.context.set_offline(True)
    chip = page.locator("#attention")
    expect(chip).to_contain_text("Phone only · offline")
    page.wait_for_timeout(300)
    assert not chip.evaluate("c => c.hasAttribute('data-crowded')")     # the words shown before
    page.evaluate("(s) => { document.querySelector('#attention .shell-chip-text').firstChild.data = s; }",
                  "Nur Telefon, keine Verbindung zum Spark, Notizen bleiben hier")
    page.wait_for_timeout(1000)                                        # WebKit's rendering updates: up to ~0.5 s apart
    host = page.locator('header > [data-stage="compact"]').bounding_box()
    pill = chip.bounding_box()
    assert host["x"] + host["width"] + 8 <= pill["x"] + 0.5, (host, pill)
    page.context.set_offline(False)
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems


def test_an_observation_to_review_lights_the_chip_and_goes_to_review(bridge, new_page):
    page = new_page()
    page.goto(bridge.url)
    nav.go(page, "field")
    page.locator('[data-tag="walk"]').click()
    expect(page.locator("#draft")).to_have_text("activity · walk")
    nav.go(page, "spark")
    expect(page.locator("#attention")).to_contain_text("1 to review")
    page.locator("#attention").click()
    page.locator("#attentionItems a", has_text="Go to Field session").click()
    landed(page, "field")
    expect(page.locator("#review")).to_be_in_viewport()
    page.locator("#drop").click()
    expect(page.locator("#attention")).to_be_hidden()
    assert page.problems == [], page.problems


# ---- the menu (§6.2) -------------------------------------------------------------------------------------------------

def test_the_menu_lists_pocket_s_pages_in_four_groups_and_nothing_owner_only(bridge, new_page):
    page = new_page()
    page.goto(bridge.url)
    expect(page.locator("nav[aria-label='Sections']")).to_have_count(0)
    expect(page.locator("nav:visible, [role=navigation]:visible")).to_have_count(0)   # until the menu opens
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    expect(page.locator("#menu .shell-group-title[id^='menuGroup']:visible")).to_have_text(
        ["Presence", "Workspace", "Mind", "System"])
    shown = page.locator("#menu a.shell-entry[data-dest]:visible").evaluate_all("as => as.map(a => a.dataset.dest)")
    assert sorted(shown) == sorted(OPEN), shown
    for dest in CONSOLE_ONLY:
        expect(page.locator(f"#menu [data-dest='{dest}']")).to_have_count(0)
    # Research and Voice are in the document from the start, with today's ids, hidden until the Spark allows them
    for link, dest in (("#navresearch", "research"), ("#navvoice", "voice")):
        expect(page.locator(f"#menu {link}[data-dest='{dest}']")).to_have_count(1)
        expect(page.locator(link)).to_be_hidden()
    expect(page.locator("#menu a[aria-current='page']")).to_have_attribute("data-dest", "presence")
    page.keyboard.press("Escape")
    menu_closed(page)
    assert page.problems == [], page.problems


def test_research_and_voice_appear_in_the_menu_once_the_spark_allows_them(spark, new_page):
    page = new_page()
    page.goto(spark.url)
    pair(page)
    page.locator("#menuBtn").click()
    expect(page.locator("#navresearch")).to_be_visible()
    expect(page.locator("#navvoice")).to_be_visible()
    expect(page.locator("#navresearch svg.pc-ind")).to_have_count(1)    # the indicator in the entry's slot (O9 (a))
    page.locator("#navresearch").click()
    landed(page, "research")
    menu_closed(page)
    # a Spark that offers no voice: the entry stays hidden, and its address opens Presence
    other = new_page(routed=True)                  # WebKit's page.route does not see a worker-controlled page
    other.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                           body=json.dumps({"voice": False})))
    other.goto(spark.url)
    spark.bridge.invite("test-only")                 # an invitation pairs one device
    pair(other)
    other.locator("#menuBtn").click()
    expect(other.locator("#navresearch")).to_be_visible()
    expect(other.locator("#navvoice")).to_be_hidden()
    other.keyboard.press("Escape")
    menu_closed(other)
    other.evaluate("location.hash = '#voice'")
    landed(other, "presence")
    assert page.problems == [] and other.problems == [], (page.problems, other.problems)


# ---- the composer: send from a fresh page ----------------------------------------------------------------------------

def test_send_from_presence_without_visiting_research_first(spark, new_page):
    page = new_page()
    page.goto(spark.url)
    pair(page)
    page.locator("#emblem").click()
    landed(page, "presence")
    expect(page.locator("#researchform")).to_be_visible()
    expect(page.locator("#researchhelp")).to_be_hidden()      # the privacy sentence is on Your machine (O27), not here
    page.locator("#objective").fill("Zephyr compiler release notes")
    page.locator("#researchsubmit").click()
    expect(page.locator("#researchmsg")).to_contain_text("Queued on your machine")
    # the report no longer opens by itself (ADR-149): Presence and its entity stay, the bubble holds the question
    landed(page, "presence")
    expect(page.locator("#researchform .ask-you")).to_have_text("Zephyr compiler release notes")
    expect(page.locator("#researchview")).to_be_hidden()
    nav.go(page, "spark")
    expect(page.locator("#researchhelp")).to_have_text(
        "Your Neuro agent researches the public web and reports with sources. Pocket only sends the question.")
    assert page.problems == [], page.problems


# ---- Research with the composer fixed over it (RESPONSIVE_SPEC §2.6, §3.5, §7.2; WCAG 2.2 2.4.11) -----------------------

# the focused element's box, the composer's top and, on a phone or tablet held upright, the band's bottom
CLEAR = """() => { const a = document.activeElement.getBoundingClientRect();
    const ask = document.getElementById('researchform').getBoundingClientRect();
    const band = document.getElementById('stageAdjacent').getBoundingClientRect();
    return {id: document.activeElement.id || document.activeElement.textContent.slice(0, 40), top: a.top,
            bottom: a.bottom, ask: ask.top, band: band.bottom}; }"""
RESEARCH_SIZES = [(320, 568), (360, 640), (390, 844), (820, 1180)]


@pytest.mark.parametrize("size", RESEARCH_SIZES, ids=[f"{w}x{h}" for w, h in RESEARCH_SIZES])
def test_research_keeps_focus_and_its_last_line_clear_of_the_composer(spark, new_page, size):
    """After a question is sent and answered (the composer's status line has grown it), every control of Research is
    reached by Tab with its box between the band and the composer, the task's Open and Refresh questions take a real
    click (nothing lies over them), and the report's last line scrolls above the composer. The notices' switch, on
    Your machine, is reached and clicked the same way."""
    w, h = size
    page = new_page(w, h, reduced_motion="reduce")
    page.goto(spark.url)
    pair(page)
    def walk():
        page.locator("#researchtitle").focus()
        seen = []
        for _ in range(80):
            page.keyboard.press("Tab")
            if not page.evaluate("document.getElementById('research').contains(document.activeElement)"):
                break
            box = page.evaluate(CLEAR)
            seen.append(box["id"])
            assert box["bottom"] <= box["ask"] + 0.5, box
            assert box["top"] >= box["band"] - 0.5 or w >= 600 and h < w, box
        return seen

    ask(page)
    expect(page.locator("#researchmsg")).not_to_be_empty()        # the status line under the form, right after a send
    assert "researchrefresh" in walk()
    spark.work()
    expect(page.locator("#researchmsg")).to_contain_text("Completed", timeout=45_000)
    seen = walk()
    assert "researchrefresh" in seen and any(s.startswith("Open") for s in seen), seen
    page.get_by_role("button", name="Open: " + QUESTION).click()
    # the card was already shown (the question sent opened it): Open is done once the machine's report is drawn and
    # the focus put on it, and that focus scrolls the card into view, undoing a scroll to the end made before it
    # (caught on CI: the last line 1340 px down, the composer at 352)
    expect(page.locator("#researchview")).to_be_focused()
    page.locator("#researchrefresh").click()
    # the scroll to the end and the read in one task, so nothing the page draws falls between them
    last, top = page.evaluate("""() => { window.scrollTo(0, document.documentElement.scrollHeight);
        const kids = [...document.querySelectorAll('#research *')].filter(e => e.checkVisibility()
        && e.getBoundingClientRect().height > 0);
        return [Math.max(...kids.map(e => e.getBoundingClientRect().bottom)),
                document.getElementById('researchform').getBoundingClientRect().top]; }""")
    assert last <= top + 0.5, (last, top)
    nav.go(page, "spark")
    if page.locator("#notifyswitch").is_visible():                 # where this browser can show notifications
        page.locator("#notifyswitch").focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        expect(page.locator("#notifyswitch")).to_be_focused()
        page.locator("#notifyswitch").click(trial=True)
    assert page.problems == [], page.problems


LIVE = """() => { window.__live = []; const regions = [...document.querySelectorAll('[aria-live], [role=status], [role=alert]')];
    const seen = new MutationObserver((records) => { for (const r of records) {
      const region = regions.find((x) => x.contains(r.target)); window.__live.push(region.id || region.className); } });
    for (const r of regions) seen.observe(r, {childList: true, characterData: true, subtree: true}); }"""


def test_a_route_to_research_says_its_page_once(spark, new_page):
    """§6.4: a page change is announced by the focus on its heading; no live region is written again with the words it
    already holds (the worker sentence of Research, the entity's own line)."""
    page = new_page()
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    nav.go(page, "spark")
    page.wait_for_timeout(1600)                     # the entity's announcer has said what it had to say
    # "Paired." has ended (6 s after pairing): on a slower engine its end fell inside the watched time (WebKit, whole file)
    expect(page.locator("#message")).to_be_empty(timeout=8000)
    page.evaluate(LIVE)
    page.evaluate("location.hash = '#research'")
    landed(page, "research")
    expect(page.locator("#researchtitle")).to_be_focused()
    page.wait_for_timeout(1600)
    assert page.evaluate("window.__live") == [], page.evaluate("window.__live")
    assert page.problems == [], page.problems


# ---- without its boot module: the long page, and a notice ------------------------------------------------------------

def test_without_its_boot_module_pocket_is_the_long_page_with_a_notice(bridge, new_page):
    """Should presence/pocket-boot.mjs not load, no page is chosen: the one-page layout goes and every section is
    shown, so pairing, forgetting it and the Field session's Stop stay reachable, and the message bar says what helps."""
    page = new_page(routed=True)
    page.route("**/presence/pocket-boot.mjs", lambda r: r.abort())
    page.goto(bridge.url)
    expect(page.locator("#message")).to_have_text("This page did not load completely. Reload it.")
    expect(page.locator("html.shell-root")).to_have_count(0)
    for section in ("home", "workspace", "sensor", "mark", "review", "localmem", "evening", "spark", "appearance"):
        expect(page.locator(f"#{section}")).to_be_visible()
    pair(page)
    # the notice is not lost to "Paired.": it is back once the confirmation has had its 6 s (fix round 2 of ASK-B, L8)
    expect(page.locator("#message")).to_have_text("This page did not load completely. Reload it.", timeout=10_000)
    expect(page.get_by_role("button", name="Forget this pairing and its records")).to_be_visible()
    page.locator("#session summary").click()
    page.locator("#listen").click()
    expect(page.locator("#status")).to_contain_text("Listening")
    page.locator("#stop").click()
    expect(page.locator("#status")).to_have_text("Sensors off")
    assert all("pocket-boot" in p or "Failed to load" in p for p in page.problems), page.problems


# ---- captures: the chip on every page (§6.3), and a page change never stops one --------------------------------------

# the chip's name while a capture is on (shell.mjs, row 3); after Stop a kept sound level may light "1 to review"
CAPTURING = re.compile("Sensing|Microphone|Camera")


def start_listening(page):
    nav.go(page, "field")
    if not page.locator("#session").evaluate("d => d.open"):
        page.locator("#session summary").click()
    page.locator("#listen").click()
    expect(page.locator("#status")).to_contain_text("Listening")
    expect(page.locator("#attention")).to_contain_text("Sensing with the microphone")


def focus_is_sensible(page, dest):
    """Where the focus may be after a stop from the chip: in the chip's list while it is open, else on the chip (its
    opener) when it still shows, else on the open page's heading, or on the page itself where the route had put it
    before the chip was opened (Voice, whose address names its section; WebKit gives the focus back there when the
    list closes); always on something shown."""
    heading = nav.entry("pocket", dest)["heading"]
    for _ in range(50):                    # the list re-renders its rows, then closes when none is left: wait for it
        where = page.evaluate("""() => { const a = document.activeElement;
            return [a.id, !!a.closest('#attentionList'), a.checkVisibility({visibilityProperty: true})]; }""")
        if where[2] and (where[1] or where[0] in ("attention", heading, section_of(dest))):
            return
        page.wait_for_timeout(100)
    raise AssertionError((dest, where))


# Every page of a paired Pocket whose Spark offers research and voice: the six an unpaired device opens, and Research
# and Voice
ALL = [e["id"] for e in POCKET]


def test_sensing_lights_the_chip_on_every_page_and_stop_sensing_works_from_each(spark, new_page):
    page = new_page()
    page.goto(spark.url)
    pair(page)
    for dest in ALL:
        start_listening(page)
        nav.go(page, dest)
        expect(page.locator("#attention")).to_be_visible()
        # first the capture; a sound level kept by the previous Stop may add "1 to review" (", and 1 more")
        expect(page.locator("#attention")).to_have_accessible_name(re.compile("^Sensing with the microphone"))
        page.locator("#attention").click()
        page.locator("#attentionItems button", has_text="Stop sensing").click()
        expect(page.locator("#attention")).not_to_have_accessible_name(CAPTURING)
        focus_is_sensible(page, dest)
        if page.locator("#attentionList").is_visible():          # still open while "1 to review" is listed
            page.keyboard.press("Escape")
        expect(page.locator("#attentionList")).to_be_hidden()
        focus_is_sensible(page, dest)
        landed(page, dest)                                        # stopping moves nobody
        expect(page.locator("#status")).to_have_text("Sensors off")
        expect(page.locator("#sensor")).to_have_attribute("data-live", "no")
    assert page.problems == [], page.problems


def test_a_change_of_page_never_stops_hides_or_restarts_a_capture(spark, new_page):
    page = new_page()
    page.goto(spark.url)
    pair(page)
    start_listening(page)
    # on MediaDevices.prototype: WebKit can collect navigator.mediaDevices' script wrapper, and a counter set on it with
    # it, which would make the 0 below say nothing (test_console_composer_e2e.py COUNT_CAPTURES, package CW)
    page.evaluate("() => { window.__gum = 0; const md = MediaDevices.prototype, g = md.getUserMedia;"
                  " md.getUserMedia = function (...a) { window.__gum++; return g.apply(this, a); }; }")
    for dest in ALL + ["field"]:
        nav.go(page, dest)
        expect(page.locator("#attention")).to_be_visible()
        expect(page.locator("#sensor")).to_have_attribute("data-live", "yes")
        expect(page.locator("#status")).to_contain_text("Listening")
    assert page.evaluate("window.__gum") == 0                        # nothing asked for the microphone again
    page.locator("#stop").click()
    expect(page.locator("#attention")).not_to_have_accessible_name(CAPTURING)
    assert page.problems == [], page.problems


# like a browser's, the recognizer says when it has started (its start event); only then is the microphone on for
# dictation (fix round 2 of ASK-B, M1)
FAKE_RECOGNITION = """(() => {
    class Fake { constructor(){ this.processLocally = false; window.__recognizers = (window.__recognizers || 0) + 1; }
      static async available(o){ return o.processLocally && o.langs.join() === 'en-US' ? 'available' : 'unavailable'; }
      start(){ window.__recognition = this; setTimeout(() => window.__recognition === this && this.onstart && this.onstart(), 50); }
      abort(){ window.__recognition = null; } stop(){ this.onend && this.onend(); } }
    Fake.prototype.processLocally = false;
    window.SpeechRecognition = Fake; })()"""


def test_dictation_and_marking_by_voice_light_the_chip_while_the_microphone_listens(spark, new_page):
    page = new_page(routed=True)
    page.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                         body=json.dumps({"voice": False})))   # where voice is offered,
    page.add_init_script(FAKE_RECOGNITION)                    # the icon is voice mode's (ASK-ANSWERS: voice wins)
    page.goto(spark.url)
    pair(page)
    page.locator("#emblem").click()
    mic = page.locator("#askvoice button")                     # Dictate is the microphone icon's (ASK-ANSWERS)
    expect(mic).to_have_accessible_name("Dictate")             # this Spark offers no voice; the phone dictates
    mic.click()
    expect(page.locator("#attention")).to_have_accessible_name("Microphone on")
    expect(mic).to_have_attribute("data-state", "live")        # the live state on the icon
    nav.go(page, "evening")                                    # the dictation's own visibility rule stops it, not a route
    expect(page.locator("#attention")).to_have_accessible_name("Microphone on")
    page.locator("#attention").click()                         # dictation's own stop, from another page
    page.locator("#attentionItems button", has_text=re.compile("^Stop$")).click()
    expect(page.locator("#attention")).to_be_hidden()
    assert page.evaluate("window.__recognition") is None       # the recognizer was aborted
    expect(page.locator("#h-evening")).to_be_focused()         # nothing left in the list: the page's heading
    nav.go(page, "field")
    page.locator("#mark summary").click()
    page.locator("#speak").click()
    expect(page.locator("#status")).to_have_text("Microphone active · listening for one activity")
    expect(page.locator("#attention")).to_have_accessible_name("Microphone on")
    page.locator("#attention").click()
    page.locator("#attentionItems button", has_text="Stop sensing").click()
    expect(page.locator("#attention")).to_be_hidden()
    expect(page.locator("#status")).to_have_text("Sensors off")
    assert page.problems == [], page.problems


# The voice panel's microphone and the voice check's own capture, put on as their start leaves them (the client or the
# check holding a live fake-device stream, the capture said with `nsf:capture`). The real start asks the Spark for a
# voice session first, which wakes the owner's speech services (voice/hub.py _wake): tests never do that. The stop is
# the real one: the chip runs the panel's own micOff() (voice/web/voice-client.mjs) or the check's (voice-check.mjs).
LIVE_MIC = """async ([source, holder]) => {
    const stream = await navigator.mediaDevices.getUserMedia({audio: true});
    window.__track = stream.getAudioTracks()[0];
    const h = window.__nsfVoice[holder];
    h.stream = stream;
    if (holder === 'client') h.micOn = true;
    window.dispatchEvent(new CustomEvent('nsf:capture', {detail: {source, kind: 'microphone', on: true}})); }"""


@pytest.mark.parametrize("source,holder", [("voice", "client"), ("voice-check", "check")])
def test_the_chip_turns_the_voice_microphone_off_from_another_page(spark, new_page, source, holder):
    """§6.3 row 2, "the path's own stop": a route never stops a capture, so the voice panel's microphone (or the voice
    check's) can still be on after the person leaves Voice; the chip says "Microphone on" on Your machine and its entry
    "Turn the microphone off" (the console's words) ends the track."""
    page = new_page()
    page.goto(spark.url)
    pair(page)
    nav.go(page, "voice")
    page.evaluate(LIVE_MIC, [source, holder])
    nav.go(page, "spark")
    expect(page.locator("#attention")).to_have_accessible_name("Microphone on")
    page.locator("#attention").click()
    page.locator("#attentionItems button", has_text="Turn the microphone off").click()
    expect(page.locator("#attention")).to_be_hidden()
    assert page.evaluate("window.__track.readyState") == "ended"
    expect(page.locator("#h-spark")).to_be_focused()
    landed(page, "spark")
    assert page.problems == [], page.problems


# ---- the one entity, in the host the page's mode calls for (§4.2) ----------------------------------------------------

HOSTS = {"presence": ("#stageHero", "expanded"), "field": ("#stageAdjacent", "normal"),
         "localmem": ("#presence", "compact"), "evening": ("#presence", "compact"), "spark": ("#presence", "compact"),
         "appearance": ("#presence", "compact")}


# Frame-loop starts, counted from the first script of the page on: every requestAnimationFrame callback that is not
# asked for from inside another one starts a loop (the entity's player asks for its next frame from its frame).
COUNT_LOOPS = """(() => { const raf = window.requestAnimationFrame.bind(window); let inFrame = false; window.__loopStarts = 0;
    window.requestAnimationFrame = (cb) => { if (!inFrame) window.__loopStarts++;
      return raf((t) => { inFrame = true; try { cb(t); } finally { inFrame = false; } }); }; })()"""


def test_the_entity_is_one_element_never_restarted_in_the_host_of_each_page(bridge, new_page):
    """The same element in every host, one frame loop at a time, and a change of page starts at most one loop: the
    entity re-plans its drawing for the new host's size class (expanded, normal, compact), which needs frames again
    if its loop had come to rest; the engine is never made again."""
    page = new_page(390, 844)
    page.add_init_script(COUNT_LOOPS)
    page.goto(bridge.url)
    landed(page, "presence")
    page.evaluate("window.__first = document.querySelector('.nsf-presence')")
    for dest in [*OPEN, *reversed(OPEN), "field", "presence"]:
        if page.locator("html").get_attribute("data-view") == dest:
            continue
        page.wait_for_timeout(300)
        before = page.evaluate("[window.__nsfPresence.stats().loopStarts, window.__loopStarts]")
        page.evaluate("dest => { location.hash = dest; }", nav.entry("pocket", dest)["hash"])
        landed(page, dest)
        host, size = HOSTS[dest]
        expect(page.locator(f"{host} > .nsf-presence")).to_have_count(1)
        expect(page.locator(".nsf-presence")).to_have_attribute("data-size", size)
        assert page.evaluate("document.querySelector('.nsf-presence') === window.__first")
        assert page.locator("svg.pc-svg:not(.pc-ind)").count() == 1     # the menu holds the small indicator
        page.wait_for_timeout(300)
        after = page.evaluate("[window.__nsfPresence.stats().loopStarts, window.__loopStarts]")
        assert after[0] - before[0] <= 1, (dest, before, after)
    s = page.evaluate("window.__nsfPresence.stats()")
    assert s["maxConcurrentLoops"] <= 1, s
    assert page.problems == [], page.problems


def test_the_voice_page_holds_the_entity_as_its_hero(spark, new_page):
    page = new_page()
    page.goto(spark.url)
    pair(page)
    nav.go(page, "voice")
    expect(page.locator("#voice [data-stage='hero'] > .nsf-presence")).to_have_count(1)
    expect(page.locator(".nsf-presence")).to_have_attribute("data-size", "expanded")
    nav.go(page, "research")
    expect(page.locator("#stageAdjacent > .nsf-presence")).to_have_count(1)
    assert page.problems == [], page.problems


# ---- the layout of Presence: RESPONSIVE_SPEC §2.3, §2.4, §3.1, §3.5 --------------------------------------------------

def spec(w, h):
    """§2.2-§2.4 by the viewport (portrait phones and a tablet here): the entity, the header, the block's gaps and the
    composer's width (100 % − 2G, up to 640 px on a tablet) and bottom gap (max(16, 8svh))."""
    phone = w < 600
    target = min(.56 * w, .30 * h) if phone else min(.40 * w, .36 * h)
    target = max(160, min(target, 240)) if phone else max(220, min(target, 320))
    fixed, header = (196, 56) if phone else (225, 60)
    gutter = 16 if w < 600 else 24
    return dict(entity=max(96, min(target, .92 * h - fixed)), header=header, word_gap=12 if phone else 16,
                line_gap=4 if phone else 8, line=24 if phone else 29, gap=max(16, .08 * h),
                width=w - 2 * gutter if phone else min(w - 2 * gutter, 640), gutter=gutter)


def test_the_spec_s_worked_numbers():
    assert round(spec(390, 844)["entity"]) == 218 and round(spec(430, 932)["entity"]) == 240
    assert round(spec(820, 1180)["entity"]) == 320 and round(spec(360, 640)["entity"]) == 192
    assert spec(390, 844)["width"] == 358 and spec(820, 1180)["width"] == 640


LAYOUTS = [(360, 640), (390, 844), (430, 932), (820, 1180)]


@pytest.mark.parametrize("size", LAYOUTS, ids=[f"{w}x{h}" for w, h in LAYOUTS])
def test_presence_lands_where_the_spec_puts_it(spark, new_page, size):
    """The entity at §2.4's size, centred across the page; it, its word (16) and its line's row form one block centred
    between the header and the composer's top; the composer (the ask box's pill: nothing above it at rest) is fixed
    above its bottom gap, §3.5's 52 px on a phone and 56 on a tablet, 100 % − 2G wide (640 px on a tablet), its field
    and Send at least 44 px tall; so the entity's centre is at RESPONSIVE_SPEC §2.4's 41-43 % of the height (the spec's
    own worked figures, 42.9 % at 390×844 and 43.2 % at 820×1180, read to the whole percent)."""
    w, h = size
    want = spec(w, h)
    page = new_page(w, h, reduced_motion="reduce")
    page.goto(spark.url)
    pair(page)
    page.locator("#emblem").click()
    landed(page, "presence")
    expect(page.locator("#researchform")).to_be_visible()
    expect(page.locator("#researchform .ask-foot")).to_be_hidden()
    expect(page.locator("#presenceLine")).to_be_hidden()
    page.wait_for_timeout(300)
    entity = page.locator("#stageHero svg.pc-svg").bounding_box()
    composer = page.locator("#researchform .ask-bar").bounding_box()
    assert abs(page.locator("#researchform").bounding_box()["y"] - composer["y"]) <= 0.5, "nothing above the pill at rest"
    assert abs(entity["width"] - want["entity"]) <= 2, (entity, want)
    assert abs(entity["x"] + entity["width"] / 2 - w / 2) <= 2, entity
    block = want["entity"] + want["word_gap"] + 16 + want["line_gap"] + want["line"]
    centre = want["header"] + (composer["y"] - want["header"] - block) / 2 + want["entity"] / 2
    assert abs(entity["y"] + entity["height"] / 2 - centre) <= 2, (entity, centre, composer)
    assert 41 <= round(100 * (entity["y"] + entity["height"] / 2) / h) <= 43, (entity, h)
    assert abs(composer["height"] - (52 if w < 600 else 56)) <= 0.5, composer
    assert abs(composer["y"] + composer["height"] - (h - want["gap"])) <= 1, (composer, want)
    assert abs(composer["width"] - want["width"]) <= 1 and abs(composer["x"] + composer["width"] / 2 - w / 2) <= 1, composer
    assert page.locator("#researchform").evaluate("f => getComputedStyle(f).position") == "fixed"
    expect(page.locator("#researchmode")).to_have_count(0)            # no kind of research (the owner's words, ASK-B)
    for control in ("#objective", "#researchsubmit"):
        assert page.locator(control).bounding_box()["height"] >= 43.5, control
    word = page.locator("#stageHero .pc-word").bounding_box()
    assert entity["y"] + entity["height"] <= word["y"] and word["y"] + word["height"] <= composer["y"], (word, composer)
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1"), "Presence fits without scrolling"
    mark = page.locator("#emblem svg").bounding_box()
    assert abs(mark["x"] - want["gutter"]) <= 0.5, mark
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / f"pocket-shell-presence-{w}x{h}.png"))
    assert page.problems == [], page.problems


# the focus ring's style, width and whether each of its four sides is on screen and the emblem at that point
RING_SIDES = """a => { const r = a.getBoundingClientRect(), s = getComputedStyle(a);
    const w = parseFloat(s.outlineWidth), o = parseFloat(s.outlineOffset), edge = o + w / 2;
    const pts = [[r.left - edge, r.top + r.height / 2], [r.right + edge, r.top + r.height / 2],
                 [r.left + r.width / 2, r.top - edge], [r.left + r.width / 2, r.bottom + edge]];
    return [s.outlineStyle, w, pts.map(([x, y]) => x >= 0 && y >= 0 && x <= innerWidth && y <= innerHeight
            && a.contains(document.elementFromPoint(x, y)))]; }"""


@pytest.mark.parametrize("size", [(390, 844), (820, 1180)], ids=["phone", "tablet"])
def test_the_brain_icon_s_focus_ring_is_whole_on_every_page(bridge, new_page, size):
    page = new_page(*size)
    page.goto(bridge.url)
    for dest in OPEN:
        if dest != "presence":
            nav.go(page, dest)
        page.locator("#emblem").focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        expect(page.locator("#emblem")).to_be_focused()
        sides = page.locator("#emblem").evaluate(RING_SIDES)
        assert sides == ["solid", 3, [True, True, True, True]], (dest, sides)
    assert page.problems == [], page.problems


PANELS = [((390, 844), "presence"), ((390, 844), "field"), ((390, 844), "spark"),
          ((820, 1180), "presence"), ((820, 1180), "field"), ((820, 1180), "spark")]


@pytest.mark.parametrize("size,dest", PANELS, ids=[f"{d}-{w}x{h}" for (w, h), d in PANELS])
def test_the_entity_s_details_panel_opens_inside_the_screen(bridge, new_page, size, dest):
    w, h = size
    page = new_page(w, h, reduced_motion="reduce")
    page.goto(bridge.url)
    if dest != "presence":
        nav.go(page, dest)
    page.locator(".nsf-presence .pc-toggle").click()
    panel = page.locator(".nsf-presence .pc-panel")
    expect(panel).to_be_visible()
    page.wait_for_timeout(200)
    box = panel.bounding_box()
    assert box["x"] >= 0 and box["x"] + box["width"] <= w, box
    close = panel.get_by_role("button", name="Close")
    close.scroll_into_view_if_needed()
    expect(close).to_be_in_viewport()
    close.click()
    expect(panel).to_be_hidden()
    assert page.problems == [], page.problems


@pytest.mark.parametrize("direction", ["ltr", "rtl"])
def test_no_page_scrolls_sideways_at_320_px(bridge, new_page, direction):
    """Reflow at 320 CSS px (WCAG 1.4.10) on every page and with the menu open, in both directions: the skip link is
    clipped while unfocused, never moved 9999 px off (ui.css), so a right-to-left page does not grow wide."""
    page = new_page(320, 568)
    page.goto(bridge.url)
    if direction == "rtl":
        page.evaluate("document.documentElement.dir = 'rtl'")
    for dest in OPEN:
        if dest != "presence":
            nav.go(page, dest)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth"), dest
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    page.keyboard.press("Escape")
    menu_closed(page)
    page.locator("#emblem").focus()
    page.keyboard.press("Shift+Tab")                         # the skip link, before the header, shown while focused
    skip = page.locator("a.skip")
    expect(skip).to_be_focused()
    box = skip.bounding_box()
    assert box["width"] > 40 and 0 <= box["x"] and box["x"] + box["width"] <= 320, box
    assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
    assert page.problems == [], page.problems


# ---- ASK-B fix round 1, B3: wider than its column, Pocket's page is centred on the screen -------------------------------
CENTRES = """() => { const c = (sel) => { const e = document.querySelector(sel); if (!e || !e.checkVisibility()) return null;
    const b = e.getBoundingClientRect(); return b.width ? (b.left + b.right) / 2 : null; };
  return { middle: document.documentElement.clientWidth / 2, content: c('#main'), hero: c('#stageHero'),
           band: c('#stageAdjacent'), pill: c('#researchform .ask-bar'), bar: c('#messagebar') }; }"""
STAYS = "() => { document.getElementById('message').textContent = 'Your machine is unreachable. Check that this device is on the same network and Pocket is running on your machine.'; }"


@pytest.mark.parametrize("direction", ["ltr", "rtl"])
@pytest.mark.parametrize("size", [(820, 1180), (1180, 820), (390, 844)], ids=["tablet", "tablet-sideways", "phone"])
def test_the_page_is_centred_on_the_screen(spark, new_page, size, direction):
    """B3: on Presence and on Research the entity's band, the content, the dock's pill and the message bar stand on
    the screen's centre line (within 1 px), in both directions of text; a phone is as it was (its gutters are equal).
    Held sideways, a tablet's Research keeps the entity's column at its start edge (§2.6), and the content, the pill
    and the bar share one centre line beside it, as on the console (placeDock): there the screen's centre is not theirs."""
    w, h = size
    page = new_page(w, h)
    page.goto(spark.url)
    pair(page)
    if direction == "rtl":
        page.evaluate("document.documentElement.dir = 'rtl'")
    for dest in ("presence", "research"):
        nav.go(page, dest)
        page.evaluate(STAYS)
        page.wait_for_timeout(300)
        m = page.evaluate(CENTRES)
        parts = {k: v for k, v in m.items() if k != "middle" and v is not None}
        assert {"content", "pill", "bar"} <= set(parts), (dest, m)
        if (w, h) == (1180, 820) and dest == "research":
            band = parts.pop("band")
            assert abs(band - m["middle"]) > 100, m                             # the column at the start edge
            assert all(abs(v - parts["content"]) <= 1 for v in parts.values()), (dest, m)
            continue
        assert all(abs(v - m["middle"]) <= 1 for v in parts.values()), (dest, direction, m)


def test_keep_this_phone_paired_says_who_can_read_it_and_takes_an_optional_code(bridge, new_page):
    """Day 1 O-8: after pairing Pocket says what whoever holds the unlocked phone can read and do, then asks Keep this
    phone paired? Only for now keeps nothing past the tab. A code seals the kept pairing: asked when the page opens,
    a wrong code is refused, the right one opens it, and Forget this pairing means pairing again."""
    page = new_page()
    page.goto(bridge.url)
    pair(page)
    expect(page.locator("#keepsays")).to_contain_text("whoever holds it unlocked can read what you told your Neuro agent")
    expect(page.locator("#keepsays")).to_contain_text("Everyone who uses this browser could then read")
    page.get_by_role("button", name="Only for now").click()
    expect(page.locator("#keepask")).to_be_hidden()
    expect(page.locator("#linkstate")).to_have_text("Paired with your machine")
    page.reload()
    expect(page.locator("#linkstate")).to_have_text("Phone only")                     # this tab only
    bridge.invite("again")
    pair(page, "again")
    page.locator("#keepcode").fill("4711")
    page.get_by_role("button", name="Keep this phone paired", exact=True).click()
    expect(page.locator("#pairhelp")).to_contain_text("behind your code")
    token = page.evaluate("window.pocketToken()")
    page.reload()
    nav.go(page, "spark")
    expect(page.locator("#codeask")).to_be_visible()
    assert page.evaluate("window.pocketToken()") == ""                               # nothing usable before the code
    page.locator("#codeentry").fill("0000")
    page.get_by_role("button", name="Open", exact=True).click()
    expect(page.locator("#codemsg")).to_have_text("That code does not open this pairing.")
    page.locator("#codeentry").fill("4711")
    page.get_by_role("button", name="Open", exact=True).click()
    expect(page.locator("#linkstate")).to_have_text("Paired with your machine")
    assert page.evaluate("window.pocketToken()") == token
    page.reload()
    nav.go(page, "spark")
    page.get_by_role("button", name="Forget this pairing", exact=True).click()       # a forgotten code
    expect(page.locator("#pairhelp")).to_contain_text("Pair again with a new code")
    expect(page.locator("#code")).to_be_visible()
    page.reload()
    expect(page.locator("#linkstate")).to_have_text("Phone only")
    assert page.problems == [], page.problems

def test_a_phone_stays_paired_until_your_machine_unpairs_it(bridge, new_page):
    """Day 1 O-3 (DAY1-M01): a reload and a closed tab keep the pairing, sealed on the phone; Unpair on the machine
    takes effect at the phone's next request, and the phone then drops its sealed copy."""
    page = new_page()
    page.goto(bridge.url)
    pair(page)
    expect(page.locator("#keepq")).to_have_text("Keep this phone paired?")           # O-8: asked, nothing kept yet
    page.get_by_role("button", name="Keep this phone paired", exact=True).click()
    expect(page.locator("#pairhelp")).to_contain_text("This phone stays paired.")
    token = page.evaluate("window.pocketToken()")
    page.reload()
    expect(page.locator("#linkstate")).to_have_text("Paired with your machine")
    again = page.context.new_page()                     # a closed tab, opened again
    errors = []
    again.on("pageerror", lambda e: errors.append(str(e)))
    page.close()
    again.goto(bridge.url)
    expect(again.locator("#linkstate")).to_have_text("Paired with your machine")
    assert again.evaluate("window.pocketToken()") == token
    sealed = again.evaluate("""() => new Promise(done => { const o = indexedDB.open("nsf-pair", 1);
        o.onsuccess = () => { const r = o.result.transaction("keep").objectStore("keep").get("pairing");
                              r.onsuccess = () => { done(JSON.stringify(r.result ? {...r.result, data: [...new Uint8Array(r.result.data)]} : null)); o.result.close(); }; }; })""")
    assert sealed != "null" and token not in sealed                     # kept, and not as plain text
    (label,) = [row[0] for row in bridge.server.store.pairings()]
    assert bridge.server.store.erase(label) == 1                         # Unpair, as the console's does
    nav.go(again, "spark")
    again.locator("#refresh").click()
    expect(again.locator("#linkstate")).to_have_text("Not paired · pair again")
    again.reload()
    expect(again.locator("#linkstate")).to_have_text("Phone only")
    assert again.evaluate("window.pocketToken()") == ""
    assert errors == [], errors
