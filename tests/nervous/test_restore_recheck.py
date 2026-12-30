"""A skill in use is asked again in a restored copy, and an undone procedure stays undone under any name (CONTINUAL L5,
L19, spec 7 and 8.5): the copy keeps a skill in use unless the owner took it back, a lesson of it is not held, or a part
it is built from is gone; a skill the owner put in use is held to nothing else. Every archive and restore is a real one."""
from contextlib import closing, contextmanager
import copy as copying

import pytest

from neuroscifi.instance import checkpoints, learning_gate as gate, store
from neuroscifi.instance.errors import Conflict
from neuroscifi.nervous import cli_skills, config, learn, record, skills, vocab

from nervous_skillkit import Clock, episodes_then_induce, rename, tried_and_settled, world

VALIDATED = config.NervousConfig(promotion="validated")
OTHER = "f" * 16


class Place:
    def __init__(self, tmp_path):
        self.tmp, self.clock = tmp_path, Clock()
        self.db, self.path, self.ws = world(tmp_path)
        out, _ = episodes_then_induce(self.db, self.path, self.ws, self.clock)
        self.first = out["skill"]
        assert tried_and_settled(self.db, self.path, self.first, self.clock)["state"] == "eligible"

    def validated(self):
        assert skills.promote_validated(self.db, self.clock(), VALIDATED) == [self.first]
        return self.first

    def row(self, skill_id=None):
        return record.skill(self.db, skill_id or self.first)

    def waiting(self, body, **kw):
        skill_id = skills.propose(self.db, body, self.clock(), **kw)
        record.move_skill(self.db, skill_id, "proposed", "eligible", "trials_passed", self.clock())
        return skill_id

    def owners(self, body, **kw):
        skill_id = self.waiting(body, **kw)
        skills.promote(self.db, skill_id, self.clock())
        return skill_id

    def ran(self, skill_id):
        for _ in range(VALIDATED.trial_variants):
            record.add_trial(self.db, skill_id, "sandbox", "sandbox", True, None, {}, self.clock())

    def refuse(self, target):
        with store.write(self.db):
            gate.refuse(self.db, target)

    def archive(self):
        return checkpoints.create(self.db, self.path, self.tmp / "cps", self.clock())["id"]

    @contextmanager
    def restored(self, archived, name="copy.sqlite", **kw):
        checkpoints.restore(self.db, archived, self.tmp / name, self.clock() + 100, **kw)
        with closing(store.open_existing(self.tmp / name)) as copy:
            yield copy


@pytest.fixture
def place(tmp_path):
    p = Place(tmp_path)
    yield p
    p.db.close()


def stands(db, skill_id):
    row = record.skill(db, skill_id)
    return row["state"], row["reason"]


def due(db):
    return [(r["skill_id"], r["trigger_word"]) for r in record.reviews(db, state="due")]


# ---- a carried skill in use --------------------------------------------------------------------------------------------

def test_a_validated_skill_nothing_speaks_against_stays_in_use(place):
    place.validated()
    with place.restored(place.archive()) as copy:
        assert stands(copy, place.first) == ("active", "validated") and due(copy) == []


@pytest.mark.parametrize("by", ["owner", "gate"])
@pytest.mark.parametrize("mark", ["lineage", "lesson"])
def test_a_skill_in_use_that_the_owner_took_back_is_set_aside_in_the_copy(place, by, mark):
    skills.promote(place.db, place.first, place.clock()) if by == "owner" else place.validated()
    archived, row = place.archive(), place.row()
    place.refuse(f"skill.{row['lineage']}" + (f".{row['body']['sources'][0]}" if mark == "lesson" else ""))
    with place.restored(archived) as copy:
        assert stands(copy, place.first) == ("quarantined", "restore") and due(copy) == [(place.first, "restore")]
        assert record.skills(copy, state="active") == []
    assert place.row()["state"] == "active"                                       # the live file is not touched


@pytest.mark.parametrize("kind", ["replay only", "terminal", "service"])
def test_a_skill_only_the_owner_could_put_in_use_survives(place, kind):
    body = copying.deepcopy(place.row()["body"])
    if kind != "replay only":
        body["environment"] = kind
    body["steps"][0]["expect"] = body["steps"][0]["expect"][:1]
    skill_id = place.waiting(body)
    record.count_skill(place.db, skill_id, place.clock(), evidence={"replay_only": 1})
    assert skills.promote_validated(place.db, place.clock(), VALIDATED) == [place.first]
    skills.promote(place.db, skill_id, place.clock())
    with place.restored(place.archive()) as copy:
        assert stands(copy, skill_id) == ("active", "owner") and due(copy) == []


def test_a_skill_whose_lesson_the_copy_does_not_hold_is_set_aside(place):
    body = place.row()["body"]
    skill_id = place.owners(dict(body, sources=[*body["sources"], "ne_" + "9" * 32]), lineage=OTHER)
    with place.restored(place.archive()) as copy:
        assert stands(copy, skill_id) == ("quarantined", "restore")


@pytest.mark.parametrize("part", ["in use", "of another body", "undone"])
def test_a_skill_built_from_others_needs_each_of_them(place, part):
    place.validated()
    row = place.row()
    body = dict(row["body"], schema="nsf.nervous.skill/2", uses=[{
        "skill": row["id"], "lineage": row["lineage"], "version": 1,
        "digest": row["body_digest"] if part != "of another body" else "0" * 64}])
    built = record.add_skill(place.db, {
        "lineage": OTHER, "version": 1, "environment": "files", "env_class": row["env_class"],
        "intent_class": "e" * 16, "verbs": row["verbs"], "body": body, "body_digest": skills.digest_of(body),
        "support": 2, "origin_device": "home"}, body["sources"], place.clock())
    record.move_skill(place.db, built, "proposed", "eligible", "trials_passed", place.clock())
    record.move_skill(place.db, built, "eligible", "active", "owner", place.clock())       # (as an earlier build let them)
    archived = place.archive()
    if part == "undone":
        gate.undo(place.db, place.first, place.clock())
    with place.restored(archived) as copy:
        assert stands(copy, built)[0] == ("active" if part == "in use" else "quarantined")


def test_what_the_owner_adopted_again_after_an_undo_survives_an_archive_that_holds_the_undo(place):
    place.validated()
    gate.undo(place.db, place.first, place.clock())
    body = copying.deepcopy(place.row()["body"])
    body["steps"][0]["expect"] = body["steps"][0]["expect"][:1]
    again = place.waiting(body)
    assert gate.tier(place.db, gate.skill_change(place.db, place.row(again))).reason == "undone"
    archived = place.archive()
    skills.promote(place.db, again, place.clock())
    assert gate.tier(place.db, gate.skill_change(place.db, place.row(again))).tier == "automatic"
    with place.restored(archived) as copy:
        assert stands(copy, again) == ("active", "owner")
        assert gate.tier(copy, gate.skill_change(copy, record.skill(copy, again))).tier == "automatic"


@pytest.mark.parametrize("by", ["owner", "gate"])
def test_a_skill_the_archive_holds_as_undone_is_not_in_use_because_a_file_that_lost_the_undo_says_so(place, by):
    skills.promote(place.db, place.first, place.clock()) if by == "owner" else place.validated()
    archived = place.archive()
    gate.undo(place.db, place.first, place.clock())
    with place.restored(archived, apply_tombstones=False) as other:                # a file that reads no undo
        assert stands(other, place.first)[0] == "active"
        with record.transaction(place.db):                                          # this file as the archive of that one
            record.carry(record.held(other), place.db, now=place.clock())
    assert stands(place.db, place.first) == ("quarantined", "restore")


def test_the_owners_list_has_words_for_every_state_a_skill_can_be_in(place):
    row = place.row()
    for state, reason in [*((new, why) for _old, new, why in vocab.SKILL_TRANSITIONS), ("proposed", "recovered")]:
        said = cli_skills._line(dict(row, state=state, reason=reason))
        assert "STATE" not in said and "REASON" not in said and "_" not in said.replace(row["id"], "")


# ---- an undone procedure under another name ------------------------------------------------------------------------------

def test_one_procedure_has_one_contract_however_it_is_written(place):
    row = place.row()
    body, renamed = row["body"], copying.deepcopy(row["body"])
    text = {"{p1}": "{q}", "{p2}": "{p1}"}

    def swap(value):
        if isinstance(value, str):
            for old, new in text.items():
                value = value.replace(old, new)
            return value.replace("{q}", "{p2}")
        if isinstance(value, dict):
            return {k: swap(v) for k, v in value.items()}
        return [swap(v) for v in value] if isinstance(value, list) else value
    renamed["post"], renamed["pre"] = swap(body["post"])[::-1], swap(body["pre"])
    assert renamed["post"] != body["post"]
    contract = skills.contract_of(row)
    assert skills.contract_of(dict(row, body=renamed)) == contract
    assert skills.contract_of(dict(row, body=dict(body, post=body["post"][:1]))) != contract
    assert skills.contract_of(dict(row, body=dict(body, pre=[]))) != contract
    assert skills.contract_of(dict(row, env_class="0" * 16)) != contract


def test_an_undone_procedure_is_not_put_in_use_under_another_lineage_name(place):
    place.validated()
    gate.undo(place.db, place.first, place.clock())
    body = copying.deepcopy(place.row()["body"])
    body["steps"][0]["expect"] = body["steps"][0]["expect"][:1]                    # another body, the same contract
    alias = place.waiting(body, lineage=OTHER)
    place.ran(alias)
    assert gate.tier(place.db, gate.skill_change(place.db, place.row(alias))) == gate.Decision("never", "undone")
    assert skills.promote_validated(place.db, place.clock(), VALIDATED) == []
    with pytest.raises(Conflict, match="^undone: "):
        skills.promote(place.db, alias, place.clock(), by="validated")
    assert learn.promote(place.db, alias, place.clock(), lambda db, n: None) == ("inactive", "undone")
    with place.restored(place.archive()) as copy:
        with pytest.raises(Conflict, match="^undone: "):
            skills.promote(copy, alias, place.clock(), by="validated")
    skills.promote(place.db, alias, place.clock())                                 # the owner still may
    assert place.row(alias)["state"] == "active"


def test_undoing_one_of_two_skills_for_one_procedure_leaves_the_other_in_use_here_and_in_a_copy(place):
    place.validated()
    lessons = [rename(place.db, place.path, place.ws, f"a{n}.txt", f"b{n}.txt", clock=place.clock,
                      turns=[])[1]["episode"] for n in range(2)]
    other = place.owners(dict(place.row()["body"], sources=lessons, held=[]), lineage=OTHER)
    archived = place.archive()
    gate.undo(place.db, other, place.clock())
    assert gate.tier(place.db, gate.skill_change(place.db, place.row())).tier == "automatic"
    with place.restored(archived) as copy:
        assert stands(copy, place.first) == ("active", "validated") and stands(copy, other)[0] == "rolled_back"


@pytest.mark.parametrize("archived_first", [True, False], ids=["archive, undo", "undo, archive"])
def test_an_undo_stands_in_a_copy_beside_the_owners_own_version_of_the_same_procedure(place, archived_first):
    """The owner put a second skill for one procedure in use, and later took the first back. That promotion is older than
    the undo, so the copy it is asked again in lifts no refusal of the live file, and a third that waits is not put in use."""
    place.validated()
    lessons = [rename(place.db, place.path, place.ws, f"a{n}.txt", f"b{n}.txt", clock=place.clock,
                      turns=[])[1]["episode"] for n in range(2)]
    body = place.row()["body"]
    other = place.owners(dict(body, sources=lessons, held=[]), lineage=OTHER)
    third = copying.deepcopy(dict(body, sources=lessons, held=[]))
    third["steps"][0]["expect"] = third["steps"][0]["expect"][:1]
    third = place.waiting(third, lineage="d" * 16)
    place.ran(third)
    archived = place.archive() if archived_first else None
    gate.undo(place.db, place.first, place.clock())
    said = record._refusals(place.db)
    assert [f"contract.{skills.contract_of(place.row())}", 0] in said
    assert skills.promote_validated(place.db, place.clock(), VALIDATED) == []
    with place.restored(archived or place.archive()) as copy:
        assert [m for m in said if m not in record._refusals(copy)] == []
        assert skills.promote_validated(copy, place.clock(), VALIDATED) == []
        assert {r["id"] for r in record.skills(copy, state="active")} == {other}
        assert gate.tier(copy, gate.skill_change(copy, record.skill(copy, third))) == gate.Decision("never", "undone")


# ---- a composite body ----------------------------------------------------------------------------------------------------

def test_a_skill_built_from_others_is_never_put_in_use_by_the_gate_until_its_reach_is_computed(place):
    row = place.row()
    assert gate.skill_change(place.db, row).widens is False
    for body in (dict(row["body"], schema="nsf.nervous.skill/2"), dict(row["body"], uses=[{"skill": row["id"]}])):
        change = gate.skill_change(place.db, dict(row, body=body))
        assert change.widens is True and gate.tier(place.db, change) == gate.Decision("never", "widens")
