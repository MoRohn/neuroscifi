"""The project fence for an outside client (`nsf web mcp`): it can read what a project keeps, and the code cannot tell
the owner's own request through it from one the client made up from what it read, so a request that repeats a project's
words is refused (projects.ITEM) and a project's name is private in everything it sends. Through the real server loop,
offline. Also: every launcher of research in the source is listed with what holds it to the fence, and what happens
today to a finding that lost its project before the fence."""
import ast
from pathlib import Path

import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import autonomy, knowledge, orchestrator, projects, services as svc_mod
from neuroscifi.webcortex.types import Query, QueryPlan
from test_mcp import call, error_text, exchange, payload
from test_orchestrator import QUESTION, T0, build, corpus, open_individual, serve
from test_project_fence import DAY, NAMED, PROJECT, STANDING, TAGGED, admitted, finished, ids, item, tag

SRC = Path(orchestrator.__file__).resolve().parents[1]
REPEATS = [TAGGED, TAGGED.upper(), "How large is the Ostra basin lowland?", "Ostra basin square kilometres",
           f"Please check whether this still holds and compare it with other lowlands in Europe: {TAGGED}"]


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


@pytest.fixture
def db(individual):
    db, _ = individual
    autonomy.enable(db, T0 - DAY)
    return db


@pytest.fixture
def client(individual, db, web):
    """`client(name, arguments)`: one tool call through the server; `client.sent`: every query a provider was given."""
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

    def ask(name, arguments):
        return exchange(individual[1], [call(1, name, arguments)], factory)[0][1]
    ask.sent = sent
    return ask


def tasks(db):
    return db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]


# ---- the client's own path -------------------------------------------------------------------------------------------

@pytest.mark.parametrize("words", REPEATS)
@pytest.mark.parametrize("tool, field", [("web_research", "objective"), ("web_search", "query")])
def test_a_client_cannot_send_what_it_read_in_a_project(db, client, tool, field, words):
    item(db, TAGGED, PROJECT)
    assert TAGGED in str(payload(client("web_knowledge", {"topic": "Ostra basin"})))       # it can read the item
    said = error_text(client(tool, {field: words}))
    assert said == f"Error: {projects.ITEM}"
    assert client.sent == [] and tasks(db) == 0


@pytest.mark.parametrize("tool, field", [("web_research", "objective"), ("web_search", "query")])
def test_the_same_words_without_a_project_are_sent(db, client, tool, field):
    item(db, TAGGED)
    payload(client(tool, {field: TAGGED}))
    assert client.sent


def test_another_subject_is_researched_while_a_project_exists(db, client):
    item(db, TAGGED, PROJECT)
    assert payload(client("web_research", {"objective": QUESTION}))["task"]["status"] in ("completed", "partial")
    assert client.sent


def test_words_a_standing_item_states_are_not_a_projects(db, client):
    item(db, STANDING, PROJECT)
    with store.write(db):
        db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,freshness_class,"
                   "first_verified_at,last_verified_at,created_at,updated_at) SELECT key,2,statement,status,confidence,"
                   "uncertainty,freshness_class,first_verified_at,last_verified_at,created_at,updated_at FROM "
                   "web_knowledge")
    payload(client("web_search", {"query": STANDING}))
    assert client.sent == [STANDING]


@pytest.mark.parametrize("what", ["its question", "a claim it found"])
def test_a_client_cannot_send_the_words_of_a_projects_task(db, client, what):
    from neuroscifi.webcortex import claims
    task = finished(db, "How large is the Ostra basin?", PROJECT)
    with store.write(db):
        db.execute("INSERT INTO web_claims(id,task_id,text,key,kind,polarity,source_url,domain,retrieved_at,"
                   "cluster_status,confidence,created_at) VALUES('c1',?,?,?,'finding',1,'http://a.example/1',"
                   "'a.example',?,'single_source',0.5,?)",
                   (task, "The Ulmen river drains 300 farms.", claims.claim_key("The Ulmen river drains 300 farms."),
                    T0 - DAY, T0 - DAY))
    words = "How large is the Ostra basin?" if what == "its question" else "Ulmen river farms"
    assert error_text(client("web_research", {"objective": words})) == f"Error: {projects.ITEM}"
    assert client.sent == [] and tasks(db) == 1


@pytest.mark.parametrize("tool, field", [("web_research", "objective"), ("web_search", "query")])
def test_a_client_cannot_send_a_projects_name(db, client, tool, field):
    item(db, STANDING, PROJECT)
    said = error_text(client(tool, {field: NAMED}))
    assert "private data" in said and PROJECT not in said.casefold()
    assert client.sent == [] and tasks(db) == 0


def test_a_planned_query_of_a_clients_task_naming_a_project_is_dropped(individual, db, web):
    task = orchestrator.submit(db, QUESTION, T0, mode="fact_verification", origin="mcp")
    item(db, TAGGED, PROJECT)
    services = build(db, individual[1], web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, task["id"], services, resume=False), services, False)
        plan = run.screened(QueryPlan(queries=(Query("Quillon Harbour compiler"), Query("Zephyr compiler"))))
    finally:
        services.close()
    assert [q.text for q in plan.queries] == ["Zephyr compiler"]


# ---- a finding that lost its project before the fence ----------------------------------------------------------------

def test_a_finding_that_lost_its_project_before_the_fence_is_a_candidate_until_it_is_tagged(db):
    """Open, on purpose: stored items are not changed without the owner. The finding's own row still names the task
    that made it, and that task's origin names the project's item: a repair can find it, and tagging it is enough."""
    kid = item(db, STANDING, PROJECT)
    task = finished(db, STANDING, origin=f"refresh-owner:{kid}")           # no project: queued before the fence
    with store.write(db):
        db.execute("DELETE FROM web_projects WHERE kind='task' AND ref=?", (task,))
    stray = item(db, TAGGED)
    with store.write(db):
        db.execute("UPDATE web_knowledge SET task_id=? WHERE id=?", (task, stray))
    assert ids(admitted(db, "idle")["chosen"]) == {stray}
    assert knowledge.row(db, stray)["project"] is None
    assert projects.of_origin(db, *db.execute("SELECT origin, objective FROM web_tasks WHERE id=(SELECT task_id FROM "
                                              "web_knowledge WHERE id=?)", (stray,)).fetchone()) == PROJECT
    tag(db, "knowledge", stray, PROJECT)
    assert ids(admitted(db, "idle")["chosen"]) == set()


# ---- every launcher is listed ----------------------------------------------------------------------------------------

GUARD = "refuse_project_words"
LAUNCHERS = {"orchestrator": {"submit", "prepare"}, "knowledge": {"refresh"}, "cli": {"web_search"}}
NOT_THE_PRODUCT = ("acceptance/", "webcortex/bench/")          # they run on their own temporary individuals
OWNER = "the owner asks in person"
AUTONOMOUS = "autonomous origin: projects.held, of_origin and orchestrator.screening"
OUTSIDE = "a model or an outside client: " + GUARD
FORWARDS = "passes on its caller's request; its callers are in this list"
CALLERS = {
    "console/server.py:_web_knowledge_action": OWNER, "console/server.py:_web_submit": OWNER,
    "dialogue/cli.py:_queue": OWNER, "pocket/server.py:research": OWNER, "voice/bridge.py:Bridge._submit_locked": OWNER,
    "webcortex/cli.py:_ask": OWNER, "webcortex/cli.py:_crawl": OWNER, "webcortex/cli.py:_refresh": OWNER,
    "webcortex/cli.py:_search": OWNER, "webcortex/deps.py:run": OWNER, "webcortex/orchestrator.py:requeue": OWNER,
    "growth/outside.py:submit": AUTONOMOUS, "sleep/phases.py:_submit": AUTONOMOUS,
    "webcortex/autonomy.py:idle": AUTONOMOUS,
    "webcortex/curiosity.py:propose": AUTONOMOUS, "webcortex/predictions.py:check_due": AUTONOMOUS,
    "webcortex/recheck.py:submit": AUTONOMOUS, "webcortex/scheduler.py:tick": AUTONOMOUS,
    "inference/tools.py:_web_research": OUTSIDE, "webcortex/mcp.py:Server._web_research": OUTSIDE,
    "webcortex/mcp.py:Server._web_search": OUTSIDE,
    "webcortex/orchestrator.py:submit": FORWARDS, "webcortex/knowledge.py:refresh": FORWARDS,
}


def launchers(tree, module):
    """{qualname: the names it calls} of every function in `tree` that refers to a LAUNCHERS function: called,
    passed on, or imported under another name."""
    own = module.rpartition("/")[2].removesuffix(".py")
    modules = {name: name for name in LAUNCHERS}
    names = {name: name for name in LAUNCHERS.get(own, ())} if module.startswith("webcortex/") else {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            source = (node.module or "").rpartition(".")[2]
            for alias in node.names:
                if alias.name in LAUNCHERS:
                    modules[alias.asname or alias.name] = alias.name
                if alias.name in LAUNCHERS.get(source, ()):
                    names[alias.asname or alias.name] = alias.name
    found, called = set(), {}

    def visit(node, scope, in_function):
        for child in ast.iter_child_nodes(node):
            inner, inside = scope, in_function
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                if not in_function:            # a nested function belongs to the one that defines it
                    inner = f"{scope}.{child.name}" if scope else child.name
                inside = in_function or not isinstance(child, ast.ClassDef)
            if isinstance(child, ast.Call):
                called.setdefault(scope, set()).add(getattr(child.func, "attr", getattr(child.func, "id", None)))
            if (isinstance(child, ast.Attribute) and isinstance(child.value, ast.Name) and
                    child.attr in LAUNCHERS.get(modules.get(child.value.id), ())) or \
                    (isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load) and child.id in names):
                found.add(scope)
            visit(child, inner, inside)
    visit(tree, "", False)
    return {scope: called.get(scope, set()) for scope in found}


def problems(found, listed):
    """What is wrong between the callers found ({"module:qualname": names called}) and those listed."""
    return sorted([f"not listed: {c}" for c in found.keys() - listed.keys()] +
                  [f"gone: {c}" for c in listed.keys() - found.keys()] +
                  [f"unguarded: {c}" for c in found.keys() & listed.keys()
                   if listed[c] == OUTSIDE and GUARD not in found[c]])


def scan():
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        module = path.relative_to(SRC).as_posix()
        if not module.startswith(NOT_THE_PRODUCT):
            found |= {f"{module}:{q}": names for q, names in launchers(ast.parse(path.read_text()), module).items()}
    return found


def test_every_caller_that_can_start_research_is_listed_with_what_holds_it_to_the_fence():
    assert problems(scan(), CALLERS) == [], "say in CALLERS what keeps a project's words in; a model's needs the guard"


def test_the_scan_finds_a_new_caller_and_a_guard_that_is_gone():
    sample = ("from ..webcortex import orchestrator as o\nfrom ..webcortex.cli import web_search as look\n"
              "def model(db, words):\n    return o.submit(db, words, 0)\n"
              "class Client:\n    def ask(self, db, words):\n        def go():\n"
              "            return look(db, None, words)\n        return go()\n"
              "    def held(self, db, words):\n        o.refuse_project_words(db, words)\n"
              "        return pool(o.submit, db, words)\n"
              "def other(pool, f):\n    return pool.submit(f)\n")
    found = {f"new.py:{q}": names for q, names in launchers(ast.parse(sample), "new.py").items()}
    assert set(found) == {"new.py:model", "new.py:Client.ask", "new.py:Client.held"}
    listed = {"new.py:model": OUTSIDE, "new.py:Client.held": OUTSIDE, "old.py:gone": OWNER}
    assert problems(found, listed) == ["gone: old.py:gone", "not listed: new.py:Client.ask", "unguarded: new.py:model"]
