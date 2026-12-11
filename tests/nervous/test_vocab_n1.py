"""The closed lists lane N1 appended to nervous/vocab.py (below `# --- N1 ---`; AMENDMENTS A1-A4, A8): they are the
amendments' words, they cross-reference declared words, and the cue lists are lowercase with no repeats."""
from neuroscifi.nervous import vocab


def test_verb_hows_are_the_amendments_table():
    # N20 (ruling R-18): `verify` also allows `call`, the reading call of a service read-back, held to `observe` by A2
    assert vocab.VERB_HOWS == {
        "discover": ("read", "run"), "verify": ("read", "run", "call"),
        "navigate": ("go_to", "activate", "press_key", "read"),
        "select": ("choose", "toggle", "activate", "read"),
        "create": ("write", "make_dir", "enter_text", "choose", "toggle", "activate", "press_key", "run", "call"),
        "edit": ("write", "enter_text", "choose", "toggle", "activate", "press_key", "run", "call"),
        "organize": ("move", "remove", "make_dir", "choose", "activate", "press_key", "run", "call"),
        "transform": ("run", "write", "call", "enter_text", "activate"),
        "communicate": ("enter_text", "choose", "toggle", "activate", "press_key", "call")}
    assert set(vocab.VERB_HOWS) == set(vocab.VERBS)
    assert all(h in vocab.HOW for hows in vocab.VERB_HOWS.values() for h in hows)
    assert [v for v, hows in vocab.VERB_HOWS.items() if "remove" in hows] == ["organize"]
    assert all(len(set(hows)) == len(hows) for hows in vocab.VERB_HOWS.values())


def test_verb_risk_ceiling():
    assert set(vocab.VERB_RISK_CEILING) == set(vocab.VERBS)
    assert set(vocab.VERB_RISK_CEILING.values()) <= set(vocab.RISK_CLASSES)
    assert {v for v, r in vocab.VERB_RISK_CEILING.items() if r == "observe"} == {"discover", "verify"}
    assert {v for v, r in vocab.VERB_RISK_CEILING.items() if r == "reversible"} == {"navigate", "select"}
    rank = vocab.RISK_CLASSES.index
    assert all(rank(vocab.VERB_RISK_FLOOR[v]) <= rank(c) for v, c in vocab.VERB_RISK_CEILING.items())


def test_cue_lists():
    lists = ("NAVIGATE_CUES", "CHANGE_CUES", "COMMUNICATE_CUES", "REMOVE_CUES", "PERMANENCE_CUES")
    for name in lists:
        cues = getattr(vocab, name)
        assert isinstance(cues, tuple) and len(set(cues)) == len(cues), name
        assert all(c == c.lower() == " ".join(c.split()) and c for c in cues), name
    assert len(vocab.NAVIGATE_CUES) == 20 and len(vocab.CHANGE_CUES) == 45 and len(vocab.COMMUNICATE_CUES) == 20
    assert vocab.REMOVE_CUES == ("delete", "remove", "erase", "wipe", "purge")
    assert vocab.PERMANENCE_CUES == ("permanently", "forever", "for good", "irreversibly", "without trash",
                                     "hard delete")


def test_verb_position_lists():
    """Ruling R-10's lists (lane S1): what may stand before a verb cue."""
    assert vocab.CLAUSE_BREAKS == (".", ";", ":", ",", "!", "?", "\n")
    assert vocab.CLAUSE_WORDS == ("and", "then", "also", "next")
    assert vocab.LEAD_INS == ("to", "please", "can you", "could you", "would you", "will you", "i want you to",
                              "i need you to", "i'd like you to", "go ahead and", "let's", "now", "just", "then")
    assert vocab.LEAD_ADVERBS == ("also", "just", "quickly", "now", "then", "first")
    for words in (vocab.CLAUSE_WORDS, vocab.LEAD_INS, vocab.LEAD_ADVERBS):
        assert all(w == w.lower() == " ".join(w.split()) and w for w in words)


def test_value_sources_keys_and_targets():
    assert vocab.VALUE_SOURCES == ("none", "param", "secret", "entity", "key", "text", "derived")   # N18 appends
    assert vocab.TARGET_KINDS == ("url", "path", "argv", "server", "application", "package")
    assert set(vocab.KEY_MODIFIERS) <= set(vocab.KEYS) and len(set(vocab.KEYS)) == len(vocab.KEYS) == 30
    assert [k for k in vocab.KEYS if k.startswith("F") and k[1:].isdigit()] == [f"F{n}" for n in range(1, 13)]
