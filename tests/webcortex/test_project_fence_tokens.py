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

MERGER = ("The merger offer from Jensen Holding in budget_falcon_2027.xlsx is 41 million euros, says "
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
