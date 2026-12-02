"""A randomised script of events for the belief hook's identity matrix (ARCHITECTURE 13, lane 4-B), and the Wave 4
states it stages.

`run(path, seed, state)` drives one individual from `random.Random(seed)`: two epochs of camera, word and reference
readings with drawn error rates, scopes that flip (changes the owner may confirm, reject or leave), copied samples,
recorded decisions with the owner's drawn answers, a second epoch the owner may link to the first, the forget of one
reading, of a partner and of a consolidated reading, and the sweep's expiry. Right after the first day it stages
`state` (STATES) by writing rows within the schema's rules, then forgets the first reading of desk's camera c0 (in
every state, so that S8's forget is part of every run). After each later day it reads compute, explain, decide
(record=False), detect_change and match_epochs of every epoch, and at the end every table of beliefs, decisions,
questions and the journal.

It uses only functions that exist unchanged at HEAD and at this lane's tree, so it runs in the test's process and,
in a subprocess, with HEAD's code read from git (`python _hook_script.py OUT.json SEED STATE...`, with that code
first on PYTHONPATH and this folder as the script's own)."""
import json
import random
import sys
import types
import uuid

T0 = 1_800_000_000.0
DAY = 86_400.0
INSTANCE = uuid.UUID(int=0x4B4B)
TABLES = ("evidence", "evidence_consolidated", "tombstones", "decisions", "pending", "belief_revisions",
          "changepoints", "epoch_links", "counters", "deletion_log", "forgotten_roots", "forgotten_scopes", "epochs")
# state -> (setting, promoted, revisions of desk's camera c0 as (state, value index), revisions of desk's word p0)
STATES = {
    "S1": (None, False, (), ()),
    "S3": ("shadow", True, (("applied", 3),), (("applied", 0),)),
    "S4": ("propose", False, (("applied", 3),), (("applied", 0),)),
    "S4r": ("propose", "revert", (("applied", 3),), (("applied", 0),)),
    "S5": ("propose", True, (), ()),
    "S6": ("propose", True, (("applied", 3), ("rolled_back", 1)), (("applied", 2), ("rolled_back", 1))),
    "S7": ("propose", True, (("applied", 3), ("reset", 1)), (("applied", 0), ("reset", 1))),
    "S8": ("propose", True, (("applied", 3),), ()),
    "S9": ("off", True, (("applied", 3),), (("applied", 2),)),
    "ON": ("propose", True, (), (("applied", 3),)),         # a profile in force: must differ (the check can fail)
}


def stage(db, state, now):
    """Write `state`'s rows: the setting, the improvement-ledger row, and profile revisions of desk's c0 and p0."""
    from neuroscifi.instance import store
    setting, promoted, camera, word = STATES[state]
    if setting is None:
        return
    from neuroscifi.mcs import contracts, lineage, registry
    from neuroscifi.webcortex import strategies
    if setting == "off":
        store.set_config(db, {"mcs_plasticity": "propose"}, now)
    store.set_config(db, {"mcs_plasticity": setting}, now)
    for decision in (("retain", "revert") if promoted == "revert" else ("retain",) if promoted else ()):
        strategies.record(db, capability=contracts.PLASTICITY_CAPABILITY, level=2, change="M1", evidence={},
                          generalisation={}, regressions={}, cost={}, reproducibility={}, decision=decision,
                          decided_by="owner", now=now)
    import _w4_rows as w4
    with store.write(db):
        for channel, root, revisions in (("camera", "c0", camera), ("word", "p0", word)):
            if not revisions:
                continue
            scope, epoch = lineage.digest(db, "desk", channel, root), lineage.digest(db, "desk")
            (_, index), *later = revisions
            pid = w4.draft(db, scope, epoch, w4.deficiency(db, scope, epoch, to_index=index), to_index=index)
            w4.advance(db, pid, "experimenting", "supported", "approved", "applied")
            for kind, back in later:
                if kind == "rolled_back":
                    w4.advance(db, pid, "rolled_back", back_to=back)
                else:
                    by = any(c[1] == "by" for c in db.execute("PRAGMA table_info(mcs_profiles)"))    # schema 24
                    db.execute("INSERT INTO mcs_profiles(scope_digest,epoch_digest,parameter,revision,value_index,"
                               "state,proposal_id,applied_at,applied_state_version,basis" + (",by" if by else "")
                               + ") VALUES(?,?,?,2,?,'reset',NULL,?,?,?" + (",'sentinel'" if by else "") + ")",
                               (scope, epoch, registry.READING_ERROR, back, now, store.state_version(db),
                                json.dumps({"a": 9, "b": 3, "segment_start": 0}, separators=(",", ":"))))

def run(path, seed, state="S1"):
    """Returns {"seen": [[step, epoch, what, result]], "tables": {table: rows}} as canonical JSON values."""
    from neuroscifi.instance import beliefs, evidence, executive, governance, store
    from neuroscifi.instance.errors import InstanceError
    rng = random.Random(seed)
    seen, count, clock = [], [0], [T0]
    real = store.uuid
    store.uuid = types.SimpleNamespace(uuid4=lambda: INSTANCE)
    try:
        db = store.create(path, T0)
    finally:
        store.uuid = real
    error = {f"{c}{i}": rng.choice((0.02, 0.05, 0.10, 0.20)) for c in "cpr" for i in range(3)}
    truth = {key: rng.randint(0, 1) for key in error}
    channel_of = {"c": "camera", "p": "word", "r": "reference"}

    def tick(seconds=1.0):
        clock[0] += seconds
        return clock[0]

    def call(function, *args, **kwargs):
        try:
            return function(*args, **kwargs)
        except InstanceError as exc:
            return {"error": type(exc).__name__, "message": str(exc)}

    def add(epoch, key):
        count[0] += 1
        action = rng.randint(0, 1)
        corrected = truth[key] ^ (rng.random() < error[key])
        record = {"id": f"{epoch}-{count[0]:05d}", "epoch": epoch, "channel": channel_of[key[0]], "action": action,
                  "bit": corrected ^ action, "root": key}
        if key[0] != "r" and rng.random() < 0.08:
            record["sample_id"] = f"s-{key}-{rng.randint(0, 3)}"         # a copied sample now and then
        return evidence.observe(db, record, tick())

    def day(epoch, readings, keys):
        chosen = rng.sample(keys, min(4, len(keys)))
        for _ in range(readings):
            add(epoch, rng.choice(chosen))
        if rng.random() < 0.6:                                          # a scope changes
            flipped = rng.choice([k for k in keys if k[0] != "r"])
            truth[flipped] ^= 1
        elif rng.random() < 0.3:                                        # the mechanism changes: every reading flips
            truth.update({key: bit ^ 1 for key, bit in truth.items()})
        out = executive.decide(db, epoch, tick(), record=True)
        seen.append([count[0], epoch, "decide_recorded", out])
        if out["pending_id"] is not None and rng.random() < 0.9:
            kind, scope, question = db.execute("SELECT kind, scope, question FROM pending WHERE id=?",
                                               (out["pending_id"],)).fetchone()
            change = kind == "calibrate" or kind == "ask" and question.startswith("Something changed")
            confirm = rng.choice((True, True, False, None)) if change else \
                rng.choice((True, True, False)) if scope.startswith("epoch:") else None
            seen.append([count[0], epoch, "resolve", call(executive.resolve, db, out["pending_id"], "answered",
                                                          tick(), confirm=confirm)])

    def look(step):
        now = tick()
        for (epoch,) in db.execute("SELECT name FROM epochs ORDER BY name").fetchall():
            seen.append([step, epoch, "compute", call(beliefs.compute, db, epoch)])
            seen.append([step, epoch, "explain", call(beliefs.explain, db, epoch)])
            seen.append([step, epoch, "decide", call(executive.decide, db, epoch, now)])
            seen.append([step, epoch, "detect_change", call(beliefs.detect_change, db, epoch)])
            seen.append([step, epoch, "match_epochs", call(beliefs.match_epochs, db, epoch)])

    keys = list(error)
    original = dict(truth)
    evidence.start_epoch(db, "desk", tick())
    for key in ("c0", "p0", "c1", "p1", "r0"):                         # every staged scope holds a reading
        add("desk", key)
    day("desk", 20, keys)
    stage(db, state, tick())
    first = db.execute("SELECT id FROM evidence WHERE epoch='desk' AND root='c0' ORDER BY seq LIMIT 1").fetchone()[0]
    seen.append(["forget_c0", "", "result", governance.forget_evidence(db, first, tick())])
    for _ in range(6):
        day("desk", rng.randint(10, 30), keys)
        look(f"desk-{count[0]}")
    evidence.start_epoch(db, "next", tick())
    if rng.random() < 0.7:                                              # the desk setup returns
        truth.update(original)
    for _ in range(2):
        day("next", rng.randint(3, 8), keys[:2] + keys[3:5] + keys[6:7])
        look(f"next-{count[0]}")
    seen.append(["forget_partner", "", "result", call(governance.forget_partner, db, "p2", tick())])
    look("forget_partner")
    seen.append(["sweep", "", "result", governance.sweep(db, tick(8 * DAY))])
    day("next", rng.randint(4, 12), keys)
    look("sweep")
    seq = db.execute("SELECT min(seq) FROM evidence_consolidated WHERE epoch='desk'").fetchone()[0]
    if seq is not None:
        seen.append(["forget_reading", "", "result", governance.forget_consolidated(db, seq, tick())])
        look("forget_reading")
    tables = {table: [list(row) for row in db.execute(f"SELECT * FROM {table} ORDER BY rowid")] for table in TABLES}
    db.close()
    return json.loads(json.dumps({"seen": seen, "tables": tables}, sort_keys=True))


if __name__ == "__main__":
    out_path, seed, *states = sys.argv[1:]
    from pathlib import Path
    folder = Path(out_path).parent
    out = {state: run(folder / f"{seed}-{state}.sqlite", int(seed), state) for state in states}
    with open(out_path, "w", encoding="utf-8") as handle:
        json.dump(out, handle, sort_keys=True)
