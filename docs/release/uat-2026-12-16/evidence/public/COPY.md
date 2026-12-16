# Replacement copy for README, site and get/ (lane public, 2026-12-16)

Written for the product **after** a release that includes S-main (the qualified build named in `release/QUALIFIED.json`,
and the site deployed from it: see REPORT.md PUB-01). Owner rules kept: no evaluation caveats; no stronger claim where a
caveat left; decision facts stay (beta, off by default, hardware, "expect it to miss often"); brain icon first;
"your machine"; "your Neuro agent"; pictures are three devices in three states; signature brain, architecture graphic and
identity kept. Net effect (estimated by hand, not counted by a tool): get/ about 400 words shorter (the Mac step and two
questions), README and site a little shorter; the only additions are three one-line decision facts (conversation needs
the local model).

Each item: **where** · before → after · why (finding or claim id from claims.tsv).

## README

1. **What it is, bullet "It lives here."**
   Before: "Everything runs on your machine: its services listen on loopback only, and Pocket's bridge on your own network. What goes out is privacy-screened searches, page fetches, empty push notifications, and what you allow it to do in places you grant."
   After: "Everything runs on your machine; its services listen only to it, and Pocket only on your own network. What goes out: screened web searches and the pages it reads (also when it researches on its own, up to 20 searches a day), an empty notification if you turn push on, and what it does in places you allow."
   Why: R05 (research on its own was missing; "privacy-screened" promises more than a pattern screen).

2. **Bullet "You can just talk."**
   Before: "Say something about your day, an idea or a piece of work, and it answers in conversation; ask about the world, and it researches with sources. It learns how you like to be talked to, not to agree with you."
   After: "With the local model of the standard install, say something about your day or an idea and it answers in conversation; ask about the world and it researches with sources. It learns how you like to be talked to, not to agree with you."
   Why: R03 (conversation needs the local answer model; a core install has none).

3. **Bullet "It shows you what it is doing."**
   Before: "... moves only for what your Neuro agent is really doing, never an invented mood, and takes its shape from what the two of you are talking about."
   After: "... is always gently alive; what it shows (listening, reading, acting, resting) comes from what your Neuro agent is really doing, never an invented mood, and its shape follows what the two of you talk about."
   Why: R10 (it moves at rest too; the old sentence reads as "every movement is work").

4. **Memory and knowledge row.** "forgetting cascades and stays forgotten" → "forgetting goes through every record made from what you forget".
   Why: R18 (a report that quoted the item keeps its text, marked; the site already says so in its fold).

5. **Trust and observability row.**
   Before: "Any type of question it asks before going ahead can be skipped from then on, by you only, and the record says so."
   After: "Most questions it asks before going ahead can be skipped from then on, by you only; the record says so."
   Why: R15 (two types are always asked: `instance/approvals.py:72-79`).

6. **Procedural intelligence row.** "a promoted skill runs without a model call" → "a promoted skill's steps run without a model call".
   Why: R14.

7. **Evidence table.** Replace the five rows with three:

   | What is checked | Result |
   |---|---|
   | Automated tests, on every push | More than 20,000 |
   | Browser tests (accessibility checked on the main screens) | More than 900 |
   | Acceptance scenarios | 7 of 7 |

   and move "8 of 8 within tolerance" and "1,937 inputs, 0 unexplained differences" to docs/guide/TESTING.md (a stranger cannot read them). Why: R21, R22.

8. **Version badge.** Keep `version-X.Y.Z` but only with the version of the build the download installs (after the release: the new number, never 1.0.0 again). Why: R24, J4.

9. **Get started, step 3.** "The core install takes a few minutes; the standard install (recommended on a DGX Spark) downloads about 94 GB, and setup shows the size and asks first." → "The core install takes a few minutes (about 250 MB); the standard install, recommended on a DGX Spark, downloads about 94 GB; setup shows the size and asks first." Why: R26.

10. **Get started, last paragraph.** Cut "Setup installs everything your Neuro agent uses on your machine, the vision model included; the vision model starts only when a step needs it." (it repeats the Supported environments table). Why: length.

11. **Supported environments, Linux row.** "the installer brings Python itself" → "the installer brings Python if your computer has none". Why: R29.

12. **Supported environments, Linux row, add one sentence** (decision fact): "Without the local model, answers quote your sources and there is no conversation." Why: R03.

13. **Architecture paragraph.** Keep. When the SVG gains the conversation path (shot list A1), nothing to change; until then cut its first sentence ("Conversation is answered by the local model and marked as not looked up."), which describes a path the picture does not show.

14. **Evidence paragraph.** "The 34-page [architecture brief]" → "The 34-page [architecture brief] (November 2026)". Why: R23.

## Site index (`site/index.html`)

1. **Hero subline.** Before: "Your Neuro agent lives on your own machine, picks up where you left off, checks its sources and acts only where you allow it." After: "An AI agent that lives on your own machine: it picks up where you left off, checks its sources and acts only where you allow it." Why: a stranger is never told in the first screen that this is an AI agent (journey, 10 s).

2. **#beyond, "Honest about itself."** Before: "Honest about itself. What is unproven is labelled unproven, here and in the product." After: cut the item (three items remain). Why: R48 (the page no longer labels what is unproven; the register does).

3. **#beyond, "Evidence before eloquence."** Before: "A guard checks every sentence's citations and numbers before you see it." After: "In every research answer, a guard checks each sentence's citations and numbers before you see it." Why: S06.

4. **#beyond, "Local-first."** Before: "It runs on your machine. What goes out: screened searches, page fetches, empty pushes, and what you let it do in places you grant." After: "It runs on your machine. What goes out: screened searches and the pages it reads, an empty push if you turn it on, and what you let it do in places you grant." Why: R05, plainer words.

5. **#meet, after "Its shape follows what you talk about." paragraph, add one short line** (decision fact): "Conversation needs the local model of the standard install." Why: R03.

6. **#experience caption "Every device".** Before: "Three devices, three states: in conversation on the console, reading sources on a tablet, done on a phone." After (with the recapture B1): "Three devices, three states: answering on the console, reading sources on a tablet, done on a phone. Example content." Why: R12, K2.

7. **#begin line.** Before: "For the NVIDIA DGX Spark or another 64-bit Linux computer (x86_64 or aarch64). On a Mac with Apple silicon, a beta: Beta only on Mac Studio" After: "For the NVIDIA DGX Spark or another 64-bit Linux computer. On a Mac with Apple silicon: a beta, built for the Mac Studio." Why: the duplicated "beta … Beta" reads as a glitch.

8. **Meta `og:description`.** Before: "... checks its own work and learns only what you accept." After: "... checks its own work and changes itself only when you say yes." Why: S08 (manner of talk is learned without a yes; "changes itself" is true).

## get/ (`site/get/index.html`)

1. **Step 3, Mac paragraph (about 330 words).** Replace with: "On a Mac it is the core install: a few minutes, about 250 MB. If you already run Ollama or LM Studio, setup finds it and lets it write the answers. Memory by meaning, voice, the search engine, the local model and the vision model can each be added later as a beta with `nsf setup --with NAME`; setup shows the size and checks the disk before it starts. [What each needs](…/docs/guide/REQUIREMENTS.md)." Why: length; every size stays in REQUIREMENTS; removes "two files of 10.4 GB" (R36).

2. **Step 3, "How long" line.** "about 180 MB" → "about 250 MB" (both places). Why: R26.

3. **FAQ "Can my computer run NeuroSF?"** (about 180 words). Replace with: "If it is a 64-bit Linux computer, the core install will. The standard install, with the local model and conversation, needs Docker, an NVIDIA GPU, 62 GiB of memory and 110 GB of free disk; it is made for the NVIDIA DGX Spark. A Mac with Apple silicon runs the core install as a beta, and each service can be added as a beta. Nothing installs on Windows or on an Intel Mac. The installer looks first and tells you before it changes anything." Why: length; adds the decision fact that conversation needs the standard install (R03).

4. **FAQ "How do I remove NeuroSF…"** (about 170 words). Cut the Mac service list and the Colima sentence to: "On a Mac (beta), the services you added and their files go too; a Colima or Docker of your own is left alone." Why: length.

5. **FAQ "What works straight away?"** add "conversation (standard install)" after "the console and its ask box". Why: R03.

6. **Footer.** Before: "The figure on this page is drawn live by NeuroSciFi's own code, as an illustration." After: "The figure on this page is drawn live by NeuroSciFi's own code, as an illustration; like the app's, it keeps moving when your system asks for less motion. Pause it with the button beside it." (needs the Pause button of PUB-09). Why: I2, WCAG 2.2.2.

7. **Phone visitors.** Under "You seem to be on a phone or tablet…", hide the Download button until "Not this computer?" is used, and offer "Send me the link" as a plain `mailto:`/share link to the page. Why: a phone visitor downloads a zip that cannot run there (R55).

## Shot list for the recapture (after the release; from the qualified commit)

All with `scripts/ui/readme_screenshots.py` at the qualified commit, light and dark, motion on; captions end in "Example content." or "Example reply."

| # | Screen | State (real interaction) | Size | Caption | Alt text (short) |
|---|---|---|---|---|---|
| B1 | Hero: console, tablet, phone | console while the reply to a remark is being written (entity word "Answering"); tablet reading sources (slow FixtureWeb page); phone answered, calm (word "Present and ready") | 1600 × 867 | Your Neuro agent in three states: answering on the console, reading sources on a tablet, done on a phone. Example content. | NeuroSciFi on a console, a tablet and a phone, the Presence entity large on each: answering a remark, reading sources, and at rest under a short answer. (≤ 40 words; the long description goes to docs/assets/screenshots/README.md) |
| B2 | entity-alive | same as today | 480 px, ≤ 1 MB (12 fps or a 25 s loop) | unchanged | unchanged |
| B3 | entity-talk | same as today | 480 px, ≤ 1 MB | unchanged | unchanged |
| B4 | console-research | same, with a question a stranger reads at once (e.g. "When does the Northgate library open on Sundays?") instead of the Zephyr compiler claim | 1600 × 1000 | Research. The answer with its citations and how far to trust it. Example question. | shorter, ≤ 50 words |
| B5 | voice | same | 1440 × 900 | add "Standard install. Example words." | unchanged |
| A1 | Architecture SVG | add the conversation path: ask box → local model → "Conversation; nothing was looked up", in the existing style | 45 KB | unchanged | add "and conversation, answered by the local model" |

Check after the recapture: `git diff --quiet <qualified> HEAD -- src site docs/assets/screenshots README.md` is empty on the deployed commit.
