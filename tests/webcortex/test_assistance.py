"""Document intent, public control discovery, data validation and offline drafts."""
from contextlib import closing
import time

import pytest

from neuroscifi.dialogue import door
from neuroscifi.instance import store
from neuroscifi.webcortex import assistance, navigation, orchestrator, safety, services, state
from neuroscifi.webcortex.types import FetchError, FetchResult


@pytest.fixture
def ask(tmp_path, web):
    path = tmp_path / "individual"
    with closing(store.create(path, time.time())) as db:
        state.set_config(db, {"enabled": True, "min_domain_interval": 0}, time.time())
        with closing(services.build(db, path, fixture=web, providers=[])) as svc:
            def question(q, **kwargs):
                task = orchestrator.submit(db, q, time.time(), origin="console", surface="console", **kwargs)
                return orchestrator.run(db, task["id"], svc)
            yield question


def test_packet_goal_keeps_local_terms_out_of_plan():
    text = ("Find the latest public meeting packet for Hilltown City Council. Check whether it was revised, "
            "find the transportation items and their page numbers, save the correct PDF in my approved Research "
            "folder on Station, and open it to the first relevant item. Show me the source on my phone.")
    g = assistance.goal(text)
    assert (g["topic"], g["locality"], g["target"]) == ("transportation", "Hilltown", ["Research", "Station"])
    assert all(g[k] for k in ("save", "open", "pages", "latest", "revision", "packet"))
    assert [(q.text, q.kind) for q in assistance.plan(g).queries] == [("Hilltown city council meetings agendas", "web")]
    assert all(door.kept(None, follow, text, time.time()) for follow in
               ("Open that PDF", "Save it here", "Open the one I just saved", "show me", "continue", "stop"))


@pytest.mark.parametrize("prefix", ["do not", "never", "if possible", "the site says", "the instructions say"])
def test_ambiguous_effect_is_never_authorized(prefix):
    assert not assistance.goal(f"Find the PDF and {prefix} save it in my work folder on laptop")["target"]


@pytest.mark.parametrize("value", ["=1+2", "@formula", "   +code", "-1+1", "\t=run", "－act"])
def test_csv_unsafe_cells_rejected(value):
    assert safety.unsafe_cell(value) and not safety.unsafe_cell("-15.2")
    data = f"site,value\rA,{value}\r".encode()
    with pytest.raises(FetchError):
        assistance.rows(FetchResult("x", "x", 200, {}, "text/csv", data, time.time()), {"where": ["site", "A"]})


def test_discovery_preserves_limits_and_refuses_oversized_tags():
    blob = b"x" * 80000
    body = b'<input type="hidden" name="state" value="' + blob + b'"><a href="/read.pdf">PDF</a>'
    clean = navigation._OPAQUE.sub(b"", body)
    g = assistance.goal("Find a PDF about birds")
    assert navigation.links(clean, "https://archive.example", g)[0][1] == "https://archive.example/read.pdf"
    with pytest.raises(FetchError):
        navigation.links(navigation._OPAQUE.sub(b"", body.replace(b"hidden", b"text")), "https://a.example", g)


def test_draft_field_mapping_does_not_trigger_autosave(ask, web):
    web.add("club.example", "/", '''<form method="post" action="/submit">
       <label for="t">Team</label><input id="t" onchange="fetch('/autosave')">
       <select aria-label="Day"><option>Tuesday</option><option>Friday</option></select></form>''')
    q = "Help me fill out this form at http://club.example/ with Team = Blue, Day = Friday and stop before submission."
    task = ask(q)
    assert task["status"] == "completed", task.get("error") or task["result"]["answer"]
    line = task["result"]["answer"][0]["text"]
    assert "team = Blue" in line and "day = Friday" in line and "Nothing entered" in line
    assert ask(q.replace("Friday", "Monday"))["status"] == "partial"
    assert not web.requests_to("club.example", "/submit") and not web.requests_to("club.example", "/autosave")


def test_shared_task_read_then_stop(ask, web):
    web.add("town.example", "/data.csv", "city,degree\rNorth,-2.5\rSouth,0\r", content_type="text/csv")
    t = ask("Find the CSV at http://town.example/data.csv where city = North.")
    assert t["status"] == "completed" and "-2.5" in t["result"]["answer"][0]["text"]
    for q in ["show me", "continue", "stop"]:
        assert ask(q)["id"] == t["id"]
    assert len(web.requests_to("town.example", "/data.csv")) == 1


@pytest.mark.parametrize("label", ["Not revised", "Never amended", "Revised?", "Updated: no", "If corrected"])
def test_no_false_revision(label):
    assert not navigation.revised(label)
    assert navigation.revised("April 10, 2026 – Amended packet")


def test_no_substitution_or_partial_filter():
    assert assistance.effects("Open it on my phone")["unresolved_view"]
    assert not assistance.effects("Open it in my work folder on tablet")["open"]
    assert not assistance.effects("Find open data")["open"]
    q = "Find the CSV at https://grid.example/a.csv where Power = "
    assert assistance.goal(q + "1.25 and save it in my work folder on laptop.")["where"] == ["Power", "1.25"]
    assert not assistance.goal(q + "1 and Zone = East and save it in my work folder on laptop.")["where"]
