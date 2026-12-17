"""The console's "Made and kept" view in Chromium under the console's real policy (OMNIMIND lane U, ADR-079): light and
dark with axe, the keyboard walk, a made chart rebuilt from its SVG, a document with "How the sources relate", the
"why", an explorable model operated by keyboard and unmounted on leaving, a sound played through Web Audio, a raster
picture from its short-lived address, making from the console (a picture, and words), upload off and on, and the
360 px layout. Screenshots go to test-results/ (and the lane's scratch folder when OMNI_U_SHOTS names it)."""
import json
import math
import os
import shutil
import struct
import threading
import time
import wave
import io
import zlib
from pathlib import Path

import pytest
from playwright.sync_api import expect

import nav
from conftest import AXE, SHOTS, WEBKIT_STYLE_REFUSAL
from neuroscifi.artifacts import produce, store as astore
from neuroscifi.console import artifacts as view
from neuroscifi.console.server import ConsoleServer
from neuroscifi.instance import store

TOKEN = "e2e-artifacts-token-" + "a" * 28
WEEK = b"day,calls\nmon,120\ntue,95\nwed,130\nthu,80\nfri,75\n"
REPORT = b"# Weekly calls\n\nThe total of calls was 520.\n"
MODEL = {"format": "neuroscifi.model/1", "title": "Falling ball", "description": "Height under gravity.",
         "parameters": [{"name": "g", "label": "Gravity", "min": 1, "max": 20, "step": 0.1, "value": 9.8,
                         "unit": "m/s²"},
                        {"name": "h0", "label": "Start height", "min": 1, "max": 100, "step": 1, "value": 50,
                         "unit": "m"}],
         "quantities": [{"name": "t_fall", "label": "Time to fall", "expr": "sqrt(2*h0/g)", "unit": "s"}],
         "views": [{"kind": "table", "items": ["t_fall"]}]}
EXTRA = Path(os.environ["OMNI_U_SHOTS"]) if os.environ.get("OMNI_U_SHOTS") else None


def wav_bytes(seconds=1.0, rate=8000):
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(rate)
        w.writeframes(b"".join(struct.pack("<h", int(6000 * math.sin(2 * math.pi * 440 * i / rate)))
                               for i in range(int(seconds * rate))))
    return buf.getvalue()


def png_bytes(w=24, h=16):
    raw = b"".join(b"\x00" + bytes((x * 10 + y * 5) % 256 for x in range(w)) for y in range(h))
    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


class Console:
    def __init__(self, folder):
        self.path = Path(folder) / "owner.sqlite"
        now = time.time()
        db = store.create(self.path, now)
        try:
            self.ids = {"week": astore.add(db, WEEK, name="week.csv", now=now).id,
                        "sound": astore.add(db, wav_bytes(), name="tone.wav", now=now).id,
                        "picture": astore.add(db, png_bytes(), name="gradient.png", now=now).id}
            self.ids["model"] = produce.produce(db, "what happens when I change gravity?",
                                                [produce.Given("ball.json", json.dumps(MODEL).encode())],
                                                now=now).artifact
            self.ids["document"] = produce.produce(db, "a report of the week", [
                produce.Given("week-copy.csv", WEEK), produce.Given("report.md", REPORT)], form="document",
                now=now).artifact
            self.ids["chart"] = produce.produce(db, "compare calls by day", [self.ids["week"]], now=now).artifact
        finally:
            db.close()
        assert all(self.ids.values()), self.ids
        self.server = ConsoleServer(self.path, 0, token=TOKEN)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = self.server.url

    def set(self, **changes):
        db = store.open_existing(self.path)
        try:
            store.set_config(db, changes, time.time())
        finally:
            db.close()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def console(tmp_path):
    c = Console(tmp_path)
    yield c
    c.close()


def shot(page, name, locator=None):
    SHOTS.mkdir(exist_ok=True)
    path = SHOTS / f"artifacts-{name}.png"
    (locator or page).screenshot(path=str(path), **({} if locator else {"full_page": True}))
    if EXTRA:
        EXTRA.mkdir(parents=True, exist_ok=True)
        shutil.copy(path, EXTRA / path.name)


def go(page, console):
    page.goto(console.url)
    expect(page.locator("html[data-view='presence']")).to_have_count(1)   # the console opens on Presence
    nav.go(page, "artifacts")
    expect(page.locator("#artifactList .art-item").first).to_be_visible()


def show(page, console, which):
    page.locator(f"#artifactList .art-item[data-id='{console.ids[which]}'] .art-open").click()
    expect(page.locator(f"#artifactList .art-item.current[data-id='{console.ids[which]}']")).to_have_count(1)
    expect(page.locator("#artifactPane[aria-busy='true']")).to_have_count(0)


def axe(page):
    page.add_script_tag(path=str(AXE))
    page.locator("#artifacts details").evaluate_all("els => els.forEach(e => e.open = true)")
    found = page.evaluate("""axe.run(document.getElementById('artifacts'),{resultTypes:['violations']}).then(r =>
        r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' ')).slice(0,5)})))""")
    return [v for v in found if v["impact"] in ("serious", "critical")]


def no_overflow(page):
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth + 1"), "the page overflows"
    wide = page.evaluate("""[...document.querySelectorAll('#artifacts *')].filter(e => {
        const r = e.getBoundingClientRect(); return r.width && r.right > window.innerWidth + 1 &&
          !e.closest('.tablewrap, .art-table, .art-explorable, pre'); }).map(e => e.tagName + '.' + e.className).slice(0, 5)""")
    assert wide == [], wide


@pytest.mark.parametrize("scheme", ["light", "dark"])
@pytest.mark.parametrize("width", [1280, 360], ids=["wide", "phone"])
def test_the_view_in_both_themes_and_at_phone_width_with_axe(console, new_page, scheme, width):
    page = new_page(width, 900, color_scheme=scheme, bypass_csp=True)   # bypass only so axe can be injected
    go(page, console)
    tag = f"{scheme}-{'phone' if width == 360 else 'wide'}"
    expect(page.locator("html")).to_have_attribute("data-theme", scheme)
    # the Presence entity is the view's centrepiece: it sits in this view's stage
    expect(page.locator("#stageAdjacent .nsf-presence")).to_have_count(1)
    expect(page.locator("#artifactList .art-item")).to_have_count(9)   # 3 given, their 3 sources kept by make, 3 made
    made = page.locator(f"#artifactList .art-item[data-id='{console.ids['chart']}']")
    expect(made).to_contain_text("Made by NeuroSciFi, not evidence")
    expect(made).to_contain_text("Made from week.csv")
    expect(page.locator(f"#artifactList .art-item[data-id='{console.ids['week']}']")).to_contain_text(
        "A table of 5 rows and 2 columns")
    shot(page, f"list-{tag}")
    no_overflow(page)
    show(page, console, "chart")
    expect(page.locator("#artifactPane figure svg.art-svg g.plot rect.mark")).to_have_count(5)
    expect(page.locator("#artifactPane .warnline")).to_have_count(0)            # nothing had to be left out
    shot(page, f"chart-{tag}", page.locator("#artifactCard"))
    no_overflow(page)
    show(page, console, "document")
    expect(page.locator("#artifactPane .art-doc")).to_contain_text("How the sources relate")
    # the relater's answer as it is now (ADR-081, C6(b): a stated total beside a table is no longer compared without
    # a question that names it, so this pair is "Cannot tell"; it said "They DISAGREE" before), labelled not evidence;
    # no verdict, so no "not recorded" line goes with it (relate.py adds that line to answers only); nothing is stored
    doc = page.locator("#artifactPane .art-doc")
    expect(doc).to_contain_text("week-copy.csv and report.mdCannot tell: with no question, a stated number is compared")
    expect(doc).to_contain_text("These comparisons were made by the system; they are not evidence.")
    expect(doc).not_to_contain_text("They DISAGREE")
    expect(doc).not_to_contain_text("They agree")
    db = store.open_existing(console.path)
    try:
        assert db.execute("SELECT count(*) FROM artifact_links WHERE relation IN ('consistent_with', 'contradicts')"
                          ).fetchone()[0] == 0
    finally:
        db.close()
    expect(page.locator("#artifactPane .art-doc figure svg.art-svg").first).to_be_visible()
    page.locator("#artifactPane details.art-why summary").click()
    expect(page.locator("#artifactPane details.art-why")).to_contain_text("Related week-copy.csv and report.md")
    shot(page, f"document-{tag}", page.locator("#artifactCard"))
    no_overflow(page)
    show(page, console, "model")
    expect(page.locator("#artifactPane .art-explorable input[type=range]").first).to_be_visible()
    shot(page, f"explorable-{tag}", page.locator("#artifactCard"))
    no_overflow(page)
    bad = axe(page)
    assert bad == [], bad
    show(page, console, "chart")
    page.locator("#artifactPane details.art-why summary").click()
    shot(page, f"why-{tag}", page.locator("#artifactCard"))
    bad = axe(page)
    assert bad == [], bad
    assert page.problems == []


def test_under_the_real_policy_nothing_is_refused_and_no_markup_is_written(console, new_page):
    page = new_page(1280, 900)
    violations = []
    # WebKit's console line for a style-src refusal names nothing (WEBKIT_STYLE_REFUSAL): there new_page records each
    # refusal from its violation event in page.problems instead, all but the two of harmless_in_webkit (package CW2)
    page.on("console", lambda m: violations.append(m.text) if "Content Security Policy" in m.text
            and m.text != WEBKIT_STYLE_REFUSAL else None)
    go(page, console)
    for which in ("chart", "document", "model", "sound", "week", "picture"):
        show(page, console, which)
    expect(page.locator("#artifactPane img.art-raster")).to_be_visible()
    # not wait_for_function with an expression: when the picture is not complete at the first look, Playwright polls
    # inside the page by evaluating the string, which this test's real policy refuses (EvalError, ci run 49343735750)
    expect(page.locator("#artifactPane img.art-raster")).to_have_js_property("complete", True)
    assert page.evaluate("document.querySelector('#artifactPane img.art-raster').naturalWidth") == 24
    assert violations == [] and page.problems == []
    # the explorable runtime is unmounted when the owner leaves the view
    show(page, console, "model")
    expect(page.locator("#artifactPane .art-explorable input[type=range]").first).to_be_visible()
    nav.go(page, "overview")   # leaving the page unmounts the explorable model
    expect(page.locator("#artifactPane .art-explorable input")).to_have_count(0)


def test_the_keyboard_walk_reaches_everything_and_an_explorable_model_is_operated_by_keys(console, new_page):
    page = new_page(1280, 900)
    go(page, console)
    page.locator("#h-artifacts").focus()
    seen = []
    for _ in range(60):
        page.keyboard.press("Tab")
        seen.append(page.evaluate("document.activeElement.id || document.activeElement.className || document.activeElement.tagName"))
        if page.evaluate(f"document.activeElement.closest(\"[data-id='{console.ids['model']}']\") !== null "
                         "&& document.activeElement.classList.contains('art-open')"):
            break
    else:
        raise AssertionError(f"the model's entry was not reached by Tab: {seen}")
    assert "makeRequest" in seen
    page.keyboard.press("Enter")
    expect(page.locator("#h-artifact")).to_be_focused()
    slider = page.locator("#artifactPane .art-explorable input[type=range]").first
    expect(slider).to_be_visible()
    before = page.locator("#artifactPane .art-explorable table").first.inner_text()
    slider.focus()
    for _ in range(20):
        page.keyboard.press("ArrowRight")
    expect(page.locator("#artifactPane .art-explorable table").first).not_to_have_text(before)
    # the details are reachable too: the why disclosure and Forget
    page.locator("#artifactPane details.art-why summary").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#artifactPane details.art-why")).to_have_attribute("open", "")
    assert page.problems == []


def test_a_sound_plays_through_web_audio(console, new_page):
    page = new_page(1280, 900)
    go(page, console)
    show(page, console, "sound")
    expect(page.locator("#artifactPane .art-sound")).to_contain_text("A recording of 1 second: one channel")
    page.locator("#artPlay").click()
    expect(page.locator("html[data-artifact-audio='playing']")).to_have_count(1)
    expect(page.locator("#artSoundStatus")).to_contain_text("Playing (1.0 seconds)")
    page.locator("#artStop").click()
    expect(page.locator("html[data-artifact-audio='stopped']")).to_have_count(1)
    assert page.evaluate("document.querySelectorAll('audio, video, iframe, object, embed').length") == 0
    assert page.problems == []


def test_make_from_the_console_a_picture_and_words(console, new_page):
    page = new_page(1280, 900)
    go(page, console)
    page.locator(f"#artifactList input[data-id='{console.ids['week']}']").check()
    expect(page.locator("#makeChosen")).to_have_text("From one chosen file.")
    page.locator("#makeRequest").fill("compare calls by day")
    page.locator("#makeBtn").click()
    expect(page.locator("#makeStatus")).to_contain_text("Made, checked and kept", timeout=60_000)
    expect(page.locator("#artifactPane svg.art-svg g.plot")).to_be_visible()
    expect(page.locator("#artifactList .art-item").first).to_contain_text("Made by NeuroSciFi, not evidence")
    page.locator("#makeRequest").fill("what is the busiest day?")
    page.locator("#makeBtn").click()
    expect(page.locator("#makeStatus")).not_to_have_text("Working…", timeout=60_000)
    text = page.locator("#artifactPane").inner_text()
    assert "No picture was made because" in text or page.locator("#artifactPane svg.art-svg").count() == 1
    assert page.problems == []


def test_upload_is_off_by_default_and_works_when_turned_on(console, new_page, tmp_path):
    page = new_page(1280, 900)
    go(page, console)
    expect(page.locator("#uploadBox")).to_be_hidden()
    expect(page.locator("#uploadOff")).to_contain_text("nsf config --console-artifact-upload on")
    console.set(console_artifact_upload=True)
    page.locator("#refreshArtifacts").click()
    expect(page.locator("#uploadBox")).to_be_visible()
    expect(page.locator("#uploadTrust")).to_be_visible()
    expect(page.locator("#uploadTrust")).to_have_text(TRUST)
    shot(page, "upload-on", page.locator("#makeForm").locator(".."))
    sample = tmp_path / "rain.csv"
    sample.write_bytes(b"month,rain\njan,80\nfeb,60\nmar,55\n")
    page.locator("#uploadFile").set_input_files(str(sample))
    expect(page.locator("#uploadStatus")).to_contain_text("Kept rain.csv: a table of 3 rows and 2 columns")
    expect(page.locator("#artifactList .art-item").first).to_contain_text("rain.csv")
    # a file the store refuses: the page says it was not kept and the store's own reason, as text
    poster = tmp_path / "<b>poster.svg"
    poster.write_bytes(b'<?xml version="1.0"?><!DOCTYPE svg [<!ENTITY name "a word">]>'
                       b'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 10 10"><text>&name;</text></svg>')
    page.locator("#uploadFile").set_input_files(str(poster))
    expect(page.locator("#uploadStatus.error")).to_contain_text("<b>poster.svg was not kept:")
    expect(page.locator("#uploadStatus")).to_contain_text("entity")
    expect(page.locator("#uploadStatus")).not_to_contain_text("Unexpected error")
    expect(page.locator("#uploadStatus b")).to_have_count(0)
    expect(page.locator("#artifactList .art-item").first).to_contain_text("rain.csv")      # nothing was kept
    console.set(console_artifact_upload=False)
    page.locator("#refreshArtifacts").click()
    expect(page.locator("#uploadBox")).to_be_hidden()
    expect(page.locator("#uploadTrust")).to_be_hidden()
    assert page.problems == []


TRUST = "Hand over only files you trust: a file made to attack the reader is not always refused."


def held_uploads(console, seconds=10):
    """The uploads the console holds in memory, once they are let go (or after `seconds`)."""
    deadline = time.monotonic() + seconds
    while view.shared(console.server).uploads and time.monotonic() < deadline:
        time.sleep(0.05)
    return dict(view.shared(console.server).uploads)


def test_a_busy_chunk_is_sent_again_and_a_failed_or_abandoned_upload_is_cancelled(console, new_page, tmp_path):
    """Security review of the default-on upload (L2): two failed uploads no longer lock upload for ten minutes."""
    console.set(console_artifact_upload=True)
    page = new_page(1280, 900)
    go(page, console)
    cancels = []
    page.context.on("request", lambda r: cancels.append(r.url) if r.url.endswith("/cancel") else None)
    sample = tmp_path / "rain.csv"
    sample.write_bytes(b"month,rain\njan,80\nfeb,60\nmar,55\n")
    # "instance busy" once: the chunk is sent again after Retry-After and the file is kept
    busy = []

    def once_busy(route):
        if busy:
            return route.continue_()
        busy.append(time.monotonic())
        route.fulfill(status=503, headers={"Retry-After": "1"}, content_type="application/json",
                      body=json.dumps({"error": "instance busy; retry"}))

    page.route("**/api/artifacts/uploads/*/chunk?offset=0", once_busy)
    page.locator("#uploadFile").set_input_files(str(sample))
    expect(page.locator("#uploadStatus")).to_contain_text("Kept rain.csv", timeout=15_000)
    assert len(busy) == 1 and cancels == []
    page.unroute("**/api/artifacts/uploads/*/chunk?offset=0")
    # two uploads that fail: each is cancelled at once, and a third still starts (before: 409 for ten minutes)
    page.route("**/api/artifacts/uploads/*/chunk?offset=0", lambda route: route.fulfill(
        status=500, content_type="application/json", body=json.dumps({"error": "the chunk was lost"})))
    for n in (1, 2):
        page.locator("#uploadFile").set_input_files(str(sample))
        expect(page.locator("#uploadStatus.error")).to_have_text("the chunk was lost")  # Day 1: show the reason without a protocol code
        expect(page.locator("#uploadPick")).to_be_enabled()
        assert held_uploads(console) == {} and len(cancels) == n
    page.unroute("**/api/artifacts/uploads/*/chunk?offset=0")
    other = tmp_path / "snow.csv"
    other.write_bytes(b"month,snow\njan,30\nfeb,20\n")
    page.locator("#uploadFile").set_input_files(str(other))
    expect(page.locator("#uploadStatus")).to_contain_text("Kept snow.csv")
    assert "two files are being sent" not in page.locator("#uploadStatus").inner_text()
    # the page is left mid-upload: the cancel still goes out and the console lets the upload go
    sending = []
    page.route("**/api/artifacts/uploads/*/chunk?offset=0", lambda route: sending.append(route))  # never arrives
    page.locator("#uploadFile").set_input_files(str(sample))
    expect(page.locator("#uploadStatus")).to_have_text("Working…")
    deadline = time.monotonic() + 10       # the page sends its chunk once it has noted the upload (to cancel it)
    while not (sending and view.shared(console.server).uploads) and time.monotonic() < deadline:
        page.wait_for_timeout(50)
    assert len(view.shared(console.server).uploads) == 1
    page.goto("about:blank")       # (a request sent while the page unloads is not reported to Playwright)
    assert held_uploads(console) == {}
    assert [p for p in page.problems if "Failed to load resource" not in p] == []


def test_a_finish_answered_busy_is_sent_again_without_sending_the_file_again(console, new_page, tmp_path):
    """Review 2, finding 4: "another file is being kept" (409; the console keeps the upload) and "instance busy" (503)
    on the finish are sent again a moment later; the chunks are not sent again and nothing is cancelled."""
    console.set(console_artifact_upload=True)
    page = new_page(1280, 900)
    go(page, console)
    seen = []
    page.context.on("request", lambda r: seen.append(r.url.rsplit("/", 1)[1]) if "/api/artifacts/uploads/" in r.url
                    else None)
    sample = tmp_path / "rain.csv"
    sample.write_bytes(b"month,rain\njan,80\nfeb,60\nmar,55\n")
    answers = [(409, "another file is being kept; try again in a moment"), (503, "instance busy; retry")]

    def busy_twice(route):
        if not answers:
            return route.continue_()
        status, error = answers.pop(0)
        route.fulfill(status=status, content_type="application/json", body=json.dumps({"error": error}))

    page.route("**/api/artifacts/uploads/*/finish", busy_twice)
    page.locator("#uploadFile").set_input_files(str(sample))
    expect(page.locator("#uploadStatus")).to_contain_text("Kept rain.csv", timeout=20_000)
    assert answers == [] and seen.count("finish") == 3 and seen.count("chunk?offset=0") == 1
    assert "cancel" not in seen and held_uploads(console) == {}
    assert [p for p in page.problems if "Failed to load resource" not in p] == []


def workbook(rows, sheet="Budget"):
    """A one-sheet .xlsx assembled here (inline strings and numbers), independent of the decoder."""
    import zipfile
    ns = ('xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
          'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"')
    def cell(ref, v):
        return (f'<c r="{ref}" t="inlineStr"><is><t>{v}</t></is></c>' if isinstance(v, str)
                else f'<c r="{ref}"><v>{v}</v></c>')
    data = "".join(f'<row r="{i + 1}">' + "".join(cell(f"{'AB'[j]}{i + 1}", v) for j, v in enumerate(row)) + "</row>"
                   for i, row in enumerate(rows))
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("xl/workbook.xml", f'<?xml version="1.0"?><workbook {ns}><sheets><sheet name="{sheet}" '
                                      'sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<?xml version="1.0"?><Relationships xmlns="http://schemas.'
                   'openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="worksheet" '
                   'Target="worksheets/sheet1.xml"/></Relationships>')
        z.writestr("xl/worksheets/sheet1.xml", f'<?xml version="1.0"?><worksheet {ns}><sheetData>{data}'
                                               '</sheetData></worksheet>')
    return buf.getvalue()


def test_relations_read_from_both_ends_detail_is_in_words_and_a_workbook_is_shown_as_its_sheet(console, new_page):
    from neuroscifi.artifacts import relate_cli
    now = time.time()
    db = store.open_existing(console.path)
    try:
        report = astore.add(db, b"# Calls\n\nThe daily counts are in week.csv.\n", name="calls-report.md", now=now).id
        relate_cli.relate(db, report, console.ids["week"], now=now)       # stores "calls-report.md describes week.csv"
        book = astore.add(db, workbook([("item", "cost"), ("paper", 40), ("ink", 65), ("chairs", 320)]),
                          name="budget.xlsx", now=now).id
    finally:
        db.close()
    console.ids |= {"report": report, "book": book}
    page = new_page(1280, 900, bypass_csp=True)       # bypass only so axe can be injected
    go(page, console)
    rel = page.locator("#artifactPane .art-rel li")
    show(page, console, "report")
    expect(rel.filter(has_text="describes")).to_have_text("This describes week.csv (estimated with confidence 60%).")
    show(page, console, "week")
    expect(rel.filter(has_text="describes")).to_have_text("calls-report.md describes this (estimated with confidence 60%).")
    expect(rel.filter(has_text="same subject")).to_contain_text("calls-report.md is about the same subject as this")
    page.locator("#artifactPane details.tech summary").click()
    tech = page.locator("#artifactPane details.tech")
    expect(tech.locator(".art-columns li")).to_have_text(["day: text, none missing, 5 different values",
                                                          "calls: whole numbers, none missing, from 75 to 130, mean 100"])
    expect(tech).not_to_contain_text("{")                                        # no raw JSON
    expect(tech.locator(".art-notes")).to_contain_text("The reader’s notes:")
    expect(tech.locator(".art-notes li").filter(has_text="delimiter ','")).not_to_contain_text("Not recovered")
    shot(page, "detail-wide", page.locator("#artifactCard"))
    item = page.locator(f"#artifactList .art-item[data-id='{book}']")
    expect(item).to_contain_text("A spreadsheet workbook of 1 sheet")
    expect(item).not_to_contain_text("archive")
    show(page, console, "book")
    expect(page.locator("#artifactPane .art-what")).to_have_text("A spreadsheet workbook of 1 sheet.")
    expect(page.locator("#artifactPane .art-body")).to_contain_text("Its only sheet, “Budget”:")
    expect(page.locator("#artifactPane .art-body table tbody tr")).to_have_count(3)
    expect(page.locator("#artifactPane .art-body table tbody tr").last).to_contain_text("chairs")
    expect(page.locator("#artifactPane")).not_to_contain_text("This view cannot show it")
    page.locator("#artifactPane details.tech summary").click()
    expect(page.locator("#artifactPane details.tech li").filter(has_text="formulas are never evaluated")).to_contain_text(
        "Not recovered: formulas are never evaluated")
    shot(page, "workbook-wide", page.locator("#artifactCard"))
    bad = axe(page)
    assert bad == [], bad
    assert page.problems == []


def test_forget_asks_first(console, new_page):
    page = new_page(1280, 900)
    go(page, console)
    show(page, console, "picture")
    page.locator("#artForget").click()
    expect(page.locator("#confirmDialog")).to_be_visible()
    page.locator("#confirmCancel").click()
    expect(page.locator(f"#artifactList .art-item[data-id='{console.ids['picture']}']")).to_have_count(1)
    page.locator("#artForget").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#artifactStatus")).to_contain_text("Forgotten")
    expect(page.locator(f"#artifactList .art-item[data-id='{console.ids['picture']}']")).to_have_count(0)
    assert page.problems == []


HOSTILE = ('<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 10 10" '
           'onload="window.pwned=1"><script>window.pwned=2</script><style>rect{fill:url(http://x/y)}</style>'
           '<foreignObject><div xmlns="http://www.w3.org/1999/xhtml">hi</div></foreignObject>'
           '<a href="javascript:window.pwned=3"><rect id="r" width="5" height="5" onclick="window.pwned=4"/></a>'
           '<use xlink:href="#r"/><image href="http://x/i.png"/><rect width="1" height="1" style="fill:red" '
           'fill="url(http://x/f)"/><rect width="2" height="2" fill="url(#r)" data-x="url(http://x)"/>'
           '<animate attributeName="x" to="javascript:1"/><text>ok</text></svg>')


def test_the_importer_drops_everything_active_in_a_hostile_picture(console, new_page):
    page = new_page(1280, 900)
    go(page, console)
    out = page.evaluate("""async (text) => {
        const m = await import('/artifacts.mjs');
        const { node, dropped } = m.importSvg(text);
        document.body.append(node);
        const all = [...node.querySelectorAll('*')];
        return { tags: [node.localName, ...all.map(e => e.localName)],
                 attrs: [node, ...all].flatMap(e => [...e.attributes].map(a => a.name + '=' + a.value)),
                 dropped: dropped.map(d => d[0]), pwned: window.pwned ?? null };
    }""", HOSTILE)
    assert out["pwned"] is None
    assert set(out["tags"]) <= {"svg", "rect", "text"}, out["tags"]
    joined = " ".join(a for a in out["attrs"] if not a.startswith("data-"))
    for bad in ("onload", "onclick", "href", "style=", "http://", "javascript"):
        assert bad not in joined, (bad, joined)
    assert any(a.startswith("fill=url(#art") for a in out["attrs"])                 # an inside reference, renamed
    assert "data-x=url(http://x)" in out["attrs"]                                    # text, never a reference
    for word in ("the element script", "the element foreignObject", "the element a", "the element use",
                 "the element image", "the element animate", "an event handler", "the attribute style",
                 "a reference outside the picture"):
        assert word in out["dropped"], (word, out["dropped"])
    # parsing the hostile text makes the browser report its handlers as refused by the policy (the second layer);
    # nothing else is reported and nothing ran
    assert all("Content Security Policy" in p and "blocked" in p for p in page.problems), page.problems
