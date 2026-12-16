"""LIVING S3a (ADR-119; the owner's answer 2 of 2026-12-08): the Research page's four management cards left it. Web
settings are the first card of System > Privacy and web, Monitors is a page of Mind, Provider health and Language model
are on System > Overview. In a real Chromium under the real CSP, against the in-process console of the research tests:
every old address and every link to the old place opens the new page, each moved control still acts and says so where
the person is, and each card is read when its page opens, never by Research."""
import re

import pytest
from playwright.sync_api import expect

import nav
from test_console_research import TOKEN, Research, ask, enable_web

# Every old address of the four cards (BRIEF_S3A §3), the page that holds it now, and what must be visible there: the
# element itself, or for the switches the closed "Change web settings" that holds them, as before the move.
OLD = [("#h-websettings", "privacy", "#h-websettings"), ("#webSummary", "privacy", "#webSummary"),
       ("#webSettings", "privacy", "#webSettings"), ("#webSwitches", "privacy", "#webSettings"),
       ("#swEnabled", "privacy", "#webSettings"), ("#swAutonomous", "privacy", "#webSettings"),
       ("#swPocket", "privacy", "#webSettings"), ("#swBrowser", "privacy", "#webSettings"),
       ("#swPocketRecent", "privacy", "#webSettings"), ("#h-monitors", "monitors", "#h-monitors"),
       ("#monitorList", "monitors", "#monitorList"), ("#monitorForm", "monitors", "#monitorForm"),
       ("#monTopic", "monitors", "#monTopic"), ("#monHours", "monitors", "#monHours"),
       ("#monMode", "monitors", "#monMode"), ("#h-providers", "overview", "#h-providers"),
       ("#providerTable", "overview", "#providerTable"), ("#h-reasoning", "overview", "#h-reasoning"),
       ("#llmStatus", "overview", "#llmStatus"), ("#webSettingsStatus", "privacy", "#h-websettings"),
       ("#monitorBtn", "monitors", "#monitorBtn"), ("#monitorStatus", "monitors", "#h-monitors"),
       ("#monitors", "monitors", "#h-monitors"), ("#privacy", "privacy", "#h-privacy"),
       ("#overview", "overview", "#h-overview")]
# Where the focus ends: the element itself when it can take it, else its card's heading, or the page's (Monitors has
# one card under the page's heading). "Add monitor" is disabled while web access is off.
FOCUS = {"#webSummary": "#h-websettings", "#webSettings": "#h-websettings", "#webSwitches": "#h-websettings",
         "#webSettingsStatus": "#h-websettings",
         "#monitorList": "#h-monitors", "#monitorForm": "#h-monitors", "#monitorBtn": "#h-monitors",
         "#monitorStatus": "#h-monitors", "#providerTable": "#h-providers", "#llmStatus": "#h-reasoning",
         "#monitors": "#h-monitors", "#privacy": "#h-privacy", "#overview": "#h-overview"}
SENTENCE = "Web access is on. Research tasks may now contact the public web."
# every live region that is shown and whose words come to include the sentence, as a screen reader would hear them
SAID = """s => { window.saidBy = []; new MutationObserver(() => { for (const el of document.querySelectorAll(
  '[role=status], [role=alert], [role=log], [aria-live]:not([aria-live=off])')) if (el.checkVisibility()
  && el.textContent.includes(s) && !window.saidBy.includes(el.id)) window.saidBy.push(el.id); })
  .observe(document.body, { subtree: true, childList: true, characterData: true }); }"""
GONE = ["Web settings", "Monitors", "Provider health", "Language model"]


@pytest.fixture
def research(tmp_path):
    r = Research(tmp_path)
    yield r
    r.close()


def opened(page, research):
    page.goto(research.url)
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#askObjective")).to_be_visible()


def settled(page, view):
    expect(page.locator(f"html[data-view='{view}']")).to_have_count(1)
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)


def test_every_old_link_opens_the_new_page(research, new_page):
    page = new_page(1280, 900)
    opened(page, research)
    nav.go(page, "research")
    assert len(OLD) == 25
    for address, view, shown in OLD:
        page.evaluate("a => { location.hash = a; }", address)
        settled(page, view)
        expect(page.locator(f"#{view}")).to_be_visible()
        expect(page.locator(shown)).to_be_visible()
        expect(page.locator(f"#research {shown}")).to_have_count(0)
        # an old deep link lands on the moved element, or on its card's heading when the element cannot take focus
        expect(page.locator(FOCUS.get(address, address))).to_be_focused()
        nav.go(page, "research")                                  # each address from Research, the old place
    # the same addresses from the page that holds them (no new route): the focus is the same
    for view in ("privacy", "monitors", "overview"):
        nav.go(page, view)
        for address, home, _ in OLD:
            if home != view or address == f"#{view}":
                continue
            page.locator(f"#h-{view}").focus()
            page.evaluate("() => document.activeElement.blur()")   # from nowhere, as a link elsewhere on the page
            page.evaluate("a => { location.hash = a; }", address)
            expect(page.locator(FOCUS.get(address, address))).to_be_focused()
    nav.go(page, "research")
    # Autonomy, while web access is off: its link opens Privacy and web at the card
    nav.go(page, "autonomy")
    link = page.locator("#autonomy").get_by_role("link", name="Privacy and web → Web settings")
    expect(link).to_be_visible()
    expect(page.locator("#autonomy").get_by_role("link", name=re.compile("Research"))).to_have_count(0)
    link.click()
    settled(page, "privacy")
    expect(page.locator("#h-websettings")).to_be_focused()
    expect(page.locator("#h-websettings")).to_be_in_viewport()
    # the notice "Web access is off" on Research: its words "Web settings" are the link
    nav.go(page, "research")
    expect(page.locator("#webOff")).to_be_visible()
    page.locator("#webOff").get_by_role("link", name="Web settings").click()
    settled(page, "privacy")
    expect(page.locator("#h-websettings")).to_be_focused()
    # the menu: Monitors in Mind, after Knowledge; each page's heading is its menu label
    for view, label in (("monitors", "Monitors"), ("privacy", "Privacy and web"), ("overview", "Overview")):
        nav.go(page, view)
        heading = page.locator(f"#{nav.entry('console', view)['heading']}")
        expect(heading).to_be_focused()
        expect(heading).to_have_text(label)
    page.locator("#menuBtn").click()
    mind = page.locator("#menu a.shell-entry:visible").evaluate_all("as => as.map(a => a.dataset.dest)")
    assert mind[mind.index("knowledge") + 1] == "monitors", mind
    # the palette finds each card by its own heading's words, and "monitor" puts Monitors first
    for query, view in (("monitor", "monitors"), ("monitors", "monitors"), ("provider health", "overview"),
                        ("language model", "overview"), ("web settings", "privacy")):
        page.locator("#menuSearch").fill(query)
        first = page.locator("#menu a.shell-entry:visible").first
        expect(first).to_have_attribute("data-dest", view)
    first.click()
    settled(page, "privacy")
    expect(page.locator("#h-privacy")).to_be_focused()
    assert page.title() == "NeuroSF · Owner console"           # no page has a title of its own
    assert page.problems == [], page.problems


def test_research_keeps_its_own_and_none_of_the_four(research, new_page):
    page = new_page(1280, 900)
    opened(page, research)
    nav.go(page, "research")
    headings = page.locator("#research").get_by_role("heading").all_inner_texts()
    for name in GONE:
        assert name not in headings, headings
    for kept in ("#h-research", "#refreshResearch", "#reportCard", "#h-tasks", "#webOff"):
        expect(page.locator(kept)).to_be_visible()
    expect(page.locator("#research #researchLive")).to_have_count(1)
    assert page.problems == [], page.problems


def test_moved_controls_act_and_say_so_where_the_person_is(research, new_page):
    page = new_page(1280, 900)
    opened(page, research)
    nav.go(page, "research")
    # "Turn on web access" on Research: said on Research's own status line; the focus goes to the ask field; the
    # switch's own status line on Privacy and web says it too
    page.locator("#webEnable").click()
    sentence = SENTENCE
    expect(page.locator("#taskStatusMsg")).to_have_text(sentence)
    expect(page.locator("#askObjective")).to_be_focused()
    expect(page.locator("#webOff")).to_be_hidden()
    nav.go(page, "privacy")
    expect(page.locator("#webSettingsStatus")).to_have_text(sentence)
    expect(page.locator("#webSettings")).not_to_have_attribute("open", "")      # still closed by default
    expect(page.locator("#webSummary")).to_contain_text("Web access")
    # a switch fills the visible status line
    page.locator("#webSettings summary").click()
    page.locator("#swAutonomous").check()
    expect(page.locator("#webSettingsStatus")).to_be_visible()
    expect(page.locator("#webSettingsStatus")).to_have_text("Autonomous research is on.")
    page.locator("#swAutonomous").uncheck()
    expect(page.locator("#webSettingsStatus")).to_have_text("Autonomous research is off.")
    # Refresh reads the settings again: a change made elsewhere (here, behind the page) shows
    asked = []
    page.on("request", lambda r: asked.append(r.url.split("?")[0].split("/", 3)[-1]))
    base = research.url.split("#")[0]
    changed = page.request.post(base + "api/web/config", data={"autonomous": True},
                                headers={"Authorization": f"Bearer {TOKEN}"})
    assert changed.ok, changed.text()
    expect(page.locator("#swAutonomous")).not_to_be_checked()
    page.locator("#refreshPrivacy").click()
    settled(page, "privacy")
    assert asked.count("api/web/status") == 1, asked
    expect(page.locator("#swAutonomous")).to_be_checked()
    expect(page.locator("#webSummary")).to_contain_text(re.compile(r"Autonomous research\s*On"))
    # Monitors: Add, Pause, Resume, Stop (after its confirmation) fill the visible status line
    nav.go(page, "monitors")
    expect(page.locator("#monitors .lede")).to_have_text("A monitor re-runs a topic on a schedule and records a finding "
                                                         "only when something meaningful changed.")
    expect(page.locator("#monMode option").first).to_be_attached()   # the kinds of research, from the status
    status = page.locator("#monitorStatus")
    page.locator("#monTopic").fill("Zephyr compiler releases")
    page.locator("#monitorBtn").click()
    expect(status).to_be_visible()
    expect(status).to_contain_text("Monitoring “Zephyr compiler releases” every 24 h.")
    expect(page.locator("#monitorList tbody tr")).to_have_count(1)
    page.locator("#monitorList").get_by_role("button", name=re.compile("^Pause monitor")).click()
    expect(status).to_have_text("Monitor “Zephyr compiler releases” is paused.")
    page.locator("#monitorList").get_by_role("button", name=re.compile("^Resume monitor")).click()
    expect(status).to_have_text("Monitor “Zephyr compiler releases” is active.")
    page.locator("#monitorList").get_by_role("button", name=re.compile("^Stop monitor")).click()
    expect(page.locator("#confirmDialog")).to_be_visible()
    expect(page.locator("#confirmText")).to_have_text("“Zephyr compiler releases” will no longer be re-checked. "
                                                      "Stopped monitors cannot be restarted; add a new one instead.")
    page.locator("#confirmOk").click()
    expect(status).to_have_text("Monitor “Zephyr compiler releases” is stopped.")
    # Refresh reads the monitors again: one added behind the page shows
    added = page.request.post(base + "api/web/monitors", data={"topic": "Halvard tide tables", "interval_hours": 48},
                              headers={"Authorization": f"Bearer {TOKEN}"})
    assert added.ok, added.text()
    expect(page.locator("#monitorList")).not_to_contain_text("Halvard tide tables")
    asked.clear()
    page.locator("#refreshMonitors").click()
    settled(page, "monitors")
    assert asked.count("api/web/monitors") == 1, asked
    expect(page.locator("#monitorList tbody tr")).to_have_count(2)
    expect(page.locator("#monitorList tbody tr", has_text="Halvard tide tables")).to_contain_text("Active")
    expect(page.locator("#monitorList tbody tr", has_text="Zephyr")).to_contain_text("Stopped")
    # Overview: Provider health and Language model with their sentences
    nav.go(page, "overview")
    expect(page.locator("#overview")).to_contain_text("As recorded by the last research runs; opening this page "
                                                      "contacts nothing.")
    expect(page.locator("#overview")).to_contain_text("Opening this page asks the configured model endpoint for its "
                                                      "state (nsf llm status).")
    expect(page.locator("#providerTable tbody tr").first).to_be_visible()   # no research ran yet: "not used yet"
    expect(page.locator("#overview #llmState")).to_be_visible()
    assert page.problems == [], page.problems


def test_each_card_is_read_by_its_own_page(research, new_page):
    page = new_page(1280, 900)
    asked = []
    page.on("request", lambda r: asked.append(r.url.split("?")[0].split("/", 3)[-1]))
    opened(page, research)
    nav.go(page, "overview")
    nav.go(page, "presence")
    asked.clear()
    nav.go(page, "research")
    settled(page, "research")
    page.wait_for_timeout(300)
    assert "api/web/monitors" not in asked and "api/llm/status" not in asked, asked
    asked.clear()
    nav.go(page, "overview")
    settled(page, "overview")
    expect(page.locator("#overview #llmState")).to_be_visible()
    page.wait_for_timeout(300)
    assert asked.count("api/llm/status") == 1, asked
    assert "api/web/status" in asked and "api/web/monitors" not in asked, asked
    asked.clear()
    nav.go(page, "monitors")
    settled(page, "monitors")
    assert asked.count("api/web/monitors") == 1 and "api/llm/status" not in asked, asked
    asked.clear()
    nav.go(page, "privacy")
    settled(page, "privacy")
    assert asked.count("api/web/status") == 1 and "api/llm/status" not in asked and "api/web/monitors" not in asked, asked
    assert page.problems == [], page.problems


def test_nothing_polls_while_its_page_is_hidden(research, new_page):
    """With the page's clock in hand, ten minutes pass on Presence after each of the four cards' pages was open: none
    of their endpoints is asked again, whatever the interval a timer would have."""
    page = new_page(1280, 900)
    page.clock.install()
    asked = []
    page.on("request", lambda r: asked.append(r.url.split("?")[0].split("/", 3)[-1]))
    opened(page, research)
    for view in ("research", "privacy", "monitors", "overview"):
        nav.go(page, view)
        settled(page, view)
    nav.go(page, "presence")
    settled(page, "presence")
    asked.clear()
    page.clock.run_for("10:00")
    page.wait_for_timeout(500)
    for endpoint in ("api/web/status", "api/web/monitors", "api/llm/status"):
        assert endpoint not in asked, asked
    assert page.problems == [], page.problems


@pytest.mark.parametrize("size", [(1440, 900), (390, 844)])
def test_turning_web_access_on_is_still_seen_where_it_was_done(research, new_page, size):
    """Decision 3: 8 s after "Turn on web access" on Research the sentence is still shown there, on Research's own
    status line (in the first screen at 1440 px; at 390 px the floating notice shows it first), and one live region
    said it."""
    page = new_page(*size)
    opened(page, research)
    nav.go(page, "research")
    page.evaluate(SAID, SENTENCE)
    page.locator("#webEnable").click()
    expect(page.locator("#webOff")).to_be_hidden()
    if size[0] < 600:
        expect(page.locator("#announce")).to_have_text(SENTENCE)
    page.wait_for_timeout(8000)
    line = page.locator("#research #taskStatusMsg")
    expect(line).to_be_visible()
    expect(line).to_have_text(SENTENCE)
    if size[0] >= 1280:
        expect(line).to_be_in_viewport()
    assert page.evaluate("window.saidBy") == ["taskStatusMsg"]
    assert page.problems == [], page.problems


def test_the_confirmation_leaves_the_line_once_it_is_no_longer_news(research, new_page):
    """Research's line keeps "Web access is on" only while it is true and news: it is cleared when web access goes off
    (behind the page, then one Refresh; on Privacy and web), when the next question is sent and when the person leaves
    Research; another message in the line stays."""
    page = new_page(1440, 900)
    opened(page, research)
    nav.go(page, "research")
    line, base = page.locator("#research #taskStatusMsg"), research.url.split("#")[0]

    def turn_on():
        expect(page.locator("#webOff")).to_be_visible()
        page.locator("#webEnable").click()
        expect(line).to_have_text(SENTENCE)

    def switch(enabled):
        done = page.request.post(base + "api/web/config", data={"enabled": enabled},
                                 headers={"Authorization": f"Bearer {TOKEN}"})
        assert done.ok, done.text()
    # off behind the page: one Refresh shows the notice, and the line no longer says it is on
    turn_on()
    switch(False)
    page.locator("#refreshResearch").click()
    expect(page.locator("#webOff")).to_be_visible()
    expect(line).to_have_text("")
    # off on Privacy and web: back on Research, the notice and an empty line
    turn_on()
    nav.go(page, "privacy")
    page.locator("#webSettings summary").click()
    page.locator("#swEnabled").uncheck()
    expect(page.locator("#webSettingsStatus")).not_to_contain_text("Web access is on")
    nav.go(page, "research")
    expect(page.locator("#webOff")).to_be_visible()
    expect(line).to_have_text("")
    # the next question
    turn_on()
    ask(page, "Where does the okapi live?")
    expect(line).to_have_text("")
    # leaving Research and coming back
    switch(False)
    page.locator("#refreshResearch").click()
    turn_on()
    nav.go(page, "presence")
    nav.go(page, "research")
    expect(line).to_have_text("")
    # another message in the line is never cleared by these
    page.evaluate("() => { document.getElementById('taskStatusMsg').textContent = 'Another message.'; }")
    nav.go(page, "presence")
    nav.go(page, "research")
    expect(line).to_have_text("Another message.")
    assert page.problems == [], page.problems


def test_the_confirmation_and_the_thread_keep_their_own_lines(research, new_page):
    """S3a merged with S1: with a question's thread under the ask box, "Turn on web access" (web access turned off
    behind the page) puts its sentence on Research's status line for 8 s, through the research poll, said by that
    region alone; the thread's line never takes the sentence and stays about its task."""
    page = new_page(1280, 900)
    opened(page, research)
    nav.go(page, "research")
    enable_web(page)
    ask(page, "Where does the okapi live?")                 # its pages are read slowly (test_console_research.py)
    expect(page.locator("#askForm .ask-step")).to_have_text(re.compile(r"\d of 4"), timeout=30_000)
    off = page.request.post(research.url.split("#")[0] + "api/web/config", data={"enabled": False},
                            headers={"Authorization": f"Bearer {TOKEN}"})
    assert off.ok, off.text()
    page.locator("#refreshResearch").click()
    expect(page.locator("#webOff")).to_be_visible()
    page.evaluate(SAID, SENTENCE)
    page.locator("#webEnable").click()
    line, foot = page.locator("#research #taskStatusMsg"), page.locator("#askForm .ask-foot")
    expect(line).to_have_text(SENTENCE)
    # with a report open the history card, and its line, can be below the first screen: the floating notice shows it
    if not page.evaluate("(() => { const b = document.getElementById('taskStatusMsg').getBoundingClientRect(); "
                         "return b.bottom > 0 && b.top < innerHeight; })()"):
        expect(page.locator("#announce")).to_have_text(SENTENCE)
    for _ in range(8):                                      # the research poll runs while the task is followed
        page.wait_for_timeout(1000)
        expect(line).to_have_text(SENTENCE)
        expect(line).to_be_visible()
        expect(foot).not_to_contain_text("Web access is on")
        # in view while the task runs; once it has completed, the bubble holds the outcome and the line is folded away
        # (ask.mjs finishedHere()): on a slow runner the pages are read before web access is turned off
        seen = foot.evaluate("f => ({hidden: f.hidden, words: f.innerText.trim(), "
                             "held: f.closest('form, #askForm').querySelector('.ask-status[data-held]') !== null})")
        assert seen["words"] and (not seen["hidden"] or seen["held"]), f"the thread's line went: {seen}"
    print("S3a with S1, the thread's line 8 s after:", foot.inner_text())
    assert page.evaluate("window.saidBy") == ["taskStatusMsg"]
    assert page.problems == [], page.problems


def test_monitors_on_a_phone_and_while_web_access_is_off(research, new_page):
    page = new_page(390, 844)
    opened(page, research)
    nav.go(page, "monitors")
    expect(page.locator("#monitorBtn")).to_be_disabled()
    why = page.locator("#monitorBtn").get_attribute("aria-describedby").split()[-1]
    expect(page.locator(f"#monitors #{why}")).to_have_text("Turn on web access first.")
    # its own words "Turn on web access" lead to the switch, on Research
    page.locator(f"#{why}").get_by_role("link", name="Turn on web access").click()
    settled(page, "research")
    expect(page.locator("#webEnable")).to_be_focused()
    enable_web(page)
    nav.go(page, "monitors")
    expect(page.locator("#monitorBtn")).to_be_enabled()
    page.locator("#monTopic").fill("Varnel River length re-measurements and survey reports")
    page.locator("#monitorBtn").click()
    expect(page.locator("#monitorList tbody tr")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    assert page.evaluate("(() => { const w = document.querySelector('#monitorList .tablewrap'); "
                         "return w.scrollWidth <= w.clientWidth; })()")
    for b in page.locator("#monitorList tbody button").all():
        box = b.bounding_box()
        assert box["x"] >= 0 and box["x"] + box["width"] <= 390 and box["height"] >= 43.5, box
    assert not page.problems, page.problems
