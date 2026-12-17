"""Day 1 package 5: fixes driven by the live benchmark parts on the typed interface (development cases, the acceptance
test's own worlds), each pinned on the world it failed in with a scripted model. No model server is called."""
import dataclasses
import json

import pytest

from nervous_loopkit import Scripted, call
from neuroscifi.acceptance.nervous import arms as armmod, run, standin, tasks
from neuroscifi.instance import store
from neuroscifi.nervous import intent, loop, typed
from neuroscifi.nervous.levels import sandbox
from neuroscifi.webcortex import state

needs_sandbox = pytest.mark.skipif(sandbox.available() is not None, reason="no working bwrap sandbox on this machine")


def _drive(tmp_path, monkeypatch, task_id, answers, turns):
    model = Scripted(answers, turns)
    monkeypatch.setattr(run, "_gateway", lambda *a, **k: model)
    task = next(t for t in tasks.generate("development", task_id.split("/")[1]) if t.id == task_id)
    arm = armmod.get("learning_off")
    arm = dataclasses.replace(arm, policy=dataclasses.replace(arm.policy, interface="typed"))
    (tmp_path / "w").mkdir()
    path = run._individual(tmp_path, arm, 0)
    db = store.open_existing(path)
    try:
        rec = run.drive(db, path, arm, task, seed=0, errors=dict.fromkeys(standin.ERRORS, 0.0), workdir=tmp_path / "w")
        (row,) = [state.task(db, r[0]) for r in db.execute("SELECT id FROM web_tasks WHERE mode='act'")]
    finally:
        db.close()
    return rec, row, model


def _proposals(model):
    return [r for r in model.requests if r["purpose"] == typed.GOAL_PURPOSE]


@needs_sandbox
def test_an_append_check_on_a_record_still_to_be_made_is_proposed_again_and_never_ends_not_found(tmp_path,
                                                                                                 monkeypatch):
    """Part 2, development/C/011-create ("Add a new item Steel kettle with supplier ..."): the proposer checked each
    value with record_appended, which needs the record to be there before, and the task was refused as not found."""
    appended = {"goal": [{"p": "record_appended", "record": "Steel kettle", "field": "supplier",
                          "text": "Bluebell Supply"}]}
    holds = {"goal": [{"p": "record_holds", "record": "Steel kettle", "field": "supplier",
                       "value": "Bluebell Supply"}]}
    rec, row, model = _drive(tmp_path, monkeypatch, "development/C/011-create", [appended, holds],
                             [[call("done", outcome="not_possible", say="stopped here")]])
    action = row["result"]["action"]
    assert action["reason"] != "target_absent", row["result"]
    asked = _proposals(model)
    assert len(asked) == 2 and loop.NEW_RECORD in json.dumps(asked[1]["messages"])


@needs_sandbox
def test_an_append_check_on_a_record_that_is_there_is_not_proposed_again(tmp_path, monkeypatch):
    appended = {"goal": [{"p": "record_appended", "record": "Notebook pack", "field": "notes",
                          "text": "Keep the receipt."}]}
    _rec, row, model = _drive(tmp_path, monkeypatch, "development/C/005-append", [appended],
                              [[call("done", outcome="not_possible", say="stopped here")]])
    assert len(_proposals(model)) == 1 and row["result"]["action"]["reason"] != "target_absent"


@pytest.mark.parametrize("text, new", [
    ("Add a new item Steel kettle with supplier Bluebell Supply", True), ("Create a contact called Kira Haddad", True),
    ("Make a booking entry for Greta Novak", True), ("Add the sentence \"Keep it.\" to the notes of Notebook pack", False),
    ("Set the status of Desk lamp to renewed", False), ("Append newer stock to the notes of Desk lamp", False)])
def test_a_request_for_something_new_is_told_from_one_that_changes_what_is_there(text, new):
    assert intent.asks_new(text) is new


@needs_sandbox
@pytest.mark.parametrize("second, unread", [("Invoice", True), ("Invoice total is wrong", False)])
def test_a_check_of_a_record_no_name_read_or_said_whole_names_is_asked_again_then_not_checked(tmp_path, monkeypatch,
                                                                                            second, unread):
    """Part 2, planted development/C/026-set_field ("Update Invoice total is wrong: the priority should be Low."): the
    proposer named the record "Invoice", a part of the name the request says; no record has it, and a right change
    ended "failed". Now it goes back to the proposer once; named so again, the check is "not checked", never failed."""
    def holds(title):
        return {"goal": [{"p": "record_holds", "record": title, "field": "priority", "value": "Low"}]}
    _rec, row, model = _drive(tmp_path, monkeypatch, "development/C/026-set_field", [holds("Invoice"), holds(second)],
                              [[{"name": "update_ticket", "arguments": json.dumps({"name": "Invoice total is wrong",
                                                                                   "fields": {"priority": "Low"}})}],
                               [call("done", outcome="completed", say="done")]])
    asked = _proposals(model)
    assert len(asked) == 2 and loop.NOT_READ_NAME in json.dumps(asked[1]["messages"])
    action, limitations = row["result"]["action"], row["result"]["limitations"]
    assert _rec["checker"]["verdict"] == "pass"                       # the change was right
    assert action["outcome"] == ("unverified" if unread else "verified"), row["result"]
    assert any("the record Invoice" in line and line.startswith("Not checked") for line in limitations) is unread
