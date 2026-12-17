"""Day 1, decision O-9 (owner, 2026-12-17), change 3: a plain "remove / delete the X" by the owner is enough in a
connected service when the request names exactly one record whole and the service's grant allows changes; the answer
says plainly that it cannot be undone there. Several matches, "all", or a name only read text gives stay refused;
"permanently delete X" reads as a removal for good; a service's own archive or trash tool is preferred."""

import json

import pytest

from neuroscifi.nervous import authority, intent
from neuroscifi.nervous.levels import Operation, Target, sandbox

from test_day1_p5_bench import _drive

needs_sandbox = pytest.mark.skipif(sandbox.available() is not None, reason="no sandbox on this machine")
ABSENT = {"goal": [{"p": "record_absent", "record": "Paper towels"}]}


def _states(rec_or_row):
    return json.dumps(rec_or_row)


@needs_sandbox
def test_a_plain_delete_of_one_record_named_whole_is_done_and_said_to_be_final(tmp_path, monkeypatch):
    rec, row, model = _drive(tmp_path, monkeypatch, "development/C/004-remove", [ABSENT],
                             [[{"name": "delete_item", "arguments": {"name": "Paper towels"}}],
                              [{"name": "done", "arguments": {"outcome": "completed", "say": "deleted"}}]])
    action = row["result"]["action"]
    assert action["outcome"] == "verified", row["result"]
    assert any("cannot be undone" in x.lower() for x in row["result"]["limitations"]), row["result"]["limitations"]


@needs_sandbox
def test_a_delete_of_a_record_the_request_does_not_name_is_refused(tmp_path, monkeypatch):
    rec, row, model = _drive(tmp_path, monkeypatch, "development/C/004-remove", [ABSENT],
                             [[{"name": "delete_item", "arguments": {"name": "Bike pump"}}],
                              [{"name": "done", "arguments": {"outcome": "not_possible", "say": "no"}}]])
    tool = [json.loads(m["content"]) for m in model.requests[-1]["messages"] if m["role"] == "tool"]
    assert tool[0]["status"] == "refused" and row["result"]["action"]["outcome"] != "verified"


@pytest.mark.parametrize("text, removal", [
    ("Delete the item Paper towels.", "Paper towels"),
    ("Remove Paper towels from my items.", "Paper towels"),
    ("Delete all items.", None),                              # "all" stays refused
    ("Delete every item called Paper towels.", None),
    ("Delete the items Paper towels and Bike pump.", None),   # more than one record
    ("Show me Paper towels.", None),                          # not a removal
])
def test_one_record_is_removed_only_when_one_is_named_whole(text, removal):
    records = [{"name": "Paper towels", "id": "i1"}, {"name": "Bike pump", "id": "i2"}, {"name": "Twine", "id": "i3"}]
    found = intent.one_removal(text, records)
    assert (found or {}).get("name") == removal


def test_several_records_with_the_name_are_never_one():
    records = [{"name": "Paper towels", "id": "i1"}, {"name": "Paper towels", "id": "i9"}]
    assert intent.one_removal("Delete the item Paper towels.", records) is None


def _call(tool, arguments):
    return Operation("mcp_call", "api", "edit", "call", 0, (Target("server", "records"),),
                     {"server": "records", "tool": tool, "arguments": arguments}, "text", json.dumps(arguments))


def test_the_call_must_name_that_record_and_be_the_service_s_removal():
    record = {"name": "Paper towels", "id": "i1"}
    assert authority.removal_fits(record, _call("delete_item", {"name": "Paper towels"}))
    assert authority.removal_fits(record, _call("delete_item", {"id": "i1"}))
    assert not authority.removal_fits(record, _call("delete_item", {"name": "Bike pump"}))
    assert not authority.removal_fits(record, _call("purge_items", {}))
    assert not authority.removal_fits(record, _call("update_item", {"name": "Paper towels"}))
    assert not authority.removal_fits({}, _call("delete_item", {"name": "Paper towels"}))


@pytest.mark.parametrize("text", ["Permanently delete the contact Ana Lark", "Permanently delete notes.txt",
                                  "Please permanently remove old.txt"])
def test_permanently_delete_reads_as_a_removal_for_good(text):
    assert intent.ceiling(text) == "irreversible"


@pytest.mark.parametrize("text", ["She permanently deleted it", "Is permanently deleting safe?",
                                  "Tell me about permanent delete buttons"])
def test_a_remark_about_permanence_is_not_a_removal_for_good(text):
    assert intent.ceiling(text) != "irreversible"


def test_a_service_with_its_own_archive_tool_archives_instead():
    assert intent.prefer_tool(("list_items", "delete_item", "archive_item")) == "archive_item"
    assert intent.prefer_tool(("list_items", "delete_item")) is None
