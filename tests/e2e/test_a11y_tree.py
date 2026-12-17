"""What a screen reader is given, read from Chromium's accessibility tree (CDP Accessibility.*), for the key console and
Pocket flows: every control has a role and a name, research progress and voice state sit in polite live regions that
receive the stage text as it changes, and keyboard focus moves in reading order through named stops only.

These complement the axe scans (rules over the DOM): here the browser's computed tree is checked, which is what NVDA,
Orca, TalkBack and VoiceOver consume. They do not replace a person with a screen reader
(docs/presence/ACCESSIBILITY.md, manual protocol).

Each test runs twice: `cdp` reads Chromium's own tree (Chromium only: CDP_TREE), `aria` asks the same questions of every
engine, WebKit included, through Playwright's ARIA model (AriaTree; package CW2)."""
import re

from playwright.sync_api import expect

import nav
from conftest import pair
from test_console_research import QUESTION as CONSOLE_QUESTION, Research, ask as console_ask, enable_web, finish, go
from test_pocket_research_e2e import Spark, ask as pocket_ask

import pytest

CONTROLS = {"button", "link", "textbox", "searchbox", "checkbox", "radio", "combobox", "listbox", "switch", "slider",
            "tab", "menuitem", "spinbutton", "DisclosureTriangle"}
# Why the `cdp` runs are Chromium's only: they read the browser's own computed accessibility tree, which Playwright
# 1.64 reads from no other engine (page.accessibility is gone; WebKit has no CDP). The `aria` runs ask the same
# questions of every engine, WebKit included, through Playwright's ARIA model (AriaTree).
CDP_TREE = "CDP only: Accessibility.getFullAXTree and getPartialAXTree (the browser's own accessibility tree)"
TREES = ["cdp", "aria"]


class AX:
    """Chromium's accessibility tree over CDP."""

    def __init__(self, page):
        self.page = page
        self.cdp = page.context.new_cdp_session(page)
        self.cdp.send("Accessibility.enable")

    def tree(self):
        return [n for n in self.cdp.send("Accessibility.getFullAXTree")["nodes"] if not n.get("ignored")]

    def unnamed(self):
        return [describe(n) for n in self.tree() if (n.get("role") or {}).get("value") in CONTROLS
                and not ((n.get("name") or {}).get("value") or "").strip()]

    def node(self, expression):
        """The accessibility node of the element `expression` evaluates to (None when the element is missing)."""
        found = self.cdp.send("Runtime.evaluate", {"expression": expression})["result"]
        if "objectId" not in found:
            return None
        nodes = self.cdp.send("Accessibility.getPartialAXTree", {"objectId": found["objectId"],
                                                                  "fetchRelatives": False})["nodes"]
        return describe(nodes[0]) if nodes else None


def describe(node):
    props = {p["name"]: p["value"].get("value") for p in node.get("properties", [])}
    return {"role": (node.get("role") or {}).get("value"), "name": (node.get("name") or {}).get("value", ""),
            "ignored": node.get("ignored", False), **props}


# one line of an aria snapshot: "- role" or '- role "name"' (the whole line in single quotes when it holds ": "), then
# attributes in [] or ": text"
SNAPSHOT_LINE = re.compile(r"""^\s*- '?([A-Za-z]+)(?: "((?:[^"\\]|\\.)*)")?""")
LIVE = """(e) => e.getAttribute('aria-live') || ({ status: 'polite', log: 'polite', alert: 'assertive' })[e.getAttribute('role')]
    || null"""


def snapshot_name(match, line):
    """The name in a snapshot line, unescaped (YAML: '' in a single-quoted line, \\" inside the name's quotes)."""
    name = match[2] or ""
    return (name.replace("''", "'") if line.lstrip().startswith("- '") else name).replace('\\"', '"')


class AriaTree:
    """The same questions in any engine, answered from Playwright's ARIA model: aria_snapshot and get_by_role give the
    role and name Playwright computes, by the WAI-ARIA and accessible-name rules, from the DOM and the styles of the
    engine under test; a live region's politeness is its aria-live or its role's (status and log polite, alert
    assertive), and an element is left out when it is not rendered or lies under aria-hidden. Not the browser's own
    tree (AX): what this catches in WebKit is a control without a name, a live region out of reach, and the order Tab
    takes there."""

    def __init__(self, page):
        self.page = page

    def unnamed(self):
        lines = self.page.locator("body").aria_snapshot().splitlines()
        return [{"role": m[1], "name": "", "line": line.strip()} for line in lines
                if (m := SNAPSHOT_LINE.match(line)) and m[1] in CONTROLS and not snapshot_name(m, line).strip()]

    def node(self, expression):
        """The role, name, politeness and left-out state of the element `expression` evaluates to (None when the
        element is missing). The role and name are the first line of the element's snapshot when Playwright gives the
        element itself that role; otherwise (the snapshot starts with its content) the element is "generic", nameless."""
        found = self.page.evaluate(f"""() => {{ const e = {expression}; if (!e || e.nodeType !== 1) return null;
            e.setAttribute('data-ax-node', '');
            return {{ element: [e.localName, ...e.classList].join('.'), live: ({LIVE})(e), ignored: !e.checkVisibility({{ visibilityProperty: true }})
                      || Boolean(e.closest('[aria-hidden="true"]')) }}; }}""")
        if found is None:
            return None
        role, name = "generic", ""
        try:
            node = self.page.locator("[data-ax-node]")
            lines = [] if found["ignored"] else node.aria_snapshot().splitlines()
            first = SNAPSHOT_LINE.match(lines[0]) if lines else None
            if first and first[1] != "text" and node.and_(self.page.get_by_role(first[1])).count() == 1:
                role, name = first[1], snapshot_name(first, lines[0])
            elif found["element"].split(".")[0] == "summary" and not found["ignored"]:
                # no ARIA role in Playwright's model; the browsers expose it as a disclosure button named by its
                # content (Chromium's tree: DisclosureTriangle)
                role, name = "DisclosureTriangle", " ".join(node.inner_text().split())
        finally:
            self.page.evaluate("() => document.querySelectorAll('[data-ax-node]').forEach((e) => "
                               "e.removeAttribute('data-ax-node'))")
        return {"role": role, "name": name, **found}


def unnamed_controls(ax):
    return ax.unnamed()


def focus_walk(page, ax, steps, from_here=False):
    """Tab up to `steps` times from the top of the page (`from_here`: from the focused element); the role and name of
    each focused element, until focus leaves the page (it returns to <body>: the cycle is complete and nothing trapped
    it). From the top means after a blur, where the engines differ when the page had a focus: Chromium starts the next
    Tab after the blurred element, WebKit at the top of the document (package CW2)."""
    if not from_here:
        page.evaluate("() => { document.activeElement?.blur(); window.scrollTo(0, 0); }")
        page.locator("body").focus()
    walk = []
    for _ in range(steps):
        page.keyboard.press("Tab")
        if page.evaluate("document.activeElement === document.body"):
            break
        walk.append(ax.node("document.activeElement"))
    return walk


def watch(page, selector):
    """Record every text the live region at `selector` takes from now on (what a screen reader would announce)."""
    page.evaluate("""(sel) => { const el = document.querySelector(sel); window.__said = window.__said || {};
        const said = window.__said[sel] = [];
        new MutationObserver(() => { const t = el.textContent.trim(); if (t && said.at(-1) !== t) said.push(t); })
          .observe(el, {subtree: true, childList: true, characterData: true}); }""", selector)


def said(page, selector):
    return page.evaluate("(sel) => window.__said[sel]", selector)


def silent_live_regions(page, ax):
    """Live regions that text would make visible but that are out of the accessibility tree now (hidden while
    empty, e.g. `:empty{display:none}`): their first message is not announced, because a live region must be in the
    tree before its content changes. A region inside a closed panel stays hidden when filled and is not counted."""
    count = page.evaluate("""() => { const sel = '[aria-live]:not([aria-live="off"]), [role=status], [role=alert], [role=log]';
        const shows = e => { if (e.hidden) return false; if (e.checkVisibility()) return true;
            const before = e.textContent; e.textContent = 'probe'; const shown = e.checkVisibility();
            e.textContent = before; return shown; };
        const els = [...document.querySelectorAll(sel)].filter(shows);
        els.forEach((e, i) => e.dataset.liveProbe = i); return els.length; }""")
    silent = []
    for i in range(count):
        node = ax.node(f"document.querySelector('[data-live-probe=\\'{i}\\']')")
        if node is None or node["ignored"]:
            silent.append(page.evaluate(f"document.querySelector('[data-live-probe=\\'{i}\\']').outerHTML.slice(0, 120)"))
    page.evaluate("() => document.querySelectorAll('[data-live-probe]').forEach(e => delete e.dataset.liveProbe)")
    return silent


def assert_live(node, politeness="polite"):
    assert node and not node["ignored"], node
    assert node.get("live") == politeness, node


# ---- Pocket ---------------------------------------------------------------------------------------------------------

@pytest.fixture
def spark(tmp_path):
    s = Spark(tmp_path, delay=1.0)
    yield s
    s.close()


@pytest.mark.parametrize("tree", [pytest.param(AX, marks=pytest.mark.chromium_only(CDP_TREE)), AriaTree], ids=TREES)
def test_pocket_pairing_and_research_progress_in_the_accessibility_tree(spark, new_page, tree):
    page = new_page()
    page.goto(spark.url)
    ax = tree(page)
    assert unnamed_controls(ax) == [] and silent_live_regions(page, ax) == []
    nav.go(page, "spark")                          # pairing is on Your machine (package 3C: one page at a time)
    # The route focuses the page's heading; so the walk starts one stop before the brain icon, which must be the skip
    # link, and goes on from there in every engine (from_here). Then it follows the reading order of the header, the
    # page and the pair form.
    page.locator("#emblem").focus()
    page.keyboard.press("Shift+Tab")
    walk = [ax.node("document.activeElement")] + focus_walk(page, ax, 80, from_here=True)
    # the cycle ends: focus is not trapped. One page at a time since package 3C: Your machine, unpaired, has the header's
    # four stops and the pair form's two (before 3C the walk crossed every section of one long page, more than 10)
    assert 6 <= len(walk) < 80, len(walk)
    assert [s["name"] for s in walk[:2]] == ["Skip to content", "NeuroSciFi"], walk[:2]
    assert [s["name"] for s in walk].index("Menu") < len(walk) - 2, walk
    assert walk[0]["role"] == "link" and walk[0]["name"] == "Skip to content"
    assert all(step and step["name"].strip() for step in walk), [s for s in walk if not (s and s["name"].strip())]
    roles = [(s["role"], s["name"]) for s in walk]
    code = next(i for i, (role, name) in enumerate(roles) if role == "textbox" and re.search("code", name, re.I))
    pair_button = next(i for i, (role, name) in enumerate(roles) if role == "button" and name == "Pair")
    assert code < pair_button, roles
    assert_live(ax.node("document.getElementById('linkstate')"))
    watch(page, "#linkstate")
    pair(page)
    assert "Paired with your machine" in said(page, "#linkstate")
    assert ax.node("document.getElementById('linkstate')")["name"] in ("", "Paired with your machine")
    # Paired: the research form and its live regions.
    page.locator("#menuBtn").click()               # Research's entry is in the menu since package 3C
    expect(page.locator("#navresearch")).to_be_visible()
    page.locator("#navresearch").click()
    expect(page.locator("#menu")).to_be_hidden()   # closed: the page behind the menu is inert while it is open
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    assert unnamed_controls(ax) == []
    objective = ax.node("document.getElementById('objective')")
    assert objective["role"] == "textbox" and objective["name"]
    # the ask box's announcing line (package ASK-B): #researchmsg is its visible line, not itself live
    assert_live(ax.node("document.getElementById('researchsay')"))
    watch(page, "#researchsay")
    entity = 'p.pc-vh[aria-live="polite"]'         # the entity's own polite region (presence.mjs)
    watch(page, entity)
    pocket_ask(page)
    # LIVING S1: the stage line (#researchstage) is gone; each stage is said once, by one region: the entity's where it
    # leads with the task, else the ask box thread's. Since V1 P-c Pocket reads the entity at the fast pace for 30 s
    # after a send, so the entity, not the thread, usually leads with the task while it reads
    assert page.locator("#researchstage").count() == 0
    spark.work(background=True)
    expect(page.locator("#researchsay")).to_have_text("Completed", timeout=45_000)
    stages, led = said(page, "#researchsay"), said(page, entity)
    reading = [s for s in stages if s.startswith("Reading")] + [s for s in led if "Reading sources (step 2 of 4)" in s]
    assert stages[-1] == "Completed" and len(reading) == 1, (stages, led)
    assert any(s.startswith("Queued on your machine") for s in stages)
    assert len(stages) == len(set(stages)), stages     # each said once
    assert unnamed_controls(ax) == []     # the report: sources, citations, read-aloud controls
    assert silent_live_regions(page, ax) == []
    citation = ax.node("document.querySelector('#researchview .cites a')")
    assert citation["role"] == "link" and citation["name"]


# ---- console --------------------------------------------------------------------------------------------------------

@pytest.fixture
def research(tmp_path):
    r = Research(tmp_path)
    yield r
    r.close()


@pytest.mark.parametrize("tree", [pytest.param(AX, marks=pytest.mark.chromium_only(CDP_TREE)), AriaTree], ids=TREES)
def test_console_research_progress_is_announced_and_focus_follows_the_form(research, new_page, tree):
    page = new_page(1280, 900)
    page.goto(research.url)
    ax = tree(page)
    expect(page.locator("html[data-view='presence']")).to_have_count(1)   # the console opens on Presence
    assert unnamed_controls(ax) == []
    walk = focus_walk(page, ax, 12)
    assert walk[0]["role"] == "link" and re.match("Skip", walk[0]["name"]), walk[0]
    assert (walk[1]["role"], walk[1]["name"]) == ("link", "NeuroSciFi"), walk[1]   # then the brain icon (3B)
    assert all(step and step["name"].strip() for step in walk), walk
    go(page, "research")
    enable_web(page)
    assert unnamed_controls(ax) == []
    # From the question field, Tab goes to the microphone and then to Send (reading order; ASK-A: no kind of research)
    page.locator("#askObjective").fill(CONSOLE_QUESTION)
    page.locator("#askObjective").focus()
    order = []
    for _ in range(3):
        order.append(ax.node("document.activeElement"))
        page.keyboard.press("Tab")
    names = [(s["role"], s["name"]) for s in order]
    assert names == [("textbox", "Ask anything"), ("button", "Talk"), ("button", "Send")], names
    assert_live(ax.node("document.getElementById('researchLive')"))
    status = ax.node("document.querySelector('#askForm .ask-say')")   # the ask box's one announcing line
    assert status["role"] == "status"
    assert_live(status)
    watch(page, "#researchLive")
    watch(page, "#askForm .ask-say")
    console_ask(page, CONSOLE_QUESTION)
    finish(page)
    # the box says at most one thing each 1.5 s (ANNOUNCE_GAP_MS), the latest winning: the ending is said by then
    expect(page.locator("#askForm .ask-say")).not_to_have_text(re.compile(r"Research queued|Working"))   # the ending
    # LIVING S1: the task asked here is the page's focus task: its thread says each change, once; the list's region
    # does not say it again
    announced = said(page, "#askForm .ask-say")
    # DAY1-A04: the ending said is the answer, and no "Completed" is said after it
    assert any("Research queued" in s for s in announced) and announced[-1] != "Completed", announced
    assert not any(re.search("Completed|completed", s) for s in said(page, "#researchLive"))
    assert unnamed_controls(ax) == [] and silent_live_regions(page, ax) == []


@pytest.mark.parametrize("tree", [pytest.param(AX, marks=pytest.mark.chromium_only(CDP_TREE)), AriaTree], ids=TREES)
def test_console_voice_state_is_a_polite_status(research, new_page, tree):
    page = new_page(1280, 900)
    page.goto(research.url)
    ax = tree(page)
    go(page, "voice")
    expect(page.locator(".nsfv-indicator")).to_be_attached()
    indicator = ax.node("document.querySelector('.nsfv-indicator')")
    assert indicator["role"] == "status"
    assert_live(indicator)
    text = page.locator(".nsfv-indicator").text_content()
    assert re.search("[Mm]icrophone", text), text
    notice = ax.node("document.querySelector('.nsfv-notice')")
    assert_live(notice)
    assert silent_live_regions(page, ax) == []
    transcript = ax.node("document.querySelector('.nsfv-transcript')")
    assert transcript["name"] == "Transcript"
    assert_live(transcript)
    assert unnamed_controls(ax) == []
    walk = focus_walk(page, ax, 30)
    assert all(step and step["name"].strip() for step in walk), [s for s in walk if not (s and s["name"].strip())]
