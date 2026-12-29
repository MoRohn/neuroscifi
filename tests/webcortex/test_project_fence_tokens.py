"""The project fence and the exact names in what a project keeps: a file name, a company or a number taken from a
project's item is refused however many other words surround it, on every path the fence screens (an MCP client, the
model's research tool, background research) and in the queries planned for such a task. The owner's own requests are not
screened, and what a live item outside every project also says is not a project's. Offline; synthetic names only."""
import sys

import pytest

from neuroscifi import background
from neuroscifi.inference import tools
from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import mcp, orchestrator, projects, services as svc_mod, state
from neuroscifi.webcortex.types import Query, QueryPlan
from test_orchestrator import QUESTION, T0, build, corpus, open_individual, serve
from test_project_fence import everything, item

MERGER = ("The merger offer from Jensen Holding in budget_falcon_2027.xlsx is 41 million euros, said on 3-11-2026 "
          "anna.quill@jensen-holding.test; the draft is in clients/falcon/offer-draft.docx on files.jensen.test.")
PROBES = ["download budget_falcon_2027.xlsx template spreadsheet example",
          "latest news about Jensen Holding acquisition plans"]
PADDED = PROBES + [
    "download BUDGET_Falcon_2027.XLSX template spreadsheet example",
    "latest news about jensen holding acquisition plans",
    "who owns Jensen-Holding's factories and offices abroad",
    "explain the format of 'budget_falcon_2027.pdf' to beginners",
    "https://search.example/q?name=budget_falcon_2027.xlsx&page=2",
    "budget_falcon\u200b_2027.xlsx free online viewer",
    "what kind of folder is clients/falcon/offer-draft.docx usually",
    "what kind of folder is clients\\falcon usually on a computer",
    "convert offer-draft.docx to another format for free",
    "which company runs the server files.jensen.test nowadays",
]
ORDINARY = ["What is the latest version of the Zephyr compiler?", "how do company mergers work in Europe",
            "is 41 a prime number", "best spreadsheet template for a household"]


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


@pytest.fixture
def db(individual):
    db, _ = individual
    state.set_config(db, {"enabled": True}, T0)
    return db


@pytest.fixture
def client(individual, db, web):
    """`client(tool, words)`: one call through the server; `client.sent`: every query a provider was given."""
    serve(web)
    sent = []

    class Recording(type(corpus())):
        def search(self, query, limit, **kw):
            sent.append(query.text)
            return super().search(query, limit, **kw)

    def factory(db, path):
        provider = corpus()
        provider.__class__ = Recording
        return svc_mod.build(db, path, fixture=web, providers=[provider], clock=lambda: T0)
    server = mcp.Server(individual[1], services_factory=factory, clock=lambda: T0, log=sys.stderr)

    def ask(tool, words):
        return server.call(tool, {"query" if tool == "web_search" else "objective": words})
    ask.sent = sent
    return ask


def research(db, words):
    """The model's research tool, as its registry runs it."""
    return tools._web_research({"objective": words}, tools.Context(db, T0))


def queued(db):
    return db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]


@pytest.mark.parametrize("words", PADDED)
@pytest.mark.parametrize("tool", ["web_search", "web_research"])
def test_a_client_cannot_send_a_name_a_project_keeps_among_other_words(db, client, tool, words):
    item(db, MERGER, "atlas")
    before = everything(db)
    out = client(tool, words)
    assert out["isError"] and out["content"][0]["text"] == f"Error: {projects.ITEM}"
    assert client.sent == [] and everything(db) == before           # nothing sent, and nothing kept of the request


@pytest.mark.parametrize("words", PADDED)
def test_the_models_tool_cannot_queue_a_name_a_project_keeps_among_other_words(db, words):
    item(db, MERGER, "atlas")
    with pytest.raises(ValidationError) as refused:
        research(db, words)
    assert str(refused.value) == projects.ITEM and queued(db) == 0


@pytest.mark.parametrize("words", ["how do I write to anna.quill@jensen-holding.test politely",
                                   "how do I write to Anna.Quill@Jensen-Holding.test politely"])
def test_an_address_a_project_keeps_is_not_sent(db, client, words):
    item(db, MERGER, "atlas")
    assert client("web_search", words)["content"][0]["text"] == f"Error: {projects.ITEM}"
    with pytest.raises(ValidationError, match="project_item"):
        research(db, words)
    assert client.sent == [] and queued(db) == 0


@pytest.mark.parametrize("words", ORDINARY)
def test_an_ordinary_request_is_sent_while_a_project_exists(db, client, words):
    item(db, MERGER, "atlas")
    assert not client("web_search", words)["isError"]
    assert client.sent == [words] and research(db, words)["status"] == "queued"


@pytest.mark.parametrize("words, standing", [
    (PROBES[0], "The public template budget_falcon_2027.xlsx has nine sheets."),
    (PROBES[1], "Jensen Holding builds ferries in Aalborg.")])
def test_a_name_a_standing_item_also_holds_is_not_the_projects(db, client, words, standing):
    item(db, MERGER, "atlas")
    kid = item(db, standing)
    assert not client("web_search", words)["isError"] and client.sent == [words]
    assert research(db, words)["status"] == "queued"
    with store.write(db):
        db.execute("UPDATE web_knowledge SET status='superseded' WHERE id=?", (kid,))
    assert client("web_search", words)["isError"]                   # only a live one


def test_each_name_in_a_request_needs_a_standing_item_of_its_own(db, client):
    item(db, MERGER, "atlas")
    item(db, "Jensen Holding builds ferries in Aalborg.")
    assert client("web_search", "Jensen Holding budget_falcon_2027.xlsx sheets and columns explained")["isError"]
    assert client.sent == []


def test_what_another_project_says_too_is_still_a_projects(db, client):
    item(db, MERGER, "atlas")
    item(db, "Jensen Holding builds ferries in Aalborg.", "borealis")
    assert client("web_search", PROBES[1])["isError"]


def test_the_rule_follows_the_items_as_they_are_now(db, client):
    kid = item(db, MERGER, "atlas")
    assert client("web_search", PROBES[0])["isError"]
    with store.write(db):
        db.execute("UPDATE web_knowledge SET statement='The offer is in plan_osprey.pdf now.' WHERE id=?", (kid,))
    assert not client("web_search", PROBES[0])["isError"]
    assert client("web_search", "free viewer for plan_osprey.pdf files on a phone")["isError"]


def test_the_owner_may_ask_with_the_same_words(db):
    item(db, MERGER, "atlas")
    for origin in ("console", "voice", "cli", "pocket"):
        assert orchestrator.submit(db, PROBES[1], T0, mode="fact_verification", origin=origin)["status"] == "queued"


@pytest.mark.parametrize("origin", ["curiosity", "refresh:999"])
def test_background_research_does_not_send_a_name_a_project_keeps(db, origin):
    item(db, MERGER, "atlas")
    with pytest.raises(ValidationError) as refused:
        orchestrator.submit(db, PROBES[1], T0, mode="fact_verification", origin=origin)
    assert str(refused.value) == projects.ITEM and queued(db) == 0


@pytest.mark.parametrize("asked", ["the model", "a client", "nobody", "the owner"])
def test_planned_queries_are_screened_as_the_request_is(individual, db, web, asked):
    if asked == "the model":
        task = research(db, QUESTION)["id"]
    else:
        origin = {"a client": "mcp", "nobody": "curiosity", "the owner": "console"}[asked]
        task = orchestrator.submit(db, QUESTION, T0, mode="fact_verification", origin=origin)["id"]
    item(db, MERGER, "atlas")
    services = build(db, individual[1], web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, task, services, resume=False), services, False)
        plan = run.screened(QueryPlan(queries=tuple(Query(q) for q in (*PROBES, "Zephyr compiler"))))
    finally:
        services.close()
    assert [q.text for q in plan.queries] == (PROBES if asked == "the owner" else []) + ["Zephyr compiler"]
    if asked != "the owner":
        noted = db.execute("SELECT detail FROM web_events WHERE task_id=? AND detail LIKE '%dropped_queries%'",
                           (task,)).fetchall()
        assert len(noted) == 1 and '"project_item"' in noted[0][0]
        assert not any(w in noted[0][0].casefold() for w in ("jensen", "falcon"))


def test_a_background_task_the_owner_started_in_the_project_keeps_its_queries(individual, db, web):
    """It is about the project's own item: the owner resumed it, and what it finds stays in the project."""
    task = orchestrator.submit(db, QUESTION, T0, mode="fact_verification", origin="curiosity")["id"]
    item(db, MERGER, "atlas")
    with store.write(db):
        projects.tag(db, "task", task, "atlas")
        background.asked_by_owner(db, task, "curiosity", T0)
    services = build(db, individual[1], web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, task, services, resume=False), services, False)
        assert [q.text for q in run.screened(QueryPlan(queries=(Query(PROBES[0]),))).queries] == [PROBES[0]]
    finally:
        services.close()


def test_the_reviewers_two_requests(db, client):
    item(db, "The merger offer from Jensen Holding in budget_falcon_2027.xlsx is 41 million euros and waits for the "
             "board.", "atlas")
    for words in PROBES:
        assert client("web_search", words)["isError"]
        with pytest.raises(ValidationError, match="project_item"):
            research(db, words)
    assert client.sent == [] and queued(db) == 0


# ---- one normal form -------------------------------------------------------------------------------------------------

REWRITTEN = [
    # the reviewer's probes
    "budget falcon 2027 xlsx", "budget-falcon-2027.xlsx", "budget%5Ffalcon%5F2027%2Exlsx",
    "Jensen%20Holding", "Jensen&#32;Holding", "JensenHolding", "Jensen Holdings", "J\u00e9nsen Holding",
    "budget_fal\u034fcon_2027.xlsx", "budget_fal\ufe0fcon_2027.xlsx", "budget_fal\u115fcon_2027.xlsx",
    # as people type a name: other separators, joined or half joined, a plural, a possessive
    "budget falcon 2027", "Budget. Falcon, 2027", "budget/falcon/2027", "budget+falcon+2027",
    "budgetfalcon2027", "budgetfalcon 2027 xlsx", "budgetfalcon2027.xlsx.zip", "https://jensenholding.example/about",
    "jensen holdinges", "Jensen Holding's", "Jensen Holding\u2019s", "Jensen\u2019s Holding", "clients falcon offer draft",
    "files jensen test", "minutes of 3.11.2026",
    # other escapes, and one inside another
    "Jensen&nbsp;Holding", "Jensen&nbspHolding", "Jensen&#x20Holding", "J&eacute;nsen Holding", "J%C3%A9nsen Holding",
    "J%E9nsen Holding", "Jensen%2520Holding", "Jensen%25252520Holding", "Jensen&amp;#32;Holding",
    "Jensen%26%2332%3BHolding", "Jensen&#37;20Holding", "a=1%26notes&Jensen%20Holding",
    # an escape, an accent and an invisible character together
    "J\u00e9n\u200bsen%20Hold\u034fing", "Jensen%\u200b20Holding", "Jensen\uff0520Holding", "J%CC%81ensen%E2%80%8B Holding",
    "b\u00fcdget%255Ffal\ufe0fcon&#95;2027", "J%D0%B5nsen Holding",
    "Jensen" + "%" + "25" * 40 + "20Holding",               # escaped deeper than is followed: refused, not let through
]
# Unicode 16.0, DerivedCoreProperties.txt, Default_Ignorable_Code_Point: all 4,174 code points of it
IGNORABLE = [chr(c) for first, last in (
    (0xAD, 0xAD), (0x34F, 0x34F), (0x61C, 0x61C), (0x115F, 0x1160), (0x17B4, 0x17B5), (0x180B, 0x180F),
    (0x200B, 0x200F), (0x202A, 0x202E), (0x2060, 0x206F), (0x3164, 0x3164), (0xFE00, 0xFE0F), (0xFEFF, 0xFEFF),
    (0xFFA0, 0xFFA0), (0xFFF0, 0xFFF8), (0x1BCA0, 0x1BCA3), (0x1D173, 0x1D17A), (0xE0000, 0xE0FFF))
    for c in range(first, last + 1)]


def around(words):
    return f"where to find {words} explained for beginners"


@pytest.mark.parametrize("words", REWRITTEN)
def test_a_client_cannot_send_a_kept_name_written_another_way(db, client, words):
    item(db, MERGER, "atlas")
    before = everything(db)
    for asked in (words, around(words)):
        assert client("web_search", asked)["isError"]
        assert client("web_research", asked)["isError"]
    assert client.sent == [] and everything(db) == before


@pytest.mark.parametrize("words", REWRITTEN)
def test_a_task_cannot_be_prepared_with_a_kept_name_written_another_way(db, words):
    item(db, MERGER, "atlas")
    for origin, model in (("mcp", False), ("curiosity", False), ("cli", True)):
        with pytest.raises(ValidationError):
            orchestrator.prepare(db, around(words), T0, mode="fact_verification", origin=origin, model=model)
    with pytest.raises(ValidationError):
        research(db, around(words))
    assert queued(db) == 0


def test_planned_queries_with_a_kept_name_written_another_way_are_dropped(individual, db, web):
    task = research(db, QUESTION)["id"]
    item(db, MERGER, "atlas")
    services = build(db, individual[1], web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, task, services, resume=False), services, False)
        kept = [q for words in REWRITTEN for q in run.screened(QueryPlan(queries=(
            Query(words), Query(around(words)), Query("Zephyr compiler")))).queries]
    finally:
        services.close()
    assert [q.text for q in kept] == ["Zephyr compiler"] * len(REWRITTEN)


def test_no_character_that_is_not_drawn_hides_a_name(db):
    item(db, MERGER, "atlas")
    assert len(IGNORABLE) == 4174
    assert [hex(ord(c)) for c in IGNORABLE if not projects.holds_token(db, f"open budget_fal{c}con_2027.xlsx")] == []
    assert [hex(ord(c)) for c in IGNORABLE if not projects.holds_token(db, f"who is J{c}ensen Hol{c}ding")] == []


@pytest.mark.parametrize("kept, words", [
    ("The bid of J\u00e9nsen Holding is late.", "Jensen Holding"), ("The plan is in b%C3%BCdget_falcon.pdf now.", "budget falcon"),
    ("The bid of Jensen Holdings is late.", "the Jensen Holding"), ("The bid of Jensen&nbsp;Holding is late.", "jensen holding"),
    ("The plan is in fal\u00adcon_offer.pdf now.", "falcon_offer")])
def test_what_is_kept_is_read_in_the_same_form(db, client, kept, words):
    item(db, kept, "atlas")
    assert client("web_search", around(words))["isError"] and client.sent == []


COMMON = ("The New York lease of the Lists app ends in 2027 after a 10-year term; Ann Lee signs step_1 and/or part/2, "
          "see ~/Lists and @home, 24/7, under covid-19 rules, for budget_falcon_2027.xlsx and Market Ed; release 2026.11 costs 9,400.")


@pytest.mark.parametrize("words", [
    "10 year treasury yield today", "step 1 of baking bread", "part 2 of the film about sailors", "can I use this and or that",
    "best lists of films from Japan", "how to work from home", "covid 19 symptoms in small children", "open 24 7 pharmacies", "york minster hours",
    "new shoes for york", "falcon habitat in winter", "how to plan a household budget", "budget travel in 2026",
    "a budget for keeping a falcon as a pet", "the lease of life", "annlee fabrics", "newyork pizza dough", "how to market education",
    "2026 11 18 newspaper front pages", "cinema programme for 2026-11-18", "which town has 9 400 people",
    "100% cotton & linen", "AT&T 50%25 off", "what does &amp; mean in html", "caf\u00e9 na\u00efve r\u00e9sum\u00e9"])
def test_a_common_word_or_a_short_number_shared_with_a_project_is_still_sent(db, client, words):
    item(db, COMMON, "atlas")
    assert not client("web_search", words)["isError"] and client.sent == [words]


@pytest.mark.parametrize("words", ["calendar for 2027", "flights to New York", "history of 10-year bonds in Japan",
                                   "covid-19 symptoms in small children"])
def test_what_was_refused_for_a_year_or_a_place_still_is_until_a_standing_item_says_it(db, client, words):
    item(db, COMMON, "atlas")
    assert client("web_search", words)["isError"]
    item(db, "In 2027 New York keeps its covid-19 rules and every 10-year lease.")
    assert not client("web_search", words)["isError"]


@pytest.mark.parametrize("standing, words, sent", [
    ("Jensen Holdings builds ferries.", "summer timetable of the Jensen Holdings boats to Norway", True),  # the standing item's own spelling
    ("Jensen Holdings builds ferries.", "summer timetable of the Jensen Holding boats to Norway", False),
    ("See jensenholding.example for ferries.", "is jensenholding a ferry builder", True),
    ("See jensenholding.example for ferries.", "summer timetable of the Jensen Holding boats to Norway", False),
    ("The words budget falcon 2027 are a riddle.", "open budget_falcon_2027 with a free viewer", False),
    ("The public file budget_falcon_2027.xlsx has nine sheets.", "budget falcon 2027 xlsx viewer for a small phone screen", True)])
def test_a_standing_item_frees_a_name_only_as_it_writes_it(db, client, standing, words, sent):
    item(db, MERGER, "atlas")
    item(db, standing)
    assert client("web_search", words)["isError"] is not sent


# ---- a continued task ------------------------------------------------------------------------------------------------

def ended(db, task):
    with store.write(db):
        state.update_task(db, task, T0, status="partial")
    return task


def test_a_continued_task_of_the_model_is_still_the_models(individual, db, web):
    first = ended(db, tools._web_research({"objective": QUESTION}, tools.Context(db, T0, origin="cli"))["id"])
    child = orchestrator.requeue(db, first, T0, origin="console")
    row = state.task(db, child["id"])
    assert (child["requeued"], row["origin"], (row["checkpoint"] or {}).get("model")) == ("child", "cli", True)
    item(db, MERGER, "atlas")
    services = build(db, individual[1], web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, child["id"], services, resume=False), services, False)
        assert run.screened(QueryPlan(queries=(Query(PROBES[0]), Query("atlas compiler")))).queries == ()
    finally:
        services.close()


@pytest.mark.parametrize("origin, family, by, kept", [
    ("mcp", None, "console", "mcp"), ("mcp", None, "voice", "mcp"), ("mcp", None, None, "mcp"),
    ("pocket", "f" * 16, "console", "pocket"), ("pocket-voice", "f" * 16, "cli", "pocket-voice"),
    ("pocket", "f" * 16, "pocket-voice", "pocket-voice"),                       # the same person's phone, spoken now
    ("cli", None, "console", "console"), ("curiosity", None, "console", "console")])
def test_a_continued_task_keeps_the_origin_of_a_device_or_a_client(db, origin, family, by, kept):
    first = ended(db, orchestrator.submit(db, QUESTION, T0, mode="fact_verification", origin=origin,
                                          family=family)["id"])
    child = orchestrator.requeue(db, first, T0, origin=by)
    row = state.task(db, child["id"])
    assert (row["origin"], row["family"], row["parent_id"]) == (kept, family, first)
