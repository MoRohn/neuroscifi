# NeuroSciFi

Ask Neuro a question, follow a sentence to its sources, and decide what to keep. Your computer holds the conversation, the evidence and the rules for what Neuro can do.

**[Get NeuroSF](https://morohn.github.io/neuroscifi/get/)** · [Try the walkthrough](https://morohn.github.io/neuroscifi/#work) · [Read the guide](docs/guide/README.md)

<picture>
  <source media="(max-width: 560px) and (prefers-color-scheme: dark)" srcset="docs/assets/screenshots/pocket-talk-dark.webp">
  <source media="(max-width: 560px)" srcset="docs/assets/screenshots/pocket-talk-light.webp">
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-talk-dark.webp">
  <img src="docs/assets/screenshots/console-talk-light.webp" width="100%" alt="Neuro above a conversation. The reply identifies whether anything was looked up and offers a follow-up search.">
</picture>

*Example conversations in the console and Pocket. Neuro tells you when it answered without looking anything up.*

## See it

1. **Ask a question.** See how Neuro checks [a software release](docs/guide/INTERFACE.md). Expand the answer to see what supports it. Select a citation and return to the sentence.
2. **Correct a saved fact.** In the [Atlas recording](docs/ui/experience/atlas.mp4), the owner says “We moved it to Monday.” Neuro finds the project's saved launch deadline and asks which Monday.
3. **Check the consequence.** Read the original record. Compare Friday, December 18 with Monday, December 21. Keep Friday or change just that deadline. The recording shows a failed save, a retry and the date read back from storage.

## Get started

1. [Choose the installer](https://morohn.github.io/neuroscifi/get/), unzip it and run **Install-NeuroSF**. On Linux, choose **Run as a Program**. On a Mac, double-click the installer.
2. Review the recommendation and download size before accepting. Keep the window open. Setup checks the first answer with `nsf check` and opens the console.
3. In **Ask anything…**, ask a factual question. Open the evidence under the answer. With a local model you can also talk about your day.

### Supported environments

The core install runs on 64-bit Linux (x86 or ARM) without a GPU. The standard install targets NVIDIA DGX Spark and downloads about 94 GB. Windows and Intel Macs are unsupported. See [requirements](docs/guide/REQUIREMENTS.md), [installation and removal](docs/guide/INSTALL.md) and [optional services](docs/guide/SERVICES.md).

**Beta for Mac Studio** · Start with the Apple silicon core install. With 96 GiB or more, you can add the [local 30B model](docs/platform/MACOS_MODEL.md) and [memory by meaning](docs/platform/MACOS_MEMORY.md). Text chat and paired Pocket devices use [longer conversation history](docs/guide/CONVERSATION.md#what-it-remembers-about-you) automatically with the default Metal server and history on.

<details>
<summary>Install from a checkout with Python 3.12 and uv</summary>

```sh
git clone https://github.com/MoRohn/neuroscifi.git && cd neuroscifi
uv venv .venv -p 3.12 && uv pip install -e '.[web,crypto]' && . .venv/bin/activate
nsf setup     # once; it says what it will download before it starts
nsf check     # is it ready for its first question?
nsf start     # the console opens in your browser
```

</details>

## What it is

The console, command line, voice interface and paired phones reach the same Neuro agent. Its knowledge, history and settings live together in a local file.

- **Core.** [Live research](docs/web-cortex/VERIFIED_ANSWERS.md) checks sources and attaches evidence to claims. Without a conversational model, answers quote sources. Screened searches and page requests leave your computer. Background research is on by default with a budget of up to 20 searches a day.
- **With local services.** The standard setup adds conversation, voice, local search infrastructure and memory by meaning. [See how conversation works](docs/guide/CONVERSATION.md).
- **By permission.** Your Neuro agent [acts only in places you allow](docs/guide/ACTING.md): a folder, a site or a service, up to the risk you set. It says "Done and checked" only when a second reading confirms the result. A file it removes goes to a trash folder unless you chose to delete for good, and it keeps the earlier version of a file it writes over for about a week, unless the file is large. You can withdraw the access at any time.
- **Your approval.** A single approval applies to the decision shown. For most kinds of question, you can [skip the approval going forward](docs/guide/APPROVALS.md) on your computer and switch it back on later.
- **On your phone.** Choose **Add a device** to [pair a phone, tablet or another computer](docs/guide/INSTALL.md#step-4-add-a-device) on your private network. Scan a QR or enter the one-time code, then decide whether to stay paired. Choose **Yes, share my history** to [follow your computer's work from your phone](docs/guide/POCKET.md). That phone can also ask for a checked public document to be saved in a folder you allowed, unless you left Pocket out. Sharing is off until you turn it on. Optional push sends an empty notification.
- **Project by project.** Start a question with "for project Garden:" to [keep it, and what it finds, in that project](docs/guide/INTERFACE.md#find-your-way-around). Ask "What changed since we last looked?" to see the earlier answer beside what is new.
- **A figure that follows along.** The Presence entity shows what your Neuro agent is doing, and [its shape follows what you talk about](docs/presence/SEMANTIC_FORM.md).
- **By night.** [Sleep](docs/guide/SLEEP.md) is **on by default** for new installs. It reviews the day, tidies records and follows up within a fixed budget. The morning report shows what changed and what needs your approval. Research findings stay provisional until you accept them.
- **While you are away.** [Rest](docs/guide/REST.md) is **off until you turn it on** with `nsf rest on`. A request that worked three times in the same words, in a folder you allowed, can become a procedure of its own. Your Neuro agent tries it on a copy first and uses it only for those words. Sleep can do this at night too, also with Rest off. Rest stops the moment you ask for something. See each procedure and undo it on the Rest card under **Mind → Growth**, or with `nsf growth list` and `nsf growth undo ID`.
- **Experimental.** Foresight is off by default. See [capabilities and their status](docs/CAPABILITIES.md) for the limits of each feature.

### Sleep

Leave `nsf start` running and your computer awake. The default window is **23:00–06:00 local time**. The standard budget allows 90 minutes of work and up to eight research tasks per cycle. Follow-ups share the daily research allowance and respect your web settings.

Choose a window or turn Sleep off under **Mind → Growth → Sleep**. Rerunning setup preserves your settings. On an older installation with Sleep off, run `nsf sleep config --on` to enable it.

| To do this | Run |
| --- | --- |
| Check the next window | `nsf sleep status` |
| Set a daily window, for example 22:00–05:00 | `nsf sleep schedule --daily 22:00-05:00` |
| Read the morning report | `nsf sleep report` |
| Turn Sleep off | `nsf sleep config --off` |

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture/neuroscifi-architecture-dark.svg">
  <img src="docs/assets/architecture/neuroscifi-architecture-light.svg" width="100%"
       alt="NeuroSciFi architecture, drawn over a faint NeuroSciFi brain icon. On the left, the clients where you ask: Pocket, every screen with the Presence entity and one ask box, the console, nsf and MCP, voice, and your files. In the middle, one host, your machine: the parts that receive each question, research on its own (on) and Sleep (on), one orchestrator, Web Cortex, the inference gateway and evidence guard, knowledge evolution, the individual with the resource scheduler and MCS beside it, Files in, results out, and the services that listen on loopback only. On the right, the external services, which receive only screened queries, page fetches and empty pushes">
</picture>

One orchestrator applies privacy checks and budgets. Web Cortex compares sources, and the evidence guard checks the local model's sentences. Actions run under grants. An independent read of the result is required before an action can be called checked.

[Architecture tour](docs/guide/ARCHITECTURE_TOUR.md) · [System design](docs/architecture/SYSTEM_ARCHITECTURE.md) · [Architecture brief](NeuroSciFi_Architecture.pdf)

## Documentation

[All documentation](docs/README.md) · [Pocket](docs/guide/POCKET.md) · [Testing](docs/guide/TESTING.md) · [Research reproduction](docs/guide/REPRODUCE.md)

[![CI](https://img.shields.io/github/actions/workflow/status/MoRohn/neuroscifi/ci.yml?branch=main&label=CI&color=3A3437)](https://github.com/MoRohn/neuroscifi/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-1.1.7-3A3437)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0--or--later-3A3437)](LICENSE)
![Python](https://img.shields.io/badge/python-3.12-3A3437?logo=python&logoColor=white)

## License

Copyright © 2026 Rohn Springfield.

NeuroSciFi is free software: you can redistribute it and/or modify it under the terms of the **[GNU Affero General Public License v3.0 or later](LICENSE)** (`AGPL-3.0-or-later`), as published by the Free Software Foundation. It is distributed WITHOUT ANY WARRANTY; see the license for details.

The AGPL extends the GPL to network use. If you run a modified version that users interact with over a network, such as the Pocket bridge or the owner console, you must offer those users the corresponding source code (section 13).

**SearXNG** is also AGPL-3.0-or-later. NeuroSciFi does not import, link or vendor its code. It runs the upstream image as a separate process and talks HTTP to it. The deployed instance is *modified*: the honest-User-Agent patch is generated at start from the pinned upstream file, and no patched SearXNG file is committed. The instance is loopback-only, so its only user is the owner. If you expose it to anyone else, add a source offer first. See [SEARXNG_INTEGRATION §9](docs/web-cortex/SEARXNG_INTEGRATION.md#9-agpl-30-review).

The vendored TufaZip code in `src/neuroscifi/vendor_tufazip` keeps its upstream MIT `LICENSE` and `NOTICE`. The tracked prototype archive `NeuroSciFi_Prototype.zip` carries the same vendored code with its MIT `LICENSE` and `NOTICE` inside it (`NeuroSciFi/src/vendor_tufazip/`). Model weights are not part of this repository and carry their own licences. The wordmark is set in Adwaita Sans (SIL Open Font License 1.1).

<div align="center">
<br>
<img src="docs/assets/brand/neuroscifi-icon.svg" alt="NeuroSciFi" width="72">
<br>
<sub>Predict · Calibrate · Remember · Grow</sub>
</div>
