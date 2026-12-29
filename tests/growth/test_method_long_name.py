"""A name longer than the file system takes (255 bytes): a real trial that meets one fails, as any trial whose operation is
refused does, and stops nothing else; a live request that asks for one ends `failed`, and nothing is written for it."""
import pytest

import chainkit as ck
import nervous_typedkit as typed
from neuroscifi.nervous import learn, record, trials, verify

TOO_LONG = "\u8a18" * 90 + ".txt"                     # 274 bytes, 94 characters: no tool refuses it for its length


def long(n):
    """A file name of 250 bytes and fewer than 200 characters: the file system takes it, and it with a few more no longer."""
    stem = f"n{n}"
    room = 250 - len(stem) - len(".txt")
    return stem + "x" * (room % 3) + "\u8a18" * (room // 3) + ".txt"


def test_a_trial_whose_new_name_is_too_long_for_the_file_system_fails_and_does_not_raise(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    for n in range(3):
        old, new = f"old{n}.txt", long(n)
        assert len(new.encode()) == 250
        done = world.ask(f"Rename {old} to {new}", [old], [typed.exists(new), typed.absent(old)], [typed.move(old, new)])
        assert done.outcome == "verified", done.events
    ck.advance(world, cap=10_000)
    (skill,) = world.skills()
    answers = [learn.rehearse(world.db, skill["id"], v, world.clock(), db_path=world.path, variants="edge_first")
               for v in range(16)]
    assert answers[0] is True and False in answers


def test_a_recorded_trial_whose_old_name_cannot_be_laid_out_counts_as_failed(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    for n in range(3):
        old, new = long(n), f"new{n}.txt"
        done = world.ask(f"Rename {old} to {new}", [old], [typed.exists(new), typed.absent(old)], [typed.move(old, new)])
        assert done.outcome == "verified", done.events
    ck.advance(world, cap=10_000)
    (skill,) = world.skills()
    before, tried = record.skill(world.db, skill["id"]), len(record.trials(world.db, skill["id"]))
    for v in range(100, 106):
        assert trials.sandbox(world.db, before, v, world.path, world.clock(), flavour=trials.FLAVOURS[-1]) is not None
    after, ran = record.skill(world.db, skill["id"]), record.trials(world.db, skill["id"])
    unmade = [t for t in ran if not t["passed"] and t["detail"].get("pre") == 0]
    assert unmade and len(ran) == tried + 6
    assert after["trials_failed"] == before["trials_failed"] + sum(not t["passed"] for t in ran[-6:])
    assert not list((world.path.parent).rglob("nt_*"))                     # (each trial's folder is gone)


@pytest.mark.parametrize("path", [TOO_LONG, f"box/{TOO_LONG}", f"box/{TOO_LONG}/a.txt"], ids=["name", "in a folder", "folder"])
@pytest.mark.parametrize("what", ["move", "folder", "write"])
def test_a_live_request_for_a_name_the_file_system_cannot_hold_fails_and_writes_nothing(tmp_path, path, what):
    me = typed.Person(tmp_path)
    said, goal, act = {
        "move": (f"Rename a.txt to {path}", [typed.exists(path), typed.absent("a.txt")], typed.move("a.txt", path)),
        "folder": (f"Create a folder named {path}", [typed.there(path)], typed.make(path)),
        "write": (f"Write hello to {path}", [typed.exists(path)], typed.write(path, "hello"))}[what]
    done = me.ask(said, ["a.txt"], goal, [act])
    assert done.outcome == "failed" and [(s["decision"], s["result"], s["verdict"]) for s in done.steps] == [
        ("allowed", "error", "fail")]
    assert sorted(p.name for p in me.ws.rglob("*")) == ["a.txt", "index.txt"]          # not even the folder on the way
    me.db.close()


def test_the_read_back_finds_nothing_under_a_name_that_cannot_be_and_still_reads_the_rest(tmp_path):
    (tmp_path / "a.txt").write_text("a")
    deep = "/".join(["d" * 200] * 30)                                      # longer than a whole path may be
    out = verify.read_files(str(tmp_path), [TOO_LONG, f"{TOO_LONG}/a.txt", deep, "a.txt"])
    assert out.pop("a.txt")["text"] == "a" and set(out.values()) == {None}
