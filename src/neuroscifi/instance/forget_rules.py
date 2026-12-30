"""What a forget does to every table (MCS ruling R7): one rule per table of every SQLite file the product owns.

The individual's own file (schema.MIGRATIONS: the core, the Web Cortex, voice, research nodes, the imagined store, the
artifact index, MCS, sleep and learning all live there) and each file kept beside it (the artifact bytes, the public web cache, the Pocket
pairing file, the model-call ledger) are listed in RULES, one entry per table. FILES lists the files the product
writes that are not SQLite and can carry the owner's text (logs, archives, exports, set-aside copies), one rule each. Each entry has exactly one kind (KINDS)
and carries its evidence: the functions that do it (`by`, "module:qualname"), the functions that do the same in a
restored or rewritten copy (`replay`: checkpoints._replay and what it calls), and the tests that pin it (`test`, pytest
node ids). Everything said here was read from the code, not from a design text.

SETTINGS says, for every row of the individual's `meta`, whether a restore or rewrite carries the live file's row
into the copy, keeps the archive's, or removes it from the copy.

GAPS lists, in one place, everything a forget leaves behind today that it should not: each is a decision for the
owner, none of it is fixed here. A table whose kind is "gap" is uncovered as a whole; a table of another kind may still
be named by a gap for part of what it holds.

tests/instance/test_forget_rules.py fails when a table of a freshly created individual or of a sidecar has no rule
(a migration that adds a table without deciding what a forget does to it fails by name), when a rule names a table,
a function or a test that does not exist, when the gaps differ from the list on record, and when
docs/mcs/FORGET_RULES.md differs from document(). It also checks that the kinds that claim a removal or a scrub
leave nothing of a forgotten partner or research task, live and in a restored copy. Regenerate the doc with
`python -m neuroscifi.instance.forget_rules > docs/mcs/FORGET_RULES.md`.

Nothing here runs at a forget: the module is a record and its checks. It changes no behaviour.
"""
from __future__ import annotations

from dataclasses import dataclass
import importlib

KINDS = {
    "cascade": "deleted by the forget named in `by`, inside its transaction, and from a restored copy by `replay`",
    "scrub": "kept; the columns named are rewritten or cleared so that what was forgotten is no longer in them",
    "orphan": "removed by an orphan purge once anything a row was derived from or refers to is gone",
    "expires": "leaves on its own after a bounded lifetime; a forget does not need to reach it",
    "tombstone": "the payload-free record of a forget or a revocation (a digest, an id, a reason, a time), kept so "
                 "that what was removed is never accepted again and a restore removes it from an older archive",
    "numbers": "survives a forget on purpose: numbers and fixed words only, nothing of what was forgotten",
    "audit": "permanent by design: ids, digests, numbers and fixed words only",
    "owner_copy": "a copy the owner asked for, written where the owner chose: the owner's own file, which no forget "
                  "reaches",
    "config": "the owner's settings and the birth record: the owner changes them, a forget does not",
    "unrelated": "holds nothing personal and nothing derived from what a forget removes",
    "gap": "NOT covered today: a forget leaves something of what was forgotten here (see the gaps)",
}
# The kinds that claim a forget removes something: a restore of an archive taken before the forget must remove it
# from the copy too (each such rule of the individual's file names its replay).
REMOVING = ("cascade", "scrub", "orphan")


@dataclass(frozen=True)
class Rule:
    kind: str
    why: str
    by: tuple = ()          # "module:qualname" of what does it in the live file
    replay: tuple = ()      # ... and in a restored or rewritten copy
    test: tuple = ()        # pytest node ids that pin it
    columns: tuple = ()     # kind "scrub": the columns rewritten or cleared


@dataclass(frozen=True)
class Gap:
    tables: tuple           # (database, table) pairs
    survives: str
    consequence: str
    fix: str
    size: str
    by: tuple = ()          # "module:qualname" of the code the gap's text describes


DATABASES = {
    "individual": "The individual's own file `<name>.sqlite` (schema.MIGRATIONS: core, Web Cortex, voice, research "
                  "nodes, imagined store, artifact index, MCS, sleep, learning, foresight, conversation, growth, Rest). In every "
                  "checkpoint archive; a restore or "
                  "rewrite replays "
                  "the live file's forgets into the copy (checkpoints._replay).",
    "artifacts": "The artifact store `<stem>.artifacts.sqlite` (artifacts/store.py): bytes, text layers and "
                 "specifications of what the index in the individual names. Since v1 a checkpoint archive holds what "
                 "its index names (store.archive_into; an archive rewrite drops what a forget removed, "
                 "replay_archived); a restore gives the copy its own store holding only what the copy's index still "
                 "names (after_restore), from the archive, else from the live store.",
    "webcache": "The public web cache `<stem>.webcache.sqlite` (webcortex/cache.py): page bodies, HTTP validators and "
                "robots.txt keyed by URL and hash, no objective or query. Never in an archive.",
    "pocket": "The Pocket pairing file `<stem>.pocket.sqlite` (pocket/server.py): paired devices and what they keep "
              "for a day or a week. Its own erase and expiry; `nsf forget` does not reach it. It holds no evidence, "
              "knowledge or research text of the individual, but two tables keep research task ids for a bounded "
              "time: `outbox_requests` (eight days) and `push_seen` (two days), so a forgotten task's id stays there "
              "until they expire. Never in an archive.",
    "inference": "The model-call ledger `<stem>.inference.sqlite` (inference/ledger.py): one row per model call, no "
                 "prompt or answer text. Never in an archive.",
    "embodiment": "On a device that embodies a home's agent (NERVOUS W5), `<stem>.embodiment.sqlite` beside the "
                  "device's own individual (nervous/mesh/store.py): its pinned home, its owner's allow-list, the "
                  "home-signed grant and skill copies, the ids of the requests it performed and the results it could "
                  "not deliver yet. Never in an archive; a forget at the home does not reach it (GAPS).",
}

_EVIDENCE_FORGETS = ("instance.governance:forget_evidence", "instance.governance:forget_epoch",
                     "instance.governance:forget_partner", "instance.governance:forget_camera",
                     "instance.governance:forget_consolidated", "instance.governance:sweep")
_ROOT_SCRUB = ("instance.governance:scrub_roots", "instance.governance:_forget_roots")
_ROOT_REPLAY = ("instance.checkpoints:_scrub_copy", "instance.checkpoints:_scrub_copy_scopes")
_WEB_CORE = ("instance.governance:_forget_research_core", "instance.governance:_forget_knowledge_core",
             "instance.governance:_forget_source_core")
_WEB_REPLAY = ("instance.governance:replay_web_forgets",)
_GAP_TEST = "tests/instance/test_forget_rules.py::test_the_gaps_are_exactly_these"
_ERASURE = "tests/instance/test_erasure.py::"
_CHECKPOINTS = "tests/instance/test_checkpoints.py::"
_GOVERNANCE = "tests/instance/test_governance.py::"
_CONSOLIDATION = "tests/instance/test_consolidation.py::"
_WEB = "tests/webcortex/test_instance_integration.py::"
_EVOLUTION = "tests/webcortex/test_evolution.py::"
_LANE_K = "tests/webcortex/test_knowledge_evolution.py::"
_IMAGINED = "tests/instance/test_imagined.py::"
_MCS_W4 = "tests/mcs/test_lineage_w4.py::"
_ARTIFACTS = "tests/artifacts/test_artifact_forget.py::"
_OWN_RULES = "tests/instance/test_forget_rules.py::"
_OWN_WEB = "tests/webcortex/test_forget_rules_web.py::"
_MCS_LINEAGE = "tests/mcs/test_lineage.py::"
_REACH = "tests/webcortex/test_forget_reach.py::"
_ROOT_REACH = (_OWN_RULES + "test_a_forgotten_partners_name_leaves_hypotheses_feedback_entities_predictions_monitors"
               "_and_voice")
_REPLAY_ORDER = _REACH + "test_a_restored_or_rewritten_copy_equals_the_live_file_whatever_the_order_of_the_forgets"
_CACHE_PATHS = _REACH + "test_every_forget_of_a_task_or_source_drops_its_pages_from_the_public_cache"
_TASK_IDS = _REACH + "test_a_forgotten_tasks_id_leaves_its_node_session_and_the_model_call_ledger"
_NAME_REACH = _REACH + "test_a_forgotten_partners_name_leaves_every_copy_the_product_made_live_and_restored"
_KEY_SPLIT = _REACH + "test_two_keys_that_differ_only_in_the_forgotten_name_stay_two_keys"
_CAP = _OWN_RULES + "test_every_scrubbed_column_with_a_length_check_is_capped"
_CAP_REPLAY = _REACH + "test_a_task_at_its_objectives_cap_forgets_a_short_name_live_and_restored"
_ENTITIES = _REACH + "test_a_forgotten_name_relabels_the_entities_that_contain_it_and_deletes_only_itself"
_AFTER_TASK = _REACH + "test_a_source_forgotten_after_the_task_holding_its_only_rows_leaves_no_mention"
_CLEANUP = _REACH + "test_a_clean_up_a_dead_process_left_is_finished_by_the_next_forget_or_the_sweep"
_RUN_CLEANUP = _REACH + "test_a_task_forgotten_while_it_runs_takes_its_later_pages_and_call_ids_with_it"
_LEDGER_WAL = _REACH + "test_a_reader_keeping_the_ledgers_wal_is_reported_and_the_sweep_finishes_it"
_CORRUPT = _REACH + "test_a_forget_deletes_a_damaged_copy_of_the_public_cache"
_FLAGS = "tests/webcortex/test_forget_claim_flags.py::"
_FLAG_REACH = _FLAGS + "test_a_forgotten_name_leaves_no_flag_source_record_observation_or_baseline_live_or_restored"
_FLAG_PROBES = _FLAGS + "test_the_reviewers_probes_find_the_name_in_no_flag_live_or_restored"
_FLAG_IDENTITY = _FLAGS + "test_a_sources_identity_and_the_derivation_stay_in_flags_and_records"
_FLAG_SCOPED = _FLAGS + "test_a_scoped_forget_applies_none_of_the_flag_rules"
_REGISTRY_WORD = _FLAGS + "test_a_registry_name_that_is_a_common_word_is_found_in_lowercase_only_in_registry_records"
_PARTIAL_KEY = _FLAGS + "test_a_key_that_kept_only_part_of_a_forgotten_name_loses_it_in_every_copy"
_KEPT_CREDIT = _FLAGS + "test_a_credit_naming_a_stored_sources_site_keeps_grouping_with_it"
_COMPOUND = _FLAGS + "test_a_compound_outlet_name_goes_from_a_credit_and_stays_in_an_attribution_lines_origin"
_MONITOR_AFTER = _FLAGS + ("test_a_monitor_after_the_forget_raises_no_finding_for_the_same_statements_and_still_raises"
                           "_a_real_change")
_MONITOR_BOUND = _FLAGS + "test_the_forgets_list_of_relabelled_keys_outlives_the_bound_and_names_no_other_key"
_MONITOR_SECOND = _FLAGS + "test_a_second_forget_moves_a_keys_entry_and_adds_its_own_label"
_REGISTRY_SHAPES = _FLAGS + "test_a_records_identifiers_go_in_any_case_and_its_prose_only_in_the_names_written_forms"
_REGISTRY_UNPARSED = _FLAGS + "test_a_registry_statement_in_no_templates_shape_is_matched_in_any_case"
_PROVIDER_LABEL = _FLAGS + "test_a_providers_label_is_not_a_partner_named_like_it"
_QUOTED = _FLAGS + "test_a_registry_statement_longer_than_a_quote_goes_from_its_quoted_copies"
_OWN_TEXT = _FLAGS + "test_a_records_own_text_loses_its_packages_spelling_and_another_records_keeps_the_word"
_TITLE_ID = _FLAGS + "test_an_academic_records_title_id_loses_the_name_its_title_writes_and_keeps_the_word"
_SEVERAL = _FLAGS + "test_a_key_holding_several_names_forgotten_one_after_another_still_meets_its_statement"
_TITLE_SEVERAL = _FLAGS + "test_an_academic_title_id_holding_several_names_loses_each_forgotten_one_after_another"
_TITLE_ASIS = _FLAGS + "test_an_academic_title_id_no_claims_title_gives_still_goes_through_the_prose_scrub"
_TITLE_ALIGNED = _FLAGS + "test_an_academic_title_id_is_lined_up_with_its_title_word_by_word"
_TITLE_SHARED = _FLAGS + "test_two_papers_whose_titles_share_their_first_200_characters_lose_the_name_either_writes"
_MIXED_CASE = _FLAGS + "test_a_mixed_case_packages_source_is_found_by_the_spelling_its_statement_relabelled"
_FREE_LABEL = _FLAGS + "test_a_label_from_a_records_free_text_may_be_the_name_and_is_matched_in_any_case"
_EVERY_SLOT = _FLAGS + "test_a_release_title_in_its_template_is_an_identifier_only_where_every_slot_is_one"
_SEARCH_LOG = _REACH + "test_every_forget_that_a_query_could_reflect_empties_the_search_daemons_log"
_VOICE_REACH = "tests/voice/test_forget_transcript_reach.py::"
_VOICE_SOURCES = _VOICE_REACH + "test_a_forgotten_source_and_name_leave_the_research_reply_in_the_transcript"
_VOICE_TASK = _VOICE_REACH + "test_forgetting_research_by_voice_takes_its_question_and_replies_and_keeps_the_rest"
_VOICE_CONFIRMED = _VOICE_REACH + "test_a_question_sent_after_its_private_data_was_confirmed_goes_with_its_research"
_SETUP_RESTORE = "tests/test_setup_files.py::"
_METRICS = _REACH + "test_a_forget_rebuilds_the_metrics_snapshots_that_counted_its_research"
_METRICS_KEPT = _REACH + "test_an_individual_that_never_forgot_research_keeps_its_metrics_snapshots_as_they_are"
_ANSWERS = ("tests/instance/test_scope_learning.py::"
            "test_an_answer_about_a_forgotten_epoch_stops_counting_live_and_in_a_restore")
_VOICE_SHORT = _VOICE_REACH + "test_forgetting_a_conversation_never_waits_long_on_a_busy_file"
_VOICE_OTHER = _VOICE_REACH + "test_forgetting_one_research_keeps_every_line_of_other_research"
_VOICE_SHARED = _VOICE_REACH + "test_a_question_two_tasks_share_goes_with_the_last_live_restored_and_rewritten"
_VOICE_BUTTON = _VOICE_REACH + "test_a_question_confirmed_with_the_button_goes_with_its_research"
_VOICE_LEGACY = _VOICE_REACH + "test_a_transcript_written_before_the_hub_linked_confirmations_still_loses_the_question"
_VOICE_TWO_REPLIES = _VOICE_REACH + "test_a_line_another_held_research_answers_too_stays_until_that_research_goes"
_METRICS_EDGE = _REACH + "test_a_snapshot_written_the_moment_its_research_was_created_is_rebuilt"
_DAMAGED_RECORD = _REACH + "test_a_damaged_clean_up_record_never_stops_a_forget_a_sweep_or_a_command"
_FAILING_CLEANUP = _REACH + "test_a_failing_clean_up_never_fails_the_forget_and_is_done_by_the_sweep"
_SHORT_WAIT = _REACH + "test_a_command_waits_only_briefly_on_a_busy_file_beside_the_individual"
_LEASE_WINDOW = _REACH + "test_a_task_forgotten_while_it_runs_keeps_the_ledger_to_clear_until_its_lease_ends"
_CACHED_NAME = _REACH + "test_a_forgotten_partners_name_takes_the_cached_pages_naming_it"
_ROOT_SIDECARS = _REACH + ("test_a_name_forgotten_with_its_epoch_its_events_or_by_expiry_leaves_the_search_log_and_"
                           "the_cache")
_DAMAGED_ROW = _REACH + "test_a_damaged_live_settings_row_is_carried_field_by_field_never_looser"
_EVERY_ROW = _REACH + "test_every_carried_row_damaged_any_way_gives_a_copy_never_looser"
_ROW_CLOSED = _REACH + "test_a_damaged_protection_closes_web_access_in_the_copy_as_it_does_live"
_ROW_COMMANDS = _REACH + "test_a_damaged_live_row_never_stops_a_forget_a_sweep_a_restore_or_a_command"
_ROW_FUZZ = _REACH + "test_damaged_fields_chosen_at_random_never_give_a_looser_copy"
_REPAIR_IDLE = _REACH + "test_a_sweep_with_nothing_owed_never_reads_the_transcripts"
_REPAIR_OWED = _REACH + "test_a_repair_owed_survives_a_stop_and_the_next_sweep_does_it"
_REPAIR_LINKS = _REACH + "test_a_linked_write_checks_only_its_own_links"
_AUTONOMY_REPAIRS = _REACH + "test_every_damage_research_on_its_own_names_is_repaired_by_the_command_it_names"
_AUTONOMY_PRICE = _REACH + "test_a_damaged_price_leaves_research_on_its_own_nothing_to_spend"
_RESTORED_WORDS = _REACH + "test_a_switch_a_restore_turned_off_is_said_in_plain_words"
_SETUP_UNREADABLE = _SETUP_RESTORE + "test_setup_leaves_a_live_settings_row_that_cannot_be_read_as_it_is"
_SETUP_MEMORY_UNREADABLE = _SETUP_RESTORE + "test_setup_leaves_memory_rows_that_cannot_be_read_as_they_are"
_SETUP_WHY_OFF = _SETUP_RESTORE + "test_every_step_says_why_web_access_is_off_when_a_damaged_setting_keeps_it_off"
_VOICE_CONV_MEMORY = _VOICE_REACH + "test_a_forgotten_conversation_is_not_served_from_the_hubs_memory"
_VOICE_CONV_SPEECH = _VOICE_REACH + "test_the_old_conversations_spoken_reply_is_not_served_after_its_forget"
_VOICE_CONV_WAITING = _VOICE_REACH + "test_a_poll_waiting_on_the_conversation_when_it_is_forgotten_is_moved_only"
_VOICE_TWO_FORGETS = _VOICE_REACH + "test_after_two_forgets_the_first_id_moves_to_the_current_session"
_VOICE_MOVES_DROPPED = _VOICE_REACH + "test_moves_are_dropped_when_the_session_they_lead_to_ends"
_REPAIR_MARK = _REACH + "test_a_repair_mark_that_only_looks_done_is_owed"
_SETUP_SWITCH_WALK = _SETUP_RESTORE + "test_a_switch_the_owner_turned_off_stays_off_through_a_damaged_row_and_its_repair"
_SETUP_MEMORY_NOTE = _SETUP_RESTORE + "test_setup_starts_its_own_damaged_memory_note_again"
_SETUP_RESTORE_WORDS = _SETUP_RESTORE + "test_the_restore_sentence_names_the_command_that_turns_each_switch_on"
_SETUP_DAMAGED = _SETUP_RESTORE + "test_setup_on_a_copy_of_a_damaged_live_row_keeps_off_what_the_owner_turned_off"
_ARCHIVE_NO_RECORD = _REACH + "test_an_archive_written_while_a_clean_up_is_pending_holds_no_record"
_LEASE_CAP = _REACH + "test_a_clean_up_record_beyond_the_lease_is_capped"
_SETTLE_RACE = _REACH + "test_a_forget_between_a_clean_ups_read_and_settle_keeps_its_flags"
_VOICE_ASKS = _VOICE_REACH + "test_an_earlier_ask_that_started_no_task_goes_with_the_research"
_VOICE_ASKS_HELD = _VOICE_REACH + "test_an_earlier_ask_stays_while_an_earlier_task_with_its_question_is_held"
_VOICE_CLARIFY = _VOICE_REACH + "test_a_clarification_quoting_the_question_goes_with_its_research"
_VOICE_REST = _VOICE_REACH + "test_the_rest_of_an_interrupted_reply_goes_with_its_research"
_VOICE_LEARNED = _VOICE_REACH + "test_what_was_learned_loses_the_forgotten_knowledge"
_VOICE_LIVE = _VOICE_REACH + "test_a_live_conversation_drops_what_a_forget_removed"
_VOICE_LIVE_ASKS = _VOICE_REACH + "test_a_live_conversation_drops_an_earlier_ask_of_forgotten_research"
_VOICE_CLARIFY_SHARED = _VOICE_REACH + "test_a_shared_question_keeps_a_clarification_without_its_link"
_VOICE_POLL_WAITS = _VOICE_REACH + "test_a_client_polling_after_a_prune_waits_instead_of_asking_again_at_once"
_VOICE_POLL_EVENT = _VOICE_REACH + "test_a_real_event_after_a_prune_still_arrives_at_once_and_closing_wakes_the_wait"
_VOICE_CURSOR = _VOICE_REACH + "test_the_voice_clients_cursor_follows_the_servers_count"
_VOICE_RACE = _VOICE_REACH + "test_a_forget_during_an_answers_delivery_leaves_nothing_of_it"
_VOICE_RACE_LEARNED = _VOICE_REACH + "test_a_list_of_what_was_learned_written_after_a_knowledge_forget_leaves_its_line_out"
_VOICE_REPAIR = _VOICE_REACH + "test_a_transcript_line_of_forgotten_research_is_repaired_by_the_next_sweep_and_in_a_restore"
_VOICE_ASKS_LEGACY = _VOICE_REACH + "test_an_earlier_ask_written_before_the_link_goes_by_its_question"
_VOICE_NO_DANGLING = _VOICE_REACH + "test_no_reply_names_a_prompt_that_does_not_exist"
_VOICE_LINK_KEPT = _VOICE_REACH + "test_a_kept_reply_loses_its_link_to_a_prompt_a_later_forget_removed"
_ROW_REMOVED = _REACH + "test_a_settings_row_the_live_file_does_not_hold_leaves_the_copy"
_NO_RECORD_IN_COPY = _REACH + "test_a_restored_or_rewritten_copy_holds_no_pending_clean_up"
_SLEEP = "tests/sleep/test_sleep_schema.py::"
_SLEEP2 = "tests/sleep/test_sleep_review2.py::"
_SLEEP_REPLAY = ("instance.governance:_premise_cascade", *_WEB_REPLAY)
_LEARN = "tests/learning/test_learning_forget.py::"
_LEARN_SCHEMA = "tests/learning/test_learning_schema.py::"
_LEARN_REPLAY = ("instance.checkpoints:_replay", "learning.record:replay")
_LEARN_NUMBERS = _LEARN_SCHEMA + "test_a_learning_record_holds_numbers_and_fixed_words_only"
_NERVOUS_SCHEMA = "tests/nervous/test_nervous_schema.py::"
_NERVOUS_FORGET = "tests/nervous/test_forget.py::"
_NERVOUS_SCHEMA_31 = "tests/nervous/test_nervous_schema_31.py::"
_NERVOUS_SCHEMA_32 = "tests/nervous/test_nervous_schema_32.py::"
_FORESIGHT_STORE = "tests/foresight/test_foresight_store.py::"
_DIALOGUE = "tests/dialogue/test_storage.py::"
_DIALOGUE_LEARN = "tests/dialogue/test_dialogue_consolidate.py::"
_DIALOGUE_SURFACES = "tests/dialogue/test_surfaces.py::"
_DIALOGUE_FACTS = "tests/dialogue/test_person_memory.py::"
_DIALOGUE_BY = ("dialogue.store:forget_turns", "dialogue.store:forget_learned", "dialogue.store:forget_naming",
                "pocket.server:forget_family", *_ROOT_SCRUB, "instance.governance:forget_voice_session")
_DIALOGUE_REPLAY = ("instance.checkpoints:_replay", "dialogue.store:carry", *_ROOT_REPLAY,
                    "instance.governance:replay_voice_forgets")
_FORGET_PLACE = ("tests/nervous/test_foresight_forget_place.py::"
                 "test_forget_place_deletes_decisions_corrections_and_associations_of_that_place_only")
_GROWTH_FORGET = "tests/growth/test_growth_forget.py::"
_GROWTH_RESTORE = "tests/growth/test_growth_restore.py::"
_REST_STORE = "tests/rest/test_rest_storage.py::"
_REST_FAMILY = _DIALOGUE_SURFACES + "test_a_removed_family_leaves_no_timing_either"
_NERVOUS_42 = "tests/nervous/test_nervous_schema_42.py::"
_GROWTH_BY = ("instance.governance:purge_growth", "growth.store:purge")
_GROWTH_REPLAY = ("instance.governance:_premise_cascade", "growth.store:carry", *_WEB_REPLAY)
_UNDONE = "tests/growth/test_restore_undone.py::"
_GROWTH_PROJECT = (_GROWTH_FORGET + "test_a_removed_project_takes_its_opportunities_steps_and_open_forecasts_and_leaves_"
                   "no_digest")
_GROWTH_BACK = _GROWTH_RESTORE + "test_nothing_forgotten_undone_or_spent_comes_back"
_PROJECT_BY = "instance.forgetting:_forget_project"
_PROJECT_REPLAY = (*_WEB_REPLAY, "webcortex.projects:replay")
_EVERY_FORGET = "tests/instance/test_restore_every_forget.py::"
_PROJECT_GONE = _EVERY_FORGET + "test_a_removed_projects_name_is_in_no_restored_copy_when_its_archives_could_not_be_replaced"
_WALK = _EVERY_FORGET + "test_nothing_any_forget_took_comes_back_whatever_the_archives_state"
_ENTITY_CASE = _REACH + "test_an_entity_holding_the_name_in_another_case_is_relabelled"

INDIVIDUAL = {
    # ---- core (migrations 1-5, 14-16) ----
    "meta": Rule(
        "config", "The settings rows, the birth record and the records of the file's own state (SETTINGS says which is "
        "which). A restore or rewrite gives the copy the settings the owner has now (owner decision 2026-11-30, "
        "\"Keep current settings\"): the instance settings the owner may change (CARRIED_SETTINGS, with who changed "
        "each last), and every other settings row as the live file holds it (CARRIED_ROWS: web, autonomy and its "
        "record, feeds, voice, models, memory) when it parses and validates as that setting, with who changed each "
        "web setting last. A damaged live row (review 5 H3) is carried field by field, never looser than the live "
        "instance reads (checkpoints.RowRule states for every field of every row what looser means: a switch on, a "
        "protection list shorter, a budget higher, a floor lower): its sound fields as they stand, a damaged one as "
        "the archive's value when that is sound and not looser, else its cautious value, a protection list (private "
        "terms, denied domains) as what can still be read of the live list with the archive's members, and a rule a "
        "damaged field closes (web access off) closed; a row that cannot be read at all has every switch off; the "
        "result names the setting and each damaged field in plain words. A damaged field's cautious value is what "
        "the live module's own reader uses (review 6 L-1), and a web switch setup turns on that the copy has off "
        "because of the damage ends its log of who changed it with a stated row of `restore:damaged-live-setting` "
        "naming the damaged fields, so `nsf setup` on the copy keeps it off and says why (review 6 M-1), in plain "
        "words wherever it is shown, naming each switch's own command (review 7 L3, review 8 L1). `nsf setup` never "
        "writes over a live settings row of the owner's that cannot be read and keeps web access off when it is the "
        "web settings (review 7 M3); its own note of the memory setup (semantic_setup), which no other command "
        "writes, it starts again and says so (review 8 B). A switch the owner turned off stays off through a damaged "
        "row and the repair setup prints, by the switch's log of who changed it (review 8 A). A damaged value of "
        "research on its "
        "own is read no looser than the build before read it (an infinite pause stays infinite, a damaged price "
        "leaves nothing to spend), and `nsf web status` names each with the command that repairs it (review 7 L1, "
        "M4). Every "
        "stored number is judged without converting it (store.sound_number: an integer too large for a float is "
        "damaged, never an error; review 6 M-2). The archive "
        "keeps its identity, records and counts. The row `forget_cleanup` records, inside a forget's transaction, "
        "what the files beside the individual still hold of it (public-cache URLs and domains as instance-salted "
        "digests, flags for the model-call ledger, the search log and, when a root forget could not read the cache, "
        "every cached page): the clean-up after the commit, the next forget of any kind and the regular sweep finish "
        "it and remove it (governance.schedule_cleanup, clear_sidecars). A damaged part of it is left out and named "
        "among the setting problems (governance.cleanup_problems), as is a value no decoder can read (review 5 L3); "
        "the clean-up never raises into a forget, a sweep or a request, removes from it only what it did while the "
        "record is still the one it read (each write changes its `written` mark: review 5 L6), and a ledger time "
        "later than one lease from now is read as that (review 5 L5). A new archive is written without it, and a "
        "restore or rewrite removes it from the copy (review 5 L4).",
        by=("instance.store:set_config", "instance.checkpoints:_live_settings", "instance.checkpoints:_carried_rows",
            "instance.checkpoints:_live_web_rows", "instance.governance:schedule_cleanup",
            "instance.governance:clear_sidecars", "instance.governance:cleanup_problems"),
        replay=("instance.checkpoints:_replay", "instance.checkpoints:_carry_rows", "instance.checkpoints:_sound_row",
                "instance.checkpoints:_merged_row", "instance.learning_gate:carry", "instance.checkpoints:RowRule", "instance.checkpoints:not_looser",
                "instance.checkpoints:_carried_feeds", "instance.checkpoints:_without_cleanup",
                "instance.governance:_settle_cleanup", "instance.checkpoints:_restored_off",
                "instance.store:sound_number", "webcortex.autonomy:read_policy"),
        test=(_CHECKPOINTS + "test_a_restore_carries_exactly_the_settings_the_owner_may_change",
              "tests/webcortex/test_background.py::test_a_restore_carries_the_owners_tick_admission_rule",
              _SETUP_RESTORE + "test_setup_on_a_file_restored_from_before_setup_keeps_off_what_the_owner_turned_off",
              _SETUP_RESTORE + "test_a_file_restored_from_after_setup_has_the_switches_the_owner_turned_off_off",
              "tests/instance/test_learning_gate_restore.py::"
              "test_a_learning_undone_after_the_archive_stays_undone_in_the_restored_copy",
              _OWN_RULES + "test_every_settings_row_is_carried_or_kept_by_a_stated_rule", _REPLAY_ORDER, _DAMAGED_ROW,
              _ROW_REMOVED, _NO_RECORD_IN_COPY, _DAMAGED_RECORD, _FAILING_CLEANUP, _EVERY_ROW, _SETUP_DAMAGED,
              _ARCHIVE_NO_RECORD, _LEASE_CAP, _SETTLE_RACE, _ROW_CLOSED, _ROW_COMMANDS, _ROW_FUZZ, _REPAIR_IDLE,
              _REPAIR_OWED, _AUTONOMY_REPAIRS, _AUTONOMY_PRICE, _RESTORED_WORDS, _SETUP_UNREADABLE,
              _SETUP_MEMORY_UNREADABLE, _SETUP_WHY_OFF, _SETUP_SWITCH_WALK, _SETUP_MEMORY_NOTE, _SETUP_RESTORE_WORDS,
              _REPAIR_MARK)),
    "counters": Rule(
        "numbers", "Counts under fixed names. The answer prior's epoch_answers_new / epoch_answers_continue count only "
        "answers still held (owner decision 2026-11-30, \"Stop counting them\"): each counted answer has its record "
        "`epoch_answer:<question id>` (0 new, 1 continue), and a forget of the epoch it was asked in or is about "
        "lowers its count by one and deletes the record (an answer given before the records existed is known by its "
        "\"continue there\" link only), live and in every replay. The others are lifetime counts that hold no "
        "content and are not lowered by a forget: state_version (the file's change number, which archives are "
        "compared by), evidence_written and `encoder_exposure:<channel>` (events ever written, per fixed channel "
        "word), repeat_views (duplicates ever refused), teacher_interventions (questions ever answered) and "
        "replay_updates (graph and recall updates ever made).",
        by=("instance.store:bump", "instance.executive:resolve", "instance.governance:_uncount_answers",
            "instance.governance:drop_epoch_rows"),
        replay=("instance.checkpoints:_replay", "instance.governance:drop_epoch_rows"),
        test=(_ANSWERS, _REPLAY_ORDER,
              "tests/instance/test_panel_dynamics.py::test_prior_counts_the_owners_epoch_answers")),
    "epochs": Rule(
        "scrub", "The row of a forgotten epoch stays: tombstones and the deletion log refer to it by name. The "
        "owner's free-text note is cleared.",
        columns=("note",), by=("instance.governance:drop_epoch_rows",), replay=("instance.checkpoints:_replay",),
        test=(_ERASURE + "test_forget_epoch_clears_the_owners_free_text_note_even_when_the_epoch_holds_nothing_else",
              _CHECKPOINTS + "test_restore_never_brings_back_any_row_of_an_epoch_forgotten_after_the_checkpoint")),
    "evidence": Rule(
        "cascade", "The evidence journal. Every forget of an event, epoch, partner, camera or reading, and the "
        "sweep's expiry, deletes the rows and tombstones each id.",
        by=("instance.governance:_remove", *_EVIDENCE_FORGETS), replay=("instance.checkpoints:_replay",),
        test=(_GOVERNANCE + "test_forget_leaves_only_a_tombstone", _CHECKPOINTS + "test_no_resurrection_after_restore",
              _OWN_RULES + "test_a_forgotten_partner_is_in_no_removing_table_live_or_restored")),
    "tombstones": Rule(
        "tombstone", "Id, seq, epoch, time and reason of each removed event; never its reading or root. "
        "evidence.observe refuses a tombstoned id; a restore deletes the event from the copy and, when the reason "
        "is no longer 'expired', its consolidated reading.",
        by=("instance.governance:_remove", "instance.governance:drop_consolidated"),
        replay=("instance.checkpoints:_replay",),
        test=(_GOVERNANCE + "test_forget_leaves_only_a_tombstone",
              _CONSOLIDATION + "test_a_second_generation_restore_keeps_the_learning_and_the_forgets")),
    "belief_revisions": Rule(
        "scrub", "Kept as the semantic history. A forgotten root becomes its label `<kind>:#<digest>`, a removed "
        "event's id becomes evidence:#forgotten; the rows of a forgotten epoch are deleted.",
        columns=("summary", "cause"),
        by=(*_ROOT_SCRUB, "instance.governance:_forget_causes", "instance.governance:drop_epoch_rows"),
        replay=(*_ROOT_REPLAY, "instance.checkpoints:_replay"),
        test=(_ERASURE + "test_forget_partner_scrubs_beliefs_questions_and_decisions",
              _CHECKPOINTS + "test_restore_rewrites_revision_causes_naming_an_event_forgotten_after_the_checkpoint")),
    "pending": Rule(
        "scrub", "Questions to the owner. A forgotten root is replaced by its label; a question about forgotten web "
        "memory is closed and its text becomes #forgotten; a quoted forgotten claim becomes «#forgotten»; the "
        "questions of a forgotten epoch are deleted.",
        columns=("scope", "question", "resolution"),
        by=(*_ROOT_SCRUB, "instance.governance:drop_epoch_rows", "instance.governance:_forget_pending",
            "instance.governance:_forget_task_questions", "instance.governance:_forget_quoted"),
        replay=(*_ROOT_REPLAY, "instance.checkpoints:_replay", *_WEB_REPLAY),
        test=(_ERASURE + "test_forget_partner_scrubs_beliefs_questions_and_decisions",
              _WEB + "test_restore_never_resurrects_forgotten_research")),
    "decisions": Rule(
        "scrub", "The executive's decision audit. A forgotten root is replaced by its label; the decisions of a "
        "forgotten epoch are deleted.",
        columns=("scope", "reason"), by=(*_ROOT_SCRUB, "instance.governance:drop_epoch_rows"),
        replay=(*_ROOT_REPLAY, "instance.checkpoints:_replay"),
        test=(_ERASURE + "test_forget_partner_scrubs_beliefs_questions_and_decisions",
              _ERASURE + "test_forget_epoch_deletes_its_revisions_decisions_and_questions")),
    "scoring_rules": Rule(
        "unrelated", "The immutable exam rules (definition and digest), registered at birth or by the owner; never "
        "derived from evidence."),
    "datasets": Rule(
        "scrub", "`nsf forget dataset`: the row stays as the record that a dataset existed (context, split, shape, "
        "times); its data, note and digest go.",
        columns=("blob", "note", "sha256"),
        by=("instance.governance:forget_dataset", "instance.governance:_finish_dataset_forget"),
        replay=("instance.checkpoints:_replay",),
        test=(_GOVERNANCE + "test_forget_dataset_clears_the_owners_note_also_in_a_restored_copy",
              _CHECKPOINTS + "test_restore_invalidates_graphs_built_on_forgotten_datasets")),
    "graph_revisions": Rule(
        "scrub", "A revision trained or validated on a forgotten dataset is invalidated and loses its weights, the "
        "digest of its weights, its metrics and the scores in its decision; it stays listed (no revision is ever "
        "deleted: trigger graph_revisions_never_deleted).",
        columns=("blob", "sha256", "metrics", "decision"),
        by=("instance.graphs:invalidate_dependents", "instance.graphs:erase_learned_from"),
        replay=("instance.checkpoints:_replay",),
        test=("tests/instance/test_forget_dataset_erasure.py::"
              "test_forgetting_the_training_data_erases_the_weights_metrics_and_effects_of_its_graphs",
              "tests/instance/test_forget_dataset_erasure.py::"
              "test_the_first_open_finishes_what_an_earlier_version_left_and_matches_a_restore")),
    "graph_lineage": Rule(
        "audit", "Which revision learned from which dataset, by id and role: kept after the dataset is forgotten so "
        "the invalidation stays explainable. Ids only.",
        test=("tests/instance/test_forget_dataset_erasure.py::"
              "test_a_held_out_dataset_forgotten_leaves_the_graph_it_only_scored",)),
    "graph_effects": Rule(
        "cascade", "Effects measured on a forgotten dataset, or on a revision erased because of it, are deleted.",
        by=("instance.governance:forget_dataset", "instance.graphs:erase_learned_from"),
        replay=("instance.checkpoints:_replay",),
        test=(_CHECKPOINTS + "test_forget_dataset_deletes_the_lesion_and_coactivation_effects_measured_on_it_also_in"
              "_a_restore",)),
    "graph_leases": Rule(
        "unrelated", "Which process may write a graph context now (context name, holder, expiry)."),
    "checkpoints": Rule(
        "unrelated", "The registry of archives (path, digest, size, state version, status). A forget marks the "
        "archives that may hold what it removed 'stale'; they are rewritten or rebuilt, never read as they are."),
    "deletion_log": Rule(
        "audit", "One row per forget, sweep and setting change: the kind, the target as an id or a digest label "
        "(never a root, URL or domain) and the effects as numbers. The restore reads it for forgets that leave no "
        "tombstone (epochs, cameras and partners by name, own text, form outcomes, artifact holds).",
        by=("instance.governance:_remove", "instance.governance:_web_finish"),
        test=(_WEB + "test_deletion_log_keeps_only_a_digest_of_a_forgotten_source",
              _CHECKPOINTS + "test_a_restored_copy_remembers_the_forget_so_an_older_archive_restored_from_it_stays"
              "_clean")),
    "forgotten_roots": Rule(
        "tombstone", "The instance-salted digest of each camera or partner root with no evidence left; a restore "
        "scrubs the same roots in the copy.",
        by=("instance.governance:_forget_roots",), replay=("instance.checkpoints:_replay",),
        test=(_CHECKPOINTS + "test_restore_scrubs_roots_forgotten_after_the_checkpoint",)),
    "forgotten_scopes": Rule(
        "tombstone", "The digest of a camera or partner forgotten while the other channel still holds the same name; "
        "a restore scrubs that one kind in the copy.",
        by=("instance.governance:_forget_roots",), replay=("instance.checkpoints:_replay",),
        test=("tests/instance/test_forget_one_kind.py::test_a_later_camera_of_the_same_name_is_not_scrubbed_by_a"
              "_restore",)),
    "changepoints": Rule(
        "cascade", "Confirmed and rejected changes. Those of a forgotten root, camera, partner or epoch are deleted.",
        by=("instance.governance:scrub_roots", "instance.governance:drop_epoch_rows", "instance.governance:_remove"),
        replay=(*_ROOT_REPLAY, "instance.governance:replay_scope_forgets", "instance.checkpoints:_replay"),
        test=(_ERASURE + "test_forgotten_root_deletes_its_changepoints_in_every_epoch",
              _CONSOLIDATION + "test_a_forgotten_camera_or_partner_is_no_phantom_in_a_restored_copy")),
    "epoch_links": Rule(
        "cascade", "\"Continue there\" links. A link from or to a forgotten epoch, or with a segment of a forgotten "
        "root, is deleted.",
        by=("instance.governance:scrub_roots", "instance.governance:drop_epoch_rows"),
        replay=(*_ROOT_REPLAY, "instance.checkpoints:_replay"),
        test=("tests/instance/test_scope_learning.py::test_forgetting_a_linked_root_deletes_the_link",)),
    "epoch_contexts": Rule(
        "cascade", "The graph context of an epoch's panel; deleted with the epoch.",
        by=("instance.governance:drop_epoch_rows",), replay=("instance.checkpoints:_replay",),
        test=("tests/instance/test_panel_dynamics.py::"
              "test_forget_epoch_removes_its_streams_and_context_and_sweep_expires_streams",)),
    "epoch_streams": Rule(
        "cascade", "Population streams of an epoch: deleted with the epoch and by the sweep when their lifetime "
        "ends; a restore drops every stream the live file no longer holds.",
        by=("instance.governance:drop_epoch_rows", "instance.governance:sweep"),
        replay=("instance.checkpoints:_replay",),
        test=("tests/instance/test_panel_dynamics.py::"
              "test_forget_epoch_removes_its_streams_and_context_and_sweep_expires_streams",)),
    "evidence_consolidated": Rule(
        "cascade", "What an expired learning event left (ADR-044). Deleted by a forget of the event, the reading, "
        "its partner, camera or epoch; never expires.",
        by=("instance.governance:drop_consolidated", "instance.governance:drop_epoch_rows"),
        replay=("instance.checkpoints:_replay",),
        test=(_CONSOLIDATION + "test_a_restore_never_brings_back_a_consolidated_reading_the_owner_forgot",
              _CONSOLIDATION + "test_forgetting_a_partner_removes_its_consolidated_words_in_every_epoch")),
    # ---- Web Cortex (migrations 6-8, 18) ----
    "web_tasks": Rule(
        "cascade", "A forgotten research task's row is deleted (also with a forgotten knowledge item's unfinished "
        "refresh tasks and a forgotten voice session's research). Other tasks lose a parent link to it, records "
        "naming a forgotten source (also once no row of the source is left), and a forgotten root's name: in the "
        "objective (cut to its 2000 characters), the error, and the report and checkpoint, whose subject keys are "
        "relabelled as the keys themselves are. A report that drew on a forgotten knowledge item loses its id and is "
        "marked as quoting a forgotten item (V1 K6): its text stays, and the knowledge forget's result names the task "
        "and the command that removes it.",
        by=(*_WEB_CORE, "instance.governance:_scrub_web_mentions", *_ROOT_SCRUB, "instance.governance:_key_scrubber",
            "instance.governance:_scrub_report_ids"),
        replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_WEB + "test_forget_research_erases_the_task_and_knowledge_resting_on_it",
              _WEB + "test_restore_never_resurrects_forgotten_research",
              _OWN_WEB + "test_a_forgotten_task_is_in_no_removing_table_live_or_restored", _NAME_REACH, _CAP_REPLAY,
              _AFTER_TASK, "tests/webcortex/test_knowledge_ids.py::test_a_forget_scrubs_the_id_from_reports_and_says_"
                           "which_reports_still_hold_its_text")),
    "web_events": Rule(
        "cascade", "A task's events go with it; events naming a forgotten knowledge item, hypothesis, source URL or "
        "domain are deleted, also when no row of the source is left. A restore replays source forgets before task "
        "forgets and finds a source by its rows and by its mentions (governance._mentioned_sources), so it reaches "
        "the same events whatever the order of the live forgets. A forgotten root in an event is replaced by its "
        "label.",
        by=(*_WEB_CORE, "instance.governance:_drop_knowledge", "instance.governance:_drop_hypotheses",
            "instance.governance:_scrub_web_mentions", *_ROOT_SCRUB),
        replay=(*_WEB_REPLAY, "instance.governance:_mentioned_sources", *_ROOT_REPLAY),
        test=(_WEB + "test_forget_research_erases_the_task_and_knowledge_resting_on_it", _REPLAY_ORDER, _AFTER_TASK)),
    "web_sources": Rule(
        "cascade", "Documents a task read: deleted with the task and by a forget of the URL or domain. A forgotten "
        "root in a title, in its flags (an injection finding quotes the page) and in its provider record (metadata: "
        "a package's or an author's name) is replaced by its label; their URL and domain fields stay. In ordinary "
        "text the name is matched as a whole word in its written forms: as the owner taught it, with a capital first "
        "letter, in title case and in capitals (for \"Zqmay\": \"Zqmay\" and \"ZQMAY\"). So an all-lowercase "
        "\"zqmay\" in ordinary text (a web page writing \"zqmay is vulnerable\") stays, except in a registry record "
        "about that name, as said next. A name joined to other letters by a hyphen (\"Zqmay-based\", "
        "\"zqmay-utils\", \"v1-zqrose\") is not a whole word: it stays, in text and in a record's identifiers (gap "
        "names_without_word_boundaries). A registry's record (a package, an advisory or a release) is matched in "
        "any case in its identifiers (package, repository, tag, advisory id, aliases, a package's name; a GitHub "
        "release's name is not one) and in a value equal to one of them (a release named as its tag): the registry "
        "spells the name its own way (npm: lowercase). Its title counts as an identifier only where it equals one of "
        "them or is its provider's usual title made of them (\"<package> <version> (PyPI)\", \"<repository> "
        "<tag>\", a release's name after it read as text). Any other title (OSV makes an advisory's summary its "
        "title) and the record's other text (a summary, details, a release's name and body) are the record's own "
        "text: matched in the name's written forms and also in the exact spelling the record's identifiers give the "
        "name, as whole words. So forgetting \"Zqmay\" takes the registry's \"zqmay\" from the summary and title of "
        "an advisory for the package \"zqmay\" (a package \"zqmay-utils\" gives no such spelling, and its record "
        "keeps \"zqmay\"). In a record about a package named like a common word (\"may\"), that word goes from the "
        "record's own text too (\"may crash\" in an advisory for the package \"may\"). A record about another "
        "package, and any other text, keeps its \"may\", except where its title is word for word a title of the "
        "record about \"may\", or where it repeats word for word one of that record's sentences or statements "
        "(alone or inside a longer sentence): there the word goes too, as it does in that record. A provider label "
        "in the record (`provider`, `source`) that is not one the product's own providers write is matched in any "
        "case: it may be the name. A record's title that the forget changes is replaced by its new form wherever a "
        "whole value equals it: forgetting \"Will\" relabels an npm package named \"will\" there and in every list "
        "that names it by that title.",
        by=(*_WEB_CORE, *_ROOT_SCRUB, "instance.governance:_record_scrubber", "instance.governance:_RegistryCopies",
            "instance.governance:_registry_title", "instance.governance:_provider_label"),
        replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_WEB + "test_forget_source_by_domain_and_url", _WEB + "test_restore_never_resurrects_a_forgotten_source"
              "_domain", _NAME_REACH, _FLAG_REACH, _FLAG_IDENTITY, _REGISTRY_WORD, _REGISTRY_SHAPES,
              _REGISTRY_UNPARSED, _OWN_TEXT, _FREE_LABEL, _EVERY_SLOT, _MIXED_CASE)),
    "web_claims": Rule(
        "cascade", "Extracted claims: deleted with their task or source; a forgotten root in their text and title is "
        "replaced by its label (in its written forms: web_sources says which), and in their subject key "
        "(lowercased, stemmed words) its key forms are, the same way in every copy of the key; a key that kept only "
        "some of a root's words is relabelled by those when a claim with that key named the whole root, in every "
        "copy. The choice is per key: a key that such a claim shares with claims about someone else (another "
        "Alice) is relabelled for all of them, so those claims carry the label in their key while their text still "
        "names that other person. A registry record's statement (\"npm reports zqmay latest version 1.0.0.\") "
        "holds the name in the registry's spelling where it names the record (package, advisory id and aliases, "
        "release tag and repository), matched there in any case. The provider's name at the start of a statement "
        "(\"OSV\", \"npm\", \"PyPI\", \"GitHub\", ...) stays, even if a partner has that name. A provider name "
        "the product did not write itself came from the record's own text and is treated as possibly the partner's "
        "name: where it is the name, in any case, it is replaced by the label. In a claim's subject key and flags "
        "the provider's name is an ordinary word, relabelled for a partner of that name. The rest of a statement "
        "(an advisory's summary) is the "
        "record's own text, as its source's is: the name's written forms and the exact spelling the record's "
        "identifiers give it, as whole words (a common word that is the package's name goes from that record's "
        "text; another record keeps it, except where it repeats that record's title or sentences word for word, as "
        "web_sources says). The record's other claims (a sentence of its details or body, its provider's text) are "
        "its own text too, their flags' primary subject included. A statement in none of the providers' usual "
        "shapes (a provider's label or a repository with a space) is matched in any case throughout, so there a "
        "common word equal to the name goes too. A record's statements and sentences are replaced wherever they are "
        "copied whole or quoted (a question, knowledge, a hypothesis, a prediction, the task's checkpoint), also "
        "where only the registry's spelling names them. A claim's title is relabelled as its source's title is. "
        "<br><br>What a claim's hidden labels (its flags) keep or lose: they are relabelled in the form each holds "
        "the root: the question terms as the key's words; an "
        "outlet key `name:<the name normalised>` (credited, an attribution line's origin) as `name:<label>`; a "
        "credited key the claim's sentence ran together from the name and more words as `name:<label><the rest>`; "
        "a registry statement's package in any case (any other claim's as ordinary text); a record's id the same way "
        "in the flags and in a monitor's baseline. A registry record's id and a paper's DOI, arXiv, PubMed or "
        "OpenAlex id are identifiers, matched in any case; a paper's title id (`title:<its title, lowercased>`) is "
        "ordinary text: the name goes from it where the paper's title writes it in a written form, one name after "
        "another when several are forgotten, so forgetting \"May\" keeps \"cells may divide\" there. Where the id's "
        "200-character cut ends a longer word of the title right after letters written as the name (\"Mayfield\" "
        "cut to \"may\"), those letters are taken for the name and relabelled, so the end of an id never reads as "
        "the name. Where the cut falls inside the name itself (\"Velmora\" cut to \"velmor\"), those letters are "
        "not the name and stay (gap names_without_word_boundaries), and a name forgotten later still goes from the "
        "id. Two papers whose titles are the same in their first 200 characters share one title id: the name goes "
        "from it where either title writes it as the name, even where the other writes the same letters as a common "
        "word (\"May\" in one, \"may\" in the other). A title id "
        "that no claim's title gives (a provider record with a title of its own) is ordinary text as it stands: a "
        "name taught with capitals stays there in lowercase. A title written all in lowercase, or with its accents "
        "as separate characters, keeps the name in its title id (gap names_in_lowercase_or_decomposed_text). "
        "The primary subject is ordinary text. "
        "Kept: an outlet key that is the site name of a stored source (that domain keeps the name, so the credit still "
        "groups with that source and grouping after the forget is what it was), an origin key `site:` or `doc:` and "
        "the derivation's cites (hosts' labels) (gap names_inside_urls_and_domains), and an attribution line's origin "
        "that runs the name into a longer outlet name (gap names_without_word_boundaries).",
        by=(*_WEB_CORE, *_ROOT_SCRUB, "instance.governance:_key_scrubber", "instance.governance:_flags_scrubber",
            "instance.governance:_partial_keys", "instance.governance:_RegistryCopies",
            "instance.governance:_registry_statement", "instance.governance:_registry_title",
            "instance.governance:_RecordIds", "instance.governance:_sentence_identifiers",
            "instance.governance:_provider_label"),
        replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_WEB + "test_forget_source_by_the_original_redirecting_url_removes_its_claims",
              _WEB + "test_forget_partner_scrubs_web_text_and_a_restored_copy", _NAME_REACH, _KEY_SPLIT, _FLAG_REACH,
              _FLAG_PROBES, _FLAGS + "test_the_stale_archive_is_rebuilt_clean_and_a_second_generation_restore_stays_"
              "clean", _FLAGS + "test_scrubbing_flags_never_makes_invalid_json_and_never_changes_flags_that_do_not_"
              "hold_the_name", _FLAG_IDENTITY, _FLAG_SCOPED, _REGISTRY_WORD, _PARTIAL_KEY, _KEPT_CREDIT,
              _COMPOUND, _REGISTRY_SHAPES, _REGISTRY_UNPARSED, _PROVIDER_LABEL, _QUOTED, _OWN_TEXT, _TITLE_ID,
              _FREE_LABEL, _EVERY_SLOT, _TITLE_SEVERAL, _TITLE_ASIS, _TITLE_ALIGNED, _TITLE_SHARED)),
    "web_claim_links": Rule(
        "cascade", "Graph edges: deleted when a node they touch (claim, knowledge, hypothesis, prediction, "
        "observation, an entity that is a forgotten name) is forgotten; an edge of an entity merged into another by a "
        "root's relabel moves to that one. A forgotten root in the detail (the subject key it copies) is relabelled "
        "as the key is.",
        by=("instance.governance:_web_cascade", "instance.governance:_drop_node_links",
            "instance.governance:_named_entities", *_ROOT_SCRUB), replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_EVOLUTION + "test_forgetting_a_task_removes_its_hypotheses_predictions_edges_and_observations",
              _NAME_REACH, _ENTITIES)),
    "web_knowledge": Rule(
        "cascade", "Knowledge resting only on removed claims, and every version of a forgotten item, is deleted; an "
        "item with other support loses the removed claims from its supporting and contradicting lists and turns "
        "stale, while its source list (URLs, titles, domains) keeps the forgotten research's sources: only a forget "
        "of the source itself prunes that list (also once no row of the source is left; gap "
        "forgotten_research_sources_in_surviving_knowledge). A forgotten root in its text and in the titles of its source "
        "list is replaced by its label (the URLs and domains stay: they are what a source forget looks for), and its "
        "key forms in the key are relabelled; a key that changed takes a suffix ` #<digest of the old key>`, so two "
        "keys never collide on (key, version) and every copy of the key stays equal to it. A restore finds an item "
        "forgotten before the root by the key it had then.",
        by=("instance.governance:_drop_knowledge", "instance.governance:_web_cascade",
            "instance.governance:_scrub_rule_records", "instance.governance:_forget_source_core", *_ROOT_SCRUB,
            "instance.governance:_key_scrubber"), replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_WEB + "test_forget_knowledge_removes_the_whole_version_chain",
              _WEB + "test_restore_never_resurrects_forgotten_knowledge", _NAME_REACH, _KEY_SPLIT, _AFTER_TASK)),
    "web_entities": Rule(
        "orphan", "Named entities: an entity no remaining mention names is deleted after every web forget. A forgotten "
        "root is matched in the table's own normalised form (casefolded, so any case) with the scrub's word "
        "boundaries: the entity that IS the root is deleted with its mentions and co-mention edges; one whose name "
        "contains it is relabelled and keeps them, merged into the entity that already has the relabelled form.",
        by=("instance.governance:_web_cascade", "instance.governance:_forget_knowledge_core",
            "instance.governance:_named_entities", *_ROOT_SCRUB), replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_WEB + "test_forget_research_erases_the_task_and_knowledge_resting_on_it", _ROOT_REACH, _ENTITIES,
              _ENTITY_CASE)),
    "web_mentions": Rule(
        "cascade", "Where an entity is mentioned: deleted with the task, claim or knowledge item, and with an entity "
        "that is a forgotten name; a mention of an entity merged into another by a root's relabel moves there.",
        by=(*_WEB_CORE, "instance.governance:_drop_knowledge", "instance.governance:_web_cascade",
            "instance.governance:_named_entities"),
        replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_WEB + "test_forget_research_erases_the_task_and_knowledge_resting_on_it", _ENTITIES)),
    "web_strategies": Rule(
        "scrub", "Three kinds of row: provider health (`registry`, no task data), own-text fingerprints (`emitted:*`, "
        "`emitted-task:*`: removed with their task or knowledge item and by `--forget-own-text`) and the mode "
        "statistics `mode:<mode>` (shown, never rewarded), which lose a forgotten task's runs and statuses, counted "
        "by its finish events (written with each count), and its request, page and byte totals by its usage; a task "
        "that failed and ran again gives back its last run's totals, which include the runs before. A record with no "
        "run left is deleted.",
        columns=("state",),
        by=("instance.governance:_forget_emissions", "instance.governance:_forget_emitted_knowledge",
            "webcortex.emitted:remove_all", "instance.governance:_uncount_mode", "webcortex.state:record_mode_outcome"),
        replay=(*_WEB_REPLAY, "webcortex.emitted:replay"),
        test=("tests/acceptance/test_own_text_provenance.py::test_forget_research_removes_its_fingerprints",
              "tests/acceptance/test_own_text_provenance.py::test_restore_replays_the_forgets",
              _REACH + "test_a_forgotten_task_leaves_its_modes_statistics_live_and_restored")),
    "web_monitors": Rule(
        "scrub", "Standing monitors are the owner's instructions and stay. They lose the id of a forgotten task and "
        "every baseline record naming a forgotten source (also once no row of the source is left). A topic naming a "
        "held private name is refused when it is set; a name taught after the monitor was set is replaced in its "
        "topic by "
        "the forgotten root's label (cut to the topic's 2000 characters), and in the baseline's claim keys and "
        "record ids relabelled as the claims' own are (its URLs stay). The baseline lists each key a forget "
        "relabelled in its \"relabelled\" map, with the number of the key's words each label stands for: the number "
        "of words of a forgotten name (not the name) stays in a monitor's baseline until that key leaves it. The map "
        "keeps an entry while the baseline holds its key, in its claims or its seen keys, and a monitor's run cannot "
        "add one. When the monitor runs again and reads the forgotten name, it recognises the statement it already "
        "knew (the same words, with the name where the label was: exactly as many words as the map says, one to "
        "one; in a record's id, a name of any number of words; a key that several forgets relabelled, one name "
        "after another, is met the same way) and does not report it as new; a changed value is reported under the "
        "relabelled wording (\"«<the relabelled key>» changed from X to Y\"), never with the name it read again; "
        "once the key is only a seen key (its values left the bounded claims) nothing is raised at all. Any word in "
        "the name's place counts, so a different subject there is taken for the forgotten one. A label-shaped word "
        "the map does not list (a provider's id that merely looks like a label) is an ordinary word.",
        columns=("topic", "last_task_id", "baseline"),
        by=("instance.governance:_forget_research_core", "instance.governance:_scrub_web_mentions", *_ROOT_SCRUB,
            "instance.governance:_baseline_scrubber", "instance.governance:_RecordIds",
            "webcortex.scheduler:merge_baseline", "webcortex.scheduler:compare", "webcortex.orchestrator:screen"),
        replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_OWN_WEB + "test_a_monitor_keeps_its_topic_and_loses_a_forgotten_source_and_task", _ROOT_REACH,
              _REPLAY_ORDER, _AFTER_TASK, _FLAG_REACH, _MONITOR_AFTER, _MONITOR_BOUND, _MONITOR_SECOND, _TITLE_ID,
              _SEVERAL, _TITLE_SEVERAL)),
    "web_predictions": Rule(
        "cascade", "Predictions about a forgotten knowledge item or hypothesis are deleted; one settled by a "
        "forgotten task keeps its outcome but loses what the task observed (detail, with the failure's cause "
        "attribution, and task_id). A forgotten root in "
        "the expectation is replaced by its label, and in the criteria (the subject key they copy) and the detail "
        "(the observations that did not settle it: a statement and its key) relabelled as the text and the key are.",
        by=("instance.governance:_drop_predictions", "instance.governance:_drop_knowledge",
            "instance.governance:_scrub_observations", *_ROOT_SCRUB), replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_EVOLUTION + "test_forgetting_a_task_removes_its_hypotheses_predictions_edges_and_observations",
              "tests/webcortex/test_settle_attribution.py::"
              "test_forgetting_the_settling_task_takes_the_attribution_with_its_observation",
              "tests/webcortex/test_recalibration.py::"
              "test_forgetting_the_task_behind_a_hypothesis_takes_its_settled_forecasts_out", _ROOT_REACH,
              _NAME_REACH, _FLAG_REACH)),
    "web_feedback": Rule(
        "cascade", "What an investigation did to an item: deleted with the task or the knowledge item. A forgotten "
        "root in its key is relabelled by the function that relabels the item's key, so the two stay equal.",
        by=(*_WEB_CORE, "instance.governance:_drop_knowledge", *_ROOT_SCRUB, "instance.governance:_key_scrubber"),
        replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_WEB + "test_forget_research_erases_the_task_and_knowledge_resting_on_it", _ROOT_REACH, _NAME_REACH)),
    "web_forgotten": Rule(
        "tombstone", "Instance-salted digests of forgotten tasks, knowledge versions, source URLs and domains, and "
        "voice sessions; a restore forgets them again in the copy.",
        by=("instance.governance:_web_tombstones", "instance.governance:forget_voice_session"),
        replay=("instance.checkpoints:_replay",),
        test=(_WEB + "test_restore_never_resurrects_forgotten_research",
              _CHECKPOINTS + "test_a_schema_10_checkpoint_restored_onto_11_replays_old_and_new_voice_tombstones")),
    "web_hypotheses": Rule(
        "cascade", "Hypotheses of a forgotten task or resting on a removed claim are deleted (with their predictions "
        "and edges); those opened against a forgotten item lose the link. A forgotten root in the statement or note "
        "is replaced by its label, and in the key relabelled as every subject key is.",
        by=("instance.governance:_drop_hypotheses", "instance.governance:_web_cascade",
            "instance.governance:_drop_knowledge", *_ROOT_SCRUB), replay=_WEB_REPLAY + _ROOT_REPLAY,
        test=(_EVOLUTION + "test_forgetting_a_task_removes_its_hypotheses_predictions_edges_and_observations",
              _LANE_K + "test_forgetting_the_knowledge_an_alternative_was_opened_against_leaves_no_trace_of_it",
              _ROOT_REACH)),
    "web_metrics": Rule(
        "cascade", "Snapshots of calibration, evolution metrics, procedural research-policy statistics and "
        "model-adaptation guard decisions, written as they happen. After every forget that removes research (a task, "
        "knowledge, a source's rows; owner decision 2026-11-30, \"Rebuild after a forget\") the snapshots written "
        "since the earliest of it was created are rebuilt (governance.rebuild_metrics): calibration points are "
        "replaced by one recomputed from the settled forecasts left (evolution.record_calibration); evolution and "
        "procedural points, whose inputs were not kept, are deleted; adaptation decisions (no research in them) stay. "
        "Earlier points cannot count it and stay. The forget's result says which (web_metrics).",
        by=("instance.governance:rebuild_metrics", "instance.governance:_web_finish",
            "webcortex.evolution:record_calibration", "webcortex.evolution:update_research_policy"),
        replay=("instance.governance:replay_web_forgets", "instance.governance:rebuild_metrics"),
        test=(_EVOLUTION + "test_metrics_are_computed_from_the_records", _METRICS, _METRICS_KEPT, _REPLAY_ORDER,
              _METRICS_EDGE)),
    "web_hypothesis_details": Rule(
        "orphan", "Details of a hypothesis no longer held are deleted; counter-evidence loses claims no longer held "
        "and a revision's evidence loses a forgotten task.",
        by=("webcortex.premises:purge", "instance.governance:_drop_counter_support"),
        replay=("instance.governance:_premise_cascade", *_WEB_REPLAY),
        test=(_LANE_K + "test_forgetting_the_knowledge_an_alternative_was_opened_against_leaves_no_trace_of_it",)),
    "web_premises": Rule(
        "orphan", "What an item or hypothesis rests on: a row naming a record no longer held is deleted (its "
        "dependents are marked to re-check).",
        by=("webcortex.premises:purge",), replay=("instance.governance:_premise_cascade", *_WEB_REPLAY),
        test=(_LANE_K + "test_forgetting_a_premise_marks_its_dependents_and_removes_every_reference_also_on_restore",)),
    "web_task_premises": Rule(
        "orphan", "What a finished task used and produced (V1 K1): a row naming a task or a knowledge item no longer "
        "held is deleted.",
        by=("webcortex.premises:purge",), replay=("instance.governance:_premise_cascade", *_WEB_REPLAY),
        test=("tests/webcortex/test_knowledge_ids.py::test_a_forget_scrubs_the_id_from_reports_and_says_which_reports_"
              "still_hold_its_text",
              "tests/webcortex/test_knowledge_ids.py::test_the_newest_forgotten_item_s_id_is_never_given_again_and_a_"
              "restore_does_not_bring_it_back")),
    "web_projects": Rule(
        "cascade", "The owner's project tag of a task, knowledge item or question (V1 K3): deleted with its row by "
        "the triggers on web_tasks, web_knowledge and pending, live and when a restore's replay deletes the row, and "
        "by the owner's removal of the project, live and in a restored copy.",
        by=(*_WEB_CORE, _PROJECT_BY), replay=_PROJECT_REPLAY,
        test=("tests/webcortex/test_projects_resume.py::test_a_forgotten_task_leaves_the_surface_and_is_never_a_"
              "candidate", _PROJECT_GONE)),
    "web_surfaces": Rule(
        "scrub", "Per surface, the project the owner named last and the task last talked about (V1 K3, K4; owner "
        "decision D-V1). A forgotten task is cleared from it by the table's trigger on web_tasks, live and when a "
        "restore's replay deletes the task. The project name is the owner's own tag, kept until another is named or "
        "the project is removed, live and in a restored copy.",
        by=(*_WEB_CORE, _PROJECT_BY), replay=_PROJECT_REPLAY, columns=("project", "task_id"),
        test=("tests/webcortex/test_projects_resume.py::test_a_forgotten_task_leaves_the_surface_and_is_never_a_"
              "candidate", _PROJECT_GONE)),
    "web_update_classes": Rule(
        "cascade", "Each new source's class judged for a task (V1 K7): ids, a fixed word and a project tag. Deleted "
        "with its task, its source or the knowledge item it was judged against (triggers), live and in a restored "
        "copy when the replay deletes those rows; the tag is cleared when the owner removes the project, live and in "
        "a restored copy.",
        by=(*_WEB_CORE, _PROJECT_BY), replay=_PROJECT_REPLAY,
        test=("tests/webcortex/test_update_triage.py::test_a_forgotten_source_or_task_takes_its_classes",
              _PROJECT_GONE)),
    "web_rechecks": Rule(
        "orphan", "Re-check marks: a mark whose subject is gone is deleted, a cause naming a forgotten record loses "
        "it and a forgotten task's id is cleared.",
        by=("webcortex.premises:purge",), replay=("instance.governance:_premise_cascade", *_WEB_REPLAY),
        test=(_LANE_K + "test_forgetting_a_premise_marks_its_dependents_and_removes_every_reference_also_on_restore",)),
    "web_reflections": Rule(
        "scrub", "Reflection reports keep only lines and actions whose every referenced record is still held.",
        columns=("report", "actions"), by=("webcortex.reflection:purge",),
        replay=("instance.governance:_premise_cascade", *_WEB_REPLAY),
        test=(_LANE_K + "test_forgetting_drops_the_reflection_lines_that_name_it",)),
    "improvement_ledger": Rule(
        "audit", "Every adopted or reverted change of a strategy: run ids, numbers and reason codes, never a scope or "
        "free text; append-only (triggers). The owner's reverts are carried into a restored copy, and every row that a "
        "skill, a review or a method version the copy holds names.",
        replay=("instance.checkpoints:_live_reverts", "instance.checkpoints:_carry_ledger"),
        test=(_LANE_K + "test_the_permanent_ledger_keeps_no_free_text",
              _LANE_K + "test_a_restore_keeps_the_owners_revert_in_force",
              _UNDONE + "test_a_restore_keeps_every_revert_of_a_capability_and_each_skill_names_its_own")),
    # ---- voice (migrations 9, 11) ----
    "voice_sessions": Rule(
        "cascade", "`nsf voice forget` deletes the session (and the research its words created); every session's "
        "context loses the id and question of a forgotten research task, and a forgotten root in it is replaced by "
        "its label (the context stays JSON).",
        by=("instance.governance:forget_voice_session", "instance.governance:_scrub_voice_context", *_ROOT_SCRUB),
        replay=("instance.governance:replay_voice_forgets", *_WEB_REPLAY, *_ROOT_REPLAY),
        test=(_CHECKPOINTS + "test_restore_drops_voice_sessions_and_audio_forgotten_after_the_checkpoint",
              "tests/voice/test_forget_research_context.py::test_a_restored_checkpoint_replays_the_scrub",
              _ROOT_REACH)),
    "voice_segments": Rule(
        "cascade", "Transcript segments, corrections included, with their detail (the spoken sentences, the sources a "
        "reply cited): deleted with their session (`nsf voice forget`, \"forget this conversation\"). A forgotten "
        "root in the text (cut to its 20000 characters), the correction and the detail is replaced by its label (a "
        "cited source's URL and domain stay for the source forget); a forgotten source leaves the detail's sources. "
        "Every forget of a research task (owner decision 2026-11-30, \"Yes, remove them\") deletes what the "
        "conversations hold of it (governance._forget_task_transcript). First its own exchange, found by the hub's "
        "links and never by text: every reply carrying its id (but a list of recent research, below); the user's "
        "line each answers (detail.responding_to); and when one carried out a confirmation (detail.confirmed_id), "
        "the prompt with that confirm_id and the user's line the prompt answers (reply -> \"confirm\" -> prompt -> "
        "question; a transcript written before the hub linked them: the conversation's last prompt before the "
        "reply, the one pending, when it is one that starts research). A user's line that a reply of another held "
        "task also answers stays. The rest of a reply said after \"go on\" carries the reply's task id and names "
        "the reply it continues (detail.resumes; one written before that is the first rest after it whose text is "
        "exactly the reply's sentences from where it was cut), and goes with it. Then each reply that quotes its "
        "question in the bridge's fixed wording (a forget or remember confirmation, its \"Not done\" when declined, "
        "a line of the list of recent research, a clarification that the previous question names no version, "
        "which also records the task it quotes: detail.quotes; the question as the bridge renders it, read back and "
        "compared by one function), while no other task that existed when the line was written has the same "
        "question: the last such task takes it, live and in every replay alike. A confirmation or clarification "
        "goes whole; a list loses only that line (and the spoken sentence quoting it, also from the rest of the "
        "list said after \"go on\"), and goes whole when no research is left in it; a kept list no longer carries "
        "the task's id, nor a kept clarification its link. Then each ask of its question that started no task (the "
        "confirmation private data needs, declined by voice or the button or left to expire, a refusal, a limit, a "
        "Pocket device's \"not sent\"): the reply records the question as a salted digest (detail.asks; one written "
        "before that is known by the line it answers, equal to the question as the bridge reads it), and goes with "
        "the line it answers and, when declined, its \"Not done\" and the \"no\", under the same rule. A forget of "
        "knowledge (with research, or on its own) takes its line from each reply to \"what have you learned since\" "
        "that lists it (detail.knowledge; before that: the line exactly as the bridge renders the item) and the "
        "spoken example when it is that item's, and the reply when no item is left. A reply to \"What changed?\" "
        "records what it quotes besides its own task (detail.changed: the knowledge items and the tasks whose sources "
        "or claims it read, such as a monitor's) and goes whole with any of them, in the forget of the research or "
        "the knowledge, the repair sweep and every replay (governance._what_changed_on; v1 F3). The rest of the "
        "conversation "
        "stays; a kept reply that answered a removed line, or carried out or declined a removed prompt, loses that "
        "link, and the hub never writes a link to a prompt the conversation does not hold, so no segment names one "
        "that does not exist; the result counts the segments removed or rewritten (transcript_lines_removed). An "
        "open conversation drops, at its next event poll, turn, \"go on\" or request for speech, the buffered "
        "events and spoken turns (sentences and audio) of research or knowledge a forget removed, wherever the "
        "forget ran (voice.hub.VoiceHub._prune reads the task and knowledge rows); \"go on\" then has nothing to "
        "continue; a poll whose newer events were all dropped waits for a real one, and the voice client moves its "
        "cursor to the hub's count (review 6 H-1). A reply composed before a forget and written after it is not "
        "written: the write and the check that its task, quoted task, continued reply and listed knowledge still "
        "exist are one transaction, which takes the exchange the forget would have taken, and the reply is not "
        "shown; what an older build or such a moment left is repaired, with one set-based query per kind of link, "
        "by the first sweep (the regular one, or the voice hub's) after a web forget recorded the repair owed (meta "
        "transcript_repair, written in the forget's transaction, so a crash in between still leaves it owed; an "
        "individual from a build before the record is repaired once by its first sweep), and by every restore or "
        "rewrite (governance.repair_if_owed, repair_transcripts; review 6 M-3, review 7 M2). \"Forget this "
        "conversation\" leaves nothing of it in the hub's memory: its events, turns, audio, pending confirmation "
        "and what \"go on\" could say again go, the old id answers only with the move to the fresh session, and "
        "the fresh one's events go on numbering from there (voice.hub.VoiceHub._forget_memory; review 7 M1). What "
        "stays readable is the gap readable_after_forgetting_research.",
        by=("instance.governance:_delete_voice_session", *_ROOT_SCRUB, "instance.governance:_scrub_web_mentions",
            "instance.governance:_forget_task_transcript", "instance.governance:_task_exchange",
            "instance.governance:_forget_quotes", "instance.governance:_quoted_question",
            "instance.governance:_earlier_asks", "instance.governance:_forget_learned",
            "instance.governance:_what_changed_on", "instance.governance:_changed_held",
            "instance.governance:_delete_segments", "instance.governance:_rests",
            "instance.governance:repair_transcripts", "instance.governance:repair_if_owed",
            "instance.governance:owe_repair", "instance.governance:links_held", "voice.hub:VoiceHub._forget_memory",
            "instance.governance:_forget_research_core", "voice.hub:VoiceHub._deliver", "voice.hub:VoiceHub._prune",
            "voice.hub:VoiceHub.resume", "voice.transcripts:upsert"),
        replay=("instance.governance:replay_voice_forgets", *_ROOT_REPLAY, *_WEB_REPLAY),
        test=(_CHECKPOINTS + "test_restore_drops_voice_sessions_and_audio_forgotten_after_the_checkpoint",
              "tests/voice/test_hub_transcripts.py::test_forget_conversation_by_voice", _ROOT_REACH, _VOICE_SOURCES,
              _VOICE_TASK, _VOICE_CONFIRMED, _REPLAY_ORDER, _VOICE_OTHER, _VOICE_SHARED, _VOICE_BUTTON,
              _VOICE_LEGACY, _VOICE_TWO_REPLIES, _VOICE_ASKS, _VOICE_ASKS_HELD, _VOICE_CLARIFY, _VOICE_REST,
              _VOICE_LEARNED, _VOICE_LIVE, _VOICE_LIVE_ASKS, _VOICE_NO_DANGLING, _VOICE_LINK_KEPT,
              _VOICE_CLARIFY_SHARED, _VOICE_ASKS_LEGACY, _VOICE_POLL_WAITS, _VOICE_POLL_EVENT, _VOICE_CURSOR,
              _VOICE_RACE, _VOICE_RACE_LEARNED, _VOICE_REPAIR, _REPAIR_IDLE, _REPAIR_OWED, _REPAIR_LINKS,
              "tests/voice/test_v1_f3_what_changed_forget.py::test_f3_the_what_changed_reply_goes_with_what_it_quoted",
              "tests/voice/test_v1_f3_what_changed_forget.py::"
              "test_f3_the_repair_sweep_takes_a_what_changed_reply_whose_source_task_is_gone",
              _VOICE_CONV_MEMORY, _VOICE_CONV_SPEECH, _VOICE_CONV_WAITING, _VOICE_TWO_FORGETS, _VOICE_MOVES_DROPPED,
              _REPAIR_MARK)),
    "voice_capture": Rule(
        "expires", "Which device captures now (a lease of seconds): deleted by the voice sweep when it expires.",
        by=("voice.transcripts:sweep",),
        test=("tests/voice/test_hub_transcripts.py::test_capture_ownership_one_device_at_a_time",)),
    "voice_audio": Rule(
        "cascade", "Retained raw audio (off by default): deleted with its session and by the sweep after its "
        "lifetime; a restore drops every row the live file no longer holds.",
        by=("instance.governance:_delete_voice_session", "voice.transcripts:sweep"),
        replay=("instance.checkpoints:_replay",),
        test=(_CHECKPOINTS + "test_restore_drops_voice_sessions_and_audio_forgotten_after_the_checkpoint",
              _CHECKPOINTS + "test_checkpoint_excludes_retained_audio_past_its_ttl")),
    # ---- research nodes and the daily budget (migrations 10, 12, 13) ----
    "autonomy_ledger": Rule(
        "scrub", "The daily research budget keeps a forgotten task's numbers (forgetting refunds nothing) under a "
        "random 'forgotten:' key, its times rounded to the start of its day.",
        columns=("task_id", "opened_at", "settled_at"), by=("instance.governance:_unlink_ledger",),
        replay=_WEB_REPLAY,
        test=("tests/webcortex/test_autonomy.py::"
              "test_a_finished_task_settles_to_what_it_used_and_forgetting_refunds_nothing",
              "tests/instance/test_checkpoint_rewrite.py::"
              "test_forgetting_research_unlinks_its_budget_row_in_the_live_db_and_the_rewritten_checkpoint")),
    "autonomy_nodes": Rule(
        "unrelated", "Enrolled research nodes: digests of the device and family, the owner's label, the public key. "
        "Not memory; a revocation (not a forget) deletes the key and a restore replays it.",
        replay=("instance.checkpoints:_replay",),
        test=(_CHECKPOINTS + "test_restore_keeps_a_node_revoked_after_the_checkpoint_revoked",)),
    "autonomy_sessions": Rule(
        "cascade", "Which node drives a research session (the root task's id), with a lease; released by the node "
        "or a revocation, and deleted with a forgotten root task.",
        by=("webcortex.nodes:take", "webcortex.nodes:release", "instance.governance:_drop_node_session",
            "instance.governance:_forget_research_core"),
        replay=(*_WEB_REPLAY, "instance.checkpoints:_replay"),
        test=("tests/test_pocket_autonomy.py::"
              "test_a_revoked_node_loses_its_sessions_and_the_continuation_stays_in_the_session", _TASK_IDS)),
    "node_enrolments": Rule(
        "unrelated", "A pending enrolment (challenge, the key it proved) until the owner approves or rejects it; "
        "deleted with a revoked or retired key, also in a restored copy.",
        replay=("instance.checkpoints:_replay",),
        test=(_CHECKPOINTS + "test_restore_never_brings_back_a_retired_node_key",)),
    "node_nonces": Rule(
        "expires", "Nonces of accepted signed requests, deleted after twice the freshness window; a restore carries "
        "the recent ones so a replayed request stays refused.",
        by=("webcortex.nodes:verify_request",), replay=("instance.checkpoints:_replay",),
        test=(_CHECKPOINTS + "test_restore_carries_over_recent_node_nonces",)),
    "node_keys_retired": Rule(
        "tombstone", "Fingerprints of revoked or replaced node keys: no restored node may hold one live.",
        by=("webcortex.nodes:_retire",), replay=("instance.checkpoints:_replay",),
        test=(_CHECKPOINTS + "test_restore_never_brings_back_a_retired_node_key",)),
    # ---- imagined store (migration 17) ----
    "imagined": Rule(
        "orphan", "Records the system made itself (ADR-049): removed when anything they derive from is gone, when "
        "their text names a forgotten root (also inside encoded values, within stated bounds), and when their "
        "lifetime ends. Never rewritten.",
        by=("instance.imagined:purge_orphans", "instance.imagined:remove_naming", "instance.imagined:expire",
            "instance.governance:_imagined_cascade"),
        replay=("instance.imagined:replay", "instance.checkpoints:_replay"),
        test=(_IMAGINED + "test_forgetting_an_event_removes_what_was_imagined_from_it_and_from_that",
              _IMAGINED + "test_a_restore_never_brings_back_a_record_removed_since",
              _OWN_RULES + "test_a_forgotten_partner_is_in_no_removing_table_live_or_restored")),
    "imagined_refs": Rule(
        "orphan", "What each imagined record was derived from: deleted with its record (ON DELETE CASCADE).",
        by=("instance.imagined:purge_orphans",), replay=("instance.imagined:replay",),
        test=(_IMAGINED + "test_forgetting_an_epoch_a_partner_or_a_camera_removes_what_derives_from_it",)),
    "imagined_forgotten": Rule(
        "tombstone", "Digests of removed imagined records; dropped by the sweep once every record they could name has "
        "expired everywhere.",
        by=("instance.imagined:expire",), replay=("instance.imagined:replay",),
        test=(_IMAGINED + "test_tombstones_are_kept_as_long_as_a_record_can_live_and_no_longer",)),
    # ---- artifact index (migrations 20, 21) ----
    "artifacts": Rule(
        "cascade", "`nsf artifact forget`, and a forget of a partner or camera an artifact names, delete the index "
        "row and every artifact made from it or contained in it.",
        by=("artifacts.store:forget_artifact", "artifacts.store:forget_found", "artifacts.store:_remove"),
        replay=("artifacts.store:replay",),
        test=(_ARTIFACTS + "test_forget_an_artifact_and_everything_made_from_it",
              _ARTIFACTS + "test_restore_replays_artifact_forgets_and_gives_the_copy_its_bytes")),
    "artifact_links": Rule(
        "cascade", "Links between artifacts: deleted when either end is.",
        by=("artifacts.store:_remove",), replay=("artifacts.store:replay",),
        test=("tests/artifacts/test_relate_store.py::test_forgetting_either_end_removes_the_link_and_a_restore"
              "_replays_it",)),
    "artifact_events": Rule(
        "cascade", "What was done to an artifact (ids, hashes, sizes): deleted once its artifact is gone.",
        by=("artifacts.store:_remove",), replay=("artifacts.store:replay",),
        test=(_ARTIFACTS + "test_forget_an_artifact_and_everything_made_from_it",)),
    "artifact_forgotten": Rule(
        "tombstone", "Digests of forgotten artifacts; a restore removes them from the copy.",
        by=("artifacts.store:_remove",), replay=("artifacts.store:replay",),
        test=(_ARTIFACTS + "test_restore_replays_artifact_forgets_and_gives_the_copy_its_bytes",)),
    "artifact_gaps": Rule(
        "numbers", "How often a format ended undecoded: a format name from the detector's own table, an outcome "
        "word and counts. Says which decoders are missing, nothing of what a file held.",
        test=("tests/artifacts/test_b2_registry.py::test_header_only_is_counted_as_an_unsupported_gap",)),
    "form_outcomes": Rule(
        "cascade", "What happened to a made form: deleted with its artifact (trigger) and by the owner's reset.",
        by=("artifacts.store:_remove", "artifacts.learn:reset"),
        replay=("artifacts.store:replay", "artifacts.learn:replay"),
        test=("tests/artifacts/test_learn.py::test_an_artifacts_outcomes_go_with_it_whatever_forgot_it",
              "tests/artifacts/test_learn.py::test_the_reset_clears_everything_and_every_restore_replays_it")),
    # ---- MCS, Wave 1 (migration 22; docs/mcs/ARCHITECTURE.md 3.3) ----
    "mcs_predictions": Rule(
        "orphan", "Predictions with a real later outcome that have no other home (change alarms and epoch matches, "
        "written only with mcs_observe on). No name: a scope or an epoch is an instance-salted digest. Deleted in the "
        "forget's transaction when its scope or epoch holds no learning reading any more, when the owner's question or "
        "a reading it names is gone, and whenever a learning reading leaves its epoch, an epoch it names or an epoch "
        "its own continues (any epoch, for an epoch match: ADR-091 decision 3; an expiry that keeps the reading "
        "consolidated takes nothing); every forget of evidence, a reading, a partner, a camera or an epoch, and the "
        "sweep's expiry, test what they removed; a forget logged by older software still running on the file is "
        "caught up by the next forget or sweep. A restore or rewrite tests every row in the copy after every other "
        "replay and keeps only the rows the live file still holds. Retention (mcs.lineage:retain, at every recorded "
        "decision while observing and at every sweep): closed 30 days past due, deleted 400 days after closing, at "
        "most 100,000 rows.",
        by=("mcs.lineage:readings_forgotten", "mcs.lineage:purge_orphans", "mcs.lineage:retain",
            "instance.governance:_mcs_forgotten", "instance.governance:mcs_catch_up", "instance.governance:_remove",
            "instance.governance:sweep"),
        replay=("mcs.lineage:replay", "instance.checkpoints:_replay"),
        test=(_MCS_LINEAGE + "test_every_forget_of_a_scope_leaves_no_mcs_row_of_it_by_name_or_digest",
              _MCS_LINEAGE + "test_a_restore_from_before_between_or_after_the_forgets_holds_no_row_of_them",
              _MCS_LINEAGE + "test_a_forgotten_reading_takes_the_predictions_that_name_it",
              "tests/mcs/test_ledger_fuzz.py::test_no_row_survives_a_reading_it_was_computed_from")),
    "mcs_refs": Rule(
        "orphan", "What each MCS record names (an epoch digest, a question id, a reading's seq): how a forget finds "
        "the records resting on what it removed. Never rewritten; deleted with its record (trigger, and by the purge).",
        by=("mcs.lineage:readings_forgotten", "mcs.lineage:purge_orphans"),
        replay=("mcs.lineage:replay",),
        test=(_MCS_LINEAGE + "test_a_forgotten_reading_takes_the_predictions_that_name_it",
              "tests/mcs/test_schema.py::test_a_reference_names_a_held_record_and_goes_with_it")),
    # ---- MCS, Wave 4 (migration 23; docs/mcs/ARCHITECTURE.md 3.1, 3.3; PREREGISTRATION Correction 46) ----
    "mcs_deficiencies": Rule(
        "orphan", "A scope's open or closed score-gap deficiency: a digest for the scope and the epoch, and the scope's "
        "own counts, segment start, candidate index and variant (no odds: nothing derived from the pool is stored). "
        "Every row of a scope is deleted in the forget's transaction when any learning reading of that scope leaves "
        "(a forget of the reading, of its camera or partner, or of its epoch; an expiry that keeps nothing). What "
        "stays of another scope is the stated residue: the candidate index and the fact that one is open, which the "
        "lifecycle re-evaluates. A catch-up after older software takes every scope of a touched epoch with a row from "
        "before that removal. A restored copy keeps a scope's rows only while the live file holds them.",
        by=("mcs.lineage:readings_forgotten", "mcs.lineage:purge_orphans", "instance.governance:_mcs_forgotten",
            "instance.governance:mcs_catch_up"),
        replay=("mcs.lineage:replay", "instance.checkpoints:_replay"),
        test=(_MCS_W4 + "test_every_forget_kind_leaves_no_row_of_the_scope_by_name_digest_or_content_key",
              _MCS_W4 + "test_a_copy_keeps_a_scopes_rows_only_while_the_live_file_holds_them",
              _MCS_W4 + "test_a_targeted_forget_takes_exactly_the_scopes_that_lost_a_reading")),
    "mcs_proposals": Rule(
        "orphan", "A proposed revision of one parameter of one scope: digests, indexes, the variant, the scope's own "
        "counts and forward state, a history of fixed words, times and write counters. Deleted with its scope as "
        "mcs_deficiencies. Every non-terminal proposal of an epoch a learning reading leaves (or of an epoch that "
        "continues it, or a forgotten epoch's), whatever its scope, is ENDED in place in the forget's transaction: "
        "its forward state, content key and history cleared, its from and to indexes, segment start, reading count at "
        "naming and whether it had reached supported kept, so a loss elsewhere in the epoch can neither give a "
        "candidate a fresh test nor erase a proposal from the limits. A loss in the scope itself, and the catch-up "
        "after older software, delete the scope's rows, its exclusions and counted proposals included, so a refuted "
        "candidate can get one fresh test, earned on new readings (PREREGISTRATION Correction 47). The content key, a "
        "digest of the scope, goes with the row or is cleared. "
        "A restored copy ends what the live file ended and keeps only rows the live file holds.",
        by=("mcs.lineage:readings_forgotten", "mcs.lineage:purge_orphans", "instance.governance:_mcs_forgotten",
            "instance.governance:mcs_catch_up"),
        replay=("mcs.lineage:replay", "instance.checkpoints:_replay"),
        test=(_MCS_W4 + "test_a_reading_leaving_an_epoch_ends_its_forward_tests_in_place",
              _MCS_W4 + "test_what_survives_of_b_equals_a_twin_that_never_held_the_forgotten_reading",
              _MCS_W4 + "test_every_forget_kind_leaves_no_row_of_the_scope_by_name_digest_or_content_key")),
    "mcs_profiles": Rule(
        "orphan", "A scope's profile revisions (the parameter value in force): digests, an index, a state word, the "
        "scope's own counts at apply, the id of the proposal applied (random; it may name an ended row), and who "
        "wrote it (owner, sentinel, lifecycle or integrity: a fixed word, from migration 24; integrity from 25). "
        "Append-only while the scope lives; deleted with its scope as mcs_deficiencies, from the first revision up "
        "(the database refuses any other order), so an archive taken before a forget cannot bring a profile back.",
        by=("mcs.lineage:readings_forgotten", "mcs.lineage:purge_orphans"),
        replay=("mcs.lineage:replay", "instance.checkpoints:_replay"),
        test=(_MCS_W4 + "test_every_forget_kind_leaves_no_row_of_the_scope_by_name_digest_or_content_key",
              _MCS_W4 + "test_a_copy_keeps_a_scopes_rows_only_while_the_live_file_holds_them")),
    "mcs_holds": Rule(
        "orphan", "Holds of M1. A hold on a scope (its digest) is deleted with its scope as mcs_deficiencies. A hold on "
        "everything or on a capability holds no scope and is a setting: never deleted (the database refuses it); a "
        "restore carries the live file's uncleared holds into the copy and clears there what the owner cleared, so a "
        "restore never lifts a suspension nor sets one the owner lifted.",
        by=("mcs.lineage:readings_forgotten", "mcs.lineage:purge_orphans"),
        replay=("mcs.lineage:replay", "instance.checkpoints:_replay"),
        test=(_MCS_W4 + "test_every_forget_kind_leaves_no_row_of_the_scope_by_name_digest_or_content_key",
              _MCS_W4 + "test_the_live_holds_are_carried_into_a_copy_and_a_cleared_one_is_cleared")),
    "mcs_counts": Rule(
        "numbers", "Counts per capability and fixed word, only ever raised, never deleted. For each capability, the "
        "event's own word (removed_by_forget for a forget, removed_by_expiry for an expiry) rises by one when that "
        "event itself removed or ended rows; a catch-up of removals older software made rises the word of what was "
        "missed by one, only for rows the event would not have reached (rows reachable both ways are the event's); "
        "never per scope or row: nothing of what was forgotten. A copy keeps its archive's counts.",
        test=(_MCS_W4 + "test_what_a_forget_counts_is_one_event",
              _MCS_W4 + "test_one_forget_with_a_catch_up_to_do_counts_once",
              _MCS_W4 + "test_an_expiry_that_catches_up_a_missed_forget_counts_each_under_its_own_word",
              _MCS_W4 + "test_a_forget_that_catches_up_a_missed_expiry_counts_each_under_its_own_word",
              "tests/mcs/test_schema_23.py::test_a_count_is_only_ever_raised_and_kept")),
    # ---- Sleep (migration 27) ----
    "sleep_cycles": Rule(
        "scrub", "One row per sleep cycle (and per scheduled window that passed without one): times, fixed words, the "
        "lease and budgets as numbers. Its report loses every string and every key that contains a reference to a "
        "record a forget removed or to a deleted agenda item, live and in a restored copy; its counts stay (numbers, "
        "nothing of what was forgotten). The convention: inside the sleep tables' JSON a reference is a whole string "
        "\"<kind>:<id>\", a kind of schema.SLEEP_REF_TABLES with an id of the shape schema.SLEEP_REF_ID gives it "
        "(digits for knowledge, hypothesis, prediction and feedback; 24 hex for a claim; a uuid for a task), or an "
        "agenda id; object keys are fixed words, never references; the writers check every value with one helper "
        "(sleep/refs.py). The scrub fails safe for a writer that broke it: a reference of that shape anywhere inside a "
        "string or a key, in any case, removes it when its record is not held. A fixed word of the form "
        "\"<kind>:<word>\" whose word cannot be an id of that kind (\"knowledge:accepted\", \"task:skipped\") is no "
        "reference and stays. A bare id of a task or a claim (a uuid, a run of exactly 24 hex) anywhere inside a "
        "string or a key removes it too when no such record is held; a bare integer cannot be told from a count by "
        "any scrub: that is why the writers' helper refuses one. Only the values whose text may hold a reference are "
        "parsed at each forget. A value the scrub cannot read (nested too deep, not JSON Python reads) "
        "or rewrite becomes {}: the forget always wins. No value names an imagined record or an artifact (CHECK).",
        columns=("report",), by=("instance.governance:purge_sleep",), replay=_SLEEP_REPLAY,
        test=(_SLEEP + "test_a_forgotten_tasks_id_leaves_step_results_reports_and_snapshots_live_and_restored",
              _SLEEP + "test_the_scrub_reads_every_kind_of_reference_and_keeps_what_is_not_one",
              _SLEEP + "test_the_scrub_fails_safe_on_a_reference_inside_other_text",
              _SLEEP + "test_the_scrub_keeps_fixed_words_shaped_like_a_reference",
              _SLEEP + "test_a_value_the_scrub_cannot_read_or_rewrite_never_blocks_a_forget",
              _SLEEP2 + "test_the_scrub_finds_a_bare_id_inside_any_string",
              _SLEEP2 + "test_the_prefilter_still_reads_a_reference_hidden_by_an_escape_or_a_non_ascii_letter",
              _SLEEP2 + "test_a_move_merges_into_the_report_as_stored_never_the_copy_read_at_the_boundary")),
    "sleep_steps": Rule(
        "scrub", "The step ledger of each cycle: fixed words, tries and times. Its result loses every string and key "
        "that contains a reference to a record a forget removed, as a cycle's report does (the same convention).",
        columns=("result",), by=("instance.governance:purge_sleep",), replay=_SLEEP_REPLAY,
        test=(_SLEEP + "test_a_forgotten_tasks_id_leaves_step_results_reports_and_snapshots_live_and_restored",
              _SLEEP + "test_a_value_the_scrub_cannot_read_or_rewrite_never_blocks_a_forget",
              _SLEEP2 + "test_a_step_result_never_stores_a_reference_forgotten_while_the_step_ran")),
    "sleep_agenda": Rule(
        "orphan", "The research agenda: an item whose `ref` (the record it stands on; for a look outside that the cycle "
        "submitted, its opportunity) or research task is no longer held is deleted, and an item it led to loses the "
        "link to it. No question text is stored (it is rebuilt from `ref`). When an item goes while its research task "
        "is held and unfinished, that task's cancel is requested first, so it stops at its next check. Its "
        "subject_digest is an instance-salted digest of the subject's key; a partner forget relabels the "
        "key where it stands elsewhere but never reaches this table, so the digest of a subject whose text held the "
        "name stays and can confirm a guessed subject, name included, to whoever holds the file (gap "
        "relabels_confirmable_by_guess).",
        by=("instance.governance:purge_sleep",), replay=_SLEEP_REPLAY,
        test=(_SLEEP + "test_an_agenda_item_on_forgotten_research_goes_live_and_restored",
              _SLEEP + "test_the_scrub_reads_every_kind_of_reference_and_keeps_what_is_not_one",
              _SLEEP2 + "test_forgetting_an_items_record_requests_the_cancel_of_its_unfinished_task",
              _SLEEP2 + "test_a_cancel_that_fails_never_blocks_the_forget_and_leaves_the_stop_flag")),
    "sleep_snapshots": Rule(
        "scrub", "One dated copy a day of numbers, counts and ids the existing builders returned. Its record loses "
        "every string and key that contains a reference to a record a forget removed, as a cycle's report does (the "
        "same convention).",
        columns=("record",), by=("instance.governance:purge_sleep",), replay=_SLEEP_REPLAY,
        test=(_SLEEP + "test_a_forgotten_tasks_id_leaves_step_results_reports_and_snapshots_live_and_restored",)),
    # ---- the learning cycle (migration 28; learning/record.py writes them, the schema's triggers forget) ----
    "learning_traces": Rule(
        "cascade", "One row per recorded decision: digests, numbers and fixed words (the feature vector, the scores of "
        "the allowed actions, the action, the probability held). A forget that deletes the decision (an epoch's) "
        "deletes its trace, by a trigger on `decisions`, with the trace's scopes, uses and references; a restore's "
        "replay of the forget does the same in the copy, which then keeps only the traces the live file holds.",
        by=("instance.governance:forget_epoch", "instance.governance:drop_epoch_rows"), replay=_LEARN_REPLAY,
        test=(_LEARN + "test_an_epoch_forget_takes_its_traces_and_invalidates_their_gaps_live_and_restored",)),
    "learning_trace_scopes": Rule(
        "cascade", "The outcome of an act on each scored scope: the scope's digest, the digest of its root "
        "(governance.root_digest), the probability held, the relation the act held (held, 0 or 1), a fixed word. A "
        "camera or partner whose name is forgotten (forgotten_roots, forgotten_scopes, a forget by name in "
        "deletion_log) takes, by trigger, every scope row of a trace issued before the forget, its held relation "
        "with it; a forget of the trace takes its rows. A single reading forgotten while its "
        "root is still held does not reach a scope, as it does not reach a decision. A scope may name the owner's "
        "confirmed change it was judged against (judged_change, an id, with a fixed word: learning/trace.py, spec "
        "18); a forget of that change clears both, by trigger, live and in a restored copy. A camera's or partner's "
        "scope may hold a label from its own later readings (label, a fixed word, and labelled_at, a time: "
        "learning/trace.py, spec 19.2); it goes with its row when the camera or partner is forgotten, and the gap "
        "its suspect traces support is invalidated with it.",
        by=("instance.governance:forget_partner", "instance.governance:forget_camera",
            "instance.governance:forget_evidence"), replay=_LEARN_REPLAY,
        test=(_LEARN + "test_a_partner_forget_takes_its_scopes_and_clears_its_gaps_live_and_restored",
              _LEARN + "test_a_camera_forgotten_by_name_takes_its_scopes_live_and_restored",
              _LEARN + "test_a_forgotten_change_clears_the_judgement_that_names_it_live_and_restored",
              _LEARN + "test_a_camera_forget_takes_its_labels_and_invalidates_its_evidence_gap_live_and_restored")),
    "learning_gaps": Rule(
        "numbers", "Where Neuro was confidently wrong, or where an act's own later readings did not fit what it "
        "acted on (spec 19.4): a stratum, a cause, counts and a status, never deleted. A gap "
        "whose references name a forgotten decision, owner's question or confirmed change, or a scope of a forgotten "
        "camera or partner, is invalidated (by trigger, live and in a restored copy), and every gap a forget "
        "invalidates loses its scope digest, scope kind and root digest, so no digest made from a forgotten name "
        "stays; a gap is opened only on at least one trace, decision, question or change point, so a forget always "
        "reaches it. An invalidated gap invalidates every candidate whose lineage holds it, the active one included, "
        "which leaves no candidate active, and the improvement ledger then gets a `revert` row decided by `forget`. "
        "Settled gaps beyond the cap are reduced to this row.",
        test=(_LEARN + "test_an_epoch_forget_takes_its_traces_and_invalidates_their_gaps_live_and_restored",
              _LEARN + "test_a_partner_forget_takes_its_scopes_and_clears_its_gaps_live_and_restored",
              _LEARN + "test_an_invalidated_gap_leaves_no_active_candidate_in_its_lineage",
              _LEARN + "test_an_epoch_forget_clears_the_scope_of_the_gaps_it_invalidates",
              _LEARN_NUMBERS)),
    "learning_refs": Rule(
        "cascade", "A gap's typed references (a kind and an id). Every reference goes with the record it names, by "
        "trigger: a forgotten decision, owner's question or confirmed change (which also invalidates the gap), a "
        "deleted trace, and a derived record that went (an MCS prediction purged with its lineage, a sleep cycle or "
        "step), which leaves the gap as it was.",
        by=("instance.governance:forget_epoch", "instance.governance:drop_epoch_rows",
            "mcs.lineage:purge_orphans"),
        replay=_LEARN_REPLAY,
        test=(_LEARN + "test_a_forgotten_question_or_change_invalidates_the_gaps_that_named_it",
              _LEARN + "test_a_reference_to_a_derived_record_goes_with_it")),
    "learning_hypotheses": Rule(
        "numbers", "A gap's hypotheses: a fixed label, a prior, the numbers each experiment kind would show, a "
        "posterior. Nothing of what was forgotten; they go when their gap is reduced to its summary.",
        test=(_LEARN_NUMBERS,)),
    "learning_experiments": Rule(
        "numbers", "A gap's experiments on generated practice worlds: fixed words, a budget, a cost and a result as "
        "numbers. Nothing of the owner's evidence is copied into one (spec 15.12). A design at practice `own` may hold "
        "derived figures (spec 20.2): each camera root's noise share and readings a day, most readings first, with no "
        "root named or ordered by its name, the days since a change at decisions, the reference readings a day and "
        "inverted share, the share of decisions in a change, and the weights table. A camera, partner or epoch "
        "forget strips each camera root's rate and noise, the weights table derived with them and a night cursor's "
        "frames from every stored design and result (by trigger, live and in a restored copy), the cursor marked "
        "missing so its search does not go on; the next night draws them afresh from what remains. The other "
        "figures stay, as the single noise figure does, and go with their gap's experiments.",
        test=(_LEARN + "test_a_forget_strips_each_camera_s_rate_noise_and_weights_from_designs_live_and_restored",
              _LEARN_NUMBERS)),
    "learning_candidates": Rule(
        "numbers", "The changes the cycle built: numbers, fixed words and ids, with the lineage of gap ids they rest "
        "on. A forget that invalidates a gap of the lineage invalidates the candidate, the active one included.",
        test=(_LEARN + "test_an_invalidated_gap_leaves_no_active_candidate_in_its_lineage", _LEARN_NUMBERS)),
    "learning_uses": Rule(
        "cascade", "Each decision the active candidate changed: the decision's id and two fixed words. A forget that "
        "deletes the decision deletes the use (by trigger), live and in a restored copy.",
        by=("instance.governance:forget_epoch", "instance.governance:drop_epoch_rows"), replay=_LEARN_REPLAY,
        test=(_LEARN + "test_an_epoch_forget_takes_its_traces_and_invalidates_their_gaps_live_and_restored",)),
    "learning_policies": Rule(
        "numbers", "The versions of the policy that spends the night's practice: numbers and fixed words; trials are "
        "run on generated worlds and copies of learning rows only.",
        test=(_LEARN_NUMBERS,)),
    # ---- the nervous system (migration 29; nervous/grants.py writes the grants, nervous/record.py the rest) ----
    "nervous_grants": Rule(
        "config", "The owner's grants for action tasks: a device, an environment kind, a scope the owner typed (a "
        "folder, a domain, a command family, a server, an application or a package), a risk class, origins, budgets, "
        "times and a note. Only the owner writes or revokes one (`nsf nervous grant`, `revoke`, `stop --revoke`); a "
        "restore carries the live file's rows verbatim (nervous/record.carry), so a revoked grant never comes back."),
    "nervous_usage": Rule(
        "numbers", "How many tasks, operations and outward operations each grant allowed on each UTC day: numbers, a "
        "day and a grant id. A restore carries the live file's rows, so a spent budget is never refunded; rows older "
        "than 31 days go (nervous/record.prune).",
        test=(_NERVOUS_SCHEMA + "test_usage_holds_numbers_and_fixed_words_only",)),
    "nervous_refs": Rule(
        "cascade", "What a row of the nervous record derives from (a research task, an event, an episode, ...), as a "
        "kind and an id. A forget of research tasks deletes every reference naming them, and every reference whose "
        "owner row is gone, in the forget's transaction; a restore carries none the live file does not hold. "
        "Episodes own references from schema 30 on (a forgotten action task's episodes take theirs by trigger); "
        "the forget path calls invalidate_for_forget for every forgotten task, live and in a replayed copy.",
        by=("nervous.record:invalidate_for_forget", "nervous.record:purge_orphans",
            "instance.governance:_forget_nervous"),
        replay=("instance.checkpoints:_replay", "nervous.record:carry", "instance.governance:_forget_nervous"),
        test=(_NERVOUS_FORGET + "test_a_forgotten_task_takes_the_references_naming_it",
              _NERVOUS_FORGET + "test_a_restored_copy_holds_no_orphan_reference")),
    # (migration 30; nervous/record.py writes them while an action task runs)
    "nervous_episodes": Rule(
        "cascade", "One row per action task (or exploration): digests of the objective and of the first and last "
        "percept, the objective's risk ceiling and why, fixed words, counts and times; the objective's text stays in "
        "web_tasks. Forgetting the action task deletes its row, and the trigger nervous_episodes_follow_task its "
        "episodes, inside the forget's transaction (_WEB_CORE), live and in a replayed copy.",
        by=_WEB_CORE, replay=_WEB_REPLAY,
        test=(_NERVOUS_FORGET + "test_forgetting_an_action_task_removes_its_episode_steps_and_orphan_percepts",
              _NERVOUS_FORGET + "test_a_restored_archive_replays_the_same")),
    "nervous_steps": Rule(
        "cascade", "The steps of an episode: the redacted intention and arguments, fixed words, predicates, digests "
        "and numbers. They go with their episode (trigger nervous_episodes_cascade), live and in a replayed copy.",
        by=_WEB_CORE, replay=_WEB_REPLAY,
        test=(_NERVOUS_FORGET + "test_forgetting_an_action_task_removes_its_episode_steps_and_orphan_percepts",
              _NERVOUS_FORGET + "test_a_restored_archive_replays_the_same")),
    "nervous_percepts": Rule(
        "orphan", "Percept summaries, one per digest: entities without free-text blocks, names and values cut to 200 "
        "characters and redacted. A summary goes by trigger when the last step, episode or reference naming it goes "
        "(AMENDMENTS E2), so a forgotten action task's summaries go with its episodes unless another episode names "
        "them, live and in a replayed copy.",
        by=_WEB_CORE, replay=_WEB_REPLAY,
        test=(_NERVOUS_FORGET + "test_forgetting_an_action_task_removes_its_episode_steps_and_orphan_percepts",
              _NERVOUS_FORGET + "test_a_restored_archive_replays_the_same")),
    "nervous_routes": Rule(
        "numbers", "Routing statistics: decayed success and failure counts and running means per environment class "
        "(a 16-hex digest of an affordance signature, or '*'), environment kind, verb, level and device.",
        test=("tests/nervous/test_nervous_schema_30.py::test_routes_hold_numbers_and_fixed_words_only",)),
    # (migration 31; nervous/record.py writes them: skills.induce, trials.settle, reflex, the owner's commands)
    "nervous_skills": Rule(
        "scrub", "The skills induced from verified episodes: lineage, version, state and reason, fixed words, class "
        "digests, counts, the figures of the last eligibility decision, and a body that holds literals of the source "
        "objectives (target names, values, an objective template). Forgetting any source episode (its action task's "
        "forget deletes it) clears the body of every skill drawn from it, whatever its state, and retires it, by the "
        "trigger nervous_skills_lose_source, inside the forget's transaction, live and in a replayed copy; a restore "
        "then gives the copy the live file's rows of the skills both hold (nervous/record.carry), so it never brings "
        "back a retired, rolled-back or demoted skill.",
        by=_WEB_CORE, replay=(*_WEB_REPLAY, "nervous.record:carry"),
        test=(_NERVOUS_FORGET + "test_forgetting_a_source_scrubs_the_skill_body",
              _NERVOUS_SCHEMA_31 + "test_a_forgotten_source_clears_the_body_of_every_skill_drawn_from_it"),
        columns=("body",)),
    "nervous_trials": Rule(
        "cascade", "The trials of a skill: a kind, a held-back episode's id or 'sandbox', pass or fail, and figures. "
        "They go with their skill (trigger nervous_skills_cascade), and with a skill whose source is forgotten "
        "(nervous_skills_lose_source), live and in a replayed copy.",
        by=_WEB_CORE, replay=(*_WEB_REPLAY, "nervous.record:carry"),
        test=(_NERVOUS_FORGET + "test_forgetting_a_source_scrubs_the_skill_body",
              _NERVOUS_SCHEMA_31 + "test_a_trial_is_figures_only_append_only_and_goes_with_its_skill")),
    "nervous_policies": Rule(
        "numbers", "Regulation's policy changes: a regulated field's name, its value before and after (numbers), the "
        "signal and the guard measured (figures), fixed words and times. A restore carries the live file's rows verbatim, "
        "so a change undone since is not in force again.",
        replay=("nervous.record:carry",),
        test=(_NERVOUS_SCHEMA_31 + "test_a_policy_holds_figures_only_and_moves_once",
              _UNDONE + "test_a_tuning_undone_after_the_archive_is_not_in_force_in_the_copys_history")),
    # (migration 32; nervous/record.py writes them for the mesh: a device's request, the owner's approval or
    # revocation, a delegated operation and its result, the nonces of signed messages)
    "nervous_devices": Rule(
        "config", "The devices that asked to embody the agent: a salted digest of the device key's fingerprint, the "
        "key, a label the device gave, its state, its capability advert (environment kinds, levels, providers, "
        "operating system; no path and no file), the skill versions it holds, its message counter and times. Only "
        "the owner approves or revokes one (`nsf nervous approve`, `revoke-device`); a restore carries the live "
        "file's rows verbatim (nervous/record.carry), so a revoked device never comes back."),
    # (migration 33, lane S2b: the name the owner gives a device at approval)
    "nervous_device_names": Rule(
        "config", "The name the owner gave each device when approving it (`nsf nervous approve FINGERPRINT --label "
        "NAME`; the label the device asked with stays in nervous_devices): the device's digest, the name and when. "
        "Written once; a restore carries the live file's rows verbatim (nervous/record.carry)."),
    # (migration 37: the owner's standing choices about approvals, instance/approvals.py)
    "approval_choices": Rule(
        "config", "The owner's standing choices about approvals: a type of approval (fixed words), skip or ask, "
        "`owner`, the surface it was chosen on (the console or the command line) and when. Only the owner writes one "
        "(`nsf approvals skip|ask`, the console's Autonomy page, or the option on a question); rows are never "
        "rewritten; a restore carries the live file's rows verbatim (nervous/record.carry), so it never turns a "
        "question back on or off."),
    "nervous_requests": Rule(
        "cascade", "The operations the home delegated to a device: the operation (redacted, secrets by name only), "
        "its risk, lease and state, and its result (digests and the redacted percept summary). Forgetting the action "
        "task deletes its row, and the trigger nervous_requests_follow_task its requests and their references, "
        "inside the forget's transaction (_WEB_CORE), live and in a replayed copy.",
        by=_WEB_CORE, replay=_WEB_REPLAY,
        test=(_NERVOUS_SCHEMA_32 + "test_forgetting_an_action_task_takes_its_requests",)),
    "nervous_nonces": Rule(
        "expires", "The nonces of the devices' signed messages and the owner's one-time enrolment challenges: a "
        "device digest or `home`, a random word and a time. Kept only while a message using them could still be "
        "fresh (2 * signing.FRESH_SECONDS; a challenge for its 600 s).",
        test=(_NERVOUS_SCHEMA_32 + "test_a_nonce_is_a_random_word_written_once",)),
    # ---- foresight (migration 38; foresight/store.py and foresight/learn.py write them, the schema's triggers forget)
    "foresight_decisions": Rule(
        "cascade", "One typed decision record per decision foresight saw: fixed words (domain, decision point, cues, "
        "the allowed choices, the choice, the route and why), numbers (budget, scores, estimated cost), digests "
        "(the goal, the scope key, percept digests) and ids (source ids, the version and associations read); no "
        "content. A forget of a research or action task, of an action episode, or of a source deletes every record "
        "whose references (foresight_refs) name it, by trigger (foresight_decisions_follow_task, _follow_episode, "
        "_follow_source), inside the forget's transaction, live and in a replayed copy; the owner's forget of a "
        "place (`nsf nervous foresight forget-place`: nervous.cli_foresight:_cmd_forget_place -> "
        "foresight.store:forget_place -> forget_scope) deletes the scope's records, and a restored copy keeps no "
        "record the live file no longer holds (foresight.store:carry).",
        by=(*_WEB_CORE, "nervous.cli_foresight:_cmd_forget_place", "foresight.store:forget_place",
            "foresight.store:forget_scope"), replay=(*_WEB_REPLAY, "foresight.store:carry"),
        test=(_FORESIGHT_STORE + "test_a_forgotten_task_takes_its_decisions_and_leaves_the_numbers_live_and_restored",
              _FORESIGHT_STORE + "test_a_forgotten_source_or_episode_takes_the_decisions_naming_it",
              _FORGET_PLACE, _WALK)),
    "foresight_refs": Rule(
        "cascade", "What a decision record derives from: a task id, an episode id or a source id, with a fixed word. "
        "A reference names only what this individual holds (trigger) and goes with its record (trigger "
        "foresight_decisions_cascade), live and in a replayed copy.",
        by=(*_WEB_CORE, "foresight.store:forget_scope"), replay=_WEB_REPLAY,
        test=(_FORESIGHT_STORE + "test_a_forgotten_task_takes_its_decisions_and_leaves_the_numbers_live_and_restored",)),
    "foresight_assoc": Rule(
        "numbers", "Learned associations: decayed counts per (version, scope, kind, key), a key of fixed relation and "
        "choice words (a local scope's may also hold a 16-hex digest of an environment class or a skill); the "
        "`shared` scope holds fixed words only (schema CHECK). Nothing of what a forget removes: a forgotten "
        "record's counts stay as numbers and decay; the owner's forget of a place (forget-place) deletes its local "
        "rows, and a restored copy holds none of a scope the live file holds nothing of (foresight.store:carry).",
        test=(_FORESIGHT_STORE + "test_shared_rows_carry_only_words_and_counts",
              _FORESIGHT_STORE + "test_a_forgotten_task_takes_its_decisions_and_leaves_the_numbers_live_and_restored",
              _FORGET_PLACE)),
    "foresight_versions": Rule(
        "audit", "The versions of the learned associations: ids, the parent and the version an adoption replaced, a "
        "generation, a state word, who decided it, times and a summary of counts. A restore gives the copy the live "
        "file's state of every version both hold (foresight.store:carry), so a rollback or a retirement is never "
        "undone.",
        test=(_FORESIGHT_STORE + "test_the_version_lifecycle_and_rollback",
              _FORESIGHT_STORE + "test_a_restore_keeps_the_live_corrections_and_version_states")),
    "foresight_corrections": Rule(
        "cascade", "The owner's corrections (which view is authoritative in a scope): the scope key, a rule word, the "
        "view's name, a time, later support and contradiction counts. Deleted by the owner's command "
        "(delete_correction) and with its place's forget (forget-place: forget_place -> forget_scope); a restore "
        "gives the copy the live file's "
        "rows verbatim (foresight.store:carry), so a deleted correction never comes back.",
        by=("foresight.store:delete_correction", "nervous.cli_foresight:_cmd_forget_place",
            "foresight.store:forget_place", "foresight.store:forget_scope"),
        replay=("instance.checkpoints:_replay", "foresight.store:carry"),
        test=(_FORESIGHT_STORE + "test_a_correction_stays_in_its_scope_survives_restart_and_goes_with_its_scope",
              _FORESIGHT_STORE + "test_a_restore_keeps_the_live_corrections_and_version_states", _FORGET_PLACE)),
    # ---- conversation (migration 39; dialogue/store.py and dialogue/learn.py write them) ----
    "dialogue_turns": Rule(
        "cascade", "One exchange of conversation: what a person (`owner` or a Pocket family's digest) said, the reply, "
        "an offered look-up, the cues read and how the reply was formed. Deleted by the person's forget of one "
        "exchange, a conversation, everything since a time or everything (dialogue.store:"
        "forget_turns), whole wherever it names a partner or camera whose name a forget leaves no evidence "
        "(governance.scrub_roots -> dialogue.store:forget_naming), with its voice session (trigger "
        "dialogue_turns_voice_gone), and with a Pocket family's last device (unpaired or erased: pocket.server:"
        "forget_family); each forgotten id is recorded in dialogue_forgotten, so a restored or "
        "rewritten copy loses it too (dialogue.store:carry). Expires after the conversation setting keep_days "
        "(180 by default; dialogue.store:expire, from the worker's idle pass and Sleep's dialogue.consolidate).",
        by=_DIALOGUE_BY, replay=_DIALOGUE_REPLAY,
        test=(_DIALOGUE + "test_forgetting_one_exchange_takes_its_evidence_and_voice_lines_and_nothing_else",
              _DIALOGUE + "test_forgetting_since_a_time_a_conversation_and_everything",
              _DIALOGUE + "test_forgetting_a_partner_takes_every_exchange_naming_them_live_and_restored",
              _DIALOGUE + "test_a_restore_of_an_older_archive_brings_back_nothing_forgotten_withdrawn_or_retired",
              _DIALOGUE + "test_expiry_removes_what_was_said_and_keeps_the_learned_numbers",
              _DIALOGUE + "test_a_restore_brings_back_nothing_that_had_expired",
              _DIALOGUE_SURFACES + "test_an_unpaired_family_leaves_no_conversation_and_no_setting",
              _DIALOGUE_SURFACES + "test_an_erased_family_leaves_no_conversation_and_no_setting",
              _DIALOGUE_SURFACES + "test_voice_forgetting_an_exchange_removes_its_spoken_lines")),
    "dialogue_evidence": Rule(
        "cascade", "What one message showed about how its person wants to be talked to: a fixed dimension word, a "
        "direction, a scope, a source word and a weight, or the person's own instruction (`said`, at most 300 "
        "characters). It outlives its turn's expiry (numbers, and the instruction the person gave) and never a "
        "forget: it goes with its exchange, with the person's forget of what was learned (all, or one dimension: "
        "dialogue.store:forget_learned) and with a forgotten partner's name in its instruction, live and in a "
        "replayed copy; a withdrawn item stays withdrawn in a copy (dialogue.store:carry).",
        by=_DIALOGUE_BY, replay=_DIALOGUE_REPLAY,
        test=(_DIALOGUE + "test_forgetting_what_was_learned_all_or_one_dimension_keeps_what_was_said",
              _DIALOGUE + "test_forgetting_a_partner_takes_every_exchange_naming_them_live_and_restored",
              _DIALOGUE + "test_a_restore_of_an_older_archive_brings_back_nothing_forgotten_withdrawn_or_retired",
              _DIALOGUE + "test_expiry_removes_what_was_said_and_keeps_the_learned_numbers")),
    "dialogue_habits": Rule(
        "numbers", "What consolidation learned per person: a fixed dimension and situation word, a direction, a state "
        "word, a reason word and a basis of counts (and of a replay's measures). Kept on purpose, versioned: a "
        "forget or withdrawal that leaves a habit without support retires it (dialogue.learn:recheck), and a "
        "restore gives the copy the live file's retirements (dialogue.store:carry), so a retired habit never comes "
        "back.",
        test=(_DIALOGUE_LEARN + "test_forgetting_the_support_retires_the_habit",
              _DIALOGUE + "test_a_restore_of_an_older_archive_brings_back_nothing_forgotten_withdrawn_or_retired")),
    "dialogue_facts": Rule(
        "cascade", "What a person told about themselves or someone they named, in a conversation: whom it is about, a "
        "key, the value, a doubt bit, their own sentence (at most 300 characters) and the exchange it came from; a "
        "corrected value is kept as history (state 'replaced'). Only the person's own words are read into it. It goes "
        "with its exchange whatever removes that (ON DELETE CASCADE: a forget of the exchange, of a later exchange that "
        "repeats it, of a person's conversations, a partner's name, a voice session, a Pocket family, and the "
        "conversation's expiry: the holder 'facts told' of instance.forgetting:forget, which says what a forgotten later "
        "exchange named of them and keeps it), and alone from How we talk (dialogue.facts:forget); each forgotten id "
        "is recorded in dialogue_forgotten, and a restored or rewritten "
        "copy loses every fact whose id or exchange was forgotten, and every fact whose exchange the copy no longer "
        "holds (dialogue.facts:replay, from dialogue.store:carry).",
        by=("instance.forgetting:forget", "dialogue.facts:forget", *_DIALOGUE_BY),
        replay=(*_DIALOGUE_REPLAY, "dialogue.facts:replay"),
        test=(_DIALOGUE_FACTS + "test_a_fact_goes_with_its_exchange_by_every_forget_and_by_its_expiry",
              _DIALOGUE_FACTS + "test_a_fact_named_by_a_forgotten_later_exchange_stays_and_is_said_to_stay",
              _DIALOGUE_FACTS + "test_a_restore_of_an_older_archive_brings_no_forgotten_fact_back",
              _DIALOGUE_FACTS + "test_a_family_forget_takes_its_facts_and_none_of_the_owners",
              _DIALOGUE_FACTS + "test_forgetting_a_remark_that_names_a_value_keeps_a_fact_it_does_not_restate",
              _DIALOGUE_FACTS + "test_how_we_talk_lists_each_fact_and_forgets_one_for_good")),
    "dialogue_forgotten": Rule(
        "tombstone", "The ids of forgotten exchanges and learned items, with a time: payload-free, so that a restore "
        "or a rewrite of an older archive removes them from the copy (dialogue.store:carry).",
        test=(_DIALOGUE + "test_a_restore_of_an_older_archive_brings_back_nothing_forgotten_withdrawn_or_retired",)),
    # ---- growth and Rest (migration 42; growth/, rest/ and nervous/record.py write them) ----
    "growth_opportunities": Rule(
        "orphan", "What could be learned or changed, and what became of it: digests, fixed words, predicate names, "
        "figures and typed references. When a forget takes its last evidence, or its skill, a skill its plan rests on "
        "or the body of one, it is withdrawn (`lapsed` when it was retained): the row stays, naming nothing, so that it "
        "is not proposed again on the same evidence. A removed project's go (instance.forgetting:forget). A restore "
        "keeps what both files hold as the live file has it, and brings the live file's closed ones stripped to their "
        "digests and the evidence the copy holds.",
        by=(*_GROWTH_BY, "growth.store:forget_project"), replay=_GROWTH_REPLAY,
        test=(_GROWTH_FORGET + "test_forgetting_the_evidence_withdraws_what_rested_on_it",
              _GROWTH_PROJECT, _GROWTH_BACK)),
    "growth_refs": Rule(
        "cascade", "What a row of growth rests on or made, as a kind and an id. A row goes with what it names (an "
        "episode, a skill, a research task, a source, a knowledge item, the last claim of an id: the triggers "
        "growth_refs_follow_*) and with its owner, live and in a replayed copy. A source that ordered the trials of an "
        "acquisition (role `hint`) is no evidence of it: the acquisition stays when the source goes, and a restore "
        "carries the reference only when the copy holds the source.",
        by=_WEB_CORE, replay=_GROWTH_REPLAY,
        test=(_GROWTH_FORGET + "test_every_reference_goes_with_what_it_names",
              _GROWTH_FORGET + "test_a_source_that_goes_leaves_no_reference_that_names_it",
              "tests/growth/test_growth_hints.py::"
              "test_a_forgotten_source_leaves_the_acquisition_and_no_restore_brings_it_back", _GROWTH_BACK)),
    "growth_steps": Rule(
        "orphan", "The leased work queue: fixed words, figures, typed references, a worker's name and times. The steps "
        "still queued or leased go with their opportunity's withdrawal, and all of them with a removed project's "
        "opportunity. A restore keeps the live file's steps of the opportunities "
        "both hold, none leased.",
        by=(*_GROWTH_BY, "growth.queue:drop_unfinished", "growth.store:forget_project", "growth.queue:drop"),
        replay=(*_GROWTH_REPLAY, "growth.queue:carry"),
        test=(_GROWTH_FORGET + "test_forgetting_the_evidence_withdraws_what_rested_on_it", _GROWTH_PROJECT,
              _GROWTH_BACK)),
    "growth_forecasts": Rule(
        "orphan", "What was expected and what came of it: a probability, figures, fixed words and digests. The "
        "open ones of an opportunity a forget withdraws are resolved `unknown`. A removed project's open forecasts and "
        "those of its opportunities are deleted, and its digest is cleared from the rest; a restore keeps the live "
        "file's rows of those both hold, and none whose opportunity the copy lacks, and resolves an open one of what "
        "will be asked `unknown`. Those about when a person comes "
        "back are deleted with the person, and with the gaps they were made from (rest.observe:prune).",
        by=(*_GROWTH_BY, "growth.forecasts:close_unknown", "growth.store:forget_project",
            "growth.forecasts:forget_project", "growth.forecasts:forget_subject",
            "rest.observe:forget_person"),
        replay=("growth.store:carry", "growth.forecasts:carry"),
        test=(_GROWTH_PROJECT, _GROWTH_BACK,
              "tests/rest/test_rest_entry.py::test_a_forgotten_person_takes_their_forecasts_and_leaves_the_others",
              "tests/rest/test_rest_entry.py::test_a_restore_brings_back_no_forgotten_timing")),
    "growth_methods": Rule(
        "audit", "The versions of each way of learning: rule names, bounded numbers, states and figures. A restore "
        "carries the live file's rows (growth.methods:carry), so a reverted version is never in force again.",
        test=(_GROWTH_BACK,)),
    "growth_method_links": Rule(
        "cascade", "Which versions made a skill: ids and fixed words. Goes with the skill (trigger "
        "growth_method_links_follow_skill).",
        by=("nervous.record:carry",), replay=("growth.store:carry", "growth.methods:carry"),
        test=(_GROWTH_FORGET + "test_every_reference_goes_with_what_it_names",)),
    "growth_sources": Rule(
        "cascade", "Where research found something: a public address, a version, a licence id and digests, never the "
        "text. Goes with the research task that retrieved it (trigger growth_refs_follow_web_tasks).",
        by=_WEB_CORE, replay=(*_WEB_REPLAY, "growth.store:carry", "growth.discovery:carry"),
        test=(_GROWTH_FORGET + "test_a_source_goes_with_the_task_that_retrieved_it", _GROWTH_BACK)),
    "growth_days": Rule(
        "numbers", "How many research tasks growth submitted on a local day, and the salted digests of the "
        "opportunities it submitted. It only goes up: a forgotten task refunds nothing, and a restore keeps the higher "
        "count of the two files.",
        test=("tests/growth/test_growth_days.py::test_forgetting_the_task_refunds_nothing", _GROWTH_BACK)),
    "rest_marks": Rule(
        "cascade", "The time of the last event of each person and way of talking, overwritten by the next. Goes with "
        "the person (a Pocket family's last device), and all of them when Rest or its observing is turned off; a "
        "restored copy holds none.",
        by=("rest.observe:forget_person", "dialogue.config:forget_person", "pocket.server:forget_family"),
        replay=("rest.observe:carry",),
        test=(_REST_STORE + "test_a_removed_family_leaves_no_timing", _REST_FAMILY,
              _REST_STORE + "test_turning_rest_or_observing_off_takes_the_last_events",
              _REST_STORE + "test_a_restore_carries_the_live_files_gaps_and_no_mark")),
    "rest_gaps": Rule(
        "cascade", "When each person was away, in five-minute buckets with fixed words. Goes with the person; closed "
        "gaps go after 180 days and beyond 400 per person (rest.observe:prune). A restore carries the live file's rows, "
        "so a removed person's never come back.",
        by=("rest.observe:forget_person", "dialogue.config:forget_person", "pocket.server:forget_family"),
        replay=("rest.observe:carry",),
        test=(_REST_STORE + "test_a_removed_family_leaves_no_timing", _REST_FAMILY,
              _REST_STORE + "test_old_and_surplus_gaps_are_pruned",
              _REST_STORE + "test_a_restore_carries_the_live_files_gaps_and_no_mark")),
    "rest_watch": Rule(
        "unrelated", "Since when the machine was watched without a break: monotonic and boot data of one start of the "
        "machine, no time of day. Deleted when Rest or its observing is turned off, and from every restored copy."),
    "rest_periods": Rule(
        "numbers", "The periods in which Rest worked: times, figures, fixed words and an id. A restore carries the live "
        "file's rows, none left open.",
        test=(_REST_STORE + "test_a_restore_carries_the_live_files_gaps_and_no_mark",)),
    "nervous_trial_days": Rule(
        "numbers", "How many sandbox operations were spent on a local day. It only goes up; a restore keeps the higher "
        "count of the two files.",
        test=(_NERVOUS_42 + "test_a_days_trial_operations_stop_at_the_cap_and_never_go_down", _GROWTH_BACK)),
    "nervous_reviews": Rule(
        "cascade", "Why a skill was looked at again and what was decided: ids, fixed words and figures. Goes with the "
        "skill, and with the skill's body when a source is forgotten (triggers nervous_reviews_follow_*).",
        by=_WEB_CORE, replay=(*_WEB_REPLAY, "nervous.record:carry"),
        test=(_NERVOUS_42 + "test_a_review_goes_with_its_skill_and_with_the_skills_body", _GROWTH_BACK)),
    # ---- SQLite's own ----
    "sqlite_sequence": Rule(
        "numbers", "The highest id issued per AUTOINCREMENT table. A restore raises the evidence entry to the live "
        "file's so no seq is ever issued twice, and the knowledge, hypothesis and gap entries likewise, so an id issued "
        "and forgotten after the archive was taken is never issued again.",
        replay=("instance.checkpoints:_replay",),
        test=(_CONSOLIDATION + "test_a_restored_copy_never_issues_an_evidence_seq_the_live_file_used",
              "tests/instance/test_restore_id_counters.py::"
              "test_a_restore_of_an_older_checkpoint_never_gives_a_forgotten_newer_id_again")),
}

ARTIFACTS = {
    "blobs": Rule(
        "cascade", "Bytes by hash: deleted after a forget when no index row names the hash any more; a restored copy "
        "gets only those its own index names.",
        by=("artifacts.store:_sweep_after", "artifacts.store:Sidecar.drop", "artifacts.store:reconcile"),
        replay=("artifacts.store:after_restore",),
        test=(_ARTIFACTS + "test_forget_an_artifact_and_everything_made_from_it",
              _ARTIFACTS + "test_reconcile_sweeps_unnamed_bytes_after_the_grace_and_finds_missing_ones")),
    "chunks": Rule(
        "cascade", "The bytes themselves, in chunks: deleted with their blob.",
        by=("artifacts.store:Sidecar.drop",), replay=("artifacts.store:after_restore",),
        test=(_ARTIFACTS + "test_restore_replays_artifact_forgets_and_gives_the_copy_its_bytes",)),
    "layers": Rule(
        "cascade", "Text layers and made specifications: deleted with their artifact.",
        by=("artifacts.store:_sweep_after", "artifacts.store:Sidecar.drop"),
        replay=("artifacts.store:after_restore",),
        test=(_ARTIFACTS + "test_forgetting_a_root_removes_every_artifact_that_names_it",)),
    "placements": Rule(       # v1 N-g (artifacts/revise.py)
        "cascade", "Where something made was written into your folder (its generated base for the next revision): "
        "deleted with its artifact; the written file stays yours.",
        by=("artifacts.store:_sweep_after", "artifacts.store:Sidecar.drop"),
        replay=("artifacts.store:after_restore",),
        test=("tests/artifacts/test_v1_n2_revise.py::"
              "test_ng_forgetting_what_was_made_forgets_its_placement_and_its_preview",)),
    "previews": Rule(         # v1 N-g (artifacts/revise.py)
        "cascade", "An open preview of writing something made into your folder: deleted with its artifact.",
        by=("artifacts.store:_sweep_after", "artifacts.store:Sidecar.drop"),
        replay=("artifacts.store:after_restore",),
        test=("tests/artifacts/test_v1_n2_revise.py::"
              "test_ng_forgetting_what_was_made_forgets_its_placement_and_its_preview",)),
}

WEBCACHE = {
    "documents": Rule(
        "cascade", "Public page bodies by hash: a body no remaining URL row references is deleted when its URLs are "
        "dropped, and pruned by age and size. A forget that leaves a partner's or camera's name no evidence (of the "
        "partner or camera, an epoch, an event, a reading, the sweep's expiry) drops every page whose body, URL or "
        "validators hold the name in a form the prose scrub matches (as taught, capitalised, title case, capitals, "
        "as a whole word), found in its transaction and recorded as the URLs' salted digests for the clean-up and its "
        "retries; a cache it could not read loses every page. A name only inside a URL in another case stays (gap "
        "names_inside_urls_and_domains).",
        by=("instance.governance:_drop_cached", "webcortex.cache:PublicCache.forget_url",
            "webcortex.cache:PublicCache.prune", "instance.governance:_cached_naming",
            "webcortex.cache:PublicCache.forget_all"),
        test=("tests/webcortex/test_cache.py::test_forget_deletes_only_orphaned_bodies",
              _WEB + "test_forget_research_returns_unshared_cache_keys_and_the_cli_drops_them", _CACHE_PATHS,
              _CACHED_NAME, _ROOT_SIDECARS)),
    "urls": Rule(
        "cascade", "URL to hash and validators. Every forget of research, knowledge, a source or a voice session's "
        "research (CLI, console, voice, `nsf knowledge forget`) records in its transaction the URLs no remaining task "
        "read, as salted digests (meta `forget_cleanup`), and drops them after its commit. What a busy or damaged "
        "cache or a process that died after the commit left is dropped by the next forget of any kind or the "
        "regular sweep; a task forgotten while it ran drops the pages it read when it notices (at its next fenced "
        "write). Left only: a page such a run read in a process that died before it noticed, until the cache prunes "
        "it by age (cache_max_age_days, default 30). A copy of the cache set aside as corrupt (`.corrupt-<stamp>`) "
        "is deleted by every clean-up.",
        by=("instance.governance:schedule_cleanup", "instance.governance:clear_sidecars",
            "instance.governance:_drop_cached", "instance.governance:forgotten_run_cleanup",
            "webcortex.cache:PublicCache.forget_url", "webcortex.cache:PublicCache.forget_domain",
            "webcortex.cache:PublicCache.prune"),
        test=("tests/webcortex/test_cache.py::test_forget_url_and_domain",
              _WEB + "test_forget_research_returns_unshared_cache_keys_and_the_cli_drops_them", _CACHE_PATHS,
              _CLEANUP, _RUN_CLEANUP, _CORRUPT, _CACHED_NAME, _FAILING_CLEANUP, _SHORT_WAIT)),
    "robots": Rule(
        "expires", "A host's public robots.txt: pruned by age; dropped at once by a forget of its domain.",
        by=("webcortex.cache:PublicCache.prune", "webcortex.cache:PublicCache.forget_domain"),
        test=("tests/webcortex/test_cache.py::test_prune_by_age_and_size_lru",)),
    "backoff": Rule(
        "expires", "A host's Retry-After time, deleted once passed.",
        by=("webcortex.cache:PublicCache.prune",),
        test=("tests/webcortex/test_cache.py::test_backoff_rows_keep_the_longest_and_expire",)),
    "meta": Rule("unrelated", "The time of the last prune."),
}

POCKET = {
    "devices": Rule(
        "cascade", "Paired devices (a credential fingerprint and the owner's label): deleted by unpairing and by "
        "`nsf pocket erase`, which takes every row below that names the device.",
        by=("pocket.server:Store.erase", "pocket.server:Store.action"),
        test=("tests/test_field.py::Family::test_pairings_list_and_family_erase",
              "tests/test_mobile.py::MuteChannel::test_unpair_cascades_and_new_pairing_starts_unmuted")),
    "members": Rule(
        "cascade", "Which pairing family a device belongs to: deleted with the device.",
        by=("pocket.server:Store.erase",), test=("tests/test_field.py::Family::test_unpair_whole_family",)),
    "muted": Rule(
        "cascade", "Channels a device muted: deleted with the device or by unmuting.",
        by=("pocket.server:Store.action",),
        test=("tests/test_mobile.py::MuteChannel::test_unpair_cascades_and_new_pairing_starts_unmuted",)),
    "push_subs": Rule(
        "cascade", "A device's Web Push endpoint: deleted by unsubscribing, unpairing, revocation and erase.",
        by=("pocket.server:Store.erase", "pocket.server:Store.action"),
        test=("tests/test_pocket_push.py::test_unsubscribe_unpair_revoke_and_erase_delete_the_subscription",)),
    "events": Rule(
        "expires", "Field readings a phone saved, kept one day (`until`) or until the device forgets one.",
        by=("pocket.server:Store.expire", "pocket.server:Store.action"),
        test=("tests/test_mobile.py::MobileBridge::test_expiry_and_revoke",
              "tests/test_mobile.py::MobileBridge::test_forget_before_save_retires_the_id")),
    "episodes": Rule(
        "expires", "Shared field episodes, kept one day or until a device of the family forgets one.",
        by=("pocket.server:Store.expire", "pocket.server:Store.action"),
        test=("tests/test_field.py::Field::test_schema_and_expiry", "tests/test_field.py::Field::test_link_and_forget")),
    "retired": Rule(
        "tombstone", "Ids of a device's expired or forgotten readings: a late save of one is refused (410).",
        by=("pocket.server:Store.expire", "pocket.server:Store.action"),
        test=("tests/test_mobile.py::MobileBridge::test_forget_before_save_retires_the_id",)),
    "retired_episodes": Rule(
        "tombstone", "Ids of expired or forgotten episodes, per device.",
        by=("pocket.server:Store.expire",), test=("tests/test_field.py::Field::test_schema_and_expiry",)),
    "family_retired": Rule(
        "tombstone", "Ids of episodes whose device was removed, kept while its family has another device so a linked "
        "device cannot save them again.",
        by=("pocket.server:Store.erase",),
        test=("tests/test_field.py::Field::test_removed_origin_cannot_be_replayed_by_linked_device",)),
    "submissions": Rule(
        "expires", "Times of a family's research submissions, for the hourly limit; deleted after an hour.",
        by=("pocket.server:Store.expire",),
        test=("tests/test_pocket_research.py::test_rate_limit_per_family_survives_a_restart",)),
    "refusals": Rule(
        "expires", "Times of a family's refused submissions; deleted after an hour.",
        by=("pocket.server:Store.expire",),
        test=("tests/test_pocket_research.py::test_rate_limit_per_family_survives_a_restart",)),
    "answers": Rule(
        "expires", "Times of a family's answers that queued nothing (a resume card, one question back), for their own "
        "hourly limit; deleted after an hour.",
        by=("pocket.server:Store.expire",),
        test=("tests/test_pocket_f1_boundaries.py::test_f1_answers_that_queue_nothing_have_their_own_hourly_limit",)),
    "talks": Rule(
        "expires", "Times of a family's conversation replies (dialogue/turn.py through Store.converse), for their own "
        "hourly limit; no text. Deleted after an hour, and with the family's last device.",
        by=("pocket.server:Store.expire",),
        test=("tests/dialogue/test_storage.py::test_pockets_count_of_conversation_replies_leaves_after_an_hour",)),
    "outbox_requests": Rule(
        "expires", "Which task a phone's request key queued (no question text), kept eight days so a retry never "
        "queues a forgotten question again: a forgotten task's id stays here until then.",
        by=("pocket.server:Store.expire",),
        test=("tests/test_pocket_outbox.py::test_keys_expire_with_the_outbox_and_with_the_family",
              "tests/test_pocket_outbox.py::test_a_forgotten_task_is_not_queued_again")),
    "own_families": Rule(
        "cascade", "Which pairing families the owner marked as their own devices (V1 P-e, `nsf pocket own`): deleted "
        "by unmarking, when a device is linked into the family (v1 F1), and once the family's last device is unpaired "
        "or erased.",
        by=("pocket.server:Store.own", "pocket.server:Store.pair", "pocket.server:Store.expire"),
        test=("tests/test_pocket_following.py::test_unmarking_and_erasing_end_the_following",
              "tests/test_pocket_f1_boundaries.py::test_f1_a_device_linked_into_a_marked_family_does_not_inherit_the_"
              "mark")),
    "push_seen": Rule(
        "expires", "Ids of finishes already announced by a push (task ids), kept two days: a forgotten task's id "
        "stays here until then.",
        by=("pocket.server:Store.expire",),
        test=("tests/test_pocket_push.py::test_forgotten_families_leave_no_push_records",)),
}

INFERENCE = {
    "calls": Rule(
        "scrub", "One row per model call: time, purpose, model, outcome, token counts, latency and the research task's "
        "id. Never prompt or answer text. After every forget of a task (research, knowledge refreshes, a voice "
        "session's research) the calls of every forgotten task keep their numbers and lose its id (matched by its "
        "web_forgotten digest), and the WAL is checkpointed with truncate; the result says when a reader kept old ids "
        "in the `-wal` file. A busy ledger, a busy WAL or a process that died after the commit leaves a record (meta "
        "`forget_cleanup`) that the next forget of any kind and the regular sweep finish; a task forgotten while it "
        "ran is cleared again until its lease has run out, and once more when it notices. Left only: a call such a "
        "run made after its lease, in a process that died, keeps its id until the next forget. A missing file is not "
        "created, and a busy one never fails the forget.",
        columns=("task_id",),
        by=("instance.governance:clear_sidecars", "instance.governance:_clear_ledger",
            "instance.governance:schedule_cleanup", "instance.governance:forgotten_run_cleanup"),
        test=("tests/inference/test_inference_policy.py::test_the_ledger_row_of_a_memory_call_holds_no_text",
              _TASK_IDS, _REACH + "test_a_missing_or_busy_ledger_never_fails_the_forget", _LEDGER_WAL, _CLEANUP,
              _RUN_CLEANUP, _VOICE_SHORT, _LEASE_WINDOW, _SHORT_WAIT)),
}

_MESH = "tests/nervous/mesh/"
EMBODIMENT = {
    "home": Rule(
        "config", "The one home this device embodies: its loopback address, pinned key and fingerprint, this "
        "device's digest and label, the enrolment state and the message counter. Set at enrolment, `revoked` when "
        "the home says so."),
    "allow": Rule(
        "config", "The device owner's allow-list (`nsf nervous mesh allow`): environment kind, a folder of this "
        "device, the highest risk and the levels a home operation may use. Written only by the device's owner."),
    "grants": Rule(
        "gap", "Home-signed copies of the grants naming this device: scope, risk, budget, secret names (never "
        "values). Deleted when the home answers `revoked`; until the device next calls, a revocation or a forget at "
        "home leaves them here (GAPS embodiment_copies_until_next_contact).",
        test=(_MESH + "test_two_instances.py::test_revoked_b_refused",)),
    "skills": Rule(
        "gap", "Home-signed skill copies, procedure records by reference only (the body without its sources). A "
        "rollback, retirement or forget at home drops them at the next sync; until then they stay (GAPS "
        "embodiment_copies_until_next_contact).",
        test=(_MESH + "test_mesh_sync.py::test_rollback_propagates",)),
    "done": Rule(
        "audit", "The id of every request this device started and the digest of its result: at most once, a "
        "request id is never performed twice. Ids and digests only.",
        test=(_MESH + "test_mesh_delegation.py::test_redelivery_does_not_perform_twice",)),
    "queue": Rule(
        "expires", "Results the home could not take while out of reach (the effect, digests, the redacted percept "
        "summary and the verdict), at most 1000 and 7 days; delivered or refused at the next contact, all deleted "
        "on revocation.",
        test=(_MESH + "test_two_instances.py::test_at_most_once_across_a_killed_connection",)),
}

RULES = {"individual": INDIVIDUAL, "artifacts": ARTIFACTS, "webcache": WEBCACHE, "pocket": POCKET,
         "inference": INFERENCE, "embodiment": EMBODIMENT}

# Every row of the individual's `meta` (a key ending in ":" names a family of rows) and what a checkpoint restore or
# rewrite does with it (owner decision 2026-11-30, "Keep current settings"; checkpoints.CARRIED_SETTINGS,
# CARRIED_ROWS): "carried", the copy gets the live file's row when it parses and validates as that setting (else it
# keeps the archive's, and the result says so), a row the live file lacks is removed; "joined", the copy gets the live
# file's marks beside the archive's (learning_gate.carry); "kept", the copy keeps the
# archive's; "removed", the copy never holds it. Who changed each instance setting and each web setting last (deletion_log rows of kind
# `setting` and `web_setting`) is carried with them.
SETTINGS = {
    "config": ("carried in part", "The instance settings. Those the owner may change (`nsf config`: quiet, "
               "consolidation, the ask budget, artifact and imagination switches, ...; and MCS observation, "
               "`mcs_observe`, off when damaged: CARRIED_SETTINGS) are carried one by one with who changed each; those fixed at `nsf init` (lifetime, journal limit, free-space "
               "reserve, temperature limit) cannot differ from the archive's and stay."),
    "webcortex": ("carried", "The web settings: web access, research on its own, Pocket research, the private "
                  "terms, denied domains, tick_admission and every other switch."),
    "webcortex.autonomy": ("carried", "The daily research budgets, prices and thresholds, and the record of who "
                           "turned research on its own on or off, and when."),
    "webcortex.feeds": ("carried", "The owner's RSS and Atom feeds."),
    "voice": ("carried", "The voice settings: audio retention and its lifetime, mode, speech engines, device "
              "consent."),
    "voice_pref:": ("carried", "A Pocket principal's own voice preferences (mode, voice, speed, transcript)."),
    "inference": ("carried", "The answer model's endpoint and settings."),
    "inference:": ("carried", "The memory models' and the vision model's endpoints and settings (embed, rerank, "
                              "vision)."),
    "semantic": ("carried", "The memory settings (memory by meaning, candidates, contradictions)."),
    "semantic_setup": ("carried", "What `nsf setup` wrote to the memory settings, by which it tells the owner's own "
                       "edits: carried with them."),
    "birth": ("kept", "The individual's identity (instance id, birth time, software): the archive's own."),
    "graph_rule_migration": ("kept", "The record of the archive's own graph-rule migration (its graphs)."),
    "mcs_lineage": ("kept", "The id of the last deletion-log row whose removal the MCS rows were brought up to "
                    "(governance.MCS_CHECKED_KEY): a number, nothing forgotten; a restore's replay sets it in the copy."),
    "transcript_repair": ("kept", "Whether the transcripts owe a repair (governance.repair_if_owed): set owed by every "
                          "web forget, done by the next sweep; a restore or rewrite repairs the copy and records it "
                          "done there. State of the file, not a choice; it names nothing forgotten."),
    "forget_cleanup": ("removed", "What the files beside the live file still hold of its forgets: state of those "
                       "files, not a choice; in a copy its salted digests would only confirm a guessed URL. A new "
                       "archive is written without it too."),
    "voice_handoff": ("kept", "A microphone hand-off request, valid for a minute."),
    "webcortex.renders": ("kept", "The day's count of page renders: a budget, like the autonomy ledger, not a "
                          "choice."),
    "sleep": ("carried", "The sleep settings (sleep/config.py): the schedule and the switches; no content of the "
              "owner's."),
    "learning": ("carried", "The learning settings (learning/config.py): the mode, the night's budget, the costs in "
                 "force and the storage caps; no content of the owner's."),
    "nervous": ("carried", "The action settings (nervous/config.py): the stop switch, origins, promotion policy, caps "
                "and regulated fields; no content of the owner's. Carried as it stands even when damaged, so a copy "
                "of an inert row is inert."),
    "learning_gate.anchors": ("joined", "The owner's own value of each setting the agent tunes, from which its drift is "
                              "measured (learning_gate.py): the live file's, field by field; numbers only."),
    "learning_gate.undone": ("joined", "What the owner undid of what the agent learned, by id or kind of place: an "
                             "undo is permanent, so the copy holds the archive's marks and the live file's."),
    "learning_gate.refused": ("joined", "The changes never to make again, written by an undo: a setting or a skill's "
                              "lineage and a direction, a digest of what an undone skill does (skills.contract_of), a "
                              "way of learning, the id of a skill built on one the owner took back, or a skill's "
                              "lineage and the id of an episode the owner took back from it. The copy holds the archive's and the live file's; a mark that names an "
                              "episode goes with it, live and in the copy (nervous/record.purge_orphans; tests/nervous/"
                              "test_typed_skill_refusals.py::test_a_mark_is_carried_by_a_restore_and_goes_with_its_"
                              "episode). For an episode made after the archive the copy marks its class of task instead "
                              "(a digest that names no request): there only the owner puts a skill of it in use."),
    "learning_gate.v2": ("kept", "That the gate's one-time step ran on this file, and its counts: the archive's own, so "
                         "an archive from before the step still gets it."),
    "foresight.mode": ("carried", "Foresight's mode (foresight/config.py): off, observe, shadow or active, as "
                       "{\"mode\": word}; no content of the owner's. A damaged row reads off, and its copy holds none "
                       "(off)."),
    "foresight.salt": ("kept", "The random key of foresight's scope digests (foresight/config.py): the archive's own, "
                       "with which the copy's scope keys were made."),
    "dialogue": ("carried", "The conversation settings (dialogue/config.py): talking, learning and how long what was "
                 "said is kept, and each Pocket family's own talk and learn under the family's digest; no content of "
                 "the owner's. A removed family's switches go with it (dialogue/config.forget_person). Carried whole "
                 "as it stands even when damaged: a damaged row reads as talking and learning off, and so does its "
                 "copy; a family removed after the archive was written has no switches in the restored copy."),
    "rest": ("carried", "The Rest settings (rest/config.py): the switch, the waiting time and the daily limits; no "
             "content of the owner's. A damaged row reads as off."),
}

# Files the product writes that are not SQLite and can hold the owner's text or what was derived from it, by path
# pattern (`<stem>`: the individual's file name without `.sqlite`, beside it). The product writes no log file of its
# own (its messages go to stderr); model weights and the empty lock and wake files hold nothing of the owner.
FILES = {
    "<stem>.websearch/openwebsearch.log": Rule(
        "scrub", "The open-webSearch daemon's output, which can contain the queries made from research questions. "
        "The daemon holds it open for appending for its whole life and nothing but an error message's last lines "
        "reads it. Emptied in place (truncate: the daemon's next line starts the file again) after the commit of "
        "every forget of research, knowledge with refresh tasks, a source or a voice session's research, of a "
        "partner or a camera, and of every forget that leaves a partner's or camera's name no evidence in a "
        "channel (an epoch, an event, a reading, the sweep's expiry: governance._forget_roots); if that fails, at "
        "the next forget or sweep.",
        by=("instance.governance:schedule_cleanup", "instance.governance:clear_sidecars",
            "instance.governance:_empty_search_log", "instance.governance:_forget_roots",
            "webcortex.providers.openwebsearch:log_path"),
        test=(_SEARCH_LOG, _ROOT_SIDECARS)),
    "<stem>.websearch/openwebsearch.pid": Rule("unrelated", "The daemon's pid and start time."),
    "<stem>.checkpoints/checkpoint-*.nsfa": Rule(
        "cascade", "Whole copies of the individual. A forget marks every archive that may hold what it removed "
        "stale: one made stale only by forgets a replay fully repeats is rewritten in place without it, the others "
        "are replaced by `nsf checkpoint rebuild` or pruned; the forget's result says which stay stale. The one "
        "archive a checkpoint of this individual began and did not register (killed in between; its marker names "
        "it) is removed at the next open or sweep (checkpoints.remove_unfinished), as a failed registration removes "
        "its own; every other archive file the registry does not list stays, named in the sweep's and the forget's "
        "results and by `nsf checkpoint list` (gap archives_outside_the_registry). An archive "
        "is a copy of the live file without the clean-up a forget left pending beside it (checkpoints."
        "_without_cleanup: its row is deleted from the snapshot, its pages overwritten and the snapshot vacuumed "
        "before it is packed); the labels every forget leaves can confirm a guessed name, key or URL to whoever "
        "holds the file (gap relabels_confirmable_by_guess).",
        by=("instance.checkpoints:rewrite_stale", "instance.checkpoints:rebuild_stale", "instance.checkpoints:prune",
            "instance.checkpoints:remove_unfinished"),
        test=(_REPLAY_ORDER, "tests/mcs/test_upgrade.py::test_a_kill_at_any_statement_of_the_upgrade_leaves_no_"
              "unregistered_archive_after_the_next_open_or_sweep")),
    "<stem>.checkpoints/.in-progress.<hex>": Rule("unrelated", "The name of the archive a checkpoint is writing "
                                                  "(checkpoints._mark; its absolute path when written into another "
                                                  "folder): a file name, nothing of the individual."),
    "<stem>.checkpoints/.upgrade.lock": Rule("unrelated", "Empty: the lock one upgrade at a time holds "
                                            "(store.UPGRADE_LOCK)."),
    "<stem>.checkpoints/*.nsfa.rewrite": Rule("unrelated", "A rewrite's journal: archive id, hashes, size, counts."),
    ".nsf-partial-*/ (beside an archive)": Rule(
        "expires", "Plain copies of the individual while an archive is made, checked, restored or rewritten: removed "
        "when that ends, and a killed run's folder by the next conversion, prune or console start.",
        by=("archive:partial_dir", "archive:sweep_partials"),
        test=("tests/instance/test_checkpoint_rewrite.py::"
              "test_forgetting_research_unlinks_its_budget_row_in_the_live_db_and_the_rewritten_checkpoint",)),
    "<stem>.webcache.sqlite.corrupt-*": Rule(
        "cascade", "A damaged public cache set aside (with its -wal and -shm) when it was opened: every page it held. "
        "Deleted by every forget's clean-up (the cache is disposable).",
        by=("instance.governance:_drop_cached",), test=(_CORRUPT,)),
    "<stem>.artifacts.sqlite.corrupt-*": Rule(
        "gap", "A damaged artifact store set aside: the bytes and text layers it held, possibly of artifacts "
        "forgotten since. Never deleted: see the gap artifact_store_corrupt_copies.",
        test=(_GAP_TEST,)),
    "<export folder>/.nsf-partial-<hex>": Rule(
        "gap", "An artifact's bytes while `nsf artifact export` writes them: unlinked when the export ends; a killed "
        "export leaves it. See the gap artifact_export_partial_after_kill.",
        test=(_GAP_TEST,)),
    "the file `nsf artifact export` writes": Rule(
        "owner_copy", "The artifact's bytes at the path the owner gave. Only an 'exported' event row records it."),
    "the files `nsf archive`, `nsf graphs export` and `nsf graphfile` write": Rule(
        "owner_copy", "A whole archive of the individual (`nsf archive checkpoint`), or graph bytes and arrays, at "
        "the path the owner gave; not registered as checkpoints, so neither rewritten nor pruned."),
    "<db folder>/voice-selftest/selftest-*.json": Rule(
        "unrelated", "The voice self-test's evidence: the fixed test sentences as the speech engine heard them read, "
        "the principal's label, device facts and timings. No conversation, research or memory.",
        by=("voice.selftest:write_evidence",)),
    "<stem>.console.url": Rule(
        "unrelated", "The console's loopback address with its session token; removed when the console exits.",
        by=("console.cli:_write_url_file",)),
    "<db>.spark-key, pocket TLS and push keys, search provider keys": Rule(
        "unrelated", "Keys and certificates; a search provider's usage file holds counts and a scrubbed last error.",
        by=("webcortex.signing:key_path",)),
    "<db>.resources/": Rule(
        "numbers", "The internal-state and forecast records, idle and audio state: numbers and fixed words, trimmed "
        "to a bounded length. `inflight-<pid>.json` names the activity and the research task of a model call while "
        "it runs (no prompt) and is removed when the process has none left.",
        by=("internal_state:append",)),
    "<db>.worker": Rule("unrelated", "The worker's heartbeat: a host digest, pid and time.",
                        by=("webcortex.scheduler:_beat",)),
    "<stem>.nervous/secrets.json": Rule(
        "config", "The secrets the owner gave action tasks (`nsf nervous secret set NAME`, from standard input): "
        "names and values the owner typed, mode 0600 in a 0700 folder; never in a row, a log or an archive. Only "
        "the owner changes them; a forget does not.",
        by=("nervous.record:secrets_path",)),
    "the SearXNG container's log": Rule(
        "gap", "Docker keeps the container's output (json-file, at most 3 files of 10 MB) in its own data folder; "
        "its access lines can hold the search URLs, queries included. See the gap searxng_container_log.",
        test=(_GAP_TEST,)),
}

GAPS = {
    "embodiment_copies_until_next_contact": Gap(
        tables=(("embodiment", "grants"), ("embodiment", "skills")),
        survives="On a device, the home-signed copies of its grants and skills after the owner revoked the device, "
                 "revoked a grant, or forgot what a skill came from at home: they go when the device next calls its "
                 "home (a revoked device is answered `revoked` and deletes them; a sync drops a skill no longer "
                 "active), not before (NERVOUS SPEC 15.8, D-N8).",
        consequence="A device that never calls again keeps grant scopes (folders, risks, secret names) and skill "
                    "procedures it can no longer use: the home refuses every message of a revoked key, and a device "
                    "performs nothing without its home.",
        fix="A push from the home cannot reach a device that has no listener; deleting the copies after a bounded "
            "silence on the device, or holding none at rest, is the owner's decision (D-N8).",
        size="S: an expiry on the device's copies, or M: no copies at rest",
        by=("nervous.mesh.store:forget_home_copies", "nervous.mesh.sync:apply")),
    "relabels_confirmable_by_guess": Gap(
        tables=(("individual", "forgotten_roots"), ("individual", "web_forgotten"), ("individual", "deletion_log"),
                ("individual", "web_knowledge"), ("individual", "meta"), ("individual", "voice_segments"),
                ("individual", "sleep_agenda"), ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        survives="A relabel is a salted digest of what was forgotten: `partner:#<digest>` and `camera:#<digest>` where "
                 "a forgotten name stood (every scrubbed column, forgotten_roots, deletion_log), the suffix "
                 "` #<digest of the old key>` of a relabelled subject key (web_knowledge and every copy of the key), "
                 "the web tombstones (web_forgotten), the pending clean-up's URL digests (meta forget_cleanup, in "
                 "the live file only, until the clean-up is done: a new archive is written without it and a restore "
                 "or rewrite leaves it out) and the digest of a question asked that started no task (voice_segments "
                 "detail.asks, which goes with the ask when research with that question is forgotten). The salt is "
                 "the instance id, kept in the same file (meta birth).",
        consequence="A person holding the file (or an archive) and guessing a name, a subject key or a URL can confirm "
                    "the guess by computing its digest: the relabel hides what nobody guesses, not what somebody "
                    "suspects.",
        fix="Random labels kept nowhere (a label per forget that no computation can reproduce) would close it, but a "
            "restore matches a copy's names by their digest (checkpoints._scrub_copy, replay_web_forgets) and two "
            "relabelled keys must stay distinct: moving to random labels changes how a restore finds what to remove. "
            "The owner's decision.",
        size="L: the label scheme, its replay and a migration of existing labels"),
    "names_inside_urls_and_domains": Gap(
        tables=(("individual", "web_sources"), ("individual", "web_claims"), ("individual", "web_claim_links"),
                ("individual", "web_knowledge"), ("individual", "voice_segments"), ("individual", "web_monitors"),
                ("webcache", "urls"), ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        survives="A forgotten partner's or camera's name inside a URL or a domain stays as it is: web_sources.url, "
                 "final_url, canonical_url and domain, and the url and domain fields of its flags and provider record "
                 "(metadata); web_claims.source_url, canonical_url and domain, and in its flags the origin keys "
                 "`site:<host>` and `doc:<url>` and the derivation's cites `name:<site label of a host>`; "
                 "web_claim_links.dst (a source node); the url and domain of web_knowledge.sources; the URLs of a "
                 "monitor's baseline (web_monitors.baseline urls); a credited or origin outlet key `name:<the name>` that "
                 "is the site name of a stored source (kept so that the credit still groups with that source); the url and "
                 "domain of a voice reply's cited sources (voice_segments.detail); the public cache's URL rows "
                 "(webcache urls) and a page whose body holds the name only in a URL or another case; the DOI of a "
                 "paper's provider record (web_sources.metadata `doi`, a link such as "
                 "\"https://doi.org/10.1234/zqmay.2020\", read as ordinary text, so a name in lowercase stays "
                 "there, while the claim's flags and a monitor's baseline relabel the same DOI as an identifier); and "
                 "so every "
                 "restored copy and every rebuilt archive. The scrub leaves URLs and domains on purpose: they are a "
                 "source's identity, which a forget of the source (and its replay) looks for.",
        consequence="After forgetting a partner, a source whose address holds the name (`kestrelings.example`) "
                    "still names them, in lower case, until the owner forgets that source too.",
        fix="Forget every source whose URL or domain holds a forgotten name together with the name, or relabel the "
            "address and teach the source forget to find a relabelled one. What to do with such a source is the "
            "owner's decision.",
        size="M: either way, the replay of a source forget must find the address in both forms",
        by=("instance.governance:_flags_scrubber",)),
    "forgotten_research_sources_in_surviving_knowledge": Gap(
        tables=(("individual", "web_knowledge"),),
        survives="A knowledge item that a forgotten task supported but that keeps other support loses the task's "
                 "claims from its supporting and contradicting lists and turns stale, but its source list "
                 "(web_knowledge.sources: URL, title, domain of each source) keeps the forgotten task's sources; "
                 "only a forget of the source itself prunes that list.",
        consequence="The pages a forgotten research task read stay listed, with their titles, as sources of the "
                    "knowledge it shared with other research, live and in every copy.",
        fix="Prune from the source list the sources whose claims all went with the task (a source another remaining "
            "claim cites stays), live and in replay. Whether a forgotten task's sources leave knowledge that other "
            "research still supports is the owner's decision.",
        size="S once decided: the pruning exists for a source forget"),
    "names_without_word_boundaries": Gap(
        tables=(("individual", "pending"), ("individual", "web_claims"), ("individual", "web_entities"),
                ("individual", "web_hypotheses"), ("individual", "web_knowledge"), ("individual", "web_monitors"),
                ("individual", "web_predictions"), ("individual", "web_sources"), ("individual", "web_tasks"),
                ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        survives="A forgotten partner's or camera's name where the product stored it without the word boundaries the "
                 "root scrub matches by, and nothing stored shows them: (1) an attribution line's origin key that "
                 "runs the name into a longer outlet name: \"originally published by Zqkestrel Labs\" is "
                 "`name:zqkestrellabs` in flags[\"origin\"] (an outlet key is the outlet's name lowercased, its "
                 "words run together; the line is the page's, which is not kept). The same key credited by the claim's own "
                 "sentence (\"according to Zqkestrel Labs\") is relabelled `name:<label>labs`; (2) a fragment of the name where a stored excerpt cuts it: the second "
                 "injection finding of a sentence (web_sources.flags) may start inside the name (\"trel says: ignore "
                 "...\"), and a paper's title id, cut at 200 characters, may end inside it; (3) what an outlet key "
                 "keeps of a name with a letter outside a-z: the key drops that letter "
                 "(`Zoë` is `name:zo`, which is also the outlet Zo's key); (4) a name joined to other letters by a "
                 "hyphen (\"Zqmay-based\", \"zqmay-utils\", \"v1-zqrose\"): the scrub counts a hyphen as part of "
                 "a word, so such a name stays wherever text or an identifier writes it, in every table that keeps "
                 "that text (a page's claims and title, a registry record and its statements, their copies in "
                 "questions, knowledge, hypotheses, predictions and the task's objective and checkpoint, and a "
                 "named entity's name); only a claim's subject key and its "
                 "copies (the question terms in its flags, a monitor's subject keys) and a paper's title id, which "
                 "split words at a hyphen, lose it; a record's id (`package:npm:zqmay-utils`, also as a monitor's "
                 "baseline key `record:package:npm:zqmay-utils`) keeps it, and a package \"zqmay-utils\" gives its "
                 "record no spelling of the name to match; (5) a name with a digit written right against it "
                 "(\"Velmora2\"): the scrub counts a digit as part of the word, so the name stays wherever it is "
                 "written so, a claim's subject key and a paper's title id included (and a monitor's finding that "
                 "quotes that id). Every other whole name is relabelled. Pinned live, in the "
                 "restore of an archive taken before the forget and in the restore of the archive rebuilt after it "
                 "(tests/webcortex/test_forget_claim_flags.py, case 1; cases 2 and 3 by the reviewers' probes of "
                 "round 2, case 4 by those of rounds 3 and 5, case 5 by those of round 7).",
        consequence="After the forget, a claim whose page credited, in an attribution line, an outlet whose name "
                    "contains the partner's name keeps it, lowercased and run together with the outlet's other "
                    "words, in its flags; an excerpt may keep the part of the name after its cut; a name written "
                    "with a hyphen or a digit joining it to other characters stays as written.",
        fix="(1) Relabel the root's normalised form wherever it occurs inside an origin key: without word boundaries "
            "that also rewrites other outlets' keys that merely contain the letters (`ann` in `name:annals`) and "
            "changes which claims group with which sources; or keep the attribution line's words with the claim. "
            "(2) Cut an excerpt at word boundaries, which changes what an injection finding quotes. (4) Count a "
            "hyphen as a word boundary for the name, which also rewrites hyphenated "
            "words that merely contain it (\"may-be\" for a partner named May). (5) Count a digit as a word "
            "boundary for the name, which also rewrites a product or code named with it (\"Velmora2\" of a "
            "partner named Velmora). The owner's decision.",
        size="S once decided",
        by=("webcortex.claims:_name_key", "instance.governance:_credited_runs", "webcortex.safety:_excerpt")),
    "names_in_lowercase_or_decomposed_text": Gap(
        tables=(("individual", "pending"), ("individual", "web_claims"), ("individual", "web_monitors"),
                ("individual", "web_sources"), ("individual", "web_tasks"),
                ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        survives="A forgotten partner's or camera's name written in a spelling the root scrub does not match: (1) all "
                 "in lowercase where the name was taught with capitals: a paper titled \"notes by velmora lee on "
                 "cells\" keeps \"velmora\" in its title (its source's and its claims'), in its statement, "
                 "in the task's checkpoint, in its title id (a claim's flags, a monitor's "
                 "baseline key) and in a monitor's finding that quotes that key (the question it puts to the owner). "
                 "Ordinary text is matched only in the name's written forms (web_sources says which and why), and a "
                 "title id follows its title's own case; (2) with its accents written as separate characters "
                 "(Unicode's decomposed form: \"i\" followed by a combining accent where the owner taught \"í\" as "
                 "one character), or taught so and written as one: the scrub compares characters, so such a name is "
                 "never relabelled where it is written so (a paper's title, its statement, and with a name taught "
                 "decomposed also the statement's subject key). Both seen by the reviewers' probes of round 7 and "
                 "round 8's in a paper's title; so every restored copy and every rebuilt archive.",
        consequence="After the forget, a paper whose title writes the partner's name all in lowercase, or a text "
                    "writing it with separate accents, still names them, live and in every copy, and a monitor may "
                    "report a change under a key that holds the name.",
        fix="(1) Match the name in any case in a paper's title and its title id, which also rewrites a common word "
            "equal to the name (\"may\" for a partner named May) in every title: the owner's decision. (2) Compare "
            "the name and the text in one Unicode form (composed) when matching, rewriting a text that holds the "
            "name in that form.",
        size="(1) S once decided; (2) M: the scrub, the key forms and every copy compared with them read one form",
        by=("instance.governance:name_forms", "instance.governance:_scrubber")),
    "forgotten_source_addresses_in_other_pages": Gap(
        tables=(("individual", "web_sources"), ("individual", "web_claims"), ("individual", "web_claim_links"),
                ("individual", "web_knowledge"), ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        survives="forget_source by domain or by address removes the source's own rows, not another page's record of "
                 "it: a page whose canonical URL is on the forgotten host keeps it (web_sources.canonical_url, "
                 "web_claims.source_url and canonical_url, web_claim_links.dst, the url of its entry in "
                 "web_knowledge.sources), and claims keep its origin keys in flags[\"origin\"]: `site:<host>` for "
                 "such a canonical URL and `doc:<the forgotten page's address, path included>` for a near-identical "
                 "copy of it (claims.document_origins). Seen at the default settings, live and in a copy restored from "
                 "an archive taken before the forget (the replay removes what the live forget removed, no more).",
        consequence="After forgetting a source, its host, and for a copied story its full address, stay readable in "
                    "the records of the pages that copied or pointed to it, as long as their research is held.",
        fix="Let the source forget also find and relabel (or drop) another page's canonical URL and origin keys that "
            "name the forgotten host or address, live and in replay_web_forgets; an origin key so relabelled must "
            "still group the copies it grouped. Whether such pages go with the source is the owner's decision.",
        size="M: the source forget's search, its replay and the grouping's keys"),
    "forgotten_host_named_in_statements": Gap(
        tables=(("individual", "web_claims"), ("individual", "web_knowledge"), ("individual", "web_tasks"),
                ("individual", "web_feedback"), ("individual", "web_predictions"), ("individual", "web_claim_links"),
                ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        survives="A host's name written inside a statement (\"..., the Zqhostlabel desk reports.\") by pages of other "
                 "hosts survives forget_source of that host's domain: in the claims' text and key, the knowledge "
                 "item's key and statement (`compiler version zqhostlabel zqkestrel`), web_feedback.key, "
                 "web_predictions.criteria, web_claim_links.detail, and the stored task's checkpoint and report "
                 "(web_tasks.checkpoint, result). A source forget matches addresses, never words of a statement. Seen "
                 "at the default settings with the real orchestrator on local fixture pages, live and restored alike.",
        consequence="Forgetting a source by its domain does not forget the name it goes by: other pages' statements "
                    "that quote it, and the knowledge built from them, keep it.",
        fix="Either say plainly that a source forget removes the source and not its name, or scrub the host's label "
            "out of statements, keys and task reports as the root scrub does for a partner (which would change "
            "keys, and so the identity of knowledge items, as a partner forget does). The owner's decision; the "
            "repair belongs to the follow-up lane on the governance scrub.",
        size="M-L: a label scrub over statements and keys, and its replay"),
    "artifact_store_corrupt_copies": Gap(
        tables=(("files", "<stem>.artifacts.sqlite.corrupt-*"),),
        survives="A damaged artifact store renamed aside (artifacts/store.py Sidecar._quarantine) keeps every "
                 "artifact's bytes and text layers it held, also of artifacts forgotten since; no forget looks at it.",
        consequence="A forgotten artifact's bytes can stay on disk beside the individual indefinitely.",
        fix="Not deleted by a forget, unlike the public cache's copies: the artifact store is not disposable, so a "
            "damaged copy may be the only remaining copy of the owner's files, kept for recovery. The owner decides "
            "between deleting it at the next forget, or listing it in `nsf doctor` with a command to delete it.",
        size="S once decided"),
    "archives_outside_the_registry": Gap(
        tables=(("files", "<stem>.checkpoints/checkpoint-*.nsfa"),),
        survives="An archive in the checkpoint folder that this individual's registry does not list is not reached "
                 "by a forget: one moved in with the folder (the registry holds the old paths), the newer archives "
                 "after a restore is swapped in, the archive of a schema-22 file after a rollback to the owner's own "
                 "copy, another individual's of the same name stem, one copied in by hand, one software before "
                 "schema 22 wrote and did not register, and one killed after its marker was cleared and before the "
                 "transaction registering it committed. Also an archive a checkpoint into another folder (`--dir`) "
                 "began and did not register: its marker, kept in the individual's own folder, names it at the next "
                 "open or sweep (`unfinished_archives_elsewhere`), and nothing outside that folder is removed.",
        consequence="What was forgotten stays in those files until the owner deletes them; nothing deletes them on "
                    "the owner's behalf, as they may be the only copy of something the owner wants.",
        fix="Named, never deleted: the sweep's and every forget's result (`archives_not_in_registry`) and `nsf "
            "checkpoint list` (on stderr) list them with checkpoints.NOT_IN_REGISTRY; no command adopts an archive "
            "into a registry, so the owner unpacks one with `nsf archive unpack` or deletes it. An adopt command is "
            "the owner's decision.",
        size="S for an adopt command"),
    "readable_after_forgetting_research": Gap(
        tables=(("individual", "voice_segments"),),
        survives="After research is forgotten, a conversation can still show: (1) while an earlier task with the same "
                 "question is still held (created before the line was written), the line of a list of recent "
                 "research naming that question with its status, the spoken sentence saying it, a forget or "
                 "remember confirmation quoting it with its \"Not done\", a clarification quoting it, and an ask "
                 "of it that started no task: by design, they are that task's too, and go when the last such task "
                 "is forgotten; (2) a follow-up question rewritten from the forgotten question (\"Is that version "
                 "secure?\" -> \"Is numpy 2.5.5 secure?\"): it is a new task with its own question, and stays with "
                 "its answer until it is forgotten; (3) the owner's own lines that do not quote the question "
                 "(\"forget that research\", \"go on\", \"no\" to a forget, \"what have I been researching?\") and "
                 "the replies to them that name nothing (\"Continuing where I stopped.\", \"I forgot that "
                 "research...\"); (4) on a client, what it already received before the forget (an open session's "
                 "screen, the events a poll returned, speech already played): the hub drops the rest at its next "
                 "request, and nothing it hands out after the forget shows that research; (5) an ask of the question "
                 "that started no task (a refusal, a declined confirmation) whose reply is written in the moment "
                 "after research with that question was forgotten: the question was said again after the forget, "
                 "and it goes when research with that question is forgotten next.",
        consequence="The owner can be told exactly what stays: lines that are still another held task's, a "
                    "rewritten follow-up that is its own research, the owner's own words that quote nothing, and "
                    "what a device already showed.",
        fix="(1) and (2) are the rule the owner decided (the last task with a question takes its lines; a new "
            "question is new research); (3) quotes nothing forgotten; (4) cannot be reached from the individual. "
            "Changing any of them is the owner's decision.",
        size="by design: nothing to fix unless the owner decides otherwise"),
    "artifact_export_partial_after_kill": Gap(
        tables=(("files", "<export folder>/.nsf-partial-<hex>"),),
        survives="A killed `nsf artifact export` leaves the artifact's bytes in a hidden `.nsf-partial-<hex>` file in "
                 "the folder the owner exported to; archive.sweep_partials removes only folders it can attribute.",
        consequence="A copy of an artifact the owner later forgets can stay in that folder.",
        fix="Write the partial inside a marked `.nsf-partial-*` folder (archive.partial_dir) so sweep_partials can "
            "attribute and remove it; the export folder is the owner's, so only the product's own partial may go.",
        size="S: about 10 lines and a test"),
    "searxng_container_log": Gap(
        tables=(("files", "the SearXNG container's log"),),
        survives="Docker's json-file log of the SearXNG container (up to 30 MB, rotated by size, not by time) can "
                 "hold search URLs with their queries, made from research questions; it lives in Docker's data "
                 "folder, outside the product's files, and no forget reaches it.",
        consequence="A forgotten question's query can stay in Docker's log until enough later output rotates it out.",
        fix="Start the container with `--log-driver none` (or a log level that writes no request line) in "
            "providers/searxng.py; existing logs go only when the container is recreated. Changing how the "
            "container runs is the owner's call (deploy and docker are outside this lane).",
        size="S: one option and a container recreate"),
}


def resolve(name):
    """The object a "module:qualname" reference names (module relative to the neuroscifi package)."""
    module, _, qualname = name.partition(":")
    found = importlib.import_module(f"neuroscifi.{module}")
    for part in qualname.split("."):
        found = getattr(found, part)
    return found


def _cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def _names(values):
    return "<br>".join(f"`{v}`" for v in values) if values else "-"


def document():
    """docs/mcs/FORGET_RULES.md, generated from RULES and GAPS."""
    out = [
        "# Forget rules",
        "",
        "Generated from `src/neuroscifi/instance/forget_rules.py` by "
        "`python -m neuroscifi.instance.forget_rules > docs/mcs/FORGET_RULES.md`. Do not edit by hand: "
        "`tests/instance/test_forget_rules.py` fails when this file differs from what the registry generates.",
        "",
        "Every table of every SQLite file the product owns has exactly one rule saying what a forget does to it. A "
        "table without a rule, or a rule without a table, fails the tests by name, so a new table cannot be added "
        "without deciding this. Functions are named `module:qualname` under `src/neuroscifi/`; \"replay\" is what a "
        "checkpoint restore or rewrite does to its copy (`instance/checkpoints.py` `_replay`).",
        "",
        "## Kinds",
        "",
        "| kind | meaning |",
        "|---|---|",
        *(f"| {kind} | {_cell(meaning)} |" for kind, meaning in KINDS.items()),
        "",
        "## Count",
        "",
        "| database | tables | " + " | ".join(KINDS) + " |",
        "|---|---|" + "---|" * len(KINDS),
    ]
    for database, rules in RULES.items():
        counts = [sum(1 for r in rules.values() if r.kind == kind) for kind in KINDS]
        out.append(f"| {database} | {len(rules)} | " + " | ".join(map(str, counts)) + " |")
    for database, rules in RULES.items():
        out += ["", f"## {database}", "", _cell(DATABASES[database]), "",
                "| table | rule | implemented by | pinned by | notes |", "|---|---|---|---|---|"]
        for table, rule in rules.items():
            kind = rule.kind + (f" ({', '.join(rule.columns)})" if rule.columns else "")
            done = _names(rule.by) + (f"<br>replay: {_names(rule.replay)}" if rule.replay else "")
            out.append(f"| `{table}` | {_cell(kind)} | {done} | {_names(rule.test)} | {_cell(rule.why)} |")
    out += ["", "## Settings a restore carries", "",
            "Every row of `meta` in the individual's file and what a checkpoint restore or rewrite does with it "
            "(`instance/checkpoints.py` `CARRIED_SETTINGS`, `CARRIED_ROWS`): carried, the copy gets the row the "
            "live file holds now (a row the live file lacks is removed); joined, the copy gets the live file's marks "
            "beside the archive's; kept, the copy keeps the archive's. Who "
            "changed each instance and web setting last is carried with it. A key ending in `:` names a family.", "",
            "| row | restore | what it is |", "|---|---|---|",
            *(f"| `{key}` | {carried} | {_cell(why)} |" for key, (carried, why) in SETTINGS.items())]
    out += ["", "## files", "",
            "Files the product writes that are not SQLite and can hold the owner's text or what was derived from it. "
            "The product writes no log file of its own (its messages go to stderr).", "",
            "| file | rule | implemented by | pinned by | notes |", "|---|---|---|---|---|"]
    for name, rule in FILES.items():
        out.append(f"| `{_cell(name)}` | {_cell(rule.kind)} | {_names(rule.by)} | {_names(rule.test)} | "
                   f"{_cell(rule.why)} |")
    out += ["", "## Gaps", "",
            "What a forget leaves today that it should not. None is fixed by this registry; each proposed fix is a "
            "separate change, and those marked as decisions are the owner's. A gap is closed or added only by "
            "changing `GAPS` and the list the test pins. Database `files` names a file of the table above.", ""]
    for name, gap in GAPS.items():
        out += [f"### {name}", "",
                "- Tables: " + ", ".join(f"`{table}` ({database})" for database, table in gap.tables),
                f"- What survives: {gap.survives}",
                f"- Consequence: {gap.consequence}",
                f"- Proposed fix: {gap.fix}",
                f"- Size: {gap.size}", *([f"- Code: {_names(gap.by)}"] if gap.by else []), ""]
    return "\n".join(out)


if __name__ == "__main__":
    print(document(), end="")
