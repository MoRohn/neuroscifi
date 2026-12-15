"""The living body on the real console page (docs/presence/MORPHOGENESIS.md): worn by the main figure, expressing what
is asked, the same individual after a reload, and giving way to the drawn scenes when motion is reduced or it fails."""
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
        now = page.evaluate("(() => { const i = window.__nsfPresence.intent(); return [i.activity, i.priority, i.taskId ?? null, !!i.label]; })()")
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
    assert shown["source"] == "wording"            # no model is set up here, so the wording alone decided, and it says so
    assert until(page, lambda s: s["dims"]["activation"] > still + 0.2)
    page.locator(".pc-toggle").click()
    facts = page.locator(".pc-facts")
    expect(facts).to_contain_text("from the wording only")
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


def test_reduced_motion_brings_the_drawn_scenes_back(spark, new_page):  # noqa: F811
    page = new_page(1280, 900)
    open_console(page, spark)
    page.emulate_media(reduced_motion="reduce")
    spark.submit()
    expect(page.locator(".nsf-presence")).to_have_attribute("data-concept", "reading", timeout=20_000)
    page.wait_for_timeout(500)
    assert living(page)["worn"] is False
    still = page.locator(".nsf-presence .pc-figure").inner_html()
    page.wait_for_timeout(700)
    assert page.locator(".nsf-presence .pc-figure").inner_html() == still          # still, and the drawing says what runs
    assert page.locator(".nsf-presence path[data-slot=m0]").get_attribute("class") != "pc-off"
    page.emulate_media(reduced_motion="no-preference")
    until(page, lambda s: s["worn"])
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


def test_the_setting_for_the_models_compositions_is_kept(idle_spark, new_page):  # noqa: F811
    page = new_page(1280, 900)
    open_console(page, idle_spark)
    page.locator(".pc-toggle").click()
    box = page.get_by_label("Let the local model compose how")
    expect(box).to_be_checked()
    box.uncheck()
    page.reload()
    page.locator(".pc-toggle").click()
    expect(page.get_by_label("Let the local model compose how")).not_to_be_checked()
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
