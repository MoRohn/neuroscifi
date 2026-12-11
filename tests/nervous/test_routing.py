"""nervous/routing.py: the route statistic and the selection rule (NERVOUS SPEC 12.1-12.3)."""
from collections import Counter
from types import SimpleNamespace

import pytest

from nervous_loopkit import T0, individual
from neuroscifi.nervous import record, routing
from neuroscifi.nervous.policy import DEFAULT, Policy
from neuroscifi.nervous.vocab import LEVELS

ENV = SimpleNamespace(kind="web")
CLASS = "0123456789abcdef"


@pytest.fixture
def db(tmp_path):
    conn, _path = individual(tmp_path)
    try:
        yield conn
    finally:
        conn.close()


def pick(db, seed, levels=LEVELS, policy=DEFAULT, share=0.0):
    return routing.choose(db, ENV, "edit", levels, ["home"], seed, policy, env_class=CLASS, exploration_share=share)


def steps(db, level, verdict, times):
    for _ in range(times):
        routing.update(db, {"env_class": CLASS, "environment": "web", "verb": "edit", "level": level, "device": "home",
                            "verdict": verdict, "latency_ms": 100, "tokens": 0}, T0)


def put(db, level, s, f, latency_ms):
    record.put_route(db, (CLASS, "web", "edit", level, "home"),
                     {"s": s, "f": f, "n": int(s + f), "latency_ms": latency_ms, "tokens": 0.0, "updated_at": T0})


def test_prior_prefers_api_when_cold(db):
    counts = Counter(pick(db, routing.seed("cold", n))[0] for n in range(2000))
    assert counts.most_common(1)[0][0] == "api"
    assert counts["api"] > counts["structure"] > counts["vision"] > counts["input"]
    assert not db.execute("SELECT count(*) FROM nervous_routes").fetchone()[0]          # choosing writes nothing


def test_learned_failure_moves_choice(db):
    steps(db, "api", "fail", 30)
    steps(db, "cli", "pass", 5)
    counts = Counter(pick(db, routing.seed("warm", n), ("api", "cli"))[0] for n in range(300))
    assert counts["cli"] > 0.95 * 300
    row = record.route(db, (CLASS, "web", "edit", "api", "home"))
    assert row["f"] == pytest.approx(30) and row["s"] == 0 and row["n"] == 30
    assert record.route(db, ("*", "web", "edit", "api", "home"))["n"] == 30                # the aggregate row too


def test_seeded_reproducible(db):
    steps(db, "structure", "pass", 2)
    first = [pick(db, routing.seed("task", n), share=0.1) for n in range(1, 40)]
    again = [pick(db, routing.seed("task", n), share=0.1) for n in range(1, 40)]
    assert first == again and len({c[0] for c in first}) > 1
    assert routing.seed("task", 3) == int(__import__("hashlib").sha256(b"task:3").hexdigest()[:16], 16)


def test_tie_break_cost_then_order(db):
    put(db, "api", 1e6, 1e6, 900.0)                       # both arms near theta 0.5: within the tie of 0.02
    put(db, "cli", 1e6, 1e6, 100.0)
    assert {pick(db, routing.seed("tie", n), ("api", "cli"))[0] for n in range(30)} == {"cli"}     # cheaper wins
    put(db, "cli", 1e6, 1e6, 900.0)
    assert {pick(db, routing.seed("tie", n), ("api", "cli"))[0] for n in range(30)} == {"api"}     # then the order


def test_fixed_policy_ignores_statistics(db):
    steps(db, "api", "fail", 40)
    fixed = Policy(routing="fixed")
    assert {pick(db, routing.seed("fixed", n), policy=fixed) for n in range(20)} == {("api", "home", None, False)}
    assert pick(db, 1, ("cli", "input"), policy=Policy(routing="fixed", levels=("input",)))[0] == "input"
    assert pick(db, 1, ("cli",), policy=Policy(routing="fixed", levels=("input",))) is None
