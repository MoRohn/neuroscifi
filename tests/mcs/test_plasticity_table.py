"""M1's readers, plasticity.table and plasticity.candidate (ARCHITECTURE 2, 7.2-7.5): on staged individuals, every
figure they give equals the pure arithmetic applied to counts derived here from the raw tables by a count written
independently of the belief path; they read and never write; and after every forget of readings, an expiry with
consolidation on and off, and a restore, they show exactly what the surviving readings support."""
from contextlib import closing
import sqlite3

import pytest

from neuroscifi.instance import beliefs, checkpoints, evidence, executive, governance, store
from neuroscifi.mcs import lineage, plasticity, registry
from neuroscifi.mcs.plasticity import candidate, estimate, stage_one
from _ledger_world import CAMERA, DAY, PARTNER, T0, World, create

VARIANTS = tuple(registry.VARIANTS)


def table(db, **variant):
    """The scopes of plasticity.table (its other keys are tested where they matter)."""
    return plasticity.table(db, **variant)["scopes"]

V = "V1"
_PREFIX = {"camera": "camera", "word": "partner"}


# ---- the independent count ----------------------------------------------------------------------------------------

def independent(db):
    """{(epoch, channel, root): (ones, zeros)} of every camera and word scope with a counted reading, from the raw
    tables and the rules of ARCHITECTURE 7.2 as written, without the belief path: a learning reading is a journal
    event with consent 'learn' or a consolidated reading; the copies of one sample (epoch, channel, root, sample id)
    are one reading, the earliest; a reading with no sample id is its own; the corrected reading is bit XOR action
    (a consolidated reading's value); the current segment starts at the scope's or the mechanism's latest confirmed
    change; readings of a linked earlier epoch are that epoch's own and nothing else's."""
    confirmed = {}
    for epoch, scope, since in db.execute("SELECT epoch, scope, since_seq FROM changepoints WHERE confirmed=1"):
        confirmed[(epoch, scope)] = max(since, confirmed.get((epoch, scope), 0))
    earliest = {}

    def keep(seq, epoch, channel, root, value, sample):
        key = (epoch, channel, root, ("sample", sample) if sample is not None else ("seq", seq))
        if key not in earliest or seq < earliest[key][0]:
            earliest[key] = (seq, value)

    for seq, epoch, channel, root, bit, action, sample in db.execute(
            "SELECT seq, epoch, channel, root, bit, action, sample_id FROM evidence "
            "WHERE consent='learn' AND channel IN ('camera','word')"):
        keep(seq, epoch, channel, root, bit ^ action, sample)
    for seq, epoch, channel, root, value, sample in db.execute(
            "SELECT seq, epoch, channel, root, value, sample_id FROM evidence_consolidated "
            "WHERE channel IN ('camera','word')"):
        keep(seq, epoch, channel, root, value, sample)
    out = {}
    for (epoch, channel, root, _), (seq, value) in earliest.items():
        start = max(confirmed.get((epoch, f"{_PREFIX[channel]}:{root}"), 0), confirmed.get((epoch, "mechanism"), 0))
        ones, zeros = out.get((epoch, channel, root), (0, 0))
        if seq >= start:
            ones, zeros = ones + value, zeros + 1 - value
        out[(epoch, channel, root)] = (ones, zeros)
    return out


def expected(db, variant_name):
    """{digest: (epoch digest, kind, ones, zeros, suspected, asked, posterior)} by the pure arithmetic on the
    independent counts, with the pool of 7.4 built here: every other scope with a reading, not suspected of a change
    (beliefs.detect_change names it) and with no open question about it."""
    counts = independent(db)
    suspected = {}
    for epoch in {epoch for epoch, _, _ in counts}:
        change = beliefs.detect_change(db, epoch)
        suspected[epoch] = change["scope"] if change["suspected"] else None
    asked = set(db.execute("SELECT epoch, scope FROM pending WHERE resolved_at IS NULL"))
    rows = {}
    for (epoch, channel, root), (ones, zeros) in counts.items():
        scope = f"{_PREFIX[channel]}:{root}"
        rows[(epoch, channel, root)] = (ones, zeros, suspected[epoch] == scope, (epoch, scope) in asked)
    out = {}
    for key, (ones, zeros, sus, ask) in rows.items():
        pool = [(k[1], a, b) for k, (a, b, s, q) in rows.items() if k != key and a + b and not s and not q]
        post = estimate(ones, zeros, in_force=1, pool=pool, kind=key[1], variant_name=variant_name)
        out[lineage.digest(db, *key)] = (lineage.digest(db, key[0]), key[1], ones, zeros, sus, ask, post)
    return dict(sorted(out.items()))


def assert_table_is_the_arithmetic(db, variants=VARIANTS):
    for name in variants:
        whole = plasticity.table(db, variant_name=name)
        assert whole["variant"] == name and whole["unreadable"] == ()
        got = whole["scopes"]
        want = expected(db, name)
        assert list(got) == list(want)
        for digest, row in got.items():
            epoch, kind, ones, zeros, sus, ask, post = want[digest]
            assert (row.epoch, row.kind, row.a, row.b, row.suspected, row.open_question) == \
                (epoch, kind, ones, zeros, sus, ask), digest
            assert row.posterior == post, (name, digest)            # bit for bit, the prior included
            assert row.scores == plasticity.scores(ones, zeros)
            named = candidate(db, digest, variant_name=name)
            assert named == (None if sus or ask else stage_one(post)), (name, digest)
    return table(db, variant_name=V)


# ---- the staged individual ----------------------------------------------------------------------------------------

LONE = "Lone-Wombat"           # a partner who spoke once
EARLY = "Early-Pal"            # a partner who spoke only before a confirmed change of the mechanism
SAMPLE = "sample-okapi-1"


def stage(tmp_path, **config):
    """desk: camera and partner, the partner remounted and the change confirmed, copies of one sample, memory-only
    readings; lab: the camera remounted and confirmed, a partner with one reading; hall: a confirmed change of the
    mechanism (written as the executive's resolve writes it); tomorrow: the first setup again, linked to desk by the
    owner's "continue there"; void: an empty epoch; big: 3000 readings. Returns (db, path, world)."""
    path = tmp_path / "individual.sqlite"
    db = create(path, observe=False, **config)
    w = World(db)
    asked = w.remounted("desk")
    executive.resolve(db, asked["pending_id"], "yes, remounted", T0 + 101, confirm=True)
    for i, consent in enumerate(("memory_only", "learn", "learn", "learn")):     # one sample, four copies
        w.add("desk", "camera", CAMERA, i % 2, sample_id=SAMPLE, consent=consent)
    for i in range(3):
        w.add("desk", "word", PARTNER, 1, consent="memory_only")
    match = w.returned("tomorrow")
    assert match["scope"] == "epoch:desk"
    executive.resolve(db, match["pending_id"], "continue there", T0 + 201, confirm=True)
    assert beliefs.link(db, "tomorrow") is not None
    evidence.start_epoch(db, "lab", T0 + 210)
    w.rounds("lab", 12)
    w.rounds("lab", 6, camera=1)
    asked = executive.decide(db, "lab", T0 + 300, record=True)
    assert asked["scope"] == f"camera:{CAMERA}"
    executive.resolve(db, asked["pending_id"], "yes, moved", T0 + 301, confirm=True)
    w.add("lab", "word", LONE, 1)
    evidence.start_epoch(db, "hall", T0 + 310)
    w.rounds("hall", 4)
    w.add("hall", "word", EARLY, 1)                         # read only before the mechanism change: (0, 0) now
    since = w.add("hall", "camera", "cam-hall", 1)
    w.rounds("hall", 2)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                   "VALUES('hall', 'mechanism', ?, NULL, ?, 1)", (since, T0 + 320))
    evidence.start_epoch(db, "void", T0 + 330)
    evidence.start_epoch(db, "big", T0 + 340)
    for i in range(3000):
        w.add("big", "camera", f"cam-big-{i % 3}", int(i % 7 == 0))
    return db, path, w


@pytest.fixture(scope="module")
def staged_file(tmp_path_factory):
    """One staged file, built once; each test works on its own copy."""
    path = tmp_path_factory.mktemp("staged")
    db, file, _ = stage(path)
    db.close()
    return file


@pytest.fixture
def staged(staged_file, tmp_path):
    dest = tmp_path / "individual.sqlite"
    with closing(sqlite3.connect(staged_file)) as src, closing(sqlite3.connect(dest)) as out:
        src.backup(out)
    db = store.open_existing(dest)
    yield db, dest
    db.close()


# ---- the figures --------------------------------------------------------------------------------------------------

def test_the_table_is_the_arithmetic_on_independent_counts(staged):
    db, _ = staged
    rows = assert_table_is_the_arithmetic(db)
    counts = independent(db)
    # what the staging promised is there
    assert counts[("desk", "camera", CAMERA)][0] + counts[("desk", "camera", CAMERA)][1] == 18 + 1   # one sample once
    assert counts[("lab", "word", LONE)] == (1, 0)                         # a scope with one reading
    assert sum(counts[("big", "camera", f"cam-big-{i}")][0] + counts[("big", "camera", f"cam-big-{i}")][1]
               for i in range(3)) == 3000
    assert not any(epoch == "void" for epoch, _, _ in counts)              # an empty epoch has no scope
    assert counts[("desk", "word", PARTNER)] == (6, 0)                     # since the confirmed partner change
    assert counts[("lab", "camera", CAMERA)] == (6, 0)                     # since the confirmed camera change
    assert counts[("hall", "camera", "cam-hall")] == (1, 0)                # since the confirmed mechanism change
    assert counts[("hall", "camera", CAMERA)] == (0, 2)
    assert counts[("hall", "word", EARLY)] == (0, 0)                       # listed, with an empty segment
    assert rows[lineage.digest(db, "hall", "word", EARLY)].posterior.prior.scopes > 0
    # the linked epoch's own readings only: the belief path pools desk's readings into tomorrow's beliefs, and they
    # are not part of tomorrow's scores (7.2)
    assert beliefs.compute(db, "tomorrow")["linked_from"]["learning"] > 0
    assert counts[("tomorrow", "word", PARTNER)] == (0, 4)
    assert all(len(d) == 16 and PARTNER not in d for d in rows)


def test_after_a_sweep_the_consolidated_readings_count_as_the_belief_path_counts_them(staged):
    db, _ = staged
    before = table(db, variant_name=V)
    out = governance.sweep(db, T0 + 8 * DAY)
    assert out["expired"] and out["consolidated"]
    assert table(db, variant_name=V) == before            # consolidation is lossless: nothing moves
    w = World(db)
    w.n = 10_000
    w.add("desk", "camera", CAMERA, 1, sample_id=SAMPLE)    # a later journal copy of a consolidated sample
    w.add("desk", "camera", CAMERA, 1)
    assert_table_is_the_arithmetic(db)


def test_memory_only_readings_and_references_are_not_counted(staged):
    db, _ = staged
    before = table(db, variant_name=V)
    w = World(db)
    w.n = 20_000
    w.add("desk", "word", PARTNER, 1, consent="memory_only")
    w.add("desk", "reference", "ref-9", 1)
    after = table(db, variant_name=V)
    assert {d: (r.a, r.b) for d, r in after.items()} == {d: (r.a, r.b) for d, r in before.items()}


def test_every_scope_with_a_reading_is_listed_and_nothing_else(staged):
    db, _ = staged
    digests = set(table(db, variant_name=V))
    assert digests == {lineage.digest(db, *key) for key in independent(db)}
    assert table(db, variant_name=V) == table(db, variant_name=V)


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_pooled_sums_are_exact_on_many_random_scopes(tmp_path, seed):
    """The table takes each scope's own term off an exact sum over the whole pool; the pure arithmetic sums the pool
    without it (math.fsum). Both are the exact sum rounded once: equal bit for bit, for every variant."""
    import random
    rng = random.Random(seed)
    db = create(tmp_path / "many.sqlite", observe=False)
    w = World(db)
    for epoch in ("one", "two", "three"):
        evidence.start_epoch(db, epoch, T0)
    for _ in range(240):
        epoch = rng.choice(("one", "two", "three"))
        root = f"root-{rng.randrange(14)}"
        w.add(epoch, rng.choice(("camera", "word")), root, int(rng.random() < rng.choice((.05, .2, .45))))
    assert len(table(db, variant_name=V)) > 30
    assert_table_is_the_arithmetic(db)
    db.close()


# ---- the sparse route and the candidate -----------------------------------------------------------------------------

def test_an_individual_with_nothing_has_an_empty_table_and_no_candidate(tmp_path):
    db = create(tmp_path / "empty.sqlite", observe=False)
    assert table(db, variant_name=V) == {}
    evidence.start_epoch(db, "first", T0)
    assert table(db, variant_name=V) == {}
    assert candidate(db, lineage.digest(db, "first", "camera", "cam"), variant_name=V) is None
    W = World(db)
    W.add("first", "camera", "cam", 1)
    rows = table(db, variant_name=V)
    (only,) = rows.values()
    assert (only.a, only.b) == (1, 0) and only.posterior.prior.scopes == 0
    assert abs(only.posterior.log_odds) < 1e-15                         # one reading says nothing about e
    assert candidate(db, next(iter(rows)), variant_name=V) is None
    db.close()


def test_a_sparse_scope_can_be_named_from_its_pool_and_today_s_arithmetic_stays(tmp_path):
    """7.4: noisy other scopes open a sparse scope's deficiency; the candidate is named, nothing is applied."""
    db = create(tmp_path / "pool.sqlite", observe=False)
    w = World(db)
    evidence.start_epoch(db, "room", T0)
    for i in range(60):
        for root in ("cam-a", "cam-b"):
            w.add("room", "camera", root, int(i % 10 < 3))                # about 0.30 disagreement
    w.add("room", "word", "Sparse-Pal", 1)
    before = beliefs.compute(db, "room")
    digest = lineage.digest(db, "room", "word", "Sparse-Pal")
    rows = assert_table_is_the_arithmetic(db)
    named = candidate(db, digest, variant_name=V)
    assert named is not None and named.from_index == 1 and named.to_index > 1 and (named.a, named.b) == (1, 0)
    assert rows[digest].posterior.prior.scopes == 2
    assert beliefs.compute(db, "room") == before                          # the shipped value is still in force
    db.close()


def test_a_suspected_scope_or_one_with_an_open_question_has_no_candidate_and_leaves_the_pool(tmp_path):
    db = create(tmp_path / "ask.sqlite", observe=False)
    w = World(db)
    asked = w.remounted("desk")                       # the partner remounted: suspected and asked about
    digest = lineage.digest(db, "desk", "word", PARTNER)
    rows = assert_table_is_the_arithmetic(db)
    assert rows[digest].suspected and rows[digest].open_question
    assert candidate(db, digest, variant_name=V) is None
    others = [r for d, r in rows.items() if d != digest]
    assert all(r.posterior.prior.scopes == 0 for r in others)          # the asked-about partner pools for nobody
    executive.resolve(db, asked["pending_id"], "no", T0 + 101, confirm=False)
    assert not table(db, variant_name=V)[digest].open_question
    assert_table_is_the_arithmetic(db)
    db.close()


def test_a_suspected_scope_with_no_question_yet_leaves_the_pool(tmp_path):
    db = create(tmp_path / "suspect.sqlite", observe=False)
    w = World(db)
    evidence.start_epoch(db, "desk", T0)
    w.rounds("desk", 12)
    w.rounds("desk", 6, partner=1)                   # remounted, and nobody has asked yet
    digest = lineage.digest(db, "desk", "word", PARTNER)
    rows = assert_table_is_the_arithmetic(db)
    assert rows[digest].suspected and not rows[digest].open_question
    assert candidate(db, digest, variant_name=V) is None
    assert all(r.posterior.prior.scopes == 0 for d, r in rows.items() if d != digest)
    db.close()


@pytest.mark.parametrize("bad", [None, 7, b"abc", ("e", "camera", "x")])
def test_a_scope_is_named_by_its_digest(staged, bad):
    db, _ = staged
    with pytest.raises(ValueError, match="digest"):
        candidate(db, bad, variant_name=V)
    assert candidate(db, "0" * 16, variant_name=V) is None              # unknown: no candidate, no error


def test_the_variant_is_named_by_the_caller(staged):
    db, _ = staged
    with pytest.raises(TypeError):
        table(db)
    with pytest.raises(TypeError):
        candidate(db, "0" * 16)
    with pytest.raises(ValueError, match="not a registered variant"):
        table(db, variant_name="V9")


# ---- read only ------------------------------------------------------------------------------------------------------

def test_the_readers_write_nothing_and_run_on_a_read_only_connection(staged):
    db, path = staged
    version, changes = store.state_version(db), db.total_changes
    rows = table(db, variant_name="V5")
    for digest in rows:
        candidate(db, digest, variant_name="V5")
    assert store.state_version(db) == version and db.total_changes == changes
    db.commit()
    with closing(sqlite3.connect(f"file:{path}?mode=ro", uri=True)) as ro:
        assert table(ro, variant_name="V5") == rows
        assert [candidate(ro, d, variant_name="V5") for d in rows] == [candidate(db, d, variant_name="V5")
                                                                        for d in rows]
        assert ro.total_changes == 0


# ---- forgets, expiry and restore: computed on read ------------------------------------------------------------------

def _clean(db, rows, gone):
    """The table is the arithmetic on what survives, and its bytes hold none of `gone` (names and digests)."""
    assert_table_is_the_arithmetic(db, ("V1", "V6"))
    text = repr(rows).encode()
    for needle in gone:
        assert needle.encode() not in text, needle


@pytest.mark.parametrize("forget", ["partner", "camera", "epoch", "reading", "consolidated reading", "lone partner"])
def test_a_forget_leaves_exactly_what_the_surviving_readings_support(staged, forget):
    db, _ = staged
    partner = [lineage.digest(db, e, "word", PARTNER) for e in ("desk", "tomorrow")]
    assert all(d in table(db, variant_name=V) for d in partner)
    if forget == "partner":
        governance.forget_partner(db, PARTNER, T0 + 9 * DAY)
        gone = [PARTNER, *partner]
    elif forget == "camera":
        governance.forget_camera(db, CAMERA, T0 + 9 * DAY)
        gone = [CAMERA] + [lineage.digest(db, e, "camera", CAMERA) for e in ("desk", "lab", "tomorrow")]
    elif forget == "epoch":
        governance.forget_epoch(db, "desk", T0 + 9 * DAY)
        gone = [lineage.digest(db, "desk"), *[lineage.digest(db, "desk", c, r) for c, r in
                                              (("word", PARTNER), ("camera", CAMERA))]]
    elif forget == "reading":
        (event,) = db.execute("SELECT id FROM evidence WHERE epoch='lab' AND root=?", (LONE,)).fetchone()
        governance.forget_evidence(db, event, T0 + 9 * DAY)
        gone = [lineage.digest(db, "lab", "word", LONE)]
    elif forget == "consolidated reading":
        governance.sweep(db, T0 + 8 * DAY)
        (seq,) = db.execute("SELECT seq FROM evidence_consolidated WHERE epoch='lab' AND root=?", (LONE,)).fetchone()
        governance.forget_consolidated(db, seq, T0 + 9 * DAY)
        gone = [lineage.digest(db, "lab", "word", LONE)]
    else:
        governance.forget_partner(db, LONE, T0 + 9 * DAY)
        gone = [LONE, lineage.digest(db, "lab", "word", LONE)]
    rows = table(db, variant_name=V)
    _clean(db, rows, gone)


@pytest.mark.parametrize("consolidation", [True, False])
def test_an_expiry_leaves_exactly_what_the_surviving_readings_support(tmp_path, consolidation):
    db, _, _ = stage(tmp_path, consolidation=consolidation)
    before = table(db, variant_name=V)
    out = governance.sweep(db, T0 + 8 * DAY)
    assert out["expired"]
    rows = table(db, variant_name=V)
    if consolidation:
        assert rows == before
    else:
        assert rows == {}                                   # every reading expired and none was kept
    _clean(db, rows, [] if consolidation else list(before))
    db.close()


@pytest.mark.parametrize("forget", ["partner", "epoch", "reading"])
def test_a_restore_from_before_a_forget_shows_what_the_copy_holds(staged, tmp_path, forget):
    db, path = staged
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 8 * DAY)
    if forget == "partner":
        governance.forget_partner(db, PARTNER, T0 + 9 * DAY)
        gone = [PARTNER] + [lineage.digest(db, e, "word", PARTNER) for e in ("desk", "tomorrow")]
    elif forget == "epoch":
        gone = [lineage.digest(db, "lab")] + [lineage.digest(db, "lab", c, r) for c, r in
                                               (("word", LONE), ("camera", CAMERA))]
        governance.forget_epoch(db, "lab", T0 + 9 * DAY)
    else:
        (event,) = db.execute("SELECT id FROM evidence WHERE epoch='lab' AND root=?", (LONE,)).fetchone()
        governance.forget_evidence(db, event, T0 + 9 * DAY)
        gone = [lineage.digest(db, "lab", "word", LONE)]
    live = table(db, variant_name=V)
    dest = tmp_path / "restored.sqlite"
    checkpoints.restore(db, archive["id"], dest, T0 + 10 * DAY)
    copy = store.open_existing(dest)
    try:
        restored = table(copy, variant_name=V)
        assert restored == live                             # the copy supports exactly what the live file does
        _clean(copy, restored, gone)
    finally:
        copy.close()


# ---- the review's points (rv_4a2) -----------------------------------------------------------------------------------

def test_one_call_reads_one_snapshot(tmp_path, monkeypatch):
    """A second connection commits a reading and a confirmed change of the scope between the reader's change
    records and its tallies. Without a snapshot the table showed a state that never existed; with it, the state
    before the commit; the next call, the state after."""
    path = tmp_path / "snap.sqlite"
    db = create(path, observe=False)
    w = World(db)
    evidence.start_epoch(db, "e", T0)
    for i in range(20):
        w.add("e", "camera", "cam", int(i % 6 == 0))
    db.commit()
    digest = lineage.digest(db, "e", "camera", "cam")
    before = table(db, variant_name=V)[digest]
    other = store.open_existing(path)
    real, fired = beliefs._aggregate, []

    def interleaved(conn, epoch, bounds, preceded=None):
        if not fired:
            fired.append(1)
            ww = World(other)
            ww.n = 900
            seq = ww.add("e", "camera", "cam", 1)
            with store.write(other):
                other.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                              "VALUES('e', 'camera:cam', ?, NULL, ?, 1)", (seq, T0 + 2000))
        return real(conn, epoch, bounds, preceded)

    monkeypatch.setattr(beliefs, "_aggregate", interleaved)
    during = table(db, variant_name=V)[digest]
    assert fired and (during.a, during.b) == (before.a, before.b) == (4, 16)
    assert not db.in_transaction                                       # nothing left open
    monkeypatch.setattr(beliefs, "_aggregate", real)
    after = table(db, variant_name=V)[digest]
    assert (after.a, after.b) == (1, 0)
    db.execute("BEGIN")                                                # inside a caller's transaction: its snapshot
    assert table(db, variant_name=V)[digest] == after and db.in_transaction
    db.execute("ROLLBACK")
    other.close()
    db.close()


def test_a_sweep_names_candidates_from_one_table_with_no_further_read(staged):
    db, _ = staged
    for name in ("V1", "V4", "V6"):
        whole = plasticity.table(db, variant_name=name)
        excluded = {d: plasticity.exclusions(db, d, r.segment_start) for d, r in whole["scopes"].items()}
        statements = []
        db.set_trace_callback(statements.append)
        try:
            given = {d: candidate(db, d, variant_name=name, table=whole, excluded=excluded[d]) for d in whole["scopes"]}
            missing = candidate(db, "0" * 16, variant_name=name, table=whole)
        finally:
            db.set_trace_callback(None)
        assert statements == [] and missing is None                  # a given table: nothing is read
        assert given == {d: candidate(db, d, variant_name=name) for d in whole["scopes"]}
    whole = plasticity.table(db, variant_name="V1")
    with pytest.raises(ValueError, match="variant V1, not V6"):
        candidate(db, "0" * 16, variant_name="V6", table=whole)
    with pytest.raises(ValueError, match="result of plasticity.table"):
        candidate(db, "0" * 16, variant_name="V1", table=whole["scopes"])


def test_a_scope_with_two_confirmed_changes_counts_from_the_latest(tmp_path):
    db = create(tmp_path / "two.sqlite", observe=False)
    w = World(db)
    evidence.start_epoch(db, "e", T0)
    for i in range(12):
        w.add("e", "word", "Twice-Pal", int(i % 4 == 0))
    first = w.add("e", "word", "Twice-Pal", 1)
    for _ in range(10):
        w.add("e", "word", "Twice-Pal", 1)
    second = w.add("e", "word", "Twice-Pal", 0)
    for v in (0, 1, 0, 0, 1, 0, 1):
        w.add("e", "word", "Twice-Pal", v)
    for i in range(30):
        w.add("e", "camera", "cam", int(i % 5 == 0))
    with store.write(db):
        for since, at in ((first, T0 + 900), (second, T0 + 901)):
            db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                       "VALUES('e', 'partner:Twice-Pal', ?, NULL, ?, 1)", (since, at))
    rows = assert_table_is_the_arithmetic(db)
    row = rows[lineage.digest(db, "e", "word", "Twice-Pal")]
    assert (row.a, row.b) == (3, 5)                                      # since the second change, not the first
    db.close()


def test_an_open_question_alone_keeps_a_scope_out_of_every_pool_and_unnamed(tmp_path):
    """An open `calibrate` question on a partner whose readings no longer look changed: not suspected, and it would
    open a deficiency, but it is asked about, so it is in no pool and has no candidate (7.4, 7.5)."""
    db = create(tmp_path / "asked.sqlite", observe=False)
    w = World(db)
    evidence.start_epoch(db, "e", T0)
    for i in range(60):
        w.add("e", "camera", "cam-a", int(i % 10 < 3))
        w.add("e", "camera", "cam-b", int(i % 10 < 3))
    for v in (1, 0, 1, 1, 0, 1, 0, 1):
        w.add("e", "word", "Asked-Pal", v)
    with store.write(db):
        db.execute("INSERT INTO pending(epoch, context, kind, scope, question, created_at) VALUES('e', NULL, "
                   "'calibrate', 'partner:Asked-Pal', 'Did Asked-Pal change?', ?)", (T0 + 500,))
    rows = assert_table_is_the_arithmetic(db)
    digest = lineage.digest(db, "e", "word", "Asked-Pal")
    row = rows[digest]
    assert row.open_question and not row.suspected
    assert stage_one(row.posterior) is not None                         # it would open
    assert candidate(db, digest, variant_name=V) is None
    assert all(r.posterior.prior.scopes == 1 for d, r in rows.items() if d != digest)   # only the other camera
    db.close()


def test_an_epoch_the_belief_path_refuses_is_named_by_digest_and_the_rest_is_read(tmp_path):
    db = create(tmp_path / "broken.sqlite", observe=False)
    w = World(db)
    evidence.start_epoch(db, "good", T0)
    for i in range(40):
        w.add("good", "camera", "cam", int(i % 3 == 0))
    w.add("good", "word", "Fine-Pal", 1)
    evidence.start_epoch(db, "Broken-Room", T0)
    w.add("Broken-Room", "camera", "cam-broken", 1)
    with store.write(db):
        for i in range(beliefs.MAX_MECHANISM_SEGMENTS):
            db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                       "VALUES('Broken-Room', 'mechanism', ?, NULL, ?, 1)", (10**6 + i, T0 + 2000 + i))
    whole = plasticity.table(db, variant_name=V)
    assert whole["unreadable"] == (lineage.digest(db, "Broken-Room"),)
    assert lineage.digest(db, "Broken-Room", "camera", "cam-broken") not in whole["scopes"]
    assert {r.epoch for r in whole["scopes"].values()} == {lineage.digest(db, "good")}
    assert b"Broken-Room" not in repr(whole).encode()
    for digest in whole["scopes"]:
        candidate(db, digest, variant_name=V)                            # the other epochs are still read
    assert candidate(db, lineage.digest(db, "Broken-Room", "camera", "cam-broken"), variant_name=V) is None
    db.close()


@pytest.mark.parametrize("first", ["neuroscifi.instance.beliefs", "neuroscifi.mcs.plasticity"])
def test_either_module_imports_first_in_a_fresh_interpreter(first):
    import subprocess
    import sys
    other = ({"neuroscifi.instance.beliefs", "neuroscifi.mcs.plasticity"} - {first}).pop()
    done = subprocess.run([sys.executable, "-c", f"import {first}; import {other}; print('ok')"],
                          capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and done.stdout.strip() == "ok", done.stderr
