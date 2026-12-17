"""The agent's words in the product's source (package W, owner's words of 2026-12-05, AGENT-NAME).

A sentence about the one a person talks to holds one of four tokens, `{agent}`, `{Agent}`, `{agent's}` and
`{Agent's}`, which the helpers (src/neuroscifi/agent_words.py, presence/web/agent.mjs) render as "your Neuro agent"
until a name is chosen, and as the name alone after. This file keeps the tokens honest over every Python, script and
page file of src/neuroscifi (the acceptance folder is not read):

- every brace that starts with "agent" (any case) and holds up to four more characters is one of the four tokens;
- no "the {agent" (the default already says "your", and a name takes no article);
- no "it", "its" or "itself" in the rest of a token's sentence or in the next one, unless an entry of ALLOWED names the
  sentence and what the pronoun points at (with a name the pronoun would read as the agent's); an entry that matches
  nothing fails, so the list holds no stale entry;
- Python renders a token only from a plain literal: never inside an f-string, a string whose `.format` is called, or a
  docstring (an f-string or `.format` would fill the braces first, and a docstring is never rendered);
- the service worker (a classic script that cannot import the helper) holds no token;
- a page's agent words are a `<span data-agent="{token}">` whose text is that token's default words, and the rules
  above read a page with each such span as its token (so "the <span data-agent=…>" is caught).

Each rule is proved to fire on fixture text (test_each_rule_catches_what_it_exists_to_catch)."""
import ast
import os
import re
from pathlib import Path

from neuroscifi.agent_words import FORMS
from test_brand_identity import AGENT_SPAN, html_units, js_strings, py_strings

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "neuroscifi"
TOKENS = ("{agent}", "{Agent}", "{agent's}", "{Agent's}")
TOKEN_LIKE = re.compile(r"\{agent[^{}]{0,4}\}", re.I)
TOKEN = re.compile("|".join(re.escape(t) for t in TOKENS))
ARTICLE = re.compile(r"\bthe \{agent", re.I)
PRONOUN = re.compile(r"\b(?:it|its|itself)\b", re.I)
SENTENCE_END = re.compile(r"(?<=[.!?])\s+")
SUFFIXES = (".py", ".mjs", ".js", ".html")
SPAN = re.compile(r'<span data-agent="([^"]*)">([^<]*)</span>')   # a page's agent words, with what they show
# (file, the template's start, the word, what the word points at): each pronoun after a token that is not the agent
ALLOWED = [
    ("src/neuroscifi/console/web/console.js", " Content {agent} produced, not taken from a source.", "It / it",
     "the content (the next sentence: 'It is never used as evidence or knowledge, and it expires.')"),
    ("src/neuroscifi/console/web/index.html", "{Agent} learns from how you use it, by itself and within fixed limits.",
     "it / itself / it",
     "the owner's sentence of 2026-12-17, word for word: 'use it' is the product in use, 'by itself' and 'what it has "
     "learned' (the page's name) the agent's own learning"),
]


def source_files():
    """Every Python, script and page file under src/neuroscifi, the acceptance folder left out (never listed)."""
    out = []
    for folder, dirs, files in os.walk(SRC):
        if Path(folder) == SRC:
            dirs[:] = [d for d in dirs if d != "acceptance"]
        dirs[:] = [d for d in dirs if d != "__pycache__"]
        out += [Path(folder) / f for f in files if f.endswith(SUFFIXES)]
    return sorted(out)


def rel(path):
    return str(path.relative_to(ROOT))


def pieces(text, suffix):
    """The text a person reads, one piece each: a page's blocks and visible attributes (its agent words read as their
    token), a script's string literals (pieces joined by `+` joined), a module's strings (adjacent literals and `+` of
    literals joined; f-strings whole)."""
    if suffix == ".html":
        return [t for _, t, _, _ in html_units(AGENT_SPAN.sub(r"\1", text))]
    if suffix in (".js", ".mjs"):
        return js_strings(text)
    return [s for s in py_strings(text) if s]


def span_problems(file, text):
    """A page's agent words: every `data-agent` is a whole span of one of the four tokens, showing its default."""
    wrong = [f"{file}: a data-agent that is not a plain span of its words" for _ in
             range(text.count("data-agent=") - len(SPAN.findall(text)))]
    for token, shown in SPAN.findall(text):
        if token not in TOKENS:
            continue        # reported by the token rule
        if shown != FORMS["en"][token]["default"]:
            wrong.append(f"{file}: the span of {token} shows {shown!r}, not {FORMS['en'][token]['default']!r}")
    return wrong


def token_problems(file, text):
    if file.endswith(".html"):     # a page: its spans read as their tokens, as a person reads the sentence
        text = AGENT_SPAN.sub(r"\1", text)
    wrong = [f"{file}: {m.group(0)!r} is not one of the four tokens" for m in TOKEN_LIKE.finditer(text)
             if m.group(0) not in TOKENS]
    wrong += [f"{file}: {m.group(0)!r}… (no article before the agent)" for m in ARTICLE.finditer(text)]
    return wrong


def pronoun_hits(file, text, suffix):
    """(file, piece, token start, the window) of each token whose sentence's rest or the next sentence holds a
    pronoun."""
    hits = []
    for piece in pieces(text, suffix):
        for m in TOKEN.finditer(piece):
            window = " ".join(SENTENCE_END.split(piece[m.end():])[:2])
            if PRONOUN.search(window):
                hits.append((file, piece, m.start(), window))
    return hits


def allowed_by(entry, hit):
    file, template = entry[0], entry[1]
    at = hit[1].find(template)
    return hit[0] == file and at >= 0 and at <= hit[2] < at + len(template)


def python_problems(file, text):
    """A token inside an f-string, a string whose .format is called, or a docstring."""
    tree = ast.parse(text)
    wrong = []
    docs = [node.body[0].value for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body
            and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)
            and isinstance(node.body[0].value.value, str)]
    wrong += [f"{file}:{d.lineno}: a token in a docstring" for d in docs if TOKEN_LIKE.search(d.value)]
    for node in ast.walk(tree):
        if isinstance(node, ast.JoinedStr) and any(
                isinstance(v, ast.Constant) and isinstance(v.value, str) and TOKEN_LIKE.search(v.value)
                for v in node.values):
            wrong.append(f"{file}:{node.lineno}: a token in an f-string")
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format"
                and any(isinstance(n, ast.Constant) and isinstance(n.value, str) and TOKEN_LIKE.search(n.value)
                        for n in ast.walk(node.func.value))):
            wrong.append(f"{file}:{node.lineno}: a token in a string whose .format is called")
    return wrong


def scan(files):
    """(problems, pronoun hits) over (relative path, text) pairs."""
    problems, hits = [], []
    for file, text in files:
        suffix = Path(file).suffix
        problems += token_problems(file, text)
        if suffix == ".html":
            problems += span_problems(file, text)
        if suffix == ".py":
            problems += python_problems(file, text)
        hits += pronoun_hits(file, text, suffix)
    return problems, hits


def judged(hits, allowed):
    """The pronoun problems no entry allows, and the entries that allow nothing (stale)."""
    wrong = [f"{h[0]}: a pronoun after the token in {h[1][max(0, h[2] - 30):h[2] + 90]!r}" for h in hits
             if not any(allowed_by(e, h) for e in allowed)]
    stale = [f"{e[0]}: the allow-list entry {e[1]!r} ({e[3]}) matches nothing" for e in allowed
             if not any(allowed_by(e, h) for h in hits)]
    return wrong, stale


SOURCES = [(rel(p), p.read_text(encoding="utf-8")) for p in source_files()]


def test_the_scan_reads_the_files_that_hold_the_agents_words():
    names = {f for f, _ in SOURCES}
    assert not [f for f in names if "/acceptance/" in f]
    for f in ("src/neuroscifi/console/web/console.js", "src/neuroscifi/console/web/index.html",
              "src/neuroscifi/pocket/web/index.html", "src/neuroscifi/voice/web/voice-ui.mjs",
              "src/neuroscifi/setup_cli.py", "src/neuroscifi/voice/selftest.py", "src/neuroscifi/agent_words.py"):
        assert f in names, f
    with_tokens = {f for f, text in SOURCES if TOKEN.search(text)}
    assert len(with_tokens) >= 15, sorted(with_tokens)


def test_every_token_is_one_of_the_four_and_takes_no_article():
    problems = [p for f, text in SOURCES for p in token_problems(f, text)]
    assert not problems, "\n".join(problems)


def test_each_agent_span_of_a_page_shows_its_tokens_default_words():
    pages = [(f, text) for f, text in SOURCES if f.endswith(".html") and "data-agent=" in text]
    assert len(pages) >= 2, [f for f, _ in pages]          # the console's and Pocket's pages hold agent words
    problems = [p for f, text in pages for p in span_problems(f, text)]
    assert not problems, "\n".join(problems)


def test_no_pronoun_after_a_token_points_back_at_the_agent():
    _, hits = scan(SOURCES)
    wrong, stale = judged(hits, ALLOWED)
    assert not wrong, ("reword so the sentence reads right with a name (\"Ada\"), or add an entry to ALLOWED that says "
                       "what the pronoun points at:\n" + "\n".join(wrong))
    assert not stale, "\n".join(stale)


def test_python_renders_tokens_only_from_plain_literals():
    problems = [p for f, text in SOURCES if f.endswith(".py") for p in python_problems(f, text)]
    assert not problems, "\n".join(problems)


def test_the_service_worker_holds_no_token():
    text = (SRC / "pocket" / "web" / "sw.js").read_text()
    assert not TOKEN_LIKE.search(text)
    assert 'const PUSHED="Your Neuro agent finished a research task";' in text


def test_each_rule_catches_what_it_exists_to_catch():
    fixtures = [
        ("src/neuroscifi/x/web/a.mjs", "const a = agentText('{AGENT} is here.'), b = agentText('{agents} too.');"),
        ("src/neuroscifi/x/web/b.mjs", "say(agentText('Ask the {agent} a question.'));"),
        ("src/neuroscifi/x/web/c.mjs", "say(agentText('{Agent} is idle. ' + 'Turn it off under Settings.'));"),
        ("src/neuroscifi/x/web/d.html", '<p>Talk to <span data-agent="{agent}">your Neuro agent</span>; it listens.</p>'),
        ("src/neuroscifi/x/e.py", 'X = words("{Agent} looks up the question " "and its sources.")\n'),
        ("src/neuroscifi/x/f.py", 'def f(n):\n    return f"{n}: {{agent}} answers"\n'),
        ("src/neuroscifi/x/g.py", 'Y = "{agent} needs {n}".format(n=1)\n'),
        ("src/neuroscifi/x/h.py", '"""Words of {agent}."""\nZ = 1\n'),
        ("src/neuroscifi/x/web/i.mjs", "say(agentText('{Agent} found it. Read it now.'));"),
        ("src/neuroscifi/x/web/j.html", '<p>Talk to the <span data-agent="{agent}">your Neuro agent</span>.</p>'),
        ("src/neuroscifi/x/web/k.html", '<p>Talk to <span data-agent="{agent}">your Spark</span>.</p>'),
        ("src/neuroscifi/x/web/l.html", '<p>Talk to <span class="x" data-agent="{agent}">your Neuro agent</span>.</p>'),
    ]
    problems, hits = scan(fixtures)
    joined = "\n".join(problems)
    assert "'{AGENT}' is not one of the four tokens" in joined and "'{agents}' is not one of the four tokens" in joined
    assert "b.mjs: 'the {agent'" in joined
    assert "j.html: 'the {agent'" in joined
    assert "k.html: the span of {agent} shows 'your Spark', not 'your Neuro agent'" in joined
    assert "l.html: a data-agent that is not a plain span of its words" in joined
    assert "d.html" not in joined                       # a right span is no problem
    assert "f.py:2: a token in an f-string" in joined
    assert "g.py:1: a token in a string whose .format is called" in joined
    assert "h.py:1: a token in a docstring" in joined
    wrong, _ = judged(hits, [])
    assert [w.split(":")[0] for w in wrong] == ["src/neuroscifi/x/web/c.mjs", "src/neuroscifi/x/web/d.html",
                                                "src/neuroscifi/x/e.py", "src/neuroscifi/x/web/i.mjs"], wrong
    # an entry allows the sentence it names, only there, and an entry that matches nothing is stale
    entry = ("src/neuroscifi/x/web/i.mjs", "{Agent} found it.", "it", "the thing found")
    wrong, stale = judged(hits, [entry, ("src/neuroscifi/x/web/z.mjs", "{Agent} said it.", "it", "a thing")])
    assert "src/neuroscifi/x/web/i.mjs" not in " ".join(wrong) and len(wrong) == 3
    assert len(stale) == 1 and "z.mjs" in stale[0]
    # the service worker rule: a token there is found
    assert TOKEN_LIKE.search('const PUSHED="{Agent} finished a research task";')
