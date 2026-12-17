from contextlib import closing

import pytest
from neuroscifi.console import deadlines
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict
from neuroscifi.webcortex import knowledge

WORDS = "We moved it to Monday."
NOW = 1797609600


def test_choice_is_scoped_and_another_console_cannot_overwrite_it(tmp_path):
    with closing(store.create(tmp_path / "test.sqlite", NOW)) as db:
        for project in ("atlas", "atlas2"):
            knowledge.assert_fact(db, "Launch deadline is Friday, Dec 18, 2026.", NOW, project=project)
        options = deadlines.preview(db, WORDS)["choices"]
        assert len(options) == 2 and len(knowledge.rows(db)) == 2
        objective = "For project Atlas: " + WORDS
        item, = deadlines.preview(db, objective)["choices"]
        assert item["dates"] == ["2026-12-21", "2026-12-28"]
        body = dict(item, objective=objective, date=item["dates"][0], confirm=True)
        out = deadlines.resolve(db, body, NOW + 1)
        with pytest.raises(Conflict):
            deadlines.resolve(db, body, NOW + 2)
        assert knowledge.row(db, out["id"])["statement"] == "Launch deadline is 2026-12-21."
        assert knowledge.row(db, options[1]["id"])["status"] == "accepted"
        assert len(knowledge.rows(db)) == 3
