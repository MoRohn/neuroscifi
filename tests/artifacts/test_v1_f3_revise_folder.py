"""v1 fix lane F3, security re-review LOW (artifacts/revise.py): a write goes into the folder its grant was checked on.

Lane f1 resolved the destination's folder once, before the grant check. The write still went through path names: a
folder higher up, a real one when it was checked, swapped for a link between the check and the write, sent the
temporary file, its mode change and the replace through that link, outside every grant. The folder is now opened once,
one component at a time from the root and never through a link (O_NOFOLLOW at every step), and the create, the mode,
the replace and the read-back all go through that one descriptor; a component that has become a link refuses the write.
The controls: a write with nothing swapped is made as before, and the folder's other files are untouched."""
import pytest

import test_v1_n2_revise as ng

from neuroscifi.artifacts import revise, store as A

T0 = ng.T0
folder = ng.folder


def test_f3_a_folder_higher_up_swapped_for_a_link_after_the_check_gets_nothing_written_outside(folder, tmp_path,
                                                                                                 monkeypatch):
    db, work = folder
    (work / "sub" / "deeper").mkdir(parents=True)
    outside = tmp_path / "outside"
    (outside / "deeper").mkdir(parents=True)
    gen = ng.make(db, work, T0 + 1)
    revise.preview(db, gen, work / "sub" / "deeper" / "report.html", [work / "sales.csv"], now=T0 + 2)
    checked = revise._granted

    def check_then_swap(db_, path, now):        # a real folder on the way becomes a link right after the check
        ok = checked(db_, path, now)
        (work / "sub").rename(work / "moved")
        (work / "sub").symlink_to(outside)
        return ok
    monkeypatch.setattr(revise, "_granted", check_then_swap)
    with pytest.raises(revise.WriteRefused) as refused:
        revise.write(db, gen, work / "sub" / "deeper" / "report.html", [work / "sales.csv"], now=T0 + 3)
    assert refused.value.rule == "not_a_file" and "link" in str(refused.value)
    assert list((outside / "deeper").iterdir()) == []                         # nothing outside the grant
    assert list((work / "moved" / "deeper").iterdir()) == []


def test_f3_control_a_write_with_nothing_swapped_is_made_through_the_folder_and_keeps_the_mode(folder):
    db, work = folder
    (work / "sub").mkdir()
    before = ng.snapshot(work, skip={"sub"})
    gen = ng.make(db, work, T0 + 1)
    revise.preview(db, gen, work / "sub" / "report.html", [work / "sales.csv"], now=T0 + 2)
    out = revise.write(db, gen, work / "sub" / "report.html", [work / "sales.csv"], now=T0 + 3)
    assert out["status"] == "written" and (work / "sub" / "report.html").read_bytes() == A.read_bytes(db, gen)
    assert (work / "sub" / "report.html").stat().st_mode & 0o777 == 0o600
    assert [p.name for p in (work / "sub").iterdir()] == ["report.html"] and ng.snapshot(work, skip={"sub"}) == before
