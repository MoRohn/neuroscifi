"""What a forget and a restore do to the Wave 4 tables (migration 23; docs/mcs/ARCHITECTURE.md 3.3, 3.4; PREREGISTRATION
Correction 46): every row of a scope in `mcs_deficiencies`, `mcs_proposals`, `mcs_profiles` and the scope rows of
`mcs_holds` goes when any learning reading of the scope leaves, in the forget's transaction, by every forget kind;
every non-terminal proposal of an epoch a learning reading leaves (and of a linked epoch) is ended in place, whatever its
scope; `mcs_counts` gains exactly one `removed_by_forget` per forget, or `removed_by_expiry` per expiry, that removed or
ended such rows; holds on everything or on a capability and the counts stay; a copy restored from an archive taken
before holds none of it, ends what the live file ended and carries the live holds; the catch-up after older software
does the same by state version; the targeted forget agrees with the full test (fuzz); no forget scans a Wave 4 table."""
from contextlib import closing
import json
import random
import re
import sqlite3
import time
import types
import uuid

import pytest

from neuroscifi.instance import checkpoints, evidence, governance, store
from neuroscifi.mcs import contracts, lineage, plasticity
import _before
import _w4_rows as w4

T0 = w4.T0
DAY = 86_400.0
PARTNER = "Wombat-Quillon"      # a private name: no trace of it, its digest or its content key may remain
CAMERA = "cam-lynxette"
CAP, PARAM = w4.CAP, w4.PARAM
W4 = ("mcs_deficiencies", "mcs_proposals", "mcs_profiles", "mcs_holds")
MCS = ("mcs_predictions", "mcs_refs", *W4, "mcs_counts")
GLOBAL = {"mh_" + "a" * 32, "mh_" + "b" * 32}      # a hold on everything, one on the capability
dumps = w4.dumps


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "individual.sqlite"
    db = store.create(path, T0)
    try:
        yield db, path
    finally:
        db.close()


def teach(db, epochs=("desk", "lab"), rounds=6):
    """Each epoch: the camera, the partner and a reference root, `rounds` readings each. {(epoch, root): [seqs]}."""
    seqs, n = {}, 0
    for epoch in epochs:
        evidence.start_epoch(db, epoch, T0)
        for _ in range(rounds):
            for channel, root in (("camera", CAMERA), ("word", PARTNER), ("reference", "ref-1")):
                n += 1
                out = evidence.observe(db, {"id": f"{epoch}-{n:03d}", "epoch": epoch, "channel": channel,
                                            "action": 0, "bit": n % 2, "root": root}, T0 + n)
                seqs.setdefault((epoch, root), []).append(out["seq"])
    return seqs


def plant(db, epoch, channel, root, *, salt=None, hold=True, open_one=False):
    """A scope driven to an applied profile, rolled back (a terminal proposal and two revisions), with a held
    reversal; with `open_one`, a second proposal in its forward test. {"scope", "key", "open": id or None}."""
    scope = lineage._digest(salt, epoch, channel, root) if salt else lineage.digest(db, epoch, channel, root)
    e = lineage._digest(salt, epoch, None, None) if salt else lineage.digest(db, epoch)
    did = w4.deficiency(db, scope, e)
    pid = w4.draft(db, scope, e, did)
    key = db.execute("SELECT content_key FROM mcs_proposals WHERE id=?", (pid,)).fetchone()[0]
    w4.advance(db, pid, "experimenting", "supported", "approved", "applied", "rolled_back")
    out = {"scope": scope, "key": key, "open": None}
    if open_one:
        out["open"] = w4.draft(db, scope, e, did, to_index=2, key=False)
        w4.advance(db, out["open"], "experimenting")
    if hold:
        w4.hold(db, scope)
    return out


def hold_everything(db):
    db.execute("INSERT INTO mcs_holds VALUES(?, 'all', NULL, NULL, ?, 'owner', 'owner_pause', NULL, NULL)",
               ("mh_" + "a" * 32, T0))
    db.execute("INSERT INTO mcs_holds VALUES(?, 'capability', ?, NULL, ?, 'sentinel', 'change_rate', NULL, NULL)",
               ("mh_" + "b" * 32, CAP, T0))


SCOPES = {"desk/word": ("desk", "word", PARTNER), "desk/camera": ("desk", "camera", CAMERA),
          "lab/word": ("lab", "word", PARTNER), "lab/camera": ("lab", "camera", CAMERA)}


def world(db, *, open_one=False):
    """Two epochs taught, every camera and partner scope planted, holds on everything and on the capability."""
    seqs = teach(db)
    with store.write(db):
        made = {name: plant(db, *scope, open_one=open_one) for name, scope in SCOPES.items()}
        hold_everything(db)
    return made, seqs


def scopes_of(db):
    """The scope digests the Wave 4 tables hold rows of."""
    return {d for table in W4 for (d,) in db.execute(f"SELECT scope_digest FROM {table} WHERE scope_digest "
                                                     "IS NOT NULL")}


def open_proposals(db):
    """(id, epoch digest) of every non-terminal proposal."""
    states = ",".join("?" * len(contracts.PROPOSAL_OPEN_STATES))
    return {(i, e) for i, e in db.execute(f"SELECT id, epoch_digest FROM mcs_proposals WHERE state IN ({states})",
                                          contracts.PROPOSAL_OPEN_STATES)}


def state_of(db, pid):
    row = db.execute("SELECT state, outcome FROM mcs_proposals WHERE id=?", (pid,)).fetchone()
    return tuple(row) if row else None


def global_holds(db):
    return {i for (i,) in db.execute("SELECT id FROM mcs_holds WHERE scope_digest IS NULL")}


def counted(db, word="removed_by_forget"):
    row = db.execute("SELECT n FROM mcs_counts WHERE capability=? AND event=?", (CAP, word)).fetchone()
    return row[0] if row else 0


def every_text(db, tables=None):
    """Every value of every table of the file (or of `tables`), as text."""
    names = tables or [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                                "'sqlite_%'")]
    return [str(v) for t in names for r in db.execute(f"SELECT * FROM {t}") for v in r if v is not None]


def needles(db, needles_, tables=None, name=None):
    """The values holding a needle (a digest or a content key, anywhere in the value) or `name` (in any case)."""
    return [t for t in every_text(db, tables)
            if any(n in t for n in needles_) or (name is not None and name.lower() in t.lower())]


def restored(db, checkpoint, dest, now, **options):
    checkpoints.restore(db, checkpoint["id"], dest, now, **options)
    return closing(store.connect(dest))


# ---- every forget kind: the needle test of ARCHITECTURE 3.4 -------------------------------------------------------

def _one_event(db, seqs, now):
    event = db.execute("SELECT id FROM evidence WHERE seq=?", (seqs[("desk", PARTNER)][2],)).fetchone()[0]
    governance.forget_evidence(db, event, now)


def _one_consolidated(db, seqs, now):
    assert governance.forget_consolidated(db, seqs[("desk", PARTNER)][2], now)["status"] == "forgotten"


def _expiry(db, seqs, now):
    store.set_config(db, {"consolidation": False}, now)
    assert governance.sweep(db, T0 + 8 * DAY)["expired"] == 36


FORGETS = {
    # kind: (forget, the scopes it takes, whether the name itself leaves the file, the count word)
    "event": (_one_event, {"desk/word"}, False, "removed_by_forget"),
    "consolidated": (_one_consolidated, {"desk/word"}, False, "removed_by_forget"),
    "partner": (lambda db, seqs, now: governance.forget_partner(db, PARTNER, now), {"desk/word", "lab/word"}, True,
                "removed_by_forget"),
    "camera": (lambda db, seqs, now: governance.forget_camera(db, CAMERA, now), {"desk/camera", "lab/camera"}, True,
               "removed_by_forget"),
    "epoch": (lambda db, seqs, now: governance.forget_epoch(db, "desk", now), {"desk/word", "desk/camera"}, False,
              "removed_by_forget"),
    "expiry": (_expiry, set(SCOPES), True, "removed_by_expiry"),
}


@pytest.mark.parametrize("kind", sorted(FORGETS))
def test_every_forget_kind_leaves_no_row_of_the_scope_by_name_digest_or_content_key(individual, tmp_path, kind):
    db, path = individual
    made, seqs = world(db)
    forget, taken, name_leaves, word = FORGETS[kind]
    if kind == "consolidated":
        governance.sweep(db, T0 + 8 * DAY)              # every event a consolidated reading; nothing of MCS goes
        assert scopes_of(db) == {m["scope"] for m in made.values()} and counted(db) == 0
    gone = {n for name in taken for n in (made[name]["scope"], made[name]["key"])}
    stays = {made[name]["scope"] for name in set(SCOPES) - taken}
    assert len(needles(db, gone)) == 6 * len(taken)     # the needles are there: 5 digests and the key a scope
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 8 * DAY + 10)
    version = store.state_version(db)

    forget(db, seqs, T0 + 8 * DAY + 20)
    assert scopes_of(db) == stays and global_holds(db) == GLOBAL
    assert needles(db, gone) == []                                 # every table of the file
    if name_leaves:
        assert needles(db, gone, name=PARTNER if "desk/word" in taken else CAMERA) == []
    assert needles(db, gone, MCS, name=PARTNER) == needles(db, gone, MCS, name=CAMERA) == []
    assert counted(db, word) == 1 and counted(db, ({"removed_by_forget", "removed_by_expiry"} - {word}).pop()) == 0
    assert store.state_version(db) > version
    assert db.execute("SELECT status FROM checkpoints WHERE id=?", (archive["id"],)).fetchone()[0] == "stale"
    logged = [json.loads(e) for (e,) in db.execute("SELECT effects FROM deletion_log")]
    assert any(set(W4) & set(e.get("mcs_removed", {})) for e in logged)     # the forget's own record counts them

    # A copy restored from the archive taken before the forget brings none of it back, carries the live holds,
    # and counts nothing of its own.
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 8 * DAY + 30) as copy:
        assert scopes_of(copy) == stays and global_holds(copy) == GLOBAL
        assert needles(copy, gone) == []
        if name_leaves:
            assert needles(copy, gone, name=PARTNER if "desk/word" in taken else CAMERA) == []
        assert counted(copy) == counted(copy, "removed_by_expiry") == 0


def test_what_a_forget_counts_is_one_event(individual):
    """removed_by_forget rises once per forget that removed or ended rows, whatever the number of scopes; a forget
    that touches no Wave 4 row (a memory-only event) counts nothing; one whose reading is in no scope (a reference
    reading) still ends its epoch's forward tests, and counts once."""
    db, _ = individual
    made, seqs = world(db, open_one=True)
    evidence.observe(db, {"id": "mem", "epoch": "desk", "channel": "word", "action": 0, "bit": 0, "root": PARTNER,
                          "consent": "memory_only"}, T0 + 101)
    governance.forget_evidence(db, "mem", T0 + 102)
    assert scopes_of(db) == {m["scope"] for m in made.values()} and counted(db) == 0
    assert len(open_proposals(db)) == 4
    event = db.execute("SELECT id FROM evidence WHERE seq=?", (seqs[("desk", "ref-1")][0],)).fetchone()[0]
    governance.forget_evidence(db, event, T0 + 103)
    assert scopes_of(db) == {m["scope"] for m in made.values()} and counted(db) == 1
    assert {e for _, e in open_proposals(db)} == {lineage.digest(db, "lab")}
    assert {state_of(db, made[n]["open"]) for n in ("desk/word", "desk/camera")} == {("ended", None)}
    governance.forget_partner(db, PARTNER, T0 + 104)                    # two scopes and lab's forward tests: one
    governance.forget_camera(db, CAMERA, T0 + 105)
    assert scopes_of(db) == set() and counted(db) == 3 and global_holds(db) == GLOBAL


def test_the_sweeps_expiry_kept_consolidated_takes_nothing(individual):
    db, _ = individual
    made, _ = world(db, open_one=True)
    out = governance.sweep(db, T0 + 8 * DAY)
    assert out["expired"] == 36 and "mcs_removed" not in out and len(open_proposals(db)) == 4
    assert scopes_of(db) == {m["scope"] for m in made.values()}
    assert counted(db) == counted(db, "removed_by_expiry") == 0


def test_a_forget_in_the_same_transaction_as_a_wave_4_write_leaves_nothing(individual):
    db, _ = individual
    seqs = teach(db, epochs=("desk",))
    event = db.execute("SELECT id FROM evidence WHERE seq=?", (seqs[("desk", PARTNER)][0],)).fetchone()[0]
    with store.write(db):
        made = plant(db, "desk", "word", PARTNER)
        governance._remove(db, "id=?", (event,), T0 + 50, reason="owner", cause="forget", kind="evidence",
                           target=event)
    assert scopes_of(db) == set() and needles(db, {made["scope"], made["key"]}) == []


def test_counts_of_other_events_survive_every_forget(individual):
    db, _ = individual
    world(db)
    with store.write(db):
        db.execute("INSERT INTO mcs_counts VALUES(?, 'applied', 4)", (CAP,))
    governance.forget_epoch(db, "desk", T0 + 100)
    governance.forget_epoch(db, "lab", T0 + 101)
    assert dict(db.execute("SELECT event, n FROM mcs_counts")) == {"applied": 4, "removed_by_forget": 2}


# ---- mutants of the review (A8): each part of the targeted forget is needed ----------------------------------------

def test_a_named_camera_whose_readings_never_taught_takes_its_scopes_rows(individual):
    """The `roots` part: a camera with memory-only readings has no learning reading to leave, but its scopes' rows
    (written while it had learning readings, since expired by older software) go with the owner's forget of it."""
    db, _ = individual
    teach(db, epochs=("desk",))
    evidence.observe(db, {"id": "m1", "epoch": "desk", "channel": "camera", "action": 0, "bit": 0,
                          "root": "cam-quiet", "consent": "memory_only"}, T0 + 90)
    with store.write(db):
        made = plant(db, "desk", "camera", "cam-quiet")
    governance.forget_camera(db, "cam-quiet", T0 + 100)
    assert made["scope"] not in scopes_of(db) and counted(db) == 1


def test_a_forgotten_epoch_takes_the_rows_of_scopes_that_hold_no_reading(individual):
    """`_scopes_of_epochs`: an epoch forgotten while a scope of it holds rows but no learning reading."""
    db, _ = individual
    teach(db, epochs=("desk",))
    evidence.start_epoch(db, "garage", T0)
    evidence.observe(db, {"id": "g0", "epoch": "garage", "channel": "word", "action": 0, "bit": 0, "root": "ana",
                          "consent": "memory_only"}, T0 + 9)
    with store.write(db):
        made = plant(db, "garage", "word", "ana")
    governance.forget_epoch(db, "garage", T0 + 100)
    assert made["scope"] not in scopes_of(db) and counted(db) == 1


# ---- restore: the live file's rows and holds ------------------------------------------------------------------------

def test_a_copy_keeps_a_scopes_rows_only_while_the_live_file_holds_them(individual, tmp_path):
    """One reading of a scope that keeps others is forgotten: the copy cannot see it (the scope still holds readings
    there), so the live file's rows decide; a scope written again after the forget keeps nothing of the old rows."""
    db, path = individual
    made, seqs = world(db)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    _one_event(db, seqs, T0 + 60)
    with store.write(db):
        again = plant(db, "desk", "word", PARTNER)                # the scope starts again from nothing
    assert again["scope"] == made["desk/word"]["scope"]
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 70) as copy:
        assert copy.execute("SELECT count(*) FROM mcs_profiles WHERE scope_digest=?",
                            (again["scope"],)).fetchone()[0] == 0     # the copy's revisions are not the live ones
        assert needles(copy, {made["desk/word"]["key"]}) == []
        assert scopes_of(copy) == {made[n]["scope"] for n in ("desk/camera", "lab/word", "lab/camera")}


def test_the_live_holds_are_carried_into_a_copy_and_a_cleared_one_is_cleared(individual, tmp_path):
    db, path = individual
    teach(db)
    with store.write(db):
        db.execute("INSERT INTO mcs_holds VALUES(?, 'capability', ?, NULL, ?, 'sentinel', 'change_rate', NULL, NULL)",
                   ("mh_" + "1" * 32, CAP, T0))
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    with store.write(db):
        hold_everything(db)                                        # set after the archive
        db.execute("INSERT INTO mcs_holds VALUES(?, 'scope', ?, ?, ?, 'sentinel', 'reversals', NULL, NULL)",
                   ("mh_" + "2" * 32, CAP, lineage.digest(db, "lab", "camera", CAMERA), T0))
        db.execute("INSERT INTO mcs_holds VALUES(?, 'all', NULL, NULL, ?, 'owner', 'owner_pause', NULL, NULL)",
                   ("mh_" + "3" * 32, T0))
        db.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE id IN (?, ?)",
                   (T0 + 60, "mh_" + "1" * 32, "mh_" + "3" * 32))        # the owner cleared two
    # a scope hold on a scope the copy will not hold (taught after the archive): carried, then purged
    evidence.observe(db, {"id": "late", "epoch": "lab", "channel": "word", "action": 0, "bit": 0,
                          "root": "late-root"}, T0 + 61)
    with store.write(db):
        db.execute("INSERT INTO mcs_holds VALUES(?, 'scope', ?, ?, ?, 'sentinel', 'reversals', NULL, NULL)",
                   ("mh_" + "4" * 32, CAP, lineage.digest(db, "lab", "word", "late-root"), T0))
    out = checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 70)
    assert out.get("mcs_holds_carried") == 4           # three added and one cleared that the copy keeps (review A9)
    with closing(store.connect(tmp_path / "restored.sqlite")) as copy:
        rows = {i: (c, by) for i, c, by in copy.execute("SELECT id, cleared_at, cleared_by FROM mcs_holds")}
    assert rows == {"mh_" + "1" * 32: (T0 + 60, "owner"), "mh_" + "a" * 32: (None, None),
                    "mh_" + "b" * 32: (None, None), "mh_" + "2" * 32: (None, None)}


def test_a_copy_restored_without_the_live_forgets_is_tested_only_against_itself(individual, tmp_path):
    db, path = individual
    made, seqs = world(db)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    governance.forget_partner(db, PARTNER, T0 + 60)
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 70, apply_tombstones=False) as copy:
        assert scopes_of(copy) == {m["scope"] for m in made.values()}   # as every other kind of record then


def test_a_copy_of_a_copy_holds_none_of_it(individual, tmp_path):
    db, path = individual
    made, seqs = world(db)
    oldest = checkpoints.create(db, path, tmp_path / "cps", T0 + 40)
    checkpoints.create(db, path, tmp_path / "cps", T0 + 50)
    _one_event(db, seqs, T0 + 60)
    checkpoints.restore(db, checkpoints.listing(db)[-1]["id"], tmp_path / "r1.sqlite", T0 + 70)
    with closing(store.open_existing(tmp_path / "r1.sqlite")) as copy:
        checkpoints.restore(copy, oldest["id"], tmp_path / "second.sqlite", T0 + 80)
    with closing(store.connect(tmp_path / "second.sqlite")) as second:
        assert needles(second, {made["desk/word"]["scope"], made["desk/word"]["key"]}) == []
        assert global_holds(second) == GLOBAL


# ---- older software, and what a file without the tables does -------------------------------------------------------

OLD_FORGET = '''import sys
from neuroscifi.instance import governance, store
db = store.connect(sys.argv[1])
getattr(governance, sys.argv[2])(db, sys.argv[3], float(sys.argv[4]))
db.close()
'''


def _older(tmp_path, path, call, target, now):
    where = tmp_path / "before"
    where.mkdir(exist_ok=True)
    src = _before.extract(where)
    (where / "old_forget.py").write_text(OLD_FORGET)
    _before.run(src, where, where / "old_forget.py", path, call, target, now)


def test_a_forget_by_older_software_is_caught_up_by_the_next_sweep(individual, tmp_path):
    """A process of the software before MCS forgets the partner on the upgraded file, unaware of the tables. The next
    sweep removes every Wave 4 row of a scope of the epochs that forget took readings from, written before it (which
    reading went is not in the log: the whole epoch goes, more than must, knowingly), counts the catch-up as one
    forget, and leaves the holds on everything."""
    db, path = individual
    made, _ = world(db)
    _older(tmp_path, path, "forget_partner", PARTNER, T0 + 100)
    assert scopes_of(db) == {m["scope"] for m in made.values()}    # the older forget did not reach them
    out = governance.sweep(db, T0 + 101)
    assert set(W4) <= set(out["mcs_removed"])
    assert scopes_of(db) == set() and global_holds(db) == GLOBAL and counted(db) == 1
    assert governance.sweep(db, T0 + 102).get("mcs_removed") is None and counted(db) == 1


def test_one_forget_with_a_catch_up_to_do_counts_once(individual, tmp_path):
    """Review A5: forgets logged while the file held no MCS row leave the mark behind; the next forget then runs the
    catch-up (here it takes a hold alone, which nothing dates: review A8) and its own rule: one event, one count."""
    db, path = individual
    seqs = teach(db)
    governance.forget_evidence(db, db.execute("SELECT id FROM evidence WHERE seq=?",
                                              (seqs[("desk", "ref-1")][0],)).fetchone()[0], T0 + 50)
    with store.write(db):
        made = plant(db, "lab", "word", PARTNER)
        mine = plant(db, "desk", "word", PARTNER)                             # what the next forget takes itself
        alone = w4.hold(db, lineage.digest(db, "desk", "camera", CAMERA))     # a scope hold with no other row
    _one_event(db, {("desk", PARTNER): seqs[("desk", PARTNER)]}, T0 + 60)
    assert alone not in {i for (i,) in db.execute("SELECT id FROM mcs_holds")}   # the catch-up took it
    assert mine["scope"] not in scopes_of(db)                                    # and the forget its own scope
    assert counted(db) == 1                                       # one forget, one count
    governance.forget_partner(db, PARTNER, T0 + 70)
    assert made["scope"] not in scopes_of(db)
    assert counted(db) == 2                                       # two forgets: one each


def test_lineage_leaves_a_file_without_the_wave_4_tables_alone(individual, tmp_path):
    db, _ = individual
    teach(db, epochs=("desk",))
    with closing(sqlite3.connect(tmp_path / "w1.sqlite")) as out:
        db.backup(out)
    with closing(sqlite3.connect(tmp_path / "w1.sqlite")) as w1:
        for table in (*W4, "mcs_counts"):
            w1.execute(f"DROP TABLE {table}")
        assert lineage.present(w1) and not lineage.present_w4(w1) and not lineage.held(w1)
        assert lineage.kept(w1) is None and lineage.purge_orphans(w1) == {}
        assert lineage.ended_exclusions(w1, "0" * 16, PARAM, 0) == set()
        assert lineage.readings_forgotten(w1, [(1, "desk", "word", PARTNER)], roots=[("word", PARTNER)],
                                          epochs=["desk"]) == {}
        assert lineage.replay(w1, live=[], kept={"deficiencies": [], "proposals": {}, "profiles": [],
                                                "holds": []}) == {}


def test_the_content_key_is_section_3_2s_digest_and_carries_nothing_of_the_name(individual):
    db, _ = individual
    evidence.start_epoch(db, "desk", T0)
    scope = lineage.digest(db, "desk", "word", PARTNER)
    key = lineage.content_key(db, scope, PARAM, 1, 3, "md_" + "1" * 32)
    assert len(key) == 32 and not key.strip("0123456789abcdef") and PARTNER.lower() not in key
    assert key != lineage.content_key(db, scope, PARAM, 1, 2, "md_" + "1" * 32)
    assert key == lineage.content_key(db, scope, PARAM, 1, 3, "md_" + "1" * 32)


# ---- a reading leaving an epoch ends its forward tests (Correction 46, B1 to B8) ------------------------------------

THIRD = "cam-third"             # scope C: one of its readings leaves; scope B is the partner


def scope_b(db, epoch, last):
    """Scope B of `epoch` as the lifecycle leaves it after three deficiencies: an unsupported proposal (terminal), a
    retained one with its applied profile (terminal), and an open deficiency whose proposal is `last` (a non-terminal
    state; "applied" with a second profile revision). The open deficiency's measure is B's own counts and the candidate
    plasticity names (its residue: to_index). {"scope", "terminal": ids, "open": id, "to": its to_index}."""
    scope, e = lineage.digest(db, epoch, "word", PARTNER), lineage.digest(db, epoch)
    delta = plasticity.candidate(db, scope, variant_name="V1")
    assert delta is not None
    with store.write(db):
        d1 = w4.deficiency(db, scope, e, a=5, b=2)
        p1 = w4.draft(db, scope, e, d1, to_index=2)
        w4.advance(db, p1, "experimenting", "unsupported")
        w4.close(db, d1)
        d2 = w4.deficiency(db, scope, e, a=7, b=3)
        p2 = w4.draft(db, scope, e, d2, to_index=2)
        w4.advance(db, p2, "experimenting", "supported", "approved", "applied", "retained")
        w4.close(db, d2)
        d3 = w4.deficiency(db, scope, e, a=delta.a, b=delta.b, to_index=delta.to_index)
        p3 = w4.draft(db, scope, e, d3, to_index=4, a=delta.a, b=delta.b, segment_start=5)
        path = {"drafted": (), "experimenting": ("experimenting",), "supported": ("experimenting", "supported"),
                "approved": ("experimenting", "supported", "approved"),
                "applied": ("experimenting", "supported", "approved", "applied")}[last]
        w4.advance(db, p3, *path)
    return {"scope": scope, "terminal": {p1, p2}, "open": p3, "to": 4, "readings": delta.a + delta.b}


def _teach_bc(db, *, b_epoch="desk", c=True, c_time=T0 + 1):
    """desk: one reading of camera C (at `c_time`), unless not `c`; `b_epoch`: partner B, 40 readings of which every
    third disagrees, late enough never to expire in these tests."""
    for epoch in sorted({"desk", b_epoch}):
        evidence.start_epoch(db, epoch, T0)
    if c:
        evidence.observe(db, {"id": "c0", "epoch": "desk", "channel": "camera", "action": 0, "bit": 0,
                              "root": THIRD}, c_time)
    for i in range(40):
        evidence.observe(db, {"id": f"b{i}", "epoch": b_epoch, "channel": "word", "action": 0,
                              "bit": int(i % 3 == 2), "root": PARTNER}, T0 + 30 * DAY + i)


def _b_state(db, b):
    """What of B is held: (deficiencies, terminal proposals with their states, the open proposal's (state, outcome),
    profile revisions)."""
    return (db.execute("SELECT count(*) FROM mcs_deficiencies WHERE scope_digest=?", (b["scope"],)).fetchone()[0],
            {i: state_of(db, i) for i in sorted(b["terminal"])}, state_of(db, b["open"]),
            [r for (r,) in db.execute("SELECT revision FROM mcs_profiles WHERE scope_digest=? ORDER BY revision",
                                      (b["scope"],))])


def _link(db, epoch, source):
    q = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,'ask','x','q',?)",
                   (epoch, T0)).lastrowid
    with store.write(db):
        db.execute("INSERT INTO epoch_links(epoch,source_epoch,segments,pending_id,created_at) VALUES(?,?,'{}',?,?)",
                   (epoch, source, q, T0))


LOSSES = {
    "forget": (lambda db: governance.forget_evidence(db, "c0", T0 + 40 * DAY), "removed_by_forget"),
    "expiry": (lambda db: (store.set_config(db, {"consolidation": False}, T0 + 8 * DAY),
                           governance.sweep(db, T0 + 8 * DAY)), "removed_by_expiry"),
}


@pytest.mark.parametrize("loss", sorted(LOSSES))
@pytest.mark.parametrize("last", ["drafted", "experimenting", "supported", "approved", "applied"])
@pytest.mark.parametrize("where", ["same epoch", "linked epoch"])
def test_a_reading_leaving_an_epoch_ends_its_forward_tests_in_place(individual, tmp_path, loss, last, where):
    """A reading of scope C leaves desk (forgotten, or expired unkept). Scope B (in desk, or in lab, which continues
    desk) has its non-terminal proposal ended in place: the row stays, its forward state, content key and history
    cleared, its reading count at naming and whether it had reached supported kept; B's deficiencies, its terminal
    proposals and its profile revisions stay (an applied one's profile stays in force, naming the ended row). One
    event, one count of its word. A copy restored from an archive taken before holds the same (converted, not
    deleted)."""
    db, path = individual
    b_epoch = "desk" if where == "same epoch" else "lab"
    _teach_bc(db, b_epoch=b_epoch)
    if b_epoch == "lab":
        _link(db, "lab", "desk")
    b = scope_b(db, b_epoch, last)
    revisions = [1, 2] if last == "applied" else [1]
    terminal = {i: state_of(db, i) for i in sorted(b["terminal"])}
    reached = "supported" if last in contracts.PROPOSAL_REACHED_SUPPORTED else None
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 39 * DAY)
    forget, word = LOSSES[loss]
    forget(db)
    assert db.execute("SELECT count(*) FROM evidence WHERE id='c0'").fetchone()[0] == 0
    assert db.execute("SELECT count(*) FROM evidence WHERE root=?", (PARTNER,)).fetchone()[0] == 40    # B kept all
    assert _b_state(db, b) == (3, terminal, ("ended", reached), revisions)
    row = db.execute("SELECT content_key, basis, history, from_index, to_index FROM mcs_proposals WHERE id=?",
                     (b["open"],)).fetchone()
    assert row == (None, dumps({"segment_start": 5, "readings": b["readings"]}), "[]", 2, 4)   # from: p2's index
    if last == "applied":                                       # the profile in force names the ended row (B3)
        assert db.execute("SELECT proposal_id FROM mcs_profiles WHERE scope_digest=? AND revision=2",
                          (b["scope"],)).fetchone()[0] == b["open"]
    assert counted(db, word) == 1 and counted(db, ({"removed_by_forget", "removed_by_expiry"} - {word}).pop()) == 0
    with restored(db, archive, tmp_path / "restored.sqlite", T0 + 41 * DAY) as copy:
        assert _b_state(copy, b) == _b_state(db, b)


def test_a_reading_of_an_unlinked_epoch_ends_no_forward_test(individual):
    db, _ = individual
    _teach_bc(db, b_epoch="lab")
    b = scope_b(db, "lab", "experimenting")
    governance.forget_evidence(db, "c0", T0 + 40 * DAY)
    assert _b_state(db, b)[2] == ("experimenting", None) and counted(db) == 0


@pytest.mark.parametrize("last", ["experimenting", "supported"])
def test_an_ended_index_is_excluded_for_the_segment_unless_it_had_reached_supported(individual, last):
    """B4, B8: a forward test cut short by another scope's forget leaves its index excluded for the segment (no
    second chance around `unsupported`), and counted; a supported one ended the same way can be drafted again, with
    the same content key (cleared from the ended row), and must pass a new forward test."""
    db, _ = individual
    _teach_bc(db)
    b = scope_b(db, "desk", last)
    governance.forget_evidence(db, "c0", T0 + 40 * DAY)
    excluded = lineage.ended_exclusions(db, b["scope"], PARAM, 5)
    assert excluded == ({b["to"]} if last == "experimenting" else set())
    assert lineage.ended_exclusions(db, b["scope"], PARAM, 6) == set()        # another segment: nothing
    assert counted(db) == 1
    did = db.execute("SELECT id FROM mcs_deficiencies WHERE scope_digest=? AND status='open'",
                     (b["scope"],)).fetchone()[0]
    with store.write(db):
        again = w4.draft(db, b["scope"], lineage.digest(db, "desk"), did, to_index=b["to"], segment_start=5)
    assert state_of(db, again) == ("drafted", None)
    # what the limits of 7.9 and the reversal rule read stays in the ended row (B5): when, from, to, the reading count
    # at naming and the segment
    assert db.execute("SELECT created_at, from_index, to_index, json_extract(basis, '$.readings'), "
                      "json_extract(basis, '$.segment_start') FROM mcs_proposals WHERE id=?",
                      (b["open"],)).fetchone() == (T0, 2, 4, b["readings"], 5)


def _surviving(db):
    """B's rows that survive the loss, but the stated residue and exclusions: random ids and keys, times, the write
    counters (the state versions), and the history (times)."""
    skip = {"id", "content_key", "deficiency_id", "proposal_id", "history", "opened_at", "closed_at", "created_at",
            "updated_at", "applied_at", "opened_state_version", "applied_state_version"}
    out = {}
    for table in ("mcs_deficiencies", "mcs_proposals", "mcs_profiles"):
        cursor = db.execute(f"SELECT * FROM {table} ORDER BY rowid")
        names = [d[0] for d in cursor.description]
        out[table] = [{k: v for k, v in zip(names, row) if k not in skip} for row in cursor]
    return out


def test_what_survives_of_b_equals_a_twin_that_never_held_the_forgotten_reading(tmp_path, monkeypatch):
    """B8, the twin property: B's surviving rows are byte-identical to those of an individual that never held C's
    reading, but the stated residue (the exclusions of _surviving) and the conversion itself: B's open proposal is
    the twin's row ended, and nothing of it holds what C changed."""
    def born(name, c):
        with monkeypatch.context() as m:
            m.setattr(store, "uuid", types.SimpleNamespace(uuid4=lambda: uuid.UUID(int=0x4C0)))
            db = store.create(tmp_path / name, T0)
        _teach_bc(db, c=c)
        return db
    live, twin = born("live.sqlite", True), born("twin.sqlite", False)
    try:
        b = scope_b(live, "desk", "applied")
        scope_b(twin, "desk", "applied")
        governance.forget_evidence(live, "c0", T0 + 40 * DAY)
        mine, theirs = _surviving(live), _surviving(twin)
        theirs["mcs_proposals"] = [p | ({"state": "ended", "basis": dumps({"segment_start": 5,
                                                                          "readings": b["readings"]})}
                                        if p["state"] == "applied" else {}) for p in theirs["mcs_proposals"]]
        assert mine == theirs and mine["mcs_profiles"] and len(mine["mcs_proposals"]) == 3
    finally:
        live.close()
        twin.close()


def test_the_catch_up_after_older_software_ends_a_linked_epochs_forward_tests(individual, tmp_path):
    """Older software forgets C's reading of desk unaware of the tables; lab continues desk. The next sweep ends lab's
    open proposal whose deficiency opened before that forget (converted, not deleted: lab lost no reading, so B's
    other rows stay), and keeps one written after it."""
    db, path = individual
    _teach_bc(db, b_epoch="lab")
    _link(db, "lab", "desk")
    b = scope_b(db, "lab", "experimenting")
    _older(tmp_path, path, "forget_evidence", "c0", T0 + 40 * DAY)
    assert _b_state(db, b)[2] == ("experimenting", None)           # the older forget did not reach it
    evidence.observe(db, {"id": "late", "epoch": "lab", "channel": "camera", "action": 0, "bit": 0,
                          "root": "cam-later"}, T0 + 30 * DAY + 99)
    with store.write(db):                                            # written after the older forget
        later = lineage.digest(db, "lab", "camera", "cam-later")
        fresh = w4.draft(db, later, lineage.digest(db, "lab"), w4.deficiency(db, later, lineage.digest(db, "lab")))
    out = governance.sweep(db, T0 + 40 * DAY + 1)
    assert out["mcs_removed"] == {"mcs_proposals_ended": 1}
    assert _b_state(db, b)[0:3] == (3, {i: state_of(db, i) for i in sorted(b["terminal"])}, ("ended", None))
    assert state_of(db, fresh) == ("drafted", None)
    # the sweep's expiry ran the catch-up of an owner's forget: counted under the word of what was missed (round 3)
    assert counted(db) == 1 and counted(db, "removed_by_expiry") == 0


# ---- the targeted forget against the full test (fuzz) ---------------------------------------------------------------

ROOTS = [("camera", "c0"), ("camera", "c1"), ("word", "p0"), ("word", "p1"), ("word", "p2")]


def _random_individual(rng, path):
    """Four epochs (e3 holds nothing, e2 memory-only readings), cameras and partners of which some are never taught,
    readings of which half are consolidated, and Wave 4 rows on scopes taught and untaught, with holds and open
    proposals."""
    db = store.create(path, T0)
    epochs = ["e0", "e1", "e2", "e3"]
    for e in epochs:
        evidence.start_epoch(db, e, T0)
    for n in range(rng.randrange(20, 60)):
        e = rng.choice(epochs[:3])
        channel, root = rng.choice(ROOTS[:4])
        evidence.observe(db, {"id": f"r{n}", "epoch": e, "channel": channel, "action": 0, "bit": rng.randrange(2),
                              "root": root, "consent": "memory_only" if e == "e2" else "learn"},
                         T0 + n if rng.random() < 0.5 else T0 + 30 * DAY + n)
    governance.sweep(db, T0 + 8 * DAY)          # the early half becomes consolidated readings
    salt = store.birth(db)["instance_id"]
    with store.write(db):
        for e in epochs:
            for channel, root in ROOTS:
                if rng.random() < 0.6:
                    plant(db, e, channel, root, salt=salt, hold=rng.random() < 0.5, open_one=rng.random() < 0.6)
        hold_everything(db)
    return db, epochs


def _forget(rng, db, epochs, now):
    """One random forget: (what it names: {"roots": [(channel, root)], "epochs": [names]}, its call)."""
    kind = rng.choice(("event", "reading", "partner", "camera", "epoch", "sweep"))
    if kind == "event":
        ids = [i for (i,) in db.execute("SELECT id FROM evidence")] or ["none"]
        target = rng.choice(ids)
        return {}, lambda d: governance.forget_evidence(d, target, now)
    if kind == "reading":
        held_seqs = [s for (s,) in db.execute("SELECT seq FROM evidence_consolidated")] or [1]
        target = rng.choice(held_seqs)
        return {}, lambda d: governance.forget_consolidated(d, target, now)
    if kind in ("partner", "camera"):
        channel = "word" if kind == "partner" else "camera"
        root = rng.choice([r for c, r in ROOTS if c == channel])
        forget = governance.forget_partner if kind == "partner" else governance.forget_camera
        return {"roots": [(channel, root)]}, lambda d: forget(d, root, now)
    if kind == "epoch":
        e = rng.choice(epochs)
        return {"epochs": [e]}, lambda d: governance.forget_epoch(d, e, now)
    consolidation = rng.random() < 0.5
    store.set_config(db, {"consolidation": consolidation}, now)
    return {}, lambda d: (store.set_config(d, {"consolidation": consolidation}, now),
                          governance.sweep(d, now + 60 * DAY))


def _learning(db, by_epoch=False):
    """{scope digest (or epoch): the seqs of its learning readings}."""
    salt, out = store.birth(db)["instance_id"], {}
    for e, c, r, seq in db.execute("SELECT epoch, channel, root, seq FROM evidence WHERE consent='learn' UNION "
                                   "SELECT epoch, channel, root, seq FROM evidence_consolidated"):
        if by_epoch:
            out.setdefault(e, set()).add(seq)
        elif c in ("camera", "word"):
            out.setdefault(lineage._digest(salt, e, c, r), set()).add(seq)
    return out


def _of_epoch(db, epoch):
    """The scope digests of the Wave 4 rows (but holds) of one epoch."""
    d = lineage.digest(db, epoch)
    return {s for t in W4[:3] for (s,) in db.execute(f"SELECT scope_digest FROM {t} WHERE epoch_digest=?", (d,))}


def _copy(db, path):
    with closing(sqlite3.connect(path)) as out:
        db.backup(out)
    return store.connect(path)


def _counts(db):
    return counted(db) + counted(db, "removed_by_expiry")


@pytest.mark.parametrize("seed", range(8))
def test_a_targeted_forget_takes_exactly_the_scopes_that_lost_a_reading(tmp_path, monkeypatch, seed):
    """Random individuals and forgets. After each: no row of a scope that lost a learning reading (or was named, or
    belongs to a forgotten epoch) is left; every other row a reading supports is left; every non-terminal proposal of
    an epoch a learning reading left is ended (the row stays, unless its scope went), and no other; the counts rose
    exactly when rows went or were ended; and the full test (purge_orphans in place of the targeted forget) removes
    nothing the targeted one keeps but rows no reading supported before the forget, and keeps only rows of scopes
    that lost a reading but kept others."""
    rng = random.Random(seed)
    db, epochs = _random_individual(rng, tmp_path / "live.sqlite")
    salt = store.birth(db)["instance_id"]
    try:
        for step in range(10):
            now = T0 + 100 * DAY + step * 10
            had, learning, count = scopes_of(db), _learning(db), _counts(db)
            unsupported = had - set(learning)
            open_before, by_epoch = open_proposals(db), _learning(db, by_epoch=True)
            scope_of = dict(db.execute("SELECT id, scope_digest FROM mcs_proposals"))
            named, act = _forget(rng, db, epochs, now)
            full = _copy(db, tmp_path / f"f{step}.sqlite")
            lost_epochs = {e: _of_epoch(db, e) for e in named.get("epochs", ())}
            act(db)
            after = _learning(db)
            lost = {d for d, seqs in learning.items() if seqs - after.get(d, set())}
            lost |= {lineage._digest(salt, e, c, r) for c, r in named.get("roots", ()) for e in epochs}
            lost |= {d for scopes in lost_epochs.values() for d in scopes}
            with monkeypatch.context() as m:
                m.setattr(lineage, "readings_forgotten",
                          lambda d, readings, lost=None, lost_linked=(), **kw: lineage.purge_orphans(
                              d, lost=lost or (), linked=lost_linked))
                act(full)
            live, kept = scopes_of(db), scopes_of(full)
            full.close()
            left = {e for e, seqs in by_epoch.items() if seqs - _learning(db, by_epoch=True).get(e, set())}
            left = {lineage._digest(salt, e, None, None) for e in left | set(named.get("epochs", ()))}
            open_after = open_proposals(db)
            assert live & lost == set() and had - lost - unsupported <= live <= had, (seed, step, named)
            assert {e for _, e in open_after} & left == set(), (seed, step)            # forward tests of a loss end
            for i, e in open_before - open_after:
                assert e in left or scope_of[i] in lost | unsupported, (seed, step)
                assert state_of(db, i) in (None, ("ended", None), ("ended", "supported")), (seed, step)
            # one for this event, and one for the earlier ones a sweep's catch-up completed
            assert (_counts(db) > count) == (live != had or open_after != open_before), (seed, step)
            assert _counts(db) - count <= 2, (seed, step)
            assert global_holds(db) == GLOBAL
            assert kept - live <= lost & set(after), (seed, step)           # still read: the full test cannot see
            assert live - kept <= unsupported, (seed, step)
    finally:
        db.close()


# ---- what a forget costs: index seeks only, whatever the number of Wave 4 rows ----------------------------------

def traced(db):
    statements = []
    db.set_trace_callback(statements.append)
    return statements


PROBES = {"SELECT 1 FROM mcs_predictions LIMIT 1", "SELECT 1 FROM mcs_deficiencies LIMIT 1",
          "SELECT 1 FROM mcs_proposals LIMIT 1", "SELECT 1 FROM mcs_profiles LIMIT 1",
          "SELECT 1 FROM mcs_holds WHERE scope_digest IS NOT NULL LIMIT 1"}


def _scans(db, statements):
    """The query plans of the Wave 4 statements among `statements` that scan a Wave 4 table (but the probes for any
    row at all, which stop at the first)."""
    scans = []
    for sql in statements:
        if not any(t in sql for t in W4) or sql.lstrip().startswith(("--", "INSERT")) or sql in PROBES:
            continue
        for row in db.execute("EXPLAIN QUERY PLAN " + sql):
            if re.match(r"SCAN (mcs_deficiencies|mcs_proposals|mcs_profiles|mcs_holds|t|p)\b", row[3]):
                scans.append((sql[:120], row[3]))
    return scans


def many(db, n, salt, epoch="desk", state="drafted"):
    """n scopes of `epoch` (roots never taught) with a deficiency, a proposal (left `state`, or applied with its
    revision), a profile revision when applied, and a hold each."""
    e = lineage._digest(salt, epoch, None, None)
    rows = [(lineage._digest(salt, epoch, "word", f"other-{i}"), f"md_{i:032x}", f"mp_{i:032x}", f"mh_{i:032x}")
            for i in range(n)]
    measure = dumps({"a": 9, "b": 3, "segment_start": 2, "to_index": 3, "variant": "V1"})
    basis = dumps({"a": 9, "b": 3, "segment_start": 2, "forward_score": 0.0, "last_a": 9, "last_b": 3})
    db.executemany("INSERT INTO mcs_deficiencies VALUES(?,?,?,?,'score_gap',?,?,1,'open',NULL,NULL)",
                   [(d, CAP, s, e, measure, T0) for s, d, _, _ in rows])
    db.executemany("INSERT INTO mcs_proposals VALUES(?,NULL,?,?,?,?,?,1,3,'V1',?,'drafted',NULL,?,?,?)",
                   [(p, CAP, PARAM, s, e, d, basis, dumps([w4.entry("drafted")]), T0, T0) for s, d, p, _ in rows])
    ids = [(p,) for _, _, p, _ in rows]
    for step, outcome in (("experimenting", None), ("supported", "supported"), ("approved", "supported"))[
            :{"drafted": 0, "applied": 3, "withdrawn": 0}[state]]:
        db.executemany(f"UPDATE mcs_proposals SET state='{step}', outcome={outcome and repr(outcome) or 'NULL'} "
                       "WHERE id=?", ids)
    if state == "applied":
        db.executemany(w4._PROFILE, [(s, e, PARAM, 1, 3, "applied", p, T0, 2, dumps({"a": 9, "b": 3, "segment_start": 2}),
                                      "lifecycle") for s, _, p, _ in rows])
        db.executemany("UPDATE mcs_proposals SET state='applied' WHERE id=?", ids)
    if state == "withdrawn":
        db.executemany("UPDATE mcs_proposals SET state='withdrawn' WHERE id=?", ids)
    db.executemany("INSERT INTO mcs_holds VALUES(?, 'scope', ?, ?, ?, 'sentinel', 'reversals', NULL, NULL)",
                   [(h, CAP, s, T0) for s, _, _, h in rows])


@pytest.mark.parametrize("kind", ["event", "partner", "epoch", "sweep"])
def test_no_forget_and_no_sweep_scans_a_wave_4_table(individual, kind):
    db, _ = individual
    made, seqs = world(db, open_one=True)
    with store.write(db):
        many(db, 2500, store.birth(db)["instance_id"], state="applied")
    statements = traced(db)
    if kind == "event":
        _one_event(db, seqs, T0 + 100)
    elif kind == "partner":
        governance.forget_partner(db, PARTNER, T0 + 100)
    elif kind == "epoch":
        governance.forget_epoch(db, "lab", T0 + 100)
    else:
        store.set_config(db, {"consolidation": False}, T0 + 100)
        governance.sweep(db, T0 + 8 * DAY)
    db.set_trace_callback(None)
    assert any("mcs_profiles" in s for s in statements)                   # the statements were seen
    assert kind == "epoch" or any("state='ended'" in s for s in statements)   # and the ending (an epoch's own
    # scopes go whole)
    assert _scans(db, statements) == []


def test_the_scan_check_catches_a_full_purge(individual):
    db, _ = individual
    world(db)
    statements = traced(db)
    with store.write(db):
        lineage.purge_orphans(db)
    db.set_trace_callback(None)
    assert _scans(db, statements)


# ---- a second scope named with the forgotten one in its pool (ruling R1, Correction 46 item 6) ----------------------

INSTANCE = uuid.UUID(int=0x4C0)
PRIVATE = "Quokka-Private"      # scope A: in B's pool, then forgotten
OTHER_PARTNER = "bee"           # scope B: its deficiency and proposal are named while A is in its pool


def _born(path, monkeypatch, *, with_a):
    """An individual with a fixed instance id (so that a scope's digest is the same in the twin): partner B, 40
    readings of which every third disagrees (B's own readings open a deficiency), and, `with_a`, partner A with 60
    readings of which one disagrees (a pool that favours a low reading error)."""
    with monkeypatch.context() as m:
        m.setattr(store, "uuid", types.SimpleNamespace(uuid4=lambda: INSTANCE))
        db = store.create(path, T0)
    evidence.start_epoch(db, "desk", T0)
    n = 0
    if with_a:
        for i in range(60):
            n += 1
            evidence.observe(db, {"id": f"a{i}", "epoch": "desk", "channel": "word", "action": 0,
                                  "bit": int(i == 30), "root": PRIVATE}, T0 + n)
    for i in range(40):
        n += 1
        evidence.observe(db, {"id": f"b{i}", "epoch": "desk", "channel": "word", "action": 0, "bit": int(i % 3 == 2),
                              "root": OTHER_PARTNER}, T0 + n)
    return db


def _named(db):
    """B's deficiency and proposal, written from plasticity's named candidate as the writers will (only what comes
    from B's own readings, the candidate's index and the variant are stored). Returns (B's posterior log odds, which
    is computed on read and never stored, the Delta)."""
    scope = lineage.digest(db, "desk", "word", OTHER_PARTNER)
    table = plasticity.table(db, variant_name="V1")
    delta = plasticity.candidate(db, scope, variant_name="V1", table=table)
    assert delta is not None                                     # B's own readings open a deficiency
    with store.write(db):
        did = w4.deficiency(db, scope, lineage.digest(db, "desk"), a=delta.a, b=delta.b, to_index=delta.to_index,
                            variant=delta.variant)
        w4.draft(db, scope, lineage.digest(db, "desk"), did, to_index=delta.to_index, a=delta.a, b=delta.b)
    return table["scopes"][scope].posterior.log_odds, delta


_RANDOM = {"mcs_deficiencies": ("id", "opened_at", "opened_state_version"),
           "mcs_proposals": ("id", "content_key", "deficiency_id", "history", "created_at", "updated_at")}


def _b_rows(db):
    out = {}
    for table, skip in _RANDOM.items():
        cursor = db.execute(f"SELECT * FROM {table}")
        names = [d[0] for d in cursor.description]
        out[table] = [{k: v for k, v in zip(names, row) if k not in skip} for row in cursor]
    return out


def test_a_forgotten_scope_in_anothers_pool_leaves_no_trace_in_its_rows(tmp_path, monkeypatch):
    """Scope A (a private name) is in scope B's pool when B's deficiency and proposal are named; A is forgotten.
    B's deficiency stays and equals, column for column, the one a twin individual that never held A writes, although
    B's odds, computed on read, differ with A in the pool. B's forward test is ended by A's readings leaving the
    epoch: the ended row holds B's own reading count at naming. What stays pool-derived (the stated residue) is the
    candidate's index and the fact that a deficiency is open; here both are the same with and without A."""
    live = _born(tmp_path / "live.sqlite", monkeypatch, with_a=True)
    twin = _born(tmp_path / "twin.sqlite", monkeypatch, with_a=False)
    try:
        (with_pool, delta), (without, _) = _named(live), _named(twin)
        assert with_pool != without                               # A was in B's pool: it moved B's odds
        archive = checkpoints.create(live, tmp_path / "live.sqlite", tmp_path / "cps", time.time())
        a = lineage.digest(live, "desk", "word", PRIVATE)
        governance.forget_partner(live, PRIVATE, time.time())
        assert _b_rows(live)["mcs_deficiencies"] == _b_rows(twin)["mcs_deficiencies"] != []
        assert [(p["state"], p["basis"]) for p in _b_rows(live)["mcs_proposals"]] == \
            [("ended", dumps({"segment_start": 2, "readings": delta.a + delta.b}))]
        assert needles(live, {a}, name=PRIVATE) == []
        assert counted(live) == 1                                 # B's proposal ended: one forget, one capability
        with restored(live, archive, tmp_path / "restored.sqlite", time.time()) as copy:
            assert _b_rows(copy) == _b_rows(live) and needles(copy, {a}, name=PRIVATE) == []
    finally:
        live.close()
        twin.close()


# ---- which word a catch-up is counted under (review round 4, the reviewer's oracle seed 6) ----------------------------

OLD_SWEEP = '''import sys
from neuroscifi.instance import governance, store
db = store.connect(sys.argv[1])
governance.sweep(db, float(sys.argv[2]))
db.close()
'''


def _x_and_w(db):
    """desk: camera X with readings that never expire here, partner W with readings old enough to expire at
    T0 + 8 days; both scopes with rows written now (before what follows)."""
    evidence.start_epoch(db, "desk", T0)
    for i in range(4):
        evidence.observe(db, {"id": f"x{i}", "epoch": "desk", "channel": "camera", "action": 0, "bit": i % 2,
                              "root": "X-cam"}, T0 + 30 * DAY + i)
        evidence.observe(db, {"id": f"w{i}", "epoch": "desk", "channel": "word", "action": 0, "bit": i % 2,
                              "root": "W-word"}, T0 + i)
    with store.write(db):
        return {n: plant(db, "desk", c, r)["scope"] for n, c, r in (("x", "camera", "X-cam"), ("w", "word", "W-word"))}


def test_an_expiry_that_catches_up_a_missed_forget_counts_each_under_its_own_word(individual, tmp_path):
    """Older software forgets a reading of X; the next sweep's expiry (consolidation off) takes W's readings and, in
    the same call, catches up that forget. W's rows are the expiry's own (reachable both ways: attributed to the
    event), X's the catch-up's: removed_by_expiry and removed_by_forget each rise by one."""
    db, path = individual
    made = _x_and_w(db)
    store.set_config(db, {"consolidation": False}, T0 + 100)
    _older(tmp_path, path, "forget_evidence", "x0", T0 + 200)
    governance.sweep(db, T0 + 8 * DAY)
    assert made["x"] not in scopes_of(db) and made["w"] not in scopes_of(db)
    assert counted(db, "removed_by_expiry") == 1 and counted(db, "removed_by_forget") == 1


def test_a_forget_that_catches_up_a_missed_expiry_counts_each_under_its_own_word(individual, tmp_path):
    """The mirror: older software's sweep expires W's readings unkept; the next forget, of a reading of X, takes X's
    rows itself (removed_by_forget) and catches up the expiry, which takes W's (removed_by_expiry)."""
    db, path = individual
    made = _x_and_w(db)
    store.set_config(db, {"consolidation": False}, T0 + 100)
    where = tmp_path / "before"
    where.mkdir()
    src = _before.extract(where)
    (where / "old_sweep.py").write_text(OLD_SWEEP)
    _before.run(src, where, where / "old_sweep.py", path, T0 + 8 * DAY)
    assert db.execute("SELECT count(*) FROM evidence WHERE root='W-word'").fetchone()[0] == 0
    assert made["w"] in scopes_of(db)                                       # the older sweep did not reach them
    governance.forget_evidence(db, "x0", T0 + 8 * DAY + 1)
    assert made["x"] not in scopes_of(db) and made["w"] not in scopes_of(db)
    assert counted(db, "removed_by_forget") == 1 and counted(db, "removed_by_expiry") == 1


def _forget_watching_compute(db, made, seqs, kind, monkeypatch):
    """Run the forget of `kind`, counting at each beliefs.compute the Wave 4 rows left of the scopes it takes.
    (those counts, [(epoch, summary)] of the belief revisions it stored, without the forget's own keys)."""
    from neuroscifi.instance import beliefs
    forget, taken, _, _ = FORGETS[kind]
    scopes = [made[name]["scope"] for name in taken]
    seen, real = [], beliefs.compute

    def spy(db_, epoch, *args, **kwargs):
        marks = ",".join("?" * len(scopes))
        seen.append(sum(db_.execute(f"SELECT count(*) FROM {t} WHERE scope_digest IN ({marks})", scopes).fetchone()[0]
                        for t in W4))
        return real(db_, epoch, *args, **kwargs)
    monkeypatch.setattr(beliefs, "compute", spy)
    before = db.execute("SELECT coalesce(max(id), 0) FROM belief_revisions").fetchone()[0]
    forget(db, seqs, T0 + 8 * DAY + 20)
    monkeypatch.setattr(beliefs, "compute", real)
    return seen, [(epoch, {k: v for k, v in json.loads(summary).items()
                           if k not in ("removed", "cause", "consolidated_now", "consolidation_limit_reached")})
                  for epoch, summary in db.execute("SELECT epoch, summary FROM belief_revisions WHERE id>?",
                                                   (before,)).fetchall()]


@pytest.mark.parametrize("kind", sorted(FORGETS))
def test_a_forget_computes_its_belief_summaries_after_the_wave_4_rows_it_takes_are_gone(individual, monkeypatch,
                                                                                       kind):
    """The belief-hook lane's finding: the post-deletion revision a forget stores must not be computed while a profile
    it takes is still in force. For every forget kind and the sweep's expiry, at least one summary is computed (lab
    continues desk, so a forget of desk, or of a reading of it, revises lab too: the only summary a forget of the epoch
    stores), no Wave 4 row of a scope the forget takes is left when one is, and each stored summary is what
    beliefs.compute gives after the forget. No profile is in force here: the next test puts one in force."""
    from neuroscifi.instance import beliefs
    db, _ = individual
    made, seqs = world(db, open_one=True)
    _link(db, "lab", "desk")
    if kind == "consolidated":
        governance.sweep(db, T0 + 8 * DAY)
    seen, stored = _forget_watching_compute(db, made, seqs, kind, monkeypatch)
    assert seen and set(seen) == {0} and stored
    for epoch, summary in stored:
        assert "model" not in summary
        assert json.dumps(summary, sort_keys=True) == json.dumps(beliefs.compute(db, epoch), sort_keys=True), \
            (kind, epoch)


@pytest.mark.parametrize("kind", sorted(FORGETS))
def test_a_forget_stores_no_summary_computed_with_a_profile_it_takes(individual, monkeypatch, kind):
    """The same with the profiles of the scopes the forget takes in force: mcs_plasticity "propose", a `retain` row in
    the improvement ledger, and each such scope's open proposal applied at an index that is not the default, so the
    belief path reads them before the forget ("model"). No summary the forget stores carries a profile ("model"; only
    the taken scopes have one), and each is what beliefs.compute gives after the forget. With the rows taken after the
    summaries are computed this fails where the scope keeps other readings (a forget of one event or one consolidated
    reading)."""
    from neuroscifi.instance import beliefs
    from neuroscifi.webcortex import strategies
    db, _ = individual
    made, seqs = world(db, open_one=True)
    _link(db, "lab", "desk")
    if kind == "consolidated":
        governance.sweep(db, T0 + 8 * DAY)
    taken = FORGETS[kind][1]
    store.set_config(db, {"mcs_plasticity": "propose"}, T0 + 1)
    strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision="retain", decided_by="owner", now=T0 + 1)
    with store.write(db):
        for name in taken:
            w4.advance(db, made[name]["open"], "supported", "approved", "applied")
    assert all(w4.in_force(db, made[name]["scope"]) not in (None, w4.DEFAULT) for name in taken)
    assert all(beliefs.compute(db, SCOPES[name][0]).get("model", {}).get("profiles") for name in taken)
    seen, stored = _forget_watching_compute(db, made, seqs, kind, monkeypatch)
    assert seen and set(seen) == {0} and stored
    for epoch, summary in stored:
        assert "model" not in summary, (kind, epoch)
        assert json.dumps(summary, sort_keys=True) == json.dumps(beliefs.compute(db, epoch), sort_keys=True), \
            (kind, epoch)


def _missed(db, monkeypatch, what, now):
    """Removals that do not reach the MCS rows and set no mark, as a process of software older than the MCS tables
    makes them (lineage.held reads False): "expiry", the sweep's expiry of W's readings, unkept; "forget", of x0."""
    with monkeypatch.context() as m:
        m.setattr(lineage, "held", lambda db_: False)
        for one in what:
            if one == "expiry":
                assert governance.sweep(db, now)["expired"] == 4
            else:
                governance.forget_evidence(db, "x0", now + 1)


ACTS = {
    # what is done next: a forget of a camera that has rows and no reading (_remove's test of what the owner named),
    # a forget of a reading of X (logged), and a sweep (its own expiry of W's readings, or none, then mcs_catch_up)
    "named": lambda db, now: governance.forget_camera(db, "never-seen", now),
    "logged": lambda db, now: governance.forget_evidence(db, "x1", now),
    "sweep": lambda db, now: governance.sweep(db, now),
}
# (removed_by_forget, removed_by_expiry) after it, by the rule: the event's own word rises once when it removes rows
# itself; the catch-up's word (removed_by_expiry only when every missed removal was an expiry) once for the rows it
# alone reaches; once in all when the two words are the same. Every scope here holds rows, and the catch-up takes
# every scope of desk.
COUNTED = {
    ((), "named"): (1, 0), ((), "logged"): (1, 0), ((), "sweep"): (0, 1),
    (("forget",), "named"): (1, 0), (("forget",), "logged"): (1, 0), (("forget",), "sweep"): (1, 1),
    (("expiry",), "named"): (1, 1), (("expiry",), "logged"): (1, 1), (("expiry",), "sweep"): (0, 1),
    (("expiry", "forget"), "named"): (1, 0), (("expiry", "forget"), "logged"): (1, 0),
    (("expiry", "forget"), "sweep"): (1, 0),
}


@pytest.mark.parametrize("pending, act", [pytest.param(p, a, id=f"{'+'.join(p) or 'none'}-{a}")
                                          for p, a in sorted(COUNTED)])
def test_each_missed_removal_is_caught_up_and_counted_once_under_its_own_word_whatever_comes_next(
        individual, monkeypatch, pending, act):
    """The reviewer's early_catchup probe: a removal whose named camera had rows and no reading counted its own
    forget in _remove's test of what was named, and that suppressed the count of the catch-up the same removal made.
    For every next removal (named, logged, the sweep's) and every kind of missed removal pending (none, a forget, an
    expiry, both): every missed removal is applied once, the catch-up is counted once under the word of what it
    caught up (COUNTED), this removal is one event, and nothing is counted twice. A forget of a camera that touches nothing is not logged, counts nothing and
    leaves the catch-up to the next removal."""
    db, _ = individual
    made = _x_and_w(db)
    with store.write(db):
        made["never"] = plant(db, "desk", "camera", "never-seen")["scope"]
    store.set_config(db, {"consolidation": False}, T0 + 100)
    _missed(db, monkeypatch, pending, T0 + 8 * DAY)
    assert governance._mcs_missed(db) == bool(pending) and scopes_of(db) == set(made.values())
    logged = db.execute("SELECT count(*) FROM deletion_log").fetchone()[0]
    governance.forget_camera(db, "cam-nowhere", T0 + 8 * DAY + 50)
    assert db.execute("SELECT count(*) FROM deletion_log").fetchone()[0] == logged
    assert (counted(db), counted(db, "removed_by_expiry")) == (0, 0)
    assert governance._mcs_missed(db) == bool(pending) and scopes_of(db) == set(made.values())
    ACTS[act](db, T0 + 8 * DAY + 100)
    assert (counted(db), counted(db, "removed_by_expiry")) == COUNTED[pending, act]
    assert not governance._mcs_missed(db)
    if pending:
        assert scopes_of(db) == set()                  # the catch-up took every scope of desk
