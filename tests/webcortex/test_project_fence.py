"""The project fence: what the owner keeps in a project never becomes research nobody asked for. The owner's rule is
"Never send project names, private paths, raw traces or user content"; a project is a tag the owner gives.

Two guards, each tested on its own: a record of a project is no candidate of autonomous research on any admission
path, and the name of a project in a request or a planned query of an autonomous origin (`curiosity`, `refresh:*`)
stops it. What the owner asks for is as before. Real SQLite, the real ranking, no network."""
import json

import pytest

from neuroscifi.instance import store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import (autonomy, claims, curiosity, evolution, knowledge, orchestrator, predictions,
                                  projects, recheck, scheduler, state)
from neuroscifi.webcortex.types import Query, QueryPlan
from test_orchestrator import T0, build, open_individual

DAY = 86400.0
TAGGED = "The Ostra basin covers 9,400 square kilometres of lowland."
STANDING = "The Zephyr compiler version 4.2.0 was released on 17 November 2026."
PROJECT = "quillon harbour"          # in no statement above: only the fence can keep the item in
NAMED = "The Quillon Harbour basin covers 9,400 square kilometres."


@pytest.fixture
def individual(tmp_path):
    yield from open_individual(tmp_path)


@pytest.fixture
def db(individual):
    db, _ = individual
    autonomy.enable(db, T0 - DAY)
    state.set_config(db, {"idle_recheck": True}, T0 - DAY)
    return db


def item(db, statement, project=None, *, at=T0 - 400 * DAY, provenance="verified_conclusion"):
    """A stale live knowledge item, tagged with `project`; `provenance` "user_asserted": in the owner's own words."""
    with store.write(db):
        kid = db.execute(
            "INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,freshness_class,"
            "first_verified_at,last_verified_at,created_at,updated_at,provenance) VALUES(?,1,?,'stale',0.6,0.4,'release',?,?,?,?,?)",
            (claims.claim_key(statement), statement, at, at, at, at, provenance)).lastrowid
        projects.tag(db, "knowledge", kid, project)
    return kid


def tag(db, kind, ref, project):
    with store.write(db):
        projects.tag(db, kind, ref, project)


def admitted(db, path, **kw):
    if path == "recheck":
        kw["offered"] = recheck.rank(db, T0)
    return autonomy.admission(db, T0, path=path, limit=10, **kw)


def ids(rows):
    return {r.get("knowledge_id") or (r.get("target") or {}).get("knowledge_id") for r in rows}


def everything(db):
    """Every row of every table a refusal, an event or Sleep's record could be written to."""
    names = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT IN "
                                      "('web_projects', 'web_surfaces') AND name NOT LIKE 'sqlite_%'")]
    return "\n".join(json.dumps(list(r), default=repr) for t in names for r in db.execute(f"SELECT * FROM {t}"))


PATHS = [("idle", {}), ("tick", {}), ("tick", {"rule": "legacy"}), ("sleep", {}), ("recheck", {})]


# ---- the first guard: no candidate -----------------------------------------------------------------------------------

@pytest.mark.parametrize("path, kw", PATHS)
def test_a_project_item_is_no_candidate_on_any_path_and_the_refusal_says_why(db, path, kw):
    kept, free = item(db, TAGGED, PROJECT), item(db, STANDING)
    out = admitted(db, path, **kw)
    assert out["gate"] is None and ids(out["chosen"]) == {free}
    refused = [r for r in out["refused"] if ids([r]) == {kept}]
    assert [r["reason"] for r in refused] == [projects.ITEM]
    assert "Ostra" not in json.dumps(refused) and PROJECT not in json.dumps(out)


@pytest.mark.parametrize("path, kw", PATHS)
def test_the_same_item_without_a_project_is_a_candidate(db, path, kw):
    kept, free = item(db, TAGGED), item(db, STANDING)
    assert ids(admitted(db, path, **kw)["chosen"]) == {kept, free}


def test_a_project_tagged_items_words_never_leave_as_a_query(db):
    """The launchers themselves: the worker's idle investigation, the timer (its re-check, its due refreshes and its
    curiosity) and nothing else queued."""
    kid = item(db, TAGGED, PROJECT)
    pid = predictions.add(db, kid, "it will still hold", T0 - 10, T0 - DAY)
    assert autonomy.idle(db, T0)["reason"] == projects.ITEM
    report = scheduler.tick(db, T0, None, queue=True)
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0
    assert [(a["prediction_id"], a["action"], a["reason"]) for a in report["predictions"]] == \
        [(pid, "skipped", projects.ITEM)]
    assert PROJECT not in json.dumps(report) and PROJECT not in everything(db)


def test_without_a_project_the_launchers_take_it(db):
    kid = item(db, TAGGED)
    predictions.add(db, kid, "it will still hold", T0 - 10, T0 - DAY)
    scheduler.tick(db, T0, None, queue=True)
    assert [o for (o,) in db.execute("SELECT origin FROM web_tasks")] == [f"refresh:{kid}"]


def test_a_standing_item_with_the_same_subject_as_a_project_item_is_still_researched(db):
    kept = item(db, TAGGED, PROJECT)
    with store.write(db):
        free = db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,"
                          "freshness_class,first_verified_at,last_verified_at,created_at,updated_at) SELECT key,2,"
                          "'The Ostra basin covers 9,500 square kilometres.',status,confidence,uncertainty,"
                          "freshness_class,first_verified_at,last_verified_at,created_at,updated_at FROM web_knowledge "
                          "WHERE id=?", (kept,)).lastrowid
    for path, kw in PATHS:
        chosen = admitted(db, path, **kw)["chosen"]
        assert ids(chosen) == {free}, path
        assert "9,400" not in json.dumps(chosen)


def finished(db, objective, project=None, origin="console"):
    state.set_config(db, {"enabled": True}, T0)
    task = orchestrator.submit(db, objective, T0 - DAY, mode="fact_verification", origin=origin)["id"]
    with store.write(db):
        db.execute("UPDATE web_tasks SET status='completed', finished_at=? WHERE id=?", (T0 - DAY, task))
        projects.tag(db, "task", task, project)
    return task


def hypothesis(db, task=None, *, knowledge_id=None, parent=None, statement=TAGGED):
    with store.write(db):
        hid, _ = evolution.open_hypothesis(
            db, key=claims.claim_key(statement), statement=statement, origin="insufficient",
            verification={"confidence": 0.5}, claims=[], values=[], polarity=1, now=T0 - DAY, task_id=task,
            knowledge_id=knowledge_id, parent_id=parent)
    return hid


@pytest.mark.parametrize("project", [PROJECT, None])
@pytest.mark.parametrize("through", ["its task", "its item", "its parent", "a refresh of the item"])
def test_a_hypothesis_of_a_project_is_no_candidate(db, project, through):
    if through == "its item":
        hid = hypothesis(db, knowledge_id=item(db, TAGGED, project))
    elif through == "a refresh of the item":     # the owner's refresh carries no project; its words are the item's
        hid = hypothesis(db, finished(db, TAGGED, origin=f"refresh-owner:{item(db, TAGGED, project)}"))
    else:
        hid = hypothesis(db, finished(db, "How large is the Ostra basin?", project))
        if through == "its parent":
            hid = hypothesis(db, finished(db, "What is known of lowlands?"), parent=hid,
                             statement="The Ostra lowland was measured at 9,400 square kilometres.")
    out = autonomy.candidates(db, T0, limit=50)
    assert (hid in {c.get("hypothesis_id") for c in out["chosen"]}) is (project is None)
    if project:
        assert [r["reason"] for r in out["refused"] if r.get("hypothesis_id") == hid] == [projects.ITEM]


@pytest.mark.parametrize("project", [PROJECT, None])
def test_a_gap_a_projects_task_left_is_no_candidate(db, project):
    task = finished(db, "How large is the Ostra basin?", project)
    with store.write(db):
        db.execute("INSERT INTO web_claims(id,task_id,text,key,kind,polarity,source_url,domain,retrieved_at,"
                   "cluster_status,confidence,created_at) VALUES('c1',?,?,?,'finding',1,'http://a.example/1',"
                   "'a.example',?,'single_source',0.5,?)", (task, TAGGED, claims.claim_key(TAGGED), T0 - DAY, T0 - DAY))
    out = autonomy.candidates(db, T0)
    assert len(out["chosen"]) == (0 if project else 1)
    assert [r["reason"] for r in out["refused"]] == ([projects.ITEM] if project else [])
    assert any(not c["excluded"] for c in curiosity.rank(db, T0)) is (project is None)


def test_the_owner_may_research_a_project_item(db):
    kid = item(db, TAGGED, PROJECT)
    asked = orchestrator.submit(db, TAGGED, T0, mode="fact_verification", origin="console", project=PROJECT)
    assert asked["status"] == "queued" and asked["project"] == PROJECT
    assert knowledge.refresh(db, kid, T0, origin="console")["origin"] == f"refresh-owner:{kid}"
    with pytest.raises(ValidationError, match="project_item"):       # the timer's refresh of the same item
        knowledge.refresh(db, kid, T0, origin=f"refresh:{kid}")


# ---- the second guard: no project name leaves ------------------------------------------------------------------------

AUTONOMOUS = ["curiosity", "refresh:7"]


@pytest.mark.parametrize("origin", AUTONOMOUS)
@pytest.mark.parametrize("authorization", [None, orchestrator.AUTHORIZED_DISCLOSURE])
def test_an_autonomous_objective_naming_a_project_is_refused_and_nothing_lifts_it(db, origin, authorization):
    item(db, TAGGED, PROJECT)
    with pytest.raises(ValidationError, match="private data" if authorization is None else None) as refused:
        orchestrator.submit(db, "The Quillon Harbour basin covers many square kilometres.", T0,     # the name alone
                            mode="fact_verification", origin=origin, authorization=authorization)
    assert PROJECT not in str(refused.value).casefold()
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0
    # a whole name only: a longer word and half of the name are other words
    for other in ("The Quillon Harbourside covers many square kilometres.", "The Quillon basin covers much land."):
        assert orchestrator.submit(db, other, T0, mode="fact_verification", origin=origin)["status"] == "queued"


def test_a_surfaces_active_project_counts_before_anything_is_tagged(db):
    with store.write(db):
        projects.remember(db, "console", T0, project=PROJECT)
    with pytest.raises(ValidationError, match="private data"):
        orchestrator.submit(db, NAMED, T0, mode="fact_verification", origin="curiosity")


@pytest.mark.parametrize("origin", ["console", "cli", "voice", "refresh-owner:7"])
def test_the_owner_may_name_their_own_project(db, origin):
    item(db, TAGGED, PROJECT)
    assert orchestrator.submit(db, NAMED, T0, mode="fact_verification", origin=origin)["status"] == "queued"


@pytest.mark.parametrize("origin, sent", [("curiosity", 1), ("refresh:7", 1), ("console", 2)])
def test_a_planned_query_naming_a_project_is_dropped_for_an_autonomous_task_only(individual, db, web, origin, sent):
    _, path = individual
    task = orchestrator.submit(db, TAGGED, T0, mode="fact_verification", origin=origin)
    item(db, STANDING, PROJECT)          # the name is given after the task was queued: read again at each plan
    services = build(db, path, web)
    try:
        run = orchestrator._Run(db, orchestrator._claim(db, task["id"], services, resume=False), services, False)
        plan = run.screened(QueryPlan(queries=(Query("Quillon  Harbour basin area"), Query("Ostra basin area"))))
    finally:
        services.close()
    assert len(plan.queries) == sent and plan.queries[-1].text == "Ostra basin area"
    assert PROJECT not in everything(db).casefold()


def test_a_removed_or_renamed_project_changes_the_next_screen(db):
    def refused():
        try:
            orchestrator.prepare(db, "How deep is the Quillon Harbour basin?", T0, mode="fact_verification",
                                 origin="curiosity")         # (the name alone: nothing else of the item's words)
        except ValidationError:
            return True
        return False
    kid = item(db, TAGGED, PROJECT)
    assert refused()
    tag(db, "knowledge", kid, "meridian")            # renamed
    assert not refused()
    tag(db, "knowledge", kid, PROJECT)
    assert refused()
    from neuroscifi.instance import forgetting
    assert forgetting._forget_project(db, PROJECT, T0)["status"] == "forgotten"
    assert not refused()
    assert ids(admitted(db, "idle")["chosen"]) == {kid}         # a standing item again


# ---- nothing written names a project ---------------------------------------------------------------------------------

def test_no_record_event_or_log_line_names_the_project(db, caplog):
    """One item whose own words hold the name (kept by the first guard) and one standing item that names it (kept by
    the second)."""
    item(db, NAMED, PROJECT)
    free = item(db, "The Quillon Harbour bridge was opened on 17 November 2026.")
    before = everything(db).casefold().count(PROJECT)
    out = autonomy.idle(db, T0)
    assert out["action"] == "nothing"
    report = scheduler.tick(db, T0, None, queue=True)
    assert report["queued"] == [] and free in ids(autonomy.admission(db, T0, path="idle")["chosen"])
    assert everything(db).casefold().count(PROJECT) == before
    assert PROJECT not in caplog.text.casefold()
    assert all(PROJECT not in str(s["reason"]).casefold() for s in report["skipped"])
    fenced = [s for s in report["skipped"] if s["reason"] == projects.ITEM]
    assert fenced and all(PROJECT not in json.dumps(s).casefold() for s in fenced)
