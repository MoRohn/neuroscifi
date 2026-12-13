# The local model on a Mac (packages MS-24b, MS-24a, MS-23, MS-24t)

A beta, as the rest of the Mac: **Beta only on Mac Studio**. Built for the Mac Studio, not yet run on a real one, no
guarantee. It is the same model as the DGX Spark's, Qwen3-30B-A3B-Instruct-2507, as an 8-bit file (Q8_0) instead of
the Spark's FP8 file. Its answers, its speed and its memory use on a Mac are not measured, and nothing here claims them
equal to the Spark's (owner decision D10 is unsigned).

Add it with `nsf setup --with model`, on a Mac with **at least 96 GiB of memory** (owner decision D6: a Mac with 36 to
64 GiB gets no local model, and `nsf setup` and `nsf services status model` say so with the Mac's own figure). The
installer's core install on a Mac never plans it. Before anything is fetched, setup says what it will take:

| | |
|---|---|
| Download | about 61.2 GB of Qwen's own weights (BF16), about 123 MB for the build, about 150 MB for the conversion's environment |
| Disk at the peak | about 95 GB: the BF16 weights and the 8-bit file made from them side by side, the conversion's environment and the build; setup checks the free disk first and stops if it is short |
| Disk after | about 32.5 GB (the 8-bit file) and the program; the BF16 weights and the conversion's environment are deleted |
| Time | about 1 to 3 hours, an estimate (not measured on a Mac), most of it the download and the conversion |

It also needs Apple's Command Line Tools (a compiler): setup checks and, where they are missing, says to run
`xcode-select --install`. It never installs Homebrew.

## What runs

| Part | What it is |
|---|---|
| llama.cpp v1.1.1 `llama-server` | The model server (MIT), built on the Mac. It listens on a Unix socket, not on a port. Qwen's own chat template, read from the file, is rendered by its jinja engine (`--jinja`): tool calls in the hermes form the Spark's vLLM parses (`<tool_call>...</tool_call>`) come back as `tool_calls`, and a JSON schema is held by its grammar. |
| `deploy/macos/front.py` (kind `model`) | NeuroSciFi's front, on 127.0.0.1:8811, the Spark's port. It checks the key, answers `/v1/models`, `/metrics` and `/health` (with the loaded file's digest, X5), admits requests by priority (background research waits behind your questions) and reaches the server by its socket only. It reads each request strictly (one JSON object in UTF-8; anything else is refused) and passes on the request written again in ASCII, never the bytes it received; what reading requests costs it is capped together (each charged 5 times its body, 9 or 10 times if it holds characters outside ASCII, and 80 bytes per structural character, within 160 MiB at once: about 228 MiB at worst, under its watchdog's 256 MiB), and a request over that is answered 503 (413 if it could never fit). |
| `deploy/macos/model/llama_cpp_launch.py` | The launcher. Before each start it checks the file's size and sha256 (32.5 GB: about 15 seconds or more on a Mac's disk), then starts llama-server under `deploy/macos/sandbox/model.sb` and the front under `front.sb`, each under the memory watchdog of `deploy/macos/contain.py`. A file that differs keeps the server from starting, with the reason in `nsf services status model`. |
| `src/neuroscifi/machine/darwin/model.py` | Builds the program, makes the 8-bit file, writes the launcher's settings and the two launchd agents (`neuroscifi.model`, `neuroscifi.model-front`). |
| `src/neuroscifi/stack/native_model.py` | Gives `nsf setup`, `nsf start`, `nsf services` and `nsf check` the shapes of the container path; after a bring-up it runs the model's contract rows. |
| `deploy/macos/providers.json` (`llama-cpp`) | The provider's terms and limits; `installs` lists every path it puts on the Mac. vLLM with its Metal plugin (`vllm-metal`, package MS-24a) is listed after it: built, and used only when you choose it (below). |

**What llama-server is asked.** The Spark's settings, read from `deploy/vllm/vllm.env` and your
`~/.config/neuroscifi/inference/vllm.env`: the port, the key's folder, and the KV cache. The Spark's figures (13.96 GB
of KV cache, 32 768 tokens a request, 8 requests) give 4 requests at once on a Mac, each with its own 32 768 tokens
(`-c 131072 -np 4 --no-kv-unified`): llama-server keeps its KV cache in 16 bits, 98 304 bytes a token for this model.
Every layer meant for Apple's GPU (`-ngl 999`; not yet seen working under the sandbox, see below), no automatic resizing (`-fit off`), no prompt cache beyond the requests' own
(`-cram 0`), no built-in chat app (`--no-webui`), no `/slots`, `--offline`. Its own key option is not used: the front
checks the key, and the socket is in a folder only your account can enter. The launcher gives it no environment of its
own (llama-server reads `LLAMA_ARG_*` variables; none passes).

**Apple's GPU, or the processor.** The build has Metal on, and the shaders are compiled by macOS when the server starts
(`GGML_METAL_EMBED_LIBRARY`, so no Xcode is needed). Whether Apple's GPU works under `model.sb` has not been seen: the
profile opens the GPU's driver clients and Metal's shader compiler only when its `METAL` parameter is `1` (the same
candidate rules as memory by meaning's). If it does not, put `NSF_LLAMA_METAL=0` in
`~/.config/neuroscifi/inference/vllm.env`: the program is built again without Metal and runs on the processor (slower).

## The second way: vLLM with its Metal plugin (MS-24a, beta, chosen only by you)

llama.cpp is the default. vLLM (the Spark's own server) with vllm-metal, its community plugin for Apple's GPU, is a
second way to run the same file, which setup uses **only when you choose it**:

    nsf setup --with model --model-provider vllm-metal      # and back: --model-provider llama-cpp

Setup records the choice in `~/.config/neuroscifi/mac-providers.json` (0600, read only as setup writes it) and keeps it
for later runs; it never switches on its own (owner decision D23), and the plan screen names the other way and its
command. Both serve the same 8-bit file under the same served name on the same port behind the same front, with the
same two launchd agents, so `nsf llm config` and your Neuro agent's answers need no change; switching stops the other
one's agents before writing its own. The file is made exactly as above (the same conversion, the same D3 record).

| Part | What it is |
|---|---|
| vLLM 0.35.0 and vllm-metal 0.35.0 | Their publishers' wheels from GitHub releases (`vllm-0.35.0+cpu-cp38-abi3-macosx_11_0_arm64.whl`, sha256 `31e7b8ca7809374be4040c48911f433a8e8a1a27909e7f96231585a0388653c7`; `vllm_metal-0.35.0-cp312-cp312-macosx_15_0_arm64.whl`, sha256 `71ae9c25f49e533e223bd4e1a7abababe79c968ec80389b7acd899ea66e352dc`; both checked against GitHub's own digests), in `deploy/macos/model/metal/requirements.lock` with every other wheel by sha256: MLX 0.32.5 (the plugin's exact pin), mlx-vlm 0.8.3, transformers 5.25.1, PyTorch 2.14.0. |
| mlx-lm | The plugin asks for it from a git commit (`4cfc6478473b0668ede3eb0cc93f2a9181a15052`, newer than any release on PyPI): GitHub's archive of that commit, pinned by sha256 (`d6623b52ddbfbfd6059b0f3a431ad124199f71e376e3e33f1632b0ee0fb989d9`, `deploy/macos/model/metal/source.json`), built on your Mac offline into a wheel with build tools pinned by hash (`build.lock`) and installed without dependencies. It is Python only: no compiler is needed. |
| The config and tokenizer | A GGUF file carries no Hugging Face config, so vLLM reads the model's config, tokenizer, chat template and generation settings from Qwen's own small files of the same pinned revision (catalog entry `qwen3-30b-a3b-instruct-2507-config`, 16 MB, each by sha256). |
| `deploy/macos/model/vllm_metal_launch.py` | The launcher. It checks the file and the config files against their lines, empties the cache folder, then starts `vllm serve` under `deploy/macos/sandbox/model-vllm.sb` with its HTTP API on a Unix socket (`--uds`; the engine's gloo still opens a TCP port, below) and the same front under `front.sb`, handed the socket launchd binds on 127.0.0.1:8811 (MS-26: `front.sb` allows no TCP bind; the agent's `Sockets` entry). vLLM runs as two processes (its API server and its engine), so the memory watchdog reads the footprint of the whole process group and of any process that left it (cap 60 GiB, an estimate), and a socket guard watches their internet sockets (below). |
| `src/neuroscifi/machine/darwin/model_metal.py` | Installs the environment, writes the launcher's settings (`~/.config/neuroscifi/inference/model-metal.json`) and the two agents. |

**What vLLM is asked.** The Spark's `deploy/vllm/vllm.env` flags that vllm-metal accepts: the served name, the KV cache
in bytes (`--kv-cache-memory-bytes`, 13.96 GB), 32 768 tokens a request, 8 requests at once, priority scheduling,
4 096 tokens a step, hermes tool calls (`--enable-auto-tool-choice --tool-call-parser hermes`), cached-token details,
no access log; and the config folder for the tokenizer, the config and the generation settings. Not passed:
`--gpu-memory-utilization` (0.45 is the Spark's fraction of another machine's memory; with a KV cache in bytes
vllm-metal sizes from that alone), `NSF_VLLM_EXTRA_ARGS`, a key of its own (the front checks it). vLLM is given nothing of
your environment: offline (`HF_HUB_OFFLINE`, `TRANSFORMERS_OFFLINE`), no usage reports, its home, caches, temporary
files and ZeroMQ sockets in its own folders.

**Its sandbox, and what it does not hold.** `model-vllm.sb` is `model.sb`'s rules for a Python program with its own
environment, and four more, each one seen needed on GitHub's runner:

- it may fork: vLLM's API server cannot run its engine in its own process (vLLM 0.35 builds the engine client of its
  asynchronous server as a second process whatever `VLLM_ENABLE_V1_MULTIPROCESSING` says), so the engine is a second
  process of the same interpreter. A process can leave the group with `setsid()` and give itself any name or
  arguments, so the launcher finds the server's processes by their sandbox, which no process can change or drop: every
  process of your account that `sandbox_check()` finds sandboxed, and whose sandbox lets it read the server's own
  folders (its cache, environment, model, config and socket folders) and refuses it the home folder and one file in
  its cache folder that `model-vllm.sb` alone refuses (`.nsf-not-the-server`, made by the launcher; the server can
  neither read, remove nor rename it). Of NeuroSciFi's profiles only `model-vllm.sb` answers so. An application of
  yours that you gave the cache folder in an Open dialog may read that file, so it is not taken for the server; what
  is left is a sandboxed program that is granted each of those folders but refused that one file, which none is. At
  every reading, the guard also asks that the server's first process is still recognised and the launcher is not;
  if a macOS update changed these answers, the readings count as failed and the server is stopped. On GitHub's
  runner (runs 49167335403, 49168281560 and 49170356796) a process under `model-vllm.sb` that forked, left its
  session, renamed itself, ran uv's CPython directly and listened on `0.0.0.0` was found, and the socket guard killed
  it 1.2 s after it started watching; its attempt to put itself under a second sandbox (to change the answer) was
  refused, and so were its attempts to read, remove or rename `.nsf-not-the-server`. The launcher, a process of the
  environment's interpreter outside any sandbox, one under `front.sb`, one under a sandbox that reads everything and
  one under a sandbox that reads everything but the home folder (as an application given these folders) were not
  found, and after the escapee was killed nothing was. An earlier identity (the cache folder read, the home folder
  refused) also took six of Apple's own sandboxed programs of the runner's account for the server (CommCenter,
  geod, parsecd, siriknowledged and two widget extensions), and once one started late (run 49137565084, process
  3099, found after the escapee was killed); none of them may read the other folders. They count in the memory cap, the socket guard watches
  them, and they are killed before each start, after each stop, by `nsf services stop model`, by a switch of provider
  and by `nsf uninstall` once launchd has stopped the agents, each checked again just before it is killed (a process
  number may have been used again). On GitHub's runner a vLLM outlived its launcher when launchd killed the launcher
  first; the launcher now kills vLLM's group 10 s after its SIGTERM, and launchd waits 30. Where the sandbox cannot be
  asked, vLLM is not started;
- it may start Apple's `/usr/bin/vm_stat` (vllm-metal reads the swap counters before it sizes the KV cache, its check
  that the cache can be held without swapping), and no other program but its own interpreter;
- it may use POSIX semaphores named `/mp-…` (multiprocessing's locks between the two processes);
- it may bind and listen on TCP ports (TCP only, no UDP): PyTorch's gloo, vLLM's control plane between processes,
  listens on one even for a single process, and vLLM's rendezvous is already a file, not a TCP store. **The profile
  cannot hold that listener to the loopback address**: a rule names a port, not an address, so a compromised server
  could listen on `0.0.0.0` or `::` too. The launcher points gloo at the loopback interface (`GLOO_SOCKET_IFNAME=lo0`,
  `VLLM_HOST_IP=127.0.0.1`), and its socket guard lists the internet sockets (TCP and UDP, lsof) of the server's
  processes every second and kills them all on one not on `127.0.0.1` or `::1` (or when they cannot be read 5 times in
  a row); launchd starts it again. The listeners' backstop every launcher has since MS-26 runs beside it (the TCP
  listeners of the server's process group, every five seconds: `docs/platform/MACOS_FRONT_AND_SANDBOXES.md`); the
  guard is the stricter of the two (every second, UDP and connected sockets too, and the processes that left the
  group). **What remains, a named limitation the owner decides on:** the guard samples; it does not refuse. A listener
  opened and closed between two readings (about a second apart) is never seen, and such short openings can be
  repeated. A listener that stays is killed at the next reading, but each reading may take up to 10 s, and a server
  that slows lsof down can make readings fail: after 5 failed readings in a row it is killed, so the kill can come as
  late as about 55 s. No process under the server's sandbox escapes the watching, whatever its group, name or
  program. Narrowing the rule to gloo's one port does not help: torch has no setting for that port (it picks a free
  one), and on the runner, while gloo held `127.0.0.1:P`, a process under `model-vllm.sb` could still bind and listen
  on `0.0.0.0:P` and `[::]:P` with `SO_REUSEADDR` or `SO_REUSEPORT` (run 49132083655). `model-vllm.sb` is the only profile that may bind TCP; every other one is
  handed its socket by launchd and denied every bind.

It connects to nothing by TCP or UDP; its other sockets are Unix sockets in its own folder
(`~/Library/Caches/neuroscifi/vl`). Its cache folder is emptied whole before each start, so nothing one run writes is
there for the next. On the runner's virtual Mac its GPU is `AppleParavirtDeviceUserClient`,
one class more than the candidate set of `model.sb`: the profile opens it only when the launcher finds a virtual Mac
(`kern.hv_vmm_present` 1, its switch `VIRTUAL`), so on a Mac Studio the class stays closed.

**What it does not promise.** It runs on Apple's GPU only (no processor fallback; llama.cpp has one). vllm-metal is
alpha by its own classifiers, and 0.35.0 came out on 2026-12-12. PyTorch is vLLM's own pin, not the nightly build
vllm-metal's installer adds for a backend this model does not use. Its download is about 0.56 GB (the sizes of the
locked wheels) and it takes about 2.7 GB on disk (2.54 GB as installed on GitHub's macOS runner, in 65 seconds there).

## Built from source

llama.cpp's source archive of the tag `v1.1.1` (GitHub's `archive/refs/tags/v1.1.1.tar.gz`, 40 268 788 bytes, sha256
`fc070bab744397dba8bff7caf1b14346ff6305418da6a456ac5b74e293e4ed7b`, `deploy/macos/model/source.json`), fetched from
GitHub over HTTPS only and checked before anything is unpacked. CMake comes from its own wheel pinned by sha256
(`deploy/macos/model/requirements.lock`, the same `cmake==4.5.1` as speech recognition's) in a Python environment of its
own on uv's CPython 3.12.16. The build fetches nothing: llama.cpp's options that would download (its prebuilt web app,
OpenMP, KleidiAI, llguidance, its model-download client) are off, and so are its web app, TLS and its server-side tools
(`deploy/macos/model/source.json` lists every option). Only `llama-server` is kept; the source and build folders go.

## The model file, made here (MS-23, owner decision D3)

No third party's GGUF file is downloaded. The Mac downloads Qwen's own BF16 weights of `Qwen/Qwen3-30B-A3B-Instruct-2507`
at revision `0d7cf23991f47feeb3a57ecb4c9cee8ea4a17bfe` (25 files, 61 084 184 080 bytes, each pinned by size and sha256
in the catalog entry `qwen3-30b-a3b-instruct-2507-bf16`), converts them with llama.cpp's own converter
(`convert_hf_to_gguf.py` of the same pinned source) to `--outtype q8_0`, and checks the file made.

The converter runs in a Python environment of its own, every wheel pinned by sha256
(`deploy/macos/model/convert/requirements.lock`: torch 2.11.0, transformers 4.57.6, numpy 2.2.6, sentencepiece 0.2.1,
protobuf 4.25.8 and their dependencies; the lock's own sha256 is in the catalog), with nothing of your environment
(`env -i`, `python -E -s`), offline. Before it runs, every BF16 file is read again against its pin, whether it was
just downloaded or found already in place (a remembered check does not count), and one that differs stops setup with
nothing converted. One conversion runs at a time (the weights' lock). The environment and the BF16 weights are
deleted once the file is checked.

**What the file is checked against.** The catalog pins the converter's version, the source revision and, once there
is one, the reference conversion's file hash; a conversion must give the same hash, or setup refuses the file. Under
owner decision D3's default no reference conversion has been run (the Linux provenance job was not run), so **the
catalog pins no file hash yet**. The first conversion on a Mac records its size and sha256 there
(`~/.config/neuroscifi/inference/qwen3-30b-a3b-instruct-2507-q8_0.conversion.json`, kept with your settings when
NeuroSciFi is removed), and every later conversion on that Mac must give the same file or it is not used. The record
is read only as it is written (a regular file of your account, 0600, not a link, in a folder others cannot write), and
it names the converter, the source archive and the conversion environment it was made with: once the catalog pins
another, the record is stale, setup says so, and the next conversion is recorded in its place. The pin in the
catalog is to be made from that evidence by a reviewed edit. Until then:

- **Tensor identity to an independent conversion: not checked.** Nothing shows that a Mac's conversion gives the bytes
  another machine's would. The tiny model below shows the converter gives the same bytes on Linux and on GitHub's Mac
  for the same architecture; that is evidence, not proof, for the real file.
- The contract's X5 row says "cannot check" for the Mac's file: it reports the file it loaded, but the catalog holds no
  hash to compare it with.

**The tokenizer.** The Spark's FP8 checkpoint and the BF16 weights carry the same `tokenizer.json`,
`tokenizer_config.json`, `vocab.json` and `generation_config.json` (the same sha256 in the catalog). Their `merges.txt`
differ by one line: the FP8 file starts with `#version: 0.2`, which no tokenizer reads as a merge; the merges after it
are the same bytes (`scripts/weights/tokenizer_identity.py files`, run on this machine with both folders). The GGUF
file's own vocabulary is checked against `tokenizer.json` by token id, its merges in order and its end and padding
tokens (`tokenizer_identity.py gguf FILE --tokenizer DIR`): on the tiny model in CI, and on the real file wherever it is
made.

## The tiny model (MS-24t)

GitHub's macOS runner has 7 GB of memory and no GPU for Metal, so the real file never runs there.
`scripts/weights/make_tiny_qwen3moe.py` makes a model of the same architecture (`qwen3_moe`: experts, a router, q/k
norms, grouped-query attention), small (2 layers, 8 experts, 180 MB as Q8_0), with **random weights** from a fixed seed
and Qwen's **real** tokenizer and chat template, then converts it with the same pinned converter and command. Its
sha256 is pinned (`scripts/weights/tiny_qwen3moe.json`: made on Linux aarch64, reproduced in another folder and with
the tokenizer files downloaded again); the macOS runner must make the same bytes.

`.github/workflows/macos-model.yml` (informational; `ci.yml` is the gate) then builds llama-server with Metal (compiled,
not run) and without (run), makes the tiny file there, runs the tokenizer checks, starts it through the launcher, the
sandbox profiles and launchd exactly as setup would, and runs the model's contract rows with `--random-weights`:
random weights write noise, so the rows that need structure ask it of the runtime's own grammar (L4: the JSON schema;
L5: the tool call, with `tool_choice` naming `knowledge_query` and the hermes `<tool_call>` opening given, so the
runtime's grammar holds the arguments to the tool's schema and its parser must return `tool_calls`). X5 is checked
against the tiny file's own line; X6 against the token ids Hugging Face transformers gives the same 40 conversations
(`scripts/weights/render_ids.py`). The same driver (`scripts/macos_model_tiny.py`) passed L1-L5, L10 and X1-X6 against
a Linux build of the same llama-server behind the same front on the reference machine.

On GitHub's macOS runner (macos-26, run 49050559026 of `macos-model.yml`, 2026-12-13): both builds succeeded, the
tiny file came out with the pinned sha256 (the same bytes as on Linux), its vocabulary matched `tokenizer.json`, and
llama-server under `model.sb` on the processor, behind the front under `front.sb`, both started by launchd, passed
L1-L11 and X1-X6; L12 failed (llama-server's `/metrics` lacks 17 of the 20 figures `nsf resources` reads; the row is
optional for this provider). Apple's GPU was not there, so the Metal build was compiled, not run.

**vLLM with its Metal plugin on the runner.** `.github/workflows/macos-model-metal.yml` (informational) does the same
for `vllm-metal`: it installs the environment from the lock exactly as setup does (75 seconds, 2.55 GB), makes the
tiny file, runs one MLX operation on the GPU outside any sandbox and under `model-vllm.sb`, starts vLLM and the front
through the launcher, the profiles and launchd, and runs the contract rows with `--random-weights`. GitHub's runner
has a GPU for Metal (MLX sees an "Apple Paravirtual device"), so vLLM ran on it. Run 49110793598 (macos-26,
2026-12-13): MLX worked under the profile; vLLM loaded the tiny file on the GPU and answered behind the front about 80
seconds after its start; L1-L3, L6-L11 and X1-X6 passed. **L4 and L5 did not pass**: with random weights both answers
ran out of their 320 tokens inside the structure vLLM's grammar holds them to (L4: the JSON object opened, then only
white space, which vLLM's grammar allows without limit; L5: the hermes tool call and the tool's name, then an
argument that never ended), so the rows cannot tell, with random weights, whether a real model's JSON and tool calls
come back as they should; llama.cpp's grammar passed both on the same file. L12 failed as it does for llama.cpp
(optional). Runs 49102690341, 49105877524 and 49107742965 found the four rules `model-vllm.sb` adds (above), one at a
time. None of this is a real Mac Studio.

**L4 and L5 with a small real model.** To tell a weights artefact from a vllm-metal defect, the same workflow downloads
Qwen3-1.7B (Apache-2.0) at a pinned revision, each of its ten files checked against a sha256 taken here
(`scripts/weights/small_qwen3.json`), converts it to Q8_0 with the same pinned converter (2.17 GB), serves it through
the same launcher, profile and front, and runs L4 and L5 (with Qwen3's thinking turned off per request); then the same
file through llama.cpp as the control. Run 49118793254 (macos-26, 2026-12-13): **vllm-metal passed L4 and L5**, as
llama.cpp did; both returned `{ "colour": "blue" }` for L4 and a parsed `knowledge_query` call with
`{"topic": "James Webb Space Telescope"}` for L5. The tiny model's failure of L4 and L5 is therefore taken as a
property of its random weights, and the workflow's verdict accepts it only when the real model has passed both. One
runner limit was found on the way: with 512 MiB of KV cache vllm-metal refused to start because the 7 GB runner paged
memory out while it reserved it (run 49116421148); the workflow uses 256 MiB and one request at a time. A model of
1.7 billion parameters is not the 30-billion one a Mac Studio serves.

Runs 49113087230 and 49114893459 also showed that stopping the agents could leave vLLM running: launchd ended the
server's launcher before the launcher had stopped vLLM, which runs as a session of its own. The server's agent now
gives its launcher 30 seconds (`ExitTimeOut`), and `nsf services stop model`, a switch of provider and `nsf uninstall`
kill what still runs under the server's sandbox once launchd has stopped the agents. From run 49116421148 on, the launcher logs
"stopped" one second after its signal.

Two of the environment's pinned packages have published advisories. orjson 3.13.0: they concern input that the
front's routes do not pass to it; it is followed, not changed. setuptools 78.1.1: vLLM 0.35.0 asks for exactly this
version, so it cannot be raised while vLLM is pinned (a trial lock with setuptools 80 or later has no solution); it
is followed with vLLM's next pin. The server has no network out.

`nsf services probe model --random-weights` asks the same of any model server; it is for a test model only.

## Removing it

`nsf uninstall` (and the installer's own removal when `nsf` does not run) stops and removes both agents, the build
environment with the program (`~/.local/share/neuroscifi/venvs/model`), the conversion's environment if a conversion
stopped half-way (`venvs/model-convert`), the cache and socket folders, the logs and the process-number files; for vLLM
with its Metal plugin, its environment (`venvs/model-metal`), its cache (`~/Library/Caches/neuroscifi/model-metal`) and
socket folder (`~/Library/Caches/neuroscifi/vl`) and the config and tokenizer folder. **The
weights are removed at the default level**, as every other model's are (the 8-bit file, and a BF16 download left by a
conversion that did not finish: both under `~/.local/share/neuroscifi/models`), because they are 32 to 95 GB that
NeuroSciFi alone uses; a later install makes the file again. Kept unless you remove everything: your settings, the key
and this Mac's record of its first conversion (`~/.config/neuroscifi/inference`), so a later conversion is still held
to the first one's hash.

## What is not known yet

For vLLM with its Metal plugin, the same as for llama.cpp, and: whether it runs on a real Mac Studio (its GPU's
classes under the profile included), its speed and memory use there (the cap of 60 GiB is an estimate), how its
answers compare with llama.cpp's on the same file, and whether its JSON and tool calls pass L4 and L5 with the
30-billion model (with a 1.7-billion one they passed on the runner).

- Whether it runs on a real Mac Studio at all, and on Apple's GPU under `model.sb`.
- Its speed, its memory use (the watchdog's cap of 60 GiB is an estimate: the file, the KV cache and work buffers), and
  how long the conversion takes.
- Its answers against the Spark's: not measured.
- The reference conversion's hash (D3): not produced; tensor identity to an independent conversion: not checked.
- It is not unloaded while idle on a Mac (the idle policy reads containers).
