"""Skill sync with version vectors (NERVOUS SPEC 15.7).

The home is the only writer of skill states. A device reports its vector, {lineage: [version, state]} of the copies
it holds, and the home answers with home-signed copies (signing.canonical_skill_copy) of:

- every `active` skill of an environment the device advertises and holds a live grant for, where the device's copy
  differs from the home's (a newer version, or a state change of the same version);
- and a `drop` list: every lineage the device holds whose home skill is retired, rolled back, superseded without an
  active successor, or forgotten (a lineage the home no longer holds at all), and every lineage whose copy the answer
  replaces (the device drops first, then stores: a rollback to a lower version reaches it).

A copy is a procedure record by reference only (SPEC 15.6): the skill body of `nsf.nervous.skill/1` without its
`sources` and `held` (WIRE_DROPPED: the home's episode ids stay home; review 2 finding 10), its lineage, version,
state, environment and verbs, and the digest of that body. Every other part of the body is what a run reads (the
steps' target descriptors, `pre` to apply, the expectations and `post` to check), and induction keeps no recorded
content in it (skills.CONTENT). The device's reader (`verified`) is strict on the same form: a copy whose body still
holds `sources` or `held` (the form an earlier home sent) is refused, whatever its signature (NSF-SKILL-1 is
unchanged); the home's next answer sends the current form. On the device it still passes `authority` at use, against
the device's grant copy and its own allow-list.

Copies of one lineage met together (one answer holding two, or a copy met again before a drop) resolve
deterministically with `newer`: the higher version wins; at the same version a terminal state wins over a live one;
then the larger body digest. It is a total order, so applying such copies in any order gives the same store. A
device syncs one answer at a time (embody.py), so answers never cross.

Writers: `copies_for` reads the home's `nervous_skills` (N9's tables; this lane writes none of them). Device side,
`apply` writes the embodiment store. Lead: N9's skill reader is the natural home for `_home_skills` once it lands
(a narrowly scoped reader here meanwhile).
"""

from __future__ import annotations

import hashlib
import json

from ...webcortex import signing
from .. import record, vocab
from . import protocol, store

TERMINAL = ("retired", "rolled_back", "superseded")
_RANK = {s: (1 if s in TERMINAL else 0) for s in vocab.SKILL_STATES}
WIRE_DROPPED = ("sources", "held")


def _body(raw) -> dict:
    body = json.loads(raw) if raw else {}
    return {k: v for k, v in body.items() if k not in WIRE_DROPPED}


def body_digest(body: dict) -> str:
    return hashlib.sha256(protocol.dumps(body)).hexdigest()


def newer(a: dict, b: dict) -> bool:
    """Whether copy `a` of a lineage supersedes copy `b` (module docstring): version, then a terminal state, then
    the body digest. A total order, so concurrent copies resolve the same way in any order."""
    return (a["version"], _RANK.get(a["state"], 0), a["body_digest"]) > \
        (b["version"], _RANK.get(b["state"], 0), b["body_digest"])


def _home_skills(db) -> dict:
    """{lineage: the home's current row of it}: the highest version, an active one first. (N9 owns these tables.)

    Note (lane N17): this is one of three readers of nervous_skills (record.skills/skill for the skills lane,
    observe.py's counts for Presence, and this one for the copies a device holds). They are left apart on purpose:
    unifying them touches the skills lane's files, so it waits for that lane; until then a change of the table's
    columns or states must be made in all three."""
    if not record.present(db, "nervous_skills"):
        return {}
    out = {}
    for row in db.execute("SELECT lineage, version, state, environment, verbs, body FROM nervous_skills "
                          "ORDER BY lineage, state = 'active', version"):
        lineage, version, state, environment, verbs, body = row
        out[lineage] = {"lineage": lineage, "version": version, "state": state, "environment": environment,
                        "verbs": json.loads(verbs), "body": _body(body)}
    return out


def _sign(home_key, skill: dict) -> dict:
    copy = dict(skill)
    copy["body_digest"] = body_digest(copy["body"])
    message = signing.canonical_skill_copy(copy["lineage"], copy["version"], copy["state"], copy["body_digest"])
    copy["signature"] = signing.b64(home_key.sign(message))
    return copy


def copies_for(db, device_row: dict, vector: dict, home_key, now: float) -> dict:
    """The home's answer to a device's vector: {"skills": [signed copies], "drop": [lineages]}."""
    held = {k: v for k, v in (vector or {}).items() if isinstance(k, str) and isinstance(v, list) and len(v) == 2}
    advert = device_row.get("advert") or {}
    advertised = set((advert.get("levels") or {}).keys())
    granted = {g[0] for g in db.execute("SELECT environment FROM nervous_grants WHERE device=? AND revoked_at IS NULL "
                                        "AND (expires_at IS NULL OR expires_at > ?)", (device_row["id"], now))}
    skills, drop = [], []
    home = _home_skills(db)
    for lineage, skill in sorted(home.items()):
        mine = held.get(lineage)
        # (a composite stays home: only the home can tell whether the skills it pins still stand)
        if skill["state"] == "active" and skill["environment"] in advertised and skill["environment"] in granted \
                and not skill["body"].get("uses"):
            if mine != [skill["version"], skill["state"]]:
                skills.append(_sign(home_key, skill))
                if mine is not None:
                    drop.append(lineage)        # the home's copy replaces the device's (a rollback lowers it)
        elif mine is not None:
            drop.append(lineage)
    drop += sorted(lineage for lineage in held if lineage not in home)
    return {"skills": skills, "drop": sorted(set(drop))}


def verified(home_key: bytes, copy: dict) -> bool:
    try:
        if not isinstance(copy["body"], dict) or set(WIRE_DROPPED) & set(copy["body"]):
            return False                    # the episode ids never cross: an older form is refused
        if body_digest(copy["body"]) != copy["body_digest"]:
            return False
        message = signing.canonical_skill_copy(copy["lineage"], copy["version"], copy["state"], copy["body_digest"])
        return signing.verify(signing.ED25519, home_key, signing.unb64(copy["signature"]), message)
    except (KeyError, TypeError, ValueError):
        return False


def apply(db, answer: dict, home_key: bytes, now: float) -> dict:
    """Device side: store the verified copies (by `newer`) and drop the listed lineages; returns {"stored", "dropped",
    "refused"} (a copy the pinned home key did not sign is refused)."""
    stored = dropped = refused = 0
    with store.write(db):
        for lineage in answer.get("drop") or []:
            dropped += db.execute("DELETE FROM skills WHERE lineage=?", (lineage,)).rowcount
        for copy in answer.get("skills") or []:
            if not isinstance(copy, dict) or not verified(home_key, copy):
                refused += 1
                continue
            row = db.execute("SELECT version, state, body_digest FROM skills WHERE lineage=?",
                             (copy["lineage"],)).fetchone()
            if row is not None and not newer(copy, dict(zip(("version", "state", "body_digest"), row))):
                continue
            # a terminal copy is kept (it outranks an older live one met later) and never used: only `active`
            # copies are run; the home's next answer drops it
            db.execute("INSERT OR REPLACE INTO skills(lineage, version, state, body_digest, copy, received_at) "
                       "VALUES(?, ?, ?, ?, ?, ?)", (copy["lineage"], copy["version"], copy["state"],
                                                     copy["body_digest"], json.dumps(copy, sort_keys=True), now))
            stored += 1
    return {"stored": stored, "dropped": dropped, "refused": refused}


def vector(db) -> dict:
    """Device side: {lineage: [version, state]} of the copies it holds."""
    return {lineage: [version, state] for lineage, version, state in
            db.execute("SELECT lineage, version, state FROM skills ORDER BY lineage")}


def held_copies(db) -> list:
    """Device side: the copies it may use (`active` only), by lineage."""
    return [json.loads(c) for (c,) in db.execute("SELECT copy FROM skills WHERE state='active' ORDER BY lineage")]


__all__ = ["TERMINAL", "WIRE_DROPPED", "apply", "body_digest", "copies_for", "held_copies", "newer", "vector", "verified"]
