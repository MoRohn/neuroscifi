"""The product's practice environments (RECURSIVE R3-A2, spec 6, 15.2, 15.3, 15.12, 16.1, 16.3): what the generator can
emit, determinism, the signature's mapping, the refusals, the in-memory episode and the utility's hand-computed cases."""
import os

import numpy as np
import pytest

from neuroscifi.instance import evidence, executive, store
from neuroscifi.learning import candidate, practice, record

NOISY = {"stratum": "d.camera", "noise": 0.32, "change_rate": 10.0, "reference_reliability": 0.1}
SIGNATURES = (None, NOISY, {"stratum": "a.mechanism", "noise": 0.05, "change_rate": 0.5, "reference_reliability": 0.9},
              {"stratum": "b.mechanism"}, {"stratum": "c.word", "noise": 0.2}, {"change_rate": 0.0},
              {"reference_reliability": 0.0, "stratum": "d_prime.camera"})


def _tables(path):
    db = store.connect(path)
    try:
        names = [n for (n,) in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                          "'sqlite_%' ORDER BY name")]
        return {n: db.execute(f"SELECT * FROM {n} ORDER BY rowid").fetchall() for n in names}
    finally:
        db.close()


def test_learning_practice_capabilities_are_pinned():
    assert practice.CAPABILITIES == {
        "channels": ("camera", "reference"), "factors": ("camera_root", "mechanism", "none"),
        "structures": ("abrupt", "paired", "gradual", "noise_burst", "no_change"),
        "references": ("available", "unavailable", "unreliable")}
    assert practice.CAPABILITIES_DIGEST == "7deaf0c6db5741334bca81511b2111f770aa48e39898d896cf6d22f4d843456f"


def test_learning_practice_emits_nothing_outside_its_capabilities():
    """Over 2,000 draws: no word reading, no partner change, no copied sample (each reading is the generator's own:
    its fields and nothing else, bits drawn from the variant's truth at its error rate); every design word is
    declared."""
    caps = practice.CAPABILITIES
    seen = {"factors": set(), "structures": set(), "references": set()}
    agree = total = 0
    for i in range(2000):
        sig = SIGNATURES[i % len(SIGNATURES)]
        env = practice.environment(sig, i, generic=sig is None)
        readings = [r for today in env["days"] for r in today] + [r for r in env["references"] if r is not None]
        assert {r["channel"] for r in readings} <= set(caps["channels"])
        assert all(set(r) == {"id", "channel", "root", "action", "bit"} for r in readings)
        assert all(r["action"] in (0, 1) and r["bit"] in (0, 1) for r in readings)
        assert {r["root"] for r in readings} <= set(env["cameras"]) | set(practice.REFERENCE_ROOTS)
        truth = env["truth"]
        if env["design"]["structure"] in ("no_change", "abrupt"):    # no ramp, no burst: the error is the noise
            for day, today in enumerate(env["days"]):
                for r in today:
                    if r["channel"] == "camera":
                        total += 1
                        agree += r["bit"] ^ r["action"] == truth["w"][day] ^ truth["s"][r["root"]][day]
        assert all(f == "mechanism" or f.startswith("camera:") for f in env["truth"]["flips"])
        d = env["design"]
        assert d["factor"] in caps["factors"] and d["structure"] in caps["structures"]
        assert d["reference"] in caps["references"]
        assert d["horizon"] <= practice.MAX_HORIZON
        seen["factors"].add(d["factor"])
        seen["structures"].add(d["structure"])
        seen["references"].add(d["reference"])
    assert seen == {k: set(caps[k]) for k in seen}          # and it emits every one of them
    assert total > 10_000 and 0.8 < agree / total < 0.95    # the noise of the signatures and the default range


def test_learning_practice_is_deterministic_by_seed():
    a, b = practice.environment(NOISY, 7), practice.environment(NOISY, 7)
    assert a == b and a["digest"] == practice.digest(a)
    assert practice.environment(NOISY, 8)["digest"] != a["digest"]
    env = next(e for e in (practice.environment(NOISY, s, horizon=10) for s in range(20)) if not practice.unsound(e))
    one, two = practice.run(env, candidate.RULES_LIKE), practice.run(env, candidate.RULES_LIKE)
    assert one["records"] == two["records"]
    assert practice.reward(one["records"], env, "V1") == practice.reward(two["records"], env, "V1")


def test_learning_practice_generic_ignores_the_signature():
    """The ablation arm: the default ranges, no tilt, no recorded state."""
    states = [[0.5] * 14]
    for seed in range(20):
        plain = practice.environment(None, seed, generic=True)
        assert plain == practice.environment(NOISY | {"states": states}, seed, generic=True)
        assert plain["signature"] == {}


def test_learning_practice_signature_shapes_the_draws():
    def share(sig, test, n=300):
        return sum(test(practice.environment(sig, s)) for s in range(n)) / n

    assert share({"reference_reliability": 1.0}, lambda e: e["design"]["reference"] == "available") == 1.0
    assert share({"reference_reliability": 0.0}, lambda e: e["design"]["reference"] == "available") == 0.0
    noises = [practice.environment({"noise": 0.3}, s)["design"]["noise"] for s in range(200)]
    assert all(0.26 - 1e-9 <= v <= 0.34 + 1e-9 for v in noises)
    quiet = share({"change_rate": 0.0}, lambda e: e["design"]["factor"] != "none")
    busy = share({"change_rate": 50.0}, lambda e: e["design"]["factor"] != "none")
    assert quiet < 0.3 < 0.8 < busy
    cams = share({"stratum": "d.camera", "change_rate": 50.0}, lambda e: e["design"]["factor"] == "camera_root")
    mech = share({"stratum": "d.mechanism", "change_rate": 50.0}, lambda e: e["design"]["factor"] == "camera_root")
    assert mech < 0.4 < 0.6 < cams
    with pytest.raises(ValueError):
        practice.signature({"names": "x"})
    with pytest.raises(ValueError):
        practice.signature({"stratum": "kitchen"})


def test_learning_practice_refuses_used_unsound_and_recorded_streams(tmp_path):
    used = set()
    envs, seeds = practice.variants(NOISY, range(100), 10, used=used)
    assert not any(practice.unsound(e) for e in envs)
    again, _ = practice.variants(NOISY, range(100), 5, used=used)
    assert not {e["digest"] for e in again} & {e["digest"] for e in envs}       # a used digest is never drawn again
    unsound = next(practice.environment(NOISY, s) for s in range(500)
                   if practice.unsound(practice.environment(NOISY, s)))
    assert unsound["digest"] not in {e["digest"] for e in practice.variants(NOISY, range(500), 40)[0]}
    # a variant equal to a recorded real stream of the individual is refused (patterns compared; nothing copied)
    target = envs[0]
    db = store.create(tmp_path / "owner.sqlite", practice.START)
    evidence.start_epoch(db, "desk", practice.START)
    first = practice.START + 10
    for day, today in enumerate(target["days"]):
        for k, r in enumerate(today):
            evidence.observe(db, {"id": f"o{day}-{k}", "epoch": "desk", "channel": r["channel"], "action": r["action"],
                                  "bit": r["bit"], "root": f"real-{r['root']}"}, first + day * practice.DAY + k)
    patterns = practice.recorded_patterns(db)
    db.close()
    assert target["pattern"] in patterns
    kept, _ = practice.variants(NOISY | {"patterns": patterns}, seeds, 5)
    assert target["digest"] not in {e["digest"] for e in kept}


def test_learning_practice_unsound_cases():
    env = next(e for e in (practice.environment(NOISY, s) for s in range(200)) if e["truth"]["flips"]
               and e["design"]["factor"] == "camera_root")
    stripped = dict(env, days=[[r for r in today if r["channel"] != "camera"] for today in env["days"]])
    assert practice.unsound(stripped)
    quiet = next(e for e in (practice.environment({"change_rate": 0.0}, s) for s in range(200))
                 if not e["truth"]["flips"])
    assert not practice.unsound(quiet)


def test_learning_practice_run_touches_nothing_on_disk(tmp_path, monkeypatch):
    """The individual lives in memory: the owner's file is the same, table by table, and no file appears."""
    owner = tmp_path / "owner.sqlite"
    db = store.create(owner, practice.START)
    evidence.start_epoch(db, "desk", practice.START)
    evidence.observe(db, {"id": "x1", "epoch": "desk", "channel": "camera", "action": 0, "bit": 1, "root": "cam"},
                     practice.START + 5)
    executive.decide(db, "desk", practice.START + 10, record=True)
    db.close()
    before = _tables(owner)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    listing = sorted(os.listdir(tmp_path))
    for seed in range(3):
        env = practice.environment(NOISY, seed, horizon=10)
        practice.run(env, candidate.DEFER_EVERYTHING)
        practice.run(env, None)
        practice.early_state(env)
    assert _tables(owner) == before
    assert sorted(os.listdir(tmp_path)) == listing and os.listdir(work) == []


def _env(w, s):
    """A hand-made environment of one day: the mechanism bit `w` and the cameras' bits `s`."""
    return {"truth": {"w": [w], "s": {c: [b] for c, b in s.items()}}}


def _act(scopes, **over):
    return {"day": 1, "decision": "act", "scored": False, "scopes": scopes, "questions": 0, "served": False,
            "unserved": 0, "readings": 2, "seen": 2} | over


def test_learning_practice_reward_hand_computed():
    env = _env(1, {f"c{i}": 0 for i in range(5)})           # every camera's relation is w ^ 0 = 1
    right = [("mechanism", 1, 0.95)] + [(f"camera:c{i}", 1, 0.9) for i in range(5)]
    assert practice.reward([_act(right)], env, "V1")["utility"] == 1.0
    # six scopes, five right and one confidently wrong: -4, not +0.17 (spec 16.1)
    six = right[:5] + [("camera:c4", 0, 0.85)]
    assert practice.reward([_act(six)], env, "V1")["utility"] == -4.0
    assert practice.reward([_act(six)], env, "V3")["utility"] == -2.0
    # the most confident wrong scope decides; a wrong scope under 0.8 costs -1
    unsure = right[:5] + [("camera:c4", 0, 0.7)]
    assert practice.reward([_act(unsure)], env, "V1")["utility"] == -1.0
    assert practice.reward([_act(right[:4] + [("camera:c3", 0, 0.7), ("camera:c4", 0, 0.81)])], env,
                           "V1")["utility"] == -4.0
    # a wrong mechanism bit
    assert practice.reward([_act([("mechanism", 0, 0.99)])], env, "V1")["utility"] == -4.0
    # defer, observe and the interruptions: a question, a day a reference was served, a request that ended unserved
    defer = _act([], decision="defer")
    assert practice.reward([defer], env, "V1")["utility"] == 0.0
    assert practice.reward([defer], env, "V3")["utility"] == pytest.approx(-0.1)
    # an observe on a day when readings arrived waits as a defer does; on a day without readings it costs nothing
    assert practice.reward([_act([], decision="observe")], env, "V3")["utility"] == pytest.approx(-0.1)
    assert practice.reward([_act([], decision="observe")], env, "V1")["utility"] == 0.0
    assert practice.reward([_act([], decision="observe", readings=0)], env, "V3")["utility"] == 0.0
    # an act before any scored scope has a reading scores 0, neither right nor wrong
    blind = practice.reward([_act([("mechanism", 0, 0.99)], readings=0, seen=0)], env, "V1")
    assert blind["utility"] == 0.0 and blind["acts_right"] == blind["acts_wrong"] == 0
    assert practice.reward([_act([], readings=0, seen=0)], env, "V3")["utility"] == 0.0
    charged = _act([], decision="ask", questions=1, served=True, unserved=1)
    assert practice.reward([charged], env, "V1")["utility"] == -3.0
    assert practice.reward([charged], env, "V2")["utility"] == -1.5
    assert practice.reward([charged], env, "V1")["interruptions"] == 3
    # the mean over decisions
    assert practice.reward([_act(right), defer], env, "V1")["utility"] == 0.5


def test_learning_practice_reference_only_on_request():
    """A reference is revealed only at the start of a day after a request; a policy that never requests gets none."""
    for seed in range(12):
        env = practice.environment(None, seed, generic=True, horizon=10)
        if practice.unsound(env):
            continue
        for params in (None, candidate.RULES_LIKE):
            records = practice.run(env, params)["records"]
            for r in records:
                if r["served"]:
                    assert any(p["decision"] == "test_reference" for p in records[:r["day"] - 1])
        assert not any(r["served"] for r in practice.run(env, candidate.DEFER_EVERYTHING)["records"])


def test_learning_practice_sampled_runs():
    env = next(e for e in (practice.environment(NOISY, s, horizon=10) for s in range(20)) if not practice.unsound(e))
    zero = tuple([0.0] * len(candidate.RULES_LIKE))
    one = practice.run(env, zero, sample=True, rng=np.random.default_rng(1))["records"]
    two = practice.run(env, zero, sample=True, rng=np.random.default_rng(1))["records"]
    assert one == two
    greedy = [r["decision"] for r in practice.run(env, zero)["records"]]
    draws = [[r["decision"] for r in practice.run(env, zero, sample=True, rng=np.random.default_rng(k))["records"]]
             for k in range(4)]
    assert any(d != greedy for d in draws)
    with pytest.raises(ValueError):
        practice.run(env, zero, sample=True)


def test_learning_practice_nearest_state_seeding():
    pool, seeds = practice.variants(NOISY, range(60), 8, horizon=10)
    states = [practice.early_state(e) for e in pool]
    target = next(i for i, x in enumerate(states) if x is not None and sum(practice.distance(x, y) == 0
                                                                            for y in states if y is not None) == 1)
    chosen, chosen_seeds = practice.nearest(pool, seeds, 1, [states[target]])
    assert chosen_seeds == [seeds[target]] and chosen[0]["digest"] == pool[target]["digest"]
    two, _ = practice.nearest(pool, seeds, 3, [states[target]])
    assert len({e["digest"] for e in two}) == 3


def test_learning_practice_scaffold_candidate_is_the_harness_owners():
    """The practice individual's candidate is adopted by its simulated owner (harness_owner), never the owner."""
    env = practice.environment(NOISY, 1, horizon=10)
    db, gap = practice._born(env, candidate.RULES_LIKE)
    try:
        assert db.execute("SELECT decided_by FROM learning_candidates WHERE state='active'").fetchone() == \
            ("harness_owner",)
        assert record.active(db) is not None and gap is not None
    finally:
        db.close()
