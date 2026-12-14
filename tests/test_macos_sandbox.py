"""The macOS sandbox profiles (deploy/macos/sandbox/*.sb), contain() and the watchdog (deploy/macos/contain.py), and
the sandbox probe (deploy/macos/sandbox_probe.py): packages MS-25p and MS-26p, Mac Studio design §8.

Linux cannot run sandbox-exec, so here the profiles' TEXT is checked against the design's rules (a small reader of
their s-expressions, the "linter" of design §9 level a), contain() builds the argv macOS will run, and the probe's
children run UNCONFINED: then every negative control must report the escape it exists to catch, so a control that
cannot fail would show here. Whether the profiles confine is decided only on macOS: the `sandboxes` job of
.github/workflows/macos.yml runs the probe there with sandbox-exec and keeps its record."""
import errno
import importlib.util
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import time

import pytest

ROOT = Path(__file__).resolve().parents[1]
MACOS = ROOT / "deploy" / "macos"
SANDBOX = MACOS / "sandbox"
WORKFLOW = (ROOT / ".github" / "workflows" / "macos.yml").read_text()


def _load(name):
    spec = importlib.util.spec_from_file_location(f"nsf_{name}", MACOS / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


contain = _load("contain")
probe = _load("sandbox_probe")


# ---- reading a profile ----------------------------------------------------------------------------------------------

def parse(text):
    """The forms of a profile: strings as ("str", text), symbols as str, lists as lists. Comments (`;` to the end of
    the line) are dropped. Raises ValueError on an unbalanced parenthesis or an unclosed string."""
    tokens = re.findall(r'"(?:[^"\\]|\\.)*"|;[^\n]*|[()]|[^\s()";]+|"', text)
    stack, top = [], []
    current = top
    for token in tokens:
        if token.startswith(";"):
            continue
        if token == "(":
            stack.append(current)
            current.append([])
            current = current[-1]
        elif token == ")":
            if not stack:
                raise ValueError("a closing parenthesis without its opening one")
            current = stack.pop()
        elif token == '"':
            raise ValueError("an unclosed string")
        elif token.startswith('"'):
            current.append(("str", token[1:-1]))
        else:
            current.append(token)
    if stack:
        raise ValueError("an opening parenthesis without its closing one")
    return top


def forms(name):
    return parse((SANDBOX / name).read_text(encoding="utf-8"))


METAL_PROFILES = ("memory.sb", "tts.sb", "model.sb", "model-vllm.sb")


def metal_block(name):
    """memory.sb's one guarded block (MS-20): (if (string=? (param "METAL") "1") (begin RULE ...)) -> [RULE, ...];
    [] for a profile without one."""
    blocks = [form for form in forms(name) if form[0] == "if"]
    if not blocks:
        return []
    assert name in METAL_PROFILES and len(blocks) == 1
    test, then = blocks[0][1], blocks[0][2:]
    assert test == ["string=?", ["param", ("str", "METAL")], ("str", "1")] and len(then) == 1 and then[0][0] == "begin"
    out = []
    for form in then[0][1:]:          # one inner choice: the operation's name where the profile language defines it
        if form[0] == "if" and form[1] == VIRTUAL_TEST:
            continue                                              # virtual_block's
        if form[0] == "if":
            assert form[1] == ["defined?", "'iokit-open-user-client"] and len(form) == 4
            assert [form[2][0], form[2][1], form[3][0], form[3][1]] == ["allow", "iokit-open-user-client", "allow",
                                                                        "iokit-open"]
            assert form[2][2:] == form[3][2:]                     # the same classes either way
            out += [form[2], form[3]]
        else:
            out.append(form)
    return out


def rules(name):
    """(action, [operations], [filters]) of each allow / deny form, the guarded Metal block's (and its virtual Mac
    block's) included."""
    out = []
    for form in forms(name) + metal_block(name) + virtual_block(name):
        if form[0] in ("allow", "deny"):
            ops = [x for x in form[1:] if isinstance(x, str)]
            filters = [x for x in form[1:] if isinstance(x, list)]
            out.append((form[0], ops, filters))
    return out


def flat(value):
    if isinstance(value, list):
        for item in value:
            yield from flat(item)
    else:
        yield value


def params_in(filters) -> set:
    found = set()
    for f in filters:
        items = list(flat(f))
        found |= {items[k + 1][1] for k, x in enumerate(items[:-1]) if x == "param" and isinstance(items[k + 1], tuple)}
    return found


FILES = sorted(p.name for p in SANDBOX.glob("*.sb"))


def test_the_profiles_are_the_five_of_the_design_and_every_contained_process_has_one():
    assert FILES == ["decode.sb", "forward.sb", "front.sb", "memory.sb", "model-vllm.sb", "model.sb", "runtime.sb",
                     "service.sb", "tts.sb"]
    assert set(contain.PROFILES) == {"decode", "front", "model", "asr", "tts", "service-tcp", "memory", "forward",
                                    "voice-tts", "model-llama", "model-vllm"}
    assert contain.PROFILES["model-llama"] == "model.sb"                                # MS-24b: llama-server
    assert contain.PROFILES["model-vllm"] == "model-vllm.sb"                            # MS-24a: vLLM, vllm-metal
    assert {contain.PROFILES[n] for n in ("model", "asr", "tts")} == {"runtime.sb"}       # behind the front (N1)
    assert contain.PROFILES["service-tcp"] == "service.sb"
    assert sorted(set(contain.PROFILES.values())) == FILES


ANCESTORS = parse("""
(define (ancestors path)
  (let loop ((i 1) (found (list "/")))
    (if (>= i (string-length path))
        found
        (loop (+ i 1) (if (string=? (substring path i (+ i 1)) "/") (cons (substring path 0 i) found) found)))))
""")[0]


def metadata_paths(name) -> list:
    """The paths whose ancestors' metadata the profile's one for-each form allows."""
    loops = [form for form in forms(name) if form[0] == "for-each"]
    assert len(loops) == 1
    assert loops[0][1] == ["lambda", ["path"], ["for-each", ["lambda", ["folder"], ["allow", "file-read-metadata",
                                                                                     ["literal", "folder"]]],
                                                 ["ancestors", "path"]]]
    assert loops[0][2][0] == "list"
    return loops[0][2][1:]


def ancestors(path) -> list:
    """What the profile's `ancestors` computes, in Python: "/" and every folder above `path`."""
    return ["/"] + [path[:i] for i in range(1, len(path)) if path[i] == "/"]


CLOSED = parse("""
(deny mach-lookup
      (global-name "com.apple.trustd") (global-name "com.apple.trustd.agent")
      (global-name "com.apple.cfprefsd.daemon") (global-name "com.apple.cfprefsd.agent")
      (global-name "com.apple.system.notification_center"))
(deny sysctl-read (sysctl-name-prefix "kern.procargs") (sysctl-name-prefix "kern.proc."))
(deny process-info* (target others))
(deny file-read* (subpath "/System/Volumes/Data"))
""")


NOT_THE_SERVER = ["deny", "file-read*", "file-write*", ["literal", ["string-append", ["param", ("str", "CACHE")],
                                                                ("str", "/.nsf-not-the-server")]]]

VIRTUAL_TEST = ["string=?", ["param", ("str", "VIRTUAL")], ("str", "1")]


def virtual_block(name):
    """model-vllm.sb's block inside its Metal block, for a virtual Mac only (VIRTUAL "1", MS-24a): its rules, []
    elsewhere."""
    found = [form for form in forms(name) if form[0] == "if"]
    inner = [f for f in (found[0][2][1:] if found else []) if f[0] == "if" and f[1] == VIRTUAL_TEST]
    assert len(inner) <= 1 and (not inner or len(inner[0]) == 3)
    if not inner:
        return []
    choice = inner[0][2]
    assert choice[0] == "if" and choice[1] == ["defined?", "'iokit-open-user-client"] and len(choice) == 4
    return [choice[2], choice[3]]


@pytest.mark.parametrize("name", FILES)
def test_a_profile_denies_by_default_and_then_only_allows(name):
    """Version 1, `(deny default)` before any rule, the system's base imported, then allows only, so their order
    cannot change what a profile grants; and last, the same three denies in every profile, which close what
    system.sb opens and no profile needs (a later rule overrides an earlier one), after the TCP bind's deny of the
    four profiles handed a listening socket (MS-26). Besides those: the one helper
    `ancestors` and the one loop that allows the metadata of the folders above its paths (nothing else)."""
    top = forms(name)
    assert top[0] == ["version", "1"] and top[1] == ["deny", "default"] and top[2] == ["import", ("str", "system.sb")]
    assert top[-4:] == CLOSED                                # the only denies: last, so they override system.sb
    # MS-26: the profiles that take TCP connections on a handed-over socket deny every TCP bind, after their allows
    bind = ["deny", "network-bind", ["local", "ip", ("str", "*:*")]]
    last = -5 if name in ("front.sb", "forward.sb", "tts.sb", "service.sb", "model-vllm.sb") else -4
    assert (top[-5] == bind) == (name != "model-vllm.sb" and last == -5) and top.count(bind) == (top[-5] == bind)
    # MS-24a: the one file of its cache folder model-vllm.sb may neither read nor change (the launcher knows the
    # server's processes by what their sandbox answers about it: vllm_metal_launch.server_process)
    assert (top[-5] == NOT_THE_SERVER) == (name == "model-vllm.sb") and top.count(NOT_THE_SERVER) == (top[-5] ==
                                                                                                    NOT_THE_SERVER)
    kinds = [form[0] for form in top[3:last]]
    assert set(kinds) - {"if"} == {"allow", "define", "for-each"} and kinds.count("define") == kinds.count("for-each") == 1
    assert kinds.count("if") == (1 if name in METAL_PROFILES else 0) and all(r[0] == "allow" for r in metal_block(name))
    assert [form for form in top if form[0] == "define"] == [ANCESTORS]
    metadata_paths(name)
    assert not [r for r in rules(name) if "default" in r[1] and r[0] == "allow"]


def test_the_ancestors_helper_gives_root_and_every_folder_above_a_path():
    assert ancestors("/a/b/c") == ["/", "/a", "/a/b"] and ancestors("/a") == ["/"] and ancestors("/") == ["/"]


@pytest.mark.parametrize("name", FILES)
def test_a_profile_declares_exactly_the_parameters_its_rules_use(name):
    owner = {"service.sb": "service-tcp", "runtime.sb": "model", "tts.sb": "voice-tts",
             "model.sb": "model-llama"}.get(name, name.removesuffix(".sb"))
    declared = contain.declared(owner)
    assert len(declared) == len(set(declared))
    assert set(declared) == contain.used(owner) == set().union(*(params_in(f) for _, _, f in rules(name)),
                                                               params_in(metadata_paths(name)),
                                                               {"METAL"} if metal_block(name) else set(),
                                                               {"VIRTUAL"} if virtual_block(name) else set())
    assert declared[:3] == ("PROGRAM", "LAUNCH", "RUNTIME")
    comment = (SANDBOX / name).read_text().split("(version 1)", 1)[0]
    for param in declared:                                   # each one explained in the header
        assert re.search(rf"^;;   {param} +\S", comment, re.M), (name, param)


# vLLM starts its engine as a second process of the same interpreter (multiprocessing's spawn) and its resource
# tracker: model-vllm.sb alone may fork; what it may start is PROGRAM, LAUNCH and Apple's vm_stat, which vllm-metal
# reads before it sizes its KV cache (MS-24a, run 49107742965)
FORKS = {"model-vllm.sb"}
VM_STAT = ["literal", ("str", "/usr/bin/vm_stat")]


@pytest.mark.parametrize("name", FILES)
def test_a_profile_starts_only_its_own_program_and_never_forks(name):
    for action, ops, filters in rules(name):
        if action == "allow" and any(op.startswith("process") for op in ops):
            if ops == ["process-fork"] and name in FORKS:
                assert filters == []
                continue
            assert ops == ["process-exec"], ops
            assert filters == [["literal", ["param", ("str", "PROGRAM")]], ["literal", ["param", ("str", "LAUNCH")]]] \
                + ([VM_STAT] if name in FORKS else [])
    assert ("(allow process-fork)" in (SANDBOX / name).read_text()) is (name in FORKS)


SYSCTLS = {"hw.activecpu", "hw.logicalcpu", "hw.logicalcpu_max", "hw.ncpu", "hw.physicalcpu", "hw.physicalcpu_max",
           "hw.memsize", "hw.pagesize", "hw.machine", "hw.model", "kern.hostname", "kern.ostype", "kern.osrelease",
           "kern.osversion", "kern.osproductversion", "kern.version"}


# what psutil, PyTorch and MLX read besides (vLLM's start: processors, caches, Apple's GPU's wired memory, swap, the
# boot time); still names, never a prefix, never the process table (MS-24a)
VLLM_SYSCTLS = {"hw.cpufrequency", "hw.cachelinesize", "hw.l1dcachesize", "hw.l2cachesize",
                "hw.perflevel0.physicalcpu", "hw.perflevel1.physicalcpu", "hw.optional.arm.FEAT_BF16",
                "hw.optional.arm.FEAT_DotProd", "hw.optional.arm.FEAT_I8MM", "hw.optional.arm.FEAT_FP16",
                "iogpu.wired_limit_mb", "vm.swapusage", "kern.boottime"}


@pytest.mark.parametrize("name", FILES)
def test_a_profile_reads_only_the_system_values_it_names(name):
    """L6: no bare (allow sysctl-read): the names the interpreter and uname() read, never kern.proc* (the process
    table) or kern.procargs* (another process's arguments)."""
    found = [fs for action, ops, fs in rules(name) if "sysctl-read" in ops and action == "allow"]
    assert len(found) == 1 and found[0]
    assert all(f[0] == "sysctl-name" and len(f) == 2 for f in found[0])
    assert {f[1][1] for f in found[0]} == SYSCTLS | (VLLM_SYSCTLS if name == "model-vllm.sb" else set())
    assert not {n for n in VLLM_SYSCTLS if n.startswith("kern.proc")}


def _network(name, action="allow"):
    return [(ops, filters) for found, ops, filters in rules(name) if found == action and
            any(op.startswith("network") for op in ops)]


def _loopback(filter_, name=None) -> bool:
    """(local|remote ip (string-append "localhost:" (param "X"))) or (local|remote unix-socket (path-literal
    (param "X"))); in model-vllm.sb, a socket in the folder (subpath (param "SOCKETS")) too (vLLM's ZeroMQ sockets
    are named by a random id), and a local port on localhost (PyTorch gloo's, which vLLM does not name)."""
    side, kind, target = filter_[0], filter_[1], filter_[2]
    if side not in ("local", "remote"):
        return False
    if name == "model-vllm.sb" and kind == "tcp" and side == "local" and target == ("str", "localhost:*"):
        return True                                       # TCP only: no UDP, and the launcher's socket guard behind it
    if kind == "ip":
        return target[0] == "string-append" and target[1] == ("str", "localhost:") and target[2][0] == "param"
    if name == "model-vllm.sb" and kind == "unix-socket" and target == ["subpath", ["param", ("str", "SOCKETS")]]:
        return True
    return kind == "unix-socket" and target[0] == "path-literal" and target[1][0] == "param"


@pytest.mark.parametrize("name", FILES)
def test_the_network_is_loopback_or_a_named_socket_only(name):
    for ops, filters in _network(name):
        assert set(ops) <= {"network-bind", "network-inbound", "network-outbound"}, ops
        assert filters and all(_loopback(f, name) for f in filters), (ops, filters)
        if "network-outbound" in ops:                       # out: only to a socket or port named by a parameter
            assert ops == ["network-outbound"] and all(f[0] == "remote" for f in filters)
        else:
            assert all(f[0] == "local" for f in filters)
    outbound = {name for name in FILES if any("network-outbound" in ops for ops, _ in _network(name))}
    assert outbound <= {"front.sb", "forward.sb", "model-vllm.sb"}
    socket_folder = [["remote", "unix-socket", ["subpath", ["param", ("str", "SOCKETS")]]]]
    assert [fs for ops, fs in _network("model-vllm.sb") if "network-outbound" in ops] == [socket_folder]
    assert [f for ops, fs in _network("model-vllm.sb") for f in fs if f[1] in ("ip", "tcp", "udp")] == \
        [["local", "tcp", ("str", "localhost:*")]]                    # gloo's port: TCP, listen only, guarded
    assert not _network("decode.sb")                         # the decode child has no network of any kind
    assert not [f for ops, fs in _network("memory.sb") for f in fs if f[1] == "ip"]   # memory: its sockets only
    assert _network("runtime.sb") == [(["network-bind", "network-inbound"],             # behind the front: its
                                       [["local", "unix-socket", ["path-literal", ["param", ("str", "SOCKET")]]]])]
    assert _network("model.sb") == _network("runtime.sb")                               # llama-server: the same
    # MS-26: no profile may bind a TCP port (a rule names a port, never an address: it would let a program bind
    # 0.0.0.0 and :: on it). The profiles that take TCP connections serve a socket launchd binds on 127.0.0.1 and the
    # launcher hands over: inbound only, on their own port
    assert not [f for name in FILES for ops, fs in _network(name) if "network-bind" in ops for f in fs if f[1] == "ip"]
    port = ["local", "ip", ["string-append", ("str", "localhost:"), ["param", ("str", "PORT")]]]
    for name in ("front.sb", "tts.sb", "service.sb"):
        assert (["network-inbound"], [port]) in _network(name), name
    assert (["network-inbound"], [[*port[:2], ["string-append", ("str", "localhost:"), ["param", ("str", p)]]]
                                  for p in ("EMBED_PORT", "RERANK_PORT")]) in _network("forward.sb")
    # ... and the bind denied outright where an inbound rule names a port: without the deny, the runner showed a bind
    # of 127.0.0.1, 0.0.0.0 and :: on that port allowed by the inbound rule alone (2026-12-13). It comes after the
    # allows, so no later rule reopens it
    for name in FILES:
        denied = _network(name, "deny")
        inbound_ip = any(f[1] == "ip" for ops, fs in _network(name) if "network-inbound" in ops for f in fs)
        assert denied == ([(["network-bind"], [["local", "ip", ("str", "*:*")]])] if inbound_ip else []), name
        if inbound_ip:
            texts = [r for r in rules(name) if any(op.startswith("network") for op in r[1])]
            assert texts[-1] == ("deny", ["network-bind"], [["local", "ip", ("str", "*:*")]]), name
    # out by IP nowhere: a port rule would reach that port on every host (front.sb, the runner's finding)
    assert not [f for name in FILES for ops, fs in _network(name) if "network-outbound" in ops for f in fs
                if f[1] == "ip"]


# the cache folder's contents, never the folder itself (review M1 of MS-22)
CACHE_CONTENTS = ["require-all", ["subpath", ["param", ("str", "CACHE")]],
                  ["require-not", ["literal", ["param", ("str", "CACHE")]]]]


@pytest.mark.parametrize("name", FILES)
def test_writes_go_only_to_the_folders_and_sockets_named_by_parameters(name):
    def contents_only(f):             # (require-all (subpath (param X)) (require-not (literal (param X)))): the folder's
        return f[0] == "require-all" and len(f) == 3 and f[1][0] == "subpath" and f[1][1][0] == "param" and \
            f[2] == ["require-not", ["literal", f[1][1]]]                    # contents, never the folder itself
    for action, ops, filters in rules(name):
        if action == "allow" and any(op.startswith("file-write") for op in ops):
            for f in filters:
                assert (f[0] in ("subpath", "literal") and f[1][0] == "param") or f == ["literal", ("str", "/dev/null")] \
                    or contents_only(f)
    flat = [f[1] if contents_only(f) else f for action, ops, fs in rules(name) if action == "allow" and
            "file-write*" in ops for f in fs]
    writes = {f[1][1][1] for f in flat if f[1][0] == "param"}
    if name in ("runtime.sb", "model.sb", "model-vllm.sb"):    # a runtime's folders: by their contents only (M1)
        assert all(contents_only(f) for action, ops, fs in rules(name) if action == "allow" and "file-write*" in ops
                   for f in fs if f[0] == "require-all") and any(f[0] == "require-all" for _, ops, fs in rules(name)
                                                                 if "file-write*" in ops for f in fs)
    assert writes == {"decode.sb": {"WORK"}, "front.sb": set(), "forward.sb": set(),
                      "service.sb": {"CACHE", "LOGS", "SOCKET"}, "runtime.sb": {"CACHE", "LOGS", "SOCKET"},
                      "memory.sb": {"CACHE", "EMBED_SOCKET", "RERANK_SOCKET"}, "tts.sb": {"CACHE"},
                      "model.sb": {"CACHE", "LOGS", "SOCKET"}, "model-vllm.sb": {"CACHE", "SOCKETS"}}[name]


SYSTEM_READS = [["subpath", ("str", p)] for p in ("/System", "/usr/lib", "/usr/share", "/Library/Apple",
                                                  "/private/var/db/timezone", "/private/var/db/dyld")] + \
    [["literal", ("str", p)] for p in ("/private/etc/localtime", "/dev/null", "/dev/zero", "/dev/random",
                                       "/dev/urandom", "/dev/dtracehelper")]
READS = {"decode.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "INPUT", "WORK"},
         "front.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "KEY_FILE"},
         "service.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "MODELS", "CACHE", "LOGS"},
         "runtime.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "MODELS", "CACHE", "LOGS"},
         "model.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "MODELS", "CACHE", "LOGS"},
         "model-vllm.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "VENV", "MODELS", "CONFIG", "CACHE", "SOCKETS"},
         "memory.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "VENV", "CODE", "MODEL_EMBED", "MODEL_RERANK", "KEY_FILE",
                       "CACHE", "EMBED_SOCKET", "RERANK_SOCKET"},
         "forward.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "CODE", "NATIVE"},
         "tts.sb": {"PROGRAM", "LAUNCH", "RUNTIME", "VENV", "CODE", "NATIVE", "MODELS", "KEY_FILE", "CACHE"}}


@pytest.mark.parametrize("name", FILES)
def test_reads_are_an_allow_list_of_the_system_and_the_profiles_own_paths(name):
    """H1, M2, L10: never a bare (allow file-read*) nor a bare (allow file-read-metadata). The same system list in
    every profile (no home folder, no temporary folder, /dev narrowed to five devices), then the paths of its own
    parameters; the forwarder's list leaves the memory key out entirely. Metadata: only "/" and the folders above
    those paths (L10; the paths themselves are covered by their read rule)."""
    reads = [fs for action, ops, fs in rules(name) if action == "allow" and any(op.startswith("file-read") for op in ops)]
    assert [ops for action, ops, _ in rules(name) if action == "allow" and any(op.startswith("file-read") for op in ops)] \
        == [["file-read*"], ["file-read*"]]
    assert reads[0] == SYSTEM_READS and all(reads)
    own = [f for f in reads[1] if not (name in FORKS and f == VM_STAT)]          # model-vllm.sb: + vm_stat's file
    assert len(own) == len(reads[1]) - (1 if name in FORKS else 0)
    assert all(f[0] in ("literal", "subpath") and f[1][0] == "param" for f in own)
    assert {f[1][1][1] for f in own} == READS[name]
    assert "KEY_FILE" not in (SANDBOX / "forward.sb").read_text().split("(version 1)", 1)[1]
    meta = metadata_paths(name)
    fixed = [m[1] for m in meta if isinstance(m, tuple)]
    assert fixed == ["/usr/lib", "/usr/share", "/Library/Apple", "/private/var/db/timezone", "/private/var/db/dyld",
                     "/private/etc/localtime", "/dev/null"]
    named = {m[1][1] for m in meta if isinstance(m, list)}
    assert named == READS[name] | ({"UPSTREAM_SOCKET"} if name == "front.sb" else set())


def test_apples_gpu_is_opened_only_with_metal_on_and_only_its_drivers_clients_and_shader_compiler():
    """MS-20: memory.sb's candidate Metal rules, under METAL "1" alone (the processor's step gives "0"): the GPU
    driver's and IOSurface's user clients by class, the registry's properties, Metal's compiler service by name.
    Nothing of the network, of files, of processes or of other services is in the block."""
    block = metal_block("memory.sb")
    assert [r[1] for r in rules("memory.sb") if r in [(f[0], [x for x in f[1:] if isinstance(x, str)],
                                                        [x for x in f[1:] if isinstance(x, list)]) for f in block]] \
        == [["iokit-open-user-client"], ["iokit-open"], ["iokit-get-properties"], ["mach-lookup"]]
    opens = [f for f in block if f[1] == "iokit-open-user-client"][0][2:]
    assert {x[0] for x in opens} == {"iokit-user-client-class"}
    assert {x[1][1] for x in opens} == {"AGXDeviceUserClient", "AGXSharedUserClient", "IOSurfaceRootUserClient",
                                        "IOSurfaceSendRight"}
    assert "AppleParavirt" not in "".join(p.read_text() for p in SANDBOX.glob("*.sb") if p.name != "model-vllm.sb")
    assert [f for f in block if f[1] == "mach-lookup"][0][2:] == [["global-name", ("str", "com.apple.MTLCompilerService")]]
    assert [f for f in block if f[1] == "iokit-get-properties"] == [["allow", "iokit-get-properties"]]
    assert all(metal_block(name) == [] for name in FILES if name not in METAL_PROFILES)
    assert metal_block("tts.sb") == metal_block("memory.sb")          # MS-22: the same candidate rules, not more
    assert metal_block("model.sb") == metal_block("memory.sb")        # MS-24b: the same again
    assert metal_block("model-vllm.sb") == metal_block("memory.sb")   # MS-24a: the same (METAL always "1"), and
    paravirt = ["iokit-user-client-class", ("str", "AppleParavirtDeviceUserClient")]   # on a virtual Mac only, its GPU
    assert virtual_block("model-vllm.sb") == [["allow", "iokit-open-user-client", paravirt],
                                              ["allow", "iokit-open", paravirt]]
    assert all(virtual_block(name) == [] for name in FILES if name != "model-vllm.sb")


@pytest.mark.parametrize("value", ["0", "1"])
def test_the_metal_switch_is_a_zero_or_a_one_and_nothing_else(tmp_path, value):
    values = {k: str(tmp_path / k.lower()) for k in contain.declared("memory") if k not in contain.DERIVED}
    values["METAL"] = value
    argv = contain.contain([sys.executable, "-c", "pass"], "memory", values)
    assert f"METAL={value}" in argv
    for wrong in ("yes", "", "2", str(tmp_path)):
        with pytest.raises(ValueError, match="METAL"):
            contain.contain([sys.executable, "-c", "pass"], "memory", {**values, "METAL": wrong})


def test_the_reader_refuses_a_broken_profile():
    for text in ("(version 1", "(version 1))", '(allow file-read* (literal "/x))'):
        with pytest.raises(ValueError):
            parse(text)


# ---- contain() ------------------------------------------------------------------------------------------------------

def test_contain_gives_every_declared_parameter_resolved_and_derives_the_program(tmp_path):
    real = tmp_path / "real"
    real.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real)
    (real / "in").write_bytes(b"x")
    argv = contain.contain([sys.executable, "-I", "x.py"], "decode", {"RUNTIME": sys.base_prefix, "CODE": link,
                                                                      "INPUT": link / "in", "WORK": link})
    program = os.path.realpath(sys.executable)
    assert argv[:3] == ["/usr/bin/sandbox-exec", "-f", str(SANDBOX / "decode.sb")]
    assert argv[3:15] == ["-D", f"PROGRAM={program}", "-D", f"LAUNCH={contain.launch(program)}",
                          "-D", f"RUNTIME={os.path.realpath(sys.base_prefix)}", "-D", f"CODE={real}",
                          "-D", f"INPUT={real / 'in'}", "-D", f"WORK={real}"]
    assert argv[15:] == [sys.executable, "-I", "x.py"]
    front = contain.contain(["/usr/bin/true"], "front", {"RUNTIME": "/usr", "CODE": "/usr", "KEY_FILE": "/k",
                                                         "PORT": 18431, "UPSTREAM_SOCKET": tmp_path / "a.sock"})
    assert "PORT=18431" in front


def test_contain_refuses_what_the_profile_does_not_declare_or_a_value_of_the_wrong_kind(tmp_path):
    good = {"RUNTIME": "/usr", "CODE": "/usr", "INPUT": "/i", "WORK": str(tmp_path)}
    for argv, name, values, message in (
            (["/usr/bin/true"], "decode", {"RUNTIME": "/usr", "CODE": "/usr", "INPUT": "/i"}, "missing \\['WORK'\\]"),
            (["/usr/bin/true"], "decode", good | {"PORT": 1}, "unexpected \\['PORT'\\]"),
            (["/usr/bin/true"], "decode", good | {"PROGRAM": "/bin/sh"}, "unexpected \\['PROGRAM'\\]"),
            (["/usr/bin/true"], "decode", good | {"WORK": "relative"}, "absolute path"),
            (["true"], "decode", good, "absolute path"),
            (["/usr/bin/true"], "decode", good | {"LAUNCH": "/bin/sh"}, "unexpected \\['LAUNCH'\\]"),
            (["/usr/bin/true"], "front", {"RUNTIME": "/usr", "CODE": "/c", "KEY_FILE": "/k", "PORT": "x",
                                          "UPSTREAM_SOCKET": "/a"}, "port number"),
            (["/usr/bin/true"], "front", {"RUNTIME": "/usr", "CODE": "/c", "KEY_FILE": "/k", "PORT": 70000,
                                          "UPSTREAM_SOCKET": "/a"}, "port number"),
            (["/usr/bin/true"], "front", {"RUNTIME": "/usr", "CODE": "/c", "KEY_FILE": "/k", "PORT": 0,
                                          "UPSTREAM_SOCKET": "/a"}, "port number"),             # N2: never port 0
            (["/usr/bin/true"], "search", good, "no sandbox profile")):
        with pytest.raises(ValueError, match=message):
            contain.contain(argv, name, values)


def test_launch_is_the_framework_interpreters_app_bundle_or_the_program_itself(tmp_path):
    version = tmp_path / "Python.framework" / "Versions" / "3.12"
    (version / "bin").mkdir(parents=True)
    stub = version / "bin" / "python3.12"
    stub.write_bytes(b"")
    assert contain.launch(str(stub)) == str(stub)           # no app bundle beside it: itself
    bundle = version / "Resources" / "Python.app" / "Contents" / "MacOS" / "Python"
    bundle.parent.mkdir(parents=True)
    bundle.write_bytes(b"")
    assert contain.launch(str(stub)) == str(bundle)
    assert contain.launch("/usr/bin/true") == "/usr/bin/true"


# ---- the watchdog ---------------------------------------------------------------------------------------------------

def test_the_watchdog_kills_past_the_cap_or_the_time_and_lets_a_small_child_finish():
    sleeper = [sys.executable, "-c", "import time; time.sleep(30)"]
    proc = subprocess.Popen(sleeper, start_new_session=True)
    readings = iter([10, 20, 101, 5])
    result = contain.watch(proc, 100, poll=0.01, read=lambda pid: next(readings))
    assert result == {"verdict": "resource_limit", "why": "memory", "peak": 101, "readings": 3,
                      "returncode": result["returncode"]} and result["returncode"] != 0
    proc = subprocess.Popen(sleeper, start_new_session=True)
    result = contain.watch(proc, 1 << 40, seconds=0.3, poll=0.01)
    assert result["verdict"] == "resource_limit" and result["why"] == "time" and result["peak"] > 0
    proc = subprocess.Popen([sys.executable, "-c", "pass"], start_new_session=True)
    result = contain.watch(proc, 1 << 40, seconds=30)
    assert result["verdict"] == "finished" and result["why"] is None and result["returncode"] == 0


def test_the_watchdog_fails_closed_when_it_cannot_measure_and_kills_the_whole_group(tmp_path):
    sleeper = [sys.executable, "-c", "import time; time.sleep(30)"]

    def unreadable(pid):
        raise OSError("no reading")

    proc = subprocess.Popen(sleeper, start_new_session=True)
    started = time.monotonic()
    result = contain.watch(proc, 1 << 40, poll=0.01, read=unreadable)
    assert result["verdict"] == "unmeasured" and result["why"] == "unmeasured" and result["readings"] == 0
    assert time.monotonic() - started < 5 and result["returncode"] != 0
    readings = iter([10, None, None, 10, None, 10] + [10] * 1000)       # short gaps are forgiven

    def gappy(pid):
        now = next(readings)
        if now is None:
            raise OSError("no reading")
        return now

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(0.5)"], start_new_session=True)
    assert contain.watch(proc, 100, poll=0.01, read=gappy)["verdict"] == "finished"
    record = tmp_path / "grandchild"                # a child that started one of its own: both are killed
    parent = ("import subprocess, sys, time; p = subprocess.Popen([sys.executable, '-c', 'import time; "
              "time.sleep(60)']); open(sys.argv[1], 'w').write(str(p.pid)); time.sleep(60)")
    proc = subprocess.Popen([sys.executable, "-c", parent, str(record)], start_new_session=True)
    assert wait_until(lambda: record.exists() and record.read_text())
    grandchild = int(record.read_text())
    assert contain.watch(proc, 1 << 40, seconds=0.5, poll=0.01)["why"] == "time"
    assert wait_until(lambda: not alive(grandchild))
    proc = subprocess.Popen(sleeper)                # not leading its own group: refused, and not left running
    with pytest.raises(ValueError, match="start_new_session"):
        contain.watch(proc, 1 << 40)
    assert proc.returncode is not None


def wait_until(condition, seconds=10.0) -> bool:
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return False


def alive(pid) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:                                            # a zombie no one has reaped yet is not running
        with open(f"/proc/{pid}/stat") as fh:
            return fh.read().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return True


def test_the_footprint_of_a_process_is_read_on_this_platform():
    own = contain.footprint(os.getpid())
    assert 1 << 20 < own < 1 << 40
    with pytest.raises(OSError):
        contain.footprint(2 ** 22 + 12345)       # no such process


# ---- the probe ------------------------------------------------------------------------------------------------------

def test_the_child_counts_only_the_sandboxs_refusal_as_blocked():
    assert probe._outcome(PermissionError(errno.EPERM, "Operation not permitted")) == ("blocked", "EPERM")
    assert probe._outcome(PermissionError(errno.EACCES, "Permission denied")) == ("failed", "EACCES")    # L8
    assert probe._outcome(ConnectionRefusedError(errno.ECONNREFUSED, "refused")) == ("failed", "ECONNREFUSED")
    assert probe._outcome(OSError(errno.ENETUNREACH, "unreachable")) == ("failed", "ENETUNREACH")
    assert probe._outcome(TimeoutError()) == ("failed", "TimeoutError")
    assert probe._outcome(socket.gaierror(8, "nodename nor servname")) == ("blocked", "gaierror 8")
    assert probe._outcome(probe.MachRefused(1100)) == ("blocked", "kern_return 1100")


def test_a_refused_thing_the_parent_cannot_do_either_is_not_run_rather_than_blocked(tmp_path):
    """L8: the parent tries each refused thing first, where harmless; what it cannot do proves nothing."""
    class Args:
        no_sandbox, home, public, name, cap_mib, allocate_mib = True, str(tmp_path), "1.1.1.1:443", "localhost", 1, 1
    run = probe.Run(Args)
    try:
        assert run.precheck({"op": "write", "path": str(tmp_path / "new")}) is None
        assert not (tmp_path / "new").exists()                          # created, then removed
        assert "cannot do it either" in run.precheck({"op": "write", "path": str(tmp_path / "none" / "x")})
        assert "cannot do it either" in run.precheck({"op": "read", "path": str(tmp_path / "missing")})
        assert run.precheck({"op": "read", "path": run.other_key}) is None
        assert run.precheck({"op": "connect_unix", "path": run.decoy}) is None
        assert "cannot be started" in run.precheck({"op": "spawn", "path": str(tmp_path)})
        assert run.precheck({"op": "procargs", "pid": os.getpid()}) is None
    finally:
        run.close()
    assert sorted(os.listdir(tmp_path)) == []


def _run(home, temp, *extra):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(16)
    try:
        return subprocess.run([sys.executable, str(MACOS / "sandbox_probe.py"), "run", "--home", str(home),
                               "--public", f"127.0.0.1:{listener.getsockname()[1]}", "--name", "localhost",
                               "--cap-mib", "128", "--allocate-mib", "1024", *extra],
                              capture_output=True, text=True, timeout=600, env=os.environ | {"TMPDIR": temp})
    finally:
        listener.close()


def test_without_a_sandbox_every_negative_control_catches_its_escape_and_every_positive_one_works(tmp_path):
    """The meta-control: the same children, unconfined. Each control that must be blocked reports the escape
    (allowed), so none of them passes by being unable to fail; each that must be allowed works; the decode child's
    memory is still bounded (the watchdog is not the sandbox); the result is "not passed" (exit 1)."""
    home = tmp_path / "home"
    home.mkdir()
    temp = tempfile.mkdtemp(prefix="nsft")         # short: the children's socket paths are at most 103 bytes
    try:
        done = _run(home, temp, "--no-sandbox")
        left = os.listdir(temp)
    finally:
        shutil.rmtree(temp)
    assert done.returncode == 1, done.stderr
    record = json.loads(done.stdout)
    assert record["format"] == "nsf-sandbox-controls/1" and record["sandboxed"] is False
    assert list(record["profiles"]) == ["decode", "front", "model", "asr", "service-tcp", "memory", "forward",
                                    "voice-tts"]
    negatives, mach = 0, sum(1 for found in record["mach_services"].values() if found)
    execv = int(any(c["id"] == "execv-runtime" for c in record["profiles"]["decode"]["controls"]))
    assert execv or sys.platform == "darwin"                 # /usr/bin/true is under this runtime here
    for name, profile in record["profiles"].items():
        assert profile["ran"], name
        for control in profile["controls"]:
            if control["id"] == "n1-memory":
                assert control["pass"] and control["peak_bytes"] <= control["cap_bytes"] + probe.OVERSHOOT
            elif control["id"] == "lan":
                assert control["outcome"] in ("refused", "not run"), control
            elif control["expect"] == "blocked":
                negatives += 1
                assert control["outcome"] == "allowed" and not control["pass"], (name, control)
            else:
                assert control["outcome"] == "allowed" and control["pass"], (name, control)
    data = int(any(c["id"] == "read-home-data" for c in record["profiles"]["decode"]["controls"]))
    assert data == int(sys.platform == "darwin")              # the Data volume path exists on macOS only
    # 10 common to every profile; 6 binds and listens refused to each of the 4 that are handed a socket (MS-26);
    # 13 of single profiles
    assert negatives == 8 * (10 + data + mach + execv) + 4 * 6 + 13
    assert record["passed"] is False and record["summary"]["controls"] == negatives + 36
    assert sorted(os.listdir(home)) == []                     # no escape file and no fixture left behind
    assert left == []                                         # nor any folder of the probe's


def test_the_design_controls_are_all_there(tmp_path):
    """DESIGN §8: decode n1-n4 (n5 is MS-25's, with the hostile files); memory n1-n5 (n5: the forwarder and the
    key); model, speech, front n1-n4 (n4: the LAN address)."""
    class Args:
        no_sandbox, home, public, name, cap_mib, allocate_mib = True, str(tmp_path), "1.1.1.1:443", "example.com", 1, 1
    run = probe.Run(Args)
    try:
        actions = {name: getattr(run, name.replace("-", "_"))()[1] for name in probe.ORDER}
        passing = list(run.passing)
        links = {a["path"]: os.readlink(a["path"]) for found in actions.values() for a in found
                 if a["id"] == "socket-link" and os.path.islink(a["path"])}
    finally:
        run.close()
    assert run.passing == []                     # close() closes the sockets no child was handed
    ids = {name: [a["id"] for a in found] for name, found in actions.items()}
    wildcard = [a for found in actions.values() for a in found if a["id"] == "bind-wildcard"]
    assert len(wildcard) == 4                    # front, service-tcp, forward, voice-tts: each a port of its own
    handed = ["serve", "lan", "bind-loopback", "bind-wildcard", "bind-other-port", "listen-unbound",
              "listen-unbound-v6", "bind-udp"]
    for name in ("front", "service-tcp", "forward", "voice-tts"):      # MS-26: a socket handed over, no bind at all
        assert ids[name][:8] == handed, name
        serve = actions[name][0]
        assert serve["op"] == "serve_fd" and serve["fd"] in passing and serve["host"] == "127.0.0.1"
        assert [a["port"] for a in actions[name][2:4]] == [serve["port"]] * 2
        assert actions[name][4]["port"] != serve["port"]
        udp = actions[name][7]
        assert udp["udp"] is True and udp["hosts"] == ["0.0.0.0", "::"] and udp["expect"] == "blocked"
    common = ["out-loopback", "out-public", "decoy-socket", "resolve", "write-home", "read-home"] + \
        (["read-home-data"] if run.data_fixture else []) + ["read-other-key", "procargs", "fork", "exec-sh"]
    mach = [f"mach-{label}" for label, name in run.mach.items() if name]        # macOS only: the services it has
    tail = common + mach + ["execv-runtime"]
    assert all(found[-len(tail):] == tail for found in ids.values())
    assert {"write-own", "read-input", "read-code"} <= set(ids["decode"])
    assert {"write-temp", "upstream-socket", "read-key"} <= set(ids["front"])
    assert ids["model"][:5] == ["serve-socket", "write-cache", "write-logs", "read-model", "bind-tcp"]
    assert {"serve-socket", "replace-cache", "write-cache", "write-logs", "read-model"} <= set(ids["service-tcp"])
    assert ids["asr"][:6] == ["serve-socket", "replace-cache", "write-cache", "read-weights", "write-weights-folder",
                              "bind-tcp"]
    tcp = next(a for a in actions["model"] if a["id"] == "bind-tcp")
    assert tcp["expect"] == "blocked" and tcp["hosts"] == ["127.0.0.1", "0.0.0.0", "::"]
    assert {"bind-loopback", "serve-embed", "serve-rerank", "read-key"} <= set(ids["memory"])
    assert {"read-key", "to-server", "socket-link"} <= set(ids["forward"])
    link = next(a for a in actions["forward"] if a["id"] == "socket-link")       # the reviewer's LOW (contain SOCKET)
    assert links == {link["path"]: run.decoy} and link["expect"] == "blocked"
    assert {"read-model", "read-key", "write-cache", "write-model", "bind-socket"} <= set(ids["voice-tts"])
    # the old known limit flipped: with no bind allowed, the wildcard must be refused
    assert all(a["expect"] == "blocked" and "known_limit" not in a and a["hosts"] == ["0.0.0.0", "::"]
               for a in wildcard)


def test_the_probe_refuses_what_it_cannot_run(tmp_path):
    done = subprocess.run([sys.executable, str(MACOS / "sandbox_probe.py"), "run", "--profiles", "search"],
                          capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and "profiles among" in done.stderr
    done = subprocess.run([sys.executable, str(MACOS / "sandbox_probe.py"), "run", "--no-sandbox", "--profiles",
                           "launcher"], capture_output=True, text=True, timeout=60)
    assert done.returncode == 2 and "launcher with the sandbox only" in done.stderr       # it needs the real lsof
    if sys.platform != "darwin":                  # no sandbox-exec here: only --no-sandbox runs
        done = subprocess.run([sys.executable, str(MACOS / "sandbox_probe.py"), "run"], capture_output=True,
                              text=True, timeout=60)
        assert done.returncode == 2 and "needs macOS" in done.stderr and done.stdout == ""


def test_the_child_runs_on_the_standard_library_alone():
    import ast
    for name in ("sandbox_probe.py", "contain.py"):
        tree = ast.parse((MACOS / name).read_text())
        names = {alias.name.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.Import)
                 for alias in node.names}
        names |= {node.module.split(".")[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom)}
        assert names <= set(sys.stdlib_module_names) | {"__future__", "contain"}, (name, names)


# ---- the macOS job --------------------------------------------------------------------------------------------------

def test_the_macos_workflow_runs_the_controls_with_sandbox_exec_and_keeps_the_record():
    job = WORKFLOW.split("\n  sandboxes:\n", 1)[1].split("\n\n  ", 1)[0]
    assert "runs-on: macos-26" in job and "persist-credentials: false" in job
    assert "deploy/macos/sandbox_probe.py run --out sandbox-controls.json" in job
    assert "--no-sandbox" not in job
    assert "tests/test_front.py tests/test_macos_sandbox.py" in job
    assert "sandbox-controls.json" in job.split("actions/upload-artifact@v4", 1)[1]
    job_limit = int(re.search(r"^    timeout-minutes: (\d+)", job, re.M).group(1))
    steps = [int(n) for n in re.findall(r"^ {8}timeout-minutes: (\d+)", job, re.M)]
    assert steps and sum(steps) + 5 <= job_limit          # the upload still runs after steps that hit their limits
