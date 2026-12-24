"""The home's side of the mesh (NERVOUS SPEC 15.2-15.8): the handler of the devices' messages and the optional,
manual loopback listener (`nsf nervous mesh serve`; `python -m neuroscifi.nervous.mesh.home --db PATH`).

`Home.handle(path, headers, body)` answers one message and is the whole protocol; the listener only carries bytes to
it. Every message is refused before any work, and counted in `Home.refused` (vocab.MESH_REFUSALS), when it is
oversized, malformed, rate-limited, from an unknown key, wrongly signed, from a pending or revoked device, stale,
replayed (nonce or counter), or holds what never crosses devices. Every answer, refusals included, is signed with the
home key (signing.canonical_act_response), so a device learns of its revocation at its next call and can trust it.

Paths:
  /mesh/enrol   {challenge, alg, public_key, label, signature}: a device asks to embody the agent with the owner's
                one-time invite; the home checks the signature over signing.canonical_install_challenge and writes
                the device `pending`. Only the owner approves it (`nsf nervous approve FINGERPRINT`, at home). A
                label the rules of labels.py refuse (a common word, under 3 characters) is `malformed`; the label is
                a suggestion the owner sees and approves (ruling R-14).
  /mesh/advert  {n, advert}: what the device can do (environment kinds, levels, provider names, os, arch; no path).
  /mesh/next    {n, wait, holding}: the device's long poll (wait <= 25 s). It claims the oldest `sent` request (one
                conditional UPDATE: one winner), or with `holding` renews its lease and learns the task's cancel
                state. While the stop switch is on the answer is a home-signed halt (signing.canonical_halt).
  /mesh/result  {n, id, state, result}: the result of a request the signer holds a live lease on; a request not
                addressed to the signer is refused `not_addressed`, a lost lease `lease_lost`.
  /mesh/sync    {n, vector}: the skill copies the device should hold (sync.py).

The listener binds 127.0.0.1 (port 0 by default: an ephemeral port, printed). A non-loopback address is refused
unless the owner wrote that exact address in `<individual stem>.nervous/mesh-address` (absent by default; nothing of
NeuroSciFi writes it, and the agent's levels never see that folder; it is read only when it is this user's regular
file). Nothing starts it but the owner's command; there is no discovery, no mDNS and no scanning. Every request has a
size cap, a rate cap and a socket timeout: the rate is counted per device after its key and signature verified,
enrolment per source address and in all, the rate buckets are bounded, and the listener serves at most
protocol.MAX_CONCURRENT requests at once (a plain 503 past that).
"""

from __future__ import annotations

from collections import Counter, deque
import http.server
import ipaddress
import os
import re
import socket
from pathlib import Path
import stat
import threading
import time

from ...instance import store
from ...instance.errors import Conflict, ValidationError
from ...localserver import NoLookupBind
from ...webcortex import nodes, signing
from .. import config, environments, record, vocab
from . import labels, protocol, sync
from .protocol import Refused

ADDRESS_FILE = "mesh-address"
_ADVERT_KEYS = {"capabilities", "levels", "providers", "os", "arch", "at"}
_OS = ("linux", "macos")
_ARCH = ("aarch64", "x86_64")


def owner_address(db_path) -> str | None:
    """The one non-loopback address the owner allowed the listener (module docstring), or None."""
    path = environments.nervous_dir(db_path) / ADDRESS_FILE
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)      # a pipe is never waited on
    except OSError:
        return None
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o022 \
                or info.st_size > 64:
            return None
        return os.read(fd, 64).decode("ascii", "replace").strip() or None
    except OSError:
        return None
    finally:
        os.close(fd)


def check_bind(host: str, db_path) -> None:
    """ValueError unless `host` is loopback or the owner's exact address (module docstring)."""
    try:
        loopback = host == "localhost" or ipaddress.ip_address(host).is_loopback
    except ValueError:
        loopback = False
    if not loopback and owner_address(db_path) != host:
        raise ValueError(f"the mesh listens on this machine only (127.0.0.1); {host} would need your explicit "
                         f"setting in {environments.nervous_dir(db_path) / ADDRESS_FILE}")


class Home:
    """The handler of the devices' messages for one individual (module docstring). Thread-safe: each thread opens
    its own connection."""

    def __init__(self, db_path, *, key=None, clock=time.time, sleep=time.sleep):
        self.db_path = str(db_path)
        self.key = key if key is not None else signing.SparkKey.load_or_create(signing.key_path(db_path))
        self.clock, self.sleep = clock, sleep
        self.refused: Counter = Counter()
        self._local = threading.local()
        self._lock = threading.Lock()
        self._rate: dict = {}

    # -- plumbing --
    def db(self):
        db = getattr(self._local, "db", None)
        if db is None:
            db = self._local.db = store.connect(self.db_path)
        return db

    def close(self) -> None:
        db = getattr(self._local, "db", None)
        if db is not None:
            db.close()
            self._local.db = None

    def _limit(self, *limits: tuple[str, int]) -> None:
        """Count one message against each (bucket, per minute) of `limits`, all or none; Refused `rate_limited` when
        one is spent, or when a new bucket finds MAX_BUCKETS kept that are all still in their minute. A bucket is
        kept only for a message it counted."""
        now = time.monotonic()
        with self._lock:
            buckets = [(who, self._rate.get(who, deque()), per_minute) for who, per_minute in limits]
            for _, seen, _ in buckets:
                while seen and seen[0] < now - 60:
                    seen.popleft()
            if any(len(seen) >= per_minute for _, seen, per_minute in buckets):
                raise Refused("rate_limited")
            new = sum(who not in self._rate for who, _, _ in buckets)
            if new and len(self._rate) + new > protocol.MAX_BUCKETS:
                for who in [k for k, seen in self._rate.items() if not seen or seen[-1] < now - 60]:
                    del self._rate[who]
                if len(self._rate) + new > protocol.MAX_BUCKETS:
                    raise Refused("rate_limited")
            for who, seen, _ in buckets:
                seen.append(now)
                self._rate[who] = seen

    def refusal(self, path: str, reason: str) -> tuple[int, dict, bytes]:
        """The signed, counted answer to a message refused before it was read (the listener's own checks)."""
        self.refused[reason] += 1
        status, data = protocol.REFUSAL_STATUS[reason], protocol.dumps({"refused": reason})
        return status, {protocol.HOME_HEADER: protocol.response_signature(self.key, status, path, "", data)}, data

    def handle(self, path: str, headers, body: bytes, *, peer: str = "") -> tuple[int, dict, bytes]:
        """(status, headers, body) of the answer to one message from the source address `peer`; never raises for
        what a device sent."""
        used_nonce = ""
        try:
            if path not in protocol.PATHS:
                raise Refused("unknown_path")
            if path == "/mesh/enrol":
                self._limit(("enrol:" + str(peer)[:64], protocol.ENROL_PER_MINUTE),
                            ("enrol", protocol.ENROL_ALL_PER_MINUTE))
                out, used_nonce = self._enrol(body)
            else:
                used_nonce = headers.get("X-NSF-Nonce") or ""         # a refusal is bound to the message it answers
                used_nonce = used_nonce if signing.NONCE.fullmatch(used_nonce) else ""
                row, payload, used_nonce = self._authenticate(path, headers, body)
                out = {"/mesh/advert": self._advert, "/mesh/next": self._next, "/mesh/result": self._result,
                       "/mesh/sync": self._sync}[path](row, payload)
            status = 200
        except Refused as refusal:
            self.refused[refusal.reason] += 1
            status, out = refusal.status, {"refused": refusal.reason}
        data = protocol.dumps(out)
        return status, {protocol.HOME_HEADER: protocol.response_signature(self.key, status, path, used_nonce, data)}, \
            data

    def _authenticate(self, path, headers, body):
        """Every check before any work (module docstring); (device row, payload, nonce)."""
        if len(body) > (protocol.MAX_RESULT_BYTES if path == "/mesh/result" else protocol.MAX_REQUEST_BYTES):
            raise Refused("oversized")
        device_id, ts, used_nonce, signature = protocol.read_headers(headers)
        row = record.device(self.db(), device_id)
        if row is None:
            raise Refused("unknown_device")
        if not signing.verify(row["alg"], row["public_key"], signature,
                              signing.canonical_act_request(device_id, "POST", path, body, ts, used_nonce)):
            raise Refused("bad_signature")
        self._limit(("device:" + device_id, protocol.RATE_PER_MINUTE))     # the verified device's own minute
        if row["state"] != "enrolled":
            raise Refused(row["state"])                                   # pending, revoked
        now = self.clock()
        if abs(now - ts) > protocol.SKEW:
            raise Refused("stale")
        payload = protocol.loads(body, protocol.MAX_RESULT_BYTES)
        seen = record.see_message(self.db(), device_id, used_nonce, payload.get("n"), now)
        if seen is not None:
            raise Refused(seen)
        protocol.screen(payload)
        return row, payload, used_nonce

    # -- enrolment --
    def _enrol(self, body: bytes):
        payload = protocol.loads(body, protocol.MAX_REQUEST_BYTES)
        challenge, alg, label = payload.get("challenge"), payload.get("alg"), payload.get("label")
        if not isinstance(challenge, str) or not signing.NONCE.fullmatch(challenge) or alg != signing.ED25519 \
                or not isinstance(label, str):
            raise Refused("malformed")
        if labels.label_reason(label) is not None:              # R-14: never a common word or a short label
            raise Refused("malformed", labels.label_reason(label))
        try:
            public_key = signing.unb64(payload.get("public_key"))
            signature = signing.unb64(payload.get("signature"))
            signing.public_key(alg, public_key)
        except (ValueError, TypeError):
            raise Refused("bad_key") from None
        db, now = self.db(), self.clock()
        fingerprint = signing.fingerprint(alg, public_key)
        expires = record.take_invite(db, challenge, now)
        if expires is None:
            raise Refused("invite_unknown")
        message = signing.canonical_install_challenge(challenge, self.key.fingerprint, fingerprint, expires)
        if not signing.verify(alg, public_key, signature, message):
            raise Refused("bad_signature")
        device_id = nodes.device_digest(db, fingerprint)
        if labels.taken_reason(db, label) is not None:
            raise Refused("bad_key", "that key or label asked before")
        try:
            record.add_device(db, device_id, label, alg, public_key, fingerprint, now)
        except Conflict:
            raise Refused("bad_key", "that key or label asked before") from None
        except ValidationError:
            raise Refused("malformed") from None
        return {"device": device_id, "state": "pending", "fingerprint": fingerprint,
                "home": {"alg": signing.ED25519, "key": signing.b64(self.key.public),
                         "fingerprint": self.key.fingerprint}}, challenge

    # -- an enrolled device's messages --
    def _advert(self, row, payload):
        advert = payload.get("advert")
        if not isinstance(advert, dict) or not set(advert) <= _ADVERT_KEYS:
            raise Refused("malformed")
        levels, providers = advert.get("levels") or {}, advert.get("providers") or {}
        capabilities = advert.get("capabilities") or []
        if not isinstance(levels, dict) or not isinstance(providers, dict) or not isinstance(capabilities, list) \
                or not set(levels) <= set(vocab.ENVIRONMENT_KINDS) or not set(providers) <= set(levels) \
                or any(not isinstance(v, list) or not set(v) <= set(vocab.LEVELS) for v in levels.values()) \
                or not set(capabilities) <= set(vocab.DEVICE_CAPABILITIES) \
                or advert.get("os") not in (None, *_OS) or advert.get("arch") not in (None, *_ARCH):
            raise Refused("malformed")
        names = [n for v in providers.values() if isinstance(v, list) for n in v]
        if any(not isinstance(n, str) or not n.isidentifier() or len(n) > 64 for n in names) \
                or len(names) != sum(len(v) for v in providers.values()):
            raise Refused("crossing", "an advert names providers by their class name only, no path")
        record.put_advert(self.db(), row["id"], advert, self.clock())
        return {"ok": True}

    def _cancel(self, db, request_row) -> bool:
        if config.load(db).config.halted or request_row is None or request_row["state"] == "revoked":
            return True
        task_id = request_row["task_id"]
        body = request_row.get("body") or {}
        args = (body.get("op") or {}).get("args") or {}
        if "document" in args or "saved_document" in args:
            from .. import authority
            from ...webcortex import state
            # Recheck on claim and on the recipient's heartbeat, including between transfer segments.
            required = {body["env"]["grant_id"]}
            if "saved_document" in args:
                required.add(args.get("folder_grant"))
            active = {g.id for g in authority.load(db, device=request_row["device"]) if g.live(self.clock())}
            if not required <= active or not state.get_config(db).enabled or task_id is None:
                return True
        if task_id is None:
            return False
        found = db.execute("SELECT cancel_requested FROM web_tasks WHERE id=?", (task_id,)).fetchone()
        return found is None or bool(found[0])

    def _halt(self, row):
        at = int(self.clock())
        return {"halt": {"device": row["id"], "at": at,
                         "signature": signing.b64(self.key.sign(signing.canonical_halt(row["id"], at)))}}

    def _next(self, row, payload):
        db = self.db()
        holding = payload.get("holding")
        if holding is not None:
            if not isinstance(holding, str):
                raise Refused("malformed")
            found = record.request(db, holding)
            if found is None or found["device"] != row["id"]:
                raise Refused("not_addressed")
            renewed = record.renew_lease(db, holding, row["id"], self.clock(), protocol.LEASE_SECONDS)
            return {"holding": holding, "lease": renewed, "cancel": self._cancel(db, record.request(db, holding))}
        wait = payload.get("wait", 0)
        if isinstance(wait, bool) or not isinstance(wait, (int, float)) or not 0 <= wait <= protocol.LONG_POLL:
            raise Refused("malformed")
        deadline = time.monotonic() + wait
        while True:
            if config.load(db).config.halted:
                return self._halt(row)
            record.expire_requests(db, self.clock())
            claimed = record.claim_request(db, row["id"], row["id"], self.clock(), protocol.LEASE_SECONDS)
            if claimed is not None:
                return {"request": {"id": claimed["id"], "idem": claimed["idem"], "kind": claimed["kind"],
                                    "risk": claimed["risk"], "lease_expires_at": claimed["lease_expires_at"],
                                    "cancel": self._cancel(db, claimed), "body": claimed["body"]}}
            if time.monotonic() >= deadline:
                return {"request": None}
            self.sleep(0.05)

    def _result(self, row, payload):
        request_id, state, result = payload.get("id"), payload.get("state"), payload.get("result")
        if not isinstance(request_id, str) or state not in ("done", "failed") or not isinstance(result, dict):
            raise Refused("malformed")
        db = self.db()
        found = record.request(db, request_id)
        if found is not None and found["device"] == row["id"] and found["state"] == state \
                and found["result"] == result:
            return {"ok": True, "stored": True}                         # a result posted twice: the stored one
        refused = record.finish_request(db, request_id, row["id"], state, result, self.clock())
        if refused is not None:
            raise Refused(refused)
        return {"ok": True}

    def _sync(self, row, payload):
        vector = payload.get("vector")
        if not isinstance(vector, dict):
            raise Refused("malformed")
        answer = sync.copies_for(self.db(), row, vector, self.key, self.clock())
        record.put_vector(self.db(), row["id"], {k: v[0] for k, v in vector.items()
                                                 if isinstance(v, list) and v and isinstance(v[0], int)})
        return answer


# ---- the listener ----------------------------------------------------------------------------------------------------

class _Handler(http.server.BaseHTTPRequestHandler):
    home: Home
    timeout = protocol.TIMEOUT
    server_version = "nsf-mesh"
    sys_version = ""

    def _answer(self, status, headers, data):
        self.send_response(status)
        for name, value in headers.items():
            self.send_header(name, value)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):                                       # noqa: N802 (http.server's name)
        length = self.headers.get("Content-Length")
        if length is None or not length.isdigit() or int(length) > protocol.MAX_RESULT_BYTES:
            self.close_connection = True
            self._answer(*self.home.refusal(self.path[:64], "oversized" if length and length.isdigit()
                                            else "malformed"))
            return
        body = self.rfile.read(int(length))
        self._answer(*self.home.handle(self.path, self.headers, body, peer=str(self.client_address[0])))

    def do_GET(self):                                        # noqa: N802
        self.close_connection = True
        self._answer(*self.home.refusal(self.path[:64], "unknown_path"))

    def log_message(self, format, *args):                    # noqa: A002 (quiet: no request line in any log)
        return


BUSY = protocol.dumps({"busy": True})
DRAIN_BYTES = protocol.MAX_REQUEST_BYTES + 8192   # the most of a refused request read and thrown away: a request, its headers
DRAIN_SECONDS = 0.1           # the longest the accepting thread waits for it


def _drain(request) -> None:
    """Read (and drop) the request a busy listener refuses, so that closing does not reset the connection under
    the 503 on its way: stops at the end of the request, at EOF, at DRAIN_BYTES or after DRAIN_SECONDS in all.
    A request without a usable Content-Length (chunked, 7 or more digits, negative) is drained only to the end of
    its headers."""
    end = time.monotonic() + DRAIN_SECONDS
    seen = b""
    while len(seen) < DRAIN_BYTES:
        left = end - time.monotonic()
        if left <= 0:
            return
        request.settimeout(left)
        chunk = request.recv(DRAIN_BYTES - len(seen))
        if not chunk:
            return
        seen += chunk
        head, sep, body = seen.partition(b"\r\n\r\n")
        if sep:
            match = re.search(rb"(?im)^content-length:[ \t]*([0-9]{1,6})[ \t\r]*$", head)
            if len(body) >= (int(match.group(1)) if match else 0):
                return


class Server(NoLookupBind, http.server.ThreadingHTTPServer):
    """The listener (bound without a name lookup: localserver.NoLookupBind): one thread per request, at most
    protocol.MAX_CONCURRENT at once. Past that a connection gets a
    plain 503 (unsigned: the request is not acted on; the device takes it as the home being out of reach) from the
    accepting thread, and is closed after the request is read and dropped (to the end of its headers when it names no
    usable length), for at most DRAIN_BYTES and DRAIN_SECONDS
    (closing on a request still being sent would reset the connection under the 503); `busy` counts them."""
    daemon_threads = True
    request_queue_size = 16

    def __init__(self, *args, **kwargs):
        self._slots = threading.BoundedSemaphore(protocol.MAX_CONCURRENT)
        self.busy = 0
        super().__init__(*args, **kwargs)

    def process_request(self, request, client_address):
        if not self._slots.acquire(blocking=False):
            self.busy += 1
            try:
                request.settimeout(1.0)
                request.sendall(b"HTTP/1.1 503 Service Unavailable\r\nContent-Type: application/json\r\n"
                                b"Content-Length: " + str(len(BUSY)).encode() + b"\r\nConnection: close\r\n\r\n" + BUSY)
                request.shutdown(socket.SHUT_WR)
                _drain(request)
            except OSError:
                pass
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self._slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._slots.release()


def server(home: Home, host: str = "127.0.0.1", port: int = 0) -> Server:
    """The listener, bound and not yet serving (the caller runs `serve_forever`); ValueError for an address the owner
    did not allow (check_bind)."""
    check_bind(host, home.db_path)
    handler = type("Handler", (_Handler,), {"home": home})
    return Server((host, port), handler)


def url_of(srv: Server) -> str:
    host, port = srv.server_address[:2]
    return f"http://{host}:{port}" if ":" not in host else f"http://[{host}]:{port}"


def main(argv=None) -> int:
    import argparse
    parser = argparse.ArgumentParser(prog="python -m neuroscifi.nervous.mesh.home")
    parser.add_argument("--db", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=0)
    args = parser.parse_args(argv)
    return serve(Path(args.db), args.host, args.port)


def serve(db_path, host: str = "127.0.0.1", port: int = 0, *, say=print) -> int:
    """`nsf nervous mesh serve`: run the listener in the foreground until interrupted; 2 for a refused address."""
    home = Home(db_path)
    try:
        srv = server(home, host, port)
    except ValueError as refusal:
        say(str(refusal))
        return 2
    say(f"The mesh listens on {url_of(srv)} on your machine only; stop it with Ctrl+C.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()
        if home.refused:
            say("Refused before any work: " + ", ".join(f"{n} {r}" for r, n in sorted(home.refused.items()) if n)
                + ".")
        if srv.busy:
            say(f"Turned away while {protocol.MAX_CONCURRENT} requests were being served: {srv.busy}.")
    return 0


__all__ = ["ADDRESS_FILE", "Home", "Server", "check_bind", "main", "owner_address", "serve", "server", "url_of"]

if __name__ == "__main__":
    raise SystemExit(main())
