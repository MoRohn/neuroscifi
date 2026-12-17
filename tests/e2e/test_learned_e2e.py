"""Day 1 package 8 (owner decision 2026-12-17): the console's What it has learned page in a real browser. A habit being
tried is listed with Undo; there is no switch and no question; Undo takes it out at once, for good. The rules
themselves: tests/instance/test_learning_gate.py."""
from contextlib import closing
import json
import re
import time

import pytest
from playwright.sync_api import expect

from nav import go
from neuroscifi.dialogue import store as dstore
from neuroscifi.instance import learning_gate as gate, store
from test_console import AXE, Console, scan


def habit(db, dimension, direction, state, reason, now):
    hid = dstore.new_id("db_")
    db.execute("INSERT INTO dialogue_habits(id,person,dimension,situation,direction,state,basis,reason,created_at,"
               "changed_at) VALUES(?,?,?,?,?,?,?,?,?,?)",
               (hid, dstore.OWNER, dimension, "any", direction, state,
                json.dumps({"conversations": 4, "auto_at": now, "trial_at": now}), reason, now, now))
    return hid


@pytest.fixture
def learned(tmp_path):
    c = Console(tmp_path)
    now = time.time()
    with closing(store.connect(c.path)) as db:
        gate.ensure(db, now)
        with store.write(db):
            c.trying = habit(db, "length", -1, "trial", "", now)
    yield c
    c.close()


def states(c):
    with closing(store.connect(c.path)) as db:
        return dict(db.execute("SELECT id, state FROM dialogue_habits").fetchall())


@pytest.mark.parametrize("size", [(390, 844), (1280, 900)])
def test_what_it_has_learned_lists_and_undoes(learned, new_page, size):
    page = new_page(*size, bypass_csp=size[0] > 400)
    page.goto(learned.url)
    go(page, "learned")
    items = page.locator("#learnedList li")
    expect(items).to_have_count(1)
    expect(items.first).to_contain_text("Replies: shorter than feels natural")
    expect(items.first).to_contain_text("being tried")
    expect(items.first.get_by_role("button")).to_have_accessible_name(re.compile(r"^Undo: Replies: shorter"))
    expect(page.locator("#learned")).to_contain_text("by itself and within fixed limits")
    expect(page.locator("#learned input[type=checkbox]")).to_have_count(0)        # no switch
    if size[0] > 400:
        page.add_script_tag(path=str(AXE))
        found = {}
        scan(page, found, "learned")
        assert found == {}
    items.first.get_by_role("button", name="Undo").click()
    expect(page.locator("#learnedList")).to_contain_text("Nothing learned yet.")
    expect(page.locator("#learnedMsg")).to_contain_text("Undone: Replies: shorter than feels natural")
    assert states(learned)[learned.trying] == "retired"
    assert page.problems == []
