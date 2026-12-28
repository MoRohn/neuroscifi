"""The forget-rule registry (instance/forget_rules.py, MCS ruling R7): every table of a new individual and of each file
beside it has exactly one rule; every rule names functions and tests that exist; the gaps are exactly the ones on
record; the committed doc is the generated one; and the kinds that claim a removal or a scrub leave nothing of a
forgotten partner, live and in a restored copy (the web side: tests/webcortex/test_forget_rules_web.py)."""
from contextlib import closing
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys

import pytest

from neuroscifi.instance import checkpoints, forget_rules, governance, store
from neuroscifi.voice import transcripts
from neuroscifi.webcortex import scheduler
from _seed import T0
from test_erasure import PARTNER, _imagine, digest, hits, teach_ambiguous_partner

ROOT = Path(__file__).resolve().parents[2]
DOC = ROOT / "docs" / "mcs" / "FORGET_RULES.md"
# Kinds whose rule states a behaviour some test must pin (the others hold nothing a forget concerns, or are the
# owner's own copies).
PINNED = set(forget_rules.KINDS) - {"unrelated", "config", "owner_copy"}


def tables(path):
    with closing(sqlite3.connect(path)) as db:
        return {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def columns(path, table):
    with closing(sqlite3.connect(path)) as db:
        return {row[1] for row in db.execute(f"PRAGMA table_info({table})")}


@pytest.fixture
def files(instance, tmp_path):
    """{database: path} of a freshly created individual (every migration applied: the Web Cortex, voice, research
    nodes, the imagined store and the artifact index all live in its schema) and of each file kept beside it, each
    created by its own module."""
    from neuroscifi.artifacts.store import Sidecar
    from neuroscifi.inference.ledger import Ledger
    from neuroscifi.pocket.server import Store
    from neuroscifi.webcortex.cache import PublicCache
    _, path = instance
    out = {"individual": path}
    for database in ("artifacts", "webcache", "pocket", "inference"):
        out[database] = tmp_path / f"individual.{database}.sqlite"
    with Sidecar(out["artifacts"]):
        pass
    PublicCache(out["webcache"]).close()
    Store(out["pocket"])
    Ledger(out["inference"])
    from neuroscifi.nervous.mesh import store as embodiment
    out["embodiment"] = tmp_path / "individual.embodiment.sqlite"         # on a device (NERVOUS W5)
    embodiment.connect(out["embodiment"]).close()
    return out


def test_every_table_of_a_new_individual_and_of_each_file_beside_it_has_exactly_one_rule(files):
    assert set(files) == set(forget_rules.RULES) == set(forget_rules.DATABASES)
    for database, path in files.items():
        held, ruled = tables(path), set(forget_rules.RULES[database])
        assert held - ruled == set(), f"{database}: tables without a forget rule"
        assert ruled - held == set(), f"{database}: rules for tables that do not exist"


def test_every_rule_is_complete_for_its_kind(files):
    for database, rules in forget_rules.RULES.items():
        for table, rule in rules.items():
            where = f"{database}.{table}"
            assert rule.kind in forget_rules.KINDS, where
            assert rule.why.strip(), where
            if rule.kind in forget_rules.REMOVING:
                assert rule.by, f"{where}: a removal names what does it"
                if database == "individual":
                    assert rule.replay, f"{where}: a restore of an older archive must do it too"
            if rule.kind in PINNED:
                assert rule.test, f"{where}: a {rule.kind} rule names the tests that pin it"
            assert bool(rule.columns) == (rule.kind == "scrub"), f"{where}: a scrub rule, and only one, names columns"
            assert set(rule.columns) <= columns(files[database], table), where


def test_every_function_a_rule_names_exists():
    for database, rules in {**forget_rules.RULES, "files": forget_rules.FILES}.items():
        for table, rule in rules.items():
            for name in rule.by + rule.replay:
                assert callable(forget_rules.resolve(name)), f"{database}.{table}: {name}"


def test_every_file_rule_is_complete_for_its_kind():
    """The files beside the individual that are not SQLite (logs, archives, exports, set-aside copies): one rule each,
    a removal names what does it, and a rule that claims a behaviour names the tests that pin it."""
    for name, rule in forget_rules.FILES.items():
        assert rule.kind in forget_rules.KINDS and rule.why.strip(), name
        if rule.kind in forget_rules.REMOVING:
            assert rule.by, f"{name}: a removal names what does it"
        if rule.kind in forget_rules.REMOVING + ("gap", "expires"):
            assert rule.test, f"{name}: a {rule.kind} rule names the tests that pin it"
    assert "<stem>.websearch/openwebsearch.log" in forget_rules.FILES


def test_every_test_a_rule_names_is_collected():
    """Collected per test folder, as the suite runs them (two folders' `from conftest import T0` cannot share one
    session)."""
    named = {t for rules in [*forget_rules.RULES.values(), forget_rules.FILES] for rule in rules.values()
             for t in rule.test}
    folders = {}
    for node in named:
        folders.setdefault(str(Path(node.partition("::")[0]).parent), set()).add(node)
    # The outer job selects this audit once. Its subprocess needs the whole list of named
    # tests, including files run by the other jobs.
    env = {k: v for k, v in os.environ.items() if k != "NSF_TEST_SLICE"}
    for folder, nodes in sorted(folders.items()):
        files = sorted({n.partition("::")[0] for n in nodes})
        out = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider", *files],
                             cwd=ROOT, env=env, capture_output=True, text=True, timeout=300)
        assert out.returncode == 0, out.stderr or out.stdout[-2000:]
        collected = {line.strip().partition("[")[0] for line in out.stdout.splitlines()}
        assert nodes <= collected, f"{folder}: not collected: {sorted(nodes - collected)}\n{out.stdout[-2000:]}"


def test_the_gaps_are_exactly_these():
    """A gap is closed or added only deliberately: by changing GAPS and this list together."""
    assert {name: gap.tables for name, gap in forget_rules.GAPS.items()} == {
        "embodiment_copies_until_next_contact": (("embodiment", "grants"), ("embodiment", "skills")),   # D-N8
        "artifact_store_corrupt_copies": (("files", "<stem>.artifacts.sqlite.corrupt-*"),),
        "artifact_export_partial_after_kill": (("files", "<export folder>/.nsf-partial-<hex>"),),
        "searxng_container_log": (("files", "the SearXNG container's log"),),
        "relabels_confirmable_by_guess": (("individual", "forgotten_roots"), ("individual", "web_forgotten"),
                                          ("individual", "deletion_log"), ("individual", "web_knowledge"),
                                          ("individual", "meta"), ("individual", "voice_segments"),
                                          ("individual", "sleep_agenda"),
                                          ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        "readable_after_forgetting_research": (("individual", "voice_segments"),),
        "names_inside_urls_and_domains": (("individual", "web_sources"), ("individual", "web_claims"),
                                          ("individual", "web_claim_links"), ("individual", "web_knowledge"),
                                          ("individual", "voice_segments"), ("individual", "web_monitors"),
                                          ("webcache", "urls"),
                                          ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        "forgotten_research_sources_in_surviving_knowledge": (("individual", "web_knowledge"),),
        # names_in_claim_subject_flags (MCS lane 1-B, 2026-11-30) closed by the governance scrub's lane; what it left:
        "names_without_word_boundaries": (("individual", "pending"), ("individual", "web_claims"),
                                          ("individual", "web_entities"), ("individual", "web_hypotheses"),
                                          ("individual", "web_knowledge"), ("individual", "web_monitors"),
                                          ("individual", "web_predictions"), ("individual", "web_sources"),
                                          ("individual", "web_tasks"),
                                          ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        # round 8 of the forgetting repair: the reviewers' recorded cases, stated, not fixed
        "names_in_lowercase_or_decomposed_text": (("individual", "pending"), ("individual", "web_claims"),
                                                  ("individual", "web_monitors"), ("individual", "web_sources"),
                                                  ("individual", "web_tasks"),
                                                  ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        "forgotten_source_addresses_in_other_pages": (("individual", "web_sources"), ("individual", "web_claims"),
                                                      ("individual", "web_claim_links"), ("individual", "web_knowledge"),
                                                      ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        "forgotten_host_named_in_statements": (("individual", "web_claims"), ("individual", "web_knowledge"),
                                               ("individual", "web_tasks"), ("individual", "web_feedback"),
                                               ("individual", "web_predictions"), ("individual", "web_claim_links"),
                                               ("files", "<stem>.checkpoints/checkpoint-*.nsfa")),
        "archives_outside_the_registry": (("files", "<stem>.checkpoints/checkpoint-*.nsfa"),),     # MCS lane 1-A
    }
    ruled = {**forget_rules.RULES, "files": forget_rules.FILES}
    named = {pair for gap in forget_rules.GAPS.values() for pair in gap.tables}
    for database, table in named:
        assert table in ruled[database], (database, table)
    whole = {(database, table) for database, rules in ruled.items()
             for table, rule in rules.items() if rule.kind == "gap"}
    assert whole <= named, "a table whose kind is 'gap' is described by a gap"
    for gap in forget_rules.GAPS.values():
        assert all(text.strip() for text in (gap.survives, gap.consequence, gap.fix, gap.size))


def _setting_of(key):
    """The SETTINGS entry that classifies a meta key (the key itself, else the family whose prefix it has)."""
    if key in forget_rules.SETTINGS:
        return forget_rules.SETTINGS[key]
    family = [f for f in forget_rules.SETTINGS if f.endswith(":") and key.startswith(f)]
    return forget_rules.SETTINGS[family[0]] if family else None


def test_every_settings_row_is_carried_or_kept_by_a_stated_rule(instance):
    """Every meta row the product writes (each written here by the function that writes it) is in SETTINGS, and what
    SETTINGS says a restore does is what checkpoints does: the rows it calls carried are exactly CARRIED_ROWS (and
    their families), the keys are the modules' own."""
    from neuroscifi import setup_cli
    from neuroscifi.foresight import config as fconfig
    from neuroscifi.inference import config as iconfig
    from neuroscifi.instance import graph_migration, learning_gate
    from neuroscifi.rest import config as rconfig
    from neuroscifi.voice import config as vconfig
    from neuroscifi.webcortex import autonomy, config as wconfig, semantic, state
    db, _ = instance
    keys = {wconfig.META_KEY, autonomy.META_KEY, state.FEEDS_KEY, state.RENDERS_KEY, semantic.META_KEY,
            setup_cli.MEMORY_SETUP_KEY, transcripts.HANDOFF_KEY, governance.CLEANUP_KEY, graph_migration.MARKER,
            governance.REPAIR_KEY, fconfig.MODE_KEY, fconfig.SALT_KEY, *learning_gate.CARRIED, learning_gate.MIGRATED,
            rconfig.META_KEY, "config", "birth", "voice", *(iconfig.meta_key(p) for p in iconfig.PROVIDERS)}
    assert all(_setting_of(key) for key in keys), sorted(k for k in keys if not _setting_of(k))
    assert state.SETTING_KIND == checkpoints.WEB_SETTING_KIND
    autonomy.enable(db, T0, by="owner:cli")
    state.set_feeds(db, ["https://feeds.example.org/news.xml"], T0)
    state.take_render(db, T0, 5)
    vconfig.update(db, {"retain_audio": True})
    vconfig.update_pref(db, "pocket:family", {"speed": 1.2})
    for provider in iconfig.PROVIDERS:
        iconfig.set_config(db, {"model": "m"}, T0, provider=provider)
    semantic.set_config(db, {"enabled": True}, T0)
    fconfig.set_mode(db, "shadow")
    learning_gate.ensure(db, T0)
    fconfig.scope_key(db, "files", "/srv/records")                                  # writes the salt
    transcripts.request_handoff(db, device="d", label="l", principal="p", session_id="s", holder_device="h", now=T0)
    with store.write(db):
        governance.schedule_cleanup(db, T0, {"urls": ["http://a.example/x"]}, tasks=True)
        governance.owe_repair(db)
        rconfig.write_row(db, rconfig.RestConfig(), T0, by="owner:cli")
    held = {key for (key,) in db.execute("SELECT key FROM meta")}
    assert {key for key in held if _setting_of(key) is None} == set()
    carried = {key for key, (how, _) in forget_rules.SETTINGS.items() if how == "carried"}
    assert {key for key in held if key in carried or (_setting_of(key) or ("",))[0] == "carried"} == \
        set(checkpoints._carried_rows(db))
    assert carried == {*checkpoints.CARRIED_ROWS, *checkpoints.CARRIED_ROW_PREFIXES, "inference:"} - \
        {"inference:embed", "inference:rerank", "inference:vision"}
    assert forget_rules.SETTINGS["config"][0] == "carried in part"
    assert {key for key, (how, _) in forget_rules.SETTINGS.items() if how == "joined"} == set(learning_gate.CARRIED)


def test_every_scrubbed_column_with_a_length_check_is_capped(instance):
    """H3: a label is longer than most names, so a scrubbed value near its column's CHECK length limit would fail the
    forget (IntegrityError, the whole forget rolled back). Every scrubbed column whose CHECK caps its length, read from
    a new individual's schema, is in governance._SCRUB_LIMITS with that cap, and no entry names another column."""
    db, _ = instance
    caps = {}
    for table, sql in db.execute("SELECT name, sql FROM sqlite_master WHERE type='table' AND sql IS NOT NULL"):
        for column, between, most in re.findall(r"length\((\w+)\)\s*(?:BETWEEN\s+\d+\s+AND\s+(\d+)|<=\s*(\d+))", sql):
            caps[(table, column)] = int(between or most)
    scrubbed = {(table, column): column in json_columns
                for table, columns, json_columns in governance._SCRUB_TABLES for column in columns}
    capped = {pair: cap for pair, cap in caps.items() if pair in scrubbed}
    assert capped and governance._SCRUB_LIMITS == capped
    assert not any(scrubbed[pair] for pair in capped), "a JSON column cut to a cap would not be JSON any more"


def test_the_committed_doc_is_the_generated_one():
    assert DOC.read_text(encoding="utf-8") == forget_rules.document(), (
        "docs/mcs/FORGET_RULES.md is out of date: python -m neuroscifi.instance.forget_rules > "
        "docs/mcs/FORGET_RULES.md")


def holding(db, *needles):
    return {table for needle in needles for table, _ in hits(db, needle)}


def test_a_forgotten_partner_is_in_no_removing_table_live_or_restored(instance, tmp_path):
    """Kinds cascade, scrub and orphan, evidence side: the partner's events, a question and a decision about them, and
    a record imagined from one of the events. After forget_partner no table of those kinds holds the name or the
    record, nor does the restore of an archive taken before the forget."""
    db, path = instance
    marker = "imagined-from-the-partner-qz5"
    teach_ambiguous_partner(db)
    _imagine(db, {"note": marker}, now=T0 + 51, derived_from=[("evidence", "bench-w0")])
    removing = {t for t, rule in forget_rules.INDIVIDUAL.items() if rule.kind in forget_rules.REMOVING}
    before = holding(db, PARTNER, marker)
    assert {forget_rules.INDIVIDUAL[t].kind for t in before} >= set(forget_rules.REMOVING)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 60)

    assert governance.forget_partner(db, PARTNER, T0 + 100)["status"] == "forgotten"
    assert holding(db, PARTNER, marker) & removing == set()

    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 200)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        assert holding(copy, PARTNER, marker) & removing == set()


def test_a_forgotten_partners_name_leaves_hypotheses_feedback_entities_predictions_monitors_and_voice(instance,
                                                                                                      tmp_path):
    """Root scrub reach (the gap root_scrub_reach, closed): the partner's name where research about them (ADR-019) or
    speech put it, in a hypothesis, a feedback key, a prediction, a monitor topic set before the name was taught, a
    voice session's context and a transcript segment (its correction too), becomes the partner's label, as in the
    other scrubbed columns; a named entity that is the partner goes with its mention and co-mention edge. Live and in
    the restore of an archive taken before the forget. Each value stays readable (a topic within its cap, a context
    JSON) and the scrub's word-boundary rule holds: an entity named by a longer word stays."""
    db, path = instance
    near_cap = "x" * 1990 + " " + PARTNER                              # 2000 characters: the topic's cap
    for topic in (f"news about {PARTNER}", near_cap):
        scheduler.monitor_add(db, topic, T0, interval=7200, authorized_by="owner")
    teach_ambiguous_partner(db)
    with store.write(db):
        hid = db.execute("INSERT INTO web_hypotheses(key,statement,origin,status,note,created_at,updated_at) "
                         "VALUES(?,?,'owner','open',?,?,?)", (f"{PARTNER} employer", f"{PARTNER} works at Acme",
                                                              f"asked about {PARTNER}", T0, T0)).lastrowid
        db.execute("INSERT INTO web_feedback(key,effect,created_at) VALUES(?,'new',?)", (f"{PARTNER} employer", T0))
        db.execute("INSERT INTO web_predictions(hypothesis_id,expectation,check_after,created_at) VALUES(?,?,?,?)",
                   (hid, f"{PARTNER} still works at Acme", T0, T0))
        entities = [db.execute("INSERT INTO web_entities(name,normalized,kind,first_seen,last_seen) "
                               "VALUES(?,?,'name',?,?)", (name, name.casefold(), T0, T0)).lastrowid
                    for name in (PARTNER, f"{PARTNER}x Labs")]
        for eid in entities:
            db.execute("INSERT INTO web_mentions(entity_id,created_at) VALUES(?,?)", (eid, T0))
        db.execute("INSERT INTO web_claim_links(src_kind,src,kind,dst_kind,dst,created_at) "
                   "VALUES('entity',?,'related_to','entity',?,?)", (str(entities[0]), str(entities[1]), T0))
    sid = transcripts.start_session(db, "owner", "console:x1", "voice_text", T0)
    transcripts.update_session(db, sid, T0, context={"last_objective": f"Where does {PARTNER} work?", "mode": "x"})
    spoken = transcripts.upsert(db, sid, "u1", speaker="user", source="asr", status="final",
                                text=f"Tell me about {PARTNER}", now=T0)
    transcripts.correct(db, spoken["id"], f"Tell me more about {PARTNER}", T0)
    archive = checkpoints.create(db, path, tmp_path / "cps", T0 + 60)
    label = "partner:#" + digest(db, PARTNER)
    # a key that changed carries the digest of the key it was (governance._key_scrubber: no two keys collide)
    key = f"{label} employer #" + digest(db, f"key:{PARTNER} employer")

    def check(held):
        assert held.execute("SELECT statement, key, note FROM web_hypotheses").fetchone() == (
            f"{label} works at Acme", key, f"asked about {label}")
        assert held.execute("SELECT key FROM web_feedback").fetchall() == [(key,)]
        assert held.execute("SELECT expectation FROM web_predictions").fetchall() == [(f"{label} still works at Acme",)]
        topics = [t for (t,) in held.execute("SELECT topic FROM web_monitors ORDER BY id")]
        assert topics[0] == f"news about {label}" and topics[1] == (near_cap.replace(PARTNER, label))[:2000]
        assert held.execute("SELECT name, normalized FROM web_entities").fetchall() == [
            (f"{PARTNER}x Labs", f"{PARTNER}x Labs".casefold())]
        assert held.execute("SELECT entity_id FROM web_mentions").fetchall() == [(entities[1],)]
        assert held.execute("SELECT count(*) FROM web_claim_links WHERE src_kind='entity'").fetchone()[0] == 0
        context = json.loads(held.execute("SELECT context FROM voice_sessions").fetchone()[0])
        assert context == {"last_objective": f"Where does {label} work?", "mode": "x"}
        assert held.execute("SELECT text, corrected_text FROM voice_segments").fetchone() == (
            f"Tell me about {label}", f"Tell me more about {label}")
        assert {t for t, _ in hits(held, PARTNER)} == {"web_entities"}        # the longer word, and nothing else
        assert {t for t, _ in hits(held, PARTNER.casefold())} == {"web_entities"}

    assert governance.forget_partner(db, PARTNER, T0 + 100)["status"] == "forgotten"
    check(db)
    checkpoints.restore(db, archive["id"], tmp_path / "restored.sqlite", T0 + 200)
    with closing(sqlite3.connect(tmp_path / "restored.sqlite")) as copy:
        check(copy)
