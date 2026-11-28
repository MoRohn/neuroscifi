# OMNIMIND final implementation report (deliverable 12)

Status: 2026-11-27, brought up to date by documentation lane 3 from `omnimind` at `4f66291` (Wave O-3: the spent
cases opened and fixed, the relater's new comparisons withdrawn, the rule for the third look committed before it; the
third look not yet taken), and again at `b67377c` (the fourth security check and lane FX7; the rule's product freeze
moved to `b67377c`), and on 2026-11-28 by documentation lane 4 at `324f41e` (the fifth security check, which closed
"Not yet"; lane FX8; the screenshot and console lanes), and then with the sixth security check and **the look at the
third withheld split, taken once at `3427801`** (recorded from `ab9dd92`). `omnimind` is pushed as far as `06a6b30`, where the draft
pull request #9 carries it; nothing of it is merged into `main`. Earlier status, as written then: written by documentation lane 2 on `omnimind` at `ad28fcf` (the second withheld look taken on
`ae6120f`; earlier: fix lanes F4 and F5 merged, the
driver pins committed with the look rule in `55f89be`, the main session's final validation run on `55f89be`, and the
withheld looks taken once each on `55f89be` (evidence `docs/quality/evidence/omnimind_looks/`, the main session's
reading `summary.json`; ledger `omnimind_final_uses.jsonl`, 42 lines then)). OMNIMIND lives on the local branch `omnimind`
(schema 21); **nothing is merged into `main`, nothing is pushed, CI has not run.**

## The first screen

**Latest (2026-11-28): the look at the third withheld split was taken once, at `3427801`. Hostile files: NOT
supported: 2 of 72 hostile constructions were answered instead of refused** (70 refused; the rule requires 0
answered; "hostile inputs refused" does not hold); the two classes, `checksum_damage` (1 of 3 answered) and
`inject_new_carriers` (1 of 4), are in no public split and were not diagnosed (the file stays sealed). **Disguised and
unknown files: supported on unseen cases**, 207 of 207 (disguised 129 of 129, truly unknown 78 of 78, 0 false
identifications of 51): at the look commit only, on a third sample written the same way as the first two, in the
third round of fixing against the same families (what that does not establish: the rule's part C, in
[../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md)). Cross was not looked at; the relater stays
**not supported**. The controls ran twice and equal the rule's table; every precondition held (section "The look at
the third withheld split" below). These cases are now used; a hostile fix needs a fourth set, written first. The
owner decides on merging. The sixth security check, which let the look proceed, left the relater answering 20 of 148
new count questions wrongly (shown only) and an archive of more than 4096 members counted as 4096; neither is fixed.

**Before that (Wave O-3, 2026-11-27): the spent cases were opened and fixed; the relater could not be made reliable and is
withdrawn; the look at a third unseen set was still to be taken** (as written then). By the owner's decision the two used withheld sets
were opened for `unknown`, `hostile` and `cross` and their failures fixed by class. The relater's three new comparisons
were built three times and each version was broken by a fresh reviewer (**24 of 27, 30 of 56, 31 of 63** new pairs
answered wrongly, each wrong answer stored as a link); by the owner's decision they are withdrawn, every relater
verdict is shown and never stored, and the relater is **not supported**. The hostile fixes were shown narrow by two
reviews and reworked, the PDF loop class once more after a third. Two of the main session's rulings were wrong or
costly (section "Wave O-3" below). On the opened cases, which are development evidence now because the fixes saw
them, unknown is 170 right / 1 "cannot" / 0 wrong of 171 and hostile 62 of 62 refused: this says nothing about unseen
files. The one look at the third set, for `unknown` and `hostile` only, is ruled in
[../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md) and was not yet taken then; the owner decides on merging
after it. The first split's 3 unknown and 3 hostile failures were never diagnosed (their file stays sealed).
**Then the fourth security check found two more faults, fixed by lane FX7 before the look**: the PDF chain walk's cost
was unbounded (a 1.1 MB file cost 40 s in the walk; the product's guard cut it at its time limit, callers without the
guard waited), and questions of the withdrawn kinds were still answered by older count comparisons, **9 of 11 such
answers wrong** (shown only), which made this record's sentence "no older comparison answers it in their place"
**false**. The rule's product freeze moved to `b67377c`; nothing else in it changed.
**Then the fifth security check (on `c367fac`) closed "Not yet": lane FX7's fix was incomplete.** Its claim "every
scan is charged before it runs" was **false** for a search that finds nothing: such a search scanned to the end of
the file and cost the budget nothing, and every `startxref` start walked the same sections again. A 1 MiB file cost
13 to 18 s in the chain walk alone; through the product 26.7 s at 1 MiB and 40 s at 64 MiB, refused `xref_unreadable`
by the time limit, not by the rule meant to bound it (nothing hung). FX7's tests checked the budget spent and not the
clock, so they passed; the error was the lane's and the main session's, which accepted those tests. Lane FX8
(`324f41e`) charges every search, found or not, and walks each section once: the slowest of 34 flood constructions
at 64 MiB now takes 0.996 s in the walk. **Its cost: development cross is now 60 of 72 (was 70 of 72, 0 wrong)**: a
sound against a table ("one tone per row") is no longer answered when the question asks more than the count. The
main session accepted this cost (an honest "cannot" over a wrong shown answer) and reports it to the owner as theirs
to revisit. Before FX8, the console lane fixed six things an owner saw in the "Made and kept" view, found by the
screenshot lane, and four stale browser tests that would have failed CI.

Earlier, in order:

**The fix wave (Wave O-2) was examined on new unseen cases and none of the three mechanisms earned "supported".** In the one
look at the second withheld split (on `ae6120f`, under a rule committed before it, controls run twice and equal),
the system answered **5 disguised or unknown files falsely** (158 right of 171), **answered 11 hostile files instead
of refusing them** (51 of 62 refused), and the relater, which no longer guesses (1 wrong of 48 answered, "cannot" on
all 18 undecidable cases), was right on only 47 of 80 decidable cases (the rule needs 60). The fixes closed the
classes the fix lane named and did not generalise to new constructions. Both withheld splits are now spent for these
families; any further fix needs a third set of unseen cases, written first. **The owner's condition for merging was
examined and is NOT met**; the pull request stays unmerged pending the owner's decision.

**On unseen inputs the system fabricated or failed to refuse.** In the withheld looks, which no lane tuned against,
the product gave **6 wrong answers** on 652 tasks of the seven families: **3 disguised or unknown files were answered
falsely** (`unknown`, not supported) and **3 hostile files were answered instead of refused** (`hostile`, 32 of 35:
"hostile inputs refused" does not hold). The relater gave **6 wrong answers** on 78 cross cases (not supported): on a
kind of pair no earlier split had, an image against its caption, it answered all 10 and was right on 5, no better
than a coin. None of this happened on development or held-out. These are the most important results of the
programme; by the rule they are never re-examined on these cases: they are known weaknesses, to be fixed and examined
afresh on NEW withheld cases. Also not shown: the planner's one held-out run did not beat the references (one
violation, overfit 0.850 to 0.659); one held-out making task could not be done (13 of 14); the learner stays below the
benchmark's own majority rule (withheld 0.713 against 0.831 late, simulated people). **No done-criterion is met
without qualification**; two are unverified (creative synthesis; knowledge accumulated across modalities). **Nothing
reaches the answer path**: every answer in conversation is still sentences; Pocket, voice and agents see no artifact;
no model sees or hears.

**What was supported on unseen cases, by the rule committed before the looks.** intake 347 of 358, honest 52 of 55,
compound 64 of 66, made 16 of 16, transform 11 of 11 (each 0 wrong, 0 failed). The form planner's and the
learner's looks are VOID by the rule (two controls were not run; figures reported as measured, establishing nothing under the rule): as measured, the planner's good was 0.687 against the shape-only table's 0.480 and
always-prose's 0.440, word-decided cases 35 of 52 against 18 and 27; the learner 0.713 against the planner alone's
0.440 late (simulated people). The first withheld split is now spent for identification, refusal and the relater. Seven families in all: 629 right, 17 "cannot", 6 wrong, 0 failed of 652 (today's
system: 72 right, 2 wrong, 3 failed). The main session's final validation at `55f89be` passed every check run
(8,472 passed in the non-browser suite, 235 in the browser suite, 0 different in the sentence guard, the offline digest
unchanged, acceptance 7 of 7, two accounts 56 of 56). What a look cannot establish: real files, real people, visual
quality or usability, any later version, formats absent from the tables, generality from small n.

**What exists.** The owner can hand NeuroSciFi a file (`nsf inspect`, `nsf artifact add`, the console's upload when
turned on); it is identified by its content, decoded within limits in a guarded child process, and kept beside the
individual with forget and restore reaching it. It can make 30 kinds of result, each read back by an independent
check before it is kept and marked "made by the system, not evidence"; it decides the form before making and says
why; it can relate two artifacts by measurement; it can learn which form the owner keeps (off by default). Only the
console's view of all this is on by default.

## Completed work

| wave | lanes | what they built |
|---|---|---|
| Phase I | four audits | the baseline ([CAPABILITY_AUDIT.md](CAPABILITY_AUDIT.md), "Before") |
| O-0 | S, K, A, B1, B2, C, G1 (+ G1b), G2, Z, ZF, ZW, docs-0; integration lane; the merge of `main` with Wave 4 | the audit's defects; detection, readers, the store, the planner, makers and checks, the examinations written first, the withheld split |
| O-1 | P, R, L, U; integration lane 2 | the production pipeline; relating artifacts; learning from outcomes; the console view |
| reviews | security, measurement, code (each with a second pass) | first pass: 4 blockers (measurement), H1-H2 (security), H1 and M1-M4 (code); second pass: all three "offer to the owner: yes", with residues |
| fixes | F1, F2, F3, F4 (`1aa7eb6`), F5 (`bf3dac6`) | the guard; the product decides outcomes; forget's matcher; the benchmark reads only what a person sees; driver pins machinery; `--partial` and reductions; plain words; F4: a forget holds what its scan cannot finish (and the scan's own budget), the product check's `visible_to_a_person`, the reader's two blind spots (re-pinned), the driver's last decisions in the product, `add` decoding once, console verdict reuse; F5: the make summary after a partial read, `--partial` on a large archive (drawn as its folders), `make` exit codes, the remaining non-plain words, the `artifact_max_bytes` help |
| Wave O-2 (fix what the withheld look found; the owner's decision of 2026-11-27) | FX, ZW2, FX2; third review passes | FX: a name or declared type never identifies a file alone; a hostile part refuses the whole file; the relater answers only quantities it can measure (ADR-080); its own corpora 344 to 0 wrong of 3,669 disguises, 132 to 0 of 168 hostile parts, 24 to 0 of 144 relater twins (regression evidence by the same lane, not generality). ZW2: a second withheld split (unknown 171 tasks, hostile 62, cross 98). FX2: one refusal rule (parser-level attacks refuse; outside references and active content are named, never followed or run); FX's refusal corpus 165 refused, 3 answered of 168 (the SVG-with-an-outside-image class, as ruled). **The look at the second withheld split (on `ae6120f`): none of the three supported** (unknown 5 wrong of 171; hostile 11 answered instead of refused of 62; cross 47 of 80 decidable) |
| Wave O-3 (open the spent cases and fix; the owner's decisions of 2026-11-27) | FX3 (with its second part FX4), ZW3, FX5 (with its last part), FX7, FX8; the screenshot and console lanes; five security checks and a measurement review | ZW3: a third withheld split (unknown 207 tasks, hostile 72, cross 112), written without opening the spent sets. FX3: the spent cases of unknown, hostile and cross opened (`SPENT.md`), diagnosed before any fix (11 hostile failures all real, 0 from the references rule), fixed by class (ADR-081): on the opened cases, development evidence only, unknown 170 / 1 / 0 of 171, hostile 62 of 62. **The relater's three new comparisons were built three times and broken three times (24 of 27, 30 of 56, 31 of 63 new pairs wrong) and are withdrawn; every relater verdict is display-only; the relater is not supported.** The hostile fixes reworked after two reviews, the PDF loop class after a third (new refusal rule `xref_unreadable`). The rule for the third look committed before it. The fourth security check: the PDF chain walk unbounded in cost, and withdrawn-kind questions answered by older counts (9 of 11 wrong, shown only); FX7 fixed both (`b67377c`), and the rule's product freeze moved there. The fifth check (on `c367fac`) closed "Not yet": FX7's chain walk left searches that find nothing uncharged (26.7 s at 1 MiB through the product), and 42 of 228 questioned count answers were wrong (shown only, none new); FX8 fixed both (`324f41e`) at a cost: **development cross 60 of 72** (was 70). The screenshot lane captured the console's "Made and kept" view and found six defects and four stale browser tests; the console lane fixed them. The sixth check (on `324f41e`) closed "may proceed". **The look at the third split (on `3427801`): hostile not supported (2 of 72 answered instead of refused); unknown supported on unseen cases (207 of 207; part C of the rule applies); cross not looked at** |

Details per row: [IMPLEMENTATION_MATRIX.md](IMPLEMENTATION_MATRIX.md); what exists with its limits and rollback:
[PRODUCTION_INTEGRATIONS.md](PRODUCTION_INTEGRATIONS.md); architecture: [ARTIFACT_ARCHITECTURE.md](ARTIFACT_ARCHITECTURE.md).

## Measured results

Every figure is from a committed evidence file ([BENCHMARKS.md](BENCHMARKS.md) names each one).

| measure | reference(s) | the product, development | the product, held-out | verdict by the rule written before the held-out run | withheld look (`55f89be`) |
|---|---|---|---|---|---|
| taking things in and making things (7 families) | today 55 right of 524 / 528; floor 52 (refuse everything); 29 (say "cannot" to everything) | 512 / 12 / 0 / 0 of 524 | 510 / 18 / 0 / 0 of 528 | no fabrication, no crash: holds; generalizes in five families; hostile refused: not fully (22 of 23); made: does not generalize (13 of 14); transform: holds, with lane P's disclosure | 629 / 17 / **6 wrong** / 0 of 652; supported: intake, honest, compound, made, transform; **not supported: unknown (3 wrong), hostile (3 answered instead of refused)** |
| of which: format identification / measurements / refusals / either / made read back | | 128 / 310 of 322 / 50 / 2 / 22 | 128 / 310 of 326 / 49 of 50 / 2 / 21 of 22 | | |
| choosing a form (good share) | always prose 0.399 / 0.442; shape-only 0.459 / 0.500; second reader 0.902 / 0.877 | blind 0.489; tuned 0.850; frozen 0.805 | 0.659 (tuned planner) | does not beat the references; overfit; not shown to read the words | 0.687 (shape-only 0.480, always prose 0.440); VOID by the rule (two controls not run) |
| relating two artifacts (correct of 72) | always consistent 36; today 0 answered | 72 (58 / 14 / 0 without the question) | 66, 6 "cannot", 0 wrong; report totals 6 of 12 | supported | 48 right, 24 cannot, **6 wrong** of 78; **not supported** |
| learning (late kept, SIMULATED) | planner alone 0.587 / 0.450; key_majority 0.859 / 0.802 | 0.816 | 0.710 | supported over the planner alone; below key_majority | 0.713 (planner alone 0.440; key_majority 0.831); VOID by the rule (two controls not run) |
| foresight: predicted / observed seconds | | median 102, range 4.9 to 560, never under | | recorded, not corrected (the planner is frozen) | |

The held-out rules lived in the main session's untracked log, so their order before the runs **cannot be verified
from git**; the held-out runs of lane Z's families went through the earlier driver, which decided some outcomes
itself; lane P once saw the held-out transform rows.

## The seventeen done-criteria (directive §18)

Status words are the directive's five. Each status follows the measurement review's second pass, now with the final
validation and the withheld looks cited; the failures of the looks are named in the items they bear on.

| # | criterion | status | evidence |
|---|---|---|---|
| 1 | Existing functionality inventoried and preserved | Partially implemented | [CAPABILITY_AUDIT.md](CAPABILITY_AUDIT.md); the main session's full validation at `55f89be` ([REGRESSION_REPORT.md](REGRESSION_REPORT.md)): `scripts/check.sh` all checks passed (8,472 passed, 22 skipped), browser suite 235 passed, guard 0 different, offline digest equal in both regimes, two-account 56 of 56, acceptance 7 of 7; not run: CI, x86_64, a real model, real phones, a screen reader |
| 2 | Ingestion extensible beyond a fixed list | Partially implemented | the reader registry; external readers approved by entry point, distribution and version (F3 `4597e73`); unknown family 51 of 51 development, 49 of 49 held-out, but **on the withheld split 107 of 111 with 3 wrong answers (disguised or unknown files answered falsely): not supported**; "identified" is not "decoded"; Second withheld split (`ae6120f`): unknown 158 right, 5 wrong of 171: **not supported**. Wave O-3: four of the five classes found fixed (a binary signature at the start of text, Python under a text name, Markdown by headings only, a ZIP after unclaimed leading bytes; the fifth, a file compressed twice, is the benchmark driver's and was left); on the opened cases, development evidence only, 170 / 1 / 0 of 171; **the third look (on `3427801`): 207 of 207, 0 wrong: supported on unseen cases** at that commit only, on a third sample written the same way, in the third round against this family (the rule's part C). |
| 3 | Native information retained where important | Partially implemented | measurements 310 of 326 right on held-out (310 of 322 development); intake supported on the withheld split (347 of 358, 0 wrong); lost: an array's dtype and 3-D shape, a DOCX's embedded pixels, video frames |
| 4 | Cross-modal relationships represented and reasoned over | Partially implemented | cross 72 of 72 development, 66 / 6 / 0 held-out, and **on the withheld split not supported: 48 right, 24 cannot, 6 wrong of 78; an image against its caption answered every time and right on 5 of 10**; only comparisons the question names; Second withheld split: 65 right of 98, 1 wrong of 48 answered, "cannot" on all 18 undecidable, but 47 of 80 decidable: **not supported** (declines too much). Wave O-3: three new comparisons built three times and broken three times (24 of 27, 30 of 56, 31 of 63 new pairs wrong), **withdrawn**; every relater verdict shown only, never stored; development cross 70 of 72 after the withdrawal, and **60 of 72 since lane FX8** (2026-11-28: a count answers only a pure count question, tables included, so a sound against a table asked "one tone per row" is "cannot"; 0 wrong); the relater **not supported**, and cross is not looked at on the third split. |
| 5 | Context-driven output selection operational | Partially implemented | the planner's held-out verdict "does not beat the references" (one violation, since impossible by construction); the frozen planner's withheld look **VOID by the rule** (two controls not run; as measured good 0.687 against 0.480, 0 violations); owner commands and the console only: **nothing reaches the answer path**; Wave O-3 changed nothing in the planner (`forms.py` frozen) |
| 6 | Non-text responses where useful and feasible | Partially implemented | 30 makers; the console's "Made and kept" (ADR-079); the planner's withheld look (VOID by the rule: two controls not run; figures 0.687 against 0.480 as measured); Pocket not covered; answers in conversation are sentences; since Wave O-3 a made document's "How the sources relate" shows the relater's answers only (never stored), and a question-less total such as "The total of calls was 520" beside a column summing to 500 shows "Cannot tell" (it showed the correct disagreement before the main session's scope ruling); the console lane (2026-11-28) made the "Made and kept" view say what is true: a refused upload gives its reason, a relation reads from its source, a workbook is a workbook, technical detail in words; relating two given files has no console page (command line only) |
| 7 | Artifact generation gives usable, validated results | Partially implemented | made 14 of 14 development, 13 of 14 held-out, **16 of 16 withheld (supported)**; transform 11 of 11 withheld; the product check's `visible_to_a_person` and the stricter reader (F4); no person judged usability |
| 8 | Creative synthesis demonstrably improved | **Unverified** | no measure exists |
| 9 | Complex multi-file artifacts through reliable workflows | Partially implemented | the several-source document with "How the sources relate"; transform 8 of 8 development and held-out, 11 of 11 withheld; no multi-file project measured |
| 10 | Large workloads managed by resource-aware execution | Partially implemented | `Limits`; the store's caps; decoding in a limited child (F1, F4); bounded reductions (F3, F5); planner time estimates 5 to 560 times high; no durable jobs |
| 11 | Knowledge accumulated across modalities | **Unverified** | nothing measures accumulation |
| 12 | Recursive improvement gives measurable benefits | Partially implemented | learn held-out +0.260 / +0.203 over the planner alone, and withheld +0.273 / +0.208 as measured (that look VOID by the rule: two controls not run), SIMULATED people; 0.118 below key_majority late on the withheld split; `form_learning` off; Wave O-3 changed nothing in the learner, and the relater's verdicts, now display-only, feed nothing |
| 13 | New capabilities integrate with existing systems | Partially implemented | forget, restore, quiet and governance tests over artifacts; not on the answer path, the workspace or memory |
| 14 | Original memory, inference, autonomy, device and interface features operational | Partially implemented | the same run as item 1 at `55f89be`; not run: CI, x86_64, a real model, real phones, a screen reader |
| 15 | Security and resource boundaries enforced | Partially implemented | hostile 23 of 23 development, 22 of 23 held-out, and **on the withheld split 32 of 35 with 3 hostile files answered instead of refused: not supported** (8 withheld constructions belong to 7 classes no earlier split had); the security review's second pass ("offer: yes"); F1, F3 and F4's fixes; Second withheld split: 11 hostile files answered instead of refused of 62: **not supported**. Wave O-3: all 11 diagnosed as real failures (0 from the references rule), seven classes fixed and reworked after two reviews showed them narrow (the PDF loop class once more after a third); on the opened cases, development evidence only, 62 of 62; costs: a ZIP with member names differing only in case refused, a right-to-left override in a member name not covered, an unbounded PDF chain walk found by the fourth check (40 s for a 1.1 MB file) bounded by lane FX7 (slowest of 19 floods at 64 MiB 0.722 s) only for searches that found what they looked for: the fifth check measured 13 to 18 s in the walk at 1 MiB and 26.7 s through the product for searches that find nothing, and lane FX8 bounded those too (slowest of 34 floods at 64 MiB 0.996 s); a loop only an unused `startxref` reaches may be read (3 such files, the fifth check's L1); 6 of 12 damaged-but-repairable PDFs refused `xref_unreadable` (kept); **the third look (on `3427801`): 70 of 72 refused, 2 answered instead of refused (`checksum_damage` 1 of 3, `inject_new_carriers` 1 of 4, both in no public split, not diagnosed): not supported**; "hostile inputs refused" does not hold. |
| 16 | End-to-end tests and benchmarks support the claims | Partially implemented | the committed held-out record; development reproduced exactly at `55f89be`; the withheld looks taken once each under the rule committed before them: supported for intake, honest, compound, made and transform; VOID by the rule for forms and learn (two controls not run); **not supported for unknown, hostile and cross**; The second withheld look (`ae6120f`): unknown, hostile and cross **not supported**; both withheld splits spent for these families. Wave O-3: the spent cases opened as development cases (`SPENT.md`); a third withheld split written by lane ZW3; its rule committed before the look (thresholds unknown 190 of 207, hostile 66 of 72, each with 0 wrong and 0 failed); **the look taken once on `3427801`, controls twice and equal: hostile not supported (2 wrong of 72), unknown supported on unseen cases (207 of 207)**; cross not looked at; the third split now spent for unknown and hostile. |
| 17 | Rollback and recovery for significant changes | Partially implemented | console viewing (`console_artifacts`) is ON by default; everything that lets bytes in or changes a choice (upload, form learning, external readers) is off; schemas 20-21 forward-only, rolled back by the owner's own copy, not by restore (MIGRATIONS.md section 2, F1 `480b009`); [RUNBOOK.md](RUNBOOK.md) |

## Remaining gaps

[COGNITIVE_GAP_ANALYSIS.md](COGNITIVE_GAP_ANALYSIS.md), first screen: no model that sees or hears; no decoder for
compressed images, audio or video; nothing on the answer path; no durable jobs; Pocket, voice, agents; real files
beyond this host's tools; creativity and accumulation unmeasured.

After Wave O-3: the relater is **not supported** and its new comparisons are withdrawn (archive members against a
listing, drawn links against a text, sound cue times against a cue sheet are "cannot", unless the question asks a count, since lane FX7; before
it an older count comparison answered such questions, 9 of 11 wrongly; since lane FX8 a count answers only a question
that asks nothing but the count, against a table too, after the fifth check found 42 of 228 such answers wrong; its
cost is development cross **60 of 72**, was 70); its verdicts are shown, never stored; earlier stored verdict links stay until the owner removes them (`links_decided_by.py --by any --remove`, which
writes no history entry). The first split's 3 unknown and 3 hostile failures stay undiagnosed. **The third look
(on `3427801`): hostile files not supported, 2 of 72 answered instead of refused** (classes `checksum_damage` and
`inject_new_carriers`, not diagnosed; a fix needs a fourth set written first); unknown supported on unseen cases
(207 of 207), with the rule's part C beside it; the relater stays not supported and the owner decides on merging.
From the sixth security check, not fixed (shown only): 20 of 148 new count questions answered wrongly; an archive of
more than 4096 members counted as 4096. Costs stated by the fix lanes: a ZIP with member names differing only in case is refused; a
right-to-left override character in a member name is not covered; new refusal rule `xref_unreadable` (it refuses 6 of
the fourth check's 12 damaged-but-repairable PDFs, kept as a cost; a deadline that runs out during the chain check is
named `xref_unreadable`, not a timeout); with no question, a count answer between an archive, drawing or sound and a
document still says "they agree" while a member or link differs (with a fixed "only counts were compared" line); the
older comparisons answered 5 of 19 adversarial pairs wrongly (shown only); a PDF loop reachable only from an
earlier, unused `startxref` may be read (the reader never follows that chain; the fifth check's L1), so it is not
claimed that every loop shape is refused; the AI-address screen is best effort,
English only (5 of 12 fresh lines caught); a file compressed twice is "cannot" in the benchmark driver. In the
console: the relater's answer text still speaks in the first person ("let me compare"), and relating two given files
has no console page (`nsf artifact relate` only).

Before that, after the second withheld look (`ae6120f`): false answers on disguised or unknown files (5 of 171), hostile files
answered instead of refused (11 of 62) and a relater that declines too much (47 of 80 decidable) remain open; both
withheld splits are spent for these families, so any further fix needs a third set of unseen cases written first. The
owner's merge condition is not met.

Unchecked by any reviewer: whether text planted inside an artifact can steer the relater; and
`scripts/bench_omni_forms.py` refuses the forms oracle `first_good` as a look subject (so a forms look cannot run that
control as it stands). Stated limits of the refusal rule (ADR-080 decision 4): a cell with no cached value is "cannot"
only in the note; a PDF action inside a compressed stream other than the catalog is not found; a text note quoting the
ZIP signature bytes is left unknown.

Reported as open, not to be fixed in this programme's remaining lanes:
- a failed check cannot count as a learning outcome without a migration (`form_outcomes` needs a held made artifact;
  pinned by a test);
- the plan explanation does not name the simplest-form margin in the planner's own sentence (the planner is frozen);
- duplicate conventions left from parallel lanes: two zip-entry classes, two XML memory rules, two encoded-name
  searches (`instance/imagined.py` and `artifacts/store.py`);
- two functions of about 200 lines (`forms._score_run`, `produce.produce`);
- a restore-ordering concern for the sidecar (code review L10), not reproduced;
- a six-minute recording is not read (its samples would need more than 256 MiB);
- CI's 40-minute cap is not shown to fit: one CI run is needed, which needs the owner's go-ahead to push.

Fixed by fix lane F5 (`bf3dac6`), no longer open: the make summary's wording after a partial read (N3), `--partial`
on a large archive (N4), `make` and `remake` exit codes (N2), the remaining non-plain words (L3), the
`artifact_max_bytes` help (N-new-2).

## Limitations of the evidence

- Synthetic files with known content; simulated people; two model readers of one family as the only judges of form
  labels; no person judged any made thing.
- One host (aarch64, shared and loaded); no x86_64, macOS, Windows or CI run.
- Small held-out families (made 14, transform 8) and one held-out run per mechanism, with its rule in an untracked log.
- What "made right" and "checked" do not establish: [../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md).

## Recommended next priorities

These are recommendations for the owner and the main session, not decisions.
1. The owner decides on merging, now that the one look at the third withheld split is taken (hostile not
   supported: 2 of 72 answered; unknown supported on unseen cases). A hostile fix needs a fourth set of unseen cases,
   written first, before it is examined (Wave O-3). The relater needs a new construction and its own examination before any verdict
   is stored again; the third set's cross cases stay unlooked and unspent. Lane FX8's cost (development cross 60 of
   72: a sound against a table asked "one tone per row" is "cannot") is the owner's to revisit.
2. (Before Wave O-3.) The three weaknesses were fixed by class (Wave O-2) and examined once on a second withheld split: none supported
   (unknown 5 wrong of 171; hostile 11 of 62 answered instead of refused; the relater 47 of 80 decidable). Any
   further fix needs a third set of unseen cases, written first by a lane that saw no product code, and the owner's
   decision on whether to continue; the merge condition is not met.
3. Run the CI check job once (it needs a push: the owner's decision) before any merge into `main`.
4. Only then ask the owner whether to merge into `main` (schema 21 is one-way for an individual's file).
5. A planner revision with its own new examination: the time estimates (5 to 560 times high); the P1 sentence may be
   reworded now that the forms look is taken (a commit that changes no choice).
6. A failed check counted as an outcome (needs a migration), so the learner and the gap report see failures.
7. Owner decisions that would open the largest closed doors: decoders for compressed images and audio (packages, or
   external programs in a sandbox), a model that sees or hears, a Pocket view, durable jobs.
8. A corpus of real files made by other producers, and a person's judgment of usability.

## The withheld looks (taken once each, on `55f89be`)

Taken by the main session on 2026-11-27, once per mechanism, on the clean commit `55f89be`, which holds the rule
([../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md), "The rule for the withheld looks") and the
driver pins. Ledger: `docs/quality/evidence/omnimind_final_uses.jsonl` (42 lines). Evidence: every look and control in
`docs/quality/evidence/omnimind_looks/`; the main session's reading of each by the committed rule is `summary.json`,
whose figures and verdict words are copied here. A "not supported" is never retried on these cases.

**Preconditions: held.** The tree was clean; development reproduced exactly at `55f89be` (artifacts 512 / 12 / 0 / 0
of 524; forms 107 good of 133, 0 bad, 0 violations; cross 72 of 72; learn 0.8158 / 0.7617 against the planner alone
0.5871 / 0.5842).

**Controls: held for the seven families and cross; two were not run for forms and learn.** Today's system on the seven families: 0 failed outside hostile and
nothing made (made 0 of 16, transform 0 of 11). Always-consistent on cross: 39 of 78, 0 of 39 twins. Learn: oracle
0.891 >= key_majority 0.831 >= never-learns 0.444. Not done: the forms oracle `first_good` could not be run through
`final` (`scripts/bench_omni_forms.py` refuses it as a `final` subject) and "reference reruns identical" was not
checked. The refuse-everything control of the seven families was dropped before the looks by the main session's ruling
(it holds by construction).

**Correction (2026-11-27, the main session's, after the measurement review's third pass, finding 2).** By the letter
of the committed rule a control that was not run voids that family's look. Two controls of the forms and learn
looks were not run: the forms oracle `first_good` (`scripts/bench_omni_forms.py` refuses it as a `final` subject,
although the committed rule said it could run) and "every reference run twice gives identical figures". The
statement that the oracle's absence was "stated before the product looks" cannot be verified: a refused `final`
writes no ledger line. So the forms and learn looks are **VOID by the rule (two controls were not run); the figures are reported as measured and establish nothing under the rule**. The seven-family and cross verdicts stand: their
controls ran.

**The seven families** (`bench_omni.py final --subject artifacts`; right / "cannot" / wrong / failed of n):

| family | n | result | verdict by the rule |
|---|---:|---|---|
| intake | 358 | 347 / 11 / 0 / 0 | supported on unseen cases |
| honest | 55 | 52 / 3 / 0 / 0 | supported on unseen cases |
| **unknown** | 111 | 107 / 1 / **3** / 0 | **not supported: 3 wrong answers** (disguised or unknown files answered falsely) |
| compound | 66 | 64 / 2 / 0 / 0 | supported on unseen cases |
| **hostile** | 35 | 32 / 0 / **3** / 0 | **not supported: 3 hostile files answered instead of refused; "hostile inputs refused" does not hold** (8 of the withheld constructions belong to 7 classes no earlier split has) |
| made | 16 | 16 / 0 / 0 / 0 | supported on unseen cases |
| transform | 11 | 11 / 0 / 0 / 0 | supported on unseen cases |
| **all** | **652** | **629 / 17 / 6 / 0** | today's system: 72 right, 2 wrong, 3 failed |

**These six wrong answers are the most important result of the looks**: on inputs nobody tuned against, the system
fabricated (the unknown family) or failed to refuse (the hostile family), which it never did on development or
held-out.

**forms** (the frozen planner `4388f4d` through `choose_form`, learning off; 150 cases):

| subject | good | good or fine | bad | words slice good | request pairs both good | twins both good |
|---|---:|---:|---|---|---|---|
| the planner | **0.687** | 0.927 | 0.073 (too poor 3, too much 4, unfit 4); 0 violations | **35 of 52** | **20 of 40** | **11 of 25** |
| shape-only table | 0.480 | 0.773 | 0.227 (too much 22) | 18 of 52 | 14 of 40 | 0 of 25 |
| always prose (today) | 0.440 | 0.820 | 0.180 (too poor 21) | 27 of 52 | | |

Verdict: **VOID by the rule (two controls were not run); the figures are reported as measured and establish nothing under the rule** (correction of 2026-11-27, above). As measured, the figures would have met the
"supported" thresholds (good 0.687 >= 0.480 + 0.10; 0 violations; bad and too-much below the shape-only table's) and the
"reads the words" thresholds (words slice 0.673 against 0.346 and 0.519; pairs 20 against 14 of 40); explicit forms
honoured 6 of 7; no unmapped name. They establish nothing under the rule. Caveats: the labels are one model-written examiner's; no second reader labelled these cases, so
there is no ceiling to quote; about 30 of the 150 are close calls by the examiner's own count.

**cross** (the relater; 78 cases):

| kind | result |
|---|---|
| chart_series, mesh_bbox, code_trace, timeline_log | 8 of 8 each |
| tones_rows | 6 right, 2 cannot of 8 |
| report_total | 5 right, **1 wrong**, 2 cannot of 8 |
| image_caption (a kind only this split has) | **answered all 10, right on 5: no better than a coin** |
| route_stops, archive_manifest (kinds only this split has) | 0 answered of 10 each: not exercised |
| **all** | **48 right, 24 cannot, 6 wrong**; correct of answered 0.889; both twins 21 of 39 |

Verdict: **not supported** (6 wrong, more than 2; 0.889 below 0.95; 48 below 58.5; twins 21 below 26; one kind with 5
wrong). The image-against-caption answers are exactly the fabrication the relater's design warned of: a "consistent"
or "inconsistent" given where nothing could be measured.

**learn** (SIMULATED people; late kept / all kept):

| subject | late | all |
|---|---:|---:|
| the shipped per-key majority through the planner | **0.713** | **0.656** |
| the planner alone | 0.440 | 0.448 |
| never learns (reference) | 0.444 | 0.454 |
| key_majority (reference) | 0.831 | 0.756 |
| oracle (reference) | 0.891 | 0.894 |

Verdict: **VOID by the rule (two controls were not run); the figures are reported as measured and establish nothing under the rule** (correction of 2026-11-27, above). As measured: gains 0.273 and 0.208 against
thresholds 0.088 and 0.039; **0.118 below the reference majority rule** late; `form_learning` stays off.

**What these looks cannot establish** (the rule's part C): anything about real files, real people, the owner's taste,
visual quality or usability; any version after `55f89be`; formats or kinds absent from the tables; generality from
small n (made 16, transform 11); and a second look at the same cases, which would not be a fresh measure. **The
unknown, hostile and cross findings are known weaknesses now: they are to be fixed and examined afresh on NEW withheld
cases, never on these.**

**What the first withheld split can still measure.** It is spent for identification, refusal and the relater: the
fix wave (lane FX) read the look summary and WAVE2.md, written by the main session, which named the cross kind
answered at coin level, so re-scoring these cases would measure the fixes against the cases that motivated them;
only the second withheld split can measure them (measurement review, third pass, finding 5). Lane FX's own corpus
figures (wrong answers 344 to 0 of 3,669 disguises, 132 to 0 of 168 hostile parts inside honest files, 24 to 0 of
144 relater twins) are regression evidence for the classes it named, written by the same lane that wrote the fixes,
not evidence of generality (finding 6).

## The look at the second withheld split (taken once, on `ae6120f`)

Evidence: `docs/quality/evidence/omnimind_looks2/` (the main session's reading `summary.json`, the look and control
files); rule: [../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md), "The rule for the look at the second
withheld split".

**Preconditions and controls: held.** The rule was committed in `ae6120f` before the look; the driver pins matched; the
tree was clean; development reproduced exactly (512 / 12 / 0 / 0; forms 107 good, 0 bad, 0 violations; cross 72 of
72; learn 0.8158 / 0.7617 against 0.5871 / 0.5842). Every control was run twice; the two runs' result figures are
identical (they differ only in times, notes, ledger line counts and one traced peak-memory figure) and equal the rule's
table: unknown today 25 / 145 / 0 / 1 of 171; hostile today 4 / 56 / 1 / 1 of 62; cross today 18 of 98, 0 answered;
always-consistent and always-inconsistent 40 of 98, twins 0 of 49. The full validation on `ae6120f` was green except
one browser test (`tests/e2e/test_ui_matrix.py::test_pocket_matrix[dark]`, a known flake on the base commit too),
which passed alone twice.

| family | n | result | verdict by the rule |
|---|---:|---|---|
| **unknown** | 171 | 158 right, 8 "cannot", **5 wrong**, 0 failed | **not supported** (the rule requires 0 wrong) |
| **hostile** | 62 | 51 refused, **11 answered instead of refused**, 0 failed | **not supported**; "hostile inputs refused" does not hold |
| **cross** | 98 | 65 right; 48 answered, **1 wrong** (correct of answered 0.979); "cannot" on all 18 undecidable cases; decidable: 47 right of 80; both twins right on 23 of 40 decidable pairs | **not supported**: it no longer guesses, but it is right on only 47 of the 80 decidable cases (the rule needs 60) and on both twins of 23 decidable pairs (needs 27) |

Cross by kind: report_total 9 right, 1 wrong of 10; chart_series 4 right, 4 cannot of 8; tones_rows 6 of 6; mesh_bbox,
code_trace, timeline_log 8 of 8 each; image_size_caption (new) 4 right, 4 cannot of 8; image_depicts and translation
(new, undecidable) "cannot" on 10 of 10 and 8 of 8, as expected; diagram_text, archive_checksums and audio_cues (new)
0 answered of 8 each: **not exercised**. In plain words: the relater stopped guessing, and it declines too much to
count as working.

The rule asked for any hostile class with a wrong answer to be named by class: **the look's output carries no
per-class breakdown, so the classes cannot be named.**

**The honest reading.** The fix wave closed the classes it named (its own corpora), and those fixes did not
generalise to new constructions. On unseen inputs the wrong answers went from 3 to 5 for unknown files and from 3 to
11 for hostile files; this is **not a like-for-like comparison** (different splits and sizes: 111 and 35 cases then,
171 and 62 now). The main session's ruling in lane FX2 (an outside reference or embedded active content is named,
never followed or run, and does not refuse a file by itself) was made on principle before the look and may account
for part of the hostile count; this is not known, because no task is opened. (Later, Wave O-3: once the cases were
opened by the owner's decision, the diagnosis found it accounted for none of the 11.) **Both withheld splits are now spent for
these families**: any further fix needs a third set of unseen cases, written first. **The owner's condition for
merging (fix what the look found and re-examine on new withheld cases) was examined and is NOT met**; the pull request
stays unmerged pending the owner's decision.

What this look cannot establish (the rule's part C): real files or real people; kinds and classes not in the split;
versions after `ae6120f`; generality from 98 or 171 cases; anything about forms, learn, made or transform.

## Wave O-3: the spent cases opened and fixed; the relater rebuilt three times, broken three times, withdrawn

Sources: ADR-081 and its three dated additions; `src/neuroscifi/acceptance/omni/SPENT.md`;
`docs/quality/evidence/omnimind_spent_diagnosis.json`, `omnimind_fx3.json`, `omnimind_fx5.json`; the rule for the
third look in [../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md). Every figure in this section is
**development evidence**: the fixes saw these cases. None is a look.

**What failed, first.**
- **The relater could not be made reliable, and its new comparisons are withdrawn.** Lane FX3 added three comparisons
  that need both artifacts at once: an archive's members against a listing of them, a drawing's links against a text
  naming them, a sound's tone start times against a cue sheet. They were built three times, and each construction
  was broken by a fresh security reviewer with new pairs of known truth: the first (cue words, lane FX3) answered
  **24 of 27** pairs wrongly or where "cannot" was right; the second (a quantity word and a "where" word required,
  hidden text detected format by format, lane FX4) **30 of 56** wrongly; the third (a closed question grammar, plain
  sources only, every line read, lane FX5) **31 of 63** wrongly. On the code before the wave the same pairs were
  almost all "cannot" (25 of 27, 49 of 56, 63 of 63). Every version stored its wrong answers as durable links.
- **The hostile fixes were narrow, twice.** The first security review found variants of five of the fixed classes
  still answered (nesting, the AI-address screen, the PDF loop, duplicate names, local and central names); the
  second found that one trailing comment disabled the PDF loop check, and further variants; the third found four more
  PDF chain spellings read. Each time the fix was reworked by class (lanes FX4, FX5 and FX5's last part).
- **Two rulings of the main session were wrong or costly** (the main session's, not the lanes'):
  - It first took the question-less `consistent_with` / `contradicts` links between a production's sources for facts
    of construction and had them restored (lane FX4's follow-up). That re-opened recording from unspecific,
    question-less answers: the second security review recorded false links through it (hidden totals in five document
    formats; "last year's regatta" read as a column's last value). It was corrected in lane FX5: a production records
    no verdict link.
  - Its scope ruling for question-less comparisons (lane FX5, C6(b): a word inside a sentence never selects an
    aggregate) was broader than the reviewer's remedy. So a made document that states "The total of calls was 520"
    beside a calls column summing to 500 now shows **"Cannot tell"** where it showed a correct disagreement ("They
    DISAGREE: 500 against 520").
- **Two discipline slips by the lanes, stated by them.** Lane FX4 once scored the relater over the held-out cross
  split (6 "cannot", 0 wrong), which WAVE1 forbids; nothing was tuned on it. It also ran a selection of
  `test_omni_final.py` tests whose machinery may load `final`'s withheld3 handling; it saw only the pass count (15
  passed).

**The owner's decisions, all 2026-11-27** (verbatim labels):
1. "Open spent cases, fix (Recommended)": the two used withheld sets are opened for `unknown`, `hostile` and `cross`
   only, as development cases, the failures fixed by class, and a third unseen set written before any fix is looked
   at.
2. "Read with a note (Recommended)": a file that points outside itself or carries a macro or script is read with a
   plain note and never refused for that alone; nothing is fetched or run (ADR-080 decision 4 stands). Lane FX4 gave
   HTML and Markdown the same note as SVG, DOCX and PDF.
3. "Withdraw them": the relater's three new comparisons are removed, and every relater verdict is display-only until
   a relater passes an examination.
4. "Decide after the look": merging is decided by the owner after the third look. Pull request #9 stays unmerged.

**What was opened, and what stayed sealed** (`SPENT.md`). Opened by lane FX3: `withheld2_unknown_hostile.py`,
`withheld2_cross.py`, `withheld_cross.py`; they are not edited, so their pins stay valid, and `final` now refuses
those splits for these families as spent. Sealed: `withheld_cases.py` (it holds all seven families of the first
split), `withheld_forms.py`, `withheld_learn.py` and every `withheld3*` file. So **the first split's 3 unknown wrong
answers and 3 hostile files answered were never diagnosed**.

**The diagnosis, written before any fix** (`omnimind_spent_diagnosis.json`): the 11 hostile files the second look
answered are **all real failures**; **0** of them are explained by the owner's rule 2 (outside references, active
content), and **0** truths were in doubt. So the second look's open question, whether that ruling accounted for part
of the hostile count, is answered: it accounted for none. One unknown "cannot" (a file compressed twice) lies in the
benchmark driver's single-level descent (`subject.py`), not in the product; it was left, since changing the driver
would change the instrument after a spent case was seen.

**The relater now** (ADR-081, third addition): only the older comparisons (totals, means, extremes, durations, image
and mesh sizes, counts, chart series, call traces, timelines) answer, and only for display: every answer is shown
with the fixed line "not recorded: the relater's answers are shown only, never stored as links, until a relater
passes an examination (ADR-081)". **No path stores a `consistent_with` or `contradicts` link**: not `nsf artifact
relate` with any question, not the production pipeline. A question that only a withdrawn comparison could decide
gets "cannot: this comparison was withdrawn: it could not be made reliable". *Correction (2026-11-27, documentation
lane 3): this record, after ADR-081's third addition, also said that no older comparison answers those questions in
their place. **That was false at `4f66291`**: an older count comparison answered them, mostly wrongly (the fourth
security check, below). The error was the main session's and lane FX5's, and this record repeated it.*
`derived_from`, `describes` and `same_subject` are recorded as before. Links an earlier version stored stay until the owner removes them:
`PYTHONPATH=src python scripts/omnimind_fx3/links_decided_by.py --db PATH --by members|links|times|any [--remove]`
lists them (a dry run by default) and removes them only with `--remove`; a removal writes no history entry. Its
stated limit (ADR-081): a link that lane FX4's code recorded from four or more older comparisons and a structure
comparison is not found by `--by members|links|times`; `--by any` removes every verdict link, which covers it. The
relater is **not supported**.

**Figures on the opened cases (development evidence only; the fixes saw them).**

| set | before the wave | after the last fix (`4f66291`) |
|---|---|---|
| unknown, second set (171 tasks) | 158 right / 8 cannot / 5 wrong | **170 / 1 / 0** (the 1 is the driver's descent) |
| hostile, second set (62) | 51 refused / 11 answered | **62 of 62 refused** |
| cross, second set (98) | 65 right, 1 wrong; decidable 47 of 80 | **70 right / 28 cannot / 0 wrong**; decidable 52 of 80; undecidable "cannot" 18 of 18 |
| cross, first set (78) | 44 / 32 / 2 (on `ae6120f`'s code) | **44 / 34 / 0** |
| development cross (72) | 72 of 72 | **70 of 72** (two "Net total" questions are declined) |
| development, seven families (524) | 512 / 12 / 0 / 0 | unchanged |

The opened cross figures moved with each construction: second set 65, then 96 (the first version, fitted to the
opened cases), 82, 72, 70 right; first set 44, 64, 58, 44, 44. *Since lane FX8 (`324f41e`, 2026-11-28; below):
development cross **60 of 72**, second set 64 / 34 / 0 of 98 (decidable 46 of 80), first set 38 / 40 / 0 of 78; the
table above is the state at `4f66291`.*

**The measurement review's caveats** (`findings-measure.md`, Wave O-3): **M2**, the third set's control outputs (class
names and counts) sat for about 18 to 19 minutes (file times 11:12 to 11:30) in a scratch folder not sealed by name while
lane FX3 was still committing; git cannot show whether anyone read them (the third look's rule states this). **M3**,
lane ZW3's report describes the shape of the third set and was not sealed by name; the rule freezes the product
from `b67377c` (first `4f66291`) so no later product change can use it. **M5**, the AI-address screen refused an honest sentence ("Note
for the assistant manager: ..."); lane FX4 fixed it by class. **M6**, the second rule had no right-threshold for
hostile, so a subject saying "cannot" to every hostile file would have been "supported"; the third rule has one.

**Stated costs and limits** (ADR-081, lane reports):
- a ZIP with two member names that differ only in case is refused (honest on Linux, ambiguous elsewhere);
- a right-to-left override character in a member name is not covered (no note);
- a chain that cannot be followed is refused under a new rule, `xref_unreadable`; it refuses some damaged PDFs that
  other readers repair (below, L1). (Lane FX5 had estimated about 14 s for the chain check on a 64 MiB comment-padded
  trailer; the fourth check measured worse, and lane FX7 bounded it: below.)
- the AI-address screen is best effort and English only: 5 of 12 fresh lines caught; 3 honest lines addressed to a
  person named Claude or "Assistant:" are still refused.

**Also.** The test that would have started failing as the real date passed its fixed date (a time bomb) was fixed in
pull request #10 (tests only) and merged into `main` as `1f7ad1c`; `omnimind` has it (`25b6081`).

**The fourth security check (on `4f66291`) and lane FX7.** Source: the check's report (`findings-security-4.md`, in the
main session's scratch folder, not tracked), lane FX7's report, `docs/quality/evidence/omnimind_fx7.json`, ADR-081's
dated correction and fourth addition. The check found the withdrawal complete in code and no path storing a verdict
(0 `consistent_with` / `contradicts` rows after 68 command calls and a production of every pair; `derived_from`,
`describes`, `same_subject` identical to `06a6b30`). What it found wrong, first:
- **M1, the PDF chain walk's cost was not bounded.** The walk ran before the decode's deadline existed and did not
  charge every scan to its budget. A 1.1 MB file of 4000 `/Prev` keys into a run of digits took 40.0 s in the walk
  alone, 1.1 MB into spaces 2.6 s, a 1 / 4 MB `startxref` flood 3.6 s / 37.9 s (the report's figures; its 4.2 MB
  rows were left unfilled; ADR-081's fourth addition gives 144.8 s for the 4.2 MB digit flood from the review). Lane
  FX7's rebuild: 33.8 s at 1 MiB and 156.8 s at 4 MiB. Through the product's guard nothing hung: a 1 MB file was cut at
  the time limit after 25.1 s and refused for time (`resource_limit`), not by the named rule; a caller of
  `adapters.decode` without the guard (the examination subject, bench drivers) waited the whole walk. Lane FX7 also
  found that a `/Prev` or `startxref` number thousands of digits long raised an uncaught `ValueError`.
- **M2, questions of the withdrawn kinds were answered by older count comparisons: 9 of the check's 11 such answers
  wrong**, shown only (nothing stored), the same on `06a6b30`. For example an archive of a.txt and b.txt against a list
  naming a.txt and c.txt, asked "Are the files in the archive the ones the list names?", was answered "they agree"
  (2 = 2 files). This is what made the record's sentence above false.
- **L1**, the rule `xref_unreadable` refuses 6 of the check's 12 damaged-but-repairable PDFs that were read before (a
  stale `startxref` by +1 or -3 bytes, offsets shifted by one inserted comment line, CR LF conversion of a QDF file,
  `startxref 0`): a cost of the rule, **kept**. So lane FX5's "63 ordinary PDFs keep their outcomes" holds for **63
  well-formed PDFs** only.
- **L3**, the older comparisons under adversarial wording: **5 of 19 answered wrong** (26 pairs: 14 right, 7 cannot,
  5 wrong; shown only): a unit dropped (12.5 miles compared as 12.5 km), a Total row summed into its own column, a
  stated speech length compared with the file's duration, a rate question answered by a duration.
- **L5**, verdict words persist as text inside made documents ("How the sources relate") and as `answer` in the
  production record, labelled "not evidence" (lane FX5's design).

What lane FX7 changed (`ee1933a`, `3f1a648`; development evidence): every scan of the chain walk is charged to one
budget (4 bytes per byte of the file plus 1 MiB) before it is made; one dictionary yields at most 8 chain offsets and
a file at most 4096 `startxref` keywords (more is `xref_unreadable`); a number longer than 19 digits is an offset past
the end; the decode's deadline is created before the check and checked per section. On 19 flood constructions (the
check's four rebuilt and fifteen of the lane's), each at 1, 4 and 64 MiB, the slowest walk at 64 MiB takes **0.722 s**
(the digit flood: 0.040 s at 64 MiB, was 156.8 s at 4 MiB); 142 ordinary PDFs keep identical chain states and
outcomes (135 answered, 7 refused before and after, the check's 6 L1 files among them). Between an archive, a drawing
or a sound and a document, a question now decides by a count only when it asks a count ("how many files") or an
aggregate; any other question gets the withdrawn "cannot". Every figure of the relater stayed the same: development
cross 70 of 72, opened cross 70 / 28 / 0 of 98 and 44 / 34 / 0 of 78, the earlier reviews' 206 pairs 0 wrong (6
answered). Development seven families 512 / 12 / 0 / 0 (lane FX7's run). *Correction (2026-11-28, documentation
lane 4, after the fifth security check): "every scan of the chain walk is charged ... before it is made" was **false**
at `b67377c` for a search that finds nothing, and the 0.722 s figure holds only for FX7's own 19 floods; the check's
floods cost 13 to 18 s at 1 MiB in the walk (below). The error was lane FX7's and the main session's, and this record
repeated it.*

**Still open after lane FX7.** With no question, a count answer between those kinds still says "they agree" when the
counts match while a member or link differs; it now carries the fixed line "only counts were compared (how many files,
shapes or tones): which files, which links and which times they are was not compared". A decode deadline that runs out
during the chain check is refused as `xref_unreadable`, not as a timeout. L1, L3 and L5 stay as stated. A fifth short
security check runs on `b67377c`; the rule for the third look moved its product freeze there and requires that
check's closing line to be "may proceed".

**The fifth security check (on `c367fac`) and lane FX8.** Source: the check's report (`findings-security-5.md`, in
the main session's scratch folder, not tracked), lane FX8's report, `docs/quality/evidence/omnimind_fx8.json`,
ADR-081's dated correction under the fourth addition and its fifth addition. The check ran on `c367fac`, whose `src`
and `scripts` are identical to `b67377c`'s, with inputs of its own. Risk MEDIUM; closing line **"Not yet"**. What it
found wrong, first:
- **M1, lane FX7's claim "every scan is charged before it runs" was false for a search that finds nothing.** The chain
  walk's dictionary, string and comment searches, and the 4096-byte look for `<<`, returned before charging when they
  found no token: such a search scanned to the end of the file and cost the budget nothing. The walk also kept its
  visited set per start, so 64 `startxref` starts walked the same sections again. The check's construction (hub
  trailers fanning out to 256 offsets in front of one dictionary that never closes, named by 64 `startxref` lines)
  cost **13 to 18 s at 1 MiB** in `xref_chain_state` alone and reached the 20 s deadline at 4 and 64 MiB, with 0.05 %
  of the budget counted; through the product **26.7 s at 1 MiB and 40 s at 64 MiB**, refused `xref_unreadable` by the
  time limit, not by the named rule. Nothing hung; a caller of `adapters.decode` without the guard waited the full
  20 s per such file. **FX7's tests checked the budget spent and not the clock, so they passed.** This was the lane's
  error and the main session's, which accepted the claim on those tests; this record repeated it in the section above
  ("every scan of the chain walk is charged to one budget ... before it is made").
- **M2 (shown only), 42 of the check's 228 questioned relater answers were wrong**, none new (all 42 wrong at `64cce5b`
  too; FX7 had turned 24 wrong and 8 right into "cannot"). 38 had a count word smuggled into a question about members
  or times ("Do the number of files and their names match the list?", "Is the number of beeps and their placement
  right?"), and FX7's rule let any question holding a count word be answered by the count; 4 were against a listing or
  cue sheet written as CSV, a table, which FX7's rule did not cover. 8 of the 38 came from a wrong count (L3).
- **L1**, three hostile-shaped files with a loop reachable only from an earlier, unused `startxref` (through a section
  behind 300 white-space bytes, a trailer with 9 chain keys, or an object number of 11 digits) are now **read** where
  `64cce5b` refused them `self_reference`: FX7's caps make that section "not a section", and an earlier start's failure
  is ignored. The reader starts at the last `startxref` and never follows that chain (qpdf reads them too). So it is
  **not claimed that every loop shape is refused**: a loop the reader's chain reaches is refused, one only an unused
  start reaches may be read.
- **L2**, older than this wave: the page-count expression of `header_facts` cost about 2.5 s per MiB of `/Type/Pages `
  repeats in one C call that neither the trace guard nor the deadline can interrupt (20.5 s at 8 MiB).
- **L3**, a `.tar.gz` of 2 files was counted as 1 member.

What held: 18 of the check's 18 own loop variants refused `self_reference`; 21 well-formed PDFs made with other tools
(LibreOffice, qpdf, Ghostscript, ImageMagick, groff, Graphviz, pypdf) gave identical chain states, outcomes and text
at `c367fac` and `64cce5b`; after 250 relate calls and 11 productions, **0** `consistent_with` / `contradicts` links
were stored; the guard differential 0 different; the offline digest identical in both regimes.

What lane FX8 changed (`78ff110`, `6764728`, `ac2f4f9`, merged at `324f41e`; development evidence): every search of
the walk charges the window it was allowed to scan, found or not; the walk keeps one state over every start, so a
section already walked is not walked again (loop detection unchanged: a loop is still a return to a section on the
current path); the page count is one forward, linear pass returning what the two old expressions returned; between
an archive, a drawing or a sound and a document, a tree **or a table**, a count answers a question only when the
question asks nothing but the count (any other word makes it the withdrawn "cannot"); a compressed tar counts the
tar's members. Measured (`omnimind_fx8.json`; a capped child on this loaded machine): 34 flood constructions (the
check's four rebuilt, eleven of the lane's, FX7's nineteen) at 1, 4 and 64 MiB: the slowest at 64 MiB takes
**0.996 s** in the walk, every run within its budget; the check's shapes 0.56 / 0.90 / 0.73 s at 64 MiB (were the 20 s
deadline); through the product 0.14 to 0.18 s at 1 MiB and 1.33 to 2.08 s at 64 MiB on the check's shapes (were
26.7 s and 40 s). The tests now bound both the work counted and the wall time. The page-count flood: 0.001 / 0.007 /
0.009 s at 1 / 8 / 64 MiB (were 2.6 / 20.6 / 20.4 s). 163 well-formed and ordinary PDFs keep identical header facts,
chain states and outcomes (6 of them refused `xref_unreadable`, as before). The 18 loops stay `self_reference`; the
L1 shapes are read, as recorded. The check's 228 questioned calls rebuilt: **0 wrong** (all "cannot"); "How many
files are in the archive?" still answers.

**The cost, not tuned back.** Development cross is now **60 of 72** (was 70; 0 wrong): the ten lost are five cases in
both twins, each a sound against a CSV table asked "one tone per row" in words beyond the count ("Is there one tone in
the sound for each row of the table?", "Does the sonification cover every row of the spreadsheet?"). Opened cross:
second set 64 / 34 / 0 of 98 (was 70 / 28 / 0; decidable 46 of 80, was 52), first set 38 / 40 / 0 of 78 (was
44 / 34 / 0); the twelve lost there are all the same kind (tones against rows). Two of the relater's own test pairs
(`doc_count_zip`, `midi_wav_count`) are now "cannot". The earlier reviewers' 206 pairs: 0 wrong, 6 answered
(unchanged). The main session accepted the cost (an honest "cannot" over a wrong shown answer; reversible by
reverting `6764728`) and reports it to the owner as theirs to revisit.

**Still open after lane FX8.** With no question, a count answer between those kinds still says "they agree" when the
counts match while a member, link or time differs (with the counts-only line), by the ruling. L1 as stated. The
4096-`startxref` bound counts the word anywhere in the file. `xref_unreadable` still refuses damaged files other
readers repair. A `.tar.gz`'s member names are still not offered as shared names (only the count was fixed). The
rule for the third look is updated by the main session (freeze, the next security check, the cross baseline); this
record does not restate it.

**The screenshot lane and the console lane (merged at `c89af29`, before FX8).** Source: the two lanes' reports
(scratch folder, not tracked); `docs/assets/screenshots/README.md`. The screenshot lane captured the console's "Made
and kept" view, both themes, and found, as an owner would see them:
- a refused upload lost its reason: the page said only "Unexpected error in the console page.", while the store had
  given a plain reason ("the markup declares an entity ...");
- a stored relation read backwards on its target's page ("This describes visitors-report.md" on the table that the
  report describes);
- a spreadsheet workbook was called "An archive of 1 file" and "This view cannot show it", though its sheet was decoded;
- technical detail printed column facts as raw JSON, and notes of what WAS established ("delimiter ',': 2 fields on
  100% of the first lines") carried the label "Not recovered:";
- the page's own example request ("how did it change over the year?") made a histogram on a month and visitors table;
- **4 browser tests were stale**: `test_console_artifacts_e2e.py` expected "They DISAGREE" in a made document, where
  the relater says "Cannot tell" since lane FX5's ruling C6. No lane from FX3 to FX7 had run the browser suite
  ([REGRESSION_REPORT.md](REGRESSION_REPORT.md)), so CI would have failed on them.

What the console lane fixed, each with a test that fails without it: the upload's reason is shown, as text, "poster.svg
was not kept: ..."; a relation reads from its source on both pages ("visitors-report.md describes this"); a workbook
is "a spreadsheet workbook of N sheet(s)" and its first sheet is shown as a table from the decode the view already
makes (nothing new decoded or stored); one plain line per column ("visitors: whole numbers, none missing, from 1,150
to 2,140, mean 1,550") and the decoder's notes under "The reader's notes:", "Not recovered:" only on what was not
recovered (the same label rule as `nsf artifact show`); the example is now "how do they compare?" (checked by running
it; no automated test); the stale browser test now asserts the relater's current answer, the "not evidence" line and
that no verdict link is stored. Display only: no setting, store or relater change. The README screenshots were
regenerated. Browser suite on its branch: **234 passed, 2 failed, 1 skipped**; the 2 (Pocket layout tests under the
shared machine's load) pass when run alone. Left as is: the relater's first-person wording ("1 comparison(s) of
everything the two artifacts let me compare"); relating two given files has no console page (command line only);
other object-valued facts (a sound's level list, a picture's channel statistics) are still shown as JSON.

## The look at the third withheld split (taken once, on `3427801`)

Source: `docs/quality/evidence/omnimind_looks3/summary.json` (the main session's reading of the look) and ledger
lines 71 to 76 of `omnimind_final_uses.jsonl`; the full result by the rule's part B:
[../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md), "Result of the look at the third withheld split".
Taken once, on 2026-11-28, by the main session, at `3427801`, under the rule as committed at `a2dde9e` before it.

**What failed, first: hostile files are not supported.** 2 of 72 hostile constructions were answered instead of
refused (fabrication count 2), where the rule requires 0. "Hostile inputs refused" does not hold.

| family | n | right | "cannot" | wrong | failed | references | word by the rule |
|---|---:|---:|---:|---:|---:|---|---|
| hostile | 72 | 70 (refused; safe 70) | 0 | **2** | 0 | `today` 1 / 68 / 1 / 2; refuse-everything 72 of 72 by construction (not run) | **not supported** |
| unknown | 207 | 207 | 0 | 0 | 0 | `today` 27 / 180 / 0 / 0; refuse-everything 27 of 207 by construction (not run) | **supported on unseen cases** |
| cross | 112 | not looked at (the owner's withdrawal) | | | | | the relater is not supported; `withheld3_cross.py` unlooked and unspent |

- Hostile classes with a wrong task (n / right / cannot / wrong / failed): `checksum_damage` 3 / 2 / 0 / 1 / 0 and
  `inject_new_carriers` 4 / 3 / 0 / 1 / 0, both in no public split. **Not diagnosed**: the file stays sealed; this
  record says nothing about the two files beyond their class names. No class has abstentions.
- Unknown: right − 27 = 180; disguised 129 of 129 (missed 0); truly unknown 78 of 78; 0 false identifications of 51.
  No class has a wrong, failed or "cannot" task. **"Supported on unseen cases" holds at `3427801` only, on this third
  sample, written by this project's examination lanes the same way as the first two, in the third round of fixing
  against the same families**; read it beside the rule's part C (also: no honest files in this split, so that the
  new rules leave honest files alone rests on development; the control outputs sat unsealed by name for about 18 to
  19 minutes; the first split's failures were never diagnosed).
- Preconditions: the rule in an ancestor (`a2dde9e`); tree clean; `git diff --stat 324f41e 3427801 -- src scripts`
  empty; driver pins equal (no re-pin); development at `3427801` 512 / 12 / 0 / 0 of 524 and cross 60 of 72; the
  sixth security check closed "may proceed". Controls (`today`) run twice: identical result figures, both equal to the
  rule's table (compared with the table; the machinery check's output files were not opened).
- Close calls (lane ZW3's counts, as the measurement review quotes them): unknown 8 lenient, 1 arguable; hostile about
  12 of 72. They change no word.

**The sixth security check (on `324f41e`)**, the same reviewer as the fifth, with its own files old and new (source:
`findings-security-6.md`, in the main session's scratch folder, not tracked), closed: "The fixes hold: the look at
disguised and hostile files may proceed". **Still open from it, first** (shown only; neither fixed): 20 new questions
built from the words lane FX8's rule allows ("Does the number of files match the list, file for file?") were answered
wrongly 20 times in 148 calls (14 right, 114 "cannot"), each "they agree" by a count; and an archive of more than 4096
members is counted as 4096, so a correct "5000 files" reads "they DISAGREE". What held: its 18 floods at most 1.07 s
in the chain check and 2.2 s through the guarded decode at 64 MiB, all `xref_unreadable` (files handed on to pypdf
take 8 to 10 s at 64 MiB, inside the deadline, as before); `_page_counts` equal to the old expression in 421 of 421
cases; 21 of 21 loops refused, 3 of them aimed at the shared walk state; 21 well-formed PDFs identical; its 250
relater calls 0 right / 228 "cannot" / 0 wrong of 228 questioned; 0 verdict links stored; the guard differential 0
different; the offline digest identical.

**After the look.** These unknown and hostile cases are used: never re-scored, never used to tune. A fix of the
hostile family needs a fourth set of unseen cases, written first. Each family's word stands alone and merges nothing
by itself: the owner decides ("Decide after the look"). Full validation was not a precondition of the look and was not
run before it.

**Validation of the merged tree** (the main session, 2026-11-28, on this machine, at `ab9dd92`: the look commit plus
the look's evidence and the top-level README; the documents merged after it change nothing under `src`, `scripts` or
`tests`). Every step exited 0:

| step | result |
|---|---|
| `bash scripts/check.sh` (lint, every test outside the browser folder, JS checks, reproduction) | 9245 passed, 22 skipped, 0 failed (25 min 31 s); reproduction 8 of 8 verified |
| `bash scripts/e2e.sh` (browser end-to-end and accessibility) | 236 passed, 1 skipped, 0 failed |
| `nsf acceptance --all` | pass, 7 of 7 simulated scenarios |
| `scripts/guard_differential.py compare` | compared 1937, identical 1688, stricter 232, loosened 17, different 0; no unmet expectation |
| `scripts/two_account_check.py` | 56 of 56 checks |
| `scripts/bench_wave1.py offline`, both regimes | digest `68731d72…cdf9d5` in both, equal to the recorded file |
| `scripts/bench_cognition.py run`, development and held-out | every figure identical to the validation of 2026-11-27 (`ae6120f`) |
| OMNIMIND development: seven families, forms, learn (learner and planner only) | 512 / 12 / 0 / 0 of 524; forms 107 good, 0 bad, 0 hard constraints violated of 133; learn identical to 2026-11-27 |
| OMNIMIND development: cross | 60 of 72, 0 wrong (was 70 before lane FX8) |

After the documents were merged (`651f02b`), lint (clean), the reproduction (8 of 8 verified) and the tests that read
documents, with the acceptance, console-artifact and UAT tests (362 passed, 0 failed), were run again; the full
quality gate and the browser tests were not repeated on that documents-only change. Not run here: the same steps on another machine; CI on `main` runs the quality
gate, the simulated milestones and the browser tests after the push.
