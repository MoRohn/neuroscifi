"""What forgets reach in a voice conversation (instance/forget_rules.py, voice_segments): a research reply made by the
hub's own path (the follower delivers the real worker's report) cites its sources in the segment's detail. A forgotten
source and a forgotten partner leave that detail, live and restored; a forgotten research task takes what the
conversation held of it (the owner's decision of 2026-11-30 on the former gap voice_transcript_outlives_research: its
question, the replies about it with their detail and id, a confirmation quoting it) and leaves the rest of the
conversation, live, restored and rewritten; forgetting the conversation removes all of it; that forget never waits long
on a busy file beside the individual."""
from contextlib import closing
import json
import sqlite3
import threading
import time

import pytest

from neuroscifi.inference.ledger import Ledger, ledger_path
from neuroscifi.instance.errors import NotFound
from neuroscifi.instance import checkpoints, evidence, governance, store
from neuroscifi.voice import transcripts as tx
from neuroscifi.webcortex import scheduler

from .conftest import OWNER, wait_for
from .test_hub_transcripts import events, start

NAME = "Zorblaxq"
PAGES = {("news-one.example", "/z"): f"The {NAME} compiler version 4.2.0 was released on 17 November 2026.",
         ("tech-two.example", "/z"): f"{NAME} compiler version 4.2.0 was released on 17 November 2026 by the team."}


def researched(hub, instance, monkeypatch, s, question, pages=None, title=f"{NAME} compiler"):
    """Ask `question` in conversation `s` (typed), let the real worker research it over a fixture web serving
    `pages`, and wait for the follower's answer. Returns the answer's reply event (its turn, when spoken)."""
    from neuroscifi.voice import hub as vhub
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    from neuroscifi.webcortex.providers.corpus import CorpusProvider
    monkeypatch.setattr(vhub, "FOLLOW_POLL", 0.05)
    pages = PAGES if pages is None else pages
    web = FixtureWeb().start()
    try:
        for (host, path), text in pages.items():
            web.add(host, path, f"<html><head><title>{title}</title></head><body><article><p>{text}</p>"
                                f"<p>Other notes about the compiler release.</p></article></body></html>")
        corpus = CorpusProvider([{"url": f"http://{h}{p}", "title": title, "snippet": t[:120]}
                                 for (h, p), t in pages.items()])
        asked = reply_to(hub, s, question)
        assert asked["intent"] == "research" and asked["task_id"]
        worker = threading.Thread(target=scheduler.work, args=(instance,),
                                  kwargs={"once": True, "fixture": web, "providers": [corpus]})
        worker.start()
        worker.join(60)
        return wait_for(lambda: [e for e in events(hub, s, kind="reply") if e["reply"]["intent"] == "research_result"
                                 and e["reply"]["task_id"] == asked["task_id"]], timeout=10)[0]
    finally:
        web.stop()


def answered(hub, instance, monkeypatch, question):
    """Ask by voice, let the real worker research it over a fixture web, and wait for the follower's reply. Returns
    (session id, task id, the reply)."""
    s = start(hub)
    done = researched(hub, instance, monkeypatch, s, question)["reply"]
    assert done["sources"], "the reply cites its sources"
    return s, done["task_id"], done


def reply_to(hub, s, text, principal=OWNER, timeout=8.0):
    """Type `text` and return the first reply the hub shows after it (by event number: a forget may drop earlier
    events from the buffer)."""
    since = hub.events(s, principal, 0, wait=0)["seq"]
    hub.text(s, principal, text)
    return wait_for(lambda: next((e["reply"] for e in hub.events(s, principal, since, wait=0.05)["events"]
                                  if e["type"] == "reply"), None), timeout)


def voice_rows(held):
    return held.execute("SELECT utterance, text, corrected_text, detail, task_id FROM voice_segments "
                        "ORDER BY id").fetchall()


def test_a_forgotten_source_and_name_leave_the_research_reply_in_the_transcript(hub, instance, monkeypatch, tmp_path):
    """H1, H5a: the reply's detail (spoken sentences, cited sources' titles) names the partner taught after the
    research; a cited page's URL is in its `sources`. forget_partner relabels the name in the text and the detail (the
    URL stays, for the source forget), forget_source takes the page out of the detail's sources; the restore of an
    archive taken before both holds the same transcript."""
    s, task_id, reply = answered(hub, instance, monkeypatch, f"When was {NAME} compiler 4.2.0 released?")
    url = reply["sources"][0]["url"]
    with closing(store.connect(instance)) as db:
        detail = json.loads(db.execute("SELECT detail FROM voice_segments WHERE task_id=? AND detail LIKE "
                                       "'%sources%' AND detail LIKE ?", (task_id, f"%{url}%")).fetchone()[0])
        assert NAME in json.dumps(detail)
        evidence.start_epoch(db, "e1", time.time())
        for i, bit in enumerate((0, 1, 0, 1)):
            evidence.observe(db, {"id": f"w{i}", "epoch": "e1", "channel": "word", "action": 0, "bit": bit,
                                  "root": NAME}, time.time())
        archive = checkpoints.create(db, instance, tmp_path / "cps", time.time())
        assert governance.forget_partner(db, NAME, time.time())["status"] == "forgotten"
        assert governance.forget_source(db, url, time.time())["status"] == "forgotten"
        live = voice_rows(db)
        assert NAME.lower() not in str(live).lower() and url not in str(live)
        assert any(json.loads(d).get("sources") for _, _, _, d, _ in live), "the other cited page stays"
        checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", time.time())
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert voice_rows(copy) == live


def said(hub, s, text, intent, n=1):
    """Type `text` in the conversation and wait for the n-th reply of `intent`; returns it."""
    hub.text(s, OWNER, text)
    return wait_for(lambda: (lambda found: found[n - 1]["reply"] if len(found) >= n else None)(
        [e for e in events(hub, s, kind="reply") if e["reply"]["intent"] == intent]))


def dangling(held):
    """Segments whose detail names what their conversation, or the individual, no longer holds: the line a reply
    answers (responding_to), the prompt it carried out or declined (confirmed_id: no segment of the conversation
    carries that confirm_id, or more than one does), the reply whose rest it says (resumes), the task a clarification
    quotes (quotes), the knowledge a list of what was learned names (knowledge)."""
    found = held.execute(
        "SELECT g.id, 'responding_to' FROM voice_segments g WHERE json_extract(g.detail,'$.responding_to') IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM voice_segments u WHERE u.session_id=g.session_id AND "
        "u.utterance=json_extract(g.detail,'$.responding_to'))").fetchall()
    found += held.execute(
        "SELECT g.id, 'confirmed_id' FROM voice_segments g WHERE json_extract(g.detail,'$.confirmed_id') IS NOT NULL "
        "AND (SELECT count(*) FROM voice_segments p WHERE p.session_id=g.session_id AND "
        "json_extract(p.detail,'$.confirm_id')=json_extract(g.detail,'$.confirmed_id')) <> 1").fetchall()
    found += held.execute(
        "SELECT g.id, 'resumes' FROM voice_segments g WHERE json_extract(g.detail,'$.resumes') IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM voice_segments u WHERE u.session_id=g.session_id AND "
        "u.utterance=json_extract(g.detail,'$.resumes'))").fetchall()
    found += held.execute(
        "SELECT g.id, 'quotes' FROM voice_segments g WHERE json_extract(g.detail,'$.quotes') IS NOT NULL "
        "AND NOT EXISTS (SELECT 1 FROM web_tasks t WHERE t.id=json_extract(g.detail,'$.quotes'))").fetchall()
    found += held.execute(
        "SELECT g.id, 'knowledge' FROM voice_segments g, json_each(g.detail,'$.knowledge') k "
        "WHERE json_valid(g.detail) AND NOT EXISTS (SELECT 1 FROM web_knowledge w WHERE w.id=k.value)").fetchall()
    return found


def test_forgetting_research_by_voice_takes_its_question_and_replies_and_keeps_the_rest(hub, instance, monkeypatch,
                                                                                         tmp_path):
    """Asked by voice, researched by the real worker, answered by the follower; then an unrelated turn, then "forget
    that research" and "confirm". The question, the reply that started the research, the answer (its text, detail
    with the cited URL, the task's id) and the confirmation quoting the question leave the conversation; the unrelated
    turn and the forget's own turns stay, nothing names a removed utterance, and the restore of an archive taken
    before the forget, and that archive rewritten, hold the same lines. Before the fix all of it stayed."""
    question = f"When was {NAME} compiler 4.2.0 released?"
    s, task_id, reply = answered(hub, instance, monkeypatch, question)
    url = reply["sources"][0]["url"]
    said(hub, s, "help", "help")
    asked = said(hub, s, "forget that research", "forget")
    assert question[:60] in asked["text"] and asked["confirm"]
    with closing(store.connect(instance)) as db:
        archive = checkpoints.create(db, instance, tmp_path / "cps", time.time())
        before = {u for (u,) in db.execute("SELECT utterance FROM voice_segments WHERE session_id=?", (s,))}
    said(hub, s, "confirm", "forget", n=2)
    with closing(store.connect(instance)) as db:
        live = voice_rows(db)
        kept = str(live)
        assert question not in kept and task_id not in kept and url not in kept and reply["text"][:40] not in kept
        assert db.execute("SELECT count(*) FROM web_tasks WHERE id=?", (task_id,)).fetchone()[0] == 0
        texts = [text for _, text, _, _, _ in live]
        assert "help" in texts and "forget that research" in texts and "confirm" in texts
        assert any(t.startswith("I forgot that research") for t in texts)
        assert not dangling(db)
        logged = json.loads(db.execute("SELECT effects FROM deletion_log WHERE target_kind='research' ORDER BY id DESC "
                                       "LIMIT 1").fetchone()[0])
        assert logged["transcript_lines_removed"] == len(before) - len(
            [u for u, *_ in live if u in before]) >= 4
        checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", time.time())
        checkpoints.rewrite_stale(db, time.time())
        checkpoints.restore(db, archive["id"], tmp_path / "rewritten.sqlite", time.time(), apply_tombstones=False)
    expected = [row for row in live if row[0] in before]
    for name in ("restored.sqlite", "rewritten.sqlite"):
        with closing(sqlite3.connect(tmp_path / name)) as copy:
            assert voice_rows(copy) == expected and not dangling(copy)


def test_a_question_sent_after_its_private_data_was_confirmed_goes_with_its_research(hub, instance):
    """The question named a private term, so sending it had to be confirmed: the reply that started the research
    answers the "confirm", not the question. The question goes with the research all the same, found by the hub's
    links (reply -> "confirm" -> the prompt it carried out -> the question the prompt answers), and so do the prompt
    and the "confirm": they are that research's exchange; the list of recent research that names only it goes too.
    The asking for that list, which quotes nothing, and an unrelated line stay. The forget's result says how many
    lines went."""
    from neuroscifi.webcortex import state
    question = f"Who maintains the {NAME} package registry?"
    with closing(store.connect(instance)) as db:
        state.set_config(db, {"private_terms": [NAME]}, time.time())
    s = start(hub)
    said(hub, s, "help", "help")
    prompt = said(hub, s, question, "research")
    assert prompt["confirm"] and question not in prompt["text"]
    started = said(hub, s, "confirm", "research", n=2)
    task_id = started["task_id"]
    listed = said(hub, s, "what have I been researching?", "history")
    assert question in listed["text"]
    with closing(store.connect(instance)) as db:
        out = governance.forget_research(db, task_id, time.time())
        live = str(voice_rows(db))
        assert out["effects"]["transcript_lines_removed"] == 5     # question, prompt, "confirm", start, the list
        assert question not in live and task_id not in live and prompt["text"] not in live
        assert "what have I been researching?" in live and "help" in live and not dangling(db)


def test_forgetting_a_conversation_never_waits_long_on_a_busy_file(instance):
    """L3: "forget this conversation" runs in the reply's thread. With the model-call ledger locked by another writer
    the forget still returns at once (the files beside the individual are waited for briefly, SHORT_WAIT); what it
    could not do stays recorded, and the regular sweep, once the ledger is free, clears the task's id."""
    from neuroscifi.webcortex import orchestrator
    with closing(store.connect(instance)) as db:
        sid = tx.start_session(db, "owner", "console:x1", "voice_text", time.time())
        task = orchestrator.submit(db, "Who maintains the okapi registry?", time.time(), origin="voice")
        tx.upsert(db, sid, "r1", speaker="neuroscifi", source="template", status="final", text="Looking.",
                  now=time.time(), task_id=task["id"], detail={"intent": "research"})
        Ledger(ledger_path(instance)).record({"at": time.time(), "purpose": "synthesis", "status": "ok",
                                              "task_id": task["id"]})
        with closing(sqlite3.connect(ledger_path(instance), isolation_level=None)) as other:
            other.execute("BEGIN EXCLUSIVE")
            started = time.monotonic()
            out = tx.forget_session(db, sid, now=time.time())
            waited = time.monotonic() - started
            other.execute("ROLLBACK")
        assert out["research_tasks_forgotten"] == [task["id"]] and waited < 2.0
        assert json.loads(db.execute("SELECT value FROM meta WHERE key=?",
                                     (governance.CLEANUP_KEY,)).fetchone()[0])["ledger"]
        governance.sweep(db, time.time())
        with closing(sqlite3.connect(ledger_path(instance))) as ledger:
            assert ledger.execute("SELECT task_id FROM calls").fetchall() == [(None,)]
        assert db.execute("SELECT 1 FROM meta WHERE key=?", (governance.CLEANUP_KEY,)).fetchone() is None


# ---- exact: the hub's links, the bridge's fixed wording (review 4, HIGH 1 and 2) ---------------------------------------

def segment_text(held, utterance_prefix, session):
    return [t for (t,) in held.execute("SELECT text FROM voice_segments WHERE session_id=? AND utterance LIKE ? ORDER "
                                       "BY seq", (session, utterance_prefix + "%"))]


def history_text(held, session):
    rows = held.execute("SELECT text FROM voice_segments WHERE session_id=? AND json_extract(detail,'$.intent')="
                        "'history'", (session,)).fetchall()
    return rows[0][0] if rows else None


@pytest.mark.parametrize("asked", [("who is bob", "who is bob smith"), ("Who is Bob?", "who is bob?"),
                                   ("research rust", "is trust in rust compilers justified"),
                                   ("Who is Bob", "Who is Bob (the singer)?")])
def test_forgetting_one_research_keeps_every_line_of_other_research(hub, instance, asked):
    """Two research questions, the first a word for word part of the second, or the same but for case, asked in one
    conversation, then the list of recent research. Forgetting the first takes its question, its reply and its line in
    the list; the second question, its reply and its line stay, and so does the list. Forgetting the second then takes
    the list too (no research is left in it), but never the asking for it. Before the fix a casefolded substring and a
    prefix decided, and forgetting the first took the second's question and the whole list."""
    s = start(hub)
    first = said(hub, s, asked[0], "research")
    second = said(hub, s, asked[1], "research", n=2)
    said(hub, s, "what have I been researching?", "history")
    with closing(store.connect(instance)) as db:
        objective = {t: o for t, o in db.execute("SELECT id, objective FROM web_tasks")}
        mine, other = objective[first["task_id"]], objective[second["task_id"]]
        assert f"- {mine} (" in history_text(db, s) and f"- {other} (" in history_text(db, s)
        governance.forget_research(db, first["task_id"], time.time())
        texts = [text for _, text, *_ in voice_rows(db)]
        assert asked[1] in texts and second["text"] in texts and asked[0] not in texts
        assert first["text"] not in texts and first["task_id"] not in str(voice_rows(db))
        listed = history_text(db, s).split("\n")
        assert f"- {other} (waiting to start)" in listed and f"- {mine} (waiting to start)" not in listed
        governance.forget_research(db, second["task_id"], time.time())
        texts = [text for _, text, *_ in voice_rows(db)]
        assert history_text(db, s) is None and "what have I been researching?" in texts
        assert asked[1] not in texts and not dangling(db)


SCENARIOS = {       # (first forgotten, second forgotten, forgets made before the archive; "late": B made after it)
    "A then B": ("A", "B", 0), "B then A": ("B", "A", 0), "A before the archive, B after": ("A", "B", 1),
    "B before the archive, A after": ("B", "A", 1), "both before the archive": ("A", "B", 2),
    "B created after the archive": ("A", "B", "late")}


@pytest.mark.parametrize("scenario", SCENARIOS)
def test_a_question_two_tasks_share_goes_with_the_last_live_restored_and_rewritten(hub, instance, tmp_path,
                                                                                    scenario):
    """Task A asked by voice, its private term confirmed (question -> prompt -> "confirm" -> reply), task B the same
    question asked at the console; then the list of recent research (a line for each), "forget that research" (a
    prompt quoting the question) and "no" (a declined confirmation quoting it). A's own exchange goes with A whatever B
    does (before the fix it stayed while B held the question, and for ever once B went first). The quoting lines stay
    while a task that existed when they were written holds the question, and go with the last one. The live file, the
    restore of the archive and the rewritten archive end with the same lines and contexts after every forget,
    whatever the order of the forgets and whether they, or B, came before or after the archive."""
    from neuroscifi.webcortex import orchestrator, state
    first, second, before = SCENARIOS[scenario]
    question = f"Who maintains the {NAME} package registry?"
    with closing(store.connect(instance)) as db:
        state.set_config(db, {"private_terms": [NAME]}, time.time())
    s = start(hub)
    said(hub, s, "help", "help")
    prompt = said(hub, s, question, "research")
    tasks = {"A": said(hub, s, "confirm", "research", n=2)["task_id"]}

    def console_task():
        with closing(store.connect(instance)) as db:
            return orchestrator.submit(db, question, time.time(), origin="cli",
                                       authorization=orchestrator.AUTHORIZED_DISCLOSURE)["id"]
    if before != "late":
        tasks["B"] = console_task()
    said(hub, s, "what have I been researching?", "history")
    said(hub, s, "forget that research", "forget")
    said(hub, s, "no", "deny")
    quoting = 5     # the list's "This conversation" line and one line per task, the forget prompt, the "no"

    def lines(held):
        return voice_rows(held) + held.execute("SELECT id, context FROM voice_sessions ORDER BY id").fetchall()

    def quoted(held):
        rows = voice_rows(held)
        return sum(text.count(question) for _, text, *_ in rows)

    def same(db, archive, n):
        live = lines(db)
        checkpoints.restore(db, archive["id"], tmp_path / f"restored{n}.sqlite", time.time())
        checkpoints.rewrite_stale(db, time.time())
        checkpoints.restore(db, archive["id"], tmp_path / f"rewritten{n}.sqlite", time.time(), apply_tombstones=False)
        for copy_name in (f"restored{n}.sqlite", f"rewritten{n}.sqlite"):
            with closing(sqlite3.connect(tmp_path / copy_name)) as copy:
                assert lines(copy) == live, (copy_name, n)

    with closing(store.connect(instance)) as db:
        archive = None
        if before in (0, "late"):
            archive = checkpoints.create(db, instance, tmp_path / "cps", time.time())
        if before == "late":
            tasks["B"] = console_task()
        for n, name in enumerate((first, second)):
            if archive is None and n == before:
                archive = checkpoints.create(db, instance, tmp_path / "cps", time.time())
            governance.forget_research(db, tasks[name], time.time())
            if n == 0:      # A's exchange (its question, its reply naming it) stays only while A does; the quoting
                assert (prompt["text"] in str(voice_rows(db))) == (name == "B")      # lines while B is there too
                assert quoted(db) == (0 if before == "late" else quoting + 2 * (name == "B"))
            if archive is not None:
                same(db, archive, n)
        if archive is None:
            same(db, checkpoints.create(db, instance, tmp_path / "cps", time.time()), 2)
        final = lines(db)
        assert question not in str(final) and prompt["text"] not in str(final) and NAME not in str(final)
        assert tasks["A"] not in str(final) and tasks["B"] not in str(final) and not dangling(db)
        texts = [text for _, text, *_ in voice_rows(db)]
        assert texts.count("help") == 1 and "what have I been researching?" in texts and "no" in texts


def test_a_question_confirmed_with_the_button_goes_with_its_research(hub, instance):
    """The Confirm button sends no line, so the reply that started the research answers none: the hub links it to the
    prompt it carried out (detail.confirmed_id = the prompt's confirm_id), and the prompt to the question. Forgetting
    the research takes the three; an unrelated line stays."""
    from neuroscifi.webcortex import state
    question = f"Who maintains the {NAME} package registry?"
    with closing(store.connect(instance)) as db:
        state.set_config(db, {"private_terms": [NAME]}, time.time())
    s = start(hub)
    said(hub, s, "help", "help")
    prompt = said(hub, s, question, "research")
    assert hub.confirm(s, OWNER, prompt["confirm"]["id"], True)["done"]
    started = wait_for(lambda: [e for e in events(hub, s, kind="reply") if e["reply"]["intent"] == "research" and
                                e["reply"]["task_id"]])[0]["reply"]
    with closing(store.connect(instance)) as db:
        detail = json.loads(db.execute("SELECT detail FROM voice_segments WHERE task_id=?",
                                       (started["task_id"],)).fetchone()[0])
        assert detail["confirmed_id"] == prompt["confirm"]["id"] and "responding_to" in detail
        assert governance.forget_research(db, started["task_id"], time.time())["effects"][
            "transcript_lines_removed"] == 3
        texts = [text for _, text, *_ in voice_rows(db)]
        assert question not in texts and prompt["text"] not in texts and "help" in texts and not dangling(db)


def test_a_transcript_written_before_the_hub_linked_confirmations_still_loses_the_question(instance):
    """A conversation the hub wrote before it linked a reply to the confirmation it carried out: the reply that started
    the research answers the spoken "confirm" (or, by the Confirm button, nothing). The prompt it carried out is the
    conversation's last one before it, the only one pending: that prompt and the question it answers go with the
    research; an earlier prompt about something else and its exchange stay."""
    from neuroscifi.webcortex import orchestrator
    ask = " (Say 'confirm' or press Confirm within 60 seconds.)"
    disclose = "That question contains private data (private_term). Send it to the web anyway?" + ask
    with closing(store.connect(instance)) as db:
        sid = tx.start_session(db, "owner", "console:x1", "voice_text", time.time())
        tasks = [orchestrator.submit(db, f"Who maintains the okapi registry {n}?", time.time(), origin="voice")["id"]
                 for n in range(2)]
        script = [("u1", "user", "Delete this conversation's transcript, please", None, {}),
                  ("r1", "neuroscifi", "Delete this conversation's transcript?" + ask, None,
                   {"intent": "forget", "responding_to": "u1"}),
                  ("u2", "user", "no", None, {}),
                  ("r2", "neuroscifi", "Not done: Delete this conversation's transcript?", None,
                   {"intent": "deny", "responding_to": "u2"}),
                  ("u3", "user", "Who maintains the okapi registry 0?", None, {}),
                  ("r3", "neuroscifi", disclose, None, {"intent": "research", "responding_to": "u3"}),
                  ("u4", "user", "confirm", None, {}),
                  ("r4", "neuroscifi", "I'm researching that now.", tasks[0],
                   {"intent": "research", "responding_to": "u4"}),
                  ("u5", "user", "Who maintains the okapi registry 1?", None, {}),
                  ("r5", "neuroscifi", disclose, None, {"intent": "research", "responding_to": "u5"}),
                  ("r6", "neuroscifi", "I'm researching that now.", tasks[1],
                   {"intent": "research", "responding_to": None})]
        for utterance, speaker, text, task, detail in script:
            tx.upsert(db, sid, utterance, speaker=speaker, source="asr" if speaker == "user" else "template",
                      status="final", text=text, now=time.time(), task_id=task, detail=detail)
        governance.forget_research(db, tasks[0], time.time())
        assert [u for u, *_ in voice_rows(db)] == ["u1", "r1", "u2", "r2", "u5", "r5", "r6"]
        governance.forget_research(db, tasks[1], time.time())
        assert [u for u, *_ in voice_rows(db)] == ["u1", "r1", "u2", "r2"]


def test_a_line_another_held_research_answers_too_stays_until_that_research_goes(instance, tmp_path):
    """Two replies of two research tasks answer one line of the owner (a continuation that started its own task):
    forgetting the first takes its reply and leaves the line, which the second still answers; forgetting the second
    takes the line too. The restore of an archive taken before both forgets ends the same."""
    from neuroscifi.webcortex import orchestrator
    with closing(store.connect(instance)) as db:
        sid = tx.start_session(db, "owner", "console:x1", "voice_text", time.time())
        first, second = (orchestrator.submit(db, q, time.time(), origin="voice")["id"]
                         for q in ("What is the zebu lifespan?", "How long do zebus live in captivity?"))
        tx.upsert(db, sid, "u1", speaker="user", source="asr", status="final", text="what is the zebu lifespan",
                  now=time.time())
        for utterance, task, intent in (("r1", first, "research"), ("r2", second, "continue_research")):
            tx.upsert(db, sid, utterance, speaker="neuroscifi", source="template", status="final", text="Looking.",
                      now=time.time(), task_id=task, detail={"intent": intent, "responding_to": "u1"})
        archive = checkpoints.create(db, instance, tmp_path / "cps", time.time())
        governance.forget_research(db, first, time.time())
        assert [u for u, *_ in voice_rows(db)] == ["u1", "r2"]
        governance.forget_research(db, second, time.time())
        assert voice_rows(db) == []
        checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", time.time())
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert voice_rows(copy) == []


# ---- review 5: what else a conversation said about forgotten research (H1, H2, M1, L1, L2) -----------------------

QUESTION = f"Who maintains the {NAME} package registry?"


def private_term(instance):
    from neuroscifi.webcortex import state
    with closing(store.connect(instance)) as db:
        state.set_config(db, {"private_terms": [NAME]}, time.time())


def console_task(instance, question=QUESTION):
    from neuroscifi.webcortex import orchestrator
    with closing(store.connect(instance)) as db:
        return orchestrator.submit(db, question, time.time(), origin="cli",
                                   authorization=orchestrator.AUTHORIZED_DISCLOSURE)["id"]


def asked_and_confirmed(hub, s, question=QUESTION):
    """Ask a question naming a private term and confirm sending it: the task's id."""
    assert reply_to(hub, s, question)["confirm"]
    started = reply_to(hub, s, "confirm")
    assert started["task_id"]
    return started["task_id"]


def forget_and_compare(instance, tmp_path, task_id, tag=""):
    """Archive, forget the research, then the restore of the archive and the archive rewritten: both hold exactly the
    live file's transcript (the archive's lines). Returns the live rows."""
    with closing(store.connect(instance)) as db:
        archive = checkpoints.create(db, instance, tmp_path / f"cps{tag}", time.time())
        before = {u for (u,) in db.execute("SELECT utterance FROM voice_segments")}
        governance.forget_research(db, task_id, time.time())
        live = voice_rows(db)
        assert not dangling(db)
        checkpoints.restore(db, archive["id"], tmp_path / f"restored{tag}.sqlite", time.time())
        checkpoints.rewrite_stale(db, time.time())
        checkpoints.restore(db, archive["id"], tmp_path / f"rewritten{tag}.sqlite", time.time(), apply_tombstones=False)
    for name in (f"restored{tag}.sqlite", f"rewritten{tag}.sqlite"):
        with closing(sqlite3.connect(tmp_path / name)) as copy:
            assert voice_rows(copy) == [row for row in live if row[0] in before] and not dangling(copy), name
    return live


@pytest.mark.parametrize("how", ["declined by voice", "declined with the button", "left to expire", "rate limited",
                                 "not sent from a Pocket device"])
def test_an_earlier_ask_that_started_no_task_goes_with_the_research(hub, instance, tmp_path, monkeypatch, how):
    """M1: the question was asked first without starting research (its private data's confirmation declined by voice
    or with the button, or let expire; the conversation's research limit; a Pocket device, which never sends private
    data), then asked again and confirmed. Forgetting that research takes the first ask too: the question, the reply
    to it, a declined confirmation's "Not done" and the "no" (linked to the prompt it declined), live, restored and
    rewritten alike; the unrelated line, and the "confirm" that found nothing waiting, stay. Before the fix the first
    question stayed verbatim."""
    from neuroscifi.voice import bridge as vbridge
    from .conftest import pocket_principal
    private_term(instance)
    s = start(hub)
    reply_to(hub, s, "help")
    if how == "not sent from a Pocket device":
        pocket = pocket_principal()
        p = start(hub, principal=pocket, device="pk12345", mic=False)
        refused = reply_to(hub, p, QUESTION, principal=pocket)
        assert refused["intent"] == "refused" and "not sent anywhere" in refused["text"]
    elif how == "rate limited":
        monkeypatch.setattr(vbridge, "CONVERSATION_RESEARCH_LIMIT", 1)
        assert reply_to(hub, s, "Who maintains the zebu registry?")["task_id"]
        assert reply_to(hub, s, QUESTION)["intent"] == "rate_limited"
        monkeypatch.setattr(vbridge, "CONVERSATION_RESEARCH_LIMIT", 8)
    else:
        if how == "left to expire":
            monkeypatch.setattr(vbridge, "CONFIRM_SECONDS", 0.05)
        prompt = reply_to(hub, s, QUESTION)
        assert prompt["confirm"]
        with closing(store.connect(instance)) as db:      # the question it asked, as a salted digest only
            detail = db.execute("SELECT detail FROM voice_segments WHERE json_extract(detail,'$.confirm_id')=?",
                                (prompt["confirm"]["id"],)).fetchone()[0]
            assert json.loads(detail)["asks"] == vbridge.asked_digest(db, QUESTION) and QUESTION not in detail
        if how == "declined by voice":
            assert reply_to(hub, s, "no")["intent"] == "deny"
        elif how == "declined with the button":
            hub.confirm(s, OWNER, prompt["confirm"]["id"], False)
            with closing(store.connect(instance)) as db:          # L2: the decline names the prompt it declined
                declined = wait_for(lambda: db.execute(
                    "SELECT detail FROM voice_segments WHERE json_extract(detail,'$.intent')='deny'").fetchone())
                assert json.loads(declined[0])["confirmed_id"] == prompt["confirm"]["id"]
        else:
            time.sleep(0.1)
            assert reply_to(hub, s, "confirm")["text"] == "There is nothing waiting for confirmation."
        monkeypatch.setattr(vbridge, "CONFIRM_SECONDS", 60.0)
    task_id = asked_and_confirmed(hub, s)
    live = forget_and_compare(instance, tmp_path, task_id)
    held = str(live)
    assert QUESTION not in held and NAME not in held and "private data" not in held, held
    texts = [text for _, text, *_ in live]
    assert texts.count("help") == 1
    if how == "left to expire":
        assert texts.count("confirm") == 1 and "There is nothing waiting for confirmation." in texts


def test_an_earlier_ask_stays_while_an_earlier_task_with_its_question_is_held(hub, instance, tmp_path):
    """The shared-question rule for an ask that started no task: research with the question was made at the console
    before the declined ask; forgetting the later research keeps the declined ask (it is the earlier research's too),
    forgetting the earlier one then takes it, live and in every copy."""
    private_term(instance)
    first = console_task(instance)
    s = start(hub)
    assert reply_to(hub, s, QUESTION)["confirm"]
    reply_to(hub, s, "no")
    later = asked_and_confirmed(hub, s)
    live = forget_and_compare(instance, tmp_path, later, "a")
    assert sum(text == QUESTION for _, text, *_ in live) == 1
    live = forget_and_compare(instance, tmp_path, first, "b")
    assert QUESTION not in str(live) and "private data" not in str(live)


@pytest.mark.parametrize("when", ["in the conversation", "in a later session", "written before the link"])
def test_a_clarification_quoting_the_question_goes_with_its_research(hub, instance, tmp_path, when):
    """H1a: "Is that version secure?" after a question naming no version gets a clarification quoting that question
    (the bridge's fixed wording, cut to 80 characters); the reply records which task it quotes. Forgetting the research
    takes it, also in a later session that carried the question over, and in a transcript written before the link
    (found by the wording alone, read back through the one reader); the owner's own "Is that version secure?" stays."""
    from neuroscifi.webcortex import intent as wintent
    question = ("When does the okapiqzq museum open on Sundays, and which of its halls stay closed during the winter "
                "season?")
    s = start(hub)
    asked = reply_to(hub, s, question)
    task_id = asked["task_id"]
    if when == "written before the link":
        clarify = wintent.followup("Is that version secure?", question)["clarify"]
        assert "…" in clarify
        with closing(store.connect(instance)) as db:
            tx.upsert(db, s, "u-old", speaker="user", source="typed", status="final", text="Is that version secure?",
                      now=time.time())
            tx.upsert(db, s, "r-old", speaker="neuroscifi", source="template", status="final", text=clarify,
                      now=time.time(), detail={"intent": "clarify", "responding_to": "u-old"})
    else:
        if when == "in a later session":
            hub.stop(s, OWNER)
            s = start(hub)
        clarify = reply_to(hub, s, "Is that version secure?")
        assert clarify["intent"] == "clarify" and question[:60] in clarify["text"]
        with closing(store.connect(instance)) as db:
            assert json.loads(db.execute("SELECT detail FROM voice_segments WHERE json_extract(detail,'$.intent')="
                                         "'clarify'").fetchone()[0])["quotes"] == task_id
    live = forget_and_compare(instance, tmp_path, task_id)
    assert question[:60] not in str(live) and task_id not in str(live)
    assert "Is that version secure?" in [text for _, text, *_ in live]


def finished(hub, instance, monkeypatch, s, question):
    """A spoken answer: researched by the real worker, delivered and spoken by the hub. (reply event, task id)."""
    done = researched(hub, instance, monkeypatch, s, question)
    assert done["turn"] and done["turn"]["sentences"] >= 2
    return done, done["reply"]["task_id"]


@pytest.mark.parametrize("what", ["an answer", "a list of recent research", "written before the link"])
def test_the_rest_of_an_interrupted_reply_goes_with_its_research(hub, instance, monkeypatch, tmp_path, what):
    """H1b: the owner interrupts a spoken reply and says "go on": the hub says the rest as a new reply. The rest of
    an answer carries its task and names the reply it continues, so it goes with the research; the rest of a list of
    recent research loses the sentence quoting the forgotten question, as the list does, and goes with the list; a
    rest written before the link is found by its exact text, the reply's sentences from where it was cut. "go on" and
    "Continuing where I stopped." stay. Before the fix the answer's sentences stayed readable."""
    s = start(hub)
    if what == "an answer":
        done, task_id = finished(hub, instance, monkeypatch, s, f"When was {NAME} compiler 4.2.0 released?")
        hub.interrupt(s, OWNER, done["turn"]["id"], 1, "barge_in")
        rest = reply_to(hub, s, "go on")
        assert rest["intent"] == "resume_speaking"
        said = wait_for(lambda: [e["reply"] for e in events(hub, s, kind="reply") if e["reply"]["intent"] ==
                                 "resume_speaking" and e["reply"]["task_id"] == task_id])[0]
        live = forget_and_compare(instance, tmp_path, task_id)
        assert said["text"] not in str(live) and done["reply"]["speech"][0] not in str(live)
    elif what == "a list of recent research":
        own = reply_to(hub, s, "Who maintains the zebuqzq package registry?")["task_id"]
        task_id = console_task(instance, "Who maintains the okapiqzq package registry?")
        # asked once: a question sent again while the first reply is slow (as the wait used to do, under load) is a
        # newer turn, whose reply takes the voice from the first, so the first list shown is not the one spoken
        hub.text(s, OWNER, "what have I been researching?")
        listed = wait_for(lambda: [e for e in events(hub, s, kind="reply") if e["reply"]["intent"] == "history"],
                          timeout=10)[0]
        assert listed["turn"]["sentences"] == 3
        hub.interrupt(s, OWNER, listed["turn"]["id"], 1, "barge_in")
        reply_to(hub, s, "go on")
        rest = wait_for(lambda: [e for e in events(hub, s, kind="reply") if e["reply"]["intent"] == "resume_speaking"
                                 and "earlier question" in e["reply"]["text"]])[0]
        assert rest["segment"]["detail"]["resumes"] == listed["turn"]["id"] and rest["reply"]["task_id"] is None
        live = forget_and_compare(instance, tmp_path, task_id, "a")
        assert "okapiqzq" not in str(live)                  # L2: nor in the list's spoken sentences
        assert "1 earlier question is on screen." in [text for _, text, *_ in live]
        live = forget_and_compare(instance, tmp_path, own, "b")
        assert "zebuqzq" not in str(live) and "earlier question" not in str(live)
    else:
        from neuroscifi.webcortex import orchestrator
        with closing(store.connect(instance)) as db:
            task_id = orchestrator.submit(db, "Who maintains the okapi registry?", time.time(), origin="voice")["id"]
            speech = ["Ann Example maintains the okapi registry.", "She took it over in 2024. It moved to Lyon."]
            for utterance, speaker, text, task, detail in (
                    ("r1", "neuroscifi", "\n".join(speech), task_id, {"intent": "research_result", "speech": speech}),
                    ("u2", "user", "go on", None, {}),
                    ("r3", "neuroscifi", "Continuing where I stopped.", None,
                     {"intent": "resume_speaking", "responding_to": "u2"}),
                    ("r4", "neuroscifi", "It moved to Lyon.", None, {"intent": "resume_speaking", "speech": ["x"]}),
                    ("r5", "neuroscifi", "She took it over in 2024. It moved to Lyon.", None,
                     {"intent": "resume_speaking", "speech": ["She took it over in 2024.", "It moved to Lyon."]})):
                tx.upsert(db, s, utterance, speaker=speaker, source="asr" if speaker == "user" else "template",
                          status="final", text=text, now=time.time(), task_id=task, detail=detail)
            tx.mark_interrupted(db, s, "r1", 1, time.time())
        live = forget_and_compare(instance, tmp_path, task_id)
        assert [u for u, *_ in live if u.startswith(("r", "u"))] == ["u2", "r3", "r4"]


LATER = {("news-three.example", "/q"): "The Quarnix toolkit version 7.1.0 was released on 3 October 2026.",
         ("tech-four.example", "/q"): "Quarnix toolkit version 7.1.0 was released on 3 October 2026 by its team."}


def test_what_was_learned_loses_the_forgotten_knowledge(hub, instance, monkeypatch, tmp_path):
    """H1c: two research tasks each teach one fact (the real worker); "what have you learned since yesterday" lists
    both and speaks the first as the example; the reply records the knowledge it lists. Forgetting the first research
    takes its line and the example (the head and the other line stay); forgetting the other fact takes the reply. A
    reply written before the link loses a line that is exactly a forgotten item's rendering. Live, restored and
    rewritten alike."""
    s = start(hub, mode="text_only", mic=False)
    first = researched(hub, instance, monkeypatch, s, f"When was {NAME} compiler 4.2.0 released?")["reply"]["task_id"]
    second = researched(hub, instance, monkeypatch, s, "When was Quarnix toolkit 7.1.0 released?", LATER,
                        "Quarnix toolkit")["reply"]["task_id"]
    learned = reply_to(hub, s, "what have you learned since yesterday")
    with closing(store.connect(instance)) as db:
        items = dict(db.execute("SELECT task_id, statement FROM web_knowledge"))
        lines = learned["text"].split("\n")[1:]
        tx.upsert(db, s, "r-old", speaker="neuroscifi", source="template", status="final", now=time.time(),
                  text="Since yesterday I added 2 items of knowledge and updated 0, from 2 finished research tasks.\n"
                       + "\n".join(lines), detail={"intent": "learned_since", "speech": []})
    assert len(items) == 2 and len(lines) == 2 and NAME in learned["speech"][1]
    live = forget_and_compare(instance, tmp_path, first, "a")
    assert items[first] not in str(live) and NAME not in str(live) and items[second] in str(live)
    with closing(store.connect(instance)) as db:
        kept = json.loads(db.execute("SELECT detail FROM voice_segments WHERE json_extract(detail,'$.intent')="
                                     "'learned_since' AND json_extract(detail,'$.knowledge') IS NOT NULL").fetchone()[0])
        assert kept["speech"] == [learned["speech"][0]] and len(kept["knowledge"]) == 1
        archive = checkpoints.create(db, instance, tmp_path / "cpsk", time.time())
        governance.forget_knowledge(db, kept["knowledge"][0], time.time())
        live = voice_rows(db)
        assert "Since yesterday" not in str(live) and not dangling(db)      # its research's own answer stays
        assert "what have you learned since yesterday" in [text for _, text, *_ in live]
        checkpoints.restore(db, archive["id"], tmp_path / "restoredk.sqlite", time.time())
    with closing(sqlite3.connect(tmp_path / "restoredk.sqlite")) as copy:
        assert voice_rows(copy) == live
    assert second


@pytest.mark.parametrize("first", ["an event poll", "a request for speech", "go on"])
def test_a_live_conversation_drops_what_a_forget_removed(hub, instance, monkeypatch, first):
    """H2: research is forgotten while its conversation is open, by another connection (as `nsf web forget`, the
    console or a worker do, in this process or another). At its next request, whichever comes first, the hub drops the
    buffered events and the spoken turn of that research: a client polling from the start gets neither the question
    nor the answer, the answer's audio is no longer served, and "go on" has nothing to continue and writes nothing
    back. The unrelated exchange stays. What a client received before the forget it keeps (the window that
    remains)."""
    s = start(hub)
    reply_to(hub, s, "help")
    question = f"When was {NAME} compiler 4.2.0 released?"
    done, task_id = finished(hub, instance, monkeypatch, s, question)
    hub.interrupt(s, OWNER, done["turn"]["id"], 1, "barge_in")
    received = json.dumps(hub.events(s, OWNER, 0, wait=0)["events"])
    assert question in received and done["reply"]["speech"][0] in received
    with closing(store.connect(instance)) as other:
        governance.forget_research(other, task_id, time.time())
    if first == "a request for speech":
        with pytest.raises(NotFound):
            hub.speech(s, OWNER, done["turn"]["id"], 1)
    elif first == "go on":
        assert hub.resume(hub.sessions[s]) is None
    shown = json.dumps(hub.events(s, OWNER, 0, wait=0)["events"])
    assert question not in shown and done["reply"]["speech"][0] not in shown and task_id not in shown
    assert "help" in shown
    with pytest.raises(NotFound):
        hub.speech(s, OWNER, done["turn"]["id"], 1)
    reply_to(hub, s, "go on")
    wait_for(lambda: [e for e in events(hub, s, kind="notice") if "nothing interrupted" in e["text"]])
    with closing(store.connect(instance)) as db:
        held = str(voice_rows(db))
        assert question not in held and done["reply"]["speech"][1] not in held and not dangling(db)


def test_no_reply_names_a_prompt_that_does_not_exist(hub, instance):
    """L1: "forget that research" confirmed by voice or with the button: the forget takes the prompt quoting the
    question, so the reply saying it was done names no prompt; a hand-off asked for with the button is no segment,
    so the spoken "confirm" that carries it out names none either."""
    s = start(hub)
    for confirm_by in ("voice", "button"):
        reply_to(hub, s, f"Who maintains the {confirm_by} registry?")
        prompt = reply_to(hub, s, "forget that research")
        if confirm_by == "voice":
            reply_to(hub, s, "confirm")
        else:
            hub.confirm(s, OWNER, prompt["confirm"]["id"], True)
    asked = hub.capture(s, OWNER, "request_handoff")
    assert asked["confirm"]
    assert reply_to(hub, s, "confirm")["intent"] == "handoff"
    with closing(store.connect(instance)) as db:
        done = wait_for(lambda: db.execute("SELECT detail FROM voice_segments WHERE text LIKE 'I forgot that%'")
                        .fetchall() if len(db.execute("SELECT 1 FROM voice_segments WHERE text LIKE 'I forgot that%'")
                                           .fetchall()) == 2 else None)
        assert all("confirmed_id" not in json.loads(d) for (d,) in done)
        assert not dangling(db) and "registry" not in str(voice_rows(db))


def test_a_kept_reply_loses_its_link_to_a_prompt_a_later_forget_removed(hub, instance, monkeypatch, tmp_path):
    """L2: "remember that" asks to accept the research's conclusion (a prompt quoting the question) and "confirm"
    carries it out ("I accepted 1 conclusion into memory.", linked to the prompt). Forgetting the research takes the
    prompt; the kept acceptance loses its link, live, restored and rewritten (before the fix it named a prompt that
    no longer existed)."""
    s, task_id, _ = answered(hub, instance, monkeypatch, f"When was {NAME} compiler 4.2.0 released?")
    assert reply_to(hub, s, "remember that")["confirm"]
    accepted = reply_to(hub, s, "confirm")
    assert accepted["text"] == "I accepted 1 conclusion into memory."
    live = forget_and_compare(instance, tmp_path, task_id)
    kept = [json.loads(detail) for _, text, _, detail, _ in live if text == accepted["text"]]
    assert kept and "confirmed_id" not in kept[0] and NAME not in str(live)


def test_a_live_conversation_drops_an_earlier_ask_of_forgotten_research(hub, instance):
    """H2 with M1: in an open conversation the question was asked, its private data's confirmation declined, then
    asked again and confirmed. Forgetting that research from another connection drops from the session's buffer
    both asks of the question (the declined one is tied to the research when it starts), so a client polling from
    the start no longer gets the question; the unrelated exchange stays."""
    private_term(instance)
    s = start(hub)
    reply_to(hub, s, "help")
    assert reply_to(hub, s, QUESTION)["confirm"]
    reply_to(hub, s, "no")
    task_id = asked_and_confirmed(hub, s)
    assert json.dumps(hub.events(s, OWNER, 0, wait=0)["events"]).count(QUESTION) >= 2
    with closing(store.connect(instance)) as other:
        governance.forget_research(other, task_id, time.time())
    shown = json.dumps(hub.events(s, OWNER, 0, wait=0)["events"])
    assert QUESTION not in shown and NAME not in shown and "help" in shown


def test_a_shared_question_keeps_a_clarification_without_its_link(hub, instance, tmp_path):
    """The clarification quotes a question that an earlier task, made at the console, also has: forgetting the
    conversation's own research keeps the clarification (it is the earlier task's too) without its link to the
    forgotten task; forgetting the earlier one then takes it."""
    question = "When does the okapiqzq museum open on Sundays?"
    first = console_task(instance, question)
    s = start(hub)
    later = reply_to(hub, s, question)["task_id"]
    assert later != first and reply_to(hub, s, "Is that version secure?")["intent"] == "clarify"
    live = forget_and_compare(instance, tmp_path, later, "a")
    kept = [json.loads(detail) for _, text, _, detail, _ in live if question in text]
    assert len(kept) == 1 and kept[0]["intent"] == "clarify" and "quotes" not in kept[0]
    live = forget_and_compare(instance, tmp_path, first, "b")
    assert question not in str(live)


def test_an_earlier_ask_written_before_the_link_goes_by_its_question(instance, tmp_path):
    """M1 in a transcript written before replies recorded the question an ask asked: a declined private-data prompt
    and a refusal are known by the line each answers, read as the bridge reads a research question and equal to the
    forgotten task's question exactly. Both asks go with that research; an ask of another question stays, and so do
    the "no" and its "Not done", which a transcript of that time did not link to the prompt."""
    from neuroscifi.webcortex import orchestrator
    ask = " (Say 'confirm' or press Confirm within 60 seconds.)"
    disclose = "That question contains private data (private_term). Send it to the web anyway?" + ask
    with closing(store.connect(instance)) as db:
        sid = tx.start_session(db, "owner", "console:x1", "voice_text", time.time())
        script = [("u1", "user", QUESTION, None, {}),
                  ("r1", "neuroscifi", disclose, None, {"intent": "research", "responding_to": "u1"}),
                  ("u2", "user", "no", None, {}),
                  ("r2", "neuroscifi", "Not done: That question contains private data (private_term). Send it to "
                                       "the web anyway?", None, {"intent": "deny", "responding_to": "u2"}),
                  ("u3", "user", QUESTION, None, {}),
                  ("r3", "neuroscifi", "Web research is not available: web access is off", None,
                   {"intent": "refused", "responding_to": "u3"}),
                  ("u4", "user", "Who maintains the zebu registry?", None, {}),
                  ("r4", "neuroscifi", "Web research is not available: web access is off", None,
                   {"intent": "refused", "responding_to": "u4"})]
        for utterance, speaker, text, task, detail in script:
            tx.upsert(db, sid, utterance, speaker=speaker, source="asr" if speaker == "user" else "template",
                      status="final", text=text, now=time.time(), detail=detail)
        task = orchestrator.submit(db, QUESTION, time.time(), origin="cli",
                                   authorization=orchestrator.AUTHORIZED_DISCLOSURE)["id"]
    live = forget_and_compare(instance, tmp_path, task)
    assert [u for u, *_ in live] == ["u2", "r2", "u4", "r4"]


# ---- review 6 H-1: a client's poll after a prune waits instead of asking again at once ----------------------------

def pruned_session(hub, instance):
    """A conversation whose research is forgotten from another connection; returns (session, the cursor of a client
    that had received only the first event, the session's own count)."""
    s = start(hub)
    task_id = reply_to(hub, s, "Who maintains the okapiqzq package registry?")["task_id"]
    with closing(store.connect(instance)) as other:
        governance.forget_research(other, task_id, time.time())
    return s, 0, hub.sessions[s].seq


@pytest.mark.parametrize("cursor", ["the last event received", "the server's seq"])
def test_a_client_polling_after_a_prune_waits_instead_of_asking_again_at_once(hub, instance, cursor):
    """The client's loop (voice-client.mjs _poll, replayed): the events newer than its cursor were all removed by a
    forget before it received them. Whether it keeps its cursor at the last event it got (clients before review 6) or
    moves it to the response's seq (now), each poll waits for its deadline: a handful of requests in a second and a
    half, where the server used to answer [] at once (1.9 million requests in 3 s)."""
    s, since, count = pruned_session(hub, instance)
    assert count > since
    asked, started = 0, time.monotonic()
    while time.monotonic() - started < 1.5:
        r = hub.events(s, OWNER, since, wait=0.5)
        asked += 1
        for e in r["events"]:
            since = max(since, e["seq"])
        if cursor == "the server's seq":
            since = max(since, r["seq"])
    assert asked <= 5, asked


def test_a_real_event_after_a_prune_still_arrives_at_once_and_closing_wakes_the_wait(hub, instance):
    """After the prune a waiting poll still returns the next real event as soon as it comes, and closing the hub
    wakes a poll that waits, as before."""
    s, since, _ = pruned_session(hub, instance)
    got = {}

    def poll(key, wait):
        started = time.monotonic()
        got[key] = (hub.events(s, OWNER, since, wait=wait)["events"], time.monotonic() - started)
    waiter = threading.Thread(target=poll, args=("event", 10.0))
    waiter.start()
    time.sleep(0.3)
    hub.text(s, OWNER, "help")
    waiter.join(5)
    events_, took = got["event"]
    assert events_ and took < 3.0
    since = hub.sessions[s].seq
    waiter = threading.Thread(target=poll, args=("closed", 10.0))
    waiter.start()
    time.sleep(0.3)
    hub.close()
    waiter.join(5)
    assert not waiter.is_alive() and got["closed"][1] < 3.0


def test_the_voice_clients_cursor_follows_the_servers_count():
    """tests/js/voice_events_check.mjs under node: the client moves its cursor to the response's seq (not after a
    forgotten conversation moved it to a fresh session in the same batch)."""
    import shutil
    import subprocess
    from pathlib import Path
    node = shutil.which("node")
    assert node, "node runs the voice client's checks"
    check = Path(__file__).resolve().parents[1] / "js" / "voice_events_check.mjs"
    out = subprocess.run([node, str(check)], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and "voice events check ok" in out.stdout, out.stdout + out.stderr


# ---- review 6 M-3: a forget during a reply's delivery, at every point between reading and writing ----------------

ANSWER = ["The Okapiqzq registry is maintained by Ann Example.", "Ann Example took over the Okapiqzq registry in 2024."]


def complete(instance, task_id):
    """The task finished with an answer (the worker's write, as the follower then reads it)."""
    result = {"answer": [{"text": a, "citations": [1], "status": "supported"} for a in ANSWER],
              "sources": [{"n": 1, "url": "http://a.example/x", "domain": "a.example", "title": "t"}],
              "reasoning": {"status": "model", "generated_by": "model:x",
                            "answer": [{"text": a, "citations": [1]} for a in ANSWER]}}
    with closing(store.connect(instance)) as db, store.write(db):
        db.execute("UPDATE web_tasks SET status='completed', result=?, finished_at=? WHERE id=?",
                   (json.dumps(result), time.time(), task_id))


def forget_now(instance, task_id):
    with closing(store.connect(instance)) as other:
        return governance.forget_research(other, task_id, time.time())["status"]


@pytest.mark.parametrize("point", ["after the follower read the answer", "while the reply's context is written",
                                   "before the reply is written", "after it is written, before it is shown"])
def test_a_forget_during_an_answers_delivery_leaves_nothing_of_it(hub, instance, monkeypatch, point):
    """M-3: the owner forgets the research (from the console: another connection) while the follower delivers its
    answer, at each point between the follower's last read of the task and the reply reaching the client. Whatever
    the point, the transcript holds neither the answer, the task's id nor the question asked, the session's context
    names no forgotten task, and a client polling from the start gets none of it. Before the fix the answer was
    written with the task's id and stayed for good (a second forget found nothing)."""
    from neuroscifi.voice import bridge as vbridge, hub as vhub
    monkeypatch.setattr(vhub, "FOLLOW_POLL", 0.05)
    question = "Who maintains the okapiqzq package registry?"
    s = start(hub)
    task_id = reply_to(hub, s, question)["task_id"]
    fired = []

    def once():
        if not fired:
            fired.append(forget_now(instance, task_id))
    if point == "after the follower read the answer":
        real = vbridge.compose_answer
        monkeypatch.setattr(vhub.vbridge, "compose_answer", lambda task, *a, **k: (once(), real(task, *a, **k))[1])
    elif point == "while the reply's context is written":
        real = tx.update_session

        def update(db, sid, now, **kw):
            if (kw.get("context") or {}).get("last_task_id") == task_id:
                once()
            return real(db, sid, now, **kw)
        monkeypatch.setattr(vhub.tx, "update_session", update)
    elif point == "before the reply is written":
        real = tx.upsert

        def upsert(db, sid, utterance, **kw):
            if kw.get("task_id") == task_id and (kw.get("detail") or {}).get("intent") == "research_result":
                once()
            return real(db, sid, utterance, **kw)
        monkeypatch.setattr(vhub.tx, "upsert", upsert)
    else:
        real = hub._link_events

        def link(s_, refs, responding_to=None, confirmed=None):
            if ("task", task_id) in refs and responding_to is None:       # the follower's delivery
                once()
            return real(s_, refs, responding_to, confirmed)
        monkeypatch.setattr(hub, "_link_events", link)
    complete(instance, task_id)
    wait_for(lambda: fired, timeout=10)
    time.sleep(0.5)
    assert fired == ["forgotten"]
    shown = json.dumps(hub.events(s, OWNER, 0, wait=0)["events"])
    with closing(store.connect(instance)) as db:
        held = str(voice_rows(db)) + str(db.execute("SELECT context FROM voice_sessions").fetchall())
    for what in (ANSWER[0], task_id, question):
        assert what not in held, (what, held)
        assert what not in shown, (what, shown)
    if point != "after it is written, before it is shown":      # a reply refused before it is written is not spoken
        assert not any("Ann Example" in said for said in hub.fake.tts.spoken), hub.fake.tts.spoken


def test_a_list_of_what_was_learned_written_after_a_knowledge_forget_leaves_its_line_out(hub, instance, monkeypatch):
    """M-3 for knowledge: "what have you learned since yesterday" reads two items; one is forgotten (another
    connection) before the reply is written. The reply is written without that item's line or example, and its link
    to the item is gone, in the transcript and in what a client gets."""
    from neuroscifi.voice.bridge import Bridge
    s = start(hub, mode="text_only", mic=False)
    researched(hub, instance, monkeypatch, s, f"When was {NAME} compiler 4.2.0 released?")
    researched(hub, instance, monkeypatch, s, "When was Quarnix toolkit 7.1.0 released?", LATER, "Quarnix toolkit")
    with closing(store.connect(instance)) as db:
        first, statement = db.execute("SELECT id, statement FROM web_knowledge ORDER BY id").fetchone()
    real = Bridge._learned_since

    def learned(self, db, principal, ctx, arg):
        reply = real(self, db, principal, ctx, arg)
        with closing(store.connect(instance)) as other:
            governance.forget_knowledge(other, first, time.time())
        return reply
    monkeypatch.setattr(Bridge, "_learned_since", learned)
    shown = reply_to(hub, s, "what have you learned since yesterday")
    assert statement not in json.dumps(shown) and "Quarnix" in shown["text"]
    time.sleep(0.3)
    with closing(store.connect(instance)) as db:
        listed = db.execute("SELECT text, detail FROM voice_segments WHERE json_extract(detail,'$.intent')="
                            "'learned_since'").fetchall()
        assert len(listed) == 1 and statement not in listed[0][0] and NAME not in listed[0][1]
        assert first not in json.loads(listed[0][1])["knowledge"] and not dangling(db)
    learned_events = [e for e in hub.events(s, OWNER, 0, wait=0)["events"]
                      if (e.get("reply") or {}).get("intent") == "learned_since"]
    assert learned_events and statement not in json.dumps(learned_events)   # (its research's own answer stays)


def test_a_transcript_line_of_forgotten_research_is_repaired_by_the_next_sweep_and_in_a_restore(instance, tmp_path):
    """M-3 repair: an answer written with a forgotten task's id (by a build before the write was checked: written
    here straight into the table), with the question it answered. The next sweep takes both, as the forget would
    have; the restore of an archive that holds them leaves them out too. The rest of the conversation stays."""
    from neuroscifi.webcortex import orchestrator
    with closing(store.connect(instance)) as db:
        sid = tx.start_session(db, "owner", "console:x1", "voice_text", time.time())
        task_id = orchestrator.submit(db, "Who maintains the okapi registry?", time.time(), origin="voice")["id"]
        governance.forget_research(db, task_id, time.time())
        tx.upsert(db, sid, "u0", speaker="user", source="typed", status="final", text="help", now=time.time())
        with store.write(db):
            for seq, (utterance, speaker, text, task, detail) in enumerate((
                    ("u1", "user", "Who maintains the okapi registry?", None, {}),
                    ("r1", "neuroscifi", "Ann Example maintains it.", task_id,
                     {"intent": "research_result", "responding_to": "u1"})), start=2):
                db.execute("INSERT INTO voice_segments(session_id,utterance,seq,speaker,source,status,authority,"
                           "text,detail,task_id,started_at,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (sid, utterance, seq, speaker, "typed" if speaker == "user" else "template", "final",
                            "user_typed" if speaker == "user" else "authoritative", text, json.dumps(detail), task,
                            time.time(), time.time(), time.time()))
        archive = checkpoints.create(db, instance, tmp_path / "cps", time.time())
        swept = governance.sweep(db, time.time())
        assert swept["transcript_lines_repaired"] == 2
        assert [u for u, *_ in voice_rows(db)] == ["u0"]
        checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", time.time())
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert [u for u, *_ in voice_rows(copy)] == ["u0"]


# ---- review 7 M1: "forget this conversation" leaves nothing of it in the hub's memory -------------------------------

def forgotten_conversation(hub):
    """A spoken turn holding a secret, then "forget this conversation", confirmed. Returns (old id, new id, the
    cursor a client had before the forget, the answer's turn id)."""
    s = start(hub)
    said_secret = reply_to(hub, s, "status report. My PIN is 4417")
    cursor = hub.events(s, OWNER, 0, wait=0)["seq"]
    prompt = reply_to(hub, s, "forget this conversation")
    hub.confirm(s, OWNER, prompt["confirm"]["id"], True)
    new = wait_for(lambda: hub.aliases.get(s))
    turn = next((e["turn"]["id"] for e in hub.events(new, OWNER, 0, wait=0)["events"] if e.get("turn")), None)
    return s, new, cursor, said_secret, turn



def words(value):
    """Every string in a served value, joined: where a transcript could leak. Numbers are left out: a time such as
    1797030020.6441708 holds the digits 4417 (CI run 48891430194) without saying anything."""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return " ".join(words(k) + " " + words(v) for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return " ".join(words(v) for v in value)
    return ""


@pytest.mark.parametrize("cursor", ["the old cursor", "the server's seq"])
def test_a_forgotten_conversation_is_not_served_from_the_hubs_memory(hub, instance, cursor):
    """M1 (rv7 conv_forget_buffer2): after "forget this conversation" the fresh session's events from 0 hold nothing
    of it (before: the secret line and every reply, with 0 copies in the database); the old id answers only with the
    move to the fresh session, whatever the cursor; a client keeping either cursor rule ends on the fresh session at
    once and then waits (no loop), and sees no old line; "go on" has nothing to say and no old turn's audio is
    served."""
    s, new, before, _, turn = forgotten_conversation(hub)
    fresh = hub.events(new, OWNER, 0, wait=0)
    assert "4417" not in words(fresh) and all(e["seq"] > before for e in fresh["events"])
    for since in (0, before, before + 100):
        moved = hub.events(s, OWNER, since, wait=0)
        assert [e["type"] for e in moved["events"]] == ["forgotten"] and moved["events"][0]["new_session"] == new
    session, since, asked, seen, started = s, before, 0, [], time.monotonic()
    while time.monotonic() - started < 1.5:                 # voice-client.mjs _poll, either cursor rule
        r = hub.events(session, OWNER, since, wait=0.5)
        asked += 1
        moved_to = None
        for e in r["events"]:
            since = max(since, e["seq"])
            seen.append(json.dumps(e))
            if e["type"] == "forgotten":
                moved_to, since = e["new_session"], 0
        if moved_to:
            session = moved_to
        elif cursor == "the server's seq":
            since = max(since, r["seq"])
    assert session == new and asked <= 6 and "4417" not in "".join(seen), (asked, session)
    assert hub.resume(hub.sessions[new]) is None
    reply_to(hub, new, "go on")
    assert "4417" not in words(hub.events(new, OWNER, 0, wait=0))
    if turn is not None:
        with pytest.raises(NotFound):
            hub.speech(new, OWNER, turn, 0)
    with closing(store.connect(instance)) as db:
        assert db.execute("SELECT count(*) FROM voice_segments WHERE text LIKE '%4417%'").fetchone()[0] == 0


def test_the_old_conversations_spoken_reply_is_not_served_after_its_forget(hub, instance):
    """M1: the reply to the secret line was spoken (voice mode): after the forget no sentence of it is served, by the
    old or the fresh id, and nothing is pending."""
    s = start(hub)
    hub.text(s, OWNER, "status report. My PIN is 4417")
    spoken = wait_for(lambda: [e for e in events(hub, s, kind="reply") if e.get("turn")])[0]["turn"]["id"]
    prompt = reply_to(hub, s, "forget this conversation")
    hub.confirm(s, OWNER, prompt["confirm"]["id"], True)
    new = wait_for(lambda: hub.aliases.get(s))
    for sid in (s, new):
        with pytest.raises(NotFound):
            hub.speech(sid, OWNER, spoken, 0)
    assert hub.sessions[new].pending is None and hub.sessions[new].turns == {}


def test_a_poll_waiting_on_the_conversation_when_it_is_forgotten_is_moved_only(hub):
    """M1 (rv7 hub_http2): a client's polls of the conversation, waiting while it is forgotten, end with the move to
    the fresh session and never hand out the fresh session's own events under the old id (nor any line of the
    forgotten conversation): before the fix a waiting poll was given the fresh buffer's notice."""
    s = start(hub)
    reply_to(hub, s, "status report. My PIN is 4417")
    cursor = hub.events(s, OWNER, 0, wait=0)["seq"]
    prompt = reply_to(hub, s, "forget this conversation")
    cursor = hub.events(s, OWNER, cursor, wait=0)["seq"]
    answers = []

    def client():
        since = cursor
        for _ in range(6):
            r = hub.events(s, OWNER, since, wait=3)
            answers.append(r)
            if any(e["type"] == "forgotten" for e in r["events"]):
                return
            since = max([since, r["seq"], *(e["seq"] for e in r["events"])])
    waiting = threading.Thread(target=client)
    waiting.start()
    time.sleep(0.2)
    hub.confirm(s, OWNER, prompt["confirm"]["id"], True)
    waiting.join(20)
    served = [e for r in answers for e in r["events"]]
    assert served[-1]["type"] == "forgotten" and served[-1]["new_session"] == hub.aliases[s], served
    assert "4417" not in words(served) and "transcript was deleted" not in json.dumps(served)


def forget_conversation(hub, sid):
    prompt = reply_to(hub, sid, "forget this conversation")
    hub.confirm(sid, OWNER, prompt["confirm"]["id"], True)
    return wait_for(lambda: hub.aliases.get(sid))


def test_after_two_forgets_the_first_id_moves_to_the_current_session(hub):
    """Review 8 L3 (rv8 m1_edges b): two forgets in a row; a client still on the first id is moved to the current
    session (before: "voice session not found"), and so is one on the second."""
    first = start(hub)
    second = forget_conversation(hub, first)
    third = forget_conversation(hub, second)
    for sid in (first, second):
        moved = hub.events(sid, OWNER, 0, wait=0)["events"]
        assert [(e["type"], e["new_session"]) for e in moved] == [("forgotten", third)], (sid, moved)
    assert hub.session(first, OWNER).id == third


def test_moves_are_dropped_when_the_session_they_lead_to_ends(hub):
    """Review 8 L4 (rv8 m1_edges d): the hub keeps a forgotten conversation's move only while the session it leads to
    lives; once that ends, the old ids answer as any unknown id does, and nothing of them is held."""
    first = start(hub)
    second = forget_conversation(hub, first)
    third = forget_conversation(hub, second)
    hub.stop(third, OWNER)
    assert hub.aliases == {} and hub.moved == {}
    for sid in (first, second, third):
        with pytest.raises(NotFound):
            hub.events(sid, OWNER, 0, wait=0)
