# Included services

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

The search engine, the local model, memory by meaning and voice are part of the standard install. `nsf setup` downloads, starts and checks them (`nsf services fetch` downloads and nothing else), `nsf start` starts any that is not running, and `nsf services` shows and controls them. When one is missing or down, NeuroSciFi says so and degrades with a label, as before: discovery falls back to open-webSearch and the structured APIs, answers to the extractive summary, memory to its word ranking, and voice to text. A host that cannot run them uses the core install (`nsf setup --core`). *(Added 2026-12-11.)* The vision model is part of the standard install too, but it is not one of the four: setup installs it and never starts it, and neither do `nsf start` and `nsf services start` without its name; a step that needs it starts it, and it stops once idle ([below](#the-vision-model-holo-31-9b)). The services as this section describes them, their container images (the model, memory and voice images are built on vLLM for NVIDIA GPUs), their commands and every figure, are those of the DGX Spark, where they were built and measured.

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

A service is **ready**, **starting**, **stopped**, **unloaded while idle** (idle unloading stopped it; it starts again when it is used), **not answering** (its container keeps restarting or fails its health check), **not installed** (what is missing: the weights, the image) or **cannot run here** (why). NAME is `search`, `model`, `memory`, `voice` or `vision`; none means every service setup included (all four without a setup record). *(Added 2026-12-11.)* With no NAME, `nsf services`, `stop`, `fetch` and `verify` include the vision model when setup installed it, and `start`, `restart`, `wait` and `probe` leave it out: its usual state is "stopped; it starts when a step needs it". `--db` names the individual (default: the setup record's, else `$NSF_DB`); it is needed only to start the search engine and to tell a service that idle unloading stopped. `--json` prints the detail. Exit code 0: all done; 3: one needs attention; 2: an error; 130: stopped with Ctrl-C (a download continues where it stopped when you run it again).

`nsf services fetch` decides from what is actually missing, not from whether the service can run here: the weights are downloaded even where Docker is missing or cannot see the GPU yet, and the line then says the image needs Docker. Its disk check counts the weights and the image together when they are on one disk. It asks once ("Download about N GB from the internet now? [Y/n]") or takes `--yes`, downloads the missing weights, pulls or builds the missing images, starts nothing and needs no individual. Without a terminal and without `--yes` it fetches nothing and says which command would. It puts the weights in the home of the account that runs it: a service that runs as another account (`--memory-user`, `--voice-user` of the installer) looks in that account's home, so run `fetch` as that account.

The containers run with Docker's `--restart unless-stopped`, so a service that was running comes back when Docker starts after a reboot; `nsf services stop` stops it until you start it again.

</details>

## The search engine (SearXNG)

Research looks things up through your own search engine. Every engine request carries an honest User-Agent, and a header probe stops the container if any request looks like a browser. Only robots-compliant or public-API engines are enabled (10 across general, news, it and science). Setup pulls the digest-pinned image (after your yes) and starts it with `nsf web searxng start`, which writes its settings, runs the header probe and points the individual at it. That command never pulls: it runs the image with `--pull=never`, and when the image is missing it stops with the `docker pull` line (or `nsf services fetch search`). By hand:

```sh
docker pull searxng/searxng@sha256:fc1d81d7e9d04d3c8b3e23c7162feddf5c3d6aecd32e67a56eaabcb8d8747f79
nsf web config --enable
nsf web searxng start            # config, container, honest-header probe; sets searxng_url
nsf web searxng health --probe   # one real query per category
```

Details: [SearXNG integration](../web-cortex/SEARXNG_INTEGRATION.md).

## Brave Search API key

Without a key, general queries rely on SearXNG's two key-free general engines, which often find little. With a [Brave Search API](https://brave.com/search/api/) key, general and news queries go to Brave first and the others become fallbacks. Brave's Search plan includes $5 of monthly credit at $5 per 1,000 requests; the default cap of 30 queries a day stays inside it and counts every use, autonomous research included. `nsf setup` asks for the key in a terminal when none is stored.

The key is never taken from the command line:

```sh
nsf web provider set-key brave --stdin --db /secure/nsf/individual.sqlite         # paste at the prompt (or: nsf setup --brave-key-stdin)
nsf web provider status --db /secure/nsf/individual.sqlite                        # "key": "configured", remaining_today
nsf web config --set 'daily_provider_queries={"brave": 30}' --db /secure/nsf/individual.sqlite   # 0 turns Brave off
nsf web provider remove-key brave --db /secure/nsf/individual.sqlite
```

It is stored in `~/.config/neuroscifi/search/brave.key` (0600) for this user and is never printed or logged. `--from-file PATH` also works; a file others can read, a symlink or another user's file is refused. Queries pass the same private-data screen as every provider, and Brave results are dropped when a task finishes ([search provider strategy §6](../web-cortex/SEARCH_PROVIDER_STRATEGY.md#6-keyed-provider-brave-search-api-adr-034-amendment-1)).

## The local model (vLLM)

Answers and research are written on this computer. Setup downloads the weights (31.2 GB) into `~/.local/share/neuroscifi/models/qwen3-30b-a3b-instruct-2507-fp8` and the pinned vLLM image, starts it with `deploy/vllm/run.sh start`, waits until it answers and then configures the individual to use it. By hand, with the weights in place (`run.sh` never pulls the image: it stops with the `docker pull` line when the image is missing; `nsf services fetch model` gets weights and image):

```sh
docker pull vllm/vllm-openai@sha256:48c0a41e8268faf50317ab83dc12c54fe6549b1131b38d06abe5ed15e3009700   # once; NSF_VLLM_IMAGE in deploy/vllm/vllm.env
deploy/vllm/run.sh start && deploy/vllm/run.sh wait          # first start about 3 min
nsf setup                                                    # step "model": done
nsf llm status --probe                                       # ready + a one-word generation
nsf web ask "When was Python first released?"                # generated_by: model:qwen3-...
```

The run script refuses a non-loopback bind and an image without a digest; its key lives in `~/.config/neuroscifi/inference/api_key` (0600). The server schedules by priority, so the owner's question is served before background research (measured on the DGX Spark: first token 1.13 s instead of 1.72 s beside four background requests; [evidence](../quality/evidence/accel_vllm_flags.json)). The self-check pass reads only sentences in which the model wrote something of its own: on the benchmark, 10 critique calls instead of 45 and a mean task of 2.7 s instead of 4.2 s ([evidence](../quality/evidence/accel_decisions_pipeline_final.json); `nsf llm config --critique-restatements` restores the full pass). Endpoints off this host are refused unless you pass `--remote-allowed`. Details and every switch: [Cognitive inference](../architecture/COGNITIVE_INFERENCE.md); why vLLM: [NVIDIA assessment](../acceleration/NVIDIA_ASSESSMENT.md).

## Memory by meaning (embedding model and reranker)

Without them, stored knowledge is found by its words. With them, a fact asked in other words is found first for 98 % of the benchmark's paraphrased questions instead of 27 %, and a contradiction stated in other words can be found. Setup downloads the two models (2.4 GB) into `~/.local/share/neuroscifi/models/qwen3-embedding-0.6b` and `qwen3-reranker-0.6b`, starts them with `deploy/memory/run.sh start`, and switches memory by meaning on once the models answer a real request. It never changes a memory setting you made by hand. By hand, with the weights in place (the image is the local model's, so one `docker pull` serves both; `run.sh` never pulls, and `nsf services fetch memory` gets weights and image):

```sh
docker pull vllm/vllm-openai@sha256:48c0a41e8268faf50317ab83dc12c54fe6549b1131b38d06abe5ed15e3009700   # once; NSF_MEMORY_IMAGE in deploy/memory/memory.env
deploy/memory/run.sh start && deploy/memory/run.sh wait      # one server for both models, loopback 18441 and 18442
nsf setup                                                    # step "memory": done
nsf web memory                                               # the switch, health and the effect in words
nsf web memory config --disable                              # back to the word ranking
```

By default one process serves both models (measured on the DGX Spark: about 4.3 GiB, ready in about 10 s, a lookup in about 0.1 s); `NSF_MEMORY_SERVER=vllm` in `deploy/memory/memory.env` restores two vLLM servers ([evidence](../quality/evidence/open_items_memory_server.json)). The process that holds the models and their key has no network at all; a small forwarder publishes its two ports on your machine (`NSF_MEMORY_EGRESS=bridge` goes back to one networked container; [evidence](../quality/evidence/remaining_memory_server.json)). No vector is written to disk, memory text never leaves your machine without the owner's authorisation, and any failure falls back to the word ranking with the reason. Details: [Memory integration](../web-cortex/MEMORY_INTEGRATION.md).

## Voice (Whisper ASR and Kokoro TTS)

You can talk to your Neuro agent and hear the answers. Setup downloads Whisper large-v3-turbo and Kokoro-82M (2.0 GB) into `~/.local/share/neuroscifi/models/whisper-large-v3-turbo` and `kokoro-82m`, builds the two images from the pinned vLLM base (`deploy/voice/run.sh build`), starts both and waits until they answer. By hand, with the weights in place:

```sh
deploy/voice/run.sh build && deploy/voice/run.sh start all
deploy/voice/run.sh wait all 600          # ASR about 110 s cold, TTS 15-25 s
nsf voice health                          # engine states + a real round trip
```

Use the **Voice** view in the console or Pocket and run the [Voice check](../voice/VOICE_VALIDATION.md#6-owner-device-self-test-voice-check) once on your own hardware. Modes: **A** voice and text, **B** voice in and text out, **C** text only. `nsf voice settings|transcripts|forget|sweep` manage settings and data. Pocket voice needs HTTPS, which `nsf setup` sets up.

## The vision model (Holo-3.1-9B)

*(Added 2026-12-11.)* Where a screen has nothing to read but its picture, your Neuro agent can find a control by its look ([Acting in places you allow](ACTING.md)). Setup installs the weights (18.8 GB) into `~/.local/share/neuroscifi/models/holo-3.1-9b` (after your yes, or moved from `~/.cache/neuroscifi/nervous/vision/holo-3.1-9b` where an earlier hand install put them, and checked once against their pinned sha256), makes its key file with `deploy/vision/run.sh key` (0600, never shown) and points your individual's vision settings at `http://127.0.0.1:8826/v1`, keeping any vision setting you made yourself. Its image is the local model's, so it is never pulled for it alone. It is not started by setup or `nsf start`: the first step that needs it starts it, when enough memory is free (about 24 GiB while it runs), and idle unloading stops it after 10 minutes unused ([resource scheduling](../architecture/RESOURCE_SCHEDULING.md)). `nsf setup --without vision` leaves it out. By hand:

```sh
nsf services fetch vision                 # the weights, after a yes (and the image, when the local model's is missing)
bash deploy/vision/run.sh key             # its key file; prints the path, never the key
nsf llm config --provider vision --url http://127.0.0.1:8826/v1 --model holo-3.1-9b \
  --key-file ~/.config/neuroscifi/inference/vision_api_key
nsf services status vision                # stopped; it starts when a step needs it and stops once idle
```

## Research on its own, nodes and resources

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

Idle unloading never stops a service during a voice session in use, a running task or an in-flight request; a voice session left open but unused for 30 minutes no longer holds it off (`--set voice=off` keeps any open session counting). A service it unloaded reloads on its next use; a memory lookup never waits for it and is answered from the word ranking meanwhile. Details: [Resource scheduling](../architecture/RESOURCE_SCHEDULING.md) and [Research policy](../autonomy/RESEARCH_POLICY.md).

## Run as system services

`sudo bash deploy/install.sh --llm-user USER` installs the full stack as systemd units, disabled: the core (Pocket, the console, the worker, the checkpoints and Web Cortex), the Web Cortex extras, the open-webSearch daemon, SearXNG, the local model, the memory models (the unit of the configured memory server) and voice. USER is the account that runs the model services and may use Docker; the memory models and voice run as it too, unless `--memory-user` or `--voice-user` name another. Without it the installer stops before it changes anything: the Node and npm check and the account check run first, and the services' own account, `neuroscifi`, is refused as `--llm-user`, `--memory-user` or `--voice-user` (it has no Docker access). `--core` installs the core alone, and one or more service flags (`--searxng`, `--llm`, `--memory`, `--voice`, `--web`, `--websearch`) install the core and those only. `--dry-run` shows the plan and writes nothing. Nothing is enabled or started. Once the weights are in place and the voice images are built, enable the stack in this order. The installer's closing message gives the command that gets them, run as USER: `sudo -u USER -H env NSF_REPO=SOURCE PREFIX/venv/bin/nsf services fetch` (it asks before it downloads and starts nothing). It puts the weights in USER's home, so with a different `--memory-user` or `--voice-user`, run `nsf services fetch memory` or `voice` as that account too: it would not find them in USER's home.

1. the search engine: set `User=` (an account that may use Docker) and `Environment=NSF_DB=/var/lib/neuroscifi/instance.sqlite` with `sudo systemctl edit neuroscifi-searxng.service`;
2. `sudo systemctl enable --now neuroscifi-searxng.service neuroscifi-websearch.service`;
3. `sudo systemctl enable --now neuroscifi-vllm.service`;
4. `sudo systemctl enable --now neuroscifi-memory.service` (or the two units of `NSF_MEMORY_SERVER=vllm`; never both kinds: they hold the same two ports);
5. `sudo systemctl enable --now neuroscifi-voice-asr.service neuroscifi-voice-tts.service`.

`--idle` (the idle timer and the wake units) is never part of the default: it needs `--db` and a second account, and with the full stack you name every service flag and `--idle`. With `--idle`, the services' account and the account that runs the models share only what they must: every step inside the services' folder runs as that account, and a polkit rule lets the idle account start and stop exactly the model units. With `--idle --searxng`, SearXNG runs as the idle account and only reads the individual's file; its first start prints the one command to run as the services' account. Re-running the installer keeps the arrangement. Plain steps: [Runbook](../operations/RUNBOOK.md); checked with two real accounts in a user namespace by `scripts/two_account_check.py`.
