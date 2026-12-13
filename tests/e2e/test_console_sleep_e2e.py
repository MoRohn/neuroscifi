"""The Growth view's Sleep card (S3-A; docs/sleep spec section 11) in a real browser under the real CSP, on a scratch
individual with an injected clock: the card is drawn from GET /api/sleep; when sleep is off it says what turning it
on will do; the switch asks to confirm turning on and turns off at once; Sleep now asks to confirm with the budget;
Wake does not ask; the disclosure edits the schedule, the intensity and the duration; every control is reached and
operated from the keyboard with a visible focus; axe finds nothing serious or critical; and nothing in the card is
decorative: every element is bound to a field of the record, and nothing changes unless the record changed.

The background gate and the scheduler check are fixed in this process (the console runs in a thread of it): the tests
never read the machine's audio, memory, timer or processes. The windows are in UTC and the page runs in UTC, so the
times the card shows are computed here independently.

Round 2: the last report (grouped by phase, each line in the terminal's words, its references behind "Details", the
steps under "Technical detail"), the agenda and the candidate policies, drawn from a full cycle run with the sleep test
kit (tests/sleep/sleep_testkit.py), and their true empty states: sleep on with no cycle closed, a cycle that admitted
nothing, a cancelled cycle (no report), and measures that were not observed or not recorded."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sys
import threading
from pathlib import Path

import pytest
from playwright.sync_api import expect

import nav
from conftest import AXE, SHOTS
from neuroscifi.console import server as console_server
from neuroscifi.console.server import ConsoleServer
from neuroscifi.instance import store
from neuroscifi.resources import policy
from neuroscifi.sleep import cli, config, window

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sleep"))
import sleep_testkit as kit  # noqa: E402

TOKEN = "e2e-sleep-token-" + "s" * 32
DAY0 = 1_799_971_200.0  # 2027-01-15 00:00 UTC, a Friday
NOW = DAY0 + 12 * 3600.0  # noon: no window open
CONTEXT = {"timezone_id": "UTC", "locale": "en-GB"}
NO_PASS = ("Nothing on your machine runs that pass now, so it stays closing until nsf start runs or the "
           "sleep timer is turned on.")
NO_SCHEDULER = ("Nothing on your machine starts sleep by itself yet, so no cycle will run. Run nsf start, "
                "or ask whoever set up your machine to turn on the sleep timer.")
SCHEDULER_UNKNOWN = ("Sleep cannot tell whether anything starts it on your machine. If no cycle ever runs, start nsf "
                     "start.")
DAMAGED = ("Your saved sleep settings were damaged, so sleep is off and the defaults are shown. Turning sleep on saves "
           "the settings shown below.")
AFTER = kit.T0 + 3 * 3600.0  # the test kit's window (08:00 to 10:00 UTC) is over: the cycle closed

# Every element of the card that shows text or a box carries its own data-field, naming a field of the record; only
# a structural tag (a list or its item, a table's part, a label, a disclosure or its summary) may go without, and only
# inside a bound element, whose text it shows. The card's two wrappers (what is shown, and the disclosure) are the
# only elements with neither.
STRUCTURAL = ["UL", "LI", "TABLE", "CAPTION", "THEAD", "TBODY", "TR", "TH", "TD", "LABEL", "DL", "DT", "DD", "DETAILS",
              "SUMMARY", "LEGEND"]
BINDINGS = """(structural) => {
  const card = document.getElementById('sleepCard');
  const unbound = [], fields = new Set();
  for (const el of card.querySelectorAll('*')) {
    if (el.matches('.sleepmain, .sleepfoldbox')) continue;
    if (el.dataset.field) { fields.add(el.dataset.field); continue; }
    const at = el.parentElement.closest('[data-field]');
    if (!structural.includes(el.tagName) || !at || !card.contains(at)) unbound.push(el.outerHTML.slice(0, 80));
  }
  return { unbound, fields: [...fields] };
}"""


def bindings(page):
    return page.evaluate(BINDINGS, STRUCTURAL)


class SleepConsole:
    def __init__(self, folder, clock, *, on=False, prepare=None, zone="UTC"):
        """`prepare(db)`: the individual is made by it instead (a full cycle with the test kit)."""
        self.path = Path(folder) / "owner.sqlite"
        self.clock = clock
        if prepare is None:
            with closing(store.create(self.path, DAY0 - 86400.0)) as db:
                config.save(db, config.SleepConfig(enabled=on, timezone=zone), DAY0 - 3600.0, by="owner:test")
        else:
            with closing(kit.create(self.path)) as db:
                prepare(db)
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
    """The machine as the console sees it: the gate open, and {"scheduler": False}: nothing runs sleep (a test may
    change it; the console's minute-long keeping of that answer is off here, so a change is seen at once)."""
    machine = {"scheduler": False}
    monkeypatch.setattr(policy, "background_gate", lambda *a, **k: {"allowed": True, "reason": None, "why": None})
    monkeypatch.setattr(cli, "scheduler_running", lambda: machine["scheduler"])
    monkeypatch.setattr(console_server, "SLEEP_SCHEDULER_SECONDS", 0.0)
    return machine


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


def full_cycle(monkeypatch, kids=(3, 4)):
    """A full scheduled cycle with the sleep test kit: research for `kids`; the first task ends with a page and a pdf
    and kept knowledge, the others with no source recorded."""
    def prepare(db):
        kit.sleep_on(db)
        kit.research_on(db, monkeypatch, kids=kids)

        def end(n):
            if n == 1:
                for i, (task, *_) in enumerate(kit.tasks(db)):
                    kit.finish(db, task, consolidation={"provisional": [kids[0]]} if i == 0 else None,
                               sources=("page", "pdf") if i == 0 else ())
        kit.run_cycle(db, kit.T0 + 60, until=end)
    return prepare


@pytest.fixture
def slept(tmp_path, fixed, monkeypatch):
    c = SleepConsole(tmp_path, [AFTER], prepare=full_cycle(monkeypatch))
    yield c
    c.close()


@pytest.fixture
def idle_cycle(tmp_path, fixed, monkeypatch):
    """A cycle that admitted nothing (no knowledge to research): it closes with nothing left to do."""
    c = SleepConsole(tmp_path, [AFTER], prepare=full_cycle(monkeypatch, kids=()))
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
    expect(page.locator("#sleepCard .sleepmain p.sleepstate")).to_have_count(1)
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    expect(page.locator(".sleepcard[aria-busy='true'], #sleepCard[aria-busy='true']")).to_have_count(0)


def field(rec, path):
    """The value at a data-field path of the record (KeyError when the record has no such field)."""
    value = rec
    for key in path.split("."):
        value = value[int(key)] if isinstance(value, list) else value[key]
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
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("Sleep is off.")
    nxt = rec["window"]["next"]
    expect(page.locator("#sleepCard [data-field='window.next']")).to_have_text(f"{when(nxt['start'])} to {when(nxt['end'])}")
    expect(page.locator("#sleepCard [data-field='window'] dt")).to_have_text("If you turn it on, the first window")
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
    for place in ("report", "agenda", "policies"):          # off and nothing ever ran: the card stays short
        box = page.locator(f"#sleepCard [data-place='{place}']")
        expect(box).to_be_hidden()
        assert box.evaluate("e => e.childElementCount === 0 && e.textContent === ''")
    expect(page.locator("#sleepCard .sleepmain > div[data-field='history']")).to_contain_text("No cycle has run yet.")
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
    expect(text).to_contain_text("Nothing on your machine starts sleep by itself yet, so no cycle will run until "
                                 "nsf start runs or the sleep timer is turned on.")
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
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("Sleep is on. No cycle is open now.")
    expect(page.locator("#sleepNow")).to_be_enabled()
    expect(page.locator("#sleepCard p[data-field='scheduler']").first).to_have_text("Attention " + NO_SCHEDULER)
    expect(page.locator("#sleepCard [data-field='window'] dt")).to_have_text("Next window")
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
    expect(text).to_contain_text("Nothing on your machine starts sleep by itself yet, so the cycle waits until "
                                 "nsf start runs or the sleep timer is turned on.")
    page.locator("#confirmCancel").click()
    assert on.record(page)["cycle"] is None
    page.locator("#sleepNow").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#sleepStatus")).to_contain_text("A cycle was started. It ends by Fri 15 Jan 13:30 at the latest.")
    rec = on.record(page)
    assert rec["state"] == "running" and rec["cycle"]["trigger"] == "manual" and rec["scheduler"] is False
    # nothing runs the cycle: never "working" (M2)
    expect(page.locator("#sleepCard p.sleepstate")).to_have_text(
        "Open A cycle is open, but nothing on your machine runs it now.")
    expect(page.locator("#sleepCard p.sleepstate span[data-field='scheduler']")).to_have_count(1)
    expect(page.locator("#sleepCard [data-field='cycle.phase']")).to_have_text("not started yet")
    expect(page.locator("#sleepCard .sleepmain > div[data-field='history'] td").nth(2)).to_have_text(
        "Open, but nothing runs it")
    expect(page.locator("#sleepCard [data-field='cycle.ends_at']")).to_have_text(when(rec["cycle"]["ends_at"]))
    expect(page.locator("#sleepCard [data-field='cycle.opened_at']")).to_have_text(
        f"{when(NOW)}, {rec['words']['triggers']['manual']}")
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
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is closing: the next pass ends it. " + NO_PASS)
    assert on.record(page)["state"] == "closing"
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("Closing")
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
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is working again.")
    page.locator("#sleepCancel").click()
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is cancelled.")
    expect(page.locator("#sleepCard .sleepmain > div[data-field='history']")).to_contain_text("Cancelled: you cancelled it")
    assert on.record(page)["cycle"] is None
    assert not page.problems, page.problems


def test_a_refusal_is_said_in_words_without_its_word(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)
    on.post(page, "now")                      # another place opened a cycle: the page still offers Sleep now
    page.locator("#sleepNow").click()
    page.locator("#confirmOk").click()
    expect(page.locator("#sleepStatus")).to_have_text("No cycle was started: a cycle is already open.")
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
        "The settings were not saved: the longest cycle is a whole number of minutes from 1 to 1440, or empty.")
    assert on.record(page)["settings"]["duration_minutes"] == 120
    page.locator("#sleepUndo").click()
    expect(page.locator("#sleepDuration")).to_have_value("120")
    expect(page.locator("#sleepStatus")).to_have_text("Changes undone: the fields show the saved settings.")
    page.locator("#sleepSave").click()
    expect(page.locator("#sleepStatus")).to_have_text("Nothing to save: the fields show the saved settings.")
    assert not [p for p in page.problems if "400" not in p], page.problems


def zone_notice(page, said):
    """S3A M6: a zone notice says what is wrong and what to do in plain words; the terminal command is only behind
    its "Technical detail"."""
    notice = page.locator("#sleepCard div[data-field='settings.zone_warning']")
    expect(notice.locator("p.sub").first).to_have_text("Attention " + said)
    assert "nsf" not in notice.locator("p.sub").first.inner_text()
    tech = notice.locator("details.tech")
    expect(tech.locator("summary")).to_have_attribute("aria-label", "Technical detail: the time zone")
    expect(tech.locator("code")).to_be_hidden()
    tech.locator("summary").click()
    expect(tech.locator("p.sub")).to_have_text(
        "In a terminal, with your own zone in place of Europe/Berlin: nsf sleep config --zone Europe/Berlin")
    expect(tech.locator("code")).to_have_text("nsf sleep config --zone Europe/Berlin")
    assert bindings(page)["unbound"] == []


def test_a_machine_that_names_no_zone_is_said_plainly(on, monkeypatch, new_page):
    def unnamed():
        raise window._NotSet()
    monkeypatch.setattr(window, "_system", unnamed)
    with closing(store.open_existing(on.path)) as db:
        config.save(db, config.SleepConfig(enabled=True, timezone="system"), NOW - 60, by="owner:test")
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)
    assert on.record(page)["settings"]["zone_warning"] == "zone_not_set"
    zone_notice(page, "Your machine names no time zone, so the window is read in UTC (23:00 means 23:00 UTC). To have "
                      "it read in your own time, name your time zone for sleep: how is under Technical detail.")
    assert not page.problems, page.problems


def test_the_warnings_are_said_plainly(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    with closing(store.open_existing(on.path)) as db:     # a zone this machine does not know (saved by hand)
        config.save(db, config.SleepConfig(enabled=True, timezone="Nowhere/Atlantis"), NOW - 60, by="owner:test")
    open_growth(page, on)
    rec = on.record(page)
    assert rec["settings"]["zone_warning"] == "zone_unknown" and rec["scheduler"] is False
    zone_notice(page, "The time zone you named is not known on your machine, so the window is read in UTC (23:00 means "
                      "23:00 UTC). To have it read in your own time, name a time zone your machine knows: how is under "
                      "Technical detail.")
    notice = page.locator("#sleepCard div[data-field='scheduler']")
    expect(notice.locator("p.sub").first).to_have_text("Attention " + NO_SCHEDULER)
    tech = notice.locator("details.tech")
    expect(tech.locator("summary")).to_have_attribute("aria-label", "Technical detail: starting sleep")
    expect(tech.locator("code").first).to_be_hidden()            # the command is behind the disclosure
    tech.locator("summary").click()
    expect(tech.locator("code").first).to_have_text("systemctl enable --now neuroscifi-webcortex-tick.timer")
    expect(page.locator("#sleepCard p[data-field='autonomy_on']")).to_contain_text("Autonomous research is off")
    assert window.WARNINGS and not page.problems, page.problems


# ---- the last report, the agenda and the candidate policies -------------------------------------------------------

def line(page, rec, name, **match):
    """The card's item for the report line `name` (the first whose fields match), and that line."""
    lines = rec["report"]["wake"]["lines"]
    [n] = [i for i, x in enumerate(lines) if x["line"] == name and all(x.get(k) == v for k, v in match.items())][:1]
    return page.locator(f"#sleepCard li[data-field='report.wake.lines.{n}']"), lines[n]


def cap(text):
    """The card's cap(): the first letter upper case, the rest as served ("PDF documents" stays so)."""
    return text[:1].upper() + text[1:]


def own_text(item):
    """An item's own sentence, without its Details."""
    return item.evaluate("e => e.firstChild.textContent")


def summary_lines(rec):
    """The report's three first lines, rendered here from the record and the terminal's words (cli tables)."""
    W, wake = rec["words"], rec["report"]["wake"]
    lines = wake["lines"]
    quiet = set(W["skipped"]) | set(W["unmeasured"])
    counted = [x for x in lines if isinstance(x["n"], int) and x["n"] > 0 and x.get("word") not in quiet]
    looked = [f"{x['n']} {cli.LINE_WORDS[x['line']]}" for x in counted if x["phase"] in ("reflect", "consolidate")
              and x["line"] not in ("gate", "snapshot", "growth", "m1", "failures", "refusals")]
    queued = sum(x["n"] for x in counted if x["line"] == "submitted")
    outcomes = [f"{x['n']} {cli.AGENDA_WORDS[x['word']]}" for x in counted if x["line"] == "outcome"]
    research = (f"Researched: {queued} research tasks queued; {', '.join(outcomes)}." if queued
                else "Researched nothing this time, because nothing was admitted.")
    return [f"Looked over the records: {', '.join(looked)}." if looked
            else "Looked over the records: nothing new since the last cycle.", research, "Nothing needs you."]


def test_the_last_report_opens_with_three_plain_lines_and_holds_the_rest_behind_one_disclosure(slept, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, slept)
    rec = slept.record(page)
    r, wake, W = rec["report"], rec["report"]["wake"], rec["words"]
    place = page.locator("#sleepCard [data-place='report']")
    expect(place).to_be_visible()
    expect(place.locator("[data-field='report.closed_at']")).to_have_text(
        f"The cycle of {when(r['opened_at'])} to {when(r['closed_at'])}, {W['triggers']['schedule']}. "
        f"{cap(W['states']['completed'])}: {W['close']['work_done']}.")
    expect(place.locator("[data-field='report.spent']")).to_have_text(
        f"Work: {r['spent']['seconds'] / 60:.1f} minutes, 2 research tasks, {r['spent']['requests']} requests."
        if r["spent"]["seconds"] >= 60 else f"Work: under a minute, 2 research tasks, {r['spent']['requests']} requests.")
    # first: what was looked over, what was researched and kept, what needs you
    first = summary_lines(rec)
    assert place.locator("p.sleepsum").all_inner_texts() == first
    assert first[1] == "Researched: 2 research tasks queued; 1 kept (provisional), 1 unresolved."
    assert first[2] == "Nothing needs you."
    # the rest behind ONE disclosure, closed as the owner first sees it; no record id or count key in sight
    whole = place.locator("details.sleepwhole")
    expect(whole.locator("summary").first).to_have_text("The whole report")
    expect(whole).not_to_have_attribute("open", "")
    expect(place.locator("h4").first).to_be_hidden()
    seen = page.locator("#sleepCard").inner_text()
    for raw in ("task:", "sla_", "knowledge:", "file bytes", "_"):
        assert raw not in seen, raw
    SHOTS.mkdir(exist_ok=True)
    whole.locator("summary").first.click()
    page.locator(".sleepcard").screenshot(path=str(SHOTS / "console-sleep-report-whole-light-1280.png"))
    # V1 L4: first the four headings `nsf sleep report` prints, those with a line, from the same record (report.groups)
    # in the terminal's words without their colon, each group's lines in the card's words or the server's sentence
    groups = r["groups"]
    assert groups and [g["group"] for g in groups] == [x for x in ("reviewed", "changed", "approval", "uncertain")
                                                        if x in {g["group"] for g in groups}]
    heads = ["What was reviewed", "What changed", "What needs your approval", "What is still uncertain"]
    expected = [heads[("reviewed", "changed", "approval", "uncertain").index(g["group"])] for g in groups]
    assert place.locator("div.sleepgroup > h4").all_inner_texts() == expected
    for n, g in enumerate(groups):
        items = place.locator(f"div.sleepgroup[data-field='report.groups.{n}'] li")
        expect(items).to_have_count(len(g["lines"]))
        for i, x in enumerate(g["lines"]):
            if "said" in x:
                expect(items.nth(i)).to_have_text(x["said"])
            else:               # a report line: in the same words as under its phase below
                n = wake["lines"].index(x)
                assert items.nth(i).inner_text() == own_text(place.locator(f"li[data-field='report.wake.lines.{n}']"))
    # then the phases, in their order, each headed by what the phase does
    assert place.locator("h4").all_inner_texts()[len(expected):] == [
        "Looking back over the records since the last cycle",
        "Tidying the records: what expired, duplicates and contradictions",
        "Researching what the records give a reason to look into",
        "Writing follow-up questions from what was found",
        "Reviewing the checks and the candidate policies (nothing is applied)",
        "Checking what changed", "Closing: the day’s snapshot and the report"]
    for phase, t in wake["phases"].items():          # each phase's steps, counted from the record
        parts = [f"{t['done']} step{'' if t['done'] == 1 else 's'} did work" if t["done"] else None,
                 f"{t['skipped']} had nothing to do" if t["skipped"] else None,
                 f"{t['failed']} failed" if t["failed"] else None, f"{t['waiting']} waiting" if t["waiting"] else None]
        parts = [x for x in parts if x]
        said = "; ".join(parts)
        expect(place.locator(f"[data-field='report.wake.phases.{phase}'] > p.sub")).to_have_text(
            f"{said[0].upper()}{said[1:]}." if parts else "No step ran.")
    expect(place.locator("[data-field='report.wake.phases.discover'] > p.sub")).to_contain_text(
        "steps did work; 1")                          # "4 steps did work; 13 had nothing to do", never alarming
    assert place.locator("li[data-field^='report.wake.lines.']").count() == len(wake["lines"])
    # each line in the terminal's words with its count; a skipped step with its reason; not measured said plainly; a
    # word no plain word names is left out, never shown raw
    for name, match, said in [
            ("gate", {}, f"{cli.LINE_WORDS['gate'].capitalize()}: {cli.SKIP_WORDS['open']}."),
            ("rechecked", {}, f"{cli.LINE_WORDS['rechecked'].capitalize()}: not done, because "
                              f"{cli.SKIP_WORDS['recheck_off']}."),
            ("submitted", {"n": 1}, f"{cap(W['lines']['submitted'])}: 1, {W['values']['fact_verification']}."),
            ("competence", {}, f"{cli.LINE_WORDS['competence'].capitalize()}: {cli.SKIP_WORDS['not_observed']}."),
            ("model_calls", {}, f"{cli.LINE_WORDS['model_calls'].capitalize()}: {cli.SKIP_WORDS['not_recorded']}."),
            ("sources", {"word": "not_recorded"}, f"{cli.LINE_WORDS['sources'].capitalize()}: "
                                                  f"{cli.SKIP_WORDS['not_recorded']}."),
            ("no_candidate_supported", {}, f"{cli.LINE_WORDS['no_candidate_supported'].capitalize()}."),
            ("snapshot", {}, f"{cli.LINE_WORDS['snapshot'].capitalize()}: {cli.SKIP_WORDS['written']}.")]:
        item, _ = line(page, rec, name, **match)
        assert own_text(item) == said, (name, own_text(item))
    item, sources = line(page, rec, "sources", n=2)
    assert sources["counts"] == {"page": 1, "pdf": 1}
    named = ", ".join(f"{W['counts'][k]}: {v}" for k, v in sources["counts"].items())
    assert own_text(item) == f"{cap(W['lines']['sources'])}: 2. {cap(named)}."
    item, grew = line(page, rec, "growth", phase="consolidate")     # a large count with its digits grouped
    assert f"{cap(W['counts']['file_bytes'])}: {grew['counts']['file_bytes']:,}" in own_text(item)
    # the record ids behind "Record ids", after the plain count, closed until opened
    item, submitted = line(page, rec, "submitted", n=1)
    details = item.locator("details")
    expect(details.locator("summary")).to_have_text("Record ids")
    expect(details).not_to_have_attribute("open", "")
    details.locator("summary").click()
    assert details.locator("ul.sleeprefs code").all_inner_texts() == submitted["refs"]
    # the steps under Technical detail; every count key has a served word, so no count is left there
    tech = place.locator("details.tech")
    expect(tech.locator("summary")).to_have_attribute("aria-label", "Technical detail: the last report")
    tech.locator("summary").click()
    expect(tech.locator("[data-field='report.cycle']")).to_have_text(r["cycle"])
    rows = tech.locator("[data-field='report.steps'] tbody tr")
    expect(rows).to_have_count(len(r["steps"]))
    recheck = next(i for i, x in enumerate(r["steps"]) if x["step"] == "recheck.1")
    assert rows.nth(recheck).locator("td").all_inner_texts() == ["discover.recheck.1", "done", "recheck_off", "1"]
    assert all(k in W["counts"] for x in wake["lines"] for k in x.get("counts", {}))
    expect(tech.locator("table[data-field='report.wake.lines']")).to_have_count(0)
    assert not page.problems, page.problems


def test_the_agenda_and_the_policies_are_drawn_from_the_record(slept, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, slept)
    rec = slept.record(page)
    a, W = rec["agenda"], rec["words"]
    counts = [f"{cli.AGENDA_WORDS[k][0].upper()}{cli.AGENDA_WORDS[k][1:]}: {n}" for k, n in a["counts"].items() if n]
    expect(page.locator("#sleepCard [data-field='agenda.counts']")).to_have_text(", ".join(counts) + ".")
    rows = page.locator("#sleepCard [data-field='agenda.items'] tbody tr")
    expect(rows).to_have_count(len(a["items"]))
    expect(rows.first).to_be_hidden()                 # ids only under Technical detail
    tech = page.locator("#sleepCard [data-place='agenda'] details.tech")
    expect(tech.locator("summary")).to_have_attribute("aria-label", "Technical detail: the agenda")
    tech.locator("summary").click()
    expect(rows.first).to_be_visible()
    for i, x in enumerate(a["items"]):
        assert rows.nth(i).locator("td").all_inner_texts() == [
            x["id"], cap(W["kinds"][x["kind"]]), W["agenda"][x["status"]], str(x["attempts"]), x["ref"], x["task"], "—"]
    p = page.locator("#sleepCard [data-place='policies']")
    expect(p.locator("[data-field='policies.supported']")).to_have_text("No candidate policy has a supported result yet.")
    expect(p.locator("[data-field='policies.evidence']")).to_contain_text(
        f"each shows “{W['verdicts']['not_run']}” until test runs have")
    listed = rec["policies"]["policies"]
    assert len(listed) == 4 and {x["verdict"] for x in listed} == {"not_run"}
    expect(p.locator("tbody tr")).to_have_count(len(listed))
    assert [r.locator("td").all_inner_texts() for r in p.locator("tbody tr").all()] == [
        [cap(W["policies"][x["policy"]]), cap(W["categories"][x["category"]]), cap(W["verdicts"][x["verdict"]])]
        for x in listed]
    expect(p.locator("[data-field='policies.model_weights']")).to_have_text("None of them changes the model’s weights.")
    assert not page.problems, page.problems


def test_the_empty_states_are_true(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)                           # on, no cycle closed yet
    rec = on.record(page)
    assert rec["report"] is None and rec["agenda"] is None
    expect(page.locator("#sleepCard [data-place='report']")).to_contain_text(
        "No cycle has closed yet, so there is no report.")
    expect(page.locator("#sleepCard [data-place='agenda']")).to_contain_text(
        "The agenda is empty: no research has been planned yet.")
    expect(page.locator("#sleepCard [data-place='policies'] tbody tr")).to_have_count(4)
    on.post(page, "now")                            # a cancelled cycle: its report has no wake part
    on.post(page, "cancel")
    nav.go(page, "memory")
    nav.go(page, "growth")
    settle(page)
    rec = on.record(page)
    assert rec["report"]["state"] == "cancelled" and rec["report"]["wake"] is None
    expect(page.locator("#sleepCard [data-field='report.wake']")).to_have_text(rec["words"]["no_wake"]["cancelled"])
    expect(page.locator("#sleepCard [data-field='report.close_reason']")).to_have_text("Cancelled: you cancelled it.")
    expect(page.locator("#sleepCard [data-place='report'] h4")).to_have_count(0)
    assert not page.problems, page.problems


def test_a_cycle_that_admitted_nothing_says_so(idle_cycle, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, idle_cycle)
    rec = idle_cycle.record(page)
    assert rec["agenda"] is None and rec["report"]["close_reason"] == "work_done"
    expect(page.locator("#sleepCard [data-field='report.close_reason']")).to_have_text(
        "Completed: nothing was left to do.")
    item, _ = line(page, rec, "submitted")
    assert own_text(item) == (f"{cli.LINE_WORDS['submitted'].capitalize()}: not done, because "
                              f"{cli.SKIP_WORDS['nothing_admitted']}.")
    sums = page.locator("#sleepCard p.sleepsum").all_inner_texts()
    assert sums[1:] == [f"Researched nothing this time, because {cli.SKIP_WORDS['nothing_admitted']}.",
                        "Nothing needs you."], sums
    expect(page.locator("#sleepCard [data-place='agenda']")).to_contain_text(
        "The agenda is empty: no research has been planned yet.")
    assert not page.problems, page.problems


def test_policies_that_cannot_be_read_are_said_so(on, new_page, monkeypatch):
    from neuroscifi.sleep import report
    monkeypatch.setattr(report, "POLICY_FILE", ("data", "no_such_file.json"))
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)
    assert on.record(page)["policies"]["evidence"] == "unreadable"
    expect(page.locator("#sleepCard [data-place='policies'] [data-field='policies.evidence']")).to_have_text(
        "The list of candidate policies could not be read, so none is shown.")
    expect(page.locator("#sleepCard [data-place='policies'] table")).to_have_count(0)
    assert not page.problems, page.problems


def test_a_closing_cycle_says_nothing_runs_the_pass_that_ends_it(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    on.post(page, "wake")
    open_growth(page, on)
    assert on.record(page)["state"] == "closing" and on.record(page)["scheduler"] is False
    expect(page.locator("#sleepCard p.sleepstate span[data-field='scheduler']")).to_have_text(
        "A cycle is closing: its research tasks are stopped and what it spent is counted. The next pass ends it. "
        + NO_PASS)
    # nothing is offered whose answer would be untrue: on a closing cycle only Cancel applies
    assert page.locator("#sleepCard [aria-label='Sleep commands'] button").all_inner_texts() == ["Cancel the cycle"]
    assert not page.problems, page.problems


def test_the_report_is_reached_from_the_keyboard_and_bound_to_the_record(slept, new_page):
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, slept)
    whole = page.locator("#sleepCard details.sleepwhole")
    whole.locator("summary").first.focus()
    page.keyboard.press("Enter")
    expect(whole).to_have_attribute("open", "")
    controls = tab_walk(page)
    assert controls.count("SUMMARY") >= 4          # the whole report, Record ids and Technical detail are on the path
    item, _ = line(page, slept.record(page), "sources", n=2)
    item.locator("summary").focus()
    page.keyboard.press("Enter")
    expect(item.locator("details")).to_have_attribute("open", "")
    page.keyboard.press("Space")
    expect(item.locator("details")).not_to_have_attribute("open", "")
    page.evaluate("Promise.all(document.getElementById('sleepCard').getAnimations({ subtree: true }).map(a => a.finished))")
    rec = slept.record(page)
    out = bindings(page)
    assert out["unbound"] == [], out["unbound"]
    for path in out["fields"]:
        field(rec, path)
    assert {"report.closed_at", "report.close_reason", "report.spent", "report.wake", "report.steps", "report.cycle",
            "agenda.counts", "agenda.items", "policies.supported", "policies.evidence", "policies.policies",
            "policies.model_weights", "report.wake.phases.discover"} <= set(out["fields"])
    assert len([f for f in out["fields"] if f.startswith("report.wake.lines.")]) == len(rec["report"]["wake"]["lines"])
    assert not page.problems, page.problems


# ---- the keyboard path --------------------------------------------------------------------------------------------

def focus_ring(page):
    return page.evaluate("""() => { const e = document.activeElement; const target = e.matches('label.switch input')
        ? e.nextElementSibling : e; const s = getComputedStyle(target);
        return { id: e.id, tag: e.tagName, outline: s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0 }; }""")


def tab_walk(page):
    """Tab from the card's heading to past its end: every control of the card, in order, each with a visible focus."""
    reachable = """() => [...document.querySelectorAll(
        '#sleepCard :is(button, input, select, summary, [tabindex="0"])')]
        .filter(e => !e.disabled && e.checkVisibility())"""
    controls = page.evaluate(f"({reachable})().map(e => e.id || e.tagName)")
    page.locator("#h-sleep").evaluate("e => { e.tabIndex = -1; e.focus(); }")
    seen = []
    for _ in range(len(controls) * 3):
        page.keyboard.press("Tab")
        ring = focus_ring(page)
        if not page.evaluate("document.getElementById('sleepCard').contains(document.activeElement)"):
            break
        assert ring["outline"], ring              # the focus is visible on every control of the card
        at = page.evaluate(f"({reachable})().indexOf(document.activeElement)")
        if not seen or seen[-1] != at:            # a time field's hour and minute are one control
            seen.append(at)
    assert seen == list(range(len(controls))), (seen, controls)
    return controls


def test_every_control_is_reached_and_operated_from_the_keyboard(on, new_page):
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    open_growth(page, on)
    page.locator(".sleepcard details.sleepfold").evaluate("e => e.open = true")
    tab_walk(page)
    page.locator("#sleepPause").focus()          # operated from the keyboard: Pause, then Resume, then Wake
    page.keyboard.press("Enter")
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is paused.")
    page.locator("#sleepResume").focus()
    page.keyboard.press("Space")
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is working again.")
    page.locator("#sleepWake").focus()
    page.keyboard.press("Enter")
    expect(page.locator("#sleepStatus")).to_have_text("The cycle is closing: the next pass ends it. " + NO_PASS)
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

def test_nothing_in_the_card_is_decorative(on, fixed, new_page):
    fixed["scheduler"] = True
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    on.post(page, "pause")
    open_growth(page, on)
    page.locator(".sleepcard details.sleepfold").evaluate("e => e.open = true")
    # opening the disclosure turns its marker (the owner's own action); once that ends, nothing in the card moves
    page.evaluate("Promise.all(document.getElementById('sleepCard').getAnimations({ subtree: true }).map(a => a.finished))")
    rec = on.record(page)
    out = bindings(page)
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
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("Asleep")
    assert page.locator("#sleepCard").inner_html() != before
    assert not page.problems, page.problems


def test_the_card_is_polled_and_redrawn_only_when_the_record_changes(on, fixed, new_page):
    fixed["scheduler"] = True
    page = new_page(1280, 900, **CONTEXT)
    page.clock.install()
    open_growth(page, on)
    before = page.locator("#sleepCard").inner_html()
    page.evaluate("document.querySelector('#sleepCard .sleepmain').dataset.mark = '1'")
    page.clock.run_for(16_000)                     # one poll, the same record: the very same nodes stay
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    assert page.locator("#sleepCard .sleepmain p.sleepstate").count() == 1
    assert page.locator("#sleepCard").inner_html().replace(' data-mark="1"', "") == before
    on.post(page, "now")
    page.clock.run_for(16_000)
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("Asleep")
    assert not page.problems, page.problems


# ---- axe ----------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("theme", ["light", "dark"])
@pytest.mark.parametrize("size", [(390, 844), (1280, 900)], ids=["phone", "desktop"])
@pytest.mark.parametrize("state", ["off", "running", "report"])
def test_sleep_axe(request, new_page, size, theme, state):
    owner = request.getfixturevalue({"off": "off", "running": "on", "report": "slept"}[state])
    page = new_page(*size, bypass_csp=True, **CONTEXT)   # only so axe can be injected
    page.add_init_script(f"localStorage.setItem('nsf.theme', '{theme}')")
    if state == "running":
        owner.post(page, "now")
    open_growth(page, owner)
    assert page.locator(".sleepcard details[open]").count() == 0      # as an owner first sees it
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    SHOTS.mkdir(exist_ok=True)
    page.locator(".sleepcard").screenshot(path=str(SHOTS / f"console-sleep-{state}-{theme}-{size[0]}.png"))
    page.locator(".sleepcard details").evaluate_all("els => els.forEach(e => e.open = true)")
    page.add_script_tag(path=str(AXE))
    scan = """axe.run(document.querySelector('.sleepcard'),{resultTypes:['violations']}).then(r =>
        r.violations.map(v => ({id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target.join(' ')).slice(0,5)})))"""
    bad = [v for v in page.evaluate(scan) if v["impact"] in ("serious", "critical")]
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    if state != "running":
        assert bad == [], bad
        assert not page.problems, page.problems
        return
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


# ---- the review's fixes (S3A_REVIEW), each with its test ----------------------------------------------------------

def test_the_binding_check_catches_a_decorative_element(on, new_page):
    """M5: the check above can fail. An unbound element planted inside a bound block (a sparkle in the state line, a
    glow in the disclosure, a list item straight in the card) is caught; the card as drawn has none."""
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    open_growth(page, on)
    page.locator(".sleepcard details.sleepfold").evaluate("e => e.open = true")
    assert bindings(page)["unbound"] == []
    page.evaluate("""() => {
      const sparkle = document.createElement('span'); sparkle.className = 'sparkle'; sparkle.textContent = '*';
      document.querySelector("#sleepCard p.sleepstate").append(sparkle);
      const glow = document.createElement('div'); glow.className = 'glow';
      document.querySelector('#sleepCard details.sleepfold').append(glow);
      const stray = document.createElement('li'); stray.className = 'stray'; stray.textContent = 'x';
      document.querySelector('#sleepCard .sleepmain').append(stray);
    }""")
    unbound = bindings(page)["unbound"]
    assert len(unbound) == 3, unbound
    assert any('class="sparkle"' in x for x in unbound) and any('class="glow"' in x for x in unbound)
    assert any('class="stray"' in x for x in unbound)
    assert not page.problems, page.problems


def test_turning_sleep_off_while_a_pass_works_says_the_cycle_is_cancelled_at_its_next_step(on, new_page, monkeypatch):
    """M1: the cancel waits for the working pass's next step; the card says so, never "was cancelled"."""
    from neuroscifi.sleep import cycle
    page = new_page(1280, 900, **CONTEXT)
    opened = on.post(page, "now")["result"]["cycle"]
    open_growth(page, on)
    expect(page.locator("#sleepSwitchHelp")).to_have_text(
        "Turning sleep on asks you to confirm. Turning it off cancels an open cycle (at once, or at its next step if "
        "it is working right now).")
    monkeypatch.setattr(cycle, "apply_now", lambda db, now: {"cycle": opened, "applied": False, "state": "running",
                                                             "reason": "slice_running"})
    page.locator(".sleepcard label.switch").click()
    expect(page.locator("#sleepStatus")).to_have_text("Sleep is off. The open cycle will be cancelled at its next step.")
    rec = on.record(page)
    assert rec["enabled"] is False and rec["cycle"]["request"] == "cancel"
    assert not page.problems, page.problems


def test_a_waiting_cycle_and_a_resume_that_waits_say_why(on, fixed, new_page):
    """L5: the yielding sentence with its reason, and "Resuming waits" (something runs the cycle here)."""
    fixed["scheduler"] = True
    page = new_page(1280, 900, **CONTEXT)
    opened = on.post(page, "now")["result"]["cycle"]
    with closing(store.open_existing(on.path)) as db, store.write(db):
        db.execute("UPDATE sleep_cycles SET state='yielding', report=json_set(report, '$.yielding', 'quiet') WHERE id=?",
                   (opened,))
    open_growth(page, on)
    expect(page.locator("#sleepCard p.sleepstate")).to_have_text(
        f"Waiting A cycle is waiting, because {cli.WHY_WORDS['quiet']}.")
    with closing(store.open_existing(on.path)) as db, store.write(db):
        db.execute("UPDATE sleep_cycles SET state='paused', report=json_set(report, '$.waiting', 'writes_paused'), "
                   "request='resume', request_by='owner:test', request_at=? WHERE id=?", (on.clock[0], opened))
    nav.go(page, "memory")
    nav.go(page, "growth")
    settle(page)
    # writes_paused in the card's own words (the terminal keeps its sentence, which names a command)
    expect(page.locator("#sleepCard p.sleepstate")).to_have_text(
        "Paused A cycle is paused by you. Resuming waits, because saving is paused for now.")
    assert not page.problems, page.problems


def test_a_request_that_did_not_apply_is_said_so(on, new_page):
    """L5: the lifecycle answers "applied" when it clears a request that cannot apply; the card reads the state."""
    page = new_page(1280, 900, **CONTEXT)
    on.post(page, "now")
    open_growth(page, on)
    expect(page.locator("#sleepPause")).to_be_visible()
    on.post(page, "wake")                       # behind the card's back: the cycle is closing now
    page.locator("#sleepPause").click()
    expect(page.locator("#sleepStatus")).to_have_text(
        f"Your request to pause did not apply: the cycle is {cli.STATE_WORDS['closing']} now.")
    assert on.record(page)["state"] == "closing"
    assert not page.problems, page.problems


def test_the_agenda_says_when_only_the_newest_items_are_shown(slept, new_page, monkeypatch):
    from neuroscifi.sleep import view
    monkeypatch.setattr(view, "AGENDA_SHOWN", 1)
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, slept)
    rec = slept.record(page)
    assert len(rec["agenda"]["items"]) == 1 and sum(rec["agenda"]["counts"].values()) == 2
    tech = page.locator("#sleepCard [data-place='agenda'] details.tech")
    tech.locator("summary").click()
    expect(tech.locator("p.sub")).to_have_text("The newest 1 of 2 items are shown.")
    assert not page.problems, page.problems


def test_damaged_settings_are_said_truly_without_their_word(on, new_page):
    """M4: the defaults are shown, and turning sleep on saves the settings shown."""
    page = new_page(1280, 900, **CONTEXT)
    with closing(store.open_existing(on.path)) as db, store.write(db):
        db.execute("INSERT OR REPLACE INTO meta(key, value) VALUES('sleep', '{nope')")
    open_growth(page, on)
    rec = on.record(page)
    assert rec["settings"]["problem"] and rec["enabled"] is False
    notice = page.locator("#sleepCard p[data-field='settings.problem']")
    expect(notice).to_have_text("Attention " + DAMAGED)
    assert rec["settings"]["problem"] not in notice.inner_text()
    assert not page.problems, page.problems


def test_when_sleep_cannot_tell_what_runs_it_the_card_says_so(on, fixed, new_page):
    """L5: scheduler None (unknown): the notice and the Sleep now dialog say it plainly."""
    fixed["scheduler"] = None
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, on)
    assert on.record(page)["scheduler"] is None
    expect(page.locator("#sleepCard p[data-field='scheduler']")).to_have_text("Attention " + SCHEDULER_UNKNOWN)
    page.locator("#sleepNow").click()
    expect(page.locator("#confirmText")).to_contain_text(SCHEDULER_UNKNOWN)
    page.locator("#confirmCancel").click()
    expect(page.locator("#sleepNow")).to_be_focused()
    assert not page.problems, page.problems


def test_instants_are_the_machines_wall_time_whatever_the_browsers_zone(tmp_path, fixed, new_page, monkeypatch):
    """L4: with "system", the windows are drawn in the machine's zone (New York here), not the browser's (Tokyo)."""
    from zoneinfo import ZoneInfo
    monkeypatch.setenv("TZ", "America/New_York")
    owner = SleepConsole(tmp_path, [NOW], on=True, zone="system")
    try:
        page = new_page(1280, 900, timezone_id="Asia/Tokyo", locale="en-GB")
        open_growth(page, owner)
        rec = owner.record(page)
        nxt = rec["window"]["next"]
        york = ZoneInfo("America/New_York")
        local = [datetime.fromtimestamp(t, york).strftime("%a %d %b %H:%M") for t in (nxt["start"], nxt["end"])]
        assert local[0].endswith("23:00") and local[1].endswith("06:00")     # the schedule's own wall times
        expect(page.locator("#sleepCard [data-field='window.next']")).to_have_text(f"{local[0]} to {local[1]}")
        assert page.evaluate("Intl.DateTimeFormat().resolvedOptions().timeZone") == "Asia/Tokyo"
        assert not page.problems, page.problems
    finally:
        owner.close()


def test_a_cycle_that_opens_or_closes_by_itself_is_announced_once(on, fixed, new_page):
    """L6: a change seen by a poll is said once in the card's live region."""
    fixed["scheduler"] = True
    page = new_page(1280, 900, **CONTEXT)
    page.clock.install()
    open_growth(page, on)
    live = page.locator("#sleepStatus")
    expect(live).to_have_attribute("role", "status")
    on.post(page, "now")
    page.clock.run_for(16_000)
    W = on.record(page)["words"]
    expect(live).to_have_text(f"A sleep cycle opened, {W['triggers']['manual']}.")
    live.evaluate("e => { e.textContent = ''; }")
    page.clock.run_for(16_000)                     # the same record: nothing said again
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    expect(live).to_have_text("")
    on.post(page, "cancel")
    page.clock.run_for(16_000)
    expect(live).to_have_text(f"The sleep cycle ended: {W['states']['cancelled']}, because {W['close']['cancelled']}.")
    assert not page.problems, page.problems


def test_a_poll_that_lands_after_a_command_never_redraws_the_older_record(on, fixed, new_page):
    """VAL_CODE 6: a poll read sent before the owner's cancel, its answer (the cycle still running) held back and
    let through after the cancel was drawn: the card keeps the cancel's record, and the next poll says nothing (the
    owner's own cancel is not announced again as a cycle that ended by itself)."""
    fixed["scheduler"] = True
    page = new_page(1280, 900, **CONTEXT)
    page.clock.install()
    on.post(page, "now")
    open_growth(page, on)
    old = on.record(page)
    held = []

    def hold(route):
        if route.request.method == "GET" and not held:
            held.append(route)
        else:
            route.continue_()
    page.route("**/api/sleep", hold)
    page.clock.run_for(16_000)                     # the poll's read goes out and is held
    expect(page.locator("html[data-inflight='1']")).to_have_count(1)
    assert len(held) == 1
    page.locator("#sleepCancel").click()
    live = page.locator("#sleepStatus")
    expect(live).to_have_text("The cycle is cancelled.")
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("No cycle is open now.")
    held[0].fulfill(json=old)                      # the older record lands last
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("No cycle is open now.")
    expect(page.locator("#sleepCancel")).to_have_count(0)
    expect(live).to_have_text("The cycle is cancelled.")
    page.unroute("**/api/sleep")
    page.clock.run_for(16_000)                     # a fresh poll: the same record as drawn, nothing said
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("No cycle is open now.")
    expect(live).to_have_text("The cycle is cancelled.")
    assert not page.problems, page.problems


def test_the_intensity_fits_a_phone(on, new_page):
    """L7: short option words, so the choice is not cut at 390 px."""
    page = new_page(390, 844, **CONTEXT)
    open_growth(page, on)
    page.locator(".sleepcard details.sleepfold").evaluate("e => e.open = true")
    select = page.locator("#sleepIntensity")
    b = on.record(page)["budgets"]
    assert select.locator("option").all_inner_texts() == [
        f"{name.capitalize()}: {b[name]['minutes']} min, {b[name]['tasks']} tasks" for name in ("light", "standard", "deep")]
    assert "Standard: 90 min, 8 tasks" in select.locator("option").all_inner_texts()
    fits = select.evaluate("""e => { const c = document.createElement('canvas').getContext('2d');
        c.font = getComputedStyle(e).font; const pad = 48;
        return [...e.options].every(o => c.measureText(o.text).width + pad <= e.clientWidth); }""")
    assert fits
    assert not page.problems, page.problems


def test_two_technical_details_keep_their_own_state_across_a_redraw(on, fixed, new_page):
    """L8: opening one "Technical detail" never opens the other after a redraw (each has its own name)."""
    page = new_page(1280, 900, **CONTEXT)
    page.clock.install()
    on.post(page, "now")
    open_growth(page, on)
    techs = page.locator("#sleepCard .sleepmain details.tech")
    names = [x.get_attribute("aria-label") for x in techs.locator("summary").all()]
    assert sorted(names) == ["Technical detail: starting sleep", "Technical detail: the open cycle"], names
    cycle_tech = page.locator("#sleepCard [data-field='cycle'] details.tech")
    start_tech = page.locator("#sleepCard div[data-field='scheduler'] details.tech")
    cycle_tech.locator("summary").click()
    on.post(page, "pause")                        # the record changes: the next poll redraws the card
    page.clock.run_for(16_000)
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("Paused")
    expect(cycle_tech).to_have_attribute("open", "")
    expect(start_tech).not_to_have_attribute("open", "")
    assert not page.problems, page.problems


def test_the_new_line_words_read_in_the_card(slept, new_page):
    """A phase that did not run says why the cycle closed (here: the clock moved back); follow-ups already on the
    agenda and research held for subjects nothing is known about are said in the terminal's words."""
    planted = [{"phase": "improve", "line": "not_run", "n": 0, "refs": [], "word": "clock_moved"},
               {"phase": "synthesise", "line": "known", "n": 2, "refs": []},
               {"phase": "discover", "line": "submitted", "n": 0, "refs": [], "word": "held_for_reaching"}]
    with closing(store.open_existing(slept.path)) as db, store.write(db):
        for x in planted:
            db.execute("UPDATE sleep_cycles SET report=json_insert(report, '$.wake.lines[#]', json(?)) "
                       "WHERE state='completed'", (json.dumps(x),))
        db.execute("UPDATE sleep_cycles SET close_reason='clock_moved' WHERE state='completed'")
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, slept)
    rec = slept.record(page)
    W, r = rec["words"], rec["report"]
    assert r["close_reason"] == "clock_moved" and r["wake"]["lines"][-3:] == planted
    place = page.locator("#sleepCard [data-place='report']")
    expect(place.locator("[data-field='report.close_reason']")).to_have_text(
        f"{cap(W['states']['completed'])}: {W['close']['clock_moved']}.")
    place.locator("details.sleepwhole > summary").click()
    item, _ = line(page, rec, "not_run")
    assert own_text(item) == f"This phase did not run, because {W['close']['clock_moved']}."
    group = place.locator("div.sleepphase").filter(
        has=page.locator("h4", has_text="Reviewing the checks and the candidate policies"))
    expect(group.locator("li[data-field^='report.wake.lines.']").last).to_have_text(own_text(item))
    item, _ = line(page, rec, "known", n=2)
    assert own_text(item) == f"{cap(W['lines']['known'])}: 2."
    item, _ = line(page, rec, "submitted", word="held_for_reaching")
    assert own_text(item) == f"{cap(W['lines']['submitted'])}: not done, because {W['skips']['held_for_reaching']}."
    assert "_" not in page.locator("#sleepCard").inner_text()
    assert not page.problems, page.problems


def test_a_spent_cycle_budget_never_needs_you_and_a_blocker_does(slept, new_page):
    """A cycle that used up its own budget ends as planned: its cycle_budget_spent skip line leaves "Nothing needs
    you."; a skip the owner can act on (web_off, one of the card's BLOCKERS) planted beside it is said to need you."""
    spent = {"phase": "discover", "line": "submitted", "n": 0, "refs": [], "word": "cycle_budget_spent"}
    with closing(store.open_existing(slept.path)) as db, store.write(db):
        db.execute("UPDATE sleep_cycles SET report=json_insert(report, '$.wake.lines[#]', json(?)) "
                   "WHERE state='completed'", (json.dumps(spent),))
    page = new_page(1280, 900, **CONTEXT)
    open_growth(page, slept)
    rec = slept.record(page)
    W, wake = rec["words"], rec["report"]["wake"]
    assert wake["lines"][-1] == spent
    assert summary_lines(rec)[2] == "Nothing needs you."      # the staged cycle holds no blocker of its own
    sums = page.locator("#sleepCard [data-place='report'] p.sleepsum")
    expect(sums.nth(2)).to_have_text("Nothing needs you.")
    blocked = spent | {"line": "gate", "word": "web_off"}
    with closing(store.open_existing(slept.path)) as db, store.write(db):
        db.execute("UPDATE sleep_cycles SET report=json_insert(report, '$.wake.lines[#]', json(?)) "
                   "WHERE state='completed'", (json.dumps(blocked),))
    nav.go(page, "memory")
    nav.go(page, "growth")
    settle(page)
    assert slept.record(page)["report"]["wake"]["lines"][-2:] == [spent, blocked]
    expect(sums.nth(2)).to_have_text(f"Needs you: some steps could not run, because {W['skips']['web_off']}.")
    assert not page.problems, page.problems


def test_a_damaged_wake_report_is_said_unreadable_and_the_card_keeps_polling(slept, fixed, new_page):
    """A wake report with no lines never throws in the card: its first line says it could not be read."""
    fixed["scheduler"] = True
    with closing(store.open_existing(slept.path)) as db, store.write(db):
        db.execute("UPDATE sleep_cycles SET report=json_set(report, '$.wake', json('{\"version\": 1}')) "
                   "WHERE state='completed'")
    page = new_page(1280, 900, **CONTEXT)
    page.clock.install()
    open_growth(page, slept)
    assert slept.record(page)["report"]["wake"] == {"version": 1}
    place = page.locator("#sleepCard [data-place='report']")
    expect(place.locator("[data-field='report.wake']")).to_have_text("The report of this cycle could not be read.")
    expect(place.locator("details.sleepwhole")).to_have_count(0)
    slept.post(page, "config", {"enabled": False})      # the next poll still reads and draws
    page.clock.run_for(16_000)
    expect(page.locator("#sleepCard p.sleepstate")).to_contain_text("Sleep is off.")
    assert not page.problems, page.problems
