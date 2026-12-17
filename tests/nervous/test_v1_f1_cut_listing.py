"""v1 fix lane F1, security review MEDIUM-2: a folder listing cut at its limit never vouches that nothing else changed.

The false-completion rule (v1 N1) compares the place's listing before the acts with the one after. A listing cut at
its limit (percept.MAX_FILES entries) shows a window of the place in path order; a deletion early in that order shifts
the window, so a path present before may simply lie past the cut after, and only the paths both listings show are
compared. An unrelated change can then escape the comparison. With a cut listing "nothing else changed" is therefore
unknown: the goal is never verified on it (zero false verification), while a listing that is not cut is compared
whole as before, the same deletion found and named and a clean rename verified (the controls). The limit is made small
here (the listing's own limit and percept.MAX_FILES together) so the world stays a few files."""
import pytest

from nervous_loopkit import Scripted, act, call, handle
from neuroscifi.nervous import percept as pc
from neuroscifi.nervous.levels import cli as nervous_cli
from test_end_to_end import RENAME, Product
from test_v1_n1_act_repair import RENAME_PLAN

LIMIT = 6


@pytest.fixture
def product(tmp_path, monkeypatch):
    p = Product(tmp_path, monkeypatch)
    for name in ("a-old.txt", "p1.txt", "p2.txt", "p3.txt", "p4.txt", "p5.txt", "p6.txt"):
        (p.ws / name).write_text(name)
    try:
        yield p
    finally:
        p.db.close()


def cut_at(monkeypatch, limit):
    monkeypatch.setattr(pc, "MAX_FILES", limit)
    monkeypatch.setattr(nervous_cli.listing, "__defaults__", (limit, nervous_cli.HASH_BUDGET))


def rename(p, *also):
    p.grant_workspace()
    p.submit(RENAME)
    turns = [lambda m: [act(0, "move", handle(m, "notes.txt"))]]

    def gone(m):
        # Day 1 (DAY1-L01): a change never goes to the model's own handle any more, so the unrelated deletion is made
        # by something else on your machine while the task runs (it was the model's removal of a file not named)
        for name in also:
            (p.ws / name).unlink()
        return [call("finish", summary="done")]
    return p.work(Scripted(RENAME_PLAN, turns + [gone]))["result"]


def test_f1_an_unrelated_deletion_that_shifts_a_cut_window_is_never_verified(product, monkeypatch):
    cut_at(monkeypatch, LIMIT)
    result = rename(product, "a-old.txt")
    assert not (product.ws / "a-old.txt").exists() and (product.ws / "ideas.txt").read_text() == "hello"
    assert result["action"]["outcome"] != "verified", result
    assert result["action"]["place_compared"] is False
    assert any("cut at its limit" in x for x in result["limitations"]), result["limitations"]


def test_f1_control_the_same_deletion_in_a_listing_that_is_not_cut_is_found_and_named(product, monkeypatch):
    cut_at(monkeypatch, 50)
    result = rename(product, "a-old.txt")
    assert result["action"]["outcome"] != "verified" and result["action"]["other_changes"] == ["a-old.txt"]


def test_f1_control_a_listing_that_is_not_cut_is_compared_whole_and_verified(product, monkeypatch):
    cut_at(monkeypatch, 50)
    result = rename(product)
    assert result["action"]["outcome"] == "verified" and result["action"]["place_compared"] is True
