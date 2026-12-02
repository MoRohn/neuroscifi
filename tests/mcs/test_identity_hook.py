"""ARCHITECTURE 7.8, 7.11, 7.12 and 13 (lane 4-B): the belief hook.

"No profile applied = today's arithmetic, bit for bit": in every state of the matrix that exists now (S1, S3 to S9,
and the mechanism reverted) a randomised script of events (_hook_script.py: drawn error rates, scope and mechanism
changes, confirmed and rejected, a linked epoch, copied samples, forgets of a reading, a partner and a consolidated
reading, the sweep's expiry) gives, after every step, the compute, explain, decide, detect_change and match_epochs
and the final tables that BEFORE's code (the last commit without the hook) gives on the same staged individual, read from git and run in a subprocess;
and every printed result equals the pinned baseline 3beb6b7's apart from the state version. With a profile in force
the belief is the registered formula's, computed independently; every other scope and epoch is unchanged; the
resolver is read once per assessment; a failure of the hook falls back to today's arithmetic and says so; a forget
of the scope's own reading, and a restore after it, give today's arithmetic back."""
from contextlib import closing
import io
import itertools
import json
import math
from pathlib import Path
import sqlite3
import subprocess
import tarfile

import pytest

from neuroscifi.instance import beliefs, checkpoints, evidence, executive, governance, imagine, information, store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.mcs import contracts, lineage, plasticity, registry
from neuroscifi.webcortex import strategies
import _before
import _hook_script as script
import _w4_rows as w4

HERE = Path(__file__).resolve().parent
BASELINE = "3beb6b7"                  # docs/mcs/BASELINE.md
# The last commit WITHOUT the hook (db9bc6e): the twin's other side. Never "HEAD": once this lane is committed, HEAD
# holds the hook, the twin would compare the hook with itself, and the bit-identity proof of ARCHITECTURE 13 would
# pass vacuously (test_before_is_code_without_the_hook guards it).
BEFORE = "db9bc6eea8775cb60a37c2282d4cf064a2b50458"
SEEDS = range(1, 9)
NONE_STATES = ("S1", "S3", "S4", "S4r", "S5", "S6", "S7", "S8", "S9")
T0 = w4.T0
GRID = registry.PARAMETERS[registry.READING_ERROR].grid


def _code(where, commit):
    packed = subprocess.run(["git", "-C", str(_before.ROOT), "archive", "--format=tar", commit, "src/neuroscifi"],
                            capture_output=True, check=True, timeout=120).stdout
    with tarfile.open(fileobj=io.BytesIO(packed)) as tar:
        tar.extractall(where, filter="data")
    return where / "src"


def _runs(where, commit, states):
    """The script run by `commit`'s code, with `commit`'s own tests/mcs/_w4_rows.py (its schema's rows)."""
    src = _code(where, commit)
    helpers = where / "helpers"
    helpers.mkdir()
    shown = subprocess.run(["git", "-C", str(_before.ROOT), "show", f"{commit}:tests/mcs/_w4_rows.py"],
                           capture_output=True, timeout=120)
    if shown.returncode == 0:
        (helpers / "_w4_rows.py").write_bytes(shown.stdout)
    (helpers / "_hook_script.py").write_bytes((HERE / "_hook_script.py").read_bytes())
    out = {}
    for seed in SEEDS:
        _before.run(src, where, helpers / "_hook_script.py", where / f"{seed}.json", seed, *states)
        out[seed] = json.loads((where / f"{seed}.json").read_text(encoding="utf-8"))
    return out


@pytest.fixture(scope="module")
def head(tmp_path_factory):
    """The script run by BEFORE's code (no hook), every state staged the same way."""
    return _runs(tmp_path_factory.mktemp("head"), BEFORE, (*NONE_STATES, "ON"))


def test_before_is_code_without_the_hook():
    """The twin's other side must not hold the hook, whatever HEAD is."""
    for name in ("beliefs", "executive"):
        text = subprocess.run(["git", "-C", str(_before.ROOT), "show", f"{BEFORE}:src/neuroscifi/instance/{name}.py"],
                              capture_output=True, check=True, timeout=120, text=True).stdout
        assert "_terms_in_force" not in text and "install_benchmark_resolver" not in text and "def wanted" not in text


@pytest.fixture(scope="module")
def mine(tmp_path_factory):
    where = tmp_path_factory.mktemp("mine")
    return {seed: {state: script.run(where / f"{seed}-{state}.sqlite", seed, state) for state in (*NONE_STATES, "ON")}
            for seed in SEEDS}


def _without(value, keys):
    if isinstance(value, dict):
        return {k: _without(v, keys) for k, v in value.items() if k not in keys}
    if isinstance(value, list):
        return [_without(v, keys) for v in value]
    if isinstance(value, str) and value[:1] in "{[":
        try:
            return _without(json.loads(value), keys)
        except ValueError:
            return value
    return value


@pytest.mark.parametrize("state", NONE_STATES)
def test_every_state_without_a_profile_in_force_is_heads_arithmetic_bit_for_bit(head, mine, state):
    """S8 included: the forget of c0's own reading removes c0's profile before it computes its own revision
    (governance._remove), so no stored summary is computed with a profile that the forget takes."""
    for seed in SEEDS:
        assert mine[seed][state] == head[seed][state], (seed, state)
        assert not any("model" in json.dumps(row[3]) for row in mine[seed][state]["seen"])


def test_the_comparison_can_fail_a_profile_in_force_differs_from_head(head, mine):
    for seed in SEEDS:
        ours, theirs = mine[seed]["ON"], head[seed]["ON"]
        assert ours != theirs
        modelled = [row for row in ours["seen"] if row[2] == "compute" and row[1] == "desk" and "model" in row[3]]
        assert modelled and all(row[3]["model"] == {"profiles": [{"scope": "partner:p0", "parameter":
                                                                  registry.READING_ERROR, "value": GRID[3],
                                                                  "revision": 1}]}
                                and row[3]["legacy"] is None for row in modelled)


def test_the_script_meets_what_it_claims(mine):
    computes = [row[3] for seed in SEEDS for row in mine[seed]["S1"]["seen"] if row[2] == "compute"
                and "error" not in row[3]]
    assert any(r["confirmed_changes"] for r in computes) and any(r["linked_from"] for r in computes)
    assert any("mechanism" in r["segments"] for r in computes) and any(r["change"]["suspected"] for r in computes)
    assert any(r["evidence"].get("consolidated") for r in computes)
    assert any(r["evidence"]["duplicates_ignored"] for r in computes)


def test_every_state_without_a_profile_prints_what_the_pinned_baseline_prints(tmp_path_factory, mine):
    """3beb6b7 (schema 21) cannot hold a Wave 4 row, so it runs the script unstaged; every result read after each
    step is the same but for the state version (the staging's own writes move it)."""
    baseline = _runs(tmp_path_factory.mktemp("baseline"), BASELINE, ("S1",))
    for seed in SEEDS:
        expected = _without(baseline[seed]["S1"]["seen"], {"state_version"})
        for state in NONE_STATES:
            assert _without(mine[seed][state]["seen"], {"state_version", "mcs_removed"}) == expected, (seed, state)


# ---- a profile in force, staged by hand ------------------------------------------------------------------------------

def _individual(path):
    return store.create(path, T0)


def _add(db, epoch, channel, root, corrected, k=[0]):     # noqa: B006 - one counter for the whole module
    k[0] += 1
    action = k[0] % 2
    return evidence.observe(db, {"id": f"r{k[0]:06d}", "epoch": epoch, "channel": channel, "action": action,
                                 "bit": corrected ^ action, "root": root}, T0 + k[0])


def _in_force(db, epoch, channel, root, index, *, setting="propose"):
    """Promote the mechanism and apply `index` to the scope, as lifecycle.apply will (rows by hand, _w4_rows)."""
    store.set_config(db, {"mcs_plasticity": setting}, T0)
    if not plasticity.active(db, contracts.PLASTICITY_CAPABILITY) and setting == "propose":
        strategies.record(db, capability=contracts.PLASTICITY_CAPABILITY, level=2, change="M1", evidence={},
                          generalisation={}, regressions={}, cost={}, reproducibility={}, decision="retain",
                          decided_by="owner", now=T0)
    with store.write(db):
        scope, e = lineage.digest(db, epoch, channel, root), lineage.digest(db, epoch)
        pid = w4.draft(db, scope, e, w4.deficiency(db, scope, e, to_index=index), to_index=index)
        w4.advance(db, pid, "experimenting", "supported", "approved", "applied")
    return scope


@pytest.fixture
def room(tmp_path):
    """Epoch room: cameras c and d, partner p, two reference roots; epoch other: camera c."""
    db = _individual(tmp_path / "room.sqlite")
    evidence.start_epoch(db, "room", T0)
    evidence.start_epoch(db, "other", T0)
    pattern = [0, 0, 1, 0, 0, 0, 1, 0, 0, 0]
    for i, bit in enumerate(pattern * 2):
        _add(db, "room", "camera", "c", bit)
        _add(db, "room", "camera", "d", 1 - bit if i % 3 else bit)
        _add(db, "room", "word", "p", bit if i % 4 else 1 - bit)
        _add(db, "room", "reference", f"ref-{i % 2}", 0 if i % 5 else 1)
        _add(db, "other", "camera", "c", bit)
    yield db
    db.close()


def _brute(db, epoch, errors):
    """P(each hidden bit = 1) and the log evidence by enumerating every hidden bit (one mechanism segment, no change):
    w; one bit per camera root and partner; a fixture polarity per reference root (flip 0.15, error 0.10)."""
    rows = db.execute("SELECT channel, root, (bit + action) % 2 FROM evidence WHERE epoch=? AND consent='learn'",
                      (epoch,)).fetchall()
    scopes = sorted({(c, r) for c, r, _ in rows if c != "reference"})
    refs = sorted({r for c, r, _ in rows if c == "reference"})
    total, mass = 0.0, {"mechanism": 0.0, **{s: 0.0 for s in scopes}}
    for w in (0, 1):
        for bits in itertools.product((0, 1), repeat=len(scopes)):
            hidden = dict(zip(scopes, bits))
            p = 0.5 ** (1 + len(scopes))
            for c, r, y in rows:
                if c != "reference":
                    e = errors.get((c, r), 0.10)
                    p *= (1 - e) if y == w ^ hidden[(c, r)] else e
            for ref in refs:
                ys = [y for c, r, y in rows if c == "reference" and r == ref]
                p *= sum((0.85 if f == 0 else 0.15) * math.prod(0.9 if y == w ^ f else 0.1 for y in ys)
                         for f in (0, 1))
            total += p
            mass["mechanism"] += p * w
            for s in scopes:
                mass[s] += p * hidden[s]
    return math.log(total), {k: v / total for k, v in mass.items()}


@pytest.mark.parametrize("index", [0, 2, 3, 4])
def test_a_profile_in_force_gives_the_registered_formula_and_nothing_else_moves(room, tmp_path, index):
    db = room
    before = {e: beliefs.compute(db, e) for e in ("room", "other")}
    detected, matched = beliefs.detect_change(db, "other"), beliefs.match_epochs(db, "other")
    _in_force(db, "room", "camera", "c", index)
    e = GRID[index]
    after = beliefs.compute(db, "room")
    # the independent computation: every hidden bit enumerated, the profiled camera at the registered grid value
    log_z, p = _brute(db, "room", {("camera", "c"): e})
    assert _beliefs_log_evidence(db, "room") == pytest.approx(log_z, rel=1e-12, abs=1e-12)
    assert after["mechanism"]["p_inverted"] == pytest.approx(p["mechanism"], abs=1e-12)
    for (channel, root), group in ((("camera", "c"), "sensors"), (("camera", "d"), "sensors"),
                                   (("word", "p"), "partners")):
        assert after[group][root]["p_inverted"] == pytest.approx(p[(channel, root)], abs=1e-12)
    assert after["model"] == {"profiles": [{"scope": "camera:c", "parameter": registry.READING_ERROR, "value": e,
                                            "revision": 1}]}
    assert after["legacy"] is None and after["sensors"]["c"] != before["room"]["sensors"]["c"]
    # another epoch with the same camera root: untouched, bit for bit
    assert beliefs.compute(db, "other") == {**before["other"], "state_version": store.state_version(db)}
    assert beliefs.detect_change(db, "other") == detected
    assert beliefs.match_epochs(db, "other") == matched           # epoch matching stays on the shipped constants


def _beliefs_log_evidence(db, epoch):
    return beliefs._assess(db, epoch, detect=False, legacy=False)[1]["log_marginal"]


@pytest.mark.parametrize("index", [0, 2, 3, 4])
def test_the_log_evidence_of_a_lone_scope_is_the_registered_score_to_the_last_bit(tmp_path, index):
    """7.2: ln L_s(i) = ln 1/2 [(1-e)^a e^b + (1-e)^b e^a], computed here from the raw counts and the registry's grid
    value, with the belief path's operation order; the epoch's evidence adds the mechanism's ln 1/2 and its two
    equal assignments."""
    db = _individual(tmp_path / "lone.sqlite")
    evidence.start_epoch(db, "solo", T0)
    readings = [1, 1, 0, 1, 1, 1, 0, 1, 1, 1, 1, 0, 1]
    for bit in readings:
        _add(db, "solo", "camera", "c", bit)
    _in_force(db, "solo", "camera", "c", index)
    a, b, e = sum(readings), len(readings) - sum(readings), GRID[index]
    hit, miss = math.log1p(-e), math.log(e)
    x, y = b * hit + a * miss, a * hit + b * miss
    score = math.log(.5) + (max(x, y) + math.log1p(math.exp(-abs(x - y))))
    assert score == plasticity.scores(a, b)[index]
    assert _beliefs_log_evidence(db, "solo") == math.log(.5) + (score + math.log1p(1.0))


def test_the_resolver_is_read_once_per_assessment_never_per_reading(room, monkeypatch):
    _in_force(room, "room", "camera", "c", 3)
    calls = []
    real = plasticity.profiles
    monkeypatch.setattr(plasticity, "profiles", lambda db, epoch: calls.append(epoch) or real(db, epoch))
    for n in (0, 40):
        for _ in range(n):
            _add(room, "room", "camera", "c", 1)
        for function in (beliefs.compute, beliefs.explain, beliefs.detect_change):
            calls.clear()
            function(room, "room")
            assert calls == ["room"], function
        calls.clear()
        executive.decide(room, "room", T0 + 9e5)
        beliefs.match_epochs(room, "room")
        assert calls == ["room"]          # the policy's one assessment; epoch matching reads none
        calls.clear()
        beliefs.reading_probability(room, "room", "camera", "c")
        assert calls == ["room"]


def test_an_empty_map_changes_nothing_and_one_unit_in_the_last_place_changes_the_beliefs(room, monkeypatch,
                                                                                         tmp_path):
    """13: both representations of "no profile" give today's arithmetic, and the comparison sees one ulp."""
    shipped = {f.__name__: f(room, "room") for f in (beliefs.compute, beliefs.explain, beliefs.detect_change)}
    monkeypatch.setattr(plasticity, "profiles", lambda db, epoch: {})
    assert {f.__name__: f(room, "room") for f in (beliefs.compute, beliefs.explain, beliefs.detect_change)} == shipped
    tiny = _individual(tmp_path / "tiny.sqlite")       # small sums, where one ulp of a term reaches the beliefs
    evidence.start_epoch(tiny, "room", T0)
    for k, (channel, root, bit) in enumerate((("camera", "c", 1), ("camera", "c", 1), ("camera", "c", 0),
                                              ("reference", "r", 0), ("reference", "r", 0)), 1):
        evidence.observe(tiny, {"id": f"t{k}", "epoch": "room", "channel": channel, "action": k % 2,
                                "bit": bit ^ k % 2, "root": root}, T0 + k)
    monkeypatch.setattr(plasticity, "profiles", lambda db, epoch: None)
    today = beliefs.compute(tiny, "room")
    nudged = (beliefs._LOG_HIT, math.nextafter(beliefs._LOG_MISS, 0.0))
    monkeypatch.setattr(beliefs, "_bare_error", lambda pair: .1)        # the mutation: accept a nudged term
    beliefs.install_benchmark_resolver(lambda db, epoch: {("camera", "c"): nudged})
    assert _without(beliefs.compute(tiny, "room"), {"model", "legacy"}) != _without(today, {"legacy"})
    beliefs.install_benchmark_resolver(None)
    tiny.close()
    beliefs.install_benchmark_resolver(lambda db, epoch: {("camera", "c"): (beliefs._LOG_HIT, beliefs._LOG_MISS)})
    try:
        assert _without(beliefs.compute(room, "room"), {"model", "legacy"}) == _without(shipped["compute"], {"legacy"})
    finally:
        beliefs.install_benchmark_resolver(None)


@pytest.mark.parametrize("failure", ["raises", "not_a_map", "nan", "positive", "bad_key", "bare_pair", "off_grid",
                                     "default", "negative_index"])
def test_a_failing_hook_uses_todays_arithmetic_and_says_so(room, monkeypatch, failure, caplog):
    shipped = beliefs.compute(room, "room")

    def broken(db, epoch):
        if failure == "raises":
            raise sqlite3.DatabaseError("malformed")
        hit, miss = math.log1p(-.2), math.log(.2)
        return {"not_a_map": [("camera", "c")], "nan": {("camera", "c"): (math.nan, -1.0)},
                "positive": {("camera", "c"): (0.1, -1.0)}, "bad_key": {"camera:c": (-0.1, -2.3)},
                "bare_pair": {("camera", "c"): (hit, miss)},
                "off_grid": {("camera", "c"): plasticity.Profile(math.log1p(-.7), math.log(.7), 3, 1)},
                "default": {("camera", "c"): plasticity.Profile(*plasticity.terms(1), 1, 1)},
                "negative_index": {("camera", "c"): plasticity.Profile(hit, miss, -2, 1)}}[failure]
    monkeypatch.setattr(plasticity, "profiles", broken)
    out = beliefs.compute(room, "room")
    assert out.pop("model") == {"profiles": None, "error": out_error(failure)}
    assert out == shipped                             # legacy included: the arithmetic is today's
    assert beliefs.detect_change(room, "room") == {**shipped["change"],                    # said there too (LOW 3)
                                                   "model": {"profiles": None, "error": out_error(failure)}}
    assert "could not be read" in caplog.text


def out_error(failure):
    name = "DatabaseError" if failure == "raises" else "ValueError"
    return f"the noise profiles could not be read ({name}); these beliefs use the shipped reading error 0.1"


@pytest.mark.parametrize("forget", ["reading", "partner_scope"])
def test_a_forget_of_the_scopes_own_reading_and_a_restore_give_todays_arithmetic_back(tmp_path, forget):
    path = tmp_path / "f.sqlite"
    db = _individual(path)
    evidence.start_epoch(db, "room", T0)
    for i in range(30):
        _add(db, "room", "word", "pal", int(i % 4 == 0))
        _add(db, "room", "camera", "c", int(i % 5 == 0))
        _add(db, "room", "reference", "ref", 0)
    archive = checkpoints.create(db, path, tmp_path / "archives", T0 + 1e4)
    twin = _individual(tmp_path / "twin.sqlite")            # the same readings, never profiled
    for row in db.execute("SELECT id, epoch, channel, action, bit, root FROM evidence ORDER BY seq").fetchall():
        if row[1] not in {r for (r,) in twin.execute("SELECT name FROM epochs")}:
            evidence.start_epoch(twin, row[1], T0)
        evidence.observe(twin, dict(zip(("id", "epoch", "channel", "action", "bit", "root"), row)), T0)
    scope = _in_force(db, "room", "word", "pal", 3)
    assert beliefs.compute(db, "room")["partners"]["pal"] != beliefs.compute(twin, "room")["partners"]["pal"]
    first = db.execute("SELECT id FROM evidence WHERE root='pal' ORDER BY seq LIMIT 1").fetchone()[0]
    governance.forget_evidence(db, first, T0 + 2e4)
    governance.forget_evidence(twin, first, T0 + 2e4)
    assert not db.execute("SELECT 1 FROM mcs_profiles WHERE scope_digest=?", (scope,)).fetchone()
    assert plasticity.profiles(db, "room") is None
    for f in (beliefs.compute, beliefs.detect_change):
        assert _without(f(db, "room"), {"state_version"}) == _without(f(twin, "room"), {"state_version"})
    dest = tmp_path / "restored.sqlite"
    checkpoints.restore(db, archive["id"], dest, T0 + 3e4)
    with closing(store.connect(dest)) as copy:
        assert not copy.execute("SELECT 1 FROM mcs_profiles").fetchone()
        assert _without(beliefs.compute(copy, "room"), {"state_version"}) == \
            _without(beliefs.compute(twin, "room"), {"state_version"})
    db.close()
    twin.close()


# ---- reading_probability (7.8) ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("profiled", [False, True])
def test_reading_probability_is_imagines_predictive_with_no_write(room, profiled):
    if profiled:
        _in_force(room, "room", "camera", "c", 4)
    for channel, root in (("camera", "c"), ("camera", "d"), ("word", "p"), ("word", "newcomer")):
        version = store.state_version(room)
        p = beliefs.reading_probability(room, "room", channel, root)
        assert store.state_version(room) == version
        with imagine.sandbox(room) as copy:
            assert p == imagine._predictive(copy.db, "room", channel, root, T0 + 1e6)
        result, inference, factors, known = beliefs._assess(room, "room", detect=False, legacy=False)
        given = inference["conditional"].get((channel, root, 0))
        if given is not None:          # one mechanism segment: r (1 - e) + (1 - r) e
            r = beliefs._relation_p(inference, given[0])
            e = GRID[4] if profiled and root == "c" else beliefs.READING_ERROR
            assert p == pytest.approx(r * (1 - e) + (1 - r) * e, abs=1e-12)


def test_reading_probability_after_a_confirmed_change_and_refusals(room):
    pid = executive.decide(room, "room", T0 + 1e5, record=True)["pending_id"]
    for _ in range(8):
        _add(room, "room", "camera", "c", 1)
    out = executive.decide(room, "room", T0 + 2e5, record=True)
    if out["scope"] == "camera:c" and out["pending_id"] != pid:
        executive.resolve(room, out["pending_id"], "yes", T0 + 2e5 + 1, confirm=True)
    with imagine.sandbox(room) as copy:
        assert beliefs.reading_probability(room, "room", "camera", "c") == \
            imagine._predictive(copy.db, "room", "camera", "c", T0 + 1e6)
    with pytest.raises(ValidationError):
        beliefs.reading_probability(room, "room", "reference", "ref-0")


def _confirm_mechanism_change(db, epoch, since, now):
    with store.write(db):
        pid = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,'calibrate','mechanism',?,?)",
                         (epoch, f"The readings for mechanism since evidence #{since} fit a flipped mapping.", now)).lastrowid
    executive.resolve(db, pid, "yes", now + 1, confirm=True)


def _brute_predictive(db, epoch, errors, channel, root):
    """P(the next corrected reading of (channel, root) is 1) by enumerating every hidden bit: one mechanism bit per
    confirmed mechanism segment, one bit per camera root and partner (no scope change), one fixture polarity per
    reference root (flip 0.15, error 0.10); the next reading falls in the last mechanism segment."""
    bounds = beliefs.changes(db, epoch)["confirmed"].get("mechanism", [])
    rows = [(c, r, y, beliefs._segment(bounds, seq)) for c, r, y, seq in db.execute(
        "SELECT channel, root, (bit + action) % 2, seq FROM evidence WHERE epoch=? AND consent='learn'", (epoch,))]
    scopes = sorted({(c, r) for c, r, _, _ in rows if c != "reference"} | {(channel, root)})
    refs = sorted({r for c, r, _, _ in rows if c == "reference"})
    total = ones = 0.0
    for w in itertools.product((0, 1), repeat=len(bounds) + 1):
        for bits in itertools.product((0, 1), repeat=len(scopes)):
            hidden = dict(zip(scopes, bits))
            for flips in itertools.product((0, 1), repeat=len(refs)):
                fixture = dict(zip(refs, flips))
                p = math.prod(0.85 if f == 0 else 0.15 for f in flips)
                for c, r, y, m in rows:
                    e = .10 if c == "reference" else errors.get((c, r), .10)
                    p *= (1 - e) if y == w[m] ^ (fixture[r] if c == "reference" else hidden[(c, r)]) else e
                e = errors.get((channel, root), .10)
                total += p
                ones += p * ((1 - e) if w[-1] ^ hidden[(channel, root)] else e)
    return ones / total


@pytest.mark.parametrize("profiled", [False, True])
def test_reading_probability_with_confirmed_mechanism_changes_is_the_last_segments(tmp_path, profiled):
    """N12: the added reading belongs to the current mechanism segment; three segments whose mechanism differs make
    any other segment's answer far from the exact one (imagine._predictive and direct enumeration)."""
    db = _individual(tmp_path / "m.sqlite")
    evidence.start_epoch(db, "room", T0)
    for segment, w in enumerate((0, 1, 0)):
        for i in range((9, 7, 4)[segment]):
            _add(db, "room", "camera", "c", w ^ (i % 5 == 4))
            _add(db, "room", "word", "p", w ^ 1)
            _add(db, "room", "reference", "ref-0", w)
            if i == 0 and segment:
                (since,) = db.execute("SELECT max(seq) FROM evidence WHERE epoch='room'").fetchone()
                _confirm_mechanism_change(db, "room", since - 2, T0 + 1e4 * segment)
    assert len(beliefs.changes(db, "room")["confirmed"]["mechanism"]) == 2
    errors = {}
    if profiled:
        _in_force(db, "room", "camera", "c", 3)
        errors[("camera", "c")] = GRID[3]
    for channel, root in (("camera", "c"), ("word", "p"), ("camera", "newcomer")):
        p = beliefs.reading_probability(db, "room", channel, root)
        with imagine.sandbox(db) as copy:
            assert p == imagine._predictive(copy.db, "room", channel, root, T0 + 1e6)
        assert p == pytest.approx(_brute_predictive(db, "room", errors, channel, root), abs=1e-12)


# ---- 7.11 and 7.12: what the owner sees ------------------------------------------------------------------------------

def test_close_superseded_closes_with_the_model_change_wording_and_no_scope_name(tmp_path):
    """7.11 item 3 and 7.12 repair 1: at 0.10 a net single agreeing word settles the partner (the executive acts); at
    0.20 it does not, so the next recorded decision asks about it; the rollback's close_superseded closes that
    question as a model change."""
    db = _individual(tmp_path / "q.sqlite")
    evidence.start_epoch(db, "room", T0)
    for bit in (1, 0, 1, 0, 1, 0, 1, 0, 1):
        _add(db, "room", "word", "pal", bit)
    for i in range(24):
        _add(db, "room", "reference", f"ref-{i % 3}", 0)
    assert executive.decide(db, "room", T0 + 100, record=True)["decision"] == "act"
    scope = _in_force(db, "room", "word", "pal", 3)
    asked = executive.decide(db, "room", T0 + 200, record=True)
    assert (asked["decision"], asked["scope"]) == ("ask", "partner:pal") and asked["pending_id"]
    with store.write(db):
        before = executive.wanted(db, "room")
        assert before == ("ask", "partner:pal")
        assert executive.close_superseded(db, "room", T0 + 250, (1, "applied"), before) == \
            {"model_change": [], "evidence": []}                                              # still what it wants
        (pid,) = db.execute("SELECT id FROM mcs_proposals WHERE scope_digest=?", (scope,)).fetchone()
        w4.advance(db, pid, "rolled_back")
        closed = executive.close_superseded(db, "room", T0 + 300, (2, "rolled back"), before)["model_change"]
    assert closed == [asked["pending_id"]]
    (resolution,) = db.execute("SELECT resolution FROM pending WHERE id=?", (closed[0],)).fetchone()
    assert resolution == "closed by model change: noise profile revision 2 rolled back (reversible)"
    assert "pal" not in resolution
    assert executive._answered(db, "room", "ask", "partner:pal") is None          # a system closure, not an answer
    assert executive.precision(db)["by_rule"]["partner_meaning"]["withdrawn"] == 1
    with pytest.raises(Conflict, match="already resolved: 'closed by model change"):
        executive.resolve(db, closed[0], "it means left", T0 + 400)
    with store.write(db), pytest.raises(ValidationError):
        executive.close_superseded(db, "room", T0, (1, "promoted"), before)


def test_a_refused_answer_names_a_profile_revision_newer_than_the_question(tmp_path):
    db = _individual(tmp_path / "r.sqlite")
    evidence.start_epoch(db, "room", T0)
    with store.write(db):
        pid = db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES('room','calibrate',"
                         "'camera:c','Did camera:c change? (evidence through #3)',?)", (T0,)).lastrowid
    _add(db, "room", "camera", "c", 0)
    with pytest.raises(ValidationError) as plain:
        executive.resolve(db, pid, "yes", T0 + 5, confirm=True)
    assert "noise profile" not in str(plain.value)
    with store.write(db):
        beliefs.record_revision(db, "room", T0 + 10, "mcs:profile:r2", always=True)
        assert beliefs.record_revision(db, "room", T0 + 11, "mcs:profile:r3") is None      # unchanged: not always
    with pytest.raises(ValidationError, match=r"noise profile revision \(r2\) of this epoch was recorded after the q"):
        executive.resolve(db, pid, "yes", T0 + 12, confirm=True)


def test_the_information_display_scores_a_profiled_scope_with_its_value(room):
    shipped = information.gains(room, "room")["candidates"]
    _in_force(room, "room", "camera", "c", 4)
    assessed = beliefs._assess(room, "room", detect=False, legacy=False)
    shown = {r["subject"]: r for r in information.assessed_gains(assessed)}
    before = {r["subject"]: r for r in shipped}
    assert shown["camera:c"]["p_informative"] != before["camera:c"]["p_informative"]
    # the expected gain is the exact mutual information under the profiled model: H(Y) from _infer with the terms,
    # less the noise entropy at the scope's value in force
    factors, inference = assessed[2], assessed[1]
    key = ("camera", "c", 0)
    h_y = 0.0
    for j in range(information.READINGS + 1):
        hypothetical = [(k, {0: (c[0][0] + information.READINGS - j, c[0][1] + j)} if k == key else c)
                        for k, c in factors]
        p = math.exp(beliefs._infer(hypothetical, 1, inference["terms"])["log_marginal"] - inference["log_marginal"])
        h_y -= math.comb(information.READINGS, j) * p * math.log2(p)
    expected = max(0.0, h_y - information.READINGS * information._h(GRID[4]))
    assert shown["camera:c"]["eig_bits"] == pytest.approx(round(expected, 6), abs=2e-6)


def test_the_readers_detector_with_the_terms_in_force_names_the_belief_paths_suspected_scope(tmp_path):
    """ARCHITECTURE 7.4 / 7.6, as ruled: "suspected" is the belief path's own detector with the values in force. A
    reader that calls _detect with what plasticity.profiles returns gets the belief path's alarm, field for field; with
    no terms it gets today's alarm, which here differs from it."""
    db = _individual(tmp_path / "alarm.sqlite")
    evidence.start_epoch(db, "room", T0)
    for i in range(20):
        _add(db, "room", "reference", f"ref-{i % 2}", 0)
        _add(db, "room", "camera", "c", 0)
        _add(db, "room", "word", "p", 0 if i % 5 else 1)
    for i in range(6):
        _add(db, "room", "camera", "c", 1)
        _add(db, "room", "word", "p", 1 if i % 2 else 0)
    shipped = beliefs.detect_change(db, "room")
    _in_force(db, "room", "camera", "c", 3)
    terms = plasticity.profiles(db, "room")
    known = beliefs.changes(db, "room")
    belief_path = beliefs.compute(db, "room")["change"]
    assert beliefs._detect(db, "room", known, profiles=terms) == belief_path == beliefs.detect_change(db, "room")
    assert beliefs._detect(db, "room", known) == shipped                  # no terms: today's alarm, bit for bit
    assert belief_path != shipped


# ---- the preview (7.11; Correction 46) and where the model field may show -------------------------------------------

NOW = T0 + 5e5


def _partner_world(path):
    """At 0.10 a net single agreeing word settles partner pal (the executive acts); at 0.20 it does not."""
    db = _individual(path)
    evidence.start_epoch(db, "room", T0)
    rows = [("word", "pal", bit) for bit in (1, 0, 1, 0, 1, 0, 1, 0, 1)] + \
        [("reference", f"ref-{i % 3}", 0) for i in range(24)] + [("camera", "cam", i % 7 == 0) for i in range(12)]
    for k, (channel, root, bit) in enumerate(rows, 1):
        evidence.observe(db, {"id": f"w{k}", "epoch": "room", "channel": channel, "action": k % 2,
                              "bit": int(bit) ^ k % 2, "root": root}, T0 + k)
    return db


def _view(db, epoch):
    """beliefs.preview's view, built from what compute() and decide() give with the profiles really in force."""
    result, decision = beliefs.compute(db, epoch), executive.decide(db, epoch, NOW)
    factors = {"mechanism": {"p_inverted": result["mechanism"]["p_inverted"],
                             "settled": result["mechanism"]["identifiable"]}}
    for group, prefix in (("sensors", "camera"), ("partners", "partner")):
        for root, entry in result[group].items():
            factors[f"{prefix}:{root}"] = {"p_inverted": entry["p_inverted"],
                                           "settled": abs(entry["p_inverted"] - .5) >= beliefs.IDENTIFIABLE_MARGIN}
    return {"factors": factors,
            "alarm": {k: result["change"][k] for k in ("suspected", "scope", "since_seq", "llr", "ambiguous")},
            "decision": {k: decision[k] for k in ("decision", "scope", "reason")}}


def _bytes(path):
    return b"".join(Path(f"{path}{s}").read_bytes() for s in ("", "-wal") if Path(f"{path}{s}").exists())


def test_the_preview_is_what_a_twin_with_the_value_in_force_computes_and_writes_nothing(tmp_path, monkeypatch):
    path = tmp_path / "plain.sqlite"
    db, twin = _partner_world(path), _partner_world(tmp_path / "twin.sqlite")
    _in_force(twin, "room", "word", "pal", 3)
    terms = plasticity.profiles(twin, "room")                  # the whole map, as the lifecycle will pass it
    expected_after, expected_before = _view(twin, "room"), _view(db, "room")
    calls = []
    real = plasticity.profiles
    monkeypatch.setattr(plasticity, "profiles", lambda d, e: calls.append(e) or real(d, e))
    changes, stored = db.total_changes, _bytes(path)
    shown = beliefs.preview(db, "room", NOW, current=None, change=terms)
    assert calls == ["room"] and db.total_changes == changes and _bytes(path) == stored    # one read: the check
    assert shown["before"] == expected_before and shown["after"] == expected_after
    assert (shown["before"]["decision"]["decision"], shown["after"]["decision"]["scope"]) == ("act", "partner:pal")
    assert "partner:pal" in shown["affected"] and not shown["after"]["factors"]["partner:pal"]["settled"]
    # a rollback's preview: from the twin's value in force back to the shipped one
    back = beliefs.preview(twin, "room", NOW, current=terms, change={key: None for key in terms})
    assert calls == ["room"] * 2 and back["before"] == expected_after and back["after"] == expected_before
    # a bare pair is not a product profile, and a preview cannot drop a profile in force by omission
    with pytest.raises(ValueError):
        beliefs.preview(db, "room", NOW, current=None, change={key: (p.hit, p.miss) for key, p in terms.items()})
    with pytest.raises(ValueError):
        beliefs.preview(db, "room", NOW, current=None, change={("word", "pal"): None})
    # no name beyond the factors explain() already shows the owner
    named = {f["scope"] for f in beliefs.explain(db, "room")["factors"]}
    assert set(shown["after"]["factors"]) <= named | {"mechanism"}
    with pytest.raises(ValueError):
        beliefs.preview(db, "room", NOW, current=None, change={("reference", "ref-0"): (-0.1, -2.3)})
    with pytest.raises(ValidationError):
        executive._decide(db, "room", NOW, True, None, terms=terms)
    db.close()
    twin.close()


def test_a_preview_keeps_the_profiles_in_force_of_other_scopes_and_refuses_a_current_not_in_force(tmp_path):
    """N11: `after` is `current` with `change` applied, so a profile in force on another scope stays in it. And a
    `current` that is not what plasticity.profiles returns now (None or {} beside a profile in force, a stale map) is
    refused rather than shown as a wrong before and after."""
    db, twin = _partner_world(tmp_path / "db.sqlite"), _partner_world(tmp_path / "twin.sqlite")
    for individual in (db, twin):
        _in_force(individual, "room", "camera", "cam", 4)
    _in_force(twin, "room", "word", "pal", 3)
    current, both = plasticity.profiles(db, "room"), plasticity.profiles(twin, "room")
    assert set(current) == {("camera", "cam")} and set(both) == {("camera", "cam"), ("word", "pal")}
    shown = beliefs.preview(db, "room", NOW, current=current, change={("word", "pal"): both[("word", "pal")]})
    assert shown["before"] == _view(db, "room") and shown["after"] == _view(twin, "room")
    assert shown["after"]["factors"]["camera:cam"] == shown["before"]["factors"]["camera:cam"] != \
        beliefs.preview(twin, "room", NOW, current=both, change={("camera", "cam"): None})["after"]["factors"]["camera:cam"]
    change = {("word", "pal"): both[("word", "pal")]}
    stale = {("camera", "cam"): plasticity.Profile(*plasticity.terms(2), 2, current[("camera", "cam")].revision)}
    for wrong in (None, {}, stale, both, [("camera", "cam")]):
        with pytest.raises(ValueError):
            beliefs.preview(db, "room", NOW, current=wrong, change=change)
    db.close()
    twin.close()


def _profiles_field(value):
    """Whether any dict inside `value` holds a "model" whose value is the belief hook's {"profiles": ...}."""
    if isinstance(value, dict):
        return (isinstance(value.get("model"), dict) and "profiles" in value["model"]) or \
            any(_profiles_field(v) for v in value.values())
    return isinstance(value, list) and any(_profiles_field(v) for v in value)


def test_the_model_field_stays_in_the_owner_scope_and_a_forget_scrubs_it(tmp_path, caplog):
    """The owner's results (compute, explain, a revision summary) carry the profiled scope's name in "model", as
    they carry it in "partners". The agent scope (MCP self_status) and a family scope of the self-description never
    carry the field; a failed read logs no name; a forget of the partner leaves no byte of its name in the file."""
    from neuroscifi import self_description
    path = tmp_path / "named.sqlite"
    db = _partner_world(path)
    db.execute("UPDATE evidence SET root='Zed-Pal' WHERE root='pal'")
    _in_force(db, "room", "word", "Zed-Pal", 3)
    assert beliefs.compute(db, "room")["model"]["profiles"][0]["scope"] == "partner:Zed-Pal"
    with store.write(db):
        beliefs.record_revision(db, "room", T0 + 1e4, "mcs:profile:r1", always=True)
    for scope, family in (("agent", None), ("family", "f" * 16)):
        built = self_description.build(db, path, NOW, scope=scope, family=family)
        assert registry.READING_ERROR not in json.dumps(built) and not _profiles_field(built)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(plasticity, "profiles", lambda d, e: {("word", "Zed-Pal"): "broken"})
        assert beliefs.compute(db, "room")["model"]["profiles"] is None
    assert "Zed-Pal" not in caplog.text
    governance.forget_partner(db, "Zed-Pal", T0 + 2e4)
    db.close()
    assert b"Zed-Pal" not in _bytes(path)


# ---- round 2 of the review --------------------------------------------------------------------------------------------

def test_legacy_is_not_shown_beside_profiled_beliefs_in_a_simple_world(tmp_path):
    db = _individual(tmp_path / "simple.sqlite")
    evidence.start_epoch(db, "room", T0)
    for k, (channel, root, bit) in enumerate([("camera", "c", 1)] * 5 + [("word", "p", 0)] * 3 + [("reference", "r", 0)] * 3, 1):
        evidence.observe(db, {"id": f"s{k}", "epoch": "room", "channel": channel, "action": 0, "bit": bit, "root": root},
                         T0 + k)
    assert beliefs.compute(db, "room")["legacy"] is not None
    _in_force(db, "room", "camera", "c", 3)
    assert beliefs.compute(db, "room")["legacy"] is None


def test_the_detectors_statistic_with_terms_is_the_registered_score_of_the_flipped_suffix(tmp_path):
    """One camera scope, no reference: the gain of a changepoint is l(a', b') - l(a, b) at the profiled value (7.2:
    plasticity.scores, the registered formula), and llr = the best gain - ln(number tried)."""
    db = _individual(tmp_path / "llr.sqlite")
    evidence.start_epoch(db, "room", T0)
    readings = [0, 0, 1, 0, 0, 0, 0, 1, 1, 1, 0, 1, 1, 1]
    for k, bit in enumerate(readings, 1):
        evidence.observe(db, {"id": f"d{k}", "epoch": "room", "channel": "camera", "action": 0, "bit": bit,
                              "root": "c"}, T0 + k)
    _in_force(db, "room", "camera", "c", 4)
    n, half = len(readings), math.log(.5)

    def evidence_of(ones, zeros):
        return half + (plasticity.scores(ones, zeros)[4] + math.log1p(1.0))
    a, b = sum(readings), n - sum(readings)
    gains = []
    for length in range(3, n):
        suffix = readings[n - length:]
        ones = a - sum(suffix) + (length - sum(suffix))
        gains.append(evidence_of(ones, n - ones) - evidence_of(a, b))
    expected = max(gains) - math.log(2 * len(gains))
    alarm = beliefs.compute(db, "room")["change"]
    assert alarm["llr"] == pytest.approx(expected, abs=1e-12)
    beliefs.install_benchmark_resolver(lambda d, e: None)
    try:
        assert beliefs.compute(db, "room")["change"]["llr"] != pytest.approx(expected, abs=1e-6)
    finally:
        beliefs.install_benchmark_resolver(None)


def test_a_root_without_readings_takes_no_profile_and_the_benchmark_rules(room, monkeypatch):
    shipped = beliefs.compute(room, "room")
    hit, miss = math.log1p(-.2), math.log(.2)
    monkeypatch.setattr(plasticity, "profiles", lambda d, e: {("camera", "ghost"): plasticity.Profile(hit, miss, 3, 1)})
    assert beliefs.compute(room, "room") == shipped                     # no model, legacy as it was
    beliefs.install_benchmark_resolver(lambda d, e: {("camera", "c"): (math.log1p(-.37), math.log(.37))})
    try:                                          # any e in (0, 0.5) exactly, off the grid included
        assert beliefs.compute(room, "room")["model"]["profiles"][0]["value"] == .37
    finally:
        beliefs.install_benchmark_resolver(None)
    for pair in ((math.log1p(-.6), math.log(.6)), (math.log1p(-.2), math.log(.3))):
        beliefs.install_benchmark_resolver(lambda d, e, pair=pair: {("camera", "c"): pair})
        try:
            assert beliefs.compute(room, "room")["model"]["profiles"] is None
        finally:
            beliefs.install_benchmark_resolver(None)
    product = {("camera", "c"): plasticity.Profile(hit, miss, 3, 1)}
    beliefs.install_benchmark_resolver(lambda d, e: product)        # a Profile is not a benchmark pair
    try:
        assert beliefs.compute(room, "room")["model"]["profiles"] is None
    finally:
        beliefs.install_benchmark_resolver(None)


def test_the_benchmark_resolver_is_seen_by_no_other_thread_and_may_not_leave_a_transaction(room):
    import threading
    pair = (math.log1p(-.2), math.log(.2))
    beliefs.install_benchmark_resolver(lambda d, e: {("camera", "c"): pair})
    try:
        assert beliefs.compute(room, "room")["model"]["profiles"][0]["value"] == .2
        seen = []
        path = room.execute("PRAGMA database_list").fetchone()[2]
        worker = threading.Thread(target=lambda: seen.append("model" in beliefs.compute(store.connect(path), "room")))
        worker.start()
        worker.join()
        assert seen == [False]

        def opens(d, e):
            d.execute("BEGIN")
            return {("camera", "c"): pair}
        beliefs.install_benchmark_resolver(opens)
        assert beliefs.compute(room, "room")["model"]["profiles"] is None and not room.in_transaction
    finally:
        beliefs.install_benchmark_resolver(None)


def test_a_database_error_of_the_resolver_records_nothing_on_a_write_path(room, monkeypatch):
    def locked(d, e):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(plasticity, "profiles", locked)
    assert beliefs.compute(room, "room")["model"]["profiles"] is None          # a read keeps today's arithmetic
    decisions = room.execute("SELECT count(*) FROM decisions").fetchone()[0]
    with pytest.raises(sqlite3.OperationalError):
        executive.decide(room, "room", NOW, record=True)
    with pytest.raises(sqlite3.OperationalError), store.write(room):
        beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)
    assert room.execute("SELECT count(*) FROM decisions").fetchone()[0] == decisions
    stored = room.execute("SELECT count(*) FROM evidence").fetchone()[0]
    with pytest.raises(sqlite3.OperationalError):                    # the observation's write cannot be trusted
        _add(room, "room", "camera", "c", 0)
    assert room.execute("SELECT count(*) FROM evidence").fetchone()[0] == stored


@pytest.mark.parametrize("failure", ["value_error", "key_error", "refused_map"])
def test_any_failure_of_the_product_resolver_is_said_on_a_read_and_raised_on_a_write(room, monkeypatch, failure):
    """LOW 1 and 3: a read falls back to today's arithmetic and says so wherever the result is a dict (compute,
    explain, detect_change, decide); a path that records raises whatever the failure, and records nothing."""
    shipped_p = beliefs.reading_probability(room, "room", "camera", "c")
    plain_decision, plain_change = executive.decide(room, "room", NOW), beliefs.detect_change(room, "room")
    assert "warnings" not in plain_decision and "model" not in plain_change         # no fallback: no note

    def broken(d, e, roots=None):
        if failure != "refused_map":
            raise {"value_error": ValueError, "key_error": KeyError}[failure]("malformed")
        return {("camera", "c"): plasticity.Profile(*plasticity.terms(plasticity.DEFAULT), plasticity.DEFAULT, 1)}
    monkeypatch.setattr(plasticity, "profiles", broken)
    error = beliefs.compute(room, "room")["model"]["error"]
    assert beliefs.compute(room, "room")["model"]["profiles"] is None and "could not be read" in error
    assert beliefs.explain(room, "room")["beliefs"]["model"] == {"profiles": None, "error": error}
    assert beliefs.detect_change(room, "room") == {**plain_change, "model": {"profiles": None, "error": error}}
    assert executive.decide(room, "room", NOW) == {**plain_decision, "warnings": [error]}
    assert beliefs.reading_probability(room, "room", "camera", "c") == shipped_p
    changes = room.total_changes
    with pytest.raises(Conflict, match=r"The decision was not recorded: the MCS noise profiles could not be read .*"
                                       r"Run `nsf mcs mode off`"):
        executive.decide(room, "room", NOW, record=True)
    with pytest.raises(ValueError), store.write(room):
        beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)     # a profile revision's own row
    with pytest.raises(ValueError):
        executive.wanted(room, "room")
    with pytest.raises(ValueError), store.write(room):                  # it precedes a profile write: strict
        executive.close_superseded(room, "room", NOW, (1, "applied"), (None, None))
    assert room.total_changes == changes


@pytest.mark.parametrize("failure", ["value_error", "key_error", "refused_map"])
def test_an_unreadable_profile_never_costs_the_owner_an_observation_or_an_answer(room, monkeypatch, caplog, failure):
    """Round 4, M1: evidence.observe and executive.resolve store the reading and the answer; only the belief revision
    row is skipped (nothing recorded under terms not in force), said in their results and warned once per cause."""
    def broken(d, e, roots=None):
        if failure != "refused_map":
            raise {"value_error": ValueError, "key_error": KeyError}[failure]("malformed")
        return {("camera", "c"): plasticity.Profile(*plasticity.terms(plasticity.DEFAULT), plasticity.DEFAULT, 1)}
    with store.write(room):
        pid = room.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES('room','calibrate',"
                           "'camera:d','Did camera:d change since evidence #30?',?)", (T0,)).lastrowid
    monkeypatch.setattr(plasticity, "profiles", broken)
    monkeypatch.setattr(beliefs, "_SKIP_WARNED", set())
    count = lambda table: room.execute(f"SELECT count(*) FROM {table}").fetchone()[0]     # noqa: E731
    evidence_rows, revisions = count("evidence"), count("belief_revisions")
    outs = [_add(room, "room", "camera", "c", bit) for bit in (1, 1, 0)]
    assert count("evidence") == evidence_rows + 3 and count("belief_revisions") == revisions
    note = outs[0]["belief_revision"]["skipped"]
    assert all(out["status"] == "created" and out["belief_revision"] == {"skipped": note} for out in outs)
    assert "could not be read" in note and "nsf mcs mode off" in note
    assert [r.getMessage() for r in caplog.records if "was not recorded" in r.getMessage()] == [note]   # once
    answered = executive.resolve(room, pid, "yes", NOW, confirm=True)
    assert answered["resolved_at"] == NOW and answered["changepoint"]["confirmed"] and answered["warnings"] == [note]
    assert count("belief_revisions") == revisions and count("changepoints") == 1
    monkeypatch.undo()
    out = _add(room, "room", "camera", "c", 1)                       # readable again: recorded as before
    assert out["belief_revision"] is None or isinstance(out["belief_revision"], int)


def test_a_benchmark_pair_of_an_e_that_exp_log_does_not_return_is_found_by_its_neighbours(room):
    """_bare_error: math.exp(math.log(e)) is not always e; the neighbour search must still find e exactly."""
    import random
    rng = random.Random(5)
    odd = [e for e in (rng.uniform(1e-6, .4999) for _ in range(2000)) if math.exp(math.log(e)) != e][:50]
    assert len(odd) == 50
    for e in odd:
        pair = (math.log1p(-e), math.log(e))
        found = beliefs._bare_error(pair)
        assert (math.log1p(-found), math.log(found)) == pair and abs(found - e) <= math.ulp(e)
    pair = (math.log1p(-odd[0]), math.log(odd[0]))
    beliefs.install_benchmark_resolver(lambda d, ep: {("camera", "c"): pair})
    try:
        assert beliefs.compute(room, "room")["model"]["profiles"][0]["value"] == beliefs._bare_error(pair)
    finally:
        beliefs.install_benchmark_resolver(None)


def test_a_resolver_that_commits_the_callers_transaction_is_refused(room):
    """Round 4, LOW 3: a resolver that ends the caller's transaction (commits it) is refused like one that writes."""
    beliefs.install_benchmark_resolver(lambda d, e: d.commit() or {("camera", "c"): (math.log1p(-.2), math.log(.2))})
    try:
        room.execute("BEGIN")
        assert beliefs.compute(room, "room")["model"]["profiles"] is None and room.in_transaction     # a fresh one
        with pytest.raises(ValueError, match="ended the caller's transaction"):
            beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)
        room.rollback()
    finally:
        beliefs.install_benchmark_resolver(None)


def test_the_caller_of_a_resolver_that_commits_its_transaction_sees_the_hooks_own_message(room):
    """Round 5, LOW 3: store.write's rollback after the refusal finds a transaction to end, so the caller sees the
    hook's message (not SQLite's "cannot rollback - no transaction is active") and no revision row is written; on the
    observation path too, and no transaction is left open."""
    count = lambda: room.execute("SELECT count(*) FROM belief_revisions").fetchone()[0]     # noqa: E731
    revisions = count()
    beliefs.install_benchmark_resolver(lambda d, e: d.commit() or {("camera", "c"): (math.log1p(-.2), math.log(.2))})
    try:
        with pytest.raises(ValueError, match="ended the caller's transaction"), store.write(room):
            beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)
        assert count() == revisions and not room.in_transaction
        with pytest.raises(ValueError, match="ended the caller's transaction"):
            _add(room, "room", "camera", "c", 1)
        assert count() == revisions and not room.in_transaction
    finally:
        beliefs.install_benchmark_resolver(None)


def test_a_resolver_that_fails_after_it_touched_the_transaction_leaves_the_caller_one_to_end(room):
    """The round-5 verification: however a benchmark resolver fails (it commits and then raises; it opens a transaction
    and then raises; it commits under a caller whose read is not strict), the caller's store.write has a transaction to
    end, a path that records sees the hook's own message, nothing is recorded, and no transaction is left open."""
    count = lambda: room.execute("SELECT count(*) FROM belief_revisions").fetchone()[0]     # noqa: E731
    revisions = count()

    def commits_then_raises(d, e):
        d.commit()
        raise RuntimeError("after the commit")

    def opens_then_raises(d, e):
        d.execute("BEGIN")
        raise RuntimeError("with a transaction open")

    try:
        beliefs.install_benchmark_resolver(commits_then_raises)
        with pytest.raises(ValueError, match=r"ended the caller's transaction and then failed \(RuntimeError\)"), \
                store.write(room):
            beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)
        assert count() == revisions and not room.in_transaction
        with pytest.raises(ValueError, match="ended the caller's transaction and then failed"):
            _add(room, "room", "camera", "c", 1)
        assert count() == revisions and not room.in_transaction
        with store.write(room):                                    # a read that is not strict, inside a write
            assert beliefs.compute(room, "room")["model"]["profiles"] is None and room.in_transaction
        assert not room.in_transaction

        beliefs.install_benchmark_resolver(opens_then_raises)
        assert beliefs.compute(room, "room")["model"]["profiles"] is None and not room.in_transaction
        with pytest.raises(ValueError, match="left a transaction open and then failed"):
            beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)
        assert count() == revisions and not room.in_transaction

        beliefs.install_benchmark_resolver(lambda d, e: d.commit() or {("camera", "c"): (math.log1p(-.2), math.log(.2))})
        with store.write(room):                                    # commits and returns, under a read that is not strict
            beliefs.detect_change(room, "room")
            assert room.in_transaction
        assert not room.in_transaction

        def writes_then_raises(d, e):
            d.execute("INSERT OR REPLACE INTO meta VALUES('resolver_wrote', 'x')")
            raise RuntimeError("after the write")

        beliefs.install_benchmark_resolver(writes_then_raises)
        with pytest.raises(ValueError, match=r"wrote and then failed \(RuntimeError\)"), store.write(room):
            beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)
        assert count() == revisions and not room.in_transaction
        assert room.execute("SELECT count(*) FROM meta WHERE key='resolver_wrote'").fetchone()[0] == 0
        with store.write(room):                                    # a read falls back; the caller undoes the write
            assert beliefs.compute(room, "room")["model"]["profiles"] is None
            room.execute("DELETE FROM meta WHERE key='resolver_wrote'")
    finally:
        beliefs.install_benchmark_resolver(None)


def test_a_database_fault_that_rolls_the_callers_transaction_back_fails_the_callers_write(room, monkeypatch):
    """The product's resolver only reads, so a caller's transaction that is gone after it was rolled back by SQLite
    itself (an I/O error, a full disk). The caller's write must then fail with SQLite's own error, on a path that
    records and on a read alike: a fallback would let the caller commit the rest of its work with the first half
    already lost. A caller with no transaction still gets the fallback of a read."""
    import sqlite3

    from neuroscifi.mcs import plasticity

    def fault(d, e, roots=None):
        if d.in_transaction:
            d.rollback()
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(plasticity, "profiles", fault)
    beliefs._TAKES_ROOTS.pop(fault, None)
    count = lambda: room.execute("SELECT count(*) FROM belief_revisions").fetchone()[0]     # noqa: E731
    revisions = count()
    for call in (lambda: beliefs.compute(room, "room"),
                 lambda: beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)):
        with pytest.raises(sqlite3.OperationalError, match="disk I/O error"), store.write(room):
            room.execute("INSERT OR REPLACE INTO meta VALUES('first_half', 'x')")
            call()
        assert not room.in_transaction and count() == revisions
        assert room.execute("SELECT count(*) FROM meta WHERE key='first_half'").fetchone()[0] == 0
    assert beliefs.compute(room, "room")["model"]["profiles"] is None and not room.in_transaction


def test_a_resolver_that_writes_is_refused_in_autocommit_and_inside_the_callers_transaction(room):
    """LOW 6: a write is seen by the connection's change count, whether it committed at once or sits in the caller's
    transaction; a read falls back and says so, a path that records raises and its transaction takes the write back."""
    def writes(d, e):
        d.execute("INSERT OR REPLACE INTO meta VALUES('resolver_wrote', 'x')")
        return {("camera", "c"): (math.log1p(-.2), math.log(.2))}
    beliefs.install_benchmark_resolver(writes)
    try:
        assert not room.in_transaction
        assert beliefs.compute(room, "room")["model"]["profiles"] is None                     # autocommit
        with store.write(room):
            assert beliefs.compute(room, "room")["model"]["profiles"] is None                 # the caller's txn
            room.execute("DELETE FROM meta WHERE key='resolver_wrote'")
        revisions = room.execute("SELECT count(*) FROM belief_revisions").fetchone()[0]
        with pytest.raises(ValueError, match="wrote"), store.write(room):
            beliefs.record_revision(room, "room", NOW, "mcs:profile:r1", always=True)
        assert room.execute("SELECT count(*) FROM belief_revisions").fetchone()[0] == revisions
        assert room.execute("SELECT count(*) FROM meta WHERE key='resolver_wrote'").fetchone()[0] == 0
    finally:
        beliefs.install_benchmark_resolver(None)


def test_close_superseded_blames_evidence_for_what_was_unwanted_before_and_voids_predictions(tmp_path):
    from _ledger_world import World, create
    db = create(tmp_path / "v.sqlite", observe=True)
    w = World(db)
    evidence.start_epoch(db, "room", T0)
    w.rounds("room", 12)
    w.rounds("room", 6, partner=1)
    asked = executive.decide(db, "room", T0 + 1e4, record=True)
    (kind,) = db.execute("SELECT kind FROM pending WHERE id=?", (asked["pending_id"],)).fetchone()
    stored = db.execute("SELECT status FROM mcs_predictions WHERE target_ref=?", (str(asked["pending_id"]),)).fetchall()
    assert stored == [("open",)]
    w.rounds("room", 30)                                  # later evidence makes the question moot
    with store.write(db):
        before = executive.wanted(db, "room")
        assert before != (kind, asked["scope"])
    channel, root = db.execute("SELECT channel, root FROM evidence WHERE epoch='room' AND channel IN ('camera','word') "
                               "AND ? NOT LIKE '%' || root ORDER BY seq LIMIT 1", (asked["scope"],)).fetchone()
    _in_force(db, "room", channel, root, 3)              # an unrelated scope's profile
    with store.write(db):
        out = executive.close_superseded(db, "room", T0 + 300, (1, "applied"), before)
    assert asked["pending_id"] in out["evidence"] and asked["pending_id"] not in out["model_change"]
    (resolution,) = db.execute("SELECT resolution FROM pending WHERE id=?", (asked["pending_id"],)).fetchone()
    assert resolution.startswith("resolved by evidence:")
    assert db.execute("SELECT status FROM mcs_predictions WHERE target_ref=?",
                      (str(asked["pending_id"]),)).fetchall() == [("void",)]


def _sharp_partner_world(path):
    """A question asked only because e = 0.05 is in force for the partner: under it the policy wants a reference
    test of the mechanism; under the shipped 0.10 it wants nothing."""
    from _ledger_world import PARTNER, World, create
    db = create(path, observe=True)
    w = World(db)
    evidence.start_epoch(db, "desk", T0)
    w.rounds("desk", 12)
    for _ in range(3):
        w.add("desk", "word", PARTNER, 1)
    _in_force(db, "desk", "word", PARTNER, 0)
    return db, PARTNER


def test_wanted_takes_the_old_terms_when_they_are_no_longer_in_force(tmp_path):
    """7.12 repair 1 when the setting is turned off (or the mechanism reverted) before the stand-down runs: the
    profiles in force are already None, so the transition passes the terms it is undoing, and the question they
    opened is closed by model change, not "resolved by evidence"."""
    db, partner = _sharp_partner_world(tmp_path / "off.sqlite")
    asked = executive.decide(db, "desk", T0 + 100, record=True)
    assert (asked["decision"], asked["scope"]) == ("test_reference", "mechanism") and asked["pending_id"]
    old = plasticity.profiles(db, "desk")
    assert set(old) == {("word", partner)}
    store.set_config(db, {"mcs_plasticity": "off"}, T0 + 300)        # the owner's `nsf mcs mode off` writes this first
    assert plasticity.profiles(db, "desk") is None
    assert executive.wanted(db, "desk") == (None, None)                         # what the fault read as "before"
    with store.write(db):
        before = executive.wanted(db, "desk", terms=old)
        assert before == ("test_reference", "mechanism")
        out = executive.close_superseded(db, "desk", T0 + 300, (2, "reset"), before)
    assert out == {"model_change": [asked["pending_id"]], "evidence": []}
    (resolution,) = db.execute("SELECT resolution FROM pending WHERE id=?", (asked["pending_id"],)).fetchone()
    assert resolution == "closed by model change: noise profile revision 2 reset (reversible)"


def test_wanted_with_terms_reads_no_resolver_and_refuses_a_malformed_map(tmp_path, monkeypatch):
    db, partner = _sharp_partner_world(tmp_path / "terms.sqlite")
    in_force = plasticity.profiles(db, "desk")
    changes = db.total_changes
    assert executive.wanted(db, "desk") == executive.wanted(db, "desk", terms=in_force) == \
        ("test_reference", "mechanism")
    real = plasticity.profiles
    monkeypatch.setattr(plasticity, "profiles", lambda d, e, roots=None: None)
    shipped = executive.wanted(db, "desk")
    monkeypatch.setattr(plasticity, "profiles", real)
    assert shipped == (None, None)
    assert executive.wanted(db, "desk", terms=None) == executive.wanted(db, "desk", terms={}) == shipped

    def locked(d, e, roots=None):
        raise sqlite3.OperationalError("database is locked")
    monkeypatch.setattr(plasticity, "profiles", locked)
    with pytest.raises(sqlite3.OperationalError):                   # not given: read strictly, never a fallback
        executive.wanted(db, "desk")
    assert executive.wanted(db, "desk", terms=in_force) == ("test_reference", "mechanism")    # given: nothing read
    assert executive.wanted(db, "desk", terms=None) == shipped
    profile = in_force[("word", partner)]
    hit, miss = plasticity.terms(3)
    for bad in ({("word", partner): (profile.hit, profile.miss)},                    # a bare pair
                {("word", partner): plasticity.Profile(*plasticity.terms(plasticity.DEFAULT), plasticity.DEFAULT, 1)},
                {("word", partner): plasticity.Profile(hit, miss, 0, 1)},             # index 0 with index 3's terms
                {("reference", "ref-0"): profile}, [(("word", partner), profile)], 0, "", ()):
        with pytest.raises(ValueError):
            executive.wanted(db, "desk", terms=bad)
    assert db.total_changes == changes                                              # wanted records nothing
