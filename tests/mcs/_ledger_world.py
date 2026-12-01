"""A small individual for the ledger's tests (tests/mcs/test_ledger*.py): one epoch whose partner is remounted (the
executive asks a change question about it), and a second epoch with the first setup again (it asks whether this is
the earlier setup). Everything goes through the product's own functions: evidence.observe, executive.decide and
executive.resolve."""
import types
import uuid

from neuroscifi.instance import evidence, executive, store

T0 = 1_800_000_000.0
DAY = 86_400.0
PARTNER = "Quokka-Zed"          # a private name: it must leave no trace in any MCS row, nor in the file after a forget
CAMERA = "cam-okapi"
INSTANCE = uuid.UUID(int=0x1B1B)


def create(path, *, observe, **config):
    """A new individual with the same instance id every time (so twin files agree on every digest)."""
    real = store.uuid
    store.uuid = types.SimpleNamespace(uuid4=lambda: INSTANCE)
    try:
        return store.create(path, T0, config=store.InstanceConfig(mcs_observe=observe, **config))
    finally:
        store.uuid = real


class World:
    """Readings in a fixed order; each call to `add` is one second after the last."""

    def __init__(self, db):
        self.db, self.n, self.ids = db, 0, {}

    def add(self, epoch, channel, root, corrected, **extra):
        self.n += 1
        action = self.n % 2
        out = evidence.observe(self.db, {"id": f"{epoch}-{self.n:04d}", "epoch": epoch, "channel": channel,
                                         "action": action, "bit": corrected ^ action, "root": root, **extra},
                               T0 + self.n)
        self.ids[out["seq"]] = f"{epoch}-{self.n:04d}"
        return out["seq"]

    def rounds(self, epoch, k, *, partner=0, camera=0):
        for i in range(k):
            self.add(epoch, "camera", CAMERA, camera)
            self.add(epoch, "word", PARTNER, partner)
            self.add(epoch, "reference", f"ref-{i % 3}", 0)

    def remounted(self, epoch="desk", now=T0 + 100):
        """Teach `epoch`, flip the partner's readings, and let the executive ask: the recorded decision."""
        evidence.start_epoch(self.db, epoch, T0)
        self.rounds(epoch, 12)
        self.rounds(epoch, 6, partner=1)
        return executive.decide(self.db, epoch, now, record=True)

    def returned(self, epoch="tomorrow", now=T0 + 200):
        """A second epoch with the first setup again: the executive asks whether it continues the first."""
        evidence.start_epoch(self.db, epoch, T0 + 150)
        self.rounds(epoch, 4)
        return executive.decide(self.db, epoch, now, record=True)


def rows(db, table="mcs_predictions"):
    return db.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()


def prediction(db, question):
    columns = [c[1] for c in db.execute("PRAGMA table_info(mcs_predictions)")]
    row = db.execute("SELECT * FROM mcs_predictions WHERE target_ref=?", (str(question),)).fetchone()
    return None if row is None else dict(zip(columns, row))


def refs(db, pid):
    return sorted(db.execute("SELECT ref_kind, ref_id FROM mcs_refs WHERE owner_id=?", (pid,)).fetchall())


def product(db):
    """Every table the executive writes besides MCS's, for comparing two runs."""
    return {t: db.execute(f"SELECT * FROM {t} ORDER BY rowid").fetchall()
            for t in ("pending", "decisions", "changepoints", "epoch_links", "counters", "belief_revisions",
                      "evidence", "evidence_consolidated")}
