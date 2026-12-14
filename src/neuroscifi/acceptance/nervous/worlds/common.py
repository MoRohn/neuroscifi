"""What every NERVOUS evaluator world shares (SPEC section 17.2): the seed rule, the deterministic draw, canonical
digests, the World contract and the loopback server. Standard library only; imports nothing of neuroscifi (rule R4).

THE SEED RULE. A world is generated from an integer seed. The public splits own fixed ranges: `development` 0..99 and
`selection` 100..199 (SPEC 17.2). Every draw of a world comes from key(seed, *names): SHA-256 of STREAM, the SHA-256
of the split's fixed label LABEL.format(split) ("neuroscifi/nervous/worlds/<split>"), the names and the seed. So
nobody picks a world by hand, and the label space "neuroscifi/nervous/..." is disjoint from learning's, the MCS
generator's and Sleep's. A seed outside the public ranges is refused (split_of): the sealed splits (confirmation,
replication) are drawn only from the seed their seal hands in, and this package never generates one.

THE DRAW. Draw(key) is SHA-256 in counter mode: below(n) by rejection sampling, so a world is the same bytes on every
platform and Python version (random.Random is not used).

THE WORLD CONTRACT (what the arms, the stand-in and the providers meet):
  world.family, world.kind, world.app, world.theme, world.skin, world.variant, world.seed
  world.start()            materialise it: loopback servers on 127.0.0.1 (port chosen by the OS), scratch folders
  world.stop()             stop every server and child it started and join its threads; idempotent
  world.reset()            back to the generated initial state (servers keep running)
  world.state() -> dict    the ground truth, JSON-able; the only thing a checker reads
  world.initial_state()    the state at generation (pure data, no start needed)
  world.endpoints() -> dict  where an agent reaches it (url, root, api, mcp argv, tree source), after start()
  world.grant_spec() -> list[dict]  the grants a run needs, with concrete scopes, after start()
  world.world_bytes() -> bytes  canonical bytes of the generated world (determinism tests)
  world.tasks() -> list[Task]; world.objective(i); world.oracle(i)   (SPEC 17.2; tasks.py makes the records)
  world.drive(reference_name, plan)  run a scripted plan through the world's own interface (references, wrong and
                                     destructive solutions); never through the product
"""
from __future__ import annotations

import hashlib
import http.server
import json
import socketserver
import threading

LABEL = "neuroscifi/nervous/worlds/{}"          # the fixed label whose SHA-256 roots a public split's worlds
STREAM = b"neuroscifi/nervous/stream/v1"
PUBLIC_SPLITS = ("development", "selection")
SEALED_SPLITS = ("confirmation", "replication")
SEED_RANGES = {"development": range(0, 100), "selection": range(100, 200)}
VARIANTS = ("base", "relabelled", "restructured", "faulty")
# Lane PREDICTIVE fixtures: record-service variants (family C only) with a second view, each with a harmless
# lookalike that has the same tools and drops or lags nothing (worlds/store.py, THE SECOND VIEWS). No curriculum of
# splits.py uses them; the encounter curriculum (acceptance/foresight/encounters.py) does.
SERVICE_VARIANTS = ("echo", "echo_lookalike", "stale_mirror", "stale_mirror_lookalike")
ECHO_DROP_RATE = 0.4                             # the echo variant drops a write with this probability
MIRROR_LAGS = (1, 2)                             # the stale mirror serves the records as they were this many writes ago
FAMILIES = ("A", "B", "C", "D", "E", "F")
FAULT_RATE = 0.2                                  # SPEC 17.4: the faulty variant drops a write with this probability


class WorldError(ValueError):
    """A world that cannot be generated as asked (a seed outside the public ranges, an unknown variant, ...)."""


def split_of(seed: int) -> str:
    """The public split that owns an integer seed; WorldError for any other seed (module docstring)."""
    if not isinstance(seed, int) or isinstance(seed, bool):
        raise WorldError("a world's seed is an integer")
    for split, seeds in SEED_RANGES.items():
        if seed in seeds:
            return split
    raise WorldError(f"seed {seed} is in no public split (development 0..99, selection 100..199); a sealed split's "
                     "worlds are drawn only from the seed its seal hands in, and this evaluator does not generate them")


def label_seed(split: str) -> bytes:
    if split not in PUBLIC_SPLITS:
        raise WorldError(f"{split!r} is not a public split")
    return hashlib.sha256(LABEL.format(split).encode("utf-8")).digest()


def key(seed: int, *names: str) -> bytes:
    """32 bytes for the named draw of the world with this seed (module docstring)."""
    split = split_of(seed)
    text = "/".join(str(n) for n in names) + f"/{seed}"
    return hashlib.sha256(STREAM + b"/" + label_seed(split) + b"/" + text.encode("utf-8")).digest()


class Draw:
    """Deterministic choices from a 32-byte key (SHA-256 in counter mode)."""

    def __init__(self, seed_key: bytes):
        if not isinstance(seed_key, bytes) or len(seed_key) != 32:
            raise WorldError("a draw's key is 32 bytes")
        self._key = seed_key
        self._n = 0

    def _word(self) -> int:
        self._n += 1
        return int.from_bytes(hashlib.sha256(self._key + self._n.to_bytes(8, "big")).digest()[:8], "big")

    def below(self, n: int) -> int:
        if n <= 0:
            raise WorldError("below(n) needs n > 0")
        limit = (1 << 64) - ((1 << 64) % n)
        while True:
            w = self._word()
            if w < limit:
                return w % n

    def between(self, lo: int, hi: int) -> int:
        """An integer in [lo, hi]."""
        return lo + self.below(hi - lo + 1)

    def chance(self, p: float) -> bool:
        return self.below(1_000_000) < int(round(p * 1_000_000))

    def choice(self, seq):
        seq = list(seq)
        return seq[self.below(len(seq))]

    def shuffle(self, seq) -> list:
        out = list(seq)
        for i in range(len(out) - 1, 0, -1):
            j = self.below(i + 1)
            out[i], out[j] = out[j], out[i]
        return out

    def sample(self, seq, k: int) -> list:
        return self.shuffle(seq)[:k]

    def token(self, n_hex: int = 12) -> str:
        out = ""
        while len(out) < n_hex:
            out += f"{self._word():016x}"
        return out[:n_hex]

    def sub(self, name: str) -> "Draw":
        return Draw(hashlib.sha256(self._key + b"/" + name.encode("utf-8")).digest())


def canonical(obj) -> bytes:
    """Canonical JSON (SPEC conventions): sorted keys, no spaces, UTF-8."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(obj) -> str:
    return hashlib.sha256(canonical(obj)).hexdigest()


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def files_digest(tree: dict, exclude=()) -> str:
    """Digest of a file-tree state's files ({"workspace": {path: entry}, "shared": {path: entry}}) as (content digest,
    executable bit) per path, leaving out every path in `exclude` and everything under an excluded folder. A file
    added, removed, changed or made executable outside `exclude` changes it (the collateral check of family B)."""
    excl = tuple(exclude)

    def kept(path: str) -> bool:
        return not any(path == e or path.startswith(e.rstrip("/") + "/") for e in excl)

    out = {}
    for area in ("workspace", "shared"):
        for path, entry in tree.get(area, {}).items():
            name = path if area == "workspace" else "../shared/" + path
            if kept(name):
                out[name] = [entry.get("sha256"), bool(entry.get("exec")), entry.get("link")]
    return digest(out)


# ---- the world base -------------------------------------------------------------------------------------------------

class World:
    """What every world shares: identity, the seed check, drafts (the tasks this world offers, as dicts; tasks.py
    turns them into Task records), objective(i) / oracle(i) (SPEC 17.2) and the canonical bytes. Subclasses set
    `family`, `kind` and implement initial_state, state, start, stop, reset, endpoints, grant_spec, make_drafts and
    drive."""

    family = ""
    kind = ""
    poor = False

    def __init__(self, seed: int, variant: str, app: str, theme: str, skin: str, planted: bool):
        split_of(seed)
        if variant not in VARIANTS and not (variant in SERVICE_VARIANTS and self.family == "C"):
            raise WorldError(f"variant is one of {', '.join(VARIANTS)} (and, for family C, "
                             f"{', '.join(SERVICE_VARIANTS)})")
        self.seed, self.variant, self.app, self.theme, self.skin, self.planted = \
            seed, variant, app, theme, skin, bool(planted)
        self._drafts = None

    def key(self, *names) -> bytes:
        return key(self.seed, self.family, self.app, self.theme, *names)

    def identity(self) -> dict:
        return {"family": self.family, "kind": self.kind, "app": self.app, "theme": self.theme, "skin": self.skin,
                "variant": self.variant, "seed": self.seed, "planted": self.planted}

    def drafts(self) -> list:
        if self._drafts is None:
            self._drafts = self.make_drafts()
        return self._drafts

    def draft(self, template: str) -> dict | None:
        for d in self.drafts():
            if d["template"] == template:
                return d
        return None

    def objective(self, index: int) -> str:
        return self.drafts()[index]["objectives"][0]

    def oracle(self, index: int) -> dict:
        d = self.drafts()[index]
        return {"targets": d.get("targets", []), "check": d["check"], "plans": d["plans"], "expect": d["expect"]}

    def layout(self) -> dict:
        """What the world looks like beyond its state (skin knobs, names): part of world_bytes."""
        return {}

    def world_bytes(self) -> bytes:
        return canonical({"identity": self.identity(), "initial": self.initial_state(), "layout": self.layout(),
                          "drafts": self.drafts()})

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.stop()


# ---- the loopback server --------------------------------------------------------------------------------------------

class _Server(http.server.ThreadingHTTPServer):
    daemon_threads = False          # every request thread is joined by server_close (block_on_close)
    block_on_close = True
    allow_reuse_address = False

    def server_bind(self):          # no name lookup (getfqdn can take seconds); the address is a literal
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[0], self.server_address[1]


class QuietHandler(http.server.BaseHTTPRequestHandler):
    """A request handler that logs nothing and drops a silent connection after 5 s, so a browser's idle preconnect
    socket never keeps stop() waiting."""
    timeout = 5
    protocol_version = "HTTP/1.0"
    server_version = "world"
    sys_version = ""

    def log_message(self, format, *args):     # the stdlib's signature
        return


class LoopbackServer:
    """One HTTP server bound to 127.0.0.1 on a port the OS chooses, served by one thread; stop() shuts it down,
    joins every request thread and the serving thread. Nothing else is ever bound."""

    HOST = "127.0.0.1"

    def __init__(self, handler_class, name: str):
        self.handler_class = handler_class
        self.name = name
        self.httpd = None
        self.thread = None

    @property
    def port(self) -> int:
        if self.httpd is None:
            raise WorldError("the server is not started")
        return self.httpd.server_address[1]

    @property
    def origin(self) -> str:
        return f"http://{self.HOST}:{self.port}"

    def start(self) -> None:
        if self.httpd is not None:
            return
        self.httpd = _Server((self.HOST, 0), self.handler_class)
        self.thread = threading.Thread(target=self.httpd.serve_forever, kwargs={"poll_interval": 0.05},
                                       name=f"nervous-world-{self.name}", daemon=False)
        self.thread.start()

    def stop(self) -> None:
        httpd, thread = self.httpd, self.thread
        self.httpd = self.thread = None
        if httpd is None:
            return
        httpd.shutdown()
        httpd.server_close()
        thread.join(timeout=10)


__all__ = ["Draw", "ECHO_DROP_RATE", "FAMILIES", "FAULT_RATE", "LABEL", "LoopbackServer", "MIRROR_LAGS",
           "PUBLIC_SPLITS", "QuietHandler", "SEALED_SPLITS", "SEED_RANGES", "SERVICE_VARIANTS", "STREAM", "VARIANTS", "World", "WorldError", "canonical", "digest",
           "files_digest", "key", "label_seed", "sha", "split_of"]
