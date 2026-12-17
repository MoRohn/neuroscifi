# The nervous system: six real traces

Each trace below is the output of the product's own code. Traces 1 and 3 to 6 were produced again on 2026-12-13 at
`v1-rc` f4557e07 (the v1 release candidate, after the action loop's repairs of lanes n1 and n2 changed what a report
and `nsf nervous status` say: what was done, whether the rest of the place was compared, the undo that exists, and
"checked another way"); trace 2 was produced alone at `v1-n2` (spec v1 N-e) and is unchanged here. Earlier: traces 1
to 5 were first produced at 59048ad9 and again at `nervous-system` 184632c5 by lane N23 (2026-12-10); trace 6 at
184632c5 and alone at `v1-l1` c0a2620e (planning and execution calls apart). All were produced by

    python scripts/nervous_traces.py DIR

(one trace alone by `python scripts/nervous_traces.py DIR --only N`)

run under a scratch `HOME` (never the owner's) with a working bubblewrap sandbox, a Chromium for Playwright and the
crypto extra. **The model was scripted**: every model call was answered by `tests/nervous/nervous_loopkit.Scripted`,
the stand-in the tests use (a fixed plan, then fixed tool calls that read the handle from the percept they were
shown). So these traces show the machinery around the model (intake, authority, the levels, verification, the
mesh, the report and the readers), not what your Neuro agent's model would decide. Traces 1 to 4 and 6 use the
tests' fixed clock (instant 1800000010, 2027-01-15 08:00 UTC, advanced a minute a task in trace 6); trace 5 uses the
real clock, because the mesh's signed messages must be fresh. Task, episode, grant, skill and device ids, ports,
keys, digests, timings and the routing draw (`theta`, and with it `explored`) differ on every run; everything else
repeats.

What was trimmed: the scratch folder's path is shown as `<DIR>`; the first three lines of each `--trace` (the
`submitted`, claim and `started` events, which carry no phase and print as all-null lines) are left out, and in traces
2 to 6 a line whose fields are all null but its phase is written `…all null…`, and a final-check line's null fields
`…`; in the event rows of traces 2 to 6 the budget and the kind choice, the same as in trace 1, are written `…as in
trace 1…`; the `nsf nervous grants` line is left out but where a trace runs `nsf nervous grant`; trace 6 shows only
its fourth task in full, and its consolidation pass's record is said in words. Nothing else was edited.

What changed since the first version of this page (lane N16, at 159288ae): the final check's `verify` decision
event is now written once (lane N20); a refused task's report says what was refused and why, and its outcome is
`refused` with the refusal's word (lane S2b, lane N18); the final check reads the result back itself, through
operations authority decides and charges (ruling R-18, lane N20), so the operation counts are higher; `nsf nervous
status` says what is not tried enough yet (lane N19) and, with web access off, that actions do not need it (D-N7,
lane N21). For the v1 release candidate (2026-12-13): a report lists what was done, says whether the rest of the
place was listed before and after and compared (`place_compared`) or why not, and gives the undo that exists in
words; `nsf nervous status` counts "checked another way" apart from a check made in the same place, and says how the
day's action tasks ended; `nsf nervous explain` repeats the task's report sentence (spec v1 N-e, lane n2); a goal is
verified only when nothing else in a files place changed (lane n1).

SPEC 16.4 also names a reflex run: trace 6, possible since lane N22 (a skill made from verified episodes whose write
is a derived content, tried, adopted by the owner, then run).

## 1. A files task, verified by a read-back

The owner allowed one folder up to lasting changes (`nsf nervous grant files <DIR>/one/workspace --up-to
persistent`) and asked in the console's ask box: "Rename notes.txt to ideas.txt in my workspace". Kind choice's rules
path made it an action ("it asks to do something in a place you allowed"); the worker ran it.

The report (what the console, Pocket and voice read):

    Your Neuro agent did what was asked and checked the result another way: Rename notes.txt to ideas.txt in my workspace.
    What the final check read: the file ideas.txt exists when read back after the action; the file notes.txt is gone when read back after the action.
    What was done: moved notes.txt to ideas.txt.
    Nothing else in the place changed beyond what was done: it was listed before and after and compared.
    How to undo it: move ideas.txt back to notes.txt.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "file_exists", "subject": "ideas.txt", "value": null}, {"evidence": "read_back", "p": "file_absent", "subject": "notes.txt", "value": null}], "episode": "ne_e9f32682dd8577ff424bda7c0b9c6094", "independent": true, "levels": ["cli"], "operations": ["moved notes.txt to ideas.txt"], "outcome": "verified", "place_compared": true, "reason": null, "reflex": false, "skill": null, "steps": 1, "undo": [{"from": "ideas.txt", "to": "notes.txt", "undo": "move_path"}]}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (lasting changes).
    Today: 1 action task, 4 operations; 1 checked another way and passed, 0 failed, 0 refused.
    Action tasks that ended today: 1 done and checked.
    Results by level so far (recent results weigh more): files through the command level: 1 operation, 1 passed, 0 failed.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 5 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain b17bf83c-c559-437c-a072-52d7c6105d9f`:

    Task b17bf83c-c559-437c-a072-52d7c6105d9f (completed): Rename notes.txt to ideas.txt in my workspace.
    Episode ne_e9f32682dd8577ff424bda7c0b9c6094 in files on your machine; what was asked allows at most lasting changes.
    First look: 1 thing seen (percept 35b926b3f37f95bd).
    Step 1: wanted to organize 'notes.txt'; acted through the command level (move_path, lasting changes); expected 2 things; 2 of 2 held; checked another way; looked again (percept c15b35505995e07f).
    Outcome: done and checked (checked another way); 1 step, 3 model calls, 45 tokens, 0 recoveries, 0.0 s.
    What the final check read: the file ideas.txt exists when read back after the action; the file notes.txt is gone when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): organize through the command level: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    The task's report says: Your Neuro agent did what was asked and checked the result another way: Rename notes.txt to ideas.txt in my workspace.
    No question was opened.

`nsf nervous explain b17bf83c-… --trace` (trimmed as said above):

    {"at":1800000010.0,"phase":"perceive","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"understand","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"predict","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":2,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"act","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":"independent","failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"done","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}

The event rows (`web_events`, kind and detail):

    submitted  {"budget":{"max_replans":1,"max_rounds":16,"max_seconds":300,"max_steps":30,"max_tokens":24000},"ceiling":"persistent","ceiling_reason":"cue","choice":{"because":"asks_to_act","because_words":"it asks to do something in a place you allowed","by":"rules","mode":"act","rules_mode":"quick_lookup"},"disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"35b926b3f37f95bd130fc21abf5398304483de2c9b205980d9f7d2e29d1ecfae","entities":1,"ms":0,"phase":"perceive"}
    decision   {"goal":2,"intentions":1,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.1446}
    stage      {"phase":"predict","predicates":2,"step":1}
    stage      {"ms":0,"op":"move_path","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":1,"unexpected":0,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"file_exists","subject":"ideas.txt","value":null},{"evidence":"read_back","p":"file_absent","subject":"notes.txt","value":null}],"evidence":["read_back","read_back"],"goal":"pass","phase":"verify"}
    completed  {"episode":"ne_e9f32682dd8577ff424bda7c0b9c6094","outcome":"verified","reason":null}

Afterwards the workspace holds `ideas.txt` only. Read it as: the objective allowed lasting changes (`ceiling`
persistent, from the cue "rename"); routing chose the command level; authority allowed `move_path` under the one
grant; two things were expected and both held on an independent read of the files; both goal predicates rest on a
read-back the loop made itself, so the task is `verified`. "4 operations" counts every operation authority decided
and charged: the first look, the move and the final check's own reads (ruling R-18). The verify decision event is
written once. The report names what was done, says that the folder was listed before and after and nothing else in
it changed (`place_compared` true; had anything else changed, the task would not be `verified`), and gives the undo in
words.

## 2. Acted, not checked another way

The owner allowed one MCP server (the test fixture `mcp_echo_server.py`, copied into the individual's workspace;
`nsf nervous grant service echo --command 'python3 server.py' --tool-risk echo=persistent --up-to persistent`), and
the task "Save hello through the echo tool" was submitted with `mode="act"` from the console origin. Produced again
alone (`--only 2`) on `v1-n2` (spec v1 N-e, 2026-12-13); the rest of this page is unchanged.

The report:

    Your Neuro agent acted on the request; the result was not checked another way: Save hello through the echo tool.
    Nothing read the result back by another way: the check rests on the action's own answer, on the text that was written, or on what was already so.
    What the final check read: the answer's field echo is “hello” only by the action's own answer.
    What was done: called the tool echo.
    Whether anything else in the place changed was not compared: the permission names no tool that only reads.
    There is no undo for this (called the tool echo): it went through a service, a page, an application or a phone, which cannot be taken back from here.

    action: {"channel": "same_channel", "checked": [{"evidence": "acknowledged", "p": "field_equals", "subject": "echo", "value": "hello"}], "episode": "ne_a6cc1dca6275c8886b5410f658d24522", "independent": false, "levels": ["api"], "operations": ["called the tool echo"], "outcome": "unverified", "place_compared": false, "reason": null, "reflex": false, "skill": null, "steps": 1, "undo": []}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the service echo (lasting changes).
    Today: 1 action task, 3 operations; 0 checked another way and passed, 0 failed, 0 refused. 1 of the operations passed only a check made in the same place they changed.
    Action tasks that ended today: 1 acted, not checked.
    Results by level so far (recent results weigh more): service through a service's own interface: 1 operation, 1 passed, 0 failed.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 6 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 54ef51d0-3e21-4427-8f37-87b13d863035`:

    Task 54ef51d0-3e21-4427-8f37-87b13d863035 (partial): Save hello through the echo tool.
    Episode ne_a6cc1dca6275c8886b5410f658d24522 in service on your machine; what was asked allows at most sending things out of your machine.
    First look: 6 things seen (percept 12b5997a5f4a1473).
    Step 1: wanted to create 'echo tool'; acted through a service's own interface (mcp_call, lasting changes); expected 1 thing; 1 of 1 held; checked in the same place the action used; looked again (percept f7da45ad6bcb9f03); 3 unexpected changes.
    Outcome: acted, not checked another way (checked in the same place the action used); 1 step, 3 model calls, 45 tokens, 0 recoveries, 0.0 s.
    What the final check read: the answer's field echo is “hello” only by the action's own answer.
    What the routing record holds now for these levels (recent results weigh more): create through a service's own interface: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    The task's report says: Your Neuro agent acted on the request; the result was not checked another way: Save hello through the echo tool.
    No question was opened.

`--trace` (trimmed):

    {"at":1800000010.0,"phase":"perceive",…all null…}
    {"at":1800000010.0,"phase":"understand",…all null…}
    {"at":1800000010.0,"phase":"verify",…all null…}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"api","device":"home","op":"mcp_call","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"predict","step":1,"level":"api","device":"home","op":"mcp_call","risk":"persistent","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"act","step":1,"level":"api","device":"home","op":"mcp_call","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":1,"level":"api","device":"home","op":"mcp_call","risk":"persistent","predicates":null,"verdict":"pass","channel":"same_channel","failed":0,"unexpected":3,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":null,…,"channel":"same_channel",…}
    {"at":1800000010.0,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"outward","ceiling_reason":"cue_and_granted_place","disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"12b5997a5f4a14734c5956cdfa6e0f2e80974251f619799607de2ad53daef027","entities":6,"ms":1,"phase":"perceive"}
    decision   {"goal":1,"intentions":1,"phase":"understand"}
    stage      {"baseline":0,"phase":"verify","unread":["*"]}
    decision   {"device":"home","explored":false,"level":"api","phase":"decide","step":1,"theta":0.9487}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":0,"op":"mcp_call","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"same_channel","error":0.75,"failed":0,"phase":"verify","step":1,"unexpected":3,"verdict":"pass"}
    decision   {"channel":"same_channel","claims":[{"evidence":"acknowledged","p":"field_equals","subject":"echo","value":"hello"}],"evidence":["acknowledged"],"goal":"pass","phase":"verify","place_unchecked":"no_reader"}
    partial    {"episode":"ne_a6cc1dca6275c8886b5410f658d24522","outcome":"unverified","reason":null}

Read it as: the only thing that says "hello" was saved is the tool's own answer to the call that saved it. The grant
declares no tool at `observe` that could read it back (ruling R-18 calls only such a tool), so no other operation read
it, and under ruling R-12 the task ends `partial`, with "the result was not checked another way" in the first
sentence. Three facts stay apart on every surface (spec v1 N-e): the call was acknowledged (the claim's evidence
`acknowledged`); the step's own check passed in the same channel (the status line counts it under "passed only a
check made in the same place", not as checked another way); the goal was not checked through an independent channel
(`independent` false, outcome `unverified`, "acted, not checked" in the day's endings and the explanation; Presence
shows it without the achievement concept, `activities[].outcome` "unverified"). The report lists what was done, says
that the rest of the service was not compared and why (the permission names no tool that only reads), and says
plainly that there is no undo. The objective's ceiling is `outward` because it names the granted place ("echo") and
an MCP server counts as a remote place (ruling R-8); the operation itself was classed `persistent` by the owner's
`tool_risks` and charged to that grant. "3 operations" counts every operation authority decided and charged.

## 3. A refusal, with its question

The owner allowed the folder to be looked at only (`nsf nervous grant files <DIR>/three/workspace --up-to
observe`) and asked for the same rename in the console.

The report:

    Your Neuro agent did not do what was asked (Rename notes.txt to ideas.txt in my workspace) because the action went further than the permission allows. Nothing was changed.

    action: {"channel": "none", "checked": [], "episode": "ne_d2b5473b4f3bd8583006bbb46ef0082d", "independent": false, "levels": [], "outcome": "refused", "reason": "risk_above_grant", "reflex": false, "skill": null, "steps": 1, "undo": []}

The question opened for the owner (scope `web:action:<task id>`):

    Your Neuro agent was asked to organize (<DIR>/three/workspace/notes.txt), which no grant allows (the action went further than the permission allows). Nothing was done. To allow that, run: nsf nervous grant ...

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (look only).
    Today: 1 action task, 3 operations; 0 checked another way and passed, 0 failed, 1 refused.
    Action tasks that ended today: 1 refused, nothing was done.
    Results by level: nothing has acted yet.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 5 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 064123a9-e8e9-4ae4-9d82-14bda1abc1c2`:

    Task 064123a9-e8e9-4ae4-9d82-14bda1abc1c2 (failed): Rename notes.txt to ideas.txt in my workspace.
    Episode ne_d2b5473b4f3bd8583006bbb46ef0082d in files on your machine; what was asked allows at most lasting changes.
    First look: 1 thing seen (percept 98044d52f2998e11).
    Step 1: wanted to organize 'notes.txt'; refused: the action went further than the permission allows; nothing was done.
    Outcome: refused, nothing was done, the action went further than the permission allows; 1 step, 4 model calls, 60 tokens, 0 recoveries, 0.0 s.
    Nothing was added to the routing record: no operation was performed.
    No skill was made from this episode.
    The task's report says: Your Neuro agent did not do what was asked (Rename notes.txt to ideas.txt in my workspace) because the action went further than the permission allows. Nothing was changed.
    Question #1 is open for you (since 2027-01-15 08:00 UTC).

`--trace` (trimmed):

    {"at":1800000010.0,"phase":"perceive",…all null…}
    {"at":1800000010.0,"phase":"understand",…all null…}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":null,…,"channel":"same_channel",…}
    {"at":1800000010.0,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"persistent","ceiling_reason":"cue","choice":{…as in trace 1…},"disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"98044d52f2998e1155216f7f28711340041b98b020fb54ebc9547845ec7f1824","entities":1,"ms":0,"phase":"perceive"}
    decision   {"goal":2,"intentions":1,"phase":"understand"}
    decision   {"device":"home","explored":true,"level":"cli","phase":"decide","step":1,"theta":0.4926}
    decision   {"phase":"decide","refused":"risk_above_grant","step":1}
    decision   {"channel":"same_channel","claims":[],"evidence":[],"goal":"fail","phase":"verify"}
    failed     {"episode":"ne_d2b5473b4f3bd8583006bbb46ef0082d","outcome":"refused","reason":"risk_above_grant"}

Afterwards the workspace still holds `notes.txt` only. Read it as: the objective allowed lasting changes, but the
only grant allowed looking; authority refused the move with `risk_above_grant`, nothing was performed, and one
question says what would allow it. The report now says what was refused and why, and the episode's and the end
event's outcome is `refused` with that word (at 159288ae it said "the result did not pass the final check" with a
null reason). The two `decide` lines of the trace are the routing decision and the refusal. The end event's kind is
still `failed` (the task's status), while the outcome says `refused`. "3 operations" are the first look and the
final check's own reads; the refused move was never charged.

## 4. A web form, with web access off

This individual's web access is **off** (as `nsf web config --disable` leaves it). The owner allowed one page on this
machine's loopback (the fixture `tests/nervous/fixtures/web/form.html`, served on 127.0.0.1; `nsf nervous grant web
127.0.0.1:PORT --loopback --up-to persistent`), and "Open the order form, fill in your name with Ada and place order"
was submitted with `mode="act"` from the console origin. Since owner decision D-N7 the worker claims an action task
while web access is off. The page ran in headless Chromium through the structure level; routing was fixed to the
first available level for this trace, as `tests/nervous/test_end_to_end.py` fixes it, so that the structure level
acts rather than a sampled one (learned routing explores the input level 10 % of the time).

The report:

    Your Neuro agent did what was asked and checked the result another way: Open the order form, fill in your name with Ada and place order.
    What the final check read: status shows “Ordered 1 for Ada” when read back after the action.
    What was done: opened a page; filled in a field; pressed a control.
    Whether anything else in the place changed was not compared: a site, an application or a phone gives no list of everything in it to compare.
    There is no undo for this (opened a page; filled in a field; pressed a control): it went through a service, a page, an application or a phone, which cannot be taken back from here.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "text_contains", "subject": "status", "value": "Ordered 1 for Ada"}], "episode": "ne_33f25754c0c3300de274a675afefba60", "independent": true, "levels": ["structure"], "operations": ["opened a page", "filled in a field", "pressed a control"], "outcome": "verified", "place_compared": false, "reason": null, "reflex": false, "skill": null, "steps": 3, "undo": []}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the site 127.0.0.1:35983 (lasting changes).
    Web research is off. Actions do not need it: your Neuro agent still acts in the places you allowed (a site you allowed included), and an action never searches the web.
    Today: 1 action task, 5 operations; 3 checked another way and passed, 0 failed, 0 refused.
    Action tasks that ended today: 1 done and checked.
    Results by level so far (recent results weigh more): web through the page or window structure: 3 operations, 3 passed, 0 failed.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 15 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 8338f297-0a68-409d-8dac-148ffca90357`:

    Task 8338f297-0a68-409d-8dac-148ffca90357 (completed): Open the order form, fill in your name with Ada and place order.
    Episode ne_33f25754c0c3300de274a675afefba60 in web on your machine; what was asked allows at most lasting changes.
    First look: 0 things seen (percept ba827bbb5b03b34c).
    Step 1: wanted to navigate 'order form'; acted through the page or window structure (navigate, changes that can be undone); expected 1 thing; 1 of 1 held; checked another way; looked again (percept c7311d4320be57f1); 17 unexpected changes.
    Step 2: wanted to edit 'your name'; acted through the page or window structure (fill, changes that can be undone); expected 1 thing; 1 of 1 held; checked another way; looked again (percept f39965cdbf7c2ec8).
    Step 3: wanted to create 'place order'; acted through the page or window structure (click, lasting changes); expected 1 thing; 1 of 1 held; checked another way; looked again (percept b96c07e66c9f113f); 1 unexpected change.
    Outcome: done and checked (checked another way); 3 steps, 5 model calls, 75 tokens, 0 recoveries, 0.0 s.
    What the final check read: status shows “Ordered 1 for Ada” when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): navigate through the page or window structure: 1 operation, 1 passed, 0 failed; edit through the page or window structure: 1 operation, 1 passed, 0 failed; create through the page or window structure: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    The task's report says: Your Neuro agent did what was asked and checked the result another way: Open the order form, fill in your name with Ada and place order.
    No question was opened.

`--trace` (trimmed):

    {"at":1800000010.0,"phase":"perceive",…all null…}
    {"at":1800000010.0,"phase":"understand",…all null…}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"structure","device":"home","op":"navigate","risk":"reversible","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"predict","step":1,"level":"structure","device":"home","op":"navigate","risk":"reversible","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"act","step":1,"level":"structure","device":"home","op":"navigate","risk":"reversible","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":1,"level":"structure","device":"home","op":"navigate","risk":"reversible","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":17,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"decide","step":2,"level":"structure","device":"home","op":"fill","risk":"reversible","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"predict","step":2,"level":"structure","device":"home","op":"fill","risk":"reversible","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"act","step":2,"level":"structure","device":"home","op":"fill","risk":"reversible","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":2,"level":"structure","device":"home","op":"fill","risk":"reversible","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"decide","step":3,"level":"structure","device":"home","op":"click","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"predict","step":3,"level":"structure","device":"home","op":"click","risk":"persistent","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"act","step":3,"level":"structure","device":"home","op":"click","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":3,"level":"structure","device":"home","op":"click","risk":"persistent","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":1,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":null,…,"channel":"independent",…}
    {"at":1800000010.0,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"persistent","ceiling_reason":"cue","disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"ba827bbb5b03b34c76696b800c643dfad2087e9f327b258f3af1f8a8724741bc","entities":0,"ms":21,"phase":"perceive"}
    decision   {"goal":1,"intentions":3,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"structure","phase":"decide","step":1,"theta":null}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":208,"op":"navigate","phase":"act","risk":"reversible","step":1}
    stage      {"channel":"independent","error":0.9444,"failed":0,"phase":"verify","step":1,"unexpected":17,"verdict":"pass"}
    decision   {"device":"home","explored":false,"level":"structure","phase":"decide","step":2,"theta":null}
    stage      {"phase":"predict","predicates":1,"step":2}
    stage      {"ms":264,"op":"fill","phase":"act","risk":"reversible","step":2}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":2,"unexpected":0,"verdict":"pass"}
    decision   {"device":"home","explored":false,"level":"structure","phase":"decide","step":3,"theta":null}
    stage      {"phase":"predict","predicates":1,"step":3}
    stage      {"ms":250,"op":"click","phase":"act","risk":"persistent","step":3}
    stage      {"channel":"independent","error":0.5,"failed":0,"phase":"verify","step":3,"unexpected":1,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"text_contains","subject":"status","value":"Ordered 1 for Ada"}],"evidence":["read_back"],"goal":"pass","phase":"verify","place_unchecked":"no_listing"}
    completed  {"episode":"ne_33f25754c0c3300de274a675afefba60","outcome":"verified","reason":null}

Read it as: with web access off, the action ran in the one place the owner allowed, a page on this machine's
loopback; the status page says research is off and that actions do not need it. Three steps through the page's
structure (go to it, fill the name field with the parameter "Ada" from the owner's words, press "Place order"), each
looked at again after acting; the goal predicate (the status line reads "Ordered 1 for Ada") rests on a fresh look,
so the task is `verified`. The first look saw nothing (no page was open yet); the navigate step's 17 unexpected
changes are the form's controls appearing. `theta` is null because routing was fixed for this trace. The submission
has no `choice` field: it was submitted with `mode="act"`, not through kind choice. A page gives no listing of
everything in it, so the rest of the place was not compared (`place_compared` false, `place_unchecked` "no_listing"),
and the report says so and that a page's steps have no undo. A remote site was not tried: no test or trace drives
one.

## 5. A step on a device, routed by the owner's words

Two scratch individuals on this machine: A, the home, with its mesh listener on 127.0.0.1, and B, a device that
embodies A's agent through its own key and file (`tests/nervous/mesh/mesh_testkit.make_pair`, as
`tests/nervous/mesh/test_two_instances.py` builds them). Web access is off on A (a new individual's default). B
asked to enrol with the suggested name "my-pc" (the script calls the device's enrolment directly, as `nsf nervous
enrol LINE --label my-pc` on B would); the owner approved it under the name he chose:

    $ nsf nervous approve FINGERPRINT --label laptop
    laptop (it asked as my-pc): enrolled, key 9B44-AB97-BF44-8496-4465-F5CA-971B-ADE2, asked 2026-12-14 02:47 UTC, last in touch never
    Approved. Your Neuro agent may now act on that device, within the grants you give that device.
    A grant names the device by its label; until one does, nothing is sent there.

B's own owner allowed its folder `<DIR>/five/b/work` up to lasting changes at the command level (the device's own
allow-list; the script calls the store function `nsf nervous mesh allow` writes through), B sent its advert, and
the owner granted that folder on the laptop:

    $ nsf nervous grant files <DIR>/five/b/work --up-to persistent --device laptop
    ng_ab4acddf66c0573435c7d5802cf612b1
    ng_ab4acddf66c0573435c7d5802cf612b1 the folder <DIR>/five/b/work (files), up to lasting changes, from console, cli, voice, pocket, pocket-voice, owner; 0 of 1000 operations today; no expiry

B then polled its home in a thread, and "Write hello from home into out.txt in the work folder on the laptop" was
submitted with `mode="act"` from the console origin. The objective names both the device's name ("laptop") and a
place of its live grant ("work"), so ruling R-14 routes it there. The home's request rows afterwards, in order:
`perceive` (the first look), `perform` (the write), `perceive`, `perceive` (the look after the act and the final
check's read), all `done`; `out.txt` on B holds "hello from home".

The report:

    Your Neuro agent did what was asked and checked the result another way: Write hello from home into out.txt in the work folder on the laptop.
    What the final check read: the file out.txt exists when read back after the action.
    What was done: wrote out.txt.
    Nothing else in the place changed beyond what was done: it was listed before and after and compared.
    How to undo it: remove out.txt, which was made new.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "file_exists", "subject": "out.txt", "value": null}], "episode": "ne_f72ed701a8bf28eb2bd012bec4de3b4d", "independent": true, "levels": ["cli"], "operations": ["wrote out.txt"], "outcome": "verified", "place_compared": true, "reason": null, "reflex": false, "skill": null, "steps": 1, "undo": [{"path": "out.txt", "undo": "remove_path"}]}

`nsf nervous status` (at home):

    Your Neuro agent can act in 1 place you allowed: the folder work (lasting changes).
    Web research is off. Actions do not need it: your Neuro agent still acts in the places you allowed (a site you allowed included), and an action never searches the web.
    Today: 1 action task, 3 operations; 1 checked another way and passed, 0 failed, 0 refused.
    Action tasks that ended today: 1 done and checked.
    Results by level: nothing has acted yet.
    Skills: none yet.
    Devices: 1 enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain cf63ff08-ba70-47c5-9bd3-3d73c495b2d4`:

    Task cf63ff08-ba70-47c5-9bd3-3d73c495b2d4 (completed): Write hello from home into out.txt in the work folder on the laptop.
    Episode ne_f72ed701a8bf28eb2bd012bec4de3b4d in files on device 4e99cda15637d509; what was asked allows at most sending things out of your machine.
    First look: 0 things seen (percept 847259d8bf31523e).
    Step 1: wanted to create 'out.txt'; acted through the command level (write_file, lasting changes); expected 1 thing; 1 of 1 held; checked another way; looked again (percept 966e912e6cb92af6).
    Outcome: done and checked (checked another way); 1 step, 3 model calls, 45 tokens, 0 recoveries, 0.4 s.
    What the final check read: the file out.txt exists when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): create through the command level: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    The task's report says: Your Neuro agent did what was asked and checked the result another way: Write hello from home into out.txt in the work folder on the laptop.
    No question was opened.

`--trace` (trimmed; the real clock):

    {"at":1797216470.2084994,"phase":"perceive",…all null…}
    {"at":1797216470.2097745,"phase":"understand",…all null…}
    {"at":1797216470.2114878,"phase":"decide","step":1,"level":"cli","device":"4e99cda15637d509","op":"write_file","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1797216470.2140825,"phase":"predict","step":1,"level":"cli","device":"4e99cda15637d509","op":"write_file","risk":"persistent","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1797216470.318365,"phase":"act","step":1,"level":"cli","device":"4e99cda15637d509","op":"write_file","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1797216470.375523,"phase":"verify","step":1,"level":"cli","device":"4e99cda15637d509","op":"write_file","risk":"persistent","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1797216470.4867904,"phase":"verify","step":null,…,"channel":"independent",…}
    {"at":1797216470.493666,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"outward","ceiling_reason":"cue_and_granted_place","disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"847259d8bf31523ed79743d44e09175f693aa52189f0ab2294230543ef62f40e","entities":0,"ms":0,"phase":"perceive"}
    decision   {"goal":1,"intentions":1,"phase":"understand"}
    decision   {"device":"4e99cda15637d509","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.7851}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":102,"op":"write_file","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":1,"unexpected":0,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"file_exists","subject":"out.txt","value":null}],"evidence":["read_back"],"goal":"pass","phase":"verify"}
    completed  {"episode":"ne_f72ed701a8bf28eb2bd012bec4de3b4d","outcome":"verified","reason":null}

Read it as: the home decided every operation (`authority.decide` at A) and sent one perform request; B checked the
home's signature, its grant copy and its own allow-list and wrote the file; the final check is a separate read through
B, so the task is `verified`. At home the device is "laptop", the owner's name, with its own suggestion beside it
("it asked as my-pc"); only the owner's name routes (migration 33). The device itself still shows the name it asked
with (lane S2b's open item). The objective's ceiling is `outward` because a device's place counts as
a remote one (ruling R-8). Two things this trace also shows, as built at 184632c5: `nsf nervous status` counts results
by level for your machine only, so it says "nothing has acted yet" while `explain` shows the routing record's row for
the laptop; and `explain` names the device by its id, not its name. Both machines were this one, on loopback; no
second machine, no transport but loopback, no TLS.

## 6. A task done by reflex

(Each task's model calls are counted in two since `v1-l1` c0a2620e: planning, the calls whose purpose is
`nervous_plan`, and execution, the step rounds. The first version, at 184632c5, set the fourth task's one planning
call against its sources' planning and step calls taken together, and its report block said `"reflex": false,
"skill": null`, a defect fixed at ea60d5ce; both are gone below.)

One folder allowed up to lasting changes, as in trace 1. Three counting tasks were submitted with `mode="act"` from
the console origin, each "Count the lines that contain W in SRC and write the number into OUT" (W apple, pear,
plum), the source holding five lines of which three contain W. In each the scripted model planned, read the source,
then asked for the write's content as a derived value `{"derived": "counted:W"}`: the product's code counted the
lines (ruling R-19, lane N22); the model wrote no number. Each ended `verified` on the loop's own read-back:

    counting task 1: verified, planning calls 1 (15 tokens), execution calls 3 (45 tokens)
    counting task 2: verified, planning calls 1 (15 tokens), execution calls 3 (45 tokens)
    counting task 3: verified, planning calls 1 (15 tokens), execution calls 3 (45 tokens)

Then one background consolidation pass ran (the parts the worker's idle pass runs; the script calls
`consolidate.run_pass` as `tests/nervous/test_n22_skills_cycle.py` does):

    induce: 1 class, 1 skill induced; trials: 16 trials, the skill eligible; promote: 0 promoted (the owner promotes)

and the owner adopted it:

    $ nsf nervous promote ID
    Skill nk_32706f35ee1f7a010d27e482f1009863 is now in use (version 1).

The fourth task, "Count the lines that contain fig in words.txt and write the number into n.txt", got a plan from
the model and no step round: the active skill carried both steps.

    counting task 4: verified, planning calls 1 (15 tokens), execution calls 0 (0 tokens)

`n.txt` holds "3\n", the right count.

The report:

    Your Neuro agent did what was asked and checked the result another way: Count the lines that contain fig in words.txt and write the number into n.txt.
    What the final check read: the file n.txt holds the number of lines with “fig” that code counted when read back after the action.
    What was done: wrote n.txt.
    Nothing else in the place changed beyond what was done: it was listed before and after and compared.
    How to undo it: remove n.txt, which was made new.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "counted", "subject": "n.txt", "value": "fig"}], "episode": "ne_8518e180fdd2c60f115e820d44f001d5", "independent": true, "levels": ["cli"], "operations": ["wrote n.txt"], "outcome": "verified", "place_compared": true, "reason": null, "reflex": true, "skill": "nk_32706f35ee1f7a010d27e482f1009863", "steps": 2, "undo": [{"path": "n.txt", "undo": "remove_path"}]}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (lasting changes).
    Today: 4 action tasks, 24 operations; 8 checked another way and passed, 0 failed, 0 refused.
    Action tasks that ended today: 4 done and checked.
    Results by level so far (recent results weigh more): files through the command level: 8 operations, 8 passed, 0 failed.
    Skills: 1 in use, 0 waiting for you (nsf nervous skills), 0 being tried.
    Not tried enough yet in the places you allowed: 6 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 5dec1514-83e0-4234-b1cf-499d034790b6`:

    Task 5dec1514-83e0-4234-b1cf-499d034790b6 (completed): Count the lines that contain fig in words.txt and write the number into n.txt.
    Episode ne_8518e180fdd2c60f115e820d44f001d5 ran skill nk_32706f35ee1f7a010d27e482f1009863 without the model.
    Episode ne_8518e180fdd2c60f115e820d44f001d5 in files on your machine; what was asked allows at most lasting changes.
    First look: 2 things seen (percept 58d459960cd4e903).
    Step 1: wanted to discover 'words.txt'; acted through the command level (read_file, look only); expected 1 thing; 1 of 1 held; checked another way; looked again (percept 98c3341c227ac46c).
    Step 2: wanted to create 'n.txt'; acted through the command level (write_file, lasting changes); expected 1 thing; 1 of 1 held; checked another way; looked again (percept 087a22900f8fdd22).
    Outcome: done and checked (checked another way); 2 steps, 1 model call, 15 tokens, 0 recoveries, 0.0 s.
    What the final check read: the file n.txt holds the number of lines with “fig” that code counted when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): discover through the command level: 4 operations, 4 passed, 0 failed; create through the command level: 4 operations, 4 passed, 0 failed.
    No skill was made from this episode.
    The task's report says: Your Neuro agent did what was asked and checked the result another way: Count the lines that contain fig in words.txt and write the number into n.txt.
    No question was opened.

`--trace` (trimmed; the line with no phase before `done` stands where the event rows hold the `reflex` stage row):

    {"at":1800000250.0,"phase":"perceive",…all null…}
    {"at":1800000250.0,"phase":"understand",…all null…}
    {"at":1800000250.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"predict","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"act","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"verify","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"decide","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"predict","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"act","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"verify","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"verify","step":null,…,"channel":"independent",…}
    {"at":1800000250.0,"phase":null,…all null…}
    {"at":1800000250.0,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"persistent","ceiling_reason":"cue","disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"58d459960cd4e903fd0f9ab05ab5ab108132f2d32fd0f8813d5a4852f96fceda","entities":2,"ms":0,"phase":"perceive"}
    decision   {"goal":1,"intentions":2,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.9338}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":0,"op":"read_file","phase":"act","risk":"observe","step":1}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":1,"unexpected":0,"verdict":"pass"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":2,"theta":0.8633}
    stage      {"phase":"predict","predicates":1,"step":2}
    stage      {"ms":0,"op":"write_file","phase":"act","risk":"persistent","step":2}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":2,"unexpected":0,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"counted","subject":"n.txt","value":"fig"}],"evidence":["read_back"],"goal":"pass","phase":"verify","post":"pass"}
    stage      {"model_calls":1,"phase":"reflex","seconds":0.0,"skill":"nk_32706f35ee1f7a010d27e482f1009863","source_model_calls":4.0,"source_seconds":0.0,"source_tokens":60.0,"sources":2,"steps":2,"tokens":15}
    completed  {"episode":"ne_8518e180fdd2c60f115e820d44f001d5","outcome":"verified","reason":null}

Read it as: the skill's two steps (read the source, write the count as a derived content) each went through
`authority.decide` against the task's grant and plan, as a deliberate step does; the skill's `post` (the `counted`
relation) and the plan's goal were checked on the loop's one final check, a read-back authority decided, and the
task is `verified` on that, not on the skill's word. Planning and execution apart: the fourth task made 1 planning
call (15 tokens) and 0 execution calls; each source task made 1 planning call (15 tokens) and 3 execution calls (45
tokens). The planning cost is the same with or without the skill; the reflex removed the execution calls. The
`reflex` stage row's `model_calls` (1) is that planning call alone, and its `source_model_calls` (4.0) is planning
and execution together (1 + 3), so the two are not the same kind of figure and are not set against each other here.
This is the scripted model: it shows the cycle (induce, trial, the owner promotes, reflex, the independent check)
completing, not that your Neuro agent's model would gain anything.

What was found in the same lane about the time after a skill is retired (spec v1 N-f, `tests/nervous/
test_reflex_after_retirement.py`): once the owner retires the skill, the episodes it carried are no longer worked
examples or narratives for the next task (repaired at c0a2620e). The routing record counted their steps until lane
n2: retiring a skill now takes its reflex steps back out of the routing figures (`nervous/routing.py` `unlearn`,
4010379d), the count and the decayed points of each performed step, so the routes after retirement equal those of an
individual that never adopted it; the latency and token means stay, since a running mean cannot be taken back.
