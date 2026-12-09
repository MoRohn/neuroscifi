"""The LIVING instrument (scripts/ui/living_measure.py) measures what it says it measures: its census part gives what
census_two gives when called directly, its compare mode's arithmetic is right on two small hand-made files, its
transition arithmetic is right on hand-made frames, and a planted change in a real page is seen (one bordered container
more, then hidden again; busy main-thread frames counted as long frames)."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
from playwright.sync_api import expect

from census import census_two, inventory_rows

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "ui" / "living_measure.py"
_spec = importlib.util.spec_from_file_location("living_measure", SCRIPT)
lm = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lm)


@pytest.fixture
def console_site(tmp_path):
    site = lm.Site("console", tmp_path / "console")
    yield site
    site.close()


def open_console(page, site):
    page.goto(site.url)
    expect(page.locator(lm.ENTITY)).to_be_visible()
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    page.wait_for_timeout(800)


# ---- (i) the census part is census_two ------------------------------------------------------------------------------

def test_census_part_agrees_with_census_two_called_directly(console_site, new_page):
    page = new_page(1440, 900)
    open_console(page, console_site)
    part = lm.census_state(page, "console")
    direct = census_two(page, inventory_rows("console"), lm.LANDING)
    for screen in ("first_screen", "document"):
        assert set(part[screen]) == {"a_navigation", "b_controls", "c_containers", "d_headings", "e_words",
                                     "f_coloured", "sum_abcd"}
        for key, value in part[screen].items():
            assert value == direct[screen][key], (screen, key)
    assert part["first_screen"]["sum_abcd"] == sum(part["first_screen"][k] for k in (
        "a_navigation", "b_controls", "c_containers", "d_headings"))
    assert part["g_hidden_words"] == {"words": direct["g_hidden_words"]["words"],
                                      "not_allowed": direct["g_hidden_words"]["not_allowed"]}
    assert part["h_closed_controls"] == {"controls": direct["h_closed_controls"]["controls"],
                                         "unmatched": direct["h_closed_controls"]["unmatched"]}
    assert page.problems == []


# ---- (iii) a planted change is seen ---------------------------------------------------------------------------------

PLANT = """() => { const d = document.createElement('div'); d.id = 'livingPlant';
  Object.assign(d.style, {position: 'fixed', left: '24px', bottom: '24px', width: '120px', height: '40px',
    border: '1px solid rgb(128, 128, 128)'});
  document.body.append(d); }"""


def test_a_planted_bordered_container_counts_one_and_hiding_it_takes_it_away(console_site, new_page):
    page = new_page(1440, 900)
    open_console(page, console_site)
    before = lm.census_state(page, "console")
    page.evaluate(PLANT)                       # CSSOM, so the page's Content-Security-Policy allows it
    planted = lm.census_state(page, "console")
    page.evaluate("document.getElementById('livingPlant').hidden = true")
    hidden = lm.census_state(page, "console")
    for screen in ("first_screen", "document"):
        assert planted[screen]["c_containers"] == before[screen]["c_containers"] + 1, screen
        assert planted[screen]["sum_abcd"] == before[screen]["sum_abcd"] + 1, screen
        assert hidden[screen]["c_containers"] == before[screen]["c_containers"], screen
    assert page.problems == []


BUSY = """() => { for (const at of [500, 1300, 2100]) setTimeout(() => {
  const t = performance.now(); while (performance.now() - t < 60) { /* a 60 ms task on the main thread */ } }, at); }"""


@pytest.mark.chromium_only("CDP only: the frame part reads DevTools' Performance.getMetrics; Playwright's WebKit "
                           "renders up to about 490 ms apart, so its frame intervals say nothing")
def test_planted_busy_frames_raise_the_long_frame_count(console_site, new_page):
    page = new_page(1440, 900)
    open_console(page, console_site)
    cdp = page.context.new_cdp_session(page)
    cdp.send("Performance.enable")
    calm = lm.sample_frames(page, cdp, 3)
    busy = lm.sample_frames(page, cdp, 3, during=lambda p: p.evaluate(BUSY))
    assert calm["page_frames"] > 60 and busy["page_frames"] > 30, (calm, busy)
    # rAF timestamps are frame begin times, so a 60 ms task shows as one interval of 33-70 ms, not exactly 60
    assert busy["raf_interval_ms_max"] > 33, busy
    assert busy["long_frames_over_33ms"] >= calm["long_frames_over_33ms"] + 1, (calm, busy)
    assert busy["long_frames_over_20ms"] >= calm["long_frames_over_20ms"] + 3, (calm, busy)
    assert page.problems == []


# ---- (ii) the compare mode's arithmetic -----------------------------------------------------------------------------

BEFORE = {"label": "before", "commit": "a" * 40, "gaps": ["one"],
          "frames": {"console": {"x1": {"rest_10s": {"raf_interval_ms_p95": 16.7, "long_frames_over_33ms": 2}}}},
          "transitions": {"phone": {"research": {"changes": [
              {"change": "reading -> verifying", "ms_to_settle": 400, "settled_inside_window": True}]}}},
          "census": {"tablet": {"first_open": {"first_screen": {"sum_abcd": 20, "e_words": 0}}}}}
AFTER = {"label": "after", "commit": "b" * 40, "gaps": [],
         "frames": {"console": {"x1": {"rest_10s": {"raf_interval_ms_p95": 20.0, "long_frames_over_33ms": 0}}}},
         "transitions": {"phone": {"research": {"changes": [
             {"change": "reading -> verifying", "ms_to_settle": 300, "settled_inside_window": False}]}}},
         "census": {"tablet": {"first_open": {"first_screen": {"sum_abcd": 15, "e_words": 4}}}},
         "vocabulary": {"phone": {"summary": {"creature_visible_by_drawing": 12}}}}


def test_compare_gives_every_number_with_its_change(tmp_path):
    rows = {key: rest for key, *rest in lm.compare(BEFORE, AFTER)}
    assert rows["frames.console.x1.rest_10s.raf_interval_ms_p95"] == [16.7, 20.0, 3.3, 19.8]
    assert rows["frames.console.x1.rest_10s.long_frames_over_33ms"] == [2, 0, -2, -100.0]
    assert rows["transitions.phone.research.changes[reading -> verifying].ms_to_settle"] == [400, 300, -100, -25.0]
    assert rows["transitions.phone.research.changes[reading -> verifying].settled_inside_window"] == [1, 0, -1, -100.0]
    assert rows["census.tablet.first_open.first_screen.sum_abcd"] == [20, 15, -5, -25.0]
    assert rows["census.tablet.first_open.first_screen.e_words"] == [0, 4, 4, None]   # no percentage of zero
    assert rows["vocabulary.phone.summary.creature_visible_by_drawing"] == [None, 12, None, None]
    assert not [k for k in rows if k.split(".")[0] in ("label", "commit", "gaps")]
    assert len(rows) == 7
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(BEFORE))
    b.write_text(json.dumps(AFTER))
    out = subprocess.run([sys.executable, str(SCRIPT), "--compare", str(a), str(b)], capture_output=True, text=True,
                         timeout=60, check=True).stdout
    line = next(x for x in out.splitlines() if x.startswith("frames.console.x1.rest_10s.raf_interval_ms_p95"))
    assert line.split() == ["frames.console.x1.rest_10s.raf_interval_ms_p95", "16.7", "20", "+3.3", "+19.8%"]
    line = next(x for x in out.splitlines() if x.startswith("vocabulary."))
    assert line.split()[1:] == ["absent", "12"]
    assert out.splitlines()[-1] == "7 numbers; 6 changed; 1 present on one side only; 0 texts differ"


# ---- the transition arithmetic on hand-made frames ------------------------------------------------------------------

def frame(ts, disp, act="reading", concept="reading", **extra):
    return {"ts": ts, "dt": 16.0, "disp": disp, "slots": 0, "act": act, "concept": concept, **extra}


def test_transition_timing_is_read_from_the_arrival_the_frames_and_the_quiet_tail():
    # 1 s of calm motion (0.2 units a frame), the new state arrives at 1000 ms, the figure moves 4 units a frame from
    # 1032 ms (the commit) to 1400 ms, then calm again until the next change at 3000 ms
    frames = [frame(t, 0.2) for t in range(0, 1000, 16)]
    frames += [frame(1016, 0.2)]
    frames += [frame(t, 4.0, "verifying", "evaluating evidence") for t in range(1032, 1400, 16)]
    frames += [frame(t, 0.2, "verifying", "evaluating evidence") for t in range(1400, 3000, 16)]
    net = [{"t": 400, "ok": True, "unchanged": True, "version": "v1", "activity": None},
           {"t": 1000, "ok": True, "unchanged": False, "version": "v2", "activity": "verifying"}]
    res = lm.analyse_change(frames, net, 900, 3000, "reading")
    assert res["arrival_ms_after_cause"] == 100
    assert res["ms_to_commit"] == 32
    assert res["ms_to_first_changed_frame"] == 32
    assert res["threshold_units"] == 0.5
    assert res["ms_to_settle"] == 400                  # the first frame after which every frame is quiet
    assert res["settled_inside_window"] is True
    assert res["peak_point_speed"] == 250.0            # 4 units in 16 ms
    assert res["phase_restart"].startswith("absent")   # no engine probe in these frames
    lost = lm.analyse_change(frames, [{"t": 1000, "error": "TypeError"}], 900, 3000, "reading", "lost")
    assert lost["arrival_ms_after_cause"] == 100
    nothing = lm.analyse_change(frames, net[:1], 900, 3000, "reading")
    assert nothing["arrival_ms_after_cause"] is None and nothing["note"] == "no new state reached the page"


def test_transition_reports_visible_resets_apart_from_replaced_states():
    # the commit frame says which shown slots got a new animation state, and which of those reset on screen
    commit = {"concept": "evaluating evidence", "restarted": ["a0", "m1", "body"],
              "kinds": {"a0": ["twinkle"], "m1": ["spin"], "body": ["bob"]},
              "phase": ["m1"], "decay": [], "visible": ["m1"], "same": ["m1"]}
    frames = [frame(t, 0.2, err=0.1) for t in range(0, 1000, 16)]
    frames += [frame(1016, 4.0, "verifying", "evaluating evidence", err=3.0, commit=commit)]
    frames += [frame(t, 0.2, "verifying", "evaluating evidence", err=0.1) for t in range(1032, 3000, 16)]
    net = [{"t": 1000, "ok": True, "unchanged": False, "version": "v2", "activity": "verifying"}]
    res = lm.analyse_change(frames, net, 900, 3000, "reading")
    assert res["scene_commits"] == 1
    assert res["visible_resets"] == 1
    assert res["visible_reset_slots"] == ["m1"] and res["visible_reset_same_motion_slots"] == ["m1"]
    assert res["phase_reset_slots"] == ["m1"] and res["decay_reset_slots"] == []
    assert res["state_replaced_not_visible_count"] == 3
    assert res["state_replaced_slots"] == ["a0", "body", "m1"]
    assert res["state_replaced_kinds"] == {"a0": ["twinkle"], "body": ["bob"], "m1": ["spin"]}


# ---- the phase-restart sampler on a stand-in engine -----------------------------------------------------------------

STAND_IN = """() => {
  const slot = (anims, phases) => ({anims, animState: anims.map((_, i) => ({phase: phases[i] || 0})), opTarget: 1,
                                    pos: null, target: null});
  const engine = {sceneAt: 10, slots: new Map([
    ['wave', slot([{k: 'twinkle', amp: 0.1, period: 2}], [0])],           // a wave of absolute time: not visible
    ['spun', slot([{k: 'spin', speed: 1}], [2.0])],                       // wound 2 rad, back to 0: visible
    ['still', slot([{k: 'spin', speed: 1}], [0])],                        // phase already 0: not visible
    ['fresh', slot([{k: 'bob', amp: 1, period: 3, decay: 12}], [0])],     // 1 s old: 92 % left, not visible
    ['faded', slot([{k: 'bob', amp: 1, period: 3, decay: 2}], [0])],      // 1 s old: 61 % left, back to full: visible
    ['moved', slot([{k: 'orbit', speed: 1, r: 3}], [1.0])],               // another orbit: visible, motion changed
    ['hidden', Object.assign(slot([{k: 'spin', speed: 1}], [2.0]), {opTarget: 0})],   // not shown: not counted
  ])};
  window.__livingProbe = {engine, scene: {concept: 'one'}};
  window.__livingSampler.start();
}"""
COMMIT = """() => {
  const p = window.__livingProbe, e = p.engine;
  e.sceneAt = 11;                                                         // one second after the last commit
  for (const [name, s] of e.slots) {
    if (name === 'moved') s.anims = [{k: 'orbit', speed: 2, r: 3}];
    s.animState = s.anims.map(() => ({phase: 0}));
  }
  p.scene = {concept: 'two'};
}"""


def test_sampler_counts_a_visible_reset_only_for_a_wound_phase_or_a_faded_decay(new_page):
    page = new_page(400, 300)
    page.set_content("<main><p>stand-in</p></main>")
    page.evaluate(lm.SAMPLER_JS, lm.ENTITY)
    page.evaluate(STAND_IN)
    page.wait_for_timeout(200)
    page.evaluate(COMMIT)
    page.wait_for_timeout(200)
    page.evaluate("window.__livingSampler.stop()")
    commits = [f["commit"] for f in page.evaluate("window.__livingSampler.take()") if f.get("commit")]
    assert len(commits) == 1
    c = commits[0]
    assert c["concept"] == "two"
    assert c["restarted"] == ["wave", "spun", "still", "fresh", "faded", "moved"]
    assert c["visible"] == ["spun", "faded", "moved"]
    assert c["same"] == ["spun", "faded"]
    assert c["phase"] == ["spun", "moved"] and c["decay"] == ["faded"]
    assert c["kinds"]["wave"] == ["twinkle"] and c["kinds"]["faded"] == ["bob"]
    assert page.problems == []


# ---- the compare mode's texts ---------------------------------------------------------------------------------------

TEXT_A = {"label": "before", "vocabulary": {"phone": {"states": {"reading": {"composition": "reading", "tier": "A"}}}},
          "a11y": {"console": {"reading": {"entity": {"name": "Your Neuro agent: Reading sources. Show details"}}}},
          "transitions": {"phone": {"research": {"changes": [
              {"change": "searching -> reading", "visible_reset_slots": ["m1"], "ms_to_settle": 700}]}}},
          "layout": {"tablet": {"answer_arriving": {"largest_shift_sources": []}}}}
TEXT_B = {"label": "after",
          "vocabulary": {"phone": {"states": {"reading": {"composition": "reading-desk", "tier": "A"}}}},
          "a11y": {"console": {"reading": {"entity": {"name": "Reading"}}}},
          "transitions": {"phone": {"research": {"changes": [
              {"change": "searching -> reading", "visible_reset_slots": [], "ms_to_settle": 700}]}}},
          "layout": {"tablet": {"answer_arriving": {"largest_shift_sources": ["main#main"]}}},
          "census": {"phone": {"reading": {"entity": {"concept": "reading"}}}}}


def test_compare_prints_every_text_that_differs(tmp_path):
    rows = lm.compare_text(TEXT_A, TEXT_B)
    assert rows == [
        ("a11y.console.reading.entity.name", "Your Neuro agent: Reading sources. Show details", "Reading"),
        ("census.phone.reading.entity.concept", None, "reading"),
        ("layout.tablet.answer_arriving.largest_shift_sources", "(none)", "main#main"),
        ("transitions.phone.research.changes[searching -> reading].visible_reset_slots", "m1", "(none)"),
        ("vocabulary.phone.states.reading.composition", "reading", "reading-desk"),
    ]
    assert lm.compare_text(TEXT_A, TEXT_A) == []
    a, b = tmp_path / "a.json", tmp_path / "b.json"
    a.write_text(json.dumps(TEXT_A))
    b.write_text(json.dumps(TEXT_B))
    out = subprocess.run([sys.executable, str(SCRIPT), "--compare", str(a), str(b)], capture_output=True, text=True,
                         timeout=60, check=True).stdout.splitlines()
    assert "texts that differ (before -> after):" in out
    assert "vocabulary.phone.states.reading.composition: reading -> reading-desk" in out
    assert "census.phone.reading.entity.concept: absent -> reading" in out
    assert out[-1] == "1 numbers; 0 changed; 0 present on one side only; 5 texts differ"
