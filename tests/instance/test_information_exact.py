"""MCS baseline item 1: the information display (ADR-051) rescores one factor at a time. Its gains, the decisions,
the stored reasons and `nsf explain`'s output are bit for bit those of the implementation before the change (copied
below as a reference, for this test only), and its work grows linearly with the number of subjects, not with their
square."""
import itertools
from math import comb, exp, log2
import random

import pytest

from neuroscifi.instance import beliefs, cli_evidence, evidence, executive, information, store
from neuroscifi.instance.information import NEW_REFERENCE, READINGS, _h, _noise_entropy, _p_informative

from conftest import T0
from test_executive import Journal, pinned_with_ambiguous_partner


# ---- the reference: information.py before MCS item 1 (e10633e..3beb6b7), verbatim but for the name of
# assessed_gains; the helpers it calls that did not change are imported above ---------------------------------------

def _with(factors, key, m, n0, n1):
    """factors plus n0 zeros and n1 ones for `key` in mechanism segment m (a new factor when key is absent)."""
    out, found = [], False
    for k, counts in factors:
        if k == key:
            counts = dict(counts)
            a, b = counts.get(m, (0, 0))
            counts[m] = (a + n0, b + n1)
            found = True
        out.append((k, counts))
    if not found:
        out.append((key, {m: (n0, n1)}))
    return out


def _own(inference, key) -> float:
    """P(the factor's own bit = 1) under an inference (0.5 for a factor it does not hold)."""
    given = inference["conditional"].get(key)
    return 0.5 if given is None else beliefs._factor_p(inference, given[0])


def _eig_parts(factors, segments, key, k=READINGS) -> tuple[float, float]:
    """(joint, own): the exact mutual information (bits) between k readings of `key` and all the hidden bits (see the
    module doc), and between them and the factor's own bit alone (a camera's alignment, a partner's convention):
    H(own) - E_Y H(own | Y), from the same exact posteriors."""
    inference = beliefs._infer(factors, segments)
    base, m = inference["log_marginal"], segments - 1
    h_y, h_own = 0.0, 0.0
    for j in range(k + 1):              # j readings of 1; each such sequence has the same probability
        after = beliefs._infer(_with(factors, key, m, k - j, j), segments)
        p = exp(after["log_marginal"] - base)
        if p > 0:
            h_y -= comb(k, j) * p * log2(p)
            h_own += comb(k, j) * p * _h(_own(after, key))
    joint = max(0.0, h_y - _noise_entropy(key[0], k))
    return joint, (0.0 if key[0] == "reference" else max(0.0, _h(_own(inference, key)) - h_own))


def _eig(factors, segments, key, k=READINGS) -> float:
    """Exact mutual information (bits) between the hidden bits and k readings of `key` (see the module doc)."""
    return _eig_parts(factors, segments, key, k)[0]


def old_assessed_gains(assessed, k=READINGS) -> list[dict]:
    """gains() from an assessment already made (beliefs._assess's tuple)."""
    result, _, factors, _ = assessed
    segments = len(result["segments"].get("mechanism") or [None])
    current = {}
    for key, counts in factors:
        channel, root, fseg = key
        if channel != "reference" and ((channel, root) not in current or fseg > current[(channel, root)][0][2]):
            current[(channel, root)] = (key, counts)
    out = [{"subject": "reference", "scope": "mechanism", "decision": "test_reference",
            "eig_bits": _eig(factors, segments, ("reference", NEW_REFERENCE, 0), k), "p_informative": 1.0}]
    for (channel, root), (key, counts) in sorted(current.items()):
        scope = beliefs.scope_of(channel, root)
        joint, own = _eig_parts(factors, segments, key, k)
        row = {"subject": scope, "scope": scope, "decision": "ask" if channel == "word" else "act",
               "eig_bits": joint, "p_informative": _p_informative(counts),
               "readings": sum(a + b for a, b in counts.values())}
        if channel == "word":
            row["own_bits"] = round(own, 6)
        out.append(row)
    for row in out:
        # A question to a partner is scored by what it teaches about that partner's own convention (review1 Q1):
        # its words also inform the mechanism, but that is the reference readings' question, not the partner's.
        row["score"] = round(row.get("own_bits", row["eig_bits"]) * row["p_informative"], 6)
        row["eig_bits"] = round(row["eig_bits"], 6)
        row["p_informative"] = round(row["p_informative"], 6)
    out.sort(key=lambda r: (-r["score"], r["subject"]))
    return out


# ---- helpers ---------------------------------------------------------------------------------------------------------

def bits(value):
    """value with every float replaced by its exact hex form: == on the result is bit-for-bit equality (it tells
    0.0 from -0.0, and a float from an equal int)."""
    if isinstance(value, float):
        return ("float", value.hex())
    if isinstance(value, dict):
        return {k: bits(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [type(value).__name__] + [bits(v) for v in value]
    return value


def random_factors(rng, cameras, partners, references, segments, dense=False):
    """Factors in beliefs._model's shape: keys (channel, root, factor segment), counts {mechanism segment: (n0, n1)}
    sorted by segment, some roots with a confirmed change (two factor segments, the current one maybe empty)."""
    top = 400 if dense else 3
    factors = []
    for channel, n in (("camera", cameras), ("word", partners)):
        for r in range(n):
            for fseg in range(2 if rng.random() < 0.2 else 1):
                ms = sorted(rng.sample(range(segments), rng.randint(1, segments)))
                counts = {m: (rng.randint(0, top), rng.randint(0, top)) for m in ms}
                if fseg and rng.random() < 0.3:
                    counts = {}                                     # a current segment with no reading yet
                factors.append(((channel, f"{channel[0]}{r}", fseg), counts))
    for r in range(references):
        ms = [0] if segments == 1 else sorted(rng.sample(range(segments), rng.randint(1, segments)))
        factors.append((("reference", f"ref-{r}", 0), {m: (rng.randint(0, top), rng.randint(1, top)) for m in ms}))
    rng.shuffle(factors)                                            # _model orders by first reading
    return factors


def assessed_of(factors, segments):
    """The parts of a beliefs._assess tuple that assessed_gains reads."""
    mechanism = {"mechanism": [None] * segments} if segments > 1 else {}
    return {"segments": mechanism}, None, factors, None


SHAPES = [  # (cameras, partners, references, segments, dense)
    (1, 0, 0, 1, False), (0, 1, 0, 1, False), (0, 0, 1, 1, False), (1, 1, 3, 1, False), (3, 2, 2, 2, False),
    (2, 3, 1, 3, True), (25, 25, 3, 1, False), (25, 25, 3, 1, True), (20, 20, 4, 2, False), (6, 6, 2, 4, False),
]


# ---- the factor-level equality ---------------------------------------------------------------------------------------

@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("shape", SHAPES, ids=lambda s: "c{}p{}r{}s{}{}".format(*s[:4], "d" if s[4] else ""))
def test_factor_terms_rebuild_infer_bit_for_bit(shape, seed):
    cameras, partners, references, segments, dense = shape
    factors = random_factors(random.Random(seed), cameras, partners, references, segments, dense)
    assignments = list(itertools.product((0, 1), repeat=segments))
    log_w, conditional = [0.0] * len(assignments), {}
    for key, counts in factors:
        terms, given = beliefs._factor_terms(key, counts, assignments, segments)
        log_w = [w + t for w, t in zip(log_w, terms)]
        if given is not None:
            conditional[key] = given
    assert bits(beliefs._inference(log_w, segments, assignments, conditional)) == bits(
        beliefs._infer(factors, segments))


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("shape", SHAPES, ids=lambda s: "c{}p{}r{}s{}{}".format(*s[:4], "d" if s[4] else ""))
def test_gains_equal_the_reference_bit_for_bit(shape, seed):
    cameras, partners, references, segments, dense = shape
    factors = random_factors(random.Random(100 + seed), cameras, partners, references, segments, dense)
    keys = [("reference", NEW_REFERENCE, 0)] + [key for key, _ in factors]       # every factor, not only current
    assert bits(information._gain_parts(factors, segments, keys)) == bits(
        [_eig_parts(factors, segments, key) for key in keys])
    assessed = assessed_of(factors, segments)
    assert bits(information.assessed_gains(assessed)) == bits(old_assessed_gains(assessed))


# ---- individuals: decisions, stored reasons, explain -----------------------------------------------------------------

def random_individual(seed, cameras, partners, references, readings):
    def build(db):
        rng = random.Random(seed)
        j = Journal(db)
        subjects = ([("camera", f"cam-{i}") for i in range(cameras)] + [("word", f"partner-{i}") for i in
                                                                        range(partners)] +
                    [("reference", f"ref-{i}") for i in range(references)])
        bias = {s: rng.random() for s in subjects}
        for channel, root in subjects + [rng.choice(subjects) for _ in range(readings - len(subjects))]:
            j.add(channel, root, int(rng.random() < bias[channel, root]))
    return build


def one_camera(db):
    j = Journal(db)
    for r in (0, 0, 1):
        j.add("camera", "cam-a", r)


def noisy_and_informative_partners(db):
    j = Journal(db)
    for root in ("ref-1", "ref-2", "ref-3"):
        for _ in range(3):
            j.add("reference", root, 0)
    for _ in range(3):
        j.add("camera", "cam-a", 0)
    for r in (0, 1) * 6:
        j.add("word", "ana-noisy", r)
    for r in (1, 0, 0, 1):
        j.add("word", "bo", r)


def camera_change_suspected(db):
    j = Journal(db)
    j.baseline()
    for k in range(6):
        j.add("camera", "cam-a", 1)
        j.add("word", "ana", 0)
        j.add("reference", f"ref-{k % 3}", 0)


def ambiguous_change_suspected(db):
    j = Journal(db)
    j.baseline()
    for _ in range(6):
        j.add("camera", "cam-a", 1)


def mechanism_change_confirmed(db):
    """Two mechanism segments, then a fresh alarm on a camera."""
    j = Journal(db)
    j.baseline()
    for k in range(8):
        j.add("camera", "cam-a", 1)
        j.add("word", "ana", 1)
        j.add("reference", f"ref-{k % 3}", 1)
    asked = executive.decide(db, "desk", T0, record=True)
    assert asked["scope"] == "mechanism"
    executive.resolve(db, asked["pending_id"], "yes", T0 + 1, confirm=True)
    for k in range(5):
        j.add("camera", "cam-b", 1)
        j.add("word", "bo", k % 2)
        j.add("reference", f"ref-{k % 3}", 1)
    for _ in range(6):
        j.add("camera", "cam-a", 0)


def camera_change_confirmed(db):
    camera_change_suspected(db)
    asked = executive.decide(db, "desk", T0, record=True)
    assert asked["scope"] == "camera:cam-a"
    executive.resolve(db, asked["pending_id"], "yes, I remounted it", T0 + 1, confirm=True)
    for corrected in (1, 1, 0):
        evidence.observe(db, {"id": f"after-{corrected}-{db.execute('SELECT count(*) FROM evidence').fetchone()[0]}",
                              "epoch": "desk", "channel": "camera", "action": 1, "bit": corrected ^ 1,
                              "root": "cam-a"}, T0 + 2)


INDIVIDUALS = {
    "one-camera": one_camera,
    "few": pinned_with_ambiguous_partner,
    "noisy-partner": noisy_and_informative_partners,
    "change-suspected": camera_change_suspected,
    "ambiguous-change": ambiguous_change_suspected,
    "camera-change-confirmed": camera_change_confirmed,
    "mechanism-change-confirmed": mechanism_change_confirmed,
    "sparse-50": random_individual(7, 25, 25, 3, 120),
    "dense-12": random_individual(8, 5, 4, 3, 900),
    "partners-only-50": random_individual(9, 0, 50, 0, 200),
}


def run(tmp_path, name, build, rule, old, monkeypatch):
    """Build the individual in its own file, then decide (shown and recorded), explain and gains, with the current
    implementation or the reference."""
    db = store.create(tmp_path / f"{name}-{rule}-{'old' if old else 'new'}.sqlite", T0)
    try:
        build(db)
        if rule != "rules-v1":
            store.set_config(db, {"executive_rule": rule}, T0)
        with monkeypatch.context() as patch:
            if old:
                patch.setattr(information, "assessed_gains", old_assessed_gains)
            out = {"decide": executive.decide(db, "desk", T0 + 50),
                   "recorded": executive.decide(db, "desk", T0 + 60, record=True),
                   "explain": cli_evidence._explain(db, "desk"),
                   "gains": information.gains(db, "desk"),
                   "assessed": beliefs._assess(db, "desk")[0]}
        out["decisions"] = db.execute("SELECT * FROM decisions ORDER BY id").fetchall()
        out["pending"] = db.execute("SELECT * FROM pending ORDER BY id").fetchall()
        return out
    finally:
        db.close()


@pytest.mark.parametrize("rule", ["rules-v1", "information-v1"])
@pytest.mark.parametrize("name", list(INDIVIDUALS))
def test_decisions_reasons_and_explain_equal_the_reference_bit_for_bit(tmp_path, monkeypatch, name, rule):
    new = run(tmp_path, name, INDIVIDUALS[name], rule, False, monkeypatch)
    old = run(tmp_path, name, INDIVIDUALS[name], rule, True, monkeypatch)
    assert new["decide"]["information"]["candidates"]          # the display is there to compare
    assert bits(new) == bits(old)


def test_the_individuals_cover_alarms_segments_and_sizes(tmp_path, monkeypatch):
    seen = {name: run(tmp_path, name, build, "rules-v1", False, monkeypatch) for name, build in INDIVIDUALS.items()}
    assert seen["change-suspected"]["assessed"]["change"]["suspected"]
    assert seen["mechanism-change-confirmed"]["assessed"]["change"]["suspected"]
    assert len(seen["mechanism-change-confirmed"]["assessed"]["segments"]["mechanism"]) == 2
    assert "camera:cam-a" in seen["camera-change-confirmed"]["assessed"]["segments"]
    assert len(seen["sparse-50"]["gains"]["candidates"]) == 51
    assert len(seen["partners-only-50"]["gains"]["candidates"]) == 51


# ---- scaling ---------------------------------------------------------------------------------------------------------

def work(monkeypatch, gains, subjects):
    """Calls of the belief model's per-factor work (a camera/word reading term, a reference root's likelihood) and
    of beliefs._infer while `gains` scores an epoch of `subjects` subjects (half cameras, half partners, three
    reference roots)."""
    rng = random.Random(subjects)
    factors = [((channel, f"{channel}-{r}", 0), {0: (rng.randint(0, 30), rng.randint(0, 30))})
               for r in range(subjects // 2) for channel in ("camera", "word")]
    factors += [(("reference", f"ref-{r}", 0), {0: (rng.randint(0, 5), rng.randint(1, 5))}) for r in range(3)]
    calls = {"unit": 0, "_infer": 0}
    with monkeypatch.context() as patch:
        for name in ("_bernoulli", "_group_values", "_reference_ll", "_infer"):
            original = getattr(beliefs, name)

            def counted(*args, _original=original, _name=name):
                calls["_infer" if _name == "_infer" else "unit"] += 1
                return _original(*args)
            patch.setattr(beliefs, name, counted)
        gains(assessed_of(factors, 1))
    return calls


def test_the_work_grows_linearly_with_the_subjects(monkeypatch):
    new = {n: work(monkeypatch, information.assessed_gains, n) for n in (40, 80)}
    old = {n: work(monkeypatch, old_assessed_gains, n) for n in (40, 80)}
    assert new[40]["_infer"] == new[80]["_infer"] == 0
    assert new[80]["unit"] <= 2 * new[40]["unit"]                       # linear: c n + d with d >= 0
    # The test tells the two apart: before, every subject re-ran the model over every factor (quadratic).
    assert old[80]["unit"] > 3.5 * old[40]["unit"] and old[80]["_infer"] == 2 * old[40]["_infer"] - 5
