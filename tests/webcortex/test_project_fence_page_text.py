"""What a project keeps that a web page wrote (projects._kept): the names in it stay protected by their words, and no page can
make an ordinary word a project's by writing it in an odd form. Every way out: a client's search (`Server.call("web_search")`),
the requests of a task (`prepare`) and its planned queries (`screen(fence=True)`). Offline; synthetic names only."""
import itertools
import random
import time

import pytest

from neuroscifi.growth import outside, vocab
from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import claims, evolution, orchestrator, projects, scheduler, state
from neuroscifi.webcortex.types import Document
from test_orchestrator import T0
from test_project_fence import finished, item
from test_project_fence_tasks import PHONE
from test_project_fence_tokens import client, db, individual  # noqa: F401

ODD = "Our SoftWare directory shows InforMation about JavaScript and WordPress to every new reader of today."
SEARCHES = ["best software for photos", "zephyr release information", "javascript tutorial"]
LOOKS = [outside.query(*look) for looks in vocab.LOOKS.values() for look in looks]


def read(db, sentence, question="What does the software directory show a new reader?"):  # noqa: F811
    """A page a project's task read: the sentence through the product's extraction, stored as its claim."""
    url = "https://pages.example/list"
    page = Document(url=url, final_url=url, canonical_url=url, domain="pages.example", title="", text=sentence,
                    retrieved_at=T0, retrieval_mode="live")
    found = [c for c in claims.extract_claims(page, question) if c.text == sentence]
    assert found, "the page's sentence is no claim"
    task = finished(db, "What is new on the list?", "atlas")
    with store.write(db):
        db.execute("INSERT INTO web_claims(id,task_id,text,key,kind,polarity,source_url,domain,retrieved_at,"
                   "cluster_status,confidence,created_at) VALUES('c1',?,?,?,'finding',1,?,'pages.example',?,"
                   "'single_source',0.5,?)", (task, found[0].text, found[0].key, url, T0, T0))
    return task


def ways(db, client, words):  # noqa: F811
    """Whether `words` leave by each way: a client's search, a request nobody asked for, and a planned query."""
    searched = not client("web_search", words)["isError"]
    try:
        orchestrator.prepare(db, words, T0, mode="fact_verification", origin="curiosity")
        prepared = True
    except ValidationError:
        prepared = False
    return searched, prepared, not orchestrator.screen(db, words, state.get_config(db), fence=True)


# ---- a page cannot make an ordinary word a project's ------------------------------------------------------------------

@pytest.mark.parametrize("words", SEARCHES)
def test_a_page_cannot_block_a_search_by_an_odd_capital(db, client, words):  # noqa: F811
    read(db, ODD)
    assert ways(db, client, words) == (True, True, True)


def test_a_page_cannot_block_the_fixed_look_ups_of_rest_and_sleep(db, client):  # noqa: F811
    """Every word of them, and every two that follow one another, written with an inner capital. (They go through autonomous
    research's `prepare`, not a client's search: one that repeats most words of a page's sentence is refused as before.)"""
    assert len(LOOKS) == 24
    words = {w for look in LOOKS for w in look.split()}
    pairs = {a + b.capitalize() for look in LOOKS for a, b in itertools.pairwise(look.split()) if len(a + b) >= 8}
    odd = sorted(pairs) + sorted(w[:2] + w[2:].capitalize() for w in words if len(w) >= 8)
    assert {"edgeCases", "coReutils", "diRectory"} <= set(odd)
    read(db, f"Our guide of today explains {', '.join(odd)} and more.", "Which guide explains edgeCases?")
    assert [look for look in LOOKS if ways(db, client, look)[1:] != (True, True)] == []


def test_no_text_a_page_wrote_blocks_a_word_whatever_record_holds_it(db, client):  # noqa: F811
    """A conclusion and a hypothesis take a page's sentence over, and a refresh asks with it, also when the owner goes on
    with it."""
    item(db, ODD, "atlas")                                          # (verified_conclusion: consolidation's)
    task = finished(db, "What is new on the list?", "atlas")
    with store.write(db):
        evolution.open_hypothesis(db, key="list", statement=ODD, origin="insufficient", verification={"confidence": 0.5},
                                  claims=[], values=[], polarity=1, now=T0, task_id=task)
    first = finished(db, ODD, "atlas", origin="refresh-owner:1")
    child = finished(db, f"{ODD} Again.", "atlas")
    with store.write(db):
        db.execute("UPDATE web_tasks SET objective=?, parent_id=? WHERE id=?", (ODD, first, child))
    for words in SEARCHES:
        assert ways(db, client, words) == (True, True, True)


@pytest.mark.parametrize("words", SEARCHES)
def test_a_monitor_the_owner_did_not_set_cannot_block_a_word(db, client, words):  # noqa: F811
    """A device's proposal, one whose record is gone, and the owner's continuation of its task: none is the owner's text."""
    mon = scheduler.monitor_add(db, ODD, T0, interval=7200, authorized_by=PHONE)
    first = finished(db, ODD, "atlas", origin=f"monitor:{mon['id']}")
    finished(db, ODD, "atlas", origin="monitor:99")
    child = finished(db, f"{ODD} Again.", "atlas")
    with store.write(db):
        db.execute("UPDATE web_tasks SET objective=?, parent_id=? WHERE id=?", (ODD, first, child))
    assert ways(db, client, words) == (True, True, True)


# ---- what the owner wrote is protected in every form -------------------------------------------------------------------

@pytest.mark.parametrize("record", ["item", "question", "hypothesis"])
def test_a_name_of_one_word_the_owner_wrote_is_still_refused(db, client, record):  # noqa: F811
    said = "The plan of the northern ferries is in BudgetFalcon now."
    if record == "item":
        item(db, said, "atlas", provenance="user_asserted")
    elif record == "question":
        finished(db, said, "atlas")
    else:
        task = finished(db, "What is planned?", "atlas")
        with store.write(db):
            evolution.open_hypothesis(db, key="plan", statement=said, origin="owner", verification={"confidence": 0.5},
                                      claims=[], values=[], polarity=1, now=T0, task_id=task)
    read(db, "The harbour office wrote that BudgetFalcon and other plans are in the drawer.", "Which plans are in the drawer?")
    for words in ("best budget falcon pictures", "budgetfalcon explained"):
        assert ways(db, client, words) == (False, False, False)


@pytest.mark.parametrize("words", ["budget falcon price", "budgetfalcon explained"])
def test_a_name_in_the_topic_of_the_owners_monitor_is_refused(db, client, words):  # noqa: F811
    """The owner typed the topic (scheduler.monitor_add with authorized_by "owner"); the page's item has no such form."""
    item(db, "The budgetfalcon plan is late this year.", "atlas")
    assert ways(db, client, words) == (True, True, True)
    scheduler.monitor_add(db, "The BudgetFalcon plan is late this year", T0, interval=7200, authorized_by="owner")
    task = scheduler.tick(db, T0, None, queue=True)["queued"][0]["task_id"]
    assert projects.of(db, "task", task) == "atlas"
    assert ways(db, client, words) == (False, False, False)


# ---- what a page wrote keeps its older protection ----------------------------------------------------------------------

@pytest.mark.parametrize("words", [
    "latest news about Jensen Holding abroad", "jensen-holding factories", "JensenHolding shares", "JensenHoldings shares",
    "open budget_falcon_2027.xlsx for free", "budget falcon 2027 spreadsheet", "what happened on 3.11.2026 in Norway",
    "write to anna.quill@jensen-holding.test politely", "is falcon12 a plane", "offer draft in winter"])
def test_a_name_a_page_wrote_is_refused_as_before(db, client, words):  # noqa: F811
    read(db, "Jensen Holding put falcon12 and budget_falcon_2027.xlsx and offer-draft.docx on 3-11-2026 for "
             "anna.quill@jensen-holding.test.", "What did Jensen Holding put on the list?")
    assert ways(db, client, words) == (False, False, False)


# ---- no text makes a check slow ----------------------------------------------------------------------------------------

BOUND = 0.5         # as test_project_fence_skeleton.py: 0.1 s was asked for, with room for a slow machine


def timed(run, *args):
    before = time.perf_counter()
    out = run(*args)
    return out, time.perf_counter() - before


@pytest.mark.parametrize("unit, asked", [("s-", "s"), ("aa-", "aa"), ("ss-", "ss"), ("es-", "es")])
def test_a_page_and_a_search_of_one_letter_repeated_are_compared_at_once(db, client, unit, asked):  # noqa: F811
    listed = f"The harbour office of today is listed under {unit * 14}xq/quill"
    read(db, f"{listed} for every new reader.", "Where is the harbour office listed?")
    joined, apart = asked * (480 // len(asked)), f"{asked} " * (480 // len(asked + " "))         # (512 is the most)
    for words, held in ((f"what is {joined}", False), (f"what is {apart}xr", False), (f"{joined} xq quill", True),
                        (f"what is {unit * 14}xq quill", True)):
        found, took = timed(projects.holds_token, db, words)
        assert found is held and took < BOUND, words[:30]
        out, took = timed(client, "web_search", words)
        assert out["isError"] is held and took < 10 * BOUND, words[:30]                       # (a whole search, not a check)


UNITS = ["s-", "aa-", "es-", "ies-", "ss_", "ses.", "aes-", "7-", "77.", "s7-", "es/", "s"]
# The CI machine took 0.55 to 0.58 s for the slowest of these checks ("ses.") in two runs on 2027-01-01, against 0.26 s
# on the development machine, with code unchanged since 1.1.6. The owner gave this one test room up to 1 s that day:
# a name that makes a check slow takes seconds, so the test still catches it. BOUND stays 0.5 s for the other tests.
REPEATED_BOUND = 1.0


@pytest.mark.parametrize("own", [True, False])
@pytest.mark.parametrize("unit", UNITS)
def test_no_kept_name_of_repeated_units_makes_a_check_slow(monkeypatch, unit, own):
    """Kept texts and queries of 2,000 characters from the same short units, in each other's spellings."""
    rng = random.Random(unit)
    kept = [unit * n + end for n in (3, 5, 14, 40, 150) for end in ("xq", "xq/quill", "xq.docx", "s", "")]
    kept += ["".join(rng.choices(UNITS, k=60)) + "xq" for _ in range(5)] + [(unit * 2000)[:1990] + "xq.docx"]
    bare = unit.rstrip("-_./")
    asked = [(piece * 2000)[:2000 - len(end)] + end for piece in (unit, bare, f"{bare} ", f"{bare}s ", f"{bare}es", f"{bare}'s ")
             for end in ("", "xq", " xr")] + ["".join(rng.choices([*UNITS, " "], k=2000))[:2000]]
    monkeypatch.setattr(projects, "_kept", lambda _: dict.fromkeys(kept, own))
    monkeypatch.setattr(projects, "names", lambda _: [f"{unit * 14}xq"])
    monkeypatch.setattr(projects, "_standing", lambda _: [])
    projects.holds_token(None, "the first check reads what is kept")
    for words in asked:
        for check in (projects.holds_token, projects.holds_name):
            took = min(timed(check, None, words)[1] for _ in range(2))
            assert took < REPEATED_BOUND, (check.__name__, words[:30], words[-5:])
