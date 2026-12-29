"""nervous/skills.py, the sources of a service skill (lane PREDICTIVE repair): an MCP call is checked by the api level
only by the server's own answer (R-12: verdict `unknown` on the `same_channel`), so before this lane no service step
was ever source material and every service class ended `not_enough` however many episodes were verified on an
independent read-back (R-18). Such a call is now material when, and only when, the episode's goal was verified on
the independent channel (`skills.acknowledged`); an acknowledgement-only episode still gives nothing. Induction then
names what really stops it: the call's arguments are model-composed text (A4), never skill material
(`value_not_recorded`). The episodes are real ones: the harness's family C worlds (the records service's MCP server
in the sandbox) driven by the stand-in with no injected error."""
import pytest

from neuroscifi.acceptance.nervous import arms as armmod, run, standin, tasks
from neuroscifi.instance import store
from neuroscifi.nervous import config, record, skills
from neuroscifi.nervous.levels import sandbox

needs_sandbox = pytest.mark.skipif(sandbox.available() is not None, reason="no working bwrap sandbox on this machine")
MOVES = ("development/C/003-move", "development/C/009-move", "development/C/016-move")    # one server: contacts


@pytest.fixture
def moved(tmp_path):
    """Three contacts moved to their group on one individual; (db, [episode], [record])."""
    arm = armmod.get("full_owner_yes")
    (tmp_path / "w").mkdir()
    path = run._individual(tmp_path, arm, 0)
    db = store.open_existing(path)
    recs = []
    try:
        for task_id in MOVES:
            task = next(t for t in tasks.generate("development", "C") if t.id == task_id)
            recs.append(run.drive(db, path, arm, task, seed=0, errors=dict.fromkeys(standin.ERRORS, 0.0),
                                  workdir=tmp_path / "w"))
        eps = [record.episode(db, r[0]) for r in db.execute(
            "SELECT id FROM nervous_episodes WHERE environment='service' ORDER BY started_at, rowid")]
        yield db, eps, recs
    finally:
        db.close()


@needs_sandbox
def test_the_calls_of_an_episode_verified_on_a_read_back_are_sources(moved):
    db, eps, recs = moved
    assert [r["checker"]["verdict"] for r in recs] == ["pass"] * 3
    assert [(e["outcome"], e["channel"]) for e in eps] == [("verified", "independent")] * 3
    for ep in eps:
        steps = record.steps(db, ep["id"])
        assert steps and {(s["level"], s["op"], s["verdict"], s["channel"]) for s in steps} == \
            {("api", "mcp_call", "unknown", "same_channel")}            # the call's own answer only (R-12)
        found = skills.material(db, ep)
        assert [s["n"] for s in found["steps"]] == [s["n"] for s in steps]
    assert len(skills.candidates(db, eps[0]["intent_class"], eps[0]["env_class"], 3)) == 3


@needs_sandbox
@pytest.mark.parametrize("change", [{"channel": "same_channel"}, {"outcome": "partial"}, {"outcome": "unverified"}])
def test_an_acknowledgement_only_episode_gives_no_step(moved, change):
    db, eps, _ = moved
    ep = dict(eps[0], **change)                    # the goal not read back on the independent channel
    assert skills.material(db, ep)["steps"] == []
    assert not any(skills.acknowledged(s, ep) for s in record.steps(db, ep["id"]))


@needs_sandbox
def test_induction_of_the_service_class_stops_at_the_composed_arguments(moved, monkeypatch):
    db, eps, _ = moved
    learn = (db, eps[0]["intent_class"], eps[0]["env_class"], 0.0, config.NervousConfig())
    # each request is in words of its own (its plan names no parameter), and a wording is learned alone (CONTINUAL L24)
    assert skills.induce(*learn) == {"word": "not_enough", "skill": None}
    monkeypatch.setattr(skills, "WORDING_GROWTH", True)                  # taken together, what stops them is the calls
    out = skills.induce(*learn)
    assert out == {"word": "value_not_recorded", "skill": None}          # was `not_enough` before this lane
    assert db.execute("SELECT count(*) FROM nervous_skills").fetchone()[0] == 0
