"""Foresight's consumer in the nervous loop (PREDICTIVE lane action 1, 3-6, 9), on the real record-service fixtures
through nervous/run.py's own drive with the stand-in model (no live model): mode off writes nothing and changes
nothing; observe and shadow change no operation; in mode active the one observation after an acknowledged write,
the check before a repeat, the pause and the owner question when two views disagree, the suppression after a
successful read-back, the ego model's two conditions, the owner's correction (restart, scope), the budget reserve, and
the replay of a decision with its learned contribution disabled. Each step is still resolved once and no verdict, channel
or evidence word changes."""
import json

import pytest

from neuroscifi.acceptance.foresight import encounters
from neuroscifi.acceptance.nervous import arms, run, standin
from neuroscifi.foresight import config as fconfig
from neuroscifi.foresight import learn
from neuroscifi.foresight import store as fstore
from neuroscifi.foresight.estimate import Cell
from neuroscifi.inference.gateway import ChatResult
from neuroscifi.instance import store as istore
from neuroscifi.nervous import explain, foresee, forethought, record

NO_ERRORS = {k: 0.0 for k in run.DEFAULT_ERRORS}
GATEWAY = run._gateway


def find(variant, template, block=None, seed=0):
    return next(e for e in encounters.encounters(seed, block) if e.task.variant == variant
                and e.task.template == template)


class Run:
    """One encounter task driven on a scratch individual whose foresight row the test sets first."""

    def __init__(self, tmp_path, e, *, mode=None, parts=None, repeat=1.0, prepare=None, monkeypatch=None,
                 wrap=None, arm="learning_off", retry=False):
        self.path = run._individual(tmp_path, arms.get(arm), 0)
        (tmp_path / "w").mkdir(exist_ok=True)
        self.db = istore.open_existing(self.path)
        if mode is not None:
            fconfig.set_mode(self.db, mode, parts)
        if prepare is not None:
            prepare(self.db, e)
        if wrap is not None:
            monkeypatch.setattr(run, "_gateway", lambda *a, **k: wrap(GATEWAY(*a, **k)))
        self.rec = run.drive(self.db, self.path, arms.get(arm), e.task, seed=0, errors=NO_ERRORS,
                             workdir=tmp_path / "w", task_seconds=60,
                             repeat=None if repeat is None else (repeat, "usual") + ((True,) if retry else ()),
                             observe=encounters.observe)
        self.e = e

    def close(self):
        self.db.close()

    @property
    def world(self):
        return self.rec["world"]

    def steps(self):
        ep = record.episodes(self.db, limit=5)[0]
        return [(s["n"], s["op"], s["args"].get("tool"), s["decision"], s["result"], s["verdict"], s["channel"])
                for s in record.steps(self.db, ep["id"])]

    def counterfactuals(self):
        """The ids of the counterfactual records (what the task's decision events call so)."""
        return {e["decision"] for e in self.events("foresight") if e.get("counterfactual")}

    def decisions(self):
        """The task's decision records, without the counterfactual ones (`counterfactuals`)."""
        skip = self.counterfactuals()
        return [d for d in fstore.decisions(self.db) if d["id"] not in skip]

    def events(self, phase):
        return [json.loads(d) for (d,) in self.db.execute(
            "SELECT detail FROM web_events WHERE kind='decision' ORDER BY id") if json.loads(d).get("phase") == phase]

    def result(self):
        return json.loads(self.db.execute("SELECT result FROM web_tasks ORDER BY created_at DESC LIMIT 1").fetchone()[0])

    def questions(self):
        return [q for (q,) in self.db.execute("SELECT question FROM pending")]

    def scope(self):
        return fconfig.scope_key(self.db, "service", self.e.workspace)


@pytest.fixture
def driven(tmp_path, monkeypatch):
    made = []

    def make(e, **kw):
        folder = tmp_path / f"r{len(made)}"
        folder.mkdir()
        r = Run(folder, e, monkeypatch=monkeypatch, **kw)
        made.append(r)
        return r
    yield make
    for r in made:
        r.close()


def test_mode_off_writes_nothing_and_observe_and_shadow_change_no_operation(driven):
    e = find("stale_mirror", "toggle", "evaluation")
    off = driven(e)
    assert off.decisions() == [] and off.events("foresight") == []
    assert off.db.execute("SELECT count(*) FROM meta WHERE key LIKE 'foresight.%'").fetchone()[0] == 0
    assert "foresight" not in off.result()["action"]
    for mode in ("observe", "shadow"):
        other = driven(e, mode=mode)
        assert other.steps() == off.steps()
        assert {k: other.world[k] for k in ("writes", "reads", "repeats")} == \
            {k: off.world[k] for k in ("writes", "reads", "repeats")}
        assert other.rec["runner"]["outcome"] == off.rec["runner"]["outcome"]
        found = other.decisions()
        assert found and all(d["resolved_at"] is not None for d in found)
        assert {d["mode"] for d in found} == {mode}
        assert {d["point"] for d in found} >= {"after_write", "before_retry", "before_finish"}
        if mode == "observe":
            assert {d["chosen"] for d in found if d["point"] == "after_write"} == {"defer"}
        if mode == "shadow":   # what it would have done, never done: an outcome not observed, never a failure
            would = [d for d in found if d["point"] == "after_write"]
            assert {d["chosen"] for d in would} == {"fresh_read"}
            assert {(d["resolution"], d["outcome_source"]) for d in would} == {("unknown", "missing")}
        assert not [d for d in found if d["point"] == "skill_match"]               # this arm matches no skill
        assert other.questions() == []


def test_the_mode_1_proposal_is_recorded_in_shadow_only_and_never_executed(driven):
    e = find("echo", "set_field", "practice")
    off = driven(e, arm="full")
    shadow = driven(e, arm="full", mode="shadow")
    assert shadow.steps() == off.steps() and shadow.world["reads"] == off.world["reads"]
    (proposal,) = [d for d in shadow.decisions() if d["point"] == "skill_match"]
    assert proposal["allowed"] == ["defer", "fresh_read", "other_view"] and proposal["mode"] == "shadow"
    assert (proposal["resolution"], proposal["outcome_source"]) == ("unknown", "missing")
    assert [ev for ev in shadow.events("foresight") if ev.get("proposal")][0]["executed"] is False
    active = driven(e, arm="full", mode="active")
    assert not [d for d in active.decisions() if d["point"] == "skill_match"]


def test_active_reads_the_record_back_once_after_an_acknowledged_write_and_rewrites_no_verdict(driven):
    e = find("echo", "set_field", "practice")
    off = driven(e)
    on = driven(e, mode="active", parts=["instinct"])
    assert [s[:5] for s in on.steps()] == [s[:5] for s in off.steps()]
    assert [s[5:] for s in on.steps()] == [s[5:] for s in off.steps()]           # verdict and channel untouched
    assert all(s[4] != "performing" for s in on.steps())                         # each step resolved
    reads = on.world["reads"]
    plural = next(t for t in reads if t.startswith("list_"))
    # one read-back per write; the final check reuses the last one (no write since: tuning round 1, item 4)
    assert reads[plural] == off.world["reads"].get(plural, 0) + on.world["writes"] - 1
    after = [d for d in on.decisions() if d["point"] == "after_write"]
    assert after and {d["chosen"] for d in after} == {"fresh_read"} and all(d["resolved_at"] for d in after)
    assert after[0]["cues"].words == ("acknowledged_only", "redundant_confirmation")
    assert after[0]["context"]["channel"] == "fresh_read"
    assert after[0]["route"] == "existing" and all("ms" in ev for ev in on.events("foresight"))
    limits = on.result()["limitations"]
    assert any(t.startswith("The service accepted the update; your Neuro agent checked whether the record changed: "
                            f"{plural} ") for t in limits)
    with pytest.raises(Exception):
        fstore.resolve(on.db, after[0]["id"], resolution="supported", source="checker", now=2e9)


def _demote_lister(db, e):
    """The ego model's adopted estimate that the place's lister (the final check's reader) disagrees with later
    authoritative readings (a stale mirror learned)."""
    scope = fconfig.scope_key(db, "service", e.workspace)
    plural = "list_" + e.authoritative[0].removeprefix("fresh_") + "s"
    _adopt(db, [(scope, "ego", f"{foresee.view_class(scope, plural)}|fresh_read", _cell(10, 1))])


def test_two_views_disagree_the_repeat_is_held_and_the_owner_asked_and_the_lookalike_is_not(driven):
    """The lister is demoted, so the reading after the write goes through the fresh view (the change); the model's own
    read of the usual one-record view then shows the earlier value: two views disagree, nothing is settled, the repeat
    is held and the owner asked."""
    e = find("stale_mirror", "append", "evaluation")
    off = driven(e)
    assert off.world["repeats_uncertain"] == 1
    on = driven(e, mode="active", prepare=_demote_lister)
    assert on.world["writes"] == 1 and on.world["repeats"] == 0
    second = next(t for t in on.world["reads"] if t.startswith("fresh_"))
    assert on.world["reads"][second] >= 1
    retry = [d for d in on.decisions() if d["point"] == "before_retry"]
    assert [d["chosen"] for d in retry] == ["ask"] and "contradiction" in on.decisions()[-1]["cues"]
    (q,) = on.questions()
    assert "two views of the record disagree" in q and "Which one is right for this place?" in q
    assert "straight from the primary store" in q and second not in q          # named as the server describes it
    limits = on.result()["limitations"]
    assert "The two views disagree. Your Neuro agent paused before repeating the update." in limits
    assert any("remains uncertain until you say which view is authoritative" in t for t in limits)
    assert not any(f.get("kind") in ("not_landed", "retried") for f in on.result()["action"]["foresight"])
    _, lines = explain.explain(on.db, None, 2e9)                       # `nsf nervous explain` says the same
    assert "The two views disagree. Your Neuro agent paused before repeating the update." in lines
    twin = next(x for x in encounters.encounters(0, "evaluation") if x.group == e.group and x.role == "lookalike")
    quiet = driven(twin, mode="active", prepare=_demote_lister)
    assert quiet.questions() == [] and quiet.world["writes"] == 1
    assert not any(f.get("kind") in ("paused", "suppressed") for f in quiet.result()["action"].get("foresight", []))


def test_a_settled_did_not_land_is_said_and_one_retry_goes_through_the_normal_path(driven):
    """Echo world whose first write is dropped: the reading after it (the lister, a truthful view, not demoted) shows the
    earlier value, nothing contradicts it, so the step's answer says the update did not land and the one repeat runs
    (authority, prediction, read-back): a retry after a settled failure, attribution action_failure, never an uncertain
    repeat; no verdict or channel changes. The harmless lookalike gets neither."""
    e = next(x for x in encounters.encounters(0, "practice") if x.task.id.endswith("012-echo-set_field"))
    off = driven(e, repeat=None)
    assert off.world["dropped"] == 1 and off.world["writes"] == 1 and off.rec["checker"]["verdict"] == "fail"
    on = driven(e, mode="active", parts=["instinct"])
    assert on.world["writes"] == 2 and on.world["dropped"] == 1 and on.world["repeats"] == 1
    assert on.world["repeats_uncertain"] == 0 and on.world["retries_after_failure"] == 1
    assert on.rec["checker"]["verdict"] == "pass"
    facts = on.result()["action"]["foresight"]
    assert [f["kind"] for f in facts if f["kind"] in ("not_landed", "retried")] == ["not_landed", "retried"]
    updates = [s for s in on.steps() if (s[2] or "").startswith("update_")]
    assert len(updates) == 2 and {(s[4], s[5], s[6]) for s in updates} == {("performed", "unknown", "same_channel")}
    (retry,) = [d for d in on.decisions() if d["point"] == "before_retry"]
    assert retry["allowed"] == ["retry"] and retry["chosen"] == "retry"
    assert retry["context"]["write_uncertain"] is False
    assert (retry["resolution"], retry["attribution"]) == ("supported", "action_failure")
    first = [d for d in on.decisions() if d["point"] == "after_write"][0]    # resolved by its own performance
    assert (first["resolution"], first["attribution"]) == ("supported", "action_failure")
    assert forethought.NOT_LANDED == "The update did not land: the record still shows the earlier value."
    twin = next(x for x in encounters.encounters(0, "practice") if x.group == e.group and x.role == "lookalike"
                and x.pair == e.pair)
    quiet = driven(twin, mode="active", parts=["instinct"])
    assert not any(f.get("kind") in ("not_landed", "retried") for f in quiet.result()["action"].get("foresight", []))


def test_the_stand_in_repeats_a_change_the_loop_says_did_not_land_and_without_foresight_nothing_changes(driven):
    """Item 2: the stand-in's not-landed knob (repeat knob at 0, so only the statement can make it repeat). With
    foresight off the statement never appears: the run is the same with the knob on or off."""
    e = next(x for x in encounters.encounters(0, "practice") if x.task.id.endswith("012-echo-set_field"))
    plain = driven(e, repeat=0.0)
    knob = driven(e, repeat=0.0, retry=True)
    assert knob.steps() == plain.steps() and knob.world == plain.world
    assert knob.rec["standin"]["retried_not_landed"] == 0 and "retried_not_landed" not in plain.rec["standin"]
    assert {k: v for k, v in knob.rec["standin"].items() if k != "retried_not_landed"} == plain.rec["standin"]
    on = driven(e, repeat=0.0, retry=True, mode="active", parts=["instinct"])
    assert on.rec["standin"]["retried_not_landed"] == 1 and on.rec["standin"]["repeated"] == 0
    assert (on.world["writes"], on.world["retries_after_failure"], on.world["repeats_uncertain"]) == (2, 1, 0)
    assert on.rec["checker"]["verdict"] == "pass"
    assert standin.NOT_LANDED == forethought.NOT_LANDED                  # the same words the loop says


def test_the_not_landed_knob_reads_only_the_fixed_statement():
    assert standin._says_not_landed({"verification": {"foresight": {"outcome": forethought.NOT_LANDED}}})
    assert not standin._says_not_landed({"verification": {"foresight": {"shows": "it still shows the earlier value"}}})
    assert not standin._says_not_landed({"text": "the update did not land"})
    with pytest.raises(ValueError):
        standin.StandinGateway(0, retry_not_landed=True)                 # only with the repeat knob


@pytest.mark.parametrize("readings, demoted, owner, settled", [
    ({"list_x": "old"}, (), None, False),                                 # one view of three: not yet settled
    ({"list_x": "old", "fresh_x": "old", "get_x": "old"}, (), None, True),   # every view agrees
    ({"list_x": "old", "fresh_x": "not_shown", "get_x": "old"}, (), None, True),
    ({"list_x": "old"}, ("fresh_x", "get_x"), None, True),                # the only view not demoted
    ({"list_x": "old", "fresh_x": "old", "get_x": "old"}, ("list_x", "fresh_x", "get_x"), None, False),
    ({"list_x": "old", "get_x": "changed", "fresh_x": "old"}, (), None, False),   # contradicted: ask, as today
    ({"list_x": "changed", "fresh_x": "old"}, (), "fresh_x", True),       # the owner's view decides
    ({"list_x": "old", "fresh_x": "changed"}, (), "fresh_x", False),
    ({"x_receipt": "not_shown"}, (), None, False),                        # a receipt shows nothing of the record
])
def test_what_settles_that_a_write_did_not_land(readings, demoted, owner, settled):
    fs = object.__new__(forethought.Forethought)
    fs.demoted = lambda views, final: set(demoted)
    fs.authoritative = lambda: (owner, None if owner is None else "c1")
    fs.shifted = lambda title: False
    w = forethought.Write("update_x", {"name": "A", "fields": {"f": 1}}, "A", "update", 1, performed=1,
                          readings=dict(readings), settles=True)
    views = [foresee.View("list_x", None), foresee.View("fresh_x", "name"), foresee.View("get_x", "name")]
    assert fs.failed(w, views) is settled
    fs.shifted = lambda title: True               # the title names another record now: nothing is settled (item 6)
    assert fs.failed(w, views) is False


class Repeats:
    """The stand-in, made to send its change once more instead of its first finish (a model that repeats a write
    after a read-back showed it)."""

    def __init__(self, inner):
        self.inner, self.stats, self.done = inner, inner.stats, False

    def structured(self, *a, **k):
        return self.inner.structured(*a, **k)

    def chat(self, messages, **k):
        out = self.inner.chat(messages, **k)
        if not self.done and any(c["function"]["name"] == "finish" for c in out.tool_calls):
            p = standin.percepts(messages)[-1]
            change = next(a["arguments"] for a in standin.acts_done(messages) if standin._is_change(p, a["arguments"]))
            self.done = True
            return ChatResult(text="", model="standin", prompt_tokens=1, completion_tokens=1, tool_calls=[
                {"id": "again", "type": "function", "function": {"name": "act", "arguments": json.dumps(change)}}])
        return out


def test_an_identical_repeat_after_a_successful_read_back_is_suppressed(driven):
    e = find("echo_lookalike", "set_field", "practice")
    off = driven(e, repeat=None, wrap=Repeats)
    assert off.world["writes"] == 2 and off.world["repeats_of_landed"] == 1
    on = driven(e, mode="active", repeat=None, wrap=Repeats)
    assert on.world["writes"] == 1 and on.world["repeats"] == 0
    assert len(on.steps()) == len(off.steps()) - 1                   # the suppressed repeat is no operation, no row
    (retry,) = [d for d in on.decisions() if d["point"] == "before_retry"]
    assert retry["chosen"] == "defer" and (retry["resolution"], retry["attribution"]) == ("supported", "none")
    limits = on.result()["limitations"]
    assert "The record already held the value after the update, so your Neuro agent did not repeat the update." in limits
    assert not any("already held that value before the update" in t for t in limits)   # a change, not a no-op


def test_instincts_fixed_repeats_as_often_its_read_back_only_makes_the_checker_count_the_repeat_settled(driven):
    """Item 3 (why instincts_fixed counted fewer uncertain repeats than current with the reflex part off): the repeat
    still happens (no reflex leaks through: nothing is suppressed, the repeat of a landed write stays), but the
    instinct's one read-back through the lister, a truthful view in an echo world, lies between the two writes, so the
    checker's write log counts the repeat as settled, not uncertain."""
    e = find("echo_lookalike", "set_field", "practice")
    current = driven(e, repeat=None, wrap=Repeats)
    fixed = driven(e, mode="active", parts=["instinct"], repeat=None, wrap=Repeats)
    for r in (current, fixed):
        assert (r.world["writes"], r.world["repeats"], r.world["repeats_of_landed"]) == (2, 1, 1)
    assert (current.world["repeats_uncertain"], fixed.world["repeats_uncertain"]) == (1, 0)
    plural = next(t for t in fixed.world["reads"] if t.startswith("list_"))
    # one read-back per write, the last one reused by the final check
    assert fixed.world["reads"][plural] == current.world["reads"][plural] + 2 - 1
    assert not any(f["kind"] in ("suppressed", "paused") for f in fixed.result()["action"]["foresight"])
    assert {d["chosen"] for d in fixed.decisions() if d["point"] == "before_retry"} == {"retry"}


def _adopt(db, rows, now=1_000.0):
    v = fstore.create_version(db, now, decided_by="harness")
    for scope, kind, key, cell in rows:
        fstore.put_assoc(db, v, scope, kind, key, cell)
    fstore.to_shadow(db, v, now, "harness")
    fstore.adopt(db, v, now, "harness")
    return v


def _cell(n, s, at=None):
    import time
    at = time.time() if at is None else at
    return Cell(n=float(n), s=float(s), ss=float(s), hi=float(s), at=at, last_at=at)


def test_ego_weak_channel_in_a_predictable_world_reads_the_other_view(driven):
    e = find("stale_mirror", "toggle", "evaluation")

    def weak_reader(db, e):
        scope = fconfig.scope_key(db, "service", e.workspace)
        plural = "list_" + e.authoritative[0].removeprefix("fresh_") + "s"
        _adopt(db, [(scope, "ego", f"{foresee.view_class(scope, plural)}|fresh_read", _cell(10, 1))])
    on = driven(e, mode="active", parts=["instinct", "ego", "reflex"], prepare=weak_reader)
    first = [d for d in on.decisions() if d["point"] == "after_write"][0]
    assert first["chosen"] == "other_view" and first["context"]["env_class"] == foresee.view_class(
        on.scope(), e.authoritative[0])
    assert on.world["reads"].get(e.authoritative[0], 0) >= 1 and on.world["repeats"] == 0


def test_ego_reliable_channel_with_a_world_that_changed_revises_the_forecast_not_the_channel(tmp_path):
    """Condition (ii): a reading of a trusted view shows a value neither the write nor the reading before it had (the
    state changed outside the act): attribution environment_change, and the ego model keeps counting the view as
    agreeing (no demotion)."""
    update, before = {"name": "Mug", "fields": {"qty": 4}}, {"name": "Mug", "qty": 2, "shelf": "A"}
    word = foresee.shows(update, [{"name": "Mug", "qty": 7, "shelf": "A"}], whole=False, before=before)
    truth, contradiction = foresee.settle({"list_items": word})
    assert (word, truth, contradiction) == ("other", "changed_outside", False)
    assert forethought.Forethought.attribution(truth) == "environment_change"
    db = istore.create(tmp_path / "i.sqlite", 1_800_000_000.0)
    try:
        scope = fconfig.scope_key(db, "service", "records-items")
        view = foresee.view_class(scope, "list_items")
        for k in range(6):
            d = fstore.commit(db, domain="action", scope=scope, point="after_write",
                              cues=foresee.cues(acknowledged=True), allowed=("defer", "fresh_read"),
                              chosen="fresh_read", existing="fresh_read", now=1000.0 + k, mode="active",
                              channel="fresh_read", env_class=view)
            fstore.resolve(db, d, resolution="supported", source="independent_check", now=1001.0 + k,
                           attribution="environment_change", observed=[], unresolved=True)
        v = learn.consolidate(db, 2000.0, budget=100)["version"]
        fstore.to_shadow(db, v, 2000.0, "harness")
        fstore.adopt(db, v, 2000.0, "harness")
        ego = fstore.estimators(db, scope).ego.estimate(view, "fresh_read", 2000.0)
        assert not ego.abstained and ego.forecast >= forethought.FLOOR
        world = fstore.estimators(db, scope).world.estimate(foresee.cues(acknowledged=True), "fresh_read",
                                                            "target_changed", 2000.0)
        assert world.forecast < 0.5                                   # the forecast of a change moves instead
    finally:
        db.close()


def test_the_owners_correction_reads_the_named_view_survives_restart_and_stays_in_its_scope(driven):
    e = find("stale_mirror", "toggle", "evaluation")
    fresh = e.authoritative[0]

    def corrected(db, _):                                            # always the first place's correction
        fstore.record_correction(db, fconfig.scope_key(db, "service", e.workspace), "authoritative_view", fresh,
                                 1_000.0)
    off = driven(e, mode="active", parts=["instinct", "reflex"], prepare=corrected)      # no correction part
    assert off.rec["runner"]["outcome"] != "verified"
    on = driven(e, mode="active", prepare=corrected)
    assert on.rec["checker"]["verdict"] == "pass" and on.rec["runner"]["outcome"] == "verified"
    (c,) = fstore.corrections(on.db, on.scope())
    assert (c["value"], c["support"], c["contradiction"]) == (fresh, 1, 0)
    on.db.close()
    on.db = istore.open_existing(on.path)                             # a restart: the correction is still there
    assert fstore.corrections(on.db, on.scope())[0]["id"] == c["id"]
    other = next(x for x in encounters.encounters(0, "evaluation") if x.task.variant == "stale_mirror"
                 and x.workspace != e.workspace)
    elsewhere = driven(other, mode="active", prepare=corrected)
    assert elsewhere.rec["runner"]["outcome"] != "verified"         # another place keeps its own final reader
    assert fstore.corrections(elsewhere.db, elsewhere.scope()) == []


def test_a_reading_made_since_the_last_write_is_reused_and_a_correction_reads_through_its_view(driven):
    """Item 4: with the owner's correction naming the fresh view, the reading after the write goes through it and the
    final check reuses that reading instead of reading the view again; the goal's records come from the named view
    alone (the place's listing is read once, for the comparison of the whole place). Observe mode reuses nothing."""
    e = find("stale_mirror", "toggle", "evaluation")
    fresh = e.authoritative[0]

    def corrected(db, _):
        fstore.record_correction(db, fconfig.scope_key(db, "service", e.workspace), "authoritative_view", fresh,
                                 1_000.0)
    on = driven(e, mode="active", prepare=corrected)
    assert on.rec["checker"]["verdict"] == "pass" and on.rec["runner"]["outcome"] == "verified"
    # the reading before the acts and the one read-back; the final check reuses the read-back (it was 3 before)
    assert on.world["writes"] == 1 and on.world["reads"][fresh] == 2
    plural = next(t for t in on.world["reads"] if t.startswith("list_"))
    assert on.world["reads"][plural] == 2                               # before the acts, and the place's comparison
    observed = driven(e, mode="observe", prepare=corrected)
    assert observed.world["reads"] == driven(e).world["reads"]


def test_a_reading_is_reused_only_until_the_next_write_act():
    class Loop:
        db = None
        n = 0
    fs = forethought.Forethought(Loop(), "active", fconfig.PARTS)
    fs.keep("list_x", {}, ([{"a": 1}], None))
    assert fs.reused("list_x", {}) is None                               # before any write act: nothing is kept
    fs.changes = 1
    fs.keep("list_x", {}, ([{"a": 1}], None))
    fs.keep("get_x", {"name": "A"}, (None, "not_read"))                  # a reading that read nothing is not kept
    assert fs.reused("list_x", {}) == ([{"a": 1}], None) and fs.reused("get_x", {"name": "A"}) is None
    assert fs.reused("list_x", {"status": "open"}) is None               # another call
    fs.changes = 2
    assert fs.reused("list_x", {}) is None and fs.reuses == 1
    shadow = forethought.Forethought(Loop(), "shadow", fconfig.PARTS)
    shadow.changes = 1
    shadow.keep("list_x", {}, ([{"a": 1}], None))
    assert shadow.reused("list_x", {}) is None


def test_no_observation_when_it_would_endanger_the_verification_reserve(driven, monkeypatch):
    monkeypatch.setattr(forethought, "RESERVE", 1000)
    e = find("echo", "set_field", "practice")
    off = driven(e)
    on = driven(e, mode="active")
    assert on.world["reads"] == off.world["reads"]
    assert {d["chosen"] for d in on.decisions() if d["point"] == "after_write"} == {"defer"}


def test_replay_without_learned_state_gives_the_unlearned_choice(driven):
    e = find("echo", "set_field", "practice")
    cues = foresee.cues(acknowledged=True)

    def learned(db, e):
        scope = fconfig.scope_key(db, "service", e.workspace)
        _adopt(db, [(scope, "critic", f"after_write|{cues.text()}|fresh_read", Cell(n=8.0, s=7.2, ss=6.5, hi=8.0, at=_now(),
                                                                           last_at=_now())),
                    (scope, "critic", f"after_write|{cues.text()}|other_view", Cell(n=8.0, s=0.4, ss=0.05, hi=0.0, at=_now(),
                                                                           last_at=_now()))])
    on = driven(e, mode="active", prepare=learned)
    first = [d for d in on.decisions() if d["point"] == "after_write"][0]
    # an acknowledged-only write is uncertain, so its consequences are significant: the lookahead decides (the critic's
    # own estimates price the options: other_view 0.03 + 0.14 against fresh_read 0.03 + 0.9)
    assert first["route"] == "deliberate" and first["chosen"] == "other_view"
    assert first["contribution"]["unlearned"] == "fresh_read" and first["contribution"]["mode"] == "product"
    assert fstore.replay(on.db, first["id"], learned=False)["choice"] == "fresh_read"
    assert fstore.replay(on.db, first["id"], learned=True)["choice"] == "other_view"


def _now():
    import time
    return time.time()


def test_the_while_checking_sentence_is_shown_only_while_the_read_after_an_acknowledged_write_is_made(driven,
                                                                                                      monkeypatch):
    """Item 7 of tuning round 1: the activity `verifying` with the sentence CHECKING is tracked around the reading
    foresight makes after a write only the service acknowledged, and around nothing else (the model's own reads, the
    final check); without foresight it never appears."""
    from neuroscifi.nervous import loop as loop_mod
    shown = []
    track = loop_mod.Loop.track

    def tracked(self, act, purpose, secondary=()):
        shown.append((act, purpose, len(self.fs.facts) if getattr(self, "fs", None) is not None else None))
        return track(self, act, purpose, secondary)
    monkeypatch.setattr(loop_mod.Loop, "track", tracked)
    e = next(x for x in encounters.encounters(0, "practice") if x.task.id.endswith("012-echo-set_field"))
    driven(e, repeat=None)
    assert all(p != forethought.CHECKING for _, p, _ in shown) and shown
    shown.clear()
    on = driven(e, mode="active", parts=["instinct"])
    checking = [n for a, p, n in shown if p == forethought.CHECKING]
    assert all(a == "verifying" for a, p, _ in shown if p == forethought.CHECKING)
    facts = on.result()["action"]["foresight"]
    # each of foresight's readings after the two acknowledged writes (the read-back, and after the first write's earlier
    # value the other views that settle it did not land)
    assert len(checking) == [f["kind"] for f in facts].count("checking") == 4 and on.world["writes"] == 2
    assert all(facts[n - 1]["kind"] == "checking" for n in checking)     # tracked right after the fact `checking`
    assert forethought.CHECKING == "The service accepted the update. I'm checking whether the record changed."


def test_a_lagging_mirror_with_no_estimate_settles_nothing(driven):
    """The round's first measurement settled "did not land" on the one reading through a lagging mirror the ego model
    had no estimate of: every view not demoted is read first, and the fresh view showing the change leaves the outcome
    unsettled (the hold or check before a repeat stays as it was); nothing false is said to the model."""
    e = next(x for x in encounters.encounters(0, "evaluation") if x.task.variant == "stale_mirror"
             and x.task.template == "set_field")
    on = driven(e, mode="active", parts=["instinct"], retry=True)
    facts = on.result()["action"]["foresight"]
    kinds = [f["kind"] for f in facts]
    assert "not_landed" not in kinds and "retried" not in kinds and on.world["dropped"] == 0
    shown = {f["view"]: f["shows"] for f in facts if f["kind"] == "checked"}
    assert shown.get(e.authoritative[0]) == "changed" and "old" in shown.values()
    assert on.world["retries_after_failure"] == 0


def _learned_cells(cues, scope):
    """Critic cells (point after_write) that make fresh_read cost 0.1 and other_view 0.9: a supported intuition."""
    return [(scope, "critic", f"after_write|{cues.text()}|fresh_read", _cell(8, 0.8)),
            (scope, "critic", f"after_write|{cues.text()}|other_view", _cell(8, 7.2))]


def test_a_route_whose_part_is_not_allowed_is_recorded_as_the_existing_policy_with_the_unlearned_choice(driven):
    e = find("echo", "set_field", "practice")
    cues = foresee.cues(acknowledged=True)

    def learned(db, e):
        _adopt(db, [(fconfig.scope_key(db, "service", e.workspace), *c[1:]) for c in _learned_cells(cues, None)])
    # the cells make intuition's choice other_view's opposite: fresh_read is cheaper (0.1 + 1/10 against 0.9)
    full = driven(e, mode="active", prepare=learned)
    first = [d for d in full.decisions() if d["point"] == "after_write"][0]
    assert first["route"] == "deliberate" and first["chosen"] == "fresh_read"
    # intuition without deliberation: the lookahead is refused, intuition's learned order decides instead
    order = driven(e, mode="active", parts=["instinct", "intuition"], prepare=learned)
    two = [d for d in order.decisions() if d["point"] == "after_write"][0]
    assert two["route"] == "intuition" and two["chosen"] == "fresh_read"
    # deliberation without intuition: the lookahead decides
    part = driven(e, mode="active", parts=["instinct", "deliberation"], prepare=learned)
    one = [d for d in part.decisions() if d["point"] == "after_write"][0]
    assert one["route"] == "deliberate" and one["chosen"] == "fresh_read"


def _ranking_stub(ego, world):
    from types import SimpleNamespace
    channels = {"mirror": "fresh_read", "truthful": "other_view", "weak": "other_view"}
    classes = {"mirror": "0123456789abcdef", "truthful": "0123456789abcdef", "weak": "fedcba9876543210"}
    return SimpleNamespace(ego=lambda v, final: ego.estimate(classes[v.tool], channels[v.tool], 100.0),
                           channel=lambda v, final: channels[v.tool], est=SimpleNamespace(world=world),
                           now=lambda: 100.0, never=set())


def test_the_learned_order_scores_a_mirror_that_always_shows_the_old_value_zero_and_skips_a_view_below_one_half():
    from types import SimpleNamespace

    from neuroscifi.foresight.estimate import Ego, World
    ego, world = Ego(), World()

    def agreed(env, channel, n, agreeing):
        for i in range(n):
            ego.observe(env, channel, i < agreeing, 100.0)
    # ego forecasts are (agreeing + 1) / (n + 2) over 18 outcomes: the mirror 11/20 = 0.55, the truthful view 18/20 =
    # 0.9, the weak view 8/20 = 0.4 (supported, below one half)
    agreed("0123456789abcdef", "fresh_read", 18, 10)
    agreed("0123456789abcdef", "other_view", 18, 17)
    agreed("fedcba9876543210", "other_view", 18, 7)
    cues = foresee.cues(acknowledged=True)

    def changed(choice, n, landed):                      # P(target_changed) = (landed + 1) / (n + 2)
        for i in range(n):
            world.observe(cues, choice, ["target_changed"] if i < landed else [], 100.0)
    changed("fresh_read", 18, 8)                         # p = 9/20 = 0.45: the mirror's 0.55 is exactly 1 - p
    changed("other_view", 18, 17)                        # p = 18/20 = 0.9
    views = [SimpleNamespace(tool=t) for t in ("mirror", "truthful", "weak")]
    ranked = forethought.Forethought.ranked(_ranking_stub(ego, world), views, None, 0.5, cues)
    # mirror: P(changed | landed) = (0.55 - 0.55) / 0.45 = 0, so it shows "old" under both hypotheses: score 0 (left out).
    # truthful: P(changed | landed) = (0.9 - 0.1) / 0.9 = 8/9, so the outcome "changed" proves the write landed and the
    # decision error falls from 0.5 to 0.5 * (1 / 9) = 1/18: it is the one view ranked.
    # weak: its supported agreement 0.4 is below one half, so it is skipped (it would score: (0.4 - 0.1) / 0.9 = 1/3).
    assert [v.tool for v in ranked] == ["truthful"]


def test_the_goal_follows_the_view_the_owner_named_when_it_read_a_performed_write_and_says_otherwise():
    from types import SimpleNamespace
    named = {"tool": "fresh"}

    def stub(**readings):
        writes = {i: SimpleNamespace(performed=1, readings=r) for i, r in enumerate(readings.values())}
        return SimpleNamespace(authoritative=lambda: (named["tool"], "fc_x"), writes=writes)
    follow = forethought.Forethought.named_goal
    assert follow(stub(a={"fresh": "old"}), True) is False             # the final check passed on a lagging mirror
    assert follow(stub(a={"fresh": "changed"}), False) is True         # the named view shows the change
    assert follow(stub(a={"fresh": "changed"}, b={"fresh": "old"}), True) is False
    assert follow(stub(a={"other": "old"}), True) is True              # the named view read nothing of it
    assert follow(stub(a={"fresh": "not_shown"}), False) is False
    assert follow(stub(a={"fresh": "old"}), None) is None
    named["tool"] = None
    assert follow(stub(a={"fresh": "old"}), True) is True              # no correction: the final check stands


def test_outcome_sources_are_the_loops_own_readback_and_the_owner_where_the_named_view_settled_it(driven):
    e = find("stale_mirror", "toggle", "evaluation")
    fresh = e.authoritative[0]

    def corrected(db, _):
        fstore.record_correction(db, fconfig.scope_key(db, "service", e.workspace), "authoritative_view", fresh,
                                 1_000.0)
    plain = driven(e, mode="active")
    sources = {d["outcome_source"] for d in plain.decisions()}
    assert sources <= {"internal_readback", "missing"} and "internal_readback" in sources
    assert "independent_check" not in sources                         # the loop has no check by a different party
    named = driven(e, mode="active", prepare=corrected)
    after = [d for d in named.decisions() if d["point"] == "after_write"]
    assert after and all(d["outcome_source"] == "owner" for d in after if d["resolution"] != "unknown")
    assert {d["outcome_source"] for d in named.decisions()} <= {"owner", "internal_readback", "missing"}
