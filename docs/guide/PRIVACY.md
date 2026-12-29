# Privacy, security and trust

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

| Principle | How it holds |
|---|---|
| **Loopback by default** | The console listens on 127.0.0.1 with a session token made at each start, and Host and Origin checks. SearXNG (8888), vLLM (8811), ASR (18431), TTS (18432) and the memory server (18441, 18442) are published on 127.0.0.1 only; the run scripts refuse any other bind. Containers run read-only, without capabilities, from digest-pinned images; keys are generated outside git (0600). The run scripts send a key only to their own container's port; the services do not yet check who holds the answer model's port while it is stopped ([open item](../acceleration/ENGINEERING_PLAN.md)). |
| **On by the owner's recorded choice, off in one command** | `nsf setup` turns on web access, Pocket research, autonomy, Sleep for new individuals, upload of files from the console and remembering which results you keep, each recorded with who and when. Each turns off in one command (`nsf web config --disable`, `nsf web config --no-pocket-research`, `nsf web autonomy disable`, `nsf sleep config --off`, `nsf config --console-artifact-upload off`, `nsf config --form-learning off`; `nsf setup --no-autonomy` and `--without files` leave them off from the start), and a later `nsf setup` keeps off what you turned off. Push, JavaScript rendering, remote inference, idle unloading, audio retention and [sleep](SLEEP.md#sleep) stay off unless you ask (`--push`, `--idle`; sleep: the console switch or `nsf sleep config --on`, recorded with who and when). An individual made without `nsf setup` starts with all of them off. News rendering for a person's news question is on with web access (`--no-news-render`). |
| **Paired devices are checked both ways** | HTTPS from a private CA limited to its names; each device pins your machine's key and refuses any reply without a valid signature; a node signs its requests with a key the owner enrolled. |
| **Consent before capture** | The microphone needs recorded consent per device, a visible indicator and the single capture lease; the server refuses audio otherwise. |
| **No raw audio by default** | Audio stays in memory per utterance (at most 30 s); retention is an owner setting with a 1–168 h TTL. |
| **Evidence over generation** | Model text never changes a claim's state or becomes knowledge; web text never edits a belief, graph or weight. Sensitive voice commands need a same-session confirmation within 60 s. |
| **Forgetting with tombstones** | `nsf forget`, `nsf web forget` and `nsf voice forget` cascade and leave payload-free tombstones; a restore replays them, so forgotten records do not come back. |

While [Rest](REST.md) is on it keeps the timing of your breaks on your machine, rounded to five minutes, and the exact
time you last used each way of reaching your Neuro agent. That timing holds no words of a request. `nsf rest timing
show` shows the breaks, `off` stops new ones (the exact last times are still kept while Rest is on), and `forget`
deletes both.

*(Added 2026-12-29.)* Rest looks things up on the web only if research your Neuro agent starts by itself is on too. It
does so after a procedure it tried did not work, or when it could draw none from your requests. It sends only fixed,
general words from a built-in list, never yours, a file's name or a project's: at most 2 look-ups in 24 hours, with up to
3 searches each. [Sleep](SLEEP.md) can do the same kind of look-up when both are on, within that same limit and the
night's own limit for trying things out. That night limit is 0 unless you changed it; if you allow more, your Neuro agent may raise it up to your cap,
and each of these look-ups during Sleep then takes one from it. One look-up may send up to 3 searches, still within the
shared 2 look-ups in 24 hours. At 0 Sleep does none of these look-ups.

## What leaves the host

| What | To whom | When |
|---|---|---|
| Search queries, after the privacy screen and local-context stripping | SearXNG's upstream engines, Brave with a key, the structured APIs | Web access on |
| Fixed, general words for a procedure that did not work or could not be drawn, never yours (at most 2 look-ups in 24 hours, up to 3 searches each) | The same search services | Rest and research on its own both on |
| Page fetches with an honest User-Agent, robots.txt respected | The sites read | Web access on |
| An action's operations | The one site, service or network a grant of yours allows | An action task in that place, web access on or off |
| A news page's own sub-requests, rendered in the Chromium sandbox | That news site and the hosts it loads | A person's news question, one page per task |
| An **empty** push (the service learns the device's push address, your machine's public IP and VAPID key, and the time) | The device browser's push service only, over pinned HTTPS | Push turned on |
| Model prompts, privacy-screened; private memory needs a second authorisation | A model endpoint off this host | Only with `nsf llm config --remote-allowed` (https) |

Pocket traffic stays between the host and your devices. The individual, audio, transcripts, keys and model weights stay on the host.
