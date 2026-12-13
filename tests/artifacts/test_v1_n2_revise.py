"""v1 lane N2, spec-v1 section 5 N-g (brief 7B): a generated report written into the owner's folder through the
artifact pipeline keeps its generated base; a revision is a three-way merge of (that base, the file as it is now,
the new generation); an owner edit that does not overlap survives byte for byte and is read back; an overlap
refuses and shows both; a preview carries the digests of its input and of the destination, and a write after either
changed refuses with a new preview; every other file of the folder is byte-identical before and after.

Expected bytes are derived here from the generations themselves (a string replacement on the new generation), never
from the merge's output."""
import pytest

from neuroscifi.artifacts import produce, revise, store as A
from neuroscifi.instance import store

T0 = 1_800_000_000.0
FIRST = b"month,sales\njan,10\nfeb,12\nmar,9\napr,14\n"
SECOND = b"month,sales\njan,10\nfeb,13\nmar,9\napr,14\n"
OWNER = "Checked by Ada on Monday. "


@pytest.fixture
def folder(tmp_path):
    db = store.create(tmp_path / "i.sqlite", T0)
    work = tmp_path / "work"
    work.mkdir()
    (work / "sales.csv").write_bytes(FIRST)
    (work / "notes.md").write_text("my notes\n")
    (work / "draft.txt").write_text("unrelated draft\n")
    try:
        yield db, work
    finally:
        db.close()


def make(db, work, at):
    """The production pipeline on the folder's input as it is now: a made table."""
    out = produce.produce(db, "a table of the sales by month", [produce.Given("sales.csv", (work / "sales.csv")
                                                                              .read_bytes())], form="table", now=at)
    assert out.status == "made", out.words
    return out.artifact


def snapshot(work, skip=()):
    return {p.name: p.read_bytes() for p in sorted(work.iterdir()) if p.name not in skip}


def first_write(db, work):
    gen1 = make(db, work, T0 + 1)
    shown = revise.preview(db, gen1, work / "report.html", [work / "sales.csv"], now=T0 + 2)
    assert shown["action"] == "new" and shown["writable"] and shown["destination"] is None
    revise.write(db, gen1, work / "report.html", [work / "sales.csv"], now=T0 + 3)
    assert (work / "report.html").read_bytes() == A.read_bytes(db, gen1)
    return gen1


def owner_edits_caption(work):
    text = (work / "report.html").read_text()
    assert "<caption>sales.csv<br>" in text
    (work / "report.html").write_text(text.replace("<caption>sales.csv<br>", f"<caption>{OWNER}sales.csv<br>", 1))


def test_ng_an_owner_edit_survives_a_revision_byte_for_byte_and_nothing_else_changes(folder):
    db, work = folder
    first_write(db, work)
    owner_edits_caption(work)
    (work / "sales.csv").write_bytes(SECOND)                              # the input changes, then a new generation
    gen2 = make(db, work, T0 + 10)
    before = snapshot(work, skip={"report.html"})
    shown = revise.preview(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 11)
    assert shown["action"] == "merge" and shown["writable"] and shown["conflicts"] == []
    assert "13" in shown["diff"] and OWNER in "".join(shown["kept"])
    out = revise.write(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 12)
    expected = A.read_bytes(db, gen2).decode().replace("<caption>sales.csv<br>", f"<caption>{OWNER}sales.csv<br>",
                                                        1).encode()
    assert (work / "report.html").read_bytes() == expected                   # the owner's words, byte for byte
    assert out["status"] == "written" and out["kept"] == 1 and out["already"] is False
    assert snapshot(work, skip={"report.html"}) == before                    # every other file as it was
    assert not [p for p in work.iterdir() if p.name.startswith(revise.PARTIAL)]
    assert revise.placed(db, (work / "report.html").resolve())["artifact_id"] == gen2


def test_ng_an_edit_that_overlaps_the_new_generation_refuses_and_shows_both(folder):
    db, work = folder
    first_write(db, work)
    text = (work / "report.html").read_text()
    (work / "report.html").write_text(text.replace(">12</td>", ">12 (about)</td>", 1))
    edited = (work / "report.html").read_bytes()
    (work / "sales.csv").write_bytes(SECOND)
    gen2 = make(db, work, T0 + 10)
    shown = revise.preview(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 11)
    assert shown["action"] == "overlap" and not shown["writable"]
    (conflict,) = shown["conflicts"]
    assert "12 (about)" in conflict["owner"] and "13" in conflict["generated"]
    with pytest.raises(revise.WriteRefused) as caught:
        revise.write(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 12)
    assert caught.value.rule == "overlap" and caught.value.detail["conflicts"] == shown["conflicts"]
    assert (work / "report.html").read_bytes() == edited


@pytest.mark.parametrize("what", ["input", "destination"])
def test_ng_a_change_after_the_preview_refuses_and_offers_a_new_preview(folder, what):
    db, work = folder
    first_write(db, work)
    (work / "sales.csv").write_bytes(SECOND)
    gen2 = make(db, work, T0 + 10)
    shown = revise.preview(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 11)
    assert shown["writable"]
    if what == "input":
        (work / "sales.csv").write_bytes(SECOND + b"may,20\n")
    else:
        owner_edits_caption(work)
    held = (work / "report.html").read_bytes()
    with pytest.raises(revise.WriteRefused) as caught:
        revise.write(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 12)
    assert caught.value.rule == "changed_since_preview"
    changed = caught.value.detail["changed"]
    assert changed == [str((work / ("sales.csv" if what == "input" else "report.html")).resolve())]
    fresh = caught.value.detail["preview"]
    assert fresh["inputs"] != shown["inputs"] if what == "input" else fresh["destination"] != shown["destination"]
    if what == "input":                         # the input is no longer the one this was made from: make it again
        assert fresh["stale_inputs"] and not fresh["writable"]
    else:
        assert fresh["action"] == "merge" and fresh["writable"]
    assert (work / "report.html").read_bytes() == held


def test_ng_an_interrupted_write_is_read_back_on_the_next_write_never_written_twice(folder, monkeypatch):
    db, work = folder
    first_write(db, work)
    owner_edits_caption(work)
    (work / "sales.csv").write_bytes(SECOND)
    gen2 = make(db, work, T0 + 10)
    shown = revise.preview(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 11)

    class Crash(BaseException):
        pass

    real = revise._place

    def crash(*a, **k):
        raise Crash()
    monkeypatch.setattr(revise, "_place", crash)
    with pytest.raises(Crash):
        revise.write(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 12)
    landed = (work / "report.html").read_bytes()
    assert revise._sha(landed) == shown["result"]                         # the replace had landed
    monkeypatch.setattr(revise, "_place", real)
    stat_before = (work / "report.html").stat()
    out = revise.write(db, gen2, work / "report.html", [work / "sales.csv"], now=T0 + 13)
    assert out["already"] is True and (work / "report.html").read_bytes() == landed
    assert (work / "report.html").stat().st_ino == stat_before.st_ino       # read back, not written again
    assert revise.placed(db, (work / "report.html").resolve())["artifact_id"] == gen2


def test_ng_a_file_not_written_here_before_is_never_overwritten(folder):
    db, work = folder
    (work / "report.html").write_text("the owner's own report\n")
    gen1 = make(db, work, T0 + 1)
    shown = revise.preview(db, gen1, work / "report.html", [work / "sales.csv"], now=T0 + 2)
    assert shown["action"] == "no_base" and not shown["writable"]
    with pytest.raises(revise.WriteRefused) as caught:
        revise.write(db, gen1, work / "report.html", [work / "sales.csv"], now=T0 + 3)
    assert caught.value.rule == "no_base" and (work / "report.html").read_text() == "the owner's own report\n"


def test_ng_generated_material_stays_apart_from_source_evidence(folder):
    db, work = folder
    gen1 = first_write(db, work)
    made, given = A.get(db, gen1), [A.get(db, s) for (s,) in db.execute(
        "SELECT dst_id FROM artifact_links WHERE src=? AND relation='derived_from'", (gen1,))]
    assert made.origin == "made" and [g.origin for g in given] == ["given"]
    assert sorted(p.name for p in work.iterdir()) == ["draft.txt", "notes.md", "report.html", "sales.csv"]
    assert revise.placed(db, (work / "report.html").resolve()) is not None    # the base lives in the artifact store


def test_ng_merge_controls():
    """Controls: no owner edit gives the new generation; no new change keeps the owner's file; the same edit on both
    sides is taken once; an irrelevant edit elsewhere changes nothing of the rest."""
    base = "a\nb\nc\nd\n"
    assert revise.merge3(base, base, "a\nB\nc\nd\n")[0] == "a\nB\nc\nd\n"
    assert revise.merge3(base, "a\nb\nc\nD\n", base)[0] == "a\nb\nc\nD\n"
    assert revise.merge3(base, "a\nB\nc\nd\n", "a\nB\nc\nd\n")[0] == "a\nB\nc\nd\n"
    assert revise.merge3(base, "A\nb\nc\nd\n", "a\nb\nc\nD\n")[0] == "A\nb\nc\nD\n"
    merged, conflicts, _ = revise.merge3(base, "a\nX\nc\nd\n", "a\nY\nc\nd\n")
    assert merged is None and conflicts[0]["owner"] == "X\n" and conflicts[0]["generated"] == "Y\n"


def test_ng_the_commands_preview_then_write(folder, capsys):
    from neuroscifi import cli
    db, work = folder
    gen1 = make(db, work, T0 + 1)
    path = store.database_path(db)
    args = [gen1, str(work / "report.html"), "--input", str(work / "sales.csv"), "--db", str(path)]
    assert cli.main(["artifact", "preview", *args]) == 0
    assert "does not exist yet; it would be written as made." in capsys.readouterr().out
    assert not (work / "report.html").exists()
    assert cli.main(["artifact", "write", *args]) == 0
    assert "and read back" in capsys.readouterr().out
    assert (work / "report.html").read_bytes() == A.read_bytes(db, gen1)


def test_ng_forgetting_what_was_made_forgets_its_placement_and_its_preview(folder):
    """The placement (the generated base) and an open preview go with the made artifact; the written file in the
    owner's folder stays (it is the owner's now). Control: another artifact's placement stays."""
    db, work = folder
    gen1 = first_write(db, work)
    other = make(db, work, T0 + 4)
    revise.preview(db, other, work / "copy.html", [work / "sales.csv"], now=T0 + 5)
    revise.write(db, other, work / "copy.html", [work / "sales.csv"], now=T0 + 6)
    revise.preview(db, gen1, work / "report.html", [work / "sales.csv"], now=T0 + 7)
    A.forget_artifact(db, gen1, T0 + 8)
    assert revise.placed(db, (work / "report.html").resolve()) is None
    assert revise._kept_preview(db, gen1) is None
    assert (work / "report.html").exists()
    assert revise.placed(db, (work / "copy.html").resolve())["artifact_id"] == other
