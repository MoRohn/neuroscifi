"""The worked example of spec 11.6: two linked changes of one way of learning, on a scratch profile with planted faults.

DEVELOPMENT CASE. The faults are planted, the trials are simulated and the history is written by hand, so that each change
has something to find. It shows that the loop runs and links its revisions. It is NO evidence that Neuro improves, on
these cases or on any other, and nothing may be scored with it."""
import growthkit as kit
import methodkit as mk
from neuroscifi.growth import methods
from neuroscifi.growth import store as growth

LABEL = "development case: planted faults, simulated trials"


def example(p) -> list[dict]:
    """The rows of the example, one a revision."""
    first = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    # skills that work with plain names and fail with awkward ones passed their trials, and failed in use
    mk.history(p, mk.VARIANTS, first, planted_lost="edge")
    p.advance()
    second = methods.active(p.db, *mk.VARIANTS, p.now)[0]
    p.days(20)
    # then others, made with the new way, that fail only where the request before had failed
    mk.history(p, mk.VARIANTS, second, planted_lost="early", at=p.now - 2 * kit.DAY)
    p.advance()
    out = []
    for v in methods.versions(p.db, *mk.VARIANTS):
        if v["parent"]:
            out.append({"label": LABEL, "rule": v["rule"], "before": methods.get(p.db, v["parent"])["rule"],
                        "parent": v["parent"], "id": v["id"], "rests_on": len(growth.refs(p.db, "method", v["id"], "evidence")),
                        "held_out": len(growth.refs(p.db, "method", v["id"], "subject")), **v["evidence"]})
    return out


def test_two_linked_changes_of_one_way_of_learning(tmp_path, monkeypatch):
    p = mk.Profile(tmp_path / "scratch.sqlite")
    mk.plant(monkeypatch)
    try:
        one, two = example(p)
        assert [(r["before"], r["rule"]) for r in (one, two)] == [("seeded", "edge_first"), ("edge_first", "failed_first")]
        assert two["parent"] == one["id"] and {r["label"] for r in (one, two)} == {LABEL}
        for r in (one, two):
            assert (r["rests_on"], r["held_out"]) == (5, 20)
            assert (r["fixes"], r["breaks"], r["lost_correct"], r["sound"], r["defective"], r["unstable"]) == (10, 0, 0, 10, 10, 0)
        # 10 cases of 32 trials against 10 of 5 and 10 of 16; then the second fault shows at the second trial
        assert (one["cost_ratio"], two["cost_ratio"]) == (round(210 / 320, 4), round(180 / 320, 4))
        assert p.states(mk.VARIANTS) == [("seeded", "superseded"), ("edge_first", "superseded"), ("failed_first", "adopted")]
        decided = [o["decided_by"] for o in p.changes]
        assert decided == [f"method:{one['id']}", f"method:{two['id']}"]
        # each change can be taken back, the last one first
        methods.revert(p.db, two["id"], {}, p.now)
        assert p.rule(mk.VARIANTS) == "edge_first"
    finally:
        p.db.close()
