# README screenshots

Product screenshots of the owner console (including Project OMNIMIND's Made and kept view) and Pocket, for the
project README. Each still image exists as WebP (use this one) and as a 256-colour PNG fallback; the entity clip is an animated WebP. "light" and "dark" follow the system
colour scheme the app was given.

| File (`.webp` / `.png`) | Viewport → image (px) | Caption |
|---|---|---|
| `first-open-light`, `first-open-dark` | 1440 × 900 → 1600 × 1000 | The image under the README's header: the console of an individual that has just been created, on the page it opens on. Nothing has been asked, so the page holds the entity at rest and the ask box, and nothing else. |
| `hero-light`, `hero-dark` | composite → 1600 × 867 | The Presence entity on every device, each header with only the brain emblem and the menu button: the console's Research page (entity in its column), Pocket's Research on a tablet (entity in a band) and Pocket's Presence page on a phone (entity large above the ask box), all reading sources for a question one of them sent. |
| `console-research-light`, `console-research-dark` | 1440 × 900 → 1600 × 1000 | Console research report: a model-written answer with citations and claim states, the knowledge gaps and the quoted evidence; the entity beside it reads sources for the next question, whose state (Reading, with Open and Cancel) stands above the ask box at the bottom. |
| `pocket-phone-light`, `pocket-phone-dark` | 390 × 844, touch → 780 × 1688 | Pocket on a paired phone, on its Presence page: the entity large above the ask box while the Spark reads sources for the phone's question. |
| `pocket-tablet-light`, `pocket-tablet-dark` | 820 × 1180, touch → 1100 × 1583 | Pocket's Research page on a second device linked with the phone's hand-off code: the entity in a band under the header, the phone's question continued here with its finished, cited report, and the ask box over the lower part of the page. |
| `voice-light`, `voice-dark` | 1280 × 900 → 1600 × 1125 | Console Voice page, scrolled to the Voice check: a text-only voice session with an answered research question and a second question in progress; "Type instead" at the bottom returns to the ask box. |
| `setup-console-light`, `setup-console-dark` | 1280 × 860 → 1280 × 860 | The console's Add a phone (ADR-043), with the small entity in the header: code 1 (trust your Spark) and code 2 (pair this phone), waiting for the phone. |
| `setup-phone-light`, `setup-phone-dark` | 390 × 844, touch, iPhone user agent, full page → 640 px wide | The phone setup page that code 1 opens, with the iPhone steps, before the phone trusts the Spark. |
| `entity-alive-light`, `entity-alive-dark` (`.webp`, animated) | 640 × 560, stage region → 480 px wide, 20 fps, about 35 s | The entity morphing through the 22 Presence Cortex compositions that a state can draw, in a shuffled order, each named under it (the 23rd, "working", is a body that only composed scenes use: no state draws it, so the harness cannot show it). It ends on the composition it began with, so the loop has no jump. |
| `omnimind-kept-light`, `omnimind-kept-dark` | 1440 × 1400 → 1600 × 1556 | OMNIMIND in the console's Made and kept view: five files the owner handed over (a table, a short report, a picture, a recording, a workbook), each with what it is, and two things NeuroSciFi made from them, each marked "Made by NeuroSciFi, not evidence". |
| `omnimind-table-light`, `omnimind-table-dark` | 1440 × 1100 → 1600 × 1222 | A table the owner handed over, shown as it was read (12 months, 2 columns), what was made from it, how it relates to the report ("visitors-report.md describes this", labelled the system's claim, not evidence) and the technical detail in words: one line per column and the reader's notes. |
| `omnimind-chart-light`, `omnimind-chart-dark` | 1440 × 1100 → 1600 × 1222 | A bar chart NeuroSciFi made from that table when asked to "compare visitors by month", labelled "Made by NeuroSciFi, not evidence" and checked afterwards by an independent reader of the file. |
| `omnimind-relate-light`, `omnimind-relate-dark` | 1440 × 1100 → 1600 × 1222 | A document NeuroSciFi made from the table and the report: its "How the sources relate" section says by measurement that the two agree (12 rows stated, 12 read), with the line that such answers are shown only, never stored. |
| `omnimind-macro-light`, `omnimind-macro-dark` | 1440 × 1100 → 1600 × 1222 | A workbook that holds a macro, called a spreadsheet workbook of 1 sheet: its only sheet is shown as a table, and its technical detail says plainly that the macro was not run and that formulas, charts and formatting are not read. |
| `omnimind-refused-light`, `omnimind-refused-dark` | 1440 × 1100 → 1600 × 1222 | Console upload (turned on by the owner) of a picture whose markup declares an entity, which the product refuses by rule: the page says "poster.svg was not kept:" and the store's own reason. |

## How they are made

`scripts/ui/readme_screenshots.py` builds everything in one process, on 127.0.0.1 with free ports and a temporary
directory, from the end-to-end test helpers in `tests/e2e`:

- **First open**: the same console helper on an individual created a moment before, with no question asked. The script
  sets nothing: it checks that the individual holds no research task and that the entity reports that there is
  nothing to do (a waiting question or a fault would show as another state, and the capture would fail).
- **Console**: `test_console_research.Research` (console, embedded research worker, offline `FixtureWeb` pages on
  `.example` hosts and a `CorpusProvider`). Its model endpoint is the local stand-in `tests/inference/fake_openai.py`,
  which answers deterministically from the evidence it is sent; its model id is `demo-model`, so the answer says
  "Written by demo-model". The owner accepts the proposed knowledge item in Questions, then asks a second question
  whose page reads are slowed down. That task is still reading during the capture.
- **Pocket**: `test_pocket_research_e2e.Spark` (bridge and instance with Pocket research on) with a running research
  worker and the same model stand-in. The phone pairs, asks a question and links the tablet with its hand-off code.
  The tablet opens that question's report. The phone then asks a second question, which is read slowly, and is
  shown on its Presence page.
- **Voice**: the same console setup with `test_voice_e2e._ScriptedEngines` (in-process engines that report ready; no
  speech service is used) and a **text-only** session: the questions are typed, so the transcript is genuine. The
  engines' "ready" health line comes from the scripted engines.
- **Hero**: a small local HTML page lays the three captures out in plain rounded frames on the theme's page colour
  (`#F6F4F3` light, `#121011` dark) and is captured at 2400 × 1300 pixels.
- **Add a phone**: the helper of `tests/e2e/test_phone_setup_e2e.py`: a bridge with a scratch CA, its setup page and
  control socket, and a console pointed at it. The codes encode that scratch instance's addresses and a one-use code
  that expires with it.
- **Entity clip**: the presence gallery (`/presence/gallery`, the console's development page) of the console setup,
  motion ON. Its live harness sets one synthetic state per composition: for each name the gallery lists, the state
  the production interpreter draws it for (an activity, one of the four concepts the server may set, background
  work nobody waits on, or a lost connection). A name no state draws is left out and printed by the script (today
  "working"). The order is shuffled once with a fixed seed (`REEL_SEED`; the same order in both themes and on every
  regeneration, as a README cannot shuffle when it is viewed). Each is held 1.6 seconds, the morph into it included. The interpreter,
  planner, motion engine and renderer are the production ones; the script checks after each step that the harness
  drew the composition it was asked for. The page is restyled for the capture with a constructed style sheet (its
  Content Security Policy stays in force): the figure at 300 px with its light, on the README page colour, and the
  composition's name under it. Frames come from Chromium's screencast (`Page.startScreencast`, device pixels) as
  they are painted, each with its real timestamp; ffmpeg's concat demuxer keeps those durations, crops the stage
  region, resamples to 20 fps and writes a looping animated WebP (`libwebp_anim`, quality 78, about 2.8 MB).
- **Made and kept (OMNIMIND)**: a scratch individual whose artifact store is seeded before the console starts,
  with the store functions that `nsf artifact add`, `nsf artifact relate` and `nsf artifact make` call: a CSV of
  monthly visitor counts, a short Markdown report that names it and says "The table has 12 rows.", a grayscale PNG
  of bars, a one-second WAV tone (`test_console_artifacts_e2e.wav_bytes`), a one-sheet XLSX that holds
  `xl/vbaProject.bin`, the report related to the table, a chart made from the table ("compare visitors by month") and
  a document made from both ("a report of the year"). All files are synthetic and built in the script. For the
  last capture the owner's setting `console_artifact_upload` is turned on (as `nsf config --console-artifact-upload
  on` does) and an SVG whose markup declares an entity is uploaded through the page; the store refuses it by rule.
  Artifact ids in visible text are masked as "ID".

In the still images the entity's state is never scripted. It shows what the presence endpoint reports for the seeded
work, and the browsers emulate reduced motion, so the entity is drawn in each state's static key pose. The entity
clip is the one exception: its states are set by the gallery's harness, to show every composition. Captures are
taken at device scale 2 and downscaled with ImageMagick: WebP at quality 82, PNG8 with 256 colours and no
dithering.

Before each capture, the console's instance id, Pocket's hand-off code, key fingerprints and artifact ids are masked
(text only). A capture fails if its visible text shows a host path, the host name, a loopback address, an e-mail address or a
long hex id.

## Regenerate

```sh
PYTHONPATH=src python scripts/ui/readme_screenshots.py            # writes into docs/assets/screenshots/
PYTHONPATH=src python scripts/ui/readme_screenshots.py --out DIR --only console,voice --keep-raw RAWDIR
```

`--only` takes any of `first`, `console`, `pocket`, `hero`, `voice`, `setup`, `entity` and `artifacts`. `hero` also
captures `console` and `pocket`. A full run takes about nine minutes, five of them encoding the entity clip.

Requirements:

- Playwright for Python (the dev dependencies).
- Chromium: `NSF_CHROMIUM`, else `/usr/bin/chromium`, else Playwright's bundled Chromium.
- ImageMagick 7 (`magick`) with WebP support, for encoding. Without `magick` the script copies the raw device-scale-2
  PNG captures instead, which are much larger.
- ffmpeg with `libwebp_anim`, for the entity clip only.

Nothing outside the process is contacted: no search engine, model server or speech service.
