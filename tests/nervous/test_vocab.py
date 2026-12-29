"""nervous/vocab.py (NERVOUS SPEC section 3): the closed vocabularies are what the SPEC writes, words with no
duplicates, their orders and cross-references hold, the transition tables use only declared states, the id prefixes
are unique and disjoint from every other record's, and neither the module nor the package imports anything of
neuroscifi."""
import ast
from pathlib import Path
import re
import subprocess
import sys

from neuroscifi.instance import schema
from neuroscifi.nervous import vocab

PACKAGE = Path(vocab.__file__).parent
WORD = re.compile(r"[a-z][a-z0-9_.\-]*")

TUPLES = ("VERBS", "LEVELS", "ENVIRONMENT_KINDS", "RISK_CLASSES", "HOW", "OP_KINDS", "EPISODE_OUTCOMES",
          "EPISODE_ORIGINS", "STEP_DECISIONS", "STEP_RESULTS", "VERDICTS", "CHANNELS", "RECOVERY_RUNGS",
          "GIVE_UP_REASONS", "LOOP_PHASES", "REFUSALS", "SKILL_STATES", "SKILL_TERMINAL", "SKILL_REASONS",
          "TRIAL_KINDS", "PROMOTION_POLICIES", "COMMAND_FAMILIES", "GRANT_ORIGINS", "GRANT_WRITERS",
          "GRANT_REVOKERS", "GRANT_BUDGET_KEYS", "DEVICE_CAPABILITIES", "DEVICE_ROLES", "DEVICE_STATES",
          "REQUEST_KINDS", "REQUEST_STATES", "REF_OWNERS", "REF_KINDS", "REGULATED_FIELDS", "GUARD_METRICS")
DICTS = ("VERB_RISK_FLOOR", "OPERATIONS", "OP_BASE_RISK", "TASK_STATUS_OF", "SCOPE_KINDS", "ID_PREFIXES",
         "RISK_WORDS")
DICTS += ("COMMAND_FAMILY_MEMBERS",)                                     # N2: section 9.3's families
TRANSITIONS = ("SKILL_TRANSITIONS", "DEVICE_TRANSITIONS", "REQUEST_TRANSITIONS")
TUPLES += ("CEILING_REASONS",)                                           # N6: ruling R-8
TUPLES += ("POLICY_STATES", "POLICY_BY", "SKILL_PARAM_TYPES")             # N9: SPEC 4.4, 11.2
TRANSITIONS += ("POLICY_TRANSITIONS",)                                     # N9: SPEC 4.4
TUPLES += ("MESH_REFUSALS", "EMBODY_REFUSALS")                             # N13: SPEC 15.3
TUPLES += ("CONSOLIDATE_PARTS", "CONSOLIDATE_SKIPS", "REGULATION_WORDS", "REGULATION_HOLDS", "SENTINELS")  # N10
TUPLES += ("EVIDENCE",)                                                    # N17: ruling R-12
TUPLES += ("LABEL_STOP_WORDS",)                                            # S2: ruling R-14
TUPLES += ("EXPLORE_GAPS", "EXPLORE_SKIPS")                                # N19: SPEC 14.1
TUPLES += ("DERIVED_TRANSFORMS", "DERIVED_TAKES_WORD")                     # N18: derived values
TUPLES += ("RELATIONS", "NOT_CHECKED")                                     # N20: ruling R-18
TUPLES += ("DERIVED_CONTENT",)                                             # N22: ruling R-19
DICTS += ("DERIVED_CONTENT_ARGS",)                                         # N22: ruling R-19
DICTS += ("KIND_WORDS",)                                                   # CONTINUAL L21
TUPLES += ("QUOTE_LEAD_INS",)                                              # S2b: ruling R-14 (routing)
TUPLES += ("REVIEW_TRIGGERS", "REVIEW_DECISIONS")                         # schema 42: a skill's review
# lane N1's lists of AMENDMENTS A1-A4 and A8 (below `# --- N1 ---`; checked in tests/nervous/test_vocab_n1.py)
N1_LISTS = ("VERB_HOWS", "VERB_RISK_CEILING", "NAVIGATE_CUES", "CHANGE_CUES", "COMMUNICATE_CUES", "REMOVE_CUES",
            "PERMANENCE_CUES", "VALUE_SOURCES", "KEY_MODIFIERS", "KEYS", "TARGET_KINDS")
N1_LISTS += ("CLAUSE_BREAKS", "CLAUSE_WORDS", "LEAD_INS", "LEAD_ADVERBS")   # S1: ruling R-10 (test_vocab_n1.py)
# lane N5b's lists (below `# --- N5b ---`; checked in tests/nervous/test_n5b_seams.py): reason words no episode stores,
# and the closed phone commands of ruling X3
N5B_LISTS = ("OTHER_REASONS", "PHONE_COMMANDS", "PHONE_INTENT_ACTIONS", "PHONE_SETTINGS_NAMESPACES",
             "PHONE_MAX_BINDINGS", "PHONE_SLOTS")
# lane S2a's list of folders (below `# --- S2 ---`; paths, not words: checked in test_the_words_are_the_specs)
S2_LISTS = ("PROTECTED_HOME_DIRS", "MAC_PROTECTED_HOME_DIRS")   # Day 1 package 5 (T-2): the macOS folders too


def _public():
    return {n for n in vars(vocab) if n.isupper() and not n.startswith("_")}


def test_every_public_name_is_a_declared_tuple_dict_or_transition_table():
    assert _public() == set(TUPLES) | set(DICTS) | set(TRANSITIONS) | set(N1_LISTS) | set(N5B_LISTS) | set(S2_LISTS)


def test_every_vocabulary_is_a_tuple_of_lowercase_words_with_no_duplicates():
    for name in TUPLES:
        words = getattr(vocab, name)
        assert isinstance(words, tuple) and words, name
        assert all(isinstance(w, str) and WORD.fullmatch(w) for w in words), name
        assert len(set(words)) == len(words), name


def test_every_dict_has_lowercase_word_keys_and_word_or_word_tuple_values():
    for name in DICTS:
        table = getattr(vocab, name)
        assert isinstance(table, dict) and table, name
        assert all(isinstance(k, str) and WORD.fullmatch(k) for k in table), name
        if name == "RISK_WORDS":
            continue                                         # sentences shown to the owner, checked below
        for value in table.values():
            words = value if isinstance(value, tuple) else (value,)
            assert words and all(isinstance(w, str) and WORD.fullmatch(w) for w in words), (name, value)
            assert len(set(words)) == len(words), (name, value)


def test_the_words_are_the_specs():
    assert vocab.VERBS == ("discover", "navigate", "select", "create", "edit", "organize", "transform",
                           "communicate", "verify")
    assert vocab.LEVELS == ("api", "cli", "structure", "vision", "input")
    assert vocab.ENVIRONMENT_KINDS == ("web", "terminal", "files", "service", "desktop", "mobile")
    assert vocab.EPISODE_OUTCOMES == ("verified", "unverified", "failed", "refused", "cancelled", "exhausted")
    assert vocab.CHANNELS == ("independent", "same_channel", "none")
    assert vocab.VERDICTS == ("pass", "fail", "unknown")
    assert vocab.REFUSALS[:4] == ("halted", "settings_unreadable", "cancelled", "no_grant")
    assert vocab.REFUSALS[-2:] == ("secret_unknown", "secret_not_granted") and len(vocab.REFUSALS) == 22  # A8
    assert vocab.GRANT_ORIGINS == ("console", "cli", "voice", "pocket", "pocket-voice", "owner")
    assert "mcp" not in vocab.GRANT_ORIGINS and "autonomous" not in vocab.GRANT_ORIGINS
    assert vocab.REGULATED_FIELDS == ("exploration_share", "skill_k", "promotion_floor", "replay_weights",
                                      "retention_half_life_days", "night_operations")
    assert not set(vocab.MESH_REFUSALS) & set(vocab.EMBODY_REFUSALS)       # N13: a word names one side's refusal
    # S2 (R-14): the review's labels and the ruling's examples are refused; a word that names a device is not
    assert {"my", "the", "and", "report", "file", "files", "notes", "home", "phone"} <= set(vocab.LABEL_STOP_WORDS)
    assert not {"laptop", "tablet"} & set(vocab.LABEL_STOP_WORDS)
    assert list(vocab.LABEL_STOP_WORDS) == sorted(vocab.LABEL_STOP_WORDS)
    # S2 (R-17): the ruling's folders, each relative to the home, written plainly
    assert vocab.PROTECTED_HOME_DIRS == (".config/neuroscifi", ".local/share/neuroscifi", ".cache/neuroscifi",
                                         ".config/systemd", ".config/autostart", ".ssh", ".gnupg")
    assert all(re.fullmatch(r"\.[a-z]+(/[a-z]+)*", d) for d in vocab.PROTECTED_HOME_DIRS)
    assert vocab.MAC_PROTECTED_HOME_DIRS == ("Library/LaunchAgents", "Library/Application Support/neuroscifi")
    # S2b (R-14): what follows these words is data; "named" and "called" name a place, so they are not here
    assert "says" in vocab.QUOTE_LEAD_INS and not {"named", "called"} & set(vocab.QUOTE_LEAD_INS)
    assert vocab.OTHER_REASONS[-3:] == ("place_unclear", "target_absent", "cannot_run")   # v1 N1, then Day 1 package 5
    assert vocab.GUARD_METRICS == ("verified_step_rate", "skill_live_failure_rate", "routing_regret",
                                   "reinduction_rate", "tokens_per_verified_task")


def test_the_risk_order_and_the_level_order():
    assert vocab.RISK_CLASSES == ("observe", "reversible", "persistent", "outward", "irreversible")
    rank = {r: i for i, r in enumerate(vocab.RISK_CLASSES)}
    assert rank["observe"] < rank["reversible"] < rank["persistent"] < rank["outward"] < rank["irreversible"]
    assert tuple(vocab.OPERATIONS) == vocab.LEVELS                       # the hierarchy prior, cheapest first
    assert vocab.LEVELS.index("api") < vocab.LEVELS.index("cli") < vocab.LEVELS.index("structure") \
        < vocab.LEVELS.index("vision") < vocab.LEVELS.index("input")


def test_every_verb_has_a_risk_floor():
    assert set(vocab.VERB_RISK_FLOOR) == set(vocab.VERBS)
    assert set(vocab.VERB_RISK_FLOOR.values()) <= set(vocab.RISK_CLASSES)
    assert vocab.VERB_RISK_FLOOR["communicate"] == "outward"
    assert {v for v, r in vocab.VERB_RISK_FLOOR.items() if r == "observe"} == {"discover", "navigate", "select",
                                                                               "verify"}


def test_every_operation_has_a_base_risk():
    assert vocab.OP_KINDS == tuple(sorted({k for ks in vocab.OPERATIONS.values() for k in ks}))
    assert set(vocab.OP_BASE_RISK) == set(vocab.OP_KINDS)
    assert len(vocab.OP_BASE_RISK) == len(vocab.OP_KINDS)
    assert set(vocab.OP_BASE_RISK.values()) <= set(vocab.RISK_CLASSES)
    assert vocab.OP_BASE_RISK["http_delete"] == "irreversible"
    assert vocab.OPERATIONS["vision"] == ("locate",)


def test_the_cross_references_name_declared_words():
    assert set(vocab.TASK_STATUS_OF) == set(vocab.EPISODE_OUTCOMES)
    assert set(vocab.TASK_STATUS_OF.values()) <= {"completed", "partial", "failed", "cancelled"}
    assert set(vocab.SCOPE_KINDS) == set(vocab.ENVIRONMENT_KINDS)
    assert set(vocab.RISK_WORDS) == set(vocab.RISK_CLASSES)
    assert set(vocab.SKILL_TERMINAL) < set(vocab.SKILL_STATES)
    assert set(vocab.PROMOTION_POLICIES) <= set(vocab.SKILL_REASONS)
    levels = {c.split(".", 1)[1] for c in vocab.DEVICE_CAPABILITIES if c.startswith("level.")}
    envs = {c.split(".", 1)[1] for c in vocab.DEVICE_CAPABILITIES if c.startswith("env.")}
    assert levels == set(vocab.LEVELS) and envs == set(vocab.ENVIRONMENT_KINDS)
    assert set(vocab.LOOP_PHASES) >= {"perceive", "act", "verify"}
    assert vocab.RECOVERY_RUNGS[-1] == "give_up"


def test_the_skill_transitions_are_the_specs_table():
    expected = {
        ("proposed", "eligible", "trials_passed"),
        ("proposed", "retired", "trial_failed"), ("proposed", "retired", "regression_failed"),
        ("proposed", "retired", "owner"),
        ("eligible", "active", "owner"), ("eligible", "active", "validated"),
        ("eligible", "retired", "owner"), ("eligible", "retired", "regression_failed"),
        ("active", "rolled_back", "live_failure"), ("active", "rolled_back", "owner"),
        ("active", "superseded", "superseded_by_version"),
        ("active", "retired", "decayed"), ("active", "retired", "owner"),
        ("superseded", "active", "restored_by_rollback"),
        # out of use, back after a new validation, and what a review ends (schema 42)
        ("active", "quarantined", "dependency"), ("active", "quarantined", "review"),
        ("active", "quarantined", "restore"), ("quarantined", "active", "revalidated"),
        ("quarantined", "retired", "review"), ("quarantined", "retired", "owner"),
        ("active", "retired", "consolidated"), ("active", "retired", "obsolete"),
        ("eligible", "retired", "consolidated"),                # refused as a duplicate, and not joined as another
        ("quarantined", "retired", "source_forgotten"),
        # the forget trigger: any non-terminal state, and `rolled_back` (section 4.4: "whatever its state")
        ("proposed", "retired", "source_forgotten"), ("eligible", "retired", "source_forgotten"),
        ("active", "retired", "source_forgotten"), ("superseded", "retired", "source_forgotten"),
        ("rolled_back", "retired", "source_forgotten"),
    }
    assert set(vocab.SKILL_TRANSITIONS) == expected and len(vocab.SKILL_TRANSITIONS) == len(expected)
    assert not any(a == "retired" for a, _b, _r in vocab.SKILL_TRANSITIONS)       # retired is left by nothing
    assert all(r == "source_forgotten" for a, _b, r in vocab.SKILL_TRANSITIONS if a == "rolled_back")
    assert {r for _a, _b, r in vocab.SKILL_TRANSITIONS} | {"induced", "recovered"} == set(vocab.SKILL_REASONS)


def test_every_transition_table_uses_only_declared_states():
    tables = {"SKILL_TRANSITIONS": vocab.SKILL_STATES, "DEVICE_TRANSITIONS": vocab.DEVICE_STATES,
              "REQUEST_TRANSITIONS": vocab.REQUEST_STATES, "POLICY_TRANSITIONS": vocab.POLICY_STATES}
    for name, states in tables.items():
        moves = getattr(vocab, name)
        assert isinstance(moves, tuple) and len(set(moves)) == len(moves), name
        for move in moves:
            assert isinstance(move, tuple) and move[0] in states and move[1] in states and move[0] != move[1], move
        if name == "SKILL_TRANSITIONS":
            assert all(len(m) == 3 and m[2] in vocab.SKILL_REASONS for m in moves)
        else:
            assert all(len(m) == 2 for m in moves)
    assert set(vocab.DEVICE_TRANSITIONS) == {("pending", "enrolled"), ("pending", "revoked"), ("enrolled", "revoked")}
    assert set(vocab.REQUEST_TRANSITIONS) == {("sent", "accepted"), ("sent", "expired"), ("sent", "revoked"),
                                              ("accepted", "done"), ("accepted", "failed"), ("accepted", "expired"),
                                              ("accepted", "revoked")}
    assert set(vocab.POLICY_TRANSITIONS) == {("in_force", "kept"), ("in_force", "reverted"), ("in_force", "superseded")}


def _existing_prefixes():
    source = Path(schema.__file__).read_text(encoding="utf-8")
    found = set(re.findall(r"_id4\([^,()]+,\s*[\"']([a-z]+_)[\"']\)", source))
    assert {"lt_", "md_", "mp_", "slc_", "sla_"} <= found                 # the scan reads the schema's ids
    return found | set(schema.LEARNING_ID_PREFIXES.values()) | {"slc_", "sla_"}


def test_prefixes_are_disjoint():
    prefixes = list(vocab.ID_PREFIXES.values())
    assert len(set(prefixes)) == len(prefixes)
    assert all(re.fullmatch(r"n[a-z]_", p) for p in prefixes)
    others = _existing_prefixes()
    for p in prefixes:
        for q in others | (set(prefixes) - {p}):
            assert not q.startswith(p) and not p.startswith(q), (p, q)


def test_the_risk_words_are_plain_and_name_no_machine():
    for word in vocab.RISK_WORDS.values():
        assert word and word == word.lower() and word.strip() == word
        assert not re.search(r"spark|dgx|\{", word, re.IGNORECASE)
    assert vocab.RISK_WORDS["outward"] == "sending things out of your machine"


def _imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [n for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom))]


def test_the_package_and_vocab_import_nothing():
    assert _imports(PACKAGE / "__init__.py") == []
    assert _imports(PACKAGE / "vocab.py") == []
    import neuroscifi.nervous as package
    assert package.__all__ == []


def test_importing_vocab_loads_nothing_else_of_neuroscifi():
    code = ("import sys, neuroscifi.nervous.vocab; "
            "print(' '.join(sorted(m for m in sys.modules if m.split('.')[0] == 'neuroscifi')))")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout.split()
    assert out == ["neuroscifi", "neuroscifi.nervous", "neuroscifi.nervous.vocab"]
