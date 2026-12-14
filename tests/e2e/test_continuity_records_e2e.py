"""Continuity built from real records, on the real console page (V1 K2, P-a, P-d; spec 5.5), in Chromium under the
real CSP. No answer is stubbed: the records are written as the product writes them and the server answers.

- "What changed since we last looked?" asked in the ask box: the server builds the what-changed record from the
  project's task, the item it used and a later source that changes it; the line says the server's sentence and the
  revision form shows the decisive fact as not settled (nobody accepted it).
- A research the owner cancels: the line says what was kept and offers Continue and Discard; Discard asks first and
  then forgets it (POST /api/web/tasks/<id>/discard); nothing is queued.
- An action cut off midway (the nervous loop's real crash, as tests/nervous/test_v1_n2_reconcile.py makes it): the
  line offers "Continue: read the place back first" and Discard; Discard answers its question no, and nothing starts.
Expected words come from the spec and the records, not from the page."""
from contextlib import closing
from pathlib import Path
import sys
import time

import pytest
from playwright.sync_api import expect

from neuroscifi.instance import store
from neuroscifi.webcortex import claims, knowledge, orchestrator, premises, projects, state, text, whatchanged
from test_console_uat import Uat

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nervous"))
DEADLINE = "The Atlas report deadline is 14 March 2027."
CHANGED = "The Atlas report deadline is 21 March 2027."
ASKED = "When is the Atlas report deadline?"
KESTREL = "What is the latest Kestrel release?"


@pytest.fixture
def console(tmp_path):
    u = Uat(tmp_path)
    yield u
    u.close()


def line(page):
    return page.locator("#askStatus")


def action(page, name):
    return page.locator("#askBar .ask-actions button[data-action]", has_text=name)


def ask(page, words):
    page.locator("#askObjective").fill(words)
    page.locator("#askBtn").click()


def atlas(db, now):
    """Project atlas: a finished task that used the accepted deadline, then a monitor's source that changes it."""
    held = knowledge.assert_fact(db, DEADLINE, now - 3000, project="atlas")["id"]
    subject = orchestrator.submit(db, ASKED, now - 2500, origin="console", project="atlas")["id"]
    monitor = orchestrator.submit(db, "Atlas news", now - 1500, origin="monitor:1")["id"]
    url = "https://wire.example/atlas/1"
    with store.write(db):
        state.update_task(db, subject, now - 2000, status="completed", stage=None, finished_at=now - 2000)
        premises.record_task(db, subject, {"memory": {"knowledge_ids": [held]}})
        sid = db.execute("INSERT INTO web_sources(task_id,url,canonical_url,domain,kind,published_at,retrieved_at,"
                         "retrieval_mode,content_sha256,created_at) VALUES(?,?,?,'wire.example','page',?,?,'live',?,?)",
                         (monitor, url, url, now - 1400, now - 1340, "1" * 64, now - 1400)).lastrowid
        db.execute("INSERT INTO web_claims(id,task_id,source_id,text,key,kind,polarity,claim_values,source_url,domain,"
                   "retrieved_at,event_at,sentence_index,created_at) VALUES(?,?,?,?,?,'statement',?,?,?,"
                   "'wire.example',?,NULL,0,?)",
                   ("a" * 24, monitor, sid, CHANGED, claims.claim_key(CHANGED), claims.polarity(CHANGED),
                    state.dumps(text.values(CHANGED)), url, now - 1340, now - 1400))
        projects.remember(db, "console", now - 1000, project="atlas")
    return subject


def test_what_changed_is_built_by_the_server_and_drawn_through_the_revision_form(console, new_page):
    now = time.time()
    with closing(console.db()) as db:
        subject = atlas(db, now)
        expected = whatchanged.build(db, subject, now)          # the server's own builder, over the same records
    assert expected["decisive_fact"]["settled"] is False and expected["decisive_fact"]["value"]["statement"] == CHANGED
    page = new_page(1440, 900)
    page.goto(console.url)
    expect(page.locator(".ask-context")).to_have_text("Project: atlas")
    ask(page, "What changed since we last looked?")
    expect(line(page)).to_have_text(expected["sentence"])
    frame = page.locator("#askBar #continuityFrame")
    expect(frame).to_have_attribute("data-form", "revision")
    decisive = frame.locator("li[data-field='decisive_fact']")
    expect(decisive).to_have_attribute("data-settled", "false")
    expect(decisive).to_contain_text(CHANGED)
    expect(decisive).to_contain_text("(not settled)")
    with closing(console.db()) as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 2           # nothing was queued
    assert not page.problems, page.problems


def test_a_cancelled_research_is_discarded_after_the_owner_confirms(console, new_page):
    page = new_page(1440, 900)
    page.goto(console.url)
    ask(page, KESTREL)
    expect(line(page)).to_contain_text("Research queued")
    action(page, "Cancel").click()
    expect(line(page)).to_have_text(f"“{KESTREL}” stopped before it finished. Kept: nothing it had found. "
                                    "Nothing restarts by itself.", timeout=15_000)
    action(page, "Discard").click()
    dialog = page.locator("#confirmDialog")
    expect(dialog).to_be_visible()
    expect(page.locator("#confirmText")).to_have_text(f"“{KESTREL}” and what it kept are forgotten: its sources read "
                                                      "and its findings. Nothing restarts. This cannot be undone.")
    page.locator("#confirmOk").click()
    expect(line(page)).to_have_text(f"“{KESTREL}” was discarded: what it had kept is forgotten.")
    with closing(console.db()) as db:
        assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0          # forgotten; none queued
        assert db.execute("SELECT count(*) FROM deletion_log WHERE target_kind='research'").fetchone()[0] == 1
    assert not page.problems, page.problems


def test_an_action_cut_off_midway_offers_continue_or_discard_and_discard_starts_nothing(console, new_page, tmp_path):
    import test_v1_n2_reconcile as n2
    from nervous_loopkit import grant

    ws = tmp_path / "ws"
    ws.mkdir()
    (ws / "notes.txt").write_text("hello")
    with closing(console.db()) as db:
        grant(db, environment="files", scope_value=str(ws), risk_max="persistent")
        task_id, qid, _ = n2.cut_off_task(db, console.path, lands=False)
    page = new_page(1440, 900)
    page.goto(console.url)
    expect(line(page)).to_have_text(f"Pick up where you stopped: “{n2.OBJECTIVE}” (stopped).")
    action(page, "Pick up").click()
    expect(line(page)).to_contain_text(f"“{n2.OBJECTIVE}” stopped before it finished. Kept: ")
    expect(action(page, "Continue: read the place back first")).to_have_count(1)
    expect(action(page, "Discard")).to_have_count(1)
    action(page, "Discard").click()
    with closing(console.db()) as db:
        deadline = time.monotonic() + 10
        while db.execute("SELECT resolved_at FROM pending WHERE id=?", (qid,)).fetchone()[0] is None:
            assert time.monotonic() < deadline, "the question was not answered"
            time.sleep(0.1)
        assert db.execute("SELECT count(*) FROM web_tasks WHERE parent_id=?", (task_id,)).fetchone()[0] == 0
        assert db.execute("SELECT count(*) FROM web_events WHERE task_id=? AND kind='decision' AND "
                          "json_extract(detail, '$.continue')='declined'", (task_id,)).fetchone()[0] == 1
    assert (ws / "notes.txt").read_text() == "hello" and not (ws / "ideas.txt").exists()   # nothing was done
    assert not page.problems, page.problems


def test_a_voice_answer_links_to_its_report(console, new_page):
    """P-d "a voice answer links to its report": a question typed in Voice (speech services out of reach here, so the
    reply is text only) is queued as research; the reply names its task, and "Open its report" opens that report."""
    import nav

    page = new_page(1440, 900)
    failed = []         # speech is out of reach here (nsf_nospeech): the reply's audio is refused, its text stays
    page.on("response", lambda r: failed.append(r.url.split("?")[0].split("/api/")[-1]) if r.status >= 400 else None)
    page.goto(console.url)
    nav.go(page, "voice")
    page.locator("#nsfvText").fill(KESTREL)
    page.locator("#nsfvText").press("Enter")
    link = page.locator(".nsfv-transcript button[data-task]", has_text="Open its report")
    expect(link).to_have_count(1, timeout=20_000)
    with closing(console.db()) as db:
        (task_id,), = db.execute("SELECT id FROM web_tasks WHERE objective=?", (KESTREL,)).fetchall()
    expect(link).to_have_attribute("data-task", task_id)                 # the reply's own task, from the records
    link.click()
    expect(page.locator("html[data-view='research']")).to_have_count(1)
    expect(page.locator("#report .question")).to_have_text(KESTREL)
    assert set(failed) <= {"voice/speech"}, failed
    assert len(page.problems) == len(failed), page.problems
