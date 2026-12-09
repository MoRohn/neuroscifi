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


def test_springs_settle_against_the_tail_so_a_running_animation_is_not_an_unsettled_change():
    # the springs close a 3-unit error by 1400 ms; a slot that keeps animating then lags its own moving target by up
    # to 0.7 units, in waves, until the next change: settled at 1400 ms, not at the last wave over 0.5
    net = [{"t": 1000, "ok": True, "unchanged": False, "version": "v2", "activity": "verifying"}]
    frames = [frame(t, 0.2, err=0.1) for t in range(0, 1000, 16)]
    frames += [frame(t, 4.0, "verifying", "evaluating evidence", err=3.0) for t in range(1016, 1400, 16)]
    frames += [frame(t, 0.2, "verifying", "evaluating evidence", err=0.7 if (t // 450) % 2 else 0.3)
               for t in range(1400, 3000, 16)]
    res = lm.analyse_change(frames, net, 900, 3000, "reading")
    assert res["ms_to_settle_springs"] == 400


def test_springs_settle_gives_no_number_without_a_frame_in_the_tail():
    # the page stopped painting at 1200 ms of a window that ends at 3000: nothing tells what calm is
    net = [{"t": 1000, "ok": True, "unchanged": False, "version": "v2", "activity": "verifying"}]
    frames = [frame(t, 0.2, err=0.1) for t in range(0, 1000, 16)]
    frames += [frame(t, 4.0, "verifying", "evaluating evidence", err=3.0) for t in range(1016, 1100, 16)]
    frames += [frame(t, 0.2, "verifying", "evaluating evidence", err=0.1) for t in range(1100, 1200, 16)]
    res = lm.analyse_change(frames, net, 900, 3000, "reading")
    assert res["ms_to_settle_springs"] is None
    assert res["springs_settle_note"].startswith("no frame was sampled")


def test_a_slot_replaced_after_the_scene_change_counts_as_replaced_not_as_another_commit():
    # since L2a a changed slot takes its definition after its role's delay: the sampler reports it on a later frame
    late = {"concept": "evaluating evidence", "restarted": ["a0"], "kinds": {"a0": ["twinkle"]},
            "phase": [], "decay": [], "visible": [], "same": [], "late": True}
    first = {"concept": "evaluating evidence", "restarted": [], "kinds": {}, "phase": [], "decay": [], "visible": [],
             "same": []}
    frames = [frame(t, 0.2, err=0.1) for t in range(0, 1000, 16)]
    frames += [frame(1016, 4.0, "verifying", "evaluating evidence", err=3.0, commit=first)]
    frames += [frame(1144, 4.0, "verifying", "evaluating evidence", err=3.0, commit=late)]
    frames += [frame(t, 0.2, "verifying", "evaluating evidence", err=0.1) for t in range(1160, 3000, 16)]
    net = [{"t": 1000, "ok": True, "unchanged": False, "version": "v2", "activity": "verifying"}]
    res = lm.analyse_change(frames, net, 900, 3000, "reading")
    assert res["scene_commits"] == 1 and res["ms_to_commit"] == 16
    assert res["state_replaced_slots"] == ["a0"]


# ---- springs settle through the real sampler on a stand-in engine ---------------------------------------------------

# The stand-in's one slot has a gap |pos - target| that follows the scenario over time (ms after t0); its drawn path
# moves with it, so the sampler sees both the figure and the engine. The change arrives at 500 ms (late: 1500), the
# window is 400-2000 ms, so its last 0.7 s starts at 1300 ms.
GAPS = """{
  clean: (t) => t < 500 ? 0.1 : t < 900 ? 3.0 : (Math.floor(t / 150) % 2 ? 0.7 : 0.3),   // closes, then lags in waves
  stuck: (t) => t < 500 ? 0.1 : 3.0,                                                       // never closes
  oscillating: (t) => t < 500 ? 0.1 : (Math.floor(t / 100) % 2 ? 3.0 : 0.1),              // swings to the end
  late_jump: (t) => t < 500 ? 0.1 : t < 900 ? 3.0 : t < 1500 ? 0.1 : 3.0,                  // calm, then jumps
  late_arrival: (t) => t < 1500 ? 0.1 : t < 1700 ? 3.0 : 0.1,                              // arrives in the tail
  // at the scale of real changes (their largest gap is 9-62 units): a 60-unit change, then
  big_clean: (t) => t < 500 ? 0.1 : t < 900 ? 60 : (Math.floor(t / 150) % 2 ? 0.7 : 0.3),  // closes, lags in waves
  big_stuck_12: (t) => t < 500 ? 0.1 : t < 900 ? 60 : 12,                                  // stays 12 units off
  big_oscillating_14: (t) => t < 500 ? 0.1 : t < 900 ? 60 : (Math.floor(t / 100) % 2 ? 14 : 0),   // swings 0..14
  big_stuck_24: (t) => t < 500 ? 0.1 : t < 900 ? 60 : 24,                                  // stays 24 units off
}"""
SCENARIO = """([name, pending]) => {
  const gap = (%s)[name];
  const t0 = performance.now() + 50;
  const now = () => gap(performance.now() - t0);
  const slot = {anims: [], animState: [], opTarget: 1, pending: pending ? {key: 'x'} : null,
                get pos() { return [now()]; }, get target() { return [0]; }};
  window.__livingProbe = {engine: {sceneAt: 0, slots: new Map([['x', slot]])}, scene: {concept: name}};
  const path = document.querySelector('.nsf-presence path');
  const draw = () => { const g = now(); path.setAttribute('d', `M ${10 * g} 10 L ${10 * g + 1} 11`);
    if (performance.now() - t0 < 2150) requestAnimationFrame(draw); };
  draw();
  window.__livingSampler.take();
  window.__livingSampler.start();
  return t0;
}""" % GAPS


def run_gap(page, name, pending=False):
    t0 = page.evaluate(SCENARIO, [name, pending])
    page.wait_for_timeout(2300)
    page.evaluate("window.__livingSampler.stop()")
    frames = page.evaluate("window.__livingSampler.take()")
    arrive = t0 + (1500 if name == "late_arrival" else 500)
    net = [{"t": arrive, "ok": True, "unchanged": False, "version": "v2", "activity": "verifying"}]
    return lm.analyse_change(frames, net, t0 + 400, t0 + 2000, "reading")


@pytest.fixture
def gap_page(new_page):
    page = new_page(400, 300)
    page.set_content('<div class="nsf-presence"><svg viewBox="0 0 100 100"><path data-slot="x" d="M 1 10 L 2 11"/>'
                     '</svg></div>')
    page.evaluate(lm.SAMPLER_JS, lm.ENTITY)
    yield page
    assert page.problems == []


@pytest.mark.parametrize("name, peak", [("clean", 3.0), ("big_clean", 60.0)])
def test_springs_settle_gives_its_time_for_a_change_that_closes_while_a_slot_keeps_lagging(gap_page, name, peak):
    res = run_gap(gap_page, name)
    assert res["springs_settle_note"] is None
    assert 390 <= res["ms_to_settle_springs"] <= 450, res    # the gap closes 400 ms after the arrival
    assert res["springs_tail_err_max"] == 0.7 and res["springs_calm_threshold"] == 0.875
    assert res["springs_peak_err"] == peak
    assert res["slots_pending_at_end"] == []


def test_sampler_names_a_slot_still_pending_at_the_window_end(gap_page):
    # L2a: a slot whose new definition has not been taken yet (`pending`) is named; the number itself is not blanked
    res = run_gap(gap_page, "clean", pending=True)
    assert res["slots_pending_at_end"] == ["x"]
    assert 390 <= res["ms_to_settle_springs"] <= 450, res


@pytest.mark.parametrize("name, reason", [
    ("stuck", "the tail still holds the change"),
    ("oscillating", "the tail still holds the change"),
    ("late_jump", "the tail still holds the change"),
    ("late_arrival", "arrived inside the hold's last 0.7 s"),
    # under half of the 60-unit peak, so only the absolute cap (5 units) blanks them
    ("big_stuck_12", "above 5 units"),
    ("big_oscillating_14", "above 5 units"),
    ("big_stuck_24", "above 5 units"),
])
def test_springs_settle_gives_no_number_when_the_tail_cannot_tell_calm(gap_page, name, reason):
    res = run_gap(gap_page, name, pending=name == "stuck")
    assert res["ms_to_settle_springs"] is None, res          # never a small number
    assert reason in res["springs_settle_note"]
    assert res["springs_calm_threshold"] is not None and res["springs_tail_err_max"] is not None
    if name == "stuck":
        assert res["slots_pending_at_end"] == ["x"]          # a slot still waiting for its definition is named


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
    // L2a: takes its new definition 100 ms after the scene change; born 5 s ago, its decay (2 s) had faded to 8 %
    ['tardy', Object.assign(slot([{k: 'bob', amp: 1, period: 3, decay: 2}], [0]), {bornAt: performance.now() / 1000 - 5})],
  ])};
  window.__livingProbe = {engine, scene: {concept: 'one'}};
  window.__livingSampler.start();
}"""
COMMIT = """() => {
  const p = window.__livingProbe, e = p.engine;
  e.sceneAt = 11;                                                         // one second after the last commit
  for (const [name, s] of e.slots) {
    if (name === 'tardy') continue;
    if (name === 'moved') s.anims = [{k: 'orbit', speed: 2, r: 3}];
    s.animState = s.anims.map(() => ({phase: 0}));
  }
  p.scene = {concept: 'two'};
  setTimeout(() => { const s = e.slots.get('tardy'); s.animState = s.anims.map(() => ({phase: 0}));
                     s.bornAt = performance.now() / 1000; }, 100);
}"""


def test_sampler_counts_a_visible_reset_only_for_a_wound_phase_or_a_faded_decay(new_page):
    page = new_page(400, 300)
    page.set_content("<main><p>stand-in</p></main>")
    page.evaluate(lm.SAMPLER_JS, lm.ENTITY)
    page.evaluate(STAND_IN)
    page.wait_for_timeout(200)
    page.evaluate(COMMIT)
    page.wait_for_timeout(400)
    page.evaluate("window.__livingSampler.stop()")
    commits = [f["commit"] for f in page.evaluate("window.__livingSampler.take()") if f.get("commit")]
    assert len(commits) == 2
    c, late = commits
    assert late["late"] is True and late["restarted"] == ["tardy"]    # seen inside the 300 ms the probe stays open
    assert late["visible"] == ["tardy"] and late["decay"] == ["tardy"]  # its own age (bornAt), not the scene's
    assert c.get("late") is False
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
