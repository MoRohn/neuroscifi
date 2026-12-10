"""`nsf learning explain` (learning/explain.py, RECURSIVE R8-A): the five answers about the usual gap (labels from later
readings, no candidate, practice refused by its fidelity check), every number from the gap's stored figures and every
id named one the database holds; a label never called wrong or an error; after a forget no id that is gone; a
candidate's test and where it applies; refusals; and the extended word ban on the texts the owner reads of learning."""
import ast
import json
from pathlib import Path
import re

import pytest

from learning_gapkit import CAMERA, EPOCH, T0
from learning_ownerkit import CELL, FAILED, NIGHT, REST, individual, waiting_candidate
from neuroscifi import cli
from neuroscifi.instance import governance, store
from neuroscifi.learning import config, explain, record, status

LATER = NIGHT + 3 * 86_400.0
SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
ID = re.compile(r"\b(lt|lg|lh|le|lc|lp|slc)_[0-9a-f]{32}\b")
TABLES = {"lt": "learning_traces", "lg": "learning_gaps", "lh": "learning_hypotheses", "le": "learning_experiments",
          "lc": "learning_candidates", "lp": "learning_policies", "slc": "sleep_cycles"}
# the self-description's ban (tests/test_self_description.py) and the words never said of the agent (spec 15.5 R12,
# the owner's wording rules)
_SELF = (r"conscious|consciousness|sentien\w*|aware|awareness|feel\w*|emotion\w*|mood|verdict\w*|supported|smarter|"
         r"improved|learned to")
WIDENED = re.compile(rf"\b(?:{_SELF})\b", re.I)                           # the self-description's own strings
BANNED = re.compile(rf"\b(?:{_SELF}|improv\w*|better)\b", re.I)            # this package's owner texts


def named(db, text):
    """Every id the text names, each checked to exist."""
    found = {m.group(0) for m in ID.finditer(text)}
    for ident in found:
        table = TABLES[ident.split("_")[0]]
        assert db.execute(f"SELECT 1 FROM {table} WHERE id=?", (ident,)).fetchone(), ident
    return found


def test_learning_explain_the_usual_gap_answers_all_five_from_its_records(tmp_path, monkeypatch):
    kit, gap, cycles = individual(tmp_path, monkeypatch)
    db = kit.db
    shown = explain.build(db, None, LATER)
    assert (shown["gap"], shown["candidate"]) == (gap, None)
    text = "\n".join(shown["lines"])
    ids = named(db, text)
    assert ids == set(shown["ids"]) | {gap}
    figures = record.gap_figures(db.execute("SELECT next_values FROM learning_gaps WHERE id=?", (gap,)).fetchone()[0])
    assert (figures["cell_labelled"], figures["cell_suspect"], figures["rest_labelled"], figures["rest_suspect"]) == \
        (CELL[0], CELL[1], REST[0], REST[1])
    wrong = shown["answers"]["going_wrong"]
    assert wrong[0] == (
        f"Among camera decisions while a change signal stayed below the threshold (d.camera), {CELL[1]} of {CELL[0]} "
        "labelled decisions made when a change seemed to be building up had later readings that did not fit what "
        f"your Neuro agent acted on, against {REST[1]} of {REST[0]} of the other labelled decisions there "
        f"({CELL[1] / CELL[0]:.3f} against {REST[1] / REST[0]:.3f}; the lower end of the difference, at 90 %, is "
        f"{figures['difference_low']:.3f}).")
    assert "Cause (change_building): the decisions were made while a change seemed to be building up." in wrong
    refs = [r for (r,) in db.execute("SELECT ref FROM learning_refs WHERE gap_id=? AND kind='trace'", (gap,))]
    assert len(refs) == CELL[1] and len(set(refs) & ids) == min(len(refs), explain.TRACES_NAMED)
    evidence = shown["answers"]["evidence"]
    assert evidence[0] == "No change was made for this gap: no candidate was built."
    hypotheses = db.execute("SELECT id, label FROM learning_hypotheses WHERE gap_id=? ORDER BY created_at, id",
                            (gap,)).fetchall()
    assert hypotheses and all(f"Explanation {hid} ({label}):" in text and hid in ids for hid, label in hypotheses)
    assert "No experiment has tested these explanations: nothing was searched or tested in practice." in evidence
    nights = [s for s in evidence if s.startswith("Night of ")]
    assert [c for c in cycles if any(c in s for s in nights)] == cycles
    assert all("(F3, F4)" in s for s in nights) and "Waiting: 0 of 30" in nights[-1] and "Waiting" not in nights[0]
    assert shown["answers"]["applies"] == ["No change applies: your Neuro agent decides camera decisions while a "
                                           "change signal stayed below the threshold (d.camera) by the rules in force "
                                           "(rules-v1)."]
    uncertain = shown["answers"]["uncertain"]
    assert uncertain[:2] == [explain.BLIND_SPOT, explain.NOT_AN_OUTCOME]
    assert f"Only the lower end of the difference is stored ({figures['difference_low']:.3f}); how large it is above " \
           "that is not known." in uncertain
    assert "Explanations still open: acted_during_change, reference_late, readings_too_noisy." in uncertain
    assert shown["answers"]["next"] == [
        "The gap waits until 30 new decisions are recorded (0 so far): practice failed its check on its last try "
        f"({status.checks_words(FAILED)}), and it is checked again then."]
    assert shown["lines"][:2] == [f"Gap {gap} (change_building in d.camera, investigating):", status.PROPOSE_SENTENCE]
    # a label is never called wrong or an error
    assert not any("wrong" in s.lower() for s in wrong)
    assert not any("error" in s.lower().replace("not an error count", "") for s in wrong + evidence)
    assert not BANNED.search(text)


def test_learning_explain_at_observe_says_the_night_does_not_run(tmp_path, monkeypatch):
    kit, gap, _ = individual(tmp_path, monkeypatch, nights=1)
    config.save(kit.db, config.LearningConfig(mode="observe", match_min=30), LATER, by="owner:cli")
    shown = explain.build(kit.db, gap, LATER)
    assert status.PROPOSE_SENTENCE not in shown["lines"]
    assert shown["answers"]["next"][0].startswith("Learning is observe: the night step does not run")
    assert shown["answers"]["next"][1].startswith("Once learning is propose, the gap waits until 30 new decisions")


@pytest.mark.parametrize("forget", ["camera", "epoch"])
def test_learning_explain_after_a_forget_names_nothing_that_is_gone(tmp_path, monkeypatch, forget):
    kit, gap, _ = individual(tmp_path, monkeypatch, nights=1)
    before = named(kit.db, "\n".join(explain.build(kit.db, gap, LATER)["lines"]))
    traces = {i for i in before if i.startswith("lt_")}
    assert traces
    if forget == "camera":
        assert governance.forget_camera(kit.db, CAMERA, LATER)["status"] == "forgotten"
    else:
        governance.forget_epoch(kit.db, EPOCH, LATER)
    shown = explain.build(kit.db, None, LATER + 10)
    assert shown["gap"] == gap
    after = named(kit.db, "\n".join(shown["lines"]))       # every id still named exists
    assert shown["lines"][0] == f"Gap {gap} (change_building in d.camera, invalidated):"
    assert any(s.startswith("The gap was invalidated (") for s in shown["answers"]["going_wrong"])
    assert shown["answers"]["next"] == ["Nothing: an invalidated gap is never taken up again."]
    if forget == "epoch":
        assert not {i for i in after if i.startswith("lt_")}
        assert "None of the decisions it rested on is still kept." in shown["answers"]["going_wrong"]
        assert kit.db.execute("SELECT count(*) FROM learning_traces").fetchone()[0] == 0


def test_learning_explain_a_candidate_its_test_and_where_it_applies(tmp_path):
    kit, gap, cid, tid, did = waiting_candidate(tmp_path)
    shown = explain.build(kit.db, cid, T0 + 400)
    assert (shown["gap"], shown["candidate"]) == (gap, cid)
    text = "\n".join(shown["lines"])
    assert named(kit.db, text) >= {gap, cid, tid}
    assert shown["answers"]["applies"][:4] == [
        f"Candidate {cid} (passed its own practice test and waits for you) was built for camera decisions while a "
        "change signal stayed below the threshold (d.camera); it changes a decision only while the executive's rule "
        "is learned-v1 (now rules-v1).",
        "Its test ran on 36 unseen practice situations: a gain of 0.050 per decision over the rules in force, its "
        "lower end 0.010.",
        "Of the 32 decisions it changed in its test, 30 lay in the gap's situations.",
        "It was tested on practice situations only, not on your own recorded decisions."]
    assert shown["answers"]["next"][0] == f"Candidate {cid} waits for you: `nsf learning adopt {cid}` adopts it."
    assert explain.build(kit.db, None, T0 + 400)["candidate"] is None     # none active: the latest gap
    record.activate(kit.db, cid, T0 + 500)
    assert explain.build(kit.db, None, T0 + 600)["candidate"] == cid      # the active candidate by default
    assert not BANNED.search(text)


def test_learning_explain_command_prints_the_answers_and_refuses_an_unknown_id(tmp_path, monkeypatch, capsys):
    kit, gap, _ = individual(tmp_path, monkeypatch, nights=1)
    path = kit.db.execute("PRAGMA database_list").fetchone()[2]
    kit.db.close()
    assert cli.main(["learning", "explain", "--db", path]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith(f"Gap {gap} ") and [h + ":" for h in explain.HEADINGS.values()] == \
        [line for line in out if line.endswith(":") and not line.startswith(("Gap", " "))]
    assert cli.main(["learning", "explain", gap, "--db", path, "--json"]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["gap"] == gap and set(printed["answers"]) == set(explain.ANSWERS) and gap in printed["ids"]
    for bad in ("lg_" + "0" * 32, "lc_" + "0" * 32, "lt_" + "0" * 32):
        assert cli.main(["learning", "explain", bad, "--db", path]) == 2
        assert bad in capsys.readouterr().err


def test_learning_explain_with_no_gap_says_there_is_nothing_yet(tmp_path):
    db = store.create(tmp_path / "individual.sqlite", T0)
    config.save(db, config.LearningConfig(mode="observe"), T0, by="owner:cli")
    shown = explain.build(db, None, T0 + 10)
    assert shown["lines"][0] == explain.NOTHING and shown["ids"] == []
    assert explain.short(db, T0 + 10)["answers"]["going_wrong"] == explain.NOTHING
    config.save(db, config.LearningConfig(mode="off"), T0 + 20, by="owner:cli")
    assert explain.short(db, T0 + 30) is None


def _strings(path):
    """The string constants of a module that are not docstrings."""
    tree = ast.parse(path.read_text())
    docs = {id(node.body[0].value) for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.ClassDef)) and node.body
            and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]


@pytest.mark.parametrize("module", ["learning/status.py", "learning/explain.py", "self_description.py"])
def test_learning_owner_texts_keep_the_word_ban(module):
    """The self-description's ban, with the words never said of the agent added (verdict, supported, smarter,
    improved, learned to; and, for this package's owner texts, better)."""
    words = BANNED if module.startswith("learning/") else WIDENED
    found = [s for s in _strings(SRC / module) if words.search(s)]
    assert found == []
    assert words.search("it was improved") and words.search("a supported claim") and words.search("it learned to")
