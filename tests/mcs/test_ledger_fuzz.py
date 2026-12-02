"""A seeded fuzz of the ledger's rows against every forget (ADR-091 decision 3; mcs/lineage.py): random journals in
several epochs, the executive asking and the owner answering with `mcs_observe` on, every forget kind of governance,
sweeps with consolidation on and off, checkpoints, and restores from each earlier checkpoint.

The oracle is independent of lineage: when a row first appears, the test notes the learning readings (journal events
with consent 'learn', consolidated readings: by seq) of every epoch its figure was computed from (its own epoch, an
epoch it names, the epoch its own continues; for an epoch match, every epoch). After every step, in the live file and
in every restored copy, no row survives one of whose noted readings is no longer held."""
import random

import pytest

from neuroscifi.instance import beliefs, checkpoints, evidence, executive, governance, store
from neuroscifi.instance.errors import InstanceError
from neuroscifi.mcs import lineage
from _ledger_world import DAY, T0, create

CAMERAS = ("cam-a", "cam-b")
PARTNERS = ("Quokka-Zed", "bo")


def _learning(db):
    out = {}
    for e, seq in db.execute("SELECT epoch, seq FROM evidence WHERE consent='learn' UNION "
                             "SELECT epoch, seq FROM evidence_consolidated"):
        out.setdefault(e, set()).add(seq)
    return out


def _rows(db):
    return {i: (family, epoch) for i, family, epoch in db.execute("SELECT id, family, epoch_digest FROM mcs_predictions")}


class Fuzz:
    def __init__(self, rng, tmp_path):
        self.rng, self.tmp, self.n, self.now = rng, tmp_path, 0, T0
        tmp_path.mkdir(parents=True, exist_ok=True)
        self.path = tmp_path / "live.sqlite"
        self.db = create(self.path, observe=True, evidence_ttl_seconds=int(3 * DAY))
        self.epochs, self.noted, self.archives = [], {}, []
        self.seen = {"rows": 0, "removed": 0, "restores": 0}
        self.copies = 0
        self.bits = {}

    def tick(self, seconds=1.0):
        self.now += seconds
        return self.now

    def note(self):
        """Note the readings every new row rests on (the oracle)."""
        db = self.db
        learning = _learning(db)
        names = {lineage.digest(db, e): e for e in self.epochs}
        for pid, (family, epoch_digest) in _rows(db).items():
            if pid in self.noted:
                continue
            epochs = {names[epoch_digest]}
            epochs |= {names[d] for (d,) in db.execute("SELECT ref_id FROM mcs_refs WHERE owner_id=? AND "
                                                       "ref_kind='epoch'", (pid,)) if d in names}
            link = beliefs.link(db, names[epoch_digest])
            if link:
                epochs.add(link["source_epoch"])
            if family == "epoch.match":
                epochs |= set(self.epochs)
            self.noted[pid] = {e: set(learning.get(e, ())) for e in epochs}
            self.seen["rows"] += 1

    def check(self, db, where):
        learning = _learning(db)
        for pid in _rows(db):
            assert pid in self.noted, (where, "a row the live file never had")
            for e, seqs in self.noted[pid].items():
                assert seqs <= learning.get(e, set()), (where, pid, e, sorted(seqs - learning.get(e, set())))

    # ---- the steps ----------------------------------------------------------------------------------------------

    def teach(self):
        if not self.epochs or (len(self.epochs) < 4 and self.rng.random() < .2):
            name = f"e{len(self.epochs)}"
            evidence.start_epoch(self.db, name, self.tick())
            self.epochs.append(name)
        e = self.rng.choice(self.epochs)
        flip = self.rng.choice((None, None, "camera", "word"))
        for k in range(self.rng.randrange(3, 10)):
            for channel, roots in (("camera", CAMERAS[:1 + (k % 2)]), ("word", PARTNERS), ("reference", ("r",))):
                root = self.rng.choice(roots)
                value = self.bits.setdefault((e, root), 0) ^ int(flip == channel and k > 1)
                extra = {"consent": "memory_only"} if self.rng.random() < .05 else {}
                if self.rng.random() < .05:
                    extra["sample_id"] = f"s{self.rng.randrange(5)}"
                self.n += 1
                action = self.n % 2
                evidence.observe(self.db, {"id": f"x{self.n:05d}", "epoch": e, "channel": channel, "action": action,
                                           "bit": value ^ action, "root": root, **extra}, self.tick())
        if flip:
            for root in (CAMERAS if flip == "camera" else PARTNERS):
                self.bits[(e, root)] = self.bits.get((e, root), 0) ^ 1

    def decide(self):
        if self.epochs:
            executive.decide(self.db, self.rng.choice(self.epochs), self.tick(), record=True)
            self.note()

    def answer(self):
        open_ = [i for (i,) in self.db.execute("SELECT id FROM pending WHERE resolved_at IS NULL")]
        if open_:
            try:
                executive.resolve(self.db, self.rng.choice(open_), "the owner's answer", self.tick(),
                                  confirm=self.rng.choice((True, False, None)))
            except InstanceError:
                pass        # e.g. a change question whose change is no longer suspected: the product refuses

    def forget(self):
        db, rng = self.db, self.rng
        before = len(_rows(db))
        kind = rng.choice(("event", "event", "event", "reading", "partner", "camera", "epoch"))
        if kind == "event":
            ids = [i for (i,) in db.execute("SELECT id FROM evidence")]
            if ids:
                governance.forget_evidence(db, rng.choice(ids), self.tick())
        elif kind == "reading":
            seqs = [s for (s,) in db.execute("SELECT seq FROM evidence_consolidated")]
            if seqs:
                governance.forget_consolidated(db, rng.choice(seqs), self.tick())
        elif kind == "partner":
            governance.forget_partner(db, rng.choice(PARTNERS[1:]), self.tick())
        elif kind == "camera":
            governance.forget_camera(db, CAMERAS[1], self.tick())
        elif len(self.epochs) > 1 and rng.random() < .3:
            e = rng.choice(self.epochs)
            governance.forget_epoch(db, e, self.tick())
            self.epochs.remove(e)
        self.seen["removed"] += before - len(_rows(db))

    def sweep(self):
        store.set_config(self.db, {"consolidation": self.rng.random() < .6}, self.tick())
        before = len(_rows(self.db))
        governance.sweep(self.db, self.tick(4 * DAY))
        self.seen["removed"] += before - len(_rows(self.db))

    def archive(self):
        self.archives.append(checkpoints.create(self.db, self.path, self.tmp / "cps", self.tick()))

    def restore(self):
        live = set(_rows(self.db))
        for n, archive in enumerate(self.archives):
            self.copies += 1
            dest = self.tmp / f"copy-{self.copies}.sqlite"
            checkpoints.restore(self.db, archive["id"], dest, self.tick())
            copy = store.connect(dest)
            try:
                assert set(_rows(copy)) <= live, "a restore brought back a row the live file no longer holds"
                self.check(copy, f"copy of archive {n}")
            finally:
                copy.close()
            self.seen["restores"] += 1


SEEDS, STEPS = range(8), 150


def _run(seed, where, *, check=True):
    rng = random.Random(seed)
    fuzz = Fuzz(rng, where)
    steps = [fuzz.teach] * 5 + [fuzz.decide] * 6 + [fuzz.answer] * 4 + [fuzz.forget] * 3 + [fuzz.sweep] + \
        [fuzz.archive] + [fuzz.restore]
    try:
        for _ in range(4):
            fuzz.teach()
        for step in range(STEPS):
            action = rng.choice(steps)
            action()
            if check:
                fuzz.check(fuzz.db, f"seed {seed} step {step} ({action.__name__})")
        if check:
            fuzz.restore()
    finally:
        fuzz.db.close()
    return fuzz.seen


@pytest.mark.parametrize("seed", SEEDS)
def test_no_row_survives_a_reading_it_was_computed_from(tmp_path, seed):
    assert _run(seed, tmp_path)["restores"] > 0


def test_the_fuzz_writes_and_removes_rows_and_catches_the_rule_switched_off(tmp_path, monkeypatch):
    """Not vacuous: across its seeds rows are written, forgets and sweeps remove some, copies are checked; and with
    the epoch rule switched off (only round 1's rules: the scope, the named reading, the question) the oracle fails."""
    totals = {"rows": 0, "removed": 0, "restores": 0}
    for seed in SEEDS:
        for key, n in _run(seed, tmp_path / f"plain{seed}", check=False).items():
            totals[key] += n
    assert totals["rows"] >= 20 and totals["removed"] >= 10 and totals["restores"] >= 20, totals
    monkeypatch.setattr(lineage, "_of_epochs", lambda db, salt, epochs: set())
    caught = 0
    for seed in SEEDS:
        try:
            _run(seed, tmp_path / f"off{seed}")
        except AssertionError:
            caught += 1
    assert caught >= len(SEEDS) // 2, caught
