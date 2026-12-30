"""Instance database schema and forward-only migrations.

One SQLite file is one individual. Tables are grouped by owning module; only the
owning module writes its tables, other modules read them or call the owner's API.
Schema version is tracked in PRAGMA user_version. Migrations are append-only:
never edit a released migration, add a new one.
"""
import sqlite3

# The graph-revision triggers of version 15 (forget_dataset's erasure, ADR-048), by name. Migration 15 creates them;
# ensure_triggers recreates any that differs, for a file migrated by an earlier, unreleased build of version 15 (its
# identity trigger refused the 'erased' digest and it had no delete trigger).
_TRIGGERS_15 = {
    "graph_identity_immutable": """CREATE TRIGGER graph_identity_immutable BEFORE UPDATE OF blob, sha256, rule_version,
      context, origin ON graph_revisions WHEN NOT (OLD.status='invalidated' AND NEW.status='invalidated'
        AND NEW.blob=X'' AND (NEW.sha256 IS OLD.sha256 OR NEW.sha256='erased') AND NEW.rule_version IS OLD.rule_version
        AND NEW.context IS OLD.context AND NEW.origin IS OLD.origin)
      BEGIN SELECT RAISE(ABORT,'graph snapshot identity is immutable'); END""",
    "graph_erased_stays_invalidated": """CREATE TRIGGER graph_erased_stays_invalidated BEFORE UPDATE OF status
      ON graph_revisions WHEN OLD.blob=X'' AND NEW.status!='invalidated'
      BEGIN SELECT RAISE(ABORT,'an erased graph snapshot stays invalidated'); END""",
    "graph_revisions_never_deleted": """CREATE TRIGGER graph_revisions_never_deleted BEFORE DELETE ON graph_revisions
      BEGIN SELECT RAISE(ABORT,'graph revisions are never deleted'); END""",
}

# Version 17 (the imagined store, ADR-049): an imagined record's id is 'imagined:' and 32 lowercase hex digits. No
# column through which evidence, a claim, a knowledge item, a verification, a corroboration, a calibration settlement or
# a belief revision names what it rests on may name such an id. Only REFERENCES are tested: a whole-id column (its
# value lower-cased and trimmed of white space, so case and padding do not hide an id), a revision cause that contains
# one ("evidence:<id>"), and the elements of a JSON list of ids, read with json_each (so a JSON escape does not hide
# one either; an object element by its id keys). Free text is never tested: a page title, a quote, a detail or a
# verification record may read like an id, and a web page titled "imagined:<32 hex>" must not stop a consolidation.
_IMAGINED_ID = "imagined:" + "[0-9a-f]" * 32
# table -> (whole-id columns, containing columns, {JSON id-list column: the id keys of an object element})
_NO_IMAGINED = {
    "evidence": (("id", "root", "sample_id"), (), {}),
    "evidence_consolidated": (("root", "sample_id"), (), {}),
    "belief_revisions": ((), ("cause",), {}),
    "web_tasks": (("parent_id",), (), {}),
    "web_events": (("task_id",), (), {}),
    "web_sources": (("task_id",), (), {}),
    "web_claims": (("id", "task_id", "source_id"), (), {}),
    "web_claim_links": (("src", "dst", "task_id"), (), {}),
    "web_knowledge": (("task_id",), (), {"supporting": (), "contradicting": ("claim", "task", "claim_id")}),
    "web_monitors": (("last_task_id",), (), {}),
    "web_mentions": (("claim_id", "knowledge_id", "task_id"), (), {}),
    "web_hypotheses": (("task_id", "knowledge_id", "parent_id"), (), {"claims": ()}),
    "web_predictions": (("task_id", "knowledge_id", "hypothesis_id"), (), {}),
    "web_feedback": (("task_id", "knowledge_id"), (), {}),
    "voice_segments": (("task_id",), (), {}),
}


def _names_imagined(expr):
    """SQL: `expr` is, as a whole, an imagined id (case and surrounding white space ignored)."""
    return f"lower(trim(coalesce({expr},''),char(32,9,10,11,12,13))) GLOB '{_IMAGINED_ID}'"


def _no_imagined_triggers(tables=None):
    """The version-17 triggers that refuse an imagined id in a reference column of an evidence-side table, on insert
    and on update of those columns, as {name: statement}. `tables`: another map shaped as _NO_IMAGINED (version 22's
    MCS tables, _NO_IMAGINED_MCS); _NO_IMAGINED by default."""
    out = {}
    for table, (whole, inside, lists) in (_NO_IMAGINED if tables is None else tables).items():
        tests = ([_names_imagined(f"NEW.{c}") for c in (*whole, *lists)]
                 + [f"lower(coalesce(NEW.{c},'')) GLOB '*{_IMAGINED_ID}*'" for c in inside])
        for c, keys in lists.items():
            element = " OR ".join([f"(j.type='text' AND {_names_imagined('j.value')})"]
                                  + [f"(j.type='object' AND {_names_imagined(f'json_extract(j.value,{k!r})')})"
                                     for k in (f"$.{key}" for key in keys)])
            tests.append(f"EXISTS (SELECT 1 FROM json_each(CASE WHEN json_valid(NEW.{c}) THEN NEW.{c} END) j "
                         f"WHERE {element})")
        when = " OR ".join(tests)
        columns = ", ".join((*whole, *inside, *lists))
        body = "BEGIN SELECT RAISE(ABORT,'an imagined record is never evidence'); END"
        out[f"{table}_no_imagined_i"] = (f"CREATE TRIGGER IF NOT EXISTS {table}_no_imagined_i BEFORE INSERT ON "
                                         f"{table} WHEN {when} {body}")
        out[f"{table}_no_imagined_u"] = (f"CREATE TRIGGER IF NOT EXISTS {table}_no_imagined_u BEFORE UPDATE OF "
                                         f"{columns} ON {table} WHEN {when} {body}")
    return out


NO_IMAGINED_TRIGGERS = _no_imagined_triggers()

# Version 20 (the artifact store, ADR-071): an artifact's id is 'artifact-' and 32 lowercase hex digits (a form the
# specification envelope accepts as a source id). No reference column of an evidence-side table may name one either:
# the same columns as _NO_IMAGINED, tested the same way (whole ids lower-cased and trimmed, causes that contain one,
# JSON id lists read with json_each). A given artifact is what the owner handed over and a made one what the system
# produced; neither is a reading, a claim or a knowledge item, and nothing on the evidence side may rest on one.
_ARTIFACT_ID = "artifact-" + "[0-9a-f]" * 32


def _names_artifact(expr):
    return f"lower(trim(coalesce({expr},''),char(32,9,10,11,12,13))) GLOB '{_ARTIFACT_ID}'"


def _no_artifact_triggers(tables=None):
    """The version-20 triggers that refuse an artifact id in a reference column of an evidence-side table (`tables`:
    as for _no_imagined_triggers)."""
    out = {}
    for table, (whole, inside, lists) in (_NO_IMAGINED if tables is None else tables).items():
        tests = ([_names_artifact(f"NEW.{c}") for c in (*whole, *lists)]
                 + [f"lower(coalesce(NEW.{c},'')) GLOB '*{_ARTIFACT_ID}*'" for c in inside])
        for c, keys in lists.items():
            element = " OR ".join([f"(j.type='text' AND {_names_artifact('j.value')})"]
                                  + [f"(j.type='object' AND {_names_artifact(f'json_extract(j.value,{k!r})')})"
                                     for k in (f"$.{key}" for key in keys)])
            tests.append(f"EXISTS (SELECT 1 FROM json_each(CASE WHEN json_valid(NEW.{c}) THEN NEW.{c} END) j "
                         f"WHERE {element})")
        when = " OR ".join(tests)
        columns = ", ".join((*whole, *inside, *lists))
        body = "BEGIN SELECT RAISE(ABORT,'an artifact is never evidence'); END"
        out[f"{table}_no_artifact_i"] = (f"CREATE TRIGGER IF NOT EXISTS {table}_no_artifact_i BEFORE INSERT ON "
                                         f"{table} WHEN {when} {body}")
        out[f"{table}_no_artifact_u"] = (f"CREATE TRIGGER IF NOT EXISTS {table}_no_artifact_u BEFORE UPDATE OF "
                                         f"{columns} ON {table} WHEN {when} {body}")
    return out


NO_ARTIFACT_TRIGGERS = _no_artifact_triggers()
# The imagined store's own triggers (version 17): a record is never rewritten (not by UPDATE, nor by an INSERT OR
# REPLACE of its id, whose implicit delete would also take its lineage and leave no tombstone), its lifetime may only
# be shortened (store.set_config applies a shorter imagined_lifetime_seconds to the records held), and its outcome
# slot is filled once. ensure_triggers brings a file of the first, unreleased build of version 17 to these and to
# NO_IMAGINED_TRIGGERS.
_STORE_TRIGGERS_17 = {
    "imagined_never_rewritten": """CREATE TRIGGER IF NOT EXISTS imagined_never_rewritten BEFORE UPDATE OF id, kind,
      payload, assumptions, uncertainty, mechanism, mechanism_version, model, question, created_at ON imagined
      BEGIN SELECT RAISE(ABORT,'an imagined record is never rewritten'); END""",
    "imagined_lifetime_only_shortened": """CREATE TRIGGER IF NOT EXISTS imagined_lifetime_only_shortened BEFORE UPDATE
      OF expires_at ON imagined WHEN NOT (NEW.expires_at <= OLD.expires_at)
      BEGIN SELECT RAISE(ABORT,'an imagined record is never rewritten'); END""",
    "imagined_never_replaced": """CREATE TRIGGER IF NOT EXISTS imagined_never_replaced BEFORE INSERT ON imagined
      WHEN EXISTS (SELECT 1 FROM imagined WHERE id=NEW.id)
      BEGIN SELECT RAISE(ABORT,'an imagined record is never rewritten'); END""",
    "imagined_outcome_once": """CREATE TRIGGER IF NOT EXISTS imagined_outcome_once BEFORE UPDATE OF outcome,
      observed_at ON imagined WHEN OLD.outcome IS NOT NULL
      BEGIN SELECT RAISE(ABORT,'an imagined record is compared with what was observed once'); END""",
    "imagined_refs_never_rewritten": """CREATE TRIGGER IF NOT EXISTS imagined_refs_never_rewritten BEFORE UPDATE ON
      imagined_refs BEGIN SELECT RAISE(ABORT,'an imagined record is never rewritten'); END""",
    "imagined_refs_never_replaced": """CREATE TRIGGER IF NOT EXISTS imagined_refs_never_replaced BEFORE INSERT ON
      imagined_refs WHEN EXISTS (SELECT 1 FROM imagined_refs WHERE record_id=NEW.record_id
        AND ref_kind=NEW.ref_kind AND ref_id=NEW.ref_id)
      BEGIN SELECT RAISE(ABORT,'an imagined record is never rewritten'); END""",
}
_TRIGGERS_17 = _STORE_TRIGGERS_17 | NO_IMAGINED_TRIGGERS
# Version 18 was amended while unreleased (review1 S7): its first build let a row of the improvement ledger be
# deleted, and deleting the owner's 'revert' row switched strategy selection back on. ensure_triggers adds this
# trigger to a file migrated by that build.
_TRIGGERS_18 = {
    "improvement_ledger_no_delete": """CREATE TRIGGER IF NOT EXISTS improvement_ledger_no_delete BEFORE DELETE ON
      improvement_ledger BEGIN SELECT RAISE(ABORT,'the improvement ledger is append-only'); END""",
}
_INDEX_17 = "CREATE INDEX IF NOT EXISTS imagined_forgotten_age ON imagined_forgotten(forgotten_at)"
# The reference triggers of the first build of 17 that the current build no longer has (by name: a trigger of that
# name pattern a later migration adds is never dropped).
_RETIRED_17 = ("web_metrics_no_imagined_i", "web_metrics_no_imagined_u")
# An outcome today's imagined.observe() could not have written (review0b N3): text, a list or a nested object in what
# was observed, a key that is not one of the record's payload keys, or evidence that is not among its references.
# The first build wrote such outcomes; every record holding one goes with the one-time repair (ensure_triggers).
_OUTCOME_UNSUPPORTED = """outcome IS NOT NULL AND (
    EXISTS (SELECT 1 FROM json_tree(imagined.outcome, '$.observed') t WHERE t.type IN ('text', 'array')
      OR (t.type = 'object' AND t.fullkey != '$.observed')
      OR (t.fullkey != '$.observed' AND NOT EXISTS (SELECT 1 FROM json_each(imagined.payload) p WHERE p.key = t.key)))
    OR EXISTS (SELECT 1 FROM json_each(imagined.outcome, '$.evidence') e WHERE NOT EXISTS (
      SELECT 1 FROM imagined_refs r WHERE r.record_id = imagined.id AND r.ref_kind = json_extract(e.value, '$[0]')
        AND r.ref_id = CAST(json_extract(e.value, '$[1]') AS TEXT))))"""

# Version 22 (MCS Wave 1, docs/mcs/ARCHITECTURE.md 3.1): the first MCS migration. Before it runs on an individual
# that holds evidence, store.open_existing takes a checkpoint of the file at version 21 (ARCHITECTURE 14).
MCS_FIRST_VERSION = 22
# The fixed words of mcs/contracts.py the database holds the MCS tables to (written out: no product module but the
# named hooks imports neuroscifi.mcs; tests/mcs/test_schema.py proves these are the contracts' words). A closed list the
# architecture fixes is a CHECK; a list a later wave may extend (stored families, target and reference kinds) is a
# trigger, which a later migration can replace (a CHECK cannot be changed without rebuilding the table).
_MCS_PREDICTION_ID = "mpr_" + "[0-9a-f]" * 32                           # contracts.PREDICTION_ID_PREFIX, _HEX
_MCS_FAMILIES = ("'reading.next','change.alarm','epoch.match','knowledge.review','graph.heldout','resource.breach',"
                 "'retest.still_holds','hypothesis'")                     # contracts.FAMILIES
_MCS_STORED = "'change.alarm','epoch.match'"                              # contracts.STORED_FAMILIES
_MCS_SOURCES = "'owner','later_reading','heldout_data','host_measurement','own_pipeline'"   # OUTCOME_SOURCES
_MCS_STATUSES = "'open','settled','void','expired'"                       # contracts.PREDICTION_STATUSES
_MCS_TARGETS = "'question'"                                               # contracts.TARGET_KINDS
_MCS_OWNERS = "'prediction'"                                              # contracts.REF_OWNER_KINDS
_MCS_PREDICTORS = "'beliefs.detect_change','beliefs.match_epochs'"        # contracts.PREDICTORS
_MCS_VERSIONS = "'v1'"                                                    # contracts.PREDICTOR_VERSIONS
_MCS_RULES = "'owner_answer'"                                             # contracts.SETTLEMENT_RULES
_MCS_KEYS = "'p','llr','value'"                                           # contracts.JSON_KEYS
_MCS_WORDS = ""                                                           # contracts.JSON_WORDS (none)
_MCS_JSON_MAX = 4096        # bytes of one JSON value of an MCS record


def _mcs_word(column):
    """SQL: `column` is a fixed word: 1 to 64 of a-z, 0-9, '_', '.' and '-'."""
    return f"length({column}) BETWEEN 1 AND 64 AND {column} NOT GLOB '*[^a-z0-9_.-]*'"


def _mcs_digest(column):
    """SQL: `column` is a lineage.digest (16 lowercase hex)."""
    return f"length({column}) = 16 AND {column} NOT GLOB '*[^0-9a-f]*'"


def _mcs_count(column):
    """SQL: `column` is the decimal text of a positive id SQLite can hold (a question's id, a reading's seq)."""
    return f"{column} GLOB '[1-9]*' AND {column} NOT GLOB '*[^0-9]*' AND length({column}) <= 19"


def _mcs_json(column):
    """SQL: `column` is one JSON object of at most _MCS_JSON_MAX bytes (what it may hold: _mcs_free_text)."""
    return (f"typeof({column}) = 'text' AND json_valid({column}) AND json_type({column}) = 'object' "
            f"AND length(CAST({column} AS BLOB)) <= {_MCS_JSON_MAX}")


def _mcs_free_text(expr):
    """SQL: the JSON value `expr` holds something other than numbers, booleans and the contracts' words in objects and
    lists three levels deep at most: a key that is not one of JSON_KEYS, a string that is not one of JSON_WORDS, a
    null, or a deeper value. Read with json_tree, so an escape (\\u0041) is read as what it stands for."""
    return (f"EXISTS (SELECT 1 FROM json_tree(CASE WHEN json_valid({expr}) THEN {expr} END) t WHERE t.type = 'null' "
            f"OR (t.type = 'text' AND t.atom NOT IN ({_MCS_WORDS})) "
            f"OR (typeof(t.key) = 'text' AND t.key NOT IN ({_MCS_KEYS})) "
            "OR length(t.fullkey) - length(replace(replace(t.fullkey, '.', ''), '[', '')) > 3)")


_MCS_FREE = "BEGIN SELECT RAISE(ABORT,'an MCS record holds numbers, booleans and fixed words only'); END"
_TRIGGERS_22 = {
    # what is issued is never rewritten (not by UPDATE, nor by an INSERT OR REPLACE of the id)
    "mcs_predictions_never_replaced": """CREATE TRIGGER IF NOT EXISTS mcs_predictions_never_replaced BEFORE INSERT
      ON mcs_predictions WHEN EXISTS (SELECT 1 FROM mcs_predictions WHERE id=NEW.id)
      BEGIN SELECT RAISE(ABORT,'an MCS prediction is never rewritten'); END""",
    "mcs_predictions_issued_never_rewritten": """CREATE TRIGGER IF NOT EXISTS mcs_predictions_issued_never_rewritten
      BEFORE UPDATE OF id, family, target_kind, target_ref, scope_digest, epoch_digest, issued_at, issued_state_version,
      due_at, distribution, mechanism, mechanism_version, settlement_rule ON mcs_predictions
      BEGIN SELECT RAISE(ABORT,'an MCS prediction is never rewritten'); END""",
    # the outcome is filled once: an open prediction is settled, voided or expired, and then never changes again
    "mcs_predictions_outcome_once": """CREATE TRIGGER IF NOT EXISTS mcs_predictions_outcome_once BEFORE UPDATE OF
      outcome, outcome_source, settled_at, status ON mcs_predictions WHEN OLD.status != 'open'
      BEGIN SELECT RAISE(ABORT,'an MCS prediction is settled once'); END""",
    "mcs_predictions_fixed_words": f"""CREATE TRIGGER IF NOT EXISTS mcs_predictions_fixed_words BEFORE INSERT ON
      mcs_predictions WHEN NOT (NEW.family IN ({_MCS_STORED}) AND NEW.target_kind IN ({_MCS_TARGETS})
        AND {_mcs_count('NEW.target_ref')} AND NEW.mechanism IN ({_MCS_PREDICTORS})
        AND NEW.mechanism_version IN ({_MCS_VERSIONS}) AND NEW.settlement_rule IN ({_MCS_RULES}))
      BEGIN SELECT RAISE(ABORT,'an MCS prediction names a stored family, an owner question and the fixed words');
      END""",
    "mcs_predictions_bounded_json_i": f"""CREATE TRIGGER IF NOT EXISTS mcs_predictions_bounded_json_i BEFORE INSERT
      ON mcs_predictions WHEN {_mcs_free_text('NEW.distribution')} OR {_mcs_free_text('NEW.outcome')} {_MCS_FREE}""",
    "mcs_predictions_bounded_json_u": f"""CREATE TRIGGER IF NOT EXISTS mcs_predictions_bounded_json_u BEFORE UPDATE
      OF outcome ON mcs_predictions WHEN {_mcs_free_text('NEW.outcome')} {_MCS_FREE}""",
    "mcs_refs_fixed_words": f"""CREATE TRIGGER IF NOT EXISTS mcs_refs_fixed_words BEFORE INSERT ON mcs_refs
      WHEN NOT (NEW.owner_kind IN ({_MCS_OWNERS}) AND ((NEW.ref_kind = 'epoch' AND {_mcs_digest('NEW.ref_id')})
        OR (NEW.ref_kind IN ('question','reading') AND {_mcs_count('NEW.ref_id')})))
      BEGIN SELECT RAISE(ABORT,'an MCS reference names an epoch digest, a question or a reading'); END""",
    # a row names only what is held when it is written: a forget finds the rows resting on what it removes, so a row
    # resting on something already gone would never be found (lineage.readings_forgotten)
    # (a reference of the wrong shape is mcs_*_fixed_words' to refuse)
    "mcs_predictions_name_a_held_question": f"""CREATE TRIGGER IF NOT EXISTS mcs_predictions_name_a_held_question
      BEFORE INSERT ON mcs_predictions WHEN NEW.target_kind = 'question' AND {_mcs_count('NEW.target_ref')}
        AND NOT EXISTS (SELECT 1 FROM pending WHERE id=CAST(NEW.target_ref AS INTEGER))
      BEGIN SELECT RAISE(ABORT,'an MCS record names what this individual holds'); END""",
    "mcs_refs_name_what_is_held": f"""CREATE TRIGGER IF NOT EXISTS mcs_refs_name_what_is_held BEFORE INSERT ON
      mcs_refs WHEN {_mcs_count('NEW.ref_id')} AND (
        (NEW.ref_kind = 'question' AND NOT EXISTS (SELECT 1 FROM pending WHERE id=CAST(NEW.ref_id AS INTEGER)))
        OR (NEW.ref_kind = 'reading' AND NOT EXISTS (SELECT 1 FROM evidence WHERE seq=CAST(NEW.ref_id AS INTEGER))
          AND NOT EXISTS (SELECT 1 FROM evidence_consolidated WHERE seq=CAST(NEW.ref_id AS INTEGER))))
      BEGIN SELECT RAISE(ABORT,'an MCS record names what this individual holds'); END""",
    "mcs_refs_name_a_held_record": """CREATE TRIGGER IF NOT EXISTS mcs_refs_name_a_held_record BEFORE INSERT ON
      mcs_refs WHEN NEW.owner_kind = 'prediction' AND NOT EXISTS (SELECT 1 FROM mcs_predictions WHERE id=NEW.owner_id)
      BEGIN SELECT RAISE(ABORT,'an MCS reference belongs to a record this individual holds'); END""",
    "mcs_refs_never_rewritten": """CREATE TRIGGER IF NOT EXISTS mcs_refs_never_rewritten BEFORE UPDATE ON mcs_refs
      BEGIN SELECT RAISE(ABORT,'an MCS reference is never rewritten'); END""",
    "mcs_refs_go_with_their_record": """CREATE TRIGGER IF NOT EXISTS mcs_refs_go_with_their_record AFTER DELETE ON
      mcs_predictions BEGIN DELETE FROM mcs_refs WHERE owner_kind='prediction' AND owner_id=OLD.id; END""",
}
# The reference columns of the MCS tables, shaped as _NO_IMAGINED (kept apart from it: version 17's statements and
# ensure_triggers read _NO_IMAGINED, and these tables exist from version 22 only).
_NO_IMAGINED_MCS = {
    "mcs_predictions": (("id", "target_ref", "mechanism", "mechanism_version", "settlement_rule"), (),
                        {"distribution": (), "outcome": ()}),
    "mcs_refs": (("owner_id", "ref_id"), (), {}),
}

# Version 23 (MCS Wave 4, docs/mcs/ARCHITECTURE.md 3.1, 3.3, 12.2; PREREGISTRATION, Correction 46): the five tables of
# M1's product path, and the shape checks the Wave 1 tables lacked. Their words are contracts.py's, written out as for
# version 22 (tests/mcs/test_schema_23.py keeps them equal); lists a later wave may extend (capabilities, adapted
# parameters, reasons, the JSON words) are in triggers. Migration 22's statements are left exactly as they were: a file
# at 22 and a new file run the same version 23, so both end with the same schema objects.
MCS_W4_VERSION = 23


def _words(words):
    return ",".join(f"'{w}'" for w in words)


_MCS4_CAPABILITIES = "'mcs.plasticity.reading_error'"                   # contracts.CAPABILITIES
_MCS4_PARAMETERS = (("beliefs.reading_error", 5, 1),)                   # contracts.ADAPTED_PARAMETERS (grid, default)
_MCS4_PROPOSAL_STATES = ("drafted", "experimenting", "supported", "unsupported", "inconclusive", "approved",
                         "rejected", "expired", "applied", "retained", "rolled_back", "withdrawn",
                         "ended")                                        # contracts.PROPOSAL_STATES
_MCS4_OPEN_STATES = ("drafted", "experimenting", "supported", "approved", "applied")    # PROPOSAL_OPEN_STATES
_MCS4_REACHED_SUPPORTED = ("supported", "approved", "applied")         # contracts.PROPOSAL_REACHED_SUPPORTED
_MCS4_TRANSITIONS = (("drafted", "experimenting"), ("experimenting", "supported"), ("experimenting", "unsupported"),
                     ("experimenting", "inconclusive"), ("supported", "approved"), ("supported", "rejected"),
                     ("supported", "expired"), ("approved", "applied"), ("approved", "experimenting"),
                     ("applied", "retained"), ("applied", "rolled_back")) + tuple(
    (state, "withdrawn") for state in _MCS4_OPEN_STATES) + tuple(
    (state, "ended") for state in _MCS4_OPEN_STATES)                     # contracts.PROPOSAL_TRANSITIONS
_MCS4_OUTCOMES = "'supported','unsupported','inconclusive'"             # contracts.PROPOSAL_OUTCOMES
_MCS4_RULE_VERSIONS = ("V1", "V2", "V3", "V4", "V5", "V6")              # contracts.PROPOSAL_RULE_VERSIONS
_MCS4_PROFILE_STATES = "'applied','rolled_back','reset'"                # contracts.PROFILE_STATES
_MCS4_DEFICIENCY_STATUSES = "'open','closed'"                           # contracts.DEFICIENCY_STATUSES
_MCS4_CRITERIA = "'score_gap'"                                          # contracts.DEFICIENCY_CRITERIA
_MCS4_CLOSE_REASONS = ("no_longer_holds", "segment_ended", "mechanism_reverted",
                       "setting_off")                                   # contracts.DEFICIENCY_CLOSE_REASONS
_MCS4_REASONS = ("no_longer_holds", "regret", "open_question")          # contracts.REASONS
_MCS4_ACTORS = ("system", "owner", "sentinel")                          # contracts.ACTORS
_MCS4_HOLD_TARGETS = "'all','capability','scope'"                       # contracts.HOLD_TARGETS
_MCS4_HOLD_BY = "'sentinel','owner'"                                    # contracts.HOLD_BY
_MCS4_HOLD_REASONS = "'reversals','change_rate','registry_integrity','owner_pause'"   # contracts.HOLD_REASONS
_MCS4_COUNT_EVENTS = ("drafted", "supported", "unsupported", "approved", "rejected", "applied", "rolled_back",
                      "retained", "withdrawn", "removed_by_forget", "removed_by_expiry")     # contracts.COUNT_EVENTS
# The bounds of a number in an MCS JSON value, by its meaning (contracts.JSON_BOUNDS): a count is a whole number below
# 2^53; a score (a forward score, a change alarm's llr) a finite real within +-1e9 nats; a time a real within
# [0, 1e10] seconds since 1970; a probability within [0, 1]; a bit 0 or 1; an index inside the largest grid. And no
# run of more than _MCS_DIGITS digits anywhere in the text, so that a number's digits cannot carry text.
_MCS_COUNT_MAX = 2 ** 53 - 1
_MCS_SCORE_MAX = 1e9
_MCS_TIME_MAX = 1e10
_MCS_DIGITS = 20
# Each JSON column's keys, with what each may hold (contracts.*_KEYS and JSON_KINDS): a kind, or the words it may be.
_W4_KINDS = {"a": "count", "b": "count", "segment_start": "count", "readings": "count", "last_a": "count",
             "last_b": "count", "state_version": "count", "to_index": "index", "forward_score": "score",
             "at": "time", "variant": _MCS4_RULE_VERSIONS, "state": _MCS4_PROPOSAL_STATES, "by": _MCS4_ACTORS,
             "reason": _MCS4_REASONS + _MCS4_CLOSE_REASONS[1:], "outcome": ("supported", "unsupported",
                                                                          "inconclusive")}
_MCS4_MEASURE_KEYS = ("a", "b", "segment_start", "to_index", "variant")           # contracts.DEFICIENCY_MEASURE_KEYS
_MCS4_BASIS_KEYS = ("a", "b", "segment_start", "forward_score", "last_a", "last_b")   # contracts.PROPOSAL_BASIS_KEYS
_MCS4_ENDED_KEYS = ("segment_start", "readings")                               # contracts.ENDED_BASIS_KEYS
_MCS4_HISTORY_KEYS = ("state", "at", "by", "reason", "state_version", "outcome")  # contracts.PROPOSAL_HISTORY_KEYS
_MCS4_HISTORY_REQUIRED = ("state", "at", "by", "state_version")                # contracts.PROPOSAL_HISTORY_REQUIRED
_MCS4_PROFILE_KEYS = ("a", "b", "segment_start")                               # contracts.PROFILE_BASIS_KEYS


def _txt(column):
    """SQL: `column` is text with no NUL byte: SQLite's length(), GLOB and JSON parser stop at the first NUL, so a
    name stored after one would pass every other shape check."""
    return f"typeof({column}) = 'text' AND instr(CAST({column} AS BLOB), x'00') = 0"


def _word4(column):
    return f"{_txt(column)} AND {_mcs_word(column)}"


def _digest4(column):
    return f"{_txt(column)} AND length(CAST({column} AS BLOB)) = 16 AND {column} NOT GLOB '*[^0-9a-f]*'"


def _id4(column, prefix):
    return (f"{_txt(column)} AND length(CAST({column} AS BLOB)) = {len(prefix) + 32} "
            f"AND {column} GLOB '{prefix}{'[0-9a-f]' * 32}'")


def _mcs4_id(prefix):
    return prefix + "[0-9a-f]" * 32


def _canonical(column, kind="object"):
    """SQL: `column` is one JSON value of that kind, stored exactly as json() writes it (no space, no comment: no
    JSON5, whatever SQLite version reads it), at most _MCS_JSON_MAX bytes, with no NUL and no long run of digits."""
    return (f"CASE WHEN {_txt(column)} AND json_valid({column}) THEN json_type({column}) = '{kind}' "
            f"AND {column} = json({column}) AND length(CAST({column} AS BLOB)) <= {_MCS_JSON_MAX} "
            f"AND {column} NOT GLOB '*{'[0-9]' * (_MCS_DIGITS + 1)}*' ELSE 0 END")


def _kind_ok(kind):
    """SQL over a json_each row t: its value is what `kind` allows."""
    numeric = "t.type IN ('integer','real')"
    return {"count": f"(t.type = 'integer' AND t.atom BETWEEN 0 AND {_MCS_COUNT_MAX})",
            "index": f"(t.type = 'integer' AND t.atom BETWEEN 0 AND {max(g for _, g, _ in _MCS4_PARAMETERS) - 1})",
            "score": f"({numeric} AND t.atom BETWEEN {-_MCS_SCORE_MAX} AND {_MCS_SCORE_MAX})",
            "time": f"({numeric} AND t.atom BETWEEN 0 AND {_MCS_TIME_MAX})",
            "probability": f"({numeric} AND t.atom BETWEEN 0 AND 1)",
            "bit": "(t.type = 'integer' AND t.atom IN (0, 1))"}.get(kind) or \
        f"(t.type = 'text' AND t.atom IN ({_words(kind)}))"


def _object_bad(expr, kinds, keys, required):
    """SQL: the JSON text `expr` is not an object holding only `keys`, each as kinds[key] allows, with every key of
    `required` (and, with none required, not empty)."""
    value = f"(CASE WHEN json_valid({expr}) AND json_type({expr}) = 'object' THEN {expr} END)"
    wrong = " OR ".join(f"(t.key = '{k}' AND NOT {_kind_ok(kinds[k])})" for k in keys)
    parts = [f"{value} IS NULL",
             f"EXISTS (SELECT 1 FROM json_each({value}) t WHERE t.key NOT IN ({_words(keys)}) OR {wrong})"]
    parts += [f"json_type({value}, '$.{k}') IS NULL" for k in required] or \
        [f"NOT EXISTS (SELECT 1 FROM json_each({value}))"]
    return "(" + " OR ".join(parts) + ")"


def _history_bad(expr, kinds=None):
    """SQL: the JSON text `expr` is not a list of history entries (_MCS4_HISTORY_KEYS; some required; `kinds`: what each
    key may hold, _W4_KINDS unless a later version's)."""
    value = f"(CASE WHEN json_valid({expr}) AND json_type({expr}) = 'array' THEN {expr} END)"
    entry = _object_bad("e.value", kinds or _W4_KINDS, _MCS4_HISTORY_KEYS, _MCS4_HISTORY_REQUIRED)
    return f"({value} IS NULL OR EXISTS (SELECT 1 FROM json_each({value}) e WHERE e.type != 'object' OR {entry}))"


def _w1_numbers_bad(expr):
    """SQL: a number in the Wave 1 JSON text `expr` (whose structure version 22's triggers check) is out of its bounds:
    a probability `p` outside [0, 1], any other number outside +-_MCS_SCORE_MAX (an infinity, 1e400, included)."""
    return (f"EXISTS (SELECT 1 FROM json_tree(CASE WHEN json_valid({expr}) THEN {expr} END) t "
            f"WHERE t.type IN ('integer','real') AND NOT (t.atom BETWEEN {-_MCS_SCORE_MAX} AND {_MCS_SCORE_MAX} "
            f"AND (t.key IS NOT 'p' OR t.atom BETWEEN 0 AND 1)))")


def _refuse(message):
    return f"BEGIN SELECT RAISE(ABORT,'{message}'); END"


def _in_force(scope, parameter):
    """SQL: the value in force of a scope's parameter: its latest profile revision's value_index (a rollback or a
    reset carries the index it returns to, 7.10, 7.11), or the parameter's default when it has none."""
    default = "CASE " + " ".join(f"WHEN {parameter} = '{n}' THEN {d}" for n, _, d in _MCS4_PARAMETERS) + " END"
    return (f"coalesce((SELECT value_index FROM mcs_profiles WHERE scope_digest={scope} AND parameter={parameter} "
            f"ORDER BY revision DESC LIMIT 1), {default})")


def _mcs4_in_grid(parameter, *columns):
    """SQL: `parameter` is an adapted parameter and every column an index of its own grid."""
    return "(" + " OR ".join(f"({parameter} = '{name}' AND " + " AND ".join(f"{c} BETWEEN 0 AND {size - 1}"
                                                                            for c in columns) + ")"
                             for name, size, _ in _MCS4_PARAMETERS) + ")"


_MCS4_FREE = "BEGIN SELECT RAISE(ABORT,'an MCS record holds the keys of its column, each within its bounds'); END"
_TRANSITION = " OR ".join(f"(OLD.state = '{a}' AND NEW.state = '{b}')" for a, b in _MCS4_TRANSITIONS)
_OPEN = _words(_MCS4_OPEN_STATES)
_BASIS_BAD = (f"CASE WHEN NEW.state = 'ended' THEN {_object_bad('NEW.basis', _W4_KINDS, _MCS4_ENDED_KEYS, _MCS4_ENDED_KEYS)} "
              f"ELSE {_object_bad('NEW.basis', _W4_KINDS, _MCS4_BASIS_KEYS, _MCS4_BASIS_KEYS)} END")
# What a proposal becomes when a reading leaves its epoch (Correction 46, B2): the row lineage.end_proposals writes.
_ENDED_SHAPE = (f"NEW.content_key IS NULL AND NEW.history = '[]' AND NEW.updated_at IS OLD.updated_at "
                f"AND NEW.basis = json_object('segment_start', json_extract(OLD.basis, '$.segment_start'), "
                f"'readings', json_extract(OLD.basis, '$.a') + json_extract(OLD.basis, '$.b')) "
                f"AND NEW.outcome IS (CASE WHEN OLD.state IN ({_words(_MCS4_REACHED_SUPPORTED)}) "
                f"THEN 'supported' END)")
_TRIGGERS_23 = {
    # ---- deficiencies: what is opened is never rewritten; it is closed once
    "mcs_deficiencies_fixed_words": f"""CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_fixed_words BEFORE INSERT ON
      mcs_deficiencies WHEN NOT (NEW.capability IN ({_MCS4_CAPABILITIES}) AND NEW.status = 'open')
      {_refuse('an MCS deficiency names a capability and opens open')}""",
    "mcs_deficiencies_never_replaced": f"""CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_never_replaced BEFORE INSERT
      ON mcs_deficiencies WHEN EXISTS (SELECT 1 FROM mcs_deficiencies WHERE id=NEW.id)
      {_refuse('an MCS record is never rewritten')}""",
    "mcs_deficiencies_one_open": f"""CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_one_open BEFORE INSERT ON
      mcs_deficiencies WHEN EXISTS (SELECT 1 FROM mcs_deficiencies WHERE capability=NEW.capability
        AND scope_digest=NEW.scope_digest AND status='open')
      {_refuse('a scope has one open MCS deficiency of a capability')}""",
    "mcs_deficiencies_never_rewritten": f"""CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_never_rewritten BEFORE
      UPDATE OF id, capability, scope_digest, epoch_digest, criterion, opened_at, opened_state_version ON
      mcs_deficiencies {_refuse('an MCS record is never rewritten')}""",
    # the measure (the scope's own counts) may follow the scope while it is open; nothing changes once it is closed
    "mcs_deficiencies_closed_once": f"""CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_closed_once BEFORE UPDATE OF
      status, closed_at, close_reason, measure ON mcs_deficiencies WHEN OLD.status != 'open'
        OR (NEW.close_reason IS NOT NULL AND NEW.close_reason NOT IN ({_words(_MCS4_CLOSE_REASONS)}))
        OR NEW.closed_at < NEW.opened_at
      {_refuse('an MCS deficiency is closed once, for a fixed reason')}""",
    "mcs_deficiencies_bounded_json_i": f"""CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_bounded_json_i BEFORE INSERT
      ON mcs_deficiencies WHEN {_object_bad('NEW.measure', _W4_KINDS, _MCS4_MEASURE_KEYS, _MCS4_MEASURE_KEYS)}
      {_MCS4_FREE}""",
    "mcs_deficiencies_bounded_json_u": f"""CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_bounded_json_u BEFORE UPDATE
      OF measure ON mcs_deficiencies WHEN
        {_object_bad('NEW.measure', _W4_KINDS, _MCS4_MEASURE_KEYS, _MCS4_MEASURE_KEYS)} {_MCS4_FREE}""",
    # ---- proposals: drafted from the value in force, moved only along 12.2, what it is about never rewritten, a
    # terminal row never changed, the history only ever appended to (but the one conversion to `ended`)
    "mcs_proposals_fixed_words": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_fixed_words BEFORE INSERT ON
      mcs_proposals WHEN NOT (NEW.capability IN ({_MCS4_CAPABILITIES})
        AND NEW.rule_version IN ({_words(_MCS4_RULE_VERSIONS)})
        AND {_mcs4_in_grid('NEW.parameter', 'NEW.from_index', 'NEW.to_index')} AND NEW.state = 'drafted'
        AND NEW.from_index = {_in_force('NEW.scope_digest', 'NEW.parameter')})
      {_refuse('an MCS proposal is drafted from the value in force of an adapted parameter, inside its grid')}""",
    "mcs_proposals_rest_on_their_deficiency": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_rest_on_their_deficiency
      BEFORE INSERT ON mcs_proposals WHEN NOT EXISTS (SELECT 1 FROM mcs_deficiencies d WHERE d.id=NEW.deficiency_id
        AND d.scope_digest=NEW.scope_digest AND d.epoch_digest=NEW.epoch_digest AND d.capability=NEW.capability
        AND d.status='open')
      {_refuse('an MCS proposal rests on an open deficiency of its scope this individual holds')}""",
    # a REPLACE would delete the row it collides with without a trigger: refused before it is tried
    "mcs_proposals_never_replaced": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_never_replaced BEFORE INSERT ON
      mcs_proposals WHEN EXISTS (SELECT 1 FROM mcs_proposals WHERE id=NEW.id)
        OR EXISTS (SELECT 1 FROM mcs_proposals WHERE content_key=NEW.content_key)
        OR EXISTS (SELECT 1 FROM mcs_proposals WHERE scope_digest=NEW.scope_digest AND parameter=NEW.parameter
          AND state IN ({_OPEN}))
      {_refuse('an MCS proposal is never rewritten, and a scope has one open proposal of a parameter')}""",
    "mcs_proposals_never_rewritten": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_never_rewritten BEFORE UPDATE OF
      id, capability, parameter, scope_digest, epoch_digest, deficiency_id, from_index, to_index, rule_version,
      created_at ON mcs_proposals {_refuse('an MCS record is never rewritten')}""",
    "mcs_proposals_content_key_kept": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_content_key_kept BEFORE UPDATE OF
      content_key ON mcs_proposals WHEN NEW.content_key IS NOT NULL AND NEW.content_key IS NOT OLD.content_key
      {_refuse('an MCS record is never rewritten')}""",
    "mcs_proposals_moved_by_the_rules": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_moved_by_the_rules BEFORE UPDATE
      OF state ON mcs_proposals WHEN OLD.state != NEW.state AND NOT ({_TRANSITION})
      {_refuse('an MCS proposal moves only as section 12.2 allows')}""",
    "mcs_proposals_terminal_kept": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_terminal_kept BEFORE UPDATE ON
      mcs_proposals WHEN OLD.state NOT IN ({_OPEN}) AND (NEW.state IS NOT OLD.state OR NEW.basis IS NOT OLD.basis
        OR NEW.history IS NOT OLD.history OR NEW.outcome IS NOT OLD.outcome OR NEW.updated_at IS NOT OLD.updated_at)
      {_refuse('a terminal MCS proposal is never changed')}""",
    "mcs_proposals_withdrawn_as_it_was": """CREATE TRIGGER IF NOT EXISTS mcs_proposals_withdrawn_as_it_was BEFORE
      UPDATE OF state, outcome ON mcs_proposals WHEN NEW.state = 'withdrawn' AND NEW.outcome IS NOT OLD.outcome
      BEGIN SELECT RAISE(ABORT,'a withdrawn MCS proposal keeps the outcome it had'); END""",
    "mcs_proposals_updated_forward": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_updated_forward BEFORE UPDATE OF
      updated_at ON mcs_proposals WHEN NEW.updated_at < OLD.updated_at
      {_refuse('an MCS proposal is never dated back')}""",
    "mcs_proposals_history_appended": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_history_appended BEFORE UPDATE OF
      history ON mcs_proposals WHEN NOT (NEW.state = 'ended' AND OLD.state != 'ended') AND NEW.history != OLD.history
        AND NOT (OLD.history = '[]' OR substr(NEW.history, 1, length(OLD.history))
          = substr(OLD.history, 1, length(OLD.history) - 1) || ',')
      {_refuse('an MCS proposal history is only ever appended to')}""",
    # a reading leaving the epoch ends the proposal (Correction 46, B1, B2): its forward state, content key and history
    # cleared, its reading count at naming kept, one bit of whether it had reached supported
    "mcs_proposals_ended_as_registered": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_ended_as_registered BEFORE
      UPDATE OF state ON mcs_proposals WHEN NEW.state = 'ended' AND OLD.state != 'ended' AND NOT ({_ENDED_SHAPE})
      {_refuse('an ended MCS proposal keeps only what Correction 46 lists')}""",
    # an applied proposal leaves `applied` for withdrawn or rolled_back only once its profile is out of force (12.2);
    # it becomes applied only once its revision is written (insert the revision, then move the proposal)
    "mcs_proposals_rolled_back_first": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_rolled_back_first BEFORE
      UPDATE OF state ON mcs_proposals WHEN OLD.state = 'applied' AND NEW.state IN ('withdrawn','rolled_back')
        AND coalesce((SELECT state FROM mcs_profiles WHERE scope_digest=OLD.scope_digest AND parameter=OLD.parameter
          ORDER BY revision DESC LIMIT 1), 'applied') = 'applied'
      {_refuse('an applied MCS proposal is rolled back first: its profile revision comes before it moves')}""",
    "mcs_proposals_applied_after_its_revision": f"""CREATE TRIGGER IF NOT EXISTS
      mcs_proposals_applied_after_its_revision BEFORE UPDATE OF state ON mcs_proposals WHEN OLD.state = 'approved'
        AND NEW.state = 'applied' AND NOT EXISTS (SELECT 1 FROM (SELECT state, proposal_id FROM mcs_profiles
          WHERE scope_digest=OLD.scope_digest AND parameter=OLD.parameter ORDER BY revision DESC LIMIT 1)
          WHERE state = 'applied' AND proposal_id = OLD.id)
      {_refuse('an MCS proposal is applied once its profile revision is written')}""",
    "mcs_proposals_bounded_json_i": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_bounded_json_i BEFORE INSERT ON
      mcs_proposals WHEN {_BASIS_BAD} OR {_history_bad('NEW.history')} {_MCS4_FREE}""",
    "mcs_proposals_bounded_json_u": f"""CREATE TRIGGER IF NOT EXISTS mcs_proposals_bounded_json_u BEFORE UPDATE OF
      basis, history, state ON mcs_proposals WHEN {_BASIS_BAD} OR {_history_bad('NEW.history')} {_MCS4_FREE}""",
    # ---- profiles: append-only; each revision the next of its scope; revision 1 an apply; an apply names the
    # approved proposal and carries its to_index; a reset returns to the default. A forget takes the history from
    # the lowest revision up (so plain SQL cannot erase a rollback and keep what came before it).
    "mcs_profiles_fixed_words": f"""CREATE TRIGGER IF NOT EXISTS mcs_profiles_fixed_words BEFORE INSERT ON
      mcs_profiles WHEN NOT ({_mcs4_in_grid('NEW.parameter', 'NEW.value_index')}
        AND NEW.revision = 1 + coalesce((SELECT max(revision) FROM mcs_profiles WHERE scope_digest=NEW.scope_digest
          AND parameter=NEW.parameter), 0)
        AND (NEW.revision > 1 OR NEW.state = 'applied')
        AND NOT EXISTS (SELECT 1 FROM mcs_profiles WHERE scope_digest=NEW.scope_digest AND parameter=NEW.parameter
          AND epoch_digest != NEW.epoch_digest)
        AND (NEW.proposal_id IS NULL OR EXISTS (SELECT 1 FROM mcs_proposals p WHERE p.id=NEW.proposal_id
          AND p.scope_digest=NEW.scope_digest AND p.parameter=NEW.parameter))
        AND (NEW.state != 'applied' OR EXISTS (SELECT 1 FROM mcs_proposals p WHERE p.id=NEW.proposal_id
          AND p.state='approved' AND p.to_index=NEW.value_index
          AND p.from_index = """ + _in_force("NEW.scope_digest", "NEW.parameter") + """))
        AND (NEW.state != 'reset' OR NEW.value_index = """ + "CASE " + " ".join(
        f"WHEN NEW.parameter = '{n}' THEN {d}" for n, _, d in _MCS4_PARAMETERS) + f""" END))
      {_refuse('an MCS profile is the next revision of an adapted parameter of its scope, inside its grid')}""",
    "mcs_profiles_append_only": f"""CREATE TRIGGER IF NOT EXISTS mcs_profiles_append_only BEFORE UPDATE ON
      mcs_profiles {_refuse('an MCS profile is append-only')}""",
    "mcs_profiles_deleted_from_the_first": f"""CREATE TRIGGER IF NOT EXISTS mcs_profiles_deleted_from_the_first
      BEFORE DELETE ON mcs_profiles WHEN EXISTS (SELECT 1 FROM mcs_profiles WHERE scope_digest=OLD.scope_digest
        AND parameter=OLD.parameter AND revision < OLD.revision)
      {_refuse('an MCS profile history goes from its first revision up, never from its last')}""",
    "mcs_profiles_bounded_json": f"""CREATE TRIGGER IF NOT EXISTS mcs_profiles_bounded_json BEFORE INSERT ON
      mcs_profiles WHEN {_object_bad('NEW.basis', _W4_KINDS, _MCS4_PROFILE_KEYS, _MCS4_PROFILE_KEYS)} {_MCS4_FREE}""",
    # ---- holds: set uncleared; only its clearing changes, once, by the owner; one on everything or on a
    # capability is never deleted (a setting, ARCHITECTURE 3.4)
    "mcs_holds_fixed_words": f"""CREATE TRIGGER IF NOT EXISTS mcs_holds_fixed_words BEFORE INSERT ON mcs_holds
      WHEN NOT ((NEW.capability IS NULL OR NEW.capability IN ({_MCS4_CAPABILITIES}))
        AND NEW.reason IN ({_MCS4_HOLD_REASONS}) AND NEW.cleared_at IS NULL)
      {_refuse('an MCS hold names a capability and a reason, and is set uncleared')}""",
    "mcs_holds_never_replaced": f"""CREATE TRIGGER IF NOT EXISTS mcs_holds_never_replaced BEFORE INSERT ON mcs_holds
      WHEN EXISTS (SELECT 1 FROM mcs_holds WHERE id=NEW.id) {_refuse('an MCS record is never rewritten')}""",
    "mcs_holds_never_rewritten": f"""CREATE TRIGGER IF NOT EXISTS mcs_holds_never_rewritten BEFORE UPDATE OF id,
      target, capability, scope_digest, at, by, reason ON mcs_holds {_refuse('an MCS hold is never rewritten')}""",
    "mcs_holds_cleared_once": f"""CREATE TRIGGER IF NOT EXISTS mcs_holds_cleared_once BEFORE UPDATE OF cleared_at,
      cleared_by ON mcs_holds WHEN OLD.cleared_at IS NOT NULL
      {_refuse('an MCS hold is cleared once, by the owner')}""",
    "mcs_holds_kept": f"""CREATE TRIGGER IF NOT EXISTS mcs_holds_kept BEFORE DELETE ON mcs_holds
      WHEN OLD.target != 'scope' {_refuse('an MCS hold on everything or on a capability is never deleted')}""",
    # ---- counts: numbers per fixed word, only ever raised, never deleted. Writers insert a missing row at 0, then
    # raise it with UPDATE (contracts.COUNT_EVENTS); an UPSERT or a REPLACE is refused, whatever it would do.
    "mcs_counts_fixed_words": f"""CREATE TRIGGER IF NOT EXISTS mcs_counts_fixed_words BEFORE INSERT ON mcs_counts
      WHEN NOT (NEW.capability IN ({_MCS4_CAPABILITIES})) {_refuse('an MCS count names a capability')}""",
    "mcs_counts_never_replaced": f"""CREATE TRIGGER IF NOT EXISTS mcs_counts_never_replaced BEFORE INSERT ON
      mcs_counts WHEN EXISTS (SELECT 1 FROM mcs_counts WHERE capability=NEW.capability AND event=NEW.event)
      {_refuse('an MCS count is inserted once when it is missing and then raised with UPDATE')}""",
    "mcs_counts_only_raised": f"""CREATE TRIGGER IF NOT EXISTS mcs_counts_only_raised BEFORE UPDATE ON mcs_counts
      WHEN NEW.capability IS NOT OLD.capability OR NEW.event IS NOT OLD.event OR NEW.n < OLD.n
      {_refuse('an MCS count is only ever raised')}""",
    "mcs_counts_kept": f"""CREATE TRIGGER IF NOT EXISTS mcs_counts_kept BEFORE DELETE ON mcs_counts
      {_refuse('an MCS count is kept')}""",
    # ---- the Wave 1 tables (version 22), whose checks a NUL byte, a BLOB, a non-canonical JSON text or an unbounded
    # number passed: every text column is text with no NUL, every JSON value canonical and bounded by its meaning
    "mcs_predictions_shape_i": f"""CREATE TRIGGER IF NOT EXISTS mcs_predictions_shape_i BEFORE INSERT ON
      mcs_predictions WHEN NOT ({' AND '.join(_txt('NEW.' + c) for c in (
          'id', 'family', 'target_kind', 'target_ref', 'mechanism', 'mechanism_version', 'settlement_rule', 'status'))}
        AND (NEW.scope_digest IS NULL OR ({_digest4('NEW.scope_digest')}))
        AND (NEW.epoch_digest IS NULL OR ({_digest4('NEW.epoch_digest')}))
        AND (NEW.outcome_source IS NULL OR ({_txt('NEW.outcome_source')}))
        AND {_canonical('NEW.distribution')} AND (NEW.outcome IS NULL OR {_canonical('NEW.outcome')}))
        OR {_w1_numbers_bad('NEW.distribution')} OR {_w1_numbers_bad('NEW.outcome')}
      {_refuse('an MCS prediction holds text without a NUL and canonical JSON within its bounds')}""",
    "mcs_predictions_shape_u": f"""CREATE TRIGGER IF NOT EXISTS mcs_predictions_shape_u BEFORE UPDATE OF outcome,
      outcome_source, status ON mcs_predictions WHEN NOT ({_txt('NEW.status')}
        AND (NEW.outcome_source IS NULL OR ({_txt('NEW.outcome_source')}))
        AND (NEW.outcome IS NULL OR {_canonical('NEW.outcome')}))
        OR {_w1_numbers_bad('NEW.outcome')}
      {_refuse('an MCS prediction holds text without a NUL and canonical JSON within its bounds')}""",
    "mcs_refs_shape": f"""CREATE TRIGGER IF NOT EXISTS mcs_refs_shape BEFORE INSERT ON mcs_refs WHEN NOT (
        {' AND '.join(_txt('NEW.' + c) for c in ('owner_kind', 'owner_id', 'ref_kind', 'ref_id'))})
      {_refuse('an MCS reference holds text without a NUL')}""",
}
# The reference columns of the Wave 4 tables, shaped as _NO_IMAGINED (apart from _NO_IMAGINED_MCS: version 22's
# statements read that one).
_NO_IMAGINED_MCS_23 = {
    "mcs_deficiencies": (("id", "capability", "criterion", "close_reason"), (), {"measure": ()}),
    "mcs_proposals": (("id", "content_key", "capability", "parameter", "deficiency_id", "rule_version"), (),
                      {"basis": (), "history": ()}),
    "mcs_profiles": (("parameter", "proposal_id"), (), {"basis": ()}),
    "mcs_holds": (("id", "capability", "reason"), (), {}),
    "mcs_counts": (("capability",), (), {}),
}


# Version 24 (MCS Wave 4, lane 4-C1; PREREGISTRATION Correction 48): who wrote a profile revision (`mcs_profiles.by`),
# the owner's reasons for rejecting a proposal (a history entry's `reason`), and a deficiency closed because no grid
# value remains whose projection is not excluded (`no_candidate`). Version 23's statements are left as they were: the
# triggers holding those word lists are dropped and created again here with the new words (contracts.py's, written out;
# tests/mcs/test_schema_24.py keeps them equal), so a new file and one at 21, 22 or 23 end with the same schema.
MCS_BY_VERSION = 24
_MCS5_PROFILE_BY = ("owner", "sentinel", "lifecycle")                       # contracts.PROFILE_BY
_MCS5_REJECT_REASONS = ("not_now", "wrong_value", "do_not_change_this", "other")   # contracts.REJECT_REASONS
_MCS5_CLOSE_REASONS = _MCS4_CLOSE_REASONS + ("no_candidate",)               # contracts.DEFICIENCY_CLOSE_REASONS
_W5_KINDS = _W4_KINDS | {"reason": _W4_KINDS["reason"] + _MCS5_REJECT_REASONS}   # contracts.JSON_KINDS


def _recreated(name, old, new):
    """Version 23's trigger `name` with `old` replaced by `new`, created again (its statement is otherwise version
    23's, word for word)."""
    statement = _TRIGGERS_23[name]
    assert statement.count(old) == 1, name
    return f"DROP TRIGGER IF EXISTS {name};\n" + statement.replace(old, new)


_TRIGGERS_24 = {
    "mcs_deficiencies_closed_once": _recreated("mcs_deficiencies_closed_once", _words(_MCS4_CLOSE_REASONS),
                                               _words(_MCS5_CLOSE_REASONS)),
    "mcs_proposals_bounded_json_i": _recreated("mcs_proposals_bounded_json_i", _history_bad("NEW.history"),
                                               _history_bad("NEW.history", _W5_KINDS)),
    "mcs_proposals_bounded_json_u": _recreated("mcs_proposals_bounded_json_u", _history_bad("NEW.history"),
                                               _history_bad("NEW.history", _W5_KINDS)),
    # a new revision says who wrote it; the column's CHECK holds the word (no NUL, a fixed word)
    "mcs_profiles_by_given": f"""CREATE TRIGGER IF NOT EXISTS mcs_profiles_by_given BEFORE INSERT ON mcs_profiles
      WHEN NEW.by IS NULL {_refuse('an MCS profile revision says who wrote it: owner, sentinel or lifecycle')}""",
}

# Version 25 (MCS Wave 4, lane 4-C fixes; PREREGISTRATION Correction 48): a proposal's basis may say whether the last
# pass of its forward test was clear (`paused`, a bit: ARCHITECTURE 7.6), where the lifecycle had stored the largest
# count in last_a and last_b; the uncleared holds get an index of their own, so the lookup of homeostasis.holds reads
# them alone, however many holds were cleared; an approved proposal may expire; a deficiency may close `rolled_back`;
# a profile revision may be written by `integrity`. The triggers holding those lists are dropped and created again
# with the new words (contracts.py's, written out; tests/mcs/test_schema_25.py keeps them equal). From this version
# every Wave 4 JSON column (a deficiency's measure, a proposal's basis and each history entry, a profile's basis)
# also refuses a key written twice (json_each reads both, and a reader keeps one of them) and the integer -0 (a second
# spelling of 0): their bounded_json triggers are created again with that term. The words of mcs_profiles.by were a column CHECK (version 24), which SQLite
# cannot change in place: the table is built again, its rows copied with their rowids, its CHECK now the shape of a
# word and the words in mcs_profiles_by_given, so a later word is a trigger change. No row's content changes: a basis
# without `paused` stays valid and reads as 0.
MCS_PAUSED_VERSION = 25
_MCS6_BASIS_OPTIONAL = ("paused",)                                          # contracts.PROPOSAL_BASIS_OPTIONAL_KEYS
_W6_KINDS = _W5_KINDS | {"paused": "bit"}                                   # contracts.JSON_KINDS
_MCS6_TRANSITIONS = _MCS4_TRANSITIONS + (("approved", "expired"),)          # contracts.PROPOSAL_TRANSITIONS
_MCS6_CLOSE_REASONS = _MCS5_CLOSE_REASONS + ("rolled_back",)                # contracts.DEFICIENCY_CLOSE_REASONS
_MCS6_PROFILE_BY = _MCS5_PROFILE_BY + ("integrity",)                        # contracts.PROFILE_BY


def _twice(value):
    """SQL: the JSON object `value` (an expression that is NULL or valid JSON) has a key written twice: json_each reads
    both, and a reader keeps one of them."""
    return f"(SELECT count(*) FROM json_each({value})) != (SELECT count(DISTINCT key) FROM json_each({value}))"


def _minus_zero(expr):
    """SQL: the JSON text `expr` holds the integer -0 as a value (a second spelling of 0; a real -0.0 is not it)."""
    return f"{expr} GLOB '*:-0[,}}]*'"


def _object_bad_25(expr, kinds, keys, required):
    """_object_bad, and from version 25 no key written twice and no -0."""
    return (f"({_object_bad(expr, kinds, keys, required)} OR "
            f"{_twice(f'(CASE WHEN json_valid({expr}) THEN {expr} END)')} OR {_minus_zero(expr)})")


def _history_bad_25(expr):
    """_history_bad with version 24's words, and from version 25 no entry with a key written twice and no -0."""
    value = f"(CASE WHEN json_valid({expr}) AND json_type({expr}) = 'array' THEN {expr} END)"
    return (f"({_history_bad(expr, _W5_KINDS)} OR EXISTS (SELECT 1 FROM json_each({value}) e WHERE e.type = 'object' "
            f"AND {_twice('e.value')}) OR {_minus_zero(expr)})")


_BASIS_BAD_25 = (f"(CASE WHEN NEW.state = 'ended' THEN {_object_bad('NEW.basis', _W4_KINDS, _MCS4_ENDED_KEYS, _MCS4_ENDED_KEYS)} "
                 f"ELSE {_object_bad('NEW.basis', _W6_KINDS, _MCS4_BASIS_KEYS + _MCS6_BASIS_OPTIONAL, _MCS4_BASIS_KEYS)} "
                 f"END OR {_twice('(CASE WHEN json_valid(NEW.basis) THEN NEW.basis END)')} OR {_minus_zero('NEW.basis')})")
_MEASURE_BAD = _object_bad("NEW.measure", _W4_KINDS, _MCS4_MEASURE_KEYS, _MCS4_MEASURE_KEYS)
_PROFILE_BASIS_BAD = _object_bad("NEW.basis", _W4_KINDS, _MCS4_PROFILE_KEYS, _MCS4_PROFILE_KEYS)


def _recreated_24(name, old, new):
    """Version 24's statement of trigger `name` (a DROP, then the CREATE) with `old` replaced by `new`."""
    statement = _TRIGGERS_24[name]
    assert statement.count(old) == 1, name
    return statement.replace(old, new)


assert all(_TRIGGERS_24[n].count(_history_bad("NEW.history", _W5_KINDS)) == 1
           for n in ("mcs_proposals_bounded_json_i", "mcs_proposals_bounded_json_u"))
_TRIGGERS_25 = {name: _recreated_24(name, _BASIS_BAD, _BASIS_BAD_25).replace(
    _history_bad("NEW.history", _W5_KINDS), _history_bad_25("NEW.history"))
                for name in ("mcs_proposals_bounded_json_i", "mcs_proposals_bounded_json_u")} | {
    name: _recreated(name, _MEASURE_BAD, _object_bad_25("NEW.measure", _W4_KINDS, _MCS4_MEASURE_KEYS,
                                                        _MCS4_MEASURE_KEYS))
    for name in ("mcs_deficiencies_bounded_json_i", "mcs_deficiencies_bounded_json_u")} | {
    "mcs_proposals_moved_by_the_rules": _recreated("mcs_proposals_moved_by_the_rules", _TRANSITION, " OR ".join(
        f"(OLD.state = '{a}' AND NEW.state = '{b}')" for a, b in _MCS6_TRANSITIONS)),
    "mcs_deficiencies_closed_once": _recreated_24("mcs_deficiencies_closed_once", _words(_MCS5_CLOSE_REASONS),
                                                  _words(_MCS6_CLOSE_REASONS)),
}
# homeostasis.holds: WHERE cleared_at IS NULL AND (...) ORDER BY at, id reads this index in its order, no sort
_INDEX_25 = "CREATE INDEX IF NOT EXISTS mcs_holds_uncleared ON mcs_holds(at, id) WHERE cleared_at IS NULL"
# mcs_profiles built again: version 23's table and version 24's column `by`, whose CHECK is now a word's shape; its
# indexes and triggers are version 23's and 24's statements, but mcs_profiles_by_given, which now holds the words.
_PROFILE_COLUMNS = ("scope_digest", "epoch_digest", "parameter", "revision", "value_index", "state", "proposal_id",
                    "applied_at", "applied_state_version", "basis", "by")
_PROFILES_25 = """CREATE TABLE IF NOT EXISTS mcs_profiles(
      scope_digest TEXT NOT NULL CHECK(""" + _digest4("scope_digest") + """),
      epoch_digest TEXT NOT NULL CHECK(""" + _digest4("epoch_digest") + """),
      parameter TEXT NOT NULL CHECK(""" + _word4("parameter") + """),
      revision INTEGER NOT NULL CHECK(typeof(revision)='integer' AND revision >= 1),
      value_index INTEGER NOT NULL CHECK(typeof(value_index) = 'integer' AND value_index >= 0),
      state TEXT NOT NULL CHECK(""" + _txt("state") + """ AND state IN (""" + _MCS4_PROFILE_STATES + """)),
      proposal_id TEXT CHECK(proposal_id IS NULL OR (""" + _id4("proposal_id", "mp_") + """)),
      applied_at REAL NOT NULL CHECK(typeof(applied_at) IN ('real','integer')),
      applied_state_version INTEGER NOT NULL CHECK(typeof(applied_state_version)='integer'
        AND applied_state_version >= 0),
      basis TEXT NOT NULL CHECK(""" + _canonical("basis") + """),
      by TEXT CHECK(by IS NULL OR (""" + _word4("by") + """)),            -- its words: mcs_profiles_by_given
      CHECK(parameter != 'beliefs.reading_error' OR value_index <= 4),     -- the grid of registry.PARAMETERS
      CHECK(revision > 1 OR state = 'applied'),
      PRIMARY KEY(scope_digest, parameter, revision))"""
_PROFILE_INDEXES_25 = ("CREATE INDEX IF NOT EXISTS mcs_profiles_epoch ON mcs_profiles(epoch_digest)",
                       "CREATE INDEX IF NOT EXISTS mcs_profiles_proposal ON mcs_profiles(proposal_id) "
                       "WHERE proposal_id IS NOT NULL")
_PROFILE_TRIGGERS_25 = [_TRIGGERS_23[n] for n in ("mcs_profiles_fixed_words", "mcs_profiles_append_only",
                                                  "mcs_profiles_deleted_from_the_first")]
assert _TRIGGERS_23["mcs_profiles_bounded_json"].count(_PROFILE_BASIS_BAD) == 1
_PROFILE_TRIGGERS_25 += [_TRIGGERS_23["mcs_profiles_bounded_json"].replace(       # 23's, but no key twice and no -0
    _PROFILE_BASIS_BAD, _object_bad_25("NEW.basis", _W4_KINDS, _MCS4_PROFILE_KEYS, _MCS4_PROFILE_KEYS))]
_PROFILE_TRIGGERS_25 += [f"""CREATE TRIGGER IF NOT EXISTS mcs_profiles_by_given BEFORE INSERT ON mcs_profiles
      WHEN NEW.by IS NULL OR NEW.by NOT IN ({_words(_MCS6_PROFILE_BY)})
      {_refuse('an MCS profile revision says who wrote it: owner, sentinel, lifecycle or integrity')}"""]
_PROFILE_TRIGGERS_25 += [*_no_imagined_triggers({"mcs_profiles": _NO_IMAGINED_MCS_23["mcs_profiles"]}).values(),
                         *_no_artifact_triggers({"mcs_profiles": _NO_IMAGINED_MCS_23["mcs_profiles"]}).values()]
_REBUILD_25 = (
    "DROP TABLE IF EXISTS temp.mcs_profiles_25;\n"
    "CREATE TEMP TABLE mcs_profiles_25 AS SELECT rowid AS kept_rowid, * FROM main.mcs_profiles;\n"
    "DROP TABLE main.mcs_profiles;\n" + _PROFILES_25 + ";\n"
    f"INSERT INTO main.mcs_profiles(rowid, {', '.join(_PROFILE_COLUMNS)}) SELECT kept_rowid, "
    f"{', '.join(_PROFILE_COLUMNS)} FROM temp.mcs_profiles_25 ORDER BY kept_rowid;\n"
    "DROP TABLE temp.mcs_profiles_25;\n" + ";\n".join((*_PROFILE_INDEXES_25, *_PROFILE_TRIGGERS_25)) + ";\n")

# Version 26 (MCS Wave 4; PREREGISTRATION Correction 48, the critic's rulings Q1 and Q10): a proposal's basis may hold
# the outcome its forward test reached at the pass where F first crossed a bound (`due`: supported or unsupported) and
# F at that pass (`due_f`), while the outcome waits to be written (a hold, or the owner's attention full: the proposal
# is still `experimenting` then). Both or neither; only while `experimenting`; `due_f` on the side of 0 its word says
# (the bounds themselves are plasticity's: ln 5 + beta is far from 0); once set, never changed while it stays
# experimenting, removed only by the move that leaves it, and the outcome that move writes is never the other word
# (mcs_proposals_due_kept). A deficiency may close `applied`, and only while a proposal resting on it is approved or
# applied with its `applied` revision the one in force (the apply's transaction: mcs_deficiencies_closed_applied).
# Hardening: an INSERT OR REPLACE naming the rowid of a row it would delete is refused on every MCS table (a REPLACE
# deletes without a trigger); the Wave 1 JSON values (a prediction's distribution and outcome) refuse a key written
# twice and the integer -0, as the Wave 4 ones do from 25. The triggers are dropped and created again; no table is
# rebuilt and no row changes (every check is BEFORE INSERT or BEFORE UPDATE of the new value only).
MCS_DUE_VERSION = 26
MCS_LAST_VERSION = 26       # the last MCS migration: store takes its safety copy before any of them (ARCHITECTURE 14)
_MCS7_DUE = ("supported", "unsupported")                                    # contracts.DUE_OUTCOMES
_MCS7_BASIS_OPTIONAL = _MCS6_BASIS_OPTIONAL + ("due", "due_f")              # contracts.PROPOSAL_BASIS_OPTIONAL_KEYS
_W7_KINDS = _W6_KINDS | {"due": _MCS7_DUE, "due_f": "score"}                # contracts.JSON_KINDS
_MCS7_CLOSE_REASONS = _MCS6_CLOSE_REASONS + ("applied",)                    # contracts.DEFICIENCY_CLOSE_REASONS


def _key(expr, key, how="json_extract"):
    """SQL: json_extract (or json_type) of `key` in the JSON text `expr`, NULL when it is not a JSON object."""
    return f"{how}(CASE WHEN json_valid({expr}) AND json_type({expr}) = 'object' THEN {expr} END, '$.{key}')"


def _due_bad(expr, state):
    """SQL: the basis `expr` of a proposal in `state` holds `due` without `due_f` or the other way round, or holds them
    outside `experimenting`, or with due_f not on the side of 0 its word says."""
    due, f = _key(expr, "due"), _key(expr, "due_f")
    return (f"(({_key(expr, 'due', 'json_type')} IS NULL) != ({_key(expr, 'due_f', 'json_type')} IS NULL) "
            f"OR ({_key(expr, 'due', 'json_type')} IS NOT NULL AND ({state} IS NOT 'experimenting' "
            f"OR NOT (({due} = 'supported' AND {f} > 0) OR ({due} = 'unsupported' AND {f} < 0)))))")


def _rowid_taken(table):
    """SQL, in a BEFORE INSERT trigger: the insert names a rowid (an automatic one reads -1) that a row of `table`
    holds, or one below 1, which no writer names: an INSERT OR REPLACE would delete that row without a trigger."""
    return f"(NEW.rowid != -1 AND (NEW.rowid < 1 OR EXISTS (SELECT 1 FROM {table} WHERE rowid=NEW.rowid)))"


def _w1_twice(expr):
    """SQL: an object in the Wave 1 JSON text `expr` has a key written twice (json_tree reads both)."""
    return (f"EXISTS (SELECT 1 FROM json_tree(CASE WHEN json_valid({expr}) THEN {expr} END) t "
            f"WHERE typeof(t.key) = 'text' GROUP BY t.parent, t.key HAVING count(*) > 1)")


def _w1_minus_zero(expr):
    """SQL: the Wave 1 JSON text `expr` holds the integer -0 as a value or in a list (it holds no string)."""
    return f"{expr} GLOB '*[:,[]-0[],}}]*'"


def _again(name, statement, old, new):
    """`statement` (trigger `name`, as an earlier version created it) dropped and created again with `old` replaced by
    `new`."""
    statement = statement.split(";\n", 1)[1] if statement.startswith("DROP TRIGGER") else statement
    assert statement.count(old) == 1, name
    return f"DROP TRIGGER IF EXISTS {name};\n" + statement.replace(old, new)


_BASIS_OBJECT_25 = _object_bad("NEW.basis", _W6_KINDS, _MCS4_BASIS_KEYS + _MCS6_BASIS_OPTIONAL, _MCS4_BASIS_KEYS)
_BASIS_BAD_26 = ("(" + _BASIS_BAD_25.replace(_BASIS_OBJECT_25, _object_bad(
    "NEW.basis", _W7_KINDS, _MCS4_BASIS_KEYS + _MCS7_BASIS_OPTIONAL, _MCS4_BASIS_KEYS)) +
    f" OR {_due_bad('NEW.basis', 'NEW.state')})")
assert _BASIS_BAD_25.count(_BASIS_OBJECT_25) == 1
_W1_OUTCOME = _w1_numbers_bad("NEW.outcome")
_W1_DISTRIBUTION = _w1_numbers_bad("NEW.distribution")
_OLD_DUE = _key("OLD.basis", "due")
_TRIGGERS_26 = {
    name: _again(name, _TRIGGERS_25[name], _BASIS_BAD_25, _BASIS_BAD_26)
    for name in ("mcs_proposals_bounded_json_i", "mcs_proposals_bounded_json_u")} | {
    "mcs_deficiencies_closed_once": _again("mcs_deficiencies_closed_once", _TRIGGERS_25["mcs_deficiencies_closed_once"],
                                           _words(_MCS6_CLOSE_REASONS), _words(_MCS7_CLOSE_REASONS)),
    # Q1: a decided test is never re-decided. While `due` is set (only in experimenting), it and due_f stay as they
    # are; the move that leaves experimenting removes them (_due_bad), and writes no outcome but the decided one
    "mcs_proposals_due_kept": f"""DROP TRIGGER IF EXISTS mcs_proposals_due_kept;
    CREATE TRIGGER IF NOT EXISTS mcs_proposals_due_kept BEFORE UPDATE OF basis, state ON mcs_proposals
      WHEN {_key('OLD.basis', 'due', 'json_type')} IS NOT NULL AND (
        (NEW.state = OLD.state AND ({_key('NEW.basis', 'due')} IS NOT {_OLD_DUE}
          OR {_key('NEW.basis', 'due_f')} IS NOT {_key('OLD.basis', 'due_f')}))
        OR (NEW.state IN ('supported','unsupported') AND NEW.state IS NOT {_OLD_DUE})
        OR (NEW.state = 'inconclusive' AND {_OLD_DUE} = 'unsupported'))
      {_refuse('a decided MCS forward test is never decided again: its due outcome is kept until it is written')}""",
    # Q10: closed `applied` only at the apply: a proposal resting on it is approved or applied, and the revision in
    # force of its scope is the `applied` one naming it (written first, in the apply's transaction)
    "mcs_deficiencies_closed_applied": f"""DROP TRIGGER IF EXISTS mcs_deficiencies_closed_applied;
    CREATE TRIGGER IF NOT EXISTS mcs_deficiencies_closed_applied BEFORE UPDATE OF status, close_reason ON
      mcs_deficiencies WHEN NEW.close_reason = 'applied' AND OLD.status = 'open' AND NOT EXISTS (
        SELECT 1 FROM mcs_proposals p WHERE p.deficiency_id = OLD.id AND p.state IN ('approved','applied')
          AND (SELECT state || ':' || coalesce(proposal_id, '') FROM mcs_profiles WHERE scope_digest=p.scope_digest
            AND parameter=p.parameter ORDER BY revision DESC LIMIT 1) = 'applied:' || p.id)
      {_refuse('an MCS deficiency closes applied only at the apply of a proposal resting on it')}""",
    # no REPLACE over another row's rowid, on any MCS table
    "mcs_predictions_never_replaced": _again("mcs_predictions_never_replaced",
                                             _TRIGGERS_22["mcs_predictions_never_replaced"], "WHERE id=NEW.id)",
                                             f"WHERE id=NEW.id) OR {_rowid_taken('mcs_predictions')}"),
    "mcs_deficiencies_never_replaced": _again("mcs_deficiencies_never_replaced",
                                              _TRIGGERS_23["mcs_deficiencies_never_replaced"], "WHERE id=NEW.id)",
                                              f"WHERE id=NEW.id) OR {_rowid_taken('mcs_deficiencies')}"),
    "mcs_proposals_never_replaced": _again("mcs_proposals_never_replaced",
                                           _TRIGGERS_23["mcs_proposals_never_replaced"], "WHERE id=NEW.id)",
                                           f"WHERE id=NEW.id) OR {_rowid_taken('mcs_proposals')}"),
    "mcs_holds_never_replaced": _again("mcs_holds_never_replaced", _TRIGGERS_23["mcs_holds_never_replaced"],
                                       "WHERE id=NEW.id)", f"WHERE id=NEW.id) OR {_rowid_taken('mcs_holds')}"),
    "mcs_counts_never_replaced": _again("mcs_counts_never_replaced", _TRIGGERS_23["mcs_counts_never_replaced"],
                                        "AND event=NEW.event)",
                                        f"AND event=NEW.event) OR {_rowid_taken('mcs_counts')}"),
    "mcs_profiles_never_replaced": f"""DROP TRIGGER IF EXISTS mcs_profiles_never_replaced;
    CREATE TRIGGER IF NOT EXISTS mcs_profiles_never_replaced BEFORE INSERT ON mcs_profiles
      WHEN {_rowid_taken('mcs_profiles')} {_refuse('an MCS record is never rewritten')}""",
    "mcs_refs_never_replaced": f"""DROP TRIGGER IF EXISTS mcs_refs_never_replaced;
    CREATE TRIGGER IF NOT EXISTS mcs_refs_never_replaced BEFORE INSERT ON mcs_refs
      WHEN {_rowid_taken('mcs_refs')} {_refuse('an MCS reference is never rewritten')}""",
    # the Wave 1 JSON values: no key twice, no -0 (as the Wave 4 ones from 25)
    "mcs_predictions_shape_i": _again("mcs_predictions_shape_i", _TRIGGERS_23["mcs_predictions_shape_i"],
                                      f"OR {_W1_DISTRIBUTION} OR {_W1_OUTCOME}",
                                      f"OR {_W1_DISTRIBUTION} OR {_W1_OUTCOME} OR {_w1_twice('NEW.distribution')} "
                                      f"OR {_w1_twice('NEW.outcome')} OR {_w1_minus_zero('NEW.distribution')} "
                                      f"OR {_w1_minus_zero('NEW.outcome')}"),
    "mcs_predictions_shape_u": _again("mcs_predictions_shape_u", _TRIGGERS_23["mcs_predictions_shape_u"],
                                      f"OR {_W1_OUTCOME}", f"OR {_W1_OUTCOME} OR {_w1_twice('NEW.outcome')} "
                                      f"OR {_w1_minus_zero('NEW.outcome')}"),
}

# Version 27 (Sleep, docs/sleep; spec section 4): the sleep cycle, its step ledger, its research agenda and its dated
# snapshots. Sleep is an orchestrator outside MCS (ADR-110): these tables hold no text of the owner's, only ids, fixed
# words, numbers and JSON of those. A reference to another record of the individual, in sleep_agenda.ref and inside
# every JSON value of these tables, is a WHOLE string "<kind>:<id>" with a kind of SLEEP_REF_TABLES and an id of the
# shape SLEEP_REF_ID gives for it, or an agenda id ("sla_" + 32 hex); object keys are fixed words, never references.
# governance.purge_sleep finds what a forget removed by these shapes (also inside a longer string, to fail safe).
SLEEP_REF_TABLES = {"knowledge": "web_knowledge", "hypothesis": "web_hypotheses", "prediction": "web_predictions",
                    "claim": "web_claims", "feedback": "web_feedback", "task": "web_tasks",
                    "opportunity": "growth_opportunities"}
# The id each kind's table holds, as the product writes it (a Python regex of the whole id): an INTEGER PRIMARY KEY
# in decimal with no leading zero (at most 19 digits: SQLite's largest rowid); a claim's id is claims._claim_id (24
# lowercase hex of a sha256); a task's is orchestrator.submit's uuid4 text (8-4-4-4-12 lowercase hex); an
# opportunity's is growth.store.new_id's.
SLEEP_INTEGER_KINDS = ("knowledge", "hypothesis", "prediction", "feedback")
SLEEP_REF_ID = dict.fromkeys(SLEEP_INTEGER_KINDS, "[1-9][0-9]{0,18}") | {
    "claim": "[0-9a-f]{24}", "task": "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}",
    "opportunity": "go_[0-9a-f]{32}"}       # (schema 42; in sleep_agenda.ref: a look outside that Sleep submitted)
SLEEP_OPEN_STATES = ("running", "paused", "yielding", "closing")
_SLEEP_STATES = SLEEP_OPEN_STATES + ("completed", "cancelled", "missed")
# Bytes of one JSON value: a report or a day's snapshot holds counts and at most a few thousand references (a task's
# is 41 bytes), a step's result or what was spent far fewer. Generous for what is written, and a bound on what every
# web forget parses (governance.purge_sleep reads each of these values in full).
_SLEEP_JSON_MAX, _SLEEP_JSON_SMALL = 262144, 65536


def _sleep_word(column, empty=False):
    """SQL: `column` is a fixed word (as _word4), or '' when `empty`."""
    return f"({column} = '' OR ({_word4(column)}))" if empty else f"({_word4(column)})"


def _instant(column, null=False):
    return f"({column} IS NULL OR typeof({column}) IN ('real','integer'))" if null else \
        f"typeof({column}) IN ('real','integer')"


def _object(column, cap, refs=False):
    """SQL: `column` is one JSON object of text of at most `cap` bytes; with `refs`, it names no imagined record and no
    artifact (in any case): no imagined or artifact forget reaches the sleep tables."""
    return (f"(typeof({column}) = 'text' AND json_valid({column}) AND json_type({column}) = 'object' "
            f"AND length(CAST({column} AS BLOB)) <= {cap}" +
            (f" AND instr(lower({column}), 'imagined:') = 0 AND instr(lower({column}), 'artifact-') = 0)" if refs
             else ")"))


def _sleep_ref(column):
    """SQL: `column` is one whole reference of SLEEP_REF_ID's shape (written out as GLOB: no space, no control
    character, no leading zero), of a kind that version 27 knew."""
    integer = " OR ".join(f"{column} GLOB '{kind}:[1-9]*'" for kind in SLEEP_INTEGER_KINDS)
    uuid = "-".join("[0-9a-f]" * n for n in (8, 4, 4, 4, 12))
    return (f"((({integer}) AND substr({column}, instr({column}, ':') + 1) NOT GLOB '*[^0-9]*' "
            f"AND length({column}) - instr({column}, ':') <= 19) "
            f"OR {column} GLOB 'claim:{'[0-9a-f]' * 24}' OR {column} GLOB 'task:{uuid}')")


def _sleep_never_replaced(table, key, what):
    """SQL: the BEFORE INSERT and BEFORE UPDATE triggers that refuse an INSERT OR REPLACE (or an UPDATE OR REPLACE) of
    `table`, whose implicit delete would bypass every other trigger: an insert of a `key` or a rowid a row holds, an
    update that changes either."""
    taken = " AND ".join(f"{c}=NEW.{c}" for c in key)
    changed = " OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in ("rowid", *key))
    return f"""CREATE TRIGGER IF NOT EXISTS {table}_never_replaced BEFORE INSERT ON {table}
      WHEN EXISTS (SELECT 1 FROM {table} WHERE {taken}) OR {_rowid_taken(table)}
      {_refuse(f'{what} is never written twice')};
    CREATE TRIGGER IF NOT EXISTS {table}_never_renamed BEFORE UPDATE ON {table} WHEN {changed}
      {_refuse(f'{what} is never written twice')};"""


def _sleep_agenda(ref):
    """The research agenda's table, indexes and triggers; `ref`: SQL, what its ref column may name."""
    return """    CREATE TABLE IF NOT EXISTS sleep_agenda(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "sla_") + """),
      kind TEXT NOT NULL CHECK(kind IN ('question','recheck','hypothesis')),
      ref TEXT NOT NULL CHECK(""" + _txt("ref") + " AND " + ref + """),
      subject_digest TEXT NOT NULL CHECK(""" + _digest4("subject_digest") + """),
      status TEXT NOT NULL CHECK(status IN ('intent','submitted','kept_provisional','disputed','unresolved',
        'deferred','dropped')),
      attempts INTEGER NOT NULL DEFAULT 0 CHECK(typeof(attempts) = 'integer' AND attempts >= 0),
      created_cycle TEXT NOT NULL CHECK(""" + _id4("created_cycle", "slc_") + """),
      last_cycle TEXT NOT NULL CHECK(""" + _id4("last_cycle", "slc_") + """),
      parent TEXT REFERENCES sleep_agenda(id) ON DELETE SET NULL
        CHECK(parent IS NULL OR (""" + _id4("parent", "sla_") + """)),
      task_id TEXT CHECK(task_id IS NULL OR (""" + _txt("task_id") + """ AND length(task_id) BETWEEN 1 AND 64)),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= created_at));
    CREATE INDEX IF NOT EXISTS sleep_agenda_task ON sleep_agenda(task_id);
    CREATE INDEX IF NOT EXISTS sleep_agenda_subject ON sleep_agenda(subject_digest);
    CREATE INDEX IF NOT EXISTS sleep_agenda_status ON sleep_agenda(status);
    """ + _sleep_never_replaced("sleep_agenda", ("id",), "a sleep agenda item")


_SLEEP_OPEN = _words(SLEEP_OPEN_STATES)
# sleep_cycles' own: as _sleep_never_replaced, and an INSERT or UPDATE OR REPLACE cannot delete the open cycle or the
# row of a scheduled window either (the unique indexes alone would let REPLACE delete the row they conflict with).
_SLEEP_CYCLES_NEVER_REPLACED = f"""
    CREATE TRIGGER IF NOT EXISTS sleep_cycles_never_replaced BEFORE INSERT ON sleep_cycles BEGIN
      SELECT RAISE(ABORT,'a sleep cycle is never written twice')
        WHERE EXISTS (SELECT 1 FROM sleep_cycles WHERE id=NEW.id) OR {_rowid_taken('sleep_cycles')};
      SELECT RAISE(ABORT,'one sleep cycle is open at a time')
        WHERE NEW.state IN ({_SLEEP_OPEN}) AND EXISTS (SELECT 1 FROM sleep_cycles WHERE state IN ({_SLEEP_OPEN}));
      SELECT RAISE(ABORT,'a scheduled window has one sleep cycle row')
        WHERE NEW.trigger = 'schedule' AND EXISTS (SELECT 1 FROM sleep_cycles WHERE trigger = 'schedule'
          AND window_start = NEW.window_start); END;
    CREATE TRIGGER IF NOT EXISTS sleep_cycles_never_renamed BEFORE UPDATE ON sleep_cycles BEGIN
      SELECT RAISE(ABORT,'a sleep cycle is never written twice') WHERE NEW.id IS NOT OLD.id OR NEW.rowid IS NOT OLD.rowid;
      SELECT RAISE(ABORT,'one sleep cycle is open at a time')
        WHERE NEW.state IN ({_SLEEP_OPEN}) AND EXISTS (SELECT 1 FROM sleep_cycles WHERE state IN ({_SLEEP_OPEN})
          AND rowid != OLD.rowid);
      SELECT RAISE(ABORT,'a scheduled window has one sleep cycle row')
        WHERE NEW.trigger = 'schedule' AND EXISTS (SELECT 1 FROM sleep_cycles WHERE trigger = 'schedule'
          AND window_start = NEW.window_start AND rowid != OLD.rowid); END;"""

# Version 28 (RECURSIVE, the learning cycle; learning/record.py is the one writer of its tables): nine tables that hold
# what the cycle recorded about a decision (learning_traces, with one row per scored scope in learning_trace_scopes),
# where it found itself confidently wrong (learning_gaps and their typed references, learning_refs), what it thought
# might explain that and what it tried (learning_hypotheses, learning_experiments), the changes it built
# (learning_candidates), every decision such a change altered (learning_uses), and the versions of the policy that
# spends its practice budget (learning_policies). Numbers, fixed words, ids and digests only: no column holds text of
# the owner's records; a JSON value holds numbers and fixed words, its shape checked by a CHECK and its content by a
# trigger (a CHECK may hold no subquery). Ids are random: a prefix and 32 hex characters. A scope is a lineage.digest,
# and the root it names is also kept as governance.root_digest (the digest a forget of the name records), so that the
# database itself takes a scope's rows when the name is forgotten. Empty until the owner turns learning on.
#
# Forgetting is done by triggers, so that it is the same in a live forget and in a restore's replay of it: a deleted
# decision takes its traces (and their scopes and uses); a deleted decision, owner's question or confirmed change
# invalidates every gap whose references named it, and a forgotten camera or partner (forgotten_roots, forgotten_scopes,
# a forget by name in deletion_log) takes the scope rows of traces issued before it and invalidates the gaps standing on
# them. Every gap a forget invalidates also loses its scope (its scope digest, scope kind and root digest), so no
# digest made from a forgotten name stays in it; record.open_gap opens a gap only on at least one trace, decision,
# question or change point, so that a forget can always reach it. An invalidated gap invalidates every candidate whose
# lineage holds it, the active one included: no candidate is then active until the owner adopts another, and the
# ledger says so with a `revert` row decided by `forget`. A reference to a derived record (an MCS prediction, a sleep
# cycle or step) goes when that record goes, by trigger, without invalidating its gap. A trigger takes its time from
# the forget's own row where that row has one (forgotten_roots, forgotten_scopes, deletion_log); a deleted decision,
# question or change point carries no time of its forget, and there the host's clock is read.
#
# Every word a column or a JSON value of these tables holds comes from a closed list declared here (the strata, the
# hypothesis labels, the verifiers, the next questions, LEARNING_JSON_WORDS), mirrored in learning/record.py and
# checked equal by tests/learning: a name of the owner's can be no stratum, key or value.
#
# The improvement ledger is built again so that `decided_by` may also be `harness_owner` (the simulated owner of a
# harness world, which adopts by the registered rule and must never be recorded as the owner) or `forget` (a forget
# ended the change in force), and `level` may be 4 (a local adapter, which only the harness adopts). Its rows, ids,
# index and triggers are kept as they were.
LEARNING_VERSION = 28
LEARNING_TABLES = ("learning_traces", "learning_trace_scopes", "learning_gaps", "learning_refs", "learning_hypotheses",
                   "learning_experiments", "learning_candidates", "learning_uses", "learning_policies")
LEARNING_ID_PREFIXES = {"trace": "lt_", "gap": "lg_", "hypothesis": "lh_", "experiment": "le_", "candidate": "lc_",
                        "policy": "lp_"}
LEARNING_CAPABILITIES = ("change_response",)
LEARNING_RULES = ("rules-v1", "information-v1", "learned-v1")               # store.RULE_VERSIONS
LEARNING_ACTIONS = ("act", "observe", "ask", "test_reference", "defer")     # decisions.decision
LEARNING_SCOPE_KINDS = ("camera", "word", "mechanism")
# The executive's regions where learned-v1 may answer (spec 15.9): A rule 3, a change suspected but ambiguous; B rule 5,
# the mechanism not identifiable; C rule 6, an ambiguous partner; D rule 7 with a change hypothesis below the
# threshold; D' (d_prime) rule 7 with none. A stratum is a region and the kind of scope it scores, where that can occur:
# B scores the mechanism only, C a word partner only.
LEARNING_REGIONS = ("a", "b", "c", "d", "d_prime")
LEARNING_STRATA = ("a.camera", "a.word", "a.mechanism", "b.mechanism", "c.word", "d.camera", "d.word", "d.mechanism",
                   "d_prime.camera", "d_prime.word", "d_prime.mechanism")
# The outcome of a recorded decision (spec 15.1, 16.2): a question is confirmed, rejected or void; a reference request
# informative, uninformative or unanswered (trace level); an act is wrong or unrefuted for each scored scope (scope
# level); a defer has none. Each word with the sources that may settle it. There is no `right` and no `harness`. An
# act's scope is settled by `reference` only when the owner chose learning's settle_sources `owner+reference`
# (learning/config.py; reference readings alone, learning/trace.py), added by RECURSIVE R2-B.
LEARNING_TRACE_OUTCOMES = {"ask": ("confirmed", "rejected", "void"),
                           "test_reference": ("informative", "uninformative", "unanswered")}
LEARNING_SCOPE_OUTCOMES = ("wrong", "unrefuted")
# Why a change the owner confirmed did not make an act's scope `wrong` (spec 18, learning/trace.py): stored on the scope
# with the change point judged (RECURSIVE R2-C review fixes). Every word is final but `awaiting_references`: a mechanism
# scope that met 18.1 and waits for the reference readings of 18.2 (it becomes `wrong` or `not_corroborated`).
LEARNING_JUDGEMENTS = ("held_new_relation", "too_few_readings", "relation_undecided", "evidence_expired",
                       "not_corroborated", "awaiting_references")
# A camera's or a partner's act scope, labelled from its own later readings (spec 19.2, learning/trace.py): for
# discovery only, never an outcome, a source or a reward; written once, never on the mechanism (RECURSIVE R2-D).
LEARNING_LABELS = ("suspect", "unsuspected")
LEARNING_SOURCES = {"confirmed": ("owner",), "rejected": ("owner",), "void": ("owner", "window"),
                    "informative": ("reference",), "uninformative": ("reference",), "unanswered": ("window",),
                    "wrong": ("owner", "reference"), "unrefuted": ("window", "reference")}
LEARNING_CAUSES = ("missing_information", "mistaken_belief", "retrieval_failure", "poor_decision", "tool_failure",
                   "environment_change", "unreliable_evaluation", "undetermined",
                   # spec 19.6: the cell of an evidence gap is its cause (learning/diagnose.py's second branch)
                   "change_building", "few_readings")
LEARNING_GAP_STATUSES = ("open", "investigating", "candidate", "eligible", "adopted", "no_change", "closed",
                         "invalidated")
LEARNING_GAP_SETTLED = ("no_change", "closed", "invalidated")     # a gap in one of these protects no trace from pruning
LEARNING_GAP_TRANSITIONS = (
    ("open", "investigating"), ("open", "no_change"), ("open", "closed"),
    ("investigating", "candidate"), ("investigating", "no_change"), ("investigating", "closed"),
    ("candidate", "eligible"), ("candidate", "investigating"), ("candidate", "no_change"), ("candidate", "closed"),
    ("eligible", "adopted"), ("eligible", "investigating"), ("eligible", "closed"),
    ("adopted", "investigating"), ("adopted", "closed"),
    ("no_change", "open"), ("no_change", "closed"), ("closed", "open"),
    *((status, "invalidated") for status in ("open", "investigating", "candidate", "eligible", "adopted", "no_change",
                                             "closed")))
LEARNING_ORIGINS = ("observed", "planted")
LEARNING_REF_KINDS = ("trace", "decision", "pending", "changepoint", "mcs_prediction", "sleep_cycle", "sleep_step",
                      "improvement_ledger")
LEARNING_PRIMARY_REFS = ("trace", "decision", "pending", "changepoint")     # their forget invalidates the gap
LEARNING_EXPERIMENT_KINDS = ("replay", "environment", "search", "local_rl", "teach", "test")
LEARNING_EXECUTIONS = ("search", "memory_update", "supervised", "test_time_rl", "self_distillation")
LEARNING_VERIFIERS = ("verify-v1",)                          # the practice verifier's versions
LEARNING_NEXT_WORDS = (*LEARNING_EXPERIMENT_KINDS, "wait_for_outcomes")   # a gap's next question
# A gap's figures, the closed keys of what decided its cause (learning/diagnose.py): stored as the gap's next values,
# a list of numbers in this order (the column holds a list of numbers only), so that each position names one key.
LEARNING_GAP_FIGURES = ("failing", "tool_failure", "unreliable_evaluation", "environment_change", "retrieval_failure",
                        "mistaken_belief", "missing_information", "poor_decision", "linked_unrefuted_share", "reopen",
                        # spec 19.4: an evidence gap's labelled and suspect decisions (19.12) in its cell and in the
                        # rest of its stratum, and the lower end of the difference of the two suspect shares (0 for an
                        # owner gap)
                        "cell_labelled", "cell_suspect", "rest_labelled", "rest_suspect", "difference_low",
                        # the odds of the explanation without a shape that closed the gap, `held` (learning/
                        # hypotheses.py, RECURSIVE R4-A; 0 otherwise)
                        "readings_too_noisy", "world_changed", "earlier_setup_missed")
# A hypothesis's label, from the fixed table per cause (spec section 6)
LEARNING_HYPOTHESIS_LABELS = ("reference_late", "threshold_too_strict", "mapping_carried_too_long",
                              "readings_too_noisy", "reference_unreliable", "outcome_source_unreliable",
                              "earlier_setup_missed", "world_changed",
                              # spec 19.6's causes (learning/hypotheses.py, RECURSIVE R4-A): act where it is safe,
                              # defer while a change builds or before enough readings came in
                              "acted_during_change", "acted_on_few_readings")
LEARNING_EXPERIMENT_STATES = ("planned", "running", "done", "stopped")
LEARNING_RESULT_WORDS = ("as_predicted", "not_as_predicted", "no_difference", "not_run")
LEARNING_HYPOTHESIS_STATUSES = ("open", "held", "refuted", "dropped")
LEARNING_DESTINATIONS = ("episodic", "semantic", "procedural", "adapter", "metacognitive", "none")
LEARNING_ACTIVE_DESTINATIONS = ("semantic", "procedural", "adapter", "metacognitive")
LEARNING_CANDIDATE_STATES = ("proposed", "rejected", "eligible", "active", "rolled_back", "superseded", "invalidated")
LEARNING_CANDIDATE_TRANSITIONS = (
    ("proposed", "eligible"), ("proposed", "rejected"), ("eligible", "active"), ("eligible", "superseded"),
    ("active", "rolled_back"), ("active", "superseded"), ("rolled_back", "active"), ("superseded", "active"),
    *((state, "invalidated") for state in ("proposed", "rejected", "eligible", "active", "rolled_back",
                                           "superseded")))
LEARNING_RULE_WORDS = ("eligible", "rejected", "abstained")
LEARNING_DECIDED_BY = ("owner", "harness_owner")
LEARNING_POLICY_ORIGINS = ("fixed", "bandit", "evolved")
# who put a learning policy in force: the owner, a harness world's simulated owner, or its own trial (spec 17.1: with
# learning at `propose`, a policy that passed its trial takes effect for the following nights)
LEARNING_POLICY_DECIDED_BY = ("owner", "harness_owner", "trial")
LEARNING_POLICY_STATES = ("proposed", "failed", "eligible", "active", "retired")
LEARNING_POLICY_TRANSITIONS = (("proposed", "failed"), ("proposed", "eligible"), ("eligible", "active"),
                               ("eligible", "failed"), ("active", "retired"), ("retired", "active"))
LEDGER_DECIDED_BY = ("owner", "gate", "harness_owner", "forget")    # improvement_ledger.decided_by from version 28
LEDGER_LEVEL_MAX = 4                # improvement_ledger.level from version 28: 4, a local adapter (the harness only)
# Every key and every string value a JSON column of the learning tables may hold (besides a digest: 16 or 64 lowercase
# hex characters). A word not listed here is refused, by the schema and by learning/record.py.
LEARNING_JSON_WORDS = tuple(dict.fromkeys((
    # budgets and costs
    "decisions", "updates", "cpu_seconds", "wall_seconds", "bytes",
    # designs of experiments and practice worlds
    "seed", "variants", "control", "arm", "prediction", "horizon", "worlds", "noise", "change_rate", "reference",
    "reference_reliability", "factor", "onset", "cost_vector",
    # results, tests and trials
    "gain", "gain_low", "gain_high", "utility", "settled", "wrong", "unrefuted", "confident_errors", "brier", "n",
    "share", "rate", "odds", "posterior", "verdict",
    # payloads and training records
    "threshold", "weights", "parameters", "region", "stratum", "action", "scope_kind", "loss", "steps", "divergence",
    "sha256", "base_sha256",
    # the practice search, its fresh-process test and the keep rule (learning/candidate.py, RECURSIVE R3-A2): a
    # design's generic arm and nearest-state seeding (seeded, from how many states), a test's retention and
    # interruptions, a rejection's observation and its words
    "generic", "retention", "interruptions", "observation", "defer_everything", "more_variants", "larger_gain",
    "new_outcomes", "earlier_sets_kept", "fewer_interruptions", "test_completes", "seeded", "states",
    # the night step (learning/cycle.py, RECURSIVE R3-A3): what a sub-step ran and what comes next, and the search's
    # cursor (its budget, the test's reserve, the evaluations done of the most, the coordinate cursor, its sign and
    # step size, whether the sweep gained, the parent's utility as the baseline, the training set, the training record)
    "budget", "reserve", "most", "evaluations", "cursor", "sign", "size", "gained", "baseline", "train", "training",
    "ran", "stage", "detect", "sets", "slice", "done",
    # why a night-step sub-step stopped its stage: its gap moved (a forget, the owner), the candidate in force changed,
    # the gap's nights of search reached their limit, a test whose child ran left no result, or a test interrupted from
    # outside, its candidate left unjudged (RECURSIVE R3-A3 review)
    "stopped", "gap_moved", "parent_changed", "search_limit", "test_lost", "interrupted",
    # practice matched to the individual's own decisions (spec 20, RECURSIVE R4-B): a design's figures of the
    # individual's own world (per-camera noise and rates, warm-up days, reference rate and inversion, change share),
    # what a record lacks for them, the parent's cells a search weighs by, the fidelity checks that failed and the
    # stop they cause, a test's locality counts and the rejection it causes
    "noises", "rates", "warmup_days", "reference_rate", "reference_flip",
    "change_share", "missing", "frames", "fidelity", "practice_unmatched", "local", "not_local",
    # a gap's explanations as words of a design, a result and a search's start (learning/hypotheses.py, RECURSIVE
    # R4-A): a prediction's and a result's outcome (`control`), a figure per explanation, the start a candidate came
    # from, and the explanation a night stopped on
    *LEARNING_HYPOTHESIS_LABELS,
    # values
    *LEARNING_STRATA, *LEARNING_REGIONS, *LEARNING_SCOPE_KINDS, *LEARNING_ACTIONS, *LEARNING_RULES,
    *LEARNING_EXPERIMENT_KINDS, *LEARNING_EXECUTIONS, *LEARNING_RESULT_WORDS, "v1", "v2", "v3", "abrupt", "paired",
    "gradual", "available", "unavailable", "unreliable", "partner", "none")))
_LEARNING_JSON_MAX = 16384          # bytes of one JSON value of a learning record
_LEARNING_NUMBER_MAX = 1e12
_LEARNING_LIST_MAX = 256            # numbers in a feature vector or a list of values
_LEARNING_POLICY_MAX = 32           # numbers of a learning policy (spec section 8: eight)
# SQL: now, in seconds since the epoch. A trigger that marks a row has no caller's clock; it writes max(the row's own
# last time, this), so a row written under a simulated clock ahead of the host's keeps its times in order.
_CLOCK = "((julianday('now') - 2440587.5) * 86400.0)"


def _lcanonical(column, kind):
    """SQL: `column` is one JSON value of that kind as json() writes it, at most _LEARNING_JSON_MAX bytes, with no NUL
    (as _canonical, with the learning records' larger cap). Its run of digits is checked per element, by _ldigits_bad
    in the triggers that read the value: a CHECK may hold no subquery, and over the whole text it would refuse a
    digest or an id whose hex happens to hold a long run of digits."""
    return (f"CASE WHEN {_txt(column)} AND json_valid({column}) THEN json_type({column}) = '{kind}' "
            f"AND {column} = json({column}) AND length(CAST({column} AS BLOB)) <= {_LEARNING_JSON_MAX} ELSE 0 END")


_LDIGITS = f"'*{'[0-9]' * (_MCS_DIGITS + 1)}*'"


def _lid_text(expr):
    """SQL: `expr` is an id of one of the learning records' prefixes (LEARNING_ID_PREFIXES): a prefix and 32 hex."""
    return "(" + " OR ".join(f"{expr} GLOB '{p}{'[0-9a-f]' * 32}'" for p in LEARNING_ID_PREFIXES.values()) + ")"


_LRUN = "[0-9]" * (_MCS_DIGITS + 1)


def _ldigits_bad(expr):
    """SQL: the JSON text `expr` carries a run of more than _MCS_DIGITS digits outside a digest or a learning id (a
    digest's or an id's hex may hold such a run by chance, and is never refused for it), so that no number's digits
    nor any text can carry the owner's text. Per element: a key or a text (neither a digest nor an id) with such a
    run, or a number beyond +-_LEARNING_NUMBER_MAX by value. On the whole text, which is as json() writes it (no
    space): a run of a number's digits, without reading the number as written (SQLite 3.24 has no `->`). A number is
    -?int(.frac)?([eE][+-]?exp)?, each part's digits contiguous, so a run lies in one part: the integer part's starts
    after '[', ',', ':' or '-'; the fraction's after '.'; the exponent's ends the number, before ']', ',' or '}'. A
    digest or an id is quoted lowercase hex after its prefix: its runs follow '"', '_' or a letter and end before '"'
    or a letter, and no word of LEARNING_JSON_WORDS has '[', ',', ':', '.' or '-' before a digit."""
    value = f"(CASE WHEN json_valid({expr}) THEN {expr} END)"
    return (f"({expr} IS NOT NULL AND ({expr} GLOB '*[[,:-]{_LRUN}*' OR {expr} GLOB '*.{_LRUN}*' "
            f"OR {expr} GLOB '*{_LRUN}[],}}]*' OR EXISTS (SELECT 1 FROM json_tree({value}) t WHERE "
            f"(typeof(t.key) = 'text' AND t.key GLOB {_LDIGITS}) "
            f"OR (t.type IN ('integer','real') AND NOT {_lnumber('t.atom')}) "
            f"OR (t.type = 'text' AND t.atom GLOB {_LDIGITS} AND NOT {_ldigest_text('t.atom')} "
            f"AND NOT {_lid_text('t.atom')}))))")


def _lnumber(expr):
    return f"({expr} BETWEEN {-_LEARNING_NUMBER_MAX} AND {_LEARNING_NUMBER_MAX})"


def _ldigest_text(expr):
    """SQL: `expr` is a digest as a JSON value may hold one: 16 or 64 lowercase hex characters."""
    return f"(length({expr}) IN (16, 64) AND {expr} NOT GLOB '*[^0-9a-f]*')"


def _ljson_bad(expr):
    """SQL: the JSON text `expr` (NULL: nothing to check) holds something other than numbers within
    +-_LEARNING_NUMBER_MAX, words of LEARNING_JSON_WORDS and digests, in objects keyed by words of that list and lists,
    four levels deep at most: a null, a string or a key not in the list, a key written twice. Read with json_tree, so an
    escape is read as what it stands for."""
    value = f"(CASE WHEN json_valid({expr}) THEN {expr} END)"
    words = _words(LEARNING_JSON_WORDS)
    return (f"({expr} IS NOT NULL AND (EXISTS (SELECT 1 FROM json_tree({value}) t WHERE t.type = 'null' "
            f"OR (t.type = 'text' AND t.atom NOT IN ({words}) AND NOT {_ldigest_text('t.atom')}) "
            f"OR (typeof(t.key) = 'text' AND t.key NOT IN ({words})) "
            f"OR (t.type IN ('integer','real') AND NOT {_lnumber('t.atom')}) "
            "OR length(t.fullkey) - length(replace(replace(t.fullkey, '.', ''), '[', '')) > 4) "
            f"OR {_w1_twice(expr)} OR {_ldigits_bad(expr)}))")


def _lnumbers_bad(expr, most):
    """SQL: the JSON text `expr` (NULL: nothing to check) is not a list of at most `most` numbers, each within
    +-_LEARNING_NUMBER_MAX."""
    value = f"(CASE WHEN json_valid({expr}) AND json_type({expr}) = 'array' THEN {expr} END)"
    return (f"({expr} IS NOT NULL AND ({value} IS NULL OR json_array_length({value}) > {most} "
            f"OR EXISTS (SELECT 1 FROM json_each({value}) t WHERE t.type NOT IN ('integer','real') "
            f"OR NOT {_lnumber('t.atom')}) OR {_ldigits_bad(expr)}))")


def _lscores_bad(expr, keys):
    """SQL: the JSON text `expr` (NULL: nothing to check) is not an object of numbers whose keys are among `keys`."""
    value = f"(CASE WHEN json_valid({expr}) AND json_type({expr}) = 'object' THEN {expr} END)"
    return (f"({expr} IS NOT NULL AND ({value} IS NULL OR EXISTS (SELECT 1 FROM json_each({value}) t "
            f"WHERE t.key NOT IN ({_words(keys)}) OR t.type NOT IN ('integer','real') OR NOT {_lnumber('t.atom')}) "
            f"OR {_w1_twice(expr)} OR {_ldigits_bad(expr)}))")


def _lrefuse(message):
    """As _refuse, for a message that may hold an apostrophe."""
    return _refuse(message.replace("'", "''"))


def _ltransition(table, column, pairs, what):
    """The trigger that refuses a change of `column` that is not one of the (from, to) `pairs`."""
    allowed = " OR ".join(f"(OLD.{column} = '{a}' AND NEW.{column} = '{b}')" for a, b in pairs)
    return (f"CREATE TRIGGER IF NOT EXISTS {table}_moves BEFORE UPDATE OF {column} ON {table} "
            f"WHEN NEW.{column} IS NOT OLD.{column} AND NOT ({allowed}) {_lrefuse(f'{what} does not move that way')}")


def _lfixed(table, columns, what):
    """The trigger that refuses a change of the columns fixed when the row is written."""
    changed = " OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in columns)
    return (f"CREATE TRIGGER IF NOT EXISTS {table}_fixed BEFORE UPDATE OF {', '.join(columns)} ON {table} "
            f"WHEN {changed} {_lrefuse(f'{what} is never rewritten')}")


def _lonce(table, columns, what, stripped=()):
    """The trigger that refuses a change of a column once it holds a value (a write-once column); a column of
    `stripped` may still become its _lstripped form (what a forget writes)."""
    when = " OR ".join(f"(OLD.{c} IS NOT NULL AND NEW.{c} IS NOT OLD.{c}"
                       + (f" AND NEW.{c} IS NOT {_lstripped(f'OLD.{c}')}" if c in stripped else "") + ")"
                       for c in columns)
    return (f"CREATE TRIGGER IF NOT EXISTS {table}_written_once BEFORE UPDATE OF {', '.join(columns)} ON {table} "
            f"WHEN {when} {_lrefuse(f'{what} is written once')}")


def _lheld(table, condition, what):
    """The trigger that refuses an insert naming what this individual does not hold (`condition`: true when it does
    not): a forget finds the rows resting on what it removes, so a row resting on something already gone would never
    be found."""
    return (f"CREATE TRIGGER IF NOT EXISTS {table}_name_what_is_held BEFORE INSERT ON {table} WHEN {condition} "
            f"{_lrefuse(f'{what} names only what this individual holds')}")


def _lstripped(column):
    """SQL: `column` (an experiment's design or result, JSON) without the figures a forgotten camera leaves in it
    (RECURSIVE R4-B review): each camera root's rate and noise, the weights table derived with them and a search
    cursor's frames removed; a search cursor (it holds `reserve`) also marked missing `camera`, so its search does not
    go on from figures the record no longer holds (the next night draws them afresh)."""
    removed = f"json_remove({column}, '$.rates', '$.noises', '$.weights', '$.frames')"
    return (f"(CASE WHEN json_type({column}, '$.reserve') IS NOT NULL THEN json_set({removed}, '$.missing', "
            f"json_array('camera')) ELSE {removed} END)")


def _lstrip_figures():
    """SQL statements: every stored design and result of the learning record loses what _lstripped removes (a
    camera, partner or epoch forget: the figures are of every camera root, none named, so each holds the forgotten
    one's)."""
    held = lambda c: " OR ".join(f"json_type({c}, '$.{k}') IS NOT NULL" for k in ("rates", "noises", "weights"))  # noqa: E731
    return "".join(f"UPDATE learning_experiments SET {c} = {_lstripped(c)} WHERE {c} IS NOT NULL AND ({held(c)});\n"
                   for c in ("design", "result"))


def _linvalidate(where, at=_CLOCK):
    """SQL: mark the gaps matching `where` invalidated at `at` (the forget's own time where its row has one, else the
    host's clock), clearing their scope (no digest of a forgotten name stays); an AFTER UPDATE trigger of
    learning_gaps takes their lineage."""
    return (f"UPDATE learning_gaps SET status = 'invalidated', invalidated_at = max(updated_at, {at}), "
            f"updated_at = max(updated_at, {at}), scope_digest = NULL, scope_kind = NULL, root_digest = NULL "
            f"WHERE status != 'invalidated' AND ({where})")


def _lscope_kind(column):
    """SQL: the kind governance records for a scope kind (forgotten_scopes, a forget by name): a word scope's is
    'partner'."""
    return f"(CASE {column} WHEN 'word' THEN 'partner' ELSE {column} END)"


def _lroot_forgotten(digest, kind, at):
    """SQL statements: a root (`digest`; `kind`: also only that kind, or None for every kind) forgotten at `at`: the
    scope rows of traces issued before then go, and the gaps on that root, or on a trace with such a scope, opened
    before then, are invalidated, at the forget's time, losing their scope. A copy that was written after the forget
    keeps what it learned of a root of the same name taught again (a restore's replay names the forget's own time)."""
    match = f"s.root_digest = {digest}" + (f" AND {_lscope_kind('s.scope_kind')} = {kind}" if kind else "")
    own = f"root_digest = {digest}" + (f" AND {_lscope_kind('scope_kind')} = {kind}" if kind else "")
    early = f"SELECT id FROM learning_traces WHERE issued_at <= {at}"
    return (_linvalidate(f"(({own}) AND opened_at <= {at}) OR id IN (SELECT r.gap_id FROM learning_refs r "
                         f"JOIN learning_trace_scopes s ON r.kind = 'trace' AND s.trace_id = r.ref "
                         f"WHERE {match} AND s.trace_id IN ({early}))", at) + ";\n"
            f"DELETE FROM learning_trace_scopes WHERE {own.replace('scope_kind', 'learning_trace_scopes.scope_kind')} "
            f"AND trace_id IN ({early});\n" + _lstrip_figures())


_LREF_SHAPE = " OR ".join((
    f"(NEW.kind = 'trace' AND {_id4('NEW.ref', 'lt_')})",
    f"(NEW.kind IN ('decision','pending','changepoint','improvement_ledger') AND {_txt('NEW.ref')} "
    f"AND {_mcs_count('NEW.ref')})",
    f"(NEW.kind = 'mcs_prediction' AND {_id4('NEW.ref', 'mpr_')})",
    f"(NEW.kind = 'sleep_cycle' AND {_id4('NEW.ref', 'slc_')})",
    f"(NEW.kind = 'sleep_step' AND {_txt('NEW.ref')} AND length(NEW.ref) BETWEEN 40 AND 166 "
    f"AND substr(NEW.ref, 1, 36) GLOB 'slc_{'[0-9a-f]' * 32}' AND substr(NEW.ref, 37, 1) = ':' "
    f"AND substr(NEW.ref, 38) GLOB '?*:?*' AND substr(NEW.ref, 38) NOT GLOB '*[^a-z0-9_.:-]*' "
    f"AND substr(NEW.ref, 38) NOT GLOB '*:*:*')"))
_LSTEP = "substr(NEW.ref, 38)"
_LREF_HELD = " OR ".join((
    "(NEW.kind = 'trace' AND EXISTS (SELECT 1 FROM learning_traces WHERE id = NEW.ref))",
    "(NEW.kind = 'decision' AND EXISTS (SELECT 1 FROM decisions WHERE id = CAST(NEW.ref AS INTEGER)))",
    "(NEW.kind = 'pending' AND EXISTS (SELECT 1 FROM pending WHERE id = CAST(NEW.ref AS INTEGER)))",
    "(NEW.kind = 'changepoint' AND EXISTS (SELECT 1 FROM changepoints WHERE id = CAST(NEW.ref AS INTEGER)))",
    "(NEW.kind = 'improvement_ledger' AND EXISTS (SELECT 1 FROM improvement_ledger "
    "WHERE id = CAST(NEW.ref AS INTEGER)))",
    "(NEW.kind = 'mcs_prediction' AND EXISTS (SELECT 1 FROM mcs_predictions WHERE id = NEW.ref))",
    "(NEW.kind = 'sleep_cycle' AND EXISTS (SELECT 1 FROM sleep_cycles WHERE id = NEW.ref))",
    f"(NEW.kind = 'sleep_step' AND EXISTS (SELECT 1 FROM sleep_steps WHERE cycle_id = substr(NEW.ref, 1, 36) "
    f"AND phase = substr({_LSTEP}, 1, instr({_LSTEP}, ':') - 1) AND step = substr({_LSTEP}, instr({_LSTEP}, ':') + 1)))"))
# The reference columns of the learning tables, shaped as _NO_IMAGINED: their CHECKs already hold them to a prefixed
# id, and these triggers say why in the words every other table uses.
_NO_IMAGINED_LEARNING = {
    "learning_traces": (("id", "candidate_id"), (), {}),
    "learning_trace_scopes": (("trace_id",), (), {}),
    "learning_gaps": (("id",), (), {}),
    "learning_refs": (("gap_id", "ref"), (), {}),
    "learning_hypotheses": (("id", "gap_id"), (), {}),
    "learning_experiments": (("id", "gap_id", "cycle_id"), (), {}),
    "learning_candidates": (("id", "gap_id", "parent_id"), (), {"lineage": ()}),
    "learning_uses": (("candidate_id", "trace_id"), (), {}),
    "learning_policies": (("id", "parent_id"), (), {}),
}
_LEDGER_COLUMNS_28 = ("id", "capability", "level", "change", "evidence", "generalisation", "regressions", "cost",
                      "reproducibility", "decision", "decided_by", "created_at")
_LEDGER_28 = """CREATE TABLE IF NOT EXISTS improvement_ledger(
      id INTEGER PRIMARY KEY, capability TEXT NOT NULL CHECK(length(capability) BETWEEN 1 AND 80),
      level INTEGER NOT NULL CHECK(level BETWEEN 1 AND """ + str(LEDGER_LEVEL_MAX) + """),
      change TEXT NOT NULL CHECK(length(change) BETWEEN 1 AND 500),
      evidence TEXT NOT NULL CHECK(json_valid(evidence)), generalisation TEXT NOT NULL CHECK(json_valid(generalisation)),
      regressions TEXT NOT NULL CHECK(json_valid(regressions)), cost TEXT NOT NULL CHECK(json_valid(cost)),
      reproducibility TEXT NOT NULL CHECK(json_valid(reproducibility)),
      decision TEXT NOT NULL CHECK(decision IN ('retain','revise','revert')),
      decided_by TEXT NOT NULL CHECK(decided_by IN (""" + _words(LEDGER_DECIDED_BY) + """)), created_at REAL NOT NULL)"""
_REBUILD_LEDGER_28 = (
    "DROP TABLE IF EXISTS temp.improvement_ledger_28;\n"
    "CREATE TEMP TABLE improvement_ledger_28 AS SELECT * FROM main.improvement_ledger;\n"
    "DROP TABLE main.improvement_ledger;\n" + _LEDGER_28 + ";\n"
    f"INSERT INTO main.improvement_ledger({', '.join(_LEDGER_COLUMNS_28)}) SELECT {', '.join(_LEDGER_COLUMNS_28)} "
    "FROM temp.improvement_ledger_28 ORDER BY id;\n"
    "DROP TABLE temp.improvement_ledger_28;\n"
    "CREATE INDEX IF NOT EXISTS improvement_ledger_capability ON improvement_ledger(capability, id);\n"
    "CREATE TRIGGER IF NOT EXISTS improvement_ledger_append_only BEFORE UPDATE ON improvement_ledger\n"
    "      BEGIN SELECT RAISE(ABORT,'the improvement ledger is append-only'); END;\n"
    + _TRIGGERS_18["improvement_ledger_no_delete"] + ";\n")
# The ledger level of a candidate's row by its destination (learning/record.LEVELS): metacognitive 1, semantic 2,
# procedural 3, adapter 4.
_LEDGER_LEVEL_SQL = ("CASE NEW.destination WHEN 'metacognitive' THEN 1 WHEN 'semantic' THEN 2 WHEN 'procedural' THEN 3 "
                     "ELSE 4 END")
_LTRACE_FIXED = ("id", "epoch_digest", "decision_id", "state_version", "horizon", "stratum", "rule", "candidate_id",
                 "features", "allowed", "action", "confidence", "issued_at")
_LTRACE_SETTLED = ("outcome", "outcome_source", "settled_at", "elapsed", "references_requested", "questions_asked")
_TRIGGERS_28 = {
    # ---- learning_traces ----
    "learning_traces_fixed": _lfixed("learning_traces", _LTRACE_FIXED, "what a trace recorded at its decision"),
    "learning_traces_settled_once": f"""CREATE TRIGGER IF NOT EXISTS learning_traces_settled_once BEFORE UPDATE OF
      {', '.join(_LTRACE_SETTLED)} ON learning_traces WHEN OLD.settled_at IS NOT NULL
      {_refuse('a trace is settled once')}""",
    "learning_traces_bounded_json": f"""CREATE TRIGGER IF NOT EXISTS learning_traces_bounded_json BEFORE INSERT ON
      learning_traces WHEN {_lnumbers_bad('NEW.features', _LEARNING_LIST_MAX)}
        OR {_lscores_bad('NEW.allowed', LEARNING_ACTIONS)}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_traces_name_what_is_held": _lheld(
        "learning_traces", "NOT EXISTS (SELECT 1 FROM decisions WHERE id = NEW.decision_id) OR (NEW.candidate_id IS "
        "NOT NULL AND NOT EXISTS (SELECT 1 FROM learning_candidates WHERE id = NEW.candidate_id))", "a trace"),
    "learning_traces_take_their_rows": """CREATE TRIGGER IF NOT EXISTS learning_traces_take_their_rows AFTER DELETE ON
      learning_traces BEGIN
        DELETE FROM learning_trace_scopes WHERE trace_id = OLD.id;
        DELETE FROM learning_uses WHERE trace_id = OLD.id;
        DELETE FROM learning_refs WHERE kind = 'trace' AND ref = OLD.id; END""",
    # ---- learning_trace_scopes ----
    "learning_trace_scopes_fixed": _lfixed("learning_trace_scopes", ("trace_id", "scope_digest", "scope_kind",
                                                                     "root_digest", "stratum", "probability", "held"),
                                           "a scope of a trace"),
    # An act's outcome on a scope is settled once, with the one move spec 16.2 permits: `unrefuted` (provisional)
    # becomes `wrong` when an owner-confirmed change reaches back over the act, while it is not yet final
    # (`final_at`, once set, is the last instant such a confirmation may be counted).
    "learning_trace_scopes_settled_once": """CREATE TRIGGER IF NOT EXISTS learning_trace_scopes_settled_once BEFORE
      UPDATE OF outcome, outcome_source, settled_at ON learning_trace_scopes WHEN NOT (OLD.outcome IS NULL
        OR (OLD.outcome = 'unrefuted' AND NEW.outcome = 'wrong' AND NEW.settled_at >= OLD.settled_at
          AND (OLD.final_at IS NULL OR NEW.settled_at <= OLD.final_at)))
      BEGIN SELECT RAISE(ABORT,'an outcome is settled once; only unrefuted may become wrong, before it is final');
      END""",
    "learning_trace_scopes_final_once": _lonce("learning_trace_scopes", ("final_at",), "when an outcome is final"),
    # The label from the scope's own later readings (spec 19.2) and its time are written together, once, never on the
    # mechanism, and never changed or cleared (a forget of the camera or partner takes the row with them).
    "learning_trace_scopes_labelled_once": """CREATE TRIGGER IF NOT EXISTS learning_trace_scopes_labelled_once BEFORE
      UPDATE OF label, labelled_at ON learning_trace_scopes WHEN (OLD.label IS NOT NULL AND (NEW.label IS NOT OLD.label
        OR NEW.labelled_at IS NOT OLD.labelled_at)) OR ((NEW.label IS NULL) != (NEW.labelled_at IS NULL))
        OR (NEW.label IS NOT NULL AND NEW.scope_kind = 'mechanism')
      BEGIN SELECT RAISE(ABORT,'a scope''s label is written once, with its time, and never on the mechanism'); END""",
    "learning_trace_scopes_name_what_is_held": _lheld(
        "learning_trace_scopes", "NOT EXISTS (SELECT 1 FROM learning_traces WHERE id = NEW.trace_id) OR "
        "(NEW.judged_change IS NOT NULL AND NOT EXISTS (SELECT 1 FROM changepoints WHERE id = NEW.judged_change))",
        "a scope of a trace"),
    # the change point a scope was judged against (learning/trace.py, spec 18) is one this individual holds; its
    # forget clears the judgement (learning_change_forgotten)
    "learning_trace_scopes_judged_held": f"""CREATE TRIGGER IF NOT EXISTS learning_trace_scopes_judged_held BEFORE
      UPDATE OF judged_change ON learning_trace_scopes WHEN NEW.judged_change IS NOT NULL
        AND NOT EXISTS (SELECT 1 FROM changepoints WHERE id = NEW.judged_change)
      {_lrefuse('a scope of a trace names only what this individual holds')}""",
    # ---- learning_gaps ----
    "learning_gaps_fixed": _lfixed("learning_gaps", ("id", "capability", "stratum", "cause",
                                                     "boundary_state_version", "boundary_horizon", "boundary_settled",
                                                     "boundary_wrong", "origin", "opened_at"), "a gap's opening"),
    "learning_gaps_scope_only_cleared": """CREATE TRIGGER IF NOT EXISTS learning_gaps_scope_only_cleared BEFORE
      UPDATE OF scope_digest, scope_kind, root_digest ON learning_gaps WHEN (NEW.scope_digest IS NOT OLD.scope_digest
        OR NEW.scope_kind IS NOT OLD.scope_kind OR NEW.root_digest IS NOT OLD.root_digest) AND NOT (
        NEW.scope_digest IS NULL AND NEW.scope_kind IS NULL AND NEW.root_digest IS NULL AND NEW.status = 'invalidated')
      BEGIN SELECT RAISE(ABORT,'a gap''s scope is only ever cleared, by the forget that invalidates it'); END""",
    "learning_gaps_moves": _ltransition("learning_gaps", "status", LEARNING_GAP_TRANSITIONS, "a gap"),
    "learning_gaps_reduced_stays": """CREATE TRIGGER IF NOT EXISTS learning_gaps_reduced_stays BEFORE UPDATE OF
      reduced ON learning_gaps WHEN OLD.reduced = 1 AND NEW.reduced != 1
      BEGIN SELECT RAISE(ABORT,'a gap reduced to its summary stays so'); END""",
    "learning_gaps_bounded_json": f"""CREATE TRIGGER IF NOT EXISTS learning_gaps_bounded_json BEFORE INSERT ON
      learning_gaps WHEN {_lnumbers_bad('NEW.next_values', _LEARNING_LIST_MAX)}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_gaps_bounded_json_u": f"""CREATE TRIGGER IF NOT EXISTS learning_gaps_bounded_json_u BEFORE UPDATE OF
      next_values ON learning_gaps WHEN {_lnumbers_bad('NEW.next_values', _LEARNING_LIST_MAX)}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    # an invalidated gap takes every candidate whose lineage holds it (the active one too: none is then active)
    "learning_gaps_invalidate_lineage": """CREATE TRIGGER IF NOT EXISTS learning_gaps_invalidate_lineage AFTER UPDATE
      OF status ON learning_gaps WHEN NEW.status = 'invalidated' AND OLD.status != 'invalidated' BEGIN
        UPDATE learning_candidates SET state = 'invalidated', updated_at = max(updated_at, NEW.invalidated_at)
          WHERE state != 'invalidated' AND EXISTS (SELECT 1 FROM json_each(learning_candidates.lineage) j
            WHERE j.value = NEW.id); END""",
    "learning_gaps_take_their_rows": """CREATE TRIGGER IF NOT EXISTS learning_gaps_take_their_rows AFTER DELETE ON
      learning_gaps BEGIN
        DELETE FROM learning_refs WHERE gap_id = OLD.id;
        DELETE FROM learning_hypotheses WHERE gap_id = OLD.id;
        DELETE FROM learning_experiments WHERE gap_id = OLD.id; END""",
    # ---- learning_refs ----
    "learning_refs_shape": f"""CREATE TRIGGER IF NOT EXISTS learning_refs_shape BEFORE INSERT ON learning_refs
      WHEN NOT ({_LREF_SHAPE}) {_refuse('a learning reference names a record of its kind by its id')}""",
    "learning_refs_name_what_is_held": _lheld(
        "learning_refs", f"NOT EXISTS (SELECT 1 FROM learning_gaps WHERE id = NEW.gap_id) OR NOT ({_LREF_HELD})",
        "a learning reference"),
    "learning_refs_never_rewritten": """CREATE TRIGGER IF NOT EXISTS learning_refs_never_rewritten BEFORE UPDATE ON
      learning_refs BEGIN SELECT RAISE(ABORT,'a learning reference is never rewritten'); END""",
    # ---- learning_hypotheses ----
    "learning_hypotheses_fixed": _lfixed("learning_hypotheses", ("id", "gap_id", "label", "prior", "predictions",
                                                                 "refutation", "created_at"),
                                         "a hypothesis and what it predicted"),
    "learning_hypotheses_moves": _ltransition("learning_hypotheses", "status",
                                              (("open", "held"), ("open", "refuted"), ("open", "dropped"),
                                               ("held", "refuted"), ("held", "dropped")), "a hypothesis"),
    "learning_hypotheses_bounded_json": f"""CREATE TRIGGER IF NOT EXISTS learning_hypotheses_bounded_json BEFORE
      INSERT ON learning_hypotheses WHEN {_lscores_bad('NEW.predictions', LEARNING_EXPERIMENT_KINDS)}
        OR {_lscores_bad('NEW.refutation', LEARNING_EXPERIMENT_KINDS)}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_hypotheses_name_what_is_held": _lheld(
        "learning_hypotheses", "NOT EXISTS (SELECT 1 FROM learning_gaps WHERE id = NEW.gap_id)", "a hypothesis"),
    # ---- learning_experiments ----
    "learning_experiments_fixed": _lfixed("learning_experiments", ("id", "gap_id", "kind", "execution", "verifier",
                                                                   "budget", "cycle_id", "substep", "created_at"),
                                          "an experiment's design"),
    "learning_experiments_written_once": _lonce("learning_experiments", ("cost", "result", "result_word"),
                                                "an experiment's result", stripped=("result",)),
    # a design is only ever dropped, or stripped of a forgotten camera's figures (_lstripped)
    "learning_experiments_design_only_dropped": f"""CREATE TRIGGER IF NOT EXISTS learning_experiments_design_only_dropped
      BEFORE UPDATE OF design ON learning_experiments WHEN NEW.design IS NOT NULL AND NEW.design IS NOT OLD.design
      AND NEW.design IS NOT {_lstripped('OLD.design')}
      BEGIN SELECT RAISE(ABORT,'an experiment''s design is only ever dropped'); END""",
    "learning_experiments_moves": _ltransition("learning_experiments", "state",
                                               (("planned", "running"), ("planned", "stopped"), ("running", "done"),
                                                ("running", "stopped")), "an experiment"),
    "learning_experiments_bounded_json": f"""CREATE TRIGGER IF NOT EXISTS learning_experiments_bounded_json BEFORE
      INSERT ON learning_experiments WHEN {_ljson_bad('NEW.design')} OR {_ljson_bad('NEW.budget')}
        OR {_ljson_bad('NEW.cost')} OR {_ljson_bad('NEW.result')}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_experiments_bounded_json_u": f"""CREATE TRIGGER IF NOT EXISTS learning_experiments_bounded_json_u BEFORE
      UPDATE OF cost, result ON learning_experiments WHEN {_ljson_bad('NEW.cost')} OR {_ljson_bad('NEW.result')}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_experiments_name_what_is_held": _lheld(
        "learning_experiments", "NOT EXISTS (SELECT 1 FROM learning_gaps WHERE id = NEW.gap_id) OR (NEW.cycle_id IS "
        "NOT NULL AND NOT EXISTS (SELECT 1 FROM sleep_cycles WHERE id = NEW.cycle_id))", "an experiment"),
    # ---- learning_candidates ----
    "learning_candidates_fixed": _lfixed("learning_candidates", ("id", "capability", "gap_id", "parent_id",
                                                                 "generation", "lineage", "destination",
                                                                 "created_at"), "a candidate's identity"),
    "learning_candidates_written_once": _lonce("learning_candidates", ("training", "divergence", "test", "rule_word",
                                                                       "reconsider"), "a candidate's test"),
    "learning_candidates_payload_only_dropped": """CREATE TRIGGER IF NOT EXISTS learning_candidates_payload_only_dropped
      BEFORE UPDATE OF payload ON learning_candidates WHEN NEW.payload IS NOT OLD.payload
        AND NOT (NEW.payload IS NULL AND OLD.state = 'rejected' AND NEW.state = 'rejected')
      BEGIN SELECT RAISE(ABORT,'a candidate''s payload is only ever dropped, once it is rejected'); END""",
    "learning_candidates_moves": _ltransition("learning_candidates", "state", LEARNING_CANDIDATE_TRANSITIONS,
                                              "a candidate"),
    "learning_candidates_bounded_json": f"""CREATE TRIGGER IF NOT EXISTS learning_candidates_bounded_json BEFORE INSERT
      ON learning_candidates WHEN {_ljson_bad('NEW.payload')} OR {_ljson_bad('NEW.training')}
        OR {_ljson_bad('NEW.test')} OR {_ljson_bad('NEW.reconsider')}
        OR EXISTS (SELECT 1 FROM json_each(CASE WHEN json_valid(NEW.lineage) THEN NEW.lineage END) j
          WHERE NOT (j.type = 'text' AND {_id4('j.atom', 'lg_')}))
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_candidates_bounded_json_u": f"""CREATE TRIGGER IF NOT EXISTS learning_candidates_bounded_json_u BEFORE
      UPDATE OF training, test, reconsider ON learning_candidates WHEN {_ljson_bad('NEW.training')}
        OR {_ljson_bad('NEW.test')} OR {_ljson_bad('NEW.reconsider')}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    # A candidate rests on a held gap and, with a parent, on a held parent: one generation on, its lineage the parent's
    # gaps and its own (no gap twice); with none, generation 0 and its own gap alone.
    "learning_candidates_name_what_is_held": _lheld(
        "learning_candidates", "NOT EXISTS (SELECT 1 FROM learning_gaps WHERE id = NEW.gap_id) OR (NEW.parent_id IS "
        "NOT NULL AND NOT EXISTS (SELECT 1 FROM learning_candidates WHERE id = NEW.parent_id))", "a candidate"),
    "learning_candidates_lineage": """CREATE TRIGGER IF NOT EXISTS learning_candidates_lineage BEFORE INSERT ON
      learning_candidates WHEN """ + _ldigits_bad("NEW.lineage") + """ OR json_valid(NEW.lineage) AND (
        (SELECT count(DISTINCT j.value) FROM json_each(NEW.lineage) j) != json_array_length(NEW.lineage)
        OR NOT EXISTS (SELECT 1 FROM json_each(NEW.lineage) j WHERE j.value = NEW.gap_id)
        OR (NEW.parent_id IS NULL AND (NEW.generation != 0 OR json_array_length(NEW.lineage) != 1))
        OR (NEW.parent_id IS NOT NULL AND (
          NEW.generation != (SELECT p.generation + 1 FROM learning_candidates p WHERE p.id = NEW.parent_id)
          OR EXISTS (SELECT 1 FROM learning_candidates p, json_each(p.lineage) j WHERE p.id = NEW.parent_id
            AND NOT EXISTS (SELECT 1 FROM json_each(NEW.lineage) k WHERE k.value = j.value))
          OR EXISTS (SELECT 1 FROM json_each(NEW.lineage) k WHERE k.value != NEW.gap_id AND NOT EXISTS (
            SELECT 1 FROM learning_candidates p, json_each(p.lineage) j WHERE p.id = NEW.parent_id
              AND j.value = k.value)))))
      BEGIN SELECT RAISE(ABORT,'a candidate''s lineage is its parent''s and its own gap'); END""",
    "learning_candidates_active_kept": """CREATE TRIGGER IF NOT EXISTS learning_candidates_active_kept BEFORE DELETE ON
      learning_candidates WHEN OLD.state = 'active'
      BEGIN SELECT RAISE(ABORT,'the active candidate is never deleted'); END""",
    # the active candidate invalidated (a forget, live or in a restore's replay): the ledger's last word for its
    # capability becomes a revert decided by `forget`, at the forget's time, so it never says a change is in force
    # when none is
    "learning_candidates_forget_reverts": f"""CREATE TRIGGER IF NOT EXISTS learning_candidates_forget_reverts AFTER
      UPDATE OF state ON learning_candidates WHEN OLD.state = 'active' AND NEW.state = 'invalidated' BEGIN
        INSERT INTO improvement_ledger(capability, level, change, evidence, generalisation, regressions, cost,
          reproducibility, decision, decided_by, created_at)
          VALUES('learning.' || NEW.capability, {_LEDGER_LEVEL_SQL},
            'candidate ' || NEW.id || ' (' || NEW.destination || '): rolled back, what it rested on was forgotten',
            json_object('candidate', NEW.id, 'gap', NEW.gap_id), '{{}}', '{{}}', '{{}}',
            json_object('lineage', json(NEW.lineage)), 'revert', 'forget', NEW.updated_at); END""",
    # ---- learning_uses ----
    "learning_uses_never_rewritten": """CREATE TRIGGER IF NOT EXISTS learning_uses_never_rewritten BEFORE UPDATE ON
      learning_uses BEGIN SELECT RAISE(ABORT,'a use of a candidate is never rewritten'); END""",
    "learning_uses_name_what_is_held": _lheld(
        "learning_uses", "NOT EXISTS (SELECT 1 FROM decisions WHERE id = NEW.decision_id) OR NOT EXISTS (SELECT 1 FROM "
        "learning_traces WHERE id = NEW.trace_id AND decision_id = NEW.decision_id) OR NOT EXISTS (SELECT 1 FROM "
        "learning_candidates WHERE id = NEW.candidate_id)", "a use of a candidate"),
    # ---- learning_policies ----
    "learning_policies_fixed": _lfixed("learning_policies", ("id", "parent_id", "generation", "parameters", "origin",
                                                             "created_at"), "a learning policy's parameters"),
    "learning_policies_written_once": _lonce("learning_policies", ("trial",), "a learning policy's trial"),
    # the prediction and the rejection condition are recorded before the trial (spec section 8), never changed, and
    # dropped only from an edit that failed (spec 15.12: it keeps its parameters and its result)
    "learning_policies_prediction_kept": """CREATE TRIGGER IF NOT EXISTS learning_policies_prediction_kept BEFORE
      UPDATE OF prediction, rejection ON learning_policies WHEN (NEW.prediction IS NOT OLD.prediction
        AND NOT (NEW.prediction IS NULL AND NEW.state = 'failed'))
        OR (NEW.rejection IS NOT OLD.rejection AND NOT (NEW.rejection IS NULL AND NEW.state = 'failed'))
      BEGIN SELECT RAISE(ABORT,'a learning policy''s prediction is recorded before its trial and kept'); END""",
    "learning_policies_tried_after_prediction": """CREATE TRIGGER IF NOT EXISTS learning_policies_tried_after_prediction
      BEFORE UPDATE OF trial ON learning_policies WHEN NEW.trial IS NOT NULL AND OLD.trial IS NULL
        AND (OLD.prediction IS NULL OR OLD.rejection IS NULL)
      BEGIN SELECT RAISE(ABORT,'a learning policy''s prediction is recorded before its trial and kept'); END""",
    "learning_policies_moves": _ltransition("learning_policies", "state", LEARNING_POLICY_TRANSITIONS,
                                            "a learning policy"),
    "learning_policies_bounded_json": f"""CREATE TRIGGER IF NOT EXISTS learning_policies_bounded_json BEFORE INSERT ON
      learning_policies WHEN {_lnumbers_bad('NEW.parameters', _LEARNING_POLICY_MAX)}
        OR {_ljson_bad('NEW.prediction')} OR {_ljson_bad('NEW.rejection')} OR {_ljson_bad('NEW.trial')}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_policies_bounded_json_u": f"""CREATE TRIGGER IF NOT EXISTS learning_policies_bounded_json_u BEFORE UPDATE
      OF trial ON learning_policies WHEN {_ljson_bad('NEW.trial')}
      {_refuse('a learning record holds numbers and fixed words only')}""",
    "learning_policies_name_what_is_held": _lheld(
        "learning_policies", "NEW.parent_id IS NOT NULL AND NOT EXISTS (SELECT 1 FROM learning_policies WHERE id = "
        "NEW.parent_id)", "a learning policy"),
    # ---- what a forget removes, live and in a restore's replay ----
    # a decision goes (an epoch forget): the gaps that named it or a trace of it are invalidated, its traces go
    "learning_decision_forgotten": f"""CREATE TRIGGER IF NOT EXISTS learning_decision_forgotten AFTER DELETE ON
      decisions BEGIN
        {_linvalidate("id IN (SELECT gap_id FROM learning_refs WHERE (kind = 'decision' AND ref = CAST(OLD.id AS TEXT))"
                      " OR (kind = 'trace' AND ref IN (SELECT id FROM learning_traces WHERE decision_id = OLD.id)))")};
        DELETE FROM learning_refs WHERE kind = 'decision' AND ref = CAST(OLD.id AS TEXT);
        DELETE FROM learning_uses WHERE decision_id = OLD.id;
        DELETE FROM learning_traces WHERE decision_id = OLD.id;
        {_lstrip_figures()} END""",
    "learning_question_forgotten": f"""CREATE TRIGGER IF NOT EXISTS learning_question_forgotten AFTER DELETE ON
      pending BEGIN
        {_linvalidate("id IN (SELECT gap_id FROM learning_refs WHERE kind = 'pending' AND ref = CAST(OLD.id AS TEXT))")};
        DELETE FROM learning_refs WHERE kind = 'pending' AND ref = CAST(OLD.id AS TEXT); END""",
    "learning_change_forgotten": f"""CREATE TRIGGER IF NOT EXISTS learning_change_forgotten AFTER DELETE ON
      changepoints BEGIN
        {_linvalidate("id IN (SELECT gap_id FROM learning_refs WHERE kind = 'changepoint' "
                      "AND ref = CAST(OLD.id AS TEXT))")};
        DELETE FROM learning_refs WHERE kind = 'changepoint' AND ref = CAST(OLD.id AS TEXT);
        UPDATE learning_trace_scopes SET judged_change = NULL, judgement = NULL WHERE judged_change = OLD.id; END""",
    # a root no channel holds any more, one kind of a root, a camera or partner forgotten by name
    "learning_root_forgotten": f"""CREATE TRIGGER IF NOT EXISTS learning_root_forgotten BEFORE INSERT ON
      forgotten_roots BEGIN {_lroot_forgotten('NEW.digest', None, 'NEW.forgotten_at')} END""",
    "learning_scope_forgotten": f"""CREATE TRIGGER IF NOT EXISTS learning_scope_forgotten BEFORE INSERT ON
      forgotten_scopes BEGIN {_lroot_forgotten('NEW.digest', 'NEW.kind', 'NEW.forgotten_at')} END""",
    # a derived record that goes (an MCS prediction, a sleep cycle or step) takes the references naming it
    "learning_prediction_gone": """CREATE TRIGGER IF NOT EXISTS learning_prediction_gone AFTER DELETE ON
      mcs_predictions BEGIN DELETE FROM learning_refs WHERE kind = 'mcs_prediction' AND ref = OLD.id; END""",
    "learning_cycle_gone": """CREATE TRIGGER IF NOT EXISTS learning_cycle_gone AFTER DELETE ON sleep_cycles
      BEGIN DELETE FROM learning_refs WHERE kind = 'sleep_cycle' AND ref = OLD.id; END""",
    "learning_step_gone": """CREATE TRIGGER IF NOT EXISTS learning_step_gone AFTER DELETE ON sleep_steps
      BEGIN DELETE FROM learning_refs WHERE kind = 'sleep_step' AND ref = OLD.cycle_id || ':' || OLD.phase || ':'
        || OLD.step; END""",
    "learning_name_forgotten": f"""CREATE TRIGGER IF NOT EXISTS learning_name_forgotten AFTER INSERT ON deletion_log
      WHEN NEW.target_kind IN ('camera','partner') AND NEW.target_id GLOB NEW.target_kind || ':#{'[0-9a-f]' * 16}'
      BEGIN {_lroot_forgotten('substr(NEW.target_id, length(NEW.target_kind) + 3)', 'NEW.target_kind',
                              'NEW.requested_at')} END""",
}
_LEARNING_INDEXES = (
    "CREATE INDEX IF NOT EXISTS learning_traces_decision ON learning_traces(decision_id)",
    "CREATE INDEX IF NOT EXISTS learning_traces_issued ON learning_traces(issued_at)",
    "CREATE INDEX IF NOT EXISTS learning_traces_stratum ON learning_traces(stratum, issued_at)",
    "CREATE INDEX IF NOT EXISTS learning_trace_scopes_root ON learning_trace_scopes(root_digest) "
    "WHERE root_digest IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS learning_trace_scopes_scope ON learning_trace_scopes(scope_digest)",
    # the scopes the label pass of learning/trace.py settle() still has to look at (spec 19.2)
    "CREATE INDEX IF NOT EXISTS learning_trace_scopes_unlabelled ON learning_trace_scopes(trace_id) "
    "WHERE label IS NULL AND scope_kind != 'mechanism'",
    "CREATE UNIQUE INDEX IF NOT EXISTS learning_gaps_one_per_cause ON learning_gaps(capability, stratum, cause) "
    f"WHERE status NOT IN ({_words(LEARNING_GAP_SETTLED)})",
    "CREATE INDEX IF NOT EXISTS learning_gaps_root ON learning_gaps(root_digest) WHERE root_digest IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS learning_refs_target ON learning_refs(kind, ref)",
    "CREATE INDEX IF NOT EXISTS learning_hypotheses_gap ON learning_hypotheses(gap_id)",
    "CREATE INDEX IF NOT EXISTS learning_experiments_gap ON learning_experiments(gap_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS learning_experiments_substep ON learning_experiments(cycle_id, substep) "
    "WHERE cycle_id IS NOT NULL",
    "CREATE INDEX IF NOT EXISTS learning_candidates_gap ON learning_candidates(gap_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS learning_candidates_one_active ON learning_candidates(capability) "
    "WHERE state = 'active'",
    "CREATE INDEX IF NOT EXISTS learning_uses_candidate ON learning_uses(candidate_id)",
    "CREATE INDEX IF NOT EXISTS learning_uses_trace ON learning_uses(trace_id)",
    "CREATE UNIQUE INDEX IF NOT EXISTS learning_policies_one_active ON learning_policies((1)) WHERE state = 'active'",
)


def _lcheck_words(column, words, null=False):
    test = f"{_txt(column)} AND {column} IN ({_words(words)})"
    return f"({column} IS NULL OR ({test}))" if null else f"({test})"


def _lcount(column, null=False):
    test = f"typeof({column}) = 'integer' AND {column} >= 0"
    return f"({column} IS NULL OR ({test}))" if null else f"({test})"


def _lprobability(column, null=False):
    test = f"typeof({column}) IN ('real','integer') AND {column} BETWEEN 0 AND 1"
    return f"({column} IS NULL OR ({test}))" if null else f"({test})"


def _ljsoncol(column, kind, null=True):
    return f"({column} IS NULL OR ({_lcanonical(column, kind)}))" if null else f"({_lcanonical(column, kind)})"


_MIGRATION_28 = """
    -- learning/record.py writes these tables (and, at an adoption or a rollback, one improvement_ledger row each);
    -- nothing else does. Instants are seconds since the epoch (REAL). Empty until learning is turned on.
    CREATE TABLE IF NOT EXISTS learning_traces(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "lt_") + """),
      epoch_digest TEXT NOT NULL CHECK(""" + _digest4("epoch_digest") + """),
      decision_id INTEGER NOT NULL CHECK(typeof(decision_id) = 'integer' AND decision_id >= 1),
      state_version INTEGER NOT NULL CHECK(""" + _lcount("state_version") + """),
      horizon INTEGER NOT NULL CHECK(""" + _lcount("horizon") + """),
      stratum TEXT NOT NULL CHECK(""" + _lcheck_words("stratum", LEARNING_STRATA) + """),
      rule TEXT NOT NULL CHECK(""" + _lcheck_words("rule", LEARNING_RULES) + """),
      candidate_id TEXT CHECK(candidate_id IS NULL OR (""" + _id4("candidate_id", "lc_") + """)),
      features TEXT NOT NULL CHECK(""" + _ljsoncol("features", "array", null=False) + """),
      allowed TEXT NOT NULL CHECK(""" + _ljsoncol("allowed", "object", null=False) + """),
      action TEXT NOT NULL CHECK(""" + _lcheck_words("action", LEARNING_ACTIONS) + """),
      confidence REAL CHECK(""" + _lprobability("confidence", null=True) + """),
      issued_at REAL NOT NULL CHECK(""" + _instant("issued_at") + """),
      outcome TEXT CHECK(outcome IS NULL OR (action = 'ask' AND """ + _lcheck_words(
        "outcome", LEARNING_TRACE_OUTCOMES["ask"]) + """) OR (action = 'test_reference' AND """ + _lcheck_words(
        "outcome", LEARNING_TRACE_OUTCOMES["test_reference"]) + """)),
      outcome_source TEXT CHECK(outcome_source IS NULL OR """ + " OR ".join(
        f"(outcome = '{word}' AND outcome_source IN ({_words(sources)}))" for word, sources in LEARNING_SOURCES.items()
        if word not in LEARNING_SCOPE_OUTCOMES) + """),
      settled_at REAL CHECK(""" + _instant("settled_at", null=True) + """),
      elapsed REAL CHECK(elapsed IS NULL OR (typeof(elapsed) IN ('real','integer') AND elapsed >= 0)),
      references_requested INTEGER CHECK(""" + _lcount("references_requested", null=True) + """),
      questions_asked INTEGER CHECK(""" + _lcount("questions_asked", null=True) + """),
      CHECK((outcome IS NULL) = (outcome_source IS NULL)),
      CHECK(outcome IS NULL OR settled_at IS NOT NULL),
      CHECK((settled_at IS NULL) = (elapsed IS NULL) AND (settled_at IS NULL) = (references_requested IS NULL)
        AND (settled_at IS NULL) = (questions_asked IS NULL)),
      CHECK(settled_at IS NULL OR settled_at >= issued_at),
      CHECK(candidate_id IS NULL OR rule = 'learned-v1'));
    CREATE TABLE IF NOT EXISTS learning_trace_scopes(
      trace_id TEXT NOT NULL CHECK(""" + _id4("trace_id", "lt_") + """),
      scope_digest TEXT NOT NULL CHECK(""" + _digest4("scope_digest") + """),
      scope_kind TEXT NOT NULL CHECK(""" + _lcheck_words("scope_kind", LEARNING_SCOPE_KINDS) + """),
      root_digest TEXT CHECK(root_digest IS NULL OR (""" + _digest4("root_digest") + """)),
      stratum TEXT NOT NULL CHECK(""" + _lcheck_words("stratum", LEARNING_STRATA) + """),
      probability REAL NOT NULL CHECK(""" + _lprobability("probability") + """),
      held INTEGER NOT NULL CHECK(typeof(held) = 'integer' AND held IN (0, 1)),
      outcome TEXT CHECK(""" + _lcheck_words("outcome", LEARNING_SCOPE_OUTCOMES, null=True) + """),
      outcome_source TEXT CHECK(outcome_source IS NULL OR """ + " OR ".join(
        f"(outcome = '{word}' AND outcome_source IN ({_words(LEARNING_SOURCES[word])}))"
        for word in LEARNING_SCOPE_OUTCOMES) + """),
      settled_at REAL CHECK(""" + _instant("settled_at", null=True) + """),
      final_at REAL CHECK(""" + _instant("final_at", null=True) + """),
      judged_change INTEGER CHECK(judged_change IS NULL OR (typeof(judged_change) = 'integer' AND judged_change >= 1)),
      judgement TEXT CHECK(""" + _lcheck_words("judgement", LEARNING_JUDGEMENTS, null=True) + """),
      label TEXT CHECK(""" + _lcheck_words("label", LEARNING_LABELS, null=True) + """),
      labelled_at REAL CHECK(""" + _instant("labelled_at", null=True) + """),
      CHECK(judgement IS NULL OR judged_change IS NOT NULL),
      CHECK((label IS NULL) = (labelled_at IS NULL)),
      CHECK(label IS NULL OR scope_kind != 'mechanism'),
      CHECK((scope_kind = 'mechanism') = (root_digest IS NULL)),
      CHECK((outcome IS NULL) = (outcome_source IS NULL) AND (outcome IS NULL) = (settled_at IS NULL)),
      CHECK(final_at IS NULL OR outcome IS NOT NULL),
      PRIMARY KEY(trace_id, scope_digest));
    CREATE TABLE IF NOT EXISTS learning_gaps(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "lg_") + """),
      capability TEXT NOT NULL CHECK(""" + _lcheck_words("capability", LEARNING_CAPABILITIES) + """),
      stratum TEXT NOT NULL CHECK(""" + _lcheck_words("stratum", LEARNING_STRATA) + """),
      scope_digest TEXT CHECK(scope_digest IS NULL OR (""" + _digest4("scope_digest") + """)),
      scope_kind TEXT CHECK(""" + _lcheck_words("scope_kind", LEARNING_SCOPE_KINDS, null=True) + """),
      root_digest TEXT CHECK(root_digest IS NULL OR (""" + _digest4("root_digest") + """)),
      cause TEXT NOT NULL CHECK(""" + _lcheck_words("cause", LEARNING_CAUSES) + """),
      boundary_state_version INTEGER NOT NULL CHECK(""" + _lcount("boundary_state_version") + """),
      boundary_horizon INTEGER NOT NULL CHECK(""" + _lcount("boundary_horizon") + """),
      boundary_settled INTEGER NOT NULL CHECK(""" + _lcount("boundary_settled") + """),
      boundary_wrong INTEGER NOT NULL CHECK(""" + _lcount("boundary_wrong") + """),
      status TEXT NOT NULL CHECK(""" + _lcheck_words("status", LEARNING_GAP_STATUSES) + """),
      origin TEXT NOT NULL CHECK(""" + _lcheck_words("origin", LEARNING_ORIGINS) + """),
      next_word TEXT CHECK(""" + _lcheck_words("next_word", LEARNING_NEXT_WORDS, null=True) + """),
      next_values TEXT CHECK(""" + _ljsoncol("next_values", "array") + """),
      reduced INTEGER NOT NULL DEFAULT 0 CHECK(reduced IN (0, 1)),
      opened_at REAL NOT NULL CHECK(""" + _instant("opened_at") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= opened_at),
      invalidated_at REAL CHECK(""" + _instant("invalidated_at", null=True) + """),
      CHECK((scope_digest IS NULL) = (scope_kind IS NULL)),
      CHECK(scope_kind IS NULL OR (scope_kind = 'mechanism') = (root_digest IS NULL)),
      CHECK(scope_kind IS NOT NULL OR root_digest IS NULL),
      CHECK(next_values IS NULL OR next_word IS NOT NULL),
      CHECK((status = 'invalidated') = (invalidated_at IS NOT NULL)),
      CHECK(reduced = 0 OR status IN (""" + _words(LEARNING_GAP_SETTLED) + """)),
      CHECK(status != 'invalidated' OR (scope_digest IS NULL AND scope_kind IS NULL AND root_digest IS NULL)));
    CREATE TABLE IF NOT EXISTS learning_refs(
      gap_id TEXT NOT NULL CHECK(""" + _id4("gap_id", "lg_") + """),
      kind TEXT NOT NULL CHECK(""" + _lcheck_words("kind", LEARNING_REF_KINDS) + """),
      ref TEXT NOT NULL CHECK(""" + _txt("ref") + """ AND length(ref) BETWEEN 1 AND 166),
      PRIMARY KEY(gap_id, kind, ref));
    CREATE TABLE IF NOT EXISTS learning_hypotheses(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "lh_") + """),
      gap_id TEXT NOT NULL CHECK(""" + _id4("gap_id", "lg_") + """),
      label TEXT NOT NULL CHECK(""" + _lcheck_words("label", LEARNING_HYPOTHESIS_LABELS) + """),
      prior REAL NOT NULL CHECK(""" + _lprobability("prior") + """),
      predictions TEXT NOT NULL CHECK(""" + _ljsoncol("predictions", "object", null=False) + """),
      refutation TEXT NOT NULL CHECK(""" + _ljsoncol("refutation", "object", null=False) + """),
      posterior REAL CHECK(""" + _lprobability("posterior", null=True) + """),
      status TEXT NOT NULL CHECK(""" + _lcheck_words("status", LEARNING_HYPOTHESIS_STATUSES) + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= created_at));
    CREATE TABLE IF NOT EXISTS learning_experiments(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "le_") + """),
      gap_id TEXT NOT NULL CHECK(""" + _id4("gap_id", "lg_") + """),
      kind TEXT NOT NULL CHECK(""" + _lcheck_words("kind", LEARNING_EXPERIMENT_KINDS) + """),
      execution TEXT NOT NULL CHECK(""" + _lcheck_words("execution", LEARNING_EXECUTIONS) + """),
      design TEXT CHECK(""" + _ljsoncol("design", "object") + """),
      verifier TEXT NOT NULL CHECK(""" + _lcheck_words("verifier", LEARNING_VERIFIERS) + """),
      budget TEXT NOT NULL CHECK(""" + _ljsoncol("budget", "object", null=False) + """),
      cost TEXT CHECK(""" + _ljsoncol("cost", "object") + """),
      result TEXT CHECK(""" + _ljsoncol("result", "object") + """),
      result_word TEXT CHECK(""" + _lcheck_words("result_word", LEARNING_RESULT_WORDS, null=True) + """),
      state TEXT NOT NULL CHECK(""" + _lcheck_words("state", LEARNING_EXPERIMENT_STATES) + """),
      cycle_id TEXT CHECK(cycle_id IS NULL OR (""" + _id4("cycle_id", "slc_") + """)),
      substep INTEGER CHECK(substep IS NULL OR (typeof(substep) = 'integer' AND substep >= 1)),
      cursor INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("cursor") + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= created_at),
      finished_at REAL CHECK(""" + _instant("finished_at", null=True) + """),
      CHECK((cycle_id IS NULL) = (substep IS NULL)),
      CHECK((state IN ('done','stopped')) = (finished_at IS NOT NULL)),
      CHECK(result_word IS NULL OR state IN ('done','stopped')));
    CREATE TABLE IF NOT EXISTS learning_candidates(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "lc_") + """),
      capability TEXT NOT NULL CHECK(""" + _lcheck_words("capability", LEARNING_CAPABILITIES) + """),
      gap_id TEXT NOT NULL CHECK(""" + _id4("gap_id", "lg_") + """),
      parent_id TEXT CHECK(parent_id IS NULL OR (""" + _id4("parent_id", "lc_") + """)),
      generation INTEGER NOT NULL CHECK(""" + _lcount("generation") + """),
      lineage TEXT NOT NULL CHECK(""" + _ljsoncol("lineage", "array", null=False) + """),
      destination TEXT NOT NULL CHECK(""" + _lcheck_words("destination", LEARNING_DESTINATIONS) + """),
      payload TEXT CHECK(""" + _ljsoncol("payload", "object") + """),
      training TEXT CHECK(""" + _ljsoncol("training", "object") + """),
      divergence REAL CHECK(divergence IS NULL OR (typeof(divergence) IN ('real','integer') AND divergence >= 0)),
      test TEXT CHECK(""" + _ljsoncol("test", "object") + """),
      rule_word TEXT CHECK(""" + _lcheck_words("rule_word", LEARNING_RULE_WORDS, null=True) + """),
      reconsider TEXT CHECK(""" + _ljsoncol("reconsider", "object") + """),
      state TEXT NOT NULL CHECK(""" + _lcheck_words("state", LEARNING_CANDIDATE_STATES) + """),
      decided_by TEXT CHECK(""" + _lcheck_words("decided_by", LEARNING_DECIDED_BY, null=True) + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= created_at),
      decided_at REAL CHECK(""" + _instant("decided_at", null=True) + """),
      CHECK((decided_by IS NULL) = (decided_at IS NULL)),
      CHECK(state NOT IN ('eligible','active','rolled_back','superseded') OR rule_word = 'eligible'),
      CHECK(state != 'rejected' OR rule_word IN ('rejected','abstained')),
      CHECK(state NOT IN ('active','rolled_back') OR decided_by IS NOT NULL),
      CHECK(state != 'active' OR destination IN (""" + _words(LEARNING_ACTIVE_DESTINATIONS) + """)),
      CHECK(destination != 'adapter' OR decided_by IS NULL OR decided_by = 'harness_owner'));
    CREATE TABLE IF NOT EXISTS learning_uses(
      decision_id INTEGER PRIMARY KEY CHECK(typeof(decision_id) = 'integer' AND decision_id >= 1),
      candidate_id TEXT NOT NULL CHECK(""" + _id4("candidate_id", "lc_") + """),
      trace_id TEXT NOT NULL CHECK(""" + _id4("trace_id", "lt_") + """),
      rules_action TEXT NOT NULL CHECK(""" + _lcheck_words("rules_action", LEARNING_ACTIONS) + """),
      taken_action TEXT NOT NULL CHECK(""" + _lcheck_words("taken_action", LEARNING_ACTIONS) + """),
      at REAL NOT NULL CHECK(""" + _instant("at") + """),
      pending_id INTEGER CHECK(pending_id IS NULL OR (typeof(pending_id) = 'integer' AND pending_id >= 1)),
      CHECK(rules_action != taken_action));
    CREATE TABLE IF NOT EXISTS learning_policies(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "lp_") + """),
      parent_id TEXT CHECK(parent_id IS NULL OR (""" + _id4("parent_id", "lp_") + """)),
      generation INTEGER NOT NULL CHECK(""" + _lcount("generation") + """),
      parameters TEXT NOT NULL CHECK(""" + _ljsoncol("parameters", "array", null=False) + """),
      origin TEXT NOT NULL CHECK(""" + _lcheck_words("origin", LEARNING_POLICY_ORIGINS) + """),
      prediction TEXT CHECK(""" + _ljsoncol("prediction", "object") + """),
      rejection TEXT CHECK(""" + _ljsoncol("rejection", "object") + """),
      trial TEXT CHECK(""" + _ljsoncol("trial", "object") + """),
      state TEXT NOT NULL CHECK(""" + _lcheck_words("state", LEARNING_POLICY_STATES) + """),
      decided_by TEXT CHECK(""" + _lcheck_words("decided_by", LEARNING_POLICY_DECIDED_BY, null=True) + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= created_at),
      decided_at REAL CHECK(""" + _instant("decided_at", null=True) + """),
      CHECK((decided_by IS NULL) = (decided_at IS NULL)),
      CHECK(state != 'active' OR decided_by IS NOT NULL),
      CHECK((parent_id IS NULL) = (generation = 0)));
    """ + ";\n".join(_LEARNING_INDEXES) + ";\n" + "".join(
    _sleep_never_replaced(table, key, what) for table, key, what in (
        ("learning_traces", ("id",), "a trace"), ("learning_trace_scopes", ("trace_id", "scope_digest"), "a scope of a trace"),
        ("learning_gaps", ("id",), "a gap"), ("learning_refs", ("gap_id", "kind", "ref"), "a learning reference"),
        ("learning_hypotheses", ("id",), "a hypothesis"), ("learning_experiments", ("id",), "an experiment"),
        ("learning_candidates", ("id",), "a candidate"), ("learning_uses", ("decision_id",), "a use of a candidate"),
        ("learning_policies", ("id",), "a learning policy"))) + "\n" + ";\n".join(_TRIGGERS_28.values()) + """;
    -- No reference column of a learning table may name an imagined record or an artifact (as schema._NO_IMAGINED).
    """ + ";\n".join(_no_imagined_triggers(_NO_IMAGINED_LEARNING).values()) + ";\n" + ";\n".join(
    _no_artifact_triggers(_NO_IMAGINED_LEARNING).values()) + ";\n" + _REBUILD_LEDGER_28

# NERVOUS wave W1 (SPEC 4.2): the owner's grants, the daily usage of each, and the references that let a forget reach
# what derives from it. The words are nervous/vocab.py's, written out here (the instance imports nothing of the nervous
# package, SPEC 2.2 R2); tests/nervous/test_nervous_schema.py::test_sql_mirrors_python keeps both equal. The tables are
# empty until the owner writes a grant (`nsf nervous grant ...`, nervous/grants.py, their only writer besides a
# restore's carry, nervous/record.carry). A later wave appends its own migration constant; tests name the constants,
# never the numbers (SPEC 4.1).
NERVOUS_W1_TABLES = ("nervous_grants", "nervous_usage", "nervous_refs")
NERVOUS_ENVIRONMENT_KINDS = ("web", "terminal", "files", "service", "desktop", "mobile")       # vocab.ENVIRONMENT_KINDS
NERVOUS_SCOPE_KINDS = {"web": ("domain",), "terminal": ("command_family",), "files": ("path_prefix",),
                       "service": ("mcp_server", "http_host"), "desktop": ("application",),
                       "mobile": ("android_package",)}                                          # vocab.SCOPE_KINDS
NERVOUS_RISK_CLASSES = ("observe", "reversible", "persistent", "outward", "irreversible")      # vocab.RISK_CLASSES
NERVOUS_GRANT_ORIGINS = ("console", "cli", "voice", "pocket", "pocket-voice", "owner")         # vocab.GRANT_ORIGINS
NERVOUS_GRANT_WRITERS = ("owner_cli", "owner_setup", "owner_console")                         # vocab.GRANT_WRITERS
NERVOUS_GRANT_REVOKERS = ("owner_cli", "kill_switch", "owner_console")                        # vocab.GRANT_REVOKERS
# The words version 29 created the table with (its migration text stays as it ran); version 41 adds "owner_console"
_W1_GRANT_WRITERS, _W1_GRANT_REVOKERS = ("owner_cli", "owner_setup"), ("owner_cli", "kill_switch")
# vocab.GRANT_BUDGET_KEYS, each with its largest value (SPEC 4.2)
NERVOUS_GRANT_BUDGET = {"tasks_per_day": 1000, "operations_per_day": 100000, "outward_per_day": 1000}
NERVOUS_REF_OWNERS = ("episode", "skill", "policy", "request")                                # vocab.REF_OWNERS
NERVOUS_REF_KINDS = ("task", "event", "episode", "skill", "pending", "ledger", "device", "grant", "policy",
                     "percept")                                                               # vocab.REF_KINDS
NERVOUS_ID_PREFIXES = {"grant": "ng_", "episode": "ne_", "skill": "nk_", "trial": "nt_", "policy": "np_",
                       "request": "nq_", "capture": "nc_", "review": "nv_"}                   # vocab.ID_PREFIXES
_NERVOUS_DETAIL_MAX = 4096          # bytes of a grant's detail
_NERVOUS_UUID = "-".join("[0-9a-f]" * n for n in (8, 4, 4, 4, 12))


def _digest64(column):
    """SQL: `column` is a 64-hex digest (sha256). `_digest4` (16 hex) is used only for a device digest
    (AMENDMENTS B1)."""
    return f"{_txt(column)} AND length({column}) = 64 AND {column} NOT GLOB '*[^0-9a-f]*'"


def _njson(column, cap_bytes, kind=None):
    """SQL: `column` is valid JSON text of at most `cap_bytes` bytes (a cap each column states, AMENDMENTS B1), of the
    JSON type `kind` when given. json_type is read only once json_valid holds (it raises on malformed text)."""
    shape = f" AND json_type({column}) = '{kind}'" if kind else ""
    return (f"CASE WHEN {_txt(column)} AND json_valid({column}) THEN length(CAST({column} AS BLOB)) <= {cap_bytes}"
            f"{shape} ELSE 0 END")


def _nbit(column):
    return f"typeof({column}) = 'integer' AND {column} IN (0, 1)"


def _nrowid(expr):
    """SQL: `expr` is the decimal text of a row id (an event, a pending question, a ledger row): 1 to 19 digits, no
    leading zero."""
    return f"(length({expr}) BETWEEN 1 AND 19 AND {expr} GLOB '[1-9]*' AND {expr} NOT GLOB '*[^0-9]*')"


# What a reference of each kind looks like (nervous_refs.ref): a task's uuid, a row id, a nervous id or a digest.
_NREF_SHAPE = " OR ".join((
    f"(kind = 'task' AND ref GLOB '{_NERVOUS_UUID}' AND length(ref) = 36)",
    *(f"(kind = '{k}' AND {_nrowid('ref')})" for k in ("event", "pending", "ledger")),
    *(f"(kind = '{k}' AND {_id4('ref', NERVOUS_ID_PREFIXES[k])})" for k in ("episode", "skill", "grant", "policy")),
    f"(kind = 'device' AND {_digest4('ref')})",
    f"(kind = 'percept' AND {_digest64('ref')})"))
_NREF_OWNER = " OR ".join(f"(owner_kind = '{k}' AND {_id4('owner_id', NERVOUS_ID_PREFIXES[k])})"
                          for k in NERVOUS_REF_OWNERS)
_NGRANT_COLUMNS = ("id", "device", "environment", "scope_kind", "scope_value", "risk_max", "origins", "network",
                   "live_session", "budget", "detail", "created_at", "created_by", "expires_at", "note")
_NORIGINS = "(CASE WHEN json_valid(NEW.origins) AND json_type(NEW.origins) = 'array' THEN NEW.origins END)"
_NBUDGET = "(CASE WHEN json_valid(NEW.budget) AND json_type(NEW.budget) = 'object' THEN NEW.budget END)"
_NBUDGET_MOST = "CASE t.key " + " ".join(f"WHEN '{k}' THEN {n}" for k, n in NERVOUS_GRANT_BUDGET.items()) + " END"

_MIGRATION_NERVOUS_W1 = """
    -- The owner's grants: what the agent may do, where, up to which risk, from which origins, within which daily
    -- budgets, until when. Written by nervous/grants.py only; a revocation is written once and nothing else changes.
    CREATE TABLE IF NOT EXISTS nervous_grants(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", NERVOUS_ID_PREFIXES["grant"]) + """),
      device TEXT NOT NULL CHECK(device = 'home' OR (""" + _digest4("device") + """)),
      environment TEXT NOT NULL CHECK(""" + _lcheck_words("environment", NERVOUS_ENVIRONMENT_KINDS) + """),
      scope_kind TEXT NOT NULL CHECK(""" + " OR ".join(
    f"(environment = '{e}' AND scope_kind IN ({_words(k)}))" for e, k in NERVOUS_SCOPE_KINDS.items()) + """),
      scope_value TEXT NOT NULL CHECK(""" + _txt("scope_value") + """ AND length(scope_value) BETWEEN 1 AND 400),
      risk_max TEXT NOT NULL CHECK(""" + _lcheck_words("risk_max", NERVOUS_RISK_CLASSES) + """),
      origins TEXT NOT NULL CHECK(""" + _njson("origins", 256, "array") + """),
      network INTEGER NOT NULL CHECK(""" + _nbit("network") + """),
      live_session INTEGER NOT NULL CHECK(""" + _nbit("live_session") + """),
      budget TEXT NOT NULL CHECK(""" + _njson("budget", 512, "object") + """),
      detail TEXT CHECK(detail IS NULL OR (""" + _njson("detail", _NERVOUS_DETAIL_MAX, "object") + """)),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      created_by TEXT NOT NULL CHECK(""" + _lcheck_words("created_by", _W1_GRANT_WRITERS) + """),
      expires_at REAL CHECK(expires_at IS NULL OR (""" + _instant("expires_at") + """ AND expires_at > created_at)),
      revoked_at REAL CHECK(revoked_at IS NULL OR (""" + _instant("revoked_at") + """ AND revoked_at >= created_at)),
      revoked_by TEXT CHECK(""" + _lcheck_words("revoked_by", _W1_GRANT_REVOKERS, null=True) + """),
      note TEXT CHECK(note IS NULL OR (""" + _txt("note") + """ AND length(note) <= 200)),
      CHECK((revoked_at IS NULL) = (revoked_by IS NULL)),
      CHECK(network = 0 OR environment IN ('terminal','service')),
      CHECK(live_session = 0 OR environment = 'desktop'));
    CREATE INDEX IF NOT EXISTS nervous_grants_live ON nervous_grants(device, environment) WHERE revoked_at IS NULL;
    CREATE TRIGGER IF NOT EXISTS nervous_grants_bounded_json BEFORE INSERT ON nervous_grants WHEN
      """ + _NORIGINS + """ IS NULL OR json_array_length(""" + _NORIGINS + """) NOT BETWEEN 1 AND 6
      OR EXISTS (SELECT 1 FROM json_each(""" + _NORIGINS + """) t WHERE t.type != 'text'
        OR t.atom NOT IN (""" + _words(NERVOUS_GRANT_ORIGINS) + """))
      OR (SELECT count(DISTINCT t.atom) FROM json_each(""" + _NORIGINS + """) t)
        != json_array_length(""" + _NORIGINS + """)
      OR """ + _NBUDGET + """ IS NULL
      OR (SELECT count(DISTINCT t.key) FROM json_each(""" + _NBUDGET + """) t) != """ + str(
    len(NERVOUS_GRANT_BUDGET)) + """
      OR (SELECT count(*) FROM json_each(""" + _NBUDGET + """) t) != """ + str(len(NERVOUS_GRANT_BUDGET)) + """
      OR EXISTS (SELECT 1 FROM json_each(""" + _NBUDGET + """) t WHERE t.key NOT IN (""" + _words(
    NERVOUS_GRANT_BUDGET) + """) OR t.type != 'integer' OR t.atom < 0 OR t.atom > """ + _NBUDGET_MOST + """)
      """ + _lrefuse("a grant's origins, budget and detail are bounded JSON of the fixed words") + """;
    -- Fixed columns refuse an UPDATE only: a restore's carry (nervous/record.carry, AMENDMENTS B4) deletes the copy's
    -- grants and inserts the live file's rows verbatim, so DELETE and INSERT stay allowed.
    """ + _lfixed("nervous_grants", _NGRANT_COLUMNS, "a grant") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_grants_revoked_once BEFORE UPDATE OF revoked_at, revoked_by ON nervous_grants
      WHEN OLD.revoked_at IS NOT NULL AND (NEW.revoked_at IS NOT OLD.revoked_at OR NEW.revoked_by IS NOT OLD.revoked_by)
      """ + _lrefuse("a grant is revoked once, and never un-revoked") + """;
    """ + _sleep_never_replaced("nervous_grants", ("id",), "a grant") + """
    -- Daily accounting per grant (UTC day), written by nervous/record.charge in the decision's transaction. A count
    -- never goes down: a budget spent today stays spent.
    CREATE TABLE IF NOT EXISTS nervous_usage(
      day TEXT NOT NULL CHECK(""" + _txt("day") + """ AND day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
        AND date(day) IS day),
      grant_id TEXT NOT NULL CHECK(""" + _id4("grant_id", NERVOUS_ID_PREFIXES["grant"]) + """),
      tasks INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("tasks") + """),
      operations INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("operations") + """),
      outward INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("outward") + """),
      PRIMARY KEY(day, grant_id));
    CREATE TRIGGER IF NOT EXISTS nervous_usage_names_a_grant BEFORE INSERT ON nervous_usage
      WHEN NOT EXISTS (SELECT 1 FROM nervous_grants WHERE id = NEW.grant_id)
      """ + _lrefuse("usage is counted for a grant this individual holds") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_usage_never_decreases BEFORE UPDATE ON nervous_usage
      WHEN NEW.tasks < OLD.tasks OR NEW.operations < OLD.operations OR NEW.outward < OLD.outward
      """ + _lrefuse("a day's usage never goes down") + """;
    """ + _sleep_never_replaced("nervous_usage", ("day", "grant_id"), "a day of usage") + """
    -- What a row of the nervous record derives from (an episode's task, a skill's episodes, ...), so that a forget
    -- reaches it. Goes with its owner row; a reference whose owner row is gone is removed by record.purge_orphans.
    CREATE TABLE IF NOT EXISTS nervous_refs(
      owner_kind TEXT NOT NULL CHECK(""" + _lcheck_words("owner_kind", NERVOUS_REF_OWNERS) + """),
      owner_id TEXT NOT NULL CHECK(""" + _txt("owner_id") + """ AND length(owner_id) BETWEEN 1 AND 64
        AND (""" + _NREF_OWNER + """)),
      kind TEXT NOT NULL CHECK(""" + _lcheck_words("kind", NERVOUS_REF_KINDS) + """),
      ref TEXT NOT NULL CHECK(""" + _txt("ref") + """ AND length(ref) BETWEEN 1 AND 166 AND (""" + _NREF_SHAPE + """)),
      PRIMARY KEY(owner_kind, owner_id, kind, ref));
    CREATE INDEX IF NOT EXISTS nervous_refs_ref ON nervous_refs(kind, ref);
    """ + _sleep_never_replaced("nervous_refs", ("owner_kind", "owner_id", "kind", "ref"), "a nervous reference")

# NERVOUS wave W2 (SPEC 4.3, AMENDMENTS A3, B1-B3, D3, E1, E2): the action task through `web_tasks` (mode `act`, status
# `acting`), and the episodes, steps, percept summaries and routing statistics nervous/record.py writes. The words are
# nervous/vocab.py's, written out here as W1's are (tests/nervous/test_nervous_schema_30.py::test_sql_mirrors_python).
NERVOUS_W2_TABLES = ("nervous_episodes", "nervous_steps", "nervous_percepts", "nervous_routes")
NERVOUS_VERBS = ("discover", "navigate", "select", "create", "edit", "organize", "transform", "communicate",
                 "verify")                                                                      # vocab.VERBS
NERVOUS_LEVELS = ("api", "cli", "structure", "vision", "input")                                # vocab.LEVELS
NERVOUS_OPERATIONS = {
    "api": ("mcp_list", "mcp_call", "http_get", "http_post", "http_put", "http_patch", "http_delete"),
    "cli": ("run", "read_file", "list_dir", "write_file", "make_dir", "move_path", "remove_path"),
    "structure": ("read", "navigate", "click", "fill", "select_option", "check", "uncheck", "press", "focus",
                  "do_action", "set_text"),
    "vision": ("locate",),
    "input": ("pointer_click", "pointer_move", "key_press", "type_text", "scroll", "touch_tap", "touch_swipe"),
}                                                                                               # vocab.OPERATIONS
NERVOUS_EPISODE_ORIGINS = ("task", "exploration", "delegated")                                 # vocab.EPISODE_ORIGINS
NERVOUS_EPISODE_OUTCOMES = ("verified", "unverified", "failed", "refused", "cancelled",
                            "exhausted")                                                        # vocab.EPISODE_OUTCOMES
NERVOUS_CHANNELS = ("independent", "same_channel", "none")                                     # vocab.CHANNELS
NERVOUS_STEP_DECISIONS = ("allowed", "refused")                                                # vocab.STEP_DECISIONS
NERVOUS_STEP_RESULTS = ("performed", "error", "not_performed", "performing")                   # vocab.STEP_RESULTS
NERVOUS_VERDICTS = ("pass", "fail", "unknown")                                                 # vocab.VERDICTS
NERVOUS_RECOVERY_RUNGS = ("retry_same", "switch_level", "reperceive", "replan", "give_up")     # vocab.RECOVERY_RUNGS
NERVOUS_GIVE_UP_REASONS = ("budget_steps", "budget_seconds", "budget_tokens", "budget_rounds", "refused_repeatedly",
                           "same_failure_twice", "ladder_exhausted", "no_plan", "no_level", "settings_unreadable",
                           "halted", "grant_revoked", "environment_lost", "model_unavailable",
                           "interrupted_action")                                               # vocab.GIVE_UP_REASONS
NERVOUS_REFUSALS = ("halted", "settings_unreadable", "cancelled", "no_grant", "grant_expired", "device_not_granted",
                    "origin_not_granted", "out_of_scope", "verb_not_in_plan", "how_not_in_verb", "value_not_in_plan",
                    "risk_above_verb", "risk_above_objective", "risk_above_grant", "network_not_granted",
                    "live_session_not_granted", "budget_task", "budget_day", "level_unavailable",
                    "sandbox_unavailable", "secret_unknown", "secret_not_granted")             # vocab.REFUSALS
# Why an episode's ceiling is what it is (ruling R-8): the objective's cues alone, or a change cue raised to `outward`
# because the objective names the place of a live remote grant (nervous/intake.py computes it once, at submission).
NERVOUS_CEILING_REASONS = ("cue", "cue_and_granted_place")                                  # vocab.CEILING_REASONS
# An episode's reason: a give-up reason or a refusal (the two share `halted` and `settings_unreadable`; ruling R-3).
NERVOUS_EPISODE_REASONS = tuple(dict.fromkeys(NERVOUS_GIVE_UP_REASONS + NERVOUS_REFUSALS))
# web_tasks from version 30 (webcortex/types.py TASK_MODES, TASK_STATES): research modes, gap_resolution and `act`;
# the statuses with `acting` after `synthesizing`. An action task only ever holds ACT_STATUSES.
WEB_TASK_MODES_30 = ("quick_lookup", "deep_research", "continuous", "comparative", "scientific", "technical",
                     "change_detection", "fact_verification", "gap_resolution", "act")
WEB_TASK_STATES_30 = ("queued", "discovering", "reading", "evaluating", "synthesizing", "acting", "completed",
                      "partial", "failed", "cancelled")
WEB_TASK_ACT_STATES = ("queued", "acting", "completed", "partial", "failed", "cancelled")
_WEB_TASK_COLUMNS = ("id", "objective", "mode", "status", "stage", "origin", "family", "parent_id", "budget", "usage",
                     "checkpoint", "result", "error", "executed_on", "created_at", "updated_at", "started_at",
                     "finished_at", "cancel_requested", "lease_holder", "lease_expires_at")
# Version 6's statement, the two lists widened and the two table CHECKs added: nothing else differs (AMENDMENTS E1;
# test_web_tasks_rebuild_keeps_every_index_and_trigger).
_WEB_TASKS_30 = """CREATE TABLE web_tasks(
      id TEXT PRIMARY KEY CHECK(length(id) BETWEEN 1 AND 64),
      objective TEXT NOT NULL CHECK(length(objective) BETWEEN 1 AND 2000),
      mode TEXT NOT NULL CHECK(mode IN ('quick_lookup','deep_research','continuous','comparative','scientific',
        'technical','change_detection','fact_verification','gap_resolution','act')),
      status TEXT NOT NULL CHECK(status IN ('queued','discovering','reading','evaluating','synthesizing','acting',
        'completed','partial','failed','cancelled')),
      stage TEXT, origin TEXT NOT NULL, family TEXT, parent_id TEXT,
      budget TEXT NOT NULL DEFAULT '{}', usage TEXT NOT NULL DEFAULT '{}', checkpoint TEXT, result TEXT,
      error TEXT, executed_on TEXT,
      created_at REAL NOT NULL, updated_at REAL NOT NULL, started_at REAL, finished_at REAL,
      cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0,1)),
      lease_holder TEXT, lease_expires_at REAL,
      CHECK(status <> 'acting' OR mode = 'act'),
      CHECK(mode <> 'act' OR status IN ('queued','acting','completed','partial','failed','cancelled')))"""
# The rebuild, as _REBUILD_LEDGER_28: every row copied with its rowid, in rowid order, then both indexes and all four
# triggers of the table as versions 6, 17 and 20 made them (the trigger statements are NO_IMAGINED_TRIGGERS' and
# NO_ARTIFACT_TRIGGERS', so ensure_triggers finds them current). The copy runs before the triggers exist again: the
# rows are the file's own and are kept as they are.
_REBUILD_WEB_TASKS_30 = (
    "DROP TABLE IF EXISTS temp.web_tasks_30;\n"
    "CREATE TEMP TABLE web_tasks_30 AS SELECT rowid AS rowid_30, * FROM main.web_tasks;\n"
    "DROP TABLE main.web_tasks;\n" + _WEB_TASKS_30 + ";\n"
    f"INSERT INTO main.web_tasks(rowid, {', '.join(_WEB_TASK_COLUMNS)}) SELECT rowid_30, "
    f"{', '.join(_WEB_TASK_COLUMNS)} FROM temp.web_tasks_30 ORDER BY rowid_30;\n"
    "DROP TABLE temp.web_tasks_30;\n"
    "CREATE INDEX web_tasks_status ON web_tasks(status, updated_at);\n"
    "CREATE INDEX web_tasks_family ON web_tasks(family, created_at);\n"
    + ";\n".join(NO_IMAGINED_TRIGGERS[f"web_tasks_no_imagined_{w}"] for w in "iu") + ";\n"
    + ";\n".join(NO_ARTIFACT_TRIGGERS[f"web_tasks_no_artifact_{w}"] for w in "iu") + ";\n")
_NERVOUS_INTENTION_MAX = 1024       # bytes of a step's intention (an object of at most 200 characters, redacted)
_NERVOUS_ARGS_MAX = 2048            # bytes of a step's arguments (SPEC 4.3)
_NERVOUS_PREDICATES_MAX = 16384     # bytes of a step's predicate list (at most 32 predicates, section 7.5)
_NERVOUS_SUMMARY_MAX = 65536        # bytes of a percept summary (SPEC 4.6)
_NERVOUS_POLICY_MAX = 4096          # bytes of a non-default policy's canonical JSON


def _nclass(column):
    """SQL: `column` is a class id (an environment class or an intent class): the first 16 hex of a sha256."""
    return f"{_txt(column)} AND length(CAST({column} AS BLOB)) = 16 AND {column} NOT GLOB '*[^0-9a-f]*'"


def _ndevice(column):
    """SQL: `column` is `home` or a device digest (16 hex, webcortex.nodes.device_digest)."""
    return f"({column} = 'home' OR ({_digest4(column)}))"


def _ncount(column):
    return f"typeof({column}) IN ('real','integer') AND {column} >= 0"


def _nunreferenced(digest):
    """SQL: no step, episode or reference names the percept digest `digest` any more."""
    return (f"NOT EXISTS (SELECT 1 FROM nervous_steps WHERE before_digest = {digest} OR after_digest = {digest}) "
            f"AND NOT EXISTS (SELECT 1 FROM nervous_episodes WHERE initial_digest = {digest} "
            f"OR final_digest = {digest}) "
            f"AND NOT EXISTS (SELECT 1 FROM nervous_refs WHERE kind = 'percept' AND ref = {digest})")


def _nrelease(*digests):
    """SQL statements: the percept summaries among `digests` that nothing names any more go (AMENDMENTS E2: a summary
    goes by trigger when its last reference goes; no sweep is relied on)."""
    return " ".join(f"DELETE FROM nervous_percepts WHERE digest = {d} AND {_nunreferenced(d)};" for d in digests)


_NVERBS = "(CASE WHEN json_valid(NEW.verbs) AND json_type(NEW.verbs) = 'array' THEN NEW.verbs END)"
_NINTENTION = ("(CASE WHEN json_valid(NEW.intention) AND json_type(NEW.intention) = 'object' THEN NEW.intention "
               "END)")
_NLIST = "(CASE WHEN json_valid(NEW.{c}) AND json_type(NEW.{c}) = 'array' THEN NEW.{c} END)"
_NEPISODE_FIXED = ("id", "task_id", "origin", "device", "environment", "objective_digest", "ceiling",
                   "ceiling_reason", "initial_digest", "started_at")
_NEPISODE_SETTLED = ("outcome", "channel", "final_digest", "finished_at")
_NSTEP_FIXED = ("episode_id", "n", "intention", "level", "op", "target", "args", "risk", "grant_id", "decision",
                "refusal", "predicates", "before_digest", "device", "at")
_NPERCEPT_FIXED = ("digest", "environment", "env_class", "summary", "entities", "created_at")

_MIGRATION_NERVOUS_W2 = _REBUILD_WEB_TASKS_30 + """
    -- One episode per action task (and per exploration or delegated run): what was asked (a digest; the text stays in
    -- web_tasks.objective), the objective's risk ceiling computed once at intake (AMENDMENTS A3, never raised), where,
    -- how it ended, and its costs. nervous/record.py writes it; it goes with its task (nervous_episodes_follow_task).
    CREATE TABLE IF NOT EXISTS nervous_episodes(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", NERVOUS_ID_PREFIXES["episode"]) + """),
      task_id TEXT CHECK(task_id IS NULL OR (""" + _txt("task_id") + """ AND length(task_id) = 36
        AND task_id GLOB '""" + _NERVOUS_UUID + """')),
      origin TEXT NOT NULL CHECK(""" + _lcheck_words("origin", NERVOUS_EPISODE_ORIGINS) + """),
      device TEXT NOT NULL CHECK(""" + _ndevice("device") + """),
      environment TEXT NOT NULL CHECK(""" + _lcheck_words("environment", NERVOUS_ENVIRONMENT_KINDS) + """),
      env_class TEXT NOT NULL CHECK(""" + _nclass("env_class") + """),
      intent_class TEXT NOT NULL CHECK(""" + _nclass("intent_class") + """),
      verbs TEXT NOT NULL CHECK(""" + _njson("verbs", 512, "array") + """),
      objective_digest TEXT NOT NULL CHECK(""" + _digest64("objective_digest") + """),
      ceiling TEXT NOT NULL CHECK(""" + _lcheck_words("ceiling", NERVOUS_RISK_CLASSES) + """),
      ceiling_reason TEXT NOT NULL DEFAULT 'cue'
        CHECK(""" + _lcheck_words("ceiling_reason", NERVOUS_CEILING_REASONS) + """),
      initial_digest TEXT NOT NULL CHECK(""" + _digest64("initial_digest") + """),
      final_digest TEXT CHECK(final_digest IS NULL OR (""" + _digest64("final_digest") + """)),
      outcome TEXT CHECK(""" + _lcheck_words("outcome", NERVOUS_EPISODE_OUTCOMES, null=True) + """),
      channel TEXT CHECK(""" + _lcheck_words("channel", NERVOUS_CHANNELS, null=True) + """),
      reflex INTEGER NOT NULL DEFAULT 0 CHECK(""" + _nbit("reflex") + """),
      skill_id TEXT CHECK(skill_id IS NULL OR (""" + _id4("skill_id", NERVOUS_ID_PREFIXES["skill"]) + """)),
      steps INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("steps") + """),
      model_calls INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("model_calls") + """),
      tokens INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("tokens") + """),
      recoveries INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("recoveries") + """),
      seconds REAL NOT NULL DEFAULT 0 CHECK(""" + _ncount("seconds") + """),
      reason TEXT CHECK(""" + _lcheck_words("reason", NERVOUS_EPISODE_REASONS, null=True) + """),
      policy TEXT CHECK(policy IS NULL OR (""" + _njson("policy", _NERVOUS_POLICY_MAX, "object") + """)),
      started_at REAL NOT NULL CHECK(""" + _instant("started_at") + """),
      finished_at REAL CHECK(finished_at IS NULL OR (""" + _instant("finished_at") + """
        AND finished_at >= started_at)),
      CHECK((task_id IS NULL) = (origin = 'exploration')),
      CHECK((finished_at IS NULL) = (outcome IS NULL)));
    CREATE INDEX IF NOT EXISTS nervous_episodes_class ON nervous_episodes(intent_class, env_class, outcome);
    CREATE INDEX IF NOT EXISTS nervous_episodes_task ON nervous_episodes(task_id);
    CREATE INDEX IF NOT EXISTS nervous_episodes_finished ON nervous_episodes(finished_at);
    CREATE INDEX IF NOT EXISTS nervous_episodes_initial ON nervous_episodes(initial_digest);
    CREATE INDEX IF NOT EXISTS nervous_episodes_final ON nervous_episodes(final_digest) WHERE final_digest IS NOT NULL;
    CREATE TRIGGER IF NOT EXISTS nervous_episodes_bounded_json BEFORE INSERT ON nervous_episodes WHEN
      """ + _NVERBS + """ IS NULL OR json_array_length(""" + _NVERBS + """) NOT BETWEEN 1 AND 20
      OR EXISTS (SELECT 1 FROM json_each(""" + _NVERBS + """) t WHERE t.type != 'text'
        OR t.atom NOT IN (""" + _words(NERVOUS_VERBS) + """))
      """ + _lrefuse("an episode's verbs are 1 to 20 of the fixed verbs") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_episodes_verbs_bounded BEFORE UPDATE OF verbs ON nervous_episodes WHEN
      """ + _NVERBS + """ IS NULL OR json_array_length(""" + _NVERBS + """) NOT BETWEEN 1 AND 20
      OR EXISTS (SELECT 1 FROM json_each(""" + _NVERBS + """) t WHERE t.type != 'text'
        OR t.atom NOT IN (""" + _words(NERVOUS_VERBS) + """))
      """ + _lrefuse("an episode's verbs are 1 to 20 of the fixed verbs") + """;
    """ + _lfixed("nervous_episodes", _NEPISODE_FIXED, "an episode's task, place, objective and ceiling") + """;
    """ + _lonce("nervous_episodes", _NEPISODE_SETTLED, "an episode's outcome") + """;
    """ + _sleep_never_replaced("nervous_episodes", ("id",), "an episode") + """
    -- The steps of an episode, append-only: a step that performs an operation is written (result `performing`) and
    -- committed BEFORE the operation runs (AMENDMENTS D3); it is resolved once, and nothing of it changes after that.
    CREATE TABLE IF NOT EXISTS nervous_steps(
      episode_id TEXT NOT NULL CHECK(""" + _id4("episode_id", NERVOUS_ID_PREFIXES["episode"]) + """),
      n INTEGER NOT NULL CHECK(typeof(n) = 'integer' AND n >= 1),
      intention TEXT NOT NULL CHECK(""" + _njson("intention", _NERVOUS_INTENTION_MAX, "object") + """),
      level TEXT NOT NULL CHECK(""" + _lcheck_words("level", NERVOUS_LEVELS) + """),
      op TEXT NOT NULL CHECK(""" + " OR ".join(
    f"(level = '{lv}' AND op IN ({_words(ops)}))" for lv, ops in NERVOUS_OPERATIONS.items()) + """),
      target TEXT CHECK(target IS NULL OR (""" + _txt("target") + """ AND length(target) BETWEEN 1 AND 64)),
      args TEXT NOT NULL CHECK(""" + _njson("args", _NERVOUS_ARGS_MAX, "object") + """),
      risk TEXT NOT NULL CHECK(""" + _lcheck_words("risk", NERVOUS_RISK_CLASSES) + """),
      grant_id TEXT CHECK(grant_id IS NULL OR (""" + _id4("grant_id", NERVOUS_ID_PREFIXES["grant"]) + """)),
      decision TEXT NOT NULL CHECK(""" + _lcheck_words("decision", NERVOUS_STEP_DECISIONS) + """),
      refusal TEXT CHECK(""" + _lcheck_words("refusal", NERVOUS_REFUSALS, null=True) + """),
      result TEXT NOT NULL CHECK(""" + _lcheck_words("result", NERVOUS_STEP_RESULTS) + """),
      predicates TEXT NOT NULL CHECK(""" + _njson("predicates", _NERVOUS_PREDICATES_MAX, "array") + """),
      before_digest TEXT CHECK(before_digest IS NULL OR (""" + _digest64("before_digest") + """)),
      after_digest TEXT CHECK(after_digest IS NULL OR (""" + _digest64("after_digest") + """)),
      verdict TEXT NOT NULL CHECK(""" + _lcheck_words("verdict", NERVOUS_VERDICTS) + """),
      channel TEXT NOT NULL CHECK(""" + _lcheck_words("channel", NERVOUS_CHANNELS) + """),
      failed TEXT NOT NULL CHECK(""" + _njson("failed", 512, "array") + """),
      unexpected INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("unexpected") + """),
      prediction_error REAL NOT NULL DEFAULT 0 CHECK(""" + _lprobability("prediction_error") + """),
      recovery TEXT CHECK(""" + _lcheck_words("recovery", NERVOUS_RECOVERY_RUNGS, null=True) + """),
      latency_ms INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("latency_ms") + """),
      tokens INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("tokens") + """),
      device TEXT NOT NULL CHECK(""" + _ndevice("device") + """),
      at REAL NOT NULL CHECK(""" + _instant("at") + """),
      PRIMARY KEY(episode_id, n),
      CHECK((decision = 'allowed') = (grant_id IS NOT NULL)),
      CHECK((decision = 'refused') = (refusal IS NOT NULL)),
      CHECK(result <> 'performing' OR decision = 'allowed'));
    -- (the digest indexes let a removed step find, by trigger, the percept summaries nothing else names: E2)
    CREATE INDEX IF NOT EXISTS nervous_steps_before ON nervous_steps(before_digest) WHERE before_digest IS NOT NULL;
    CREATE INDEX IF NOT EXISTS nervous_steps_after ON nervous_steps(after_digest) WHERE after_digest IS NOT NULL;
    CREATE TRIGGER IF NOT EXISTS nervous_steps_bounded_json BEFORE INSERT ON nervous_steps WHEN
      """ + _NINTENTION + """ IS NULL
      OR typeof(json_extract(""" + _NINTENTION + """, '$.i')) != 'integer'
      OR json_extract(""" + _NINTENTION + """, '$.i') NOT BETWEEN 0 AND 11
      OR coalesce(json_extract(""" + _NINTENTION + """, '$.verb'), '') NOT IN (""" + _words(NERVOUS_VERBS) + """)
      OR json_type(""" + _NINTENTION + """, '$.object') IS NOT 'text'
      OR length(json_extract(""" + _NINTENTION + """, '$.object')) > 200
      OR json_type(""" + _NINTENTION + """, '$.params') IS NOT 'array'
      OR EXISTS (SELECT 1 FROM json_each(""" + _NINTENTION + """, '$.params') t WHERE t.type != 'text')
      OR json_array_length(""" + _NLIST.format(c="predicates") + """) > 32
      OR EXISTS (SELECT 1 FROM json_each(""" + _NLIST.format(c="failed") + """) t WHERE t.type != 'integer'
        OR t.atom < 0)
      """ + _lrefuse("a step's intention, predicates and failed indexes have their fixed shapes") + """;
    """ + _lfixed("nervous_steps", _NSTEP_FIXED, "a step") + """;
    """ + _ltransition("nervous_steps", "result", tuple(("performing", r) for r in NERVOUS_STEP_RESULTS
                                                         if r != "performing"), "a step's result") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_steps_resolved_once BEFORE UPDATE ON nervous_steps
      WHEN OLD.result <> 'performing'
      """ + _lrefuse("a step is never rewritten once resolved") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_steps_after_bounded BEFORE UPDATE OF failed ON nervous_steps
      WHEN EXISTS (SELECT 1 FROM json_each(""" + _NLIST.format(c="failed") + """) t WHERE t.type != 'integer'
        OR t.atom < 0)
      """ + _lrefuse("a step's failed indexes have their fixed shape") + """;
    """ + _sleep_never_replaced("nervous_steps", ("episode_id", "n"), "a step") + """
    CREATE TRIGGER IF NOT EXISTS nervous_steps_release_percepts AFTER DELETE ON nervous_steps BEGIN
      """ + _nrelease("OLD.before_digest", "OLD.after_digest") + """ END;
    CREATE TRIGGER IF NOT EXISTS nervous_steps_release_after AFTER UPDATE OF after_digest ON nervous_steps
      WHEN OLD.after_digest IS NOT NULL AND OLD.after_digest IS NOT NEW.after_digest BEGIN
      """ + _nrelease("OLD.after_digest") + """ END;
    -- Percept summaries (SPEC 7.2), one per digest: entities without free-text blocks, names and values cut, redacted.
    -- A summary goes, by trigger, when the last step, episode or reference naming it goes (AMENDMENTS E2).
    CREATE TABLE IF NOT EXISTS nervous_percepts(
      digest TEXT PRIMARY KEY CHECK(""" + _digest64("digest") + """),
      environment TEXT NOT NULL CHECK(""" + _lcheck_words("environment", NERVOUS_ENVIRONMENT_KINDS) + """),
      env_class TEXT NOT NULL CHECK(""" + _nclass("env_class") + """),
      summary TEXT NOT NULL CHECK(""" + _njson("summary", _NERVOUS_SUMMARY_MAX, "object") + """),
      entities INTEGER NOT NULL CHECK(""" + _lcount("entities") + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      used_at REAL NOT NULL CHECK(""" + _instant("used_at") + """ AND used_at >= created_at));
    """ + _lfixed("nervous_percepts", _NPERCEPT_FIXED, "a percept summary") + """;
    """ + _sleep_never_replaced("nervous_percepts", ("digest",), "a percept summary") + """
    -- The episode and its steps and references go together; then the summaries nothing names any more.
    CREATE TRIGGER IF NOT EXISTS nervous_episodes_cascade AFTER DELETE ON nervous_episodes BEGIN
      DELETE FROM nervous_steps WHERE episode_id = OLD.id;
      DELETE FROM nervous_refs WHERE owner_kind = 'episode' AND owner_id = OLD.id;
      """ + _nrelease("OLD.initial_digest", "OLD.final_digest") + """ END;
    CREATE TRIGGER IF NOT EXISTS nervous_refs_release_percepts AFTER DELETE ON nervous_refs
      WHEN OLD.kind = 'percept' BEGIN
      """ + _nrelease("OLD.ref") + """ END;
    -- A forget of an action task (governance._forget_research_core deletes its row, live and in a replayed copy)
    -- takes its episodes, and through them their steps, references and summaries.
    CREATE TRIGGER IF NOT EXISTS nervous_episodes_follow_task AFTER DELETE ON web_tasks WHEN OLD.mode = 'act' BEGIN
      DELETE FROM nervous_episodes WHERE task_id = OLD.id; END;
    -- Routing statistics (SPEC 12): decayed success and failure counts and running means per environment class (or
    -- '*', the environment kind's aggregate), verb, level and device. Numbers and fixed words only.
    CREATE TABLE IF NOT EXISTS nervous_routes(
      env_class TEXT NOT NULL CHECK(env_class = '*' OR (""" + _nclass("env_class") + """)),
      environment TEXT NOT NULL CHECK(""" + _lcheck_words("environment", NERVOUS_ENVIRONMENT_KINDS) + """),
      verb TEXT NOT NULL CHECK(""" + _lcheck_words("verb", NERVOUS_VERBS) + """),
      level TEXT NOT NULL CHECK(""" + _lcheck_words("level", NERVOUS_LEVELS) + """),
      device TEXT NOT NULL CHECK(""" + _ndevice("device") + """),
      s REAL NOT NULL DEFAULT 0 CHECK(""" + _ncount("s") + """),
      f REAL NOT NULL DEFAULT 0 CHECK(""" + _ncount("f") + """),
      n INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("n") + """),
      latency_ms REAL NOT NULL DEFAULT 0 CHECK(""" + _ncount("latency_ms") + """),
      tokens REAL NOT NULL DEFAULT 0 CHECK(""" + _ncount("tokens") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """),
      PRIMARY KEY(env_class, environment, verb, level, device));
    """ + _sleep_never_replaced("nervous_routes", ("env_class", "environment", "verb", "level", "device"),
                                "a route")

# NERVOUS wave W3 (SPEC 4.4 with AMENDMENTS B1-B3, B6, F2, F3): the skills induced from verified episodes, the trials
# that decide whether one is eligible, and the policy changes of regulation. nervous/record.py writes the three. The
# words are nervous/vocab.py's, written out here as W1's are (tests/nervous/test_nervous_schema_31.py).
NERVOUS_W3_TABLES = ("nervous_skills", "nervous_trials", "nervous_policies")
NERVOUS_TABLES = NERVOUS_W1_TABLES + NERVOUS_W2_TABLES + NERVOUS_W3_TABLES
# (the words of version 31 as it was released: its text is made from these, and version 42 adds to them)
_W3_SKILL_STATES = ("proposed", "eligible", "active", "retired", "rolled_back", "superseded")
_W3_SKILL_REASONS = ("trial_failed", "regression_failed", "owner", "live_failure", "source_forgotten", "decayed",
                         "superseded_by_version", "restored_by_rollback", "induced", "trials_passed",
                         "validated")
# (from, to, reason); a new row is `proposed`, `induced`
_W3_SKILL_TRANSITIONS = (
    ("proposed", "eligible", "trials_passed"), ("proposed", "retired", "trial_failed"),
    ("proposed", "retired", "regression_failed"), ("proposed", "retired", "owner"), ("eligible", "active", "owner"),
    ("eligible", "active", "validated"), ("eligible", "retired", "owner"), ("eligible", "retired", "regression_failed"),
    ("active", "rolled_back", "live_failure"), ("active", "rolled_back", "owner"),
    ("active", "superseded", "superseded_by_version"), ("active", "retired", "decayed"), ("active", "retired", "owner"),
    ("superseded", "active", "restored_by_rollback"),
) + tuple((s, "retired", "source_forgotten") for s in _W3_SKILL_STATES if s != "retired")
# What version 42 adds: a skill that must be looked at again is `quarantined`, out of use until it is validated anew.
NERVOUS_SKILL_STATES = _W3_SKILL_STATES + ("quarantined",)                                     # vocab.SKILL_STATES
NERVOUS_SKILL_REASONS = _W3_SKILL_REASONS + ("dependency", "review", "restore", "revalidated", "consolidated",
                                             "obsolete", "recovered")                          # vocab.SKILL_REASONS
# vocab.SKILL_TRANSITIONS: (from, to, reason); a new row is `proposed`, `induced` (or `recovered`: proposed again)
NERVOUS_SKILL_TRANSITIONS = tuple(m for m in _W3_SKILL_TRANSITIONS if m[2] != "source_forgotten") + (
    ("active", "quarantined", "dependency"), ("active", "quarantined", "review"), ("active", "quarantined", "restore"),
    ("quarantined", "active", "revalidated"), ("quarantined", "retired", "review"), ("quarantined", "retired", "owner"),
    ("active", "retired", "consolidated"), ("active", "retired", "obsolete"), ("eligible", "retired", "consolidated"),
) + tuple((s, "retired", "source_forgotten") for s in NERVOUS_SKILL_STATES if s != "retired")
NERVOUS_TRIAL_KINDS = ("replay", "sandbox", "regression")                                   # vocab.TRIAL_KINDS
NERVOUS_REGULATED_FIELDS = ("exploration_share", "skill_k", "promotion_floor", "replay_weights",
                            "retention_half_life_days", "night_operations")                 # vocab.REGULATED_FIELDS
NERVOUS_GUARD_METRICS = ("verified_step_rate", "skill_live_failure_rate", "routing_regret", "reinduction_rate",
                         "tokens_per_verified_task")                                        # vocab.GUARD_METRICS
NERVOUS_POLICY_STATES = ("in_force", "kept", "reverted", "superseded")                     # vocab.POLICY_STATES
NERVOUS_POLICY_BY = ("regulation", "owner")                                                # vocab.POLICY_BY
NERVOUS_POLICY_TRANSITIONS = (("in_force", "kept"), ("in_force", "reverted"),
                              ("in_force", "superseded"))                                  # vocab.POLICY_TRANSITIONS
# Each (state, reason) a skill row may hold: a new row's, and the end of every move (a restore's carry inserts the
# live file's rows verbatim, in any of these).
_W3_SKILL_HOLDS = tuple(dict.fromkeys((("proposed", "induced"), *((b, r) for _a, b, r in _W3_SKILL_TRANSITIONS))))
NERVOUS_SKILL_HOLDS = tuple(dict.fromkeys((*_W3_SKILL_HOLDS, ("proposed", "recovered"),
                                           *((b, r) for _a, b, r in NERVOUS_SKILL_TRANSITIONS))))
_NERVOUS_BODY_MAX = 32768           # bytes of a skill body (SPEC 4.4)
_NERVOUS_FIGURES_MAX = 4096         # bytes of a trial's detail, a skill's evidence, a policy's signal
_NERVOUS_VALUE_MAX = 1024           # bytes of a policy's before and after (a number, or replay_weights' object)
_NSKILL_FIXED = ("id", "lineage", "version", "environment", "env_class", "intent_class", "verbs", "body_digest",
                 "support", "origin_device", "created_at")
_NSKILL_COUNTS = ("trials_passed", "trials_failed", "regressions_failed", "live_passed", "live_failed")
_NTRIAL_COLUMNS = ("id", "skill_id", "kind", "subject", "passed", "failed_step", "detail", "at")
_NPOLICY_FIXED = ("id", "field", "before", "after", "signal", "guard", "measured_before", "window_days", "by",
                  "created_at")
# The skills that name a deleted episode as a source (nervous_refs, owner `skill`, kind `episode`).
_NSOURCED = ("(SELECT owner_id FROM nervous_refs WHERE owner_kind = 'skill' AND kind = 'episode' "
             "AND ref = OLD.id)")


def _nfigures_bad(expr, kind="object"):
    """SQL: the JSON text `expr` is not figures: numbers and the VERDICTS words only, in objects keyed by short
    lowercase words and lists, three levels deep at most (no text of an objective, a page or a name can be stored;
    nervous_trials_numbers_only and its kin). `kind`: the JSON type of the whole, or None for any."""
    shape = f" AND json_type({expr}) = '{kind}'" if kind else ""
    value = f"(CASE WHEN json_valid({expr}){shape} THEN {expr} END)"
    return (f"({value} IS NULL OR EXISTS (SELECT 1 FROM json_tree({value}) t WHERE t.type IN ('null','true','false') "
            f"OR (t.type = 'text' AND t.atom NOT IN ({_words(NERVOUS_VERDICTS)})) "
            "OR (typeof(t.key) = 'text' AND (length(t.key) NOT BETWEEN 1 AND 32 OR t.key GLOB '*[^a-z0-9_]*')) "
            "OR length(t.fullkey) - length(replace(replace(t.fullkey, '.', ''), '[', '')) > 3))")


def _skill_moves(transitions):
    return ("CREATE TRIGGER IF NOT EXISTS nervous_skills_moves BEFORE UPDATE OF state, reason ON nervous_skills\n"
            "      WHEN (NEW.state IS NOT OLD.state OR NEW.reason IS NOT OLD.reason) AND NOT (" + " OR ".join(
                f"(OLD.state = '{a}' AND NEW.state = '{b}' AND NEW.reason = '{r}')" for a, b, r in transitions)
            + "\n        OR (OLD.state = 'retired' AND NEW.state = 'retired' AND NEW.reason = 'source_forgotten'))\n"
            "      " + _lrefuse("a skill does not move that way") + ";")


_MIGRATION_NERVOUS_W3 = """
    -- The skills (SPEC 11.2): a parameterised procedure induced by code from verified episodes of one intent class,
    -- one row per version of a lineage. nervous/record.py writes it; a state moves only along the table of SPEC 3.5
    -- (vocab.SKILL_TRANSITIONS, as (from, to, reason) triples), one active version per lineage at a time. A skill's body
    -- holds literals of its source objectives, so the forget of any source episode clears it
    -- (nervous_skills_lose_source). `evidence`: the figures the last eligibility decision used (AMENDMENTS F3).
    CREATE TABLE IF NOT EXISTS nervous_skills(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", NERVOUS_ID_PREFIXES["skill"]) + """),
      lineage TEXT NOT NULL CHECK(""" + _nclass("lineage") + """),
      version INTEGER NOT NULL CHECK(typeof(version) = 'integer' AND version >= 1),
      state TEXT NOT NULL CHECK(""" + _lcheck_words("state", _W3_SKILL_STATES) + """),
      reason TEXT NOT NULL CHECK(""" + _lcheck_words("reason", _W3_SKILL_REASONS) + """),
      environment TEXT NOT NULL CHECK(""" + _lcheck_words("environment", NERVOUS_ENVIRONMENT_KINDS) + """),
      env_class TEXT NOT NULL CHECK(""" + _nclass("env_class") + """),
      intent_class TEXT NOT NULL CHECK(""" + _nclass("intent_class") + """),
      verbs TEXT NOT NULL CHECK(""" + _njson("verbs", 512, "array") + """),
      body TEXT CHECK(body IS NULL OR (""" + _njson("body", _NERVOUS_BODY_MAX, "object") + """)),
      body_digest TEXT NOT NULL CHECK(""" + _digest64("body_digest") + """),
      support INTEGER NOT NULL CHECK(typeof(support) = 'integer' AND support >= 1),
      trials_passed INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("trials_passed") + """),
      trials_failed INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("trials_failed") + """),
      regressions_failed INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("regressions_failed") + """),
      live_passed INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("live_passed") + """),
      live_failed INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("live_failed") + """),
      live_streak_failed INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("live_streak_failed") + """),
      lower REAL CHECK(""" + _lprobability("lower", null=True) + """),
      evidence TEXT CHECK(evidence IS NULL OR (""" + _njson("evidence", _NERVOUS_FIGURES_MAX, "object") + """)),
      ledger_id INTEGER CHECK(ledger_id IS NULL OR (typeof(ledger_id) = 'integer' AND ledger_id >= 1)),
      origin_device TEXT NOT NULL CHECK(""" + _ndevice("origin_device") + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      state_at REAL NOT NULL CHECK(""" + _instant("state_at") + """ AND state_at >= created_at),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= created_at),
      UNIQUE(lineage, version),
      CHECK(""" + " OR ".join(f"(state = '{s}' AND reason = '{r}')" for s, r in _W3_SKILL_HOLDS) + """),
      CHECK((body IS NULL) = (reason = 'source_forgotten')));
    CREATE UNIQUE INDEX IF NOT EXISTS nervous_skills_one_active ON nervous_skills(lineage) WHERE state = 'active';
    CREATE INDEX IF NOT EXISTS nervous_skills_class ON nervous_skills(intent_class, env_class, state);
    CREATE TRIGGER IF NOT EXISTS nervous_skills_bounded_json BEFORE INSERT ON nervous_skills WHEN
      """ + _NVERBS + """ IS NULL OR json_array_length(""" + _NVERBS + """) NOT BETWEEN 1 AND 20
      OR EXISTS (SELECT 1 FROM json_each(""" + _NVERBS + """) t WHERE t.type != 'text'
        OR t.atom NOT IN (""" + _words(NERVOUS_VERBS) + """))
      OR (NEW.evidence IS NOT NULL AND """ + _nfigures_bad("NEW.evidence") + """)
      """ + _lrefuse("a skill's verbs are 1 to 20 of the fixed verbs, and its evidence is figures") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_skills_evidence_figures BEFORE UPDATE OF evidence ON nervous_skills
      WHEN NEW.evidence IS NOT NULL AND """ + _nfigures_bad("NEW.evidence") + """
      """ + _lrefuse("a skill's evidence is figures") + """;
    -- (a state and its reason move together, along the table; a skill already retired may still lose its body when a
    -- source is forgotten)
    """ + _skill_moves(_W3_SKILL_TRANSITIONS) + """
    """ + _lfixed("nervous_skills", _NSKILL_FIXED, "a skill's lineage, version, class and body digest") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_skills_body_only_cleared BEFORE UPDATE OF body ON nervous_skills
      WHEN NEW.body IS NOT OLD.body AND NOT (NEW.body IS NULL AND NEW.reason = 'source_forgotten')
      """ + _lrefuse("a skill's body is only ever cleared, when a source is forgotten") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_skills_counts_never_decrease BEFORE UPDATE ON nervous_skills
      WHEN """ + " OR ".join(f"NEW.{c} < OLD.{c}" for c in _NSKILL_COUNTS) + """
      """ + _lrefuse("a skill's trial and use counts never go down") + """;
    """ + _sleep_never_replaced("nervous_skills", ("id",), "a skill") + """
    -- The trials of a skill (SPEC 11.3), append-only: a replay against a held-back episode's recorded percepts, a
    -- sandbox run in a copied environment, or a regression replay of another active skill. Figures only.
    CREATE TABLE IF NOT EXISTS nervous_trials(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", NERVOUS_ID_PREFIXES["trial"]) + """),
      skill_id TEXT NOT NULL CHECK(""" + _id4("skill_id", NERVOUS_ID_PREFIXES["skill"]) + """),
      kind TEXT NOT NULL CHECK(""" + _lcheck_words("kind", NERVOUS_TRIAL_KINDS) + """),
      subject TEXT NOT NULL CHECK(subject = 'sandbox' OR (""" + _id4("subject", NERVOUS_ID_PREFIXES["episode"]) + """)),
      passed INTEGER NOT NULL CHECK(""" + _nbit("passed") + """),
      failed_step INTEGER CHECK(failed_step IS NULL OR (typeof(failed_step) = 'integer' AND failed_step >= 1)),
      detail TEXT NOT NULL CHECK(""" + _njson("detail", _NERVOUS_FIGURES_MAX, "object") + """),
      at REAL NOT NULL CHECK(""" + _instant("at") + """),
      CHECK((kind = 'sandbox') = (subject = 'sandbox')),
      CHECK(passed = 0 OR failed_step IS NULL));
    CREATE INDEX IF NOT EXISTS nervous_trials_skill ON nervous_trials(skill_id, at);
    CREATE TRIGGER IF NOT EXISTS nervous_trials_numbers_only BEFORE INSERT ON nervous_trials
      WHEN """ + _nfigures_bad("NEW.detail") + """
      """ + _lrefuse("a trial's detail is figures and verdict words only") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_trials_name_a_skill BEFORE INSERT ON nervous_trials
      WHEN NOT EXISTS (SELECT 1 FROM nervous_skills WHERE id = NEW.skill_id)
      """ + _lrefuse("a trial names a skill this individual holds") + """;
    """ + _lfixed("nervous_trials", _NTRIAL_COLUMNS, "a trial") + """;
    """ + _sleep_never_replaced("nervous_trials", ("id",), "a trial") + """
    -- A skill and what rests on it go together: its trials and its references.
    CREATE TRIGGER IF NOT EXISTS nervous_skills_cascade AFTER DELETE ON nervous_skills BEGIN
      DELETE FROM nervous_trials WHERE skill_id = OLD.id;
      DELETE FROM nervous_refs WHERE owner_kind = 'skill' AND owner_id = OLD.id; END;
    -- The forget of a source episode (its task's forget deletes it, live and in a replayed copy) clears the body of
    -- every skill drawn from it, whatever its state, retires it, and takes its trials and the references to the
    -- episode (SPEC 4.4; AMENDMENTS B6).
    CREATE TRIGGER IF NOT EXISTS nervous_skills_lose_source AFTER DELETE ON nervous_episodes BEGIN
      UPDATE nervous_skills SET body = NULL, state = 'retired', reason = 'source_forgotten',
        state_at = max(state_at, """ + _CLOCK + """), updated_at = max(updated_at, """ + _CLOCK + """)
        WHERE id IN """ + _NSOURCED + """;
      DELETE FROM nervous_trials WHERE skill_id IN """ + _NSOURCED + """;
      DELETE FROM nervous_refs WHERE owner_kind = 'skill' AND kind = 'episode' AND ref = OLD.id; END;
    -- Regulation's policy changes (SPEC 13): one field moved, why (the signal, figures), the guard metric measured
    -- before and, when the window closes, after. One in force per field at a time.
    CREATE TABLE IF NOT EXISTS nervous_policies(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", NERVOUS_ID_PREFIXES["policy"]) + """),
      field TEXT NOT NULL CHECK(""" + _lcheck_words("field", NERVOUS_REGULATED_FIELDS) + """),
      before TEXT NOT NULL CHECK(""" + _njson("before", _NERVOUS_VALUE_MAX) + """),
      after TEXT NOT NULL CHECK(""" + _njson("after", _NERVOUS_VALUE_MAX) + """),
      signal TEXT NOT NULL CHECK(""" + _njson("signal", _NERVOUS_FIGURES_MAX, "object") + """),
      guard TEXT NOT NULL CHECK(""" + _lcheck_words("guard", NERVOUS_GUARD_METRICS) + """),
      measured_before REAL NOT NULL CHECK(typeof(measured_before) IN ('real','integer')),
      measured_after REAL CHECK(measured_after IS NULL OR typeof(measured_after) IN ('real','integer')),
      window_days INTEGER NOT NULL CHECK(typeof(window_days) = 'integer' AND window_days BETWEEN 1 AND 30),
      state TEXT NOT NULL CHECK(""" + _lcheck_words("state", NERVOUS_POLICY_STATES) + """),
      by TEXT NOT NULL CHECK(""" + _lcheck_words("by", NERVOUS_POLICY_BY) + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      settled_at REAL CHECK(settled_at IS NULL OR (""" + _instant("settled_at") + """ AND settled_at >= created_at)),
      CHECK((settled_at IS NULL) = (state = 'in_force')),
      CHECK(state <> 'in_force' OR measured_after IS NULL));
    CREATE UNIQUE INDEX IF NOT EXISTS nervous_policies_one_in_force ON nervous_policies(field) WHERE state = 'in_force';
    CREATE INDEX IF NOT EXISTS nervous_policies_created ON nervous_policies(created_at);
    CREATE TRIGGER IF NOT EXISTS nervous_policies_numbers_only BEFORE INSERT ON nervous_policies
      WHEN """ + _nfigures_bad("NEW.signal") + " OR " + _nfigures_bad("NEW.before", None) + " OR " + _nfigures_bad(
    "NEW.after", None) + """
      """ + _lrefuse("a policy holds figures only") + """;
    """ + _ltransition("nervous_policies", "state", NERVOUS_POLICY_TRANSITIONS, "a policy") + """;
    """ + _lfixed("nervous_policies", _NPOLICY_FIXED, "a policy") + """;
    """ + _lonce("nervous_policies", ("measured_after", "settled_at"), "a policy's settlement") + """;
    """ + _sleep_never_replaced("nervous_policies", ("id",), "a policy")

# NERVOUS wave W5 (SPEC 4.5 with AMENDMENTS B1-B4, F2): the devices that may embody the agent (one Neuro, several
# points of embodiment), the operations the home delegates to them, and the nonces of their signed messages.
# nervous/record.py writes the three (its N13 tail); the words are nervous/vocab.py's and webcortex/signing.py's,
# written out here (tests/nervous/test_nervous_schema_32.py::test_sql_mirrors_python). Empty until a device asks to
# be enrolled and the owner approves it at home (`nsf nervous approve FINGERPRINT`).
NERVOUS_W5_TABLES = ("nervous_devices", "nervous_requests", "nervous_nonces")
NERVOUS_TABLES = NERVOUS_TABLES + NERVOUS_W5_TABLES
NERVOUS_DEVICE_ROLES = ("home", "embodiment")                                              # vocab.DEVICE_ROLES
NERVOUS_DEVICE_STATES = ("pending", "enrolled", "revoked")                                  # vocab.DEVICE_STATES
NERVOUS_DEVICE_TRANSITIONS = (("pending", "enrolled"), ("pending", "revoked"),
                              ("enrolled", "revoked"))                                      # vocab.DEVICE_TRANSITIONS
NERVOUS_REQUEST_KINDS = ("perceive", "perform", "verify_read", "reflex", "halt")           # vocab.REQUEST_KINDS
NERVOUS_REQUEST_STATES = ("sent", "accepted", "done", "failed", "expired", "revoked")      # vocab.REQUEST_STATES
NERVOUS_REQUEST_TRANSITIONS = (("sent", "accepted"), ("sent", "expired"), ("sent", "revoked"),
                               ("accepted", "done"), ("accepted", "failed"), ("accepted", "expired"),
                               ("accepted", "revoked"))                                     # vocab.REQUEST_TRANSITIONS
NERVOUS_KEY_ALGORITHMS = ("Ed25519", "ECDSA-P256")                                         # signing.ALGORITHMS
_NERVOUS_ADVERT_MAX = 8192          # bytes of a device's capability advert (SPEC 4.5)
_NERVOUS_VECTOR_MAX = 8192          # bytes of a device's skill vector (lineage -> version)
_NERVOUS_REQUEST_MAX = 16384        # bytes of a delegated request's body (SPEC 4.5, 15.3)
_NERVOUS_RESULT_MAX = 65536         # bytes of a delegated request's result (SPEC 4.5, 15.3)
_NFINGERPRINT = "-".join(["[0-9A-F][0-9A-F][0-9A-F][0-9A-F]"] * 8)      # signing.fingerprint: eight groups of four
_NDEVICE_FIXED = ("id", "label", "role", "alg", "public_key", "key_fingerprint", "created_at")
_NREQUEST_FIXED = ("id", "task_id", "episode_id", "n", "device", "kind", "idem", "risk", "body_digest", "body",
                   "created_at")
# The requests that still wait on a device (a revocation or the stop switch moves them to `revoked`).
_NOPEN_REQUESTS = "('sent','accepted')"

_MIGRATION_NERVOUS_W5 = """
    -- The devices (SPEC 4.5, 15.2): one row per device key that asked to embody the agent. A device asks (`pending`);
    -- only the owner, at home, approves it (`enrolled`) or revokes it (`revoked`, final: a revoked key never enrols
    -- again, its row stays). `id` is nodes.device_digest of the key's fingerprint (16 hex, as nervous_grants.device).
    -- `counter`: the highest message counter accepted from the device (replay protection); it never goes down.
    CREATE TABLE IF NOT EXISTS nervous_devices(
      id TEXT PRIMARY KEY CHECK(""" + _digest4("id") + """),
      label TEXT NOT NULL CHECK(""" + _txt("label") + """ AND length(label) BETWEEN 1 AND 40),
      role TEXT NOT NULL CHECK(""" + _lcheck_words("role", NERVOUS_DEVICE_ROLES) + """ AND role = 'embodiment'),
      state TEXT NOT NULL CHECK(""" + _lcheck_words("state", NERVOUS_DEVICE_STATES) + """),
      alg TEXT NOT NULL CHECK(""" + _lcheck_words("alg", NERVOUS_KEY_ALGORITHMS) + """),
      public_key BLOB NOT NULL CHECK(typeof(public_key) = 'blob'
        AND length(public_key) = CASE alg WHEN 'Ed25519' THEN 32 ELSE 65 END),
      key_fingerprint TEXT NOT NULL CHECK(""" + _txt("key_fingerprint") + """ AND length(key_fingerprint) = 39
        AND key_fingerprint GLOB '""" + _NFINGERPRINT + """'),
      advert TEXT CHECK(advert IS NULL OR (""" + _njson("advert", _NERVOUS_ADVERT_MAX, "object") + """)),
      advert_at REAL CHECK(advert_at IS NULL OR (""" + _instant("advert_at") + """)),
      skill_vector TEXT NOT NULL DEFAULT '{}' CHECK(""" + _njson("skill_vector", _NERVOUS_VECTOR_MAX, "object") + """),
      counter INTEGER NOT NULL DEFAULT 0 CHECK(""" + _lcount("counter") + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      enrolled_at REAL CHECK(enrolled_at IS NULL OR (""" + _instant("enrolled_at") + """
        AND enrolled_at >= created_at)),
      last_seen REAL CHECK(last_seen IS NULL OR (""" + _instant("last_seen") + """)),
      revoked_at REAL CHECK(revoked_at IS NULL OR (""" + _instant("revoked_at") + """ AND revoked_at >= created_at)),
      CHECK((advert IS NULL) = (advert_at IS NULL)),
      CHECK(state <> 'pending' OR enrolled_at IS NULL),
      CHECK(state <> 'enrolled' OR enrolled_at IS NOT NULL),
      CHECK((state = 'revoked') = (revoked_at IS NOT NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS nervous_devices_key ON nervous_devices(key_fingerprint);
    CREATE UNIQUE INDEX IF NOT EXISTS nervous_devices_label ON nervous_devices(label) WHERE state <> 'revoked';
    """ + _ltransition("nervous_devices", "state", NERVOUS_DEVICE_TRANSITIONS, "a device") + """;
    """ + _lfixed("nervous_devices", _NDEVICE_FIXED, "a device's key and label") + """;
    """ + _lonce("nervous_devices", ("enrolled_at", "revoked_at"), "a device's enrolment and revocation") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_devices_counter_rises BEFORE UPDATE OF counter ON nervous_devices
      WHEN NEW.counter < OLD.counter
      """ + _lrefuse("a device's message counter never goes down") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_devices_revoked_stays BEFORE UPDATE ON nervous_devices
      WHEN OLD.state = 'revoked' AND (NEW.advert IS NOT OLD.advert OR NEW.skill_vector IS NOT OLD.skill_vector
        OR NEW.counter IS NOT OLD.counter)
      """ + _lrefuse("a revoked device changes no more") + """;
    """ + _sleep_never_replaced("nervous_devices", ("id",), "a device") + """
    -- The operations the home delegated (SPEC 15.5): one row per attempt (`idem` = "<id>:<attempt>"), its body (the
    -- operation, redacted, secrets by name only), the lease of the device that claimed it, and its result (digests
    -- and the redacted percept summary). A request moves only along vocab.REQUEST_TRANSITIONS and names an enrolled
    -- device when it is written. At most once (AMENDMENTS D3 across devices): a step's perform or reflex is sent
    -- again only when it looks (risk `observe`); anything that changes is never re-sent.
    CREATE TABLE IF NOT EXISTS nervous_requests(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", NERVOUS_ID_PREFIXES["request"]) + """),
      task_id TEXT CHECK(task_id IS NULL OR (""" + _txt("task_id") + """ AND length(task_id) = 36
        AND task_id GLOB '""" + _NERVOUS_UUID + """')),
      episode_id TEXT CHECK(episode_id IS NULL OR (""" + _id4("episode_id", NERVOUS_ID_PREFIXES["episode"]) + """)),
      n INTEGER CHECK(n IS NULL OR (typeof(n) = 'integer' AND n >= 1)),
      device TEXT NOT NULL CHECK(""" + _digest4("device") + """),
      kind TEXT NOT NULL CHECK(""" + _lcheck_words("kind", NERVOUS_REQUEST_KINDS) + """),
      idem TEXT NOT NULL UNIQUE CHECK(""" + _txt("idem") + """ AND length(idem) BETWEEN 37 AND 41
        AND idem GLOB id || ':[1-9]*' AND substr(idem, 37) NOT GLOB '*[^0-9]*'),
      risk TEXT NOT NULL CHECK(""" + _lcheck_words("risk", NERVOUS_RISK_CLASSES) + """),
      body_digest TEXT NOT NULL CHECK(""" + _digest64("body_digest") + """),
      body TEXT NOT NULL CHECK(""" + _njson("body", _NERVOUS_REQUEST_MAX, "object") + """),
      lease_holder TEXT CHECK(lease_holder IS NULL OR (""" + _txt("lease_holder") + """
        AND length(lease_holder) BETWEEN 1 AND 64)),
      lease_expires_at REAL CHECK(lease_expires_at IS NULL OR (""" + _instant("lease_expires_at") + """)),
      state TEXT NOT NULL CHECK(""" + _lcheck_words("state", NERVOUS_REQUEST_STATES) + """),
      result TEXT CHECK(result IS NULL OR (""" + _njson("result", _NERVOUS_RESULT_MAX, "object") + """)),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      updated_at REAL NOT NULL CHECK(""" + _instant("updated_at") + """ AND updated_at >= created_at),
      CHECK((episode_id IS NULL) = (n IS NULL)),
      CHECK((result IS NOT NULL) = (state IN ('done','failed'))),
      CHECK(state <> 'accepted' OR (lease_holder IS NOT NULL AND lease_expires_at IS NOT NULL)));
    CREATE INDEX IF NOT EXISTS nervous_requests_device ON nervous_requests(device, state);
    CREATE INDEX IF NOT EXISTS nervous_requests_task ON nervous_requests(task_id) WHERE task_id IS NOT NULL;
    CREATE INDEX IF NOT EXISTS nervous_requests_step ON nervous_requests(episode_id, n) WHERE episode_id IS NOT NULL;
    CREATE TRIGGER IF NOT EXISTS nervous_requests_name_an_enrolled_device BEFORE INSERT ON nervous_requests
      WHEN NOT EXISTS (SELECT 1 FROM nervous_devices WHERE id = NEW.device AND state = 'enrolled')
      """ + _lrefuse("a request is sent to an enrolled device only") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_requests_at_most_once BEFORE INSERT ON nervous_requests
      WHEN NEW.episode_id IS NOT NULL AND NEW.risk <> 'observe' AND EXISTS (SELECT 1 FROM nervous_requests
        WHERE episode_id = NEW.episode_id AND n = NEW.n AND kind = NEW.kind)
      """ + _lrefuse("an operation that changes something is never sent twice") + """;
    """ + _ltransition("nervous_requests", "state", NERVOUS_REQUEST_TRANSITIONS, "a request") + """;
    """ + _lfixed("nervous_requests", _NREQUEST_FIXED, "a request") + """;
    """ + _lonce("nervous_requests", ("result",), "a request's result") + """;
    """ + _sleep_never_replaced("nervous_requests", ("id",), "a request") + """
    -- A request and its references go together; a forgotten action task takes its requests (governance deletes the
    -- task row, live and in a replayed copy).
    CREATE TRIGGER IF NOT EXISTS nervous_requests_cascade AFTER DELETE ON nervous_requests BEGIN
      DELETE FROM nervous_refs WHERE owner_kind = 'request' AND owner_id = OLD.id; END;
    CREATE TRIGGER IF NOT EXISTS nervous_requests_follow_task AFTER DELETE ON web_tasks WHEN OLD.mode = 'act' BEGIN
      DELETE FROM nervous_requests WHERE task_id = OLD.id; END;
    -- A revoked device: its grants are revoked (by the owner, who alone revokes a device) and its open requests too,
    -- in the same statement, so nothing it was allowed outlives it (SPEC 15.8).
    CREATE TRIGGER IF NOT EXISTS nervous_devices_revoke_grants AFTER UPDATE OF state ON nervous_devices
      WHEN NEW.state = 'revoked' AND OLD.state <> 'revoked' BEGIN
      UPDATE nervous_grants SET revoked_at = max(NEW.revoked_at, created_at), revoked_by = 'owner_cli'
        WHERE device = NEW.id AND revoked_at IS NULL;
      UPDATE nervous_requests SET state = 'revoked', lease_holder = NULL, lease_expires_at = NULL,
        updated_at = max(updated_at, NEW.revoked_at) WHERE device = NEW.id AND state IN """ + _NOPEN_REQUESTS + """;
      END;
    -- The nonces seen in signed messages (SPEC 15.3), kept while a message could still be fresh: device `home` holds
    -- the owner's one-time enrolment challenges (`nsf nervous mesh invite`), a device digest the nonces it used.
    CREATE TABLE IF NOT EXISTS nervous_nonces(
      device TEXT NOT NULL CHECK(""" + _ndevice("device") + """),
      nonce TEXT NOT NULL CHECK(""" + _txt("nonce") + """ AND length(nonce) BETWEEN 16 AND 64
        AND nonce NOT GLOB '*[^A-Za-z0-9_-]*'),
      seen_at REAL NOT NULL CHECK(""" + _instant("seen_at") + """),
      PRIMARY KEY(device, nonce));
    CREATE INDEX IF NOT EXISTS nervous_nonces_seen ON nervous_nonces(seen_at);
    """ + _lfixed("nervous_nonces", ("device", "nonce", "seen_at"), "a nonce") + """;
    """ + _sleep_never_replaced("nervous_nonces", ("device", "nonce"), "a nonce") + """
    -- AMENDMENTS F2: an episode a device performed is never a skill's source (induction at home leaves it out), and a
    -- skill whose origin is a device is made active by the owner only, whatever the promotion policy says.
    CREATE TRIGGER IF NOT EXISTS nervous_refs_no_device_source BEFORE INSERT ON nervous_refs
      WHEN NEW.owner_kind = 'skill' AND NEW.kind = 'episode' AND EXISTS (SELECT 1 FROM nervous_episodes
        WHERE id = NEW.ref AND device <> 'home')
      """ + _lrefuse("an episode performed on a device is not a source of a skill") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_skills_device_origin_by_owner BEFORE UPDATE OF state ON nervous_skills
      WHEN NEW.state = 'active' AND OLD.state = 'eligible' AND NEW.reason <> 'owner' AND OLD.origin_device <> 'home'
      """ + _lrefuse("a skill from a device is made active by the owner only") + ";"


def _nlabel(column):
    """SQL: `column` has the form of a device label (nervous/mesh/labels.py LABEL): 3 to 40 ASCII letters, digits or
    hyphens, starting and ending with a letter or digit. The common words labels.label_reason also refuses are the
    owner's command's to check (the routing reads only labels that pass it, labels.enrolled_labels)."""
    return (_txt(column) + f" AND length({column}) BETWEEN 3 AND 40 AND {column} NOT GLOB '*[^A-Za-z0-9-]*'"
            f" AND {column} GLOB '[A-Za-z0-9]*[A-Za-z0-9]'")


# Lane S2b (ruling R-14, second security review finding 2): the owner names a device when approving it. A device's
# `label` stays what it asked with (a suggestion, never trusted); nervous_device_names holds the name the owner gave it,
# the one a task is routed by (nervous/mesh/labels.py). A table of its own rather than a column, so that the migration
# can run again and change nothing, as every migration from 25 on (tests/mcs/test_schema_25.py). The migration names
# each enrolled device whose label already has the form after that label (nothing else is written). A name is written
# once (never rewritten or replaced); a device moves from pending to enrolled only once it has one; and a name is
# unique, case-folded, among the devices that are not revoked, their suggestions counted. A restore carries the rows
# as the live file holds them (nervous/record.carry), after the devices they name.
NERVOUS_S2B_TABLES = ("nervous_device_names",)
NERVOUS_TABLES = NERVOUS_TABLES + NERVOUS_S2B_TABLES
_NDEVICE_NAME = "coalesce((SELECT n.name FROM nervous_device_names n WHERE n.device = d.id), d.label)"
_MIGRATION_33 = """
    CREATE TABLE IF NOT EXISTS nervous_device_names(
      device TEXT PRIMARY KEY CHECK(""" + _digest4("device") + """),
      name TEXT NOT NULL CHECK(""" + _nlabel("name") + """),
      named_at REAL NOT NULL CHECK(""" + _instant("named_at") + """));
    INSERT INTO nervous_device_names(device, name, named_at)
      SELECT id, label, enrolled_at FROM nervous_devices WHERE state = 'enrolled' AND """ + _nlabel("label") + """
        AND id NOT IN (SELECT device FROM nervous_device_names);
    CREATE TRIGGER IF NOT EXISTS nervous_device_names_of_a_device BEFORE INSERT ON nervous_device_names
      WHEN NOT EXISTS (SELECT 1 FROM nervous_devices WHERE id = NEW.device)
      """ + _lrefuse("a name is given to a device that asked") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_device_names_free BEFORE INSERT ON nervous_device_names
      WHEN EXISTS (SELECT 1 FROM nervous_devices d WHERE d.id <> NEW.device AND d.state <> 'revoked'
        AND lower(""" + _NDEVICE_NAME + """) = lower(NEW.name))
      """ + _lrefuse("another device is called that already") + """;
    CREATE TRIGGER IF NOT EXISTS nervous_device_names_fixed BEFORE UPDATE ON nervous_device_names
      """ + _lrefuse("a device's name is never rewritten") + """;
    """ + _sleep_never_replaced("nervous_device_names", ("device",), "the name of a device") + """
    CREATE TRIGGER IF NOT EXISTS nervous_devices_approved_named BEFORE UPDATE OF state ON nervous_devices
      WHEN OLD.state = 'pending' AND NEW.state = 'enrolled'
        AND NOT EXISTS (SELECT 1 FROM nervous_device_names WHERE device = NEW.id)
      """ + _lrefuse("the owner names a device when approving it") + ";"

# Version 34 (V1 K1, spec section 5.2): what a finished task's answer drew on (`used`: every knowledge item of its
# report's memory.knowledge_ids, written by webcortex/premises.record_task when the task finishes) and what its
# consolidation made (`produced`: web_knowledge.task_id). The finished tasks a changed item affects are a join of this
# table over the item's supersedes chain, computed on demand (premises.affected_tasks), never a mark. A forget deletes
# every row naming what it removed (premises.purge). The rows a file already holds are filled once from its own
# records: `produced` from web_knowledge.task_id, `used` from a finished report's ids that name an item created before
# the task finished (an id reused after a forget names a later item and is left out). IF NOT EXISTS throughout.
WEB_TASK_PREMISES_VERSION = 34
WEB_TASK_PREMISES_TABLES = ("web_task_premises",)
_MIGRATION_34 = """
    CREATE TABLE IF NOT EXISTS web_task_premises(
      task_id TEXT NOT NULL CHECK(typeof(task_id) = 'text' AND length(task_id) BETWEEN 1 AND 64
        AND lower(task_id) NOT GLOB 'imagined:*' AND lower(task_id) NOT GLOB 'artifact-*'),
      knowledge_id INTEGER NOT NULL CHECK(typeof(knowledge_id) = 'integer'),
      relation TEXT NOT NULL CHECK(relation IN ('used','produced')),
      PRIMARY KEY(task_id, knowledge_id, relation));
    CREATE INDEX IF NOT EXISTS web_task_premises_knowledge ON web_task_premises(knowledge_id);
    INSERT OR IGNORE INTO web_task_premises(task_id, knowledge_id, relation)
      SELECT k.task_id, k.id, 'produced' FROM web_knowledge k JOIN web_tasks t ON t.id = k.task_id
      WHERE length(k.task_id) BETWEEN 1 AND 64;
    INSERT OR IGNORE INTO web_task_premises(task_id, knowledge_id, relation)
      SELECT t.id, k.id, 'used' FROM web_tasks t,
        json_each(CASE WHEN json_valid(t.result) AND json_type(t.result, '$.memory.knowledge_ids') = 'array'
                       THEN json_extract(t.result, '$.memory.knowledge_ids') END) j
        JOIN web_knowledge k ON k.id = j.value AND j.type = 'integer'
      WHERE t.status IN ('completed','partial') AND length(t.id) BETWEEN 1 AND 64
        AND k.created_at <= coalesce(t.finished_at, t.updated_at);
    """

# Version 35 (V1 K6, audit C5; spec section 5 "Also"): a knowledge item's id and a hypothesis' id are never given again
# after a forget. Both tables are built again with `id INTEGER PRIMARY KEY AUTOINCREMENT` (the statements of versions
# 6 and 8 with the columns version 8 added, nothing else differs: test_the_rebuild_keeps_every_index_and_trigger); every
# row is copied with its id, in id order, before the triggers exist again (the rows are the file's own), then their
# indexes and the version-17 and -20 triggers as NO_IMAGINED_TRIGGERS and NO_ARTIFACT_TRIGGERS state them. The
# sequence starts above the largest id the file still names anywhere it is cheap to read, so an id forgotten before
# this version is not given again either while a record names it: the rows themselves, a question's scope
# (web:knowledge:<id>, kept with its text removed by a forget), a superseded_by link, a re-check mark, a premise, a
# prediction, a feedback row and a report's memory.knowledge_ids.
KNOWLEDGE_IDS_VERSION = 35
KNOWLEDGE_IDS_REBUILT = ("web_knowledge", "web_hypotheses")     # built again by 35 with the same rows
_KNOWLEDGE_COLUMNS = ("id", "key", "version", "statement", "status", "confidence", "uncertainty", "freshness_class",
                      "first_verified_at", "last_verified_at", "valid_from", "valid_until", "superseded_by",
                      "supporting", "contradicting", "sources", "claim_values", "polarity", "note", "pending_id",
                      "task_id", "created_at", "updated_at", "provenance", "verification", "published_at", "event_at",
                      "retrieved_at")
_HYPOTHESIS_COLUMNS = ("id", "key", "statement", "origin", "status", "verification", "claims", "claim_values",
                       "polarity", "alternatives", "knowledge_id", "parent_id", "task_id", "note", "created_at",
                       "updated_at", "resolved_at")
_WEB_KNOWLEDGE_35 = """CREATE TABLE web_knowledge(
      id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, version INTEGER NOT NULL CHECK(version >= 1),
      statement TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('provisional','accepted','stale','archived','rejected','superseded')),
      confidence REAL NOT NULL, uncertainty REAL NOT NULL,
      freshness_class TEXT NOT NULL CHECK(freshness_class IN ('breaking','volatile','release','scientific','stable')),
      first_verified_at REAL NOT NULL, last_verified_at REAL NOT NULL, valid_from REAL, valid_until REAL,
      superseded_by INTEGER, supporting TEXT NOT NULL DEFAULT '[]', contradicting TEXT NOT NULL DEFAULT '[]',
      sources TEXT NOT NULL DEFAULT '[]', claim_values TEXT NOT NULL DEFAULT '[]',
      polarity INTEGER NOT NULL DEFAULT 1 CHECK(polarity IN (-1,1)), note TEXT,
      pending_id INTEGER, task_id TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL, provenance TEXT NOT NULL DEFAULT 'verified_conclusion'
      CHECK(provenance IN ('verified_conclusion','user_asserted')), verification TEXT NOT NULL DEFAULT '{}', published_at REAL, event_at REAL, retrieved_at REAL,
      UNIQUE(key, version))"""
_WEB_HYPOTHESES_35 = """CREATE TABLE web_hypotheses(
      id INTEGER PRIMARY KEY AUTOINCREMENT, key TEXT NOT NULL, statement TEXT NOT NULL,
      origin TEXT NOT NULL CHECK(origin IN ('insufficient','conflicting','temporally_unresolved','disputed',
        'not_evaluated','gap','prediction_error','owner')),
      status TEXT NOT NULL CHECK(status IN ('open','supported','refuted','revised','abandoned')),
      verification TEXT NOT NULL DEFAULT '{}', claims TEXT NOT NULL DEFAULT '[]',
      claim_values TEXT NOT NULL DEFAULT '[]', polarity INTEGER NOT NULL DEFAULT 1 CHECK(polarity IN (-1,1)),
      alternatives TEXT NOT NULL DEFAULT '[]', knowledge_id INTEGER, parent_id INTEGER, task_id TEXT, note TEXT,
      created_at REAL NOT NULL, updated_at REAL NOT NULL, resolved_at REAL)"""


def _rebuild_35(table, statement, columns, indexes):
    names = ", ".join(columns)
    return (f"DROP TABLE IF EXISTS temp.{table}_35;\n"
            f"CREATE TEMP TABLE {table}_35 AS SELECT {names} FROM main.{table};\n"
            f"DROP TABLE main.{table};\n{statement};\n"
            f"INSERT INTO main.{table}({names}) SELECT {names} FROM temp.{table}_35 ORDER BY id;\n"
            f"DROP TABLE temp.{table}_35;\n" + "".join(f"{i};\n" for i in indexes)
            + ";\n".join(NO_IMAGINED_TRIGGERS[f"{table}_no_imagined_{w}"] for w in "iu") + ";\n"
            + ";\n".join(NO_ARTIFACT_TRIGGERS[f"{table}_no_artifact_{w}"] for w in "iu") + ";\n")


def _high_water_35(table, sources):
    """The statements that start `table`'s sequence above the largest id `sources` (SQL expressions) name."""
    top = "max(" + ", ".join(f"coalesce(({s}), 0)" for s in sources) + ")"
    return (f"INSERT INTO sqlite_sequence(name, seq) SELECT '{table}', {top} WHERE {top} > 0 AND NOT EXISTS (SELECT "
            f"1 FROM sqlite_sequence WHERE name = '{table}');\n"
            f"UPDATE sqlite_sequence SET seq = max(seq, {top}) WHERE name = '{table}';\n"
            f"DELETE FROM sqlite_sequence WHERE name = '{table}' AND seq = 0;\n")     # (the copy of no row made one)


_KNOWLEDGE_NAMED_35 = (
    "SELECT max(id) FROM web_knowledge", "SELECT max(superseded_by) FROM web_knowledge",
    "SELECT max(CAST(substr(scope, 15) AS INTEGER)) FROM pending WHERE substr(scope, 1, 14) = 'web:knowledge:'",
    "SELECT max(subject_id) FROM web_rechecks WHERE subject_kind = 'knowledge'",
    "SELECT max(dependent_id) FROM web_premises WHERE dependent_kind = 'knowledge'",
    "SELECT max(CAST(premise_id AS INTEGER)) FROM web_premises WHERE premise_kind = 'knowledge'",
    "SELECT max(knowledge_id) FROM web_task_premises", "SELECT max(knowledge_id) FROM web_predictions",
    "SELECT max(knowledge_id) FROM web_feedback", "SELECT max(knowledge_id) FROM web_hypotheses",
    "SELECT max(j.value) FROM web_tasks t, json_each(CASE WHEN json_valid(t.result) AND json_type(t.result, "
    "'$.memory.knowledge_ids') = 'array' THEN json_extract(t.result, '$.memory.knowledge_ids') END) j "
    "WHERE j.type = 'integer'")
_HYPOTHESIS_NAMED_35 = (
    "SELECT max(id) FROM web_hypotheses", "SELECT max(parent_id) FROM web_hypotheses",
    "SELECT max(subject_id) FROM web_rechecks WHERE subject_kind = 'hypothesis'",
    "SELECT max(dependent_id) FROM web_premises WHERE dependent_kind = 'hypothesis'",
    "SELECT max(CAST(premise_id AS INTEGER)) FROM web_premises WHERE premise_kind = 'hypothesis'",
    "SELECT max(hypothesis_id) FROM web_predictions", "SELECT max(hypothesis_id) FROM web_hypothesis_details")
_MIGRATION_35 = (
    _rebuild_35("web_knowledge", _WEB_KNOWLEDGE_35, _KNOWLEDGE_COLUMNS,
                ("CREATE INDEX web_knowledge_status ON web_knowledge(status, key)",))
    + _rebuild_35("web_hypotheses", _WEB_HYPOTHESES_35, _HYPOTHESIS_COLUMNS,
                  ("CREATE INDEX web_hypotheses_key ON web_hypotheses(key, status)",
                   "CREATE INDEX web_hypotheses_task ON web_hypotheses(task_id)"))
    + _high_water_35("web_knowledge", _KNOWLEDGE_NAMED_35) + _high_water_35("web_hypotheses", _HYPOTHESIS_NAMED_35))

# ---- version 36 (V1 K3, K4, K7: the owner's project tag; the active project and last subject per surface; triage) ---
# A project is the owner's tag, stored as webcortex.projects.name gives it (trimmed, single spaces, casefolded), so an
# exact match is case-insensitive. It is kept in web_projects, one row per tagged task, knowledge item or question
# (kind, ref = the row's id as text), not in a column of those tables: SQLite has no ADD COLUMN IF NOT EXISTS, and
# every migration from 14 on must run a second time on a file that has it and change nothing. A row with no project
# row is standing (everything made before v1, assumption A4). The tag goes with its row (triggers). web_surfaces keeps,
# per surface ("console", "cli", "voice", "pocket:<family digest>"), the project the owner named last (it stays active
# for follow-ups) and the task last talked about (owner decision D-V1); a forgotten task leaves it (trigger).
PROJECT_VERSION = 36
PROJECT_TABLES = ("web_projects", "web_surfaces", "web_update_classes")
_PROJECT = "project IS NULL OR (typeof(project) = 'text' AND length(project) BETWEEN 1 AND 64)"
_MIGRATION_36 = f"""
    CREATE TABLE IF NOT EXISTS web_projects(
      kind TEXT NOT NULL CHECK(kind IN ('task','knowledge','pending')),
      ref TEXT NOT NULL CHECK(typeof(ref) = 'text' AND length(ref) BETWEEN 1 AND 64),
      project TEXT NOT NULL CHECK(typeof(project) = 'text' AND length(project) BETWEEN 1 AND 64),
      PRIMARY KEY(kind, ref));
    CREATE INDEX IF NOT EXISTS web_projects_project ON web_projects(kind, project);
    CREATE TRIGGER IF NOT EXISTS web_projects_knowledge_gone AFTER DELETE ON web_knowledge
      BEGIN DELETE FROM web_projects WHERE kind = 'knowledge' AND ref = CAST(OLD.id AS TEXT); END;
    CREATE TRIGGER IF NOT EXISTS web_projects_pending_gone AFTER DELETE ON pending
      BEGIN DELETE FROM web_projects WHERE kind = 'pending' AND ref = CAST(OLD.id AS TEXT); END;
    CREATE TABLE IF NOT EXISTS web_surfaces(
      surface TEXT PRIMARY KEY CHECK(typeof(surface) = 'text' AND length(surface) BETWEEN 1 AND 128),
      project TEXT CHECK({_PROJECT}),
      task_id TEXT CHECK(task_id IS NULL OR (typeof(task_id) = 'text' AND length(task_id) BETWEEN 1 AND 64)),
      updated_at REAL NOT NULL);
    CREATE TRIGGER IF NOT EXISTS web_surfaces_task_gone AFTER DELETE ON web_tasks
      BEGIN UPDATE web_surfaces SET task_id = NULL WHERE task_id = OLD.id;
            DELETE FROM web_update_classes WHERE task_id = OLD.id;
            DELETE FROM web_projects WHERE kind = 'task' AND ref = OLD.id; END;
    -- V1 K7 (spec 5.11): each new dated source judged for a task's subject gets one class, with the knowledge version
    -- it was judged against; counts are recomputed from these rows. They go with the task, the source or the item.
    CREATE TABLE IF NOT EXISTS web_update_classes(
      task_id TEXT NOT NULL CHECK(typeof(task_id) = 'text' AND length(task_id) BETWEEN 1 AND 64),
      source_id INTEGER NOT NULL CHECK(typeof(source_id) = 'integer'),
      class TEXT NOT NULL CHECK(class IN ('other_project','older_period','repeat','changes','confirms','new',
        'irrelevant')),
      knowledge_id INTEGER CHECK(knowledge_id IS NULL OR typeof(knowledge_id) = 'integer'),
      knowledge_version INTEGER CHECK(knowledge_version IS NULL OR typeof(knowledge_version) = 'integer'),
      repeat_of INTEGER CHECK(repeat_of IS NULL OR typeof(repeat_of) = 'integer'),
      project TEXT CHECK({_PROJECT}),
      judged_at REAL NOT NULL,
      PRIMARY KEY(task_id, source_id));
    CREATE TRIGGER IF NOT EXISTS web_update_classes_source_gone AFTER DELETE ON web_sources
      BEGIN DELETE FROM web_update_classes WHERE source_id = OLD.id OR repeat_of = OLD.id; END;
    CREATE TRIGGER IF NOT EXISTS web_update_classes_knowledge_gone AFTER DELETE ON web_knowledge
      BEGIN DELETE FROM web_update_classes WHERE knowledge_id = OLD.id; END
    """

# ---- version 37 (the owner's standing choices about approvals, 2026-12-14) --------------------------------------
# One row per choice the owner made about a type of approval (instance/approvals.TYPES): skip the question from now
# on (skip 1) or ask each time again (skip 0), who chose it (always the owner), on which surface (only the console or
# the command line may) and when. Rows are never changed or deleted by the product: the last row of a type is the
# choice in force. A forget does not touch them (the owner's settings); a restore carries the live file's rows
# (nervous/record.carry), so a restore never brings back a question the owner switched off, or the reverse.
APPROVALS_VERSION = 37
APPROVAL_TABLES = ("approval_choices",)
_MIGRATION_37 = f"""
    CREATE TABLE IF NOT EXISTS approval_choices(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      type TEXT NOT NULL CHECK({_txt("type")} AND length(type) BETWEEN 1 AND 64 AND type GLOB '[a-z]*'
        AND type NOT GLOB '*[^a-z_.]*'),
      skip INTEGER NOT NULL CHECK(skip IN (0, 1)),
      by TEXT NOT NULL CHECK(by = 'owner'),
      surface TEXT NOT NULL CHECK(surface IN ('console', 'cli')),
      at REAL NOT NULL CHECK({_instant("at")}));
    CREATE INDEX IF NOT EXISTS approval_choices_type ON approval_choices(type, id);
    CREATE TRIGGER IF NOT EXISTS approval_choices_never_rewritten BEFORE UPDATE ON approval_choices
      BEGIN SELECT RAISE(ABORT,'a standing choice about approvals is never rewritten'); END
    """

# ---- version 38 (PREDICTIVE core: foresight's decision record, associations, versions and corrections) ------------
# foresight/store.py and foresight/learn.py write these tables and nothing else does (the triggers below are the
# forget's cascade). Every word is written out as foresight/relations.py (and select.py) hold it
# (tests/foresight/test_foresight_store.py keeps them equal). Instants are seconds since the epoch (REAL).
# - foresight_decisions: one typed decision record. The columns before `committed_at` are written once, before the
#   result is observed, and never rewritten; the resolution columns are written once (resolved once); `contribution`
#   and `consolidated_in` once each (consolidated_in may go back to NULL when the candidate that consumed the record is
#   retired unadopted, so its evidence is not lost). JSON values hold numbers, fixed words, digests and ids only.
# - foresight_refs: what a decision derives from (a task, an episode, a source); a reference names only what this
#   individual holds, and a forgotten task, episode or source takes the decisions naming it (triggers), live and in a
#   replayed copy.
# - foresight_assoc: learned associations as numbers per (version, scope, kind, key); the `shared` scope holds only
#   keys of fixed words (no digit: no digest, no id) of the kinds that may cross domains.
# - foresight_versions: candidate -> shadow -> adopted; one adopted and one shadow at most; `replaced` is the adopted
#   version an adoption superseded (a rollback restores it).
# - foresight_corrections: the owner's corrections, scope-local, one active per (scope, rule).
FORESIGHT_VERSION = 38
FORESIGHT_TABLES = ("foresight_decisions", "foresight_refs", "foresight_assoc", "foresight_versions",
                    "foresight_corrections")
FORESIGHT_ID_PREFIXES = {"decision": "fd_", "assoc": "fa_", "version": "fv_", "correction": "fc_"}
FORESIGHT_CUE_WORDS = ("acknowledged_only", "common_origin", "contradiction", "identity_shifted",
                       "independent_observation", "information_gained", "redundant_confirmation", "reversible",
                       "stale")                                                   # relations.CUE_WORDS
FORESIGHT_CHOICES = ("ask", "defer", "finish", "fresh_read", "other_view", "repeat_acknowledgement", "retry",
                     "seek_separating_observation", "use_reflex")                 # relations.CHOICES
FORESIGHT_EFFECTS = ("target_changed", "contradiction_appeared", "goal_unresolved")   # relations.EFFECTS
FORESIGHT_RESOLUTIONS = ("supported", "contradicted", "unknown")                 # relations.RESOLUTIONS
FORESIGHT_ATTRIBUTIONS = ("observation_error", "action_failure", "poor_strategy", "environment_change",
                          "none")                                                 # relations.ATTRIBUTIONS
FORESIGHT_SOURCES = ("authoritative_read", "checker", "independent_check", "owner", "internal_readback", "replay",
                     "self_generated", "missing")                                 # relations.OUTCOME_SOURCES
FORESIGHT_POINTS = ("after_write", "before_retry", "skill_match", "before_finish",
                    "reading_order")                                              # relations.DECISION_POINTS
FORESIGHT_DOMAINS = ("action", "research")                                       # relations.DOMAINS
FORESIGHT_ROUTES = ("reflex", "intuition", "deliberate", "existing")             # relations.ROUTES
FORESIGHT_ASSOC_KINDS = ("world", "critic", "ego", "cue", "skill_exception", "order")    # relations.ASSOC_KINDS
FORESIGHT_SHARED_KINDS = ("world", "critic", "cue", "order")                     # learn.SHARED_KINDS
FORESIGHT_FIXED_SCOPES = ("shared", "no_project")                                # relations.FIXED_SCOPES
FORESIGHT_VERSION_STATES = ("candidate", "shadow", "adopted", "superseded", "rolled_back",
                            "retired")                                            # store.VERSION_STATES
FORESIGHT_VERSION_MOVES = (("candidate", "shadow"), ("shadow", "adopted"), ("adopted", "superseded"),
                           ("adopted", "rolled_back"), ("superseded", "adopted"), ("candidate", "retired"),
                           ("shadow", "retired"), ("superseded", "retired"),
                           ("rolled_back", "retired"))                            # store.VERSION_MOVES
FORESIGHT_DECIDERS = ("consolidation", "owner", "harness")                       # store.DECIDERS
FORESIGHT_REF_KINDS = ("task", "episode", "source")                              # store.REF_KINDS
FORESIGHT_MODES = ("observe", "shadow", "active")                                # config.MODES without `off`
FORESIGHT_CORRECTION_RULES = ("authoritative_view",)                             # store.CORRECTION_RULES
# Every word a foresight JSON value may hold, as a key or a value (store.JSON_WORDS).
FORESIGHT_JSON_WORDS = tuple(sorted(set(
    FORESIGHT_CUE_WORDS + FORESIGHT_CHOICES + FORESIGHT_EFFECTS + FORESIGHT_ROUTES
    + ("fresh_read", "independent", "other_view", "owner", "same_channel", "any")          # relations.CHANNELS, ANY
    + ("none", "learned_exception", "revoked")                                              # select.REFLEX_STATES
    + ("approved_reflex_applies", "candidates_disagree", "deliberable", "intuition_abstained", "intuition_supported",
       "no_estimate", "no_trigger", "nothing_learned", "reflex_exception", "reflex_revoked", "reserve_endangered",
       "significant_consequence", "unfamiliar")                                             # select.WHY
    + ("existing", "reflex_applies", "reflex_state", "write_uncertain", "budget_remaining", "verify_reserve",
       "age_seconds", "uncertainty", "channel", "env_class", "skill")                        # store.CONTEXT_KEYS
    + ("unresolved", "retries", "seconds")                                                   # store.CONSEQUENCE_KEYS
    + ("version", "assoc", "mode", "unlearned", "product", "shadow")                         # store.CONTRIBUTION_KEYS
    + ("records", "counted", "internal", "missing", "noise", "keys", "retired", "exceptions", "budget", "spent",
       "order", "priority", "uniform"))))                                                    # learn.SUMMARY_KEYS
_FORESIGHT_JSON_MAX = 8192
_FDIGEST64 = "[0-9a-f]" * 64
_FUUID = "-".join("[0-9a-f]" * n for n in (8, 4, 4, 4, 12))


def _fid(column, kind):
    return _id4(column, FORESIGHT_ID_PREFIXES[kind])


def _fref(atom):
    """SQL: the text `atom` is a reference a foresight JSON value may hold: a 16- or 64-hex digest, an id of foresight
    or of the nervous episodes and skills, or `source:<id>`."""
    ids = " OR ".join(f"{atom} GLOB '{p}{'[0-9a-f]' * 32}'" for p in (*FORESIGHT_ID_PREFIXES.values(), "ne_", "nk_"))
    return (f"((length({atom}) IN (16, 64) AND {atom} NOT GLOB '*[^0-9a-f]*') OR {ids} "
            f"OR ({atom} GLOB 'source:[1-9]*' AND substr({atom}, 8) NOT GLOB '*[^0-9]*' AND length({atom}) <= 26))")


def _fjson_bad(expr):
    """SQL: the JSON text `expr` (NULL: nothing to check) is not as json() writes it, is longer than
    _FORESIGHT_JSON_MAX bytes, or holds a null, a key or a text that is neither a word of FORESIGHT_JSON_WORDS nor
    (a text) a reference (_fref), a number beyond +-1e9, or a key written twice."""
    value = f"(CASE WHEN json_valid({expr}) THEN {expr} END)"
    words = _words(FORESIGHT_JSON_WORDS)
    return (f"({expr} IS NOT NULL AND ({value} IS NULL OR {expr} != json({expr}) "
            f"OR length(CAST({expr} AS BLOB)) > {_FORESIGHT_JSON_MAX} OR instr(CAST({expr} AS BLOB), x'00') > 0 "
            f"OR EXISTS (SELECT 1 FROM json_tree({value}) t WHERE t.type = 'null' "
            f"OR (t.type = 'text' AND t.atom NOT IN ({words}) AND NOT {_fref('t.atom')}) "
            f"OR (typeof(t.key) = 'text' AND t.key NOT IN ({words})) "
            f"OR (t.type IN ('integer','real') AND NOT (t.atom BETWEEN -1e9 AND 1e9))) OR {_w1_twice(expr)}))")


def _fjson_kind(column, kind, null=False):
    test = f"{_txt(column)} AND json_valid({column}) AND json_type({column}) = '{kind}'"
    return f"({column} IS NULL OR ({test}))" if null else f"({test})"


def _fscope(column):
    return (f"({_txt(column)} AND ({column} IN ({_words(FORESIGHT_FIXED_SCOPES)}) "
            f"OR {column} GLOB '{_FDIGEST64}'))")


def _fwords(column):
    """SQL: `column` is a cue text (relations.Cues.text: words joined by `+`, or `none`)."""
    return f"({_txt(column)} AND length({column}) BETWEEN 1 AND 512 AND {column} NOT GLOB '*[^a-z_+]*')"


_FDECISION_FIXED = ("id", "domain", "scope", "point", "step", "goal_digest", "subgoal_digest", "observations", "cues",
                    "allowed", "scores", "context", "route", "why", "chosen", "horizon", "expected",
                    "estimated_cost", "policy_version", "evidence", "mode", "committed_at")
_FDECISION_RESOLUTION = ("resolution", "outcome_source", "attribution", "observed", "consequence", "resolved_at")
_FDECISION_JSON = ("observations", "allowed", "scores", "context", "why", "expected", "evidence", "observed",
                   "consequence", "contribution")
_MIGRATION_38 = f"""
    CREATE TABLE IF NOT EXISTS foresight_decisions(
      id TEXT PRIMARY KEY CHECK({_fid("id", "decision")}),
      domain TEXT NOT NULL CHECK({_lcheck_words("domain", FORESIGHT_DOMAINS)}),
      scope TEXT NOT NULL CHECK({_fscope("scope")} AND scope != 'shared'),
      point TEXT NOT NULL CHECK({_lcheck_words("point", FORESIGHT_POINTS)}),
      step INTEGER NOT NULL CHECK({_lcount("step")}),
      goal_digest TEXT CHECK(goal_digest IS NULL OR goal_digest GLOB '{_FDIGEST64}'),
      subgoal_digest TEXT CHECK(subgoal_digest IS NULL OR subgoal_digest GLOB '{_FDIGEST64}'),
      observations TEXT NOT NULL DEFAULT '[]' CHECK({_fjson_kind("observations", "array")}),
      cues TEXT NOT NULL CHECK({_fwords("cues")}),
      allowed TEXT NOT NULL CHECK({_fjson_kind("allowed", "array")} AND json_array_length(allowed) >= 1),
      scores TEXT NOT NULL DEFAULT '{{}}' CHECK({_fjson_kind("scores", "object")}),
      context TEXT NOT NULL DEFAULT '{{}}' CHECK({_fjson_kind("context", "object")}),
      route TEXT CHECK({_lcheck_words("route", FORESIGHT_ROUTES, null=True)}),
      why TEXT NOT NULL DEFAULT '[]' CHECK({_fjson_kind("why", "array")}),
      chosen TEXT NOT NULL CHECK({_lcheck_words("chosen", FORESIGHT_CHOICES)}),
      horizon INTEGER NOT NULL CHECK(typeof(horizon) = 'integer' AND horizon BETWEEN 1 AND 1000),
      expected TEXT NOT NULL DEFAULT '[]' CHECK({_fjson_kind("expected", "array")}),
      estimated_cost REAL CHECK({_lprobability("estimated_cost", null=True)}),
      policy_version TEXT CHECK(policy_version IS NULL OR ({_fid("policy_version", "version")})),
      evidence TEXT NOT NULL DEFAULT '[]' CHECK({_fjson_kind("evidence", "array")}),
      mode TEXT NOT NULL CHECK({_lcheck_words("mode", FORESIGHT_MODES)}),
      committed_at REAL NOT NULL CHECK({_instant("committed_at")}),
      resolution TEXT CHECK({_lcheck_words("resolution", FORESIGHT_RESOLUTIONS, null=True)}),
      outcome_source TEXT CHECK({_lcheck_words("outcome_source", FORESIGHT_SOURCES, null=True)}),
      attribution TEXT CHECK({_lcheck_words("attribution", FORESIGHT_ATTRIBUTIONS, null=True)}),
      observed TEXT CHECK({_fjson_kind("observed", "array", null=True)}),
      consequence TEXT CHECK({_fjson_kind("consequence", "object", null=True)}),
      resolved_at REAL CHECK({_instant("resolved_at", null=True)}),
      contribution TEXT CHECK({_fjson_kind("contribution", "object", null=True)}),
      consolidated_in TEXT CHECK(consolidated_in IS NULL OR ({_fid("consolidated_in", "version")})),
      CHECK((resolution IS NULL) = (resolved_at IS NULL) AND (resolution IS NULL) = (outcome_source IS NULL)
        AND (resolution IS NULL) = (attribution IS NULL)),
      CHECK(resolution IS NOT NULL OR (observed IS NULL AND consequence IS NULL)),
      CHECK(outcome_source IS NOT 'missing' OR (resolution = 'unknown' AND observed IS NULL)),
      CHECK(resolved_at IS NULL OR resolved_at >= committed_at),
      CHECK(consolidated_in IS NULL OR resolution IS NOT NULL));
    CREATE INDEX IF NOT EXISTS foresight_decisions_scope ON foresight_decisions(scope, committed_at);
    CREATE INDEX IF NOT EXISTS foresight_decisions_pending ON foresight_decisions(consolidated_in, resolved_at);
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_never_replaced BEFORE INSERT ON foresight_decisions
      WHEN EXISTS (SELECT 1 FROM foresight_decisions WHERE id = NEW.id) OR {_rowid_taken("foresight_decisions")}
      {_lrefuse("a decision record is never written twice")};
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_words_i BEFORE INSERT ON foresight_decisions
      WHEN {" OR ".join(_fjson_bad(f"NEW.{c}") for c in _FDECISION_JSON)}
      {_lrefuse("a decision record holds numbers, fixed words, digests and ids only")};
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_words_u BEFORE UPDATE ON foresight_decisions
      WHEN {" OR ".join(_fjson_bad(f"NEW.{c}") for c in _FDECISION_JSON)}
      {_lrefuse("a decision record holds numbers, fixed words, digests and ids only")};
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_fixed BEFORE UPDATE ON foresight_decisions
      WHEN {" OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in (*_FDECISION_FIXED, "rowid"))}
      {_lrefuse("a decision is committed before its result is observed and never rewritten")};
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_resolved_once BEFORE UPDATE ON foresight_decisions
      WHEN OLD.resolved_at IS NOT NULL AND ({" OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in _FDECISION_RESOLUTION)})
      {_lrefuse("a decision is resolved once")};
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_contribution_once BEFORE UPDATE OF contribution
      ON foresight_decisions WHEN OLD.contribution IS NOT NULL AND NEW.contribution IS NOT OLD.contribution
      {_lrefuse("a decision's contribution is written once")};
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_consolidated_once BEFORE UPDATE OF consolidated_in
      ON foresight_decisions WHEN OLD.consolidated_in IS NOT NULL AND NEW.consolidated_in IS NOT NULL
      AND NEW.consolidated_in IS NOT OLD.consolidated_in
      {_lrefuse("a decision is consolidated into one version")};
    CREATE TABLE IF NOT EXISTS foresight_refs(
      decision_id TEXT NOT NULL CHECK({_fid("decision_id", "decision")}),
      kind TEXT NOT NULL CHECK({_lcheck_words("kind", FORESIGHT_REF_KINDS)}),
      ref TEXT NOT NULL CHECK({_txt("ref")} AND (
        (kind = 'task' AND length(ref) = 36 AND ref GLOB '{_FUUID}')
        OR (kind = 'episode' AND ref GLOB 'ne_{'[0-9a-f]' * 32}' AND length(ref) = 35)
        OR (kind = 'source' AND ref GLOB '[1-9]*' AND ref NOT GLOB '*[^0-9]*' AND length(ref) <= 19))),
      PRIMARY KEY(decision_id, kind, ref));
    CREATE INDEX IF NOT EXISTS foresight_refs_ref ON foresight_refs(kind, ref);
    CREATE TRIGGER IF NOT EXISTS foresight_refs_name_what_is_held BEFORE INSERT ON foresight_refs
      WHEN NOT EXISTS (SELECT 1 FROM foresight_decisions WHERE id = NEW.decision_id)
        OR (NEW.kind = 'task' AND NOT EXISTS (SELECT 1 FROM web_tasks WHERE id = NEW.ref))
        OR (NEW.kind = 'episode' AND NOT EXISTS (SELECT 1 FROM nervous_episodes WHERE id = NEW.ref))
        OR (NEW.kind = 'source' AND NOT EXISTS (SELECT 1 FROM web_sources WHERE id = CAST(NEW.ref AS INTEGER)))
      {_lrefuse("a decision reference names only what this individual holds")};
    CREATE TRIGGER IF NOT EXISTS foresight_refs_fixed BEFORE UPDATE ON foresight_refs
      {_lrefuse("a decision reference is never rewritten")};
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_cascade AFTER DELETE ON foresight_decisions
      BEGIN DELETE FROM foresight_refs WHERE decision_id = OLD.id; END;
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_follow_task AFTER DELETE ON web_tasks
      BEGIN DELETE FROM foresight_decisions WHERE id IN
        (SELECT decision_id FROM foresight_refs WHERE kind = 'task' AND ref = OLD.id); END;
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_follow_episode AFTER DELETE ON nervous_episodes
      BEGIN DELETE FROM foresight_decisions WHERE id IN
        (SELECT decision_id FROM foresight_refs WHERE kind = 'episode' AND ref = OLD.id); END;
    CREATE TRIGGER IF NOT EXISTS foresight_decisions_follow_source AFTER DELETE ON web_sources
      BEGIN DELETE FROM foresight_decisions WHERE id IN
        (SELECT decision_id FROM foresight_refs WHERE kind = 'source' AND ref = CAST(OLD.id AS TEXT)); END;
    CREATE TABLE IF NOT EXISTS foresight_versions(
      id TEXT PRIMARY KEY CHECK({_fid("id", "version")}),
      parent TEXT CHECK(parent IS NULL OR ({_fid("parent", "version")})),
      replaced TEXT CHECK(replaced IS NULL OR ({_fid("replaced", "version")})),
      generation INTEGER NOT NULL CHECK({_lcount("generation")}),
      state TEXT NOT NULL CHECK({_lcheck_words("state", FORESIGHT_VERSION_STATES)}),
      decided_by TEXT NOT NULL CHECK({_lcheck_words("decided_by", FORESIGHT_DECIDERS)}),
      created_at REAL NOT NULL CHECK({_instant("created_at")}),
      decided_at REAL NOT NULL CHECK({_instant("decided_at")} AND decided_at >= created_at),
      summary TEXT NOT NULL DEFAULT '{{}}' CHECK({_fjson_kind("summary", "object")}),
      CHECK(parent IS NOT id AND replaced IS NOT id));
    CREATE UNIQUE INDEX IF NOT EXISTS foresight_versions_one_adopted ON foresight_versions((1))
      WHERE state = 'adopted';
    CREATE UNIQUE INDEX IF NOT EXISTS foresight_versions_one_shadow ON foresight_versions((1))
      WHERE state = 'shadow';
    CREATE TRIGGER IF NOT EXISTS foresight_versions_never_replaced BEFORE INSERT ON foresight_versions
      WHEN EXISTS (SELECT 1 FROM foresight_versions WHERE id = NEW.id) OR {_rowid_taken("foresight_versions")}
        OR (NEW.parent IS NOT NULL AND NOT EXISTS (SELECT 1 FROM foresight_versions WHERE id = NEW.parent))
        OR {_fjson_bad("NEW.summary")}
      {_lrefuse("a version is written once, after its parent, with numbers and fixed words")};
    {_ltransition("foresight_versions", "state", FORESIGHT_VERSION_MOVES, "a foresight version")};
    CREATE TRIGGER IF NOT EXISTS foresight_versions_fixed BEFORE UPDATE ON foresight_versions
      WHEN {" OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in ("id", "parent", "generation", "created_at", "rowid"))}
        OR NEW.decided_at < OLD.decided_at OR (OLD.replaced IS NOT NULL AND NEW.replaced IS NOT OLD.replaced)
        OR {_fjson_bad("NEW.summary")}
      {_lrefuse("a version's lineage is never rewritten")};
    CREATE TABLE IF NOT EXISTS foresight_assoc(
      id TEXT PRIMARY KEY CHECK({_fid("id", "assoc")}),
      version TEXT NOT NULL CHECK({_fid("version", "version")}),
      scope TEXT NOT NULL CHECK({_fscope("scope")}),
      kind TEXT NOT NULL CHECK({_lcheck_words("kind", FORESIGHT_ASSOC_KINDS)}),
      key TEXT NOT NULL CHECK({_txt("key")} AND length(key) BETWEEN 1 AND 600
        AND key NOT GLOB '*[^a-z0-9_+|]*'),
      n REAL NOT NULL CHECK(typeof(n) IN ('real','integer') AND n >= 0),
      s REAL NOT NULL CHECK(typeof(s) IN ('real','integer') AND s >= 0),
      ss REAL NOT NULL CHECK(typeof(ss) IN ('real','integer') AND ss >= 0),
      hi REAL NOT NULL CHECK(typeof(hi) IN ('real','integer') AND hi >= 0),
      missing INTEGER NOT NULL CHECK({_lcount("missing")}),
      internal INTEGER NOT NULL CHECK({_lcount("internal")}),
      contradictions INTEGER NOT NULL CHECK({_lcount("contradictions")}),
      at REAL CHECK({_instant("at", null=True)}),
      last_at REAL CHECK({_instant("last_at", null=True)}),
      state TEXT NOT NULL CHECK(state IN ('active','retired')),
      UNIQUE(version, scope, kind, key),
      CHECK(scope != 'shared' OR (kind IN ({_words(FORESIGHT_SHARED_KINDS)})
        AND key NOT GLOB '*[^a-z_+|]*')));
    CREATE TRIGGER IF NOT EXISTS foresight_assoc_version_held BEFORE INSERT ON foresight_assoc
      WHEN NOT EXISTS (SELECT 1 FROM foresight_versions WHERE id = NEW.version AND state != 'retired')
      {_lrefuse("an association belongs to a version this individual holds")};
    CREATE TABLE IF NOT EXISTS foresight_corrections(
      id TEXT PRIMARY KEY CHECK({_fid("id", "correction")}),
      scope TEXT NOT NULL CHECK({_fscope("scope")} AND scope != 'shared'),
      rule TEXT NOT NULL CHECK({_lcheck_words("rule", FORESIGHT_CORRECTION_RULES)}),
      value TEXT NOT NULL CHECK({_txt("value")} AND length(value) BETWEEN 1 AND 64
        AND value NOT GLOB '*[^a-z0-9_.:-]*'),
      at REAL NOT NULL CHECK({_instant("at")}),
      support INTEGER NOT NULL DEFAULT 0 CHECK({_lcount("support")}),
      contradiction INTEGER NOT NULL DEFAULT 0 CHECK({_lcount("contradiction")}),
      state TEXT NOT NULL CHECK(state IN ('active','withdrawn')),
      withdrawn_at REAL CHECK({_instant("withdrawn_at", null=True)}),
      CHECK((state = 'withdrawn') = (withdrawn_at IS NOT NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS foresight_corrections_one_active ON foresight_corrections(scope, rule)
      WHERE state = 'active';
    CREATE TRIGGER IF NOT EXISTS foresight_corrections_never_replaced BEFORE INSERT ON foresight_corrections
      WHEN EXISTS (SELECT 1 FROM foresight_corrections WHERE id = NEW.id) OR {_rowid_taken("foresight_corrections")}
      {_lrefuse("a correction is never written twice")};
    CREATE TRIGGER IF NOT EXISTS foresight_corrections_fixed BEFORE UPDATE ON foresight_corrections
      WHEN {" OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in ("id", "scope", "rule", "value", "at", "rowid"))}
        OR NEW.support < OLD.support OR NEW.contradiction < OLD.contradiction
        OR (OLD.state = 'withdrawn' AND NEW.state IS NOT 'withdrawn')
      {_lrefuse("a correction's statement is never rewritten and its counts never go down")}
    """

# ---- version 39 (RELATIONAL: what was said in conversation and what was learned about talking with each person) -----
# dialogue/store.py and dialogue/learn.py write these tables and nothing else does (the triggers are the forget's and
# the voice transcript's cascade). Instants are seconds since the epoch (REAL).
# - dialogue_turns: one exchange: what a person said, the reply, the cues read from it and how the reply was formed.
#   `person` is 'owner' or a Pocket family's digest: nothing is ever read across persons. It expires (dialogue/config.py
#   keep_days) and goes with its voice session.
# - dialogue_evidence: one observation about how this person wants to be talked to: a dimension (fixed word) or a note
#   in the person's own words (`said`). It outlives its turn's expiry (numbers and the person's instruction) and never a
#   forget of it (store.forget_turns deletes both).
# - dialogue_habits: what consolidation learned from the evidence, versioned: trial -> adopted -> retired. Fixed words
#   and numbers only. One adopted row per (person, dimension, situation).
# - dialogue_forgotten: ids of forgotten turns and evidence, payload-free, so a restore never brings them back.
DIALOGUE_VERSION = 39
DIALOGUE_TABLES = ("dialogue_turns", "dialogue_evidence", "dialogue_habits", "dialogue_forgotten")
DIALOGUE_DIMENSIONS = ("warmth", "directness", "humour", "vocabulary", "formality", "length", "expressiveness",
                       "depth", "critique", "initiative", "illustration", "formatting", "focus")   # style.DIMENSIONS
DIALOGUE_SITUATIONS = ("any", "casual", "technical", "heavy", "exploring", "task")                 # cues.SITUATIONS
_DPERSON = f"{_txt('person')} AND length(person) BETWEEN 1 AND 64"
_DDIM = f"dimension IN ({', '.join(repr(d) for d in DIALOGUE_DIMENSIONS)}"
_DSIT = f"situation IN ({', '.join(repr(d) for d in DIALOGUE_SITUATIONS)})"
_MIGRATION_39 = f"""
    CREATE TABLE IF NOT EXISTS dialogue_turns(
      id TEXT PRIMARY KEY CHECK({_id4("id", "dt_")}),
      person TEXT NOT NULL CHECK({_DPERSON}),
      thread TEXT NOT NULL CHECK({_id4("thread", "dh_")}),
      surface TEXT NOT NULL CHECK({_txt("surface")} AND length(surface) BETWEEN 1 AND 32),
      voice_session TEXT CHECK(voice_session IS NULL OR ({_txt("voice_session")} AND length(voice_session) <= 64)),
      request TEXT CHECK(request IS NULL OR ({_txt("request")} AND length(request) <= 64)),
      said TEXT NOT NULL CHECK({_txt("said")} AND length(said) BETWEEN 1 AND 8000),
      reply TEXT NOT NULL CHECK({_txt("reply")} AND length(reply) <= 20000),
      situation TEXT NOT NULL CHECK({_DSIT}),
      look_up TEXT CHECK(look_up IS NULL OR ({_txt("look_up")} AND length(look_up) <= 2000)),
      detail TEXT NOT NULL DEFAULT '{{}}' CHECK(json_valid(detail) AND json_type(detail) = 'object'),
      examined INTEGER NOT NULL DEFAULT 0 CHECK(examined IN (0, 1)),
      at REAL NOT NULL CHECK({_instant("at")}));
    CREATE INDEX IF NOT EXISTS dialogue_turns_person ON dialogue_turns(person, at);
    CREATE INDEX IF NOT EXISTS dialogue_turns_thread ON dialogue_turns(thread, at);
    CREATE UNIQUE INDEX IF NOT EXISTS dialogue_turns_request ON dialogue_turns(person, request)
      WHERE request IS NOT NULL;
    CREATE TABLE IF NOT EXISTS dialogue_evidence(
      id TEXT PRIMARY KEY CHECK({_id4("id", "de_")}),
      person TEXT NOT NULL CHECK({_DPERSON}),
      turn_id TEXT REFERENCES dialogue_turns(id) ON DELETE SET NULL,
      thread TEXT CHECK(thread IS NULL OR ({_id4("thread", "dh_")})),
      dimension TEXT NOT NULL CHECK({_DDIM}, 'note')),
      direction INTEGER NOT NULL CHECK(direction IN (-1, 0, 1)),
      scope TEXT NOT NULL CHECK(scope IN ('thread', 'situation', 'always')),
      situation TEXT NOT NULL CHECK({_DSIT}),
      source TEXT NOT NULL CHECK(source IN ('said', 'feedback', 'manner', 'set')),
      weight REAL NOT NULL CHECK(typeof(weight) = 'real' AND weight > 0 AND weight <= 4),
      said TEXT CHECK(said IS NULL OR ({_txt("said")} AND length(said) BETWEEN 1 AND 300)),
      state TEXT NOT NULL DEFAULT 'active' CHECK(state IN ('active', 'withdrawn')),
      at REAL NOT NULL CHECK({_instant("at")}),
      CHECK((dimension = 'note') = (direction = 0)),
      CHECK(dimension != 'note' OR said IS NOT NULL),
      CHECK(scope != 'thread' OR thread IS NOT NULL));
    CREATE INDEX IF NOT EXISTS dialogue_evidence_person ON dialogue_evidence(person, dimension, at);
    CREATE INDEX IF NOT EXISTS dialogue_evidence_turn ON dialogue_evidence(turn_id);
    CREATE TABLE IF NOT EXISTS dialogue_habits(
      id TEXT PRIMARY KEY CHECK({_id4("id", "db_")}),
      person TEXT NOT NULL CHECK({_DPERSON}),
      dimension TEXT NOT NULL CHECK({_DDIM})),
      situation TEXT NOT NULL CHECK({_DSIT}),
      direction INTEGER NOT NULL CHECK(direction IN (-1, 1)),
      state TEXT NOT NULL CHECK(state IN ('trial', 'adopted', 'retired')),
      basis TEXT NOT NULL CHECK(json_valid(basis) AND json_type(basis) = 'object'),
      reason TEXT NOT NULL DEFAULT '' CHECK({_txt("reason")} AND reason NOT GLOB '*[^a-z_]*' AND length(reason) <= 40),
      created_at REAL NOT NULL CHECK({_instant("created_at")}),
      changed_at REAL NOT NULL CHECK({_instant("changed_at")}));
    CREATE UNIQUE INDEX IF NOT EXISTS dialogue_habits_one_adopted ON dialogue_habits(person, dimension, situation)
      WHERE state = 'adopted';
    CREATE TABLE IF NOT EXISTS dialogue_forgotten(
      id TEXT PRIMARY KEY CHECK({_txt("id")} AND length(id) BETWEEN 1 AND 64),
      at REAL NOT NULL CHECK({_instant("at")}));
    CREATE TRIGGER IF NOT EXISTS dialogue_turns_voice_gone AFTER DELETE ON voice_sessions
      BEGIN DELETE FROM dialogue_evidence WHERE turn_id IN (SELECT id FROM dialogue_turns WHERE voice_session = OLD.id);
            DELETE FROM dialogue_turns WHERE voice_session = OLD.id; END
    """

# ---- version 40 (Day 1 package 2: what the person told about themselves and the people in their life) -------------
# dialogue/facts.py writes this table and nothing else does. One row per thing a person stated in their own words in a
# conversation (never Neuro's reply, a web page, a file or a tool's output): whom it is about ("me", "my sister"), what
# about them (a fixed-shape key such as "allergy" or "favourite colour"), the value, whether they said it with a doubt,
# their own sentence and the exchange it came from. A correction replaces the current value (state 'replaced', kept as
# history); a forget deletes the row (its id goes to dialogue_forgotten), and the row goes with its exchange whatever
# removes that (a forget, the expiry, a voice session's or a family's removal: ON DELETE CASCADE, and facts.replay in a
# restored or rewritten copy, whose connection does not enforce foreign keys).
FACTS_VERSION = 40
_MIGRATION_40 = f"""
    CREATE TABLE IF NOT EXISTS dialogue_facts(
      id TEXT PRIMARY KEY CHECK({_id4("id", "df_")}),
      person TEXT NOT NULL CHECK({_DPERSON}),
      about TEXT NOT NULL CHECK({_txt("about")} AND length(about) BETWEEN 1 AND 80),
      key TEXT NOT NULL CHECK({_txt("key")} AND length(key) BETWEEN 1 AND 60),
      value TEXT NOT NULL CHECK({_txt("value")} AND length(value) BETWEEN 1 AND 200),
      doubt INTEGER NOT NULL DEFAULT 0 CHECK(doubt IN (0, 1)),
      said TEXT NOT NULL CHECK({_txt("said")} AND length(said) BETWEEN 1 AND 300),
      turn_id TEXT NOT NULL REFERENCES dialogue_turns(id) ON DELETE CASCADE,
      state TEXT NOT NULL DEFAULT 'current' CHECK(state IN ('current', 'replaced')),
      replaced_at REAL CHECK({_instant("replaced_at", null=True)}),
      at REAL NOT NULL CHECK({_instant("at")}),
      CHECK((state = 'replaced') = (replaced_at IS NOT NULL)));
    CREATE INDEX IF NOT EXISTS dialogue_facts_person ON dialogue_facts(person, state, about, key);
    CREATE INDEX IF NOT EXISTS dialogue_facts_turn ON dialogue_facts(turn_id);
    """
DIALOGUE_TABLES += ("dialogue_facts",)

def _migration_41() -> str:
    """Day 1 package 5 (owner's execution prompt, item 6; the lead's decision): nervous_grants is rebuilt with
    "owner_console" among the words of `created_by` and `revoked_by`; nothing else of the table changes. Every row is
    copied as it is, in id order, and the index and the table's triggers are made again from version 29's own text. It
    runs inside migrate()'s one transaction: a kill at any point leaves version 40 as it was, and a second run starts
    again from there."""
    start = _MIGRATION_NERVOUS_W1.index("    CREATE TABLE IF NOT EXISTS nervous_grants(")
    end = _MIGRATION_NERVOUS_W1.index("    -- Daily accounting per grant")
    table = _MIGRATION_NERVOUS_W1[start:end]
    for column, old, new, null in (("created_by", _W1_GRANT_WRITERS, NERVOUS_GRANT_WRITERS, False),
                                   ("revoked_by", _W1_GRANT_REVOKERS, NERVOUS_GRANT_REVOKERS, True)):
        was, now = _lcheck_words(column, old, null=null), _lcheck_words(column, new, null=null)
        if table.count(was) != 1:
            raise AssertionError(f"version 29's check of {column} is not where version 41 expects it")
        table = table.replace(was, now)
    names = ", ".join(_NGRANT_COLUMNS + ("revoked_at", "revoked_by"))
    return ("DROP TABLE IF EXISTS temp.nervous_grants_41;\n"
            f"CREATE TEMP TABLE nervous_grants_41 AS SELECT {names} FROM main.nervous_grants;\n"
            "DROP TABLE main.nervous_grants;\n" + table
            + f"INSERT INTO main.nervous_grants({names}) SELECT {names} FROM temp.nervous_grants_41 ORDER BY id;\n"
            "DROP TABLE temp.nervous_grants_41;\n")


_MIGRATION_41 = _migration_41()

# Version 42 (CONTINUAL): what the scheduled learning process keeps (growth/), what Rest keeps (rest/) and two side
# tables of the nervous record, after a rebuild of nervous_skills that lets a skill be quarantined and reviewed. No
# column holds text of the owner's: ids, digests, fixed words, numbers, days and the public address of a source. JSON
# values hold numbers, words and typed references of the kinds of _GROWTH_JSON_REFS, whose ids are random; a task, a
# knowledge item and a claim are named only by a row of growth_refs, which goes by trigger with what it names.
# Every table is empty until the owner turns `rest` on. The words are the one list growth/vocab.py and rest/ read.
GROWTH_VERSION = 42
GROWTH_TABLES = ("growth_opportunities", "growth_refs", "growth_steps", "growth_forecasts", "growth_methods",
                 "growth_method_links", "growth_sources", "growth_days")
REST_TABLES = ("rest_marks", "rest_gaps", "rest_watch", "rest_periods")
NERVOUS_GROWTH_TABLES = ("nervous_trial_days", "nervous_reviews")      # nervous/record.py writes them
GROWTH_ID_PREFIXES = {"opportunity": "go_", "step": "gs_", "forecast": "gf_", "method": "gm_", "source": "gx_"}
REST_ID_PREFIXES = {"period": "rp_"}
GROWTH_KINDS = ("atomic", "composite", "upgrade", "consolidate", "retire", "review", "research", "method")
GROWTH_SOURCES_OF_NEED = ("repeat_success", "slow_path", "failure", "correction", "retry", "abandoned",
                          "rejected_candidate", "near_match", "composition_gap", "one_off", "forecast", "external",
                          "lifecycle", "method")
GROWTH_STATES = ("noted", "screened", "planned", "building", "testing", "gated", "active", "retained", "rejected",
                 "inactive", "expired", "withdrawn", "lapsed")
GROWTH_CLOSED_STATES = ("rejected", "inactive", "expired", "withdrawn", "retained", "lapsed")
GROWTH_UNDECIDED_STATES = ("noted", "screened", "planned", "building", "testing", "gated")
GROWTH_TRANSITIONS = (
    ("noted", "screened"), ("screened", "planned"), ("planned", "building"), ("building", "testing"),
    ("testing", "gated"), ("gated", "active"), ("active", "retained"),
    ("building", "planned"), ("testing", "planned"), ("gated", "planned"),       # a pinned version changed
    ("active", "lapsed"), ("retained", "lapsed"), ("active", "withdrawn"),
) + tuple((s, end) for s in GROWTH_UNDECIDED_STATES for end in ("rejected", "inactive", "expired", "withdrawn"))
GROWTH_HOLDS = ("budget", "evidence", "grant", "sleep_reserved", "suppressed", "research_off")
GROWTH_WAYS = ("reuse", "adapt", "compose", "induce", "primitive", "none")
GROWTH_RETENTION = ("held", "lost", "unknown")
GROWTH_STEP_KINDS = ("review", "plan", "induce", "compose", "trial", "gate", "research", "harvest", "settle", "locate",
                     "challenge", "compare", "lifecycle")
GROWTH_STEP_STATES = ("queued", "leased", "done", "failed", "cancelled", "expired")
GROWTH_STEP_FINISHED = ("done", "failed", "cancelled", "expired")
GROWTH_STEP_TRANSITIONS = (("queued", "leased"), ("leased", "queued"), ("queued", "cancelled"),
                           ("queued", "expired")) + tuple(("leased", s) for s in GROWTH_STEP_FINISHED)
GROWTH_MODES = ("rest", "sleep", "use")
GROWTH_REF_OWNERS = ("opportunity", "forecast", "step", "source", "method")
GROWTH_REF_ROLES = ("evidence", "against", "subject", "component", "result", "task", "knowledge", "claim", "cycle",
                    "period", "hint")
GROWTH_REF_KINDS = ("episode", "skill", "trial", "task", "knowledge", "claim", "review", "opportunity", "method",
                    "source")
GROWTH_FORECAST_KINDS = ("need", "step_choice", "availability", "hypothesis", "method_effect", "abstain")
GROWTH_DEMANDS = ("solicited", "scheduled", "spontaneous")
GROWTH_CHECK_WORDS = ("request_matched", "step_finished", "gap_lasted", "advantage_seen", "delayed_success")
GROWTH_FORECAST_STATES = ("open", "resolved", "revised")
GROWTH_OUTCOMES = ("hit", "miss", "failed", "expired", "unknown")
GROWTH_STAGES = ("discovery", "development", "validation", "retention", "selection")
GROWTH_METHOD_STATES = ("baseline", "challenger", "adopted", "rejected", "reverted", "superseded")
GROWTH_METHOD_TRANSITIONS = (("baseline", "superseded"), ("challenger", "adopted"), ("challenger", "rejected"),
                             ("adopted", "reverted"), ("adopted", "superseded"), ("superseded", "adopted"))
GROWTH_SOURCE_TYPES = ("repository", "paper", "tool")
GROWTH_SOURCE_EVIDENCE = ("live", "cached", "simulated")
GROWTH_SOURCE_STATES = ("provisional", "used", "contradicted", "withdrawn", "unchanged")
GROWTH_SOURCE_TRANSITIONS = (("provisional", "used"), ("provisional", "contradicted"), ("provisional", "withdrawn"),
                             ("used", "contradicted"), ("used", "withdrawn"))
REST_MODALITIES = ("typed", "voice", "pocket", "tool")
REST_GAP_ENDS = ("returned", "censored_suspend", "censored_down", "censored_stale", "censored_restore")
REST_SESSIONS = ("brief", "short", "long")
REST_UNCERTAIN = ("suspend", "downtime", "stale", "clock", "restore")
REST_CLOSE_REASONS = ("user_returned", "sleep_boundary", "no_work", "no_time", "quiet", "audio", "pressure",
                      "writes_paused", "halted", "budget_spent", "lost", "error", "restored", "rest_off",
                      "sleep_only")                 # sleep_only: Rest is on, and learns during Sleep only
REST_ENTRIES = ("fixed", "fallback", "personal")
REST_HANDOFFS = ("to_sleep", "from_sleep", "both")
NERVOUS_REVIEW_TRIGGERS = ("inactive", "overdue", "evidence_changed", "dependency_changed", "live_failure",
                           "near_duplicate", "method_reverted", "restore")                     # vocab.REVIEW_TRIGGERS
NERVOUS_REVIEW_DECISIONS = ("keep", "retest", "consolidate", "upgrade", "quarantine", "revert",
                            "retire")                                                          # vocab.REVIEW_DECISIONS
# The kinds a JSON value may name, and their ids: all random, none made from a word of the owner's.
_GROWTH_JSON_REFS = {**{k: GROWTH_ID_PREFIXES[k] for k in GROWTH_ID_PREFIXES},
                     **{k: NERVOUS_ID_PREFIXES[k] for k in ("episode", "skill", "trial", "review")}}
_GROWTH_JSON_MAX = 8192             # bytes of one JSON value


def _g_one_of(column, words):
    """SQL: `column` is '' or one of `words`."""
    return _lcheck_words(column, ("", *words))


def _g_hex(column, n):
    return f"({_txt(column)} AND length({column}) = {n} AND {column} NOT GLOB '*[^0-9a-f]*')"


def _g_token(expr):
    """SQL: `expr` is a fixed word, a digest or a number's name: 1 to 64 of a-z, 0-9 and '_'."""
    return f"(length({expr}) BETWEEN 1 AND 64 AND {expr} NOT GLOB '*[^a-z0-9_]*')"


def _g_ref(expr, kinds=tuple(_GROWTH_JSON_REFS)):
    """SQL: `expr` is one typed reference "<kind>:<id>" of `kinds`."""
    return "(" + " OR ".join(f"{expr} GLOB '{k}:{_GROWTH_JSON_REFS[k]}{'[0-9a-f]' * 32}'" for k in kinds) + ")"


def _g_day(column):
    return (f"({_txt(column)} AND {column} GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]' "
            f"AND date({column}) IS {column})")


def _g_json_bad(expr, kind="object"):
    """SQL: the JSON text `expr` holds more than numbers, words (_g_token), typed references and true or false, or an
    object key that is no short word: no text of a request, a page or a name can be stored."""
    value = f"(CASE WHEN json_valid({expr}) AND json_type({expr}) = '{kind}' THEN {expr} END)"
    return (f"({value} IS NULL OR EXISTS (SELECT 1 FROM json_tree({value}) t WHERE t.type = 'null' "
            f"OR (t.type = 'text' AND NOT {_g_token('t.atom')} AND NOT {_g_ref('t.atom')}) "
            f"OR (typeof(t.key) = 'text' AND (length(t.key) NOT BETWEEN 1 AND 32 OR t.key GLOB '*[^a-z0-9_]*'))))")


def _g_json_triggers(table, columns, what):
    """The triggers that refuse such JSON in `columns` ({name: JSON type}; a NULL is not looked at)."""
    bad = " OR ".join(f"(NEW.{c} IS NOT NULL AND {_g_json_bad(f'NEW.{c}', kind)})" for c, kind in columns.items())
    message = _lrefuse(f"{what} holds figures, fixed words and references only")
    return (f"CREATE TRIGGER IF NOT EXISTS {table}_words_only_i BEFORE INSERT ON {table} WHEN {bad} {message};\n"
            f"    CREATE TRIGGER IF NOT EXISTS {table}_words_only_u BEFORE UPDATE OF {', '.join(columns)} ON {table} "
            f"WHEN {bad} {message};")


def _g_changed(columns):
    return " OR ".join(f"NEW.{c} IS NOT OLD.{c}" for c in columns)


def _g_only_cleared(table):
    return f"""CREATE TRIGGER IF NOT EXISTS {table}_project_only_cleared BEFORE UPDATE OF project_digest ON {table}
      WHEN NEW.project_digest IS NOT OLD.project_digest AND NEW.project_digest IS NOT NULL
      {_lrefuse("a row's project is only ever cleared")};"""


def _rebuild_nervous_skills() -> str:
    """nervous_skills again with the words, moves and holdings of today (NERVOUS_SKILL_*) in place of version 31's.
    Every row is copied as it is, with its rowid; the table, its indexes and its triggers are made from the texts of
    the versions that made them (31, and 32's trigger for a skill from a device). The names the file held before are
    kept in a temporary table and compared at the end of the migration (_SKILLS_KEPT)."""
    def between(text, start, end):
        i = text.index(start)
        return text[i:text.index(end, i)]

    table = between(_MIGRATION_NERVOUS_W3, "    CREATE TABLE IF NOT EXISTS nervous_skills(",
                    "    -- The trials of a skill")
    holds = "CHECK(" + " OR ".join(f"(state = '{s}' AND reason = '{r}')" for s, r in _W3_SKILL_HOLDS) + ")"
    moves = _skill_moves(_W3_SKILL_TRANSITIONS)
    for was, now in ((_lcheck_words("state", _W3_SKILL_STATES), _lcheck_words("state", NERVOUS_SKILL_STATES)),
                     (_lcheck_words("reason", _W3_SKILL_REASONS), _lcheck_words("reason", NERVOUS_SKILL_REASONS)),
                     (holds, "CHECK(" + " OR ".join(f"(state = '{s}' AND reason = '{r}')"
                                                    for s, r in NERVOUS_SKILL_HOLDS) + ")"),
                     (moves, _skill_moves(NERVOUS_SKILL_TRANSITIONS))):
        if table.count(was) != 1:
            raise AssertionError("version 31's nervous_skills is not what version 42 expects")
        table = table.replace(was, now)
    create = table.index("    CREATE UNIQUE INDEX")          # the rows go in before the triggers are made
    cascade = between(_MIGRATION_NERVOUS_W3, "    CREATE TRIGGER IF NOT EXISTS nervous_skills_cascade",
                      "    -- The forget of a source episode")
    device = between(_MIGRATION_NERVOUS_W5, "    CREATE TRIGGER IF NOT EXISTS nervous_skills_device_origin_by_owner",
                     "END;") + "END;\n"
    names = ", ".join(("rowid", *_NSKILL_COLUMNS))
    return (_SKILLS_BEFORE + "DROP TABLE IF EXISTS temp.nervous_skills_42;\n"
            f"CREATE TEMP TABLE nervous_skills_42 AS SELECT rowid AS n, {', '.join(_NSKILL_COLUMNS)} "
            "FROM main.nervous_skills;\n"
            "DROP TABLE main.nervous_skills;\n" + table[:create]
            + f"INSERT INTO main.nervous_skills({names}) SELECT n, {', '.join(_NSKILL_COLUMNS)} "
            "FROM temp.nervous_skills_42 ORDER BY n;\n"
            "DROP TABLE temp.nervous_skills_42;\n" + table[create:] + cascade + device)


_NSKILL_COLUMNS = ("id", "lineage", "version", "state", "reason", "environment", "env_class", "intent_class", "verbs",
                   "body", "body_digest", "support", "trials_passed", "trials_failed", "regressions_failed",
                   "live_passed", "live_failed", "live_streak_failed", "lower", "evidence", "ledger_id",
                   "origin_device", "created_at", "state_at", "updated_at")


def _names_kept(table) -> tuple[str, str]:
    """(before, after) a rebuild of `table`: a trigger or an index the table had and the rebuild did not make again stops
    the migration, which is rolled back."""
    on = (f"SELECT name FROM main.sqlite_master WHERE tbl_name = '{table}' AND type IN ('trigger','index') "
          "AND sql IS NOT NULL")
    return (f"DROP TABLE IF EXISTS temp.{table}_had_42;\nCREATE TEMP TABLE {table}_had_42 AS {on};\n",
            f"DROP TABLE IF EXISTS temp.{table}_lost_42;\n"
            f"CREATE TEMP TABLE {table}_lost_42(n INTEGER "
            f"CONSTRAINT {table}_keeps_every_trigger_and_index CHECK(n = 0));\n"
            f"INSERT INTO temp.{table}_lost_42 SELECT count(*) FROM temp.{table}_had_42 WHERE name NOT IN ({on});\n"
            f"DROP TABLE temp.{table}_lost_42;\nDROP TABLE temp.{table}_had_42;\n")


_SKILLS_BEFORE, _SKILLS_KEPT = _names_kept("nervous_skills")


def _rebuild_sleep_agenda() -> str:
    """sleep_agenda again, for an item that stands on an opportunity (growth's look outside in Sleep). Every row is
    copied as it is, with its rowid."""
    columns = ("id, kind, ref, subject_digest, status, attempts, created_cycle, last_cycle, parent, task_id, created_at, "
               "updated_at")
    before, kept = _names_kept("sleep_agenda")
    table = _sleep_agenda(f"({_sleep_ref('ref')} OR ({_g_ref('ref', ('opportunity',))}))")
    create = table.index("CREATE TRIGGER")               # the rows go in before the triggers are made
    return (before + "DROP TABLE IF EXISTS temp.sleep_agenda_42;\n"
            f"CREATE TEMP TABLE sleep_agenda_42 AS SELECT rowid AS n, {columns} FROM main.sleep_agenda;\n"
            "DROP TABLE main.sleep_agenda;\n" + table[:create]
            + f"INSERT INTO main.sleep_agenda(rowid, {columns}) SELECT n, {columns} FROM temp.sleep_agenda_42 ORDER BY n;\n"
            "DROP TABLE temp.sleep_agenda_42;\n" + table[create:] + "\n" + kept)

_GO, _GS, _GF, _GM, _GX = GROWTH_ID_PREFIXES.values()
_GREF_ID = " OR ".join((
    *(f"(kind = '{k}' AND {_id4('ref', _GROWTH_JSON_REFS[k])})" for k in ("episode", "skill", "trial", "review",
                                                                         "opportunity", "method", "source")),
    f"(kind = 'task' AND {_txt('ref')} AND ref GLOB '{_NERVOUS_UUID}' AND length(ref) = 36)",
    f"(kind = 'knowledge' AND {_txt('ref')} AND {_nrowid('ref')})", f"(kind = 'claim' AND {_g_hex('ref', 24)})"))
_GREF_OWNER_ID = " OR ".join(f"(owner_kind = '{k}' AND {_id4('owner_id', GROWTH_ID_PREFIXES[k])})"
                             for k in GROWTH_REF_OWNERS)
_GO_FIXED = ("id", "digest", "kind", "source", "environment", "env_class", "effect_class", "shape", "parent", "depth",
             "created_at")
_GO_DECIDED = ("decision", "decision_reason", "decided_at", "decided_by", "methods", "parents", "chosen", "predicted")
_GS_FIXED = ("id", "opportunity_id", "kind", "seq", "subject", "idem", "created_at")
_GF_FIXED = ("id", "kind", "opportunity_id", "subject", "rank", "probability", "inputs", "alternatives", "choice",
             "without", "version", "demand", "operation", "check_word", "committed_at", "due_at", "expires_at",
             "revises")
_GF_OUTCOME = ("state", "outcome", "ready", "resolved_at", "resolved_ref")
_GM_FIXED = ("id", "stage", "slot", "rule", "params", "parent", "design", "basis", "created_at")
_GX_FIXED = ("id", "type", "upstream", "version", "url", "retrieved_at", "evidence", "license", "content_digest",
             "hints")
_RG_FIXED = ("id", "person", "start_bucket", "modality", "prev_session", "scripted")
_RP_FIXED = ("id", "opened_at", "entry", "gap_seconds", "horizon_seconds", "forecast_id")
_NV_FIXED = ("id", "skill_id", "trigger_word", "opened_at")


def _g_null(column, test):
    return f"({column} IS NULL OR ({test}))"


def _g_goes_with(owner, table):
    """The trigger that takes a deleted row's own references with it."""
    return (f"CREATE TRIGGER IF NOT EXISTS {table}_cascade AFTER DELETE ON {table} BEGIN "
            f"DELETE FROM growth_refs WHERE owner_kind = '{owner}' AND owner_id = OLD.id; END;")


_MIGRATION_42 = _rebuild_nervous_skills() + _rebuild_sleep_agenda() + f"""
    -- What could be learned or changed, and what became of it (growth/store.py). One open row per digest; a state
    -- moves along GROWTH_TRANSITIONS, a decision and a retention answer are written once, a decided row is never
    -- planned again.
    CREATE TABLE IF NOT EXISTS growth_opportunities(
      id TEXT PRIMARY KEY CHECK({_id4("id", _GO)}),
      digest TEXT NOT NULL CHECK({_g_hex("digest", 32)}),
      kind TEXT NOT NULL CHECK({_lcheck_words("kind", GROWTH_KINDS)}),
      source TEXT NOT NULL CHECK({_lcheck_words("source", GROWTH_SOURCES_OF_NEED)}),
      state TEXT NOT NULL CHECK({_lcheck_words("state", GROWTH_STATES)}),
      hold TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("hold", GROWTH_HOLDS)}),
      environment TEXT NOT NULL CHECK({_lcheck_words("environment", NERVOUS_ENVIRONMENT_KINDS)}),
      env_class TEXT NOT NULL CHECK({_nclass("env_class")}),
      effect_class TEXT NOT NULL CHECK({_nclass("effect_class")}),
      project_digest TEXT CHECK({_g_null("project_digest", _digest4("project_digest"))}),
      shape TEXT NOT NULL CHECK({_njson("shape", _GROWTH_JSON_MAX, "object")}),
      parent TEXT CHECK({_g_null("parent", _id4("parent", _GO))}),
      depth INTEGER NOT NULL DEFAULT 0 CHECK(typeof(depth) = 'integer' AND depth BETWEEN 0 AND 2),
      alternatives TEXT NOT NULL DEFAULT '[]' CHECK({_njson("alternatives", _GROWTH_JSON_MAX, "array")}),
      chosen TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("chosen", GROWTH_WAYS)}),
      methods TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("methods", _GROWTH_JSON_MAX, "object")}),
      parents TEXT NOT NULL DEFAULT '[]' CHECK({_njson("parents", _GROWTH_JSON_MAX, "array")}),
      predicted TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("predicted", _GROWTH_JSON_MAX, "object")}),
      contract TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("contract", _GROWTH_JSON_MAX, "object")}),
      expires_at REAL CHECK({_instant("expires_at", null=True)}),
      next_step TEXT CHECK({_lcheck_words("next_step", GROWTH_STEP_KINDS, null=True)}),
      next_at REAL CHECK({_instant("next_at", null=True)}),
      cost TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("cost", _GROWTH_JSON_MAX, "object")}),
      evidence_digest TEXT NOT NULL CHECK({_g_hex("evidence_digest", 32)}),
      decision TEXT NOT NULL DEFAULT '' CHECK({_sleep_word("decision", empty=True)}),
      decision_reason TEXT NOT NULL DEFAULT '' CHECK({_sleep_word("decision_reason", empty=True)}),
      decided_at REAL CHECK({_instant("decided_at", null=True)}),
      decided_by TEXT NOT NULL DEFAULT '' CHECK({_txt("decided_by")} AND (decided_by = ''
        OR {_g_ref("decided_by", ("skill", "method"))})),
      first_use_at REAL CHECK({_instant("first_use_at", null=True)}),
      retention TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("retention", GROWTH_RETENTION)}),
      retention_at REAL CHECK({_instant("retention_at", null=True)}),
      created_at REAL NOT NULL CHECK({_instant("created_at")}),
      updated_at REAL NOT NULL CHECK({_instant("updated_at")}),
      CHECK((decision = '') = (decided_at IS NULL)),
      CHECK((retention = '') = (retention_at IS NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS growth_opportunities_one_open ON growth_opportunities(digest)
      WHERE state NOT IN ({_words(GROWTH_CLOSED_STATES)});
    CREATE INDEX IF NOT EXISTS growth_opportunities_state ON growth_opportunities(state, next_at);
    {_ltransition("growth_opportunities", "state", GROWTH_TRANSITIONS, "an opportunity")};
    CREATE TRIGGER IF NOT EXISTS growth_opportunities_decided_is_not_replanned BEFORE UPDATE OF state
      ON growth_opportunities WHEN NEW.state = 'planned' AND OLD.state <> 'planned' AND OLD.decision <> ''
      {_lrefuse("a decided opportunity is never planned again")};
    CREATE TRIGGER IF NOT EXISTS growth_opportunities_decided_once BEFORE UPDATE ON growth_opportunities
      WHEN OLD.decision <> '' AND ({_g_changed(_GO_DECIDED)})
      {_lrefuse("an opportunity is decided once")};
    CREATE TRIGGER IF NOT EXISTS growth_opportunities_retained_once BEFORE UPDATE ON growth_opportunities
      WHEN OLD.retention <> '' AND ({_g_changed(("retention", "retention_at"))})
      {_lrefuse("an opportunity's retention is answered once")};
    {_lfixed("growth_opportunities", _GO_FIXED, "an opportunity's kind, class and shape")};
    {_g_only_cleared("growth_opportunities")}
    {_g_json_triggers("growth_opportunities", {"shape": "object", "alternatives": "array", "methods": "object",
                                               "parents": "array", "predicted": "object", "contract": "object",
                                               "cost": "object"}, "an opportunity")}
    {_g_goes_with("opportunity", "growth_opportunities")}
    {_sleep_never_replaced("growth_opportunities", ("id",), "an opportunity")}
    -- What an opportunity, a forecast, a step, a source or a method rests on or made: one row per reference, so that
    -- the forget of what is named takes it by trigger. No figure that must not go down is counted here.
    CREATE TABLE IF NOT EXISTS growth_refs(
      owner_kind TEXT NOT NULL CHECK({_lcheck_words("owner_kind", GROWTH_REF_OWNERS)}),
      owner_id TEXT NOT NULL CHECK({_txt("owner_id")} AND ({_GREF_OWNER_ID})),
      role TEXT NOT NULL CHECK({_lcheck_words("role", GROWTH_REF_ROLES)}),
      kind TEXT NOT NULL CHECK({_lcheck_words("kind", GROWTH_REF_KINDS)}),
      ref TEXT NOT NULL CHECK({_txt("ref")} AND ({_GREF_ID})),
      PRIMARY KEY(owner_kind, owner_id, role, kind, ref));
    CREATE INDEX IF NOT EXISTS growth_refs_ref ON growth_refs(kind, ref);
    {_lfixed("growth_refs", ("owner_kind", "owner_id", "role", "kind", "ref"), "a reference")};
    {_sleep_never_replaced("growth_refs", ("owner_kind", "owner_id", "role", "kind", "ref"), "a reference")}
    CREATE TRIGGER IF NOT EXISTS growth_refs_follow_nervous_episodes AFTER DELETE ON nervous_episodes BEGIN
      DELETE FROM growth_refs WHERE kind = 'episode' AND ref = OLD.id; END;
    CREATE TRIGGER IF NOT EXISTS growth_refs_follow_nervous_skills AFTER DELETE ON nervous_skills BEGIN
      DELETE FROM growth_refs WHERE kind = 'skill' AND ref = OLD.id; END;
    -- (a source goes with the task that retrieved it; in one trigger, because the order of two is not defined and the
    -- source is found by the reference)
    CREATE TRIGGER IF NOT EXISTS growth_refs_follow_web_tasks AFTER DELETE ON web_tasks BEGIN
      DELETE FROM growth_sources WHERE id IN (SELECT owner_id FROM growth_refs WHERE owner_kind = 'source'
        AND role = 'task' AND kind = 'task' AND ref = OLD.id);
      DELETE FROM growth_refs WHERE kind = 'task' AND ref = OLD.id; END;
    CREATE TRIGGER IF NOT EXISTS growth_refs_follow_web_knowledge AFTER DELETE ON web_knowledge BEGIN
      DELETE FROM growth_refs WHERE kind = 'knowledge' AND ref = CAST(OLD.id AS TEXT); END;
    -- (one claim id may be held by several tasks: its references stay while one of them holds it)
    CREATE TRIGGER IF NOT EXISTS growth_refs_follow_web_claims AFTER DELETE ON web_claims
      WHEN NOT EXISTS (SELECT 1 FROM web_claims WHERE id = OLD.id) BEGIN
      DELETE FROM growth_refs WHERE kind = 'claim' AND ref = OLD.id; END;
    -- The work queue (growth/queue.py): a step is held under a lease by one holder at a time; what it will do is
    -- written before it is done, and what it did once.
    CREATE TABLE IF NOT EXISTS growth_steps(
      id TEXT PRIMARY KEY CHECK({_id4("id", _GS)}),
      opportunity_id TEXT NOT NULL CHECK({_id4("opportunity_id", _GO)}),
      kind TEXT NOT NULL CHECK({_lcheck_words("kind", GROWTH_STEP_KINDS)}),
      seq INTEGER NOT NULL CHECK(typeof(seq) = 'integer' AND seq >= 1),
      subject TEXT NOT NULL DEFAULT '' CHECK(subject = '' OR ({_nclass("subject")})),
      idem TEXT NOT NULL UNIQUE CHECK({_txt("idem")} AND length(idem) <= 80
        AND idem GLOB opportunity_id || ':' || kind || ':' || seq || ':{'[0-9a-f]' * 16}'),
      state TEXT NOT NULL CHECK({_lcheck_words("state", GROWTH_STEP_STATES)}),
      why TEXT NOT NULL DEFAULT '' CHECK({_sleep_word("why", empty=True)}),
      holder TEXT NOT NULL DEFAULT '' CHECK({_txt("holder")} AND length(holder) <= 128
        AND holder NOT GLOB '*[^A-Za-z0-9:._-]*'),
      lease_until REAL CHECK({_instant("lease_until", null=True)}),
      lease_mono REAL CHECK({_instant("lease_mono", null=True)}),
      lease_boot TEXT CHECK({_g_null("lease_boot", _word4("lease_boot"))}),
      mode TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("mode", GROWTH_MODES)}),
      owner_ref TEXT CHECK({_g_null("owner_ref", f"{_txt('owner_ref')} AND (owner_ref GLOB 'period:rp_{'[0-9a-f]' * 32}' "
                                    f"OR owner_ref GLOB 'cycle:slc_{'[0-9a-f]' * 32}')")}),
      sleep_step TEXT CHECK({_g_null("sleep_step", _word4("sleep_step"))}),
      intent TEXT CHECK({_g_null("intent", _njson("intent", _GROWTH_JSON_MAX, "object"))}),
      effect TEXT CHECK({_g_null("effect", _njson("effect", _GROWTH_JSON_MAX, "object"))}),
      tries INTEGER NOT NULL DEFAULT 0 CHECK({_lcount("tries")}),
      not_before REAL CHECK({_instant("not_before", null=True)}),
      expires_at REAL CHECK({_instant("expires_at", null=True)}),
      cost TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("cost", _GROWTH_JSON_MAX, "object")}),
      created_at REAL NOT NULL CHECK({_instant("created_at")}),
      started_at REAL CHECK({_instant("started_at", null=True)}),
      finished_at REAL CHECK({_instant("finished_at", null=True)}),
      CHECK((state = 'leased') = (holder <> '')),
      CHECK((state = 'leased') = (lease_until IS NOT NULL)),
      CHECK((state = 'leased') = (lease_mono IS NOT NULL)),
      CHECK((state = 'leased') = (lease_boot IS NOT NULL)),
      CHECK((state = 'leased') = (owner_ref IS NOT NULL)),
      CHECK(sleep_step IS NULL OR (owner_ref IS NOT NULL AND owner_ref LIKE 'cycle:%')),
      CHECK(effect IS NULL OR intent IS NOT NULL),
      CHECK((state IN ({_words(GROWTH_STEP_FINISHED)})) = (finished_at IS NOT NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS growth_steps_one_per_subject ON growth_steps(subject)
      WHERE state = 'leased' AND subject <> '';
    CREATE INDEX IF NOT EXISTS growth_steps_ready ON growth_steps(state, not_before);
    CREATE INDEX IF NOT EXISTS growth_steps_opportunity ON growth_steps(opportunity_id, seq);
    {_ltransition("growth_steps", "state", GROWTH_STEP_TRANSITIONS, "a step")};
    CREATE TRIGGER IF NOT EXISTS growth_steps_effect_once BEFORE UPDATE OF effect ON growth_steps
      WHEN OLD.effect IS NOT NULL AND NEW.effect IS NOT OLD.effect
      {_lrefuse("a step's effect is written once")};
    {_lfixed("growth_steps", _GS_FIXED, "a step")};
    {_g_json_triggers("growth_steps", {"intent": "object", "effect": "object", "cost": "object"}, "a step")}
    {_g_goes_with("step", "growth_steps")}
    {_sleep_never_replaced("growth_steps", ("id",), "a step")}
    -- What was expected, written before it could be known, and what came of it, written once (growth/forecasts.py).
    CREATE TABLE IF NOT EXISTS growth_forecasts(
      id TEXT PRIMARY KEY CHECK({_id4("id", _GF)}),
      kind TEXT NOT NULL CHECK({_lcheck_words("kind", GROWTH_FORECAST_KINDS)}),
      opportunity_id TEXT CHECK({_g_null("opportunity_id", _id4("opportunity_id", _GO))}),
      project_digest TEXT CHECK({_g_null("project_digest", _digest4("project_digest"))}),
      subject TEXT NOT NULL CHECK({_txt("subject")} AND {_g_token("subject")}),
      rank INTEGER NOT NULL DEFAULT 1 CHECK(typeof(rank) = 'integer' AND rank BETWEEN 1 AND 8),
      probability REAL CHECK({_lprobability("probability", null=True)}),
      inputs TEXT NOT NULL CHECK({_njson("inputs", _GROWTH_JSON_MAX, "object")}),
      alternatives TEXT NOT NULL DEFAULT '[]' CHECK({_njson("alternatives", _GROWTH_JSON_MAX, "array")}),
      choice TEXT NOT NULL DEFAULT '' CHECK({_txt("choice")} AND (choice = '' OR {_g_token("choice")}
        OR {_g_ref("choice")})),
      without TEXT NOT NULL DEFAULT '' CHECK({_txt("without")} AND (without = '' OR {_g_token("without")}
        OR {_g_ref("without")})),
      version TEXT NOT NULL CHECK({_txt("version")} AND ({_g_token("version")} OR {_g_ref("version", ("method",))})),
      demand TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("demand", GROWTH_DEMANDS)}),
      operation TEXT NOT NULL DEFAULT '' CHECK(operation = '' OR ({_nclass("operation")})),
      check_word TEXT NOT NULL CHECK({_lcheck_words("check_word", GROWTH_CHECK_WORDS)}),
      committed_at REAL NOT NULL CHECK({_instant("committed_at")}),
      due_at REAL CHECK({_instant("due_at", null=True)}),
      expires_at REAL NOT NULL CHECK({_instant("expires_at")}),
      revises TEXT CHECK({_g_null("revises", _id4("revises", _GF))}),
      state TEXT NOT NULL DEFAULT 'open' CHECK({_lcheck_words("state", GROWTH_FORECAST_STATES)}),
      outcome TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("outcome", GROWTH_OUTCOMES)}),
      ready INTEGER CHECK({_g_null("ready", _nbit("ready"))}),
      resolved_at REAL CHECK({_instant("resolved_at", null=True)}),
      resolved_ref TEXT CHECK({_g_null("resolved_ref", f"{_txt('resolved_ref')} AND {_g_ref('resolved_ref')}")}),
      CHECK((state = 'resolved') = (outcome <> '')),
      CHECK((state = 'resolved') = (resolved_at IS NOT NULL)),
      CHECK(state = 'resolved' OR (ready IS NULL AND resolved_ref IS NULL)),
      CHECK(kind <> 'abstain' OR probability IS NULL),
      CHECK(expires_at >= committed_at));
    CREATE INDEX IF NOT EXISTS growth_forecasts_open ON growth_forecasts(state, expires_at);
    CREATE INDEX IF NOT EXISTS growth_forecasts_subject ON growth_forecasts(kind, subject, committed_at);
    {_lfixed("growth_forecasts", _GF_FIXED, "a forecast's decision")};
    {_g_only_cleared("growth_forecasts")}
    CREATE TRIGGER IF NOT EXISTS growth_forecasts_resolved_once BEFORE UPDATE ON growth_forecasts
      WHEN OLD.state <> 'open' AND ({_g_changed(_GF_OUTCOME)})
      {_lrefuse("a forecast is resolved once")};
    CREATE TRIGGER IF NOT EXISTS growth_forecasts_commit_first BEFORE UPDATE OF outcome ON growth_forecasts
      WHEN NEW.resolved_at < OLD.committed_at
      {_lrefuse("a forecast is written before its outcome")};
    {_g_json_triggers("growth_forecasts", {"inputs": "object", "alternatives": "array"}, "a forecast")}
    {_g_goes_with("forecast", "growth_forecasts")}
    {_sleep_never_replaced("growth_forecasts", ("id",), "a forecast")}
    -- The versions of a way of learning, one in force per slot (growth/methods.py), and which versions made a skill.
    CREATE TABLE IF NOT EXISTS growth_methods(
      id TEXT PRIMARY KEY CHECK({_id4("id", _GM)}),
      stage TEXT NOT NULL CHECK({_lcheck_words("stage", GROWTH_STAGES)}),
      slot TEXT NOT NULL CHECK({_txt("slot")} AND {_g_token("slot")}),
      rule TEXT NOT NULL CHECK({_txt("rule")} AND {_g_token("rule")}),
      params TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("params", _GROWTH_JSON_MAX, "object")}),
      parent TEXT CHECK({_g_null("parent", _id4("parent", _GM))}),
      state TEXT NOT NULL CHECK({_lcheck_words("state", GROWTH_METHOD_STATES)}),
      design TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("design", _GROWTH_JSON_MAX, "object")}),
      evidence TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("evidence", _GROWTH_JSON_MAX, "object")}),
      basis TEXT NOT NULL CHECK({_g_hex("basis", 32)}),
      ledger_id INTEGER CHECK({_g_null("ledger_id", "typeof(ledger_id) = 'integer' AND ledger_id >= 1")}),
      created_at REAL NOT NULL CHECK({_instant("created_at")}),
      state_at REAL NOT NULL CHECK({_instant("state_at")} AND state_at >= created_at),
      UNIQUE(stage, slot, rule, params, basis));
    CREATE UNIQUE INDEX IF NOT EXISTS growth_methods_one_in_force ON growth_methods(stage, slot)
      WHERE state IN ('baseline','adopted');
    {_ltransition("growth_methods", "state", GROWTH_METHOD_TRANSITIONS, "a method version")};
    {_lfixed("growth_methods", _GM_FIXED, "a method version")};
    {_g_json_triggers("growth_methods", {"params": "object", "design": "object", "evidence": "object"},
                      "a method version")}
    {_g_goes_with("method", "growth_methods")}
    {_sleep_never_replaced("growth_methods", ("id",), "a method version")}
    CREATE TABLE IF NOT EXISTS growth_method_links(
      skill_id TEXT NOT NULL CHECK({_id4("skill_id", NERVOUS_ID_PREFIXES["skill"])}),
      stage TEXT NOT NULL CHECK({_lcheck_words("stage", GROWTH_STAGES)}),
      slot TEXT NOT NULL CHECK({_txt("slot")} AND {_g_token("slot")}),
      method_id TEXT NOT NULL CHECK({_id4("method_id", _GM)}),
      PRIMARY KEY(skill_id, stage, slot));
    CREATE INDEX IF NOT EXISTS growth_method_links_method ON growth_method_links(method_id);
    {_lfixed("growth_method_links", ("skill_id", "stage", "slot", "method_id"), "a method link")};
    {_sleep_never_replaced("growth_method_links", ("skill_id", "stage", "slot"), "a method link")}
    CREATE TRIGGER IF NOT EXISTS growth_method_links_follow_skill AFTER DELETE ON nervous_skills BEGIN
      DELETE FROM growth_method_links WHERE skill_id = OLD.id; END;
    -- What research found (growth/discovery.py): where, which version, a digest of the text, never the text.
    CREATE TABLE IF NOT EXISTS growth_sources(
      id TEXT PRIMARY KEY CHECK({_id4("id", _GX)}),
      type TEXT NOT NULL CHECK({_lcheck_words("type", GROWTH_SOURCE_TYPES)}),
      upstream TEXT NOT NULL CHECK({_g_hex("upstream", 32)}),
      version TEXT NOT NULL CHECK({_txt("version")} AND length(version) BETWEEN 1 AND 64
        AND version NOT GLOB '*[^A-Za-z0-9._+-]*'),
      url TEXT NOT NULL CHECK({_txt("url")} AND length(url) BETWEEN 10 AND 2048 AND (url GLOB 'http://?*'
        OR url GLOB 'https://?*') AND url NOT GLOB '*[ ' || char(9) || char(10) || char(13) || ']*'),
      retrieved_at REAL NOT NULL CHECK({_instant("retrieved_at")}),
      evidence TEXT NOT NULL CHECK({_lcheck_words("evidence", GROWTH_SOURCE_EVIDENCE)}),
      license TEXT NOT NULL DEFAULT 'unknown' CHECK({_txt("license")} AND length(license) BETWEEN 1 AND 40
        AND license NOT GLOB '*[^A-Za-z0-9._+-]*'),
      content_digest TEXT NOT NULL CHECK({_digest64("content_digest")}),
      status TEXT NOT NULL CHECK({_lcheck_words("status", GROWTH_SOURCE_STATES)}),
      hints TEXT NOT NULL DEFAULT '[]' CHECK({_njson("hints", _GROWTH_JSON_MAX, "array")}),
      UNIQUE(upstream, version));
    {_ltransition("growth_sources", "status", GROWTH_SOURCE_TRANSITIONS, "a source")};
    {_lfixed("growth_sources", _GX_FIXED, "a source")};
    {_g_json_triggers("growth_sources", {"hints": "array"}, "a source")}
    {_g_goes_with("source", "growth_sources")}
    -- (an acquisition whose trials it ordered, role `hint`, stays: it rests on the owner's requests)
    CREATE TRIGGER IF NOT EXISTS growth_refs_follow_growth_sources AFTER DELETE ON growth_sources BEGIN
      DELETE FROM growth_refs WHERE kind = 'source' AND ref = OLD.id; END;
    {_sleep_never_replaced("growth_sources", ("id",), "a source")}
    -- The research tasks growth submitted per local day (growth/budgets.py): a count that only goes up, whatever is
    -- forgotten, and the opportunities it submitted, so that none is submitted again.
    CREATE TABLE IF NOT EXISTS growth_days(
      day TEXT PRIMARY KEY CHECK({_g_day("day")}),
      research INTEGER NOT NULL DEFAULT 0 CHECK({_lcount("research")}),
      submitted TEXT NOT NULL DEFAULT '[]' CHECK({_njson("submitted", _SLEEP_JSON_SMALL, "array")}));
    CREATE TRIGGER IF NOT EXISTS growth_days_never_decrease BEFORE UPDATE ON growth_days
      WHEN NEW.research < OLD.research OR EXISTS (SELECT 1 FROM json_each(OLD.submitted) o
        WHERE o.atom NOT IN (SELECT n.atom FROM json_each(NEW.submitted) n))
      {_lrefuse("a day's research never goes down")};
    {_g_json_triggers("growth_days", {"submitted": "array"}, "a day")}
    {_sleep_never_replaced("growth_days", ("day",), "a day of research")}
    -- The last genuine event per person and modality: overwritten, no history (rest/observe.py).
    CREATE TABLE IF NOT EXISTS rest_marks(
      person TEXT NOT NULL CHECK({_DPERSON}),
      modality TEXT NOT NULL CHECK({_lcheck_words("modality", REST_MODALITIES)}),
      at REAL NOT NULL CHECK({_instant("at")}),
      mono REAL NOT NULL CHECK({_instant("mono")}),
      boot TEXT NOT NULL CHECK({_word4("boot")}),
      PRIMARY KEY(person, modality));
    -- The coarse history: one row per gap of at least five minutes, in buckets of five minutes.
    CREATE TABLE IF NOT EXISTS rest_gaps(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      person TEXT NOT NULL CHECK({_DPERSON}),
      start_bucket INTEGER NOT NULL CHECK({_lcount("start_bucket")}),
      end_bucket INTEGER CHECK({_lcount("end_bucket", null=True)}),
      ended TEXT NOT NULL CHECK({_lcheck_words("ended", ("open", *REST_GAP_ENDS))}),
      modality TEXT NOT NULL CHECK({_lcheck_words("modality", REST_MODALITIES)}),
      prev_session TEXT NOT NULL CHECK({_lcheck_words("prev_session", REST_SESSIONS)}),
      scripted INTEGER NOT NULL DEFAULT 0 CHECK({_nbit("scripted")}),
      waited INTEGER NOT NULL DEFAULT 0 CHECK({_nbit("waited")}),
      CHECK((ended = 'open') = (end_bucket IS NULL)),
      CHECK(end_bucket IS NULL OR end_bucket >= start_bucket));
    CREATE UNIQUE INDEX IF NOT EXISTS rest_gaps_one_open ON rest_gaps(person) WHERE ended = 'open';
    CREATE INDEX IF NOT EXISTS rest_gaps_person ON rest_gaps(person, start_bucket);
    {_lfixed("rest_gaps", _RG_FIXED, "a gap")};
    CREATE TRIGGER IF NOT EXISTS rest_gaps_closed_once BEFORE UPDATE ON rest_gaps
      WHEN OLD.ended <> 'open' AND ({_g_changed(("end_bucket", "ended", "waited"))})
      {_lrefuse("a gap is closed once")};
    -- Whether the machine was watched without a break: one row, monotonic and boot data only, no wall-clock value.
    CREATE TABLE IF NOT EXISTS rest_watch(
      id INTEGER PRIMARY KEY CHECK(id = 1),
      boot TEXT NOT NULL CHECK({_word4("boot")}),
      mono REAL NOT NULL CHECK({_instant("mono")}),
      boottime REAL NOT NULL CHECK({_instant("boottime")}),
      gap_mono REAL NOT NULL CHECK({_instant("gap_mono")}),
      uncertain TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("uncertain", REST_UNCERTAIN)}),
      next_mono REAL NOT NULL CHECK({_instant("next_mono")}),
      backoff INTEGER NOT NULL DEFAULT 0 CHECK({_lcount("backoff")}),
      utc_offset INTEGER NOT NULL CHECK(typeof(utc_offset) = 'integer' AND utc_offset BETWEEN -86400 AND 86400));
    -- The periods of Rest (rest/period.py), one open at a time, held under a lease.
    CREATE TABLE IF NOT EXISTS rest_periods(
      id TEXT PRIMARY KEY CHECK({_id4("id", REST_ID_PREFIXES["period"])}),
      state TEXT NOT NULL CHECK({_lcheck_words("state", ("open", "closed"))}),
      opened_at REAL NOT NULL CHECK({_instant("opened_at")}),
      closed_at REAL CHECK({_g_null("closed_at", _instant("closed_at") + " AND closed_at >= opened_at")}),
      close_reason TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("close_reason", REST_CLOSE_REASONS)}),
      entry TEXT NOT NULL CHECK({_lcheck_words("entry", REST_ENTRIES)}),
      gap_seconds INTEGER NOT NULL CHECK({_lcount("gap_seconds")}),
      horizon_seconds INTEGER NOT NULL CHECK({_lcount("horizon_seconds")}),
      forecast_id TEXT NOT NULL CHECK({_id4("forecast_id", _GF)}),
      holder TEXT NOT NULL DEFAULT '' CHECK({_txt("holder")} AND length(holder) <= 128
        AND holder NOT GLOB '*[^A-Za-z0-9:._-]*'),
      lease_mono REAL CHECK({_instant("lease_mono", null=True)}),
      lease_boot TEXT CHECK({_g_null("lease_boot", _word4("lease_boot"))}),
      spent TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("spent", _GROWTH_JSON_MAX, "object")}),
      handoff TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("handoff", REST_HANDOFFS)}),
      CHECK((state = 'closed') = (closed_at IS NOT NULL)),
      CHECK((state = 'closed') = (close_reason <> '')),
      CHECK((state = 'open') = (holder <> '')),
      CHECK((state = 'open') = (lease_mono IS NOT NULL)),
      CHECK((state = 'open') = (lease_boot IS NOT NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS rest_periods_one_open ON rest_periods(state) WHERE state = 'open';
    {_ltransition("rest_periods", "state", (("open", "closed"),), "a period")};
    {_lfixed("rest_periods", _RP_FIXED, "a period")};
    CREATE TRIGGER IF NOT EXISTS rest_periods_closed_once BEFORE UPDATE ON rest_periods
      WHEN OLD.state = 'closed' {_lrefuse("a closed period is never rewritten")};
    {_g_json_triggers("rest_periods", {"spent": "object"}, "a period")}
    {_sleep_never_replaced("rest_periods", ("id",), "a period")}
    -- The daily total of sandbox operations, over Rest, Sleep and the hourly pass while Rest is on
    -- (nervous/record.charge_trial_day).
    CREATE TABLE IF NOT EXISTS nervous_trial_days(
      day TEXT PRIMARY KEY CHECK({_g_day("day")}),
      used INTEGER NOT NULL DEFAULT 0 CHECK({_lcount("used")}),
      method_used INTEGER NOT NULL DEFAULT 0 CHECK({_lcount("method_used")} AND method_used <= used));
    CREATE TRIGGER IF NOT EXISTS nervous_trial_days_never_decrease BEFORE UPDATE ON nervous_trial_days
      WHEN NEW.used < OLD.used OR NEW.method_used < OLD.method_used
      {_lrefuse("a day's trial operations never go down")};
    {_sleep_never_replaced("nervous_trial_days", ("day",), "a day of trial operations")}
    -- Why a skill is looked at again, and what was decided (nervous/record.add_review, decide_review).
    CREATE TABLE IF NOT EXISTS nervous_reviews(
      id TEXT PRIMARY KEY CHECK({_id4("id", NERVOUS_ID_PREFIXES["review"])}),
      skill_id TEXT NOT NULL CHECK({_id4("skill_id", NERVOUS_ID_PREFIXES["skill"])}),
      trigger_word TEXT NOT NULL CHECK({_lcheck_words("trigger_word", NERVOUS_REVIEW_TRIGGERS)}),
      state TEXT NOT NULL CHECK({_lcheck_words("state", ("due", "done"))}),
      decision TEXT NOT NULL DEFAULT '' CHECK({_g_one_of("decision", NERVOUS_REVIEW_DECISIONS)}),
      figures TEXT NOT NULL DEFAULT '{{}}' CHECK({_njson("figures", _NERVOUS_FIGURES_MAX, "object")}),
      other TEXT CHECK({_g_null("other", _id4("other", NERVOUS_ID_PREFIXES["skill"]))}),
      ledger_id INTEGER CHECK({_g_null("ledger_id", "typeof(ledger_id) = 'integer' AND ledger_id >= 1")}),
      opened_at REAL NOT NULL CHECK({_instant("opened_at")}),
      decided_at REAL CHECK({_g_null("decided_at", _instant("decided_at") + " AND decided_at >= opened_at")}),
      CHECK((state = 'done') = (decision <> '')),
      CHECK((state = 'done') = (decided_at IS NOT NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS nervous_reviews_one_due ON nervous_reviews(skill_id) WHERE state = 'due';
    CREATE INDEX IF NOT EXISTS nervous_reviews_skill ON nervous_reviews(skill_id, opened_at);
    CREATE TRIGGER IF NOT EXISTS nervous_reviews_name_a_skill BEFORE INSERT ON nervous_reviews
      WHEN NOT EXISTS (SELECT 1 FROM nervous_skills WHERE id = NEW.skill_id)
      {_lrefuse("a review names a skill this individual holds")};
    CREATE TRIGGER IF NOT EXISTS nervous_reviews_numbers_only_i BEFORE INSERT ON nervous_reviews
      WHEN {_nfigures_bad("NEW.figures")} {_lrefuse("a review holds figures only")};
    CREATE TRIGGER IF NOT EXISTS nervous_reviews_numbers_only_u BEFORE UPDATE OF figures ON nervous_reviews
      WHEN {_nfigures_bad("NEW.figures")} {_lrefuse("a review holds figures only")};
    CREATE TRIGGER IF NOT EXISTS nervous_reviews_decided_once BEFORE UPDATE ON nervous_reviews
      WHEN OLD.state = 'done' {_lrefuse("a review is decided once")};
    {_lfixed("nervous_reviews", _NV_FIXED, "a review")};
    {_sleep_never_replaced("nervous_reviews", ("id",), "a review")}
    -- (a skill's reviews go with it, and with its body: a skill whose source was forgotten has nothing to review)
    CREATE TRIGGER IF NOT EXISTS nervous_reviews_follow_skill AFTER DELETE ON nervous_skills BEGIN
      DELETE FROM nervous_reviews WHERE skill_id = OLD.id; END;
    CREATE TRIGGER IF NOT EXISTS nervous_reviews_follow_body AFTER UPDATE OF body ON nervous_skills
      WHEN OLD.body IS NOT NULL AND NEW.body IS NULL BEGIN
      DELETE FROM nervous_reviews WHERE skill_id = OLD.id; END;
    """ + ";\n    ".join((*_no_imagined_triggers({"growth_refs": (("ref",), (), {})}).values(),
                         *_no_artifact_triggers({"growth_refs": (("ref",), (), {})}).values())) + ";\n" + _SKILLS_KEPT

MIGRATIONS = [
    # ---- version 1 ---------------------------------------------------------
    """
    -- store.py: identity, configuration, birth record, counters
    CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE counters(name TEXT PRIMARY KEY, value INTEGER NOT NULL DEFAULT 0);

    -- evidence.py: calibration contexts and the evidence journal
    CREATE TABLE epochs(
      name TEXT PRIMARY KEY CHECK(length(name) BETWEEN 1 AND 64),
      created_at REAL NOT NULL,
      note TEXT);
    CREATE TABLE evidence(
      seq INTEGER PRIMARY KEY AUTOINCREMENT,
      id TEXT UNIQUE NOT NULL CHECK(length(id) BETWEEN 1 AND 128),
      epoch TEXT NOT NULL REFERENCES epochs(name),
      channel TEXT NOT NULL CHECK(channel IN ('camera','word','reference')),
      action INTEGER NOT NULL CHECK(action IN (0,1)),
      bit INTEGER NOT NULL CHECK(bit IN (0,1)),
      root TEXT NOT NULL CHECK(length(root) BETWEEN 1 AND 128),
      sample_id TEXT,
      actor TEXT NOT NULL DEFAULT 'owner',
      consent TEXT NOT NULL DEFAULT 'learn' CHECK(consent IN ('learn','memory_only')),
      provenance TEXT NOT NULL DEFAULT 'observed' CHECK(provenance IN ('observed','simulated')),
      acquired_at REAL,
      recorded_at REAL NOT NULL,
      retention TEXT NOT NULL DEFAULT 'standard' CHECK(retention IN ('standard','promoted')),
      expires_at REAL);
    CREATE INDEX evidence_epoch ON evidence(epoch, seq);
    CREATE INDEX evidence_expiry ON evidence(expires_at) WHERE expires_at IS NOT NULL;
    -- governance.py: forgotten or expired ids. No payload survives; ids cannot be resurrected.
    CREATE TABLE tombstones(
      id TEXT PRIMARY KEY, seq INTEGER, epoch TEXT, deleted_at REAL NOT NULL,
      reason TEXT NOT NULL CHECK(reason IN ('forgotten','expired','epoch_forgotten','partner_forgotten')));

    -- beliefs.py / executive.py: semantic revision history, open questions, decision audit
    CREATE TABLE belief_revisions(
      id INTEGER PRIMARY KEY, epoch TEXT NOT NULL, state_version INTEGER NOT NULL,
      created_at REAL NOT NULL, cause TEXT NOT NULL, summary TEXT NOT NULL);
    CREATE TABLE pending(
      id INTEGER PRIMARY KEY, epoch TEXT, context TEXT,
      kind TEXT NOT NULL CHECK(kind IN ('ask','test_reference','calibrate','new_context')),
      scope TEXT NOT NULL, question TEXT NOT NULL, created_at REAL NOT NULL,
      resolved_at REAL, resolution TEXT);
    CREATE TABLE decisions(
      id INTEGER PRIMARY KEY, epoch TEXT NOT NULL, state_version INTEGER NOT NULL,
      decision TEXT NOT NULL CHECK(decision IN ('act','observe','ask','test_reference','defer')),
      scope TEXT, reason TEXT NOT NULL, created_at REAL NOT NULL);

    -- rules.py: immutable scoring rules (a learner cannot change its own exam)
    CREATE TABLE scoring_rules(
      version TEXT PRIMARY KEY, definition TEXT NOT NULL, sha256 TEXT NOT NULL,
      created_at REAL NOT NULL, created_by TEXT NOT NULL);
    CREATE TRIGGER scoring_rules_immutable_u BEFORE UPDATE ON scoring_rules
      BEGIN SELECT RAISE(ABORT,'scoring rules are immutable'); END;
    CREATE TRIGGER scoring_rules_immutable_d BEFORE DELETE ON scoring_rules
      BEGIN SELECT RAISE(ABORT,'scoring rules are immutable'); END;

    -- datasets.py: population trajectories (npz, no pickle) used to learn and score graphs
    CREATE TABLE datasets(
      id INTEGER PRIMARY KEY, context TEXT NOT NULL,
      split TEXT NOT NULL CHECK(split IN ('train','validation','heldout')),
      provenance TEXT NOT NULL CHECK(provenance IN ('observed','simulated')),
      rows INTEGER NOT NULL, cols INTEGER NOT NULL, sha256 TEXT NOT NULL,
      blob BLOB, note TEXT, created_at REAL NOT NULL, deleted_at REAL);

    -- graphs.py: versioned executable graph (NSG1 snapshots) and promotion decisions
    CREATE TABLE graph_revisions(
      id INTEGER PRIMARY KEY, context TEXT NOT NULL,
      parent_id INTEGER REFERENCES graph_revisions(id),
      status TEXT NOT NULL CHECK(status IN ('candidate','active','archived','rejected','invalidated')),
      bits INTEGER NOT NULL, degree INTEGER NOT NULL, rows INTEGER NOT NULL, cols INTEGER NOT NULL,
      byte_size INTEGER NOT NULL, sha256 TEXT NOT NULL, blob BLOB NOT NULL,
      rule_version TEXT NOT NULL REFERENCES scoring_rules(version),
      origin TEXT NOT NULL CHECK(origin IN ('learner','founding','import')),
      metrics TEXT NOT NULL DEFAULT '{}', decision TEXT,
      created_at REAL NOT NULL, decided_at REAL);
    CREATE UNIQUE INDEX graph_one_active ON graph_revisions(context) WHERE status='active';
    CREATE TRIGGER graph_identity_immutable BEFORE UPDATE OF blob, sha256, rule_version, context, origin
      ON graph_revisions BEGIN SELECT RAISE(ABORT,'graph snapshot identity is immutable'); END;
    CREATE TABLE graph_lineage(
      revision_id INTEGER NOT NULL REFERENCES graph_revisions(id),
      dataset_id INTEGER NOT NULL REFERENCES datasets(id),
      role TEXT NOT NULL CHECK(role IN ('train','validation','heldout')),
      PRIMARY KEY(revision_id, dataset_id));
    CREATE TABLE graph_effects(
      id INTEGER PRIMARY KEY, revision_id INTEGER NOT NULL REFERENCES graph_revisions(id),
      dataset_id INTEGER NOT NULL REFERENCES datasets(id), kind TEXT NOT NULL,
      src INTEGER, dst INTEGER, effect REAL NOT NULL, detail TEXT, created_at REAL NOT NULL);
    CREATE TABLE graph_leases(
      context TEXT PRIMARY KEY, holder TEXT NOT NULL, expires_at REAL NOT NULL);

    -- checkpoints.py / governance.py: archives and the deletion record
    CREATE TABLE checkpoints(
      id INTEGER PRIMARY KEY, path TEXT UNIQUE NOT NULL, policy TEXT NOT NULL,
      sha256 TEXT NOT NULL, bytes INTEGER NOT NULL, state_version INTEGER NOT NULL,
      max_evidence_seq INTEGER NOT NULL, created_at REAL NOT NULL, verified_at REAL,
      status TEXT NOT NULL CHECK(status IN ('valid','stale','deleted','missing')));
    CREATE TABLE deletion_log(
      id INTEGER PRIMARY KEY, target_kind TEXT NOT NULL, target_id TEXT NOT NULL,
      requested_at REAL NOT NULL, effects TEXT NOT NULL, failure TEXT);
    """,
    # ---- version 2 ---------------------------------------------------------
    """
    -- governance.py: digests of camera/word roots whose last evidence was removed. The root itself is never
    -- stored; derived memory names it as '<kind>:#<digest>' with digest = sha256(instance_id ':' root)[:16].
    CREATE TABLE forgotten_roots(
      digest TEXT PRIMARY KEY, kind TEXT NOT NULL CHECK(kind IN ('camera','partner')), forgotten_at REAL NOT NULL);

    -- rules.py: INSERT OR REPLACE must not overwrite a registered rule (connect() also turns on
    -- recursive_triggers, so REPLACE's implicit delete fires scoring_rules_immutable_d).
    CREATE TRIGGER scoring_rules_immutable_i BEFORE INSERT ON scoring_rules
      WHEN EXISTS (SELECT 1 FROM scoring_rules WHERE version=NEW.version)
      BEGIN SELECT RAISE(ABORT,'scoring rules are immutable'); END;
    """,
    # ---- version 3 ---------------------------------------------------------
    """
    -- beliefs.py / executive.py: owner answers about changes (confirmed changepoints and rejections).
    -- Same statements as beliefs.DDL. IF NOT EXISTS because a version-2 file written by software that
    -- created these lazily (beliefs.ensure_tables) may already have them.
    CREATE TABLE IF NOT EXISTS changepoints(id INTEGER PRIMARY KEY, epoch TEXT NOT NULL, scope TEXT NOT NULL, since_seq INTEGER NOT NULL, pending_id INTEGER, created_at REAL NOT NULL, confirmed INTEGER NOT NULL);
    -- Covering index for the per-epoch tallies (learning rows, sample dedupe and memory-only counts).
    CREATE INDEX IF NOT EXISTS evidence_tally ON evidence(epoch, consent, sample_id, channel, root, bit, action);
    """,
    # ---- version 4 ---------------------------------------------------------
    """
    -- executive.py writes, beliefs.py reads: an epoch that continues an earlier setup ("continue there").
    -- segments is JSON {factor: segment label}, e.g. {"camera:cam-a": "cam-a@0", "mechanism": "mechanism@0"};
    -- labels name roots, so governance deletes a link when one of its roots is forgotten.
    CREATE TABLE epoch_links(
      epoch TEXT PRIMARY KEY, source_epoch TEXT NOT NULL, segments TEXT NOT NULL,
      pending_id INTEGER, created_at REAL NOT NULL);
    """,
    # ---- version 5 ---------------------------------------------------------
    """
    -- evidence.py writes, beliefs.py reads: the graph context of an epoch's panel (decision D-1).
    CREATE TABLE epoch_contexts(
      epoch TEXT PRIMARY KEY REFERENCES epochs(name), context TEXT NOT NULL, created_at REAL NOT NULL);
    -- evidence.py: short population streams observed in an epoch (npz of float64 states and targets, read with
    -- allow_pickle=False). Evidence about which panel this is, never training data; they expire with the evidence
    -- TTL and are forgotten with their epoch.
    CREATE TABLE epoch_streams(
      id INTEGER PRIMARY KEY, epoch TEXT NOT NULL REFERENCES epochs(name), blob BLOB NOT NULL,
      rows INTEGER, cols INTEGER, sha256 TEXT NOT NULL,
      provenance TEXT NOT NULL CHECK(provenance IN ('observed','simulated')),
      created_at REAL NOT NULL, expires_at REAL);
    """,
    # ---- version 6 ---------------------------------------------------------
    """
    -- webcortex/state.py: Web Cortex memory (docs/web-cortex/ARCHITECTURE.md §6, ADR-029). Vocabularies are the
    -- literals of webcortex/types.py at the time of this migration (tests/webcortex/test_state.py checks them).
    -- Raw page bodies are not here: they live in the separate public cache (ADR-023).
    -- Working memory: one research task per row; budget/usage/checkpoint/result/executed_on are JSON.
    CREATE TABLE web_tasks(
      id TEXT PRIMARY KEY CHECK(length(id) BETWEEN 1 AND 64),
      objective TEXT NOT NULL CHECK(length(objective) BETWEEN 1 AND 2000),
      mode TEXT NOT NULL CHECK(mode IN ('quick_lookup','deep_research','continuous','comparative','scientific',
        'technical','change_detection','fact_verification','gap_resolution')),
      status TEXT NOT NULL CHECK(status IN ('queued','discovering','reading','evaluating','synthesizing',
        'completed','partial','failed','cancelled')),
      stage TEXT, origin TEXT NOT NULL, family TEXT, parent_id TEXT,
      budget TEXT NOT NULL DEFAULT '{}', usage TEXT NOT NULL DEFAULT '{}', checkpoint TEXT, result TEXT,
      error TEXT, executed_on TEXT,
      created_at REAL NOT NULL, updated_at REAL NOT NULL, started_at REAL, finished_at REAL,
      cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0,1)),
      lease_holder TEXT, lease_expires_at REAL);
    CREATE INDEX web_tasks_status ON web_tasks(status, updated_at);
    CREATE INDEX web_tasks_family ON web_tasks(family, created_at);
    -- Episodic memory: one row per stage event of a task (task_id NULL for monitor/prediction events).
    CREATE TABLE web_events(
      id INTEGER PRIMARY KEY, task_id TEXT,
      kind TEXT NOT NULL CHECK(kind IN ('submitted','started','stage','query','search','fetch','extract','render',
        'crawl','claim','error','decision','finding','synthesized','consolidated','prediction','prediction_error',
        'feedback','completed','partial','failed','cancelled','resumed','cancel_requested')),
      stage TEXT, detail TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
    CREATE INDEX web_events_task ON web_events(task_id, id);
    -- Provenance: each document a task read (content_sha256 keys the public cache).
    CREATE TABLE web_sources(
      id INTEGER PRIMARY KEY, task_id TEXT NOT NULL, url TEXT NOT NULL, final_url TEXT,
      canonical_url TEXT NOT NULL, domain TEXT NOT NULL, title TEXT,
      kind TEXT NOT NULL CHECK(kind IN ('page','pdf','api','feed','text','json')),
      published_at REAL, modified_at REAL, retrieved_at REAL NOT NULL,
      retrieval_mode TEXT NOT NULL CHECK(retrieval_mode IN ('live','cache','api','feed','rendered')),
      content_sha256 TEXT, provider TEXT, flags TEXT NOT NULL DEFAULT '{}', metadata TEXT NOT NULL DEFAULT '{}',
      created_at REAL NOT NULL, UNIQUE(task_id, canonical_url));
    CREATE INDEX web_sources_canonical ON web_sources(canonical_url);
    CREATE INDEX web_sources_domain ON web_sources(domain);
    -- Extracted claims (raw, not accepted). The same claim id may be extracted by several tasks.
    CREATE TABLE web_claims(
      id TEXT NOT NULL, task_id TEXT NOT NULL, source_id INTEGER, text TEXT NOT NULL, key TEXT NOT NULL,
      kind TEXT NOT NULL CHECK(kind IN ('finding','interpretation','statement','metadata')),
      polarity INTEGER NOT NULL CHECK(polarity IN (-1,1)), claim_values TEXT NOT NULL DEFAULT '[]',
      source_url TEXT NOT NULL, canonical_url TEXT, domain TEXT NOT NULL, title TEXT,
      published_at REAL, event_at REAL, retrieved_at REAL NOT NULL, verified_at REAL, relevance REAL,
      doc_sha256 TEXT, sentence_index INTEGER,
      cluster_status TEXT CHECK(cluster_status IN ('single_source','corroborated','contested','insufficient')),
      confidence REAL, flags TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL,
      PRIMARY KEY(task_id, id));
    CREATE INDEX web_claims_key ON web_claims(key, task_id);
    CREATE INDEX web_claims_id ON web_claims(id);
    CREATE INDEX web_claims_url ON web_claims(canonical_url);
    -- Knowledge graph edges between claims.
    CREATE TABLE web_claim_links(
      id INTEGER PRIMARY KEY, task_id TEXT, src TEXT NOT NULL, dst TEXT NOT NULL,
      kind TEXT NOT NULL CHECK(kind IN ('supports','contradicts','supersedes','duplicates')),
      detail TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
    CREATE INDEX web_claim_links_src ON web_claim_links(src);
    CREATE INDEX web_claim_links_dst ON web_claim_links(dst);
    CREATE INDEX web_claim_links_task ON web_claim_links(task_id);
    -- Semantic + temporal memory: versioned statements; a new value supersedes, never overwrites (ADR-026).
    CREATE TABLE web_knowledge(
      id INTEGER PRIMARY KEY, key TEXT NOT NULL, version INTEGER NOT NULL CHECK(version >= 1),
      statement TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('provisional','accepted','stale','archived','rejected','superseded')),
      confidence REAL NOT NULL, uncertainty REAL NOT NULL,
      freshness_class TEXT NOT NULL CHECK(freshness_class IN ('breaking','volatile','release','scientific','stable')),
      first_verified_at REAL NOT NULL, last_verified_at REAL NOT NULL, valid_from REAL, valid_until REAL,
      superseded_by INTEGER, supporting TEXT NOT NULL DEFAULT '[]', contradicting TEXT NOT NULL DEFAULT '[]',
      sources TEXT NOT NULL DEFAULT '[]', claim_values TEXT NOT NULL DEFAULT '[]',
      polarity INTEGER NOT NULL DEFAULT 1 CHECK(polarity IN (-1,1)), note TEXT,
      pending_id INTEGER, task_id TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL,
      UNIQUE(key, version));
    CREATE INDEX web_knowledge_status ON web_knowledge(status, key);
    -- Knowledge graph: entities resolved by casefolded normalised name, and where they are mentioned.
    CREATE TABLE web_entities(
      id INTEGER PRIMARY KEY, name TEXT NOT NULL, normalized TEXT NOT NULL UNIQUE,
      kind TEXT NOT NULL CHECK(kind IN ('name','package','acronym','identifier')),
      first_seen REAL NOT NULL, last_seen REAL NOT NULL);
    CREATE TABLE web_mentions(
      id INTEGER PRIMARY KEY, entity_id INTEGER NOT NULL REFERENCES web_entities(id) ON DELETE CASCADE,
      claim_id TEXT, knowledge_id INTEGER, task_id TEXT, created_at REAL NOT NULL);
    CREATE INDEX web_mentions_entity ON web_mentions(entity_id);
    CREATE INDEX web_mentions_task ON web_mentions(task_id);
    CREATE INDEX web_mentions_knowledge ON web_mentions(knowledge_id);
    -- Procedural memory: provider health, circuit-breaker state and mode outcome statistics.
    CREATE TABLE web_strategies(name TEXT PRIMARY KEY, state TEXT NOT NULL, updated_at REAL NOT NULL);
    -- Continuous investigation.
    CREATE TABLE web_monitors(
      id INTEGER PRIMARY KEY, topic TEXT NOT NULL CHECK(length(topic) BETWEEN 1 AND 2000), plan TEXT,
      mode TEXT NOT NULL CHECK(mode IN ('quick_lookup','deep_research','continuous','comparative','scientific',
        'technical','change_detection','fact_verification','gap_resolution')),
      interval_seconds REAL NOT NULL CHECK(interval_seconds >= 3600), budget TEXT NOT NULL DEFAULT '{}',
      baseline TEXT NOT NULL DEFAULT '{}', authorized_by TEXT NOT NULL,
      status TEXT NOT NULL CHECK(status IN ('proposed','active','paused','stopped')),
      pending_id INTEGER, created_at REAL NOT NULL, updated_at REAL NOT NULL, last_run_at REAL,
      next_run_at REAL, last_task_id TEXT, runs INTEGER NOT NULL DEFAULT 0);
    CREATE INDEX web_monitors_due ON web_monitors(status, next_run_at);
    -- Prediction: an expectation about a knowledge item, checked by a later refresh.
    CREATE TABLE web_predictions(
      id INTEGER PRIMARY KEY, knowledge_id INTEGER NOT NULL, expectation TEXT NOT NULL,
      check_after REAL NOT NULL, created_at REAL NOT NULL, task_id TEXT, checked_at REAL,
      outcome TEXT CHECK(outcome IN ('confirmed','error','inconclusive')), detail TEXT NOT NULL DEFAULT '{}');
    CREATE INDEX web_predictions_due ON web_predictions(outcome, check_after);
    -- Metacognition: what each investigation did to a knowledge item.
    CREATE TABLE web_feedback(
      id INTEGER PRIMARY KEY, task_id TEXT, knowledge_id INTEGER, key TEXT NOT NULL,
      effect TEXT NOT NULL CHECK(effect IN ('strengthened','weakened','unchanged','reversed','new')),
      before_confidence REAL, after_confidence REAL, info_gain REAL NOT NULL DEFAULT 0,
      detail TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
    CREATE INDEX web_feedback_key ON web_feedback(key, created_at);
    """,
    # ---- version 7 (Web Cortex remediation) ------------------------------------------------------------------
    """
    -- Payload-free tombstones of forgotten web memory (ADR-029): digest = governance.web_digest (instance-salted
    -- sha256 of the task id, knowledge id+key, canonical URL or domain). checkpoints.restore replays them on a
    -- restored copy so nothing forgotten comes back.
    CREATE TABLE web_forgotten(
      kind TEXT NOT NULL CHECK(kind IN ('task','knowledge','source_url','source_domain')),
      digest TEXT NOT NULL, forgotten_at REAL NOT NULL, PRIMARY KEY(kind, digest));
    -- Index-friendly "a newer release was seen since" scans (knowledge.newer_release_seen).
    CREATE INDEX web_claims_created ON web_claims(created_at);
    """,
    # ---- version 8 (knowledge evolution, ADR-038; docs/knowledge/KNOWLEDGE_EVOLUTION.md) ----------------------
    """
    -- Provenance kind, verification record (ADR-035 state, category, basis, groups) and the separate times of a
    -- knowledge version. Rows written before this migration passed the ADR-026 bar: their verification records
    -- that policy. Publication and retrieval times are copied from the row's own sources; event time is unknown
    -- for them (NULL), never invented. Effective time stays valid_from; verification time last_verified_at.
    ALTER TABLE web_knowledge ADD COLUMN provenance TEXT NOT NULL DEFAULT 'verified_conclusion'
      CHECK(provenance IN ('verified_conclusion','user_asserted'));
    ALTER TABLE web_knowledge ADD COLUMN verification TEXT NOT NULL DEFAULT '{}';
    ALTER TABLE web_knowledge ADD COLUMN published_at REAL;
    ALTER TABLE web_knowledge ADD COLUMN event_at REAL;
    ALTER TABLE web_knowledge ADD COLUMN retrieved_at REAL;
    UPDATE web_knowledge SET verification='{"policy":"ADR-026"}',
      published_at=(SELECT max(json_extract(j.value,'$.published_at')) FROM json_each(web_knowledge.sources) j),
      retrieved_at=(SELECT max(json_extract(j.value,'$.retrieved_at')) FROM json_each(web_knowledge.sources) j);
    -- Provisional claims kept as research opportunities and the hypotheses of the predictive loop. Never
    -- verified knowledge: a hypothesis becomes knowledge only through consolidation and the owner's review.
    CREATE TABLE web_hypotheses(
      id INTEGER PRIMARY KEY, key TEXT NOT NULL, statement TEXT NOT NULL,
      origin TEXT NOT NULL CHECK(origin IN ('insufficient','conflicting','temporally_unresolved','disputed',
        'not_evaluated','gap','prediction_error','owner')),
      status TEXT NOT NULL CHECK(status IN ('open','supported','refuted','revised','abandoned')),
      verification TEXT NOT NULL DEFAULT '{}', claims TEXT NOT NULL DEFAULT '[]',
      claim_values TEXT NOT NULL DEFAULT '[]', polarity INTEGER NOT NULL DEFAULT 1 CHECK(polarity IN (-1,1)),
      alternatives TEXT NOT NULL DEFAULT '[]', knowledge_id INTEGER, parent_id INTEGER, task_id TEXT, note TEXT,
      created_at REAL NOT NULL, updated_at REAL NOT NULL, resolved_at REAL);
    CREATE INDEX web_hypotheses_key ON web_hypotheses(key, status);
    CREATE INDEX web_hypotheses_task ON web_hypotheses(task_id);
    -- Predictions about a knowledge item OR a hypothesis, with resolution criteria, a deadline and the forecast
    -- probability (calibration). Rebuilt because knowledge_id was NOT NULL; every row and id is copied.
    CREATE TABLE web_predictions_v8(
      id INTEGER PRIMARY KEY, knowledge_id INTEGER, hypothesis_id INTEGER, expectation TEXT NOT NULL,
      criteria TEXT NOT NULL DEFAULT '{}',
      probability REAL CHECK(probability IS NULL OR (probability >= 0 AND probability <= 1)),
      check_after REAL NOT NULL, deadline REAL, created_at REAL NOT NULL, task_id TEXT, checked_at REAL,
      outcome TEXT CHECK(outcome IN ('confirmed','error','inconclusive')), detail TEXT NOT NULL DEFAULT '{}',
      CHECK(knowledge_id IS NOT NULL OR hypothesis_id IS NOT NULL));
    INSERT INTO web_predictions_v8(id,knowledge_id,expectation,check_after,created_at,task_id,checked_at,outcome,
      detail) SELECT id,knowledge_id,expectation,check_after,created_at,task_id,checked_at,outcome,detail
      FROM web_predictions;
    DROP TABLE web_predictions;
    ALTER TABLE web_predictions_v8 RENAME TO web_predictions;
    CREATE INDEX web_predictions_due ON web_predictions(outcome, check_after);
    CREATE INDEX web_predictions_hypothesis ON web_predictions(hypothesis_id);
    -- Knowledge graph edges between typed nodes (claim, source, knowledge, interval, entity, hypothesis,
    -- prediction, observation, error). Rebuilt to add the node kinds and edge kinds; every row is copied as
    -- claim -> claim.
    CREATE TABLE web_claim_links_v8(
      id INTEGER PRIMARY KEY, task_id TEXT,
      src_kind TEXT NOT NULL DEFAULT 'claim' CHECK(src_kind IN ('claim','source','knowledge','interval','entity',
        'hypothesis','prediction','observation','error')), src TEXT NOT NULL,
      dst_kind TEXT NOT NULL DEFAULT 'claim' CHECK(dst_kind IN ('claim','source','knowledge','interval','entity',
        'hypothesis','prediction','observation','error')), dst TEXT NOT NULL,
      kind TEXT NOT NULL CHECK(kind IN ('supports','contradicts','supersedes','duplicates','derived_from',
        'evidence_for','valid_during','related_to','predicts','observed','error_of','revised_to')),
      detail TEXT NOT NULL DEFAULT '{}', created_at REAL NOT NULL);
    INSERT INTO web_claim_links_v8(id,task_id,src,dst,kind,detail,created_at)
      SELECT id,task_id,src,dst,kind,detail,created_at FROM web_claim_links;
    DROP TABLE web_claim_links;
    ALTER TABLE web_claim_links_v8 RENAME TO web_claim_links;
    CREATE INDEX web_claim_links_src ON web_claim_links(src);
    CREATE INDEX web_claim_links_dst ON web_claim_links(dst);
    CREATE INDEX web_claim_links_task ON web_claim_links(task_id);
    -- Metacognition snapshots: numbers only (calibration, evolution metrics, procedural research-policy
    -- statistics and model-adaptation guard decisions); never statements, objectives or URLs.
    CREATE TABLE web_metrics(
      id INTEGER PRIMARY KEY,
      kind TEXT NOT NULL CHECK(kind IN ('calibration','evolution','procedural','adaptation')),
      value TEXT NOT NULL DEFAULT '{}', computed_at REAL NOT NULL);
    CREATE INDEX web_metrics_kind ON web_metrics(kind, id);
    """,
    # ---- version 9 (Voice Cortex, ADR-037; docs/voice/STREAMING_AND_TRANSCRIPTS.md) -------------------------------
    """
    -- voice/transcripts.py: voice sessions and their transcript. ASR text is 'approximate', NeuroSciFi's generated
    -- text 'authoritative', typed text 'user_typed'. Raw audio is not stored unless the owner enables retention
    -- (voice_audio, bounded TTL, swept by voice/transcripts.sweep). Conversation context lives in the session row
    -- and NeuroSciFi memory, never in a speech engine.
    CREATE TABLE voice_sessions(
      id TEXT PRIMARY KEY, principal TEXT NOT NULL, device TEXT NOT NULL,
      mode TEXT NOT NULL CHECK(mode IN ('voice_text','voice_in_text_out','text_only')),
      status TEXT NOT NULL CHECK(status IN ('active','ended')), context TEXT NOT NULL DEFAULT '{}',
      started_at REAL NOT NULL, ended_at REAL, updated_at REAL NOT NULL);
    CREATE INDEX voice_sessions_principal ON voice_sessions(principal, started_at);
    CREATE TABLE voice_segments(
      id INTEGER PRIMARY KEY, session_id TEXT NOT NULL REFERENCES voice_sessions(id) ON DELETE CASCADE,
      utterance TEXT NOT NULL, seq INTEGER NOT NULL,
      speaker TEXT NOT NULL CHECK(speaker IN ('user','neuroscifi')),
      source TEXT NOT NULL CHECK(source IN ('asr','typed','model','template')),
      status TEXT NOT NULL CHECK(status IN ('provisional','final','interrupted')),
      authority TEXT NOT NULL CHECK(authority IN ('approximate','authoritative','user_typed')),
      text TEXT NOT NULL CHECK(length(text) <= 20000), corrected_text TEXT, corrected_at REAL,
      detail TEXT NOT NULL DEFAULT '{}', task_id TEXT,
      started_at REAL NOT NULL, ended_at REAL, created_at REAL NOT NULL, updated_at REAL NOT NULL,
      UNIQUE(session_id, utterance));
    CREATE INDEX voice_segments_order ON voice_segments(session_id, seq);
    CREATE INDEX voice_segments_time ON voice_segments(created_at);
    -- One capturing device per individual at a time (explicit hand-off); a lease that is not renewed expires.
    CREATE TABLE voice_capture(
      scope TEXT PRIMARY KEY, device TEXT NOT NULL, label TEXT NOT NULL, principal TEXT NOT NULL, session_id TEXT,
      acquired_at REAL NOT NULL, expires_at REAL NOT NULL);
    CREATE TABLE voice_audio(
      segment_id INTEGER PRIMARY KEY REFERENCES voice_segments(id) ON DELETE CASCADE, pcm BLOB NOT NULL,
      rate INTEGER NOT NULL, created_at REAL NOT NULL, expires_at REAL NOT NULL);
    CREATE INDEX voice_audio_expiry ON voice_audio(expires_at);
    """,
    # ---- version 10 (controlled autonomy, D4 / ADR-039 draft; docs/autonomy/RESEARCH_POLICY.md) -------------------
    """
    -- webcortex/autonomy.py: one row per research task that started, charged to the UTC day it started on, in the
    -- autonomous or the user budget. 'open' rows count their allowance (the clamped task budget), settled rows what
    -- the task used. Numbers and the task id only: no objective, query or URL. Forgetting a task keeps its row, so
    -- forgetting never refunds a budget.
    CREATE TABLE autonomy_ledger(
      task_id TEXT PRIMARY KEY, scope TEXT NOT NULL CHECK(scope IN ('autonomous','user')), day TEXT NOT NULL,
      state TEXT NOT NULL CHECK(state IN ('open','settled')), allowed TEXT NOT NULL DEFAULT '{}',
      used TEXT NOT NULL DEFAULT '{}', opened_at REAL NOT NULL, settled_at REAL);
    CREATE INDEX autonomy_ledger_day ON autonomy_ledger(scope, day, state);
    -- webcortex/nodes.py: Pocket-paired devices the owner enrolled as research nodes (instance-salted digests of
    -- the device and family fingerprints, never the credential), and research-session ownership: one owner per
    -- session (primary key), a lease that expires, and an explicit hand-off offer the target must accept.
    CREATE TABLE autonomy_nodes(
      device TEXT PRIMARY KEY, family TEXT NOT NULL, label TEXT NOT NULL, capabilities TEXT NOT NULL DEFAULT '[]',
      enrolled_by TEXT NOT NULL, enrolled_at REAL NOT NULL, revoked_at REAL);
    CREATE TABLE autonomy_sessions(
      session TEXT PRIMARY KEY, family TEXT NOT NULL, owner TEXT NOT NULL, acquired_at REAL NOT NULL,
      expires_at REAL NOT NULL, offered_to TEXT, offer_expires_at REAL);
    """,
    # ---- version 11 (voice tombstones get their own kind; governance.VOICE_KIND) ----------------------------------
    """
    -- Forgotten voice sessions were recorded as kind 'task' with the subject "voice:<session id>" because the kind
    -- CHECK had no voice kind. Rebuilt to allow 'voice_session'; every row is copied. The digest is a salted hash
    -- and cannot be recomputed here, so it is kept as is (governance.voice_digest still hashes the 'task' form):
    -- only the kind is relabelled, for the 'task' rows that governance.forget_voice_session logged in deletion_log
    -- as target_kind 'voice_session', target_id 'voice_session:#<digest>'. Research-task tombstones stay 'task'.
    CREATE TABLE web_forgotten_v11(
      kind TEXT NOT NULL CHECK(kind IN ('task','knowledge','source_url','source_domain','voice_session')),
      digest TEXT NOT NULL, forgotten_at REAL NOT NULL, PRIMARY KEY(kind, digest));
    INSERT OR IGNORE INTO web_forgotten_v11(kind,digest,forgotten_at)
      SELECT CASE WHEN f.kind='task' AND EXISTS(SELECT 1 FROM deletion_log d WHERE d.target_kind='voice_session'
                    AND d.target_id='voice_session:#' || f.digest) THEN 'voice_session' ELSE f.kind END,
             f.digest, f.forgotten_at
      FROM web_forgotten f ORDER BY f.rowid;
    DROP TABLE web_forgotten;
    ALTER TABLE web_forgotten_v11 RENAME TO web_forgotten;
    """,
    # ---- version 12 (signed node identities and attested enrolment; ADR-042 draft, webcortex/signing.py) ----------
    """
    -- A node's public key, its algorithm (Ed25519 or ECDSA-P256) and fingerprint, recorded when the owner approves
    -- an attested enrolment. `signed` marks a node enrolled with a key: its state-changing requests must be signed.
    -- Nodes enrolled before version 12 keep signed=0 and no key, and must re-enrol. Revocation deletes the key.
    ALTER TABLE autonomy_nodes ADD COLUMN alg TEXT;
    ALTER TABLE autonomy_nodes ADD COLUMN public_key TEXT;
    ALTER TABLE autonomy_nodes ADD COLUMN key_fingerprint TEXT;
    ALTER TABLE autonomy_nodes ADD COLUMN signed INTEGER NOT NULL DEFAULT 0;
    -- One pending enrolment per paired device: a Spark-issued challenge bound to the family, the node id and an
    -- expiry; once the device signed it, the key it proved, waiting for the owner to compare fingerprints.
    CREATE TABLE node_enrolments(
      device TEXT PRIMARY KEY, family TEXT NOT NULL, pocket_label TEXT NOT NULL, challenge TEXT NOT NULL,
      issued_at REAL NOT NULL, expires_at REAL NOT NULL, alg TEXT, public_key TEXT, key_fingerprint TEXT,
      attested_at REAL);
    -- Nonces of accepted signed requests, kept for twice the freshness window (replay defence).
    CREATE TABLE node_nonces(
      device TEXT NOT NULL, nonce TEXT NOT NULL, seen_at REAL NOT NULL, PRIMARY KEY(device, nonce));
    CREATE INDEX node_nonces_age ON node_nonces(seen_at);
    """,
    # ---- version 13 (retired node keys; sessions of unsigned nodes released; ADR-042 draft sections 5 and 6) ----
    """
    -- Fingerprints of node keys that were live and then revoked or replaced by another enrolment, live on no node row
    -- since (webcortex/nodes.py). A checkpoint restore or rewrite revokes every restored node row holding one, so a
    -- copy made before a revocation or a rotation never brings the old key back as live.
    CREATE TABLE node_keys_retired(fingerprint TEXT PRIMARY KEY, retired_at REAL NOT NULL);
    -- A node enrolled before signing (signed=0, no key) is not a node until it re-enrols, so it owns no research
    -- session and is offered none: whatever it held when version 12 arrived is released (nodes.py also ignores such
    -- an owner from now on).
    DELETE FROM autonomy_sessions WHERE NOT EXISTS (SELECT 1 FROM autonomy_nodes n WHERE n.device=autonomy_sessions.owner
      AND n.signed=1 AND n.public_key IS NOT NULL AND n.revoked_at IS NULL);
    UPDATE autonomy_sessions SET offered_to=NULL, offer_expires_at=NULL WHERE offered_to IS NOT NULL AND NOT EXISTS
      (SELECT 1 FROM autonomy_nodes n WHERE n.device=autonomy_sessions.offered_to AND n.signed=1
       AND n.public_key IS NOT NULL AND n.revoked_at IS NULL);
    """,
    # ---- version 14 (consolidation of expiring evidence; ADR-044, governance.sweep, beliefs.py) -------------------
    """
    -- What an expired event with consent 'learn' leaves behind, so that a belief outlives its raw events: the
    -- event's own journal position (evidence.seq, never issued twice), its epoch, channel and root, the corrected
    -- reading (bit XOR action) and its sample id. Nothing else of the event is kept: not its id (the tombstone keeps
    -- that, with the seq), actor, action and bit, provenance, consent or timestamps.
    -- One row per event and not a count per segment: a change confirmed later sets a segment boundary at a seq, a
    -- count cannot tell which sample it already holds, and the owner may still forget one event (by its id through
    -- the tombstone's seq, or by the seq itself). Every copy of a sample leaves its own row, and beliefs count the
    -- earliest copy of a sample among the journal and these rows (beliefs.py), as the journal alone did: so when
    -- the owner forgets the first copy, the next one counts, exactly as if nothing had expired.
    -- Rows are deleted only by a forget (event, reading, partner, camera, epoch); they never expire.
    CREATE TABLE evidence_consolidated(
      seq INTEGER PRIMARY KEY,
      epoch TEXT NOT NULL REFERENCES epochs(name),
      channel TEXT NOT NULL CHECK(channel IN ('camera','word','reference')),
      root TEXT NOT NULL CHECK(length(root) BETWEEN 1 AND 128),
      value INTEGER NOT NULL CHECK(value IN (0,1)),
      sample_id TEXT,
      consolidated_at REAL NOT NULL);
    CREATE INDEX evidence_consolidated_epoch ON evidence_consolidated(epoch, seq);
    -- beliefs._aggregate reads its tallies from this index alone, one group after the other, without a sort.
    CREATE INDEX evidence_consolidated_tally ON evidence_consolidated(epoch, channel, root, value, seq);
    -- The copies of one sample in seq order, with their readings: which copy is the earliest, which samples have
    -- more than one, and what the later copies read, from the index alone.
    CREATE INDEX evidence_consolidated_copies ON evidence_consolidated(epoch, channel, root, sample_id, seq, value)
      WHERE sample_id IS NOT NULL;
    -- "Does the individual still hold this root?" (a sweep asks it per root, a web query lists the roots) and the
    -- forgets of a partner or a camera: without it each is a scan of a table that only grows.
    CREATE INDEX evidence_consolidated_root ON evidence_consolidated(root, channel);
    -- A consolidated reading is tied to its tombstone by epoch and seq (the tombstone keeps the event id):
    -- forgetting a reading changes that tombstone's reason, for thousands of readings when a partner or an epoch is
    -- forgotten. The executive's horizon ("evidence through #N") is the epoch's highest seq, tombstones included.
    CREATE INDEX tombstones_epoch_seq ON tombstones(epoch, seq);
    """,
    # ---- version 15 (forgetting: one kind of a name; ADR-048) ---------------------------------------------------
    """
    -- governance.py: a camera or partner whose last evidence went while the other channel still holds the same name
    -- (a camera forgotten while a partner of that name is held, or the reverse). Its kind is scrubbed from the
    -- history (camera:<root> or partner:<root>, its map key in the summaries), the bare name stays; a restore scrubs
    -- the same kind in the copy. Like forgotten_roots, only the instance-salted digest is stored.
    CREATE TABLE forgotten_scopes(
      digest TEXT NOT NULL, kind TEXT NOT NULL CHECK(kind IN ('camera','partner')), forgotten_at REAL NOT NULL,
      PRIMARY KEY(digest, kind));
    -- governance.forget_dataset: a graph revision invalidated because it learned from a dataset the owner forgot
    -- loses its weights (blob X''), the digest of its weights (sha256 'erased': with it a guessed dataset could be
    -- refitted and checked against the file) and its metrics; it stays listed with its shape, lineage and decisions
    -- (their scores removed, graphs.erase_learned_from). The identity trigger allows exactly that one update of an
    -- invalidated revision and refuses every other, as before; an erased revision can never be made anything but
    -- invalidated again. No code deletes a revision (the audit of what was promoted stays). Refusing deletes also
    -- closes INSERT OR REPLACE, whose implicit delete fires graph_revisions_never_deleted (connect() turns
    -- recursive_triggers on): without it a REPLACE could rewrite a revision's weights, digest and status past the two
    -- triggers before it. The three statements are _TRIGGERS_15 (ensure_triggers repairs a file of an earlier build).
    DROP TRIGGER graph_identity_immutable;
    """ + ";\n".join(_TRIGGERS_15.values()) + ";\n",
    # ---- version 16 (which consolidated readings may be a later copy of a sample; beliefs._copied_samples) ----------
    """
    -- Beliefs count one copy of a sample (the earliest). Finding the samples with more than one reading was a grouped
    -- pass over every reading of the epoch on every belief computation (about 0.1 to 0.3 s per million readings with
    -- a sample id), even when no sample was ever recorded twice. `copied` lets SQLite answer "which samples can have
    -- more than one reading?" from a partial index that holds only the flagged readings.
    -- The rule, kept by the triggers below and by nothing else: of any two readings of one sample (epoch, channel,
    -- root, sample_id) at least one has copied=1. The reading that arrives second, by an insert or by an update of
    -- those columns, finds the first and is flagged. A flag is never cleared, so it can be stale (the other reading
    -- was forgotten since): a stale flag makes beliefs look at one sample that turns out to have one reading, the
    -- result is the same. Nothing reads `copied` as a fact about a sample; it only narrows where to look.
    ALTER TABLE evidence_consolidated ADD COLUMN copied INTEGER NOT NULL DEFAULT 0 CHECK(copied IN (0,1));
    -- Readings already held: every reading with an earlier reading of its sample (one seek per reading with a sample
    -- id, once).
    UPDATE evidence_consolidated SET copied=1 WHERE sample_id IS NOT NULL AND EXISTS (
      SELECT 1 FROM evidence_consolidated d WHERE d.epoch=evidence_consolidated.epoch
      AND d.channel=evidence_consolidated.channel AND d.root=evidence_consolidated.root
      AND d.sample_id=evidence_consolidated.sample_id AND d.seq<evidence_consolidated.seq);
    CREATE INDEX evidence_consolidated_copied ON evidence_consolidated(epoch, channel, root, sample_id)
      WHERE copied=1;
    CREATE TRIGGER evidence_consolidated_copied_insert AFTER INSERT ON evidence_consolidated
      WHEN NEW.sample_id IS NOT NULL AND NEW.copied=0 AND EXISTS (
        SELECT 1 FROM evidence_consolidated d WHERE d.epoch=NEW.epoch AND d.channel=NEW.channel
        AND d.root=NEW.root AND d.sample_id=NEW.sample_id AND d.seq<>NEW.seq)
    BEGIN
      UPDATE evidence_consolidated SET copied=1 WHERE seq=NEW.seq;
    END;
    CREATE TRIGGER evidence_consolidated_copied_update AFTER UPDATE OF epoch, channel, root, sample_id
      ON evidence_consolidated
      WHEN NEW.sample_id IS NOT NULL AND NEW.copied=0 AND EXISTS (
        SELECT 1 FROM evidence_consolidated d WHERE d.epoch=NEW.epoch AND d.channel=NEW.channel
        AND d.root=NEW.root AND d.sample_id=NEW.sample_id AND d.seq<>NEW.seq)
    BEGIN
      UPDATE evidence_consolidated SET copied=1 WHERE seq=NEW.seq;
    END;
    CREATE TRIGGER evidence_consolidated_copied_kept BEFORE UPDATE OF copied ON evidence_consolidated
      WHEN OLD.copied=1 AND NEW.copied=0
    BEGIN
      SELECT RAISE(ABORT, 'evidence_consolidated.copied is never cleared');
    END;
    """,
    # ---- version 17 (the imagined store: provenance kinds and quarantine; ADR-049, instance/imagined.py) ----------
    """
    -- instance/imagined.py: content the system produced itself that is not evidence (provenance.QUARANTINED:
    -- simulation, speculation, inference). Stored apart from every evidence table, bounded (InstanceConfig
    -- max_imagined_rows, imagined_lifetime_seconds), and empty until a mechanism writes to it. A record is never
    -- rewritten: only its outcome slot (what was later observed) is filled, once.
    -- IF NOT EXISTS throughout, as in version 3: a file put back to an earlier version by hand (the tests' downgrade
    -- helpers) may still hold these objects, and migrating it again must not fail.
    CREATE TABLE IF NOT EXISTS imagined(
      id TEXT PRIMARY KEY CHECK(id GLOB 'imagined:""" + "[0-9a-f]" * 32 + """'),
      kind TEXT NOT NULL CHECK(kind IN ('simulation','speculation','inference')),
      payload TEXT NOT NULL CHECK(json_valid(payload) AND length(payload) <= 65536),
      assumptions TEXT NOT NULL CHECK(json_valid(assumptions) AND json_type(assumptions)='array'),
      uncertainty TEXT NOT NULL CHECK(length(uncertainty) BETWEEN 1 AND 2000),
      mechanism TEXT NOT NULL CHECK(length(mechanism) BETWEEN 1 AND 64),
      mechanism_version TEXT NOT NULL CHECK(length(mechanism_version) BETWEEN 1 AND 64),
      model TEXT CHECK(model IS NULL OR length(model) BETWEEN 1 AND 200),
      question TEXT NOT NULL CHECK(length(question) BETWEEN 1 AND 2000),
      created_at REAL NOT NULL,
      expires_at REAL NOT NULL CHECK(expires_at > created_at),
      outcome TEXT CHECK(outcome IS NULL OR (json_valid(outcome) AND length(outcome) <= 65536)),
      observed_at REAL,
      CHECK((outcome IS NULL) = (observed_at IS NULL)));
    CREATE INDEX IF NOT EXISTS imagined_expiry ON imagined(expires_at);
    CREATE INDEX IF NOT EXISTS imagined_age ON imagined(created_at);
    -- What a record was derived from (observed 0) and the evidence its outcome names (observed 1), by kind and id:
    -- forgetting any of them removes the record (imagined.purge_orphans).
    CREATE TABLE IF NOT EXISTS imagined_refs(
      record_id TEXT NOT NULL REFERENCES imagined(id) ON DELETE CASCADE,
      ref_kind TEXT NOT NULL CHECK(ref_kind IN ('task','knowledge','claim','source','hypothesis','prediction',
        'evidence','consolidated','epoch','camera','partner','dataset','graph','imagined')),
      ref_id TEXT NOT NULL CHECK(length(ref_id) BETWEEN 1 AND 128),
      observed INTEGER NOT NULL DEFAULT 0 CHECK(observed IN (0,1)),
      PRIMARY KEY(record_id, ref_kind, ref_id));
    CREATE INDEX IF NOT EXISTS imagined_refs_target ON imagined_refs(ref_kind, ref_id);
    -- Payload-free tombstones of removed records (digest = governance.root_digest(instance id, 'imagined:' id)), so a
    -- restore removes them from an older copy too (checkpoints._replay). Kept for the longest lifetime a record can
    -- have, then dropped by the sweep (imagined.expire).
    CREATE TABLE IF NOT EXISTS imagined_forgotten(
      digest TEXT PRIMARY KEY,
      reason TEXT NOT NULL CHECK(reason IN ('purged','forgotten','expired','evicted')),
      forgotten_at REAL NOT NULL);
    """ + _INDEX_17 + """;
    -- The store's own triggers (schema._STORE_TRIGGERS_17).
    """ + ";\n".join(_STORE_TRIGGERS_17.values()) + """;
    -- No reference column of an evidence-side table may name an imagined record (schema._NO_IMAGINED).
    """ + ";\n".join(NO_IMAGINED_TRIGGERS.values()) + ";\n",
    # ---- version 18 (recursive knowledge evolution, lane K, ADR-055; webcortex/premises.py, reflection.py, ...) ----
    """
    -- Hypothesis fields of directive 7.2, one row per hypothesis recorded after this migration (older hypotheses have
    -- none: nothing is invented for them): the assumptions it makes (template statements from its own records), the
    -- claims that speak against it, the expected information gain (bits) and the cost of one investigation when it
    -- was recorded, and its revision record (every status change, with the evidence that made it). A table beside
    -- web_hypotheses, not new columns, so the migration can run again on a file that already holds it (IF NOT EXISTS
    -- throughout, as version 17).
    CREATE TABLE IF NOT EXISTS web_hypothesis_details(
      hypothesis_id INTEGER PRIMARY KEY,
      assumptions TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(assumptions)),
      counter_evidence TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(counter_evidence)
        AND counter_evidence NOT GLOB '*"imagined:*'),
      expected_info_gain REAL, cost REAL,
      revisions TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(revisions)), created_at REAL NOT NULL);
    -- What a knowledge item or a hypothesis rests on (its premises), recorded when it is derived. Never rewritten for
    -- older rows. A premise is a stored record of the individual; an imagined record is never a premise.
    CREATE TABLE IF NOT EXISTS web_premises(
      dependent_kind TEXT NOT NULL CHECK(dependent_kind IN ('knowledge','hypothesis')),
      dependent_id INTEGER NOT NULL,
      premise_kind TEXT NOT NULL CHECK(premise_kind IN ('knowledge','claim','hypothesis')),
      premise_id TEXT NOT NULL CHECK(length(premise_id) BETWEEN 1 AND 128 AND premise_id NOT GLOB 'imagined:*'),
      relation TEXT NOT NULL CHECK(relation IN ('supported_by','alternative_to','revision_of')),
      created_at REAL NOT NULL,
      PRIMARY KEY(dependent_kind, dependent_id, premise_kind, premise_id));
    CREATE INDEX IF NOT EXISTS web_premises_premise ON web_premises(premise_kind, premise_id);
    -- A mark "to re-check": a premise changed (superseded, contradicted, forgotten), a prediction the subject rested
    -- on failed, or the idle re-check chose it. A mark never changes a belief; it queues a re-verification, and the
    -- subject changes only through the normal evidence path. cause holds kind and id of what changed (never text).
    CREATE TABLE IF NOT EXISTS web_rechecks(
      id INTEGER PRIMARY KEY,
      subject_kind TEXT NOT NULL CHECK(subject_kind IN ('knowledge','hypothesis')),
      subject_id INTEGER NOT NULL,
      reason TEXT NOT NULL CHECK(reason IN ('premise_superseded','premise_contradicted','premise_forgotten',
        'prediction_failed','idle','reflection')),
      cause TEXT NOT NULL DEFAULT '{}' CHECK(json_valid(cause)),
      status TEXT NOT NULL CHECK(status IN ('marked','queued','done','dropped')),
      task_id TEXT, outcome TEXT, created_at REAL NOT NULL, updated_at REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS web_rechecks_subject ON web_rechecks(subject_kind, subject_id, status);
    CREATE INDEX IF NOT EXISTS web_rechecks_task ON web_rechecks(task_id);
    -- Reflection reports (webcortex/reflection.py): deterministic, over a period, every line naming the record ids it
    -- was read from; the bounded actions it took. Numbers, ids and template text only (no statement is quoted).
    CREATE TABLE IF NOT EXISTS web_reflections(
      id INTEGER PRIMARY KEY, period_from REAL NOT NULL, period_to REAL NOT NULL,
      report TEXT NOT NULL CHECK(json_valid(report)), actions TEXT NOT NULL DEFAULT '[]' CHECK(json_valid(actions)),
      trigger TEXT NOT NULL CHECK(trigger IN ('owner','schedule')), created_at REAL NOT NULL);
    -- The improvement ledger (directive 7.7): every adopted or reverted change of a strategy or rule, with its
    -- evidence (benchmark run ids), generalisation, regressions checked, cost, reproducibility, the decision and who
    -- decided. Append-only: a later row supersedes an earlier one for the same capability.
    CREATE TABLE IF NOT EXISTS improvement_ledger(
      id INTEGER PRIMARY KEY, capability TEXT NOT NULL CHECK(length(capability) BETWEEN 1 AND 80),
      level INTEGER NOT NULL CHECK(level BETWEEN 1 AND 3),
      change TEXT NOT NULL CHECK(length(change) BETWEEN 1 AND 500),
      evidence TEXT NOT NULL CHECK(json_valid(evidence)), generalisation TEXT NOT NULL CHECK(json_valid(generalisation)),
      regressions TEXT NOT NULL CHECK(json_valid(regressions)), cost TEXT NOT NULL CHECK(json_valid(cost)),
      reproducibility TEXT NOT NULL CHECK(json_valid(reproducibility)),
      decision TEXT NOT NULL CHECK(decision IN ('retain','revise','revert')),
      decided_by TEXT NOT NULL CHECK(decided_by IN ('owner','gate')), created_at REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS improvement_ledger_capability ON improvement_ledger(capability, id);
    CREATE TRIGGER IF NOT EXISTS improvement_ledger_append_only BEFORE UPDATE ON improvement_ledger
      BEGIN SELECT RAISE(ABORT,'the improvement ledger is append-only'); END;
    """ + _TRIGGERS_18["improvement_ledger_no_delete"] + ";\n",
    # ---- version 19 (review1 A2/A3: the request-path reads of web_events by kind and time) ----------------------
    """
    -- Presence's recent predictions and findings, the selective broadcast's hourly count, the autonomy windows and
    -- the self-description's latest decisions read web_events by kind and a recent time; without this index each
    -- scanned the whole episode log (500,000 events: about 40 ms per Presence poll). Additive, no data changes.
    CREATE INDEX IF NOT EXISTS web_events_kind_time ON web_events(kind, created_at);
    """,
    # ---- version 20 (OMNIMIND: the artifact store's index; ADR-071, artifacts/store.py) --------------------------
    """
    -- artifacts/store.py: the index of the files the owner handed over (origin 'given') and of what the system made
    -- (origin 'made': never evidence, labelled so wherever listed; ADR-071). The bytes, the text layer and a made
    -- artifact's specification live OUTSIDE this file, in <stem>.artifacts.sqlite (content-addressed by sha256,
    -- never in a checkpoint). A row holds ids, the hash, the size, what was detected, the owner's label and a bounded
    -- JSON index (describe() of the representation, at most 32 KiB). Its identity is never rewritten; only its
    -- state (bytes missing or corrupt) and the injection flag change. IF NOT EXISTS throughout, as version 17.
    CREATE TABLE IF NOT EXISTS artifacts(
      seq INTEGER PRIMARY KEY AUTOINCREMENT,
      id TEXT UNIQUE NOT NULL CHECK(id GLOB '""" + _ARTIFACT_ID + """'),
      sha256 TEXT NOT NULL CHECK(length(sha256)=64 AND sha256 NOT GLOB '*[^0-9a-f]*'),
      size INTEGER NOT NULL CHECK(size >= 0),
      family TEXT NOT NULL CHECK(length(family) BETWEEN 1 AND 32),
      format TEXT NOT NULL CHECK(length(format) BETWEEN 1 AND 64),
      media_type TEXT NOT NULL CHECK(length(media_type) BETWEEN 1 AND 128),
      origin TEXT NOT NULL CHECK(origin IN ('given','fetched','made')),
      maker TEXT CHECK(maker IS NULL OR length(maker) BETWEEN 1 AND 80),
      label TEXT NOT NULL CHECK(length(label) BETWEEN 1 AND 255),
      index_json TEXT NOT NULL CHECK(json_valid(index_json) AND length(CAST(index_json AS BLOB)) <= 32768),
      scope TEXT NOT NULL DEFAULT 'owner' CHECK(scope IN ('owner','family','agent')),
      flagged INTEGER NOT NULL DEFAULT 0 CHECK(flagged IN (0,1)),
      created_at REAL NOT NULL,
      state TEXT NOT NULL DEFAULT 'stored' CHECK(state IN ('stored','missing','corrupt')),
      CHECK((origin='made') = (maker IS NOT NULL)));
    CREATE INDEX IF NOT EXISTS artifacts_sha ON artifacts(sha256);
    CREATE TRIGGER IF NOT EXISTS artifacts_never_rewritten BEFORE UPDATE OF seq, id, sha256, size, family, format,
      media_type, origin, maker, label, index_json, scope, created_at ON artifacts
      BEGIN SELECT RAISE(ABORT,'an artifact is never rewritten'); END;
    -- Links between artifacts (derivation, bundle membership, cross-modal relations), on the artifact side only:
    -- no evidence-side table names an artifact (the triggers below). `how` is a short machine-readable statement of
    -- the basis, never text taken from an artifact.
    CREATE TABLE IF NOT EXISTS artifact_links(
      src TEXT NOT NULL CHECK(src GLOB '""" + _ARTIFACT_ID + """'),
      relation TEXT NOT NULL CHECK(relation IN ('derived_from','contains','describes','same_subject','same_time',
        'consistent_with','contradicts')),
      dst_kind TEXT NOT NULL CHECK(dst_kind IN ('artifact')),
      dst_id TEXT NOT NULL CHECK(dst_id GLOB '""" + _ARTIFACT_ID + """' AND dst_id != src),
      how TEXT NOT NULL CHECK(length(how) BETWEEN 1 AND 200 AND how NOT GLOB '*[^a-z0-9_.:=,;/+-]*'),
      confidence REAL NOT NULL CHECK(confidence BETWEEN 0 AND 1),
      created_at REAL NOT NULL,
      PRIMARY KEY(src, relation, dst_kind, dst_id));
    CREATE INDEX IF NOT EXISTS artifact_links_dst ON artifact_links(dst_kind, dst_id);
    -- What was done to which artifact: ids, hashes, sizes, kinds and times, never a name or content. Append-only:
    -- never updated, and a row is deleted only once its artifact is gone (the forget path).
    CREATE TABLE IF NOT EXISTS artifact_events(
      id INTEGER PRIMARY KEY,
      artifact_id TEXT NOT NULL CHECK(artifact_id GLOB '""" + _ARTIFACT_ID + """'),
      action TEXT NOT NULL CHECK(action IN ('added','made','linked','exported','marked_missing','marked_corrupt')),
      sha256 TEXT CHECK(sha256 IS NULL OR length(sha256)=64),
      size INTEGER,
      kind TEXT CHECK(kind IS NULL OR length(kind) BETWEEN 1 AND 64),
      at REAL NOT NULL);
    CREATE INDEX IF NOT EXISTS artifact_events_artifact ON artifact_events(artifact_id);
    CREATE TRIGGER IF NOT EXISTS artifact_events_append_only BEFORE UPDATE ON artifact_events
      BEGIN SELECT RAISE(ABORT,'artifact events are append-only'); END;
    CREATE TRIGGER IF NOT EXISTS artifact_events_kept_while_held BEFORE DELETE ON artifact_events
      WHEN EXISTS (SELECT 1 FROM artifacts WHERE id=OLD.artifact_id)
      BEGIN SELECT RAISE(ABORT,'artifact events are append-only'); END;
    -- Payload-free tombstones of forgotten artifacts (digest = the instance-salted digest of the id, as
    -- imagined_forgotten), which a restore replays (checkpoints._replay).
    CREATE TABLE IF NOT EXISTS artifact_forgotten(
      digest TEXT PRIMARY KEY,
      reason TEXT NOT NULL CHECK(reason IN ('forgotten','root_forgotten','source_forgotten')),
      forgotten_at REAL NOT NULL);
    -- How often a format ended undecoded (DESIGN §3: the evidence for which formats are missing most). The format is
    -- a name from detect's own table, never from the input.
    CREATE TABLE IF NOT EXISTS artifact_gaps(
      format TEXT NOT NULL CHECK(length(format) BETWEEN 1 AND 64),
      outcome TEXT NOT NULL CHECK(outcome IN ('opaque','unsupported')),
      count INTEGER NOT NULL CHECK(count >= 0),
      first_at REAL NOT NULL, last_at REAL NOT NULL,
      PRIMARY KEY(format, outcome));
    -- No reference column of an evidence-side table may name an artifact (schema._NO_IMAGINED's columns).
    """ + ";\n".join(NO_ARTIFACT_TRIGGERS.values()) + ";\n",
    # ---- version 21 (OMNIMIND Wave O-1 lane L: outcomes of made forms; ADR-078, artifacts/learn.py) --------------
    """
    -- artifacts/learn.py: what happened to a form the system made, from OUTSIDE the system only: the owner kept it,
    -- dismissed it or replaced it by another form (`nsf artifact feedback`), or the independent check of its bytes
    -- passed or failed when it was made. Never the planner's own scores. A row holds the key the planner used
    -- (content kind, purpose, device), the form shown, the outcome, the time and the made artifact's id; words of
    -- the planner's own vocabularies only (no text from a request or an artifact). On the artifact side: no
    -- evidence-side table names it, and a row goes with its artifact (every forget, and a restore's replay, delete
    -- the artifact's row, and the trigger below takes its outcomes). Never rewritten. IF NOT EXISTS throughout.
    CREATE TABLE IF NOT EXISTS form_outcomes(
      id INTEGER PRIMARY KEY,
      artifact_id TEXT NOT NULL CHECK(artifact_id GLOB '""" + _ARTIFACT_ID + """'),
      kind TEXT NOT NULL CHECK(length(kind) BETWEEN 1 AND 32 AND kind NOT GLOB '*[^a-z_]*'),
      purpose TEXT NOT NULL CHECK(length(purpose) BETWEEN 1 AND 32 AND purpose NOT GLOB '*[^a-z_]*'),
      device TEXT NOT NULL CHECK(length(device) BETWEEN 1 AND 16 AND device NOT GLOB '*[^a-z_]*'),
      form TEXT NOT NULL CHECK(length(form) BETWEEN 1 AND 64 AND form NOT GLOB '*[^a-z_+]*'),
      outcome TEXT NOT NULL CHECK(outcome IN ('kept','dismissed','replaced','check_passed','check_failed')),
      replaced_by TEXT CHECK(replaced_by IS NULL OR (length(replaced_by) BETWEEN 1 AND 32
        AND replaced_by NOT GLOB '*[^a-z_]*')),
      source TEXT NOT NULL CHECK(source IN ('owner','check')),
      at REAL NOT NULL,
      CHECK((outcome='replaced') = (replaced_by IS NOT NULL)),
      CHECK((source='check') = (outcome IN ('check_passed','check_failed'))));
    CREATE INDEX IF NOT EXISTS form_outcomes_key ON form_outcomes(kind, purpose, device);
    CREATE INDEX IF NOT EXISTS form_outcomes_artifact ON form_outcomes(artifact_id);
    CREATE TRIGGER IF NOT EXISTS form_outcomes_name_a_made_artifact BEFORE INSERT ON form_outcomes
      WHEN NOT EXISTS (SELECT 1 FROM artifacts WHERE id=NEW.artifact_id AND origin='made')
      BEGIN SELECT RAISE(ABORT,'a form outcome names a made artifact this individual holds'); END;
    CREATE TRIGGER IF NOT EXISTS form_outcomes_never_rewritten BEFORE UPDATE ON form_outcomes
      BEGIN SELECT RAISE(ABORT,'a form outcome is never rewritten'); END;
    CREATE TRIGGER IF NOT EXISTS form_outcomes_go_with_their_artifact AFTER DELETE ON artifacts
      BEGIN DELETE FROM form_outcomes WHERE artifact_id=OLD.id; END;
    """,
    # ---- version 22 (MCS Wave 1: the prediction ledger's store and its references; docs/mcs/ARCHITECTURE.md 3, 14) --
    """
    -- mcs/ledger.py writes the predictions that have no durable home elsewhere (ARCHITECTURE 4: change.alarm and
    -- epoch.match, only with the owner's mcs_observe on); mcs/lineage.py deletes what a forget or a restore leaves
    -- unsupported. No column holds a scope, epoch or partner name: a scope or an epoch is a lineage.digest (16 hex,
    -- salted with the instance id); every text column holds a fixed word of mcs/contracts.py or a digest or an id;
    -- the JSON columns hold numbers, booleans and fixed words only (mcs_predictions_bounded_json_*). The issued
    -- columns are never rewritten and the outcome is filled once, by the database. IF NOT EXISTS throughout.
    CREATE TABLE IF NOT EXISTS mcs_predictions(
      id TEXT PRIMARY KEY CHECK(id GLOB '""" + _MCS_PREDICTION_ID + """'),
      family TEXT NOT NULL CHECK(family IN (""" + _MCS_FAMILIES + """)),
      target_kind TEXT NOT NULL CHECK(""" + _mcs_word("target_kind") + """),
      target_ref TEXT NOT NULL CHECK(length(target_ref) BETWEEN 1 AND 64),
      scope_digest TEXT CHECK(scope_digest IS NULL OR """ + _mcs_digest("scope_digest") + """),
      epoch_digest TEXT CHECK(epoch_digest IS NULL OR """ + _mcs_digest("epoch_digest") + """),
      issued_at REAL NOT NULL CHECK(typeof(issued_at) IN ('real','integer')),
      issued_state_version INTEGER NOT NULL CHECK(typeof(issued_state_version)='integer'
        AND issued_state_version >= 0),
      due_at REAL CHECK(due_at IS NULL OR typeof(due_at) IN ('real','integer')),
      distribution TEXT NOT NULL CHECK(""" + _mcs_json("distribution") + """),
      mechanism TEXT NOT NULL CHECK(""" + _mcs_word("mechanism") + """),
      mechanism_version TEXT NOT NULL CHECK(""" + _mcs_word("mechanism_version") + """),
      settlement_rule TEXT NOT NULL CHECK(""" + _mcs_word("settlement_rule") + """),
      outcome_source TEXT CHECK(outcome_source IS NULL OR outcome_source IN (""" + _MCS_SOURCES + """)),
      outcome TEXT CHECK(outcome IS NULL OR (""" + _mcs_json("outcome") + """)),
      settled_at REAL CHECK(settled_at IS NULL OR typeof(settled_at) IN ('real','integer')),
      status TEXT NOT NULL CHECK(status IN (""" + _MCS_STATUSES + """)),
      CHECK(scope_digest IS NULL OR epoch_digest IS NOT NULL),     -- a scope is one root of one epoch
      CHECK((status = 'settled') = (outcome IS NOT NULL)),
      CHECK((outcome IS NULL) = (outcome_source IS NULL)),
      CHECK((status = 'open') = (settled_at IS NULL)));
    CREATE INDEX IF NOT EXISTS mcs_predictions_target ON mcs_predictions(target_kind, target_ref);
    CREATE INDEX IF NOT EXISTS mcs_predictions_scope ON mcs_predictions(scope_digest) WHERE scope_digest IS NOT NULL;
    CREATE INDEX IF NOT EXISTS mcs_predictions_epoch ON mcs_predictions(epoch_digest) WHERE epoch_digest IS NOT NULL;
    CREATE INDEX IF NOT EXISTS mcs_predictions_family ON mcs_predictions(family, settled_at);
    CREATE INDEX IF NOT EXISTS mcs_predictions_due ON mcs_predictions(status, due_at);
    -- What each MCS record refers to (contracts.REF_KINDS): an epoch by its digest, an owner's question by its id, a
    -- reading by its seq. A forget finds the records resting on what it removed through this table and the digest
    -- columns, never by reading JSON (lineage.purge_orphans). A reference is never rewritten and goes with its record.
    CREATE TABLE IF NOT EXISTS mcs_refs(
      owner_kind TEXT NOT NULL CHECK(""" + _mcs_word("owner_kind") + """),
      owner_id TEXT NOT NULL CHECK(length(owner_id) BETWEEN 1 AND 64),
      ref_kind TEXT NOT NULL CHECK(""" + _mcs_word("ref_kind") + """),
      ref_id TEXT NOT NULL CHECK(length(ref_id) BETWEEN 1 AND 64),
      PRIMARY KEY(owner_kind, owner_id, ref_kind, ref_id));
    CREATE INDEX IF NOT EXISTS mcs_refs_target ON mcs_refs(ref_kind, ref_id);
    """ + ";\n".join(_TRIGGERS_22.values()) + """;
    -- No reference column of an MCS table may name an imagined record or an artifact (as schema._NO_IMAGINED).
    """ + ";\n".join(_no_imagined_triggers(_NO_IMAGINED_MCS).values()) + ";\n"
    + ";\n".join(_no_artifact_triggers(_NO_IMAGINED_MCS).values()) + ";\n",
    # ---- version 23 (MCS Wave 4: M1's product path; docs/mcs/ARCHITECTURE.md 3, 12; PREREGISTRATION Correction 46) --
    """
    -- mcs/diagnose.py opens deficiencies, mcs/lifecycle.py moves proposals and appends profiles, mcs/sentinel.py and
    -- the owner set holds, mcs/lifecycle.py counts; mcs/lineage.py deletes a scope's rows when a reading of it leaves,
    -- ends the open proposals of an epoch a reading leaves (ARCHITECTURE 3.3) and raises removed_by_forget and
    -- removed_by_expiry. No column holds a scope, epoch or partner name (digests only); every text column is text
    -- without a NUL byte and holds a fixed word, an id or a digest; every JSON column is canonical JSON of fixed keys,
    -- each number bounded by its meaning. Ids are random (3.2): a prefix and 32 hex characters. IF NOT EXISTS
    -- throughout. It also gives the Wave 1 tables the same text and JSON checks (mcs_*_shape*).
    CREATE TABLE IF NOT EXISTS mcs_deficiencies(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "md_") + """),
      capability TEXT NOT NULL CHECK(""" + _word4("capability") + """),
      scope_digest TEXT NOT NULL CHECK(""" + _digest4("scope_digest") + """),
      epoch_digest TEXT NOT NULL CHECK(""" + _digest4("epoch_digest") + """),
      criterion TEXT NOT NULL CHECK(""" + _txt("criterion") + """ AND criterion IN (""" + _MCS4_CRITERIA + """)),
      measure TEXT NOT NULL CHECK(""" + _canonical("measure") + """),
      opened_at REAL NOT NULL CHECK(typeof(opened_at) IN ('real','integer')),
      opened_state_version INTEGER NOT NULL CHECK(typeof(opened_state_version)='integer'
        AND opened_state_version >= 0),
      status TEXT NOT NULL CHECK(""" + _txt("status") + """ AND status IN (""" + _MCS4_DEFICIENCY_STATUSES + """)),
      closed_at REAL CHECK(closed_at IS NULL OR typeof(closed_at) IN ('real','integer')),
      close_reason TEXT CHECK(close_reason IS NULL OR (""" + _word4("close_reason") + """)),
      CHECK((status = 'open') = (closed_at IS NULL)),
      CHECK((closed_at IS NULL) = (close_reason IS NULL)));
    CREATE UNIQUE INDEX IF NOT EXISTS mcs_deficiencies_one_open ON mcs_deficiencies(capability, scope_digest)
      WHERE status = 'open';
    CREATE INDEX IF NOT EXISTS mcs_deficiencies_scope ON mcs_deficiencies(scope_digest);
    CREATE INDEX IF NOT EXISTS mcs_deficiencies_epoch ON mcs_deficiencies(epoch_digest);
    CREATE TABLE IF NOT EXISTS mcs_proposals(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "mp_") + """),
      content_key TEXT CHECK(content_key IS NULL OR (""" + _txt("content_key") + """
        AND length(CAST(content_key AS BLOB)) = 32 AND content_key NOT GLOB '*[^0-9a-f]*')),
      capability TEXT NOT NULL CHECK(""" + _word4("capability") + """),
      parameter TEXT NOT NULL CHECK(""" + _word4("parameter") + """),
      scope_digest TEXT NOT NULL CHECK(""" + _digest4("scope_digest") + """),
      epoch_digest TEXT NOT NULL CHECK(""" + _digest4("epoch_digest") + """),
      deficiency_id TEXT NOT NULL CHECK(""" + _id4("deficiency_id", "md_") + """),
      from_index INTEGER NOT NULL CHECK(typeof(from_index) = 'integer' AND from_index >= 0),
      to_index INTEGER NOT NULL CHECK(typeof(to_index) = 'integer' AND to_index >= 0),
      rule_version TEXT NOT NULL CHECK(""" + _txt("rule_version") + """ AND length(rule_version) BETWEEN 1 AND 64
        AND rule_version NOT GLOB '*[^A-Za-z0-9_.-]*'),                  -- a variant's name (V1)
      basis TEXT NOT NULL CHECK(""" + _canonical("basis") + """),
      state TEXT NOT NULL CHECK(""" + _txt("state") + """ AND state IN (""" + _words(_MCS4_PROPOSAL_STATES) + """)),
      outcome TEXT CHECK(outcome IS NULL OR (""" + _txt("outcome") + """ AND outcome IN (""" + _MCS4_OUTCOMES + """))),
      history TEXT NOT NULL CHECK(""" + _canonical("history", "array") + """),
      created_at REAL NOT NULL CHECK(typeof(created_at) IN ('real','integer')),
      updated_at REAL NOT NULL CHECK(typeof(updated_at) IN ('real','integer') AND updated_at >= created_at),
      CHECK(parameter != 'beliefs.reading_error' OR (from_index <= 4 AND to_index <= 4)),
      CHECK(from_index != to_index),
      -- the outcome follows the state: none before the forward test ends; the test's own word after it; supported
      -- once supported; a withdrawn or ended row keeps whether it had reached supported
      CHECK(CASE WHEN state IN ('drafted','experimenting') THEN outcome IS NULL
                 WHEN state IN ('unsupported','inconclusive') THEN outcome IS state
                 WHEN state IN ('withdrawn','ended') THEN outcome IS NULL OR outcome IS 'supported'
                 ELSE outcome IS 'supported' END));
    CREATE UNIQUE INDEX IF NOT EXISTS mcs_proposals_content_key ON mcs_proposals(content_key)
      WHERE content_key IS NOT NULL;
    CREATE UNIQUE INDEX IF NOT EXISTS mcs_proposals_one_open ON mcs_proposals(scope_digest, parameter)
      WHERE state IN (""" + _words(_MCS4_OPEN_STATES) + """);
    CREATE INDEX IF NOT EXISTS mcs_proposals_scope ON mcs_proposals(scope_digest);
    CREATE INDEX IF NOT EXISTS mcs_proposals_epoch ON mcs_proposals(epoch_digest);
    -- the open proposals of an epoch a reading leaves are ended (lineage): found by this index alone, whatever the
    -- number of terminal proposals
    CREATE INDEX IF NOT EXISTS mcs_proposals_open_epoch ON mcs_proposals(epoch_digest)
      WHERE state IN (""" + _words(_MCS4_OPEN_STATES) + """);
    CREATE INDEX IF NOT EXISTS mcs_proposals_deficiency ON mcs_proposals(deficiency_id);
    CREATE TABLE IF NOT EXISTS mcs_profiles(
      scope_digest TEXT NOT NULL CHECK(""" + _digest4("scope_digest") + """),
      epoch_digest TEXT NOT NULL CHECK(""" + _digest4("epoch_digest") + """),
      parameter TEXT NOT NULL CHECK(""" + _word4("parameter") + """),
      revision INTEGER NOT NULL CHECK(typeof(revision)='integer' AND revision >= 1),
      value_index INTEGER NOT NULL CHECK(typeof(value_index) = 'integer' AND value_index >= 0),
      state TEXT NOT NULL CHECK(""" + _txt("state") + """ AND state IN (""" + _MCS4_PROFILE_STATES + """)),
      proposal_id TEXT CHECK(proposal_id IS NULL OR (""" + _id4("proposal_id", "mp_") + """)),
      applied_at REAL NOT NULL CHECK(typeof(applied_at) IN ('real','integer')),
      applied_state_version INTEGER NOT NULL CHECK(typeof(applied_state_version)='integer'
        AND applied_state_version >= 0),
      basis TEXT NOT NULL CHECK(""" + _canonical("basis") + """),
      CHECK(parameter != 'beliefs.reading_error' OR value_index <= 4),     -- the grid of registry.PARAMETERS
      CHECK(revision > 1 OR state = 'applied'),
      PRIMARY KEY(scope_digest, parameter, revision));
    CREATE INDEX IF NOT EXISTS mcs_profiles_epoch ON mcs_profiles(epoch_digest);
    CREATE INDEX IF NOT EXISTS mcs_profiles_proposal ON mcs_profiles(proposal_id) WHERE proposal_id IS NOT NULL;
    CREATE TABLE IF NOT EXISTS mcs_holds(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "mh_") + """),
      target TEXT NOT NULL CHECK(""" + _txt("target") + """ AND target IN (""" + _MCS4_HOLD_TARGETS + """)),
      capability TEXT CHECK(capability IS NULL OR (""" + _word4("capability") + """)),
      scope_digest TEXT CHECK(scope_digest IS NULL OR (""" + _digest4("scope_digest") + """)),
      at REAL NOT NULL CHECK(typeof(at) IN ('real','integer')),
      by TEXT NOT NULL CHECK(""" + _txt("by") + """ AND by IN (""" + _MCS4_HOLD_BY + """)),
      reason TEXT NOT NULL CHECK(""" + _word4("reason") + """),
      cleared_at REAL CHECK(cleared_at IS NULL OR (typeof(cleared_at) IN ('real','integer') AND cleared_at >= at)),
      cleared_by TEXT CHECK(cleared_by IS NULL OR (""" + _txt("cleared_by") + """ AND cleared_by = 'owner')),
      CHECK((cleared_at IS NULL) = (cleared_by IS NULL)),
      CHECK(target != 'all' OR (capability IS NULL AND scope_digest IS NULL)),
      CHECK(target != 'capability' OR (capability IS NOT NULL AND scope_digest IS NULL)),
      CHECK(target != 'scope' OR (capability IS NOT NULL AND scope_digest IS NOT NULL)));
    CREATE INDEX IF NOT EXISTS mcs_holds_scope ON mcs_holds(scope_digest) WHERE scope_digest IS NOT NULL;
    CREATE TABLE IF NOT EXISTS mcs_counts(
      capability TEXT NOT NULL CHECK(""" + _word4("capability") + """),
      event TEXT NOT NULL CHECK(""" + _txt("event") + """ AND event IN (""" + _words(_MCS4_COUNT_EVENTS) + """)),
      n INTEGER NOT NULL CHECK(typeof(n)='integer' AND n >= 0),
      PRIMARY KEY(capability, event));
    """ + ";\n".join(_TRIGGERS_23.values()) + """;
    -- No reference column of a Wave 4 table may name an imagined record or an artifact (as schema._NO_IMAGINED).
    """ + ";\n".join(_no_imagined_triggers(_NO_IMAGINED_MCS_23).values()) + ";\n"
    + ";\n".join(_no_artifact_triggers(_NO_IMAGINED_MCS_23).values()) + ";\n",
    # ---- version 24 (MCS Wave 4, lane 4-C1: who wrote a profile revision, the owner's reject reasons, no_candidate) --
    """
    -- mcs_profiles.by: owner, sentinel or lifecycle, required of every new revision (mcs_profiles_by_given). The
    -- revisions written before this version read as 'owner' (the writers did not record it: 'owner' errs against
    -- M1); the append-only trigger is set aside for that one update, inside this migration's transaction.
    ALTER TABLE mcs_profiles ADD COLUMN by TEXT CHECK(by IS NULL OR (""" + _txt("by") + """
      AND by IN (""" + _words(_MCS5_PROFILE_BY) + """)));
    DROP TRIGGER IF EXISTS mcs_profiles_append_only;
    UPDATE mcs_profiles SET by = 'owner' WHERE by IS NULL;
    """ + _TRIGGERS_23["mcs_profiles_append_only"] + ";\n" + ";\n".join(_TRIGGERS_24.values()) + ";\n",
    # ---- version 25 (MCS Wave 4, lane 4-C fixes: a proposal's basis says whether the last pass was clear; held holds)
    """
    -- mcs_proposals.basis may hold `paused` (0 or 1) in every state but `ended`; an approved proposal may expire; a
    -- deficiency may close `rolled_back`; mcs_profiles is built again so that `by` may be `integrity` (its rows
    -- copied with their rowids, in this migration's transaction, before its triggers exist again). DROP and CREATE
    -- IF NOT EXISTS throughout, so the statements can run again on a file that has them.
    """ + ";\n".join(_TRIGGERS_25.values()) + ";\n" + _INDEX_25 + ";\n" + _REBUILD_25,
    # ---- version 26 (MCS Wave 4, Correction 48 rulings Q1 and Q10: a decided outcome waits in the basis; applied) ---
    """
    -- mcs_proposals.basis may hold `due` and `due_f` while experimenting (mcs_proposals_due_kept keeps them); a
    -- deficiency may close `applied` at its proposal's apply (mcs_deficiencies_closed_applied); no REPLACE over a
    -- rowid on any MCS table; no key twice and no -0 in a prediction's JSON. Triggers only, DROP and CREATE IF NOT
    -- EXISTS, so the statements can run again on a file that has them; no row is read or written.
    """ + ";\n".join(_TRIGGERS_26.values()) + ";\n",
    # ---- version 27 (Sleep, S1-B: the cycle, its steps, the agenda, the daily snapshots; spec section 4) ----------
    """
    -- sleep/cycle.py writes cycles and steps, sleep/agenda.py the agenda, sleep/snapshot.py the snapshots; the
    -- owner's commands (sleep/cli.py, the console) write only a cycle's request columns. Instants are seconds since
    -- the epoch (REAL); JSON columns hold one object. The lease is the web_tasks pattern: `holder` (host digest, pid
    -- and process start; '' when none) with `lease_until`, and every write of a slice is fenced on `holder`. Empty
    -- until sleep is turned on. IF NOT EXISTS throughout, as version 17.
    -- References (SLEEP_REF_TABLES, SLEEP_REF_ID): inside these JSON values a reference is a WHOLE string
    -- "<kind>:<id>" of one of the six kinds with an id of its table's shape, or an agenda id "sla_<32 hex>"; object keys
    -- are fixed words and never references; a bare id is never written (no forget could recognise it). The writers
    -- check every value with one helper (sleep/refs.py); governance.purge_sleep removes every string or key that
    -- contains a reference to something no longer held. Nothing names an imagined record or an artifact (the CHECKs).
    -- A row is written once: an INSERT (or UPDATE) OR REPLACE is refused, so its implicit delete cannot take the open
    -- cycle, a window's row, a fixed budget or a step ledger with it (*_never_replaced, *_never_renamed).
    -- Times only move forward on a row (closed_at >= opened_at, request_at >= opened_at, finished_at >= started_at):
    -- a writer whose clock stepped back writes max(now, the earlier time).
    -- A window that passed with no cycle (state `missed`) is one row: opened_at = closed_at = the instant it was
    -- recorded, close_reason `missed` (and no other row has it), phase '', holder '', report '{}', intensity and budget
    -- what the setting would have given; it never counts as a cycle that ran.
    CREATE TABLE IF NOT EXISTS sleep_cycles(
      id TEXT PRIMARY KEY CHECK(""" + _id4("id", "slc_") + """),
      opened_at REAL NOT NULL CHECK(""" + _instant("opened_at") + """),
      window_start REAL NOT NULL CHECK(""" + _instant("window_start") + """),
      window_end REAL NOT NULL CHECK(""" + _instant("window_end") + """ AND window_end > window_start),
      trigger TEXT NOT NULL CHECK(trigger IN ('schedule','manual')),
      state TEXT NOT NULL CHECK(state IN (""" + _words(_SLEEP_STATES) + """)),
      phase TEXT NOT NULL DEFAULT '' CHECK(""" + _sleep_word("phase", empty=True) + """),
      request TEXT NOT NULL DEFAULT '' CHECK(request IN ('','pause','resume','wake','cancel')),
      request_by TEXT NOT NULL DEFAULT '' CHECK(request_by = '' OR (""" + _txt("request_by") + """
        AND length(request_by) BETWEEN 1 AND 64 AND request_by NOT GLOB '*[^a-z0-9_.:-]*')),
      request_at REAL CHECK(""" + _instant("request_at", null=True) + """),
      intensity TEXT NOT NULL CHECK(intensity IN ('light','standard','deep')),
      budget TEXT NOT NULL CHECK(""" + _object("budget", _SLEEP_JSON_SMALL) + """),
      spent TEXT NOT NULL DEFAULT '{}' CHECK(""" + _object("spent", _SLEEP_JSON_SMALL) + """),
      holder TEXT NOT NULL DEFAULT '' CHECK(""" + _txt("holder") + """ AND length(holder) <= 200),
      lease_until REAL CHECK(""" + _instant("lease_until", null=True) + """),
      closed_at REAL CHECK(""" + _instant("closed_at", null=True) + """),
      close_reason TEXT NOT NULL DEFAULT '' CHECK(""" + _sleep_word("close_reason", empty=True) + """),
      report TEXT NOT NULL DEFAULT '{}' CHECK(""" + _object("report", _SLEEP_JSON_MAX, refs=True) + """),
      CHECK((request = '') = (request_by = '') AND (request = '') = (request_at IS NULL)),
      CHECK((holder = '') = (lease_until IS NULL)),
      CHECK((state IN (""" + _SLEEP_OPEN + """)) = (closed_at IS NULL)),
      CHECK((closed_at IS NULL) = (close_reason = '')),
      CHECK(closed_at IS NULL OR holder = ''),                      -- a closed cycle holds nothing
      CHECK(closed_at IS NULL OR closed_at >= opened_at),
      CHECK(request_at IS NULL OR request_at >= opened_at),
      CHECK((state = 'missed') = (close_reason = 'missed')),
      CHECK(state != 'missed' OR (phase = '' AND holder = '' AND report = '{}')));
    -- At most one open cycle, and at most one row per scheduled window (a cycle that ran there or its `missed` row).
    CREATE UNIQUE INDEX IF NOT EXISTS sleep_cycles_one_open ON sleep_cycles((1))
      WHERE state IN (""" + _SLEEP_OPEN + """);
    CREATE UNIQUE INDEX IF NOT EXISTS sleep_cycles_one_per_window ON sleep_cycles(window_start)
      WHERE trigger = 'schedule';
    CREATE INDEX IF NOT EXISTS sleep_cycles_opened ON sleep_cycles(opened_at);
    CREATE TRIGGER IF NOT EXISTS sleep_cycles_budget_fixed BEFORE UPDATE OF budget ON sleep_cycles
      WHEN NEW.budget IS NOT OLD.budget
      BEGIN SELECT RAISE(ABORT,'a sleep cycle''s budget is fixed when it opens'); END;""" + _SLEEP_CYCLES_NEVER_REPLACED + """
    -- The step ledger: one row per step of a phase of a cycle; `started` until the step ends.
    CREATE TABLE IF NOT EXISTS sleep_steps(
      cycle_id TEXT NOT NULL REFERENCES sleep_cycles(id) ON DELETE CASCADE,
      phase TEXT NOT NULL CHECK(""" + _sleep_word("phase") + """),
      step TEXT NOT NULL CHECK(""" + _sleep_word("step") + """),
      state TEXT NOT NULL CHECK(state IN ('started','done','skipped','refused','failed')),
      reason TEXT NOT NULL DEFAULT '' CHECK(""" + _sleep_word("reason", empty=True) + """),
      tries INTEGER NOT NULL DEFAULT 0 CHECK(typeof(tries) = 'integer' AND tries >= 0),
      started_at REAL NOT NULL CHECK(""" + _instant("started_at") + """),
      finished_at REAL CHECK(""" + _instant("finished_at", null=True) + """),
      result TEXT NOT NULL DEFAULT '{}' CHECK(""" + _object("result", _SLEEP_JSON_SMALL, refs=True) + """),
      CHECK((state = 'started') = (finished_at IS NULL)),
      CHECK(finished_at IS NULL OR finished_at >= started_at),
      PRIMARY KEY(cycle_id, phase, step));
    """ + _sleep_never_replaced("sleep_steps", ("cycle_id", "phase", "step"), "a sleep step") + """
    -- The research agenda: what was asked, what came of it, what it led to. No question text: it is rebuilt from
    -- `ref`. `task_id` links the research task (web_tasks.id) a submission made: the stop check reads it by index.
""" + _sleep_agenda(_sleep_ref("ref")) + """
    -- One dated copy a day of numbers, counts and ids the existing builders returned (ADR-084: not a second builder).
    -- A day's row is inserted once; it stays open to UPDATE (the scrub rewrites `record`, and a later close the same
    -- day may refresh it), never to a change of its day.
    CREATE TABLE IF NOT EXISTS sleep_snapshots(
      day TEXT PRIMARY KEY CHECK(""" + _txt("day") + """ AND day GLOB '[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9]'
        AND date(day) IS day),
      cycle_id TEXT NOT NULL CHECK(""" + _id4("cycle_id", "slc_") + """),
      created_at REAL NOT NULL CHECK(""" + _instant("created_at") + """),
      record TEXT NOT NULL CHECK(""" + _object("record", _SLEEP_JSON_MAX, refs=True) + """));
    """ + _sleep_never_replaced("sleep_snapshots", ("day",), "the sleep snapshot of a day") + """
    """,
    # ---- version 28 (RECURSIVE, R2-A: the learning cycle's record; the ledger's harness owner) ---------------------
    _MIGRATION_28,
    # ---- version 29 (NERVOUS W1, SPEC 4.2: grants, usage, references) ---------------------------------------------
    _MIGRATION_NERVOUS_W1,
    # ---- version 30 (NERVOUS W2, SPEC 4.3: the action task, episodes, steps, percept summaries, routes) ----------
    _MIGRATION_NERVOUS_W2,
    # ---- version 31 (NERVOUS W3, SPEC 4.4: skills, trials, policies) ----------------------------------------------
    _MIGRATION_NERVOUS_W3,
    # ---- version 32 (NERVOUS W5, SPEC 4.5: devices, delegated requests, nonces) ----------------------------------
    _MIGRATION_NERVOUS_W5,
    # ---- version 33 (NERVOUS S2b, ruling R-14: the name the owner gives a device at approval) ------------------
    _MIGRATION_33,
    # ---- version 34 (V1 K1: what a finished task used and produced) ------------------------------------------------
    _MIGRATION_34,
    # ---- version 35 (V1 K6: knowledge and hypothesis ids are never given again) -------------------------------------
    _MIGRATION_35,
    # ---- version 36 (V1 K3, K4, K7: projects; the active project and last subject per surface; triage) -----------
    _MIGRATION_36,
    # ---- version 37 (the owner's standing choices about approvals) ---------------------------------------------
    _MIGRATION_37,
    # ---- version 38 (PREDICTIVE core: foresight's decisions, references, associations, versions, corrections) -----
    _MIGRATION_38,
    # ---- version 39 (RELATIONAL: conversation, and what was learned about talking with each person) ------------------
    _MIGRATION_39,
    # ---- version 40 (Day 1 package 2: what the person told about themselves) ---------------------------------------
    _MIGRATION_40,
    # ---- version 41 (Day 1 package 5: a grant made or removed on the console's Allowed places page) ----------------
    _MIGRATION_41,
    # ---- version 42 (CONTINUAL: a skill may be quarantined; growth, Rest, trial days and skill reviews) ------------
    _MIGRATION_42,
]

SCHEMA_VERSION = len(MIGRATIONS)


def has_consolidated(db):
    """Whether this file has the evidence_consolidated table (schema 14). Every file opened through store has; a
    connection that has not migrated (ensure_tables in beliefs.py serves those) does not."""
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='evidence_consolidated'"
                      ).fetchone() is not None


# Version 14 was amended while it was unreleased: the first build of it made evidence_consolidated with two other
# indexes. A file that reached version 14 under that build is never migrated again, so every open makes sure the
# current indexes exist and the superseded ones are gone (ensure_indexes). The statements are those of migration 14.
_INDEXES_14 = {
    "evidence_consolidated_epoch": "CREATE INDEX IF NOT EXISTS evidence_consolidated_epoch "
                                   "ON evidence_consolidated(epoch, seq)",
    "evidence_consolidated_tally": "CREATE INDEX IF NOT EXISTS evidence_consolidated_tally "
                                   "ON evidence_consolidated(epoch, channel, root, value, seq)",
    "evidence_consolidated_copies": "CREATE INDEX IF NOT EXISTS evidence_consolidated_copies "
                                    "ON evidence_consolidated(epoch, channel, root, sample_id, seq, value) "
                                    "WHERE sample_id IS NOT NULL",
    "evidence_consolidated_root": "CREATE INDEX IF NOT EXISTS evidence_consolidated_root "
                                  "ON evidence_consolidated(root, channel)",
    "tombstones_epoch_seq": "CREATE INDEX IF NOT EXISTS tombstones_epoch_seq ON tombstones(epoch, seq)",
}
_SUPERSEDED_14 = ("evidence_consolidated_sample", "tombstones_seq")


def _as_stored(sql):
    """A trigger statement as sqlite_master keeps it (IF NOT EXISTS dropped), white space collapsed."""
    return " ".join((sql or "").replace("IF NOT EXISTS ", "").split())


def _repairs(db):
    """What ensure_triggers would change: (wanted triggers, stale names, retired names, observed column present,
    tombstone age index missing)."""
    present = {name: (kind, _as_stored(sql)) for kind, name, sql in db.execute(
        "SELECT type, name, sql FROM sqlite_master WHERE type IN ('trigger','index','table')")}
    wanted = dict(_TRIGGERS_15)
    observed = True
    if "imagined_refs" in present:
        wanted |= _TRIGGERS_17
        observed = any(c[1] == "observed" for c in db.execute("PRAGMA table_info(imagined_refs)"))
    if "improvement_ledger" in present:
        wanted |= _TRIGGERS_18
    stale = [name for name, sql in wanted.items() if present.get(name) != ("trigger", _as_stored(sql))]
    retired = [name for name in _RETIRED_17 if name in present]
    index = "imagined_refs" in present and "imagined_forgotten_age" not in present
    return wanted, stale, retired, observed, index


def ensure_triggers(db):
    """Bring the triggers of the migrations amended while unreleased to their current statements: the graph
    triggers of version 15 (_TRIGGERS_15), the improvement ledger's delete trigger of version 18 (_TRIGGERS_18), and
    the imagined store's of version 17 (_TRIGGERS_17, with
    imagined_refs.observed and the tombstones' age index, and without the reference triggers the current build retired,
    _RETIRED_17), for a file of either earlier build of 17. The same one-time repair removes, with a tombstone each,
    every record observed under the first build of 17 (its outcomes kept text and evidence that no forget reached) and
    any other outcome today's imagined.observe() could not have written (_OUTCOME_UNSUPPORTED). Returns the names
    changed ([] for a file that has them, which is every file but one migrated by an earlier build of 15 or 17: two
    catalogue reads and no write). The catalogue is read again once the write lock is held, so a second process
    opening the same file meanwhile repairs only what is still missing. A file this connection cannot write keeps its
    triggers until a writable open."""
    _, stale, retired, observed, index = _repairs(db)
    if not stale and not retired and observed and not index:
        return []
    control = db.autocommit
    db.autocommit = True
    try:
        try:
            db.execute("BEGIN IMMEDIATE")
        except sqlite3.OperationalError as error:
            if "readonly" in str(error) or "read-only" in str(error):
                return []
            raise
        try:
            wanted, stale, retired, observed, index = _repairs(db)   # another process may have repaired it meanwhile
            if not observed:
                db.execute("ALTER TABLE imagined_refs ADD COLUMN observed INTEGER NOT NULL DEFAULT 0 "
                           "CHECK(observed IN (0,1))")
            if index:
                db.execute(_INDEX_17)
            for name in retired:
                db.execute(f"DROP TRIGGER IF EXISTS {name}")
            for name in stale:
                db.execute(f"DROP TRIGGER IF EXISTS {name}")
                db.execute(wanted[name])
            if "imagined_never_rewritten" in wanted and ([n for n in stale if n in _TRIGGERS_17] or retired
                                                        or not observed or index):
                _purge_unsupported_outcomes(db, "outcome IS NOT NULL" if not observed else _OUTCOME_UNSUPPORTED)
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
    finally:
        db.autocommit = control
    return stale + retired + ([] if observed else ["imagined_refs.observed"]) + (["imagined_forgotten_age"] if index
                                                                                 else [])


def _purge_unsupported_outcomes(db, where):
    """Remove the observed records matching `where` and what derives from them, a tombstone each (a restore removes
    them from an older copy too) and one deletion_log row when any went. Inside ensure_triggers' transaction."""
    import time
    from . import imagined
    now = time.time()
    ids, earliest = imagined._remove(db, where, (), "purged", now)
    if ids:
        imagined._log(db, "observed under an earlier build", len(ids) + imagined.purge_orphans(db, now),
                      imagined._stale_checkpoints(db, earliest), now)


def ensure_indexes(db):
    """Bring the indexes of a version-14 file to their current set; returns the names created or dropped ([] for a
    file that has them, which is every file but one migrated by the first build of version 14: one catalogue read
    and no write)."""
    names = (*_INDEXES_14, *_SUPERSEDED_14)
    present = {name for (name,) in db.execute(
        f"SELECT name FROM sqlite_master WHERE type='index' AND name IN ({','.join('?' * len(names))})", names)}
    missing = [name for name in _INDEXES_14 if name not in present]
    stale = [name for name in _SUPERSEDED_14 if name in present]
    if not missing and not stale:
        return []
    control = db.autocommit
    db.autocommit = True
    try:
        db.execute("BEGIN IMMEDIATE")
        try:
            for name in missing:
                db.execute(_INDEXES_14[name])
            for name in stale:
                db.execute(f"DROP INDEX IF EXISTS {name}")
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
    finally:
        db.autocommit = control
    return missing + stale


def migrate(db, until=None):
    """Apply pending migrations, each in its own transaction. Refuse a newer schema.

    The version is read again after BEGIN IMMEDIATE takes the write lock, so a second process opening the file
    while another upgrades it waits and then applies only what is still missing (it used to re-run a migration and
    fail). A failing migration is rolled back; the connection is never left inside a transaction.

    until: stop at that version (store.open_existing brings a file to MCS_FIRST_VERSION - 1 first, to take the
    checkpoint of ARCHITECTURE 14 before the first MCS migration). Returns the version the file is at.
    """
    from .errors import Conflict

    def refuse_newer(version):
        if version > SCHEMA_VERSION:
            raise Conflict(f"Instance schema {version} is newer than this software ({SCHEMA_VERSION}): later "
                           "software has opened this file and this software cannot read it; use the later software, "
                           "or put back your own copy of the file from before that upgrade "
                           "(docs/operations/MIGRATIONS.md, section 2, Rollback)")

    target = SCHEMA_VERSION if until is None else min(until, SCHEMA_VERSION)
    current = db.execute("PRAGMA user_version").fetchone()[0]
    refuse_newer(current)
    if current >= target and current < SCHEMA_VERSION:
        return current
    if current == SCHEMA_VERSION:
        ensure_indexes(db)                   # nothing to do but for a file of the first version-14 build
        ensure_triggers(db)                  # nothing to do but for a file of a first version-15, -17 or -18 build
        return SCHEMA_VERSION                # an up-to-date file is opened without taking the write lock
    control = db.autocommit
    db.autocommit = True                     # so executescript does not commit the transaction holding the lock
    try:
        while True:
            db.execute("BEGIN IMMEDIATE")
            try:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                refuse_newer(version)
                if version >= target and version < SCHEMA_VERSION:
                    db.execute("COMMIT")
                    return version
                if version == SCHEMA_VERSION:
                    db.execute("COMMIT")
                    ensure_indexes(db)       # in case the process that upgraded meanwhile was a first build of 14
                    ensure_triggers(db)      # ... or of 15 or 17
                    return SCHEMA_VERSION
                db.executescript(MIGRATIONS[version] + f";PRAGMA user_version={version + 1};")
                db.execute("COMMIT")
            except BaseException:
                if db.in_transaction:
                    db.execute("ROLLBACK")
                raise
    finally:
        db.autocommit = control
