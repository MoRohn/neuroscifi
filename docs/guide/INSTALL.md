# Quick start

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

**At the end:** NeuroSciFi running on your machine, your phone and tablet paired with it, and a question asked on one continuing on the other. About ten minutes of your time; the first time, setup also downloads the services (about 94 GB on a DGX Spark with the vision model, 75 GB before it was included (*changed 2026-12-11*), roughly an hour at 200 Mbit/s, and it tells you before it starts). You need a [machine for the standard install](REQUIREMENTS.md#requirements) (the DGX Spark is the only machine it is run and measured on) or a 64-bit Linux computer (x86_64 or aarch64) for the core install (the installer brings Python 3.12 through `uv`), `uv`, and a phone on the same Wi-Fi or LAN.

## The guided download (*added 2026-12-11*)

The [guided page](https://morohn.github.io/neuroscifi/get/) offers one download for the computer your browser is on (you can choose another): `NeuroSF-Installer-Linux.zip`, holding `Install-NeuroSF.sh`, or `NeuroSF-Installer-Mac.zip` (beta), holding `Install-NeuroSF.command`. Nothing installs on Windows yet. Each is the one-command installer below with one line changed, `FROM_DOWNLOAD=1`; the page shows every file's sha256. The buttons download from the installer's [GitHub release](https://github.com/MoRohn/neuroscifi/releases), where GitHub counts the downloads the page shows (*added 2026-12-12*); the same files are on the site beside `install.sh`.

1. **Open it.** Linux: open the zip, extract **Install-NeuroSF**, then in GNOME's Files right-click it and choose **Run as a Program**; in KDE's Dolphin, double-click it and choose **Launch** (**Execute** before KDE Frameworks 6.14). Mac: open the zip (Safari may have opened it already) and double-click **Install-NeuroSF**; Terminal opens it. The first time, macOS may refuse it because Apple has not notarized it: close the message, then **System Settings › Privacy & Security**, scroll to Security, **Open Anyway** beside it, and your login password (Apple keeps that button for about an hour after the refusal). Or use the command below, which macOS does not hold back.
2. **A terminal window.** Started without one on a Linux desktop (Dolphin runs it with no terminal; a file manager that opens a terminal itself needs nothing more), the installer opens one and runs itself there, once: the first that opens a window of `xdg-terminal-exec`, `gnome-terminal`, `ptyxis`, `kgx`, `konsole`, `xfce4-terminal`, `alacritty`, `kitty`, `foot`, `wezterm`, `ghostty`, `xterm` and, last, `x-terminal-emulator` (some programs behind it split a path with a space). Each try has 20 seconds for the installer to start in its window; one whose window opens later finds itself given up on and stops, so two installers never run. The copy you opened then ends with exit 0, and the window's own result is shown in the window. The window's copy learns which try it is from a hidden first argument, not the environment, which a terminal handing the command to an instance already running may not pass on. With no window at all, or no file to mark one with in `$TMPDIR`, it says why in its log and, when one of `zenity`, `kdialog` or `notify-send` is there, in a desktop message, points to the command below, changes nothing and exits 2. Over SSH (also `ssh -X`), for `--check --json`, on a Mac, or without a desktop, it opens nothing and runs as the command does.
3. **The same four stages** as the command, below, in that window. If it stops with an error, the window stays open until you press Return: in a window it opened itself, or in a terminal it was opened in when it asks for the go-ahead (not with `--yes`, and not over SSH). While `nsf start` runs your Neuro agent the window is its console: keep it open (closing it stops your Neuro agent). `nsf start` opens the console in your browser itself.

## The one-command install (*added 2026-12-11*)

In a terminal, or over SSH, the same installer is one command:

```sh
curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh
```

It runs in four stages, named the same in the window and in your terminal:

1. **Prepare.** It looks at your machine (system, processor, memory, free disk, NVIDIA GPU, Docker and whether your account may use it, the GPU device Docker gives containers, the network to GitHub, the package index (PyPI, or the one `UV_DEFAULT_INDEX` or `UV_INDEX_URL` names) and Hugging Face) and recommends an install: the standard install on a DGX Spark where the services can run (Docker your account may use, the GPU device for containers, at least 62 GiB of memory and 110 GB free where the download lands: the data folder and Docker's own folder), else the core install, with each reason in plain words and the fix (for example `sudo usermod -aG docker $USER`). On another Linux computer with an NVIDIA GPU it recommends the core install too, because the services are run and measured only on the DGX Spark; `--standard` tries them there anyway (the local model alone needs about 44 GiB of the GPU's memory). It shows what it found already installed and what happens to each: your individual is kept as it is, the app folder is updated only by a fast-forward, and on a run after setup the install setup recorded is kept (the recommendation is then shown for reference only). Then it asks once: **Go ahead? [Y/n]**. Under Windows or on a Mac with an Intel processor it says that NeuroSciFi does not install there yet, and changes nothing (*changed 2026-12-11*: a Mac with Apple silicon takes the core install as a beta, below).
2. **Install.** It gets `uv` 0.13.14 when it is missing (astral's installer, checked against its sha256 before it runs, into `~/.local/bin`), puts NeuroSciFi in `~/.local/share/neuroscifi/app` (a shallow `git clone`, or a download when git is missing), creates its Python 3.12 environment, installs the package, and links `nsf` into `~/.local/bin`. A folder that is already there is brought up to date only by a fast-forward on the branch asked for, from the same repository; a full clone of yours stays a full clone; one on another branch, from another origin, or with changes or commits of yours is used as it is.
3. **Initialize.** It runs `nsf setup` with your choices (above: its plan screen, the download's size and your yes). When nothing names the individual yet, it uses the usual place, so setup does not ask.
4. **Awaken.** It runs `nsf check`, which says whether each part is ready and asks your Neuro agent a first question through the local model, then `nsf start`, which opens the console.

**Beta for Mac Studio.** On a Mac with Apple silicon the same command takes the core install; Prepare says whether this Mac is a Mac Studio and does not look for Docker or an NVIDIA GPU (none of the services added below needs them on a Mac). Memory by meaning does, as a beta you add after the install with `nsf setup --with memory` (*added 2026-12-12*): setup shows the download (about 2.4 GB of models, and 205 MB of Python packages with the Python they run on), asks, checks once whether Apple's GPU works under the memory server's sandbox profile, and starts it with launchd; `nsf services status memory` shows the step this Mac runs it at ([how it runs](../platform/MACOS_MEMORY.md)). Voice is the second, with `nsf setup --with voice` (beta, *added 2026-12-12*), in two parts, speech recognition and speech synthesis: setup checks for Apple's Command Line Tools first and, if they are missing, says to run `xcode-select --install` and stops (it never installs Homebrew), then downloads about 1.6 GB of weights and 93 MB for the build, builds whisper.cpp on your Mac from pinned source (about 10 minutes), and starts it with launchd; it runs on the processor and its speed and accuracy are not measured against the Spark's ([how it runs](../platform/MACOS_ASR.md)). Speech synthesis is the Spark's own server and Kokoro voices, installed beside it: about 330 MB of weights and an estimated 240 MB of Python packages (no Homebrew), run on Apple's GPU where it works under its sandbox profile and else on the processor, and started by launchd too; `nsf services status voice` shows both ([how it runs](../platform/MACOS_TTS.md)). The search engine is the third, with `nsf setup --with search` (beta, *added 2026-12-12*): setup downloads Colima, Lima and the docker command from their publishers, each checked by sha256, into NeuroSciFi's own folder (no Homebrew, no administrator's password; a Docker Desktop you already have is used instead, and setup names its licence), starts a small Linux virtual machine with launchd (the first start downloads its disk, about 332 MB, checked by Colima), pulls the Spark's pinned SearXNG image into it (about 395 MB) and starts it with the same settings, then runs the control M7: from inside the search engine, your Mac's own services must not answer and the internet must. Only then does research use it; otherwise `nsf services status search` says it is blocked and why. A Colima, Lima or Docker of your own is never touched ([how it runs](../platform/MACOS_SEARCH.md)). The local model is the fourth, with `nsf setup --with model` (beta, *added 2026-12-12*), on a Mac with at least 96 GiB of memory only (a smaller Mac is told why): setup says before anything is fetched that it downloads about 61 GB of Qwen's own weights, needs about 95 GB of free disk at the peak (it checks, and stops if the disk is short) and may take 1 to 3 hours (an estimate, not measured on a Mac); it needs Apple's Command Line Tools too. It builds llama.cpp on your Mac from pinned source, converts the weights to an 8-bit file with a pinned converter, checks the file (the first conversion on your Mac is recorded, and a later one must give the same file), deletes the download, starts it with launchd, meant to run on Apple's GPU (`NSF_LLAMA_METAL=0` in `~/.config/neuroscifi/inference/vllm.env` is the manual way back to the processor), and then asks it first for your Neuro agent's answers: it takes the place of an Ollama or LM Studio that setup itself chose earlier (setup says which), once it answers, and never of a server or model you set yourself with `nsf llm config`. An install made before setup recorded its own choice (before 2026-12-13) keeps its Ollama or LM Studio too. Either way, once this Mac's own model answers, `nsf setup` says it is ready and gives the command to use it: `nsf llm config --url http://127.0.0.1:8811/v1 --model qwen3-30b-a3b-instruct-2507-q8_0`. A second `nsf setup` started while a conversion runs stops at once and says so ("another conversion of this model is running") instead of waiting. [See setup details](../platform/MACOS_MODEL.md). Setup can run the same file with vLLM and its Metal plugin instead (beta, *added 2026-12-13*), only if you choose it: `nsf setup --with model --model-provider vllm-metal` (about 0.56 GB more to download; no compiler; Apple's GPU only); setup keeps the choice for later runs and never switches on its own, and `--model-provider llama-cpp` goes back. The vision model is the fifth, with `nsf setup --with vision` (beta, *added 2026-12-13*), on a Mac with at least 36 GiB of memory only (a smaller Mac is told why): setup says before anything is fetched that it downloads about 19 GB (H Company's own weights of Holo-3.1-9B, the Spark's files, and llama.cpp's source), needs about 32 GB of free disk at the peak (it checks, and stops if the disk is short) and may take 30 to 60 minutes (an estimate, not measured on a Mac); it needs Apple's Command Line Tools too. It builds llama.cpp on your Mac, converts the weights into two files (the language part as an 8-bit file, the image part as a 16-bit file; checked as the local model's file is, the first conversion recorded and a later one held to it), deletes the download, starts it with launchd on 127.0.0.1:8826, checks it with one screenshot, and sets it up for your Neuro agent (settings you made for it with `nsf llm config --provider vision` are kept). On the Spark it starts when a step needs it and stops once idle; on a Mac it runs while you are logged in (`nsf services stop vision` stops it until the next login). [See setup details](../platform/MACOS_VISION.md). If Ollama (127.0.0.1:11434) or LM Studio (127.0.0.1:1234) is already running with a model, setup finds it and lets it write your Neuro agent's answers; nothing is downloaded or installed for it. Without one, answers quote your own sources (extractive), and an Ollama or LM Studio you start later is picked up by `nsf setup` again. `--standard` is refused on a Mac, and a Mac with an Intel processor gets exit 4 with nothing changed. Two protections are not given as on Linux: a file you hand over in the console is kept but not read (no memory limit for its reader is known to work on macOS), and if `nsf start` itself is killed outright (not Ctrl-C, closing its terminal or `kill`), the worker, the console and Pocket keep running until you stop them. What was tested: [validation](../install/VALIDATION.md#mac-beta).

Running it again is always safe: it re-checks every stage, says "Resuming" when an earlier run into the same folder stopped, and keeps your individual, your settings, your keys, the models and the install you set up (core or standard), unless you type `--core` or `--standard`. To look without changing anything: `curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh -s -- --check`. To read the script first: `curl -fsSLo install.sh https://morohn.github.io/neuroscifi/install.sh`, then `less install.sh` and `sh install.sh`; the guided page shows the file's sha256, and the downloads'.

| Option | Use it to |
|---|---|
| `--check` (`--json`) | look at this machine and recommend an install; change nothing (exit 0: it can install, 2: something blocks it, 4: not this kind of computer yet: Windows, an Intel Mac) |
| `--core` | the core install, whatever the recommendation |
| `--standard` | the standard install where it is not recommended (passed to `nsf setup` as `--full`); Prepare still lists every reason, and the go-ahead says it is not recommended here |
| `--without NAME` | leave out `search`, `model`, `memory`, `voice`, `autonomy` or `files` (repeatable; passed to `nsf setup`) |
| `--yes` | go ahead without asking, setup's downloads included |
| `--dir DIR`, `--source DIR`, `--repo URL`, `--ref REF` | put the app elsewhere (in a folder of yours); use a NeuroSciFi folder you already have as it is (from inside a clone, `sh scripts/install/install.sh` does that); get it from another repository (an `https://`, `ssh://` or `git@` address, or a folder), or another branch, tag or commit than the qualified build (the installer then says "not the qualified build"; before a build is qualified it gets `main`, "a development build"). A value that starts with `-` is refused |
| `--no-start`, `--dry-run` | stop after the readiness check; print every action and change nothing |

Exit codes: 0 ready; 3 set up, but a part needs attention (the console still opens and says which; the code is given when `nsf start` ends); with `nsf start` otherwise its own code; 2 an error, with the stage, the reason in plain words, the fix and the log; 4 this computer cannot run NeuroSciFi yet, nothing changed; 130 interrupted, and the same command continues. What it records: `~/.local/state/neuroscifi/install.json` (the stages done) and `install.log` (every command's output, for when something goes wrong), both readable by you alone; a log path that is a link or another account's file is left alone. It never uses `sudo`: where a fix needs it, it prints the command. What was run in clean environments, and what was not: [the installer's validation](../install/VALIDATION.md).

**Is it ready? (`nsf check`)** One line each for the setup, the individual, the console, Pocket, each service and the first answer: `ready`, `needs attention` (with the one command that fixes it) or `left out`. With a local model it prints your Neuro agent's first words; without one it says that answers are extractive until a model is configured, and runs one example task instead: on a separate example individual in a temporary folder, offline, it keeps a small bundled file and answers a question about it from what it measures, shows the answer with its evidence and removes the example individual, so nothing enters your memory. A port held by another program of yours counts as ready only when it answers as NeuroSciFi. It starts, stops and downloads nothing. Exit code 0 ready, 3 ready with a part that needs attention, 2 not ready (also when `--db` names an individual but nothing was set up).

The steps below are the same install by hand.

## Step 1: Install

```sh
git clone https://github.com/MoRohn/neuroscifi.git && cd neuroscifi
uv venv .venv -p 3.12 && uv pip install -e '.[web,crypto]'   # add dev for the test suite
. .venv/bin/activate
```

## Step 2: Set up once (`nsf setup`)

```sh
nsf setup
```

Run it on your machine while it is on the network your phone will use. It asks at most four things:

1. **Where to keep your individual**, the one file that holds everything your Neuro agent learns and remembers. Press Enter for the usual place, or type another; for real use, choose a folder on an encrypted disk (`nsf doctor --db PATH` checks). It is asked only when nothing names the file yet.
2. **Whether to go ahead.** First a screen says what setup will do for each part, how much it will download, how much memory they hold and how much setup needs now, and about how long it takes. Enter means yes. Nothing is downloaded without this yes.
3. **A Brave Search API key**, only when none is stored. Paste it (it is not shown), or press Enter to skip.
4. **A folder your Neuro agent may act in**, optional, and only while no place is allowed. Type one folder, and your Neuro agent may change files inside it when you ask, up to lasting changes ([Acting in places you allow](ACTING.md#acting-in-places-you-allow-the-nervous-system)). Press Enter to skip: nothing is allowed. Your home folder and system folders are refused, with the reason.

The run below was recorded on 2026-11-29, before the fourth question existed and before setup installed the vision model. *(Added 2026-12-11: since then the vision model is step 9, `vision`, between voice and the Brave key, the steps after it are numbered one higher, and the plan screen has a line for it: "The vision model: a step on a screen with nothing to read but its picture can find a control by its look.")*

Then it does each step and says how it went. This is a real run on the DGX Spark, with the weights already on disk, so nothing was downloaded (measured on the DGX Spark, 2026-11-29). Its sentences are shown as `nsf setup` words them today. The host name and the network address are examples; the paths, numbers and results are the run's own. On a host that has nothing yet, the plan screen lists what will be downloaded, about 94 GB on a DGX Spark (75 GB before the vision model was part of it; *changed 2026-12-11*), and asks first.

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
  2. Pair a phone, tablet or computer. In the console choose "Add a device" (or run nsf add-phone).
     Scan the QR codes or open the addresses in a browser on the same private network.
```

On a terminal, each service shows one line while it is checked and started, updated in place; the three lines above are the last state each one leaves; the search engine has no files to check and leaves none. Measured on the DGX Spark, 2026-11-29: this run took 31 seconds, with the weights on disk and three of the four services already running; a second `nsf setup --yes` took under a second and changed nothing; `nsf start` then reported all four services ready, and Ctrl-C left them running; a research question asked through that individual completed in 15 s, with the answer written by the local model.

The vision model's line, once it is installed: `9. vision      done            the vision model is set up (its files checked); it is not started now: it starts when a step needs it, and stops once idle` (*added 2026-12-11*; the words of the run in the tests, not of a run on the DGX Spark).

Each step says `done`, `already done`, `skipped` or `needs attention`, and the command is safe to run again: it never restarts a service that runs and answers, and never fetches again what is already there. **Needs attention** means that part is not working yet. The line says why in plain words and names the one command that fixes it; NeuroSciFi starts and works without that part (**Troubleshooting**, at the end of the quick start, lists each reason).

<details>
<summary><b>What setup does, its options, and where files go</b></summary>

In order: creates the individual (never overwrites one); turns on web access and Pocket research; creates a private certificate authority (CA) and a server certificate for this host's name, `NAME.local`, `localhost`, `127.0.0.1` and every LAN address; exports the CA for phones; brings up the search engine, the local model, memory by meaning and voice, and configures the individual to use the model and memory once they answer; installs the vision model and sets the individual up to use it, without starting it (*added 2026-12-11*); stores a [Brave key](SERVICES.md#brave-search-api-key) when you give one; creates the push key only when you ask; turns on research on its own; turns on handing files over from the console page and remembering which results you keep; allows the one folder you typed at the fourth question, if you typed one (step `actions`, in a terminal only); with `--idle`, turns on idle unloading. It never changes a setting you made by hand (a model endpoint, a memory setting, research on its own you turned off: "kept off, as you chose"), records its choices in `~/.config/neuroscifi/setup.json` (0600), and prints each service's exact command for running them separately.

**Bringing a service up.** One that runs and answers is left alone ("already done"); a stopped one is started; one whose weights or image are missing gets them (after your yes), then starts; one left unloaded by idle unloading stays so until it is used. One that cannot run here (no Docker, Docker not usable by your account, no NVIDIA GPU, not enough free memory or disk) or does not answer needs attention, with the reason. One service failing never stops the others or the rest of setup. A service whose deploy settings cannot be read for certain (a line in a deploy `.env` override that uses a shell substitution, for example) shows as "not installed (missing a setting it can read)", names the line, and nothing is fetched or started for it until the line is written plainly, as `NAME=value`. The exception is memory by meaning when its containers already run: it shows "ready" with the same note, and is not started, stopped or fetched until the line is fixed.

**The vision model is installed, not started.** *(Added 2026-12-11.)* It is part of the standard install, and setup never starts it: a step of your Neuro agent that needs to look at a screen starts it, and it stops once idle ([resource scheduling](../architecture/RESOURCE_SCHEDULING.md)). Its weights (Holo-3.1-9B, 18.8 GB) already in place are checked once, like the others; weights in the folder an earlier hand install put them in (`~/.cache/neuroscifi/nervous/vision/holo-3.1-9b`) are moved into place (a rename on the same disk; on another disk each file is copied, checked, and the old copy removed); missing weights are downloaded only after your yes. Its container image is the local model's, so it is never pulled for the vision model alone. Setup makes its key file (0600, never shown) with `deploy/vision/run.sh key` and points your individual's vision settings at it (`nsf llm status --provider vision` shows them); vision settings you made yourself are kept. A machine that cannot run it (no Docker, no NVIDIA GPU, too little memory for it while it runs, too little disk for its weights) gets "needs attention" with the reason and the fix, and the other steps go on. Run by hand before, `nsf setup` adopts it: it finds the weights where you put them and the settings you typed.

**Weights already on disk are checked once.** Before it starts a service, setup checks the sha256 of every weights file that it did not download itself against the pinned catalog, once: the result is remembered under `${XDG_STATE_HOME:-~/.local/state}/neuroscifi/weights-verified.json` and a file that has not changed since is not read again (a replaced file is checked again, and a stamp or weights folder that others could have written is not believed). A file that does not match makes that service "needs attention" and it is not started. On the DGX Spark the 35.6 GB check took under a minute (measured, 2026-11-29). `nsf services verify` runs the same check on demand.

**Downloads need your yes.** Whatever comes from the internet (model weights from huggingface.co, container images) is fetched only after the plan screen's yes, or with `--yes`. A run without a terminal and without `--yes` (a script, CI) fetches nothing: that part needs attention, with its size and the command `nsf setup --yes` (`nsf services fetch NAME --yes` when there is no setup record, as on a system install). To download and nothing else, use `nsf services fetch` (below). Container images are pulled only when pinned by digest, and only by `docker pull` (what `nsf setup` and `nsf services fetch` run): `deploy/vllm/run.sh`, `deploy/memory/run.sh` and `nsf web searxng start` run their image with `--pull=never` and, when it is missing, stop with the exact `docker pull …` line (or `nsf services fetch NAME`). `deploy/voice/run.sh start` and `foreground` pass `--pull=never` too. Only `deploy/voice/run.sh build` pulls its base image, once, when it is absent: that is the path `nsf setup` and `nsf services fetch` take after your yes, and by hand it is your own command. The plan screen counts an image that several services run once. The weights are pinned per Hugging Face revision in a catalog in the package (`src/neuroscifi/stack/catalog.json`); every file is checked against its size and sha256 before it is used, a file that does not match is deleted, and an interrupted download resumes on the next run, also after Ctrl-C (one plain line, exit code 130; Ctrl-C ends an image download or the voice image build, while a start that has begun runs to its end). The downloader uses HTTPS to huggingface.co only, no token and no telemetry.

**What you leave out stays out.** `--core` and `--without NAME` leave parts out, and setup records them (`"profile"` and `"without"` in the setup record): a later plain `nsf setup` keeps the profile and the parts left out ("left out as you chose", and the plan screen lists them with how to bring one back), so the fix commands that `nsf services` and `nsf start` print never bring back a part you left out. `--with NAME` brings one back; `--full` brings everything back.

**What you turned off by hand stays off.** Web access and Pocket research: "web access is kept off, as you chose (to turn web access on: nsf web config --enable)". Setup says "as you chose" only where the turn-off is recorded as yours: after a restore that turned web access off it gives the restore's reason, and where the record names no one it says only that web access is kept off and how to turn it on. Research on its own is never turned on while web access is off, and every explicit turn-off (`nsf web autonomy disable`, `nsf web config --no-autonomous`, the console switch) is recorded, so a later `nsf setup` keeps it off. The search step is skipped while web access is off ("to turn web access on: nsf web config --enable, then nsf setup"), and when you emptied the search address by hand and the container is stopped ("research does not use the search engine, as you chose, so setup does not start it (use it: nsf web searxng start)"); neither stops a setup from counting as complete (exit code 0). Otherwise it points the individual's research at the search engine, only when the `neuroscifi-searxng` container publishes that address ("the search engine runs and answers; research now uses it"); an address the individual already has is kept, and so is an empty one you set by hand. If the container publishes another port, the step needs attention ("the search engine runs on another port; research is not pointed at it"; fix `nsf services restart search`). `nsf start` likewise does not start the search engine while web access is off, or when you emptied the search address and it is stopped, and says so in one line, with the same reason as setup. Files: upload from the console, remembering which results you keep and the "Made and kept" view are each left exactly as you set them by hand, and the `files` line says so with the one command that changes it ("handing files to your Neuro agent from the console is kept off, as you chose (to turn this on: nsf config --console-artifact-upload on)").

| Option | Use it to |
|---|---|
| `--yes` | accept every default without asking, downloads included |
| `--core` | set up NeuroSciFi without the four services: nothing is started or downloaded; a model or memory server that already answers is still configured, even if an earlier run left it out (only `--without model`, `--without memory`, `--no-model` or `--no-memory` in the same run skips that); the vision model is left as it is (*added 2026-12-11*) |
| `--without NAME`, `--with NAME`, `--full` | leave out one part (`search`, `model`, `memory`, `voice`, `vision` (*added 2026-12-11*), `autonomy` or `files`; repeatable), bring one back, bring everything back |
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
| The vision model's key (0600) (*added 2026-12-11*) | `~/.config/neuroscifi/inference/vision_api_key` |
| What setup chose (0600) | `~/.config/neuroscifi/setup.json` |

The CA vouches only for the names and addresses it was created for. If your machine gets a new LAN address, `nsf setup` keeps the CA and warns, with the command for a new one.

</details>

## Step 3: Start (`nsf start`)

```sh
nsf start
```

One terminal runs the research worker, the owner console and Pocket, and opens the console in your browser. It also starts any of the four services that is not running (never one that idle unloading put to rest, and it never downloads), without waiting for it: each says in this terminal when it is ready, for example `[model] the local model is ready: answers and research are written on this computer`, or what is wrong and the command that fixes it. While it runs it does what two system timers do for an installed system: the research timer pass (`nsf web tick --queue`) every 15 minutes, the first after 2 minutes, and, while an idle timeout is set, the idle-unloading pass (`nsf resources tick`) every minute. Sleep is on for new installs, including `--core`, from 23:00 to 06:00 local time. Use `nsf sleep config --off` to disable it. The launcher always runs the [sleep](SLEEP.md#sleep) pass (`nsf sleep tick`) every 15 minutes, which does nothing while sleep is off. It names the vision model and leaves it stopped ("the vision model is not started now: it starts when a step needs it, and stops once idle") (*added 2026-12-11*). `nsf start --dry-run` lists all of it.

Ctrl-C stops the worker, the console and Pocket; paired devices stay paired. The four services keep running, because a cold start of the local model takes minutes; the last line says so, and `nsf services stop` stops them. The console listens on your machine only: from another machine, use `ssh -L 8766:127.0.0.1:8766 HOST` and open the link in `NAME.console.url`. To run as system services, see [Run as system services](SERVICES.md#run-as-system-services).

## Step 4: Add a device

Run `nsf start` on the computer hosting NeuroSF. Open the console menu (or press `Ctrl K`) and choose **Add a device**. The terminal alternative is `nsf add-phone`. Keep both devices on the same private network.

The owner console opens at `http://neurosf.localhost:8766` by default. Keep its sign-in link private. On the other device, use the **addresses shown in the console**. They include your computer’s network address and the correct port. The screenshot shows an example.

<table>
<tr>
<td width="64%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/setup-console-dark.png">
  <img src="../assets/screenshots/setup-console-light.png" alt="Add a device shows a setup QR, two browser addresses and a timed pairing code">
</picture>
<br><sub><b>Console · Add a device.</b> Scan or type the address. The console confirms when the device pairs.</sub>
</td>
<td width="36%" valign="top">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/setup-phone-dark.png">
  <img src="../assets/screenshots/setup-phone-light.png" alt="Phone setup page on an iPhone: download the certificate, install it, switch on trust, then pair">
</picture>
<br><sub><b>Setup on an iPhone.</b> The page checks the secure connection automatically.</sub>
</td>
</tr>
</table>

1. **Set up Pocket once on each device.** Scan the setup QR or type the full `http://…/neurosf/setup` address. Follow the instructions for your phone, tablet, Mac or Windows computer. Before trusting the downloaded certificate, open **Check the certificate fingerprint** on the console and compare the complete SHA-256 fingerprint with the certificate details on the other device. Stop if they differ or you cannot verify the file. Never skip a browser certificate warning.
2. **Pair in the other browser.** When setup says **Secure connection ready**, choose **Continue to pairing** and enter the eight characters from the console. With a camera, you can instead choose **Ready? Show pairing QR** on the console and scan it. Already set up? Go directly to the `https://…/neurosf/pair` address. Choose **Pair**.
3. **Choose who has access.** On the console, choose **Keep history separate** unless this is your own device and you want it to see your history and speak as you. On the new device, choose **Only for now** on shared equipment or **Keep this device paired** in a private browser. You can add a lock code. **Unpair** in the console revokes access.

The invitation works once for five minutes. After five unsuccessful short-code attempts, use **Show new codes**. This also reopens the 15-minute certificate download. If the connection drops, reconnect and retry with the current invitation.

<details>
<summary><b>Certificate and network help</b></summary>

- **The address times out.** Keep NeuroSF running. Try the setup address on the host computer and then on the other device. If it only opens on the host, check guest Wi-Fi, device isolation and the host firewall. A new code won’t fix a blocked connection.
- **Setup loads but pairing stalls.** First check the certificate steps. In **Add a device → Can’t connect?**, check both TCP ports. Setup uses HTTP (usually 8764) and Pocket uses HTTPS (usually 8765). A firewall can allow one and block the other.
- **Linux with UFW.** On the computer running NeuroSF, review `sudo ufw status verbose`. If an administrator needs to permit the connection, use the following template with the actual interface, device address, host address and ports. For multiple devices, use a trusted private subnet in place of `DEVICE_IP` only if all its devices should have access. Leave the firewall enabled and the owner console local. Never forward these ports on the router.

  ```sh
  sudo ufw allow in on INTERFACE proto tcp from DEVICE_IP to HOST_IP port SETUP_PORT,PAIRING_PORT
  ```

- Only download the certificate on a network you trust. The setup page uses HTTP and cannot authenticate itself. On a shared network, transfer the certificate through a trusted channel instead. See [TLS for Pocket](../operations/TLS.md).
- The pairing QR carries a private invitation in the URL fragment. Pocket removes it from the address bar. **Copy address** copies just the address. Keep the QR and the short code private.
- On [iPhone and iPad](https://support.apple.com/en-us/102390), enable trust in **Settings → General → About → Certificate Trust Settings** after installing the profile. On [Mac](https://support.apple.com/en-euro/guide/keychain-access/kyca11871/mac), use Keychain Access. Managed devices may restrict certificate installation.
- If Pocket says it is local only, run `nsf check`. When the saved network address is unavailable, the standard setup can start on this computer alone. Reconnect to the original network and restart, or run `nsf setup` and review its certificate guidance for the new address.
- For iPhone push notifications, add Pocket to the Home Screen and pair from that icon.

</details>

## Step 5: Add a tablet or another person

Complete certificate setup on each new device, then choose the history it should use.

| To add | How |
|---|---|
| **Another device with the same questions** | On the paired device choose **Your machine → Link another device**. Enter that temporary code on the new device under **Your machine** and choose **Pair** within five minutes. Linked devices can follow and cancel the same questions. |
| **Another person with a separate history** | On the console choose **Add a device** again. Follow step 4 and choose **Keep history separate**. |

A family holds at most 6 devices. `nsf pocket list-pairings` shows them and `nsf pocket erase-pairing LABEL [--family]` removes one or a whole family.

## Step 6: Ask across devices

1. **Phone:** on Presence (or menu → **Research**) type a question in the ask box and tap the arrow at its right end. It goes from Queued through Discovering, Reading, Evaluating and Synthesizing to Completed.
2. **Tablet:** menu → **Research**: the question appears within 10 seconds. **Open** follows it.
3. **The report:** the model-written answer first (with a model configured), each sentence with its [n] citations and claim states; then the extractive summary with quoted evidence and dated sources.

Any device of the family can cancel, continue or review a question. If the phone loses its connection, the question waits on the phone, the line above the ask box says **Waiting to send** with the question, and it goes out by itself, once, when your machine can be reached again (or tap **Send now**). A family may send 10 questions an hour. Pocket refuses questions that contain e-mail addresses, phone numbers, network addresses, file paths, secrets or names the owner marked private.

## Just exploring? (no phone)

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
# added 2026-12-11: the vision model, which nsf setup now installs (never started here: a step that needs it starts it)
nsf services fetch vision                     # the vision model's weights, after a yes (its image is the model's)
bash deploy/vision/run.sh key                 # its key file (0600); prints the path, never the key
nsf llm config --provider vision --url http://127.0.0.1:8826/v1 --model holo-3.1-9b \
  --key-file ~/.config/neuroscifi/inference/vision_api_key
nsf web autonomy enable                       # research on its own, recorded as your enable
```

`nsf services start` never downloads and says so when something is missing. The weights go into `~/.local/share/neuroscifi/models`, one folder per model, at the revisions and with the files and sha256 sums listed in `src/neuroscifi/stack/catalog.json`; the by-hand commands of each service are under [Included services](SERVICES.md#included-services). Memory by meaning has several settings of its own; `nsf setup` sets them once both memory models answer (`nsf web memory` shows them). Then start `nsf web work`, `nsf console` and `nsf pocket serve` with `--db "$NSF_DB"` and the certificate paths (`nsf setup --json` lists the exact commands). For push, add `--push-key ~/.config/neuroscifi/pocket/vapid.pem` to `nsf pocket serve`. The server certificate lasts 397 days; run `nsf setup` again to renew it.

</details>

<details>
<summary><b>Troubleshooting</b></summary>

| Symptom | Fix |
|---|---|
| A setup step **needs attention**: "Docker is not installed on this computer" | Setup gives one fix for all four services and the vision model (*added 2026-12-11*) and, after it, "Or set NeuroSciFi up without them: `nsf setup --core`". The fix: install Docker and run `nsf setup` again |
| … "Docker is installed, but this account may not use it" | `sudo usermod -aG docker $USER`, log out and in again, then `nsf setup` (or `nsf setup --core`) |
| … "Docker is installed, but it is not running" | `sudo systemctl start docker`, then `nsf setup` (or `nsf setup --core`) |
| … "Docker has no NVIDIA GPU device to give a container (CDI nvidia.com/gpu=all)" | With the NVIDIA Container Toolkit installed: `sudo nvidia-ctk cdi generate --output=/etc/cdi/nvidia.yaml`, then `nsf setup`. A host without an NVIDIA GPU: leave out the services that need one, `nsf setup --without model --without memory --without voice --without vision` (*changed 2026-12-11*: `--without vision` added) |
| … "not enough free memory: …" or "not enough free disk: …" | The line says how much is free and how much the service needs. Free some (`nsf resources` shows what holds memory), or leave that service out: `nsf setup --without NAME` |
| … "… is not installed: it needs a download of about N GB from the internet, which needs your yes" | Setup ran without a terminal: `nsf setup --yes` downloads it and starts it (with no setup record, the line names `nsf services fetch NAME --yes`); `nsf services fetch` downloads and starts nothing |
| … "the download of … did not finish" | `nsf services fetch` (or `nsf setup --yes`) again: it resumes where it stopped and checks every file |
| `vision` needs attention: "the vision model uses the local model's container image, which is not on your machine yet" | The image comes with the local model: `nsf setup --yes` (or `nsf services fetch vision --yes` when the local model is left out) (*added 2026-12-11*) |
| `vision` needs attention: "the vision model cannot run here: not enough memory: …" | The line says how much memory your machine has and how much the vision model needs while it runs. Leave it out: `nsf setup --without vision`; NeuroSciFi works without it, and a step then reads a screen by its structure only (*added 2026-12-11*) |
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
| "That code was not accepted…" | Choose **Show new codes** and use the newest invitation |
| After a reload, Pocket shows "Not paired" | **Only for now** ends on reload. Private browsing or clearing browser storage can also remove a saved pairing. Pair again and choose **Keep this device paired** on a private device |
| The console tab shows no session after a reload | Open the URL in the URL file again |
| `Address already in use` | Stop the other process, or `nsf setup --port N` |
| No test push; the bridge prints `answered 410` | The push service had not finished registering (up to about 20 s); your machine retries. On iOS, use the Home Screen app |
| A node's session action answers `reenrol` | Enrol the node again from its Research panel |
| Brave: `"key": "missing"`, `"insecure"`, `off` or `rate_limited` | Store the key as the worker's user; `chmod 600` it; raise `daily_provider_queries.brave` from 0; or wait for the next UTC day |

</details>

## Removing NeuroSciFi

*Added 2026-12-12.*

**The usual way, on Linux (the DGX Spark included) and on a Mac (beta):** open the installer you downloaded again (**Install-NeuroSF**). On a complete install it asks first: **1) Update it, 2) Remove it, 3) Cancel**. Update is the re-run it always was; an install that stopped part-way continues without asking, and the one-line command never shows the question. **Remove it** lists every part with its folder and size, then asks:

1. **Remove NeuroSciFi, keep your Neuro agent's memory** (the default). Removed: running processes first (`nsf start` stops its research worker, console and Pocket, then the services stop), the services' containers and their images (the vLLM image alone is about 39 GB), the model weights, the practice phone's downloads, the caches, the installer's record, the `nsf` link, `uv` and the Python 3.12 it downloaded for NeuroSciFi (only when the installer put `uv` there; another uv environment of yours made with Python 3.12 may use that Python too, and would need `uv python install 3.12` again; uv's other Pythons, tools and download cache stay, as other projects of yours may use them: `uv cache clean` empties the cache), then the app folder and its environment. On a Mac with memory by meaning (beta), the memory service goes too: its two background helpers (the launchd agents `neuroscifi.memory` and `neuroscifi.memory-ports`, each stopped by its exact name before its file goes), its Python environment (about 1 GB, `~/.local/share/neuroscifi/venvs/memory`), its caches and sockets in `~/Library/Caches/neuroscifi`, its process-number files and its logs in `~/Library/Logs/neuroscifi`; the folders that held only those go once empty. The same goes for voice and for the local model (beta): their agents (`neuroscifi.asr`, `neuroscifi.asr-front`, `neuroscifi.tts`, `neuroscifi.model`, `neuroscifi.model-front`), their environments with the programs built on your Mac (`venvs/asr`, `venvs/tts`, `venvs/model`, and `venvs/model-convert` if a conversion stopped half-way), caches, sockets, logs and process-number files; the local model's 8-bit file (about 32.5 GB) goes with the other model weights, and so does a download a conversion left behind. Your Mac's record of its first conversion stays with your settings. With the search engine (beta), its virtual machine is deleted first by NeuroSciFi's own colima (`colima delete --force --data`, its disks with it), then its folders go (`~/.local/share/neuroscifi/vm` and `runtimes/search`), with its agent `neuroscifi.search-vm`; a Colima, Lima or Docker of your own, and Lima's download cache `~/Library/Caches/lima`, are left as they are. These are the list in `deploy/macos/providers.json` (`installs`), which `nsf uninstall` reads. Kept where they are: the individual and every file beside it (Pocket's pairings among them) in `~/.local/share/neuroscifi`, and your settings and keys in `~/.config/neuroscifi` (Pocket's certificate and its authority among them, the memory service's settings and key too). A later install finds them.
2. **Remove everything, including your Neuro agent's memory, settings and keys.** You type `everything` to confirm. Afterwards a new install starts afresh.
3. **Cancel.** Nothing changes.

At the end it says what was removed and the space freed, what was kept and where, and where its log is: `~/.local/state/neuroscifi/uninstall.log`, or `~/.local/state/neuroscifi-uninstall.log` after removing everything (outside what was removed).

**In a terminal:** `nsf uninstall` (options `--everything`, `--yes`, `--dry-run`, `--json`, `--dir DIR`), or `curl -fsSL https://morohn.github.io/neuroscifi/install.sh | sh -s -- --uninstall` with the same options; the command hands the work to `nsf uninstall` and, when that does not run (an install cut short, or one older than the command), removes the same folders itself and prints the Docker commands for any containers still there. `--yes` alone never removes the memory: that takes `--everything --yes`. Exit codes 0 (done, nothing left, or cancelled), 2 (an error, or a part that could not be removed: the message says which and why), 130 (stopped with Ctrl-C; running it again finishes).

**What it never does.** It touches nothing outside NeuroSciFi's own folders (`/`, your home folder and any path with `..` are refused), follows no link (a link is removed, not what it leads to), and removes only the containers and images NeuroSciFi names: an image another container of yours still uses is kept and said so. A weights folder your settings put elsewhere, an individual outside `~/.local/share/neuroscifi`, and a NeuroSciFi folder the installer did not make (your own clone: only the `.venv` the installer made goes) are kept, with the command to remove them by hand. An app folder that holds something kept (an individual inside it, or an install made with `--dir ~/.local/share/neuroscifi`) is kept too: only its environment goes, and the removal says why. So is an app folder when the setup record (`~/.config/neuroscifi/setup.json`) is there but cannot be read (not yours, writable by others, or not readable JSON): where the individual is is not known. Folders are compared as the file system has them (links followed, `//`, `/.` and `..` resolved), so no spelling of a kept folder passes for another. The installer now refuses a `--dir` that holds the individual's folder, the settings or its own record, however it is written. A systemd user unit named `neuroscifi-*` is listed and kept: `nsf` makes none. It never uses `sudo`: for the hardened system install (`deploy/install.sh`: units under `/etc/systemd/system`, `/opt/neuroscifi`) it prints the exact administrator commands (a custom `--prefix` or `--unit-dir` is not found), and while that install is there the services' containers and images, which it runs too, are kept. On a Mac it never touches your Ollama or LM Studio. A second run says there is nothing left.

**Your phone.** A phone cannot be reached from your machine: remove Pocket from its home screen yourself (touch and hold its icon, then remove it), and after removing everything also the NeuroSciFi certificate you installed in its settings.
