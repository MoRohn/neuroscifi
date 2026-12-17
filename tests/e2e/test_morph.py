"""The living body on the real console page (docs/presence/MORPHOGENESIS.md): worn by the main figure, expressing what
is asked, the same individual after a reload, worn under reduced motion too (owner decision 2026-12-15), and giving
way to the drawn scenes when it fails."""
import json

import pytest
from playwright.sync_api import expect

from test_presence import TOKEN, idle_spark, open_console, slot_box, spark  # noqa: F401  (fixtures)


def living(page):
    return page.evaluate("window.__nsfPresence.living()")


def until(page, what, seconds=10):
    seen = []      # what the page was told meanwhile, for the message
    for _ in range(int(seconds * 10)):
        value = what(living(page))
        if value:
            return value
        now = page.evaluate("(() => { const i = window.__nsfPresence.intent(); return [i.activity, i.priority, i.taskId ?? null, !!i.label, i.condition ?? null]; })()")
        if not seen or seen[-1][1:] != now:
            seen.append([round(_ / 10, 1), *now])
        page.wait_for_timeout(100)
    raise AssertionError((seen, living(page)))


def test_a_question_is_expressed_and_the_panel_says_from_what(spark, new_page):  # noqa: F811
    page = new_page(1280, 900)
    open_console(page, spark)
    assert living(page)["worn"] is True and living(page)["expressing"] is None
    still = living(page)["dims"]["activation"]
    spark.submit()
    shown = until(page, lambda s: s["expressing"])
    assert shown["source"] == "words"              # no model is set up here: the meaning of its words decided, and it says so
    assert until(page, lambda s: s["dims"]["activation"] > still + 0.2)
    page.locator(".pc-toggle").click()
    facts = page.locator(".pc-facts")
    expect(facts).to_contain_text("from the meaning of its words")
    expect(facts).to_contain_text("Moved by")
    assert page.problems == []


def test_the_same_body_after_a_reload_and_a_fresh_one_in_another_tab(idle_spark, new_page):  # noqa: F811
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    page.wait_for_timeout(2500)
    before, box = living(page), slot_box(page, "body")
    page.reload()
    expect(page.locator(".nsf-presence")).to_be_visible()
    until(page, lambda s: s["worn"])
    after, again = living(page), slot_box(page, "body")
    assert 0 <= after["t"] - before["t"] < 6, (before["t"], after["t"])     # its own time went on, it did not begin again
    assert max(abs(a - b) for a, b in zip(box, again)) < 5, (box, again)
    kept = page.evaluate("sessionStorage.getItem('nsf.presence.body')")
    assert kept and len(kept) < 8000 and page.evaluate("localStorage.getItem('nsf.presence.body')") is None
    assert page.problems == []


def test_reduced_motion_keeps_the_living_body(spark, new_page):  # noqa: F811
    """The entity always moves (owner decision 2026-12-15, ADR-148): under the system's reduced motion, and with an old
    stored "Reduced (static)" choice, the figure wears the living body, draws frames and expresses the question."""
    page = new_page(1280, 900)
    page.emulate_media(reduced_motion="reduce")
    page.add_init_script("localStorage.setItem('nsf.presence.prefs', JSON.stringify({motion: 'reduced', intensity: 'normal'}))")
    open_console(page, spark)
    assert page.evaluate("matchMedia('(prefers-reduced-motion: reduce)').matches") is True
    until(page, lambda s: s["worn"])
    spark.submit()
    expect(page.locator(".nsf-presence")).to_have_attribute("data-concept", "reading", timeout=20_000)
    until(page, lambda s: s["expressing"])
    shown = page.locator(".nsf-presence .pc-figure").inner_html()
    frames = page.evaluate("window.__nsfPresence.stats()")["frames"]
    page.wait_for_timeout(700)
    assert page.locator(".nsf-presence .pc-figure").inner_html() != shown          # it moves
    s = page.evaluate("window.__nsfPresence.stats()")
    assert s["reduced"] is False and s["frames"] > frames, s
    assert living(page)["worn"] is True
    assert page.problems == []


def test_a_failing_body_gives_the_figure_back(idle_spark, new_page):  # noqa: F811
    page = new_page(1280, 900)
    page.goto(idle_spark.base + "/presence/gallery#token=" + TOKEN)
    expect(page.locator("#gcontent")).to_be_visible()
    page.locator("#live").scroll_into_view_if_needed()
    until(page, lambda s: s["worn"])
    for _ in range(2):
        page.evaluate("() => { window.__presenceGallery.presence.living.body.v[0] = NaN; }")
        page.wait_for_timeout(300)
    s = living(page)
    assert s["on"] is False and s["worn"] is False and s["failures"] == 2
    assert page.locator("#live path[data-slot=body]").get_attribute("class") != "pc-off"
    assert page.evaluate("window.__nsfPresence.stats().maxConcurrentLoops") <= 1
    assert page.problems == []


def test_the_model_always_composes_and_the_panel_has_no_setting_for_it(idle_spark, new_page):  # noqa: F811
    """The local model always composes how the figure moves for a question (owner decision 2026-12-15): no checkbox,
    an old stored "off" does no harm, and the stored preferences no longer carry it, nor a motion choice."""
    page = new_page(1280, 900)
    page.add_init_script("""if (!sessionStorage.getItem('seeded')) { sessionStorage.setItem('seeded', '1');
      localStorage.setItem('nsf.presence.prefs', JSON.stringify({motion: 'reduced', intensity: 'normal', modelExpressions: false})); }""")
    open_console(page, idle_spark)
    assert living(page)["deliberate"] is True
    page.locator(".pc-toggle").click()
    expect(page.locator(".pc-panel")).to_be_visible()
    expect(page.get_by_label("Let the local model compose how")).to_have_count(0)
    expect(page.locator(".pc-panel [id$='-express']")).to_have_count(0)
    expect(page.get_by_label("Motion", exact=True)).to_have_value("device")    # ADR-154: the old stored "reduced" is no choice
    page.get_by_label("Motion intensity").select_option("high")                # a save writes the preferences again
    stored = json.loads(page.evaluate("localStorage.getItem('nsf.presence.prefs')"))
    assert stored == {"intensity": "high", "modelDoodles": False}, stored
    page.reload()
    expect(page.locator(".nsf-presence")).to_be_visible()
    assert living(page)["deliberate"] is True
    assert page.problems == []


@pytest.mark.parametrize("theme", ["light", "dark"])
def test_it_is_drawn_in_the_themes_own_ink_with_one_mixed_accent(idle_spark, new_page, theme):  # noqa: F811
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    page.evaluate("(t) => { document.documentElement.dataset.theme = t; }", theme)
    ink = "rgb(16, 16, 16)" if theme == "light" else "rgb(247, 247, 247)"
    until(page, lambda s: s["worn"])
    read = "(k) => getComputedStyle(document.querySelector(`.nsf-presence path[data-slot=${k}]`)).stroke"
    assert page.evaluate(read, "body") == ink == page.evaluate(read, "eyeL")
    assert page.evaluate(read, "m2") not in (ink, "none", "")
    assert page.problems == []
