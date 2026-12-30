"""The voice says what Rest and Sleep put to use when asked what was learned, and that Rest is on in its status."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "growth"))

import chainkit as ck  # noqa: E402
from neuroscifi.voice import bridge as vbridge  # noqa: E402

from .conftest import OWNER  # noqa: E402


def handle(world, text):
    return vbridge.Bridge(world.clock).handle(world.db, OWNER, {}, text, None)


def test_what_was_learned_names_the_procedure_from_rest_in_its_first_line(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch, enabled=True)
    world.three()
    assert "procedure" not in handle(world, "what have you learned since today").text
    world.rested()
    ck.in_use_once(world)
    reply = handle(world, "what have you learned since today")
    head = reply.text.split("\n")[0]
    assert "I also learned 1 procedure from your repeated requests. A procedure to " in head
    assert reply.speech and "I also learned 1 procedure" in " ".join(reply.speech)


def test_the_status_says_rest_is_on_only_when_it_is(tmp_path, monkeypatch):
    world = ck.World(tmp_path, monkeypatch)
    said = "Rest is on: I learn from your repeated requests while you are away."
    assert said not in handle(world, "status report").text
    world.rest(enabled=True)
    assert said in handle(world, "status report").text
