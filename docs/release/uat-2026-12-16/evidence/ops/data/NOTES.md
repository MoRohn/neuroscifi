# ops/data: F4 (checkpoint, loss, restore), data robustness, F6 mechanics

Subject S-main (worktree ba24db97 + UAT docs, app commit reported fc87ff52). Stand-in services at BASE 27600 (kind S for anything
the model touches; checkpoint/restore/forget paths are D). Individual `data1` under /tmp/claude-1000/uat/ops/i/data1 made by
`mk.sh` (HOWTO recipe; `--port 27612` added to the console argv in setup.json, kept 0600). Helpers: `ctl.sh` (start/stop by
PID found through the process's HOME, api()), `snap.py` (per-table row count + sha256 of the sorted rows), `cmp.py`.

## 1. Build-up, checkpoint, forgets, restore

Built (raw/s_build2.json): 5 remarks (dialogue_turns), 4 research tasks (stand-in, completed), 3 owner-asserted knowledge
items (`nsf knowledge assert`; research by the stand-in produced held candidates only, no knowledge), 2 epochs with 29
evidence rows and 3 belief revisions (`nsf epoch start`, `nsf observe`).

- Pre-checkpoint forget: one turn ("quartzbanana") via console `POST /api/talk {"forget": TURN}`.
- Checkpoint 1 by CLI (`nsf checkpoint create --policy cold`), checkpoint 2 by console (`POST /api/checkpoints {}`): both
  valid, 140 KB (raw/cp_create.txt). Snapshot at checkpoint: raw/s_cp.json.
- Post-checkpoint forgets (raw/forget_after.txt): knowledge 3 ("forgetmeLATER", CLI) and research task "forgetmeQUEST"
  (CLI) -> both archives REWRITTEN in place (good); turn "plumtangerine" (console /api/talk) and epoch ep2 (CLI) -> archives
  left `stale`; the epoch forget's output said nothing about it because the archives were already stale (cli_memory.py:36-38
  calls after_forget only when this forget newly staled something).
- Unpacked stale archives still hold "plumtangerine" and ep2's evidence (expected for stale archives).
- Live home after forgets: no forgotten marker anywhere under the individual's folder (grep -rl, WAL, sidecars, logs) (D4 ok
  for the live side).

R1 CLI restore with a healthy live DB (services stopped): `nsf checkpoint restore 2 restored.sqlite` 0.65 s, raw/r1.json.
Core tables (belief_revisions, web_knowledge, web_tasks, evidence, dialogue_turns, dialogue_forgotten, tombstones,
web_forgotten, epochs, evidence_consolidated, web_sources, web_claims, integrity) IDENTICAL to the live state after the
forgets (raw/s_r1.json vs raw/s_live_after_forget.json). All four forgotten markers absent. Only ids remain as payload-free
tombstones (`e2o1` in tombstones, by design). Minor: the restore result's `settings_carried` key holds the epoch-replay
result (deleted/epochs/derived_deleted) instead of settings.

## 1a. Damaged DB (damage.sh; raw/dmg_*.txt)

| damage | nsf doctor | nsf start | console |
|---|---|---|---|
| truncate to 1 MB | fail: "database disk image is malformed" | console Python traceback, worker "database error", Pocket usage text, then "NeuroSciFi is running." then "the research worker stopped (exit 2)" | down |
| 4 KiB XOR at 1.2 MB | doctor itself crashes: UnicodeDecodeError traceback (doctor.py:272) | every child: UnicodeDecodeError traceback (store.py:291) + "NeuroSciFi is running." | down |
| header bytes 16-19 | fail: "file is not a database" | same pattern | down |
| 1.5 KiB XOR in page 2 | quick_check ok (hit unused space) | starts, works | 200 (inconclusive damage) |
| DB + WAL + SHM deleted | "no instance file" | "No instance at ...; create one with `nsf init --db ...`" + "NeuroSciFi is running." | down |
| DB zero length | "no such table: meta" | "Instance metadata 'birth' is missing; run `nsf init` first" + "is running" | down |

No message anywhere mentions the checkpoints that exist beside the file (individual.checkpoints/) or `nsf archive unpack`.

## 1b. Recovery from damage / loss (recover.sh; raw/rec_truncate.txt, raw/rec_deldb.txt)

`nsf checkpoint list` and `nsf checkpoint restore 2 DEST` both fail (they read the registry from the damaged/missing live
DB). The documented fallback (RUNBOOK §5 "restore from outside") `nsf archive unpack ARCHIVE DEST` works (prints nothing),
BUT: the restored copy brings back the forgotten conversation turn ("plumtangerine": 1 hit) and the forgotten epoch ep2
(evidence 24 -> 29, belief_revisions 2 -> 3, dialogue_turns 3 -> 4 vs the state after the forgets). Knowledge and research
forgets stay forgotten (their archives were rewritten at forget time).

Why the archive still held them: a dialogue forget (`nsf talk --forget`, console POST /api/talk forget) marks archives stale
but never rewrites them and tells the owner nothing (t_stale2.txt: `nsf talk --forget` -> "Talking: on..." and the archive
turns `stale`; `nsf checkpoint rewrite` afterwards DOES rewrite it to valid, so the rewrite supports it). An epoch forget
says "rebuild them with `nsf checkpoint rebuild`" (t_stale.txt) but under `nsf start` nothing ever rebuilds: the nightly
`neuroscifi-checkpoint.timer` exists only for the systemd deployment (background.py:227); start_cli.py's _Ticks run web,
idle and sleep passes only (start_cli.py:263-271). `nsf start` also never creates a checkpoint at all.

## 2. New machine (newmachine.sh; raw/newmachine.txt)

Fresh HOME `data2`, `nsf setup` as a new owner would, then only the checkpoint archive (.nsfa) carried over.
`nsf checkpoint restore` takes only an id from the live registry ("argument id: invalid int value" for a path), so the one
way is `nsf archive unpack ARCHIVE individual.sqlite` over the fresh file (documented only in RUNBOOK §5 for the systemd
deployment and in guide/ARCHIVES.md as a format tool; no desktop guide says what to keep or how to restore on a new machine).
Result: starts, console 200, tasks/knowledge/remarks work, a new checkpoint can be made; core tables equal the ARCHIVE, so
the post-checkpoint forgotten turn and epoch come back (as in 1b). Settings travel with the archive (web/memory/voice URLs
of the old machine). The restored registry lists the old machine's checkpoint as `valid` at a path that does not exist on
this machine (`list` never checks the file; only verify/restore mark `missing`, checkpoints.py:268).

## 3. Disk full (diskfull.sh, `unshare -rm` + tmpfs size=70m works here; raw/diskfull.txt)

1 MiB free: observe and checkpoint create refuse with the 64 MiB reserve ("1015808 free bytes is below the 67108864-byte
reserve"; numbers, not words); `nsf talk` still writes (dialogue turns bypass the reserve); forget works (by design).
0 bytes free: every write says "database error: disk I/O error" (not "the disk is full"); `nsf talk` dies with a Python
traceback. After space returns: integrity ok, writes resume, nothing lost that had been accepted. DB INTACT.

## 4. Read-only data folder (readonly.sh; raw/readonly.txt)

`nsf doctor` misreports: "individual.webcache.sqlite is corrupt (attempt to write a readonly database); it is disposable..."
and does not say the folder/file is not writable. `nsf start`: console PermissionError traceback (url tmp file), worker
"attempt to write a readonly database", then "NeuroSciFi is running." then "the owner console ... stopped (exit 1)". Reads
(`nsf memory evidence`) also fail ("attempt to write a readonly database"). No damage after chmod u+w.

## 1c. WAL deleted after a hard kill (walcrash.sh; raw/walcrash.txt)

3 remarks, kill -9 of every process, WAL 745 KB holds them; WAL+SHM deleted: integrity ok, the 3 turns are silently gone
(6 -> 3); next start says nothing. SQLite semantics; relevant only to owners who copy `individual.sqlite` alone as a backup
(no doc tells the desktop owner to copy the -wal or use a checkpoint instead). Observation, not a finding.

## 5-6. Clock and older build: see clock_spub/NOTES.md. ## 7 and F6 mechanics: see f6_huge/NOTES.md.
