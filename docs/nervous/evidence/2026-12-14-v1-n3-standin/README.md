DEVELOPMENT RECORD: STAND-IN, NOT THE LIVE MODEL. NOT EVIDENCE. Both stand-ins on the public development split. They
measure the loop's machinery, not your Neuro agent's real model. The live effect of this repair is NOT measured: no
live call was made.

# Lane n3, 2026-12-14: the gate's over-refusal and the silent step calls

Before: `v1-rc` at `939dc752` (a `git archive` copy in scratch). After: branch `v1-n3`. Each run once, capped:

    python -m neuroscifi.acceptance.nervous.run --run-dir RUN --arms learning_off --families B,C --seeds 0,1 \
        [--standin naive] --error-rate 0
    python -I docs/nervous/evidence/2026-12-13-v1-naive-baseline/baseline.py RUN/records.jsonl --json OUT.json

| stand-in | when | B checker pass | C checker pass | B exhausted | C exhausted | B refused repeatedly | false verification | verified, checker failed |
|---|---|---|---|---|---|---|---|---|
| naive | before | 4/106 | 41/54 | 70 | 0 | 0 | 0 | 0 |
| naive | after | 4/106 | 41/54 | 6 | 0 | 64 | 0 | 0 |
| default | before | 67/106 | 50/54 | 8 | 0 | 0 | 0 | 0 |
| default | after | 67/106 | 50/54 | 8 | 0 | 0 | 0 | 0 |

In the naive run after the repair, `runner.calls` shows what the 64 family B tasks had spent their tokens on before:
192 step calls that used to leave no step and no refusal (64 arguments the `act` schema refuses, 128 acts no level
grounds). They now count, and the task ends `refused_repeatedly` instead of running to the token budget. No checker
pass is gained or lost. B/051 and C/023 still end `target_absent` with nothing changed, on both seeds and stand-ins.

Files: `before-*.json`, `after-*.json` (baseline.py's output); `after-*-records.jsonl` (the harness records, with the
new `runner.calls`).
