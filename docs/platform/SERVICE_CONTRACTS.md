# Service contracts and `nsf services probe`

NeuroSciFi's own clients expect certain answers from the four included services: the language model, memory by
meaning, voice and the search engine. Those expectations are written down as 32 rows in
`src/neuroscifi/stack/contract/rows.json`. `nsf services probe` checks a running service against the rows and says,
row by row, what passed, what failed and what it could not check.

```
nsf services probe                    # the services of the setup record
nsf services probe model voice        # only these
nsf services probe --offline          # no search sent to the internet (Q1 is skipped)
nsf services probe --json             # the report as JSON
nsf services probe --out report.json  # also write the report to a new file (never overwrites)
```

`--yes`, `--timeout` and `--db` do not apply to `probe`. `--out` and `--offline` apply only to `probe`.

## What running it changes

The probe starts, stops, wakes and loads nothing. A service that is stopped, loading or not answering is reported
and left alone. It writes no file, except the one `--out` names, and it does not touch the database.

It does talk to the running services: about 90 small requests in all, 40 of them asking the model to count the
tokens of a conversation (X6). That moves their counters (`/metrics`), fills
the model's prefix cache, and adds lines to their request logs if they keep them. Q1 sends one search, the word
"weather", through the search engine to the internet. `--offline` skips it.

Only services on this computer are checked, at an IP address of its loopback (127.0.0.1, ::1). An endpoint on
another address, or an address with an IPv6 zone (such as `::1%lo`, which the list of listening sockets cannot
show), is "cannot check" and is never contacted. So is an endpoint given as a name, even `localhost`: a
name can lead to another address than the one the owner check looked at.

Before a key is sent, the probe asks the same owner check the product uses (`monitor.stranger`), for the very
address and port it connects to. That check:

- trusts a port held by this account, by root (Docker's port proxy) or by the owner of the key file;
- refuses a port held by any other account, and refuses when this computer's list of listening sockets cannot be
  read (then every row that needs the key is "cannot check" and no key leaves the probe);
- does not refuse when nothing is listening, or when the port's holder shows as uid 65534 (an account this user
  namespace cannot identify);
- is switched off by `NSF_LISTENER_CHECK=0` in the environment, as it is for the product.

The key never appears in what the probe prints.

## Where it looks for the services

The probe finds each service the way the deployment's own service code does, without opening the instance
database: the model at `NSF_VLLM_PORT` (else 8811); the memory models from `deploy/memory/memory.env` and the
owner's override; speech recognition and synthesis at `NSF_VOICE_ASR_PORT` and `NSF_VOICE_TTS_PORT` (else 18431 and
18432); the search engine at its default port. The probe never opens the instance database (it does not use
SQLite at all), so the individual's saved settings `asr_url`, `tts_url` and `searxng_url` are not read: a service
moved there is reported "not running". Code that knows the address passes it with `probe(endpoints=...)`.

## The rows

Required rows decide the result. Optional rows are shown but never make the probe fail.

| Row | Endpoints | Required | What it checks |
|---|---|---|---|
| L11 | model | yes | the model service answers its health check |
| L9 | model | yes | the model service takes the key from the key file |
| L1 | model | yes | the model service lists the model it serves |
| L2 | model | yes | the model writes a short answer |
| L8 | model | no | the model counts the tokens of an answer |
| L3 | model | yes | the model streams an answer to its end, its closing line (`data: [DONE]`) included |
| L4 | model | yes | the model keeps to a JSON schema while it writes |
| L5 | model | yes | the model calls a tool with valid arguments, with and without streaming |
| L6 | model | no | the model takes the thinking switch |
| L7 | model | no | the model reads the priority of a request and refuses a wrong one |
| L12 | model | no | the model service reports every figure `nsf resources` reads |
| M4 | embed, rerank | yes | each memory model answers its health check |
| M3 | embed, rerank | yes | each memory model lists the model it serves |
| M1 | embed | yes | the embedding model gives one vector per text |
| M2 | rerank | yes | the reranker scores a relevant text above an unrelated one |
| M5 | rerank | no | the reranker's scores clear the thresholds memory uses |
| V2 | asr | yes | speech recognition answers its health check and lists its model |
| V1 | asr | yes | speech recognition transcribes a short recording, sent exactly as the voice client sends it |
| V4 | tts | yes | speech synthesis says it is ready (`/health` 200, status `ready`) and lists every voice |
| V3 | tts | yes | speech synthesis speaks a sentence as WAV audio (one channel, 24000 Hz, 16 bit) |
| V5 | tts | yes | speech synthesis reads the pronunciation marks instead of speaking them |
| Q3 | search | yes | the search engine answers its health check |
| Q2 | search | yes | the search engine lists its engines |
| Q4 | search | no | the search engine is the pinned version with the honest user agent |
| Q1 | search | yes | the search engine answers a search (reaches the internet) |
| X1 | all six | yes | the service listens on this computer only |
| X2 | all but search | yes | the service answers nothing without the key |
| X4 | model, embed, rerank, asr | no | the service reports the figures the idle policy reads |
| X5 | all but search | yes | the service serves the catalog's model, from the catalog's files |
| X6 | model | yes | the model reads the product's conversations as the reference machine does |
| X3 | model | no | the model stops a request whose client went away |
| L10 | model | no | the model answers the next request after a client went away |

The rows run in this order. A row that needs another (for example L1 needs L9, the key) is not run when the
needed row did not pass: its detail is "needs L9", and the plain output says what L9 checks. X3 and L10 cut a
stream on purpose, so they run last. X3 passes only after it has seen the test request counted as running and
then seen the count come back down; a service that never counts it is "cannot check".

Each row names, in `uses`, the client code whose expectation it checks, and asks what that code needs: no less,
and no more, except where the row's `differs` says so. A test fails when one of those names no longer exists. The
rows that ask more than the client, on purpose:

| Row | Stricter than the client in this |
|---|---|
| L3 | the stream must end with its closing line (`data: [DONE]`); the client does without it |
| M1 | a vector of only zeros fails; the client takes it, but such a vector matches no text |
| M2 | each score must lie between 0 and 1, the scale memory's thresholds are set in |
| V4 | every voice the product offers must be listed; the client only needs `/v1/voices` to answer |
| Q1 | the reply must hold a list of results and a list of unresponsive engines; the client reads both but does without them |

## The six statuses

| Status | Meaning |
|---|---|
| `pass` | the service did what the row asks |
| `fail` | the service answered, and the answer is not what the client needs |
| `not_run` | the row did not run: the service is not running or still loading, a needed row did not pass, or the time budget ran out |
| `skipped` | the row was left out on purpose: Q1 with `--offline` |
| `cannot_check` | the row cannot be checked from here, read-only: for example no X5 hash, no X6 reference, no listener table, an endpoint on another computer, or a key file other accounts can read |
| `not_applicable` | the row does not apply to this endpoint, with the reason (for example, speech synthesis has no `/metrics`) |

## Exit codes

| Code | Meaning |
|---|---|
| 0 | every required check passed |
| 3 | at least one required check failed |
| 4 | nothing required failed, but a required check did not run or could not be checked |
| 2 | a usage error: an unknown service, nothing to check, a wrong option, or an `--out` file that exists or cannot be written |
| 130 | stopped with Ctrl-C; nothing was written |

## Time limits

Each row has a deadline: 30 s, or 60 s for a row whose answer the model writes (X3 gets 20 s more for its two
waits). Every request of the row must be done by then. Each connection must open within 2 s. Before every read of
the socket (the status line, each header, each chunk size, the body), the read is given only the time left until
the deadline, so a service that sends one byte at a time cannot hold a row past it. The whole run has a budget of
300 s: no row runs past it, and the rows left are `not_run`. No request is sent twice. A reply over 8 MiB fails its
row.

## X5: which weights the service loaded

X5 has two halves. The name half asks `/v1/models` and needs exactly the catalog's served name (speech synthesis has
no `/v1/models`, so only the hash half applies there). The hash half reads the `X-NSF-Loaded-Sha256` header of the
`/health` reply and compares it with the catalog digest of the entry:

```
catalog_digest(entry) = sha256 of the lines "<path> <size> <sha256>\n" of the entry's files, sorted by path
```

This header is a proposal: no launcher sends it today. Until one does, X5's hash half is `cannot_check` and a probe
of a correct service ends with exit 4, not 0. Whether the reference machine's launchers should send it is the
owner's decision.

On a Mac, memory by meaning sends it (MS-20), and there it means **checked at start**, not "hashed what was loaded":
the launcher (`deploy/macos/memory/launch.py`) checks every file's size and sha256 against the catalog before the
server starts, refuses a file that does not match, and passes the catalog digest of the files it checked to the
server, which sends it. Nothing hashes what the server holds in memory afterwards.

## X6: how the model reads the product's conversations

`src/neuroscifi/stack/contract/conversations.json` holds 40 requests the product really sends to the model: 20 with
tools, 10 with a JSON schema, 10 plain. `scripts/contract_conversations.py` makes them by running the product's own
callers against a capture server, so they follow the product's prompts. A test fails when the shipped file and the
generator's output differ; then run

```
python scripts/contract_conversations.py --write
```

and record a new reference.

X6 posts each conversation to the model's `/tokenize` and compares the sha256 of the token ids with the reference
recorded on the reference machine. The reference lives at `src/neuroscifi/stack/contract/reference/<served model
id>.json`:

```json
{"format": "nsf-contract-reference/1",
 "source": {"machine": "...", "date": "...", "commit": "...", "command": "..."},
 "model": "<served model id>",
 "conversations": {"<id>": {"count": 0, "ids_sha256": "...", "conversation_sha256": "..."}}}
```

No reference is shipped yet, so X6 is `cannot_check` ("no reference is recorded for this model"). To record one
(MS-00a), run `nsf services probe model --offline --out report.json` on the reference machine. The report's
`tokenize` is a list with one item per conversation: its id (`conversation`), the token count, `ids_sha256`,
`conversation_sha256` and `blocks`. The reference needs a dict keyed by the conversation id instead;
`render.reference(report["tokenize"], model, source)` converts the list into the whole reference document.

A conversation whose `conversation_sha256` differs from the reference's is `cannot_check` ("the conversation changed
since the reference was recorded").

To explain a difference, not only see it: `blocks` holds a short digest (16 hex digits) of each run of 64 token ids, for at most 2048 runs; when a
conversation has more, `blocks_total` gives how many there were.
When the reference holds `blocks` too and the ids differ, the item also gets `first_difference`: the position of the
first run of 64 that differs and this service's 64 ids there. Tokenizing the same shipped conversation on the
reference machine gives its ids for the same positions. The ids are numbers for the fixed text shipped in the
package: they hold no secret and nothing of the owner's. The rendered text is not stored (some conversations are
tens of kilobytes), only what reproduces it.

## The JSON report

`--json` and `--out` give one object with these keys: `format` (`nsf-services-probe/1`), `rows_version`,
`neuroscifi`, `date`, `platform` (`system` and `machine` only), `offline`, `services` (per service: `service`,
`state`, `endpoints`, `results`), `tokenize` (see X6), `summary` (a count per status), `required_not_passed`,
`limitations` and `exit`. Each result has `row`, `endpoint`, `status`, `required`, `detail`, `shape` and `ms`. `shape` shows the
structure of a reply (key names and value types), never its values.

## From code

`probe(names, ...)` in `neuroscifi.stack.contract` takes, besides the names: `offline`, `endpoints` ({endpoint:
(IP address, port)}), `listeners`, `limits`, `reference`, `expected` ({endpoint: catalog key}), `only` (row ids, with
the rows they need) and `keys` ({service: the key's text as a `str`, or a key file as a `pathlib.Path`}). A `str`
that looks like a path (it holds `/` or starts with `~`) is refused, so a path is never sent as a key. A key file
given there is read by the product's own rule for that service: for the model and the memory models it is refused
when every account can read it; for voice, when its group or other accounts have any access to it. The owner of a
key file given this way is one of the accounts the owner check trusts to hold the port, as for the product's own
key files. A given key is never printed, and is sent only after the same owner check.

## How it is tested

The probe runs in the tests only against stub servers on 127.0.0.1 (`tests/contract_stubs.py`), never against the
deployment's own ports. The stubs answer every row correctly. For each row one change makes exactly that row fail,
and where a row checks two things, a second change breaks the other one the same way. The stub replies are in `tests/data/contract/replies.json`; each says where it comes from:

- `documentation`: written from the service's documented reply shape, not fetched (`fetched: false`);
- `code`: the reply of the service code in `deploy/` (memory and speech synthesis);
- `recording`: recorded from a running service, with machine, date, commit and command.

When the probe runs on the reference machine (MS-00a), recordings replace the documentation replies.

The same probe checks the generic front of the Mac services (`deploy/macos/front.py`), which supplies X1, X2, X4
and the model list for a native server that lacks them: see [MACOS_FRONT_AND_SANDBOXES.md](MACOS_FRONT_AND_SANDBOXES.md).

On a Mac, speech recognition (MS-21) is checked against the rows of its own endpoint alone (V1, V2, X1, X2, X4, X5; `nsf services probe voice` asks for speech synthesis too, and says it is not running). Its X5 compares the digest with the catalog entry `whisper-large-v3-turbo-ggml` (whisper.cpp's file), which names the model it serves as `whisper-large-v3-turbo` (the entry's `served`), so V2 and X5 read the same name as on the Spark. It means checked at start, as for memory by meaning ([how it runs](MACOS_ASR.md)).
