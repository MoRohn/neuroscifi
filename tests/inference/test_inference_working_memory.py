"""V1 K13 in the answer path (brief 2 "Working memory", spec 5.5): the answer request of a task carries the turn's
working memory (webcortex/working_memory.py assemble), cut to what the answer call's context leaves. At a small context
limit the active project's task state stays (the goal, the accepted constraints, the open work) and the history goes
first, as the brief orders: "preserve constraints, contradictions and unresolved work; remove redundant history before
dropping decision-critical evidence". The evidence the model may cite is the same with or without it, and at a large
limit nothing is dropped. Offline: the fake OpenAI server records each request."""
import copy
import json

import pytest

from fake_openai import make_gateway
from neuroscifi.instance import store
from neuroscifi.webcortex import knowledge, projects, reasoning, working_memory

T0 = 1_800_000_000.0
Q = "What is the latest version of the Zephyr compiler?"
CLAIM = "The Zephyr compiler version 4.2.0 was released on 17 November 2026."
REPORT = {
    "question": Q, "as_of": T0, "live": True,
    "answer": [{"text": CLAIM, "type": "quote", "citations": [1, 2], "status": "corroborated", "confidence": 0.8,
                "verification": {"state": "supported", "category": "historical", "basis": "corroboration"}}],
    "findings": [{"statement": CLAIM, "status": "corroborated", "confidence": 0.8, "citations": [1, 2],
                  "published_at": T0 - 86400, "verification": {"state": "supported", "category": "historical",
                                                                "basis": "corroboration"}}],
    "sources": [{"n": n, "title": f"Source {n}", "url": f"https://s{n}.example/a", "domain": f"s{n}.example",
                 "published_at": T0 - n * 86400, "retrieved_at": T0, "retrieval_mode": "live", "kind": "page"}
                for n in (1, 2)],
    "contradictions": [], "freshness": {"satisfied": True}, "limitations": [], "verdict": None,
}


def reply():
    return {"content": json.dumps({"sentences": [{"claims": ["C1"], "text": "Zephyr 4.2.0 was released on 17 November "
                                                                           "2026."}], "gaps": []})}


@pytest.fixture
def individual(tmp_path):
    db = store.create(tmp_path / "individual.sqlite", T0)
    try:
        yield db
    finally:
        db.close()


def turn(db, tid, objective, at, *, status="completed", project="zephyr"):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id,objective,mode,status,origin,created_at,updated_at,finished_at,result) "
                   "VALUES(?,?,?,?,?,?,?,?,?)", (tid, objective, "quick_lookup", status, "console", at, at, at + 5,
                                                 json.dumps({"summary": f"Answer to: {objective}"})))
        projects.tag(db, "task", tid, project)


def zephyr(db):
    """The turn (task "now", project zephyr) with an accepted constraint, an open question, three earlier turns of
    the project (one repeated), and a turn of another project."""
    turn(db, "h-1", "Which boards does the Zephyr compiler support?", T0 - 900)
    turn(db, "h-2", "Is the Zephyr compiler licensed under Apache 2.0?", T0 - 800)
    turn(db, "h-3", "Which boards does the Zephyr compiler support?", T0 - 700)
    turn(db, "elsewhere", "What is the Heron budget?", T0 - 600, project="heron")
    turn(db, "now", Q, T0, status="evaluating")
    knowledge.assert_fact(db, "Zephyr builds must stay on the 4.x line.", T0 - 500, project="zephyr")
    with store.write(db):
        db.execute("INSERT INTO pending(kind,scope,question,created_at) VALUES('ask','web:research:now',"
                   "'Upgrade the build machines now or after the release?',?)", (T0 + 1,))


def asked(fake):
    """The working memory the answer request carried, or None."""
    content = fake.requests[0]["messages"][1]["content"]
    if "<working_memory>" not in content:
        return None
    return json.loads(content.split("<working_memory>\n", 1)[1].split("\n</working_memory>", 1)[0])


def evidence(fake):
    return fake.requests[0]["messages"][1]["content"].split("\n\n<working_memory>", 1)[0]


def answer_with(db, fake, gw):
    fake.replies += [reply(), {"content": json.dumps({"issues": [], "gaps": []})}]
    return reasoning.apply(db, copy.deepcopy(REPORT), None, question=Q, now=T0 + 10, task_id="now", gateway=gw)


def test_at_a_large_limit_the_answer_request_carries_the_whole_working_memory(individual, fake, key_file, tmp_path):
    db = individual
    zephyr(db)
    out = answer_with(db, fake, make_gateway(fake, key_file, tmp_path))
    assert out["status"] == "model"
    memory = asked(fake)
    full = working_memory.assemble(db, "now", T0 + 10, limit=100_000)
    assert memory["untrusted"] is True and memory["goal"] == full["goal"]
    assert {k: v for k, v in memory.items() if k in full["sections"]} == {k: v for k, v in full["sections"].items() if v}
    assert [h["task_id"] for h in memory["history"]] == ["h-3", "h-2"]
    assert [h["task_id"] for h in memory["redundant_history"]] == ["h-1"]
    assert "Heron" not in json.dumps(memory)                                   # nothing of another project
    # the evidence the model may cite is exactly the request without a working memory
    assert evidence(fake) == reasoning.messages(reasoning.bundle(copy.deepcopy(REPORT), Q))[1]["content"]


def test_at_a_small_limit_the_task_state_stays_and_the_history_goes_first(individual, fake, key_file, tmp_path):
    db = individual
    zephyr(db)
    full = working_memory.assemble(db, "now", T0 + 10, limit=100_000)
    state = ("constraints", "contradictions", "open_work")
    kept = working_memory.assemble(db, "now", T0 + 10, limit=0)["tokens"] + sum(
        working_memory._cost(i) for name in state for i in full["sections"][name])      # the goal and the task state
    msgs = reasoning.messages(reasoning.bundle(copy.deepcopy(REPORT), Q))
    probe = make_gateway(fake, key_file, tmp_path, max_context_tokens=1000)
    fixed = probe.cfg.max_context_tokens - reasoning.memory_room(probe.cfg, msgs)     # what the room is not
    answer_with(db, fake, make_gateway(fake, key_file, tmp_path, max_context_tokens=fixed + kept))
    memory = asked(fake)
    assert memory["goal"] == full["goal"]
    assert memory["constraints"] == full["sections"]["constraints"] and memory["constraints"]
    assert memory["open_work"] == full["sections"]["open_work"] and memory["open_work"]
    for gone in ("redundant_history", "history", "evidence", "decisions"):            # dropped, the history first
        assert gone not in memory
    assert evidence(fake) == msgs[1]["content"]


def test_without_room_for_its_goal_the_request_is_as_before(individual, fake, key_file, tmp_path):
    """Control: when the context leaves no room even for the goal, no working memory is sent at all, and the request
    is byte for byte the one made without it; an answer outside a task (no task id) is unchanged too."""
    db = individual
    zephyr(db)
    msgs = reasoning.messages(reasoning.bundle(copy.deepcopy(REPORT), Q))
    probe = make_gateway(fake, key_file, tmp_path, max_context_tokens=1000)
    fixed = probe.cfg.max_context_tokens - reasoning.memory_room(probe.cfg, msgs)
    answer_with(db, fake, make_gateway(fake, key_file, tmp_path, max_context_tokens=fixed + 1))
    assert asked(fake) is None and fake.requests[0]["messages"] == msgs
    fake.requests.clear()
    fake.replies += [reply(), {"content": json.dumps({"issues": [], "gaps": []})}]
    reasoning.apply(None, copy.deepcopy(REPORT), None, question=Q, now=T0 + 10,
                    gateway=make_gateway(fake, key_file, tmp_path))
    assert asked(fake) is None and fake.requests[0]["messages"] == msgs


def test_an_endpoint_off_this_host_gets_no_working_memory_without_the_owners_word(individual, fake, key_file,
                                                                                  tmp_path):
    """The working memory is the owner's own records: like a memory statement it leaves this host only with
    remote_private_memory (gateway.screen); without it the request is the one made before K13."""
    db = individual
    zephyr(db)
    msgs = reasoning.messages(reasoning.bundle(copy.deepcopy(REPORT), Q))
    for allowed, carried in ((False, False), (True, True)):
        fake.requests.clear()
        gw = make_gateway(fake, key_file, tmp_path, remote_private_memory=allowed)
        gw.locality()                                         # the fake's address, then said to be off this host:
        gw._locality, gw.guard = ("lan", "192.168.1.20"), lambda: "lan"   # an endpoint on the owner's network
        out = answer_with(db, fake, gw)
        assert out["status"] == "model", out
        assert (asked(fake) is not None) is carried
        assert evidence(fake) == msgs[1]["content"]


def test_a_working_memory_that_cannot_be_assembled_is_said_in_the_limitations(individual, fake, key_file, tmp_path,
                                                                                monkeypatch):
    """Lane f2 (code review LOW): a task whose records cannot assemble its working memory (forgotten meanwhile: not
    found) is asked as before, without it, and the report's limitations say so; any other error is not swallowed.
    Control: an assembled working memory adds no such limitation."""
    db = individual
    zephyr(db)
    report = copy.deepcopy(REPORT)
    fake.replies += [reply(), {"content": json.dumps({"issues": [], "gaps": []})}]
    out = reasoning.apply(db, report, None, question=Q, now=T0 + 10, task_id="forgotten",
                          gateway=make_gateway(fake, key_file, tmp_path))
    assert out["status"] == "model" and asked(fake) is None
    said = [x for x in report["limitations"] if x.startswith("Working memory not included")]
    assert len(said) == 1 and "forgotten" in said[0]
    control = copy.deepcopy(REPORT)
    fake.replies += [reply(), {"content": json.dumps({"issues": [], "gaps": []})}]
    reasoning.apply(db, control, None, question=Q, now=T0 + 10, task_id="now",
                    gateway=make_gateway(fake, key_file, tmp_path))
    assert not [x for x in control["limitations"] if x.startswith("Working memory not included")]

    def broken(*a, **k):
        raise ZeroDivisionError("a bug, not a missing record")
    monkeypatch.setattr(working_memory, "assemble", broken)
    fake.replies += [reply(), {"content": json.dumps({"issues": [], "gaps": []})}]
    with pytest.raises(ZeroDivisionError):
        reasoning.apply(db, copy.deepcopy(REPORT), None, question=Q, now=T0 + 10, task_id="now",
                        gateway=make_gateway(fake, key_file, tmp_path))
