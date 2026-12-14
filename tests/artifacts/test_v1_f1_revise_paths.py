"""v1 fix lane F1, security review LOW-2: an artifact write goes where its grant was checked.

revise.write checked the owner's grant on the destination with its links followed (authority.path_within resolves)
and then wrote to the path as given. A folder link on the way that is swapped after the check sends the write
elsewhere: outside every grant. The destination's folder is resolved once, before the check, and that one path is
checked, compared with the preview's and written; a destination that is itself a link is refused, as the reads of
the write helpers refuse one (O_NOFOLLOW). The controls: a destination reached through a folder link that stays
inside the grant is written there, and a plain destination is written as before."""
import pytest

import test_v1_n2_revise as ng

from neuroscifi.artifacts import revise, store as A

T0 = ng.T0
folder = ng.folder


def test_f1_a_folder_link_swapped_after_the_grant_check_never_sends_the_write_outside(folder, tmp_path, monkeypatch):
    db, work = folder
    (work / "sub").mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    (work / "via").symlink_to(work / "sub")
    gen = ng.make(db, work, T0 + 1)
    revise.preview(db, gen, work / "via" / "report.html", [work / "sales.csv"], now=T0 + 2)
    checked = revise._granted

    def check_then_swap(db_, path, now):          # the link changes right after the check, as a racing process could
        ok = checked(db_, path, now)
        (work / "via").unlink()
        (work / "via").symlink_to(outside)
        return ok
    monkeypatch.setattr(revise, "_granted", check_then_swap)
    out = revise.write(db, gen, work / "via" / "report.html", [work / "sales.csv"], now=T0 + 3)
    assert list(outside.iterdir()) == []                                       # nothing outside the grant
    assert (work / "sub" / "report.html").read_bytes() == A.read_bytes(db, gen)
    assert out["path"] == str(work / "sub" / "report.html")


def test_f1_a_destination_that_is_a_link_is_refused(folder):
    db, work = folder
    (work / "target.html").write_text("the owner's own page\n")
    (work / "report.html").symlink_to(work / "target.html")
    gen = ng.make(db, work, T0 + 1)
    with pytest.raises(revise.WriteRefused) as refused:
        revise.preview(db, gen, work / "report.html", [work / "sales.csv"], now=T0 + 2)
    assert refused.value.rule == "not_a_file"
    assert (work / "target.html").read_text() == "the owner's own page\n" and (work / "report.html").is_symlink()


def test_f1_control_a_plain_destination_is_written_as_before(folder):
    db, work = folder
    ng.first_write(db, work)
