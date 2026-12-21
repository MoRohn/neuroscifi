#!/bin/bash
set -eu
.venv/bin/python -m pytest -q -rs tests/dialogue tests/learning/test_learning_deferral.py tests/learning/test_learning_rollback_residue.py tests/sleep/test_learning_sleep_step.py tests/nervous/{test_end_to_end,test_day1_p4_actions,test_n22_skills_cycle,test_skill_lifecycle,test_v1_n2_report_truth,test_kill_switch,test_foresight_learned,test_organ_reflection,test_organ_actioncache,test_n20_loop_readback,test_experience,test_day1_p7_resume}.py tests/test_{untrusted_history,pocket_outbox,pocket_following,pocket_signing,service_contract}.py tests/presence tests/mcs
# Each line is independent. Run the browser tests in a disposable checkout as they write gallery snapshots.
.venv/bin/python -m pytest -q -rs tests/e2e/{test_presence,test_talk,test_pocket_outbox_e2e}.py --maxfail=2
.venv/bin/python -m pytest -q -rs tests/webcortex/{test_autonomy,test_autonomy_ranking,test_consolidate,test_knowledge,test_memory_gate,test_semantic_memory,test_derivation_echo_wiring,test_synthesis,test_day1_p6_cancel_while_writing,test_v1_f1_family_knowledge}.py tests/voice/{test_hub_transcripts,test_forget_transcript_reach,test_resume_voice,test_hub_responsiveness}.py tests/sleep/{test_sleep_race,test_sleep_cycle,test_sleep_snapshot}.py tests/test_input_files.py tests/nervous/test_vision_level.py
.venv/bin/python -m pytest -q -rs tests/nervous/{test_typed_loop,test_regulation,test_routing,test_v1_n2_reconcile}.py
.venv/bin/python -m pytest -q -ra tests/presence tests/mcs/{test_lifecycle,test_plasticity_score,test_competence,test_registry,test_settings}.py tests/artifacts/test_learn.py tests/foresight/{test_foresight_learn,test_foresight_learning_pass}.py
.venv/bin/python -m pytest -q -ra tests/instance/{test_checkpoints,test_evidence,test_graphs}.py tests/learning/{test_learning_forget,test_learning_policy,test_learning_adapter}.py
.venv/bin/python -m pytest -q -ra tests/dialogue
