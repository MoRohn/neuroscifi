"""Research from Pocket in a real Chromium (ADR-028): pair, submit, follow stages while the Spark's worker runs
offline (FixtureWeb + CorpusProvider), read the cited report, save it in the encrypted vault and reread it offline;
a linked tablet continues the same task; axe on phone and tablet."""
from contextlib import closing
import json
import re
import threading
import time

import pytest
from playwright.sync_api import expect

import nav
from conftest import AXE, NO_WEBKIT_NOTIFICATIONS, SHOTS, Bridge, clear_kept_pairing, paced, pair
from neuroscifi.instance import store
from neuroscifi.webcortex import orchestrator, scheduler, state
from neuroscifi.webcortex.fixtureweb import FixtureWeb
from neuroscifi.webcortex.providers.corpus import CorpusProvider

QUESTION = "What is the latest version of the Zephyr compiler?"
PASS = "correct horse battery"
PAGES = {
    ("news-one.example", "/zephyr"): ("Zephyr compiler 4.2 released", "2026-11-18T10:00:00Z",
                                      "The Zephyr compiler version 4.2.0 was released on 17 November 2026 by the "
                                      "Zephyr project team."),
    ("tech-two.example", "/news/zephyr-42"): ("Zephyr 4.2 is out", "2026-11-19T09:00:00Z",
                                              "The Zephyr compiler version 4.2.0 was released on 17 November 2026 "
                                              "after a long beta."),
    ("blog-three.example", "/zephyr-review"): ("Hands on with the Zephyr compiler", "2026-11-20T09:00:00Z",
                                               "We tested the Zephyr compiler version 4.2.0 released on 17 November "
                                               "2026 on three boards."),
}


class Spark:
    """The e2e bridge plus an individual with Pocket research on, and an offline public web for its worker.
    `delay`: seconds a page read takes when pages are read one after the other; the reading stage lasts that for
    each page whatever the read-ahead window is (conftest.paced)."""

    def __init__(self, folder, delay):
        delay = paced(delay, len(PAGES))
        self.bridge = Bridge(folder)
        self.url = self.bridge.url
        self.instance = folder / "individual.sqlite"
        with closing(store.create(self.instance, time.time())) as db:
            state.set_config(db, {"enabled": True, "pocket_research": True, "min_domain_interval": 0.0}, time.time())
        self.bridge.server.instance_db = str(self.instance)
        self.web = FixtureWeb().start()
        for (host, path), (title, date, text) in PAGES.items():
            self.web.add(host, path, f"<html><head><title>{title}</title><meta property='article:published_time' "
                                     f"content='{date}'></head><body><article><h1>{title}</h1><p>{text}</p>"
                                     f"<p>The release adds faster builds.</p></article></body></html>", delay=delay)
        self.corpus = CorpusProvider([{"url": f"http://{h}{p}", "title": t, "snippet": x[:160]}
                                      for (h, p), (t, _, x) in PAGES.items()])
        self.worker = None

    def fulfill_signed(self, route, body: dict, status=200):
        """Answer `route` with `body` as this Spark would: signed with its key for that request's nonce (ADR-042
        draft). Lets a test shape a reply without being the tampering that Pocket refuses."""
        from neuroscifi.webcortex import signing
        raw = json.dumps(body).encode()
        path = "/" + route.request.url.split("/", 3)[3]
        message = signing.canonical_response(status, path, route.request.headers.get("x-nsf-nonce", ""), raw)
        key = signing.SparkKey.load_or_create(signing.key_path(self.instance))
        route.fulfill(status=status, content_type="application/json", body=raw,
                      headers={"X-NSF-Spark-Signature": signing.b64(key.sign(message))})

    def work(self, background=False):
        run = lambda: scheduler.work(self.instance, once=True, fixture=self.web, providers=[self.corpus])  # noqa: E731
        if not background:
            return run()
        self.worker = threading.Thread(target=run, daemon=True)
        self.worker.start()

    def close(self):
        if self.worker:
            self.worker.join(60)
        self.web.stop()
        self.bridge.close()


@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=0.0)
    yield s
    s.close()


@pytest.fixture
def slow_spark(tmp_path):
    s = Spark(tmp_path, delay=2.0)   # the three page reads take 6 s together, so the phone sees the stages go by
    yield s
    s.close()


def posts(page):
    seen = []
    page.on("request", lambda r: seen.append((r.url.rsplit("/", 1)[-1], r.post_data)) if r.method == "POST" else None)
    return seen


def ask(page, text=QUESTION):
    nav.go(page, "research")         # its menu entry shows once the Spark allows research (package 3C)
    page.locator("#objective").fill(text)
    # the ask box counts from 80 % of a limit on (ASK-A D5); far below it, nothing
    expect(page.locator("#objectivecount")).to_have_text("")
    page.locator("#researchsubmit").click()
    expect(page.locator("#researchmsg")).to_contain_text("Queued on your machine")
    # the card no longer opens by itself after a Send (ADR-149, decision 5): the list's Open opens it, as a person does
    open_ = page.get_by_role("button", name="Open: " + text)
    expect(open_).to_be_visible()
    expect(page.locator("#researchview")).to_be_hidden()
    open_.click()
    expect(page.locator("#researchview h3")).to_have_text(text)


def refresh(page):
    """Refresh history (on Your machine since package 3C), then back to Research, where the list and reports are."""
    nav.show(page, "#refresh")
    page.locator("#refresh").click()
    nav.go(page, "research")


def unlock(page):
    nav.show(page, "#pass")
    page.locator("summary", has_text="Keep episodes on this device").click()
    page.locator("#pass").fill(PASS)
    page.locator("#unlock").click()
    expect(page.locator("#vaultstatus")).to_have_text("Vault unlocked")


def test_research_journey_with_offline_copy(slow_spark, new_page):
    page = new_page()
    sent = posts(page)
    page.goto(slow_spark.url)
    expect(page.locator("#research")).to_be_hidden()
    expect(page.locator("#offlinestate")).to_have_text("Offline shell ready")
    assert not sent, "nothing leaves before pairing"
    pair(page)
    nav.go(page, "research")         # its menu entry shows once the Spark allows research (package 3C)
    # no More and no Dictate button anywhere (ASK-ANSWERS: Dictate folds into the microphone icon); this Spark offers
    # voice, so the icon is voice mode's
    expect(page.locator("#askvoice button")).to_have_accessible_name("Talk")
    expect(page.locator("#dictate, #askmorebtn, .ask-more")).to_have_count(0)
    expect(page.locator("#researchsubmit")).to_be_disabled()
    # LIVING S1: the stage is the ask box thread's; its status region (#researchsay) says each change, except a running
    # stage of the task the entity leads with, which the entity's own live region says (ask.mjs entitySays, fix round
    # M3). Since V1 P-c Pocket polls Presence fast after a send, so the entity usually leads by the time reading starts:
    # both regions are heard, in the order they speak
    page.evaluate("""() => { window.stages = []; window.said = [];
        const watch = (s, who) => new MutationObserver(() => { const t = s.textContent;
            if (who === 'box' && window.stages.at(-1) !== t) window.stages.push(t);
            if (t && window.said.at(-1)?.[1] !== t) window.said.push([who, t]); })
          .observe(s, {subtree: true, childList: true, characterData: true});
        watch(document.getElementById('researchsay'), 'box');
        watch(document.querySelector('.nsf-presence > p.pc-vh[aria-live="polite"]'), 'entity'); }""")
    ask(page)
    expect(page.locator("#researchmsg")).to_contain_text("Queued")
    slow_spark.work(background=True)
    expect(page.locator("#researchmsg")).to_contain_text("Completed", timeout=45_000)
    expect(page.locator("#researchsay")).to_have_text("Completed")
    stages, said = page.evaluate("window.stages"), page.evaluate("window.said")
    assert stages[-1] == "Completed", stages
    reading = next((i for i, (_, t) in enumerate(said) if t.startswith("Reading")), None)
    assert reading is not None and reading < said.index(["box", "Completed"]), said
    # The report: quoted answer with [n] citations, dated sources with Live badges, http(s) links only.
    quote = page.locator("#researchview blockquote").first
    expect(quote).to_contain_text("4.2.0")
    expect(quote.locator(".cites a").first).to_have_text("[1]")
    expect(page.locator(".rsources li")).to_have_count(3)
    expect(page.locator(".rsources .badge").first).to_have_text("Live")
    expect(page.locator(".rsources li").first).to_contain_text("Published")
    for link in page.locator(".rsources a").all():
        assert link.get_attribute("rel") == "noopener noreferrer"
        assert link.get_attribute("href").startswith("http://")
    expect(page.locator("#researchlist")).to_contain_text("Completed")
    # Saving needs the vault; nothing is stored in plaintext.
    page.get_by_role("button", name="Save for offline").click()
    expect(page.locator("#researchmsg")).to_contain_text("Open your device vault first")
    assert page.evaluate("Object.keys(localStorage)") == []
    unlock(page)
    nav.go(page, "research")         # the vault is on Memory; the report on Research
    page.get_by_role("button", name="Save for offline").click()
    expect(page.locator("#researchmsg")).to_have_text("Saved in your encrypted vault for 24 hours.")
    expect(page.locator("#researchsaved li")).to_have_count(1)
    vault = page.evaluate("localStorage.getItem('neuroscifi.field.v1')")
    assert "4.2.0" not in vault and "Zephyr" not in vault, "the saved report is encrypted"
    submitted = [json.loads(raw) for route, raw in sent if route == "research_submit"]
    assert [{k: v for k, v in s.items() if k != "request"} for s in submitted] == [{"objective": QUESTION}]
    assert all(re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", s["request"])
               for s in submitted), "the question's outbox key (a UUID v4 made on the device) and nothing else"
    assert {route for route, _ in sent if route.startswith("research_")} == {   # session: who drives it (status)
        "research_list", "research_submit", "research_get", "research_session",
        "research_resume"}          # V1 P-b: the one continuation offered on load (a read; it starts nothing)
    assert all(json.loads(raw)["action"] == "status" for route, raw in sent if route == "research_session")
    # Offline: cold reopen from the service worker, unlock the vault, read the saved finding. This browser cleared the
    # pairing it kept (Day 1 O-3), so the reopened Pocket is not paired.
    clear_kept_pairing(page)
    page.context.set_offline(True)
    page.reload()
    expect(page.locator("#research")).to_be_hidden()
    unlock(page)
    nav.go(page, "research")         # allowed again: a saved copy is on this device
    expect(page.locator("#research")).to_be_visible()
    expect(page.locator("#researchform")).to_be_hidden()
    page.get_by_role("button", name="View saved: " + QUESTION).click()
    expect(page.locator("#researchbody .rsaved")).to_have_text("Saved copy · Completed")
    expect(page.locator("#researchview blockquote").first).to_contain_text("4.2.0")
    expect(page.locator(".rsources li")).to_have_count(3)
    # fix round 2 of ASK-B, W4: not paired on this reload, with findings saved here: Your machine says so, visibly
    nav.go(page, "spark")
    expect(page.locator("#researchhelp")).to_be_visible()
    expect(page.locator("#researchhelp")).to_have_text("Saved findings on this device. Pair with your machine to ask new questions.")
    nav.show(page, "#lock")
    page.locator("#lock").click()
    expect(page.locator("#research")).to_be_hidden()
    page.evaluate("location.hash = '#research'")     # locked again: Research is no longer open to this device
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    expect(page.locator("#research")).to_be_hidden()
    page.context.set_offline(False)
    assert not page.problems, page.problems


def test_tablet_continues_phone_research_and_polling_stops_when_hidden(spark, new_page):
    phone, tablet, stranger = new_page(390, 844), new_page(1024, 768), new_page()
    phone.goto(spark.url)
    pair(phone)
    phone.locator("#linkdevice").click()
    expect(phone.locator("#handoff")).to_contain_text("Enter on your other device")
    code = phone.locator("#handoff").inner_text().rsplit(": ", 1)[1].strip()
    ask(phone)
    tablet.clock.install()
    sent = posts(tablet)
    tablet.goto(spark.url)
    pair(tablet, code)
    nav.go(tablet, "research")
    expect(tablet.locator("#researchlist li")).to_have_count(1)
    expect(tablet.locator("#researchlist")).to_contain_text(QUESTION)
    expect(tablet.locator("#researchlist")).to_contain_text("Queued")
    gets = lambda: sum(1 for route, _ in sent if route == "research_get")  # noqa: E731
    tablet.clock.run_for(3100)
    deadline = time.monotonic() + 5
    while not gets() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert gets() >= 1, "an active task is polled every 3 s"
    tablet.clock.run_for(3100)
    expect(tablet.locator("#researchlist")).to_contain_text("Queued")
    tablet.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,value:true});
        document.dispatchEvent(new Event('visibilitychange')); }""")
    before = gets()
    tablet.clock.run_for(15000)
    assert gets() == before, "a hidden page stops polling"
    tablet.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,value:false});
        document.dispatchEvent(new Event('visibilitychange')); }""")
    tablet.get_by_role("button", name="Open: " + QUESTION).click()
    tablet.get_by_role("button", name="Cancel research").click()     # the thread's Cancel (LIVING S1: the only one)
    expect(tablet.locator("#researchmsg")).to_have_text("Research cancelled.")
    expect(tablet.locator("#researchlist")).to_contain_text("Cancelled")
    refresh(phone)
    expect(phone.locator("#researchlist")).to_contain_text("Cancelled")
    # An unrelated pairing sees nothing; the owner (console/CLI) sees the task.
    spark.bridge.invite("other-code")
    stranger.goto(spark.url)
    pair(stranger, "other-code")
    expect(stranger.locator("#researchlist")).to_contain_text("No questions from your devices yet.")
    with closing(store.connect(spark.instance)) as db:
        assert [(t["objective"], t["status"], t["origin"]) for t in orchestrator.listing(db)] == [
            (QUESTION, "cancelled", "pocket")]
    assert not phone.problems and not tablet.problems and not stranger.problems


def test_a_linked_devices_question_appears_without_pressing_anything(spark, new_page):
    """R6 setup (f): the tablet needed "Refresh history" (in the Your machine card) to see the phone's question. The
    Research list now refreshes itself every 10 s while visible (never while hidden), and has its own Refresh."""
    phone, tablet = new_page(390, 844), new_page(1024, 768)
    phone.goto(spark.url)
    pair(phone)
    phone.locator("#linkdevice").click()
    expect(phone.locator("#handoff")).to_contain_text("Enter on your other device")
    code = phone.locator("#handoff").inner_text().rsplit(": ", 1)[1].strip()
    tablet.clock.install()
    sent = posts(tablet)
    tablet.goto(spark.url)
    pair(tablet, code)
    nav.go(tablet, "research")
    expect(tablet.locator("#researchlist")).to_contain_text("No questions from your devices yet.")
    expect(tablet.locator("#researchtasks").get_by_role("button", name="Refresh questions")).to_be_visible()
    ask(phone)
    lists = lambda: sum(1 for route, _ in sent if route == "research_list")  # noqa: E731
    before = lists()
    tablet.clock.run_for(10_500)
    expect(tablet.locator("#researchlist")).to_contain_text(QUESTION)
    assert lists() > before
    tablet.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,value:true});
        document.dispatchEvent(new Event('visibilitychange')); }""")
    hidden = lists()
    tablet.clock.run_for(60_000)
    assert lists() == hidden, "a hidden page checks nothing"
    assert not phone.problems and not tablet.problems


def test_pocket_says_when_the_spark_has_no_research_worker(spark, new_page):
    """R6 setup (h): without a worker a question stayed "Queued" with no reason given."""
    from neuroscifi.webcortex import scheduler, services
    page = new_page()
    page.goto(spark.url)
    pair(page)
    ask(page)
    expect(page.locator("#researchmsg")).to_contain_text("your machine has no research worker running")
    # LIVING S1: the stage line is gone; the thread's sentence says it, in the warning tone
    expect(page.locator("#researchmsg")).to_have_attribute("data-tone", "warn")
    expect(page.locator("#researchworker")).to_contain_text("Your machine has no research worker running")
    scheduler._beat(str(spark.instance), services.holder_id())          # a worker starts
    page.get_by_role("button", name="Refresh questions").click()
    expect(page.locator("#researchworker")).to_be_hidden()
    expect(page.locator("#researchlist")).to_contain_text("Queued · waiting for your machine's research worker")
    assert not page.problems


def test_dictation_fills_the_field_and_never_submits(spark, new_page):
    page = new_page(routed=True)
    page.route("**/api/voice_status", lambda r: r.fulfill(status=200, content_type="application/json",
                                                         body=json.dumps({"voice": False})))   # no voice: dictation
    page.add_init_script("""(() => {
        class FakeRecognition { constructor(){ this.processLocally = false; }
          static async available(o){ return o.processLocally && o.langs.join() === 'en-US' ? 'available' : 'unavailable'; }
          start(){ setTimeout(() => { const alt = [{transcript: 'Zephyr compiler release notes'}]; alt.isFinal = true;
            this.onresult && this.onresult({results: [alt]}); this.onend && this.onend(); }, 50); }
          abort(){} }
        FakeRecognition.prototype.processLocally = false;
        window.SpeechRecognition = FakeRecognition; })()""")
    sent = posts(page)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "presence")         # the ask box is on Presence and Research (3C)
    # Dictate is the microphone icon's where this Spark offers no voice and the phone dictates (ASK-ANSWERS)
    expect(page.locator("#dictate, #askmorebtn, .ask-more")).to_have_count(0)
    mic = page.locator("#askvoice button")
    expect(mic).to_have_accessible_name("Dictate")
    mic.click()
    expect(page.locator("#objective")).to_have_value("Zephyr compiler release notes")
    expect(mic).to_have_accessible_name("Dictate")   # it heard one question and stopped by itself
    expect(page.locator("#objective")).to_be_focused()
    expect(page.locator("#researchmsg")).to_contain_text("send it yourself")
    page.wait_for_timeout(300)
    assert not [r for r, _ in sent if r == "research_submit"], "dictation never submits"


@pytest.mark.parametrize("size", [(1024, 768), (390, 844)], ids=["tablet", "phone"])
def test_research_layout_and_accessibility(spark, new_page, size):
    page = new_page(*size, bypass_csp=True)  # only so axe can be injected; app CSP is asserted in the journey test
    page.goto(spark.url)
    pair(page)
    ask(page)
    spark.work()
    refresh(page)
    expect(page.locator("#researchlist")).to_contain_text("Completed")
    page.get_by_role("button", name="Open: " + QUESTION).click()
    expect(page.locator(".rsources li")).to_have_count(3)
    unlock(page)
    nav.go(page, "research")
    page.get_by_role("button", name="Save for offline").click()
    expect(page.locator("#researchsaved li")).to_have_count(1)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    for sel in ("#research button", "#research select"):
        for box in (b.bounding_box() for b in page.locator(sel).all() if b.is_visible()):
            assert box["height"] >= 43.5, (sel, box)
    SHOTS.mkdir(exist_ok=True)
    page.locator("#research").screenshot(path=str(SHOTS / f"pocket-research-{'tablet' if size[0] > 800 else 'phone'}.png"))
    page.add_script_tag(path=str(AXE))
    found = page.evaluate("""axe.run(document,{resultTypes:['violations']}).then(r =>
        r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' '))})))""")
    assert [v for v in found if v["impact"] in ("serious", "critical")] == []


CLAIM = "Is it true that the Zephyr compiler version 4.2.0 was released on 17 November 2026?"
SPEECH = """(() => {
    window.spoken = []; window.voices = [{name: 'Remote', lang: 'en-US', localService: false},
                                         {name: 'Local', lang: 'en-US', localService: true}];
    window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    Object.defineProperty(window, 'speechSynthesis', {configurable: true, value: {
        getVoices: () => window.voices, addEventListener() {}, cancel() {},
        speak(u) { window.spoken.push({text: u.text, voice: u.voice && u.voice.name});
                   setTimeout(() => u.onend && u.onend(), 300); }}}); })()"""


def test_shared_link_prefills_the_question_and_never_submits(spark, new_page):
    page = new_page()
    sent = posts(page)
    page.goto(spark.url + "?share_url=https://example.org/a&share_text=x")
    expect(page).to_have_url(spark.url)   # the shared link leaves the address bar and history at once
    expect(page.locator("#researchnote")).to_be_visible()   # on Presence, where the ask box stands (it cannot send yet)
    nav.go(page, "research")
    expect(page.locator("#research")).to_be_visible()
    expect(page.locator("#researchform")).to_be_hidden()
    expect(page.locator("#researchhelp")).to_have_text(        # fix round 1 of ASK-B, B4: "your Spark"
        "Pair with your machine to summarize the shared link. Nothing is sent before you send it yourself.")
    expect(page.locator("#researchnote")).to_have_text("Shared link ready. Review the question, then send it yourself.")
    # fix round 2 of ASK-B, W4: where a person reads it: on Your machine, where pairing is
    nav.go(page, "spark")
    expect(page.locator("#researchhelp")).to_be_visible()
    expect(page.locator("#researchhelp")).to_have_text(
        "Pair with your machine to summarize the shared link. Nothing is sent before you send it yourself.")
    assert not sent, "nothing leaves before pairing"
    pair(page)
    expect(page.locator("html[data-view='presence']")).to_have_count(1)   # the question waits in the composer
    expect(page.locator("#researchform")).to_be_visible()
    expect(page.locator("#objective")).to_have_value("Summarize: https://example.org/a")
    expect(page.locator("#objective")).to_be_focused()
    expect(page.locator("#researchsubmit")).to_be_enabled()
    SHOTS.mkdir(exist_ok=True)
    page.screenshot(path=str(SHOTS / "pocket-research-share.png"))
    page.wait_for_timeout(500)
    assert not [r for r, _ in sent if r == "research_submit"], "a shared link is never submitted for the owner"
    # Android puts the link in the text; anything but an http(s) link, or one too long, prefills nothing.
    for query, value, note in (
            ("?share_text=Worth+a+read+https://example.org/b", "Summarize: https://example.org/b", "Shared link ready"),
            ("?share_url=javascript:alert(1)&share_text=hello", "", "http or https"),
            ("?share_url=https://user:secret@example.org/c", "", "http or https"),
            ("?share_url=https://example.org/" + "a" * 290, "", "too long")):
        page.goto(spark.url + query)
        expect(page.locator("#objective")).to_have_value(value)
        expect(page.locator("#researchnote")).to_contain_text(note)   # a reload: the pairing is not restored, so the page says it
        expect(page).to_have_url(spark.url)
    assert not [r for r, _ in sent if r == "research_submit"]
    assert not page.problems, page.problems


def test_claim_verdict_confidence_and_read_aloud(spark, new_page):
    page = new_page(bypass_csp=True)  # only so axe can be injected
    page.add_init_script(SPEECH)
    page.goto(spark.url)
    pair(page)
    ask(page, CLAIM)
    spark.work()
    refresh(page)
    expect(page.locator("#researchlist")).to_contain_text("Completed")
    page.get_by_role("button", name="Open: " + CLAIM).click()
    expect(page.locator(".rverdict")).to_have_text(re.compile(r"^Supported · \d{1,3}% confidence$"))
    expect(page.locator(".rclaim")).to_contain_text("Claim checked: the Zephyr compiler version 4.2.0")
    expect(page.locator("#researchview blockquote .rconf").first).to_have_text(
        re.compile(r"^(Corroborated|Single source|Contested)( · \d{1,3}% confidence)?$"))
    quotes = page.locator("#researchview blockquote").count()
    assert quotes >= 1
    # Read aloud: quoted sentences and "Source n" only, with the on-device voice; never the remote one.
    page.get_by_role("button", name="Read aloud").click()
    expect(page.locator("#readaloud")).to_have_text("Stop reading")
    expect(page.locator("#researchmsg")).to_contain_text("on-device voice")
    expect(page.locator("#readaloud")).to_have_text("Read aloud", timeout=15_000)
    spoken = page.evaluate("window.spoken")
    assert len(spoken) == quotes and {s["voice"] for s in spoken} == {"Local"}
    assert all("4.2.0" in s["text"] and re.search(r"Source \d+\.$", s["text"]) for s in spoken), spoken
    assert not any("http" in s["text"] or ".example" in s["text"] for s in spoken)
    SHOTS.mkdir(exist_ok=True)
    page.locator("#researchview").screenshot(path=str(SHOTS / "pocket-research-verdict.png"))
    page.evaluate("window.voices = [window.voices[0]]")   # only a network voice left
    page.get_by_role("button", name="Read aloud").click()
    expect(page.locator("#researchmsg")).to_have_text("No on-device voice is available, so nothing was read aloud.")
    assert len(page.evaluate("window.spoken")) == quotes
    page.add_script_tag(path=str(AXE))
    found = page.evaluate("""axe.run(document,{resultTypes:['violations']}).then(r =>
        r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' '))})))""")
    assert [v for v in found if v["impact"] in ("serious", "critical")] == []


def test_model_written_answer_with_its_label_and_rules_note(spark, new_page):
    """R6 D8: Pocket showed only the extractive answer while its Limitations said "Model-written answer ... passed".
    It now shows the model-written answer first, with who wrote it, its citations and the rules note, and labels the
    quoted answer "Extractive summary (quoted evidence)", as the console does."""
    page = new_page()
    page.goto(spark.url)
    pair(page)
    ask(page)
    spark.work()
    note = "NeuroSciFi note: this answer is about the Zephyr compiler; another Zephyr was read, not cited."
    sentence = "The Zephyr compiler version 4.2.0 was released on 17 November 2026."
    with closing(store.connect(spark.instance)) as db:
        task_id, raw = db.execute("SELECT id, result FROM web_tasks").fetchone()
        result = json.loads(raw)
        result["generated_by"] = "model:test-model"
        result["reasoning"] = {"generated_by": "model:test-model", "status": "model", "label": "x",
                               "answer": [{"text": sentence, "citations": [1, 2], "claims": ["C1"],
                                           "states": {"C1": "corroborated"}, "hedged": False}],
                               "rejected": [], "gaps": [], "note": {"text": note, "by": "rules"}}
        result["limitations"].append("Model-written answer (model:test-model): 1 sentence(s) passed the citation and "
                                     "claim-state guard, 0 rejected")
        db.execute("UPDATE web_tasks SET result=? WHERE id=?", (json.dumps(result), task_id))
        db.commit()
    refresh(page)
    expect(page.locator("#researchlist")).to_contain_text("Completed")
    page.get_by_role("button", name="Open: " + QUESTION).click()
    expect(page.locator("#rmodellabel")).to_contain_text("Model-written summary")
    expect(page.locator("#rmodellabel")).to_contain_text("Written by test-model from the collected evidence.")
    expect(page.locator("#rmodelanswer li")).to_have_count(1)
    expect(page.locator("#rmodelanswer li").first).to_contain_text(sentence)
    expect(page.locator("#rmodelanswer li .cites a")).to_have_text(["[1]", "[2]"])
    expect(page.locator("#rmodelanswer li small")).to_have_text("Corroborated")
    expect(page.locator("#researchview .rnote")).to_have_text(note)
    expect(page.locator("#researchview h4", has_text="Extractive summary (quoted evidence)")).to_be_visible()
    headings = page.locator("#researchview h4").all_inner_texts()
    assert headings.index("Answer") < headings.index("Extractive summary (quoted evidence)"), headings
    assert not page.problems


NOTIFY = """(() => {
    window.shown = []; window.asked = 0;
    ServiceWorkerRegistration.prototype.showNotification = function (title, options) {
        window.shown.push({title, body: options.body, tag: options.tag}); return Promise.resolve(); };
    const focus = Document.prototype.hasFocus;
    Document.prototype.hasFocus = function () { return window.unfocused ? false : focus.call(this); };
    const ask = Notification.requestPermission;
    Notification.requestPermission = function () { window.asked++; return window.deny ? Promise.resolve('denied')
        : ask.call(Notification); }; })()"""


@pytest.mark.chromium_only(NO_WEBKIT_NOTIFICATIONS)
def test_notifications_are_opt_in_and_only_from_the_open_page(spark, new_page):
    page = new_page()
    page.context.grant_permissions(["notifications"], origin=spark.url.rstrip("/"))
    page.add_init_script(NOTIFY)
    page.goto(spark.url)
    expect(page.locator("#offlinestate")).to_have_text("Offline shell ready")
    pair(page)
    nav.go(page, "spark")                                       # the notices are on Your machine, its settings page
    expect(page.locator("#notifyswitch")).not_to_be_checked()   # off by default
    page.locator("#notifyswitch").check()
    expect(page.locator("#researchnote")).to_have_text("Notifications on for this visit while Pocket stays open.")
    ask(page)
    page.evaluate("window.unfocused = true")   # Pocket visible beside another window
    spark.work()
    deadline = time.monotonic() + 15   # wait_for_function would need eval, which the app CSP forbids
    while not page.evaluate("window.shown.length") and time.monotonic() < deadline:
        page.wait_for_timeout(100)
    shown = page.evaluate("window.shown")
    assert len(shown) == 1 and shown[0]["title"] == "Pocket research finished"
    assert shown[0]["body"] == "Completed. Open Pocket to read it.", "no question text on a lock screen"
    assert page.evaluate("window.asked") == 0, "already granted: no prompt"
    expect(page.locator("#researchmsg")).to_contain_text("Completed")
    # Denied: the switch stays off and explains; the prompt is asked only from the switch.
    other = new_page()
    other.add_init_script(NOTIFY + """;window.deny = true;   // not yet decided; the owner declines the prompt
        Object.defineProperty(Notification, 'permission', {configurable: true, get: () => 'default'});""")
    spark.bridge.invite("other-code")
    other.goto(spark.url)
    pair(other, "other-code")
    assert other.evaluate("window.asked") == 0, "never prompted on load or pairing"
    nav.go(other, "spark")
    other.locator("#notifyswitch").click()
    expect(other.locator("#researchnote")).to_have_text("Notifications are blocked for this site in your browser settings.")
    expect(other.locator("#notifyswitch")).not_to_be_checked()
    assert other.evaluate("window.asked") == 1
    assert not page.problems and not other.problems


def test_finished_while_away_summary(spark, new_page):
    page = new_page()
    page.goto(spark.url)
    pair(page)
    ask(page)
    page.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,value:true});
        document.dispatchEvent(new Event('visibilitychange')); }""")
    spark.work()
    page.evaluate("""() => { Object.defineProperty(document,'hidden',{configurable:true,value:false});
        document.dispatchEvent(new Event('visibilitychange')); }""")
    expect(page.locator("#researchmsg")).to_have_text(f"Finished while you were away: “{QUESTION}” (Completed).")
    expect(page.locator("#researchlist")).to_contain_text("Completed")
    assert not page.problems, page.problems


def test_foreground_answer_delivery(spark, new_page):
    """Measure through a visible cited answer, not merely the worker's completion."""
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    start = time.monotonic()
    ask(page)
    queued = time.monotonic()
    spark.work()
    complete = time.monotonic()
    quote = page.locator("#researchview blockquote").first
    expect(quote).to_be_visible()
    expect(quote).to_contain_text("4.2.0")
    expect(quote.locator(".cites a").first).to_have_text("[1]")
    print("Pocket seconds", dict(open=queued-start, worker=complete-queued, delivery=time.monotonic()-complete,
                                  total=time.monotonic()-start))


@pytest.mark.live
def test_unseen_public_answer_on_pocket(spark, new_page):
    """No seeded data, no mock engine, temporary pair, independent fresh record after the visible answer."""
    import os
    import urllib.request
    if os.environ.get("NSF_LIVE") != "1":
        pytest.skip("requires public network access")
    from neuroscifi.webcortex import services
    question = "What is the latest version of rich on PyPI?"
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    nav.go(page, "research")
    page.locator("#objective").fill(question)
    with closing(store.connect(spark.instance)) as db:
        state.set_config(db, {"daily_provider_queries": {"brave": 0}}, time.time())
        assert not orchestrator.listing(db)
        start = time.monotonic()
        page.locator("#researchsubmit").click()
        open_button = page.get_by_role("button", name="Open: " + question)
        expect(open_button).to_be_visible()
        open_button.click()
        tasks = orchestrator.listing(db)
        assert len(tasks) == 1
        queued = time.monotonic()
        with closing(services.build(db, spark.instance)) as svc:
            done = orchestrator.run(db, tasks[0]["id"], svc)
        completed = time.monotonic()
        item = page.locator("#researchview p").filter(has_text="PyPI reports rich latest version").first
        expect(item).to_be_visible()
        expect(item.locator(".cites a").first).to_have_text("[1]")
        visible = time.monotonic()
        with urllib.request.urlopen("https://pypi.org/pypi/rich/json", timeout=8) as response:
            expected = json.load(response)["info"]["version"]
        assert "latest version " + expected + " " in item.inner_text()
        assert done["result"]["live"] and done["result"]["sources"][0]["url"].rstrip("/") == "https://pypi.org/project/rich"
        print("Pocket live", dict(verified=expected, open=queued-start, worker=completed-queued,
                                  delivery=visible-completed, total=visible-start, requests=done["usage"]["requests"]))


def test_pocket_live_scheduler_sample(spark, new_page):
    """Fresh family, ten different questions, the normal queue and signed client. Public network opt-in."""
    import os
    import urllib.request
    if os.environ.get("NSF_LIVE") != "1":
        pytest.skip("requires public registry access")
    packages = "pillow scipy werkzeug starlette markupsafe uvicorn black boto3 pluggy sqlalchemy".split()
    stop = threading.Event()
    spark.worker = threading.Thread(target=scheduler.work, args=(spark.instance,), kwargs={"stop": stop, "idle": False})
    page = new_page(390, 844)
    page.goto(spark.url)
    pair(page)
    passed = []
    with closing(store.connect(spark.instance)) as db:
        state.set_config(db, {"daily_provider_queries": {"brave": 0}}, time.time())
        assert not orchestrator.listing(db)
        spark.worker.start()
        try:
            for index, name in enumerate(packages):
                question = f"What is the latest version of {name} on PyPI?"
                if index:
                    page.locator("#researchview").get_by_role("button", name="Close", exact=True).click()
                nav.go(page, "research")
                page.locator("#objective").fill(question)
                start = time.monotonic()
                page.locator("#researchsubmit").click()
                button = page.get_by_role("button", name="Open: " + question)
                expect(button).to_be_visible()
                button.click()
                output = page.locator("#researchview p").filter(has_text=re.compile(
                    rf"PyPI reports {name} latest version", re.I)).first
                try:
                    expect(output).to_be_visible(timeout=15000)
                    expect(output.locator(".cites a").first).to_be_visible()
                    shown = output.inner_text()
                except AssertionError:
                    shown = ""
                elapsed = time.monotonic()-start
                rows = [t for t in orchestrator.listing(db) if t["objective"] == question]
                assert len(rows) == 1
                task = orchestrator.get(db, rows[0]["id"])
                report = task.get("result") or {}
                with urllib.request.urlopen(f"https://pypi.org/pypi/{name}/json", timeout=8) as response:
                    expected = json.load(response)["info"]["version"]
                ok = bool("latest version " + expected + " " in shown and report.get("live") and
                          report["freshness"]["satisfied"] and report["sources"][0]["url"].rstrip("/").lower()
                          == f"https://pypi.org/project/{name}")
                print("scheduled", json.dumps(dict(package=name, version=expected, checked=time.time(),
                      correct=ok, seconds=elapsed, state=task["status"], requests=task["usage"]["requests"],
                      worker=task["usage"]["seconds"], browser_sessions=task["usage"]["browser_sessions"])), flush=True)
                passed.append(ok)
        finally:
            stop.set()
    assert all(passed)


def test_lose_connection_during_research_then_interrupt_local_reading(spark, new_page):
    from test_pocket_outbox_e2e import offline, submissions

    page = new_page(390, 844)
    page.add_init_script(SPEECH.replace("cancel() {}", "cancel() {window.cancelled=true;}").replace(
        "u.onend(), 300", "u.onend(), 10000"))
    page.goto(spark.url)
    pair(page)
    ask(page, CLAIM)
    with closing(store.connect(spark.instance)) as db:
        original, = orchestrator.listing(db)
        offline(page, spark, True)
        try:
            spark.work()
            page.wait_for_timeout(700)
        finally:
            offline(page, spark, False)
        expect(page.locator("#readaloud")).to_be_visible(timeout=8000)
        page.locator("#readaloud").click()
        expect(page.locator("#readaloud")).to_have_text("Stop reading")
        page.locator("#readaloud").click()
        expect(page.locator("#readaloud")).to_have_text("Read aloud")
        assert page.evaluate("window.cancelled")
        spoken = page.evaluate("window.spoken")
        assert spoken and all("4.2.0" in s["text"] for s in spoken)
        refresh(page)
        assert page.evaluate("window.spoken") == spoken
        final, = orchestrator.listing(db)
        assert final["id"] == original["id"] and final["status"] == "completed"
        assert submissions(spark) == 1
