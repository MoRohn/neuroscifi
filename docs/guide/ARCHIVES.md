# Packed graphs, restored skills and verified archives

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

<div align="center">
<img src="../../figures/graph_recall.png" alt="Two saved graphs, the connections added or lost between them, and the graph retrieved at each scored step as the true context switches" width="88%">
</div>

```sh
python -m neuroscifi.lab.graph_compression_bench
python -m neuroscifi.lab.context_recall
nsf archive checkpoint example.sqlite example.nsfa --policy cold
nsf archive unpack example.nsfa restored.sqlite
```

- **Graph snapshots (NSG1):** `nsf graphfile pack weights.npy weights.nsg --degree 3 --bits 4` and `nsf graphfile unpack`. FP32 mode preserves float32 weights; a quantized graph cannot recover weights discarded in pruning. Select degree and precision on separate validation data before promoting a lossy snapshot.
- **Archives (NSFA v1):** independently decodable blocks, each with its codec and checksum, and a footer over the whole file. Policies: `fast` (raw, Zstandard), `cold` (+ XZ, 16-bit delta + Zstandard), `experimental` (+ the vendored TufaZip arithmetic coder). Any archive restores under any policy.

<details>
<summary><b>TufaZip provenance</b></summary>

The upstream decoder targets enwik9 on two B200 GPUs; its neural bitstream and trained weights are separate from this implementation. The vendored bytes in `src/neuroscifi/vendor_tufazip` are pinned to Tufalabs/tufazip commit `b9d678db3a0f726e117c8cab51927975830395ac`; the arithmetic-coder blob is `bcd7e0f704d5cf8333e6c8fea700b0cfc9f18c11`. The upstream `LICENSE` and `NOTICE` are included unchanged.

</details>
