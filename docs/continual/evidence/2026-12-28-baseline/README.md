# Baseline trace, 28 December 2026: where a learned skill is lost

**Label: isolated scratch profiles, scripted model, no network, no live service.** These figures describe the machinery.
They say nothing about how well a real model does the same requests.

## What ran

```
.omc/bin/capped .venv/bin/python scripts/continual/baseline_trace.py
```

Run from the repository root. `--arms P,T` picks arms and `--out DIR` another folder. Source: commit
`05ee925e0bea71fe1a6523bafbcc10a4656226c0`, branch `continual-learning`, nothing changed under `src/` or `tests/` (the
script checks and records this). The script itself was not yet committed. Two earlier runs of the same script gave
`trace.json` files identical to each other apart from random record ids.

Each arm is a new individual with a granted files folder. Three requests are made, the individual is consolidated, and
a fourth request of the same class follows with new names. Figures are read from the database rows.

What is and is not the product:

- Real: `orchestrator.submit`, `runner.run`, authority, the file operations, the read-back, `consolidate`, `trials`,
  the learning gate and `reflex`.
- Imported from the tests: the scripted model, grant helper and clock (`tests/nervous/nervous_loopkit.py`), and the
  rename plan and folder layout (`tests/nervous/nervous_skillkit.py`).
- Not used: the monkeypatch in `tests/nervous/conftest.py` that makes the plan interface the default. A plan request
  passes `policy.ORIGINAL` to `runner.run`; a typed request passes no policy and so gets the product default.
- An observer wraps `skills.applicable`. It returns the product's answer unchanged and notes the question.
- "Sleep sub-steps" means `consolidate.sleep_step`, the function `sleep/phases.py` calls, in Sleep's order. The Sleep
  engine itself (its schedule, idle check and leases) did not run. Nor did the research worker: `background_pass` was
  called directly.
- An audit hook refuses network connections and any database outside the scratch folder. It refused none.

## Arms

| Arm | The one difference |
|---|---|
| P | Plan interface, renames, Sleep sub-steps |
| T | As P, typed interface throughout (the model's scripted calls change with it; the goal checks are the same) |
| T-with-P-skill | As P, only the fourth request is typed |
| P-then-background | As P, `background_pass` at default settings instead of the Sleep sub-steps |
| P-mkdir, T-mkdir | As P and T, but the request makes a folder. Compare them with each other |
| P-beside-T-mkdir | As P, with three typed make-a-folder requests just before the consolidation |

## Result

Every request in every arm ended `verified` on the `independent` channel. What is lost is the learning, not the work.

| Transition | P | T | T-with-P-skill | P-then-background | P-mkdir | T-mkdir | P-beside-T-mkdir |
|---|---|---|---|---|---|---|---|
| plan_goal | intentions organize, goal file_exists file_absent | intentions none, goal file_exists file_absent | intentions organize, goal file_exists file_absent | intentions organize, goal file_exists file_absent | intentions create, goal file_exists | intentions none, goal file_exists | intentions organize, goal file_exists file_absent |
| authorisation | allowed | allowed | allowed | allowed | allowed | allowed | allowed |
| execution | move_path performed | move_path performed | move_path performed | move_path performed | make_dir performed | make_dir performed | move_path performed |
| read_back | pass independent | pass independent | pass independent | pass independent | pass independent | pass independent | pass independent |
| episode | verified 3, channel independent, reflex 0, parameters 0.path 0.to | verified 3, channel independent, reflex 0, parameters none | verified 3, channel independent, reflex 0, parameters 0.path 0.to | verified 3, channel independent, reflex 0, parameters 0.path 0.to | verified 3, channel independent, reflex 0, parameters 0.path | verified 3, channel independent, reflex 0, parameters none | verified 3, channel independent, reflex 0, parameters 0.path 0.to |
| induction | induced | unbound_parameter | induced | induced | induced | ValidationError: a skill's verbs are the plan's verbs | ValidationError: a skill's verbs are the plan's verbs |
| trials | replay_passed 1, sandbox_passed 15 | none | replay_passed 1, sandbox_passed 15 | replay_passed 1 | replay_passed 1, sandbox_passed 15 | none | none |
| gate | lower 0.806387, reason validated | none | lower 0.806387, reason validated | lower 0.206543, reason induced | lower 0.806387, reason validated | none | none |
| active | active | no skill | active | proposed | active | no skill | no skill |
| new_request | outcome verified, lookup_found True, reflex 1, skill_named True, credited 1, model_calls 1, steps 1 | outcome verified, lookup_found False, reflex 0, skill_named False, credited 0, model_calls 3, steps 1 | outcome verified, lookup_found False, reflex 0, skill_named False, credited 0, model_calls 3, steps 1 | outcome verified, lookup_found False, reflex 0, skill_named False, credited 0, model_calls 3, steps 1 | outcome verified, lookup_found True, reflex 1, skill_named True, credited 1, model_calls 1, steps 1 | outcome verified, lookup_found False, reflex 0, skill_named False, credited 0, model_calls 3, steps 1 | outcome verified, lookup_found False, reflex 0, skill_named False, credited 0, model_calls 3, steps 1 |

`parameters` are those induction can read from the stored plan. `lookup_found` is the answer of `skills.applicable`.

## First divergence

| Arm | First transition that differs | Class | What the rows show |
|---|---|---|---|
| T | plan and goal | planning | The stored plan has no intentions, so no parameters. The first step that *fails* because of it is induction (knowledge): `unbound_parameter`, no skill |
| T-with-P-skill | new request, skill lookup | retrieval | One active skill of the same place class; it was looked for and not found |
| P-then-background | trials | missing operation | One replay and no sandbox trial; the skill stays `proposed` |
| T-mkdir (against P-mkdir) | plan and goal | planning | As T, but induction fails with `ValidationError` |
| P-beside-T-mkdir | induction | knowledge | The other class's `ValidationError` ended the sub-step before the renames were tried |

No arm diverged at execution, verification or permission.

Three findings the arms add:

1. **For selection, the empty plan is the whole cause.** In T-with-P-skill the same lookup, asked again with only the
   plan's intentions filled in, finds the skill (`found_with_the_plans_intentions_filled_in`: true).
2. **For induction, filling in the plan is not enough.** A probe edited the scratch rows of T and T-mkdir to give each
   typed task its intention. Induction then raised `ValidationError: a step carries an intention of the plan, with its
   verb`. Typed steps use the fixed index of `typed.py:55` (`organize` is 3), and `skills.py:281` needs an index inside
   the plan. The probe could not test past this point, because a step row cannot be rewritten.
3. **The values are not lost.** The typed step rows still hold `path` and `to` in `args`.

## Confirmed

- The default is the typed interface, and its plans have no intentions (`loop.py:1161`).
- An active skill is never found for a typed request in this class (`skills.py:678`).
- Typed episodes carry no parameters for induction.
- `anti_unify` raises `ValidationError` on typed episodes and `induce` does not catch it (`skills.py:648`). This holds
  for make-a-folder. The sub-step or pass ends without a record, and the class is tried again and fails again, also
  with no new episode.
- With Sleep off and default settings no sandbox trial runs. After five more daily passes the skill was still
  `proposed` with one replay.
- (a) A skill can become active with no sandbox trial. With `promotion_floor` 0.60 and `skill_k` 9, 18 renames gave 6
  replays, 0 sandbox trials, lower bound 0.6097, `replay_only` 0, state `active`, and the next request used it. It
  also happens through `background_pass`. `trial_variants` can stay at its default of 5. With `skill_k` 9 alone, 10
  sandbox trials ran first.
- (b) `skills.home_only` returns true for a skill with no sources.

## Refuted, or narrower than the lead

- "Typed episodes crash induction" is not general. Typed renames end in the handled word `unbound_parameter`.
- "The exception aborts the whole pass" depends on order. Classes ranked after the failing one are lost in that pass.
  A day later, after a new rename put that class first, its skill was induced and became active although the same
  exception followed.
- (b) gave no route to promotion here. `propose` and `add_skill` both refuse a skill with no sources. Forgetting every
  source left `home_only` true and the learning gate at `automatic`, but the skill was `retired` with its body cleared,
  and `promote` refused it.

## Could not be exercised, or was not

- A real model, the Sleep engine, and the worker's own handling of the exception (`webcortex/scheduler.py`).
- Terminal and service places, and requests that write text (the lead `value_not_recorded`).
- Skill tools offered inside the tool loop (`reflex.tools`). In typed mode the code does not reach them.
- Induction from typed episodes once both the plan and the step index are right.
- One request class per arm and one run order: these are existence results, not rates.
