<div align="center">

<img src="docs/assets/brand/neuroscifi-banner.svg" alt="NeuroSciFi" width="100%">

<br>

**One developing artificial connectome.**<br>
A local-first AI agent that lives on your own machine, researches with cited evidence,<br>
acts only where you allow it, and shows you what it is really doing.

<br>

[![Website](https://img.shields.io/badge/website-morohn.github.io%2Fneuroscifi-3A3437)](https://morohn.github.io/neuroscifi/)
[![CI](https://img.shields.io/github/actions/workflow/status/MoRohn/neuroscifi/ci.yml?branch=main&label=CI&color=3A3437)](https://github.com/MoRohn/neuroscifi/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-1.1.0-3A3437)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0--or--later-3A3437)](LICENSE)
![Python](https://img.shields.io/badge/python-3.12-3A3437?logo=python&logoColor=white)

**[Website](https://morohn.github.io/neuroscifi/)** · **[What it is](#what-it-is)** · **[Capabilities](#one-connectome-ten-dimensions)** · **[Get started](#get-started)** · **[Architecture](#architecture)** · **[Documentation](docs/README.md)**

</div>

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/hero-dark.png">
  <img src="docs/assets/screenshots/hero-light.png" width="100%" alt="NeuroSciFi on a desktop console, a tablet and a phone, each header showing only the brain emblem and the menu button, and each screen ending in the same ask box: the field Ask anything…, a microphone icon and a Send arrow. The Presence entity is large on each, in three different states. On the console it holds up two small things made for the ideas of a conversation, and the bubble under it holds the remark My garden and my work pull against each other this spring., your Neuro agent's reply and the words Conversation; nothing was looked up. On the tablet it holds a page and reads sources for the question When does the Northgate library open on Sundays?, with the progress in the bubble. On the phone it is calm again, over the question Which Python versions does the latest NumPy support? and the short answer NumPy 2.1.0 supports Python versions 3.10 to 3.13.">
</picture>
<br><sub>Your Neuro agent in three states: in conversation on the console, reading sources on a tablet, done on a phone. Under the entity, one bubble holds what you said and the reply. Example content.</sub>
</div>

## What it is

NeuroSciFi is an AI agent that lives on your own machine as **one individual**: its beliefs, evidence, knowledge, skills and history are kept in one file, and every way of reaching it (the console, your phone, your voice, the command line) reaches the same one. We call it *your Neuro agent*.

It is not a chat window over a model. Thinking, acting, sensing and learning are one loop through the same individual, and every turn of that loop leaves a record you can read: **cognition → action → experience → learning → consolidation → evolution**, around one developing artificial connectome.

- **It lives here.** Everything runs on your machine; its services listen only to it, and Pocket only on your own network. What goes out: screened web searches and the pages it reads (also when it researches on its own, up to 20 searches a day), an empty notification if you turn push on, and what it does in places you allow. A phone you pair stays paired until you unpair it.
- **Evidence before eloquence.** Research is read from sources, checked against independent ones and kept as dated, cited claims. A local model may write the answer; in every research answer, a deterministic guard checks each sentence's citations, numbers and claim states before you see it.
- **It acts only where you allow it.** The artificial nervous system acts in places you grant (a folder, a site, a service, an Android app), up to a level of risk you set, and calls a task *checked* only when the result has been read back through an independent channel. You choose its folders in System, under Allowed places. In a folder you allow, it can also run a script when you ask, in a closed sandbox without network, and make a file executable; it removes a record from a connected service only when you name that record.
- **You can just talk.** With the local model of the standard install, say something about your day, an idea or a piece of work and it answers in conversation; ask about the world and it researches with sources. Without the local model, answers quote your sources and there is no conversation. It remembers what you tell it, and you can make it forget. [Talking with it](docs/guide/CONVERSATION.md)
- **It learns, within limits.** Your Neuro agent learns from how you use it, by itself and within fixed limits. You can open what it has learned, and undo it.
- **It shows you what it is doing.** The Presence entity, its figure on every screen, moves only for what your Neuro agent is really doing, never an invented mood. What the two of you talk about becomes small things it makes out of itself, holds up and sets beside each other. Reduce Motion follows your device: the figure moves less, and never stands still.

## See it

<table>
<tr>
<td width="50%" valign="top" align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/entity-alive-dark.webp">
  <img src="docs/assets/screenshots/entity-alive-light.webp" width="360" alt="The Presence entity, one soft body that keeps changing its form, through fourteen states, each named under it: present, listening, thinking, searching with a lens among loose pieces, reading sources from a page it holds, found something, ideas, asking you with a question mark, acting on a thing in its grip, checking, exploring, answering, finished with a tick, and resting">
</picture>
<br><b>It shows what it is doing.</b> One body, here through fourteen states: a lens while it searches, a page while it reads, a tick when the work is done. <a href="docs/presence/MORPHOGENESIS.md">The living body</a>
</td>
<td width="50%" valign="top" align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/entity-talk-dark.webp">
  <img src="docs/assets/screenshots/entity-talk-light.webp" width="360" alt="The Presence entity while a short conversation is told to it, each line under the figure: two small things held apart at Theory and experiment pull against each other, one resting on the other at They are opposed, and yet theory needs experiment, both held together at So theory and experiment belong together, a seed inside a fruit at the seed sits inside the fruit, one above the other at the conductor leads the orchestra, and at last a new subject, the moon and the price">
</picture>
<br><b>It shows what you talk about.</b> Ideas become small things made of its own body; opposed, joined, resting on or inside each other, they stand differently. <a href="docs/presence/EXPRESSIVE_FORM.md">How it works</a>
</td>
</tr>
</table>

<p align="center"><sub>An example conversation and a tour of its states. The <a href="https://morohn.github.io/neuroscifi/">website</a> draws the same body live.</sub></p>

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-talk-dark.webp">
  <img src="docs/assets/screenshots/console-talk-light.webp" width="100%" alt="The console after the remark My garden and my work pull against each other this spring.: the Presence entity large in the middle, holding up two small things it made for the ideas in the remark, and above the Ask anything field one bubble with the remark and the reply in a few sentences, marked Conversation; nothing was looked up, with the buttons Look it up and Forget this">
</picture>
<br><sub><b>Conversation.</b> A remark gets a reply, not a web search, and the reply says that nothing was looked up. Example reply. <a href="docs/guide/CONVERSATION.md">Talking with your Neuro agent</a>.</sub>
</p>

<table>
<tr>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-research-dark.png">
  <img src="docs/assets/screenshots/console-research-light.png" alt="Owner console, Research: a header with only the brain emblem and the menu button; the heading Research with Refresh; the Presence entity in a column on the left, holding a page and reading it, with the words Reading sources; beside it the finished report of the question Is it true that the Zephyr compiler version 4.2.0 was released?, marked Live and Check a claim, with a model-written answer whose sentences carry citations and the claim state C1: Supported; at the bottom the ask box (the field Ask anything…, a microphone icon and Send), and above it the bubble, folded to one row: Completed with that question, a small icon and Open">
</picture>
<br><b>Research.</b> The answer with its citations and each claim's verification state, how far to trust it, and the entity beside the work.
</td>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/voice-dark.png">
  <img src="docs/assets/screenshots/voice-light.png" alt="The console's Presence page in voice mode: at the top right the chip Microphone on; the Presence entity large in the middle, holding one round thing on top of another, with the word Listening; under it the bubble with the words being spoken, Does memory depend on sleep, or does sleep depend on, in grey italics because they are not final yet; at the bottom the ask box, its microphone icon drawn as live">
</picture>
<br><b>Voice.</b> Your words appear in the bubble as you speak, grey until they are final. The same research path answers, and every reply says how it was made.
</td>
</tr>
<tr>
<td valign="top" align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/pocket-phone-dark.png">
  <img src="docs/assets/screenshots/pocket-phone-light.png" width="300" alt="Pocket on a phone, the Presence page: the brain emblem and the menu button at the top, the Presence entity large in the middle, a soft body by itself, with the words Present and ready, and under it the bubble with the question Which Python versions does the latest NumPy support?, the short answer NumPy 2.1.0 supports Python versions 3.10 to 3.13 and a small icon to unfold it; at the bottom the ask box (the field Ask anything…, a microphone icon and Send)">
</picture>
<br><b>Pocket on a phone.</b> The answer in the bubble under the entity, the same ask box in thumb reach.
</td>
<td valign="top" align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/pocket-tablet-dark.png">
  <img src="docs/assets/screenshots/pocket-tablet-light.png" width="440" alt="Pocket on a tablet, the Presence page: the Presence entity large, with the words Present and ready, and under it the bubble unfolded at its top: the question When does the Northgate library open on Sundays?, the reply The Northgate library opens at 11:00 on Sundays., how far to trust it (3 sources read, 3 cited, no disagreement found), Limits of this research are stated, and the links Sources, Evidence, Limits and uncertainties and How this was made; below them the bubble fades out where it scrolls further; at the bottom the ask box (Ask anything…, a microphone icon and Send)">
</picture>
<br><b>Pocket on a tablet.</b> One tap on the bubble's icon unfolds how far to trust the answer, its sources and how it was made.
</td>
</tr>
</table>

How the interface works, screen by screen: [the interface](docs/guide/INTERFACE.md).

## One connectome, ten dimensions

Each row is one dimension of the same individual, checked against the code; the full register, with every capability, its status and where it lives, is **[Capabilities and their status](docs/CAPABILITIES.md)**.

**On**: in the standard install · **When allowed**: on once you allow a place, or off until you turn it on · **Early**: a preview you can try; expect it to miss often · **Experimental**: built, kept off by default · **Groundwork**: the base for what comes next

| Dimension | Status | What your Neuro agent does |
|---|---|---|
| **Cognition** | On | An executive weighs whether to act, observe, ask, test or defer, and says why (`nsf decide`; research and actions are dispatched without it). Your own model picks the kind of research a typed question needs; hypotheses carry testable predictions, and a failed one names its cause; what-if runs on a private copy, with exact arithmetic on a task's own figures. |
| **Memory and knowledge** | On | One SQLite file holds beliefs, evidence, knowledge, skills and history. Claims are verified across independent sources; knowledge enters only when you accept it; memory by meaning finds a fact from a paraphrase; forgetting goes through every record made from what you forget. Projects keep work apart ("for project X: …"); "Pick up where we stopped" answers from your records with where the work stands, and "What changed?" with the earlier conclusion, the fact that changed and its source; a correction marks what was built on it. |
| **Discovery** | On | It researches on its own under a daily cap, choosing what to look into by expected information gain, through a self-hosted search engine and structured scholarly and software sources. [Web Cortex](docs/guide/WEB_CORTEX.md) |
| **The nervous system** | When allowed, early | Thought reaching the world: it perceives a place you granted, plans, acts, observes and verifies, with a recovery ladder when a step fails, one check on every action and one command that stops them all. [Acting in places you allow](docs/guide/ACTING.md) |
| **Perception and interaction** | When allowed | Folders and six closed command families in a sandbox, a headless browser of its own, MCP servers and HTTP services, Android apps; a local vision model for web and phone screens (in the standard install, started only when a step needs it); speech in and out (on in the standard install); files read in a guarded process and results made in the form that fits. |
| **Procedural intelligence** | When allowed | Several verified episodes of a task become a skill, tried in trials and promoted by you; a promoted skill's steps run without a model call. |
| **The entity and its devices** | On | One Presence entity and one ask box on the console, Pocket on phones and tablets (families that share questions, an offline outbox, push; your own phones can follow your console's work, read only), and voice; signed research nodes that can hand work off. **Conversation:** with the local answer model, what is not a question about the world is answered in conversation, marked as not looked up; a disputed point is weighed apart from who disputes it; it learns each person's preferred manner from what they say and from what recurs, never from how long they stay. [Guide](docs/guide/CONVERSATION.md) · [How it works](docs/dialogue/README.md) |
| **Trust and observability** | On | An evidence guard on every research answer, decision and action traces, provenance on what it keeps, a token ledger without prompt text, `nsf doctor`, loopback services and sandboxed units. Most questions it asks before going ahead can be skipped from then on, by you only; the record says so. Two are always asked: a monitor a phone proposes, and continuing an action that was cut off. [Privacy and trust](docs/guide/PRIVACY.md) · [Approvals](docs/guide/APPROVALS.md) |
| **Learning** | On | Your Neuro agent learns from how you use it, by itself and within fixed limits. You can open what it has learned, and undo it. [Sleep](docs/guide/SLEEP.md) and [Foresight](docs/guide/FORESIGHT.md) say how it looks back on a day and compares what it expected with what happened. |
| **Distributed embodiment** | Groundwork | A signed device mesh that hands single operations to other devices and shares skills with them, within one machine today; control of desktop applications is being prepared. |

## Get started

**[Get NeuroSF](https://morohn.github.io/neuroscifi/get/)**, download the installer for your machine, open it, and follow the window:

1. **Download** the installer: Linux, or Mac (beta). Windows is not supported yet.
2. **Open it.** Linux: open the zip, then right-click **Install-NeuroSF** and choose **Run as a Program** (GNOME's Files; in KDE's Dolphin, double-click it and choose **Launch**). Mac: open the zip and double-click **Install-NeuroSF**; the first time, macOS may refuse an installer Apple has not notarized: **System Settings › Privacy & Security › Open Anyway**.
3. **The window sets everything up.** It looks at your machine, recommends an install and says why, and asks before it changes anything. The core install takes a few minutes (about 400 MB on disk); the standard install, recommended on a DGX Spark, downloads about 94 GB; setup shows the size and asks first. Folders you allow are managed under System, Allowed places, and a phone stays paired until you unpair it.
4. **Say hello.** The window shows your Neuro agent's first answer (`nsf check`), then the console opens in your browser (`nsf start`). Keep the window open while you use it: closing it stops your Neuro agent.
5. **Add your phone.** In the console's menu (`Ctrl K`), choose **Add a phone** and scan two codes: the first lets the phone trust your machine, the second pairs it. Ask on the phone; follow the question on a tablet.

Opening the installer again is safe: it continues where it stopped and keeps what you have. To remove NeuroSciFi, open it again and choose **Remove it** (or `nsf uninstall`); your Neuro agent's memory, settings and keys stay unless you remove everything: **[Removing NeuroSciFi](docs/guide/INSTALL.md#removing-neuroscifi)**. Setup installs everything your Neuro agent uses on your machine, the vision model included; the vision model starts only when a step needs it. Every step, the installer's options, the manual path from a clone, and exploring without a phone: **[Install and first run](docs/guide/INSTALL.md)**. To let it act, allow one place: `nsf nervous grant files ~/Documents/inbox --up-to persistent`.

<details>
<summary><b>In a terminal, over SSH, or from a clone by hand</b></summary>

The same installer, in one command:

```sh
curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh
```

To look before anything changes, add `-s -- --check`; `--core`, `--standard`, `--without NAME`, `--dir DIR` and `--yes` work the same way. To read the script first, download it with `curl -fsSLo install.sh https://morohn.github.io/neuroscifi/install.sh` and run it with `sh install.sh`; the guided page shows its sha256 and the downloads'.

From a clone, by hand:

```sh
git clone https://github.com/MoRohn/neuroscifi.git && cd neuroscifi
uv venv .venv -p 3.12 && uv pip install -e '.[web,crypto]' && . .venv/bin/activate
nsf setup     # once; it says what it will download before it starts
nsf check     # is it ready for its first question?
nsf start     # the console opens in your browser
```

</details>

## Supported environments

| Machine | Today |
|---|---|
| **NVIDIA DGX Spark** (GB10, Linux aarch64) | **Supported, and recommended.** The reference machine. The standard install: NeuroSciFi with its four services (search, the local model, memory by meaning, voice) and the vision model. |
| **Apple Mac Studio** (Apple silicon) | **Beta**, without a guarantee: the core install (the individual, the console, Pocket and text research) is tested on a virtual Mac, not yet on a real Mac Studio. If you already run Ollama or LM Studio, `nsf setup` finds it and lets it write the answers. Each service can be added, also as a beta, with `nsf setup --with NAME`: [`memory`](docs/platform/MACOS_MEMORY.md), [`search`](docs/platform/MACOS_SEARCH.md), [`voice`](docs/platform/MACOS_ASR.md), [`model`](docs/platform/MACOS_MODEL.md) (96 GiB of memory and about 95 GB of free disk) and [`vision`](docs/platform/MACOS_VISION.md) (36 GiB of memory and about 32 GB of free disk). Other Macs with Apple silicon can take the same beta; Intel Macs are not supported. |
| **Another 64-bit Linux computer** (x86_64 or aarch64) | The core install: the individual, the console, Pocket and text research. No GPU and no Docker needed, and the installer brings Python itself. With an NVIDIA GPU you can try the standard install with `--standard`; it is made for the DGX Spark, and the local model alone needs about 44 GiB of the GPU's memory. |

The standard install needs about 62 GiB of memory and downloads about 94 GB the first time. Pocket needs a phone on the same network. Everything in detail: **[Requirements](docs/guide/REQUIREMENTS.md)** and **[Included services](docs/guide/SERVICES.md)**.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture/neuroscifi-architecture-dark.svg">
  <img src="docs/assets/architecture/neuroscifi-architecture-light.svg" width="100%"
       alt="NeuroSciFi architecture, drawn over a faint NeuroSciFi brain icon. On the left, the clients where you ask: Pocket, every screen with the Presence entity and one ask box, the console, nsf and MCP, voice, and your files. In the middle, one host, your machine: the parts that receive each question, research on its own (on) and Sleep (off), one orchestrator, Web Cortex, the inference gateway and evidence guard, knowledge evolution, the individual with the resource scheduler and MCS beside it, Files in, results out, and the services that listen on loopback only. On the right, the external services, which receive only screened queries, page fetches and empty pushes">
</picture>

Conversation is answered by the local model and marked as not looked up. Every question about the world, typed, spoken or from a phone, reaches **one orchestrator** with one privacy screen and one set of budgets. **Web Cortex** finds and reads sources and tests each claim against independent ones; only verified evidence reaches the **inference gateway**, where the local model writes and the **evidence guard** checks every sentence. What becomes knowledge waits for your yes, and everything lives in **the individual**, one file on your machine. Beside it sit the resource scheduler, the nervous system under your grants, and Sleep, MCS and foresight, all off until you turn them on.

The numbered walk through the picture: [Architecture, step by step](docs/guide/ARCHITECTURE_TOUR.md). Full design: [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) and [Architectural decisions](docs/architecture/ARCHITECTURAL_DECISIONS.md).

## Evidence

| What is checked | Result |
|---|---|
| Automated tests | More than 20,000, run on every push |
| Browser tests, with an accessibility check | More than 900 |
| Reproduction of the research analyses | 8 of 8 within tolerance |
| Answer guard differential | 1,937 inputs, 0 unexplained differences |
| Acceptance scenarios | 7 of 7 |

Results, commands and what each gate covers: [Testing and verification](docs/guide/TESTING.md). The 34-page [architecture brief](NeuroSciFi_Architecture.pdf) (editable as [`Architecture.md`](Architecture.md)) covers the research behind it; to rerun it, see [Reproduce the research](docs/guide/REPRODUCE.md).

## Documentation

| Start here | |
|---|---|
| [The guide](docs/guide/README.md) | Install, services, the interface, Pocket, Sleep, files, acting, foresight, privacy, archives, testing |
| [Capabilities and their status](docs/CAPABILITIES.md) | Everything it can do, and what is on, off, experimental or groundwork |
| [Where each programme stands](docs/README.md) | Design, status and measurements of every part: the nervous system, learning, Sleep, conversation, Presence and more |
| [The website](https://morohn.github.io/neuroscifi/) | Meet your Neuro agent ([its source](site/), [how it is built](docs/site/README.md)) |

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
