#!/usr/bin/env python3
"""Offline diagnostics for dialogue recall. No model, network, real individual or production settings.

Run with the project installed: python scripts/bench_dialogue_recall.py
The knowledge arm replays old rankings through the current dialogue filter. The history arm isolates the
retrieval and excerpt steps on fictional turns, independently of facts, recent activity, routing and generation.
"""
import json
import tempfile
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from neuroscifi.dialogue import compose, route, store, turn
from neuroscifi.instance import store as instance
from neuroscifi.webcortex import knowledge, state

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src/neuroscifi/webcortex/bench/memory_paraphrase.json"
RANKINGS = ROOT / "docs/quality/evidence/accel_after_memory_semantic.json"
NOW = 1800000000.0


def shortlist(items, retrieval, threshold):
    """Experimental single-candidate arm, for the recorded reranker only. A score is not a probability."""
    if not items or retrieval["mode"] != "semantic" or retrieval.get("ranked_by") != "rerank":
        return []
    first = items[0]
    if first["status"] != "accepted" or first["stale"] or first["contested"]:
        return []
    if first["score"] is None or first["score"] < threshold:
        return []
    return [first["id"]]


def tally(group, name, candidates, gold):
    stats = group.setdefault(name, dict(queries=0, any_gold=0, any_other=0, empty=0))
    stats["queries"] += 1
    stats["any_gold"] += int(bool(gold.intersection(candidates)))
    stats["any_other"] += int(bool(set(candidates) - gold))
    stats["empty"] += int(not candidates)


def lexical():
    """Exercise today's lexical query and dialogue paths on freshly written fictional facts."""
    corpus = json.loads(DATA.read_text())
    with tempfile.TemporaryDirectory() as folder, closing(
        instance.create(Path(folder) / "sample.sqlite", NOW)
    ) as db:
        state.set_config(db, {"enabled": True}, NOW)
        names = {}
        for n, (name, statement) in enumerate(corpus["facts"].items()):
            row = knowledge.assert_fact(db, statement, NOW + n)
            if row["status"] != "accepted" or row.get("superseded") or row["id"] in names:
                raise ValueError("Expected independent accepted facts")
            names[row["id"]] = name
        groups = {}
        for q in corpus["queries"]:
            text, gold = q["query"], set(q["gold"])
            result = knowledge.query(db, text, NOW + 2000, project=None)
            if result["retrieval"]["mode"] != "lexical":
                raise ValueError("Unexpected retrieval mode")
            ranked = [names[r["id"]] for r in result["items"]]
            kept = [names[k] for k, _ in turn._known(db, text, NOW + 2000)]
            group = groups.setdefault(q["class"], {})
            tally(group, "rank1", ranked[:1], gold)
            tally(group, "rank2", ranked[:2], gold)
            tally(group, "dialogue", kept, gold)
        return groups


def replay():
    """A conditional comparison. All returned IDs are treated as current, accepted owner knowledge."""
    corpus = json.loads(DATA.read_text())
    recorded = json.loads(RANKINGS.read_text())
    if recorded["facts_merged_by_the_write_path"] or recorded["limit"] != 10:
        raise ValueError("Expected ten candidates and no merged facts")
    summary = {}
    for q, row in zip(corpus["queries"], recorded["queries"], strict=True):
        if any(q[k] != row[k] for k in ("class", "query", "gold")):
            raise ValueError("The recorded rankings and current fixture differ")
        ids = row["all"]
        items = [dict(id=f, statement=corpus["facts"][f], status="accepted", stale=False, contested=False)
                 for f in ids]
        if items:
            items[0]["score"] = row["top_score"]  # only the leading score is recorded
        with patch.object(knowledge, "query", return_value={"items": items, "retrieval": row["retrieval"]}) as query:
            kept = [key for key, _ in turn._known(None, q["query"], NOW)]
            query.assert_called_once()
        gold = set(q["gold"])
        arms = {"rank1": ids[:1], "rank2": ids[:2], "dialogue": kept}
        for threshold in (0.25, 0.50, 0.75, 0.90):
            arms[f"probe_{threshold:.2f}"] = shortlist(items, row["retrieval"], threshold)
        for split in ("combined", row["half"]):
            group = summary.setdefault(split, {}).setdefault(q["class"], {})
            for name, candidates in arms.items():
                tally(group, name, candidates, gold)
    return {"recording": str(RANKINGS.relative_to(ROOT)), "recorded_at": recorded["generated_at"],
            "rankings_replayed": len(recorded["queries"]), "by_split": summary}


def history():
    """Compare the current 400-turn search with a diagnostic scan of all 1,024 eligible prior turns.

    Every owner turn is neutral, answered, from a previous thread and within retention. Mirror turn.py's
    simple cross-thread case only. No assistant replies go to compose.background. The scan is an upper
    bound on candidate availability for these probes, not a proposal to send old threads to a model.
    """
    depths = (1, 8, 100, 399, 400, 401, 512, 1024)
    probes = {d: (f"harbor{d} lantern{d}", f"badge{d}") for d in depths}
    probes[20] = ("lighthouse registry", "badgeLATE")
    probes[30] = ("automobile paint", "badgePARA")
    with tempfile.TemporaryDirectory() as folder, closing(
        instance.create(Path(folder) / "sample.sqlite", NOW - 200000)
    ) as db:
        old = store.new_id("dh_")
        with instance.write(db):
            for d in range(1024, 0, -1):
                text = f"Notebook entry {d} about the cafeteria."
                if d in probes:
                    words, marker = probes[d]
                    if d == 30:
                        words = "vehicle colour"
                    text = ("A quiet evening. " * 24 if d == 20 else "") + f"{words} {marker}"
                tid = store.add_turn(db, person=store.OWNER, thread=old, surface="console", said=text,
                                     reply="assistantOnly", situation="casual", detail={}, now=NOW - 14400 - d * 60)
                if d == 1:
                    newest = tid
            store.add_turn(db, person="a" * 64, thread=store.new_id("dh_"), surface="pocket",
                           said="harbor1 lantern1 foreignOnly", reply="", situation="casual", detail={}, now=NOW - 1)

        def run(limit):
            pool = [{**t, "reply": ""} for t in store.turns(db, store.OWNER, limit=limit)]
            out = {}
            for d, (question, marker) in probes.items():
                matches = route.similar(question, pool, least=turn.RECALL_LEAST, limit=3)
                excerpt = compose.background(recalled=[t for _, t in matches], now=NOW) or ""
                if "foreignOnly" in excerpt or "assistantOnly" in excerpt:
                    raise ValueError("Out-of-scope text in recalled background")
                out[str(d)] = {"retrieved": any(marker in t["said"] for _, t in matches),
                               "in_excerpt": marker in excerpt}
            return out

        results = {"window_400": run(400), "scan_1024": run(1024)}
        store.forget_turns(db, store.OWNER, NOW, turn_id=newest)
        results["after_forgetting_newest"] = run(1024)["1"]
        return results


if __name__ == "__main__":
    print(json.dumps({"lexical": lexical(), "knowledge": replay(), "history": history()}, indent=2, sort_keys=True))
