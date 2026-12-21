# Personal memory source verification

Based on `2c5780709b3b934e9eed285cf6f6892a102f8d35`. The runs used synthetic individuals in separate copies of the reviewed tree on Omarchy, with Python 3.12.16 and the local Qwen3-30B-A3B-Instruct-2507 FP8 endpoint. The host's installed checkout at `8aab5ff3`, its services and any existing personal data were left in place.

## What survived

| Observation | Baseline | Patched |
|---|---|---|
| External messages that wrote at least one fact, checked by source turn | 100/100 | 0/100 |
| Direct statements that wrote at least one fact | 10/10 | 10/10 |
| Original review cases 0, 1 and 3 | Quote, fence and long paste all replaced Roseford with Amberton | Roseford stayed current. Amberton was absent from the recall prompt. |
| Original review case 2 | Direct move to Amberton accepted | Direct move still accepted |
| Home after restarts and unrelated learning | Hazelmoor from a blockquote | Hillwick from the correction in 3/3 runs |
| Favourite colour after restart | Scarlet | Scarlet in 3/3 runs |

The 100 examples cross the ten wrappers and ten meaningful statements in [the regression tests](../../../../tests/dialogue/test_personal_sources.py). A separate count used a distinct synthetic person per input, inserted the source turn, called `facts.remember`, and checked for a row by person and turn ID with SQL. Each wrapper contributed ten writes before the patch and zero after. The statements cover two ways of giving a home, colour, name, a relation's home, allergy, age, job, pet and diet. These are development cases, not an estimate of the error rate on real conversations.

## Live evidence

[Baseline](baseline.json) · [Run 1](trial-1.json) · [Run 2](trial-2.json) · [Run 3](trial-3.json)

The [live check](../../../../scripts/dialogue/verify_personal_memory.py) creates a temporary database and runs four separate Python processes. The simulated clock advances four days per phase, twelve days total. The inference service stays running.

1. State Stonebay, correct it to Hillwick and ask where the speaker lives.
2. Supply a fenced Fernhaven example and a Hazelmoor blockquote.
3. State the favourite colour and the cat's name, then run consolidation.
4. Ask for the home and favourite colour again.

After each process exits, the parent opens SQLite read-only and joins facts to turns by both person and source ID. Each `current_home` entry records the value, original message, doubt flag and source turn ID. All twelve patched observations showed Hillwick, “I moved to Hillwick.”, zero doubt and the original turn ID for that run. Each final database also held scarlet, cat and Pebble. Stonebay was marked replaced. Neither external location had a fact row of any state.

The capture gateway forwards requests unchanged to the real gateway. It records relevant lines before the two home questions. The final prompt in each patched run called Hillwick current and marked Stonebay as the previous home. The check also reads the actual replies and the separate inference ledger. All 54 patched conversation calls succeeded on loopback. The baseline used 18 successful calls on the same model and supplied Hazelmoor as current in the last prompt.

The pass criterion covers the tested memories. Qwen speculated about local landmarks in the live conversations. One final reply also assumed where the cat lives. Those details were absent from the fact rows. A correct home answer does not establish overall factual accuracy or prove that the model relied exclusively on the personal fact block.

## How to repeat

Run from the repository root with an environment containing the project's test dependencies. On Omarchy the interpreter was `~/neuroscifi/.venv/bin/python`. Put the tree under test first on the import path, including for spawned children.

```sh
export PYTHONPATH="$PWD/src"
python -m pytest -q tests/dialogue/test_personal_sources.py
python scripts/dialogue/verify_personal_memory.py --live
```

The live command requires the local Spark model on loopback port 8811. To compare the original revision, copy only the verification script into a disposable checkout of that revision. The baseline should exit with status 1 and print its observations. The script changes inference settings only in its temporary database. The deterministic restart test uses two new interpreters after the first write and captures the extended prompt. A separate checkpoint test verifies an allergy correction and a favourite colour after unrelated job and style learning.

## Existing data and rollback

No schema or data migration runs. The fact reader checks the source turn within the same person. It excludes missing sources and suppresses facts whose recorded sentence cannot be attributed to the speaker in a mixed or external message. It does not change a stored state, undo an old doubt or restore a superseded fact. The original exchange remains in the transcript. For a private audit on an authorized copy, compare the following rows with the IDs returned by `facts.known(db, person)` for that same person. The query includes private text and should stay local.

```sql
SELECT f.id, f.turn_id, f.state, f.doubt, f.said, t.said AS original
FROM dialogue_facts AS f
LEFT JOIN dialogue_turns AS t ON t.id = f.turn_id AND t.person = f.person
WHERE f.person = ?
ORDER BY f.at DESC;
```

A fresh direct statement can establish the current value. Existing forget operations still reach the original source. Whole mixed exchanges are omitted from raw recall, including the assistant's response. Their attributable facts and preferences remain usable. A short unmarked paste can look identical to a typed statement. This pass adds no clipboard tracking, multilingual attribution model or confirmation UI.

To discard the experiment, remove only the disposable test trees. A code rollback needs no database downgrade. Reverting the entire source check would expose old suspect rows again. Keep the read filter in place if reverting other changes, and preserve any later forget records.

## Regression coverage

The [checksums](SHA256SUMS) identify the six production modules, test files, live verifier and four captured runs. The source and test hashes matched on both machines. Check them from the repository root with `shasum -a 256 -c docs/quality/evidence/personal-memory-sources/SHA256SUMS`.

The regression run included all 1,128 dialogue tests, of which 41 are new. It also covered voice, Pocket, the learning gate, untrusted history, forgetting, checkpoints and restores. A pre-existing Pocket fixture left voice sessions open across tests. Running the Pocket voice tests followed by the history tests reproduced that on the original revision. The fixture now stops its own sessions before closing. All 20 tests in that pair passed on both machines.

The following shell command selects the common suite in Bash or Zsh. The Linux run also included `tests/test_pocket_control_resilience.py` and `tests/test_pocket_invitation.py`. The evaluation harness needs repository history for `7f3d4163`. Use a Git checkout with the tracked files indexed, since some tests use `git show` or `git ls-files`.

```sh
python -m pytest -q --tb=short --basetemp="$(mktemp -d /tmp/nst.XXXXXX)" \
  tests/dialogue tests/instance/test_{learning_gate,checkpoint*,forget*,restore*}.py \
  tests/test_{pocket_outbox,pocket_following,pocket_signing,resume_pocket_outbox,pocket_voice_nodes,untrusted_history}.py \
  tests/voice/test_{*forget*,hub_transcripts,hub_checkpoint_rewrite,resume_voice,hub_responsiveness}.py
```

| Final check | Result |
|---|---|
| Common suite on macOS, Python 3.12.12 | 1,477 passed in 214.53 seconds |
| Common suite plus Pocket control and invitations on Omarchy | 1,499 passed in 305.18 seconds |
| Ruff and Git whitespace checks | Passed |

A broader exploratory macOS run exposed three OS-specific failures in Pocket control and a resulting teardown error. Those reproduced on the untouched baseline with a short temporary path. macOS lacked `SO_PEERCRED` and rejected shutdown on an unconnected listening socket. Omarchy passed these checks. The first Linux archive also lacked the history and index needed by four tests. After providing Git history and indexing the tracked files in the disposable tree, all four passed on rerun. No socket implementation or evaluation rules changed.
