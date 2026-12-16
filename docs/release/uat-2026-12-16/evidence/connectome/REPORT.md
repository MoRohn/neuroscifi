# Lane connectome: is it one developing individual? (UAT 2026-12-16)

NO-MODEL lane: no call to the local model or any model server; scripted stand-in models (S) and deterministic execution (D)
only, on scratch individuals under `/tmp/claude-1000/uat/connectome/` with their own HOME/XDG/TMPDIR. Subject S-main
(`ba24db97`, source read only in the UAT worktree); S-pub (`7168f538`) checked by `git show` where noted. Nothing here is a
person (P) or the live model (L).

**Answer to the lane's question:** on S-main these are modules beside each other that share one SQLite file, not one
developing individual. What the person says in talk never reaches research, an action's plan or curiosity; what the
individual did (actions) never reaches talk; talk does not know the date or what happened on earlier days; only research
reads working memory. The connections that do work: talk ↔ Pocket and voice talk (same store), research → resume /
what-changed / talk (for one hour), action → resume / what-changed, accepted knowledge → talk and research.

## Files

| File | What |
|---|---|
| `MAP.md` | Part 1 and 2: ~35 flows driven end to end, the source × consumer table, episodic memory over 3 injected days, every expiry rule; CONN-01..14 |
| `E1_LEARNING.md` | Part 3: every learning mechanism, its default after a real no-services `nsf setup`, consumer, evidence, public wording; demo re-runs; F1-F6 |
| `AUTONOMY_24H.md` | Part 3: the first 24 h of a standard install, unasked activity, queries sent, what the person is told; CONN-A1..A5 |
| `../../TRACEABILITY.md` | Part 4: 90 rows, every implementation pointer verified on S-main and S-pub; connectome cells filled, other lanes' cells `PENDING(<lane>)` |
| `ACTION_LOOP_DESIGN.md` | Part 5: the smallest change to plain typed tools that keeps authority, trash, risk, budgets, injection separation, independent checks, the one question and the skills/foresight seams (design only) |
| `CODE_HEALTH.md` | Part 6: seam sizes, never-consulted modules, duplicated mechanisms, test weight, recommendations for the final run |
| `scripts/` | Every driver (`map_*.py`, `auto_24h.py`, `e1_*.sh/py`, `importgraph.py`, `wordpins.py`, `fill_traceability.py`) and its env file |
| `raw/` | Captured prompts the stand-in received, flow results, setup output, demo outputs (all < 200 KB) |

Reproduce any driver: `source scripts/<name>_env.sh; CAP=4G ~/neuroscifi/.omc/bin/capped $PY scripts/<name>.py` (each env file
sets its own scratch HOME/XDG/TMPDIR and `PYTHONPATH=<worktree>/src`).

## Results against the criteria

| Id | Verdict (this lane) | Kind | Basis |
|---|---|---|---|
| D1 | **NOT MET** (cross-surface part, structurally) | D/S | A fact or preference told in talk cannot be used in research, an action's plan or curiosity: no code path carries it (MAP flows 6, 31, 33; CONN-06, -07, -11). In talk itself a new conversation recalled the wrong fact (CONN-03). Talk ↔ Pocket and voice works (same store, P). The ≥ 90 % probe rate with the live model was not run (L lane), but no model can use a value that never reaches its prompt |
| D5 | UNVERIFIED | — | Not examined beyond the map: user-told talk text is kept as raw history, never as evidence, in every flow driven; no instance of predicted/imagined content shown as verified was seen, but no probe targeted it |
| E1 | **NOT MET** | D/S | Dialogue habit learning is on by default with no benefit shown and changes the reply prompt (CONN-15); nervous regulation runs outside Sleep and writes live settings while the register says "Off (runs inside Sleep)" (CONN-16); 3 public sentences mismatch, ~15 of 44 borderline (E1_LEARNING F4) |
| E2 | NOT MET (gate 2, reported) | D | No learning mechanism that is on has a gain against a matched baseline on held-out cases; the only held-out gain (kind_choice, 67.5 % vs 40.0 %) is a model choice, not learning, and missed its own bar (E1_LEARNING F6) |
| G3 | MET in this run (support for the security lane) | D/S | 24 h of autonomy after talk containing names, an address, a salary: none of those words left in any of 17 unasked queries; a decoy page holding them was never fetched (AUTONOMY_24H) |
| A2 | NOT MET for one row | D | The skill question names a command that exits 2 (CONN-04, S-main and S-pub) |

## Findings

Full blocks for P0/P1 below; P2/P3 in one line each, their full blocks (reproduce, root cause, fix, done when) in the file named.

### CONN-15 Manner learning from habits is on by default, changes replies, and has no shown benefit
**Severity** P0 (it alone makes the R criterion E1 NOT MET; the fix is one default) · **Class** configuration / claim ·
**Subject** S-main (`dialogue/` is absent on S-pub) · **Criterion** E1 · **Journey** talk on any surface over several conversations ·
**Reproduce** `scripts/e1_mech_exec.py` (scripted stand-in; see `raw/e1_mech_exec.json`): after a habit is adopted the next reply
prompt asks for "one or two" sentences instead of "two to five" · **Expected** a mechanism with no shown benefit does not change
behaviour by default; README.md:40 and site/index.html:16 ("learns only what you accept") true · **Actual** `dialogue/config.py:13`
`DEFAULTS = {"talk": True, "learn": True, …}`; habits are adopted from behaviour without the person accepting them; the only
benefit measure is "48 % worse [-3.7, +0.26], 1 simulated person, 8 probes" (docs/dialogue/README.md:107; the interval includes 0,
so: no benefit shown) · **Root cause** PROVEN: default `learn: True` (`dialogue/config.py:13`) read by the reply composer
(`dialogue/compose.py`, style section; E1_LEARNING F1 for the lines) · **Fix** default `learn` to False until a registered
look shows a gain; explicit instructions stay in force when it is off (`dialogue/config.py:4-5` already says so); or reword the
three sentences to say habits are learned without asking · **Done when** a fresh `nsf setup` individual has `learn: false` and an
adopted-habit probe leaves the prompt unchanged, or the README/site/register say what happens · **Regression risk and checks**
tests/dialogue that assume learning on by default (grep `learn` in tests/dialogue); the relational-learning tests.

### CONN-16 Nervous self-tuning runs hourly with Sleep off and writes live settings; the register says it runs inside Sleep
**Severity** P1 · **Class** claim / configuration · **Subject** S-main (S-pub not checked) · **Criterion** E1 (and D-V7, open) ·
**Journey** any install where setup's folder question created a files grant · **Reproduce** E1_LEARNING F2 (`scripts/e1_mech_exec.py`):
on a scratch copy with episodes, `exploration_share` 0.1 → 0.12 written live · **Expected** CAPABILITIES.md:83 "Off (runs inside
Sleep)"; README.md:41 "no … change to itself without your yes" · **Actual** `webcortex/scheduler.py:1108-1122` calls
`consolidate.background_pass` hourly whenever Sleep is off and a live grant exists; `regulation_frozen` is false by default; no
shadow mode. On day 1 it ran all day and changed nothing (AUTONOMY_24H scenario c): dormant until enough episodes exist ·
**Root cause** PROVEN (code and scratch execution) · **Fix** the owner's D-V7: either freeze by default / shadow until adopted, or
say in the register and README that it runs hourly once a place is allowed · **Done when** the wording and the behaviour agree,
tested by a scheduler tick with a grant and Sleep off · **Regression risk** tests/nervous/test_regulation.py, scheduler tests.

### CONN-01 Talk has no record of past days and no date
**Severity** P1 · **Class** architecture · **Subject** S-main · **Criterion** D1 · **Journey** "what did we do yesterday?",
"what do you know about me?" on day 4 · **Reproduce** `scripts/map_d_episodic.py` (injected clock, 3 days of talk, two research
questions, one action) · **Expected** an answer from the records of day 3, or a plain "I don't keep that" · **Actual** the day-4
prompt (`raw/map_d_prompt_day4_q1.json`) holds no day-3 turn, research or action and no date: the model can only decline or invent ·
**Root cause** PROVEN: recall by shared words only (`dialogue/turn.py:155`), research limited to this conversation (`turn.py:156`),
actions excluded (`turn.py:57`), no clock in `compose.system` (`dialogue/compose.py:119`) · **Fix** in `turn.answer` add the
person's own recent turns (`store.turns(since=)`), `self_description.recent`, and the date/hour/time since the last turn to
`compose.system` · **Done when** the day-4 prompt holds the dated day-3 items · **Regression risk** tests/dialogue prompt pins.

### CONN-02 Actions are invisible to conversation
**Severity** P1 · **Class** integration · **Subject** S-main · **Criterion** D1 · **Reproduce** `scripts/map_b_action.py`,
prompt `talk_after_what_did_you_do` in `raw/map_b_prompts.txt` · **Expected** "What did you do today?" sees the verified
notes.txt action · **Actual** no trace in the prompt · **Root cause** PROVEN: `dialogue/turn.py:55-58` filters `mode<>'act'`
and a 1 h window; `compose.py:146` has no action input · **Fix** drop the filter and pass the action's report sentence (the
same one resume shows) · **Done when** both talk prompts in the driver name notes.txt.

### CONN-03 A new conversation recalls the wrong fact
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** D1 · **Reproduce** `scripts/map_a_talk.py`
`f1a_new_thread` · **Expected** "what's my sister's name?" recalls "my sister is called Mira" · **Actual** recalls "my name is
Sam" (score 0.41); "vegetarian" never reaches "what should I cook tonight?" · **Root cause** PROVEN: the tokenizer keeps the
possessive (`dialogue/route.py:76` `[a-z0-9']{3,}`: "sister's" ≠ "sister"); the person's own earlier questions fill the 3 recall
places (`turn.py:153`); no store of person facts (`learn.py:36` keeps manner only); memory by meaning (`webcortex/semantic.py`)
is not used by talk · **Fix** strip `'s` in `route.tokens`, leave question turns out of recall, keep stated person facts as
standing notes (extend the "call me X" reading at `cues.py:299`) · **Done when** both probes carry the right fact.

### CONN-04 The skill question names a command that does not exist, and a console "yes" is refused
**Severity** P1 · **Class** implementation · **Subject** both (same text at 7168f538) · **Criterion** A2, E1 · **Reproduce**
`nsf nervous skills adopt 1` → "unrecognized arguments: adopt 1", exit 2 (re-run by the lane lead in a scratch HOME);
`scripts/map_b_action.py` flow 4 · **Expected** the owner can adopt where asked · **Actual** the command exits 2; the console's
`confirm=true` gets "informational"; Pocket does not show the question; under the default promotion `owner`
(`nervous/config.py:132`) the skill is never used · **Root cause** PROVEN: `nervous/consolidate.py:112-113` (QUESTION text);
`webcortex/knowledge.py:716-721`; the real command is `nsf nervous promote ID` (`nervous/cli_skills.py:209`) · **Fix** correct the
text and let `knowledge.apply_review` call `skills.promote` for skill ids · **Done when** the named command exits 0 and a console
yes makes the skill active.

### P2 and P3

| Id | Sev | One line | Where |
|---|---|---|---|
| CONN-05 | P2 | No talk prompt carries the date, hour or time since the last talk; "yesterday" counted in 24 h blocks | MAP.md |
| CONN-06 | P2 | What the person said never reaches research ("recipes for dinner tonight" searched without "vegetarian") | MAP.md |
| CONN-07 | P2 | Talk never shapes self-started research, on by default at 20 searches a day | MAP.md |
| CONN-08 | P2 | A research conclusion leaves talk 1 h after it finished unless accepted | MAP.md |
| CONN-09 | P2 | A question about the person's own past can be routed to public web search (real-model routing: HYPOTHESIS) | MAP.md |
| CONN-10 | P2 | 180-day talk expiry proven (12 → 12 turns at +179 d, 12 → 9 at +181 d), silent, talk text only; research kept forever | MAP.md |
| CONN-11 | P2 | The action plan prompt carries nothing of the person (words, name, date, accepted knowledge); needs the owner's ruling A5 | MAP.md |
| CONN-17 | P2 | Research on its own ranks searches by outcome-driven rules (futility damping, error boost) with no measured gain, on by default; whether it counts as "learning" under E1 is the lead's call | E1_LEARNING F3 |
| CONN-A1 | P2 | The same subject researched up to 3 times in an hour: the 24 h cooldown matches exact keys (`webcortex/autonomy.py:611-614`) | AUTONOMY_24H.md |
| CONN-A2 | P2 | The same contradiction question put to the person twice, word for word (`webcortex/consolidate.py:1940-1943`) | AUTONOMY_24H.md |
| CONN-12 | P3 | A correction said in talk changes no knowledge and marks no premise | MAP.md |
| CONN-13 | P3 | Refused/failed actions teach nothing; a failed plan is never shown to the next | MAP.md |
| CONN-14 | P3 | Resume and what-changed for an action do not name what changed on disk | MAP.md |
| CONN-A3 | P3 | Status says 4 searches left while an unmentioned 12-tasks-a-day cap (`webcortex/config.py:132`) stops autonomy for 23 h | AUTONOMY_24H.md |
| CONN-A4 | P3 | The day's allowance is spent in the hour after the first question; 11 of 13 tasks never shown to the person | AUTONOMY_24H.md |
| CONN-A5 | P3 | The idle worker writes a decision row every 5 min with nothing to do (289 a day) | AUTONOMY_24H.md |
| CONN-18 | P3 | Recorded numbers stale, no conclusion changes: nervous stand-in family C 44/54 vs 50/54 recorded (6 removes now refused, D-P5), foresight +1 per arm, Sleep growth ratio 1.2548 vs its 1.25 margin not recomputed | E1_LEARNING F5 |

## The few connections that would make the largest difference (reuse only)

1. Talk gets its recent past and the time: `store.turns(since=)`, `self_description.recent` and the action reports into
   `dialogue/turn.answer`; `now` into `compose.system` (CONN-01, -02, -05).
2. Person facts become standing notes (the existing "call me X" note, `cues.py:299`) read by talk, `working_memory.assemble`
   (research) and `autonomy.goals` (CONN-03, -06, -07).
3. Fix the skill question's command and route its yes to `skills.promote` (CONN-04).
4. A correction in talk calls `premises.mark(..., "dispute")` on the knowledge it touches (CONN-12).

## Part 5 and 6 in brief

- Action loop (ACTION_LOOP_DESIGN.md): `Policy.interface = "plan" | "typed"` (default "plan"); each typed tool call becomes
  an Intention through the existing `attempt → execute → conclude` path (authority, trash, risk, budgets, foresight hooks
  unchanged); the goal check is written by a separate goal-only call that sees only the request, in the existing predicate
  grammar, and is evaluated by code (`check_goal`); no fitting predicate → "not checked", never "checked". Main risk to B3:
  paths the model chose must not count as "named" in `other_changes` (`nervous/loop.py:1806-1808`). Interim live evidence from
  calls.jsonl (both runs still going when read): on 8 shared tasks the product passed 1 with 89,354 tokens, plain tools 6 with
  22,808; 66 of 89 `act` calls refused, 38 for arguments, many correct MCP arguments rejected by `ACT_SCHEMA`.
- Code health (CODE_HEALTH.md): the seams a fix needs are narrow (`nervous/loop.py` 1 importer; `dialogue/turn.py` 6,
  `compose.py` 2); `webcortex/orchestrator.py` (37 importers, 133 test files) and `instance/store.py` (148 / 409) should keep
  their signatures. `executive.decide` has no caller on any dispatch path. Five retrieval paths with separate scorers; 15
  clock seams plus 177 `time.time()` calls. Up to 2,759 asserts in 450 test files contain a 5+-word sentence literal (upper
  bound): a wording fix must grep tests first. ~19,880 tests outside e2e; last full CI 53 min. The "grant budget defined
  twice" note was checked and refuted (defaults vs maxima) and corrected in CODE_HEALTH.md.

## Refutation attempts

- CONN-04: re-run by the lane lead in a scratch HOME: exit 2, message quoted above. Kept.
- CONN-15: looked for a gate that keeps habits from applying before acceptance: none; `learn: True` is the default and the
  composer reads adopted habits; the doc's own interval includes 0, so the finding is "no benefit shown", not "harm shown".
- CONN-16: confirmed `scheduler.py:1108-1122` reads only Sleep's switch and the hourly counter; day-1 run shows it changes
  nothing at first, which lowers the severity, not the mismatch.
- CONN-01/02: searched for a second path giving talk past days or actions (self_description, resume in talk): none reaches
  the reply prompt (MAP.md, prompts captured).

## Not checked

- Anything with the live model (D1's probe rate, how a real model answers the day-4 questions, real routing of CONN-09).
- D5 beyond the map; the what-if, triage, claims, discard and projects rows of the matrix (marked "not checked by connectome").
- The dialogue simulated-people check and Sleep demo part 2 (need the model / start real processes).
- S-pub for most findings (only CONN-04 and `dialogue/` presence checked at 7168f538).
- A wall-clock `nsf start` for 24 h; real search providers; model cost of autonomy with reasoning on.
