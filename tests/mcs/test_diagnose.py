"""The score-gap deficiency (mcs/diagnose.py) and the readers the belief path and the lifecycle will use
(plasticity.profiles, active, exclusions): every stored and returned figure recomputed here from the raw tables, each
setting of `mcs_plasticity`, each exclusion of 7.5, Correction 47's rule, and forgets and a restore."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3

import pytest

from neuroscifi.instance import checkpoints, evidence, governance, store
from neuroscifi.mcs import diagnose, homeostasis, lifecycle, lineage, plasticity, registry
from neuroscifi.webcortex import strategies
from _ledger_world import T0, World, create
from _w4_rows import advance, deficiency, draft
from test_plasticity_table import expected

CAP = plasticity.PLASTICITY_CAPABILITY
NOISY = ("cam-a", "cam-b")
SPARSE = "Sparse-Pal"


def sweep(db, now, *, variant_name, closed=None):
    """diagnose.sweep as session.once calls it: `closed` is the product's (lifecycle.closed_to_opening) unless given."""
    return diagnose.sweep(db, now, variant_name=variant_name,
                          closed=lifecycle.closed_to_opening(db, now) if closed is None else closed)


def world(tmp_path, *, mode="propose", promoted=True, **config):
    """Two noisy cameras (about 0.30 disagreement) and a partner with one reading: the cameras open on their own
    readings, the partner from its pool (7.4). `promoted`: a `retain` row, so the mechanism is active in `propose`
    (Correction 48 Q11: nothing opens otherwise)."""
    db = create(tmp_path / "individual.sqlite", observe=False, **config)
    if mode != "off":
        store.set_config(db, {"mcs_plasticity": mode}, T0)
    if promoted:
        _retain(db, at=T0 + 1)
    w = World(db)
    evidence.start_epoch(db, "room", T0)
    for i in range(60):
        for root in NOISY:
            w.add("room", "camera", root, int(i % 10 < 3))
    w.add("room", "word", SPARSE, 1)
    return db, w


def rows(db):
    names = [c[1] for c in db.execute("PRAGMA table_info(mcs_deficiencies)")]
    return [dict(zip(names, r)) for r in db.execute("SELECT * FROM mcs_deficiencies ORDER BY scope_digest")]


def should_open(db):
    """{scope digest: (to_index, a, b, segment start)} by the pure arithmetic on independently counted readings."""
    out = {}
    for digest, (_, _, a, b, sus, ask, post) in expected(db, "V1").items():
        named = None if sus or ask else plasticity.stage_one(post, excluded=set())
        if named is not None:
            start = plasticity.table(db, variant_name="V1")["scopes"][digest].segment_start
            out[digest] = (named.to_index, a, b, start)
    return out


def test_off_reads_the_setting_and_writes_nothing(tmp_path):
    db, _ = world(tmp_path, mode="off")
    changes = db.total_changes
    assert sweep(db, T0 + 500, variant_name="V1") == {"mode": "off", "written": False, "opened": 0, "updated": 0, "closed": 0}
    assert db.total_changes == changes and rows(db) == []


def test_an_empty_or_sparse_individual_is_a_plain_result(tmp_path):
    db = create(tmp_path / "empty.sqlite", observe=False)
    store.set_config(db, {"mcs_plasticity": "propose"}, T0)
    _retain(db, at=T0)
    out = sweep(db, T0 + 1, variant_name="V1")
    assert out["written"] and out["adapts"] and (out["opened"], out["updated"], out["closed"]) == (0, 0, 0)
    evidence.start_epoch(db, "first", T0)
    World(db).add("first", "camera", "cam", 1)
    assert sweep(db, T0 + 2, variant_name="V1")["opened"] == 0 and rows(db) == []


def test_propose_opens_what_the_arithmetic_opens_and_stores_only_the_scope_s_own_counts(tmp_path):
    db, _ = world(tmp_path)
    want = should_open(db)
    assert lineage.digest(db, "room", "word", SPARSE) in want          # named from the pool, on one reading
    version = store.state_version(db)
    out = sweep(db, T0 + 500, variant_name="V1")
    assert out["opened"] == len(want) and out["written"] and store.state_version(db) == version
    got = rows(db)
    assert {r["scope_digest"] for r in got} == set(want)
    for r in got:
        to_index, a, b, start = want[r["scope_digest"]]
        assert json.loads(r["measure"]) == {"a": a, "b": b, "segment_start": start, "to_index": to_index,
                                            "variant": "V1"}
        assert re.fullmatch(r"md_[0-9a-f]{32}", r["id"]) and r["epoch_digest"] == lineage.digest(db, "room")
        assert (r["capability"], r["criterion"], r["status"], r["opened_at"], r["opened_state_version"]) == \
            (CAP, "score_gap", "open", T0 + 500, version)
    assert sweep(db, T0 + 501, variant_name="V1")["opened"] == 0                  # one open deficiency per scope
    assert len(diagnose.open(db)) == len(want)


def test_an_open_deficiency_follows_the_counts_and_keeps_its_candidate_then_closes(tmp_path):
    db, w = world(tmp_path)
    sweep(db, T0 + 500, variant_name="V1")
    digest = lineage.digest(db, "room", "word", SPARSE)
    (first,) = [r for r in rows(db) if r["scope_digest"] == digest]
    for i in range(3):
        w.add("room", "word", SPARSE, int(i == 0))
    out = sweep(db, T0 + 600, variant_name="V1")
    (now,) = [r for r in rows(db) if r["scope_digest"] == digest]
    if now["status"] == "open":
        assert out["updated"] >= 1
        assert json.loads(now["measure"]) == {**json.loads(first["measure"]), "a": 2, "b": 2}
    for i in range(240):                                             # the partner agrees with itself at about 0.10
        w.add("room", "word", SPARSE, int(i % 10 == 0))
    sweep(db, T0 + 700, variant_name="V1")
    (last,) = [r for r in rows(db) if r["scope_digest"] == digest and r["id"] == first["id"]]
    post = plasticity.table(db, variant_name="V1")["scopes"][digest].posterior
    assert plasticity.closes(post)
    assert (last["status"], last["close_reason"], last["closed_at"]) == ("closed", "no_longer_holds", T0 + 700)


def test_a_confirmed_change_ends_the_segment_and_a_revert_closes_everything(tmp_path):
    db, w = world(tmp_path)
    sweep(db, T0 + 500, variant_name="V1")
    seq = w.add("room", "camera", "cam-a", 1)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                   "VALUES('room', 'camera:cam-a', ?, NULL, ?, 1)", (seq, T0 + 550))
    sweep(db, T0 + 600, variant_name="V1")
    cam = lineage.digest(db, "room", "camera", "cam-a")
    assert [(r["status"], r["close_reason"]) for r in rows(db) if r["scope_digest"] == cam][0] == \
        ("closed", "segment_ended")
    strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision="revert", decided_by="owner", now=T0 + 650)
    out = sweep(db, T0 + 700, variant_name="V1")
    assert out["opened"] == 0 and diagnose.open(db) == []
    assert {r["close_reason"] for r in rows(db) if r["closed_at"] == T0 + 700} == {"mechanism_reverted"}


def test_shadow_computes_what_would_be_done_and_writes_nothing(tmp_path):
    """Shadow is not `propose`: the mechanism is not active there, so it would open nothing (Correction 48, Q11),
    though the gate is open; what it would close is in test_a_regret_rollback_closes_its_deficiency_..."""
    db, _ = world(tmp_path, mode="shadow")
    changes = db.total_changes
    out = sweep(db, T0 + 500, variant_name="V1")
    assert len(should_open(db)) > 0
    assert out["mode"] == "shadow" and not out["written"] and out["opened"] == 0
    assert db.total_changes == changes and rows(db) == []


@pytest.mark.parametrize("why", ["consolidation_off", "no_room"])
def test_where_expired_readings_are_not_kept_nothing_opens_and_the_result_says_why(tmp_path, why):
    config = {"consolidation": False} if why == "consolidation_off" else {"max_consolidated_rows": 1}
    db, _ = world(tmp_path, **config)
    if why == "no_room":
        governance.sweep(db, T0 + 8 * 86_400)                      # the one consolidated slot is taken
        assert store.consolidation_room(db) == 0
        w = World(db)
        w.n = 5_000
        for i in range(60):
            for root in NOISY:
                w.add("room", "camera", root, int(i % 10 < 3))
    out = sweep(db, T0 + 9 * 86_400, variant_name="V1")
    assert out["adapts"] is False and out["why"] == diagnose.KEEPS_NOT[why] and out["opened"] == 0
    assert rows(db) == []


# ---- the exclusions of 7.5 ------------------------------------------------------------------------------------------

def _scope(tmp_path, **kw):
    db, _ = world(tmp_path, **kw)
    digest = lineage.digest(db, "room", "word", SPARSE)
    return db, digest, lineage.digest(db, "room")


@pytest.mark.parametrize("case, expected_set", [
    ("unsupported", {3}), ("rejected", {3}), ("ended, not supported", {3}), ("ended, supported", set()),
    ("rolled back by the owner", {3}), ("rolled back by regret once", set()), ("rolled back by regret twice", {3}),
    ("withdrawn by the lifecycle", set()), ("rolled back before version 24", {3}), ("another segment", set())])
def test_each_exclusion(tmp_path, case, expected_set):
    db, scope, epoch = _scope(tmp_path)
    if case == "rolled back before version 24":          # a revision written before `by` existed
        db.execute("DROP TRIGGER mcs_profiles_by_given")
    with store.write(db):
        did = deficiency(db, scope, epoch)
        if case in ("unsupported", "another segment"):
            pid = draft(db, scope, epoch, did, segment_start=2 if case == "unsupported" else 1)
            advance(db, pid, "experimenting", "unsupported")
        elif case == "rejected":
            advance(db, draft(db, scope, epoch, did), "experimenting", "supported", "rejected")
        elif case.startswith("ended"):
            pid = draft(db, scope, epoch, did)
            advance(db, pid, "experimenting", *(("supported",) if case.endswith(", supported") else ()))
            lineage._end(db, {pid: CAP})
        else:
            by = {"rolled back by the owner": "owner", "withdrawn by the lifecycle": "lifecycle",
                  "rolled back before version 24": None}.get(case, "sentinel")
            for k in range(2 if case.endswith("twice") else 1):
                pid = draft(db, scope, epoch, did, key=k == 0)
                advance(db, pid, "experimenting", "supported", "approved", "applied")
                advance(db, pid, "withdrawn" if by == "lifecycle" else "rolled_back", by=by)
    assert plasticity.exclusions(db, scope, 2) == expected_set
    assert plasticity.exclusions(db, scope, 7) == set()              # nothing of segment 2 reaches another segment


def test_the_sweep_names_the_next_candidate_when_one_is_excluded(tmp_path):
    db, scope, epoch = _scope(tmp_path)
    first = plasticity.candidate(db, scope, variant_name="V1")
    with store.write(db):
        did = deficiency(db, scope, epoch, segment_start=0, to_index=first.to_index)
        pid = draft(db, scope, epoch, did, to_index=first.to_index, segment_start=0)
        advance(db, pid, "experimenting", "unsupported")
        db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_longer_holds' "
                   "WHERE id=?", (T0 + 1, did))
    sweep(db, T0 + 500, variant_name="V1")
    (row,) = [r for r in rows(db) if r["scope_digest"] == scope and r["status"] == "open"]
    post = plasticity.table(db, variant_name="V1")["scopes"][scope].posterior
    assert json.loads(row["measure"])["to_index"] == plasticity.stage_one(post, excluded={first.to_index}).to_index
    assert json.loads(row["measure"])["to_index"] != first.to_index


# ---- the belief path's reader and the mechanism's state --------------------------------------------------------------

def _retain(db, decision="retain", at=T0 + 50):
    strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision=decision, decided_by="owner", now=at)


def test_profiles_and_active_follow_the_setting_the_ledger_and_the_latest_revision(tmp_path):
    db, scope, epoch = _scope(tmp_path, promoted=False)
    with store.write(db):
        did = deficiency(db, scope, epoch)
        pid = draft(db, scope, epoch, did, to_index=3)
        advance(db, pid, "experimenting", "supported", "approved", "applied")
    assert not plasticity.active(db, CAP) and plasticity.profiles(db, "room") is None     # not promoted
    _retain(db)
    assert plasticity.active(db, CAP)
    assert plasticity.profiles(db, "room") == {("word", SPARSE): plasticity.Profile(*plasticity.terms(3), 3, 1)}
    assert plasticity.table(db, variant_name="V1")["scopes"][scope].posterior.in_force == 3
    store.set_config(db, {"mcs_plasticity": "shadow"}, T0 + 60)
    assert not plasticity.active(db, CAP) and plasticity.profiles(db, "room") is None
    store.set_config(db, {"mcs_plasticity": "propose"}, T0 + 61)
    with store.write(db):
        advance(db, pid, "rolled_back")                              # the latest revision carries the default
    assert plasticity.profiles(db, "room") is None
    _retain(db, "revert", T0 + 70)
    assert not plasticity.active(db, CAP)
    with pytest.raises(ValueError, match="not an MCS capability"):
        plasticity.active(db, "strategy_selection")


def test_classes(tmp_path):
    db, _ = world(tmp_path)
    sweep(db, T0 + 500, variant_name="V1")
    out = diagnose.classes(db)
    assert out["learning_mechanism_setting"]["count"] == len(diagnose.open(db)) > 0
    assert out["environmental_change"]["count"] == 0 and out["contextual_misinterpretation"]["count"] == 0
    assert len(out["undetermined"]) == 5


# ---- forgetting ------------------------------------------------------------------------------------------------------

def _bytes(path):
    return b"".join(Path(f"{path}{s}").read_bytes() for s in ("", "-wal") if Path(f"{path}{s}").exists())


@pytest.mark.parametrize("forget", ["partner", "reading", "epoch"])
def test_a_forget_takes_the_scope_s_deficiency_and_a_restore_does_not_bring_it_back(tmp_path, forget):
    db, _ = world(tmp_path)
    path = tmp_path / "individual.sqlite"
    sweep(db, T0 + 500, variant_name="V1")
    digest = lineage.digest(db, "room", "word", SPARSE)
    assert any(r["scope_digest"] == digest for r in rows(db))
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 600)
    if forget == "partner":
        governance.forget_partner(db, SPARSE, T0 + 700)
    elif forget == "reading":
        (event,) = db.execute("SELECT id FROM evidence WHERE root=?", (SPARSE,)).fetchone()
        governance.forget_evidence(db, event, T0 + 700)
    else:
        governance.forget_epoch(db, "room", T0 + 700)
    assert not any(r["scope_digest"] == digest for r in rows(db))
    if forget == "epoch":
        assert rows(db) == []
    dest = tmp_path / "restored.sqlite"
    checkpoints.restore(db, archive["id"], dest, T0 + 800)
    with closing(sqlite3.connect(dest)) as copy:
        assert not copy.execute("SELECT 1 FROM mcs_deficiencies WHERE scope_digest=?", (digest,)).fetchone()
    db.close()
    for data in (_bytes(path), _bytes(dest)):
        assert SPARSE.encode() not in data and digest.encode() not in data


# ---- Correction 48: a running test keeps its deficiency and its candidate; the next candidate after it ends ---------

def _opened(tmp_path):
    """The noisy world, swept once; the camera cam-a's open deficiency: (db, scope, epoch, its row)."""
    db, w = world(tmp_path)
    sweep(db, T0 + 500, variant_name="V1")
    scope = lineage.digest(db, "room", "camera", "cam-a")
    (row,) = [r for r in rows(db) if r["scope_digest"] == scope]
    return db, w, scope, lineage.digest(db, "room"), row


def _deficiency(db, ident):
    (row,) = [r for r in rows(db) if r["id"] == ident]
    return row["status"], row["close_reason"], json.loads(row["measure"])


@pytest.mark.parametrize("applied", [4, 3])                  # 0.30, and 0.20, on a camera that reads at about 0.30
def test_an_applied_value_keeps_its_deficiency_open_and_its_candidate(tmp_path, applied):
    db, w, scope, epoch, row = _opened(tmp_path)
    strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision="retain", decided_by="owner", now=T0 + 510)
    with store.write(db):
        pid = draft(db, scope, epoch, row["id"], to_index=applied, segment_start=0, key=False)
        advance(db, pid, "experimenting", "supported", "approved", "applied")
    post = plasticity.table(db, variant_name="V1")["scopes"][scope].posterior
    assert post.in_force == applied
    w.add("room", "camera", "cam-a", 1)
    sweep(db, T0 + 600, variant_name="V1")
    status, reason, measure = _deficiency(db, row["id"])
    assert status == "open" and measure["to_index"] == json.loads(row["measure"])["to_index"]
    assert (measure["a"], measure["b"]) == (json.loads(row["measure"])["a"] + 1, json.loads(row["measure"])["b"])
    if plasticity.closes(post):
        assert applied == 4                                        # the reviewer's case: it would have closed


@pytest.mark.parametrize("end", ["unsupported", "rejected", "ended", "regret", "retained"])
def test_after_its_proposal_ends_the_deficiency_takes_the_next_candidate(tmp_path, end):
    db, _, scope, epoch, row = _opened(tmp_path)
    first = json.loads(row["measure"])["to_index"]
    with store.write(db):
        pid = draft(db, scope, epoch, row["id"], to_index=first, segment_start=0, key=False)
        if end == "unsupported":
            advance(db, pid, "experimenting", "unsupported")
        elif end == "rejected":
            advance(db, pid, "experimenting", "supported", "rejected")
        elif end == "ended":
            advance(db, pid, "experimenting")
            lineage._end(db, {pid: CAP})
        else:
            advance(db, pid, "experimenting", "supported", "approved", "applied",
                    "rolled_back" if end == "regret" else "retained", by="sentinel")
    if end == "retained":
        strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                          cost={}, reproducibility={}, decision="retain", decided_by="owner", now=T0 + 550)
    sweep(db, T0 + 600, variant_name="V1")
    status, reason, measure = _deficiency(db, row["id"])
    post = plasticity.table(db, variant_name="V1")["scopes"][scope].posterior
    excluded = plasticity.exclusions(db, scope, 0)
    nxt = plasticity.next_candidate(post, excluded=excluded)
    if end == "regret":            # Correction 48: a regret rollback closes its deficiency; a new one opens after the cooldown
        assert (status, reason, measure["to_index"]) == ("closed", "rolled_back", first)
    elif end == "retained":        # its candidate is now the value in force: it names no change (the coordinator's rule)
        assert post.in_force == first and (status, reason, measure["to_index"]) == ("closed", "no_longer_holds", first)
    elif status == "closed":
        assert reason in ("no_longer_holds", "no_candidate") and (reason != "no_candidate" or nxt is None)
        assert reason != "no_longer_holds" or plasticity.closes(post)
    else:
        assert measure["to_index"] == nxt.to_index and measure["to_index"] != post.in_force


def test_with_every_value_excluded_the_deficiency_closes_no_candidate(tmp_path):
    db, _, scope, epoch, row = _opened(tmp_path)
    with store.write(db):
        for k, to_index in enumerate((0, 2, 3, 4)):
            pid = draft(db, scope, epoch, row["id"], to_index=to_index, segment_start=0, key=False)
            advance(db, pid, "experimenting", "unsupported")
    assert plasticity.exclusions(db, scope, 0) == {0, 2, 3, 4}
    sweep(db, T0 + 600, variant_name="V1")
    assert _deficiency(db, row["id"])[:2] == ("closed", "no_candidate")


def test_a_running_test_never_changes_its_candidate(tmp_path):
    db, _, scope, epoch, row = _opened(tmp_path)
    first = json.loads(row["measure"])["to_index"]
    with store.write(db):
        excluded = draft(db, scope, epoch, row["id"], to_index=first, segment_start=0, key=False)
        advance(db, excluded, "experimenting", "unsupported")       # the candidate itself is now excluded ...
        running = draft(db, scope, epoch, row["id"], to_index=first, segment_start=0, key=False)
        advance(db, running, "experimenting")                       # ... but a test on the deficiency runs
    sweep(db, T0 + 600, variant_name="V1")
    assert _deficiency(db, row["id"])[0] == "open" and _deficiency(db, row["id"])[2]["to_index"] == first


def test_the_sweep_names_its_variant(tmp_path):
    db, _ = world(tmp_path)
    with pytest.raises(TypeError):
        diagnose.sweep(db, T0 + 500, closed=lifecycle.closed_to_opening(db, T0 + 500))
    with pytest.raises(TypeError):                         # `closed` is required too (Correction 48, Q2)
        diagnose.sweep(db, T0 + 500, variant_name="V1")
    for bad in (None, set(), frozenset(), True):
        with pytest.raises(ValueError, match="closed must be a callable"):
            diagnose.sweep(db, T0 + 500, variant_name="V1", closed=bad)
    assert rows(db) == []
    assert sweep(db, T0 + 500, variant_name="V4")["variant"] == "V4"
    assert {json.loads(r["measure"])["variant"] for r in rows(db)} == {"V4"}


def test_profiles_give_index_and_revision_and_one_detector(tmp_path):
    db, scope, epoch = _scope(tmp_path)
    before = plasticity.table(db, variant_name="V1")
    strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision="retain", decided_by="owner", now=T0 + 50)
    assert plasticity.table(db, variant_name="V1") == before         # nothing applied: the same detector, same table
    with store.write(db):
        pid = draft(db, scope, epoch, deficiency(db, scope, epoch), to_index=3)
        advance(db, pid, "experimenting", "supported", "approved", "applied")
    (profile,) = plasticity.profiles(db, "room").values()
    assert (profile.hit, profile.miss) == plasticity.terms(3) and (profile.index, profile.revision) == (3, 1)


def test_a_terminal_proposal_alone_names_the_next_candidate(tmp_path):
    """A test that ended without excluding its value (`inconclusive`) on a candidate that is not the leader: the
    deficiency takes the leader. A candidate equal to the value in force with no proposal on its deficiency is
    staged in test_a_candidate_the_owner_s_rollback_put_in_force_closes_and_a_new_one_opens_only_through_the_gate."""
    why = "terminal proposal"
    db, _, scope, epoch, row = _opened(tmp_path)
    first = json.loads(row["measure"])["to_index"]
    with store.write(db):
        if why:                                                 # a candidate that is not the leader, test ended
            other = next(i for i in range(5) if i not in (first, 1))
            db.execute("UPDATE mcs_deficiencies SET measure=json_set(measure, '$.to_index', ?) WHERE id=?",
                       (other, row["id"]))
            advance(db, draft(db, scope, epoch, row["id"], to_index=other, segment_start=0, key=False),
                    "experimenting", "inconclusive")
    sweep(db, T0 + 600, variant_name="V1")
    status, _, measure = _deficiency(db, row["id"])
    post = plasticity.table(db, variant_name="V1")["scopes"][scope].posterior
    assert status == "open"
    assert measure["to_index"] == plasticity.next_candidate(post, excluded=plasticity.exclusions(db, scope, 0)).to_index
    assert measure["to_index"] != other


def test_a_lifecycle_withdrawal_does_not_count_toward_the_regret_rule(tmp_path):
    db, scope, epoch = _scope(tmp_path)
    with store.write(db):
        did = deficiency(db, scope, epoch)
        for k, (end, by) in enumerate((("withdrawn", "lifecycle"), ("rolled_back", "sentinel"))):
            pid = draft(db, scope, epoch, did, key=k == 0)
            advance(db, pid, "experimenting", "supported", "approved", "applied")
            advance(db, pid, end, by=by)
    assert plasticity.exclusions(db, scope, 2) == set()          # one regret rollback: not yet excluded


def test_the_table_s_detector_reads_the_values_in_force(tmp_path, monkeypatch):
    from neuroscifi.instance import beliefs
    db, scope, epoch = _scope(tmp_path)
    strategies.record(db, capability=CAP, level=2, change="M1", evidence={}, generalisation={}, regressions={},
                      cost={}, reproducibility={}, decision="retain", decided_by="owner", now=T0 + 50)
    with store.write(db):
        advance(db, draft(db, scope, epoch, deficiency(db, scope, epoch), to_index=3), "experimenting", "supported",
                "approved", "applied")
    seen, real = [], beliefs._detect
    monkeypatch.setattr(beliefs, "_detect", lambda *a, **k: seen.append(k.get("profiles")) or real(*a, **k))
    plasticity.table(db, variant_name="V1")
    # the map exactly as profiles() returns it: Profile entries, never bare (hit, miss) pairs (beliefs._checked_terms)
    assert seen == [{("word", SPARSE): plasticity.Profile(*plasticity.terms(3), 3, 1)}]
    assert seen == [plasticity.profiles(db, "room")]


# ---- the resolver's cost (7.8, gate K1): what one call of profiles() reads -------------------------------------------

def test_digester_gives_digest_byte_for_byte_and_reads_the_instance_id_once(tmp_path, monkeypatch):
    db, _ = world(tmp_path)
    births, real = [], store.birth
    monkeypatch.setattr(store, "birth", lambda d: births.append(1) or real(d))
    named = lineage.digester(db)
    assert len(births) == 1
    names = [("room",), ("room", "camera", "cam-a"), ("room", "word", SPARSE), ("épоque  ", "word", "名前"),
             ("", "camera", ""), ("room", "word", '"],["x')]
    for name in names:
        assert named(*name) == lineage.digest(db, *name)
    assert len(births) == 1 + len(names)                          # digest reads it at each call, the digester once
    for bad in [("room", "camera", None), ("room", None, "cam-a"), ("room", "reference", "cam-a"),
                ("room", "partner", SPARSE)]:
        with pytest.raises(ValueError, match="channel") as by_digester:
            named(*bad)
        with pytest.raises(ValueError, match="channel") as by_digest:
            lineage.digest(db, *bad)
        assert str(by_digester.value) == str(by_digest.value)


def _profiled(tmp_path):
    """The noisy world with 0.20 applied on the partner and the mechanism promoted: (db, scope, epoch, proposal)."""
    db, scope, epoch = _scope(tmp_path)
    _retain(db)
    with store.write(db):
        pid = draft(db, scope, epoch, deficiency(db, scope, epoch), to_index=3)
        advance(db, pid, "experimenting", "supported", "approved", "applied")
    return db, scope, epoch, pid


def _reads(db, monkeypatch, call):
    """(result, SQL statements run, settings reads, instance id reads, digests computed) of one call."""
    statements, configs, births, digests = [], [], [], []
    real_mode, real_config, real_birth, real_digest = store.plasticity_mode, store.config, store.birth, lineage._digest
    monkeypatch.setattr(store, "plasticity_mode", lambda d: configs.append(1) or real_mode(d))
    monkeypatch.setattr(store, "config", lambda d: configs.append("whole settings") or real_config(d))
    monkeypatch.setattr(store, "birth", lambda d: births.append(1) or real_birth(d))
    monkeypatch.setattr(lineage, "_digest", lambda *a: digests.append(a[1:]) or real_digest(*a))
    db.set_trace_callback(statements.append)
    try:
        out = call()
    finally:
        db.set_trace_callback(None)
        monkeypatch.undo()
    return out, statements, len(configs), len(births), digests


ROOTS = {("camera", "cam-a"), ("camera", "cam-b"), ("word", SPARSE), ("reference", "r"), ("word", "Nobody")}


def test_profiles_given_the_roots_reads_no_reading_and_digests_only_those_roots(tmp_path, monkeypatch):
    db, *_ = _profiled(tmp_path)
    want = {("word", SPARSE): plasticity.Profile(*plasticity.terms(3), 3, 1)}
    out, sql, configs, births, digests = _reads(db, monkeypatch, lambda: plasticity.profiles(db, "room", roots=ROOTS))
    assert out == want == plasticity.profiles(db, "room")
    assert not [s for s in sql if "evidence" in s]                 # the readings are not read
    assert (configs, births) == (1, 1)                            # one settings value read, one instance id read
    assert len([s for s in sql if "FROM main.mcs_profiles p" in s]) == 1     # one indexed read by the epoch's digest
    assert len([s for s in sql if "FROM main.improvement_ledger" in s]) == 1
    assert not [s for s in sql if "sqlite_master" in s]           # no lookup of the tables
    assert len(sql) == 4                                          # settings, instance id, ledger row, profiles
    assert sorted(digests, key=repr) == sorted([("room", None, None), ("room", "camera", "cam-a"),
                                                ("room", "camera", "cam-b"), ("room", "word", SPARSE),
                                                ("room", "word", "Nobody")], key=repr)   # no 'reference' root
    out, sql, configs, births, digests = _reads(db, monkeypatch, lambda: plasticity.profiles(db, "room"))
    assert out == want and (configs, births) == (1, 1) and [s for s in sql if "evidence" in s]   # today's path
    assert plasticity.profiles(db, "room", roots={("camera", "cam-a")}) is None   # the profiled root has no reading


@pytest.mark.parametrize("state", ["off", "not promoted", "default in force"])
def test_profiles_with_nothing_in_force_digests_no_root(tmp_path, monkeypatch, state):
    db, scope, epoch, pid = _profiled(tmp_path)
    if state == "off":
        store.set_config(db, {"mcs_plasticity": "off"}, T0 + 60)
    elif state == "not promoted":
        _retain(db, "revert", T0 + 70)
    else:
        with store.write(db):
            advance(db, pid, "rolled_back")
    for roots in (ROOTS, None):
        out, sql, configs, births, digests = _reads(db, monkeypatch,
                                                    lambda: plasticity.profiles(db, "room", roots=roots))
        assert out is None and configs == 1 and not [s for s in sql if "evidence" in s]
        assert digests == ([] if state == "off" else [("room", None, None)])      # the epoch's digest alone
        assert births == (0 if state == "off" else 1)
        if state == "off":
            assert len(sql) == 1                                    # the settings row, nothing else
        else:
            assert len([s for s in sql if "FROM meta" in s]) == 2   # the settings row and the instance id, once each


# ---- close_open: lifecycle.stand_down's close, inside its transaction ------------------------------------------------

@pytest.mark.parametrize("reason", ["setting_off", "mechanism_reverted"])
def test_close_open_closes_every_open_deficiency_and_nothing_else(tmp_path, reason):
    db, _ = world(tmp_path)
    sweep(db, T0 + 500, variant_name="V1")
    cam = lineage.digest(db, "room", "camera", "cam-a")
    (row,) = [r for r in rows(db) if r["scope_digest"] == cam]
    with store.write(db):
        pid = draft(db, cam, lineage.digest(db, "room"), row["id"], to_index=3, segment_start=0)
        advance(db, pid, "experimenting")
        db.execute("UPDATE mcs_deficiencies SET status='closed', closed_at=?, close_reason='no_longer_holds' "
                   "WHERE id=?", (T0 + 550, row["id"]))          # a closed one, with a proposal resting on it
    before = rows(db)
    still = [r for r in before if r["status"] == "open"]
    assert len(still) >= 2
    proposals = db.execute("SELECT * FROM mcs_proposals ORDER BY id").fetchall()
    profiles = db.execute("SELECT * FROM mcs_profiles").fetchall()
    with store.write(db):
        assert diagnose.close_open(db, T0 + 900, reason) == len(still)
    after = {r["id"]: r for r in rows(db)}
    for r in before:
        if r["status"] == "open":
            assert {**r, "status": "closed", "closed_at": T0 + 900, "close_reason": reason} == after[r["id"]]
        else:
            assert after[r["id"]] == r                             # a closed one keeps its reason and time
    assert diagnose.open(db) == []
    assert db.execute("SELECT * FROM mcs_proposals ORDER BY id").fetchall() == proposals
    assert db.execute("SELECT * FROM mcs_profiles").fetchall() == profiles
    with store.write(db):
        assert diagnose.close_open(db, T0 + 901, reason) == 0


def test_close_open_refuses_an_unknown_reason_and_a_call_outside_a_transaction(tmp_path):
    db, _ = world(tmp_path)
    sweep(db, T0 + 500, variant_name="V1")
    before = rows(db)
    with store.write(db):
        for bad in ("off", "reverted", None, ""):
            with pytest.raises(ValueError, match="close reason"):
                diagnose.close_open(db, T0 + 900, bad)
    assert not db.in_transaction
    with pytest.raises(RuntimeError, match="transaction"):
        diagnose.close_open(db, T0 + 900, "setting_off")
    assert rows(db) == before and all(r["status"] == "open" for r in before)


def test_close_open_on_a_file_without_the_wave_4_tables_closes_nothing(tmp_path):
    db, _ = world(tmp_path)
    db.execute("DROP TABLE mcs_profiles")                         # what present_w4 looks for
    assert not lineage.present_w4(db)
    with store.write(db):
        assert diagnose.close_open(db, T0 + 900, "setting_off") == 0


# ---- a candidate equal to the value in force, with no proposal on its deficiency (Correction 48) ---------------------

@pytest.mark.parametrize("period, readings", [(10, 250), (50, 200)])
def test_a_candidate_the_owner_s_rollback_put_in_force_closes_and_a_new_one_opens_only_through_the_gate(
        tmp_path, period, readings):
    """(1) An applied 0.20 survives a confirmed change of its scope: the old deficiency closes `segment_ended` and the
    profile stays in force. (2) In the new segment a deficiency opens with 0.20 in force and names 0.10. (3) The owner
    rolls the old proposal back: 0.10 is in force, equal to the new deficiency's candidate, with no proposal on it.
    The next sweep closes it `no_longer_holds` whatever its odds (the coordinator's rule, not ruled by the critic): where
    the odds against 0.10 no longer hold (readings at about 0.10) and where they still exceed the band (readings at
    about 0.02), where the build before it re-named the candidate from the live counts without the opening gate (the
    looser gate of Q10). (4) A new deficiency opens only at a sweep where the gate opens against 0.10 and
    change_allowed permits its candidate (the owner's cooldown first)."""
    db, w, scope, epoch, row = _opened(tmp_path)
    _retain(db)
    measure = json.loads(row["measure"])
    with store.write(db):
        pid = draft(db, scope, epoch, row["id"], to_index=3, a=measure["a"], b=measure["b"],
                    segment_start=measure["segment_start"])
        advance(db, pid, "experimenting", "supported", "approved", "applied")
    seq = w.add("room", "camera", "cam-a", 0)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                   "VALUES('room', 'camera:cam-a', ?, NULL, ?, 1)", (seq, T0 + 600))
    for i in range(readings):
        w.add("room", "camera", "cam-a", int(i % period == 0))
    sweep(db, T0 + 700, variant_name="V1")
    assert _deficiency(db, row["id"])[:2] == ("closed", "segment_ended")
    (new,) = [r for r in rows(db) if r["scope_digest"] == scope and r["status"] == "open"]
    assert json.loads(new["measure"])["to_index"] == 1
    assert plasticity.table(db, variant_name="V1")["scopes"][scope].posterior.in_force == 3     # (1), (2)
    with store.write(db):
        advance(db, pid, "rolled_back", by="owner")
    post = plasticity.table(db, variant_name="V1")["scopes"][scope].posterior
    assert post.in_force == 1                                                                  # (3)
    assert db.execute("SELECT count(*) FROM mcs_proposals WHERE deficiency_id=?", (new["id"],)).fetchone()[0] == 0
    assert plasticity.closes(post) == (period == 10)
    opened_at = None
    for i in range(40):                                                                       # (3), (4)
        t = T0 + 800 + i
        now = plasticity.table(db, variant_name="V1")["scopes"][scope]
        named = plasticity.candidate(db, scope, variant_name="V1")
        allowed = named is not None and homeostasis.change_allowed(db, scope, t, row=now,
                                                                    to_index=named.to_index)["allowed"]
        sweep(db, t, variant_name="V1")
        assert _deficiency(db, new["id"])[:2] == ("closed", "no_longer_holds")
        opened = [r for r in _of(db, scope) if r["status"] == "open"]
        assert bool(opened) == allowed
        if opened:
            assert plasticity.opens(now.posterior) and now.posterior.in_force == 1
            assert opened[0]["id"] != new["id"] and json.loads(opened[0]["measure"])["to_index"] == named.to_index != 1
            opened_at = i
            break
        w.add("room", "camera", "cam-a", int(i % period == 0))
    assert (opened_at is not None) == (period == 50)


# ---- Correction 48: a regret rollback closes its deficiency; the cooldown; who wrote a rollback ----------------------

def _applied(tmp_path):
    """The noisy world swept once, promoted, and cam-a's named candidate applied: (db, w, scope, its deficiency)."""
    db, w, scope, epoch, row = _opened(tmp_path)
    _retain(db)
    measure = json.loads(row["measure"])
    with store.write(db):
        pid = draft(db, scope, epoch, row["id"], to_index=measure["to_index"], a=measure["a"], b=measure["b"],
                    segment_start=measure["segment_start"])
        advance(db, pid, "experimenting", "supported", "approved", "applied")
    return db, w, scope, row


def _regret(db, scope, now):
    """The sentinel's regret rollback of the scope's applied value, through sentinel.enforce."""
    from neuroscifi.mcs import sentinel
    revision, value = db.execute("SELECT revision, value_index FROM mcs_profiles WHERE scope_digest=? "
                                 "ORDER BY revision DESC LIMIT 1", (scope,)).fetchone()
    finding = sentinel.Finding("regret", None, scope, 3.0, 2.0, revision, value)
    assert sentinel.enforce(db, [finding], now)["rolled_back"] == 1


def _revision(db, scope, by, state="rolled_back"):
    """A revision to the default (a rollback, or `state`) written by `by` with the scope's counts now (as lifecycle._revise and the
    sentinel store them), the state version moved as the writers move it."""
    from _w4_rows import _PROFILE
    row = plasticity.table(db, variant_name="V1")["scopes"][scope]
    with store.write(db):
        nxt = db.execute("SELECT max(revision) + 1, epoch_digest FROM mcs_profiles WHERE scope_digest=?",
                         (scope,)).fetchone()
        db.execute(_PROFILE, (scope, nxt[1], plasticity.PARAMETER, nxt[0], plasticity.DEFAULT, state, None,
                              T0 + 650, store.state_version(db),
                              json.dumps({"a": row.a, "b": row.b, "segment_start": row.segment_start},
                                         separators=(",", ":")), by))
        store.bump_state_version(db)


def _add(w, n):
    for i in range(n):                                         # cam-a keeps reading at about 0.30
        w.add("room", "camera", "cam-a", int(i % 10 < 3))


def _of(db, scope):
    return [r for r in rows(db) if r["scope_digest"] == scope]


def test_a_regret_rollback_closes_its_deficiency_and_the_scope_opens_again_only_after_the_cooldown(tmp_path):
    db, w, scope, row = _applied(tmp_path)
    _regret(db, scope, T0 + 650)
    others = [r for r in rows(db) if r["scope_digest"] != scope]
    store.set_config(db, {"mcs_plasticity": "shadow"}, T0 + 660)
    unwritten = rows(db)
    assert sweep(db, T0 + 670, variant_name="V1")["closed"] == 1 and rows(db) == unwritten   # would close
    store.set_config(db, {"mcs_plasticity": "propose"}, T0 + 680)
    out = sweep(db, T0 + 700, variant_name="V1")
    (closed,) = _of(db, scope)
    assert (closed["status"], closed["close_reason"], closed["closed_at"]) == ("closed", "rolled_back", T0 + 700)
    assert closed["measure"] == row["measure"] and out["opened"] == 0      # re-named nothing, opened nothing
    assert [r for r in rows(db) if r["scope_digest"] != scope] == others
    snapshot = rows(db)
    assert sweep(db, T0 + 710, variant_name="V1")["closed"] == 0 and rows(db) == snapshot
    cooldown = registry.ENVELOPE.cooldown
    _add(w, cooldown - 1)
    assert plasticity.candidate(db, scope, variant_name="V1") is not None    # the gate is wide open ...
    sweep(db, T0 + 720, variant_name="V1")
    assert len(_of(db, scope)) == 1                                           # ... and nothing opens in the cooldown
    _add(w, 1)
    sweep(db, T0 + 730, variant_name="V1")
    (new,) = [r for r in _of(db, scope) if r["status"] == "open"]
    now = plasticity.table(db, variant_name="V1")["scopes"][scope]
    named = plasticity.candidate(db, scope, variant_name="V1")
    assert json.loads(new["measure"]) == {"a": now.a, "b": now.b, "segment_start": now.segment_start,
                                          "to_index": named.to_index, "variant": "V1"}
    sweep(db, T0 + 740, variant_name="V1")                           # opened after the rollback: it stays
    assert [r["status"] for r in _of(db, scope) if r["id"] == new["id"]] == ["open"]


@pytest.mark.parametrize("by", ["owner", "integrity", "lifecycle"])
def test_an_owner_or_integrity_rollback_closes_nothing_and_holds_back_for_the_cooldown_or_the_dwell(tmp_path, by):
    """The owner's rollback: the cooldown (32 readings). One by `integrity` or `lifecycle`: the dwell (8) alone."""
    db, w, scope, row = _applied(tmp_path)
    _revision(db, scope, by)
    sweep(db, T0 + 700, variant_name="V1")
    (still,) = _of(db, scope)
    assert still["status"] == "open"                         # the owner's: excluded at once and re-named; never closed
    with store.write(db):
        assert diagnose.close_open(db, T0 + 701, "no_longer_holds", scope=scope) == 1
    wait = registry.ENVELOPE.cooldown if by == "owner" else registry.ENVELOPE.dwell
    _add(w, wait - 1)
    assert plasticity.candidate(db, scope, variant_name="V1") is not None    # the gate is open ...
    sweep(db, T0 + 720, variant_name="V1")
    assert [r for r in _of(db, scope) if r["status"] == "open"] == []         # ... and nothing opens yet
    _add(w, 1)
    sweep(db, T0 + 730, variant_name="V1")
    assert len([r for r in _of(db, scope) if r["status"] == "open"]) == 1


def test_a_reset_holds_a_new_deficiency_back_for_the_dwell_and_an_open_one_goes_on(tmp_path):
    """The dwell follows any revision, here a reset by the lifecycle: the deficiency already open follows its counts
    as before, and once it is closed nothing new opens for 8 readings."""
    db, w, scope, row = _applied(tmp_path)
    from _w4_rows import _PROFILE
    t = plasticity.table(db, variant_name="V1")["scopes"][scope]
    with store.write(db):
        nxt, epoch = db.execute("SELECT max(revision) + 1, epoch_digest FROM mcs_profiles WHERE scope_digest=?",
                                (scope,)).fetchone()
        db.execute(_PROFILE, (scope, epoch, plasticity.PARAMETER, nxt, plasticity.DEFAULT, "reset", None, T0 + 690,
                              store.state_version(db), json.dumps({"a": t.a, "b": t.b, "segment_start": t.segment_start},
                                                                  separators=(",", ":")), "lifecycle"))
    _add(w, 1)
    sweep(db, T0 + 700, variant_name="V1")
    (still,) = _of(db, scope)
    measure = json.loads(still["measure"])
    assert still["status"] == "open" and measure["a"] + measure["b"] == t.a + t.b + 1   # followed, not held back
    with store.write(db):
        diagnose.close_open(db, T0 + 706, "no_longer_holds", scope=scope)
    _add(w, registry.ENVELOPE.dwell - 2)                     # dwell - 1 readings since the reset in all
    assert plasticity.candidate(db, scope, variant_name="V1") is not None
    sweep(db, T0 + 720, variant_name="V1")
    assert [r for r in _of(db, scope) if r["status"] == "open"] == []
    _add(w, 1)
    sweep(db, T0 + 730, variant_name="V1")
    assert len([r for r in _of(db, scope) if r["status"] == "open"]) == 1


@pytest.mark.parametrize("by", ["sentinel", "integrity"])
def test_a_revision_of_an_earlier_segment_holds_nothing_back(tmp_path, by):
    db, w, scope, row = _applied(tmp_path)
    if by == "sentinel":
        _regret(db, scope, T0 + 650)
    else:
        _revision(db, scope, by)
        with store.write(db):
            diagnose.close_open(db, T0 + 651, "no_longer_holds", scope=scope)
    seq = w.add("room", "camera", "cam-a", 1)
    with store.write(db):
        db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                   "VALUES('room', 'camera:cam-a', ?, NULL, ?, 1)", (seq, T0 + 660))
    for i in range(20):                                     # fewer than the cooldown, more than the dwell, in all
        w.add("room", "camera", "cam-a", int(i % 2 == 0))
    sweep(db, T0 + 700, variant_name="V1")
    assert plasticity.candidate(db, scope, variant_name="V1") is not None
    reason = "rolled_back" if by == "sentinel" else "no_longer_holds"
    assert sorted((r["status"], r["close_reason"] or "") for r in _of(db, scope)) == [("closed", reason), ("open", "")]


def test_the_regret_rule_of_exclusions_counts_the_sentinel_alone(tmp_path):
    db, scope, epoch = _scope(tmp_path)
    with store.write(db):
        did = deficiency(db, scope, epoch)
        for k, by in enumerate(("integrity", "integrity", "sentinel")):
            pid = draft(db, scope, epoch, did, key=k == 0)
            advance(db, pid, "experimenting", "supported", "approved", "applied")
            advance(db, pid, "rolled_back", by=by)
    assert plasticity.exclusions(db, scope, 2) == set()          # one regret rollback; the integrity ones count not
    with store.write(db):
        pid = draft(db, scope, epoch, did, key=False)
        advance(db, pid, "experimenting", "supported", "approved", "applied")
        advance(db, pid, "rolled_back", by="sentinel")
    assert plasticity.exclusions(db, scope, 2) == {3}


def test_close_open_with_a_scope_closes_that_scope_s_alone_and_takes_rolled_back(tmp_path):
    db, _ = world(tmp_path)
    sweep(db, T0 + 500, variant_name="V1")
    cam = lineage.digest(db, "room", "camera", "cam-a")
    before = rows(db)
    assert len(before) >= 2
    with store.write(db):
        assert diagnose.close_open(db, T0 + 900, "rolled_back", scope=cam) == 1
        assert diagnose.close_open(db, T0 + 901, "rolled_back", scope=cam) == 0
        assert diagnose.close_open(db, T0 + 901, "rolled_back", scope="0" * 16) == 0
        with pytest.raises(ValueError, match="digest"):
            diagnose.close_open(db, T0 + 901, "rolled_back", scope=("room", "camera", "cam-a"))
    after = {r["id"]: r for r in rows(db)}
    for r in before:
        want = {**r, "status": "closed", "closed_at": T0 + 900, "close_reason": "rolled_back"} \
            if r["scope_digest"] == cam else r
        assert after[r["id"]] == want


# ---- a clock behind a stored time never makes a close, an update or an opening raise ----------------------------------

@pytest.mark.parametrize("reason", ["no_longer_holds", "segment_ended", "mechanism_reverted", "no_candidate",
                                    "rolled_back"])
def test_a_clock_behind_the_opening_closes_at_the_opening(tmp_path, reason):
    if reason == "rolled_back":
        db, w, scope, _ = _applied(tmp_path)
    else:
        db, w, scope, *_ = _opened(tmp_path)
    if reason == "rolled_back":
        _regret(db, scope, T0 + 650)
    elif reason == "no_longer_holds":
        scope = lineage.digest(db, "room", "word", SPARSE)
        for i in range(240):
            w.add("room", "word", SPARSE, int(i % 10 == 0))
    elif reason == "segment_ended":
        seq = w.add("room", "camera", "cam-a", 1)
        with store.write(db):
            db.execute("INSERT INTO changepoints(epoch, scope, since_seq, pending_id, created_at, confirmed) "
                       "VALUES('room', 'camera:cam-a', ?, NULL, ?, 1)", (seq, T0 + 550))
    elif reason == "mechanism_reverted":
        _retain(db, "revert", T0 + 600)
    else:
        (did,) = [r["id"] for r in _of(db, scope)]
        with store.write(db):
            for to_index in (0, 2, 3, 4):
                pid = draft(db, scope, lineage.digest(db, "room"), did, to_index=to_index, segment_start=0, key=False)
                advance(db, pid, "experimenting", "unsupported")
    (before,) = [r for r in _of(db, scope) if r["status"] == "open"]
    assert before["opened_at"] == T0 + 500
    sweep(db, T0 + 1, variant_name="V1")                       # the clock is now behind the opening
    (after,) = [r for r in _of(db, scope) if r["id"] == before["id"]]
    assert (after["status"], after["close_reason"], after["closed_at"]) == ("closed", reason, T0 + 500)


def test_a_clock_behind_the_stored_times_neither_stops_an_update_nor_an_opening_nor_close_open(tmp_path):
    db, w, scope, _, row = _opened(tmp_path)
    w.add("room", "camera", "cam-a", 1)
    out = sweep(db, T0 + 1, variant_name="V1")                 # an update of a measure, behind the opening
    assert out["updated"] >= 1 and json.loads(_of(db, scope)[0]["measure"])["a"] == json.loads(row["measure"])["a"] + 1
    with store.write(db):
        assert diagnose.close_open(db, T0 + 2, "setting_off", scope=scope) == 1
    assert _of(db, scope)[0]["closed_at"] == T0 + 500                   # never moved backwards
    sweep(db, T0 + 3, variant_name="V1")                       # an opening before every stored time
    assert [r["opened_at"] for r in _of(db, scope) if r["status"] == "open"] == [T0 + 3]
    still = len(diagnose.open(db))
    with store.write(db):
        assert diagnose.close_open(db, T0 + 1, "mechanism_reverted") == still >= 2
    assert diagnose.open(db) == []
    assert {r["closed_at"] for r in rows(db) if r["close_reason"] == "mechanism_reverted"} >= {T0 + 3, T0 + 500}


# ---- the resolver's reads without a lookup: store.plasticity_mode and "no such table" -------------------------------

def _outcome(read, db):
    try:
        return "value", read(db)
    except Exception as exc:                    # noqa: BLE001 - compared, type and text, between the two readers
        return type(exc), str(exc)


def test_plasticity_mode_is_the_settings_value_in_every_case(tmp_path):
    import random
    db = create(tmp_path / "settings.sqlite", observe=False)
    base =json.loads(db.execute("SELECT value FROM meta WHERE key='config'").fetchone()[0])

    def put(text):
        db.execute("UPDATE meta SET value=? WHERE key='config'", (text,))

    values = ["off", "shadow", "propose", "apply", "Off", "", " off", None, True, False, 0, 1, 1.5, [], ["off"],
              {"mode": "off"}, "propose\u0000"]
    cases = [json.dumps({**base, "mcs_plasticity": v}) for v in values]
    cases += [json.dumps({k: v for k, v in base.items() if k != "mcs_plasticity"}),        # absent: the default
              '{"mcs_plasticity": "off", "mcs_plasticity": "propose"}',                    # a repeated key
              '{"mcs_plasticity": "propose", "quiet": NaN}', "[]", '"propose"', "3", "null", "{", "", "not json",
              json.dumps({**base, "mcs_plasticity": "propose", "quiet": "no", "max_consolidated_rows": -1,
                          "artifact_adapters": [1, 2], "broadcast": {"x": 1}, "evidence_ttl_seconds": "never"})]
    rng = random.Random(48)
    others = [None, True, False, 0, -1, 1.5, "x", "on", "off", [], [1], {}, {"a": 1}, 10**30]
    for _ in range(500):
        row = {k: (v if rng.random() < .6 else rng.choice(others)) for k, v in base.items() if rng.random() < .9}
        row.update({f"unknown_{rng.randrange(5)}": rng.choice(others)} if rng.random() < .3 else {})
        if rng.random() < .8:
            row["mcs_plasticity"] = rng.choice(values + ["propose", "shadow", "off"] * 3)
        cases.append(json.dumps(row))
    for text in cases:
        put(text)
        assert _outcome(store.plasticity_mode, db) == _outcome(lambda d: store.config(d).mcs_plasticity, db), text
    db.execute("DELETE FROM meta WHERE key='config'")                                       # no row: NotFound
    assert _outcome(store.plasticity_mode, db) == _outcome(lambda d: store.config(d).mcs_plasticity, db)
    assert _outcome(store.plasticity_mode, db)[0] is store.NotFound


@pytest.mark.parametrize("missing", ["mcs_profiles", "improvement_ledger"])
def test_a_file_without_the_tables_has_nothing_in_force(tmp_path, missing):
    db, *_ = _profiled(tmp_path)
    assert plasticity.profiles(db, "room", roots=ROOTS) is not None
    db.execute(f"DROP TABLE {missing}")
    assert plasticity.profiles(db, "room", roots=ROOTS) is None and plasticity.profiles(db, "room") is None
    assert plasticity._in_force(db, plasticity.PLASTICITY_CAPABILITY) == {}
    assert plasticity.active(db, CAP) == (missing == "mcs_profiles")       # active() is the ledger's alone


class _Locked:
    """A connection whose reads of `table` fail as a locked or damaged file does (any other OperationalError)."""
    def __init__(self, db, table, error):
        self.db, self.table, self.error = db, table, error
        self.OperationalError = db.OperationalError
        self.in_transaction = db.in_transaction

    def execute(self, sql, *args):
        if f"FROM main.{self.table}" in sql:
            raise self.error
        return self.db.execute(sql, *args)


@pytest.mark.parametrize("table", ["mcs_profiles", "improvement_ledger"])
@pytest.mark.parametrize("error", [sqlite3.OperationalError("database is locked"),
                                   sqlite3.OperationalError("no such table: something_else"),
                                   sqlite3.OperationalError("no such table: mcs_profiles"),
                                   sqlite3.OperationalError("no such table: temp.mcs_profiles"),
                                   sqlite3.OperationalError("disk I/O error")])
def test_any_other_database_error_of_those_reads_is_raised(tmp_path, table, error):
    db, *_ = _profiled(tmp_path)
    with pytest.raises(sqlite3.OperationalError) as raised:
        plasticity.profiles(_Locked(db, table, error), "room", roots=ROOTS)
    assert raised.value is error


# ---- round 3c: a later revision neither cuts a cooldown short nor hides a regret rollback; main's tables by name ----

def test_an_owner_reset_after_a_regret_rollback_neither_keeps_the_deficiency_open_nor_shortens_the_cooldown(tmp_path):
    """The reviewer's sequence (rv_4a4/p5_rules.py): a regret rollback, 5 readings, then an owner's reset, all before
    the next sweep. The deficiency still closes `rolled_back`, and nothing opens until 32 readings after the rollback
    (the reset's dwell of 8 would have let one open after 13)."""
    db, w, scope, row = _applied(tmp_path)
    _regret(db, scope, T0 + 650)
    _add(w, 5)
    _revision(db, scope, "owner", state="reset")
    sweep(db, T0 + 700, variant_name="V1")
    (closed,) = _of(db, scope)
    assert (closed["id"], closed["status"], closed["close_reason"]) == (row["id"], "closed", "rolled_back")
    _add(w, registry.ENVELOPE.cooldown - 1 - 5)               # 31 readings since the rollback, 26 since the reset
    assert plasticity.candidate(db, scope, variant_name="V1") is not None
    sweep(db, T0 + 720, variant_name="V1")
    assert [r for r in _of(db, scope) if r["status"] == "open"] == []
    _add(w, 1)
    sweep(db, T0 + 730, variant_name="V1")
    (new,) = [r for r in _of(db, scope) if r["status"] == "open"]
    sweep(db, T0 + 740, variant_name="V1")           # opened after the rollback: the rollback never closes it
    assert [r["status"] for r in _of(db, scope) if r["id"] == new["id"]] == ["open"]


def test_a_dwell_after_the_cooldown_still_holds_back(tmp_path):
    """Both rules at once: a regret rollback, 30 readings, then a lifecycle reset: the cooldown ends at 32 readings
    after the rollback, the dwell at 8 after the reset (38 after the rollback); nothing opens before the later."""
    db, w, scope, row = _applied(tmp_path)
    _regret(db, scope, T0 + 650)
    _add(w, 30)
    _revision(db, scope, "lifecycle", state="reset")
    _add(w, registry.ENVELOPE.dwell - 1)
    sweep(db, T0 + 720, variant_name="V1")
    assert [r for r in _of(db, scope) if r["status"] == "open"] == []
    _add(w, 1)
    sweep(db, T0 + 730, variant_name="V1")
    assert len([r for r in _of(db, scope) if r["status"] == "open"]) == 1


def test_a_temp_or_attached_table_of_the_same_name_is_never_read(tmp_path):
    db, *_ = _profiled(tmp_path)
    want = plasticity.profiles(db, "room", roots=ROOTS)
    assert want is not None
    db.execute("CREATE TEMP TABLE mcs_profiles AS SELECT * FROM main.mcs_profiles WHERE 0")    # hides nothing
    db.execute("CREATE TEMP TABLE improvement_ledger AS SELECT * FROM main.improvement_ledger WHERE 0")
    db.execute("CREATE TEMP TABLE mcs_deficiencies AS SELECT * FROM main.mcs_deficiencies WHERE 0")
    assert plasticity.profiles(db, "room", roots=ROOTS) == want and plasticity.profiles(db, "room") == want
    assert len(diagnose.open(db)) == db.execute(
        "SELECT count(*) FROM main.mcs_deficiencies WHERE status='open'").fetchone()[0] >= 1      # main's rows
    for table in ("mcs_profiles", "improvement_ledger", "mcs_deficiencies"):
        db.execute(f"DROP TABLE temp.{table}")
    other = tmp_path / "other.sqlite"
    db.execute("ATTACH DATABASE ? AS other", (str(other),))
    db.execute("CREATE TABLE other.mcs_profiles AS SELECT * FROM main.mcs_profiles")
    db.execute("DROP TABLE main.mcs_profiles")                 # main has none: the attached file's is not read
    assert plasticity.profiles(db, "room", roots=ROOTS) is None and plasticity.profiles(db, "room") is None


# ---- Correction 48 Q11: nothing opens and nothing is re-named while the mechanism is not active -----------------------

@pytest.mark.parametrize("how", ["off", "shadow", "reverted", "never promoted"])
def test_nothing_opens_while_the_mechanism_is_not_active_and_everything_once_it_is(tmp_path, how):
    db, _ = world(tmp_path, mode=how if how in ("off", "shadow") else "propose", promoted=how != "never promoted")
    if how == "reverted":
        _retain(db, "revert", T0 + 2)
    want = should_open(db)
    assert want and not plasticity.active(db, CAP)                       # the gate is open on every such scope
    seen = []
    out = sweep(db, T0 + 500, variant_name="V1", closed=lambda *a: seen.append(a) or False)
    assert out["opened"] == 0 and rows(db) == [] and seen == []
    store.set_config(db, {"mcs_plasticity": "propose"}, T0 + 600)
    _retain(db, at=T0 + 601)
    assert plasticity.active(db, CAP)
    assert sweep(db, T0 + 700, variant_name="V1")["opened"] == len(want) == len(rows(db))


def test_an_open_deficiency_is_not_re_named_while_not_active_and_the_stand_down_closes_it(tmp_path):
    """Q11: "names no candidate" while not active. Deficiencies open on an individual never promoted (a restored copy,
    say), one whose candidate was refuted and one whose candidate is the default, the value in force while not active,
    keep them at the sweep (the coordinator's closing of a candidate equal to the value in force is not applied
    either); the lifecycle's pass closes both with the stand-down's word (`mechanism_reverted`: the setting is
    `propose`, lifecycle._stand_down_reason)."""
    db, _ = world(tmp_path, promoted=False)
    scope, epoch = lineage.digest(db, "room", "camera", "cam-a"), lineage.digest(db, "room")
    row = plasticity.table(db, variant_name="V1")["scopes"][scope]
    other = lineage.digest(db, "room", "camera", "cam-b")
    theirs = plasticity.table(db, variant_name="V1")["scopes"][other]
    with store.write(db):
        did = deficiency(db, scope, epoch, a=row.a, b=row.b, segment_start=row.segment_start, to_index=3)
        advance(db, draft(db, scope, epoch, did, to_index=3, segment_start=row.segment_start), "experimenting",
                "unsupported")
        at_c = deficiency(db, other, epoch, a=theirs.a, b=theirs.b, segment_start=theirs.segment_start,
                          to_index=theirs.posterior.in_force)
    assert 3 in plasticity.exclusions(db, scope, row.segment_start) and not plasticity.closes(theirs.posterior)
    sweep(db, T0 + 500, variant_name="V1")
    assert _deficiency(db, did) == ("open", None, {"a": row.a, "b": row.b, "segment_start": row.segment_start,
                                                    "to_index": 3, "variant": "V1"})
    assert _deficiency(db, at_c)[:2] == ("open", None)
    lifecycle.step(db, T0 + 501, variant_name="V1")
    assert _deficiency(db, did)[:2] == _deficiency(db, at_c)[:2] == ("closed", "mechanism_reverted")
    _retain(db, at=T0 + 600)                                              # promoted: the same staging is re-named
    with store.write(db):
        did = deficiency(db, scope, epoch, a=row.a, b=row.b, segment_start=row.segment_start, to_index=3)
    sweep(db, T0 + 700, variant_name="V1")
    status, _, measure = _deficiency(db, did)
    assert status == "open" and measure["to_index"] != 3


# ---- Correction 48 Q2: no deficiency opens where the scope is held or change_allowed refuses its candidate ------------

def _hold(db, target, by, reason, scope=None):
    import secrets
    from neuroscifi.mcs import contracts
    ident = contracts.HOLD_ID_PREFIX + secrets.token_hex(contracts.HOLD_ID_HEX // 2)
    with store.write(db):
        db.execute("INSERT INTO mcs_holds(id, target, capability, scope_digest, at, by, reason, cleared_at, cleared_by) "
                   "VALUES(?,?,?,?,?,?,?,NULL,NULL)",
                   (ident, target, None if target == "all" else CAP, scope, T0 + 400, by, reason))
    return ident


def _clear(db, ident):
    with store.write(db):
        db.execute("UPDATE mcs_holds SET cleared_at=?, cleared_by='owner' WHERE id=?", (T0 + 800, ident))


@pytest.mark.parametrize("kind", ["sentinel_scope", "sentinel_capability", "sentinel_all", "owner_pause"])
def test_a_held_scope_opens_nothing_an_open_one_goes_on_and_the_rest_open(tmp_path, kind):
    db, w = world(tmp_path)
    cam, other = (lineage.digest(db, "room", "camera", r) for r in NOISY)
    want = should_open(db)
    assert {cam, other} <= set(want)
    target, by, reason = {"sentinel_scope": ("scope", "sentinel", "reversals"),
                          "sentinel_capability": ("capability", "sentinel", "change_rate"),
                          "sentinel_all": ("all", "sentinel", "registry_integrity"),
                          "owner_pause": ("capability", "owner", "owner_pause")}[kind]
    ident = _hold(db, target, by, reason, cam if target == "scope" else None)
    out = sweep(db, T0 + 500, variant_name="V1")
    held = {cam} if target == "scope" else set(want)
    assert {r["scope_digest"] for r in rows(db)} == set(want) - held and out["opened"] == len(want) - len(held)
    if target == "scope":                                     # one opened beside it, on the same pass, still follows
        (theirs,) = _of(db, other)
        w.add("room", "camera", "cam-b", 1)
        _hold(db, "scope", "sentinel", "reversals", other)
        sweep(db, T0 + 600, variant_name="V1")
        status, _, measure = _deficiency(db, theirs["id"])
        assert status == "open" and measure["a"] == json.loads(theirs["measure"])["a"] + 1
        assert _of(db, cam) == []
    _clear(db, ident)
    sweep(db, T0 + 900, variant_name="V1")
    assert {cam} <= {r["scope_digest"] for r in rows(db) if r["status"] == "open"}


def _staged_proposals(db, scope, directions):
    """Terminal (`inconclusive`) proposals of the scope's current segment, one per direction (+1: from the default up
    to 3, -1: down to 0), named in that order at the last readings before now (the last at the count now), each on
    its own closed deficiency: they count in the budget and the reversal rule and exclude nothing. Returns the
    position of the first."""
    from _w4_rows import close
    row = plasticity.table(db, variant_name="V1")["scopes"][scope]
    epoch = lineage.digest(db, "room")
    with store.write(db):
        for k, d in enumerate(directions):
            to_index, a = 3 if d > 0 else 0, row.a - (len(directions) - 1 - k)
            did = deficiency(db, scope, epoch, a=a, b=row.b, segment_start=row.segment_start, to_index=to_index)
            advance(db, draft(db, scope, epoch, did, to_index=to_index, key=False, a=a, b=row.b,
                              segment_start=row.segment_start), "experimenting", "inconclusive")
            close(db, did)
    return row.a + row.b - (len(directions) - 1)


@pytest.mark.parametrize("limit, directions", [("budget", (1, 1, 1)), ("reversals", (1, -1))])
def test_a_refusal_by_the_budget_or_the_reversal_rule_opens_nothing_until_it_ends(tmp_path, limit, directions):
    db, w = world(tmp_path)
    cam = lineage.digest(db, "room", "camera", "cam-a")
    first = _staged_proposals(db, cam, directions)
    named = plasticity.candidate(db, cam, variant_name="V1")
    assert named is not None and named.to_index == 3
    refused = homeostasis.change_allowed(db, cam, T0 + 500, to_index=named.to_index)
    assert refused["reason"] == limit
    sweep(db, T0 + 500, variant_name="V1")
    assert [r for r in _of(db, cam) if r["status"] == "open"] == []
    assert lineage.digest(db, "room", "camera", "cam-b") in {r["scope_digest"] for r in rows(db) if r["status"] == "open"}
    window = registry.ENVELOPE.revision_window if limit == "budget" else registry.ENVELOPE.reversal_window
    for k in range(window):                                     # 10 readings a pass: the window ends well before
        t = T0 + 600 + k
        _add(w, 10)
        now = plasticity.table(db, variant_name="V1")["scopes"][cam]
        named = plasticity.candidate(db, cam, variant_name="V1")
        allowed = homeostasis.change_allowed(db, cam, t, row=now, to_index=named.to_index)["allowed"]
        sweep(db, t, variant_name="V1")
        assert bool([r for r in _of(db, cam) if r["status"] == "open"]) == allowed
        assert allowed == (now.a + now.b >= first + window)     # the first staged row leaves the window: only then
        if allowed:
            break
    assert allowed                                              # the refusal ended, at the full gate, and it opened


def test_closed_is_asked_once_per_scope_whose_gate_opens_with_its_row_and_candidate_and_decides_alone(tmp_path):
    db, _ = world(tmp_path)
    table = plasticity.table(db, variant_name="V1")["scopes"]
    want = should_open(db)
    cam = lineage.digest(db, "room", "camera", "cam-a")
    asked = []

    def closed(scope, row, to_index):
        asked.append((scope, row, to_index))
        return scope == cam

    out = sweep(db, T0 + 500, variant_name="V1", closed=closed)
    assert sorted(asked, key=lambda x: x[0]) == sorted(((s, table[s], want[s][0]) for s in want), key=lambda x: x[0])
    assert {r["scope_digest"] for r in rows(db)} == set(want) - {cam} and out["opened"] == len(want) - 1
    asked.clear()
    sweep(db, T0 + 501, variant_name="V1", closed=closed)        # only cam-a's gate is still asked: it is not open
    assert [s for s, _, _ in asked] == [cam]


@pytest.mark.parametrize("rule", ["dwell", "cooldown"])
def test_dwell_and_cooldown_are_refused_both_by_the_sweep_s_own_rule_and_by_closed(tmp_path, rule):
    db, w, scope, row = _applied(tmp_path)
    _revision(db, scope, "lifecycle" if rule == "dwell" else "owner")
    with store.write(db):
        diagnose.close_open(db, T0 + 701, "no_longer_holds", scope=scope)
    _add(w, getattr(registry.ENVELOPE, rule) - 1)
    named = plasticity.candidate(db, scope, variant_name="V1")
    assert named is not None
    assert homeostasis.change_allowed(db, scope, T0 + 720, to_index=named.to_index)["reason"] == rule
    for closed in (None, lambda *a: False):                    # the product's, and one that closes nothing
        sweep(db, T0 + 720, variant_name="V1", closed=closed)
        assert [r for r in _of(db, scope) if r["status"] == "open"] == []
    _add(w, 1)
    sweep(db, T0 + 730, variant_name="V1")
    assert len([r for r in _of(db, scope) if r["status"] == "open"]) == 1


def test_no_deficiency_opens_whose_candidate_would_be_the_value_in_force(tmp_path, monkeypatch):
    """The coordinator's rule (not ruled by the critic): 7.5's order never names the value in force (the bounds are
    the whole grid), so this guard is staged by a reader that names it."""
    db, _ = world(tmp_path)
    real = plasticity.candidate
    cam = lineage.digest(db, "room", "camera", "cam-a")

    def naming_c(db_, scope, **kw):
        named = real(db_, scope, **kw)
        if scope == cam and named is not None:
            import dataclasses
            return dataclasses.replace(named, to_index=named.from_index)
        return named

    monkeypatch.setattr(plasticity, "candidate", naming_c)
    out = sweep(db, T0 + 500, variant_name="V1")
    assert _of(db, cam) == [] and out["opened"] == len(should_open(db)) - 1 > 0
