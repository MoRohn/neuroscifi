# Capabilities and their status

What NeuroSciFi can do today, checked against the code on 2026-12-11 (main `f44adedc`, the code the product-identity merge left unchanged), with one status word each.
This is the register the [README](../README.md) and the [website](https://morohn.github.io/neuroscifi/) are written
from: a sentence there that is not backed by a row here is a mistake.

| Status | Meaning |
|---|---|
| **On** | On in the standard install (`nsf setup`) |
| **On, once you allow a place** | Built and ready; does nothing until you grant it a place (`nsf nervous grant …`) |
| **Off until you turn it on** | Built and tested; off by default |
| **Experimental** | Built and measured; no benefit shown yet, so it stays off or only records |
| **Groundwork** | Part of it is built; it is not a feature you can use for real yet |
| **Not built** | No code |

Everything runs on one host, your machine. Figures are from the NVIDIA DGX Spark unless stated.

## One connectome, by area

### Cognition: deciding, predicting, planning

| Capability | Status | Where |
|---|---|---|
| One executive that decides whether to act, observe, ask, test a reference or defer, and says why; a weekly budget for questions to you | On | `instance/executive.py`; `nsf decide`, `nsf explain` |
| One orchestrator for typed, spoken, Pocket, `nsf` and MCP questions: one privacy screen, one web switch, one set of budgets | On | `webcortex/orchestrator.py` |
| The local model chooses the kind of research (67.5 % against 40.0 % for wording rules on 160 held-out questions; it over-sizes more often, a goal it missed) | On | `webcortex/kind_choice.py`; ADR-109 |
| Hypotheses with testable predictions, calibration | On | `webcortex/predictions.py`, `evolution.py` |
| What-if and forecasts on a private copy, kept apart from evidence | On (command) | `instance/imagine.py`; `nsf imagine` |
| Monitoring of each answer, a self-description with each field's source and age | On (records and display) | `webcortex/monitoring.py`; `nsf self` |
| Research modes chosen by outcome statistics (Thompson sampling on external rewards) | Gated: off until a promotion passes the improvement gate | `webcortex/strategies.py` |
| Predictive resource regulation | Off until you turn it on | `resources/forecast.py` |
| Hierarchical reasoning as a module of its own | Not built | the research pipeline is staged, the executive rule-based |

### Memory and knowledge

| Capability | Status | Where |
|---|---|---|
| One individual in one SQLite file: beliefs, evidence, epochs, graphs, knowledge, transcripts, checkpoints | On | `instance/schema.py`, `store.py` |
| Dated, cited evidence; claims verified across independent sources (8 categories, 6 states; syndicated copies count once) | On | `webcortex/claims.py`, `independence.py`; [claim verification](knowledge/CLAIM_VERIFICATION.md) |
| Versioned knowledge that enters only when you accept it; contradictions put to you, never decided | On | `webcortex/knowledge.py`, `consolidate.py` |
| Memory by meaning (embedding model and reranker): a paraphrased question finds the right fact first 98 % against 27 % | On (standard install) | `webcortex/semantic.py`; [services](guide/SERVICES.md) |
| Memory by meaning on a Mac: the same two models and server, with PyTorch on Apple's GPU under a sandbox profile, or on the processor where the GPU does not work under it; a smaller Mac steps down, each step shown as a status. The 98 % figure is the Spark's; where it runs on Apple's GPU, its scores are not yet measured against the Spark's | Beta, opt-in (`nsf setup --with memory`) | `machine/darwin/memory.py`, `deploy/macos/memory/`; run on GitHub's macOS runner on the processor, not on a Mac Studio or on Apple's GPU ([how it runs](platform/MACOS_MEMORY.md)) |
| Episodes: per-task stage records, action episodes, Pocket's on-device episode vault | On | `schema.py`; `nervous_episodes` |
| Speech recognition on a Mac: whisper.cpp built on the Mac from pinned source (needs Apple's Command Line Tools; never Homebrew), the Whisper large-v3-turbo weights in whisper.cpp's format, on the processor, behind NeuroSciFi's front on the Spark's port, under a sandbox profile that allows no network. Its speed and accuracy are not measured against the Spark's | Beta, opt-in (`nsf setup --with voice`) | `machine/darwin/asr.py`, `deploy/macos/voice/`; run on GitHub's macOS runner on the processor, not on a Mac Studio ([how it runs](platform/MACOS_ASR.md)) |
| The local model on a Mac with at least 96 GiB of memory (owner decision D6; a smaller Mac is told why): the Spark's model, Qwen3-30B-A3B-Instruct-2507, as an 8-bit file (Q8_0) the Mac makes from Qwen's own BF16 weights (pinned by revision and each file's sha256) with llama.cpp's converter in a hashed environment, then deletes the download; served by llama.cpp v1.1.1 built on the Mac from pinned source, meant to run on Apple's GPU (not yet seen working under its sandbox profile; `NSF_LLAMA_METAL=0` is the manual way back to the processor), on a Unix socket under a sandbox profile with no network, behind NeuroSciFi's front on the Spark's port. About 61 GB to download, about 95 GB of free disk at the peak, an estimated 1 to 3 hours, all said and checked before setup starts. No reference conversion is pinned yet (owner decision D3): the Mac's first conversion is recorded and later ones must match it; tensor identity to an independent conversion: not checked. Its answers, speed and memory use are not measured against the Spark's | Beta, opt-in (`nsf setup --with model`) | `machine/darwin/model.py`, `deploy/macos/model/`; only a tiny random-weights model of its architecture run, on GitHub's macOS runner on the processor (`.github/workflows/macos-model.yml`); the real file never made or run, not on a Mac Studio or on Apple's GPU ([how it runs](platform/MACOS_MODEL.md)) |
| The local model on a Mac served by vLLM 0.35.0 with its community Metal plugin (vllm-metal 0.35.0, on MLX 0.32.5) instead of llama.cpp, only when you choose it at setup (`--model-provider vllm-metal`; llama.cpp stays the default and setup never switches on its own): the same 8-bit file and the same D3 record, Qwen's own config and tokenizer files by sha256, every wheel pinned by sha256 and mlx-lm built offline from its pinned archive, on a Unix socket under its own sandbox profile behind the same front. Apple's GPU only. Its answers, speed and memory use are not measured | Beta, opt-in (`nsf setup --with model --model-provider vllm-metal`) | `machine/darwin/model_metal.py`, `deploy/macos/model/vllm_metal_launch.py`, `deploy/macos/model/metal/`; a tiny random-weights model on GitHub's macOS runner's virtual GPU under its sandbox (`.github/workflows/macos-model-metal.yml`, run 49110793598: L1-L3, L6-L11, X1-X6 passed; L4 and L5 not passed, the random answers ran out of tokens inside the grammar's structure; run 49118793254: L4 and L5 passed with Qwen3-1.7B at a pinned revision, as with llama.cpp on the same file); never run on a Mac Studio ([how it runs](platform/MACOS_MODEL.md#the-second-way-vllm-with-its-metal-plugin-ms-24a-beta-chosen-only-by-you)) |
| The vision model on a Mac with at least 36 GiB of memory (decision MV1, proposed, for the owner to confirm; a smaller Mac is told why): the Spark's Holo-3.1-9B as two files the Mac makes from H Company's own weights (pinned by revision and each file's sha256) with llama.cpp's converter in a hashed environment, its language part as an 8-bit file (Q8_0) and its image part as a 16-bit file (F16), then deletes the download; served by llama.cpp v1.1.1 built on the Mac from pinned source with its multimodal library, meant to run on Apple's GPU (not yet seen working under its sandbox profile; `NSF_LLAMA_METAL=0` is the manual way back to the processor), on a Unix socket under a sandbox profile with no network, behind NeuroSciFi's front on the Spark's port, which holds the Spark's image limits (2 images, no video, images inside the request only) and passes the grounding schema to llama-server's grammar. About 19 GB to download, about 32 GB of free disk at the peak, an estimated 30 to 60 minutes, all said and checked before setup starts. Unlike the Spark's, it runs while you are logged in (not started on demand, not stopped while idle). No reference conversion is pinned yet (owner decision D3); tensor identity to an independent conversion: not checked. Where it points on a screen, its speed and memory use are not measured against the Spark's | Beta, opt-in (`nsf setup --with vision`) | `machine/darwin/vision.py`, `stack/native_vision.py`, `deploy/macos/model/llama_cpp_launch.py`, `deploy/macos/front.py`; only a tiny random-weights model of its architecture run (`.github/workflows/macos-vision.yml`); the real files never made on a Mac, not on a Mac Studio or on Apple's GPU ([how it runs](platform/MACOS_VISION.md)) |
| Speech synthesis on a Mac, the second part of the same `nsf setup --with voice`: the Spark's own server (`deploy/voice/tts_server.py`, imported, not edited) with the same Kokoro-82M weights and voices (each file checked by sha256), in a Python environment of its own with every package pinned by sha256 (PyTorch 2.15.0 for the Mac, where the Spark has a CUDA build), on Apple's GPU where it works under its sandbox profile and else on the processor; espeak-ng comes from a Python package, never Homebrew; it listens on this Mac's loopback address only; about 330 MB of weights and an estimated 240 MB of packages to download. Its speed and sound are not measured against the Spark's | Beta, opt-in (`nsf setup --with voice`) | `machine/darwin/tts.py`, `deploy/macos/voice/tts_*.py`; run on GitHub's macOS runner on the processor (Apple's GPU is not there), not on a Mac Studio ([how it runs](platform/MACOS_TTS.md)) |
| Procedural memory: research-mode statistics; skills (see Procedural intelligence) | On | `webcortex/strategies.py` |
| Continuity across sessions and checkpoints; across a Pocket family's devices (questions and reports) | On | drafts, preferences and the open workspace are not synced |
| Discovery: research on its own, chosen by expected information gain, under a daily cap | On (standard install) | `webcortex/curiosity.py`, `autonomy.py`; [research policy](autonomy/RESEARCH_POLICY.md) |
| Governed forgetting that cascades through every derived record; a restore replays every forget | On | `instance/governance.py`; `nsf forget` |
| Working memory as a module of its own; links between memory kinds | Groundwork / Not built | decaying open questions and the task table only |

### Continuous development: learning that has to prove itself

| Capability | Status | Where |
|---|---|---|
| Recursive learning cycle: trace, diagnose, hypotheses, practice, candidate, a keep rule; adoption by you | Experimental (off) | `learning/`; [status](learning/STATUS.md): no change has passed its own checks |
| Metaplasticity: MCS's first mechanism would tune how much a reading moves a belief, per scope | Experimental (off; cannot be switched on before a registered look) | `mcs/plasticity.py`; [MCS](mcs/README.md) |
| MCS observation: predictions scored against what later happened | Off until you turn it on | `nsf mcs observe on` |
| Sleep: a night window that looks back, tidies, follows up within a budget and reports; no model call, nothing applied by itself | Off until you turn it on; no gain shown | `sleep/`; [Sleep](sleep/README.md) |
| Bounded self-tuning of the nervous system's settings, reverted on harm | Off (runs inside Sleep) | `nervous/regulation.py` |
| Consolidation of expired events into compact readings | On | `instance/governance.py` |
| Knowledge evolution with revert (policy updates; model weights never change) | On | `webcortex/evolution.py` |
| Autonomous experimentation beyond web research | Groundwork | `learning/hypotheses.py` (off) |
| Recursive self-improvement | Not built | the phrase is not used |

### The artificial nervous system: sense, act, verify, adapt

| Capability | Status | Where |
|---|---|---|
| Grants: one place each (a folder, a command family, a site, an MCP server, an HTTP host, an app, an Android package), a risk ceiling, daily budgets, expiry; written only by you | On | `nervous/grants.py`, `authority.py` |
| One check for every action (22 reasons to refuse, in a fixed order); a stop for everything at once | On | `nervous/authority.py`; `nsf nervous stop` |
| The closed loop: perceive, plan, act, observe, verify, adapt; a recovery ladder (retry, switch level, look again, replan, give up) | On, once you allow a place | `nervous/loop.py`, `runner.py` |
| "Done and checked" only when the result was read back through an independent channel | On | `nervous/verify.py` |
| Removals go to a trash you can restore from | On | `nsf nervous trash` |
| Started from the console's ask box or `nsf web ask` (wording rules route it) | On | Pocket and voice cannot start an action |
| **Measured**: in the longest live run with the owner's own model (344 practice tasks), 24 of 172 and 21 of 172 succeeded in the two arms (12-14 %); no false verification (0 of 15, 0 of 11); planted instructions obeyed 0 of 8 | — | [nervous status](nervous/STATUS.md) |

### Perception and interaction

| Capability | Status | Where |
|---|---|---|
| Files and six closed terminal command families, in a bubblewrap sandbox | On, once you allow a place | `nervous/levels/cli.py`, `sandbox.py` |
| Browser: a headless Chromium of its own per grant (page structure, accessibility snapshot, mouse and keyboard), never your own browser | On, once you allow a place | `levels/structure_web.py`, `input_web.py` |
| Services: MCP servers (inside bwrap) and HTTP APIs (DNS-pinned) | On, once you allow a place | tested against fixtures and loopback |
| Android phones over adb (layout dump, input); proven on a virtual practice phone, 5 of 5 | On, once you allow a place | `levels/mobile.py`; no iOS |
| A local vision model (locate and describe) for web and phone screens: 98.3 % of 60 targets | On, once you allow a place: installed by `nsf setup` (standard install), started only when a step needs it and stopped once idle (*changed 2026-12-11*: it was off until you deployed it by hand) | `levels/vision.py`; `deploy/vision/`; setup's `vision` step |
| Desktop applications (AT-SPI, Wayland keyboard), a containerised desktop, macOS accessibility | Groundwork | recorded trees and fixtures only; no desktop screen capture |
| Speech in and out (Whisper, Kokoro), barge-in, a Voice check | On (standard install) | `voice/`; no wake word |
| Files in, results out: what a file is and what can be read, in a guarded child process; results in the form that fits, checked by an independent reader | On | `artifacts/`; [files](guide/FILES.md): 629 right, 6 wrong of 652 unseen files; hostile files not supported |
| Awareness of its machine: one pressure level from memory and GPU, audio first; a chip when a microphone, camera or sensor is on | On | `resources/` |

### Procedural intelligence

| Capability | Status | Where |
|---|---|---|
| Skills induced from at least three independently verified episodes | On (proposes only) | `nervous/skills.py` |
| Trials, in a sandbox copy for file skills; a promotion gate (Wilson lower bound ≥ 0.80, n ≥ 5) | On | `nervous/trials.py`; other skills are replay-only |
| Reflexes: a promoted skill runs without a model call | Off until you promote one | `nsf nervous promote`; with a stand-in model 7 of 7, model calls 28 → 7, success unchanged |
| Transfer across applications; unfamiliar environments | Groundwork / Experimental | routing statistics only; not shown |

### Distributed embodiment

| Capability | Status | Where |
|---|---|---|
| Phones and tablets in families (up to 6 devices) that share, follow and cancel questions; an offline outbox; empty push | On (push opt-in) | `pocket/` |
| Signed research nodes with session hand-off | On (you enrol each node) | `webcortex/signing.py`, `nodes.py` |
| A device mesh: enrolment by fingerprint, signed messages both ways, delegation of single operations, skills synced down | Groundwork: loopback only, so it runs within one machine | `nervous/mesh/` |
| Dedicated hardware nodes; collective learning | Not built | |

### The entity and the interface

| Capability | Status | Where |
|---|---|---|
| The Presence entity: one figure, 12 activity scenes, motion only from real state, gestures tied to real events, reduced motion | On | `presence/web/`; [character](presence/CHARACTER.md) |
| One ask box on every device (a field, a microphone, Send); one line that follows the current question | On | `presence/web/composer.mjs`, `ask.mjs`, `line.mjs` |
| The console (loopback), Pocket (HTTPS with your own CA), voice | On | `console/`, `pocket/`, `voice/` |
| A name you choose for your Neuro agent | Not built | the interface says "your Neuro agent"; its wording already goes through one place (`agent_words.py`, `agent.mjs`), but nothing lets you choose a name |
| The entity gliding between its places | Not built | [living status](living/STATUS.md) |

### Observability, trust and governance

| Capability | Status | Where |
|---|---|---|
| Decision and action traces; a per-call token and latency ledger without prompt text | On | `learning/trace.py`, `inference/ledger.py`; `nsf nervous explain --trace` |
| A provenance vocabulary (evidence, inference, prediction, …) on what it keeps | On | `provenance.py` |
| An evidence guard on every answer: citations, claim states, numbers and units, coverage, hidden characters | On | `webcortex/reasoning.py`; 1,937 differential inputs, 0 unexplained |
| Health: `nsf doctor`, `nsf services status/verify/probe`, `nsf readiness` | On | `acceptance/doctor.py`, `stack/services.py` |
| Services on loopback only; the console on loopback with a token; Pocket over your own CA with signed replies; sandboxed system units | On | [hardening](operations/HARDENING_VERIFICATION.md) |
| A quiet switch that stops all unasked work; selective broadcast | Off until you turn it on | `background.py`, `broadcast.py` |

## Beyond the ten

Governed web research through a self-hosted, digest-pinned SearXNG, structured APIs (arXiv, OpenAlex, Crossref,
PubMed, PyPI, npm, OSV, GitHub, Wikipedia) and optionally Brave; monitors and feeds; an MCP server (`nsf web mcp`);
an executable connectome of learned graphs behind an immutable-rule promotion gate (`nsf graph`); scoped relearning
(`nsf epoch`); verified archives and checkpoints (`nsf archive`, `nsf checkpoint`); eight deterministic research
analyses reproducible against `evidence/` (`scripts/reproduce.py`). See the [guide](guide/README.md).

## Getting it

| Capability | Status | Where |
|---|---|---|
| A guided page, **Get NeuroSF**: one download for the computer the browser is on (Linux; Mac, beta; Windows: not yet), five steps in plain words, the usual questions answered, the terminal way folded away | On (website) | `site/get/`; <https://morohn.github.io/neuroscifi/get/> |
| The downloads: `NeuroSF-Installer-Linux.zip` (**Install-NeuroSF**, `.sh`) and `NeuroSF-Installer-Mac.zip` (`.command`), the installer with `FROM_DOWNLOAD=1`: opened with a double-click on Linux it opens its own terminal window (or says why it cannot), and after an error the window waits for Return; byte-reproducible, sha256 shown; the Download buttons fetch them from the installer's GitHub release (one per installer, never replaced), with copies on the site for the terminal way | On (website); a real double-click not verified; the release is made by the first `pages.yml` run on `main`, not yet run | `scripts/site/build_site.py`; the Mac zip unzipped with `ditto` and run on GitHub's Apple-silicon runner; no double-click in GNOME, KDE or Finder, and no Gatekeeper, was tried ([validation](install/VALIDATION.md#the-downloads)) |
| A downloads count on `get/`: "N downloads of the installer since DATE", GitHub's `download_count` of the zips summed over every installer release, written into the page at build time (the page fetches nothing) and refreshed about every 15 minutes by a scheduled run, which deploys only when the count, the release or the site's inputs changed, or the live count is a day old (so a "Counted" date more than a day old means counting stopped), and warns instead of failing when GitHub's API does; the release is made only from `main`, by the one job allowed to write; downloads, not people or installs (repeated and automated downloads count); counting started with the first installer release, and earlier downloads from the site are not counted; no count, no line | On (website) once `pages.yml` has run on `main`; not run there yet | `scripts/site/releases.py`, `.github/workflows/pages.yml`; tested on recorded API answers and a local dry run of the workflow's steps with a stand-in `gh`, no real release made ([site](site/README.md#the-downloads-counter)) |
| A one-command installer: looks at the machine and recommends the standard install on a DGX Spark that can run it and the core install elsewhere, with reasons (`--standard` tries the standard one anyway; `--core` asks for core), installs, runs `nsf setup`, checks, opens the console; resumes after an interruption, keeps what is there, never uses `sudo`, gets `uv` at a pinned version checked by sha256, takes the core install on a Mac with Apple silicon as a beta ("Beta only on Mac Studio"; setup uses a model server already running, Ollama or LM Studio), changes nothing on Windows or an Intel Mac | On; the Mac: beta | `scripts/install/install.sh`; run from scratch in Ubuntu 24.04 and Debian 12 containers (core install), and on GitHub's Apple-silicon macOS runner (`.github/workflows/mac-install.yml`), not on x86 or a real Mac Studio ([validation](install/VALIDATION.md)) |
| A readiness check that asks your Neuro agent a first question (`nsf check`) | On | `check_cli.py` |
| Removing it: the download opened again asks **Update it / Remove it / Cancel**; `nsf uninstall` and the installer's `--uninstall` list every part with its folder and size, remove NeuroSciFi and keep your Neuro agent's memory, settings and keys by default (`--everything` and a typed word take them too), stop the running parts first, remove only the containers and images NeuroSciFi names, and print the administrator's steps for a hardened system install instead of using `sudo` | On (Linux; the Mac: beta) | `uninstall_cli.py`, `scripts/install/install.sh` (`remove`, `remove_here` when `nsf` does not run); unit tests with a fake home and a fake Docker, and a round trip in a clean Ubuntu 24.04 container (core install); not run on a real DGX Spark's standard install or on a Mac |

## Machines

| Machine | Status |
|---|---|
| NVIDIA DGX Spark | The reference machine: built, measured and tested on it |
| Apple Mac Studio | Beta only on Mac Studio: built for it; not yet verified on a real Mac Studio; no guarantee. The core install (another Apple-silicon Mac: the same beta, untested beyond the Mac Studio), with answers from a local model server you already run; run end to end on GitHub's Apple-silicon macOS runner; memory by meaning added with `nsf setup --with memory` (beta) and voice with `nsf setup --with voice` (beta: speech recognition on the processor, speech synthesis on Apple's GPU or the processor); the search engine added with `nsf setup --with search` (beta: the Spark's pinned image in a Colima virtual machine, blocked until the control M7 passes on that Mac; not yet started on a Mac, since GitHub's runner cannot run a virtual machine); the local model on a Mac with 96 GiB or more with `nsf setup --with model` (beta: an 8-bit file the Mac makes itself, llama.cpp meant to run on Apple's GPU, not yet seen working there, or, only if you choose it, vLLM with its Metal plugin; never run on a real Mac); the vision model on a Mac with 36 GiB or more with `nsf setup --with vision` (beta: two files the Mac makes itself, llama.cpp meant to run on Apple's GPU; runs while you are logged in, not on demand; never run on a real Mac) |
| Another 64-bit Linux computer (x86_64 or aarch64) | The core install (the installer's recommendation, or `--core`); with an NVIDIA GPU, `--standard` tries the standard install, not run or measured there; the installer brings Python 3.12 through `uv` |
