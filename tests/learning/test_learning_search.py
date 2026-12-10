"""Search with reused states against independent best-of-N in one practice environment (RECURSIVE R4-A, spec 6
"Search with reused states"): the episode equals practice.run, a copy continues as the original, the search keeps to
its budget, beats or equals the greedy policy and verifies its best, best-of-N verifies its own, and the novelty
words: every result is `new_to_this_individual`, `reproduced` only by agreement, the two wider words set nowhere."""
import re
from pathlib import Path

import pytest

from neuroscifi.learning import candidate, practice, search

SIG = {"stratum": "d.mechanism", "noise": 0.1, "change_rate": 1.5, "reference_reliability": 0.7}


def _envs(n, base=4242):
    return practice.variants(SIG, range(base, base + 50 * n), n)[0]


@pytest.fixture(scope="module")
def envs():
    return _envs(3)


def test_learning_search_episode_lives_as_practice_run(envs):
    """Day by day, the Episode makes the decisions practice.run makes, and both utilities agree."""
    for env in envs:
        for params in (candidate.RULES_LIKE, candidate.DEFER_EVERYTHING):
            lived = practice.run(env, params)
            mine = search.live(env, params)
            assert [r["decision"] for r in mine] == [r["decision"] for r in lived["records"]]
            assert search.scored(mine, env, "V1")["total"] == pytest.approx(
                practice.reward(lived["records"], env, "V1")["total"])


def test_learning_search_branch_continues_as_the_original(envs):
    """A copy taken mid-episode (sqlite backup) has the original's digest and lives on to the same records."""
    env = envs[0]
    ep = search.Episode(env, candidate.RULES_LIKE)
    try:
        for _ in range(env["design"]["horizon"] // 2):
            ep.decide()
        copy = ep.branch()
        try:
            assert copy.digest() == ep.digest()
            while not ep.over:
                ep.decide()
                copy.decide()
            assert [r["decision"] for r in copy.finish()] == [r["decision"] for r in ep.finish()]
        finally:
            copy.close()
    finally:
        ep.close()


def test_learning_search_forced_action_wins_where_allowed(envs):
    """A forced decision takes the forced action at a branch point that allows it."""
    env = envs[0]
    ep = search.Episode(env, candidate.RULES_LIKE)
    try:
        while not ep.over:
            snap = ep.branch()
            record = ep.decide()
            if record.get("branch") and "defer" in record["allowed"] and record["action"] != "defer":
                forced = snap.decide(force="defer")
                assert forced["decision"] == "defer"
                snap.close()
                break
            snap.close()
        else:
            pytest.fail("no branch point where the rollout policy did not defer")
    finally:
        ep.close()


def test_learning_search_verify_agrees_with_the_reward(envs):
    for env in envs:
        for params in (candidate.RULES_LIKE, candidate.DEFER_EVERYTHING):
            s = search.scored(search.live(env, params), env, "V1")
            assert s["agree"] and s["verify"] == pytest.approx(s["total"])


def test_learning_search_keeps_its_budget_and_beats_the_greedy_policy(envs):
    for env in envs:
        greedy = search.scored(search.live(env, candidate.RULES_LIKE), env, "V1")["utility"]
        found = search.search(env, candidate.RULES_LIKE, budget=200, costs="V1")
        assert found["decisions"] <= 200
        assert found["best"]["utility"] >= greedy - 1e-12
        assert found["best"]["verified"]
        assert found["typical"] <= found["best"]["utility"] + 1e-12
        assert found["episodes"] >= 1 and found["nodes"] <= search.NODES
        assert found["reused"] == found["episodes"] - 1         # every episode after the first restarts from a copy
        assert found["novelty"] == "new_to_this_individual"


def test_learning_search_archive_bound_holds(envs):
    found = search.search(envs[1], candidate.RULES_LIKE, budget=150, costs="V1", nodes=3)
    assert found["nodes"] <= 3 and found["decisions"] <= 150 and found["best"]["verified"]


def test_learning_search_best_of_n_at_equal_budget(envs):
    for env in envs:
        found = search.best_of_n(env, candidate.RULES_LIKE, budget=200, costs="V1", seed=3)
        assert found["decisions"] <= 200 and found["episodes"] >= 1
        assert found["best"]["verified"]
        assert found["novelty"] == "new_to_this_individual"
        again = search.best_of_n(env, candidate.RULES_LIKE, budget=200, costs="V1", seed=3)
        assert again["best"]["utility"] == found["best"]["utility"]          # deterministic per seed


def test_learning_search_reproduced_only_by_agreement(envs):
    env = envs[0]
    first = search.search(env, candidate.RULES_LIKE, budget=120, costs="V1")
    second = search.search(env, candidate.RULES_LIKE, budget=120, costs="V1")
    assert search.agree(first, second)["novelty"] == "reproduced"
    far = dict(second, best=dict(second["best"], utility=second["best"]["utility"] + 1.0))
    assert search.agree(first, far)["novelty"] == "new_to_this_individual"
    unverified = dict(second, best=dict(second["best"], verified=False))
    assert search.agree(first, unverified)["novelty"] == "new_to_this_individual"


def test_learning_search_wider_novelty_words_are_set_nowhere():
    """The two wider words exist as values only: the package's source names them in search.NOVELTY's definition and
    nowhere else, and SET_BY_SYSTEM leaves them out."""
    assert set(search.NOVELTY) - set(search.SET_BY_SYSTEM) == {"new_solution_to_known_task", "candidate_original"}
    root = Path(search.__file__).resolve().parents[1]
    hits = []
    for path in root.rglob("*.py"):
        for n, line in enumerate(path.read_text().splitlines(), 1):
            if re.search(r"new_solution_to_known_task|candidate_original|NOVELTY\[[23]\]|NOVELTY\[-", line):
                hits.append((path.relative_to(root).as_posix(), line.strip()))
    assert hits == [("learning/search.py", 'NOVELTY = ("new_to_this_individual", "reproduced", '
                                            '"new_solution_to_known_task", "candidate_original")')]
