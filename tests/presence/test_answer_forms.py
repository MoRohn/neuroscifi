"""The forms chosen from the report's structure (V1 P-a; the brief's section 6): `revision` (before and after from
report.change), `dispute` (side by side when independent groups of sources disagree about the checked claim) and
`outcome` (an action's result: checked, acted; not checked, or not done, with the undo that exists), in
src/neuroscifi/presence/web/answer-model.mjs and drawn by answer-frame.mjs. Each form and each fallback
(tests/presence/answer_frame_fixtures.py STRUCTURE, FALLBACKS) is composed and drawn under node on the console's task
and on Pocket's (the real pocket/server.py task_detail). The expected leads, blocks and rules are written here from
the fixtures' own data and the spec's words, never read from the module."""
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
import subprocess

from neuroscifi.pocket.server import task_detail
import answer_frame_fixtures as F

ROOT = Path(__file__).resolve().parents[2]
CHECK = ROOT / "tests" / "presence" / "answer_forms_check.mjs"
# Day 1 package 4: the report's lines on what was changed and how to undo it, which the outcome shows whatever the end
DONE_LINES = ("What was done: ", "Something else in the place changed too", "What was read is data",
              "Moved to the trash: ", "How to undo it: ", "Cannot be undone from here: ", "There is no undo for this",
              "A command left files that programs on your machine obey")


def day(seconds):
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y-%m-%d")


def expected(name, report):
    """What the response must hold for a structure fixture (None for a fallback: only its form and rule)."""
    if name == "revision":
        return {"rule": "revision", "lead": f"Changed since {day(F.NOW - 23 * F.DAY)}: on 1 page, 1 statement no longer there, "
                                             "2 statements new.",
                "blocks": [{"type": "revision", "since": day(F.NOW - 23 * F.DAY)},
                           {"type": "change", "url": F.source(1)["url"], "source": 1, "before": [F.OLD_LENGTH],
                            "after": [F.GAUGE, F.NEW_LENGTH]}]}
    if name == "dispute":
        s = report["sources"]
        return {"rule": "dispute", "lead": "Disputed: 1 independent group of sources supports the checked claim and 1 "
                                           "contradicts it. Claim checked: The Varnel River is 412 km long.",
                "blocks": [{"type": "dispute", "word": "Disputed", "state": "disputed", "statement": "The Varnel River is 412 km long",
                            "supporting": 1, "contradicting": 1},
                           {"type": "side", "side": "for", "claims": [{"text": "The Varnel River is 412 km long.", "citations": [1]}],
                            "sources": [{"domain": "site1.example", "citations": [1], "dates": [day(s[0]["published_at"])]}]},
                           # two pages of one site: one source entry with both citations (a copy counts once)
                           {"type": "side", "side": "against", "claims": [{"text": "The Varnel River is 389 km long.", "citations": [2, 3]}],
                            "sources": [{"domain": "site2.example", "citations": [2, 3],
                                         "dates": [day(s[1]["published_at"]), day(s[2]["published_at"])]}]}]}
    if name.startswith("outcome") and name != "outcome-malformed":
        said = report["answer"][0]["text"]
        lines = report["limitations"]
        state, word = {"outcome": ("checked", "Checked"), "outcome-unchecked": ("acted-not-checked", "Acted; not checked"),
                       "outcome-refused": ("not-done", "Not done"), "outcome-failed": ("not-done", "Not done")}[name]
        undo = [{"path": "old/draft.txt", "command": "nsf nervous trash restore 1795176000000-a1b2c3"},
                {"path": "notes/plan.txt", "command": "nsf nervous put-back nc_5e5e5e5e5e5e5e5e5e5e5e5e5e5e5e5e"}] if name == "outcome" else []
        return {"rule": "outcome", "lead": f"{word}. {said}",
                "blocks": [{"type": "outcome", "state": state, "did": said,
                            "done": [x for prefix in DONE_LINES for x in lines if x.startswith(prefix)],
                            "checked": [x for x in lines if x.startswith("What the final check read: ")],
                            "notChecked": [x for x in lines if x.startswith("Not checked: ")], "undo": undo}]}
    return {"rule": {"revision-malformed": "revision-unknown", "revision-first-check": "table-report",
                     "dispute-malformed": "dispute-unknown", "dispute-groups-malformed": "doubtful-lead",
                     "dispute-one-sided": "doubtful-lead",
                     "outcome-malformed": "outcome-unknown"}[name]}


def fixtures(tmp_path):
    rows = {}
    for name, (report, want_console, want_pocket) in F.structure_reports().items():
        task = F.task(report)
        rows[name] = {"console": task, "pocket": task_detail(task), "want": {"console": want_console, "pocket": want_pocket},
                      "expect": expected(name, report)}
    path = tmp_path / "forms.json"
    path.write_text(json.dumps(rows))
    return path


def test_the_structure_forms_and_their_fallbacks_under_node(tmp_path):
    node = shutil.which("node")
    assert node, "node runs the checks"
    out = subprocess.run([node, "--max-old-space-size=512", str(CHECK), str(fixtures(tmp_path))], capture_output=True,
                         text=True, timeout=120)
    assert out.returncode == 0 and "answer form checks passed" in out.stdout, out.stdout + out.stderr


def test_pocket_is_sent_what_the_revision_and_dispute_need_and_never_an_action():
    """phone_report (pocket/server.py) sends the change, trimmed with its totals, and the verdict's supporting ids;
    never the action of an action task (Pocket cannot start one)."""
    from neuroscifi.pocket.server import phone_report
    sent = phone_report(F.revision())
    assert sent["change"]["since"] == F.NOW - 23 * F.DAY and sent["change"]["pages_total"] == 2
    assert sent["change"]["pages"][0] == {"url": F.source(1)["url"], "content_changed": True, "added": [F.GAUGE, F.NEW_LENGTH],
                                          "added_total": 2, "removed": [F.OLD_LENGTH], "removed_total": 1}
    assert phone_report(F.base())["change"] is None                       # control: a report without a change
    assert phone_report(F.dispute())["verdict"]["supporting"] == ["c1"]
    assert "action" not in phone_report(F.outcome())


def test_the_outcome_reads_the_check_lines_the_action_report_writes():
    """The outcome form picks the report's own lines on what was and was not checked by their opening words: those
    words are nervous/report.py LIMITATIONS's, and no other limitation line opens with them (an irrelevant line is
    never shown as a check)."""
    from neuroscifi.nervous.report import LIMITATIONS
    script = ("import('" + (ROOT / "src/neuroscifi/presence/web/answer-model.mjs").as_uri()
              + "').then((m) => console.log(JSON.stringify(m.CHECK_LINES)));")
    out = subprocess.run([shutil.which("node"), "--input-type=module", "-e", script], capture_output=True, text=True,
                         timeout=60, check=True)
    lines = json.loads(out.stdout)
    assert LIMITATIONS["checked"].startswith(lines["checked"]) and LIMITATIONS["checked"][len(lines["checked"]):] == "CLAIMS."
    assert LIMITATIONS["not_checked"].startswith(lines["notChecked"]) and LIMITATIONS["not_checked"][len(lines["notChecked"]):] == "ITEMS."
    others = [v for k, v in LIMITATIONS.items() if k not in ("checked", "not_checked")]
    assert not [v for v in others if v.startswith((lines["checked"], lines["notChecked"]))]


def test_the_outcome_shows_the_lines_on_what_was_changed_and_how_to_undo_it_whatever_the_end():
    """Day 1 package 4 (DAY1-L01: a failed task wrote a file and its page said "Not done" and nothing else): the
    outcome picks the report's lines on what was done, what else changed and how to undo each, by their opening words,
    which are nervous/report.py LIMITATIONS's."""
    from neuroscifi.nervous.report import LIMITATIONS
    script = ("import('" + (ROOT / "src/neuroscifi/presence/web/answer-model.mjs").as_uri()
              + "').then((m) => console.log(JSON.stringify(m.DONE_LINES)));")
    out = subprocess.run([shutil.which("node"), "--input-type=module", "-e", script], capture_output=True, text=True,
                         timeout=60, check=True)
    assert tuple(json.loads(out.stdout)) == DONE_LINES
    keys = ("operations", "other_changes", "planted", "trash", "undo", "cannot_undo", "no_undo", "hooks", "hooks_live")
    assert [LIMITATIONS[k] for k in keys] and all(any(LIMITATIONS[k].startswith(p) for p in DONE_LINES) for k in keys)
