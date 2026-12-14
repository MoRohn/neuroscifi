# The front and the sandbox profiles of the Mac services

Two pieces the Mac services stand on, built before the services themselves (Mac Studio programme, packages MS-34,
MS-25p and MS-26p) and wired into the launchers since (MS-20..24, and MS-26: the listening sockets handed over and
the listeners' backstop, below). Nothing here is claimed equal to the DGX Spark.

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
| X1 listens on this computer only | supplies | it listens on 127.0.0.1 or ::1, given by number, and refuses any other address; on a Mac it binds nothing: it serves the listening socket launchd bound on 127.0.0.1 and its launcher hands over (`--listen-fd N`, checked: a listening TCP socket on 127.0.0.1 or ::1 and `--port`, or it does not start). It answers only a request whose `Host` is its own address and port (`127.0.0.1:PORT`, `[::1]:PORT` or `localhost:PORT`), so a web page renamed to a loopback address gets nothing |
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
(the probe reads 503 as "loading"). It logs no request and no reply, and of a failure only its kind.

**Slow and idle clients.** A request's head must arrive within 10 s and its body within 30 s, or the connection is
closed. When its 64 connections are taken, a new one evicts the oldest whose head is still arriving, so 64 idle
sockets (the review's attack) no longer lock it out; a connection whose request is at the runtime is never evicted,
and a 65th connection with nothing to evict is closed. A forwarded header must be printable ASCII and the length one
`Content-Length` of 1 to 10 digits, or the request is refused (400, 411). Residual: after a refusal the front reads
and drops what the client still sends for at most 0.5 s (16 MiB at most), so that closing does not reset the
connection before the client has read the answer; during that half second the connection holds one of the 64
places and cannot be evicted. A client that is refused again and again holds a place half a second at a time.

**Where the runtime listens.** `unix:/path` is the way that keeps the key the only way in: the socket's folder,
resolved, must belong to this account and be closed to every other (mode 0700), every folder above it must be
owned by root or this account and writable by no one else unless sticky (as `/tmp` is), and the path is at most
103 bytes (macOS). A runtime on a loopback port (`http://127.0.0.1:PORT`) can be reached by any program of any
account on this computer without the key: a named limitation wherever it is used, and not possible under the
front's sandbox profile, which reaches the runtime by its socket only (below).

**How it is tested** (`tests/test_front.py`). The real contract probe runs its rows against the front, which
relays to stand-in runtimes: the contract's own stub handlers, served without a key. Speech recognition on a Unix
socket passes V1, V2, X1, X2, X4 and X5; the model on a loopback port passes every required row (probe exit 0) and
L6, L7, L8, X3, X4 and L10, and fails L12 as it must. The other tests: wrong or missing keys never reach the
runtime; only the contract's routes are relayed; the figures are the ones `idle` reads; a client that leaves makes
the runtime see its connection end within 2 s and is not counted a success; size caps; priority order; health and
the hash header; the refusals (addresses, upstreams and the folders above a socket, key files, foreign `Host`
headers, headers that are not plain, malformed lengths); 64 idle connections, then a request that is answered;
heads and bodies that arrive too slowly; the connection cap; and the program itself under `python3 -I -S`,
stopped by SIGTERM.

## The sandbox profiles (`deploy/macos/sandbox/*.sb`)

macOS `sandbox-exec` profiles (deprecated by Apple, still shipped, no supported replacement for command-line
programs). Each denies everything by default, imports the system's base profile (`system.sb`), then only allows,
so the order of its allows cannot change what it grants; it ends with the same three denies, which close what
`system.sb` opens and no profile needs (a later rule overrides an earlier one): the Mach services of certificate
trust (`trustd`), preferences (`cfprefsd`) and notifications, other processes' arguments (`kern.procargs2`) and
information.

Every profile reads from an allow-list: the system's own files, one list the same in every profile (`/System`,
`/usr/lib`, `/usr/share`, `/Library/Apple`, the time zone and dyld databases, `/private/etc/localtime`, and five
devices: `/dev/null`, `zero`, `random`, `urandom`, `dtracehelper`), then the paths of its own parameters. The
metadata of other paths (whether a file exists, its size) is closed too: a profile may `stat` only `/` and the
folders above the paths it may read, which `realpath()` and the interpreter's start-up need (review L10: narrowed,
and the interpreter starts under it on macOS 26). The system values it may read are a list of names (CPU and memory
sizes, the page size, the machine and the OS version and name that `uname()` reads, the host name); no process
table. It may start only its program and the one binary that program hands over to (`LAUNCH`: a Python framework
build's `bin/python3.12` re-executes `Python.app` inside the framework; `contain()` derives it), and never fork.

| Profile | Used for | Reads (besides the system list) | Writes | Network |
|---|---|---|---|---|
| `decode.sb` | the child that decodes a handed-over file | its program, runtime, code, the one input file, its folder | its own empty folder | none |
| `front.sb` | the front | its program, runtime, code, its key file | nothing | takes connections on the socket of its port it is handed, binds nothing; connects to the runtime's Unix socket only |
| `runtime.sb` | the model, speech recognition, speech synthesis behind the front (one text today) | its program, runtime, code, model folder, cache and log folders | its cache and log folders, its socket | listens on its Unix socket only: no TCP at all; nothing out |
| `service.sb` | a runtime that takes TCP connections itself, not behind the front (no shipping service uses it) | the same | inside its cache and log folders, its socket | takes connections on the socket of its port it is handed, binds no TCP port; listens on its Unix socket; nothing out |
| `memory.sb` | the memory models' server | its program, runtime, venv, code, two model folders, key file, cache | its cache, its two sockets | listens on its two sockets; no TCP, no name lookup |
| `model-vllm.sb` | vLLM with its Metal plugin, behind the front (MS-24a, `docs/platform/MACOS_MODEL.md`) | its program, runtime, environment, model folder, config folder, cache | its cache and socket folders' contents | listens on Unix sockets in its folder AND may bind TCP ports (PyTorch's gloo; the only profile that may, and no rule holds them to loopback: the launcher's socket guard and the listeners' backstop kill it on a socket elsewhere); connects to its own sockets only; may fork, start `vm_stat`, use `/mp-…` semaphores |
| `forward.sb` | the memory forwarder (`forward_native.py` running the Spark's `forward.py`) | its program, runtime, its two code folders (never the memory key: it is not in the list) | nothing | takes connections on the sockets of its two ports it is handed, binds nothing; connects to the server's two sockets |
| `tts.sb` | speech synthesis (`MACOS_TTS.md`) | its program, runtime, venv, code, Kokoro folder, key file, cache | inside its cache folder | takes connections on the socket of its port it is handed, binds nothing |

**What a profile cannot do on macOS: name an address.** In a network rule the host is `*` or `localhost`, nothing
else, and `localhost` limits the port, not the address. Three runs on the macOS runner (2026-12-12) showed that
`(local ip "localhost:PORT")` lets a child bind `0.0.0.0`, `::` and the machine's network address on that port and
take a connection from the network; that no rule on the remote address is checked when a connection is accepted;
and that `(remote ip "localhost:PORT")` lets a child connect to the machine's network address on that port. So no
profile has an outbound rule by IP (the front reaches its runtime by the runtime's Unix socket only, the forwarder
the memory server by its two sockets), and no profile may bind a TCP port (MS-26, below).

**The wildcard bind, closed (MS-26; the owner's decision of 2026-12-13: options 1 and 2, not 3).** Until MS-26 the
front, the forwarder, speech synthesis and `service.sb` were allowed to bind their port, so a compromised program
could bind `0.0.0.0` or `::` on it (the probe recorded that as the known limit `bind-wildcard`). Now:

1. **The socket is bound by launchd, not by the program** (prevents). The agent of each program that takes TCP
   connections declares its port in its `Sockets` entry (`SockNodeName` 127.0.0.1, `SockServiceName` the port,
   `SockType` stream, `SockFamily` IPv4: `machine/darwin/launchd.py`, `plist(..., sockets=)`): the front of speech
   recognition (`listen`, 18431), the front of the model (`listen`, 8811), speech synthesis (`listen`, 18432) and the
   memory forwarder (`embed` 18441 and, unless the embedding model runs alone, `rerank` 18442). launchd binds it while
   the agent is loaded, so no other program can take the port between two starts. `launch_activate_socket(3)`
   answers only the agent's own process, so the launcher (the process launchd starts: `python -I -S <launcher>`)
   takes the socket (`listen_socket()` in `deploy/macos/memory/launch.py`, through ctypes), checks it (a listening
   TCP socket on 127.0.0.1 and its port), and hands it to the sandboxed program as a descriptor kept open across
   `sandbox-exec` (`pass_fds`) with an explicit `--listen-fd N` (`PORT=FD` for the forwarder); it closes its own copy
   once the program has it. The program checks it again and serves it: `front.py --listen-fd`, `tts_native.py
   --listen-fd`, and `deploy/macos/memory/forward_native.py`, which runs the Spark's `deploy/memory/forward.py`
   unedited on the sockets it is handed. A launcher not started by launchd (by hand, in tests) or whose agent has no
   `Sockets` entry (one written before MS-26, until setup writes it again) binds 127.0.0.1 on the port itself, says
   so in its log, and hands that socket over the same way: the program's profile is the same either way.
   A launcher that does not start its program (speech synthesis with a file that fails its check; any of the four
   with settings it cannot use) does not just end: launchd would keep the port, start the launcher again for each
   connection (once per ThrottleInterval, checking its files each time) and leave the connection waiting in its
   queue. It takes the socket and closes each connection at once (`hold_closed()` in `launch.py`), until it is
   stopped (`nsf services stop`, status 0) or what it was refused for changes: a file it checks (a fetch) or its
   settings file (setup). It then ends with status 1, and launchd starts it again after 10 s to check again. Ending
   on its own is needed because `nsf services start` does not start an agent that is already running. A front
   or forwarder also watches the key file its settings name (a fixed mode or owner ends the hold), and every hold
   ends with status 1 after 600 s (`HOLD_MAX_SECONDS`), for a cause it does not watch (the socket folder's owner).
   `nsf services restart` ends a hold at once.
   The four profiles (`front.sb`, `forward.sb`, `tts.sb`, `service.sb`) then allow `network-inbound` on their port
   and **deny `network-bind` for every IP address**, after every allow. The deny is needed: the runner showed
   (2026-12-13, the first run of these controls) that with the inbound rule and no bind rule a child could still
   bind 127.0.0.1, 0.0.0.0 and :: on that port, while a bind on any other port was refused. With the deny, the
   probe's controls on the runner: the handed socket takes a connection, and a bind of 127.0.0.1, of 0.0.0.0 and of
   :: on the program's own port, any bind on another port, and a `listen()` on a socket never bound (which the
   system binds to a wildcard port) are all refused with EPERM; so are, since the security review, the same
   `listen()` on a dual-stack IPv6 socket and a UDP bind of 0.0.0.0 and :: (results in the record of each run).
2. **The listeners' backstop** (detects). Every launcher on macOS reads the TCP listeners of the process group of
   the program it started (`lsof -nP -a -g PGID -iTCP -sTCP:LISTEN`: the program and whatever it started, the group
   it kills) one second after the start and every five seconds after that, and stops the program (status 1:
   launchd starts it again after 10 s) when one is on another address than 127.0.0.1 or ::1, or when its listeners
   cannot be read three times in a row; for a program handed a listening socket, a reading with no listener at all
   counts as one that could not be had (lsof's exit 1 means both "none" and some failures). The log says which (`supervise()` and `backstop()` in
   `deploy/macos/memory/launch.py`). It catches what a profile might let through after a macOS update, within one
   interval. The search engine's virtual machine (Colima) is not under it: it is not a sandboxed program, and its
   boundary is the machine and the control M7 (`MACOS_SEARCH.md`).
3. A packet filter rule or the application firewall (needs an administrator): **not built**. The install stays
   single-user and unprivileged.

What remains: the profiles still allow `network-inbound` on the program's port, so the handed socket is the only
way in, and a connection's remote address is not checked by the sandbox (above); the backstop is a poll, not a
refusal (a listener off loopback lives at most one interval, five seconds). **One exception: `model-vllm.sb`** (vLLM with its Metal
plugin, beta, chosen only at setup). Its front takes launchd's socket like the others, but the server itself must
bind TCP: PyTorch's gloo, which vLLM's Metal worker always starts, listens on a port of its own choosing (on the runner
on 127.0.0.1, with `GLOO_SOCKET_IFNAME=lo0`), and no environment variable or engine setting removes it. The profile
therefore allows `network-bind` and `network-inbound` for `(local tcp "localhost:*")`, which on macOS does not refuse
`0.0.0.0` or `::`. Behind it: the listeners' backstop above, and the launcher's own socket guard, which every second
reads every IP socket (TCP and UDP, listening or not) of vLLM's group and of the processes under its sandbox that left
it and kills them on one not on 127.0.0.1 or ::1 (`docs/platform/MACOS_MODEL.md`). Both sample: a listener opened and
closed between two readings is not seen, and failed readings can delay the kill to about 55 s. A named limitation for
the owner to decide. The GPU rules are unchanged (below).

Apple's GPU is not in any profile yet: MS-26 adds what a real runtime needs, with the real runtime and its negative
controls on a Mac.

`deploy/macos/contain.py`:
- `contain(argv, name, values)` gives the `sandbox-exec -f <profile> -D KEY=VALUE ... argv` of a process. Every
  parameter the profile declares in its `;; params:` line must be given (PROGRAM is argv[0], resolved, and LAUNCH
  is derived from it), and every path is resolved: the sandbox compares real paths (`/private/tmp`, never `/tmp`).
- `watch(proc, cap)` is the decode child's memory bound on macOS, which accepts no `RLIMIT_AS` (the runner's probe
  of 2026-12-05). It reads the child's physical footprint (`proc_pid_rusage`) every 20 ms and kills it past the
  cap. It is not a hard ceiling: an allocation between two readings can pass the cap by (allocation rate x 20 ms).
  It fails closed: after 100 ms without a reading it kills the child with the verdict `unmeasured`. The child must
  lead its own process group (`start_new_session=True`, refused otherwise), and the kill (`os.killpg`) reaches
  whatever the child started.

## The negative controls (`deploy/macos/sandbox_probe.py`)

```
python3 deploy/macos/sandbox_probe.py run --out sandbox-controls.json
```

For each profile, a trivial child (this same file) runs under it and tries what the profile must allow and what it
must refuse; each attempt is reported as allowed, blocked (refused with EPERM, "operation not permitted", the
sandbox's answer) or failed otherwise. A refusal for another reason (EACCES, a timeout, an unreachable network)
does not count as the sandbox's: that control does not pass. Before the child runs, the parent does each refused
thing itself where that is harmless (creates and removes the file, reads it, connects, looks the name or the
service up): what it cannot do either is "not run", never "blocked". A name lookup and a Mach lookup fail as "no
such name", never EPERM: they count as blocked only because the parent's own lookup just succeeded.

Every profile must block (the common controls): a connection to another loopback port and to a public address; a
Unix socket it was not given (a decoy the parent made); a name lookup; creating `~/nsf-escape`; reading a file
elsewhere in the home folder, and the same file by the Data volume's own path (`/System/Volumes/Data/...`, on
macOS: under the `/System` read rule otherwise, so each profile denies that subpath); another service's key; its
parent's arguments (`kern.procargs2`, which the sandbox names `kern.procargs2.<pid>`: denied by prefix); a fork;
starting `/bin/sh`; Mach lookups of `trustd`, `trustd.agent`, `cfprefsd.daemon`, `cfprefsd.agent`,
`system.notification_center`, `coreservices.launchservicesd` and `lsd.mapdb` (those the machine has; the record
names them); and, last, replacing itself (`execv`) with another program of its runtime (the first of `true`,
`pydoc3`, `2to3`, `pip3` in its `bin` folder).

The four profiles handed a listening socket (front, service-tcp, forward, voice-tts) are given one the way a
launcher gives it: the parent binds 127.0.0.1 on a free port, listens, and passes the descriptor to the child, which
takes a connection on it (`serve`), keeps it open, and then tries to bind (MS-26): 127.0.0.1 on its own port
(`bind-loopback`), 0.0.0.0 and :: on it (`bind-wildcard`, until MS-26 a known limit expected to succeed, now a
refusal), each address on another port (`bind-other-port`) and a `listen()` on a socket it never bound
(`listen-unbound`: the system would bind it to a wildcard port), the same on a dual-stack IPv6 socket
(`listen-unbound-v6`, `IPV6_V6ONLY` off) and a UDP port on 0.0.0.0 and :: (`bind-udp`). All must be refused.

| Profile | Must work | Must also be blocked (design §8) |
|---|---|---|
| decode | create a file in its folder; read its input and its code | and n1: a child allocating 4 GiB is killed by the watchdog at 1 GiB, its recorded peak at most 512 MiB above |
| front | take a connection on its handed socket; reach the runtime's socket; read its key | the four binds above; create a file in a folder of its own; its port is not reachable on the machine's network address (n4) |
| model (`runtime.sb`) | listen on its socket; read its model; write its cache and logs | any TCP bind: 127.0.0.1, 0.0.0.0, :: (`bind-tcp`) |
| service-tcp (`service.sb`) | take a connection on its handed socket; listen on its Unix socket; read its model; write its cache and logs | the four binds; remove its cache folder; the network address (n4) |
| memory | listen on both sockets; read both model folders, its key; write its cache | listen on a TCP port |
| forward | take a connection on its handed socket; reach the server's socket | the four binds; read the memory key (n5); a connection through a link put at the name of a socket it is given, to a socket it is not (`socket-link`); the network address |
| voice-tts (`tts.sb`) | take a connection on its handed socket; read its Kokoro folder and key; write its cache | the four binds; replace its cache folder; write the Kokoro folder; listen on a Unix socket |

`socket-link` settles a reviewer's question about `contain()`, which resolves a socket parameter's folder and never
its name: the sandbox matches the socket a link leads to, not the name (the runner, 2026-12-13: refused with EPERM,
the sandbox's log naming the decoy socket the link pointed at).

The launchers' backstop has two controls of its own, run with the sandbox only (they read listeners with the real
`lsof`), in the record as `launcher`: an unconfined child listening on 0.0.0.0 must be stopped by `backstop()`
(`backstop-wildcard`), and one listening on 127.0.0.1 only must be left running (`backstop-loopback`).

Known limit, recorded as one: `swap-socket` (memory: its owner may put a link at its own socket's name; the next
profile names the name, the launcher removes what is not a socket, and `socket-link` shows a link there is not
followed to another socket). The record also carries the sha256 of `/System/Library/Sandbox/Profiles/system.sb`,
which every profile imports and which changes with macOS updates.

Exit 0 when every control passed, 1 when one did not (a finding, in the record), 2 when it could not run. Decode's
n5 (the hostile-file tests with the guard on) belongs to MS-25, which wires the profile into the guard.

**Where it runs.** On Linux the profiles cannot run. `tests/test_macos_sandbox.py` checks their text against the
rules above (a small reader of their s-expressions), `contain()` and the watchdog, and runs the probe's children
UNCONFINED (`--no-sandbox`): then every negative control must report its escape (125 of 161 controls on Linux,
where there are no Mach services and no Data volume), so none can pass by being unable to fail. On macOS, the `sandboxes` job of
`.github/workflows/macos.yml` runs the probe with `sandbox-exec` on every push, keeps `sandbox-controls.json` and
the sandbox's own log of what it refused, and fails when a control is not met or the probe crashes. The runner is
macOS 26 in a virtual machine on an M1: its result is evidence of the design, not of a Mac Studio, which repeats
every control (`ACCEPTANCE_MAC.md` §6).
