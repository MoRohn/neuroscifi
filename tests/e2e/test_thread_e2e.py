"""LIVING S1, the thread (owner decision LIVING-ANSWERS 3 and 4; ADR-115): the ask box's foot as one quiet line about
the page's focus task, on the console and on Pocket, in a real browser. Cancel is one Shift+Tab from the field and one
Tab back; it stays on screen at 320x568 with the keyboard's height taken away; the details are a real disclosure,
opened and closed by the keyboard, and say that nothing is estimated; each stage is said once, by one live region (the
entity's where it leads with the task, else the thread's; #researchLive never for the focus task); the line
fits at 320 px and at 200 % text, in both themes, without sideways scrolling, every control at least 44 px high."""
from contextlib import closing
import json
import re
import socket

import pytest
from playwright.sync_api import expect

import nav
from conftest import pair
from test_console_research import ask as console_ask, enable_web, research  # noqa: F401  (fixture)
from test_pocket_composer_e2e import KEYBOARD
from test_pocket_research_e2e import QUESTION, Spark, ask as pocket_ask
from neuroscifi.instance import store
from neuroscifi.voice import config as voice_config

HONEST = "The stage is the one the worker reports; nothing is estimated."
# what every polite live region that may speak of a task says, change by change, from the moment this runs: the
# entity's own region(s), the thread's status region and the console's #researchLive (LIVING S1 fix round, M3)
HEARD = """() => { window.heard = [];
    const watch = (el, who) => el && new MutationObserver(() => { const t = el.textContent;
        const last = window.heard.filter(h => h[0] === who).at(-1);
        if (t && !(last && last[1] === t)) window.heard.push([who, t]); })
      .observe(el, {subtree: true, childList: true, characterData: true});
    document.querySelectorAll('p.pc-vh[aria-live="polite"]').forEach(e => watch(e, 'entity'));
    watch(document.querySelector('form .ask-say, .ask-composer .ask-say'), 'thread');
    watch(document.getElementById('researchLive'), 'researchLive'); }"""


def regions_saying(heard, stage, step=None):
    """The live regions that announced `stage`: the entity's and the thread's by its step ("step 2 of 4"), or by the
    word itself for an ending; #researchLive by its sentence ("Research “…”: Reading.")."""
    def says(who, text):
        if who == "researchLive":
            return f": {stage}." in text
        return (f"step {step} of 4" in text) if step else text.startswith(stage)
    return sorted({who for who, text in heard if says(who, text)})


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)       # no research worker runs: a question stays queued, with its Cancel
    # Pocket's voice status probes the speech addresses; the defaults are this host's deployment (tests/conftest.py
    # refuses a test that reaches it), so they point at a loopback port nothing listens on: voice is simply absent
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        nowhere = f"http://127.0.0.1:{free.getsockname()[1]}"
    with closing(store.connect(s.instance)) as db:
        voice_config.update(db, {"asr_url": nowhere, "tts_url": nowhere})
    yield s
    s.close()


def details_by_keyboard(page, form):
    """Details: focused, opened with Enter (aria-expanded, the region shown, the focus kept), closed with Escape (the
    focus back on Details)."""
    toggle = page.locator(f"{form} .ask-toggle")
    region = page.locator(f"{form} .ask-details")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    assert toggle.get_attribute("aria-controls") == region.get_attribute("id")
    toggle.focus()
    page.keyboard.press("Enter")
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(region).to_be_visible()
    expect(toggle).to_be_focused()
    expect(region).to_contain_text(HONEST)
    page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(region).to_be_hidden()
    expect(toggle).to_be_focused()
    return region


def cancel_next_to_the_field(page, field, cancel):
    page.locator(field).focus()
    page.keyboard.press("Shift+Tab")
    expect(cancel).to_be_focused()
    page.keyboard.press("Tab")
    expect(page.locator(field)).to_be_focused()


def test_pocket_cancel_is_next_to_the_field_and_the_details_open_by_keyboard(spark, new_page):
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    pocket_ask(page)
    cancel = page.locator("#researchform").get_by_role("button", name="Cancel research")
    expect(cancel).to_be_visible()
    expect(page.get_by_role("button", name="Cancel research")).to_have_count(1)        # one Cancel (LIVING-ANSWERS 4)
    expect(page.locator("#researchstage")).to_have_count(0)
    cancel_next_to_the_field(page, "#objective", cancel)
    region = details_by_keyboard(page, "#researchform")
    expect(region.locator(".rsession h4")).to_have_text("Who drives this research")
    assert not page.problems, page.problems


def test_pocket_cancel_stays_after_an_empty_send_and_a_question_that_is_not_sent(spark, new_page):
    """LIVING S1 fix round, B2, two of the reproduced cases: an empty Send and Pocket's privacy check each put their
    sentence on the line; the running task's Cancel stays beside it, named with its question, and cancels it."""
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    pocket_ask(page)
    cancel = page.locator("#researchform .ask-actions [data-action='cancel']")
    expect(cancel).to_be_visible()
    page.locator("#objective").press("Enter")                                    # an empty Send
    expect(page.locator("#researchmsg")).to_have_text("Type a question first.")
    expect(cancel).to_be_visible()
    page.wait_for_timeout(3500)                                                   # a poll of the task
    expect(page.locator("#researchmsg")).to_have_text("Type a question first.")
    expect(cancel).to_be_visible()
    page.locator("#objective").fill("Mail jo@example.org about it")
    page.locator("#objective").press("Enter")                                    # Pocket's check: nothing is sent
    expect(page.locator("#researchmsg")).to_contain_text("Nothing was sent.")
    expect(cancel).to_have_count(1)
    expect(cancel).to_be_visible()
    expect(cancel).to_have_attribute("aria-label", re.compile(r"^Cancel research · “.+”$"))
    cancel.click()
    expect(page.locator("#researchmsg")).to_have_text(re.compile(r"Research cancelled\.|Cancel requested"))
    expect(page.locator("#researchform [data-action='cancel']")).to_have_count(0)
    assert not page.problems, page.problems


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("text", ["100%", "200%"], ids=["text-100", "text-200"])
def test_pocket_cancel_stays_on_screen_at_320x568_with_the_keyboard_open(spark, new_page, text, scheme):
    w, h, vvh = 320, 568, 308                     # a 260 px keyboard
    page = new_page(w, h, has_touch=True, is_mobile=True, color_scheme=scheme)
    page.add_init_script(KEYBOARD.format(w=w, vvh=vvh))
    page.goto(spark.url)
    pair(page)
    pocket_ask(page)
    if text != "100%":                            # the browser's text size setting, as the composer's tests set it
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text)
    page.locator("#objective").focus()
    expect(page.locator("html[data-keyboard='open']")).to_have_count(1)
    page.wait_for_timeout(200)
    cancel = page.locator("#researchform").get_by_role("button", name="Cancel research")
    box = cancel.bounding_box()
    head = page.evaluate("document.querySelector('body > header').getBoundingClientRect().bottom")
    # what of it shows: inside the box's scrolling part (where the actions stay at its lower edge), under the header
    # and above the keyboard
    part = page.locator("#researchform .ask-foot-in").bounding_box()
    top, bottom = max(box["y"], part["y"], head), min(box["y"] + box["height"], part["y"] + part["height"], vvh)
    print(f"S1 Cancel at {text} {scheme}: {box['y']:.1f}-{box['y'] + box['height']:.1f}, shown {top:.1f}-{bottom:.1f}")
    # whole, at either text size (G4): a short screen draws the thread as one row; Cancel is the row's one action (the
    # conversation bubble, the coordinator's rule 7: no Open beside the turn; the report is the fold's "Full report")
    assert top == box["y"] and bottom == box["y"] + box["height"], (box, part, head, vvh)
    expect(page.locator("#researchform[data-compact]")).to_have_count(1)
    expect(page.locator("#researchform[data-tight]")).to_have_count(0)
    expect(page.locator("#researchform .ask-actions [data-action]")).to_have_count(1)
    assert box["height"] >= 43.5, box
    for b in (x.bounding_box() for x in page.locator("#researchform .ask-foot :is(button, a)").all() if x.is_visible()):
        assert b["height"] >= 43.5, b
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    # the thread never overlaps the field
    field = page.locator("#objective").bounding_box()
    assert bottom <= field["y"] + 0.5, (box, field)
    page.keyboard.press("Shift+Tab")                            # one Shift+Tab from the field
    expect(cancel).to_be_focused()
    page.keyboard.press("Shift+Tab")                            # the fold button, one more Shift+Tab away
    expect(page.locator("#researchform .ask-toggle")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#researchform .ask-fold-full [data-disclosure='full']")).to_be_visible()
    assert not page.problems, page.problems


def test_console_cancel_is_next_to_the_field_and_each_stage_is_said_once(research, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(research.url)
    nav.go(page, "research")
    enable_web(page)
    page.evaluate(HEARD)
    console_ask(page, "Where does the okapi live?")        # its pages are read slowly (test_console_research.py)
    expect(page.locator("#askForm .ask-step")).to_have_text("2 of 4", timeout=30_000)
    page.wait_for_timeout(2500)                             # the announcements' gap (1.5 s) and a poll
    expect(page.locator("#report .stages")).to_have_count(0)
    expect(page.locator("#report .badges .badge", has_text="Reading")).to_have_count(0)
    cancel = page.locator("#askForm [data-action='cancel']")
    cancel_next_to_the_field(page, "#askObjective", cancel)
    details_by_keyboard(page, "#askForm")
    cancel.focus()
    page.keyboard.press("Enter")
    # V1 P-d (spec 5, brief 6): once the task the owner cancelled has stopped, the line says what was kept (in place of
    # the bare "Cancelled") and Details holds its card, whose goal carries the status word
    ending = "“Where does the okapi live?” stopped before it finished."
    expect(page.locator("#askStatus")).to_have_text(re.compile("^" + re.escape(ending + " Kept: ") + ".+" +
                                                               re.escape(". Nothing restarts by itself.") + "$"),
                                                    timeout=30_000)
    expect(page.locator("#askForm .ask-details-item", has_text=re.compile("^cancelled$"))).to_have_count(1)
    expect(page.locator("#askForm [data-action='dismiss']")).to_have_count(0)      # no Dismiss (fix round, M4)
    page.wait_for_timeout(2500)
    heard = page.evaluate("window.heard")
    print("S1 heard:", heard)
    # each stage once: one region says Reading (the entity where it leads with this task, else the thread), and the
    # ending is said by the thread alone, once (#researchLive leaves the focus task to it), and no region says it a
    # second time as the bare "Cancelled"
    assert len(regions_saying(heard, "Reading", step=2)) == 1, heard
    assert [who for who, t in heard if t.startswith(ending)] == ["thread"], heard
    assert regions_saying(heard, "Cancelled") == [], heard
    thread = [t for who, t in heard if who == "thread"]
    assert len(thread) == len(set(thread)), heard          # the thread never says the same thing twice
    assert not page.problems, page.problems


# what has the focus, outside the ask box, and lies partly under the box, the header or (`band`) the entity's band as
# painted (the composer test's rule, for either app): the point where they meet shows neither the control nor what
# holds it. Not the entity's own button: on the console at 320 px it starts under the header at the top of the page, a
# layout S1 does not touch (shell.css, ui.css). The band is checked on Pocket, whose scroll padding holds it
# (pocket/web/style.css); the console's does not, a layout outside S1
UNDER_BOX = """([sel, band]) => { const e = document.activeElement, box = document.querySelector(sel);
    if (!e || e === document.body || box.contains(e) || e.matches('a.skip, [data-presence-toggle]')) return null;
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || r.height > innerHeight / 2) return null;
    for (const c of [document.querySelector('body > header'), band ? document.querySelector('[data-stage="adjacent"]') : null, box]) {
      if (!c || c.contains(e)) continue;
      const b = c.getBoundingClientRect();
      const top = Math.max(r.top, b.top), bottom = Math.min(r.bottom, b.bottom), left = Math.max(r.left, b.left), right = Math.min(r.right, b.right);
      if (b.width < 1 || b.height < 1 || bottom - top <= 0.5 || right <= left) continue;
      const t = document.elementFromPoint((left + right) / 2, (top + bottom) / 2);
      if (!t || !(t === e || e.contains(t) || t.contains(e)))
        return [e.id || e.getAttribute('aria-label') || e.textContent.trim().slice(0, 40), Math.round(r.top), Math.round(r.bottom),
                c.id || c.tagName, Math.round(b.top), Math.round(b.bottom), innerHeight, scrollY].join(' ');
    }
    return null; }"""
SETTLED = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, 30))))"


def walk_clear_of_the_box(page, box, start, presses=70, band=False):
    """Tab from `start` through the page; every control reached outside the box is brought whole into view above it
    and under the header (WCAG 2.4.11), read as painted, twice."""
    page.locator(start).focus()
    hidden, seen = [], set()
    for _ in range(presses):
        page.keyboard.press("Tab")
        page.evaluate(SETTLED)
        hit = page.evaluate(UNDER_BOX, [box, band])
        if hit:
            page.evaluate(SETTLED)
            hit = page.evaluate(UNDER_BOX, [box, band])
        if hit:
            hidden.append(hit)
        seen.add(page.evaluate("() => document.activeElement.id || document.activeElement.textContent.trim().slice(0, 30)"))
    return hidden, seen


TEXTS = pytest.mark.parametrize("text", ["100%", "200%"], ids=["text-100", "text-200"])


@TEXTS
@pytest.mark.parametrize("size", [(390, 844), (820, 1180), (320, 568)], ids=["phone", "tablet", "w320"])
def test_pocket_every_control_comes_clear_of_the_ask_box(spark, new_page, size, text):
    """LIVING S1 fix round 2, R1: with a running focus task, at 100 % and 200 % text, every control of Research reached
    by Tab is brought whole into view above the ask box: the box takes the thread's one-row form whenever its two rows
    would cover more than COMPACT_SHARE of the screen, and the page's scroll padding follows the box's real height."""
    page = new_page(*size, has_touch=size[0] < 800, is_mobile=size[0] < 800)
    page.goto(spark.url)
    pair(page)
    pocket_ask(page)
    if text != "100%":
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text)
    page.wait_for_timeout(400)
    share, pill, foot = page.evaluate("""() => [document.getElementById('researchform').getBoundingClientRect().height / innerHeight,
        document.querySelector('#researchform .ask-pill-form').getBoundingClientRect().height,
        document.querySelector('#researchform .ask-foot').getBoundingClientRect().height]""")
    print(f"S1 R1 Pocket {size} {text}: the box covers {share:.2f} of the screen (pill {pill:.0f} px, thread {foot:.0f} px),"
          f" compact={page.locator('#researchform[data-compact]').count()}")
    # the rule: two rows only while they leave the box within the share; the one row is the floor (the pill and one
    # row with the step, Details and Cancel), 0.53 at 320x568 with 200 % text, where the base's box took 0.90
    assert page.locator("#researchform[data-compact]").count() == 1 or share <= 0.4 + 0.005, share
    hidden, seen = walk_clear_of_the_box(page, "#researchform", "#researchtitle", band=True)
    assert hidden == [], hidden
    assert "Close" in seen or any("Open" in s for s in seen), sorted(seen)
    # and again once the message bar ("Paired.") has gone: the room above the box changes with it (on a slow machine
    # the first walk outlived the bar; at 320x568 with 200 % text a wrapped control was then 1 px under the box)
    page.locator("#researchtitle").focus()
    expect(page.locator("#message")).to_have_text("", timeout=20_000)
    hidden, _ = walk_clear_of_the_box(page, "#researchform", "#researchtitle", band=True)
    assert hidden == [], hidden
    assert not page.problems, page.problems


@TEXTS
@pytest.mark.parametrize("size", [(1440, 900), (320, 568)], ids=["console", "w320"])
def test_console_every_control_comes_clear_of_the_ask_box(research, new_page, size, text):  # noqa: F811
    """R1 on the console: the same walk through Research with its focus task running."""
    page = new_page(*size)
    page.goto(research.url)
    nav.go(page, "research")
    enable_web(page)
    console_ask(page, "Where does the okapi live?")
    expect(page.locator("#askForm [data-action='cancel']")).to_be_visible(timeout=30_000)
    if text != "100%":
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text)
    page.wait_for_timeout(400)
    hidden, _ = walk_clear_of_the_box(page, "#askForm", "body")
    assert hidden == [], hidden
    assert not page.problems, page.problems


def test_pocket_a_card_that_is_not_the_focus_task_says_its_stage_itself(spark, new_page):
    """LIVING S1 fix round 2, R4: the card of the focus task leaves its stage to the thread (hidden, no status role);
    when the focus task is another (here: a second question whose research_get fails, so the old card stays), the
    card's stage line is a status region with that task's stage, the same node each time."""
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    pocket_ask(page)
    stage = page.locator("#researchcardstage")
    expect(stage).to_be_hidden()
    assert stage.get_attribute("role") is None
    first = page.evaluate("() => window.pocketAsk.focused()")
    # the new task's research_get fails (a refusal, not the machine unreachable); the old one's still answers
    page.route("**/api/research_get", lambda r: r.continue_() if json.loads(r.request.post_data or "{}").get("id") == first
               else r.fulfill(status=500, content_type="application/json", body='{"error": "internal"}'))
    page.locator("#objective").fill("Where does the okapi live?")
    page.locator("#objective").press("Enter")
    page.wait_for_function("f => window.pocketAsk.focused() && window.pocketAsk.focused() !== f", arg=first, timeout=15_000)
    expect(page.locator("#researchview h3")).to_have_text(QUESTION)                   # the old card stays
    expect(stage).to_be_visible()
    expect(stage).to_have_attribute("role", "status")
    expect(stage).not_to_be_empty()
    assert not [p for p in page.problems if "500" not in p], page.problems


@pytest.mark.parametrize("text", ["100%", "200%"], ids=["compact", "tight"])
def test_console_the_step_and_cancel_stay_on_the_line_in_one_row(research, new_page, text):  # noqa: F811
    """LIVING S1 fix round 2, R3: when the thread is one row (compact) and when its actions do not share that row
    (tight), the step and Cancel stay on the line; the page marks leave it, their count whole in Details."""
    page = new_page(320, 480)
    page.goto(research.url)
    nav.go(page, "research")
    enable_web(page)
    console_ask(page, "Where does the okapi live?")
    expect(page.locator("#askForm .ask-step")).to_have_text("2 of 4", timeout=30_000)
    if text != "100%":
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text)
    page.wait_for_timeout(400)
    expect(page.locator("#askForm[data-compact]")).to_have_count(1)
    # the conversation bubble (the coordinator's rule 7): while work runs one quiet row with Cancel alone, no Open (the
    # report is the fold's "Full report"), so the row never needs its tight form, at either text size
    expect(page.locator("#askForm[data-tight]")).to_have_count(0)
    expect(page.locator("#askForm .ask-actions [data-action]")).to_have_count(1)
    expect(page.locator("#askForm .ask-step")).to_be_visible()
    expect(page.locator("#askForm .ask-actions [data-action='cancel']")).to_be_visible()
    expect(page.locator("#askForm .ask-marks")).to_be_hidden()
    page.locator("#askForm .ask-toggle").click()
    expect(page.locator("#askForm .ask-details")).to_contain_text("pages so far")
    expect(page.locator("#askForm .ask-details > .ask-fold-full [data-disclosure='full']")).to_have_text("Full report")
    assert not page.problems, page.problems


def test_console_bubble_holds_the_sent_question_with_one_folded_icon_button(research, new_page):  # noqa: F811
    """The conversation bubble (transcript plan, package A): a typed Send starts a turn above the field with the sent
    words in the ink (never announced: they are the person's own), the form says it holds a turn (the line under the
    entity gives way), and the fold is ONE icon button, no visible word, named in plain words for what a press does,
    folded at first, unfolding in place and folding again by Escape, its target at least 44 px."""
    page = new_page(390, 844, has_touch=True, is_mobile=True)
    page.goto(research.url)
    nav.go(page, "research")
    enable_web(page)
    page.evaluate(HEARD)
    console_ask(page, "Where does the okapi live?")
    you = page.locator("#askForm .ask-you")
    expect(you).to_have_text("Where does the okapi live?", timeout=30_000)
    assert you.get_attribute("data-provisional") is None
    expect(page.locator("#askForm[data-turn]")).to_have_count(1)
    toggle = page.locator("#askForm .ask-toggle")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(toggle).to_have_attribute("aria-label", "Show details")
    assert toggle.inner_text().strip() == "" and toggle.locator("svg[aria-hidden='true']").count() == 1
    box = toggle.bounding_box()
    assert box["width"] >= 43.5 and box["height"] >= 43.5, box
    toggle.click()
    expect(toggle).to_have_attribute("aria-expanded", "true")
    expect(toggle).to_have_attribute("aria-label", "Hide details")
    expect(page.locator("#askForm .ask-details")).to_be_visible()
    page.keyboard.press("Escape")
    expect(toggle).to_have_attribute("aria-expanded", "false")
    expect(page.locator("#askForm .ask-details")).to_be_hidden()
    page.wait_for_timeout(1600)
    heard = page.evaluate("window.heard")
    assert not [t for who, t in heard if who == "thread" and t == "Where does the okapi live?"], heard
    assert not page.problems, page.problems
