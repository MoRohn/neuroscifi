"""What the mesh's tests share (lane N13): two scratch individuals on this machine, A (the home) and B (a device),
the home's listener on 127.0.0.1:0 in a thread, B's embodiment, enrolment through the owner's approval, B's owner's
allow-list, a grant naming B, and a transport that keeps every body exchanged (for the privacy scan of SPEC 15.6).

Loopback only: nothing listens on another address and nothing reaches the network."""
from __future__ import annotations

import os
import sys
import threading
import time
from contextlib import closing
from dataclasses import dataclass, field
from pathlib import Path

import pytest

pytest.importorskip("cryptography", reason="the mesh signs with the crypto extra")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))       # tests/nervous: the schema tests' row helpers
from test_nervous_schema_30 import task_row  # noqa: E402
from test_nervous_schema_31 import skill_row  # noqa: E402

from neuroscifi.instance import store  # noqa: E402
from neuroscifi.nervous import authority, grants, levels, places, record  # noqa: E402
from neuroscifi.nervous.mesh import embody, home, protocol  # noqa: E402
from neuroscifi.nervous.mesh import store as device_store  # noqa: E402

SECRET = "hunter2-planted-secret-value"


@dataclass
class Wire:
    """protocol.post, keeping every (path, request body, response body), and able to kill a connection before the
    home reads a message (`drop`) or after it answered (`cut`)."""
    bodies: list = field(default_factory=list)
    cut: set = field(default_factory=set)          # the home gets the message; its answer is lost
    drop: set = field(default_factory=set)         # the message never reaches the home

    def __call__(self, url, path, body, headers, **kw):
        if path in self.drop:
            raise ConnectionResetError("the connection was killed before the home read the message")
        status, answer_headers, data = protocol.post(url, path, body, headers, **kw)
        self.bodies.append((path, body, data))
        if path in self.cut:
            raise ConnectionResetError("the connection was killed after the home answered")
        return status, answer_headers, data


@dataclass
class Pair:
    root: Path
    home_path: Path
    device_path: Path
    workspace: Path
    home: home.Home
    server: home.Server
    url: str
    wire: Wire
    device: embody.Embodiment
    db: object                         # the home's connection for the test
    threads: list = field(default_factory=list)
    stop: threading.Event = field(default_factory=threading.Event)
    extra: list = field(default_factory=list)

    @property
    def device_id(self) -> str:
        """B's id as B pinned it, read through a connection of the test's own: while run_device runs, the device
        thread uses `self.device.db`, and two threads on one sqlite3 connection share its cached statements (a read
        of the one `home` row then comes back None or half filled, on either thread)."""
        with closing(device_store.connect(device_store.embodiment_path(self.device_path))) as db:
            return device_store.home(db)["device"]

    def invite(self) -> str:
        challenge = protocol.nonce()
        expires = record.add_invite(self.db, challenge, time.time())
        return protocol.invite_line(self.url, self.home.key.fingerprint, challenge, expires)

    def enrol(self, label="laptop", approve=True) -> dict:
        asked = self.device.enrol(self.invite(), label)
        if approve:
            record.approve_device(self.db, asked["fingerprint"], time.time())
        return asked

    def allow(self, risk="persistent", levels_=("cli",), path=None):
        device_store.allow(self.device.db, "files", "path_prefix", str(path or self.workspace), risk, levels_,
                           time.time())

    def grant(self, risk="persistent", path=None, device=None) -> str:
        return grants.grant(self.db, {"device": device or self.device_id, "environment": "files",
                                      "scope_value": str(path or self.workspace), "risk_max": risk}, time.time(),
                            by="owner_cli")

    def env(self, grant_id):
        return places.environment([g for g in authority.load(self.db) if g.id == grant_id][0])

    def ready(self, risk="persistent"):
        """Enrolled, approved, allowed, advertised and granted: the env of the grant."""
        self.enrol()
        self.allow(risk)
        assert self.device.send_advert() == {"ok": True}
        return self.env(self.grant(risk))

    def run_device(self, wait=1.0):
        t = threading.Thread(target=self.device.run, args=(self.stop.is_set,), kwargs={"wait": wait, "pause": 0.2},
                             daemon=True)
        t.start()
        self.threads.append(t)

    def remote(self, env, **context):
        ctx = {"db_path": str(self.home_path), "clock": time.time, **context}
        found = levels.available_providers(env, context=ctx)
        return found


TASK = "11111111-2222-3333-4444-555555555555"


def write(db, sql, params=()):
    with store.write(db):
        db.execute(sql, params)


def action_task(db, task_id=TASK, **kw):
    """A running action task at home (web_tasks, mode `act`), as the runner holds one."""
    write(db, *task_row(task_id, status="acting", created_at=time.time() - 5, updated_at=time.time() - 5, **kw))


def active_skill(db, n: int, lineage: str, version: int = 1, origin_device: str = "home",
                 environment: str = "files") -> str:
    """An `active` skill at home, moved there by validation (N9's tables, written as its tests do)."""
    skill = "nk_" + f"{n:032x}"
    now = time.time()
    write(db, *skill_row(skill, lineage=lineage, version=version, state="eligible", reason="trials_passed",
                         origin_device=origin_device, environment=environment, created_at=now - 10,
                         state_at=now - 10, updated_at=now - 10))
    reason = "owner" if origin_device != "home" else "validated"
    write(db, "UPDATE nervous_skills SET state='active', reason=?, state_at=?, updated_at=? WHERE id=?",
          (reason, now, now, skill))
    return skill


def make_pair(tmp_path) -> Pair:
    root = tmp_path
    home_path, device_path = root / "a" / "a.sqlite", root / "b" / "b.sqlite"
    home_path.parent.mkdir()
    device_path.parent.mkdir()
    now = time.time()
    store.create(home_path, now).close()
    store.create(device_path, now).close()
    workspace = root / "b" / "work"
    workspace.mkdir()
    os.chmod(workspace, 0o755)
    h = home.Home(home_path)
    srv = home.server(h, "127.0.0.1", 0)
    thread = threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
    thread.start()
    wire = Wire()
    device = embody.Embodiment(device_path, transport=wire)
    db = store.connect(home_path)
    return Pair(root, home_path, device_path, workspace, h, srv, home.url_of(srv), wire, device, db, [thread])


def another_device(pair: Pair, name: str = "c", label: str = "tablet", approve: bool = True):
    """A third individual C embodying the same home (enrolled through the owner's approval); (Embodiment, its
    workspace). Closed by close_pair."""
    path = pair.root / name / f"{name}.sqlite"
    path.parent.mkdir()
    store.create(path, time.time()).close()
    workspace = path.parent / "work"
    workspace.mkdir()
    device = embody.Embodiment(path, transport=pair.wire)
    pair.extra.append(device)
    asked = device.enrol(pair.invite(), label)
    if approve:
        record.approve_device(pair.db, asked["fingerprint"], time.time())
    return device, workspace


def close_pair(pair: Pair) -> None:
    for device in pair.extra:
        device.close()
    pair.stop.set()
    for t in pair.threads[1:]:
        t.join(10)
    pair.server.shutdown()
    pair.server.server_close()
    pair.threads[0].join(10)
    pair.device.close()
    pair.db.close()
