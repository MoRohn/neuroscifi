# Reproducing the conversations

All turns are synthetic. No consented conversation records or independent participants were available. Collecting examples from a real individual's database would defeat the privacy test. The live model used new, temporary databases on the local Spark. The browser, interruption and storage suites are separate checks with fixtures.

## Versions and conditions

- The changing code started on a clean tracked [91269ee5](https://github.com/MoRohn/neuroscifi/commit/91269ee5b31876830d4788ba18f89ff3182068c4), package 1.1.1. The pre-existing journey review was kept separately. [Development](dev.json) and [held](held.json) scenarios were frozen before tuning. The held file's SHA-256 is `d901de45ec3e8820492b642c8550f567918efaaf51561c5ff604f28aebb20f4c`. Dev was `6b6f3cf41593f86618e6254b7b6d6cc11a0554f820972ed6096d675ad147f8c5`. See [manifest](SHA256SUMS).
- Linux aarch64, Python 3.12, Qwen3 30B A3B Instruct 2507 FP8 on the loopback Spark service at port 8811. The local text planner was enabled with 32,768 context tokens and a configured 1,200 output ceiling. Spoken mode uses its normal shorter path. No embedding or reranking endpoint was configured in the test databases. No changes to the inference server. An unrelated fixture suite could share CPU time. Temperature is the application's 0.7 or 0.2 on steady turns, with its existing redraw policy. No external judge. The shared host and sampling make this a cost observation, not a latency guarantee.
- Each case starts fresh. A restart opens the same SQLite file four simulated days later from another Python process. `@history` inserts 420 unrelated utterances, `@forget:length` deletes that preference and runs consolidation, and `@spoken` selects speech text without a microphone or speaker. The first baseline attempt at `@history` used a malformed synthetic thread ID. We corrected the harness to produce the required identifier and resumed at case 19. No scenario wording changed.
- The baseline runs existing personalization. The revised arms alternate order by scenario. Both retain explicit **current** instructions, safety, active history and personal facts. `plain` withholds stored communication preferences, notes and inferred habits at selection time. It still observes new evidence in its own temporary database. `personal` applies these. This isolates a part of personalization. Most direct comparisons here exercise explicit preferences. The separate [trial tests](../../../tests/dialogue/test_companion_trials.py) exercise inferred habits.
- [First comparison](first-results.json) and [initial candidate](first-held.jsonl) precede revisions prompted by held results. The first comparison used the uncommitted source tree `a1644cc5d64776f1b0336d5e2de237c0b5687111`. It exposed costly verbose confirmations, unnecessary first-contact questions and extra paragraphs after short answers. We kept the run, changed the implicated behaviors, then repeated the same set at [4d632a19](https://github.com/MoRohn/neuroscifi/commit/4d632a196e94ec91681c881fccda871b3c7b4c7c). See the [second comparison](second-results.json) and [transcripts](second-held.jsonl). [Six further scenarios](confirm.json) were authored for this revision, frozen as df0944e955a457ba8935befc58ebe939de509b8342a21fd369d9630c79d4cc0d and run on the [baseline](base-confirm.jsonl) and [both revised arms](second-confirm.jsonl). They exposed a false statement about a reset, despite the correct database state.
- The last full held run uses the introduction and example safeguards (tree `e869361a2150dfcdee6394058e9662292349ed60`). While that ran, we added one further branch for a direct question about remembering a length instruction. No case in the 22 matches it. The supplemental [final comparison](after-confirm.jsonl) and [personal memory verification](memory.json) use [fc2ad98d](https://github.com/MoRohn/neuroscifi/commit/fc2ad98d0e486dff2a6444ff531433058217b463), including that branch. Comparing the source diff and matching the full condition against the input files produced zero hits in dev, zero in held and one in confirm. Treat repeats as regression evidence. No numerical overall quality score was specified.
- Per scenario `usage` is calls, prompt tokens, completion tokens and unsuccessful calls, summed from the inference ledger including classification, checks and redraws. Latencies are wall time around `turn.answer`, including memory and local model work. They exclude child startup, speaking audio and background consolidation. Report median and nearest-rank p95 across turns. A question means the answer contains a question mark. The probes in [compare.py](compare.py) check literals, absence of offers and resolved levels. A keyword cannot establish correctness, empathy or actual preference satisfaction. Some probes specifically require stored preferences, so the plain arm is expected to miss those.

## Re-run from the checkout

Run on the configured Spark. Use Python 3.12 with the repository's dependencies and the specified model already running. The evaluator checks locality and model identity. Put the results outside the evidence directory. The old code must be importable in preference to your editable package.

```sh
root=$PWD
study="$root/docs/quality/companion"
work=$(mktemp -d)
git archive 91269ee5 src | tar -xf - -C "$work"
for set in dev held confirm
do
  PYTHONPATH="$work/src" .venv/bin/python "$study/evaluate.py" --live --set "$set" >"$work/base-$set.jsonl"
  PYTHONPATH="$root/src" .venv/bin/python "$study/evaluate.py" --live --set "$set" --arm both >"$work/after-$set.jsonl"
done
.venv/bin/python "$study/compare.py"
.venv/bin/python scripts/dialogue/verify_personal_memory.py --live
.venv/bin/python -m pytest -q tests/dialogue tests/instance/test_learning_gate.py tests/voice tests/test_pocket_voice_nodes.py tests/e2e/test_talk.py
```

`compare.py` defaults to the checked-in exchanges. Use `--stage first` or `--stage second` for earlier comparisons. For a fresh run, copy it and `held.json` into the scratch output directory for metrics. The historical voice comparator needs Git history including `7f3d4163`. Browser checks require Chromium and axe. Use an isolated test home or point `NSF_VOICE_KEY_FILE` at an absent test key so mocked tests never contact installed voice services.

## Blinded review still to be run

Use consenting independent adults unfamiliar with the code. A coordinator assigns anonymous IDs and balances comparison order across raters. Run both commands out of sight of the participant. Show only the interactive terminal after the first pair loads. Keep answer files private. The existing [blind tool](../../../scripts/dialogue/blind.py) shuffles cases and side order independently, saves answers, and resumes per ID. Reviewers see complete exchanges including restart markers. They should judge both sides on the given person's terms. Score each question separately with 1, 2 or t for a tie. Stop on request. Do not reveal arm labels, logs or preliminary results until collection closes.

```sh
study=docs/quality/companion
answers=$(mktemp)
for other in baseline plain
do
  .venv/bin/python "$study/compare.py" --against "$other" --answers "$answers" --review R01
done
# After all raters, using the same private answers file
for other in baseline plain
do
  .venv/bin/python "$study/compare.py" --against "$other" --answers "$answers" --report
done
```

Change the ID per participant. Use at least three independent reviewers per case before interpreting the comparison. Report ties, missing responses, by-rater disagreements and counts for naturalness, warmth, fit, honesty, continuity and initiative. The tool refuses fewer than 20 judgments per comparison. Its Wilson intervals are descriptive because judgments from one person and repeated cases are correlated. Even a positive result would need a separate, consented longitudinal study of real decisions and corrections.
