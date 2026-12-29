"""One comparison of the `validation.variants` slot with nothing simulated: every skill was learned by the product from
three typed requests, tried on real copies, put in use by the gate and then used, and every run of the comparison is a
real trial in a real folder (growth/loop.py `_candidate`, nervous/trials.py). Only the model is scripted, and the clock is
the test's. tests/growth/methodkit.py replaces the trials; this file does not.

What it shows and what it does not. `edge_first` can do better than `seeded` only on a skill that passes every plainly
renamed copy and fails two of the four awkward ones (a space, an accent, a leading dot, 80 more characters). The
product makes such a skill from lessons whose file names are 195 characters long: a plain new name has 200, the most a
name may have (predicates.MAX_NAME), an accent or a dot makes 201. That is a fault the trials find by themselves; nothing
tells them. But it is not what made these skills fail in use: they failed because a file of the new name was there
already. A request that itself meets a limit of names leaves no failure to learn from: a longer source is not carried by
the skill, and a new name the file system refuses stops the task with an error (nervous/verify.py `_kind`). So that the
skills with long names are the ones that failed is the choice of this history. The adoption below is evidence that real
trials, the tally and the gate work together to an adoption, and none that `edge_first` is a better way to learn.
The second history is the same but for the length of the names, and there the same challenger is refused."""
import itertools

import chainkit as ck
import growthkit
import nervous_typedkit as typed
from neuroscifi.growth import cases, loop, methods
from neuroscifi.growth import store as growth
from neuroscifi.instance import learning_gate as gate

SLOT = ("validation", "variants")
CAP = 1_000_000
LONG, SHORT = 195, 12                               # the characters of a lesson's file name
# What a request does, in its order (M: a file gets a new name, F: a folder is made), and what else lies in the place:
# (files, folders). Each pair is a class of request of its own, so a lineage and a held-out group of its own. The longer
# ones come first: a request that two skills in use do together would be composed of them.
SHAPES = ("FFM", "FMF", "MFF", "MM", "FM", "MF", "M", "FFFF", "FFF", "FF", "F")
PLACES = tuple(itertools.product((0, 5), (0, 1, 3, 6)))


class History:
    """A scratch profile in which each class of request is learned and then used."""

    def __init__(self, tmp_path, monkeypatch):
        self.world = ck.World(tmp_path, monkeypatch, enabled=True)
        self.db, self.n = self.world.db, 0
        self.classes = [(shape, place) for shape in SHAPES for place in PLACES]

    def ask(self, shape, place, length, taken=False):
        """One request with names of its own. `taken`: a file of the last new name is there already."""
        self.n += 1
        files, goal, calls, said = [], [], [], []
        for k, does in enumerate(shape):
            name = f"n{self.n}k{k}"
            if does == "F":
                goal.append(typed.there(name))
                calls.append(typed.make(name))
                said.append(f"create a folder named {name}")
                continue
            old, new = name.ljust(length - 4, "o") + ".txt", f"{name}new.txt"
            files.append(old)
            goal += [typed.exists(new), typed.absent(old)]
            calls.append(typed.move(old, new))
            said.append(f"rename {old} to {new}")
        more, folders = place
        files += [f"more{i}.txt" for i in range(more)] + ([new] if taken else [])

        def folders_too():
            for i in range(folders):
                (self.world.ws / f"kept{i}").mkdir()
        return self.world.ask(" and ".join(said).capitalize(), files, goal, calls, before=folders_too)

    def learn(self, shape, place, length, *, lost):
        """Three requests, the acquisition the product makes of them, and one use: the skill's id."""
        for _ in range(3):
            done = self.ask(shape, place, length)
            assert (done.outcome, done.fired) == ("verified", False), done.events
        known = {s["id"] for s in self.world.skills()}
        ck.advance(self.world, cap=CAP)
        (skill,) = [s for s in self.world.skills("active") if s["id"] not in known]
        assert (skill["trials_passed"], skill["trials_failed"]) == (16, 0)
        used = self.ask(shape, place, length, taken=lost)
        assert used.fired, used.events
        assert self.world.uses(skill) == ((0, 1) if lost else (1, 0)), used.events
        self.world.machine.awake(6 * 3600.0)        # (a grant carries so many tasks a day)
        return skill

    def counted(self, lost, half):
        """The cases that are there, of one kind and one half."""
        return sum(c.lost == lost and cases.half(self.db, *SLOT, c.group) == half
                   for c in cases.found(self.db, *SLOT, self.world.clock()))

    def build(self, length_of_the_lost):
        """Skills that failed in use until five may show a fault and six are held out, then skills that went well until
        twenty are held out. The half of each is drawn by the product, from the individual and the lineage."""
        while self.counted(True, 0) < loop.MIN_LOSSES or self.counted(True, 1) < loop.QUOTA:
            self.learn(*self.classes.pop(0), length_of_the_lost, lost=True)
        while min(self.counted(True, 1), loop.HELD_LOSSES) + self.counted(False, 1) < loop.HELD_OUT:
            self.learn(*self.classes.pop(0), SHORT, lost=False)
        return self

    def compare(self, monkeypatch):
        """The whole of the method loop's work, in one call: the version it proposed, and the real trials it ran."""
        assert loop.located(self.db, self.world.clock())
        skills, tried = growthkit.rows(self.db, "nervous_skills"), growthkit.rows(self.db, "nervous_trials")
        ran = ck.begun(monkeypatch)
        ck.advance(self.world, cap=CAP, seconds=600.0, methods=True)
        assert (growthkit.rows(self.db, "nervous_skills"), growthkit.rows(self.db, "nervous_trials")) == (skills, tried)
        (made,) = [v for v in methods.versions(self.db, *SLOT) if v["parent"]]
        named = {ref for _, _, ref in growth.refs(self.db, "method", made["id"], "subject")}
        held = [c for c in cases.found(self.db, *SLOT, self.world.clock()) if c.ref[1] in named]
        assert len(held) == len({c.group for c in held}) == loop.HELD_OUT
        assert all(cases.half(self.db, *SLOT, c.group) == 1 for c in held)
        return made, held, len(ran)

    def in_force(self):
        return methods.active(self.db, *SLOT, self.world.clock())[1]


def test_real_trials_carry_a_challenger_through_the_gate_when_it_stops_six_skills_that_failed(tmp_path, monkeypatch):
    """Six fixes or more to no break, on twenty held-out skills (see the module's words for what this is no evidence of)."""
    history = History(tmp_path, monkeypatch).build(LONG)
    made, held, ran = history.compare(monkeypatch)
    lost = sum(c.lost for c in held)
    figures = made["evidence"]
    assert (made["rule"], made["state"], history.in_force()) == ("edge_first", "adopted", "edge_first")
    assert lost >= gate.LIMITS["method_fixes"] and loop.HELD_OUT - lost >= gate.LIMITS["method_sound"]
    assert {k: figures[k] for k in gate.METHOD_FIGURES if k != "cost_ratio"} == {
        "fixes": lost, "breaks": 0, "lost_correct": 0, "sound": loop.HELD_OUT - lost, "defective": lost, "unstable": 0}
    # 16 of 16 for the way in use, twice; the other stops a skill at its second failure: three of its own places, a space
    # (200 characters: it passes), an accent and a dot (201: they do not)
    assert ran == 2 * 16 * loop.HELD_OUT + 6 * lost + 16 * (loop.HELD_OUT - lost)
    assert history.db.execute("SELECT count(*) FROM improvement_ledger WHERE id=?", (made["ledger_id"],)).fetchone()[0] == 1


def test_real_trials_refuse_the_same_challenger_when_awkward_names_show_nothing(tmp_path, monkeypatch):
    """The same requests, failures and uses; only the names of the lessons are short. Every awkward copy passes."""
    history = History(tmp_path, monkeypatch).build(SHORT)
    made, held, ran = history.compare(monkeypatch)
    lost = sum(c.lost for c in held)
    assert (made["rule"], made["state"], history.in_force()) == ("edge_first", "rejected", "seeded")
    assert {k: made["evidence"][k] for k in gate.METHOD_FIGURES} == {
        "fixes": 0, "breaks": 0, "lost_correct": 0, "sound": loop.HELD_OUT - lost, "defective": lost, "unstable": 0,
        "cost_ratio": 1.0}
    assert ran == 3 * 16 * loop.HELD_OUT and made["ledger_id"] is None
