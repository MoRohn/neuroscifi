"""Cognitive Voice Bridge: intent parsing, routing through the research path, authorisation and confirmation."""
from contextlib import closing
import json
import time

import pytest

from neuroscifi.instance import store
from neuroscifi.voice import bridge as vbridge, commands
from neuroscifi.webcortex import orchestrator, state as wstate

from .conftest import OWNER, pocket_principal


@pytest.mark.parametrize("text,kind,arg", [
    ("Stop.", "stop_speaking", None),
    ("stop speaking but keep researching", "stop_speaking", None),
    ("Be quiet please", "stop_speaking", None),
    ("Go on.", "resume_speaking", None),
    ("Cancel the research", "cancel_research", None),
    ("Show me the evidence.", "show_evidence", None),
    ("Remember these conclusions", "remember", None),
    ("What have you learned since yesterday?", "learned_since", "yesterday"),
    ("Explain that more simply.", "simpler", None),
    ("Continue the previous investigation", "continue_research", None),
    ("Switch to text only.", "mode", "text_only"),
    ("Text replies only", "mode", "voice_in_text_out"),
    ("Speak your answers", "mode", "voice_text"),
    ("Forget this conversation", "forget", "conversation"),
    ("Forget the last research", "forget", "research"),
    ("Turn on autonomous research", "enable_autonomy", None),
    ("Disable autonomy", "disable_autonomy", None),
    ("Use this device for the microphone", "handoff", None),
    ("Yes, confirm.", "confirm", None),
    ("No", "deny", None),
    ("What can you do?", "help", None),
    ("Research quantum error correction", "research", "quantum error correction"),
    ("When was Python first released?", "research", "When was Python first released?"),
    ("hello", "unclear", None),
    ("I had a lovely walk in the park today", "chatter", None),        # T5: chatter is not a web search
    ("thanks that was really helpful", "chatter", None),
    ("the weather is nice here", "chatter", None),
    ("the latest numpy version?", "research", "the latest numpy version?"),
    ("how tall is Mount Everest", "research", "how tall is Mount Everest"),
    ("tell me the population of Lisbon", "research", "tell me the population of Lisbon"),
])
def test_parse(text, kind, arg):
    intent = commands.parse(text)
    assert (intent.kind, intent.arg) == (kind, arg)


@pytest.mark.parametrize("text", ["What was I researching?", "NeuroSciFi, what was I researching earlier?",
                                  "What did I ask you about yesterday?", "Show me my recent research",
                                  "What was my last question?", "what have we been looking into"])
def test_parse_history_questions_are_not_research(text):
    """R2-07: asking about one's own research history is answered from history, never a web search for it."""
    assert commands.parse(text).kind == "history"


def test_parse_keeps_owner_wording_for_research_objective():
    assert commands.parse("Research the CRISPR-Cas9 patent dispute").arg == "the CRISPR-Cas9 patent dispute"


@pytest.fixture
def db(instance):
    with closing(store.connect(instance)) as conn:
        yield conn


def handle(db, text, principal=OWNER, ctx=None, pending=None):
    return vbridge.Bridge(time.time).handle(db, principal, ctx or {}, text, pending)


def test_question_goes_through_the_same_research_path_as_text(db):
    r = handle(db, "When was the Zephyr compiler 4.2 released?")
    assert r.intent == "research" and r.follow == r.task_id
    task = orchestrator.get(db, r.task_id)
    assert task["objective"] == "When was the Zephyr compiler 4.2 released?" and task["origin"] == "voice"
    assert task["status"] == "queued"
    again = handle(db, "When was the Zephyr compiler 4.2 released?")
    assert again.task_id == r.task_id and "already" in again.speech[0]   # deduplicated like typed submissions


def test_web_switch_and_privacy_screen_apply(db):
    wstate.set_config(db, {"private_terms": ["Zorblax"]}, time.time())
    r = handle(db, "research the Zorblax project budget")
    assert r.confirm and r.confirm["action"] == "disclose" and r.task_id is None   # nothing sent yet
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0
    done = vbridge.Bridge(time.time).execute(db, OWNER, {}, r.confirm)
    assert done.task_id and orchestrator.get(db, done.task_id)["status"] == "queued"
    pocket = handle(db, "research the Zorblax project budget", pocket_principal())
    assert pocket.intent == "refused" and pocket.confirm is None
    wstate.set_config(db, {"enabled": False}, time.time())
    off = handle(db, "When was Python first released?")
    assert off.intent == "refused" and "not available" in off.text


def test_pocket_without_research_permission_is_refused(db):
    r = handle(db, "When was Python first released?", pocket_principal(research=False))
    assert r.intent == "refused" and db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


def test_pocket_rate_limit_hook_is_used(db):
    p = pocket_principal()
    p.admit = lambda submit: None     # over the family's hourly limit
    r = handle(db, "When was Python first released?", p)
    assert r.intent == "refused" and "limit" in r.text


@pytest.mark.parametrize("text,action", [("Turn on autonomous research", "enable_autonomy"),
                                         ("Forget this conversation", "forget_conversation"),
                                         ("Use this device for the microphone", "handoff")])
def test_sensitive_commands_need_confirmation(db, text, action):
    r = handle(db, text)
    assert r.confirm["action"] == action and "confirm" in " ".join(r.speech).lower()
    assert wstate.get_config(db).autonomous is False


def test_confirmed_autonomy_and_unconfirmed_disable(db):
    r = handle(db, "Enable autonomy")
    assert wstate.get_config(db).autonomous is False
    deny = handle(db, "no", pending=r.confirm)
    assert deny.intent == "deny" and wstate.get_config(db).autonomous is False
    ok = handle(db, "confirm", pending=r.confirm)
    assert ok.intent == "enable_autonomy" and wstate.get_config(db).autonomous is True
    off = handle(db, "Disable autonomous research")
    assert off.confirm is None and wstate.get_config(db).autonomous is False


def test_owner_only_commands_refused_for_pocket(db):
    for text in ("Turn on autonomous research", "Forget the last research", "Remember the conclusions",
                 "Disable autonomy"):
        r = handle(db, text, pocket_principal())
        assert r.intent == "refused" and r.confirm is None, text


def test_confirm_without_pending_does_nothing(db):
    assert handle(db, "confirm").intent == "confirm"
    assert "nothing" in handle(db, "confirm").text


def test_forget_research_after_confirmation(db):
    r = handle(db, "Research the history of the Zephyr compiler")
    ctx = {"last_task_id": r.task_id}
    ask = handle(db, "Forget the last research", ctx=ctx)
    assert ask.confirm["action"] == "forget_research"
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 1
    handle(db, "confirm", ctx=ctx, pending=ask.confirm)
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


def test_cancel_and_continue_research(db):
    r = handle(db, "Research the history of the Zephyr compiler")
    ctx = {"last_task_id": r.task_id}
    c = handle(db, "cancel the research", ctx=ctx)
    assert c.intent == "cancel_research" and orchestrator.get(db, r.task_id)["status"] == "cancelled"
    cont = handle(db, "continue the previous investigation", ctx=ctx)
    assert cont.intent == "continue_research" and cont.task_id != r.task_id and cont.follow == cont.task_id
    assert orchestrator.get(db, cont.task_id)["parent_id"] == r.task_id


def test_stop_speaking_keeps_research_running(db):
    r = handle(db, "Research the history of the Zephyr compiler")
    stop = handle(db, "Stop speaking but keep researching", ctx={"last_task_id": r.task_id})
    assert stop.speech == [] and {"kind": "stop_speaking"} in stop.actions and "continues" in stop.text
    assert orchestrator.get(db, r.task_id)["status"] == "queued"


def test_mode_switch_commands(db):
    r = handle(db, "switch to text only")
    assert r.actions == [{"kind": "mode", "mode": "text_only"}] and r.speech == []


REPORT_MODEL = {
    "answer": [{"text": "Lead.", "status": "summary", "citations": [1]},
               {"text": "Zephyr 4.2.0 was released on 17 November 2026.", "citations": [1], "status": "corroborated"}],
    "sources": [{"n": 1, "title": "Zephyr 4.2", "url": "https://news.example/z", "domain": "news.example"},
                {"n": 2, "title": "Other", "url": "https://other.example/", "domain": "other.example"}],
    "reasoning": {"status": "model", "label": "Advanced reasoning by m", "answer": [
        {"text": "Zephyr 4.2.0 came out on 17 November 2026.", "citations": [1], "claims": ["C1"]},
        {"text": "Two sources agree.", "citations": [1, 2], "claims": ["C1"]},
        {"text": "A third sentence.", "citations": [2], "claims": ["C1"]}]},
    "verdict": {"label": "supported", "statement": "Released 17 November 2026."},
}


def test_a_simpler_answer_asks_with_the_answer_schema_and_gets_the_composed_attribution(monkeypatch):
    """The voice "simpler" request uses the research answer request (reasoning.SYSTEM, answer_schema) and the same
    composition and guard: the model writes the restatement, code adds the attribution its claim state requires."""
    from types import SimpleNamespace
    from neuroscifi.webcortex import reasoning
    calls = []

    class Model:
        cfg = SimpleNamespace(model="m")

        def structured(self, msgs, schema, **kw):
            calls.append((msgs, schema))
            return {"sentences": [{"claims": ["C1"], "text": "Zephyr 4.2.0 was released on 17 November 2026."}],
                    "gaps": []}, []
    monkeypatch.setattr(reasoning, "gateway_for", lambda *a, **k: Model())
    task = {"id": "t", "status": "completed", "objective": "When was Zephyr 4.2.0 released?", "result": REPORT_MODEL}
    reply = vbridge.Bridge(time.time)._simplify_with_model(None, task, REPORT_MODEL)
    (msgs, schema), = calls
    assert msgs[0]["content"].startswith(reasoning.SYSTEM) and "SIMPLER" in msgs[0]["content"]
    assert schema == reasoning.answer_schema(reasoning.bundle(REPORT_MODEL, task["objective"]))
    assert reply.source == "model" and reply.speech == ["Zephyr 4.2.0 was released on 17 November 2026, according to "
                                                        "one source."]


def test_compose_answer_speaks_checked_model_text_concisely():
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": REPORT_MODEL})
    assert r.source == "model" and r.label.startswith("Model-written summary by the local model")
    assert r.speech[:2] == ["Zephyr 4.2.0 came out on 17 November 2026.", "Two sources agree."]
    assert "[1, 2]" in r.text and "Verdict: supported" in r.text and len(r.sources) == 2


def test_more_is_on_screen_only_for_a_reply_about_a_task():
    """ADR-149 decision 6: "More is on screen." closes a spoken answer whose report the bubble can unfold (a reply
    about a task); a reply that names no task has nothing more on screen and never says it."""
    about = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": REPORT_MODEL})
    assert about.task_id == "t" and about.speech[-1] == "More is on screen."
    none = vbridge.compose_answer({"status": "completed", "objective": "q", "result": REPORT_MODEL})
    assert none.task_id is None and "More is on screen." not in none.speech
    assert all("on screen" not in s for s in none.speech)


@pytest.mark.parametrize("status, why, act_why", [("failed", "did not finish", "did not finish"),
                                                   ("cancelled", "was cancelled", "was stopped")])
def test_act_task_is_not_called_research(status, why, act_why):
    """NERVOUS SPEC 10.2 (lane N5b, B6): an action task that failed or was cancelled has its own sentence, never "the
    research", and never the stored reason code; with a report its answer sentence (nervous/report.py) is said."""
    act = vbridge.compose_answer({"id": "t", "status": status, "objective": "rename a.txt", "mode": "act",
                                  "error": "failed: grant_revoked"})
    research = vbridge.compose_answer({"id": "t", "status": status, "objective": "rename a.txt", "mode": "technical"})
    assert act.text == f"The action on rename a.txt {act_why}."
    assert research.text == f"The research on rename a.txt {why}."
    assert "grant_revoked" not in act.text and act.speech == [act.text]
    sentence = ("Your Neuro agent could not finish the task (the permission for that place was taken back): "
                "rename a.txt.")
    report = {"answer": [{"text": sentence, "type": "template", "status": "summary", "citations": []}], "sources": [],
              "action": {"outcome": "failed", "reason": "grant_revoked"}}
    reported = vbridge.compose_answer({"id": "t", "status": status, "objective": "rename a.txt", "mode": "act",
                                       "error": "failed: grant_revoked", "result": report})
    assert reported.text == sentence and reported.intent == "research_result"


def test_compose_answer_marks_sentences_independent_sources_do_not_support():
    """T4-02: the voice label says such sentences are marked, so the transcript text must mark them (after the
    citations, never spoken); a supported sentence carries no mark, and the label names the model."""
    report = json.loads(json.dumps(REPORT_MODEL))
    report["reasoning"]["generated_by"] = "model:qwen-test"
    states = [{"C1": "supported"}, {"C1": "supported", "C2": "insufficient"}, {"C3": "temporally_unresolved"}]
    for item, st in zip(report["reasoning"]["answer"], states):
        item["states"] = st
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": report})
    lines = r.text.splitlines()
    assert lines[0] == "Zephyr 4.2.0 came out on 17 November 2026. [1]"
    assert lines[1] == "Two sources agree. [1, 2] (only one source or too little evidence; not independently confirmed)"
    assert lines[2] == "A third sentence. [2] (not established as current)"
    assert r.label.startswith("Model-written summary by qwen-test") and "is marked" in r.label
    assert "verified" not in r.label and "single-source statements are marked" not in r.label
    assert not any("(" in s for s in r.speech)


def test_compose_answer_extractive_is_attributed_and_labelled():
    report = dict(REPORT_MODEL, reasoning={"status": "unavailable", "reason": "unavailable: cannot connect"})
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": report})
    assert r.source == "template" and "Extractive" in r.label and "cannot connect" in r.label
    assert r.speech[0].startswith("According to news.example: Zephyr 4.2.0")
    failed = vbridge.compose_answer({"id": "t", "status": "failed", "objective": "q", "result": None, "error": "x"})
    assert "did not finish" in failed.text


def test_compose_answer_speaks_what_was_not_established_when_the_guard_rejected_everything():
    """T2-03 follow-up: when reasoning rejects every model sentence, voice says what could not be established (the
    report's reasoning.unanswered, as the console shows it) instead of an unrelated extractive quote; the text
    answer leads with the same sentence and keeps the quotes below it as evidence."""
    from neuroscifi.webcortex import reasoning
    objective = "the latest developments in agentic AI"
    report = dict(REPORT_MODEL, reasoning={"status": "rejected", "generated_by": "template",
                                           "reason": "every model sentence failed NeuroSciFi's checks",
                                           "unanswered": reasoning.unanswered(objective)})
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": objective, "result": report})
    said = r.speech[0]
    assert said == "The sources read do not establish an answer to: the latest developments in agentic AI."
    assert not any("According to" in s for s in r.speech) and r.source == "template"
    lines = r.text.splitlines()
    assert lines[0] == said and "Zephyr 4.2.0" in r.text and r.text.index("Zephyr") > r.text.index(said)


def test_a_long_note_is_spoken_whole_sentences_only():
    """REVIEW_S2B1 M1: a verdict note on a 200-character statement followed by the period words passes 300 characters;
    voice says the verdict note whole and that further notes are left out, never a piece of the period words."""
    from neuroscifi.webcortex import reasoning
    statement = ("the Zephyr 4.2.0 compiler release from the Northwind language foundation is recommended for production "
                 "builds on older embedded targets with very little memory in its long term support channel today")
    verdict = reasoning.verdict_note({"verdict": {"statement": statement, "state": "insufficient"}})["text"]
    text = (verdict + " No sentence of this answer rests on a statement dated within the period the question asks "
            "about (the last 31 days).")
    assert len(text) > 300
    report = dict(REPORT_MODEL, reasoning=dict(REPORT_MODEL["reasoning"], note={"text": text, "by": "rules"}))
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": report})
    said = verdict + " " + reasoning.NOTE_MORE
    assert said in r.speech and r.text.splitlines()[0] == said and "No sentence" not in r.text.splitlines()[0]


def test_compose_answer_says_the_verdict_note():
    """D-R5-3: the reasoning's system note (the verdict did not evaluate the checked statement) leads the text answer
    and is spoken, whatever the model wrote."""
    note = {"text": "NeuroSciFi note: whether numpy 2.5.5 is recommended is a judgement the evidence does not "
                    "establish.", "by": "rules"}
    report = dict(REPORT_MODEL, reasoning=dict(REPORT_MODEL["reasoning"], note=note))
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": report})
    assert r.source == "model" and r.text.splitlines()[0] == note["text"] and note["text"] in r.speech
    report = dict(REPORT_MODEL, reasoning={"status": "rejected", "generated_by": "template", "note": note})
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": report})
    assert r.source == "template" and r.text.splitlines()[0] == note["text"]


def test_spoken_budget():
    out = vbridge.spoken(["word " * 50 + "end.", "second [3] sentence.", "third."])
    assert out == ["word " * 50 + "end.", "second sentence."]
    assert vbridge.spoken(["word " * 80 + ".", "x."]) == ["word " * 80 + "."]


def test_learned_since_reads_memory(db):
    now = time.time()
    db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,freshness_class,"
               "first_verified_at,last_verified_at,created_at,updated_at) VALUES('k',1,'Zephyr 4.2.0 was released.',"
               "'provisional',0.7,0.3,'release',?,?,?,?)", (now, now, now, now))
    r = handle(db, "What have you learned since yesterday?")
    assert "added 1 item" in r.text and "provisionally" in " ".join(r.speech)


def test_learned_since_is_owner_only(db):
    """A paired device must not read the owner's whole knowledge base by voice (H1)."""
    now = time.time()
    db.execute("INSERT INTO web_knowledge(key,version,statement,status,confidence,uncertainty,freshness_class,"
               "first_verified_at,last_verified_at,created_at,updated_at) VALUES('k',1,'The owner secret fact.',"
               "'provisional',0.7,0.3,'release',?,?,?,?)", (now, now, now, now))
    r = handle(db, "What have you learned since yesterday?", pocket_principal())
    assert r.intent == "refused" and "secret" not in r.text and "secret" not in " ".join(r.speech)


def test_voice_autonomy_switch_is_recorded(db):
    """The voice toggle goes through autonomy.enable/disable, so the owner's switch is audited (L6)."""
    from neuroscifi.webcortex import autonomy
    r = handle(db, "Turn on autonomous research")
    ok = handle(db, "confirm", pending=r.confirm)
    assert ok.intent == "enable_autonomy" and autonomy.enabled(db)
    record = autonomy.policy(db)["record"]
    assert record["enabled_by"] == "owner:voice" and record["enabled_at"]
    assert "on" in ok.text.lower()
    off = handle(db, "Turn off autonomous research")
    assert off.intent == "disable_autonomy" and not autonomy.enabled(db)
    assert autonomy.policy(db)["record"]["disabled_by"] == "owner:voice"
    decisions = [json.loads(d) for (d,) in db.execute("SELECT detail FROM web_events WHERE kind='decision'")]
    assert [d.get("by") for d in decisions if d.get("autonomy") in ("enabled", "disabled")] == ["owner:voice"] * 2


def test_voice_autonomy_reply_reflects_a_failed_switch(db, monkeypatch):
    from neuroscifi.instance.errors import Conflict
    from neuroscifi.webcortex import autonomy
    r = handle(db, "Turn on autonomous research")

    def refuse(*a, **k):
        raise Conflict("writes are paused")
    monkeypatch.setattr(autonomy, "enable", refuse)
    out = handle(db, "confirm", pending=r.confirm)
    assert "is now on" not in out.text and "couldn't" in out.text.lower() and not autonomy.enabled(db)


@pytest.mark.parametrize("text,objective,instruction", [
    ("NeuroSciFi, research the latest developments in agentic AI and summarize their importance.",
     "the latest developments in agentic AI", "summarize their importance"),
    ("New Roe Sci-Fi research the latest developments in AI agents and summarize their importance.",
     "the latest developments in AI agents", "summarize their importance"),
    ("Hey neuro sci fi, when was Python first released?", "when was Python first released?", None),
    ("Research quantum error correction, then explain why it matters", "quantum error correction",
     "explain why it matters"),
    ("Research cats and dogs", "cats and dogs", None),           # 'and' alone is part of the subject
])
def test_wake_word_and_instruction_are_not_the_research_subject(text, objective, instruction):
    """T2-03: the address and the instruction do not pollute the research query; the instruction is kept."""
    intent = commands.parse(text)
    assert intent.kind == "research" and intent.arg == objective and intent.instruction == instruction


def test_wake_word_before_a_command():
    assert commands.parse("NeuroSciFi, show me the evidence.").kind == "show_evidence"
    assert commands.parse("NeuroSciFi.").kind == "unclear"


@pytest.mark.parametrize("text", ["neuros fire in bursts when stimulated", "Neuros, what are they made of",
                                  "Neuro, something else entirely", "Neuro, so far what do we know",
                                  "Neuro's F score on the benchmark", "neuros f-statistics in fMRI studies",
                                  "Neuro sfx libraries for games", "neuro s fibers in the cortex"])
def test_ordinary_speech_that_begins_like_the_address_is_kept_whole(text):
    """O23: only the address itself ("NeuroSF", "neuro s f", "neuro sf", "NeuroSciFi" ...) is taken off a request."""
    assert commands._WAKE.sub("", text, count=1) == text


def test_research_keeps_the_instruction_in_the_conversation(db):
    r = handle(db, "NeuroSciFi, research the Zephyr compiler history and summarize its importance.")
    assert orchestrator.get(db, r.task_id)["objective"] == "the Zephyr compiler history"
    ctx = next(a for a in r.actions if a["kind"] == "context")
    assert ctx["last_instruction"] == "summarize its importance"


def test_the_instruction_reaches_answer_synthesis_as_a_presentation_instruction(db):
    """The stripped instruction is not searched for: it is the task's context 'presentation', which the worker
    gives to reasoning as a style instruction (tests/inference: ... presentation_instruction ...)."""
    r = handle(db, "NeuroSciFi, research the latest developments in agentic AI and summarize their importance.")
    row = db.execute("SELECT objective, checkpoint FROM web_tasks WHERE id=?", (r.task_id,)).fetchone()
    assert row[0] == "the latest developments in agentic AI"
    assert json.loads(row[1])["context"] == {"presentation": "summarize their importance"}
    plain = handle(db, "When was the Zephyr compiler first released?")
    assert db.execute("SELECT checkpoint FROM web_tasks WHERE id=?", (plain.task_id,)).fetchone()[0] is None


def test_continue_and_evidence_find_research_started_on_another_device(db):
    """T2-06: research submitted from Pocket (no voice context) is found by voice within the principal's scope."""
    phone = pocket_principal(family="fam-A")
    task = orchestrator.submit(db, "Zephyr compiler release notes", time.time(), origin="pocket", family="fam-A")
    for who in (phone, OWNER):
        r = handle(db, "Continue my previous investigation", who)
        assert r.intent == "continue_research" and r.task_id == task["id"], who.name
        r = handle(db, "Show me the evidence", who)
        assert r.intent == "show_evidence" and r.task_id == task["id"] and "Zephyr" in r.text, who.name
    stranger = pocket_principal(family="fam-B")
    r = handle(db, "Continue my previous investigation", stranger)
    assert r.task_id is None and "no previous investigation" in r.text
    r = handle(db, "Show me the evidence", stranger)
    assert r.task_id is None and "Zephyr" not in r.text


def test_evidence_numbers_match_the_answer_citations(db, monkeypatch):
    """T2-09: 'show the evidence' numbers sources as the answer cites them; T2-10: no empty '[]' markers."""
    report = dict(REPORT_MODEL, reasoning={"status": "model", "label": "m", "answer": [
        {"text": "Cited by the second source.", "citations": [2]}, {"text": "Uncited sentence.", "citations": []}]})
    r = vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q", "result": report})
    assert "[]" not in r.text and "Cited by the second source. [2]" in r.text
    extractive = dict(report, reasoning={"status": "unavailable"},
                      answer=[{"text": "A quote.", "citations": [], "status": "supported"}])
    assert "[]" not in vbridge.compose_answer({"id": "t", "status": "completed", "objective": "q",
                                               "result": extractive}).text
    task = {"id": "t1", "objective": "q", "status": "completed", "result": report}
    monkeypatch.setattr(orchestrator, "get", lambda db, tid, family=None: task)
    sources = [{"url": "https://other.example/", "canonical_url": "https://other.example/", "title": "Other",
                "domain": "other.example"},
               {"url": "https://news.example/z", "canonical_url": "https://news.example/z", "title": "News",
                "domain": "news.example"}]
    monkeypatch.setattr(orchestrator, "evidence", lambda db, tid, family=None: {"sources": sources})
    r = handle(db, "Show me the evidence", ctx={"last_task_id": "t1"})
    by_n = {s["n"]: s["url"] for s in REPORT_MODEL["sources"]}
    for line in r.text.splitlines()[1:]:
        n = int(line[1:line.index("]")])
        assert by_n[n].split("//")[1].split("/")[0] in line, line


def test_chatter_starts_no_research(db):
    """With no answer model the remark gets the one sentence that says so (DAY1-01), never a search."""
    from neuroscifi.dialogue import turn
    r = handle(db, "I had a lovely walk in the park today")
    from neuroscifi.dialogue import danger_help
    assert r.intent == "talk" and r.task_id is None and r.text == danger_help.where_to_turn(
        "I had a lovely walk in the park today", turn.NO_MODEL)
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == 0


def test_research_from_conversation_is_rate_limited_per_principal(db):
    """T5: 385 research tasks were queued from conversation in about 5 s."""
    clock = [time.time()]
    bridge = vbridge.Bridge(lambda: clock[0])
    for n in range(vbridge.CONVERSATION_RESEARCH_LIMIT):
        assert bridge.handle(db, OWNER, {}, f"What is the lifespan of armadillo species {n}?").intent == "research"
    over = bridge.handle(db, OWNER, {}, "What is the lifespan of a tortoise?")
    assert over.intent == "rate_limited" and over.task_id is None and "Ask again in about 10 minutes" in over.text
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == vbridge.CONVERSATION_RESEARCH_LIMIT
    phone = bridge.handle(db, pocket_principal(), {}, "What is the lifespan of a tortoise?")
    assert phone.intent == "research"                              # another principal has its own allowance
    clock[0] += vbridge.CONVERSATION_RESEARCH_WINDOW + 1
    assert bridge.handle(db, OWNER, {}, "What is the lifespan of a tortoise?").intent == "research"


def test_follow_up_uses_the_previous_question_of_the_conversation(db):
    """'Is that version secure?' by voice takes its subject from the conversation's previous question, like the
    console (intent.followup); with no earlier question it asks which one is meant and starts nothing."""
    first = handle(db, "Is numpy 2.5.5 recommended for production?")
    ctx = {k: v for k, v in next(a for a in first.actions if a["kind"] == "context").items() if k != "kind"}
    r = handle(db, "Is that version secure?", ctx=ctx)
    assert r.intent == "research" and orchestrator.get(db, r.task_id)["objective"] == "Is numpy 2.5.5 secure?"
    before = db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
    lone = handle(db, "Is that version secure?")
    assert lone.intent == "clarify" and lone.task_id is None and "Which version do you mean?" in lone.speech[0]
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == before


def test_what_was_i_researching_lists_history_without_starting_research(db):
    """R2-07: "what was I researching" lists the conversation's last question and the principal's own recent tasks
    (owner: tasks a person asked for; Pocket: its family's only) and creates no task."""
    first = handle(db, "Research the history of the Zephyr compiler")
    orchestrator.submit(db, "Okapi conservation status", time.time(), origin="curiosity")      # autonomous: not listed
    phone = pocket_principal()
    handle(db, "Research okapi diet in the wild", principal=phone)
    before = db.execute("SELECT count(*) FROM web_tasks").fetchone()[0]
    assert first.intent == "research"
    r = handle(db, "What was I researching?", ctx={"last_objective": "the history of the Zephyr compiler"})
    assert r.intent == "history" and r.follow is None
    assert db.execute("SELECT count(*) FROM web_tasks").fetchone()[0] == before
    assert "the history of the Zephyr compiler" in r.text and "Okapi conservation" not in r.text
    assert r.speech and "Zephyr" in r.speech[0]
    mine = handle(db, "What was I researching?", principal=phone)
    assert "okapi diet" in mine.text and "Zephyr" not in mine.text
    empty = handle(db, "What was I researching?", principal=pocket_principal(family="other"))
    assert empty.intent == "history" and "haven't asked" in empty.text


@pytest.mark.parametrize("reply", ["What about Sunday?", "and sunday"])
def test_phone_voice_calendar_followup_reuses_only_its_conversation(db, reply):
    phone = pocket_principal()
    first = handle(db, "Is the Harbor ferry running tomorrow in Tokyo?", principal=phone)
    ctx = {k: v for k, v in next(a for a in first.actions if a["kind"] == "context").items() if k != "kind"}
    next_day = handle(db, reply, principal=phone, ctx=ctx)
    assert next_day.intent == "research"
    task = orchestrator.get(db, next_day.task_id, family=phone.family)
    assert task["objective"].lower() == "is the harbor ferry running on sunday in tokyo?"


def test_pocket_transcript_to_cited_holiday_reply_and_followup(db, instance):
    from datetime import datetime

    from neuroscifi.webcortex import services
    from neuroscifi.webcortex.fixtureweb import FixtureWeb
    from neuroscifi.webcortex.providers.corpus import CorpusProvider

    # Thursday locally, Wednesday on the UTC worker. The Friday exception overrides normal hours.
    now = datetime.fromisoformat("2026-12-23T18:30:00+00:00").timestamp()
    bridge, phone = vbridge.Bridge(lambda: now), pocket_principal()
    url = "http://port.example/timetable"
    provider = CorpusProvider([dict(url=url, title="Harbor ferry timetable Sydney", snippet="")])
    with FixtureWeb() as web, closing(services.build(db, instance, fixture=web, providers=[provider],
                                                    clock=lambda: now)) as svc:
        web.add("port.example", "/timetable", """<html><head><meta property="article:published_time"
            content="2026-12-23T18:15:00Z"></head><body><article>
            <p>The Harbor ferry in Sydney normally operates daily with frequent service.</p>
            <p>Sydney Harbor ferry service is suspended on December 25, 2026 for the holiday.</p>
            <p>Sydney Harbor ferry service runs hourly on December 27, 2026.</p></article></body></html>""")
        ctx, tasks = {}, set()
        for transcript, expected, wrong in [
            ("Is the Harbor ferry running tomorrow in Sydney?", "suspended", "hourly"),
            ("What about Sunday?", "hourly", "suspended"),
        ]:
            reply = bridge.handle(db, phone, ctx, transcript, None)
            assert reply.intent == "research"
            ctx = {k: v for k, v in next(a for a in reply.actions if a["kind"] == "context").items() if k != "kind"}
            assert reply.task_id not in tasks
            tasks.add(reply.task_id)
            orchestrator.run(db, reply.task_id, svc)
            done = orchestrator.get(db, reply.task_id, family=phone.family)
            report = done["result"]
            assert report["freshness"]["satisfied"]
            assert any(s["cited"] and s["url"] == url for s in report["sources"])
            spoken = str(vbridge.compose_answer(done).speech)
            assert expected in spoken and wrong not in spoken, spoken


def test_spoken_document_request_persists_goal_without_phone_control(db):
    q = "Find the latest meeting packet for Arbor City Council and save it in my work folder on laptop."
    for principal in (OWNER, pocket_principal()):
        reply = handle(db, q, principal)
        assert reply.intent == "research" and reply.task_id, (principal.origin,reply.text)
        task = wstate.task(db, reply.task_id)
        g = task["checkpoint"]["assistance"]
        assert g["locality"] == "Arbor" and g["save"]
        assert g["permit"] is (principal is OWNER)
