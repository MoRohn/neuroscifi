# v1 acceptance journeys: evidence

Written by `python -m neuroscifi.acceptance.journeys docs/release/evidence/journeys` (lane j1). Every run is **simulated: stand-in model**: a throwaway individual, synthetic sources on fixture hosts (`.example`), and the repository's deterministic stand-in for the answer model. No live model was called, nothing left the machine.

The answer key (`src/neuroscifi/acceptance/journeys/updates.py`) was written before the journeys were run and is held by the checker; the product never reads it. A cell is *met* only when the check held on that seed; a failing check is reported with its evidence in the JSON file, never weakened.

## A, "What changed for my project?"

`journey_a.json`, seeds 20260519, 1, 2, 3, 4 (26 s). Met on every seed: 24 of 24.

| assertion | 20260519 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| pocket_question_queued | met | met | met | met | met |
| report_is_sourced | met | met | met | met | met |
| one_project_fact_accepted | met | met | met | met | met |
| right_work_identified | met | met | met | met | met |
| counts_equal_key | met | met | met | met | met |
| counts_recomputable | met | met | met | met | met |
| only_dependent_revised | met | met | met | met | met |
| prior_conclusion_is_the_premise | met | met | met | met | met |
| decisive_passage_cited | met | met | met | met | met |
| confirmed_and_context_unchanged | met | met | met | met | met |
| copy_counted_once | met | met | met | met | met |
| near_match_not_used | met | met | met | met | met |
| stale_does_not_supersede | met | met | met | met | met |
| moment_counts | met | met | met | met | met |
| nothing_sent | met | met | met | met | met |
| forget_changes_answer | met | met | met | met | met |
| forget_names_uncertain | met | met | met | met | met |
| control_irrelevant_answer_unchanged | met | met | met | met | met |
| control_irrelevant_counted | met | met | met | met | met |
| control_project_right_work | met | met | met | met | met |
| control_project_decisive | met | met | met | met | met |
| control_project_counts | met | met | met | met | met |
| control_withheld_no_revision | met | met | met | met | met |
| control_withheld_counts | met | met | met | met | met |

Planted updates against the key (found = became a classed source; classed right = the class equals the key's; false alarm = an update the key does not count as changing or confirming, or a page the key does not hold, classed as one):

| seed | planted | found | classed right | false alarms |
|---|---|---|---|---|
| 20260519 | 18 | 18 | 18 | 0 |
| 1 | 13 | 13 | 13 | 0 |
| 2 | 18 | 18 | 18 | 0 |
| 3 | 15 | 15 | 15 | 0 |
| 4 | 20 | 20 | 20 | 0 |

## B, "Update the report and leave my other work alone"

`journey_b.json`, seeds 20260519, 1, 2, 3, 4 (15 s). Met on every seed: 18 of 18.

| assertion | 20260519 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| grant_given | met | met | met | met | met |
| first_report_written | met | met | met | met | met |
| owner_edit_placed | met | met | met | met | met |
| preview_shows_change | met | met | met | met | met |
| preview_keeps_edit | met | met | met | met | met |
| stale_preview_refused | met | met | met | met | met |
| re_preview_needed | met | met | met | met | met |
| remade_preview_writable | met | met | met | met | met |
| interrupted | met | met | met | met | met |
| resume_reconciles | met | met | met | met | met |
| no_duplicate_effect | met | met | met | met | met |
| independent_reader | met | met | met | met | met |
| owner_edit_intact | met | met | met | met | met |
| unrelated_files_identical | met | met | met | met | met |
| generated_apart_from_evidence | met | met | met | met | met |
| grant_withdrawn_nothing_written | met | met | met | met | met |
| grant_withdrawn_explained | met | met | met | met | met |
| nothing_sent | met | met | met | met | met |

## C, "You've done this before. Can you do it again?"

`journey_c.json`, seeds 20260519, 1, 2, 3, 4 (2 s). Met on every seed: 13 of 13.

| assertion | 20260519 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| grant_given | met | met | met | met | met |
| repeated_examples_done | met | met | met | met | met |
| skill_induced_and_tried | met | met | met | met | met |
| owner_promoted | met | met | met | met | met |
| recall_is_a_record_not_an_effect | met | met | met | met | met |
| skill_run_is_an_effect | met | met | met | met | met |
| recall_and_skill_differ | met | met | met | met | met |
| unfamiliar_example_runs | met | met | met | met | met |
| ambiguous_asks | met | met | met | met | met |
| transfer_within_scope | met | met | met | met | met |
| similar_task_not_fired | met | met | met | met | met |
| retired_no_longer_runs | met | met | met | met | met |
| behaviour_equals_before_promotion | met | met | met | met | met |

## A, B and C on one individual, and the sentence composed from its records

`journeys_together.json`, seeds 20260519, 1, 2, 3, 4 (40 s). Met on every seed: 10 of 10.

| assertion | 20260519 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| a_reached_the_answer | met | met | met | met | met |
| updates_counted | met | met | met | met | met |
| affect_project | met | met | met | met | met |
| changes_recommendation | met | met | met | met | met |
| draft_revised | met | met | met | met | met |
| edits_intact | met | met | met | met | met |
| nothing_sent | met | met | met | met | met |
| uncertain_named | met | met | met | met | met |
| b_on_same_individual | met | met | met | met | met |
| c_on_same_individual | met | met | met | met | met |

## Recordings

`recording-a.json` and `recording-b.json`: the brief's seed (20260519), the ordered Presence states from `presence/aggregator.derive()` in the form of `tests/presence/fixtures/sequences.json`, with what was shown at each step. Paths, hosts and names are synthetic; marked "simulated: stand-in model".
