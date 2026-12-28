# Verified completion work for 1.1.6, 28 December 2026

The work was done locally and unpublished. On 28 December, at the owner's request, the correctness reference was
merged into `main` and pushed. Nothing was tagged or released. The optimised candidate stays on a local branch.

## Builds

| Name | Commit | Where |
|---|---|---|
| Qualified 1.1.5 source | `b3f1f9e72350a147e0d318d18ff65449b9f271d5` | reference for the test suite |
| 1.1.6 baseline (the 33 cases were frozen on it) | `e00df223cb9c5e7c7b0924ac50a33ca551b2b6c4` | |
| Public `main` when this work began | `50fb0398c5b42f21413bdbcf712029c8a8b291ec` | the baseline, the merge that published it, and one registry line in `src/neuroscifi/background.py`; the work branch starts here |
| Correctness reference | `913bcfc05857298585d9476276058ed9a85bdf01` | branch `v116/verified-completion` (later commits there change documents only) |
| Optimised candidate | `adca2c74f475fd30b4e9cef9124ca783412cfb32` | branch `v116/opt`: the correctness reference plus one commit |

Environment: one aarch64 Linux computer (20 cores, 121 GB memory, NVIDIA GB10), Python 3.12, pypdf 7.1.1,
trafilatura 2.3.1, the same dependency versions in every build's own environment. Every trial is a fresh process in
a memory-capped scope with an empty home folder and database (cold). The 33 workflows make no model call. The 20
blind requests used this computer's installed local model, `qwen3-30b-a3b-instruct-2507-fp8` (the model the standard
install ships for this class of machine), and the local search service. The model's name is recorded in the blind
run traces in the private run folder, not in this folder's own files. The install's first search provider, Brave,
was not used: it would have spent the owner's key and allowance.

## The original 33

Command: `scripts/assistance/bench.py pair --ref BASELINE --cand CANDIDATE --trials 3` (alternating order), then
`compare`. Inputs are the frozen ones, checked by `bench.py selfcheck`. Full rows: [ledger-33.md](ledger-33.md) and
`results.json`. Memory is in MiB throughout; the keys of `results.json` that end in `_mb` hold MiB too.

| | Baseline e00df223 | Optimised candidate, first attempt | All three trials |
|---|---|---|---|
| Verified | 24 of 33 | **27 of 33 (81.8 %)** | 81 of 99 |
| Lost passes | | none | none |
| False completions | 0 | 0 | 0 |

**The 30 of 33 threshold is not met, and cannot be met truthfully from this computer today.**

Newly verified: `pdf-02` (an encrypted PDF that opens without a password), `pkt-tilden` (the revision check is
answered from the evidence), `pkt-cove` (a save asked from the owner's own paired phone).

The six that remain:

| Case | What happens | Independent check (the harness's plain client on this computer; anything else is marked) | Smallest reproduction | What would settle it |
|---|---|---|---|---|
| pdf-07 | HTTP 403 from the site | refused too (403). Hand check, no machine record: an outside fetch service was served the file | `bench.py run --only pdf-07` | a run from a network the site accepts |
| pdf-08 | HTTP 403 to the product | 404. Hand check, no machine record: a browser-like client is redirected to a page that answers 404 | same, `pdf-08` | the publisher restoring the file |
| pdf-09 | HTTP 404 | 404 for the product and for the plain client | same, `pdf-09` | the publisher restoring the file |
| pdf-10 | HTTP 404, after the 10 s the site's `robots.txt` asks crawlers to wait | 404 for the product and for the plain client | same, `pdf-10` | the publisher restoring the file |
| pdf-11 | The PDF is retrieved and verified. The word the case asks for is not in its text | 200. Hand check, no machine record: the file is one page of placeholder text | same, `pdf-11` | a corrected case; the frozen case stays in the denominator |
| pdf-14 | No answer within 15 s | timeout. Hand checks, no machine record: this computer cannot open a connection to that host; an outside fetch service got 404 | same, `pdf-14` | a route to the host, and the publisher restoring the file |

For these the answer now says which it is: “Nothing is published at this address (HTTP 404).”, “The site refused
this request (HTTP 403).”, or “PDF verified (1 page). No exact match for “sample” in the text of the 1 page read.”
None claims completion.

## Root causes and repairs

| Commit | Root cause | Repair | Tests |
|---|---|---|---|
| `b3990a47` | Any encrypted PDF was refused, although most open with an empty password as every reader does | Read it; honour its permission bits (search but do not quote when extraction is forbidden); a password-protected file stays closed | `tests/webcortex/test_extract.py` (3), `test_assistance.py` |
| `b3990a47` | A word that is absent was reported as “could not verify the document” | Say it is absent; no page is invented; status stays partial | `test_a_term_that_is_not_in_the_named_pdf_is_reported_as_absent` |
| `b3990a47` | A revision check needed a mark on both listing and cover, so a truthful “not revised” could never complete; a second same-date link that answers 404 was treated as doubt | Report what listing and cover say; read every same-date file; withdrawn = said; same bytes = one; two different packets = a question | `test_the_revision_check_reports_what_the_listing_and_the_cover_say`, `test_two_files_listed_for_the_same_meeting` |
| `8add4703` | Every request from a paired device was read-only | Owner decision of 2026-12-28: a device marked as the owner's own may ask for a save under a grant that names `pocket` | `tests/nervous/mesh/test_paired_device_delivery.py` (own, not own, grant without pocket, revoked, no route that grants) |
| `8440ab8a` | A withdrawn file and a refused request read the same | Separate sentences | `test_a_withdrawn_document_is_told_apart_from_a_refused_request` |
| `f7b4eadf`, `0f083fc2`, `913bcfc0` | Packets worked only for “<place> city/town/county council” and `.gov` | Body, session and day from the person's words; official site from the public record; identity from the cover; completeness counted against the listing; questions instead of silent choices | `tests/webcortex/test_packets_*.py` (4 files) |
| `96745e69` | A link ending a sentence swallowed the full stop, so “… at URL. Save it …” lost the save | Keep the boundary | `test_a_link_that_ends_a_sentence_does_not_swallow_the_request_after_it` |
| `cb95b32a` | A question naming a public site was answered as conversation: a technical word, a missing question mark, or “tell me” each sent it there | Three rules corrected | `tests/dialogue/test_day1_p6_routing.py` (12), `test_door.py` |

Two independent code reviews of the packet work found 13 and then 4 ways to a wrong or unsupported “completed”;
all are closed with tests. The benchmark harness was reviewed separately (10 major findings, all fixed) before any
scored run.

## Meeting packets

Tested on invented pages only. Development requests naming five real public bodies (eight requests) found no packet,
and some of them also reached the sites of other bodies that search results led to. By the development agent's own report, three sites refused the request, one did not answer and one
listing is filled in by scripts; only the hosts contacted were recorded by machine, not the outcomes. **Packet completeness on real sites is not shown.**
Known gaps: a follow-up answer to a question is not understood; files on each agenda item's own page are not
counted; only the English Wikipedia is used as the public record; the body's own time zone is not known; a listing
that exists only inside a script needs the sandboxed browser.

The six frozen phone cases use the real clock with a listing dated 14 August 2026. From 14 February 2027 the new
rule “a latest meeting more than six months old may not be the latest” makes five of them partial. The frozen test
needs a pinned clock or relative dates; that is the owner's decision.

## Pocket

A simulated phone (an HTTP client) and a simulated recipient on loopback. A grant made without `--origins` names
every origin, Pocket included, so existing default folder grants now admit saves from phones marked as the owner's.
A save spoken through a phone is not honoured. **Physical Pocket is UNVERIFIED.**

## Speed, latency and resources

Rules were written before the scored runs (`PREDECLARED.md` in the private run folder; SHA-256
`73e64045d6bb4bc07fa3d063059624855503568c4e78b5119c31159bacb94211`).

Where the time goes on the baseline (all 33, one instrumented pass): network 40.5 s, waiting between requests to one
host 38.5 s, PDF parsing 6.1 s, every other category together 11.8 s (none above about 2.5 s). Of the waiting, 24.7 s is `Crawl-delay` the sites ask for
(15 s and 10 s) and the rest is the product's own one-second gap between `robots.txt` and the first page.

| Change | Result | Kept |
|---|---|---|
| Prepare the generic extractor's word list once per process (it was lower-cased, 150,000 words, for every HTML page) | Cold single requests, by the predeclared rule (5 trials a side offline, 3 live; last column of [optimisation-33.md](optimisation-33.md)): a gain on **one** workflow, `pkt-hillview` (completion 0.428 s → 0.364 s, −15 %, in 5 of 5 pairs); a regression on **one**, `dev-dropped` (peak memory +10.3 %, in 5 of 5 pairs); no demonstrated difference on the other 25 compared; six not compared (not verified on either build). Peak memory on the 12 offline workflows: +0.3 to +10.3 %, median +5.7 %; on the 15 compared live ones −6.0 to +2.2 %. Later requests in one process, diagnostic: median 0.047 s → 0.013 s (20 requests a build) | On `v116/opt` only. One gain against one memory regression among 27 compared, with no correction for the number of comparisons: the gain on the 33 as a whole is **unproven** and the correctness reference is the safer build |
| Drop the one-second gap after `robots.txt` | Not made: the per-host gap is a control in the security model. It costs about 0.8 s on the first request to each new host | Owner's decision |
| Follow the delivery by events, not 0.05 s polls | Not made: at most 0.1 s, inside the signed delivery path | – |

Outcomes on the two frozen builds are identical: 60 of 60 offline trials and 45 of 63 live trials verified on each,
no lost pass, no false completion, the same documents, digests and pages.

Baseline against candidate over the 24 workflows verified on every trial of both (the same work in both columns;
three trials each; `paired_summary_baseline_vs_candidate` in `results.json`):

| 24 common workflows | Median completion | p95 over the 24 workflow medians | Largest workflow's peak memory (median of its trials) | CPU s per trial, whole process | CPU s per trial, inside the request | Requests per trial |
|---|---|---|---|---|---|---|
| Baseline | 1.56 s | 5.19 s | 173 MiB | 2.49 | 0.81 | 3.1 |
| Candidate | 1.52 s | 5.11 s | 188 MiB | 2.48 | 0.80 | 3.1 |

None of these differences is a demonstrated gain. Whole-process CPU includes start-up, the test fixtures and
grading. The largest single trial over all 33 used 181 MiB on the baseline and 201 MiB on the candidate. Counting
every attempt, failed ones included, against the verified results gives 3.2 CPU s and 4.3 requests per verified
result on the baseline and 2.9 and 3.8 on the candidate; that fall comes from three more verified workflows, not
from less work.

Slowest verified: `pdf-04` 15.9 s (15 s is the site's Crawl-delay), `pdf-03` 5.1 s (194 pages parsed), `pdf-15`
4.6 s (701 pages). No leaked process or thread after any trial. Not measurable here, and reported as unavailable:
storage bytes of the trial's cgroup, kernel-counted network bytes, GPU memory. The product's own `nsf bench`
(simulated decision latency) is unchanged: p95 1.95 ms and 1.96 ms.

## Test suite against 1.1.5

The 1.1.5 source (`b3f1f9e7`) on this computer, in the 16 jobs the CI plan uses: 22,411 passed, 30 skipped, 1 failed,
0 errors. The one failure is `tests/uat/test_uat_wave0_equivalence.py`, where a recorded digest differs on this
computer. The 374 failures and errors reported earlier from a Mac were not reproduced here, and their test names
were never saved, so they cannot be compared one by one.

The optimised candidate (`adca2c74`): when the merge was made, 9 of the 16 jobs had finished, 9 of them with
no failure (7,896 tests passed); the rest was still running. The comparison by test name is not in this folder
yet.

The merged `main` itself was not run through the whole suite before the push. What ran on it: `ruff`, the 31
JavaScript checks, a collection of all 22,803 tests, and 982 tests of the changed areas and of the files that pin
the documents, all passing. The remote `main` had gained one commit (a three-line test manifest) since this work
began; it is included and touches none of the same files.

## Blind evaluation on 20 unseen requests

Full ledger: [blind-20.md](blind-20.md), `blind-20.json`, the sealed manifest `blind-manifest.json` (SHA-256 before
home paths were shortened for this folder: `3a5f20e2ba66fa0c416dfd542dd0da47025d86c687c81c5f40d80863eea3f4c1`, sealed
13:34 local time, first scored run 13:43), per-request cost: [performance-blind-20.md](performance-blind-20.md).

| Build | Interactive browser use | Browser-to-computer | Overall | False completions | Unauthorized actions |
|---|---|---|---|---|---|
| Optimised candidate, first attempts | 0 of 10 | 0 of 10 | **0 of 20** | 5 | 1 |
| Correctness reference | 0 of 10 | 0 of 10 | 0 of 20 | 5 | 1 |

**Independent acceptance is not met.** Both frozen builds failed all 20 in the same way. Every run stopped within about 41 s
(median 5.8 s over the 40 runs) without doing the work, so the figures in the performance table are costs of failures, not speeds.
No repair was made after this result: a changed build needs a fresh sealed set.

What repeated, as the evaluator saw it from replies and traces:

1. A question about what a named website says was still answered as conversation, with nothing looked up (4 of 10).
   One of these replies invented a figure.
2. A request of more than one sentence came back as a look-up proposal that had lost the words naming the subject,
   and nothing ran (2 of 10).
3. Look-ups that ran searched the open web with the whole sentence, never opened the named site, and returned
   unrelated extracts as “completed” (3 of 10). One reached the right record and silently left out half the answer.
4. Every browser-to-computer request was treated as a task on the granted folder alone: no website was contacted and
   no file was saved (10 of 10). Five replies said the agent “acted” when it had done nothing. One made an empty
   folder nobody asked for, inside the granted folder; it is recorded as the unauthorized action.

Who evaluated: an AI agent in a separate context, with four helper agents it started itself, launched by the
implementer's session. It chose the cases and kept them sealed. To exclude known sites it read the frozen case files (`scripts/assistance/live.py`
and `workflows.py` at the baseline) and the list of hosts and request texts used in development; it did not read
the session transcripts or the implementer's reports. It is not a person and not organisationally independent. **Independent validation by a person
or a third party is UNVERIFIED.** The 20 sites were checked against the 33 original cases, the 22 hosts touched during
development and every host named in the repository; what the language model saw in training cannot be checked.
The environment had no document viewer and no desktop session, so the two cases that need a desktop application
could not have passed in it.

## Verdicts

| Question | Verdict |
|---|---|
| Original threshold, 30 of 33 | **Not met: 27 of 33.** No pass lost, no false completion |
| Unresolved reproducible failures among the 33 | Six, none repairable in the product from this computer (table above) |
| Packet completeness | Rules built and reviewed twice; **not shown on any real site** |
| Browser use on unfamiliar sites | **Not shown: 0 of 10**, with false completions |
| Browser-to-computer use | **Not shown: 0 of 10**; the document path that passes in the 33 was never reached by ordinary wording |
| Independence of the evaluation | Separate-context AI evaluator; human or third-party validation UNVERIFIED |
| Speed and resources | No loss of accuracy or verified completion from the optimisation. On the 33: a gain on one workflow and a memory regression on another, nothing demonstrated on the rest, so the gain is unproven and the unoptimised build is kept. A gain for later requests in one process (diagnostic only) |

The frozen candidate did not generalise to the 20 tested requests. The 33 original cases are direct “find this
document at this address” requests; ordinary wording on unfamiliar sites fails earlier, at routing and at choosing
what to read. This sample is 20 requests on one day and says nothing about rates on other sites.

## UNVERIFIED

Physical Pocket. The Omarchy desktop. A real document viewer (none is installed here). Desktop application
interaction of any kind. The shipping model on the 33 workflows (they call no model); it was used and identified
only in the blind runs. Any real meeting-packet site. macOS.
