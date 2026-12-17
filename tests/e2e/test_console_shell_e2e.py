"""The owner console as the entity-centred shell (package 3B; docs/ui/PRESENCE_ARCHITECTURE.md §3, §6): one header
(brain icon, attention chip, menu button), the Presence start page with the entity as its hero, and every page through
one menu in four groups. In a real Chromium under the real CSP (axe injection alone uses bypass_csp).

The reviewer's items for 3B and 3C (.omc/handoffs/presence/REVIEW_3A_PART1.md, "For 3B and 3C to test in a real
browser", 1-14) and the builder's 15-23 (REPORT_3A_PART1_FIXES.md) are named where they are tested. The others:

- Reviewer 4 (clicks outside each sheet kind; the iOS scroll lock): WebKit's lane and the device lane; the click-outside
  path is node-checked in tests/js/shell_check.mjs.
- Reviewer 5 (placement at the eight viewports, the 480 px query, the header line on scroll): test_ui_matrix.py, then
  7C's eight viewports.
- Reviewer 6 (animations, reduced motion, more contrast, forced colours): test_ui_matrix.py's forced-colours test, and
  4A for the entity's motion.
- Reviewer 7 for Pocket's dictation, mark-voice and sensing paths, and reviewer 9, 10 and 13 (#pair=, /#research while
  Research is off, the sw.js precache): Pocket's, package 3C.
- Reviewer 11 (citation anchors): not a route. As at HEAD, a report's citation link calls preventDefault and moves
  the focus to its source itself (console.js's citation onclick), so the address never changes and the shell's
  anchor rule is not involved; test_console_research.py drives those links.
- Reviewer 12 (the skip link): test_console.py::test_skip_link_keeps_the_page.
- Builder 15 (the more-contrast scrim in ui.css): node-checked in tests/js/shell_check.mjs.
- Builder 17 (Pocket's research capability and indicator): 3C.
- Builder 19 (the markup: .shell-frame, data-stage on every host, shell-root on <html>): the hosts are checked by
  test_the_entity_is_one_element_across_ten_route_changes, the markup by tests/console.
- Builder 20 and 21 in WebKit (popstate, interrupted close) and right-to-left: WebKit's lane; right-to-left is
  node-checked.
- Builder 22 (the keyboard open on a phone): 6B.
- Builder 23: console-boot.mjs mounts the shell before the voice panel can load (the panel loads only when Voice opens),
  which test_the_voice_panel_and_the_voice_check_light_the_chip_while_the_microphone_is_on exercises."""
from contextlib import closing
import json
import re
import time
from urllib.parse import urljoin

import pytest
from playwright.sync_api import Error as PlaywrightError, expect

import nav
from conftest import AXE, SHOTS
from neuroscifi.instance import store
from neuroscifi.webcortex import state
from test_console import TOKEN, console, landed, scan  # noqa: F401  (fixture)
from test_console_research import Research, enable_web, finish

CONSOLE = [e for e in nav.destinations() if e["app"] == "console"]
# Every address of a console page before 3B (console.js's VIEWS before the shell); each still opens its page (§3.4).
BEFORE_3B = ["overview", "teach", "evidence", "questions", "research", "autonomy", "knowledge", "artifacts", "graphs",
             "checkpoints", "memory", "voice", "phones"]

VISIBLE = r"""() => {
  const shown = e => { if (!e.checkVisibility({visibilityProperty: true, opacityProperty: true})) return false;
    const r = e.getBoundingClientRect(); return r.width > 1 && r.height > 1; };
  const name = e => e.id ? '#' + e.id : e.tagName.toLowerCase() + '.' + [...e.classList].join('.');
  const controls = [...document.querySelectorAll('a[href], button, input, select, textarea, summary, [tabindex]:not([tabindex="-1"])')]
    .filter(shown).map(name);
  const landmarks = [...document.querySelectorAll('header, main, footer, nav, aside, [role], section[aria-labelledby], form[aria-label], form[aria-labelledby]')]
    .filter(e => shown(e) && !e.closest('dialog:not([open])')).map(e => (e.getAttribute('role') || e.tagName.toLowerCase()) + ' ' + name(e));
  return {controls, landmarks};
}"""


def active(page):
    return page.evaluate("document.activeElement && (document.activeElement.id || document.activeElement.tagName)")


def menu_closed(page):
    expect(page.locator("#menu")).to_be_hidden()
    expect(page.locator("html.shell-modal")).to_have_count(0)


@pytest.fixture
def research(tmp_path):
    r = Research(tmp_path)
    yield r
    r.close()


# ---- addresses -------------------------------------------------------------------------------------------------------

def test_every_address_of_the_table_and_before_it_opens_its_page(console, new_page):  # noqa: F811
    """Table-driven from destinations.mjs: each console destination's hash and every legacy hash opens that page,
    focuses its heading and marks the mode; every address the console had before 3B is still one of them."""
    assert set(BEFORE_3B) <= {e["id"] for e in CONSOLE}
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    # the tab opens at #presence (fix round item 18): start elsewhere, so the first address is a change too
    page.evaluate("location.hash = '#overview'")
    expect(page.locator("html[data-view='overview']")).to_have_count(1)
    for e in CONSOLE:
        for address in [e["hash"], *e["legacy"]]:
            page.evaluate("a => { location.hash = a; }", address)
            expect(page.locator(f"html[data-view='{e['id']}'][data-mode='{e['mode']}']")).to_have_count(1)
            for s in e["sections"]:
                expect(page.locator(f"#{s}")).to_be_visible()
            expect(page.locator(f"#{e['heading']}")).to_be_focused()   # code-driven routes focus the heading (item 7)
            shown = page.locator("main > section.view:visible").evaluate_all("ss => ss.map(s => s.id)")
            assert shown == e["sections"], (address, shown)
    page.evaluate("location.hash = '#no-such-page'")                    # anything else: Presence
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    assert page.evaluate("location.hash") == "#presence"
    assert page.problems == [], page.problems


def test_the_old_navigation_is_gone_and_the_menu_has_four_groups(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    expect(page.locator("#nav")).to_have_count(0)
    expect(page.locator("nav:visible, [role=navigation]:visible")).to_have_count(0)   # until the menu opens
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    groups = page.locator("#menu .shell-group-title[id^='menuGroup']:visible")
    expect(groups).to_have_text(["Presence", "Workspace", "Mind", "System"])
    entries = page.locator("#menu a.shell-entry[data-dest]:visible")
    assert sorted(entries.evaluate_all("as => as.map(a => a.dataset.dest)")) == sorted(e["id"] for e in CONSOLE)
    # the two counts that were in the old navigation are in their menu entries (review item 8: built at mount)
    expect(page.locator("#menu a[data-dest='questions'] #openCount")).to_have_count(1)
    expect(page.locator("#menu a[data-dest='research'] #activeCount")).to_have_count(1)
    expect(page.locator("#menu a[aria-current='page']")).to_have_attribute("data-dest", "presence")
    page.keyboard.press("Escape")
    menu_closed(page)
    assert page.problems == [], page.problems


# ---- the Presence page -----------------------------------------------------------------------------------------------

def test_the_idle_presence_page_holds_the_entity_the_composer_and_the_header(console, new_page):  # noqa: F811
    page = new_page(1440, 900)
    page.goto(console.url)
    landed(page)
    expect(page.locator("#attention")).to_be_hidden()                   # nothing to say: the chip is not shown
    seen = page.evaluate(VISIBLE)
    # the ask box at rest: the field, the microphone and Send, always (ASK-A D1, D4; fix round 1 R1: Send dimmed)
    assert sorted(seen["controls"]) == sorted(["#emblem", "#menuBtn", "button.pc-toggle", "#askObjective",
                                               "button.nsfv-talk", "#askBtn"]), seen
    assert sorted(seen["landmarks"]) == sorted(["header header.shell-header", "main #main", "section #home"]), seen
    hero = page.locator("#stageHero .nsf-presence svg.pc-svg").bounding_box()
    ask = page.locator("#askForm").bounding_box()
    assert hero["width"] >= 200 and hero["y"] + hero["height"] <= ask["y"], (hero, ask)   # the entity above the composer
    assert abs((hero["x"] + hero["width"] / 2) - 720) <= 2, hero                         # centred
    # review item 3: the menu button stays at the header's right end while the chip is hidden
    button = page.locator("#menuBtn").bounding_box()
    assert button["x"] + button["width"] >= 1440 - 64, button
    # the line under the entity is hidden at rest (it would repeat the word), and there is no privacy sentence
    expect(page.locator("#presenceLine")).to_be_hidden()
    expect(page.locator("#home")).not_to_contain_text("search providers")
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / "console-shell-idle-1440.png"))
    assert page.problems == [], page.problems


def test_tab_order_is_skip_link_brain_icon_menu_then_the_page(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    page.evaluate("document.activeElement.blur()")
    order = []
    for _ in range(5):
        page.keyboard.press("Tab")
        order.append(page.evaluate("""() => { const e = document.activeElement;
            return e.id || (e.classList.contains('skip') ? 'skip' : e.className); }"""))
    assert order[:3] == ["skip", "emblem", "menuBtn"], order        # the chip, hidden at rest, is skipped
    assert page.locator("#main").evaluate("(m, ids) => ids.every(id => !id || m.querySelector('#' + id) || "
                                          "m.querySelector('.' + id.split(' ')[0]))", order[3:]), order
    # the brain icon's focus ring is drawn inside it (fix 8a): it is not clipped by the header
    page.locator("#emblem").focus()
    assert page.locator("#emblem").evaluate("e => getComputedStyle(e).outlineOffset") == "-3px"
    expect(page.locator("#emblem")).to_have_accessible_description("Back to Presence")
    assert page.problems == [], page.problems


# the focus ring's style, width and whether each of its four sides is on screen and the emblem at that point
RING_SIDES = """a => { const r = a.getBoundingClientRect(), s = getComputedStyle(a);
    const w = parseFloat(s.outlineWidth), o = parseFloat(s.outlineOffset), edge = o + w / 2;
    const pts = [[r.left - edge, r.top + r.height / 2], [r.right + edge, r.top + r.height / 2],
                 [r.left + r.width / 2, r.top - edge], [r.left + r.width / 2, r.bottom + edge]];
    return [s.outlineStyle, w, pts.map(([x, y]) => x >= 0 && y >= 0 && x <= innerWidth && y <= innerHeight
            && a.contains(document.elementFromPoint(x, y)))]; }"""


@pytest.mark.parametrize("size", [(390, 844), (1440, 900)], ids=["phone", "desktop"])
def test_the_brain_icon_s_focus_ring_is_whole_on_every_page(console, new_page, size):  # noqa: F811
    """Fix round item 12: the 3 px ring (drawn inside the 44 px box, which hangs into the gutter) is in the screen and
    on top on all 17 pages: each of its four sides is the emblem at that point."""
    page = new_page(*size)
    page.goto(console.url)
    landed(page)
    for e in CONSOLE:
        if e["id"] != "presence":
            nav.go(page, e["id"])
        page.locator("#emblem").focus()
        page.keyboard.press("Shift+Tab")
        page.keyboard.press("Tab")
        expect(page.locator("#emblem")).to_be_focused()
        sides = page.locator("#emblem").evaluate(RING_SIDES)
        assert sides == ["solid", 3, [True, True, True, True]], (e["id"], sides)
    assert page.problems == [], page.problems


@pytest.mark.parametrize("size", [(390, 844), (1440, 900)], ids=["phone", "desktop"])
def test_pocket_s_brain_icon_is_flush_with_its_headings_and_its_ring_whole(bridge, new_page, size):
    """Second fix round item 2: the same generated emblem rule in Pocket's header: the drawn mark starts where the
    header's content starts (its headings' edge), the 44 px target hangs into the padding, the ring is whole."""
    page = new_page(*size)
    page.goto(bridge.url)
    expect(page.locator("#emblem")).to_be_visible()
    mark = page.locator("#emblem svg").bounding_box()
    edge = page.locator("header").evaluate("h => h.getBoundingClientRect().left + parseFloat(getComputedStyle(h).paddingLeft)")
    assert abs(mark["x"] - edge) <= 0.5, (mark, edge)
    box = page.locator("#emblem").bounding_box()
    assert box["width"] == 44 and box["x"] < mark["x"], box
    page.locator("#emblem").focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    expect(page.locator("#emblem")).to_be_focused()
    sides = page.locator("#emblem").evaluate(RING_SIDES)
    assert sides == ["solid", 3, [True, True, True, True]], sides
    assert page.problems == [], page.problems


def test_the_brain_icon_returns_to_presence_from_every_page(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    for e in [e for e in CONSOLE if e["id"] != "presence"]:
        nav.go(page, e["id"])
        page.locator("#emblem").click()
        expect(page.locator("html[data-view='presence'][data-mode='presence']")).to_have_count(1)
        expect(page.locator("#h-presence")).to_be_focused()           # a link-driven route focuses the heading
        expect(page.locator("#stageHero .nsf-presence")).to_have_count(1)
    assert page.problems == [], page.problems


def test_the_composer_sends_the_question_where_you_are_and_privacy_says_why_in_the_same_words(research, new_page):
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)
    sentence = page.locator("#askHelp").text_content().strip()
    assert "search providers" in sentence and "personal details" in sentence, sentence
    # the ask box is minimal (ASK-A D1): the field, the microphone and Send (dimmed while empty: fix round 1 R1) at
    # rest, no privacy sentence anywhere near it
    expect(page.locator("#home")).not_to_contain_text(sentence)
    expect(page.locator("#askBar")).not_to_contain_text(sentence)
    expect(page.locator("#askForm").locator("input:visible, button:visible, textarea:visible, select:visible")).to_have_count(3)
    expect(page.locator("#askObjective")).to_have_accessible_name("Ask anything")
    nav.go(page, "research")
    expect(page.locator("#research")).not_to_contain_text(sentence)
    enable_web(page)
    page.locator("#emblem").click()
    landed(page)
    question = "How long is the Varnel River?"
    page.locator("#askObjective").fill(question)
    page.locator("#askObjective").press("Enter")
    expect(page.locator("#askStatus")).to_contain_text("Research queued")
    expect(page.locator("html[data-view='presence']")).to_have_count(1)  # it runs where you are
    expect(page.locator("#askObjective")).to_have_value("")             # sent: the field is cleared
    nav.go(page, "research")
    expect(page.locator("#report .question")).to_have_text(question)
    expect(page.locator("#taskList li[data-task]", has_text="Varnel")).to_have_count(1)
    finish(page)
    # Privacy and web holds the sentence, in the same words, two actions from the menu button
    page.locator("#menuBtn").click()                                    # 1
    page.locator("#menu [data-dest='privacy']").click()                 # 2
    expect(page.locator("#privacy")).to_be_visible()
    expect(page.locator("#privacy")).to_contain_text(sentence)
    expect(page.locator("#h-askprivacy")).to_have_text("When you ask a question")
    assert page.problems == [], page.problems


def web_on(research):
    with closing(store.connect(research.path)) as db:
        state.set_config(db, {"enabled": True}, time.time())


def sent(page):
    """Every POST of a research question this page makes."""
    posts = []
    page.on("request", lambda r: posts.append(r.post_data) if r.method == "POST" and r.url.endswith("/api/web/tasks") else None)
    return posts


def test_send_from_a_fresh_tab_asks_once_without_visiting_research_first(research, new_page):
    """Fix round item 1 (review HIGH): a tab opened on Presence sends its first question. Research has not been
    opened, so its form has not read the web status yet; the composer reads it before it sends. Item 15: the menu's
    "active" count follows the task while the page stays on Presence."""
    web_on(research)
    page = new_page(1280, 900)
    posts = sent(page)
    page.goto(research.url)
    landed(page)
    question = "Where does the okapi live?"                 # the slow pages: the reading stage lasts about 6 s
    page.evaluate("() => { window.__routes = 0; addEventListener('hashchange', () => { window.__routes += 1; }); }")
    page.locator("#askObjective").fill(question)
    page.locator("#askBtn").click()
    expect(page.locator("#askStatus")).to_contain_text("Research queued")
    assert [json.loads(b) for b in posts] == [{"objective": question, "mode": "auto"}], posts
    expect(page.locator("#askObjective")).to_have_value("")
    # on Presence, no page change: the count shows the task, then goes when it ends
    expect(page.locator("#activeCount")).to_have_text("1 active")
    # the line under the entity is hidden while it would repeat the word ("Reading sources")
    expect(page.locator("#stageHero .pc-word")).to_have_text("Reading sources", timeout=30_000)
    expect(page.locator("#presenceLine")).to_be_hidden()
    expect(page.locator("#activeCount")).to_have_text("", timeout=90_000)
    assert page.evaluate("window.__routes") == 0
    expect(page.locator("#presenceLine")).to_be_hidden()           # at rest: the word says it all
    assert len(posts) == 1, posts
    nav.go(page, "research")
    expect(page.locator("#report .question")).to_have_text(question)
    assert page.problems == [], page.problems


def test_send_with_web_access_off_says_todays_sentence_and_keeps_the_question(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    posts = sent(page)
    page.goto(console.url)
    landed(page)
    question = "How long is the Varnel River?"
    page.locator("#askObjective").fill(question)
    page.locator("#askObjective").press("Enter")
    # console.js's WEB_OFF_TEXT, the words a refused submit says today, on the ask box's line, where you are
    expect(page.locator("#askStatus")).to_have_text("Web access is off, so nothing was sent. "
                                                    "To research, choose “Turn on web access”.")
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#askObjective")).to_have_value(question)
    expect(page.locator("#askBtn")).to_be_enabled()
    # its link opens Research at the switch (showWebOff), the question kept
    page.locator("#askForm").get_by_role("link", name="Turn on web access").click()
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#webEnable")).to_be_focused()
    expect(page.locator("#askObjective")).to_have_value(question)
    assert posts == [], posts
    assert page.problems == [], page.problems


def test_a_question_over_the_limit_is_said_in_words_and_the_focus_stays_in_the_field(research, new_page):
    """Fix round item 3, as ASK-A has it: the limit is said in words (nothing is cut off, nothing is sent) where you
    are, the focus stays in the field, and the earlier "Research queued" line is cleared."""
    web_on(research)
    page = new_page(1280, 900)
    posts = sent(page)
    page.goto(research.url)
    landed(page)
    page.locator("#askObjective").fill("How long is the Varnel River?")
    page.locator("#askBtn").click()
    expect(page.locator("#askStatus")).to_contain_text("Research queued")
    long = "x" * 2001
    expect(page.locator("#askObjective")).not_to_have_attribute("maxlength", re.compile(".*"))
    page.locator("#askObjective").fill(long)
    expect(page.locator("#askBtn")).to_be_disabled()                  # over the limit Send cannot be pressed
    page.locator("#askObjective").press("Enter")                      # and Enter sends nothing
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#askCount")).to_have_text("2001 characters: the limit is 2000. Shorten the question; "
                                                   "nothing is cut off for you.")
    expect(page.locator("#askObjective")).to_be_focused()
    expect(page.locator("#askStatus")).to_have_text("")
    assert page.locator("#askObjective").input_value() == long
    page.wait_for_timeout(300)
    expect(page.locator("#askObjective")).to_be_focused()            # nothing later moves it
    assert len(posts) == 1, posts
    nav.go(page, "research")                                          # the same box on Research: the draft is kept
    assert page.locator("#askObjective").input_value() == long
    assert page.problems == [], page.problems


def test_send_is_usable_again_after_the_server_stopped_during_a_send(research, new_page):
    """Fix round item 2 (review M1): the server stops while Presence sends; when it answers again, Send is enabled."""
    web_on(research)
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)
    down = []

    def server(route):                                                # from the question on, nothing answers
        if route.request.method == "POST" and route.request.url.endswith("/api/web/tasks"):
            down.append(route.request.url)
        if down:
            route.abort()
        else:
            route.continue_()
    page.route("**/api/**", server)
    page.locator("#askObjective").fill("How long is the Varnel River?")
    page.locator("#askBtn").click()
    expect(page.locator("#offline")).to_be_visible()
    expect(page.locator("#askStatus")).to_contain_text("Your machine stopped answering")
    expect(page.locator("#askBtn")).to_be_disabled()                  # offline: nothing that changes anything works
    page.unroute("**/api/**")
    nav.go(page, "research")
    page.locator("#refreshResearch").click()                         # Refresh is how the owner retries
    expect(page.locator("#offline")).to_be_hidden()
    page.locator("#emblem").click()
    landed(page)
    expect(page.locator("#askBtn")).to_be_enabled()
    expect(page.locator("#askObjective")).to_have_value("How long is the Varnel River?")
    page.problems.clear()                                            # the aborted request is the point of the test
    page.locator("#askBtn").click()
    expect(page.locator("#askStatus")).to_contain_text("Research queued")
    assert page.problems == [], page.problems


def test_a_late_answer_to_an_older_request_does_not_hide_that_the_server_stopped(research, new_page):
    """A request made before the failure and answered after it says nothing about now: the banner stays until a newer
    request is answered."""
    web_on(research)
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    held, down = [], []

    def server(route):
        if route.request.method == "POST" and route.request.url.endswith("/api/web/tasks"):
            down.append(route)
            route.abort()
        elif not down and route.request.method == "GET" and "/api/web/tasks" in route.request.url:
            held.append(route)                                        # asked before the failure, answered after it
        elif down:
            route.abort()
        else:
            route.continue_()
    page.route("**/api/**", server)
    page.locator("#refreshResearch").click()
    for _ in range(50):
        if held:
            break
        page.wait_for_timeout(100)
    assert held, "no request was on its way"
    page.locator("#emblem").click()                                   # Presence asks nothing by itself while it rests
    landed(page)
    page.locator("#askObjective").fill("How long is the Varnel River?")
    page.locator("#askBtn").click()
    expect(page.locator("#offline")).to_be_visible()
    for route in held:
        route.continue_()
    page.wait_for_timeout(700)
    expect(page.locator("#offline")).to_be_visible()


def test_an_empty_composer_goes_nowhere(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    posts = sent(page)
    page.goto(console.url)
    landed(page)
    expect(page.locator("#askBtn")).to_have_attribute("aria-disabled", "true")   # dimmed with an empty field (R1)
    page.locator("#askObjective").press("Enter")
    expect(page.locator("#askStatus")).to_have_text("Write a question or objective first.")
    page.locator("#askObjective").fill("")
    page.locator("#askBtn").click(force=True)                         # a tap on the dimmed Send says the same
    expect(page.locator("#askStatus")).to_have_text("Write a question or objective first.")
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#askObjective")).to_be_focused()
    assert posts == [], posts
    assert page.problems == [], page.problems


# ---- the layout of Presence and the header: RESPONSIVE_SPEC §2.2-§2.4, §3.1, §3.5, §4 (fix round items 10-12) --------

def spec_class(w, h):
    """§1.1 by the viewport alone (no coarse large screens here): phones held sideways stay phones."""
    if w > h and h < 500 and w < 1000:
        return "phone"
    return "phone" if w < 600 else "tablet" if w < 1200 else "desktop"


def clamp(lo, v, hi):
    return max(lo, min(v, hi))


SPEC = {   # §2.2 (target, fixed), §2.3 (header, gaps, line, composer), §3.5 (composer width), §4 (header, emblem)
    "phone": dict(target=lambda w, h: clamp(160, min(.56 * w, .30 * h), 240), fixed=196, header=56, word_gap=12,
                  line_gap=4, line=24, composer=52, composer_max=None, emblem=28),
    "tablet": dict(target=lambda w, h: clamp(220, min(.40 * w, .36 * h), 320), fixed=225, header=60, word_gap=16,
                   line_gap=8, line=29, composer=56, composer_max=640, emblem=32),
    "desktop": dict(target=lambda w, h: clamp(260, min(.30 * w, .42 * h), 420), fixed=240, header=64, word_gap=16,
                    line_gap=8, line=32, composer=56, composer_max=720, emblem=36),
}


def expected(w, h):
    """Where §2.4 puts the entity and §3.5 the composer: the entity, its word (16) and the line form one block centred
    between the header and the composer's top; the composer sits above max(16, 8svh), 100 % − 2G wide up to its
    class's limit. G, the gutter, is ui.css's by width: 16, 24 from 600 px, 28 from 1200 px."""
    c = SPEC[spec_class(w, h)]
    gutter = 16 if w < 600 else 24 if w < 1200 else 28
    entity = max(96, min(c["target"](w, h), .92 * h - c["fixed"]))
    top = h - max(16, .08 * h) - c["composer"]
    block = entity + c["word_gap"] + 16 + c["line_gap"] + c["line"]
    width = w - 2 * gutter if c["composer_max"] is None else min(w - 2 * gutter, c["composer_max"])
    return dict(entity=entity, centre=c["header"] + (top - c["header"] - block) / 2 + entity / 2, top=top,
                width=width, height=c["composer"], gutter=gutter, emblem=c["emblem"])


def test_the_spec_arithmetic_is_the_spec_s_own_worked_numbers():
    """The function above against the numbers §2.4 and §3.1 write out."""
    phone, desktop, tablet = expected(390, 844), expected(1440, 900), expected(820, 1180)
    assert round(phone["entity"]) == 218 and abs(phone["centre"] - 362) < .5 and abs(phone["top"] - 724.5) < .1
    assert round(100 * phone["centre"] / 844, 1) == 42.9 and phone["width"] == 358
    assert desktop["entity"] == 378 and desktop["centre"] - 189 == 193 and desktop["top"] == 772 and desktop["width"] == 720
    assert round(100 * desktop["centre"] / 900, 1) == 42.4
    assert tablet["entity"] == 320 and round(100 * tablet["centre"] / 1180, 1) == 43.2 and tablet["width"] == 640
    assert expected(844, 390)["entity"] == 160 and expected(320, 568)["entity"] == 170.4


# 360×640 and 390×844 (phones), 820×1180 (tablet), 1440×900 (desktop), 844×390 (a phone held sideways, §3.1's last
# paragraph) and 720×450 (1440×900 at 200 % zoom, §7.4). The on-screen keyboard (§3.6) is 6B's and needs a real phone.
LAYOUTS = [(360, 640), (390, 844), (820, 1180), (1440, 900), (844, 390), (720, 450)]


@pytest.mark.parametrize("size", LAYOUTS, ids=[f"{w}x{h}" for w, h in LAYOUTS])
def test_presence_puts_the_block_and_the_composer_where_the_spec_says(console, new_page, size):  # noqa: F811
    w, h = size
    want = expected(w, h)
    page = new_page(w, h, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    expect(page.locator("#presenceLine")).to_be_hidden()            # at rest; its row keeps its height (item 14)
    entity = page.locator("#stageHero svg.pc-svg").bounding_box()
    assert abs(entity["width"] - want["entity"]) <= 2, (entity, want)
    assert abs(entity["y"] + entity["height"] / 2 - want["centre"]) <= 2, (entity, want)
    assert abs(entity["x"] + entity["width"] / 2 - w / 2) <= 2, entity
    composer = page.locator("#askForm .ask-bar").bounding_box()       # the pill (ASK-A fix round 1: on its dock)
    assert abs(composer["y"] - want["top"]) <= 2 and abs(composer["height"] - want["height"]) <= 0.5, (composer, want)
    assert abs(composer["width"] - want["width"]) <= 1 and abs(composer["x"] + composer["width"] / 2 - w / 2) <= 1, composer
    assert page.locator("#askForm").evaluate("f => getComputedStyle(f).position") == "fixed"
    dock = page.locator("#askForm").bounding_box()                     # the dock: the screen's width, to its bottom
    assert dock["x"] == 0 and abs(dock["width"] - w) <= 0.5 and abs(dock["y"] + dock["height"] - h) <= 0.5, dock
    page.locator("#askObjective").fill("q")
    for control in ("#askForm .ask-field-wrap", "#askForm button.nsfv-talk", "#askBtn"):
        assert page.locator(control).bounding_box()["height"] >= 43.5, control
    page.locator("#askObjective").fill("")
    word = page.locator("#stageHero .pc-word").bounding_box()
    assert word["y"] + word["height"] <= composer["y"] and word["y"] >= entity["y"] + entity["height"], (word, composer)
    assert page.evaluate("document.documentElement.scrollHeight <= innerHeight + 1"), "Presence fits without scrolling"
    # the emblem's drawn mark is flush with the content edge, the gutter; its 44 px target hangs 8 / 6 / 4 px into the
    # gutter (§4 as corrected in the second fix round: "at 320 px: emblem mark 16–44 (its target 8–52)")
    emblem, mark = page.locator("#emblem").bounding_box(), page.locator("#emblem svg").bounding_box()
    assert abs(mark["x"] - want["gutter"]) <= 0.5 and abs(mark["width"] - want["emblem"]) <= 0.5, mark
    assert emblem["width"] == 44 and abs(emblem["x"] - (want["gutter"] - (44 - want["emblem"]) / 2)) <= 0.5, emblem
    page.screenshot(path=str(SHOTS / f"console-shell-presence-{w}x{h}.png"))
    assert page.problems == [], page.problems


def test_the_composer_s_focus_ring_goes_round_the_whole_pill(console, new_page):  # noqa: F811
    page = new_page(1440, 900)
    page.goto(console.url)
    landed(page)
    page.locator("#askObjective").focus()
    page.keyboard.press("Shift+Tab")
    page.keyboard.press("Tab")
    ring = page.locator("#askForm .ask-bar").evaluate("f => [getComputedStyle(f).outlineStyle, getComputedStyle(f).outlineWidth]")
    assert ring == ["solid", "3px"], ring
    # one pill (§3.5): the field inside draws no box of its own, at rest or focused
    inner = page.locator("#askObjective").evaluate("i => [getComputedStyle(i).borderTopStyle, getComputedStyle(i).outlineStyle, getComputedStyle(i).backgroundColor]")
    assert inner == ["none", "none", "rgba(0, 0, 0, 0)"], inner
    page.locator("#askObjective").blur()
    inner = page.locator("#askObjective").evaluate("i => [getComputedStyle(i).borderTopStyle, getComputedStyle(i).backgroundColor]")
    assert inner == ["none", "rgba(0, 0, 0, 0)"], inner
    assert page.problems == [], page.problems


PANELS = [((1440, 900), "overview", "ltr"), ((820, 1180), "overview", "ltr"), ((1440, 900), "overview", "rtl"),
          ((1440, 900), "presence", "ltr"), ((1440, 900), "voice", "ltr"),
          # second fix round item 1: beside the three Workspace pages, in both directions
          *[(size, dest, d) for dest in ("research", "questions", "artifacts") for size in ((1440, 900), (820, 1180))
            for d in ("ltr", "rtl")]]


# The open panel is measured again in the frame after its host moves (the entity's word taking another line when the
# state arrives, a notice opening above it). Between the move and that frame a script reads the panel at its old
# height, cut at the screen's end: on CI's run of b85dfaa, Close was read 8.6 px past a 390 px screen, the panel
# exactly one line of the word (29.3 px at 135 %) lower than where it had been fitted. A person sees at most one
# frame of that. So a row is scrolled to and its place read two frames later, until it is whole inside the screen
# or sixty tries are spent. Where the page cannot scroll the host (sticky beside a Workspace page, or in the header)
# only the panel is scrolled and the page must not have moved: a panel that stays cut then fails by the whole cut,
# not rescued by a scroll of the page that happens to measure it again.
REACHED = """async (e, pageMayScroll) => { const p = e.closest('.pc-panel'), y0 = scrollY; let b;
    for (let tries = 0; tries < 60; tries += 1) {
        if (pageMayScroll) e.scrollIntoView({ block: 'nearest', inline: 'nearest' });
        else { const pr = p.getBoundingClientRect(), r = e.getBoundingClientRect();
            if (r.bottom > pr.bottom) p.scrollTop += r.bottom - pr.bottom;
            else if (r.top < pr.top) p.scrollTop -= pr.top - r.top; }
        await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
        b = e.getBoundingClientRect();
        if (b.top >= 0 && b.bottom <= innerHeight && b.left >= 0 && b.right <= innerWidth) break;
    }
    return { x: b.x, y: b.y, width: b.width, height: b.height, pageMoved: scrollY - y0 }; }"""


def reached(row, page_may_scroll):
    """The row's box once it is whole inside the screen, or its last box when it never was. On Presence and Voice the
    entity stands in the page's flow and the page may scroll to the row; elsewhere only the panel does."""
    r = row.evaluate(REACHED, page_may_scroll)
    assert page_may_scroll or r["pageMoved"] == 0, ("the page scrolled to reach a row of a panel it cannot scroll", r)
    return r


@pytest.mark.parametrize("size,dest,direction", PANELS, ids=[f"{d}-{w}x{h}-{r}" for (w, h), d, r in PANELS])
def test_the_entity_s_panel_opens_inside_the_screen_with_every_row_reachable(console, new_page, size, dest, direction):  # noqa: F811
    """Fix round item 10 (§4, §5.1): in the header the compact host is centred on the header's width and its panel,
    360 px wide, opens under it inside the screen, also right to left; under the large figure on Presence and Voice the
    page brings the opened panel into view. Every row, the last one (Close) included, can be reached."""
    w, h = size
    page = new_page(w, h, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    page.evaluate("d => { document.documentElement.dir = d; }", direction)
    if dest != "presence":
        nav.go(page, dest)
    root = page.locator(".nsf-presence")
    if dest == "overview":
        expect(page.locator("#presence .nsf-presence")).to_have_count(1)
        host = page.locator("#presence").bounding_box()
        assert abs(host["x"] + host["width"] / 2 - w / 2) <= 1, host           # centred on the header (§4)
    root.locator(".pc-toggle").click()
    panel = page.locator(".pc-panel")
    expect(panel).to_be_visible()
    page.wait_for_function("""() => { const r = document.querySelector('.pc-panel').getBoundingClientRect();
        return r.top >= 0 && r.bottom <= innerHeight; }""")
    box = panel.bounding_box()
    gutter = 28 if w >= 1200 else 24 if w >= 600 else 16
    assert box["x"] >= gutter - 1 and box["x"] + box["width"] <= w - gutter + 1 and abs(box["width"] - 360) <= 1, box
    toggle = root.locator(".pc-toggle").bounding_box()
    if dest == "overview":
        assert abs(box["x"] + box["width"] / 2 - (toggle["x"] + toggle["width"] / 2)) <= 1, (box, toggle)
    if dest in ("research", "questions", "artifacts"):                # opens from the entity's start edge
        start = (box["x"], toggle["x"]) if direction == "ltr" else (box["x"] + box["width"], toggle["x"] + toggle["width"])
        assert abs(start[0] - start[1]) <= 8, (direction, box, toggle)
    for row in panel.locator("select, input, .pc-close").all():
        r = reached(row, dest in ("presence", "voice"))
        assert r["y"] >= 0 and r["y"] + r["height"] <= h, r
        assert r["x"] >= 0 and r["x"] + r["width"] <= w, r              # whole, not only its centre point
        assert row.evaluate("""e => { const r = e.getBoundingClientRect();
            const at = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            return at === e || e.contains(at) || (e.labels && [...e.labels].some(l => l.contains(at))); }"""), row
    panel.locator(".pc-close").click()
    expect(panel).to_be_hidden()
    assert page.problems == [], page.problems


# Text sizes that give the panel a height with a part of a pixel, and one a person with weak sight might set: CI's
# fonts made the panel a few pixels taller than this host's and found both faults below.
ROOMS = [(size, dest, scale) for size, dest in (((1440, 900), "research"), ((1280, 720), "questions"),
                                                ((844, 390), "artifacts"), ((1440, 900), "voice"),
                                                ((1440, 900), "presence"))
         for scale in (100, 107.1, 135)]


@pytest.mark.parametrize("size,dest,scale", ROOMS, ids=[f"{d}-{w}x{h}-{s}%" for (w, h), d, s in ROOMS])
def test_the_entity_s_panel_ends_inside_the_screen_whatever_the_text_size(console, new_page, size, dest, scale):  # noqa: F811
    """Beside a Workspace page the entity's host is sticky, so the page cannot scroll the panel's end into view: the
    panel takes the room under the figure and scrolls inside itself (presence.mjs fitPanel, console.css). Under the
    large figure the page scrolls by whole pixels: the panel stops clear of the screen's end, not a part of a pixel
    past it. In both, the last row (Close) is reached and works, and the panel follows a window that changes."""
    w, h = size
    page = new_page(w, h, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    page.evaluate("s => { document.documentElement.style.fontSize = s + '%'; }", scale)
    if dest != "presence":
        nav.go(page, dest)
    page.locator(".nsf-presence .pc-toggle").click()
    panel = page.locator(".pc-panel")
    expect(panel).to_be_visible()
    inside = """() => { const r = document.querySelector('.pc-panel').getBoundingClientRect();
        return r.top >= 0 && r.bottom <= innerHeight; }"""
    page.wait_for_function(inside)
    if dest in ("research", "questions", "artifacts"):
        tall = panel.evaluate("p => [p.scrollHeight, p.clientHeight, getComputedStyle(p).overflowY]")
        assert tall[2] == "auto", tall
        # here it cannot be shown whole, by more than 120 px on this host (532 px of panel for 352 px of room at
        # 1280x720, 650 for 525 at 135 %): no font makes up that much, so the scrolling itself is asserted
        if h < 800 or scale > 130:
            assert tall[0] > tall[1] + 1, tall
        if h >= 700:                                                    # a phone held sideways has no 60 px to give
            page.set_viewport_size({"width": w, "height": h - 60})     # the window changes while it is open
            page.wait_for_function(inside)
            # the panel hangs under the entity and its word: a longer word wraps onto more lines while the panel is
            # open and pushes it down (CI's second run: the state arrived after the panel had opened). The page's
            # own state may write its word back at any moment, so the long word is set again until it is still
            # there two frames later with the panel moved
            moved = page.evaluate("""async (y) => {
                const word = document.querySelector('.nsf-presence .pc-word'), panel = document.querySelector('.pc-panel');
                const long = 'Waiting for your answer: three open questions are waiting here';
                for (let tries = 0; tries < 40; tries += 1) {
                    word.textContent = long;
                    await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
                    if (word.textContent === long && panel.getBoundingClientRect().top > y + 8) return true;
                }
                return false; }""", panel.bounding_box()["y"])
            assert moved, "the long word never held, or the panel did not move down with it"
            page.wait_for_function(inside)
            # and its host can move for a reason of the page's own (a notice opening above it): the move is read in
            # the task that makes it, whatever the word does next
            moved = page.evaluate("""() => { const panel = document.querySelector('.pc-panel');
                const y = panel.getBoundingClientRect().top;
                document.getElementById('stageAdjacent').style.paddingBlockStart = '56px';
                return panel.getBoundingClientRect().top - y; }""")
            assert moved > 8, moved
            page.wait_for_function(inside)
    close = panel.locator(".pc-close")
    box = reached(close, dest in ("presence", "voice"))
    assert box["y"] >= 0 and box["y"] + box["height"] <= page.viewport_size["height"], box
    close.click()
    expect(panel).to_be_hidden()
    assert page.problems == [], page.problems


# ---- the entity: one element, and its word opens its panel --------------------------------------------------------

def test_the_entity_is_one_element_across_ten_route_changes(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    first = page.locator(".nsf-presence").element_handle()
    hosts = []
    for dest in ("research", "overview", "voice", "knowledge", "presence", "artifacts", "teach", "questions",
                 "appearance", "presence"):
        nav.go(page, dest)
        same = page.evaluate("""h => [h === document.querySelector('.nsf-presence'), h.isConnected,
            document.querySelectorAll('.nsf-presence').length, document.querySelectorAll('svg.pc-svg').length,
            h.parentElement.id || h.parentElement.dataset.stage]""", first)
        assert same[:4] == [True, True, 1, 1], (dest, same)
        hosts.append(same[4])
    # Presence and Voice: the hero; Research, Questions, Made and kept: beside the page; the rest: the header
    assert hosts == ["stageAdjacent", "presence", "hero", "presence", "stageHero", "stageAdjacent", "presence",
                     "stageAdjacent", "presence", "stageHero"], hosts
    stats = page.evaluate("window.__nsfPresence.stats()")
    assert stats["paths"] == 14 and stats["maxConcurrentLoops"] <= 1, stats
    assert page.problems == [], page.problems


def test_a_press_and_release_on_the_word_opens_the_panel(console, new_page):  # noqa: F811
    """Fix 8b (WebKit sent the click to the word, not the button): the toggle's children take no pointer events, so a
    press and a release on the word are a click on the button in every engine. Checked here in Chromium."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    word = page.locator(".pc-toggle .pc-word")
    expect(word).to_be_visible()
    assert word.evaluate("e => getComputedStyle(e).pointerEvents") == "none"
    box = word.bounding_box()
    x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
    assert page.evaluate("([x, y]) => document.elementFromPoint(x, y).closest('.pc-toggle') !== null "
                         "&& document.elementFromPoint(x, y).matches('.pc-toggle')", [x, y])
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.up()
    expect(page.locator(".pc-panel")).to_be_visible()
    expect(page.locator(".pc-toggle")).to_have_attribute("aria-expanded", "true")
    page.keyboard.press("Escape")
    expect(page.locator(".pc-panel")).to_be_hidden()
    expect(page.locator(".pc-toggle")).to_be_focused()
    assert page.problems == [], page.problems


# ---- the attention chip: real signals ------------------------------------------------------------------------------

def test_the_voice_panel_and_the_voice_check_light_the_chip_while_the_microphone_is_on(console, new_page):  # noqa: F811
    """Review item 7 for the console's two paths (voice, voice-check), with Chromium's fake microphone (conftest's
    FAKE_MEDIA): the real capture code sends nsf:capture on and off, the chip lights and clears, and the chip's own
    Stop turns the microphone off. The panel's buttons wait for speech services this test does not start, so the
    session, consent and capture are driven through the voice client the panel mounted; what that leaves unverified
    is the panel's own button wiring (tests/e2e/test_voice_e2e.py, with the real services).

    HEARD_NOTHING: what the client uploads of the engine's fake microphone is answered here as accepted with no text,
    because this console has no speech services. In Chromium the fake microphone gave nothing the client took for speech
    (still on 2.5 s later); Playwright's WebKit's plays a tone, which the client hears as speech and uploads, and the server's "speech recognition unavailable" answer then
    turns the microphone off, as it should for a person (package CW2, measured: off 809 ms after on, before the change
    of page). Pocket's twin answers the same way (test_pocket_composer_e2e.py ALLOWED)."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    nav.go(page, "voice")
    expect(page.locator("#voice .nsfv")).to_be_visible()
    chip = page.locator("#attention")
    expect(chip).to_be_hidden()
    page.evaluate("""async () => { const c = window.__nsfVoice.client; await c.start('voice_text'); await c.consent(true);
        c.t.audio = async () => ({}); await c.micOnNow(); }""")              # HEARD_NOTHING
    expect(chip).to_be_visible()
    expect(chip).to_contain_text("Microphone on")
    assert page.evaluate("window.__nsfVoice.client.tracksLive()") >= 1
    nav.go(page, "overview")                                            # the chip is on every page
    expect(chip).to_contain_text("Microphone on")
    chip.click()                                                        # "Needs you": the path's own Stop
    stop = page.locator("#attentionList").get_by_role("button", name="Turn the microphone off")
    expect(stop).to_be_visible()
    stop.click()
    expect(chip).to_be_hidden()
    assert page.evaluate("window.__nsfVoice.client.tracksLive()") == 0
    # review item 6: the chip that opened the list is gone, so the focus falls back to the main area
    expect(page.locator("#attentionList")).to_be_hidden()
    expect(page.locator("#main")).to_be_focused()
    # the voice check's own capture
    nav.go(page, "voice")
    page.evaluate("async () => { const r = await window.__nsfVoice.check.micOn(); if (!r.granted) throw new Error(r.error); }")
    expect(chip).to_contain_text("Microphone on")
    page.evaluate("async () => { await window.__nsfVoice.check.micOff(); }")
    expect(chip).to_be_hidden()
    assert page.problems == [], page.problems


def test_capture_rows_are_kept_per_source_and_kind_and_an_unknown_one_still_lights(console, new_page):  # noqa: F811
    """Review items 4 and 5 (event level: no Pocket sensing in the console): two kinds of one source are two rows,
    an unknown source lights a generic row, and two announcements close together are both said."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    send = "d => dispatchEvent(new CustomEvent('nsf:capture', {detail: d}))"
    chip = page.locator("#attention")
    page.evaluate(send, {"source": "sensing", "kind": "microphone", "on": True})
    page.evaluate(send, {"source": "sensing", "kind": "camera", "on": True})
    page.evaluate(send, {"source": "sensing", "kind": "camera", "on": False})
    expect(chip).to_be_visible()                                        # the microphone row is still lit
    page.evaluate(send, {"source": "sensing", "kind": "microphone", "on": False})
    expect(chip).to_be_hidden()
    page.evaluate(send, {"source": "somewhere-new", "kind": "microphone", "on": True})
    expect(chip).to_contain_text("Microphone or camera in use")
    page.evaluate(send, {"source": "voice", "kind": "microphone", "on": True})
    expect(page.locator("#shellLive")).to_contain_text("Microphone on", timeout=5000)
    expect(page.locator("#shellLive")).to_contain_text("in use", timeout=5000)
    assert page.problems == [], page.problems


# ---- token, focus and history ----------------------------------------------------------------------------------------

def test_a_token_link_on_the_locked_page_unlocks_and_leaves_no_token_behind(console, new_page):  # noqa: F811
    """Review item 8 (and high finding 1): the locked console reads a #token= link that arrives later, keeps it in
    neither the address nor the history, and opens Presence."""
    page = new_page(1280, 900)
    page.goto(console.base)
    expect(page.locator("#locked")).to_be_visible()
    expect(page.locator("#menuBtn")).to_be_hidden()
    expect(page.locator("#lockedText")).to_contain_text("Open the link that")   # the shell loaded: not item 7's words
    expect(page.locator("#locked .hint")).to_be_visible()
    expect(page.locator("#locked .hint")).to_contain_text("The console listens on 127.0.0.1 only.")
    length = page.evaluate("history.length")
    page.evaluate("t => { location.hash = '#token=' + t; }", TOKEN)
    landed(page)
    assert "token" not in page.url
    # fix round item 18: the address reads #presence, in the entry the link made (no entry of its own)
    assert page.evaluate("[location.hash, history.length]") == ["#presence", length + 1]
    nav.go(page, "research")
    nav.go(page, "knowledge")
    seen = []
    for _ in range(4):                                                  # walk back through every entry this tab made
        page.go_back()
        page.wait_for_timeout(150)
        seen.append(page.url)
    assert all("token" not in u for u in seen), seen
    # a declined token is not kept either (review medium 9): the address becomes Presence's
    other = new_page(1280, 900)
    other.goto(console.base + "#token=short")
    expect(other.locator("#locked")).to_be_visible()
    assert "token" not in other.url, other.url
    assert page.problems == [], page.problems


def test_a_fresh_tab_from_the_link_reads_presence_with_one_history_entry(console, new_page):  # noqa: F811
    """Fix round item 18: the console's link opened in a new tab: the token is taken, the address is #presence and the
    tab has its one entry (after Playwright's about:blank, hence 2). The Tab order still starts at the skip link."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    assert page.evaluate("[location.hash, history.length]") == ["#presence", 2]
    page.keyboard.press("Tab")
    assert page.evaluate("document.activeElement.classList.contains('skip')")
    expect(page.locator("#emblem")).to_have_attribute("aria-current", "page")      # item 12 (§6.1)
    nav.go(page, "overview")
    expect(page.locator("#emblem")).not_to_have_attribute("aria-current", re.compile(".*"))
    assert page.problems == [], page.problems


def test_the_token_is_taken_even_when_the_shell_module_cannot_load(console, new_page):  # noqa: F811
    """Fix round item 5 (review M4): console-boot.mjs's import fails (shell.mjs is refused), so nothing calls the
    shell's intercept: console.js takes the token itself, the address and history hold no token, and the console
    loads its header with it."""
    page = new_page(1280, 900)
    page.route("**/presence/shell.mjs", lambda route: route.abort())
    # the refused module, seen as a failed request in every engine: Chromium also writes "Failed to load resource:
    # net::ERR_FAILED" as a console error; Playwright's WebKit writes an info line, "Web Inspector blocked ... from
    # loading" (package CW2). Every failed request is kept: the refused module must be the only one (REVIEW_CW2 L1)
    refused = []
    page.on("requestfailed", lambda r: refused.append(r.url))
    asked = []
    page.on("request", lambda r: asked.append(r.headers.get("authorization")) if "/api/inventory" in r.url else None)
    page.goto(console.url)
    page.wait_for_function("!location.hash.includes('token')")
    assert "token" not in page.url and TOKEN not in page.evaluate("location.href")
    assert page.evaluate("[location.hash, history.length]") == ["", 2]   # as before 3B; about:blank is entry 1
    for _ in range(100):                                              # start() reads the header with the token
        if asked:
            break
        page.wait_for_timeout(100)
    assert f"Bearer {TOKEN}" in asked, asked
    expect(page.locator("#locked")).to_be_visible()                  # without the shell nothing routes
    # second fix round item 7: the notice says what can help, in this case only (opening the URL again would not)
    expect(page.locator("#lockedText")).to_have_text("This page did not load completely. Reload it.")
    expect(page.locator("#locked .hint")).to_be_hidden()               # its address and token hint cannot help here
    assert refused == [urljoin(console.url, "/presence/shell.mjs")], refused
    assert all("shell.mjs" in p or "ERR_FAILED" in p for p in page.problems), page.problems
    page.problems.clear()


def test_an_item_address_with_no_page_of_its_own_becomes_the_list(console, new_page):  # noqa: F811
    """Fix round item 19: #knowledge/<id> and #graphs/<id> have no item view yet (5E): the address becomes the list's,
    replaced, and the menu marks the list as the current page."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    for dest in ("knowledge", "graphs"):
        length = page.evaluate("history.length")
        page.evaluate("d => { location.hash = '#' + d + '/12'; }", dest)
        expect(page.locator(f"html[data-view='{dest}']")).to_have_count(1)
        page.wait_for_function("d => location.hash === '#' + d", arg=dest)
        assert page.evaluate("document.documentElement.hasAttribute('data-item')") is False
        assert page.evaluate("history.length") == length + 1
        expect(page.locator(f"#h-{dest}")).to_be_focused()
        page.locator("#menuBtn").click()
        expect(page.locator("#menu a[aria-current='page']")).to_have_attribute("data-dest", dest)
        page.keyboard.press("Escape")
        menu_closed(page)
    assert page.problems == [], page.problems


def test_a_lock_after_an_unlock_keeps_the_entity_in_the_header_and_clears_the_chip(console, new_page):  # noqa: F811
    """Fix round items 4, 8, 13 and 16: a device waiting lights the chip, which says its number once and whose entry
    opens Autonomy focused on the device list; a later lock (a rejected token) moves the entity to the header, where it
    stays visible, and turns the console's chip rows off."""
    page = new_page(1280, 900)
    page.route("**/api/web/nodes", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"nodes": [], "pending": [{"fingerprint": "ab" * 16}], "spark": None})))
    page.goto(console.url)
    landed(page)
    nav.go(page, "overview")
    chip = page.locator("#attention")
    expect(chip).to_be_visible()
    expect(chip).to_have_accessible_name("1 device waits for you")
    assert chip.inner_text().strip() == "1 device waits for you", chip.inner_text()
    page.unroute("**/api/web/nodes")
    chip.click()
    page.locator("#attentionList a.shell-go").click()
    expect(page.locator("html[data-view='autonomy']")).to_have_count(1)
    expect(page.locator("#autoNodes")).to_be_focused()
    expect(chip).to_be_hidden()                                       # the real list has no device waiting
    page.route("**/api/web/nodes", lambda route: route.fulfill(
        status=200, content_type="application/json",
        body=json.dumps({"nodes": [], "pending": [{"fingerprint": "ab" * 16}], "spark": None})))
    nav.go(page, "overview")
    expect(chip).to_be_visible()
    page.route("**/api/inventory*", lambda route: route.fulfill(status=403, content_type="application/json",
                                                                 body='{"error": "bad token"}'))
    page.locator("#refreshOverview").click()
    expect(page.locator("#locked")).to_be_visible()
    host = page.locator("#presence .nsf-presence")
    expect(host).to_have_count(1)
    expect(host).to_be_visible()
    expect(chip).to_be_hidden()
    expect(page.locator("#menuBtn")).to_be_hidden()
    page.problems.clear()                                             # the refused request is logged by the browser


def test_back_and_forward_move_no_focus_while_links_and_code_do(console, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    nav.go(page, "research")
    expect(page.locator("#h-research")).to_be_focused()                # the menu
    page.evaluate("location.hash = '#teach'")
    expect(page.locator("#h-teach")).to_be_focused()                   # code
    page.locator("#emblem").click()
    expect(page.locator("#h-presence")).to_be_focused()                # a link
    # back and forward: the shell moves the focus nowhere (Chromium itself may drop it to the page when the address
    # names a section, which is the browser's own fragment behaviour, not a move to the heading)
    page.evaluate("""() => { window.__moved = [];
        document.addEventListener('focusin', e => __moved.push(e.target.id || e.target.tagName), true); }""")
    page.locator("#menuBtn").focus()
    page.go_back()
    expect(page.locator("html[data-view='teach']")).to_have_count(1)
    expect(page.locator("#h-teach")).not_to_be_focused()
    page.go_forward()
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#h-presence")).not_to_be_focused()
    page.wait_for_timeout(200)
    assert page.evaluate("__moved") == ["menuBtn"], page.evaluate("__moved")
    assert page.problems == [], page.problems


def test_where_the_focus_goes_when_the_menu_opens_and_closes(console, new_page):  # noqa: F811
    """Review item 1 and 2: the keyboard and the mouse put the focus in the search field, touch on the heading (no
    keyboard rises); Esc closes, also with text in the search field, and the focus goes back to the menu button."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    page.locator("#menuBtn").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#menuSearch")).to_be_focused()
    page.keyboard.press("Escape")
    menu_closed(page)
    expect(page.locator("#menuBtn")).to_be_focused()
    page.locator("#menuBtn").click()
    expect(page.locator("#menuSearch")).to_be_focused()
    page.keyboard.type("res")
    expect(page.locator("#menu a[data-dest='research']:visible").first).to_be_visible()
    presses = 0
    while page.locator("#menu").is_visible() and presses < 2:
        page.keyboard.press("Escape")
        presses += 1
        page.wait_for_timeout(300)
    menu_closed(page)
    assert presses <= 2, presses
    expect(page.locator("#menuBtn")).to_be_focused()
    page.keyboard.press("Control+k")
    expect(page.locator("#menuSearch")).to_be_focused()
    expect(page.locator("#menuSearch")).to_have_value("")               # a new opening starts empty
    page.keyboard.press("Control+k")                                    # Ctrl K toggles
    menu_closed(page)
    touch = new_page(390, 844, has_touch=True, is_mobile=True)
    touch.goto(console.url)
    landed(touch)
    touch.locator("#menuBtn").tap()
    expect(touch.locator("#menuTitle")).to_be_focused()
    touch.locator("#menu .shell-close").tap()
    menu_closed(touch)
    assert page.problems == [] and touch.problems == [], (page.problems, touch.problems)


@pytest.mark.parametrize("size", [(390, 844), (820, 1180)], ids=["phone", "tablet"])
def test_sheets_keep_the_history_in_order_and_a_reload_leaves_none_open(console, new_page, size):  # noqa: F811
    """Review item 3: one back after choosing a destination in a sheet returns to the page the menu was opened on;
    a dismissed sheet leaves no step behind; a reload with a sheet open opens no sheet."""
    page = new_page(*size)
    page.goto(console.url)
    landed(page)
    kind = page.evaluate("document.documentElement.dataset.device")
    assert kind == ("phone" if size[0] == 390 else "tablet"), kind
    nav.go(page, "overview")
    menu_closed(page)
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    page.keyboard.press("Escape")                                       # dismissed: its history entry is taken back
    menu_closed(page)
    expect(page.locator("html[data-view='overview']")).to_have_count(1)
    nav.go(page, "research")
    menu_closed(page)
    page.go_back()                                                      # one back: the page the menu was opened on
    expect(page.locator("html[data-view='overview']")).to_have_count(1)
    menu_closed(page)
    page.go_back()
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    page.go_forward()
    expect(page.locator("html[data-view='overview']")).to_have_count(1)
    # the browser's back while a sheet is open closes the sheet and stays on the page
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    page.go_back()
    menu_closed(page)
    expect(page.locator("html[data-view='overview']")).to_have_count(1)
    # a reload with a sheet open: the token is never kept, so the console is locked, and no sheet is open
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    page.reload()
    expect(page.locator("#locked")).to_be_visible()
    expect(page.locator("#menu")).to_be_hidden()
    assert "token" not in page.url
    page.evaluate("t => { location.hash = '#token=' + t; }", TOKEN)    # unlocked again from its link: Presence
    landed(page)
    menu_closed(page)
    assert page.problems == [], page.problems


# ---- keys -----------------------------------------------------------------------------------------------------------

def test_the_single_key_switch_turns_off_slash_question_mark_and_g_p_but_not_ctrl_k(console, new_page):  # noqa: F811
    """Builder item 16 and WCAG 2.1.4: the switch on Appearance."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    nav.go(page, "overview")
    page.locator("body").press("?")                                     # on: ? opens Appearance
    expect(page.locator("html[data-view='appearance']")).to_have_count(1)
    switch = page.get_by_role("switch", name="Single-key shortcuts")
    expect(switch).to_be_checked()
    switch.uncheck()
    nav.go(page, "overview")
    page.locator("#h-overview").focus()
    for keys in (["?"], ["/"], ["g", "p"]):
        for k in keys:
            page.keyboard.press(k)
        page.wait_for_timeout(200)
        expect(page.locator("html[data-view='overview']")).to_have_count(1)
        expect(page.locator("#menu")).to_be_hidden()
    assert page.locator("#menuBtn").get_attribute("aria-keyshortcuts") == "Control+K Meta+K"
    page.keyboard.press("Control+k")                                    # always
    expect(page.locator("#menu")).to_be_visible()
    page.keyboard.press("Escape")
    menu_closed(page)
    nav.go(page, "appearance")
    expect(switch).not_to_be_checked()                                  # the page reads the stored choice
    switch.check()
    page.locator("#h-appearance").focus()
    page.keyboard.press("g")
    page.keyboard.press("p")
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    page.locator("#h-presence").focus()
    page.keyboard.press("/")
    expect(page.locator("#menu")).to_be_visible()
    page.keyboard.press("Escape")
    menu_closed(page)
    page.locator("#askObjective").focus()                               # never while typing in a field
    page.keyboard.press("/")
    expect(page.locator("#menu")).to_be_hidden()
    expect(page.locator("#askObjective")).to_have_value("/")
    assert page.problems == [], page.problems


# ---- accessibility ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("size", [(390, 844), (1280, 900)], ids=["phone", "desktop"])
def test_axe_with_the_menu_open(console, new_page, size):  # noqa: F811
    """Review item 14, with the repo's axe helper (test_console.scan)."""
    page = new_page(*size, bypass_csp=True)   # only so axe can be injected
    page.goto(console.url)
    landed(page)
    page.add_script_tag(path=str(AXE))
    found = {}
    scan(page, found, "presence")
    page.locator("#menuBtn").click()
    expect(page.locator("#menu")).to_be_visible()
    page.wait_for_function("() => !document.getAnimations().some(a => a.playState === 'running' && "
                           "a.effect && a.effect.target && a.effect.target.closest && a.effect.target.closest('#menu'))")
    scan(page, found, "menu-open")
    page.keyboard.type("know")
    scan(page, found, "menu-search")
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / f"console-shell-menu-{size[0]}.png"))
    assert not found, found



# ---- second fix round (FIXROUND_3B_2.md) ---------------------------------------------------------------------------

LONG_LINE = "Checking claims against independent sources"   # the interpreter's "Verifying evidence" detail


TWO_LINES = ("A research task failed: the provider did not answer in time, and the retries were used up before the "
             "deadline")
THREE_LINES = TWO_LINES + ("; the task is kept with its sources so far, and you can ask again from Research when the "
                           "provider is back")
WRAPS = [(size, name, text) for size in ((360, 640), (390, 844), (844, 390), (640, 360))
         for name, text in (("short", LONG_LINE), ("two", TWO_LINES), ("three", THREE_LINES))]


@pytest.mark.parametrize("size,name,text", WRAPS, ids=[f"{w}x{h}-{n}" for (w, h), n, _ in WRAPS])
def test_a_line_that_wraps_moves_nothing_above_it(console, new_page, size, name, text):  # noqa: F811
    """Item 3 (and the mini-round's item 5): §2.3 gives the line one line high; a sentence that wraps on a phone runs on
    below it. The entity and its word keep their places to the pixel, and the line never touches the composer. On a
    phone held sideways (844x390, 640x360) there is no room for a second line: the line is one line with an ellipsis,
    its whole sentence still its text."""
    w, h = size
    page = new_page(w, h, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    before = [page.locator(s).bounding_box() for s in ("#stageHero svg.pc-svg", "#stageHero .pc-word")]
    # the sentence is set by hand, then read once the line has been fitted (its size observer runs before the next
    # paint), all in one task: the page's own state puts its own sentence back at its next change. On a slow machine
    # that change can fall inside the two frames (CI read an empty line), so the sentence is set again until it is
    # still there when the frames are over; what is measured is then measured in that same task.
    line, composer, height, clamp, cut, words = page.evaluate("""async t => {
        const l = document.getElementById('presenceLine');
        for (let tries = 0; tries < 40; tries += 1) {
            l.textContent = t; l.hidden = false;
            await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r)));
            if (l.textContent === t && !l.hidden) break;
        }
        const box = (e) => { const r = e.getBoundingClientRect(); return { y: r.top, height: r.height }; };
        return [box(l), box(document.getElementById('askForm')), parseFloat(getComputedStyle(l).lineHeight),
                getComputedStyle(l).webkitLineClamp, l.scrollHeight > l.clientHeight + 1, l.textContent]; }""", text)
    assert words == text, words                                         # the whole sentence stays its text
    if h > w:                                                           # upright: it wraps (the long ones at least)
        if name != "short" or w < 400:
            assert line["height"] >= 1.9 * height, (line, height)
    else:                                                               # sideways: one line, cut with an ellipsis
        assert clamp == "1" and line["height"] < 1.5 * height, (line, height, clamp)
        assert cut == (name != "short"), (name, cut)                    # only a sentence longer than the line is cut
    after = [page.locator(s).bounding_box() for s in ("#stageHero svg.pc-svg", "#stageHero .pc-word")]
    for a, b in zip(before, after):                                     # centres: the word may change its own text
        assert abs(a["y"] - b["y"]) < 0.5, (before, after)
        assert abs(a["x"] + a["width"] / 2 - b["x"] - b["width"] / 2) < 0.5, (before, after)
    assert line["y"] + line["height"] < composer["y"], (line, composer)   # never touches it, never goes under it
    assert page.problems == [], page.problems


def test_the_line_is_hidden_when_it_says_the_word_again(console, new_page):  # noqa: F811
    """Item 3: the comparison console-boot.mjs writes down (addsNothing), over the pairs the interpreter and the
    aggregator give today."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    pairs = [["Reading sources", "Reading sources", True], ["Finished", "Research finished", True],
             ["Finished", "Research finished with a partial report", False],
             ["Waiting for your answer", "Waiting for your answer: 1 open question", False],
             ["A task failed", "A research task failed: the provider did not answer", False],
             ["Verifying evidence", LONG_LINE, False], ["Present", "Connecting…", False]]
    got = page.evaluate("""async (pairs) => {
        const m = await import(document.querySelector('script[src*="console-boot"]').src);
        return pairs.map(([word, detail]) => [word, detail, m.addsNothing(word, detail)]); }""", pairs)
    assert got == pairs, got
    assert page.problems == [], page.problems


NODES = json.dumps({"nodes": [], "pending": [{"fingerprint": "ab" * 16}], "spark": None})


@pytest.mark.parametrize("how,motion", [("mouse", "no-preference"), ("keyboard", "no-preference"), ("mouse", "reduce"),
                                        ("keyboard", "reduce")], ids=["mouse", "keyboard", "mouse-reduced", "keyboard-reduced"])
def test_the_chip_s_device_entry_brings_the_list_into_view_by_mouse_and_by_keyboard(console, new_page, how, motion):  # noqa: F811
    """Item 4: one path for both: the list is focused, then brought into view, and kept there once Autonomy's own
    lists above it have loaded."""
    page = new_page(1440, 900, reduced_motion=motion)
    page.route("**/api/web/nodes", lambda route: route.fulfill(status=200, content_type="application/json", body=NODES))
    page.goto(console.url)
    landed(page)
    nav.go(page, "overview")
    chip = page.locator("#attention")
    expect(chip).to_be_visible()
    go = page.locator("#attentionList a.shell-go")
    if how == "mouse":
        chip.click()
        go.click()
    else:
        chip.focus()
        page.keyboard.press("Enter")
        expect(go).to_be_visible()
        go.focus()
        page.keyboard.press("Enter")
    expect(page.locator("html[data-view='autonomy']")).to_have_count(1)
    expect(page.locator("#autoNodes")).to_be_focused()
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    page.wait_for_function("""() => { const r = document.getElementById('autoNodes').getBoundingClientRect();
        return r.top >= 0 && r.top <= innerHeight - 80; }""", timeout=5000)
    page.wait_for_timeout(800)                                        # and it stays there
    top = page.locator("#autoNodes").evaluate("e => e.getBoundingClientRect().top")
    assert 0 <= top <= 900 - 80, top
    assert page.problems == [], page.problems


def test_a_wheel_while_the_page_loads_cancels_the_scroll_back_to_the_list(console, new_page):  # noqa: F811
    """Mini-round item 2: the chip's device entry opens Autonomy on its device list; Autonomy's own lists load slowly;
    the owner scrolls with the wheel meanwhile (the focus stays on the list). When the loads end, the page stays where
    the owner put it."""
    page = new_page(1440, 900, reduced_motion="reduce")
    page.route("**/api/web/nodes", lambda route: route.fulfill(status=200, content_type="application/json", body=NODES))
    held = []
    page.goto(console.url)
    landed(page)
    nav.go(page, "overview")
    expect(page.locator("#attention")).to_be_visible()
    page.route("**/api/web/autonomy", lambda route: held.append(route))    # answered only when the test says so
    page.locator("#attention").click()
    page.locator("#attentionList a.shell-go").click()
    expect(page.locator("#autoNodes")).to_be_focused()
    expect(page.locator("html[data-inflight='0']")).to_have_count(0)  # Autonomy's own list is still loading
    page.mouse.move(720, 450)
    page.mouse.wheel(0, -300)
    page.wait_for_timeout(500)
    # every programmatic scroll of the list from here on is counted (the browser's own scroll anchoring is not one)
    page.evaluate("""() => { window.__scrolls = 0; const el = document.getElementById('autoNodes'), own = el.scrollIntoView;
        el.scrollIntoView = function (...a) { window.__scrolls += 1; return own.apply(this, a); }; }""")
    assert held, "the slow request was made"
    page.unroute("**/api/web/autonomy")                                 # later reads (a refresh) are not held
    for route in held:
        route.continue_()
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    page.wait_for_timeout(800)
    assert page.evaluate("window.__scrolls") == 0, "the page jumped back to the list after the owner scrolled"
    expect(page.locator("#autoNodes")).to_be_focused()
    assert page.problems == [], page.problems


def test_a_lock_turns_the_header_word_to_not_connected_at_once(console, new_page):  # noqa: F811
    """Item 5: the word says the locked state when the console locks, not when the channel's next answer comes."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    nav.go(page, "overview")
    word = page.locator("#presence .pc-word")
    expect(word).not_to_have_text("Not connected")
    page.route("**/api/inventory*", lambda route: route.fulfill(status=403, content_type="application/json",
                                                                 body='{"error": "bad token"}'))
    page.locator("#refreshOverview").click()
    expect(page.locator("#locked")).to_be_visible()
    expect(word).to_have_text("Not connected", timeout=500)
    page.problems.clear()                                             # the refused request is logged by the browser


def test_after_an_unlock_the_header_word_is_right_within_two_seconds(console, new_page):  # noqa: F811
    """Mini-round item 3: lock (a refused token), then unlock with the console's link: the channel asks for the whole
    state at once, so the entity's word leaves "Not connected" within 2 s of the unlock (not after the server's 20 s
    hold)."""
    page = new_page(1280, 900)
    page.goto(console.url)
    landed(page)
    nav.go(page, "overview")
    word = page.locator("#presence .pc-word")
    page.route("**/api/inventory*", lambda route: route.fulfill(status=403, content_type="application/json",
                                                                 body='{"error": "bad token"}'))
    page.locator("#refreshOverview").click()
    expect(page.locator("#locked")).to_be_visible()
    expect(word).to_have_text("Not connected", timeout=500)
    page.unroute("**/api/inventory*")
    page.evaluate("t => { location.hash = '#token=' + t; }", TOKEN)
    # the one entity, wherever the unlocked page stands it (the header while loading, then Presence's large host)
    expect(page.locator(".nsf-presence .pc-word")).not_to_have_text("Not connected", timeout=2000)
    landed(page)
    page.problems.clear()                                             # the refused request is logged by the browser


def test_send_while_the_address_is_already_research_does_not_wait_for_a_route_that_never_comes(research, new_page):
    """Item 6: the composer's handler with the address already #research (the shell routes at once, no hashchange):
    the question is sent once and Send is usable again."""
    web_on(research)
    page = new_page(1280, 900)
    posts = sent(page)
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    page.evaluate("""q => { const f = document.getElementById('askObjective'); f.value = q;
        f.dispatchEvent(new Event('input', { bubbles: true }));
        document.querySelector('#askForm form').requestSubmit(); }""", "How long is the Varnel River?")
    expect(page.locator("#askStatus")).to_contain_text("Research queued")
    assert [json.loads(b)["objective"] for b in posts] == ["How long is the Varnel River?"], posts
    page.locator("#askObjective").fill("And the Orrin?")
    expect(page.locator("#askBtn")).to_be_enabled()
    assert page.evaluate("location.hash") == "#research"
    assert page.problems == [], page.problems


def paused(route):
    """The inventory as the server gives it, with writes paused by regulation."""
    response = route.fetch()
    body = response.json()
    body["regulation"]["writes_allowed"] = False
    route.fulfill(response=response, body=json.dumps(body))


def waiting(route):
    """The Presence state as the server gives it, with an approval waiting and no question counted (the chip's
    questions row without a number)."""
    try:
        response = route.fetch()                                        # a long-poll can outlive the page
    except PlaywrightError:
        return
    body = response.json()
    if not body.get("unchanged"):
        body["condition"] = sorted(set(body.get("condition") or []) | {"awaiting_permission"})
        body.setdefault("signals", {})["open_questions"] = 0
    route.fulfill(response=response, body=json.dumps(body))


CHIPS = [(w, lit) for lit in ("device+writes", "waiting+device") for w in (520, 600, 650, 700, 820)]


@pytest.mark.parametrize("width,lit", CHIPS, ids=[f"{w}-{lit}" for w, lit in CHIPS])
def test_the_chip_never_touches_the_header_entity(console, new_page, width, lit):  # noqa: F811
    """Item 8 (and the mini-round's item 1): on a Control page with two signals lit (a device waiting and writes
    paused; or an approval waiting with no question counted, "Waiting for you", and a device), the chip and the entity
    centred in the header stay at least 8 px apart; where the words would come closer the chip shows its glyph only,
    the words still its accessible name. No error event either: the chip's fit raised "ResizeObserver loop completed
    with undelivered notifications" when the entity arrived in the header and the chip dropped its words (both engines
    fire it at window; only WebKit also writes it to the console; package CW2)."""
    page = new_page(width, 900, reduced_motion="reduce")
    page.add_init_script("window.__errors = []; addEventListener('error', (e) => window.__errors.push(String(e.message)));")
    page.route("**/api/web/nodes", lambda route: route.fulfill(status=200, content_type="application/json", body=NODES))
    if lit == "device+writes":
        page.route(re.compile(r".*/api/inventory(\?.*)?$"), paused)
    else:
        page.route(re.compile(r".*/api/presence(\?.*)?$"), waiting)
    page.goto(console.url)
    landed(page)
    nav.go(page, "overview")
    chip = page.locator("#attention")
    expect(chip).to_be_visible()
    expect(chip.locator(".shell-chip-more")).to_have_text("+ 1")      # two signals lit
    if lit == "waiting+device":
        expect(chip.locator(".shell-chip-text")).to_have_text("Waiting for you")
        expect(chip.locator(".shell-chip-glyph")).to_have_text("?")
    page.wait_for_timeout(300)
    host, pill = page.locator("#presence").bounding_box(), chip.bounding_box()
    assert host["x"] + host["width"] + 8 <= pill["x"] + 0.5, (width, lit, host, pill)
    crowded = chip.evaluate("c => c.hasAttribute('data-crowded')")
    words = chip.locator(".shell-chip-text").evaluate("t => t.getBoundingClientRect().width > 1")
    assert words != crowded, (width, lit, crowded, words)              # crowded: the glyph only
    if crowded:
        expect(chip.locator(".shell-chip-glyph")).to_be_visible()
    expect(chip).to_have_accessible_name(re.compile(r"\S"))
    page.locator("header").screenshot(path=str(SHOTS / f"console-shell-header-{lit}-{width}.png"))
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems


# the chip's words as a page translation or an extension leaves them: changed in place, not through the shell
TRANSLATED = """(s) => { document.querySelector('#attention .shell-chip-text').firstChild.data = s; }"""
LONGER = "Schreibvorgänge vorübergehend angehalten, ein Gerät wartet"


@pytest.mark.parametrize("width", [700, 820])
def test_the_chip_refits_when_its_words_change_outside_the_shell(console, new_page, width):  # noqa: F811
    """REVIEW_CW2 H1: words that change without renderChip (the browser's page translation, an extension) are
    measured again, so the chip still keeps 8 px from the entity centred in the header (by dropping its words where
    they would come closer), and no "ResizeObserver loop" error is raised in either engine (shell.mjs observes the
    chip's words and refits them in a task of its own)."""
    page = new_page(width, 900, reduced_motion="reduce")
    page.add_init_script("window.__errors = []; addEventListener('error', (e) => window.__errors.push(String(e.message)));")
    page.route(re.compile(r".*/api/inventory(\?.*)?$"), paused)        # one signal: its words fit at these widths,
    page.goto(console.url)                                             # the CI runner's taller fonts too (650 px: not)
    landed(page)
    nav.go(page, "overview")
    chip = page.locator("#attention")
    expect(chip.locator(".shell-chip-text")).to_have_text("Writes paused")
    page.wait_for_timeout(300)
    assert not chip.evaluate("c => c.hasAttribute('data-crowded')"), width      # the words shown before
    page.evaluate(TRANSLATED, LONGER)
    page.wait_for_timeout(1000)                                        # WebKit's rendering updates: up to ~0.5 s apart
    host, pill = page.locator("#presence").bounding_box(), chip.bounding_box()
    assert host["x"] + host["width"] + 8 <= pill["x"] + 0.5, (width, host, pill)
    expect(chip).to_have_accessible_name(re.compile(r"\S"))
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems
