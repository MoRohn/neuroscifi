"""The home's provider for an environment of an enrolled device (NERVOUS SPEC 15.5): levels/__init__.py hands every
environment whose device is not `home` to `availability` here, so the runner perceives, grounds, decides and verifies
at home as for any place, and each operation is delegated, one at a time, to the device.

- `available(env)` is honest about the route: no such device, not enrolled or revoked, not in touch for
  OFFLINE_SECONDS, the level not advertised for that kind, a grant that does not name the device. authority.decide
  then refuses `level_unavailable` and the task falls back or tells the owner; nothing waits on a device that is gone.
- `perceive(env)` sends a `perceive` request and builds the home's percept from the redacted summary the device
  returns (protocol.percept_of: entities, affordances and facts; never a text block).
- `ground(...)` grounds at home with the level's own grounder (cli only in this landing), over that percept and the
  grant's folder; the device re-checks everything on its own disk before it performs.
- `perform(op, env, stop=...)` writes one `perform` request (record.send_request: the operation as decided, a
  home-signed copy of the grant naming the device, the level), and waits for its result. It is sent once: an
  operation that changes something is never re-sent (the schema refuses a second request for the step), and a
  request whose lease ran out after the device claimed it is a `detached` error (the step ends `interrupted_action`,
  AMENDMENTS D3). Only an operation that looks (risk `observe`, idempotent) is sent again, at most RETRIES times.
  An operation whose value is a secret is not sent at all: secrets never cross devices.
- While a request waits unclaimed, the stop switch or a cancel withdraws it (`revoked`); once claimed, the device
  learns the cancel state from its heartbeat.
"""

from __future__ import annotations

from dataclasses import replace
import re
import time

from ...instance import store
from ...webcortex import signing
from .. import authority, record, vocab
from ..levels import Effect
from . import protocol

PATIENCE = protocol.LEASE_SECONDS + protocol.LONG_POLL + 5      # real seconds the home waits on one request
OFFLINE_SECONDS = 3 * protocol.LONG_POLL + 15                    # a device silent this long is out of reach
RETRIES = 2
_UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")


class Unreachable(OSError):
    """A delegated perceive got no percept (the device refused it, or it expired)."""


def _ctx(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


def availability(env, *, context=None) -> list:
    """[(RemoteProvider, reason or None)] for an environment of a device: one per level the device advertised for
    the environment's kind, or one `cli` provider with the reason when the device cannot be used at all."""
    probe = RemoteProvider("cli", context=context)
    reason = probe.device_reason(env)
    if reason is not None:
        return [(probe, reason)]
    probe.close()
    found = []
    for level in probe.advertised(env):
        provider = RemoteProvider(level, context=context)
        found.append((provider, provider.available(env)))
    return found or [(RemoteProvider("cli", context=context), "the device offers no level for this kind of place")]


class RemoteProvider:
    """A level of a device, as the home sees it (module docstring)."""

    environments = vocab.ENVIRONMENT_KINDS

    def __init__(self, level: str, context=None):
        if level not in vocab.LEVELS:
            raise ValueError("a remote provider is one level of a device")
        self.level, self.context = level, context
        self._db = None
        self._env = None
        self.last = None              # the last result a device returned (for the runner's verification)
        self.last_refusal = None      # (the path, why) when the last ground refused the place (levels/cli.py)

    # -- plumbing --
    def _conn(self):
        if self._db is None:
            path = _ctx(self.context, "db_path")
            if path is None:
                raise Unreachable("the home's individual is not named")
            self._db = store.connect(path)
        return self._db

    def _now(self) -> float:
        clock = _ctx(self.context, "clock")
        return float(clock()) if callable(clock) else time.time()

    def close(self) -> None:
        if self._db is not None:
            self._db.close()
            self._db = None

    def _grant(self, env):
        found = [g for g in authority.load(self._conn(), device=env.device) if g.id == env.grant_id]
        return found[0] if found else None

    # -- the route --
    def device_reason(self, env) -> str | None:
        try:
            row = record.device(self._conn(), env.device)
        except Exception as error:                     # available never raises
            return f"the device could not be looked up ({type(error).__name__})"
        if row is None:
            return "no device of that name is enrolled with your machine"
        if row["state"] != "enrolled":
            return f"the device {row['label']} is {row['state']}"
        seen = row["last_seen"]
        if seen is None or self._now() - seen > OFFLINE_SECONDS:
            return f"the device {row['label']} is out of reach: it has not been in touch with your machine " + (
                "yet" if seen is None else f"for {int((self._now() - seen) // 60)} minutes")
        grant = self._grant(env)
        if grant is None or not grant.live(self._now()):
            return "no live grant of this place names the device"
        return None

    def advertised(self, env) -> list:
        row = record.device(self._conn(), env.device)
        levels = ((row or {}).get("advert") or {}).get("levels") or {}
        return [lv for lv in vocab.LEVELS if lv in (levels.get(env.kind) or [])]

    def available(self, env) -> str | None:
        try:
            reason = self.device_reason(env)
            if reason is not None:
                return reason
            if self.level not in self.advertised(env):
                return f"the device does not offer the {self.level} level for {env.kind} places"
            if self.level != "cli":
                return "in this version your machine grounds operations for a device at the cli level only"
            return None
        except Exception as error:
            return f"the device's level could not be checked ({type(error).__name__})"

    # -- one request --
    def _body(self, env, op):
        key = signing.SparkKey.load_or_create(signing.key_path(_ctx(self.context, "db_path")))
        grant = self._grant(env)
        if grant is None:
            raise Unreachable("no live grant of this place names the device")
        body = {"env": {"kind": env.kind, "id": env.id, "grant_id": env.grant_id}, "level": self.level,
                "grant": protocol.grant_copy(key, grant), "op": None if op is None else protocol.op_json(op)}
        values = _ctx(self.context, "secret_values", ()) or ()
        protocol.screen(body, secrets=tuple(values.values()) if isinstance(values, dict) else tuple(values))
        if len(protocol.dumps(body)) > protocol.MAX_REQUEST_BYTES:
            raise protocol.Refused("oversized")
        return body, grant

    def _wait(self, row, stop) -> dict:
        db = self._conn()
        deadline = time.monotonic() + PATIENCE
        while True:
            record.expire_requests(db, self._now())
            row = record.request(db, row["id"])
            if row["state"] in ("done", "failed", "expired", "revoked"):
                return row
            if row["state"] == "sent" and ((stop is not None and stop()) or time.monotonic() > deadline):
                if withdraw(db, row["id"], self._now()):
                    return record.request(db, row["id"])
            time.sleep(0.05)

    def _ask(self, env, kind, op, risk, stop, attempts):
        task_id = _ctx(self.context, "task_id")
        task_id = task_id if isinstance(task_id, str) and _UUID.fullmatch(task_id) else None
        body, _ = self._body(env, op)
        row = None
        for attempt in range(attempts):
            if attempt and (self.device_reason(env) is not None or (stop is not None and stop())):
                break                       # no retry to a device gone, or after a stop or cancel
            row = record.send_request(self._conn(), env.device, kind, risk, body, self._now(), task_id=task_id)
            row = self._wait(row, stop)
            if row["state"] in ("done", "failed") or (row["lease_holder"] is not None and risk != "observe"):
                break                       # answered, or claimed by the device: an operation that changes is sent once
        self.last = row
        return row

    # -- the provider contract --
    def perceive(self, env):
        self._env = env
        row = self._ask(env, "perceive", None, "observe", None, RETRIES)
        if row["state"] != "done":
            reason = (row["result"] or {}).get("refused") if row["result"] else row["state"]
            raise Unreachable(f"the device gave no percept ({reason})")
        try:
            return protocol.percept_of(row["result"]["after"], env.device, self._now())
        except (KeyError, TypeError, ValueError) as error:     # an older device's summary, or a malformed one
            raise Unreachable(f"the device's percept was refused: {error}") from None

    def ground(self, intention, how, target, value, percept):
        if self.level != "cli" or self._env is None or self._env.id != percept.env_id:
            return None
        from ..levels.cli import CliProvider
        grounder = CliProvider(context=None)
        # the cli grounder reads the place's folder and kind from its last perceive; here the place is the device's
        grounder._roots[percept.env_id], grounder._kinds[percept.env_id] = self._env.root, self._env.kind
        op = grounder.ground(intention, how, target, value, percept)
        self.last_refusal = grounder.last_refusal       # a path outside the device's folder: why, for the owner
        return op

    def perform(self, op, env, *, stop) -> Effect:
        if stop():
            return Effect("not_performed", None, 0)
        if op.value_source == "secret":
            return Effect("not_performed", None, 0, {"refused": "a secret's value never leaves your machine"})
        grant = self._grant(env)
        if grant is None:
            return Effect("not_performed", None, 0, {"refused": "no live grant of this place names the device"})
        if op.kind == "write_file" and isinstance(op.args.get("content"), str):
            # the runner keeps a parameter's literal in args["content"] (loop.relabel), a key that never crosses: the
            # device is sent the text itself, as the cli grounder writes it (the secret check above came first)
            args = {k: v for k, v in op.args.items() if k != "content"}
            op = replace(op, value_source="text", value_ref=op.args["content"], args=args)
        risk = authority.classify(op, env, grant)
        attempts = RETRIES if risk == "observe" and op.idempotent else 1
        started = time.monotonic()
        row = self._ask(env, "perform", op, risk, stop, attempts)
        ms = int((time.monotonic() - started) * 1000)
        if row["state"] == "done":
            effect = row["result"]["effect"]
            facts = dict(effect.get("facts") or {})
            facts["device_verdict"] = row["result"]["verdict"]["verdict"]
            return Effect(effect["result"], effect["error"], ms, facts, effect.get("undo"))
        if row["state"] == "failed":
            refused = (row["result"] or {}).get("refused")
            if refused == "redelivered":
                return Effect("error", "detached", ms, {"refused": "the device had started it before"})
            return Effect("not_performed", None, ms, {"refused": f"the device refused it ({refused})"})
        if row["state"] == "expired" and row["lease_holder"] is not None:
            return Effect("error", "detached", ms, {"refused": "the device took it and did not answer in time"})
        if row["state"] == "revoked":
            return Effect("not_performed", None, ms, {"refused": "withdrawn: stopped, cancelled or revoked"})
        return Effect("not_performed", None, ms, {"refused": "the device did not take it in time"})


def withdraw(db, request_id: str, now: float) -> bool:
    """A request no device claimed yet goes (`sent` -> `revoked`); False when one claimed it meanwhile."""
    from ...instance.errors import Conflict
    try:
        record.move(db, "nervous_requests", request_id, "state", "sent", "revoked", vocab.REQUEST_TRANSITIONS,
                    what="request", extra=(", updated_at=max(updated_at, ?)", (now,)))
        return True
    except Conflict:
        return False


__all__ = ["OFFLINE_SECONDS", "PATIENCE", "RETRIES", "RemoteProvider", "Unreachable", "availability", "withdraw"]
