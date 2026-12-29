"""A real trial whose new name is longer than the file system takes (255 bytes): it fails, as any trial whose operation is
refused does, and stops nothing else."""
import chainkit as ck
import nervous_typedkit as typed
from neuroscifi.nervous import learn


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
