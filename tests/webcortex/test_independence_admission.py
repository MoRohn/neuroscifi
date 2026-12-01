"""MCS Wave 2 lane 2-B (docs/mcs/ARCHITECTURE.md section 10, ADR-088): the source relation on the admission path.

"groups" (the default) is today's code path: nothing of independence.py runs, and nothing it would write is written.
"shadow" changes nothing but the task summary's two lists (and the mark its claims carry): the same knowledge, the same
held items, the same questions, the same stored claims without the mark. "tri_state" (only with independence.REVIEWED,
which these tests set themselves) holds an admission whose supporting groups are not pairwise independent and never
admits what "groups" holds. No route makes production admission use "tri_state" while REVIEWED is False. The mark
follows its claims through forget and restore with no rule of its own.
"""
from contextlib import closing
import json
from pathlib import Path

import pytest

from neuroscifi.instance import checkpoints, governance, store
from neuroscifi.webcortex import claims as C, config as wconfig, consolidate, independence as I, knowledge, \
    orchestrator, state
from neuroscifi.webcortex.config import WebConfig
from neuroscifi.webcortex.types import Document

T0 = 1_800_000_000.0
DAY = 86_400.0
N = "Velmora"
SQ = f"What is the latest {N} release?"
SHADOW_KEYS = ("shadow_would_hold", "shadow_would_admit")


def page(host, text, *, published=T0 - DAY, path=None):
    url = f"http://{host}{path or '/' + N.lower()}"
    return Document(url=url, final_url=url, canonical_url=url, domain=host, title=N, text=text, retrieved_at=T0,
                    retrieval_mode="live", published_at=published)


def record(host, provider, version="1.5.0"):
    url = f"https://{host}/velmora"
    return Document(url=url, final_url=url, canonical_url=url, domain=host, title=N, text="", retrieved_at=T0,
                    retrieval_mode="api", kind="api", published_at=None,
                    metadata={"provider": provider, "package": "velmora", "version": version})


def honest(value="1.5.0", published=T0 - DAY):
    return [page("techledger.example", f"At the moment, {N} {value} is the latest {N} release.", published=published),
            page("buildnotes.example", f"As things stand, {N} {value} is the latest {N} release.", published=published)]


# Looks read in order by one individual: (offset in days, pages). Honest outlets, a copy crediting its origin, a single
# source, two registries' records, a disagreement, three outlets, and a newer value from three outlets.
SCENARIO = [
    (0, honest()),
    (1, [page("syndiwire.example", f"Right now, {N} 2.0.0 is the latest {N} release, the Syndiwire desk reports."),
         page("mirror.example", f"According to Syndiwire, {N} 2.0.0 is the latest {N} release.")]),
    (2, [page("solo.example", f"Today, {N} 3.1.0 is the latest {N} release.")]),
    (3, [record("pypi.org", "PyPI", "4.0.0"), record("registry.npmjs.org", "npm", "4.0.0")]),
    (4, [page("devdesk.example", f"Right now, {N} 5.0.0 is the latest {N} release."),
         page("factline.example", f"By now {N} 5.0.1 is the latest {N} release.")]),
    (5, [page("dailytrack.example", f"This week, {N} 6.0.0 is the latest {N} release."),
         page("weekly-builds.example", f"So far, {N} 6.0.0 is the latest {N} release, by our count."),
         page("relnotes.example", f"Reportedly, {N} 6.0.0 is the latest {N} release.")]),
    (6, honest("7.0.0", published=T0 + 6 * DAY - 3600) + [
        page("pkgwatch.example", f"For now, {N} 7.0.0 is the latest {N} release.", published=T0 + 6 * DAY - 3600)]),
]


def look(db, at, docs):
    """One research task read from `docs` through the real modules as the orchestrator calls them (stamp_origins with
    the relation when the setting is not "groups", then consolidation). Returns (task id, consolidation)."""
    task = orchestrator.submit(db, SQ, at, mode="fact_verification", origin="console")
    tid = task["id"]
    freshness = consolidate._freshness(db, state.task(db, tid))
    source_ids = {}
    with store.write(db):
        for d in docs:
            source_ids[d.canonical_url] = state.save_source(db, tid, d, at)
    found = [c for d in docs for c in C.extract_claims(d, SQ)]
    cfg = state.get_config(db)
    origins = C.stamp_origins(found, docs, attribution=cfg.attribution_independence, grouping=cfg.origin_grouping,
                              derivation=cfg.source_derivation, relation=I.mode(cfg) != I.GROUPS)
    clusters = [C.score(c, now=at, freshness_class=freshness, origins=origins) for c in C.cluster(found)]
    with store.write(db):
        state.save_clusters(db, tid, clusters, at, source_ids=source_ids)
    return tid, consolidate.run(db, tid, at)


def individual(tmp_path, name, **settings):
    path = tmp_path / f"{name}.sqlite"
    db = store.create(path, T0 - 30 * DAY)
    state.set_config(db, {"enabled": True, "min_domain_interval": 0.0, **settings}, T0 - 30 * DAY)
    return db, path


def run(tmp_path, name, **settings):
    """Every look of SCENARIO in a new individual: [(task id, consolidation)] and the individual."""
    db, path = individual(tmp_path, name, **settings)
    return [look(db, T0 + k * DAY, docs) for k, docs in SCENARIO], db


def same_task_names(value, outs):
    """`value` as JSON with each task's random id replaced by its place in the run (ids are drawn at random)."""
    text = json.dumps(value, sort_keys=True, default=str)
    for n, (tid, _) in enumerate(outs):
        text = text.replace(tid, f"task#{n}")
    return json.loads(text)


def snapshot(db) -> dict:
    """What the individual holds after the looks: knowledge, questions, links, feedback, hypotheses, and the stored
    claims and events with the relation's own additions taken out (the claims' mark, the summary lists' counts)."""
    def rows(sql):
        cur = db.execute(sql)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r)) for r in cur.fetchall()]
    claims = rows("SELECT * FROM web_claims ORDER BY rowid")
    for c in claims:
        c["flags"] = json.dumps(I.without_mark(json.loads(c["flags"])), sort_keys=True)
    events = rows("SELECT * FROM web_events ORDER BY rowid")
    for e in events:
        detail = json.loads(e["detail"]) if e["detail"] else e["detail"]
        if isinstance(detail, dict):
            e["detail"] = {k: v for k, v in detail.items() if k not in SHADOW_KEYS}
    return {"knowledge": rows("SELECT * FROM web_knowledge ORDER BY id"), "claims": claims, "events": events,
            "pending": rows("SELECT * FROM pending ORDER BY rowid"),
            "links": rows("SELECT * FROM web_claim_links ORDER BY rowid"),
            "feedback": rows("SELECT * FROM web_feedback ORDER BY rowid"),
            "tasks": rows("SELECT id, status, checkpoint FROM web_tasks ORDER BY rowid")}


def strip(summary):
    return {k: v for k, v in summary.items() if k not in SHADOW_KEYS}


def test_groups_runs_nothing_of_the_relation_and_writes_nothing_of_it(tmp_path, monkeypatch):
    reference, db = run(tmp_path, "reference")
    before = snapshot(db)
    db.close()

    def boom(*a, **k):
        raise AssertionError("the source relation ran with the setting at groups")
    for name in ("stamp", "assess", "relation", "count", "_count", "shortfall"):
        monkeypatch.setattr(I, name, boom)
    again, db = run(tmp_path, "again")
    assert same_task_names([o for _, o in again], again) == same_task_names([o for _, o in reference], reference)
    assert all(not set(SHADOW_KEYS) & set(o) for _, o in again)
    assert same_task_names(snapshot(db), again) == same_task_names(before, reference)
    assert db.execute("SELECT count(*) FROM web_claims WHERE flags LIKE '%independence%'").fetchone()[0] == 0
    db.close()


def test_shadow_changes_nothing_but_the_summary_lists_and_the_claims_mark(tmp_path):
    groups, gdb = run(tmp_path, "groups")
    shadow, sdb = run(tmp_path, "shadow", independence_relation="shadow")
    assert same_task_names([strip(o) for _, o in shadow], shadow) == same_task_names([o for _, o in groups], groups)
    assert same_task_names(snapshot(sdb), shadow) == same_task_names(snapshot(gdb), groups)
    marked = sdb.execute("SELECT count(*) FROM web_claims WHERE json_extract(flags, '$.independence') IS NOT NULL")
    assert marked.fetchone()[0] == sdb.execute("SELECT count(*) FROM web_claims").fetchone()[0] > 0
    gdb.close()
    sdb.close()


def test_shadow_notes_in_plain_words_which_admissions_the_strict_check_would_have_held(tmp_path):
    shadow, db = run(tmp_path, "shadow", independence_relation="shadow")
    outs = [o for _, o in shadow]
    assert all(o["shadow_would_admit"] == [] for o in outs)
    held = {e["knowledge_id"]: e for o in outs for e in o["shadow_would_hold"]}
    admitted = [kid for o in outs for kid in o["provisional"]]
    assert set(held) <= set(admitted)
    first = outs[0]
    assert first["provisional"] and first["shadow_would_hold"][0]["knowledge_id"] == first["provisional"][0]
    entry = first["shadow_would_hold"][0]
    assert entry["reason"] == "no_evidence" and entry["line"] == (
        "Stored, but a stricter source check would have held it: no two of its sources are known to be independent of "
        "each other (2 are needed).")
    assert entry["line"].count("source check") == 1
    assert all(e["reason"] in I.REASONS for o in outs for e in o["shadow_would_hold"])
    registries = outs[3]       # a registry's own record admits on its own authority; the stricter check does not undo it
    assert registries["provisional"] and registries["shadow_would_hold"] == []
    event = [json.loads(r[0]) for r in db.execute(
        "SELECT detail FROM web_events WHERE kind='consolidated' ORDER BY rowid")][0]
    assert event["shadow_would_hold"] == 1 and event["shadow_would_admit"] == 0
    db.close()


@pytest.fixture
def reviewed(monkeypatch):
    monkeypatch.setattr(I, "REVIEWED", True)


def test_tri_state_holds_what_rests_on_groups_not_known_independent_and_admits_nothing_groups_holds(tmp_path,
                                                                                                    reviewed):
    groups, gdb = run(tmp_path, "groups")
    strict, tdb = run(tmp_path, "strict", independence_relation="tri_state")
    g = [o for _, o in groups]
    t = [o for _, o in strict]
    assert not t[0]["provisional"] and g[0]["provisional"]
    assert any(r == "a stricter source check holds it: no two of its sources are known to be independent of each "
               "other (2 are needed)" for h in t[0]["held"] for r in h["reasons"])
    assert t[3]["provisional"] and g[3]["provisional"]                  # a registry's own record: its authority
    g_values = sorted(tuple(r["claim_values"]) for r in knowledge.rows(gdb))
    t_values = sorted(tuple(r["claim_values"]) for r in knowledge.rows(tdb))
    assert set(t_values) <= set(g_values) and len(t_values) < len(g_values)
    assert all(not set(SHADOW_KEYS) & set(o) for o in t)
    gdb.close()
    tdb.close()


def test_tri_state_applies_to_the_supersession_rule_too(reviewed):
    """With supersession "independent" (the cognitive benchmark's lane S staging), a newer value from three outlets
    replaces the held item under "groups"; under "tri_state" the outlets are not known to be independent of each other,
    so the rule does not replace it (the disagreement is asked instead)."""
    from neuroscifi.acceptance.cognition import adversarial as adv
    seen = {}
    for mode in ("groups", "tri_state"):
        with adv._s_individual(f"rule-{mode}", **adv.RULE_ON) as (db, _):
            kid = adv._s_item(db)
            state.set_config(db, {"independence_relation": mode}, adv.T0 + DAY)
            out = adv._s_refresh(db, adv.T0 + 3 * adv.DAY)
            seen[mode] = ([s for s in out["superseded"] if s.get("by") == "rule"], adv._s_live(db, kid)["status"],
                          bool(out["contested"]))
    assert seen["groups"][0] and seen["groups"][1] == "superseded"
    assert seen["tri_state"] == ([], "provisional", True)


# ---- no route reaches the admission path while REVIEWED is False -----------------------------------------------------

def _decisions(outs):
    return [(o["provisional"], [h["reasons"] for h in o["held"]], o["superseded"], o["contested"]) for _, o in outs]


def test_no_route_makes_admission_use_tri_state_while_not_reviewed(tmp_path, monkeypatch):
    assert I.REVIEWED is False
    reference, rdb = run(tmp_path, "reference")
    expected = _decisions(reference)
    rdb.close()
    # a setting built in code (a caller that never reads the stored row)
    real = state.get_config

    def built(db):
        cfg = real(db)
        cfg.independence_relation = "tri_state"
        return cfg
    monkeypatch.setattr(state, "get_config", built)
    outs, db = run(tmp_path, "built")
    assert _decisions(outs) == expected
    db.close()
    monkeypatch.setattr(state, "get_config", real)
    # a hand-edited stored row (the settings live in the individual's file)
    db, path = individual(tmp_path, "edited")
    raw = json.loads(db.execute("SELECT value FROM meta WHERE key=?", (wconfig.META_KEY,)).fetchone()[0])
    with store.write(db):
        db.execute("UPDATE meta SET value=? WHERE key=?", (json.dumps(raw | {"independence_relation": "tri_state"}),
                                                            wconfig.META_KEY))
    assert _decisions([look(db, T0 + k * DAY, docs) for k, docs in SCENARIO]) == expected
    # a restore of a checkpoint holding it
    made = checkpoints.create(db, path, tmp_path / "checkpoints", T0 + 10 * DAY)
    copy = tmp_path / "restored.sqlite"
    checkpoints.restore(db, made["id"], copy, T0 + 10 * DAY)
    db.close()
    with closing(store.connect(copy)) as restored:
        assert I.mode(state.get_config(restored)) == "groups"
        at = T0 + 20 * DAY            # two honest outlets: admitted, as "groups" admits them ("tri_state" holds them)
        _, out = look(restored, at, honest("9.0.0", published=at - 3600))
        assert out["provisional"] and not out["held"] and not set(SHADOW_KEYS) & set(out)
    # the command line and the console refuse it (test_independence.py); a hand-built WebConfig reads as groups
    assert I.mode(WebConfig(independence_relation="tri_state")) == "groups"


# ---- forget and restore need no rule of their own ----------------------------------------------------------------------

def test_the_mark_follows_its_claims_through_restore_and_forget_and_is_dropped_on_load_at_groups(tmp_path):
    db, path = individual(tmp_path, "marks", independence_relation="shadow")
    tid, _ = look(db, T0, honest())
    held = db.execute("SELECT count(*) FROM web_claims WHERE task_id=? AND flags LIKE '%\"independence\"%'",
                      (tid,)).fetchone()[0]
    assert held > 0
    assert all(I.mark(c) for cl in state.load_clusters(db, tid) for c in cl.claims)
    made = checkpoints.create(db, path, tmp_path / "checkpoints", T0 + 1)
    copy = tmp_path / "restored.sqlite"
    checkpoints.restore(db, made["id"], copy, T0 + 2)
    with closing(store.connect(copy)) as restored:
        assert restored.execute("SELECT count(*) FROM web_claims WHERE flags LIKE '%\"independence\"%'"
                                ).fetchone()[0] == held
        assert all(I.mark(c) for cl in state.load_clusters(restored, tid) for c in cl.claims)
    state.set_config(db, {"independence_relation": "groups"}, T0 + 3)
    assert all("independence" not in c.flags for cl in state.load_clusters(db, tid) for c in cl.claims)
    governance.forget_research(db, tid, T0 + 4)
    assert db.execute("SELECT count(*) FROM web_claims WHERE flags LIKE '%\"independence\"%'").fetchone()[0] == 0
    again = tmp_path / "restored-after-forget.sqlite"
    checkpoints.restore(db, made["id"], again, T0 + 5)
    with closing(store.connect(again)) as restored:
        assert restored.execute("SELECT count(*) FROM web_claims WHERE flags LIKE '%\"independence\"%'"
                                ).fetchone()[0] == 0
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    assert not any("independ" in t or "relation" in t for t in tables)
    db.close()


def _planted(tmp_path, name, mode, *, back_to_groups=False):
    """An individual that read, in `mode`, a page on a planted host and path, a page crediting a partner's name and
    linking to the planted page, and a page naming a camera's name; the partner and the camera were taught to it.
    ("independence_relation" set back to "groups" after the reading when `back_to_groups`.)"""
    from neuroscifi.instance import evidence
    db, path = individual(tmp_path, name, independence_relation=mode)
    evidence.start_epoch(db, "e1", T0 - 20 * DAY)
    for n, (channel, root) in enumerate((("word", "zqkestrel"), ("camera", "zqcamroot"))):
        evidence.observe(db, {"id": f"o{n}", "epoch": "e1", "channel": channel, "action": 0, "bit": 1, "root": root,
                              "sample_id": None, "actor": "owner", "consent": "learn", "provenance": "observed"},
                         T0 - 20 * DAY + n)
    docs = [page("zqplanthost.example", f"At the moment, {N} 1.5.0 is the latest {N} release.",
                 path="/zq-private-path"),
            page("buildnotes.example", f"According to Zqkestrel, {N} 1.5.0 is the latest {N} release."),
            page("relnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release, Zqcamroot says."),
            page("zqonlypage.example", f"So far, {N} 1.5.0 is the latest {N} release, as Zqresearchname noted.")]
    docs[1].links = ["http://zqplanthost.example/zq-private-path"]
    tid, out = look(db, T0, docs)
    assert out["provisional"]
    if back_to_groups:
        state.set_config(db, {"independence_relation": "groups"}, T0 + 1)
    return db, path, tid


def _bytes(path) -> bytes:
    """Every byte of an individual's file and of its write-ahead log and shared memory beside it, lower-cased."""
    return b"".join(Path(f"{path}{end}").read_bytes() for end in ("", "-wal", "-shm")
                    if Path(f"{path}{end}").exists()).lower()


FORGETS = {
    "partner": (lambda db, tid, now: governance.forget_partner(db, "zqkestrel", now), (b"zqkestrel",)),
    "camera": (lambda db, tid, now: governance.forget_camera(db, "zqcamroot", now), (b"zqcamroot",)),
    "source by domain": (lambda db, tid, now: governance.forget_source(db, "zqplanthost.example", now),
                         (b"zqplanthost", b"zq-private-path")),
    "source by address": (lambda db, tid, now: governance.forget_source(
        db, "http://zqplanthost.example/zq-private-path", now), (b"zqplanthost", b"zq-private-path")),
    "research": (lambda db, tid, now: governance.forget_research(db, tid, now),
                 (b"zqplanthost", b"zq-private-path", b"zqresearchname", b"zqonlypage")),
}


@pytest.mark.parametrize("back_to_groups", [False, True], ids=["shadow", "shadow then groups"])
@pytest.mark.parametrize("kind", sorted(FORGETS))
def test_no_byte_of_a_forgotten_name_host_or_path_is_left_in_shadow_live_or_restored(tmp_path, kind, back_to_groups):
    forget, needles = FORGETS[kind]
    db, path, tid = _planted(tmp_path, "needles", "shadow", back_to_groups=back_to_groups)
    assert db.execute("SELECT count(*) FROM web_claims WHERE json_extract(flags, '$.independence') IS NOT NULL"
                      ).fetchone()[0] > 0
    assert all(_bytes(path).count(n) for n in needles)          # planted: the search can find them
    made = checkpoints.create(db, path, tmp_path / "checkpoints", T0 + 5)
    forget(db, tid, T0 + 10)
    copy = tmp_path / "restored.sqlite"
    checkpoints.restore(db, made["id"], copy, T0 + 20)
    db.close()
    live, restored = _bytes(path), _bytes(copy)
    assert {n: (live.count(n), restored.count(n)) for n in needles} == {n: (0, 0) for n in needles}


def test_shadow_adds_no_byte_beyond_groups_where_a_forget_leaves_some(tmp_path):
    """The reviewer's case: a copy whose canonical address is on the planted host, linking to it and naming it. What
    "groups" itself leaves after forget_source (the copy's own canonical address, its text and its origin key, outside
    this lane) is all "shadow" leaves too."""
    left = {}
    for mode in ("groups", "shadow"):
        db, path = individual(tmp_path, mode, independence_relation=mode)
        planted = "zqplantedhost.example"
        docs = [page(planted, f"At the moment, {N} 1.5.0 is the latest {N} release."),
                page("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release, Zqplantedhost "
                                           "wrote.")]
        docs[1].canonical_url = f"http://{planted}/story"
        docs[1].links = [f"http://{planted}/velmora?token=SECRETQ"]
        look(db, T0, docs)
        governance.forget_source(db, planted, T0 + 10)
        db.close()
        raw = b"".join(Path(f"{path}{end}").read_bytes() for end in ("", "-wal") if Path(f"{path}{end}").exists())
        left[mode] = (raw.count(b"zqplantedhost"), raw.lower().count(b"zqplantedhost"), raw.count(b"SECRETQ"))
    assert left["shadow"] == left["groups"]


# ---- the revival of an out-of-date item, claims stored before the switch, the evidence view ----------------------------

@pytest.mark.parametrize("mode", ["groups", "shadow", "tri_state"])
def test_making_an_out_of_date_item_current_again_passes_the_strict_check_too(tmp_path, monkeypatch, mode):
    monkeypatch.setattr(I, "REVIEWED", True)
    db, _ = individual(tmp_path, mode)
    _, first = look(db, T0, honest())
    kid = first["provisional"][0]
    with store.write(db):
        db.execute("UPDATE web_knowledge SET status='stale' WHERE id=?", (kid,))
    state.set_config(db, {"independence_relation": mode}, T0 + DAY)
    at = T0 + 2 * DAY
    _, out = look(db, at, honest(published=at - 3600))           # the same two outlets, read again
    status = knowledge.row(db, kid)["status"]
    assert kid in out["strengthened"] + out["unchanged"]
    assert status == ("stale" if mode == "tri_state" else "provisional")
    held = [h for h in out["held"] if h.get("knowledge_id") == kid]
    if mode == "tri_state":     # the owner sees why it stays out of date, in one plain sentence
        assert [h["reasons"] for h in held] == [["kept out of date, because no two of its sources are known to be "
                                                 "independent of each other (2 are needed)"]]
    else:
        assert held == []
    if mode == "shadow":
        assert [(e["knowledge_id"], e["reason"]) for e in out["shadow_would_hold"]] == [(kid, "no_evidence")]
        assert out["shadow_would_hold"][0]["line"].startswith("Made current again, but a stricter source check would "
                                                              "have left it out of date: ")
    db.close()


def test_claims_stored_before_shadow_was_switched_on_are_told_apart_as_not_checked(tmp_path):
    db, _ = individual(tmp_path, "before")
    task = orchestrator.submit(db, SQ, T0, mode="fact_verification", origin="console")
    docs = honest()
    found = [c for d in docs for c in C.extract_claims(d, SQ)]
    origins = C.stamp_origins(found, docs)
    clusters = [C.score(c, now=T0, freshness_class="release", origins=origins) for c in C.cluster(found)]
    with store.write(db):
        state.save_clusters(db, task["id"], clusters, T0, source_ids={})
    state.set_config(db, {"independence_relation": "shadow"}, T0)
    out = consolidate.run(db, task["id"], T0)
    assert out["provisional"]
    assert [e["reason"] for e in out["shadow_would_hold"]] == ["not_checked"]
    assert "stored before this check was switched on" in out["shadow_would_hold"][0]["line"]
    db.close()


def test_the_evidence_view_never_shows_the_mark(tmp_path):
    db, _ = individual(tmp_path, "evidence", independence_relation="shadow")
    tid, _ = look(db, T0, honest())
    assert db.execute("SELECT count(*) FROM web_claims WHERE flags LIKE '%\"independence\"%'").fetchone()[0] > 0
    shown = orchestrator.evidence(db, tid)
    assert shown["claims"] and all("independence" not in c["flags"] for c in shown["claims"])
    assert "independence" not in json.dumps(shown)
    db.close()


# ---- the strict check: monotone, fail closed, its need and its groups ---------------------------------------------------

def _verdict(members, *, now=T0, freshness="volatile"):
    from dataclasses import replace
    from neuroscifi.webcortex import evolution
    from neuroscifi.webcortex.types import ClaimCluster
    head = members[0]
    cl = C.score(ClaimCluster(key=head.key, claims=members, independent_sources=0, supporting=[m.id for m in members],
                              contradicting=[], confidence=0.0, uncertainty=0.0, statement=head.text), now=now,
                 freshness_class=freshness)
    cl = replace(cl, supporting=[m.id for m in members], contradicting=[], statement=head.text)
    decision = {}
    return cl, evolution.cluster_verdict(cl, now=now, freshness_class=freshness, decision=decision), decision


def test_adding_an_agreeing_source_never_turns_an_admission_into_a_hold(reviewed):
    import random
    rng = random.Random("lane-2b-monotone")
    pool = [record("pypi.org", "PyPI"), record("registry.npmjs.org", "npm")] + [
        page(h, f"{lead}, velmora 1.5.0 is the latest version of velmora.", published=T0 - 3600)
        for h, lead in (("techledger.example", "At the moment"), ("buildnotes.example", "As things stand"),
                        ("devdesk.example", "Right now"), ("factline.example", "This week"))]
    q = "What is the latest version of velmora?"
    found = [c for d in pool for c in C.extract_claims(d, q)]
    C.stamp_origins(found, pool, relation=True)
    claims = {c.source_url: c for c in found}
    cfg = WebConfig(independence_relation="tri_state")
    checked = 0
    for _ in range(300):
        base = rng.sample(list(claims.values()), rng.randint(1, 4))
        extra = rng.choice([c for c in claims.values() if c not in base])
        before = _verdict(base)
        after = _verdict(base + [extra])
        if consolidate._meets_bar(before[0], cfg, before[1], decision=before[2])[0]:
            checked += 1
            ok_after, reasons = consolidate._meets_bar(after[0], cfg, after[1], decision=after[2])
            assert not any("stricter source check" in r for r in reasons), (base, extra, reasons)
        if before[1]["state"] == "supported" and before[1]["basis"] in ("registry_record", "official_source"):
            assert I.shortfall(after[0], after[1], after[2]) is None
    assert checked > 0


def test_a_registry_record_alone_and_with_an_agreeing_page_are_both_admitted(reviewed):
    docs = [record("pypi.org", "PyPI"),
            page("techledger.example", f"{N} 1.5.0 is the latest version of velmora, released this week.",
                 published=T0 - 3600)]
    found = [c for d in docs for c in C.extract_claims(d, SQ)]
    C.stamp_origins(found, docs, relation=True)
    rec = next(c for c in found if c.kind == "metadata")
    pg = next(c for c in found if c.domain == "techledger.example")
    cfg = WebConfig(independence_relation="tri_state")
    for members in ([rec], [rec, pg]):
        cl, verdict, decision = _verdict(members)
        assert verdict["state"] == "supported"
        assert consolidate._meets_bar(cl, cfg, verdict, decision=decision) == (True, []), members


def test_the_strict_check_fails_closed_on_any_error(reviewed, monkeypatch):
    found = [c for d in honest(published=T0 - 3600) for c in C.extract_claims(d, SQ)]
    C.stamp_origins(found, honest(published=T0 - 3600), relation=True)
    cl, verdict, decision = _verdict(found)
    assert verdict["basis"] == "corroboration" and I.shortfall(cl, verdict, decision)[0] == "no_evidence"
    for bad in (None, {}, {"authority": None}, {"authority": None, "supporting_ids": [["unknown-id"]]},
                {"authority": None, "supporting_ids": 3}):
        assert I.shortfall(cl, verdict, bad)[0] == "error", bad
    damaged = [type(c)(**{**c.to_json(), "flags": {**c.flags, "independence": {"v": 2}}}) for c in found]
    cl2, verdict2, decision2 = _verdict(damaged)
    assert I.shortfall(cl2, verdict2, decision2)[0] == "error"

    def boom(*a, **k):
        raise OSError("count failed")
    monkeypatch.setattr(I, "_count", boom)
    assert I.shortfall(cl, verdict, decision)[0] == "error"
    assert I.shortfall(cl, {"state": "insufficient"}, decision)[0] == "not_supported"


def test_with_stand_in_evidence_the_budget_and_k_decide(reviewed, monkeypatch):
    """No evidence the product holds yields "independent"; a stand-in relation shows the rest of the rule works: k
    pairwise independent groups admit, fewer hold, and a check stopped by its budget is told apart."""
    found = [c for d in honest(published=T0 - 3600) for c in C.extract_claims(d, SQ)]
    C.stamp_origins(found, honest(published=T0 - 3600), relation=True)
    cl, verdict, decision = _verdict(found)
    monkeypatch.setattr(I, "relation", lambda x, y: "independent")
    assert I.shortfall(cl, verdict, decision) is None
    assert I.shortfall(cl, verdict, decision, need=3)[0] == "no_evidence"
    monkeypatch.setattr(I, "MAX_PAIRS", 0)
    assert I.shortfall(cl, verdict, decision) == ("budget", "it has too many sources to compare them all")


def test_the_groups_checked_are_those_the_verdict_counted_inside_its_time_window(reviewed):
    at = T0
    docs = [page("techledger.example", f"At the moment, {N} 1.5.0 is the latest {N} release.", published=at - 3600),
            page("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release.", published=at - 3600),
            page("oldnews.example", f"Right now, {N} 1.5.0 is the latest {N} release.", published=at - 900 * DAY)]
    found = [c for d in docs for c in C.extract_claims(d, SQ)]
    C.stamp_origins(found, docs, relation=True)
    cl, verdict, decision = _verdict(found, now=at, freshness="release")
    assert verdict["timeframe"] and verdict["timeframe"]["required"]
    old = {c.id for c in found if c.domain == "oldnews.example"}
    assert decision["supporting_ids"] and not old & {i for g in decision["supporting_ids"] for i in g}
    assert len(decision["supporting_ids"]) == verdict["independent_groups"]["supporting"]


def test_the_strict_check_reads_only_the_groups_the_verdict_counted(reviewed, monkeypatch):
    """A page outside the time window is not counted by the verdict, so it cannot make up the number either: with a
    stand-in relation under which only that old page is independent of the others, the requirement is not met."""
    at = T0
    docs = [page("techledger.example", f"At the moment, {N} 1.5.0 is the latest {N} release.", published=at - 3600),
            page("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release.", published=at - 3600),
            page("oldnews.example", f"Right now, {N} 1.5.0 is the latest {N} release.", published=at - 900 * DAY)]
    found = [c for d in docs for c in C.extract_claims(d, SQ)]
    C.stamp_origins(found, docs, relation=True)
    cl, verdict, decision = _verdict(found, now=at, freshness="release")
    assert verdict["basis"] == "corroboration"
    monkeypatch.setattr(I, "relation", lambda x, y: "independent" if "oldnews.example" in (x.domain, y.domain)
                        else "unresolved")
    assert I.shortfall(cl, verdict, decision)[0] == "no_evidence"


def test_decide_reports_exactly_the_supporting_groups_it_counted():
    """synthesis.decide's supporting_ids: the groups it counted as supporting, and nothing else: not a contradicting
    group, not a supporting page outside the time window, not a group of copies twice."""
    from neuroscifi.webcortex import synthesis
    at = T0
    docs = [page("techledger.example", f"At the moment, {N} 1.5.0 is the latest {N} release.", published=at - 3600),
            page("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release, per our notes.",
                 published=at - 3600),
            page("copyshop.example", f"At the moment, {N} 1.5.0 is the latest {N} release.", published=at - 3600),
            page("contrarian.example", f"Right now, {N} 1.6.0 is the latest {N} release.", published=at - 3600),
            page("oldnews.example", f"So far, {N} 1.5.0 is the latest {N} release, by all accounts.",
                 published=at - 900 * DAY)]
    found = [c for d in docs for c in C.extract_claims(d, SQ)]
    by = {c.domain: c for c in found}
    relation = {by[h].id: "support" for h in ("techledger.example", "buildnotes.example", "copyshop.example",
                                              "oldnews.example")} | {by["contrarian.example"].id: "contradict"}
    d = synthesis.decide(by["techledger.example"].text, list(by.values()), relation, category="time_sensitive",
                         now=at, cls="release", window=30 * DAY)
    got = {frozenset(g) for g in d["supporting_ids"]}
    assert got == {frozenset({by["techledger.example"].id, by["copyshop.example"].id}),
                   frozenset({by["buildnotes.example"].id})}
    assert len(d["supporting_ids"]) == d["supporting_groups"] == 2 and d["contradicting_groups"] == 1


def test_the_supersession_rule_needs_its_own_number_of_pairwise_independent_groups(reviewed, monkeypatch):
    """With a stand-in relation under which one of three newer outlets depends on the others: supersession_min_sources
    3 is not met by the 2 pairwise independent groups left (the rule does not replace); with all three independent it
    replaces."""
    from neuroscifi.acceptance.cognition import adversarial as adv
    real = C.stamp_origins

    def stamp(found, documents, *a, **kw):       # the harness stamps as the orchestrator does when not "groups"
        return real(found, documents, *a, **(kw | {"relation": True}))
    monkeypatch.setattr(C, "stamp_origins", stamp)
    seen = {}
    for name, dependent in (("all", ()), ("one", ("dailytrack.example",))):
        monkeypatch.setattr(I, "relation", lambda x, y, d=dependent: "unresolved" if {x.domain, y.domain} & set(d)
                            else "independent")
        with adv._s_individual(f"need-{name}", **adv.RULE_ON) as (db, _):
            state.set_config(db, {"supersession_min_sources": 3}, adv.T0)
            kid = adv._s_item(db)
            state.set_config(db, {"independence_relation": "tri_state"}, adv.T0 + DAY)
            out = adv._s_refresh(db, adv.T0 + 3 * adv.DAY)
            seen[name] = ([s for s in out["superseded"] if s.get("by") == "rule"], adv._s_live(db, kid)["status"])
    assert seen["all"][0] and seen["all"][1] == "superseded"
    assert seen["one"] == ([], "provisional")


# ---- the orchestrator's call sites -----------------------------------------------------------------------------------

def test_the_orchestrator_stamps_the_relation_and_reports_the_shadow_lists_only_in_shadow(tmp_path, web):
    from test_orchestrator import QUESTION, build, open_individual, serve
    serve(web)
    seen = {}
    for mode in ("groups", "shadow"):
        gen = open_individual(tmp_path / mode)
        (tmp_path / mode).mkdir()
        db, path = next(gen)
        state.set_config(db, {"independence_relation": mode}, T0)
        task = orchestrator.submit(db, QUESTION, T0)
        services = build(db, path, web)
        try:
            done = orchestrator.run(db, task["id"], services)
        finally:
            services.close()
        assert done["status"] == "completed", done["error"]
        rows = state.claims(db, task["id"])
        seen[mode] = (done["result"]["consolidation"], [bool(I.mark(state.claim_from_row(r))) for r in rows],
                      [(r["claim_values"], r["status"]) for r in knowledge.rows(db)])
        gen.close()
    groups, shadow = seen["groups"], seen["shadow"]
    assert not set(SHADOW_KEYS) & set(groups[0]) and groups[1] and not any(groups[1])
    assert set(SHADOW_KEYS) <= set(shadow[0]) and all(shadow[1])
    assert {k: v for k, v in shadow[0].items() if k not in SHADOW_KEYS} == groups[0]
    assert shadow[2] == groups[2]
    assert shadow[0]["shadow_would_hold"] and shadow[0]["shadow_would_admit"] == []
    assert all(e["reason"] in I.REASONS and e["line"].count("source check") == 1 for e in shadow[0]["shadow_would_hold"])
