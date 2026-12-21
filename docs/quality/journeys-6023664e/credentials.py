"""Synthetic credential rotation between conversation turns on a loopback provider."""

from contextlib import closing
from tempfile import TemporaryDirectory
import sys
import json
import sqlite3
from playwright.sync_api import sync_playwright
from neuroscifi.inference.gateway import Gateway
from neuroscifi.inference.ledger import ledger_path

sys.path[:0] = ["tests/e2e", "tests"]
from test_talk import TalkModel, console, ask, said, GREETING, REPLIES

with TemporaryDirectory() as tmp, sync_playwright() as pw:
    model = TalkModel(tmp)
    u = console(tmp, model)
    b = pw.chromium.launch()
    records = {}
    try:
        p = b.new_page()
        p.goto(u.url)
        ask(p, GREETING)
        said(p, GREETING, REPLIES[GREETING])
        for phase in ["ready", "expired", "restored"]:
            if phase == "expired":
                model.fake.key = "replacement"
            if phase == "restored":
                model.key.write_text("replacement\n")
            if phase != "ready":
                ask(p, "Thanks, that helps")
                p.wait_for_timeout(3200)
            with (
                closing(u.db()) as db,
                closing(sqlite3.connect(ledger_path(u.path))) as calls,
            ):
                records[phase] = dict(
                    health=Gateway.from_db(db).health()["state"],
                    turns=db.execute(
                        "select said,reply from dialogue_turns order by at"
                    ).fetchall(),
                    tasks=db.execute("select count(*) from web_tasks").fetchone()[0],
                    ledger=calls.execute(
                        "select purpose,status,count(*) from calls group by 1,2"
                    ).fetchall(),
                    shown=p.locator("#askForm").inner_text()[:550],
                )
    finally:
        b.close()
        u.close()
        model.close()
    print(json.dumps(records, indent=2))
