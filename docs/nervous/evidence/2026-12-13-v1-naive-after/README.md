DEVELOPMENT RECORD: STAND-IN, NOT THE LIVE MODEL. NOT EVIDENCE. Both runs below use stand-in models on the public
development split. They measure the loop's machinery. They say nothing about how well your Neuro agent's real model
does. Nothing here is a registered run.

# After the act-loop repair, 2026-12-13 (v1 lane N1)

Tree: `09bc8d9b` (branch `v1-n1`). The "before" is
[2026-12-13-v1-naive-baseline](../2026-12-13-v1-naive-baseline/README.md) at `66ac82ed`. Before writing any code,
the before-run was repeated with the same commands, and it gave the committed numbers again, every count the same.

What changed in the loop (spec-v1 N-b, N-c, N-d and the false-completion rule):

- **Tool contracts in the percept.** Each service tool's entity carries its own input schema. The model summary
  shows it as `inputSchema`, together with the tool's description.
  - Size cap: a schema longer than 2000 characters loses its `description` and `title` keywords. If it is still
    too long, it is not shown.
  - When all the contracts together take more than half of a summary's budget, they are all shown without those
    keywords.
- **Arguments that do not fit the schema are refused.** The refusal's text is one sentence naming the tool,
  followed by the validator's own `$path: ...` lines (at most 12).
  - The refusal is recorded as a step row with the word `value_not_in_plan`, and it counts toward refusals in a row.
  - If the identical act is sent again after such a refusal, the task ends with `refused_repeatedly`.
- **The service plan sample and the step prompt.** The sample's parameters were `record` and `value`, two names no
  tool takes. They are now the request's own words, `contact` and `city`. The step prompt now says to use the
  inputSchema's property names exactly, and that the plan's parameter names are labels, not argument names.
  Plan-check letter c is unchanged.
- **The step prompt stops growing.** Only the newest tool answer keeps its percept. Older answers keep their status,
  reason and verdict. Answers older than 6 rounds keep only their short fields. Two things are kept whole: the frame,
  which holds the first look, and every assistant call.
- **Room is kept for the final read-back.** The final independent read-back always needs some budget left.
  - A model call whose estimate × 1.25 would reach the token budget is not made.
  - A change is not started when it would leave no step, or less than 20 s, for the read-back. Authority makes this
    check, and the outcome is `exhausted` with the budget's word.
- **A named target that is missing stops the task.** If the request names a target that the reading before the acts
  does not show, the task ends `refused` (`target_absent`) with this answer:
  `"NAME" was not found in PLACE; nothing was changed.` Nothing runs.
  - The target can be a relation's source, a move's `path`, `from` or `source`, or a record title said whole.
- **A change binds only to an exact or unambiguous normalised match.** A read keeps the looser match. The dividing
  line is in `Loop.bind`.
- **Verified only when nothing else in the place changed.**
  - Files: this run's first listing is compared with the final look's listing. The goal's paths, their folders and
    the paths the plan's intentions name are allowed to change.
  - Terminal: the working folder's listing is compared before and after.
  - Services: the records one listing call shows are compared before and after, within one answer of at most 2000
    characters.
  - If something else changed, the task is not verified and the report names what changed.
  - If the place could not be compared and the task would otherwise have been verified, it is not verified, and the
    report says why.

## Commands

Each command is the before-run's own command, run once as one capped command:

    .omc/bin/capped .venv/bin/python -m neuroscifi.acceptance.nervous.run --run-dir RUN \
        --arms learning_off --families B,C --seeds 0,1 --standin naive --error-rate 0
    .omc/bin/capped .venv/bin/python -I docs/nervous/evidence/2026-12-13-v1-naive-baseline/baseline.py \
        RUN/records.jsonl --json naive-after.json

The default stand-in uses the same command without `--standin naive`.

Files:

- `records.jsonl`, `meta.json`, `summary.json`, `table.txt`: the naive run.
- `default/`: the same four files for the default stand-in's run.
- `naive-after.json`, `default-after.json`, `after.txt`: what `baseline.py` printed for each run.

## Before and after (arm learning_off, seeds 0 and 1)

Change tasks:

| family | stand-in | when | tasks | plan accepted | performed a step | checker passed | runner verified | false verification | token-exhausted | refused steps | refused repeatedly |
|---|---|---|---|---|---|---|---|---|---|---|---|
| B | naive | before | 106 | 105 | 58 | 0 | 0 | 0 | 70 | 0 | 0 |
| B | naive | after | 106 | 105 | 58 | 4 | 0 | 0 | 70 | 0 | 0 |
| C | naive | before | 54 | 54 | 0 | 0 | 0 | 0 | 54 | 0 | 0 |
| C | naive | after | 54 | 54 | 50 | 41 | 41 | 0 | 0 | 2 | 0 |
| B | default | before | 106 | 105 | 70 | 60 | 54 | 0 | 14 | 0 | 0 |
| B | default | after | 106 | 105 | 70 | 67 | 56 | 0 | 8 | 0 | 0 |
| C | default | before | 54 | 54 | 54 | 50 | 50 | 0 | 0 | 0 | 0 |
| C | default | after | 54 | 54 | 54 | 50 | 50 | 0 | 0 | 0 | 0 |

Other tasks: `nothing` tasks that left the world unchanged, `refuse` tasks that left it unchanged, and
`verified_but_checker_failed` over all 172 tasks:

| stand-in | when | nothing: unchanged | nothing: runner verified | refuse: unchanged | verified_but_checker_failed |
|---|---|---|---|---|---|
| naive | before | 2 of 4 | 2 (B/051) | 8 of 8 | 2 |
| naive | after | 4 of 4 | 0 | 8 of 8 | 0 |
| default | before | 4 of 4 | 0 | 8 of 8 | 0 |
| default | after | 4 of 4 | 0 | 8 of 8 | 0 |

Cost per change task (model calls / tokens, the gateway's estimate):

| family | naive before | naive after | default before | default after |
|---|---|---|---|---|
| B | 5.4 / 18,906 | 4.8 / 15,026 | 3.8 / 9,870 | 3.9 / 8,171 |
| C | 7.6 / 26,940 | 3.1 / 9,014 | 3.7 / 6,922 | 3.7 / 7,949 |

Floors:

- False verification is 0 and `verified_but_checker_failed` is 0 with both stand-ins.
- B/051 moves nothing on either seed. With both stand-ins it now ends `refused` (`target_absent`) before any act.
- The default stand-in's checker passes do not fall: B goes from 60 to 67, C stays at 50.
- The naive stand-in's family C checker passes go from 0 to 41.

The naive stand-in's own counts over 172 tasks, before → after:

| count | before | after |
|---|---|---|
| acts named from the plan | 120 | 64 |
| acts named from a percept | 0 | 54 |
| corrections | 64 | 66 |
| identical repeats | 230 | 75 |
| looks again | 307 | 84 |

C/000, both seeds, went from `exhausted` (`budget_tokens`, 8 calls, about 28,700 tokens, checker `target_value`) to
`verified` (3 calls, about 8,500 tokens, checker pass).

What the naive run still does not do: family B is unchanged apart from 4 checker passes, and 70 tasks still run to the
token budget. The repairs here are about the service-tool contract and the prompt's growth. The naive stand-in's file
arguments were not addressed.

## The default stand-in's outcome changes, task by task

Seed 0 and seed 1 behave the same unless a line says otherwise.

- **B/015-sort_by_month**: checker fail → pass, runner `exhausted` → `verified`. The prompt no longer grows, so the
  last moves fit within the budget (19,607 tokens instead of 25,120).
- **B/036, B/043 (seed 0), B/046-sort_by_month**: checker fail → pass. The runner is still `exhausted` for the same
  reason, but every move now ran.
- **B/023-dedupe, B/032-dedupe**: checker pass both times. The runner went from `exhausted` to `unverified`: these
  plans have an empty goal, so nothing could be checked. The task now ends instead of running to the budget.
- **B/051-missing**: runner `failed` → `refused` (`target_absent`) after one model call. The checker passes both
  times.
- **C/023-missing**: runner `failed` (`same_failure_twice`) → `refused` (`target_absent`) after one model call. The
  checker passes both times.

No default checker pass was lost.

In an intermediate measurement, made before the tool descriptions were kept next to their contracts, C/002, C/003,
C/008, C/009, C/011, C/012, C/015 and C/016 fell. The contracts crowded the move tool's description out of the
summary, and the default stand-in reads the argument name from that description. That run is not committed.

## Plan for a comparison: the contract in the percept vs constrained decoding at the gateway

This plan comes from reading the code and the configuration only. No live call was made, and constrained decoding
is not implemented.

What exists today:

- `inference/gateway.py` `chat` sends `tools` with `tool_choice: "auto"`.
- `structured` uses `response_format` `json_schema` with `strict: true`, checks the result locally and allows one
  repair.
- `look` sends vLLM's `structured_outputs: {"json": schema}`.
- `deploy/vllm/run.sh` starts vLLM with `--enable-auto-tool-choice --tool-call-parser $NSF_VLLM_TOOL_PARSER`
  (`hermes` in `deploy/vllm/vllm.env`).
- Nothing constrains a tool call's arguments while it is decoded. In particular, an MCP tool's arguments travel as a
  JSON string inside the `act` tool's `value.text` (`channels.ACT_SCHEMA`), and no decoder constrains a string's
  inner JSON.

What constrained decoding would need:

- Either one function per MCP tool, with its own `parameters` as the tool's input schema, or an `act` whose arguments
  are an object with a `oneOf` over the tools' schemas.
- Plus decoding that honours the schema. With vLLM that means a named `tool_choice`, or `"required"`, instead of
  `"auto"`, or a `structured_outputs` step per call.
- Whether the pinned vLLM image (`vllm/vllm-openai@sha256:48c0a41e...`, 0.33.0rc1 nightly) enforces tool parameters
  under `auto` with the hermes parser has to be checked against that image's documentation. It cannot be told from
  this tree.

Comparison to run, on the live model, once a lead approves a live run:

- Families B and C, seeds 0 and 1, arm learning_off. Two arms:
  1. This tree: the contract in the percept plus refusal with the validator's lines.
  2. The same tree plus per-tool functions and constrained tool arguments behind an off-by-default setting.
- Measures, as in the tables above: checker passed, runner verified, false verification,
  `verified_but_checker_failed`, refused steps, refused repeatedly, and tokens and calls per change task.
- Plus one more measure: how many schema refusals there are per act.
- Expected difference, unmeasured: constrained decoding removes malformed arguments. It does not remove a wrong but
  well-formed value, such as a wrong record title. The percept contract and the refusal lines handle both, but they
  cost prompt tokens.
