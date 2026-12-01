"""The script of events of tests/mcs/test_identity.py, and what is read after each step.

It drives one individual through camera, partner and reference roots, a confirmed camera change, an answered partner
question, a second epoch that the owner links to the first ("continue there"), forgets of an event, a partner, a
consolidated reading and an epoch, and the sweep's expiry with consolidation; after every step it reads compute,
explain, decide (record=False), detect_change and match_epochs of every epoch, and at the end every table of beliefs,
decisions, questions and the evidence journal. It uses only functions that exist unchanged before and after MCS, so it
runs against this tree in the test's own process and, in a subprocess, against the code of the commit before MCS read
from git (`python _identity_script.py INDIVIDUAL.sqlite OUT.json` with that code first on PYTHONPATH).
"""
import json
import sys
import types
import uuid

T0 = 1_800_000_000.0
DAY = 86_400.0
INSTANCE = uuid.UUID(int=0x5EED)       # the same instance id everywhere: digests in labels and causes agree
TABLES = ("evidence", "evidence_consolidated", "tombstones", "decisions", "pending", "belief_revisions",
          "changepoints", "epoch_links", "counters", "deletion_log", "forgotten_roots", "forgotten_scopes", "epochs")


def run(path, *, config=None, emit=None, between=None):
    """Run the script on a new individual at `path`. config: the InstanceConfig it is born with (None: the defaults).
    emit(db, pending_id, epoch, scope): called when a question is opened (S2 writes MCS rows there).
    between(db, path) -> db: called once in the middle (the migrated state closes and reopens the file there).
    Returns {"seen": [[step, epoch, what, result]], "tables": {table: rows}}."""
    from neuroscifi.instance import beliefs, evidence, executive, governance, store
    from neuroscifi.instance.errors import InstanceError
    seen, count = [], [0]
    real = store.uuid
    store.uuid = types.SimpleNamespace(uuid4=lambda: INSTANCE)
    try:
        db = store.create(path, T0, config=config)
    finally:
        store.uuid = real

    def add(epoch, channel, root, corrected):
        count[0] += 1
        action = count[0] % 2
        return evidence.observe(db, {"id": f"{epoch}-{count[0]:04d}", "epoch": epoch, "channel": channel,
                                     "action": action, "bit": corrected ^ action, "root": root},
                                T0 + count[0])["seq"]

    def call(function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except InstanceError as error:
            return {"error": type(error).__name__, "message": str(error)}

    def look(step, now):
        for (epoch,) in db.execute("SELECT name FROM epochs ORDER BY name").fetchall():
            seen.append([step, epoch, "compute", call(beliefs.compute, db, epoch)])
            seen.append([step, epoch, "explain", call(beliefs.explain, db, epoch)])
            seen.append([step, epoch, "decide", call(executive.decide, db, epoch, now)])
            seen.append([step, epoch, "detect_change", call(beliefs.detect_change, db, epoch)])
            seen.append([step, epoch, "match_epochs", call(beliefs.match_epochs, db, epoch)])

    def ask(step, epoch, now):
        out = executive.decide(db, epoch, now, record=True)
        seen.append([step, epoch, "decide_recorded", out])
        if out["pending_id"] is not None and emit is not None:
            emit(db, out["pending_id"], epoch, out["scope"])
        return out

    evidence.start_epoch(db, "desk", T0)
    for k in range(12):
        add("desk", "camera", "cam-a", 0)
        add("desk", "word", "ana", 0)
        add("desk", "reference", f"ref-{k % 3}", 0)
    look("taught", T0 + 90)
    for k in range(6):                                       # the camera is remounted
        add("desk", "camera", "cam-a", 1)
        add("desk", "word", "ana", 0)
        add("desk", "reference", f"ref-{k % 3}", 0)
    look("remounted", T0 + 99)
    asked = ask("remounted", "desk", T0 + 100)
    seen.append(["confirmed", "desk", "resolve",
                 executive.resolve(db, asked["pending_id"], "yes, I remounted it", T0 + 101, confirm=True)])
    look("confirmed", T0 + 102)
    for bit in (0, 1, 0, 1):                                 # an ambiguous partner: the executive asks about it
        add("desk", "word", "bo", bit)
    asked = ask("ambiguous", "desk", T0 + 110)
    if asked["pending_id"] is not None:
        seen.append(["answered", "desk", "resolve",
                     executive.resolve(db, asked["pending_id"], "it means left", T0 + 111)])
    look("answered", T0 + 112)
    if between is not None:
        db = between(db, path)
        look("reopened", T0 + 113)
    evidence.start_epoch(db, "tomorrow", T0 + 120)
    for k in range(4):                                       # the original desk setup again
        add("tomorrow", "camera", "cam-a", 0)
        add("tomorrow", "word", "ana", 0)
        add("tomorrow", "reference", f"ref-{k % 3}", 0)
    look("tomorrow", T0 + 199)
    asked = ask("tomorrow", "tomorrow", T0 + 200)
    seen.append(["linked", "tomorrow", "resolve",
                 executive.resolve(db, asked["pending_id"], "yes, back at the desk", T0 + 201, confirm=True)])
    look("linked", T0 + 202)
    seen.append(["forget_event", "", "result", governance.forget_evidence(db, "desk-0004", T0 + 300)])
    look("forget_event", T0 + 301)
    seen.append(["forget_partner", "", "result", governance.forget_partner(db, "bo", T0 + 310)])
    look("forget_partner", T0 + 311)
    seen.append(["sweep", "", "result", governance.sweep(db, T0 + 8 * DAY)])
    look("sweep", T0 + 8 * DAY + 1)
    seq = db.execute("SELECT min(seq) FROM evidence_consolidated WHERE epoch='tomorrow'").fetchone()[0]
    seen.append(["forget_reading", "", "result", governance.forget_consolidated(db, seq, T0 + 8 * DAY + 10)])
    look("forget_reading", T0 + 8 * DAY + 11)
    seen.append(["forget_epoch", "", "result", governance.forget_epoch(db, "tomorrow", T0 + 8 * DAY + 20)])
    look("forget_epoch", T0 + 8 * DAY + 21)
    tables = {table: [list(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")] for table in TABLES}
    db.close()
    return json.loads(json.dumps({"seen": seen, "tables": tables}, sort_keys=True))


if __name__ == "__main__":
    out = run(sys.argv[1])
    with open(sys.argv[2], "w", encoding="utf-8") as handle:
        json.dump(out, handle, sort_keys=True)
