"""The page docs/continual/STATUS.md and the scripted chain it points to: ten verdicts apart, every decision of the owner's,
records with a row of the product or a stated gap for each link, and no claim in the register that the page does not back."""
import ast
import getpass
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

import pytest

ROOT = Path(__file__).resolve().parents[2]
CHAIN = ROOT / "docs/continual/evidence/2026-12-29-chain"
STATUS = (ROOT / "docs/continual/STATUS.md").read_text()
REGISTER = (ROOT / "docs/CAPABILITIES.md").read_text().splitlines()
VERDICTS = ["Acquisition", "Anticipation", "Transfer", "Maintenance", "Recursive improvement", "Adaptive scheduling",
            "External discovery", "Connectome contribution", "Foreground responsiveness", "The Omarchy five-night run"]
LINES = ["What ran", "Comparison", "Effect", "Uncertainty", "State", "Missing"]
LINKS = {"missed_opportunity", "rejected_hypothesis", "verified_acquisition", "ordinary_use", "delayed_retention",
         "next_method_decision", "refused_promotion"}


def section(title: str) -> str:
    return re.split(r"\n## ", STATUS.split(f"\n## {title}\n")[1])[0]


def verdicts() -> dict:
    """{title: {label: text}} of the ten sections, in the page's order."""
    out = {}
    for part in re.split(r"\n### \d+\. ", section("Ten verdicts"))[1:]:
        title, body = part.split("\n", 1)
        out[title] = {k: " ".join(v.split()) for k, v in re.findall(r"^- \*\*([^*]+):\*\* (.*?)(?=^- \*\*|\Z)", body, re.S | re.M)}
    return out


def read(folder: Path) -> list[dict]:
    return [json.loads(line) for line in (folder / "records.jsonl").read_text().splitlines()]


def kinds(records: list[dict]) -> set:
    return {(r["record"], r["link"], r.get("kind")) for r in records if r["record"] in ("link", "gap")}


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


def test_every_decision_waits_in_the_decisions_section():
    assert re.findall(r"^- \*\*(D-C\d+)\. ", section("Decisions waiting for you"), re.M) == [f"D-C{n}" for n in range(1, 14)]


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
    assert header["record"] == "header" and "scripted demonstration" in header["label"] and set(header["links"]) == LINKS
    assert LINKS <= {r["link"] for r in links} | set(gaps) and all(gaps.values())
    assert all(r["row"] and r["table"] and r["made_by"] for r in links)
    refused = {r["kind"]: r for r in links if r["link"] == "refused_promotion"}
    assert (refused["skill"]["reason"], refused["skill"]["row"]["state"]) == ("trial_failed", "retired")
    assert (refused["method"]["reason"], refused["method"]["row"]["state"]) == ("unsupported", "rejected")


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
    assert kinds(read(tmp_path / "out")) == kinds(read(CHAIN))
    assert (tmp_path / "out/cycles.md").read_text().startswith("# The Rest periods and Sleep cycles")


def test_the_generator_writes_no_row_of_the_product_itself():
    """It reads the profile and asks the product: no SQL that writes, in the generator."""
    texts = [n.value for n in ast.walk(ast.parse((CHAIN / "make_chain.py").read_text()))
             if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    assert not [t for t in texts if re.match(r"\s*(INSERT|UPDATE|DELETE|REPLACE)\b", t)]
