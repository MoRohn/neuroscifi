"""The single writer of `growth_methods` and `growth_method_links` (schema 42): the versions of each way of learning,
one in force per slot (vocab.SLOTS), and which versions made a skill.

`active` is the reader callers use; it writes the slot's baseline row on the first read. `challenge` proposes another
rule or other parameters on the evidence that located a fault: the same proposal on the same evidence (`basis`) is
refused, whatever became of the first. `adopt` asks the learning gate, supersedes the one in force and `revert` puts its
parent back, each in one transaction with a row of the improvement ledger. A version holds the digest of its rule's code
(`design.rule`, rules.digest) and is adopted only while the code is that.
"""
from __future__ import annotations

import json

from ..instance import learning_gate as gate, store as instance_store
from ..instance.errors import Conflict, NotFound, ValidationError
from . import rules, vocab
from .store import dumps, new_id, put, row_of, transaction

COLUMNS = ("id", "stage", "slot", "rule", "params", "parent", "state", "design", "evidence", "basis", "ledger_id",
           "created_at", "state_at")
JSON_COLUMNS = ("params", "design", "evidence")
_LEDGER_LEVEL = 3


def _slot(stage: str, slot: str, rule: str | None = None) -> tuple:
    rules = vocab.SLOTS.get((stage, slot))
    if rules is None or (rule is not None and rule not in rules):
        raise ValidationError("a method version names a slot and one of its rules")
    return rules


def _insert(db, stage, slot, rule, params, parent, state, design, basis, now) -> str:
    method_id = new_id("method")
    design = design | {"rule": rules.digest(stage, slot, rule, json.loads(params))}
    db.execute("INSERT INTO growth_methods(id, stage, slot, rule, params, parent, state, design, basis, created_at, "
               "state_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
               (method_id, stage, slot, rule, params, parent, state, dumps(design), basis, now, now))
    return method_id


def _in_force(db, stage: str, slot: str):
    return db.execute("SELECT id, rule, params FROM growth_methods WHERE stage=? AND slot=? "
                      "AND state IN ('baseline','adopted')", (stage, slot)).fetchone()


def active(db, stage: str, slot: str, now: float) -> tuple[str, str, dict]:
    """(id, rule, params) of the version in force; the slot's baseline is written when there is none yet."""
    baseline = _slot(stage, slot)[0]
    row = _in_force(db, stage, slot)
    if row is None:
        with transaction(db):
            row = _in_force(db, stage, slot)             # (another process may have written it meanwhile)
            if row is None:
                row = (_insert(db, stage, slot, baseline, "{}", None, "baseline", {}, vocab.ZERO_BASIS, now), baseline,
                       "{}")
    return row[0], row[1], json.loads(row[2])


def get(db, method_id: str) -> dict | None:
    row = db.execute(f"SELECT {', '.join(COLUMNS)} FROM growth_methods WHERE id=?", (method_id,)).fetchone()
    return row_of(COLUMNS, row, JSON_COLUMNS) if row else None


def versions(db, stage: str | None = None, slot: str | None = None) -> list[dict]:
    """Every version, in the order written."""
    return [row_of(COLUMNS, r, JSON_COLUMNS) for r in db.execute(
        f"SELECT {', '.join(COLUMNS)} FROM growth_methods WHERE (? IS NULL OR stage=?) AND (? IS NULL OR slot=?) "
        "ORDER BY rowid", (stage, stage, slot, slot))]


def challenge(db, stage: str, slot: str, rule: str, params: dict, *, basis: str, design: dict, now: float) -> str:
    """Propose a version against the one in force, on the cases `basis` digests. Conflict when the same proposal was
    made on the same cases before."""
    _slot(stage, slot, rule)
    text = dumps(params)
    with transaction(db):
        parent = active(db, stage, slot, now)[0]
        if db.execute("SELECT 1 FROM growth_methods WHERE stage=? AND slot=? AND rule=? AND params=? AND basis=?",
                      (stage, slot, rule, text, basis)).fetchone():
            raise Conflict("this was proposed on the same evidence before")
        return _insert(db, stage, slot, rule, text, parent, "challenger", design, basis, now)


def _move(db, method_id: str, old: tuple, new: str, now: float, evidence: dict | None = None,
          ledger_id: int | None = None) -> None:
    marks = ", ".join("?" * len(old))
    if db.execute(f"UPDATE growth_methods SET state=?, state_at=max(state_at, ?), evidence=coalesce(?, evidence), "
                  f"ledger_id=coalesce(?, ledger_id) WHERE id=? AND state IN ({marks})",
                  (new, now, None if evidence is None else dumps(evidence), ledger_id, method_id, *old)).rowcount != 1:
        raise Conflict(f"the method version is not {' or '.join(old)}")


def _ledger(db, version: dict, evidence: dict | None, decision: str, now: float,
            by: str = "gate") -> int:
    capability = f"growth.{version['stage']}.{version['slot']}"
    return db.execute("INSERT INTO improvement_ledger(capability, level, change, evidence, generalisation, regressions, "
                      "cost, reproducibility, decision, decided_by, created_at) VALUES(?,?,?,?,'{}','{}','{}','{}',?,"
                      "?,?)", (capability, _LEDGER_LEVEL, version["rule"], dumps(evidence or {}), decision, by, now)
                      ).lastrowid


def _known(db, method_id: str) -> dict:
    version = get(db, method_id)
    if version is None:
        raise NotFound("no such method version")
    return version


def adopt(db, method_id: str, evidence: dict, now: float) -> int:
    """Put a challenger in force; returns the ledger row's id. Conflict unless the learning gate allows it on `evidence`,
    the figures of its comparison (learning_gate.METHOD_FIGURES)."""
    with transaction(db):
        version = _known(db, method_id)
        if version["design"].get("rule") != rules.digest(*(version[k] for k in ("stage", "slot", "rule", "params"))):
            raise Conflict("the code of this rule was changed since it was compared")
        answer = gate.tier(db, gate.method_change(db, version, evidence), now=now)
        if answer.tier != "automatic":
            raise Conflict(f"{answer.reason}: the learning gate does not allow this change of method")
        ledger_id = _ledger(db, version, evidence, "retain", now)
        _move(db, active(db, version["stage"], version["slot"], now)[0], vocab.IN_FORCE, "superseded", now)
        _move(db, method_id, ("challenger",), "adopted", now, evidence, ledger_id)
        instance_store.bump_state_version(db)
    return ledger_id


def reject(db, method_id: str, evidence: dict, now: float) -> None:
    with transaction(db):
        _move(db, method_id, ("challenger",), "rejected", now, evidence)


def revert(db, method_id: str, evidence: dict, now: float, *, by: str = "gate") -> int:
    """Take an adopted version out of force and put its parent back; returns the ledger row's id. `by`: "owner" for the
    owner's undo (learning_gate.undo)."""
    with transaction(db):
        version = _known(db, method_id)
        ledger_id = _ledger(db, version, evidence, "revert", now, by)
        _move(db, method_id, ("adopted",), "reverted", now, evidence, ledger_id)
        _move(db, version["parent"], ("superseded",), "adopted", now)
        instance_store.bump_state_version(db)
    return ledger_id


def made_with(db, skill_id: str, stage: str, slot: str, method_id: str) -> str:
    """The version a skill is made with at a slot: that of its link, which is written with `method_id` when it has none."""
    with transaction(db):
        held = [m for _skill, *of, m in links(db, skill_id=skill_id) if of == [stage, slot]]
        if not held:
            link(db, skill_id, stage, slot, method_id)
        return held[0] if held else method_id


def link(db, skill_id: str, stage: str, slot: str, method_id: str) -> None:
    """Record which version a skill was made with, once per slot."""
    _slot(stage, slot)
    with transaction(db):
        db.execute("INSERT INTO growth_method_links(skill_id, stage, slot, method_id) VALUES(?,?,?,?)",
                   (skill_id, stage, slot, method_id))


def links(db, *, skill_id: str | None = None, method_id: str | None = None) -> list[tuple]:
    """(skill, stage, slot, method) rows of a skill or of a method version."""
    return db.execute("SELECT skill_id, stage, slot, method_id FROM growth_method_links WHERE (? IS NULL OR skill_id=?) "
                      "AND (? IS NULL OR method_id=?) ORDER BY rowid", (skill_id, skill_id, method_id, method_id)
                      ).fetchall()


def carry(live: list, live_links: list, copy, ledger: dict | None = None) -> set:
    """In a restored copy: the live file's versions as they stand, each naming its row of the improvement ledger by the
    copy's number (`ledger`, checkpoints._carry_ledger; None: as they are), and its links of the skills the copy holds."""
    copy.execute("DELETE FROM growth_method_links")
    copy.execute("DELETE FROM growth_methods")
    put(copy, "growth_methods", live if ledger is None else [r | {"ledger_id": ledger.get(r["ledger_id"])} for r in live])
    skills = {i for (i,) in copy.execute("SELECT id FROM nervous_skills")}
    put(copy, "growth_method_links", [r for r in live_links if r["skill_id"] in skills])
    return {r["id"] for r in live}
