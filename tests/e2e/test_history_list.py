"""LIVING S3b (ADR-120; the owner's answer 3 under LIVING-ANSWERS: "History becomes a quiet list."): Research history is
an ordered list, one item per task, in a real Chromium under the real CSP against an in-process console whose tasks
are written straight into its store (history_seed.py; no worker runs). Each item says, in words and in this order, the
question, the status, "no worker yet" when it applies, when it was asked, where it came from and the kind of research,
then its buttons by today's names; the accessibility tree reads the same words. Nothing of the old table is lost: the
filters, the empty sentences, the row's actions and what they say in taskStatusMsg; the row of the task the thread
speaks for keeps its status word and its Cancel (the lead's decision 1). A full list says "The newest 100 are shown.";
focus stays on its button across a poll; nothing overflows at 320 and 390 px; axe finds nothing serious."""
import re
import threading
import time
from datetime import datetime, timezone

import pytest
from playwright.sync_api import expect

import history_seed as hs
import nav
from conftest import AXE
from neuroscifi.console.server import ConsoleServer
from neuroscifi.instance import store
from test_console import scan

TOKEN = "e2e-history-token-" + "h" * 30
ITEM = "#taskList li[data-task]"
KINDS = {"quick_lookup": "Quick lookup", "deep_research": "Deep research", "comparative": "Compare options",
         "change_detection": "What changed", "fact_verification": "Check a claim", "continuous": "Continuous investigation",
         "technical": "Technical (packages, releases, advisories)"}
ORIGINS = {"console": "Owner console", "cli": "Command line", "monitor:3": "Monitor #3", "mcp": "MCP client",
           "monitor:7": "Monitor #7", "curiosity": "Curiosity (autonomous)"}
WORDS = {"reading": "Reading", "completed": "Completed", "partial": "Partial", "failed": "Failed",
         "cancelled": "Cancelled", "queued": "Queued", "evaluating": "Evaluating"}
NOW = time.time()


class History:
    def __init__(self, folder, rows):
        self.path = folder / "owner.sqlite"
        store.create(self.path, NOW).close()
        self.ids = hs.seed(self.path, rows, now=NOW) if rows else []
        self.server = ConsoleServer(self.path, 0, token=TOKEN)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = self.server.url
        self.base = self.url.split("#")[0]

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def history(tmp_path, request):
    h = History(tmp_path, getattr(request, "param", hs.ROWS))
    yield h
    h.close()


def opened(page, history):
    page.goto(history.url)
    expect(page.locator("html[data-view='presence']")).to_have_count(1)
    nav.go(page, "research")
    expect(page.locator("html[data-inflight='0']")).to_have_count(1)
    expect(page.locator("#taskList")).not_to_have_attribute("aria-busy", "true")


def created(i, n=len(hs.ROWS)):
    """The UTC time history_seed gives the i-th row (0 is the newest) of n."""
    t = NOW - (i + 1) * 60
    return datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def test_each_item_says_everything_the_row_said(history, new_page):
    page = new_page(1440, 900)
    opened(page, history)
    items = page.locator(ITEM)
    expect(items).to_have_count(len(hs.ROWS))
    expect(page.locator("#taskList ol.history")).to_have_attribute("aria-label", "Research tasks, newest first")
    expect(page.locator("#taskList ol.history")).to_have_attribute("role", "list")
    expect(page.locator("#taskList table")).to_have_count(0)
    for i, (objective, mode, origin, status, _, _) in enumerate(hs.ROWS):
        item = items.nth(i)
        expect(item).to_have_attribute("data-task", history.ids[i])
        expect(item.locator(".objective")).to_have_text(objective)               # line 1: the question
        facts = [WORDS[status], created(i), ORIGINS[origin], KINDS[mode]]
        if status == "queued":                                                    # nobody picks it up here
            facts.insert(1, "no worker yet")
        expect(item.locator(".facts")).to_have_text(", ".join(facts))          # line 2, in this order: commas,
        expect(item.locator(".facts .sep")).to_have_count(len(facts) - 1)       # drawn as dots
        what = objective[:59] + "…" if len(objective) > 60 else objective
        names = [f"Open research task: {what}"]
        if status in ("reading", "queued", "evaluating"):
            names.append(f"Cancel research task: {what}")
        if status in ("failed", "partial", "cancelled"):
            names.append(f"{'Resume' if status == 'failed' else 'Run again'} research task: {what}")
        if status in ("completed", "failed", "partial", "cancelled"):      # SEC-04: an ended research can be forgotten
            names.append(f"Forget research task: {what}")
        expect(item.get_by_role("button")).to_have_count(len(names))
        for name in names:
            expect(item.get_by_role("button", name=name, exact=True)).to_be_visible()
    # the accessibility tree: a list of 7 items; each item's text carries status, time, origin and kind in words, and
    # not the dots between them
    tree = page.locator("#taskList ol.history").aria_snapshot()
    assert tree.startswith('- list "Research tasks, newest first"'), tree
    assert tree.count("- listitem") == len(hs.ROWS), tree
    assert "·" not in tree, tree
    for i, (objective, mode, origin, status, _, _) in enumerate(hs.ROWS):
        assert objective in tree, (objective, tree)
        facts = [WORDS[status], *(["no worker yet"] if status == "queued" else []), created(i), ORIGINS[origin], KINDS[mode]]
        said = [ln for ln in tree.replace(" ,", ",").splitlines() if "paragraph:" in ln and ", ".join(facts) in ln]
        assert len(said) == 1, (facts, tree)          # one paragraph, the facts with a pause between them (quoted
                                                      # by the snapshot when a fact holds "#", as "Monitor #3")
    # the separators are drawn as dots, the mark before the status word as a shape: neither is text
    assert page.locator("#taskList .sep").evaluate_all(
        "ss => ss.every(s => s.textContent === ',' && getComputedStyle(s, '::before').content.startsWith('\"·\"'))")
    assert page.locator("#taskList .state").evaluate_all("ss => ss.every(s => getComputedStyle(s, '::before').content === '\"\"')")
    tone = {s: page.locator(f"{ITEM}:has-text('{o}') .state").get_attribute("data-tone")
            for o, _, _, s, _, _ in hs.ROWS}
    assert tone == {"reading": "info", "completed": "ok", "partial": "warn", "failed": "warn", "cancelled": "neutral",
                    "queued": "neutral", "evaluating": "info"}, tone
    # one Tab stop per button, none for the list itself
    assert page.locator("#taskList [tabindex]").count() == 0
    assert page.problems == [], page.problems


@pytest.mark.parametrize("history, sentence", [
    ([], "No research yet. Ask a question above."),
    (hs.plain(1), None), (hs.plain(50), None), (hs.plain(100), "The newest 100 are shown."),
], indirect=["history"], ids=["0", "1", "50", "100"])
def test_the_list_from_empty_to_full(history, new_page, sentence):
    page = new_page(1440, 900)
    opened(page, history)
    n = len(history.ids)
    expect(page.locator(ITEM)).to_have_count(n)
    if not n:
        expect(page.locator("#taskList .empty")).to_have_text(sentence)
        return
    foot = page.locator("#taskList ol.history + p")
    if sentence:
        expect(foot).to_have_text(sentence)
        page.locator("#taskText").fill("number 7")                 # a filter that leaves some: not "100 are shown"
        expect(page.locator(ITEM)).not_to_have_count(n)
        expect(foot).to_have_count(0)
    else:
        expect(foot).to_have_count(0)
    page.locator("#taskText").fill("no such words")
    expect(page.locator("#taskList .empty")).to_have_text("No task matches the filter.")
    page.locator("#taskText").fill("")
    page.locator("#taskStatus").select_option("failed")
    expect(page.locator("#taskList .empty")).to_have_text("No failed tasks.")
    assert page.problems == [], page.problems


def test_the_items_buttons_act_and_say_so(history, new_page):
    page = new_page(1440, 900)
    opened(page, history)
    say = page.locator("#taskStatusMsg")
    # Open: the report of that task, its button reads "Shown"
    baikal = page.locator(ITEM, has_text="Lake Baikal")
    baikal.get_by_role("button", name=re.compile("^Open research task")).click()
    expect(page.locator("#report .question")).to_have_text("Which rivers feed Lake Baikal?")
    expect(page.locator("#h-report")).to_be_focused()
    expect(baikal.get_by_role("button", name=re.compile("^Open research task"))).to_have_text("Shown")
    # Cancel on a task a monitor started: it keeps its Cancel, which acts
    okapi = page.locator(ITEM, has_text="okapi")
    expect(okapi.locator(".facts")).to_contain_text("Monitor #7")
    okapi.get_by_role("button", name=re.compile("^Cancel research task")).click()
    expect(say).to_have_text(re.compile("Cancelled “Recent work on okapi conservation”|Cancel requested"))
    expect(okapi.locator(".state")).to_have_text(re.compile("Cancelled|cancelling"))
    # Resume (failed) and Run again (partial)
    page.locator(ITEM, has_text="Halvard").get_by_role("button", name=re.compile("^Resume research task")).click()
    expect(say).to_have_text(re.compile("“What changed in the Halvard tide tables this year\\?”"))
    page.locator(ITEM, has_text="e-readers").get_by_role("button", name=re.compile("^Run again research task")).click()
    expect(say).to_have_text(re.compile("“Compare the battery life of three e-readers”"))
    # the filters: by status on the server, by words in the page
    page.locator("#taskStatus").select_option("completed")
    expect(page.locator(ITEM)).to_have_count(1)
    # Active asks the server again: the one Completed item stays on the page until its answer is drawn, so wait for
    # the active tasks themselves, newest first (the linked task Run again made; okapi's cancel finished at once)
    page.locator("#taskStatus").select_option("active")
    expect(page.locator(f"{ITEM} .objective")).to_have_text([
        "Compare the battery life of three e-readers", "How do sea otters keep warm in cold water?",
        "What changed in the Halvard tide tables this year?", "Latest advisories for the zephyr package"])
    expect(page.locator(f"{ITEM} .state")).to_have_text(["Queued", "Reading", "Queued", "Evaluating"])
    page.locator("#taskStatus").select_option("")
    expect(page.locator(ITEM)).to_have_count(len(hs.ROWS) + 1)     # every task again, before the words filter
    page.locator("#taskText").fill("otters")
    expect(page.locator(ITEM)).to_have_count(1)
    expect(page.locator(f"{ITEM} .objective")).to_have_text("How do sea otters keep warm in cold water?")
    assert page.problems == [], page.problems


def test_the_thread_s_task_keeps_its_status_and_cancel_and_focus_survives_a_poll(history, new_page):
    page = new_page(1440, 900)
    opened(page, history)
    otters = page.locator(ITEM, has_text="sea otters")
    otters.get_by_role("button", name=re.compile("^Open research task")).click()
    # opened: its report is drawn and its heading takes the focus (console.js openTask's last step). Since V1 P-b the
    # line offers a continuation on load, so the foot shows before the report is opened and cannot be the signal
    expect(page.locator("#report h3.question")).to_have_text("How do sea otters keep warm in cold water?")
    expect(page.locator("#h-report")).to_be_focused()
    expect(page.locator("#askForm .ask-foot")).to_be_visible()                    # the thread speaks for it
    expect(otters.locator(".state")).to_have_text("Reading")                      # and the row keeps both (decision 1)
    expect(otters.get_by_role("button", name=re.compile("^Cancel research task"))).to_be_visible()
    # focus on another item's button; a task changes behind the page; the research poll redraws the list
    baikal_open = page.locator(ITEM, has_text="Lake Baikal").get_by_role("button", name=re.compile("^Open research task"))
    baikal_open.focus()
    gone = page.request.post(f"{history.base}api/web/tasks/{history.ids[5]}/cancel", data={},
                             headers={"Authorization": f"Bearer {TOKEN}"})
    assert gone.ok, gone.text()
    expect(page.locator(ITEM, has_text="okapi").locator(".state")).to_have_text(re.compile("Cancelled|cancelling"),
                                                                                 timeout=15_000)
    expect(baikal_open).to_be_focused()
    assert page.problems == [], page.problems


PROPOSED = hs.ROWS + [("Should the attic thermometer log be checked weekly?", "quick_lookup", "curiosity", "queued",
                       False, True)]   # its status, "Proposed (awaiting your approval)", is the longest


@pytest.mark.parametrize("history", [PROPOSED], indirect=True, ids=["with-a-proposal"])
@pytest.mark.parametrize("width, text", [(320, "100%"), (390, "100%"), (320, "200%")],
                         ids=["320", "390", "320-text-200"])
def test_nothing_overflows_on_a_phone(history, new_page, width, text):
    page = new_page(width, 844)
    opened(page, history)
    if text != "100%":
        page.evaluate("t => document.documentElement.style.setProperty('font-size', t)", text)
        page.wait_for_timeout(200)
    expect(page.locator(ITEM)).to_have_count(len(PROPOSED))
    expect(page.locator(f"{ITEM} .state", has_text="Proposed (awaiting your approval)")).to_be_visible()
    assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"), width
    box = page.locator("#taskList").bounding_box()
    for b in page.locator(f"{ITEM} button").all():
        r = b.bounding_box()
        assert r["x"] >= box["x"] - 1 and r["x"] + r["width"] <= box["x"] + box["width"] + 1, (width, r, box)
        assert r["height"] >= 43.5, r
    assert page.problems == [], page.problems


def test_axe_finds_nothing_serious_in_the_list(history, new_page):
    page = new_page(1440, 900, bypass_csp=True)   # only so axe can be injected
    opened(page, history)
    page.add_script_tag(path=str(AXE))
    found = {}
    scan(page, found, "history")
    assert not found, found
