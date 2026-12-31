"""The website's walkthrough (lane j2; brief section 9): the brain hero is pinned byte for byte, the recorded replays
are what the product's code records now (tests/site_replays.py), the build serves them versioned and loaded only on
request, and the page's written-out text says what the recordings say. No browser here: tests/e2e/test_site_e2e.py
drives the walkthrough."""
import hashlib
import importlib.util
import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://example.test/neuroscifi/"
INSTALLER = ROOT / "tests" / "data" / "site" / "install.sh"
NULLS = ROOT / "tests" / "data" / "site" / "nothing-qualified.json"   # the stand-in is a development build
LABEL = "Recorded replay (simulated: stand-in model)"      # in the recordings
PAGE_LABEL = "Recorded example"                            # on the page
# the hero is the owner's picture and its shader: the walkthrough is built around them, never by editing them
HERO = {"site/img/connectome-768.webp": "0dbc9898d6fe689b6b7d42c8d883b07f6524d9417521075e665c520444cf09aa",
        "site/img/connectome-1280.webp": "d4dd7bd5bd83b29f6208a9c7dbf84ba1e572780164a29d9c5cc99554fbb4fc72",
        "site/img/connectome-1920.webp": "451f578fca73e6771e1bd6beb73fb9498fcda4c51741a73e9f9e547551f31806",
        "site/hero-gl.mjs": "876e40529350402e91b1847db6e31b598035b5ea28767a4a0b748dcf48ab19a9"}
REPLAY_ADDRESS = re.compile(r"app/replays/(first-work|journey-a|permission)\.([0-9a-f]{12})\.json")


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _visible_text(html: str) -> str:
    html = re.sub(r"<(script|style)\b.*?</\1>|<!--.*?-->", " ", html, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)).replace("&nbsp;", " ").replace(" ", " ")


@pytest.fixture(scope="module")
def build_module():
    return _load("site_build_site_j2", ROOT / "scripts" / "site" / "build_site.py")


@pytest.fixture(scope="module")
def built(tmp_path_factory, build_module):
    out = tmp_path_factory.mktemp("site") / "neuroscifi"
    build_module.build(out, BASE, installer=INSTALLER, qualified=NULLS)
    return out


def _recording(name):
    return json.loads((ROOT / "docs" / "release" / "evidence" / "site" / "replays" / f"{name}.json").read_text(encoding="utf-8"))


@pytest.mark.parametrize("rel", sorted(HERO))
def test_site_hero_picture_and_shader_are_byte_identical(rel):
    assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == HERO[rel], f"{rel} changed: the hero is not edited"


def test_site_hero_pin_tells_one_changed_byte_apart(tmp_path):
    # control: the pin is a real comparison, one flipped byte gives another digest
    data = bytearray((ROOT / "site/hero-gl.mjs").read_bytes())
    data[100] ^= 1
    assert hashlib.sha256(bytes(data)).hexdigest() != HERO["site/hero-gl.mjs"]


def test_site_replays_are_what_the_code_records_now():
    if str(ROOT / "tests") not in sys.path:
        sys.path.insert(0, str(ROOT / "tests"))
    recorder = _load("site_replays_j2", ROOT / "tests" / "site_replays.py")
    records = recorder.record_all()
    assert sorted(records) == ["journey-a", "permission"]
    for name, record in records.items():
        committed = (recorder.REPLAYS / f"{name}.json").read_text(encoding="utf-8")
        assert committed == recorder.dumped(record), f"{name}: run tests/site_replays.py --write and review the change"
        assert "/tmp" not in committed and "claude-1000" not in committed      # the scratch folder is sanitized
        assert record["label"] == LABEL == recorder.LABEL


def test_site_replays_record_what_the_page_says_happened():
    a = {s["id"]: s for s in _recording("journey-a")["states"]}
    assert list(a) == ["left", "arrives", "accepted"]
    assert a["left"]["what_changed"] is None and a["left"]["changed"] == []
    arrives = a["arrives"]["what_changed"]
    assert arrives["updates"]["sources"] == 10 and arrives["updates"]["by_class"]["changes"] == 1
    assert arrives["decisive_fact"]["value"]["statement"] == "The Willow Park picnic is on 21 March 2027."
    accepted = a["accepted"]["what_changed"]
    assert accepted["prior_conclusion"]["value"]["statement"] == "The Willow Park picnic is on 14 March 2027."
    assert accepted["current_recommendation"]["value"]["statement"] == "The Willow Park picnic is on 21 March 2027."
    held = {i["id"]: i for i in a["accepted"]["held"]}
    assert {held[k]["statement"] for k in a["accepted"]["remained"]} == {
        "The Willow Park picnic starts at 11 am.", "The Lakeside picnic is on 2 May 2027."}
    b = {s["id"]: s for s in _recording("permission")["states"]}
    done, stopped = b["permitted"]["task"]["result"]["action"], b["withdrawn"]["task"]["result"]["action"]
    assert b["permitted"]["task"]["status"] == "completed" and done["outcome"] == "verified" and done["independent"]
    assert stopped["outcome"] == "failed" and stopped["reason"] == "grant_revoked" and stopped["checked"] == []
    assert b["permitted"]["files_after"] == ["guests.txt", "picnic.txt", "recipes.txt"]
    assert b["withdrawn"]["task"]["status"] == "failed"
    assert b["withdrawn"]["files_after"] == b["withdrawn"]["files_before"] == ["guests.txt", "recipes.txt", "shopping.txt"]


def test_site_build_serves_the_replays_versioned_by_their_digest(built, build_module):
    recorded = build_module.replay_files()
    served = sorted(p.name for p in (built / "app" / "replays").iterdir())
    assert len(served) == 3
    for name, data in recorded.items():
        rel = f"app/replays/{name}.{hashlib.sha256(data).hexdigest()[:12]}.json"
        assert (built / rel).read_bytes() == data, rel
        assert json.loads(data)["label"] == LABEL
    for name in ("journey-a", "permission"):         # the evidence copy is the one served
        path = ROOT / "docs" / "release" / "evidence" / "site" / "replays" / f"{name}.json"
        assert recorded[name] == path.read_bytes()
    first = json.loads(recorded["first-work"])
    fixture = json.loads((ROOT / "tests" / "presence" / "fixtures" / "sequences.json").read_text(encoding="utf-8"))
    assert first["readings"] == fixture["run_to_finish"]


def test_site_replay_addresses_change_with_the_recording(tmp_path, build_module, monkeypatch):
    # control: a changed recording is a new address, so no browser keeps an old copy under the new page
    one = build_module.build(tmp_path / "a", BASE, installer=INSTALLER, qualified=NULLS)
    original = build_module.replay_files
    monkeypatch.setattr(build_module, "replay_files", lambda: {**original(), "permission": original()["permission"] + b" "})
    two = build_module.build(tmp_path / "b", BASE, installer=INSTALLER, qualified=NULLS)
    changed = sorted(set(one) ^ set(two))
    assert len(changed) == 2 and all(x.startswith("app/replays/permission.") for x in changed)
    assert changed[0] in (tmp_path / "a" / "index.html").read_text() or changed[1] in (tmp_path / "a" / "index.html").read_text()


def test_site_build_with_replays_is_byte_reproducible(tmp_path, build_module):
    one = build_module.build(tmp_path / "a", BASE, installer=INSTALLER, qualified=NULLS)
    two = build_module.build(tmp_path / "b", BASE, installer=INSTALLER, qualified=NULLS)
    assert one == two
    for rel in one:
        assert (tmp_path / "a" / rel).read_bytes() == (tmp_path / "b" / rel).read_bytes(), rel


def test_site_walkthrough_loads_only_on_request(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    # the replays are named in data-src / data-a / data-b and in plain links, never as something loaded at first paint
    for match in REPLAY_ADDRESS.finditer(html):
        assert (built / match.group(0)).is_file()
    loaded = re.findall(r'<(?:script|link)\b[^>]*(?:src|href)="([^"]+)"', html)
    assert not any("replays/" in x or "walk.mjs" in x or "presence.mjs" in x or "answer-frame" in x for x in loaded), loaded
    site = (built / "site.mjs").read_text(encoding="utf-8")
    assert "import('./walk.mjs')" in site
    assert not re.search(r"^import\b[^\n]*walk\.mjs", site, re.M)               # never a static import
    walk = (built / "walk.mjs").read_text(encoding="utf-8")
    assert "from './app/presence.mjs'" in walk and "from './app/answer-frame.mjs'" in walk
    assert "channel: null" in walk                       # replayed states only, no connection to any server
    for name in ("presence.mjs", "answer-frame.mjs"):    # the product's own modules, unchanged
        web = ROOT / "src" / "neuroscifi" / "presence" / "web" / name
        assert (built / "app" / name).read_bytes() == web.read_bytes(), name


def test_site_walkthrough_text_is_written_out_from_the_recordings(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    text = _visible_text(html)
    # every replay is labelled as one, in each place it is shown without script
    for section in ("work", "change", "seq-memory", "seq-action"):
        part = html[html.index(f'id="{section}"'):]
        assert PAGE_LABEL in part[:part.find("</section>" if section in ("work", "change") else '<li class="seq"')], section
    assert "<del>The Willow Park picnic is on 14 March 2027.</del>" in html
    assert "<ins>The Willow Park picnic is on 21 March 2027.</ins>" in html
    a = {s["id"]: s for s in _recording("journey-a")["states"]}
    held = {i["id"]: i for i in a["accepted"]["held"]}
    for k in a["accepted"]["remained"]:
        assert held[k]["statement"] in text
    by = a["arrives"]["what_changed"]["updates"]["by_class"]
    assert f"{by['changes']} changed what was held and {by['confirms']} confirmed it" in text
    b = {s["id"]: s for s in _recording("permission")["states"]}
    for state in b.values():
        assert state["task"]["result"]["answer"][0]["text"] in text
    assert "The folder still holds guests.txt, recipes.txt, shopping.txt. Nothing changed." in text
    readings = json.loads((built / next(m.group(0) for m in REPLAY_ADDRESS.finditer(html)
                                        if m.group(1) == "first-work")).read_text(encoding="utf-8"))["readings"]
    steps = re.findall(r'<li data-reading="(\d+)">', html)
    assert steps[0] == "0" and len(steps) == 6 and int(steps[-1]) < len(readings)
    assert "Waiting for your answer" in text and text.count("a scripted model") == 2
    assert "example.com" not in text and "https://post" not in text      # test addresses are not offered as links


OWNERS_LEARNING = ("Your Neuro agent learns from how you use it, by itself and within fixed limits. You can open what it has "
                   "learned, and undo it.",)


def _overclaims(text: str) -> list[str]:
    """The sentences that speak of learning or a gain without a negation, or promise reliability."""
    out = []
    for said in OWNERS_LEARNING:        # the owner's own words of 2026-12-17 (O-1b): they say that it learns, not that it helps
        text = text.replace(said, " ")
    for sentence in (x.strip() for x in re.split(r"(?<=[.!?])\s+", text) if x.strip()):
        if re.search(r"\blearn(s|ing|ed)?\b|\bgain\b", sentence, re.I) and not sentence.startswith("Learning "):
            if not re.search(r"\bnot\b|\bno\b|\bnone\b|\bnothing\b|\boff\b|\bneither\b", sentence, re.I):
                out.append(sentence)
        if re.search(r"\bguarantee|\balways succeeds|\breliabl", sentence, re.I):
            out.append(sentence)
    return out


def test_site_walkthrough_claims_check_catches_an_overclaim():
    # control: the check below is not vacuous
    assert _overclaims("It learns from every run. Sleep is off. It works reliably.") == [
        "It learns from every run.", "It works reliably."]


def test_site_walkthrough_claims_stay_inside_what_the_release_shows(built):
    """docs/CAPABILITIES.md and docs/release/V1_RELEASE_RECORD.md: learning gain not shown, real-model task success low,
    nothing verified on a real Mac Studio. The walkthrough's sentences may not say more."""
    html = (built / "index.html").read_text(encoding="utf-8")
    start, end = html.index('id="work"'), html.index('id="experience"')
    rest = _visible_text(html[html.index('id="rest"'):end])
    text = _visible_text(html[start:html.index('id="meet"')]) + " " + rest     # the sections between are not j2's
    assert _overclaims(text) == []
    # Rest and the six further entries (2026-12-30) are held to the same rule
    assert _overclaims(_visible_text(_section(html, "away") + _section(html, "further"))) == []
    assert "Experimental, off by default" in rest
    # the figures of the live run are in the register, not on the page; what a person needs to know before trying is
    status = _visible_text(html[html.index('id="action-status"'):html.index('id="evolves"')])
    assert "Early" in status and "expect it to miss often" in status
    hero = _visible_text(html[html.index('id="hero"'):start])
    assert "It runs on your computer, shows its sources and remembers what you choose to save." in hero
    assert "See Neuro at work" in hero and "Get NeuroSF" in hero and "View on GitHub" in hero


def test_the_readme_and_the_site_carry_no_evaluation_notes(built):
    """The owner's rule of 2026-12-16: both are for the people who use NeuroSciFi. What was measured, and what is not
    shown yet, is in docs/CAPABILITIES.md and the status pages they link to."""
    notes = re.compile(r"stand-in|simulated|test (?:instance|harness)|scratch instance|no gain|has judged|held-out|live run|"
                       r"not (?:yet )?(?:run or )?measured|measured limits", re.I)
    assert notes.search("No person has judged yet") and notes.search("not run or measured there")      # control
    for page in (ROOT / "README.md", built / "index.html", built / "get" / "index.html"):
        text = page.read_text(encoding="utf-8")
        found = notes.findall(text if page.suffix == ".md" else _visible_text(text))
        assert found == [], (page.name, found)


def test_site_guided_page_offers_an_example_on_your_machine(built):
    html = (built / "get" / "index.html").read_text(encoding="utf-8")
    part = html[html.index('id="try"'):]
    part = part[:part.index("</section>")]
    text = _visible_text(part)
    assert "Reproduce an example on your machine" in text
    assert "<code>nsf check</code>" in part and "offline" in text and "nothing is sent over the network" in text
    assert "nsf nervous grant files FOLDER" in text
    assert html.index('id="steps"') < html.index('id="try"')            # after the install, before the terminal way


# ---- the walkthrough told by itself (lane s2): no step buttons, one quiet control a part, the stage built from the recordings
STEP_BUTTONS = ("work-play", "work-prev", "work-next", "change-correct", "change-withdraw", "change-next", "change-back")


def _section(html: str, name: str) -> str:
    part = html[html.index(f'<section class="{name}" id="{name}"'):]
    return part[:part.index("</section>\n")]


def test_site_walkthrough_has_no_step_buttons_and_one_quiet_control_a_part(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    for name in STEP_BUTTONS:
        assert f'id="{name}"' not in html, name
    for name in ("work", "change", "rest"):
        part = _section(html, name)
        assert part.count('class="stage-pause"') == 1, name
        # its room is kept and it is out of sight until the script that runs it has arrived
        assert re.search(r'class="stage-pause" id="[a-z]+-pause" data-state="pause" data-pending>', part), name
    change = _section(html, "change")
    assert change.count('role="tab"') == 2 and change.count('role="tabpanel"') == 2
    assert 'aria-selected="true"' in change and 'tabindex="-1"' in change


def test_site_walkthrough_labels_stay_in_the_main_view(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    for stage in ("work-stage", "change-stage"):
        part = html[html.index(f'id="{stage}"'):]
        head = part[:part.index('class="stage-head"') + 200]
        assert PAGE_LABEL in head, stage                                 # the first thing in the card, not in a disclosure
    stage = html[html.index('id="change-stage"'):html.index('id="change-text"')]
    assert stage.count("(a test address)") >= 2                       # the update arriving, and the end it led to


def test_site_change_stage_is_built_from_the_recordings(built):
    html = (built / "index.html").read_text(encoding="utf-8")
    stage = html[html.index('id="change-view"'):html.index('id="change-status"')]
    a = {s["id"]: s for s in _recording("journey-a")["states"]}
    b = {s["id"]: s for s in _recording("permission")["states"]}
    phases = re.findall(r'<div class="jphase( on)?" data-journey="(\w+)" data-phase="(\d)" data-state="([\w-]+)"( inert)?>', stage)
    assert [(j, n, s) for _, j, n, s, _ in phases] == [
        ("correction", "0", "left"), ("correction", "1", "arrives"), ("correction", "2", "accepted"),
        ("permission", "0", "permitted"), ("permission", "1", "withdrawn"), ("permission", "2", "withdrawn-after")]
    # before any script: the correction's end, the only moment shown and the only one not inert
    assert [(on, inert) for on, _, _, _, inert in phases] == [("", " inert")] * 2 + [(" on", "")] + [("", " inert")] * 3
    for state in (*a.values(), b["permitted"], b["withdrawn"]):
        assert html_escape(state["what"]) in stage, state["id"]
    # what changed: the old value struck and the new one beside it, nothing else struck in the correction
    assert ("The Willow Park picnic is on <del>14 March 2027.</del> <ins>21 March 2027.</ins>"
            '</span><span class="fact-tag">Changed</span>') in stage
    held = {i["id"]: i for i in a["accepted"]["held"]}
    for k in a["accepted"]["remained"]:
        assert (f'<li class="fact" data-mark="remained"><span class="fact-p">{held[k]["project"].title()}</span>'
                f'<span class="fact-s">{held[k]["statement"]}</span><span class="fact-tag">Remained</span></li>') in stage
    by = a["arrives"]["what_changed"]["updates"]
    assert f"{by['by_class']['changes']} of {by['sources']} updates changes the picnic date." in stage
    assert "A dated update from post6.example (a test address)" in stage and "https://post" not in stage
    # the permission: the rename struck and beside it when allowed; withdrawn, every file remained
    assert "<del>shopping.txt</del> <ins>picnic.txt</ins>" in stage and "<del><code>~/Lists</code></del>" in stage
    after = stage[stage.index('data-state="withdrawn-after"'):]
    assert all(f'<li class="file" data-mark="remained">{f}<span' in after for f in b["withdrawn"]["files_after"])
    assert "<del>" not in after.replace("<del><code>~/Lists</code></del>", "")


def test_site_changed_words_strike_whole_words_only(build_module):
    assert build_module._changed_words("The Willow Park picnic is on 14 March 2027.", "The Willow Park picnic is on 21 March 2027.") \
        == ("The Willow Park picnic is on ", "14 March 2027.", "21 March 2027.")
    # control: statements that share nothing at the start are struck and replaced whole
    assert build_module._changed_words("Budget is 4.", "Deadline is 4.") == ("", "Budget is 4.", "Deadline is 4.")


def test_site_rest_shows_real_screens_and_recorded_states_in_one_frame_each(built, build_module):
    html = (built / "index.html").read_text(encoding="utf-8")
    rest = _section(html, "rest")
    items = re.findall(r'<li class="seq" id="seq-(\w+)">', rest)
    assert items == ["research", "memory", "action", "outputs", "learning"]
    frames = {name: rest[rest.index(f'id="seq-{name}"'):].split('<li class="seq"')[0].count('class="seq-frame"') for name in items}
    assert frames == {"research": 2, "memory": 2, "action": 2, "outputs": 3, "learning": 1}
    for name, n in frames.items():          # one bar a screen, drawn only when an item has more than one
        part = rest[rest.index(f'id="seq-{name}"'):].split('<li class="seq"')[0]
        assert part.count("<i></i>") == (n if n > 1 else 0), name
    shots = re.findall(r'<img src="img/([\w-]+)-light\.webp"[^>]*>', rest)
    assert shots and all(name in build_module.SHOT_NAMES for name in shots)
    assert all('loading="lazy"' in tag for tag in re.findall(r"<img [^>]*>", rest))      # lazy, as before
    for tag in ("On in the standard install", "On, once you allow a place", "Experimental, off by default"):
        assert tag in rest


def test_site_rest_section_says_it_is_off_and_shows_the_guides_own_card(built):
    """docs/CAPABILITIES.md's Rest row and docs/guide/REST.md: off until you turn it on, three times in the same words,
    tried on a copy, stops when you ask, undo; the picture is the guide's reviewed one, never a copy that drifted."""
    away = _section((built / "index.html").read_text(encoding="utf-8"), "away")
    text = _visible_text(away)
    for said in ("Off until you turn it on", "three times in the same words", "on a copy of the folder", "Rest stops",
                 "Undo button", "is not available on a Mac yet"):
        assert said in text, said
    for command in ("nsf rest on", "nsf growth list", "nsf growth undo ID", "nsf rest on --sleep-only"):
        assert f"<code>{command}</code>" in away, command
    for theme in ("light", "dark"):
        name = f"rest-card-{theme}.webp"
        assert f"img/{name}" in away
        assert (built / "img" / name).read_bytes() == (ROOT / "docs" / "guide" / "assets" / name).read_bytes(), name


def html_escape(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
