# Evaluating long context in 1.1.0

The [execution plan](LONG_CONTEXT_PLAN.md) separates retrieving the right passage from deciding whether a statement answers a question. The first improved on synthetic data. The second still needs production hardware and model evidence. **Keep the trial off by default.** The [aggregate results](../quality/evidence/long_context_mac_smoke.json) include the unsuccessful tests.

## Running the candidate

Set `NSF_LONG_CONTEXT=1` in the host process serving an isolated test installation, then restart that process. The console, voice and Pocket use the host's planner. The inference gateway must resolve to loopback. Unset the variable and restart to restore the existing planner. The trial installs no models or packages, changes no launcher flags and creates no durable index. Existing messages remain subject to the same expiry, forgetting and restore rules. Sleep retains its normal schedule and permissions.

* Dialogue ranks eligible knowledge after checking project, time, current status, contradictions and freshness. Private trial rankings use request-local vectors and at most 64 statements. Larger collections use scoped lexical ranking. A lexical miss can propose one statement when the installed Qwen3 embedding and reranking pair gives a score of at least 0.25 with at least 0.10 separation. The retrieval floor bounds a missing runner-up. These are experimental values. Only the named Qwen3 30B FP8 or Q8_0 chat configurations can run the additional 1.5 second confirmation. Voice skips it. An uncertain result cannot add a fact. No decision promotes stored knowledge or authorizes an action.
* The passage search examines up to 4,096 retained turns, two million characters and a 200 ms indexing allowance, falling back to the scoped short window. It keeps query-term postings and at most three distinct excerpts. A long excerpt must contain a complete matching sentence. Adjacent sentences are included when they fit. The limit is 300 characters. Older untagged turns are available only outside projects. The trial records a project digest on new conversation replies to support later filtering. Cross-session search excludes assistant text, questions, pending exchanges, sensitive moments and turns with replaced or doubtful facts.
* IDs, offsets and content digests are short-lived. Dialogue checks live sources before sending, before redrafts and in the transaction that saves the answer. Pocket rechecks the pairing. Trial replies wait for these checks before display. A concurrent change can require a retry. This may cost responsiveness, especially for spoken replies.
* The local prompt estimate uses UTF-8 bytes and allowances for the template, tools, schema and reply. It is conservative for the tested model. The server's own prompt-token usage remains the measurement. Conversation drops examples, recent-day summaries, lower-ranked excerpts, older message pairs and supplemental knowledge in that order. Research removes identical source versions and drops optional working memory before protected sections. It preserves claims, citations, unresolved work, constraints and contradictions. Overflow of required material stops the call. The normal evidence and citation guards still apply.

## Reproduction

Run from the repository root in the project environment. Each memory run creates a temporary individual. The [manifest](../../scripts/context_manifest.json) fixes independent subject names for two English sets of 100 paraphrases and 100 negatives, plus user passages at three depths. The templates are shared, so the split is a regression check and cannot establish generalization to new question types. Intervals resample paired subjects 2,000 times. Retire the holdout before further tuning.

```sh
python scripts/bench_memory.py --context-suite pilot --out lexical.json
python -m pytest -q tests/dialogue/test_long_context.py
```

For the model comparison, use the server's actual model name and local key files. The example uses the Linux service names. On a Mac, supply the configured local alias. Run on the serving computer. The prompts are synthetic. Keep shared-cache experiments on isolated servers with public fixtures only.

```sh
export NSF_LONG_CONTEXT=1
python scripts/bench_memory.py --context-suite pilot --generate \
  --embed-url http://127.0.0.1:18441/v1 --rerank-url http://127.0.0.1:18442/v1 \
  --key-file "$MEMORY_KEY_FILE" --llm-url "$CHAT_URL" --llm-model "$CHAT_MODEL" \
  --llm-key-file "$CHAT_KEY_FILE" --out selection.json
python scripts/bench_inference.py --context-suite --url "$CHAT_URL" --model "$CHAT_MODEL" \
  --key-file "$CHAT_KEY_FILE" --runs 20 --records 42 --context-limit 4096 \
  --server-pid "$SERVER_PID" --label baseline --out baseline.json
python scripts/context_decision.py baseline.json candidate.json --costs costs.json
```

Repeat the inference command for each isolated server configuration and change the label and output name. Use the same records, seed, model, limit and number of trials. The script checks the prompt and answer digest, measures endpoint and gateway separately, and leaves unavailable counters unknown. Fresh means new records on a running server. It does not measure process startup. The costs file takes numeric GPU-seconds for `build`, `refresh`, `validation`, `baseline` and `candidate`. The last two are per query against the best warm baseline. Supply an integer `reuse` count per version. A missing cost, nonpositive savings or failed quality check stops the comparison. No script changes provider defaults.

## Measured results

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

## Open gates

The trial has no production qualification on DGX Spark vLLM, the 30B Mac server, vLLM-Metal or paired physical iOS devices. Measure foreground latency under voice and Sleep contention, resident KV, energy, actual reuse, and final-answer quality on each target. The [full gate list](LONG_CONTEXT_PLAN.md#evaluation-and-release-gates) remains in force. No new private cache can be enabled without isolation, eviction and revocation evidence. Optional KVPress, KVPacket and learned compression work stops before training until a viable NVIDIA backend and positive payback are demonstrated. Do not use generated answers as evidence.
