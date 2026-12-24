"""The brand identity standard (docs/ui/BRAND_IDENTITY.md; the owner's identity directive of 2026-12-02 and his answers
O1, O22-O25), enforced on the product's source: "recognized by its brain icon first, named NeuroSF only when
necessary, and formally identified as NeuroSciFi when appropriate".

(a) the full name "NeuroSciFi" in a visible position (a text node, an attribute a person sees or hears, a string a
script or a web-writing module writes) only where docs/ui/brand-audit.json keeps it (treatment `neuroscifi-full` or
`unchanged-technical`), matched by file and words, never by line number; (b) "NeuroSF", spelled so, only where the
audit puts it, and never in a header; (c) one emblem link per application page, in its header, named exactly
"NeuroSciFi", nothing beside it, no wordmark anywhere in the apps; (d) the emblem's drawing is the icon's (A2), with no
style, no animation and its own ids; (e) its colour tokens live only in their marked block of theme.css and reach the
contrast the responsive specification asks for; (f) tab titles and the installed app's names; (g) the terminal keeps
"NeuroSciFi" (O22); (h) the voice says "Neuro S F", hears both names as an address, and keeps both out of web
searches (O23). Lowercase forms (`neuroscifi-ca.crt`, `neuroscifi-webcortex`, a phoneme key) are technical identifiers,
which the standard never renames. Pure Python: no browser and no server."""
import argparse
import ast
import html
import importlib.util
import json
import re
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "neuroscifi"
BRAND = ROOT / "docs" / "assets" / "brand"
STANDARD = "docs/ui/BRAND_IDENTITY.md"
AUDIT = json.loads((ROOT / "docs" / "ui" / "brand-audit.json").read_text())
ENTRIES = AUDIT["entries"]
INLINE = {"b", "i", "em", "strong", "code", "a", "span", "kbd", "small"}

_spec = importlib.util.spec_from_file_location("build_brand", ROOT / "scripts" / "brand" / "build_brand.py")
bb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bb)

WEB_FOLDERS = ("console", "pocket", "presence", "voice", "artifacts")
WEB_SUFFIXES = (".html", ".js", ".mjs", ".css", ".json", ".webmanifest", ".svg")
WEB_FILES = sorted(p for f in WEB_FOLDERS for p in (SRC / f / "web").rglob("*") if p.suffix in WEB_SUFFIXES)
# the Python modules that write HTML, files or strings a person meets in the web apps (BRAND_IDENTITY.md §14)
WEB_PYTHON = tuple(SRC / m for m in (
    "console/server.py", "console/artifacts.py", "pocket/server.py", "pocket/setup_page.py", "pocket/push.py",
    "pocket/tls.py", "presence/__init__.py", "start_cli.py", "voice/bridge.py", "voice/hub.py", "voice/transcripts.py",
    "voice/selftest.py", "voice/engines.py", "voice/commands.py", "webcortex/reasoning.py", "webcortex/sense.py",
    "webcortex/intent.py", "artifacts/make/documents.py", "artifacts/make/explorable.py",
    "artifacts/make/datafiles.py", "artifacts/make/raster.py", "artifacts/make/solids.py", "artifacts/make/sound.py",
    "artifacts/store.py", "self_description.py", "provenance.py"))
# Strings of those modules that never reach a page: terminal text (O22: the terminal keeps "NeuroSciFi" as the
# product's name) and the answer model's instructions (BRAND_IDENTITY.md §14, classes "terminal" and "model prompt").
# The voice check's terminal sentences name the agent, not the product, since the owner's answer D10 of 2026-12-07.
NOT_WEB = {
    "src/neuroscifi/start_cli.py": ("NeuroSciFi is not set up yet", "NeuroSciFi is running.", "Stopping NeuroSciFi",
                                    "Pocket is not running. Start NeuroSciFi with `nsf start`",
                                    "run NeuroSciFi as `nsf setup` configured it"),
    "src/neuroscifi/webcortex/reasoning.py": ("You are the answer writer of NeuroSciFi",
                                              "NeuroSciFi adds the attribution each claim's state",
                                              "NeuroSciFi adds its own note on that"),
}
PAGES = {"console": SRC / "console/web/index.html", "pocket": SRC / "pocket/web/index.html",
         "setup": SRC / "pocket/web/setup.html", "gallery": SRC / "presence/web/gallery.html"}
APP_PAGES = {"console": ("#presence", "Back to Presence"), "pocket": ("#presence", "Back to Presence")}   # Pocket: 3C
FULL = re.compile(r"\bneuro[ -]?sci[ -]?fi", re.I)
SHORT = re.compile(r"\bneuro ?sf\b", re.I)
VISIBLE_ATTRS = ("title", "alt", "aria-label", "aria-description", "placeholder", "content", "label", "value")
BLOCKS = {"p", "li", "h1", "h2", "h3", "h4", "h5", "h6", "title", "td", "th", "button", "label", "option", "summary",
          "figcaption", "dt", "dd", "legend", "caption", "a", "footer", "div", "section", "header", "main", "body"}
VOID = {"meta", "link", "br", "img", "input", "hr", "source", "wbr", "col", "area", "base", "embed", "track", "path",
        "circle", "stop", "use"}
EMBLEM_BLOCK = re.compile(r"<!-- nsf-emblem:begin \(generated by scripts/brand/build_brand.py; do not edit by hand\) -->"
                          r"(.*?)<!-- nsf-emblem:end -->", re.S)
CSS_BLOCK = re.compile(r"/\* nsf-emblem:begin.*?/\* nsf-emblem:end \*/", re.S)


def names(pattern, text):
    """Brand forms in text; all-lowercase forms are technical identifiers and do not count."""
    return [m.group(0) for m in pattern.finditer(text) if m.group(0) != m.group(0).lower()]


# ---- visible units: what a person reads or hears, one piece of text each ------------------------------------------
class _Units(HTMLParser):
    """Text of each element (a block's with its inline children's text) and every visible attribute; script
    and style content and comments are not visible. Each unit is (kind, text, inside_header, is_emblem_name)."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.units, self.stack = [], []

    def _header(self):
        return any(tag == "header" for tag, _, _ in self.stack)

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        emblem = tag == "a" and a.get("id") == "emblem"
        for name in VISIBLE_ATTRS:
            if a.get(name):
                self.units.append(("attr", a[name], self._header() or tag == "header",
                                   emblem and name == "aria-label"))
        if tag not in VOID:
            self.stack.append((tag, [], tag in ("script", "style")))

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.stack and self.stack[-1][0] == tag:
            self.stack.pop()

    def handle_endtag(self, tag):
        while self.stack:
            name, buf, hidden = self.stack.pop()
            text = " ".join("".join(buf).split())
            if text and not hidden:
                # a block's text is a unit, its inline children's text included, so a sentence is read whole and a
                # name in a <b> or <span> is judged in its sentence (not on its own, where any bare name would match)
                if name not in BLOCKS and self.stack:
                    self.stack[-1][1].append("".join(buf))
                else:
                    self.units.append(("text", text, self._header() or name == "header", False))
            if name == tag:
                break

    def handle_data(self, data):
        if self.stack and not self.stack[-1][2]:
            self.stack[-1][1].append(data)


def html_units(text):
    p = _Units()
    p.feed(text)
    p.close()
    return p.units


_REGEX_BEFORE = set("(,=:[!&|?{};+-*%<>~^") | {""}


_CONST_SLOT = re.compile(r"""\$\{\s*(['"])((?:(?!\1).)*)\1\s*\}""")


def js_strings(text):
    """Every string literal of a script (quotes, apostrophes and template literals; comments and regular expression
    literals left out), as written; literals joined by `+` are one string, and a template literal's constant slot
    (`${'x'}`) is its text, so a name assembled from literal pieces is read whole."""
    out, i, n, prev, word, join = [], 0, len(text), "", "", False
    while i < n:
        c = text[i]
        if text.startswith("//", i):
            i = text.find("\n", i)
            i = n if i < 0 else i
            continue
        if text.startswith("/*", i):
            i = text.index("*/", i + 2) + 2
            continue
        if c in "'\"`":
            j = i + 1
            while text[j] != c:
                j += 2 if text[j] == "\\" else 1
            literal = _CONST_SLOT.sub(r"\2", text[i + 1:j]) if c == "`" else text[i + 1:j]
            if join:
                out[-1] += literal
            else:
                out.append(literal)
            i, prev, word, join = j + 1, c, "", False
            continue
        if not c.isspace():
            join = c == "+" and prev in "'\"`" and prev != ""
        if c == "/" and (prev in _REGEX_BEFORE or word in ("return", "typeof", "case")):
            j, cls = i + 1, False
            while cls or text[j] != "/":
                cls = (cls or text[j] == "[") and text[j] != "]"
                j += 2 if text[j] == "\\" else 1
            i, prev, word = j + 1, "/", ""
            continue
        if not c.isspace():
            word = word + c if (c.isalnum() or c in "_$") else ""
            prev = c
        i += 1
    return out


def _py_text(node):
    """A string expression as one string: an f-string whole (a constant slot as its text, any other slot as
    `{expression}`), literals joined by `+` joined; None for anything else."""
    if isinstance(node, ast.Constant):
        return node.value if isinstance(node.value, str) else None
    if isinstance(node, ast.JoinedStr):
        return "".join(_py_text(v) or "" for v in node.values)
    if isinstance(node, ast.FormattedValue):
        plain_slot = node.conversion == -1 and node.format_spec is None
        inner = _py_text(node.value) if plain_slot else None
        return inner if inner is not None else "{" + ast.unparse(node.value) + "}"
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left, right = _py_text(node.left), _py_text(node.right)
        return None if left is None or right is None else left + right
    return None


def py_strings(text):
    """Every string of a module that is not a docstring: each constant, each f-string whole, and each chain of string
    literals joined by `+` whole as well."""
    tree = ast.parse(text)
    docs = {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body
            and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    inside_f = {id(n) for f in ast.walk(tree) if isinstance(f, ast.JoinedStr) for n in ast.walk(f) if n is not f}
    inside_add = {id(n) for b in ast.walk(tree) if isinstance(b, ast.BinOp) and isinstance(b.op, ast.Add)
                  for n in (b.left, b.right) if isinstance(n, ast.BinOp)}
    out = []
    for n in ast.walk(tree):
        if id(n) in docs or id(n) in inside_f:
            continue
        if isinstance(n, ast.Constant) and isinstance(n.value, str) or isinstance(n, ast.JoinedStr):
            out.append(_py_text(n))
        elif isinstance(n, ast.BinOp) and id(n) not in inside_add and (joined := _py_text(n)) is not None:
            out.append(joined)
    return out


def json_strings(value):
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from json_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from json_strings(v)


def expanded(strings):
    """A script's or module's strings; one that holds markup is read as markup (its text and visible attributes),
    and kept whole as well when the markup reading misses a name it holds (a tag cut across strings)."""
    for s in strings:
        if not re.search(r"<[a-zA-Z!/]", s):
            yield s, False, False
            continue
        got = [(t, header, emblem) for _, t, header, emblem in html_units(s)]
        yield from got
        if any(len(names(p, s)) > sum(len(names(p, t)) for t, _, _ in got) for p in (FULL, SHORT)):
            yield s, False, False


AGENT_SPAN = re.compile(r'<span data-agent="(\{[^"{}]+\})">[^<]*</span>')


def units_of(text, suffix):
    """(text, inside_header, is_emblem_name) of each visible piece of a web file's or web-writing module's text. A
    page's agent words (`<span data-agent="{agent}">your Neuro agent</span>`) are read as their token, as the feature
    inventory's said() reads them (package W)."""
    if suffix == ".html":
        text = AGENT_SPAN.sub(r"\1", text)
    if suffix in (".html", ".svg"):
        return [(t, header, emblem) for _, t, header, emblem in html_units(text)]
    if suffix in (".js", ".mjs"):
        return list(expanded(js_strings(text)))
    if suffix == ".css":
        return [(line, False, False) for line in re.sub(r"/\*.*?\*/", " ", text, flags=re.S).splitlines()]
    if suffix in (".json", ".webmanifest"):
        return [(s, False, False) for s in json_strings(json.loads(text))]
    return list(expanded(py_strings(text)))


def units(path):
    return units_of(path.read_text(encoding="utf-8"), path.suffix)


# ---- the allow-list: the audit, by file and words ------------------------------------------------------------------
def plain(text):
    """Words without markup: inline tags vanish, other tags part words; entities decoded; regex escapes dropped."""
    text = re.sub(r"</?(?:%s)\b[^>]*>" % "|".join(INLINE), "", text)
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", text)).replace("\\", "").split())


def text_now(entry):
    """The entry's words as the product has them now: its `change` where it changed, else what it recorded."""
    return entry["what"] if entry["change"].startswith("no change") else entry["change"]


def allows(entry, unit, pattern):
    """The unit equals the entry's words (without a closing note in brackets, such as "(OBJ comment)"), one of its
    quoted strings or the text of a block element it quotes; or it holds, whole, the entry's words, a quoted string
    or a piece of the words between "..." elisions, each with words besides the name, and every name in the unit is
    inside such a piece. A part of the entry's text is not enough: a bare name in another sentence or element is not
    allowed by a sentence of the same file that has it."""
    now = text_now(entry)
    words, piece = plain(now), plain(unit)
    whole = [words, re.sub(r"\s*\([^()]*\)$", "", words),
             *(plain(q) for q in re.findall(r'"([^"]+)"', now)),                  # attribute values, quoted strings
             *(plain(t) for _, t in re.findall(r"<(%s)\b[^>]*>([^<]+)</\1>" % "|".join(BLOCKS), now))]
    if piece in whole:
        return True
    held = [c for c in whole + [f.strip(" (") for f in re.split(r"\.\.\.|…", words)]
            if len(c) > 12 and names(pattern, c) and pattern.sub("", c).strip(" .,;:·()'\"")]
    rest = piece
    for c in sorted(held, key=len, reverse=True):
        rest = rest.replace(c, " ")
    return rest != piece and not names(pattern, rest)


def rel(path):
    return str(path.relative_to(ROOT))


def test_the_scan_reads_every_piece_of_text():
    """The scan sees the text a person reads: known sentences of the pages, scripts and modules are units."""
    got = {rel(p): {plain(t) for t, _, _ in units(p)} for p in (
        SRC / "console/web/index.html", SRC / "pocket/web/setup.html", SRC / "voice/web/voice-ui.mjs",
        SRC / "console/web/artifacts.mjs", SRC / "pocket/web/manifest.webmanifest", SRC / "artifacts/make/sound.py")}
    assert "NeuroSF · Owner console" in got["src/neuroscifi/console/web/index.html"]
    assert "Owner console · loopback only" in got["src/neuroscifi/console/web/index.html"]
    assert any("switch on NeuroSciFi" in u for u in got["src/neuroscifi/pocket/web/setup.html"])
    assert '· {Agent} speaking' in got["src/neuroscifi/voice/web/voice-ui.mjs"]
    assert any(u.startswith("Talk to {agent}. Questions go through") for u in got["src/neuroscifi/console/web/index.html"])
    assert "Made by NeuroSciFi, not evidence" in got["src/neuroscifi/console/web/artifacts.mjs"]
    assert "NeuroSciFi Pocket" in got["src/neuroscifi/pocket/web/manifest.webmanifest"]
    assert "NeuroSciFi" in got["src/neuroscifi/artifacts/make/sound.py"]
    # a script's brand forms outside its comments are all inside its strings (none is code the scan would miss)
    for path in WEB_FILES:
        if path.suffix in (".js", ".mjs"):
            code = re.sub(r"/\*.*?\*/|(?<![:\"'\\w])//[^\n]*", " ", path.read_text(), flags=re.S)
            for pattern in (FULL, SHORT):
                assert len(names(pattern, code)) == sum(len(names(pattern, s)) for s in js_strings(path.read_text())), \
                    rel(path)


KEEP = [e for e in ENTRIES if e["treatment"] in ("neuroscifi-full", "unchanged-technical")]
# the spoken address (voice-address) is recognised, never shown: its entry names NeuroSF as what is heard
PUT = [e for e in ENTRIES if "NeuroSF" in text_now(e) and e["id"] != "voice-address"]


def full_name_problems(file, pieces):
    wrong = []
    for text, _, emblem in pieces:
        if not names(FULL, text) or emblem:      # the emblem's accessible name: test_each_application_page_...
            continue
        if any(f in text for f in NOT_WEB.get(file, ())):
            continue
        if not any(e["file"] == file and allows(e, text, FULL) for e in KEEP):
            wrong.append(f"{file}: {plain(text)[:140]}")
    return wrong


def short_name_problems(file, pieces):
    wrong = []
    for text, header, _ in pieces:
        found = names(SHORT, text)
        if not found:
            continue
        by = [e for e in PUT if e["file"] == file and allows(e, text, SHORT)]
        # the forms a person may type or dictate ("Neuro SF", self-names) are recognised, never shown: not a spelling
        if not by or any(e["treatment"] != "unchanged-technical" for e in by):
            wrong += [f"{file}: spelled {f!r}, not 'NeuroSF'" for f in found if f != "NeuroSF"]
        if header:
            wrong.append(f"{file}: NeuroSF in a header: {plain(text)[:100]}")
        if not by:
            wrong.append(f"{file}: {plain(text)[:140]}")
    return wrong


def test_the_full_name_is_visible_only_where_the_standard_keeps_it():
    wrong = [w for path in WEB_FILES + list(WEB_PYTHON) for w in full_name_problems(rel(path), units(path))]
    assert not wrong, (f"a visible full name that {STANDARD} does not keep (the official name is kept for attribution, "
                       "made files, certificates and technical names; app text says NeuroSF only where a sentence "
                       "needs a name, else nothing; add an entry to docs/ui/brand-audit.json only with a reason "
                       "under §2):\n" + "\n".join(wrong))


def test_neurosf_is_spelled_so_only_where_the_audit_puts_it_and_never_in_a_header():
    assert {e["treatment"] for e in PUT} <= {"neurosf-text", "unchanged-technical"}, \
        sorted({(e["id"], e["treatment"]) for e in PUT})
    wrong = [w for path in WEB_FILES + list(WEB_PYTHON) for w in short_name_problems(rel(path), units(path))]
    assert not wrong, (f"NeuroSF where {STANDARD} §4 does not put it (only a sentence that must name the product; never "
                       "decoration, never beside the icon):\n" + "\n".join(wrong))


def test_the_rule_catches_a_new_visible_name():
    """The scan itself fails on what it exists to catch, each case added to the file it names: a bare name in another
    sentence or element of a file whose allowed sentence holds it, and a name assembled from literal pieces
    (`"Neuro" + "SciFi"`, `Neuro${'SciFi'}`, `f"Neuro{'SciFi'}"`).

    What a text scan cannot catch: a name assembled at run time from variables, arrays or functions (`a + b`,
    `["Neuro", "SciFi"].join("")`, `String.fromCharCode(...)`), written with escapes (`"\\u004Eeuro..."`), drawn as a
    picture or as SVG paths, set by CSS (`content:`), or sent by a server or file the scan does not read (a module
    is scanned only when it is in WEB_PYTHON; see test_every_python_module_that_builds_html_for_the_apps_is_scanned)."""
    console, pocket, made = ("src/neuroscifi/console/web/index.html", "src/neuroscifi/pocket/web/index.html",
                             "src/neuroscifi/console/web/artifacts.mjs")
    voice, bridge = "src/neuroscifi/voice/web/voice-ui.mjs", "src/neuroscifi/voice/bridge.py"
    full = [(console, "<p>Welcome to NeuroSciFi.</p>"), (console, '<button title="Ask NeuroSciFi">Ask</button>'),
            (console, "<p>Made by NeuroSciFi, the best.</p>"), (console, "<h2>NeuroSciFi</h2>"),
            (console, "<p>Files you handed over. <b>NeuroSciFi</b></p>"),
            (made, "el.setAttribute('aria-label','NeuroSciFi');"),
            (voice, 'const x = "NeuroSciFi says hi"; // NeuroSciFi in a comment'),
            (voice, 'label.textContent = "Neuro" + "SciFi";'), (voice, "label.textContent = `Neuro${'SciFi'}`;"),
            (bridge, 'LABEL = "Neuro" + "SciFi"'), (bridge, "LABEL = f\"Neuro{'SciFi'}\""),
            (bridge, 'LABEL = "Hello from " + "Neuro" + "SciFi"')]
    short = [(pocket, "<body><main><p>NeuroSF</p></main></body>"), (console, "<h1>Talk to NeuroSF</h1>"),
             (voice, "who.textContent = 'Neuro' +\n  'SF speaking';"), (console, "<header><span>NeuroSF</span></header>"),
             (console, "<title>Neuro SF · Owner console</title>"), (console, "<p>Talk to Neurosf.</p>")]
    for file, snippet in full:
        assert full_name_problems(file, units_of(snippet, Path(file).suffix)), (file, snippet)
    for file, snippet in short:
        assert short_name_problems(file, units_of(snippet, Path(file).suffix)), (file, snippet)
    # the allowed sentences themselves still pass where they are allowed, and nowhere else
    assert not full_name_problems(made, units_of('b.textContent = "Made by NeuroSciFi, not evidence";', ".mjs"))
    assert full_name_problems(voice, units_of('b.textContent = "Made by NeuroSciFi, not evidence";', ".mjs"))
    assert not short_name_problems(console, units_of("<title>NeuroSF · Owner console</title>", ".html"))
    assert [t for _, t, header, _ in html_units("<header><b>x</b><span>NeuroSF</span></header>") if header] == [
        "xNeuroSF"]
    assert names(SHORT, "neurosf NeuroSf Neuro SF") == ["NeuroSf", "Neuro SF"]
    # a second, unmarked emblem drawing outside the header
    page = PAGES["console"].read_text()
    assert not stray_emblems(page, "console")
    assert stray_emblems(page.replace("</main>", '<svg class="nsf-em" viewBox="0 0 1 1"></svg></main>'), "console")
    assert stray_emblems('el.innerHTML = \'<svg class="nsf-em"></svg>\';', "a script")


# Modules that name the HTML media type or write a document head but build nothing a person meets in the web apps
# (each one is found by the search in the test below; the acceptance harness is not searched: its files are test
# material, some sealed, and nothing in it is served)
NOT_WEB_PYTHON = {
    "artifacts/check/explorable.py": "checks a made explorable document; writes no page",
    "artifacts/check/_g1.py": "checks made files by media type; writes no page",
    "artifacts/check/_g2.py": "checks made files by media type; writes no page",
    "artifacts/detect.py": "identifies a handed-over file's type; writes no page",
    "artifacts/make/_g1.py": "the table of made forms and their media types; the HTML is written by documents.py",
    "artifacts/safe.py": "bounds for decoding handed-over files; writes no page",
    "webcortex/bench/corpus.py": "the offline benchmark's invented web pages, served to the crawler, never to a person",
    "webcortex/bench/offline.py": "the offline benchmark's runner; writes no page",
    "webcortex/browser.py": "renders public pages for research; writes no page of the apps",
    "webcortex/crawl.py": "reads public pages; writes no page",
    "webcortex/extract.py": "reads public pages; writes no page",
    "webcortex/fixtureweb.py": "a local server impersonating public hosts, for tests and the benchmark",
    "webcortex/interactive.py": "wraps escaped selection results for the research extractor, never served to the apps",
    "webcortex/net.py": "fetches public pages; writes no page",
    "webcortex/orchestrator.py": "checks fetched pages' media types; the report's words come from reasoning.py and "
                                 "sense.py",
    "webcortex/types.py": "the research stages' data types; writes no page",
}


def test_every_python_module_that_builds_html_for_the_apps_is_scanned():
    """The scanned modules are not a hand-kept list only: every module of src/neuroscifi that names the HTML media type
    or writes a document head is in WEB_PYTHON or in NOT_WEB_PYTHON with its reason, and every exclusion is still
    found by the search (so the list cannot go stale)."""
    found = set()
    for path in SRC.rglob("*.py"):
        name = path.relative_to(SRC).as_posix()
        if name.startswith("acceptance/"):
            continue
        if re.search(r"text/html|<html|<!doctype html", path.read_text(encoding="utf-8"), re.I):
            found.add(name)
    scanned_now = {p.relative_to(SRC).as_posix() for p in WEB_PYTHON}
    assert found - scanned_now - set(NOT_WEB_PYTHON) == set(), "a module builds HTML and is not scanned"
    assert set(NOT_WEB_PYTHON) <= found and not set(NOT_WEB_PYTHON) & scanned_now
    assert all(p.exists() for p in WEB_PYTHON)


# ---- (c) the header emblem ------------------------------------------------------------------------------------------
def local(el):
    return el.tag.rsplit("}", 1)[-1]


def header_of(text):
    return re.search(r"<header\b[^>]*>(.*?)</header>", text, re.S)


@pytest.mark.parametrize("app", APP_PAGES)
def test_each_application_page_has_one_emblem_link_in_its_header_named_neuroscifi(app):
    text = PAGES[app].read_text()
    href, hint = APP_PAGES[app]
    assert len(EMBLEM_BLOCK.findall(text)) == 1 and text.count("nsf-emblem:begin") == 1
    header = header_of(text)
    assert header and EMBLEM_BLOCK.search(header.group(1)), "the emblem is not inside the header"
    link = re.search(r'<a id="emblem"([^>]*)>(.*?)</a>', header.group(1), re.S)
    assert link and header.group(1).lstrip().startswith("<a id=\"emblem\""), "the emblem is not the header's first item"
    attrs = dict(re.findall(r'([\w-]+)="([^"]*)"', link.group(1)))
    assert attrs == {"class": "nsf-emblem", "href": href, "aria-label": "NeuroSciFi", "aria-describedby": "emblemHint",
                     "title": hint}
    # the link holds the generated drawing and nothing else: no text node, no other element
    assert EMBLEM_BLOCK.fullmatch(link.group(2)), "the emblem link holds more than its drawing"
    svg = ET.fromstring(EMBLEM_BLOCK.fullmatch(link.group(2)).group(1))
    assert svg.get("aria-hidden") == "true" and svg.get("focusable") == "false"
    assert not [el for el in svg.iter() if local(el) in ("title", "desc", "text", "image", "use")]
    assert not "".join(svg.itertext()).strip()
    # beside it only its description, the same words as its title, `hidden` so it is read once (as the link's
    # description; aria-describedby still resolves a hidden element); no other brand in the header
    after = header.group(1)[link.end():]
    assert re.match(rf'<span id="emblemHint" hidden>{re.escape(hint)}</span>', after)
    rest = after[after.index("</span>") + 7:]
    assert "<svg" not in rest and "<img" not in rest and not names(FULL, rest) and not names(SHORT, rest)
    assert text.count('id="emblem"') == 1 and text.count('id="emblemHint"') == 1


def stray_emblems(text, where):
    """The emblem's drawing (class nsf-em) anywhere but inside the generated blocks: a copy, marked or not."""
    outside = CSS_BLOCK.sub(" ", EMBLEM_BLOCK.sub(" ", text))
    return [f"{where}: {m.group(0)}" for m in re.finditer(r"\bnsf-em\b(?!-)", outside)]


def test_no_wordmark_and_no_other_emblem_in_any_page_of_the_apps():
    for path in WEB_FILES:
        text = path.read_text(encoding="utf-8")
        assert "nsf-wm" not in text and "nsf-wordmark" not in text, rel(path)
        blocks = text.count("nsf-emblem:begin")
        assert blocks == (1 if path in (PAGES["console"], PAGES["pocket"], SRC / "presence/web/theme.css") else 0), \
            rel(path)
    stray = [s for path in WEB_FILES + list(WEB_PYTHON) for s in stray_emblems(path.read_text(encoding="utf-8"),
                                                                                  rel(path))]
    assert not stray, stray


# ---- (d) the drawing -----------------------------------------------------------------------------------------------
def icon_drawing():
    """The icon's own still drawing, read from neuroscifi-icon.svg."""
    icon = (BRAND / "neuroscifi-icon.svg").read_text()
    brain = ET.fromstring(bb.group_at(icon, bb.ICON_OPEN)).find("g[@class='brain']")

    def paths(els):
        return sorted((p.get("d"), p.get("transform") or "") for p in els)
    return {"hemispheres": paths(brain.findall("path[@class='hemi']")), "folds": paths(brain.find("g[@class='gyri']")),
            "links": paths(brain.find("g[@class='links']")),
            "nodes": sorted((c.get("cx"), c.get("cy")) for c in brain.iter("circle") if c.get("class") == "node")}


@pytest.mark.parametrize("app", APP_PAGES)
def test_the_emblem_is_the_icons_drawing_static_with_its_own_ids(app):
    text = PAGES[app].read_text()
    block = EMBLEM_BLOCK.search(text).group(1)
    svg = ET.fromstring(block)
    groups = {g.get("class").removeprefix("em-"): g for g in svg.iter() if local(g) == "g"}
    got = {k: sorted((p.get("d"), p.get("transform") or "") for p in groups[k]) for k in ("hemispheres", "folds", "links")}
    got["nodes"] = sorted((c.get("cx"), c.get("cy")) for c in groups["nodes"])
    assert got == icon_drawing()
    assert [len(got[k]) for k in ("hemispheres", "folds", "links", "nodes")] == [2, 16, 7, 30]
    # A2's weights (the owner's answer O1): the same as the promoted brand file
    a2, changes = bb.optical(bb.reference())
    assert groups["hemispheres"].get("stroke-width") == bb.fmt(changes["outline"])
    assert (groups["folds"].get("stroke-width"), groups["folds"].get("opacity")) == (
        bb.fmt(changes["folds"]), bb.fmt(changes["fold-opacity"]))
    assert (groups["links"].get("stroke-width"), groups["links"].get("opacity")) == (
        bb.fmt(changes["links"]), bb.fmt(changes["link-opacity"]))
    assert {c.get("r") for c in groups["nodes"]} == {bb.fmt(changes["node-r"])}
    assert block == bb.page_emblem(a2).split("-->", 1)[1].rsplit("<!--", 1)[0]
    # CSP style-src 'self' and "never animated": no style element or attribute, no animation, no colour in the markup
    for bad in ("<style", "style=", "animation", "<animate", "<set", "#"):
        assert bad not in block.replace("url(#", "url("), bad
    # its ids are its own and unique in the page; every reference resolves inside the drawing
    ids = re.findall(r'(?<![\w:-])id="([^"]+)"', text)
    assert len(ids) == len(set(ids))
    own = {el.get("id") for el in svg.iter() if el.get("id")}
    assert own == {"nsf-em-stroke", "nsf-em-fill"} and not any(i.startswith("pc") for i in own)
    assert set(re.findall(r"url\(#([^)]+)\)", block)) == own


# ---- (e) the colours: one marked block, contrast as the specification states ---------------------------------------
def luminance(hex_colour):
    def channel(v):
        v /= 255
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_colour[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * channel(r) + 0.7152 * channel(g) + 0.0722 * channel(b)


def contrast(a, b):
    la, lb = sorted((luminance(a), luminance(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def tokens(css, selector):
    body = re.search(re.escape(selector) + r"\s*\{([^}]*)\}", css).group(1)
    return dict(re.findall(r"(--[\w-]+)\s*:\s*([^;]+?)\s*(?:;|$)", body))


def test_the_emblem_tokens_are_defined_only_in_their_block_of_theme_css():
    theme = SRC / "presence/web/theme.css"
    for path in WEB_FILES:
        text = path.read_text(encoding="utf-8")
        outside = CSS_BLOCK.sub(" ", text) if path == theme else text
        assert "--em-" not in outside, f"{rel(path)}: an --em-* token outside the nsf-emblem block of theme.css"
    assert len(CSS_BLOCK.findall(theme.read_text())) == 1


def test_the_emblem_colours_reach_the_contrast_the_specification_states():
    """RESPONSIVE_SPEC.md §6.5 and §7.1: the outline reaches at least 3:1 against --bg and --surface (the header's
    ground) in both themes; the light set is the owner's darker tones, about 4.5:1; nodes in the original emblem ink on light."""
    block = CSS_BLOCK.search((SRC / "presence/web/theme.css").read_text()).group(0)
    ui = (SRC / "presence/web/ui.css").read_text()
    grounds = {theme: tokens(ui, sel) for theme, sel in (("light", ':root, [data-theme="light"]'),
                                                          ("dark", '[data-theme="dark"]'))}
    sets = {"light": tokens(block, ':root,[data-theme="light"]'), "dark": tokens(block, '[data-theme="dark"]')}
    assert sets["light"]["--em-node"] == "#1D191B" and sets["light"]["--em-fill"] == "0"
    assert [sets["dark"][f"--em-stop-{i}"] for i in range(3)] == ["#22D3EE", "#818CF8", "#E879F9"]  # the icon's own
    assert [sets["light"][f"--em-stop-{i}"] for i in range(3)] == ["#0B7A8B", "#4E5EF5", "#BE0AD9"]  # the owner's A2
    for theme, need in (("light", 4.5), ("dark", 3.0)):
        for ground in ("--bg", "--surface"):
            for name in ("--em-stop-0", "--em-stop-1", "--em-stop-2", "--em-node"):
                ratio = contrast(sets[theme][name], grounds[theme][ground])
                assert ratio >= need, (theme, name, ground, round(ratio, 2))
    # forced colours: the emblem stays visible in the system's text colour
    assert "@media (forced-colors:active){.nsf-emblem{" in block and "--em-node:CanvasText" in block
    # sizes per device class (RESPONSIVE_SPEC.md §1.1, §4): 28 / 32 / 36, in the spec's cascade order
    sizes = re.findall(r"(?:@media ([^{]+)\{)?:root\{--emblem-size:(\d+)px", block)
    assert sizes == [("", "28"), ("(min-width:600px)", "32"), ("(min-width:1200px)", "36"),
                     ("(min-width:1200px) and (max-width:1366px) and (pointer:coarse) and (hover:none)", "32"),
                     ("(orientation:landscape) and (max-height:499.98px) and (max-width:999.98px)", "28")]
    assert "--emblem-target:44px" in block
    # one rule for both apps: the 44 x 44 box takes only the drawn size in its row (no header grows) and its drawing
    # starts at the content edge; the box reaches into the header's padding (logical properties: right-to-left safe)
    pull = "calc((var(--emblem-size) - var(--emblem-target)) / 2)"
    assert f"margin-block:{pull};margin-inline-start:{pull}" in block
    # no app stylesheet restyles the emblem's box: no margin (shorthand, sides or logical), padding, or size on any rule
    # whose selector names .nsf-emblem, and no --emblem-target; theme.css only inside the generated block
    theme = (SRC / "presence/web/theme.css").read_text()
    sheets = {"presence/web/theme.css (outside the generated block)": CSS_BLOCK.sub("", theme)}
    for app_css in ("pocket/web/style.css", "console/web/console.css", "presence/web/shell.css", "presence/web/ui.css"):
        sheets[app_css] = (SRC / app_css).read_text()
    box = re.compile(r"(?:^|[;{\s])(?:margin|padding|width|height|inline-size|block-size|min-width|min-height|max-width|"
                     r"max-height|min-inline-size|min-block-size|max-inline-size|max-block-size)(?:-[a-z-]+)?\s*:")
    for name, css in sheets.items():
        css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)        # comments name the emblem without styling it
        assert "--emblem-target" not in css, name
        for selector, body in re.findall(r"([^{}]*\.nsf-emblem[^{}]*)\{([^{}]*)\}", css):
            assert not box.search(body), (name, selector.strip(), body)


# ---- (f) titles and the installed app's names ----------------------------------------------------------------------
def test_tab_titles_and_the_installed_apps_names_are_the_decided_ones(tmp_path):
    """O25 (tab titles "NeuroSF · …") and O24 (the installed app keeps "NeuroSciFi Pocket" and "Pocket")."""
    want = {"console": "NeuroSF · Owner console", "pocket": "NeuroSF · Pocket", "setup": "NeuroSF · Set up Pocket",
            "gallery": "NeuroSF · Presence gallery"}
    for app, title in want.items():
        assert re.findall(r"<title>([^<]*)</title>", PAGES[app].read_text()) == [title], app
    from neuroscifi import start_cli
    opener = start_cli._opener("http://127.0.0.1:1/#token=x", tmp_path)
    assert re.findall(r"<title>([^<]*)</title>", html.unescape(opener.read_text())) == ["NeuroSF · Owner console"]
    manifest = json.loads((SRC / "pocket/web/manifest.webmanifest").read_text())
    assert (manifest["name"], manifest["short_name"]) == ("NeuroSciFi Pocket", "Pocket")
    page = PAGES["pocket"].read_text()
    assert set(re.findall(r'<meta name="apple-mobile-web-app-title" content="([^"]*)">', page)) == {"Pocket"}


# ---- (g) the terminal keeps the official name (O22) ----------------------------------------------------------------
def test_the_terminal_still_says_neuroscifi():
    from neuroscifi import cli
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    assert "NeuroSciFi command line." in parser.format_help()                                         # nsf
    assert "run NeuroSciFi as `nsf setup` configured it" in " ".join(parser.format_help().split())    # nsf start
    assert "set up NeuroSciFi without the search engine" in " ".join(sub.choices["setup"].format_help().split())
    # what the agent does is said with the agent's words (the owner's answer D10 of 2026-12-07), in --help too
    assert "let you hand files to your Neuro agent from the console" in " ".join(sub.choices["setup"].format_help().split())


# The owner's answers of 2026-12-07 (D3 = b, D5 = a, D10 = b): a sentence about what the agent does uses the agent's
# words in the terminal, in the voice check and in the figure's accessible name; "NeuroSciFi" stays the product's name.
# The sixteen sentences held until then: each old sentence is gone and the agent's words are in its file, as written.
# After the code review of package W, the setup_cli.py sentence about remembering the results you keep (line 1125
# at that review) was reworded in review L7 ("uses them when making new results"), and presence.mjs moved its
# value out of the helper's call (L2, the words unchanged): both are pinned as they are now.
OWNER_2026_12_07 = {
    "src/neuroscifi/presence/web/presence.mjs": (
        ["Presence: ${intent.short}. Show details"],
        ["agentText('{Agent}: ') + intent.short + '. Show details'"]),
    "src/neuroscifi/voice/selftest.py": (
        ["This is NeuroSF.", "NeuroSciFi will talk", "Stay silent until it finishes"],
        ['words("This is {agent}. If you can hear this sentence clearly, answer yes.")',
         'words("{Agent} will talk. After a few words, say \\"stop\\".")',
         'words("{Agent} will talk again. Stay silent until the end.")']),
    "src/neuroscifi/setup_cli.py": (
        ["hand files to NeuroSciFi", "handing files to NeuroSciFi", "NeuroSciFi remembers", "NeuroSciFi does not remember",
         "when NeuroSciFi is idle", "while NeuroSciFi is idle", "everything NeuroSciFi learns"],
        ["13 files       let you hand files to your Neuro agent from the console, and record which results you keep",
         'words("when idle, {agent} looks into open questions from your own records, ")',
         'FILES_UPLOAD = words("you can hand files to {agent} from the console")',
         'FILES_LEARNING_ON = words("{agent} remembers which results you keep (to stop this: nsf config --form-learning off)")',
         'words("handing files to {agent} from the console is kept off, as you chose (to turn this on: nsf "',
         'words("handing files to {agent} from the console is kept off: you left this out (to bring this back: "',
         'words("{agent} remembers which results you keep and uses them when making new results, as you "',
         'words("{agent} does not remember which results you keep, as you chose (to turn remembering on: nsf "',
         'words("handing files to {agent} from the console is left ")',
         'words("let you hand files to {agent} from "',
         'print(words("Everything {agent} learns and remembers is kept in one file, called your individual."))',
         'print(words("  The model servers stay loaded while {agent} is idle. To unload them when they are not used:"))']),
}


def test_the_sixteen_sentences_the_owner_answered_on_2026_12_07_use_the_agents_words():
    assert sum(len(new) for _, new in OWNER_2026_12_07.values()) == 16
    for file, (old, new) in OWNER_2026_12_07.items():
        text = (ROOT / file).read_text()
        assert [w for w in old if w in text] == [], file
        assert [w for w in new if w not in text] == [], file
    from neuroscifi import setup_cli
    assert "NeuroSciFi" in setup_cli.__doc__ and "your Neuro agent" in setup_cli.__doc__    # the product, the agent


# ---- (h) the spoken name, the spoken address and the search filter (O23) -------------------------------------------
def test_the_voice_says_neuro_s_f_and_still_says_neuroscifi():
    from neuroscifi.voice import engines
    assert engines.speakable("NeuroSF note: x") == f"[NeuroSF](/{engines.PHONEMES['neurosf']}/) note: x"
    assert engines.PHONEMES["neurosf"] == "nˈʊɹO ˌɛs ˈɛf"                # neuro, then the letters S and F
    assert engines.PHONEMES["neurosf"].startswith(engines.PHONEMES["neuroscifi"][:5])
    assert engines.speakable("This is NeuroSciFi.") == f"This is [NeuroSciFi](/{engines.PHONEMES['neuroscifi']}/)."
    # the product's spoken name in a sentence, as the voice check said it before D5: still "Neuro S F"
    assert engines.speakable("This is NeuroSF.") == f"This is [NeuroSF](/{engines.PHONEMES['neurosf']}/)."
    from neuroscifi.voice import selftest
    # the owner's answer D5 of 2026-12-07: the voice check's sentence names the agent, said as written (never "Neuro S F")
    assert selftest.PHRASES[0] == "This is your Neuro agent. If you can hear this sentence clearly, answer yes."
    assert engines.speakable(selftest.PHRASES[0]) == selftest.PHRASES[0]
    assert 'words("This is {agent}. If you can hear this sentence clearly, answer yes.")' in \
        (SRC / "voice/selftest.py").read_text()


def test_the_spoken_address_accepts_both_names():
    from neuroscifi.voice import commands
    for said in ("NeuroSF, what is dendritic gating?", "neuro s f what is dendritic gating", "Neuro SF: what is "
                 "dendritic gating", "Hey NeuroSciFi, what is dendritic gating?", "New Roe Sci-Fi, what is dendritic "
                 "gating", "neuro sci fi what is dendritic gating"):
        intent = commands.parse(said)
        assert intent.kind == "research" and "neuro" not in (intent.arg or "").lower(), (said, intent)
        assert "dendritic gating" in intent.arg, (said, intent)
    assert commands.parse("NeuroSF, be quiet.").kind == "stop_speaking"
    assert commands._WAKE.sub("", "neuroscience findings on sleep", count=1) == "neuroscience findings on sleep"


def test_neither_name_is_sent_to_search_providers():
    from neuroscifi.webcortex import intent
    assert "NeuroSF" in intent.SELF_NAMES and "NeuroSciFi" in intent.SELF_NAMES
    for name in ("NeuroSF", "NeuroSciFi"):
        q = intent.query_text(f"{name}'s learning rule uses dendritic gating")
        assert name.lower() not in q.lower() and "dendritic gating" in q, q
        assert "neurosf" not in intent.query_text(f"What does {name} know about synaptic pruning?").lower()
