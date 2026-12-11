# Reproduce the research

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

```sh
python scripts/reproduce.py
OPENBLAS_NUM_THREADS=1 python -m neuroscifi.lab.profile_device --device cpu
```

`reproduce.py` runs all eight deterministic analyses into temporary files and checks them against [`evidence/`](../../evidence) to numerical tolerance. The earlier human-data analyses and CPU comparisons are in [`research/`](../../research) ([workflow](../../research/README.md)); results measured on the DGX Spark (GB10) are in [`docs/quality/evidence/`](../quality/evidence). No program here changes device services, boot settings or drivers.

<details>
<summary><b>The eight analyses</b></summary>

| Module | What it tests |
|---|---|
| `neuroscifi.lab.core` | Identifiability, common reference faults, confidence on duplicate evidence, equal-budget reference scheduling |
| `neuroscifi.lab.sensory` | Raw 24 × 24 RGB images, 8 kHz PCM waveforms, class prototypes, and a familiarity-only rule that fails |
| `neuroscifi.lab.recalibrate` | Announced domain changes, supervised refitting, reliability gating under audio aliasing |
| `neuroscifi.lab.source_groups` | Independent readout noise versus persistent calibration faults |
| `neuroscifi.lab.graph_bench` | Weight updates and edge exchanges under a fixed edge budget in perturbed linear worlds |
| `neuroscifi.lab.human_counts` | Two choice contrasts recalculated from published counts of infant behaviour |
| `neuroscifi.lab.graph_compression_bench` | Graph packing chosen on validation data and scored on unseen trajectories |
| `neuroscifi.lab.context_recall` | Choosing a saved graph from past observations alone, with no environment label |

The second command above, `neuroscifi.lab.profile_device`, is not one of the eight: it is an FP32 recurrent rollout probe against NumPy, and its CUDA mode (NVIDIA GPUs only) can use CuPy.

</details>

## Comparing TensorRT-LLM (optional, owner-run)

On a DGX Spark only, `scripts/trtllm_compare.py` measures TensorRT-LLM against the vLLM answer model. It needs the answer model stopped for 15 to 35 minutes (estimated), so it runs only when you start it: `python scripts/trtllm_compare.py --dry-run` shows the plan and stops nothing; `--yes` runs the window and always puts vLLM back as it was ([how it works](../acceleration/NVIDIA_ASSESSMENT.md)).
