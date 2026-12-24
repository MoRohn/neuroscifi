"""The device's side of the mesh (NERVOUS SPEC 15.2-15.8): enrolment, adverts, skill sync, and the pull loop that
performs one home-decided operation at a time (`nsf nervous mesh embody`; `python -m neuroscifi.nervous.mesh.embody`).

The device has no listener. It calls its home (protocol.post, loopback only in this landing), signs every message
with its key and checks every answer against the home key it pinned at enrolment; an answer that does not verify is
refused `bad_home_signature` and counted in `Embodiment.refused` (vocab.EMBODY_REFUSALS), with everything else it
refuses of what the home sent:

1. the request kind: perceive, perform and verify_read are performed; halt stops; reflex is `kind_not_built` here;
2. the grant copy: signed by the pinned home key (`grant_copy`), naming this device (`not_this_device`: a grant of
   another device is never acted under, SPEC 6.7), unexpired (`grant_expired`);
3. the operation against the copy: authority.matches (`out_of_scope`) and authority.classify within its risk
   (`risk_above_grant`); a secret-valued operation (`secret_stays_home`: secrets never cross);
4. its own owner's allow-list (store.allow): an environment kind, a place, levels and a highest risk the device owner
   set on the device; nothing the home sends widens it (`not_allowed_here`);
5. at most once: a request id it started before is never performed again (`redelivered`, answered "unknown");
6. the stop switch (a home-signed halt) and the task's cancel state, before performing and in one heartbeat right
   before the operation (`halted`, `cancelled`).

Then it performs through its local providers (levels.available_providers with the local registry) in its local
sandbox, verifies locally (verify.verify with an independent file read), and answers with the effect, the observation
digests, the redacted percept summary (protocol.redacted) and the verdict. A result the home cannot take now is
queued (store.enqueue) and offered again before anything new; a result the home refuses (`lease_lost`) is dropped:
the home ended that step, and it is never performed again.

Without a home (none pinned, not enrolled, revoked, or unreachable) the device does nothing at all.
"""

from __future__ import annotations

from collections import Counter
import hashlib
import platform
import sys
import time

from ...webcortex import signing
from .. import authority, levels, places, verify, vocab
from . import labels, protocol, store, sync
from .protocol import Refused

ADVERT_SECONDS = 600
_EFFECT_FACT = 200


class Offline(Exception):
    """The home could not be reached (or answered something that is not a mesh answer)."""


class Embodiment:
    """This device's embodiment of its home's agent, for the individual file `individual` on the device."""

    def __init__(self, individual, *, clock=time.time, transport=protocol.post, factories=None):
        self.individual = str(individual)
        self.db = store.connect(store.embodiment_path(individual))
        self.key = signing.SparkKey.load_or_create(store.key_path(individual))
        self.clock, self.transport = clock, transport
        self.factories = factories
        from ..documents import Receiver
        self.documents = Receiver()
        self.okular = False
        self.refused: Counter = Counter()
        self.halted = False
        self._cancel = False

    def close(self) -> None:
        self.db.close()

    # -- calling the home --
    def _refuse(self, reason: str, detail: str = ""):
        self.refused[reason] += 1
        return Refused(reason, detail)

    def call(self, path: str, payload: dict) -> tuple[int, dict]:
        """One signed message to the home; (status, verified answer). Offline when unreachable; Refused
        `bad_home_signature` for an answer the pinned key did not sign. A verified `revoked` forgets the copies."""
        home = store.home(self.db)
        if home is None or home["state"] == "revoked":
            raise Offline("this device has no home to answer")
        body = protocol.dumps({**payload, "n": store.next_counter(self.db)})
        headers = protocol.sign_request(self.key, home["device"], path, body, self.clock())
        try:
            status, answer_headers, data = self.transport(home["url"], path, body, headers)
        except (OSError, ValueError) as error:
            raise Offline(str(error)) from None
        if status == 503:                 # the home's listener is full: unsigned, it says only "later" (out of reach)
            raise Offline("the home is busy")
        if not protocol.response_verified(home["home_key"], status, path, headers["X-NSF-Nonce"], data,
                                          answer_headers.get(protocol.HOME_HEADER)):
            raise self._refuse("bad_home_signature")
        try:
            answer = protocol.loads(data, protocol.MAX_RESPONSE_BYTES)
        except Refused:
            raise Offline("the home's answer is not a mesh answer") from None
        refusal = answer.get("refused")
        if refusal == "revoked":
            store.forget_home_copies(self.db, self.clock())
        elif refusal is None and home["state"] == "pending":
            store.set_state(self.db, "enrolled", self.clock())
        return status, answer

    # -- enrolment --
    def enrol(self, line: str, label: str) -> dict:
        """Ask the home of the invite `line` to let this device embody its agent; {"device", "fingerprint"} for the
        owner to compare at home. Offline / ValueError on failure. Nothing is enrolled until the owner approves."""
        invite = protocol.parse_invite(line)
        if invite is None:
            raise ValueError("that is not an enrolment line of `nsf nervous mesh invite`")
        if store.home(self.db) is not None:
            raise ValueError("this device asked a home already; a new home is a new device (a new individual)")
        if labels.label_reason(label) is not None:          # R-14: the home refuses it too, never trusting this check
            raise ValueError(labels.label_reason(label))
        body = protocol.dumps({
            "challenge": invite["challenge"], "alg": signing.ED25519, "public_key": signing.b64(self.key.public),
            "label": label,
            "signature": signing.b64(self.key.sign(signing.canonical_install_challenge(
                invite["challenge"], invite["home_fingerprint"], self.key.fingerprint, invite["expires"])))})
        try:
            status, headers, data = self.transport(invite["url"], "/mesh/enrol", body, {})
        except (OSError, ValueError) as error:
            raise Offline(str(error)) from None
        if status == 503:
            raise Offline("the home is busy: ask again in a minute")
        answer = protocol.loads(data, protocol.MAX_RESPONSE_BYTES)
        if status != 200:          # nothing is pinned or trusted from a refusal: the device simply does not enrol
            raise ValueError(f"the home refused: {answer.get('refused')}")
        home = answer.get("home") or {}
        try:
            home_key = signing.unb64(home.get("key"))
        except (ValueError, TypeError):
            home_key = b""
        if len(home_key) != 32 or signing.fingerprint(signing.ED25519, home_key) != invite["home_fingerprint"] \
                or not protocol.response_verified(home_key, status, "/mesh/enrol", invite["challenge"], data,
                                                  headers.get(protocol.HOME_HEADER)):
            raise self._refuse("bad_home_signature", "the answer is not from the home of that line")
        store.pin_home(self.db, invite["url"], home_key, invite["home_fingerprint"], answer["device"], label,
                       self.clock())
        return {"device": answer["device"], "fingerprint": self.key.fingerprint}

    # -- the advert --
    def advert(self) -> dict:
        """What this device can do (SPEC 15.4): per environment kind its owner allowed, the levels and provider class
        names whose `available` passes there; os, arch, capabilities. No path, no file name."""
        home = store.home(self.db)
        kinds: dict = {}
        for place in store.allowed(self.db):
            root = place["scope_value"] if place["scope_kind"] == "path_prefix" else None
            if place["environment"] in ("files", "terminal") and root is None:
                continue
            try:
                env = levels.Environment(place["environment"], "advert:" + place["environment"],
                                         home["device"] if home else "home", "advert", root)
            except ValueError:
                continue
            for provider in levels.available_providers(env, context=self._context(),
                                                       factories=self._factories()):
                if provider.level in place["levels"]:
                    kinds.setdefault(env.kind, {})[provider.level] = type(provider).__name__
                provider.close()
        capabilities = sorted({f"env.{k}" for k in kinds} | {f"level.{lv}" for v in kinds.values() for lv in v}
                              & set(vocab.DEVICE_CAPABILITIES))
        os_word = {"linux": "linux", "darwin": "macos"}.get(sys.platform)
        arch = {"arm64": "aarch64", "aarch64": "aarch64", "x86_64": "x86_64", "amd64": "x86_64"}.get(
            platform.machine().lower())
        if os_word:
            capabilities.append(f"os.{os_word}")
        if arch:
            capabilities.append(f"arch.{arch}")
        return {"capabilities": sorted(set(capabilities)), "levels": {k: sorted(v) for k, v in sorted(kinds.items())},
                "providers": {k: sorted(set(v.values())) for k, v in sorted(kinds.items())}, "os": os_word,
                "arch": arch, "at": int(self.clock())}

    def send_advert(self) -> dict:
        return self.call("/mesh/advert", {"advert": self.advert()})[1]

    def sync(self) -> dict:
        status, answer = self.call("/mesh/sync", {"vector": sync.vector(self.db)})
        if status != 200:
            return answer
        return sync.apply(self.db, answer, store.home(self.db)["home_key"], self.clock())

    # -- the pull loop --
    def _factories(self):
        return self.factories if self.factories is not None else levels.providers()

    def _context(self) -> dict:
        return {"clock": self.clock, "db_path": self.individual, "secrets": (), "task_id": None}

    def flush(self) -> int:
        """Offer the queued results again; returns how many the home took or refused (both leave the queue)."""
        gone = 0
        for request_id, message in store.queued(self.db):
            try:
                self.call("/mesh/result", message)
            except Offline:
                break
            store.dequeue(self.db, request_id)
            gone += 1
        return gone

    def once(self, wait: float = 0) -> str:
        """One pull: what happened, a word: `no_home`, `offline`, `pending`, `revoked`, `halted`, `idle`,
        `refused`, or the request kind performed."""
        home = store.home(self.db)
        if home is None or home["state"] == "revoked":
            return "no_home" if home is None else "revoked"
        try:
            self.flush()
            status, answer = self.call("/mesh/next", {"wait": wait})
        except Offline:
            return "offline"
        except Refused:
            return "refused"
        if status != 200:
            return answer.get("refused") if answer.get("refused") in ("pending", "revoked") else "refused"
        if "halt" in answer:
            halt = answer["halt"]
            message = signing.canonical_halt(halt.get("device", ""), halt.get("at", 0))
            if signing.verify(signing.ED25519, home["home_key"], signing.unb64(halt.get("signature", "x")), message):
                self.halted = True
                return "halted"
            self._refuse("bad_home_signature")
            return "refused"
        self.halted = False
        envelope = answer.get("request")
        if envelope is None:
            return "idle"
        message = self.handle(envelope)
        try:
            self.call("/mesh/result", message)
        except Offline:
            store.enqueue(self.db, envelope["id"], message, self.clock())
        return envelope["kind"]

    def run(self, stop, *, wait: float = protocol.LONG_POLL, pause: float = 5.0) -> None:
        """Pull until `stop()` (a threading.Event's is_set, or the owner's Ctrl+C): long polls while the home answers,
        a pause while it does not, nothing at all without a home. Adverts at start and every ADVERT_SECONDS."""
        last_advert = None
        while not stop():
            if store.home(self.db) is None or store.home(self.db)["state"] == "revoked":
                return
            now = self.clock()
            try:
                if last_advert is None or now - last_advert >= ADVERT_SECONDS:
                    self.send_advert()
                    self.sync()
                    last_advert = now
            except (Offline, Refused):
                pass
            what = self.once(wait)
            if what in ("offline", "pending", "refused", "halted"):
                end = time.monotonic() + pause
                while not stop() and time.monotonic() < end:
                    time.sleep(0.1)

    # -- one request --
    def handle(self, envelope: dict) -> dict:
        """The /mesh/result message for one claimed request (module docstring); never raises for what it holds."""
        request_id = envelope.get("id")
        try:
            result = self._perform(envelope)
            state = "done"
        except Refused as refusal:
            self.refused[refusal.reason] += 1
            result, state = {"refused": refusal.reason}, "failed"
        except Exception as error:                 # a provider's failure is the device's, not the home's
            result, state = {"refused": "level_unavailable", "error": type(error).__name__}, "failed"
        digest = hashlib.sha256(protocol.dumps(result)).hexdigest()
        if isinstance(request_id, str):
            store.finish(self.db, request_id, digest, self.clock())
        return {"id": request_id, "state": state, "result": result}

    def _grant(self, body):
        home = store.home(self.db)
        copy = body.get("grant")
        if not protocol.grant_copy_verified(home["home_key"], copy):
            raise Refused("grant_copy")
        grant = protocol.grant_of(copy["grant"])
        if grant.device != home["device"]:
            raise Refused("not_this_device")
        if not grant.live(self.clock()):
            raise Refused("grant_expired")
        store.put_grant(self.db, grant.id, copy, self.clock())
        return grant

    def _allowed(self, op, env, kind: str) -> bool:
        """Whether the device owner's allow-list covers the operation (or, for a perceive, the place)."""
        for place in store.allowed(self.db):
            if place["environment"] != env.kind:
                continue
            row = authority.Grant("allow", env.device, env.kind, place["scope_kind"], place["scope_value"],
                                  place["risk_max"], (), False, False, {}, None, 0.0, "owner_cli")
            if op is None:
                if env.root is not None and place["scope_kind"] == "path_prefix" \
                        and authority.path_within(env.root, place["scope_value"]):
                    return True
                continue
            if op.level in place["levels"] and authority.matches(row, op, env) \
                    and authority.rank(authority.classify(op, env, row)) <= authority.rank(place["risk_max"]):
                return True
        return False

    def _heartbeat(self, request_id: str) -> None:
        try:
            _, answer = self.call("/mesh/next", {"holding": request_id})
        except (Offline, Refused):
            return
        if answer.get("halt"):
            self.halted = True
        self._cancel = bool(answer.get("cancel")) or not answer.get("lease", True)

    def _stopped(self) -> bool:
        return self.halted or self._cancel

    def _viewer(self, envelope, grant, op):
        # Receiver opt-in is process-local. A path from the sender is never accepted.
        from .. import viewer
        from ..levels import Operation, Target
        import os
        if (not self.okular or not self.documents.last or self.halted or envelope.get("cancel")
                or grant.environment != "desktop" or grant.scope_kind != "application"
                or grant.scope_value != "Okular" or not grant.live_session or not authority.local_only(grant)
                or op.level != "structure" or op.targets != (Target("application", "Okular"),)):
            raise Refused("not_allowed_here")
        env, name, digest = self.documents.last
        page = op.args.get("page")
        path = os.path.join(env.root, name)
        read = Operation("read_file", "cli", "verify", "read", 0, (Target("path", path),), {"path": name})
        if (op.args.get("folder_grant") != env.grant_id or op.args["saved_document"] != digest
                or not name.endswith(".pdf") or not self._allowed(read, env, "perform")
                or os.path.realpath(path) != path):
            raise Refused("out_of_scope")
        if not store.start(self.db, envelope["id"], self.clock()):
            raise Refused("redelivered")
        self._cancel = False
        self._heartbeat(envelope["id"])

        def intact():
            info = verify.read_files(env.root, [name]).get(name)
            return isinstance(info, dict) and info["sha256"] == digest
        if self._stopped() or not intact() or not viewer.present(path, page, self._stopped) or not intact():
            raise Refused("level_unavailable")
        return {"effect": {"result": "performed", "error": None, "ms": 0,
                           "facts": {"sha256": digest, "visible_page": page}},
                "verdict": {"verdict": "pass", "channel": "independent"}}

    def _perform(self, envelope: dict) -> dict:
        kind, body, request_id = envelope.get("kind"), envelope.get("body") or {}, envelope.get("id")
        if kind not in vocab.REQUEST_KINDS or not isinstance(request_id, str):
            raise Refused("kind_not_built")
        if kind == "halt":
            self.halted = True
            return {"halted": True}
        if kind == "reflex":
            raise Refused("kind_not_built", "a reflex is run on a device from a later wave")
        grant = self._grant(body)
        env = places.environment(grant)
        level = body.get("level")
        op = protocol.op_of(body["op"]) if body.get("op") is not None else None
        if kind == "perform":
            if op is None:
                raise Refused("out_of_scope")
            if op.value_source == "secret":
                raise Refused("secret_stays_home")
            if not authority.matches(grant, op, env) or authority.touches_protected(grant, op,
                                                                                   store.protected(self.db)):
                raise Refused("out_of_scope")       # lane S2b: never this device's own files, whatever the rows say
            if authority.rank(authority.classify(op, env, grant)) > authority.rank(grant.risk_max):
                raise Refused("risk_above_grant")
            level = op.level
        if kind == "perform" and op.kind == "navigate" and "saved_document" in op.args:
            return self._viewer(envelope, grant, op)
        if not self._allowed(op if kind == "perform" else None, env, kind):
            raise Refused("not_allowed_here")
        if level not in vocab.LEVELS:
            raise Refused("level_unavailable")
        if self.halted:
            raise Refused("halted")
        if envelope.get("cancel"):
            raise Refused("cancelled")
        if not store.start(self.db, request_id, self.clock()):
            raise Refused("redelivered", "this device started that request before; it is never performed twice")
        providers = [p for p in levels.available_providers(env, context=self._context(), factories=self._factories())]
        chosen = next((p for p in providers if p.level == level), None)
        for p in providers:
            if p is not chosen:
                p.close()
        if chosen is None:
            raise Refused("level_unavailable")
        try:
            before = chosen.perceive(env)
            if kind != "perform":
                return {"after": protocol.redacted(before), "before": before.digest}
            self._cancel = False
            self._heartbeat(request_id)
            if self._stopped():
                raise Refused("halted" if self.halted else "cancelled")
            if "document" in op.args and op.kind == "write_file":
                try:
                    effect = self.documents.accept(op, env, self._stopped)
                except (OSError, ValueError):
                    raise Refused("out_of_scope") from None
            else:
                effect = chosen.perform(op, env, stop=self._stopped)
            after = chosen.perceive(env)
        finally:
            chosen.close()
        paths = [p["path"] for p in op.predicates if isinstance(p.get("path"), str)]
        files = verify.read_files(env.root, paths) if env.root and paths else None
        verdict = verify.verify(op.predicates, (), before, after, channel="independent", target=op.target,
                                op=op.kind, files=files)
        return {"effect": {"result": effect.result, "error": effect.error, "ms": effect.ms,
                           "facts": _plain(effect.facts),
                           "undo": None if effect.undo is None else {"undo": effect.undo.get("undo"),
                                                                     "path": effect.undo.get("path")}},
                "before": before.digest, "after": protocol.redacted(after),
                "verdict": {"verdict": verdict.verdict, "failed": list(verdict.failed),
                            "unexpected": verdict.unexpected, "error": verdict.error, "channel": verdict.channel}}


def _plain(facts: dict) -> dict:
    """An effect's facts as they cross: scalar values only, strings cut, never a FORBIDDEN_KEYS key."""
    out = {}
    for k, v in sorted((facts or {}).items()):
        if not isinstance(k, str) or k in protocol.FORBIDDEN_KEYS:
            continue
        if isinstance(v, str):
            out[k] = v[:_EFFECT_FACT]
        elif isinstance(v, (bool, int, float)) or v is None:
            out[k] = v
    return out


def main(argv=None) -> int:
    import argparse
    import threading
    parser = argparse.ArgumentParser(prog="python -m neuroscifi.nervous.mesh.embody")
    parser.add_argument("--db", required=True)
    args = parser.parse_args(argv)
    device = Embodiment(args.db)
    stop = threading.Event()
    try:
        device.run(stop.is_set)
    except KeyboardInterrupt:
        stop.set()
    finally:
        device.close()
    return 0


__all__ = ["ADVERT_SECONDS", "Embodiment", "Offline", "main"]

if __name__ == "__main__":
    raise SystemExit(main())
