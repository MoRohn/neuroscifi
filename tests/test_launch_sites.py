"""Every place product code starts a thread, a timer, a process, a server loop or a waiting loop is classified here
(OMNIMIND lane S; audit-cognition hazard 5, audit-runtime H10).

tests/webcortex/test_background.py finds the launches of the research entry points. This scan is wider: it finds every
call that starts concurrent or repeated work, whatever it runs, and requires each to be in SITES with one of three
classes and a one-line reason:

  registered  runs without being asked, and is a background.py activity (or RUNNER) that the owner's quiet switch
              governs (background.allowed) or that is registered as maintenance or delivery
  request     lives inside one request or call (the owner's, or a registered activity's) and ends with it
  owner       started by an owner's command (nsf start, nsf console, nsf pocket serve, a selftest, a benchmark)

A new site that is not in SITES fails the test, and so does an entry whose site is gone or whose count changed.
"""
import ast
from collections import Counter
from pathlib import Path

from neuroscifi import background

SRC = Path(__file__).resolve().parents[1] / "src" / "neuroscifi"
CLASSES = ("registered", "request", "owner")
# module -> {attribute: kind}
STARTERS = {
    "threading": {"Thread": "thread", "Timer": "timer"},
    "_thread": {"start_new_thread": "thread"},
    "subprocess": {n: "process" for n in ("Popen", "run", "call", "check_call", "check_output", "getoutput",
                                          "getstatusoutput")},
    "os": {n: "process" for n in ("fork", "forkpty", "system", "popen", "posix_spawn", "posix_spawnp", "spawnv",
                                  "spawnve", "spawnvp", "spawnl", "spawnlp", "execv", "execve", "execvp", "execvpe",
                                  "execl", "execlp")},
    "multiprocessing": {"Process": "process", "Pool": "process"},
    "concurrent.futures": {"ThreadPoolExecutor": "executor", "ProcessPoolExecutor": "executor"},
    "asyncio": {"create_subprocess_exec": "process", "create_subprocess_shell": "process", "run": "loop"},
    "signal": {"setitimer": "timer", "alarm": "timer"},
    "sched": {"scheduler": "loop"},
}
WAITS = {"sleep", "wait", "select", "poll", "serve_forever"}


def launch_sites(tree, module):
    """Counter of (module:qualname, kind) for every launch in `tree`: a thread, timer, process, executor or
    serve_forever call, a class derived from Thread or Process, and a while loop that waits (sleep, wait, select,
    poll) in its test or body."""
    aliases = {}           # local name -> module for `import x as y`
    names = {}             # local name -> (module, attribute) for `from x import y as z`
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                if a.name in STARTERS:
                    aliases[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
                if a.name == "concurrent.futures" and a.asname:
                    aliases[a.asname] = "concurrent.futures"
        elif isinstance(node, ast.ImportFrom) and node.module in STARTERS:
            for a in node.names:
                if a.name in STARTERS[node.module]:
                    names[a.asname or a.name] = (node.module, a.name)
        elif isinstance(node, ast.ImportFrom) and node.module == "concurrent":
            for a in node.names:
                if a.name == "futures":
                    aliases[a.asname or "futures"] = "concurrent.futures"

    def kind_of(func):
        if isinstance(func, ast.Name) and func.id in names:
            mod, attr = names[func.id]
            return STARTERS[mod][attr]
        if isinstance(func, ast.Attribute):
            if func.attr == "serve_forever":
                return "server"
            base = func.value
            if isinstance(base, ast.Name):
                mod = aliases.get(base.id, base.id if base.id in STARTERS else None)
            elif isinstance(base, ast.Attribute) and isinstance(base.value, ast.Name):
                mod = f"{base.value.id}.{base.attr}"
                mod = mod if mod in STARTERS else None
            else:
                mod = None
            if mod in STARTERS and func.attr in STARTERS[mod]:
                return STARTERS[mod][func.attr]
        return None

    def waits(node):
        for n in ast.walk(node):
            if isinstance(n, ast.Call):
                f = n.func
                if (f.attr if isinstance(f, ast.Attribute) else getattr(f, "id", None)) in WAITS:
                    return True
        return False

    found = Counter()

    def visit(node, scope):
        for child in ast.iter_child_nodes(node):
            inner = scope
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                inner = f"{scope}.{child.name}" if scope else child.name
                if isinstance(child, ast.ClassDef) and any(
                        kind_of(ast.Attribute(value=b.value, attr=b.attr) if isinstance(b, ast.Attribute) else b)
                        in ("thread", "process") for b in child.bases):
                    found[(f"{module}:{inner}", "thread subclass")] += 1
            if isinstance(child, ast.Call):
                kind = kind_of(child.func)
                if kind:
                    found[(f"{module}:{scope}", kind)] += 1
            if isinstance(child, (ast.While, ast.AsyncFor)) and waits(child):
                found[(f"{module}:{scope}", "loop")] += 1
            visit(child, inner)
    visit(tree, "")
    return found


# (site, kind) -> (count, class, reason)
SITES = {
    # ---- registered: runs without being asked; background.py names it ---------------------------------------------
    ("neuroscifi.console.server:ConsoleServer.__init__", "thread"):
        (1, "registered", "the embedded research worker of `nsf console --web-worker` (RUNNER ConsoleServer._work)"),
    ("neuroscifi.console.artifacts:make", "thread"):
        (1, "owner", "the console's Make (ADR-079): lane P's pipeline for the owner's click, one at a time, bounded by "
                     "its own budgets; ends with the production"),
    ("neuroscifi.console.server:ConsoleServer._work", "loop"):
        (1, "registered", "that worker's restart loop around scheduler.work (RUNNER; each claim asks allowed())"),
    ("neuroscifi.webcortex.scheduler:work", "thread"):
        (1, "registered", "the worker's heartbeat thread (activity worker.heartbeat)"),
    ("neuroscifi.webcortex.scheduler:work.beat", "loop"):
        (1, "registered", "the heartbeat's 10 s loop (activity worker.heartbeat)"),
    ("neuroscifi.webcortex.scheduler:work", "loop"):
        (1, "registered", "the worker's claim loop (activities worker.claim_background, worker.idle_investigation)"),
    ("neuroscifi.pocket.server:main", "thread"):
        (2, "registered", "the bridge's upkeep and push threads (activities pocket.upkeep, pocket.push)"),
    ("neuroscifi.pocket.server:main.upkeep", "loop"):
        (1, "registered", "expiring Pocket pairing records every 60 s (activity pocket.upkeep)"),
    ("neuroscifi.pocket.push:Push.run", "loop"):
        (1, "registered", "delivering queued Web Push notices (activity pocket.push)"),
    ("neuroscifi.resources.idle:serve_wake_requests", "loop"):
        (1, "registered", "the wake path unit's service loop (activity resources.wake)"),
    ("neuroscifi.resources.idle:_Load", "thread subclass"):
        (1, "request", "one on-demand reload a waiting call asked for (Idle.load); ends when the service is up"),
    # ---- request: lives inside one request or call ----------------------------------------------------------------
    ("neuroscifi.presence.activity:_publish", "timer"):
        (1, "request", "re-publishes a running call's activity row for Presence while that call runs; numbers only"),
    ("neuroscifi.inference.gateway:Gateway._open", "timer"):
        (1, "request", "the whole-call deadline watchdog of one model request"),
    ("neuroscifi.inference.gateway:Gateway._call", "loop"):
        (1, "request", "bounded retries with back-off of one model request"),
    ("neuroscifi.pocket.push:_resolve", "thread"):
        (1, "request", "one DNS lookup with a deadline for one push delivery"),
    ("neuroscifi.pocket.server:PocketServer.process_request", "thread"):
        (1, "request", "one thread per Pocket connection, ends with it"),
    ("neuroscifi.pocket.server:open_control", "thread"):
        (1, "request", "the bridge's local control socket, answering the owner's `nsf pocket` commands"),
    ("neuroscifi.pocket.server:open_control.serve", "loop"):
        (1, "request", "the control socket's accept loop: waits 0.1 s after a failed accept, ends when the socket is closed"),
    ("neuroscifi.presence.expression:propose", "loop"):
        (1, "request", "waiting, bounded by the request's deadline, for the same composition already being made"),
    ("neuroscifi.presence.routes:console_state", "loop"):
        (1, "request", "one long poll of the Presence state, bounded by its wait"),
    ("neuroscifi.resources.idle:Idle.load", "loop"):
        (1, "request", "waiting, bounded, for a reload one call needs"),
    ("neuroscifi.resources.idle:_flock_until", "loop"):
        (1, "request", "waiting, bounded, for a lock one call needs"),
    ("neuroscifi.resources.idle:_requested_load", "loop"):
        (1, "request", "waiting, bounded, for the wake unit to load a service one call asked for"),
    ("neuroscifi.resources.idle:_run", "process"):
        (1, "request", "one docker/systemctl/run.sh command of a reload or unload, with a timeout"),
    ("neuroscifi.resources.idle:_spawn_load", "process"):
        (1, "request", "the reload a waiting call asked for (start command of a model service)"),
    ("neuroscifi.resources.idle:wake", "thread"):
        (1, "request", "reloads a service a voice session or call is about to use"),
    ("neuroscifi.resources.monitor:_run", "process"):
        (1, "request", "one read-only system query (nvidia-smi, docker ps) for `nsf resources`, with a timeout"),
    ("neuroscifi.machine.facts:run", "process"):
        (1, "request", "one read-only fact query of the machine layer (nvidia-smi, sysctl), with a timeout"),
    ("neuroscifi.machine.darwin.listeners:_run", "process"):
        (1, "request", "one read-only lsof of a port's listeners on a Mac before a key is sent, with a timeout"),
    ("neuroscifi.resources.policy:background_model_slot", "loop"):
        (1, "request", "waiting, bounded by a deadline, for a model slot one background call needs"),
    ("neuroscifi.voice.hub:VoiceHub._write_later", "thread"):
        (1, "request", "the voice session's single writer thread; ends when the session closes"),
    ("neuroscifi.voice.hub:VoiceHub.audio", "thread"):
        (1, "request", "one live reading of the words being said, at most one at a time; ends with the recognizer's answer"),
    ("neuroscifi.voice.hub:VoiceHub._resume_follow", "thread"):
        (1, "request", "following research the owner asked about by voice, resumed with the owner's session"),
    ("neuroscifi.voice.hub:VoiceHub._final.persist", "thread"):
        (1, "request", "answering one final utterance of the owner's session"),
    ("neuroscifi.voice.hub:VoiceHub.text", "thread"):
        (1, "request", "answering one typed message of the owner's session"),
    ("neuroscifi.voice.hub:VoiceHub._deliver", "thread"):
        (2, "request", "speaking one reply, or following the research it promised, in the owner's session"),
    ("neuroscifi.voice.hub:VoiceHub._follow_task", "loop"):
        (1, "request", "following one task the owner asked about, bounded by FOLLOW_MAX"),
    ("neuroscifi.voice.hub:VoiceHub._rewrite_checkpoints", "thread"):
        (1, "request", "rewriting the archives the owner's forget made stale (activity instance.checkpoint)"),
    ("neuroscifi.voice.hub:VoiceHub.events", "loop"):
        (2, "request", "one long poll of a session's events: the wait for a newer event, and the wait again when a "
                       "forget dropped every newer one (review 6 H-1); both end at the poll's deadline (at most "
                       "EVENT_WAIT_MAX seconds), when the hub closes or the session ends"),
    ("neuroscifi.voice.hub:VoiceHub.speech", "loop"):
        (1, "request", "one long poll for synthesized audio, bounded by its wait"),
    ("neuroscifi.webcortex.browser:_descendants", "process"):
        (1, "request", "a bounded macOS ps snapshot for browser teardown when procfs is unavailable"),
    ("neuroscifi.webcortex.providers.openwebsearch:_mac_ps", "process"):
        (1, "request", "a bounded ps call to confirm the search daemon identity on macOS"),
    ("neuroscifi.webcortex.providers.openwebsearch:_mac_listeners", "process"):
        (1, "request", "a bounded lsof call to attribute the search daemon socket on macOS"),
    ("neuroscifi.webcortex.browser:BrowserRenderer.render", "thread"):
        (1, "request", "one page render of a research task, with a deadline"),
    ("neuroscifi.webcortex.kind_choice:choose", "thread"):
        (1, "request", "the local model's choice of a submitted question's kind (kind_choice.WAIT, at most 2.5 s): the "
                       "caller is released at the limit; the abandoned thread ends when the gateway's own request "
                       "ends, which can be up to its 15 s when the model's name must be asked for, holding one "
                       "socket and the idle policy's in-use mark meanwhile; its late ledger row is written, its "
                       "answer never read"),
    ("neuroscifi.webcortex.net:SafeFetcher._await", "loop"):
        (1, "request", "waiting for one read-ahead fetch, bounded"),
    ("neuroscifi.nervous.levels.structure_web:Session.start", "thread"):
        (1, "request", "the browser session of one action task on one web grant (Playwright's sync API on its own "
                       "thread); closed at task end, killed with its whole process tree by the watchdog"),
    ("neuroscifi.nervous.levels.input_wlr:_run", "process"):
        (1, "request", "one keyboard-injector run for one granted input operation (live_session grant, focus checked first), "
                       "argv list, no shell, bounded by TIMEOUT; never run by a test"),
    ("neuroscifi.nervous.levels.mobile:_run", "process"):
        (1, "request", "one adb command for one granted phone operation or read (configured adb path, loopback "
                       "serial, server on 127.0.0.1, mDNS and USB off, never -a), argv list, no shell, nothing on "
                       "stdin, bounded by its timeout; tests inject a fake runner"),
    ("neuroscifi.nervous.levels.structure_web:Session.run", "loop"):
        (1, "request", "waiting for one browser call while asking the task's stop; past its timeout plus GRACE, or on "
                       "a stop, it kills the browser tree and ends"),
    ("neuroscifi.webcortex.net:SafeFetcher.speculate", "thread"):
        (1, "request", "one read-ahead fetch inside a running research task (its own budget and gate)"),
    ("neuroscifi.webcortex.net:_Watchdog._watch", "loop"):
        (1, "request", "the deadline watchdog of one fetch"),
    ("neuroscifi.webcortex.net:_Watchdog.arm", "thread"):
        (1, "request", "the deadline watchdog of one fetch (polling form)"),
    ("neuroscifi.webcortex.net:_Watchdog.arm", "timer"):
        (1, "request", "the deadline watchdog of one fetch (timer form)"),
    ("neuroscifi.webcortex.providers.openwebsearch:bounded_request", "timer"):
        (1, "request", "the deadline of one search request"),
    ("neuroscifi.webcortex.scheduler:wait_for_queue", "loop"):
        (1, "request", "waiting, bounded, for a task the caller queued"),
    ("neuroscifi.webcortex.search:ProviderRegistry.search", "executor"):
        (1, "request", "querying the search providers of one query in parallel"),
    ("neuroscifi.dialogue.turn:_again", "executor"):
        (1, "request", "three fresh drafts of one conversation reply, drawn side by side and joined before it is returned"),
    ("neuroscifi.dialogue.turn:_watch", "executor"):
        (1, "request", "the danger reading of one message, beside the rest of its turn; its one call has its own limit"),
    ("neuroscifi.webcortex.deps:check", "executor"):
        (1, "request", "one research task's dependency check (or `nsf web deps`), its packages in parallel"),
    # ---- owner: started by an owner's command ---------------------------------------------------------------------
    ("neuroscifi.resources.policy:AudioBeacon.__init__", "thread"):
        (1, "owner", "publishes the audio state of the owner's console or bridge (RD-46); starts no work"),
    ("neuroscifi.resources.policy:AudioBeacon._loop", "loop"):
        (1, "owner", "that beacon's poll loop, while the console or bridge runs; writes one small state file"),
    ("neuroscifi.console.cli:_serve", "server"): (1, "owner", "`nsf console`: the console's HTTP server"),
    ("neuroscifi.pocket.server:main", "server"): (1, "owner", "`nsf pocket serve`: the bridge's HTTPS server"),
    ("neuroscifi.pocket.server:main", "timer"):
        (1, "owner", "removes the invitation file `nsf pocket serve --invitation-file` wrote, when it expires"),
    ("neuroscifi.pocket.setup_page:start", "thread"): (1, "owner", "`nsf setup`'s phone setup page, while it runs"),
    ("neuroscifi.pocket.tls:lan_addresses", "process"):
        (1, "owner", "`ip -o addr show` once, for the certificate of `nsf pocket serve`"),
    ("neuroscifi.uninstall_cli:_act", "process"):
        (1, "owner", "`nsf uninstall`: stops the services, Docker items and agents the owner chose to remove, bounded"),
    ("neuroscifi.uninstall_cli:delete_vm", "process"):
        (1, "owner", "`nsf uninstall` on a Mac: `colima delete` of NeuroSciFi's own search machine, 300 s cap"),
    ("neuroscifi.uninstall_cli:_processes", "process"):
        (1, "owner", "`nsf uninstall`: one `ps` (macOS, no /proc) to find NeuroSciFi's own processes, 30 s cap"),
    ("neuroscifi.uninstall_cli:_parent", "process"):
        (1, "owner", "`nsf uninstall`: one `ps -o ppid=` (macOS) to keep its own parents off the stop list, 10 s cap"),
    ("neuroscifi.uninstall_cli:_wait_gone", "loop"):
        (1, "owner", "`nsf uninstall`: waits, bounded by STOP_GRACE, for the processes it stopped to end"),
    ("neuroscifi.start_cli:_start.spawn", "process"):
        (1, "owner", "`nsf start`: the services the owner starts, and a part that stopped, started again a few times"),
    ("neuroscifi.start_cli:_start", "thread"):
        (3, "owner", "`nsf start`: one reader per service's output (also of a part started again), and the watcher that "
                     "starts the stack services"),
    ("neuroscifi.start_cli:_watch", "loop"):
        (1, "owner", "`nsf start`: watches, bounded, the stack services it started until each is ready"),
    ("neuroscifi.start_cli:_spawn_tick", "process"):
        (1, "registered", "`nsf start`'s timer passes, in place of the systemd timers: `nsf web tick --queue` "
                          "(activities tick.monitors, tick.prediction_refresh, tick.curiosity), `nsf resources "
                          "tick` (activity resources.idle_unload) and `nsf sleep tick` (activities sleep.cycle, "
                          "sleep.close); each pass checks quiet itself"),
    ("neuroscifi.start_cli:_start", "loop"): (1, "owner", "`nsf start`: waits until the owner stops it"),
    ("neuroscifi.start_cli:_add_phone", "loop"): (1, "owner", "`nsf start`: waits for the phone the owner adds"),
    ("neuroscifi.start_cli:_wait_for_url", "loop"): (1, "owner", "`nsf start`: waits, bounded, for the console"),
    ("neuroscifi.lab.cli:_reproduce", "process"): (1, "owner", "`nsf reproduce`: runs scripts/reproduce.py"),
    ("neuroscifi.learning.adapter.runner:main", "process"):
        (1, "owner", "scripts/learning_train_container.sh: looks the pinned image up (docker image inspect, once)"),
    ("neuroscifi.learning.adapter.runner:run_stage", "process"):
        (1, "owner", "scripts/learning_train_container.sh: one throwaway training container per stage, one at a time"),
    ("neuroscifi.learning.adapter.runner:_stop_container", "process"):
        (1, "owner", "stops that run's own container by its name, past its time limit or when interrupted"),
    ("neuroscifi.learning.candidate:test", "process"):
        (1, "request", "the candidate's fresh-process practice test, inside the night's learning step"),
    ("neuroscifi.nervous.levels.sandbox:_start", "process"):
        (1, "request", "one bwrap sandbox for one operation of an action task (a command, or the task's MCP server, "
                       "closed at task end), or the once-per-process probe; killed with its whole process group at "
                       "its wall clock, output cap or the task's stop"),
    ("neuroscifi.nervous.levels.sandbox:_knows_disable_userns", "process"):
        (1, "request", "`bwrap --help`, once per process, to learn whether this bwrap knows --disable-userns"),
    ("neuroscifi.nervous.levels.sandbox:_collect", "loop"):
        (1, "request", "reads one sandboxed command's output with select, bounded by its wall clock and output cap"),
    ("neuroscifi.nervous.levels.api_mcp:Client._send", "loop"):
        (1, "request", "writes one request to a sandboxed MCP server with select, bounded by the request's deadline"),
    ("neuroscifi.nervous.levels.api_mcp:Client._read", "loop"):
        (1, "request", "reads one answer of a sandboxed MCP server with select, bounded by the request's deadline and "
                       "the line cap"),
    # NERVOUS N13, the device mesh: nothing of it starts without an owner's command (D-N9: never by `nsf start`)
    ("neuroscifi.nervous.mesh.home:serve", "server"):
        (1, "owner", "`nsf nervous mesh serve`: the optional home listener on 127.0.0.1, in the foreground"),
    ("neuroscifi.nervous.mesh.home:Home._next", "loop"):
        (1, "request", "one device's long poll for a delegated request, bounded by its wait (at most 25 s)"),
    ("neuroscifi.nervous.mesh.embody:Embodiment.run", "loop"):
        (2, "owner", "`nsf nervous mesh embody` on a device: pulls until Ctrl+C, and its bounded pause when the "
                     "home is out of reach"),
    ("neuroscifi.nervous.mesh.delegate:RemoteProvider._wait", "loop"):
        (1, "request", "one delegated operation of an action task waits for the device's result, bounded by PATIENCE "
                       "and the request's lease"),
    ("neuroscifi.sleep.cli:_timer_enabled", "process"):
        (1, "owner", "`nsf sleep status`: `systemctl is-enabled` of the tick timer (system, then user), with a timeout"),
    ("neuroscifi.sleep.cli:_commands", "process"):
        (1, "owner", "`nsf sleep status` on macOS (no /proc): `ps -axo command` once, with a timeout"),
    ("neuroscifi.stack.services:_run", "process"):
        (1, "owner", "`nsf services`, `nsf setup`, `nsf start`: one docker, systemctl or deploy command, with a timeout"),
    ("neuroscifi.stack.services:wait", "loop"):
        (1, "owner", "`nsf services wait` and the bring-up of `nsf setup`: waits, bounded, for the search engine"),
    ("neuroscifi.stack.native:wait", "loop"):
        (1, "owner", "`nsf services start` and `nsf setup` on a Mac: waits, bounded, for memory by meaning to answer"),
    ("neuroscifi.stack.native_voice:wait", "loop"):
        (1, "owner", "`nsf services start` and `nsf setup` on a Mac: waits, bounded, for speech recognition to answer"),
    ("neuroscifi.stack.native_model:wait", "loop"):
        (1, "owner", "`nsf services start` and `nsf setup` on a Mac: waits, bounded, for the local model to answer"),
    ("neuroscifi.stack.native_vision:wait", "loop"):
        (1, "owner", "`nsf services start` and `nsf setup --with vision` on a Mac: waits, bounded, for the vision model"),
    ("neuroscifi.stack.native_search:wait", "loop"):
        (1, "owner", "`nsf services start` and `nsf setup` on a Mac: waits, bounded, for the search engine (MS-19)"),
    ("neuroscifi.stack.native_search:_engine", "loop"):
        (1, "owner", "`nsf setup --with search` on a Mac: waits, bounded by START_WINDOW, for its machine's Docker"),
    ("neuroscifi.webcortex.cli:node_info", "process"): (1, "owner", "`nsf web status`: `node --version` once"),
    ("neuroscifi.webcortex.cli:_mac_service", "process"):
        (1, "owner", "`nsf web searxng start|stop` on a Mac: `nsf services start|stop search`, 1800 s cap"),
    ("neuroscifi.webcortex.fixtureweb:FixtureWeb.start", "thread"):
        (1, "owner", "the offline benchmark's local fixture web server (127.0.0.1, measurement only)"),
    ("neuroscifi.webcortex.bench:environment", "process"):
        (2, "owner", "the benchmark's environment record (git rev-parse and status, once)"),
    ("neuroscifi.webcortex.providers.openwebsearch:Daemon.start", "process"):
        (1, "owner", "`nsf web openwebsearch start`: the search daemon the owner starts"),
    ("neuroscifi.webcortex.providers.openwebsearch:Daemon.start", "loop"):
        (1, "owner", "waits, bounded, for that daemon to answer"),
    ("neuroscifi.webcortex.providers.openwebsearch:Daemon.stop", "loop"):
        (1, "owner", "waits, bounded, for that daemon to exit"),
    ("neuroscifi.webcortex.providers.searxng:Container.start", "loop"):
        (1, "owner", "`nsf web searxng start` (by the owner, or the reload a call asked for): waits, bounded"),
    ("neuroscifi.voice.selftest:HostAudio.open", "process"): (1, "owner", "`nsf voice selftest`: records the mic"),
    ("neuroscifi.voice.selftest:HostAudio.play", "process"): (1, "owner", "`nsf voice selftest`: plays a sample"),
    ("neuroscifi.voice.selftest:HostAudio.play", "thread"): (1, "owner", "`nsf voice selftest`: feeds the player"),
    ("neuroscifi.disk:_lsblk_chain", "process"): (1, "owner", "`nsf doctor` or setup: lsblk once, read only"),
    ("neuroscifi.acceptance.nervous.worlds.common:LoopbackServer.start", "thread"):
        (1, "owner", "NERVOUS evaluator: one world's loopback server, joined at stop"),
    ("neuroscifi.acceptance.nervous.worlds.service:McpSession.__init__", "process"):
        (1, "owner", "NERVOUS evaluator: a family C world's MCP server child, waited at close"),
    ("neuroscifi.acceptance.nervous.worlds.files:TreeDriver._run_to", "process"):
        (1, "owner", "NERVOUS evaluator: a reference solution runs a world's script, bounded"),
    ("neuroscifi.acceptance.nervous.run:_head", "process"):
        (1, "owner", "NERVOUS development run (lane N12): `git rev-parse HEAD` once for the run record, 10 s bound"),
    ("neuroscifi.acceptance.nervous.run:time_limit", "timer"):
        (2, "owner", "NERVOUS development run (lane N12): one task's time limit, set and cleared around that task"),
    ("neuroscifi.acceptance.foresight.durable:_nsf", "process"):
        (1, "owner", "foresight durable-learning check (evaluator): one `nsf nervous foresight` command in its own "
                     "process on a scratch copy, waited for; never run by the product"),
    ("neuroscifi.acceptance.scenarios:_host", "process"): (1, "owner", "`nsf acceptance`: host facts, once"),
    ("neuroscifi.acceptance.journeys.harness:in_new_process", "process"):
        (1, "owner", "`nsf acceptance`: one journey step in a fresh interpreter, waited for"),
    ("neuroscifi.acceptance.journeys.journey_b:run", "process"):
        (1, "owner", "`nsf acceptance` journey B: resumes its interrupted write through the CLI, once, waited for"),
    ("neuroscifi.setup_record:app_identity", "process"):
        (1, "owner", "`nsf setup`/`nsf check`: asks git for the checkout's head once, read only"),
    ("neuroscifi.acceptance.scenarios:_subprocess_json", "process"):
        (1, "owner", "`nsf acceptance`: one scenario in a child process"),
    ("neuroscifi.acceptance.scenarios:_loaded_loop", "process"):
        (1, "owner", "`nsf acceptance`: the load generator of the loaded scenario"),
    ("neuroscifi.acceptance.scenarios:_loaded_loop", "loop"):
        (1, "owner", "`nsf acceptance`: waits, bounded, for that load generator"),
    ("neuroscifi.artifacts.guarded:check", "process"):
        (1, "owner", "`nsf inspect`, `nsf artifact add | make | facts`: one file decoded in a limited child first"),
    ("neuroscifi.acceptance.omni.isolate:run_isolated", "process"):
        (1, "owner", "`scripts/bench_omni.py`: one hostile benchmark task in a child process, so a crash is a result"),
    ("neuroscifi.acceptance.omni.subject:ProbeSubject.answer", "loop"):
        (1, "owner", "the OMNIMIND benchmark's own probe subject (tests of the isolation: a deliberate hang)"),
    ("neuroscifi.acceptance.omni:run_in_process", "timer"):
        (2, "owner", "`scripts/bench_omni.py`: the time bound on one benchmark task run in this process"),
    ("neuroscifi.acceptance.cognition:environment", "process"):
        (2, "owner", "the cognitive benchmark's environment record (measurement only; MEASUREMENT_ONLY)"),
    ("neuroscifi.acceptance.omni.final:environment", "process"):
        (2, "owner", "`bench_omni.py final`: git commit and status once per look at the withheld split"),
    ("neuroscifi.acceptance.cognition.sleep_bench:_git", "process"):
        (1, "owner", "`scripts/bench_sleep.py run` on a held-out set: git rev-parse, status and diff, read only (the "
                     "held-out gate: a clean tree at the spend line's commit)"),
    ("neuroscifi.acceptance.mcs.seal:_git", "process"):
        (1, "owner", "`python -m neuroscifi.acceptance.mcs.seal open | complete | verify`: git, read only (status, "
                     "history, ls-remote of the remote's branch head)"),
    ("neuroscifi.acceptance.mcs.seal:_activity", "process"):
        (1, "owner", "`... seal complete | verify`: gh api, read only, GitHub's push record of the open line (the "
                     "witness)"),
    ("neuroscifi.acceptance.mcs.seal:fetch_round", "loop"):
        (1, "owner", "`... seal complete | verify`: asks a pinned drand relay for the committed round until it is "
                     "published, bounded"),
    ("neuroscifi.acceptance.mcs.pinned:loaded", "process"):
        (1, "owner", "`... seal open | verify` and the look: one isolated interpreter (`python -I -B -S`, a fixed "
                     "environment) that imports the mechanism from the freeze's tree to derive the pinned product "
                     "files (Correction 45), measurement only"),
    ("neuroscifi.acceptance.mcs.pinned:_probe", "process"):
        (1, "owner", "`... seal open | complete` and the rehearsal, the look, a replay: one isolated interpreter, "
                     "started as an arm starts, that reports the platform, numpy and Python an arm sees "
                     "(Corrections 46, 47), measurement only"),
    ("neuroscifi.acceptance.mcs.arms:run", "process"):
        (1, "owner", "the look, a rehearsal or `scripts/bench_mcs_streams.py develop`: one isolated interpreter per "
                     "arm and instance (pinned.command, its audit hook refusing spawns and connections) that drives "
                     "a temporary individual and ends with the instance, measurement only"),
    ("neuroscifi.acceptance.mcs.arms:_drive.ask", "loop"):
        (2, "owner", "the look, a rehearsal or `scripts/bench_mcs_streams.py develop`: the parent writes one command to an "
                     "arm's child and reads its one reply, each wait bounded by select until the run's deadline "
                     "(arms.TIMEOUT), measurement only"),
    ("neuroscifi.acceptance.mcs.pinned:namespaces.works", "process"):
        (1, "owner", "`... seal open | complete`, the rehearsal and the look (through pinned.system()): at most two "
                     "short probes, once per process, `unshare -rmn true` and `bwrap ... -- /bin/true`, that tell "
                     "whether the arms' operating-system isolation is available here (the critic's ruling Q16), "
                     "measurement only"),
    ("neuroscifi.acceptance.learning.driver:_Child.__init__", "process"):
        (1, "owner", "`scripts/bench_learning.py pilot | labels | run | look`: one isolated interpreter per "
                     "individual-arm phase (pinned.command, its audit hook refusing spawns, connections and the "
                     "evaluator's folder) that lives the individual's epochs and ends with the phase, measurement only"),
    ("neuroscifi.acceptance.learning.driver:run_many", "executor"):
        (1, "owner", "`scripts/bench_learning.py pilot | labels | run | look`: at most 6 threads, each waiting on one "
                     "individual-arm's child; the pool ends with the run, measurement only"),
    ("neuroscifi.acceptance.learning.driver:_Child.close", "loop"):
        (1, "owner", "`scripts/bench_learning.py pilot | labels | run | look`: the parent reaps one ended child with "
                     "wait4 (its own CPU time, so the cap's SIGKILL is told from the system's), killing it after 30 s, "
                     "measurement only"),
    ("neuroscifi.acceptance.learning.learned:FreshTest.__init__", "process"):
        (1, "owner", "`python -m neuroscifi.acceptance.learning.learned` (and the acceptance tests of the learned arms): "
                     "the parent starts the night's candidate test (candidate._BOOT, the product's own environment and "
                     "fresh session) that a learned arm's guarded child relays to it through candidate.LAUNCHER, one "
                     "at a time; the product's polls and end() reach it, and the parent kills it a grace past the "
                     "timeout it was handed, measurement only"),
    ("neuroscifi.acceptance.learning.learned:FreshTest.__init__", "loop"):
        (1, "owner", "the same: the parent writes the relayed body to the test's stdin with select, bounded, "
                     "measurement only"),
    ("neuroscifi.acceptance.learning.learned:FreshTest.poll", "loop"):
        (1, "owner", "the same: the parent reads the test's output with select for at most the poll's seconds and "
                     "its own bound, then reaps it with wait4 (its CPU time), measurement only"),
    ("neuroscifi.acceptance.learning.planted:run.pool", "executor"):
        (1, "owner", "`python -m neuroscifi.acceptance.learning.planted`: at most 4 spawned worker processes that build, "
                     "fit and score planted candidates (2 while each starts candidate.test's own process); each pool "
                     "ends with its stage, measurement only"),
    ("neuroscifi.acceptance.learning.seal:_git", "process"):
        (1, "owner", "`scripts/bench_learning.py look`: git, read only (status, rev-parse, branch -r --contains), "
                     "measurement only"),
    ("neuroscifi.acceptance.mcs.controls:freeze", "process"):
        (1, "owner", "the look's control V11: one read-only `git status` of the measured tree, measurement only"),
    ("neuroscifi.mcs.promotion:required", "process"):
        (1, "owner", "`nsf mcs promote`: one isolated interpreter (`-I -B -S`, a fixed small environment) that imports "
                     "neuroscifi.mcs.session from the installed package to list the files the mechanism loads, so the "
                     "look's pinned files can be checked for completeness (ARCHITECTURE 12.4); it ends with the "
                     "command and writes nothing"),
}


def _scan_source():
    found = Counter()
    for path in sorted(SRC.rglob("*.py")):
        if "withheld" in path.name:
            continue
        module = ("neuroscifi." + ".".join(path.relative_to(SRC).with_suffix("").parts)).removesuffix(".__init__")
        found.update(launch_sites(ast.parse(path.read_text()), module))
    return found


def test_the_scanner_finds_threads_timers_processes_servers_and_waiting_loops():
    sample = ("import threading, subprocess as sp, os\nfrom threading import Thread as T\n"
              "from concurrent.futures import ThreadPoolExecutor\nimport multiprocessing\nimport time\n"
              "def a():\n    threading.Thread(target=f).start()\n"
              "def b():\n    T(target=f).start()\n"
              "def c():\n    threading.Timer(5, f).start()\n"
              "def d():\n    sp.run(['x'])\n    os.system('x')\n"
              "def e():\n    with ThreadPoolExecutor() as pool: pass\n"
              "def g():\n    multiprocessing.Process(target=f).start()\n"
              "def h(server):\n    server.serve_forever()\n"
              "def i(stop):\n    while not stop.wait(60):\n        pass\n"
              "def j():\n    while True:\n        time.sleep(1)\n"
              "def k(n):\n    while n:\n        n -= 1\n"
              "class W(threading.Thread):\n    pass\n"
              "class Q:\n    def m(self):\n        def inner():\n            os.fork()\n")
    assert launch_sites(ast.parse(sample), "neuroscifi.new") == Counter({
        ("neuroscifi.new:a", "thread"): 1, ("neuroscifi.new:b", "thread"): 1, ("neuroscifi.new:c", "timer"): 1,
        ("neuroscifi.new:d", "process"): 2, ("neuroscifi.new:e", "executor"): 1, ("neuroscifi.new:g", "process"): 1,
        ("neuroscifi.new:h", "server"): 1, ("neuroscifi.new:i", "loop"): 1, ("neuroscifi.new:j", "loop"): 1,
        ("neuroscifi.new:W", "thread subclass"): 1, ("neuroscifi.new:Q.m.inner", "process"): 1})


def test_every_launch_site_in_the_product_is_classified_and_every_classified_site_exists():
    found = _scan_source()
    declared = Counter({site: count for site, (count, _, _) in SITES.items()})
    unclassified = {site: n for site, n in found.items() if site not in SITES}
    assert unclassified == {}, ("a new thread, timer, process or waiting loop: classify it in SITES (registered, "
                                "request or owner) with a one-line reason")
    assert {s: n for s, n in found.items() if declared[s] != n} == {}, "a classified site's count changed"
    assert set(SITES) - set(found) == set(), "SITES names a launch that is no longer in the source"


def test_each_classification_is_well_formed_and_a_registered_one_is_in_background_py():
    activities = set(background.ACTIVITIES)
    for (site, kind), (count, klass, reason) in SITES.items():
        assert klass in CLASSES and isinstance(count, int) and count >= 1, site
        assert isinstance(reason, str) and len(reason.split()) >= 4, f"{site}: give a one-line reason"
        if klass == "registered":
            names = {word.strip("(),;") for word in reason.split()}
            runner = "RUNNER" in reason and any(site.split(":")[0] in r for r in background.RUNNERS)
            assert names & activities or runner, f"{site}: a registered launch names its background.py activity"
