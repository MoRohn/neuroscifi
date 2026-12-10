# The nervous system: three real traces

Written 2026-12-10 by lane N16. Each trace below is the output of the product's own code at `nervous-system`
159288ae (with this lane's documents only on top), produced by

    python scripts/nervous_traces.py DIR

run under a scratch `HOME` (never the owner's) with a working bubblewrap sandbox. **The model was scripted**: every
model call was answered by `tests/nervous/nervous_loopkit.Scripted`, the stand-in the tests use (a fixed plan, then
fixed tool calls that read the handle from the percept they were shown). So these traces show the machinery around
the model (intake, authority, the levels, verification, the report and the readers), not what your Neuro agent's
model would decide. The clock is the tests' fixed clock (instant 1800000010, 2027-01-15 08:00 UTC). Task, episode
and grant ids and the routing draw `theta` differ on every run; everything else repeats.

What was trimmed: the scratch folder's path is shown as `<DIR>`; the first three lines of each `--trace` (the
`submitted`, claim and `started` events, which carry no phase and print as all-null lines) are left out; the
`nsf nervous grants` line is shown once. Nothing else was edited.

SPEC 16.4 named three other traces (a two-step web form, a reflex run, a delegated step). They were not produced
here: no skill was ever active in any run, so there is no real reflex to show, and a delegated step needs the
two-instance setup of the mesh tests. Their tests exist (`tests/nervous/test_end_to_end.py`,
`tests/nervous/test_reflex.py`, `tests/nervous/mesh/test_two_instances.py`).

## 1. A files task, verified by a read-back

The owner allowed one folder up to lasting changes (`nsf nervous grant files <DIR>/one/workspace --up-to
persistent`) and asked in the console's ask box: "Rename notes.txt to ideas.txt in my workspace". Kind choice's rules
path made it an action ("it asks to do something in a place you allowed"); the worker ran it.

The report (what the console, Pocket and voice read):

    Your Neuro agent did what was asked and checked the result another way: Rename notes.txt to ideas.txt in my workspace.
    What the final check read: the file ideas.txt exists when read back after the action; the file notes.txt is gone when read back after the action.
    Changes that can be undone are listed under action.undo.

    action: {"channel": "independent", "checked": [{"evidence": "read_back", "p": "file_exists", "subject": "ideas.txt", "value": null},
             {"evidence": "read_back", "p": "file_absent", "subject": "notes.txt", "value": null}], "episode": "ne_7268f6c83f20bd8eb23824c244eede5d",
             "independent": true, "levels": ["cli"], "outcome": "verified", "reason": null, "reflex": false, "skill": null, "steps": 1,
             "undo": [{"from": "ideas.txt", "to": "notes.txt", "undo": "move_path"}]}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (lasting changes).
    Today: 1 action task, 2 operations; 1 checked and passed, 0 failed, 0 refused.
    Results by level so far (recent results weigh more): files through the command level: 1 operation, 1 passed, 0 failed.
    Skills: none yet.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 013393b6-6bb5-4212-8e24-2fd45661235b`:

    Task 013393b6-6bb5-4212-8e24-2fd45661235b (completed): Rename notes.txt to ideas.txt in my workspace.
    Episode ne_7268f6c83f20bd8eb23824c244eede5d in files on your machine; what was asked allows at most lasting changes.
    First look: 1 thing seen (percept e8ca7aabcf00f3c1).
    Step 1: wanted to organize 'notes.txt'; acted through the command level (move_path, lasting changes); expected 2 things; 2 of 2 held; checked another way; looked again (percept 87dda42a1d5708c3).
    Outcome: done and checked (checked another way); 1 step, 3 model calls, 45 tokens, 0 recoveries, 0.0 s.
    What the final check read: the file ideas.txt exists when read back after the action; the file notes.txt is gone when read back after the action.
    What the routing record holds now for these levels (recent results weigh more): organize through the command level: 1 operation, 1 passed, 0 failed.
    No skill was made from this episode.
    No question was opened.

`nsf nervous explain 013393b6-… --trace` (trimmed as said above):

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
    stage      {"digest":"e8ca7aabcf00f3c13f435e2cd0e7b1b2f1b9f32718fe266801e2b02f722d80af","entities":1,"ms":0,"phase":"perceive"}
    decision   {"goal":2,"intentions":1,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.616}
    stage      {"phase":"predict","predicates":2,"step":1}
    stage      {"ms":0,"op":"move_path","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"independent","error":0.0,"failed":0,"phase":"verify","step":1,"unexpected":0,"verdict":"pass"}
    decision   {"channel":"independent","claims":[{"evidence":"read_back","p":"file_exists","subject":"ideas.txt","value":null},
                {"evidence":"read_back","p":"file_absent","subject":"notes.txt","value":null}],"evidence":["read_back","read_back"],"goal":"pass","phase":"verify"}
    completed  {"episode":"ne_7268f6c83f20bd8eb23824c244eede5d","outcome":"verified","reason":null}

Afterwards the workspace holds `ideas.txt` only. Read it as: the objective allowed lasting changes (`ceiling`
persistent, from the cue "rename"); routing chose the command level; authority allowed `move_path` under the one
grant; two things were expected and both held on an independent read of the files; both goal predicates rest on a
read-back, so the task is `verified`. "2 operations" counts the first look and the move.

## 2. Done, not independently checked

The owner allowed one MCP server (the test fixture `mcp_echo_server.py`, copied into the individual's workspace;
`nsf nervous grant service echo --command 'python3 server.py' --tool-risk echo=persistent --up-to persistent`), and
the task "Save hello through the echo tool" was submitted with `mode="act"` from the console origin.

The report:

    Your Neuro agent acted on the request; done, not independently checked: Save hello through the echo tool.
    Nothing read the result back by another way: the check rests on the action's own answer, on the text that was written, or on what was already so.
    What the final check read: the answer's field echo is “hello” only by the action's own answer.

    action: {"channel": "same_channel", "checked": [{"evidence": "acknowledged", "p": "field_equals", "subject": "echo", "value": "hello"}],
             "episode": "ne_f74c2c5c66a7c77c63d85f6d94333ee5", "independent": false, "levels": ["api"], "outcome": "unverified", "reason": null,
             "reflex": false, "skill": null, "steps": 1, "undo": []}

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the service echo (lasting changes).
    Today: 1 action task, 2 operations; 1 checked and passed, 0 failed, 0 refused.
    Results by level so far (recent results weigh more): service through a service's own interface: 1 operation, 1 passed, 0 failed.
    Skills: none yet.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain d09e40f2-5142-4e77-ac80-5e10b47ce7ae`:

    Task d09e40f2-5142-4e77-ac80-5e10b47ce7ae (partial): Save hello through the echo tool.
    Episode ne_f74c2c5c66a7c77c63d85f6d94333ee5 in service on your machine; what was asked allows at most sending things out of your machine.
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
    decision   {"device":"home","explored":false,"level":"api","phase":"decide","step":1,"theta":0.8996}
    stage      {"phase":"predict","predicates":1,"step":1}
    stage      {"ms":0,"op":"mcp_call","phase":"act","risk":"persistent","step":1}
    stage      {"channel":"same_channel","error":0.75,"failed":0,"phase":"verify","step":1,"unexpected":3,"verdict":"pass"}
    decision   {"channel":"same_channel","claims":[{"evidence":"acknowledged","p":"field_equals","subject":"echo","value":"hello"}],"evidence":["acknowledged"],"goal":"pass","phase":"verify"}
    partial    {"episode":"ne_f74c2c5c66a7c77c63d85f6d94333ee5","outcome":"unverified","reason":null}

Read it as: the only thing that says "hello" was saved is the tool's own answer to the call that saved it; no other
operation read it back, so under ruling R-12 the task ends `partial`, with "done, not independently checked" in the
first sentence. The objective's ceiling is `outward` because it names the granted place ("echo") and an MCP server
counts as a remote place (ruling R-8); the operation itself was classed `persistent` by the owner's `tool_risks`
and charged to that grant. The status line still counts the step as "checked and passed": the step's own check
passed in the same channel; the task's outcome is what says it was not independently checked.

## 3. A refusal, with its question

The owner allowed the folder to be looked at only (`nsf nervous grant files <DIR>/three/workspace --up-to
observe`) and asked for the same rename in the console.

The report:

    Your Neuro agent could not finish the task (the result did not pass the final check): Rename notes.txt to ideas.txt in my workspace.

    action: {"channel": "none", "checked": [], "episode": "ne_3d06131f6a0c41d97d4b356bc45530d2", "independent": false, "levels": [], "outcome": "failed",
             "reason": null, "reflex": false, "skill": null, "steps": 1, "undo": []}

The question opened for the owner (scope `web:action:<task id>`):

    Your Neuro agent was asked to organize (<DIR>/three/workspace/notes.txt), which no grant allows (the action went further than the permission allows). Nothing was done. To allow that, run: nsf nervous grant ...

`nsf nervous status`:

    Your Neuro agent can act in 1 place you allowed: the folder workspace (look only).
    Today: 1 action task, 1 operation; 0 checked and passed, 0 failed, 1 refused.
    Results by level: nothing has acted yet.
    Skills: none yet.
    Devices: none enrolled besides your machine.
    What each level can do on your machine right now: nsf nervous probe.

`nsf nervous explain 117127f9-c53f-44a5-a70c-39b0dd7aae9a`:

    Task 117127f9-c53f-44a5-a70c-39b0dd7aae9a (failed): Rename notes.txt to ideas.txt in my workspace.
    Episode ne_3d06131f6a0c41d97d4b356bc45530d2 in files on your machine; what was asked allows at most lasting changes.
    First look: 1 thing seen (percept e4df60f3b8f40936).
    Step 1: wanted to organize 'notes.txt'; refused: the action went further than the permission allows; nothing was done.
    Outcome: not done; 1 step, 4 model calls, 60 tokens, 0 recoveries, 0.0 s.
    Nothing was added to the routing record: no operation was performed.
    No skill was made from this episode.
    Question #1 is open for you (since 2027-01-15 08:00 UTC).

`--trace` (trimmed):

    {"at":1800000010.0,"phase":"perceive",…all null…}
    {"at":1800000010.0,"phase":"understand",…all null…}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"decide","step":1,"level":"cli","device":"home","op":"move_path","risk":"persistent","predicates":null,"verdict":null,"channel":null,"failed":null,"unexpected":null,"error":null,"rung":null}
    {"at":1800000010.0,"phase":"verify","step":null,…,"channel":"same_channel",…}
    {"at":1800000010.0,"phase":"verify","step":null,…,"channel":"same_channel",…}
    {"at":1800000010.0,"phase":"done",…all null…}

The event rows:

    submitted  {"budget":{…as in trace 1…},"ceiling":"persistent","ceiling_reason":"cue","choice":{…as in trace 1…},"disclosure_authorized":false,"mode":"act","origin":"console","proposed":false}
    decision   {"claimed":true,"recovered_lease":false}
    started    {"holder":"nsf-test","phase":null,"step":null}
    stage      {"digest":"e4df60f3b8f4093611976c880762cdb3f61cf4b298cba2340653dfa092245cc0","entities":1,"ms":0,"phase":"perceive"}
    decision   {"goal":2,"intentions":1,"phase":"understand"}
    decision   {"device":"home","explored":false,"level":"cli","phase":"decide","step":1,"theta":0.5517}
    decision   {"phase":"decide","refused":"risk_above_grant","step":1}
    decision   {"channel":"same_channel","claims":[],"evidence":[],"goal":"fail","phase":"verify"}
    decision   {"channel":"same_channel","claims":[],"evidence":[],"goal":"fail","phase":"verify"}
    failed     {"episode":"ne_3d06131f6a0c41d97d4b356bc45530d2","outcome":"failed","reason":null}

Afterwards the workspace still holds `notes.txt` only. Read it as: the objective allowed lasting changes, but the
only grant allowed looking; authority refused the move with `risk_above_grant`, nothing was performed, and one
question says what would allow it.

What this trace also shows, as it is at 159288ae: the report's sentence says "the result did not pass the final
check" rather than that a step was refused, and the episode's and the end event's `reason` is null (being changed:
see STATUS). The final check's `verify` decision event is written twice; this lane found that and did not trace its
cause (listed in STATUS). The refusal itself is recorded on the step and is what `explain` and `status` show.
