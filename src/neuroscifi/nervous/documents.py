"""A create-only public document transfer. One bounded in-memory assembly per recipient, no network on receipt."""
import base64
from dataclasses import replace
import hashlib
import os
import re
import secrets
import time

from ..webcortex import safety
from . import authority, config, intake, loop, places, verify
from .levels import Effect, Operation, Target, cli, sandbox
from .mesh import delegate, labels, protocol

CHUNK = 9000
LIMIT = 5_000_000


def _valid(data, kind):
    if not 0 < len(data) <= LIMIT:
        return False
    if kind == "pdf":
        return data.startswith(b"%PDF-") and b"%%EOF" in data[-1024:] and not re.search(
            rb"/(?:JavaScript|JS|Launch|EmbeddedFiles?|RichMedia|XFA|SubmitForm)\b", data)
    if kind != "csv":
        return False
    import csv
    import io
    try:
        reader = csv.reader(io.StringIO(data.decode("utf8")), strict=True)
        size = 0
        for i, row in enumerate(reader):
            size = size or len(row)
            if (len(row) != size or not 2 <= size <= 100 or i > 50000 or
                    any(safety.unsafe_cell(v) for v in row)):
                return False
        return size > 0
    except (csv.Error, ValueError):
        return False


class Receiver:
    """Only called after the normal grant, device allow-list, lease, cancellation and risk checks."""

    def __init__(self):
        self.pending = None
        self.last = None

    def accept(self, op, env, stop):
        a = op.args
        name, digest, pos, total = (a.get(k) for k in ("path", "document", "offset", "size"))
        if (op.kind != "write_file" or op.verb != "create" or op.level != "cli" or op.how != "write"
                or env.kind != "files" or not isinstance(digest, str) or not re.fullmatch("[0-9a-f]{64}", digest)
                or name not in (f"document-{digest[:20]}.pdf", f"document-{digest[:20]}.csv")
                or op.targets != (Target("path", os.path.join(env.root, name)),)
                or type(pos) is not int or type(total) is not int or not 0 <= pos < total <= LIMIT
                or not isinstance(a.get("segment"), str) or len(a["segment"]) > CHUNK * 2):
            raise cli.Refused("invalid document")
        try:
            data = base64.b64decode(a["segment"], validate=True)
        except ValueError:
            raise cli.Refused("invalid segment") from None
        key = (env.grant_id, env.root, digest, name, total, a.get("transfer"))
        if not pos:
            self.pending = (key, time.monotonic(), bytearray())
        current, start, buf = self.pending or (None, 0, None)
        if (key != current or time.monotonic()-start > 180 or pos != len(buf)
                or len(data) != min(CHUNK, total-pos) or stop()):
            self.pending = None
            raise cli.Refused("interrupted document")
        buf.extend(data)
        if len(buf) < total:
            return Effect("performed", None, 0, {"received": len(buf)})
        self.pending = None
        if hashlib.sha256(buf).hexdigest() != digest or not _valid(buf, name.split(".")[-1]):
            raise cli.Refused("document failed validation")
        effect = publish(env.root, name, buf, digest, stop)
        self.last = (env, name, digest)
        return effect


def publish(root, name, data, digest, stop):
    """Pin the directory. Link a complete private file without replacing an existing name, even on a race."""
    fd, name, _ = cli._parent(root, cli._contained(root, name))
    temp = ".nsf-" + secrets.token_hex(16)
    try:
        previous = cli._lstat(fd, name)
        if previous is not None:
            import stat
            if not stat.S_ISREG(previous.st_mode) or previous.st_nlink != 1:
                raise cli.Refused("destination occupied")
        else:
            handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=fd)
            try:
                with os.fdopen(handle, "wb") as file:
                    file.write(data)
                    file.flush()
                    os.fsync(file.fileno())
                if stop():
                    raise cli.Refused("cancelled")
                os.link(temp, name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            finally:
                os.unlink(temp, dir_fd=fd)
            os.fsync(fd)
        if cli._hash_at(fd, name) != digest:
            raise cli.Refused("destination occupied")
        return Effect("performed", None, 0, {"sha256": digest, "received": len(data)})
    finally:
        os.close(fd)


def _paired(run, goal) -> bool:
    """Whether this task was asked from a paired device the owner marked as their own (set at submission from the
    Pocket bridge's own record, never from the request): the one case in which a task with a pairing family acts."""
    return bool(goal.get("own_device") and run.family is not None and run.origin in ("pocket", "pocket-voice"))


def deliver(run, goal, data, digest):
    from ..webcortex import state
    paired = _paired(run, goal)
    if (not goal.get("permit") or run.resumed or not goal["target"] or
            not (paired or (run.family is None and run.origin in ("console", "cli", "voice", "owner")))):
        return None, "This request cannot write to that device."
    folder, label = goal["target"]
    if not _valid(data, goal["kind"]) or hashlib.sha256(data).hexdigest() != digest:
        return None, "File type, size or integrity check failed."

    def selected():
        if label.casefold() == "home":
            return "home"
        choices = [dev for n, dev in labels.enrolled_labels(run.db).items() if n.casefold() == label.casefold()]
        return choices[0] if len(choices) == 1 else None

    device = selected()
    if not device:
        return None, "No enrolled computer matches that label."
    grants = [g for g in authority.load(run.db, device=device, environment="files")
              if g.live(run.clock()) and g.scope_kind == "path_prefix" and run.origin in g.origins
              and (intake.place_name(g) or "").casefold() == folder.casefold()]
    if len(grants) != 1:
        return None, "No unique live grant matches the requested folder on that device."
    grant = grants[0]
    env = places.environment(grant)
    name = f"document-{digest[:20]}.{goal['kind']}"
    op = Operation("write_file", "cli", "create", "write", 0, (Target("path", os.path.join(env.root, name)),),
                   {"path": name, "document": digest, "size": len(data), "transfer": secrets.token_hex(12)},
                   "param", digest, predicates=({"p": "file_digest", "path": name, "sha256": digest},))
    ctx = authority.TaskContext(run.id, run.origin, run.family, loop.digest(run.objective), ceiling="persistent",
                                intentions={0: "create"}, params={0: {digest: digest}}, reserve={"steps": 1},
                                owner_device=paired)
    values = loop.secret_values(run.db)
    local = device == "home"
    provider = cli.CliProvider() if local else delegate.RemoteProvider("cli", context={
        "task_id": run.id, "db_path": run.services_db_path(), "clock": run.clock, "secret_values": values})
    start = last = time.monotonic()

    def stopped():
        row = run.db.execute("SELECT cancel_requested, lease_holder FROM web_tasks WHERE id=?", (run.id,)).fetchone()
        return (not row or row[0] or row[1] != run.holder or time.monotonic()-start > 150 or time.monotonic()-last > 7 or
                run.elapsed() >= run.budget.max_seconds or selected() != device or config.load(run.db).inert or
                not state.get_config(run.db).enabled or
                not any(g.id == grant.id and g.live(run.clock()) for g in authority.load(run.db, device=device)))

    uncertain = (None, "Save not confirmed. Check the destination before retrying.")
    try:
        if not local:
            protocol.screen(data.decode("latin1"), secrets=tuple(values.values()))
        decision = authority.decide(run.db, ctx, op, env, run.clock(),
                                    level_reason=lambda _, e: provider.available(e), sandbox_reason=sandbox.available)
        if not decision.allowed or decision.grant_id != grant.id or decision.risk != "persistent":
            return None, f"Save unavailable ({decision.reason or 'grant mismatch'})."
        run.event("decision", {"document_create": digest, "device": device}, "reading")
        if stopped():
            return uncertain
        if local:
            publish(env.root, name, data, digest, stopped)
            check = verify.read_files(env.root, [name])[name]
            ok = isinstance(check, dict) and check["sha256"] == digest
        else:
            for pos in range(0, len(data), CHUNK):
                run.check()
                chunk = base64.b64encode(data[pos:pos+CHUNK]).decode("ascii")
                part = replace(op, args=op.args | {"offset": pos, "segment": chunk},
                               predicates=op.predicates if pos+CHUNK >= len(data) else ())
                effect = provider.perform(part, env, stop=stopped)
                if effect.result != "performed" or effect.facts.get("received") != min(pos+CHUNK, len(data)):
                    return uncertain
                last = time.monotonic()
                run.renew()
            ok = effect.facts.get("sha256") == digest and effect.facts.get("device_verdict") == "pass"
        if not ok or stopped():
            return uncertain
        run.save(saved_document={"name": name, "grant": grant.id, "device": device, "sha256": digest})
        return name, None
    except (OSError, ValueError, protocol.Refused):
        return uncertain
    finally:
        provider.close()


def show(run, ref, page):
    """An independent, reversible application grant, plus a still-valid grant for the exact saved document."""
    paired = _paired(run, run.checkpoint.get("assistance") or {})
    if run.resumed or not (paired or (run.family is None and run.origin in ("console", "cli", "owner", "voice"))):
        return False
    device, digest = ref["device"], ref["sha256"]
    if device == "home" or not ref["name"].endswith(".pdf"):
        return False

    def live():
        return [g for g in authority.load(run.db, device=device) if g.live(run.clock()) and run.origin in g.origins]

    apps = [g for g in live() if g.environment == "desktop" and g.scope_kind == "application"
            and g.scope_value == "Okular" and g.live_session and authority.local_only(g) and not g.detail.get("cua")]
    if len(apps) != 1:
        return False
    app = apps[0]
    env = places.environment(app)
    remote = delegate.RemoteProvider("structure", context={"task_id": run.id, "db_path": run.services_db_path(),
                                                          "clock": run.clock, "secret_values": loop.secret_values(run.db)})
    started = time.monotonic()

    def stopped():
        row = run.db.execute("SELECT cancel_requested, lease_holder FROM web_tasks WHERE id=?", (run.id,)).fetchone()
        return (not row or row[0] or row[1] != run.holder or time.monotonic()-started > 8 or
                run.elapsed() >= run.budget.max_seconds or config.load(run.db).inert or
                not {app.id, ref["grant"]} <= {g.id for g in live()})

    try:
        op = Operation("navigate", "structure", "navigate", "go_to", 0, (Target("application", "Okular"),),
                       {"saved_document": digest, "folder_grant": ref["grant"], "page": page}, "param", "document")
        ctx = authority.TaskContext(run.id, run.origin, run.family if paired else None, loop.digest(run.objective),
                                    ceiling="reversible", intentions={0: "navigate"}, params={0: {"document": digest}},
                                    owner_device=paired)
        if stopped():
            return False
        decision = authority.decide(run.db, ctx, op, env, run.clock(), level_reason=lambda _, e: remote.device_reason(e),
                                    sandbox_reason=sandbox.available)
        if not decision.allowed or decision.grant_id != app.id or decision.risk != "reversible":
            return False
        effect = remote.perform(op, env, stop=stopped)
        return (effect.result == "performed" and effect.facts.get("device_verdict") == "pass"
                and effect.facts.get("sha256") == digest and effect.facts.get("visible_page") == page and not stopped())
    except (OSError, ValueError, protocol.Refused):
        return False
    finally:
        remote.close()
