"""Skill sync with version vectors (NERVOUS SPEC 15.7; lane N13): the home answers a vector with what differs, a
rollback at home reaches the device, copies of one lineage resolve the same way in any order, a copy the home did
not sign is refused, and a skill learned from device B's work (made active by the owner, AMENDMENTS F2) reaches
device C."""
import itertools
import json
import time

import pytest

from neuroscifi.nervous import record
from neuroscifi.nervous.mesh import sync
from neuroscifi.nervous.mesh import store as device_store

from mesh_testkit import active_skill, another_device, close_pair, make_pair, write


@pytest.fixture
def pair(tmp_path):
    p = make_pair(tmp_path)
    yield p
    close_pair(p)


def test_vector_delta(pair):
    pair.ready()
    active_skill(pair.db, 1, "1" * 16)
    active_skill(pair.db, 2, "2" * 16)
    active_skill(pair.db, 3, "3" * 16, environment="web")          # no web advert, no web grant: not sent
    row = record.device(pair.db, pair.device_id)
    answer = sync.copies_for(pair.db, row, {}, pair.home.key, time.time())
    assert [c["lineage"] for c in answer["skills"]] == ["1" * 16, "2" * 16] and answer["drop"] == []
    held = {"1" * 16: [1, "active"], "2" * 16: [1, "active"], "9" * 16: [4, "active"]}
    answer = sync.copies_for(pair.db, row, held, pair.home.key, time.time())
    assert answer == {"skills": [], "drop": ["9" * 16]}            # a lineage the home no longer holds goes


def test_rollback_propagates(pair):
    pair.ready()
    v1 = active_skill(pair.db, 1, "1" * 16, version=1)
    now = time.time()
    write(pair.db, "UPDATE nervous_skills SET state='superseded', reason='superseded_by_version', state_at=?, "
                   "updated_at=? WHERE id=?", (now, now, v1))
    v2 = active_skill(pair.db, 2, "1" * 16, version=2)
    assert pair.device.sync()["stored"] == 1 and sync.vector(pair.device.db) == {"1" * 16: [2, "active"]}
    now = time.time()
    write(pair.db, "UPDATE nervous_skills SET state='rolled_back', reason='owner', state_at=?, updated_at=? "
                   "WHERE id=?", (now, now, v2))
    write(pair.db, "UPDATE nervous_skills SET state='active', reason='restored_by_rollback', state_at=?, "
                   "updated_at=? WHERE id=?", (now, now, v1))
    assert pair.device.sync() == {"stored": 1, "dropped": 1, "refused": 0}
    assert sync.vector(pair.device.db) == {"1" * 16: [1, "active"]}
    write(pair.db, "UPDATE nervous_skills SET state='retired', reason='owner', state_at=?, updated_at=? WHERE id=?",
          (time.time(), time.time(), v1))
    assert pair.device.sync()["dropped"] == 1 and sync.vector(pair.device.db) == {}


def test_copies_of_one_lineage_resolve_the_same_in_any_order(pair):
    pair.ready()
    key = pair.home.key
    base = {"lineage": "4" * 16, "environment": "files", "verbs": ["organize"]}
    copies = [sync._sign(key, {**base, "version": v, "state": s, "body": {"k": b}})
              for v, s, b in [(1, "active", 1), (2, "active", 1), (2, "active", 2), (2, "retired", 1)]]
    finals = set()
    for order in itertools.permutations(copies):
        pair.device.db.execute("DELETE FROM skills")
        for copy in order:
            sync.apply(pair.device.db, {"skills": [copy]}, key.public, time.time())
        finals.add(json.dumps(sync.vector(pair.device.db), sort_keys=True))
    assert len(finals) == 1
    best = max(copies, key=lambda c: (c["version"], c["state"] in sync.TERMINAL, c["body_digest"]))
    assert all(not sync.newer(c, best) for c in copies)


def test_a_copy_the_home_did_not_sign_is_refused(pair):
    pair.ready()
    copy = sync._sign(pair.home.key, {"lineage": "5" * 16, "version": 1, "state": "active", "environment": "files",
                                      "verbs": [], "body": {"k": 1}})
    copy["body"] = {"k": 2}
    assert sync.apply(pair.device.db, {"skills": [copy]}, pair.home.key.public, time.time())["refused"] == 1
    copy = sync._sign(pair.device.key, {"lineage": "5" * 16, "version": 1, "state": "active",
                                        "environment": "files", "verbs": [], "body": {"k": 1}})
    assert sync.apply(pair.device.db, {"skills": [copy]}, pair.home.key.public, time.time())["refused"] == 1
    assert sync.vector(pair.device.db) == {}


def test_skill_from_device_b_reaches_device_c(pair):
    pair.ready()
    c, c_work = another_device(pair)
    device_store.allow(c.db, "files", "path_prefix", str(c_work), "persistent", ("cli",), time.time())
    assert c.send_advert() == {"ok": True}
    pair.grant(path=c_work, device=device_store.home(c.db)["device"])
    active_skill(pair.db, 7, "7" * 16, origin_device=pair.device_id)      # learned from B, activated by the owner
    assert pair.device.sync()["stored"] == 1 and c.sync()["stored"] == 1
    assert sync.vector(c.db) == {"7" * 16: [1, "active"]}
    vectors = {r["label"]: r["skill_vector"] for r in record.devices(pair.db)}
    assert vectors == {"laptop": {}, "tablet": {}}                         # the vector each sent before its copies
    pair.device.sync(), c.sync()
    assert {r["label"]: r["skill_vector"] for r in record.devices(pair.db)} == {"laptop": {"7" * 16: 1},
                                                                               "tablet": {"7" * 16: 1}}
