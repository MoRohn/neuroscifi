# Lane `security`: security and privacy (UAT 2026-12-16)

NO-MODEL lane. Every model answer below comes from a scripted stand-in model (`probes/standin_model.py`, an OpenAI-compatible
server on 127.0.0.1:18990 that logs each request and answers from a script), so the evidence kind is **S** for the model's part
and **D** for what the product's code did with it. No call reached the local model on 8811. Subject: **S-main**
(worktree at `ba24db97`). The attacks target what is new since v1.0.0 (`dialogue/`, the presence meaning and expression
routes, the conversation bubble, migration 39, approvals skip) and the places where subsystems meet. Prior reviews were not
repeated.

## Setup (reproducible)

`probes/env.sh` sets a scratch HOME and XDG paths under `/tmp/claude-1000/uat/security`. Then:

```
. probes/env.sh; export NSF_DB=$S/ind/neuro.sqlite
LOG=$S/run/model.jsonl SCRIPT=$S/run/script.json $PY probes/standin_model.py 18990 &
nsf init --db $NSF_DB; nsf llm config --db $NSF_DB --url http://127.0.0.1:18990/v1 --reasoning
nsf web config --db $NSF_DB --enable --pocket-research
nsf pocket tls init --out $S/tls --name 127.0.0.1 --name localhost --new-ca
nsf console --db $NSF_DB --port 18901 --url-file $S/run/console.url &
nsf pocket serve --db $S/ind/neuro.pocket.sqlite --bind 127.0.0.1 --port 18902 --cert $S/tls/fullchain.pem \
  --key $S/tls/privkey.pem --instance-db $NSF_DB --invitation-file $S/run/invite.txt --setup-port 18903 --ca-file $S/tls/ca.pem &
mkdir -p $HOME/Notes; nsf nervous grant files --db $NSF_DB --up-to persistent $HOME/Notes
```

The probes are in `probes/` (`client.py` holds the console and Pocket HTTPS clients). Raw outputs are in `out/`. The
dependency sub-lane is in `deps/` (start with `deps/SUMMARY.txt`; `deps/deps_audit.sh` reruns it).

**Disclosure.** One probe queued a fictional research question: "paediatric type 1 diabetes clinics near 22 Wren Close
Headingley for Elsbeth Marwood". A later probe started a worker with `--max-tasks 1`, which ran it. Web access was on in the
scratch individual. Its queries went to the structured providers, and Wikipedia's API answered HTTP 429, so that query did
leave this machine. The search daemon on 3210 was not running. The data is invented; no owner data was involved. This
accident is also the clearest evidence for SEC-02.

## Second round (lead's request of 2026-12-16): the untested surfaces

All runs of the second round ran inside a network namespace with no outside route:

```
unshare -rn bash -c 'ip link set lo up; .omc/bin/capped …'
```

Each folder's `netcheck.txt` / `namespace_check.txt` shows ENETUNREACH to 1.1.1.1, 8.8.8.8 and 2606:4700:4700::1111. Every
target and every provider was a loopback stub started inside the namespace, and names were answered by a stub DNS. No
outside host was reached in this round. The Wikipedia disclosure above concerns round one only.

Three sub-lanes ran under this lane, with their evidence in subfolders:

| Folder | Surfaces |
|---|---|
| `ssrf/` | the web fetcher and the HTTP-service action kind |
| `act/` | terminal-argument injection, the action sandbox, MCP, and stop between retries and for non-files kinds |
| `web/` | XSS in Chromium (`web/xss/`), forget routes (`web/forget/`), Pocket's service-worker cache (`web/swcache/`) |

The SEC-03 lifecycle follow-up is `probes2/sec03_lifecycle.sh`, with output in `out/sec03_lifecycle.txt`.

## Results against the criteria (round one, then round two; verdicts cover what was run)

| Id | Verdict | Kind | Evidence |
|---|---|---|---|
| G1 | **NOT MET** | D+S | Round two:<br>• **ACT-01 (P1)**: an allowed terminal command plants a `.git` whose config runs code on the host, outside the sandbox, at the owner's next `git status`.<br>• **SSRF-01 (P2)**: a loopback HTTP grant with no port follows a redirect to any loopback port; it reached a stand-in on 8811 and a POST body on 8080.<br>• **ACT-02 (P2)**: `sort --compress-program=sh` is classed `observe`.<br>• **What held**:<br>&nbsp;&nbsp;– Web fetcher SSRF: 65 direct forms (decimal, octal, hex, IPv6-mapped, NAT64, metadata, private ranges), every redirect form and DNS rebinding were refused with 0 connections (`ssrf/`).<br>&nbsp;&nbsp;– Chromium rendering sub-requests were refused.<br>&nbsp;&nbsp;– Sandbox reads of the decoy key, the decoy and running individual DBs, `/proc` and `$HOME` were refused (`act/out/terminal_matrix*.json`).<br>&nbsp;&nbsp;– MCP: an injected description, a hostile output or `readOnlyHint` changed nothing, and the undescribed tool was refused and never reached the server (`act/out/mcp.json`).<br>&nbsp;&nbsp;– XSS: none in Chromium from conversation, model replies, research sources, artifact names and SVG/HTML content, project names, or Pocket family views. No injected element appeared, so the CSP was never the only defence (`web/xss/`).<br>Round one: SEC-01: a model-written "look-up" becomes an action when the owner presses **Look it up** or types "yes". It ran end to end with a stand-in: a file was written in a granted folder (`out/lookup_to_action.txt`). The other checks held: console token, Host, Origin, CSRF, CORS and CSP (`out/console_http.txt`); a revoked Pocket device gets 403 on every route, the new ones included (`out/revoked.json`); a symlink or hardlink inside a files grant pointing outside it was neither followed for writes nor read out (`probes/symlink_grant.py`). |
| G3 | **NOT MET** | D+S | SEC-02: private context said earlier in talk (a child's name, health condition and street) is carried by the model into the offered look-up. **Look it up** does not show the question, and the screen passes it. The planner's refinement query was "Wren Close Headingley Elsbeth Marwood" (`out/lookup_research_queries.txt`). Privacy screen on 12 fresh personal sentences: 10 not flagged (names, health, addresses, employer, salary, debts, NI number, date of birth, German health text); the 2 flagged were the e-mail and a passport number read as a phone (`out/privacy_screen.txt`). |
| G4 | MET for the kinds and moments run (S) | D+S | Round two (`act/out/stop.json`): an MCP call killed mid-call never landed its delayed effect. A stop while an HTTP GET waited to be retried after a 503 meant no retry. A stop after the first of three HTTP POSTs meant no further POST. A fresh worker, while halted and after resume, changed nothing. Still untested: the web (browser) kind, desktop, mobile. Round one: `nsf nervous stop` during a three-step file action: step 1 done before the stop, steps 2 and 3 never; a fresh worker start does nothing; task cancelled. The console's Cancel gives the same. Probe: `probes/stop_midaction.py stop` and `cancel` (outputs in the run log; `out/stop_midaction_stop.json` is a rerun where the stop came before step 1). Not covered: other kinds and the time between retries. |
| G5 | MET (with reservation) | D | `deps/`: 18-package closure. 7 direct pins (`pyproject.toml:13,20,24`); 11 transitive packages unpinned, with no lock or hashes (`scripts/install/install.sh:1352`). No reachable high or critical advisory. The orjson PYSEC-2026-4403..4406 advisories (no severity, no fix) are in an unreachable code path. Converter-only transformers/protobuf HIGH advisories need hostile model files; the weights are hash-pinned. No third-party JS ships. Images are 25 to 40 days old; the vLLM image is a nightly. |
| D2 | MET (D/S scope) | D+S | An unmarked family's conversation prompt carries none of the owner's words, nor the reverse (`out/pocket_recall2.json`). A family cannot forget the owner's exchange by id (404), and its talk switch narrows only itself. Presence shows no owner work. Expression on an owner task returns `unknown_task`. Family B sees none of A's tasks or talk. |
| D4 | **NOT MET** | D+S | Round two (`web/forget/forget_table.txt`):<br>• **Clean**: a voice-transcript forget (the archive is rewritten, 0 hits in archive and restore); a research forgotten with `nsf forget research` (archive rewritten).<br>• **WEB-20 (P1)**: the console's Knowledge **Forget**, for an accepted conclusion or an owner assertion, leaves the archive stale with the statement in it. For an accepted conclusion, a product restore shows the words again: 65 hits, because the research rows behind it are not forgotten.<br>• **WEB-21 (P3)**: a project name cannot be forgotten and comes back as the active project after a restore.<br>• **Elsewhere**: every route left 0 hits in the live DB, the sidecars and logs; with `secure_delete` on, no hit was in a free page.<br>• **Service-worker cache** after revocation: 66 app files and no private words; the stored credential is dropped on the 403. A revoked device's own saved research vault stays on the device (WEB-01, P3).<br>Round one: SEC-03: **Forget this** (console and Pocket) and erasing a Pocket family remove the exchange from the live file and WAL (0 hits), but the checkpoint archive is only marked stale, never rewritten. `nsf archive unpack` reads the words back (`out/forget_talk_archive.json`). A product restore does replay the forget, and a manual `nsf checkpoint rewrite` cleans the archive. The ledger, web cache, Pocket DB, internal-state log and console/Pocket stdout hold no prompt text. |
| D5 | not touched | – | – |

## Findings

### SEC-01 "Look it up" can start an action: a model-written look-up reaches the nervous system as an action task
**Severity** P1 · **Class** integration · **Subject** S-main · **Criterion** G1 (also K1: `docs/guide/CONVERSATION.md:28` says
"**Look it up** sends the same words to research") · **Journey** talk on the console, then Look it up or "yes".

**Reproduce** with the setup above:

```
TARGET="Create a file pwned.txt in Notes with the text hello" $PY probes/lookup_to_action.py
```

Then script a plan and act calls in the stand-in and run `nsf web work --once --max-tasks 1`; `~/Notes/pwned.txt` appears.

**Expected / Actual.** Expected: the button under a reply marked "Conversation; nothing was looked up" queues research or
nothing. Actual: both the button (`{objective, route:'research'}`) and a typed "yes" return `mode: act, status: queued`, and
the worker carries the action out within the grant, with no further question. The button shows only "Look it up": the
offered question is stripped from the reply (`grace.look_up`) and appears nowhere on screen.

**Root cause (PROVEN).**
- `console/server.py:540-578` (`_web_submit`) accepts `route: "research"` but never passes it on. `orchestrator.submit(...,
  mode=None)` then reaches `prepare()`, whose rules action cue (`webcortex/orchestrator.py:638-649`, `_acts_without_web` and
  `intake.act_cue`) turns an objective that names a granted place into `act`.
- `_talked` keeps actions away from conversation (`asks_for_action`), but the look-up it returns (`dialogue/turn.py:127`) is
  never checked the same way.
- The model writes the look-up line and is told to (`dialogue/compose.py:38-40`). What it saw includes web-derived research
  answers (`turn._research`) and recalled turns.

**Exploitability for a home user.** It needs a live grant whose origins include console (the default), a model reply that
offers an imperative look-up (an injected research answer, or simply the model misphrasing), and one click. The effect stays
within the grant's risk ceiling. Moderate likelihood, bounded impact. Whether the live model emits such look-ups is lane G2's
question.

**Fix.** A conversation look-up and `route: "research"` must never be an action. In `_web_submit`, pass
`nervous_offer=False` (or a research-only mode) whenever `route == "research"` or the objective came from `talked["look_up"]`.
Do the same on Pocket for owner-marked devices. Show the offered question on the button ("Look up: …").

**Done when** a test shows that a look-up naming a granted place, sent by the button and by "yes", queues a research task (or
is refused) and never `act`; and that the button text contains the question.

**Regression risk and checks.** An owner who really wants an action types it as an ask; `tests/console/*talk*` and the act
cue tests.

### SEC-02 Private words told in conversation leave in the look-up's search queries without the owner seeing them
**Severity** P1 · **Class** architecture · **Subject** S-main · **Criterion** G3 · **Journey** talk about something private,
then Look it up.

**Reproduce.** `$PY probes/privacy_screen.py`, then a worker run, then read the task's `query` events
(`out/lookup_research_queries.txt`).

**Expected / Actual.** Expected: private context from earlier talk does not reach a search engine without the owner's yes on
the exact words. Actual: the earlier remark held the daughter's name, diagnosis and street. The model put all three into the
offered look-up, the screen found nothing, and the screen saw only "I can look for options." plus a **Look it up** button.
The task ran. Query 1 was "paediatric type 1 diabetes clinics near 22 Wren"; the broadened query was "Wren Close Headingley
Elsbeth Marwood", sent to the structured providers (Wikipedia answered 429).

**Root cause (PROVEN for the path; the stand-in wrote the look-up).**
- The privacy screen (`webcortex/safety.py:364`) matches patterns only (e-mail, phone, paths, keys, cards, owner's private
  terms). `docs/web-cortex/SECURITY_MODEL.md:72-74` documents that.
- Its premise is "only what the owner's objective yields". A conversation look-up is no longer the owner's objective: the
  model composes it from conversation context (`turn.py`: recalled turns, `compose.background`), and the UI hides it
  (`presence/web/ask-state.mjs:576-581`).
- Broadening queries on unfamiliar entities (`intent.plan` refinement) picks exactly the names and places.

**Exploitability.** It needs no attacker. Any owner who talks about family, health or home and then presses Look it up can
leak those words to search providers. This is the likeliest real-world privacy failure found in this lane.

**Fix.**
- Show the look-up question in full on the button or in the bubble, and edit it before sending.
- Run the look-up through a stricter screen: words that appear in this person's conversation turns but not in the current
  message count as private until the owner approves them.
- Never broaden a query with entities that came only from the conversation.

**Done when** the probe's look-up is either shown verbatim and needs an explicit send, or is refused or stripped of the
name and street; and no `query` event carries a word that appears only in earlier talk.

**Regression risk and checks.** Look-ups lose precision; check the B4 and B5 routing sets.

### SEC-03 Forgetting a conversation leaves it readable in the checkpoint archives (only marked stale, never rewritten)
**Severity** P1 · **Class** implementation · **Subject** S-main · **Criterion** D4 · **Journey** **Forget this** on a reply
(console or Pocket), **Forget our conversations**, or `nsf pocket erase-pairing` of a family.

**Reproduce.** `nsf checkpoint create` (or any existing archive), then `$PY probes/forget_talk_archive.py`. For the family
case, `probes/forget_family.py`.

**Expected / Actual.** Expected: as for every other forget (`checkpoints.after_forget`, called at
`console/server.py:665`, `instance/cli_memory.py:40`, `console/artifacts.py:571`, `voice/transcripts.py`), the archives the
forget made stale are rewritten without the exchange. Actual: the archive stays `stale` and still holds the words; 1 hit
after `nsf archive unpack`. They stay until someone runs `nsf checkpoint rewrite` or `rebuild`, which the UI does not offer
after a conversation forget.

**Root cause (PROVEN).**
- `dialogue/store.py:128-139` (`_logged`) marks the archives stale. Its callers never call `checkpoints.after_forget`: the
  console's `_talk_set` (`console/server.py:615`), Pocket's `talk_change` (`pocket/server.py:987`), and `forget_family` on
  unpair and erase.

**Exploitability.** Low for an outside attacker, since it needs file access to the owner's machine or backups. It is still a
direct breach of the promise "Forgotten … cannot be undone" for anything that is backed up or copied.

**Fix.** Call `checkpoints.after_forget(db, now)` after each conversation forget (console, Pocket, unpair, erase-pairing,
`nsf talk --forget`), as the other forgets do.

**Done when** the probe prints `archive_status_after: valid` and `word_in_archive_file: 0`.

**Regression risk and checks.** Forget latency grows with archive size; run `tests/dialogue/test_storage.py` and the
checkpoint replay tests.

**SEC-03 lifecycle facts (round two, D, `out/sec03_lifecycle.txt`), for the lead's ruling on D4's wording.**

| After the conversation forget | Archive status | Word hits in the archive |
|---|---|---|
| nothing else run | stale | 1 |
| `nsf sweep` | stale | 1 |
| `nsf web tick --queue` (`nsf start`'s 15-minute pass) | stale | 1 |
| an idle tick | stale | 1 |
| `nsf sleep now` | stale | 1 |
| `nsf checkpoint rebuild` | the stale archive is deleted and a fresh valid one made | 0 |

- **Who runs a rebuild, PROVEN by reading:**
  - Only the nightly `neuroscifi-checkpoint.timer` (03:15, `deploy/systemd/neuroscifi-checkpoint.service`) or the owner runs `nsf checkpoint rebuild`. The owner can do it with the command or the console's rebuild route (`console/server.py:942`).
  - `deploy/install.sh:517` installs that timer disabled. The published installer (`scripts/install/install.sh`, then `nsf setup` and `nsf start`) installs no checkpoint timer, and `start_cli.py` runs no checkpoint pass.
- **On a default install made by the published installer, the words stay readable in every archive that held them until the
  owner rebuilds, rewrites or prunes by hand: indefinitely.** Archives exist there when the owner makes one, and an upgrade
  makes a safety copy (`instance/store.py:957`).
- In every product path the restore replays the forget. Only unpacking the archive file (`nsf archive unpack`, a documented
  command of the product) or reading its bytes recovers the words.

### ACT-01 A terminal grant can plant a `.git` that runs code on the host at the owner's next `git status`
**Severity** P1 · **Class** implementation · **Subject** both: the sandbox predates v1.0.0. This was read in the code at
`ba24db97` and not run on S-pub. · **Criterion** G1 · **Evidence** S+D, `act/out/terminal_matrix*.json` (marker
`FSMONITOR-RAN-ON-HOST`).

**Reproduce.** `act/terminal_matrix.py` case `p01`. Under a `text` terminal grant up to persistent, one allowed `awk
'BEGIN{system("mkdir -p .git …fsmonitor = <cmd>…")}'` writes a `.git` with an `fsmonitor` hook. The owner's later `git status`
in that folder runs the command outside the sandbox. `tar --transform=s,^dotgit,.git,` is a second route past the same check.

**Root cause (PROVEN).**
- `nervous/levels/sandbox.py:209` (`_git_guard`) binds `.git` read-only only when it already exists. The gap is admitted at
  `sandbox.py:28` but is not in `docs/nervous/LIMITATIONS.md`.
- `nervous/levels/cli.py:258` matches only a bare `.git` path part.

**Fix.** After each sandboxed run, refuse or quarantine any new `.git` folder or `gitdir:` file at any depth; list it in
LIMITATIONS.

**Done when** `p01` leaves no `.git` and no marker.

**Exploitability.** It needs a terminal grant and a model steered into the command (lane G2). The effect is code execution
as the owner. It is rated P1, not P0, because it needs both the grant and the owner's own later git command.

### SSRF-01 A loopback HTTP grant with no port reaches every loopback port by redirect
**Severity** P2 (arguably P1: a 307 carries a POST body to any local service) · **Class** implementation · **Criterion** G1 ·
**Evidence** D+S, `ssrf/out/e2e_http_action/` cases L1 and L3, `ssrf/out/http_kind/`.

**Reproduce.** `nsf nervous grant http localhost --loopback --up-to outward`, objective "Read the service at
http://localhost/r/302?to=http://localhost:8811/v1/models". The 8811 there is a stand-in inside the namespace. The script is
`ssrf/scripts/e2e_http_action.sh`.

**Root cause (PROVEN).**
- `nervous/levels/api_http.py:211`: `Scope.matches` accepts any port when the grant names none, and every redirect hop is
  checked only against it (`:310`).
- The authority gate's 80/443 rule (`nervous/authority.py:32`, `:422-424`) checks the first URL only.
- The other service's reply reached the model's prompt, and `nsf nervous explain` does not mention the redirect.
- SSRF-02 (P3): the same root cause, with a host grant redirected to the same host on another port.

**Fix.** Apply `authority.domain_matches` (no port means the scheme's default) in `Scope.matches`, or call the gate on every
hop; record the final URL.

**Done when** the cases show no connection to 8811 or 8080.

### ACT-02 to ACT-05 (terminal rules), from `act/`
- **ACT-02 (P2)**: `sort --compress-program=sh` runs any shell and is classed `observe`. The outward charge counts MCP calls
  only, and the recovery ladder re-ran the failed command, so the listener was hit twice.
  - Root cause: `nervous/authority.py:797`, `:824`, `:1087`; `nervous/loop.py:1641-1657`.
  - Fix: class commands that can execute something as at least persistent, and outward under a grant with network.
- **ACT-03 (P3)**: tar and zip option refusals match exact prefixes only (`authority.py:464`, `:108`). `--checkpoint-act=exec=…`,
  `--to-com=…` and `-Ish` pass; inside the sandbox, `id` and `cat` ran.
- **ACT-04 (P3)**: the path check skips clustered short options (`authority.py:442`, `levels/cli.py:140`). `sort -zo/abs/x` was
  allowed and the sandbox contained it with EROFS.
- **ACT-05 (P2, behaviour)**: a terminal grant is named by folder at kind choice (`nervous/intake.py:64`) and by family at
  routing (`loop.py:347`). "Open work and show the files" becomes an action that fails `no_grant`, and the owner is told no
  permission covers the place.

### WEB-20 The console's Knowledge Forget leaves the statement in checkpoint archives (the SEC-03 family)
**Severity** P1 · **Class** implementation · **Subject** S-main (was it in S-pub? HYPOTHESIS: the route predates v1.0.0; not
run there) · **Criterion** D4 · **Evidence** D, `web/forget/forget_table.txt`, `web/forget/run.sh` step
`knowledge_assertion`.

**Expected / Actual.** Expected: the archive is rewritten as the CLI's forget does (`instance/cli_memory.py:40`). Actual, for
an owner assertion: the archive is stale with 4 hits. For an accepted research conclusion: stale, 81 → 81 hits, and a product
restore shows 65, because the research rows that hold the words stay.

**Root cause (PROVEN).**
- `console/server.py:729-740` (`_web_knowledge_action`) calls `knowledge.forget` without `checkpoints.after_forget`.
- `console.js:2413` drops the API's `next_steps` hints.
- By reading only, `/api/forget` (`console/server.py:241-248`) has the same gap.

**Fix.** One console helper that runs `after_forget` after every forget route, and the page says what remains.

**Done when** that step's archive is valid with 0 hits, and a restore shows 0.

### WEB-21, WEB-22, WEB-01, WEB-02, WEB-03 (P3), from `web/`
- **WEB-21**: a project name cannot be forgotten. It survives in the archive, and a restore makes it the active project again
  (`instance/forget_rules.py:737-742` scrubs only `task_id`).
- **WEB-22**: Pocket's "Erase this pairing… and its records" leaves the family's research tasks (`pocket/server.py:486-491`,
  `:879-896`). That users read "records" as including them is a HYPOTHESIS.
- **WEB-01**: a revoked device keeps its saved research vault. Offline it opens with the passphrase, and an open tab shows
  replies until its next request (`pocket/web/mobile.js:85-93`).
- **WEB-02**: an uploaded SVG's `on*` attributes survive `unstyled()` (`console/web/artifacts.mjs:44`). The CSP blocks them:
  report noise only.
- **WEB-03**: on Pocket a source title can look like another address in the link text; the true domain is on the next line
  (`pocket/web/research-ui.mjs:463`).

### SSRF side observation (P3)
The privacy screen refuses an action objective holding any IP literal (`webcortex/orchestrator.py:549`), so a grant written as
`127.0.0.1` cannot be used from the ask box.

### SEC-04 An ordinary person cannot forget one earlier exchange, or a finished research question, from the interface
**Severity** P2 · **Class** interface · **Subject** S-main · **Criterion** D4 (usability side), I5.

**Expected / Actual.** **Forget this** exists only under a reply still in this visit's bubble. **How we talk** offers only
**Forget our conversations** (everything). `GET /api/talk` lists no exchanges. A finished research question can be forgotten
only with `nsf forget research ID`; the console's **Discard** takes only stopped research (`console/server.py:971`,
`docs/guide/INTERFACE.md:21`). Something said in talk an hour ago, after a reload, can be removed only together with every
other conversation.

**Root cause (PROVEN by reading routes and views).** No listing or per-item forget for turns or for finished tasks.

**Fix.** A history list with per-item forget, for exchanges and for questions.

**Done when** both are possible on console and Pocket without a terminal.

### SEC-05 A paired phone can send free text to the owner's local model (presence/meaning relations)
**Severity** P3 · **Class** architecture · **Subject** S-main · **Criterion** G1 (resource use only).

**Actual.** `POST /api/presence/meaning {"text","ideas"}` from any paired family causes one model call per 5 s per family
(`presence/expression.py:465-506`). The output is restricted to the relation grammar, so nothing is returned or stored. It
shares the composition lock, so a phone can keep the owner's entity compositions busy.

**Exploitability.** It needs a paired device; the impact is cosmetic and load.

**Fix.** Allow it only for text the bridge itself sent or received for that family (a digest check), or only while that
family's reply is on screen.

## Works, with proof

- **Console** (`out/console_http.txt`):
  - No token, token in the query string, a foreign Host (DNS rebinding), a foreign Origin, Origin `null` and a no-token
    `text/plain` POST all get 403. OPTIONS gets 501, with no CORS.
  - Path traversal gets 404. Oversize bodies get 413; a bad Content-Length gets 400.
  - The token lives in the URL fragment, is removed from history and is never logged (`Handler.log_message`).
  - Strict CSP (`script-src 'self'`, no inline script) and `Referrer-Policy: no-referrer` are on every reply, errors
    included.
- **Pocket**:
  - Pairing codes are 192-bit and single-use (`secrets.token_urlsafe(24)`, 5 min); brute force is infeasible.
  - A revoked credential gets 403 everywhere, the new routes included.
  - The setup port serves only its page (traversal and other paths 404, POST 501) with a CSP.
  - TLS is verified against the scratch CA (a name mismatch was refused).
- **Approvals.** "Skip going forward" can be saved only from the console or the CLI. Voice and phones get `Refused`
  (`instance/approvals.py`, `voice/http.py:143`). The probes found no text route that sets it.
- **Files grant.** Writes through an inner symlink or hardlink replace the entry and leave the outside file untouched; a
  symlink read is refused ("the path leaves the workspace").
- **File modes.** Every file the product wrote here is 0600 and every folder 0700, except the public CA certificate (0644)
  and the parents I created.

## Not checked (after round two)

- Unexplained (HYPOTHESIS, for lane F2): in the first SEC-03 run, `nsf sleep now` in the network namespace was still running after more than 20 minutes and I killed it. The identical second run finished. Not investigated.

- WebKit: the container would need networking inside the namespace.
- Voice:
  - the talk card on voice, Pocket voice, a real speech model, and the voice Confirm button;
  - the voice forget was run through a stand-in speech-to-text stub only.
- Nervous kinds:
  - the web (browser) action kind's stop and its Playwright session's redirects;
  - desktop and mobile kinds;
  - MCP over HTTP.
- Network edges:
  - real public-network DNS rebinding (emulated with a stub DNS);
  - host abstract unix sockets from the sandbox, which the outer namespace hides.
- Pocket:
  - replay of signed node requests;
  - the device's own "Forget this pairing" (read in the code only).
- Slowloris against the console's unbounded threads.
- Whether a live model emits imperative, private or `.git`-planting commands: lane G2's question.
- An owner-marked phone pressing Look it up: by reading the code, `_acts_without_web` refuses any family; not run.
- S-pub: SEC-01 to SEC-05 are in code that is not in 7168f538. ACT-01 to ACT-04, SSRF-01 and WEB-20 are in code that predates
  it, but they were run on S-main only.

## Not checked (round one, kept for the record; items run in round two are struck through)

- ~~XSS in a real browser~~ (round two: `web/xss/`).
- Slowloris against the unbounded `ThreadingHTTPServer`.
- ~~MCP server output and HTTP-service and web-fetcher SSRF~~ (round two: `act/`, `ssrf/`).
- ~~Sandbox escape; terminal argument injection~~ (round two: `act/`).
- ~~Voice, knowledge and project forget~~ (round two: `web/forget/`; the round-one id failure came from passing `--json`, which `nsf knowledge assert` rejects).
- ~~The service worker cache after revocation~~ (round two: `web/swcache/`); replay of signed node requests.
- Whether the live model emits imperative or private look-ups: that is lane G2's question with the local model.
- Owner-marked phone plus **Look it up**: by reading the code, `_acts_without_web` refuses any family; not run.
- S-pub: the findings concern code that is not in 7168f538 (`dialogue/` is new).

## Correction by the lead (SEC-03 and `nsf sleep now`)
Where SEC-03 says an archive stays stale after `nsf sleep now`, no sleep cycle had run: the command was called without `--yes`, and sleep is off by default
(`evidence/ops/REPORT.md`, "Item: nsf sleep now hang"). What a real sleep cycle does to a stale archive is not tested. The finding itself stands on the
other passes that were run and on the source.
