"""Pocket's ask box in a real Chromium (package ASK-B; docs/ui/PRESENCE_ARCHITECTURE.md §7, docs/ui/RESPONSIVE_SPEC.md
§3.5, §3.6): the shared ask box (presence/web/ask.mjs, mounted by pocket/web/ask-pocket.mjs) on Presence and Research.
The owner's words of 2026-12-04: "make sure the ask box is much more simplied in all versions, include a microphone icon
for switching to/from voice mode. And make it all less clunky and the 'kind of research' selector should be removed
and the model/system should automate and select automatically." So: no kind of research on any page or in any
request; every outcome in today's sentences on the box's one state line; the microphone in the box only while the
paired Spark offers voice, its first use opening Voice, never capturing on its own; the box at §3.5's height (52 px on
a phone, 56 on a tablet) at rest and with a state line, in light and dark; nothing focusable under it."""
from contextlib import closing
import json
import re

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, expect

import nav
from conftest import AXE, SHOTS, pair
from test_console import Console, landed as console_landed
from test_pocket_research_e2e import QUESTION, Spark, posts
from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


def tasks(spark):
    with closing(store.connect(spark.instance)) as db:
        return orchestrator.listing(db)


def landed(page, dest):
    expect(page.locator(f"html[data-view='{dest}']")).to_have_count(1)


def line(page):
    return page.locator("#researchmsg")


def send(page, text):
    page.locator("#objective").fill(text)
    page.locator("#researchsubmit").click()


def refuse(page, spark, status, error):
    """The Spark answers research_submit with this status and error code, signed as the Spark signs its replies (an
    unsigned reply is one Pocket cannot confirm, and says so)."""
    page.route("**/api/research_submit", lambda r: spark.fulfill_signed(r, {"error": error}, status))


# ---- no kind of research ---------------------------------------------------------------------------------------------

KIND = """() => [...document.querySelectorAll('select, [role=listbox], [role=radiogroup], fieldset')]
    .filter(e => /kind of research|let your spark choose|choose for me/i.test(e.textContent + ' ' + (e.getAttribute('aria-label') || '')))
    .map(e => e.id || e.tagName)"""


def test_no_page_offers_a_kind_of_research_and_no_request_carries_one(spark, new_page):
    page = new_page()
    sent = posts(page)
    page.goto(spark.url)
    pair(page)
    for dest in [e["id"] for e in nav.destinations() if e["app"] == "pocket"]:
        nav.go(page, dest)
        expect(page.locator("#researchmode")).to_have_count(0)
        assert page.evaluate(KIND) == [], dest
        assert "Kind of research" not in page.locator("body").inner_text(), dest
    nav.go(page, "presence")
    send(page, QUESTION)
    page.wait_for_timeout(1000)
    landed(page, "presence")          # the report no longer opens by itself (ADR-149): Presence, its entity, stays
    expect(line(page)).to_contain_text("Queued on your machine")       # this Spark runs no research worker of its own
    bodies = [json.loads(raw) for route, raw in sent if route == "research_submit"]
    assert len(bodies) == 1 and set(bodies[0]) == {"objective", "request"}, bodies
    assert [t["objective"] for t in tasks(spark)] == [QUESTION]
    assert page.problems == [], page.problems


# ---- every outcome in today's sentences ------------------------------------------------------------------------------

OUTCOMES = [
    (429, "rate_limited", "Limit reached: up to 10 questions per hour from your linked devices together. Try again later."),
    (429, "daily_budget", "Your machine's daily research budget is used up. Nothing was queued. It renews tomorrow, or the "
                          "owner can raise it."),
    (507, "writes_paused", "Your machine has paused new research because its storage needs attention. Nothing was queued. "
                           "Try again after the owner frees space."),
    (400, "private_data", "Refused by your machine: the question contains personal details such as an e-mail address, a "
                          "phone number or a name you marked private. Nothing was stored or searched. Remove personal "
                          "details and send again."),
    (503, "unavailable", "Your machine could not do that right now (error 503). Try again in a moment."),
]


@pytest.mark.parametrize("status, error, words", OUTCOMES, ids=[o[1] for o in OUTCOMES])
def test_a_refusal_of_the_spark_is_said_in_today_s_words_and_the_question_stays(spark, new_page, status, error, words):
    page = new_page(routed=True)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    refuse(page, spark, status, error)
    send(page, "Zephyr compiler release notes")
    expect(line(page)).to_have_text(words)
    expect(page.locator("#objective")).to_have_value("Zephyr compiler release notes")
    if error == "private_data":
        expect(page.locator("#objective")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#outboxlist li")).to_have_count(0)                  # nothing waits: the Spark said no
    assert all(p == f"Failed to load resource: the server responded with a status of {status} ()" or "status of" in p
               for p in page.problems), page.problems


def test_research_off_on_the_spark_is_said_and_the_question_stays(spark, new_page):
    page = new_page(routed=True)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    refuse(page, spark, 404, "not_found")
    send(page, "Zephyr compiler release notes")
    # said once where a person reads and hears it: the note (the ask box, its line and its announcer, is hidden at once)
    expect(page.locator("#researchnote:visible, #researchmsg:visible").filter(has_text="Research is not available from your machine.")) \
        .to_have_count(1)
    landed(page, "presence")                                                  # Research is closed to this device now


# what Playwright's WebKit writes for a request it could not make while offline (Chromium: net::ERR_INTERNET_DISCONNECTED)
WEBKIT_OFFLINE = "Failed to load resource: WebKit encountered an internal error"

# every error event of the page, "ResizeObserver loop …" included, which only a listener for `error` sees (the console's
# file's ERRORS, fix round 1 of ASK-B, C4)
ERRORS = "(() => { window.__errors = []; addEventListener('error', (e) => window.__errors.push(String(e.message))); })()"


def no_errors(page):
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems


def test_pocket_s_own_checks_send_nothing(spark, new_page):
    """Send with an empty field (C8), too long in characters (Send is held and the count says why), too long in bytes,
    and the privacy check: nothing leaves the device, and the line says what to do in the console's words (B4); then the
    window is resized with the box grown by a line: no error event at any point (C4)."""
    page = new_page(reduced_motion="reduce")
    page.add_init_script(ERRORS)
    sent = posts(page)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    page.locator("#researchsubmit").click(force=True)                          # Send, the field empty (C8)
    expect(line(page)).to_have_text("Type a question first.")
    # the field takes 300 characters at most (maxlength); a longer text can still arrive (a script, an old browser)
    page.evaluate("document.getElementById('objective').value = 'a'.repeat(301)")
    page.locator("#objective").dispatch_event("input")
    # the console's count; the line says what to do
    expect(page.locator("#objectivecount")).to_have_text("301 of 300 characters")
    expect(line(page)).to_have_text("Shorten the question to send it.")
    expect(page.locator("#researchsubmit")).to_be_disabled()
    page.locator("#objective").press("Enter")                                 # Enter sends nothing either
    page.evaluate("document.getElementById('objective').value = 'é\\u0001'.repeat(150)")   # 300 characters, 1216 bytes
    page.locator("#objective").dispatch_event("input")
    # within its characters, over its bytes: only then are the bytes named
    expect(page.locator("#objectivecount")).to_have_text("Too long by 192 bytes.")   # the instruction once (W2):
    expect(line(page)).to_have_text("Shorten the question to send it.")                # on the line
    expect(page.locator("#researchsubmit")).to_be_disabled()
    page.locator("#objective").press("Enter")
    send(page, "Write to jo@example.org about the Zephyr compiler")
    expect(line(page)).to_have_text(
        "Nothing was sent. The question contains an e-mail address. Remove personal details and send again.")
    expect(page.locator("#objective")).to_have_attribute("aria-invalid", "true")
    for w, h in ((844, 390), (360, 640), (1180, 820), (390, 844)):                # resized with the line showing
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(200)
    page.wait_for_timeout(300)
    assert not [r for r, _ in sent if r == "research_submit"], "nothing leaves the device"
    no_errors(page)


def offline(page, spark, on):
    spark.bridge.server.verify_request = (lambda request, address: False) if on else (lambda request, address: True)
    page.context.set_offline(on)


def test_queued_working_completed_then_offline_waits_and_is_sent_once(spark, new_page):
    """The line follows the question it sent through its stages; offline, the next one waits on the device, the box
    says so before and after Send, and it is sent once, with the same key, when the Spark answers again. No error event
    on the way (C4)."""
    page = new_page()
    page.add_init_script(ERRORS)
    sent = posts(page)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    send(page, QUESTION)
    expect(line(page)).to_contain_text("Queued on your machine")
    spark.work()
    # LIVING S1: once the entity no longer shows this task, the thread names it ("Completed · “question”")
    expect(line(page)).to_have_text(re.compile(r"^Completed( · “.+”)?$"), timeout=45_000)
    # no Open on the line while the bubble holds this question's turn (ADR-149): its report is the fold's "Full report"
    expect(page.locator("#researchform").get_by_role("button", name="Open", exact=True)).to_have_count(0)
    expect(page.locator("#researchform [data-disclosure='full']")).to_have_text("Full report")
    offline(page, spark, True)
    page.locator("#objective").fill("Compare the Zephyr and Aurora compilers")
    expect(line(page)).to_have_text(
        "This device is offline. Your question will wait here and be sent once your machine answers.")
    page.locator("#researchsubmit").click()
    # the line says so (a failed poll of the page may say "Machine unreachable" over it, as #researchmsg did): the row
    expect(line(page)).not_to_have_text("")
    expect(page.locator("#outboxlist li")).to_contain_text("Waiting to send")
    expect(page.locator("#outboxsend")).to_be_enabled()
    offline(page, spark, False)
    expect(line(page)).to_have_text("Sent a waiting question to your machine.", timeout=15_000)
    bodies = [json.loads(raw) for route, raw in sent if route == "research_submit"]
    assert len(bodies) == 3 and bodies[1] == bodies[2] and set(bodies[1]) == {"objective", "request"}, bodies
    assert sorted(t["objective"] for t in tasks(spark)) == sorted([QUESTION, "Compare the Zephyr and Aurora compilers"])
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")


def test_unpaired_the_box_is_not_shown_and_the_page_says_why(spark, new_page):
    page = new_page()
    page.goto(spark.url + "?share_url=https://example.org/a")
    landed(page, "presence")
    expect(page.locator("#researchform")).to_be_hidden()
    expect(page.locator("#researchnote")).to_have_text("Shared link ready. Review the question, then send it yourself.")
    pair(page)
    landed(page, "presence")
    expect(page.locator("#researchform")).to_be_visible()
    expect(page.locator("#objective")).to_have_value("Summarize: https://example.org/a")


# ---- one announcement per change ------------------------------------------------------------------------------------

SAID = """() => { window.__said = []; const say = document.getElementById('researchsay');
    new MutationObserver(() => { const t = say.textContent; if (t) window.__said.push(t); })
      .observe(say, {childList: true, characterData: true, subtree: true}); }"""


def test_each_change_of_the_line_is_announced_once(spark, new_page):
    page = new_page()
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    page.evaluate(SAID)
    send(page, "Write to jo@example.org about the Zephyr compiler")
    expect(line(page)).to_contain_text("Nothing was sent")
    page.wait_for_timeout(1800)
    send(page, QUESTION)
    expect(line(page)).to_contain_text("Queued on your machine")
    page.wait_for_timeout(1800)
    said = page.evaluate("window.__said")
    assert said[0].startswith("Nothing was sent") and said[-1].startswith("Queued on your machine"), said
    assert all(a != b for a, b in zip(said, said[1:])), said                 # never the same words twice in a row
    assert len(said) == len(set(said)), said


# ---- the microphone ---------------------------------------------------------------------------------------------------

# on MediaDevices.prototype: WebKit can collect navigator.mediaDevices' script wrapper, and a counter set on it with it
# (test_console_composer_e2e.py COUNT_CAPTURES, package CW)
COUNT_CAPTURES = """() => { window.__captures = 0;
    const md = MediaDevices.prototype, real = md.getUserMedia;
    md.getUserMedia = function (c) { window.__captures += 1; return real.call(this, c); }; }"""
# the test's Spark has no voice address: it also answers what the client sends of the engine's fake microphone (silence
# in Chromium; a tone in Playwright's WebKit, which the client hears as speech and uploads: two 404s before this line)
# Written once the panel's first reading of the voice services has landed (voice-ui.mjs refreshStatus, on mount):
# a reading that lands later sets voiceIn and voiceOut back to what the services say, and the tap then opens the
# voice page instead of capturing (red ci 49319423785, B6: on the slower runner the reading came after this)
ALLOWED = """async () => { const c = window.__nsfVoice.client, health = document.querySelector('.nsfv-health');
    while (health && health.textContent.startsWith('Checking')) await new Promise((ok) => setTimeout(ok, 20));
    c.t.post = async (op) => (op === 'capture' ? { granted: true } : {});
    c.t.audio = async () => ({});
    Object.assign(c, { session: 'ask-b', mode: 'voice_text', consented: true, consentedHere: true, voiceIn: true,
                       voiceOut: true, outputMuted: false, blocked: false });
    c.changed(); }"""


def test_the_microphone_is_absent_while_the_spark_offers_no_voice(spark, new_page):
    page = new_page(routed=True)
    page.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                         body=json.dumps({"voice": False})))
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    expect(page.locator("#researchform")).to_be_visible()
    expect(page.locator("#askvoice")).to_be_hidden()
    expect(page.locator("#researchform button.nsfv-talk")).to_be_hidden()


def test_the_microphone_switches_to_and_from_voice_mode(spark, new_page):
    """Nothing is captured on load or pairing; the first tap opens Voice; "Type instead" there returns to the page the
    person came from with the focus in the field; where the rule allows (O31) a tap starts in place; live, the icon
    says so by its shape and a tap stops it; "Type instead" stops a live microphone too. No error event (C4)."""
    page = new_page()
    page.add_init_script(ERRORS)
    page.add_init_script(f"({COUNT_CAPTURES})()")
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    talk = page.locator("#researchform button.nsfv-talk")
    expect(talk).to_be_visible()
    expect(talk).to_have_accessible_name("Talk")
    page.wait_for_timeout(500)
    assert page.evaluate("window.__captures") == 0, "nothing is captured on load"
    off = talk.locator("path").get_attribute("d")
    talk.click()                                                              # first use: Voice opens
    landed(page, "voice")
    assert page.evaluate("window.__captures") == 0
    back = page.get_by_role("button", name="Type instead")
    expect(back).to_be_visible()
    back.click()
    landed(page, "presence")
    expect(page.locator("#objective")).to_be_focused()
    page.evaluate(ALLOWED)
    talk.click()                                                              # allowed: in place
    expect(talk).to_have_accessible_name("Microphone on")
    landed(page, "presence")
    assert page.evaluate("window.__captures") == 1
    assert talk.locator("path").get_attribute("d") != off                      # told apart by shape, not colour alone
    nav.go(page, "research")                                                  # a change of page stops nothing
    expect(talk).to_have_accessible_name("Microphone on")
    talk.click()                                                              # live: a tap stops it
    expect(talk).to_have_accessible_name("Talk")
    assert page.evaluate("window.__nsfVoice.client.micOn") is False
    talk.click()                                                              # on again, then "Type instead" on Voice
    expect(talk).to_have_accessible_name("Microphone on")
    nav.go(page, "voice")
    page.get_by_role("button", name="Type instead").click()
    landed(page, "research")
    expect(page.locator("#objective")).to_be_focused()
    page.wait_for_function("() => window.__nsfVoice.client.micOn === false")
    expect(page.locator("#attention")).to_be_hidden()
    no_errors(page)


# an on-device recognizer that listens until it is stopped (the phone dictates on the device); like a browser's, it says
# when it has started (its start event), and only then does the page say the microphone is on (fix round 2 of ASK-B, M1)
LISTENS = """(() => {
    class Fake { constructor(){ this.processLocally = false; }
      static async available(o){ return o.processLocally && o.langs.join() === 'en-US' ? 'available' : 'unavailable'; }
      start(){ window.__recognition = this; setTimeout(() => window.__recognition === this && this.onstart && this.onstart(), 50); }
      abort(){ window.__recognition = null; } stop(){ this.onend && this.onend(); } }
    Fake.prototype.processLocally = false;
    window.SpeechRecognition = Fake; })()"""


@pytest.mark.parametrize("voice", [False, True], ids=["no-voice", "voice-offered"])
def test_dictate_is_the_microphone_icon_s_where_the_spark_offers_no_voice(spark, new_page, voice):
    """Owner decision ASK-ANSWERS: "Should fold into the microphone icon and be same layout/design to console for
    conformity in UI across devices". No More and no Dictate button. Where the Spark offers no voice and the phone
    dictates, the icon dictates into the field: a tap starts it (the browser's microphone is not asked for: on-device
    recognition), the icon shows it live, a second tap stops it. Where the Spark offers voice too, the icon is voice
    mode's (the lead's reading: voice wins)."""
    page = new_page(routed=True)
    page.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                         body=json.dumps({"voice": voice})))
    page.add_init_script(f"({COUNT_CAPTURES})()")
    page.add_init_script(LISTENS)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    mic = page.locator("#askvoice button")
    expect(page.locator("#dictate, #askmorebtn, .ask-more")).to_have_count(0)
    if voice:
        expect(mic).to_have_accessible_name("Talk")
        mic.click()
        landed(page, "voice")                                                 # voice mode, as on the console
        assert page.evaluate("window.__recognition") is None, "no dictation started"
        return
    expect(mic).to_have_accessible_name("Dictate")
    expect(mic).to_have_attribute("data-state", "off")
    mic.click()
    expect(mic).to_have_accessible_name("Microphone on")
    expect(mic).to_have_attribute("data-state", "live")
    expect(line(page)).to_have_text("Microphone active · dictating on this device")   # once it listens (M1)
    expect(page.locator("#attention")).to_have_accessible_name("Microphone on")
    landed(page, "presence")
    assert page.evaluate("window.__recognition") is not None
    mic.click()                                                               # a second tap stops it
    expect(mic).to_have_accessible_name("Dictate")
    expect(page.locator("#attention")).to_be_hidden()
    assert page.evaluate("window.__recognition") is None, "the recognizer was aborted"
    assert page.evaluate("window.__captures") == 0, "no capture of the voice panel"
    assert page.problems == [], page.problems


# ---- sizes (RESPONSIVE_SPEC §3.5) -------------------------------------------------------------------------------------

def spec_class(w, h):
    if w > h and h < 500 and w < 1000:
        return "phone"
    return "phone" if w < 600 else "tablet"


# 320x568 … 1180x820, 844x390 (a phone sideways), and 390x422 and 640x400 (200 % zoom)
SIZES = [(320, 568), (360, 640), (390, 844), (430, 932), (820, 1180), (1180, 820), (844, 390), (390, 422), (640, 400)]
MEASURE = """() => { const f = document.getElementById('researchform'), bar = f.querySelector('.ask-bar'),
    field = document.getElementById('objective'), head = document.querySelector('body > header');
    const r = (e) => { const b = e.getBoundingClientRect(); return [b.top, b.height, b.width, b.bottom]; };
    return { form: r(f), bar: r(bar), field: r(field), header: head.getBoundingClientRect().bottom,
             lh: parseFloat(getComputedStyle(field).lineHeight), pad: parseFloat(getComputedStyle(field).paddingTop),
             scrolls: field.scrollHeight > field.clientHeight + 1, border: getComputedStyle(bar).borderTopStyle,
             borderWidth: parseFloat(getComputedStyle(bar).borderTopWidth),
             fits: document.documentElement.scrollHeight <= innerHeight + 1 }; }"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("size", SIZES, ids=[f"{w}x{h}" for w, h in SIZES])
def test_the_ask_box_is_the_spec_s_size_at_rest_with_a_line_and_with_six_lines(spark, new_page, size, scheme):
    w, h = size
    page = new_page(w, h, color_scheme=scheme, reduced_motion="reduce")
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    expect(page.locator("#researchform")).to_be_visible()
    page.wait_for_timeout(300)
    want = 52 if spec_class(w, h) == "phone" else 56
    rest = page.evaluate(MEASURE)
    assert abs(rest["bar"][1] - want) <= 0.5, (rest, want)
    expect(page.locator("#researchform .ask-foot")).to_be_hidden()
    assert rest["border"] == "solid" and rest["borderWidth"] >= 1, rest
    if w > h and h < 500:
        assert rest["fits"], "Presence fits a phone held sideways without scrolling"
    # a state line (Pocket's own privacy check: nothing is sent), above the pill, the pill where it was
    send(page, "jo@example.org?")
    expect(line(page)).to_contain_text("Nothing was sent")
    with_line = page.evaluate(MEASURE)
    assert abs(with_line["bar"][1] - want) <= 0.5 and abs(with_line["bar"][0] - rest["bar"][0]) <= 0.5, with_line
    assert with_line["form"][1] > rest["form"][1] and with_line["form"][0] >= with_line["header"], with_line
    # six lines and more: the field grows to six lines or 40svh, whichever is less, then scrolls; never over the header
    page.locator("#objective").fill("\n".join(f"line {n}" for n in range(1, 9)))
    six = page.evaluate(MEASURE)
    cap = min(6 * six["lh"] + 2 * six["pad"], 0.4 * h)
    assert six["field"][1] <= cap + 1 and six["scrolls"], (six, cap)
    assert six["form"][0] >= six["header"], six
    print(f"ASK-B-SIZE {w}x{h} {scheme}: rest pill {rest['bar'][1]:.1f} top {rest['bar'][0]:.1f} width "
          f"{rest['bar'][2]:.1f}, box {rest['form'][1]:.1f}; with a line pill {with_line['bar'][1]:.1f} top "
          f"{with_line['bar'][0]:.1f}, box {with_line['form'][1]:.1f}; six lines field {six['field'][1]:.1f} pill "
          f"{six['bar'][1]:.1f} box {six['form'][1]:.1f} (cap {cap:.1f})")
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / f"ask-b-{w}x{h}-{scheme}.png"))
    assert page.problems == [], page.problems


COVERED = """() => { const f = document.getElementById('researchform').getBoundingClientRect(), e = document.activeElement;
    if (!e || document.getElementById('researchform').contains(e) || e === document.body) return null;
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return null;
    const hit = r.height < 100 ? r.bottom > f.top + 0.5 && r.top < f.bottom - 0.5 : r.top >= f.top - 0.5;   // a region: not all of it
    return hit ? (e.id || e.textContent.trim().slice(0, 40)) : null; }"""


@pytest.mark.parametrize("size", [(390, 844), (844, 390), (390, 422), (1180, 820)],
                         ids=["phone", "sideways", "zoom", "tablet"])
def test_nothing_focused_is_hidden_under_the_ask_box_with_its_state_line(spark, new_page, size):
    """WCAG 2.4.11: on Research, with the box grown by a state line, every control reached with Tab shows clear of it,
    and the page's end scrolls above it."""
    page = new_page(*size)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    send(page, QUESTION)
    expect(line(page)).to_contain_text("Queued on your machine")
    page.locator("#researchtitle").focus()                                    # at once: the page may still be moving
    hidden = []
    for _ in range(60):
        page.keyboard.press("Tab")
        # the contract: after each Tab the focused control is clear of the box once the page has settled, with a
        # deadline. --ask-h is written in the frame after the line is rewritten, so what it places (the message bar,
        # the page's bottom scroll padding) is one frame late; every measured hit was the bar's Dismiss (worst: 2
        # frames, 144 runs at 390x422, ASK-B round 2)
        try:
            page.wait_for_function(f"() => ({COVERED})() === null", timeout=250)
        except PlaywrightTimeoutError:
            hidden.append(page.evaluate(COVERED) or "covered for 250 ms")
    assert hidden == [], hidden
    # the same contract as above, for the page's end: once the page has settled, with a deadline. The task goes on
    # while the Tabs are pressed (a card or a report can still arrive and make the page longer), and the bottom scroll
    # padding follows the box a frame later, so one scroll and one reading taken at once lost that race on the slower
    # CI runner (828 against 581, run 49314925792); a page whose end stays under the box still fails here
    end = """() => { window.scrollTo(0, document.documentElement.scrollHeight);
        const kids = [...document.querySelectorAll('#research *')].filter(e => e.checkVisibility()
            && e.getBoundingClientRect().height > 0);
        return [Math.max(...kids.map(e => e.getBoundingClientRect().bottom)),
                document.getElementById('researchform').getBoundingClientRect().y]; }"""
    try:
        page.wait_for_function(f"() => {{ const [last, top] = ({end})(); return last <= top + 0.5; }}", timeout=3000)
    except PlaywrightTimeoutError:
        last, top = page.evaluate(end)
        assert last <= top + 0.5, (last, top)
    assert page.problems == [], page.problems


def test_the_ask_box_keeps_a_visible_border_in_forced_colours(spark, new_page):
    page = new_page(390, 844, forced_colors="active")
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    bar = page.locator("#researchform .ask-bar").evaluate("""b => { const s = getComputedStyle(b);
        return [s.borderTopStyle, parseFloat(s.borderTopWidth), s.borderTopColor, s.backgroundColor]; }""")
    assert bar[0] == "solid" and bar[1] >= 1 and bar[2] != bar[3], bar


# A phone's on-screen keyboard, as the browser reports it: the visual viewport {vvh} px tall at {w} px wide (§3.6), on a
# device with a touch screen (an iPhone reports 5 touch points; Playwright's WebKit reports 0 even with has_touch, and
# the ask box takes a shorter visible part for a keyboard only where there are touch points)
KEYBOARD = """(() => {{ const target = new EventTarget();
    if (!navigator.maxTouchPoints) Object.defineProperty(Navigator.prototype, 'maxTouchPoints', {{ configurable: true, get: () => 5 }});
    const vv = {{ width: {w}, height: {vvh}, offsetTop: 0, offsetLeft: 0, pageTop: 0, pageLeft: 0, scale: 1,
      addEventListener: target.addEventListener.bind(target), removeEventListener: target.removeEventListener.bind(target),
      dispatchEvent: target.dispatchEvent.bind(target) }};
    Object.defineProperty(window, 'visualViewport', {{ configurable: true, get: () => vv }}); }})()"""


# 390x844 with a 344 px keyboard, and a phone held sideways with a 200 px one (fix round 1 of ASK-B, C14: there the
# state, above the pill, never goes under the header)
@pytest.mark.parametrize("size", [(390, 844, 500), (844, 390, 190)], ids=["phone", "sideways"])
def test_with_the_keyboard_open_the_pill_and_the_caret_stay_in_view(spark, new_page, size):
    w, h, vvh = size
    page = new_page(w, h, has_touch=True, is_mobile=True)
    page.add_init_script(KEYBOARD.format(w=w, vvh=vvh))
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    page.locator("#objective").focus()
    expect(page.locator("html[data-keyboard='open']")).to_have_count(1)
    page.locator("#objective").fill("Zephyr compiler release notes")
    page.wait_for_timeout(200)
    pill = page.locator("#researchform .ask-bar").bounding_box()
    field = page.locator("#objective").bounding_box()
    head = page.evaluate("document.querySelector('body > header').getBoundingClientRect().bottom")
    assert pill["y"] + pill["height"] <= vvh + 0.5 and pill["y"] >= head, (pill, head)
    assert field["y"] >= head and field["y"] + field["height"] <= vvh + 0.5, field
    # with a state line the box keeps room for it above the pill, and stays inside what the keyboard leaves
    page.locator("#objective").fill("jo@example.org?")
    page.locator("#objective").press("Enter")                                 # sent from the keyboard: it stays open
    expect(line(page)).to_contain_text("Nothing was sent")
    expect(page.locator("#objective")).to_be_focused()
    page.wait_for_timeout(200)
    form = page.locator("#researchform").bounding_box()
    state = page.locator("#researchform .ask-foot").bounding_box()
    print(f"C14 {w}x{h} keyboard {h - vvh}: header {head:.1f}, box {form['y']:.1f}-{form['y'] + form['height']:.1f}, "
          f"state {state['y']:.1f}-{state['y'] + state['height']:.1f}, pill {pill['y']:.1f}")
    assert form["y"] >= head - 0.5 and form["y"] + form["height"] <= vvh + 0.5, form
    assert state["y"] >= head - 0.5, (state, head)                             # the state never under the header
    expect(line(page)).to_be_in_viewport()
    page.locator("#objective").blur()
    expect(page.locator("html[data-keyboard='open']")).to_have_count(0)


# ---- axe --------------------------------------------------------------------------------------------------------------

def serious(page):
    page.add_script_tag(path=str(AXE))
    found = page.evaluate("""axe.run(document,{resultTypes:['violations']}).then(r =>
        r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' '))})))""")
    return [v for v in found if v["impact"] in ("serious", "critical")]


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_axe_finds_nothing_serious_at_rest_typing_with_a_line_and_offline(spark, new_page, scheme):
    page = new_page(390, 844, bypass_csp=True, color_scheme=scheme)   # only so axe can be injected
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    assert serious(page) == [], "at rest"
    page.locator("#objective").fill("Zephyr compiler release notes")
    assert serious(page) == [], "while typing"
    send(page, "jo@example.org?")
    expect(line(page)).to_contain_text("Nothing was sent")
    assert serious(page) == [], "with a state line"
    nav.go(page, "research")
    offline(page, spark, True)
    send(page, "Zephyr compiler release notes")
    expect(page.locator("#outboxlist li")).to_have_count(1)
    assert serious(page) == [], "offline, a question waiting"
    offline(page, spark, False)


# ---- fix round 1 of ASK-B (.omc/handoffs/presence/FIXROUND_ASK_B.md) ---------------------------------------------------

# an on-device recognizer whose check takes window.__gateMs (the gate's wait), counting every recognizer made
SLOW_GATE = """(() => {
    class Fake { constructor(){ window.__made = (window.__made || 0) + 1; }
      static async available(o){ await new Promise((done) => setTimeout(done, window.__gateMs || 0));
        return o.processLocally && o.langs.join() === 'en-US' ? 'available' : 'unavailable'; }
      start(){ window.__recognition = this; setTimeout(() => window.__recognition === this && this.onstart && this.onstart(), 50); }
      abort(){ window.__recognition = null; } stop(){ this.onend && this.onend(); } }
    Fake.prototype.processLocally = false;
    window.SpeechRecognition = Fake; })()"""


def test_two_quick_taps_on_dictate_start_nothing_and_the_start_is_shown(spark, new_page):
    """C2: from the first tap the icon shows the start (its name says it, its ring is dashed: not by hue alone); a
    second tap while the check runs cancels the start and no recognizer is ever made; one tap then starts one."""
    page = new_page(routed=True)
    page.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                         body=json.dumps({"voice": False})))
    page.add_init_script(ERRORS)
    page.add_init_script(SLOW_GATE)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    mic = page.locator("#askvoice button")
    expect(mic).to_have_accessible_name("Dictate")
    page.evaluate("window.__gateMs = 800")
    mic.click()
    expect(mic).to_have_accessible_name("Starting dictation")
    expect(mic).to_have_attribute("data-state", "asking")
    mic.click()                                                               # a second tap inside the wait: cancelled
    expect(mic).to_have_accessible_name("Dictate")
    page.wait_for_timeout(1200)                                               # the check ends: still nothing
    assert page.evaluate("window.__made || 0") == 0 and page.evaluate("window.__recognition || null") is None
    expect(mic).to_have_accessible_name("Dictate")
    page.evaluate("window.__gateMs = 0")
    mic.click()
    expect(mic).to_have_accessible_name("Microphone on")
    assert page.evaluate("window.__made") == 1
    mic.click()
    expect(mic).to_have_accessible_name("Dictate")
    no_errors(page)


def test_a_partial_voice_status_reply_reads_what_it_lacks_as_off(spark, new_page):
    """B2: a Spark answering {"voice": true} and nothing else: the parts it lacks read as off, with no page error, on
    Presence, Voice and Research."""
    page = new_page(routed=True)
    page.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                         body=json.dumps({"voice": True})))
    page.add_init_script(ERRORS)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    expect(page.locator("#researchform")).to_be_visible()
    nav.go(page, "voice")
    nav.go(page, "research")
    page.wait_for_timeout(500)
    no_errors(page)


# what has the focus, outside the ask box, and lies partly under the header, the dock or the message bar
UNDER = """() => { const e = document.activeElement, form = document.getElementById('researchform');
    if (!e || e === document.body || form.contains(e)) return null;
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || r.height > innerHeight / 2) return null;
    if (e.matches('a.skip')) return null;               // the skip link stands over the header (ui.css, z-index 50)
    const bar = document.getElementById('message').textContent ? document.getElementById('messagebar') : null;
    const over = [document.querySelector('body > header'), form, bar].filter((c) => c && !c.contains(e)).map((c) => c.getBoundingClientRect())
      .filter((c) => c.width > 1 && c.height > 1 && r.left < c.right && r.right > c.left && r.top < c.bottom - 0.5 && r.bottom > c.top + 0.5);
    return over.length ? (e.id || e.getAttribute('aria-label') || e.textContent.trim().slice(0, 40)) : null; }"""
# UNDER as painted, at the rule's own time: the keeper (ask.mjs) acts in the frame after the one whose layout changed,
# so the test reads after the frame after that, once that frame has painted (a task after it), and again one frame
# later; a control counts as covered when both reads find it so. A read inside a frame callback alone can see the
# dock already taller while the bar above it still stands on the dock's last height: ask.mjs writes --ask-h from its
# ResizeObserver, which runs later in that frame, before it paints (measured frame by frame at 390x844: the dock
# 187 -> 211 px, --ask-h 187 -> 211 one callback later, the bar never painted over the dock).
# Both reads must also find the same layout (the dock's and the bar's boxes, the page's scroll): while the dock grows
# in frames one after another (the reply's "Queued", then the task opening), the second read can fall in the frame of
# the next growth, before the rule's frame after it (caught on CI 2026-12-11: the dock 187 -> 285 -> 307 px in two
# frames, the rule clearing the control at each, the read between them). Then the reads go on frame by frame, up to
# 30, until two in a row see one layout: a control counts as covered only when it stays covered once the layout holds.
PAINTED = """() => { const frame = () => new Promise((done) => requestAnimationFrame(() => setTimeout(done)));
    const under = (""" + UNDER + """);
    const layout = () => { const f = document.getElementById('researchform').getBoundingClientRect();
      const m = document.getElementById('messagebar'), b = m ? m.getBoundingClientRect() : { top: 0, height: 0 };
      return [f.top, f.height, b.top, b.height, scrollY].map(Math.round).join(); };
    return frame().then(frame).then(frame).then(async () => {
      let a = under(), was = layout();
      for (let i = 0; i < 30; i++) {
        await frame();
        const b = under(), now = layout();
        if (!a || !b) return null;
        if (now === was) return b;
        a = b; was = now;
      }
      return a; }); }"""
# the CI runner's wider fallback font, as NSF_E2E_FONT_ADJUST=0.60 draws it, set by the test itself
WIDER = """(() => { const set = () => { const e = document.documentElement; if (!e) return false;
    e.style.fontSizeAdjust = '0.6'; return true; };
  if (!set()) new MutationObserver((m, o) => { if (set()) o.disconnect(); }).observe(document, { childList: true }); })()"""
# a message that stays until Dismiss (a problem's), so the bar is up for the whole walk
STAYS = "() => { document.getElementById('message').textContent = 'Your machine is unreachable. Check that this device is on the same network and Pocket is running on your machine.'; }"


@pytest.mark.parametrize("font", ["normal", "0.60"])
@pytest.mark.parametrize("size", [(390, 844), (844, 390)], ids=["phone", "sideways"])
def test_nothing_focused_is_under_the_header_the_dock_or_the_message_bar(spark, new_page, size, font):
    """B1 and C3: with the message bar up, a question sent, and Tab pressed at once or 50, 100, 200 or 400 ms after the
    submit, while the task opens and the dock grows by its state, no control reached lies under the header, the dock or
    the bar ("Cancel research" at 844x390 and "Take ownership" at 390x844 were, under the bar)."""
    page = new_page(*size)
    if font == "0.60":
        page.add_init_script(WIDER)
    page.add_init_script(ERRORS)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    seen, hidden = set(), []
    for n, delay in enumerate((0, 50, 100, 200, 400)):
        page.evaluate(STAYS)
        send(page, f"{QUESTION} ({n})")
        if delay:
            page.wait_for_timeout(delay)
        page.locator("#researchtitle").focus()
        for _ in range(60):
            page.keyboard.press("Tab")
            name = page.evaluate("() => { const e = document.activeElement; return e.id || e.textContent.trim().slice(0, 40); }")
            seen.add(name)
            hit = page.evaluate(PAINTED)
            if hit:
                hidden.append((delay, hit))
        expect(line(page)).to_contain_text("Queued on your machine")
    assert hidden == [], hidden
    assert "Cancel research" in seen, sorted(seen)
    no_errors(page)


LOW = """(sel) => { const form = document.querySelector(sel).getBoundingClientRect(), head = document.querySelector('body > header')
      .getBoundingClientRect().bottom, max = document.documentElement.scrollHeight - innerHeight;
    const all = [...document.querySelectorAll('main a[href], main button, main input, main summary, main [tabindex="0"]')]
      .filter((e) => e.checkVisibility() && !e.closest(sel) && e.getBoundingClientRect().height > 0 && e.getBoundingClientRect().height < 80);
    for (const e of all) { const r = e.getBoundingClientRect(), y = scrollY + r.bottom - (form.top - 4);
      if (y < 0 || y > max) continue;
      scrollTo(0, y); const s = e.getBoundingClientRect();
      if (s.top < head + 4) continue;
      e.focus({ preventScroll: true });
      if (document.activeElement === e) return e.id || e.textContent.trim().slice(0, 40); }
    return null; }"""
GROW = """(id) => { const f = document.getElementById(id); f.value = Array.from({ length: 8 }, (_, n) => 'line ' + n).join('\\n');
    f.dispatchEvent(new Event('input', { bubbles: true })); }"""
SETTLE = "() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => setTimeout(done, 100))))"


def test_a_low_control_stays_clear_when_the_dock_grows(spark, new_page):
    """C3 and B1: a control focused 4 px above the dock stays clear of it when the dock grows by six lines (the text
    arrives while the focus is elsewhere), and of the message bar when a message comes up over it: one frame later the
    page has brought it into view."""
    page = new_page(390, 844)
    page.add_init_script(ERRORS)
    page.goto(spark.url)
    pair(page)
    page.locator("#dismiss").click()
    nav.go(page, "research")
    send(page, QUESTION)
    expect(page.get_by_role("button", name="Cancel research")).to_be_visible()
    # LIVING S1: the thread's Cancel shows from the Send; the card no longer opens by itself (ADR-149): the list opens it
    expect(page.locator("#researchview")).to_be_hidden()
    page.get_by_role("button", name="Open: " + QUESTION).click()
    expect(page.locator("#researchview h3")).to_have_text(QUESTION)
    page.locator("#objective").fill("")
    page.evaluate(SETTLE)
    low = page.evaluate(LOW, "#researchform")
    assert low, "a control just above the dock"
    assert page.evaluate(UNDER) is None
    page.evaluate(GROW, "objective")
    page.evaluate(SETTLE)
    assert page.evaluate("document.activeElement.id || document.activeElement.textContent.trim().slice(0, 40)") == low
    assert page.evaluate(UNDER) is None, low
    page.locator("#objective").fill("")                                       # the dock back at rest, then the bar
    page.evaluate(SETTLE)
    low = page.evaluate(LOW, "#researchform")
    assert low and page.evaluate(UNDER) is None
    page.evaluate(STAYS)
    page.evaluate(SETTLE)
    assert page.evaluate(UNDER) is None, ("under the message bar", low)
    no_errors(page)


BAR = """() => { const r = (e) => { const b = e.getBoundingClientRect(); return { l: b.left, r: b.right, t: b.top, b: b.bottom }; };
    return { bar: r(document.getElementById('messagebar')), pill: r(document.querySelector('#researchform .ask-bar')),
             form: r(document.getElementById('researchform')) }; }"""


@pytest.mark.parametrize("size", [(390, 844), (820, 1180), (844, 390)], ids=["phone", "tablet", "sideways"])
def test_the_message_bar_stands_in_the_dock_s_column_above_it(spark, new_page, size):
    """B1: the bar takes the dock's column (the pill's width and centre line) directly above the dock and its state,
    never across the page's text: Research's end scrolls clear of it."""
    page = new_page(*size)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    send(page, QUESTION)
    expect(line(page)).to_contain_text("Queued on your machine")
    page.evaluate(STAYS)
    page.wait_for_timeout(300)
    m = page.evaluate(BAR)
    assert abs((m["bar"]["l"] + m["bar"]["r"]) / 2 - (m["pill"]["l"] + m["pill"]["r"]) / 2) <= 1, m
    assert abs((m["bar"]["r"] - m["bar"]["l"]) - (m["pill"]["r"] - m["pill"]["l"])) <= 1, m
    assert m["form"]["t"] - 8.5 <= m["bar"]["b"] <= m["form"]["t"] + 0.5, m      # directly above the dock and its state
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(200)
    last = page.evaluate("""() => { const kids = [...document.querySelectorAll('#research *')].filter(e => e.checkVisibility()
        && e.getBoundingClientRect().height > 0); return Math.max(...kids.map(e => e.getBoundingClientRect().bottom)); }""")
    assert last <= page.evaluate(BAR)["bar"]["t"] + 0.5, (last, page.evaluate(BAR))


@pytest.mark.parametrize("hold", ["none", "focus", "pointer"])
def test_a_confirmation_leaves_after_6_seconds_but_not_while_it_is_held(spark, new_page, hold):
    """B1: "Paired." asks nothing of the person: it leaves by itself after 6 seconds, but not while the focus or the
    pointer is inside the bar; it leaves when they do. A problem's message stays until Dismiss (RT-B-02,
    test_pocket_uat.py)."""
    page = new_page()
    page.clock.install()
    page.goto(spark.url)
    pair(page)
    expect(page.locator("#message")).to_have_text("Paired.")
    if hold == "focus":
        page.locator("#dismiss").focus()
    elif hold == "pointer":
        page.locator("#message").hover()
    message = "document.getElementById('message').textContent"                # read at once: the clock also runs on its own
    page.clock.run_for(5500)
    assert page.evaluate(message) == "Paired."
    page.clock.run_for(600)
    if hold == "none":
        assert page.evaluate(message) == ""
        return
    page.clock.run_for(4000)
    assert page.evaluate(message) == "Paired."                                # held: it stays
    if hold == "focus":
        page.evaluate("document.activeElement.blur()")                       # the focus leaves the bar
    else:
        page.mouse.move(1, 1)
    page.clock.run_for(100)
    expect(page.locator("#message")).to_have_text("")


LOOK = """(sel) => { const e = document.querySelector(sel), s = getComputedStyle(e), b = e.getBoundingClientRect();
    return { bg: s.backgroundColor, border: [s.borderTopStyle, s.borderTopWidth, s.borderTopColor], radius: s.borderTopLeftRadius,
             least: parseFloat(s.minBlockSize), height: b.height, ink: s.color }; }"""


def contrast(a, b):
    def lum(rgb):
        c = [int(x) / 255 for x in rgb.split("(")[1].split(")")[0].split(",")[:3]]
        c = [x / 12.92 if x <= 0.03928 else ((x + 0.055) / 1.055) ** 2.4 for x in c]
        return 0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]
    hi, lo = sorted((lum(a), lum(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_research_off_the_note_takes_the_pill_s_place_and_look(spark, new_page, scheme):
    """B5: where the ask box stood, the note "Research is not available from your machine." has the pill's surface, edge,
    radius and least height, its words in the muted ink at 4.5:1 or better: the box's place is recognisable."""
    page = new_page(390, 844, color_scheme=scheme, routed=True)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    pill = page.evaluate(LOOK, "#researchform .ask-bar")
    refuse(page, spark, 404, "not_found")
    send(page, "Zephyr compiler release notes")
    note = page.locator(".pocket-ask > #researchnote")
    expect(note).to_have_text("Research is not available from your machine.")
    look = page.evaluate(LOOK, ".pocket-ask > #researchnote")
    assert (look["bg"], look["border"], look["radius"]) == (pill["bg"], pill["border"], pill["radius"]), (look, pill)
    assert look["least"] == pill["least"] and look["height"] >= pill["least"] - 0.5, (look, pill)
    ink = page.evaluate("getComputedStyle(document.documentElement).getPropertyValue('--ink-muted').trim()")
    assert ink and contrast(look["ink"], look["bg"]) >= 4.5, (look, ink, contrast(look["ink"], look["bg"]))
    print(f"B5 {scheme}: note {look}, contrast {contrast(look['ink'], look['bg']):.2f}")


# ---- fix round 2 of ASK-B ---------------------------------------------------------------------------------------------

def test_offline_the_question_that_waits_is_the_box_s_resting_line(spark, new_page):
    """W1: while a question waits on the device, the line names it: within 10 s of Send (the sentence said at Send
    shows first), cut at 90 characters with an ellipsis and an emoji at the cut whole; typing keeps it; a second
    question: "… and 1 more"; on Presence and on Research; back online each is sent once and the line goes."""
    page = new_page(390, 844)
    page.add_init_script(ERRORS)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    offline(page, spark, True)
    head = "Compare the build speed of the Zephyr and Aurora compilers on large projects and on older lap"[:88]
    first, second = head + "🙂 in one short table", "When was the Aurora compiler released?"
    assert len(head) == 88
    send(page, first)
    expect(line(page)).to_contain_text(f"Waiting to send “{head}🙂…”", timeout=10_000)    # the emoji whole, then …
    page.locator("#objective").press_sequentially("Wha")
    page.wait_for_timeout(300)
    expect(line(page)).to_contain_text(f"Waiting to send “{head}🙂…”")
    page.locator("#objective").fill("")
    send(page, second)
    expect(line(page)).to_contain_text(f"Waiting to send “{second}” and 1 more", timeout=10_000)
    for dest in ("research", "presence"):
        nav.go(page, dest)
        expect(line(page)).to_contain_text(f"Waiting to send “{second}” and 1 more")
    offline(page, spark, False)
    for _ in range(40):                                                       # the outbox sends one after the other
        if len(tasks(spark)) >= 2:
            break
        page.wait_for_timeout(500)
    expect(line(page)).not_to_contain_text("Waiting to send", timeout=10_000)
    expect(line(page)).not_to_contain_text("Sending", timeout=10_000)
    page.wait_for_timeout(1000)
    assert sorted(t["objective"] for t in tasks(spark)) == sorted([first, second]), tasks(spark)   # each sent once
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    # the browser's own line for each request it could not make while offline, and nothing else
    assert [p for p in page.problems if "net::ERR_INTERNET_DISCONNECTED" not in p and p != WEBKIT_OFFLINE] == [], page.problems


# the count, the line and the row that holds them; the muted ink as this page computes it
COUNT = """() => { const c = document.getElementById('objectivecount'), s = document.getElementById('researchmsg'),
    row = c.parentElement, b = (e) => e.getBoundingClientRect(), cs = getComputedStyle(row);
    const out = { count: [b(c).top, b(c).bottom, b(c).width], status: [b(s).top, b(s).bottom],
      inner: b(row).width - parseFloat(cs.paddingLeft) - parseFloat(cs.paddingRight), colour: getComputedStyle(c).color };
    const p = document.createElement('p'); p.style.color = 'var(--ink-muted)'; row.append(p);
    out.muted = getComputedStyle(p).color; p.remove(); return out; }"""


@pytest.mark.parametrize("text_size", [None, "200%"], ids=["text-100", "text-200"])
@pytest.mark.parametrize("size", [(320, 568), (390, 844)], ids=["320x568", "390x844"])
def test_the_count_has_a_line_of_its_own_under_the_sentence(spark, new_page, size, text_size):
    """W3: when the count and a sentence show together the count is on its own line under the sentence, the row's
    whole width, in the muted ink; and the instruction is said once, on the line (W2)."""
    page = new_page(*size)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    if text_size:                                  # the browser's text size setting, as the console's tests set it
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text_size)
    for fill, count in (("'é\\u0001'.repeat(150)", "Too long by 192 bytes."), ("'x'.repeat(301)", "301 of 300 characters")):
        page.evaluate(f"document.getElementById('objective').value = {fill}")
        page.locator("#objective").dispatch_event("input")
        expect(page.locator("#objectivecount")).to_have_text(count)
        expect(line(page)).to_have_text("Shorten the question to send it.")
        page.wait_for_timeout(100)
        m = page.evaluate(COUNT)
        print(f"W3 {size} {text_size}: {m}")
        assert m["count"][0] >= m["status"][1] - 0.5, ("the count under the sentence", m)
        assert m["count"][2] >= m["inner"] - 1, ("the count's line is the row's whole width", m)
        assert m["colour"] == m["muted"], m


LOOK_BAR = "() => getComputedStyle(document.getElementById('messagebar')).boxShadow"


@pytest.mark.parametrize("scheme", ["light", "dark"])
def test_the_message_bar_looks_like_the_pill(spark, new_page, scheme):
    """W6: on Presence and on Research the message bar has the pill's surface, border and radius, and no shadow."""
    page = new_page(390, 844, color_scheme=scheme)
    page.goto(spark.url)
    pair(page)
    for dest in ("presence", "research"):
        nav.go(page, dest)
        page.evaluate(STAYS)
        page.wait_for_timeout(200)
        pill, bar = page.evaluate(LOOK, "#researchform .ask-bar"), page.evaluate(LOOK, "#messagebar")
        assert (bar["bg"], bar["border"], bar["radius"]) == (pill["bg"], pill["border"], pill["radius"]), (dest, bar, pill)
        assert page.evaluate(LOOK_BAR) == "none", dest


def test_with_the_keyboard_open_the_message_bar_rides_above_the_dock(spark, new_page):
    """L1: with the on-screen keyboard open (a 344 px keyboard at 390x844) the message bar stands directly above the
    dock, and above its state when one shows, inside what the keyboard leaves of the screen."""
    w, h, vvh = 390, 844, 500
    page = new_page(w, h, has_touch=True, is_mobile=True)
    page.add_init_script(KEYBOARD.format(w=w, vvh=vvh))
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    page.locator("#objective").focus()
    expect(page.locator("html[data-keyboard='open']")).to_have_count(1)
    page.evaluate(STAYS)
    for state in (False, True):
        if state:
            page.locator("#objective").fill("jo@example.org?")
            page.locator("#objective").press("Enter")
            expect(line(page)).to_contain_text("Nothing was sent")
        page.wait_for_timeout(300)
        m = page.evaluate(BAR)
        print(f"L1 state {state}: {m}")
        assert m["form"]["t"] - 8.5 <= m["bar"]["b"] <= m["form"]["t"] + 0.5, m
        assert m["bar"]["t"] >= 0 and m["bar"]["b"] <= vvh + 0.5, m


# every text the message bar's live region (#message, role status) takes, with its aria-live at that moment
HEARD = """() => { window.__heard = []; const m = document.getElementById('message');
    new MutationObserver(() => window.__heard.push([m.textContent, m.getAttribute('aria-live')]))
      .observe(m, { childList: true, characterData: true, subtree: true }); }"""


# a browser without speech recognition: Speak an activity says so, a problem of its own (not the pairing's)
NO_SPEECH = """for (const name of ['SpeechRecognition', 'webkitSpeechRecognition'])
    Object.defineProperty(window, name, { value: undefined, configurable: true, writable: true });"""


@pytest.mark.parametrize("ends", ["after-6-s", "dismissed"])
def test_a_problem_is_not_lost_to_a_confirmation(spark, new_page, ends):
    """L8 (the lead's rule of round 2, as corrected): a problem that is showing, from another action (Speak an
    activity, on a browser without recognition) and still true, is not lost to a plain confirmation: "Paired." shows,
    and is announced; when its 6 seconds end, or Dismiss is pressed while it shows (that dismisses the confirmation
    only), the problem is back, not announced again (the same message: aria-live off while it returns), and stays
    until Dismiss."""
    page = new_page()
    page.add_init_script(NO_SPEECH)
    page.goto(spark.url)
    nav.show(page, "#speak")
    page.locator("#speak").locator("xpath=..").locator("summary").click()     # its details open
    page.locator("#speak").click()
    problem = "On-device recognition unavailable. Tap an activity instead."
    expect(page.locator("#message")).to_have_text(problem)
    page.evaluate(HEARD)
    nav.go(page, "spark")
    page.locator("#code").fill("test-only")
    page.locator("#pairform button").click()
    expect(page.locator("#linkstate")).to_have_text("Paired with your machine")
    expect(page.locator("#message")).to_have_text("Paired.")                  # the action's only sign: shown
    if ends == "dismissed":
        page.locator("#dismiss").click()                                      # dismisses the confirmation only
        expect(page.locator("#message")).to_have_text(problem)
    else:
        expect(page.locator("#message")).to_have_text(problem, timeout=10_000)   # its 6 s over: the problem is back
    heard = page.evaluate("window.__heard")
    assert ["Paired.", None] in heard and [problem, "off"] in heard, heard    # announced: the confirmation alone
    page.wait_for_timeout(1500)
    expect(page.locator("#message")).to_have_text(problem)                    # it stays
    expect(page.locator("#message")).not_to_have_attribute("aria-live", "off")   # a later message is announced
    page.locator("#dismiss").click()
    expect(page.locator("#message")).to_have_text("")


@pytest.mark.parametrize("ends", ["after-6-s", "dismissed"])
def test_the_success_of_the_same_action_ends_its_problem(spark, new_page, ends):
    """H1 (the lead's decision after the third review): "Paired." is the success of pairing, so the code that was not
    accepted is no longer a problem: once the confirmation has had its 6 seconds, or is dismissed, the bar is empty and
    stays empty; the false "That code was not accepted" never comes back."""
    page = new_page()
    page.goto(spark.url)
    nav.go(page, "spark")
    page.locator("#code").fill("not-the-code")
    page.locator("#pairform button").click()
    expect(page.locator("#message")).to_contain_text("That code was not accepted")   # the Spark's answer has come
    pair(page)                                                                        # "Paired." shows
    if ends == "dismissed":
        page.locator("#dismiss").click()
        expect(page.locator("#message")).to_have_text("")
        page.wait_for_timeout(6500)                                                   # past the confirmation's 6 s
    else:
        expect(page.locator("#message")).to_have_text("", timeout=10_000)
        page.wait_for_timeout(1500)
    expect(page.locator("#message")).to_have_text("")                                 # it stays empty


# Speak an activity on a device whose US English pack is missing until window.__pack says "available"; the recognizer
# then hears one label (package W, the lead's addition: the speech review's own problems are named "review")
PACK = """(() => {
    class Fake { constructor(){ this.processLocally = false; }
      static async available(o){ return o.processLocally && o.langs.join() === 'en-US' ? (window.__pack || 'unavailable') : 'unavailable'; }
      start(){ setTimeout(() => { this.onresult && this.onresult({results: [Object.assign([{transcript: 'walk'}], {isFinal: true})]});
        this.onend && this.onend(); }, 50); }
      abort(){} stop(){} }
    Fake.prototype.processLocally = false;
    window.SpeechRecognition = Fake; })()"""


@pytest.mark.parametrize("action", ["review", "pair"])
def test_the_success_of_the_same_action_ends_its_other_problems(spark, new_page, action):
    """H1, for the problems that had no action's name (package W, the lead's addition): "Local US English pack
    unavailable…" is a problem of the speech review, so "Review the suggested activity before sharing." ends it; "Paired,
    but history is unavailable right now…" is a problem of pairing, so the next "Paired." ends it. Once the confirmation
    is dismissed the bar stays empty: the problem, false by then, does not come back."""
    page = new_page(routed=True)
    page.add_init_script(PACK)
    page.goto(spark.url)
    if action == "review":
        pair(page)
        nav.show(page, "#speak")
        page.locator("#speak").locator("xpath=..").locator("summary").click()     # its details open
        page.locator("#speak").click()
        expect(page.locator("#message")).to_have_text("Local US English pack unavailable. Tap an activity instead.")
        page.evaluate("window.__pack = 'available'")
        page.locator("#speak").click()
        expect(page.locator("#message")).to_have_text("Review the suggested activity before sharing.")
    else:
        page.route("**/api/episodes", lambda r: r.fulfill(status=500, content_type="application/json",
                                                          body=json.dumps({"error": "unavailable"})))
        nav.go(page, "spark")
        page.locator("#code").fill("test-only")
        page.locator("#pairform button").click()
        expect(page.locator("#message")).to_have_text("Paired, but history is unavailable right now. Use Refresh history.")
        page.unroute("**/api/episodes")
        page.evaluate("window.pocketSetPair('')")           # the pairing is gone here (as when the vault holds none)
        spark.bridge.invite("second-code-for-w")
        pair(page, "second-code-for-w")                       # "Paired." shows
    page.locator("#dismiss").click()
    expect(page.locator("#message")).to_have_text("")
    page.wait_for_timeout(6500)                               # past the confirmation's 6 s
    expect(page.locator("#message")).to_have_text("")         # it stays empty


def test_shared_ends_the_share_s_failure(spark, new_page):
    """H1: "Shared with your Neuro agent." is the success of sharing, so a failed share's message ("Could not confirm sharing…") does not come
    back once the confirmation has had its 6 seconds."""
    page = new_page(routed=True)
    page.goto(spark.url)
    pair(page)
    nav.show(page, '[data-tag="walk"]')
    page.locator('[data-tag="walk"]').click()
    page.route("**/api/save", lambda r: r.fulfill(status=500, content_type="application/json", body="{}"))
    nav.show(page, "#save")
    page.locator("#save").click()
    expect(page.locator("#message")).to_have_text("Could not confirm sharing. Refresh history before retrying.")
    page.unroute("**/api/save")
    page.locator("#save").click()
    expect(page.locator("#message")).to_have_text("Shared with your Neuro agent.")
    expect(page.locator("#message")).to_have_text("", timeout=10_000)                 # its 6 s over: nothing comes back
    page.wait_for_timeout(1500)
    expect(page.locator("#message")).to_have_text("")


PILL ="(sel) => { const b = document.querySelector(sel).getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; }"


@pytest.mark.parametrize("direction", ["ltr", "rtl"])
def test_research_on_a_tablet_held_sideways_is_the_console_s_to_the_pixel(spark, tmp_path, new_page, direction):
    """W5: at 1180x820 the pill on Pocket's Research stands where the console's does (within 1 px), centred in the room
    beside the entity's column, in both directions; neither the pill nor the page's content overlaps that column."""
    (tmp_path / "console").mkdir()
    c = Console(tmp_path / "console")
    try:
        cp = new_page(1180, 820)
        cp.goto(c.url)
        console_landed(cp)
        cp.evaluate("d => { document.documentElement.dir = d; }", direction)
        nav.go(cp, "research")
        cp.wait_for_timeout(300)
        want = cp.evaluate(PILL, "#askForm .ask-bar")
    finally:
        c.close()
    page = new_page(1180, 820)
    page.goto(spark.url)
    pair(page)
    page.evaluate("d => { document.documentElement.dir = d; }", direction)
    nav.go(page, "research")
    page.wait_for_timeout(300)
    got = page.evaluate(PILL, "#researchform .ask-bar")
    print(f"W5 {direction}: Pocket {got}, console {want}")
    assert all(abs(a - b) <= 1 for a, b in zip(got, want)), (got, want)
    column = page.evaluate(PILL, "#stageAdjacent")
    for name, r in (("pill", got), ("content", page.evaluate(PILL, "#research"))):
        assert r[0] >= column[0] + column[2] - 0.5 or r[0] + r[2] <= column[0] + 0.5, (name, r, column)


# M3: a control the person put under the header stays there. Two buttons and room are added to the page's content so
# that the page scrolls on every size; then the content changes height, as a poll's redraw does
PROBE = """() => { const m = document.querySelector('main'), add = (tag, id, size) => { const e = document.createElement(tag);
    e.id = id; if (size) e.style.blockSize = size + 'px'; else { e.type = 'button'; e.textContent = id; } m.append(e); return e; };
  add('div', 'm3top', 700); add('button', 'm3before'); add('button', 'm3probe'); add('div', 'm3end', 1600); }"""
STILL = """() => ({ y: scrollY, focused: document.activeElement.id, visible: document.activeElement.matches(':focus-visible'),
    head: document.querySelector('header').getBoundingClientRect().bottom,
    top: document.getElementById('m3probe').getBoundingClientRect().top })"""


def scrolled_by_the_person(page, how):
    """Focus #m3probe by a click or by Tab, scroll it under the header with the wheel, then change the content's
    height; returns the page before and after."""
    page.evaluate(PROBE)
    page.locator("#m3before").scroll_into_view_if_needed()
    if how == "pointer":
        page.locator("#m3probe").click()
    else:
        page.locator("#m3before").click()
        page.keyboard.press("Tab")
    page.evaluate(SETTLE)
    s = page.evaluate(STILL)
    assert s["focused"] == "m3probe" and s["visible"] == (how == "keyboard"), s
    w, h = page.viewport_size["width"], page.viewport_size["height"]
    page.mouse.move(w / 2, h / 2)
    page.mouse.wheel(0, s["top"] - s["head"] + 10)
    page.wait_for_timeout(600)
    before = page.evaluate(STILL)
    assert before["top"] < before["head"], ("the person scrolled it under the header", before)
    page.evaluate("() => { document.getElementById('m3end').style.blockSize = '1900px'; }")
    page.evaluate(SETTLE)
    page.evaluate(SETTLE)
    return before, page.evaluate(STILL)


@pytest.mark.parametrize("how", ["pointer", "keyboard"])
def test_a_control_the_person_scrolled_under_the_header_stays_there(spark, new_page, how):
    """M3: a button clicked (or reached by Tab), then scrolled under the header with the wheel, then the content
    changes height: the page stays where the person put it."""
    page = new_page(390, 844)
    page.add_init_script(ERRORS)
    page.goto(spark.url)
    pair(page)
    page.locator("#dismiss").click()
    nav.go(page, "research")
    before, after = scrolled_by_the_person(page, how)
    assert (after["y"], after["focused"]) == (before["y"], "m3probe"), (before, after)
    no_errors(page)


# the focused row of the entity's panel, whether its box meets the dock's, and the page's scroll
# every element brought into view from now on (the rule's own scrollIntoView; where the row stands in a fixed or sticky
# host a call moves nothing a person sees, so the call itself is what is counted)
SPY = """() => { window.__brought = []; if (window.__spied) return; window.__spied = true;
    const own = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (...a) { window.__brought.push(this.className || this.id || this.tagName); return own.apply(this, a); }; }"""
ROW = """(form) => { const e = document.activeElement, f = document.querySelector(form).getBoundingClientRect(),
    r = e.getBoundingClientRect();
    return { row: !!e.closest('.pc-panel'), meets: r.bottom > f.top + 0.5 && r.top < f.bottom && r.right > f.left && r.left < f.right,
             y: scrollY, panel: document.querySelector('.pc-panel').scrollTop }; }"""


def panel_row_over_the_dock(page, form, field):
    """Open the entity's panel from the keyboard, Tab to its last row, let the dock grow by six lines: the page before
    and after. The panel lies over the dock, so the row is not covered and nothing moves."""
    page.evaluate("() => { const e = document.createElement('div'); e.style.blockSize = '1600px'; document.querySelector('main').append(e); }")
    page.locator(".pc-toggle:visible").first.focus()
    page.keyboard.press("Enter")
    expect(page.locator(".pc-panel")).to_be_visible()
    for _ in range(40):
        if page.evaluate("document.activeElement.matches('.pc-panel .pc-close')"):
            break
        page.keyboard.press("Tab")
    page.evaluate(SETTLE)
    before = page.evaluate(ROW, form)
    assert before["row"], before
    page.evaluate(SPY)
    page.evaluate(GROW, field)
    page.evaluate(SETTLE)
    page.evaluate(SETTLE)
    return before, {**page.evaluate(ROW, form), "brought": page.evaluate("window.__brought")}


@pytest.mark.parametrize("size", [(390, 844), (820, 1180), (1180, 820)], ids=["phone", "tablet", "tablet-sideways"])
def test_a_row_of_the_entity_s_panel_over_the_dock_is_not_covered(spark, new_page, size):
    """M3: on a Workspace page (Research) the entity's panel is open with the keyboard's focus on its last row, and the
    dock grows under it: the row lies over the dock, not under it, and the page does not move (pageMoved == 0)."""
    page = new_page(390, 844)
    page.add_init_script(ERRORS)
    page.goto(spark.url)
    pair(page)
    page.locator("#dismiss").click()
    nav.go(page, "research")
    before, after = panel_row_over_the_dock(page, "#researchform", "objective")
    print(f"M3 panel {size}: {before} -> {after}")
    assert after["meets"], ("the row's box meets the dock's once it has grown", after)
    assert after["y"] - before["y"] == 0, ("pageMoved", before, after)
    assert after["brought"] == [], ("the row lies over the dock: nothing is brought into view", after)
    no_errors(page)

def test_unavailable_conversation_does_not_disappear_on_reconnect(spark, new_page):
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    offline(page, spark, True)
    message = "Second question about the Aurora compiler"
    send(page, message)
    expect(line(page)).to_contain_text("Waiting to send", timeout=10000)
    offline(page, spark, False)
    nav.go(page, "research")
    expect(page.locator("#outboxlist")).to_contain_text("No conversation model", timeout=15000)
    page.get_by_role("button", name="Edit waiting question: " + message).click()
    expect(page.locator("#objective")).to_have_value(message)
    assert not tasks(spark)
    page.problems[:] = [p for p in page.problems if "net::ERR_INTERNET_DISCONNECTED" not in p and p != WEBKIT_OFFLINE]
