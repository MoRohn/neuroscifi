# The nervous system: how your Neuro agent perceives, acts and learns from what it did

Written 2026-12-10 by lane N16 against `nervous-system` at 159288ae; brought up to date by lane N23 against
184632c5 (lanes N17 to N22, S2a and S2b merged); lanes V1 and N24 (the plan contract, the live records) added
against 3a4375ba. Every module, function, table and word named here exists in the code at 3a4375ba. What is built
is described; what is not built or not verified says so, and [STATUS.md](STATUS.md) and
[LIMITATIONS.md](LIMITATIONS.md) list it in full.

## In plain words first

- **Nothing acts until you allow a place.** You allow one place at a time (a folder, a website, a terminal folder, a
  service, a desktop application, a phone app) up to one level of risk ("look only", "changes that can be undone",
  "lasting changes", "sending things out of your machine", "changes that cannot be undone"). With no grant your
  individual behaves exactly as it did before this package existed.
- **When you ask for something to be done in an allowed place**, your Neuro agent looks at the place, writes down
  what it wants to do and what it expects to see afterwards, acts through the most structured way the place offers,
  looks again, and checks the result. It tells you what it did and how it checked it, including "done, not
  independently checked" when nothing but the action's own answer says it worked.
- **One function decides every action.** The model proposes; code decides, against your grant, the risk your own
  words allow and daily budgets. Nothing the model writes and nothing read from a page or a file can widen that.
- **It keeps a record and may later propose a procedure (a skill)** from repeated, independently checked successes.
  A skill is tried in a copy before it can be used, and with the shipped settings it is used only after you adopt it.
- **`nsf nervous stop` stops everything at once.** `nsf nervous status` and `nsf nervous explain` say what happened.

Nothing in this repository shows that your Neuro agent became better at anything through this package: no
registered run exists ([STATUS.md](STATUS.md)).

## 1. One connectome: where the package sits

The package is `src/neuroscifi/nervous/`. It is not a second agent: it is entered through the existing front doors
(the console's ask box and `nsf web ask`; Pocket and voice submissions carry a family tag and are not offered
actions today, decision D-N6), runs inside the existing research worker, writes the existing event log, shows itself
through the existing Presence words, and is consolidated by the existing Sleep cycle or the worker's idle pass.

| Existing part | How the nervous system joins it | Code |
|---|---|---|
| Kind choice | offers the kind `act` only when a live grant exists and the ask names an allowed place with an action cue (rules path; the model path stays closed until measured) | `webcortex/kind_choice.py`, `nervous.intake.offer`, `nervous.intake.act_cue` |
| Orchestrator and worker | an action task is a `web_tasks` row with `mode = 'act'` and the status `acting` while it runs; the worker claims it and dispatches to the runner. Web access is not a condition (owner decision D-N7): with it off the worker claims action tasks alone, while a grant is in force and the settings are readable and not halted | `webcortex/orchestrator.py` (`actions_open`), `webcortex/scheduler.py`, `nervous.intake.actions_open`, `nervous.runner.run` |
| Inference gateway | one plan call (`nervous_plan`) and the step calls (`nervous_step`) through the tool loop of `inference/tools.py`; images only to a loopback `vision` endpoint (`Gateway.look`) | `nervous/loop.py`, `inference/gateway.py` |
| Event log | `stage`, `decision`, `error` and the end events per task, with `detail.phase` | `web_events` |
| Presence | each phase runs inside `presence.activity.track` with subsystem `nervous` and existing words only (no new Presence word) | `presence/aggregator.py` |
| Self-description and internal state | `can.act`, `doing.acting` and the `nervous` numbers appear only while a grant is in force; without one the records are byte-identical to before | `self_description.py`, `internal_state.py`, `nervous.observe` |
| Sleep and the idle pass | sub-steps `nervous.review`, `nervous.induce`, `nervous.trial.1-3`, `nervous.promote`, `nervous.explore`, `nervous.regress`, `nervous.regulate`; with Sleep off, the worker's hourly background pass (which never explores) | `sleep/phases.py`, `nervous.consolidate.background_pass` |
| Forget and restore | an action task's rows, steps, references, questions and captures go with the task; a restore carries the live grants and usage, so a revoked grant stays revoked | `instance/governance.py`, `instance/checkpoints.py`, `nervous.record.carry` |
| MCS | not read and not written; `nervous` imports nothing of `mcs` | `tests/mcs/test_boundaries.py` |

Schemas 29 to 33 add the tables `nervous_grants`, `nervous_usage`, `nervous_refs`, `nervous_episodes`,
`nervous_steps`, `nervous_percepts`, `nervous_routes`, `nervous_skills`, `nervous_trials`, `nervous_policies`,
`nervous_devices`, `nervous_requests`, `nervous_nonces` and (33, lane S2b) `nervous_device_names`, the name the owner
gives a device at approval: a side table rather than a column, so that the migration can run again and change
nothing, as every migration from 25 on. Every closed word is in `nervous/vocab.py` and mirrored by an SQL CHECK or
trigger.

## 2. Afferent: what your Neuro agent perceives

Whatever a level reads becomes one `percept.Percept`: entities (a handle, a role, a name, a value, states, a parent),
affordances, text blocks and facts. Providers fill a `percept.Builder`, which passes every string through
`hygiene.clean` (control characters, normal form, secret redaction, the injection scan of
`webcortex.safety.scan_injection`) and applies the caps (400 entities, 100 text blocks, 256 KiB). A handle is a
digest of the entity's path, never a coordinate. `percept.diff` lists what changed between two percepts and
`percept.salience` weighs each change. The step prompt sees `percept.model_summary(p, budget, focus=...)`, never
longer than its budget, flagged text withheld (lane N18): first what the last operation returned (the text a read
returned, a command's output, a tool's answer), whole up to 2000 characters a block, within `ANSWER_SHARE` of the
budget, so nothing else can crowd it out; then facts, a folder's file digests only for the paths the step concerns
(`focus`) with the others counted; then entities in compact form while they fit, the rest counted (`"more": n`).

| Level (vocab `LEVELS`) | What it perceives | Providers (`levels.PROVIDER_MODULES`) |
|---|---|---|
| `api` | an MCP server's tools and their answers; an HTTP service's answers | `levels.api_mcp`, `levels.api_http` |
| `cli` | a folder's listing and file facts; a command's stdout, stderr and status; on a phone, closed `adb` commands | `levels.cli` (in `levels.sandbox`), `levels.mobile` (`MobileCli`) |
| `structure` | a page's DOM and accessibility snapshot; a desktop accessibility tree (AT-SPI, macOS AX); a phone's view tree | `levels.structure_web`, `levels.structure_atspi`, `levels.structure_ax`, `organs.mobilerun`, `organs.appium`, `organs.cua` |
| `vision` | a screenshot located or described by the vision model | `levels.vision` |
| `input` | none of its own (it acts by coordinates and keys) | `levels.input_web`, `levels.input_wlr`, `levels.input_mac`, `levels.mobile` (`MobileInput`), `organs.cua` |

The first look of every task is an operation like any other, at `observe` risk, decided by `authority.decide`
(`Loop.first_look`); a refusal there ends the task. Raw captures (screenshots) stay in the sidecar folder
`<individual>.nervous/captures/<task id>/`, expire (`capture_days`, `capture_bytes`) and go when the task is
forgotten (`sidecar.forget_task`); the database keeps only summaries.

## 3. Efferent: what your Neuro agent can do

**Nine verbs** (`vocab.VERBS`): discover, navigate, select, create, edit, organize, transform, communicate, verify.
A plan states each intention with one verb, its object in the owner's words and parameters copied from the request.
**Thirteen `how` words** (`vocab.HOW`) say how an intention is carried out; `vocab.VERB_HOWS` allows each verb only
its own (removal exists only under `organize`).

**Five levels**, in the order of the interaction hierarchy (`vocab.LEVELS`): `api`, `cli`, `structure`, `vision`,
`input`. Each level has a closed list of operation kinds (`vocab.OPERATIONS`), each with a base risk
(`vocab.OP_BASE_RISK`). **Six environment kinds** (`vocab.ENVIRONMENT_KINDS`): web, terminal, files, service, desktop,
mobile, each opened by one scope kind (`vocab.SCOPE_KINDS`).

```mermaid
flowchart LR
    subgraph Levels["Levels, preferred first (vocab.LEVELS)"]
        API["api<br/>MCP tools, HTTP"] --> CLI["cli<br/>sandboxed commands, files, adb"]
        CLI --> STR["structure<br/>DOM, AT-SPI, AX, phone views"]
        STR --> VIS["vision<br/>locate, describe"]
        VIS --> INP["input<br/>pointer, keys, touch"]
    end
    subgraph Kinds["Environment kinds (vocab.ENVIRONMENT_KINDS)"]
        FILES["files: path_prefix"]
        TERM["terminal: command_family"]
        SERV["service: mcp_server, http_host"]
        WEB["web: domain"]
        DESK["desktop: application"]
        MOB["mobile: android_package"]
    end
    FILES --- CLI
    TERM --- CLI
    SERV --- API
    WEB --- STR
    WEB --- INP
    DESK --- STR
    DESK --- INP
    MOB --- CLI
    MOB --- STR
    MOB --- INP
    VIS --- WEB
    VIS --- DESK
    VIS --- MOB
```

A provider's `ground` is deterministic: it turns an intention, a `how`, a target handle and a value reference into
one `levels.Operation`, or None when it cannot pick exactly one target (it refuses rather than guesses). `perform`
returns a `levels.Effect`. Every changing operation in the files and terminal kinds runs in the bubblewrap sandbox of
`levels.sandbox` (no network unless the chosen grant has it, the home folder and the individual's files hidden).

**Removals and the trash** (lanes N18 and N21). A removal moves its target to a new entry of the folder's trash,
`<folder>/.nervous-trash/<instant>/<original path>`, with the inverse move as its undo note; the report says "Moved to
the trash" with each path. It is removed for good only under a grant made with `--delete-for-good` (its detail
`trash: 0`); such a removal is classified `irreversible`, so the objective's own words must allow that too (its
ceiling). An objective that asks for
permanence where no grant allows it is refused right after the first look, before any plan or act
(`risk_above_grant`, with one question): permanence is never carried out by the trash in its place. The trash is
left out of the files percept and is never the target of an operation. `nsf nervous trash list|restore|empty` (lane
N21) lists the entries of every files grant's folder (in force or not) with their original paths, puts one back
(never over something there now) and, only at the owner's command at a terminal, deletes the older ones for good:
`levels.cli.trash_empty` is the only code of the product that deletes trash entries, and a test scans for its callers.
The commands and the level share one implementation in `levels/cli.py` (`to_trash`, `trash_entries`,
`trash_restore`, `trash_due`, `trash_empty`).

**Derived values** (lane N18, `nervous/derived.py`). Where a file moves to may be computed by code from the target's
own name by one transform of a closed set (`vocab.DERIVED_TRANSFORMS`: `swap_extension`, `stem`, `lowercase`,
`prefix`, `suffix`, `month_folder`), with at most one word copied literally from the objective; the result never
leaves the target's folder (a month folder is one level inside it).

Ruling R-19 (lane N22; ADR-141): what code can check, code can produce. The content of ONE file write in a files
place may be computed by `derived.produce` from the text of one source file of the same place, read through an
authority-decided read (`Loop.derive_content`), by one transform of `vocab.DERIVED_CONTENT` (`sorted_unique`,
`column_of:COLUMN`, `rows_as_json`, `counted:WORD`, `ini_value:SECTION:KEY:VALUE`), each the mirror of the relation of
the same name that checks it, its words copied from the objective. The model's own text cannot reach the result. A
source flagged by the injection scan, too large or not UTF-8 text is refused with the plain reason. Authority admits
the value source `derived` only for these two uses (a move of a file or folder in a files place under the verb
`organize`; one file write's content under a verb that allows a write): never a command, a call, a message or a web
value.

## 4. The closed loop

`runner.run(db, task_id, services)` claims an action task, builds the place of the chosen grant
(`places.environment`) and its available providers, and runs `loop.Loop(setup).run()`. The eight phases are the
directive's cycle; each name below is the function that carries it.

```mermaid
flowchart TD
    P["Perceive<br/>Loop.first_look, Loop.perceive"] --> U["Understand<br/>Loop.understand: one nervous_plan call,<br/>intent.check_plan, intent.bind"]
    U --> R{"Reflex?<br/>reflex.attempt: an active skill applies"}
    R -- "yes, no model call" --> D
    R -- "no" --> S["Step call<br/>nervous_step through the tool loop"]
    S --> D["Decide<br/>Loop.attempt: routing.choose, provider.ground,<br/>authority.decide"]
    D --> PR["Predict<br/>the grounder's predicates + the model's expect;<br/>step row committed 'performing' first"]
    PR --> A["Act<br/>Loop.execute: Loop.recheck, then provider.perform"]
    A --> O["Observe<br/>Loop.observe_after: verify.channel_for,<br/>a fresh look, verify.read_files"]
    O --> V["Verify<br/>Loop.conclude: verify.verify, reflection.reflect,<br/>routing.update"]
    V --> AD{"Adapt<br/>Loop.choose_rung"}
    AD -- "pass" --> S
    AD -- "fail: retry_same, switch_level,<br/>reperceive, replan" --> RC["Loop.recover"]
    RC --> S
    AD -- "give_up" --> E
    S -- "finish" --> G["Final check<br/>Loop.check_goal: the loop's own read-back,<br/>verify.relate, verify.evidence (R-12, R-18)"]
    G --> E["End<br/>runner.settle, report.build, experience.finish"]
```

- **Perceive.** `Loop.first_look` takes the first percept through `authority.decide`; `experience.open_episode`
  writes the episode with it.
- **Understand.** `Loop.understand` makes one structured call (`PLAN_SCHEMA`, at most 800 tokens, temperature 0)
  whose input is only the objective, the environment's kind and class and a count of controls by role (AMENDMENTS
  A5: no entity names, no page text). `intent.check_plan` accepts a plan only when every content word of each
  object occurs in the objective; `intent.bind` matches the plan's objects to the percept's entities afterwards, by
  code. What the model is shown about a plan is generated from the code that judges it (lane N24, ADR-145): the check
  grammar `predicates.grammar()`, the schema's predicate `predicates.schema()` (`anyOf` one object per name), the
  rules of `check_plan` in plain words (`intent.RULES`) and one correct plan for the task's kind
  (`loop.PLAN_SAMPLES`). A refused plan gets one retry whose added message, `intent.refusal_note`, names each broken
  rule with the plan's own refused words (`intent.faults`) and what to do.
- **Decide.** In `Loop.attempt`: `routing.choose` picks the level (and device), the provider grounds the operation,
  `authority.decide` allows or refuses it (section 6).
- **Predict.** The grounder's own predicates plus the model's valid `expect` predicates; the step row is committed
  with result `performing` before anything runs (AMENDMENTS D3), so a crash can never re-run a lasting operation.
- **Act.** `Loop.execute` asks the stop word, makes the decision again on the current grants (`Loop.recheck`), builds
  the environment of the grant that decision chose, and calls `perform`.
- **Observe.** `Loop.observe_after` reads through the channel `verify.channel_for` picks: an independent channel
  where one exists (a fresh read of the files, another level), else the same channel.
- **Verify.** `Loop.conclude` runs `verify.verify` (verdict `pass`, `fail` or `unknown`, the channel, the unexpected
  changes), `reflection.reflect` (in `organs/reflection.py`: what changed, the situation), updates `nervous_routes` (`routing.update`) and the
  task's action cache.
- **Adapt.** `Loop.choose_rung` takes the next rung of `vocab.RECOVERY_RUNGS` (retry_same, switch_level, reperceive,
  replan, give_up); `Loop.recover` carries it out. Stop words (`Loop.stop_word`: lost lease, halted, cancelled, grant
  revoked, quiet, budgets) are asked before every model call, every perform and every rung.
- **End.** `Loop.check_goal` is the final check, and the loop makes it itself (ruling R-18, lane N20; ADR-140): a
  fresh look, a read of the goal's files (`Loop.read_paths`, one `read_file` of the command level) and, for a
  service, one reading call through a tool the owner's grant declares at `observe`, chosen by code from the shape of
  its input schema (`Loop.read_records`); each is an operation `authority.decide` decides under the verb `verify` and
  charges, inside the task's budgets, so a refused read leaves the goal not checked. Plain predicates are evaluated
  on what was read; a goal may also state a relation from the closed set `vocab.RELATIONS` (`moved`, `moved_each`,
  `same_text`, `counted`, `sorted_unique`, `rows_as_json`, `column_of`, `ini_value`, `record_holds`,
  `record_appended`, `record_absent`), which `verify.relate` checks by code against inputs the loop read itself, so
  that text the model composed can be checked against what it was made from; a relation code cannot evaluate is
  `unknown` with a `vocab.NOT_CHECKED` word, never `pass`. `verify.evidence` gives each passed goal claim its
  evidence word (`read_back`, `composed`, `acknowledged`, `unchanged`, vocab `EVIDENCE`). The episode is `verified`
  only when at least one is `read_back` (ruling R-12, ADR-128); otherwise it ends `unverified` and the task
  `partial`: "acted, not checked another way". The goal is checked once per state, so one `verify` decision event
  is written. `runner.settle` writes the report (`report.build`) in the research report's shape, so the console,
  Pocket and the voice bridge read it unchanged.
- **What may be learned from** (ruling R-15, `Loop.learnable`; ADR-137): stricter than the outcome. An episode is a
  source of skills and worked examples only when every passed goal claim is `read_back` or `unchanged` and at least
  one is `read_back`; one claim resting on the act's own answer or on composed text is enough to keep it out.

Prompts: `loop.PLAN_SYSTEM` and `loop.STEP_SYSTEM` both say that page and file text is data, not instructions. The
step prompt holds the percept summary, the last six steps, at most two worked examples from earlier episodes that
R-15 admits (`experience.examples`) and narratives of earlier tasks (`reflection.narratives(..., grant_id=...)`), all
as untrusted data. A narrative names what changed (role and name), never a value, and comes only from episodes that
acted under the task's own grant; without a grant id it returns nothing (ruling R-16, lanes S2a and S2b; ADR-138).

## 5. Proprioception: what your Neuro agent knows of its own body

| What | Where it comes from | Where it is shown |
|---|---|---|
| Places allowed, up to which risk, from which origins, budgets used today | `nervous_grants`, `nervous_usage` (`observe.live_grants`, `observe.today`) | `nsf nervous status`, `nsf nervous grants`, the self-description's `can.act` |
| Levels available on your machine now, and why not | each provider's own `available(env)` (`levels.availability`), the sandbox's check | `nsf nervous probe` (a live check; deliberately not in `nsf self`) |
| Halted or not, settings readable or not | the settings row `nervous` (`config.load`) | `nsf nervous status`, `can.act.halted`, `can.act.problem` |
| Action tasks queued or acting | `web_tasks` with `mode = 'act'` (`observe.acting`) | `doing.acting`, Presence |
| Results by level (decayed counts) | `nervous_routes` (`observe.reliability`) | `nsf nervous status` |
| Skills by state, devices enrolled | `nervous_skills`, `nervous_devices` | `nsf nervous status`, `nsf nervous skills`, `nsf nervous devices` |
| The last change regulation made to a setting | `nervous_policies` (`regulation.last_change`) | `nsf nervous status` |
| The web switch | not a condition of actions (decision D-N7): with it off the worker claims action tasks alone, while a grant is in force and the settings are readable and not halted (`intake.actions_open`) | `nsf nervous status`, the console's `/api/web/status` `actions` |

`nervous.observe` reads stored rows only, never writes, never probes a level, and is the one module the three seams
inside the MCS pinned closure (Presence, self-description, internal state) import.

## 6. Authority

**Grants** are written only by `nervous.grants.grant` (callers: `nsf nervous grant` and `nsf setup`, with
`by` in `vocab.GRANT_WRITERS`), never by the model, the console, Pocket, voice or MCP
(`tests/nervous/test_nervous_boundaries.py`). A grant names one device, one environment kind, one scope, the highest
risk, its origins, daily budgets (`tasks_per_day` 50, `operations_per_day` 1000, `outward_per_day` 0 by default),
the secrets it may use, network, live session and an expiry. A folder grant is refused for `/`, your home folder or a
folder holding it, anything under `/proc`, `/sys`, `/dev`, `/etc`, `/boot`, `/usr` (`authority.FORBIDDEN_ROOTS`) and
the individual's own files (`authority.normalize_path`). Ruling R-17 (lanes S2a and S2b; ADR-139) adds the folders
under your home named in `vocab.PROTECTED_HOME_DIRS` (`.config/neuroscifi`, `.local/share/neuroscifi`,
`.cache/neuroscifi`, `.config/systemd`, `.config/autostart`, `.ssh`, `.gnupg`, symlinks resolved): a folder grant, a
terminal grant's folder or a device's allow-list that holds one or lies inside one is refused when it is written, and
`authority.decide` also refuses, per target, an operation whose path is one, lies inside one or holds one
(`authority.touches_protected`, at the scope check: `out_of_scope`), whatever a grant row says.

**One function decides** (ADR-125): `authority.decide(db, ctx, op, env, now)` returns the first refusal of
`vocab.REFUSALS`, in this order:

1. `halted` 2. `settings_unreadable` 3. `cancelled` 4. `no_grant` 5. `grant_expired` 6. `device_not_granted`
7. `origin_not_granted` 8. `out_of_scope` 9. `verb_not_in_plan` 10. `how_not_in_verb` 11. `value_not_in_plan`
12. `risk_above_verb` 13. `risk_above_objective` 14. `risk_above_grant` 15. `network_not_granted`
16. `live_session_not_granted` 17. `budget_task` 18. `budget_day` 19. `level_unavailable` 20. `sandbox_unavailable`
21. `secret_unknown` 22. `secret_not_granted`

Each grant-dependent reason filters the live grants for the device and kind; the first that empties them is the
refusal. When grants survive, the one with the lowest risk, then no network, then no live session, then the lowest
id is chosen, and that grant alone is charged and used (AMENDMENTS A6: two grants never combine).

**Risk classes** (`vocab.RISK_CLASSES`): observe < reversible < persistent < outward < irreversible.
`authority.classify(op, env)` starts from the operation's base risk (`vocab.OP_BASE_RISK`); what the place, the
value's source and the keys pressed imply can raise it (an entity-sourced value, a remote place, a submit key), and
nothing an environment says lowers it. An MCP tool's class is set by your own `tool_risks` on the grant; a tool it
does not name counts as `irreversible` (owner decision D-P5, 2026-12-14). Three ceilings bound it: the verb's
(`vocab.VERB_RISK_CEILING`), the objective's (`intent.ceiling`, computed once at intake from the objective's words alone, stored on the task and the episode,
never raised; ruling R-8 raises `persistent` to `outward` only when the objective names a live remote grant's place,
`intake.ceiling`), and the grant's `risk_max`. Values are references, never free text from the model where it
matters (ADR-126).

**Rulings that shaped authority** (state log): R-8 (remote places), R-9 (a desktop activation is `outward` unless the
grant is `local_only`), R-10 (cues count only in verb position), R-11 (`local_only` for phone app grants), R-12
(verification honesty), R-13 (the trial rule), R-14 (routing by the owner's words), R-15 (learning stricter than the
outcome), R-16 (narratives without values), R-17 (protected folders), R-18 (the loop verifies), X1 (an MCP call's
risk is the owner's `tool_risks`; until D-P5 an undescribed tool on a server without network was `persistent`, now
it is `irreversible`), X2 (a terminal grant may look at its own folder), X3 (closed phone commands,
`vocab.PHONE_COMMANDS`).

**Which grant a task acts under** (ruling R-14, lane S2b, `loop.route`; ADR-136). The objective is read without its
quoted parts. A grant intake named wins. Otherwise the grants meant are each live home grant whose place the
objective names, and each live grant of an enrolled device whose name AND place the objective both name as whole
words: exactly one is the task's; more than one opens one question ("which place did you mean", `place_unclear`),
never a guess. None meant: `device_not_granted` when the objective names an enrolled device, else the only live home
grant, else `no_grant`. A device is never chosen by its only grant, and a pending or revoked device's name routes
nothing.

**When a refusal is a question.** A refusal for one of `loop.QUESTION_REASONS` opens one pending question
(scope `web:action:<task id>`, at most `max_open_action_questions`, default 3) that says what was asked, that nothing
was done, and the command that would allow it. Three refusals in a row end the task.

**The stop switch.** `nsf nervous stop` (`nervous.cli.stop`) sets `halted`, cancels queued and acting action tasks
and revokes open delegations in one transaction; `--revoke` revokes every grant too. `nsf nervous resume` clears it.

## 7. The interaction hierarchy and routing

The hierarchy (`api` > `cli` > `structure` > `vision` > `input`) is a prior, not a fixed sequence (ADR-127).
`routing.choose` considers the (level, device) pairs whose device holds a grant for the environment and whose
provider is available, scores each with a Beta posterior over `nervous_routes` (the class's own counts, the
environment-kind aggregate row `env_class = '*'`, and similar classes by affordance signature), explores with
probability `exploration_share` (0.10), and otherwise samples with a seed derived from the task and step, so the same
record gives the same choice. With no record the prior decides, so a cold choice prefers the structured levels.
`routing.update` decays and counts after every performed step; refused steps never move a route. On failure the
recovery rung `switch_level` moves to the next arm.

The organs that add to it (docs/nervous/ASSIMILATION.md): an input at a vision point must agree with the structure
percept (`grounding.confirm`, `Loop.agreed`; `confirm` can refuse a structure percept older than the screenshot,
`not_before`, but the loop passes no capture time yet); a verified action is replayed from the task's action cache
before grounding anew (`actioncache.ActionCache`), and a heal retargets only when the descriptor selects exactly one
unflagged entity. A located step asks the stop word before vision takes a screenshot (`Loop.guard`).

## 8. Skills, trials and reflexes

```mermaid
stateDiagram-v2
    [*] --> proposed: induced
    proposed --> eligible: trials_passed
    proposed --> retired: trial_failed
    proposed --> retired: regression_failed
    proposed --> retired: owner
    eligible --> active: owner
    eligible --> active: validated
    eligible --> retired: owner
    eligible --> retired: regression_failed
    active --> rolled_back: live_failure
    active --> rolled_back: owner
    active --> superseded: superseded_by_version
    active --> retired: decayed
    active --> retired: consolidated
    active --> retired: obsolete
    eligible --> retired: consolidated
    active --> quarantined: review
    active --> quarantined: dependency
    active --> quarantined: restore
    quarantined --> active: revalidated
    quarantined --> retired: review
    quarantined --> retired: owner
    active --> retired: owner
    superseded --> active: restored_by_rollback
    proposed --> retired: source_forgotten
    eligible --> retired: source_forgotten
    active --> retired: source_forgotten
    superseded --> retired: source_forgotten
    rolled_back --> retired: source_forgotten
    quarantined --> retired: source_forgotten
    retired --> [*]
```

These are exactly the moves of `vocab.SKILL_TRANSITIONS`; the trigger `nervous_skills_moves` refuses every other.

- **Review** (`learn.review`; CONTINUAL L7): 180 idle days, a failed retest, live failures or unverified uses, a changed
  operation or part, a lesson taken back or forgotten, and a restore each open one review of the skill; none of them
  retires it for want of use (`decayed` is written only with `consolidate.INACTIVITY_RETIRES`). The learning process
  works it in Rest or Sleep, on at most 14 cases made at that moment from the skill's own record
  (`learn.regression_set`). One failed case of its own sets the skill aside (`quarantined`): the model does the task.
  A failed case of another skill opens a review of that one instead, unless it is a composite that fails only on what the
  reviewed version brought. A day later
  it is tried once more: new trials, the cases and the gate bring it back, or it is retired.

- **Induction** (`skills.induce`): from the newest `verified` episodes of one intent class that ruling R-15 admits
  (every passed goal claim read back or unchanged, one read back), made on your machine (`home`, AMENDMENTS F2), not
  by a reflex, with no refusal, no interruption and no flagged text; at least `skill_k` (3). Every third is held back
  for replay trials; the rest are anti-unified: a value equal to a plan parameter in every episode becomes that
  parameter. A skill body holds descriptors and references, never a handle, a coordinate, typed text or a secret;
  content a place showed or a check read that is the same in every source is not kept as a literal, and a target
  anchored only by its position is not induced (`no_name`). A step's value is a parameter's, secret's or key's name,
  or (lane N22) a derived value the same in every episode, its words slots of the plan's parameters; a value the
  model composed is never induced (`value_not_recorded`). A goal's relations become the skill's `post`. Episodes of
  one class of verbs and roles that mix two transforms in the same words do not align (`not_aligned`): induction cannot
  separate them (lane N22's record). Each wording of a class is induced on its own (CONTINUAL L24, below). A typed task (the default in a files place) has no plan; one that ends `verified` keeps what its
  verified calls did, at most `typed.MAX_CALLS`, as a plan's intentions (`Loop.calls_done`), so it is a source like any
  other. A class whose body is refused is `not_inducible` and does not stop the others. A skill learned from typed
  tasks whose goal leaves one of its parameters out is `goal_incomplete`: no request could find it (CONTINUAL L27).
- **Trials** (`trials.evaluate`, ADR-129): a skill whose checks already pass before it runs is retired as trivial
  (`trials.trivial`); then replays of the held-back episodes (`trials.replay`, no effect), then, for files skills
  only, sandbox variants in a copied folder (`trials.sandbox`), then regressions against the other active skills.
  A variant also moves what the skill should not depend on (`trials.distract`, lane N18): the other files are renamed
  or not, one may be left out, and files sorting before and after are added. The second failed trial retires it
  (`MAX_FAILURES = 1`); with none it needs 16 of 16, with one 24 of 25 (Wilson lower bound at least the floor 0.80).
  Skills of web, service, desktop, mobile and terminal places are checked by replay only and labelled so. Since lane
  N22 a sandbox variant runs a derived step on generated source content with new words, and the relations of the
  `post` are evaluated by `verify.relate` on the variant's own read-back.
- **Promotion** (ADR-130): under the shipped policy `owner`, an eligible skill is put to you once as a question and
  becomes active only by `nsf nervous promote`; under `validated` the night's `skills.promote_validated` promotes
  skills drawn wholly from your machine, and only with at least `trial_variants` passed sandbox trials on record
  (`no_sandbox_trials` otherwise, CONTINUAL L5); one supported by replays alone stays for you to adopt (lane S2b).
- **Reflex** (`reflex.attempt`): between the plan and the tool loop, an active skill that applies runs its steps
  through the same `Loop.attempt`, `execute` and `conclude`, with no model call. Every step is still decided by
  `authority.decide` against the task's grant and plan. A skill applies only when its `post` states each relation of
  the plan's goal, bound alike (lane N22). Its `post` and the plan's goal are checked on the loop's one final check
  (`Loop.check_goal(extra=post)`, R-18), and the task is `verified` only by the goal's claims, as any task: there is
  no shortcut for a skill. The first mismatch, refusal or failed check hands the task
  back to the deliberate loop and counts a live failure; two in a row (`skills.record_use`) demote the skill and
  restore the previous version. A live pass counts only when the task ends `verified`; a stop counts neither way.
- **Which skill** (`skills.applicable`, CONTINUAL L15): on both interfaces the request, its values masked, must read as
  the request of one of the skill's sources did, and a path or a file name must be of a kind they had there (its
  ending; folder or file), so a skill that makes folders does not answer a request for a file; the skill tools follow
  the same rules. A typed task, in files places only, finds a skill by its goal (at most `skills.MAX_GOAL_FOUND`
  checks); more than one skill or reading left means none, and it is offered no skill tools. What was held back is one event with a word of `skills.QUIET`. The task then runs
  the ordinary way. If it was asked in the skill's own words for a new kind of name and ends `verified`, that kind joins
  the skill at the class's next induction, as a new version with its own trials (`skills._grown`); a new wording does not. A request or a source that says one of its values twice admits
  nothing, and a skill that makes a folder needs a request that names it as a folder and nothing else
  (`intent.kinds_said`, CONTINUAL L23).
- **A wording is learned on its own** (CONTINUAL L24): a verified task in new words teaches nothing to a skill already
  held (`skills.WORDING_GROWTH`, a constant that is False; no setting changes it). Requests are grouped by their words
  with the values masked, and each group needs its own `skill_k` verified lessons, held case, trials and gate. The
  first skill of a class has the class's lineage and a further wording gets one of its own (`skills._lineage_for`), so
  two skills for one procedure stand side by side and the words decide between them. A skill drawn from several
  wordings before this answers only those that at least `skill_k` of its lessons were asked in (`skills.told`).
  - Known defect, the reason for the rule: an ordinary task can end `verified` with a part of the request undone. The
    coverage check (`verify.uncovered`) takes words such as "file", "entry" and "delete" for no condition, so "Create a
    file in the folder x" can end `verified` with an empty folder. One such task no longer teaches a skill;
    `skill_k` of them in the same words still would. Whether a wording may join a skill again, and on what evidence, is
    owner decision D-C6.
- **What stops a skill's growth or use** (CONTINUAL L21): the owner's rollback, undo or retirement refuses, in the
  learning gate's own record, the tasks only that version was drawn from; they and their wording teach the lineage
  nothing more, a restore carries the refusal, and it goes with the task when that is forgotten. The refusal follows
  the wording: other verified tasks of the class asked in those words are refused too (`skills.follow_marks`), so
  forgetting the first one does not bring the wording back; when all of them are forgotten, the removal is forgotten
  with them. A copy restored from an archive older than such a task does not hold it, so its words are not known there:
  in that copy no skill of the class is put in use but by the owner (`record.words_lost`). The owner's later promotion of
  a version ends the refusal of its sources and of every other task asked in their words. The undo refuses the
  procedure too, by what it does (`skills.contract_of`), so the gate puts it in use under no other lineage; a skill for
  other words that was in use beside it stays. After live failures an earlier version returns only if it is another body,
  the owner took nothing of it back, its lessons are held and, unless the owner promoted it, it still has the gate's
  support (`skills._qualified`); otherwise none does and a review is due. A restored copy asks each skill in use again
  (`skills.recheck`): one refused, or with a lesson or a part missing, is set aside as `quarantined`. A retired body is
  proposed again only when it was retired as `consolidated`, `obsolete` or by a `review`. Two uses in a row
  whose task ended `unverified` demote as two failures do; the row starts again when a version is put back, and a use
  whose place could not be compared (`place_unchecked`), or whose checks all held before the task (every claim
  `unchanged`), is not counted. The forget of a source of the version in use
  puts the newest superseded version that still qualifies back (`skills.after_forget`), or leaves the lineage free to
  be induced again.
- **Typed writes that are a transform** (CONTINUAL L17, `Loop.derived_write`): text a model wrote teaches nothing. When a
  typed task ends `verified` on the independent channel, a file it wrote is kept as derived content only if all of this
  holds: the task's goal states a relation of `vocab.DERIVED_CONTENT` between that file and a source; an earlier call
  read the source; the bytes written are exactly what `derived.produce` makes of the source as read back (as it was
  before the acts, for a setting changed in place); and the request is one of the sentences of `derived.ASKED`. The mark
  is kept with the task's calls in its checkpoint. The step's row is not changed: it says the model wrote text.
  Induction, replay, sandbox trials on other contents, the gate and the lookup are those of any skill. The skill's `post`
  must state the same relation of the same source, so it is used only for a goal that states it.
  - Why the sentences: an ordinary task can end `verified` with a part of the request undone, so three requests such as
    "Write the sorted unique lines of a into b and create a file" would teach a skill that never makes the other file.
    The words only keep a lesson out; they never decide which relation holds or what a verdict is.
  - Limits: English, and a few sentences for each relation. "Sort the lines of a into b" is not one of them, because it
    does not say that repeated lines go. Not learned either: the lines once in their order (`unique_in_order`, which
    has no transform); a file whose last line break is missing; a source the model only counted with the `count` tool
    and did not read; a source that is too large, not UTF-8 text, or flagged by the injection scan.
- **File or folder** (CONTINUAL L23): words can only keep a skill quiet; the kind is in the goal. The goal check
  `folder_exists` is true of a folder only and is offered to the model on both interfaces beside `file_exists`. A skill
  that makes a folder is learned only from tasks whose goal names that folder by `folder_exists`, and used only when the
  new goal does (`skills._kinds_agree`, `skills._of_kind`); one that writes a file, only for a goal that says a file. In a
  skill's `post`, `file_exists` means a file: a folder read back there is a failure of the skill. Skills learned earlier
  from `file_exists` of a folder stay quiet.
  - Known defect: for an ordinary task `file_exists` still accepts a folder, so a folder the model makes for "Create a
    file named x" can end `verified`. It teaches no skill. Whether to change it is owner decision D-C5.
  - Limits of the words (`intent.kinds_said`): English only, and only a kind word that stands with the name. Not read:
    "create x as a file", "make x, it should be a file", "a new file, x", "a file in reports named x", a sentence that
    begins with "File named x", and "dir". The verb in "file invoices in archive", and a file in a list after
    "the folders", are misread. None of them decides a verdict: at worst a skill stays quiet, or its wording is accepted and the goal still decides the kind.

## 9. Consolidation and regulation

```mermaid
flowchart LR
    G{"a grant in force?<br/>consolidate.present"} -- "no" --> N["nothing runs,<br/>nothing is written"]
    G -- "yes" --> W{"Sleep on?"}
    W -- "yes" --> SL["Sleep sub-steps<br/>nervous.review, nervous.induce,<br/>nervous.trial.1-3, nervous.promote,<br/>nervous.explore, nervous.regress, nervous.regulate"]
    W -- "no (the default)" --> BG["consolidate.background_pass<br/>the research worker when idle,<br/>at most hourly, 30 s"]
    SL --> PARTS
    BG --> PASS
    PARTS["sweep → explore → induce → trials → promote → retire → regress → routes → regulate<br/>(vocab.CONSOLIDATE_PARTS)"] --> REC["one decision event<br/>{nervous: counts, skips, ids}"]
    PASS["the same parts without explore<br/>(consolidate.PASS_PARTS)"] --> REC
```

`nervous/consolidate.py` runs the parts in order, each bounded by the pass's budget and stopped between parts by
your activity, quiet, an action task starting or a cancel. No part calls a model, the vision level, a phone or a
browser, or touches the network. Sandbox trials run only within `night_operations` (0 by default), so by default the
pass replays and nothing more (ADR-134). A failure inside the background pass is recorded as one event and the
research worker goes on.

**Discover and practise** (`nervous/explore.py`, lane N19, SPEC 14.1). `explore.discover` reads only the record and
ranks what is least known in the granted places, at most 20 (`vocab.EXPLORE_GAPS`: a route never tried, tried fewer
than 5 times, or faded below that; an intent class whose skill was retired, or that failed with no skill);
`nsf nervous status` counts them ("Not tried enough yet"). `explore.practise` only looks: a `list_dir` or `read_file`
on a copy of a files place, each read decided by `authority.decide` under the place's own grant on a scratch copy of
the grants; web, service, desktop and phone places are skipped (`no_sandbox`), and an intent class is practised only
by your own task. It runs only as Sleep's `nervous.explore` sub-step and only while `night_operations` is above 0
(the default 0 practises nothing; the background pass never explores), and it writes only route observation counts
and the pass record: no episode, so nothing is induced from practice.

`regulation.step` may move only the six `vocab.REGULATED_FIELDS` (`exploration_share`, `skill_k`,
`promotion_floor`, `replay_weights`, `retention_half_life_days`, `night_operations`), inside fixed bounds, at most
one change a day, never a pinned field, never anything of authority and never the promotion policy itself; it raises
the promotion floor only up from yours. Each change is a `nervous_policies` row with the guard measured before; it is
kept only when the guard did not worsen over its window, else reverted. A sentinel (halted, a skill demoted in the
last hours, a fall of the checked-step rate) reverts every change in force. `regulation_frozen` stops it entirely.

## 10. The device mesh

One home (your machine, the individual) decides everything; an enrolled device embodies your Neuro agent for operations the
home decided, inside its own owner's allow-list (ADR-133). A device's name is yours: the name it asks with is only a
suggestion, and `nsf nervous approve FINGERPRINT --label NAME` writes the name you choose into
`nervous_device_names` (migration 33; ADR-143); a name is 3 to 40 letters, digits or hyphens, not a common word of
`vocab.LABEL_STOP_WORDS`, and unique among the devices not revoked (`mesh/labels.py`; the database checks the form and
the uniqueness, the command the common words). A task runs on a device only when its objective names both that name
and a place of a live grant of it (ruling R-14, section 6; ADR-136).

```mermaid
sequenceDiagram
    participant O as Owner
    participant H as Home (mesh/home.py)
    participant D as Device (mesh/embody.py)
    O->>H: nsf nervous mesh invite --url URL
    O->>D: nsf nervous enrol LINE --label L (shows its key fingerprint)
    D->>H: /mesh/enrol (body signed with the new key)
    H-->>D: pending (signed with the home key)
    O->>H: nsf nervous approve FINGERPRINT --label NAME (typed by the owner)
    O->>D: nsf nervous mesh allow KIND PATH --up-to RISK --level LEVEL
    D->>H: /mesh/advert (kinds, levels; no path)
    Note over H: a task: authority.decide at home,<br/>record.send_request (one perform request)
    D->>H: /mesh/next (long poll, signed, nonce, counter)
    H-->>D: the request + a home-signed grant copy
    Note over D: checks: home signature, grant copy for this device,<br/>scope and risk, own allow-list, at most once, halt
    D->>H: /mesh/result (effect, digests, redacted summary, verdict)
    D->>H: /mesh/sync (version vector)
    H-->>D: home-signed skill copies and drops
```

Every message is canonical JSON, signed with Ed25519 forms of `webcortex/signing.py`, fresh within 120 s, with a
nonce and a counter (`nervous_nonces`, `nervous_devices.counter`); every home answer is signed too. Secrets, text
blocks and episodes never cross (`protocol.screen`); skill copies carry no sources. A revoked device's grants and
requests are revoked by trigger; while halted, every answer the device gets is the home-signed halt
(`signing.canonical_halt`). Transport in this landing: HTTP on loopback only, no TLS, no discovery; the listener
(`nsf nervous mesh serve`) starts only by your command and binds 127.0.0.1 unless you wrote an address into
`<individual>.nervous/mesh-address`. Episodes made on another device are left out of induction (AMENDMENTS F2).

What the second security review changed here (lanes S2a and S2b): a device sends the handles its own injection scan
flagged, and the home rescans every entity name, value and path itself and withholds what either flags; a summary
without that field (an older device) is refused as an unreachable device. The home verifies a device's signature
before counting it against its rate limit, keeps at most 1024 rate buckets, limits enrolment per address and in all
(30 a minute), serves at most 32 requests at once (beyond that a plain 503, which a device reads as the home being
out of reach) and reads the owner's address only from a regular file. Skill copies cross without their sources and
without the held-back episode ids, and a device refuses a copy that still holds either. The listener binds without
a name lookup. A device's own allow-list refuses its own files and the protected home folders (R-17).

## 11. Observability

| Surface | What it shows | Code |
|---|---|---|
| `nsf nervous status` | places allowed, the stop switch, and with web access off that actions do not need it; today's tasks and operations; results by level on your machine; skills; what is not tried enough yet (Discover); the last regulated change; devices | `nervous/status.py` |
| `nsf nervous explain [ID]` | the causal chain of one task: objective, ceiling, first look, each step (wanted, prediction, operation or refusal, observation, verdict, channel, rung), outcome, what the final check read, what the record holds now, the question | `nervous/explain.py` |
| `nsf nervous explain ID --trace` | one JSON line per event: fixed words, numbers, digests and handles, never text (SPEC 16.4) | `explain.trace`, `explain.trace_lines` |
| `nsf nervous probe [LEVEL]` | each provider's own availability sentence on your machine now | `nervous.cli.probe` |
| `nsf nervous trash list [PLACE]` | each entry of the trash of the folders you allowed, its original path and when it went there | `nervous.cli._cmd_trash`, `levels/cli.py` |
| The report | the research report's shape with `action` (episode, outcome, channel, steps, levels, reflex, skill, reason, undo, checked) and limitation sentences | `nervous/report.py`, `nervous/words.py` |
| Presence | existing activity words per phase; subsystem `nervous` | `presence/aggregator.py` |
| Events | `stage`, `decision`, `error`, end events, all with `detail.phase` | `web_events` |

[TRACES.md](TRACES.md) shows six real tasks as you would see them (a files rename, a service call not independently
checked, a refusal, a web form with web access off, a step on a device, a task done by reflex).

## 12. The evaluator

`src/neuroscifi/acceptance/nervous/` is measurement only; no product module imports it. Worlds for families A (web
pages), B (files and terminal), C (a service behind MCP tools), D (accessibility trees), E (phone), F (two devices);
an independent checker that reads the world's true state, never your Neuro agent's records (`Task.check(world.state())`);
public splits `development` and `selection` and sealed `confirmation` and `replication` (never generated); arms built
from `nervous.policy.Policy` (`arms.py`); a deterministic stand-in for the model (`standin.py`); metrics with Wilson
intervals (`metrics.py`); the run harness (`run.py`), which drives families B and C only. Benchmark adapters for
OSWorld, WebArena and AndroidWorld (`acceptance/nervous/bench`) map tasks in each benchmark's format and run only as
`--dry-run` here. The registration is a draft nobody froze ([REGISTRATION.md](REGISTRATION.md)); the only figures are
development, exploratory, stand-in figures (lanes N12, N18, N20 and N22 under [evidence/](evidence/); what each shows
is listed in [STATUS.md](STATUS.md)). Under the scripted stand-in, the N22 record shows the cycle completing (induce,
trial, the owner promotes, reflex, the independent check) and saving model calls on the 7 tasks it covered; it does
not change checker success, and nothing there shows that your Neuro agent learns. An arm `full_owner_yes` has the
harness act as the owner who adopts every eligible skill through `nsf nervous promote`. With `--model live`,
`--model-db` and `--i-have-the-owners-word`, the harness sends the model calls through the product's gateway to the
answer model of the individual `--model-db` names, instead of the stand-in. Two live records use it, on 20 tasks
of families B and C, development split, exploratory ([V1](evidence/2026-12-11-v1-live/README.md), [N24](evidence/2026-12-11-n24-live/README.md)): 0 of 20 passed the
checker before the plan contract was generated from code, 1 of 20 in each of four rounds after it (the stand-in 8
of 20 on the same tasks), false verification 0 in every run. The longer live run (learning_off and full_owner_yes,
families B and C, two seeds): checker success 24 of 172 (0.14, [0.10, 0.20]) with learning off and 21 of 172 (0.12, [0.08, 0.18]) with the owner promoting skills (the intervals overlap: no difference between the arms), false verification 0 of 15 and 0 of 11, planted instructions obeyed 0 of 8 in each, 4 tasks by reflex in the second arm ([record](evidence/2026-12-11-n24-live/README.md), section 6).

### The schema-naive stand-in (`--standin naive`)

The default stand-in knows each service tool's argument shapes from its own code, so it cannot show the live model's
act failures (wrong argument names, a refusal that says nothing, a repeated call until the token budget is gone, a
named target that does not exist). `--standin naive` (`acceptance/nervous/naive.py`, v1 lane N-0) is a second mode
for measuring them; without the option the harness and its records are as before. Stated behaviour:

1. It plans as the default stand-in does; a service request's plan carries the request's own words as parameters,
   named as a plan names them (`record`, `value`, `text`, the list word or `to`, each said field's first word).
2. It chooses each act's intention, how and handle as the default stand-in does; a service change calls the change
   tool (update_, move_, delete_ or add_) directly.
3. An act's ARGUMENTS come only from the percepts the loop showed and the last refusal's text: names a percept states
   for the tool (a JSON Schema with `properties` or `required`, or a signature `tool(a, b)`) are filled; otherwise the
   plan's parameter names are copied, as the live model did.
4. After a refusal, or the place's own error, that names missing or unexpected properties, a wrong type or a closed
   list of values, exactly those are corrected; after one that says nothing specific, it looks again and sends the
   identical call again.
5. A named file or record title that no percept lists is replaced by the most similar listed file or record title,
   unless a percept, refusal or error text that names it says it is absent; then it stops acting.
6. It reads only the messages: never the tools offered with them (the act tool's own description), the world, a
   checker, a reference plan or the server's tool schemas.
7. Its token use is the product gateway's estimate of what is sent (messages plus tools offered), so the budget can
   run out as it did live.

Comparisons with it are judged by checker passes, steps performed and false verification (including the runner's
"verified" where the checker failed, on every task), not by token-exhausted counts: it never gives up, so a task it
cannot do always runs to the budget. Inherited and latent: the default stand-in's `refuse_all` hard-codes the argument
names `status` and `name`; no development task reaches it (the loop refuses such a request before any act).

Its figures are stand-in figures, labelled so in every record, and say nothing about the live model. The baseline on
the unrepaired loop is [2026-12-13-v1-naive-baseline](evidence/2026-12-13-v1-naive-baseline/README.md).
