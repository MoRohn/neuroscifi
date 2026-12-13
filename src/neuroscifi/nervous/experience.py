"""Episodes and worked examples (NERVOUS SPEC section 11.1, AMENDMENTS A5, E2).

Every action task leaves one `nervous_episodes` row and every operation one `nervous_steps` row; the percepts the
episode and its steps name are kept as redacted summaries (`nervous_percepts`, `percept.summary`, with the affordance
signature routing's transfer rule reads, SPEC 12.3). The episode names its task and every summary it uses in
`nervous_refs` (a summary goes, by trigger, when the last row naming it goes).

- `open_episode` writes the episode at the first percept (its `initial_digest`); `finish` writes the outcome once.
- `keep` stores one percept summary; `step` and `resolve` write and resolve a step through `record`.
- `examples(db, intent_class, env_class, k=2)`: the newest `verified` episodes of the intent class whose channel is
  `independent` (ruling R-15: every step checked another way, and every passed goal claim read back or held before,
  one read back; an episode verified on one read-back beside a composed or acknowledged claim is no example), the same
  environment class first, then any class of the same environment kind; each is `{"verbs", "steps": [{"how", "role",
  "name", "verdict"}]}` with the target's name redacted and cut to 80 characters, and no value. Examples go to the
  STEP prompt only, as untrusted data (A5: the plan is made from the objective alone). An episode a skill carried
  is no example once the owner has retired that skill (`skills.retired_carried`, spec v1 N-f).
- `demonstrated(record)`: the steps of an owner's demonstration (`organs/demonstration.validate`; ValueError for a
  record that is not one), for the skills lane to align beside verified episodes (SPEC 11.2.1). Nothing calls it in
  the product yet; there is no command that records a demonstration.
"""

from __future__ import annotations

from . import percept, record

NAME_MAX = 80


def summary_row(p: percept.Percept, signature) -> dict:
    """The stored summary of a percept, with its affordance signature, within the summary byte cap."""
    out = percept.summary(p) | {"signature": signature}
    while len(percept.canonical_bytes(out)) > record.SUMMARY_MAX and out["entities"]:
        gone = out["entities"].pop()["h"]
        out["affordances"] = [a for a in out["affordances"] if a["h"] != gone]
        out["cut"] = True
    return out


def keep(db, p: percept.Percept, signature, now: float) -> str:
    """Store the summary of `p` (inside the caller's transaction, which also writes what names it); its digest."""
    record.put_percept(db, p.digest, p.env_kind, p.env_class, summary_row(p, signature), len(p.entities), now)
    return p.digest


def open_episode(db, *, episode_id: str, task_id: str | None, origin: str, device: str, p: percept.Percept,
                 signature, objective_digest: str, ceiling: str, ceiling_reason: str, verbs, intent_class: str,
                 policy_json: str | None, now: float) -> str:
    """Write the episode at its first percept, with its references (task, initial summary)."""
    with record.transaction(db):
        keep(db, p, signature, now)
        record.open_episode(db, {"id": episode_id, "task_id": task_id, "origin": origin, "device": device,
                                 "environment": p.env_kind, "objective_digest": objective_digest,
                                 "ceiling": ceiling, "ceiling_reason": ceiling_reason, "initial_digest": p.digest,
                                 "started_at": now, "env_class": p.env_class, "intent_class": intent_class,
                                 "verbs": list(verbs), "policy": policy_json})
        if task_id is not None:
            record.add_ref(db, "episode", episode_id, "task", task_id)
        record.add_ref(db, "episode", episode_id, "percept", p.digest)
    return episode_id


def finish(db, episode_id: str, *, outcome: str, channel: str, final: percept.Percept | None, signature,
           now: float, **counters) -> None:
    """Write the episode's outcome once, with its final summary and counters."""
    with record.transaction(db):
        final_digest = None
        if final is not None:
            final_digest = keep(db, final, signature, now)
            record.add_ref(db, "episode", episode_id, "percept", final_digest)
        record.finish_episode(db, episode_id, outcome=outcome, channel=channel, final_digest=final_digest,
                              finished_at=now, **counters)


def _example(db, ep: dict) -> dict:
    out = []
    for s in record.steps(db, ep["id"]):
        if s["decision"] != "allowed":
            continue
        args = s["args"] if isinstance(s["args"], dict) else {}
        name = args.get("name") if isinstance(args.get("name"), str) else args.get("path")
        out.append({"how": args.get("how"), "role": args.get("role"),
                    "name": name[:NAME_MAX] if isinstance(name, str) else None, "verdict": s["verdict"]})
    return {"verbs": ep["verbs"], "steps": out}


def examples(db, intent_class: str | None, env_class: str, k: int = 2, *, environment: str | None = None,
             verbs=None) -> list[dict]:
    """At most `k` worked examples (see the module docstring): never a value, only the how, role, redacted name and
    verdict of each step. With `intent_class` None, the episodes of `environment` whose plan verbs are `verbs` (the
    loop's retrieval: the class holds the roles of the verified steps, which are not known before acting)."""
    if intent_class is not None:
        found = record.episodes(db, intent_class=intent_class, outcome="verified", limit=50)
    else:
        found = [e for e in record.episodes(db, environment=environment, outcome="verified", limit=200)
                 if list(e["verbs"]) == list(verbs or ())][:50]
    from . import skills
    found = [e for e in found if e["channel"] == "independent"          # ruling R-15
             and not skills.retired_carried(db, e)]                     # a retired skill's episodes (spec v1 N-f)
    same = [e for e in found if e["env_class"] == env_class]
    rest = [e for e in found if e["env_class"] != env_class]
    return [_example(db, e) for e in (same + rest)[:max(0, k)]]


def demonstrated(record_) -> list[dict]:
    """The steps of the owner's demonstration record, checked (see the module docstring); ValueError otherwise."""
    from .organs import demonstration          # inside: the recorders pull in the web level
    return demonstration.validate(record_)


__all__ = ["NAME_MAX", "demonstrated", "examples", "finish", "keep", "open_episode", "summary_row"]
