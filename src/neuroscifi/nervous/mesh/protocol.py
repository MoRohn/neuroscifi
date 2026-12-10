"""The mesh's messages (NERVOUS SPEC 15.1, 15.3, 15.6).

Every message is an HTTP POST on loopback with a canonical JSON body (`dumps`: sorted keys, no spaces, UTF-8, no
NaN) and these headers:

  X-NSF-Device          the sender's device digest (16 hex; nodes.device_digest of its key fingerprint)
  X-NSF-Timestamp       integer seconds; within SKEW (signing.FRESH_SECONDS, 120 s) of the home's clock
  X-NSF-Nonce           16-64 of [A-Za-z0-9_-]; a nonce is accepted once per device (nervous_nonces)
  X-NSF-Signature       base64url Ed25519 over signing.canonical_act_request(device, "POST", path, body, ts, nonce)

and every body a device sends carries `"n"`, its message counter, which must exceed the last one the home accepted
(nervous_devices.counter): a captured message is refused as replayed by its nonce while it is fresh and by its
counter after. Every home response carries X-NSF-Home-Signature, base64url over signing.canonical_act_response(status,
path, the request's nonce, body): the device checks it against the home key it pinned at enrolment, so a response is
bound to the request it answers. The enrolment request (`/mesh/enrol`) is the one exception: it carries no headers but
the body signature over signing.canonical_install_challenge, made with the key it introduces.

Caps: a request body at most MAX_REQUEST_BYTES (16 KiB), a result at most MAX_RESULT_BYTES (64 KiB), a response at
most MAX_RESPONSE_BYTES; every socket has a TIMEOUT; the home allows RATE_PER_MINUTE messages a minute to each device
whose signature verified (counted after the check, so a forger never spends a device's minute), ENROL_PER_MINUTE
enrolment requests a minute from one source address and ENROL_ALL_PER_MINUTE from all together, keeps at most
MAX_BUCKETS rate buckets, and serves at most MAX_CONCURRENT requests at once (a 503, unsigned, past that: the device
takes it as the home being out of reach).

What crosses (SPEC 15.6, enforced by `screen` on every body either side sends, and by the builders here): operations
with their literal values (never a secret's value: an operation whose value is a secret stays at home), the
redacted percept summary (the model's percept.summary without text blocks: what the injection scan flagged is withheld
and its handles listed; workspace-relative paths only), digests, verdicts,
grant copies for the device addressed, skill copies (references, never episodes) and adverts (no path, no file
name). Never: a key named in FORBIDDEN_KEYS, a secret value the sender holds, an SQLite file, a capture id.
"""

from __future__ import annotations

from dataclasses import replace
import http.client
import json
import re
import secrets as _secrets
from types import MappingProxyType

from ...webcortex import signing
from .. import hygiene, vocab
from .. import percept as pc

MAX_REQUEST_BYTES = 16384
MAX_RESULT_BYTES = 65536
MAX_RESPONSE_BYTES = 65536
SKEW = signing.FRESH_SECONDS            # the clock skew bound between home and device, in seconds
LEASE_SECONDS = 60                      # a claimed request's lease (SPEC 15.5)
LONG_POLL = 25                          # the longest a /mesh/next waits for a request, in seconds
TIMEOUT = LONG_POLL + 10                # every socket's timeout, in seconds
CHALLENGE_SECONDS = 600                 # an invite's life (SPEC 15.2)
RATE_PER_MINUTE = 240                   # messages a verified device may send a minute
ENROL_PER_MINUTE = 10                   # enrolment requests a minute from one source address
ENROL_ALL_PER_MINUTE = 30               # enrolment requests a minute from every address together
MAX_BUCKETS = 1024                      # rate buckets the home keeps at most (expired ones go first)
MAX_CONCURRENT = 32                     # requests the listener serves at once; past that it answers 503
MAX_HEADER = 256
PATHS = ("/mesh/enrol", "/mesh/advert", "/mesh/next", "/mesh/result", "/mesh/sync")   # SPEC 15.3
LOOPBACK = ("127.0.0.1", "::1", "localhost")
HEADERS = ("X-NSF-Device", "X-NSF-Timestamp", "X-NSF-Nonce", "X-NSF-Signature")
HOME_HEADER = "X-NSF-Home-Signature"
REFUSAL_STATUS = MappingProxyType({"malformed": 400, "oversized": 413, "unknown_path": 404, "rate_limited": 429,
                                   "unknown_device": 401, "bad_signature": 401, "stale": 401, "replayed": 401,
                                   "counter_reused": 401, "pending": 401, "revoked": 401, "invite_unknown": 401,
                                   "bad_key": 400, "not_addressed": 403, "lease_lost": 409, "crossing": 422})
# Keys no body may hold anywhere (SPEC 15.6): raw text, captures, pictures, secret values, file contents.
FORBIDDEN_KEYS = frozenset({"text", "capture", "undo_capture", "screenshot", "image", "png", "jpeg", "base64",
                            "secret_values", "secrets_values", "content", "raw", "stdout", "stderr"})
# Facts of a percept that describe the device itself, not the granted place: they stay on the device.
LOCAL_FACTS = frozenset({"cwd"})
_DEVICE = re.compile(r"[0-9a-f]{16}")
_CAPTURE = re.compile(r"\bnc_[0-9a-f]{32}\b")
_INVITE = re.compile(r"nsf-invite:(http://(?:127\.0\.0\.1|\[::1\]|localhost):[0-9]{1,5})/"
                     r"([A-Za-z0-9_-]{22,64})/([0-9A-F]{4}(?:-[0-9A-F]{4}){7})/([0-9]{1,12})")


class Refused(Exception):
    """A message refused before any work; `reason` is a vocab.MESH_REFUSALS word (the home) or EMBODY_REFUSALS word
    (the device), and what is counted."""

    def __init__(self, reason: str, detail: str = ""):
        if reason not in vocab.MESH_REFUSALS and reason not in vocab.EMBODY_REFUSALS:
            raise ValueError(f"unknown mesh refusal {reason!r}")
        super().__init__(detail or reason)
        self.reason = reason

    @property
    def status(self) -> int:
        return REFUSAL_STATUS.get(self.reason, 403)


def dumps(value) -> bytes:
    return pc.canonical_bytes(value)


def loads(raw: bytes, limit: int = MAX_REQUEST_BYTES) -> dict:
    """The JSON object of a body; Refused `oversized` past `limit`, `malformed` for anything but canonical JSON."""
    if len(raw) > limit:
        raise Refused("oversized")
    try:
        value = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise Refused("malformed") from None
    if not isinstance(value, dict) or dumps(value) != raw:
        raise Refused("malformed", "a body is one canonical JSON object")
    return value


def nonce() -> str:
    return _secrets.token_urlsafe(18)


def sign_request(key, device: str, path: str, body: bytes, now: float, used_nonce: str | None = None) -> dict:
    """The four headers of a device's message."""
    used_nonce = used_nonce or nonce()
    ts = int(now)
    signature = key.sign(signing.canonical_act_request(device, "POST", path, body, ts, used_nonce))
    return {"X-NSF-Device": device, "X-NSF-Timestamp": str(ts), "X-NSF-Nonce": used_nonce,
            "X-NSF-Signature": signing.b64(signature)}


def read_headers(headers) -> tuple[str, int, str, bytes]:
    """(device, timestamp, nonce, signature) of a device's message; Refused `malformed` otherwise."""
    try:
        values = [headers.get(h) for h in HEADERS]
        if any(not isinstance(v, str) or len(v) > MAX_HEADER for v in values):
            raise ValueError
        device, ts, used_nonce, signature = values
        if not _DEVICE.fullmatch(device) or not re.fullmatch(r"[0-9]{1,12}", ts) \
                or not signing.NONCE.fullmatch(used_nonce):
            raise ValueError
        return device, int(ts), used_nonce, signing.unb64(signature)
    except ValueError:
        raise Refused("malformed", "the signed headers are missing or malformed") from None


def response_signature(key, status: int, path: str, used_nonce: str, body: bytes) -> str:
    return signing.b64(key.sign(signing.canonical_act_response(status, path, used_nonce, body)))


def response_verified(home_key: bytes, status: int, path: str, used_nonce: str, body: bytes, signature) -> bool:
    try:
        raw = signing.unb64(signature or "")
    except ValueError:
        return False
    return signing.verify(signing.ED25519, home_key, raw, signing.canonical_act_response(status, path, used_nonce,
                                                                                          body))


# ---- invites ---------------------------------------------------------------------------------------------------------

def invite_line(url: str, home_fingerprint: str, challenge: str, expires: int) -> str:
    """The enrolment line the owner carries from the home to the device (SPEC 15.2, without TLS in this landing)."""
    line = f"nsf-invite:{url}/{challenge}/{home_fingerprint}/{int(expires)}"
    if parse_invite(line) is None:
        raise ValueError("an invite names a loopback address, a challenge, the home key's fingerprint and an expiry")
    return line


def parse_invite(line) -> dict | None:
    """{"url", "challenge", "home_fingerprint", "expires"} of an invite line; None for anything else."""
    match = _INVITE.fullmatch(line.strip()) if isinstance(line, str) else None
    if match is None:
        return None
    url, challenge, fingerprint, expires = match.groups()
    if not signing.NONCE.fullmatch(challenge) or int(url.rsplit(":", 1)[1]) > 65535:
        return None
    return {"url": url, "challenge": challenge, "home_fingerprint": fingerprint, "expires": int(expires)}


# ---- what may cross --------------------------------------------------------------------------------------------------

def screen(value, *, secrets=(), _depth=0) -> None:
    """Refused `crossing` when a body holds a FORBIDDEN_KEYS key, a secret value of `secrets` (the sender's), the
    start of an SQLite file or a capture id, anywhere; else None."""
    if _depth > 32:
        raise Refused("crossing", "a body nests too deep")
    if isinstance(value, dict):
        for k, v in value.items():
            if not isinstance(k, str) or k in FORBIDDEN_KEYS:
                raise Refused("crossing", f"a body may not hold {k!r}")
            screen(v, secrets=secrets, _depth=_depth + 1)
    elif isinstance(value, (list, tuple)):
        for v in value:
            screen(v, secrets=secrets, _depth=_depth + 1)
    elif isinstance(value, str):
        if "SQLite format 3" in value or _CAPTURE.search(value):
            raise Refused("crossing", "a body may not hold a database or a capture")
        if any(s and len(s) >= 4 and s in value for s in secrets):
            raise Refused("crossing", "a body may not hold a secret's value")


def _unflagged_files(facts: dict) -> dict:
    """`facts` with every path of facts.files the injection scan flags left out (a key the model summary would show
    as `withheld#<n>`; facts.files maps paths to strings, so the path goes, and its entity carries the flag)."""
    files = facts.get("files")
    if not isinstance(files, dict) or not any(isinstance(k, str) and hygiene.flagged(k) for k in files):
        return facts
    return {**facts, "files": {k: v for k, v in files.items() if not (isinstance(k, str) and hygiene.flagged(k))}}


def redacted(p: pc.Percept) -> dict:
    """What of a percept crosses back to the home: its summary as the model would read it (percept.summary with
    for_model: the name and value of every entity the injection scan flagged withheld, flagged fact strings and keys
    withheld, a flagged path of facts.files left out; names and values cut to 200 characters, facts to 4 KiB), no
    text block, without the facts that describe the device itself (LOCAL_FACTS), and `injection`: the flagged entity
    handles (the device's own flags; the home rescans everything all the same, percept_of)."""
    facts = _unflagged_files(p.facts)
    if facts is not p.facts:
        p = replace(p, facts=facts, digest=pc.digest_of(p.env_kind, p.env_id, p.entities, p.text, facts))
    out = pc.summary(p, for_model=True)
    out.pop("text", None)
    out["facts"] = {k: v for k, v in out["facts"].items() if k not in LOCAL_FACTS}
    kept = {e["h"] for e in out["entities"]}
    out["injection"] = sorted(set(p.flags["injection"]) & kept)
    out["observed"] = p.digest
    return out


def percept_of(summary: dict, device: str, at: float) -> pc.Percept:
    """The home's percept of a device's redacted summary: its entities, affordances and facts, no text; the digest is
    the summary's own (the device's observation digest is `summary["observed"]`). ValueError for a malformed one.

    The home never trusts the device's flags alone (a device can under-report): every entity name and value is
    scanned again here (hygiene.flagged), as is every path of facts.files; `flags.injection` is the union of the
    device's `injection` handles, the entities it marked withheld and what the rescan found, and every flagged
    entity's name and value are withheld here as the device withholds them (so nothing flagged is a target or a value
    source at home), and a flagged path leaves facts.files. A summary without `injection` (a device older than this
    rule) is refused, not rescanned-only: the body is signed whole, so a device cannot have dropped it in transit,
    and a device that does not send it does not withhold flagged names either."""
    if not isinstance(summary, dict) or summary.get("schema") != pc.SUMMARY_SCHEMA:
        raise ValueError("not a percept summary")
    told = summary.get("injection")
    if not isinstance(told, list) or not all(isinstance(h, str) for h in told):
        raise ValueError("a device's percept names its flagged handles (`injection`): update the device")
    env = summary["env"]
    flagged = set(told)
    for e in summary["entities"]:
        if e.get("withheld") is not None or any(isinstance(e.get(k), str) and hygiene.flagged(e[k])
                                                for k in ("name", "value")):
            flagged.add(e["h"])
    entities = tuple(pc.Entity(e["h"], e["role"], None if e["h"] in flagged else e["name"],
                               None if e["h"] in flagged else e["value"], tuple(e["states"]), e["parent"], None)
                     for e in summary["entities"])
    if not flagged <= {e.h for e in entities}:
        raise ValueError("a device flagged a handle its percept does not hold")
    affordances = tuple(pc.Affordance(a["h"], tuple(a["verbs"]), tuple(a["levels"])) for a in summary["affordances"])
    facts = _unflagged_files(dict(summary["facts"]))
    digest = pc.digest_of(env["kind"], env["id"], entities, (), facts)
    flags = {"injection": sorted(flagged), "redacted": 0,
             "truncated": bool(summary.get("truncated") or summary.get("cut")), "capture": None}
    return pc.Percept(env["kind"], env["id"], device, env["class"], at, entities, affordances, (), facts,
                      {"ms": 0, "bytes": 0, "tokens": 0}, flags, digest)


# ---- operations and grants as they cross -----------------------------------------------------------------------------

OP_FIELDS = ("kind", "level", "verb", "how", "intention", "targets", "args", "value_source", "value_ref",
             "needs_network", "target", "predicates", "idempotent")


def op_json(op) -> dict:
    out = {name: getattr(op, name) for name in OP_FIELDS}
    out["targets"] = [[t.kind, list(t.value) if isinstance(t.value, tuple) else t.value] for t in op.targets]
    out["predicates"] = [dict(p) for p in op.predicates]
    out["args"] = dict(op.args)
    return out


def op_of(data: dict):
    """The levels.Operation of op_json's form; ValueError for anything else."""
    from ..levels import Operation, Target
    if not isinstance(data, dict) or set(data) != set(OP_FIELDS):
        raise ValueError("not an operation")
    targets = tuple(Target(k, tuple(v) if k == "argv" else v) for k, v in data["targets"])
    return Operation(data["kind"], data["level"], data["verb"], data["how"], data["intention"], targets,
                     dict(data["args"]), data["value_source"], data["value_ref"], data["needs_network"],
                     data["target"], tuple(dict(p) for p in data["predicates"]), data["idempotent"])


GRANT_FIELDS = ("id", "device", "environment", "scope_kind", "scope_value", "risk_max", "origins", "network",
                "live_session", "budget", "detail", "created_at", "created_by", "expires_at")


def grant_json(grant) -> dict:
    """The copy of a grant a device receives: every field that bounds what it allows, never a secret's value (a grant
    names secrets by name in `detail.secrets`; an operation using one stays at home)."""
    out = {name: getattr(grant, name) for name in GRANT_FIELDS}
    out["origins"] = list(grant.origins)
    out["budget"] = dict(grant.budget)
    out["detail"] = None if grant.detail is None else json.loads(json.dumps(dict(grant.detail)))
    out["network"], out["live_session"] = bool(grant.network), bool(grant.live_session)
    return out


def grant_of(data: dict):
    """The authority.Grant of a grant copy (never revoked: a revoked grant is not copied)."""
    from ..authority import Grant
    if not isinstance(data, dict) or set(data) != set(GRANT_FIELDS):
        raise ValueError("not a grant copy")
    values = dict(data)
    values["origins"] = tuple(values["origins"])
    values["budget"] = MappingProxyType(dict(values["budget"]))
    values["detail"] = None if values["detail"] is None else MappingProxyType(dict(values["detail"]))
    return Grant(**values)


def grant_copy(home_key, grant) -> dict:
    """{"grant", "signature"}: a grant naming one device, signed by the home over signing.canonical_grant_copy."""
    body = grant_json(grant)
    message = signing.canonical_grant_copy(grant.id, grant.device, dumps(body))
    return {"grant": body, "signature": signing.b64(home_key.sign(message))}


def grant_copy_verified(home_key: bytes, copy) -> bool:
    try:
        body, raw = copy["grant"], signing.unb64(copy["signature"])
        message = signing.canonical_grant_copy(body["id"], body["device"], dumps(body))
    except (KeyError, TypeError, ValueError):
        return False
    return signing.verify(signing.ED25519, home_key, raw, message)


# ---- the client ------------------------------------------------------------------------------------------------------

def post(url: str, path: str, body: bytes, headers: dict, *, timeout: float = TIMEOUT,
         limit: int = MAX_RESPONSE_BYTES) -> tuple[int, dict, bytes]:
    """One POST to a loopback home; (status, headers, body). OSError when it cannot be reached; ValueError for an
    address that is not loopback or a response past `limit`."""
    match = re.fullmatch(r"http://(127\.0\.0\.1|\[::1\]|localhost):([0-9]{1,5})", url)
    if match is None:
        raise ValueError("the home is reached on loopback only in this version")
    host = match.group(1).strip("[]")
    conn = http.client.HTTPConnection(host, int(match.group(2)), timeout=timeout)
    try:
        conn.request("POST", path, body=body, headers={**headers, "Content-Type": "application/json",
                                                      "Content-Length": str(len(body))})
        response = conn.getresponse()
        length = response.getheader("Content-Length")
        if length is None or not length.isdigit() or int(length) > limit:
            raise ValueError("a response names its length, within the cap")
        data = response.read(int(length))
        return response.status, {k: v for k, v in response.getheaders()}, data
    finally:
        conn.close()


__all__ = ["CHALLENGE_SECONDS", "ENROL_ALL_PER_MINUTE", "ENROL_PER_MINUTE", "FORBIDDEN_KEYS", "GRANT_FIELDS", "HEADERS",
           "HOME_HEADER", "PATHS", "LEASE_SECONDS", "LOCAL_FACTS", "LONG_POLL", "LOOPBACK", "MAX_BUCKETS",
           "MAX_CONCURRENT", "MAX_REQUEST_BYTES", "MAX_RESPONSE_BYTES",
           "MAX_RESULT_BYTES", "OP_FIELDS", "RATE_PER_MINUTE", "REFUSAL_STATUS", "Refused", "SKEW", "TIMEOUT",
           "dumps", "grant_copy", "grant_copy_verified", "grant_json", "grant_of", "invite_line", "loads", "nonce",
           "op_json", "op_of", "parse_invite", "percept_of", "post", "read_headers", "redacted", "response_signature",
           "response_verified", "screen", "sign_request"]
