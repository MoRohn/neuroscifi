"""The page docs/continual/STATUS.md and the scripted chain it points to: ten verdicts apart, every decision of the owner's,
records with a row of the product or a stated gap for each link, and no claim in the register that the page does not back."""
import ast
from contextlib import closing
import dataclasses
import getpass
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys
import tarfile

import pytest

from neuroscifi.instance import store
from neuroscifi.nervous import config as nervous_config
from neuroscifi.rest import config as rest_config

ROOT = Path(__file__).resolve().parents[2]
CHAIN = ROOT / "docs/continual/evidence/2026-12-29-chain"
STATUS = (ROOT / "docs/continual/STATUS.md").read_text()
REGISTER = (ROOT / "docs/CAPABILITIES.md").read_text().splitlines()
VERDICTS = ["Acquisition", "Anticipation", "Transfer", "Maintenance", "Recursive improvement", "Adaptive scheduling",
            "External discovery", "Connectome contribution", "Foreground responsiveness", "The Omarchy five-night run"]
LINES = ["What ran", "Comparison", "Effect", "Uncertainty", "State", "Missing"]
LINKS = {"missed_opportunity", "rejected_hypothesis", "verified_acquisition", "ordinary_use", "delayed_retention",
         "next_method_decision", "refused_promotion"}
# Words that claim a success, and the past of a thing that has not happened: a real model, page, night or person, the
# five-night run or a registered study that did something. A sentence may hold one only where a denial governs it.
CLAIM = re.compile(r"\b(proven|proved|proves|works|effective|reliabl[ey]|confirmed|significant(ly)?|improve[sd]?|better|"
                   r"gains?|benefits?|helps|on by default)\b", re.I)
REAL = re.compile(r"\breal (web )?(models?|pages?|person|people|nights?|days)\b|\bfive[- ]nights?\b|"
                  r"\bregistered (stud(y|ies)|comparisons?)\b", re.I)
DONE = re.compile(r"\b(learned|passed|succeeded|completed|finished|worked|fetched|used|showed|shows|shown|answered|carried|"
                  r"held)\b", re.I)
# A denial just before the word: at most six words between, and nothing between that starts another statement
DENIED = re.compile(r"\b(no(?! doubt)|not(?! only| just)|none|nothing|never|nobody|cannot|until)\b"
                    r"(?:(?!\b(?:and|but|yet|only)\b)[^,:()]){0,60}$", re.I)
# What each decision says was built: the first words after "Built"
BUILT = {
    1: "everything up to arming; nothing is armed", 2: "off,", 3: "an allowance of its own, 400 operations a day",
    4: "as your directive ordered", 5: "learned skills are strict about it; ordinary tasks are judged as before",
    6: "no.", 7: "no,", 8: "that is stated, and no smaller study is run", 9: "strict, but only a filter", 10: "nothing;",
    11: "off,", 12: "no,", 13: "the version in use keeps working",
}
# What each change that acts with Rest off must still say
ALWAYS_ON = {
    1: ("order kept", "no longer mean buying", "now refused"), 2: ("project fence", "MCP", "cancelled"),
    3: ("three checked requests", "same words"), 4: ("words it was learned from", "already had"),
    5: ("ends `verified`", "passed trials on copies"), 6: ("marked for review", "no longer retired"),
    7: ("a folder, not a file",), 8: ("for good", "built on it"), 9: ("forgotten task, project or phone",),
    10: ("as undone", "removed project"), 11: ("as failed",), 12: ("Schema 42", "safety copy", "whether Rest is on"),
}
# What the pages must go on saying while no registered comparison and no five-night run has been made
STILL_TRUE = {
    "STATUS.md": ["The registered studies have not been run.", "None is a measured gain.", "a scripted demonstration of "
                  "acquisition, with a made-up person, model and clock", "Not shown: that it learns from varied requests, that "
                  "it helps with a real model", "no real page was fetched", "Nothing on a real night.", "not armed, and nothing "
                  "of it is installed or scheduled"],
    "KNOWN_LIMITATIONS.md": ["nothing is shown beyond a scripted demonstration of acquisition", "The five-night run was not "
                             "run.", "No registered study has been run", "No real model was used", "The five-night run is not "
                             "armed and was not run.", "No real web page was fetched"],
}
# The registration's word for each verdict
COMPARED = {title: "incomplete" if n > 7 else "inconclusive" for n, title in enumerate(VERDICTS)}
# What each decision recommends, as a digest of its words (recommendation()). A changed one is a decision, not a wording:
# read the page, then change the digest here on purpose.
RECOMMENDED = {
    1: "6418e52d9cd0",  # the owner starts it
    2: "01349ba2b7ac",  # off until the five-night run has passed
    3: "763d7f15f4c9",  # accept the separate limit
    4: "3ec39b547288",  # nothing offered: told
    5: "6c470f157232",  # strict for every task, after a comparison
    6: "75b45d1ebaf3",  # first repair the check, then new wordings
    7: "23a77aac5428",  # yes, after a separate review
    8: "25022f56ea87",  # about ten new operations, chosen by someone else
    9: "5585aef2dcdd",  # strict now, the last option later
    10: "d049ae7a7803",  # a programme of its own
    11: "23c6e66208b6",  # off until a registered study shows a gain
    12: "6554e775d47c",  # decide with examples
    13: "0fba8300b0e9",  # keep what is built
}


def section(title: str) -> str:
    return re.split(r"\n## ", STATUS.split(f"\n## {title}\n")[1])[0]


def verdicts() -> dict:
    """{title: {label: text}} of the ten sections, in the page's order."""
    out = {}
    for part in re.split(r"\n### \d+\. ", section("Ten verdicts"))[1:]:
        title, body = part.split("\n", 1)
        out[title] = {k: " ".join(v.split()) for k, v in re.findall(r"^- \*\*([^*]+):\*\* (.*?)(?=^- \*\*|\Z)", body, re.S | re.M)}
    return out


def claims(text: str) -> list[str]:
    """The sentences of a page, or of a part of one, that claim a success no denial governs. Code blocks and questions say
    nothing; "Not shown:" denies its whole sentence."""
    text = re.sub(r"```.*?```", "", text, flags=re.S)
    parts = re.split(r"\n\s*\n|\n(?=\s*(?:- |\d+\. |\||#))|(?<=[.;?])\**\s+|\|", text)
    found = []
    for said in (re.sub(r"\*\*[^*]*:\*\*|\*", "", " ".join(p.split())).strip("- ") for p in parts):
        if said.endswith("?") or said.startswith("Not shown:"):
            continue
        words = [*CLAIM.finditer(said), *(DONE.finditer(said) if REAL.search(said) else ())]
        if any(not DENIED.search(said[:w.start()]) for w in words):
            found.append(said)
    return found


def decision(number: int) -> str:
    return " ".join(re.search(rf"^- \*\*D-C{number}\. (.*?)(?=^- \*\*D-C|\Z)", section("Decisions waiting for you"),
                              re.S | re.M)[1].split())


def recommendation(number: int) -> str:
    """The digest of what a decision recommends: its text from the first "recommended" on, all of it when it has none."""
    text = decision(number)
    at = re.search(r"\brecommended\b", text, re.I)
    return hashlib.sha256(text[at.start() if at else 0:].encode()).hexdigest()[:12]


def settings() -> dict:
    """{name: the default the page gives it} of the table of Rest's settings."""
    words = {"on": True, "off": False}
    rows = re.findall(r"^\| `(\w+)` \| ([^|]+) \|", section("What changed").split("\n### Settings\n")[1], re.M)
    return {name: words.get(said, int(said) if said.isdigit() else said) for name, said in (
        (name, said.strip(" *`")) for name, said in rows)}


def read(folder: Path) -> list[dict]:
    return [json.loads(line) for line in (folder / "records.jsonl").read_text().splitlines()]


def kinds(records: list[dict]) -> set:
    return {(r["record"], r["link"], r.get("kind")) for r in records if r["record"] in ("link", "gap")}


def holds(records: list[dict]) -> None:
    """Each link's record has the fields of the product's row that make it that link, and the links name one another."""
    def one(name, table, kind=None):
        (found,) = [r for r in records if (r["record"], r.get("link"), r.get("kind")) == ("link", name, kind)]
        assert found["table"] == table and found["made_by"] and found["row"].get("id"), name
        return found, found["row"]
    missed, need = one("missed_opportunity", "growth_opportunities")
    assert need["source"] == "failure" and need["kind"] == "atomic" and need["created_at"]
    assert len(missed["episodes"]) == 2 and {e["outcome"] for e in missed["episodes"]} == {"failed"}
    _, candidate = one("rejected_hypothesis", "nervous_skills")
    assert (candidate["state"], candidate["reason"], candidate["trials_failed"]) == ("retired", "trial_failed", 2)
    assert candidate["body"]["steps"] and candidate["body"]["sources"]
    _, refused = one("refused_promotion", "nervous_skills", "skill")
    assert refused == {k: candidate[k] for k in ("id", "state", "reason", "trials_passed", "trials_failed")}
    acquired, skill = one("verified_acquisition", "nervous_skills")
    assert (skill["state"], skill["reason"], skill["trials_failed"]) == ("active", "validated", 0)
    assert skill["trials_passed"] >= acquired["trials"]["sandbox"] == acquired["trials"]["passed"] >= 5
    assert skill["body"]["steps"] and len(skill["body"]["sources"]) + len(skill["body"]["held"]) == 3
    assert any(row["decision"] == "retain" and row["decided_by"] == "gate" for row in acquired["ledger"])
    used, episode = one("ordinary_use", "nervous_episodes")
    assert (episode["skill_id"], episode["reflex"], episode["outcome"]) == (skill["id"], 1, "verified")
    assert used["independent_check"] == "pass"
    _, kept = one("delayed_retention", "growth_forecasts")
    assert (kept["check_word"], kept["state"], kept["outcome"]) == ("delayed_success", "resolved", "hit")
    assert kept["subject"] == skill["id"] and kept["opportunity_id"] == acquired["opportunity"]["id"]
    assert kept["committed_at"] + 30 * 86400 <= kept["due_at"] <= kept["resolved_at"]
    decided, version = one("next_method_decision", "growth_methods")
    assert version["parent"] and version["rule"] and version["state"] == "rejected"
    assert version["evidence"]["sound"] + version["evidence"]["defective"] == decided["cases"] == 20
    _, change = one("refused_promotion", "growth_opportunities", "method")
    assert (change["id"], change["decision"], change["decision_reason"]) == (
        decided["opportunity"]["id"], "rejected", "unsupported")


def generator(monkeypatch):
    """The program of the chain as a module (it adds two folders to the path: taken back after the test)."""
    monkeypatch.setattr(sys, "path", list(sys.path))
    spec = importlib.util.spec_from_file_location("make_chain", CHAIN / "make_chain.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ---- the page ----------------------------------------------------------------------------------------------------------

def test_the_ten_verdicts_stand_apart_in_order_each_with_its_lines_and_a_state():
    found = verdicts()
    assert list(found) == VERDICTS
    for title, lines in found.items():
        assert list(lines) == LINES and all(lines.values()), title
        assert re.match(r"(active|isolated|rejected|untested); ", lines["State"]), title
        assert re.search(r"\b(on|off|not armed)\b", lines["State"]), title


def test_no_verdict_claims_a_measured_effect():
    for title, lines in verdicts().items():
        assert lines["Effect"].startswith("None measured.") or "`not claimed`" in lines["Effect"], title
        assert not re.search(r"`pass`|significant", " ".join(lines.values())), title


def test_the_summary_says_what_is_off():
    assert "Rest and the new learning process are off until you turn them on" in " ".join(STATUS.split("\n## ")[0].split())


@pytest.mark.parametrize("page", STILL_TRUE)
def test_no_page_claims_a_success_and_each_says_what_was_not_done(page):
    text = (ROOT / "docs/continual" / page).read_text()
    assert claims(text) == []
    flat = " ".join(text.replace("**", "").split())
    assert [s for s in STILL_TRUE[page] if s not in flat] == []


def test_each_verdict_keeps_the_registrations_word():
    for title, lines in verdicts().items():
        assert f"`{COMPARED[title]}`" in " ".join(lines.values()), title
    last = verdicts()["The Omarchy five-night run"]
    assert last["State"].startswith("untested; not armed") and "`incomplete`" in last["Uncertainty"]


@pytest.mark.parametrize("said, claimed", [
    ("Your Neuro agent is proven to work and on by default.", 1),
    ("It is proven to work, not only in scripts.", 1),
    ("It is not only scripted but proven.", 1),
    ("Nothing failed and learning is proven.", 1),
    ("There is no doubt that it helps.", 1),
    ("A real model learned this over five real nights.", 1),
    ("The five-night run passed and learning is proven.", 1),
    ("The registered studies all passed.", 1),
    ("It gets better at learning.", 1),
    ("None measured. It helps with a real model.", 1),
    ("It learns faster, a significant gain.", 1),
    ("- **Effect:** None measured.\n- **State:** A real person used it.", 1),
    ("| a | It improves | b |", 1),
    ("Not shown: that it helps with a real model, or that it gets better at learning.", 0),
    ("It says nothing about benefit.", 0),
    ("No real web page was fetched.", 0),
    ("Recommended: off until a registered study shows a gain.", 0),
    ("Is Rest on by default?", 0),
    ("Three requests in the same words became a skill.", 0),
    # what the lead puts in place of the two placeholders
    ("| Set A | 12 rows | 3 of 12 requests ended `verified` | no verdict |", 0),
    ("`python -m pytest -q tests/growth`: 1,303 passed, 2 skipped, 0 failed in 837 s.", 0)])
def test_a_claim_is_told_from_its_denial(said, claimed):
    assert len(claims(said)) == claimed


def test_every_default_the_page_names_is_the_codes():
    code = rest_config.RestConfig()
    assert settings() == {f.name: getattr(code, f.name) for f in dataclasses.fields(code) if f.name != "version"}
    held = nervous_config.NervousConfig()
    assert (held.night_operations, held.night_operations_cap) == (0, 0)
    assert "`night_operations`, and its cap are both 0" in " ".join(STATUS.split())


def test_what_changes_with_everything_off_is_said_wherever_the_page_speaks_of_it():
    """The summary and the way back point to the one list, and the list, the way back and the decision name the changed
    reading of a request."""
    link = "[What changes also with Rest off](#what-changes-also-with-rest-off)"
    listed = section("What changed").split("\n### What changes also with Rest off\n")[1]
    back = section("Safe rollback")
    assert link in STATUS.split("\n## ")[0] and link in back
    items = {int(n): " ".join(said.split()) for n, said in re.findall(r"^(\d+)\. (.*?)(?=^\d+\. |\Z)", listed, re.S | re.M)}
    assert list(items) == list(ALWAYS_ON)
    for n, said in items.items():
        assert said.startswith("**") and [phrase for phrase in ALWAYS_ON[n] if phrase.casefold() not in said.casefold()] == [], n
    asked = decision(12)
    assert all("order kept" in text.casefold() for text in (listed, back, asked))


def test_every_decision_waits_in_the_decisions_section():
    assert re.findall(r"^- \*\*(D-C\d+)\. ", section("Decisions waiting for you"), re.M) == [f"D-C{n}" for n in range(1, 14)]


def test_each_decision_says_what_was_built():
    for number, built in BUILT.items():
        said = re.findall(r"\bBuilt:? (.*)", decision(number))
        assert len(said) == 1 and said[0].startswith(built), number


def test_no_recommendation_changes_unnoticed():
    assert {n: recommendation(n) for n in range(1, 14)} == RECOMMENDED


@pytest.mark.parametrize("page", ["STATUS.md", "KNOWN_LIMITATIONS.md"])
def test_what_a_page_cites_is_in_the_repository(page):
    text = (ROOT / "docs/continual" / page).read_text()
    assert ".omc/" not in text
    for path, line in re.findall(r"`((?:src|tests|docs|scripts)/[\w./-]+?)(?::(\d+))?`", text):
        there = ROOT / path
        assert there.exists(), path
        if line:
            assert there.read_text().splitlines()[int(line) - 1].strip(), f"{path}:{line}"


def test_the_register_claims_nothing_the_page_leaves_open():
    """The rows of docs/CAPABILITIES.md on what this programme built: none is on by default, each says how it was tried, and the
    row about a gain says that none is shown."""
    def row(start):
        (found,) = [line for line in REGISTER if line.startswith(f"| {start}")]
        return found
    for start, off, limit in (
            ("Rest: ", "Off until you turn it on", "tested with a scripted model only"),
            ("Skills built from other skills", "off until you turn it on", "no study has shown an effect"),
            ("Changing its own way of learning", "Off until you turn it on", "no gain shown")):
        assert off in row(start) and limit in row(start), start
    assert "Tested with a scripted model only" in row("Skills learned from typed requests")
    assert row("Transfer across applications").endswith("not shown |") and "| Not shown." in row("A gain from learning")
    about = [line for line in REGISTER if re.search(r"`(growth|rest)/|docs/continual|nsf (rest|growth)\b", line)]
    assert about and not [line for line in about if re.search(r"\b(proven|significant|learns better|gets better)\b", line)]


# ---- the chain ---------------------------------------------------------------------------------------------------------

def test_the_chain_holds_each_link_or_its_gap_and_a_real_refusal():
    records = read(CHAIN)
    header, links = records[0], [r for r in records if r["record"] == "link"]
    gaps = {r["link"]: r["why"] for r in records if r["record"] == "gap"}
    assert header["record"] == "header" and "scripted demonstration" in header["about"] and set(header["links"]) == LINKS
    assert {r["link"] for r in links} == LINKS and all(gaps.values())
    assert set(gaps) == {"missed_opportunity", "delayed_retention", "next_method_decision"}
    assert all(r["row"] and r["table"] and r["made_by"] for r in links)
    refused = {r["kind"]: r for r in links if r["link"] == "refused_promotion"}
    assert (refused["skill"]["reason"], refused["skill"]["row"]["state"]) == ("trial_failed", "retired")
    assert (refused["method"]["reason"], refused["method"]["row"]["state"]) == ("unsupported", "rejected")


def test_each_link_is_the_products_own_row_of_that_link():
    holds(read(CHAIN))


@pytest.mark.parametrize("n", range(len(LINKS) + 1))
def test_a_link_whose_row_was_emptied_is_no_link(n):
    records = read(CHAIN)
    link = [r for r in records if r["record"] == "link"][n]
    link["row"] = {}
    with pytest.raises((AssertionError, KeyError)):
        holds(records)


def test_every_record_is_labelled_scripted_beside_the_products_row():
    records = read(CHAIN)
    assert {r["label"] for r in records} == {"scripted"}
    assert not [r["link"] for r in records if r["record"] == "link" and "label" in r["row"]]
    assert records[0]["breaks_noted_by_rest"] == records[0]["breaks_marked_scripted_by_rest"] > 0
    assert "**This is not a verified home episode.**" in (CHAIN / "README.md").read_text()


def test_the_table_is_what_the_program_makes_of_the_records(monkeypatch):
    assert generator(monkeypatch).table(read(CHAIN)) == (CHAIN / "cycles.md").read_text()


def test_the_chain_was_made_by_the_code_it_names():
    """A later commit may change that code: then the record is of another build, and the page must say which."""
    header = read(CHAIN)[0]
    for folder, key in (("src", "git_tree_of_src"), ("scripts/continual", "git_tree_of_scripts_continual")):
        got = subprocess.run(["git", "-C", str(ROOT), "rev-parse", f"19224ca4:{folder}"], capture_output=True, text=True)
        if got.returncode:
            pytest.skip("this checkout does not hold the commit")
        assert header[key] == got.stdout.strip()
    assert "`19224ca4`" in STATUS


def test_no_file_of_the_chain_names_this_machine_or_a_home():
    for path in (CHAIN / "records.jsonl", CHAIN / "cycles.md"):
        text = path.read_text()
        assert not re.search(r"/home/|/Users/|/root/|/tmp/|/var/|~/", text), path.name
        # the records name the product's module nervous.runner, and the account of a CI machine is called `runner`
        text = text.replace("nervous.runner.", "")
        for name in (platform.node(), getpass.getuser()):
            assert len(name) < 4 or name not in text, path.name


def test_the_chain_can_be_made_again_with_the_same_links(tmp_path):
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NSF_"))}
    home = tmp_path / "home"
    home.mkdir()
    ran = subprocess.run([sys.executable, str(CHAIN / "make_chain.py"), "--profile", str(tmp_path / "profile"), "--out",
                          str(tmp_path / "out")], env=env | {"HOME": str(home), "PYTHONPATH": str(ROOT / "src")},
                         capture_output=True, text=True, timeout=600)
    assert ran.returncode == 0, ran.stderr[-2000:]
    again = read(tmp_path / "out")
    assert kinds(again) == kinds(read(CHAIN)) and {r["label"] for r in again} == {"scripted"}
    holds(again)
    assert (tmp_path / "out/cycles.md").read_text().startswith("# The Rest periods and Sleep cycles")


def test_the_generator_writes_no_row_of_the_product_itself():
    """It reads the profile and asks the product: no SQL that writes, in the generator."""
    texts = [n.value for n in ast.walk(ast.parse((CHAIN / "make_chain.py").read_text()))
             if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert not [t for t in texts if re.match(r"\s*(INSERT|UPDATE|DELETE|REPLACE)\b", t)]


# ---- the way back ------------------------------------------------------------------------------------------------------

def test_the_software_from_before_refuses_the_newer_file_and_leaves_it_as_it_was(tmp_path):
    got = subprocess.run(["git", "-C", str(ROOT), "archive", "05ee925e", "src"], capture_output=True)
    if got.returncode:
        pytest.skip("this checkout does not hold the commit")
    with tarfile.open(fileobj=io.BytesIO(got.stdout)) as old:
        old.extractall(tmp_path / "old", filter="data")
    path = tmp_path / "i.sqlite"
    with closing(store.create(path, 1.0)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (42,)
    before = path.read_bytes()
    env = {k: v for k, v in os.environ.items() if not k.startswith(("XDG_", "NSF_"))}
    ran = subprocess.run([sys.executable, "-c", "import sys; from pathlib import Path; from neuroscifi.instance import store; "
                          "print(store.__file__); store.open_existing(Path(sys.argv[1]))", str(path)], cwd=tmp_path,
                         env=env | {"HOME": str(tmp_path), "PYTHONPATH": str(tmp_path / "old/src")},
                         capture_output=True, text=True, timeout=120)
    assert ran.stdout.startswith(str(tmp_path / "old"))
    assert ran.returncode and "Instance schema 42 is newer than this software (41)" in ran.stderr
    assert path.read_bytes() == before
