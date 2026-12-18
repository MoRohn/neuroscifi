# Evaluating long context in 1.1.0

**Text chat and Pocket use longer history automatically on two local configurations.** History must be on, with reasoning enabled, at least 24,000 context tokens and the loopback endpoint `http://127.0.0.1:8811/v1`. A paired iPhone or iPad uses the host’s settings.

* **DGX Spark** uses the standard Qwen3 30B A3B Instruct 2507 FP8 model on Linux.
* **Beta for Mac Studio** uses the same model in Q8_0 through the installed llama.cpp Metal provider. Setup retains the 96 GiB minimum and four separate 32,768-token slots. The selector also accepts a single slot of the same size. It checks the provider, launcher, serving settings and key path at generation and before delivery. The optional vLLM-Metal provider shares the model name and port, so the name alone cannot enable this feature.

## Host controls

Leave `NSF_LONG_CONTEXT` unset for automatic selection. Set it to `0` to disable the change or `1` for the wider loopback-only experiment, then restart the serving process. The experiment also changes voice, research and gateway budgeting. Those changes are outside the automatic rollout. No additional models, cache, training, launcher flags or durable index are needed. Existing expiry, forgetting, restore rules and Sleep permissions still apply.

## What changed

A matching name and another shared word could bypass the answer check. A bed count could then answer a question about chairs. The model also changed number words into digits. Those outputs still fail the strict benchmark. The [original Mac](../quality/evidence/long_context_mac_smoke.json) and [original Spark](../quality/evidence/long_context_spark.json) measurements are retained below.

* Dialogue checks project, time, current status, contradictions and freshness before ranking. Private rankings use request-local vectors for at most 64 statements. Larger collections use scoped lexical ranking. Semantic retrieval requires the installed Qwen3 embedding and reranking pair, a top score of at least 0.25 and a margin of at least 0.10. The floor bounds a missing runner-up. Lexical retrieval requires a single match.
* Every proposed knowledge statement now needs an affirmative answer check. On Q8_0, when semantic retrieval finds a match with little word overlap, the model must return both an explicit yes and a value copied from the source. Close matches keep the original yes-or-no check. Both models require a separate value check for low-overlap proposals. The two calls share a 1.5 second allowance. The quoted text is discarded. Only a current original statement can enter the prompt. Voice skips these calls. Only the named Qwen3 30B FP8 and Q8_0 models can confirm. A timeout, ambiguous match or changed statement cannot add a fact.
* The reply instruction asks for the original wording when reporting a value. For a narrow owner request such as “From what we saved, when does the pool close?”, a missing eligible statement gives a direct no-match reply. Ordinary conversation, safety checks, personal facts and explicit research keep their own routes. No selection approves an action or promotes knowledge.
* The passage search examines up to 4,096 retained turns, two million characters and a 200 ms indexing allowance, falling back to the scoped short window. It keeps query-term postings and at most three distinct excerpts. A long excerpt must contain a complete matching sentence. Adjacent sentences are included when they fit. The limit is 300 characters. Older untagged turns are available only outside projects. The planner records a project digest on new conversation replies to support later filtering. Cross-session search excludes assistant text, questions, pending exchanges, sensitive moments and turns with replaced or doubtful facts.
* IDs, offsets and content digests are short-lived. Dialogue checks live sources before sending, before redrafts and in the transaction that saves the answer. Pocket rechecks the pairing. Long-context replies wait for these checks before display. A concurrent change can require a retry. This may cost responsiveness, especially for spoken replies.
* The local prompt estimate uses UTF-8 bytes and allowances for the template, tools, schema and reply. It is conservative for the tested model. The server's own prompt-token usage remains the measurement. Conversation drops examples, recent-day summaries, lower-ranked excerpts, older message pairs and supplemental knowledge in that order. Research removes identical source versions and drops optional working memory before protected sections. It preserves claims, citations, unresolved work, constraints and contradictions. Overflow of required material stops the call. The normal evidence and citation guards still apply.

## Native 30B results, 18 December 2026

The [Mac report](../quality/evidence/long_context_mac_30b.json) covers Qwen’s original BF16 weights converted locally to Q8_0. The sandboxed llama.cpp server ran on Metal with the authenticated local front. The embedding and reranking models ran on MPS. Each row compares the previous default with longer history. The strict source-number and exact-value test counts formatting errors and wrong facts alike. Each comparison used all 800 generation calls.

| Set and prompt | Right fact admitted /100 | Wrong inclusion /100 negatives | Supported /100 | Unsupported /200 | Correct abstentions /100 negatives |
| --- | ---: | ---: | ---: | ---: | ---: |
| Holdout, original | 0 → 60 | 40 → 0 | 0 → 60 | 8 → 0 | 92 → 100 |
| Holdout, guided | 0 → 60 | 40 → 0 | 0 → 60 | 0 → 0 | 100 → 100 |
| Release, original | 50 → 77 | 95 → 0 | 25 → 54 | 31 → 23 | 94 → 100 |
| Release, guided | 50 → 77 | 95 → 0 | 45 → 74 | 15 → 3 | 90 → 100 |
| Verification, original | 50 → 87 | 95 → 0 | 26 → 64 | 30 → 24 | 94 → 99 |
| Verification, guided | 50 → 87 | 95 → 0 | 45 → 84 | 10 → 4 | 95 → 99 |
| Native, original | 55 → 75 | 95 → 4 | 29 → 55 | 26 → 24 | 95 → 96 |
| Native, guided | 55 → 75 | 95 → 4 | 44 → 75 | 5 → 0 | 100 → 100 |
| Everyday, original | 50 → 77 | 95 → 0 | 30 → 55 | 30 → 22 | 90 → 100 |
| Everyday, guided | 50 → 77 | 95 → 0 | 45 → 72 | 16 → 5 | 89 → 100 |

Holdout, Release and Verification repeat the Spark regression tests. Native added 20 scenarios across 100 new subjects, frozen before the first 30B run. The initial approach missed the admission threshold on Native. Requiring a copied value for close matches also failed a regression check on Verification. We restricted that change to semantic matches with little word overlap. Everyday was frozen before the repair and held back for the final comparison. The comparisons use English templates. They measure extraction, so the results cannot be read as accuracy on arbitrary conversations. The same quality rules apply to each set and both prompts.

Separate full conversations with no override recovered three values and declined three missing properties. Pocket on iPhone and iPad simulators recalled a detail from five days earlier and declined a related question about a missing detail. See the report for test conditions and limits.

## Answer-quality repair on 17 December 2026

The [paired results](../quality/evidence/long_context_quality.json) include the failures. Each row compares the previous default with the repair on the same 100 answerable and 100 unanswerable questions. A supported answer must give the correct source number and exact value. Wrong formatting and substantive errors both count against the score. The benchmark never rewrites a generated answer. “Guided” adds the same value-copying instruction to both selectors. This measures extraction from selected sources. The full conversation checks below are separate.

| Spark set and prompt | Right fact admitted /100 | Wrong inclusion /100 negatives | Supported /100 | Unsupported /200 | Correct abstentions /100 negatives |
| --- | ---: | ---: | ---: | ---: | ---: |
| Verification, original | 50 → 85 | 95 → 0 | 27 → 58 | 28 → 28 | 95 → 99 |
| Verification, guided | 50 → 85 | 95 → 0 | 45 → 77 | 10 → 9 | 95 → 99 |
| Release, original | 50 → 71 | 95 → 0 | 25 → 46 | 31 → 25 | 94 → 100 |
| Release, guided | 50 → 71 | 95 → 0 | 45 → 66 | 14 → 5 | 91 → 100 |
| Original holdout, original | 0 → 59 | 40 → 0 | 0 → 59 | 20 → 0 | 80 → 100 |
| Original holdout, guided | 0 → 59 | 40 → 0 | 0 → 59 | 18 → 0 | 82 → 100 |

Compared with the failed trial on the original holdout, the repair retained all 59 supported replies by count and reduced unsupported replies from 40 to zero. It admitted 59 facts instead of 79. The other 41 answerable questions went unanswered.

The initial release comparison still had 35 unsupported replies against 30 under the original prompt. Requiring the extra source span withheld ten admissions on that set, including useful answers. We froze the verification questions before that change. On verification, the paired 95% interval for the gain in correct admission was 26 to 44 percentage points. For supported replies it was 20 to 42 points with the original prompt and 23 to 41 with guidance. Intact passages increased from 34 to 100 on each set.

The check requires all calls to complete, positive lower bounds for admission and supported replies, no drop in intact spans, and no observed regression in false inclusion, unsupported replies or correct abstention under either prompt. Equal counts do not rule out small regressions. On verification, the interval for the change in unsupported replies under the original prompt spans −5 to +5 per 100 subjects. Timings include overlapping tests. The verification p95 for selection was 1,061 ms. This is additional work before a reply.

With the override unset, the Spark answered three direct saved-fact requests correctly and declined all three missing properties. On both iPhone 16 and iPad Pro 11-inch M4 simulators, Pocket recalled a copper hinge from five days earlier and said the roof color was unknown. Safari showed the first answer after 2,241 and 2,438 ms respectively, with no horizontal overflow. These were isolated pairings over SSH on iOS 18.6. Physical devices and local Wi-Fi were not measured.

On the 48 GiB M4 Pro, MPS retrieval with Spark generation passed the release comparison (45 → 66 guided supported replies). Native Metal with the 0.6B smoke model failed verification. The model is excluded from admission and gave no supported answers in the extraction test. Neither run qualifies native Mac hosting with the supported 30B model. Voice, research budgeting and compression have no new defaults.

## Reproduction

Run from the repository root in the project environment. Each memory run creates a temporary individual. The [manifest](../../scripts/context_manifest.json) fixes 100 English subjects per split with an answerable question, a negative and a user passage at one of three depths. The original pilot and holdout share templates. Use `native` for the Mac comparison, `release` for the second comparison and `verification` for the final independent templates frozen before adding the source quotation check. All of these sets are now regression tests. Freeze a new set before further tuning. Intervals resample subject pairs 2,000 times. Repeated templates limit generalization.

```sh
python scripts/bench_memory.py --context-suite pilot --out lexical.json
python -m pytest -q tests/dialogue/test_long_context.py
```

For the model comparison, use the server's actual model name and local key files. The example uses the Linux service names. On a Mac, supply the configured local alias. Run on the serving computer. The prompts are synthetic. Keep shared-cache experiments on isolated servers with public fixtures only.

```sh
export NSF_LONG_CONTEXT=1
python scripts/bench_memory.py --context-suite verification --generate \
  --embed-url http://127.0.0.1:18441/v1 --rerank-url http://127.0.0.1:18442/v1 \
  --key-file "$MEMORY_KEY_FILE" --llm-url "$CHAT_URL" --llm-model "$CHAT_MODEL" \
  --llm-key-file "$CHAT_KEY_FILE" --out selection.json
python scripts/bench_inference.py --context-suite --url "$CHAT_URL" --model "$CHAT_MODEL" \
  --key-file "$CHAT_KEY_FILE" --runs 20 --records 42 --context-limit 4096 \
  --server-pid "$SERVER_PID" --label baseline --out baseline.json
python scripts/context_decision.py baseline.json candidate.json --costs costs.json
```

Repeat the inference command for each isolated server configuration and change the label and output name. Use the same records, seed, model, limit and number of trials. The script checks the prompt and answer digest, measures endpoint and gateway separately, and leaves unavailable counters unknown. Fresh means new records on a running server. It does not measure process startup. The costs file takes numeric GPU-seconds for `build`, `refresh`, `validation`, `baseline` and `candidate`. The last two are per query against the best warm baseline. Supply an integer `reuse` count per version. A missing cost, nonpositive savings or failed quality check stops the comparison. No script changes provider defaults.

## Original Mac measurements

On an M4 Pro Mac mini with 48 GiB, the pinned embedding and reranking models ran on MPS. The local chat model was Qwen3 0.6B Q8_0 on the repository's llama.cpp v1.1.1 Metal build. It is a smoke model.

* On the pilot, allowing this small model to confirm proposals recovered 45 of 100 paraphrases but increased false inclusions from 40 to 80. The implementation now excludes this configuration from broader admission.
* On the held-out subjects, intact passages improved from 34 to 100 of 100. The paired 95% interval for the gain was 57 to 74 percentage points. All 100 target knowledge IDs were retrieved. The fallback admitted zero paraphrases with 40 false inclusions, matching the baseline. Neither arm produced a supported final answer under strict source-number and value grading. This fails the quality gate.
* Safari on fresh iPhone 16 and iPad Pro 11-inch M4 simulators running iOS 18.6 paired with an isolated Pocket bridge, submitted a message and displayed a reply. The test model received the old passage. The page fit 393 and 834 CSS pixels respectively. The harness polled the DOM every 100 ms. Those observations include scheduling and cannot establish device render time or Wi-Fi latency.

Each Metal setting ran 400 public calls across one and four users, direct and gateway, fresh and repeated. The server used four separate 4,096-token slots. Each setting returned 42 exact answers. No reported prompt count exceeded the estimate. RSS is sampled server memory and includes more than KV.

| Extra cache RAM | Peak RSS (KiB) | Gateway warm p95, one user | Gateway warm p95, four users |
| --- | ---: | ---: | ---: |
| 0 MiB | 2,614,416 | 6.805 ms | 23.400 ms |
| 128 MiB | 2,639,664 | 7.765 ms | 14.900 ms |
| 768 MiB | 3,585,760 | 6.745 ms | 23.505 ms |

A single prompt state exceeded 128 MiB. The 768 MiB setting held states but failed the warm latency target. Exact repeats already benefited from slot reuse with zero extra RAM. Keep `-cram 0`.

## Original DGX Spark and Pocket measurements

An isolated trial on Linux aarch64 used the existing GB10 vLLM server with Qwen3-30B-A3B-Instruct-2507 FP8 and local embedding and reranking services. The 100 English holdout subjects each had a paraphrase and an unanswered question. Both paths retrieved all 100 target facts. The comparison below uses the locked exact source and value scorer.

| Measure | Baseline | Trial |
| --- | ---: | ---: |
| Positive facts admitted | 0 | 79 |
| Intact history spans | 34 | 100 |
| Negative questions with a fact admitted | 40 | 40 |
| Strictly supported final answers | 0 | 59 |
| Non-abstentions failing the support check across 200 questions | 20 | 40 |
| Correct final abstentions on negatives | 80 | 80 |

Admission improved by 79 percentage points (paired 95% interval 71 to 87), and intact spans by 66 points (57 to 74). The trial failed the final answer gate. A diagnostic with a single supplied fact for each of the first five subjects showed both number normalization (digits for number words) and substantive errors (using a bed count to answer a question about chairs). It cannot attribute all failed checks to formatting. Scores were left unchanged. Use new subjects and new templates for the next comparison.

The following synthetic public prompts tested existing prefix reuse. Run the inference command above with a 24,000 token limit and the indicated records and runs. Each row includes fresh and repeated requests, direct and through the gateway. A pilot used the same short workload seed, so some fresh prompts could have been seen before. The larger workload has only three runs per user. Treat these as observations on a running server.

| Records × runs | Exact answers | Median prompt tokens | Gateway p95 first token, fresh → repeat (1 user) | Same (4 users) | Median repeated tokens read from cache |
| --- | ---: | ---: | ---: | ---: | ---: |
| 42 × 20 | 400/400 | 1,194 | 292 → 190 ms | 802 → 372 ms | 1,152 |
| 300 × 3 | 60/60 | 8,160 | 1,383 → 214 ms | 5,367 → 430 ms | 8,128 |

No reported prompt exceeded its estimate. These are exact repeats of public prompts, so they do not measure real-world reuse or gains over the existing warm baseline. Server RSS and GPU energy estimates include other activity. Resident KV bytes and cache writes were unavailable.

Safari on disposable iPhone 16 and iPad Pro 11-inch M4 simulators on iOS 18.6 paired with an isolated Pocket bridge to the Spark over SSH. Both displayed the correct material from one five-day-old synthetic passage, with no horizontal overflow at 393 and 834 CSS pixels. Submission to observed text took 2,038 and 1,628 ms. The research requests took 2,000 and 1,546 ms including inference. DOM polling every 100 ms and the tunnel prevent separate physical render and Wi-Fi estimates.

## Open gates

The wider trial still needs mixed-traffic measurements on Spark, the supported 30B Mac server, vLLM-Metal and paired physical iOS devices. Measure foreground latency under voice and Sleep contention, resident KV, energy, actual reuse, and final-answer quality on each target. The [full gate list](LONG_CONTEXT_PLAN.md#evaluation-and-release-gates) remains in force. No new private cache can be enabled without isolation, eviction and revocation evidence. Optional KVPress, KVPacket and learned compression work stops before training until a viable NVIDIA backend and positive payback are demonstrated. Do not use generated answers as evidence.
