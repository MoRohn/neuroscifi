# The local model on a Mac (packages MS-24b, MS-23, MS-24t)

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
| `deploy/macos/providers.json` (`llama-cpp`) | The provider's terms and limits; `installs` lists every path it puts on the Mac. vLLM's Metal plugin (`vllm-metal`, package MS-24a) is listed after it and is not built: it is the next package. |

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

`nsf services probe model --random-weights` asks the same of any model server; it is for a test model only.

## Removing it

`nsf uninstall` (and the installer's own removal when `nsf` does not run) stops and removes both agents, the build
environment with the program (`~/.local/share/neuroscifi/venvs/model`), the conversion's environment if a conversion
stopped half-way (`venvs/model-convert`), the cache and socket folders, the logs and the process-number files. **The
weights are removed at the default level**, as every other model's are (the 8-bit file, and a BF16 download left by a
conversion that did not finish: both under `~/.local/share/neuroscifi/models`), because they are 32 to 95 GB that
NeuroSciFi alone uses; a later install makes the file again. Kept unless you remove everything: your settings, the key
and this Mac's record of its first conversion (`~/.config/neuroscifi/inference`), so a later conversion is still held
to the first one's hash.

## What is not known yet

- Whether it runs on a real Mac Studio at all, and on Apple's GPU under `model.sb`.
- Its speed, its memory use (the watchdog's cap of 60 GiB is an estimate: the file, the KV cache and work buffers), and
  how long the conversion takes.
- Its answers against the Spark's: not measured.
- The reference conversion's hash (D3): not produced; tensor identity to an independent conversion: not checked.
- It is not unloaded while idle on a Mac (the idle policy reads containers).
