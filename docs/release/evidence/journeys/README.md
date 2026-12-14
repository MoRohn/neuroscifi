# v1 acceptance journeys: evidence

Written by `python -m neuroscifi.acceptance.journeys docs/release/evidence/journeys` (lane j1). Every run is **simulated: stand-in model**: a throwaway individual, synthetic sources on fixture hosts (`.example`), and the repository's deterministic stand-in for the answer model. No live model was called, nothing left the machine.

The answer key (`src/neuroscifi/acceptance/journeys/updates.py`) was written before the journeys were run and is held by the checker; the product never reads it. A cell is *met* only when the check held on that seed; a failing check is reported with its evidence in the JSON file, never weakened.

## A, "What changed for my project?"

`journey_a.json`, seeds 20260519, 1, 2, 3, 4 (22 s). Met on every seed: 2 of 24.

| assertion | 20260519 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| pocket_question_queued | met | met | met | met | met |
| report_is_sourced | met | met | met | met | met |
| one_project_fact_accepted | met | met | met | **not met** | met |
| right_work_identified | met | met | met | **not met** | met |
| counts_equal_key | **not met** | **not met** | **not met** | **not met** | **not met** |
| counts_recomputable | met | met | met | **not met** | met |
| only_dependent_revised | **not met** | **not met** | **not met** | **not met** | **not met** |
| prior_conclusion_is_the_premise | **not met** | **not met** | **not met** | **not met** | **not met** |
| decisive_passage_cited | **not met** | **not met** | **not met** | **not met** | **not met** |
| confirmed_and_context_unchanged | met | met | met | **not met** | met |
| copy_counted_once | **not met** | met | met | **not met** | **not met** |
| near_match_not_used | met | met | met | **not met** | met |
| stale_does_not_supersede | met | **not met** | **not met** | **not met** | met |
| moment_counts | **not met** | **not met** | **not met** | **not met** | **not met** |
| nothing_sent | met | met | met | **not met** | met |
| forget_changes_answer | met | **not met** | met | **not met** | met |
| forget_names_uncertain | **not met** | met | **not met** | **not met** | **not met** |
| control_irrelevant_answer_unchanged | met | met | met | **not met** | met |
| control_irrelevant_counted | **not met** | **not met** | **not met** | **not met** | **not met** |
| control_project_right_work | met | met | met | **not met** | met |
| control_project_decisive | met | met | **not met** | **not met** | **not met** |
| control_project_counts | **not met** | **not met** | **not met** | **not met** | **not met** |
| control_withheld_no_revision | met | **not met** | **not met** | **not met** | met |
| control_withheld_counts | **not met** | **not met** | **not met** | **not met** | **not met** |

Planted updates against the key (found = became a classed source; classed right = the class equals the key's; false alarm = an update the key does not count as changing or confirming, or a page the key does not hold, classed as one):

| seed | planted | found | classed right | false alarms |
|---|---|---|---|---|
| 20260519 | 18 | 5 | 3 | 0 |
| 1 | 13 | 7 | 5 | 0 |
| 2 | 18 | 6 | 5 | 1 |
| 3 | - | - | - | - |
| 4 | 20 | 5 | 3 | 0 |

## B, "Update the report and leave my other work alone"

`journey_b.json`, seeds 20260519, 1, 2, 3, 4 (15 s). Met on every seed: 15 of 18.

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
| unrelated_files_identical | met | met | **not met** | met | met |
| generated_apart_from_evidence | met | met | met | met | met |
| grant_withdrawn_nothing_written | **not met** | **not met** | **not met** | **not met** | **not met** |
| grant_withdrawn_explained | **not met** | **not met** | **not met** | **not met** | **not met** |
| nothing_sent | met | met | met | met | met |

## C, "You've done this before. Can you do it again?"

`journey_c.json`, seeds 20260519, 1, 2, 3, 4 (3 s). Met on every seed: 13 of 13.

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

`journeys_together.json`, seeds 20260519, 1, 2, 3, 4 (34 s). Met on every seed: 0 of 10.

| assertion | 20260519 | 1 | 2 | 3 | 4 |
|---|---|---|---|---|---|
| a_reached_the_answer | met | met | met | **not met** | met |
| updates_counted | **not met** | **not met** | **not met** | **not met** | **not met** |
| affect_project | **not met** | met | **not met** | **not met** | **not met** |
| changes_recommendation | **not met** | **not met** | **not met** | **not met** | **not met** |
| draft_revised | met | met | met | **not met** | met |
| edits_intact | met | met | met | **not met** | met |
| nothing_sent | met | met | met | **not met** | met |
| uncertain_named | **not met** | met | met | **not met** | **not met** |
| b_on_same_individual | **not met** | **not met** | **not met** | **not met** | **not met** |
| c_on_same_individual | **not met** | **not met** | **not met** | **not met** | **not met** |

## Recordings

`recording-a.json` and `recording-b.json`: the brief's seed (20260519), the ordered Presence states from `presence/aggregator.derive()` in the form of `tests/presence/fixtures/sequences.json`, with what was shown at each step. Paths, hosts and names are synthetic; marked "simulated: stand-in model".
