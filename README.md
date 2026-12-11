<div align="center">

<img src="docs/assets/brand/neuroscifi-banner.svg" alt="NeuroSciFi" width="100%">

<br>

[![CI](https://img.shields.io/github/actions/workflow/status/MoRohn/neuroscifi/ci.yml?branch=main&label=CI&color=3A3437)](https://github.com/MoRohn/neuroscifi/actions/workflows/ci.yml)
![Version](https://img.shields.io/badge/version-0.7.0-3A3437)
[![License: AGPL v3](https://img.shields.io/badge/license-AGPL--3.0--or--later-3A3437)](LICENSE)
![Python](https://img.shields.io/badge/python-3.12-3A3437?logo=python&logoColor=white)
![Tests](https://img.shields.io/badge/tests-18335%20collected-3A3437)
![Browser](https://img.shields.io/badge/browser%20e2e-810%20collected-3A3437)
![Acceptance](https://img.shields.io/badge/acceptance-7%2F7-3A3437)
![Reproduction](https://img.shields.io/badge/reproduction-8%2F8%20within%20tolerance-3A3437)

**[Overview](#overview)** · **[See it](#see-it-in-action)** · **[Architecture](#architecture)** · **[Requirements](#requirements)** · **[Quick start](#quick-start)** · **[Included services](#included-services)** · **[Sleep](#sleep)** · **[Files in, results out](#files-in-results-out-project-omnimind)** · **[Privacy & trust](#privacy-security-and-trust)** · **[Testing](#testing-and-verification)** · **[Docs](#documentation)**

</div>

<div align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/hero-dark.png">
  <img src="docs/assets/screenshots/hero-light.png" width="100%" alt="NeuroSciFi on a desktop console, a tablet and a phone, each header showing only the brain emblem and the menu button, and each screen ending in the same ask box: the field Ask anything…, a microphone icon and a Send arrow. On the console nothing has been asked yet: the Presence entity rests in the middle of an otherwise empty page, with the word Resting. On the tablet, Pocket's Research page: the entity in a band under the header, reading a book, with the words Reading sources; the questions from the linked devices, one being read at step 2 of 4 and one completed; the report card of the question being read, which says the report appears when your Neuro agent finishes; and above the ask box the line Reading, 2 of 4, with Details, Open and Cancel research. On the phone, Pocket's Presence page: the entity large beside a mountain with a raised flag and the word Finished, and above the ask box the line Completed with Details and Open.">
</picture>
<br><sub>The entity on a console, a tablet and a phone at three different moments: resting before anything is asked, reading sources, and finished. Each has the same one ask box; on the tablet and the phone the line above it follows the question. Taken from scratch instances.</sub>
</div>

---

## Overview

NeuroSciFi is a local-first, evidence-grounded cognitive architecture built around **one developing artificial connectome**. One individual lives in one SQLite file, and it is the single cognitive authority across text, voice and paired devices: a typed question, a spoken question and a question from a phone take the same path. Predictions guide action, and feedback can change a belief, a skill or the wiring itself.

Web research enters memory only as dated, cited evidence that passes verification and the owner's review. A local language model may write the answer from that evidence, and a deterministic **guard** checks every sentence's citations, numbers and claim states before it is shown. The core needs no pretrained model, no GPU service and no cloud service. The standard install adds four services beside it, the search engine, the local model, memory by meaning and voice; they run in Docker on the same host (the computer that runs NeuroSciFi, called *the host* or *your machine* below; [Requirements](#requirements) names the machines) and listen on loopback only, and `nsf setup --core` leaves them out. It is built, measured and tested on an NVIDIA DGX Spark; a second reference machine, the Apple Mac Studio, is being built and has not yet run on one ([Requirements](#requirements)).

| Capability | What it does |
|---|---|
| 🧠 **One individual, one file** | Beliefs, evidence, epochs, graphs, knowledge, transcripts and checkpoints in one SQLite file. It decides whether to *act, observe, ask, test a reference or defer*, and says why. Expired learning events stay as compact readings, so beliefs outlive their raw events. |
| 🔁 **Scoped relearning** | Detects a silent sensor change, asks about that scope, and relearns only what changed. Questions to the owner follow a rolling weekly budget. |
| 🕸️ **Executable connectome** | Graphs are learned, evaluated and promoted through an immutable-rule gate, recalled per context and rolled back. A graph no better than no graph is never promoted. |
| 🌐 **Governed web research** | On in the standard install: `nsf setup` turns it on, and `nsf web config --disable` turns it off. Discovery through a self-hosted, digest-pinned SearXNG with an honest User-Agent, structured APIs (arXiv, OpenAlex, Crossref, PubMed, PyPI, npm, OSV, GitHub, Wikipedia) and, with a key, the Brave Search API. Pages are read four at a time, and a cancel, web-off or deny is honoured before every request. Web text never edits a belief, graph or weight. |
| ✅ **Claim verification** | 8 claim categories and 6 states (`supported`, `disputed`, `conflicting`, `insufficient`, `temporally_unresolved`, `not_evaluated`). Syndicated copies count once; a subject with two senses is read and listed, never mixed. |
| 🧩 **Evidence-bound answers** | A local model behind an OpenAI-compatible gateway writes from verified evidence only. The guard checks citations, claim states, numbers and units, coverage, exceptions and conditions, who did what, and hidden characters; it refuses what it cannot confirm. Without a model, a labelled extractive answer is shown. |
| 📈 **Knowledge evolution** | Versioned knowledge, hypotheses with testable predictions and calibration. A contradiction stated in other words is found and put to the owner, never decided. The owner accepts every knowledge item; model weights never change. |
| 🤖 **Controlled autonomy** | On in the standard install: `nsf setup` turns it on with a recorded owner enable, under its own daily budget, and `nsf web autonomy disable` turns it off (`nsf setup --no-autonomy` leaves it off from the start). Research is chosen from stored records by expected information gain; how past forecasts fared only orders it. |
| 🌙 **Sleep** | Off until you turn it on. In a night window you choose, your Neuro agent looks back, tidies its records, researches only what research on its own already admits (within the same daily allowance), notes follow-ups and writes a report for the morning. Each cycle has a fixed budget, sleep makes no model call of its own, nothing is applied by itself, and it gives way to you. It has not been shown to make your Neuro agent better ([below](#sleep)). |
| 🎙️ **Voice Cortex** | Whisper and Kokoro behind a bridge in which your machine stays the authority. Three modes, barge-in, one capturing device at a time, and a **Voice check** for your own hardware. |
| ✳️ **Presence Cortex** | A minimal, abstract, physics-driven entity at the centre of every view: large on the Presence page, beside or above the work on a work page, small in the header elsewhere. It is one figure that is never rebuilt, and its light, geometry and motion follow what your Neuro agent is really doing and its surroundings, never invented activity. In each of its twelve activities it is drawn as itself using that activity's object (wearing headphones, reading a book, at a laptop, looking through a telescope), its eyes turned toward the object; only the smallest size (28 px or less, as in Pocket's header) draws the object alone. When it changes activity, the parts that stay the same keep their motion, and what it wears or holds moves with it. It reacts to what really happened with at most one small movement at a time, each tied to an event the page can show: a nod when your question is taken on (after typing, mostly its dip shows, because the body is still coming back from the ask box), a small lift at each new stage, a lean when a question waits for you, a step left and right when a question cannot be sent, a widening sink when a task finishes and a still hold when one fails, a slow sink when it rests, eyes opening with a stretch when it stops resting or the connection comes back, and a blink and a still hold when you speak over a spoken answer. While you type, its eyes and then its body turn toward the ask box. The details panel names the last movement and why. None of them stands for a feeling or shows thinking; with reduced motion none plays. On every frame its eyes keep clear of its outline. |
| 📱 **Pocket** | A mobile-first web app over HTTPS with a private CA. Devices pair with one-use codes into families that share research; a question written while your machine is out of reach waits on the device and is sent once when it is back; opt-in **push** sends an empty notification when research finishes. |
| 🔏 **Signed research nodes** | The owner enrols a paired device after comparing key fingerprints. Nodes sign their requests and can hand off research sessions; Pocket checks the host's signature on every reply. |
| ⚖️ **Resource scheduling** | One pressure level from memory and GPU data, audio first. Opt-in idle unloading of the model, speech, search and memory services (`nsf setup --idle` sets the suggested timeouts); a reload is refused if it would not fit, and never holds a call past its timeout. |
| 🧾 **Governed forgetting** | `nsf forget` cascades through every derived record, in-memory indexes included, and a checkpoint restore replays every forget, so forgotten records do not come back. |
| 📂 **Files in, results out** | Project OMNIMIND: hand over a file and your Neuro agent says what it is and what it could read, in a guarded child process with hard limits. Ask for a result and it decides the form (a chart, a diagram, a document, a table, a sound, a solid or words), makes it, has an independent reader check the bytes, and keeps it marked "Made by NeuroSciFi, not evidence". On in the standard install: the commands work in any individual, and `nsf setup` turns on handing files over from the console page ([below](#files-in-results-out-project-omnimind)). |
| 🔬 **Measured cognitive mechanisms** | Project Cognitive Genesis: an internal-state record, a self-description with each field's source and age (`nsf self`), exact what-if and forecast commands on a private copy (`nsf imagine`), a monitoring record per research answer, knowledge premises and re-check marks. They are on by default only where they record or display; whatever would change research, answers or beliefs is off until the owner turns it on. Four waves were measured, the last two also once on withheld worlds ([overview](docs/genesis/README.md), [Wave 1](docs/genesis/WAVE1.md), [Wave 4](docs/genesis/WAVE4.md)). |
| 🧪 **Metaplastic Cognitive System** | MCS: with observation on (`nsf mcs observe on`; off by default, and it changes nothing your Neuro agent decides), change alarms, earlier-setup questions and your answers are recorded and scored against what later happened (`nsf mcs status`). Its first mechanism, which would tune how much a reading moves a belief from that scope's own record, is built and off on every individual: switching it on needs a verified, replicated result of a preregistered look, and no look has been run. No improvement is claimed ([overview](docs/mcs/README.md)). |
| 🩺 **Health checks** | `nsf doctor` checks dependencies, file modes, WAL mode, schema, integrity, free space, disk encryption and swap. |

The **[34-page architecture brief](NeuroSciFi_Architecture.pdf)** (editable as [`Architecture.md`](Architecture.md)) covers reanalyses of human brain and behavioural data, controlled simulations, CPU benchmarks, the TufaZip evaluation, the DGX Spark plan and the mobile field runtime.

## See it in action

All screenshots come from the real console and Pocket on seeded scratch instances ([how they are made](docs/assets/screenshots/README.md)) and follow your light or dark setting; the picture under the header lays three of them in drawn device frames. The interface calls the computer that runs NeuroSciFi "your machine", whichever machine it is (the menu entry **Your machine**, "Paired with your machine"), and the one you talk to "your Neuro agent"; this README quotes its words as it shows them.

**One entity, one menu.** The console and Pocket share one shell. The header holds the brain emblem (it returns to Presence), the small entity on the pages where it is not in the page itself, a chip that lights up while something needs you or a microphone, camera or sensor is on, and the menu button. The menu is compact and searchable (`Ctrl K`, `⌘ K` or `/`) and lists every page under four groups (the console): Presence, Workspace, Mind and System. There is no permanent sidebar. Every older address still opens the page that holds it. The console's Research page holds the ask box, the report and the research history; the web settings are on **Privacy and web** and provider health and the language model's state on **Overview** (both under System), and the topics your Neuro agent re-checks on a schedule have a page of their own, **Monitors** (under Mind). Research history is a quiet list, newest first: each question, then on a quieter line its state, the time it was asked (UTC), where it came from and the kind of research, then its buttons (Open, Cancel, Resume or Run again); a list that holds the newest 100 says so.

**One place to ask.** The console and Pocket have the same ask box, on Presence and on Research: a field, a microphone icon and Send, always in the same places, and nothing else. There is no kind of research to choose in the ask box. For a typed question your own model reads it and picks one: a quick lookup, a check of a claim, a comparison, a thorough look, what studies show, software facts, what changed, or keeping you informed. Simple wording rules pick instead for a spoken question, when the model is off or does not answer in time, and when the question holds private details (it is then not shown to the model) or is already being researched. On the console, the line that says your question is queued names what it picked. What happens to your question (queued, a question back to you, a refusal and what to do about it, or on a phone that it waits there until your machine can be reached) opens above the box, so the box and the entity stay where they are.

**One line for the question you follow.** While a question runs, one line by the ask box follows it, on the console and on Pocket alike: the step (for example "2 of 4"), one small mark for each page read, **Details**, **Open** and **Cancel**. It follows the question you sent, continued or resumed on that page, or the report you opened; a question from another device, a monitor or sleep never takes it over. On the console the stage's name is the entity's word while the entity shows that question; on Pocket the line names it too; either way a screen reader hears each stage once. **Details** opens in place: the stages (done, in progress, not reached), the searches and pages so far and, on the console, where the question was asked, the kind of research with why it was chosen, and the budget; on Pocket it also holds which device drives the research and its hand-off, and an offer to hand the research to this device comes up on the line by itself, with **Accept hand-off**. Where there is little room (a phone held sideways, the keyboard open, large text) the line takes one row: the step, Details and Cancel stay on it, and the marks move into Details. When the question ends, the line keeps its outcome and what you can do next (Open, Resume or Run again, Continue on Pocket) until you send another question or open another report.

**An answer in the form that fits it.** A finished report opens with its answer drawn by what kind of answer it is: for a claim you asked to check, the verdict first; for a comparison, on the console, a table with one row per aspect (an empty side says in words that the sources read say nothing about it); a short answer; findings, each with its cautions in words; or an answer from a saved copy, which says it was not checked now (on the console with **Research this on the web now**). A sentence that rests on one source says so. With the answer stand one line on how far to trust it and every caution that changes its meaning, in words; of the milder ones three are shown, and the rest wait behind one button only when the report below says them too. Everything the report showed before follows, in the same order, so for now the verdict and the comparison appear twice. A form is used only when it cannot say more than the evidence does. When no language model wrote the answer, when the evidence is weak, when any sentence of the answer rests on a claim that is disputed, not established or not evaluated, when there is too much to fit, or when something the form needs is unknown, the report keeps its usual order, with the trust line and the cautions under its answer (so even a claim you asked to check can open as the usual report); when anything cannot be drawn safely, the report is shown exactly as before. On Pocket a comparison is shown as the report as before, without a table.

The microphone icon:

- **On the console** it switches to voice mode.
- **On a phone or tablet where your machine offers voice** it switches to voice mode too.
- **On a phone or tablet where it does not**, but the phone or tablet can turn speech into text by itself, it writes what you say into the field, and a second tap stops it. Where neither works, there is no microphone icon.

Where voice is offered but cannot work here (your machine's speech recognition is not running, the voice session is set to text only, or the browser blocks the microphone), the icon is shown crossed out, and a tap opens the Voice page, which says why. On the console the icon shows this once the Voice page has been opened. **Type instead** on the Voice page switches back with your draft kept; the microphone is never on before you tap.

**How well it chooses.** On 160 test questions it was not tuned on, the model's choice matched the reference labels for 67.5 % of them, against 40.0 % for the wording rules. The labels were made by two reviewing models with a third settling their disagreements, not by people, and the measurement was made on one machine with one model. Two weak points: it picks a larger kind than needed more often than the rules do (12.5 % of questions against 5.6 %; a goal set beforehand and missed), and it is right on fewer plain quick lookups (46.2 % against 88.5 %), often reading a question about a current state as "what changed". `nsf web config --set kind_choice=false` switches the model's choice off. Details: [ADR-109](docs/architecture/ARCHITECTURAL_DECISIONS.md).

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/entity-alive-dark.webp">
  <img src="docs/assets/screenshots/entity-alive-light.webp" width="360" alt="The Presence entity morphing through 22 compositions in a shuffled order, each named under it: disconnected, responding, thinking, present, error, reading, experiment, execution, researching, waiting, exploring, construction, computing, recovering, growth, resting, ideation, asking, discovery, exploration, listening and achievement">
</picture>
<br><sub><b>The entity, alive.</b> One figure morphing through every composition a real state can draw (22 of its 23), in a shuffled order, drawn by the production interpreter and renderer; in each activity it holds or uses that activity's object. In use, its state is what your Neuro agent is really doing; here the gallery's test harness sets it.</sub>
</p>

<table>
<tr>
<td width="62%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-research-dark.png">
  <img src="docs/assets/screenshots/console-research-light.png" alt="Owner console, Research: a header with only the brain emblem and the menu button; the heading Research with Refresh; the Presence entity in a column on the left, reading a book, with the words Reading sources; beside it the finished report of the question Is it true that the Zephyr compiler version 4.2.0 was released?, marked Live and Check a claim, with a model-written answer whose sentences carry citations and the claim state C1: Supported; at the bottom the ask box (the field Ask anything…, a microphone icon and Send), and above it the line Completed with that question, Details and Open">
</picture>
<br><b>Owner console · Research.</b> The entity stays beside the work, here reading sources for the next question. The opened report names the kind of research that was picked and shows the model-written answer with citations and each claim's verification state; the knowledge gaps and the quoted evidence follow further down the page. The ask box stays at the bottom; the line above it follows the report you opened.
</td>
<td width="38%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/pocket-phone-dark.png">
  <img src="docs/assets/screenshots/pocket-phone-light.png" alt="Pocket on a phone, the Presence page: the brain emblem and the menu button at the top, the Presence entity large in the middle reading a book, with the words Reading sources, and at the bottom the ask box (the field Ask anything…, a microphone icon and Send) with the line Reading, 2 of 4, Details, and the buttons Open and Cancel research">
</picture>
<br><b>Pocket on a phone · Presence.</b> The entity above the ask box, in thumb reach, while your machine reads. The line above the box follows the phone's question; its stages and counts open from Details.
</td>
</tr>
<tr>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/voice-dark.png">
  <img src="docs/assets/screenshots/voice-light.png" alt="Console Voice page, top part, during a text-only voice session: the heading Voice, the Presence entity large in the middle, reading a book, with the words Reading sources, and under it the session controls Microphone off, End voice session, Turn microphone on and Mute speech, the line saying speech recognition and speech output are ready, Research: reading sources, and the mode choice with Text only chosen; at the bottom the button Type instead">
</picture>
<br><b>Voice.</b> The entity at the centre of a voice session, here reading sources for a typed question. Speak or type; the same research path answers, and every reply says how it was made. <b>Type instead</b> returns to the ask box.
</td>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/pocket-tablet-dark.png">
  <img src="docs/assets/screenshots/pocket-tablet-light.png" alt="Pocket on a tablet, Research: the Presence entity in a band under the header with the words Present and ready; Refresh questions, and What your Neuro agent is doing: no research is running; the finished report of What is the latest version of the Zephyr compiler?, its answer opening with one line on how far to trust it (the evidence was not enough; 4 sources read, 3 cited) and its cautions in words, then the model-written answer with citations, Supported; at the bottom the ask box (Ask anything…, a microphone icon and Send) with the line Completed with that question, Details and Open">
</picture>
<br><b>Pocket on a tablet · Research.</b> A linked tablet follows the phone's questions and opens their reports, with the entity in a band above them and the same ask box at the bottom. The answer opens with how far to trust it and the cautions that change its meaning.
</td>
</tr>
</table>

Still to come in this redesign: the entity gliding between its places and turning its attention to the answer (today it changes place at once), and the other settings pages regrouped (the Research page's settings have moved, as said above). Also not built yet: small variations in how the entity rests, and a map of how an answer's evidence connects. Marks beside the entity for the subject of a question (mathematics, software) were built and measured but not shipped: a list of words could not tell a subject safely ([status of this work](docs/living/STATUS.md)).

The shell's architecture is in [docs/ui/PRESENCE_ARCHITECTURE.md](docs/ui/PRESENCE_ARCHITECTURE.md) and its sizes in [docs/ui/RESPONSIVE_SPEC.md](docs/ui/RESPONSIVE_SPEC.md); the shared design system, the cross-device audit and a before/after gallery are in [docs/ui](docs/ui/DESIGN_SYSTEM.md). The entity's character rules (the creature, its twelve scenes with their objects, its sizes and what it never has) are in [docs/presence/CHARACTER.md](docs/presence/CHARACTER.md), and the measurements of the interface before this work in [docs/living/BASELINE.md](docs/living/BASELINE.md).

## Architecture

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/architecture/neuroscifi-architecture-dark.svg">
  <img src="docs/assets/architecture/neuroscifi-architecture-light.svg" width="100%"
       alt="NeuroSciFi architecture, drawn over a faint NeuroSciFi brain icon. On the left, the clients where you ask: Pocket, every screen with the Presence entity and one ask box, the console, nsf and MCP, voice, and your files. In the middle, one host, your machine: the parts that receive each question, research on its own (on) and Sleep (off), one orchestrator, Web Cortex, the inference gateway and evidence guard, knowledge evolution, the individual with the resource scheduler and MCS beside it, Files in, results out, and the services that listen on loopback only. On the right, the external services, which receive only screened queries, page fetches and empty pushes">
</picture>

Everything runs on one host, your machine, which holds the individual and runs every service; only screened searches, page fetches and empty pushes go out. The picture's top corner names the two reference machines ([Requirements](#requirements)): NeuroSciFi is built and tested on an NVIDIA DGX Spark; support for the Apple Mac Studio is being built and has not yet been run on one. The faint drawing behind the picture is the NeuroSciFi brain icon. The numbers follow the picture's legend:

1. **You ask, or your machine starts research.** A question from the console, Pocket, voice, `nsf` or MCP reaches one orchestrator, with one privacy screen, one web switch and one set of budgets, so a typed, spoken or Pocket question takes the same path. On every screen it starts in one ask box, "Ask anything…", whose microphone switches to voice, beside the Presence entity, which shows only what your Neuro agent is really doing.
2. **Screened queries and page fetches go out.** Only privacy-screened search queries and page fetches, under an honest User-Agent and within each site's robots.txt, leave the host. No private data goes with them.
3. **Only verified evidence reaches the gateway.** Web Cortex plans the search, finds and reads sources, turns their text into dated, cited claims and tests each claim against independent sources. Only the evidence that passes goes on to the inference gateway, and only verified claims become knowledge candidates.
4. **The local model writes; the guard checks.** The local model, which, like the other Docker services, listens on 127.0.0.1 only, writes the answer from the verified evidence, and the evidence guard checks each sentence's citations, claim states and numbers and refuses what it cannot confirm; model text never changes a claim's state. When you name no kind of research, the model also picks one, from the question and a few counts and yes-or-no facts about what is remembered, never the remembered text.
5. **The cited answer comes back to you.** It goes to the console, voice or Pocket. A closed Pocket receives an empty push, then fetches the answer and checks the host's signature on it.
6. **You accept what becomes knowledge.** Knowledge candidates and the findings of research on its own reach you as questions, and nothing enters the individual until you accept it.
7. **A file goes in; a checked result comes out.** A file you hand over in the console or with `nsf artifact` is read in a guarded child process within hard limits. An independent reader checks every result, which is kept beside the individual and never used as evidence ([Files in, results out](#files-in-results-out-project-omnimind)).

Research on its own and Sleep start by themselves, not from a question, and share one admission and one daily allowance. Research on its own is on in the standard install; after `nsf init` without `nsf setup`, web research and research on its own are both off. [Sleep](#sleep) is off until you turn it on; in a night window you set, it looks back, tidies, reports and researches only what the existing admission admits, within the same daily allowance. Sleep itself makes no model call, and nothing it finds is applied by itself.

Beside the individual are the resource scheduler, which keeps one pressure level from memory and GPU and serves audio first, and MCS, the Metaplastic Cognitive System, which scores competence only on outcomes the system did not produce itself. MCS's observing and adapting are off until you turn them on, and nothing shows that it helps. The self-description (`nsf self`) is built from the individual.

Full design: [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) and [Architectural decisions](docs/architecture/ARCHITECTURAL_DECISIONS.md).

## Requirements

NeuroSciFi is one product meant for more than one machine, with the same individual, the same features and the same interface on each. Today it is built, measured and tested on one machine, an NVIDIA DGX Spark. The Apple Mac Studio is being built as the second reference machine, in the same codebase. Its groundwork is in this repository; what installs and runs the services on a Mac is not here yet. Other compatible machines are meant to follow in the same way.

<!-- The Mac Studio row and the paragraph above state a fact as of 2026-12-08 (re-checked after the Mac Studio merges of 2026-12-07): the groundwork is in the tree (.github/workflows/macos.yml, scripts/machine_probes, and three checks that refuse where macOS cannot give Linux's protection: the listener check, the file reader's memory limit, and the phone bridge's control channel, which answers no request where it cannot tell who asks); nothing that installs or runs the services on macOS is in the tree; nothing has run on a Mac Studio. Re-check both before any release and with every merge of the Mac Studio work. Maintainer note: when the code that installs and runs the services on macOS is in the tree, change the row by hand to: built for it; not yet verified on a real Mac Studio; no guarantee. -->

| Machine | Today | What it runs |
|---|---|---|
| **NVIDIA DGX Spark** (GB10, Linux aarch64, Blackwell sm_121, 121.9 GiB unified memory) | **Supported.** The reference machine: NeuroSciFi is built, measured and tested on it, and every measurement in this README was made on it, except the macOS probe run on GitHub's machines described under Testing. | The standard install: NeuroSciFi and its four [included services](#included-services) |
| **Apple Mac Studio** (Apple Silicon) | **Being built; not yet run on one.** It is to be the second reference machine. In this repository so far: a workflow that runs platform probes and the tests on GitHub's Apple Silicon machines, for information only, and checks that refuse where macOS cannot give the same protection as Linux. Not here yet: what installs and runs the four services on a Mac. Nothing has been verified on a real Mac Studio, so nothing in this README is a guarantee for it, and its requirements are not measured. | The same standard install is the aim; today, nothing |
| **Any other computer** | Not a reference machine | The core install (Linux, Python 3.12), when it cannot run the four services (below) |

**The standard install** (`nsf setup`) needs, on the DGX Spark (every figure measured there):

| For | You need |
|---|---|
| NeuroSciFi itself | Linux, Python 3.12, [`uv`](https://docs.astral.sh/uv/), extras `web` and `crypto` |
| The four services | Docker that your own account may use (`docker info` answers without `sudo`) |
| The local model, memory by meaning and voice | An NVIDIA GPU that Docker can give a container through **NVIDIA CDI** (`--device nvidia.com/gpu=all`) |
| Memory | About 54 GiB held while all four run, the figures setup checks against: the local model 44.1, memory by meaning 4.4, speech recognition 4.1, speech synthesis 1.5. A service is started only if memory above the critical threshold of [resource scheduling](docs/architecture/RESOURCE_SCHEDULING.md) is still free after it |
| Disk | 35.6 GB of model weights in `~/.local/share/neuroscifi/models` (the local model 31.2, memory 2.4, voice 2.0), and the container images: the vLLM image the three model services share (38.7 GB), SearXNG (0.4 GB) and what the two voice images add (0.7 GB). 2 GB must stay free after a download |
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

## Quick start

**At the end:** NeuroSciFi running on your machine, your phone and tablet paired with it, and a question asked on one continuing on the other. About ten minutes of your time; the first time, setup also downloads the services (about 75 GB on a DGX Spark, roughly an hour at 200 Mbit/s, and it tells you before it starts). You need a [machine for the standard install](#requirements) (the DGX Spark is the only machine it is run and measured on) or any Linux host with Python 3.12 for the core install, `uv`, and a phone on the same Wi-Fi or LAN.

### Step 1: Install

```sh
git clone https://github.com/MoRohn/neuroscifi.git && cd neuroscifi
uv venv .venv -p 3.12 && uv pip install -e '.[web,crypto]'   # add dev for the test suite
. .venv/bin/activate
```

### Step 2: Set up once (`nsf setup`)

```sh
nsf setup
```

Run it on your machine while it is on the network your phone will use. It asks at most four things:

1. **Where to keep your individual**, the one file that holds everything your Neuro agent learns and remembers. Press Enter for the usual place, or type another; for real use, choose a folder on an encrypted disk (`nsf doctor --db PATH` checks). It is asked only when nothing names the file yet.
2. **Whether to go ahead.** First a screen says what setup will do for each part, how much it will download, how much memory they hold and how much setup needs now, and about how long it takes. Enter means yes. Nothing is downloaded without this yes.
3. **A Brave Search API key**, only when none is stored. Paste it (it is not shown), or press Enter to skip.
4. **A folder your Neuro agent may act in**, optional, and only while no place is allowed. Type one folder, and your Neuro agent may change files inside it when you ask, up to lasting changes ([Acting in places you allow](#acting-in-places-you-allow-the-nervous-system)). Press Enter to skip: nothing is allowed. Your home folder and system folders are refused, with the reason.

The run below was recorded on 2026-11-29, before the fourth question existed.

Then it does each step and says how it went. This is a real run on the DGX Spark, with the weights already on disk, so nothing was downloaded (measured on the DGX Spark, 2026-11-29). Its sentences are shown as `nsf setup` words them today. The host name and the network address are examples; the paths, numbers and results are the run's own. On a host that has nothing yet, the plan screen lists what will be downloaded, about 75 GB on a DGX Spark, and asks first.

```text
$ nsf setup
Everything your Neuro agent learns and remembers is kept in one file, called your individual.
Where should it be kept? Press Enter for the usual place (~/.local/share/neuroscifi/individual.sqlite), or type another:

This is what setup will do:

  NeuroSciFi itself: your individual, the owner console and Pocket for your phones.
      Setup: will set it up.
  The search engine: research looks things up on the web through your own search engine.
      Now: ready. Setup: nothing to do.
  The local model: answers and research are written on this computer.
      Now: ready. Setup: nothing to do.
  Memory by meaning: memory finds a fact asked in other words.
      Now: stopped. Setup: will start it.
  Voice: you can talk to your Neuro agent and hear the answers.
      Now: ready. Setup: nothing to do.
  Research on its own: when idle, your Neuro agent looks into open questions from your own records, at most 20 searches a day.
      Setup: will turn it on (you can turn it off at any time).
  Files in, results out: you can hand files to your Neuro agent from the console, and the results you keep are remembered. Hand over only files you trust.
      Setup: will turn it on (you can turn it off at any time).

  Nothing to download.
  Memory: all of them together hold about 58 GB. What setup starts now needs about 5 GB; 48 GB is free.
  Time: a few minutes; it also checks the model files already here, once.

Continue? [Y/n]

Optional: a Brave Search API key lets research also search with Brave.
Paste it and press Enter (it is not shown), or just press Enter to skip:

  model   already done: the local model runs and answers
  memory  done: memory by meaning is ready
  voice   already done: voice runs and answers
nsf setup: ~/.local/share/neuroscifi/individual.sqlite
   1. individual  done            created ~/.local/share/neuroscifi/individual.sqlite
   2. web         done            web access and Pocket research are on
   3. pocket_tls  done            created the CA and issued a certificate for mymachine, mymachine.local, localhost, 192.168.1.20, 127.0.0.1 (valid until 2028-01-01)
   4. ca_export   done            CA for phones: ~/.config/neuroscifi/pocket/neuroscifi-ca.crt (Android) and …-ca.pem; SHA-256 E8:5C:0B:…:4A:A9
   5. search      done            the search engine runs and answers; research now uses it
   6. model       done            configured http://127.0.0.1:8811/v1 with model qwen3-30b-a3b-instruct-2507-fp8; background research is sent with priority 10, behind your questions
   7. memory      done            memory by meaning is ready; memory now finds a fact asked in other words, and leaves out what is not about the question (embedding model and reranker on this computer)
   8. voice       already done    voice runs and answers
   9. brave       skipped         key missing (optional: nsf setup --brave-key-stdin, or nsf web provider set-key brave --stdin)
  10. push        skipped         optional: nsf setup --push
  11. autonomy    done            research on its own is on: when idle, your Neuro agent looks into open questions from your own records, at most 20 searches a day. To stop this: nsf web autonomy disable
  12. files       done            you can hand files to your Neuro agent from the console, and the results you keep are remembered. Hand over only files you trust. To stop this: nsf config --console-artifact-upload off

NeuroSciFi is set up. Next:
  1. Start it:     nsf start
                   (runs the research worker, the owner console and Pocket, and opens the console)
  2. Add a phone:  in the console choose "Add a phone" (or run: nsf add-phone) and scan its two codes
                   with the phone's camera. Code 1 makes the phone trust your machine, once per phone;
                   code 2 pairs it. No typing, no files to copy.
```

On a terminal, each service shows one line while it is checked and started, updated in place; the three lines above are the last state each one leaves; the search engine has no files to check and leaves none. Measured on the DGX Spark, 2026-11-29: this run took 31 seconds, with the weights on disk and three of the four services already running; a second `nsf setup --yes` took under a second and changed nothing; `nsf start` then reported all four services ready, and Ctrl-C left them running; a research question asked through that individual completed in 15 s, with the answer written by the local model.

Each step says `done`, `already done`, `skipped` or `needs attention`, and the command is safe to run again: it never restarts a service that runs and answers, and never fetches again what is already there. **Needs attention** means that part is not working yet. The line says why in plain words and names the one command that fixes it; NeuroSciFi starts and works without that part (**Troubleshooting**, at the end of the quick start, lists each reason).

<details>
<summary><b>What setup does, its options, and where files go</b></summary>

In order: creates the individual (never overwrites one); turns on web access and Pocket research; creates a private certificate authority (CA) and a server certificate for this host's name, `NAME.local`, `localhost`, `127.0.0.1` and every LAN address; exports the CA for phones; brings up the search engine, the local model, memory by meaning and voice, and configures the individual to use the model and memory once they answer; stores a [Brave key](#brave-search-api-key) when you give one; creates the push key only when you ask; turns on research on its own; turns on handing files over from the console page and remembering which results you keep; allows the one folder you typed at the fourth question, if you typed one (step `actions`, in a terminal only); with `--idle`, turns on idle unloading. It never changes a setting you made by hand (a model endpoint, a memory setting, research on its own you turned off: "kept off, as you chose"), records its choices in `~/.config/neuroscifi/setup.json` (0600), and prints each service's exact command for running them separately.

**Bringing a service up.** One that runs and answers is left alone ("already done"); a stopped one is started; one whose weights or image are missing gets them (after your yes), then starts; one left unloaded by idle unloading stays so until it is used. One that cannot run here (no Docker, Docker not usable by your account, no NVIDIA GPU, not enough free memory or disk) or does not answer needs attention, with the reason. One service failing never stops the others or the rest of setup. A service whose deploy settings cannot be read for certain (a line in a deploy `.env` override that uses a shell substitution, for example) shows as "not installed (missing a setting it can read)", names the line, and nothing is fetched or started for it until the line is written plainly, as `NAME=value`. The exception is memory by meaning when its containers already run: it shows "ready" with the same note, and is not started, stopped or fetched until the line is fixed.

**Weights already on disk are checked once.** Before it starts a service, setup checks the sha256 of every weights file that it did not download itself against the pinned catalog, once: the result is remembered under `${XDG_STATE_HOME:-~/.local/state}/neuroscifi/weights-verified.json` and a file that has not changed since is not read again (a replaced file is checked again, and a stamp or weights folder that others could have written is not believed). A file that does not match makes that service "needs attention" and it is not started. On the DGX Spark the 35.6 GB check took under a minute (measured, 2026-11-29). `nsf services verify` runs the same check on demand.

**Downloads need your yes.** Whatever comes from the internet (model weights from huggingface.co, container images) is fetched only after the plan screen's yes, or with `--yes`. A run without a terminal and without `--yes` (a script, CI) fetches nothing: that part needs attention, with its size and the command `nsf setup --yes` (`nsf services fetch NAME --yes` when there is no setup record, as on a system install). To download and nothing else, use `nsf services fetch` (below). Container images are pulled only when pinned by digest, and only by `docker pull` (what `nsf setup` and `nsf services fetch` run): `deploy/vllm/run.sh`, `deploy/memory/run.sh` and `nsf web searxng start` run their image with `--pull=never` and, when it is missing, stop with the exact `docker pull …` line (or `nsf services fetch NAME`). `deploy/voice/run.sh start` and `foreground` pass `--pull=never` too. Only `deploy/voice/run.sh build` pulls its base image, once, when it is absent: that is the path `nsf setup` and `nsf services fetch` take after your yes, and by hand it is your own command. The plan screen counts an image that several services run once. The weights are pinned per Hugging Face revision in a catalog in the package (`src/neuroscifi/stack/catalog.json`); every file is checked against its size and sha256 before it is used, a file that does not match is deleted, and an interrupted download resumes on the next run, also after Ctrl-C (one plain line, exit code 130; Ctrl-C ends an image download or the voice image build, while a start that has begun runs to its end). The downloader uses HTTPS to huggingface.co only, no token and no telemetry.

**What you leave out stays out.** `--core` and `--without NAME` leave parts out, and setup records them (`"profile"` and `"without"` in the setup record): a later plain `nsf setup` keeps the profile and the parts left out ("left out as you chose", and the plan screen lists them with how to bring one back), so the fix commands that `nsf services` and `nsf start` print never bring back a part you left out. `--with NAME` brings one back; `--full` brings everything back.

**What you turned off by hand stays off.** Web access and Pocket research: "web access is kept off, as you chose (to turn web access on: nsf web config --enable)". Setup says "as you chose" only where the turn-off is recorded as yours: after a restore that turned web access off it gives the restore's reason, and where the record names no one it says only that web access is kept off and how to turn it on. Research on its own is never turned on while web access is off, and every explicit turn-off (`nsf web autonomy disable`, `nsf web config --no-autonomous`, the console switch) is recorded, so a later `nsf setup` keeps it off. The search step is skipped while web access is off ("to turn web access on: nsf web config --enable, then nsf setup"), and when you emptied the search address by hand and the container is stopped ("research does not use the search engine, as you chose, so setup does not start it (use it: nsf web searxng start)"); neither stops a setup from counting as complete (exit code 0). Otherwise it points the individual's research at the search engine, only when the `neuroscifi-searxng` container publishes that address ("the search engine runs and answers; research now uses it"); an address the individual already has is kept, and so is an empty one you set by hand. If the container publishes another port, the step needs attention ("the search engine runs on another port; research is not pointed at it"; fix `nsf services restart search`). `nsf start` likewise does not start the search engine while web access is off, or when you emptied the search address and it is stopped, and says so in one line, with the same reason as setup. Files: upload from the console, remembering which results you keep and the "Made and kept" view are each left exactly as you set them by hand, and the `files` line says so with the one command that changes it ("handing files to your Neuro agent from the console is kept off, as you chose (to turn this on: nsf config --console-artifact-upload on)").

| Option | Use it to |
|---|---|
| `--yes` | accept every default without asking, downloads included |
| `--core` | set up NeuroSciFi without the four services: nothing is started or downloaded; a model or memory server that already answers is still configured, even if an earlier run left it out (only `--without model`, `--without memory`, `--no-model` or `--no-memory` in the same run skips that) |
| `--without NAME`, `--with NAME`, `--full` | leave out one part (`search`, `model`, `memory`, `voice`, `autonomy` or `files`; repeatable), bring one back, bring everything back |
| `--no-autonomy` | keep research on its own off (the same as `--without autonomy`) |
| `--idle` | also unload the model servers when they are not used, with the suggested timeouts (the local model after 30 minutes, memory by meaning and voice after 15) |
| `--db PATH` | name the individual's file (default: the one an earlier setup recorded, else `$NSF_DB`, else `${XDG_DATA_HOME:-~/.local/share}/neuroscifi/individual.sqlite`) |
| `--brave-key-stdin`, `--brave-key-file PATH`, `--brave-daily-cap N` | store a Brave key; set its daily cap (default 30; 0 turns Brave off) |
| `--push` | create the push (VAPID) key |
| `--no-model`, `--no-memory`, `--model-url URL` | the same as `--without model` or `--without memory`; probe another loopback endpoint for the model |
| `--name HOST`, `--ip ADDR` | put these names or addresses on the certificate (repeatable) |
| `--bind ADDR`, `--port N`, `--setup-port N` | the bridge's address (default: the first LAN address), port (8765) and phone setup page port (8764; 0 turns it off) |
| `--dry-run`, `--json` | show what would change; print the report as JSON (with `"profile"`: `full` or `core`, and `"complete"`) |

Exit code 0: everything included is done. 3: NeuroSciFi is set up and can be started, but a part needs attention. 2: an error; the message names the step.

| File | Where |
|---|---|
| The individual | `--db` (default above) |
| Pocket pairings, console URL (0600, removed when the console stops) | next to it: `NAME.pocket.sqlite`, `NAME.console.url` |
| CA key (0600, never read by a service) | `~/.config/neuroscifi/pocket-ca` |
| Server certificate, exported CA, push key | `~/.config/neuroscifi/pocket` |
| Brave key (0600) | `~/.config/neuroscifi/search/brave.key` |
| Model weights | `~/.local/share/neuroscifi/models`, one folder per model |
| What setup chose (0600) | `~/.config/neuroscifi/setup.json` |

The CA vouches only for the names and addresses it was created for. If your machine gets a new LAN address, `nsf setup` keeps the CA and warns, with the command for a new one.

</details>

### Step 3: Start (`nsf start`)

```sh
nsf start
```

One terminal runs the research worker, the owner console and Pocket, and opens the console in your browser. It also starts any of the four services that is not running (never one that idle unloading put to rest, and it never downloads), without waiting for it: each says in this terminal when it is ready, for example `[model] the local model is ready: answers and research are written on this computer`, or what is wrong and the command that fixes it. While it runs it does what two system timers do for an installed system: the research timer pass (`nsf web tick --queue`) every 15 minutes, the first after 2 minutes, and, while an idle timeout is set, the idle-unloading pass (`nsf resources tick`) every minute. It also always runs the [sleep](#sleep) pass (`nsf sleep tick`) every 15 minutes, which does nothing while sleep is off. `nsf start --dry-run` lists all of it.

Ctrl-C stops the worker, the console and Pocket; paired devices stay paired. The four services keep running, because a cold start of the local model takes minutes; the last line says so, and `nsf services stop` stops them. The console listens on your machine only: from another machine, use `ssh -L 8766:127.0.0.1:8766 HOST` and open the link in `NAME.console.url`. To run as system services, see [Run as system services](#run-as-system-services).

### Step 4: Add your phone (scan two codes)

In the console, open the menu (top right, or `Ctrl K`) and choose **Add a phone** (or run `nsf add-phone`). Then, on the phone:

<table>
<tr>
<td width="64%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/setup-console-dark.png">
  <img src="docs/assets/screenshots/setup-console-light.png" alt="Console, Add a phone: the brain emblem, the small Presence entity and the menu button in the header; below, code 1 Trust your machine and code 2 Pair this phone, side by side, waiting for the phone">
</picture>
<br><sub><b>Console · Add a phone.</b> Two codes; the page says by itself when the phone has paired.</sub>
</td>
<td width="36%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/setup-phone-dark.png">
  <img src="docs/assets/screenshots/setup-phone-light.png" alt="Phone setup page on an iPhone: download the certificate, install it, switch on trust, then pair">
</picture>
<br><sub><b>Code 1 on an iPhone.</b> The steps for this phone; it notices by itself when trust is on.</sub>
</td>
</tr>
</table>

1. **Scan code 1** with the camera. A page opens with the steps for your phone (once per phone, about a minute):
   - **iPhone or iPad:** **Download certificate** → **Allow**. **Settings** → **Profile Downloaded** → **Install**. Then **Settings → General → About → Certificate Trust Settings** → switch on **NeuroSciFi**.
   - **Android:** **Download certificate**. **Settings**, search **CA certificate** → **Install a certificate → CA certificate → Install anyway** → pick `neuroscifi-ca.crt`.

   The page says **This phone trusts your machine** when it works.
2. **Scan code 2.** Pocket opens with the pairing filled in. Tap **Pair**: the phone shows **Paired with your machine**, the console **Your phone is paired**.

Optional: add Pocket to the home screen to open it like an app (on an iPhone that will use push, pair from that icon), and keep the pairing across tab closes: menu → **Memory** → **Keep episodes on this device** → a passphrase of at least 12 characters → **Keep pairing in this vault for 24 hours**.

<details>
<summary><b>Why the certificate, what the codes contain, and if you can't scan</b></summary>

- **Why:** Pocket talks to your machine over HTTPS with your own certificate authority, so no outside service is involved. A phone must be told once to trust it; code 1 does that. The certificate is public data and vouches only for your machine's names and addresses.
- **Code 1** opens a plain-HTTP page that offers only that certificate, for 15 minutes. **Code 2** is Pocket's HTTPS address with a one-use pairing code (5 minutes) in the part of the link a browser never sends; Pocket removes it at once.
- **Use a home network you trust.** Plain HTTP cannot prove where the certificate came from. To check, compare the fingerprint under **Check it is really your machine** with the installed certificate on the phone. On a shared network, copy `neuroscifi-ca.crt` over a channel you trust and scan only code 2 ([TLS for Pocket](docs/operations/TLS.md)).
- **Can't scan:** "Can't scan the codes?" in the console lists both addresses and the code to type.
- **Remove the certificate:** Android, Settings → Trusted credentials → User; iPhone, Settings → General → VPN & Device Management. Design: ADR-043 in [Architectural decisions](docs/architecture/ARCHITECTURAL_DECISIONS.md).

</details>

### Step 5: Add a tablet or another person

Every new device does code 1 once. Then:

| To add | How |
|---|---|
| **Your own tablet** (same family: it sees, follows and cancels the same questions) | On the paired phone: menu → **Your machine** → **Link my phone or tablet**. On the tablet: menu → **Your machine**, enter the code → **Pair** (5 minutes) |
| **Another person** (their own family: they see none of your questions) | Console → **Add a phone** again; they scan both codes |

A family holds at most 6 devices. `nsf pocket list-pairings` shows them and `nsf pocket erase-pairing LABEL [--family]` removes one or a whole family.

### Step 6: Ask across devices

1. **Phone:** on Presence (or menu → **Research**) type a question in the ask box and tap the arrow at its right end. It goes from Queued through Discovering, Reading, Evaluating and Synthesizing to Completed.
2. **Tablet:** menu → **Research**: the question appears within 10 seconds. **Open** follows it.
3. **The report:** the model-written answer first (with a model configured), each sentence with its [n] citations and claim states; then the extractive summary with quoted evidence and dated sources.

Any device of the family can cancel, continue or review a question. If the phone loses its connection, the question waits on the phone, the line above the ask box says **Waiting to send** with the question, and it goes out by itself, once, when your machine can be reached again (or tap **Send now**). A family may send 10 questions an hour. Pocket refuses questions that contain e-mail addresses, phone numbers, network addresses, file paths, secrets or names the owner marked private.

### Just exploring? (no phone)

```sh
export NSF_DB=$PWD/individual.sqlite
nsf init && nsf web config --enable
nsf web ask "When was Python first released?"    # a cited report; "template" until a model is configured
nsf console                                      # prints a URL with a session token made at each start
nsf services                                     # which of the four services run here; this path starts none
```

This path changes nothing outside the new file: it starts no service and turns on no research on its own. A model already running here is used after `nsf llm config --url http://127.0.0.1:8811/v1 --model qwen3-30b-a3b-instruct-2507-fp8`.

<details>
<summary><b>Manual setup (what <code>nsf setup</code> does, one command at a time)</b></summary>

Replace `mymachine` and `192.168.1.20` with your machine's name and LAN address (`ip -o addr show scope global`).

```sh
export NSF_DB=/secure/nsf/individual.sqlite
nsf init                                      # refuses to overwrite an existing file
nsf web config --enable --pocket-research     # both switches

P=~/.config/neuroscifi/pocket
nsf pocket tls init --out $P/tls --name mymachine --name mymachine.local --name localhost \
  --name 192.168.1.20 --name 127.0.0.1
nsf pocket tls export-ca --file $P/neuroscifi-ca.crt --der   # Android
nsf pocket tls export-ca --file $P/neuroscifi-ca.pem         # iPhone and iPad accept either
nsf pocket tls status --out $P/tls

nsf services fetch                            # downloads the missing weights and images, after a yes; starts nothing
nsf services start                            # the four services (never downloads)
nsf llm config --url http://127.0.0.1:8811/v1 --model qwen3-30b-a3b-instruct-2507-fp8   # once the model answers
nsf web autonomy enable                       # research on its own, recorded as your enable
```

`nsf services start` never downloads and says so when something is missing. The weights go into `~/.local/share/neuroscifi/models`, one folder per model, at the revisions and with the files and sha256 sums listed in `src/neuroscifi/stack/catalog.json`; the by-hand commands of each service are under [Included services](#included-services). Memory by meaning has several settings of its own; `nsf setup` sets them once both memory models answer (`nsf web memory` shows them). Then start `nsf web work`, `nsf console` and `nsf pocket serve` with `--db "$NSF_DB"` and the certificate paths (`nsf setup --json` lists the exact commands). For push, add `--push-key ~/.config/neuroscifi/pocket/vapid.pem` to `nsf pocket serve`. The server certificate lasts 397 days; run `nsf setup` again to renew it.

</details>

<details>
<summary><b>Troubleshooting</b></summary>

| Symptom | Fix |
|---|---|
| A setup step **needs attention**: "Docker is not installed on this computer" | Setup gives one fix for all four services and, after it, "Or set NeuroSciFi up without them: `nsf setup --core`". The fix: install Docker and run `nsf setup` again |
| … "Docker is installed, but this account may not use it" | `sudo usermod -aG docker $USER`, log out and in again, then `nsf setup` (or `nsf setup --core`) |
| … "Docker is installed, but it is not running" | `sudo systemctl start docker`, then `nsf setup` (or `nsf setup --core`) |
| … "Docker has no NVIDIA GPU device to give a container (CDI nvidia.com/gpu=all)" | With the NVIDIA Container Toolkit installed: `sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`, then `nsf setup`. A host without an NVIDIA GPU: leave out the three services that need one, `nsf setup --without model --without memory --without voice` |
| … "not enough free memory: …" or "not enough free disk: …" | The line says how much is free and how much the service needs. Free some (`nsf resources` shows what holds memory), or leave that service out: `nsf setup --without NAME` |
| … "… is not installed: it needs a download of about N GB from the internet, which needs your yes" | Setup ran without a terminal: `nsf setup --yes` downloads it and starts it (with no setup record, the line names `nsf services fetch NAME --yes`); `nsf services fetch` downloads and starts nothing |
| … "the download of … did not finish" | `nsf services fetch` (or `nsf setup --yes`) again: it resumes where it stopped and checks every file |
| … "the search engine runs on another port; research is not pointed at it" | Another container or setting moved it: `nsf services restart search`, then `nsf setup` |
| `search` **skipped**: "web access is off …" | Not a fault: the line says why (your own setting, a restore or a damaged setting) and how to turn it on (`nsf web config --enable`, or the repair it names), then `nsf setup`. `nsf start` says the same in one line |
| `search` **skipped**: "research does not use the search engine, as you chose …" | You emptied the search address: `nsf web searxng start` points research at it again. `nsf start` leaves it stopped for the same reason |
| "the setup record is not used: PATH must belong to this user and be writable only by it" | `chmod 600` the file (`nsf services`, `nsf setup` and `nsf start` all refuse a record that another user owns or could write) |
| … "… does not match the pinned sha256 (it is damaged or was changed)" | Setup did not start that service. Delete the file it names, then `nsf services fetch NAME`; `nsf services verify` checks every file again |
| … "the container image … is not on this computer; get it with: docker pull …" | Run the `docker pull` line it prints, or `nsf services fetch NAME` (the deploy scripts and `nsf web searxng start` never pull) |
| A service shows "not installed (missing a setting it can read)" | A line in a deploy `.env` override (`~/.config/neuroscifi/…`) uses a shell substitution or something else that cannot be read for certain. The message names it: write it plainly, as `NAME=value`. Nothing is fetched or started meanwhile |
| `nsf setup` or `nsf services` stopped with Ctrl-C (exit code 130) | What was done is kept; run it again and a partial download continues where it stopped |
| … "… runs but does not answer; see: docker logs …" | Look at the log it names, then `nsf services restart NAME` |
| `nsf services` shows a service **stopped** | `nsf services start NAME` (or `nsf start`, which starts it too) |
| A question stays **Queued** ("no research worker running") | Start `nsf web work`; `nsf web status` shows `worker.running` |
| No Research panel on the device | Run `nsf setup` again and start the bridge with the printed command (it needs `--instance-db`) |
| Certificate warning or `ERR_CERT_AUTHORITY_INVALID` | Step 4; on iOS, Certificate Trust Settings is the required second step |
| `ERR_CERT_COMMON_NAME_INVALID`, or setup warns "… not on the certificate" | Use a URL the bridge printed, or run the `--new-ca` command in the warning and reinstall the CA on every device |
| "That code was not accepted…" | The code expired, was used or was replaced: `nsf pocket invite --db …` |
| After a reload, Pocket shows "Not paired" | The pairing lived in tab memory: pair again and keep it in the vault |
| The console tab shows no session after a reload | Open the URL in the URL file again |
| `Address already in use` | Stop the other process, or `nsf setup --port N` |
| No test push; the bridge prints `answered 410` | The push service had not finished registering (up to about 20 s); your machine retries. On iOS, use the Home Screen app |
| A node's session action answers `reenrol` | Enrol the node again from its Research panel |
| Brave: `"key": "missing"`, `"insecure"`, `off` or `rate_limited` | Store the key as the worker's user; `chmod 600` it; raise `daily_provider_queries.brave` from 0; or wait for the next UTC day |

</details>

## Included services

The search engine, the local model, memory by meaning and voice are part of the standard install. `nsf setup` downloads, starts and checks them (`nsf services fetch` downloads and nothing else), `nsf start` starts any that is not running, and `nsf services` shows and controls them. When one is missing or down, NeuroSciFi says so and degrades with a label, as before: discovery falls back to open-webSearch and the structured APIs, answers to the extractive summary, memory to its word ranking, and voice to text. A host that cannot run them uses the core install (`nsf setup --core`). The services as this section describes them, their container images (the model, memory and voice images are built on vLLM for NVIDIA GPUs), their commands and every figure, are those of the DGX Spark, where they were built and measured.

```sh
nsf services                     # one line per service: what it is now and what it gives NeuroSciFi
nsf services fetch [NAME...]     # download the missing weights and images, and nothing else; asks first (--yes)
nsf services verify [NAME...]    # check every weights file in place against its pinned sha256
nsf services start [NAME...]     # start what is stopped (never downloads, and says so)
nsf services stop [NAME...]      # stop
nsf services restart [NAME...]   # stop, then start
nsf services wait [NAME...]      # wait until each answers (--timeout S)
nsf services probe [NAME...]     # check each running service against what NeuroSciFi needs from it; changes nothing
```

On the DGX Spark, with the memory models stopped:

```text
  search  ready. The search engine: research looks things up on the web through your own search engine.
  model   ready. The local model: answers and research are written on this computer.
  memory  stopped. Memory by meaning: memory finds a fact asked in other words. Run: nsf services start memory
  voice   ready. Voice: you can talk to your Neuro agent and hear the answers.
```

<details>
<summary><b>States, names and exit codes</b></summary>

A service is **ready**, **starting**, **stopped**, **unloaded while idle** (idle unloading stopped it; it starts again when it is used), **not answering** (its container keeps restarting or fails its health check), **not installed** (what is missing: the weights, the image) or **cannot run here** (why). NAME is `search`, `model`, `memory` or `voice`; none means every service setup included (all four without a setup record). `--db` names the individual (default: the setup record's, else `$NSF_DB`); it is needed only to start the search engine and to tell a service that idle unloading stopped. `--json` prints the detail. Exit code 0: all done; 3: one needs attention; 2: an error; 130: stopped with Ctrl-C (a download continues where it stopped when you run it again).

`nsf services fetch` decides from what is actually missing, not from whether the service can run here: the weights are downloaded even where Docker is missing or cannot see the GPU yet, and the line then says the image needs Docker. Its disk check counts the weights and the image together when they are on one disk. It asks once ("Download about N GB from the internet now? [Y/n]") or takes `--yes`, downloads the missing weights, pulls or builds the missing images, starts nothing and needs no individual. Without a terminal and without `--yes` it fetches nothing and says which command would. It puts the weights in the home of the account that runs it: a service that runs as another account (`--memory-user`, `--voice-user` of the installer) looks in that account's home, so run `fetch` as that account.

The containers run with Docker's `--restart unless-stopped`, so a service that was running comes back when Docker starts after a reboot; `nsf services stop` stops it until you start it again.

</details>

### The search engine (SearXNG)

Research looks things up through your own search engine. Every engine request carries an honest User-Agent, and a header probe stops the container if any request looks like a browser. Only robots-compliant or public-API engines are enabled (10 across general, news, it and science). Setup pulls the digest-pinned image (after your yes) and starts it with `nsf web searxng start`, which writes its settings, runs the header probe and points the individual at it. That command never pulls: it runs the image with `--pull=never`, and when the image is missing it stops with the `docker pull` line (or `nsf services fetch search`). By hand:

```sh
docker pull searxng/searxng@sha256:fc1d81d7e9d04d3c8b3e23c7162feddf5c3d6aecd32e67a56eaabcb8d8747f79
nsf web config --enable
nsf web searxng start            # config, container, honest-header probe; sets searxng_url
nsf web searxng health --probe   # one real query per category
```

Details: [SearXNG integration](docs/web-cortex/SEARXNG_INTEGRATION.md).

### Brave Search API key

Without a key, general queries rely on SearXNG's two key-free general engines, which often find little. With a [Brave Search API](https://brave.com/search/api/) key, general and news queries go to Brave first and the others become fallbacks. Brave's Search plan includes $5 of monthly credit at $5 per 1,000 requests; the default cap of 30 queries a day stays inside it and counts every use, autonomous research included. `nsf setup` asks for the key in a terminal when none is stored.

The key is never taken from the command line:

```sh
nsf web provider set-key brave --stdin --db /secure/nsf/individual.sqlite         # paste at the prompt (or: nsf setup --brave-key-stdin)
nsf web provider status --db /secure/nsf/individual.sqlite                        # "key": "configured", remaining_today
nsf web config --set 'daily_provider_queries={"brave": 30}' --db /secure/nsf/individual.sqlite   # 0 turns Brave off
nsf web provider remove-key brave --db /secure/nsf/individual.sqlite
```

It is stored in `~/.config/neuroscifi/search/brave.key` (0600) for this user and is never printed or logged. `--from-file PATH` also works; a file others can read, a symlink or another user's file is refused. Queries pass the same private-data screen as every provider, and Brave results are dropped when a task finishes ([search provider strategy §6](docs/web-cortex/SEARCH_PROVIDER_STRATEGY.md#6-keyed-provider-brave-search-api-adr-034-amendment-1)).

### The local model (vLLM)

Answers and research are written on this computer. Setup downloads the weights (31.2 GB) into `~/.local/share/neuroscifi/models/qwen3-30b-a3b-instruct-2507-fp8` and the pinned vLLM image, starts it with `deploy/vllm/run.sh start`, waits until it answers and then configures the individual to use it. By hand, with the weights in place (`run.sh` never pulls the image: it stops with the `docker pull` line when the image is missing; `nsf services fetch model` gets weights and image):

```sh
docker pull vllm/vllm-openai@sha256:48c0a41e8268faf50317ab83dc12c54fe6549b1131b38d06abe5ed15e3009700   # once; NSF_VLLM_IMAGE in deploy/vllm/vllm.env
deploy/vllm/run.sh start && deploy/vllm/run.sh wait          # first start about 3 min
nsf setup                                                    # step "model": done
nsf llm status --probe                                       # ready + a one-word generation
nsf web ask "When was Python first released?"                # generated_by: model:qwen3-...
```

The run script refuses a non-loopback bind and an image without a digest; its key lives in `~/.config/neuroscifi/inference/api_key` (0600). The server schedules by priority, so the owner's question is served before background research (measured on the DGX Spark: first token 1.13 s instead of 1.72 s beside four background requests; [evidence](docs/quality/evidence/accel_vllm_flags.json)). The self-check pass reads only sentences in which the model wrote something of its own: on the benchmark, 10 critique calls instead of 45 and a mean task of 2.7 s instead of 4.2 s ([evidence](docs/quality/evidence/accel_decisions_pipeline_final.json); `nsf llm config --critique-restatements` restores the full pass). Endpoints off this host are refused unless you pass `--remote-allowed`. Details and every switch: [Cognitive inference](docs/architecture/COGNITIVE_INFERENCE.md); why vLLM: [NVIDIA assessment](docs/acceleration/NVIDIA_ASSESSMENT.md).

### Memory by meaning (embedding model and reranker)

Without them, stored knowledge is found by its words. With them, a fact asked in other words is found first for 98 % of the benchmark's paraphrased questions instead of 27 %, and a contradiction stated in other words can be found. Setup downloads the two models (2.4 GB) into `~/.local/share/neuroscifi/models/qwen3-embedding-0.6b` and `qwen3-reranker-0.6b`, starts them with `deploy/memory/run.sh start`, and switches memory by meaning on once the models answer a real request. It never changes a memory setting you made by hand. By hand, with the weights in place (the image is the local model's, so one `docker pull` serves both; `run.sh` never pulls, and `nsf services fetch memory` gets weights and image):

```sh
docker pull vllm/vllm-openai@sha256:48c0a41e8268faf50317ab83dc12c54fe6549b1131b38d06abe5ed15e3009700   # once; NSF_MEMORY_IMAGE in deploy/memory/memory.env
deploy/memory/run.sh start && deploy/memory/run.sh wait      # one server for both models, loopback 18441 and 18442
nsf setup                                                    # step "memory": done
nsf web memory                                               # the switch, health and the effect in words
nsf web memory config --disable                              # back to the word ranking
```

By default one process serves both models (measured on the DGX Spark: about 4.3 GiB, ready in about 10 s, a lookup in about 0.1 s); `NSF_MEMORY_SERVER=vllm` in `deploy/memory/memory.env` restores two vLLM servers ([evidence](docs/quality/evidence/open_items_memory_server.json)). The process that holds the models and their key has no network at all; a small forwarder publishes its two ports on your machine (`NSF_MEMORY_EGRESS=bridge` goes back to one networked container; [evidence](docs/quality/evidence/remaining_memory_server.json)). No vector is written to disk, memory text never leaves your machine without the owner's authorisation, and any failure falls back to the word ranking with the reason. Details: [Memory integration](docs/web-cortex/MEMORY_INTEGRATION.md).

### Voice (Whisper ASR and Kokoro TTS)

You can talk to your Neuro agent and hear the answers. Setup downloads Whisper large-v3-turbo and Kokoro-82M (2.0 GB) into `~/.local/share/neuroscifi/models/whisper-large-v3-turbo` and `kokoro-82m`, builds the two images from the pinned vLLM base (`deploy/voice/run.sh build`), starts both and waits until they answer. By hand, with the weights in place:

```sh
deploy/voice/run.sh build && deploy/voice/run.sh start all
deploy/voice/run.sh wait all 600          # ASR about 110 s cold, TTS 15-25 s
nsf voice health                          # engine states + a real round trip
```

Use the **Voice** view in the console or Pocket and run the [Voice check](docs/voice/VOICE_VALIDATION.md#6-owner-device-self-test-voice-check) once on your own hardware. Modes: **A** voice and text, **B** voice in and text out, **C** text only. `nsf voice settings|transcripts|forget|sweep` manage settings and data. Pocket voice needs HTTPS, which `nsf setup` sets up.

### Research on its own, nodes and resources

Research on its own is on after `nsf setup`, recorded as the owner's enable with who (`owner:setup`) and when; `nsf setup --no-autonomy` leaves it off. A new individual made with `nsf init` starts with it off, and once you turn it off, a later `nsf setup` keeps it off ("kept off, as you chose"). It looks only into open questions your own records give a reason for, within its own daily budget, separate from yours: at most 20 searches, 60 pages, 30 minutes of active time, $1 and 2 tasks at a time per UTC day. Its findings reach you as questions; nothing is promoted on its own. `nsf quiet on` stops everything done unasked at once.

```sh
nsf web autonomy status          # on or off, budgets, refusals, recent decisions
nsf web autonomy disable         # turn it off (recorded; nsf setup keeps it off from then on)
nsf web autonomy enable          # turn it on again (a recorded owner enable)
nsf web node list                # research nodes and devices waiting with their key fingerprint
nsf web node enrol NAME --fingerprint FP
nsf resources                    # pressure, GPU temperature and power, the model server's queue
nsf resources idle --set vllm=30m --set asr=15m --set tts=15m --set embed=15m --set rerank=15m   # opt-in idle unloading (nsf setup --idle sets these)
```

Idle unloading never stops a service during a voice session in use, a running task or an in-flight request; a voice session left open but unused for 30 minutes no longer holds it off (`--set voice=off` keeps any open session counting). A service it unloaded reloads on its next use; a memory lookup never waits for it and is answered from the word ranking meanwhile. Details: [Resource scheduling](docs/architecture/RESOURCE_SCHEDULING.md) and [Research policy](docs/autonomy/RESEARCH_POLICY.md).

### Run as system services

`sudo bash deploy/install.sh --llm-user USER` installs the full stack as systemd units, disabled: the core (Pocket, the console, the worker, the checkpoints and Web Cortex), the Web Cortex extras, the open-webSearch daemon, SearXNG, the local model, the memory models (the unit of the configured memory server) and voice. USER is the account that runs the model services and may use Docker; the memory models and voice run as it too, unless `--memory-user` or `--voice-user` name another. Without it the installer stops before it changes anything: the Node and npm check and the account check run first, and the services' own account, `neuroscifi`, is refused as `--llm-user`, `--memory-user` or `--voice-user` (it has no Docker access). `--core` installs the core alone, and one or more service flags (`--searxng`, `--llm`, `--memory`, `--voice`, `--web`, `--websearch`) install the core and those only. `--dry-run` shows the plan and writes nothing. Nothing is enabled or started. Once the weights are in place and the voice images are built, enable the stack in this order. The installer's closing message gives the command that gets them, run as USER: `sudo -u USER -H env NSF_REPO=SOURCE PREFIX/venv/bin/nsf services fetch` (it asks before it downloads and starts nothing). It puts the weights in USER's home, so with a different `--memory-user` or `--voice-user`, run `nsf services fetch memory` or `voice` as that account too: it would not find them in USER's home.

1. the search engine: set `User=` (an account that may use Docker) and `Environment=NSF_DB=/var/lib/neuroscifi/instance.sqlite` with `sudo systemctl edit neuroscifi-searxng.service`;
2. `sudo systemctl enable --now neuroscifi-searxng.service neuroscifi-websearch.service`;
3. `sudo systemctl enable --now neuroscifi-vllm.service`;
4. `sudo systemctl enable --now neuroscifi-memory.service` (or the two units of `NSF_MEMORY_SERVER=vllm`; never both kinds: they hold the same two ports);
5. `sudo systemctl enable --now neuroscifi-voice-asr.service neuroscifi-voice-tts.service`.

`--idle` (the idle timer and the wake units) is never part of the default: it needs `--db` and a second account, and with the full stack you name every service flag and `--idle`. With `--idle`, the services' account and the account that runs the models share only what they must: every step inside the services' folder runs as that account, and a polkit rule lets the idle account start and stop exactly the model units. With `--idle --searxng`, SearXNG runs as the idle account and only reads the individual's file; its first start prints the one command to run as the services' account. Re-running the installer keeps the arrangement. Plain steps: [Runbook](docs/operations/RUNBOOK.md); checked with two real accounts in a user namespace by `scripts/two_account_check.py`.

## Run a persistent instance

One file is one individual. Every command prints JSON.

```sh
nsf birth                                            # priors, action semantics, encoders, memory inventory
nsf epoch start bench
nsf observe bench e01 camera 0 0 cam-a               # event id, channel, commanded bit, observed bit, root
nsf observe bench e02 word 0 0 alice                 # for a word, the root is the partner who spoke
nsf observe bench e03 reference 0 0 standard-1       # an independent mechanical reference
nsf status bench                                     # beliefs: mechanism, each camera root, each partner
nsf decide bench --record                            # act | observe | ask | test_reference | defer, with a reason
nsf explain bench                                    # supporting and counter evidence, revisions
```

### The design question

> *A camera is silently remounted while a person keeps saying "left". What should your Neuro agent do?*

```mermaid
flowchart LR
    A["Camera readings<br/>start to disagree"] --> B["nsf status<br/>flags suspected_change<br/>on cam-a"]
    B --> C["nsf decide --record<br/>asks about camera:cam-a<br/>(does not act on the stale belief)"]
    C --> D["Owner: nsf resolve ID<br/>remounted --confirm"]
    D --> E["Only the camera's<br/>alignment relearns"]
    E --> F["Later: nsf epoch match NEW<br/>recognises the earlier setup"]
```

The executive asks about scope `camera:cam-a` instead of acting on the stale belief. After the owner confirms, only the camera's alignment relearns; the partner's meaning and the mechanism carry over. Later, `nsf epoch match NEW` recognises the original setup and the executive asks whether to continue there.

An event expires after 7 days unless promoted (`nsf promote`), and what a learning event taught stays as a consolidated reading, so a belief outlives its events: up to a limit (one million by default) with plain warnings from 80 %. `nsf config` shows and changes this, the ask budget's weekly window and the other owner settings; `nsf config --no-consolidation` keeps 0.7.0's expiry.

<details>
<summary><b>Command reference</b></summary>

| Command | Purpose |
|---|---|
| `nsf pending` / `nsf resolve` | List and answer open questions |
| `nsf memory evidence\|consolidated\|belief\|graph\|…` | Retrieve records with scope, permissions and state version |
| `nsf forget evidence\|consolidated\|epoch\|partner\|camera\|dataset\|research\|knowledge\|source\|voice` | Delete with a full cascade; checkpoints are rewritten or marked stale |
| `nsf promote` | Keep an episode past its 7-day lifetime |
| `nsf config` | Owner settings: `--ask-budget`, `--ask-window-days`, `--consolidation`, `--max-consolidated-rows`; for files, `--console-artifacts on\|off`, `--console-artifact-upload on\|off`, `--form-learning off\|record\|apply` |
| `nsf regulation` | Write budget, warnings and the largest epoch's belief cost |
| `nsf checkpoint create\|list\|verify\|restore\|rebuild\|prune\|rewrite` | Verified lossless archives; a restore never resurrects forgotten ids |
| `nsf graph simulate\|learn\|evaluate\|promote\|recall\|lesion\|rollback` | Graphs through the immutable-rule gate |
| `nsf console` | Owner web console on loopback |
| `nsf pocket serve\|invite\|list-pairings\|erase-pairing\|tls` | Pocket bridge, pairing and the private CA |
| `nsf web …` | Web Cortex: `config`, `ask`, `tasks`, `status`, `searxng`, `provider`, `autonomy`, `node`, `work`, `memory`, `deps`, `mcp` and more |
| `nsf knowledge …` | `evolution`, `changes`, `hypotheses`, `calibration`, `graph`, `learning`, `assert`, `rechecks`, `reflect`, `reflections`, `strategy`, `ledger`, `compete` |
| `nsf self` / `nsf internal-state` | The self-description record; the internal-state record and its history |
| `nsf imagine what-if\|questions\|retrospect\|forecast\|scm\|scenarios` | Answers computed on a private copy, labelled imagined, never evidence |
| `nsf llm config\|status\|models\|ask\|usage` | Inference gateway (`nsf setup` points it at the local model; off in an individual made without setup) |
| `nsf voice health\|settings\|transcripts\|forget\|sweep\|selftest` | Voice Cortex |
| `nsf resources [status\|idle\|tick\|unload\|load\|wake]` | Pressure, scheduling and idle unloading |
| `nsf sleep status\|now\|wake\|pause\|resume\|cancel\|tick\|schedule\|config\|report\|history\|agenda` | [Sleep](#sleep): its switch, windows and intensity, a cycle started, woken, paused, resumed or cancelled, its report, history and agenda |
| `nsf services [status\|start\|stop\|restart\|wait\|fetch\|verify\|probe] [NAME…]` | The four included services: the search engine, the local model, memory by meaning, voice ([what is needed from each](docs/platform/SERVICE_CONTRACTS.md)) |
| `nsf mcs status\|predictions\|competencies\|observe\|mode\|proposals\|…` | The [Metaplastic Cognitive System](docs/mcs/README.md): what it has measured, its observation switch (off by default), and the tuning it would propose for your approval (off) |
| `nsf quiet on\|off\|status` | One switch for everything done unasked |
| `nsf acceptance --all` | The first-release milestones as labelled simulations |
| `nsf doctor --db FILE [--path PATH]` | Dependencies, permissions, WAL, integrity, free space, encryption |
| `nsf import-legacy OLD.sqlite` | Import a prototype `live.py` database |

The prototype's learner is kept unchanged as `python -m neuroscifi.legacy_live`, the parity oracle for the new inference.

</details>

### Upgrading an individual you already have

The file format is now schema 27 (17 adds an empty store for imagined content, never evidence: [ADR-049](docs/architecture/ARCHITECTURAL_DECISIONS.md); 18 adds empty tables for knowledge premises, re-check marks, reflections and the improvement ledger, ADR-055; 19 adds one index; [Migrations](docs/operations/MIGRATIONS.md) section 1 lists 20 to 26; 27 adds four empty tables for [sleep](#sleep), which stay empty until you turn it on. At the shipped defaults nothing changes in what your Neuro agent researches, answers or believes). Software of an earlier schema refuses a file a later one has upgraded. The first command that opens an individual made by older software upgrades it, so read [Migrations](docs/operations/MIGRATIONS.md) section 2 first and take a checkpoint. At that first open, once and recorded:

- an individual still on the original graph rule (`gate-v1`) moves to `best-learner-v1`, and an active graph that predicts worse than no graph at all is archived (nothing is deleted);
- datasets you forgot under an earlier version lose the graph weights learned from them, as a forget now does.

```sh
nsf graph migration status --db FILE                   # what it would do, without doing it
nsf config --db FILE --no-graph-rule-migration         # opt out before that first open
nsf graph migration undo --db FILE --owner-approved    # put the old rule and graphs back afterwards
```

## Pocket, the phone interface

Pocket opens on **Presence**: the entity, and under it the ask box once the device is paired and your machine allows research from Pocket (the standard install does), the same box as the console's (a field, a microphone icon and Send; [See it in action](#see-it-in-action) says what the microphone icon does on a phone). The header shows the brain emblem, which returns to Presence, the small entity on the pages that do not show it themselves, and the menu button; the menu lists **Presence**; **Research**, when your machine offers research or this device holds saved answers or questions waiting to send; **Voice**, when your machine offers it; **Field session**, **Memory**, **Evening review**, **Your machine** (pairing, linked devices, notices) and **Appearance**. While sensing, dictation or the voice microphone is on, a chip in the header says so on every page and opens a short list with that capture's own stop; changing page never starts or stops a capture. A report on Pocket shows every claim state the console shows, and the same notes: among them, when a question names a period (for example "this month") and the model's answer rests on no statement dated inside it, a note says so, as it does on the console and in voice.

Run `nsf pocket serve`, open `http://localhost:8765` on that computer, and try a sound or light check. Sensors start off, and nothing leaves the device before pairing. The field workspace works offline, and its optional vault combines sound or device metrics with a goal, a prediction and later feedback. For phones and tablets, follow the [Quick start](#quick-start); the **[Pocket guide](mobile/README.md)** covers the native collectors, offline use and privacy controls.

## Web Cortex: governed web research

On in the standard install: `nsf setup` turns web access on, with Pocket research and research on its own, and records each as the owner's choice. Turning it off is one command, `nsf web config --disable`; research touches nothing on the network while it is off, and a later `nsf setup` keeps it off. Actions do not need it: an action in a place you allowed (a site, a service, a terminal folder allowed the network) still reaches that place, and only that place ([the nervous system](#acting-in-places-you-allow-the-nervous-system)). Only an individual made without `nsf setup` starts with it off, until `nsf web config --enable`. Findings enter memory only as candidates the owner accepts or rejects. In the console, the same switches are under menu → **Privacy and web** → Web settings, and the topics re-checked on a schedule under menu → **Monitors**.

```sh
nsf web ask "What is the capital of Australia?"  # cited report: sources, dates, verification state, contradictions
nsf web deps                                     # installed versions vs newer releases and advisories; installs nothing
nsf web mcp                                      # read-mostly MCP tool server over stdio
```

Pages are read four at a time, with identical outcomes to one at a time; a cancel, web-off or deny is honoured before every request of every kind, and unused read-ahead traffic has a small allowance of its own (`nsf web config --set read_ahead=1` reads one page at a time). Read the [architecture](docs/web-cortex/ARCHITECTURE.md), [claim verification](docs/knowledge/CLAIM_VERIFICATION.md), the [security model](docs/web-cortex/SECURITY_MODEL.md) and the [measured results](docs/web-cortex/TEST_RESULTS.md).

## Sleep

Sleep gives your Neuro agent a night of its own. Inside a window you choose (by default 23:00 to 06:00 every day, by your machine's clock), it works through what it already holds: it looks back over its recent work, tidies its records, researches and re-checks only what its existing rules for research on its own already admit, within the same daily allowance, notes what to follow up, and writes a short report for the morning.

- **It is off until you turn it on.** `nsf setup` does not turn it on.
- **Sleep itself makes no model call, and spends no money unless you set a money cap for the deep intensity.** A research task it starts is ordinary research on its own, done by the research worker the usual way.
- **Nothing it finds is applied by itself.** What its research finds stays provisional, as with all research on its own, and no setting changes.
- **It gives way to you.** When you ask your Neuro agent something, or a voice session is open, the night's work stops at its next step and goes on at a later pass. Quiet (`nsf quiet on`) and a machine short of memory stop it too.

**What one night does.** At most one cycle runs in each window, in six parts:

1. **Looks back.** What was researched, what failed or was refused and why, and how many items were verified.
2. **Tidies.** The usual sweep of expired records (what they taught stays as consolidated readings). It lists duplicate links and contradictions, and settles none of them. It also checks that the file has not grown past its bound.
3. **Researches.** Each subject comes from the same admission as research on its own, with the same rules, order and cooldown. It is charged to the daily allowance of [research on its own](#research-on-its-own-nodes-and-resources) (at most 20 searches a UTC day, for both together). Stored knowledge is re-checked only if you turned that on (`nsf web config --set idle_recheck=true`). Without web access and research on its own, this part is skipped and the rest still runs.
4. **Notes follow-ups.** The hypotheses, predictions and contradictions that the night's research produced go on its agenda, so a later night can take them up.
5. **Lists candidate policies.** Four other ways to choose, order or stop research are listed with their recorded results. Today each reads "not run yet", and none is applied.
6. **Checks and reports.** What the night's research ended as, what went stale or disputed, a dated snapshot of the day's numbers, and the report.

**Sleep, research on its own and MCS.** Sleep's research is research on its own, admitted by the same rules and charged to the same allowance. Sleep reads what the [Metaplastic Cognitive System](docs/mcs/README.md) has measured (while MCS observation is off, its report says "measurement is off") and reports the standing of MCS's first mechanism; it never changes an MCS setting.

**In the console.** Open the menu → **Growth** (under Mind). The **Sleep** card comes first.

- **The switch** turns sleep on. It asks you to confirm, and says the next window and the budget first.
- **Sleep now** starts a cycle at once. Sleep must be on, and it states the budget and asks first.
- **Wake** ends the open cycle; its report is written at the next pass. **Pause**, **Resume** and **Cancel the cycle** are beside it when they apply. A cancelled cycle writes no report, and its research tasks are cancelled.
- **The last report** opens with three plain lines: what it looked over, what it researched, and whether anything needs you. The whole report is behind one disclosure.
- **Under the report:** the agenda, the candidate policies with their results, and the history of cycles. A window that passed with no cycle while sleep was on shows as missed.
- **Schedule, intensity and budget** sets the window for each day, the intensity and the longest cycle.

**In a terminal:**

```sh
nsf sleep status                        # on or off, the next window, the open cycle, and what needs your attention
nsf sleep config --on                   # turn sleep on (--off turns it off and cancels an open cycle)
nsf sleep schedule --daily 23:00-06:00  # the windows (--day sat=off: none that day)
nsf sleep config --intensity light      # light, standard (the default) or deep
nsf sleep now                           # start a cycle now: it states the budget and asks first
nsf sleep wake                          # end the open cycle now; it writes its report (also: pause, resume, cancel)
nsf sleep report                        # the last cycle's report in plain words (--cycle ID for another)
nsf sleep history                       # the cycles, newest first, missed windows included
nsf sleep agenda                        # what it asked and what came of it
```

Each cycle has a fixed budget, set by its intensity:

| Intensity | Minutes of work | Research tasks | Requests / data | Model calls | Money |
|---|---|---|---|---|---|
| `light` | 30 | 4 | 200 / 20 MB | 0 | none |
| `standard` (the default) | 90 | 8 | 400 / 40 MB | 0 | none |
| `deep` | 240 | 12 | 400 / 80 MB | 0 | none, unless you set a cap (`nsf sleep config --money`) |

Minutes of work count only the time sleep itself is working. A cycle also ends when its window ends, or after the longest cycle, which is by default the intensity's minutes (`nsf sleep config --duration`). Because a task's usage is read when the task finishes, one task can take a cycle past a cap.

<table>
<tr>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-sleep-off-dark.png">
  <img src="docs/assets/screenshots/console-sleep-off-light.png" alt="Owner console, Growth, the Sleep card with sleep off: Sleep is off; if you turn it on, the first window is tonight 23:00 to tomorrow 06:00; when sleep is on, your Neuro agent works through the records already held, at most 90 minutes of work and 8 research tasks a cycle, no model calls and no money; research during sleep is charged to the daily allowance for autonomous research and nothing is applied without you; the switch, off; the Sleep now button, with Not now: sleep is off; History: no cycle has run yet; and the closed section Schedule, intensity and budget">
</picture>
<br><b>Sleep, off.</b> As every individual starts: the card says what the first window would be, what a cycle does and its budget, and Sleep now waits until sleep is on.
</td>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/console-sleep-report-dark.png">
  <img src="docs/assets/screenshots/console-sleep-report-light.png" alt="The Sleep card the morning after a night: sleep is on, no cycle is open, the next window tonight 23:00 to 06:00; the switch, on, and Sleep now; the last report of the cycle from 23:00 to 23:30, started by the schedule and completed with nothing left to do, under a minute of work, 2 research tasks and 15 requests: looked over the records, 2 research tasks queued with 1 kept provisional and 1 unresolved, and nothing needs you; the whole report and its technical detail closed; the agenda, kept provisional 1 and unresolved 1; four candidate policies, each Not run yet, and none of them changes the model's weights; and the history with last night's window">
</picture>
<br><b>Sleep, the morning after.</b> The last report in three plain lines, the rest behind one disclosure; the agenda; the candidate policies, each "not run yet"; the history.
</td>
</tr>
</table>

Both pictures are the real console on seeded scratch instances ([how they are made](docs/assets/screenshots/README.md)): the night's research ran through sleep's real steps, and the research worker's results were written in for the picture.

**What runs it.** Sleep has no process of its own: a pass every 15 minutes opens, continues and closes its cycles, so a night usually starts within about 15 minutes of its window opening. If you are using your machine, quiet is on, or memory is short, it starts later, and a window that passes with no cycle is recorded as missed. `nsf start` always runs that pass, which does nothing while sleep is off. On a system installed with `deploy/install.sh`, the research timer runs it once you enable it (`sudo systemctl enable --now neuroscifi-webcortex-tick.timer`). When neither runs, the card says "Nothing on your machine starts sleep by itself yet, so no cycle will run", and `nsf sleep status` says so too.

**What has been shown, and what has not.**

- **Shown, in a recorded demonstration** ([record](docs/quality/evidence/sleep_demo.json), written by `scripts/sleep_demo.py` on the DGX Spark):
  - a cycle opens by itself when its window opens, and completes;
  - it survives a process killed in the middle of a step: the next pass takes it over, with no step or research task made twice;
  - it yields to a question from you at its next step, and goes on later;
  - it obeys quiet, and your pause, resume, wake and cancel;
  - an individual with sleep off stays identical, table for table, to its twin.

  Most of the demonstration ran with a simulated clock and research worker. One part ran on the real clock under `nsf start`, with web access off, so that night researched nothing. One cycle with two research tasks added about 20 KB to the file.
- **Not shown: that sleep makes your Neuro agent better.**
  - With its defaults it cannot show that, by construction: it researches what research on its own would admit anyway, by the same rules.
  - Only a candidate policy could show a gain. None is active, and each reads "not run yet".
  - In the evaluation's development sample, sleep's research had no allowance left to work with.
  - No held-out test has been made.
- **Not run:** nothing has run on macOS, and no week-long or month-long run on a live individual exists yet.

Details: [overview](docs/sleep/README.md) · [operations](docs/sleep/OPERATIONS.md) · [known limitations](docs/sleep/KNOWN_LIMITATIONS.md) · [architecture](docs/sleep/ARCHITECTURE.md) · [preregistration](docs/sleep/PREREGISTRATION.md) · [results](docs/sleep/RESULTS.md).

## Files in, results out (Project OMNIMIND)

Hand your Neuro agent a file, and you are told what the file is and what can be read from it. Ask for a result, and your Neuro agent decides the form, makes it and checks it. This is part of `main` (schema 21) and on in the standard install: the commands below work in any individual, the console's "Made and kept" view is on, and `nsf setup` turns on handing files over from the console page and remembering which results you keep, each recorded as the owner's choice.

Turn them off with `nsf config --console-artifact-upload off` and `nsf config --form-learning off`; a later `nsf setup` keeps off what you turned off, and `nsf setup --without files` declines both from the start. Using what was remembered to choose the form of a result stays your own switch (`nsf config --form-learning apply`), because that learner's examination established nothing (the last row of the table below). An individual made without `nsf setup` starts with upload and remembering off.

```sh
nsf inspect report.pdf                                   # what the file is and what can be read; nothing is kept
nsf artifact add visitors.csv report.md                  # kept beside your individual, where forget and restore reach it
nsf artifact make visitors.csv -r "compare visitors by month"    # the form that fits (a sentence, a table, a chart), checked
nsf artifact list                                        # what is kept, each with its ID
nsf artifact relate ID ID --question "how many rows?"    # two kept files compared by measurement; shown, never stored
nsf artifact forget ID                                   # gone, with everything made from it
```

- **Take in a file.** It is identified by its content, decoded within limits in a guarded child process (66 readers: tables, documents, trees, code, notebooks, archives, SQLite, lossless images, uncompressed sound, MIDI, meshes, maps, arrays) and kept beside the individual. Compressed images, compressed audio and video are identified and their structure reported; their content is not decoded, and no model sees or hears.
- **Make a result.** The form is decided first and the reason is kept. An independent reader of the made bytes checks every result before it is kept, and whatever the system makes is never evidence and can never be cited in a claim.
- **Relate two files.** What one file measures is compared with what the other states. The answer is shown and never stored.
- **Hand over only files you trust.** Reading stays in a guarded child process with hard limits, nothing is ever fetched or run, and a file that points outside itself, or carries a macro or script, is read with a plain note. An attack on the reader is meant to refuse the whole file, but that is not yet reliable: of 72 unseen hostile files, 70 were refused and 2 were answered (the table below). That holds for a file handed over in the console and for `nsf artifact add` alike: both go through the same intake.

<table>
<tr>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/omnimind-table-dark.png">
  <img src="docs/assets/screenshots/omnimind-table-light.png" alt="A table the owner handed over, shown in the console as it was read: 12 months and 2 columns, what was made from it, the report that describes it, and one plain line per column">
</picture>
<br><b>A file, taken in.</b> The table as it was read, what was made from it, the report that describes it, and what the reader measured in each column.
</td>
<td width="50%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/omnimind-chart-dark.png">
  <img src="docs/assets/screenshots/omnimind-chart-light.png" alt="A bar chart of visitors by month that your Neuro agent made from the table, marked Made by NeuroSciFi, not evidence, with the line that an independent reader checked it">
</picture>
<br><b>A result, made and checked.</b> Asked to "compare visitors by month", it made a bar chart, marked it "not evidence" and had an independent reader check the file.
</td>
</tr>
<tr>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/omnimind-relate-dark.png">
  <img src="docs/assets/screenshots/omnimind-relate-light.png" alt="A document your Neuro agent made from the table and the report: its section How the sources relate says the two agree on 12 rows, with the line that such answers are shown only and never stored">
</picture>
<br><b>Two sources, compared by measurement.</b> The report states 12 rows and the reader counted 12. The answer is shown only, never stored.
</td>
<td valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/screenshots/omnimind-refused-dark.png">
  <img src="docs/assets/screenshots/omnimind-refused-light.png" alt="An upload refused in the console: the page says the picture was not kept because its markup declares an entity, and below it a workbook is shown as a table with the note that its macro was not run">
</picture>
<br><b>A hostile file, refused in plain words.</b> The picture's markup declares an entity, so it is not kept. Below it, a workbook's sheet is read and its macro is not run.
</td>
</tr>
</table>

Every screenshot is the real console on a seeded scratch instance ([how they are made](docs/assets/screenshots/README.md)).

Every examination was written before the code it tests, on synthetic files. Each unseen set is looked at once, under a rule committed beforehand.

| Measured | Result | Standing |
|---|---|---|
| Intake, honest "cannot", compound files, made results, transforms | First unseen set, all seven families: 629 right, 17 "cannot", 6 wrong, 0 failed of 652. None of the 6 wrong were in these five | **Supported** on unseen cases |
| Disguised or unknown files | First unseen set: 3 answered falsely. Second, after a fix: 5 wrong of 171. Third, after fixing by class of failure: **207 right of 207**, 0 wrong, 0 failed (needed: 190 and no wrong answer) | **Supported** on unseen cases since the third look (2026-11-28) |
| Hostile files | First unseen set: 3 answered instead of refused. Second, after a fix: 11 of 62 answered. Third: **70 of 72 refused, 2 answered** (needed: 66 refused and none answered) | **Not supported.** One file of the class `checksum_damage` and one of `inject_new_carriers` were answered (the sealed set's own class names; not diagnosed) |
| Relating two files | First unseen set: 6 wrong of 78. Second: right on 47 of 80 decidable cases. Three new comparisons were then built three times and each was broken by a fresh reviewer (24 of 27, 30 of 56 and 31 of 63 new pairs wrong). The last review still got 20 wrong answers from 148 pointed questions | **Not supported.** The three comparisons are withdrawn; every answer is shown only and never stored |
| Form planner, learner | Looked at once, but two controls were not run | **Void** by the rule: establishes nothing |

The third unseen set was looked at once, on 2026-11-28, after two reference runs reproduced their expected figures. It is a third sample written the same way as the first two, so a pass says the fixes reach new files of that kind and nothing about files written another way. The two hostile files that were answered are not diagnosed: the set stays sealed, its cases are never scored again, and a further fix needs a fourth set written first. Until then NeuroSciFi does not claim that hostile files are refused; reading stays inside a guarded child process with memory and time limits either way.

Details: [overview](docs/omnimind/README.md) · [runbook](docs/omnimind/RUNBOOK.md) · [benchmark and rules](docs/quality/OMNIMIND_BENCHMARK.md) · [final report](docs/omnimind/FINAL_REPORT.md).

## Acting in places you allow (the nervous system)

Your Neuro agent can also do things for you: rename and sort files in a folder, run a few kinds of commands in a terminal folder, call a service's tools, fill in a page, and, on a practice phone, change an app. This is the nervous system: it looks at the place, says what it wants to do and what it expects to see, acts through the most structured way the place offers, looks again, and checks the result.

- **It is off until you allow a place.** You allow one place at a time (a folder, a website, a terminal folder, a service, a desktop application, a phone app), up to one level of risk: look only, changes that can be undone, lasting changes, sending things out of your machine, or changes that cannot be undone. Without a grant your individual behaves exactly as before. `nsf setup` asks, only in a terminal, whether to allow one folder you type; Enter skips.
- **One check decides every action.** The model proposes; code decides, against your grant, the risk your own words allow and daily budgets. Nothing a page or a file says can widen that. A refusal says why, and when a permission is missing you get one question with the command that would allow it.
- **It says how it checked.** "Done and checked" only when another reading confirmed the result; otherwise "done, not independently checked".
- **It may propose procedures from what it did.** A procedure (a skill) is tried in a copy first and becomes active only when you adopt it (`nsf nervous skills`, `nsf nervous promote`). Learning runs in Sleep or in the worker's idle time, replays only by default, and never acts in a place on its own.
- **Actions start from the console's ask box or `nsf web ask`, and do not need web access**: with it off, an action still runs in the places you allowed (a site you allowed included) and research waits. Pocket and voice cannot start one yet.

```sh
nsf nervous grant files ~/Documents/inbox --up-to persistent    # allow one folder, up to lasting changes
nsf nervous grants                                              # what is allowed, and what was used today
nsf nervous status                                              # places, today's actions, results by level, skills
nsf nervous explain                                             # the newest action task, step by step (--trace: its events)
nsf nervous probe                                               # what each level can do on your machine right now
nsf nervous stop                                                # stop every action now (--revoke: revoke every grant too)
nsf nervous resume                                              # allow actions again
nsf nervous revoke ID                                           # revoke one grant (--all: every one)
nsf nervous trash list                                          # what removals put in the trash, and where from
nsf nervous trash restore ENTRY                                 # put one back (never over something there now)
nsf nervous trash empty --older-than 30                         # delete for good what is older (asks you first)
```

Removals go to a trash folder inside the allowed folder unless you made the grant with `--delete-for-good`; only your `nsf nervous trash empty` deletes from it for good. Within a grant the model still chooses which allowed change to make: a wrong but allowed change is bounded by the grant and the trash, not prevented.

**What is shown and what is not.** The machinery is built and tested with a scripted model; the vision model found 98.3 % of 60 targets in a live test of the product's own code, and a virtual practice phone on your machine passed 5 of 5. No task has run with the live answer model, no public benchmark has run, and **nothing shows that your Neuro agent became better at anything through it**: the only figures are development figures with a stand-in for the model. With that stand-in the whole cycle runs (a procedure is made from checked tasks, tried in a copy, adopted by the owner, then carries a later task with fewer model calls, and the result is still checked), but it did not change how many tasks came out right. One sentence of the console changed: with web access off it now says "Without web access, your Neuro agent does not contact the network, except to act in a place you allowed." No picture in this README shows that card, so there is no new picture. Where it stands, part by part: [docs/nervous/STATUS.md](docs/nervous/STATUS.md).

## Privacy, security and trust

| Principle | How it holds |
|---|---|
| **Loopback by default** | The console listens on 127.0.0.1 with a session token made at each start, and Host and Origin checks. SearXNG (8888), vLLM (8811), ASR (18431), TTS (18432) and the memory server (18441, 18442) are published on 127.0.0.1 only; the run scripts refuse any other bind. Containers run read-only, without capabilities, from digest-pinned images; keys are generated outside git (0600). The run scripts send a key only to their own container's port; the services do not yet check who holds the answer model's port while it is stopped ([open item](docs/acceleration/ENGINEERING_PLAN.md)). |
| **On by the owner's recorded choice, off in one command** | `nsf setup` turns on web access, Pocket research, autonomy, upload of files from the console and remembering which results you keep, each recorded with who and when. Each turns off in one command (`nsf web config --disable`, `nsf web config --no-pocket-research`, `nsf web autonomy disable`, `nsf config --console-artifact-upload off`, `nsf config --form-learning off`; `nsf setup --no-autonomy` and `--without files` leave them off from the start), and a later `nsf setup` keeps off what you turned off. Push, JavaScript rendering, remote inference, idle unloading, audio retention and [sleep](#sleep) stay off unless you ask (`--push`, `--idle`; sleep: the console switch or `nsf sleep config --on`, recorded with who and when). An individual made without `nsf setup` starts with all of them off. News rendering for a person's news question is on with web access (`--no-news-render`). |
| **Paired devices are checked both ways** | HTTPS from a private CA limited to its names; each device pins your machine's key and refuses any reply without a valid signature; a node signs its requests with a key the owner enrolled. |
| **Consent before capture** | The microphone needs recorded consent per device, a visible indicator and the single capture lease; the server refuses audio otherwise. |
| **No raw audio by default** | Audio stays in memory per utterance (at most 30 s); retention is an owner setting with a 1–168 h TTL. |
| **Evidence over generation** | Model text never changes a claim's state or becomes knowledge; web text never edits a belief, graph or weight. Sensitive voice commands need a same-session confirmation within 60 s. |
| **Forgetting with tombstones** | `nsf forget`, `nsf web forget` and `nsf voice forget` cascade and leave payload-free tombstones; a restore replays them, so forgotten records do not come back. |

### What leaves the host

| What | To whom | When |
|---|---|---|
| Search queries, after the privacy screen and local-context stripping | SearXNG's upstream engines, Brave with a key, the structured APIs | Web access on |
| Page fetches with an honest User-Agent, robots.txt respected | The sites read | Web access on |
| An action's operations | The one site, service or network a grant of yours allows | An action task in that place, web access on or off |
| A news page's own sub-requests, rendered in the Chromium sandbox | That news site and the hosts it loads | A person's news question, one page per task |
| An **empty** push (the service learns the device's push address, your machine's public IP and VAPID key, and the time) | The device browser's push service only, over pinned HTTPS | Push turned on |
| Model prompts, privacy-screened; private memory needs a second authorisation | A model endpoint off this host | Only with `nsf llm config --remote-allowed` (https) |

Pocket traffic stays between the host and your devices. The individual, audio, transcripts, keys and model weights stay on the host.

## Packed graphs, restored skills and verified archives

<div align="center">
<img src="figures/graph_recall.png" alt="Two saved graphs, the connections added or lost between them, and the graph retrieved at each scored step as the true context switches" width="88%">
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

## Reproduce the research

```sh
python scripts/reproduce.py
OPENBLAS_NUM_THREADS=1 python -m neuroscifi.lab.profile_device --device cpu
```

`reproduce.py` runs all eight deterministic analyses into temporary files and checks them against [`evidence/`](evidence) to numerical tolerance. The earlier human-data analyses and CPU comparisons are in [`research/`](research) ([workflow](research/README.md)); results measured on the DGX Spark (GB10) are in [`docs/quality/evidence/`](docs/quality/evidence). No program here changes device services, boot settings or drivers.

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

### Comparing TensorRT-LLM (optional, owner-run)

On a DGX Spark only, `scripts/trtllm_compare.py` measures TensorRT-LLM against the vLLM answer model. It needs the answer model stopped for 15 to 35 minutes (estimated), so it runs only when you start it: `python scripts/trtllm_compare.py --dry-run` shows the plan and stops nothing; `--yes` runs the window and always puts vLLM back as it was ([how it works](docs/acceleration/NVIDIA_ASSESSMENT.md)).

## Testing and verification

```sh
bash scripts/check.sh                       # ruff, unit and integration tests, JavaScript checks, reproduction
bash scripts/e2e.sh                         # browser end-to-end: console, Pocket, Presence, voice, accessibility
nsf acceptance --all                        # simulated first-release milestones
python scripts/guard_differential.py compare   # the answer guard against its attack-tested reference
```

| Gate | Result |
|---|---|
| Quality gate (`bash scripts/check.sh`) | **18335 tests** in the suite (collected on 2026-12-10), some skipped unless asked for (live-service and platform tests, opt-in benchmark runs); the 26 JavaScript checks pass. On the DGX Spark the tests are run folder by folder; CI runs them as 13 jobs side by side |
| Browser end-to-end (`tests/e2e`) | **810 tests** in Chromium, in 42 files (collected on 2026-12-09; 2 tests for WebKit only are left out), each file run alone; a test aborted by a change of the host's network is run once more and named. The two voice files use the running speech services. One Pocket shell test failed once in an earlier pass (once in five runs of its file); the cause is not known. The same tests can run in Playwright's WebKit, in a container; that is not Safari ([Testing](docs/operations/TESTING.md)) |
| Acceptance scenarios | 7 of 7 pass ([pre-registered](docs/quality/PREREGISTRATION_D1.md) D-1 redesign) |
| Reproduction | 8 of 8 analyses within tolerance |
| Answer guard differential | 1,937 inputs against the attack-tested reference: 0 unexplained differences, every change stricter or a proven exact restatement |
| Two-account install (`scripts/two_account_check.py`) | 57 of 57 checks with two real accounts, planted-link attacks included |

CI runs the quality gate, the simulated milestones and the browser tests with an accessibility check on every push and pull request. A second workflow runs platform probes on GitHub's macOS machines on every push, and the same tests there every night and when started by hand; it is for information only (its probe job fails only when a probe itself breaks) and is not a check a change must pass to merge ([what it records](docs/platform/evidence/macos-ci/README.md)). Its first run, on GitHub's own macOS machine and not on a Mac Studio: 13,398 of the tests passed there, 470 did not and 52 were skipped, before any macOS work on them. Verified on the DGX Spark without root: the units' sandbox enforced by the kernel ([hardening](docs/operations/HARDENING_VERIFICATION.md)), Pocket's TLS chain with negative controls ([TLS](docs/operations/TLS.md#3-verified-on-the-reference-host-2026-11-22)), LUKS2 storage and zram swap, a 7-day accelerated autonomy soak that passed its six checks on 2026-11-22 ([soak](docs/autonomy/RESEARCH_POLICY.md#9-soak-results); in two reruns on 2026-12-07 its heap-growth check failed and the other five passed, [Sleep baseline](docs/sleep/BASELINE.md) finding 1), a live remote-inference contract ([remote inference](docs/architecture/COGNITIVE_INFERENCE.md#8-remote-providers-live-contract-2026-11-22)) and push through Google's FCM.

Release status: [0.7.0 release acceptance](docs/qa/V0.7.0_RELEASE_ACCEPTANCE.md). All simulated results specify their hidden variables, source graphs and assumptions in code; the reference model, the sensory front end and the graph benchmark are separate components, and their results do not amount to an integrated human-level system.

<details>
<summary><b>Repository layout</b></summary>

```text
neuroscifi/
├── src/neuroscifi/
│   ├── instance/        persistent individual: beliefs, executive, governance, memory, graphs, checkpoints
│   ├── webcortex/       governed web research, claim verification, knowledge evolution, autonomy, nodes
│   ├── inference/       model-independent OpenAI-compatible inference gateway
│   ├── artifacts/       files in, results out: detection, guarded readers, relating, making, checking, the store
│   ├── voice/           Voice Cortex: engines, bridge, capture hub, transcripts, Voice check
│   ├── presence/        Presence Cortex: state aggregator and renderer
│   ├── resources/       memory and GPU monitoring, scheduling policy, idle unloading
│   ├── sleep/           sleep: windows, budgets, the resumable cycle and its phases, agenda, report
│   ├── mcs/             Metaplastic Cognitive System: prediction ledger, competence, the first mechanism (off)
│   ├── nervous/         acting in places you allow: authority, grants, levels, the loop, skills, the device mesh
│   ├── stack/           the four included services: pinned weights catalog, fetch, start, status, contract probe
│   ├── console/         loopback owner console
│   ├── pocket/          phone bridge, private CA, push and web client
│   ├── lab/             deterministic research analyses and benchmarks
│   ├── acceptance/      simulated first-release scenarios
│   ├── vendor_tufazip/  pinned upstream arithmetic coder
│   └── cli.py           the `nsf` command
├── deploy/              installer, systemd units, searxng/, vllm/, memory/, voice/, open-websearch/
├── tests/               unit, integration, JavaScript and browser end-to-end suites
├── scripts/             gate, benchmarks, reproduction, guard differential, two-account check
├── evidence/            reference outputs for the reproduction (numerical tolerance 1e-9)
├── research/            human-data workflow, timing runs and inputs
├── mobile/              Pocket guide and native Android and iOS collectors
├── docs/                architecture, knowledge, autonomy, voice, presence, operations, review and QA records
└── Architecture.md      the architecture brief (PDF alongside)
```

</details>

## Documentation

| Area | Documents |
|---|---|
| **Architecture** | [System architecture](docs/architecture/SYSTEM_ARCHITECTURE.md) · [Decisions (ADRs)](docs/architecture/ARCHITECTURAL_DECISIONS.md) · [Cognitive inference](docs/architecture/COGNITIVE_INFERENCE.md) · [Resource scheduling](docs/architecture/RESOURCE_SCHEDULING.md) · [API contracts](docs/architecture/API_CONTRACTS.md) · [Requirements matrix](docs/architecture/REQUIREMENTS_MATRIX.md) |
| **Web Cortex** | [Architecture](docs/web-cortex/ARCHITECTURE.md) · [Memory integration](docs/web-cortex/MEMORY_INTEGRATION.md) · [Search and acquisition](docs/web-cortex/SEARCH_AND_ACQUISITION.md) · [SearXNG](docs/web-cortex/SEARXNG_INTEGRATION.md) · [Search providers](docs/web-cortex/SEARCH_PROVIDER_STRATEGY.md) · [Security model](docs/web-cortex/SECURITY_MODEL.md) · [Measured results](docs/web-cortex/TEST_RESULTS.md) |
| **Knowledge** | [Claim verification](docs/knowledge/CLAIM_VERIFICATION.md) · [Knowledge evolution](docs/knowledge/KNOWLEDGE_EVOLUTION.md) · [Continual learning](docs/knowledge/CONTINUAL_LEARNING.md) |
| **Autonomy** | [Research policy](docs/autonomy/RESEARCH_POLICY.md) |
| **Voice** | [Cognitive voice bridge](docs/voice/COGNITIVE_VOICE_BRIDGE.md) · [Streaming and transcripts](docs/voice/STREAMING_AND_TRANSCRIPTS.md) · [Voice validation](docs/voice/VOICE_VALIDATION.md) · [Voice UAT](docs/voice/VOICE_UAT_RESULTS.md) |
| **Presence** | [Architecture](docs/presence/PRESENCE_CORTEX_ARCHITECTURE.md) · [Visual design](docs/presence/VISUAL_DESIGN_SYSTEM.md) · [State mapping](docs/presence/COGNITIVE_STATE_MAPPING.md) · [Accessibility](docs/presence/ACCESSIBILITY.md) · [Character](docs/presence/CHARACTER.md) · [Motion engine](docs/presence/MOTION_ENGINE.md) · [Living entity: status](docs/living/STATUS.md) · [Living entity: baseline](docs/living/BASELINE.md) · [Shell architecture](docs/ui/PRESENCE_ARCHITECTURE.md) · [Responsive spec](docs/ui/RESPONSIVE_SPEC.md) · [Design system](docs/ui/DESIGN_SYSTEM.md) |
| **Operations** | [Runbook](docs/operations/RUNBOOK.md) · [Pocket guide](mobile/README.md) · [TLS for Pocket](docs/operations/TLS.md) · [Environment](docs/operations/ENVIRONMENT.md) · [Migrations](docs/operations/MIGRATIONS.md) · [Hardening verification](docs/operations/HARDENING_VERIFICATION.md) · [Testing](docs/operations/TESTING.md) · [Service contracts](docs/platform/SERVICE_CONTRACTS.md) |
| **Engineering review** | [Overview](docs/acceleration/README.md) · [Engineering plan](docs/acceleration/ENGINEERING_PLAN.md) · [Performance](docs/acceleration/PERFORMANCE.md) · [Regression report](docs/acceleration/REGRESSION_REPORT.md) · [Verification report](docs/acceleration/VERIFICATION_REPORT.md) · [NVIDIA assessment](docs/acceleration/NVIDIA_ASSESSMENT.md) |
| **Cognitive Genesis** | [Overview](docs/genesis/README.md) · [Architecture audit](docs/genesis/COGNITIVE_ARCHITECTURE_AUDIT.md) · [Research assessment](docs/genesis/RESEARCH_ASSESSMENT.md) · [Gap matrix](docs/genesis/COGNITIVE_GAP_MATRIX.md) · [Roadmap](docs/genesis/IMPLEMENTATION_ROADMAP.md) · [Wave 0](docs/genesis/WAVE0.md) · [Cognitive benchmark](docs/quality/COGNITIVE_BENCHMARK.md) |
| **Project OMNIMIND** | [Overview](docs/omnimind/README.md) · [Capability audit](docs/omnimind/CAPABILITY_AUDIT.md) · [Architecture](docs/omnimind/ARTIFACT_ARCHITECTURE.md) · [Benchmarks](docs/omnimind/BENCHMARKS.md) · [Runbook](docs/omnimind/RUNBOOK.md) · [Final report](docs/omnimind/FINAL_REPORT.md) |
| **Metaplastic Cognitive System** (the prediction ledger and the first mechanism built; the mechanism off, no look run) | [Overview](docs/mcs/README.md) · [Architecture audit](docs/mcs/COGNITIVE_ARCHITECTURE_AUDIT.md) · [Research assessment](docs/mcs/RESEARCH_ASSESSMENT.md) · [Capability matrix](docs/mcs/CAPABILITY_MATRIX.md) · [Architecture](docs/mcs/ARCHITECTURE.md) · [Evaluation plan](docs/mcs/EVALUATION_PLAN.md) · [Preregistration](docs/mcs/PREREGISTRATION.md) · [Baseline](docs/mcs/BASELINE.md) · [Forget rules](docs/mcs/FORGET_RULES.md) · [Known limitations](docs/mcs/KNOWN_LIMITATIONS.md) |
| **Sleep** (off by default; not shown to make your Neuro agent better) | [Overview](docs/sleep/README.md) · [Operations](docs/sleep/OPERATIONS.md) · [Known limitations](docs/sleep/KNOWN_LIMITATIONS.md) · [Architecture](docs/sleep/ARCHITECTURE.md) · [Research assessment](docs/sleep/RESEARCH_ASSESSMENT.md) · [Capability matrix](docs/sleep/CAPABILITY_MATRIX.md) · [Preregistration](docs/sleep/PREREGISTRATION.md) · [Baseline](docs/sleep/BASELINE.md) · [Results](docs/sleep/RESULTS.md) |
| **Nervous system** (off until you allow a place; not shown to make your Neuro agent better) | [Status](docs/nervous/STATUS.md) · [Architecture](docs/nervous/ARCHITECTURE.md) · [Capabilities](docs/nervous/CAPABILITIES.md) · [Traces](docs/nervous/TRACES.md) · [Known limitations](docs/nervous/LIMITATIONS.md) · [Compatibility](docs/nervous/COMPATIBILITY.md) · [Assimilation](docs/nervous/ASSIMILATION.md) · [Registration (draft)](docs/nervous/REGISTRATION.md) |
| **QA and research** | [0.7.0 release acceptance](docs/qa/V0.7.0_RELEASE_ACCEPTANCE.md) · [Release decisions](docs/qa/RELEASE_DECISIONS.md) · [Known limitations](docs/qa/KNOWN_LIMITATIONS.md) · [Acceptance criteria](docs/quality/ACCEPTANCE_CRITERIA.md) · [Research workflow](research/README.md) |

## License

Copyright © 2026 Rohn Springfield.

NeuroSciFi is free software: you can redistribute it and/or modify it under the terms of the **[GNU Affero General Public License v3.0 or later](LICENSE)** (`AGPL-3.0-or-later`), as published by the Free Software Foundation. It is distributed WITHOUT ANY WARRANTY; see the license for details.

The AGPL extends the GPL to network use. If you run a modified version that users interact with over a network, such as the Pocket bridge or the owner console, you must offer those users the corresponding source code (section 13).

**SearXNG** is also AGPL-3.0-or-later. NeuroSciFi does not import, link or vendor its code. It runs the upstream image as a separate process and talks HTTP to it. The deployed instance is *modified*: the honest-User-Agent patch is generated at start from the pinned upstream file, and no patched SearXNG file is committed. The instance is loopback-only, so its only user is the owner. If you expose it to anyone else, add a source offer first. See [SEARXNG_INTEGRATION §9](docs/web-cortex/SEARXNG_INTEGRATION.md#9-agpl-30-review).

The vendored TufaZip code in `src/neuroscifi/vendor_tufazip` keeps its upstream MIT `LICENSE` and `NOTICE`. Model weights are not part of this repository and carry their own licences. The wordmark is set in Adwaita Sans (SIL Open Font License 1.1).

<div align="center">
<br>
<img src="docs/assets/brand/neuroscifi-icon.svg" alt="NeuroSciFi" width="72">
<br>
<sub>Predict · Calibrate · Remember · Grow</sub>
</div>
