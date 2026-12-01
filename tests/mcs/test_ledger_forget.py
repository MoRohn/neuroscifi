"""Every row the ledger writes is reachable by forgetting (mcs/ledger.py, mcs/lineage.py; docs/mcs/ARCHITECTURE.md 3.3,
ADR-091 decision 3): rows written by real executive runs with `mcs_observe` on, then real forgets of governance.

A stored figure (an alarm's llr, a match's posterior) was computed jointly from its epoch's readings, a match's from
every epoch's, so it would give away any of them that left later: whenever a learning reading leaves an epoch, every
row of that epoch, of an epoch naming it or continuing it, and every epoch match goes (rv_1b/bin/later.py: a later or an
earlier reading of the scope, a camera reading of the same epoch; a reading of either epoch of a match). An expiry that
keeps the reading consolidated, or that removes only memory-only events, takes nothing. After each forget, and in a
copy restored from a checkpoint taken before it, nothing of the forgotten thing is left: not its row, not its
references, and, searching every byte of the file, neither the planted private name nor lineage.digest of the scope.
What no reading left keeps its row."""
from contextlib import closing
from pathlib import Path
import sqlite3

import pytest

from neuroscifi.instance import beliefs, checkpoints, evidence, executive, governance, store
from neuroscifi.mcs import ledger, lineage
from _ledger_world import CAMERA, DAY, PARTNER, T0, World, create, prediction, refs, rows


def _file_bytes(path):
    return b"".join(Path(f"{path}{suffix}").read_bytes() for suffix in ("", "-wal")
                    if Path(f"{path}{suffix}").exists())


def _staged(tmp_path, *, camera=False, **config):
    """desk: the partner (or the camera) remounted and confirmed; tomorrow: an earlier-setup question about desk,
    open; lab: a few readings, taught after the question, about which no row is. Returns (db, path, world,
    {"alarm": question id, "match": question id}, the alarm's since seq)."""
    path = tmp_path / "individual.sqlite"
    db = create(path, observe=True, **config)
    w = World(db)
    if camera:
        evidence.start_epoch(db, "desk", T0)
        w.rounds("desk", 12)
        w.rounds("desk", 6, camera=1)
        asked = executive.decide(db, "desk", T0 + 100, record=True)
        assert asked["scope"] == f"camera:{CAMERA}"
    else:
        asked = w.remounted()
        assert asked["scope"] == f"partner:{PARTNER}"
    since = int(dict(refs(db, prediction(db, asked["pending_id"])["id"]))["reading"])
    executive.resolve(db, asked["pending_id"], "yes, remounted", T0 + 101, confirm=True)
    match = w.returned()
    assert match["scope"] == "epoch:desk"
    evidence.start_epoch(db, "lab", T0 + 210)
    w.rounds("lab", 2)
    questions = {"alarm": asked["pending_id"], "match": match["pending_id"]}
    assert all(prediction(db, q) for q in questions.values())
    return db, path, w, questions, since


def _gone(db, path, questions, needles, *, kept=()):
    """The predictions of `questions` and their references are gone, those in `kept` stay, and no byte of the file
    holds one of `needles` (the forgotten names and digests)."""
    for name, q in questions.items():
        assert (prediction(db, q) is not None) == (name in kept), name
    held = {r[0] for r in rows(db)}
    assert {r[1] for r in rows(db, "mcs_refs")} <= held
    db.close()
    data = _file_bytes(path)
    for needle in needles:
        assert needle.encode() not in data, needle


@pytest.fixture
def staged(tmp_path):
    db, path, w, questions, since = _staged(tmp_path)
    yield db, path, w, questions, since
    try:
        db.close()
    except sqlite3.ProgrammingError:
        pass


def _seq(db, w, epoch, channel, where):
    """A seq of `epoch`'s journal of `channel` chosen by `where(seqs)`."""
    seqs = [s for s, i in w.ids.items() if i.startswith(epoch + "-") and
            db.execute("SELECT channel FROM evidence WHERE seq=?", (s,)).fetchone()[0] == channel]
    return where(seqs)


# ---- the reviewer's cases (rv_1b/bin/later.py) ----------------------------------------------------------------------

@pytest.mark.parametrize("which", ["a later reading of the scope", "an earlier reading of the scope",
                                   "a camera reading of the same epoch"])
def test_a_reading_the_alarm_was_computed_from_takes_it_whichever_it_is(staged, which):
    db, path, w, questions, since = staged
    pick = {"a later reading of the scope": ("word", lambda s: [x for x in s if x > since][-1]),
            "an earlier reading of the scope": ("word", lambda s: [x for x in s if x < since][0]),
            "a camera reading of the same epoch": ("camera", lambda s: [x for x in s if x > since][0])}[which]
    seq = _seq(db, w, "desk", *pick)
    assert seq != since
    digest = lineage.digest(db, "desk", "word", PARTNER)
    out = governance.forget_evidence(db, w.ids[seq], T0 + 500)
    assert out["effects"]["mcs_removed"]["mcs_predictions"] == 2          # the alarm, and the match naming desk
    _gone(db, path, questions, [digest, lineage.digest(db, "desk")])


@pytest.mark.parametrize("epoch", ["desk", "tomorrow"])
def test_a_reading_of_either_epoch_of_a_match_takes_it(staged, epoch):
    db, path, w, questions, _ = staged
    seq = _seq(db, w, epoch, "camera", lambda s: s[2])
    governance.forget_evidence(db, w.ids[seq], T0 + 500)
    # a desk reading takes desk's alarm too; a reading of tomorrow leaves desk's alarm, which no reading of it left
    _gone(db, path, questions, [], kept=("alarm",) if epoch == "tomorrow" else ())


def test_a_reading_of_any_other_epoch_takes_every_match_and_nothing_else(staged):
    """A match's posterior is over every epoch with readings: a reading of lab, which the match never names, moved
    it too."""
    db, path, w, questions, _ = staged
    seq = _seq(db, w, "lab", "word", lambda s: s[0])
    out = governance.forget_evidence(db, w.ids[seq], T0 + 500)
    assert out["effects"]["mcs_removed"]["mcs_predictions"] == 1
    _gone(db, path, questions, [], kept=("alarm",))


def test_an_epoch_that_continues_one_that_lost_a_reading_loses_its_rows(tmp_path):
    """tomorrow continues desk ("continue there": it pools desk's readings); its own alarm goes when a desk reading
    leaves, though no reading of tomorrow did."""
    db = create(tmp_path / "linked.sqlite", observe=True)
    try:
        w = World(db)
        executive.resolve(db, w.remounted()["pending_id"], "yes", T0 + 101, confirm=True)
        executive.resolve(db, w.returned()["pending_id"], "yes, back at the desk", T0 + 201, confirm=True)
        assert beliefs.link(db, "tomorrow")["source_epoch"] == "desk"
        w.rounds("tomorrow", 12)
        w.rounds("tomorrow", 6, partner=1)
        change = beliefs.detect_change(db, "tomorrow")
        q = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES('tomorrow','calibrate',?,"
                       "'q',?)", (change["scope"], T0 + 300)).lastrowid
        with store.write(db):
            made = ledger.emit(db, T0 + 300, epoch="tomorrow", question=q, kind="calibrate", scope=change["scope"],
                               change=change, due_at=T0 + 300 + DAY)
        assert made and change["suspected"]
        desk = _seq(db, w, "desk", "camera", lambda s: s[0])
        governance.forget_evidence(db, w.ids[desk], T0 + 400)
        assert rows(db) == []
    finally:
        db.close()


# ---- whole things forgotten: the name and the digest leave the file -------------------------------------------------

def test_forgetting_the_partner_removes_its_change_alarm_and_every_trace_of_it(staged):
    db, path, _, questions, _ = staged
    digest = lineage.digest(db, "desk", "word", PARTNER)
    assert prediction(db, questions["alarm"])["scope_digest"] == digest          # the needle was there to find
    other = lineage.digest(db, "tomorrow", "word", PARTNER)
    out = governance.forget_partner(db, PARTNER, T0 + 300)
    assert out["effects"]["mcs_removed"]["mcs_predictions"] == 2
    _gone(db, path, questions, [PARTNER, PARTNER.lower(), PARTNER.upper(), digest, other])


def test_forgetting_the_camera_removes_its_change_alarm(tmp_path):
    db, path, _, questions, _ = _staged(tmp_path, camera=True)
    digest = lineage.digest(db, "desk", "camera", CAMERA)
    governance.forget_camera(db, CAMERA, T0 + 300)
    _gone(db, path, questions, [CAMERA, CAMERA.upper(), digest])


def test_forgetting_the_reading_a_change_starts_at_removes_the_alarm(staged):
    db, path, w, questions, since = staged
    digest = lineage.digest(db, "desk", "word", PARTNER)            # held by the alarm alone among the MCS rows
    governance.forget_evidence(db, w.ids[since], T0 + 300)
    _gone(db, path, questions, [digest])


def test_forgetting_the_epoch_asked_in_removes_its_match_and_keeps_the_other_epoch_s_alarm(staged):
    db, path, _, questions, _ = staged
    digests = [lineage.digest(db, "tomorrow"), lineage.digest(db, "tomorrow", "word", PARTNER)]
    governance.forget_epoch(db, "tomorrow", T0 + 300)
    _gone(db, path, questions, digests, kept=("alarm",))


def test_forgetting_the_earlier_epoch_a_match_names_removes_both_rows(staged):
    """(The partner still speaks in tomorrow, so its name stays; the digests of desk, its scope and of the match's
    epoch go.)"""
    db, path, _, questions, _ = staged
    needles = [lineage.digest(db, "desk"), lineage.digest(db, "desk", "word", PARTNER), lineage.digest(db, "tomorrow")]
    governance.forget_epoch(db, "desk", T0 + 300)
    _gone(db, path, questions, needles)


def test_forgetting_the_only_epoch_a_partner_spoke_in_leaves_neither_its_name_nor_a_digest(tmp_path):
    path = tmp_path / "alone.sqlite"
    db = create(path, observe=True)
    asked = World(db).remounted()
    pid = prediction(db, asked["pending_id"])["id"]
    needles = [PARTNER, PARTNER.lower(), lineage.digest(db, "desk"), lineage.digest(db, "desk", "word", PARTNER), pid]
    governance.forget_epoch(db, "desk", T0 + 300)
    _gone(db, path, {"alarm": asked["pending_id"]}, needles)


# ---- the sweep ------------------------------------------------------------------------------------------------------

def test_the_sweep_s_expiry_that_keeps_the_readings_removes_nothing(staged):
    """Expired events leave consolidated readings of the same seq: every row still rests on what is held."""
    db, _, _, questions, _ = staged
    out = governance.sweep(db, T0 + 8 * DAY)
    assert out["expired"] and out["consolidated"] and "mcs_removed" not in out
    assert all(prediction(db, q) for q in questions.values())


def test_the_sweep_s_expiry_without_consolidation_takes_the_rows_of_the_epochs_it_empties(tmp_path):
    db, path, _, questions, _ = _staged(tmp_path, consolidation=False)
    out = governance.sweep(db, T0 + 8 * DAY)
    assert out["expired"] and out["mcs_removed"]["mcs_predictions"] == 2
    _gone(db, path, questions, [])


def test_the_expiry_of_memory_only_events_alone_takes_nothing(staged):
    db, _, _, questions, _ = staged
    evidence.observe(db, {"id": "m-1", "epoch": "desk", "channel": "word", "action": 0, "bit": 0, "root": PARTNER,
                          "consent": "memory_only"}, T0 + 400)
    db.execute("UPDATE evidence SET expires_at=NULL WHERE id!='m-1'")      # only the memory-only event expires
    out = governance.sweep(db, T0 + 8 * DAY)
    assert out["expired"] == 1 and "mcs_removed" not in out
    assert all(prediction(db, q) for q in questions.values())


# ---- a restore from before the forget --------------------------------------------------------------------------------

@pytest.mark.parametrize("forget", ["partner", "epoch", "event", "later reading", "lab reading"])
def test_a_restore_from_a_checkpoint_taken_before_the_forget_brings_nothing_back(staged, tmp_path, forget):
    db, path, w, questions, since = staged
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 250)
    digest = lineage.digest(db, "desk", "word", PARTNER)
    if forget == "partner":
        governance.forget_partner(db, PARTNER, T0 + 300)
        needles = [PARTNER, PARTNER.lower(), digest]
    elif forget == "epoch":                     # (the partner still speaks in tomorrow: its name stays)
        governance.forget_epoch(db, "desk", T0 + 300)
        needles = [digest, lineage.digest(db, "desk"), lineage.digest(db, "tomorrow")]
    elif forget == "event":
        governance.forget_evidence(db, w.ids[since], T0 + 300)
        needles = [digest]
    elif forget == "later reading":             # a reading no row names: only the epoch rule takes the rows
        governance.forget_evidence(db, w.ids[_seq(db, w, "desk", "word", lambda s: s[-1])], T0 + 300)
        needles = [digest]
    else:
        governance.forget_evidence(db, w.ids[_seq(db, w, "lab", "word", lambda s: s[0])], T0 + 300)
        needles = []
    live = {r[0] for r in rows(db)}
    assert live == ({prediction(db, questions["alarm"])["id"]} if forget == "lab reading" else set())
    dest = tmp_path / "restored.sqlite"
    checkpoints.restore(db, archive["id"], dest, T0 + 400)
    with closing(sqlite3.connect(dest)) as copy:
        assert {r[0] for r in rows(copy)} == live
        assert {r[1] for r in rows(copy, "mcs_refs")} <= live
    data = _file_bytes(dest)
    for needle in needles:
        assert needle.encode() not in data, needle
