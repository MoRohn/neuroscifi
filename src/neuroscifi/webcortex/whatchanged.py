"""What changed? (V1 K2, brief section 3, spec 2 K2): a deterministic builder over stored records for one task.

Five fields, each {"value", "settled": true|false, "records": [ids it came from]}:
  prior_conclusion        the version of knowledge the task used or produced that no longer holds, else the held
                          item of the task a source changes (the version triage judged it against), else the report's
                          lead, settled: nothing it rests on changed; unsettled when the report rests on an item the
                          owner forgot since (its memory says it quotes a forgotten item, or an item it made is gone);
  decisive_fact           the live version that replaced it (else the first source triage judged `changes`, unsettled:
                          nobody accepted it);
  source                  that fact's address and the passage it was read in (a stored claim's text);
  current_recommendation  the live version now held (settled when the owner or verification accepted it);
  unsettled               open re-check marks and open questions about those items, and sources that change a held
                          fact that no item reflects yet.
A field the records cannot establish has value None and is named in `uncertain`; nothing is filled from wording.
`affected` lists the earlier answers resting on a changed version (premises.affected_tasks, k1). `updates` are the
counts of the triaged sources since the task finished (triage.counts, recomputed from the rows at answer time).
Two more fields say the effects since the task finished (v1 F3; the brief's "I've revised the draft and left your
edits intact. Nothing has been sent."), from records only:
  drafts  each file the artifact pipeline wrote since (artifacts/revise.py placements, and the kind of write its
          "exported" event records): {"path", "artifact_id", "at", "write", "revised", "owner_edits",
          "owner_edits_kept"}; a merge kept the owner's edits and read them back; a write whose kind is not recorded
          leaves the field unsettled; [] when nothing was written; None when the artifact store cannot be read;
  sent    {"sent", "may_have_been_sent"}: allowed action steps since whose risk is `outward` (sent when performed; begun
          and never acknowledged, or ended in an error, it may have been sent), and steps that cannot be undone outside
          a folder (the record cannot tell whether they sent anything); None without the action record.
`sentence` is composed from these fields by code."""
from __future__ import annotations

import sqlite3

from ..instance import store
from ..instance.errors import InstanceError
from . import premises, state, triage

FIELDS = ("prior_conclusion", "decisive_fact", "source", "current_recommendation", "unsettled")
EFFECTS = ("drafts", "sent")
REVISE_WRITE = "revise:"            # artifacts/revise.py: the kind of an "exported" event of a write (its action)
MAX_SAID_DRAFTS = 3


def _field(value, settled, records):
    return {"value": value, "settled": bool(settled), "records": list(records)}


def _head(db, kid):
    """The live version at the end of `kid`'s supersedes chain, else None."""
    seen = set()
    while kid is not None and kid not in seen:
        seen.add(kid)
        row = db.execute("SELECT superseded_by, status FROM web_knowledge WHERE id=?", (kid,)).fetchone()
        if row is None:
            return None
        if row[0] is None:
            return kid if row[1] in state.LIVE_KNOWLEDGE else None
        kid = row[0]
    return None


def _passage(db, item):
    """(url, passage, claim id) of the item's first supporting claim still held, else of its first source."""
    for cid in item["supporting"]:
        row = db.execute("SELECT source_url, text, id FROM web_claims WHERE id=? ORDER BY created_at LIMIT 1",
                         (str(cid),)).fetchone()
        if row:
            return row
    first = next((s for s in item["sources"] if isinstance(s, dict) and s.get("url")), None)
    return (first["url"], None, None) if first else None


def _triage(db, task, now):
    """Judge the sources recorded since the task finished by other tasks (earliest first) and return the rows."""
    since = task["finished_at"] or task["created_at"]
    ids = [r[0] for r in db.execute("SELECT id FROM web_sources WHERE task_id<>? AND retrieved_at>? ORDER BY "
                                    "coalesce(published_at, retrieved_at), id", (task["id"], since))]
    try:
        with store.write(db):
            triage.classify(db, task["id"], ids, project=task.get("project"), topic=task["objective"], now=now)
    except InstanceError:           # writes paused: the earlier judgements stay; counts read what is stored
        pass
    return triage.rows(db, task["id"])


def _rests_on_forgotten(db, report) -> bool:
    """Whether the report drew on or made a knowledge item the owner forgot since (V1 K6 marks a report that used one;
    an id the report made that is no longer held was forgotten: ids are never given again)."""
    if (report.get("memory") or {}).get("quotes_forgotten"):
        return True
    made = [i for i in (report.get("consolidation") or {}).get("provisional") or []
            if isinstance(i, int) and not isinstance(i, bool)]
    return any(db.execute("SELECT 1 FROM web_knowledge WHERE id=?", (i,)).fetchone() is None for i in made)


def _drafts(db, since):
    """The files the artifact pipeline wrote since `since` (module docstring), oldest first; None when the artifact
    store cannot be read."""
    from ..artifacts import store as artifacts
    from ..artifacts.types import ArtifactError
    try:
        side = artifacts._sidecar(db, create=False)
        if side is None:
            return []
        with side:
            rows = side.call(lambda c: c.execute("SELECT path, artifact_id, sha256, placed_at FROM placements WHERE "
                                                 "placed_at>? ORDER BY placed_at, path", (since,)).fetchall())
    except (ArtifactError, InstanceError, OSError, sqlite3.Error):
        return None
    out = []
    for path, artifact_id, sha, at in rows:
        kind = db.execute("SELECT kind FROM artifact_events WHERE artifact_id=? AND action='exported' AND sha256=? "
                          "ORDER BY id DESC LIMIT 1", (artifact_id, sha)).fetchone()
        write = kind[0][len(REVISE_WRITE):] if kind and str(kind[0] or "").startswith(REVISE_WRITE) else None
        out.append({"path": path, "artifact_id": artifact_id, "at": at, "write": write,
                    "revised": None if write is None else write in ("merge", "replace"),
                    "owner_edits": None if write is None else write in ("merge", "keep"),
                    "owner_edits_kept": None if write is None else write in ("merge", "keep")})
    return out


def _sent(db, since):
    """{"sent", "may_have_been_sent"} since `since` from the action record (module docstring); None without it."""
    from ..nervous import record
    if not (record.present(db, "nervous_steps") and record.present(db, "nervous_episodes")):
        return None
    sent = maybe = 0
    for risk, result, environment in db.execute(
            "SELECT s.risk, s.result, e.environment FROM nervous_steps s JOIN nervous_episodes e ON e.id = s.episode_id "
            "WHERE s.decision='allowed' AND s.at>? AND s.risk IN ('outward','irreversible') AND s.result IN "
            "('performed','performing','error')", (since,)):
        if risk == "outward" and result == "performed":
            sent += 1
        elif risk == "outward" or environment != "files":
            maybe += 1
    return {"sent": sent, "may_have_been_sent": maybe}


def build(db, task_id, now, *, family=None) -> dict:
    """The what-changed answer of `task_id` (module docstring). `family`: the asker is that Pocket family, not marked as
    the owner's (v1 F3, as resume.card's): it reads only what its own questions produced. The owner's drafts and sends
    are withheld from it, the earlier answers named are only that family's, and the updates counted are only the
    sources that family's tasks read. The fields that quote knowledge or sources (FIELDS) stay only when every item the
    answer rests on was made by a task of that family and every source or claim it quotes or lists was read by one
    (its reports showed them); otherwise they are withheld with the earlier answers: value None, no records, named in
    `withheld`, never quoted in the sentence, and `rests_on` names nothing (so it never names another task)."""
    if family is not None:
        return _for_family(db, build(db, task_id, now), family)
    from . import knowledge
    task = state.task(db, task_id)
    report = task["result"] if isinstance(task.get("result"), dict) else {}
    ids = [r[0] for r in db.execute("SELECT DISTINCT knowledge_id FROM web_task_premises WHERE task_id=? ORDER BY "
                                    "knowledge_id", (task_id,))]
    changed = []
    for kid in ids:
        try:
            item = knowledge.row(db, kid)
        except InstanceError:
            continue
        if item["status"] not in state.LIVE_KNOWLEDGE:
            changed.append((item, _head(db, kid)))
    classes = _triage(db, task, now)
    # a change to what the task rested on first: only that conclusion is revised
    moving = sorted((r for r in classes if r["class"] == "changes"), key=lambda r: r["knowledge_id"] not in ids)
    judged = knowledge.row(db, moving[0]["knowledge_id"]) if moving and moving[0]["knowledge_id"] in ids else None
    forgotten = _rests_on_forgotten(db, report)
    uncertain, out = [], {}
    if changed:
        old, head = changed[0]
        out["prior_conclusion"] = _field({"knowledge_id": old["id"], "statement": old["statement"],
                                          "version": old["version"], "status": old["status"]}, True, [old["id"]])
    elif judged is not None:
        out["prior_conclusion"] = _field({"knowledge_id": judged["id"], "statement": judged["statement"],
                                          "version": moving[0]["knowledge_version"], "status": judged["status"]},
                                         True, [judged["id"]])
        head = None
    elif report.get("summary") or report.get("answer"):
        lead = report.get("summary") or next((a.get("text") for a in report["answer"] if isinstance(a, dict)), None)
        out["prior_conclusion"] = _field({"task_id": task_id, "statement": lead}, not forgotten, [task_id])
        head = None
        if forgotten:
            uncertain.append("prior_conclusion")
    else:
        out["prior_conclusion"], head = _field(None, False, []), None
        uncertain.append("prior_conclusion")
    new = knowledge.row(db, head) if changed and head is not None else None
    if new is not None:
        out["decisive_fact"] = _field({"knowledge_id": new["id"], "statement": new["statement"],
                                       "version": new["version"]}, new["status"] == "accepted", [new["id"]])
        found = _passage(db, new)
        out["source"] = _field({"url": found[0], "passage": found[1]}, found[1] is not None,
                               [new["id"]] + ([found[2]] if found[2] else [])) if found else _field(None, False, [])
    elif moving:
        row = db.execute("SELECT c.source_url, c.text, c.id FROM web_claims c WHERE c.source_id=? ORDER BY "
                         "c.sentence_index LIMIT 1", (moving[0]["source_id"],)).fetchone()
        out["decisive_fact"] = _field({"source_id": moving[0]["source_id"], "statement": row[1] if row else None,
                                       "against_knowledge_id": moving[0]["knowledge_id"]}, False,
                                      [moving[0]["source_id"]])
        out["source"] = _field({"url": row[0], "passage": row[1]} if row else None, False,
                               [moving[0]["source_id"]] + ([row[2]] if row else []))
    elif changed:                    # rejected or archived by the owner, nothing replaced it
        out["decisive_fact"] = _field({"knowledge_id": changed[0][0]["id"], "status": changed[0][0]["status"],
                                       "note": changed[0][0]["note"]}, True, [changed[0][0]["id"]])
        out["source"] = _field({"by": "owner"}, True, [changed[0][0]["id"]])
    else:       # established: nothing it rests on changed (unless the owner forgot part of it)
        out["decisive_fact"] = _field(None, not forgotten, [])
        out["source"] = _field(None, not forgotten, [])
    if new is not None:
        out["current_recommendation"] = _field({"knowledge_id": new["id"], "statement": new["statement"]},
                                               new["status"] == "accepted", [new["id"]])
    elif changed or moving:
        out["current_recommendation"] = _field(None, False, [])
        uncertain.append("current_recommendation")
    else:
        out["current_recommendation"] = out["prior_conclusion"]
    involved = [i for i, _ in changed] + ([new] if new else [])
    marks = [premises.open_mark(db, "knowledge", i["id"]) for i in involved]
    questions = [r for i in involved for r in db.execute(
        "SELECT id, scope FROM pending WHERE resolved_at IS NULL AND scope=?", (f"web:knowledge:{i['id']}",))]
    open_items = [{"recheck": m["id"]} for m in marks if m] + [{"question": q[0], "scope": q[1]} for q in questions] \
        + [{"source_id": r["source_id"], "changes": r["knowledge_id"]} for r in moving
           if new is None or r["knowledge_id"] != new["id"]]
    out["unsettled"] = _field(open_items, not open_items, [x.get("recheck") or x.get("question") or x["source_id"]
                                                           for x in open_items])
    for name in FIELDS:
        if out[name]["value"] is None and name not in uncertain and not out[name]["settled"]:
            uncertain.append(name)
    affected, answers = [], set()           # one row per earlier answer: found and used, it rests on it once
    for a in premises.affected_tasks(db, changed[0][0]["id"]) if changed else []:
        if a["task_id"] not in answers:
            answers.add(a["task_id"])
            affected.append(a)
    cut = triage.not_counted(db, task_id)
    if cut:
        uncertain.append("updates")
    since = task["finished_at"] or task["created_at"]
    drafts, sent = _drafts(db, since), _sent(db, since)
    out["drafts"] = _field(drafts, drafts is not None and all(d["write"] is not None for d in drafts),
                           [d["artifact_id"] for d in drafts or ()])
    out["sent"] = _field(sent, sent is not None and not sent["may_have_been_sent"], [])
    uncertain += [name for name in EFFECTS if not out[name]["settled"]]
    quoted = [moving[0]["source_id"]] if moving and new is None else []
    claimed = [r for r in out["source"]["records"] if isinstance(r, str)]
    from_tasks = {r[0] for sid in quoted for r in db.execute("SELECT task_id FROM web_sources WHERE id=?", (sid,))} \
        | {r[0] for cid in claimed for r in db.execute("SELECT task_id FROM web_claims WHERE id=?", (cid,))}
    from_knowledge = {v[k] for name in FIELDS[:4] for v in [out[name]["value"] or {}]
                      for k in ("knowledge_id", "against_knowledge_id") if isinstance(v.get(k), int)}
    result = {"task_id": task_id, **out, "uncertain": uncertain, "updates": triage.counts(db, task_id),
              # what the answer quotes besides its own task, by id: a voice reply records it, so that forgetting any
              # of them takes the reply (instance.governance._what_changed_on, v1 F3)
              "rests_on": {"knowledge": sorted(from_knowledge), "tasks": sorted(from_tasks - {task_id})},
              "updates_not_counted": cut,
              "affected": [{k: a[k] for k in ("task_id", "knowledge_id", "relation", "says")} for a in affected],
              "as_of": now, "withheld": []}
    result["sentence"] = sentence(result)
    return result


def _for_family(db, result, family) -> dict:
    """`result` as a phone of `family` not marked as the owner's reads it (build)."""
    def mine(task_id):
        return db.execute("SELECT 1 FROM web_tasks WHERE id=? AND family=?", (task_id, family)).fetchone() is not None
    unsettled = result["unsettled"]["value"] or ()
    ids = set(result["rests_on"]["knowledge"]) | {x["changes"] for x in unsettled if isinstance(x.get("changes"), int)}
    listed = [x["source_id"] for x in unsettled if x.get("source_id") is not None]
    tasks = set(result["rests_on"]["tasks"]) | {r[0] for sid in listed
                                                for r in db.execute("SELECT task_id FROM web_sources WHERE id=?",
                                                                    (sid,))}
    if all(db.execute("SELECT 1 FROM web_knowledge k JOIN web_tasks t ON t.id = k.task_id WHERE k.id=? AND "
                      "t.family=?", (kid, family)).fetchone() for kid in ids) and all(mine(t) for t in tasks):
        out = dict(result, withheld=list(EFFECTS), uncertain=[n for n in result["uncertain"] if n not in EFFECTS],
                   affected=[a for a in result["affected"] if mine(a["task_id"])])
        for name in EFFECTS:
            out[name] = _field(None, False, [])
    else:
        out = _withheld(result)
    cut = triage.not_counted(db, result["task_id"], family)
    out.update(updates=triage.counts(db, result["task_id"], family), updates_not_counted=cut,
               uncertain=[n for n in out["uncertain"] if n != "updates"] + (["updates"] if cut else []))
    out["sentence"] = sentence(out)
    return out


def _withheld(result) -> dict:
    out = dict(result, affected=[], withheld=list(FIELDS) + ["affected"], rests_on={"knowledge": [], "tasks": []},
               uncertain=[n for n in result["uncertain"] if n not in FIELDS])
    for name in FIELDS + EFFECTS:
        out[name] = _field(None, False, [])
    out["withheld"] = list(FIELDS) + ["affected"] + list(EFFECTS)
    out["uncertain"] = [n for n in out["uncertain"] if n not in EFFECTS]
    return out


def _effects_said(r) -> list:
    """The drafts and what was sent, in words (module docstring); nothing for a field withheld or not read."""
    parts = []
    drafts = (r.get("drafts") or {}).get("value") or []
    said = {"merge": "I revised {name} and left your edits intact.", "replace": "I revised {name}; it held no edits "
            "of yours.", "new": "I wrote {name}, a new file."}
    shown = [d for d in drafts if d["write"] in said]
    for d in shown[:MAX_SAID_DRAFTS]:
        parts.append(said[d["write"]].format(name=d["path"].rstrip("/").rsplit("/", 1)[-1]))
    if len(shown) > MAX_SAID_DRAFTS:
        parts.append(f"{len(shown) - MAX_SAID_DRAFTS} more files were written.")
    sent = (r.get("sent") or {}).get("value")
    if sent is not None:
        if not sent["sent"] and not sent["may_have_been_sent"]:
            parts.append("Nothing has been sent.")
        if sent["sent"]:
            parts.append(f"{sent['sent']} thing{' was' if sent['sent'] == 1 else 's were'} sent since.")
        if sent["may_have_been_sent"]:
            n = sent["may_have_been_sent"]
            parts.append(f"{n} more may have been sent: {'its' if n == 1 else 'their'} result was not recorded.")
    return parts


def sentence(r) -> str:
    """The line the owner reads, composed from the fields (never from a model)."""
    parts = []
    u = r["updates"]
    if u["sources"]:
        parts.append(f"Of {u['sources']} new source{'s' if u['sources'] != 1 else ''} ({u['distinct']} distinct), "
                     f"{u['by_class']['changes']} change{'s' if u['by_class']['changes'] != 1 else ''} what is held "
                     f"and {u['by_class']['confirms']} confirm{'s' if u['by_class']['confirms'] == 1 else ''} it.")
    if r.get("updates_not_counted"):
        n = r["updates_not_counted"]
        parts.append(f"{n} more listed update{'s were' if n != 1 else ' was'} not kept, so "
                     f"{'they are' if n != 1 else 'it is'} not counted.")
    prior, fact = r["prior_conclusion"]["value"], r["decisive_fact"]["value"]
    if fact and fact.get("statement") and prior and prior.get("statement"):
        parts.append(f"Before: «{prior['statement'][:160]}». Now: «{fact['statement'][:160]}»"
                     + ("" if r["decisive_fact"]["settled"] else " (not accepted yet)") + ".")
    elif fact is None and r["decisive_fact"]["settled"]:
        parts.append("Nothing the earlier answer rests on has changed.")
    src = r["source"]["value"]
    if src and src.get("url"):
        parts.append(f"Source: {src['url']}.")
    if r["affected"]:
        parts.append(f"{len(r['affected'])} earlier answer(s) rest on the replaced version.")
    parts += _effects_said(r)
    if r["uncertain"]:
        parts.append("Not established: " + ", ".join(n.replace("_", " ") for n in r["uncertain"]) + ".")
    if r.get("withheld"):
        parts.append("Withheld on this device: " + ", ".join(n.replace("_", " ") for n in r["withheld"]) + ".")
    return " ".join(parts)
