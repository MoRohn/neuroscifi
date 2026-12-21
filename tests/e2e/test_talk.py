"""Conversation in a real Chromium under the real CSP (RELATIONAL; console/server.py _talked, pocket/server.py
research_submit, presence/web/talk-card.mjs), with a STAND-IN answer model (`TalkModel`: tests/inference/fake_openai.py
on a free loopback port, answering from a fixed table); never the live model and never the owner's individual:
- the console's ask box: a reply to ordinary talk is said in the answer place as text with its label, "Look it up" and
  "Forget this"; it answers with web access off; a question for research still goes to research; "Look it up" queues
  the question the reply offered; "Forget this" asks first, then forgets the exchange;
- How we talk on Privacy and web: the switches, a choice, "Not right", Start over and Forget our conversations (each
  forget asked first), by keyboard;
- Pocket: the same reply in its ask box and its own card under Your machine, a family's own switch, the owner's off
  held there;
- at 390 px wide in light and dark: nothing wider than the window, grayscale only (hue only on a warning or the danger
  button), and no console error."""
from contextlib import closing
import json
from pathlib import Path
import re
import sys

import pytest
from playwright.sync_api import expect

import nav
from conftest import pair
from test_console_uat import Uat, go
from test_pocket_research_e2e import Spark
from neuroscifi.dialogue import config as dconfig, store as dstore
from neuroscifi.inference import config as iconfig
from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "inference"))
from fake_openai import FakeOpenAI  # noqa: E402

LABEL = "Conversation; nothing was looked up"
# The stand-in's replies, by what the person said (lower case, without the final punctuation); invented and neutral.
GREETING = "good evening"
REPLIES = {
    GREETING: "Good evening. It is quiet here; what is on your mind?",
    "the old stone bridge in town looks ancient": (
        "It does. Old stone bridges often outlast the roads around them. I am not sure how old "
        "that one is; I can look it up if you like.\n[[look up: How old is the old stone bridge in town?]]"),
    "thanks, that helps": "Glad it helps.",
}
OFFERED = "How old is the old stone bridge in town?"
DEFAULT = "I am listening."


def reply_for(body):
    """The stand-in's answer to one request: every message reads as casual talk, a reply comes from REPLIES, and the
    check of a claim finds none."""
    schema = ((body.get("response_format") or {}).get("json_schema") or {}).get("name")
    if schema == "nsf_dialogue_read":
        return {"content": json.dumps({"r": "casual few"})}
    if schema in ("nsf_dialogue_judge", "nsf_dialogue_answer"):
        verdict = {"claim": "", "working": "", "right": "none"}
        return {"content": json.dumps(verdict | ({"made_in": "LAST"} if schema == "nsf_dialogue_judge" else {}))}
    said = next(m["content"] for m in reversed(body["messages"]) if m["role"] == "user")
    return {"content": REPLIES.get(said.strip().rstrip(".!?").lower(), DEFAULT)}


class Replies(list):
    """FakeOpenAI pops a reply per request after recording it: compute it from that request."""

    def __init__(self, fake):
        super().__init__()
        self.fake = fake

    def __bool__(self):
        return True

    def pop(self, index=-1):
        return reply_for(self.fake.all_requests[-1])


class TalkModel:
    """The stand-in answer model, set up as the individual's model the way `nsf llm config` sets one."""

    def __init__(self, folder):
        self.fake = FakeOpenAI(models=("stand-in",))
        self.fake.replies = Replies(self.fake)
        self.fake.start()
        self.key = Path(folder) / "api_key"
        self.key.write_text("test-key\n")
        self.key.chmod(0o600)

    def use(self, path):
        with closing(store.open_existing(path)) as db:
            iconfig.set_config(db, {"base_url": self.fake.url, "key_file": str(self.key), "model": "stand-in",
                                    "max_retries": 0, "read_timeout": 20.0}, 0.0)

    def close(self):
        self.fake.stop()


@pytest.fixture
def model(tmp_path):
    m = TalkModel(tmp_path)
    yield m
    m.close()


def console(tmp_path, model, *, web=True):
    u = Uat(tmp_path, web=web)
    model.use(u.path)
    return u


def turns(path, person=dstore.OWNER):
    with closing(store.open_existing(path)) as db:
        return dstore.turns(db, person)


def tasks(path):
    with closing(store.open_existing(path)) as db:
        return [t["objective"] for t in orchestrator.listing(db)]


# ---- what every picture of it must be ------------------------------------------------------------------------------
# Every painted colour of the conversation's parts is grey (r, g and b within 12 of each other), but on a warning
# (data-tone=warn) or the danger button; a colour drawn at most 10 % opaque is no hue a person sees.
GREYS = r"""(selectors) => {
  const bad = [];
  const hue = (c) => { const m = c.match(/rgba?\(([^)]+)\)/); if (!m) return false;
    const [r, g, b, a = 1] = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return a > 0.1 && Math.max(r, g, b) - Math.min(r, g, b) > 12; };
  for (const sel of selectors) for (const root of document.querySelectorAll(sel)) for (const e of [root, ...root.querySelectorAll('*')]) {
    if (e.closest('[data-tone=warn], .danger') || !e.getClientRects().length) continue;
    const s = getComputedStyle(e);
    for (const p of ['color', 'background-color', 'border-top-color', 'outline-color'])
      if (hue(s[p]) && !(p.startsWith('border') && s.borderTopWidth === '0px') && !(p === 'outline-color' && s.outlineStyle === 'none'))
        bad.push(`${e.tagName.toLowerCase()}${e.id ? '#' + e.id : ''}.${e.className}: ${p} ${s[p]}`);
  }
  return bad;
}"""


def looks_right(page, *selectors):
    assert page.evaluate("() => document.documentElement.scrollWidth <= innerWidth"), "wider than the window"
    assert page.evaluate(GREYS, list(selectors)) == []
    assert page.problems == [], page.problems


# ---- the console's ask box -----------------------------------------------------------------------------------------
def ask(page, text):
    page.locator("#askObjective").fill(text)
    page.locator("#askBtn").click()


def action(page, name):
    return page.locator(f"#askForm .ask-actions [data-action='{name}']")


SIZES = [(1280, 900), (390, 844)]


def said(page, words, reply, line="#askStatus"):
    """The bubble holds the person's words and the reply; the line under them says only that nothing was looked up."""
    expect(page.locator(".ask-you")).to_have_text(words)
    expect(page.locator(".ask-reply")).to_have_text(reply)
    expect(page.locator(line)).to_have_text(LABEL)


def whole(page):
    """The reply is not cut to one line: there is no report that holds the rest of it."""
    reply = page.locator(".ask-reply")
    assert reply.evaluate("(e) => getComputedStyle(e).whiteSpace !== 'nowrap' && e.scrollWidth <= e.clientWidth + 1")


def gone(page, words):
    """A forgotten exchange leaves the bubble too, its fold included."""
    expect(page.locator(".ask-reply")).to_be_hidden()
    assert words not in page.evaluate("() => [...document.querySelectorAll('.ask-turn, .ask-earlier-item')].map((n) => n.textContent).join(' ')")


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", SIZES, ids=["wide", "narrow"])
def test_console_talk_is_answered_in_the_ask_box(tmp_path, model, new_page, theme, size):
    u = console(tmp_path, model)
    try:
        page = new_page(*size, color_scheme=theme)
        page.goto(u.url)
        ask(page, "Good evening!")
        said(page, "Good evening!", REPLIES[GREETING])
        expect(action(page, "look-up")).to_have_count(0)  # N1: no offered search, no action on private words
        expect(action(page, "forget-talk")).to_have_text("Forget this")
        expect(page.locator("#askObjective")).to_have_value("")
        assert tasks(u.path) == [] and [t["said"] for t in turns(u.path)] == ["Good evening!"]
        looks_right(page, "#askForm")
    finally:
        u.close()


def test_console_talks_with_web_access_off_and_research_still_needs_it(tmp_path, model, new_page):
    u = console(tmp_path, model, web=False)
    try:
        page = new_page(1280, 900)
        page.goto(u.url)
        ask(page, "Good evening")
        said(page, "Good evening", REPLIES[GREETING])
        ask(page, "Look up the population of Lisbon")
        expect(page.locator("#askStatus")).to_contain_text("Web access is off")
        assert tasks(u.path) == []
        # the box sends with web access off while conversation can answer; the server's 409 for a question for
        # research is the browser's own log line of that answer, and the line says web access is off, as before
        assert page.problems == ["Failed to load resource: the server responded with a status of 409 (Conflict)"]
    finally:
        u.close()


def test_console_a_question_for_research_goes_to_research(tmp_path, model, new_page):
    u = console(tmp_path, model)
    try:
        page = new_page(1280, 900)
        page.goto(u.url)
        ask(page, "Look up the population of Lisbon")
        expect(page.locator(".ask-you")).to_have_text("Look up the population of Lisbon")
        expect(page.locator("#askForm [data-action='cancel']")).to_be_visible()      # accepted as a task
        expect(page.locator("#askStatus")).not_to_contain_text(LABEL)
        assert tasks(u.path) == ["Look up the population of Lisbon"] and turns(u.path) == []
        assert page.problems == [], page.problems
    finally:
        u.close()


def test_console_look_it_up_and_forget_this(tmp_path, model, new_page):
    u = console(tmp_path, model)
    try:
        page = new_page(1280, 900)
        page.goto(u.url)
        ask(page, "The old stone bridge in town looks ancient.")
        expect(page.locator("#askStatus")).to_have_text(LABEL)
        expect(page.locator(".ask-reply")).to_contain_text("I can look it up if you like.")
        expect(page.locator(".ask-reply")).not_to_contain_text("[[")
        expect(action(page, "look-up")).to_have_text(f"Look up “{OFFERED}”")
        action(page, "look-up").click()
        dialog = page.locator("#confirmDialog")                     # SEC-02: the exact question, shown first
        expect(dialog).to_contain_text(OFFERED)
        page.locator("#confirmOk").click()
        expect(page.locator("#askObjective")).to_have_value(OFFERED)  # in the ask box, to change before it goes
        assert tasks(u.path) == []
        page.locator("#askBtn").click()
        expect(page.locator(".ask-you")).to_have_text(OFFERED)
        expect(page.locator("#askForm [data-action='cancel']")).to_be_visible()
        expect(action(page, "forget-talk")).to_have_count(0)
        assert tasks(u.path) == [OFFERED]
        ask(page, "Thanks, that helps.")
        said(page, "Thanks, that helps.", REPLIES["thanks, that helps"])
        action(page, "forget-talk").focus()
        page.keyboard.press("Enter")                                 # by keyboard
        dialog = page.locator("#confirmDialog")
        expect(dialog).to_be_visible()
        expect(dialog).to_contain_text("Forget this exchange?")
        page.locator("#confirmOk").click()
        expect(page.locator("#askStatus")).to_have_text("Forgotten: that exchange and what was learned from it.")
        gone(page, "Thanks, that helps.")
        assert [t["said"] for t in turns(u.path)] == ["The old stone bridge in town looks ancient."]
        assert page.problems == [], page.problems
    finally:
        u.close()


# ---- How we talk on the console ------------------------------------------------------------------------------------
def card_status(page):
    return page.locator("#talkStatus")


@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", SIZES, ids=["wide", "narrow"])
def test_console_how_we_talk(tmp_path, model, new_page, theme, size):
    u = console(tmp_path, model)
    try:
        page = new_page(*size, color_scheme=theme)
        page.goto(u.url)
        ask(page, "Good evening")
        expect(page.locator("#askStatus")).to_contain_text(LABEL)
        go(page, "privacy")
        card = page.locator("#talkCard")
        expect(card.get_by_role("switch", name="Talk with your Neuro agent")).to_be_checked()
        learn = card.get_by_role("switch", name="Keep signs of how you like to be talked to")
        learn.focus()
        page.keyboard.press("Space")                                 # by keyboard
        expect(card_status(page)).to_have_text("Saved.")
        expect(learn).not_to_be_checked()
        with closing(store.open_existing(u.path)) as db:
            assert dconfig.get(db)["learn"] is False
        card.get_by_text("Choose for yourself").click()
        card.get_by_label("Length").select_option("less")
        expect(card_status(page)).to_have_text("Saved.")
        item = card.locator(".talk-learned li")
        expect(item).to_have_count(1)
        expect(item).to_contain_text("Why: you chose it. Certain.")
        looks_right(page, "#talkCard", "#talkStatus")
        item.get_by_role("button", name=re.compile("^Not right: ")).click()
        expect(card_status(page)).to_contain_text("Switched off: ")
        expect(card.locator(".talk-learned li")).to_have_count(0)
        card.get_by_role("button", name="Start over").click()
        expect(page.locator("#confirmDialog")).to_contain_text("Start over?")
        page.locator("#confirmOk").click()
        expect(card_status(page)).to_have_text("Started over: what was learned is forgotten.")
        card.get_by_role("button", name="Forget our conversations").click()
        expect(page.locator("#confirmDialog")).to_contain_text("Forget our conversations?")
        page.locator("#confirmCancel").click()
        assert len(turns(u.path)) == 1                                # not confirmed: nothing forgotten
        card.get_by_role("button", name="Forget our conversations").click()
        page.locator("#confirmOk").click()
        expect(card_status(page)).to_have_text("Forgotten: our conversations and what was learned from them.")
        gone(page, "Good evening")
        assert REPLIES[GREETING] not in page.locator("#askForm").inner_text()
        assert turns(u.path) == []
        assert page.problems == [], page.problems
    finally:
        u.close()


# ---- Pocket --------------------------------------------------------------------------------------------------------
@pytest.fixture
def spark(tmp_path, model):
    s = Spark(tmp_path, delay=0.0)
    model.use(s.instance)
    yield s
    s.close()


def pocket_ask(page, text):
    page.locator("#objective").fill(text)
    page.locator("#researchsubmit").click()


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_pocket_talk_and_how_we_talk(spark, new_page, theme):
    page = new_page(390, 844, color_scheme=theme)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    pocket_ask(page, "Good evening")
    line = page.locator("#researchmsg")
    said(page, "Good evening", REPLIES[GREETING], "#researchmsg")
    expect(page.locator("#researchform [data-action='look-up']")).to_have_count(0)
    expect(page.locator("#researchform [data-action='forget-talk']")).to_have_text("Forget this")
    with closing(store.connect(spark.instance)) as db:
        assert orchestrator.listing(db) == [] and dstore.turns(db, dstore.OWNER) == []
        family = [p for p in dstore.persons(db) if p != dstore.OWNER]
    assert len(family) == 1                                          # the family's own conversation
    looks_right(page, "#researchform")
    nav.go(page, "spark")
    card = page.locator("#talkcard")
    card.locator("summary").click()
    body = page.locator("#talkbody")
    expect(body.get_by_role("switch", name="Talk with your Neuro agent")).to_be_checked()
    body.get_by_text("Choose for yourself").click()
    body.get_by_label("Length").select_option("less")
    expect(page.locator("#talkmsg")).to_have_text("Saved.")
    expect(body.locator(".talk-learned li")).to_contain_text("Why: you chose it.")
    looks_right(page, "#talkcard")
    talk = body.get_by_role("switch", name="Talk with your Neuro agent")
    talk.focus()
    page.keyboard.press("Space")
    expect(page.locator("#talkmsg")).to_have_text("Saved.")
    with closing(store.connect(spark.instance)) as db:
        assert dconfig.get(db, family[0])["talk"] is False and dconfig.get(db)["talk"] is True
    nav.go(page, "presence")
    pocket_ask(page, "Good evening again")  # N5: turning off conversation never sends a greeting to research
    expect(page.locator(".ask-reply")).to_contain_text("Conversation is switched off in How we talk.")
    expect(line).to_contain_text("nothing was looked up")
    with closing(store.connect(spark.instance)) as db:
        assert orchestrator.listing(db) == []
    pocket_ask(page, "Look up the population of Lisbon")
    expect(line).to_contain_text("Queued")
    assert page.problems == [], page.problems


def test_pocket_the_owner_s_off_holds_for_a_family(spark, new_page):
    with closing(store.connect(spark.instance)) as db:
        dconfig.set_(db, {"talk": False})
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "spark")
    page.locator("#talkcard summary").click()
    talk = page.locator("#talk-talk")
    expect(talk).to_be_disabled()
    expect(talk).not_to_be_checked()
    expect(page.locator("#talk-talk-help")).to_have_text("Switched off on your machine.")
    looks_right(page, "#talkcard")


@pytest.mark.parametrize("size", [(390, 844), (320, 568), (844, 390)], ids=["phone", "small", "sideways"])
def test_pocket_a_longer_reply_is_whole(spark, new_page, size):
    page = new_page(*size)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    pocket_ask(page, "The old stone bridge in town looks ancient.")
    expect(page.locator("#researchmsg")).to_have_text(LABEL)
    whole(page)
    # its end and both actions can be reached: shown, or scrolled to inside the bubble
    for end in (page.locator(".ask-reply"), page.locator("#researchform [data-action='forget-talk']")):
        end.scroll_into_view_if_needed()
        expect(end).to_be_in_viewport()
    pocket_ask(page, "Good evening")
    expect(page.locator(".ask-reply")).to_have_text(REPLIES[GREETING])
    page.locator("#researchform .ask-toggle").click()
    old = page.locator(".ask-earlier-item .ask-earlier-a")
    expect(old).to_contain_text("I can look it up if you like.")
    assert old.evaluate("(e) => getComputedStyle(e).whiteSpace !== 'nowrap' && e.scrollWidth <= e.clientWidth + 1")


def test_pocket_forget_this(spark, new_page):
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    pocket_ask(page, "Good evening")
    expect(page.locator("#researchmsg")).to_contain_text(LABEL)
    page.locator("#researchform [data-action='forget-talk']").click()      # the page's confirm() is accepted
    expect(page.locator("#researchmsg")).to_have_text("Forgotten: that exchange and what was learned from it.")
    gone(page, "Good evening")
    with closing(store.connect(spark.instance)) as db:
        assert db.execute("SELECT count(*) FROM dialogue_turns").fetchone() == (0,)
    assert page.problems == [], page.problems


def test_pocket_forget_our_conversations_empties_the_bubble(spark, new_page):
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")
    for words in ("Good evening", "The old stone bridge in town looks ancient."):
        pocket_ask(page, words)
        expect(page.locator(".ask-you")).to_have_text(words)
        expect(page.locator("#researchmsg")).to_have_text(LABEL)
    nav.go(page, "spark")
    page.locator("#talkcard summary").click()
    page.locator("#talkbody").get_by_role("button", name="Forget our conversations").click()
    expect(page.locator("#researchmsg")).to_have_text("Forgotten: our conversations and what was learned from them.")
    for words in ("Good evening", "stone bridge"):
        gone(page, words)
        assert words not in page.locator("#researchask").inner_text()
    assert page.problems == [], page.problems


def test_pocket_on_the_owner_s_own_device_changes_nothing(spark, new_page):
    """A device the owner marked as their own follows read-only (owner decision P-e): a talk reply offers no "Forget
    this", and How we talk shows everything with nothing to change."""
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    spark.bridge.server.store.own(spark.bridge.server.store.pairings()[0][0])
    nav.go(page, "presence")
    pocket_ask(page, "Good evening")
    said(page, "Good evening", REPLIES[GREETING], "#researchmsg")
    expect(page.locator("#researchform [data-action='look-up']")).to_have_count(0)
    expect(page.locator("#researchform [data-action='forget-talk']")).to_have_count(0)
    nav.go(page, "spark")
    page.locator("#talkcard summary").click()
    body = page.locator("#talkbody")
    expect(body).to_contain_text("Change this on your machine.")
    expect(body.get_by_role("switch", name="Talk with your Neuro agent")).to_be_disabled()
    expect(body.get_by_role("button")).to_have_count(0)
    assert len(turns(spark.instance)) == 1                           # the owner's conversation, kept
    looks_right(page, "#talkcard")


def test_console_reports_length_after_start_over(tmp_path, model, new_page):
    u = console(tmp_path, model)
    try:
        page = new_page(390, 844)
        page.goto(u.url)
        ask(page, "Always keep your answers short.")
        said(page, "Always keep your answers short.", "I'll keep it brief.")
        go(page, "privacy")
        card = page.locator("#talkCard")
        expect(card.locator(".talk-learned li")).to_have_count(1)
        card.get_by_role("button", name="Start over").click()
        page.locator("#confirmOk").click()
        expect(card_status(page)).to_have_text("Started over: what was learned is forgotten.")
        page.goto(u.url)
        prompt = "Do you remember when I asked for shorter replies?"
        ask(page, prompt)
        said(page, prompt, "I have no active instruction about reply length.")
        whole(page)
        assert not tasks(u.path)
    finally:
        u.close()
