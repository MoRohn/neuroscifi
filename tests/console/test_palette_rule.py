"""The owner's colour rule, enforced (OMNIMIND lane U, ADR-079; the outputs audit found no test for it): the console and
what NeuroSciFi makes are grayscale; a hue appears only on warning and danger, on the Presence entity's own flairs and
in the header emblem's own colours (the --em-* tokens, defined only in the marked emblem block of presence/web/theme.css:
ADR-099), and green nowhere but the entity's mint flair and its "verified" emphasis (ADR-153: the --pc-e-* tokens, defined
only in presence/web/theme.css and painted only on the things the entity makes). Every colour literal in every stylesheet, script and page of
the console, presence, voice, Pocket and artifacts web folders (a glob, so a new file is scanned without editing this
test; package 3A) and in the made pictures' palette is checked against that, declaration by declaration."""
import colorsys
import re
from pathlib import Path

import pytest

from neuroscifi.artifacts.make import svg_base

SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
WEB_FOLDERS = ("console", "presence", "voice", "pocket", "artifacts")
SUFFIXES = ("css", "mjs", "js", "html")
FILES = tuple(sorted(p.relative_to(SRC).as_posix() for folder in WEB_FOLDERS for suffix in SUFFIXES
                     for p in (SRC / folder / "web").glob(f"*.{suffix}")))
# The files the rule named one by one before the glob (it must never scan less than it did).
NAMED_BEFORE = ("console/web/console.css", "console/web/console.js", "console/web/index.html",
                "console/web/artifacts.mjs", "presence/web/ui.css", "presence/web/theme.css", "voice/web/voice.css",
                "artifacts/web/explorable.css")
# Hue literals that were in place before PRESENCE in files the rule did not scan until the glob. Each entry is one
# literal on one line, so nothing new can join; the file's owner removes its entry when the literal goes.
#   presence/web/theme.mjs:13-16: TOKENS, the entity's five flair tones (light and dark) for the entity's own contrast
#   check, the same values as theme.css's --pc-* tokens. Present before PRESENCE; owned by the Presence Cortex palette
#   (no PRESENCE package changes theme.mjs; the nearest owner is 4B, the entity's vocabulary).
ALLOWED_SCRIPT_HUES = {
    ("presence/web/theme.mjs", 13, (180, 92, 255)), ("presence/web/theme.mjs", 13, (74, 156, 255)),
    ("presence/web/theme.mjs", 14, (61, 221, 178)), ("presence/web/theme.mjs", 14, (255, 201, 40)),
    ("presence/web/theme.mjs", 14, (244, 92, 167)),
    ("presence/web/theme.mjs", 15, (194, 125, 255)), ("presence/web/theme.mjs", 15, (107, 175, 255)),
    ("presence/web/theme.mjs", 16, (82, 227, 190)), ("presence/web/theme.mjs", 16, (255, 210, 74)),
    ("presence/web/theme.mjs", 16, (247, 125, 185)),
}
GRAY = 16                        # the largest spread of R, G and B a gray may have (the console's grays are warm: 2-9)
# where a hue is allowed: the warning and danger tokens (and their fallbacks), the entity's five flair tones, and the
# header emblem's own tokens, but only inside its marked block of theme.css (ADR-099: a name rule alone cannot say where)
HUE_NAMES = re.compile(r"^--(warn|danger|rust)(-[a-z]+)?$|^--pc-(purple|blue|mint|yellow|pink)$")
# one part of one thing the entity holds may carry one of seven emphasis colours (docs/presence/EXPRESSIVE_FORM.md)
EMPHASIS = re.compile(r"^--pc-e-(attend|inform|explore|insight|verified|unsure|trouble)$")
EMPHASIS_USE = re.compile(r"var\(\s*--pc-e\b")
EMPHASIS_HOME = re.compile(r"^(\.pc-e-[a-z]+|\.pc-svg path\.pc-thing\.pc-lit\S*)$")
EMBLEM_NAMES = re.compile(r"^--em-")
EMBLEM_HOME = "presence/web/theme.css"
EMBLEM_BLOCK = re.compile(r"/\* nsf-emblem:begin.*?/\* nsf-emblem:end \*/", re.S)
HUE_FALLBACK = re.compile(r"var\(--(warn|danger|rust)[a-z-]*\s*,\s*$")
FLAIRS = re.compile(r"^--pc-(purple|blue|mint|yellow|pink)$")
HEX = re.compile(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})(?![0-9a-zA-Z_-])")
RGB = re.compile(r"rgba?\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)")
NAMED = re.compile(r"(?<![\w-])(green|lime|olive|teal|aqua|cyan|blue|navy|purple|fuchsia|magenta|red|maroon|orange|"
                   r"yellow|pink|brown|rebeccapurple)(?![\w-])", re.I)


def colours(text):
    """(start, (r, g, b)) of every hex or rgb() literal in `text`."""
    for m in HEX.finditer(text):
        h = m.group(1)
        h = "".join(c * 2 for c in h) if len(h) == 3 else h
        yield m.start(), tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
    for m in RGB.finditer(text):
        yield m.start(), tuple(int(x) for x in m.groups())


def is_green(rgb) -> bool:
    hue, _, _ = colorsys.rgb_to_hsv(*(c / 255 for c in rgb))
    return max(rgb) - min(rgb) > GRAY and 70 <= hue * 360 <= 170


def declarations(css):
    """(selector, property, value) of every declaration; the innermost block is the selector (an @media block's
    rules are found inside it)."""
    css = re.sub(r"/\*.*?\*/", " ", css, flags=re.S)
    for m in re.finditer(r"([^{}]*)\{([^{}]*)\}", css):
        selector = " ".join(m.group(1).split())
        for decl in m.group(2).split(";"):
            name, sep, value = decl.partition(":")
            if sep:
                yield selector, name.strip(), value


def problems_css(css: str, where: str) -> list[str]:
    """The colour rule; an --em-* token may be defined only between the nsf-emblem markers of theme.css."""
    blocks = EMBLEM_BLOCK.findall(css) if where == EMBLEM_HOME else []
    rest = EMBLEM_BLOCK.sub(" ", css) if where == EMBLEM_HOME else css
    out = [f"{where}: {name} is defined outside the nsf-emblem block of {EMBLEM_HOME}: {selector}"
           for selector, name, _ in declarations(rest) if EMBLEM_NAMES.match(name)]
    out += _problems(rest, where, emblem=False)
    for block in blocks:
        out += _problems(block, where, emblem=True)
    return out


def _problems(css: str, where: str, emblem: bool) -> list[str]:
    out = []
    for selector, name, value in declarations(css):
        ours = where == EMBLEM_HOME and EMPHASIS.match(name)
        if EMPHASIS_USE.search(value) and not (where == EMBLEM_HOME and EMPHASIS_HOME.match(selector)):
            out.append(f"{where}: an emphasis colour of the entity on something else: {selector} {{{name}}}")
        for start, rgb in colours(value):
            if max(rgb) - min(rgb) <= GRAY or ours:
                continue
            if is_green(rgb) and not FLAIRS.match(name):
                out.append(f"{where}: green {rgb} in {selector} {{{name}}}")
            elif not (HUE_NAMES.match(name) or (emblem and EMBLEM_NAMES.match(name))
                      or HUE_FALLBACK.search(value[:start])):
                out.append(f"{where}: hue {rgb} outside warning, danger and the entity's flairs: {selector} {{{name}}}")
        if NAMED.search(value) and name not in ("content", "font-family"):
            out.append(f"{where}: a named colour in {selector} {{{name}: {value.strip()[:60]}}}")
    return out


# A script's line comment: `//` not inside an address (`https://`) or right after a quote (`"//cdn"`). Only scripts
# have them: in a page or a stylesheet `//` is text (an address), so stripping it there would hide a colour after it.
LINE_COMMENT = re.compile(r"(?<![:\"'`])//.*")


def uncommented(line: str, where: str) -> str:
    return LINE_COMMENT.sub(" ", line) if where.endswith((".js", ".mjs")) else line


def problems_script(text: str, where: str) -> list[str]:
    """Scripts and the page may not paint with a literal colour at all: they use the stylesheets' tokens."""
    return [f"{where}: colour literal {rgb}" for _, rgb in hue_lines(text, where)]


def hue_lines(text: str, where: str) -> list[tuple[int, tuple]]:
    """(line, rgb) of every hue literal in a script or page, line by line; a script's line comments are left out."""
    return [(n, rgb) for n, line in enumerate(text.splitlines(), 1)
            for _, rgb in colours(uncommented(line, where)) if max(rgb) - min(rgb) > GRAY]


@pytest.mark.parametrize("name", FILES)
def test_every_web_file_keeps_the_colour_rule(name):
    text = (SRC / name).read_text(encoding="utf-8")
    if name.endswith(".css"):
        found = problems_css(text, name)
    else:
        found = [f"{name}:{n}: colour literal {rgb}" for n, rgb in hue_lines(text, name)
                 if (name, n, rgb) not in ALLOWED_SCRIPT_HUES]
    assert found == []


def test_the_glob_scans_every_web_folder_and_never_less_than_before():
    assert set(NAMED_BEFORE) <= set(FILES)
    for folder in WEB_FOLDERS:
        assert any(f.startswith(f"{folder}/web/") for f in FILES), folder
    assert {"pocket/web/style.css", "pocket/web/mobile.js", "pocket/web/index.html", "presence/web/shell.css",
            "presence/web/shell.mjs", "presence/web/destinations.mjs"} <= set(FILES)
    assert len(FILES) >= 46


def test_every_allowed_hue_is_still_where_it_was():
    """The allow-list stays minimal: an entry whose literal has moved or gone fails until it is removed."""
    for name, line, rgb in sorted(ALLOWED_SCRIPT_HUES):
        assert (line, rgb) in hue_lines((SRC / name).read_text(encoding="utf-8"), name), (name, line, rgb)


def test_the_made_pictures_palette_is_gray_but_for_warning_and_danger():
    for palette in (svg_base.LIGHT, svg_base.DARK):
        for key, value in palette.items():
            (_, rgb), = colours(value)
            if key in ("warn", "danger"):
                assert not is_green(rgb)
            else:
                assert max(rgb) - min(rgb) <= GRAY, (key, value)


def test_the_rule_catches_green_and_hue_where_none_is_allowed():
    """The checker itself fails on what it exists to catch (so a green it misses cannot pass by accident)."""
    assert problems_css(".card { color: #2e8b57; }", "x")                     # green text
    assert problems_css(".chart { fill: rgb(29, 95, 163); }", "x")            # the old heat map's blue
    assert problems_css(".chart { fill: green; }", "x")                       # a named colour
    assert problems_css(":root { --warn: #3ddd52; }", "x")                    # green even on a warning
    assert problems_css("@media (x) { .a { --ok: #3DDDB2; } }", "x")          # mint outside the entity
    assert problems_script("const BLUE = '#1d5fa3';", "x.mjs")
    assert not problems_script("const ok = 1; // the old '#1d5fa3'", "x.mjs")              # a script's comment
    assert problems_script("const u = 'https://a.invalid'; const c = '#1d5fa3';", "x.mjs")  # not a comment
    assert problems_script('<a href="https://a.invalid">x</a><b class="#1d5fa3">', "x.html")  # an address in a page
    assert problems_script("<p>// #1d5fa3</p>", "x.html")                                  # no // comments in HTML
    assert not problems_css(":root { --warn: #8A3A14; --pc-mint: #3DDDB2; --ink: #1D191B; }", "x")
    assert not problems_css(".b { color: var(--rust, #a33); }", "x")


def test_the_emblem_hue_is_allowed_only_in_its_marked_block_of_theme_css():
    """ADR-099: --em-* may carry the emblem's hue only between the nsf-emblem markers of presence/web/theme.css; the
    same token anywhere else fails, hued or not, and a hue on any other name inside the block fails too."""
    block = "/* nsf-emblem:begin (generated) */\n:root{--em-stop-0:#0B7A8B;--em-node:#1D191B}\n/* nsf-emblem:end */"
    assert not problems_css(block, EMBLEM_HOME)
    assert problems_css(block, "console/web/console.css")                          # the block copied elsewhere
    assert problems_css(":root{--em-stop-0:#0B7A8B}", EMBLEM_HOME)                 # theme.css, outside the markers
    assert problems_css(":root{--em-node:#1D191B}", EMBLEM_HOME)                   # outside, even without a hue
    assert problems_css(".x{--em-stop-0:#0B7A8B}", "voice/web/voice.css")
    assert problems_css(block.replace("--em-stop-0", "--accent"), EMBLEM_HOME)      # a hue on another name
    assert problems_css(block.replace("#0B7A8B", "#2e8b57"), EMBLEM_HOME)            # green, even in the block
    real = (SRC / EMBLEM_HOME).read_text(encoding="utf-8")
    assert len(EMBLEM_BLOCK.findall(real)) == 1 and "--em-stop-0" in EMBLEM_BLOCK.search(real).group(0)


def test_the_emphasis_colours_belong_to_the_entitys_things_only():
    """ADR-153: the seven tokens have one home, and nothing but what the entity holds is painted with them."""
    token, lit = ":root{--pc-e-verified:#009E7E}", ".pc-svg path.pc-thing.pc-lit{stroke:var(--pc-e)}"
    assert not problems_css(token + lit + ".pc-e-verified{--pc-e:var(--pc-e-verified)}", EMBLEM_HOME)
    assert problems_css(token, "console/web/console.css") and problems_css(lit, "console/web/console.css")
    for bad in (".btn{color:var(--pc-e-verified)}", ".pc-svg path{stroke:var(--pc-e)}", ".pc-word,.x{color:var(--pc-e)}"):
        assert problems_css(bad, EMBLEM_HOME), bad
    assert problems_css(":root{--pc-e-party:#009E7E}", EMBLEM_HOME)
