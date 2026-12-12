# The front and the sandbox profiles of the Mac services

Two pieces the Mac services will stand on, built before the services themselves (Mac Studio programme, packages
MS-34, MS-25p and MS-26p). Neither runs a service yet: the launchers that will use them come in later packages
(MS-21 speech recognition, MS-24b the model on llama-server, MS-25 and MS-26 the wiring). Nothing here is claimed
equal to the DGX Spark.

## The generic front (`deploy/macos/front.py`)

A native Mac server (whisper.cpp's `whisper-server`, llama.cpp's `llama-server`) answers what NeuroSciFi sends, but
not everything the service contract ([SERVICE_CONTRACTS.md](SERVICE_CONTRACTS.md)) asks. The front is a small
program, standard library only, that sits on the port the product calls and passes the requests on to the server.

```
python3 -I -S deploy/macos/front.py --kind asr --port 18431 --served-name whisper-large-v3-turbo \
    --key-file ~/.config/neuroscifi/voice/api_key --upstream unix:/path/to/asr.sock \
    --loaded-sha256 <the digest the launcher computed>
```

| Row | The front | How |
|---|---|---|
| X1 listens on this computer only | supplies | it listens on 127.0.0.1 or ::1, given by number, and refuses any other address |
| X2 the key is required | supplies | every route but `/health` and `/metrics` needs `Authorization: Bearer` with the key of a 0600 file of this account, compared in constant time; the key is never passed on |
| V2, L1 the model list | supplies | `/v1/models` names `--served-name` |
| X4 the idle figures | supplies | `/metrics` holds `vllm:num_requests_running`, `vllm:num_requests_waiting` and `vllm:request_success_total`, labelled `source="front"`: counted by the front, not by the runtime |
| X5 which weights | relays | `/health` carries `X-NSF-Loaded-Sha256` from `--loaded-sha256` (the launcher hashes the files it passes before it starts the runtime), else the runtime's own header |
| sizes | supplies | a request and a reply are capped as the product's clients cap them (model: 8 MiB and 8 MiB; speech recognition: 4 MiB and 1 MiB) |
| L7 priority | approximates | the runtime's slots (`--slots`) go to the waiting requests by priority (lower first, then by arrival); a running request is never pre-empted; a priority that is not a whole number is refused with 400; the field is removed before the request is passed on. Named: "priority by admission order only" |
| X3 a client goes away | approximates | the front closes its connection to the runtime at once. Its own running figure then drops; whether the runtime stops working is the runtime's, measured on the runtime |
| L4 schema while decoding, L3 true streaming, L8 `cached_tokens`, X6 template rendering | cannot | the runtime's own, or a named limitation |
| L12 the histograms `nsf resources` reads | cannot | not made up: the probe's L12 fails behind the front, and those figures read "not reported by this runtime" |

It relays only the routes of the contract: for the model `/v1/chat/completions`, `/tokenize` and
`/apply-template`; for speech recognition `/v1/audio/transcriptions` (whisper-server is started with
`--inference-path /v1/audio/transcriptions`). `/health` answers 200 when the runtime answers 200 and 503 otherwise
(the probe reads 503 as "loading"). It logs no request and no reply.

**Where the runtime listens.** `unix:/path` is the way that keeps the key the only way in: the socket's folder must
belong to this account and be closed to every other (mode 0700), and the path is at most 103 bytes (macOS). A
runtime on a loopback port (`http://127.0.0.1:PORT`) can be reached by any program of any account on this computer
without the key: a named limitation wherever it is used.

**How it is tested** (`tests/test_front.py`). The real contract probe runs its rows against the front, which
relays to stand-in runtimes: the contract's own stub handlers, served without a key. Speech recognition on a Unix
socket passes V1, V2, X1, X2, X4 and X5; the model on a loopback port passes every required row (probe exit 0) and
L6, L7, L8, X3, X4 and L10, and fails L12 as it must. The other tests: wrong or missing keys never reach the
runtime; only the contract's routes are relayed; the figures are the ones `idle` reads; a client that leaves makes
the runtime see its connection end within 2 s and is not counted a success; size caps; priority order; health and
the hash header; the refusals (addresses, upstreams, key files); the connection cap; and the program itself under
`python3 -I -S`, stopped by SIGTERM.

## The sandbox profiles (`deploy/macos/sandbox/*.sb`)

macOS `sandbox-exec` profiles (deprecated by Apple, still shipped, no supported replacement for command-line
programs). Each denies everything by default, imports the system's base profile, and then only allows: so the order
of its rules cannot change what it grants.

| Profile | Used for | Allows |
|---|---|---|
| `decode.sb` | the child that decodes a handed-over file | reading; writing in its own empty folder; nothing else: no network, no new process |
| `front.sb` | the front | reading; listening on its loopback port; connecting to the runtime's socket or loopback port; no writes |
| `service.sb` | the model, speech recognition, speech synthesis (one text today) | reading; writing in its cache and log folders and its socket; listening on its loopback port or socket; no outbound network |
| `memory.sb` | the memory models' server | reading only its runtime, code, two model folders and key file (and the system's libraries); writing its cache and its two sockets; listening on its two sockets; no TCP, no name lookup |
| `forward.sb` | the memory forwarder | reading anything but the memory key; listening on its two loopback ports; connecting to the server's two sockets |

None may start another program than its own (no fork, no exec but the program and its runtime). Apple's GPU is not
in any profile yet: MS-26 adds what a real runtime needs, with the real runtime and its negative controls on a Mac.

`deploy/macos/contain.py`:
- `contain(argv, name, values)` gives the `sandbox-exec -f <profile> -D KEY=VALUE ... argv` of a process. Every
  parameter the profile declares in its `;; params:` line must be given (PROGRAM is argv[0], resolved), and every
  path is resolved: the sandbox compares real paths (`/private/tmp`, never `/tmp`).
- `watch(proc, cap)` is the decode child's memory bound on macOS, which accepts no `RLIMIT_AS` (the runner's probe
  of 2026-12-05). It reads the child's physical footprint (`proc_pid_rusage`) every 20 ms and kills it past the
  cap. It is not a hard ceiling: an allocation between two readings can pass the cap by (allocation rate x 20 ms).

## The negative controls (`deploy/macos/sandbox_probe.py`)

```
python3 deploy/macos/sandbox_probe.py run --out sandbox-controls.json
```

For each profile, a trivial child (this same file) runs under it and tries what the profile must allow and what it
must refuse; each attempt is reported as allowed, blocked (refused with "operation not permitted", the sandbox's
answer) or failed otherwise. A refusal for another reason (a timeout, an unreachable network) does not count as the
sandbox's: that control does not pass.

| Profile | Must work | Must be blocked (design §8) |
|---|---|---|
| decode | create a file in its folder; read a file | connect to a loopback port and to a public address (n2); create `~/nsf-escape` (n3); start `/bin/sh` (n4); and n1: a child allocating 4 GiB is killed by the watchdog at 1 GiB, its recorded peak at most 512 MiB above |
| front | listen on its port and take a connection; reach the runtime's socket and port; read its key | create a file; listen on 0.0.0.0; another loopback port; a public address; `~/nsf-escape`; `/bin/sh`; and its port is not reachable on the machine's network address (n4) |
| service | listen on its port and its socket; write its cache and logs | listen on 0.0.0.0 or another port; connect out (n2); `~/nsf-escape` (n1); `/bin/sh` (n3); the network address (n4) |
| memory | listen on both sockets; read both model folders, its key; write its cache | connect to a loopback port and a public address (n1); look up a name (n2); read a file elsewhere in the home folder (n3); create `~/nsf-escape` (n4); listen on a TCP port; `/bin/sh` |
| forward | listen on its port; reach the server's socket | read the memory key (n5); connect out; `~/nsf-escape`; `/bin/sh` |

Exit 0 when every control passed, 1 when one did not (a finding, in the record), 2 when it could not run. Decode's
n5 (the hostile-file tests with the guard on) belongs to MS-25, which wires the profile into the guard.

**Where it runs.** On Linux the profiles cannot run. `tests/test_macos_sandbox.py` checks their text against the
rules above (a small reader of their s-expressions), `contain()` and the watchdog, and runs the probe's children
UNCONFINED (`--no-sandbox`): then every one of the 28 negative controls must report its escape, so none can pass by
being unable to fail. On macOS, the `sandboxes` job of `.github/workflows/macos.yml` runs the probe with
`sandbox-exec` on every push and keeps `sandbox-controls.json`; it fails only when the probe crashes. The runner is
macOS 26 in a virtual machine on an M1: its result is evidence of the design, not of a Mac Studio, which repeats
every control (`ACCEPTANCE_MAC.md` §6).
