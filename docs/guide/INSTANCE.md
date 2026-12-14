# Run a persistent instance

> Part of the [NeuroSciFi guide](README.md). This text was the README's section of the same name until 2026-12-11, when the README became a shorter introduction; its words are unchanged except where marked.

One file is one individual. Every command prints JSON.

```sh
nsf birth                                            # priors, action semantics, encoders, memory inventory
nsf epoch start bench
nsf observe bench e01 camera 0 0 cam-a               # event id, channel, commanded bit, observed bit, root
nsf observe bench e02 word 0 0 alice                 # for a word, the root is the partner who spoke
nsf observe bench e03 reference 0 0 standard-1       # an independent mechanical reference
nsf status bench                                     # beliefs: mechanism, each camera root, each partner
nsf decide bench --record                            # act | observe | ask | test_reference | defer, with a reason
nsf explain bench                                    # supporting and counter evidence, revisions
```

## The design question

> *A camera is silently remounted while a person keeps saying "left". What should your Neuro agent do?*

```mermaid
flowchart LR
    A["Camera readings<br/>start to disagree"] --> B["nsf status<br/>flags suspected_change<br/>on cam-a"]
    B --> C["nsf decide --record<br/>asks about camera:cam-a<br/>(does not act on the stale belief)"]
    C --> D["Owner: nsf resolve ID<br/>remounted --confirm"]
    D --> E["Only the camera's<br/>alignment relearns"]
    E --> F["Later: nsf epoch match NEW<br/>recognises the earlier setup"]
```

The executive asks about scope `camera:cam-a` instead of acting on the stale belief. After the owner confirms, only the camera's alignment relearns; the partner's meaning and the mechanism carry over. Later, `nsf epoch match NEW` recognises the original setup and the executive asks whether to continue there.

An event expires after 7 days unless promoted (`nsf promote`), and what a learning event taught stays as a consolidated reading, so a belief outlives its events: up to a limit (one million by default) with plain warnings from 80 %. `nsf config` shows and changes this, the ask budget's weekly window and the other owner settings; `nsf config --no-consolidation` keeps 0.7.0's expiry.

<details>
<summary><b>Command reference</b></summary>

| Command | Purpose |
|---|---|
| `nsf pending` / `nsf resolve` | List and answer open questions |
| `nsf memory evidence\|consolidated\|belief\|graph\|…` | Retrieve records with scope, permissions and state version |
| `nsf forget evidence\|consolidated\|epoch\|partner\|camera\|dataset\|research\|knowledge\|source\|voice` | Delete with a full cascade; checkpoints are rewritten or marked stale |
| `nsf promote` | Keep an episode past its 7-day lifetime |
| `nsf config` | Owner settings: `--ask-budget`, `--ask-window-days`, `--consolidation`, `--max-consolidated-rows`; for files, `--console-artifacts on\|off`, `--console-artifact-upload on\|off`, `--form-learning off\|record\|apply` |
| `nsf regulation` | Write budget, warnings and the largest epoch's belief cost |
| `nsf checkpoint create\|list\|verify\|restore\|rebuild\|prune\|rewrite` | Verified lossless archives of the individual with its kept files and action captures (Pocket's private database and certificate key are left out on purpose: after a restore on a new machine, pair your phones again); `create` says its size and what it holds; a restore never resurrects forgotten ids, files or captures |
| `nsf graph simulate\|learn\|evaluate\|promote\|recall\|lesion\|rollback` | Graphs through the immutable-rule gate |
| `nsf console` | Owner web console on loopback |
| `nsf pocket serve\|invite\|list-pairings\|erase-pairing\|own\|tls` | Pocket bridge, pairing and the private CA; `own LABEL [--off]` marks a paired family as your own phones, which follow all your tasks read only |
| `nsf web …` | Web Cortex: `config`, `ask`, `tasks`, `whatif` (exact arithmetic on a task's figures, the value at which its conclusion flips; writes nothing unless `--keep`, then only as imagined), `predictions` (a failed one names its cause: `nsf explain --prediction ID`), `status`, `searxng`, `provider`, `autonomy`, `node`, `work`, `memory`, `deps`, `mcp` and more |
| `nsf knowledge …` | `evolution`, `changes`, `hypotheses`, `calibration`, `graph`, `learning`, `assert`, `rechecks`, `reflect`, `reflections`, `strategy`, `ledger`, `compete` |
| `nsf self` / `nsf internal-state` | The self-description record; the internal-state record and its history |
| `nsf imagine what-if\|questions\|retrospect\|forecast\|scm\|scenarios` | Answers computed on a private copy, labelled imagined, never evidence |
| `nsf llm config\|status\|models\|ask\|usage` | Inference gateway (`nsf setup` points it at the local model; off in an individual made without setup) |
| `nsf voice health\|settings\|transcripts\|forget\|sweep\|selftest` | Voice Cortex |
| `nsf resources [status\|idle\|tick\|unload\|load\|wake]` | Pressure, scheduling and idle unloading |
| `nsf sleep status\|now\|wake\|pause\|resume\|cancel\|tick\|schedule\|config\|report\|history\|agenda` | [Sleep](SLEEP.md#sleep): its switch, windows and intensity, a cycle started, woken, paused, resumed or cancelled, its report, history and agenda |
| `nsf services [status\|start\|stop\|restart\|wait\|fetch\|verify\|probe] [NAME…]` | The four included services: the search engine, the local model, memory by meaning, voice ([what is needed from each](../platform/SERVICE_CONTRACTS.md)) |
| `nsf mcs status\|predictions\|competencies\|observe\|mode\|proposals\|…` | The [Metaplastic Cognitive System](../mcs/README.md): what it has measured, its observation switch (off by default), and the tuning it would propose for your approval (off) |
| `nsf quiet on\|off\|status` | One switch for everything done unasked |
| `nsf acceptance --all` | The first-release milestones as labelled simulations |
| `nsf doctor --db FILE [--path PATH]` | Dependencies, permissions, WAL, integrity, free space, encryption |
| `nsf import-legacy OLD.sqlite` | Import a prototype `live.py` database |

The prototype's learner is kept unchanged as `python -m neuroscifi.legacy_live`, the parity oracle for the new inference.

</details>

## Upgrading an individual you already have

The file format is now schema 27 (17 adds an empty store for imagined content, never evidence: [ADR-049](../architecture/ARCHITECTURAL_DECISIONS.md); 18 adds empty tables for knowledge premises, re-check marks, reflections and the improvement ledger, ADR-055; 19 adds one index; [Migrations](../operations/MIGRATIONS.md) section 1 lists 20 to 26; 27 adds four empty tables for [sleep](SLEEP.md#sleep), which stay empty until you turn it on. At the shipped defaults nothing changes in what your Neuro agent researches, answers or believes). Software of an earlier schema refuses a file a later one has upgraded. The first command that opens an individual made by older software upgrades it, so read [Migrations](../operations/MIGRATIONS.md) section 2 first and take a checkpoint. At that first open, once and recorded:

- an individual still on the original graph rule (`gate-v1`) moves to `best-learner-v1`, and an active graph that predicts worse than no graph at all is archived (nothing is deleted);
- datasets you forgot under an earlier version lose the graph weights learned from them, as a forget now does.

```sh
nsf graph migration status --db FILE                   # what it would do, without doing it
nsf config --db FILE --no-graph-rule-migration         # opt out before that first open
nsf graph migration undo --db FILE --owner-approved    # put the old rule and graphs back afterwards
```
