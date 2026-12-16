# Integration map: one individual, or modules beside each other?

Lane `connectome`, UAT 2026-12-16. Subject **S-main** = worktree `uat`, `src/neuroscifi` (product source unchanged since
ba24db97). Spot checks on **S-pub** = tag 7168f538 with `git show`. No model was called and no network was used.
The stand-in models only record what they receive, and the drivers block every non-unix socket. Nothing was fixed.
Evidence kinds: **D** deterministic; **S** scripted stand-in model (fixed replies such as "Okay, noted.", so S shows *what
reaches the model*, not what a real model would answer); **C** code reading only. No real person took part: "the person"
below is the scripted driver.

## What ran

All four drivers start in a scratch HOME under `/tmp/claude-1000/uat/connectome/map/h{a,b,c,d}`, with every XDG directory
and TMPDIR there too, and NSF_DB unset. Each wraps the run in `CAP=2G /home/rohn/neuroscifi/.omc/bin/capped`. The
individual is made with `nsf setup --without search --without model --without memory --without voice --without vision
--json`, or with `store.create` / `harness.create`.

| Driver (scripts/) | Command | Entry points driven | Raw (raw/) |
|---|---|---|---|
| `map_a_talk.py` | `source scripts/map_a_env.sh; capped $PY scripts/map_a_talk.py raw/` | console `POST /api/web/tasks` → `_talked` → `door.kept` → `turn.answer`; Pocket `talked_reply`; voice `Bridge.handle` (owner and family `Principal`); research via `route=research` → `orchestrator.run` with `FixtureWeb` + recording `CorpusProvider`; `knowledge.review` accept | `map_a_flows.json`, `map_a_prompts.txt` (46 prompts), `map_a_tokens.txt`, `map_a_notes.txt` |
| `map_b_action.py` | `source scripts/map_b_env.sh; capped $PY scripts/map_b_action.py <copy>/individual.sqlite raw/` | console `_web_submit` (talk, mode act, "what changed?"); `scheduler.claim_next` → `orchestrator.run` → `nervous.runner.run` with `tests/nervous/nervous_loopkit.Scripted` via `loop.gateway_for`; `nsf nervous grant/promote`; `consolidate.run_pass`; `whatchanged.build`; `resume.answer`; `server._pending/_resolve`; Sleep `cycle.start_now/advance` on twin copies | `map_b_flows.json`, `map_b_prompts.txt` |
| `map_c_cross.py` | `capped $PY scripts/map_c_cross.py` | `turn.answer` (stand-in); `knowledge.assert_fact`; projects; monitors; `autonomy.goals/candidates/idle`; `curiosity.rank`; `resources.policy.background_gate`; `internal_state.snapshot`; `self_description` | `map_c_cross.json`, `map_c_prompts.txt` |
| `map_d_episodic.py` | `source scripts/map_d_env.sh; capped $PY scripts/map_d_episodic.py $D/w raw/` | 3 simulated days through console `_web_submit` (talk, 2 research, 1 action with `journey_c._act` + `StandinGateway`); day-4 questions; `scheduler.work(once=True, idle=True, clock=…)` at +179/181/190 d | `map_d_episodic.json`, `map_d_prompt_day4_q1.json` |

**Clock.** Every entry point takes `now`; the drivers pass it explicitly, set `time.time = lambda: CLOCK[0]`, and give the
worker `clock=lambda: CLOCK[0]` (`time.monotonic` stays real). **Model seams** (as tests use them): `dialogue.turn._gateway`
(covers `answer()` and the worker's dialogue pass), `kind_choice._gateway`, `services.inference`, `nervous.loop.gateway_for`.

## Source × consumer

Legend: **P** proven by execution · **I** wired, inert by default · **N** not wired · **c** wired, read in code only, not
executed · **-** not applicable · **n/e** not examined.

| source ↓ / consumer → | talk | research | action plan | resume / what-changed | Pocket | voice | curiosity | sleep |
|---|---|---|---|---|---|---|---|---|
| talk (what was said) | P¹ | N | N | N | P² | P² | N | I |
| research conclusion | P³ | P⁴ | N | P | c | c | c | I |
| correction | P⁵ | N | N | N | - | - | N | N |
| action result | N | c⁶ | N⁷ | P | N | N | n/e | I |
| failed action | N | n/e | N⁷ | P | N | N | n/e | I |
| skill | N | - | P⁸ | - | N⁹ | N | - | I |
| sleep | I | I | N | - | - | - | n/e | - |
| foresight / MCS / learning | N | I | I | N | N | N | I | I |
| executive | N | N | N | N | N | I¹⁰ | N | I |
| presence / meaning | N | N | N | N | N¹¹ | N | N | N |
| curiosity | N¹² | P | - | n/e | n/e | n/e | - | I |
| working memory | N | P | N | - | c | c | - | - |
| internal state | N | P¹³ | N | - | - | - | P¹³ | I |
| time | N | P¹⁴ | N | P | N | N | P¹⁵ | I |
| identity | N¹⁶ | N | N | - | P¹⁷ | P¹⁷ | - | - |

Notes to the cells: ¹ same conversation as history; a new conversation (>3 h) only by shared words (CONN-03); "call me Sam"
becomes a standing note. ² the owner's own Pocket and voice share the console's conversation; a family member's are kept
apart both ways. ³ only research finished in this conversation or the hour before; accepted knowledge if ≥2 shared words
(CONN-08). ⁴ `as_of` date and `working_memory` arrive in the research-answer prompt. ⁵ raw history only. ⁶ `working_memory`
includes `resume.card`; not executed. ⁷ plan prompt is only `{objective, environment, controls_by_role}`; a goal failure
reaches the next *step* prompt (narratives); refusals reach nothing. ⁸ by reflex once promoted; never in the plan prompt.
⁹ Pocket never shows the skill question. ¹⁰ "what are you doing" calls `decide`, null with 0 epochs. ¹¹ UI only. ¹² talk takes
user-initiated research only. ¹³ critical memory pressure stops autonomous research. ¹⁴ `as_of`. ¹⁵ knowledge age. ¹⁶ no name
store; only a "call me X" note. ¹⁷ `person` column separates family from owner; no prompt says who is speaking.

## Per-flow list

Producer → consumer, with file:line. Kinds: D, S, C.

| # | Flow | Class | Producer → consumer (or gap) | Ev | Evidence |
|---|---|---|---|---|---|
| 1 | "I'm vegetarian", "my sister is called Mira", "my name is Sam" → knowledge, beliefs | N | turn.py:219 `add_turn`; learn.py:36 `observe` (style only) → no writer | D | Only `dialogue_turns` +1 each; web_knowledge, premises and episodes all 0. `grep -rn "knowledge\.\|premises\.\|web_knowledge" src/neuroscifi/dialogue` finds none |
| 2 | "I prefer short answers" → later talk | P | cues/learn → `dialogue_evidence` → style.resolve turn.py:147 → compose.py:123-127 | S | "Length: clearly shorter than feels natural" in every later prompt |
| 3 | Talk fact → later talk, same conversation | P | store.py:44 `turns(thread)` → compose.py:170 | S | "my sister is called Mira" arrives as history |
| 4 | Talk fact → later talk, new conversation | P (wrong) | turn.py:155 `route.similar` (least 0.22, limit 3) → compose.py:149 | S | 5 h later, "what's my sister's name?" recalls "my name is Sam" and never Mira; "what should I cook tonight?" never recalls "vegetarian" |
| 5 | "call me Sam" → every later prompt | P | cues.py:299 `_CALL` → style.py:87 notes → compose.py:124 | S | `- They said: "call me Sam"`. "my name is Sam" produces no note (raw/map_a_notes.txt) |
| 6 | Talk fact → research query or prompt | N | queries are built from the objective; kind_choice.py:258 facts; working_memory.py:84 reads web_* only | S | "recipes for dinner tonight" searched `recipes dinner`; no person text reached the prompt |
| 7 | Talk → action plan prompt (incl. "keep my photos folder untouched") | N | gap nervous/loop.py:860-881 (ruling A5) | S | Plan user message verbatim: `{"controls_by_role":{"file":2},"environment":{…},"objective":"Create a file notes.txt…"}`. `grep -rn dialogue src/neuroscifi/nervous` finds none |
| 8 | Talk → autonomy and curiosity topics | N | autonomy.py:591-598 `goals`, :680-871; curiosity.py:257-376 read web_* only | S+D | After "I love sourdough baking" and "I care about Rust async", goals=[] |
| 9 | Owner's console, own Pocket and voice share one conversation | P | store.py:37 `thread_for(person)` → turn.py:134 | S | Own-device Pocket and owner voice prompts carry the console turns |
| 10 | Family (Pocket, voice) separated from the owner | P | pocket/server.py:866 `talk_person`; voice/http.py:282 → `person` column | S | The family's "what's my name?" sees no owner turns, and the reverse holds |
| 11 | Research conclusion → talk within the hour | P | turn.py:50 `_research` → compose.py:152 | S | "you researched … the checked answer was: …11 January 2027…" |
| 12 | Research conclusion → talk more than 1 h later | I | turn.py:156 window `now-3600`; `_known` takes accepted items only (turn.py:85) | S | 4 h after: no Remembered block; the item stays provisional |
| 13 | Accepted knowledge → talk | P | knowledge.py:789 review → turn.py:78 `_known` (≥2 shared words, owner only) | S | "you hold, from research they accepted: …" |
| 14 | Correction in talk → knowledge, premises, beliefs | N | none; `premises.mark` callers are only recheck.py:255 and reflection.py:165 | D | The disputed item stays accepted, with 0 rechecks, and is recalled next turn |
| 15 | Verified action → talk "what did you do today?" | N | turn.py:55-58 `_research` filters `mode<>'act'`; compose.py:146 has no action input | S | No notes.txt and no task in the prompt |
| 16 | Action → what-changed | P | orchestrator result → whatchanged.py:136 `prior_conclusion` | D | "Your Neuro agent did what was asked … notes.txt" |
| 17 | Action → resume | P (thin) | resume.py:156 `_effects` → card `completed_effects` | D | Gives the episode, outcome and steps; no file path |
| 18 | Console "what changed?" after failures | P (degraded) | resume.py:86-93 lists unresolved work first | D | A which-task question listing the 4 failed tasks; the verified action is not offered |
| 19 | Failed action → stored | P | loop.ended → `nervous_episodes.outcome`, task `failed`, `pending web:action:` | D | refused risk_above_grant, refused target_absent, and a failed goal are all stored |
| 20 | Goal failure → next step prompt | P | organs/reflection.py:228-229 → loop.py:2296 | S | The step prompt's `narratives` carries `{"outcome":"failed","lesson":…}` |
| 21 | Failure → next plan prompt; refusal → any prompt | N | loop.py:869 (A5); reflection.py:228-229 leaves out refused episodes | S | Same plan shape as before; `narratives:[]` |
| 22 | 3 verified renames → skill induced → owner asked | P (console) / N (Pocket) | consolidate.py:350 `_ask` → console/server.py:176 `_pending` | D | 16 of 16 trials passed, state eligible; Pocket has no pending reader |
| 23 | Owner answers the skill question | N (broken) | consolidate.py:113 names `nsf nervous skills adopt ID`; knowledge.py:716-721 | D | The command exits 2; the console's yes is refused as "informational" |
| 24 | Promoted skill → next task | P | skills.py:754 → reflex.py:120 (loop.py:2300) | S+D | The next rename makes only `["nervous_plan"]` calls; the episode has `reflex=1` |
| 25 | Sleep night → later behaviour | I | Sleep off by default (sleep/config.py:119). On a copy, 44 steps ran | D+S | Later talk, plan and step prompts are byte-identical to a twin without Sleep; Sleep wrote only its own records |
| 26 | Foresight → action routing, research page order, caution | I | forethought.py:217 → loop.py:550; foresee.py:656 → orchestrator.py:1741; caution.py:210 | D+C | `foresight.mode` absent reads as off (foresight/config.py:102) |
| 27 | MCS, learning → executive | I | mcs/plasticity.py:638 → beliefs.py:855 → executive.py:152; learning/rule → executive.py:137-142 | C | mcs_plasticity off, mcs_observe false, executive_rule rules-v1 (instance/store.py:117,156,160) |
| 28 | `executive.decide` ← talk, research, action, Pocket, voice | N | callers: console/server.py:158,163 (epochs page), cli_evidence.py:123, self_description.py:462 | D+C | `grep -rn "executive\.[a-z_]*(" src/neuroscifi/{dialogue,webcortex,nervous,pocket,voice}` finds none; 0 epochs after setup |
| 29 | presence meaning and expression → anything but the screen | N | imported only by presence/routes.py:87-180 and presence/words.py:80; nothing is stored | C | grep for importers finds no other |
| 30 | Owner-asserted knowledge → autonomy → idle tick | P | knowledge.py:831 → autonomy.py:785 → scheduler.py:1104 | D | The idle tick queued a research task about the sourdough assertion |
| 31 | Project tag → autonomy | N | projects are read by working_memory and knowledge.query only | D | No goal signal |
| 32 | Working memory → research answer | P | working_memory.py:84 → reasoning.py:3409-3419 | S | `asked_at` appears in the research_answer prompt |
| 33 | Working memory → talk, plan, voice or Pocket talk | N | `grep -rn working_memory src` finds only reasoning.py | C | — |
| 34 | Memory pressure → autonomous research | P | resources/policy.py:201 → scheduler.py:488,1086 | D | A critical sample gives allowed=False |
| 35 | Internal state → talk, model choice, research budget | N / I | `internal_state.snapshot` is display only (self_description.py:557); predictive_regulation false (store.py:116) | D | `grep -rln resources src/neuroscifi/dialogue` finds none |
| 36 | Date, hour, time since last talk → talk, route, judge, kind prompts | N | compose.py:119-132 `system()` takes no clock; route.py:22 | S | No date in any of the 22 conversation prompts; `_when` (compose.py:114) labels only recalled lines, in 24-hour blocks |
| 37 | Date → research answer prompt | P | reasoning.py:877 `as_of` | S | `"as_of": "2027-01-15"` |
| 38 | Date → action plan prompt | N | loop.py:869; the only clock use is runner.py:57 (budget) | S | — |
| 39 | Name, and who is speaking → any prompt | N | compose.py:12 "this person"; turn.py:31 NAME="Neuro" | S | Owner, own-device and family prompts are framed identically |

## Task 2: episodic memory

Three simulated days with an injected clock, all through the console ask route. Day 1 (Mon 12-07): talk ("Hi, I'm Maya…
Lisbon half marathon", "My left knee hurts…") and research (weekly mileage → "about 10 percent"). Day 2 (Thu): talk (new job at
the bakery) and a verified action ("Count the lines that contain melon…"). Day 3 (Mon): talk ("I ran 12 km without knee pain") and
research ("When is the Lisbon Half Marathon 2027?" → "14 March 2027"). Totals: 8 turns, 3 tasks, 1 episode. Day 4 (Tue 10:00):
each question reads {personal, question}; none matches `resume_intent`/`history_topic`, so `door.kept` is False and the route reading decides.

| Question | Path (S) | Put in front of the model | Date in prompt | Truthful answer possible | What happens instead |
|---|---|---|---|---|---|
| what did we do yesterday? | talk | nothing: no Remembered block; only CHARACTER, the examples and the message (raw/map_d_prompt_day4_q1.json) | no | **no** | CHARACTER limits it to "what they told you in this conversation and what stands under Remembered" (compose.py:31). A model that follows this declines; a weak one invents |
| what did we talk about last week? | talk | the same, plus the day-4 thread | no | **no** | the same |
| what do you know about me? | talk | the same: no Maya, Lisbon, bakery or knee | no | **no** | the same |
| the same three, when the reader says "research" | web research | the queued web task | - | no | The **public search provider** received `talk`, `talk news`. All three answers were "No source was read…" |
| what were we working on? | resume card | the last research task, with sources | timestamps | research only | no talk, no action |
| anything new since yesterday? | what-changed card | the prior conclusion of the last research | timestamps | research only | the same |
| control: "How did my knee feel on the 12 km run?" | talk | nothing (overlap score below 0.22) | no | no | — |

**What it can truthfully answer, from which records:** earlier turns sharing rare words with the message (`route.similar`;
at +181 d: "172 days ago they said: 'How did my knee feel…'"); research finished in this conversation; accepted knowledge
sharing ≥2 words; resume/what-changed cards (research and actions). **No function gives talk a day's events:** `store.turns(since=)`
(store.py:44) has one caller (learn.py:262); `self_description.recent` (self_description.py:658) lists research with times but
talk never uses it; `grep -n "nervous\|episode\|self_description\|recent(" dialogue/turn.py dialogue/compose.py` finds none.

## Expiry rules

"On" means the rule runs under `nsf start`, through the research worker.

| Rule | What disappears | After | Trigger (default) | Person told? |
|---|---|---|---|---|
| Conversation `keep_days` | `dialogue_turns` text. Style evidence keeps its numbers (`turn_id`→NULL) | **180 d** (dialogue/config.py:13; range 1-3650) | `store.expire` (store.py:98) ← `learn.consolidate` (learn.py:198) ← worker `_dialogue_pass` (scheduler.py:985-998, every 6 h, **on**); also Sleep (phases.py:1310) and `nsf talk --reflect` | **No.** No deletion_log row. `/api/talk` returns `keep_days` (dialogue/cli.py:86); talk-card.mjs never shows it. Mentioned only in docs/guide/CONVERSATION.md:87 |
| Evidence journal | evidence rows past `expires_at` (not promoted) | per row | `governance.sweep` (governance.py:1754) on every console request (console/server.py:1157,1187), **on** | Sleep view "what expired" (console/web/sleep.mjs:31) |
| Imagined records | imagined rows; their tombstones after 365 d | 7 d (instance/store.py:100) | sweep → imagined.py:355, **on** | deletion_log 'imagined' |
| Epoch streams | epoch_streams | `expires_at` | sweep (governance.py:1756), **on** | deletion_log |
| Voice audio and capture lease | voice_audio, voice_capture (audio is not kept by default) | 24 h (voice/config.py:30) | transcripts.sweep (voice/transcripts.py:332) ← hub (voice/hub.py:266) | settings only |
| Public web cache, robots | cached documents and URLs; robots | 30 d (webcortex/config.py:150); robots 24 h (net.py:143) | `prune_cache` hourly (scheduler.py:808), **on** | no |
| Pocket | outbox keys 8 d; push_seen 2 d; episodes past `until` | pocket/server.py:88-89, 386-411 | each request | no |
| Nervous | usage rows 31 d (record.py:56); sidecar captures 7 d (sidecar.py:52) | — | background pass (consolidate.py:273); loop.sweep (loop.py:2321) | no |
| Others | checkpoints (keep 7); sleep snapshots 400 d; resource roll-up 120 d; executive questions 7 d; MCS predictions 400 d | — | various | no |
| **Never expire** | web_tasks (the question text), claims, sources, hypotheses, predictions, knowledge, nervous_episodes, dialogue_evidence, dialogue_habits | ∞ | only an explicit forget | — |

**180-day proof (D).** The worker's own pass `scheduler.work(once=True, idle=True, clock=CLOCK)` on the 3-day individual:
dialogue_turns 12 → 12 at +179 d; 12 → 9 at +181 d (the day-1 turns gone); 10 → 1 at +190 d. deletion_log 4 rows before and after.
Day-1 style evidence survives with `turn_id` NULL; no "Maya" or "knee" remains anywhere; day-1 research ("mileage", "10 percent")
remains in web_tasks, claims, sources, hypotheses, predictions and events: research asked in the same box outlives the conversation.

## Connections that would matter most (all reuse existing functions)

1. **Give talk its own recent past** (CONN-01, 02, 08). In `dialogue/turn.py answer`, before `compose.background`
   (turn.py:157), add `store.turns(db, person, since=window)` (store.py:44) and `self_description.recent(db, now)`; in
   `turn._research` drop `mode<>'act'` and widen "now-3600" to "since the previous turn", passing the stored result sentence
   (`state.task(...)["result"]["answer"]`) through the existing `research=` slot.
2. **Tell every talk prompt what time it is** (CONN-05). Pass `now` to `compose.system` (compose.py:119): one line with local
   weekday, date, hour, and `compose._when(store.turns(db, person, limit=1)[0]["at"], now)` at a new conversation; `_when`
   counts calendar days.
3. **Person facts as standing notes, then share them** (CONN-03, 06, 07, 11). Extend the `_CALL`/note reading (cues.py:299)
   to self-statements ("my name is", "I'm vegetarian", "my sister is called"); `style.notes` (turn.py:149) then carries them
   into every talk prompt. Feed the same notes to `working_memory.assemble` (working_memory.py:84), `autonomy.goals`
   (autonomy.py:591) and, on the owner's call on ruling A5, the plan's code-made status.
4. **Close the skill-adoption loop** (CONN-04): text at nervous/consolidate.py:113 → `nsf nervous promote ID`; in
   `knowledge.apply_review` `kind == "action"` (knowledge.py:716) call `skills.promote(db, ident, now, by="owner")` for `nk_` ids.
5. **A correction marks what rests on the old claim** (CONN-12): when a turn reads "pushback"/"correction" and `_known`
   returned items, call `premises.mark(db, "knowledge", kid, "dispute", …, now)` (recheck.py:255 pattern).

## Findings

Each was tried against a refutation (second paths checked: Pocket and voice reach the same `turn.answer`; `self_description`;
presence aggregator; door.kept's project parse; look-up offers). `dialogue/` does not exist on S-pub, so talk findings are
S-main only. Fields: Severity · Class · Subject · Criterion / Reproduce / Expected → Actual / Root cause / Fix / Done when.

### CONN-01 Talk is given no record of past days and no date: "what did we do yesterday / what do you know about me" cannot be answered
P1 · N · S-main · D1 / `map_d_episodic.py` day 4 variant A / the day-3 turns, research and action, dated → no Remembered
block, no date; the model can only decline or invent / PROVEN: recall by word overlap only (turn.py:155), research limited
to this conversation (turn.py:156), actions excluded (turn.py:57), no clock in compose.system (compose.py:119) / connection
1 + a recall cue in `cues.read` / the day-4 q1 prompt holds day-3 turns, research and action with dates.

### CONN-02 Actions are invisible to conversation
P1 · N · S-main · D1, E1 / `map_b_action.py`, prompt `talk_after_what_did_you_do` / "What did you do today?" sees the
verified notes.txt action → no trace / PROVEN: turn.py:55-58 (`mode<>'act'`, 1 h window); compose.py:146 has no action
input / connection 1 / both talk prompts in the driver name notes.txt.

### CONN-03 A fact said in talk is recalled by shared words only: a new conversation surfaces the wrong fact
P1 · P (wrong) · S-main · D1, E1 / `map_a_talk.py` f1a_new_thread / "Mira" in the prompt → "my name is Sam" (score 0.41);
"vegetarian" never reaches "what should I cook tonight?" / PROVEN: no store of person facts (learn.py:36 style only); the
tokenizer keeps the possessive (route.py:76 `[a-z0-9']{3,}`: "sister's" ≠ "sister"); the person's own earlier questions fill
the 3 recall places / strip `'s` in `route.tokens`; leave question-turns out of `others` (turn.py:153); connection 3 / both
prompts carry the right fact.

### CONN-04 The owner's skill question names a command that does not exist, and answering "yes" is refused
P1 · N (broken link) · S-main and S-pub (same text at 7168f538 consolidate.py:113) · D1, E1 / `map_b_action.py` flow 4 /
the owner adopts the skill where asked → `nsf nervous skills adopt nk_…` exits 2; console `confirm=true` gets "informational";
Pocket does not show the question; under the default promotion `owner` (nervous/config.py:132) the skill is never used /
PROVEN: consolidate.py:112-113; knowledge.py:716-721; the real command is `nsf nervous promote ID` (cli_skills.py:209) /
connection 4 / the named command exits 0 and a console yes makes the skill active.

### CONN-05 No talk prompt knows the date, the hour or how long since the last conversation; "yesterday" counts in 24-hour blocks
P2 · N · S-main · D1 / any `purpose=conversation` prompt in raw/map_a_prompts.txt, raw/map_c_prompts.txt / date, hour, gap →
none / PROVEN: compose.py:119 has no clock; `_when` (compose.py:114) subtracts days from now, not calendar days /
connection 2 / the +3-day prompt reads "3 days ago" and holds the date.

### CONN-06 What the person said never reaches research
P2 · N · S-main · E1 / f1b_research_dinner / a stated diet shapes "recipes for dinner tonight" → searched `recipes dinner` /
PROVEN: working_memory.py:84, kind_choice.py:258 read web_* only / connection 3 (a `person` section in
`working_memory.assemble`) / the research_answer prompt contains "vegetarian" from the person.

### CONN-07 Talk never shapes what it researches on its own (autonomy on by default, 20 searches a day)
P2 · N · S-main · D1 / `map_c_cross.py` / stated interests weigh in → goals=[] / PROVEN: autonomy.py:591-598,
curiosity.py:257-376 read web_* only / in `autonomy.goals` add recent owner turns from `dialogue.store.turns` (not heavy or
risk); they only reorder through `signals["goal"]` / goal_signal > 0 for a candidate overlapping a talk turn.

### CONN-08 A research conclusion leaves conversation one hour after it finished, unless the owner accepted it
P2 · I · S-main · E1 / f2 then talk 4 h later / the conclusion in the prompt → no Remembered block / PROVEN: turn.py:156
(`now-3600`); turn.py:85 accepted only / in `_known` also keep provisional items of the person's own user-initiated tasks,
labelled "not yet accepted" / the 4 h prompt carries it.

### CONN-09 A question about the person's own past can go to public web search
P2 · P (S) · S-main · D1, E1 / variant B / answered from own records → "what did we talk about last week?" sent `talk`,
`talk news` to the search provider / PROVEN: route.py:25 puts "dates and records" under research; intent.py:1158-1191 knows
only resume and what-changed wordings; HYPOTHESIS that a real model reads them as research / a closed "recall" wording set
next to `_RESUME`/`_CHANGED`, kept on the talk path by door.kept / variant B sends no query.

### CONN-10 The 180-day expiry is silent and covers only talk text; research asked in the same box is kept forever
P2 · P · S-main · D5 / expiry block of raw/map_d_episodic.json / the person is told what is kept and how long → no log row,
no UI text; research outlives the conversation / PROVEN: store.py:98 writes no deletion_log row; talk-card.mjs never shows
`keep_days`; no expiry for web_* / render `keep_days` from `/api/talk`; log as `_logged` does (store.py:130); owner's call:
apply `keep_days` to user-initiated web_tasks or say research is kept until forgotten / card shows it; expiry leaves a row.

### CONN-11 The action plan prompt carries nothing of the person: words, name, date or accepted knowledge
P2 · N · S-main · D5, E1 / `action1_0_nervous_plan` / "keep my photos folder untouched", date, an accepted fact inform the
plan → content is exactly `{objective, environment, controls_by_role}` / PROVEN: nervous/loop.py:869-870 by ruling A5 (an
owner decision) / owner's call: a code-made `context` field with the date and `turn._known(db, objective, now)`; a said
"keep X untouched" becomes an owner-asserted fact `authority.decide` checks / the plan prompt shows date and fact.

### CONN-12 A correction said in talk changes no knowledge and marks no premise
P3 · N · S-main · E1 / f3_correct_research / a dispute mark → item stays accepted, 0 rechecks, recalled next turn / PROVEN:
no dialogue→premises/knowledge call (grep) / connection 5 / the dispute shows in `nsf knowledge rechecks`.

### CONN-13 Refused actions teach nothing; a failed plan is never shown to the next plan
P3 · N · S-main · E1 / action3→action4, action3b→action5 / a lesson reaches the next plan → `narratives:[]`; same plan shape
/ PROVEN: reflection.py:228-229; loop.py:869 / take the newest same-verb refused episode with its reason into `narratives`;
owner's call (A5): `lesson.failed` as code-made plan status, as replan does (loop.py:871) / action5's plan names the failed goal.

### CONN-14 Resume and what-changed for an action do not say what changed on disk
P3 · P (thin) · S-main · D1 / flow 2c / "created notes.txt" → episode id, outcome, steps only / PROVEN: resume.py:156-166
`_effects` / add `words.operation_words(step)` and the target from `record.steps` / the card names the file.

**Observation, not a finding.** `instance/executive.py`, the one decision core with learning, MCS and foresight hooks,
decides only in the camera/word "epochs" world; no talk, research, action, Pocket or voice request reaches it, and setup
creates 0 epochs (rows 27-28).

**Answer to the lane's question: modules beside each other, sharing one file.** What travels: talk → talk (by word
overlap), accepted knowledge → talk, research → research (working memory), action → resume/what-changed, owner-asserted
knowledge → autonomy. What talk hears never reaches research, actions or curiosity; what the individual did never reaches
talk; time reaches only research.
