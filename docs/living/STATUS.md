# Living Entity programme: where it stands

Drafted 2026-12-09 on `living` at `2a7ff290`, before the merge into `main`. *log* is the state log
`.omc/handoffs/living.md`; the review and report files named are in `.omc/handoffs/living/` (not in the repository).

## What it set out to do

The owner's directive of 2026-12-08, "Living Entity & Adaptive Interaction Experience", in two sentences:

> **Preserve and evolve the existing Neuro entity rather than redesigning or replacing it.**
>
> **Do not make Neuro more complicated. Make Neuro capable of expressing substantially more with its existing
> simplicity.**

Around them: a behaviour engine for the entity, answers shown by their meaning, the context of a question as a quiet
part of the page instead of boxes and buttons, and a measured before and after.

## What is on the branch, and where to see it

| Package | What changed | Where to see it |
|---|---|---|
| L2a motion (`16987a56`) | A change of activity moves only the marks whose drawing changes; the others keep their motion. Marks follow each other a little late (overlapping action), what the entity wears or holds moves with its body, and a pose rig with fixed limits is ready for gestures. | `docs/presence/MOTION_ENGINE.md` |
| V0 instrument (`2070e027`, `b72c5a6a`) | `scripts/ui/living_measure.py` measures elements, words, motion, frames, layout, response times and accessibility on all three devices; the baseline before any work. | `docs/living/BASELINE.md`, `docs/living/baseline/` |
| L1 drawings (`a83431a4`, `6150d1c3`, `5794cf94`, `93413c40`) | In all twelve activity scenes the entity is drawn as itself using the object (owner's answer O-L1), its eyes toward it; the 22 px indicator keeps the object alone. | ADR-114, `docs/presence/CHARACTER.md`; the console's Presence page and its gallery (`/presence/gallery`) |
| S2a answer model (`eff2fe4e`, `52663664`) | A pure module that chooses an answer's form (verdict, comparison, short answer, findings, from memory, or the whole report) and lists its cautions. The answer frame (S2b-2, below) draws it. | `src/neuroscifi/presence/web/answer-model.mjs` |
| S2b-1 Pocket's answer facts (`9614d648`) | Pocket's report carries every claim state (Pocket dropped three, also on `main`), the answer's status, the verdict's counts and where it came from. A question about a period answered from no statement dated inside it gets a note in fixed words. Long notes are cut at whole sentences. | `docs/mcs/KNOWN_LIMITATIONS.md` §11 |
| S1 the thread (`86764f84`) | One line by the ask box, on the console and on Pocket: the step, a mark per page read, Details, Open, Cancel; the stages, counts, origin, kind and budget open from Details (owner's answers 3 and 4). | ADR-115, `docs/ui/RESPONSIVE_SPEC.md` §3.5 |
| S3a the cards (`2a7ff290`) | Web settings to System → Privacy and web; Provider health and Language model to System → Overview; Monitors a new page under Mind (owner's answer 2). Every old address still opens them. | ADR-119, `docs/ui/PRESENCE_ARCHITECTURE.md` §3.2 |

## Measures before and after

| What | Before | After | Source |
|---|---|---|---|
| Research page at rest, first screen: elements / words, 1440 px | 45 / 93 | 25 / 58 | REPORT_S3A.md |
| The same, 390 px | 35 / 73 | 24 / 58 | REPORT_S3A.md |
| Tab presses from the Research heading to the ask field, at rest / with a report | 10 / 26 | 4 / 20 | REPORT_S3A.md |
| Tab presses from the ask field to Cancel (console, tablet, phone), forward; backward | 9, 6, 6; 1 | 10, 13, 13; 1 | BASELINE.md, notes |
| Ask box's share of the screen at 200 % text, Pocket 320 × 568; 390 × 844 | 90 %; 53 % | 53 %; 34 % | ADR-115 |
| Layout shift while the answer arrives (same window), phone; tablet | 0.035-0.846; 0.410-0.416 | 0.021-0.152; 0.053-0.121 | BASELINE.md, notes |
| Elements of the history card with 1 / 20 / 100 rows | 40 / 268 / 1228 | 26 / 197 / 918 | commit `3aad022c` |
| Springs settle after a change, ms (console; tablet; phone), one run per engine | 240-584; 289-386; 272-528 | 372-582; 374-585; 377-579 | *log*, REVIEW_V0.md |
| Visible animation restarts per device over the research changes | 1 | 1 | *log* |
| Form the answer model would choose over 1050 stored reports, console | — | verdict 13, short answer 6, whole report 1031 | S2A_CORPUS_TABLE.md |
| The same for Pocket's copy of each report | the whole report for all 1050 | the console's form for 1050 of 1051 | *log*, REPORT_S2B1.md |

Read with care: the settle times allow only "somewhat slower, by up to about 0.2 s; one run each cannot say more"
(REVIEW_V0.md); the 13 forward Tab presses are a walk that wraps round the page to the one Cancel, which is one
Shift+Tab from the field (BASELINE.md); the large layout-shift runs come from a race that exists on the base.

**The drawings, read cold** (a reader who was not told the meaning): after round three, 11 of 12 scenes read at
240 px, 10 at 112 px, 6 at 40 px on a 1x screen and 9 on a 3x screen (READER_L1B.md); a stricter reader after round
four: 8, 7, 3 and 8 (READER_L1C.md). The shipped drawings (round six) were ranked against their variants by a third
reader (READER_L1D.md); the final set as a whole had no cold read. The baseline drew the creature in 30 of its 46
fixture states (BASELINE.md); that count was not measured again.

## Built and not shipped: subject marks

Small marks beside the entity for the subject of a question (L3), on branch `living-l3` (tip `60722524`), not merged.

- A word list of eight subjects, on questions it was not tuned on: 1 wrong subject in 140, and a subject for 22 of 71
  questions that have one (45 of 71 on the questions it was built from); on the reviewer's 42 hard questions, 34
  wrong (REVIEW_L3.md).
- Cut to two subjects (mathematics, software) with stricter rules: 0 wrong in 140, but a subject for only 2 of 21
  (mathematics 1 of 10, software 1 of 11); on a new set of 91 hard questions, 1 wrong, a question about both
  (REVIEW_L3.md, second review). The rule set beforehand was that one wrong subject keeps it off.
- Read cold, the marks were taken for the entity's own action, decoration or a status (READER_L3.md); the mathematics
  mark read as "chart / data" (READER_L3B_COLD.md, READER_L3B.md).

Why: a list of words cannot decide a subject safely, and where it is safe it is almost never sure. A truthful version
needs the product's own classification into a fixed list of subjects, which touches the reasoning pipeline and its
evaluation: a later wave, the owner's call.

## Not started

- L2c: small variations while the entity rests, and a line saying which movements are only character (BRIEF_L2C.md).
- S2c: a map of how an answer's evidence connects.
- S4: the entity moving between its places and turning to the answer.
- V1: the final validation (three runs per engine, two engines, compared pictures, frame time, accessibility).

## Not checked

- **No WebKit run** of the branch, and no run of the whole browser suite in any engine. At each landing the lead ran
  chosen browser files in Chromium with a test-side speech aid: 267 passed, 2 failed at `86764f84`; 109 passed,
  1 failed at `2a7ff290` (*log*).
- **Two microphone browser tests fail under the test-side speech aid** (no speech there), as on the base (*log*).
- **A load-sensitive layout test** (`test_thread_e2e.py`) failed by 1 px under load (*log*); see `6cd4c829` below.
- **The quality gate's tests** (the pytest part of `bash scripts/check.sh`) are not recorded as run whole on
  `living`. Its other parts (ruff, the 26 node checks, the reproduction) passed at `0cdc75d5`.
- **The baseline's pictures** predate the eyes turning toward the object (*log*).
- **No real phone or tablet**: every number comes from desktop Chromium at phone and tablet sizes (BASELINE.md).
- **The cost of the ask box measuring its room** on every change was not measured (REVIEW_S1.md, fix check).

## Open questions for the owner, with the default that shipped

1. **Finished:** Neuro at the foot of the mountain, looking up at the flag (shipped) / on the summit / the flag
   planted beside it. With it: partial and unanswered reports also show the raised flag (shipped, as on `main`);
   recommended: the flag only for a finished, answered report (VIEWER_L2B2.md; BRIEF_L2C.md, finding a).
2. **Found something new:** the rocket (shipped; four cold readers read it as a launch) / a find on the ground with
   three glints (ADR-114 item 5).
3. **The small indicators:** five differ from today's (reading, computing, researching, growth, experiment): the new
   ones (shipped) / today's everywhere. Offered: Finished's indicator with its flag kept.
4. **Computing:** the laptop with a cursor (shipped) / a screen with code brackets.
5. **The eyes toward the object** in every activity scene: shipped, provisional (ADR-114 item 5).
6. **The Research page's cards** join existing pages, Privacy and web and Overview, and only Monitors is a new menu
   entry (shipped; the lead's reading of answer 2). With it: Monitors' hint "Topics {agent} re-checks on a
   schedule", two new Refresh buttons, and the name "Monitored topics" heard by screen readers (ADR-119).
7. **The page marks move into Details** when the line has one row (shipped; the lead's reading of answer 3, ADR-115).
8. **Pocket's old stage line no longer announces the stages**; the thread does (shipped; ADR-115, to confirm).
9. **Pocket shows no read badge** if a report does not say how it was read, not a false "Live" (shipped, `9614d648`).
10. **The idle gaze:** no gaze is moved toward the work; the drawing's own eyes look at the object (shipped, ADR-117).
11. **The sections under an answer:** all open, as before (shipped) / closed by default with counts in their names
    (ADR-116, question 7.1); the verdict, the comparison and the model label show twice until one is dropped (7.2).
12. **Subject marks:** leave out (shipped, recommended) / land switched off as groundwork / plan a later wave with
    the product's own classification.
13. **The entity's band scrolls away** on a 320 × 568 phone at 200 % text, so every control comes clear of the ask
    box (shipped, commit `6cd4c829`; at 100 % text and on 390 × 844 or larger it stays pinned): to confirm.
14. **"The newest 100 are shown."** under a full research history: new, true today (shipped, ADR-120); one line to
    drop. Offered, not built: renaming the history, grouping by day, hiding kind, origin or date, dropping a filter,
    paging, dropping the status word and Cancel the thread already shows.
15. **A comparison on Pocket:** today's report, no table (shipped; open point O-S3, not built). Also not built:
    a timeline form, charts and illustrations (O-S4).
16. **The answer frame's last rounds** (the wording fixes after the cold reading and the last test additions) were
    not reviewed by a separate lane (commit `accaf2a4`): shipped as built.
17. **The behaviour engine as shipped** (L2b): the eyes' push is not smoothed (up to 0.69 units, 1.5 px on a 240 px
    figure, in one frame on a blink or wake; 3.35 units under a changing voice level, above the rig's eye limit of
    3); after typing, an accepted question's nod shows only its dip (the return from the lean takes up the rise); no
    separate lane reviewed its merge with the other packages or the two fixes after it: shipped as built / fix first.
18. **How often the new answer forms appear** is not measured. By the rules a report keeps the usual document order
    when no model wrote the answer (the built-in template: always), when the evidence is weak, or when any sentence
    rests on a disputed, not established or not evaluated claim, so many claim checks open as the usual report; no
    test shows the verdict-first form on a report made by the server's own code: shipped as built / let a claim
    check keep the verdict form when only a side sentence is doubtful (a confident word above a doubtful sentence).

## Landed after this was drafted

Each from its commit message on `living`; "checked" is what that message records.

- **S3b, research history as a quiet list** (`3aad022c`, ADR-120): newest first; the question, then a quiet line
  (status, "no worker yet", UTC time, origin, kind), then the same buttons. Checked: `tests/js/history_check.mjs`,
  `tests/e2e/test_history_list.py`, a short check by a separate lane (LAND after the wrap fix, which is in). Not
  checked: forced colours, the measures quoted in ADR-120.
- **S1 follow-up, a 320 px phone at 200 % text** (`6cd4c829`): there the entity's band now scrolls with the work, so
  no focused control sits under the ask box (RESPONSIVE_SPEC 2.6); elsewhere it stays pinned. Checked by the builder
  only: the case 5 of 5 under load; thread, composer, research and hand-off browser files 118 passed.
- **S2b-2, the answer's frame and forms** (`accaf2a4`, ADR-116; node check moved by `0cdc75d5`): a shared module
  draws the chosen form with one trust line and the cautions in words above the report's sections; on any doubt the
  report is shown as before. Checked: the node check with hostile inputs, `tests/e2e/test_answer_frame_e2e.py`, a
  separate lane (APPROVE WITH CHANGES, then "SAFE TO LAND" for safety and fallback). Not checked: the fallback against
  the base, contrast, reduced motion, 200 % text on the table, an older installed Pocket page with the new server.
- **The behaviour engine (L2b)** (`f312aa19`, ADR-117): each gesture follows an event the page has evidence for, at
  most one at a time: nod (question taken on), lift (next stage), lean (a question waits), step left and right (not
  sent), settle and still (a task's end, no outcome claimed), sink and wake (rest, connection back), yield (spoken
  over); eyes then body toward the ask box while typing; none under reduced motion; no eye within 1.1 units of the
  outline. Still to be shown to the owner (ADR-117). Checked: node checks with recorded sequences,
  `tests/e2e/test_behaviour_perf.py`, a separate lane four times (last verdict LAND). Open: question 17.
