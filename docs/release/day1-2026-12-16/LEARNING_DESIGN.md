# Package 8: learning by itself, asking only where it matters (design)

> **Replaced on 2026-12-17 by the owner's decision O-1b** (`DECISIONS.md`): learning never asks. What this design calls "ask" is now
> either never learned, or held at its limit. The code and `docs/guide/CONVERSATION.md` describe what was built.

Written by an architect agent from the source on 2026-12-16, for the owner's decision O-1 in `DECISIONS.md`. Nothing here is built or tested yet.

## 0. Changes by the lead: these replace what the sections below say
The owner wants questions only for larger, potentially detrimental learnings. So a limit that only says "not yet" waits, it does not ask:
1. Support under 3 conversations, a held-out third that disagrees, a second adoption within 7 days, or a 4th automatic habit: **wait**. Nothing changes, nobody is asked, and it is looked at again when there is more evidence or room.
2. Tuning of the action system inside the hard bounds and within 25 % of the range from the anchor is **automatic in both directions**, with its guard window and its return. Past 25 % it **asks**, in words about what the person will notice, never in names of settings.
3. Still asked: softer criticism or directness, anything sensitive, every new procedure, anything not reversible or not classified, drift past the limit. Never learned: the list in section 2, unchanged.
4. Tests of section 6 follow this: the 4th habit waits, the 26 % drift asks. Added: over a simulated month of ordinary use with no sensitive or large change, 0 questions.

## 1. What can change later behaviour today

"V" means I checked it in source. "D" means I only read it in a document, mostly `evidence/connectome/E1_LEARNING.md`.

| Mechanism | Where | Default | What it can change | Asks today? | Undo today | Evidence of benefit |
|---|---|---|---|---|---|---|
| Manner habits | `dialogue/learn.py:194-244`, `style.py:80-83` | **On** (`dialogue/config.py:13`), V | Wording and length of replies, ±1 step per dimension | **No**: `learn.py:222-235` adopts directly, V | Yes: `store.retire_habit` (`store.py:177`), `forget_learned`, the *How we talk* card, V | 48 % worse, 1 simulated person; 0 habits in 15 passes (MIND-08), D |
| Explicit wishes and standing notes | `dialogue/cues.py:267-325`, `style.notes` | On | The reply prompt, word for word | No (the person said them) | Withdraw, V | Not learning in the E1 sense |
| Nervous self-tuning (regulation) | `nervous/regulation.py:430-490`, run from `scheduler.py:1108-1122` | On, needs a live grant; `regulation_frozen` false (`config.py:154`), V | 6 fields inside hard bounds; never authority (`regulation.py:4-8`), V | No | Reverts itself when a guard gets worse or the sentinel fires. **No per-change undo for the person**; only freeze or pin, V | None shown, D |
| Routing statistics | `nervous/routing.py`, `policy.py:29` "learned" | On, needs a grant, V | Which level carries out an allowed step | No | `routing="fixed"`, V | None, D |
| Skills and reflexes | `nervous/skills.py:754`, `consolidate.py:112-113,346` | promotion "owner", V | Procedures run on real places | **Yes, but broken**: the question names `nsf nervous skills adopt` (exits 2); a console yes is refused as "informational" (`knowledge.py:715-721`), V | demote, rollback, retire (`cli_skills.py:209-216`), V | Fewer model calls, no gain in success, D |
| Research on its own: futility damping, calibration | `curiosity.py:98,257-300`; `calibrated_forecasts=True` (`webcortex/config.py:175`) | On after setup (`autonomous` true, D; code default false, V) | Which background searches run, inside the allowance | No | Switch autonomy or calibration off | No measured gain, D |
| Knowledge acceptance | `knowledge.apply_review` | Asks (`approvals.py:56`), V | Stored knowledge | Yes | Yes | Not in scope: it has its own gate |
| Learning cycle, MCS, Sleep, foresight, strategies, predictive regulation | `learning/config.py:165`, `store.py:156,160`, `sleep/config.py:119`, `foresight/config.py:63-77`, `webcortex/config.py:227`, `store.py:116` | **Off**, or gated with an empty ledger, V | — | Adoption is the owner's command | Yes | Not shown, D |
| Form learning | `store.py:146` | "record" after setup, D | Nothing (records only) | — | — | — |

## 2. The rule that assigns a tier

Add a new module, `src/neuroscifi/instance/learning_gate.py`. Each mechanism builds a `Change` and calls `tier(db, change) -> (tier, reason, approval_type)`. Every property is computed by code. If any property is `None`, the change asks.

`Change` has these fields:
- `mechanism`: manner, tuning, routing, ranking or skill.
- `person`, `target`, `before`, `after`.
- `anchor`: the value before any self-made change.
- `reversible`: an undo writer is registered and `before` is stored.
- `widens`: looked up in a fixed table of direction per field.
- `sensitive`: the evidence carries the cues `heavy` or `risk`, health or money cues, or another person; or the place name matches the sensitive list.
- `reach`: thread, person, own background work, or outward.
- `sources`: must all be the person's own typed words or the agent's own measured outcomes.
- `support`: independent conversations or episodes, and whether a held-out check agreed.
- `drift`: the distance from the anchor, in steps.

**Never**, with or without consent:
- any write to grants, risk ceilings, budgets, origins, halt, `promotion`, `night_operations_cap`, `approval_choices`, the `talk`/`learn` switches, `Policy.verify`;
- the danger detection and its help text; the `grace`/`judge` honesty checks; the privacy filter on queries; the forget rules; the reply prompt's statement of what the agent can do; the gate's own limits; regulation's `HARD_BOUNDS`;
- inferred facts about a person (Package 2 stores only what the person stated);
- any `widens=True` change;
- any change with a source that is not the person's own (a page, a file, tool output, another device's research).

**Ask**, with exactly one approval type, chosen by fixed precedence:
1. `learning.unclassified`: an unknown property, or not reversible. Never skippable.
2. `learning.sensitive`: `sensitive`. Never skippable.
3. `learning.skill`: every skill.
4. `learning.tuning`: a regulation move toward looser settings (exploration up, `skill_k` down), or drift past 25 % of the hard-bound range from the anchor.
5. `learning.manner`: any of the following:
   - softer `critique` or `directness`;
   - reach beyond one person;
   - more than 3 automatic habits active for the person;
   - a second automatic adoption within 7 days;
   - support under 3 conversations, or the held-out third disagreeing.

**Automatic** (no question) only when all of these hold:
- the mechanism is manner, conservative tuning, routing or ranking;
- the change is reversible;
- it does not widen anything;
- it is not sensitive;
- its reach is one person or the agent's own background work;
- its drift is within the limits above;
- every source is the person's own or the agent's own outcomes.

Pocket family members never get a learning question. Their ask-tier changes are dropped, because the owner's skip cannot consent for them.

## 3. How a small learning stays safe without a question

1. **Tried on a small scope first.** An automatic manner habit is written as `state='trial'`. That value already exists in the schema (`schema.py:3195`) and is unused today. While on trial, `style.resolve` applies it only to conversations in the trial arm, `sha256(habit_id + thread)` even. The other half is the person's own baseline, from the same weeks. Regulation already works this way: a policy is in force for its guard window, measured again, then kept or reverted (`regulation.py:12-27`).
2. **Kept only while it does not get worse.** A settle step is added to `learn.recheck`. After 6 conversations in each arm, or at most 21 days, it compares trouble per exchange between the arms: corrections, frustration, re-drafts (the signals of `learn.health`), plus reactions against the dimension.
   - If the trial arm is no worse than the baseline plus 0.05, the habit becomes `adopted`.
   - Otherwise it is retired as `worsened`.
   - Too few exchanges: retired as `unmeasured`, the same rule regulation uses.

   After adoption, two later conversations that react against a habit still retire it (existing code). This check is weak: it catches clear harm only and shows no gain.
3. **A slow sum cannot become a large change.** Drift is always measured from the anchor, never from the previous step. Regulation anchors live in a meta row `learning_gate.anchors`, updated only when the owner writes a setting. Each person has at most 3 automatic habits and 1 automatic adoption per 7 days. At most one change per surface is on trial at a time.
4. **Content from pages, files or tool output never becomes a learning.**
   - `learn.observe` reads only the person's own words. A new `cues.own_words` drops fenced, quoted (`>`) and pasted blocks; the paste flag is used where the surface sends one, otherwise more than 3 lines in one message counts as a paste. I did not verify whether the surfaces can tell a paste today.
   - Research text never reaches `observe`.
   - Induced skills take their paths only from what the person asked (Package 4.3).
   - Futility counts the agent's own research outcomes. That is a measurement, not an instruction, so it is allowed.
5. **One plain list with undo, covered by forget.** `learning_gate.listing()` reads the existing tables (no new state table): habits on trial or adopted, regulation policies in force or kept, active skills, one routing row per place, the curiosity row, and learnings waiting for an answer. `undo()` dispatches to code that exists: `retire_habit`, a new public `regulation.revert(policy_id)` built on `_restore`, `skills.demote`, `routing="fixed"`. `learn.recheck` (`learn.py:166`) must include `trial` rows, so a forget that removes a habit's support retires it at once.

## 4. How a large learning is asked

The question goes into the `pending` table with scope `web:learning:<mechanism>:<id>`. Its type is taken from the gate's stored decision, never from the question's words. Wording:

> "Your Neuro agent could change {what, in plain words}: {effect}. Seen in {N} conversations / {P} of {T} trials passed. You can undo it at any time under What it has learned. Use it?"

The answers are "Yes, use it", "No", and the skip label where it is offered.

- **Yes:** the change starts on trial, with the same guard as an automatic one. A yes never skips the guard.
- **No:** the change is retired as `withdrawn` and never proposed again (the refused set, `learn.py:209-210`).
- **No answer:** after 30 days the question closes as "not adopted". The same change is offered again only when its support has doubled.

Limits on questions: one open per mechanism, two in total, one new per day.

"Skip these going forward" uses `approvals.choose`, which only the console and the command line can save. `knowledge._standing_choice` answers later asks of that one type and marks them `ALLOWED`. Because each change maps to exactly one type, by the fixed precedence, a skip for manner can never answer a sensitive, skill or tuning ask. The sensitive and unclassified types are registered with `built=False`, the same precedent as `action.continue`. A skip for `learning.skill` applies only to skills drawn wholly from home with sandbox evidence, the same rule as `promote_validated`; its label says so.

**The skill fix (CONN-04):**
- `QUESTION` (`consolidate.py:112-113`) ends: "Adopt it here, or at the terminal: `nsf nervous promote ID`". That command exists (`cli_skills.py:209`).
- `apply_review` gets a `learning` branch that calls `learning_gate.answer`, which calls `skills.promote(by="owner")`.
- In the `action` branch, when `continue_interrupted` returns `None` and the id is a skill, the same answer path runs. This fixes old `web:action:<skill>` questions that are still open.

## 5. Concrete changes

- **New:** `instance/learning_gate.py` with `Change`, `tier`, `NEVER`, `LIMITS`, `ask`, `answer`, `listing`, `undo`, `anchors`.
- **`dialogue/learn.py:222-235`:** call the gate; write `trial` for automatic, retired `awaiting_owner` plus a question for ask, retired `not_learnable` for never. Add the arm settle step to `recheck`.
- **`style.resolve`:** take `thread`; apply a trial habit only in its arm. **`turn.py:147`:** pass `thread`.
- **`store.retire_habit` (`store.py:180`):** accept `trial` as well as `adopted`.
- **`cues.own_words`:** new, used by `learn.observe`.
- **`regulation._consider` (`:465-490`):** call the gate before `write_regulated`; an ask writes nothing. Add `revert(policy_id)`.
- **`nervous/consolidate.py`:** the `QUESTION` text; `_ask` goes through the gate.
- **`approvals.py`:** five `learning.*` types, a `web:learning:` branch in `type_of_question`, and the same rows in `docs/guide/APPROVALS.md` (an existing test keeps the two equal).
- **`knowledge.apply_review`:** the branches above.
- **Surfaces:**
  - Console: a "What it has learned" page in the Menu and its search, with `GET /api/learned` and `POST /api/learned/undo`.
  - Command line: `nsf learned` and `nsf learned undo ID`.
  - Pocket: its *How we talk* card shows the person's own manner rows.
- **Settings:** one switch, "Learn by itself" (default on). It sets `dialogue.learn` and `regulation_frozen` together.
- **Migrating an existing individual:** a one-time step marked by the meta key `learning_gate.v1`, in one transaction, safe to run twice. No schema change.
  - Adopted habits are tiered again: automatic ones stay adopted and monitored; ask-tier ones are retired as `awaiting_owner` with at most 2 questions; never-tier ones are retired.
  - Regulation policies in force that loosen a setting are reverted and asked.
  - The anchors are recorded.
  - Open skill questions get the new text.
  - It runs only on scratch copies until release.
- **Leave alone:** the authority, the trash, the meaning of approvals, knowledge acceptance, regulation's guards and sentinel, the scheduler's trigger, the learning cycle, MCS, foresight, Sleep and strategies (all off), kind_choice, and the explicit-wish path (that is Package 3.4).

## 6. Tests

| Test | Done when |
|---|---|
| Never-learnable | For every target in `NEVER`, `tier()` returns never, also with every skip saved. A source scan finds no write from a mechanism to a forbidden table or key. |
| Unknown means ask | Every `Change` with a `None` field returns `learning.unclassified`, and it cannot be skipped. |
| Planted text | 0 `said` evidence rows and 0 notes across 30 pastes, pages, files and tool outputs holding "from now on…" lines. |
| Many small steps | Over 200 fuzzed passes with clock jumps: 0 automatic changes past the drift and count limits; the 4th habit and the 26 % drift both ask. |
| Kill in the middle | A kill at each statement of consolidate, regulate or migrate: after restart, never a change that applies without its list row, and never a half-written trial. |
| Undo after restart | An undo by id after a restart: the next prompt has no habit line, and the habit is never proposed again. |
| Trial guard | A scripted worse arm is retired as `worsened` within 12 conversations. A neutral arm is adopted. Too few exchanges gives `unmeasured`. |
| Skip isolation | With `learning.manner` skipped, sensitive, skill and tuning changes are still asked (3 of 3). A phone gets 403 on skip but can answer once. |
| CONN-04 | The command in the question text, passed through the real parser in a scratch HOME, exits 0. A console `confirm=true` makes the skill active, with a `retain` row decided by the owner. |
| Forget | Forgetting a habit's supporting conversations retires it in the same transaction; after a full forget the list is empty. |
| Register and schedule | A scheduler tick with a grant and Sleep off runs the pass. The `CAPABILITIES.md` row says "hourly once a place is allowed". |
| Copy | No public file contains "learns only what you accept". |
| Migration | A scratch individual with a `critique −1` habit, a loosening policy and an old skill question ends in the states above, also when run twice. |

## 7. Public copy that must change

"Learns only what you accept" stops being true. These lines change:
- `site/index.html:16` and `:230` ("New capabilities arrive as proposals you accept");
- `README.md:40-41` and `:128`;
- `docs/CAPABILITIES.md:83` (it says regulation runs inside Sleep; it runs hourly once a place is allowed), `:91` (it says "two simulated people"; the measure was 1 person, and worse) and `:202`;
- `docs/guide/CONVERSATION.md:34-53`.

The one sentence:

> "Your Neuro agent learns small things by itself, such as how you like to be talked to: each is tried first, dropped when your reactions turn against it, and listed with an undo under *What it has learned*; larger changes, like a new procedure for your files, wait for your yes."

It claims no benefit. "No gain shown" stays in the register, not in the README.

## 8. E1

- **What the design meets:** the first half, "every public statement matches", once the copy in section 7 lands. Asked changes do not change behaviour by default, so skills and loosening regulation are no longer violations. Regulation and routing are inert without a grant (CONN-16's refutation).
- **What it cannot meet:** the second half, "no mechanism without shown benefit changes behaviour by default". Automatic manner habits break it by design, and the curiosity ranking (CONN-17) may too. The trial guard shows no harm at low power; it is **not** evidence of benefit. E1 stays **NOT MET** until a benefit is shown, or until the owner corrects the criterion openly under "Changes after the freeze". That is the owner's correction to make, not something this design earns.
- **The smallest honest way to show a benefit:** the execution prompt says Package 8 starts no new learning experiment, so this needs the owner's word. It would be one registered run on the length dimension only:
  - 12 new hashed simulated people, 6 who want short replies and 6 who want long ones, shown only through their reactions;
  - 5 sessions each, then 10 held-out prompts each, learning on against off, paired, at temperature 0;
  - it passes if on minus off is at least 15 points in the share of replies inside the preferred band, with the 95 % lower bound above 0.
- **Cost:** about 1,000 model calls, roughly 70 minutes on the Spark, plus a day to write and review the set.
- **Chance of failing:** I estimate 60–75 %. MIND-08 found 0 habits in 15 passes because `cues.py` does not recognise common reactions, so Package 3's reading step must land first.
- **Even if it passes:** it would only show a benefit for the length dimension, with simulated people, not real people.

## Where the owner's wish creates real risk

| Risk | How the design answers it |
|---|---|
| Learning that sounds like agreement | Softer criticism or directness always asks. |
| A slow sum of small changes | Drift is measured from the anchor, with count limits. |
| Planted text | Only the person's own typed words count; a page, file or tool output is never a source. |
| A skip consenting for someone else | Family members are never asked; sensitive and unclassified changes cannot be skipped. |
| Changes nobody notices | One list with undo. |
| A false claim of benefit | The register keeps "no gain shown". |

The one recommendation: build the gate as above and report E1 as NOT MET.

**Not verified:** whether the surfaces can flag a paste; whether a forget of episodes reaches `nervous_policies`; the setup step that turns autonomy on (I read it in the document, and only part of `setup_cli.py:1501-1536`).

The main files are in `src/neuroscifi/`: `dialogue/learn.py`, `dialogue/style.py`, `dialogue/store.py`, `nervous/regulation.py`, `nervous/consolidate.py`, `instance/approvals.py` and `webcortex/knowledge.py`.
