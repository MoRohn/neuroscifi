# NeuroSciFi long-context memory and inference plan

**Decision for 1.1.0 · 17 December 2026**
Keep the individual’s database authoritative. Fix the loss of relevant material between retrieval and the prompt first. Test native prefix reuse next. Reserve learned KV representations for a separate NVIDIA experiment with frequently reused, stable public documents.

This review covers source `818c9d40` and release pin `73bd11a2`. The [implementation and measurements](LONG_CONTEXT_EVALUATION.md) follow that baseline. Automatic use covers text chat and paired Pocket on the standard DGX Spark profile and the native 30B llama.cpp Metal profile (**Beta for Mac Studio**). Other configurations and the wider trial remain opt-in. No memory migration, training job or new network destination is enabled.

## What the review found

Consider a person asking about an old project using different words. An embedding model may put the correct fact first. The dialogue path can then discard it for sharing too few words with the request. Compressing the final prompt cannot recover that fact.

### Fresh local retrieval baseline

The current lexical search on this Mac returned the expected fact first on 13 of 48 paraphrases. I confirmed that figure separately with the repository’s `scripts/bench_memory.py`. Over the same 48 questions the diagnostic inserted 48 independent fictional facts into a temporary individual and ran the current query and dialogue paths. Lexical search found the expected fact within its first two on 24/48. The dialogue path retained it on 15/48. Eight of ten unanswerable questions still supplied unrelated context to dialogue. The core install needs an abstention test even when no embedding service runs.

### Replaying the knowledge filter

The [saved semantic run](../quality/evidence/accel_after_memory_semantic.json) from 23 November has rankings for 130 [fictional queries](../../src/neuroscifi/webcortex/bench/memory_paraphrase.json). The [diagnostic](../../scripts/bench_dialogue_recall.py) supplies those rankings to the actual `dialogue.turn._known` filter, assuming current, accepted, uncontested owner records. It also tries a single candidate from the recorded cross-encoder above several score thresholds.

**The table below uses the historical semantic ranking only.** Each count represents queries retaining at least one expected fact. The last row counts errors, where returning anything is undesirable.

| Query group | Queries | First two ranked | Passed to dialogue | Experimental first result, score ≥ 0.25 |
| --- | ---: | ---: | ---: | ---: |
| Similar wording | 48 | 48 | 44 | 48 |
| Paraphrased | 48 | 48 | 29 | 47 |
| Subject unnamed | 12 | 11 | 2 | 8 |
| Topic only | 12 | 12 | 7 | 12 |
| Unanswerable, any unrelated result | 10 | 3 | 3 | 1 |

Returning the first two unconditionally would also admit unrelated facts on **43 of 48** paraphrases. Current dialogue includes an unrelated fact on 26, sometimes alongside the correct one. The experimental rule includes one. On the original held-out paraphrase split it keeps the expected fact on 24/24 versus 16/24, but the original held-out unanswerable split still has **one false inclusion in five**. That is too little evidence for adoption. A topic can need multiple facts. A top-one rule cannot provide completeness.

These are candidate counts with a recorded ranking, independent of the current model server. They do not measure routing, actual answer quality or end-to-end recall. This analysis inspected both splits. Use a new blind evaluation for decisions. Scores depend on the reranker and its version. The 0.25 example illustrates a trade-off. The [full output](../quality/evidence/dialogue_recall_replay.json) includes 0.50, 0.75 and 0.90 as well.

### Probing conversation history

The same diagnostic creates 1,024 fictional, neutral prior exchanges for one owner in a temporary individual and an unrelated Pocket-family exchange. It exercises the actual store, topic scorer, background formatter and forgetting path. The window sizes and simple selection conditions mirror a new thread. This isolates one recall path. Personal facts, active-thread messages, recent activity and answer generation are outside this probe.

| Probe | Observed result | Engineering implication |
| --- | --- | --- |
| Eight exact cues planted at depths 1, 8, 100, 399, 400, 401, 512 and 1,024 | The 400-turn window yielded 5/8. A diagnostic scan of 1,024 yielded 8/8. | Index eligible retained turns. Keep the number supplied to the model bounded. |
| Answer after character 300 | Both searches found the turn. Both excerpts lost the answer. | Select passages around a match, including negation and correction context. |
| “automobile paint” against “vehicle colour” | Neither search found it. | Compare semantic retrieval on consented local fixtures. A larger scan alone misses paraphrases. |
| Forget newest exchange, then search again | The target disappeared. No foreign or assistant marker surfaced in the excerpt probes. | Apply equivalent tests to derived indexes and caches, including restart and restore. |

Reproduce from the project root in the development environment with the project installed. The diagnostic does not read a personal database, call a model or need a GPU.

```sh
python scripts/bench_memory.py --label local-lexical --out /tmp/neuro-lexical.json
python scripts/bench_dialogue_recall.py > /tmp/neuro-recall.json
diff -u docs/quality/evidence/dialogue_recall_replay.json /tmp/neuro-recall.json
python -m pytest -q tests/dialogue/test_recall_diagnostics.py tests/dialogue/test_storage.py tests/dialogue/test_core.py
```

### Current architecture and limits

| Layer | Current behavior | Preserve or improve |
| --- | --- | --- |
| Dialogue | [Turn selection](../../src/neuroscifi/dialogue/turn.py) uses eight recent turns, searches 400 for up to three related exchanges, and requires two shared tokens for up to two accepted owner facts. [Matching](../../src/neuroscifi/dialogue/route.py) uses an ASCII-oriented token pattern. | Keep question, risk and sensitive-situation exclusions. Test multilingual text, names, code symbols, paraphrases and negation. |
| Personal continuity | [Facts](../../src/neuroscifi/dialogue/facts.py) separates current and corrected values. [Recent activity](../../src/neuroscifi/dialogue/lately.py) covers three days with project and person checks. [Storage](../../src/neuroscifi/dialogue/store.py) separates owner and Pocket families, with default text retention of 180 days. | Keep expiry, permission changes, source IDs, doubt and corrections enforceable at read time. Never treat an assistant reply as evidence about a person. |
| Research | [Knowledge](../../src/neuroscifi/webcortex/knowledge.py) combines lexical search with [optional embeddings and reranking](../../src/neuroscifi/webcortex/semantic.py). The [answer check](../../src/neuroscifi/webcortex/memory_gate.py) and [evidence guard](../../src/neuroscifi/webcortex/reasoning.py) serve different purposes. | Preserve accepted status, freshness, dispute handling, scope and citations. Ranking alone cannot approve knowledge or authorize actions. |
| Prompt | [Composer](../../src/neuroscifi/dialogue/compose.py) clips old statements at 300 characters and recent messages at 2,000 per side. The [gateway](../../src/neuroscifi/inference/gateway.py) estimates text at 3.5 characters per token plus overhead, with a [24,000-token default](../../src/neuroscifi/inference/config.py) including output. | Reserve output, tools and safety context first. Use the actual provider tokenizer and rendered template when available. Keep a conservative estimate and overflow refusal. |
| NVIDIA/Linux | [vLLM settings](../../deploy/vllm/vllm.env) specify Qwen3-30B-A3B-Instruct-2507 FP8, 32,768 tokens per request, 13 GiB KV pool and at most eight sequences. | A sequence cap does not promise eight full windows. Measure [queue, prefill, decode and KV occupancy](../../src/neuroscifi/resources/monitor.py) and [cached tokens](../../src/neuroscifi/inference/ledger.py) by workload. |
| Mac | [Native configuration](../../src/neuroscifi/stack/native_model.py) supports llama.cpp and separately selected vLLM-Metal. The [llama.cpp launcher](../../deploy/macos/model/llama_cpp_launch.py) uses separate slots, disables the extra RAM prompt cache with `-cram 0`, and allows a CPU fallback. | With the [Q8_0 recipe](../../src/neuroscifi/stack/catalog.json) at 98,304 KV bytes/token, a 32,768-token slot costs 3 GiB. The default planner fits four full slots in 13 GiB. This is capacity arithmetic. Verify actual memory, swap and thermal pressure on each supported configuration. |
| iOS/iPadOS | [Pocket](../../mobile/README.md) reaches a paired host and can keep offline field episodes. The [native metrics helper](../../mobile/native/ios/PocketMetrics.swift) is separate. | Do inference and retrieval on the host. Keep offline field behavior. Send scoped answer text and source references, never host KV tensors, complete histories or index files. |

[Historical Spark measurements](PERFORMANCE.md) report first-token medians of 604 ms for a fresh evidence prompt and 250 ms for a repeat. The 8k and 24k probes measured 1.53 s and 6.87 s. [Three planted facts at each length](COGNITIVE_GAP_ANALYSIS.md) establish a narrow baseline. They cannot establish multi-session quality or predict current Mac or iPhone performance. Repeat on the release build.

## Research decisions

| Technology | What it changes | Decision |
| --- | --- | --- |
| [Hazy Research Cartridges](https://arxiv.org/html/2506.06266v3) and [code](https://github.com/HazyResearch/cartridges) | Synthetic self-study and per-corpus distillation produce learned K/V states. The paper reports 38.6× less memory and 26.4× throughput on its benchmarks. Its Llama-8B example took roughly 30 minutes on eight H100s. It also demonstrates independently trained document composition. | Test only when repeated queries can repay build and refresh costs. Treat 250× as unverified for this workload. No routine personal-memory training in Sleep. |
| [Tokasaurus](https://github.com/ScalingIntelligence/tokasaurus) and [single-GPU reproduction](https://github.com/shreyansh26/cartridges) | The reference uses Tokasaurus for synthesis and serving and provides a PyTorch generation path. The reproduction reduces experimental setup. | Separate Linux lab. Verify ARM64 wheels, GPU support, Qwen3 MoE layout, precision and serving interface first. Disable remote logging and use public inputs. |
| [KVPacket](https://github.com/ChuangtaoChen-TUM/KVPacket) | Learned boundary tokens and rotary position adjustment combine precomputed document caches. Reusing document computations still incurs storage, transfer and attention costs. | Test after ordinary caching for repeated combinations of independent documents. Compare document order, conflicting versions, cross-document questions and total occupied bytes. |
| [Baseten Still](https://labs.baseten.co/articles/still-amortized-kv-cache-compaction-in-a-single-forward-pass) and [independent reproduction](https://github.com/shreyansh26/STILL-Towards-Infinite-Context-Windows) | A compactor trained for a frozen model processes new caches in a forward pass. The [earlier study](https://labs.baseten.co/articles/towards-infinite-context-windows-neural-kv-cache-compaction) and reproduction include small-model tasks. | Consider for frequently changing corpora if identical-model weights and serving support exist. Test dates, negations, identifiers and citations under compression. |
| [NVIDIA KVPress](https://github.com/NVIDIA/kvpress) and [Cold Compress](https://github.com/AnswerDotAI/cold-compress) | Transformers and GPT-Fast research tools for comparing cache retention and eviction. | First lossy comparisons in an isolated Python harness. Compare against an uncompressed run of the *same* engine, then evaluate integration cost against production vLLM. |

The [vLLM prefix cache](https://docs.vllm.ai/en/stable/features/automatic_prefix_caching/) reduces repeated prefill work. It does not shorten decoding. [llama.cpp server options](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md) vary by version. Verify the pinned binary before changing settings. An OpenAI-compatible chat endpoint alone establishes no raw KV interchange format. Treat Linux FP8, Mac Q8_0 and each backend revision as distinct until demonstrated compatible.

## Execution sequence

Estimates below are engineering days for one developer, excluding hardware queues, labeling and training. These are the original release criteria. See the [evaluation record](LONG_CONTEXT_EVALUATION.md) for completed work and gates that remain open.

| Step | Scope and implementation | Deliverable and decision |
| --- | --- | --- |
| 0 · Complete | Reproduce the selection gap with the diagnostic above. | Retain the recorded output and tests. Treat the model rankings as historical evidence. |
| 1 · Baseline, 2–3 days | Extend [bench_memory](../../scripts/bench_memory.py) and [bench_inference](../../scripts/bench_inference.py) with fresh synthetic multi-session fixtures. Run current code at the gateway and at the endpoint separately. Collect anonymized counts by rejection reason, prefill, first-token time, output rate and peak memory. | Separate retrieval misses, admission misses, clipping and unsupported generation. Freeze the scoring manifest and holdout before choosing thresholds. Keep raw prompts, facts and family identifiers out of telemetry. |
| 2 · Dialogue selection, 3–5 days | Extract the existing filter from `turn._known` without changing behavior. Compare lexical, semantic top-one, score/margin abstention and a bounded application of `memory_gate.confirm` for ambiguous candidates. Check eligible IDs before ranking and again before composing. Use the existing path on unsupported providers or model failures. | First production candidate behind an independent default-off evaluation switch. No change to factual ownership, web-only evidence rules or auto-acceptance. Reject any candidate that increases unrelated inclusions, including on ambiguous questions. |
| 3 · Long history, 4–6 days | Prototype scoped, bounded lexical indexing over eligible retained user turns. Start in memory. Compare passage windows around matches with first-300 clipping. Include surrounding qualifier, correction and date. Compare optional local embeddings only after a privacy review. Keep user-only recall and sensitive exclusions. | Return versioned IDs and spans. Hydrate from current records every time. Keep the short-window path available when an index is unavailable. Do not raise the retention period. No new persistent copies until deletion, expiry and restore tests pass. |
| 4 · Prompt budget, 3–5 days | In `dialogue.compose` and `webcortex.reasoning.messages`, assign sections explicit priorities and record token estimates. Deduplicate by source/version. Keep safety, user request, corrections, citations and output reserve. Remove low-ranked duplicates and old examples first. Preserve complete tool-call pairs. | Verify rendered token counts on both providers. Run long code, Unicode, voice and tool cases. Check that a context overflow fails clearly without silent evidence loss or network fallback. |
| 5 · Exact reuse, 3–5 days | Profile stable prompt prefixes on vLLM. Keep dynamic user data and grants outside shared prefixes. Test Mac llama.cpp with its current settings first, then bounded RAM reuse in an isolated build. Profile vLLM-Metal separately. | Enable per provider only if user-visible latency improves within the memory limit. A missing cached-token field remains unknown. Restore the current launcher flags to roll back. |
| 6 · Optional research, 5–10 days to establish feasibility | Start on Linux with a public versioned manual or fixed source snapshot. Compare uncompressed retrieval, native prefix hits, KVPress, KVPacket and at most one learned approach selected by reuse. Test direct recomputation and composed contexts against identical evidence. | Stop before training if no viable backend, insufficient capacity or negative payback. No new dependency in the standard installer. Mac and Pocket must remain fully functional with the shared retrieval path alone. |

**First change to ship if validated.** Make the selection step aware of how the candidates were ranked. A candidate from a cross-encoder can qualify for a relevance check even with low lexical overlap. Require the exact current source before admitting it. An unknown score, expired budget, missing model, uncertainty or disagreement must never turn a previously rejected candidate into a fact. Keep an explicit fallback for lexical-only and embedding-only installs. Establish the latency cost separately for voice.

### Evaluation and release gates

1. **Workloads.** Use [LongMemEval’s five abilities](https://arxiv.org/abs/2410.10813) plus a new project-specific blind set covering corrections, same-name people, unrelated properties, no-answer cases, expiry, revoked grants, malicious document instructions, two projects, two Pocket families and offline reconnect. Place evidence at the beginning, middle and end following [Lost in the Middle](https://arxiv.org/abs/2307.03172). Include direct facts and multi-document joins. Run cold and warm, one and four users, with and without voice or Sleep activity. Keep the gateway within its actual limit and label larger endpoint-only stress tests separately.
2. **Quality.** Score retrieved IDs, admitted IDs, intact source spans, citation support, final answers, freshness and appropriate abstention separately. Start with at least 100 paraphrases and 100 negatives per target language, then size the locked comparison from the pilot. Require a positive lower bound on paired recall improvement and no regression in false inclusions or unsupported answers. Use paired 95% intervals grouped by subject or session. If uncertain, keep the baseline. Reopen a new holdout after tuning.
3. **Safety.** Require zero cross-family or project leaks, forgotten or superseded facts presented as current, evidence-free approvals, and unauthorized actions in adversarial tests. Specific checks include concurrent forget during generation, restart, restore of a pre-deletion backup, policy change, interruption during rebuild and switching models. Never use model-generated QA as evidence.
4. **Cost.** Report p50/p95 time to first token, end-to-end latency, peak resident KV and total host memory, cache reads/writes, concurrency, energy and rebuild time. For a cache optimization, target at least 20% lower warm p95 first-token latency or 25% lower peak KV at equivalent quality, with foreground p95 no more than 5% worse on cold/voice requests. Measure on DGX Spark, a real supported Mac with each intended backend, and paired iPhone/iPad over local Wi-Fi. Collect phone render and network time separately. Block default enablement on an untested provider.
5. **Economic gate.** In one unit such as GPU-seconds, break-even queries per version equal `ceil((build + refresh + validation) / (baseline per query − candidate per query))`. Include data synthesis, training, loading and evidence verification. Compare to the best warm baseline and actual reuse before invalidation. If the denominator is zero or negative, stop. Report disk and RAM separately.
6. **Revocation and rollback.** Key every derived artifact by host identity, scoped audience, project, content digest, source versions, permission generation, expiry, model and tokenizer revisions, template, adapter, positional encoding, quantization, runtime and format. Recheck before reading and delivering. A stale or missing key disables reuse immediately. Purge affected derived data on deletion and restore, including any worker holding a copy. If the engine cannot isolate or evict private data, restrict its reuse experiment to public fixtures. Disable the feature, clear artifacts and revert to live retrieval without rewriting the database.
7. **Sleep boundary.** An optional future maintenance step may expire or validate indexes within its existing window, admission rules and resource limits. It must yield to foreground work. Keep corpus training, synthetic personal conversations, model downloads, uploads and new permissions outside normal Sleep. Morning reports may summarize counts and skipped work without copying private text.
