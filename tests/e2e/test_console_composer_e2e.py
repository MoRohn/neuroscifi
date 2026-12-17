"""The console's ask box as the owner asked for it on 2026-12-04 (package ASK-A; .omc/handoffs/presence/BRIEF_ASK_A.md):
"As you continue the work on PRESENCE for all device UIs, make sure the ask box is much more simplied in all versions,
include a microphone icon for switching to/from voice mode. And make it all less clunky and the 'kind of research'
selector should be removed and the model/system should automate and select automatically."

One field with the microphone and Send (presence/web/ask.mjs, mounted once in #askBar by console/web/ask-console.mjs),
on Presence and on Research; no kind of research (every request sends mode "auto"); one state line, only when a state
is real. In a real Chromium (fake media devices) under the real CSP; axe injection alone uses bypass_csp.

Where each outcome of PRESENCE_ARCHITECTURE §7.2 is driven end to end: submit, queued, working, completed, failed,
cancelled, the privacy refusal with "send anyway", clarify and the kind of research here; too long, offline (the server
stopped), web access off with its link, the empty Enter and the fresh tab's send in test_console_shell_e2e.py."""
from contextlib import closing
import json
import re
import time

import pytest
from playwright.sync_api import TimeoutError as PlaywrightTimeoutError, expect

import nav
from conftest import AXE, SHOTS
from neuroscifi.instance import store
from neuroscifi.webcortex import state
from test_console import TOKEN, console, landed, scan  # noqa: F401  (fixture)
from test_console_research import Research

QUESTION = "How long is the Varnel River?"
SLOW = "Where does the okapi live?"                  # the slow pages: its reading stage lasts about 6 s
POLL_MS = 2000                                       # console.js POLL_MS
BODY_KEYS = {"objective", "mode", "authorization", "previous", "route"}


@pytest.fixture
def research(tmp_path):
    r = Research(tmp_path)
    yield r
    r.close()


def web_on(research):
    with closing(store.connect(research.path)) as db:
        state.set_config(db, {"enabled": True}, time.time())


def bodies(page):
    """The body of every POST /api/web/tasks this page makes, as sent."""
    out = []
    page.on("request", lambda r: out.append(json.loads(r.post_data))
            if r.method == "POST" and r.url.endswith("/api/web/tasks") else None)
    return out


def line(page):
    return page.locator("#askStatus")


def said_log(page):
    """Every text the ask box's announcing line (.ask-say, role status) takes, in order (empty ones aside)."""
    page.evaluate("""() => { window.__said = [];
        const say = document.querySelector('#askForm .ask-say');
        new MutationObserver(() => { const t = say.textContent.trim(); if (t) window.__said.push(t); })
          .observe(say, { childList: true, characterData: true, subtree: true }); }""")


def said(page):
    return page.evaluate("window.__said")


# ---- no kind of research ---------------------------------------------------------------------------------------------

def test_there_is_no_kind_of_research_and_every_request_is_the_automatic_choice(research, new_page):
    """The owner's "the 'kind of research' selector should be removed and the model/system should automate and select
    automatically": no control for it in the ask box on either page, and every request (from Presence, from Research,
    a follow-up, "send anyway" and "Research this on the web now") carries mode "auto" and nothing else of the kind."""
    web_on(research)
    page = new_page(1280, 900)
    sent = bodies(page)
    page.goto(research.url)
    landed(page)
    for view in ("presence", "research"):
        if view == "research":
            nav.go(page, "research")
        expect(page.locator("#askMode")).to_have_count(0)
        expect(page.locator("#askBar select, #askBar [role=combobox], #askBar [role=radio]")).to_have_count(0)
        expect(page.locator("#askBar")).not_to_contain_text("Kind of research")
        expect(page.locator("#askBar")).not_to_contain_text("Choose for me")
    nav.go(page, "presence")
    page.locator("#askObjective").fill("Is numpy 2.5.5 recommended?")
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    page.locator("#askObjective").fill("Is that version secure, stable and recommended?")      # a follow-up
    page.locator("#askObjective").press("Enter")
    expect(line(page)).to_contain_text("was read as numpy 2.5.5")
    nav.go(page, "research")
    page.locator("#askObjective").fill("What did jane.doe@example.org write about okapis?")
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Nothing was sent.")
    page.get_by_label("Send these details to search providers anyway").check()
    page.locator("#confirmOk").click()
    expect(line(page)).to_contain_text("Research queued")
    assert len(sent) == 4, sent
    assert all(b["mode"] == "auto" and set(b) <= BODY_KEYS for b in sent), sent
    assert "previous" in sent[1] and sent[3].get("authorization") == "owner-approved-disclosure", sent
    assert page.problems == [], page.problems


# ---- the outcomes of §7.2 --------------------------------------------------------------------------------------------

def test_submit_says_working_then_queued_then_follows_the_task_to_completed(research, new_page):
    """Submit: "Working…" while the request is in flight (Send held), the server's "Research queued" once it answers,
    then the task's own stage words on the same line while the owner stays on Presence, up to "Completed" with Open."""
    web_on(research)
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)
    held = []
    page.route("**/api/web/tasks", lambda route: held.append(route) if route.request.method == "POST" else route.continue_())
    page.locator("#askObjective").fill(QUESTION)
    page.locator("#askBtn").click()
    expect(line(page)).to_have_text("Working…")
    expect(page.locator("#askBtn")).to_be_disabled()
    deadline = time.monotonic() + 10                                    # the web status is read first, then the POST
    while not held and time.monotonic() < deadline:
        page.wait_for_timeout(50)
    assert len(held) == 1
    expect(line(page)).to_have_text("Working…")                         # still, while the server has not answered
    held[0].continue_()
    expect(line(page)).to_contain_text("Research queued")
    expect(page.locator("#askObjective")).to_have_value("")               # accepted: the field is emptied
    page.unroute("**/api/web/tasks")
    expect(line(page)).to_have_text("Completed", timeout=60_000)
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    # the bubble holds this question's answer (ADR-149): no Open on the line; the icon, then "Full report"
    expect(page.locator("#askForm").get_by_role("button", name="Open", exact=True)).to_have_count(0)
    page.locator("#askForm .ask-toggle:visible").first.click()
    page.locator("#askForm [data-disclosure='full']").click()
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#report .question")).to_have_text(QUESTION)
    assert page.problems == [], page.problems


def test_a_failed_task_says_so_and_offers_resume(research, new_page):
    """Failed: the task the box follows ends failed (the server's row, its status set to failed by the test, as a
    worker error would): the line says what to do and offers "Resume from checkpoint"."""
    web_on(research)
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)

    def failed(route):
        if route.request.method != "GET":
            route.continue_()
            return
        task = route.fetch().json()
        route.fulfill(json={**task, "status": "failed", "error": "worker error: the parser crashed"})
    page.route(re.compile(r".*/api/web/tasks/[^/?]+$"), failed)
    page.locator("#askObjective").fill(QUESTION)
    page.locator("#askBtn").click()
    expect(line(page)).to_have_text("This research stopped because of an error inside the research worker. Resume it "
                                    "to continue from its last checkpoint; sources already read are reused.", timeout=10_000)
    expect(page.locator("#askForm").get_by_role("button", name="Resume from checkpoint")).to_be_visible()
    assert page.problems == [], page.problems


def test_cancel_from_the_ask_box_ends_the_task_cancelled(research, new_page):
    web_on(research)
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)
    page.locator("#askObjective").fill(SLOW)
    page.locator("#askBtn").click()
    cancel = page.locator("#askForm").get_by_role("button", name="Cancel")
    expect(cancel).to_be_visible(timeout=10_000)
    cancel.click()
    # LIVING S1: once the entity no longer shows this task, the thread names it ("… · “question”"); V1 P-d (spec 5,
    # brief 6): once the task the owner cancelled has stopped, the line says what was kept and offers Continue and
    # Discard in place of the bare "Cancelled" and Run again (ask-console.mjs interrupt)
    stopped = re.escape(f"“{SLOW}” stopped before it finished. Kept: ") + ".+" + re.escape(". Nothing restarts by itself.")
    expect(line(page)).to_have_text(re.compile("^(Cancel requested: the run stops before its next network request."
                                               f"( · “.+”)?|{stopped})$"))
    expect(line(page)).to_have_text(re.compile(f"^{stopped}$"), timeout=30_000)
    expect(page.locator("#askForm").get_by_role("button", name="Continue", exact=True)).to_be_visible()
    expect(page.locator("#askForm").get_by_role("button", name="Discard", exact=True)).to_be_visible()
    assert page.problems == [], page.problems


def test_a_refusal_offers_send_anyway_only_while_the_field_holds_the_refused_text(research, new_page):
    """D3: "Send these details to search providers anyway" shows under the field only after a refusal and only while
    the field holds exactly the refused text (an edit closes the refusal, as console.js's clearPrivacy on input: a new
    send is needed to open it again); ticking it asks first (cancel sends nothing), then sends once."""
    web_on(research)
    page = new_page(390, 844)
    sent = bodies(page)
    page.goto(research.url)
    landed(page)
    box = page.get_by_label("Send these details to search providers anyway")
    expect(box).to_have_count(1)
    expect(page.locator("#askDiscloseRow")).to_be_hidden()                  # never before a refusal
    question = "What did jane.doe@example.org publish about okapis?"
    page.locator("#askObjective").fill(question)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Nothing was sent. Your question contains an e-mail address.")
    expect(page.locator("#askObjective")).to_have_attribute("aria-invalid", "true")
    expect(page.locator("#askObjective")).to_be_focused()
    expect(box).to_be_visible()
    page.locator("#askObjective").press("End")
    page.keyboard.type(" Now")                                               # another text: the box goes
    expect(page.locator("#askDiscloseRow")).to_be_hidden()
    expect(page.locator("#askObjective")).not_to_have_attribute("aria-invalid", "true")
    page.locator("#askObjective").fill(question)                            # the same text, sent again: refused again
    page.locator("#askBtn").click()
    expect(box).to_be_visible()
    box.check()
    expect(page.locator("#confirmDialog")).to_be_visible()
    expect(page.locator("#confirmText")).to_contain_text("an e-mail address")
    page.locator("#confirmCancel").click()
    expect(box).not_to_be_checked()
    assert len(sent) == 2 and not any("authorization" in b for b in sent), sent
    box.check()
    page.locator("#confirmOk").click()
    expect(line(page)).to_contain_text("Research queued")
    expect(page.locator("#askDiscloseRow")).to_be_hidden()
    assert len(sent) == 3 and sent[2]["authorization"] == "owner-approved-disclosure", sent
    page.locator("#askForm").screenshot(path=str(SHOTS / "ask-a-after-send-anyway-390.png"))
    assert page.problems == [], page.problems


def test_an_unclear_follow_up_gets_a_question_back(research, new_page):
    web_on(research)
    page = new_page(1280, 900)
    sent = bodies(page)
    page.goto(research.url)
    landed(page)
    page.locator("#askObjective").fill("Is that version secure, stable and recommended?")
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Which version do you mean?")
    expect(page.locator("#askObjective")).to_have_value("Is that version secure, stable and recommended?")
    with closing(store.connect(research.path)) as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0
    assert len(sent) == 1, sent
    assert page.problems == [], page.problems


# ---- the poll --------------------------------------------------------------------------------------------------------

def hide(page, hidden):
    page.evaluate("""h => { Object.defineProperty(document, 'hidden', { configurable: true, get: () => h });
        Object.defineProperty(document, 'visibilityState', { configurable: true, get: () => h ? 'hidden' : 'visible' });
        document.dispatchEvent(new Event('visibilitychange')); }""", hidden)


def asked_task_reads(page):
    reads = []
    page.on("request", lambda r: reads.append(time.monotonic()) if r.method == "GET" and re.search(
        r"/api/web/tasks/[^/?]+$", r.url) else None)
    return reads


def test_poll_stops_when_hidden(research, new_page):
    """While the page is hidden the task the ask box follows is not read (ADR-098)."""
    web_on(research)
    page = new_page(1280, 900)
    reads = asked_task_reads(page)
    page.goto(research.url)
    landed(page)
    page.locator("#askObjective").fill(SLOW)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    deadline = time.monotonic() + 3 * POLL_MS / 1000
    while not reads and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    assert reads, "the box follows its task while the page is shown"
    hide(page, True)
    page.wait_for_timeout(300)                                              # a read already in flight may end
    since = len(reads)
    page.wait_for_timeout(3 * POLL_MS)
    assert len(reads) == since, f"{len(reads) - since} reads while hidden"
    assert page.problems == [], page.problems


def test_poll_resumes_when_shown(research, new_page):
    web_on(research)
    page = new_page(1280, 900)
    reads = asked_task_reads(page)
    page.goto(research.url)
    landed(page)
    page.locator("#askObjective").fill(SLOW)
    hide(page, False)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    hide(page, True)
    page.wait_for_timeout(300)
    since = len(reads)
    page.wait_for_timeout(2 * POLL_MS)
    assert len(reads) == since
    hide(page, False)
    deadline = time.monotonic() + 1.5 * POLL_MS / 1000
    while len(reads) == since and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    assert len(reads) > since, "the poll did not resume when the page was shown"
    expect(line(page)).to_have_text("Completed", timeout=60_000)            # and it follows to the end
    assert page.problems == [], page.problems


# ---- the microphone (D4) ---------------------------------------------------------------------------------------------

# Counted on MediaDevices.prototype, not on the navigator.mediaDevices object: WebKit collects that object's script
# wrapper when no script holds it, and a property set on it goes with it (package CW, measured in Playwright's WebKit:
# the counter was gone after the visit to Voice, and the allowed tap captured through the native getUserMedia, its
# track live, with the counter at 0)
COUNT_CAPTURES = """() => { window.__captures = 0;
    const md = MediaDevices.prototype, real = md.getUserMedia;
    md.getUserMedia = function (c) { window.__captures += 1; return real.call(this, c); }; }"""
# a voice session the page may capture in, with the reply spoken (O31): the server's session and lease answered here
# Written once the panel's first reading of the voice services has landed (voice-ui.mjs refreshStatus, on mount):
# a reading that lands later sets voiceIn and voiceOut back to what the services say, and the tap then opens the
# voice page instead of capturing (red ci 49319423785, B6: on the slower runner the reading came after this)
ALLOWED = """async () => { const c = window.__nsfVoice.client, health = document.querySelector('.nsfv-health');
    while (health && health.textContent.startsWith('Checking')) await new Promise((ok) => setTimeout(ok, 20));
    c.t.post = async (op) => (op === 'capture' ? { granted: true } : {});
    Object.assign(c, { session: 'ask-a', mode: 'voice_text', consented: true, consentedHere: true, voiceIn: true,
                       voiceOut: true, outputMuted: false, blocked: false });
    c.changed(); }"""
# the live audio tracks of the stream the voice client captured: a capture asked for is not yet one that delivers
# (review L4 of package CW). The stream is kept while the microphone is on, because the stop sets `client.stream` to
# null: counted there, the "off" check would pass with the tracks never stopped (REVIEW_CW2 M2)
LIVE_AUDIO = """() => { const s = window.__micStream ??= window.__nsfVoice.client.stream;
    return s.getAudioTracks().filter((t) => t.readyState === 'live').length; }"""


def test_the_microphone_switches_to_and_from_voice_mode(console, new_page):  # noqa: F811
    """The owner's "a microphone icon for switching to/from voice mode": always in the ask box; nothing is captured on
    load; the first tap opens Voice (no consent given here); "Type instead" there stops nothing that is not on and
    returns to the page the owner came from with the focus in the field; where a capture is allowed a tap starts it in
    place (Chromium's fake microphone), the icon's shape says it is on, a change of page does not stop it, a tap stops
    it, and the end of the session (lock) switches it off and holds the control."""
    page = new_page(1280, 900)
    page.add_init_script(f"({COUNT_CAPTURES})()")
    page.goto(console.url)
    landed(page)
    talk = page.locator("#askForm button.nsfv-talk")
    expect(talk).to_be_visible()
    expect(talk).to_have_accessible_name("Talk")
    page.wait_for_timeout(500)
    assert page.evaluate("window.__captures") == 0, "nothing is captured on load"
    off = talk.locator("path").get_attribute("d")
    talk.click()                                                            # first use: Voice opens
    expect(page.locator("html[data-view='voice']")).to_have_count(1)
    expect(page.locator("#voice .nsfv")).to_be_visible()
    assert page.evaluate("window.__captures") == 0
    back = page.get_by_role("button", name="Type instead")
    expect(back).to_be_visible()
    back.click()
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#askObjective")).to_be_focused()
    page.evaluate(ALLOWED)
    talk.click()                                                            # allowed: in place
    expect(talk).to_have_accessible_name("Microphone on")
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    assert page.evaluate("window.__captures") == 1
    assert page.evaluate(LIVE_AUDIO) == 1, "the capture asked for is a live audio track"     # review L4 (CW2)
    assert talk.locator("path").get_attribute("d") != off                    # told apart by shape, not colour alone
    expect(page.locator("#attention")).to_contain_text("Microphone on")
    nav.go(page, "research")                                                # a change of page stops nothing
    expect(talk).to_have_accessible_name("Microphone on")
    assert page.evaluate("window.__nsfVoice.client.micOn") is True
    talk.click()                                                            # live: a tap stops it
    expect(talk).to_have_accessible_name("Talk")
    assert page.evaluate("window.__nsfVoice.client.micOn") is False
    assert page.evaluate(LIVE_AUDIO) == 0, "off: no audio track is left live"
    assert talk.locator("path").get_attribute("d") == off
    talk.click()                                                            # on again, then the session ends
    expect(talk).to_have_accessible_name("Microphone on")
    nav.go(page, "overview")
    page.route("**/api/inventory*", lambda route: route.fulfill(status=403, content_type="application/json",
                                                                 body='{"error": "bad token"}'))
    page.locator("#refreshOverview").click()
    expect(page.locator("#locked")).to_be_visible()
    page.wait_for_function("() => window.__nsfVoice.client.micOn === false")
    expect(talk).to_have_attribute("aria-disabled", "true")
    page.problems.clear()                                                   # the refused request is the point
    page.unroute("**/api/inventory*")
    page.evaluate("t => { location.hash = '#token=' + t; }", TOKEN)
    landed(page)
    expect(talk).not_to_have_attribute("aria-disabled", "true")
    assert page.problems == [], page.problems


def test_type_instead_returns_to_research_when_voice_was_opened_from_there(console, new_page):  # noqa: F811
    page = new_page(390, 844)
    page.goto(console.url)
    landed(page)
    nav.go(page, "research")
    page.locator("#askObjective").fill("a draft")
    page.locator("#askForm button.nsfv-talk").click()
    expect(page.locator("html[data-view='voice']")).to_have_count(1)
    page.get_by_role("button", name="Type instead").click()
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#askObjective")).to_be_focused()
    expect(page.locator("#askObjective")).to_have_value("a draft")          # the draft is carried in memory
    assert page.problems == [], page.problems


# ---- sizes: RESPONSIVE_SPEC §3.5, in light and dark ------------------------------------------------------------------

def spec_class(w, h):
    if w > h and h < 500 and w < 1000:
        return "phone"
    return "phone" if w < 600 else "tablet" if w < 1200 else "desktop"


# 360×640, 390×844, 820×1180, 1180×820, 1440×900, 720×450 (1440×900 at 200 % zoom) and 844×390 (a phone sideways)
SIZES = [(360, 640), (390, 844), (820, 1180), (1180, 820), (1440, 900), (720, 450), (844, 390)]
MEASURE = """() => { const f = document.getElementById('askForm'), bar = f.querySelector('.ask-bar'),
    field = document.getElementById('askObjective'), head = document.querySelector('header.shell-header');
    const r = (e) => { const b = e.getBoundingClientRect(); return [b.top, b.height, b.width]; };
    return { form: r(f), bar: r(bar), field: r(field), header: head.getBoundingClientRect().bottom,
             lh: parseFloat(getComputedStyle(field).lineHeight), pad: parseFloat(getComputedStyle(field).paddingTop),
             scrolls: field.scrollHeight > field.clientHeight + 1, border: getComputedStyle(bar).borderTopStyle,
             borderWidth: parseFloat(getComputedStyle(bar).borderTopWidth) }; }"""


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("size", SIZES, ids=[f"{w}x{h}" for w, h in SIZES])
def test_the_ask_box_is_the_spec_s_size_at_rest_with_a_line_and_with_six_lines(console, new_page, size, scheme):  # noqa: F811
    w, h = size
    page = new_page(w, h, color_scheme=scheme, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    want = 52 if spec_class(w, h) == "phone" else 56
    rest = page.evaluate(MEASURE)
    assert abs(rest["bar"][1] - want) <= 0.5, (rest, want)
    expect(page.locator("#askForm .ask-foot")).to_be_hidden()               # nothing else: the dock is the pill's gap
    assert rest["border"] == "solid" and rest["borderWidth"] >= 1, rest
    # a state line (web access is off here: nothing is sent), above the pill, the pill where it was (a question short
    # enough for one line of the field at 320 px)
    page.locator("#askObjective").fill("Varnel River?")
    page.locator("#askObjective").press("Enter")
    expect(line(page)).to_contain_text("Web access is off")
    with_line = page.evaluate(MEASURE)
    assert abs(with_line["bar"][1] - want) <= 0.5 and abs(with_line["bar"][0] - rest["bar"][0]) <= 0.5, with_line
    assert with_line["form"][1] > rest["form"][1] and with_line["form"][0] >= with_line["header"], with_line
    # six lines and more: the field grows to six lines or 40svh, whichever is less, then scrolls
    page.locator("#askObjective").fill("\n".join(f"line {n}" for n in range(1, 9)))
    six = page.evaluate(MEASURE)
    cap = min(6 * six["lh"] + 2 * six["pad"], 0.4 * h)
    assert six["field"][1] <= cap + 1 and six["scrolls"], (six, cap)
    assert six["form"][0] >= six["header"], six                             # it never covers the header
    print(f"ASK-SIZE {w}x{h} {scheme}: rest pill {rest['bar'][1]:.1f} top {rest['bar'][0]:.1f} width "
          f"{rest['bar'][2]:.1f}, dock {rest['form'][1]:.1f}; with a line pill top {with_line['bar'][0]:.1f}, dock "
          f"{with_line['form'][1]:.1f}; six lines field {six['field'][1]:.1f} dock {six['form'][1]:.1f} (cap {cap:.1f})")
    page.screenshot(path=str(SHOTS / f"ask-a-{w}x{h}-{scheme}.png"))
    assert page.problems == [], page.problems


COVERED = """() => { const f = document.getElementById('askForm').getBoundingClientRect(), e = document.activeElement;
    if (!e || document.getElementById('askBar').contains(e) || e === document.body) return null;
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return null;
    return r.top >= f.top - 0.5 && r.bottom <= f.bottom + 0.5 ? (e.id || e.textContent.trim().slice(0, 40)) : null; }"""
# The contract after a Tab: the focus is clear of the box when the first rendering update after the Tab has run, so no
# painted frame ever shows it covered. Read in a task queued from the first animation frame after the Tab's keydown
# (that task runs after the update's layout, scroll and paint); the deadline: that frame within 2 s. Chromium scrolls a
# control reached by Tab into view inside the Tab; WebKit inside the next rendering update, after its animation-frame
# callbacks and before its paint, and Playwright's WebKit runs those updates up to 490 ms apart (package CW2, measured on
# Research, 60 Tabs a size: covered at the first animation frame 6 at 390x844, 2 at 1440x900, 2 at 844x390, every one
# clear in the task queued from it, 2-3 ms later; Chromium none; the first frame came at most 493 ms after the Tab).
CLEAR_AFTER_FRAME_1 = f"""() => {{ window.__tabSeen = null;
    addEventListener('keydown', (e) => {{ if (e.key !== 'Tab') return; window.__tabSeen = null;
      requestAnimationFrame(() => setTimeout(() => {{ window.__tabSeen = ({COVERED})() ?? 'clear'; }}, 0)); }}, true); }}"""


@pytest.mark.parametrize("size", [(390, 844), (1440, 900), (844, 390)], ids=["phone", "desktop", "sideways"])
def test_nothing_focused_is_hidden_under_the_ask_box(research, new_page, size):
    """WCAG 2.4.11: on Research, the longest page under the ask box, every control reached with Tab shows above it."""
    page = new_page(*size)
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    page.locator("#webEnable").click()
    expect(page.locator("#webOff")).to_be_hidden()                          # web access is on before the question goes out
    page.locator("#askObjective").fill(QUESTION)                            # the box with Send and a line
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    page.locator("#h-research").focus()
    page.evaluate(CLEAR_AFTER_FRAME_1)
    hidden = []
    for _ in range(60):
        page.keyboard.press("Tab")
        # each Tab: what the first rendering update after it left on the screen (CLEAR_AFTER_FRAME_1), with a deadline
        try:
            settled = page.wait_for_function("() => window.__tabSeen", timeout=2000).json_value()
        except PlaywrightTimeoutError:
            settled = "no first frame within 2 s"
        if settled != "clear":
            hidden.append(settled)
    assert hidden == [], hidden
    assert page.problems == [], page.problems


# a control of the page that lies partly under the header or the dock while it has the focus
UNDER = """() => { const e = document.activeElement, form = document.getElementById('askForm');
    if (!e || e === document.body || form.contains(e) || e.matches('a.skip')) return null;
    const r = e.getBoundingClientRect();
    if (r.width < 1 || r.height < 1 || r.height > innerHeight / 2) return null;
    const over = [document.querySelector('body > header'), form].filter((c) => c && !c.contains(e)).map((c) => c.getBoundingClientRect())
      .filter((c) => c.width > 1 && c.height > 1 && r.left < c.right && r.right > c.left && r.top < c.bottom - 0.5 && r.bottom > c.top + 0.5);
    return over.length ? (e.id || e.textContent.trim().slice(0, 40)) : null; }"""
# focus the first control of the page that can be scrolled to 4 px above the dock, scrolled there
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
# The contract before a measure of what follows the dock's height (--ask-h, which the ask box writes from its
# ResizeObserver, and the console's dock follower): two animation frames, so the rendering update that saw the change
# has run its observers; the deadline: both frames within 2 s. A wait in ms is not that: Playwright's WebKit ran no
# rendering update for 360-400 ms after a state line showed (package CW, measured at 390x844 and 1440x900: --ask-h still
# the old height 200 ms after the scroll, the footer measured under a dock no frame had shown yet).
FRAMED = """() => new Promise((done, fail) => { setTimeout(() => fail(new Error('no two animation frames within 2 s')), 2000);
    requestAnimationFrame(() => requestAnimationFrame(() => done())); })"""


@pytest.mark.parametrize("size", [(390, 844), (844, 390)], ids=["phone", "sideways"])
def test_a_low_control_stays_clear_when_the_dock_grows(research, new_page, size):
    """ASK-B fix round 1, C3 (both apps; the rule is the shared ask box's, ask.mjs keepFocusClear, and console.js is
    unchanged): a control focused 4 px above the dock stays clear of it when the dock grows by six lines (the text
    arrives while the focus is elsewhere): one frame later the page has brought it into view."""
    web_on(research)
    page = new_page(*size)
    page.add_init_script(ERRORS)
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    page.locator("#askObjective").fill(QUESTION)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    page.locator("#askObjective").fill("")
    page.evaluate(SETTLE)
    low = page.evaluate(LOW, "#askForm")
    assert low, "a control just above the dock"
    assert page.evaluate(UNDER) is None
    page.evaluate(GROW, "askObjective")
    page.evaluate(SETTLE)
    assert page.evaluate("document.activeElement.id || document.activeElement.textContent.trim().slice(0, 40)") == low
    assert page.evaluate(UNDER) is None, low
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems


def test_the_ask_box_keeps_a_visible_border_in_forced_colours(console, new_page):  # noqa: F811
    page = new_page(390, 844, forced_colors="active")
    page.goto(console.url)
    landed(page)
    bar = page.locator("#askForm .ask-bar").evaluate("""b => { const s = getComputedStyle(b);
        return [s.borderTopStyle, parseFloat(s.borderTopWidth), s.borderTopColor, s.backgroundColor]; }""")
    assert bar[0] == "solid" and bar[1] >= 1 and bar[2] != bar[3], bar
    page.locator("#askObjective").focus()
    ring = page.locator("#askForm .ask-bar").evaluate("b => [getComputedStyle(b).outlineStyle, getComputedStyle(b).outlineWidth]")
    assert ring[0] != "none", ring
    assert page.problems == [], page.problems


# ---- axe and announcements -------------------------------------------------------------------------------------------

def test_axe_at_rest_typing_with_a_line_and_after_a_refusal(research, new_page):
    page = new_page(390, 844, bypass_csp=True)   # only so axe can be injected; the CSP is enforced in the other tests
    page.goto(research.url)
    landed(page)
    page.add_script_tag(path=str(AXE))
    found = {}
    scan(page, found, "at rest")
    page.locator("#askObjective").fill(QUESTION)
    scan(page, found, "typing")
    page.locator("#askBtn").click()                                         # web access is off: a line
    expect(line(page)).to_contain_text("Web access is off")
    scan(page, found, "with a line")
    web_on(research)
    page.locator("#askObjective").fill("What did jane.doe@example.org publish about okapis?")
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Nothing was sent.")
    expect(page.locator("#askDiscloseRow")).to_be_visible()
    scan(page, found, "after a refusal")
    assert found == {}, found


def test_each_change_is_announced_once(research, new_page):
    """One announcement per change of state: the queued line once, nothing while typing, each stage once."""
    web_on(research)
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)
    said_log(page)
    page.locator("#askObjective").fill(QUESTION)
    page.locator("#askBtn").click()
    expect(line(page)).to_have_text("Completed", timeout=60_000)
    page.wait_for_timeout(1600)                                              # the last announcement's gap
    page.locator("#askObjective").type("and the")                           # typing says nothing
    page.wait_for_timeout(1600)
    log = said(page)
    # DAY1-A04: the last thing said is the answer itself, never a "Completed" after it that would cut it short
    assert log and any("Research queued" in s for s in log) and log[-1] and log[-1] != "Completed", log
    assert all(a != b for a, b in zip(log, log[1:])), log                    # never the same words twice in a row
    assert len([s for s in log if "Research queued" in s]) == 1, log
    assert len(log) == len(set(log)), log
    assert page.problems == [], page.problems


# ---- fix round 1 (.omc/handoffs/presence/FIXROUND_ASK_A.md): what a person sees ---------------------------------------
RECT = """(sel) => { const e = document.querySelector(sel); if (!e) return null; const b = e.getBoundingClientRect();
    return [b.left, b.top, b.width, b.height]; }"""
# whether each point is painted by the ask box (or the dock it stands on): nothing of the page shows through or beside it
PAINTED_BY = """([sel, points]) => { const box = document.querySelector(sel);
    return points.map(([x, y]) => { const e = document.elementFromPoint(x, y);
      return e && box.contains(e) ? null : [x, y, e ? (e.id || e.className || e.tagName) : null]; }).filter(Boolean); }"""
ALPHA = """(sel) => { const c = getComputedStyle(document.querySelector(sel)).backgroundColor;
    const m = /rgba?\\(([^)]*)\\)/.exec(c); const p = m ? m[1].split(',').map(Number) : [];
    return p.length === 4 ? p[3] : (p.length === 3 ? 1 : 0); }"""


def rect(page, sel):
    return page.evaluate(RECT, sel)


def same(a, b, tol=0.5):
    return a is not None and b is not None and all(abs(x - y) <= tol for x, y in zip(a, b))


def overlaps(a, b):
    return a[0] < b[0] + b[2] and b[0] < a[0] + a[2] and a[1] < b[1] + b[3] and b[1] < a[1] + a[3]


ROW = ("#askObjective", "#askForm button.nsfv-talk", "#askBtn")


@pytest.mark.parametrize("size", [(390, 844), (1440, 900)], ids=["phone", "desktop"])
def test_r1_nothing_in_the_row_moves_when_text_comes_and_goes(console, new_page, size):  # noqa: F811
    """R1. Measured before the fix at 390x844: when Send appeared the microphone slid 44 px (x 322 -> 278) and the field
    narrowed, so a finger aimed at the microphone landed on Send. The row always holds the field, the microphone and
    Send, in that order, at fixed places and widths; while the field is empty Send is its arrow alone (S1) and
    aria-disabled (not disabled: a tap says the empty sentence, as Enter does)."""
    page = new_page(*size, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    send = page.locator("#askBtn")
    rest = [rect(page, s) for s in ROW]
    assert all(rest) and rest[0][0] < rest[1][0] < rest[2][0], rest           # the field, the microphone, Send
    expect(send).to_be_visible()
    expect(send).to_have_attribute("aria-disabled", "true")
    expect(send).to_have_js_property("disabled", False)
    # S1 (fix round 2): the arrow alone, in the muted ink, no disc; the disc, in the ink, comes with text
    paint = "b => { const s = getComputedStyle(b); return [s.backgroundColor, s.color, s.opacity]; }"
    ink = page.evaluate("""() => { const p = document.createElement('p'); document.body.append(p);
        const out = ['--ink', '--ink-muted'].map((v) => { p.style.setProperty('color', `var(${v})`); return getComputedStyle(p).color; });
        p.remove(); return out; }""")
    assert send.evaluate(paint) == ["rgba(0, 0, 0, 0)", ink[1], "1"], (send.evaluate(paint), ink)
    page.locator("#askObjective").fill("Varnel River?")
    typed = [rect(page, s) for s in ROW]
    expect(send).not_to_have_attribute("aria-disabled", "true")
    assert send.evaluate(paint)[0] == ink[0], (send.evaluate(paint), ink)
    page.locator("#askObjective").fill("")
    cleared = [rect(page, s) for s in ROW]
    assert all(same(a, b) and same(a, c) for a, b, c in zip(rest, typed, cleared)), (rest, typed, cleared)
    send.click(force=True)                                                   # a tap on the dimmed Send
    expect(line(page)).to_have_text("Write a question or objective first.")
    assert all(same(a, rect(page, s)) for a, s in zip(rest, ROW)), "the line opened and the row moved"
    print(f"R1 {size[0]}x{size[1]}: field {rest[0]}, microphone {rest[1]}, Send {rest[2]} at rest, typed and cleared")
    assert page.problems == [], page.problems


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("view, size", [("presence", (390, 844)), ("presence", (844, 390)), ("presence", (1440, 900)),
                                        ("research", (390, 844)), ("research", (1440, 900))],
                         ids=["presence-390x844", "presence-844x390", "presence-1440x900", "research-390x844",
                              "research-1440x900"])
def test_r2_the_pill_stays_where_it_is_and_a_state_opens_above_it(console, new_page, view, size, scheme):  # noqa: F811
    """R2. Measured before the fix: with a state line the pill jumped up 125 px at 390x844 (y 724.5 -> 599.4) and
    116 px at 1440x900, because the state grew downward under it. The pill stays at its rest place; the state opens
    ABOVE it, the pill's width, joined to it as one opaque surface (no page text through it or beside it)."""
    page = new_page(*size, color_scheme=scheme, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    if view == "research":
        nav.go(page, "research")
    bar = rect(page, "#askForm .ask-bar")
    page.locator("#askObjective").fill("Varnel River?")
    page.locator("#askObjective").press("Enter")                            # web access is off here: a state line
    expect(line(page)).to_contain_text("Web access is off")
    page.wait_for_timeout(100)
    now = rect(page, "#askForm .ask-bar")
    foot = rect(page, "#askForm .ask-foot")
    assert same(bar, now), (bar, now)
    assert foot[1] < now[1] and now[1] <= foot[1] + foot[3] <= now[1] + now[3], (foot, now)   # above it, joined
    assert abs(foot[0] - now[0]) <= 0.5 and abs(foot[2] - now[2]) <= 0.5, (foot, now)          # the pill's width
    assert page.evaluate(ALPHA, "#askForm .ask-foot") == 1
    xs = [foot[0] + 3, foot[0] + foot[2] / 2, foot[0] + foot[2] - 3]
    ys = [foot[1] + 3, foot[1] + foot[3] / 2, now[1] - 1, now[1] + 1]
    assert page.evaluate(PAINTED_BY, ["#askForm", [[x, y] for x in xs for y in ys]]) == []
    print(f"R2 {view} {size[0]}x{size[1]} {scheme}: pill top {bar[1]:.1f} at rest, {now[1]:.1f} with a state line; "
          f"the state {foot[1]:.1f}-{foot[1] + foot[3]:.1f}")
    assert page.problems == [], page.problems


HERO = ("#stageHero", "#stageHero .pc-svg", "#stageHero .pc-word")
# the word's text is the entity's own state (it may change, say from "Idle" to "Waiting"): its line and centre are compared
WORD = """() => { const b = document.querySelector('#stageHero .pc-word').getBoundingClientRect();
    return [b.left + b.width / 2, b.top, 0, b.height]; }"""
HERO_SIZES = [(360, 640), (390, 844), (844, 390), (820, 1180), (1440, 900)]


@pytest.mark.parametrize("size", HERO_SIZES, ids=[f"{w}x{h}" for w, h in HERO_SIZES])
def test_r3_the_entity_never_moves_because_of_the_ask_box(research, new_page, size):
    """R3. Measured before the fix on Presence at 390x844: the figure's centre at 42.2 % of the height at rest and
    35.2 % with a state line (the hero moved up 62 px); at 820x1180 it moved down 30 px, at 1440x900 up 28 px; at
    844x390 six lines covered the entity's word. The hero's box, the figure and its word are identical to the pixel at
    rest, with one line, with six lines, with a state line and after a refusal; the pill (and the field's growth) never
    rises above the bottom of the entity's word (a state may lie over the entity: fix round 2, M3)."""
    page = new_page(*size, reduced_motion="reduce")
    page.goto(research.url)
    landed(page)
    page.wait_for_timeout(300)
    field = page.locator("#askObjective")
    states = {"rest": None}

    def measure(name):
        states[name] = [rect(page, s) for s in HERO[:2]] + [page.evaluate(WORD)]
        # the pill and the field's growth stay under the entity's word; a state may lie over the entity (fix round 2,
        # M3, which replaces R3's cap of the state), and only while none does is the word itself in view
        top = rect(page, "#askForm .ask-bar")[1]
        word = rect(page, HERO[2])
        assert top >= word[1] + word[3] - 0.5, (name, top, word)
        foot = rect(page, "#askForm .ask-foot")
        if not foot[3] or foot[1] >= word[1] + word[3]:
            assert page.evaluate(PAINTED_BY, ["#stageHero", [[word[0] + word[2] / 2, word[1] + word[3] / 2]]]) == [], name
    measure("rest")
    field.fill("One line")
    measure("one line")
    field.fill("\n".join(f"line {n}" for n in range(1, 9)))
    measure("six lines")
    field.fill("Varnel River?")
    field.press("Enter")
    expect(line(page)).to_contain_text("Web access is off")
    measure("a state line")
    web_on(research)
    field.fill("What did jane.doe@example.org publish about okapis?")
    field.press("Enter")
    expect(page.locator("#askDiscloseRow")).to_be_visible()
    measure("after a refusal")
    rest = states["rest"]
    moved = {k: v for k, v in states.items() if not all(same(a, b) for a, b in zip(rest, v))}
    for name, boxes in states.items():
        print(f"R3 {size[0]}x{size[1]} {name}: hero {[round(x, 1) for x in boxes[0]]}")
    assert moved == {}, (rest, moved)
    assert page.problems == [], page.problems


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("size", [(390, 844), (844, 390), (1440, 900)], ids=["phone", "sideways", "desktop"])
def test_r4_on_research_the_box_stands_on_a_dock_and_nothing_is_hidden_behind_it(console, new_page, size, scheme):  # noqa: F811
    """R4. Measured before the fix: on Research page text showed around and under the floating pill and its state;
    the footer "Owner console · loopback only" was entirely behind the pill at the end of the page (390x844, 844x390);
    at 844x390 with a state the box overlapped the entity's button by 2 px. The box stands on an opaque band across
    the page at the bottom of the screen (the page's background, a 1 px edge on top); the page's end scrolls clear of
    it at rest and with a state, the footer's box ending at least 4 px above the dock (fix round 3, N3: 0.1-0.4 px of
    overlap passed inside a tolerance before it); it never overlaps the entity beside the page. Fix round 3, N5: from
    the dock's top edge to the bottom of the screen, under the pill and at both sides of it, every point is the dock's
    (before it the cards' shadows showed just beside the dock, at x 15 and 374 at 390x844)."""
    page = new_page(*size, color_scheme=scheme, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    nav.go(page, "research")
    page.wait_for_timeout(300)

    def check(name):
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
        page.wait_for_timeout(200)
        page.evaluate(FRAMED)
        dock, pill = rect(page, "#askForm"), rect(page, "#askForm .ask-bar")
        main = rect(page, "#main")
        text = page.evaluate("""() => { const r = document.createRange(); r.selectNodeContents(document.querySelector('footer.foot'));
            const b = r.getBoundingClientRect(); return [b.left, b.top, b.width, b.height]; }""")
        last = page.evaluate("""() => { const c = [...document.querySelectorAll('#main > section.view:not([hidden]) .card')].filter((e) => e.getClientRects().length).at(-1);
            return c.getBoundingClientRect().bottom; }""")
        foot = rect(page, "footer.foot")
        assert foot[1] + foot[3] <= dock[1] - 4 and text[1] + text[3] <= page.evaluate("innerHeight"), (
            name, "the footer is not 4 px above the box", foot, text, dock)
        assert last <= dock[1] - 4, (name, "the last card is behind the box", last, dock)
        assert dock[0] <= main[0] + 0.5 and dock[0] + dock[2] >= main[0] + main[2] - 0.5, (name, dock, main)
        style = page.evaluate("""() => { const s = getComputedStyle(document.getElementById('askForm'));
            return [s.backgroundColor, getComputedStyle(document.body).backgroundColor, s.borderTopStyle, parseFloat(s.borderTopWidth)]; }""")
        assert style[0] == style[1] and style[2] == "solid" and style[3] >= 1, (name, style)
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(200)
        dock, pill = rect(page, "#askForm"), rect(page, "#askForm .ask-bar")
        mid = pill[1] + pill[3] / 2
        bottom = page.evaluate("innerHeight") - 1
        points = [[dock[0] + 2, mid], [dock[0] + dock[2] - 2, mid], [pill[0] + pill[2] / 2, dock[1] + 2],
                  [pill[0] + 2, pill[1] + pill[3] + 2]]
        # N5: under the pill, down to the screen's last row, and at both sides of it, across the content column
        under = [pill[1] + pill[3] + 1, (pill[1] + pill[3] + bottom) / 2, bottom]
        points += [[x, y] for y in under for x in (pill[0] + 1, pill[0] + pill[2] / 2, pill[0] + pill[2] - 1)]
        points += [[x, y] for y in (dock[1] + 2, mid, *under) for x in (pill[0] - 2, pill[0] + pill[2] + 1)]
        assert page.evaluate(PAINTED_BY, ["#askForm", points]) == [], (name, page.evaluate(PAINTED_BY, ["#askForm", points]))
        entity = rect(page, "#stageAdjacent .pc-toggle")
        parts = [rect(page, s) for s in ("#askForm .ask-bar", "#askForm .ask-foot")]
        assert not any(p and p[2] and overlaps(p, entity) for p in parts), (name, parts, entity)
        print(f"R4 {size[0]}x{size[1]} {name}: dock {[round(x, 1) for x in dock]}, entity {[round(x, 1) for x in entity]}")
    check("at rest")
    page.locator("#askObjective").fill("Varnel River?")
    page.locator("#askObjective").press("Enter")
    expect(line(page)).to_contain_text("Web access is off")
    check("with a state line")
    assert page.problems == [], page.problems


@pytest.mark.parametrize("size", [(390, 844), (844, 390), (1440, 900)], ids=["phone", "sideways", "desktop"])
def test_r5_type_instead_is_in_the_first_screen_with_its_words(console, new_page, size):  # noqa: F811
    """R5. Measured before the fix: on the Voice page the keyboard icon was at y = 1906 of a 2135 px page at 390x844
    (1291 px of scrolling) and at y = 1555 at 1440x900, an icon without words. It stands on the same dock as the ask
    box, its end edge where the row's icons end, visible without scrolling, with the visible words "Type instead"; the
    page's own content scrolls clear of it."""
    page = new_page(*size, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    pills = {"presence": rect(page, "#askForm .ask-bar")}
    nav.go(page, "research")
    pills["workspace"] = rect(page, "#askForm .ask-bar")
    page.locator("#askForm button.nsfv-talk").click()                      # no consent here: the Voice page opens
    expect(page.locator("html[data-view='voice']")).to_have_count(1)
    back = page.get_by_role("button", name="Type instead")
    expect(back).to_be_visible()
    page.wait_for_timeout(300)
    assert page.evaluate("window.scrollY") == 0
    b = rect(page, "#typeInstead")
    head = page.evaluate("document.querySelector('header.shell-header').getBoundingClientRect().bottom")
    height = page.evaluate("innerHeight")
    assert b[1] >= head and b[1] + b[3] <= height, (b, head, height)      # in the first screen
    words = back.evaluate("""b => { const r = document.createRange(); r.selectNodeContents(b);
        const t = [...b.querySelectorAll('span')].find((s) => s.textContent.trim() === 'Type instead');
        return t ? [t.getBoundingClientRect().width, t.getBoundingClientRect().height, getComputedStyle(t).clipPath] : null; }""")
    assert words and words[0] > 40 and words[1] > 10 and words[2] == "none", words       # the words are visible
    # its end edge where the pill's icons end, on a page laid out as Voice is (one centred column, or the work's)
    pill = pills["workspace" if page.evaluate("document.documentElement.dataset.mode") == "workspace" else "presence"]
    assert abs((b[0] + b[2]) - (pill[0] + pill[2] - 8)) <= 0.5, (b, pill)
    # S2 (fix round 2; before it 84 px of 390 at 844x390): the dock no taller than the button, 8 px above (its 1 px
    # edge included) and below, and the safe-area inset (none here)
    dock = rect(page, "#voiceDock")
    assert dock[3] <= 44 + 16 + 0.5 and abs(dock[1] + dock[3] - height) <= 0.5, ("the Voice dock", dock)
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(200)
    dock = rect(page, "#voiceDock")
    last = page.evaluate("document.getElementById('voiceMount').getBoundingClientRect().bottom")
    assert last <= dock[1] + 0.5, (last, dock)
    print(f"R5 {size[0]}x{size[1]}: Type instead {[round(x, 1) for x in b]}, the pill {[round(x, 1) for x in pill]}")
    back.click()
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#askObjective")).to_be_focused()
    assert page.problems == [], page.problems


# ---- fix round 1: B1, B2, B6 -----------------------------------------------------------------------------------------
FOLLOW_UP = "Is that version secure, stable and recommended?"


def still_running(route):
    """The task the box follows, always still at work (a GET of one task); everything else as it is."""
    if route.request.method != "GET":
        route.continue_()
        return
    task = route.fetch().json()
    route.fulfill(json={**task, "status": "reading"})


def test_b1_a_refresh_never_overwrites_the_line_about_a_newer_question(research, new_page):
    """B1. Reproduced before the fix: ask A, then a follow-up that gets "Which version do you mean?": within 2 s the
    line became A's "Reading". From the moment a new question is sent the line is about that question: the clarifying
    question stays through three refreshes while A runs, and so does "Working…" while a newer question is in flight."""
    web_on(research)
    page = new_page(1280, 900)
    page.goto(research.url)
    landed(page)
    page.route(re.compile(r".*/api/web/tasks/[^/?]+$"), still_running)
    page.locator("#askObjective").fill(SLOW)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    page.wait_for_timeout(POLL_MS + 500)
    expect(line(page)).not_to_contain_text("Research queued")              # A is followed: its own stage
    page.locator("#askObjective").fill(FOLLOW_UP)
    page.locator("#askObjective").press("Enter")
    expect(line(page)).to_contain_text("Which version do you mean?")
    page.wait_for_timeout(3 * POLL_MS + 500)
    expect(line(page)).to_contain_text("Which version do you mean?")
    held = []
    page.route("**/api/web/tasks", lambda route: held.append(route) if route.request.method == "POST" else route.continue_())
    page.locator("#askObjective").fill(QUESTION)
    page.locator("#askObjective").press("Enter")
    expect(line(page)).to_have_text("Working…")
    page.wait_for_timeout(3 * POLL_MS + 500)
    expect(line(page)).to_have_text("Working…")
    assert len(held) == 1
    held[0].continue_()
    expect(line(page)).to_contain_text("Research queued")
    assert page.problems == [], page.problems


def task_reads(page):
    reads = []
    page.on("request", lambda r: reads.append(r.url) if r.method == "GET" and re.search(r"/api/web/tasks/[^/?]+$", r.url)
            else None)
    return reads


def test_b2_after_an_aborted_request_the_page_finds_the_server_back_by_itself(research, new_page):
    """B2 (and the offline and back tests PRESENCE_ARCHITECTURE §7.3 names). Before the fix one aborted request left
    "Server stopped" and disabled controls until the person moved: the poll stopped while offline and only a successful
    request ended it. While the server seems stopped the followed task is not read; the page asks the server's status
    every 2 s and, when it answers, the banner goes, the controls work and the box follows its task again."""
    web_on(research)
    page = new_page(1280, 900)
    reads = task_reads(page)
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    page.route(re.compile(r".*/api/web/tasks/[^/?]+$"), still_running)
    page.locator("#askObjective").fill(SLOW)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    waiting = []                    # the entity's channel waits on: it is not what tells the page the server is back
    page.route("**/api/presence*", lambda route: waiting.append(route))
    web_api = re.compile(r".*/api/web/.*")
    page.route(web_api, lambda route: route.abort())                       # the poll's requests fail, as on a blip
    expect(page.locator("#offline")).to_be_visible(timeout=3 * POLL_MS)
    page.wait_for_timeout(300)
    since = len(reads)
    page.wait_for_timeout(2 * POLL_MS + 500)
    assert len(reads) == since, "the followed task is read while the server seems stopped"
    page.unroute(web_api)
    expect(page.locator("#offline")).to_be_hidden(timeout=3 * POLL_MS)
    deadline = time.monotonic() + 3 * POLL_MS / 1000
    while len(reads) == since and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    assert len(reads) > since, "the box does not follow its task again"
    page.locator("#askObjective").fill(QUESTION)
    expect(page.locator("#askBtn")).not_to_have_attribute("aria-disabled", "true")
    expect(page.locator("#askBtn")).to_have_js_property("disabled", False)
    page.unroute("**/api/presence*")
    for route in waiting:
        route.abort()
    page.problems.clear()                                                   # the aborted requests are the point
    assert page.problems == [], page.problems


def test_b6_a_followed_task_that_is_gone_is_not_asked_for_again(research, new_page):
    """B6. Before the fix a followed task that answered 404 was asked for again every 2 s for ever."""
    web_on(research)
    page = new_page(1280, 900)
    reads = task_reads(page)
    page.goto(research.url)
    landed(page)
    page.route(re.compile(r".*/api/web/tasks/[^/?]+$"), lambda route: route.fulfill(
        status=404, content_type="application/json", body='{"error": "no such task"}')
        if route.request.method == "GET" else route.continue_())
    page.locator("#askObjective").fill(SLOW)
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("Research queued")
    deadline = time.monotonic() + 3 * POLL_MS / 1000
    while not reads and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    assert len(reads) == 1, reads
    page.wait_for_timeout(3 * POLL_MS)
    assert len(reads) == 1, f"{len(reads)} reads of a task that is gone"
    page.problems.clear()                                                   # the 404 is the point
    assert page.problems == [], page.problems


def test_b6_a_microphone_start_in_flight_cannot_go_live_after_the_lock(console, new_page):  # noqa: F811
    """B6. lock() switches the microphone off without waiting: a start already in flight (the browser's prompt still
    open) is cancelled by micOff()'s first, synchronous step and never goes live; its track is stopped. What this
    guards is voice-client.mjs (that synchronous step), not lock(): it passed before lock() changed in fix round 1, and
    lock()'s own part (micOff called at once, a throw or a rejection caught) is ask_console_check.mjs's lock block."""
    page = new_page(1280, 900)
    page.add_init_script("""(() => { const md = MediaDevices.prototype, real = md.getUserMedia;   // as COUNT_CAPTURES
        window.__gum = []; md.getUserMedia = function (c) { return new Promise((done, fail) => window.__gum.push(() => real.call(this, c).then(
          (s) => { window.__stream = s; done(s); }, fail))); }; })()""")
    page.goto(console.url)
    landed(page)
    talk = page.locator("#askForm button.nsfv-talk")
    talk.click()                                                            # first use: the voice panel loads
    page.get_by_role("button", name="Type instead").click()
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    page.evaluate(ALLOWED)
    talk.click()
    page.wait_for_function("() => window.__gum.length === 1 && window.__nsfVoice.client.starting")
    nav.go(page, "overview")
    page.route("**/api/inventory*", lambda route: route.fulfill(status=403, content_type="application/json",
                                                                 body='{"error": "bad token"}'))
    page.locator("#refreshOverview").click()
    expect(page.locator("#locked")).to_be_visible()
    page.evaluate("window.__gum[0]()")                                      # the prompt answers after the lock
    page.wait_for_function("() => window.__stream")
    page.wait_for_timeout(300)
    state = page.evaluate("""() => [window.__nsfVoice.client.micOn, window.__nsfVoice.client.starting,
        window.__stream.getTracks().map((t) => t.readyState)]""")
    assert state == [False, False, ["ended"]], state
    page.problems.clear()                                                   # the refused request is the point
    assert page.problems == [], page.problems


# ---- fix round 2 (.omc/handoffs/presence/FIXROUND2_ASK_A.md) ------------------------------------------------------------
PRIVATE = "What did jane.doe@example.org publish about okapis?"
# the state after a refusal: its scroller, the sentence, the "send anyway" row and box, the pill, the header's bottom
STATE = """() => { const q = (s) => document.querySelector(s); const r = (e) => { const b = e.getBoundingClientRect();
      return [b.left, b.top, b.width, b.height]; };
    const inner = q('#askForm .ask-foot-in') || q('#askForm .ask-foot'), box = q('#askDisclose');   // what scrolls
    const b = box.getBoundingClientRect(), at = document.elementFromPoint(b.left + b.width / 2, b.top + b.height / 2);
    return { foot: r(q('#askForm .ask-foot')), inner: r(inner), status: r(q('#askStatus')), row: r(q('#askDiscloseRow')),
      box: r(box), pill: r(q('#askForm .ask-bar')), head: q('header.shell-header').getBoundingClientRect().bottom,
      scrolls: inner.scrollHeight > inner.clientHeight + 1, scrollTop: inner.scrollTop,
      boxShows: at === box || (at && at.closest && at.closest('label') === box.closest('label')) }; }"""


def inside(part, whole, tol=0.5):
    return (part[1] >= whole[1] - tol and part[1] + part[3] <= whole[1] + whole[3] + tol
            and part[0] >= whole[0] - tol and part[0] + part[2] <= whole[0] + whole[2] + tol)


def refuse(page, research, view, text_size=None):
    """A privacy refusal of the field's own question, on Presence, or on Research scrolled to its end (where the
    second check found the state under the header)."""
    web_on(research)
    page.goto(research.url)
    landed(page)
    if text_size:                                  # the browser's text size setting (every size here is in rem)
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text_size)
    if view == "research":
        nav.go(page, "research")
    page.locator("#askObjective").fill(PRIVATE)
    page.locator("#askObjective").press("Enter")
    expect(page.locator("#askDiscloseRow")).to_be_visible()
    if view == "research":
        page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(200)                     # the room is fitted in the next frame
    return page.evaluate(STATE)


M3_SIZES = [(360, 640), (390, 844), (844, 390), (820, 1180), (1440, 900), (720, 450)]


@pytest.mark.parametrize("view", ["presence", "research"])
@pytest.mark.parametrize("size", M3_SIZES, ids=[f"{w}x{h}" for w, h in M3_SIZES])
def test_m2_m3_after_a_refusal_the_whole_sentence_and_the_box_are_in_view(research, new_page, size, view):
    """M2 and M3. Measured before the fix: at 360x640 the state's window was 155 px for 192 px of content and its last
    20 px were behind the pill (the checkbox at y 534-554, the pill from 536.8); at 844x390 on Presence it had 57 px for
    a 127 px refusal; on Research at 844x390 its top was at y 24, under the header (56). After a privacy refusal the
    whole sentence and the whole "send anyway" row are visible without scrolling inside the state, nothing of it is
    behind the pill, it is under the header (8 px), and the entity has not moved."""
    page = new_page(*size, reduced_motion="reduce")
    s = refuse(page, research, view)
    assert not s["scrolls"], ("the state scrolls inside", s)
    assert s["foot"][1] >= s["head"] + 8 - 0.5, ("under the header", s)
    assert inside(s["status"], s["inner"]) and inside(s["row"], s["inner"]), ("cut off", s)
    assert s["row"][1] + s["row"][3] <= s["pill"][1] + 0.5 and s["boxShows"], ("behind the pill", s)
    print(f"M2-M3 {view} {size[0]}x{size[1]}: state {[round(x, 1) for x in s['foot']]}, scroller bottom "
          f"{s['inner'][1] + s['inner'][3]:.1f}, pill top {s['pill'][1]:.1f}, header {s['head']:.1f}, box "
          f"{[round(x, 1) for x in s['box']]}")
    assert page.problems == [], page.problems


@pytest.mark.parametrize("view", ["presence", "research"])
def test_m3_on_a_very_short_screen_the_state_scrolls_inside_under_the_header(research, new_page, view):
    """M3 at 568x320: the state's top is at or under the header's bottom + 8, it scrolls inside itself from its first
    line, and the keyboard reaches the "send anyway" box (Shift+Tab from the field: the state comes before the field
    in the Tab order) with all of it in view, never behind the pill. With the room M3 gives (from the pill up to 8 px
    under the header) the refusal fits at 568x320 at the default text size (measured: 150 px on Presence, 172 px on
    Research), so this runs with the text at 200 % (the browser's text size setting, WCAG 1.4.4), where it does not."""
    page = new_page(568, 320, reduced_motion="reduce")
    s = refuse(page, research, view, text_size="200%")
    assert s["foot"][1] >= s["head"] + 8 - 0.5, ("under the header", s)
    assert s["scrolls"] and s["scrollTop"] == 0, ("it scrolls inside, from its first line", s)
    page.locator("#askObjective").focus()
    page.keyboard.press("Shift+Tab")
    expect(page.locator("#askDisclose")).to_be_focused()
    page.wait_for_timeout(200)
    t = page.evaluate(STATE)
    assert inside(t["box"], t["inner"]) and t["box"][1] + t["box"][3] <= t["pill"][1] + 0.5 and t["boxShows"], t
    assert t["inner"][1] + t["inner"][3] <= t["pill"][1] + 0.5 or t["row"][1] + t["row"][3] <= t["pill"][1] + 0.5, t
    print(f"M3 {view} 568x320: state {[round(x, 1) for x in s['foot']]}, header {s['head']:.1f}, scrolled to the box "
          f"{t['scrollTop']:.1f}, box {[round(x, 1) for x in t['box']]}, pill top {t['pill'][1]:.1f}")
    assert page.problems == [], page.problems


@pytest.mark.parametrize("size", [(390, 844), (844, 390), (1440, 900)], ids=["phone", "sideways", "desktop"])
def test_m4_the_pill_is_at_the_same_place_wherever_research_is_scrolled(console, new_page, size):  # noqa: F811
    """M4. Measured before the fix: scrolled to the end of Research at 390x844 the pill's top was at y 582, not 724.5;
    at 844x390 it stood in the middle of the screen with the footer far below: the sticky dock was pushed up by what
    followed it. The pill's top is the same to the pixel at scroll 0, in the middle and at the end, with and without a
    state; at the end the footer's box is entirely above the dock's top."""
    page = new_page(*size, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    nav.go(page, "research")
    page.wait_for_timeout(300)

    def tops(name):
        seen = []
        for where in ("0", "document.documentElement.scrollHeight / 2", "document.documentElement.scrollHeight"):
            page.evaluate(f"window.scrollTo(0, {where})")
            page.wait_for_timeout(150)
            seen.append(rect(page, "#askForm .ask-bar")[1])
        foot, dock = rect(page, "footer.foot"), rect(page, "#askForm")
        assert max(seen) - min(seen) <= 0.5, (name, seen)
        assert foot[1] + foot[3] <= dock[1] - 4, (name, "the footer is not 4 px above the dock", foot, dock)
        print(f"M4 {size[0]}x{size[1]} {name}: pill top {[round(x, 1) for x in seen]} (top, middle, end); footer "
              f"{foot[1]:.1f}-{foot[1] + foot[3]:.1f}, dock top {dock[1]:.1f}")
        return seen[0]
    rest = tops("at rest")
    page.locator("#askObjective").fill("Varnel River?")
    page.locator("#askObjective").press("Enter")
    expect(line(page)).to_contain_text("Web access is off")
    assert abs(tops("with a state") - rest) <= 0.5
    assert page.problems == [], page.problems


ERRORS = "(() => { window.__errors = []; addEventListener('error', (e) => window.__errors.push(String(e.message))); })()"



# The contract after End in the confirmation's text, with its deadline: the text's own scroll is at its end within 2 s.
# WebKit animates the key's scroll, and Playwright's WebKit draws frames only hundreds of ms apart: a fixed 200 ms after
# the key the text was 3 px short of its end in most runs (package CW's review: 4 runs of 5, also on the source before
# it). Resolves true at the end, false at the deadline; the measurement that follows says where the text stopped.
END_WITHIN_2S = """() => new Promise((done) => { const t = document.getElementById('confirmText'), t0 = performance.now();
    const look = () => { if (t.scrollTop + t.clientHeight >= t.scrollHeight - 1) done(true);
                         else if (performance.now() - t0 > 2000) done(false); else setTimeout(look, 20); }; look(); })"""
LONG_CONFIRM = """() => { const r = (id) => { const b = document.getElementById(id).getBoundingClientRect();
    return [b.top, b.bottom]; }; const t = document.getElementById('confirmText'), d = document.getElementById('confirmDialog');
    return { h: innerHeight, title: r('confirmTitle'), text: r('confirmText'), ok: r('confirmOk'), cancel: r('confirmCancel'),
             skip: r('confirmSkip'),
             dialog: r('confirmDialog'), inner: [t.scrollHeight, t.clientHeight, t.scrollTop],
             outer: [d.scrollHeight, d.clientHeight], line: parseFloat(getComputedStyle(t).lineHeight),
             focus: document.activeElement.id }; }"""


@pytest.mark.parametrize("size, text_size", [((390, 844), None), ((844, 390), None), ((844, 390), "200%")],
                         ids=["phone", "sideways", "sideways-200"])
def test_a_very_long_question_scrolls_inside_the_confirmation_with_its_title_and_buttons_in_view(research, new_page, size,
                                                                                                  text_size):
    """The confirmation of "send these details anyway" shows the whole question when it names one (fix round 3, N7 c).
    A question can be 2000 characters: the text scrolls inside its own paragraph, and the dialog's title, Cancel and
    Confirm stay on the screen. Before the rule the whole dialog scrolled and opened at its buttons, with the title
    and the start of the question above the visible part (found by the fourth code review). While it scrolls the
    paragraph is a stop for the keyboard, and only then: the dialog's own Tab handling (U8) went from Cancel straight
    to Confirm, so no key could scroll the question (the review of that fix, and this test before it). With the text
    at 200 % on a phone held sideways the title and the buttons leave the question 90 px: it scrolls in that room (the
    paragraph never gets less than one line, and no floor that would make a one-line confirmation taller). The third
    control, "Skip the approval on these going forward" (instance/approvals.py: this confirmation is of the type
    disclosure.send, asked until the owner chooses), stays on the screen too, at every size, under the question."""
    web_on(research)
    page = new_page(*size, reduced_motion="reduce")
    page.goto(research.url)
    landed(page)
    if text_size:                                  # the browser's text size setting, as `refuse` does
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text_size)
    page.locator("#askObjective").fill("What did jane.doe@example.org publish about okapis?")
    page.locator("#askBtn").click()
    box = page.get_by_label("Send these details to search providers anyway")
    expect(box).to_be_visible()
    box.check()
    expect(page.locator("#confirmDialog")).to_be_visible()
    expect(page.locator("#confirmCancel")).to_be_focused()
    expect(page.locator("#confirmSkip")).to_be_visible()
    expect(page.locator("#confirmSkip")).to_have_text(
        "Skip the approval on these going forward (what it allows cannot be undone)")
    page.wait_for_timeout(200)
    fits = page.evaluate("() => { const t = document.getElementById('confirmText'); return t.scrollHeight <= t.clientHeight + 1; }")
    assert fits or text_size, "the ordinary sentence fits at the normal text size"
    assert (page.locator("#confirmText").get_attribute("tabindex") is None) == fits, "a text that fits is no stop (U8 as it was)"
    page.evaluate("""() => { document.getElementById('confirmText').textContent =
        'The question \u201c' + 'okapi '.repeat(330) + 'jane.doe@example.org\u201d contains an e-mail address.'; }""")
    expect(page.locator("#confirmText")).to_have_attribute("tabindex", "0")
    page.wait_for_timeout(200)
    m = page.evaluate(LONG_CONFIRM)
    print(f"long confirmation {size[0]}x{size[1]} {text_size or '100%'}: {m}")
    assert m["inner"][0] > m["inner"][1] + 100, ("the text scrolls inside itself", m)
    assert m["outer"][0] <= m["outer"][1] + 1, ("the dialog itself does not scroll", m)
    for part in ("title", "ok", "cancel", "skip", "dialog"):
        assert m[part][0] >= 0 and m[part][1] <= m["h"], (part, "is on the screen", m)
        if part != "dialog":
            assert m[part][0] >= m["dialog"][0] and m[part][1] <= m["dialog"][1], (part, "is inside the dialog", m)
    assert m["title"][1] <= m["text"][0] and m["text"][1] <= min(m["ok"][0], m["skip"][0]), (
        "title, then text, then buttons", m)
    assert m["inner"][1] >= (1 if text_size else 3) * m["line"] - 1, ("lines of the question that show", m)
    page.keyboard.press("Shift+Tab")               # from Cancel back to the text: it is the stop before it
    expect(page.locator("#confirmText")).to_be_focused()
    assert m["inner"][2] == 0, ("the text starts at its top, so the key is what moves it", m)
    page.keyboard.press("End")
    reached = page.evaluate(END_WITHIN_2S)
    end = page.evaluate(LONG_CONFIRM)
    assert reached and end["inner"][2] > 100 and end["inner"][2] + end["inner"][1] >= end["inner"][0] - 1, (
        "the keyboard reaches the question's end within 2 s", reached, end)
    assert end["title"] == m["title"] and end["ok"] == m["ok"] and end["skip"] == m["skip"], ("nothing else moved", m, end)
    page.keyboard.press("Tab")
    expect(page.locator("#confirmCancel")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#confirmDialog")).to_be_hidden()
    expect(box).not_to_be_checked()
    assert page.problems == [], page.problems


def test_s3_no_error_while_the_box_grows_refuses_resizes_and_says_a_state(research, new_page):
    """S3 (d). fit() writes sizes on the form a ResizeObserver watches: through six lines typed, a refusal, a resize and
    a state there is no console error, no page error and no error event ("ResizeObserver loop …" included)."""
    web_on(research)
    page = new_page(390, 844, reduced_motion="reduce")
    page.add_init_script(ERRORS)
    page.goto(research.url)
    landed(page)
    field = page.locator("#askObjective")
    for n in range(1, 9):
        field.press_sequentially(f"line {n}")
        field.press("Shift+Enter")
    field.fill(PRIVATE)
    field.press("Enter")
    expect(page.locator("#askDiscloseRow")).to_be_visible()
    for w, h in ((844, 390), (360, 640), (1440, 900)):
        page.set_viewport_size({"width": w, "height": h})
        page.wait_for_timeout(200)
    field.fill("")
    page.locator("#askBtn").click(force=True)
    expect(line(page)).to_have_text("Write a question or objective first.")
    page.wait_for_timeout(300)
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems


# ---- fix round 3 (.omc/handoffs/presence/FIXROUND3_ASK_A.md) ------------------------------------------------------------
# the CI runner's wider, taller fallback font, as tests/e2e/conftest.py's NSF_E2E_FONT_ADJUST draws it, set here by the
# test itself so it holds on any host
WIDER = """(() => { const set = () => { const e = document.documentElement; if (!e) return false;
    e.style.fontSizeAdjust = '0.6'; return true; };
  if (!set()) new MutationObserver((m, o) => { if (set()) o.disconnect(); }).observe(document, { childList: true }); })()"""
EMPTY = """() => { const f = document.getElementById('askObjective'), b = f.getBoundingClientRect();
    const bar = document.querySelector('#askForm .ask-bar').getBoundingClientRect();
    return { field: b.height, bar: bar.height, scrolls: f.scrollHeight > f.clientHeight + 1,
      least: parseFloat(getComputedStyle(f).minHeight), cut: getComputedStyle(f).textOverflow,
      wraps: getComputedStyle(f).whiteSpace !== 'nowrap', adjust: getComputedStyle(document.documentElement).fontSizeAdjust }; }"""


@pytest.mark.parametrize("size", [(320, 568), (360, 640), (390, 844)], ids=["320x568", "360x640", "390x844"])
def test_n1_the_empty_field_is_one_line_whatever_the_font(console, new_page, size):  # noqa: F811
    """N1. Measured before the fix, with the wider font at 360x640: the placeholder then (before "Ask anything…")
    wrapped in the 224 px field, the field was 64 px and the pill 72 instead of 52. Empty, the field is one line
    whatever the font: the placeholder never wraps (cut with an ellipsis), so the field is its least height (44) and the
    pill the phone's 52, on Presence and on Research; one character typed changes nothing."""
    page = new_page(*size, reduced_motion="reduce")
    page.add_init_script(WIDER)
    page.goto(console.url)
    landed(page)
    for view in ("presence", "research"):
        if view == "research":
            nav.go(page, "research")
        page.wait_for_timeout(200)
        e = page.evaluate(EMPTY)
        assert e["adjust"] == "0.6", e
        assert abs(e["field"] - e["least"]) <= 0.5 and abs(e["bar"] - 52) <= 0.5 and not e["scrolls"], (view, e)
        assert not e["wraps"] and e["cut"] == "ellipsis", (view, "the placeholder is cut on one line", e)
        page.locator("#askObjective").fill("x")
        typed = page.evaluate(EMPTY)
        assert abs(typed["field"] - e["field"]) <= 0.5 and abs(typed["bar"] - e["bar"]) <= 0.5, (view, typed)
        page.locator("#askObjective").fill("")
        print(f"N1 {size[0]}x{size[1]} {view}: field {e['field']:.1f}, pill {e['bar']:.1f}")
    assert page.problems == [], page.problems


@pytest.mark.parametrize("size", [(390, 844), (844, 390), (1440, 900)], ids=["phone", "sideways", "desktop"])
def test_n2_n3_at_the_end_of_research_the_page_s_end_stays_clear_when_the_dock_grows(console, new_page, size):  # noqa: F811
    """N2 and N3. Measured before the fix, at 390x844 with the wider font: scrolled to the end, a state made the dock
    grow in two steps (167 px for "Sending your question…", then 254 px for the answer's line); the page's bottom
    padding followed (--ask-h) but the page stayed where it was, so its footer was at y 647-662 behind the dock from
    590 (the test had scrolled between the two steps); at rest the footer's box ended 0.1-0.4 px inside the dock. A
    person at the end of the page stays at its end: when the dock grows the page's end stays clear above it, the
    footer's box ending at least 4 px above the dock's top, at rest and with a state, without scrolling again."""
    page = new_page(*size, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    nav.go(page, "research")
    page.wait_for_timeout(300)
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight)")
    page.wait_for_timeout(200)

    def clear(name):
        foot, dock = rect(page, "footer.foot"), rect(page, "#askForm")
        assert foot[1] + foot[3] <= dock[1] - 4, (name, "the footer is not 4 px above the dock", foot, dock)
        print(f"N2-N3 {size[0]}x{size[1]} {name}: footer ends {foot[1] + foot[3]:.1f}, dock top {dock[1]:.1f}")
        return dock
    rest = clear("at rest")
    page.locator("#askObjective").fill("Varnel River?")
    page.locator("#askObjective").press("Enter")
    expect(line(page)).to_contain_text("Web access is off")
    page.wait_for_timeout(300)                                              # no scrolling here: the page follows
    page.evaluate(FRAMED)
    grown = clear("with a state")
    assert grown[3] > rest[3], (rest, grown)
    assert page.problems == [], page.problems


THREE = "What did\njane.doe@example.org\npublish about okapis?"
FIELD = """() => { const f = document.getElementById('askObjective'), b = f.getBoundingClientRect();
    const bar = document.querySelector('#askForm .ask-bar').getBoundingClientRect();
    return { field: b.height, top: b.top, bottom: b.bottom, bar: [bar.top, bar.height], lh: parseFloat(getComputedStyle(f).lineHeight),
      scrolls: f.scrollHeight > f.clientHeight + 1, scrollTop: f.scrollTop }; }"""


N4_CASES = [("presence", (360, 640)), ("presence", (390, 844)), ("presence", (844, 390)), ("research", (844, 390))]


@pytest.mark.parametrize("view, size", N4_CASES, ids=[f"{v}-{w}x{h}" for v, (w, h) in N4_CASES])
def test_n4_a_state_never_takes_room_from_the_field(research, new_page, view, size):
    """N4. Measured before the fix at 360x640: after the privacy refusal the three-line question had a 52 px pill, its
    second line cut in half (the state's height was taken from the field's room). The field's height with a
    three-line question is the same with and without the state, and it scrolls with the state only if it scrolls
    without one: no line of it is cut by the state. On Presence at 844x390 the field's own rule (R3: its growth stops
    under the entity's word) gives it 81 px, under three lines, with and without a state; there the three lines show on
    Research, where the entity stands beside the work. The state stands above the pill's real top (M2) with what room
    is left up to the header (M3)."""
    web_on(research)
    page = new_page(*size, reduced_motion="reduce")
    page.goto(research.url)
    landed(page)
    if view == "research":
        nav.go(page, "research")
    page.locator("#askObjective").fill(THREE)
    page.wait_for_timeout(200)
    before = page.evaluate(FIELD)
    if (view, size) != ("presence", (844, 390)):
        assert before["field"] >= 3 * before["lh"] - 0.5 and not before["scrolls"], ("three lines without a state", before)
    page.locator("#askObjective").press("Enter")
    expect(page.locator("#askDiscloseRow")).to_be_visible()
    page.wait_for_timeout(300)
    after = page.evaluate(FIELD)
    assert abs(after["field"] - before["field"]) <= 0.5 and after["scrolls"] == before["scrolls"], (
        "the state took room", before, after)
    s = page.evaluate(STATE)
    assert s["foot"][1] >= s["head"] + 8 - 0.5 and s["inner"][1] + s["inner"][3] <= s["pill"][1] + 0.5, ("M2, M3", s)
    print(f"N4 {view} {size[0]}x{size[1]}: field {before['field']:.1f} without a state, {after['field']:.1f} with one; state "
          f"{[round(x, 1) for x in s['foot']]}, scrolls inside: {s['scrolls']}")
    assert page.problems == [], page.problems


@pytest.mark.parametrize("size", [(390, 844), (844, 390)], ids=["phone", "sideways"])
def test_n7k_type_instead_is_at_the_same_place_wherever_voice_is_scrolled(console, new_page, size):  # noqa: F811
    """N7 (k). Before the fix the Voice page's dock was sticky, so at the page's end it could rise with what follows
    it, as Research's did before M4. "Type instead" is at the same place at scroll 0, in the middle and at the end; at
    the end the page's content ends at least 4 px above the dock."""
    page = new_page(*size, reduced_motion="reduce")
    page.goto(console.url)
    landed(page)
    page.locator("#askForm button.nsfv-talk").click()
    expect(page.locator("html[data-view='voice']")).to_have_count(1)
    expect(page.get_by_role("button", name="Type instead")).to_be_visible()
    page.wait_for_timeout(300)
    seen = []
    for where in ("0", "document.documentElement.scrollHeight / 2", "document.documentElement.scrollHeight"):
        page.evaluate(f"window.scrollTo(0, {where})")
        page.wait_for_timeout(150)
        seen.append(rect(page, "#typeInstead")[1])
    dock = rect(page, "#voiceDock")
    last = page.evaluate("document.getElementById('voiceMount').getBoundingClientRect().bottom")
    height = page.evaluate("innerHeight")
    print(f"N7k {size[0]}x{size[1]}: Type instead top {[round(x, 1) for x in seen]}; content ends {last:.1f}, dock "
          f"{dock[1]:.1f}-{dock[1] + dock[3]:.1f}; scroll height {page.evaluate('document.documentElement.scrollHeight')}")
    assert max(seen) - min(seen) <= 0.5, seen
    assert abs(dock[1] + dock[3] - height) <= 0.5 and last <= dock[1] - 4, (last, dock, height)
    assert page.problems == [], page.problems


def test_n7k_tab_to_send_anyway_does_not_move_research(research, new_page):
    """N7 (k). The state's focusin brings a control into view inside the state (scrollIntoView, ask.mjs) while the root
    keeps a scroll padding as tall as the dock: Shift+Tab from the field to the "send anyway" box on Research, scrolled
    to its middle, leaves the page where it was."""
    web_on(research)
    page = new_page(390, 844, reduced_motion="reduce")
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    page.locator("#askObjective").fill(PRIVATE)
    page.locator("#askObjective").press("Enter")
    expect(page.locator("#askDiscloseRow")).to_be_visible()
    page.evaluate("window.scrollTo(0, document.documentElement.scrollHeight / 2)")
    page.wait_for_timeout(300)
    y = page.evaluate("scrollY")
    assert y > 0, y
    page.locator("#askObjective").focus()
    page.wait_for_timeout(200)
    y = page.evaluate("scrollY")
    page.keyboard.press("Shift+Tab")
    expect(page.locator("#askDisclose")).to_be_focused()
    page.wait_for_timeout(300)
    assert page.evaluate("scrollY") == y, (y, page.evaluate("scrollY"))
    assert page.problems == [], page.problems


@pytest.mark.parametrize("size", [(844, 390), (390, 844)], ids=["sideways", "phone"])
def test_n7h_the_field_s_room_follows_the_entity_s_word_when_it_wraps(console, new_page, size):  # noqa: F811
    """N7 (h). Before the fix the field's room under the entity's word was computed when the box's size, the window
    or the page changed: when the word took a second line (it changes with what the individual is doing) and nothing
    else changed, the field kept the old room. With eight lines typed, the word made two lines (its bottom 8 px lower):
    the field's top stays 8 px under the word's new bottom. Measured before the fix at 844x390, where the word caps the
    field: the field's top stayed at 273.7, 4 px under the new bottom (269.7) instead of 8. At 390x844 six lines cap
    the field below the word: the same rule holds there with room to spare. The room is recomputed in the frame after
    the word's observer fires, not inside it: a size written inside a ResizeObserver's callback raises the error event
    "ResizeObserver loop completed with undelivered notifications", which only a listener for `error` sees."""
    page = new_page(*size, reduced_motion="reduce")
    page.add_init_script(ERRORS)
    page.goto(console.url)
    landed(page)
    page.locator("#askObjective").fill("\n".join(f"line {n}" for n in range(1, 9)))
    page.wait_for_timeout(300)
    word = rect(page, "#stageHero .pc-word")
    page.evaluate("""() => { const w = document.querySelector('#stageHero .pc-word');
        w.textContent = 'Reading the sources it found about the question you asked'; }""")
    page.wait_for_timeout(300)
    wrapped = rect(page, "#stageHero .pc-word")
    assert wrapped[3] > word[3] + 4, ("the word takes a second line", word, wrapped)
    top = page.evaluate(FIELD)["top"]
    pill = rect(page, "#askForm .ask-bar")
    print(f"N7h {size[0]}x{size[1]}: word {[round(x, 1) for x in word]} -> {[round(x, 1) for x in wrapped]}, pill top "
          f"{pill[1]:.1f}, field top {top:.1f}")
    assert wrapped[1] + wrapped[3] > word[1] + word[3] + 4, ("the word's bottom moves down", word, wrapped)
    assert top >= wrapped[1] + wrapped[3] + 8 - 0.5 and pill[1] >= wrapped[1] + wrapped[3] - 0.5, (top, pill, wrapped)
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems


# ---- fix round 2 of ASK-B, M3: the shared box never moves the page under a person who put it there -----------------------

# Two buttons and room are added to the page's content so that the page scrolls on every size; then the content changes
# height, as a poll's redraw does (the code review's case: a clicked button, a wheel scroll, a poll)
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
def test_a_control_the_person_scrolled_under_the_header_stays_there(research, new_page, how):
    """M3: a button clicked (or reached by Tab), then scrolled under the header with the wheel, then the content
    changes height: the page stays where the person put it."""
    web_on(research)
    page = new_page(390, 844)
    page.add_init_script(ERRORS)
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    before, after = scrolled_by_the_person(page, how)
    assert (after["y"], after["focused"]) == (before["y"], "m3probe"), (before, after)
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")
    assert page.problems == [], page.problems


# the focused row of the entity's panel, whether its box meets the dock's, and the page's scroll
# every element brought into view from now on (the rule's own scrollIntoView; where the row stands in a fixed or sticky
# host a call moves nothing a person sees, so the call itself is what is counted)
SPY = """() => { window.__brought = []; if (window.__spied) return; window.__spied = true;
    const own = Element.prototype.scrollIntoView;
    Element.prototype.scrollIntoView = function (...a) { window.__brought.push(this.className || this.id || this.tagName); return own.apply(this, a); }; }"""
PANEL_ROW = """(form) => { const e = document.activeElement, f = document.querySelector(form).getBoundingClientRect(),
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
    before = page.evaluate(PANEL_ROW, form)
    assert before["row"], before
    page.evaluate(SPY)
    page.evaluate(GROW, field)
    page.evaluate(SETTLE)
    page.evaluate(SETTLE)
    return before, {**page.evaluate(PANEL_ROW, form), "brought": page.evaluate("window.__brought")}


@pytest.mark.parametrize("size", [(390, 844)], ids=["phone"])   # where the panel meets the dock
def test_a_row_of_the_entity_s_panel_over_the_dock_is_not_covered(console, new_page, size):  # noqa: F811
    """M3: on a Workspace page (Research) the entity's panel is open with the keyboard's focus on its last row, and the
    dock grows under it: the row lies over the dock, not under it, and the page does not move (pageMoved == 0)."""
    page = new_page(*size)
    page.add_init_script(ERRORS)
    page.goto(console.url)
    landed(page)
    nav.go(page, "research")
    before, after = panel_row_over_the_dock(page, "#askForm", "askObjective")
    print(f"M3 panel {size}: {before} -> {after}")
    assert after["meets"], ("the row's box meets the dock's once it has grown", after)
    assert after["y"] - before["y"] == 0, ("pageMoved", before, after)
    assert after["brought"] == [], ("the row lies over the dock: nothing is brought into view", after)
    assert page.evaluate("window.__errors") == [], page.evaluate("window.__errors")


def test_a_history_answer_with_nothing_stored_says_so_and_writes_no_stray_word(research, new_page):
    """A question about how the understanding of a topic changed, when nothing is stored on it: the plain sentence and
    the button to research it, and nothing else. The part that is absent (the timeline) is left out; before package CW
    the slot was filled without fill(), and the absent part was written into the page as the word "null"."""
    web_on(research)
    page = new_page(1280, 800)
    page.goto(research.url)
    landed(page)
    nav.go(page, "research")
    page.locator("#askObjective").fill("What has changed in your understanding of okapis?")
    page.locator("#askBtn").click()
    expect(line(page)).to_contain_text("no web search was made")
    history = page.locator("#askHistory")
    expect(history).to_be_visible()
    expect(history).to_contain_text("No knowledge version about this topic is stored.")
    expect(history.get_by_role("button", name="Research this on the web now")).to_be_visible()
    expect(history.locator("table")).to_have_count(0)                      # the "nothing stored" branch, no timeline
    loose = page.evaluate("""() => [...document.getElementById('askHistory').childNodes]
        .filter((n) => n.nodeType === Node.TEXT_NODE).map((n) => n.textContent)""")
    assert loose == [], ("text written straight into the history card", loose)
    assert "null" not in history.inner_text() and "undefined" not in history.inner_text(), history.inner_text()
    assert page.problems == [], page.problems
