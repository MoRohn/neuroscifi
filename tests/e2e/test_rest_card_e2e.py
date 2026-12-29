"""The Growth view's Rest card (continual-learning I1b) in a real browser under the real CSP: on a new individual it
says Rest is off and offers the switch; on a seeded individual (a procedure learned in a real Rest period from three
typed requests, tests/growth/chainkit.py) it says when Rest ran, what was learned and why, takes one back, and shows,
turns off and deletes the timing; no confirmation is asked anywhere; and every colour in the card is a gray, except on
warnings and errors (computed style)."""
from pathlib import Path
import sys
import threading
import time

import pytest
from playwright.sync_api import expect

import nav
from conftest import AXE, SHOTS

for folder in ("growth", "rest"):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / folder))

import chainkit as ck  # noqa: E402
from neuroscifi.console.server import ConsoleServer  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.rest import config  # noqa: E402

TOKEN = "e2e-rest-token-" + "r" * 32

# Every colour painted by an element of the card (its own box and text; a transparent one paints nothing) that is not a
# gray, outside warnings and errors. A border or outline with no width or style paints nothing either.
HUES = """() => {
  const card = document.querySelector('.restcard'), found = [];
  const rgb = (v) => { const m = v.match(/^rgba?\\(([^)]+)\\)$/); if (!m) return v === 'transparent' ? null : [v];
    const [r, g, b, a = 1] = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return a === 0 ? null : [r, g, b]; };
  let checked = 0;
  for (const el of [card, ...card.querySelectorAll('*')]) {
    if (el.closest('.badge.warn, .badge.danger, .msg.error')) continue;
    const s = getComputedStyle(el), painted = [['color', s.color], ['background-color', s.backgroundColor]];
    if (s.backgroundImage !== 'none') painted.push(['background-image', s.backgroundImage]);
    if (s.boxShadow !== 'none') painted.push(['box-shadow', s.boxShadow.match(/rgba?\\([^)]+\\)/)?.[0] ?? s.boxShadow]);
    for (const side of ['top', 'right', 'bottom', 'left']) {
      if (parseFloat(s.getPropertyValue(`border-${side}-width`)) && s.getPropertyValue(`border-${side}-style`) !== 'none')
        painted.push([`border-${side}`, s.getPropertyValue(`border-${side}-color`)]);
    }
    if (s.outlineStyle !== 'none' && parseFloat(s.outlineWidth)) painted.push(['outline', s.outlineColor]);
    for (const [what, value] of painted) {
      const c = rgb(value);
      if (c === null) continue;
      checked += 1;
      if (c.length !== 3 || Math.max(...c) - Math.min(...c) > 16) found.push(`${el.tagName}.${el.className} ${what} ${value}`);
    }
  }
  return { found, checked };
}"""


def served(path, clock):
    server = ConsoleServer(path, 0, token=TOKEN, clock=clock)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


@pytest.fixture
def new(tmp_path):
    path = tmp_path / "new.sqlite"
    store.create(path, time.time() - 86400.0).close()
    server = served(path, time.time)
    server.path = path
    yield server
    server.shutdown()
    server.server_close()


@pytest.fixture
def seeded(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    world.rested()
    ck.in_use_once(world)
    server = served(world.path, world.clock)
    world.url = server.url
    yield world
    server.shutdown()
    server.server_close()


def open_card(page, url):
    page.goto(url)
    nav.go(page, "growth")
    expect(page.locator("#restCard .reststate")).to_have_count(1)
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)


def rest_on(path):
    db = store.connect(path)
    try:
        return config.load(db).config
    finally:
        db.close()


def only_grays(page):
    out = page.evaluate(HUES)
    assert out["checked"] > 20 and out["found"] == [], out["found"][:12]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_a_new_individual_reads_that_rest_is_off_and_can_turn_it_on_and_off(new, new_page, theme):
    page = new_page(1280, 900)
    page.add_init_script(f"localStorage.setItem('nsf.theme', '{theme}')")
    open_card(page, new.url)
    cards = page.locator("#growth .card h2")
    expect(cards.nth(0)).to_have_text("Sleep")
    expect(cards.nth(1)).to_have_text("Rest")
    card = page.locator("#restCard")
    expect(card.locator(".reststate")).to_have_text("Off Rest is off.")
    expect(card).to_contain_text("When it is on, your Neuro agent learns from your repeated requests while you are away")
    expect(card).to_contain_text("Nothing yet. This list fills while Rest is on.")
    expect(card).not_to_contain_text("Timing")
    switch = page.locator("#restSwitch")
    expect(switch).not_to_be_checked()
    only_grays(page)
    page.locator(".restcard label.switch").click()                   # no question is asked
    expect(page.locator("#confirmDialog")).to_be_hidden()
    expect(page.locator("#restStatus")).to_contain_text("Rest is on. It starts once you have been away for 30 minutes")
    expect(switch).to_be_checked()
    expect(card.locator(".reststate")).to_have_text("On Rest is on.")
    assert rest_on(new.path).enabled is True
    only_grays(page)
    page.locator(".restcard label.switch").click()
    expect(page.locator("#restStatus")).to_contain_text("Rest is off.")
    assert rest_on(new.path).enabled is False
    SHOTS.mkdir(exist_ok=True)
    page.locator(".restcard").screenshot(path=str(SHOTS / f"console-rest-off-{theme}.png"))
    assert not page.problems, page.problems


@pytest.mark.parametrize("size", [(390, 844), (1280, 900)], ids=["phone", "desktop"])
def test_a_learned_procedure_is_shown_with_its_reason_and_taken_back(seeded, new_page, size):
    page = new_page(*size)
    open_card(page, seeded.url)
    card = page.locator("#restCard")
    expect(card.locator(".reststate")).to_have_text("On Rest is on.")
    expect(card).to_contain_text("It waits ")
    expect(card).to_contain_text("In the last 7 days Rest ran 1 time, with ")
    expect(card).to_contain_text("It last ran on ")
    item = card.locator("li", has_text="A procedure to organize in your folders")
    expect(item).to_contain_text("Noticed because you asked for this more than once and it worked.")
    assert "nsf " not in card.inner_text()
    only_grays(page)
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth")
    SHOTS.mkdir(exist_ok=True)
    page.locator(".restcard").screenshot(path=str(SHOTS / f"console-rest-on-{size[0]}.png"))
    item.get_by_role("button", name="Undo: A procedure to organize in your folders").click()
    expect(page.locator("#confirmDialog")).to_be_hidden()
    expect(page.locator("#restStatus")).to_contain_text("Undone: A procedure: organize in your folders.")
    expect(card.get_by_role("button", name="Undo:")).to_have_count(0)
    assert [s["state"] for s in seeded.skills()] != ["active"]
    only_grays(page)
    assert not page.problems, page.problems


def test_the_timing_is_shown_turned_off_and_deleted(seeded, new_page):
    page = new_page(1280, 900)
    open_card(page, seeded.url)
    card = page.locator("#restCard")
    expect(card).to_contain_text("Timing is on: only when a break from you began and ended is kept")
    card.get_by_role("button", name="Turn timing off").click()
    expect(page.locator("#restStatus")).to_contain_text("Timing is off.")
    expect(card).to_contain_text("Timing is off: no new break is recorded")
    assert rest_on(seeded.path).observe is False
    card.get_by_role("button", name="Delete my timing").click()
    expect(page.locator("#restStatus")).to_contain_text("Deleted your timing")
    expect(page.locator("#confirmDialog")).to_be_hidden()
    expect(card).to_contain_text("Nothing is kept about your breaks yet.")
    expect(card.get_by_role("button", name="Delete my timing")).to_have_count(0)
    card.get_by_role("button", name="Turn timing on").click()
    expect(page.locator("#restStatus")).to_contain_text("Timing is on.")
    assert rest_on(seeded.path).observe is True
    assert "nsf " not in card.inner_text() + page.locator("#restStatus").inner_text()
    assert not page.problems, page.problems


def test_the_colour_check_catches_a_hue(new, new_page):
    """The positive control of only_grays."""
    page = new_page(1280, 900, bypass_csp=True)
    open_card(page, new.url)
    page.locator("#restCard .reststate").evaluate("e => { e.style.color = 'rgb(20, 160, 60)'; }")
    assert page.evaluate(HUES)["found"]


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_axe_finds_nothing_serious_in_the_card(seeded, new_page, theme):
    page = new_page(390, 844, bypass_csp=True)                   # only so axe can be injected
    page.add_init_script(f"localStorage.setItem('nsf.theme', '{theme}')")
    open_card(page, seeded.url)
    page.add_script_tag(path=str(AXE))
    found = page.evaluate("""axe.run(document.querySelector('.restcard'),{resultTypes:['violations']}).then(r =>
        r.violations.filter(v => ['serious','critical'].includes(v.impact)).map(v => v.id))""")
    assert found == [] and not page.problems, (found, page.problems)
