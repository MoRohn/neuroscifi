"""Verified checkpoint archives of the instance database.

`create` takes a consistent online backup (the writer may stay open) and packs it as an NSFA archive; retained
voice audio past its TTL is deleted first, so it never enters a new archive. Since v1 (R-c) the archive also holds,
inside the snapshot and under the same hash, the kept files' bytes, text layers and specifications its artifact rows
name (artifacts/store.archive_into) and the action captures of the tasks it holds (nervous/sidecar.archive_into); the
result says how large the archive is and what it holds. Left out on purpose, and said so (NOT_IN_CHECKPOINT): Pocket's
device-private database and the Pocket certificate key (see there).
A deletion that commits while the archive is being written makes the new checkpoint 'stale' at once.
`restore` never publishes a partial file, gives the copy its kept files and captures (from the archive, else the
kept files from the live sidecar: an archive written before v1 holds neither) and re-applies current tombstones
(with the revision causes naming them;
an event the live file has consolidated since, ADR-044, becomes the same consolidated reading in the copy, and a
consolidated reading the owner forgot since is removed from it), forgotten epochs (their derived rows,
governance.drop_epoch_rows, in copies written before the forget), forgotten
datasets (with the graph effects measured on them and their graph cascade), forgotten roots and web tombstones (forgotten research tasks, knowledge versions and sources, with
the same cascade as the live forget: governance.replay_web_forgets; forgotten voice sessions with their
transcripts and audio: governance.replay_voice_forgets), research-node revocations and retired node keys, and the
nonces of signed node requests still inside their replay window, and drops epoch streams and
retained voice audio the instance no longer holds, so nothing forgotten (or revoked) comes back. The copy gets the
settings the owner has now, not the archive's (CARRIED_SETTINGS, CARRIED_ROWS, with who changed each last): the table
of which `meta` rows are carried and which stay the archive's is below CARRIED_SETTINGS and in
forget_rules.SETTINGS. What the owner undid of what the agent learned stays undone in the copy (learning_gate.carry).
`prune` keeps the newest valid archives and deletes the rest.
`rewrite` (run after a voice-session or web forget: `rewrite_stale`) rewrites a stale archive in place without the
forgotten rows, with the same replay as `restore`, verified and published crash-safe (a journal and an atomic rename;
`_recover` settles a killed rewrite), so the forgotten data leaves older checkpoint files at once instead of waiting
for `rebuild` or `prune`. Archives made stale by kinds the replay cannot fully redo still wait for `rebuild`.
Every conversion works in a private `.nsf-partial-*` folder next to its output, removed when it ends; one left by a
killed process (a full plaintext copy of the instance) is removed by the next conversion, prune or console start
(`sweep`, archive.sweep_partials), so a forgotten record cannot survive in it (UAT T5-03).

Archives live in `default_dir(db_path)` = `<db parent>/<db stem>.checkpoints`, one folder per instance.
Older instances used `<db parent>/checkpoints`; those archives stay registered by absolute path, so
verify, restore, rebuild and prune keep working on them.
"""
from contextlib import closing, contextmanager, nullcontext
from dataclasses import asdict
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3

from .. import archive
from ..mcs import lineage
from . import governance, imagined, learning_gate, store
from .errors import Conflict, Gone, NotFound, ValidationError, WritesPaused
from .schema import migrate

POLICIES = {"fast": archive.FAST, "cold": archive.COLD, "experimental": archive.TRIAL}
ID_COUNTERS = ("web_knowledge", "web_hypotheses", "rest_gaps")     # a restore keeps the larger counter (_read_forgets, _replay)
COLUMNS = ("id", "path", "policy", "sha256", "bytes", "state_version", "max_evidence_seq",
           "created_at", "verified_at", "status")


def _sha256(path):
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while chunk := handle.read(1 << 20):
            digest.update(chunk)
    return digest.hexdigest()


def _row(db, checkpoint_id):
    row = db.execute(f"SELECT {','.join(COLUMNS)} FROM checkpoints WHERE id=?", (checkpoint_id,)).fetchone()
    if row is None:
        raise NotFound(f"Unknown checkpoint {checkpoint_id}")
    return dict(zip(COLUMNS, row))


def listing(db):
    return [dict(zip(COLUMNS, r)) for r in db.execute(f"SELECT {','.join(COLUMNS)} FROM checkpoints ORDER BY id")]


def default_dir(db_path):
    """Per-instance archive folder: `<db parent>/<db stem>.checkpoints`."""
    path = Path(db_path).resolve()
    return path.parent / f"{path.stem}.checkpoints"


# Deletions of payload (not the checkpoint bookkeeping that rebuild and prune log, nor a web setting's change:
# webcortex.state.SETTING_KIND, which deletes nothing, nor an instance setting's row whose "from" is its "to", type
# included: a stated choice, setup's decline, a restore's unchanged value, which change nothing).
_LAST_DELETION = (
    "SELECT COALESCE(MAX(id),0) FROM deletion_log WHERE target_kind NOT IN ('checkpoint','web_setting') AND NOT ("
    f"target_kind='{store.SETTING_KIND}' AND CASE WHEN json_valid(effects) THEN "
    "json_type(effects,'$.from') IS NOT NULL AND json_type(effects,'$.from') IS json_type(effects,'$.to') AND "
    "json_extract(effects,'$.from') IS json_extract(effects,'$.to') ELSE 0 END)")


def _without_cleanup(snapshot):
    """A new archive leaves out the clean-up the live file's own forgets left pending beside it (governance.
    schedule_cleanup: salted digests of a forgotten task's URLs, which in an archive would only serve to confirm a
    guessed URL; review 5 L4), as a restore or rewrite of an older archive does (_replay). The row's pages are
    overwritten (secure_delete) and the file vacuumed, so no byte of it is packed. A snapshot without the row is
    packed exactly as before."""
    if snapshot.execute("SELECT 1 FROM meta WHERE key=?", (governance.CLEANUP_KEY,)).fetchone() is None:
        return
    snapshot.execute("PRAGMA secure_delete=ON")
    snapshot.execute("DELETE FROM meta WHERE key=?", (governance.CLEANUP_KEY,))
    snapshot.commit()
    snapshot.execute("VACUUM")


# Left out of every checkpoint on purpose (v1 R-c): Pocket's device-private database (`mobile-private.sqlite`: the
# paired phones' device records, sessions and outbox) and the Pocket certificate key (`ca.key`, which signs the bridge's
# certificate the phones trust). An archive may be copied off the machine (RUNBOOK section 5); with them in it, whoever
# holds the archive could pose as this bridge to the phones or as a paired phone to the bridge. They are not the
# individual's memory, and pairing a phone again takes a minute, so a restore on a new machine pairs the phones again.
NOT_IN_CHECKPOINT = ("Not in a checkpoint, on purpose: Pocket's private database on this machine "
                     "(mobile-private.sqlite) and the Pocket certificate key. They stay on this machine; after a "
                     "restore on a new machine, pair your phones again.")
# v1 F1 (security review LOW-3): what a checkpoint holds that is raw, said each time one is made
HOLDS_RAW = ("It holds what your Neuro agent captured while acting (pages, screens, command output and tool replies) "
             "and the full bytes of kept files, so keep it as private as your machine.")


def _capture_store():
    from ..nervous import sidecar                        # lazy, as the artifact store
    return sidecar


def _with_sidecars(db_path, holds):
    """The snapshot's preparation (archive.convert's `prepare`): _without_cleanup, then the kept files' bytes and the
    action captures packed into the snapshot (v1 R-c), what was packed counted into `holds`."""
    def prepare(snapshot):
        _without_cleanup(snapshot)
        holds["database_bytes"] = Path(store.database_path(snapshot)).stat().st_size
        holds.update(_artifact_store().archive_into(snapshot, db_path))
        tasks = {t for (t,) in snapshot.execute("SELECT id FROM web_tasks")} if snapshot.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='web_tasks'").fetchone() else set()
        holds.update(_capture_store().archive_into(snapshot, _capture_store().folder(db_path), tasks))
    return prepare


def _beside(db_path):
    """Bytes of the kept files' sidecar (with its WAL) and of the action captures beside the individual's file."""
    side = Path(db_path).with_name(Path(db_path).stem + _artifact_store().SIDECAR_SUFFIX)
    files = sum(p.stat().st_size for p in (side, Path(f"{side}-wal")) if p.is_file() and not p.is_symlink())
    return files + _capture_store().held(_capture_store().folder(db_path))[1]


def _counted(n, word, size):
    return f"no {word}s" if not n else f"{n} {word}{'' if n == 1 else 's'} ({store._size(size)})"


def said(row, holds) -> str:
    """The checkpoint's size and what it holds, in plain words, then what it leaves out."""
    return (f"This checkpoint is {store._size(row['bytes'])} and holds your Neuro agent's memory and settings, "
            f"{_counted(holds['artifacts'], 'kept file', holds['artifact_bytes'])} and "
            f"{_counted(holds['captures'], 'action capture', holds['capture_bytes'])}. {HOLDS_RAW} " + NOT_IN_CHECKPOINT)


def create(db, db_path, out_dir, now, *, policy="cold"):
    """Archive the instance. WritesPaused unless out_dir has room for a full copy plus the free-space reserve.

    If a deletion commits while the archive is written, the checkpoint is registered 'stale' (it may hold the
    deleted payload) and the result carries a "warning".
    """
    if policy not in POLICIES:
        raise ValidationError(f"policy must be one of {', '.join(POLICIES)}")
    out_dir = Path(out_dir)
    out_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(out_dir, 0o700)
    # The snapshot and the archive can each approach the database size. A damaged reserve is not read as a looser
    # one (review4 M1): the checkpoint is refused, as on main, until the owner repairs it.
    if "min_free_bytes" in store.fixed_damage(db):
        raise WritesPaused(store.fixed_damage_reason(["min_free_bytes"]))
    needed = Path(db_path).stat().st_size + _beside(db_path) + store.config(db).min_free_bytes
    free = shutil.disk_usage(out_dir).free
    if free < needed:
        raise WritesPaused(f"{free} free bytes in {out_dir} is below the {needed} bytes a checkpoint needs "
                           "(database size, kept files and action captures, plus the free-space reserve)")
    # Retained raw audio past its TTL is not archived, even when the voice hub's sweep has not run yet
    # (secure_delete overwrites the freed pages). Archives written earlier are immutable (hash-registered): audio
    # in them expires only with the archive itself (prune / rebuild), and a restore drops it again.
    if db.execute("SELECT 1 FROM voice_audio WHERE expires_at<=? LIMIT 1", (now,)).fetchone():  # no idle write
        with store.write(db):
            db.execute("DELETE FROM voice_audio WHERE expires_at<=?", (now,))
        store.truncate_wal(db)
    stamp = datetime.fromtimestamp(now, timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    version = store.state_version(db)
    last_deletion = db.execute(_LAST_DELETION).fetchone()[0]
    # The folder lock from packing to registering, and a marker in the individual's own checkpoint folder naming the
    # file about to be written (by name there; by absolute path when out_dir is another folder): if this process dies
    # before registering it, the next open or sweep removes that file from the own folder, or names it when it lies
    # elsewhere (remove_unfinished). The marker is cleared only after the COMMIT that registers the archive: a kill
    # before that COMMIT leaves a marked, unregistered file, which the next open removes; a kill between the COMMIT and
    # the clearing leaves a registered archive still marked, whose marker remove_unfinished drops without touching the
    # archive (it never removes one the registry lists). Never an unmarked, unregistered copy. An archive that is not
    # registered in the end is removed here (never kept unreachable).
    own = default_dir(db_path)
    elsewhere = out_dir.resolve() != own.resolve()
    made_own = elsewhere and not own.exists()      # (made for the marker only: removed again once it is empty)
    if elsewhere:
        own.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        return _create(db, db_path, out_dir, now, policy, own, elsewhere, stamp, version, last_deletion)
    finally:
        if made_own:
            try:
                own.rmdir()
            except OSError:
                pass


def _create(db, db_path, out_dir, now, policy, own, elsewhere, stamp, version, last_deletion):
    """create's work under the folder locks (own: the individual's checkpoint folder, which holds the marker)."""
    with _folder_lock(own) if elsewhere else nullcontext(), _folder_lock(out_dir):
        path = out_dir / f"checkpoint-{stamp}-{version}.nsfa"
        clash = 0
        while path.exists():        # the same second and state version (a copy upgraded at once): a name of its own
            clash += 1
            path = out_dir / f"checkpoint-{stamp}-{version}-{clash}.nsfa"
        _mark(own, db_path, str(path.resolve()) if elsewhere else path.name)
        old_umask = os.umask(0o077)
        holds = {"database_bytes": 0, "artifacts": 0, "artifact_bytes": 0, "captures": 0, "capture_bytes": 0}
        try:
            archive.convert("checkpoint", Path(db_path), path, methods=POLICIES[policy],
                            prepare=_with_sidecars(db_path, holds))
        except FileExistsError:
            _unmark(own, db_path)
            raise Conflict(f"{path} already exists; checkpoints are never overwritten") from None
        except BaseException:
            _unmark(own, db_path)
            raise
        finally:
            os.umask(old_umask)
        try:
            path.chmod(0o600)
            digest, size = _sha256(path), path.stat().st_size
            with store.write(db):
                # Read the bounds after the backup: a concurrent write can only raise them, which errs towards 'stale'.
                max_seq = db.execute("SELECT COALESCE(MAX(seq),0) FROM evidence").fetchone()[0]
                raced = db.execute(_LAST_DELETION).fetchone()[0] > last_deletion
                cursor = db.execute(
                    "INSERT INTO checkpoints(path,policy,sha256,bytes,state_version,max_evidence_seq,created_at,"
                    "status) VALUES(?,?,?,?,?,?,?,?)",
                    (str(path), policy, digest, size, version, max_seq, now, "stale" if raced else "valid"))
                store.bump_state_version(db)
        except BaseException:
            path.unlink(missing_ok=True)
            _unmark(own, db_path)
            raise
        # Only after the COMMIT that registers it: a kill before that leaves a marked file the next open removes; a kill
        # between the COMMIT and this leaves a registered archive and its marker, which remove_unfinished drops without
        # touching the archive (it never removes one the registry lists). Never an unmarked, unregistered copy.
        _unmark(own, db_path)
    row = _row(db, cursor.lastrowid)
    row["holds"], row["said"] = holds, said(row, holds)
    if raced:
        row["warning"] = ("a deletion committed while this archive was written, so it may still hold the deleted "
                          "data; it is registered as stale and the next rebuild replaces it")
    return row


def verify(db, checkpoint_id, now):
    row = _recover(db, _row(db, checkpoint_id))
    if row["status"] == "deleted":
        raise Gone(f"Checkpoint {checkpoint_id} was deleted")
    path = Path(row["path"])
    if not path.is_file():
        with store.write(db):
            db.execute("UPDATE checkpoints SET status='missing' WHERE id=?", (checkpoint_id,))
            store.bump_state_version(db)
        return {**_row(db, checkpoint_id), "ok": False}
    if _sha256(path) != row["sha256"]:
        raise Conflict(f"Checkpoint {checkpoint_id} fails verification: archive hash differs from the registry")
    # Decode next to the archive (same protected folder), never into the shared system temp directory.
    with archive.partial_dir(path.parent) as directory:
        out = directory / "decoded.sqlite"
        try:
            with path.open("rb") as source, out.open("wb") as dest:
                archive.unpack(source, dest)
            with closing(sqlite3.connect(out)) as copy:
                check = copy.execute("PRAGMA integrity_check").fetchone()[0]
        except (ValueError, OSError, sqlite3.DatabaseError) as error:
            raise Conflict(f"Checkpoint {checkpoint_id} fails verification: {error}") from None
        if check != "ok":
            raise Conflict(f"Checkpoint {checkpoint_id} fails verification: database check said {check}")
    with store.write(db):
        db.execute("UPDATE checkpoints SET verified_at=? WHERE id=?", (now, checkpoint_id))
        store.bump_state_version(db)
    return {**_row(db, checkpoint_id), "ok": True}


def restore(db, checkpoint_id, dest, now, *, apply_tombstones=True):
    row = _recover(db, _row(db, checkpoint_id))
    if row["status"] in ("deleted", "missing"):
        raise Gone(f"Checkpoint {checkpoint_id} is {row['status']}")
    path = Path(row["path"])
    if not path.is_file():
        raise NotFound(f"Checkpoint file {path} is missing")
    dest = Path(dest)
    if dest.exists():
        raise Conflict(f"{dest} already exists; restore never overwrites")
    if not dest.parent.is_dir():
        raise NotFound(f"Destination directory {dest.parent} does not exist")
    if _sha256(path) != row["sha256"]:
        raise Conflict(f"Checkpoint {checkpoint_id} fails verification: archive hash differs from the registry")
    old_umask = os.umask(0o077)
    try:
        with archive.partial_dir(dest.parent) as directory:
            staged = directory / "restored.sqlite"
            try:
                archive.convert("unpack", path, staged)
            except ValueError as error:
                raise Conflict(f"Checkpoint {checkpoint_id} cannot be decoded: {error}") from None
            with closing(sqlite3.connect(staged, isolation_level=None)) as copy:
                if apply_tombstones:
                    with _snapshot(db, now, _journal_seqs(copy)) as forgets:
                        counts = _replay(copy, forgets, now)
                else:
                    counts = _replay(copy, None, now)
                counts |= _artifact_store().after_restore(db, copy, dest, now)   # {} without artifacts
                counts |= _restore_captures(copy, dest, now)                     # {} before v1
                staged = _without_archived(copy, staged, directory)
            staged.chmod(0o600)
            try:
                os.link(staged, dest)
            except FileExistsError:
                raise Conflict(f"{dest} already exists; restore never overwrites") from None
    finally:
        os.umask(old_umask)
    return {"checkpoint": checkpoint_id, "path": str(dest), **counts, "not_in_checkpoint": NOT_IN_CHECKPOINT}


def _restore_captures(copy, dest, now):
    """The archive's captures into the restored individual's capture folder, under the copy's (the owner's current)
    capture settings."""
    from ..nervous import config as nervous_config
    cfg = nervous_config.load(copy).config
    try:
        return _capture_store().restore_into(copy, _capture_store().folder(dest), now, capture_days=cfg.capture_days,
                                             capture_bytes=cfg.capture_bytes)
    except _capture_store().SidecarError as error:
        raise Conflict(f"the action captures cannot be restored beside {dest}: {error}") from None


def _without_archived(copy, staged, directory):
    """The copy without the tables that carried the kept files and captures in the archive (they are in their own
    files now): dropped (secure_delete is on) and the copy vacuumed into a new file next to it, so the individual's
    file holds no byte of them, as before v1 (ADR-071). The staged path unchanged when the archive held none."""
    tables = [t for t in (*_artifact_store().ARCHIVED, _capture_store().ARCHIVED) if copy.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (t,)).fetchone()]
    if not tables:
        return staged
    for table in tables:
        copy.execute(f"DROP TABLE {table}")
    compact = directory / "restored-compact.sqlite"
    copy.execute("PRAGMA temp_store=MEMORY")
    copy.execute("VACUUM INTO ?", (str(compact),))
    return compact


# Settings of the live file that a restore or rewrite writes into the copy: every setting the owner may change with
# `nsf config`. They are the owner's current choices, not part of what an archive remembers: an archive taken before
# `--no-consolidation` must not turn consolidation back on in the copy (security review M1), nor one taken after it
# turn it off against the owner's later choice; the same goes, with less at stake, for the ask budget and its
# window. The settings fixed at `nsf init` (lifetime, journal limit, free-space reserve, temperature limit) cannot
# differ between an individual and its own archives, so they stay as the archive has them.
CARRIED_SETTINGS = ("consolidation", "max_consolidated_rows", "ask_budget_per_epoch", "ask_budget_window_seconds",
                    "graph_rule_migration", "max_imagined_rows", "imagined_lifetime_seconds", "quiet",
                    "internal_state_history", "predictive_regulation", "executive_rule", "decision_information",
                    *store.IMAGINE_SWITCHES, "imagine_max_seconds", "imagine_max_bytes",
                    "broadcast", "broadcast_threshold", *store.ARTIFACT_SETTINGS,
                    "mcs_observe",      # MCS Wave 1 (ARCHITECTURE 15): off, the cautious value, when damaged
                    "mcs_plasticity")   # MCS Wave 4 (ARCHITECTURE 15): off when damaged, as for mcs_observe


# Every other settings row of `meta` is the owner's current choice too (owner decision 2026-11-30: "Keep current
# settings"): a restore or rewrite writes each of these rows into the copy exactly as the live file holds it (a row
# the live file does not hold is removed from the copy), so an archive taken before a change never undoes it.
#   webcortex            the web settings: web access, research on its own (`autonomous`), Pocket research, the
#                        private terms, denied domains, tick_admission and every other switch (webcortex/config.py)
#   webcortex.autonomy   the daily research budgets, prices and thresholds, and the switch's record: who turned
#                        research on its own on or off, and when (webcortex/autonomy.py)
#   webcortex.feeds      the owner's RSS/Atom feeds
#   voice, voice_pref:*  the voice settings (audio retention and its lifetime, speech engines, device consent) and
#                        each Pocket principal's own preferences (voice/config.py)
#   inference, inference:embed, inference:rerank, inference:vision   the answer model, the memory models and the
#                        vision model (inference/config.py)
#   semantic             the memory settings (webcortex/semantic.py)
#   semantic_setup       what `nsf setup` wrote to the memory settings, by which setup tells the owner's edits
#   sleep                the sleep schedule and switches (sleep/config.py): no content of the owner's; a row that is
#                        not a JSON object is left out of the copy (no row reads as sleep off)
#   learning             the learning cycle's mode, budget, costs and caps (learning/config.py), carried as sleep is
#   nervous              the nervous system's settings (nervous/config.py): the stop switch, origins, promotion
#                        policy, caps and regulated fields; carried as it stands even when damaged (_sound_row), so a
#                        copy of an inert live row is inert too. The grants and their usage are tables, carried by
#                        nervous/record.carry in _replay (AMENDMENTS B4).
#   dialogue             the conversation settings (dialogue/config.py): talking, learning, how long what was said is
#                        kept, and each Pocket family's own talk and learn under its digest; carried whole as it stands,
#                        even when damaged, as nervous is: a damaged live row (read as talking and learning off) never
#                        becomes the defaults (on) in the copy, and a family removed since the archive has no switches
#                        there (dialogue/config.forget_person)
#   rest                 the Rest settings (rest/config.py): the switch, the waiting time and the daily limits, carried
#                        as sleep is
# Who changed each web setting last (the deletion log's web_setting rows) is carried as for CARRIED_SETTINGS: the
# copy's log ends with the live file's last row of each (who, and whether it was a stated choice), so `nsf setup`
# keeps off what the owner turned off. Not carried, because they are the archive's state rather than a choice:
# `config`'s settings fixed at `nsf init` (see above), `birth` (identity, keys' fingerprints), `graph_rule_migration`
# (the record of the archive's own graph migration), `forget_cleanup` (what the files beside the live file still
# hold), `voice_handoff` (a microphone request of a minute), `learning_gate.v2` (that the gate's one-time step ran on
# the archive's own habits; the gate's other rows are joined, not copied: learning_gate.carry),
# `webcortex.renders` (the day's render count, a budget like the autonomy ledger), and the counters, schema version
# and every table outside `meta`.
CARRIED_ROWS = ("webcortex", "webcortex.autonomy", "webcortex.feeds", "voice", "inference", "inference:embed",
                "inference:rerank", "inference:vision", "semantic", "semantic_setup", "sleep", "learning", "nervous",
                "foresight.mode", "dialogue", "rest")
CARRIED_ROW_PREFIXES = ("voice_pref:",)
WEB_SETTING_KIND = "web_setting"      # webcortex.state.SETTING_KIND (not imported: the instance does not need it)


def _carried_where():
    return (f"key IN ({','.join('?' * len(CARRIED_ROWS))})" + "".join(" OR substr(key,1,?)=?"
                                                                  for _ in CARRIED_ROW_PREFIXES),
            (*CARRIED_ROWS, *(v for p in CARRIED_ROW_PREFIXES for v in (len(p), p))))


def _carried_rows(db):
    """{key: value} of the CARRIED_ROWS (and prefixed rows) the file holds."""
    where, params = _carried_where()
    return dict(db.execute(f"SELECT key, value FROM meta WHERE {where}", params).fetchall())


def _live_web_rows(db):
    """{name: (requested_at, effects)} of the deletion log's last web_setting row of each web setting that has one
    and can be read."""
    rows = {}
    for name, requested_at, effects in db.execute(
            "SELECT target_id, requested_at, effects FROM deletion_log WHERE id IN (SELECT max(id) FROM deletion_log "
            "WHERE target_kind=? GROUP BY target_id)", (WEB_SETTING_KIND,)):
        try:
            parsed = json.loads(effects)
        except (ValueError, TypeError):
            continue
        if isinstance(parsed, dict):
            rows[name] = (requested_at, parsed)
    return rows


# Each carried row in plain words, for the warning when the live file's row is damaged (_carry_rows)
_ROW_WORDS = {"webcortex": "web settings (web access, private terms, denied domains and the other switches)",
              "webcortex.autonomy": "research budgets and thresholds", "webcortex.feeds": "news feeds",
              "voice": "voice settings", "inference": "answer model settings",
              "inference:embed": "memory model settings (embeddings)",
              "inference:rerank": "memory model settings (reranking)",
              "inference:vision": "vision model settings", "semantic": "memory settings",
              "semantic_setup": "record of what setup wrote to the memory settings",
              "sleep": "sleep settings (schedule and switches)",
              "learning": "learning settings (mode, budget and limits)",
              "nervous": "action settings (the stop switch, caps and limits)",
              "foresight.mode": "foresight mode",
              "dialogue": "conversation settings (talking, learning, how long what was said is kept, and each "
                          "family's own switches)",
              "rest": "Rest settings (the switch, the waiting time and the daily limits)"}


# Review 5 H3: a damaged live row is carried FIELD BY FIELD, and the copy is never looser than what the owner has now.
# What "looser" means is stated here for every field of every carried row (RowRule.kind):
#   switch      on enables the network, research on its own, capture, retention or sharing: looser when on
#   protection  a list whose members restrict what leaves the machine: looser when it lacks a member (shorter)
#   budget      an allowance, cap or lifetime (a number; a map of numbers; a list of what may be contacted): looser
#               when higher (a map: any key higher, or a key the cautious value lacks; a list: any extra member)
#   floor       a minimum (a wait, a threshold, a price): looser when lower
#   exact       every other field: only its cautious value is not looser
# A damaged field (one its own module would refuse) reads on the live instance as its cautious value (the product's
# own reading: webcortex.config.CAUTIOUS and FAILS_CLOSED, voice.config.CAUTIOUS; for the rows whose module has no
# such reading, the cautious value named below), so the copy gets the archive's value only when that is sound and
# not looser than it, else the cautious value; a protection gets what can still be read of the live list together
# with the archive's; a damaged field that closes a rule on the live instance (FAILS_CLOSED: web access off) closes
# it in the copy too. A row that cannot be read at all is every field damaged.
SWITCH, PROTECTION, BUDGET, FLOOR, EXACT = "switch", "protection", "budget", "floor", "exact"
_ABSENT = object()      # the cautious value of a field the live instance does not use when it is damaged


class RowRule:
    """How a carried settings row is read field by field (review 5 H3): `fields` the known fields, `sound(name,
    value)` whether its module accepts the value, `loader(text)` the settings the row's own module reads a saved row
    as ({field: value}, a damaged value as its cautious one; a field it does not use, absent), `kinds` {field: kind}
    (EXACT when not named), `closes` {damaged field: (the rule it closes, its safe value)}, `words` {field: plain
    words} for the warning. A damaged field's cautious value is what the live module itself reads it as (review 6
    L-1), so the copy is never below what the live instance uses."""

    def __init__(self, fields, sound, loader, kinds, closes=None, words=None):
        self.fields, self._sound, self.loader = tuple(fields), sound, loader
        self.kinds, self.closes, self.words = dict(kinds), dict(closes or {}), dict(words or {})

    def kind(self, name):
        return self.kinds.get(name, EXACT)

    def sound(self, name, value):
        try:
            return bool(self._sound(name, value))
        except (ValidationError, TypeError, ValueError, AttributeError, RecursionError, ArithmeticError):
            return False

    def reading(self, text):
        """{field: what the live module reads it as} for the saved row `text`; _ABSENT for a field it does not use."""
        values = self.loader(text)
        return {name: json.loads(json.dumps(values[name])) if name in values else _ABSENT for name in self.fields}


def _web_rule():
    from ..webcortex import config as wconfig
    return RowRule(
        wconfig.CHECKED_ON_LOAD, lambda name, v: not wconfig.damaged(name, v),
        lambda text: asdict(wconfig.WebConfig.from_json(text)),
        {**dict.fromkeys(("enabled", "autonomous", "pocket_research", "browser_rendering", "news_rendering", "question_rendering",
                          "search_browser_user_agent", "idle_recheck", "reflection", "pocket_recent",
                          "own_text_provenance", "verification_escalation"), SWITCH),
         **dict.fromkeys(("private_terms", "deny_domains"), PROTECTION),
         **dict.fromkeys(("daily_renders", "daily_provider_queries", "daily_autonomous", "daily_mcp",
                          "mcp_research_per_hour", "read_ahead", "recheck_per_tick", "recheck_daily", "budget_ceiling",
                          "max_document_bytes", "cache_max_bytes", "cache_max_age_days", "max_open_web_questions",
                          "max_web_questions_per_task", "engines", "providers"), BUDGET),
         **dict.fromkeys(("min_domain_interval", "auto_provisional_min_sources", "auto_provisional_min_confidence",
                          "supersession_min_sources", "reflection_interval_days"), FLOOR)},
        wconfig.FAILS_CLOSED, {"private_terms": "private terms", "deny_domains": "denied domains"})


def _object(text):
    value = _decoded(text)
    return value if isinstance(value, dict) else None


def _autonomy_rule():
    from ..webcortex import autonomy
    return RowRule((*autonomy.DEFAULTS, "record"), autonomy._sound, lambda text: autonomy.read_policy(_object(text))[0],
                   {"autonomous_daily": BUDGET, "user_daily": BUDGET, "min_gain": FLOOR, "idle_interval": FLOOR,
                    "cooldown": FLOOR, "prices_usd": FLOOR},
                   # a damaged price leaves research on its own nothing to spend (autonomy.read_policy: review 7 L1)
                   {"prices_usd": ("autonomous_daily", autonomy.CAUTIOUS["autonomous_daily"])})


def _voice_rule(pref=False):
    from ..voice import config as vconfig
    if pref:        # a damaged preference is not used (voice.config.effective): the owner's setting applies
        return RowRule(vconfig.PREF_KEYS, vconfig._sound,
                       lambda text: {k: v for k, v in (_object(text) or {}).items()
                                     if k in vconfig.PREF_KEYS and vconfig._sound(k, v)}, {})
    return RowRule(vconfig.DEFAULTS, vconfig._sound, lambda text: vconfig.read(_object(text)),
                   {"retain_audio": SWITCH, "personaplex": SWITCH, "audio_ttl_hours": BUDGET, "consent": BUDGET})


def _model_rule():
    from ..inference import config as iconfig
    return RowRule(asdict(iconfig.InferenceConfig()), iconfig._sound,
                   lambda text: asdict(iconfig.InferenceConfig.from_json(text)),
                   dict.fromkeys(("tools", "remote_allowed", "remote_private_memory"), SWITCH))


def _memory_rule():
    from ..webcortex import semantic
    return RowRule(asdict(semantic.SemanticConfig()), semantic._sound,
                   lambda text: asdict(semantic.SemanticConfig.from_json(text)), {"enabled": SWITCH})


def row_rule(key):
    """The RowRule of a carried object row; None for the feeds (a list: _carried_feeds), setup's memory record (a
    record, not a choice: a damaged one is left out, so setup leaves the memory settings as they are) and the sleep
    settings (an object is carried as it stands and read by sleep/config.py as the live file reads it, a damaged
    field as off; a row that is not an object is left out, which reads as sleep off), and the learning settings
    (the same, by learning/config.py: a damaged row reads as learning off), and the Rest settings (the same, by
    rest/config.py)."""
    if key == "webcortex":
        return _web_rule()
    if key == "webcortex.autonomy":
        return _autonomy_rule()
    if key == "voice" or key.startswith("voice_pref:"):
        return _voice_rule(pref=key != "voice")
    if key.startswith("inference"):
        return _model_rule()
    if key == "semantic":
        return _memory_rule()
    return None


def _decoded(text):
    try:
        return json.loads(text)
    except (TypeError, ValueError, RecursionError):
        return _ABSENT


def _sound_row(key, text):
    """Whether a carried settings row parses and validates as the setting it holds, by the rules its own module
    applies when the owner sets it (webcortex.config.damaged, voice.config._sound, the inference, memory and budget
    validators): a sound live row is carried as it stands; a damaged one field by field (_merged_row). The nervous row
    is always carried as it stands: a damaged one reads as inert (nervous/config.Loaded.inert), and so must the copy's,
    where leaving it out would read as the defaults; so is the conversation row (dialogue/config.get reads a damaged one
    as talking and learning off, a missing one as on)."""
    if key in ("nervous", "dialogue"):
        return True
    value = _decoded(text)
    if key == "webcortex.feeds":
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    if not isinstance(value, dict):
        return False
    rule = row_rule(key)
    return rule is None or all(rule.sound(name, v) for name, v in value.items() if name in rule.fields)


def not_looser(kind, value, cautious):
    """Whether `value` (sound) is not looser than `cautious` for a field of `kind` (the table above RowRule)."""
    if value == cautious:
        return True
    if kind == SWITCH:
        return value is False
    if kind in (BUDGET, FLOOR):
        higher = kind == BUDGET
        if isinstance(cautious, list):
            return higher and isinstance(value, list) and set(value) <= set(cautious)
        if isinstance(cautious, dict):
            return isinstance(value, dict) and set(value) == set(cautious) and all(
                not_looser(kind, value[k], cautious[k]) for k in cautious)
        if isinstance(value, bool) or not isinstance(value, (int, float)) or isinstance(cautious, bool) or \
                not isinstance(cautious, (int, float)):
            return False
        return value <= cautious if higher else value >= cautious
    return False


def _members(rule, name, value):
    """What can still be read of a protection list: its members its module accepts one by one (of a single string,
    that string; of a map, its values: a hand edit that numbered the terms)."""
    if isinstance(value, str):
        value = [value]
    elif isinstance(value, dict):
        value = list(value.values())
    if not isinstance(value, list):
        return []
    return [m for m in value if rule.sound(name, [m])]


def _merged_row(key, live_text, archived_text):
    """(the copy's value of a carried object row whose live value is damaged, [(field, how)] for the warning): every
    sound live field as it stands; a damaged one (every field when the row cannot be read) as the archive's value when
    that is sound and not looser, else its cautious value; a protection as what can still be read of the live list
    followed by the archive's members it lacks; a rule a damaged field closes on the live instance closed. None as
    the value: the copy holds no row."""
    rule = row_rule(key)
    live, archived = _decoded(live_text), _decoded(archived_text)
    archived = archived if isinstance(archived, dict) else {}
    readable = isinstance(live, dict)
    out = dict(live) if readable else {}
    damaged = [name for name in rule.fields if not readable or (name in live and not rule.sound(name, live[name]))]
    reading = rule.reading(live_text)
    notes = []
    for name in damaged:
        cautious, mine = reading[name], archived.get(name, _ABSENT)
        if rule.kind(name) == PROTECTION:
            kept = _members(rule, name, live.get(name) if readable else None)
            out[name] = kept + [m for m in _members(rule, name, mine) if m not in kept]
            notes.append((name, "protection"))
        elif mine is not _ABSENT and rule.sound(name, mine) and cautious is not _ABSENT and \
                not_looser(rule.kind(name), mine, cautious):
            out[name] = mine
            notes.append((name, "archive"))
        elif cautious is _ABSENT:
            out.pop(name, None)
            notes.append((name, "unused"))
        else:
            # what the live module reads the damaged value as (a pause at infinity stays infinite: review 7 L1)
            out[name] = cautious
            notes.append((name, "cautious"))
    for name in damaged:
        if name in rule.closes:
            closed, safe = rule.closes[name]
            out[closed] = safe
    return out, notes


def _carried_feeds(live_text, archived_text):
    """The feeds of the copy when the live list is damaged: the live instance fetches the text members of a list
    (webcortex.state.get_feeds), which is the cautious reading; the archive's list when it is sound and asks for
    nothing more (a feed is fetched: a longer list is looser)."""
    live, archived = _decoded(live_text), _decoded(archived_text)
    reading = [f for f in live if isinstance(f, str)] if isinstance(live, list) else []
    if isinstance(archived, list) and all(isinstance(f, str) for f in archived) and set(archived) <= set(reading):
        return archived, "archive"
    return reading, "cautious"


def _row_warning(key, notes, readable):
    words = _ROW_WORDS.get(key) or (f"voice preferences of {key.partition(':')[2]}" if key.startswith("voice_pref:")
                                    else key)
    if key == "webcortex.feeds":
        return (f"the live instance's saved {words} cannot be read as a list of addresses, so the copy has "
                + ("the archive's, which asks for no feed the live instance does not fetch" if notes[0][1] == "archive"
                   else "the feeds the live instance fetches") + " (check them on the live instance)")
    if not readable:
        lead = (f"the live instance's saved {words} cannot be read at all, so in the copy every switch is off and "
                "every setting at its cautious value")
        kept = [n for n, how in notes if how in ("protection", "archive")]
        return lead + (f", keeping the archive's {', '.join(kept)}" if kept else "") + \
            " (nothing in the copy is looser than the live instance; check them there)"
    hows = {"protection": "what can still be read of the live list together with the archive's",
            "archive": "the archive's value, which is not looser", "unused": "none (the owner's setting applies)",
            "cautious": "its cautious value"}
    rule = row_rule(key)
    parts = [f"{name}{' (' + rule.words[name] + ')' if rule and name in rule.words else ''} cannot be read as a "
             f"valid value, so the copy has {hows[how]}" for name, how in notes]
    closed = sorted({rule.closes[name][0] for name, _ in notes if rule and name in rule.closes})
    return (f"in the live instance's saved {words}, " + "; ".join(parts)
            + (f"; and {', '.join(closed)} is off in the copy, as it reads on the live instance" if closed else "")
            + " (check them on the live instance)")


# Review 6 M-1: the web switches `nsf setup` turns on. When a restore or rewrite writes one of them off into the copy
# because the live row is damaged (a damaged field that closes web access, the switch itself, a row that cannot be
# read), the copy's log of who changed it ends with a row of this actor, stated, naming the damaged fields: setup then
# keeps it off and says why (setup_cli._why_off), as the live instance stays off until the damage is repaired.
RESTORED_OFF_BY = "restore:damaged-live-setting"
_SETUP_SWITCHES = ("enabled", "pocket_research", "autonomous")


_TURN_ON = {"enabled": "nsf web config --enable", "pocket_research": "nsf web config --pocket-research",
            "autonomous": "nsf web autonomy enable"}       # each switch's own command (review 8 L1)


def restored_off_said(effects, name) -> str | None:
    """The plain sentence for a who-changed-it row of RESTORED_OFF_BY of the switch `name` (review 7 L3: the console,
    `nsf web status` and the memory listing say this, never the actor's name), else None."""
    if not isinstance(effects, dict) or effects.get("by") != RESTORED_OFF_BY:
        return None
    damaged = [str(n) for n in effects.get("damaged") or []]
    return ("a restore turned this off because "
            + (f"the saved {', '.join(damaged)} was damaged" if damaged and damaged != ["the whole row"]
               else "the saved web settings could not be read")
            + " on the instance it was restored from; nobody chose it, and it stays off until you turn it on again "
              f"({_TURN_ON.get(name, 'nsf web config')}, or the console's web settings)")


def _restored_off(key, live_text, merged, notes):
    """{switch: [damaged field names]} of the setup switches the merged web row has off because of the damage."""
    if key != "webcortex" or not isinstance(merged, dict):
        return {}
    live = _decoded(live_text)
    readable = isinstance(live, dict)
    damaged = sorted(name for name, _ in notes) if readable else ["the whole row"]
    return {name: damaged for name in _SETUP_SWITCHES
            if merged.get(name) is False and not (readable and live.get(name) is False)}


def _carry_rows(copy, rows, web_rows, warnings=None, now=None):
    """Write the live file's settings rows (CARRIED_ROWS) into the copy and end its web_setting log with the live
    file's last row of each web setting, unless the copy's last row already names the same who. Caller owns the txn.
    A live row that does not parse and validate as its setting (_sound_row) is carried field by field (_merged_row,
    _carried_feeds; review 5 H3): the copy is never looser than the live instance reads, keeps the archive's
    protections, and `warnings` gains a sentence naming the setting and each damaged field. Returns {key: "written" |
    "removed" | "merged", "web_setting:<name>": "who"} of what changed (never a value: the private terms are among
    them)."""
    out, closed = {}, {}
    held = _carried_rows(copy)
    for key in sorted(set(rows) | set(held)):
        if rows.get(key) == held.get(key):
            continue
        value = rows.get(key)
        if key in rows and not _sound_row(key, rows[key]):
            if key == "webcortex.feeds":
                merged, how = _carried_feeds(rows[key], held.get(key))
                notes = [("feeds", how)]
            elif row_rule(key) is None:     # setup's memory record: left out (setup then keeps the owner's settings)
                merged, notes = None, []
            else:
                merged, notes = _merged_row(key, rows[key], held.get(key))
                # (when the row cannot be read, a switch whose last change was the owner's keeps the owner's row:
                # it may be the owner's own turn-off, which setup keeps off already)
                readable = isinstance(_decoded(rows[key]), dict)
                closed |= {name: damaged for name, damaged in _restored_off(key, rows[key], merged, notes).items()
                           if readable or (web_rows.get(name) or (None, {}))[1].get("by") in (None, "owner:setup")}
            if warnings is not None:
                warnings.append(_row_warning(key, notes, isinstance(_decoded(rows[key]), dict)) if notes else
                                f"the live instance's saved {_ROW_WORDS.get(key, key)} cannot be read, so the copy "
                                "holds none (check it on the live instance)")
            value = None if merged is None else json.dumps(merged, sort_keys=True)
            if value == held.get(key):
                continue
        if value is not None:
            copy.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, value))
        else:
            copy.execute("DELETE FROM meta WHERE key=?", (key,))
        out[key] = "removed" if value is None else "written" if value == rows.get(key) else "merged"
    for name, (requested_at, effects) in sorted(web_rows.items()):
        if name in closed:
            continue        # its last row is the restore's (below)
        last = store.last_setting_change(copy, name, WEB_SETTING_KIND)
        if last is not None and last.get("by") == effects.get("by") and \
                bool(last.get("stated")) == bool(effects.get("stated")):
            continue
        who = {key: effects[key] for key in _WHO if key in effects}
        copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                     (WEB_SETTING_KIND, name, requested_at,
                      json.dumps(who | {"carried_by_restore": True}, sort_keys=True)))
        out[f"web_setting:{name}"] = "who"
    for name, damaged in sorted(closed.items()):
        last = store.last_setting_change(copy, name, WEB_SETTING_KIND)
        if last is not None and last.get("by") == RESTORED_OFF_BY and last.get("damaged") == damaged:
            continue
        stamp = now if now is not None else max([at for at, _ in web_rows.values()] or [0.0])
        copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                     (WEB_SETTING_KIND, name, stamp, json.dumps(
                         {"by": RESTORED_OFF_BY, "stated": True, "damaged": damaged, "carried_by_restore": True},
                         sort_keys=True)))
        out[f"web_setting:{name}"] = "who"
    return out


READING_BATCH = 500     # seqs per statement when the live file's readings are read for an archive's events


def _journal_seqs(copy):
    """The seqs of the events an archive's decoded copy holds in its journal, ascending: the only events of the copy
    that can become consolidated readings in a replay. 8 bytes each, at most the journal's row limit of them."""
    from array import array
    return array("q", (seq for (seq,) in copy.execute("SELECT seq FROM evidence ORDER BY seq")))


@contextmanager
def _snapshot(db, now, wanted=None):
    """Everything the live instance has forgotten (or revoked) and the owner's settings, read in one snapshot for a
    replay into an archive copy: a forget committing meanwhile is either wholly in it or not at all (a tombstone
    saying 'forgotten' with the reading still listed as held, or the reverse, could keep a forgotten reading).

    The snapshot (a read transaction on the live file; writers carry on, WAL) stays open until the block ends, because
    the tombstones are not read here: _Tombstones reads them in batches while the replay applies them, so what is held
    in memory does not grow with every event the individual ever lost (about 230 MiB per million when they were read
    whole). Run the replay inside the block.

    wanted: the journal seqs of the copy the replay is for (_journal_seqs). The live file's consolidated readings are
    then read for those seqs only, in the same snapshot: a replay asks for a reading only where the copy still holds
    the event, so the result is the same, and what is held in memory is bounded by the archive's journal (one
    lifetime of events, at most its row limit) instead of by every reading the individual ever kept. None reads
    them all.

    While the snapshot is open, a forget committed by another connection cannot truncate the WAL (its
    truncate_wal says "busy"): the frames of the rows it removed stay in the WAL until a checkpoint completes. So
    when the file changed meanwhile (PRAGMA data_version), the WAL is truncated as soon as the snapshot ends."""
    if db.in_transaction:
        yield _read_forgets(db, now, wanted)
        return
    before = db.execute("PRAGMA data_version").fetchone()[0]
    db.execute("BEGIN")             # deferred: the first read takes the snapshot (WAL)
    try:
        yield _read_forgets(db, now, wanted)
    finally:
        db.execute("COMMIT")
        if db.execute("PRAGMA data_version").fetchone()[0] != before:
            store.truncate_wal(db)


def _forgets(db, now, wanted=None):
    """_snapshot's content with the tombstones read whole into a list: for callers that keep it after the snapshot
    ends (tests and the measurement script); a replay runs inside _snapshot instead."""
    with _snapshot(db, now, wanted) as forgets:
        return forgets | {"tombstones": list(forgets["tombstones"])}


TOMBSTONE_BATCH = 2000  # tombstones per fetch while a replay applies them


class _Tombstones:
    """The live file's tombstones (id, seq, epoch, deleted_at, reason), read in the caller's snapshot TOMBSTONE_BATCH
    rows at a time each time they are iterated. Valid only inside _snapshot."""

    def __init__(self, db):
        self.db = db

    def __iter__(self):
        cursor = self.db.execute("SELECT id,seq,epoch,deleted_at,reason FROM tombstones")
        try:
            while batch := cursor.fetchmany(TOMBSTONE_BATCH):
                yield from batch
        finally:
            cursor.close()

    def among(self, ids):
        """The ids in `ids` that have a tombstone (by the table's key, READING_BATCH per statement)."""
        ids, found = list(ids), set()
        for start in range(0, len(ids), READING_BATCH):
            chunk = ids[start:start + READING_BATCH]
            found.update(row[0] for row in self.db.execute(
                f"SELECT id FROM tombstones WHERE id IN ({','.join('?' * len(chunk))})", chunk))
        return found


def _tombstoned(tombstones, ids):
    """The ids in `ids` that have a tombstone in `tombstones` (a _Tombstones or a list of rows)."""
    if isinstance(tombstones, _Tombstones):
        return tombstones.among(ids)
    return {tomb[0] for tomb in tombstones} & set(ids)


def _held_readings(db, wanted):
    """{seq: row} of the live file's consolidated readings: all of them (wanted None), or those whose seq is in
    `wanted`, READING_BATCH seqs per statement by the table's key."""
    columns = "seq,epoch,channel,root,value,sample_id,consolidated_at"
    if wanted is None:
        return {row[0]: row for row in db.execute(f"SELECT {columns} FROM evidence_consolidated")}
    held = {}
    for start in range(0, len(wanted), READING_BATCH):
        chunk = list(wanted[start:start + READING_BATCH])
        held.update((row[0], row) for row in db.execute(
            f"SELECT {columns} FROM evidence_consolidated WHERE seq IN ({','.join('?' * len(chunk))})", chunk))
    return held


def _live_settings(db):
    """({name: value} to carry into a copy, [warnings]). Restore is the recovery tool, so a damaged settings row never
    stops it: a row that cannot be read carries nothing; a value store.set_config would refuse is not carried as it
    stands. For consolidation the value carried is then the one the live file acts on, off (InstanceConfig.from_json:
    never on by truthiness), so the copy cannot keep what the live file would not; a bad ask budget or window is
    left as the archive has it."""
    try:
        effective = asdict(store.config(db))
        raw = json.loads(store._meta(db, "config"))
    except (ValueError, TypeError, NotFound):
        return {}, ["the live instance's settings could not be read: no setting was carried into the copy, which "
                    "keeps the archive's (check `nsf config` on both)"]
    carried, warnings = {}, []
    for name in CARRIED_SETTINGS:
        value = raw.get(name, effective[name])
        if store.valid_setting(name, value):
            carried[name] = value
        elif name in ("consolidation", "graph_rule_migration", "quiet", "internal_state_history",
                      "predictive_regulation", "decision_information", *store.IMAGINE_SWITCHES, "mcs_observe"):
            carried[name] = effective[name]
            acts = "on" if effective[name] else "off"
            warnings.append(f"the live instance's saved {name} ({value!r}) is not true or false; it acts as "
                            f"{acts} there, and {acts} was carried into the copy")
        elif name == "mcs_plasticity":
            carried[name] = effective[name]
            warnings.append(f"the live instance's saved {name} ({value!r}) is not a valid value; it acts as off "
                            "there, and off was carried into the copy")
        else:
            warnings.append(f"the live instance's saved {name} ({value!r}) is not a valid value and was not carried; "
                            "the copy keeps the archive's")
    return carried, warnings


def _live_setting_rows(db):
    """{name: (requested_at, effects)} of the deletion log's last row of each carried setting that has one and can
    be read (a row that cannot be read carries no one)."""
    rows = {}
    for name, requested_at, effects in db.execute(
            "SELECT target_id, requested_at, effects FROM deletion_log WHERE id IN (SELECT max(id) FROM deletion_log "
            f"WHERE target_kind=? AND target_id IN ({','.join('?' * len(CARRIED_SETTINGS))}) GROUP BY target_id)",
            (store.SETTING_KIND, *CARRIED_SETTINGS)):
        try:
            parsed = json.loads(effects)
        except (ValueError, TypeError):
            continue
        if isinstance(parsed, dict):
            rows[name] = (requested_at, parsed)
    return rows


# What a carried row keeps of the live file's last row of a setting: who changed it, and that it was a stated choice
_WHO = ("by", "stated", "damaged")


def _acting_rule(value):
    """The timer's admission rule a saved tick_admission acts as (scheduler.tick: only "legacy" is the old rule)."""
    return "legacy" if value == "legacy" else "unified"


def _live_rule(db):
    """The live file's acting tick_admission, carried into a copy like CARRIED_SETTINGS; None when unreadable."""
    from ..webcortex.config import META_KEY
    row = db.execute("SELECT value FROM meta WHERE key=?", (META_KEY,)).fetchone()
    try:
        saved = json.loads(row[0]) if row else {}
    except ValueError:
        return None
    return _acting_rule(saved.get("tick_admission")) if isinstance(saved, dict) else None


_LEDGER_ROW = ("capability", "level", "change", "evidence", "generalisation", "regressions", "cost", "reproducibility",
               "decision", "decided_by", "created_at")


def _live_reverts(db):
    """The improvement ledger's owner reverts in force in the live file: for each capability whose latest row is the
    owner's 'revert', that row (its id, then _LEDGER_ROW). A restore carries them like quiet (review1 CL3): an archive taken before
    the revert must not switch strategy selection back on."""
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='improvement_ledger'").fetchone() is None:
        return []
    return db.execute(f"SELECT {','.join('l.' + c for c in ('id', *_LEDGER_ROW))} FROM improvement_ledger l WHERE l.id IN "
                      "(SELECT max(id) FROM improvement_ledger GROUP BY capability) AND l.decision='revert' AND "
                      "l.decided_by='owner' ORDER BY l.id").fetchall()


def _live_named(db):
    """The improvement ledger's rows that a row a restore carries names (`ledger_id`): (the skill it is about, None for
    a method version, which is always carried; the ledger row's id; _LEDGER_ROW)."""
    out = []
    for table, skill in (("nervous_skills", "t.id"), ("nervous_reviews", "t.skill_id"), ("growth_methods", "NULL")):
        if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)).fetchone():
            out += db.execute(f"SELECT {skill},{','.join('l.' + c for c in ('id', *_LEDGER_ROW))} FROM {table} t "
                              "JOIN improvement_ledger l ON l.id=t.ledger_id").fetchall()
    return out


def _carry_ledger(copy, reverts, named, carried):
    """Append to the copy's improvement ledger the owner's reverts in force (`reverts`, noted in `carried`) and every
    row that a skill, review or method version the copy will hold names (`named`), in the live file's order. Returns
    {a row's id in the live file: its id in the copy}: the same one, unless the copy uses that number for another row."""
    skills = {i for (i,) in copy.execute("SELECT id FROM nervous_skills")}
    rows = {number: row for skill, number, *row in named if skill is None or skill in skills}
    again = set()
    for number, *row in reverts:
        # The owner's revert of a strategy or rule (improvement ledger, append-only) is carried like a setting: the
        # copy gets the same row appended unless its own latest row for that capability is already that revert.
        capability, created_at = row[0], row[-1]
        latest = copy.execute("SELECT decision, decided_by, created_at FROM improvement_ledger WHERE capability=? "
                              "ORDER BY id DESC LIMIT 1", (capability,)).fetchone()
        if latest is not None and latest[:2] == ("revert", "owner") and latest[2] >= created_at:
            continue
        rows[number] = row
        again.add(number)
        carried[f"improvement_ledger:{capability}"] = {"from": latest[0] if latest else None, "to": "revert"}
    out = {}
    for number, row in sorted(rows.items()):
        same = None if number in again else copy.execute(
            f"SELECT id FROM improvement_ledger WHERE {' AND '.join(c + '=?' for c in _LEDGER_ROW)} "
            "ORDER BY id=? DESC LIMIT 1", (*row, number)).fetchone()
        if same is None:
            last = copy.execute("SELECT coalesce(max(id), 0) FROM improvement_ledger").fetchone()[0]
            same = (max(number, last + 1),)
            copy.execute(f"INSERT INTO improvement_ledger(id,{','.join(_LEDGER_ROW)}) "
                         f"VALUES(?{',?' * len(row)})", (*same, *row))
        out[number] = same[0]
    return out


def _artifact_store():
    from ..artifacts import store as artifact_store      # lazy, as governance imports it (ADR-071)
    return artifact_store


def _learn():
    from ..artifacts import learn                        # lazy, as the artifact store (ADR-078)
    return learn


def _learning_record():
    from ..learning import record                        # lazy: learning/ imports this package (RECURSIVE)
    return record


def _nervous_record():
    from ..nervous import record                         # lazy, a literal import (NERVOUS AMENDMENTS C2)
    return record


def _foresight_store():
    from ..foresight import store as foresight          # lazy, as the other records
    return foresight


def _dialogue_store():
    from ..dialogue import store as dialogue             # lazy, as the other records
    return dialogue


def _projects():
    from ..webcortex import projects                    # lazy, as the other webcortex imports here
    return projects


def _growth_store():
    from ..growth import store as growth                # lazy, as the other records
    return growth


def _rest_observe():
    from ..rest import observe                          # lazy, as the other records
    return observe


def _read_forgets(db, now, wanted=None):
    from ..webcortex.signing import FRESH_SECONDS
    settings, warnings = _live_settings(db)
    return {
        "settings": settings, "settings_warnings": warnings, "tick_admission": _live_rule(db),
        # Who changed each carried setting last (the deletion log's last row of it): the copy's log ends with the
        # same, so `nsf setup` tells the owner's own choice from its own after a restore too.
        "setting_rows": _live_setting_rows(db),
        # The other settings rows (CARRIED_ROWS) and who changed each web setting last: the owner's current choices.
        "rows": _carried_rows(db), "web_rows": _live_web_rows(db),
        # What the owner undid of what the agent learned, and their own values of what it tunes: joined with the
        # copy's, so a restore never brings an undone learning back (learning_gate.carry).
        "learning_gate": learning_gate.held(db),
        "reverts": _live_reverts(db), "ledger": _live_named(db),
        # Cameras and partners forgotten by name (governance.SCOPE_KINDS): their changepoints carry no tombstone, so
        # the deletion log is the record, as for epochs below.
        "scopes": [(kind, label, json.loads(effects).get("state_version", float("inf")), requested_at, effects)
                   for kind, label, requested_at, effects in db.execute(
                       "SELECT target_kind, target_id, requested_at, effects FROM deletion_log WHERE target_kind IN "
                       f"({','.join('?' * len(governance.SCOPE_KINDS))}) ORDER BY id", governance.SCOPE_KINDS)],
        # Read while the replay applies them, in this snapshot (_snapshot).
        "tombstones": _Tombstones(db),
        # Consolidated readings the live file holds (ADR-044), by seq: an expired event of the copy becomes one only
        # when the live file kept it, with the live row's content. For a replay: only those of the copy's own events.
        "consolidated": _held_readings(db, wanted),
        # The highest evidence seq the live file ever issued or recorded. A consolidated reading is identified by its
        # seq alone, so the restored copy must never issue one of them again for another event.
        "max_seq": max(row[0] or 0 for row in (
            db.execute("SELECT seq FROM sqlite_sequence WHERE name='evidence'").fetchone() or (0,),
            db.execute("SELECT max(seq) FROM evidence").fetchone(),
            db.execute("SELECT max(seq) FROM evidence_consolidated").fetchone(),
            db.execute("SELECT max(seq) FROM tombstones").fetchone())),
        # The id counters of knowledge items and hypotheses (V1 K6: an id is never given again after a forget): an
        # archive older than an id the live file issued and forgot must not issue it again either.
        "sequences": dict(db.execute(f"SELECT name, seq FROM sqlite_sequence WHERE name IN "
                                     f"({','.join('?' * len(ID_COUNTERS))})", ID_COUNTERS).fetchall()),
        "datasets": [r[0] for r in db.execute("SELECT id FROM datasets WHERE deleted_at IS NOT NULL")],
        # The MCS predictions the live file holds: the copy keeps no other (lineage.replay; None: the live file has no
        # MCS tables to ask, and the copy is then tested only against itself, as with no live file).
        "mcs": lineage.ids(db),
        # The Wave 4 rows and holds the live file holds (migration 23): the copy keeps no other row of a scope, and
        # takes the live holds in (lineage.replay; None: no Wave 4 tables to ask).
        "mcs_w4": lineage.kept(db),
        # The learning record's rows the live file holds, with each gap's and candidate's state: the copy keeps no
        # other, and what the live file invalidated or rolled back stays so (learning/record.replay; None: no tables).
        "learning": _learning_record().held(db),
        # The nervous grants, their usage (and devices) the live file holds: the copy holds exactly these, so a restore
        # never brings back a revoked grant or refunds a spent budget; and regulation's changes, so one undone since is
        # not in force again (nervous/record.carry; None: no nervous tables).
        "nervous": _nervous_record().held(db),
        # The owner's foresight corrections and the versions' states the live file holds: the copy gets them verbatim,
        # so a deleted correction or a rollback is never undone (foresight/store.carry; None: no foresight tables).
        "foresight": _foresight_store().held(db),
        # The conversation the live file forgot (ids), the learned items withdrawn and the habits retired: the copy
        # never brings back a forgotten exchange, a withdrawn item or a retired habit (dialogue/store.carry).
        "dialogue": _dialogue_store().held(db),
        # Growth's opportunities, steps, forecasts, method versions, sources and days, and Rest's gaps and periods: the
        # copy gets the live file's of what both hold, so nothing withdrawn, reverted or spent comes back, no lease and
        # no period stays open (growth/store.carry, rest/observe.carry; None: before schema 42).
        "growth": _growth_store().held(db), "rest": _rest_observe().held(db),
        "roots": db.execute("SELECT digest,kind,forgotten_at FROM forgotten_roots").fetchall(),
        # One kind of a name the other channel still holds (governance.scrub_roots scoped; schema 15).
        "forgotten_scopes": db.execute("SELECT digest,kind,forgotten_at FROM forgotten_scopes").fetchall(),
        # Forgotten epochs with the state version their forget committed at: an epoch's derived rows carry no
        # tombstone (and its evidence may have expired first), so deletion_log is the record that it was forgotten.
        "epochs": [(name, json.loads(effects).get("state_version", float("inf")), requested_at, effects)
                   for name, requested_at, effects in db.execute(
                       "SELECT target_id, requested_at, effects FROM deletion_log WHERE target_kind='epoch' "
                       "ORDER BY id")],
        "web": db.execute("SELECT kind,digest,forgotten_at FROM web_forgotten").fetchall(),
        # The owner's removal of every own-text fingerprint (`nsf web config --forget-own-text`, ADR-067): no tombstone,
        # so the deletion log is the record, as for epochs above (webcortex.emitted.replay).
        "own_text": [(json.loads(effects).get("state_version", float("inf")), requested_at, effects)
                     for requested_at, effects in db.execute(
                         "SELECT requested_at, effects FROM deletion_log WHERE target_kind='own_text' ORDER BY id")],
        # The projects the owner removed: the log holds no name, so what the live file holds now says which one went
        # (webcortex/projects.replay; None: none was removed).
        "projects": _projects().read_removals(db),
        # Imagined records the live file removed (purged, forgotten with a source, expired, evicted; ADR-049).
        "imagined": db.execute("SELECT digest,reason,forgotten_at FROM imagined_forgotten").fetchall()
        if imagined.present(db) else [],
        # Artifacts the live file forgot (ADR-071): their index rows go from the copy too (artifacts/store.py).
        "artifacts": _artifact_store().read_forgotten(db),
        # Artifacts a root forget HELD because its scan could not finish, and the owner's releases (fix lane F4): no
        # tombstone, so the deletion log is the record (artifacts/store.replay_holds).
        "artifact_holds": _artifact_store().read_holds(db),
        # The owner's resets of the form outcomes (`nsf artifact feedback --reset`, ADR-078): no tombstone, so the
        # deletion log is the record, as for own text above (artifacts/learn.replay).
        "form_outcomes": _learn().read_resets(db),
        # Epoch streams leave no tombstone: a stream the live instance no longer holds was forgotten or expired.
        "streams": set(db.execute("SELECT id,sha256 FROM epoch_streams").fetchall()),
        # Retained raw audio likewise: a row the live instance no longer holds was forgotten, swept or expired.
        "audio": set(db.execute("SELECT segment_id,created_at FROM voice_audio").fetchall()),
        # Node revocations are authorisation withdrawn: like tombstones they are replayed, so a restore never brings
        # a revoked research node back as active (UAT T5-C03).
        "revoked": db.execute("SELECT device,revoked_at FROM autonomy_nodes WHERE revoked_at IS NOT NULL").fetchall(),
        # Keys revoked or replaced since (a rotation leaves no revoked row): no restored row may hold one live.
        "retired": db.execute("SELECT fingerprint,retired_at FROM node_keys_retired").fetchall(),
        # Nonces of signed node requests accepted within the replay window (twice the freshness window, as
        # nodes.verify_request keeps them): the copy must refuse those requests again too.
        "nonces": db.execute("SELECT device,nonce,seen_at FROM node_nonces WHERE seen_at>=?",
                             (now - 2 * FRESH_SECONDS,)).fetchall()}


def _replay(copy, forgets, now):
    """Migrate an archive's decoded copy and apply `forgets` (None: nothing) in one transaction, the WAL truncated
    and the journal back to DELETE. Shared by restore and rewrite, so both remove exactly the same rows."""
    tombstones = forgets["tombstones"] if forgets else []
    live_consolidated = forgets.get("consolidated", {}) if forgets else {}
    consolidated = unconsolidated = 0
    carried, settings_warnings = {}, list(forgets.get("settings_warnings", ())) if forgets else []
    scope_changes = 0
    forgotten = forgets["datasets"] if forgets else []
    roots = forgets["roots"] if forgets else []
    kind_scopes = forgets.get("forgotten_scopes", []) if forgets else []
    epochs = forgets["epochs"] if forgets else []
    web = forgets["web"] if forgets else []
    live_streams = forgets["streams"] if forgets else None
    live_audio = forgets["audio"] if forgets else None
    revoked = forgets["revoked"] if forgets else []
    retired = forgets["retired"] if forgets else []
    nonces = forgets["nonces"] if forgets else []
    removed = blobs = scrubbed = streams = voice = audio = nodes_revoked = epoch_rows = effects = 0
    named = []          # forgotten roots as an imagined record would name them (governance.naming_forms)
    web_removed = {"tasks": 0, "knowledge": 0, "sources": 0}
    invalidated = []
    copy.execute("PRAGMA secure_delete=ON")
    migrate(copy)  # an older archive gains forgotten_roots before the scrub below
    # Wave 4 lane D (review3c F6): the answer marks' scan of every task result, made before the write transaction
    web_marks = governance.prepare_replay_marks(copy, {(k, d) for k, d, _ in web}) if web else None
    copy.execute("BEGIN IMMEDIATE")
    if forgets and forgets.get("settings"):
        # First of all, so that nothing done to the copy from here on runs under a setting the owner has changed.
        try:
            saved = json.loads(copy.execute("SELECT value FROM meta WHERE key='config'").fetchone()[0])
            before = asdict(store.InstanceConfig.from_json(json.dumps(saved)))
        except (ValueError, TypeError):
            saved, before = None, {}
            settings_warnings.append("the archive's settings could not be read: no setting was written into the copy")
        # (compared with what the archive saved, type included: a damaged value there is replaced by the live one)
        before = before | {name: saved[name] for name in forgets["settings"] if saved and name in saved}
        carried = {name: {"from": before[name], "to": value} for name, value in forgets["settings"].items()
                   if saved is not None and (before[name] != value
                                             or isinstance(before[name], bool) != isinstance(value, bool))}
        live_rows = forgets.get("setting_rows") or {}

        def own(name):
            # the live file's last row of `name` when its "to" is the value saved there; a row that is not what is
            # saved says nothing about who chose it (setup_cli._files_look reads it the same way)
            row = live_rows.get(name)
            return row if row and "to" in row[1] and store.same_setting(row[1]["to"], forgets["settings"][name]) \
                else None

        def who(name):
            row = own(name)
            return {key: row[1][key] for key in _WHO if key in row[1]} if row else {}
        if carried:
            saved.update({name: change["to"] for name, change in carried.items()})
            copy.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(saved, sort_keys=True),))
            for name, change in sorted(carried.items()):
                copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                             (store.SETTING_KIND, name, now, json.dumps(change | who(name) | {"carried_by_restore": True},
                                                                        sort_keys=True)))
        # A setting whose value the archive already has: the copy's log still ends with the live file's last row of
        # it (who changed it, when), when that row is the value saved there, unless the archive's last row already
        # says the same (the same "to", "by" and "stated": that very row, or one an earlier restore or rewrite
        # carried; so a rewritten archive gains no second row). Value unchanged: from == to.
        for name in sorted(set(forgets["settings"]) - set(carried)):
            row = own(name)
            if saved is None or row is None:
                continue
            last = store.last_setting_change(copy, name)
            if last and "to" in last and store.same_setting(last["to"], row[1]["to"]) and \
                    last.get("by") == row[1].get("by") and bool(last.get("stated")) == bool(row[1].get("stated")):
                continue
            copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                         (store.SETTING_KIND, name, row[0], json.dumps(
                             {"from": before[name], "to": forgets["settings"][name], **who(name),
                              "carried_by_restore": True}, sort_keys=True)))
    if forgets and forgets.get("tick_admission"):
        # The timer's admission rule (ADR-050) is the owner's current choice too: an archive taken under "legacy"
        # never brings the looser rule back, nor one taken under "unified" undoes a later choice. Its change is logged
        # here; the whole web settings row follows below (CARRIED_ROWS).
        from ..webcortex.config import META_KEY
        row = copy.execute("SELECT value FROM meta WHERE key=?", (META_KEY,)).fetchone()
        try:
            web_saved = json.loads(row[0]) if row else {}
        except ValueError:
            web_saved = None
            settings_warnings.append("the archive's web settings could not be read: tick_admission was not written "
                                     "into the copy")
        rule = forgets["tick_admission"]
        if isinstance(web_saved, dict) and _acting_rule(web_saved.get("tick_admission")) != rule:
            change = {"from": _acting_rule(web_saved.get("tick_admission")), "to": rule}
            copy.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (META_KEY, json.dumps(web_saved | {"tick_admission": rule}, sort_keys=True)))
            copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES(?,?,?,?)",
                         (store.SETTING_KIND, "tick_admission", now,
                          json.dumps(change | {"carried_by_restore": True}, sort_keys=True)))
            carried["tick_admission"] = change
    # After tick_admission (which logs its own change): every other settings row as the live file has it.
    rows_carried = _carry_rows(copy, forgets["rows"], forgets.get("web_rows") or {}, settings_warnings, now) \
        if forgets and forgets.get("rows") is not None else {}
    gate_carried = learning_gate.carry(forgets.get("learning_gate") if forgets else None, copy, settings_warnings)
    # The clean-up the live file's own forgets left beside it (governance.schedule_cleanup) is not the copy's: an
    # archive written while one was pending would otherwise keep its salted digests of a forgotten task's URLs.
    copy.execute("DELETE FROM meta WHERE key=?", (governance.CLEANUP_KEY,))
    ledger = _carry_ledger(copy, forgets["reverts"], forgets["ledger"], carried) if forgets else None
    candidates = _root_candidates(copy) if roots or kind_scopes else {}
    applied = 0
    for tomb in tombstones:
        applied += 1
        event_id, seq, epoch, _, reason = tomb
        # The live file's consolidated reading of this very event (same id, seq and epoch): the copy keeps what the
        # event taught exactly as the live file does, and loses the rest of it like any expired event.
        kept = live_consolidated.get(seq) if reason == "expired" else None
        if kept is not None and kept[1] == epoch and copy.execute(
                "SELECT 1 FROM evidence WHERE id=? AND seq=? AND epoch=?", (event_id, seq, epoch)).fetchone():
            consolidated += copy.execute(
                "INSERT OR IGNORE INTO evidence_consolidated(seq,epoch,channel,root,value,sample_id,consolidated_at) "
                "VALUES(?,?,?,?,?,?,?)", kept).rowcount
        removed += copy.execute("DELETE FROM evidence WHERE id=?", (event_id,)).rowcount
        if reason != "expired":
            # A consolidated reading the owner forgot since (one event, its partner or its epoch): the live forget
            # changed the tombstone's reason from 'expired', which is how a copy that still holds the reading knows.
            unconsolidated += copy.execute("DELETE FROM evidence_consolidated WHERE seq=? AND epoch=?",
                                           (seq, epoch)).rowcount
        # The copy remembers the stronger reason too: an older archive restored FROM it must lose the reading.
        copy.execute("INSERT INTO tombstones(id,seq,epoch,deleted_at,reason) VALUES(?,?,?,?,?) "
                     "ON CONFLICT(id) DO UPDATE SET reason=excluded.reason, deleted_at=excluded.deleted_at "
                     "WHERE tombstones.reason='expired' AND excluded.reason!='expired'", tomb)
    if forgets:
        # Never issue an evidence seq the live file already used (see _read_forgets "max_seq").
        high = max(forgets.get("max_seq", 0), copy.execute("SELECT coalesce(max(seq),0) FROM evidence").fetchone()[0])
        if copy.execute("UPDATE sqlite_sequence SET seq=max(seq, ?) WHERE name='evidence'", (high,)).rowcount == 0 \
                and high:
            copy.execute("INSERT INTO sqlite_sequence(name,seq) VALUES('evidence',?)", (high,))
        for name, seq in forgets.get("sequences", {}).items():     # the larger counter of the two files
            if copy.execute("UPDATE sqlite_sequence SET seq=max(seq, ?) WHERE name=?", (seq, name)).rowcount == 0 \
                    and seq:
                copy.execute("INSERT INTO sqlite_sequence(name,seq) VALUES(?,?)", (name, seq))
    # Revision causes naming a removed event id become evidence:#forgotten, as in the live forget.
    causes = [cause.partition(":")[2] for (cause,) in copy.execute(
        "SELECT DISTINCT cause FROM belief_revisions WHERE cause LIKE 'evidence:%' OR cause LIKE 'forget:%'")]
    gone = _tombstoned(tombstones, causes)
    scrubbed += governance._forget_causes(copy, [i for i in causes if i in gone])
    if forgotten:
        from . import graphs  # imported lazily, as governance does, to keep modules decoupled
    for dataset_id in forgotten:
        blobs += copy.execute("UPDATE datasets SET blob=NULL, note=NULL, deleted_at=? "
                              "WHERE id=? AND deleted_at IS NULL", (now, dataset_id)).rowcount
        copy.execute("UPDATE datasets SET sha256='' WHERE id=?", (dataset_id,))
        effects += copy.execute("DELETE FROM graph_effects WHERE dataset_id=?", (dataset_id,)).rowcount
        invalidated += graphs.invalidate_dependents(copy, dataset_id, now)["invalidated"]
        effects += graphs.erase_learned_from(copy, dataset_id, now)["effects_deleted"]
    # The keys as the archive holds them: a knowledge item the live file forgot before it forgot a root its key held
    # left a tombstone of the key as it was then, which the scrub below relabels (governance._key_scrubber).
    keys_before = dict(copy.execute("SELECT id, key FROM web_knowledge").fetchall()) if web and roots else None
    if roots:
        copy.executemany("INSERT OR IGNORE INTO forgotten_roots(digest,kind,forgotten_at) VALUES(?,?,?)", roots)
        scrubbed += _scrub_copy(copy, candidates, {digest for digest, _, _ in roots}, named)
    if live_streams is not None:
        for stream in copy.execute("SELECT id,sha256 FROM epoch_streams").fetchall():
            if stream not in live_streams:
                streams += copy.execute("DELETE FROM epoch_streams WHERE id=?", (stream[0],)).rowcount
    # An epoch forgotten after this copy was written (its state version is older than the forget's) loses its
    # derived rows as in the live forget; a copy written after the forget may hold the same name used again.
    version = store.state_version(copy)
    scope_changes = governance.replay_scope_forgets(copy, forgets.get("scopes", ()) if forgets else (), version)
    if kind_scopes:     # after the changepoints of a camera or partner forgotten by name (counted there)
        copy.executemany("INSERT OR IGNORE INTO forgotten_scopes(digest,kind,forgotten_at) VALUES(?,?,?)",
                         kind_scopes)
        scrubbed += _scrub_copy_scopes(copy, candidates, {(digest, kind) for digest, kind, _ in kind_scopes},
                                        named)
    for epoch, forgotten_at_version, requested_at, effects_json in epochs:
        if version < forgotten_at_version:
            epoch_rows += sum(governance.drop_epoch_rows(copy, epoch).values())
            # The copy must remember the forget, as it keeps the tombstones above: it can become the individual, and
            # an older archive restored FROM it must lose the epoch too (review: a second restore brought the
            # revisions, decisions, questions and the note back, because the copy's deletion log held no record).
            # In the copy's own history the forget happens now, after its current state version, so an epoch of the
            # same name created in the copy later is newer than the record and is kept.
            if not copy.execute("SELECT 1 FROM deletion_log WHERE target_kind='epoch' AND target_id=? AND "
                                "requested_at=?", (epoch, requested_at)).fetchone():
                carried = {k: v for k, v in json.loads(effects_json).items() if k != "checkpoints_stale"} \
                    | {"state_version": version + 1, "replayed": True}     # the archive ids were the live file's
                copy.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) "
                             "VALUES('epoch',?,?,?)", (epoch, requested_at, json.dumps(carried, sort_keys=True)))
                # as the live forget does: the archives the copy lists were written before the forget
                copy.execute("UPDATE checkpoints SET status='stale' WHERE status='valid'")
    own_text = forgets.get("own_text") if forgets else None
    if own_text:
        from ..webcortex import emitted
        own_text_removed = emitted.replay(copy, own_text, version)
    if web:
        copy.executemany("INSERT OR IGNORE INTO web_forgotten(kind,digest,forgotten_at) VALUES(?,?,?)", web)
        web_removed = governance.replay_web_forgets(copy, {(k, d) for k, d, _ in web}, now, web_marks,
                                                    keys_before=keys_before)
        voice = governance.replay_voice_forgets(copy, {(k, d) for k, d, _ in web}, now)
    projects_removed = _projects().replay(copy, forgets.get("projects") if forgets else None, version)
    # what an archive holds of research or knowledge no longer held, written in the moment of a forget (review 6 M-3)
    repaired = governance.repair_transcripts(copy)     # (set-based: review 7 M2)
    copy.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (governance.REPAIR_KEY, json.dumps(governance._REPAIR_DONE)))
    # a signed request accepted after the archive was written stays a replay in the copy (security review A-5)
    copy.executemany("INSERT OR IGNORE INTO node_nonces(device,nonce,seen_at) VALUES(?,?,?)", nonces)
    for device, at in revoked:
        # revocation deletes the node's key (ADR-042 draft): a restore or rewrite never brings it back
        hit = copy.execute("UPDATE autonomy_nodes SET revoked_at=?, alg=NULL, public_key=NULL, key_fingerprint=NULL "
                           "WHERE device=? AND (revoked_at IS NULL OR revoked_at<?)", (at, device, at)).rowcount
        copy.execute("DELETE FROM node_enrolments WHERE device=?", (device,))
        nodes_revoked += hit
        copy.execute("DELETE FROM autonomy_sessions WHERE owner=?", (device,))
        copy.execute("UPDATE autonomy_sessions SET offered_to=NULL, offer_expires_at=NULL "
                     "WHERE offered_to=?", (device,))
    # A key the live instance retired (revoked, or replaced by a later enrolment of the same row, which leaves no
    # revoked row) is revoked wherever the copy still holds it, so neither a revocation nor a rotation is undone.
    copy.executemany("INSERT OR IGNORE INTO node_keys_retired(fingerprint,retired_at) VALUES(?,?)", retired)
    for device, at in copy.execute("SELECT n.device, r.retired_at FROM autonomy_nodes n JOIN node_keys_retired r ON "
                                   "r.fingerprint=n.key_fingerprint WHERE n.revoked_at IS NULL").fetchall():
        nodes_revoked += copy.execute("UPDATE autonomy_nodes SET revoked_at=?, alg=NULL, public_key=NULL, "
                                      "key_fingerprint=NULL WHERE device=?", (at, device)).rowcount
        copy.execute("DELETE FROM node_enrolments WHERE device=?", (device,))
        copy.execute("DELETE FROM node_nonces WHERE device=?", (device,))
        copy.execute("DELETE FROM autonomy_sessions WHERE owner=?", (device,))
        copy.execute("UPDATE autonomy_sessions SET offered_to=NULL, offer_expires_at=NULL "
                     "WHERE offered_to=?", (device,))
    copy.execute("DELETE FROM node_enrolments WHERE key_fingerprint IN (SELECT fingerprint FROM node_keys_retired)")
    if live_audio is not None:
        for row in copy.execute("SELECT segment_id,created_at FROM voice_audio").fetchall():
            if row not in live_audio:
                audio += copy.execute("DELETE FROM voice_audio WHERE segment_id=?", (row[0],)).rowcount
    # Last, after every other replay: imagined records the live file removed since, those past their lifetime, and
    # those derived from anything the replay above removed (ADR-049).
    imagined_removed = imagined.replay(copy, forgets.get("imagined", []) if forgets else [], now)
    # Then, as the live forget did, those whose text holds a root forgotten above (governance._imagined_cascade):
    # what the live tombstones already removed is gone, so this finds only what they do not name.
    imagined_removed += imagined.remove_naming(copy, named, now)[0]
    artifacts_removed = _artifact_store().replay(copy, forgets.get("artifacts", []) if forgets else [], now)
    holds_carried = _artifact_store().replay_holds(copy, forgets.get("artifact_holds") if forgets else None)
    # (an artifact removed above took its form outcomes with it, by schema 21's trigger)
    outcomes_removed = _learn().replay(copy, forgets.get("form_outcomes") if forgets else None, version)
    # Last of all: the MCS rows that what the copy no longer holds leaves unsupported (ARCHITECTURE 3.3).
    mcs_removed = lineage.replay(copy, live=forgets.get("mcs") if forgets else None,
                                 kept=forgets.get("mcs_w4") if forgets else None)
    mcs_holds_carried = mcs_removed.pop("mcs_holds_carried", 0)
    # And the learning record's rows (schema 28): the replayed forgets' triggers took what they reach; the copy keeps
    # only what the live file holds, in the state the live file holds it.
    learning_removed = _learning_record().replay(copy, forgets.get("learning") if forgets else None, now)
    # The kept files' bytes and the captures the archive carries (v1 R-c): what no remaining row or task names goes.
    archived_removed = {"artifact_bytes": _artifact_store().replay_archived(copy),
                        "captures": _capture_store().replay_archived(copy)}
    # And the nervous grants and usage (schema 29): the live file's rows verbatim (AMENDMENTS B4).
    nervous_carried = _nervous_record().carry(forgets.get("nervous") if forgets else None, copy, ledger, now=now)
    # (N13, SPEC 4.8: and no delegated request or nonce of the past; the devices came with the carry)
    nervous_carried.update(_nervous_record().empty_mesh(copy))
    # And foresight's corrections and version states (schema 38): the live file's (the replayed forgets' triggers
    # took the decision records they reach).
    foresight_carried = _foresight_store().carry(forgets.get("foresight") if forgets else None, copy)
    # And conversation's forgets, withdrawals and retirements (schema 39; a replayed voice forget's trigger and the
    # partner scrub above took what they reach).
    dialogue_carried = _dialogue_store().carry(forgets.get("dialogue") if forgets else None, copy, now)
    # Growth's and Rest's (schema 42), after the nervous skills, whose replacement took the rows that name them.
    growth_carried = _growth_store().carry(forgets.get("growth") if forgets else None, copy, now, ledger)
    if growth_carried.get("growth_opportunities_dropped"):
        governance.purge_sleep(copy, now)       # a night's report may name an opportunity that went, as live
    rest_carried = _rest_observe().carry(forgets.get("rest") if forgets else None, copy, now)
    if lineage.held(copy):
        governance.mcs_checked(copy)        # every removal the copy logged is reflected in its MCS rows now
    copy.execute("COMMIT")
    copy.execute("PRAGMA wal_checkpoint(TRUNCATE)")  # no frame of a removed row stays behind
    copy.execute("PRAGMA journal_mode=DELETE")
    return {"tombstones_applied": applied, "evidence_removed": removed,
            "evidence_consolidated": consolidated, "consolidated_removed": unconsolidated,
            "settings_carried": carried, "settings_warnings": settings_warnings,
            **({"settings_rows_carried": rows_carried} if rows_carried else {}),
            **({"learning_gate_carried": gate_carried} if gate_carried else {}),
            "scope_changes_removed": scope_changes,
            "epoch_rows_removed": epoch_rows,
            "datasets_blanked": blobs, "graph_effects_removed": effects,
            "graphs_invalidated": invalidated, "derived_rows_scrubbed": scrubbed, "streams_removed": streams,
            "web_forgotten_applied": len(web), "web_removed": web_removed, "voice_sessions_removed": voice,
            "voice_audio_removed": audio, "node_revocations_applied": nodes_revoked,
            **({"transcript_lines_repaired": repaired} if repaired else {}),
            "imagined_removed": imagined_removed,
            **({"artifacts_removed": artifacts_removed} if artifacts_removed else {}),
            **({"artifact_holds_carried": holds_carried} if holds_carried else {}),
            **({"form_outcomes_removed": outcomes_removed} if outcomes_removed else {}),
            **({"mcs_removed": mcs_removed} if mcs_removed else {}),
            **({"mcs_holds_carried": mcs_holds_carried} if mcs_holds_carried else {}),
            **({"learning_removed": learning_removed} if learning_removed else {}),
            **({"nervous_carried": nervous_carried} if nervous_carried else {}),
            **({"foresight_carried": foresight_carried} if foresight_carried else {}),
            **({"dialogue_carried": dialogue_carried} if dialogue_carried else {}),
            **({"growth_carried": growth_carried} if growth_carried else {}),
            **({"rest_carried": rest_carried} if rest_carried else {}),
            **({"projects_removed": projects_removed} if projects_removed else {}),
            **({"archived_removed": archived_removed} if any(archived_removed.values()) else {})} | (
                {"own_text_removed": own_text_removed} if own_text else {})


# ---- rewrite in place after a forget ------------------------------------------------------------------------------
# Forget kinds whose replay into an archive copy (_replay, the same as a restore's) is the live forget's whole
# cascade: governance.replay_voice_forgets and replay_web_forgets. An archive made stale only by these is rewritten
# without the forgotten rows and is valid again. Other kinds (evidence, epoch, partner, dataset, expiry) leave derived
# rows the replay does not reach, and an archive made stale while it was written has no recorded cause: those stay
# stale until `rebuild` replaces them.
REWRITABLE_KINDS = frozenset({"voice_session", "research", "knowledge", "source", imagined.DELETION_KIND,
                              "artifact",        # artifacts/store.py DELETION_KIND: replay() is its whole cascade
                              "own_text",        # webcortex.emitted.DELETION_KIND: its replay is the whole removal
                              "form_outcomes",   # artifacts/learn.DELETION_KIND: its replay is the whole removal
                              "conversation"})   # dialogue/store.DELETION_KIND: carry() repeats the whole removal
JOURNAL_SUFFIX = ".rewrite"


class _Hasher:
    """A write-only sink that hashes what archive.unpack decodes (the rewritten archive is decoded once to check it)."""

    def __init__(self):
        self.digest, self.size = hashlib.sha256(), 0

    def write(self, data):
        self.digest.update(data)
        self.size += len(data)


def _fsync_dir(folder):
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


@contextmanager
def _folder_lock(folder, wait=True):
    """An exclusive flock on the archive folder itself (no lock file): one rewrite at a time per folder, no prune or
    rebuild deletes an archive while it is rewritten, and no archive being made is taken for an unregistered one.
    wait=False: yields False at once when another holds it."""
    import fcntl
    fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY)
    try:
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | (0 if wait else fcntl.LOCK_NB))
        except BlockingIOError:
            yield False
            return
        yield True
    finally:
        os.close(fd)


ARCHIVE_GLOB = "checkpoint-*.nsfa"
_ARCHIVE_NAME = re.compile(r"checkpoint-\d{8}T\d{6}Z-\d{1,20}(?:-\d{1,6})?\.nsfa")
NOT_IN_REGISTRY = ("these archive files are in this individual's checkpoint folder but not in its registry (moved "
                   "with the folder, restored from, copied in by hand, or another individual's of the same name): "
                   "a forget does not reach them and `nsf checkpoint restore` cannot use them; unpack one with `nsf "
                   "archive unpack` if you need it, and delete them yourself if you do not")


def _marker(folder, db_path):
    """The marker of an archive this individual's `create` is writing in `folder`: one file per individual."""
    key = hashlib.sha256(str(Path(db_path).resolve()).encode()).hexdigest()[:16]
    return Path(folder) / f".in-progress.{key}"


def _mark(folder, db_path, name):
    fd = os.open(_marker(folder, db_path), os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w") as handle:
        handle.write(json.dumps({"archive": name}))
        handle.flush()
        os.fsync(handle.fileno())


def _unmark(folder, db_path):
    _marker(folder, db_path).unlink(missing_ok=True)


def _registered(db):
    return {str(Path(p).resolve()) for (p,) in db.execute("SELECT path FROM checkpoints WHERE status!='deleted'")}


UNFINISHED_ELSEWHERE = ("an archive a checkpoint of this individual began in another folder and did not finish "
                        "registering: a forget does not reach it and `nsf checkpoint restore` cannot use it; delete it "
                        "yourself")


def remove_unfinished(db, db_path) -> dict:
    """What this software's own checkpoint began and did not finish registering, which its marker (_mark, in the
    individual's checkpoint folder, cleared only after the COMMIT that registers the archive: a marker naming a
    registered archive is dropped and the archive kept) names. In the individual's
    checkpoint folder (default_dir) that file is removed, with the marker, and the working folders of dead processes
    (archive.sweep_partials). Nothing else is ever removed: not an archive another individual or older software wrote,
    not one moved or copied in, not one the marker names when the registry lists it, nor any when the registry's
    archives lie outside this folder (the individual was moved: unknown_archives reports them instead). A marker
    naming an absolute path in another folder (a checkpoint into a folder of the owner's choosing) only names that
    file, when it exists and the registry does not list it (UNFINISHED_ELSEWHERE): nothing outside the individual's
    own folder is removed. A marker that cannot be read or names anything else is dropped and removes nothing. Run
    at every open and sweep; skipped while an archive is being made there (the folder lock). Returns {"removed":
    [names], "left": [absolute paths]} with what there is, {} when nothing."""
    folder = default_dir(db_path)
    try:
        if not folder.is_dir():
            return {}
        archive.sweep_partials(folder)
        marker = _marker(folder, db_path)
        if not marker.exists():
            return {}
        with _folder_lock(folder, wait=False) as held:
            if not held or not marker.exists():
                return {}
            try:
                name = json.loads(marker.read_text(encoding="utf-8")).get("archive")
            except (OSError, ValueError, AttributeError):
                name = None
            marker.unlink(missing_ok=True)
            if not isinstance(name, str):
                return {}
            registered = _registered(db)
            if os.path.isabs(name) and Path(name).parent.resolve() != folder.resolve():
                target = Path(name)
                if _ARCHIVE_NAME.fullmatch(target.name) and target.is_file() and \
                        str(target.resolve()) not in registered:
                    return {"left": [str(target)]}
                return {}
            if not _ARCHIVE_NAME.fullmatch(name):
                return {}
            target = folder / name
            if target.is_symlink() or not target.is_file() or str(target.resolve()) in registered:
                return {}
            if any(Path(p).parent != folder.resolve() for p in registered):
                return {}
            target.unlink()
        return {"removed": [name]}
    except OSError:
        return {}


def unknown_archives(db, db_path) -> list:
    """The archive files in the individual's checkpoint folder that its registry does not list, by name (sorted):
    reported, never removed (NOT_IN_REGISTRY)."""
    folder = default_dir(db_path)
    try:
        if not folder.is_dir():
            return []
        registered = _registered(db)
        return sorted(f.name for f in folder.glob(ARCHIVE_GLOB) if str(f.resolve()) not in registered)
    except OSError:
        return []


def _journal(path):
    return Path(f"{path}{JOURNAL_SUFFIX}")


ROUTINE = frozenset({"sweep", "sweep_streams"})     # what a routine expiry logs: not a forget


def _causes(db, checkpoint_id):
    """The deletion_log kinds that made this archive stale (the rows naming it in effects.checkpoints_stale)."""
    kinds = set()
    for kind, effects in db.execute("SELECT target_kind, effects FROM deletion_log WHERE target_kind!='checkpoint' "
                                    "AND effects LIKE '%checkpoints_stale%'"):
        try:
            stale = json.loads(effects).get("checkpoints_stale") or []
        except (ValueError, AttributeError):
            continue
        if checkpoint_id in stale:
            kinds.add(kind)
    return kinds


def rewritable(db, row) -> str | None:
    """None when this stale archive can be rewritten in place, else why it needs `rebuild` instead."""
    if row["status"] != "stale":
        return f"checkpoint {row['id']} is {row['status']}, not stale"
    kinds = _causes(db, row["id"])
    if not kinds:
        return "no recorded forget made it stale (a deletion raced its creation); rebuild replaces it"
    other = sorted(kinds - REWRITABLE_KINDS)
    if other:
        return f"made stale by a forget of kind {', '.join(other)}, which a rewrite cannot fully replay; rebuild " \
               "replaces it"
    return None


def _recover(db, row):
    """Finish or roll back a rewrite that a killed process left half done (its journal next to the archive). The
    archive file is always whole (it is replaced by a rename), so the journal only says which hash the registry must
    carry: the new one once the rename happened, else the old one stays. Taken under the folder lock, so a rewrite
    still running in another process is never settled half-way. Returns the current row."""
    journal = _journal(row["path"])
    pending = Path(f"{journal}.tmp")
    if not journal.exists() and not pending.exists():
        return row
    path = Path(row["path"])
    with _folder_lock(path.parent):
        pending.unlink(missing_ok=True)          # a journal never finished: no rename can have followed it
        row = _row(db, row["id"])
        if not journal.exists():
            return row
        try:
            info = json.loads(journal.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            info = {}
        actual = _sha256(path) if path.is_file() else None
        if actual is not None and actual == info.get("new_sha256") and row["sha256"] == info.get("old_sha256"):
            with store.write(db):
                _commit_rewrite(db, row["id"], info, info.get("at", 0.0), recovered=True)
        elif actual not in (info.get("old_sha256"), info.get("new_sha256")):
            return row     # neither: not ours to settle; verify reports the mismatch
        journal.unlink(missing_ok=True)
        _fsync_dir(path.parent)
    return _row(db, row["id"])


def _commit_rewrite(db, checkpoint_id, info, now, *, recovered=False):
    """Register the rewritten archive (caller owns the transaction)."""
    db.execute("UPDATE checkpoints SET sha256=?, bytes=?, status='valid', verified_at=? WHERE id=? AND sha256=?",
               (info["new_sha256"], info["bytes"], now, checkpoint_id, info["old_sha256"]))
    effects = {"status": "rewritten", "old_sha256": info["old_sha256"], "new_sha256": info["new_sha256"],
               "bytes": info["bytes"], "removed": info.get("removed", {}), "recovered": recovered}
    db.execute("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects) VALUES('checkpoint',?,?,?)",
               (str(checkpoint_id), now, json.dumps(effects, sort_keys=True)))
    store.bump_state_version(db)


def rewrite(db, checkpoint_id, now):
    """Rewrite one stale archive without what the instance has forgotten since it was written, in place.

    The archive is decoded next to itself (archive.partial_dir: removed however this ends, swept if killed), the same
    replay as a restore is applied, the copy is vacuumed into a new file there (no freed page keeps a removed row)
    and checked (integrity_check), packed with the archive's own policy, decoded again and compared (sha256), then
    published crash-safe: a journal with the old and new hashes is written and fsynced, the new archive replaces the
    old one by rename, the registry takes the new hash, size and status 'valid' in one transaction, and the journal is
    removed. A kill at any point leaves the old archive whole or the new one whole; _recover settles the registry.
    Returns {"id", "path", "old_sha256", "new_sha256", "old_bytes", "bytes", "removed", "seconds"}."""
    import time
    started = time.monotonic()
    row = _recover(db, _row(db, checkpoint_id))
    why = rewritable(db, row)
    if why:
        raise Conflict(why)
    path = Path(row["path"])
    if not path.is_file():
        raise NotFound(f"Checkpoint file {path} is missing")
    old_umask = os.umask(0o077)
    try:
        with _folder_lock(path.parent), archive.partial_dir(path.parent) as directory:
            if _sha256(path) != row["sha256"]:
                raise Conflict(f"Checkpoint {checkpoint_id} fails verification: archive hash differs from the "
                               "registry")
            staged = directory / "rewritten.sqlite"
            with path.open("rb") as source, staged.open("wb") as dest:
                try:
                    archive.unpack(source, dest)
                except ValueError as error:
                    raise Conflict(f"Checkpoint {checkpoint_id} cannot be decoded: {error}") from None
            vacuumed = directory / "vacuumed.sqlite"
            with closing(sqlite3.connect(staged, isolation_level=None)) as copy:
                with _snapshot(db, now, _journal_seqs(copy)) as forgets:
                    removed = _replay(copy, forgets, now)
                # VACUUM INTO writes the compacted copy here, not into a temporary database in the system temp
                # directory; no freed page of a removed row is carried over.
                copy.execute("PRAGMA temp_store=MEMORY")
                copy.execute("VACUUM INTO ?", (str(vacuumed),))
            staged.unlink()
            with closing(sqlite3.connect(vacuumed)) as copy:
                check = copy.execute("PRAGMA integrity_check").fetchone()[0]
            if check != "ok":
                raise Conflict(f"Checkpoint {checkpoint_id} rewrite failed its database check: {check}")
            raw = _sha256(vacuumed)
            packed = directory / "rewritten.nsfa"
            fd = os.open(packed, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
            with vacuumed.open("rb") as source, os.fdopen(fd, "wb") as out:
                archive.pack(source, out, POLICIES.get(row["policy"], archive.COLD))
                out.flush()
                os.fsync(out.fileno())
            decoded = _Hasher()
            with packed.open("rb") as source:
                archive.unpack(source, decoded)
            if decoded.digest.hexdigest() != raw:
                raise Conflict(f"Checkpoint {checkpoint_id} rewrite failed verification: the new archive does not "
                               "decode to the rewritten copy")
            info = {"id": checkpoint_id, "old_sha256": row["sha256"], "new_sha256": _sha256(packed),
                    "bytes": packed.stat().st_size, "at": now, "removed": removed}
            with store.write(db):    # no other writer may change the registry row between the check and the commit
                current = db.execute("SELECT sha256, status FROM checkpoints WHERE id=?", (checkpoint_id,)).fetchone()
                if tuple(current) != (row["sha256"], "stale") or not path.is_file():
                    raise Conflict(f"Checkpoint {checkpoint_id} changed while it was rewritten; nothing replaced")
                journal = _journal(path)
                tmp = Path(f"{journal}.tmp")
                tmp.write_text(json.dumps(info, sort_keys=True), encoding="utf-8")
                with tmp.open("rb") as handle:
                    os.fsync(handle.fileno())
                os.replace(tmp, journal)
                _fsync_dir(path.parent)
                os.replace(packed, path)       # atomic: the old archive or the new one, never a mix
                _fsync_dir(path.parent)
                _commit_rewrite(db, checkpoint_id, info, now)
            journal.unlink()
            _fsync_dir(path.parent)
    finally:
        os.umask(old_umask)
    return {"id": checkpoint_id, "path": str(path), "old_sha256": row["sha256"], "new_sha256": info["new_sha256"],
            "old_bytes": row["bytes"], "bytes": info["bytes"], "removed": removed,
            "seconds": round(time.monotonic() - started, 2)}


def rewrite_stale(db, now, ids=None) -> dict:
    """Rewrite every stale archive that can be rewritten (or those in `ids`). Returns {"rewritten": [rewrite()
    results], "not_rewritten": [{"id", "reason"}]}; one archive's failure does not stop the others, and a failed
    one stays stale (its old file untouched)."""
    out = {"rewritten": [], "not_rewritten": []}
    for row in listing(db):
        if row["status"] != "stale" or (ids is not None and row["id"] not in ids):
            continue
        try:
            out["rewritten"].append(rewrite(db, row["id"], now))
        except (Conflict, NotFound, OSError, ValueError, sqlite3.DatabaseError) as error:
            out["not_rewritten"].append({"id": row["id"], "reason": str(error)})
        except (ArithmeticError, RecursionError, TypeError, KeyError) as error:    # a value no check foresaw (review
            out["not_rewritten"].append({"id": row["id"], "reason": f"the archive could not be rewritten "  # 6 M-2)
                                         f"({type(error).__name__}); it stays stale until `nsf checkpoint rebuild`"})
    return out


def after_forget(db, now) -> dict:
    """Rewrite the stale archives a forget left (rewrite_stale), delete those a rewrite cannot fix and make one new
    checkpoint in their place (rebuild_stale: a forget leaves no archive holding what it removed, OPS-01), and say what
    happened, for the forget's result: {"checkpoints_rewritten": [{id, path, old_bytes, bytes, seconds}],
    "checkpoints_not_rewritten": [{id, reason}] (only when some were not), "checkpoints_replaced": [ids deleted] and
    "checkpoint_created": the new id (only when some were replaced), "checkpoints_not_replaced": why (only when the
    replacement failed), "checkpoints_stale": the ids still stale}."""
    done = rewrite_stale(db, now)
    out = {"checkpoints_rewritten": [{k: r[k] for k in ("id", "path", "old_bytes", "bytes", "seconds")}
                                     for r in done["rewritten"]]}
    if done["not_rewritten"]:
        out["checkpoints_not_rewritten"] = done["not_rewritten"]
    path = store.database_path(db)
    # only what a forget made stale is replaced: an archive a routine expiry made stale is the person's restore
    # history and stays as it is (Day 1 review), and nothing older is pruned
    forgot = [r["id"] for r in done["not_rewritten"] if not _causes(db, r["id"]) <= ROUTINE]
    if forgot and path is not None:
        try:
            rebuilt = rebuild_stale(db, path, default_dir(path), now, ids=forgot, keep=None)
            out["checkpoints_replaced"] = rebuilt["deleted"] + rebuilt["missing"]
            out["checkpoint_created"] = rebuilt["new_checkpoint"]["id"]
        except (Conflict, NotFound, WritesPaused, OSError, sqlite3.DatabaseError) as error:
            out["checkpoints_not_replaced"] = str(error)
    out["checkpoints_stale"] = [r["id"] for r in listing(db) if r["status"] == "stale"]
    return out


def _root_candidates(copy):
    """Camera/word roots named in the copy (evidence rows and belief summaries), before tombstones apply."""
    found = {("camera" if channel == "camera" else "partner", root) for channel, root in copy.execute(
        "SELECT DISTINCT channel, root FROM evidence WHERE channel IN ('camera','word') UNION "
        "SELECT DISTINCT channel, root FROM evidence_consolidated WHERE channel IN ('camera','word')")}
    for (summary,) in copy.execute("SELECT summary FROM belief_revisions"):
        try:
            parsed = json.loads(summary)
        except ValueError:
            continue
        if isinstance(parsed, dict):
            for key, kind in (("sensors", "camera"), ("partners", "partner")):
                if isinstance(parsed.get(key), dict):
                    found.update((kind, root) for root in parsed[key])
    return found


def _scrub_copy(copy, candidates, digests, named):
    """Scrub, in a restore's staged copy, every candidate root that the live instance has forgotten; their
    governance.naming_forms are added to `named` (the imagined records holding them go after imagined.replay)."""
    instance_id = store.birth(copy)["instance_id"]
    roots = {}
    for kind, root in sorted(candidates):
        digest = governance.root_digest(instance_id, root)
        if digest in digests and root not in roots and not governance.root_held(copy, root):
            roots[root] = (kind, digest)
    named.extend(governance.naming_forms(roots))
    return governance.scrub_roots(copy, roots)


def _scrub_copy_scopes(copy, candidates, forgotten, named):
    """In a restore's staged copy: scrub the kind of every candidate name that the live instance forgot as that kind
    while the other channel kept the name (forgotten: {(digest, kind)}), unless the copy still holds evidence of that
    kind (a newer camera or partner of the same name). A name with no evidence left at all in the copy is scrubbed
    only as that kind too: its other kind is still held by the live instance."""
    instance_id = store.birth(copy)["instance_id"]
    parts = {"camera": {}, "partner": {}}
    for kind, root in sorted(candidates):
        digest = governance.root_digest(instance_id, root)
        channel = "camera" if kind == "camera" else "word"
        if (digest, kind) in forgotten and not governance.root_held(copy, root, channel):
            parts[kind][root] = (kind, digest)
    named.extend(f for part in parts.values() for f in governance.naming_forms(part, scoped=True))
    return sum(governance.scrub_roots(copy, part, scoped=True) for part in parts.values() if part)


def _unlink(rows, now, extra):
    """Delete archive files. Returns (deleted ids, missing ids, deletion_log rows, error or None)."""
    deleted, missing, log = [], [], []
    for row in rows:
        path = Path(row["path"])
        try:
            if path.parent.is_dir():
                with _folder_lock(path.parent):    # not while a rewrite replaces it
                    path.unlink()
            else:
                path.unlink()
            status, failure = "deleted", None
        except FileNotFoundError:
            status, failure = "missing", f"checkpoint file {path} was already gone"
        except OSError as error:
            return deleted, missing, log, Conflict(f"Could not delete checkpoint {row['id']}: {error}")
        (missing if failure else deleted).append(row["id"])
        log.append((row["id"], status, json.dumps({"status": status, **extra}), failure))
    return deleted, missing, log, None


def _record(db, now, log):
    """Record unlinked archives in one transaction (one state_version bump)."""
    if not log:
        return
    with store.write(db):
        db.executemany("UPDATE checkpoints SET status=? WHERE id=?", [(status, i) for i, status, _, _ in log])
        db.executemany("INSERT INTO deletion_log(target_kind,target_id,requested_at,effects,failure) "
                       "VALUES('checkpoint',?,?,?,?)", [(str(i), now, effects, failure) for i, _, effects, failure in log])
        store.bump_state_version(db)


def _check_keep(keep):
    if isinstance(keep, bool) or not isinstance(keep, int) or keep < 1:
        raise ValidationError("keep must be a positive integer")
    return keep


def sweep(db, db_path=None) -> int:
    """Remove working directories a killed checkpoint, restore or rewrite left in the archive folders (each holds a
    full copy of the instance; archive.sweep_partials) and settle any rewrite a kill interrupted (_recover). Run by
    every prune and at console start (every conversion also sweeps its folder's working directories; verify,
    restore and rewrite settle their own archive first)."""
    for row in listing(db):
        if row["status"] not in ("deleted", "missing"):
            _recover(db, row)
    folders = {Path(r["path"]).parent for r in listing(db)}
    if db_path is not None:
        folders.add(default_dir(db_path))
    return sum(archive.sweep_partials(folder) for folder in sorted(folders) if folder.is_dir())


def prune(db, now, keep=7, db_path=None):
    """Delete valid archives beyond the newest `keep`; mark them 'deleted' (or 'missing') and log each one.
    Abandoned working directories in the archive folders are removed too (sweep)."""
    _check_keep(keep)
    sweep(db, db_path)
    valid = [r for r in listing(db) if r["status"] == "valid"]
    valid.sort(key=lambda r: (r["created_at"], r["id"]), reverse=True)
    deleted, missing, log, error = _unlink(valid[keep:], now, {"pruned": True, "keep": keep})
    _record(db, now, log)
    if error:
        raise error
    return {"kept": [r["id"] for r in valid[:keep]], "deleted": deleted, "missing": missing}


def rebuild_stale(db, db_path, out_dir, now, *, policy="cold", keep=7, ids=None):
    """Create one fresh checkpoint, delete the stale archive files (those in `ids` only, when given), then prune valid
    ones beyond `keep` (none when `keep` is None)."""
    if keep is not None:
        _check_keep(keep)
    stale = [r for r in listing(db) if r["status"] == "stale" and (ids is None or r["id"] in ids)]
    fresh = create(db, db_path, out_dir, now, policy=policy)
    deleted, missing, log, error = _unlink(stale, now, {"replaced_by": fresh["id"]})
    _record(db, now, log)
    if error:
        raise error
    return {"new_checkpoint": fresh, "deleted": deleted, "missing": missing,
            "pruned": prune(db, now, keep) if keep is not None else []}
