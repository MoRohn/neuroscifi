"""Voice and the owner's standing choices about approvals (owner's request of 2026-12-14, instance/approvals.py): a
confirmation voice asks says the option exists on the console and the command line; voice can never save it (a spoken
request is refused in plain words, the confirm route answers 403); and once the owner skipped a type, voice's
confirmation of that type is not asked: it is done at once and said so, while another type is still asked."""
from contextlib import closing
import time

import pytest

from neuroscifi.instance import approvals, store
from neuroscifi.voice import bridge as vbridge, http as vhttp
from neuroscifi.webcortex import state as wstate

from .conftest import OWNER, pocket_principal


@pytest.fixture
def db(instance):
    with closing(store.connect(instance)) as conn:
        yield conn


def handle(db, text, principal=OWNER, ctx=None, pending=None):
    return vbridge.Bridge(time.time).handle(db, principal, ctx or {}, text, pending)


def test_a_confirmation_says_the_option_exists_and_voice_cannot_take_it(db):
    ask = handle(db, "Turn on autonomous research")
    assert ask.confirm["action"] == "enable_autonomy"
    assert "skip approvals like this one going forward on the console or the command line" in " ".join(ask.speech)
    for text in ("Skip the approval on these going forward", "Don't ask me again", "skip these approvals",
                 "Stop asking for confirmations."):
        refused = handle(db, text)
        assert refused.intent == "approvals" and "Only you, on the console or the command line" in refused.text
    assert all(not row["skip"] for row in approvals.listing(db))
    assert wstate.get_config(db).autonomous is False


@pytest.mark.parametrize("principal", [OWNER, pocket_principal()])
def test_the_confirm_route_refuses_skipping_going_forward_with_403(hub, principal):
    """The console's and Pocket's voice routes answer an InstanceError with its http_status (voice/http.py)."""
    with pytest.raises(approvals.Refused, match="only you, on the console or the command line") as refused:
        vhttp.run(hub, principal, "confirm", {"session": "x", "id": "y", "accept": True, "skip_forward": True})
    assert refused.value.http_status == 403


def test_a_skipped_type_is_done_at_once_and_said_so_and_another_type_is_still_asked(db):
    approvals.choose(db, "autonomy.on", True, "console", time.time())
    done = handle(db, "Turn on autonomous research")
    assert done.confirm is None and done.intent == "enable_autonomy"
    assert done.speech[0] == vbridge.STANDING_SPEECH
    assert "allowed by your standing choice (turn on research without being asked)" in done.text
    assert wstate.get_config(db).autonomous is True
    forget = handle(db, "Forget this conversation")                         # control: another type is asked
    assert forget.confirm["action"] == "forget_conversation"
    handoff = handle(db, "Use this device for the microphone")             # not an approval: always asked
    assert handoff.confirm["action"] == "handoff" and vbridge.OPTION_SPEECH not in handoff.speech
    approvals.choose(db, "autonomy.on", False, "cli", time.time())          # asked again from the next time
    wstate.set_config(db, {"autonomous": False}, time.time())
    assert handle(db, "Turn on autonomous research").confirm["action"] == "enable_autonomy"


def test_an_owner_only_confirmation_stays_refused_on_a_phone_whatever_the_owner_skipped(db):
    approvals.choose(db, "autonomy.on", True, "console", time.time())
    refused = handle(db, "Turn on autonomous research", pocket_principal())
    assert refused.intent == "refused" and refused.confirm is None
    assert wstate.get_config(db).autonomous is False


def test_a_phones_voice_is_asked_each_time_whatever_the_owner_skipped(db):
    """A standing choice is the owner's: a confirmation a phone's voice may answer (forgetting its own conversation) is
    still asked there, and the phone's voice is not told about an option it cannot take."""
    approvals.choose(db, "memory.forget", True, "console", time.time())
    asked = handle(db, "Forget this conversation", pocket_principal())
    assert asked.confirm["action"] == "forget_conversation" and vbridge.OPTION_SPEECH not in asked.speech
    owner = handle(db, "Forget this conversation")                            # control: the owner's own voice
    assert owner.confirm is None and owner.speech[0] == vbridge.STANDING_SPEECH
