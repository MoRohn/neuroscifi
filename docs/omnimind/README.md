# Project OMNIMIND

Status: 2026-11-27, brought up to date by documentation lane 3 from `omnimind` at `4f66291` and again at `b67377c`
(Wave O-3 below, with the fourth security check and lane FX7), and on 2026-11-28 by documentation lane 4 at
`324f41e` (the fifth security check, lane FX8, the screenshot and console lanes) and from `ab9dd92` (the sixth
check and the third look, taken at `3427801`). Since
the paragraph that follows was written, `omnimind` was pushed as far as `06a6b30`, where the draft pull request #9
carries it; nothing of it is merged into `main`. As written then: Waves O-0 and O-1, three independent reviews with second passes, fix lanes F1 to F5 and these
documents are merged into the integration branch `omnimind` (`ad28fcf`, schema 21; Wave O-2 below). The main session ran the final
validation on `55f89be` (the commit that pins the drivers beside the look rule) and took the withheld looks there, once
each. It was a **local branch** when this was written; *update 2026-12-11:* OMNIMIND has since been merged into `main` (2026-11-28) and pushed.

Project OMNIMIND is the owner's programme to let NeuroSciFi take in information in many forms and make results that
are not only text, on top of the system that exists and without replacing any of it. Every capability is a function
or command with a name that says what it does, sits behind a setting or an explicit owner command, and is measured on
an examination written before it.

## The result, on one screen

**Latest (2026-11-28): the look at the third withheld split was taken once, at `3427801`. Hostile files are NOT
supported: 2 of 72 were answered instead of refused** (classes `checksum_damage` and `inject_new_carriers`, in no
public split, not diagnosed). **Disguised and unknown files are supported on unseen cases: 207 of 207**, at that
commit only, on a third sample written the same way as the first two, in the third round of fixing against the same
families (the rule's part C says what this does not establish). Cross was not looked at and the relater stays not
supported. The owner decides on merging (section "Wave O-3" below).

**Before that: in Wave O-3 the spent cases were opened and fixed; the relater's three new comparisons were built three
times, broken three times by fresh reviewers (24 of 27, 30 of 56, 31 of 63 new pairs wrong) and withdrawn; every
relater verdict is shown, never stored, and the relater is not supported. The look at a third unseen set, for unknown
and hostile only, was ruled before it** (section "Wave O-3" below).
Since then the fifth security check closed "Not yet" (lane FX7's bound on the PDF chain walk did not hold for searches
that find nothing: 26.7 s at 1 MiB through the product); lane FX8 fixed it, and its relater fix cost **development
cross 60 of 72** (was 70).

**Before that: the fix wave (Wave O-2) was examined once on a second withheld split and none of the three fixed mechanisms
earned "supported"; the owner's condition for merging is not met** (section "Wave O-2" below).

NeuroSciFi can now **take in** a file the owner hands over (`nsf inspect`, `nsf artifact add`; the console's upload
when turned on): it identifies it by content, decodes it within limits in a guarded child process (66 readers: tables,
documents, trees, code, notebooks, archives, SQLite, lossless images, uncompressed sound, MIDI, meshes, maps, arrays),
reads only the header or structure of compressed images, compressed audio and video, and keeps it beside the
individual where forget and restore reach it. It can **relate** two artifacts by measuring what one shows against what
the other states (`nsf artifact relate`), **decide** the form of a result before making it and say why (the form
planner), **make** 30 kinds of result (charts, diagrams, documents, tables, data files, sounds, solids, pictures,
explorable models) and **check** each with an independent reader of its bytes before keeping it as "made by the
system, not evidence". **On the withheld split, which no lane tuned against, it gave wrong answers for the first time**: 6 in the seven
families (3 disguised or unknown files answered falsely; 3 hostile files answered instead of refused) and 6 in relating
two artifacts (an image against its caption was answered every time and right on 5 of 10, no better than a coin).
Those three looks are **not supported**; the weaknesses are known now and must be examined afresh on new withheld
cases. Supported on unseen cases: intake, honest, compound, made and transform (629 right, 17 "cannot", 6 wrong, 0
failed of 652 in all; today's system 72 right, 2 wrong, 3 failed), and nothing else: the form planner's and the learner's withheld looks are VOID by the rule (two controls were not run; figures reported as measured, establishing nothing under the rule) (as measured: the
planner's good 0.687 against the shape-only table's 0.480; the learner 0.713 against the planner alone's 0.440 with
simulated people, below the benchmark's own majority rule). The first withheld split is spent for identification,
refusal and the relater; only the second can measure the fix wave. On held-out it had
answered 510 of 528 with 0 wrong. It **cannot** see or hear (no such model here), decode JPEG, MP3 or video frames, or
say what a picture depicts. **Nothing reaches the answer path** (every answer in conversation is still sentences),
Pocket, voice or agents; **nothing is on in a bare individual except viewing in the console**, and `nsf setup`
turns on upload from the console and recording which results the owner keeps (form learning "record", never
"apply"; [ADR-083](../architecture/ARCHITECTURAL_DECISIONS.md)). It is part of `main` since 2026-11-28. No
done-criterion of the directive is met without qualification: [FINAL_REPORT.md](FINAL_REPORT.md).

## The twelve deliverables (directive §17)

| # | deliverable | file |
|---|---|---|
| 1 | Multimodal capability audit | [CAPABILITY_AUDIT.md](CAPABILITY_AUDIT.md) (after, beside the unchanged baseline) |
| 2 | Universal artifact architecture | [ARTIFACT_ARCHITECTURE.md](ARTIFACT_ARCHITECTURE.md) (as built) |
| 3 | Cognitive gap analysis | [COGNITIVE_GAP_ANALYSIS.md](COGNITIVE_GAP_ANALYSIS.md) |
| 4 | Creative intelligence assessment | [CREATIVE_INTELLIGENCE_ASSESSMENT.md](CREATIVE_INTELLIGENCE_ASSESSMENT.md) (the form planner as measured; creativity is not measured) |
| 5 | Implementation matrix | [IMPLEMENTATION_MATRIX.md](IMPLEMENTATION_MATRIX.md) |
| 6 | Production-ready integrations | [PRODUCTION_INTEGRATIONS.md](PRODUCTION_INTEGRATIONS.md) ("production-ready" is not claimed) |
| 7 | Multimodal quality benchmarks | [BENCHMARKS.md](BENCHMARKS.md), leading to [../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md) and [../quality/OMNIMIND_BENCHMARK_FORMS.md](../quality/OMNIMIND_BENCHMARK_FORMS.md); the held-out record [../quality/evidence/omnimind_heldout/README.md](../quality/evidence/omnimind_heldout/README.md) |
| 8 | Recursive knowledge validation | [RECURSIVE_KNOWLEDGE_VALIDATION.md](RECURSIVE_KNOWLEDGE_VALIDATION.md) |
| 9 | Complete regression report | [REGRESSION_REPORT.md](REGRESSION_REPORT.md) (with the final validation at `55f89be`) |
| 10 | Updated architecture documentation | [ARTIFACT_ARCHITECTURE.md](ARTIFACT_ARCHITECTURE.md) and [../architecture/SYSTEM_ARCHITECTURE.md](../architecture/SYSTEM_ARCHITECTURE.md) section 9 |
| 11 | Operational runbook | [RUNBOOK.md](RUNBOOK.md) |
| 12 | Final implementation report | [FINAL_REPORT.md](FINAL_REPORT.md) (with the withheld looks) |

Decisions: ADR-070 to ADR-081 in [../architecture/ARCHITECTURAL_DECISIONS.md](../architecture/ARCHITECTURAL_DECISIONS.md)
(ADR-073, 076, 077, 078, 080 and 081 carry dated additions of 2026-11-27).

## The directive in three sentences

The owner's directive (2026-11-26, saved verbatim in the owner's working copy as
`.omc/handoffs/omnimind-directive.md`, which git does not track) asks NeuroSciFi to take in documents, tables, images,
sound, video, code, geometry and data, keep each in a form that does not throw away its structure, and relate different
kinds of content to each other. It asks the system to decide what form a result should take before making it, and to
make that result with checks that do not rely on the system judging its own work; the owner named this "Creative
Output Intelligence" as the most consequential addition. It requires the existing system to be audited first, every
change to be additive, reversible, tested and benchmarked, and anything that cannot be verified to be reported as
unverified or blocked, not as done.

These documents make no claim of consciousness, understanding, general or superhuman intelligence, or creativity.

## Hard rules, and where each is enforced

| rule | where it is enforced |
|---|---|
| Additive and reversible: nothing existing replaced; every new behaviour an owner command or a setting off by default (exceptions, stated: the console's view is on; `nsf setup` is the owner turning on console upload and form learning "record", ADR-083, while the built-in defaults stay off) | with the defaults, the offline digest equals `docs/quality/evidence/offline_deterministic_aarch64.json` in both regimes, `scripts/reproduce.py` passes and `scripts/guard_differential.py compare` reports 0 different (every lane and the code review's second pass; [REGRESSION_REPORT.md](REGRESSION_REPORT.md)) |
| Dependencies: the default path imports only the standard library, numpy, zstandard and segno; `pypdf` and Chromium optional and lazy; nothing installed or downloaded | `pyproject.toml`; the code review's import check (the artifacts package needs only numpy); `scripts/two_account_check.py` 56 of 56 |
| No fabricated understanding: a reader decodes, or says what it could and could not establish; an unknown format gets the capability-discovery answer | `adapters.catalog()` is the only statement of what can be read; the benchmark counts every false answer as wrong: 0 on development and held-out |
| Untrusted bytes: allocation charged before it is made; no extraction to disk, execution, `eval` or unpickling; no DTD; text screened for instructions aimed at an AI | `Limits`, `artifacts/safe*.py`, the guarded child process (`artifacts/guarded.py`); the hostile family (23 of 23, 22 of 23); the security review's second pass |
| Nothing generated becomes evidence | `provenance.MADE` (ADR-071 after ADR-049); schema 20's triggers refuse an artifact id in 15 evidence-side tables; every listing labels made things |
| Forget, restore, quiet and scopes reach everything stored | `store.py` forget and `scan_root`, `checkpoints` replay, owner-only readers; lane A's and fix lane F1's tests; a file the scan cannot finish is held, not deleted (fix lane F4, `test_f4_forget_hold.py`) |
| No self-grading: checks never import makers; benchmark answers come from the benchmark's own generators | an import test over `artifacts/check/`; `acceptance/omni/` never imported by product code; the drivers only translate (`test_the_drivers_only_translate`) and are pinned for the looks |
| Honest words | these documents; the measurement review reads them against the evidence |
| The interface: the Presence entity centred; grayscale; plain words; light and dark; keyboard; axe-clean | `tests/e2e/test_console_artifacts_e2e.py`, `tests/console/test_palette_rule.py` |
| Privacy and the host: 127.0.0.1 only; no new daemon or listener; no network; logs carry ids, sizes and hashes | `console/server.py`; the launch-site classification test (`tests/test_launch_sites.py`) |
| Schema steps appended, forward-only, one per lane that was allowed one | `instance/schema.py` `MIGRATIONS`: 20 (lane A), 21 (lane L); `docs/operations/MIGRATIONS.md` |

## Waves and lanes, as they ran

| step | lanes (last commit) | merged into `omnimind` |
|---|---|---|
| Phase I | four read-only audits | the baseline in [CAPABILITY_AUDIT.md](CAPABILITY_AUDIT.md) |
| O-0 | S audit defects (`5445ea0`); K kernel (`3d85260` + follow-ups); A store, schema 20 (`e2e940f`); B1 documents, tables, code, archives, SQLite (`617e604`); B2 images, sound, video containers, meshes, maps, arrays (`a48bdf0`); C planner (blind `8d84f29`, tuned `c5d3230`, frozen `4388f4d`); G1 pictures, documents, data files and checks (`7c02595`, after the G1b follow-up); G2 sound, solids, rasters, explorable models and checks (`9b31760`); Z examination (`320f068`); ZF forms, cross, learn examination (`542dfd9`); ZW withheld split (`df5c820`); docs-0 (`abc6be4`) | yes |
| O-0 integration | int (`c1f5f2f`); the merge of `main` with Cognitive Genesis Wave 4 (`1a00f50`) | yes |
| O-1 | P production pipeline (`b87d90f`); R relating (`e0e056a`); L learning, schema 21 (`2d19a76`, `d8aaf04`); int2 integration (`505b55b`); U console view (`841c3a0`) | yes |
| reviews | security, measurement, code on `505b55b`; second passes on `09bfff6`: all three "offer to the owner: yes", with residues | (reports, not code) |
| fixes | F2 benchmark (`4a6986e`); F1 product (`b4798aa`, `bb113ab`); F3 the rest (`a0c7491`) | yes (`09bfff6`) |
| last | F4 the second passes' residues (`1aa7eb6`); docs-2 these documents | F4: merged (`5c29da4`); docs-2: merged |
| after | F5: the make summary after a partial read, `--partial` on a large archive, `make` exit codes, the remaining non-plain words, the `artifact_max_bytes` help (`bf3dac6`) | merged (`20a86ec`) |
| then | driver pins with the look rule (`55f89be`); the main session's full validation there; the withheld looks, once each (`21193c4`) | done; the owner's questions next |

## Wave O-2: fix what the withheld look found

On 2026-11-27 the owner decided that the three weaknesses the first withheld look found (false answers on disguised
or unknown files; hostile files answered instead of refused; the relater answering a pair it cannot measure) be fixed,
and nothing else added: no new format, form, command or setting. Lane FX fixed them by class (ADR-080); lane ZW2 wrote a
second withheld split without reading product code (unknown 171 tasks, hostile 62, cross 98); lane FX2 made the
refusal rule one rule (parser-level attacks refuse the whole file; references outside the file and embedded active
content are named in a note, never followed or run, and never refuse by themselves). The third review passes found the
first withheld split spent for these mechanisms, the forms and learn looks VOID by the rule, and FX's corpora to be
regression evidence only. **The one look at the second withheld split was taken on `ae6120f`, under its rule committed before it
([../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md)), and none of the three earned "supported"**:
unknown 158 right, **5 wrong** of 171; hostile 51 refused, **11 answered instead of refused** of 62; cross 65 of 98
with 1 wrong of 48 answered and "cannot" on all 18 undecidable cases, but right on only 47 of 80 decidable cases (the
rule needs 60): it stopped guessing and declines too much to count as working. The fixes closed the classes the fix
lane named and did not generalise to new constructions. Both withheld splits are spent for these families; any
further fix needs a third set of unseen cases written first. The owner's condition for merging was examined and is
**not met**; the pull request stays unmerged pending the owner's decision. Details: [FINAL_REPORT.md](FINAL_REPORT.md).

## Wave O-3: open the spent cases, fix, and a third unseen set

On 2026-11-27 the owner decided (verbatim labels): "Open spent cases, fix (Recommended)", so the two used withheld
sets were opened for `unknown`, `hostile` and `cross` only, as development cases, and a third unseen set was written
first by lane ZW3 (unknown 207 tasks, hostile 72, cross 112); "Read with a note (Recommended)", so a file that points
outside itself or carries a macro or script is read with a plain note, never refused for that alone and never fetched
or run; later "Withdraw them" and "Decide after the look". `src/neuroscifi/acceptance/omni/SPENT.md` lists what was
opened; `withheld_cases.py` stayed sealed, so the first split's 3 unknown and 3 hostile failures were never diagnosed.

**What failed.** The relater's three new comparisons (an archive's members against a listing, a drawing's links against
a text, a sound's cue times against a cue sheet) were built three times, by cue words, then by required words, then by
a closed grammar over plain sources; each version was broken by a fresh security reviewer with new pairs: 24 of 27, 30
of 56, 31 of 63 answered wrongly, where the code before the wave said "cannot" to almost all of them. By the owner's
decision they are withdrawn: those questions get "cannot" (since lane FX7 also when an older count comparison
would have answered them, unless a count is asked), every relater verdict is shown with a fixed "not recorded"
line, **no path stores `consistent_with` or `contradicts`**, and `derived_from`, `describes`, `same_subject` are
recorded as before. The hostile fixes were shown narrow by two reviews and reworked, the PDF loop class once more after
a third. Two of the main session's rulings were wrong or costly: question-less links between a production's sources
were first restored as if they were facts of construction (false links were recorded through it until corrected), and
its scope ruling for question-less comparisons was broader than the reviewer's remedy (a stated total of 520 beside a
column summing to 500 now shows "Cannot tell"). Lane FX4 states two discipline slips: one scoring of the relater on the
held-out cross split, and one test selection that may load the third set's machinery.

**What the diagnosis found.** The 11 hostile files the second look answered are all real failures (0 explained by the
owner's references rule, 0 truths in doubt). One unknown "cannot" lies in the benchmark driver's single-level descent
and was left. On the opened cases, development evidence only: unknown 170 right / 1 "cannot" / 0 wrong of 171, hostile
62 of 62 refused, cross 70 / 28 / 0 of 98 on the second set and 44 / 34 / 0 of 78 on the first; development cross 70 of
72 (at `4f66291`; since lane FX8, 2026-11-28: 64 / 34 / 0, 38 / 40 / 0 and **60 of 72**, below). **Nothing about
unseen files follows from these.** The rule for the third look, written before it, is in
[../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md); its result goes into
[FINAL_REPORT.md](FINAL_REPORT.md) (section "Wave O-3" and "The look at the third withheld split" after it).

**The fourth security check (on `4f66291`) and lane FX7.** The check found the withdrawal complete and no path storing
a verdict, and two faults. The PDF chain walk's cost was not bounded: a 1.1 MB file cost 40 s in the walk alone; the
product's guard cut it at its time limit and refused it for time, while a caller without the guard waited the whole
walk. And questions of the withdrawn kinds that used none of the withdrawn words were answered by older count
comparisons: **9 of 11 such answers wrong** (shown only, the same before the wave). **Correction: this record said, as
ADR-081's third addition did, that no older comparison answers those questions in their place; that was false** (the
main session's and lane FX5's error). It also found that `xref_unreadable` refuses 6 of its 12 damaged-but-repairable
PDFs that were read before (a cost of the rule, kept: lane FX5's "63 ordinary PDFs" are 63 well-formed PDFs), that
the older comparisons answered 5 of 19 adversarially worded pairs wrongly (shown only), and that verdict words stay
as text in made documents. Lane FX7 bounded the walk (one budget for every scan; the slowest of 19 flood
constructions at 64 MiB now 0.722 s; 142 ordinary PDFs unchanged) and let a count decide between those kinds only
when the question asks a count; every relater figure stayed the same (development cross 70 of 72). Still open: with
no question, a matching count still shows "they agree", now with a line saying only counts were compared; a deadline
that runs out in the chain check is named `xref_unreadable`, not a timeout. The rule's product freeze moved to
`b67377c`, and the look waits for a fifth short check to close with "may proceed".

**The fifth security check (on `c367fac`) closed "Not yet", and lane FX8.** **Lane FX7's claim "every scan is charged
before it runs" was false** for a search that finds nothing: such a search scanned to the end of the file and cost
the budget nothing, and each `startxref` start walked the same sections again. The check's floods cost 13 to 18 s at
1 MiB in the chain walk alone; through the product 26.7 s at 1 MiB and 40 s at 64 MiB, refused `xref_unreadable` by
the time limit, not by the named rule (nothing hung). FX7's tests checked the budget spent and not the clock, so they
passed: the lane's error and the main session's, and this record repeated the claim above. The check also found 42 of
its 228 questioned relater answers wrong (shown only, none new: 38 with a count word smuggled into a question about
members or times, 4 against a listing or cue sheet written as CSV); three files with a loop reachable only from an
earlier, unused `startxref` now read (the reader never follows that chain), so **it is not claimed that every loop
shape is refused**; an older page-count expression costing 2.5 s per MiB that nothing can interrupt; a `.tar.gz`
counted as one member. What held: 18 of 18 of its own loops refused, 21 well-formed PDFs identical, 0 verdict links
stored, the guard differential 0 different, the offline digest identical. Lane FX8 (`324f41e`) charges every search,
found or not, walks each section once over all starts, counts pages in one linear pass, and lets a count answer only a
question that asks nothing but the count (tables included): the slowest of 34 floods at 64 MiB takes 0.996 s in the
walk; through the product 0.14 to 0.18 s at 1 MiB and 1.33 to 2.08 s at 64 MiB on the check's shapes; 163 well-formed
or ordinary PDFs unchanged; the 228 calls 0 wrong. **The cost: development cross 60 of 72** (was 70; 0 wrong; a sound
against a table, "one tone per row", is no longer answered when the question asks more than the count), opened cross
64 / 34 / 0 of 98 and 38 / 40 / 0 of 78; accepted by the main session (an honest "cannot" over a wrong shown answer)
and the owner's to revisit. Details: [FINAL_REPORT.md](FINAL_REPORT.md), section "Wave O-3".

**The screenshot lane and the console lane.** Capturing the console's "Made and kept" view for the README, the
screenshot lane found what an owner would see: a refused upload lost its reason ("Unexpected error in the console
page."), a relation read backwards on its target's page, a workbook called "An archive of 1 file", raw JSON and "Not
recovered:" on ordinary notes, an example request that made a histogram, and 4 stale browser tests expecting "They
DISAGREE" that no lane since FX3 had run (CI would have failed). The console lane fixed each, with a test that fails
without the fix, and regenerated the screenshots; its browser suite: 234 passed, 2 failed (Pocket layout tests under
load, passing alone), 1 skipped. Left as is: the relater's first-person wording; relating two given files has no
console page (command line only).

**The sixth security check and the look at the third withheld split.** The sixth check (the fifth's reviewer, on
`324f41e`, with its own files old and new) closed "The fixes hold: the look at disguised and hostile files may
proceed". It left two things open, shown only and not fixed: 20 new questions built from the words lane FX8's rule
allows were answered wrongly 20 times in 148 calls (each "they agree" by a count), and an archive of more than 4096
members is counted as 4096. What held: its floods at most 1.07 s in the chain check and 2.2 s through the guarded
decode at 64 MiB; 21 of 21 loops refused; 21 well-formed PDFs identical; its 228 questioned relater calls 0 wrong; 0
verdict links stored. The look was then taken once, at `3427801` (the product frozen since `324f41e`; controls run
twice, equal to the rule's table; development 512 / 12 / 0 / 0 and cross 60 of 72 there):

| family | n | right | "cannot" | wrong | failed | word |
|---|---:|---:|---:|---:|---:|---|
| hostile | 72 | 70 | 0 | **2** | 0 | **not supported** ("hostile inputs refused" does not hold) |
| unknown | 207 | 207 | 0 | 0 | 0 | **supported on unseen cases** (at `3427801`, on this third sample; the rule's part C) |
| cross | 112 | not looked at | | | | the relater is not supported |

These cases are now used. A hostile fix needs a fourth set of unseen cases, written first. The full result:
[../quality/OMNIMIND_BENCHMARK.md](../quality/OMNIMIND_BENCHMARK.md), "Result of the look at the third withheld
split".

## Where to read next

- What changed for each pathway, and what exists now: [CAPABILITY_AUDIT.md](CAPABILITY_AUDIT.md).
- What failed and every figure: [BENCHMARKS.md](BENCHMARKS.md), [FINAL_REPORT.md](FINAL_REPORT.md).
- How to use, switch off and roll back: [RUNBOOK.md](RUNBOOK.md).
- The programme before this one, whose rules OMNIMIND keeps: [../genesis/README.md](../genesis/README.md).
