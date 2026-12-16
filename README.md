<div align="center">

<img src="docs/assets/brand/neuroscifi-banner.svg" alt="NeuroSciFi" width="100%">

<br>

**One developing artificial connectome.**<br>
A local-first AI agent that lives on your own machine, researches with cited evidence,<br>
acts only where you allow it, and shows you what it is really doing.

<br>

[![Website](https://img.shields.io/badge/website-morohn.github.io%2Fneuroscifi-3A3437)](https://morohn.github.io/neuroscifi/)
[![CI](https://img.shields.io/github/actions/workflow/status/MoRohn/neuroscifi/ci.yml?branch=main&label=CI&color=3A3437)](https://github.com/MoRohn/neuroscifi/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-1.0.0-3A3437)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0--or--later-3A3437)](LICENSE)
![Python](https://img.shields.io/badge/python-3.12-3A3437?logo=python&logoColor=white)

**[Website](https://morohn.github.io/neuroscifi/)** · **[What it is](#what-it-is)** · **[Capabilities](#one-connectome-ten-dimensions)** · **[Get started](#get-started)** · **[Architecture](#architecture)** · **[Documentation](docs/README.md)**

</div>

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/hero-dark.png">
  <img src="docs/assets/screenshots/hero-light.png" width="100%" alt="NeuroSciFi on a desktop console, a tablet and a phone, each header showing only the brain emblem and the menu button, and each screen ending in the same ask box: the field Ask anything…, a microphone icon and a Send arrow. The Presence entity is large on each, in three different states. On the console it has taken the form of a conversation, and the bubble under it holds the remark My garden and my work pull against each other this spring., your Neuro agent's reply and the words Conversation; nothing was looked up. On the tablet it is reading sources for the question When does the Northgate library open on Sundays?, with the progress in the bubble. On the phone it is calm again, over the question Which Python versions does the latest NumPy support? and the short answer NumPy 2.1.0 supports Python versions 3.10 to 3.13.">
</picture>
<br><sub>Your Neuro agent in three states: in conversation on the console, reading sources on a tablet, done on a phone. Under the entity, one bubble holds what you said and the reply. Taken from scratch instances.</sub>
</div>

## What it is

NeuroSciFi is an AI agent that lives on your own machine as **one individual**: its beliefs, evidence, knowledge, skills and history are kept in one file, and every way of reaching it (the console, your phone, your voice, the command line) reaches the same one. We call it *your Neuro agent*.

It is not a chat window over a model. Thinking, acting, sensing and learning are one loop through the same individual, and every turn of that loop leaves a record you can read: **cognition → action → experience → learning → consolidation → evolution**, around one developing artificial connectome.

- **It lives here.** Everything runs on your machine: its services listen on loopback only, and Pocket's bridge on your own network. What goes out is privacy-screened searches, page fetches, empty push notifications, and what you allow it to do in places you grant.
- **Evidence before eloquence.** Research is read from sources, checked against independent ones and kept as dated, cited claims. A local model may write the answer; a deterministic guard checks every sentence's citations, numbers and claim states before you see it.
- **It acts only where you allow it.** The artificial nervous system acts in places you grant (a folder, a site, a service, an Android app), up to a level of risk you set, and calls a task *checked* only when the result has been read back through an independent channel.
- **You can just talk.** Say something about your day, an idea or a piece of work, and it answers in conversation; ask about the world, and it researches with sources. It learns how you like to be talked to, not to agree with you. [Talking with it](docs/guide/CONVERSATION.md)
- **No knowledge, skill or change to itself without your yes.** They are proposed; you adopt them. The one thing it picks up by itself is how you like to be talked to: *How we talk* shows what and why, and you can refuse it, switch it off or start over. Learning mechanisms that would change how it decides stay off until they show a gain.
- **It shows you what it is doing.** The Presence entity, its figure on every screen, moves only for what your Neuro agent is really doing, never an invented mood, and takes its shape from what the two of you are talking about.

## See it

<table>
<tr>
<td width="50%" valign="top" align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/entity-alive-dark.webp">
  <img src="docs/assets/screenshots/entity-alive-light.webp" width="360" alt="The Presence entity, one soft body that keeps changing its form, through fourteen states, each named under it: present, listening, thinking, searching, reading sources, found something, ideas, asking you, acting, checking, exploring, answering, finished and resting">
</picture>
<br><b>It moves with what it does.</b> One body that flows, parts and gathers with your Neuro agent's work, here through fourteen states. <a href="docs/presence/MORPHOGENESIS.md">The living body</a>
</td>
<td width="50%" valign="top" align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/entity-talk-dark.webp">
  <img src="docs/assets/screenshots/entity-talk-light.webp" width="360" alt="The Presence entity while a short conversation is told to it, each line under the figure: two separate parts at Theory and experiment pull against each other, one part resting on the other at They are opposed, and yet theory needs experiment, one body at So theory and experiment belong together, a body opened around a part inside it at the seed sits inside the fruit, one part above another at the conductor leads the orchestra, and two parts far apart at the moon has nothing to do with the price">
</picture>
<br><b>Its shape follows what you talk about.</b> Ideas become parts of the body; opposed, joined, resting on or inside each other, they lie differently. No person has judged yet whether it can be read. <a href="docs/presence/SEMANTIC_FORM.md">Design and results</a>
</td>
</tr>
</table>

<p align="center"><sub>Both are drawn by the production renderer; a test harness sets the states and says the lines. The <a href="https://morohn.github.io/neuroscifi/">website</a> draws the same body live.</sub></p>

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-talk-dark.webp">
  <img src="docs/assets/screenshots/console-talk-light.webp" width="100%" alt="The console after the remark My garden and my work pull against each other this spring.: the Presence entity large in the middle, its body shaped by what was said, and above the Ask anything field one bubble with the remark and the reply in a few sentences, marked Conversation; nothing was looked up, with the buttons Look it up and Forget this">
</picture>
<br><sub><b>Conversation.</b> A remark gets a reply, not a web search, and the reply says that nothing was looked up. Here a stand-in model answers. <a href="docs/guide/CONVERSATION.md">Talking with your Neuro agent</a>.</sub>
</p>

<table>
<tr>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-research-dark.png">
  <img src="docs/assets/screenshots/console-research-light.png" alt="Owner console, Research: a header with only the brain emblem and the menu button; the heading Research with Refresh; the Presence entity in a column on the left, its body in motion, with the words Reading sources; beside it the finished report of the question Is it true that the Zephyr compiler version 4.2.0 was released?, marked Live and Check a claim, with a model-written answer whose sentences carry citations and the claim state C1: Supported; at the bottom the ask box (the field Ask anything…, a microphone icon and Send), and above it the bubble, folded to one row: Completed with that question, a small icon and Open">
</picture>
<br><b>Research.</b> The answer with its citations and each claim's verification state, how far to trust it, and the entity beside the work.
</td>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/voice-dark.png">
  <img src="docs/assets/screenshots/voice-light.png" alt="The console's Presence page in voice mode: at the top right the chip Microphone on; the Presence entity large in the middle, its body in motion, with the word Listening; under it the bubble with the words being spoken, Does memory depend on sleep, or does sleep depend on, in grey italics because they are not final yet; at the bottom the ask box, its microphone icon drawn as live">
</picture>
<br><b>Voice.</b> Your words appear in the bubble as you speak, grey until they are final. The same research path answers, and every reply says how it was made.
</td>
</tr>
<tr>
<td valign="top" align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/pocket-phone-dark.png">
  <img src="docs/assets/screenshots/pocket-phone-light.png" width="300" alt="Pocket on a phone, the Presence page: the brain emblem and the menu button at the top, the Presence entity large in the middle, its body in motion, with the words Present and ready, and under it the bubble with the question Which Python versions does the latest NumPy support?, the short answer NumPy 2.1.0 supports Python versions 3.10 to 3.13 and a small icon to unfold it; at the bottom the ask box (the field Ask anything…, a microphone icon and Send)">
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

**On**: in the standard install · **When allowed**: on once you allow a place, or off until you turn it on · **Experimental**: built and off, no gain shown yet · **Groundwork**: built, not yet in use

| Dimension | Status | What your Neuro agent does |
|---|---|---|
| **Cognition** | On | An executive weighs whether to act, observe, ask, test or defer, and says why (`nsf decide`; research and actions are dispatched without it). Your own model picks the kind of research a typed question needs; hypotheses carry testable predictions, and a failed one names its cause; what-if runs on a private copy, with exact arithmetic on a task's own figures. |
| **Memory and knowledge** | On | One SQLite file holds beliefs, evidence, knowledge, skills and history. Claims are verified across independent sources; knowledge enters only when you accept it; memory by meaning finds a fact from a paraphrase; forgetting cascades and stays forgotten. Projects keep work apart ("for project X: …"); "Pick up where we stopped" answers from your records with where the work stands, and "What changed?" with the earlier conclusion, the fact that changed and its source; a correction marks what was built on it. |
| **Discovery** | On | It researches on its own under a daily cap, choosing what to look into by expected information gain, through a self-hosted search engine and structured scholarly and software sources. [Web Cortex](docs/guide/WEB_CORTEX.md) |
| **The nervous system** | When allowed | Thought reaching the world: it perceives a place you granted, plans, acts, observes and verifies, with a recovery ladder when a step fails, one check on every action and one command that stops them all. [Acting in places you allow](docs/guide/ACTING.md) |
| **Perception and interaction** | When allowed | Folders and six closed command families in a sandbox, a headless browser of its own, MCP servers and HTTP services, Android apps; a local vision model for web and phone screens (in the standard install, started only when a step needs it); speech in and out (on in the standard install); files read in a guarded process and results made in the form that fits. |
| **Procedural intelligence** | When allowed | Several verified episodes of a task become a skill, tried in trials and promoted by you; a promoted skill runs without a model call. |
| **The entity and its devices** | On | One Presence entity and one ask box on the console, Pocket on phones and tablets (families that share questions, an offline outbox, push; your own phones can follow your console's work, read only), and voice; signed research nodes that can hand work off. **Conversation:** with the local answer model, what is not a question about the world is answered in conversation, marked as not looked up; a disputed point is weighed apart from who disputes it; it learns each person's preferred manner from what they say and from what recurs, never from how long they stay. [Guide](docs/guide/CONVERSATION.md) · [Design and what was measured](docs/dialogue/README.md) |
| **Trust and observability** | On | An evidence guard on every answer, decision and action traces, provenance on what it keeps, a token ledger without prompt text, `nsf doctor`, loopback services and sandboxed units. Any type of question it asks before going ahead can be skipped from then on, by you only, and the record says so. [Privacy and trust](docs/guide/PRIVACY.md) · [Approvals](docs/guide/APPROVALS.md) |
| **Learning that has to prove itself** | Experimental | [Sleep](docs/guide/SLEEP.md) in a night window you choose, a recursive learning cycle that diagnoses its own failures, and the [Metaplastic Cognitive System](docs/mcs/README.md) that would tune how much each reading moves a belief: built and kept off. Sleep and the learning cycle were measured against criteria set beforehand; MCS's registered look has not been run. None has shown a gain yet. [Foresight](docs/guide/FORESIGHT.md) records what your Neuro agent expected at each decision and can learn from the outcomes which check to make first and when to pause before repeating an update: built and kept off, adopted only by you, measured on a stand-in model only ([status](docs/foresight/STATUS.md)). |
| **Distributed embodiment** | Groundwork | A signed device mesh that delegates single operations and syncs skills down to devices runs today within one machine; desktop applications (accessibility tree, keyboard) are recorded-tree groundwork. |

**Measured, plainly.** In the one live run of the 1.0 release candidate with the owner's own model (344 practice tasks on the DGX Spark, 2026-12-13), 14 to 16 % of tasks succeeded (12 to 14 % before its repairs), none was reported as checked when it was not, and learning from experience made no measurable difference; the service tasks that ran out of tokens rose from 36 to 78, so that repair, shown with stand-in models, is not shown live; these figures were measured on `a7f98150`, later repairs are proven on the stand-in only, not re-measured live ([release record](docs/release/V1_RELEASE_RECORD.md); [status](docs/nervous/STATUS.md)). Its acceptance journeys meet every check on five seeds, on a stand-in model only: journey A 24 of 24, B 18 of 18, C 13 of 13, the three on one individual 10 of 10 ([journeys](docs/release/evidence/journeys/README.md)). Not built: undo from a page (files an action removed come back with `nsf nervous trash restore`), a name you choose for your agent, dedicated hardware nodes, collective learning, the entity gliding between its places. Foresight, the learning of which check to make first, made no choice of its own in its one registered comparison (2026-12-14, a stand-in model, development, exploratory, not evidence): the full loop and its fixed rules alone both checked 155 of 272 tasks against 147 for today's product, with no false verification, so the 2.9 points came from fixed rules and none from learning ([status](docs/foresight/STATUS.md)).

## Get started

**[Get NeuroSF](https://morohn.github.io/neuroscifi/get/)**, download the installer for your machine, open it, and follow the window:

1. **Download** the installer: Linux, or Mac (beta, "Beta only on Mac Studio"). Nothing installs on Windows yet.
2. **Open it.** Linux: open the zip, then right-click **Install-NeuroSF** and choose **Run as a Program** (GNOME's Files; in KDE's Dolphin, double-click it and choose **Launch**). Mac: open the zip and double-click **Install-NeuroSF**; the first time, macOS may refuse an installer Apple has not notarized: **System Settings › Privacy & Security › Open Anyway**.
3. **The window sets everything up.** It looks at your machine, recommends an install and says why, and asks before it changes anything. The core install takes a few minutes; the standard install (recommended on a DGX Spark) downloads about 94 GB, and setup shows the size and asks first.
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
| **NVIDIA DGX Spark** (GB10, Linux aarch64) | **Supported.** The reference machine: built, measured and tested on it. The only machine the installer recommends the standard install on: NeuroSciFi, with its four services (search, the local model, memory by meaning, voice) in Docker with NVIDIA CDI. |
| **Apple Mac Studio** (Apple silicon) | **Beta only on Mac Studio: built for it; not yet verified on a real Mac Studio; no guarantee.** The one-command install takes the core install on a Mac with Apple silicon (another Apple-silicon Mac is untested beyond it; an Intel Mac is refused): the individual, the console, Pocket and text research, with answers written by a local model server you already run (Ollama or LM Studio, picked up by `nsf setup`; nothing is installed for it), else extractive. Memory by meaning runs on a Mac too, as a beta you add with `nsf setup --with memory`: on Apple's GPU where it works under its sandbox, else on the processor, with less memory on a smaller Mac; its scores are not yet measured against the Spark's. The local model runs on a Mac too, on one with at least 96 GiB of memory, as a beta you add with `nsf setup --with model`: the Spark's model, Qwen3-30B-A3B-Instruct-2507, as an 8-bit file your Mac makes itself from Qwen's own weights with a pinned converter (about 61 GB to download, about 95 GB of free disk at the peak, an estimated 1 to 3 hours; 32.5 GB once made), served by llama.cpp built on your Mac from pinned source, meant to run on Apple's GPU (not yet seen working under its sandbox; `NSF_LLAMA_METAL=0` in `~/.config/neuroscifi/inference/vllm.env` is the manual way back to the processor); it has not run on a real Mac, its answers and speed are not measured against the Spark's, and the file your Mac makes is checked against your Mac's own first conversion, not yet against an independent one ([how it runs](docs/platform/MACOS_MODEL.md)). A second way to run the same file is there too, only if you choose it: vLLM with its Metal plugin (vllm-metal 0.35.0, beta, on Apple's GPU only, from wheels pinned by sha256), with `nsf setup --with model --model-provider vllm-metal`; it has not run on a real Mac either. The vision model runs on a Mac too, on one with at least 36 GiB of memory, as a beta you add with `nsf setup --with vision`: the Spark's vision model, Holo-3.1-9B, as two files your Mac makes itself from H Company's own weights with the same pinned converter (its language part as an 8-bit file and its image part as a 16-bit file; about 19 GB to download, about 32 GB of free disk at the peak, an estimated 30 to 60 minutes; 10.4 GB once made), served by llama.cpp built on your Mac, meant to run on Apple's GPU (not yet seen working under its sandbox); unlike the Spark's, it runs while you are logged in instead of starting when a step needs it; it has not run on a real Mac, and where it points on a screen and its speed are not measured against the Spark's ([how it runs](docs/platform/MACOS_VISION.md)). The search engine runs on a Mac too, as a beta you add with `nsf setup --with search`: the Spark's own pinned SearXNG image with the same settings, in a small Linux virtual machine (Colima and Lima downloaded from their publishers and checked by sha256; no Homebrew, no administrator step; about 0.8 GB to download). It turns on only once a check on your Mac shows that it cannot reach your Mac's own services (control M7); until then it says blocked ([how it runs](docs/platform/MACOS_SEARCH.md)). Voice runs on a Mac too, as a beta you add with `nsf setup --with voice`, in two parts: speech recognition, whisper.cpp built on your Mac from pinned source (it needs Apple's Command Line Tools, and setup says so if they are missing), on the processor ([how it runs](docs/platform/MACOS_ASR.md)); and speech synthesis, the same Kokoro server and voices as the Spark's, on Apple's GPU where it works under its sandbox and else on the processor, with no Homebrew (about 0.6 GB more to download; [how it runs](docs/platform/MACOS_TTS.md)). Their speed, accuracy and sound are not measured against the Spark's. Run on GitHub's Apple-silicon macOS runner, not on a Mac Studio ([what was tested, and what a Mac does not protect as Linux does](docs/install/VALIDATION.md#mac-beta)). |
| **Another 64-bit Linux computer** (x86_64 or aarch64) | The core install (the installer recommends it on every computer but a DGX Spark that can run the services; `--core` asks for it): the individual, the console, Pocket and text research, with each service's labelled fallback; no GPU, no Docker. The installer brings Python 3.12 itself (through `uv`); it was run from scratch on Ubuntu 24.04 and Debian 12 ([what was tested](docs/install/VALIDATION.md)). With an NVIDIA GPU, `--standard` tries the standard install: not run or measured there; the local model alone needs about 44 GiB of the GPU's memory. |

<!-- The Mac Studio row states a fact as of 2026-12-11 (owner directive of that day: "Beta only on Mac Studio"; re-checked with the capability register, docs/CAPABILITIES.md): the core install runs on macOS on Apple silicon, validated on GitHub's macos-26 runner (.github/workflows/mac-install.yml); nothing has run on a real Mac Studio; the vision model (mac-vision, 2026-12-13) installs with `nsf setup --with vision` on a Mac with 36 GiB or more, and only a tiny random-weights model of its architecture was run (.github/workflows/macos-vision.yml); the local model (MS-24b, MS-23, 2026-12-12) installs with `nsf setup --with model` on a Mac with 96 GiB or more, and only a tiny random-weights model of its architecture was run, on GitHub's macos-26 runner on the processor (.github/workflows/macos-model.yml): the real 8-bit file has never been made or run; the search engine (MS-19, 2026-12-12) installs with `nsf setup --with search` in a Colima virtual machine and stays blocked until the control M7 passes on the Mac: GitHub's macos-26 runner cannot start the virtual machine (no nested virtualization), so nothing of it has started on a Mac yet (.github/workflows/macos-search.yml); speech recognition (MS-21) installs with `nsf setup --with voice` and ran end to end on GitHub's macos-26 runner on the processor (.github/workflows/macos-asr.yml). Memory by meaning (MS-20, 2026-12-12) installs on macOS with `nsf setup --with memory` and was run end to end on GitHub's macos-26 runner on the processor (no GPU there), .github/workflows/macos-memory.yml. Maintainer note: when it has run on a real Mac Studio, record it in docs/install/VALIDATION.md and change "not yet verified on a real Mac Studio" by hand. -->

The standard install holds about 54 GiB of memory (the installer looks for 62 GiB) while all four services run and downloads about 94 GB the first time, the vision model included (DGX Spark figures). Pocket needs a phone on the same network; the browser tests run in Chromium. Every figure: **[Requirements](docs/guide/REQUIREMENTS.md)** and **[Included services](docs/guide/SERVICES.md)**.

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture/neuroscifi-architecture-dark.svg">
  <img src="docs/assets/architecture/neuroscifi-architecture-light.svg" width="100%"
       alt="NeuroSciFi architecture, drawn over a faint NeuroSciFi brain icon. On the left, the clients where you ask: Pocket, every screen with the Presence entity and one ask box, the console, nsf and MCP, voice, and your files. In the middle, one host, your machine: the parts that receive each question, research on its own (on) and Sleep (off), one orchestrator, Web Cortex, the inference gateway and evidence guard, knowledge evolution, the individual with the resource scheduler and MCS beside it, Files in, results out, and the services that listen on loopback only. On the right, the external services, which receive only screened queries, page fetches and empty pushes">
</picture>

Conversation is answered by the local model and marked as not looked up. Every question about the world, typed, spoken or from a phone, reaches **one orchestrator** with one privacy screen and one set of budgets. **Web Cortex** finds and reads sources and tests each claim against independent ones; only verified evidence reaches the **inference gateway**, where the local model writes and the **evidence guard** checks every sentence. What becomes knowledge waits for your yes, and everything lives in **the individual**, one file on your machine. Beside it sit the resource scheduler, the nervous system under your grants, and Sleep, MCS and foresight, all off until you turn them on.

The numbered walk through the picture: [Architecture, step by step](docs/guide/ARCHITECTURE_TOUR.md). Full design: [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) and [Architectural decisions](docs/architecture/ARCHITECTURAL_DECISIONS.md).

## Evidence

| Gate | Result |
|---|---|
| Quality gate (`bash scripts/check.sh`) | **20,772 tests** collected on 2026-12-15 (with conversation, the living body, foresight, its repairs, D-P5 and its review fixes); CI runs them as jobs side by side on every push |
| Browser end-to-end (`tests/e2e`, Chromium, with an accessibility check) | **903 tests** collected on 2026-12-13; not run in WebKit |
| Reproduction of the research analyses | 8 of 8 within tolerance |
| Answer guard differential | 1,937 inputs, 0 unexplained differences |
| Acceptance scenarios | 7 of 7 |

Results, commands and what each gate covers: [Testing and verification](docs/guide/TESTING.md). The 34-page [architecture brief](NeuroSciFi_Architecture.pdf) (editable as [`Architecture.md`](Architecture.md)) covers the research behind it; to rerun it, see [Reproduce the research](docs/guide/REPRODUCE.md).

## Documentation

| Start here | |
|---|---|
| [The guide](docs/guide/README.md) | Install, services, the interface, Pocket, Sleep, files, acting, foresight, privacy, archives, testing |
| [Capabilities and their status](docs/CAPABILITIES.md) | Everything it can do, checked against the code, with what is on, off, experimental or groundwork |
| [Where each programme stands](docs/README.md) | The nervous system, learning, Sleep, MCS, foresight, Presence, OMNIMIND: status, limitations and evidence |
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
