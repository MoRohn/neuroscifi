"""Lane S2b, the second security review's fixes (second part): routing by the owner's words (ruling R-14, finding 2),
the step prompt's narratives of the same grant (finding 3), no look by vision once the task must stop (finding 7),
replay-only evidence never validates a skill (finding 9), skill bodies hold no recorded content and cross to a device
without episode ids (finding 10), authority refuses the protected folders per target, an older device's summary is a
refusal, a refused task's report says why, and the notes N1/N2."""
import pytest

from nervous_loopkit import T0, act_task, grant, individual
from neuroscifi.nervous import intent, loop, record

KEY = bytes(range(1, 33))


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _folder(tmp_path, name):
    path = tmp_path / "places" / name
    path.mkdir(parents=True, exist_ok=True)
    return str(path)


def _device(db, n, label, *, state="enrolled"):
    """A device row as the record writes it (a label from before the label rules, when the test says so)."""
    device_id, fingerprint = f"{n:016x}", "-".join([f"{n:04X}"] * 8)
    record.add_device(db, device_id, label, "Ed25519", KEY[:-1] + bytes([n]), fingerprint, T0)
    if state == "enrolled":
        record.approve_device(db, fingerprint, T0 + 1)
    elif state == "revoked":
        record.revoke_device(db, device_id, T0 + 1)
    return device_id


def _files(db, path, device="home"):
    return grant(db, environment="files", scope_value=path, risk_max="persistent", device=device)


def _route(db, objective):
    return loop.route(db, {"objective": objective, "budget": {}}, T0 + 5)


# ---- item 1: routing (finding 2, ruling R-14) -------------------------------------------------------------------------

def test_unquoted_keeps_the_owners_words_and_drops_quoted_text_and_what_a_page_says():
    assert intent.unquoted("Rename the 'Q3 report final' note in my notes folder").split() == \
        ["Rename", "the", "note", "in", "my", "notes", "folder"]
    assert "laptop" not in intent.unquoted('Tidy docs as the page says: "laptop"')
    assert "laptop" not in intent.unquoted("The memo says laptop docs. Then tidy notes")
    assert "tidy notes" in intent.unquoted("The memo says laptop docs. Then tidy notes")
    assert "laptop" not in intent.unquoted("Tidy the “laptop” docs")
    assert intent.unquoted("Bob's laptop: tidy the students' docs") == "Bob's laptop: tidy the students' docs"


def test_a_label_in_the_objective_without_its_place_never_routes_there(db, tmp_path):
    """The review's proof: an enrolled device labelled `report` (before the label rules) took "Tidy my notes folder
    and write a report" with its single grant."""
    notes = _files(db, _folder(tmp_path, "notes"))
    _files(db, _folder(tmp_path, "archive"))
    report = _device(db, 1, "report")
    _files(db, "/srv/elsewhere/docs", device=report)
    found, word, meant = _route(db, "Tidy my notes folder and write a report")
    assert (found.id, word, meant) == (notes, None, ())


def test_a_quoted_label_and_place_route_nothing(db, tmp_path):
    notes = _files(db, _folder(tmp_path, "notes"))
    report = _device(db, 1, "report")
    _files(db, "/srv/elsewhere/final", device=report)
    found, word, _ = _route(db, "Rename the 'Q3 report final' note in my notes folder")
    assert (found.id, word) == (notes, None)
    found, word, _ = _route(db, "Tidy my notes folder as the memo says, report final")
    assert (found.id, word) == (notes, None)


def test_the_owner_naming_the_device_and_its_place_routes_there(db, tmp_path):
    _files(db, _folder(tmp_path, "notes"))
    _files(db, _folder(tmp_path, "archive"))
    laptop = _device(db, 1, "laptop")
    docs = _files(db, "/srv/elsewhere/docs", device=laptop)
    found, word, meant = _route(db, "on the laptop, tidy the docs folder")
    assert (found.id, found.device, word, meant) == (docs, laptop, None, ())


def test_a_pending_or_revoked_device_is_invisible_to_routing(db, tmp_path):
    """The review's denial of service: a pending device labelled `my` made every objective with "my" end
    device_not_granted."""
    notes = _files(db, _folder(tmp_path, "notes"))
    _device(db, 1, "my", state="pending")
    _device(db, 2, "notes", state="revoked")
    found, word, _ = _route(db, "Tidy my notes folder")
    assert (found.id, word) == (notes, None)


def test_a_device_is_never_chosen_by_its_only_grant(db, tmp_path):
    _files(db, _folder(tmp_path, "notes"))
    laptop = _device(db, 1, "laptop")
    _files(db, "/srv/elsewhere/docs", device=laptop)
    assert _route(db, "On the laptop, tidy things up") == (None, "device_not_granted", ())


def test_a_home_place_and_a_device_place_both_named_ask_which_place(db, tmp_path):
    _files(db, _folder(tmp_path, "docs"))
    laptop = _device(db, 1, "laptop")
    _files(db, "/srv/elsewhere/docs", device=laptop)
    assert _route(db, "on the laptop, tidy the docs folder") == \
        (None, "place_unclear", ("docs on your machine", "docs on laptop"))
    desk = _device(db, 2, "desk-pc")
    _files(db, "/srv/other/docs", device=desk)
    found, word, meant = _route(db, "Tidy docs on the laptop and the desk-pc")
    assert (found, word, len(meant)) == (None, "place_unclear", 3)


def test_the_runner_asks_the_one_question_and_acts_nowhere(db, tmp_path):
    from nervous_loopkit import Scripted, run
    from neuroscifi.nervous import words
    path = tmp_path / "i.sqlite"
    _files(db, _folder(tmp_path, "docs"))
    laptop = _device(db, 1, "laptop")
    _files(db, "/srv/elsewhere/docs", device=laptop)
    task_id = act_task(db, "on the laptop, tidy the docs folder")
    gateway = Scripted({"intentions": [], "goal": []})
    out = run(db, path, task_id, gateway)
    assert gateway.requests == []                                   # no model was asked: nothing was planned
    assert (out["result"]["action"]["outcome"], out["result"]["action"]["reason"]) == ("refused", "place_unclear")
    (question,) = [q for (q,) in db.execute("SELECT question FROM pending WHERE scope=?", ("web:action:" + task_id,))]
    assert "Which place did you mean?" in question and "docs on your machine; docs on laptop" in question
    assert words.reason_words("place_unclear") in out["result"]["answer"][0]["text"]
