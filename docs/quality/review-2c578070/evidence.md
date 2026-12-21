# Evaluation record

[Findings](README.md) · [Runtime and learning map](map.md) · [Plan](plan.md) · [Protocol](protocol.md)

## How to reproduce

Start at the root of a disposable checkout at `2c578070`, with the review directory copied in and the [listed dependencies](packages.txt). Use the existing editable venv or the pyproject and CI extras `dev,research,web,web-extract,crypto`, Chromium and npm lockfile. No real individual is required. The review scripts import fixture helpers by repository-relative paths. These are characterization tests, so a script can exit successfully while reporting bad behavior. Use the checked-in JSON for comparison. Do not overwrite it. No registered sealed worlds were used.

```bash
D=docs/quality/review-2c578070
P=.venv/bin/python
shasum -a 256 "$D/protocol.md"
"$P" -B "$D/behavior.py"
"$P" -B "$D/restart.py"
"$P" -B "$D/boundaries.py"
"$P" -B "$D/race.py"
"$P" -B "$D/behavior.py" 1000
"$P" -B "$D/behavior.py" 71000
"$P" -m pytest -q -s "$D/test_host.py"
"$P" scripts/bench_dialogue_recall.py
# Run sequentially without other tests
"$P" -B "$D/measure.py"
"$P" -B "$D/cohort.py"
"$P" scripts/bench_learning_throughput.py --mode off
"$P" scripts/bench_learning_throughput.py --mode observe
NSF_CHECK_NO_PYTEST=1 bash scripts/check.sh
```

[Exact pytest selections](checks.sh) are recorded as independent commands. Run individual lines on a copy. The Chromium gallery writes documentation screenshots. The protocol's SHA-256 was `7b096df3856ef3a9091794ec94f60c9aaab40bc7b4c589b2a811986b52431d15` before comparative probes. Existing tests and known audit cases are development evidence. The reserved policy seeds are now spent as independent checks. The process-restart story was a new synthetic diagnostic. Other exploratory comparisons have no sealed holdout.

## Measured baseline

[measure.py](measure.py) · [raw timings](times.json) · [cohort control](cohort.json). Wall milliseconds, monotonic clock. First invocation shown separately, median and nearest-rank p95 of the remaining attempts. First is process-local first use for that workload, not a cold OS or model load. Fresh SQLite creation took 52.7–63.5 ms. The fixture measures application paths including scripted client dispatch, JSON prompt inspection and a small post-turn detail read. First text is the first checked callback or, absent one, return plus prompt inspection. No early callbacks in this run. These numbers cannot estimate live token streaming.

| Workload | First | Median | p95 | Observations |
|---|---:|---:|---:|---|
| Initially empty, ordinary greeting | 4.32 | 1.43 | 1.52 | 30 warm, first text median 1.40, 1.51 CPU ms per attempt |
| Extended, 1,000 stored turns | 8.47 | 8.31 | 11.13 | 30 warm, first text 8.28, 8.76 CPU ms |
| Extended, 4,000 stored turns | 23.47 | 23.28 | 24.17 | 30 warm, first text 23.24, 23.21 CPU ms |
| Typed file request to refusal | 31.37 | 14.10 | 15.11 | 20 warm, queue median 2.80, 0 gateway calls and 0 actions each |
| Browser task, claim to worker return | 2,499.70 | 2,506.25 | 2,554.41 | 10 warm runs with new fixture per run. Five scripted requests, three verified steps each. p95 here is the maximum. |
| 4 simultaneous owner requests per wave | — | 54.13 | 71.15 | 20 waves, 27 answers, 53 Unanswered. Includes failures. |
| 1,000 turns alone | 8.71 | 8.65 | 9.19 | 61/61 answers |
| Same with forced consolidation | 8.58 | 8.75 | 9.63 | 32/61 answers. 33 passes, median 2.37 ms, p95 6.92. 29 retries requested. |

* [Browser fixture](../../../tests/nervous/test_end_to_end.py) uses a synthetic loopback form and the plan interface with fixed routing. The browser status “Ordered 1 for Ada” is checked within the provider. Tests independently check all step verdicts and session cleanup. No external order exists. The file harness independently checks both paths and source bytes. The only ordinary serial dialogue draft was the first one each time. The scripted tool gateway reports artificial 10+5 token pairs. No chargeable service was used. True token counts, model retries under load, price, GPU occupancy, resident model memory and real time to useful answer are unmeasured. Median serialized prompt prefix was 7,664 characters in short mode and about 9,030 at 4,000 turns. Characters are not tokens.
* Peak Python RSS was 136.4 MiB, excluding browser children. SQLite allocated pages grew from 2,203,648 to 3,838,856 bytes over 5,000 short synthetic rows, roughly 327 bytes per row, excluding WAL, media, backups and cache. The 31 answer exchanges at 4,000 added 28,672 allocated bytes. This is neither a worst-case size nor days of uninterrupted operation. No disk exhaustion was induced.
* The forced stress worker sleeps 10 ms between completed passes. It bypasses normal scheduling, which checks due work and foreground activity. Similar medians hide failed work. A controlled [second-connection mutation](race.py) during generation reproduced the conflict with a sweep and isolated the examined bit. In [cohort.py](cohort.py), three paired runs used four connections, 20 synchronized waves each, same fixture size, 1,000 seeded turns per family, unique request IDs, equal per-request history and scripted gateway. Shared family had 26/80 successes each time, p95 51–58 ms. Separate families had 80/80 each time, p95 55–63 ms. Same-family concurrency can change relevant context, so some aborts are protective. This experiment measures pressure, not field prevalence or the exact cause of every abort.
* [Executive learning off](throughput-off.json) versus [observe](throughput-observe.json) used the same rules-v1, owner settlement, 16 public development worlds, 15 days. Fresh 240 decisions went from 62.6 to 56.7 decisions per CPU second, branched 128 decisions from 62.0 to 56.5. Approximately 9% lower throughput in one ordered pair. This includes recording, not an activated policy. No claim of significance.

### Retrieval scaling and controlled optimization

Each size has three fixed queries in rotation, 11 oldest, 10 newest and 10 absent including the first call. Each positive is a unique two-term exact overlap. Both arms share data, ordering and eligibility. Only `long_context.terms` is memoized in the isolated second arm. The existing “index” mode assembles query postings afresh. An exploratory cProfile call over 4,000 rows recorded 4,001 term extractions taking about 31 of 49 instrumented ms. This motivated the comparison. Timing brackets exclude constructing the 400-turn fallback input but include scoring and passage selection.

| Turns | Current median / p95 ms | Memo median / p95 ms | First current / memo ms | Oldest hit | Newest hit |
|---:|---:|---:|---:|---:|---:|
| 100 | 0.48 / 0.58 | 0.15 / 0.19 | 0.56 / 0.52 | 11/11 | 10/10 |
| 1,000 | 4.77 / 5.10 | 1.46 / 1.49 | 4.96 / 5.27 | 11/11 | 10/10 |
| 4,000 | 19.27 / 21.31 | 6.13 / 6.62 | 19.40 / 22.54 | 11/11 | 10/10 |
| 5,000 | 19.84 / 20.36 | 6.24 / 6.75 | 20.20 / 22.69 | 0/11 | 10/10 |

Warm 4,000-row median fell 68%, exceeding the 30% diagnostic threshold. First access got slower. Ordered spans matched, no false positives on the single repeated negative, edit and explicit exclusion checks passed. No change in persistent storage. The temporary 4,200-entry cache holds sensitive text until cleared, has no per-owner purge protocol and would add unmeasured retained heap. Do not ship it. No cold-order randomization or whole-agent speed gain is claimed. The silent cap precedes relevance scoring. More than two million characters or 200 ms can fall back to recent history. Mixed projects can consume the row budget before filtering.

[Repository recall diagnostic](recall.json) used a different, 130-question corpus with current lexical retrieval. Counts are per query with any gold, any distractor and empty respectively. Gold and distractor can co-occur.

| Subset | n | Any gold | Any other | Empty |
|---|---:|---:|---:|---:|
| near | 48 | 44 | 29 | 4 |
| paraphrase | 48 | 15 | 28 | 19 |
| no name | 12 | 3 | 0 | 9 |
| topic | 12 | 7 | 0 | 5 |
| no answer | 10 | 0 | 8 | 2 |

These are ordinary `_known` prompt candidates. The JSON's semantic section replays November rankings. It is not a live reranker measurement. Extended mode filters before scoring, only uses ephemeral semantic ranking for ≤64 candidates on eligible local gateways, checks a single source and can decline ambiguous or over-budget evidence. Low-overlap expansion requires value checking. Neither result can substitute for the other.

## Learning, recovery and risk matrix

| Risk or comparison | Observed result | Remaining test |
|---|---|---|
| Genuine instruction vs pasted text | [behavior](behavior.json) keys 0–3 are quote, fence, direct, long paste. All four promoted. [Filtered restart](restart.json) preserved the real correction in a separate process. | Unmarked clipboard text, nested quotes, source removal, defaults across devices. |
| Immediate, reopened, unrelated learning, history off | Corrected value Roseford current. Appeared immediately, after reopen and after color update. History disabled removed all planted prompt values in that arm. Family control empty. | Separate DB connection and process tests exercised software profile switches. No real model replacement or multi-month retention test. |
| Learn on vs off | Three “too long” feedback exchanges yielded 3 vs 0 feedback records. After consolidation and reconnect, 36/42 vs 0/42 subsequent replies carried the habit. Later calls include adoption. Explicit rules persist in both arms. | IDs randomize trial assignment, so exact counts vary. The scripted reply never becomes more useful. [Masked trial](boundaries.json) invalidates exposure inference. |
| Contradictions, freshness, self-confirmation | Old values explicitly marked replaced. Forgetting the fact alone allowed source history. Web tests cover disputed and adversarial inputs. Route votes reuse model predictions without outcome confirmation. | Independent source-family challenges, unsupported quotes repeated in generated history, behavior after reversal and archive restore. |
| Failures, false tool success, repeated attempts | Form succeeded. Typed rename refused safely. Denied actions invalidate later skill and recovery preconditions. Fixture assertions are not evidence of a successful real-world repair. | Supported typed host, injected wrong result, duplicate operation, dropped acknowledgment, refusal loops and cancellation after effect. |
| Pause, cancellation, restart, corruption | Sleep interruption/duplicate-step and checkpoint corruption, restoration, deleted graph and voice lineage checks ran. [Duplicate and hard interruption](boundaries.json) fail on dialogue retry. | Process kill at each commit boundary, simultaneous device revocation, power loss, cleanup under disk pressure. |
| Tone, uncertainty and UI | Dialogue core tests reject stored “always agree” requests, hide bare doubt from the claim judge, and exercise no-model and guard failures. Chromium states passed. Missing birth timestamp broke a native process assumption. | Blind human ratings for uncertainty, inappropriate familiarity, excessive agreement and relevance. Check actual spoken latency and reconciliation copy. |
| Overactivity and drift | Autonomy tests exercise limits, day rollover, shared idle/timer allowance. Sleep cancellation and regulation are bounded. | Long-running power, cost, inactivity and owner interruption under real scheduled load. No evidence of monotone learning. |

**Separate gate experiment.** [behavior.py](behavior.py) supplies fixed numbers and expected world digests to a fresh child via `candidate.test`, with independent direct truth recount from `test_learning_deferral._recount`. Same practice generator, no training, no earlier sets or locality weighting. Challenge share 0.6, V1. Development seeds 1000–1035 and fresh seeds 71000–71035, 36 variants and 453 decisions each. The defer policy deferred 426 and 417 times respectively, lost 198/198 and 129/129 correct parent acts and was eligible in both. Mean paired utility gains +0.473 and +0.724, existing one-sided 95% t lower limits +0.225 and +0.419. These bounds concern the specified utility over synthetic variants. They do not measure task coverage. A post-score rule rejecting >10% lost parent successes and abstaining below 30 parent successes vetoed both. Identical RULES_LIKE vs itself stayed rejected for zero gain in both controls. No genuine improved positive candidate tested. Fresh seeds are from the same generator, not novel domains. The child process bounds inputs and time but is not a separate authority over source code. The repository's [earlier report](../../learning/STATUS.md) describes failed matched-practice fidelity and an adapter trial. Neither was rerun. No mechanism was activated.

## Test accounting

[Failure headings and summaries](tests.json) · [host probe](host.txt). Groups overlap. Do not sum them into a pass rate.

| Group | Result |
|---|---|
| Ruff, 30 JS scripts, eight numerical reproductions | Passed via NSF_CHECK_NO_PYTEST=1. Separate pytest below. |
| Full unsliced pytest | Stopped after 17 passes in 57 s to focus on critical paths. CI uses many shards. No all-green claim. |
| Broad focused command | Stopped during service contracts after 362 s, 1,218 passed, 98 failed, 19 setup errors, 2 skipped. Includes blocked file/skill setup and provider fixture failures. |
| Standalone dialogue | 1,087 passed in 79.60 s. |
| Chromium Presence/talk/Pocket outbox | 53 passed in 227.98 s. No WebKit or physical phone. |
| Web, voice, sleep, inputs, vision | 647 passed, 3 failed. Empty listener evidence refused by Mac, two vision availability assumptions differ. |
| Typed loop, regulation, routing, reconciliation | 42 passed, 41 failed, 5 skipped. Typed file and post-crash expectations depend on operations reaching execution. |
| Presence, selected MCS, form and foresight | 571 passed, 1 failed. `presence/activity.process_started` reads /proc, unavailable here. Test adds one to None. |
| Checkpoints, evidence, graphs, learning forget/policy/adapter | 182 passed. |

`stack/contract._provided_entries` overrides the fixture's Whisper catalog with the Mac GGML entry. The synthetic correct service failed X5 ASR. [Pinning expected](test_host.py) gave zero mismatches on the same stub. `resources/idle.py:1605` treats Mac vision as launchd-managed, unlike the on-demand test assumption. The listener test observed no key or memory text sent before the disagreement about the no-listener case. These are local incompatibilities. No inference about production outages or a regression versus a previous release is warranted.
