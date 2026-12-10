"""What the learning record's tests share: an individual with evidence, decisions and a question, and the rows of
the learning record written on them through learning/record.py, as the cycle (RECURSIVE R2-B) will write them."""
from neuroscifi.instance import evidence, executive, governance, store
from neuroscifi.learning import record
from neuroscifi.mcs import lineage

T0 = 1_800_000_000.0
DAY = 86_400.0
EPOCH = "desk"
CAMERA, PARTNER = "cam-a", "ana"
DIGEST = "0123456789abcdef"


def individual(tmp_path, name="individual.sqlite"):
    path = tmp_path / name
    return store.create(path, T0), path


def teach(db, epoch=EPOCH, *, start=T0, n=8, camera=CAMERA, partner=PARTNER):
    """Readings of a camera and a word partner in `epoch`."""
    evidence.start_epoch(db, epoch, start)
    for i in range(n):
        channel, root = (("camera", camera), ("word", partner))[i % 2]
        evidence.observe(db, {"id": f"{epoch}-{root}-{i}", "epoch": epoch, "channel": channel, "action": i % 2,
                              "bit": (i // 2) % 2, "root": root}, start + 1 + i)


def decide(db, epoch=EPOCH, now=T0 + 100):
    """One recorded decision; returns its id."""
    executive.decide(db, epoch, now, record=True)
    return db.execute("SELECT max(id) FROM decisions").fetchone()[0]


def question(db, epoch=EPOCH, now=T0 + 100):
    """An owner's question (a pending row); returns its id."""
    with store.write(db):
        return db.execute("INSERT INTO pending(epoch,kind,scope,question,created_at) VALUES(?,'ask','x','q',?)",
                          (epoch, now)).lastrowid


def scope(db, kind, root, *, epoch=EPOCH, stratum="d.camera", probability=0.9, held=1):
    """One scored scope of a trace: digests of the scope and of its root, the relation the act held."""
    return {"scope_digest": lineage.digest(db, epoch, kind, root), "scope_kind": kind,
            "root_digest": governance.root_digest(store.birth(db)["instance_id"], root), "stratum": stratum,
            "probability": probability, "held": held}


def trace(db, decision_id, *, scopes=(), action="act", issued_at=T0 + 100, stratum="d.camera", **over):
    """A trace of one decision; returns its id."""
    row = {"epoch_digest": DIGEST, "decision_id": decision_id, "state_version": 3, "horizon": 8, "stratum": stratum,
           "rule": "rules-v1", "features": [0.5, 1, 0], "allowed": {"act": 0.7, "defer": 0.0}, "action": action,
           "confidence": 0.9, "issued_at": issued_at, "scopes": scopes} | over
    return record.write_trace(db, **row)


def gap(db, refs=(), *, stratum="d.camera", cause="poor_decision", now=T0 + 200, scope=None, **over):
    return record.open_gap(db, stratum=stratum, cause=cause, now=now, scope=scope, refs=refs,
                           boundary={"state_version": 3, "horizon": 8, "settled": 5, "wrong": 3}, **over)


def eligible(db, gap_id, *, now=T0 + 300, parent_id=None, destination="procedural"):
    """A candidate for `gap_id` that passed its test; returns its id."""
    cid = record.propose(db, gap_id, destination=destination, payload={"threshold": 0.7}, now=now,
                         parent_id=parent_id)
    record.judge(db, cid, training={"updates": 40}, divergence=0.1, test={"gain": 0.2}, rule_word="eligible",
                 now=now + 1)
    return cid


def count(db, table):
    return db.execute(f"SELECT count(*) FROM {table}").fetchone()[0]


def state(db, table, key):
    column = "status" if table == "learning_gaps" else "state"
    row = db.execute(f"SELECT {column} FROM {table} WHERE id=?", (key,)).fetchone()
    return row[0] if row else None
