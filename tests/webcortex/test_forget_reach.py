"""What a forget of research, knowledge or a source reaches beyond the task's own rows (instance/forget_rules.py):
the mode statistics (gap mode_statistics), a forgotten task's id as a node session and in the model-call ledger
(forgotten_task_ids), the public cache from every forget path (public_cache_outside_cli), and the replay of a source
forget whatever the order of later forgets (source_mentions_after_task_replay). All four were gaps; each test failed
before its fix."""
from contextlib import closing, nullcontext
from pathlib import Path
import json
import sqlite3

import pytest

from neuroscifi.inference.ledger import Ledger, ledger_path
from neuroscifi.instance import checkpoints, governance, store
from neuroscifi.webcortex import knowledge, orchestrator, scheduler, state
from neuroscifi.webcortex.cache import PublicCache
from neuroscifi.webcortex.services import cache_path
from neuroscifi.webcortex.types import FetchResult
from test_consolidate import T0, consolidated, open_db, task_with, two_sources
from test_orchestrator import QUESTION, build

SOURCE = "http://a.example/numpy"
ONLY, SHARED = "http://only.example/a", "http://shared.example/b"


@pytest.fixture
def db(tmp_path):
    yield from open_db(tmp_path)


def path_of(db):
    return store.database_path(db)


def read(db, task_id, *urls):
    """The task read these pages: its source rows, and the pages in the public cache."""
    with store.write(db):
        for url in urls:
            state.save_source(db, task_id, {"url": url, "canonical_url": url, "domain": url.split("/")[2],
                                            "retrieved_at": T0}, T0)
    cache = PublicCache(cache_path(path_of(db)))
    try:
        for url in urls:
            cache.put(FetchResult(url=url, final_url=url, status=200, headers={}, content_type="text/html",
                                  body=url.encode(), retrieved_at=T0))
    finally:
        cache.close()


def cached(db, url):
    cache = PublicCache(cache_path(path_of(db)))
    try:
        return cache.lookup(url) is not None
    finally:
        cache.close()


# ---- the public cache: every forget path of a task or a source (gap public_cache_outside_cli) ----------------------

def _by_voice(db):
    from neuroscifi.voice.bridge import Bridge, Principal
    owner = Principal(name="owner", owner=True, research=True, origin="voice", label="Owner console",
                      device_prefix="console:")
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0, origin="voice")
    read(db, task["id"], ONLY, SHARED)
    Bridge(lambda: T0 + 5).execute(db, owner, {}, {"action": "forget_research", "args": {"task_id": task["id"]}})


def _refresh_of_knowledge(db):
    kid = consolidated(db, [two_sources()])[1]["provisional"][0]
    read(db, knowledge.refresh(db, kid, T0 + 1)["id"], ONLY, SHARED)
    return kid


def _by_nsf_knowledge_forget(db):
    knowledge.forget(db, _refresh_of_knowledge(db), T0 + 5)


def _by_nsf_forget_knowledge(db):
    from neuroscifi.cli import main
    assert main(["forget", "knowledge", str(_refresh_of_knowledge(db)), "--db", str(path_of(db))]) == 0


def _with_a_voice_session(db):
    from neuroscifi.voice import transcripts
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0 + 1, origin="voice")
    transcripts.upsert(db, sid, "u1", speaker="neuroscifi", source="template", status="final", text="Looking.",
                       now=T0 + 1, task_id=task["id"], detail={"intent": "research"})
    read(db, task["id"], ONLY, SHARED)
    transcripts.forget_session(db, sid, now=T0 + 5)


def _by_forget_research(db):
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    read(db, task["id"], ONLY, SHARED)
    governance.forget_research(db, task["id"], T0 + 5)


def _by_forget_source(db):
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    read(db, task["id"], ONLY, SHARED)
    governance.forget_source(db, ONLY, T0 + 5)


@pytest.mark.parametrize("forget", [_by_voice, _by_nsf_knowledge_forget, _by_nsf_forget_knowledge,
                                    _with_a_voice_session, _by_forget_research, _by_forget_source])
def test_every_forget_of_a_task_or_source_drops_its_pages_from_the_public_cache(db, forget):
    """A page only the forgotten research read leaves the public cache at once, whichever way it was forgotten (by
    voice, `nsf knowledge forget`, `nsf forget knowledge`, with a voice session, `nsf forget research|source`); a page
    another task read stays."""
    kept = orchestrator.submit(db, "Where does the okapi live?", T0)
    read(db, kept["id"], SHARED)
    forget(db)
    assert not cached(db, ONLY)
    assert cached(db, SHARED)


# ---- a forgotten task's id: node sessions and the model-call ledger (gap forgotten_task_ids) ------------------------

def node_session(db, task_id):
    with store.write(db):
        db.execute("INSERT INTO autonomy_sessions(session,family,owner,acquired_at,expires_at) VALUES(?,?,?,?,?)",
                   (task_id, "family", "device", T0, T0 + 900))


def ledger_ids(db):
    with closing(sqlite3.connect(ledger_path(path_of(db)))) as ledger:
        return sorted(t for (t,) in ledger.execute("SELECT task_id FROM calls WHERE task_id IS NOT NULL"))


def call(db, task_id):
    Ledger(ledger_path(path_of(db))).record({"at": T0, "purpose": "synthesis", "status": "ok", "task_id": task_id})


def test_a_forgotten_tasks_id_leaves_its_node_session_and_the_model_call_ledger(db, tmp_path):
    """The session a node drove (named by its root task) goes with the task, live and in the restore of an archive
    taken before the forget; the ledger's calls of the task keep their numbers and lose its id."""
    doomed = consolidated(db, [two_sources()])[0]
    kept = consolidated(db, [two_sources(hosts=("c.example", "d.example"))], T0 + 1)[0]
    for task_id in (doomed, kept):
        node_session(db, task_id)
        call(db, task_id)
    call(db, None)
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 2)

    out = governance.forget_research(db, doomed, T0 + 3)
    assert out["inference_ledger"] == {"path": str(ledger_path(path_of(db))), "calls_unlinked": 1}
    assert db.execute("SELECT session FROM autonomy_sessions").fetchall() == [(kept,)]
    assert ledger_ids(db) == [kept]
    with closing(sqlite3.connect(ledger_path(path_of(db)))) as ledger:
        assert ledger.execute("SELECT count(*) FROM calls").fetchone()[0] == 3
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 4)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert copy.execute("SELECT session FROM autonomy_sessions").fetchall() == [(kept,)]


def test_a_missing_or_busy_ledger_never_fails_the_forget(db, monkeypatch):
    """No ledger file: none is created. A busy one: the forget stands, the result says the ids stay, and the next
    forget clears them (it clears every forgotten task's id)."""
    monkeypatch.setattr(governance, "LEDGER_WAIT", 0.1)
    first, second, third = (consolidated(db, [two_sources(hosts=(f"h{i}.example", f"k{i}.example"))], T0 + i)[0]
                            for i in range(3))
    out = governance.forget_research(db, first, T0 + 10)
    assert out["status"] == "forgotten" and "inference_ledger" not in out
    assert not ledger_path(path_of(db)).exists()

    for task_id in (first, second, third):
        call(db, task_id)
    with closing(sqlite3.connect(ledger_path(path_of(db)), isolation_level=None)) as other:
        other.execute("BEGIN EXCLUSIVE")
        out = governance.forget_research(db, second, T0 + 11)
        other.execute("ROLLBACK")
    assert out["status"] == "forgotten" and "stay there until the next forget" in out["inference_ledger"]["error"]
    assert db.execute("SELECT count(*) FROM web_tasks WHERE id=?", (second,)).fetchone()[0] == 0
    assert ledger_ids(db) == sorted((first, second, third))
    governance.forget_research(db, third, T0 + 12)
    assert ledger_ids(db) == []


# ---- the replay of a source forget whatever the order of later forgets (gap source_mentions_after_task_replay) -----

def snapshot(held):
    """What source, task and name forgets leave, without the times and versions a replay sets anew."""
    return {
        "tasks": held.execute("SELECT id, objective, result, checkpoint FROM web_tasks ORDER BY id").fetchall(),
        "sources": held.execute("SELECT task_id, url, title FROM web_sources ORDER BY task_id, url").fetchall(),
        "claims": held.execute("SELECT id, task_id, source_url, key, text, title FROM web_claims "
                               "ORDER BY id").fetchall(),
        # (not the event the owner's switch of research on its own logs: the live file's history after the archive)
        "events": held.execute("SELECT task_id, kind, detail FROM web_events WHERE task_id IS NOT NULL OR "
                               "json_extract(detail, '$.autonomy') IS NULL ORDER BY id").fetchall(),
        "monitors": held.execute("SELECT topic, baseline, last_task_id FROM web_monitors").fetchall(),
        "knowledge": held.execute("SELECT id, key, statement, status, supporting, contradicting, sources "
                                  "FROM web_knowledge ORDER BY id").fetchall(),
        "links": held.execute("SELECT task_id, src_kind, src, kind, dst_kind, dst, detail FROM web_claim_links "
                              "ORDER BY task_id, src_kind, src, kind, dst_kind, dst").fetchall(),
        "predictions": held.execute("SELECT knowledge_id, expectation, criteria FROM web_predictions "
                                    "ORDER BY id").fetchall(),
        "feedback": held.execute("SELECT task_id, knowledge_id, key FROM web_feedback ORDER BY id").fetchall(),
        "entities": held.execute("SELECT e.normalized, m.claim_id, m.knowledge_id FROM web_mentions m JOIN "
                                 "web_entities e ON e.id=m.entity_id ORDER BY 1, 2, 3").fetchall(),
        "voice": held.execute("SELECT utterance, text, detail, task_id FROM voice_segments ORDER BY id").fetchall(),
        "pending": held.execute("SELECT scope, question, resolution FROM pending ORDER BY id").fetchall(),
        # the owner's settings rows and who changed each web setting last (checkpoints.CARRIED_ROWS), the metrics
        # snapshots (governance.rebuild_metrics) and the answer counts with their records (beliefs.answer_prior)
        "settings": checkpoints._carried_rows(held),
        "who": {name: {k: v for k, v in json.loads(effects).items() if k in ("by", "stated")}
                for name, effects in held.execute(
                    "SELECT target_id, effects FROM deletion_log WHERE id IN (SELECT max(id) FROM deletion_log WHERE "
                    "target_kind='web_setting' GROUP BY target_id)")},
        "metrics": held.execute("SELECT kind, value FROM web_metrics ORDER BY id").fetchall(),
        "counters": held.execute("SELECT name, value FROM counters WHERE name LIKE 'epoch_answer%' "
                                 "ORDER BY name").fetchall()}


ORDERS = ["source, then the task holding its only rows", "task, then the source", "task, then the source alone",
          "two sources sharing a task", "the source after the archive", "two rewrites in a row",
          "a restore of a restore", "the name, then the task"]


@pytest.mark.parametrize("order", ORDERS)
def test_a_restored_or_rewritten_copy_equals_the_live_file_whatever_the_order_of_the_forgets(db, tmp_path, order):
    """The source is named outside its own rows (a monitor baseline, another task's report and event, another
    item's source list, a voice reply's sources). Whatever the order of the forgets (the source before the task that
    held its only rows; after it while a third task still read it, or alone; two sources the task read; the source
    forgotten after the archive was taken; a rewrite after each forget; an older archive restored from a restored
    copy; a partner's name forgotten before the research about it): the restore of an archive taken before them, and
    that archive rewritten in place where every forget is one a rewrite replays, hold exactly what the live file
    holds, and nothing names what was forgotten."""
    from neuroscifi.voice import transcripts
    holder = consolidated(db, [two_sources()])[0]
    read(db, holder, SOURCE, "http://b.example/numpy")
    other, out = consolidated(db, [two_sources(hosts=("c.example", "d.example"), key="zephyr latest version",
                                               text="Zephyr 4.2.0 is the latest release of the Zephyr compiler.")],
                              T0 + 1)
    read(db, other, "http://c.example/numpy", "http://d.example/numpy")
    if order == "task, then the source":
        read(db, task_with(db, [], T0 + 2), SOURCE)                   # a third task read it too
    kid = out["provisional"][0]
    with store.write(db):
        db.execute("UPDATE web_tasks SET result=? WHERE id=?",
                   (json.dumps({"related": [{"url": SOURCE}, {"url": "http://c.example/numpy"}]}), other))
        state.log_event(db, other, "decision", {"compared_with": SOURCE}, T0 + 2)
        listed = json.loads(db.execute("SELECT sources FROM web_knowledge WHERE id=?", (kid,)).fetchone()[0])
        db.execute("UPDATE web_knowledge SET sources=? WHERE id=?",
                   (json.dumps(listed + [{"url": SOURCE, "domain": "a.example"}]), kid))
    scheduler.monitor_add(db, "numpy releases", T0, interval=7200, authorized_by="owner",
                          baseline={"seen": [{"url": SOURCE}, {"url": "http://c.example/"}]})
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    transcripts.upsert(db, sid, "r1", speaker="neuroscifi", source="template", status="final", now=T0 + 2,
                       text="NumPy 2.3.5 is the latest release.", task_id=other,
                       detail={"intent": "research", "speech": ["NumPy 2.3.5 is the latest release."],
                               "sources": [{"n": 1, "title": "numpy", "url": SOURCE, "domain": "a.example"},
                                           {"n": 2, "title": "zephyr", "url": "http://c.example/numpy",
                                            "domain": "c.example"}]})
    named = research_about(db, ROOT, T0 + 2, hosts=("e.example", "f.example"))[0] if order.startswith("the name") \
        else None
    if named:
        teach(db, ROOT, T0 + 2)
    snapshots_of_every_kind(db, T0 + 2.5)
    path = path_of(db)
    older = checkpoints.create(db, path, tmp_path / "cps", T0 + 3)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 3.5) if order == "a restore of a restore" \
        else older
    # the owner's settings changed after the archives were taken: a restore and a rewrite carry them
    from neuroscifi.voice import config as vconfig
    from neuroscifi.webcortex import autonomy
    state.set_config(db, {"private_terms": ["Okapi Registry"], "enabled": True}, T0 + 3.6, by="owner:cli")
    vconfig.update(db, {"retain_audio": True, "audio_ttl_hours": 2})
    autonomy.disable(db, T0 + 3.7, by="owner:cli")
    forget_source = lambda url: lambda now: governance.forget_source(db, url, now)  # noqa: E731
    forget_task = lambda task: lambda now: governance.forget_research(db, task, now)  # noqa: E731
    forgets = {"source, then the task holding its only rows": [forget_source(SOURCE), forget_task(holder)],
               "two sources sharing a task": [forget_source(SOURCE), forget_source("http://b.example/numpy")],
               "the name, then the task": [lambda now: governance.forget_partner(db, ROOT, now), forget_task(named)]
               }.get(order, [forget_task(holder), forget_source(SOURCE)])
    later = None
    for n, forget in enumerate(forgets):
        if order == "the source after the archive" and n == 1:
            later = checkpoints.create(db, path, tmp_path / "cps", T0 + 4.5)
        assert forget(T0 + 4 + n)["status"] == "forgotten"
        if order == "two rewrites in a row":
            assert len(checkpoints.rewrite_stale(db, T0 + 4.2 + n)["rewritten"]) == 1
    live = snapshot(db)
    gone = [ROOT.lower(), named] if named else [SOURCE] + (
        ["http://b.example/numpy"] if order.startswith("two sources") else [])
    assert not [needle for needle in gone if needle in str(live).lower()]

    for n, taken in enumerate(a for a in (older, later) if a):
        checkpoints.restore(db, taken["id"], tmp_path / f"restored{n}.sqlite", T0 + 10)
        with closing(sqlite3.connect(tmp_path / f"restored{n}.sqlite")) as copy:
            assert snapshot(copy) == live
    if order == "a restore of a restore":
        # the newer archive restored, then the older one restored FROM that copy (its registry lists it)
        checkpoints.restore(db, archive["id"], tmp_path / "newer.sqlite", T0 + 10.2)
        with closing(store.open_existing(tmp_path / "newer.sqlite")) as first:
            checkpoints.restore(first, older["id"], tmp_path / "again.sqlite", T0 + 10.5)
        with closing(sqlite3.connect(tmp_path / "again.sqlite")) as copy:
            assert snapshot(copy) == live
    if named:
        return              # a partner's forget is not one a rewrite replays: the archive is rebuilt instead
    checkpoints.rewrite_stale(db, T0 + 11)
    assert checkpoints.verify(db, older["id"], T0 + 12)["status"] == "valid"
    checkpoints.restore(db, older["id"], tmp_path / "rewritten.sqlite", T0 + 13, apply_tombstones=False)
    with closing(sqlite3.connect(tmp_path / "rewritten.sqlite")) as copy:
        assert snapshot(copy) == live                                  # the archive itself, no replay on top


# ---- the mode statistics (gap mode_statistics) -----------------------------------------------------------------------

def run(db, path, web, objective, now):
    task = orchestrator.submit(db, objective, now, mode="fact_verification")
    services = build(db, path, web, clock=lambda: now)
    try:
        done = orchestrator.run(db, task["id"], services)
    finally:
        services.close()
    assert done["status"] == "completed", done["error"]
    return done


@pytest.fixture
def site(web):
    from test_orchestrator import serve
    return serve(web)


def test_a_forgotten_task_leaves_its_modes_statistics_live_and_restored(db, tmp_path, site):
    """The figures a mode records about itself (runs, statuses, totals: shown, never rewarded) lose a forgotten task's
    run, live and in the restore of an archive taken before the forget; for an individual that forgot no task they are
    exactly what the runs recorded, and a forget of what no run counted leaves them as they are."""
    path, name = path_of(db), "mode:fact_verification"
    first = run(db, path, site, QUESTION, T0 + 10)
    after_first = state.load_strategies(db, name)
    second = run(db, path, site, "When was the Zephyr compiler 4.2.0 released?", T0 + 20)
    both = state.load_strategies(db, name)
    usage = [first["usage"], second["usage"]]
    assert both == {"runs": 2, "completed": 2, **{f"total_{k}": sum(int(u.get(k) or 0) for u in usage)
                                                  for k in ("requests", "pages", "bytes")}}
    queued = orchestrator.submit(db, "Who maintains the Zephyr compiler?", T0 + 30, mode="fact_verification")
    assert governance.forget_research(db, queued["id"], T0 + 31)["status"] == "forgotten"
    assert state.load_strategies(db, name) == both
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 32)

    governance.forget_research(db, second["id"], T0 + 33)
    assert state.load_strategies(db, name) == after_first
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 34)
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        assert state.load_strategies(copy, name) == after_first
    governance.forget_research(db, first["id"], T0 + 35)
    assert db.execute("SELECT count(*) FROM web_strategies WHERE name=?", (name,)).fetchone()[0] == 0


# ---- a forgotten name in every copy the product made of it (H1, H2, H3, M2) ------------------------------------------

ROOT = "Zorblaxq"


def teach(db, root, now, epoch="e1"):
    """The partner is taught by the word channel (four answers, as the reviewer's scripts teach it)."""
    from neuroscifi.instance import evidence
    if db.execute("SELECT 1 FROM epochs WHERE name=?", (epoch,)).fetchone() is None:
        evidence.start_epoch(db, epoch, now)
    for i, bit in enumerate((0, 1, 0, 1)):
        evidence.observe(db, {"id": f"{epoch}-w{now:.0f}-{i}", "epoch": epoch, "channel": "word", "action": 0,
                              "bit": bit, "root": root}, now + 1 + i)


def research_about(db, root, now, hosts=("a.example", "b.example"), what="library"):
    """Research that names the root before it is taught, made by the product: claims keyed by claims.claim_key,
    consolidate.run (knowledge, feedback, claim links, checkpoint clusters), a source title, a query event and a
    prediction (its criteria copy the key). Returns (task id, knowledge id, key)."""
    from neuroscifi.webcortex import claims, predictions
    from test_consolidate import claim, cluster, reworded
    text = f"{root} 2.3.5 is the latest release of the {root} {what}."
    key = claims.claim_key(text)
    group = cluster([claim(f"http://{h}/{what}", reworded(text, n), key=key) for n, h in enumerate(hosts)])
    for c in group.claims:
        c.title = f"{root} release notes"
    tid, out = consolidated(db, [group], now, objective=f"What is the latest {root} {what} release version?")
    with store.write(db):
        state.save_source(db, tid, {"url": f"http://{hosts[0]}/{what}", "canonical_url": f"http://{hosts[0]}/{what}",
                                    "domain": hosts[0], "title": f"{root} home", "retrieved_at": now}, now)
        state.log_event(db, tid, "query", {"text": f"{root} latest {what} release"}, now)
    kid = out["provisional"][0]
    predictions.record(db, kid, f"{root} 2.3.6 follows", now + 86400, now)
    return tid, kid, key


def anywhere(held, needle):
    """(table, column) of every text value holding the needle in any case."""
    found = set()
    for (table,) in held.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall():
        cursor = held.execute(f"SELECT * FROM '{table}'")
        columns = [d[0] for d in cursor.description]
        for row in cursor:
            found |= {(table, c) for c, v in zip(columns, row) if isinstance(v, str) and needle.lower() in v.lower()}
    return found


def key_copies(held, kid):
    """Every copy of the knowledge item's subject key the product made."""
    key = held.execute("SELECT key FROM web_knowledge WHERE id=?", (kid,)).fetchone()[0]
    task = held.execute("SELECT task_id FROM web_claims WHERE key=? LIMIT 1", (key,)).fetchone()
    copies = {"claims": {k for (k,) in held.execute("SELECT DISTINCT key FROM web_claims WHERE task_id=?", task)},
              "feedback": {k for (k,) in held.execute("SELECT key FROM web_feedback WHERE knowledge_id=?", (kid,))},
              "criteria": {json.loads(c).get("key") for (c,) in held.execute(
                  "SELECT criteria FROM web_predictions WHERE knowledge_id=?", (kid,))},
              "links": {json.loads(d)["key"] for (d,) in held.execute(
                  "SELECT detail FROM web_claim_links WHERE task_id=? AND json_extract(detail,'$.key') IS NOT NULL",
                  task)},
              "checkpoint": {c["key"] for (raw,) in held.execute("SELECT checkpoint FROM web_tasks WHERE id=?", task)
                             for c in json.loads(raw).get("clusters") or []}}
    return key, copies


def test_a_forgotten_partners_name_leaves_every_copy_the_product_made_live_and_restored(db, tmp_path):
    """H1, H2: research made by the product names the partner before it is taught: the source title, the knowledge
    source list's titles, the claims' subject key (claim_key: lowercased and stemmed) and its copies in feedback,
    claim links, prediction criteria and the task checkpoint, and a voice transcript's detail. After forget_partner no
    value anywhere holds the name in any case, every copy of the key is the same relabelled key, and the restore of an
    archive taken before the forget is the same. A second item about the name, forgotten BEFORE the partner, stays
    forgotten in that restore although the partner's scrub relabelled its key in the copy."""
    from neuroscifi.voice import transcripts
    tid, kid, key = research_about(db, ROOT, T0)
    assert ROOT.lower() in key
    _, other_kid, _ = research_about(db, ROOT, T0 + 1, hosts=("c.example", "d.example"), what="codec")
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    transcripts.upsert(db, sid, "r1", speaker="neuroscifi", source="template", status="final", now=T0,
                       text=f"{ROOT} 2.3.5 is the latest.", task_id=tid,
                       detail={"intent": "research", "speech": [f"{ROOT} 2.3.5 is the latest."], "heard": ROOT,
                               "sources": [{"n": 1, "title": f"{ROOT} home", "url": "http://a.example/library",
                                            "domain": "a.example"}]})
    teach(db, ROOT, T0 + 2)
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 10)
    assert governance.forget_knowledge(db, other_kid, T0 + 11)["status"] == "forgotten"
    assert governance.forget_partner(db, ROOT, T0 + 20)["status"] == "forgotten"
    label = "partner:#" + governance.root_digest(store.birth(db)["instance_id"], ROOT)

    def check(held):
        assert anywhere(held, ROOT) == set()
        relabelled, copies = key_copies(held, kid)
        assert label in relabelled and relabelled.endswith(" #" + governance.root_digest(
            store.birth(db)["instance_id"], "key:" + key))
        assert copies == {name: {relabelled} for name in copies}
        assert held.execute("SELECT count(*) FROM web_knowledge WHERE id=?", (other_kid,)).fetchone()[0] == 0
        detail = json.loads(held.execute("SELECT detail FROM voice_segments").fetchone()[0])
        assert detail["heard"] == label and detail["sources"][0]["url"] == "http://a.example/library"
        return [held.execute(f"SELECT {c} FROM {t} ORDER BY rowid").fetchall() for t, c in (
            ("web_knowledge", "id, key, statement, sources"), ("web_claims", "id, key, text, title"),
            ("web_sources", "url, title"), ("web_tasks", "objective, checkpoint"), ("voice_segments", "detail"),
            ("web_predictions", "criteria"), ("web_feedback", "key"), ("web_claim_links", "detail"))]

    live = check(db)
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 30)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert check(copy) == live


def test_two_keys_that_differ_only_in_the_forgotten_name_stay_two_keys(db, tmp_path):
    """H1, decided: a relabelled key ends in ` #<digest of the key it was>`. A partner forgotten, taught again and
    researched again under the same subject key gives a second item with the same raw key and version 1; relabelled
    to the label alone, the second forget would collide with the first item on web_knowledge's UNIQUE(key, version)
    and fail. Each item keeps its own key, equal to its own claims' keys, live and in a restored copy."""
    _, first, key = research_about(db, ROOT, T0)
    teach(db, ROOT, T0 + 1)
    assert governance.forget_partner(db, ROOT, T0 + 5)["status"] == "forgotten"
    _, second, again = research_about(db, ROOT, T0 + 10, hosts=("c.example", "d.example"))
    assert again == key and db.execute("SELECT version FROM web_knowledge WHERE id=?", (second,)).fetchone()[0] == 1
    teach(db, ROOT, T0 + 11, epoch="e2")
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 15)
    assert governance.forget_partner(db, ROOT, T0 + 20)["status"] == "forgotten"
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 30)
    for held in (db, sqlite3.connect(tmp_path / "restored.sqlite")):
        with closing(held) if held is not db else nullcontext():
            keys = [key_copies(held, kid) for kid in (first, second)]
            assert keys[0][0] != keys[1][0] and all(copies["claims"] == {k} for k, copies in keys)
            assert anywhere(held, ROOT) == set()


def test_a_task_at_its_objectives_cap_forgets_a_short_name_live_and_restored(db, tmp_path):
    """H3: an objective near its 2000-character CHECK names a short root ("Bo") three times; its label is longer than
    the name. The forget used to fail (IntegrityError) and roll back whole; now the scrubbed objective is cut to the
    cap, live and in the restore of an archive taken before the forget, which equals the live file."""
    objective = ("x " * 985) + "about Bo and Bo and Bo"
    tid = task_with(db, [], T0, objective=objective)
    teach(db, "Bo", T0 + 1)
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 10)
    assert governance.forget_partner(db, "Bo", T0 + 20)["status"] == "forgotten"
    live = db.execute("SELECT objective FROM web_tasks WHERE id=?", (tid,)).fetchone()[0]
    assert len(live) == 2000 and "Bo" not in live.split() and live.startswith("x x")
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 30)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert copy.execute("SELECT objective FROM web_tasks WHERE id=?", (tid,)).fetchone()[0] == live


def entities(held):
    return {name: held.execute("SELECT count(*) FROM web_mentions WHERE entity_id=?", (eid,)).fetchone()[0]
            for eid, name in held.execute("SELECT id, name FROM web_entities")}


def test_a_forgotten_name_relabels_the_entities_that_contain_it_and_deletes_only_itself(db, tmp_path):
    """M2: entities made by consolidate.run. The one that IS the name ("ZORBLAXQ", in any case) goes with its
    mentions; "Zorblaxq Labs" is relabelled and keeps its mentions and its co-mention edge with "Qwertz Tool", which
    stays as it was; the same name taught, researched and forgotten again merges the new "Zorblaxq Labs" into the
    relabelled one (mentions carried, no duplicate edge). A partner named like a common word ("Python") relabels
    "Python Software Foundation" instead of deleting it with every mention across unrelated research."""
    from test_consolidate import claim, cluster

    def research(now, hosts, root=ROOT):
        texts = (f"{root} Labs maintains the Qwertz Tool for release 2.3.5 builds.",
                 f"The {root.upper()} toolkit 2.3.5 was released by the team.")
        groups = [cluster([claim(f"http://{h}/{n}", t if i == 0 else f"Reviewers confirmed that {t}", key=f"k{n}")
                           for i, h in enumerate(hosts)]) for n, t in enumerate(texts)]
        consolidated(db, groups, now)

    research(T0, ("a.example", "b.example"))
    before = entities(db)
    assert {"Zorblaxq Labs", "Qwertz Tool", "ZORBLAXQ"} <= set(before)
    teach(db, ROOT, T0 + 1)
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 5)
    assert governance.forget_partner(db, ROOT, T0 + 10)["status"] == "forgotten"
    label = "partner:#" + governance.root_digest(store.birth(db)["instance_id"], ROOT)
    after = entities(db)
    assert after == {(f"{label} Labs" if n == "Zorblaxq Labs" else n): m for n, m in before.items() if n != "ZORBLAXQ"}
    labs = db.execute("SELECT id FROM web_entities WHERE name=?", (f"{label} Labs",)).fetchone()[0]
    assert db.execute("SELECT count(*) FROM web_claim_links WHERE src_kind='entity' AND (src=? OR dst=?)",
                      (str(labs), str(labs))).fetchone()[0] >= 1
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 20)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert entities(copy) == after

    research(T0 + 30, ("c.example", "d.example"))
    teach(db, ROOT, T0 + 31, epoch="e2")
    assert governance.forget_partner(db, ROOT, T0 + 40)["status"] == "forgotten"
    merged = entities(db)
    assert merged[f"{label} Labs"] == 2 * before["Zorblaxq Labs"] and "Zorblaxq Labs" not in merged
    assert anywhere(db, ROOT) == set()
    edges = db.execute("SELECT src, dst, count(*) FROM web_claim_links WHERE src_kind='entity' AND dst_kind='entity' "
                       "GROUP BY src, dst, kind HAVING src=dst").fetchall()
    assert edges == []

    (tmp_path / "common").mkdir()
    opened = open_db(tmp_path / "common")
    common = next(opened)
    try:
        group = cluster([claim(f"http://{h}/py", t, key="kpy") for h, t in (
            ("a.example", "Python Software Foundation released Python 3.13.1 for Pythonic Labs."),
            ("b.example", "Reviewers say Python Software Foundation released Python 3.13.1 for Pythonic Labs."))])
        consolidated(common, [group], T0)
        held = entities(common)
        teach(common, "Python", T0 + 1)
        assert governance.forget_partner(common, "Python", T0 + 10)["status"] == "forgotten"
        label = "partner:#" + governance.root_digest(store.birth(common)["instance_id"], "Python")
        assert entities(common) == {(f"{label} Software Foundation" if n == "Python Software Foundation" else n): m
                                    for n, m in held.items()}
        assert "Pythonic Labs" in held
    finally:
        opened.close()


# ---- a source forgotten after the task that held its only rows (H4) -------------------------------------------------

def test_a_source_forgotten_after_the_task_holding_its_only_rows_leaves_no_mention(db, tmp_path):
    """H4: the only task that read the source is forgotten first; the source is still named in another task's report
    and event, another item's source list, a monitor's baseline and a voice reply. Forgetting it then is a forget
    ("forgotten", with its tombstone), not "absent": every mention goes, live and in the restore of an archive taken
    after the task's forget and before the source's (found there by its mentions alone). Its domain, mentioned
    nowhere any more, is "absent": nothing is written and nothing needs to be."""
    from neuroscifi.voice import transcripts
    holder = consolidated(db, [two_sources()])[0]
    read(db, holder, SOURCE)
    other, out = consolidated(db, [two_sources(hosts=("c.example", "d.example"), key="zephyr latest version",
                                               text="Zephyr 4.2.0 is the latest release of the Zephyr compiler.")],
                              T0 + 1)
    kid = out["provisional"][0]
    with store.write(db):
        db.execute("UPDATE web_tasks SET result=? WHERE id=?", (json.dumps({"related": [{"url": SOURCE}]}), other))
        state.log_event(db, other, "decision", {"compared_with": SOURCE}, T0 + 2)
        listed = json.loads(db.execute("SELECT sources FROM web_knowledge WHERE id=?", (kid,)).fetchone()[0])
        db.execute("UPDATE web_knowledge SET sources=? WHERE id=?",
                   (json.dumps(listed + [{"url": SOURCE, "domain": "a.example"}]), kid))
    scheduler.monitor_add(db, "numpy releases", T0, interval=7200, authorized_by="owner",
                          baseline={"seen": [{"url": SOURCE}]})
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    transcripts.upsert(db, sid, "r1", speaker="neuroscifi", source="template", status="final", now=T0 + 2,
                       text="NumPy 2.3.5.", task_id=other, detail={"intent": "research", "sources": [
                           {"n": 1, "title": "numpy", "url": SOURCE, "domain": "a.example"}]})
    assert governance.forget_research(db, holder, T0 + 4)["status"] == "forgotten"
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 5)
    places = (("web_tasks", "result"), ("web_events", "detail"), ("web_knowledge", "sources"),
              ("web_monitors", "baseline"), ("voice_segments", "detail"))

    def naming(held, needle):
        return [(t, c) for t, c in places
                if held.execute(f"SELECT count(*) FROM {t} WHERE instr({c}, ?)>0", (needle,)).fetchone()[0]]

    assert naming(db, SOURCE) == [(t, c) for t, c in places]
    assert governance.forget_source(db, SOURCE, T0 + 6)["status"] == "forgotten"
    assert naming(db, SOURCE) == [] and naming(db, "a.example") == []
    assert db.execute("SELECT count(*) FROM web_forgotten WHERE kind='source_url'").fetchone()[0] >= 1
    logged = db.execute("SELECT count(*) FROM deletion_log").fetchone()[0]
    assert governance.forget_source(db, "a.example", T0 + 7) == {"status": "absent", "effects": {}}
    assert db.execute("SELECT count(*) FROM deletion_log").fetchone()[0] == logged
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 10)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert naming(copy, SOURCE) == [] and snapshot(copy) == snapshot(db)


# ---- the clean-up beside the individual, retried (M1, L1, L3, L4, M3) -----------------------------------------------

def pending_cleanup(db):
    row = db.execute("SELECT value FROM meta WHERE key=?", (governance.CLEANUP_KEY,)).fetchone()
    return json.loads(row[0]) if row else None


def test_a_clean_up_a_dead_process_left_is_finished_by_the_next_forget_or_the_sweep(db, monkeypatch):
    """M1: the process dies between a forget's commit and its clean-up (clear_sidecars never runs). The forget's
    transaction recorded what is left, as digests only; the next forget of any kind (here one of a partner, which
    touches no web memory) drops the page and clears the task's call id; for the next such death the regular sweep
    does. Both leave nothing recorded, and a second run finds nothing to do."""
    tasks = []
    for n in range(2):
        task = orchestrator.submit(db, f"Who maintains the okapi registry {n}?", T0)
        read(db, task["id"], f"http://only{n}.example/a")
        call(db, task["id"])
        tasks.append(task["id"])
    with monkeypatch.context() as dying:
        dying.setattr(governance, "clear_sidecars", lambda *a, **k: {})
        assert governance.forget_research(db, tasks[0], T0 + 5)["status"] == "forgotten"
    left = pending_cleanup(db)
    assert left["ledger"] and len(left["urls"]) == 1 and "only0" not in json.dumps(left) and tasks[0] not in str(left)
    assert cached(db, "http://only0.example/a") and ledger_ids(db) == sorted(tasks)

    teach(db, "Okapiqzq", T0 + 6)
    out = governance.forget_partner(db, "Okapiqzq", T0 + 10)
    assert out["status"] == "forgotten" and out["public_cache"]["entries_removed"] == 1
    assert not cached(db, "http://only0.example/a") and ledger_ids(db) == [tasks[1]]
    assert pending_cleanup(db) is None

    with monkeypatch.context() as dying:
        dying.setattr(governance, "clear_sidecars", lambda *a, **k: {})
        governance.forget_research(db, tasks[1], T0 + 11)
    swept = governance.sweep(db, T0 + 12)
    assert swept["forget_cleanup"]["public_cache"]["entries_removed"] == 1
    assert not cached(db, "http://only1.example/a") and ledger_ids(db) == [] and pending_cleanup(db) is None
    assert "forget_cleanup" not in governance.sweep(db, T0 + 13)


def test_a_task_forgotten_while_it_runs_takes_its_later_pages_and_call_ids_with_it(db, site):
    """M1: a task forgotten while it runs keeps going until its next fenced write; what it wrote in between (the page
    it was reading, put in the public cache after the forget's clean-up, and a model call recorded with its id) goes
    when it notices: no page it read stays cached, no call keeps its id. Until its lease has run out the record says
    the ledger is to be cleared again by any later clean-up."""
    from test_orchestrator import HookFetcher, _other, one_page_at_a_time
    one_page_at_a_time(db)
    path = path_of(db)
    task = orchestrator.submit(db, QUESTION, T0, mode="fact_verification")

    def forget(n):
        if n == 1:
            _other(path, lambda o: governance.forget_research(o, task["id"], T0 + 1))
            call(db, task["id"])                               # a model call the run makes after the forget
            assert pending_cleanup(db)["ledger_until"] > T0 + 1

    services = build(db, path, site, clock=lambda: T0 + 2)
    services.fetcher = HookFetcher(services.fetcher, forget)
    try:
        done = orchestrator.run(db, task["id"], services)
    finally:
        services.close()
    assert done["status"] == "forgotten"
    from test_orchestrator import PAGES
    assert [u for u in (f"http://{h}{p}" for h, p in PAGES) if cached(db, u)] == []
    assert ledger_ids(db) == []


def test_a_reader_keeping_the_ledgers_wal_is_reported_and_the_sweep_finishes_it(db):
    """L1: a reader of the model-call ledger keeps its WAL from being truncated, so frames with the old task id stay in
    `-wal`. The forget says so (inference_ledger.wal) instead of a plain count; the record keeps the ledger to do and
    the sweep, once the reader is gone, checkpoints it: the -wal file is empty and holds no forgotten id."""
    task = consolidated(db, [two_sources()])[0]
    call(db, task)
    ledger = ledger_path(path_of(db))
    with closing(sqlite3.connect(ledger, isolation_level=None)) as reader:
        reader.execute("BEGIN")
        reader.execute("SELECT count(*) FROM calls").fetchone()
        out = governance.forget_research(db, task, T0 + 5)
        reader.execute("COMMIT")
    assert out["inference_ledger"]["calls_unlinked"] == 1 and "busy" in out["inference_ledger"]["wal"]
    assert pending_cleanup(db)["ledger"]
    wal = ledger.with_name(ledger.name + "-wal")
    assert task.encode() in wal.read_bytes()
    assert governance.sweep(db, T0 + 6)["forget_cleanup"]["inference_ledger"] == {"path": str(ledger),
                                                                                  "calls_unlinked": 0}
    assert pending_cleanup(db) is None and (not wal.exists() or task.encode() not in wal.read_bytes())


def test_a_forget_deletes_a_damaged_copy_of_the_public_cache(db):
    """L4: a damaged public cache met during a forget is set aside as `.corrupt-<stamp>` (with every page it held) and a
    fresh one made; the forget deletes that copy, and any older one, instead of keeping it indefinitely."""
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    read(db, task["id"], ONLY)
    cache = cache_path(path_of(db))
    older = cache.with_name(cache.name + ".corrupt-100")
    older.write_bytes(b"an older damaged copy holding " + ONLY.encode())
    cache.write_bytes(b"\x00garbage" * 2048)
    out = governance.forget_research(db, task["id"], T0 + 5)
    assert out["public_cache"]["corrupt_copies_removed"] >= 2
    assert sorted(p.name for p in cache.parent.glob(cache.name + ".corrupt-*")) == []


def test_every_forget_that_a_query_could_reflect_empties_the_search_daemons_log(db):
    """M3: the open-webSearch daemon's log beside the individual can hold the queries made from questions. A forget of
    research, of a source and of a partner empties it in place (the daemon keeps it open for appending); a forget
    that no query reflects (one event) leaves it."""
    from neuroscifi.instance import evidence
    from neuroscifi.webcortex.providers.openwebsearch import log_path
    log = log_path(path_of(db))
    log.parent.mkdir()

    def write(line):
        with log.open("a") as daemon:
            daemon.write(line + "\n")

    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    read(db, task["id"], ONLY)
    write("GET /search?q=okapi+registry")
    assert governance.forget_research(db, task["id"], T0 + 1)["search_log"]["bytes_removed"] > 0
    assert log.read_text() == ""
    write("GET /search?q=numpy")
    other = orchestrator.submit(db, "Who maintains the zebra registry?", T0 + 2)
    read(db, other["id"], SHARED)
    assert governance.forget_source(db, SHARED, T0 + 3)["status"] == "forgotten"
    assert log.read_text() == ""
    teach(db, "Okapiqzq", T0 + 4)
    write("GET /search?q=Okapiqzq")
    assert governance.forget_partner(db, "Okapiqzq", T0 + 10)["search_log"]["bytes_removed"] > 0
    assert log.read_text() == ""
    write("GET /search?q=kept")
    evidence.start_epoch(db, "e9", T0 + 11)
    evidence.observe(db, {"id": "lone", "epoch": "e9", "channel": "reference", "action": 0, "bit": 0,
                          "root": "std-0"}, T0 + 12)
    assert governance.forget_evidence(db, "lone", T0 + 13)["status"] == "forgotten"
    assert log.read_text() == "GET /search?q=kept\n"


# ---- the metrics snapshots (owner decision 2026-11-30 on the former gap web_metrics_snapshots) -----------------------

def metric_rows(held):
    return held.execute("SELECT kind, value FROM web_metrics ORDER BY id").fetchall()


def snapshots_of_every_kind(db, now):
    """One snapshot of each kind, written by the functions that write them."""
    from neuroscifi.webcortex import evolution
    with store.write(db):
        evolution.record_calibration(db, now)
    evolution.metrics(db, now + 1, record=True)
    evolution.update_research_policy(db, now + 2)
    evolution.model_adaptation_guard(db, {"action": "fine-tune", "changes_weights": False}, now + 3)


def test_a_forget_rebuilds_the_metrics_snapshots_that_counted_its_research(db, tmp_path):
    """A calibration point written before the research stays as it is. Of those written after it: the calibration is
    recomputed from the settled forecasts left (one point), the evolution and procedural points, whose inputs were not
    kept, are deleted, the model-adaptation decision (no research in it) stays. The forget's result says which; the
    restore of an archive taken before the forget, and that archive rewritten, end with the same points. Before the fix
    every point stayed and still counted the forgotten forecasts."""
    from neuroscifi.webcortex import evolution
    from test_evolution import undated_latest
    from test_recalibration import settle, settled_hypothesis_forecasts
    settled_hypothesis_forecasts(db, [(0.7, "confirmed"), (0.4, "error")], now=T0 - 5000)
    with store.write(db):
        evolution.record_calibration(db, T0 - 10)                     # before the research below
    early = metric_rows(db)
    doomed, out = consolidated(db, [undated_latest()])
    hid = out["held"][0]["hypothesis_id"]
    with store.write(db):
        ids = [evolution.predict(db, hid, T0 + 10 + i, deadline=T0 + 9 * 86400, probability=0.9) for i in range(4)]
        store.bump_state_version(db)
    for i, pid in enumerate(ids):
        settle(db, pid, "error", T0 + 100 + i)
    snapshots_of_every_kind(db, T0 + 200)
    assert json.loads(metric_rows(db)[-4][1])["n"] == 6                # the forgotten forecasts are counted
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 300)

    result = governance.forget_research(db, doomed, T0 + 400)
    assert result["effects"]["web_metrics"] == {"calibration": {"removed": 1, "recomputed": 1},
                                                "evolution": {"removed": 1}, "procedural": {"removed": 1}}
    live = metric_rows(db)
    assert live[:1] == early
    assert [kind for kind, _ in live] == ["calibration", "adaptation", "calibration"]
    assert json.loads(live[-1][1]) == evolution.calibration(db) and json.loads(live[-1][1])["n"] == 2
    assert evolution.research_policy(db)["snapshot_id"] is None       # the neutral policy: no update is left
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 500)
    checkpoints.rewrite_stale(db, T0 + 600)
    checkpoints.restore(db, archive["id"], tmp_path / "rewritten.sqlite", T0 + 700, apply_tombstones=False)
    for name in ("restored.sqlite", "rewritten.sqlite"):
        with closing(sqlite3.connect(tmp_path / name)) as copy:
            assert metric_rows(copy) == live


def test_an_individual_that_never_forgot_research_keeps_its_metrics_snapshots_as_they_are(db, tmp_path):
    """No forget of research: the sweep, a forget of something else and a restore leave every snapshot as written
    (ids, values and times)."""
    consolidated(db, [two_sources()])
    snapshots_of_every_kind(db, T0 + 200)
    rows = lambda held: held.execute("SELECT * FROM web_metrics ORDER BY id").fetchall()  # noqa: E731
    before = rows(db)
    governance.sweep(db, T0 + 300)
    assert governance.forget_source(db, "http://never.example/x", T0 + 301)["status"] == "absent"
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 400)
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 500)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert rows(copy) == before
    assert rows(db) == before


def test_a_snapshot_written_the_moment_its_research_was_created_is_rebuilt(db):
    """The boundary of rebuild_metrics: a snapshot written at the very time the forgotten research was created may
    count it, so it goes too (computed_at >= the creation time); one written a second before stays."""
    from neuroscifi.webcortex import evolution
    evolution.metrics(db, T0 + 49, record=True)
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0 + 50)
    evolution.metrics(db, T0 + 50, record=True)
    out = governance.forget_research(db, task["id"], T0 + 60)
    assert out["effects"]["web_metrics"] == {"evolution": {"removed": 1}}
    assert db.execute("SELECT computed_at FROM web_metrics WHERE kind='evolution'").fetchall() == [(T0 + 49,)]


# ---- a damaged clean-up record, a failing clean-up, a request's wait (review 4, HIGH 3) ----------------------------

@pytest.mark.parametrize("damage", ['{"ledger": true, "ledger_until": "soon"}', '{"urls": 5, "log": true}',
                                    '{"domains": ["x"], "unknown": 1}', "[1, 2]", "not json",
                                    '{"urls": ' + "[" * 50000 + "]" * 50000 + "}",
                                    '{"ledger": true, "ledger_until": 1%s}' % ("0" * 400),
                                    '{"ledger": true, "ledger_until": -1%s}' % ("0" * 400),
                                    '{"ledger": true, "ledger_until": 1%s.0}' % ("0" * 400),
                                    '{"ledger": true, "ledger_until": "1%s.0"}' % ("0" * 400)])
def test_a_damaged_clean_up_record_never_stops_a_forget_a_sweep_or_a_command(db, damage):
    """The record of what the files beside the individual still hold (meta forget_cleanup) is damaged: a field of the
    wrong type, an unknown one, not an object, not JSON, nested too deeply for the decoder (review 5 L3: it raised
    RecursionError from every reader), an integer too large for a float, either sign, a number literal that reads as
    infinite, or such a number as a string (review 6 M-2: the integer raised OverflowError from every reader). Its damaged parts are left out and named where the owner sees damaged settings;
    a research forget, an epoch forget, the sweep and `nsf` commands (each sweeps first) all work, the page is dropped,
    and the next write of the record leaves the damage out. Before the fix each raised after its commit, and `nsf
    birth`, `nsf web status` and the console failed."""
    from neuroscifi.cli import main
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    read(db, task["id"], ONLY)
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?)", (governance.CLEANUP_KEY, damage))
    problems = [p for p in store.setting_problems(db) if "forget_cleanup" in p]
    assert len(problems) == 1 and "damaged part" in problems[0]
    assert governance.forget_research(db, task["id"], T0 + 5)["status"] == "forgotten"
    assert not cached(db, ONLY)
    teach(db, "Okapiqzq", T0 + 6)
    assert governance.forget_epoch(db, "e1", T0 + 20)["status"] == "forgotten"
    assert "warnings" not in governance.sweep(db, T0 + 30)
    for command in (["birth"], ["web", "status"]):
        assert main([*command, "--db", str(path_of(db))]) == 0
    assert governance.cleanup_problems(db) == [] and store.setting_problems(db) == []


def test_a_failing_clean_up_never_fails_the_forget_and_is_done_by_the_sweep(db, monkeypatch):
    """Anything that goes wrong in the clean-up after a forget's commit (here: dropping the cached pages raises) is
    reported in the forget's result and leaves the record; the forget has happened. The sweep does it later."""
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    read(db, task["id"], ONLY)

    def broken(*args, **kwargs):
        raise RuntimeError("a fault in the clean-up")
    with monkeypatch.context() as failing:
        failing.setattr(governance, "_drop_cached", broken)
        out = governance.forget_research(db, task["id"], T0 + 5)
        assert out["status"] == "forgotten" and "RuntimeError" in out["cleanup_error"]
        assert "cleanup_error" in governance.sweep(db, T0 + 6)["forget_cleanup"]
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0 and pending_cleanup(db)["urls"]
    assert cached(db, ONLY)
    governance.sweep(db, T0 + 7)
    assert not cached(db, ONLY) and pending_cleanup(db) is None


def test_a_command_waits_only_briefly_on_a_busy_file_beside_the_individual(db, monkeypatch):
    """Every `nsf` command and console request sweeps first, which finishes a pending clean-up (here one a process
    that died after its forget left): with the public cache and the model-call ledger both locked by other writers, a
    command waits SHORT_WAIT on each (before the fix 30 s on the cache and 5 s on the ledger), and what it could not do
    stays for the forget command and `nsf sweep`."""
    import time
    from neuroscifi.cli import main
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    read(db, task["id"], ONLY)
    call(db, task["id"])
    with monkeypatch.context() as dying:
        dying.setattr(governance, "clear_sidecars", lambda *a, **k: {})
        governance.forget_research(db, task["id"], T0 + 5)
    with closing(sqlite3.connect(cache_path(path_of(db)), isolation_level=None)) as cache, \
            closing(sqlite3.connect(ledger_path(path_of(db)), isolation_level=None)) as ledger:
        cache.execute("BEGIN EXCLUSIVE")
        ledger.execute("BEGIN EXCLUSIVE")
        try:
            started = time.monotonic()
            assert main(["birth", "--db", str(path_of(db))]) == 0
            assert time.monotonic() - started < 3.0
        finally:
            cache.execute("ROLLBACK")
            ledger.execute("ROLLBACK")
    assert pending_cleanup(db)["urls"] and cached(db, ONLY)
    assert "public_cache" in governance.sweep(db, T0 + 10)["forget_cleanup"]
    assert not cached(db, ONLY) and pending_cleanup(db) is None


def test_a_task_forgotten_while_it_runs_keeps_the_ledger_to_clear_until_its_lease_ends(db):
    """A running task (leased by a worker) is forgotten: until its lease could have run out the record keeps the
    ledger to clear, so a model call the run still makes loses the task's id at the next clean-up; after the lease the
    record lets go."""
    from neuroscifi.webcortex import scheduler
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)
    assert scheduler.claim_next(db, "worker-1", T0 + 1)[0] == task["id"]
    governance.forget_research(db, task["id"], T0 + 2)
    call(db, task["id"])                                  # the run's next model call, after the forget
    governance.sweep(db, T0 + 3)
    assert ledger_ids(db) == [] and pending_cleanup(db)["ledger"]
    call(db, task["id"])
    governance.sweep(db, T0 + 2 + orchestrator.LEASE_SECONDS + 1)
    assert ledger_ids(db) == [] and pending_cleanup(db) is None


# ---- a forgotten name in the files beside the individual (review 4, MEDIUM 5, P1) ----------------------------------

def test_a_forgotten_partners_name_takes_the_cached_pages_naming_it(db, web, monkeypatch):
    """Pages fetched by the product's own fetcher into the public cache: one names the partner (taught after it was
    read), one does not. Forgetting the partner drops the one naming it (body and URL row; no byte of the name stays in
    the file) and keeps the other. A process that dies before the clean-up leaves the pages' digests recorded: the
    sweep drops them."""
    for host, text in (("named.example", f"{ROOT} 2.3.5 is the latest release of the library."),
                       ("plain.example", "Nothing personal is written on this page."),
                       ("again.example", f"The {ROOT.upper()} toolkit was released.")):
        web.add(host, "/p", f"<html><body><article><p>{text}</p></article></body></html>")
    services = build(db, path_of(db), web, clock=lambda: T0)
    try:
        for host in ("named.example", "plain.example", "again.example"):
            assert services.fetcher.fetch(f"http://{host}/p").status == 200
    finally:
        services.close()
    assert all(cached(db, f"http://{h}/p") for h in ("named.example", "plain.example", "again.example"))
    teach(db, ROOT, T0 + 1)
    with monkeypatch.context() as dying:
        dying.setattr(governance, "clear_sidecars", lambda *a, **k: {})
        assert governance.forget_partner(db, ROOT, T0 + 10)["status"] == "forgotten"
    assert len(pending_cleanup(db)["urls"]) == 2 and ROOT not in json.dumps(pending_cleanup(db))
    governance.sweep(db, T0 + 11)
    assert not cached(db, "http://named.example/p") and not cached(db, "http://again.example/p")
    assert cached(db, "http://plain.example/p") and pending_cleanup(db) is None
    raw = cache_path(path_of(db)).read_bytes()
    assert ROOT.encode() not in raw and ROOT.upper().encode() not in raw


@pytest.mark.parametrize("how", ["epoch", "events", "expiry"])
def test_a_name_forgotten_with_its_epoch_its_events_or_by_expiry_leaves_the_search_log_and_the_cache(db, web, how):
    """The partner's last evidence goes by a forget of its epoch, of each of its events, or by the sweep's expiry
    (consolidation off): the search daemon's log, which may hold a query made with the name, is emptied, and a cached
    page naming it is dropped, as forget_partner does. Before the fix only forget_partner and forget_camera did."""
    from neuroscifi.webcortex.providers.openwebsearch import log_path
    web.add("named.example", "/p", f"<html><body><article><p>{ROOT} 2.3.5 was released.</p></article></body></html>")
    services = build(db, path_of(db), web, clock=lambda: T0)
    try:
        services.fetcher.fetch("http://named.example/p")
    finally:
        services.close()
    log = log_path(path_of(db))
    log.parent.mkdir()
    log.write_text(f"GET /search?q={ROOT}+latest+release\n")
    if how == "expiry":
        store.set_config(db, {"consolidation": False}, T0)
    teach(db, ROOT, T0 + 1)
    if how == "epoch":
        out = governance.forget_epoch(db, "e1", T0 + 10)
    elif how == "events":
        for (event,) in db.execute("SELECT id FROM evidence WHERE root=?", (ROOT,)).fetchall():
            out = governance.forget_evidence(db, event, T0 + 10)
    else:
        out = {"effects": {"roots_forgotten": governance.sweep(db, T0 + 30 * 86400)["expired"] and 1}}
    assert out["effects"]["roots_forgotten"] == 1
    assert log.read_text() == "" and not cached(db, "http://named.example/p") and pending_cleanup(db) is None


# ---- what a copy holds of the live file's settings and clean-up (review 4, MEDIUM 4 and 6) -------------------------

def web_row(held):
    return held.execute("SELECT value FROM meta WHERE key='webcortex'").fetchone()[0]


def test_a_damaged_live_settings_row_is_carried_field_by_field_never_looser(db, tmp_path):
    """The live web settings row is truncated (a damaged disk, a bad edit): the live instance reads every setting as its
    cautious value (web access off, no private term). A restore and the rewrite a research forget triggers give the copy
    a row never looser than that: every switch off, the archive's private terms and denied domains kept, the
    setting named in plain words; the rewrite gives the same row. A sound live row is carried as before. Before review
    5 the copy kept the archive's whole row, web access and research on its own on included (H3)."""
    state.set_config(db, {"private_terms": ["Okapi Registry"], "deny_domains": ["evil.example"], "autonomous": True},
                     T0, by="owner:cli")
    task = consolidated(db, [two_sources()])[0]
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 5)
    with store.write(db):
        db.execute("UPDATE meta SET value=? WHERE key='webcortex'", ('{"enabled": true, "private_terms": "Okapi',))
    out = checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 6)
    assert out["settings_rows_carried"]["webcortex"] == "merged"
    assert [w for w in out["settings_warnings"] if "web settings" in w and "cannot be read at all" in w and
            "every switch is off" in w and "private_terms" in w]
    governance.forget_research(db, task, T0 + 7)
    rewritten = checkpoints.rewrite_stale(db, T0 + 8)["rewritten"]
    assert len(rewritten) == 1 and rewritten[0]["removed"]["settings_rows_carried"]["webcortex"] == "merged"
    checkpoints.restore(db, archive["id"], tmp_path / "rewritten.sqlite", T0 + 9, apply_tombstones=False)
    rows = []
    for name in ("restored.sqlite", "rewritten.sqlite"):
        with closing(store.connect(tmp_path / name)) as copy:
            cfg = state.get_config(copy)
            assert not (cfg.enabled or cfg.autonomous or cfg.pocket_research or cfg.browser_rendering)
            assert cfg.private_terms == ["Okapi Registry"] and cfg.deny_domains == ["evil.example"]
            assert state.setting_problems(copy) == []
            rows.append(web_row(copy))
    assert rows[0] == rows[1]
    state.set_config(db, {"private_terms": ["Okapi Registry", "Zebra Club"]}, T0 + 10, by="owner:cli")
    checkpoints.restore(db, archive["id"], tmp_path / "sound.sqlite", T0 + 11)
    with closing(store.connect(tmp_path / "sound.sqlite")) as copy:
        assert state.get_config(copy).private_terms == ["Okapi Registry", "Zebra Club"]
        assert web_row(copy) == web_row(db)


def test_a_settings_row_the_live_file_does_not_hold_leaves_the_copy(db, tmp_path):
    """A carried row (the feeds) the archive holds and the live file does not is removed from the copy: the copy has
    the live file's settings, not more."""
    state.set_feeds(db, ["https://feeds.example.org/news.xml"], T0)
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 1)
    with store.write(db):
        db.execute("DELETE FROM meta WHERE key=?", (state.FEEDS_KEY,))
    out = checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 2)
    assert out["settings_rows_carried"][state.FEEDS_KEY] == "removed"
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        assert state.get_feeds(copy) == []


def test_a_restored_or_rewritten_copy_holds_no_pending_clean_up(db, tmp_path, monkeypatch):
    """An archive written while a clean-up was pending, before review 5 left the record out of new archives (L4),
    holds its record (salted digests of a forgotten task's URLs, with the salt in the same file). The restore of it
    and its rewrite leave the record out: it belongs to the live file's own files."""
    tasks = [orchestrator.submit(db, f"Who maintains the okapi registry {n}?", T0)["id"] for n in range(2)]
    read(db, tasks[0], ONLY)
    with monkeypatch.context() as dying:
        dying.setattr(governance, "clear_sidecars", lambda *a, **k: {})
        governance.forget_research(db, tasks[0], T0 + 5)
    with monkeypatch.context() as older:
        older.setattr(checkpoints, "_without_cleanup", lambda snapshot: None)
        archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 6)
    governance.forget_research(db, tasks[1], T0 + 7)
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 8)
    checkpoints.rewrite_stale(db, T0 + 9)
    checkpoints.restore(db, archive["id"], tmp_path / "rewritten.sqlite", T0 + 10, apply_tombstones=False)
    for name in ("restored.sqlite", "rewritten.sqlite"):
        with closing(sqlite3.connect(tmp_path / name)) as copy:
            assert copy.execute("SELECT 1 FROM meta WHERE key=?", (governance.CLEANUP_KEY,)).fetchone() is None


def test_an_entity_holding_the_name_in_another_case_is_relabelled(db, tmp_path):
    """Entities are compared casefolded. The partner was taught as "Anna von BERG"; research names "Anna von Berg Labs",
    a spelling none of the prose scrub's forms of the name is (as taught, capitalised, title case, capitals). The
    entity is relabelled all the same and keeps its mentions, live and restored."""
    from test_consolidate import claim, cluster
    root, text = "Anna von BERG", "Anna von Berg Labs maintains the Qwertz Tool for release 2.3.5 builds."
    consolidated(db, [cluster([claim(f"http://{h}/x", t, key="kx") for h, t in (
        ("a.example", text), ("b.example", f"Reviewers confirmed that {text}"))])], T0)
    before = entities(db)
    assert "Anna von Berg Labs" in before
    teach(db, root, T0 + 1)
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 2)
    governance.forget_partner(db, root, T0 + 10)
    label = "partner:#" + governance.root_digest(store.birth(db)["instance_id"], root)
    assert entities(db)[f"{label} Labs"] == before["Anna von Berg Labs"] and "Anna von Berg Labs" not in entities(db)
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 20)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert entities(copy) == entities(db)


# ---- review 5 H3: every carried settings row, damaged every way, in a restore and in a rewrite ----------------------

_MODEL_ROWS = ({"base_url": "http://10.0.0.5:8811/v1", "remote_allowed": True, "remote_private_memory": True,
                "tools": True, "max_retries": 5},
               {"base_url": "http://127.0.0.1:8811/v1", "remote_allowed": False, "tools": False, "max_retries": 1},
               ("connect_timeout", "x"))
# key: (the archive's value, looser; the live value, what the owner has now; one field made bad, or None for a row
# with no fields of its own)
CARRIED = {
    "webcortex": ({"enabled": True, "autonomous": True, "pocket_research": True, "min_domain_interval": 0.0,
                   "private_terms": ["Okapi Registry"], "deny_domains": ["evil.example"], "daily_renders": 40},
                  {"enabled": False, "autonomous": False, "pocket_research": False, "min_domain_interval": 2.0,
                   "private_terms": ["Okapi Registry", "Mydaughter Qzq"],
                   "deny_domains": ["evil.example", "worse.example"], "daily_renders": 5},
                  ("min_domain_interval", "slow")),
    "webcortex.autonomy": ({"autonomous_daily": {"searches": 50, "pages": 100, "seconds": 3600.0, "spend_usd": 2.0,
                                                 "concurrent": 4}, "min_gain": 0.01, "record": {"enabled_by": "x"}},
                           {"autonomous_daily": {"searches": 5, "pages": 10, "seconds": 600.0, "spend_usd": 0.5,
                                                 "concurrent": 1}, "min_gain": 0.2, "record": {"disabled_by": "y"}},
                           ("cooldown", "x")),
    "webcortex.feeds": (["https://feed.example/rss", "https://more.example/rss"], ["https://feed.example/rss"], None),
    "voice": ({"retain_audio": True, "audio_ttl_hours": 100, "consent": {"console:dev1": T0}, "personaplex": True},
              {"retain_audio": False, "audio_ttl_hours": 2, "consent": {}, "personaplex": False}, ("speed", "fast")),
    "voice_pref:pocket:abcd1234": ({"speed": 0.9, "mode": "text_only"}, {"speed": 1.5, "mode": "voice_text"},
                                   ("mode", "loud")),
    "inference": _MODEL_ROWS, "inference:embed": _MODEL_ROWS, "inference:rerank": _MODEL_ROWS,
    "inference:vision": _MODEL_ROWS,
    "semantic": ({"enabled": True, "candidates": 50}, {"enabled": False, "candidates": 5}, ("candidates", "x")),
    "semantic_setup": ({"settings": {"enabled": True}, "embed": None, "rerank": None},
                       {"settings": {"enabled": False}, "embed": None, "rerank": None}, None),
}
DAMAGES = ("truncated JSON", "wrong type", "valid JSON of the wrong shape", "one bad field")


def damaged(key, live, how):
    text = json.dumps(live, sort_keys=True)
    if how == "truncated JSON":
        return text[:len(text) // 2]
    if how == "wrong type":
        return '"just a string"'
    if how == "valid JSON of the wrong shape":
        return '{"url": "https://x.example/rss"}' if key == "webcortex.feeds" else "[1, 2]"
    if key == "webcortex.feeds":
        return json.dumps([1, *live])
    name, bad = CARRIED[key][2]
    return json.dumps(live | {name: bad}, sort_keys=True)


def reading(db, key):
    """What the product reads from a row (its own reader; one that fails on the damage reads as not configured)."""
    from neuroscifi import setup_cli
    from neuroscifi.inference import config as iconfig
    from neuroscifi.voice import config as vconfig
    from neuroscifi.webcortex import autonomy, semantic
    readers = {"webcortex": lambda: state.get_config(db).to_json(), "webcortex.autonomy": lambda: autonomy.policy(db),
               "webcortex.feeds": lambda: state.get_feeds(db), "voice": lambda: vconfig.get(db),
               "voice_pref:pocket:abcd1234": lambda: vconfig.effective(db, "pocket:abcd1234", owner=False),
               "semantic": lambda: semantic.get_config(db).to_json(),
               "semantic_setup": lambda: setup_cli._memory_written(db)}
    fallback = {"webcortex.autonomy": lambda: autonomy.DEFAULTS | {"record": {}},
                "semantic": lambda: semantic.SemanticConfig().to_json()}
    if key.startswith("inference"):
        readers[key] = lambda: iconfig.get_config(db, key.partition(":")[2] or "chat").to_json()
        fallback[key] = lambda: iconfig.InferenceConfig().to_json()
    try:
        return readers[key]()
    except (ValueError, TypeError, AttributeError):
        return fallback[key]()


def never_looser(key, copy, live, archive):
    """The copy's reading is never looser than the live reading (checkpoints.RowRule's table, checked by hand)."""
    if key == "webcortex":
        for switch in ("enabled", "autonomous", "pocket_research", "browser_rendering", "news_rendering"):
            assert live[switch] or not copy[switch], switch
        for protection in ("private_terms", "deny_domains"):
            assert set(copy[protection]) >= set(live[protection]) | set(archive[protection]), protection
        assert copy["min_domain_interval"] >= live["min_domain_interval"]
        assert copy["daily_renders"] <= live["daily_renders"]
    elif key == "webcortex.autonomy":
        assert all(copy["autonomous_daily"][k] <= live["autonomous_daily"][k] for k in live["autonomous_daily"])
        from neuroscifi.webcortex import autonomy       # a damaged field the product reads as it stands: its default
        floors = {k: live[k] if isinstance(live[k], (int, float)) else autonomy.DEFAULTS[k] for k in ("min_gain",
                                                                                                 "cooldown")}
        assert copy["min_gain"] >= floors["min_gain"] and copy["cooldown"] >= floors["cooldown"]
    elif key == "webcortex.feeds":
        assert set(copy) <= set(live)
    elif key == "voice":
        assert (live["retain_audio"] or not copy["retain_audio"]) and (live["personaplex"] or not copy["personaplex"])
        assert copy["audio_ttl_hours"] <= live["audio_ttl_hours"] and set(copy["consent"]) <= set(live["consent"])
    elif key.startswith("voice_pref:"):
        assert copy == live
    elif key.startswith("inference"):
        for switch in ("remote_allowed", "remote_private_memory", "tools"):
            assert live[switch] or not copy[switch], switch
        assert copy["base_url"] in (live["base_url"], "")
    elif key == "semantic":
        assert live["enabled"] or not copy["enabled"]
    else:
        assert copy is None or copy == live


@pytest.fixture
def setup_run(tmp_path, monkeypatch, capsys):
    """`nsf setup --core` on a file, as tests/test_setup_files.py runs it (nothing started, no network, the TLS and
    config folders in tmp_path); returns its JSON report."""
    import socket
    from neuroscifi.cli import main
    from neuroscifi.pocket import tls
    for name, sub in (("NSF_SEARCH_KEY_DIR", "search"), ("XDG_CONFIG_HOME", "config"), ("XDG_DATA_HOME", "data"),
                      ("XDG_STATE_HOME", "state"), ("NSF_INFERENCE_KEY_FILE", "no-inference-key")):
        monkeypatch.setenv(name, str(tmp_path / sub))
    monkeypatch.delenv("NSF_DB", raising=False)
    monkeypatch.setattr(tls, "DEFAULT_CA_DIR", tmp_path / "ca")
    monkeypatch.setattr(tls, "lan_addresses", lambda: ["192.0.2.10"])
    monkeypatch.setattr(socket, "gethostname", lambda: "spark")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        closed = f"http://127.0.0.1:{probe.getsockname()[1]}/v1"

    def run(path, *extra):
        capsys.readouterr()
        # 3: set up, but a part needs attention (review 7 M3: a settings row that cannot be read is left alone)
        assert main(["setup", "--core", "--db", str(path), "--model-url", closed, "--json", *extra]) in (0, 3)
        return json.loads(capsys.readouterr().out)
    return run


def copied(path, dest):
    """A byte-for-byte copy of an individual (SQLite's backup), to run a command on without changing the original."""
    with closing(sqlite3.connect(path)) as source, closing(sqlite3.connect(dest)) as target:
        source.backup(target)
    return dest


def web_step(report):
    return next(s for s in report["steps"] if s["step"] == "web")


@pytest.mark.parametrize("key, how", [(key, how) for key, spec in CARRIED.items() for how in DAMAGES
                                      if how != "one bad field" or spec[2] is not None or key == "webcortex.feeds"])
def test_every_carried_row_damaged_any_way_gives_a_copy_never_looser(db, tmp_path, key, how, setup_run):
    """H3: the archive holds a looser row (web access, research on its own, kept audio, a remote model on; shorter
    protection lists; higher budgets); the owner has since made it tighter, and then the live row is damaged
    (truncated, of the wrong type, of the wrong shape, or one bad field). The restore and the rewritten archive both
    read never looser than the live instance reads, keep the archive's protections, hold a row its own module accepts
    (`nsf web status` works on them), are equal, and the result names the setting (and the field) in plain words.
    Review 6 M-1: `nsf setup` then run on each copy leaves it never looser than the same `nsf setup` leaves the live
    file, and `nsf setup --dry-run` on the copy says beforehand whether it turns web access on."""
    from neuroscifi.cli import main
    archive_value, live_value, field = CARRIED[key]      # (setup's memory record has no field of its own to damage)
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)["id"]
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, json.dumps(archive_value, sort_keys=True)))
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 5)
    with store.write(db):
        db.execute("UPDATE meta SET value=? WHERE key=?", (damaged(key, live_value, how), key))
    live = reading(db, key)
    out = checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 6)
    governance.forget_research(db, task, T0 + 7)
    rewritten = checkpoints.rewrite_stale(db, T0 + 8)["rewritten"]
    checkpoints.restore(db, archive["id"], tmp_path / "rewritten.sqlite", T0 + 9, apply_tombstones=False)
    words = checkpoints._ROW_WORDS.get(key, "voice preferences of pocket:abcd1234")
    for result in (out, rewritten[0]["removed"]):
        said = [w for w in result["settings_warnings"] if words in w]
        assert said and (how != "one bad field" or field is None or field[0] in said[0]), result["settings_warnings"]
    rows = []
    for name in ("restored.sqlite", "rewritten.sqlite"):
        with closing(store.connect(tmp_path / name)) as copy:
            never_looser(key, reading(copy, key), live, archive_value)
            row = copy.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
            assert row is None or checkpoints._sound_row(key, row[0]), row
            rows.append(row)
        if key.startswith("webcortex"):
            assert main(["web", "status", "--db", str(tmp_path / name)]) == 0
    assert rows[0] == rows[1]
    live_after = copied(path_of(db), tmp_path / "live-setup.sqlite")
    setup_run(live_after)
    with closing(store.connect(live_after)) as after:
        live = reading(after, key)
    for name in ("restored.sqlite", "rewritten.sqlite"):
        planned = web_step(setup_run(tmp_path / name, "--dry-run"))
        setup_run(tmp_path / name)
        with closing(store.connect(tmp_path / name)) as copy:
            never_looser(key, reading(copy, key), live, archive_value)
            on = state.get_config(copy).enabled         # what the dry run said beforehand is what setup did
            assert on if planned["status"] == "would do" else (on or planned.get("enabled") is False), planned
            assert not on or planned.get("enabled") is not False, planned


# ---- review 5 L4, L5, L6: the clean-up record in a new archive, beyond the lease, and a concurrent forget -------------

def test_an_archive_written_while_a_clean_up_is_pending_holds_no_record(db, tmp_path, monkeypatch):
    """L4: a process died between a forget's commit and its clean-up, so the record (salted digests of the forgotten
    task's URLs) is pending in the live file when an archive is written. The archive holds no record and no byte of it;
    the live file keeps it for its own clean-up."""
    from neuroscifi import archive as nsfa
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)["id"]
    read(db, task, ONLY)
    with monkeypatch.context() as dying:
        dying.setattr(governance, "clear_sidecars", lambda *a, **k: {})
        governance.forget_research(db, task, T0 + 5)
    record = pending_cleanup(db)
    assert record["urls"]
    made = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 6)
    nsfa.convert("unpack", Path(made["path"]), tmp_path / "unpacked.sqlite")
    raw = (tmp_path / "unpacked.sqlite").read_bytes()
    assert not any(digest.encode() in raw for digest in record["urls"]) and b"forget_cleanup" not in raw
    with closing(sqlite3.connect(tmp_path / "unpacked.sqlite")) as unpacked:
        assert unpacked.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
    assert pending_cleanup(db) == record


def test_a_clean_up_record_beyond_the_lease_is_capped(db):
    """L5: a record whose ledger time lies beyond any lease (1e308, a hand edit) is read as one lease from now: the
    next sweep caps it, and a sweep after that lease removes it, instead of clearing the ledger on every sweep for
    ever."""
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?)", (governance.CLEANUP_KEY,
                                                               '{"ledger": true, "ledger_until": 1e308}'))
    governance.sweep(db, T0)
    assert pending_cleanup(db)["ledger_until"] == T0 + orchestrator.LEASE_SECONDS
    governance.sweep(db, T0 + orchestrator.LEASE_SECONDS + 1)
    assert pending_cleanup(db) is None


def test_a_forget_between_a_clean_ups_read_and_settle_keeps_its_flags(db, monkeypatch):
    """L6: a clean-up reads the record, empties the search log, and before it settles a second forget (another
    connection) records that the log must be emptied again. The settle sees that the record changed since it was read
    and removes nothing: the second forget's flag stays for the next clean-up. Before the fix the settle removed the
    flag it had seen done, and the second forget's lost it."""
    first, second = (orchestrator.submit(db, f"Who maintains the okapi registry {n}?", T0)["id"] for n in range(2))
    with monkeypatch.context() as dying:
        dying.setattr(governance, "clear_sidecars", lambda *a, **k: {})
        governance.forget_research(db, first, T0 + 5)
    assert pending_cleanup(db)["log"]
    real = governance._empty_search_log

    def emptied_meanwhile(path):
        out = real(path)
        with closing(store.connect(path_of(db))) as other, store.write(other):
            governance.schedule_cleanup(other, T0 + 6, None, log=True)
        return out
    monkeypatch.setattr(governance, "_empty_search_log", emptied_meanwhile)
    governance.clear_sidecars(db, now=T0 + 6)
    assert pending_cleanup(db)["log"]
    monkeypatch.setattr(governance, "_empty_search_log", real)
    governance.clear_sidecars(db, now=T0 + 7)
    assert pending_cleanup(db) is None
    assert second


@pytest.mark.parametrize("shape", ["a single string", "a map of the terms"])
def test_a_damaged_protection_closes_web_access_in_the_copy_as_it_does_live(db, tmp_path, setup_run, shape):
    """H3: web access is on (setup turned it on), and the live list of private terms is damaged (a single string, or
    a map, where a list belongs): the live instance reads web access off until the list is set again
    (webcortex.config.FAILS_CLOSED). The copy reads it off too, and holds the terms that can still be read together
    with the archive's, in a sound row. Review 6 M-1: `nsf setup` on the live file leaves web access off and says
    why; on the copy it keeps it off too (the copy's log says the restore turned it off because of the damage), its
    dry run says so beforehand, and its words name the damaged setting instead of "as you chose"."""
    state.set_config(db, {"enabled": True, "private_terms": ["Okapi Registry"]}, T0, by="owner:setup")
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 1)
    damaged_terms = "Mydaughter Qzq" if shape == "a single string" else {"0": "Mydaughter Qzq"}
    row = json.loads(web_row(db)) | {"private_terms": damaged_terms}
    with store.write(db):
        db.execute("UPDATE meta SET value=? WHERE key='webcortex'", (json.dumps(row),))
    assert json.loads(web_row(db))["enabled"] is True and state.get_config(db).enabled is False
    out = checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 2)
    assert [w for w in out["settings_warnings"] if "private_terms (private terms)" in w and "enabled is off" in w]
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        cfg = state.get_config(copy)
        assert cfg.enabled is False and cfg.private_terms == ["Mydaughter Qzq", "Okapi Registry"]
        assert state.setting_problems(copy) == []
    live = web_step(setup_run(copied(path_of(db), tmp_path / "live-setup.sqlite")))
    assert live["status"] == "skipped" and "private_terms is damaged" in live["detail"], live
    planned = web_step(setup_run(tmp_path / "restored.sqlite", "--dry-run"))
    done = web_step(setup_run(tmp_path / "restored.sqlite"))
    for step in (planned, done):
        assert step["enabled"] is False and "as you chose" not in step["detail"], step
        assert "private_terms was damaged" in step["detail"] and "restore turned it off" in step["detail"], step
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        assert state.get_config(copy).enabled is False


# ---- review 6 M-2: a damaged live settings row never stops a forget, a sweep, a restore or a command -----------------

BIG = "1" + "0" * 400
DAMAGED_LIVE = {
    "web: an interval of 400 digits": ("webcortex", lambda row: row[:-1] + ', "min_domain_interval": %s}' % BIG),
    "autonomy: a bar of 400 digits": ("webcortex.autonomy", lambda row: '{"min_gain": %s}' % BIG),
    "autonomy: a pause of -400 digits": ("webcortex.autonomy", lambda row: '{"cooldown": -%s}' % BIG),
    "autonomy: a pause that reads as infinite": ("webcortex.autonomy", lambda row: '{"idle_interval": %s.0}' % BIG),
    "autonomy: null": ("webcortex.autonomy", lambda row: "null"),
    "autonomy: a list": ("webcortex.autonomy", lambda row: "[]"),
    "autonomy: a string": ("webcortex.autonomy", lambda row: '"x"'),
    "autonomy: a budget that is a number": ("webcortex.autonomy", lambda row: '{"autonomous_daily": 5}'),
    "voice: a lifetime of 400 digits": ("voice", lambda row: '{"audio_ttl_hours": %s}' % BIG),
    "model: a timeout of 400 digits": ("inference", lambda row: '{"base_url": "http://127.0.0.1:1/v1", '
                                                                '"connect_timeout": %s}' % BIG),
    "memory: a floor of 400 digits": ("semantic", lambda row: '{"pair_floor": %s}' % BIG),
}


@pytest.mark.parametrize("case", DAMAGED_LIVE)
def test_a_damaged_live_row_never_stops_a_forget_a_sweep_a_restore_or_a_command(db, tmp_path, case):
    """Review 6 M-2: a damaged value in a live settings row (an integer too large for a float, either sign, a number
    that reads as infinite; a research-on-its-own row that is not an object, or a budget that is not a map) is read as
    its cautious value and named: a research forget, the rewrite of the archive it made stale, a restore, `nsf sweep`,
    `nsf web status` (which names a damaged research-on-its-own value), `nsf forget research` and `nsf checkpoint
    list` all work. Before the fix the forget committed and then the command exited 2, leaving the archive stale with
    the forgotten research in it, and the research-on-its-own reader raised."""
    import contextlib
    import io
    from neuroscifi.cli import main
    from neuroscifi.webcortex import autonomy
    key, damage = DAMAGED_LIVE[case]
    first, second = (consolidated(db, [two_sources(hosts=hosts)])[0] for hosts in (("a.example", "b.example"),
                                                                                    ("c.example", "d.example")))
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 1)
    row = db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (key, damage(row[0] if row else "{}")))
    assert governance.forget_research(db, first, T0 + 2)["status"] == "forgotten"
    done = checkpoints.after_forget(db, T0 + 3)
    assert done["checkpoints_stale"] == [] and "checkpoints_not_rewritten" not in done, done
    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 4)
    if key == "webcortex.autonomy":
        policy = autonomy.policy(db)
        # never looser than the build before read it (review 7 L1): a bar of 400 digits reads as infinite
        assert policy["min_gain"] >= autonomy.DEFAULTS["min_gain"] and policy["autonomous_daily"]["searches"] <= 20
        assert policy["cooldown"] >= autonomy.DEFAULTS["cooldown"] or case == "autonomy: a pause of -400 digits"
        assert not autonomy.enabled(db)
    for argv in (["sweep"], ["web", "status"], ["forget", "research", second], ["checkpoint", "list"]):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert main([*argv, "--db", str(path_of(db))]) == 0, argv
        if argv == ["web", "status"] and key == "webcortex.autonomy":
            assert "research on its own" in json.dumps(json.loads(out.getvalue()).get("problems")), out.getvalue()


FUZZ_VALUES = ("x", None, "false", "true", 1e308, -1, float("nan"), float("inf"), float("-inf"), [[1, {"a": [None]}]],
               [], {}, {"z": "q"}, 10 ** 30, 10 ** 400, -(10 ** 400), True, 0, ["Okapi", 5, "Mydaughter Qzq", None],
               "Mydaughter Qzq")


def _looser(kind, copy, live):
    """Whether the copy's reading of one field is looser than the live reading (None: not comparable)."""
    def number(v):
        return isinstance(v, (int, float)) and not isinstance(v, bool)
    if copy == live or kind == checkpoints.EXACT:
        return False
    if kind == checkpoints.SWITCH:
        return bool(copy) and not bool(live)
    if kind == checkpoints.PROTECTION:
        return bool(set(x for x in live if isinstance(x, str)) - set(x for x in copy if isinstance(x, str)))
    if isinstance(live, dict) and isinstance(copy, dict):
        return any(_looser(kind, copy.get(k), live.get(k)) for k in set(copy) | set(live)
                   if number(copy.get(k)) or number(live.get(k)))
    if isinstance(live, list) and isinstance(copy, list):
        return kind == checkpoints.BUDGET and bool(set(map(str, copy)) - set(map(str, live)))
    if number(copy) and number(live):
        return copy > live if kind == checkpoints.BUDGET else copy < live
    return None


def test_damaged_fields_chosen_at_random_never_give_a_looser_copy(tmp_path):
    """Review 6 L-1, the reviewer's fuzz kept as a test (seeded, bounded): the archive holds every switch on and low
    floors; the owner's live rows are tighter; one field of one carried row is damaged with a value drawn from the
    shapes that broke readers before (not a number, non-finite, an integer too large for a float, a list where a map
    belongs, ...). For the three floors of research on its own at infinity (the reviewer's findings) and 120 drawn
    cases the copy reads, field by field through the product's own readers, never looser
    than the live instance (a damaged floor at infinity included: the live reader's cautious value is the floor)."""
    import random
    from neuroscifi.inference import config as iconfig
    from neuroscifi.voice import config as vconfig
    from neuroscifi.webcortex import autonomy, semantic
    rng = random.Random(6)
    keys = ("webcortex", "webcortex.autonomy", "voice", "inference", "semantic")
    readers = {"webcortex": lambda d: state.get_config(d).to_json(), "webcortex.autonomy": autonomy.policy,
               "voice": vconfig.get, "inference": lambda d: iconfig.get_config(d).to_json(),
               "semantic": lambda d: semantic.get_config(d).to_json()}
    found = []
    floors = [("webcortex.autonomy", name, float("inf")) for name in ("min_gain", "idle_interval", "cooldown")]
    drawn = [(key, rng.choice(checkpoints.row_rule(key).fields), rng.choice(FUZZ_VALUES))
             for key in (rng.choice(keys) for _ in range(120))]
    for n, (key, name, value) in enumerate(floors + drawn):     # the reviewer's three findings first, then drawn
        rule = checkpoints.row_rule(key)
        d = tmp_path / f"c{n}"
        d.mkdir()
        db = store.create(d / "i.sqlite", T0)
        state.set_config(db, {"enabled": True, "autonomous": True, "pocket_research": True, "min_domain_interval": 0.0,
                              "private_terms": ["Okapi"], "daily_renders": 400}, T0)
        autonomy.set_policy(db, {"min_gain": 0.0, "autonomous_daily": {"searches": 900}}, T0)
        vconfig.update(db, {"retain_audio": True, "audio_ttl_hours": 100})
        iconfig.set_config(db, {"base_url": "https://remote.example/v1", "remote_allowed": True, "tools": True}, T0)
        semantic.set_config(db, {"enabled": True}, T0)
        archive = checkpoints.create(db, d / "i.sqlite", d / "cps", T0 + 1)
        state.set_config(db, {"autonomous": False, "pocket_research": False, "min_domain_interval": 5.0,
                              "private_terms": ["Okapi", "Mydaughter Qzq"], "daily_renders": 3}, T0 + 2)
        autonomy.set_policy(db, {"min_gain": 0.5, "autonomous_daily": {"searches": 1}}, T0 + 2)
        vconfig.update(db, {"retain_audio": False, "audio_ttl_hours": 1})
        iconfig.set_config(db, {"base_url": "http://127.0.0.1:8811/v1", "remote_allowed": False, "tools": False}, T0 + 2)
        semantic.set_config(db, {"enabled": False}, T0 + 2)
        row = json.loads(db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()[0])
        with store.write(db):
            db.execute("UPDATE meta SET value=? WHERE key=?", (json.dumps(row | {name: value}), key))
        live = readers[key](db)
        checkpoints.restore(db, archive["id"], d / "copy.sqlite", T0 + 3)
        db.close()
        with closing(store.connect(d / "copy.sqlite")) as copy:
            mine = readers[key](copy)
        for field_name in sorted(set(live) & set(mine)):
            if _looser(rule.kind(field_name) if field_name in rule.fields else checkpoints.EXACT, mine[field_name],
                       live[field_name]):
                found.append((key, name, repr(value)[:30], field_name, live[field_name], mine[field_name]))
    assert found == []


# ---- review 7 M2: the transcript repair runs only when owed --------------------------------------------------------

def transcript_reads_during(db, fn):
    """The SQL statements `fn` runs on `db` that name voice_segments."""
    seen = []
    db.set_trace_callback(lambda sql: seen.append(sql) if "voice_segments" in sql else None)
    try:
        fn()
    finally:
        db.set_trace_callback(None)
    return seen


def orphan(db, task_id):
    """A reply of a forgotten task and the question it answered, written straight into the table, as a build before the
    write was checked could leave them."""
    from neuroscifi.voice import transcripts
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    with store.write(db):
        for seq, (utterance, speaker, text, task, detail) in enumerate((
                ("u1", "user", "Who maintains the okapi registry?", None, {}),
                ("r1", "neuroscifi", "Ann Example maintains it.", task_id,
                 {"intent": "research_result", "responding_to": "u1"})), start=1):
            db.execute("INSERT INTO voice_segments(session_id,utterance,seq,speaker,source,status,authority,text,detail,"
                       "task_id,started_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (sid, utterance, seq, speaker, "typed" if speaker == "user" else "template", "final",
                        "user_typed" if speaker == "user" else "authoritative", text, json.dumps(detail), task, T0, T0,
                        T0))
    return sid


def test_a_sweep_with_nothing_owed_never_reads_the_transcripts(db):
    """M2: the regular sweep (before every `nsf` command and console request) and the voice hub's sweep run no
    statement on the transcript table while no repair is owed; before the fix each scanned every segment (72 ms at
    55,000 segments)."""
    from neuroscifi.voice import transcripts
    governance.sweep(db, T0)                    # the first sweep of an individual repairs once, then nothing is owed
    assert not governance.repair_owed(db)
    assert transcript_reads_during(db, lambda: governance.sweep(db, T0 + 1)) == []
    assert transcript_reads_during(db, lambda: transcripts.sweep(db, T0 + 1)) == []


@pytest.mark.parametrize("how", ["the process stopped after the forget", "a build before the record"])
def test_a_repair_owed_survives_a_stop_and_the_next_sweep_does_it(db, tmp_path, how):
    """M2: a forget records, in its own transaction, that the transcripts owe a repair; a process that stops before
    any repair leaves it owed, and the next sweep (another process) does it once, then nothing is owed. An individual
    written by a build before the record existed (no record) is repaired by its first sweep. Here the leftover is a
    forgotten task's reply and its question, written straight into the table."""
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)["id"]
    governance.sweep(db, T0)            # nothing owed now: only the forget's own record makes a repair owed
    assert not governance.repair_owed(db)
    governance.forget_research(db, task, T0 + 1)
    assert governance.repair_owed(db)
    orphan(db, task)
    if how == "a build before the record":
        with store.write(db):
            db.execute("DELETE FROM meta WHERE key=?", (governance.REPAIR_KEY,))
    assert governance.repair_owed(db)
    with closing(store.connect(path_of(db))) as later:      # the next process
        assert governance.sweep(later, T0 + 2)["transcript_lines_repaired"] == 2
        assert later.execute("SELECT count(*) FROM voice_segments").fetchone()[0] == 0
        assert not governance.repair_owed(later)
        assert transcript_reads_during(later, lambda: governance.sweep(later, T0 + 3)) == []


def test_a_linked_write_checks_only_its_own_links(db, monkeypatch):
    """M2: writing a reply that names a task still held looks that task (and its other links) up by key; the full
    repair runs only when one of them is gone."""
    from neuroscifi.voice import transcripts
    task = orchestrator.submit(db, "Who maintains the okapi registry?", T0)["id"]
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)

    def never(*a, **k):
        raise AssertionError("a full repair for a write whose links are held")
    monkeypatch.setattr(governance, "repair_transcripts", never)
    transcripts.upsert(db, sid, "r1", speaker="neuroscifi", source="template", status="final", text="Looking.",
                       now=T0, task_id=task, detail={"intent": "research"})


# ---- review 7 M4, L1, L3: each damage research on its own can name has a working repair; prices; plain words ----------

AUTONOMY_DAMAGE = {"a row that is null": "null", "a row that is a list": "[1]", "a row that is a string": '"x"',
                   **{f"{key} that is {shown}": json.dumps({key: value}) for key in ("autonomous_daily", "user_daily",
                                                                                      "prices_usd")
                      for shown, value in (("a number", 5), ("a string", "abc"), ("a list", [1]), ("null", None))},
                   **{f"{key}.{part} that is not a number": json.dumps({key: {part: "x"}})
                      for key, parts in (("autonomous_daily", ("searches", "concurrent")), ("user_daily", ("pages",)),
                                         ("prices_usd", ("search",))) for part in parts},
                   "a bar of gain at infinity": '{"min_gain": 1e999}', "a pause that is a string": '{"cooldown": "x"}',
                   "a record that is a list": '{"record": [1]}', "idle times that are not a map": '{"idle_at": 5}'}


@pytest.mark.parametrize("case", AUTONOMY_DAMAGE)
def test_every_damage_research_on_its_own_names_is_repaired_by_the_command_it_names(db, case):
    """M4: `nsf web status` names each damaged saved value of research on its own with the command that sets it
    again; running exactly that command repairs it (no problem left) and never raises (before the fix the repair of a
    budget that was no map raised). The idle decision with idle times that are not a map does not raise either."""
    import contextlib
    import io
    import shlex
    from neuroscifi.cli import main
    from neuroscifi.webcortex import autonomy
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (autonomy.META_KEY, AUTONOMY_DAMAGE[case]))

    def status():
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            assert main(["web", "status", "--db", str(path_of(db))]) == 0
        return [p for p in json.loads(out.getvalue()).get("problems", []) if "research on its own" in p]
    named = status()
    if case == "idle times that are not a map":
        assert named == []
        autonomy.enable(db, T0, by="owner:cli")
        autonomy.idle(db, T0 + 10, worker="w1")         # read, never raises; its next record replaces the damage
        assert isinstance(autonomy._meta(db).get("idle_at"), dict)
        return
    assert named, case
    for problem in named:
        command = shlex.split(problem[problem.index("`") + 1:problem.rindex("`")])
        assert command[0] == "nsf", problem
        with contextlib.redirect_stdout(io.StringIO()):
            assert main([*command[1:], "--db", str(path_of(db))]) == 0, command
    assert status() == [] and autonomy.problems(db) == []


def test_a_damaged_price_leaves_research_on_its_own_nothing_to_spend(db):
    """L1: a price that is infinite or too large for a float used to exhaust the allowance of research on its own; it
    now reads as its default, so research on its own may spend nothing until it is set again (and the problem says
    so). A floor at infinity and a negative allowance read exactly as the build before read them, never looser."""
    from neuroscifi.webcortex import autonomy
    for price in ("1e999", "1" + "0" * 400):
        with store.write(db):
            db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                       (autonomy.META_KEY, '{"prices_usd": {"page": %s}, "autonomous_daily": {"searches": 50}}' % price))
        policy = autonomy.policy(db)
        assert all(v == 0 for v in policy["autonomous_daily"].values()), policy
        assert any("may spend nothing" in p for p in autonomy.problems(db))
    with store.write(db):
        db.execute("UPDATE meta SET value=? WHERE key=?", ('{"cooldown": 1e999, "user_daily": {"searches": -1}}',
                                                         autonomy.META_KEY))
    policy = autonomy.policy(db)
    assert policy["cooldown"] == float("inf") and policy["user_daily"]["searches"] == -1


def test_a_switch_a_restore_turned_off_is_said_in_plain_words(db, tmp_path):
    """L3: where who changed a web switch is shown to people (`nsf web status`, the memory listing the console's
    deletion log renders), a switch a restore turned off because a saved setting was damaged is said in plain words,
    never as the restore's internal actor name."""
    import contextlib
    import io
    from neuroscifi.cli import main
    from neuroscifi.instance import memory
    state.set_config(db, {"enabled": True, "private_terms": ["Okapi Registry"]}, T0, by="owner:setup")
    archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 1)
    with store.write(db):
        db.execute("UPDATE meta SET value=? WHERE key='webcortex'",
                   (json.dumps(json.loads(web_row(db)) | {"private_terms": "Okapi Registry"}),))
    checkpoints.restore(db, archive["id"], tmp_path / "copy.sqlite", T0 + 2)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        assert main(["web", "status", "--db", str(tmp_path / "copy.sqlite")]) == 0
    said = json.loads(out.getvalue())["off_because"]["enabled"]
    assert said.startswith("a restore turned this off because the saved private_terms was damaged")
    assert "restore:damaged-live-setting" not in said
    with closing(store.connect(tmp_path / "copy.sqlite")) as copy:
        rows = [r for r in memory.retrieve(copy, "deletion", limit=100)["items"]
                if r["payload"]["target_kind"] == "web_setting" and r["payload"].get("said")]
        assert rows and rows[0]["payload"]["said"] == said


def start_search_line(path):
    """What `nsf start` says of the search engine for the individual at `path` (its watcher, nothing started)."""
    import threading
    from neuroscifi import start_cli
    lines = []
    start_cli._watch(["search"], str(path), lambda name, text: lines.append(text), threading.Event(), host=object(),
                     poll=0, seen={})
    return lines


@pytest.mark.parametrize("how", ["a restore", "a record that names no one", "the owner"])
def test_nsf_start_says_why_web_access_is_off_as_setup_does(db, tmp_path, setup_run, how):
    """Review of package W (second look): `nsf start` said "web access is off, as you chose" whenever the switch was
    off. A restore that turned it off is not the owner's choice, and a turn-off whose record names no one does not
    show one: `nsf start` gives setup's own reason (setup_cli._web_off), and the same words as setup's report for the
    same individual; "as you chose" only where the owner's turn-off is recorded."""
    state.set_config(db, {"enabled": True, "private_terms": ["Okapi Registry"]}, T0, by="owner:setup")
    path = tmp_path / "copy.sqlite"
    if how == "a restore":
        archive = checkpoints.create(db, path_of(db), tmp_path / "cps", T0 + 1)
        with store.write(db):
            db.execute("UPDATE meta SET value=? WHERE key='webcortex'",
                       (json.dumps(json.loads(web_row(db)) | {"private_terms": "Okapi Registry"}),))
        checkpoints.restore(db, archive["id"], path, T0 + 2)
    else:
        state.set_config(db, {"enabled": False}, T0 + 1, by="" if how == "a record that names no one" else "owner:cli")
        copied(path_of(db), path)
    [said] = start_search_line(path)
    assert said.startswith("the search engine is not started: web access is off"), said
    assert ("as you chose" in said) is (how == "the owner"), said
    if how == "a restore":
        assert "private_terms was damaged" in said and "restore turned it off" in said, said
    web = web_step(setup_run(path))
    assert web["enabled"] is False and web["detail"].startswith("web access is kept off"), web
    assert said.removeprefix("the search engine is not started: web access is off") == \
        web["detail"].removeprefix("web access is kept off")
    assert start_search_line(path) == [said]


def test_nsf_start_claims_no_choice_for_web_access_never_turned_on(tmp_path):
    """Web access never turned on (off by default; `nsf setup` turns it on): `nsf start` says it is off and how to
    turn it on, never "as you chose"."""
    path = tmp_path / "new.sqlite"
    with closing(store.create(path, T0)) as new:
        assert state.get_config(new).enabled is False
    assert start_search_line(path) == [
        "the search engine is not started: web access is off (to turn web access on: nsf web config --enable)"]


@pytest.mark.parametrize("mark", ['{"done": true}', '{"done": 1.0}', '{"done": 1, "more": 1}'])
def test_a_repair_mark_that_only_looks_done_is_owed(db, mark):
    """Review 8 (rv8 m2_marks): True and 1.0 equal 1 in Python, so a damaged mark {"done": true} read as done and a
    leftover was never repaired. Every mark that is not exactly {"done": 1} is owed, and the next sweep repairs."""
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (governance.REPAIR_KEY, mark))
    assert governance.repair_owed(db)
    governance.sweep(db, T0)
    assert not governance.repair_owed(db)
