"""The brand assets have one source (scripts/brand/build_brand.py): the existing brain icon's drawing (byte-identical to
the banner's hash-locked emblem group) and build_wordmark.py's glyphs. Every file is current, carries no tagline,
subtitle, description, text, font, script or external reference, draws the icon's own geometry, meets 3:1 on its
theme, and the rendered emblems are not blank and are symmetric. Pure Python: no browser."""
import hashlib
import importlib.util
import re
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRAND = ROOT / "docs" / "assets" / "brand"
SVG = "{http://www.w3.org/2000/svg}"

_spec = importlib.util.spec_from_file_location("build_brand", ROOT / "scripts" / "brand" / "build_brand.py")
bb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bb)
wm = bb.wm

# The same locks as tests/test_brand_wordmark.py: the banner's emblem group and the icon file.
BANNER_GROUP_SHA256 = "e3a01d3db6176fedd5685a0d2eaee81f2c804482746f1135fe3115e91d112714"
ICON_SHA256 = "9cec14c79eabc1d4a7ff570e827267700f37de23f784183bbd3d3ded9717ca2a"
REMOVED = ("nsf-tagline", "nsf-subtitle", "A developmental AI built around one artificial connectome", "<desc")
EMBLEM_FILES = ["neuroscifi-emblem.svg"] + [f"neuroscifi-emblem-{v}.svg" for v in
                                            ("light", "dark", "mono-light", "mono-dark")]
# the header emblem (the owner's answer A2, promoted from options/): the theme files and the NeuroSF lockup draw it
A2_FILES = ["neuroscifi-emblem-light.svg", "neuroscifi-emblem-dark.svg", "neurosf-logo-light.svg",
            "neurosf-logo-dark.svg"]
OPTION_FILES = [f"options/emblem-option-{k}-{v}.svg" for k in bb.ORDER for v in ("light", "dark", "light-as-given")]


def generated_svgs():
    return sorted(str(p.relative_to(BRAND)) for p in bb.text_outputs() if p.suffix == ".svg") + [
        "options/emblem-options.svg"]


def parts(text):
    """{part: sorted element data} of an emblem drawn by build_brand.emblem_body (ids end in -hemispheres etc.)."""
    root = ET.fromstring(text)
    out = {}
    for g in root.iter(SVG + "g"):
        m = re.search(r"-(hemispheres|folds|links|nodes)$", g.get("id") or "")
        if m:
            out[m.group(1)] = sorted(
                tuple((k, el.get(k)) for k in ("d", "transform", "cx", "cy", "r") if el.get(k) is not None)
                for el in g)
    return out


def icon_parts():
    """The icon's own still drawing, read from neuroscifi-icon.svg independently of the builder."""
    icon = (BRAND / "neuroscifi-icon.svg").read_text()
    brain = ET.fromstring(bb.group_at(icon, bb.ICON_OPEN)).find("g[@class='brain']")

    def data(els, keys):
        return sorted(tuple((k, el.get(k)) for k in keys if el.get(k) is not None) for el in els)
    return {"hemispheres": data(brain.findall("path[@class='hemi']"), ("d", "transform")),
            "folds": data(brain.find("g[@class='gyri']"), ("d", "transform")),
            "links": data(brain.find("g[@class='links']"), ("d", "transform")),
            "nodes": data([c for c in brain.iter("circle") if c.get("class") == "node"], ("cx", "cy", "r"))}


def test_every_output_is_current():
    assert bb.main(["--check"]) == 0, "run .omc/bin/capped .venv/bin/python scripts/brand/build_brand.py"


def test_no_file_holds_the_tagline_text_fonts_scripts_or_external_references():
    for name in generated_svgs():
        text = (BRAND / name).read_text()
        root = ET.fromstring(text)
        for removed in REMOVED:
            assert removed not in text, (name, removed)
        for bad in ("<text", "font-family", "@font-face", "@import", "<script", "<foreignObject", "<animate", "<set ",
                    "javascript:"):
            assert bad not in text, (name, bad)
        for el in root.iter():
            for attr in ("href", "{http://www.w3.org/1999/xlink}href"):
                ref = el.get(attr)
                assert ref is None or ref.startswith(("#", "data:image/png;base64,")), (name, ref)
        assert all(u.startswith("#") for u in re.findall(r"url\(([^)]*)\)", text)), name
        labelled = root.get("aria-labelledby", "").split()
        titles = {t.get("id"): t.text for t in root.iter(SVG + "title")}
        assert root.get("role") == "img" and titles.get(labelled[0]), name


def test_the_static_emblems_and_options_have_no_style_and_no_animation():
    for name in EMBLEM_FILES + OPTION_FILES + ["neuroscifi-logo-light.svg", "neuroscifi-logo-dark.svg",
                                               "neurosf-logo-light.svg", "neurosf-logo-dark.svg"]:
        text = (BRAND / name).read_text()
        assert "<style" not in text and "style=" not in text and "animation" not in text, name
        assert "<rect" not in text, name        # transparent: no background


def test_the_icon_and_the_banner_hold_the_same_locked_drawing():
    icon = (BRAND / "neuroscifi-icon.svg").read_text()
    banner = (BRAND / "neuroscifi-banner.svg").read_text()
    assert hashlib.sha256(icon.encode()).hexdigest() == ICON_SHA256
    banner_group = bb.group_at(banner, bb.BANNER_OPEN)
    assert hashlib.sha256(banner_group.encode()).hexdigest() == BANNER_GROUP_SHA256
    brain = '<g class="brain">'
    assert bb.group_at(icon, brain) == bb.group_at(banner_group, brain)


def test_the_static_emblem_is_the_icons_geometry():
    expected = icon_parts()
    assert [len(expected[k]) for k in ("hemispheres", "folds", "links", "nodes")] == [2, 16, 7, 30]
    for name in [f for f in EMBLEM_FILES if f not in A2_FILES] + [f for f in OPTION_FILES if "-a-" in f] + [
            "neuroscifi-logo-light.svg", "neuroscifi-logo-dark.svg"]:
        assert parts((BRAND / name).read_text()) == expected, name
    # the icon's line widths and opacities, as presentation attributes
    root = ET.fromstring((BRAND / "neuroscifi-emblem.svg").read_text())
    groups = {g.get("id").rsplit("-", 1)[1]: g for g in root.iter(SVG + "g") if g.get("id")}
    assert (groups["hemispheres"].get("stroke-width"), groups["folds"].get("stroke-width"),
            groups["folds"].get("opacity"), groups["links"].get("stroke-width"), groups["links"].get("opacity")) == (
        "4", "4", ".55", "2", ".35")


def test_option_b_is_a_subset_of_the_icon_with_the_recorded_widths():
    ref = icon_parts()
    _, changes = bb.compact_cut(bb.reference())
    for theme in ("light", "dark", "light-as-given"):
        text = (BRAND / f"options/emblem-option-b-{theme}.svg").read_text()
        got = parts(text)
        for part in ("hemispheres", "folds", "links"):
            assert set(got[part]) <= set(ref[part]), part
        assert got["hemispheres"] == ref["hemispheres"]
        assert 0 < len(got["folds"]) < len(ref["folds"]) and len(got["nodes"]) < len(ref["nodes"])
        ref_nodes = {tuple(kv for kv in n if kv[0] != "r") for n in ref["nodes"]}
        assert all(tuple(kv for kv in n if kv[0] != "r") in ref_nodes and dict(n)["r"] == wm.fmt(changes["node-r"])
                   for n in got["nodes"])
        root = ET.fromstring(text)
        for g in root.iter(SVG + "g"):
            if re.search(r"-(hemispheres|folds|links)$", g.get("id") or ""):
                assert g.get("stroke-width") == wm.fmt(changes["stroke-width"]), g.get("id")
        # the stated rule: the thinnest line is at least 1.5 px when drawn 32 px tall
        side = float(root.get("viewBox").split()[2])
        assert changes["stroke-width"] * 32 / side >= 1.5 - 1e-9


def test_option_a2_is_the_icons_geometry_with_heavier_lines():
    ref = icon_parts()
    _, changes = bb.optical(bb.reference())

    def centres(nodes):
        return sorted(tuple(kv for kv in n if kv[0] != "r") for n in nodes)
    for name in [f"options/emblem-option-a2-{theme}.svg" for theme in ("light", "dark", "light-as-given")] + A2_FILES:
        text = (BRAND / name).read_text()
        got = parts(text)
        for part in ("hemispheres", "folds", "links"):
            assert got[part] == ref[part], (name, part)   # every path, the same d and transform
        assert centres(got["nodes"]) == centres(ref["nodes"]), name
        assert {dict(n)["r"] for n in got["nodes"]} == {wm.fmt(changes["node-r"])}, name
        root = ET.fromstring(text)
        side = bb.view_box(bb.optical(bb.reference())[0])[2]      # the emblem's own view box (a lockup has its own)
        if not name.startswith("neurosf-"):
            assert float(root.get("viewBox").split()[2]) == side, name
        g = {e.get("id").rsplit("-", 1)[1]: e for e in root.iter(SVG + "g")
             if re.search(r"-(hemispheres|folds|links|nodes)$", e.get("id") or "")}
        assert g["hemispheres"].get("stroke-width") == wm.fmt(changes["outline"])
        assert (g["folds"].get("stroke-width"), g["folds"].get("opacity")) == (
            wm.fmt(changes["folds"]), wm.fmt(changes["fold-opacity"]))
        assert (g["links"].get("stroke-width"), g["links"].get("opacity")) == (
            wm.fmt(changes["links"]), wm.fmt(changes["link-opacity"]))
        assert abs(changes["outline"] * 32 / side - bb.A2["outline_px"]) < 0.01
    # the light theme: the inner tint is off and the colours reach the darker target kept for A2; the promoted light
    # files are the option's drawing and colours exactly
    light = (BRAND / "options/emblem-option-a2-light.svg").read_text()
    assert "-fill" not in light and 'fill="none"' in light
    stops, nodes = _paint(light)
    assert all(wm.contrast(c, bb.LIGHT_BG) >= bb.A2["light_target"] for c in stops + nodes)
    for theme in ("light", "dark"):
        option = (BRAND / f"options/emblem-option-a2-{theme}.svg").read_text()
        header = (BRAND / f"neuroscifi-emblem-{theme}.svg").read_text()
        assert parts(header) == parts(option) and _paint(header) == _paint(option), theme
        assert _paint((BRAND / f"neurosf-logo-{theme}.svg").read_text()) == _paint(option), theme


def test_option_c_is_the_concept_sheets_emblem():
    concept = ET.fromstring(bb.CONCEPT_GROUP)
    paths = sorted(p.get("d") for p in concept.findall("path"))
    circles = sorted((c.get("cx"), c.get("cy"), c.get("r")) for c in concept.findall("circle"))
    for theme in ("light", "dark", "light-as-given"):
        got = parts((BRAND / f"options/emblem-option-c-{theme}.svg").read_text())
        assert sorted(dict(e)["d"] for k in ("hemispheres", "folds") for e in got[k]) == paths
        assert sorted((dict(e)["cx"], dict(e)["cy"], dict(e)["r"]) for e in got["nodes"]) == circles
    # the copy in build_brand.py is the sheet's own drawing (the sheet lives in the untracked .omc/ hand-off folder;
    # where it is present, the copy must equal it)
    if bb.CONCEPT_SHEET.exists():
        assert bb.concept_from_sheet(bb.CONCEPT_SHEET.read_text()) == (
            bb.CONCEPT_GROUP, bb.CONCEPT_GRADIENT, bb.CONCEPT_LIGHT_NODE)


def _paint(text):
    """(stroke gradient stop colours, node colours) of every emblem in a file."""
    root = ET.fromstring(text)
    stops = [s.get("stop-color") for g in root.iter() if (g.get("id") or "").endswith("-stroke")
             for s in g.iter(SVG + "stop")]
    nodes = [g.get("fill") for g in root.iter(SVG + "g") if (g.get("id") or "").endswith("-nodes")]
    return stops, nodes


def test_every_emblem_colour_meets_3_to_1_on_its_theme():
    themed = {"light": bb.LIGHT_BG, "dark": bb.DARK_BG}
    files = {"neuroscifi-emblem.svg": "dark"}
    for theme in themed:
        for name in (f"neuroscifi-emblem-{theme}.svg", f"neuroscifi-emblem-mono-{theme}.svg",
                     f"neuroscifi-logo-{theme}.svg", f"neurosf-logo-{theme}.svg"):
            files[name] = theme
        for key in bb.ORDER:
            files[f"options/emblem-option-{key}-{theme}.svg"] = theme
    for name, theme in files.items():
        stops, nodes = _paint((BRAND / name).read_text())
        assert stops and nodes, name
        for colour in stops + nodes:
            assert wm.contrast(colour, themed[theme]) >= 3.0, (name, colour)
    # the dark theme uses the icon's own colours unchanged; the as-given files keep the source's colours
    assert _paint((BRAND / "neuroscifi-emblem-dark.svg").read_text()) == (["#22D3EE", "#818CF8", "#E879F9"],
                                                                         ["#FFFFFF"])
    for key, em in bb.emblems()[0].items():
        stops, nodes = _paint((BRAND / f"options/emblem-option-{key}-light-as-given.svg").read_text())
        assert stops == em.given("light")["stroke"] and nodes == [em.given("light")["node"]]


def _alpha(path):
    w, h, rows = bb.png_read(path.read_bytes())
    return w, h, [[r[x * 4 + 3] for x in range(w)] for r in rows]


def test_option_renders_are_not_blank_and_are_symmetric():
    for key in bb.ORDER:
        for theme in ("light", "dark"):
            for n in bb.SIZES:
                w, h, alpha = _alpha(bb.OPTION_RASTER / f"option-{key}-{theme}-{n}.png")
                assert (w, h) == (n, n)
                drawn = sum(a > 25 for row in alpha for a in row)
                assert drawn > n * n // 10, (key, theme, n, drawn)
                differ = sum(abs(row[x] - row[w - 1 - x]) > 51 for row in alpha for x in range(w))
                assert differ <= 0.02 * drawn, (key, theme, n, differ, drawn)


def test_the_banner_is_centred():
    text = (BRAND / "neuroscifi-banner.svg").read_text()
    dx, dy = map(float, re.search(r'id="nsf-lockup" transform="translate\(([-\d.]+) ([-\d.]+)\)"', text).groups())
    group = ET.fromstring(bb.group_at(text, bb.BANNER_OPEN))
    tx, ty, k = 250, 200, 1.2           # the locked group's own transform: translate(250 200) scale(1.2) translate(-128 -127)
    assert bb.BANNER_OPEN == '<g transform="translate(250 200) scale(1.2) translate(-128 -127)">'
    xs, ys = [], []
    for p in group.iter("path"):
        if p.get("class") == "hemi":
            f = bb.transform_fn(p.get("transform"))
            for sub in bb.subpaths(p.get("d")):
                for x, y in map(f, sub):
                    xs += [tx + (x - 128) * k + dx]
                    ys += [ty + (y - 127) * k + dy]
    wx, wy, ws = map(float, re.search(r'id="nsf-wordmark" transform="translate\(([-\d.]+) ([-\d.]+)\) scale\(([\d.]+)\)"',
                                      text).groups())
    x0, y0, x1, y1 = wm.bounds(wm.DISPLAY)
    xs += [wx + x0 * ws + dx, wx + x1 * ws + dx]
    ys += [wy + y0 * ws + dy, wy + y1 * ws + dy]
    assert abs((min(xs) + max(xs)) / 2 - 640) <= 0.01 * 1280
    assert abs((min(ys) + max(ys)) / 2 - 200) <= 0.01 * 400


def test_neurosf_uses_the_wordmark_glyphs_without_the_nested_letters():
    caps, _, _ = wm.layout(nested=False)
    assert caps == wm.layout()[0]          # the very capitals of NeuroSciFi, nothing redrawn
    for theme in ("light", "dark"):
        for name in (f"neurosf-wordmark-{theme}.svg", f"neurosf-logo-{theme}.svg"):
            root = ET.fromstring((BRAND / name).read_text())
            assert [t.text for t in root.iter(SVG + "title")] == ["NeuroSF"], name
            defs = {p.get("id").rsplit("-", 1)[1]: p.get("d") for p in root.iter(SVG + "path")
                    if (p.get("id") or "").endswith(("-caps", "-nest", "-dots"))}
            assert defs == {"caps": caps}, name
            stops = {s.get("stop-color") for s in root.iter(SVG + "stop")}
            assert {*wm.PALETTES[theme]["rim"], *wm.PALETTES[theme]["body"]} <= stops, name


def test_the_neurosf_lockup_keeps_the_name_subordinate_to_the_icon():
    for theme in ("light", "dark"):
        root = ET.fromstring((BRAND / f"neurosf-logo-{theme}.svg").read_text())
        groups = {g.get("id"): g for g in root.iter(SVG + "g") if g.get("id")}
        icon = groups[f"nsfsflogo-{theme}-icon"].get("transform")
        name = groups[f"nsfsflogo-{theme}-name"].get("transform")
        k_icon = float(re.match(r"scale\(([\d.]+)\)", icon).group(1))
        k_name = float(re.search(r"scale\(([\d.]+)\)", name).group(1))
        x0, y0, x1, y1 = bb.bounds(bb.optical(bb.reference())[0])    # the lockup draws the header emblem, A2
        icon_h = (y1 - y0) * k_icon
        wx0, wy0, wx1, wy1 = wm.bounds(wm.DISPLAY, nested=False)
        name_h = (wy1 - wy0) * k_name
        assert abs(name_h / icon_h - bb.NEUROSF_HEIGHT) < 0.01
        assert name_h < icon_h and wm.CAP * k_name < icon_h / 2.9    # capitals about a third of the icon


def test_the_readme_holds_the_generated_tables_and_the_hierarchy():
    text = (BRAND / "README.md").read_text()
    block = re.search(r"<!-- nsf-brand:begin.*?<!-- nsf-brand:end -->", text, re.S).group(0)
    for key in "ABC":
        assert f"| {key} | stop 0 |" in block and f"| {key} | nodes |" in block
    for level in ("brain icon", "NeuroSF", "NeuroSciFi"):
        assert level in text
    assert "PREDICT · CALIBRATE" not in text.upper()
