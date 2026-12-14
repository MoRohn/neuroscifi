"""v1 fix lane F3, architecture review item 4 (brief's "moment to earn": "I've revised the draft and left your edits
intact. Nothing has been sent." — "the last sentence requires a record of actual effects"): the product's own What
changed? answer (webcortex/whatchanged.py build) says the effects since the task finished, from records only.

Before, only the journeys' harness composed those two sentences; the product's answer said nothing of them. Now:
  drafts   every file the artifact pipeline revised since (the placements of artifacts/revise.py write, and the kind of
           write its "exported" event records): whether it was a revision and whether the owner's edits were kept
           (a three-way merge whose kept edits were read back); a placement whose write kind is not recorded is
           uncertain, named;
  sent     the action steps since that send something out (risk `outward`, allowed): performed ones are sent; one
           begun and never acknowledged (`performing`) may have been, so it is uncertain, named. "Nothing has been
           sent." only when that record is empty.
Expected sentences are written here from the brief's words, never copied from the builder's output."""
import json
from pathlib import Path
import sys

import pytest
import test_v1_n2_revise as ng

from neuroscifi.artifacts import revise
from neuroscifi.instance import store
from neuroscifi.webcortex import whatchanged

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "nervous"))
import nervous_rowkit as kit  # noqa: E402

T0 = ng.T0
folder = ng.folder
TASK = "33333333-3333-3333-3333-333333333333"


def research(db, finished_at):
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, budget, usage, created_at, updated_at, "
                   "finished_at, result) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                   (TASK, "What were the sales by month?", "quick_lookup", "completed", "console",
                    json.dumps({"max_queries": 4, "max_pages": 8}), "{}", finished_at - 1, finished_at, finished_at,
                    json.dumps({"summary": "February sales were 12."})))


def revised_with_the_owners_edit(db, work):
    ng.first_write(db, work)                                               # written before the task finished
    research(db, T0 + 5)
    ng.owner_edits_caption(work)
    (work / "sales.csv").write_bytes(ng.SECOND)
    gen2 = ng.make(db, work, T0 + 10)
    revise.preview(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 11)
    revise.write(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 12)


def test_f3_what_changed_says_the_draft_was_revised_with_the_owners_edits_and_nothing_was_sent(folder):
    db, work = folder
    revised_with_the_owners_edit(db, work)
    out = whatchanged.build(db, TASK, T0 + 20)
    (draft,) = out["drafts"]["value"]
    assert draft["path"] == str(work / "report.html") and draft["revised"] is True and draft["owner_edits_kept"]
    assert out["drafts"]["settled"] and out["sent"]["value"] == {"sent": 0, "may_have_been_sent": 0}
    assert out["sent"]["settled"] and "sent" not in out["uncertain"] and "drafts" not in out["uncertain"]
    assert "I revised report.html and left your edits intact." in out["sentence"]
    assert out["sentence"].endswith("Nothing has been sent.") or "Nothing has been sent." in out["sentence"]


def test_f3_control_a_draft_written_before_the_task_finished_is_not_said_again(folder):
    db, work = folder
    ng.first_write(db, work)
    research(db, T0 + 5)
    out = whatchanged.build(db, TASK, T0 + 20)
    assert out["drafts"]["value"] == [] and out["drafts"]["settled"]
    assert "revised" not in out["sentence"] and "Nothing has been sent." in out["sentence"]


def test_f3_an_outward_step_since_is_counted_and_one_cut_off_is_uncertain(folder):
    db, work = folder
    revised_with_the_owners_edit(db, work)
    gid = ng.grant(db, work, "persistent")
    act = "44444444-4444-4444-4444-444444444444"
    kit.task(db, act, at=T0 + 13, objective="send the report to the finance desk")
    kit.episode(db, "ne_" + "4" * 32, act, at=T0 + 14, verbs=("communicate",))
    kit.step(db, "ne_" + "4" * 32, 1, at=T0 + 15, verb="communicate", risk="outward", grant_id=gid, op="write_file")
    out = whatchanged.build(db, TASK, T0 + 20)
    assert out["sent"]["value"] == {"sent": 1, "may_have_been_sent": 0} and out["sent"]["settled"]
    assert "1 thing was sent since." in out["sentence"] and "Nothing has been sent." not in out["sentence"]
    kit.step(db, "ne_" + "4" * 32, 2, at=T0 + 16, verb="communicate", risk="outward", grant_id=gid, op="write_file",
             result="performing", verdict="unknown", channel="none")
    out = whatchanged.build(db, TASK, T0 + 20)
    assert out["sent"]["value"] == {"sent": 1, "may_have_been_sent": 1} and not out["sent"]["settled"]
    assert "sent" in out["uncertain"] and "Nothing has been sent." not in out["sentence"]
    kit.step(db, "ne_" + "4" * 32, 3, at=T0 + 17, verb="create", risk="persistent", grant_id=gid)   # control:
    assert whatchanged.build(db, TASK, T0 + 20)["sent"]["value"] == {"sent": 1, "may_have_been_sent": 1}  # not out


@pytest.mark.parametrize("family_asks", [True, False])
def test_f3_the_same_fields_reach_every_surface_and_a_phone_not_marked_reads_none_of_them(folder, family_asks):
    from neuroscifi.webcortex import resume
    db, work = folder
    revised_with_the_owners_edit(db, work)
    with store.write(db):
        db.execute("UPDATE web_tasks SET family=? WHERE id=?", ("f" * 64 if family_asks else None, TASK))
    out = resume.answer(db, "what_changed", T0 + 20, family="f" * 64 if family_asks else None, task_id=TASK)
    wc = out["what_changed"]
    if family_asks:          # the owner's files and actions are not a phone's to read
        assert wc["drafts"]["value"] is None and wc["sent"]["value"] is None
        assert {"drafts", "sent"} <= set(wc["withheld"]) and "report.html" not in json.dumps(out)
    else:
        assert wc["drafts"]["value"][0]["owner_edits_kept"] and wc["sent"]["value"]["sent"] == 0
