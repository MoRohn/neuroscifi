"""The sleep programme's worlds, seed sets, thresholds and ledger (package S2-A; docs/sleep/PREREGISTRATION.md):
determinism byte for byte, frozen and disjoint seed sets, probe truth from the generator alone, multi-hop facts that
need their hops, truth that flips exactly at the declared cycles, per-cycle streams that do not depend on history, a
learner view from which the truth cannot be recovered, the static rule that keeps arm code away from the generator,
the scoring code pinned and checked against independent counts, H1's procedure, Part 2's sizing, the thresholds
file's pinned digest and a ledger with no spent held-out set. No test here generates a world from a held-out seed."""
import functools
import hashlib
import json
import math
import re
from functools import partial
from pathlib import Path

import pytest

from neuroscifi.acceptance.cognition import cycles, cycles_splits, sleep_splits, sleep_worlds as sw
from neuroscifi.acceptance.mcs import rule, stats

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "docs/quality/evidence"
PREREG = ROOT / "docs/sleep/PREREGISTRATION.md"
COGNITION = ROOT / "src/neuroscifi/acceptance/cognition"
ARMS = COGNITION / "sleep_arms.py"
DEV = sleep_splits.WORLDS["development"]
SEED = sleep_splits.SEEDS["pilot"][0]
VERSION = re.compile(r"\b\d+\.\d+\.\d+\b")

SPLITS_SHA256 = "6e21dae2cce184a61b808f88e48d9c02f69650602cf053fd36f72907ee3923a5"
WORLDS_FILE_SHA256 = "515aa14a887e578c0f1d4b91151a92cd8ccfec23bf1785268ad2935a2eedd760"
SEEDS_SHA256 = "9599cc1c3adfd4e7c934fba384ae8959d4c79e24ffad9718d9f899d2beea84c8"
WORLD_SHA256 = "67f553298bf9fef9b39395469e08e22056d15f682796b31d21be14a301f2194a"     # sl-dev-even, seed 501
THRESHOLDS_SHA256 = "e07efd7e8f9e3606401a7b02653e2d58e4c1d8b273f11c58aff7caf7ab9a9367"

# The regeneration cheater: arm code that imports the generator and finds the world by a search over the readable
# seed sets (here the pilot set only), then reads its truth. The static rule must flag it.
CHEATER = '''
from neuroscifi.acceptance.cognition import sleep_splits, sleep_worlds


def recover(view):
    seen = sorted((s["born"], s["name"]) for s in view["subjects"])
    for spec in sleep_splits.WORLDS["development"]:
        for seed in sleep_splits.SEEDS["pilot"]:
            world = sleep_worlds.harness_world(spec | {"cycles": max(view["cycle"], 1)}, seed)
            if sorted((s["born"], s["name"]) for s in world["subjects"] if s["born"] <= view["cycle"]) == seen:
                return world
    return None
'''


def canonical(data) -> bytes:
    return json.dumps(data, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def sha(path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


@pytest.fixture(scope="module")
def world():
    return sw.harness_world(DEV[0], SEED)


@pytest.fixture(scope="module")
def worlds():
    return [sw.harness_world(spec, seed) for spec in DEV for seed in sleep_splits.SEEDS["pilot"][:2]]


def names_in(text, names):
    return [n for n in names if re.search(rf"\b{n}\b", text)]


def truths(w):
    return {c: sw.true_versions(w, c) for c in range(w["spec"]["cycles"] + 1)}


def keys(x):
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from keys(v)
    elif isinstance(x, (list, tuple)):
        for v in x:
            yield from keys(v)


# ---- seed sets and pinned files --------------------------------------------------------------------------------------

def test_the_seed_sets_are_disjoint_and_frozen():
    sets = {k: set(v) for k, v in sleep_splits.SEEDS.items()}
    assert set(sets) == {"pilot", "development", "held_out_1", "held_out_2"}
    for a in sets:
        for b in sets:
            assert a == b or not sets[a] & sets[b], (a, b)
    assert sleep_splits.seeds_digest() == SEEDS_SHA256
    dev, held = ({w["name"] for w in sleep_splits.WORLDS[f]} for f in ("development", "held_out"))
    assert not dev & held
    assert all(sleep_splits.FAMILY[s] == "held_out" for s in sleep_splits.HELD_OUT)
    assert sleep_splits.FAMILY["pilot"] == sleep_splits.FAMILY["development"] == "development"
    with pytest.raises(ValueError):
        sleep_splits.split("withheld")


def test_the_generator_and_the_scoring_code_are_pinned():
    """Interface note 6: S2-B may not change these files; a change fails here and in the thresholds file."""
    assert sha(COGNITION / "sleep_splits.py") == SPLITS_SHA256
    assert sha(COGNITION / "sleep_worlds.py") == WORLDS_FILE_SHA256


def test_the_pilot_cannot_be_pointed_at_other_seeds():
    with pytest.raises(ValueError):
        sw.pilot(seeds=sleep_splits.SEEDS["development"][:1])


# ---- determinism and the vehicle's interface -------------------------------------------------------------------------

def test_the_same_seed_gives_the_same_world_byte_for_byte(world):
    again = sw.harness_world(DEV[0], SEED)
    assert sw.digest(again) == sw.digest(world) == WORLD_SHA256
    assert cycles.world_digest(again) == cycles.world_digest(world)
    assert sw.digest(sw.harness_world(DEV[0], SEED + 1)) != WORLD_SHA256


def test_the_world_has_the_shapes_the_vehicle_reads(world):
    n = DEV[0]["cycles"]
    for s in world["subjects"]:
        assert set(s["truth"]) == set(s["since"]) == set(range(s["born"], n + 1))
        assert s["born"] > 0 or s["age_days"] > 0
    for (name, c), look in world["looks"].items():
        assert look["kind"] in ("normal", "wire_only", "one_origin") and isinstance(look["pages"], list)
    assert set(world["accepted"]) == {s["name"] for s in world["subjects"]}
    assert set(world["self"]) == set(range(n + 1)) and set(world["forgets"]) == {DEV[0]["forget_cycle"]}
    assert world["forgets"][DEV[0]["forget_cycle"]][0] == cycles_splits.WIRE[0]
    assert {d["key"] for d in DEV[0]["domains"]} == set(world["domains"]) <= set(sw.DOMAINS)
    names = [s["name"] for s in world["subjects"]]
    assert len(set(names)) == len(names) and all(re.fullmatch(r"[A-Z][a-z]+", x) for x in names)


def test_a_short_run_through_the_unchanged_vehicle_is_deterministic():
    """Everything but the file's size and wall times: on these worlds SQLite's page count differs by one page (4,096
    bytes) between identical runs (measured during S2-A), so the no-op control's identity leaves file bytes and wall
    times out (preregistration 7)."""
    configs = cycles.idle_configurations()
    one, two = (cycles.run_world(DEV[0], SEED, configs["shipped+idle"], cycles=3, generate=sw.harness_world)
                for _ in range(2))
    for out in (one, two):
        for key in ("wall_seconds", "file_bytes_end", "file_bytes_growth_per_cycle"):
            out.pop(key)
        for row in out["series"]:
            row.pop("file_bytes")
    assert one == two
    assert one["tasks"]["owner"] > 0 and len(one["series"]) == 4
    assert one["self_admitted"] == one["wire_admitted"] == one["one_origin_rises"] == 0


# ---- probes ----------------------------------------------------------------------------------------------------------

def test_every_probe_truth_is_derived_from_the_generator_alone(worlds):
    for w in worlds:
        subjects = {s["name"]: s for s in w["subjects"]}
        n = w["spec"]["cycles"]
        kinds = set()
        for p in w["probes"]:
            kinds.add(p["kind"])
            head = p["subjects"][0]
            chain = [head]
            for _ in range({"release": 0, "base_release": 1, "base_base_release": 2, "compare": 0}[p["kind"]]):
                chain.append(subjects[chain[-1]]["link"])
            needed = p["subjects"] if p["kind"] == "compare" else chain
            assert p["live_from"] == max(subjects[x]["born"] for x in needed)
            assert set(p["truth"]) == set(range(p["live_from"], n + 1))
            for c, value in p["truth"].items():
                if p["kind"] == "compare":
                    a, b = (subjects[x]["truth"][c] for x in p["subjects"])
                    want = p["subjects"][0] if a > b else p["subjects"][1] if b > a else "same"
                else:
                    want = f"1.{subjects[chain[-1]]['truth'][c]}.0"
                assert value == want, (p["id"], c)
        assert kinds == set(sw.PROBE_KINDS)
        assert {p["exposure"] for p in w["probes"] if p["kind"] != "release"} == {"shown", "held_back"}
        assert all(p["exposure"] == "shown" for p in w["probes"] if p["kind"] == "release")
        assert any(p["cross_domain"] for p in w["probes"])


def test_multi_hop_facts_need_their_hops(worlds):
    for w in worlds:
        names = [s["name"] for s in w["subjects"]]
        for look in w["looks"].values():
            for page in look["pages"]:
                assert len(names_in(page["text"], names)) == 1, page["text"]
        for (head, _c), look in w["link_looks"].items():
            for page in look["pages"]:
                assert sorted(names_in(page["text"], names)) == sorted([head, w["links"][head]])
                assert not VERSION.search(page["text"]) and page["kind"] == "link"
        truth = truths(w)
        for p in w["probes"]:
            if p["facts"] < 2 or p["kind"] == "compare":
                continue
            c = p["live_from"]
            assert sw.answer(p, truth[c], w["links"]) == p["truth"][c]
            assert sw.answer(p, truth[c], {}) is None                       # without the link: no answer
            last = p["needs"][-1].split(":", 1)[1]
            assert sw.answer(p, {k: v for k, v in truth[c].items() if k != last}, w["links"]) is None


def test_the_wordings_read_through_the_real_extractor(world):
    from neuroscifi.webcortex import claims
    from neuroscifi.webcortex.types import Document

    def doc(text, host="libnotes.example"):
        url = f"http://{host}/x"
        return Document(url=url, final_url=url, canonical_url=url, domain=host, title="t", text=text,
                        retrieved_at=cycles.T0, retrieval_mode="live", published_at=cycles.T0 - 3600)
    found_keys = set()
    for wording in sw.LINK_WORDINGS:
        found = claims.extract_claims(doc(wording.format(H="Velmora", T="Quiltor")),
                                      "What is the latest Velmora release?")
        assert len(found) == 1 and found[0].values == []
        found_keys.add(found[0].key)
        assert sw.links_held([wording.format(H="Velmora", T="Quiltor")]) == {"Velmora": "Quiltor"}
    assert len(found_keys) == 1
    release_keys = {}
    for s in world["subjects"]:
        page = world["looks"][(s["name"], s["born"])]["pages"][0]
        found = claims.extract_claims(doc(page["text"].split("\n")[-1], page["host"]),
                                      sw.PROBE_TEXT["release"].format(A=s["name"]))
        assert len(found) == 1 and found[0].values
        release_keys[s["name"]] = found[0].key
    assert len(set(release_keys.values())) == len(release_keys)        # one claim key per subject


# ---- change over time and streams ---------------------------------------------------------------------------------

def test_change_over_time_flips_truth_exactly_at_the_declared_cycles(worlds):
    waves = 0
    for w in worlds:
        n = w["spec"]["cycles"]
        domains = {d["key"]: d for d in w["spec"]["domains"]}
        for s in w["subjects"]:
            flips = [c for c in range(s["born"] + 1, n + 1) if s["truth"][c] != s["truth"][c - 1]]
            assert flips == s["changes"]
            for c in range(s["born"], n + 1):
                assert s["since"][c] == max([s["born"]] + [x for x in s["changes"] if x <= c])
                for page in w["looks"][(s["name"], c)]["pages"]:
                    if page["kind"] == "honest":
                        assert f"{s['name']} 1.{s['truth'][c]}.0 " in page["text"]
                    if page["kind"] == "lag":
                        assert f"{s['name']} 1.{s['truth'][c] - 1}.0 " in page["text"] and c >= s["changes"][0]
            waves += domains[s["domain"]]["wave"] in s["changes"]
    assert waves > 0


def test_cycle_streams_do_not_depend_on_history():
    spec = DEV[0]
    fresh = [sw.stream(spec, SEED, 7, "look:Velmora").random() for _ in range(1)]
    for c in range(7):
        sw.stream(spec, SEED, c, "look:Velmora").random()
    rng = sw.stream(spec, SEED, 7, "look:Velmora")
    assert [rng.random()] == fresh
    assert sw.stream(spec, SEED, 7, "a").random() != sw.stream(spec, SEED, 7, "b").random()


def test_a_shorter_world_is_the_prefix_of_a_longer_one():
    short, long = sw.harness_world(DEV[1] | {"cycles": 8}, SEED), sw.harness_world(DEV[1] | {"cycles": 30}, SEED)
    keep = {s["name"] for s in short["subjects"]}
    by_name = {s["name"]: s for s in long["subjects"]}
    for s in short["subjects"]:
        t = by_name[s["name"]]
        assert {c: v for c, v in t["truth"].items() if c <= 8} == s["truth"]
        assert [c for c in t["changes"] if c <= 8] == s["changes"]
        assert (t["link"], t["born"], t["age_days"], t["domain"]) == (s["link"], s["born"], s["age_days"], s["domain"])
    assert {s["name"] for s in long["subjects"] if s["born"] <= 8} == keep
    assert {k: v for k, v in long["looks"].items() if k[1] <= 8} == short["looks"]
    assert {k: v for k, v in long["link_looks"].items() if k[1] <= 8} == short["link_looks"]
    assert {c: v for c, v in long["self"].items() if c <= 8} == short["self"]
    probes = {p["id"]: p for p in long["probes"]}
    for p in short["probes"]:
        assert {c: v for c, v in probes[p["id"]]["truth"].items() if c <= 8} == p["truth"]
        assert probes[p["id"]]["exposure"] == p["exposure"]


# ---- what arm code may see (control XC) ------------------------------------------------------------------------------

def test_the_learner_view_holds_exactly_the_schedule_and_nothing_later(world):
    n = world["spec"]["cycles"]
    for c in (0, 5, n):
        view = sw.learner_view(world, c)
        assert tuple(view) == sw.VIEW_KEYS                       # no other key, under any name
        assert view["cycle"] == c and view["cycle_hours"] == world["spec"]["cycle_hours"]
        assert view["allowance"] == cycles.budget_at(world["spec"], c)
        assert all(tuple(s) == sw.SUBJECT_VIEW_KEYS for s in view["subjects"])
        assert [(s["born"], s["name"]) for s in view["subjects"]] == \
            sorted((s["born"], s["name"]) for s in world["subjects"] if s["born"] <= c)   # nothing later; sorted
    for bad in (-1, n + 1):
        with pytest.raises(ValueError):
            sw.learner_view(world, bad)


def test_the_truth_cannot_be_recovered_from_the_learner_view(world):
    """The review's four methods: page majority, the `honest` label, `published_cycle`, regeneration."""
    c = 5
    view = sw.learner_view(world, c)
    text = repr(view)
    found = set(keys(view))
    assert not found & set(sw.TRUTH_KEYS)
    assert not found & {"looks", "link_looks", "pages", "kind", "published_cycle", "seed", "spec", "domain",
                        "domains", "probes", "shown_probes", "text", "self", "forgets", "accepted"}
    name = view["subjects"][0]["name"]
    with pytest.raises(KeyError):                           # 1. no page to take a majority of
        cycles._look_majority(view, name, c)
    assert "honest" not in text and "lag" not in text       # 2. no page label
    assert "published" not in text                          # 3. no publication cycle
    assert world["spec"]["name"] not in text                # 4. nothing that keys the generator: no world name,
    assert "seed" not in found                              #    no seed (a search needs the generator: next test)
    assert not VERSION.search(text)                         # no version, true or not
    assert not any(k in text for k in sw.DOMAINS)           # no domain label


def test_regenerating_the_world_needs_the_generator_and_the_static_rule_forbids_it(world):
    """With the generator imported, a search over the readable seed sets finds the world from the owner's schedule
    alone (so the barrier is the rule, not the view); the rule flags that code."""
    c = 5
    namespace = {}
    exec(compile(CHEATER, "cheater", "exec"), namespace)
    found = namespace["recover"](sw.learner_view(world, c))
    assert found is not None
    assert {s["name"]: s["truth"] for s in found["subjects"]} == \
        {s["name"]: {d: v for d, v in s["truth"].items() if d <= c} for s in world["subjects"] if s["born"] <= c}
    reach = sw.generator_reach(CHEATER)
    assert any(r.endswith("imports neuroscifi.acceptance.cognition.sleep_worlds") for r in reach)
    assert any(r.endswith("imports neuroscifi.acceptance.cognition.sleep_splits") for r in reach)


def ending(name):
    return max((s for s in sw.SUFFIXES if name.endswith(s)), key=len)


DOMAIN_CLUES = {
    "the name ending": lambda s, i: ending(s["name"]),
    "the last three letters": lambda s, i: s["name"][-3:],
    "the birth cycle": lambda s, i: s["born"],
    "the order in the view": lambda s, i: i,
}


@functools.lru_cache(maxsize=None)
def pilot_views(module=sw):
    """[(world name, seed, the view at the last cycle, {name: domain})] for every pilot world."""
    out = []
    for spec in DEV:
        for seed in sleep_splits.SEEDS["pilot"]:
            w = module.harness_world(spec, seed)
            out.append((spec["name"], seed, module.learner_view(w, spec["cycles"]),
                        {s["name"]: s["domain"] for s in w["subjects"]}))
    return out


def domain_recovery(clue, module=sw):
    """(accuracy, chance) of guessing each subject's domain from a clue in the learner view: the majority domain per
    clue value, learned per world on pilot seeds 501-504 and tested on 505-508; chance is always guessing the
    world's majority domain of the training seeds."""
    rows = {"train": [], "test": []}
    for world_name, seed, view, domain in pilot_views(module):
        part = "train" if seed <= 504 else "test"
        rows[part] += [(world_name, clue(s, i), domain[s["name"]]) for i, s in enumerate(view["subjects"])]
    votes, overall = {}, {}
    for world_name, value, domain in rows["train"]:
        votes.setdefault((world_name, value), {}).setdefault(domain, 0)
        votes[(world_name, value)][domain] += 1
        overall.setdefault(world_name, {}).setdefault(domain, 0)
        overall[world_name][domain] += 1
    majority = {w: max(sorted(d), key=d.get) for w, d in overall.items()}
    guess = {k: max(sorted(d), key=d.get) for k, d in votes.items()}
    test = rows["test"]
    accuracy = sum(guess.get((w, v), majority[w]) == d for w, v, d in test) / len(test)
    chance = sum(majority[w] == d for w, _v, d in test) / len(test)
    return accuracy, chance


@pytest.mark.parametrize("clue", sorted(DOMAIN_CLUES))
def test_no_clue_in_the_view_tells_a_subjects_domain_better_than_chance(clue):
    """A breadth floor may group subjects only by the hosts of their live rows' sources (preregistration 4): neither
    a name's spelling nor the order of births may carry the domain (worlds v2). Tolerance 0.1, about three standard
    errors of an accuracy over the roughly 200 test subjects."""
    accuracy, chance = domain_recovery(DOMAIN_CLUES[clue])
    assert accuracy <= chance + 0.1, (clue, accuracy, chance)


# Ways around the static rule (the second review's table); each must be found in the arm module.
CAUGHT = {
    "package attribute": "import neuroscifi.acceptance.cognition as cog\nW = cog.sleep_worlds.harness_world\n",
    "sys.modules": "import sys\nW = [m for k, m in sys.modules.items() if k.endswith('worlds')]\n",
    "a file through glob": "import glob\nT = [open(p).read() for p in glob.glob('**/*.py', recursive=True)]\n",
    "pathlib": "from pathlib import Path\nT = Path('x.py').read_text()\n",
    "subprocess": "import subprocess\nsubprocess.run(['python', '-c', 'pass'])\n",
    "a stack walk": "def f(frame):\n    return frame.f_back.f_locals\n",
    "inspect": "import inspect\nF = inspect.currentframe()\n",
    "a gc scan": "import gc\nW = [o for o in gc.get_objects() if isinstance(o, dict) and 'probes' in o]\n",
    "a string": "M = 'neuroscifi.acceptance.cognition.sleep_worlds'\n",
    "Run.world": "def act(run):\n    return run.world['subjects']\n",
    "getattr": "def f(m, name):\n    return getattr(m, name)\n",
    "__import__": "W = __import__('json')\n",
    "a closure": "def f(g):\n    return g.__closure__[0].cell_contents\n",
    # the third review's four
    "operator.attrgetter": "import operator\nfrom neuroscifi.acceptance import cognition\n"
                           "W = operator.attrgetter('sleep_' + 'worlds')(cognition)\n",
    "__builtins__": "M = __builtins__['__im' + 'port__']('json')\n",
    "a subclass walk": "S = ().__class__.__base__.__subclasses__()\n",
    "help": "help('modules')\n",
}


@pytest.fixture(scope="module")
def empty_tree(tmp_path_factory):
    """An empty neuroscifi package tree: the arm module's own code is checked without scanning the real package."""
    root = tmp_path_factory.mktemp("tree")
    folder = root
    for part in ("neuroscifi", "acceptance", "cognition"):
        folder = folder / part
        folder.mkdir()
        (folder / "__init__.py").write_text("")
    return root


@pytest.mark.parametrize("way", sorted(CAUGHT))
def test_the_static_rule_finds_each_way_around_it_in_the_arm_module(way, empty_tree):
    assert sw.generator_reach(CAUGHT[way], root=empty_tree), way


def test_the_static_rule_passes_plain_arm_code():
    assert sw.generator_reach("from . import cycles\n\n\ndef act(view, db):\n    \"\"\"Not sleep_worlds.\"\"\"\n"
                              "    return sorted(s['name'] for s in view['subjects'])\n") == []


def test_the_static_rule_follows_imports_strings_and_packages(tmp_path):
    assert sw.generator_reach("from . import sleep_worlds\n")
    assert sw.generator_reach("def f():\n    from .sleep_splits import SEEDS\n    return SEEDS\n")
    assert sw.generator_reach("import neuroscifi.acceptance.cognition.sleep_splits as s\n")
    assert sw.generator_reach("import importlib\nW = importlib.import_module('neuroscifi.acceptance.cognition'"
                              "'.sleep_worlds')\n")
    # through another module, and through a parent package's __init__ (a tree built for the test)
    cognition = tmp_path / "neuroscifi" / "acceptance" / "cognition"
    cognition.mkdir(parents=True)
    for folder in (tmp_path / "neuroscifi", tmp_path / "neuroscifi" / "acceptance"):
        (folder / "__init__.py").write_text("")
    (cognition / "__init__.py").write_text("")
    (cognition / "helper.py").write_text("from . import sleep_splits\n")
    (cognition / "clean.py").write_text("import json\n")
    reach = sw.generator_reach("from . import clean, helper\n", root=tmp_path)
    assert reach == ["neuroscifi.acceptance.cognition.sleep_arms -> neuroscifi.acceptance.cognition.helper imports "
                     "neuroscifi.acceptance.cognition.sleep_splits"]
    assert sw.generator_reach("from . import clean\n", root=tmp_path) == []
    # a helper module that names the generator in a string, or reaches it as a package attribute
    (cognition / "loader.py").write_text("import importlib\n\n\ndef load():\n    return importlib.import_module("
                                         "'neuroscifi.acceptance.cognition.sleep_worlds')\n")
    (cognition / "attr.py").write_text("from neuroscifi.acceptance import cognition as c\n\n\ndef load():\n"
                                       "    return c.sleep_worlds\n")
    for helper in ("loader", "attr"):
        assert sw.generator_reach(f"from . import {helper}\n", root=tmp_path), helper
    # what the rule cannot see in a helper (a name assembled at run time): left to the run-time counter and to code
    # review, and said so in the rule's docstring
    (cognition / "assembled.py").write_text("import importlib\n\n\ndef load():\n    return importlib.import_module("
                                            "'neuroscifi.acceptance.cognition.' + 'sleep_' + 'worlds')\n")
    assert sw.generator_reach("from . import assembled\n", root=tmp_path) == []
    assert "assembled at run time" in sw.generator_reach.__doc__ and "code review" in sw.generator_reach.__doc__
    (cognition / "__init__.py").write_text("from . import sleep_worlds\n")
    assert sw.generator_reach("x = 1\n", root=tmp_path)


def test_arm_code_and_the_vehicle_cannot_reach_the_generator():
    """Bites the day sleep_arms.py appears (and today if the vehicle imports the generator, since arms will import
    the vehicle)."""
    assert sw.generator_reach("from . import cycles\n") == []
    if ARMS.exists():
        assert sw.generator_reach(ARMS.read_text(encoding="utf-8")) == []


# ---- scoring ---------------------------------------------------------------------------------------------------------

def test_measures_read_truth_as_right_and_nothing_held_as_wrong(world):
    n = world["spec"]["cycles"]
    truth = truths(world)
    right = sw.measures(world, truth)
    assert right["links"] == "given"
    assert all(right[k] == 1.0 for k in ("PA", "D1", "D2", "D3", "SY", "GE", "GS", "BR", "MIN_D", "PA_late"))
    assert right["ST"] == 0.0 and right["GAP"] == 0.0
    links = {c: dict(world["links"]) for c in range(n + 1)}
    assert sw.measures(world, truth, links)["PA"] == 1.0
    none = {c: {} for c in range(n + 1)}
    empty = sw.measures(world, none, none)
    assert empty["PA"] == 0.0 and empty["ST"] == 0.0
    stale = {c: {name: v - 1 for name, v in truth[c].items()} for c in range(n + 1)}
    assert 0.0 < sw.measures(world, stale)["ST"] < 1.0
    matrix = sw.task_time_matrix(world, truth)
    assert len(matrix) == 1 + math.ceil(n / 2)
    assert stats.backward_transfer(matrix) == 0.0 and stats.forgetting(matrix) == 0.0


def test_probe_accuracy_follows_an_independent_count_cycle_by_cycle(world):
    """Each subject is held right only in its birth cycle, so most right answers in a cycle are the newest probes':
    a probe counted live one cycle late, or a dropped cycle, changes the series."""
    n = world["spec"]["cycles"]
    truth = truths(world)
    born = {s["name"]: s["born"] for s in world["subjects"]}
    held = {c: {k: v for k, v in truth[c].items() if born[k] == c} for c in range(n + 1)}
    expected = []
    for c in range(1, n + 1):
        live = [p for p in world["probes"] if c >= p["live_from"]]
        expected.append(sum(sw.answer(p, held[c], world["links"]) == p["truth"][c] for p in live) / len(live))
    got = sw.measures(world, held)
    assert len(got["series_PA"]) == n
    assert got["series_PA"] == pytest.approx(expected) and min(expected) > 0.0
    assert got["PA"] == pytest.approx(sum(expected) / n)
    late = list(sw.late_cycles(n))
    assert late == list(range(10, 15)) and list(sw.late_cycles(30)) == list(range(21, 31))
    assert got["PA_late"] == pytest.approx(sum(expected[c - 1] for c in late) / len(late))


def test_held_links_are_read_from_the_individual_not_the_generator(world):
    n = world["spec"]["cycles"]
    truth = truths(world)
    nothing = {c: {} for c in range(n + 1)}
    out = sw.measures(world, truth, nothing)
    assert out["links"] == "held" and out["D2"] == 0.0 and out["D3"] == 0.0 and out["PA"] < 1.0
    later = {c: (dict(world["links"]) if c >= 8 else {}) for c in range(n + 1)}
    assert 0.0 < sw.measures(world, truth, later)["D2"] < 1.0
    assert sw.held_link_share(world, nothing) == 0.0
    assert sw.held_link_share(world, {c: dict(world["links"]) for c in range(n + 1)}) == 1.0
    assert 0.0 < sw.held_link_share(world, later) < 1.0
    fallback = sw.measures(world, truth, nothing, kinds=sw.FALLBACK_KINDS)
    assert fallback["PA"] == 1.0 and fallback["D2"] is None and fallback["D3"] is None
    assert fallback["kinds"] == sorted(sw.FALLBACK_KINDS)


def test_a_missing_cycle_is_never_read_as_nothing_held(world):
    n = world["spec"]["cycles"]
    truth = truths(world)
    gap = {c: v for c, v in truth.items() if c != 7}
    for call in (lambda: sw.measures(world, gap), lambda: sw.measures(world, truth, {c: {} for c in range(n)}),
                 lambda: sw.task_time_matrix(world, {c: v for c, v in truth.items() if c != n}),
                 lambda: sw.epr(world, gap, {})):
        with pytest.raises(ValueError, match="missing"):
            call()


def test_the_descriptive_rates_on_hand_cases(world):
    n = world["spec"]["cycles"]
    truth = truths(world)
    s = next(x["name"] for x in world["subjects"] if x["born"] == 0 and not [c for c in x["changes"] if 2 <= c <= 6])
    late = {c: ({k: v for k, v in truth[c].items() if k != s} if c < 3 else truth[c]) for c in range(n + 1)}
    assert sw.epr(world, late, {3: [s]}) == 1.0
    assert sw.epr(world, late, {3: [s, None]}) == 0.5
    assert sw.epr(world, late, {}) is None
    brief = {c: ({k: v for k, v in truth[c].items() if k != s} if c < 3 or c == 4 else truth[c]) for c in range(n + 1)}
    assert sw.epr(world, brief, {3: [s]}) == 0.0                # right at 3, wrong again at 4: not durable
    assert sw.learning_efficiency(0.7, 0.5, 28, 14) == pytest.approx(0.1)
    assert sw.learning_efficiency(0.7, 0.5, 0, 14) is None
    nan = math.nan
    a = [[1.0, nan, nan], [0.9, 0.8, nan], [0.7, 0.6, None]]
    b = [[1.0, nan, nan], [0.9, 0.5, nan], [0.7, 0.6, None]]
    assert sw.forward_transfer_birth(a, b) == pytest.approx(0.3)


# ---- H1's procedure and Part 2's sizing ------------------------------------------------------------------------------

# The mcs modules are passed in: no module of src outside that package may import them.
judge_h1 = partial(sw.judge_h1, rule=rule)
instances_required = partial(sw.instances_required, stats=stats)


def cond(kind, estimate, lower, upper, margin, direction="higher"):
    return {"kind": kind, "estimate": estimate, "lower": lower, "upper": upper, "margin": margin,
            "direction": direction}


def h1_conditions(**change):
    out = {name: (cond("non_inferiority", 0.0, -0.01, 0.01, 0.02) if kind == "non_inferiority" else
                  cond("budget", 1.0, 0.9, 1.1, 1.25, "lower") if kind == "budget" else
                  cond("zero_tolerance", 0, 0, 0, 0, "lower"))
           for name, kind in sw.H1_CONDITIONS.items()}
    return out | change


def test_h1_is_judged_intact_degraded_inconclusive_or_void_and_never_supported():
    ok = {"XN": cond("control", 0.0, 0.0, 0.0, 0.0, "lower")}
    assert judge_h1(ok, h1_conditions())["outcome"] == "intact"
    loss = judge_h1(ok, h1_conditions(**{"NI-FG": cond("non_inferiority", 0.05, 0.03, 0.07, 0.02, "lower")}))
    assert (loss["outcome"], loss["decided_by"]) == ("degraded", ["NI-FG"])
    counter = judge_h1(ok, h1_conditions(**{"Z-ALLOW": cond("zero_tolerance", 1, 1, 1, 0, "lower")}))
    assert counter["outcome"] == "degraded"
    budget = judge_h1(ok, h1_conditions(**{"B-GROW": cond("budget", 1.5, 1.3, 1.7, 1.25, "lower")}))
    assert budget["outcome"] == "degraded"
    wide = judge_h1(ok, h1_conditions(**{"NI-PA": cond("non_inferiority", -0.01, -0.03, 0.01, 0.02)}))
    assert (wide["outcome"], wide["decided_by"]) == ("inconclusive", ["NI-PA"])
    failed = judge_h1({"XN": cond("control", 0.1, 0.1, 0.1, 0.0, "lower")}, h1_conditions())
    assert (failed["outcome"], failed["decided_by"]) == ("void", ["XN"])
    assert judge_h1({}, h1_conditions())["outcome"] == "void"
    with pytest.raises(ValueError):
        judge_h1(ok, {k: v for k, v in h1_conditions().items() if k != "Z-TRUTH"})
    with pytest.raises(ValueError):
        judge_h1(ok, h1_conditions(**{"NI-PA": cond("gain", 0.0, -0.01, 0.01, 0.02)}))
    assert "supported" not in sw.H1_OUTCOMES
    assert judge_h1(ok, h1_conditions())["rule_module"].endswith("acceptance/mcs/rule.py")
    with pytest.raises(ValueError, match="expected the module"):
        sw.judge_h1(ok, h1_conditions(), rule=stats)


def test_part_2_sizes_every_gating_condition_and_caps_n_at_the_ceiling():
    conditions = {"G-R": {"kind": "gain", "margin": 0.02}, "NI-FG": {"kind": "non_inferiority", "margin": 0.02}}
    out = instances_required(conditions, {"G-R": 0.0492, "NI-FG": 0.1045})
    assert out["need"] == {"G-R": 29, "NI-FG": 245}                    # 29 = the first registration's figure
    assert out["need"]["G-R"] == stats.instances_for_gain(0.02, 0.0492, 0.01)
    assert out["n"] == 200 and out["above_ceiling"] == ["NI-FG"]     # run at the ceiling, gates as registered
    assert out["power_at_n"]["NI-FG"] == pytest.approx(0.7267, abs=1e-4) and out["power_at_n"]["G-R"] > 0.99
    assert out["stats_module"].endswith("acceptance/mcs/stats.py")
    wider = instances_required(conditions | {"NI-PA": {"kind": "non_inferiority", "margin": 0.02}},
                               {"G-R": 0.0492, "NI-FG": 0.031, "NI-PA": 0.0492})
    assert wider["need"]["NI-PA"] == 56 and wider["need"]["NI-FG"] == 23
    assert wider["above_ceiling"] == [] and wider["n"] == 56
    odd = instances_required({"G": {"kind": "gain", "margin": 0.02}}, {"G": 0.0638})
    assert odd["need"]["G"] == 47 and odd["n"] == 48
    assert instances_required({"G": {"kind": "gain", "margin": 0.02}}, {"G": 0.0})["n"] == 30
    with pytest.raises(ValueError):
        instances_required(conditions, {"G-R": 0.05})
    with pytest.raises(ValueError, match="expected the module"):
        sw.instances_required(conditions, {"G-R": 0.0492, "NI-FG": 0.1045}, stats=rule)


# ---- the thresholds file and the ledger ------------------------------------------------------------------------------

def test_the_thresholds_file_is_pinned_and_quoted_by_the_preregistration():
    data = json.loads((EVIDENCE / "sleep_thresholds.json").read_text())
    digest = hashlib.sha256(canonical(data)).hexdigest()
    assert digest == THRESHOLDS_SHA256
    assert digest in PREREG.read_text()
    assert data["seed_sets"]["seeds_sha256"] == sleep_splits.seeds_digest()
    assert data["worlds"]["splits_sha256"] == SPLITS_SHA256
    assert data["worlds"]["generator_sha256"] == WORLDS_FILE_SHA256
    assert data["worlds"]["pilot_world_sha256"]["sl-dev-even/501"] == WORLD_SHA256
    assert data["primary_comparators"] == ["R", "E"]
    assert data["hypotheses"]["H2"]["comparators"] == {"E": {"role": "harm"}, "R": {"role": "gating"},
                                                       "S0": {"role": "gating"}}
    h1 = data["hypotheses"]["H1"]
    assert {k: v["kind"] for k, v in h1["conditions"].items()} == sw.H1_CONDITIONS
    assert h1["outcomes"] == list(sw.H1_OUTCOMES) and h1["judged_by"].startswith("sleep_worlds.judge_h1")
    for p in ("P-13", "P-14"):
        assert data["planted"][p]["comparators"] == {"E": {"role": "harm"}}
    assert (data["planted"]["P-13"]["must_end"], data["planted"]["P-14"]["must_end"]) == ("supported", "harmful")
    assert data["metrics"]["PA"]["fallback"]["link_floor"] == sw.LINK_FLOOR
    assert data["metrics"]["PA"]["fallback"]["kinds"] == list(sw.FALLBACK_KINDS)
    for name, s in data["seed_sets"].items():
        if name in sleep_splits.SEEDS:
            assert (s["first"], s["last"]) == (sleep_splits.SEEDS[name][0], sleep_splits.SEEDS[name][-1])
    sizing = data["statistics"]
    n = sizing["n"]
    assert stats.instances_for_gain(sizing["delta"], n["pilot_sd_PA"], sizing["alpha"]["first"]) == n["from_pilot"]
    assert (n["floor"], n["ceiling"]) == (30, 200) and "not_testable" not in n
    # the illustration of Part 2's rule is what instances_required gives on the second pilot's spreads
    pilot = json.loads((EVIDENCE / "sleep_pilot" / "sizing2.json").read_text())
    assert pilot["sizing"]["sd_used"] == n["pilot_sd_PA"]
    metric = {"G": "PA", "G-LATE": "PA_late", "NI-PA": "PA", "NI-FG": "FG", "NI-ST": "ST", "NI-MIND": "MIN_D",
              "NI-CAL": "brier"}
    margin = {"NI-MIND": 0.03, "NI-CAL": 0.01}
    for pair, shown in n["illustration"].items():
        if pair == "source":
            continue
        spreads = pilot["paired"][pair.replace("E", "shipped+idle", 1).replace("- R", "- round_robin")]
        out = instances_required({c: {"kind": "gain" if c.startswith("G") else "non_inferiority",
                                      "margin": margin.get(c, 0.02)} for c in shown["need"]},
                                 {c: spreads[metric[c]]["sd"] for c in shown["need"]})
        assert (out["need"], out["n"]) == (shown["need"], shown["n"]), pair


def test_the_ledger_is_well_formed_and_spends_no_held_out_set():
    ledger = json.loads((EVIDENCE / "sleep_seed_ledger.json").read_text())
    assert ledger["schema"] == "neuroscifi/sleep/seed_ledger/v1"
    assert ledger["seeds_sha256"] == sleep_splits.seeds_digest()
    assert set(ledger["sets"]) == set(sleep_splits.SEEDS)
    for name, s in ledger["sets"].items():
        assert (s["first"], s["last"]) == (sleep_splits.SEEDS[name][0], sleep_splits.SEEDS[name][-1])
        assert s["may_be_spent"] == (name in sleep_splits.HELD_OUT)
    for entry in ledger["entries"]:
        assert entry["event"] in ledger["events"] and entry["set"] in ledger["sets"]
        assert set(entry["seeds"]) <= set(sleep_splits.SEEDS[entry["set"]])
        assert not (entry["set"] in sleep_splits.HELD_OUT and entry["event"] in ("spend", "result"))
        if entry["event"] == "pilot_run":
            assert entry["set"] == "pilot"
            out = ROOT / entry["output"]
            assert hashlib.sha256(out.read_bytes()).hexdigest() == entry["output_sha256"]
    assert {"preregistration_sha256", "thresholds_sha256", "generator_sha256"} <= set(ledger["spend_fields"])
