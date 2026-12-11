# Requirements

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

NeuroSciFi is one product meant for more than one machine, with the same individual, the same features and the same interface on each. Today it is built, measured and tested on one machine, an NVIDIA DGX Spark. The Apple Mac Studio is being built as the second reference machine, in the same codebase. Its groundwork is in this repository; what installs and runs the services on a Mac is not here yet. Other compatible machines are meant to follow in the same way.

<!-- The Mac Studio row and the paragraph above state a fact as of 2026-12-08 (re-checked after the Mac Studio merges of 2026-12-07): the groundwork is in the tree (.github/workflows/macos.yml, scripts/machine_probes, and three checks that refuse where macOS cannot give Linux's protection: the listener check, the file reader's memory limit, and the phone bridge's control channel, which answers no request where it cannot tell who asks); nothing that installs or runs the services on macOS is in the tree; nothing has run on a Mac Studio. Re-check both before any release and with every merge of the Mac Studio work. Maintainer note: when the code that installs and runs the services on macOS is in the tree, change the row by hand to: built for it; not yet verified on a real Mac Studio; no guarantee. -->

| Machine | Today | What it runs |
|---|---|---|
| **NVIDIA DGX Spark** (GB10, Linux aarch64, Blackwell sm_121, 121.9 GiB unified memory) | **Supported.** The reference machine: NeuroSciFi is built, measured and tested on it, and every measurement in this README was made on it, except the macOS probe run on GitHub's machines described under Testing. | The standard install: NeuroSciFi and its four [included services](SERVICES.md#included-services) |
| **Apple Mac Studio** (Apple Silicon) | **Being built; not yet run on one.** It is to be the second reference machine. In this repository so far: a workflow that runs platform probes and the tests on GitHub's Apple Silicon machines, for information only, and checks that refuse where macOS cannot give the same protection as Linux. Not here yet: what installs and runs the four services on a Mac. Nothing has been verified on a real Mac Studio, so nothing in this README is a guarantee for it, and its requirements are not measured. | The same standard install is the aim; today, nothing |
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
