"""MCS Wave 2 lane 2-B (docs/mcs/ARCHITECTURE.md section 10, ADR-088): the three-state source relation, its mark on
claims, and the setting WebConfig.independence_relation, which ships "groups" and cannot be "tri_state" while
independence.REVIEWED is False.

Here: the mark (a closed schema of numbers and booleans; the default leaves every claim exactly as it was); the relation
(each dependent signal joins two claims of one task into one class; nothing the product holds yields "independent";
everything else unresolved, failures included; symmetric, deterministic, total and never raising over random marks);
the requirement count (pairwise independent groups, a deterministic budget, an early exit); the setting (validation,
plain refusal, no case folding, every route by which "tri_state" could reach the admission path); the module's imports.
Admission, the task summary, the orchestrator, forget and restore: test_independence_admission.py.
"""
import ast
from contextlib import closing
from dataclasses import replace
import json
from pathlib import Path
import random

import pytest

from neuroscifi.instance import checkpoints, store
from neuroscifi.instance.errors import ValidationError
from neuroscifi.webcortex import claims as C, config as wconfig, independence as I, state
from neuroscifi.webcortex.config import WebConfig
from neuroscifi.webcortex.types import Claim, Document

T0 = 1_800_000_000.0
DAY = 86_400.0
N = "Velmora"
SQ = f"What is the latest {N} release?"
SRC = Path(I.__file__)


def doc(host, text="", *, published=T0 - DAY, links=(), path="/velmora", api=None, canonical=None):
    url = f"http://{host}{path}"
    if api is not None:
        return Document(url=url, final_url=url, canonical_url=url, domain=host, title=N, text=text, retrieved_at=T0,
                        retrieval_mode="api", kind="api", published_at=published, metadata=api)
    return Document(url=url, final_url=url, canonical_url=canonical or url, domain=host, title=N, text=text,
                    retrieved_at=T0, retrieval_mode="live", published_at=published, links=list(links))


def read(docs, *, relation=True, question=SQ, **kw):
    found = [c for d in docs for c in C.extract_claims(d, question)]
    C.stamp_origins(found, docs, relation=relation, **kw)
    return found


def by_host(found):
    out = {}
    for c in found:
        out.setdefault(c.domain, c)
    return out


def honest(host, lead="At the moment"):
    return doc(host, f"{lead}, {N} 1.5.0 is the latest {N} release.")


PYPI = doc("pypi.org", api={"provider": "PyPI", "package": "velmora", "version": "1.5.0"})
NPM = doc("registry.npmjs.org", api={"provider": "npm", "package": "velmora", "version": "1.5.0"})
GITHUB = doc("api.github.com", api={"provider": "GitHub", "tag": "v1.5.0", "repo": "velmora/velmora"})


# ---- the setting ----------------------------------------------------------------------------------------------------

def test_it_ships_groups_and_tri_state_is_not_reviewed():
    assert WebConfig().independence_relation == "groups"
    assert I.MODES == ("groups", "shadow", "tri_state")
    assert I.REVIEWED is False
    tree = ast.parse(SRC.read_text())
    assigned = [n for n in tree.body if isinstance(n, ast.Assign) and any(
        isinstance(t, ast.Name) and t.id == "REVIEWED" for t in n.targets)]
    assert len(assigned) == 1 and isinstance(assigned[0].value, ast.Constant) and assigned[0].value.value is False


@pytest.mark.parametrize("value, expected", [
    ("groups", "groups"), ("shadow", "shadow"), ("tri_state", "groups"), ("TRI_STATE", "groups"), (None, "groups"),
    (1, "groups"), (["shadow"], "groups"), ("", "groups"), ("SHADOW", "groups"), (" shadow", "groups"),
    ("Shadow", "groups"), ("shadow\n", "groups"), (" tri_state", "groups")])
def test_the_mode_in_force_is_groups_unless_shadow_or_a_reviewed_tri_state(value, expected, monkeypatch):
    cfg = WebConfig()
    cfg.independence_relation = value
    assert I.mode(cfg) == expected
    monkeypatch.setattr(I, "REVIEWED", True)
    assert I.mode(cfg) == ("tri_state" if value == "tri_state" else expected)
    monkeypatch.setattr(I, "REVIEWED", 1)        # only the constant True reviews it
    assert I.mode(cfg) == expected
    assert I.mode(object()) == "groups"


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "individual.sqlite"
    conn = store.create(path, T0)
    yield conn
    conn.close()


def test_the_owner_sets_groups_or_shadow_and_tri_state_is_refused_in_plain_words(db):
    assert state.get_config(db).independence_relation == "groups"
    assert state.set_config(db, {"independence_relation": "shadow"}, T0).independence_relation == "shadow"
    assert state.set_config(db, {"independence_relation": "groups"}, T0).independence_relation == "groups"
    with pytest.raises(ValidationError) as refused:
        state.set_config(db, {"independence_relation": "tri_state"}, T0)
    said = str(refused.value)
    assert "cannot be 'tri_state' yet" in said and "independent review" in said and "your decision" in said
    for bad in ("strict", "", 1, None, ["shadow"], {"x": 1}, True, "SHADOW", "Shadow", " shadow", "GROUPS",
                "groups "):
        with pytest.raises(ValidationError) as refused:
            state.set_config(db, {"independence_relation": bad}, T0)
        assert "'groups'" in str(refused.value) and "'shadow'" in str(refused.value)
    assert state.get_config(db).independence_relation == "groups"


def test_a_reviewed_tri_state_is_accepted_by_the_validator(db, monkeypatch):
    monkeypatch.setattr(I, "REVIEWED", True)
    assert state.set_config(db, {"independence_relation": "tri_state"}, T0).independence_relation == "tri_state"
    assert I.mode(state.get_config(db)) == "tri_state"


def _raw_row(db, **values):
    row = db.execute("SELECT value FROM meta WHERE key=?", (wconfig.META_KEY,)).fetchone()
    raw = json.loads(row[0]) if row else {}
    raw.update(values)
    with store.write(db):
        db.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                   (wconfig.META_KEY, json.dumps(raw)))


@pytest.mark.parametrize("stored", ["tri_state", "strict", 3, None, ["tri_state"], {"tri_state": True}])
def test_a_damaged_or_hand_edited_stored_value_reads_as_groups_and_is_named(db, stored):
    _raw_row(db, independence_relation=stored)
    cfg = state.get_config(db)
    assert cfg.independence_relation == "groups" and I.mode(cfg) == "groups"
    assert any("independence_relation" in line and "'groups'" in line for line in state.setting_problems(db))


def test_the_command_line_refuses_tri_state_and_changes_nothing(db, tmp_path, capsys):
    from neuroscifi.cli import main
    db.close()
    path = tmp_path / "individual.sqlite"
    code = main(["web", "config", "--set", 'independence_relation="tri_state"', "--db", str(path)])
    assert code == 2
    assert "cannot be 'tri_state' yet" in capsys.readouterr().err
    with closing(store.connect(path)) as again:
        assert state.get_config(again).independence_relation == "groups"
    assert main(["web", "config", "--set", 'independence_relation="shadow"', "--db", str(path)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["config"]["independence_relation"] == "shadow"


def test_no_environment_variable_reaches_the_setting(db, monkeypatch):
    for name in ("NSF_INDEPENDENCE_RELATION", "INDEPENDENCE_RELATION", "NSF_WEB_INDEPENDENCE_RELATION",
                 "NSF_REVIEWED", "REVIEWED"):
        monkeypatch.setenv(name, "tri_state")
    assert state.get_config(db).independence_relation == "groups" and I.mode(state.get_config(db)) == "groups"
    for module in (SRC, Path(wconfig.__file__)):
        assert "environ" not in module.read_text() and "getenv" not in module.read_text()


def test_a_restored_checkpoint_holding_tri_state_reads_as_groups(db, tmp_path):
    _raw_row(db, independence_relation="tri_state")         # the archive's row: hand-edited before the checkpoint
    path = tmp_path / "individual.sqlite"
    made = checkpoints.create(db, path, tmp_path / "checkpoints", T0 + 1)
    copy = tmp_path / "restored.sqlite"
    checkpoints.restore(db, made["id"], copy, T0 + 2)
    with closing(store.connect(copy)) as restored:
        stored = json.loads(restored.execute("SELECT value FROM meta WHERE key=?",
                                             (wconfig.META_KEY,)).fetchone()[0])
        assert stored.get("independence_relation") == "tri_state"          # carried as the row is ...
        assert I.mode(state.get_config(restored)) == "groups"               # ... and read as groups
    state.set_config(db, {"independence_relation": "shadow"}, T0 + 3)       # the live file's own choice is carried
    copy2 = tmp_path / "restored2.sqlite"
    checkpoints.restore(db, made["id"], copy2, T0 + 4)
    with closing(store.connect(copy2)) as restored:
        assert I.mode(state.get_config(restored)) == "shadow"


# ---- the mark ---------------------------------------------------------------------------------------------------------

def test_the_mark_is_a_closed_schema_of_numbers_and_booleans():
    pages = [honest("techledger.example"), doc("mirror.example", f"According to Zqkestrel, {N} 1.5.0 is the latest "
                                                                  f"{N} release.", links=["http://zq.example/private"]),
             PYPI, GITHUB]
    found = read(pages)
    stampings = set()
    for c in found:
        m = c.flags["independence"]
        assert list(m) == list(I.MARK_KEYS) and set(m) == {"v", "stamping", "class", "complete", "echo"}
        assert m["v"] == 2 and type(m["stamping"]) is int and type(m["class"]) is int and m["class"] >= 0
        assert type(m["complete"]) is bool and type(m["echo"]) is bool
        stampings.add(m["stamping"])
        assert I.mark(c) == m
        text = json.dumps(m).lower()
        for needle in ("zq", "private", "techledger", "mirror", "pypi", "github", "velmora", "http", "name:", "site:",
                       "doc:"):
            assert needle not in text
    assert len(stampings) == 1
    assert read(pages)[0].flags["independence"]["stamping"] != found[0].flags["independence"]["stamping"]


def test_class_labels_carry_no_reading_order_and_no_count():
    """A class label is a random number drawn once per class: the labels of a stamping are no range of ordinals (a
    forgotten source would leave a gap to see), and reading the same pages in any order gives the same classes."""
    pages = [doc(f"h{k}.example", f"{lead}, {N} 1.5.0 is the latest {N} release{tail}.")
             for k, (lead, tail) in enumerate((("At the moment", ""), ("Right now", ", by our count"),
                                               ("So far", " of all"), ("This week", " we hear"),
                                               ("As things stand", ", says Syndiwire")))] + \
        [doc("syndiwire.example", f"Lately, {N} 1.5.0 is the newest {N} release here.")]
    found = read(pages)
    labels = {c.flags["independence"]["class"] for c in found}
    assert len(labels) >= 4 and not labels <= set(range(len(pages) + 1))
    assert len({c.flags["independence"]["class"] for c in read(pages)} & labels) == 0      # drawn again per stamping

    def partition(order):
        claims = read([pages[i] for i in order])
        by_url = {c.source_url: c for c in claims}
        urls = sorted(by_url)
        return {(u, v): I.relation(by_url[u], by_url[v]) for u in urls for v in urls if u < v}
    reference = partition(range(len(pages)))
    assert set(reference.values()) == {"dependent", "unresolved"}
    rng = random.Random("lane-2b-order")
    for _ in range(10):
        order = list(range(len(pages)))
        rng.shuffle(order)
        assert partition(order) == reference


@pytest.mark.parametrize("damaged", [None, "x", 3, [], {}, {"v": 2}, {"v": 1, "stamping": 1, "class": 0,
                                                                         "complete": True, "echo": False}])
def test_a_mark_that_is_not_exactly_the_schema_is_no_mark(damaged):
    good = {"v": 2, "stamping": 7, "class": 0, "complete": True, "echo": False}
    base = read([honest("techledger.example")])[0]
    assert I.mark(replace(base, flags={**base.flags, "independence": good})) == good
    assert I.mark(replace(base, flags={**base.flags, "independence": damaged})) is None
    for key, bad in (("stamping", "7"), ("stamping", True), ("stamping", -1), ("class", 1.0), ("class", None),
                     ("complete", 1), ("echo", "no"), ("v", True), ("extra", "name:zq")):
        assert I.mark(replace(base, flags={**base.flags, "independence": {**good, key: bad}})) is None, key
    assert I.mark(replace(base, flags={k: v for k, v in good.items() if k != "echo"})) is None


def test_the_default_leaves_every_claim_exactly_as_it_was_and_off_removes_the_mark():
    pages = [honest("techledger.example"), doc("feedmill.example", f"Today, {N} 1.5.0 is the latest {N} release, "
                                                                    "Tech Ledger said."), PYPI]
    plain = [c for d in pages for c in C.extract_claims(d, SQ)]
    before = [c.to_json() for c in plain]
    C.stamp_origins(plain, pages)
    assert [c.to_json() for c in plain] == before
    C.stamp_origins(plain, pages, relation=False)
    assert [c.to_json() for c in plain] == before
    marked = read(pages)
    assert all(I.mark(c) is not None for c in marked)
    C.stamp_origins(marked, pages, relation=False)
    assert [c.to_json() for c in marked] == before


def test_a_failing_stamp_leaves_no_mark_and_is_logged_by_type_only(monkeypatch, caplog):
    pages = [honest("techledger.example"), PYPI]
    found = read(pages)
    assert all(I.mark(c) for c in found)

    def boom(*a, **k):
        raise OSError("a message that must not be logged")
    monkeypatch.setattr(I, "stamp", boom)
    with caplog.at_level("WARNING"):
        C.stamp_origins(found, pages, relation=True)
    assert all("independence" not in c.flags for c in found)
    assert "the source relation could not be recorded" in caplog.text and "must not be logged" not in caplog.text


def test_bounds_make_a_page_incomplete(monkeypatch):
    monkeypatch.setattr(I, "MAX_PAGES", 1)
    found = by_host(read([PYPI, GITHUB]))
    assert I.mark(found["pypi.org"])["complete"] is False and I.mark(found["api.github.com"])["complete"] is False
    monkeypatch.setattr(I, "MAX_PAGES", 200)
    monkeypatch.setattr(I, "MAX_LINKS", 1)
    found = by_host(read([doc("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release.",
                              links=["http://a.example/1", "http://b.example/2"]), PYPI]))
    assert I.mark(found["buildnotes.example"])["complete"] is False and I.mark(found["pypi.org"])["complete"] is True
    assert I.assess(found["buildnotes.example"], found["pypi.org"])["signals"] == ["a page was not read whole"]


# ---- the relation ---------------------------------------------------------------------------------------------------

def test_two_honest_outlets_are_unresolved_and_publication_order_never_confirms_independence():
    found = by_host(read([doc("techledger.example", f"At the moment, {N} 1.5.0 is the latest {N} release.",
                              published=T0 - 3 * DAY),
                          doc("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release.",
                              published=T0 - DAY)]))
    a, b = found["techledger.example"], found["buildnotes.example"]
    assert I.assess(a, b) == {"state": "unresolved", "signals": ["no evidence of independence"], "earlier": "a"}
    assert I.assess(b, a)["earlier"] == "b" and I.relation(b, a) == "unresolved"


def test_registry_records_are_never_independent():
    """Two registries' records of one release are the project's own publications: at best unresolved (lane 2-B review,
    round 2). Here they are all one project, so dependent."""
    found = by_host(read([PYPI, NPM, GITHUB]))
    pypi, npm, github = found["pypi.org"], found["registry.npmjs.org"], found["api.github.com"]
    for a, b in ((pypi, npm), (pypi, github), (npm, github)):
        assert I.relation(a, b) == "dependent"
    squat = doc("registry.npmjs.org", "velmora: an unrelated CSS toolkit",
                api={"provider": "npm", "package": "velmora", "version": "1.5.0"})
    found = by_host(read([PYPI, squat]))
    assert I.relation(found["pypi.org"], found["registry.npmjs.org"]) == "dependent"     # one name: one project here
    other = doc("registry.npmjs.org", api={"provider": "npm", "package": "quillon", "version": "1.5.0"})
    found = by_host(read([PYPI, other]))
    assert I.relation(found["pypi.org"], found["registry.npmjs.org"]) == "unresolved"    # never "independent"


@pytest.mark.parametrize("name, pages", [
    ("an address in a release's text", [PYPI, doc("api.github.com", "velmora/velmora v1.5.0\nwheels uploaded to "
                                                  "https://pypi.org/project/velmora/1.5.0/ by the release workflow",
                                                  api={"provider": "GitHub", "tag": "v1.5.0", "repo": "acme/other"})]),
    ("npm named by its short name", [doc("registry.npmjs.org", api={"provider": "npm", "package": "quillon",
                                                                    "version": "1.5.0"}),
                                     doc("api.github.com", "This release was published to npm automatically.",
                                         api={"provider": "GitHub", "tag": "v1.5.0", "repo": "acme/other"})]),
    ("an npmjs.com address", [doc("registry.npmjs.org", api={"provider": "npm", "package": "quillon",
                                                             "version": "1.5.0"}),
                              doc("api.github.com", "See https://www.npmjs.com/package/quillon",
                                  api={"provider": "GitHub", "tag": "v1.5.0", "repo": "acme/other"})]),
])
def test_registry_names_and_addresses_in_api_text_join_records(name, pages):
    first = {}
    for c in read(pages):
        first.setdefault(c.source_url, c)
    a, b = first.values()
    assert I.relation(a, b) == "dependent", name


@pytest.mark.parametrize("name, pages", [
    ("same website", [honest("techledger.example"), doc("techledger.example", f"Today, {N} 1.5.0 is the latest {N} "
                                                         "release.", path="/b")]),
    ("same site name", [honest("news.techledger.example"), doc("blog.techledger.example", f"Today, {N} 1.5.0 is the "
                                                                f"latest {N} release.")]),
    ("near-identical sentence", [honest("techledger.example"), honest("buildnotes.example")]),
    ("named origin", [honest("syndiwire.example"),
                      doc("mirror.example", f"This story first appeared on Syndiwire.\nRight now, {N} 1.5.0 is "
                                            f"the latest {N} release.")]),
    ("credit", [honest("syndiwire.example"),
                doc("mirror.example", f"According to Syndiwire, {N} 1.5.0 is the latest {N} release.")]),
    ("shared credit", [doc("one.example", f"According to Syndiwire, {N} 1.5.0 is the latest {N} release."),
                       doc("two.example", f"Right now {N} 1.5.0 is the newest {N} release, via Syndiwire.")]),
    ("link", [honest("techledger.example"),
              doc("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release.",
                  links=["http://techledger.example/velmora"])]),
    ("address in the text", [honest("techledger.example"),
                             doc("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release (see "
                                                       "https://techledger.example/velmora).")]),
    ("name", [honest("techledger.example"),
              doc("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release.\nHT: Techledger")]),
    ("canonical copy", [honest("techledger.example"),
                        doc("buildnotes.example", f"As things stand, {N} 1.5.0 is the latest {N} release.",
                            canonical="http://techledger.example/story")]),
    ("copies of one page", [doc("one.example", " ".join(f"word{k}" for k in range(60)) + f". At the moment, {N} 1.5.0 "
                                f"is the latest {N} release."),
                            doc("two.example", " ".join(f"word{k}" for k in range(60)) + f". Right now, {N} 1.5.0 is "
                                f"the newest {N} release.")]),
    ("chain of citations", [doc("alpha.example", f"At the moment, {N} 1.5.0 is the latest {N} release.",
                                links=["http://middle.example/velmora"]),
                            doc("middle.example", f"For {N}, the newest release is 1.5.0 by all accounts.",
                                links=["http://omega.example/velmora"]),
                            doc("omega.example", f"As things stand, {N} 1.5.0 is the latest {N} release.")]),
])
def test_each_positive_signal_makes_a_pair_dependent(name, pages):
    first = {}
    for c in read(pages):
        first.setdefault(c.source_url, c)
    ends = [first[u] for u in first if not u.startswith("http://middle.")]
    a, b = ends[0], ends[-1]
    assert a.source_url != b.source_url, name
    assert I.assess(a, b) == I.assess(b, a) | {"earlier": I.assess(a, b)["earlier"]}
    assert I.assess(a, b)["state"] == "dependent" and I.assess(a, b)["signals"] == ["a shared source"], name


def test_an_echo_of_the_individuals_own_answer_is_dependent():
    pages = [honest("techledger.example"), doc("buildnotes.example", f"Lately {N} 2.0.0 is out, by our count.")]
    found = [c for d in pages for c in C.extract_claims(d, SQ)]
    C.stamp_origins(found, pages, derivation=True, relation=True, echo=lambda c: c.domain == "techledger.example")
    a, b = by_host(found)["techledger.example"], by_host(found)["buildnotes.example"]
    assert I.mark(a)["echo"] is True and I.mark(a)["class"] != I.mark(b)["class"]
    assert I.assess(a, b)["signals"] == ["an echo of the individual's own answer"]


def test_marks_of_different_readings_missing_marks_and_errors_are_unresolved(monkeypatch):
    a = read([honest("techledger.example")])[0]
    b = read([honest("techledger.example")])[0]                  # the same page, read again: another stamping
    assert I.assess(a, b)["signals"] == ["read at different times"]
    assert I.relation(replace(a, flags={k: v for k, v in a.flags.items() if k != "independence"}), a) == "unresolved"
    monkeypatch.setattr(I, "mark", lambda claim: 1 / 0)
    assert I.assess(a, a) == {"state": "unresolved", "signals": ["the check failed"], "earlier": None}


def _random_claim(rng):
    mark = {"v": 2, "stamping": rng.choice([1, 2]), "class": rng.randint(0, 3), "complete": rng.random() < 0.9,
            "echo": rng.random() < 0.1}
    if rng.random() < 0.1:
        mark = rng.choice([None, "x", 3, {"v": 2}, dict(mark, extra=1), dict(mark, v=1), dict(mark, stamping="1")])
    flags = {"independence": mark} if rng.random() < 0.95 else rng.choice([{}, None])
    date = rng.choice([None, T0 - rng.randint(0, 9) * DAY, float("nan"), "soon", float("inf"), True])
    return Claim(id=f"c{rng.randint(0, 10 ** 9)}", text=rng.choice(["x", "", None]), source_url="http://h/p",
                 domain=rng.choice(["h", "", None]), title=N, retrieved_at=T0, key="k", kind="statement", polarity=1,
                 values=[], published_at=date, flags=flags)


def test_random_pairs_symmetric_deterministic_total_never_raising_never_independent():
    rng = random.Random("lane-2b-relation-2")
    seen = set()
    for _ in range(4000):
        a, b = _random_claim(rng), _random_claim(rng)
        first = I.assess(a, b)
        assert first["state"] in I.STATES and first["state"] != "independent"
        assert I.assess(a, b) == first
        back = I.assess(b, a)
        assert back["state"] == first["state"] and back["signals"] == first["signals"]
        assert back["earlier"] == {"a": "b", "b": "a", None: None}[first["earlier"]]
        seen.add(first["state"])
    assert seen == {"dependent", "unresolved"}


def test_stamping_real_pages_never_yields_independent():
    rng = random.Random("lane-2b-pages")
    hosts = ["techledger.example", "buildnotes.example", "syndiwire.example", "news.techledger.example"]
    leads = ["At the moment", "As things stand", "Right now", "This week", "According to Syndiwire"]
    for _ in range(60):
        pages = [doc(h, f"{rng.choice(leads)}, {N} 1.5.0 is the latest {N} release.", path=f"/p{n}")
                 for n, h in enumerate(rng.sample(hosts, rng.randint(2, 4)))] + rng.sample([PYPI, NPM, GITHUB],
                                                                                           rng.randint(0, 3))
        found = read(pages)
        assert all(I.relation(x, y) != "independent" for x in found for y in found)


# ---- the requirement count -------------------------------------------------------------------------------------------

def _stub(monkeypatch, independent):
    calls = []

    def relation(x, y):
        calls.append((x, y))
        return "independent" if independent(x, y) else "unresolved"
    monkeypatch.setattr(I, "relation", relation)
    return calls


def test_k_groups_count_only_when_pairwise_independent(monkeypatch):
    a, b, c, d = (read([honest(h)])[0] for h in ("a.example", "b.example", "c.example", "d.example"))
    _stub(monkeypatch, lambda x, y: {x.domain, y.domain} != {"a.example", "d.example"})
    assert I.count([], 2) == 0 and I.count([[a]], 2) == 1 and I.count([[a], [b]], 1) == 1
    assert I.count([[a], [b]], 2) == 2
    assert I.count([[a], [b], [c]], 3) == 3
    assert I.count([[a], [d]], 2) == 1
    assert I.count([[a], [b], [c], [d]], 4) == 3                # a and d are not independent
    assert I.count([[a, b], [d]], 2) == 1                        # every claim of one group against every of the other


def test_the_count_stops_once_enough_groups_are_found_and_its_budget_is_a_count(monkeypatch):
    groups = [[read([honest(f"h{k}.example")])[0]] for k in range(6)]
    calls = _stub(monkeypatch, lambda x, y: True)
    assert I._count(groups, 2) == (2, False) and len(calls) == 1
    calls.clear()
    monkeypatch.setattr(I, "MAX_PAIRS", 2)
    assert I._count(groups, 4) == (2, True)                      # stopped by the budget, deterministic: no clock
    assert len(calls) == 2
    src = SRC.read_text()
    assert "time." not in src and "monotonic" not in src and "perf_counter" not in src


# ---- the boundary ----------------------------------------------------------------------------------------------------

def test_the_relation_imports_no_mcs_no_measurement_no_model_and_no_network():
    tree = ast.parse(SRC.read_text())
    names = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            names.add(("." * node.level) + (node.module or "") + ":" + ",".join(a.name for a in node.names))
    assert names <= {"__future__:annotations", "random", "re", ".:claims", ".:text"}, names
    used = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)} | \
        {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    assert not used & {"socket", "urlopen", "urllib", "requests", "httpx", "gateway", "Gateway", "import_module",
                        "__import__"}
