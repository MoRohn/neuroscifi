"""RECURSIVE-1's seal (acceptance/learning/seal.py, RECURSIVE R1-B) in a scratch git repository with a scratch
ledger: every refusal path, the open line written before the draw, one look per set, the label, and the beacon
replaced by a function (no test touches the network, and no look of this repository is opened)."""
from __future__ import annotations

import json
import subprocess

import pytest

from neuroscifi.acceptance.learning import metrics, seal, splits
from neuroscifi.acceptance.mcs import seal as mcs_seal

PROPOSED = {"epochs_E": 6, "epoch_days_T": 15, "gap_count_k": 3, "night_budget": {"cpu_seconds": 60},
            "test_epochs_K_a": 8, "test_epochs_K_b": 2, "n_per_comparison": {c: 4 for c in metrics.COMPARISONS},
            "cpu_hours_per_comparison": {c: 1.0 for c in metrics.COMPARISONS}, "planted_reference_epochs": 50,
            "references_under_V1": False, "settlement_source": "owner", "label_precision": 0.9}
NOW = 1_800_000_000.0


def git(repo, *args):
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", "-c",
                           "commit.gpgsign=false", *args], cwd=repo, check=True, capture_output=True,
                          text=True).stdout.strip()


def make_repo(path, *, draft: bool = False, frozen: bool = True):
    path.mkdir()
    git(path, "init", "-q", "-b", "main")
    t = metrics.load_thresholds()
    if frozen:
        for name, value in PROPOSED.items():
            t["from_pilot"][name] = dict(t["from_pilot"][name], value=value)
    (path / "docs" / "learning").mkdir(parents=True)
    (path / "docs" / "quality" / "evidence").mkdir(parents=True)
    (path / seal.THRESHOLDS_NAME).write_text(json.dumps(t))
    text = "# Part 1\n\n" + ("**DRAFT, not frozen.**\n" if draft else "Frozen.\n")
    (path / seal.PREREGISTRATION_NAME).write_text(text)
    git(path, "add", "-A")
    git(path, "commit", "-q", "-m", "freeze")
    return path


@pytest.fixture
def repo(tmp_path):
    return make_repo(tmp_path / "r")


def opened(repo, split="confirmation"):
    return seal.open_look(split=split, note="the lead, the confirmation look", repo=repo, ledger=repo.parent / "ledger",
                          clock=lambda: NOW)


def beacon(r):
    return {"round": r, "randomness": "ab" * 32}


def test_learning_seal_open_names_a_future_round_and_writes_before_any_draw(repo):
    line = opened(repo)
    assert line["round"] == mcs_seal.earliest_round(NOW, seal.MARGIN)
    assert line["round_time"] >= NOW + seal.MARGIN
    assert line["freeze_commit"] == git(repo, "rev-parse", "HEAD")
    assert line["label"] == "locally sealed"
    assert [r["kind"] for r in seal.rows(repo.parent / "ledger")] == ["open"]


def test_learning_seal_refuses_a_public_split_a_second_open_and_no_note(repo):
    with pytest.raises(seal.Refused, match="not a sealed split"):
        opened(repo, "development")
    with pytest.raises(seal.Refused, match="note"):
        seal.open_look(split="replication", note=" ", repo=repo, ledger=repo.parent / "ledger", clock=lambda: NOW)
    opened(repo)
    with pytest.raises(seal.Refused, match="one look per set"):
        opened(repo)
    opened(repo, "replication")                     # the other set has its own look


def test_learning_seal_refuses_without_the_freeze(tmp_path):
    with pytest.raises(seal.Refused, match="DRAFT"):
        opened(make_repo(tmp_path / "d", draft=True))
    with pytest.raises(seal.Refused, match="not frozen"):
        opened(make_repo(tmp_path / "u", frozen=False))
    dirty = make_repo(tmp_path / "x")
    (dirty / "new.txt").write_text("x")
    with pytest.raises(seal.Refused, match="not committed"):
        opened(dirty)
    assert not (dirty.parent / "ledger").exists()


def test_learning_seal_complete_refusals_and_one_seed(repo):
    kw = {"repo": repo, "ledger": repo.parent / "ledger", "fetch": beacon}
    with pytest.raises(seal.Refused, match="no open line"):
        seal.complete_look(split="confirmation", clock=lambda: NOW, **kw)
    line = opened(repo)
    with pytest.raises(seal.Refused, match="not yet that time"):
        seal.complete_look(split="confirmation", clock=lambda: NOW + 60, **kw)
    after = lambda: line["round_time"] + 1  # noqa: E731
    with pytest.raises(seal.Refused, match="not round"):
        seal.complete_look(split="confirmation", clock=after, repo=repo, ledger=repo.parent / "ledger",
                           fetch=lambda r: {"round": r + 1, "randomness": "cd" * 32})
    seed = seal.complete_look(split="confirmation", clock=after, **kw)
    assert seed == seal.seed_of(line["freeze_commit"], line["registration_sha256"], "confirmation", "ab" * 32)
    rows = seal.rows(repo.parent / "ledger")
    assert [r["kind"] for r in rows] == ["open", "complete"] and rows[1]["label"] == "locally sealed"
    with pytest.raises(seal.Refused, match="second look"):
        seal.complete_look(split="confirmation", clock=after, **kw)
    lives = seal.draw("confirmation", seed, 3)
    assert lives == seal.draw("confirmation", seed, 3) and len({lf["seed"] for lf in lives}) == 3
    with pytest.raises(splits.DomainError):
        seal.draw("confirmation", splits.public_seed("development"), 1)


def test_learning_seal_refuses_a_commit_or_a_change_between_open_and_complete(repo):
    line = opened(repo)
    kw = {"split": "confirmation", "repo": repo, "ledger": repo.parent / "ledger", "fetch": beacon,
          "clock": lambda: line["round_time"] + 1}
    (repo / "harness.py").write_text("x = 1\n")
    with pytest.raises(seal.Refused, match="not committed"):
        seal.complete_look(**kw)
    git(repo, "add", "harness.py")
    git(repo, "commit", "-q", "-m", "a harness change after the open")
    with pytest.raises(seal.Refused, match="not the freeze commit"):
        seal.complete_look(**kw)
    assert [r["kind"] for r in seal.rows(repo.parent / "ledger")] == ["open"]


def test_learning_seal_a_ledger_inside_the_tree_does_not_make_it_dirty(repo):
    line = seal.open_look(split="confirmation", note="the lead", repo=repo, ledger=repo / "ledger", clock=lambda: NOW)
    seed = seal.complete_look(split="confirmation", repo=repo, ledger=repo / "ledger", fetch=beacon,
                              clock=lambda: line["round_time"] + 1)
    assert seed == seal.seed_of(line["freeze_commit"], line["registration_sha256"], "confirmation", "ab" * 32)


def test_learning_seal_refuses_a_registration_changed_after_the_open(repo):
    line = opened(repo)
    (repo / seal.PREREGISTRATION_NAME).write_text("# Part 1\n\nFrozen, then changed.\n")
    with pytest.raises(seal.Refused, match="differs"):
        seal.complete_look(split="confirmation", repo=repo, ledger=repo.parent / "ledger", fetch=beacon,
                           clock=lambda: line["round_time"] + 1)


def test_learning_seal_sees_a_changed_ledger(repo):
    opened(repo)
    opened(repo, "replication")
    lines = (repo.parent / "ledger").read_text().splitlines()
    (repo.parent / "ledger").write_text("\n".join(lines[1:]) + "\n")       # the first line taken out
    with pytest.raises(seal.Refused, match="changed"):
        seal.rows(repo.parent / "ledger")


def test_learning_seal_label_is_pushed_only_when_a_remote_branch_holds_the_freeze(repo, tmp_path):
    remote = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(remote))
    git(repo, "remote", "add", "origin", str(remote))
    git(repo, "push", "-q", "origin", "main")
    assert opened(repo)["label"] == "pushed"


def test_learning_seal_seed_fields_are_length_prefixed():
    assert seal.seed_of("ab", "c", "confirmation", "ff") != seal.seed_of("a", "bc", "confirmation", "ff")
    assert seal.DOMAIN != mcs_seal.DOMAIN
