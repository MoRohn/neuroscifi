"""A name a model gives that can be no path (a NUL byte, a lone surrogate) ends as any refused step does: the request goes on
to an outcome of its own, and nothing is written (the second security review, N5)."""
import pytest

from nervous_typedkit import Person, absent, exists, make, move, read, write


@pytest.fixture
def me(tmp_path):
    person = Person(tmp_path)
    yield person
    person.db.close()


@pytest.mark.parametrize("bad", ["b\x00.txt", "x\x00y/b.txt", "b\ud800.txt"])
@pytest.mark.parametrize("tool", [lambda p: move("a.txt", p), lambda p: move(p, "b.txt"), lambda p: write(p, "x"), make, read,
                                  lambda p: ("remove_file", {"path": p})],
                         ids=["move to", "move from", "write", "make", "read", "remove"])
def test_a_name_that_can_be_no_path_ends_in_an_outcome(me, tool, bad):
    out = me.ask("Rename a.txt to b.txt", ["a.txt"], [exists("b.txt"), absent("a.txt")], [tool(bad)])
    assert out.outcome is not None and out.outcome != "verified"
    assert out.episode["finished_at"] is not None
    assert sorted(p.name for p in me.ws.iterdir()) == ["a.txt", "index.txt"] and (me.ws / "a.txt").read_text() == "a.txt body\n"
