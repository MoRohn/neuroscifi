# Requirements

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

NeuroSciFi is one product meant for more than one machine, with the same individual, the same features and the same interface on each. Today it is built, measured and tested on one machine, an NVIDIA DGX Spark. The Apple Mac Studio is being built as the second reference machine, in the same codebase. On it, and on a Mac with Apple silicon, the core install runs today as a beta: **Beta only on Mac Studio**: built for it, not yet verified on a real Mac Studio, no guarantee. Of the four services, memory by meaning runs on a Mac as a beta you add with `nsf setup --with memory` (*added 2026-12-12*); speech recognition, the half of voice that listens, runs on a Mac as a beta you add with `nsf setup --with voice` (*added 2026-12-12*), and so does the half that speaks; the local model runs on a Mac with at least 96 GiB of memory as a beta you add with `nsf setup --with model` (*added 2026-12-12*); what runs the search engine on a Mac is not here. Other compatible machines are meant to follow in the same way.

<!-- The Mac Studio row and the paragraph above state a fact as of 2026-12-11 (owner directive of that day: "Beta only on Mac Studio"): the core install runs on macOS on Apple silicon and was run end to end on GitHub's macos-26 runner (.github/workflows/mac-install.yml, docs/install/VALIDATION.md); two protections Linux gives are not given on macOS and are said where they matter (the file reader's memory limit: files are kept unread; the parent-death signal of `nsf start`'s services); the phone bridge's control channel tells who asks with LOCAL_PEERCRED; nothing installs or runs the search engine or the vision model on macOS; the local model (MS-24b, 2026-12-12) installs with `nsf setup --with model` on a Mac with 96 GiB or more, and only a tiny random-weights model of it was run, on GitHub's macos-26 runner (.github/workflows/macos-model.yml); memory by meaning (MS-20) installs with `nsf setup --with memory` and ran end to end on GitHub's macos-26 runner on the processor (.github/workflows/macos-memory.yml); nothing has run on a real Mac Studio. Re-check before any release. Maintainer note: when it has run on a real Mac Studio, record it in docs/install/VALIDATION.md and change "not yet verified on a real Mac Studio" by hand. -->

| Machine | Today | What it runs |
|---|---|---|
| **NVIDIA DGX Spark** (GB10, Linux aarch64, Blackwell sm_121, 121.9 GiB unified memory) | **Supported.** The reference machine: NeuroSciFi is built, measured and tested on it, and every measurement in this README was made on it, except the macOS probe run on GitHub's machines described under Testing. | The standard install: NeuroSciFi and its four [included services](SERVICES.md#included-services) |
| **Apple Mac Studio** (Apple silicon) | **Beta only on Mac Studio: built for it; not yet verified on a real Mac Studio; no guarantee.** Another Mac with Apple silicon takes the same beta, untested beyond the Mac Studio; a Mac with an Intel processor is refused. Run end to end on GitHub's Apple-silicon macOS runner, a virtual Mac, not a Mac Studio ([validation](../install/VALIDATION.md#mac-beta)). Its requirements are not measured. | The core install: the individual, the console, Pocket and text research. Answers are written by a local model server you already run (Ollama at 127.0.0.1:11434 or LM Studio at 127.0.0.1:1234, picked up by `nsf setup`; nothing is installed for it), else extractive. Memory by meaning, added with `nsf setup --with memory` (beta, *added 2026-12-12*): the same two models and the same server as on the Spark, run with PyTorch on Apple's GPU under a sandbox profile, or on the processor where Apple's GPU does not work under it; a Mac with less memory steps down (a cap on the GPU's memory, smaller passes, the embedding model alone, then ranking by words), each step shown by `nsf services status memory`; about 2.4 GB of models and 1.1 GB of Python packages with the Python they run on; its scores are not yet measured against the Spark's ([how it runs](../platform/MACOS_MEMORY.md)). Speech recognition, added with `nsf setup --with voice` (beta, *added 2026-12-12*): whisper.cpp built on your Mac from pinned source on the processor (it needs Apple's Command Line Tools: setup says so if they are missing), about 1.6 GB of weights and 93 MB to download for the build; its speed and accuracy are not measured against the Spark's ([how it runs](../platform/MACOS_ASR.md)). Speech synthesis, added with the same `nsf setup --with voice` (beta, *added 2026-12-12*): the Spark's own server and Kokoro voices, run with PyTorch on Apple's GPU where it works under its sandbox profile and on the processor where not, with no Homebrew; about 330 MB of weights and an estimated 240 MB of Python packages to download, about 1.5 GB on disk; its speed and sound are not measured against the Spark's ([how it runs](../platform/MACOS_TTS.md)). The local model, added with `nsf setup --with model` (beta, *added 2026-12-12*) on a Mac with **at least 96 GiB of memory** (a Mac with less is told why and gets none): the Spark's model as an 8-bit file (Q8_0) your Mac makes itself from Qwen's own weights, served by llama.cpp built on your Mac from pinned source, meant to run on Apple's GPU (not yet seen working under its sandbox; `NSF_LLAMA_METAL=0` in `~/.config/neuroscifi/inference/vllm.env` is the manual way back to the processor) (it needs Apple's Command Line Tools); about 61 GB to download, **about 95 GB of free disk at the peak** (setup checks it first), an estimated 1 to 3 hours, 32.5 GB on disk once made; never run on a real Mac, its answers and speed not measured against the Spark's ([how it runs](../platform/MACOS_MODEL.md)). The search engine and the vision model do not run on a Mac (Docker with an NVIDIA GPU). Not as on Linux: a file you hand over is kept unread (no memory limit for its reader is known to work on macOS), and the services `nsf start` runs keep running if `nsf start` itself is killed outright (Ctrl-C, closing the terminal and `kill` stop them) |
| **Any other computer** | Not a reference machine | The core install (Linux, Python 3.12), when it cannot run the four services (below) |

**The standard install** (`nsf setup`) needs, on the DGX Spark (every figure measured there):

| For | You need |
|---|---|
| NeuroSciFi itself | Linux, Python 3.12, [`uv`](https://docs.astral.sh/uv/), extras `web` and `crypto` |
| The four services | Docker that your own account may use (`docker info` answers without `sudo`) |
| The local model, memory by meaning, voice and the vision model (*vision added 2026-12-11*) | An NVIDIA GPU that Docker can give a container through **NVIDIA CDI** (`--device nvidia.com/gpu=all`) |
| Memory | About 54 GiB held while all four run, the figures setup checks against: the local model 44.1, memory by meaning 4.4, speech recognition 4.1, speech synthesis 1.5. A service is started only if memory above the critical threshold of [resource scheduling](../architecture/RESOURCE_SCHEDULING.md) is still free after it. *(Added 2026-12-11.)* The vision model holds about 24 GiB more, only while a step uses it (measured 22.5 GiB under load); setup checks that your machine's memory could hold it, and it starts only when that much is free |
| Disk | 35.6 GB of model weights in `~/.local/share/neuroscifi/models` (the local model 31.2, memory 2.4, voice 2.0), and the container images: the vLLM image the three model services share (38.7 GB), SearXNG (0.4 GB) and what the two voice images add (0.7 GB). 2 GB must stay free after a download. *(Added 2026-12-11.)* The vision model adds 18.8 GB of weights and no image (it runs in the vLLM image) |
| Network, for the first download | huggingface.co (the weights, each file pinned and checked by size and sha256), Docker Hub (the images), PyPI and GitHub (while the voice images are built) |

**The core install** (`nsf setup --core`) runs on any Linux host with Python 3.12 and needs no GPU and no Docker: the individual, the console, Pocket and text research, with the labelled fallbacks of each service.

For either install:

| For | You need |
|---|---|
| Quality gate and the open-webSearch fallback | Node 22 and npm |
| News rendering and the browser tests | Chromium: `playwright install chromium`, or `NSF_CHROMIUM=/usr/bin/chromium` |
| Pocket voice | HTTPS (set up by `nsf setup`) |

<details>
<summary><b>Python extras</b></summary>

| Extra | Installs | For |
|---|---|---|
| `web` | Scrapling 0.5.1, markdownify 1.2.4, pypdf 7.1.1 | Web Cortex: HTML parsing, Markdown and PDF extraction |
| `web-extract` | trafilatura 2.3.1 | A second article-extraction engine |
| `web-render` | Playwright 1.64.1 | JavaScript rendering (needs a Chromium) |
| `crypto` | cryptography 50.0.2 | Pocket: the private CA, signed research replies, node keys, push |
| `research` | SciPy 1.17.0 | The human-data and statistical analyses |
| `dev` | pytest, ruff, Playwright | The test suite and browser end-to-end tests |
| `gpu` | CuPy 14.2.0 for CUDA 13 | `profile_device --device cuda` (NVIDIA GPUs only) |

</details>
