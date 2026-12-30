"""Every forget is replayed by a restore, whatever state the archive was in when it was made: written before it, stale
already from another forget, rewritten without that other one, or one of two archives.

The kinds come from the forget register: `FORGETS` must have an entry for every forget that a removing rule of
instance/forget_rules.py names (`test_the_walk_covers_every_forget_the_register_names`), so a new kind fails here until
it is walked. What a forget took is read off the live file (the rows that went, the scrubbed columns that changed, the
words nothing holds any more), and none of it may be in any restored copy. Invented words only."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import sys

import pytest

from _seed import T0, add
from test_erasure import teach_ambiguous_partner
from test_forget_dataset_erasure import learned
from neuroscifi.artifacts import learn as forms, store as artifacts
from neuroscifi.dialogue import config as talk_config, facts, store as dialogue
from neuroscifi.foresight import config as foresight_config, store as foresight
from neuroscifi.foresight.relations import cues
from neuroscifi.instance import checkpoints, evidence, forget_rules, forgetting, governance, imagined, learning_gate, store
from neuroscifi.rest import observe
from neuroscifi.voice import transcripts
from neuroscifi.webcortex import emitted, projects

TESTS = Path(__file__).resolve().parents[1]
for folder in ("growth", "foresight"):
    if str(TESTS / folder) not in sys.path:
        sys.path.append(str(TESTS / folder))
import growthkit as kit  # noqa: E402
import synthetic  # noqa: E402

WORD = "zorvexquill"                    # in everything a kind seeds that can hold a word
PROJECT = "Velmora Garden"
STORED = "velmora garden"
FAMILY = "0123456789abcdef"
FORM = {"kind": "table", "purpose": "compare", "device": "desktop", "form": "table"}
REMOVING = {t: r for t, r in forget_rules.INDIVIDUAL.items() if r.kind in forget_rules.REMOVING}
ORDERS = ("first", "second", "between", "expiry")


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "i.sqlite"
    db = store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


# ---- what each forget needs, and the forget itself -----------------------------------------------------------------

def said(db, words, *, person=dialogue.OWNER, learned=False, session=None):
    with store.write(db):
        turn = dialogue.add_turn(db, person=person, thread=dialogue.thread_for(db, person, T0), surface="console",
                                 said=words, reply="I see.", situation="casual", detail={}, now=T0,
                                 voice_session=session)
        if learned:
            dialogue.add_evidence(db, person=person, dimension="note", direction=0, scope="always", situation="any",
                                  source="said", weight=4.0, said=words, turn_id=turn, now=T0)
    return turn


def an_exchange(db):
    turn = said(db, f"I drive a {WORD}", learned=True)
    return lambda now: dialogue.forget_turns(db, dialogue.OWNER, now, turn_id=turn)


def a_conversation_by_the_one_forget(db):
    said(db, f"I drive a {WORD}", learned=True)
    return lambda now: forgetting.forget(db, "conversations", None, now)


def what_was_learned(db):
    said(db, "hello there")
    with store.write(db):
        dialogue.add_evidence(db, person=dialogue.OWNER, dimension="note", direction=0, scope="always",
                              situation="any", source="said", weight=4.0, said=f"call it {WORD}", now=T0)
    return lambda now: dialogue.forget_learned(db, dialogue.OWNER, now)


def a_fact(db):
    turn = said(db, "hello there")
    kit.write(db, "INSERT INTO dialogue_facts(id,person,about,key,value,said,turn_id,at) VALUES(?,?,?,?,?,?,?,?)",
              ("df_" + "1" * 32, dialogue.OWNER, "me", "car", WORD, f"I drive a {WORD}", turn, T0))
    return lambda now: facts.forget(db, dialogue.OWNER, "df_" + "1" * 32, now)


def a_pocket_person(db):
    talk_config.set_(db, {"learn": False}, person=FAMILY)
    observe.mark(db, FAMILY, "pocket", T0, 10.0, "boot-1")
    kit.write(db, "INSERT INTO rest_gaps(person,start_bucket,end_bucket,ended,modality,prev_session) "
                  "VALUES(?,1,2,'returned','pocket','short')", (FAMILY,))
    kit.forecast(db, kind="availability", subject=FAMILY)

    def forget(now):
        with store.write(db):
            talk_config.forget_person(db, FAMILY)
    return forget


def web(db):
    """An action task with its source, claim, event and knowledge, all of them holding the word."""
    tid, kid = kit.task(db, 1), kit.knowledge(db, 1)
    url = f"https://{WORD}.example/page"
    with store.write(db):
        db.execute("UPDATE web_tasks SET objective=? WHERE id=?", (f"what is {WORD}", tid))
        db.execute("INSERT INTO web_events(task_id,kind,detail,created_at) VALUES(?,'query',?,?)",
                   (tid, json.dumps({"text": WORD}), T0))
        sid = db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,retrieved_at,retrieval_mode,"
                         "created_at) VALUES(?,?,?,?,'page',?,'live',?)",
                         (tid, url, url, f"{WORD}.example", T0, T0)).lastrowid
        db.execute("INSERT INTO web_claims(id,task_id,source_id,text,key,kind,polarity,source_url,canonical_url,domain,"
                   "retrieved_at,created_at) VALUES(?,?,?,?,?,'finding',1,?,?,?,?,?)",
                   (f"{1:024x}", tid, sid, f"{WORD} is a plant.", WORD, url, url, f"{WORD}.example", T0, T0))
        db.execute("UPDATE web_knowledge SET statement=?, key=?, task_id=?, supporting=?, sources=? WHERE id=?",
                   (f"{WORD} is a plant.", WORD, tid, json.dumps([f"{1:024x}"]),
                    json.dumps([{"url": url, "domain": f"{WORD}.example"}]), kid))
        projects.tag(db, "task", tid, "greenhouse")
        projects.remember(db, "console", T0, task_id=tid)
    return tid, kid, url


def research(db):
    tid, *_ = web(db)
    return lambda now: governance.forget_research(db, tid, now)


def an_item_of_knowledge(db):
    kid = kit.knowledge(db, 1)
    kit.write(db, "UPDATE web_knowledge SET statement=?, key=? WHERE id=?", (f"{WORD} is a plant.", WORD, kid))
    return lambda now: governance.forget_knowledge(db, kid, now)


def a_source(db):
    tid, _, url = web(db)
    kit.write(db, "UPDATE web_tasks SET objective='what is that plant' WHERE id=?", (tid,))
    kit.write(db, "DELETE FROM web_events")
    return lambda now: governance.forget_source(db, url, now)


def a_voice_session(db):
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    transcripts.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text=f"my {WORD}", now=T0)
    said(db, f"my {WORD}", session=sid)
    return lambda now: governance.forget_voice_session(db, sid, now)


def readings(db, channel="word", root=WORD):
    evidence.start_epoch(db, "bench", T0)
    for n in range(4):
        evidence.observe(db, {"id": f"{channel}-{n}", "epoch": "bench", "channel": channel, "action": 0, "bit": n % 2,
                              "root": root}, T0 + n)


def a_partner(db):
    teach_ambiguous_partner(db, partner=WORD)
    said(db, f"{WORD} was here")
    return lambda now: governance.forget_partner(db, WORD, now)


def a_camera(db):
    readings(db, "camera")
    return lambda now: governance.forget_camera(db, WORD, now)


def an_event(db):
    readings(db)
    readings_of = [i for (i,) in db.execute("SELECT id FROM evidence ORDER BY seq")]

    def forget(now):
        for event in readings_of:
            governance.forget_evidence(db, event, now)
    return forget


def an_epoch(db):
    teach_ambiguous_partner(db, partner=WORD)
    kit.write(db, "UPDATE epochs SET note=? WHERE name='bench'", (f"the {WORD} days",))
    return lambda now: governance.forget_epoch(db, "bench", now)


def a_consolidated_reading(db):
    seq = add(db, "old-1", root=WORD, expires_at=T0 + 1)
    governance.sweep(db, T0 + 2)
    assert db.execute("SELECT count(*) FROM evidence_consolidated").fetchone()[0] == 1
    return lambda now: governance.forget_consolidated(db, seq, now)


def a_dataset(db):
    """One that graphs learned from, and one the owner described."""
    trained, _ = learned(db)
    kid = kit.write(db, "INSERT INTO datasets(context,split,provenance,rows,cols,sha256,blob,note,created_at) "
                        "VALUES('c','train','observed',8,3,?,?,?,?)",
                    ("ab" * 32, WORD.encode(), f"from {WORD}", T0)).lastrowid

    def forget(now):
        for i in (kid, trained["train"]):
            governance.forget_dataset(db, i, now)
    return forget


def a_file(db):
    kept = artifacts.add(db, f"about {WORD}".encode(), name=f"{WORD}.txt", now=T0)
    return lambda now: artifacts.forget_artifact(db, kept.id, now)


def reactions_to_forms(db):
    kept = artifacts.add(db, b"a table", name="t.txt", now=T0)
    made = "artifact-" + "1" * 32
    kit.write(db, "INSERT INTO artifacts(id,sha256,size,family,format,media_type,origin,maker,label,index_json,created_at) "
                  "SELECT ?,sha256,size,family,format,media_type,'made','test','a table',index_json,created_at "
                  "FROM artifacts WHERE id=?", (made, kept.id))
    kit.write(db, "INSERT INTO form_outcomes(artifact_id,kind,purpose,device,form,outcome,source,at) "
                  "VALUES(?,'table','compare','desktop','table','kept','owner',?)", (made, T0))
    return lambda now: forms.reset(db, now)


def own_text(db):
    kit.write(db, "INSERT INTO web_strategies(name,state,updated_at) VALUES('emitted:' || ?,'{}',?)", ("a" * 32, T0))

    def forget(now):
        with store.write(db):
            emitted.remove_all(db, now)
    return forget


def something_imagined(db):
    kept = imagined.record(db, "speculation", payload={"note": WORD}, assumptions=[], uncertainty="untested",
                           mechanism="test", mechanism_version="1", question=f"what of {WORD}?", now=T0)
    return lambda now: imagined.purge(db, now, record_id=kept)


def a_place(db):
    scope = foresight_config.scope_key(db, "web", "plover.example")
    synthetic.write(db, synthetic.stream(5, 3, [synthetic.Situation(cues("stale"), "fresh_read")], scope=scope))
    foresight.record_correction(db, scope, "authoritative_view", "fresh_view", T0)
    version = "fv_" + "1" * 32
    kit.write(db, "INSERT INTO foresight_versions(id,generation,state,decided_by,created_at,decided_at) "
                  "VALUES(?,1,'candidate','consolidation',?,?)", (version, T0, T0))
    kit.write(db, "INSERT INTO foresight_assoc(id,version,scope,kind,key,n,s,ss,hi,missing,internal,contradictions,"
                  "state) VALUES(?,?,?,?,'a',1,1,1,1,0,0,0,'active')", ("fa_" + "1" * 32, version, scope, "world"))
    return lambda now: foresight.forget_place(db, "web", "plover.example")


def a_correction(db):
    kept = foresight.record_correction(db, synthetic.scope("s"), "authoritative_view", "fresh_view", T0)
    return lambda now: foresight.delete_correction(db, kept)


def a_project(db):
    """The name in every place that holds it: a surface, the tags of a task, an item and a question, a source's class,
    an opportunity with its step and forecast."""
    kit.task(db, 1)
    kid = kit.knowledge(db, 1)
    with store.write(db):
        asked = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(NULL,'ask',?,'which?',?)",
                           (f"web:knowledge:{kid}", T0)).lastrowid
        projects.remember(db, "console", T0, project=STORED, task_id=kit.task_id(1))
        for kind, ref in (("task", kit.task_id(1)), ("knowledge", kid), ("pending", asked)):
            projects.tag(db, kind, ref, STORED)
        db.execute("INSERT INTO web_update_classes(task_id,source_id,class,project,judged_at) VALUES(?,1,'new',?,?)",
                   (kit.task_id(1), STORED, T0))
    oid = kit.opportunity(db, [("episode", kit.episode_id(1))], project=PROJECT)
    kit.forecast(db, project=PROJECT)
    cycle = "slc_" + "2" * 32
    from neuroscifi.sleep import config as sleep_config
    kit.write(db, "INSERT INTO sleep_cycles(id, opened_at, window_start, window_end, trigger, state, intensity, budget, "
                  "closed_at, close_reason) VALUES(?, ?, ?, ?, 'schedule', 'completed', 'standard', ?, ?, 'work_done')",
              (cycle, T0, T0, T0 + 60,
               kit.as_json(sleep_config.budget(sleep_config.SleepConfig()) | {"duration_minutes": 90}), T0 + 1))
    kit.write(db, "INSERT INTO sleep_steps(cycle_id, phase, step, state, started_at, finished_at, result) "
                  "VALUES(?, 'improve', 'growth', 'done', ?, ?, ?)",
              (cycle, T0, T0, kit.as_json({"opened": [f"opportunity:{oid}"]})))
    return lambda now: forgetting.forget(db, "project", PROJECT, now)


def expiry(db):
    add(db, "old-1", root=WORD, expires_at=T0 + 21, consent="memory_only")
    return lambda now: governance.sweep(db, now)


# the forgets the register names -> what is walked for it
FORGETS = {
    "artifacts.learn:reset": reactions_to_forms,
    "artifacts.store:forget_artifact": a_file,
    "artifacts.store:forget_found": a_partner,
    "dialogue.config:forget_person": a_pocket_person,
    "dialogue.facts:forget": a_fact,
    "dialogue.store:forget_learned": what_was_learned,
    "dialogue.store:forget_naming": a_partner,
    "dialogue.store:forget_turns": an_exchange,
    "foresight.store:delete_correction": a_correction,
    "foresight.store:forget_place": a_place,
    "foresight.store:forget_scope": a_place,
    "growth.forecasts:forget_project": a_project,
    "growth.forecasts:forget_subject": a_pocket_person,
    "growth.store:forget_project": a_project,
    "instance.forgetting:_forget_project": a_project,
    "instance.forgetting:forget": a_conversation_by_the_one_forget,
    "instance.governance:_finish_dataset_forget": a_dataset,
    "instance.governance:_forget_knowledge_core": an_item_of_knowledge,
    "instance.governance:_forget_research_core": research,
    "instance.governance:_forget_source_core": a_source,
    "instance.governance:forget_camera": a_camera,
    "instance.governance:forget_consolidated": a_consolidated_reading,
    "instance.governance:forget_dataset": a_dataset,
    "instance.governance:forget_epoch": an_epoch,
    "instance.governance:forget_evidence": an_event,
    "instance.governance:forget_partner": a_partner,
    "instance.governance:forget_voice_session": a_voice_session,
    "instance.governance:sweep": expiry,
    "instance.imagined:remove_naming": something_imagined,
    "nervous.cli_foresight:_cmd_forget_place": a_place,
    "pocket.server:forget_family": a_pocket_person,
    "rest.observe:forget_person": a_pocket_person,
    "webcortex.emitted:remove_all": own_text,
}
# steps of the forgets above, each run by one of them on the rows it is about
STEPS = {f"instance.governance:{name}" for name in (
    "_forget_causes", "_forget_emissions", "_forget_emitted_knowledge", "_forget_learned", "_forget_nervous",
    "_forget_pending", "_forget_quoted", "_forget_quotes", "_forget_roots", "_forget_task_questions",
    "_forget_task_transcript", "_delete_segments", "_delete_voice_session", "_remove", "_mcs_forgotten")} | {
    "artifacts.store:_remove", "mcs.lineage:readings_forgotten", "nervous.record:invalidate_for_forget",
    "voice.hub:VoiceHub._forget_memory"}
KINDS = sorted({f.__name__: f for f in FORGETS.values()}.items())


def test_the_walk_covers_every_forget_the_register_names():
    named = {name for rule in REMOVING.values() for name in rule.by
             if re.search(r"forget|forgotten|reset|sweep$|(^|_)delete|(^|_)remove", name.partition(":")[2])}
    assert named - {"voice.transcripts:sweep"} == set(FORGETS) | STEPS


# ---- what went, and that nothing of it comes back -------------------------------------------------------------------

def rows(db):
    """{table: {key: {column: value}}} of every table of the file."""
    out = {}
    for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
        info = db.execute(f"PRAGMA table_info({table})").fetchall()
        names, key = [c[1] for c in info], [c[1] for c in info if c[5]]
        out[table] = {}
        for row in db.execute(f"SELECT * FROM {table}"):
            held = dict(zip(names, row))
            out[table][tuple(held[k] for k in key) or row] = held
    return out


def holding(held, *words):
    """The tables of `rows` with a value (a JSON text or a blob's bytes too) that holds a word."""
    def text(value):
        return (value.decode("latin-1") if isinstance(value, bytes) else str(value)).casefold()
    return {t for t, kept in held.items() for row in kept.values() for v in row.values() if v is not None
            if any(w.casefold() in text(v) for w in words)}


def taken(before, after):
    """What a forget took from the live file: {(table, key, column or None): the value that went}, the rows of any table
    and the columns its rule says a forget rewrites."""
    gone = {}
    for table, rule in forget_rules.INDIVIDUAL.items():
        for key, row in before.get(table, {}).items():
            left = after[table].get(key)
            if left is None:
                gone[table, key, None] = row
            else:
                gone |= {(table, key, c): row[c] for c in rule.columns if left[c] != row[c]}
    return gone


def back(gone, copy):
    return sorted({f"{t}{'.' + c if c else ''} {k}" for (t, k, c), value in gone.items()
                   if k in copy[t] and (c is None or copy[t][k][c] == value)})


def restored(db, archive_id, dest, now, **how):
    checkpoints.restore(db, archive_id, dest, now, **how)
    with closing(sqlite3.connect(dest)) as copy:
        assert copy.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        return rows(copy)


def kept_archives(db):
    return [r["id"] for r in checkpoints.listing(db) if r["status"] not in ("deleted", "missing")]


def through(db, path, tmp_path, seed, order):
    """Seed, archive, forget something unrelated (as `order` says), run the forget. Returns (rows before, rows after,
    the forget's result)."""
    unrelated = said(db, "the weather was fine")
    if order == "expiry":
        add(db, "routine", epoch_name="other", root="someone", expires_at=T0 + 15, consent="memory_only")
    forget = seed(db)
    folder = tmp_path / "cps"
    checkpoints.create(db, path, folder, T0 + 10)
    if order == "expiry":
        governance.sweep(db, T0 + 16)
    elif order != "first":
        dialogue.forget_turns(db, dialogue.OWNER, T0 + 17, turn_id=unrelated)
    if order == "between":
        forgetting.settle(db, T0 + 18)
        checkpoints.create(db, path, folder, T0 + 19)
    before = rows(db)
    out = forget(T0 + 30)
    return before, rows(db), out


@pytest.mark.parametrize("order", ORDERS)
@pytest.mark.parametrize("seed", [f for _, f in KINDS], ids=[n for n, _ in KINDS])
def test_nothing_any_forget_took_comes_back_whatever_the_archives_state(individual, tmp_path, seed, order):
    db, path = individual
    before, after, _ = through(db, path, tmp_path, seed, order)
    gone = taken(before, after)
    assert gone, "the forget took something"
    words = [w for w in (WORD, STORED) if holding(before, w)]
    assert holding(after, *words) == set(), "the live file still holds a word of it"
    for step in ("as the forget left them", "after the archives were settled"):
        for n in kept_archives(db):
            copy = restored(db, n, tmp_path / f"{step[:2]}{n}.sqlite", T0 + 50)
            assert back(gone, copy) == [], f"archive {n}, {step}"
            assert holding(copy, *words) == set(), f"archive {n}, {step}"
        forgetting.reach(db, T0 + 40)
        forgetting.settle(db, T0 + 40)
    if seed not in (a_place, a_correction, a_pocket_person):    # (these mark no archive: the restore alone reaches them)
        for n in kept_archives(db):
            held = restored(db, n, tmp_path / f"raw{n}.sqlite", T0 + 50, apply_tombstones=False)
            assert back(gone, held) == [] and holding(held, *words) == set(), f"the bytes of archive {n}"


# ---- a project's name -------------------------------------------------------------------------------------------------

def projects_of(copy):
    return (sorted(copy["web_projects"]), {r["project"] for r in copy["web_surfaces"].values()} - {None},
            {r["project"] for r in copy["web_update_classes"].values()} - {None}, len(copy["growth_opportunities"]))


def test_a_removed_projects_name_is_in_no_restored_copy_when_its_archives_could_not_be_replaced(individual, tmp_path,
                                                                                               monkeypatch):
    """Two archives, one stale already from another forget, and a removal killed before its archives were settled: the
    stale archives still restore without the name, and an older one restored from the restored copy does too."""
    db, path = individual
    unrelated = said(db, "the weather was fine")
    forget = a_project(db)
    older = checkpoints.create(db, path, tmp_path / "cps", T0 + 10)
    dialogue.forget_turns(db, dialogue.OWNER, T0 + 17, turn_id=unrelated)
    newer = checkpoints.create(db, path, tmp_path / "cps", T0 + 19)
    monkeypatch.setattr(forgetting, "settle", lambda db, now: {})
    assert forget(T0 + 30)["status"] == "forgotten"
    assert {r["status"] for r in checkpoints.listing(db)} == {"stale"}
    for made in (older, newer):
        copy = restored(db, made["id"], tmp_path / f"{made['id']}.sqlite", T0 + 50)
        assert projects_of(copy) == ([], set(), set(), 0) and holding(copy, STORED) == set()
        assert len(copy["web_tasks"]) == len(copy["web_knowledge"]) == 1        # the items stay, without the name
    with closing(store.open_existing(tmp_path / f"{newer['id']}.sqlite")) as first:
        copy = restored(first, older["id"], tmp_path / "again.sqlite", T0 + 60)
        assert projects_of(copy) == ([], set(), set(), 0) and holding(copy, STORED) == set()


def test_a_removed_project_is_not_revived_by_its_name_used_again_and_another_project_is_kept(individual, tmp_path):
    db, path = individual
    for n in (1, 2, 3):
        kit.task(db, n)
    kit.tag(db, PROJECT, 1, 2)
    kit.tag(db, "Allotment", 3)
    with store.write(db):
        projects.remember(db, "console", T0, project=STORED)
        projects.remember(db, "cli", T0, project="allotment")
    made = checkpoints.create(db, path, tmp_path / "cps", T0 + 10)
    assert forgetting._forget_project(db, PROJECT, T0 + 20)["status"] == "forgotten"     # (its archive not yet settled)
    kit.task(db, 4)
    kit.tag(db, PROJECT, 4)                                     # a new project of the same name
    kit.tag(db, "Allotment", 2)
    copy = restored(db, made["id"], tmp_path / "copy.sqlite", T0 + 50)
    assert {k[1]: r["project"] for k, r in copy["web_projects"].items()} == {
        kit.task_id(2): "allotment", kit.task_id(3): "allotment"}
    assert {k[0]: r["project"] for k, r in copy["web_surfaces"].items()} == {"console": None, "cli": "allotment"}


def test_a_name_an_earlier_version_left_in_a_sources_class_is_in_no_restored_copy_and_a_second_removal_clears_it(
        individual, tmp_path):
    db, path = individual
    forget = a_project(db)
    made = checkpoints.create(db, path, tmp_path / "cps", T0 + 10)
    forgetting._forget_project(db, PROJECT, T0 + 20)
    kit.write(db, "UPDATE web_update_classes SET project=?", (STORED,))
    assert holding(restored(db, made["id"], tmp_path / "copy.sqlite", T0 + 50), STORED) == set()
    assert forget(T0 + 60)["status"] == "forgotten" and holding(rows(db), STORED) == set()


def test_a_restore_with_no_project_removed_since_keeps_the_archives_projects(individual, tmp_path):
    """The archive's own tags stay when nothing was removed after it, also when an earlier removal is on record."""
    db, path = individual
    kit.task(db, 1)
    kit.tag(db, PROJECT, 1)
    assert forgetting.forget(db, "project", PROJECT, T0 + 5)["status"] == "forgotten"
    kit.tag(db, PROJECT, 1)
    with store.write(db):
        projects.remember(db, "console", T0 + 6, project=STORED)
    made = checkpoints.create(db, path, tmp_path / "cps", T0 + 10)
    with store.write(db):
        projects.remember(db, "console", T0 + 11, project=None)
    copy = restored(db, made["id"], tmp_path / "copy.sqlite", T0 + 50)
    assert [r["project"] for r in copy["web_projects"].values()] == [STORED]
    assert [r["project"] for r in copy["web_surfaces"].values()] == [STORED]


# ---- the settings -------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("order", ORDERS)
def test_no_settings_row_the_owner_removed_comes_back_and_every_undo_stays(individual, tmp_path, order):
    """Every row the register calls carried, removed after the archive, is in no restored copy; a mark of the learning
    gate made after the archive is in all of them."""
    db, path = individual
    keys = [k + "x" * k.endswith(":") for k, (how, _) in forget_rules.SETTINGS.items() if how == "carried"]
    keys = [{"inference:x": "inference:embed"}.get(k, k) for k in keys]
    assert len(keys) > 10 and {k for k, (how, _) in forget_rules.SETTINGS.items() if how == "joined"} == \
        set(learning_gate.CARRIED)

    def seed(db):
        with store.write(db):
            db.executemany("INSERT OR REPLACE INTO meta(key,value) VALUES(?,'{}')", [(k,) for k in keys])

        def forget(now):
            with store.write(db):
                db.executemany("DELETE FROM meta WHERE key=?", [(k,) for k in keys])
                learning_gate._mark_undone(db, "tuning", "7")
        return forget
    through(db, path, tmp_path, seed, order)
    forgetting.settle(db, T0 + 40)
    for n in kept_archives(db):
        copy = restored(db, n, tmp_path / f"{n}.sqlite", T0 + 50)
        assert {k for (k,) in copy["meta"]} & set(keys) == set()
        assert "7" in json.loads(copy["meta"][(learning_gate.UNDONE,)]["value"])["tuning"]
