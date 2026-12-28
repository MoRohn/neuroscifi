"""Function-boundary tracer for a NeuroSciFi process, installed from outside the measured source.

`install()` adds an import hook that wraps the functions in TARGETS as their modules are imported. A name the tree does
not have is listed in `missing` and never fails the product. Every wrapped call is one span: thread, category, name,
start, end and its exclusive seconds (its duration less the wrapped calls it made on the same thread). All times are
time.monotonic(), which every process of this host shares.

In a trial the spans stay in memory and bench_child reads them. In any other process (NSF_BENCH_SINK set) each one is
appended to <sink>/<trace>.<pid>.jsonl as it happens, so a server that is killed keeps its timeline.
"""
from collections import defaultdict
import functools
import importlib.abc
import json
import os
import subprocess
import sys
import threading
import time

GPU_INTERVAL = 1.0
# module -> [(attribute, category, span name)]. "task" and "submit" bracket the product's own entry points.
TARGETS = {
    "neuroscifi.webcortex.state": [("log_event", "event", "log_event")],
    "neuroscifi.webcortex.net": [("SafeFetcher.__init__", "throttle", "wait"), ("SafeFetcher.fetch", "network", "fetch"),
                                 ("SafeFetcher._resolve", "network", "dns"),
                                 ("SafeFetcher._exchange", "network", "exchange")],
    "neuroscifi.webcortex.search": [("ProviderRegistry.search", "search", "search")],
    "neuroscifi.webcortex.browser": [("BrowserRenderer.render", "browser", "render")],
    "neuroscifi.webcortex.extract": [("extract_pdf", "pdf_parse", "extract_pdf"), ("extract", "html_extract", "extract")],
    "neuroscifi.webcortex.assistance": [("rows", "csv_parse", "rows"), ("pdf", "pdf_match", "pdf")],
    # `find` and what it is split into in newer trees share one category, so it means the same work on every tree;
    # reading links off a page is `links` in the frozen tree and `read` later. A name a tree lacks is listed as missing.
    "neuroscifi.webcortex.navigation": [("links", "link_extraction", "links"), ("read", "link_extraction", "read"),
                                        ("find", "navigation", "find"), ("_document", "navigation", "document"),
                                        ("_same_date", "navigation", "same_date"), ("_get", "navigation", "get"),
                                        ("_collection", "navigation", "collection")],
    "neuroscifi.webcortex.orchestrator": [("submit", "submit", "submit"), ("_execute", "task", "execute"),
                                          ("_Run.synthesize", "synthesis", "synthesize")],
    "neuroscifi.nervous.documents": [("deliver", "delivery", "deliver"), ("show", "viewer", "show")],
    "neuroscifi.inference.gateway": [("Gateway.chat", "model", "chat"), ("Gateway.embed", "model", "embed"),
                                     ("Gateway.rerank", "model", "rerank"), ("Gateway.look", "model", "look")],
}

spans, events, gpu, missing = [], [], [], []
attached, called = set(), set()     # the hooks put in place, and those that ran at least once
_local = threading.local()
_stacks = {}                    # thread -> its open calls
_sink = None                    # directory, or None to keep the records in memory
_gpu_stop = threading.Event()
_gpu_thread = None
_gpu_lock = threading.Lock()


def _emit(kind, row, memory):
    if _sink is None:
        memory.append(row)
        return
    try:
        line = json.dumps({"type": kind, "pid": os.getpid(), **row}, default=str) + "\n"
        path = os.path.join(_sink, f"{os.environ['NSF_BENCH_TRACE']}.{os.getpid()}.jsonl")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        try:
            os.write(fd, line.encode())
        finally:
            os.close(fd)
    except OSError:
        pass                    # a measurement never fails the product


def keep_in_memory():
    global _sink
    _sink = None


def open_calls():
    """Calls that have not returned, for a trial cut by its hard limit."""
    now = time.monotonic()
    return [{"thread": thread, "category": f[1], "name": f[2], "seconds_so_far": round(now - f[3], 6)}
            for thread, stack in list(_stacks.items()) for f in list(stack)]


def _sample_gpu():
    while True:
        at = time.monotonic()
        try:
            out = subprocess.run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used",
                                  "--format=csv,noheader,nounits"], capture_output=True, text=True, timeout=10).stdout
            used, memory = (v.strip() for v in out.strip().splitlines()[0].split(","))
            _emit("gpu", {"t": at, "utilization": float(used) if used.isdigit() else None, "memory": memory}, gpu)
        except (OSError, ValueError, IndexError, subprocess.SubprocessError) as error:
            _emit("gpu", {"t": at, "utilization": None, "memory": None, "error": type(error).__name__}, gpu)
        if _gpu_stop.wait(GPU_INTERVAL):
            return


def _start_gpu():
    global _gpu_thread
    with _gpu_lock:
        if _gpu_thread is None:
            _gpu_thread = threading.Thread(target=_sample_gpu, daemon=True, name="nsf-bench-gpu")
            _gpu_thread.start()


def stop_gpu():
    _gpu_stop.set()
    if _gpu_thread is not None:
        _gpu_thread.join(11)


def _facts(category, name, args, kwargs, result):
    """What the call reports about itself. A count the callee does not give is None, never 0."""
    if name == "fetch":
        url = args[1] if len(args) > 1 else kwargs.get("url")
        return {"url": str(url)[:300], "bytes": len(result.body) if result is not None else None,
                "status": getattr(result, "status", None), "mode": getattr(result, "retrieval_mode", None)}
    if category == "model":
        return {"prompt_tokens": getattr(result, "prompt_tokens", None),
                "completion_tokens": getattr(result, "completion_tokens", None)}
    return {}


def wrap(function, category, name, hook=None):
    @functools.wraps(function)
    def call(*args, **kwargs):
        if hook:
            called.add(hook)
        if category == "model":
            try:
                _start_gpu()
            except Exception:
                pass                # a measurement never fails the product
        stack = _local.__dict__.get("stack")
        if stack is None:
            stack = _local.stack = _stacks[threading.get_ident()] = []
        start = time.monotonic()
        frame = [0.0, category, name, start]    # first: seconds of wrapped calls made inside this one
        stack.append(frame)
        result = error = None
        try:
            result = function(*args, **kwargs)
            return result
        except BaseException as exc:
            error = getattr(exc, "code", None) or type(exc).__name__
            raise
        finally:
            end = time.monotonic()
            while stack.pop() is not frame:
                pass
            if stack:
                stack[-1][0] += end - start
            # Nothing below may raise: a raise in `finally` would replace the product's value or its exception.
            try:
                facts = _facts(category, name, args, kwargs, result)
            except Exception as failure:
                facts = {"facts_error": type(failure).__name__}
            try:
                _emit("span", {"thread": threading.get_ident(), "category": category, "name": name, "start": start,
                               "end": end, "exclusive": end - start - frame[0], "error": error, **facts}, spans)
            except Exception:
                pass
    return call


def _wrap_event(function, hook=None):
    @functools.wraps(function)
    def log_event(db, task_id, kind, detail, *args, **kwargs):
        if hook:
            called.add(hook)
        at = time.monotonic()
        row = function(db, task_id, kind, detail, *args, **kwargs)
        try:
            _emit("event", {"t": at, "task": task_id, "kind": kind, "stage": kwargs.get("stage"),
                            "detail": dict(detail) if isinstance(detail, dict) else {}}, events)
        except Exception:
            pass
        return row
    return log_event


def _wrap_init(function, hook=None):
    """SafeFetcher keeps the sleep it was given; the wait between two requests to one host goes through it."""
    @functools.wraps(function)
    def init(self, *args, **kwargs):
        function(self, *args, **kwargs)
        if hook:
            called.add(hook)
        if callable(getattr(self, "_sleep", None)):
            self._sleep = wrap(self._sleep, "throttle", "wait")
        elif "SafeFetcher._sleep" not in missing:
            missing.append("SafeFetcher._sleep")
    return init


def _patch(module):
    for path, category, name in TARGETS[module.__name__]:
        *owners, attribute = path.split(".")
        owner = module
        for part in owners:
            owner = getattr(owner, part, None)
        function = getattr(owner, attribute, None)
        if not callable(function):
            missing.append(f"{module.__name__}.{path}")
            continue
        hook = f"{module.__name__.removeprefix('neuroscifi.')}.{path}"
        wrapped = (_wrap_event(function, hook) if category == "event" else _wrap_init(function, hook)
                   if attribute == "__init__" else wrap(function, category, name, hook))
        setattr(owner, attribute, wrapped)
        attached.add(hook)


class _Loader(importlib.abc.Loader):
    def __init__(self, loader):
        self.loader = loader

    def create_module(self, spec):
        return self.loader.create_module(spec)

    def exec_module(self, module):
        self.loader.exec_module(module)
        try:
            _patch(module)
        except Exception as error:          # the product runs on, and the record says what was not traced
            missing.append(f"{module.__name__}: {type(error).__name__}")

    def __getattr__(self, name):            # get_source, get_data ... of the real loader
        return getattr(self.loader, name)


class _Finder(importlib.abc.MetaPathFinder):
    def find_spec(self, name, path=None, target=None):
        if name not in TARGETS:
            return None
        for finder in sys.meta_path:
            if finder is self or not hasattr(finder, "find_spec"):
                continue
            spec = finder.find_spec(name, path, target)
            if spec is not None:
                if spec.loader is not None:
                    spec.loader = _Loader(spec.loader)
                return spec
        missing.append(name)
        return None


def install():
    global _sink
    _sink = os.environ.get("NSF_BENCH_SINK") or None
    sys.meta_path.insert(0, _Finder())


def analyse(rows, start, end, thread):
    """Where the window [start, end] went on the thread that ran the task: exclusive seconds by category, longest
    first, and `other`, the rest of the window. Work on other threads overlaps it and is listed apart."""
    path, side = defaultdict(lambda: [0.0, 0]), defaultdict(lambda: [0.0, 0])
    for row in rows:
        if row["category"] == "task" or row["start"] < start or row["end"] > end:
            continue
        into = (path if row["thread"] == thread else side)[row["category"]]
        into[0] += row["exclusive"]
        into[1] += 1

    def listed(found):
        return [{"category": k, "seconds": round(s, 6), "calls": n}
                for k, (s, n) in sorted(found.items(), key=lambda item: -item[1][0])]
    return {"critical_path": listed(path), "other_s": round(end - start - sum(s for s, _ in path.values()), 6),
            "overlapping": listed(side)}
