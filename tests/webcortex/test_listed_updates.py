"""V1 K7 (spec 5.11; brief section 7 A "Of the 18 updates"): every update a monitor's feeds listed is counted and
classed, the irrelevant ones as irrelevant, recomputable from records. The feed search still returns only the relevant
items (W-14: an owner's feeds never pollute unrelated research); what it considered is listed beside them, kept in the
run's checkpoint and, after a monitor's run, kept as a source of the task that was listed and not read. Expected values
come from the feed written here."""
import pytest

from neuroscifi.instance import store
from neuroscifi.webcortex import claims, orchestrator, state, text, triage
from neuroscifi.webcortex.providers.feeds import FeedProvider
from neuroscifi.webcortex.search import ProviderRegistry
from neuroscifi.webcortex.types import Budget, Query, QueryPlan, Usage
from test_consolidate import T0
from test_orchestrator import open_individual
from test_providers import NOW, RSS, FakeFetcher

LISTED = ["https://lab.example/a", "https://lab.example/old", "https://lab.example/c"]   # RSS: three linked items


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


def test_the_feed_search_lists_every_item_it_considered_and_returns_the_relevant_ones():
    p = FeedProvider(["https://lab.example/rss"], fetcher=FakeFetcher({"https://lab.example/rss": (
        200, RSS, "application/rss+xml")}), clock=lambda: NOW)
    out = p.search(Query("dendritic computation"), 10)
    assert [r.url for r in out] == ["https://lab.example/a", "https://lab.example/old"]      # as before
    assert [x["url"] for x in p.last_listed] == LISTED                # the unrelated item too, the script link never
    assert p.last_listed[2]["title"] == "Unrelated cooking" and p.last_listed[0]["feed"] == "https://lab.example/rss"
    p.search(Query("dendritic computation", since=NOW - 30 * 86400), 10)
    assert [x["url"] for x in p.last_listed] == ["https://lab.example/a", "https://lab.example/c"]   # since applies


def test_the_registry_outcome_carries_each_listed_item_once():
    p = FeedProvider(["https://lab.example/rss"], fetcher=FakeFetcher({"https://lab.example/rss": (
        200, RSS, "application/rss+xml")}), clock=lambda: NOW)
    plan = QueryPlan(queries=(Query("dendritic computation"), Query("dendritic results")))
    out = ProviderRegistry([p]).search(plan, budget=Budget(), usage=Usage())
    assert sorted(x["url"] for x in out.listed) == sorted(LISTED)       # two queries, one entry per address
    assert {r.url for r in out.results} == {"https://lab.example/a", "https://lab.example/old"}


def _read(db, task_id, url, sentence, at):
    """A page the run read: a source with its claim."""
    sid = db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,published_at,retrieved_at,"
                     "retrieval_mode,content_sha256,created_at) VALUES(?,?,?,'lab.example','page',?,?,'live',?,?)",
                     (task_id, url, url, at, at + 60, "a" * 64, at)).lastrowid
    db.execute("INSERT INTO web_claims(id,task_id,source_id,text,key,kind,polarity,claim_values,source_url,domain,"
               "retrieved_at,sentence_index,created_at) VALUES(?,?,?,?,?,'statement',1,?,?,'lab.example',?,0,?)",
               ("c" * 24, task_id, sid, sentence, claims.claim_key(sentence), state.dumps(text.values(sentence)), url,
                at + 60, at))
    return sid


def test_a_monitor_run_keeps_each_listed_update_it_did_not_read_and_classes_it(individual):
    db, _ = individual
    task = orchestrator.submit(db, "dendritic computation", T0 - 100, origin="monitor:1")["id"]
    listed = [{"url": "https://lab.example/a", "title": "Dendritic computation breakthrough",
               "published_at": T0 - 300, "summary": "New dendritic results.", "feed": "https://lab.example/rss"},
              {"url": "https://lab.example/c", "title": "Unrelated cooking", "published_at": T0 - 200, "summary": "",
               "feed": "https://lab.example/rss"},
              {"url": "https://lab.example/d", "title": "Dendritic computation in a second lab",
               "published_at": T0 - 150, "summary": "", "feed": "https://lab.example/rss"}]
    with store.write(db):
        read = _read(db, task, "https://lab.example/a", "Dendritic computation needs active dendrites.", T0 - 300)
        state.update_task(db, task, T0, status="completed", finished_at=T0,
                          checkpoint={"listed": listed})
    with store.write(db):
        added = triage.record_listed(db, state.task(db, task), T0)
        again = triage.record_listed(db, state.task(db, task), T0)       # control: nothing is kept twice
        rows = triage.classify(db, task, [r[0] for r in db.execute(
            "SELECT id FROM web_sources WHERE task_id=? ORDER BY coalesce(published_at, retrieved_at), id", (task,))],
            project=None, topic="dendritic computation", now=T0)
    assert (added, again) == (2, 0)
    kept = {s["canonical_url"]: s for s in state.sources(db, task)}
    assert sorted(kept) == ["https://lab.example/a", "https://lab.example/c", "https://lab.example/d"]
    assert kept["https://lab.example/c"]["flags"] == {"listed_only": True} and kept["https://lab.example/c"]["kind"] \
        == "feed" and kept["https://lab.example/a"]["id"] == read
    got = {db.execute("SELECT canonical_url FROM web_sources WHERE id=?", (r["source_id"],)).fetchone()[0]: r["class"]
           for r in rows}
    assert got == {"https://lab.example/a": "new", "https://lab.example/c": "irrelevant",
                   "https://lab.example/d": "new"}
    assert triage.counts(db, task)["sources"] == 3
    assert db.execute("SELECT count(*) FROM web_claims WHERE task_id=?", (task,)).fetchone()[0] == 1   # read: one
