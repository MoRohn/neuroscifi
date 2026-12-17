"""The conversation bubble wired into the real pages (ADR-149; transcript plan, package C), on the console and on
Pocket, in Chromium under the real CSP: a typed question gets a short reply in the bubble once its task finishes; the
bubble is folded by default and again after a new question; unfolding shows the sources; a serious caution, the privacy
approval, an error and Cancel stay visible while it is folded; a voice turn (provisional words, the final words, the
spoken sentences, and a withdrawal) through the page's own wiring; the bubble's "Full report" opens the report; a page
reloaded while its question runs answers in the bubble once it finishes; the line under the entity never says the
answer a second time."""
from contextlib import closing
import json
from pathlib import Path
import sys
import time

import pytest
from playwright.sync_api import expect

import nav
from conftest import pair
from neuroscifi.instance import store
from neuroscifi.webcortex import state as wstate
from test_console_uat import Uat, task as console_task
from test_pocket_research_e2e import Spark

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "presence"))
import answer_frame_fixtures as F  # noqa: E402

CONSOLE, POCKET = "#askForm", "#researchform"


def finish(instance, objective, report, status="completed", error=None):
    """The task asked with `objective` ends as a worker would end it: its status and its report."""
    with closing(store.connect(instance)) as db:
        row = db.execute("SELECT id FROM web_tasks WHERE objective=? ORDER BY created_at DESC", (objective,)).fetchone()
        task_id = row[0] if row else db.execute("SELECT id FROM web_tasks ORDER BY created_at DESC").fetchone()[0]
        with store.write(db):
            wstate.update_task(db, task_id, time.time(), status=status, stage=None, result=report, error=error,
                               finished_at=time.time())
    return task_id


def folded(page, form):
    expect(page.locator(f"{form} .ask-toggle")).to_have_attribute("aria-expanded", "false")
    expect(page.locator(f"{form} .ask-details")).to_be_hidden()


def unfold(page, form):
    page.locator(f"{form} .ask-toggle").click()
    expect(page.locator(f"{form} .ask-toggle")).to_have_attribute("aria-expanded", "true")
    expect(page.locator(f"{form} .ask-details")).to_be_visible()


def replied(page, form):
    """The bubble holds a reply; the line under the entity and the box's state line do not say it again."""
    reply = page.locator(f"{form} .ask-reply")
    expect(reply).to_be_visible(timeout=15_000)
    text = reply.inner_text()
    assert text.strip()
    expect(page.locator("#presenceLine")).to_be_hidden()
    status = page.locator(f"{form} .ask-status, {form} [id$='status'], #askStatus, #researchmsg").first
    if status.count() and status.is_visible():
        assert text not in status.inner_text()
    return text


# ---- the console -----------------------------------------------------------------------------------------------------

@pytest.fixture
def console(tmp_path):
    u = Uat(tmp_path)
    yield u
    u.close()


def console_ask(page, text):
    page.locator("#askObjective").fill(text)
    page.locator("#askBtn").click()
    expect(page.locator(f"{CONSOLE} .ask-you")).to_have_text(text)
    expect(page.locator("#askStatus")).to_contain_text("ueued")


def test_console_typed_question_short_reply_folded_sources_and_full_report(console, new_page):
    page = new_page(1440, 900)
    page.goto(console.url)
    q1 = "How long is the Varnel River? (bubble one)"
    console_ask(page, q1)
    expect(page.locator(f"{CONSOLE} .ask-reply")).to_be_hidden()            # nothing until there is an answer
    finish(console.path, q1, F.brief())
    replied(page, CONSOLE)
    folded(page, CONSOLE)
    unfold(page, CONSOLE)
    expect(page.locator(f"{CONSOLE} .ask-details")).to_contain_text("Sources")
    # a new question: its turn starts folded, and once its answer comes it is still folded
    q2 = "How long is the Orrin River? (bubble two)"
    console_ask(page, q2)
    folded(page, CONSOLE)
    finish(console.path, q2, F.brief())
    replied(page, CONSOLE)
    folded(page, CONSOLE)
    # the fold's Full report opens that report on the Research page
    unfold(page, CONSOLE)
    page.locator(f"{CONSOLE} .ask-details").get_by_text("Full report", exact=True).click()
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#report .question")).to_have_text(q2)
    expect(page.locator("#report-sources")).not_to_have_attribute("open", "")   # folded on Research too (ADR-149)
    assert not page.problems, page.problems


def test_console_caution_approval_error_and_cancel_stay_visible_while_folded(console, new_page):
    page = new_page(390, 844)
    page.goto(console.url)
    db = console.path
    q = "Is the Varnel River longer than the Orrin? (caution)"
    console_ask(page, q)
    # Cancel: on the line while the question runs, outside the fold
    cancel = page.locator(CONSOLE).get_by_role("button", name="Cancel", exact=False).last
    expect(cancel).to_be_visible()
    folded(page, CONSOLE)
    finish(db, q, F.severe())
    replied(page, CONSOLE)
    folded(page, CONSOLE)
    kept = page.locator(f"{CONSOLE} .ask-kept li")
    expect(kept.first).to_be_visible()
    assert kept.count() >= 1
    # an error: a question that fails says so on the line, folded
    q2 = "What does the Orrin carry? (fails)"
    console_ask(page, q2)
    finish(db, q2, None, status="failed", error="The search providers did not answer.")
    expect(page.locator("#askStatus")).to_contain_text("ail", timeout=15_000)
    folded(page, CONSOLE)
    # the approval to give: private details held back, the box to send them anyway visible while folded
    # (a question that is searched: "Write to ..." is a request to act since Day 1 package 6, and nothing is searched)
    page.locator("#askObjective").fill("How long is the Varnel River according to jane.doe@example.com?")
    page.locator("#askBtn").click()
    expect(page.locator("#askDiscloseRow")).to_be_visible()
    expect(page.locator("#askDisclose")).to_be_visible()
    folded(page, CONSOLE)
    assert not page.problems, page.problems


def test_console_voice_turn_through_the_page_wiring_and_a_withdrawal(console, new_page):
    page = new_page(1440, 900)
    page.goto(console.url)
    nav.go(page, "voice")                     # the Voice page mounts the panel the microphone follows
    page.wait_for_function("() => Boolean(window.__nsfVoice && window.__nsfVoice.client)")
    nav.go(page, "presence")
    emit = """([type, detail]) => window.__nsfVoice.client.dispatchEvent(new CustomEvent(type, {detail}))"""
    you, reply = page.locator(f"{CONSOLE} .ask-you"), page.locator(f"{CONSOLE} .ask-reply")
    page.evaluate(emit, ["heard", {"utterance": "u1", "text": "how long is the", "settled": "", "final": False}])
    expect(you).to_have_text("how long is the")
    assert "provisional" in (you.get_attribute("class") or "") or you.get_attribute("data-provisional") is not None
    page.evaluate(emit, ["heard", {"utterance": "u1", "text": "how long is the Varnel River", "settled": "", "final": True}])
    expect(you).to_have_text("how long is the Varnel River")
    page.evaluate(emit, ["spoken", {"turn": "t1", "n": 0, "text": "It is about 410 kilometres long.", "at": 0, "duration": 1}])
    expect(reply).to_have_text("It is about 410 kilometres long.")
    page.evaluate(emit, ["spoken", {"turn": "t1", "n": 1, "text": "More is on screen.", "at": 1, "duration": 1}])
    expect(reply).to_have_text("It is about 410 kilometres long. More is on screen.")
    folded(page, CONSOLE)
    # provisional words, then a withdrawal: they go, nothing is sent, the turn before keeps its reply
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.method == "POST" and r.url.endswith("/api/web/tasks") else None)
    page.evaluate(emit, ["heard", {"utterance": "u2", "text": "and the", "settled": "", "final": False}])
    expect(you).to_have_text("and the")
    page.evaluate(emit, ["heard", {"utterance": "u2", "text": "", "settled": "", "final": True}])
    expect(you).to_have_text("how long is the Varnel River")
    expect(reply).to_have_text("It is about 410 kilometres long. More is on screen.")
    assert sent == []
    assert not page.problems, page.problems


def test_console_reloaded_while_its_question_runs_answers_in_the_bubble(console, new_page):
    page = new_page(1440, 900)
    page.goto(console.url)
    q = "How long is the Varnel River? (reload)"
    console_ask(page, q)
    page.goto("about:blank")
    page.goto(console.url)            # the console's URL again: the token is kept in page memory only
    # the continuation comes first, as before the bubble: the running task is only registered, its line not drawn
    expect(page.locator("#askStatus")).to_contain_text(f"Pick up where you stopped: “{q}”", timeout=15_000)
    pick = page.locator("#askBar .ask-actions button[data-action]", has_text="Pick up")
    expect(pick).to_have_count(1)
    finish(console.path, q, F.brief())
    replied(page, CONSOLE)            # its answer reaches the bubble once it finishes, as a late answer
    folded(page, CONSOLE)
    # the continuation and its offer stay: the late answer does not take the line's place
    expect(page.locator("#askStatus")).to_contain_text(f"Pick up where you stopped: “{q}”")
    expect(pick).to_have_count(1)
    assert not page.problems, page.problems


def voice_page(console, new_page, size):
    page = new_page(*size)
    page.goto(console.url)
    nav.go(page, "voice")                     # the Voice page mounts the panel the microphone follows
    page.wait_for_function("() => Boolean(window.__nsfVoice && window.__nsfVoice.client)")
    nav.go(page, "presence")
    return page


EMIT = """([type, detail]) => window.__nsfVoice.client.dispatchEvent(new CustomEvent(type, {detail}))"""


def test_console_a_voice_answer_has_its_serious_cautions_in_words_and_its_fold(console, new_page):
    """A spoken answer about a research task (the spoken event's task): its report reaches the bubble, so its serious
    cautions stand in words while folded and its fold holds the sources and "Full report", as a typed answer's."""
    page = voice_page(console, new_page, (390, 844))
    vid = console_task(console, "Is the Varnel River longer than the Orrin? (voice)", status="completed", result=F.severe())
    page.evaluate(EMIT, ["heard", {"utterance": "v1", "text": "is the Varnel longer than the Orrin", "settled": "", "final": True}])
    page.evaluate(EMIT, ["spoken", {"turn": "t1", "n": 0, "text": "Sources disagree.", "at": 0, "duration": 1, "task": vid}])
    page.evaluate(EMIT, ["spoken", {"turn": "t1", "n": 1, "text": "More is on screen.", "at": 1, "duration": 1, "task": vid}])
    expect(page.locator(f"{CONSOLE} .ask-reply")).to_have_text("Sources disagree. More is on screen.")
    folded(page, CONSOLE)
    kept = page.locator(f"{CONSOLE} .ask-kept li")
    expect(kept.first).to_be_visible(timeout=15_000)
    assert any(w in kept.first.inner_text() for w in ("disagree", "contradict", "conflict")), kept.first.inner_text()
    unfold(page, CONSOLE)
    expect(page.locator(f"{CONSOLE} .ask-details")).to_contain_text("Sources")
    page.locator(f"{CONSOLE} [data-disclosure='full']").click()
    expect(page.locator("#report .question")).to_have_text("Is the Varnel River longer than the Orrin? (voice)")
    assert not page.problems, page.problems


def test_console_a_typed_question_and_a_voice_question_each_keep_their_own_reply(console, new_page):
    page = voice_page(console, new_page, (1440, 900))
    typed = "How long is the Orrin River? (typed, running)"
    console_ask(page, typed)
    vid = console_task(console, "How long is the Varnel River? (voice)", status="completed", result=F.brief())
    page.evaluate(EMIT, ["heard", {"utterance": "v2", "text": "how long is the Varnel River", "settled": "", "final": True}])
    page.evaluate(EMIT, ["spoken", {"turn": "t2", "n": 0, "text": "It is 412 km long.", "at": 0, "duration": 1, "task": vid}])
    expect(page.locator(f"{CONSOLE} .ask-you")).to_have_text("how long is the Varnel River")
    expect(page.locator(f"{CONSOLE} .ask-reply")).to_have_text("It is 412 km long.")
    finish(console.path, typed, F.severe())            # the typed question ends after the voice one
    page.wait_for_timeout(5000)                          # two polls of the typed question
    # the voice turn keeps its own reply; the typed question's answer goes under the typed question, among the earlier
    expect(page.locator(f"{CONSOLE} .ask-you")).to_have_text("how long is the Varnel River")
    expect(page.locator(f"{CONSOLE} .ask-reply")).to_have_text("It is 412 km long.")
    unfold(page, CONSOLE)
    earlier = page.locator(f"{CONSOLE} .ask-fold-earlier")
    expect(earlier).to_contain_text(typed)
    item = earlier.locator("li", has_text=typed)
    expect(item).to_have_count(1)
    assert item.inner_text().strip() != typed, "the typed question's reply stands under it"
    assert "It is 412 km long." not in item.inner_text()      # not the voice turn's reply
    assert not page.problems, page.problems


# ---- Pocket ------------------------------------------------------------------------------------------------------

# an on-device recognizer that the test drives: interim words, then the final words (the page's own dictation code)
RECOGNIZER = """(() => {
  class R { constructor() { window.__rec = this; } start() { setTimeout(() => this.onstart && this.onstart(), 0); }
    abort() {} stop() {} }
  R.prototype.processLocally = false;
  R.available = async () => 'available';
  window.SpeechRecognition = R;
  window.__say = (text, final) => window.__rec.onresult({ results: [Object.assign([{ transcript: text }], { isFinal: final })] });
})()"""


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)       # no worker runs: a question stays queued until the test finishes it
    yield s
    s.close()


def pocket_page(spark, new_page, size=(390, 844), dictation=False):
    page = new_page(*size, routed=dictation)
    if dictation:          # this Spark offers no voice: the microphone icon dictates on the device
        page.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                             body=json.dumps({"voice": False})))
    page.add_init_script(RECOGNIZER)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")         # its menu entry shows once the Spark allows research; the box is then shown
    nav.go(page, "presence")
    expect(page.locator("#objective")).to_be_visible()
    return page


def pocket_ask(page, text):
    page.locator("#objective").fill(text)
    page.locator("#researchsubmit").click()
    expect(page.locator("#researchmsg")).to_contain_text("Queued on your machine")
    expect(page.locator(f"{POCKET} .ask-you")).to_have_text(text)


def test_pocket_typed_question_short_reply_no_card_folded_and_full_report(spark, new_page):
    page = pocket_page(spark, new_page)
    q1 = "How long is the Varnel River? (pocket one)"
    pocket_ask(page, q1)
    expect(page.locator("#researchview")).to_be_hidden()           # the card no longer opens by itself
    finish(spark.instance, q1, F.brief())
    replied(page, POCKET)
    folded(page, POCKET)
    expect(page.locator("#researchview")).to_be_hidden()
    unfold(page, POCKET)
    expect(page.locator(f"{POCKET} .ask-details")).to_contain_text("Sources")
    q2 = "How long is the Orrin River? (pocket two)"
    pocket_ask(page, q2)
    folded(page, POCKET)
    finish(spark.instance, q2, F.severe())
    replied(page, POCKET)
    folded(page, POCKET)
    expect(page.locator(f"{POCKET} .ask-kept li").first).to_be_visible()      # a serious caution, folded or not
    unfold(page, POCKET)
    page.locator(f"{POCKET} .ask-details").get_by_text("Full report", exact=True).click()
    expect(page.locator("#researchview h3")).to_have_text(q2)
    expect(page.locator("#rsec-sources")).not_to_have_attribute("open", "")   # the card folded by default (ADR-149)
    assert not page.problems, page.problems


def test_pocket_cancel_error_and_approval_stay_visible_while_folded(spark, new_page):
    page = pocket_page(spark, new_page)
    q = "How long is the Varnel River? (pocket cancel)"
    pocket_ask(page, q)
    expect(page.locator(POCKET).get_by_role("button", name="Cancel research", exact=False).last).to_be_visible()
    folded(page, POCKET)
    tid = finish(spark.instance, q, None, status="failed", error="The search providers did not answer.")
    assert tid
    expect(page.locator("#researchmsg")).to_contain_text("ail", timeout=30_000)
    folded(page, POCKET)
    page.locator("#objective").fill("Write to jane.doe@example.com about the river")
    page.locator("#researchsubmit").click()
    expect(page.locator("#researchmsg")).to_be_visible()
    expect(page.locator("#researchmsg")).not_to_have_text("")
    folded(page, POCKET)
    assert not page.problems, page.problems


def test_pocket_dictation_and_a_spoken_reply_reach_the_bubble_and_a_withdrawal(spark, new_page):
    page = pocket_page(spark, new_page, dictation=True)
    you = page.locator(f"{POCKET} .ask-you")
    mic = page.locator("#askvoice button").first
    expect(mic).to_be_visible()
    mic.click()
    page.wait_for_function("() => Boolean(window.__rec && window.__rec.onresult)")
    page.evaluate("window.__say('how long is', false)")
    expect(you).to_have_text("how long is")
    page.evaluate("window.__say('how long is the Varnel River', true)")
    expect(page.locator("#objective")).to_have_value("how long is the Varnel River")
    expect(you).not_to_have_text("how long is")       # the field took the final words: the provisional ones are withdrawn
    expect(page.locator(f"{POCKET} .ask-turn")).to_be_hidden()
    # a spoken reply arrives sentence by sentence (the page's ask box, as voice-talk.mjs gives it)
    page.evaluate("""window.pocketAsk.ask.spoken({turn: 'p1', n: 0, text: 'It is about 410 kilometres long.'})""")
    expect(page.locator(f"{POCKET} .ask-reply")).to_have_text("It is about 410 kilometres long.")
    # dictation that is cancelled after provisional words: they are withdrawn, nothing is sent, the reply stays
    sent = []
    page.on("request", lambda r: sent.append(r.url) if r.method == "POST" and "research_submit" in r.url else None)
    page.locator("#objective").fill("")
    mic.click()
    page.wait_for_function("() => Boolean(window.__rec && window.__rec.onresult)")
    page.evaluate("window.__say('and the', false)")
    expect(you).to_have_text("and the")
    mic.click()                                  # a second tap stops it
    expect(you).not_to_have_text("and the")
    expect(page.locator(f"{POCKET} .ask-reply")).to_have_text("It is about 410 kilometres long.")
    assert sent == []
    assert not page.problems, page.problems


def test_pocket_unpairing_empties_the_bubble(spark, new_page):
    page = pocket_page(spark, new_page)
    q = "How long is the Varnel River? (pocket unpair)"
    pocket_ask(page, q)
    finish(spark.instance, q, F.brief())
    replied(page, POCKET)
    nav.show(page, "#unpair")
    page.locator("#unpair").click()                 # forget this pairing (the dialog is accepted)
    expect(page.locator("#linkstate")).to_have_text("Phone only")
    # nothing of the old pairing is left in the bubble, shown or not (the box itself is hidden while unpaired)
    expect(page.locator(f"{POCKET} .ask-turn")).to_have_attribute("hidden", "")
    assert page.locator(f"{POCKET} .ask-turn").text_content().strip() == ""
    expect(page.locator(f"{POCKET} [data-disclosure]")).to_have_count(0)
    assert q not in page.locator(POCKET).text_content()
    assert "412" not in page.locator(POCKET).text_content()
    assert not page.problems, page.problems


def test_the_folded_report_opens_on_a_link_and_for_print(spark, new_page):
    """Collapsed by default on the card: a citation opens the fold around its source; print shows every fold."""
    page = pocket_page(spark, new_page)
    q = "How long is the Varnel River? (pocket print)"
    pocket_ask(page, q)
    finish(spark.instance, q, F.verdict())
    replied(page, POCKET)
    unfold(page, POCKET)
    page.locator(f"{POCKET} .ask-details").get_by_text("Full report", exact=True).click()
    expect(page.locator("#rsec-sources")).not_to_have_attribute("open", "")
    page.emulate_media(media="print")
    page.evaluate("window.dispatchEvent(new Event('beforeprint'))")
    assert page.locator("#researchview details.rsection:not([open])").count() == 0
    page.evaluate("window.dispatchEvent(new Event('afterprint'))")
    page.emulate_media(media="screen")
    expect(page.locator("#rsec-sources")).not_to_have_attribute("open", "")
    page.locator("#answerLead .cites a").first.click()
    expect(page.locator("#rsrc-1")).to_be_focused()
    expect(page.locator("#rsrc-1")).to_be_visible()
    assert json.dumps(page.problems) == "[]", page.problems
