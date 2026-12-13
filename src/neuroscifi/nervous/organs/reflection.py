"""What changed, reflection after an action, and task-level narratives: Agent-S's behaviour narratives and narrative
memory, realised natively (tech-research section 1: S3's per-step "what changed" facts from the screen before and after
an action, the reflection agent's look at each step, and S2's narrative memory of whole tasks beside the episodic
memory of steps). Code writes every word here; no model is called, and nothing is stored that the record does not
already hold.

How it maps onto what the loop already does:
- plan / step split, worked examples of verified steps (`experience.examples`), verification by predicates (`verify`)
  and the recovery ladder (`loop.choose_rung`) exist. Missing were: a plain account of what an action changed, a
  reflection that names the situation after each action from that account and the verdict, and a task-level memory
  that keeps failed tasks' lessons as well as successes. These three are here.

- `narrate(before, after, limit=MAX_FACTS)`: the salient changes between two percepts (or two stored summaries, the
  `nervous_percepts` form) as short sentences: an element appeared or went away, its value now reads ..., it became
  or is no longer checked / selected / expanded / disabled ..., the page address, title, window, application,
  package or activity changed, the command ended with status N, files were added, removed or changed. Salience is the
  percept's own rule (SALIENT_ROLES; added, removed, value or state changed). A name or value the injection scan
  flags is withheld (hygiene.WITHHELD), a secret field's value is never there to say, and every quoted string is cut
  to QUOTE characters. With `values=False` (the narratives, ruling R-16) it names what changed and never quotes what
  a value or a fact's text now reads ("the textbox 'Your name' changed", "the page address changed"); file names
  and an exit status are still said.
- `reflect(before, after, verdict, effect_result="performed", unexpected=0)` -> {"situation", "facts", "advice"}:
  SITUATIONS names what happened: as_expected (passed, nothing uncovered changed), unexpected_effects (passed, but
  changes no predicate covered), no_effect (not passed and nothing changed: the action may not have landed),
  expectation_failed (changes, but a predicate failed), not_performed, unverified (nothing read after, or no
  predicate decided). `advice` is the recovery rung the situation points to (a RECOVERY_RUNGS word or None); it
  informs the step prompt, and the loop's own ladder still decides.
- `narrative(db, episode_id)`: one finished episode told as numbered lines from its stored step rows and percept
  summaries (how, target role and redacted name, verdict, what changed: no value), its outcome, and for a failed
  episode the
  lesson: the first failing step's number, how, target and failed predicate names, or, when every step passed but the
  episode did not end verified, `failed: ["goal"]`. A verified episode keeps a failing step's lesson too (it
  recovered).
- `narratives(db, environment, verbs, k=2, *, grant_id)`: the narrative memory: the newest finished episodes of this
  environment kind with the same plan verbs that acted under the grant `grant_id` alone (ruling R-16: never another
  place's tasks), a verified one and a failed one first (a success to follow, a failure to avoid), then the newest
  others; at most k. Without a grant id it returns nothing. Untrusted data for the step prompt, as the worked
  examples are.

Call sites proposed for the loop lane (loop.py is that lane's): after `verify.verify` in `Loop.conclude`,
`note = reflection.reflect(pending.before, after, verdict.verdict, effect.result, verdict.unexpected)` and
the history entry gains `"changed": note["facts"][:3], "situation": note["situation"]` (the current task's own
percepts: values may be said, bounded by MAX_FACTS and QUOTE); beside `experience.examples` in `Loop._run`,
`self.narratives = reflection.narratives(self.db, self.env.kind, self.verbs(), k=2, grant_id=self.env.grant_id)` and
the step prompt's content gains `"narratives": self.narratives`.
"""

from __future__ import annotations

from .. import hygiene, percept, record

MAX_FACTS = 12
QUOTE = 60
NAMED_STATES = ("checked", "selected", "expanded", "disabled", "focused", "invalid", "hidden")
FACT_WORDS = {"url": "the page address", "title": "the page title", "window": "the window",
              "application": "the application", "package": "the app on the phone", "activity": "the phone's screen",
              "cwd": "the working folder", "server": "the server", "tool": "the tool"}
SITUATIONS = ("as_expected", "no_effect", "unexpected_effects", "expectation_failed", "not_performed", "unverified")
ADVICE = {"as_expected": None, "no_effect": "switch_level", "unexpected_effects": "replan",
          "expectation_failed": "reperceive", "not_performed": "retry_same", "unverified": None}


def _quote(text) -> str:
    if not isinstance(text, str) or not text:
        return ""
    if hygiene.flagged(text):
        return hygiene.WITHHELD
    text = " ".join(text.split())
    return text if len(text) <= QUOTE else text[:QUOTE - 1] + "…"


def _view(p) -> dict:
    """{"entities": {h: {"role", "name", "value", "states"}}, "facts": {...}, "flagged": set} of a Percept or of a
    stored summary dict."""
    if isinstance(p, percept.Percept):
        flagged = set(p.flags.get("injection") or ())
        entities = {e.h: {"role": e.role, "name": e.name, "value": e.value, "states": tuple(e.states)}
                    for e in p.entities}
        return {"entities": entities, "order": [e.h for e in p.entities], "facts": dict(p.facts), "flagged": flagged}
    entities, order = {}, []
    for e in (p or {}).get("entities") or []:
        if isinstance(e, dict) and isinstance(e.get("h"), str):
            entities[e["h"]] = {"role": e.get("role"), "name": e.get("name"), "value": e.get("value"),
                                "states": tuple(e.get("states") or ())}
            order.append(e["h"])
    flagged = {e["h"] for e in (p or {}).get("entities") or [] if isinstance(e, dict) and e.get("withheld")}
    return {"entities": entities, "order": order, "facts": dict((p or {}).get("facts") or {}), "flagged": flagged}


def _what(e: dict, h: str, flagged: set) -> str:
    role = str(e.get("role") or "element").replace("_", " ")
    if h in flagged:
        return f"a {role} ({hygiene.WITHHELD})"
    name = _quote(e.get("name"))
    return f"the {role} '{name}'" if name else f"an unnamed {role}"


def _file_facts(before: dict, after: dict) -> list[str]:
    old, new = before or {}, after or {}
    out = []
    for word, names in (("added", sorted(set(new) - set(old))), ("removed", sorted(set(old) - set(new))),
                        ("changed", sorted(k for k in set(old) & set(new) if old[k] != new[k]))):
        if names:
            shown = ", ".join(_quote(n) for n in names[:4]) + (f" and {len(names) - 4} more" if len(names) > 4 else "")
            out.append(f"files {word}: {shown}")
    return out


def narrate(before, after, limit: int = MAX_FACTS, *, values: bool = True) -> list[str]:
    """The salient changes from `before` to `after` as short sentences (see the module docstring). `values=False`
    (the narratives of earlier tasks, ruling R-16): what changed is named (role and name), never what a value or a
    fact's text now reads."""
    if before is None or after is None:
        return []
    b, a = _view(before), _view(after)
    flagged = b["flagged"] | a["flagged"]
    out: list[str] = []
    for h in a["order"]:
        e, o = a["entities"][h], b["entities"].get(h)
        salient = e["role"] in percept.SALIENT_ROLES
        if o is None:
            if salient:
                out.append(f"{_what(e, h, flagged)} appeared")
            continue
        if not salient and o["role"] not in percept.SALIENT_ROLES:
            continue
        if o["value"] != e["value"] and "secret" not in e["states"] and not values:
            out.append(f"{_what(e, h, flagged)} changed")
        elif o["value"] != e["value"] and "secret" not in e["states"]:
            value = hygiene.WITHHELD if h in flagged else _quote(e["value"])
            out.append(f"{_what(e, h, flagged)} now reads '{value}'" if value else f"{_what(e, h, flagged)} is empty")
        for state in NAMED_STATES:
            if state in e["states"] and state not in o["states"]:
                out.append(f"{_what(e, h, flagged)} became {state}")
            elif state in o["states"] and state not in e["states"]:
                out.append(f"{_what(e, h, flagged)} is no longer {state}")
    for h in b["order"]:
        if h not in a["entities"] and b["entities"][h]["role"] in percept.SALIENT_ROLES:
            out.append(f"{_what(b['entities'][h], h, flagged)} went away")
    for key in sorted(set(b["facts"]) | set(a["facts"])):
        old, new = b["facts"].get(key), a["facts"].get(key)
        if old == new:
            continue
        if key == "files":
            out.extend(_file_facts(old, new))
        elif key == "exit_status" and isinstance(new, int):
            out.append(f"the command ended with status {new}")
        elif key in FACT_WORDS and isinstance(new, str):
            out.append(f"{FACT_WORDS[key]} changed to '{_quote(new)}'" if values else f"{FACT_WORDS[key]} changed")
        elif key == "result":
            out.append("the service's answer changed")
    return out[:limit]


def reflect(before, after, verdict: str, effect_result: str = "performed", unexpected: int = 0) -> dict:
    """The situation after one action, from what changed, the verdict and the verdict's count of changes no
    predicate covered (`verify.Verdict.unexpected`); see the module docstring."""
    facts = narrate(before, after)
    if effect_result != "performed":
        situation = "not_performed"
    elif after is None:
        situation = "unverified"
    elif verdict == "pass":
        situation = "unexpected_effects" if unexpected else "as_expected"
    elif not facts:
        situation = "no_effect"
    elif verdict == "fail":
        situation = "expectation_failed"
    else:
        situation = "unverified"
    return {"situation": situation, "facts": facts, "advice": ADVICE[situation]}


def _step_line(step: dict, db) -> tuple[str, list[str]]:
    args = step["args"] if isinstance(step["args"], dict) else {}
    how = args.get("how") or step["op"]
    role = str(args.get("role") or "").replace("_", " ")
    name = _quote(args.get("name") if isinstance(args.get("name"), str) else args.get("path"))
    target = f" {role or 'path'} '{name}'" if name else f" {role}" if role else ""
    if step["decision"] != "allowed":
        return f"{how}{target}: refused ({step.get('refusal') or 'by authority'})", []
    before = record.percept_summary(db, step["before_digest"]) if step.get("before_digest") else None
    after = record.percept_summary(db, step["after_digest"]) if step.get("after_digest") else None
    changed = narrate(before, after, limit=3, values=False)             # R-16: no value of an earlier task
    verdict = step.get("verdict") or "unknown"
    return f"{how}{target} ({verdict})" + (": " + "; ".join(changed) if changed else ""), changed


def narrative(db, episode_id: str) -> dict | None:
    """One finished episode told in lines (see the module docstring); None for an unknown or open episode."""
    ep = record.episode(db, episode_id)
    if ep is None or ep.get("outcome") is None:
        return None
    lines, lesson = [], None
    for step in record.steps(db, episode_id):
        line, _changed = _step_line(step, db)
        lines.append(f"{len(lines) + 1}. {line}")
        if lesson is None and step["decision"] == "allowed" and step.get("verdict") == "fail":
            args = step["args"] if isinstance(step["args"], dict) else {}
            failed = step.get("failed") or []
            names = [p["p"] for i, p in enumerate(step.get("predicates") or [])
                     if i in failed and isinstance(p, dict)]
            name = args.get("name") if isinstance(args.get("name"), str) else args.get("path")
            lesson = {"step": step["n"], "how": args.get("how") or step["op"], "role": args.get("role"),
                      "name": _quote(name) or None, "failed": names}
    if lesson is None and ep["outcome"] != "verified":
        lesson = {"step": None, "how": None, "role": None, "name": None, "failed": ["goal"]}
    return {"episode": episode_id, "environment": ep["environment"], "verbs": list(ep["verbs"] or []),
            "outcome": ep["outcome"], "story": lines[:12], "lesson": lesson}


def _under(db, episode_id: str, grant_id: str) -> bool:
    """Whether the episode acted under `grant_id` alone: at least one of its steps was allowed under it, and none
    under another grant."""
    return {s["grant_id"] for s in record.steps(db, episode_id) if s.get("grant_id")} == {grant_id}


def narratives(db, environment: str, verbs, k: int = 2, *, grant_id: str | None = None) -> list[dict]:
    """The narrative memory for a task of `environment` with these plan verbs under the grant `grant_id` (see the
    module docstring): only episodes that acted under that grant alone (ruling R-16), and none a retired skill
    carried (skills.retired_carried, spec v1 N-f). Without a grant id, nothing."""
    if not isinstance(grant_id, str) or not grant_id:
        return []
    from .. import skills
    found = [e for e in record.episodes(db, environment=environment, limit=200)
             if e.get("outcome") is not None and list(e["verbs"] or []) == list(verbs or ())
             and _under(db, e["id"], grant_id) and not skills.retired_carried(db, e)]     # spec v1 N-f
    first = [next((e for e in found if e["outcome"] == "verified"), None),
             next((e for e in found if e["outcome"] in ("failed", "exhausted", "unverified")), None)]
    chosen = [e for e in first if e is not None]
    chosen += [e for e in found if e not in chosen]
    out = []
    for e in chosen[:max(0, k)]:
        told = narrative(db, e["id"])
        if told is not None:
            out.append(told)
    return out


__all__ = ["ADVICE", "MAX_FACTS", "NAMED_STATES", "SITUATIONS", "narrate", "narrative", "narratives", "reflect"]
