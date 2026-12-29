"""How two ways of learning are compared (growth/loop.py) and what it takes to change one (learning_gate, L19): held-out
cases, the way in use twice, the other once, six fixes to no break."""
import json

import pytest

import chainkit as ck
import growthkit as kit
import methodkit as mk
from neuroscifi.growth import cases, forecasts, loop, methods, queue
from neuroscifi.growth import store as growth
from neuroscifi.instance import learning_gate as gate
from neuroscifi.nervous import learn, record

DAY = kit.DAY


@pytest.fixture
def p(tmp_path, monkeypatch):
    p = mk.Profile(tmp_path / "i.sqlite")
    p.ran = mk.plant(monkeypatch)
    p.version = methods.active(p.db, *mk.VARIANTS, kit.T0)[0]
    yield p
    p.db.close()


def answers(*rows):
    """[(recorded lost, the way in use twice, the other)] as loop.tally reads them."""
    return [(lost, *ran) for lost, *ran in rows]


FIX, SAME, STUCK = (True, False, False, True), (False, True, True, True), (True, False, False, False)
BREAK, WAVERS = (False, True, True, False), (False, True, False, True)


@pytest.mark.parametrize("rows, wanted, passes", [
    ([FIX] * 6 + [SAME] * 14, {"fixes": 6, "breaks": 0, "sound": 14, "defective": 6, "unstable": 0}, True),    # 1/64
    ([FIX] * 5 + [STUCK] * 5 + [SAME] * 10, {"fixes": 5, "defective": 10}, False),                              # 1/32
    ([FIX] * 7 + [BREAK] + [SAME] * 12, {"fixes": 7, "breaks": 1, "lost_correct": 1}, False),                   # 9/256
    ([FIX] * 6 + [SAME] * 5 + [STUCK] * 9, {"sound": 5}, False),                                                # a quota
    ([FIX] * 7 + [WAVERS] * 13, {"fixes": 7, "unstable": 13, "sound": 13}, False),       # 1.96 * sqrt(13) = 7.07: 8 fixes
    ([FIX] * 8 + [WAVERS] * 12, {"fixes": 8, "unstable": 12}, True),                     # 1.96 * sqrt(12) = 6.79: 7
    ([FIX] * 1 + [SAME] * 19, {"fixes": 1, "unstable": 0}, False),
])
def test_the_figures_of_a_comparison_and_what_the_gate_makes_of_them(rows, wanted, passes):
    found = loop.tally(answers(*rows), 1.0)
    assert {k: found[k] for k in wanted} == wanted and tuple(found) == gate.METHOD_FIGURES
    assert gate._won(found) is passes


def test_a_case_counts_for_a_quota_only_when_the_way_in_use_does_again_what_was_recorded():
    """A loss it now gets right shows no fault of it; a good outcome it now misses twice shows nothing to lose."""
    found = loop.tally(answers((True, True, True, True), (False, False, False, True), (False, False, False, False)), 1.0)
    assert (found["fixes"], found["defective"], found["sound"], found["breaks"], found["lost_correct"]) == (1, 0, 0, 0, 0)
    assert loop.tally(answers((False, True, False, False)), 1.0)["lost_correct"] == 1      # right once was right


def test_the_way_in_use_runs_twice_and_the_other_once_on_the_same_held_out_cases(p):
    rows = mk.history(p, mk.VARIANTS, p.version)
    p.advance()
    held = {ref for _, ref in rows["losses"] + rows["sound"]}
    assert {sid for sid, *_ in p.ran} == held                                      # no case that found the fault
    for sid in held:
        seeded = [v for s, v, rule in p.ran if s == sid and rule == "seeded"]
        other = [v for s, v, rule in p.ran if s == sid and rule == "edge_first"]
        assert seeded == [*range(16)] * 2                                          # 16 of 16 reach the floor 0.80
        assert other == ([*range(16)] if (("skill", sid) in rows["sound"]) else [*range(5)])    # out at the second failure
    assert {rule for *_, rule in p.ran} == {"seeded", "edge_first"}
    assert p.rule(mk.VARIANTS) == "edge_first"


def test_nothing_of_a_comparison_is_counted_on_the_skills_it_tries(p):
    mk.history(p, mk.VARIANTS, p.version)
    before = kit.rows(p.db, "nervous_skills"), kit.rows(p.db, "nervous_trials")
    p.advance()
    assert p.rule(mk.VARIANTS) == "edge_first"
    assert (kit.rows(p.db, "nervous_skills"), kit.rows(p.db, "nervous_trials")) == before


def test_too_few_fixes_or_one_break_leave_the_way_in_use(p, monkeypatch):
    rows = mk.history(p, mk.VARIANTS, p.version)
    for _, ref in rows["losses"][:5]:                   # five of the ten faults show under no order of trials
        mk.PLANTED[ref] = "hidden"
    p.advance()
    assert p.states(mk.VARIANTS) == [("seeded", "baseline"), ("edge_first", "rejected")]
    held = methods.versions(p.db, *mk.VARIANTS)[-1]["evidence"]
    assert (held["fixes"], held["defective"]) == (5, 10)
    assert [(o["state"], o["decision_reason"]) for o in p.changes][:1] == [("rejected", "unsupported")]
    assert forecasts.forecasts(p.db, kind="method_effect")[0]["outcome"] == "failed"
    assert p.db.execute("SELECT count(*) FROM improvement_ledger").fetchone()[0] == 0


def test_one_good_outcome_lost_is_enough_to_refuse(p):
    rows = mk.history(p, mk.VARIANTS, p.version)
    mk.PLANTED[rows["sound"][0][1]] = "edge"            # (it works for the person, and the other way would stop it)
    p.advance()
    held = methods.versions(p.db, *mk.VARIANTS)[-1]
    assert held["state"] == "rejected" and (held["evidence"]["fixes"], held["evidence"]["breaks"]) == (10, 1)


def test_a_rejected_way_comes_back_only_on_new_evidence_and_new_cases(p):
    rows = mk.history(p, mk.VARIANTS, p.version)
    for _, ref in rows["losses"]:
        mk.PLANTED[ref] = "hidden"
    p.advance()
    p.days(8)                                           # the same record, day after day
    tried = [v["rule"] for v in methods.versions(p.db, *mk.VARIANTS) if v["parent"]]
    assert tried == ["edge_first"]                      # (the other one has no held-out case left)
    mk.history(p, mk.VARIANTS, p.version, probes=0, at=p.now - 2 * DAY)       # fresh cases to hold it to, no fresh loss
    p.advance()
    assert [v["rule"] for v in methods.versions(p.db, *mk.VARIANTS) if v["parent"]] == ["edge_first", "failed_first"]
    p.days(1)
    mk.history(p, mk.VARIANTS, p.version, at=p.now - 2 * DAY)                 # five new losses, twenty new cases
    p.advance()
    assert p.states(mk.VARIANTS)[1:] == [("edge_first", "rejected"), ("failed_first", "rejected"), ("edge_first", "adopted")]


def test_no_two_comparisons_of_a_slot_share_a_case(p):
    mk.history(p, mk.VARIANTS, p.version, losses=20, sound=20)
    for sid in list(mk.PLANTED):
        mk.PLANTED[sid] = "hidden"
    p.days(3)
    made = [v["id"] for v in methods.versions(p.db, *mk.VARIANTS) if v["parent"]]
    used = [{r for _, _, r in growth.refs(p.db, "method", m, "subject")} for m in made]
    assert len(used) == 2 and not used[0] & used[1] and [len(u) for u in used] == [20, 20]


def version_of(p, lineage, number, lost):
    """One more version of a lineage, lost or not, as mk.of makes the first of one."""
    p.n += 1
    mk.skill(p, p.n, made=p.now - 3 * DAY, at=p.now - 2 * DAY, slot=mk.VARIANTS, version=p.version, lineage=lineage,
             number=number, **({"state": "rolled_back", "reason": "live_failure", "good": 1, "bad": 2, "planted": "edge"}
                               if lost else {"good": 3}))


def lineages(p, method_id):
    return [p.db.execute("SELECT lineage FROM nervous_skills WHERE id=?", (r,)).fetchone()[0]
            for _, _, r in growth.refs(p.db, "method", method_id, "subject")]


def test_versions_of_one_lineage_are_one_case_of_a_comparison(p):
    """Six failures of one lineage are not six independent signs."""
    mk.history(p, mk.VARIANTS, p.version, losses=0, sound=14)
    one = f"{p.number(mk.VARIANTS, True):016x}"
    for number in range(1, 7):
        version_of(p, one, number, True)
    p.days(2)
    assert loop.located(p.db, p.now) and p.changes == []            # 15 lineages, one of them lost: neither is enough
    mk.history(p, mk.VARIANTS, p.version, probes=0, losses=6, sound=0)
    p.advance()
    (made,) = [v for v in methods.versions(p.db, *mk.VARIANTS) if v["parent"]]
    assert made["state"] == "adopted" and len(set(lineages(p, made["id"]))) == len(lineages(p, made["id"])) == 20


def test_a_lineage_that_one_comparison_used_decides_no_later_one(p):
    rows = mk.history(p, mk.VARIANTS, p.version)
    for _, ref in rows["losses"]:
        mk.PLANTED[ref] = "hidden"
    p.advance()
    (made,) = [v for v in methods.versions(p.db, *mk.VARIANTS) if v["parent"]]
    assert made["state"] == "rejected"
    mk.history(p, mk.VARIANTS, p.version, losses=0, sound=0, at=p.now - 2 * DAY)          # five new losses to find it by
    for n, group in enumerate(lineages(p, made["id"])):                                   # new versions of the same twenty
        version_of(p, group, 2, n < 10)
    p.days(2)
    assert len([v for v in methods.versions(p.db, *mk.VARIANTS) if v["parent"]]) == 1
    mk.history(p, mk.VARIANTS, p.version, probes=0, at=p.now - 2 * DAY)                   # twenty other lineages
    p.advance()
    assert len([v for v in methods.versions(p.db, *mk.VARIANTS) if v["parent"]]) > 1


def test_selection_by_chance_is_compared_like_any_other_and_never_switched_silently(p):
    """fixed_value against thompson: the choices that were made, chosen again."""
    version = methods.active(p.db, *mk.NEXT, kit.T0)[0]
    mk.history(p, mk.NEXT, version)
    # the way in use picks the higher score, which paid: it does not do again what was recorded, so nothing is proven
    p.advance()
    assert p.rule(mk.NEXT) == "fixed_value"
    (made,) = [v for v in methods.versions(p.db, *mk.NEXT) if v["parent"]]
    assert (made["rule"], made["state"], made["evidence"]["defective"]) == ("thompson", "rejected", 0)
    p.days(20)
    assert p.rule(mk.NEXT) == "fixed_value"


def test_an_interrupted_comparison_goes_on_and_runs_no_trial_twice(p):
    mk.history(p, mk.VARIANTS, p.version)
    for _ in range(200):
        calls = iter(range(40))
        p.advance(left=lambda: 600.0 if next(calls, None) is not None else 0.0)
        p.now += 60
        if p.rule(mk.VARIANTS) == "edge_first":
            break
    assert p.rule(mk.VARIANTS) == "edge_first"
    assert len(p.ran) == 20 * 32 + 10 * 16 + 10 * 5
    assert p.db.execute("SELECT used, method_used FROM nervous_trial_days").fetchall() == [(len(p.ran), len(p.ran))]


@pytest.mark.parametrize("slot", [mk.DUE, mk.RANK, mk.NEXT], ids="_".join)
def test_a_comparison_from_the_record_stops_at_the_next_case_when_the_person_returns(p, monkeypatch, slot):
    mk.history(p, slot, methods.active(p.db, *slot, kit.T0)[0])
    p.advance(left=lambda: 600.0 if not methods.versions(p.db)[-1]["parent"] else 0.0)     # to the proposal, no further
    real, ran, away = cases.right, [], [True]

    def right(*args):
        ran.append(args)
        away[0] = len(ran) < 4
        return real(*args)
    monkeypatch.setattr(cases, "right", right)
    p.advance(left=lambda: 600.0 if away[0] else 0.0)
    (step,) = [s for s in queue.steps(p.db) if s["kind"] == "compare"]
    assert len(ran) <= 2 * loop.RUNS and (step["state"], step["why"]) == ("queued", "unavailable")
    assert methods.versions(p.db, *slot)[-1]["state"] == "challenger"
    monkeypatch.setattr(cases, "right", real)
    p.advance()
    assert methods.versions(p.db, *slot)[-1]["state"] in ("adopted", "rejected")


def test_a_comparison_the_person_switched_off_meanwhile_puts_nothing_in_force(p):
    mk.history(p, mk.VARIANTS, p.version)
    p.advance(still=lambda: len(p.ran) < 100)           # (switched off after the hundredth trial)
    assert p.states(mk.VARIANTS) == [("seeded", "baseline"), ("edge_first", "challenger")]
    p.days(3, methods=False)
    assert p.rule(mk.VARIANTS) == "seeded"
    before = len(p.ran)
    p.advance()                                         # on again: what was tried stands, and is not tried twice
    assert p.rule(mk.VARIANTS) == "edge_first" and len(p.ran) == before


def test_what_was_forgotten_meanwhile_is_not_tried_and_leaves_too_few(p):
    rows = mk.history(p, mk.VARIANTS, p.version)
    p.advance(cap=400)
    gone = rows["sound"][3][1]
    kit.write(p.db, "DELETE FROM nervous_skills WHERE id=?", (gone,))
    before = len(p.ran)
    p.days(1)
    assert gone not in {s for s, *_ in p.ran[before:]}
    assert p.states(mk.VARIANTS)[-1] == ("edge_first", "rejected") and gone[3:] not in json.dumps(
        [v["evidence"] for v in methods.versions(p.db)])


# ---- on a real skill -------------------------------------------------------------------------------------------------

def test_a_rehearsal_is_the_trial_the_gate_saw_and_writes_nothing(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    ck.advance(world)
    (skill,) = world.skills("active")
    ran = [bool(t["passed"]) for t in record.trials(world.db, skill["id"]) if t["kind"] == "sandbox"]
    before = list(world.db.iterdump())
    again = [learn.rehearse(world.db, skill["id"], v, world.clock(), db_path=world.path, variants="seeded")
             for v in range(len(ran))]
    assert again == ran and list(world.db.iterdump()) == before
    seen = []
    real = learn.trials._run
    monkeypatch.setattr(learn.trials, "_run", lambda body, plan, *a: seen.append(json.dumps(plan)) or real(body, plan, *a))
    assert learn.rehearse(world.db, skill["id"], 3, world.clock(), db_path=world.path, variants="edge_first") is True
    assert learn.rehearse(world.db, skill["id"], 3, world.clock(), db_path=world.path, variants="seeded") is True
    assert seen[0] != seen[1]                                                      # an awkward name, and a plain one


def test_two_verified_parts_are_tried_as_a_whole(tmp_path, monkeypatch):
    import choicekit
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    choicekit.ordinary_use(world)
    ck.advance(world, cap=10_000)
    choicekit.whole(world)
    episode = record.episodes(world.db)[0]["id"]
    before = list(world.db.iterdump())
    assert learn.size_whole(world.db, [episode], "goal_order") == 2
    assert all(learn.rehearse_whole(world.db, [episode], "goal_order", v, world.clock(), db_path=world.path)
               for v in range(5))
    assert list(world.db.iterdump()) == before
    assert learn.rehearse_whole(world.db, [kit.episode_id(9)], "goal_order", 0, world.clock(), db_path=world.path) is False
