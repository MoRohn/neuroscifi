"""A paired device asks for a save (owner decision of 2026-12-28: the owner's own paired devices are honoured).

The phone's request reaches the home through the real Pocket bridge, the home verifies the packet and delivers it to
an enrolled recipient through the signed mesh, and the phone reads the result. Simulated: the phone is an HTTP client
and the recipient a second scratch individual on loopback; no physical phone or second computer is involved.

Kept: a phone not marked as the owner's stays read-only, a grant that does not name `pocket` admits nothing, and a
phone has no route that makes a grant."""
import hashlib
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))       # tests/: the Pocket bridge fixture
from test_pocket_research import Spark, submit  # noqa: E402

from neuroscifi.nervous import grants  # noqa: E402
from neuroscifi.nervous.levels import sandbox  # noqa: E402
from neuroscifi.webcortex import orchestrator, services, state  # noqa: E402
from neuroscifi.webcortex.fixtureweb import FixtureWeb  # noqa: E402
from mesh_testkit import close_pair, make_pair  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "webcortex"))
from test_assistance import paper  # noqa: E402

ASK = ("Find the latest meeting packet for Cove City Council at http://city.example/. Check whether it was revised,"
       " find the water items and their page numbers. Save it in my work folder on laptop.")


@pytest.fixture
def home(tmp_path, monkeypatch):
    """One home individual reached by the Pocket bridge and by an enrolled recipient labelled laptop."""
    monkeypatch.setattr(sandbox, "available", lambda: None)
    pair = make_pair(tmp_path)
    try:
        (tmp_path / "pocket").mkdir()
        spark = Spark(tmp_path / "pocket")
        try:
            spark.server.instance_db, spark.instance = str(pair.home_path), pair.home_path
            state.set_config(pair.db, {"enabled": True, "pocket_research": True, "min_domain_interval": 0}, time.time())
            yield pair, spark
        finally:
            spark.close()
    finally:
        close_pair(pair)


def packet(site):
    data = paper("Cove City Council Meeting Packet - Revised - August 14, 2026", "Item 8 - water")
    site.add("city.example", "/", '<main><iframe src="http://records.example/list"></iframe></main>')
    site.add("records.example", "/list", '<main><a href="/file">Meeting packet PDF Revised August 14, 2026</a></main>')
    site.add_redirect("records.example", "/file", "http://files.example/doc.pdf")
    site.add("files.example", "/doc.pdf", data, content_type="application/pdf")
    return data


def paired(spark, own):
    status, phone = spark.req("pair", {"code": "invite"})
    assert status == 201
    if own:
        assert spark.server.store.own(spark.server.store.label(phone["key"]), on=True) is True
    return phone["key"]


@pytest.mark.parametrize("case", ["own", "not_own", "grant_without_pocket", "revoked"])
def test_a_save_asked_from_a_paired_device(home, case):
    pair, spark = home
    env = pair.ready()
    if case == "grant_without_pocket":
        grants.revoke(pair.db, env.grant_id, time.time(), by="owner_cli")
        grants.grant(pair.db, {"device": pair.device_id, "environment": "files", "scope_value": str(pair.workspace),
                               "risk_max": "persistent", "origins": ["console", "cli"]}, time.time(), by="owner_cli")
    if case == "revoked":
        grants.revoke(pair.db, env.grant_id, time.time(), by="owner_cli")
    pair.run_device(wait=0.15)
    phone = paired(spark, own=case != "not_own")
    with FixtureWeb() as site:
        data = packet(site)
        name = "document-" + hashlib.sha256(data).hexdigest()[:20] + ".pdf"
        code, task = submit(spark, phone, ASK)
        assert code == 201 and "id" in task, task
        svc = services.build(pair.db, pair.home_path, fixture=site, providers=[])
        try:
            done = orchestrator.run(pair.db, task["id"], svc)
        finally:
            svc.close()
        status, seen = spark.req("research_get", {"id": task["id"]}, phone)      # what reached the asking phone
        assert status == 200
        text = seen["report"]["answer"][0]["text"]
        assert "p. 2 — Item 8 - water" in text and "2026-08-14" in text and "Marked revised." in text
        sent = pair.db.execute("SELECT count(*) FROM nervous_requests").fetchone()[0]
        if case == "own":
            assert done["status"] == "completed", text
            assert (pair.workspace / name).read_bytes() == data                  # independent read at the destination
            assert (pair.workspace / name).stat().st_mode & 0o777 == 0o600
            assert [p.name for p in pair.workspace.iterdir()] == [name] and sent == 1
            assert f"Verified {name} in work on laptop." in text
        else:
            assert done["status"] == "partial", text
            assert not list(pair.workspace.iterdir()) and sent == 0
            assert "Verified document-" not in text
            assert ("marked as yours" in text) == (case == "not_own")


def test_a_phone_has_no_route_that_grants(home):
    pair, spark = home
    phone = paired(spark, own=True)
    for route in ("nervous_grant", "grant", "grants", "nervous/grant", "own"):
        assert spark.req(route, {"path": str(pair.workspace), "device": "laptop"}, phone)[0] in (403, 404)
    assert not pair.db.execute("SELECT 1 FROM nervous_grants").fetchone()
