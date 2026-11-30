# Implementation matrix, with outcomes (deliverable 5)

Status: 2026-11-27, brought up to date by documentation lane 3 from `omnimind` at `4f66291` (Wave O-3 rows and decisions
added) and at `b67377c` (lane FX7), and on 2026-11-28 by documentation lane 4 at `324f41e` (the fifth security check,
lane FX8, the console lane). Earlier: written by documentation lane 2 on `omnimind` at `09bfff6` with fix lanes F4 (`1aa7eb6`) and F5 (`bf3dac6`) merged. The first version (2026-11-26, in git
at `abc6be4`) ranked 54 changes by a score of benefit, value, impact, confidence, complexity, risk and cost, with
each row's acceptance criterion; that ranking and its details stay in git history. This version gives every row its
actual outcome, the lane that did it and the evidence, adds the rows the later waves created, and restates the
owner's decisions as they now stand. Nothing here is merged into `main`.

Outcome words: **built** (code and tests exist; no benchmark figure of its own), **built and measured** (a benchmark
or evidence file gives a figure), **dropped** (not done, with the reason), **open** (not done yet, still wanted).

## The first screen

- 51 of the 54 first-version rows are built (L4 and L5 for the console only); 35 of them are built and measured. Not
  done: the answer path's use of the planner (L3), durable jobs (L6), optional engines on the system's own bytes (L9),
  and Pocket's view and upload (the Pocket half of L4 and L5). The withheld looks (L8) were taken once each: three are not supported (unknown, hostile, cross).
- **Wave O-3** (with the fourth security check and lane FX7, `b67377c`): the spent cases of unknown, hostile and cross opened and fixed by class (ADR-081); the relater's three
  new comparisons built three times, broken three times (24 of 27, 30 of 56, 31 of 63 new pairs wrong) and withdrawn;
  every relater verdict display-only; the relater not supported; the look at a third unseen set (unknown and hostile
  only) ruled before it. Then the fifth security check closed "Not yet" (lane FX7's chain-walk bound false for
  searches that find nothing; 42 of 228 questioned count answers wrong, shown only); lane FX8 fixed both, **at the
  cost of development cross 60 of 72** (was 70). The console lane fixed six defects of the "Made and kept" view.
  The sixth check closed "may proceed", and the look was taken once at `3427801`: **hostile not supported (2 of 72
  answered instead of refused)**; unknown supported on unseen cases (207 of 207; the rule's part C); cross not looked at.
- Measured rows are measured on synthetic files and simulated people. The planner (C1) was measured and does **not**
  beat the references on held-out by the rule written before the run.
- Every owner decision of the first version is still open except one the main session ruled under the owner's
  standing grayscale rule (the heat map's colours).

## Every row of the first version

| ID | Change | Outcome | Lane, commit | Evidence |
|---|---|---|---|---|
| K1 | the contract: types, errors, `Limits`, registry, spec envelope | built | K, `c7d5aea` / `3d85260` | ADR-072 |
| K2 | `detect`: signatures first | built and measured | K | `omnimind_k.json` (125 files, 99 formats, 0 wrong); unknown family 51/51, 49/49 |
| K3 | the capability-discovery answer and the gap hook | built and measured | K, A | unknown family: 0 wrong; `artifact_gaps` |
| K4 | text, JSON, compressed-stream readers; safety helpers; `nsf inspect` | built and measured | K | intake family |
| B1a | tables: CSV/TSV, JSON records, NDJSON, XLSX, ODS | built and measured | B1, `fb4aa61` / `617e604` | intake family (tables); `omnimind_b1.json` |
| B1b | documents: Markdown, HTML, DOCX, ODT, PPTX/ODP, EPUB, RTF, PDF (optional `pypdf`) | built and measured | B1 | intake family (documents); LibreOffice-made files tried by the integration lane |
| B1c | trees, Python through `ast`, other languages' surface, manifests, notebooks | built and measured | B1 | intake family (code, notebooks, trees) |
| B1d | archives, members in memory; 7z/RAR identified only | built and measured | B1, int (whole-archive refusal) | compound and hostile families |
| B1e | SQLite: schema, counts, a bounded sample | built and measured | B1, F1 (stored columns only) | `test_f1_bounds.py`; security review H1 fixed |
| B2a | lossless rasters to pixels; SVG to shapes | built and measured | B2, `a48bdf0` | intake family (images); `omnimind_b2.json` |
| B2b | images not decoded: header facts | built and measured | B2 | honest family 52/55 (0 wrong) |
| B2c | WAV, AIFF, AU; MIDI; sound measurements | built and measured | B2 | intake family (sound) |
| B2d | compressed audio and video containers: header and structure | built and measured | B2 | honest family |
| B2e | meshes | built and measured | B2 | intake family (meshes) |
| B2f | maps | built and measured | B2 | intake family (geography) |
| B2g | arrays with the header checked first | built and measured | B2 | intake family; hostile (terabyte header refused); the dtype is not kept (7 "cannot") |
| C1 | the form planner | built and measured; **does not beat the references on held-out** | C, frozen `4388f4d` | [CREATIVE_INTELLIGENCE_ASSESSMENT.md](CREATIVE_INTELLIGENCE_ASSESSMENT.md) |
| C2 | `forms.alternatives` | built | C; used by P (`--alternatives`) | lane C and P tests; usefulness not measured |
| C3 | `forms.foresee` | built and measured | C; compared with outcomes by P and int2 | seconds 5-560 times too high (`omnimind_int2.json`); bytes 8 of 10 within a factor of two (`omnimind_p.json`) |
| G1a | charts | built and measured | G1, `7c02595` (G1b follow-up) | made family; `omnimind_g1.json` |
| G1b | timeline, diagrams, flow, HTML table | built and measured | G1 | made and transform families |
| G1c | documents with figures | built and measured | G1 | transform family (document to outline) |
| G1d | data files | built and measured | G1 | made family (CSV) |
| G1e | animated SVG | built | G1 | lane G1's tests |
| G1f | independent checks and bounded repair | built and measured | G1; F3 (histogram check) | 350 fresh seeds: reader and check agree (review M); since F4 (`6c2ed98`) the check reports `visible_to_a_person` (`test_f4_visible.py`, 50 tests) |
| G2a | sound | built and measured | G2, `9b31760` | made family (tone, sonified series); `omnimind_g2.json` |
| G2b | solids and surfaces | built and measured | G2; P adds `solid.mesh` | made and transform families |
| G2c | PNG and APNG | built and measured | G2 | made family (APNG) |
| G2d | explorable models, step-throughs, solid viewer | built | G2 | `tests/e2e/test_g2_explorable_e2e.py` 8 of 8 |
| G2e | checks for WAV, meshes, PNG, explorable | built and measured | G2 | 66 of 66 wrong artifacts caught (lane G2) |
| A1 | the artifact store and schema 20 | built and measured | A, `e2e940f` | `omnimind_a.json` (add about 31 ms; root scan about 11 s for 10,000 artifacts) |
| A2 | forget and restore for artifacts | built | A; F1 (matcher); F4 (the hold, `499a298`) | `test_artifact_forget.py`, `test_f4_forget_hold.py`; security review M2 and M-new-1 fixed |
| Z1 | benchmark: intake, honest, unknown, compound, hostile; baseline | built and measured | Z, `320f068` | `omnimind_baseline.json` |
| Z2 | benchmark: made and transform with independent readers | built and measured | Z; F2 (visibility rule, re-pin) | `OMNIMIND_BENCHMARK.md` |
| ZF1 | benchmark: forms with four references | built and measured | ZF, `542dfd9`; second reader | `omnimind_baseline_forms.json`, `omnimind_forms_second_reader.json` |
| ZF2 | benchmark: cross | built and measured | ZF | as above |
| ZF3 | benchmark: learn (simulated people) | built and measured | ZF | as above |
| S1-S7 | the audit's defects: gateway parts, npz, bounded reads, imagined forget, voice engines, carried settings and launch sites, web setting audit | built (each with a test that failed before) | S, `5445ea0` | ADR-070; `omnimind_s.json` |
| L1 | the production pipeline | built and measured | P, `b87d90f`; F1, F3 | made 14/14, transform 8/8 development; ADR-076 |
| L2 | cross-modal binding over artifact links | built and measured, narrowed to measurement against statement; **since Wave O-3 its verdicts are shown only, never stored as links; not supported** | R, `e0e056a`; F3; FX3, FX5 (withdrawal `4f66291`) | cross 72/72 development (70/72 after Wave O-3), 66/6/0 held-out; not supported on either withheld split; ADR-077, ADR-081 |
| L3 | the answer path asks the planner (`output_forms`) | **open** | none | not built; an owner decision, and the planner's held-out verdict would need a new examination |
| L4 | showing artifacts in the console and Pocket | built for the console; **open** for Pocket | U, `841c3a0` | ADR-079; e2e 11 of 11 in the lane's file |
| L5 | an upload route in the console and Pocket | built for the console (off in a bare individual, on after `nsf setup`: ADR-083); **open** for Pocket | U | `test_console_artifacts.py` |
| L6 | durable production jobs | **open** | none | a production runs in the owner's command |
| L7 | learning form choices from outcomes | built and measured, off in a bare individual; `nsf setup` sets "record" (ADR-083), never "apply" | L, `2d19a76`; int2 wiring `adae698` | learn held-out 0.710 / 0.656 against 0.450 / 0.454, SIMULATED; ADR-078 |
| L8 | the withheld split and one look per mechanism | built and measured: **looks taken once each on `55f89be`** | ZW, `df5c820`; F2 (driver pins); docs-2 (the rule); the main session (pins, looks) | supported: intake, honest, compound, made, transform; VOID by the rule: forms, learn (two controls not run); **not supported: unknown, hostile, cross** (`omnimind_looks/summary.json`) |
| L9 | optional engines (ffmpeg, Chromium) on the system's own bytes | **open** | none | an owner decision |

## Rows the later waves added

| change | outcome | lane, commit | evidence |
|---|---|---|---|
| wiring every lane into one registry; real-file reality check | built and measured | int, `c1f5f2f` | development 509/15/0/0 then (later 512/12/0/0) |
| `main` with Cognitive Genesis Wave 4 merged into `omnimind` | built | main, `1a00f50` | 7,726 passed, 0 failed |
| the pipeline records outcomes and plans through the learner (when on), relates its sources, carries units; SVGs scale to 360 px | built and measured | int2, `505b55b` | 11 productions byte-identical with learning off; [REGRESSION_REPORT.md](REGRESSION_REPORT.md) |
| decoding in a limited child process (the guard) | built and measured | F1, `5faab9a` | security review second pass: held against every probe; F4 (`c9b98bd`): `add` decodes once, in the child (5,000-file zip 5.81 to 2.97 s, crafted PNG 13.19 to 6.86 s; `omnimind_f4.json`); N-new-4 refused |
| the product decides outcomes; one outcome table; exit codes | built | F1 `d8bbfd0`, F3 `bdfebab` | `test_the_drivers_only_translate`; review M B4 fixed |
| the benchmark reads only what a person would see; drivers pinned for looks | built | F2, `4a6986e` | `READERS_SHA256`; pins file (null until the main session pins) |
| `--partial`, stated reductions, the SIMULATION record gated, CSV memory, unpack bound, approval by distribution and version | built and measured | F3, `a0c7491` | lane F3's table (30 MP PNG make 1,338 to 338 MiB) |
| the forget hold; the product check's visibility rules; the reader's two blind spots (re-pinned `df21e658...` to `fb51f10c...`); the driver's last decisions (`outcome.member_path`, `FORMS_UNMAPPED`); `add` decoding once; a reader loaded only in the parent refused; console verdict reuse and one decode at a time; the console helpers' import cycle; the MIGRATIONS copy step | built | F4, `1aa7eb6` | lane F4's report; development unchanged (512 / 12 / 0 / 0; forms, cross, learn identical) |
| the make summary after a partial read (N3), `--partial` on a large archive drawn as its folders (N4), `make` and `remake` exit codes through `outcome.of_production` (N2), plain words with no rule names or raw timings, `--why` naming the form made instead, `nsf form plan -r` (L3), the `artifact_max_bytes` help (N-new-2) | built | F5, `bf3dac6` | `tests/artifacts/test_f5_plain.py`; development unchanged (512 / 12 / 0 / 0; forms, cross, learn identical) |

| Wave O-3: identification by class (a binary signature at the start of text yields to the structure test; Python by parse; Markdown by headings; a ZIP after unclaimed leading bytes) | built and measured (development evidence only) | FX3, `c993873` | opened unknown 158 / 8 / 5 to 170 / 1 / 0 of 171 (`omnimind_fx3.json`); the 1 is the driver's single-level descent, left |
| Wave O-3: refusal by class (document nesting 256; the artifacts-only AI-address screen; PDF chain loops and unfollowable chains, `self_reference`, `xref_unreadable`; duplicate names; local and central names; UTF-8 flag; WAV zero divisors), reworked after two reviews and the PDF class after a third | built and measured (development evidence only) | FX3 `5e9667d`; FX4 `048ea3a`; FX5 `7f9824b`, `946793e`; FX7 `ee1933a` (the chain walk's cost bounded after the fourth check measured 40 s for a 1.1 MB file) | opened hostile 51 / 62 to 62 / 62; 63 well-formed PDFs keep their outcomes, 6 of the fourth check's 12 damaged-but-repairable PDFs refused `xref_unreadable` (kept); the slowest of 19 floods at 64 MiB 0.722 s after FX7 (`omnimind_fx7.json`), but the fifth check's floods of searches that find nothing 13 to 18 s at 1 MiB (26.7 s through the product) until FX8; the slowest of 34 floods at 64 MiB 0.996 s after FX8 (`omnimind_fx8.json`); 163 well-formed or ordinary PDFs unchanged by FX8; a loop only an unused `startxref` reaches may be read (3 files); the screen best effort, 5 of 12 fresh lines; costs in ADR-081 |
| Wave O-3: three new relater comparisons (archive members, drawn links, sound cue times) | **dropped** (withdrawn by the owner's decision: three constructions broken by fresh reviewers, 24 of 27, 30 of 56, 31 of 63 new pairs wrong) | FX3 `37d7e10`, FX4 `e7412ad`, FX5 `4eb7ba8`; withdrawn `8faa632` | `omnimind_fx5.json`; those questions now "cannot" |
| Wave O-3: between an archive, drawing or sound and a document, a count decides only a question that asks a count (the fourth check: older counts had answered 11 of its withdrawn-kind pairs, 9 wrongly, shown only) | built and measured (development evidence only) | FX7, `3f1a648` | `tests/artifacts/test_fx7_counts.py`; relater figures unchanged (development cross 70 of 72); question-less count answers keep "they agree" with the line "only counts were compared ..."; the fifth check: 42 of 228 questioned answers still wrong (shown only, none new) |
| Wave O-3: the PDF chain walk charges every search found or not and walks each section once over all starts; a linear page count; a count answers only a question that asks nothing but the count, against a document, tree or table; a compressed tar counts its members | built and measured (development evidence only) | FX8, `78ff110`, `6764728`, `ac2f4f9` (merged `324f41e`) | `tests/artifacts/test_fx8_pdf_cost.py` (work and wall time), `test_fx8_counts.py`; `omnimind_fx8.json`: 34 floods, slowest 0.996 s at 64 MiB; the 228 calls 0 wrong; **cost: development cross 60 of 72** (was 70), opened cross 64 / 34 / 0 of 98 and 38 / 40 / 0 of 78; not tuned back |
| Wave O-3: the console's "Made and kept" view says what is true (a refused upload's reason, a relation read from its source, a workbook, technical detail in words, the example request); four stale browser tests updated; README screenshots | built | the screenshot lane `fdb1d73`; the console lane `a1403fe` (merged `c89af29`) | `tests/console/test_console_artifacts.py`, `tests/e2e/test_console_artifacts_e2e.py`; browser suite 234 passed, 2 failed that pass alone, 1 skipped; left: the relater's first-person wording, no console page for relating two given files |
| Wave O-3: every relater verdict display-only; the owner's removal step for earlier verdict links (`scripts/omnimind_fx3/links_decided_by.py --by members\|links\|times\|any [--remove]`, a dry run by default, a removal writes no history entry) | built | FX4 `b191f5a`, `38cfe0d`; FX5 `8faa632` | `tests/artifacts/test_fx4_link_rollback.py`, `test_fx5_links.py`, `test_fx5_withdrawn.py` |
| Wave O-3: a third withheld split (unknown 207 tasks, hostile 72, cross 112) and `final` refusing the spent splits | built and measured: the look taken once at `3427801`: **hostile not supported** (70 of 72; 2 answered: `checksum_damage`, `inject_new_carriers`), **unknown supported on unseen cases** (207 of 207) | ZW3, `156edef` (machinery check); the look `0735eb8` | ledger lines 61 to 70 (references only) and 71 to 76 (controls twice, then the look); `omnimind_looks3/summary.json`; the rule and result in `OMNIMIND_BENCHMARK.md` |

## The owner's decisions, as they now stand

| decision | state | what it allows, and what it costs |
|---|---|---|
| **Merging OMNIMIND into `main`, a push, a pull request and a CI run** | open: the owner decides after the third look ("Decide after the look"), which is now taken (2026-11-28, `3427801`: hostile not supported, unknown supported on unseen cases); `omnimind` is pushed as far as `06a6b30` and carried by the draft pull request #9, unmerged (written earlier: "the main session will ask after the withheld looks") | the commands become part of the product; schemas 20 and 21 are forward-only (an upgraded file cannot be opened by an older build; the way back is the owner's own copy taken before the upgrade). Wave 4 is already in `main` (`b5c8e2a`) and merged into `omnimind`. The code reviewer asks for one CI run of the check job before merging (the added test time fits only if CI is no more than about 2.2 times slower than this host) |
| **Optional packages** (Pillow, soundfile, pyarrow, PyYAML) | open | JPEG, WebP, MP3, FLAC, Parquet, full YAML; supply-chain exposure, new attack surface |
| **A model that sees or hears** | open | what a picture shows or a sound holds; binding by meaning; memory (the answer model takes about 44 GiB), a provenance and licence review, and the gateway's screen extended first |
| **External decoders on untrusted media in a sandbox** (ffmpeg, ImageMagick, vips, Tesseract, LibreOffice are on the host) | open | compressed images, audio, video frames, OCR, legacy office files; each program parses hostile input |
| **ffmpeg and Chromium on the system's own bytes** | open | video from frames it drew; PDFs of its own documents; the systemd units' `MemoryDenyWriteExecute=yes` would need a drop-in |
| **Anything automatic** (the answer path's use of the planner, turning `form_learning` to `record` or `apply`) | open; all off (amended by ADR-083: `nsf setup` is the owner setting `record`; `apply` stays the owner's own command) | answers in a planned form; learning from real reactions; the extractive answer stays the evidence of record |
| **The console view and upload** | the view is **on by default** (`console_artifacts`); upload **off** in a bare individual (`console_artifact_upload`), **on after `nsf setup`** (amended by ADR-083); Pocket not covered | the owner may turn the view off with one command; turning upload on accepts files from the console |
| **Open the spent cases and fix** (2026-11-27, "Open spent cases, fix (Recommended)") | decided; done (Wave O-3) | the first two withheld sets of unknown, hostile and cross became development cases (`SPENT.md`); a third unseen set written first |
| **Read with a note** (2026-11-27, "Read with a note (Recommended)") | decided; in force | a file pointing outside itself or carrying a macro or script is read with a plain note, never refused for that alone; nothing fetched or run |
| **Withdraw the relater's new comparisons** (2026-11-27, "Withdraw them") | decided; done (`4f66291`) | those questions are "cannot"; every relater verdict shown, never stored, until a relater passes an examination; the relater not supported |
| **Lane FX8's relater cost** (development cross 60 of 72, was 70) | accepted by the main session (2026-11-28), not by the owner: reported to the owner as theirs to revisit | an honest "cannot" over a wrong shown answer: a sound against a table asked "one tone per row" is no longer answered; reversible by reverting `6764728` (which also brings back the fifth check's 42 wrong shown answers) |
| **Merging after the third look** (2026-11-27, "Decide after the look") | decided: the owner decides after the look; the look is taken (2026-11-28), and the owner's decision is open; pull request #9 stays unmerged until then | the look is for unknown and hostile only; no outcome merges anything by itself |
| **The graph heat map's colours** | ruled by the main session under the owner's standing grayscale rule: now a gray ramp (lane U) | the owner may still overrule |
