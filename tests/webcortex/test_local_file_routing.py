"""Public CLI routes and owner talk entry points. Every search is handled by a local corpus."""
from contextlib import closing
from dataclasses import replace
import json
import re
from types import SimpleNamespace

import pytest

from neuroscifi import cli
from neuroscifi.dialogue import turn
from neuroscifi.instance import cli as instance_cli, store
from neuroscifi.nervous import config, grants
from neuroscifi.webcortex import cli as web_cli, state
from test_orchestrator import QUESTION, T0, corpus, serve


RENAME = "Rename notes.txt to ideas.txt in my workspace"
MOVE = "Move ledger.csv to archive.csv in my workspace"


@pytest.fixture
def local(tmp_path, web, monkeypatch):
    folder = tmp_path / "workspace"
    folder.mkdir()
    (folder / "notes.txt").write_bytes(b"original")
    (folder / "ledger.csv").write_bytes(b"untouched")
    path = tmp_path / "test.sqlite"
    provider, queries = corpus(), []
    search = provider.search

    def record(query, *args, **kwargs):
        queries.append(query.text)
        return search(query, *args, **kwargs)

    monkeypatch.setattr(provider, "search", record)
    monkeypatch.setattr(instance_cli, "time", SimpleNamespace(time=lambda: T0 + 10))
    monkeypatch.setattr(web_cli, "SERVICES_OPTIONS",
                        {"fixture": serve(web), "providers": [provider], "clock": lambda: T0 + 10})
    with closing(store.create(path, T0)) as db:
        state.set_config(db, {"enabled": True, "min_domain_interval": 0}, T0)
        yield db, path, folder, queries


def ask(path, words, *flags):
    return cli.main(["web", "ask", "--db", str(path), *flags, words])


def grant(db, folder):
    return grants.grant(db, {"environment": "files", "scope_value": str(folder), "risk_max": "persistent"},
                        T0, by="owner_cli")


def untouched(local):
    db, _, folder, queries = local
    assert queries == []
    assert db.execute("SELECT mode, status FROM web_tasks").fetchall() == []
    assert {p.name: p.read_bytes() for p in folder.iterdir()} == {"notes.txt": b"original", "ledger.csv": b"untouched"}


@pytest.mark.parametrize("enabled", [True, False])
@pytest.mark.parametrize("flags", [(), ("--queue",), ("--web", "--queue")])
def test_no_grant_never_sends_the_filenames_to_research(local, capsys, enabled, flags):
    db, path, _, _ = local
    state.set_config(db, {"enabled": enabled}, T0)
    rc = ask(path, RENAME, *flags)
    untouched(local)
    assert rc == 2
    message = capsys.readouterr().err
    assert re.search(r"allow|grant", message, re.I) and "--enable" not in message


@pytest.mark.parametrize("unusable", ["revoked", "halted", "other_environment"])
def test_no_eligible_place_is_a_local_refusal(local, capsys, unusable):
    db, path, folder, _ = local
    if unusable == "other_environment":
        grants.grant(db, {"environment": "web", "scope_value": "example.org", "risk_max": "observe"},
                     T0, by="owner_cli")
    else:
        gid = grant(db, folder)
        if unusable == "revoked":
            grants.revoke(db, gid, T0 + 1, by="owner_cli")
        else:
            with store.write(db):
                config.write_row(db, replace(config.load(db).config, halted=True), T0 + 1, by="owner_cli")
    rc = ask(path, MOVE, "--queue")
    untouched(local)
    assert rc == 2 and re.search(r"allow|grant|paus|halt|stopped", capsys.readouterr().err, re.I)


@pytest.mark.parametrize("surface", ["voice", "console"])
def test_owner_talk_still_gives_local_guidance_before_any_model_call(local, surface):
    db = local[0]
    out = turn.answer(db, RENAME, T0, surface=surface, spoken=surface == "voice", gateway=object())
    assert out["kind"] == "talk" and out["said"] == turn.ALLOW_FIRST
    untouched(local)


def test_live_grant_still_queues_an_action(local, capsys):
    db, path, folder, queries = local
    grant(db, folder)
    state.set_config(db, {"enabled": False}, T0)
    assert ask(path, RENAME, "--queue") == 0
    assert json.loads(capsys.readouterr().out)["mode"] == "act"
    assert db.execute("SELECT mode FROM web_tasks").fetchall() == [("act",)] and not queries


@pytest.mark.parametrize("question", [QUESTION, "How do I rename a file in Python?"])
def test_explicit_research_still_reaches_the_fixture_provider(local, question):
    db, path, _, queries = local
    assert ask(path, question, "--web") == 0
    assert queries and db.execute("SELECT count(*) FROM web_tasks WHERE mode != 'act'").fetchone()[0] == 1


@pytest.mark.parametrize("command", ['Rename "notes.txt" to "ideas.txt"', "Move snapshot.sqlite to backup.sqlite",
                                     "Please rename the file notes.xyz to ideas.xyz in my workspace"])
def test_local_operands_are_not_search_terms(local, command):
    assert ask(local[1], command, "--queue") == 2
    untouched(local)
