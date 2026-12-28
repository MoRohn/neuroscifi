# Public document assistance evaluation, 24 December 2026

**24 of 33 tasks completed in full.** Two returned partial evidence, one found no requested text and six encountered access or retrieval blocks. This is a development comparison. The tasks were used while refining the implementation, so they cannot establish the 90% held-out target. The shipping Qwen3 30B model was unavailable. The Mac lacked an active endpoint and sufficient free disk space for the model. No planner comparison was run.

[Sanitized traces](outcomes.json) record individual checks, durations and available usage. [The capability matrix](../../AUTONOMOUS_ASSISTANCE.md) describes the exact permissions and limitations.

## Counts and timings

The release and working tree used the same Mac and network at different times. The release source was archived from `18d20321`. Both used disposable databases. Neither used a personal browser profile, a personal instance or a physical paired device. Failures and early stops contribute to timings when timed. Columns give nearest-rank median and p95 in seconds.

| Task class | Full outcomes, release → candidate | Release elapsed (n) | Candidate elapsed (n) | Candidate first evidence (n) |
| --- | --- | --- | --- | --- |
| Known public PDF, 15 unrelated sites | 0 → 8 | 4.026 / 32.147 (13) | 1.647 / 15.692 (15) | 1.638 / 15.679 (8) |
| Public CSV → signed recipient | 0 → 6 | 0.147 / 0.310 (4) | 1.270 / 1.355 (6) | 1.147 / 1.202 (6) |
| Controlled web → signed recipient | 0 → 6 | 0.796 / 0.876 (6) | 0.840 / 0.907 (6) | Unmeasured |
| Paired Pocket requests | 0 → 4 | 0.650 / 1.072 (6) | 0.673 / 0.888 (6) | Unmeasured |

The two controlled rows measure test duration including setup. In their traces `verified` means the independent assertion passed, including expected partial responses. The two Pocket partials are excluded from full outcomes. First evidence is the task's timestamp after checking the document, before file transfer. It does not measure speech or screen latency. Four baseline requests stopped before timing was recorded. Early baseline errors are not a speed advantage. No new simple-lookup latency measurement was made.

## What the probes established

- **PDF.** The known URL, expected first-page phrase, page marker and a citation were present for cases 1, 3–6, 12, 13 and 15. These checks do not establish the completeness of all page matches or blind discovery. Case 2 was encrypted. Cases 7 and 8 returned HTTP 403, cases 9 and 10 returned HTTP 404, and 14 timed out. Case 11 did not expose the literal requested text. All seven returned partial status. Nine baseline tasks reported completion without satisfying this witness. Zero candidate completions lacked it. The baseline made 91 requests. The candidate made 29 and read 6,214,229 bytes. Odd cases removed academic providers. Even cases removed Brave and OpenWebSearch. Direct links need no search, so this does not prove provider failover.
- **CSV.** The console submission handler received an ordinary request. An independent retrieval and CSV parser checked each cell, the header and the source against the sole file in the recipient directory. Matching row counts were 50, 1, 53, 54, 52 and 76, totaling 286. All six used the intended enrolled recipient, one signed operation each, no wrong target and no observed false completion. The product made 12 requests and read 18,961 bytes, excluding oracle traffic. The release refused two and failed four without a model. Both sides simulated sandbox availability for the isolated mesh. This exercised signed delivery and real temporary files, without a physical desktop.
- **Controlled transfers.** Filtered, slow, chunked, relabelled, follow-up and lost-result variants checked actual bytes and mode. A dropped result produced one request. Additional controls covered alias mismatch, offline and revoked destinations, symlinks, collisions, negation, lookup-only mode, changed data and injected instructions. Separate simulated viewer checks included interrupted focus, a different file, a revoked grant, missing live-session permission and no receiver opt-in. These controls do not increase the denominator.
- **Pocket.** Four simulated requests for revised, slow, relabelled and duplicated listings returned the expected date, second-page text and source to a second authorized client. Another family could not retrieve the result. Tilden lacked revision evidence. Cove could read the answer but the phone could not authorize the requested save. No device requests were issued. Neither partial was treated as full success. No physical Pocket, Omarchy or real viewer claim follows.
- **Limits.** The live scored tasks used direct URLs and zero Chromium sessions. The dynamic control tests used a local test server. No intervention was made within a scored run. Retry counts and avoidable interventions across development runs were not instrumented. There were no observed unauthorized effects in the checked directories, request logs or form endpoints. The number of genuinely feasible requests and missed answerable tasks remains unknown. The 33 tasks exclude the additional live demonstration and the investigative probes below.

## Raleigh and research regression checks

On the release, “Find the latest public meeting packet for Raleigh City Council…” became a quick lookup and completed using two unrelated encyclopedia results. With the follow-up, the public read reached the [city meetings page](https://raleighnc.gov/government/services/city-council-meetings) and its [meeting portal](https://pub-raleighnc.escribemeetings.com/?MeetingviewId=3). The portal had no verified packet link in the accessible listing. A repeat received HTTP 403 from the city. The local search daemon was unavailable. The meeting, revision, relevant items, pages, save, visible viewer and phone delivery remain unverified. There was no write or fallback to a different computer.

Three identical runs of the offline research benchmark returned 12/12 top answers, 222/222 supporting citations, 8/8 freshness checks and perfect contradiction precision and recall. Direct live OpenAlex returned HTTP 429 on a repeat. The other five structured probes passed. A previous Europe PMC fallback worked. Brave was untested without credentials. Both the clean public 1.1.5 install and the 1.1.4 upgrade reported web and Pocket research enabled. The Mac example-file readiness check refused to run without its memory guard.

The focused suite passed 456 tests. The broad Mac run, started while editing, reported 5,504 passes, 128 skips, 343 failures and 36 setup errors. Five delivery failures from a stale in-process CSV module cleared on a fresh run. All remaining 338 failure and 36 error IDs reproduced against the full release archive on this Mac. Linux sandbox dependencies are unavailable here. A disposable Linux container also refused Bubblewrap namespace creation. The broad run remains red.

## Reproduce

Use the project test environment with the web and browser dependencies installed. Run from the candidate checkout. The two baseline fixture commands intentionally return nonzero against the old code. The probes use public network access. Keep raw logs private.

```sh
w=$(mktemp -d)
mkdir "$w/base"
git archive 18d20321 | tar -xf - -C "$w/base"
export PYTHONPATH="$w/base/src"
python scripts/assistance/live.py > "$w/baseline.jsonl"
python scripts/assistance/workflows.py > "$w/flow-before"
python -m pytest tests/test_pocket_research.py -k packet --junitxml="$w/pocket-base.xml"
python -m pytest tests/nervous/mesh/test_document_delivery.py -k 'filtered or slow or chunked or renamed or dropped or follow' --junitxml="$w/desk-base.xml"

export PYTHONPATH="$PWD/src"
python scripts/assistance/live.py > "$w/proofpdf"
python scripts/assistance/workflows.py > "$w/confirmedflow"
python -m pytest -q tests/webcortex/test_assistance.py tests/voice/test_commands_bridge.py tests/nervous/mesh/test_document_delivery.py tests/test_pocket_research.py tests/webcortex/test_browser.py tests/webcortex/test_extract.py tests/webcortex/test_safety.py --junitxml="$w/final3.xml"
python scripts/assistance/score.py "$w" > "$w/outcomes.json"
python -c 'from neuroscifi.webcortex.bench import main; raise SystemExit(main())' --out "$w/rebench.json"
python scripts/assistance/workflows.py --demo "$w/result.csv"
shasum -a 256 "$w/result.csv"
```

## Additional live demonstration

“Find the CSV at https://datahub.io/core/country-list where Code = NZ and save it in my work folder on laptop.”

The console task followed the public catalog's CSV link and validated the redirect. It verified the data after 3.771 seconds and finished in 3.982 seconds. An independent read found exactly the header and one row, `New Zealand,NZ`, on the enrolled temporary laptop recipient. One signed operation, two pages and five network requests were recorded. The [trace](demo.jsonl) and [exact file copied from the disposable recipient](document-2f8c1e43d1607a3cc766.csv) preserve the result. SHA-256 was `2f8c1e43d1607a3cc766eda74d625b41d43bcf108110ef5fcfc9a3a3f2e29481`.
