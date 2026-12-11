# The nervous system: six real traces

Regenerated 2026-12-10 by lane N23. Each trace below is the output of the product's own code at `nervous-system`
184632c5 (lane N22 merged; this lane changed documents, the script below and one console sentence, none of which a
trace runs). Traces 1 to 5 were first produced at 59048ad9 and produced again at 184632c5, where they gave the same
lines but for the values that differ on every run (below); trace 6 needs lane N22 and was produced at 184632c5. All
were produced by

    python scripts/nervous_traces.py DIR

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
2 to 6 a line whose fields are all null but its phase is written `…all null…` (in trace 6 the null fields of the
step lines are written `…` too); the `nsf nervous grants` line is shown once per trace, and in trace 6 not at all
(the same folder grant as trace 1); trace 6 shows only its fourth task in full, and its consolidation pass's
record is said in words. Nothing else was edited.

What changed since the first version of this page (lane N16, at 159288ae): the final check's `verify` decision
event is now written once (lane N20); a refused task's report says what was refused and why, and its outcome is
`refused` with the refusal's word (lane S2b, lane N18); the final check reads the result back itself, through
operations authority decides and charges (ruling R-18, lane N20), so the operation counts are higher; `nsf nervous
status` says what is not tried enough yet (lane N19) and, with web access off, that actions do not need it (D-N7,
lane N21).

SPEC 16.4 also names a reflex run: trace 6, possible since lane N22 (a skill made from verified episodes whose write
is a derived content, tried, adopted by the owner, then run).

## 1. A files task, verified by a read-back

The owner allowed one folder up to lasting changes (`nsf nervous grant files <DIR>/one/workspace --up-to
persistent`) and asked in the console's ask box: "Rename notes.txt to ideas.txt in my workspace". Kind choice's rules
path made it an action ("it asks to do something in a place you allowed"); the worker ran it.

The report (what the console, Pocket and voice read):

    Your Neuro agent did what was asked and checked the result another way: Rename notes.txt to ideas.txt in my workspace.
    What the final check read: the file ideas.txt exists when read back after the action; the file notes.txt is gone when read back after the action.
    Changes that can be undone are listed under action.undo.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "file_exists", "subject": "ideas.txt", "value": null},
             {"evidence": "read_back", "p": "file_absent", "subject": "notes.txt", "value": null}], "episode": "ne_d3cc2353fd2cac21940386e72919bf69",
             "independent": true, "levels": ["cli"], "outcome": "verified", "reason": null, "reflex": false, "skill": null, "steps": 1,
             "undo": [{"from": "ideas.txt", "to": "notes.txt", "undo": "move_path"}]}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (lasting changes).
    Today: 1 action task, 4 operations; 1 checked and passed, 0 failed, 0 refused.
    Results by level so far (recent results weigh more): files through the command level: 1 operation, 1 passed, 0 failed.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 5 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain ceec90d4-d48f-4d5f-8acc-64427159a975`:

    Task ceec90d4-d48f-4d5f-8acc-64427159a975 (completed): Rename notes.txt to ideas.txt in my workspace.
    Episode ne_d3cc2353fd2cac21940386e72919bf69 in files on your machine; what was asked allows at most lasting changes.
    First look: 1 thing seen (percept 48bfb33aa1ce293b).
    Step 1: wanted to organize 'notes.txt'; acted through the command level (move_path, lasting changes); expected 2 things; 2 of 2 held; checked another way; looked again (percept 60d8da5316bbf41e).
    Outcome: done and checked (checked another way); 1 step, 3 model calls, 45 tokens, 0 recoveries, 0.0 s.
    What the final check read: the file ideas.txt exists when read back after the action; the file notes.txt is gone when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): organize through the command level: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    No question was opened.

`nsf nervous explain ceec90d4-… --trace` (trimmed as said above):

    {"at":1800000010.0,"phase":"perceive","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"understand","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"predict","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":2,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"act","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":"independent","failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"done","step":null,"level":null,"device":null,"op":null,"risk":null,"predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}

The event rows (`web_events`, kind and detail):

    submitted  {"budget":{"max_replans":1,"max_rounds":16,"max_seconds":300,"max_steps":30,"max_tokens":24000},"ceiling":"persistent","ceiling_reason":"cue",
                "choice":{"because":"asks_to_act","because_words":"it asks to do something in a place you allowed","by":"rules","mode":"act","rules_mode":"quick_lookup"},
                "disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"48bfb33aa1ce293b357da9e4293f1ad16d1716ff782e49531d094b5a5a2d4f31","entities":1,"ms":0,"phase":"perceive"}
    decision   {"goal":2,"intentions":1,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.632}
    stage      {"phase":"predict","predicates":2,"step":1}
    stage      {"ms":0,"op":"move_path","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":1,"unexpected":0,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"file_exists","subject":"ideas.txt","value":null},
                {"evidence":"read_back","p":"file_absent","subject":"notes.txt","value":null}],"evidence":["read_back","read_back"],"goal":"pass","phase":"verify"}
    completed  {"episode":"ne_d3cc2353fd2cac21940386e72919bf69","outcome":"verified","reason":null}

Afterwards the workspace holds `ideas.txt` only. Read it as: the objective allowed lasting changes (`ceiling`
persistent, from the cue "rename"); routing chose the command level; authority allowed `move_path` under the one
grant; two things were expected and both held on an independent read of the files; both goal predicates rest on a
read-back the loop made itself, so the task is `verified`. "4 operations" counts every operation authority decided
and charged: the first look, the move and the final check's own reads (ruling R-18). The verify decision event is
written once.

## 2. Done, not independently checked

The owner allowed one MCP server (the test fixture `mcp_echo_server.py`, copied into the individual's workspace;
`nsf nervous grant service echo --command 'python3 server.py' --tool-risk echo=persistent --up-to persistent`), and
the task "Save hello through the echo tool" was submitted with `mode="act"` from the console origin.

The report:

    Your Neuro agent acted on the request; done, not independently checked: Save hello through the echo tool.
    Nothing read the result back by another way: the check rests on the action's own answer, on the text that was written, or on what was already so.
    What the final check read: the answer's field echo is “hello” only by the action's own answer.

    action: {"channel": "same_channel", "checked": [{"evidence": "acknowledged", "p": "field_equals", "subject": "echo", "value": "hello"}],
             "episode": "ne_2d599754cda6f16f20910ba99c1c7f1d", "independent": false, "levels": ["api"], "outcome": "unverified", "reason": null,
             "reflex": false, "skill": null, "steps": 1, "undo": []}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the service echo (lasting changes).
    Today: 1 action task, 3 operations; 1 checked and passed, 0 failed, 0 refused.
    Results by level so far (recent results weigh more): service through a service's own interface: 1 operation, 1 passed, 0 failed.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 6 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain cf9f34b5-b7b5-49d7-be4f-1478c505faf7`:

    Task cf9f34b5-b7b5-49d7-be4f-1478c505faf7 (partial): Save hello through the echo tool.
    Episode ne_2d599754cda6f16f20910ba99c1c7f1d in service on your machine; what was asked allows at most sending things out of your machine.
    First look: 6 things seen (percept f769695dbec8ccff).
    Step 1: wanted to create 'echo tool'; acted through a service's own interface (mcp_call, lasting changes); expected 1 thing; 1 of 1 held; checked in the same place the action used; looked again (percept 4cfd6fa2064f4446); 3 unexpected changes.
    Outcome: done, not independently checked (checked in the same place the action used); 1 step, 3 model calls, 45 tokens, 0 recoveries, 0.0 s.
    What the final check read: the answer's field echo is “hello” only by the action's own answer.
    What the routing record holds now for these levels (recent results weigh more): create through a service's own interface: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    No question was opened.

`--trace` (trimmed):

    {"at":1800000010.0,"phase":"perceive",…all null…}
    {"at":1800000010.0,"phase":"understand",…all null…}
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
    stage      {"digest":"f769695dbec8ccff365b4cc89b2f4de6567fd2f7be7cff6ff06d78d710d344d5","entities":6,"ms":0,"phase":"perceive"}
    decision   {"goal":1,"intentions":1,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"api","phase":"decide","step":1,"theta":0.8574}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":0,"op":"mcp_call","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"same_channel","error":0.75,"failed":0,"phase":"verify","step":1,"unexpected":3,"verdict":"pass"}
    decision   {"channel":"same_channel","claims":[{"evidence":"acknowledged","p":"field_equals","subject":"echo","value":"hello"}],"evidence":["acknowledged"],"goal":"pass","phase":"verify"}
    partial    {"episode":"ne_2d599754cda6f16f20910ba99c1c7f1d","outcome":"unverified","reason":null}

Read it as: the only thing that says "hello" was saved is the tool's own answer to the call that saved it. The grant
declares no tool at `observe` that could read it back (ruling R-18 calls only such a tool), so no other operation read
it, and under ruling R-12 the task ends `partial`, with "done, not independently checked" in the first sentence. The
objective's ceiling is `outward` because it names the granted place ("echo") and an MCP server counts as a remote
place (ruling R-8); the operation itself was classed `persistent` by the owner's `tool_risks` and charged to that
grant. The status line still counts the step as "checked and passed": the step's own check passed in the same
channel; the task's outcome is what says it was not independently checked.

## 3. A refusal, with its question

The owner allowed the folder to be looked at only (`nsf nervous grant files <DIR>/three/workspace --up-to
observe`) and asked for the same rename in the console.

The report:

    Your Neuro agent did not do what was asked (Rename notes.txt to ideas.txt in my workspace) because the action went further than the permission allows. Nothing was changed.

    action: {"channel": "none", "checked": [], "episode": "ne_9083500924b6a7985961e9f7854600eb", "independent": false, "levels": [], "outcome": "refused",
             "reason": "risk_above_grant", "reflex": false, "skill": null, "steps": 1, "undo": []}

The question opened for the owner (scope `web:action:<task id>`):

    Your Neuro agent was asked to organize (<DIR>/three/workspace/notes.txt), which no grant allows (the action went further than the permission allows). Nothing was done. To allow that, run: nsf nervous grant ...

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (look only).
    Today: 1 action task, 3 operations; 0 checked and passed, 0 failed, 1 refused.
    Results by level: nothing has acted yet.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 5 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain db2e83bc-69ff-4ec4-a14e-e055f40f06eb`:

    Task db2e83bc-69ff-4ec4-a14e-e055f40f06eb (failed): Rename notes.txt to ideas.txt in my workspace.
    Episode ne_9083500924b6a7985961e9f7854600eb in files on your machine; what was asked allows at most lasting changes.
    First look: 1 thing seen (percept e15c03d77d1bbbe8).
    Step 1: wanted to organize 'notes.txt'; refused: the action went further than the permission allows; nothing was done.
    Outcome: refused, nothing was done, the action went further than the permission allows; 1 step, 4 model calls, 60 tokens, 0 recoveries, 0.0 s.
    Nothing was added to the routing record: no operation was performed.
    No skill was made from this episode.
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
    stage      {"digest":"e15c03d77d1bbbe80816d81005dd48c8470680af81ff0f87c7135a37dc7bcacb","entities":1,"ms":0,"phase":"perceive"}
    decision   {"goal":2,"intentions":1,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.3121}
    decision   {"phase":"decide","refused":"risk_above_grant","step":1}
    decision   {"channel":"same_channel","claims":[],"evidence":[],"goal":"fail","phase":"verify"}
    failed     {"episode":"ne_9083500924b6a7985961e9f7854600eb","outcome":"refused","reason":"risk_above_grant"}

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

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "text_contains", "subject": "status", "value": "Ordered 1 for Ada"}],
             "episode": "ne_2a10d763a3ebd57302eeb3ba09c999f8", "independent": true, "levels": ["structure"], "outcome": "verified", "reason": null,
             "reflex": false, "skill": null, "steps": 3, "undo": []}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the site 127.0.0.1:38557 (lasting changes).
    Web research is off. Actions do not need it: your Neuro agent still acts in the places you allowed (a site you allowed included), and an action never searches the web.
    Today: 1 action task, 5 operations; 3 checked and passed, 0 failed, 0 refused.
    Results by level so far (recent results weigh more): web through the page or window structure: 3 operations, 3 passed, 0 failed.
    Skills: none yet.
    Not tried enough yet in the places you allowed: 15 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 8b445a4e-d402-41e9-9347-833ab4660e85`:

    Task 8b445a4e-d402-41e9-9347-833ab4660e85 (completed): Open the order form, fill in your name with Ada and place order.
    Episode ne_2a10d763a3ebd57302eeb3ba09c999f8 in web on your machine; what was asked allows at most lasting changes.
    First look: 0 things seen (percept 5c64ee6f81f80880).
    Step 1: wanted to navigate 'order form'; acted through the page or window structure (navigate, changes that can be undone); expected 1 thing; 1 of 1 held; checked another way; looked again (percept f2e70564d8542d8f); 17 unexpected changes.
    Step 2: wanted to edit 'your name'; acted through the page or window structure (fill, changes that can be undone); expected 1 thing; 1 of 1 held; checked another way; looked again (percept 5f71f7cc8e3271a8).
    Step 3: wanted to create 'place order'; acted through the page or window structure (click, lasting changes); expected 1 thing; 1 of 1 held; checked another way; looked again (percept f436732295e4894e); 1 unexpected change.
    Outcome: done and checked (checked another way); 3 steps, 5 model calls, 75 tokens, 0 recoveries, 0.0 s.
    What the final check read: status shows “Ordered 1 for Ada” when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): navigate through the page or window structure: 1 operation, 1 passed, 0 failed; edit through the page or window structure: 1 operation, 1 passed, 0 failed; create through the page or window structure: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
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
    stage      {"digest":"5c64ee6f81f80880c3e0c8ef884f6687f5a228907b390ed11c299459f486e79a","entities":0,"ms":13,"phase":"perceive"}
    decision   {"goal":1,"intentions":3,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"structure","phase":"decide","step":1,"theta":null}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":211,"op":"navigate","phase":"act","risk":"reversible","step":1}
    stage      {"channel":"independent","error":0.9444,"failed":0,"phase":"verify","step":1,"unexpected":17,"verdict":"pass"}
    decision   {"device":"home","explored":false,"level":"structure","phase":"decide","step":2,"theta":null}
    stage      {"phase":"predict","predicates":1,"step":2}
    stage      {"ms":319,"op":"fill","phase":"act","risk":"reversible","step":2}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":2,"unexpected":0,"verdict":"pass"}
    decision   {"device":"home","explored":false,"level":"structure","phase":"decide","step":3,"theta":null}
    stage      {"phase":"predict","predicates":1,"step":3}
    stage      {"ms":287,"op":"click","phase":"act","risk":"persistent","step":3}
    stage      {"channel":"independent","error":0.5,"failed":0,"phase":"verify","step":3,"unexpected":1,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"text_contains","subject":"status","value":"Ordered 1 for Ada"}],"evidence":["read_back"],"goal":"pass","phase":"verify"}
    completed  {"episode":"ne_2a10d763a3ebd57302eeb3ba09c999f8","outcome":"verified","reason":null}

Read it as: with web access off, the action ran in the one place the owner allowed, a page on this machine's
loopback; the status page says research is off and that actions do not need it. Three steps through the page's
structure (go to it, fill the name field with the parameter "Ada" from the owner's words, press "Place order"), each
looked at again after acting; the goal predicate (the status line reads "Ordered 1 for Ada") rests on a fresh look,
so the task is `verified`. The first look saw nothing (no page was open yet); the navigate step's 17 unexpected
changes are the form's controls appearing. `theta` is null because routing was fixed for this trace. The submission
has no `choice` field: it was submitted with `mode="act"`, not through kind choice. A remote site was not tried: no
test or trace drives one.

## 5. A step on a device, routed by the owner's words

Two scratch individuals on this machine: A, the home, with its mesh listener on 127.0.0.1, and B, a device that
embodies A's agent through its own key and file (`tests/nervous/mesh/mesh_testkit.make_pair`, as
`tests/nervous/mesh/test_two_instances.py` builds them). Web access is off on A (a new individual's default). B
asked to enrol with the suggested name "my-pc" (the script calls the device's enrolment directly, as `nsf nervous
enrol LINE --label my-pc` on B would); the owner approved it under the name he chose:

    $ nsf nervous approve FINGERPRINT --label laptop
    laptop (it asked as my-pc): enrolled, key 941F-42F9-BFE1-D00A-3F2C-C956-4423-4CC9, asked 2026-12-11 01:41 UTC, last in touch never
    Approved. Your Neuro agent may now act on that device, within the grants you give that device.
    A grant names the device by its label; until one does, nothing is sent there.

B's own owner allowed its folder `<DIR>/five/b/work` up to lasting changes at the command level (the device's own
allow-list; the script calls the store function `nsf nervous mesh allow` writes through), B sent its advert, and
the owner granted that folder on the laptop:

    $ nsf nervous grant files <DIR>/five/b/work --up-to persistent --device laptop
    ng_ecbbb33b1bb4b57a5c7c880dc1c5dd53
    ng_ecbbb33b1bb4b57a5c7c880dc1c5dd53 the folder <DIR>/five/b/work (files), up to lasting changes, from console, cli, voice, pocket, pocket-voice, owner; 0 of 1000 operations today; no expiry

B then polled its home in a thread, and "Write hello from home into out.txt in the work folder on the laptop" was
submitted with `mode="act"` from the console origin. The objective names both the device's name ("laptop") and a
place of its live grant ("work"), so ruling R-14 routes it there. The home's request rows afterwards, in order:
`perceive` (the first look), `perform` (the write), `perceive`, `perceive` (the look after the act and the final
check's read), all `done`; `out.txt` on B holds "hello from home".

The report:

    Your Neuro agent did what was asked and checked the result another way: Write hello from home into out.txt in the work folder on the laptop.
    What the final check read: the file out.txt exists when read back after the action.
    Changes that can be undone are listed under action.undo.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "file_exists", "subject": "out.txt", "value": null}],
             "episode": "ne_bd1d51aaebbd0a147991747ac453ced4", "independent": true, "levels": ["cli"], "outcome": "verified", "reason": null,
             "reflex": false, "skill": null, "steps": 1, "undo": [{"path": "out.txt", "undo": "remove_path"}]}

`nsf nervous status` (at home):

    Your Neuro agent can act in 1 place you allowed: the folder work (lasting changes).
    Web research is off. Actions do not need it: your Neuro agent still acts in the places you allowed (a site you allowed included), and an action never searches the web.
    Today: 1 action task, 3 operations; 1 checked and passed, 0 failed, 0 refused.
    Results by level: nothing has acted yet.
    Skills: none yet.
    Devices: 1 enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain fa0e939b-dd24-4a02-b6f5-1c112c56fe35`:

    Task fa0e939b-dd24-4a02-b6f5-1c112c56fe35 (completed): Write hello from home into out.txt in the work folder on the laptop.
    Episode ne_bd1d51aaebbd0a147991747ac453ced4 in files on device c665c16a51d96ca4; what was asked allows at most sending things out of your machine.
    First look: 0 things seen (percept af22ac2bbfc3c9d4).
    Step 1: wanted to create 'out.txt'; acted through the command level (write_file, lasting changes); expected 1 thing; 1 of 1 held; checked another way; looked again (percept 9f76c6cf1e95f04e).
    Outcome: done and checked (checked another way); 1 step, 3 model calls, 45 tokens, 0 recoveries, 0.3 s.
    What the final check read: the file out.txt exists when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): create through the command level: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    No question was opened.

`--trace` (trimmed; the real clock):

    {"at":1796953283.8762138,"phase":"perceive",…all null…}
    {"at":1796953283.8791778,"phase":"understand",…all null…}
    {"at":1796953283.8820767,"phase":"decide","step":1,"level":"cli","device":"c665c16a51d96ca4","op":"write_file","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1796953283.8857288,"phase":"predict","step":1,"level":"cli","device":"c665c16a51d96ca4","op":"write_file","risk":"persistent","predicates":1,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1796953283.9400105,"phase":"act","step":1,"level":"cli","device":"c665c16a51d96ca4","op":"write_file","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1796953284.0483303,"phase":"verify","step":1,"level":"cli","device":"c665c16a51d96ca4","op":"write_file","risk":"persistent","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1796953284.157227,"phase":"verify","step":null,…,"channel":"independent",…}
    {"at":1796953284.1641312,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"outward","ceiling_reason":"cue_and_granted_place","disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"af22ac2bbfc3c9d40039425f3a7891d2d8a54c24590c9bd5010a64f0eae30b1f","entities":0,"ms":0,"phase":"perceive"}
    decision   {"goal":1,"intentions":1,"phase":"understand"}
    decision   {"device":"c665c16a51d96ca4","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.7039}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":51,"op":"write_file","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":1,"unexpected":0,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"file_exists","subject":"out.txt","value":null}],"evidence":["read_back"],"goal":"pass","phase":"verify"}
    completed  {"episode":"ne_bd1d51aaebbd0a147991747ac453ced4","outcome":"verified","reason":null}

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

(Produced at 184632c5. Its report block below still says `"reflex": false, "skill": null`; that was a defect, fixed
after this trace was made (ea60d5ce): the report of a task a skill carried now says `"reflex": true` and names the skill.)

One folder allowed up to lasting changes, as in trace 1. Three counting tasks were submitted with `mode="act"` from
the console origin, each "Count the lines that contain W in SRC and write the number into OUT" (W apple, pear,
plum), the source holding five lines of which three contain W. In each the scripted model planned, read the source,
then asked for the write's content as a derived value `{"derived": "counted:W"}`: the product's code counted the
lines (ruling R-19, lane N22); the model wrote no number. Each ended `verified` on the loop's own read-back, with
4 model calls (the plan and three step rounds). Then one background consolidation pass ran (the parts the worker's
idle pass runs; the script calls `consolidate.run_pass` as `tests/nervous/test_n22_skills_cycle.py` does):

    induce: 1 class, 1 skill induced; trials: 16 trials, the skill eligible; promote: 0 promoted (the owner promotes)

and the owner adopted it:

    $ nsf nervous promote ID
    Skill nk_44f2271cabf30a173bbfa7f80841ad43 is now in use (version 1).

The fourth task, "Count the lines that contain fig in words.txt and write the number into n.txt", got a plan from
the model (1 model call) and no step round: the active skill carried both steps. `n.txt` holds "3\n", the right
count.

The report:

    Your Neuro agent did what was asked and checked the result another way: Count the lines that contain fig in words.txt and write the number into n.txt.
    What the final check read: the file n.txt holds the number of lines with “fig” that code counted when read back after the action.
    Changes that can be undone are listed under action.undo.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "counted", "subject": "n.txt", "value": "fig"}],
             "episode": "ne_e636cf7e27a6f5ca75fcf53c596e1915", "independent": true, "levels": ["cli"], "outcome": "verified", "reason": null,
             "reflex": false, "skill": null, "steps": 2, "undo": [{"path": "n.txt", "undo": "remove_path"}]}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (lasting changes).
    Today: 4 action tasks, 24 operations; 8 checked and passed, 0 failed, 0 refused.
    Results by level so far (recent results weigh more): files through the command level: 8 operations, 8 passed, 0 failed.
    Skills: 1 in use, 0 waiting for you (nsf nervous skills), 0 being tried.
    Not tried enough yet in the places you allowed: 6 things (`nsf nervous status --json` lists them); nothing is practised while night operations is 0.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 1173b73c-e3ee-4b86-8789-78ef5ff548b3`:

    Task 1173b73c-e3ee-4b86-8789-78ef5ff548b3 (completed): Count the lines that contain fig in words.txt and write the number into n.txt.
    Episode ne_e636cf7e27a6f5ca75fcf53c596e1915 ran skill nk_44f2271cabf30a173bbfa7f80841ad43 without the model.
    Episode ne_e636cf7e27a6f5ca75fcf53c596e1915 in files on your machine; what was asked allows at most lasting changes.
    First look: 2 things seen (percept 99f49eaa006078fd).
    Step 1: wanted to discover 'words.txt'; acted through the command level (read_file, look only); expected 1 thing; 1 of 1 held; checked another way; looked again (percept e61b51b3e497d599).
    Step 2: wanted to create 'n.txt'; acted through the command level (write_file, lasting changes); expected 1 thing; 1 of 1 held; checked another way; looked again (percept 451bafb9f4b721e6).
    Outcome: done and checked (checked another way); 2 steps, 1 model call, 15 tokens, 0 recoveries, 0.0 s.
    What the final check read: the file n.txt holds the number of lines with “fig” that code counted when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): discover through the command level: 4 operations, 4 passed, 0 failed; create through the command level: 4 operations, 4 passed, 0 failed.
    No skill was made from this episode.
    No question was opened.

`--trace` (trimmed; the tests' fixed clock):

    {"at":1800000250.0,"phase":"perceive",…all null…}
    {"at":1800000250.0,"phase":"understand",…all null…}
    {"at":1800000250.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe",…}
    {"at":1800000250.0,"phase":"predict","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe","predicates":1,…}
    {"at":1800000250.0,"phase":"act","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe",…}
    {"at":1800000250.0,"phase":"verify","step":1,"level":"cli","device":"home","op":"read_file","risk":"observe","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"decide","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent",…}
    {"at":1800000250.0,"phase":"predict","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent","predicates":1,…}
    {"at":1800000250.0,"phase":"act","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent",…}
    {"at":1800000250.0,"phase":"verify","step":2,"level":"cli","device":"home","op":"write_file","risk":"persistent","predicates":null,"verdict":"pass","channel":"independent","failed":0,"unexpected":0,"error":null,"rung":null}
    {"at":1800000250.0,"phase":"verify","step":null,…,"channel":"independent",…}
    {"at":1800000250.0,"phase":null,…all null…}
    {"at":1800000250.0,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"persistent","ceiling_reason":"cue","disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"99f49eaa006078fda287e6240f523ce47afee79ea3a13132f74002df3e9ff61c","entities":2,"ms":0,"phase":"perceive"}
    decision   {"goal":1,"intentions":2,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.6567}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":0,"op":"read_file","phase":"act","risk":"observe","step":1}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":1,"unexpected":0,"verdict":"pass"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":2,"theta":0.939}
    stage      {"phase":"predict","predicates":1,"step":2}
    stage      {"ms":0,"op":"write_file","phase":"act","risk":"persistent","step":2}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":2,"unexpected":0,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"counted","subject":"n.txt","value":"fig"}],"evidence":["read_back"],"goal":"pass","phase":"verify","post":"pass"}
    stage      {"model_calls":1,"phase":"reflex","seconds":0.0,"skill":"nk_44f2271cabf30a173bbfa7f80841ad43","source_model_calls":4.0,"source_seconds":0.0,"source_tokens":60.0,"sources":2,"steps":2,"tokens":15}
    completed  {"episode":"ne_e636cf7e27a6f5ca75fcf53c596e1915","outcome":"verified","reason":null}

Read it as: the skill's two steps (read the source, write the count as a derived content) each went through
`authority.decide` against the task's grant and plan, as a deliberate step does; the skill's `post` (the `counted`
relation) and the plan's goal were checked on the loop's one final check, a read-back authority decided, and the
task is `verified` on that, not on the skill's word. The `reflex` stage row puts the run beside its sources: 1 model
call and 15 tokens against 4 calls and 60 tokens on average for the episodes the skill came from. This is the
scripted model: it shows the cycle (induce, trial, the owner promotes, reflex, the independent check) completing,
not that your Neuro agent's model would gain anything. One thing this trace also shows, as built at 184632c5: the
report's action block says `"reflex": false, "skill": null` for this task, while `explain` and the `reflex` stage
row say a skill ran it.
