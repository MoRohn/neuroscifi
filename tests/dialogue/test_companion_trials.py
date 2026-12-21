"""Only an applied habit can be evaluated. A replay must yield to later owner choices."""
from contextlib import closing
from types import SimpleNamespace

import pytest

from neuroscifi.dialogue import config, learn, store, style, turn
from neuroscifi.instance import learning_gate as gate, store as instance
from test_core import Model, TALK
from test_storage import DAY, T0, three_conversations

START = T0 + 4 * DAY
NEEDED = gate.LIMITS["trial_conversations"]


@pytest.fixture
def individual(tmp_path):
    path = tmp_path / "trial.sqlite"
    with closing(instance.create(path, T0)) as db:
        three_conversations(db)  # Three independent requests for more detail.
        yield db, path


def _exchange(db, habit, treated, at, monkeypatch):
    # Choose a fresh thread in the requested arm. The real turn path resolves and records the style.
    while gate.trial_arm(habit["id"], thread := store.new_id("dh_")) != treated:
        pass
    monkeypatch.setattr(store, "thread_for", lambda db, person, now: thread)
    turn.answer(db, "hello again", at, gateway=Model("Hello.", read=TALK))
    (row,) = store.turns(db, store.OWNER, thread=thread)
    return row["detail"]["style"].get("length")


@pytest.mark.parametrize("exposed,override", [(0, -1), (0, 1), (NEEDED - 1, -1), (NEEDED, None)])
def test_trial_needs_enough_actual_uses_of_its_style(individual, monkeypatch, exposed, override):
    db, path = individual
    learn.consolidate(db, START)
    (habit,) = store.habits(db, store.OWNER, states=("trial",))
    # All controls are eligible. A preference can mask the trial even when it has the same direction.
    for i in range(NEEDED):
        at = START + (i + 1) * store.THREAD_GAP
        assert _exchange(db, habit, False, at, monkeypatch) is None
    for i in range(NEEDED):
        at = START + (NEEDED + i + 1) * store.THREAD_GAP
        if i == exposed:
            store.set_preference(db, store.OWNER, "length", override, at - 1)
        used = _exchange(db, habit, True, at, monkeypatch)
        assert used == ([1, "habit"] if i < exposed else [2 * override, "said"])

    with closing(instance.connect(path)) as observer:
        promoted = store.habits(observer, store.OWNER, states=("adopted",))
        assert [h["id"] for h in promoted] == ([habit["id"]] if exposed == NEEDED else [])


@pytest.mark.parametrize("change", ["correct", "pause", "forget", "unchanged"])
def test_replay_cannot_install_a_candidate_superseded_during_generation(individual, change):
    db, path = individual

    class Replay:
        changed = False

        def chat(self, messages, **kwargs):
            if not self.changed:
                with closing(instance.connect(path)) as owner:
                    if change == "correct":
                        store.set_preference(owner, store.OWNER, "length", -1, START + 1)
                    elif change == "pause":
                        config.set_(owner, {"learn": False}, START + 1)
                    elif change == "forget":
                        store.forget_learned(owner, store.OWNER, START + 1, dimension="length")
                self.changed = True
            # Give the old candidate a successful measured replay in the absence of the new decision.
            system = " ".join(m["content"] for m in messages if m["role"] == "system")
            fuller = style.DIMENSIONS["length"][2] in system
            return SimpleNamespace(text=" ".join(["word"] * (40 if fuller else 12)) + ".")

    gateway = Replay()
    summary = learn.consolidate(db, START, gateway=gateway)
    assert gateway.changed
    with closing(instance.connect(path)) as observer:
        live = store.habits(observer, store.OWNER, states=("trial", "adopted"))
        assert len(live) == summary["adopted"] == int(change == "unchanged")
