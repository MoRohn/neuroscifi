"""Day 1 package 5 item 6: the console's Allowed places page in a real browser. A folder is chosen from the list (the
usual folders, then inside one), never typed; "a week" is chosen first; nothing is written before the person presses
Allow; Remove takes effect at once. The rules themselves are the server's (tests/console/test_allowed_places.py)."""
from contextlib import closing

import pytest
from playwright.sync_api import expect

from nav import go
from neuroscifi.instance import store
from test_console import AXE, Console, scan


@pytest.fixture
def placed(tmp_path, monkeypatch):
    home = tmp_path / "home"
    for d in ("Documents/Taxes", "Documents/.hidden", "Downloads"):
        (home / d).mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    c = Console(tmp_path)
    yield c
    c.close()


def grants(c):
    with closing(store.connect(c.path)) as db:
        return db.execute("SELECT scope_value, risk_max, expires_at - created_at, created_by, revoked_by FROM "
                          "nervous_grants").fetchall()


@pytest.mark.parametrize("size", [(390, 844), (1280, 900)])
def test_a_folder_is_chosen_allowed_and_removed_on_the_page(placed, new_page, size):
    page = new_page(*size, bypass_csp=size[0] > 400)      # axe is injected on the desktop run only (the CSP holds on the phone)
    page.goto(placed.url)
    go(page, "places")
    expect(page.locator("#placeList")).to_contain_text("No folder is allowed yet.")
    allow = page.locator("#placeAllow")
    expect(allow).to_be_disabled()
    expect(page.locator("#placeFolders button[aria-pressed]")).to_have_text(["Documents", "Downloads"])
    expect(page.locator('input[name="placeUntil"][value="week"]')).to_be_checked()
    expect(page.locator('input[name="placeReach"][value="look"]')).to_be_checked()
    expect(page.locator("#places input[type='text'], #places textarea")).to_have_count(0)      # nothing to type
    page.get_by_role("button", name="Open Documents", exact=True).click()
    expect(page.locator("#placeAt")).to_contain_text("Inside ~/Documents")
    expect(page.locator("#placeFolders button[aria-pressed]")).to_have_text(["This folder (Documents)", "Taxes"])
    page.get_by_role("button", name="Taxes", exact=True).click()
    expect(allow).to_have_text("Allow Taxes")
    page.locator('input[name="placeReach"][value="change"]').check()
    assert grants(placed) == []                                     # nothing written before the press
    allow.click()
    expect(page.locator("#placeMsg")).to_contain_text("~/Documents/Taxes is allowed: change files")
    expect(page.locator("#placeList")).to_contain_text("~/Documents/Taxes")
    expect(allow).to_be_disabled()
    ((folder, risk, lasts, by, revoked),) = grants(placed)
    assert folder.endswith("/Documents/Taxes") and (risk, by, revoked) == ("persistent", "owner_console", None)
    assert lasts == pytest.approx(7 * 86400, abs=5)
    if size[0] > 400:
        page.add_script_tag(path=str(AXE))
        found = {}
        scan(page, found, "places")
        assert found == {}
    page.get_by_role("button", name="Remove ~/Documents/Taxes", exact=True).click()
    expect(page.locator("#placeList")).to_contain_text("No folder is allowed yet.")
    expect(page.locator("#placeListMsg")).to_contain_text("~/Documents/Taxes is no longer allowed.")
    assert grants(placed)[0][4] == "owner_console"
    assert page.problems == []
