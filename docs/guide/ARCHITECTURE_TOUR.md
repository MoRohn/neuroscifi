# Architecture

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/architecture/neuroscifi-architecture-dark.svg">
  <img src="../assets/architecture/neuroscifi-architecture-light.svg" width="100%"
       alt="NeuroSciFi architecture, drawn over a faint NeuroSciFi brain icon. On the left, the clients where you ask: Pocket, every screen with the Presence entity and one ask box, the console, nsf and MCP, voice, and your files. In the middle, one host, your machine: the parts that receive each question, research on its own (on) and Sleep (on), one orchestrator, Web Cortex, the inference gateway and evidence guard, knowledge evolution, the individual with the resource scheduler and MCS beside it, Files in, results out, and the services that listen on loopback only. On the right, the external services, which receive only screened queries, page fetches and empty pushes">
</picture>

Everything runs on one host, your machine, which holds the individual and runs every service; only screened searches, page fetches and empty pushes go out. The picture's top corner names the two reference machines ([Requirements](REQUIREMENTS.md#requirements)): NeuroSciFi is built and tested on an NVIDIA DGX Spark; support for the Apple Mac Studio is being built and has not yet been run on one. The faint drawing behind the picture is the NeuroSciFi brain icon. The numbers follow the picture's legend:

1. **You ask, or your machine starts research.** A question from the console, Pocket, voice, `nsf` or MCP reaches one orchestrator, with one privacy screen, one web switch and one set of budgets, so a typed, spoken or Pocket question takes the same path. On every screen it starts in one ask box, "Ask anything…", whose microphone switches to voice, beside the Presence entity, which shows only what your Neuro agent is really doing.
2. **Screened queries and page fetches go out.** Only privacy-screened search queries and page fetches, under an honest User-Agent and within each site's robots.txt, leave the host. No private data goes with them.
3. **Only verified evidence reaches the gateway.** Web Cortex plans the search, finds and reads sources, turns their text into dated, cited claims and tests each claim against independent sources. Only the evidence that passes goes on to the inference gateway, and only verified claims become knowledge candidates.
4. **The local model writes; the guard checks.** The local model, which, like the other Docker services, listens on 127.0.0.1 only, writes the answer from the verified evidence, and the evidence guard checks each sentence's citations, claim states and numbers and refuses what it cannot confirm; model text never changes a claim's state. When you name no kind of research, the model also picks one, from the question and a few counts and yes-or-no facts about what is remembered, never the remembered text.
5. **The cited answer comes back to you.** It goes to the console, voice or Pocket. A closed Pocket receives an empty push, then fetches the answer and checks the host's signature on it.
6. **You accept what becomes knowledge.** Knowledge candidates and the findings of research on its own reach you as questions, and nothing enters the individual until you accept it.
7. **A file goes in; a checked result comes out.** A file you hand over in the console or with `nsf artifact` is read in a guarded child process within hard limits. An independent reader checks every result, which is kept beside the individual and never used as evidence ([Files in, results out](FILES.md#files-in-results-out-project-omnimind)).

Research on its own and Sleep start by themselves, not from a question, and share one admission and one daily allowance. Research on its own is on in the standard install; after `nsf init` without `nsf setup`, web research and research on its own are both off. [Sleep](SLEEP.md#sleep) is on in the standard install; in a night window you set, it looks back, tidies, reports and researches only what the existing admission admits, within the same daily allowance. Sleep itself makes no model call, and nothing it finds is applied by itself.

Beside the individual are the resource scheduler, which keeps one pressure level from memory and GPU and serves audio first, and MCS, the Metaplastic Cognitive System, which scores competence only on outcomes the system did not produce itself. MCS's observing and adapting are off until you turn them on, and nothing shows that it helps. The self-description (`nsf self`) is built from the individual.

Full design: [System architecture](../architecture/SYSTEM_ARCHITECTURE.md) and [Architectural decisions](../architecture/ARCHITECTURAL_DECISIONS.md).
