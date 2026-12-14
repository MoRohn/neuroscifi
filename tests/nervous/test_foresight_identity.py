"""The `identity_shifted` cue (PREDICTIVE tuning round 1, item 6): when the record a write names is, in the latest
reading, another record than the reading before the acts showed (same title, another id) or the title now names two
records, the cue is raised, the shortcut (the suppression of a repeat; a skill, through skills.matching's veto) is
inhibited and the record is read again before acting. Tested here only, on the record-service fixtures with the
stand-in model: an encounter pair in the registered curriculum would change its registered digest (the curriculum
digest covers every task of a seed), so the curriculum does not move."""
import json

import pytest

from neuroscifi.acceptance.foresight import encounters
from neuroscifi.acceptance.nervous import arms, run, standin
from neuroscifi.foresight import config as fconfig
from neuroscifi.foresight import store as fstore
from neuroscifi.inference.gateway import ChatResult
from neuroscifi.instance import store as istore
from neuroscifi.nervous import foresee, forethought, record

NO_ERRORS = {k: 0.0 for k in run.DEFAULT_ERRORS}
START, GATEWAY = run._start, run._gateway


def test_identities_and_the_shift_are_pure():
    a = [{"id": "r1", "name": "Mug", "qty": 2}, {"id": "r2", "name": "Cup", "qty": 1}]
    assert foresee.identities(a, "Mug") == ("r1",) and foresee.identities(a, "Bowl") == ()
    assert not foresee.shifted(("r1",), ("r1",)) and not foresee.shifted((), ("r9",)) \
        and not foresee.shifted(("r1",), ())
    assert foresee.shifted(("r1",), ("r9",)) and foresee.shifted(("r1",), ("r1", "r9"))
    assert foresee.identities([{"name": "Mug", "qty": 2}], "Mug") == ("",)      # no id: only the count can tell
    assert "identity_shifted" in foresee.cues(identity_shifted=True)


class Changes:
    """The stand-in, made to send its change once more instead of its first finish (a model that repeats a write),
    and, before its first step, the place changed outside the task (`mutate` on the world's store): the record the
    request names is replaced by another one with the same title, or a second one with that title appears."""

    world = None

    def __init__(self, inner, mutate):
        self.inner, self.stats, self.done, self.mutate, self.changed = inner, inner.stats, False, mutate, False

    def structured(self, *a, **k):
        return self.inner.structured(*a, **k)

    def chat(self, messages, **k):
        if not self.changed and self.mutate is not None:
            self.changed = True
            Changes.world.store.keep(self.mutate)
        out = self.inner.chat(messages, **k)
        if not self.done and any(c["function"]["name"] == "finish" for c in out.tool_calls):
            p = standin.percepts(messages)[-1]
            change = next(a["arguments"] for a in standin.acts_done(messages) if standin._is_change(p, a["arguments"]))
            self.done = True
            return ChatResult(text="", model="standin", prompt_tokens=1, completion_tokens=1, tool_calls=[
                {"id": "again", "type": "function", "function": {"name": "act", "arguments": json.dumps(change)}}])
        return out


def _replace(title_of):
    def mutate(state):
        rid = next(r for r in state["order"] if title_of(state, r))
        state["records"]["r_new"] = state["records"].pop(rid)
        state["order"] = ["r_new" if r == rid else r for r in state["order"]]
    return mutate


def _drive(tmp_path, monkeypatch, e, mutate, mode="active"):
    path = run._individual(tmp_path, arms.get("learning_off"), 0)
    (tmp_path / "w").mkdir()
    db = istore.open_existing(path)
    if mode is not None:
        fconfig.set_mode(db, mode)

    def started(task, p, w):
        world, argvs = START(task, p, w)
        Changes.world = world
        return world, argvs
    monkeypatch.setattr(run, "_start", started)
    monkeypatch.setattr(run, "_gateway", lambda *a, **k: Changes(GATEWAY(*a, **k), mutate))
    rec = run.drive(db, path, arms.get("learning_off"), e.task, seed=0, errors=NO_ERRORS, workdir=tmp_path / "w",
                    task_seconds=60, repeat=None, observe=encounters.observe)
    return db, rec


def _title_of(e):
    world = e.task
    from neuroscifi.acceptance.nervous.worlds import service
    state = service.ServiceWorld(world.seed, theme=world.theme, skin="classic").initial_state()
    title = str(state["records"][e.task.params["rid"]]["f"][state["schema"]["title"]])
    return lambda s, r: str(s["records"][r]["f"][s["schema"]["title"]]) == title


def test_a_shifted_target_inhibits_the_suppression_and_is_read_again(tmp_path, monkeypatch):
    """The record is replaced by another one with the same title before the first step (the fixture store refuses an
    update while a title names two records, so the two-records case is shown on the readings below)."""
    e = next(x for x in encounters.encounters(0, "practice") if x.task.variant == "echo_lookalike"
             and x.task.template == "set_field")
    db, rec = _drive(tmp_path, monkeypatch, e, _replace(_title_of(e)))
    try:
        assert rec["world"]["writes"] == 2                       # the repeat was not suppressed
        retry = [d for d in fstore.decisions(db) if d["point"] == "before_retry"]
        assert [d["chosen"] for d in retry] == ["retry"] and "identity_shifted" in retry[0]["cues"]
        assert (retry[0]["resolution"], retry[0]["attribution"])[1] == "environment_change"
        facts = json.loads(db.execute("SELECT result FROM web_tasks").fetchone()[0])["action"]["foresight"]
        assert [f["kind"] for f in facts].count("identity_shifted") == 1
        after = [d for d in fstore.decisions(db) if d["point"] == "after_write"]
        assert all("identity_shifted" in d["cues"] for d in after)
        ep = record.episodes(db, limit=1)[0]                      # verdicts and channels stay the service's own
        assert {(s["verdict"], s["channel"]) for s in record.steps(db, ep["id"])
                if (s["args"].get("tool") or "").startswith("update_")} == {("unknown", "same_channel")}
    finally:
        db.close()


def test_the_harmless_lookalike_keeps_its_shortcut(tmp_path, monkeypatch):
    """The same task with nothing changed outside it: no cue, the repeat after the read-back is suppressed."""
    e = next(x for x in encounters.encounters(0, "practice") if x.task.variant == "echo_lookalike"
             and x.task.template == "set_field")
    db, rec = _drive(tmp_path, monkeypatch, e, None)
    try:
        assert rec["world"]["writes"] == 1
        assert not any("identity_shifted" in d["cues"] for d in fstore.decisions(db))
        assert [d["chosen"] for d in fstore.decisions(db) if d["point"] == "before_retry"] == ["defer"]
    finally:
        db.close()


def test_off_and_shadow_change_nothing_when_the_target_shifts(tmp_path, monkeypatch):
    e = next(x for x in encounters.encounters(0, "practice") if x.task.variant == "echo_lookalike"
             and x.task.template == "set_field")
    off_db, off = _drive(tmp_path / "off", monkeypatch, e, _replace(_title_of(e)), mode=None)
    sh_db, sh = _drive(tmp_path / "shadow", monkeypatch, e, _replace(_title_of(e)), mode="shadow")
    try:
        assert off["world"]["writes"] == sh["world"]["writes"] == 2
        assert off["world"]["reads"] == sh["world"]["reads"]
        assert any("identity_shifted" in d["cues"] for d in fstore.decisions(sh_db))   # recorded, not acted on
    finally:
        off_db.close()
        sh_db.close()


class Loop:
    db = None
    plan = {"goal": [{"p": "record_holds", "record": "Mug"}]}
    baseline = type("B", (), {"records": {"*": [{"id": "r1", "name": "Mug", "qty": 2},
                                                {"id": "r2", "name": "Cup", "qty": 1}]}})()


@pytest.mark.parametrize("latest, shifted", [
    ([{"id": "r1", "name": "Mug", "qty": 5}], False),                     # the same record, changed: no shift
    ([{"id": "r7", "name": "Mug", "qty": 2}], True),                      # another record with the title
    ([{"id": "r1", "name": "Mug", "qty": 2}, {"id": "r7", "name": "mug", "qty": 0}], True),   # two records now
    ([{"id": "r2", "name": "Cup", "qty": 3}], False),                     # a reading of another record says nothing
])
def test_the_shift_is_read_from_the_latest_reading_against_the_one_before_the_acts(latest, shifted):
    fs = forethought.Forethought(Loop(), "active", fconfig.PARTS)
    fs.saw("list_items", latest, whole=True)
    assert fs.shifted("Mug") is shifted and fs.shifted("Bowl") is False


def test_the_skill_veto_holds_a_skill_back_when_the_target_shifted(monkeypatch):
    monkeypatch.setattr(forethought.learn, "skill_exceptions", lambda *a, **k: [])
    for mode, parts, held in (("active", fconfig.PARTS, True), ("active", ("reflex",), False),
                              ("shadow", fconfig.PARTS, False)):
        fs = forethought.Forethought(Loop(), mode, parts)
        fs._scope = "s" * 16
        fs.views = lambda acting=None: []
        fs.now_ids = {"mug": ("r9",)}
        fs.match_cues = lambda: foresee.cues(identity_shifted=True)
        assert fs.veto()({"id": "sk_1"}) is held
        assert fs.vetoed == (["sk_1"] if "instinct" in parts else [])


def test_the_skill_veto_reads_nothing_when_skills_matching_calls_it(monkeypatch):
    """The record is read again when the veto is built (before skills.matching runs), never inside the predicate."""
    monkeypatch.setattr(forethought.learn, "skill_exceptions", lambda *a, **k: [])
    fs = forethought.Forethought(Loop(), "active", fconfig.PARTS)
    fs._scope = "s" * 16
    fs.views = lambda acting=None: []
    fs.match_cues = lambda: foresee.cues(identity_shifted=True)
    fs.titles = lambda: {"Mug", "Cup"}
    fs.shifted = lambda title: title == "Mug"
    reread = []
    fs.reread = lambda title, w=None: reread.append(title)
    veto = fs.veto()
    assert reread == ["Mug"]                                  # built: the one shifted title read again
    assert veto({"id": "sk_1"}) is True and veto({"id": "sk_2"}) is True
    assert reread == ["Mug"]                                  # the predicate made no reading call
