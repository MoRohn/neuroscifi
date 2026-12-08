"""The Growth view's Sleep card (S3-A; docs/sleep spec section 11) in a real browser under the real CSP, on a scratch
individual with an injected clock: the card is drawn from GET /api/sleep; when sleep is off it says what turning it
on will do; the switch asks to confirm turning on and turns off at once; Sleep now asks to confirm with the budget;
Wake does not ask; the disclosure edits the schedule, the intensity and the duration; every control is reached and
operated from the keyboard with a visible focus; axe finds nothing serious or critical; and nothing in the card is
decorative: every element is bound to a field of the record, and nothing changes unless the record changed.

The background gate and the scheduler check are fixed in this process (the console runs in a thread of it): the tests
never read the machine's audio, memory, timer or processes. The windows are in UTC and the page runs in UTC, so the
times the card shows are computed here independently."""
from contextlib import closing
from datetime import datetime, timezone
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect

import nav
from conftest import AXE, SHOTS
from neuroscifi.console.server import ConsoleServer
from neuroscifi.instance import store
from neuroscifi.resources import policy
from neuroscifi.sleep import cli, config, window

TOKEN = "e2e-sleep-token-" + "s" * 32
DAY0 = 1_799_971_200.0  # 2027-01-15 00:00 UTC, a Friday
NOW = DAY0 + 12 * 3600.0  # noon: no window open
CONTEXT = {"timezone_id": "UTC", "locale": "en-GB"}

# Every element of the card has a bound element at or above it, and each binding names a field of the record; the
# card's two wrappers (what is shown, and the disclosure) are the only elements without one.
BINDINGS = """() => {
  const card = document.getElementById('sleepCard');
  const unbound = [], fields = new Set();
  for (const el of card.querySelectorAll('*')) {
    if (el.matches('.sleepmain, .sleepfoldbox')) continue;
    const at = el.closest('[data-field]');
    if (!at || !card.contains(at)) unbound.push(el.outerHTML.slice(0, 80));
    if (el.dataset.field) fields.add(el.dataset.field);
  }
  return { unbound, fields: [...fields] };
}"""


class SleepConsole:
    def __init__(self, folder, clock, *, on=False):
        self.path = Path(folder) / "owner.sqlite"
        self.clock = clock
        with closing(store.create(self.path, DAY0 - 86400.0)) as db:
            config.save(db, config.SleepConfig(enabled=on, timezone="UTC"), DAY0 - 3600.0, by="owner:test")
        self.server = ConsoleServer(self.path, 0, token=TOKEN, clock=lambda: clock[0])
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = self.server.url
        self.base = f"http://127.0.0.1:{self.server.server_port}/"

    def record(self, page):
        response = page.request.get(self.base + "api/sleep", headers={"Authorization": f"Bearer {TOKEN}"})
        assert response.ok
        return response.json()

    def post(self, page, route, body=None):
        response = page.request.post(self.base + f"api/sleep/{route}", data=body or {},
                                     headers={"Authorization": f"Bearer {TOKEN}", "Origin": self.base[:-1]})
        assert response.ok, response.text()
        return response.json()

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def fixed(monkeypatch):
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
    monkeypatch.setattr(cli, "scheduler_running", lambda: False)


@pytest.fixture
def off(tmp_path, fixed):
    c = SleepConsole(tmp_path, [NOW])
    yield c
    c.close()


@pytest.fixture
def on(tmp_path, fixed):
    c = SleepConsole(tmp_path, [NOW], on=True)
    yield c
    c.close()


def when(t):
    """An instant as the card writes it (and `nsf sleep status`): "Fri 15 Jan 23:00", in UTC here."""
    return datetime.fromtimestamp(t, timezone.utc).strftime("%a %d %b %H:%M")


def open_growth(page, owner):
    page.goto(owner.url)
    nav.go(page, "growth")
    settle(page)


def settle(page):
    expect(page.locator("#sleepCard .sleepmain [data-field='state']")).to_have_count(1)
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    expect(page.locator(".sleepcard[aria-busy='true'], #sleepCard[aria-busy='true']")).to_have_count(0)


def field(rec, path):
    """The value at a data-field path of the record (KeyError when the record has no such field)."""
    value = rec
    for key in path.split("."):
        value = value[key]
    return value


def card_text(page):
    return page.locator("#sleepCard").inner_text()


# ---- what the card shows ------------------------------------------------------------------------------------------

def test_the_card_is_first_in_growth_and_says_what_turning_sleep_on_will_do(off, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, off)
    rec = off.record(page)
    assert rec["enabled"] is False and rec["state"] == "off"
    first = page.locator("#growth .card").first
    expect(first.locator("h2")).to_have_text("Sleep")
    expect(page.locator("#sleepCard [data-field='state']")).to_contain_text("Sleep is off.")
    nxt = rec["window"]["next"]
    expect(page.locator("#sleepCard [data-field='window.next']")).to_have_text(f"{when(nxt['start'])} to {when(nxt['end'])}")
    b = rec["budget"]
    said = page.locator("#sleepCard .sleepoff")
    expect(said).to_contain_text("When sleep is on, your Neuro agent works through the records already held")
    expect(said).to_contain_text(f"at most {b['minutes']} minutes of work and {b['tasks']} research tasks, no model "
                                 "calls and no money.")
    expect(said).to_contain_text("charged to the daily allowance for autonomous research")
    expect(said).to_contain_text("Nothing is applied without you")
    expect(page.locator("#sleepSwitch")).not_to_be_checked()
    expect(page.locator("#sleepNow")).to_be_disabled()
    expect(page.locator("#sleepNowWhy")).to_have_text("Not now: sleep is off.")
    for place in ("report", "agenda", "policies"):          # null: nothing at all, no placeholder
        box = page.locator(f"#sleepCard [data-place='{place}']")
        expect(box).to_be_hidden()
        assert box.evaluate("e => e.childElementCount === 0 && e.textContent === ''")
    expect(page.locator("#sleepCard [data-field='history']")).to_contain_text("No cycle has run yet.")
    # no scheduler and no fallen-back zone is said only once sleep is on (nothing would run it)
    expect(page.locator("#sleepCard [data-field='scheduler']")).to_have_count(0)
    SHOTS.mkdir(exist_ok=True)
    page.locator(".sleepcard").screenshot(path=str(SHOTS / "console-sleep-off.png"))
    assert not page.problems, page.problems


def test_the_switch_asks_before_turning_on_and_turns_off_at_once(off, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, off)
    page.locator(".sleepcard label.switch").click()
    dialog = page.locator("#confirmDialog")
    expect(dialog).to_be_visible()
    expect(page.locator("#confirmTitle")).to_have_text("Turn sleep on?")
    text = page.locator("#confirmText")
    rec = off.record(page)
    nxt = rec["window"]["next"]
    expect(text).to_contain_text(f"Next window: {when(nxt['start'])} to {when(nxt['end'])}.")
    expect(text).to_contain_text("at most 90 minutes of work, 8 research tasks, 400 requests and 40 MB, no model calls "
                                 "and no money")
    expect(text).to_contain_text("Nothing is applied without you")
    page.locator("#confirmCancel").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("#sleepSwitch")).not_to_be_checked()
    expect(page.locator("#sleepStatus")).to_have_text("Sleep stays off. Nothing was saved.")
    assert off.record(page) == rec                                  # nothing saved
    page.locator(".sleepcard label.switch").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#sleepStatus")).to_have_text("Sleep is on, recorded with the time.")
    rec = off.record(page)
    assert rec["enabled"] is True and rec["settings"]["set_by"] == "owner:console" and rec["settings"]["set_at"] == NOW
    expect(page.locator("#sleepSwitch")).to_be_checked()
    expect(page.locator("#sleepCard [data-field='state']")).to_contain_text("Sleep is on. No cycle is open now.")
    expect(page.locator("#sleepNow")).to_be_enabled()
    expect(page.locator("#sleepCard [data-field='scheduler']")).to_contain_text("Nothing on your machine starts sleep")
    expect(page.locator("#sleepCard .sleepoff")).to_have_count(0)
    page.locator(".sleepcard label.switch").click()                 # off: no question
    expect(dialog).to_be_hidden()
    expect(page.locator("#sleepStatus")).to_have_text("Sleep is off.")
    assert off.record(page)["enabled"] is False
    expect(page.locator("#sleepSwitch")).not_to_be_checked()
    assert not page.problems, page.problems


def test_sleep_now_asks_with_the_budget_and_wake_does_not(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)
    page.locator("#sleepNow").click()
    expect(page.locator("#confirmTitle")).to_have_text("Start a sleep cycle now?")
    text = page.locator("#confirmText")
    expect(text).to_contain_text("lasts at most 90 minutes, with at most 90 minutes of work, 8 research tasks, 400 "
                                 "requests and 40 MB, no model calls and no money.")
    expect(text).to_contain_text("charged to the daily allowance for autonomous research")
    expect(text).to_contain_text("Wake ends the cycle at any time")
    expect(text).to_contain_text("Nothing on your machine runs sleep on its own now")
    page.locator("#confirmCancel").click()
    assert on.record(page)["cycle"] is None
    page.locator("#sleepNow").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#sleepStatus")).to_contain_text("A cycle was started. It ends by Fri 15 Jan 13:30 at the latest.")
    rec = on.record(page)
    assert rec["state"] == "running" and rec["cycle"]["trigger"] == "manual"
    expect(page.locator("#sleepCard [data-field='state']")).to_contain_text("Asleep")
    expect(page.locator("#sleepCard [data-field='cycle.ends_at']")).to_have_text(when(rec["cycle"]["ends_at"]))
    expect(page.locator("#sleepCard [data-field='cycle.opened_at']")).to_have_text(
        f"{when(NOW)}, started by you (Sleep now)")
    for word in ("Wake", "Pause", "Cancel"):
        expect(page.locator(f"#sleep{word}")).to_be_visible()
    expect(page.locator("#sleepResume")).to_have_count(0)
    expect(page.locator("#sleepNow")).to_have_count(0)
    page.locator(".sleepcard details.sleepfold").evaluate("e => e.open = true")
    meters = page.locator("#sleepCard [data-field='spent'] .meter")
    expect(meters).to_have_count(4)
    expect(meters.nth(0).locator(".meterval")).to_have_text("0 of 90 min")
    expect(meters.nth(0).locator(".meterfoot")).to_have_text("90.0 minutes left in this cycle")
    expect(meters.nth(1).locator(".meterval")).to_have_text("0 of 8")
    SHOTS.mkdir(exist_ok=True)
    page.locator(".sleepcard").screenshot(path=str(SHOTS / "console-sleep-on.png"))
    page.locator("#sleepWake").click()                               # no question
    expect(page.locator("#confirmDialog")).to_be_hidden()
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is closing: the next pass ends it.")
    assert on.record(page)["state"] == "closing"
    expect(page.locator("#sleepCard [data-field='state']")).to_contain_text("Closing")
    expect(page.locator("#sleepWake")).to_have_count(0)
    expect(page.locator("#sleepCancel")).to_be_visible()
    assert not page.problems, page.problems


def test_pause_and_resume_follow_the_state(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    open_growth(page, on)
    page.locator("#sleepPause").click()
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is paused.")
    expect(page.locator("#sleepResume")).to_be_visible()
    expect(page.locator("#sleepPause")).to_have_count(0)
    page.locator("#sleepResume").click()
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is asleep.")
    page.locator("#sleepCancel").click()
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is cancelled.")
    expect(page.locator("#sleepCard [data-field='history']")).to_contain_text("Cancelled: it was cancelled")
    assert on.record(page)["cycle"] is None
    assert not page.problems, page.problems


def test_a_refusal_is_said_in_words_with_its_word(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)
    on.post(page, "now")                      # another place opened a cycle: the page still offers Sleep now
    page.locator("#sleepNow").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#sleepStatus")).to_have_text("No cycle was started: a cycle is already open (cycle_open).")
    expect(page.locator("#sleepWake")).to_be_visible()      # the card was read again
    assert not [p for p in page.problems if "409" not in p], page.problems


def test_the_disclosure_edits_schedule_intensity_and_duration(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)
    fold = page.locator(".sleepcard details.sleepfold")
    expect(fold.locator("#sleepSettings")).to_be_hidden()
    fold.locator("summary").click()
    expect(page.locator("#sleepFrom-mon")).to_have_value("23:00")
    page.locator("#sleepOn-sun").uncheck()
    expect(page.locator("#sleepFrom-sun")).to_be_disabled()
    page.locator("#sleepFrom-mon").fill("22:30")
    page.locator("#sleepIntensity").select_option("deep")
    page.locator("#sleepDuration").fill("120")
    page.locator("#sleepSave").click()
    expect(page.locator("#sleepStatus")).to_contain_text("Saved. Next window: ")
    st = on.record(page)["settings"]
    assert st["schedule"]["sun"] is None and st["schedule"]["mon"] == ["22:30", "06:00"]
    assert st["intensity"] == "deep" and st["duration_minutes"] == 120 and st["set_by"] == "owner:console"
    expect(page.locator("#sleepCard [data-field='settings.cap_minutes']")).to_contain_text("Now: 120 minutes.")
    page.locator("#sleepDuration").fill("0")
    page.locator("#sleepSave").click()
    expect(page.locator("#sleepStatus")).to_have_text(
        "The settings were not saved: the longest cycle is a whole number of minutes from 1 to 1440, or empty "
        "(bad_duration).")
    assert on.record(page)["settings"]["duration_minutes"] == 120
    page.locator("#sleepUndo").click()
    expect(page.locator("#sleepDuration")).to_have_value("120")
    expect(page.locator("#sleepStatus")).to_have_text("Changes undone: the fields show the saved settings.")
    page.locator("#sleepSave").click()
    expect(page.locator("#sleepStatus")).to_have_text("Nothing to save: the fields show the saved settings.")
    assert not [p for p in page.problems if "400" not in p], page.problems


def test_the_warnings_are_said_plainly(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    with closing(store.open_existing(on.path)) as db:     # a zone this machine does not know (saved by hand)
        config.save(db, config.SleepConfig(enabled=True, timezone="Nowhere/Atlantis"), NOW - 60, by="owner:test")
    open_growth(page, on)
    rec = on.record(page)
    assert rec["settings"]["zone_warning"] == "zone_unknown" and rec["scheduler"] is False
    expect(page.locator("#sleepCard [data-field='settings.zone_warning']")).to_contain_text(
        "The time zone you named is not known on your machine, so the window is read in UTC")
    expect(page.locator("#sleepCard [data-field='scheduler']")).to_contain_text(
        "Nothing on your machine starts sleep on its own")
    expect(page.locator("#sleepCard [data-field='autonomy_on']")).to_contain_text("Autonomous research is off")
    assert window.WARNINGS and not page.problems, page.problems


# ---- the keyboard path --------------------------------------------------------------------------------------------

def focus_ring(page):
    return page.evaluate("""() => { const e = document.activeElement; const target = e.matches('label.switch input')
        ? e.nextElementSibling : e; const s = getComputedStyle(target);
        return { id: e.id, tag: e.tagName, outline: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 }; }""")


def test_every_control_is_reached_and_operated_from_the_keyboard(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    open_growth(page, on)
    page.locator(".sleepcard details.sleepfold").evaluate("e => e.open = true")
    controls = page.evaluate("""() => [...document.querySelectorAll(
        '#sleepCard :is(button, input, select, summary, [tabindex="0"])')]
        .filter(e => !e.disabled && e.offsetParent !== null).map(e => e.id || e.tagName)""")
    page.locator("#h-sleep").evaluate("e => { e.tabIndex = -1; e.focus(); }")
    seen = []
    for _ in range(len(controls) * 3):
        page.keyboard.press("Tab")
        ring = focus_ring(page)
        if not page.evaluate("document.getElementById('sleepCard').contains(document.activeElement)"):
            break
        assert ring["outline"], ring              # the focus is visible on every control of the card
        if not seen or seen[-1] != (ring["id"] or ring["tag"]):    # a time field's hour and minute are one control
            seen.append(ring["id"] or ring["tag"])
    assert seen == controls, (seen, controls)
    page.locator("#sleepPause").focus()          # operated from the keyboard: Pause, then Resume, then Wake
    page.keyboard.press("Enter")
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is paused.")
    page.locator("#sleepResume").focus()
    page.keyboard.press("Space")
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is asleep.")
    page.locator("#sleepWake").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is closing: the next pass ends it.")
    page.locator("#sleepSwitch").focus()          # the switch: Space asks, Escape keeps it on... (it is on: off now)
    page.keyboard.press("Space")
    expect(page.locator("#sleepStatus")).to_have_text("Sleep is off, and the open cycle was cancelled.")
    expect(page.locator("#sleepSwitch")).not_to_be_checked()
    page.locator("#sleepSwitch").focus()
    page.keyboard.press("Space")
    expect(page.locator("#confirmDialog")).to_be_visible()
    page.keyboard.press("Escape")
    expect(page.locator("#confirmDialog")).to_be_hidden()
    expect(page.locator("#sleepSwitch")).to_be_focused()
    expect(page.locator("#sleepSwitch")).not_to_be_checked()
    page.keyboard.press("Space")
    page.keyboard.press("Tab")                    # the dialog opens on Cancel; Tab reaches the confirm button
    expect(page.locator("#confirmOk")).to_be_focused()
    page.keyboard.press("Enter")
    expect(page.locator("#sleepStatus")).to_have_text("Sleep is on, recorded with the time.")
    page.locator("#sleepNow").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#confirmDialog")).to_be_visible()
    page.keyboard.press("Tab")
    page.keyboard.press("Enter")
    expect(page.locator("#sleepStatus")).to_contain_text("A cycle was started.")
    assert on.record(page)["state"] == "running"
    assert not page.problems, page.problems


# ---- nothing decorative -------------------------------------------------------------------------------------------

def test_nothing_in_the_card_is_decorative(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    on.post(page, "pause")
    open_growth(page, on)
    page.locator(".sleepcard details.sleepfold").evaluate("e => e.open = true")
    # opening the disclosure turns its marker (the owner's own action); once that ends, nothing in the card moves
    page.evaluate("Promise.all(document.getElementById('sleepCard').getAnimations({ subtree: true }).map(a => a.finished))")
    rec = on.record(page)
    out = page.evaluate(BINDINGS)
    assert out["unbound"] == [], out["unbound"]
    for path in out["fields"]:
        field(rec, path)                          # every binding names a field of the record
    assert {"state", "cycle", "cycle.phase", "cycle.ends_at", "enabled", "history", "spent", "settings.schedule",
            "settings.intensity", "report", "agenda", "policies"} <= set(out["fields"])
    moving = page.evaluate("""document.getElementById('sleepCard').getAnimations({ subtree: true }).map(a =>
        `${a.effect?.target?.outerHTML?.slice(0, 80)} ${a.transitionProperty ?? a.animationName ?? ''} ${a.playState}`)""")
    assert moving == [], moving
    before = page.locator("#sleepCard").inner_html()
    nav.go(page, "memory")                         # the card is read again on the next visit; the record is the same
    nav.go(page, "growth")
    settle(page)
    assert on.record(page) == rec
    assert page.locator("#sleepCard").inner_html() == before
    on.post(page, "resume")                        # the record changed: the card changes with it
    nav.go(page, "memory")
    nav.go(page, "growth")
    settle(page)
    expect(page.locator("#sleepCard [data-field='state']")).to_contain_text("Asleep")
    assert page.locator("#sleepCard").inner_html() != before
    assert not page.problems, page.problems


def test_the_card_is_polled_and_redrawn_only_when_the_record_changes(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    page.clock.install()
    open_growth(page, on)
    before = page.locator("#sleepCard").inner_html()
    page.evaluate("document.querySelector('#sleepCard .sleepmain').dataset.mark = '1'")
    page.clock.run_for(16_000)                     # one poll, the same record: the very same nodes stay
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    assert page.locator("#sleepCard .sleepmain [data-field='state']").count() == 1
    assert page.locator("#sleepCard").inner_html().replace(' data-mark="1"', "") == before
    on.post(page, "now")
    page.clock.run_for(16_000)
    expect(page.locator("#sleepCard [data-field='state']")).to_contain_text("Asleep")
    assert not page.problems, page.problems


# ---- axe ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(390, 844), (1280, 900)], ids=["phone", "desktop"])
def test_sleep_axe(on, new_page, size, theme):
    page = new_page(*size, bypass_csp=True, **CONTEXT)   # only so axe can be injected
    page.add_init_script(f"localStorage.setItem('nsf.theme', '{theme}')")
    on.post(page, "now")
    open_growth(page, on)
    page.locator(".sleepcard details").evaluate_all("els => els.forEach(e => e.open = true)")
    page.add_script_tag(path=str(AXE))
    scan = """axe.run(document.querySelector('.sleepcard'),{resultTypes:['violations']}).then(r =>
        r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' ')).slice(0,5)})))"""
    bad = [v for v in page.evaluate(scan) if v["impact"] in ("serious", "critical")]
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    SHOTS.mkdir(exist_ok=True)
    page.locator(".sleepcard").screenshot(path=str(SHOTS / f"console-sleep-{theme}-{size[0]}.png"))
    page.locator("#sleepWake").click()
    page.locator(".sleepcard label.switch").click()        # off at once
    expect(page.locator("#sleepSwitch")).not_to_be_checked()
    page.locator(".sleepcard label.switch").click()        # on asks: the dialog is scanned too
    expect(page.locator("#confirmDialog")).to_be_visible()
    dialog = page.evaluate("""axe.run(document.getElementById('confirmDialog'),{resultTypes:['violations']}).then(r =>
        r.violations.filter(v => ['serious','critical'].includes(v.impact)).map(v => v.id))""")
    page.keyboard.press("Escape")
    off = [v for v in page.evaluate(scan) if v["impact"] in ("serious", "critical")]
    assert bad == [] and dialog == [] and off == [], (bad, dialog, off)
    assert not page.problems, page.problems
