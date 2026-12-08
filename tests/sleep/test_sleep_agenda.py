"""The research agenda (sleep_agenda, S1-C): the subject digest, one item per subject over three cycles, the writers'
checks of what they store, and the strict allowlist every JSON of sleep passes (S1-R security M2 / A, code N3 / H,
N4 / I)."""

import json
from pathlib import Path
import re

import pytest

from neuroscifi.instance import governance, store
from neuroscifi.sleep import agenda, cycle, refs, report, snapshot
from sleep_testkit import (
    DAY,
    T0,
    create,
    finish,
    knowledge,
    ranking,
    research_on,
    sleep_on,
    sleep_strings,
    tasks,
)

TASK = "123e4567-e89b-42d3-a456-426614174000"
CLAIM = "0123456789abcdef01234567"


@pytest.fixture
def db(tmp_path):
    conn = create(tmp_path / "i.sqlite")
    sleep_on(conn)
    yield conn
    conn.close()


# ---- the subject digest ---------------------------------------------------------------------------------------------


def test_the_subject_digest_is_instance_salted_sixteen_hex_and_never_a_bare_hash(
    db, tmp_path
):
    import hashlib

    found = agenda.digest(db, "ostra basin 3")
    assert re.fullmatch(r"[0-9a-f]{16}", found)
    assert found not in (
        hashlib.sha256(b"ostra basin 3").hexdigest()[:16],
        hashlib.md5(b"ostra basin 3").hexdigest()[:16],
    )
    other = create(tmp_path / "other.sqlite")  # S1-R security G
    assert agenda.digest(other, "ostra basin 3") != found
    assert (
        agenda.digest(db, "ostra basin 3") == found
        and agenda.digest(db, "ostra basin 4") != found
    )
    other.close()
    with pytest.raises(ValueError, match="bad_key"):
        agenda.digest(db, "")


# ---- writers ----------------------------------------------------------------------------------------------------------


def test_an_item_stands_on_a_held_record_and_one_subject_has_one_item(db):
    knowledge(db, 3)
    digest = agenda.digest(db, "ostra basin 3")
    first = agenda.intend(db, "slc_" + "1" * 32, "question", "knowledge:3", digest, T0)
    again = agenda.intend(
        db, "slc_" + "2" * 32, "question", "knowledge:3", digest, T0 + 1
    )
    assert first == again and agenda.get(db, first)["last_cycle"] == "slc_" + "2" * 32
    for kind, ref, dig in (
        ("note", "knowledge:3", digest),
        ("question", "task:" + TASK, digest),
        ("question", "sla_" + "a" * 32, digest),
        ("question", "knowledge:3", "abc"),
        ("question", "ostra basin 3", digest),
    ):
        with pytest.raises(ValueError, match="bad_item"):
            agenda.intend(db, "slc_" + "1" * 32, kind, ref, dig, T0)
    assert agenda.counts(db) == {
        "intent": 1,
        "submitted": 0,
        "kept_provisional": 0,
        "disputed": 0,
        "unresolved": 0,
        "deferred": 0,
        "dropped": 0,
    }
    assert set(agenda.listing(db)[0]) == {
        "id",
        "kind",
        "ref",
        "status",
        "attempts",
        "created_cycle",
        "last_cycle",
        "parent",
        "task",
        "created_at",
        "updated_at",
    }


def test_a_reference_forgotten_between_the_read_and_the_write_is_not_stored(
    db, tmp_path
):
    """S1-R code N4 / I: each writer checks inside its own write transaction that what it references is held."""
    knowledge(db, 3)
    digest = agenda.digest(db, "ostra basin 3")
    ref = "knowledge:3"  # read here ...
    other = store.connect(tmp_path / "i.sqlite")
    governance.forget_knowledge(other, 3, T0)  # ... forgotten from another connection
    other.close()
    assert agenda.intend(db, "slc_" + "1" * 32, "question", ref, digest, T0 + 1) is None
    assert agenda.listing(db) == []
    with store.write(db):
        assert refs.held(db, {"refs": [ref, "knowledge:9"], "item": ref, "n": 1}) == {
            "refs": [],
            "n": 1,
        }


def test_a_snapshot_and_a_report_keep_no_reference_forgotten_before_their_write(
    db, monkeypatch, tmp_path
):
    research_on(db, monkeypatch)
    cycle.advance(db, T0 + 60)
    t3, t4 = (t for t, *_ in tasks(db))
    for t in (t3, t4):
        finish(db, t)
    row = cycle.current(db)
    wake = report.build(db, row)
    assert refs.ref("task", t3) in json.dumps(wake)  # read here ...
    other = store.connect(tmp_path / "i.sqlite")
    governance.forget_research(
        other, t3, T0 + 70
    )  # ... forgotten from another connection
    other.close()
    with store.write(db):
        snapshot.write(
            db,
            row["id"],
            "2027-01-15",
            {"cycle": {"linked": {"completed": 2}}, "task": refs.ref("task", t3)},
            T0 + 80,
        )
        report.write(db, row["id"], row["holder"], wake)
    assert t3 not in sleep_strings(db)
    assert snapshot.get(db, "2027-01-15")["record"] == {
        "cycle": {"linked": {"completed": 2}}
    }


def test_a_follow_up_is_bookkeeping_with_its_parent(db):
    for kid in (3, 4, 5, 6):
        knowledge(db, kid)
    cyc = "slc_" + "1" * 32
    parent = agenda.intend(
        db, cyc, "question", "knowledge:3", agenda.digest(db, "p"), T0
    )
    with store.write(db):
        a = agenda.follow_up(
            db, cyc, "question", "knowledge:4", agenda.digest(db, "a"), parent, T0
        )
        b = agenda.follow_up(
            db, cyc, "question", "knowledge:5", agenda.digest(db, "b"), parent, T0
        )
        third = agenda.follow_up(
            db, cyc, "question", "knowledge:6", agenda.digest(db, "c"), parent, T0
        )
        of_a = agenda.follow_up(
            db, cyc, "question", "knowledge:6", agenda.digest(db, "d"), a, T0
        )
    assert (
        a and b and third is None and of_a is None
    )  # 2 per parent; none of a follow-up
    assert (
        agenda.get(db, a)["parent"] == parent
        and agenda.get(db, a)["status"] == "unresolved"
    )
    with store.write(db):  # in a later cycle a follow-up may
        assert agenda.follow_up(
            db,
            "slc_" + "2" * 32,
            "question",
            "knowledge:6",
            agenda.digest(db, "e"),
            a,
            T0,
        )


# ---- three cycles, one agenda ------------------------------------------------------------------------------------------


def test_three_cycles_keep_one_agenda(db, monkeypatch):
    """No item again inside its cooldown; a deferred item goes back to admission with no order of its own; parents
    are kept; one subject is one item across the cycles."""
    ranked = research_on(db, monkeypatch, kids=(3, 4, 5))
    sleep_on(
        db, intensity="deep"
    )  # room for three tasks of 20 MB in one cycle (the cycle's caps, S1C_REVIEW H1)
    ranked[:] = ranking(3, 4)
    cycle.advance(db, T0 + 60)  # cycle 1: 3 and 4
    t3, t4 = (t for t, *_ in tasks(db))
    with store.write(db):
        db.execute(
            "INSERT INTO web_hypotheses(id, key, statement, origin, status, task_id, created_at, updated_at) "
            "VALUES(1, 'h1', 'a staged hypothesis', 'gap', 'open', ?, ?, ?)",
            (t3, T0, T0),
        )
    finish(db, t3, consolidation={"contested": [3]})
    finish(db, t4, "failed")
    assert cycle.advance(db, T0 + 120)["state"] == "completed"
    first = {i["ref"]: i for i in agenda.listing(db)}
    assert (
        first["knowledge:3"]["status"] == "disputed"
        and first["knowledge:4"]["status"] == "unresolved"
    )
    child = first["hypothesis:1"]
    assert child["parent"] == first["knowledge:3"]["id"]

    ranked[:] = ranking(3, 4, 5)  # cycle 2: 3 and 4 cool down
    out = cycle.advance(db, T0 + DAY + 30)
    assert [t for t, *_ in tasks(db)][2:] and len(tasks(db)) == 3  # only 5
    t5 = tasks(db)[2][0]
    end = cycle.ends(cycle.get(db, out["cycle"]))
    cycle.advance(db, end - 60)
    assert (
        cycle.advance(db, end + 1)["state"] == "completed"
    )  # 5 is still queued: deferred
    assert (
        agenda.by_digest(db, agenda.digest(db, "ostra basin 5"))["status"] == "deferred"
    )
    assert (
        dict(db.execute("SELECT id, status FROM web_tasks").fetchall())[t5]
        == "cancelled"
    )

    from neuroscifi.webcortex import autonomy

    order = [
        c["knowledge_id"]
        for c in autonomy.admission(db, T0 + 2 * DAY + 600, path="sleep")["chosen"]
    ]
    cycle.advance(db, T0 + 2 * DAY + 600)  # cycle 3: all three, admission's order
    third = [
        json.loads(d)["autonomy"]["knowledge_id"]
        for (d,) in db.execute(
            "SELECT e.detail FROM web_events e JOIN web_tasks t ON t.id=e.task_id WHERE e.kind='decision' ORDER BY "
            "t.created_at, t.rowid"
        )
    ][3:]
    assert third == order and sorted(third) == [3, 4, 5]
    final = {i["ref"]: i for i in agenda.listing(db)}
    assert len(final) == 4 and rowcount(db) == 4  # one item per subject
    for ref in ("knowledge:3", "knowledge:4"):
        assert final[ref]["id"] == first[ref]["id"] and final[ref]["attempts"] == 2
    assert (
        final["knowledge:5"]["attempts"] == 2
        and final["knowledge:5"]["status"] == "submitted"
    )
    assert final["hypothesis:1"]["parent"] == first["knowledge:3"]["id"]


def rowcount(db):
    return db.execute("SELECT count(*) FROM sleep_agenda").fetchone()[0]


# ---- the strict allowlist (S1-R security M2 / A, code N3 / H) ----------------------------------------------------------


@pytest.mark.parametrize(
    "value, word",
    [
        (
            {"subject": "my-wife-is-pregnant.symptoms"},
            "free_text",
        ),  # the reviewer's probe
        ({"n": "my-wife-is-pregnant.symptoms"}, "free_text"),
        ({"my-wife-is-pregnant": 1}, "free_text"),
        ({"refs": [12, 13]}, "bare_id"),  # a list of bare ids
        ({"task_ids": [12, 13]}, "bare_id"),
        ({"knowledge_id": 12}, "bare_id"),
        ({"ids": [1]}, "bare_id"),
        ({"word": "tasks:" + TASK}, "bare_id"),  # the code review's probes (N3 / H)
        ({"word": "x-" + TASK}, "bare_id"),
        ({"word": "claims:" + CLAIM}, "bare_id"),
        ({"word": "divorce-lawyer-cheating"}, "free_text"),
        (["Work_Done"], "free_text"),
    ],
)
def test_strict_mode_is_an_allowlist(value, word):
    with pytest.raises(ValueError, match=word):
        refs.checked(value, strict=True)


@pytest.mark.parametrize(
    "text", ["tasks:" + TASK, "x-" + TASK, "claims:" + CLAIM, "a" + CLAIM.upper()]
)
def test_an_id_inside_a_longer_string_is_refused_in_every_mode(text):
    with pytest.raises(ValueError, match="bare_id"):
        refs.checked({"a": text})


def test_strict_mode_accepts_registered_words_references_and_shapes():
    value = {
        "phase": "discover",
        "word": "already_queued",
        "refs": ["task:" + TASK, "claim:" + CLAIM, "sla_" + "a" * 32, "knowledge:3"],
        "cycle": "slc_" + "b" * 32,
        "digest": "0123456789abcdef",
        "day": "2027-01-15",
        "opened_by": "owner:cli",
        "cancelled_by": cycle.SETTING_OFF_BY,
        "counts": {"page": 2, "completed": 1},
        "n": 0,
        "stop": None,
    }
    assert refs.checked(value, strict=True) is value
    assert (
        refs.allowed("submitted")
        and refs.allowed("tasks", key=True)
        and not refs.allowed("subject", key=True)
    )
    assert (
        refs.word("completed") == "completed" and refs.word("Some free text") == "other"
    )


def test_the_lifecycle_words_are_registered():
    from neuroscifi.sleep import admit

    assert set(cycle.CLOSE_REASONS) <= refs.VALUES and set(cycle.STATES) <= refs.VALUES
    assert set(admit.REFUSALS) <= refs.VALUES and set(cycle.SPENT_KEYS) <= refs.KEYS
    from neuroscifi.sleep import config

    assert (
        set(cycle._budget(config.SleepConfig())) <= refs.KEYS
        and set(config.INTENSITIES) <= refs.VALUES
    )
    for by in ("owner:cli", "owner:console", "owner:test", cycle.SETTING_OFF_BY):
        assert refs.allowed(by)


def test_the_words_other_modules_own_are_copied_exactly():
    from neuroscifi.instance import schema
    from neuroscifi.mcs import competence, contracts, sentinel
    from neuroscifi.webcortex import orchestrator, reflection

    assert set(refs.MODES) == set(orchestrator.MODES)
    assert set(orchestrator.TERMINAL_STATES) <= set(refs.TASK_STATES)
    assert set(refs.MCS_FAMILIES) == set(contracts.WAVE1_FAMILIES)
    assert refs.MCS_EXTERNAL == competence.EXTERNAL_FAMILIES
    assert set(refs.SENTINEL_CHECKS) == set(sentinel.CHECKS)
    assert set(refs.PROPOSAL_STATES) == set(contracts.PROPOSAL_STATES)
    assert set(refs.REFLECTION_SECTIONS) == set(reflection.SECTIONS)
    assert set(refs.AGENDA_STATES) == set(agenda.STATUSES) and set(
        refs.AGENDA_KINDS
    ) == set(agenda.KINDS)
    sql = " ".join(s for s in schema.MIGRATIONS if isinstance(s, str))
    for word in (
        refs.SOURCE_KINDS
        + refs.KNOWLEDGE_STATES
        + refs.AGENDA_STATES
        + refs.HYPOTHESIS_STATES
    ):
        assert f"'{word}'" in sql, word
    source = Path(reflection.__file__).read_text()
    kinds = set(re.findall(r'_line\("([a-z_]+)"', source)) - {"hypothesis_"}
    assert kinds <= set(refs.REFLECTION_LINES), kinds - set(refs.REFLECTION_LINES)
