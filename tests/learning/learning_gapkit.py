"""A scratch individual whose learning record is written straight through learning/record.py, for the estimates, the
gap rule and the causes (RECURSIVE R3-A1): readings, decision rows, acts with their scored scopes, reference requests,
and changes the owner confirmed or rejected, each placed where a test needs it."""
from neuroscifi.instance import evidence, executive, governance, store
from neuroscifi.learning import config, features, record
from neuroscifi.learning import rule as seam

T0 = 1_800_000_000.0
DAY = 86_400.0
EPOCH = "desk"
CAMERA, OTHER, PARTNER, REFERENCE = "cam-a", "cam-b", "ana", "ref-1"
# a feature vector where nothing points anywhere: no change hypothesis, a reference root, no question
NEUTRAL = {"gain_share": -1.0, "margin": 0.0, "mechanism_distance": 0.0, "reference_bits": 0.0, "question_bits": 0.0,
           "budget_left": 1.0, "reference_root": 1.0, "kind_camera": 1.0, "kind_word": 0.0, "kind_mechanism": 0.0,
           "readings_since": 0.0, "change_rate": 0.0, "confident_errors": 0.0, "continues_setup": 0.0}


class Kit:
    def __init__(self, tmp_path, mode="propose", name="individual.sqlite", cost_vector="V1"):
        self.db = store.create(tmp_path / name, T0)
        config.save(self.db, config.LearningConfig(mode=mode, cost_vector=cost_vector), T0, by="owner:cli")
        self.digest = seam.digester(self.db)
        self.instance = store.birth(self.db)["instance_id"]
        self.n = 0
        self.epoch(EPOCH)

    def epoch(self, name, at=T0):
        evidence.start_epoch(self.db, name, at)

    def read(self, channel, root, value, *, epoch=EPOCH, at=None) -> int:
        """One learning reading (action 0, so the corrected reading is `value`); returns its seq."""
        self.n += 1
        evidence.observe(self.db, {"id": f"r{self.n}", "epoch": epoch, "channel": channel, "action": 0, "bit": value,
                                   "root": root}, at if at is not None else T0 + self.n)
        return self.db.execute("SELECT max(seq) FROM evidence").fetchone()[0]

    def readings(self, count, channel="camera", root=CAMERA, value=1, **kw) -> int:
        seq = None
        for _ in range(count):
            seq = self.read(channel, root, value, **kw)
        return seq

    def horizon(self) -> int:
        return self.db.execute("SELECT coalesce(max(seq), 0) FROM evidence").fetchone()[0]

    def decision(self, at, *, epoch=EPOCH, kind="act") -> int:
        with store.write(self.db):
            return self.db.execute("INSERT INTO decisions(epoch,state_version,decision,scope,reason,created_at) "
                                   "VALUES(?,1,?,NULL,'r',?)", (epoch, kind, at)).lastrowid

    def scope(self, name, *, epoch=EPOCH, stratum="d.camera", probability=0.9, held=1) -> dict:
        kind = seam.kind_of(name)
        return {"scope_digest": self.digest(epoch, name), "scope_kind": kind,
                "root_digest": None if kind == "mechanism" else governance.root_digest(self.instance,
                                                                                         name.split(":", 1)[1]),
                "stratum": stratum, "probability": probability, "held": held}

    def act(self, at, *, scope="camera:" + CAMERA, stratum="d.camera", probability=0.9, epoch=EPOCH, horizon=None,
            allowed=None, vector=None, held=1, **x) -> str:
        """An act's trace scoring one scope, which held relation `held`; `x` sets features by name over NEUTRAL
        (`vector`: the raw list)."""
        vector = [(NEUTRAL | x)[name] for name in features.NAMES] if vector is None else vector
        return record.write_trace(
            self.db, epoch_digest=self.digest(epoch), decision_id=self.decision(at, epoch=epoch), state_version=1,
            horizon=self.horizon() if horizon is None else horizon, stratum=stratum, rule="rules-v1",
            features=vector, allowed=allowed or {"act": 1.0, "test_reference": 0.0, "defer": 0.0}, action="act",
            confidence=probability, issued_at=at,
            scopes=[self.scope(scope, epoch=epoch, stratum=stratum, probability=probability, held=held)])

    def settle(self, tid, outcome, at, *, scope="camera:" + CAMERA, epoch=EPOCH, source=None):
        record.settle_scope(self.db, tid, self.digest(epoch, scope), outcome=outcome, at=at, source=source)

    def wrong(self, at, **kw) -> str:
        """An act settled wrong by the owner a little later."""
        tid = self.act(at, **{k: v for k, v in kw.items() if k != "source"})
        self.settle(tid, "wrong", at + 10, scope=kw.get("scope", "camera:" + CAMERA), epoch=kw.get("epoch", EPOCH),
                    source=kw.get("source"))
        return tid

    def unrefuted(self, at, **kw) -> str:
        tid = self.act(at, **kw)
        self.settle(tid, "unrefuted", at + 10, scope=kw.get("scope", "camera:" + CAMERA), epoch=kw.get("epoch", EPOCH))
        return tid

    def request(self, at, *, stratum="d.camera", epoch=EPOCH, horizon=None, outcome=None, settled_at=None) -> str:
        """A reference request's trace; settled with `outcome` when given."""
        tid = record.write_trace(
            self.db, epoch_digest=self.digest(epoch), decision_id=self.decision(at, epoch=epoch,
                                                                                 kind="test_reference"),
            state_version=1, horizon=self.horizon() if horizon is None else horizon, stratum=stratum,
            rule="rules-v1", features=[NEUTRAL[name] for name in features.NAMES],
            allowed={"act": 0.0, "test_reference": 1.0, "defer": 0.0}, action="test_reference", confidence=0.6,
            issued_at=at)
        if outcome is not None:
            source = "window" if outcome == "unanswered" else "reference"
            record.settle_trace(self.db, tid, outcome=outcome, source=source, settled_at=settled_at or at + 5,
                                elapsed=(settled_at or at + 5) - at, references_requested=1, questions_asked=0)
        return tid

    def change(self, scope, since, at, *, confirmed=True, epoch=EPOCH) -> int:
        """A change the owner confirmed (or rejected) at `at`, starting at evidence #`since`."""
        with store.write(self.db):
            return self.db.execute("INSERT INTO changepoints(epoch,scope,since_seq,pending_id,created_at,confirmed) "
                                   "VALUES(?,?,?,NULL,?,?)", (epoch, scope, since, at, int(confirmed))).lastrowid

    def answer(self, scope, at, *, confirm, since=None, epoch=EPOCH) -> dict:
        """The owner's answer to a question about a change of `scope`, as the product records it
        (executive.resolve): a confirmation of the change since evidence #`since`, or a rejection (the product then
        records the evidence horizon at the answer). Returns the change point row."""
        with store.write(self.db):
            pid = self.db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,'ask',?,?,?)",
                                  (epoch, scope, f"Did {scope} change since evidence #{since or 1}?", at - 1)).lastrowid
        return executive.resolve(self.db, pid, "yes" if confirm else "no", at, confirm=confirm)["changepoint"]

    def rows(self):
        """Every row of every table, for nothing-written checks."""
        names = [n for (n,) in self.db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE "
                                               "'sqlite_%' ORDER BY name")]
        return {n: self.db.execute(f"SELECT * FROM {n} ORDER BY rowid").fetchall() for n in names}

    def gaps(self):
        return self.db.execute("SELECT id, stratum, cause, status, scope_digest, boundary_wrong, next_word, "
                               "next_values FROM learning_gaps ORDER BY opened_at, id").fetchall()

    def refs(self, gap_id):
        return set(self.db.execute("SELECT kind, ref FROM learning_refs WHERE gap_id=?", (gap_id,)).fetchall())
