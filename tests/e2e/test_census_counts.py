"""The census's own rules (tests/e2e/census.py; PRESENCE_ARCHITECTURE.md §11, ADR-103), on small pages set with
`page.set_content`: no product runs. Each cheat the architecture forbids is built here and must be caught."""
import pytest

from census import census, census_two, judge

STYLE = "<style>body{margin:0;background:#fff;color:#111;font:16px/1.4 sans-serif}</style>"


def row(rid, controls=(), section=None, shows=None, scripted=()):
    r = {"id": rid, "app": "console", "controls": list(controls), "current": {"section": section},
         "scripted": list(scripted)}
    if shows is not None:
        r["shows"] = shows
    return r


@pytest.fixture
def page(browser):
    ctx = browser.new_context(viewport={"width": 800, "height": 600})
    yield ctx.new_page()
    ctx.close()


def two(page, body, rows=(), landing="body"):
    page.set_content(f"<!doctype html><html><head>{STYLE}</head><body>{body}</body></html>")
    return census_two(page, rows, landing)


def test_method_one_is_unchanged(page):
    """Today's first-screen census (1B) keeps its rules: tags for containers, classes for visually hidden text."""
    page.set_content(f"<!doctype html><html><head>{STYLE}</head><body>"
                     "<header><nav><a href='#a'>One</a> <a href='#b'>Two</a></nav></header>"
                     "<section><h1>Title here</h1><p>Three plain words</p><button>Go</button></section>"
                     "<div style='border:1px solid #888;background:#eee;height:40px'>Boxed</div>"
                     "<div style='border:1px solid #888;height:40px'>Border only</div>"
                     "<span class='vh'>hidden by class</span><p aria-hidden='true'>decor words</p>"
                     "<p style='position:absolute;top:2000px'>far below</p>"
                     "<p style='color:#c00'>red</p></body></html>")
    got = census(page)
    assert {k: got[k] for k in ("a_navigation", "b_controls", "c_containers", "d_headings", "e_words",
                                "f_coloured", "sum_abcd")} == {
        "a_navigation": 2, "b_controls": 1, "c_containers": 2, "d_headings": 1,
        "e_words": 12, "f_coloured": 3, "sum_abcd": 6}   # f: the red line and the two links (blue by default)


def test_first_screen_and_whole_document(page):
    got = two(page, "<h1>Top</h1><div style='height:1500px'></div><h2>Below the fold</h2><button>Later</button>"
                    "<div style='height:80px;overflow:auto'><div style='height:400px'></div><p>In a scroller</p></div>")
    assert got["first_screen"]["d_headings"] == 1 and got["document"]["d_headings"] == 2
    assert got["first_screen"]["b_controls"] == 0 and got["document"]["b_controls"] == 1
    assert got["first_screen"]["e_words"] == 1
    assert got["document"]["e_words"] == 1 + 3 + 1 + 3   # the scroller's words are reachable by scrolling it
    assert got["document"]["sum_abcd"] == sum(got["document"][k] for k in
                                              ("a_navigation", "b_controls", "c_containers", "d_headings"))


@pytest.mark.parametrize("box", [
    "<section class='card' style='border:1px solid #ccc;background:#f4f4f4;padding:8px'>Card</section>",
    "<div style='border:1px solid #ccc;padding:8px'>Card</div>",                # the tag swapped, border kept
    "<div style='background:#f4f4f4;padding:8px'>Card</div>",                  # the border removed, the box kept
    "<div style='box-shadow:0 1px 4px #0003;padding:8px'>Card</div>",          # only a shadow
    "<div role='region' aria-label='Card' style='padding:8px'>Card</div>",     # only a role
    "<div role='presentation' style='border-top:1px solid #ccc;padding:8px'>Card</div>",
])
def test_a_card_counts_whatever_its_tag(page, box):
    got = two(page, box)
    assert got["first_screen"]["c_containers"] == 1, box
    assert got["document"]["c_containers"] == 1, box


def test_an_unstyled_box_is_not_a_container(page):
    got = two(page, "<div style='padding:8px'>Plain</div><section style='padding:8px'>Unnamed section</section>"
                    "<div style='background:#fff'>Same as the page</div><p>Text <code style='background:#eee'>x1</code></p>")
    assert got["document"]["c_containers"] == 0


@pytest.mark.parametrize("hide, reason", [
    ("position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);white-space:nowrap",
     "clipped to 1 px or less"),
    ("position:absolute;width:1px;height:1px;margin:-1px;overflow:hidden;clip-path:inset(50%);white-space:nowrap",
     "clipped to 1 px or less"),
    ("position:absolute;left:-9999px", "off screen"),
    ("opacity:0", "opacity 0"),
    ("color:transparent", "transparent text"),
    ("color:#fff", "same colour as its background"),
])
def test_text_moved_into_a_visually_hidden_box_is_found(page, hide, reason):
    got = two(page, f"<p>Seen words</p><span id='moved' style='{hide}'>Three moved words</span>")
    assert got["document"]["e_words"] == 2 and got["first_screen"]["e_words"] == 2
    g = got["g_hidden_words"]
    assert g["visually_hidden"] == 3 and g["not_allowed"] == 3 and g["allowed"] == 0
    assert [(i["where"], i["reason"], i["words"], i["text"]) for i in g["reported"]] == [
        ("#moved", reason, 3, "Three moved words")]


def test_text_in_a_box_collapsed_to_nothing_is_found(page):
    got = two(page, "<p>Seen</p><div style='max-height:0;overflow:hidden'><p id='folded'>Folded away words</p></div>")
    assert got["document"]["e_words"] == 1
    assert [(i["where"], i["reason"], i["words"]) for i in got["g_hidden_words"]["reported"]] == [
        ("#folded", "clipped to 1 px or less", 3)]


def test_the_visually_hidden_class_is_found_without_its_class_name(page):
    got = two(page, "<style>.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}</style>"
                    "<p>Seen</p><p class='sr'>Renamed class words</p>")
    assert got["g_hidden_words"]["reported"][0]["words"] == 3


def test_aria_hidden_decorative_text_is_not_counted(page):
    got = two(page, "<p>Seen</p><span aria-hidden='true'>decor glyph words</span>"
                    "<span aria-hidden='true' style='position:absolute;left:-9999px'>hidden decor</span>"
                    "<div class='nsf-presence'>entity words</div>")
    assert got["document"]["e_words"] == 1
    assert got["g_hidden_words"]["words"] == 0 and got["g_hidden_words"]["reported"] == []


def test_an_allow_listed_skip_link_is_not_reported(page):
    body = ("<a class='skip' href='#main' style='position:absolute;left:-9999px'>Skip to content</a>"
            "<main id='main'><p>Seen</p></main>")
    listed = two(page, body, [row("console.skip-link", section="main")])["g_hidden_words"]
    assert listed["reported"] == [] and listed["allowed"] == 3
    assert listed["allowed_items"][0]["kind"] == "skip link"
    assert listed["allowed_items"][0]["row"] == "console.skip-link"
    unlisted = two(page, body)["g_hidden_words"]   # no row names it: reported
    assert [(i["kind"], i["words"]) for i in unlisted["reported"]] == [("skip link", 3)]


def test_live_regions_and_names_of_visible_controls_are_allowed_only_with_a_row(page):
    vh = "position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)"
    body = (f"<button id='menu'><span style='{vh}'>Menu</span>&#9776;</button>"
            f"<p id='news' role='status' style='{vh}'>Saved</p>"
            f"<span id='lab' style='{vh}'>Search</span><input id='q' aria-labelledby='lab'>"
            f"<div id='find'><label><span style='{vh}'>Find</span><input></label></div>"
            f"<h1 id='home' style='{vh}'>Presence</h1>"
            f"<div style='{vh}'>Help moved out of sight</div>")
    rows = [row("console.menu", controls=["menu"]), row("console.news", controls=["news"]),
            row("console.search", controls=["q"]), row("console.home", controls=["home"]),
            row("console.find", controls=["find"])]
    g = two(page, body, rows)["g_hidden_words"]
    assert sorted((i["kind"], i["row"]) for i in g["allowed_items"]) == [
        ("heading", "console.home"), ("live region", "console.news"), ("name of a visible element", "console.find"),
        ("name of a visible element", "console.menu"), ("name of a visible element", "console.search")]
    assert [(i["kind"], i["text"]) for i in g["reported"]] == [("other", "Help moved out of sight")]
    assert g["allowed"] == 5 and g["not_allowed"] == 5
    bare = two(page, body)["g_hidden_words"]
    assert bare["allowed"] == 0 and bare["not_allowed"] == 10


def test_a_button_moved_into_a_closed_details_is_found(page):
    body = ("<p>Seen</p><details id='more'><summary>More options</summary>"
            "<button id='erase'>Erase</button><a href='#x'>Unlisted link</a></details>")
    got = two(page, body)
    assert got["document"]["b_controls"] == 1   # only the summary shows
    h = got["h_closed_controls"]
    assert h["controls"] == 2 and h["unmatched"] == 2 and h["matched"] == 0
    assert h["unmatched_items"][0]["in"][0]["kind"] == "details"
    assert h["unmatched_items"][0]["in"][0]["name"] == "More options"
    by_id = two(page, body, [row("console.erase", controls=["erase", "more"])])["h_closed_controls"]
    assert by_id["matched"] == 1 and by_id["matched_items"][0]["row"] == "console.erase"
    by_fold = two(page, body, [row("console.erase", controls=["erase"], shows="inside the fold 'More options'")])
    assert by_fold["h_closed_controls"]["matched"] == 1
    not_naming = two(page, body, [row("console.erase", controls=["erase"])])   # lists the control, not the fold
    assert not_naming["h_closed_controls"]["matched"] == 0
    by_section = two(page, body, [row("console.erase", controls=["erase"], section="tools"),
                                  row("console.disclose.more", section="tools", shows="inside the fold 'More options'")])
    assert by_section["h_closed_controls"]["matched_items"][0]["row"] == "console.erase"
    elsewhere = two(page, body, [row("console.erase", controls=["erase"], section="tools"),
                                 row("console.disclose.more", section="other", shows="inside the fold 'More options'")])
    assert elsewhere["h_closed_controls"]["matched"] == 0


def test_collapsed_regions_closed_dialogs_and_hidden_sections_hold_controls(page):
    body = ("<button aria-expanded='false' aria-controls='panel'>Filters</button>"
            "<div id='panel' hidden><input id='since'></div>"
            "<button aria-controls='dlg'>Open</button><dialog id='dlg'><button id='ok'>OK</button></dialog>"
            "<dialog id='stray'><button>Elsewhere</button></dialog>"
            "<section id='land'><div id='later' hidden><button id='retry'>Try again</button></div></section>")
    h = two(page, body, landing="#land")["h_closed_controls"]
    kinds = {i["id"]: [d["kind"] for d in i["in"]] for i in h["unmatched_items"]}
    assert kinds == {"since": ["collapsed"], "ok": ["dialog"], "retry": ["hidden"]}   # #stray: nothing opens it


def test_hidden_words_of_the_landing_sections(page):
    body = ("<section id='land'><p>Seen</p><p id='help' hidden>Four words of help</p></section>"
            "<section id='other' hidden><p>Another view entirely</p></section>")
    plain = two(page, body, landing="#land")["g_hidden_words"]
    assert plain["in_hidden_elements"] == 4 and plain["reported"][0]["where"] == "#help"
    always = two(page, body, [row("console.disclose.help", ["help"], shows="always")], landing="#land")
    assert always["g_hidden_words"]["in_hidden_elements"] == 4
    when = two(page, body, [row("console.disclose.help", ["help"], shows="while the field has focus")],
               landing="#land")["g_hidden_words"]
    assert when["in_hidden_elements"] == 0 and when["exempt_by_shows"] == 4 and when["words"] == 0


def test_a_conditional_row_exempts_only_the_words_it_names(page):
    body = ("<section id='land'><div id='box' hidden><p id='note'>Two words</p><p>Three more words</p></div></section>")
    g = two(page, body, [row("console.disclose.note", ["note"], shows="while research is on")],
            landing="#land")["g_hidden_words"]
    assert (g["exempt_by_shows"], g["in_hidden_elements"]) == (2, 3)
    assert g["reported"] == [{"where": "#box", "words": 3, "text": "Three more words"}]


def test_judge_counts_words_and_rows():
    raw = {"first_screen": {}, "document": {},
           "visually_hidden": [{"where": "#a", "reason": "off screen", "words": 2, "text": "a b", "kind": "skip link",
                                "keys": ["main"]},
                               {"where": "#b", "reason": "opacity 0", "words": 5, "text": "c", "kind": "other",
                                "keys": ["main"]}],
           "hidden": [{"where": "#c", "words": 4, "parts": [{"keys": ["c"], "words": 4, "text": "d"}]}],
           "closed": [{"where": "summary", "id": "", "name": "Read aloud",
                       "in": [{"kind": "details", "where": "#f", "name": "Voice", "keys": ["f"]}]}]}
    rows = [row("skip", section="main"), row("voice", controls=["f"], scripted=[{"role": "button", "name": "Read aloud"}])]
    got = judge(raw, rows)
    assert (got["g_hidden_words"]["words"], got["g_hidden_words"]["allowed"], got["g_hidden_words"]["not_allowed"]) == (
        11, 2, 9)   # an "other" item is never allowed, even when a row names its id
    assert got["h_closed_controls"]["matched_items"][0]["row"] == "voice"
