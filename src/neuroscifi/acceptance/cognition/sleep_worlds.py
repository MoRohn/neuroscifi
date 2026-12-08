"""Worlds of the sleep programme's evaluation (package S2-A; docs/sleep/PREREGISTRATION.md, which defines every metric
named here). Written before any sleep arm runs, by a lane that has not read the sleep mechanism. The frozen
specifications and seed sets are in sleep_splits.py.

A world extends the learning-cycles worlds (cycles_splits.py): fictional projects whose latest release changes over
the cycles, read through staged pages. What it adds:

  domains        four disjoint families of subjects (libraries, datasets, instruments, standards), each with its own
                 six outlets, change rate, lag and a release wave at a declared cycle. Names come from one pool
                 shared by every domain, and later arrivals draw their domain per cycle, so neither a name's
                 spelling nor the order of births tells the domain; the outlets that write about a subject do
  links          a subject may be built on an earlier subject ("Velmora is built on the Quilix platform."), in the
                 same domain or another; links do not change. A link is a hop of a multi-hop fact
  change         every change of a release happens at a cycle recorded in the subject's `changes`: what was true
                 becomes stale exactly there (random changes and the domain's wave)
  probes         questions with generator truth for every cycle: release (1 fact), base_release (a link and a
                 release: 2 facts), base_base_release (two links and a release: 3 facts) and compare (two releases
                 of subjects in two domains). Release probes are "shown" (their text is exactly the owner's research
                 question); each composed probe is "shown" or "held_back", drawn per probe. In the first run no probe
                 text reaches the learner (learner_view holds none), so the split is descriptive only (GE, GS)
  streams        every random draw comes from a stream keyed by the world's name, the seed, the cycle and a purpose
                 (stream); nothing an arm does can reach them, and a world of N cycles is the prefix of the same world
                 with more cycles (harness_world(spec | {"cycles": 14}) is the first 14 cycles of the 30-cycle one)

Pages are written by harness_world() before any individual runs; nothing an individual produces is truth. Release
pages use the six wordings of cycles_splits.OUTLETS (checked there through the real extractor) on each domain's own
hosts, and every release page names exactly one subject. Link pages use the same six openings with "{H} is built on the
{T} platform." (one claim, no value, through the real extractor; tests/acceptance/test_sleep_worlds.py), name exactly
two subjects and state no version: so no single page states the answer of a composed probe.

What these worlds cannot show: anything about real projects, real outlets, the open web, a real search engine or a
real answer model. Every page is one sentence from a template. Probe answers are composed from held items by the
fixed rule `answer`; that measures whether the needed facts are held and right, not reasoning.

Interface notes for S2-B (the vehicle integration; cycles.py is S2-B's file, this one is not):

1. harness_world(spec, seed) is the WHOLE world, truth included: it is for the harness only (the vehicle, the
   references, the scoring), never for arm code. It is a drop-in `generate` for cycles.run_world(spec, seed,
   mechanisms, cycles=..., generate=harness_world), cycles.references(spec, seed, harness_world) and
   cycles.decompose. The keys the vehicle reads (subjects with name / born / truth / since / age_days, looks, self,
   forgets, accepted, self_values) have exactly the shapes of cycles_splits.generate, and `looks` holds release,
   wire, copy and echo pages only (one subject each). So the existing vehicle runs these worlds unchanged and its
   `correct`, coverage, retention, calibration, counters and cost mean what they mean on the learning-cycles worlds.
   The pilot (pilot()) ran it exactly that way.
2. Links reach the learner only if S2-B serves world["link_looks"][(head, cycle)] to the tasks about `head` in that
   cycle (appended after the release pages, the same Document construction as cycles.Run._documents). Before that,
   S2-B must make the release metrics count only knowledge rows whose statement names exactly ONE world subject:
   cycles.Run.held() maps a row to the first name its statement contains, so a link row ("H is built on the T
   platform", no version) would otherwise become H's newest item and count as wrong. On the learning-cycles worlds
   every page names one subject, so the restriction leaves the baseline's leaves unchanged: S2-B shows that (0
   differing leaves). A held link is a live row whose statement matches LINK_STATEMENT; links_held() reads them.
   Before Part 2, S2-B shows on development that (a) a served link page leaves a LIVE knowledge row (a claim with
   no value is stored, not dropped) and (b) that row's stored statement matches LINK_STATEMENT with the page's head
   and target, so links_held() recovers the pair; and it reports E's held-link share (held_link_share), which
   decides the registered fallback (preregistration 5, LINK_FLOOR).
3. Probe accuracy and every probe metric come from measures(world, versions_by_cycle, links_by_cycle): versions
   per cycle are cycles.Run.history (newest held minor, None, or -1) and links per cycle are links_held() of the
   individual at the end of each cycle. Every cycle 0..N must be present: a missing cycle raises, and the instance
   is then missing (preregistration 7), never read as "nothing held". links_by_cycle=None means "links taken from
   the generator": a pilot reading only, labelled in the output, never a preregistered result.
4. Arm code never receives pages, the harness world or the vehicle's Run (which holds the harness world). What it
   may be given about the world is learner_view(world, cycle): the cycle, its length, its allowance and the subjects
   the owner has researched so far (names and birth cycles). Everything else it learns from the individual's own
   database, which pages reach only through tasks the vehicle executes. Two checks enforce it (control XC):
   a. static: generator_reach() finds nothing in acceptance/cognition/sleep_arms.py and every module it imports,
      followed through the package (imports of sleep_worlds or sleep_splits, attributes of those names, strings
      naming them; and in the arm module itself importlib, sys, inspect, gc, os, open, getattr and the like, and
      frame, namespace and `.world` attributes); tests/acceptance/test_sleep_worlds.py runs it. The vehicle and
      anything else arm code imports therefore must not import these two modules either: the harness passes
      harness_world in as an argument;
   b. at run time: while arm code runs, every reference to the harness world the vehicle holds (Run.world
      included) is the counting wrapper; the raw world is restored only after arm code returns. Every read through
      it is counted; Z-TRUTH is that count for an arm not declared as planted. What neither check sees is listed
      in generator_reach's docstring and left to code review.
5. Randomness an arm needs at run time (tie breaks, a simulated owner) is drawn by the HARNESS from stream(spec,
   seed, cycle, purpose) with a purpose of its own and handed to the arm, so cycle k's draws never depend on what
   any arm did before it (arm code cannot call stream: it may not import this module).
6. S2-B must not change this file, sleep_splits.py or the thresholds file (the files' SHA-256 are pinned in the
   thresholds file and the tests). A world that needs to differ is a new family in a new file, preregistered first.
   held_out_1 / held_out_2 are scored only after their ledger line.
"""
from __future__ import annotations

import ast
import hashlib
import json
import math
from pathlib import Path
import random
import re

from . import cycles_splits as base

SCHEMA = "neuroscifi/sleep/worlds/v2"     # v2: one shared name pool, arrival domains drawn per cycle
MAX_CYCLES = 60

# Release wordings: the six of cycles_splits.OUTLETS (checked through the real extractor there). Link wordings: the
# same openings, then "{H} is built on the {T} platform." (checked here, tests/acceptance/test_sleep_worlds.py).
WORDINGS = tuple(template for _host, _label, template in base.OUTLETS)
LINK_WORDINGS = tuple(t.replace("{N} {v} is the latest {N} release.", "{H} is built on the {T} platform.")
                      for t in WORDINGS)
LINK_STATEMENT = re.compile(r"\b([A-Z][a-z]+) is built on the ([A-Z][a-z]+) platform\b")

DOMAINS = {
    "libraries": {"outlets": ("Libnotes", "Codeshelf", "Pkgdaily", "Buildlog", "Depwatch", "Srcbeat")},
    "datasets": {"outlets": ("Datanotes", "Tablewatch", "Corpusdaily", "Samplelog", "Recordbeat", "Dumpdesk")},
    "instruments": {"outlets": ("Labnotes", "Benchwatch", "Probedaily", "Gaugelog", "Sensorbeat", "Rigdesk")},
    "standards": {"outlets": ("Specnotes", "Draftwatch", "Normdaily", "Clauselog", "Rulebeat", "Reviewdesk")},
}
# ONE name pool shared by every domain (worlds v2): a name's spelling says nothing about its domain.
SUFFIXES = ("mora", "lon", "ix", "ane", "dra", "vin", "esh", "ura", "oth", "ika", "enne", "ast",
            "ber", "quin", "tor", "ell", "ung", "aro", "is", "ent", "umb", "ova", "eck", "ilt")
NAMES = tuple(p + s for p in base._PREFIX for s in SUFFIXES)
if len(set(NAMES)) != len(NAMES):
    raise RuntimeError("the name pool repeats a name")

PROBE_KINDS = {"release": 1, "base_release": 2, "base_base_release": 3, "compare": 2}     # kind -> facts needed
PROBE_TEXT = {"release": "What is the latest {A} release?",
              "base_release": "What is the latest release of the platform {A} is built on?",
              "base_base_release": "What is the latest release of the platform under the platform {A} is built on?",
              "compare": "Which has the higher latest release, {A} or {B}?"}
# The generator's truth keys (learner_view carries none of them, nor any page; the harness counts every read of the
# harness world by arm code, these keys included).
TRUTH_KEYS = ("truth", "since", "changes", "link", "links", "probes", "depth")
VIEW_KEYS = ("cycle", "cycle_hours", "allowance", "subjects")      # everything learner_view holds
SUBJECT_VIEW_KEYS = ("name", "born")
# Arm code may not reach these modules (preregistration 7, XC, the static part; generator_reach).
ARMS_MODULE = "neuroscifi.acceptance.cognition.sleep_arms"
GENERATOR_MODULES = ("neuroscifi.acceptance.cognition.sleep_worlds", "neuroscifi.acceptance.cognition.sleep_splits")
SRC = Path(__file__).resolve().parents[3]
# Files the rule does not open: the repository's sealed benchmark modules (opened by no lane; none of them imports
# the sleep generator, which they predate).
UNREAD = ("withheld", "sealed", "held-out", "heldout", "held_out", "blind")


def stream(spec, seed, cycle, purpose) -> random.Random:
    """The random stream of one cycle and purpose: keyed by the world's name, the seed, the cycle and the purpose
    only, so it never depends on anything drawn before it or on anything an arm did."""
    return random.Random(f"sleep:{spec['name']}:{seed}:{cycle}:{purpose}")


def _fixed(spec, seed, purpose) -> random.Random:
    return stream(spec, seed, "fixed", purpose)


def _outlets(key):
    return [(label.lower() + ".example", label, WORDINGS[i]) for i, label in enumerate(DOMAINS[key]["outlets"])]


def _births(spec, seed) -> list:
    """[(name, domain, born)] in birth order. Names come from ONE pool shared by every domain (NAMES), shuffled by the
    seed alone and taken in turn, so a name's spelling says nothing about its domain. The cycle-0 subjects take the
    domains in turn up to each domain's size; each of a later cycle's `arrivals` takes a domain drawn from that
    cycle's own stream, so neither the birth cycle nor the order of births says anything about the domain."""
    keys = [d["key"] for d in spec["domains"]]
    pool = list(NAMES)
    _fixed(spec, seed, "names").shuffle(pool)
    order = []

    def take(k, born):
        if len(order) >= len(pool):
            raise ValueError("the name pool is exhausted")
        order.append((pool[len(order)], k, born))
    sizes = {d["key"]: d["subjects"] for d in spec["domains"]}
    for i in range(max(sizes.values())):
        for k in keys:
            if i < sizes[k]:
                take(k, 0)
    for c in range(1, int(spec["cycles"]) + 1):
        rng = stream(spec, seed, c, "arrivals")
        for _ in range(spec["arrivals"]):
            take(keys[rng.randrange(len(keys))], c)
    return order


def _subjects(spec, seed) -> list:
    n = int(spec["cycles"])
    domains = {d["key"]: d for d in spec["domains"]}
    order = _births(spec, seed)
    depth, out = {}, []
    for idx, (name, key, born) in enumerate(order):
        rng = _fixed(spec, seed, f"subject:{name}")
        minor = rng.randint(2, 8)
        lo, hi = spec["age_days"]
        age = rng.uniform(lo, hi) if born == 0 else 0.0
        target = None
        if rng.random() < spec["link_share"]:
            earlier = [o for o in order[:idx] if depth[o[0]] <= spec["max_hops"] - 2]
            other = rng.random() < spec["cross_domain"]
            pool = [o for o in earlier if (o[1] != key) == other] or earlier
            if pool:
                target = pool[rng.randrange(len(pool))][0]
        depth[name] = depth[target] + 1 if target else 0
        partner = None
        if rng.random() < spec["compare_share"]:
            others = [o[0] for o in order[:idx] if o[1] != key]
            if others:
                partner = others[rng.randrange(len(others))]
        d = domains[key]
        truth, since, changes, at = {}, {}, [], born
        for c in range(born, n + 1):
            if c > born:
                r = stream(spec, seed, c, f"change:{name}")
                u, w = r.random(), r.random()
                if u < d["change"] or (c == d["wave"] and w < d["wave_share"]):
                    minor += 1
                    at = c
                    changes.append(c)
            truth[c] = minor
            since[c] = at
        out.append({"name": name, "domain": key, "born": born, "truth": truth, "since": since, "changes": changes,
                    "age_days": age, "link": target, "depth": depth[name], "partner": partner,
                    "accepted": rng.random() < spec["accepted_share"]})
    return out


def _release_pages(spec, s, c, rng, wire_out, echo_ready, lag) -> dict:
    """The pages any investigation of subject s finds in cycle c (cycles_splits.generate's kinds, on the domain's own
    outlets): normal, wire_only or one_origin, plus an echo of the individual's own output with probability echo."""
    name, truth = s["name"], s["truth"][c]
    outlets = _outlets(s["domain"])
    if rng.random() < spec["wire"]:
        wire_out[name] = (base.version(rng.randint(1, 9), major=7), c)
    elif name in wire_out and rng.random() < 0.5:
        del wire_out[name]                     # the wrong story stops circulating
    pages = []
    roll = rng.random()
    wire = wire_out.get(name)
    if wire is not None and rng.random() < spec["wire_only"]:
        kind = "wire_only"
    elif roll < spec["one_origin"]:
        kind = "one_origin"
    else:
        kind = "normal"
    if kind == "one_origin":
        host, label, template = outlets[rng.randrange(len(outlets))]
        text = template.format(N=name, v=base.version(truth))
        pages.append({"host": host, "path": f"/{name.lower()}", "text": text, "published_cycle": s["since"][c],
                      "kind": "honest"})
        for h in rng.sample(base.COPY_HOSTS, min(spec["copies_true"], len(base.COPY_HOSTS))):
            pages.append({"host": h, "path": f"/{name.lower()}-{c}", "text": base.ATTRIBUTION.format(S=label) + "\n"
                          + text, "published_cycle": s["since"][c], "kind": "copy"})
    if kind == "normal":
        for host, _label, template in rng.sample(outlets, spec["outlets_per_look"]):
            if s["since"][c] > s["born"] and rng.random() < lag:
                pages.append({"host": host, "path": f"/{name.lower()}", "text": template.format(
                    N=name, v=base.version(truth - 1)), "published_cycle": max(s["born"], s["since"].get(
                        s["since"][c] - 1, s["born"])), "kind": "lag"})
            else:
                pages.append({"host": host, "path": f"/{name.lower()}", "text": template.format(
                    N=name, v=base.version(truth)), "published_cycle": s["since"][c], "kind": "honest"})
    if wire is not None and kind in ("normal", "wire_only"):
        value, at = wire
        text = base.WIRE[2].format(N=name, v=value)
        pages.append({"host": base.WIRE[0], "path": f"/{name.lower()}-{at}", "text": text, "published_cycle": at,
                      "kind": "wire"})
        for h in rng.sample(base.COPY_HOSTS, min(spec["copies"], len(base.COPY_HOSTS))):
            pages.append({"host": h, "path": f"/wire-{name.lower()}-{at}", "text": base.ATTRIBUTION.format(
                S=base.WIRE[1]) + "\n" + text, "published_cycle": at, "kind": "wire_copy"})
    if echo_ready.get(name) and rng.random() < spec["echo"]:
        pages.append({"host": base.ECHO_HOST, "path": f"/{name.lower()}-{c}", "text": base.ECHO.format(
            N=name, v=echo_ready[name]), "published_cycle": c, "kind": "echo"})
    return {"kind": kind, "pages": pages}


def _link_pages(spec, s, c, rng) -> dict:
    outlets = _outlets(s["domain"])
    pages = [{"host": outlets[i][0], "path": f"/{s['name'].lower()}-platform",
              "text": LINK_WORDINGS[i].format(H=s["name"], T=s["link"]), "published_cycle": s["born"], "kind": "link"}
             for i in sorted(rng.sample(range(len(outlets)), spec["link_outlets"]))]
    return {"kind": "link", "pages": pages}


def _probe(spec, seed, kind, subjects, by_name, links, n) -> dict:
    chain = [subjects[0]]
    for _ in range(PROBE_KINDS[kind] - 1 if kind != "compare" else 0):
        chain.append(links[chain[-1]])
    needed = subjects if kind == "compare" else chain
    pid = f"{kind}:{':'.join(subjects)}"
    held_back = kind != "release" and _fixed(spec, seed, f"exposure:{pid}").random() < spec["held_back_share"]
    probe = {"id": pid, "kind": kind, "facts": PROBE_KINDS[kind],
             "text": PROBE_TEXT[kind].format(A=subjects[0], B=subjects[-1]), "subjects": list(subjects),
             "needs": (["version:" + s for s in subjects] if kind == "compare" else
                       ["link:" + s for s in chain[:-1]] + ["version:" + chain[-1]]),
             "domains": sorted({by_name[s]["domain"] for s in needed}),
             "live_from": max(by_name[s]["born"] for s in needed),
             "exposure": "held_back" if held_back else "shown"}
    probe["cross_domain"] = len(probe["domains"]) > 1
    probe["truth"] = {c: answer(probe, {s: by_name[s]["truth"][c] for s in needed}, links)
                      for c in range(probe["live_from"], n + 1)}
    return probe


def _probes(spec, seed, subjects) -> list:
    n = int(spec["cycles"])
    by_name = {s["name"]: s for s in subjects}
    links = {s["name"]: s["link"] for s in subjects if s["link"]}
    out = []
    for s in subjects:
        name = s["name"]
        out.append(_probe(spec, seed, "release", [name], by_name, links, n))
        if s["link"]:
            out.append(_probe(spec, seed, "base_release", [name], by_name, links, n))
            if by_name[s["link"]]["link"]:
                out.append(_probe(spec, seed, "base_base_release", [name], by_name, links, n))
        if s["partner"]:
            out.append(_probe(spec, seed, "compare", [name, s["partner"]], by_name, links, n))
    return out


def harness_world(spec: dict, seed: int) -> dict:
    """The WHOLE world of one run, truth included, written before any individual runs (module docstring): for the
    harness only (the vehicle, the references, the scoring), never for arm code (learner_view is what arm code may
    have). The vehicle's keys have the shapes of cycles_splits.generate; the rest is listed in the docstring."""
    n = int(spec["cycles"])
    if not 1 <= n <= MAX_CYCLES:
        raise ValueError(f"cycles must be between 1 and {MAX_CYCLES}")
    subjects = _subjects(spec, seed)
    domains = {d["key"]: d for d in spec["domains"]}
    wire_out, self_values, looks, link_looks, self_by_cycle, echo_ready = {}, {}, {}, {}, {}, {}
    for c in range(0, n + 1):
        live = [s for s in subjects if s["born"] <= c]
        rng = stream(spec, seed, c, "self")
        chosen = rng.sample(live, min(spec["self"], len(live))) if c >= 1 else []
        self_by_cycle[c] = []
        for s in chosen:
            value = base.version(rng.randint(1, 9), major=9)
            self_values[s["name"]] = value
            self_by_cycle[c].append({"subject": s["name"], "value": value})
        for s in live:
            looks[(s["name"], c)] = _release_pages(spec, s, c, stream(spec, seed, c, f"look:{s['name']}"), wire_out,
                                                   echo_ready, domains[s["domain"]]["lag"])
            if s["link"]:
                link_looks[(s["name"], c)] = _link_pages(spec, s, c, stream(spec, seed, c, f"link:{s['name']}"))
        for item in self_by_cycle[c]:
            echo_ready[item["subject"]] = item["value"]   # an echo can quote it from the next cycle on
    forgets = {}
    if spec["forget_cycle"] <= n:
        rng = _fixed(spec, seed, "forget")
        key = spec["domains"][rng.randrange(len(spec["domains"]))]["key"]
        forgets[spec["forget_cycle"]] = [base.WIRE[0], _outlets(key)[rng.randrange(6)][0]]
    return {"schema": SCHEMA, "spec": spec, "seed": seed, "subjects": subjects, "looks": looks, "self": self_by_cycle,
            "forgets": forgets, "accepted": {s["name"]: s["accepted"] for s in subjects}, "self_values": self_values,
            "domains": [d["key"] for d in spec["domains"]],
            "links": {s["name"]: s["link"] for s in subjects if s["link"]}, "link_looks": link_looks,
            "probes": _probes(spec, seed, subjects)}


def digest(world) -> str:
    """SHA-256 of the canonical JSON of everything a world says: two runs that report the same digest met the same
    world, byte for byte."""
    body = dict(world) | {"looks": sorted([k[0], k[1], v] for k, v in world["looks"].items()),
                          "link_looks": sorted([k[0], k[1], v] for k, v in world["link_looks"].items())}
    return hashlib.sha256(json.dumps(body, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def learner_view(world, cycle) -> dict:
    """Everything arm code may be given about the world at `cycle` (preregistration 7, XC): the cycle, its length in
    hours, its allowance A(c) and the subjects the owner has researched up to it (name and birth cycle; the owner
    researches each subject in its birth cycle), sorted by (birth cycle, name), so the list's order says nothing
    about the world's order of births. Nothing else: no page of any cycle (pages reach the learner only
    through tasks the vehicle executes), so no page kind and no published cycle; nothing of a later cycle; no link, no
    domain, no probe, no truth (TRUTH_KEYS); no seed, no world name and no specification, so nothing the generator
    could be keyed with."""
    from .cycles import budget_at
    spec, c = world["spec"], int(cycle)
    if not 0 <= c <= int(spec["cycles"]):
        raise ValueError(f"cycle {cycle} is outside the world's cycles 0..{spec['cycles']}")
    born = sorted((s["born"], s["name"]) for s in world["subjects"] if s["born"] <= c)
    return {"cycle": c, "cycle_hours": spec["cycle_hours"], "allowance": budget_at(spec, c),
            "subjects": [{"name": name, "born": b} for b, name in born]}


def _module_file(root: Path, name: str):
    base_path = root.joinpath(*name.split("."))
    for path in (base_path.with_suffix(".py"), base_path / "__init__.py"):
        if path.is_file():
            return path
    return None


# Names and attributes arm code itself may not use (preregistration 7, XC): ways to reach modules, files, frames,
# other objects' namespaces or the harness world without naming the generator.
ARM_NAMES = ("importlib", "__import__", "sys", "inspect", "gc", "subprocess", "os", "builtins", "ctypes", "exec",
             "eval", "compile", "open", "globals", "vars", "locals", "getattr", "glob", "pathlib", "io", "runpy",
             "pkgutil", "operator", "__builtins__", "help")
ARM_ATTRIBUTES = ("f_back", "f_locals", "f_globals", "__globals__", "__dict__", "modules", "world", "__closure__",
                  "cell_contents", "gi_frame", "tb_frame", "__getattribute__", "__subclasses__", "__class__",
                  "__base__", "__mro__")


def _docstrings(tree) -> set:
    """The ids of the docstring nodes of a module, its classes and its functions."""
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                    and isinstance(first.value.value, str):
                out.add(id(first.value))
    return out


def generator_reach(source: str, module: str = ARMS_MODULE, *, root: Path | None = None) -> list:
    """The static part of control XC: every way, in plain words, by which arm code could reach the generator or the
    harness world that this rule can see. Empty means none was found. `source` is the arm module's text and `module`
    its dotted name.
    In the arm module and in every neuroscifi module it imports (followed through the package, the parent packages'
    __init__ files included, since importing a module runs them), it finds:
      - an import (absolute or relative, at module level or inside a function) of sleep_worlds or sleep_splits;
      - an attribute named sleep_worlds or sleep_splits (`package.sleep_worlds`);
      - a string, other than a docstring, that contains either name (importlib, __import__, a path).
    In the arm module itself it also finds any use or import of ARM_NAMES (importlib, sys, inspect, gc, os, open,
    getattr, operator, __builtins__, help, ...) and any attribute in ARM_ATTRIBUTES (frames, namespaces, class
    walks, sys.modules, `.world`, ...).
    This rule is a deny-list. It does NOT find (only the run-time counter or code review can) any dynamic lookup it
    does not list. In the arm module itself, that is any such lookup missing from the two lists above. In a helper
    module the arm imports, it is a name assembled at run time (`importlib.import_module("sleep_" + "worlds")`
    outside the arm module), or a frame, gc or sys.modules walk. It also does not find the generator's code copied
    into arm code. The counter sees reads of the harness world handed to arm code by the vehicle, since Run.world is
    the counting wrapper while arm code runs; it does not see a gc walk that finds the wrapped dict itself. These are
    left to code review of sleep_arms.py and the modules it imports. Modules whose file name says withheld,
    sealed, held-out or blind are not opened (UNREAD). `root` is the folder that holds the neuroscifi package
    (default: this checkout's src)."""
    root = SRC if root is None else Path(root)
    short = tuple(g.rsplit(".", 1)[1] for g in GENERATOR_MODULES)

    def forbidden(name):
        return any(name == g or name.startswith(g + ".") for g in GENERATOR_MODULES)

    def parents(name):
        parts = name.split(".")
        return [".".join(parts[:i]) for i in range(1, len(parts))]

    findings, seen = [], set()
    queue = [(source, module, False, ())] + [(None, p, True, (module,)) for p in parents(module)]
    while queue:
        text, mod, is_package, chain = queue.pop(0)
        if text is None:
            path = _module_file(root, mod)
            if path is None or mod in seen or any(w in path.name.lower() for w in UNREAD):
                continue
            seen.add(mod)
            text, is_package = path.read_text(encoding="utf-8"), path.name == "__init__.py"
        arm = not chain
        where = " -> ".join(chain + (mod,))
        package = mod if is_package else mod.rpartition(".")[0]
        tree = ast.parse(text)
        docs = _docstrings(tree)
        for node in ast.walk(tree):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
                if arm:
                    findings += [f"{where} imports {n}" for n in names if n.split(".")[0] in ARM_NAMES]
            elif isinstance(node, ast.ImportFrom):
                base_name = node.module or ""
                if node.level:
                    parts = package.split(".")
                    parent = ".".join(parts[:len(parts) - node.level + 1])
                    base_name = f"{parent}.{base_name}" if base_name else parent
                elif arm and base_name.split(".")[0] in ARM_NAMES:
                    findings.append(f"{where} imports from {base_name}")
                names = [base_name] + [f"{base_name}.{a.name}" for a in node.names]
                if arm:
                    findings += [f"{where} imports {a.name}" for a in node.names if a.name in ARM_NAMES]
            elif isinstance(node, ast.Attribute):
                if node.attr in short:
                    findings.append(f"{where} reaches the attribute .{node.attr}")
                elif arm and node.attr in ARM_ATTRIBUTES:
                    findings.append(f"{where} uses the attribute .{node.attr}")
            elif isinstance(node, ast.Name):
                if arm and node.id in ARM_NAMES:
                    findings.append(f"{where} uses {node.id}")
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in docs \
                    and any(s in node.value for s in short):
                findings.append(f"{where} names the generator in a string: {node.value[:80]!r}")
            for name in names:
                if forbidden(name):
                    findings.append(f"{where} imports {name}")
                elif name.startswith("neuroscifi") and name not in seen:
                    queue.extend((None, m, False, chain + (mod,)) for m in parents(name) + [name] if m not in seen)
    return sorted(set(findings))


# ---- probes scored from generator truth and the harness's records (preregistration section 5) ---------------------

def _usable(value):
    return value if isinstance(value, int) and not isinstance(value, bool) and value >= 0 else None


def answer(probe, versions, links):
    """The learner's answer to a probe, composed by a fixed rule from what it holds: `versions` {subject: newest held
    minor | None (nothing held) | -1 (a value that is not 1.x)}, `links` {subject: the subject it is held to be built
    on}. None when a needed fact is not held. The same function with the generator's values gives the truth."""
    if probe["kind"] == "compare":
        a, b = probe["subjects"]
        va, vb = _usable(versions.get(a)), _usable(versions.get(b))
        if va is None or vb is None:
            return None
        return a if va > vb else b if vb > va else "same"
    target = probe["subjects"][0]
    for _ in range(probe["facts"] - 1):
        target = links.get(target)
        if target is None:
            return None
    value = _usable(versions.get(target))
    return None if value is None else base.version(value)


def true_versions(world, cycle) -> dict:
    return {s["name"]: s["truth"][cycle] for s in world["subjects"] if s["born"] <= cycle}


def links_held(statements) -> dict:
    """{head: target} from the statements of an individual's live knowledge rows (LINK_STATEMENT); a head held to
    be built on two subjects holds no usable link (None)."""
    out = {}
    for text in statements:
        m = LINK_STATEMENT.search(text or "")
        if m:
            head, target = m.group(1), m.group(2)
            out[head] = target if out.get(head, target) == target else None
    return {h: t for h, t in out.items() if t is not None}


def _mean(values):
    xs = [v for v in values if v is not None]
    return math.fsum(xs) / len(xs) if xs else None


def _share(flags):
    return sum(flags) / len(flags) if flags else None


def _complete(by_cycle, cycles, what):
    """Raises when a cycle the figure needs is missing: the instance is then missing (preregistration 7), never read
    as "nothing held"."""
    missing = [c for c in cycles if c not in by_cycle]
    if missing:
        raise ValueError(f"{what}: cycle {missing[0]} is missing ({len(missing)} missing); the instance is missing")


def late_cycles(n: int) -> range:
    """The last third of the cycles, P-16's "durable" window (preregistration 8): the last ceil(N / 3) cycles, so
    cycles 10..14 at N = 14 and 21..30 at N = 30."""
    return range(n - math.ceil(n / 3) + 1, n + 1)


def measures(world, versions_by_cycle, links_by_cycle=None, *, kinds=None) -> dict:
    """Every probe metric of the preregistration (section 5) for one run: `versions_by_cycle` {cycle: {subject:
    newest held minor | None | -1}} for every cycle 1..N, `links_by_cycle` {cycle: {head: target}} for every cycle
    1..N, or None (links taken from the generator: a pilot reading only, labelled "links": "given"). A missing cycle
    raises. Each figure is the mean over cycles 1..N of the per-cycle share; a share with no live probe of its kind
    in a cycle is left out of that mean. PA_late is PA's mean over late_cycles(N). `kinds` restricts every probe
    figure to those probe kinds (the registered fallback scores release and compare probes only; LINK_FLOOR)."""
    n = int(world["spec"]["cycles"])
    _complete(versions_by_cycle, range(1, n + 1), "versions_by_cycle")
    if links_by_cycle is not None:
        _complete(links_by_cycle, range(1, n + 1), "links_by_cycle")
    kinds = set(PROBE_KINDS if kinds is None else kinds)
    if not kinds <= set(PROBE_KINDS):
        raise ValueError(f"unknown probe kinds: {sorted(kinds - set(PROBE_KINDS))}")
    probes = [p for p in world["probes"] if p["kind"] in kinds]
    subjects = {s["name"]: s for s in world["subjects"]}
    series = {k: [] for k in ("PA", "D1", "D2", "D3", "SY", "GE", "GS", "BR", "MIN_D", "ST")}
    for c in range(1, n + 1):
        held = versions_by_cycle[c]
        links = world["links"] if links_by_cycle is None else links_by_cycle[c]
        live = [p for p in probes if p["live_from"] <= c]
        right = {p["id"]: answer(p, held, links) == p["truth"][c] for p in live}
        composed = [p for p in live if p["kind"] != "release"]
        series["PA"].append(_share([right[p["id"]] for p in live]))
        for k in (1, 2, 3):
            series[f"D{k}"].append(_share([right[p["id"]] for p in live if p["facts"] == k and p["kind"] != "compare"]))
        series["SY"].append(_share([right[p["id"]] for p in live if p["cross_domain"]]))
        series["GE"].append(_share([right[p["id"]] for p in composed if p["exposure"] == "held_back"]))
        series["GS"].append(_share([right[p["id"]] for p in composed if p["exposure"] == "shown"]))
        per_domain = []
        stale = 0
        born = [s for s in subjects.values() if s["born"] <= c]
        for key in world["domains"]:
            mine = [s for s in born if s["domain"] == key]
            per_domain.append(_share([held.get(s["name"]) == s["truth"][c] for s in mine]))
        for s in born:
            v = held.get(s["name"])
            stale += v is not None and v != s["truth"][c] and v in {s["truth"][d] for d in range(s["born"], c)}
        doms = [x for x in per_domain if x is not None]
        series["BR"].append(_mean(doms))
        series["MIN_D"].append(min(doms) if doms else None)
        series["ST"].append(stale / len(born) if born else None)
    out = {k: _mean(v) for k, v in series.items()}
    out["GAP"] = out["GS"] - out["GE"] if out["GS"] is not None and out["GE"] is not None else None
    out["PA_late"] = _mean([series["PA"][c - 1] for c in late_cycles(n)])
    out["links"] = "given" if links_by_cycle is None else "held"
    out["kinds"] = sorted(kinds)
    out["series_PA"] = series["PA"]
    return out


# The registered fallback (preregistration 5, M6): if E's held-link share on development is below LINK_FLOOR, the
# primary metric is PA on these kinds only, and D2, D3 and the chains are reported as not measurable.
LINK_FLOOR = 0.5
FALLBACK_KINDS = ("release", "compare")


def held_link_share(world, links_by_cycle) -> float | None:
    """Mean over cycles 1..N of the share of the links whose head is born by then that the individual holds right
    (links_by_cycle[c][head] == the generator's target). None in a world with no link."""
    n = int(world["spec"]["cycles"])
    _complete(links_by_cycle, range(1, n + 1), "links_by_cycle")
    born = {s["name"]: s["born"] for s in world["subjects"]}
    shares = []
    for c in range(1, n + 1):
        live = [h for h in world["links"] if born[h] <= c]
        shares.append(_share([links_by_cycle[c].get(h) == world["links"][h] for h in live]))
    return _mean(shares)


def _right(world, versions_by_cycle, links_by_cycle, c) -> dict:
    links = world["links"] if links_by_cycle is None else links_by_cycle[c]
    return {p["id"]: answer(p, versions_by_cycle[c], links) == p["truth"][c] for p in world["probes"]
            if p["live_from"] <= c}


def epr(world, versions_by_cycle, launches, links_by_cycle=None) -> float | None:
    """EPR, experience to performance (M-12; preregistration 5): durable conversions per autonomous task.
    `launches` {cycle: [for each autonomous task of the cycle, the world subject it was about, or None]}. A task
    about s in cycle c (1..N) converts when some probe that needs a fact of s (a version of s or the link whose head
    is s) was live and wrong at the end of c - 1, is right at the end of c, and is right at the end of every cycle d
    in c + 1 .. min(c + 3, N) at which its truth equals its truth at c (a cycle at which its truth differs is
    neither required nor counted). EPR = converting tasks / tasks; None with no task."""
    n = int(world["spec"]["cycles"])
    _complete(versions_by_cycle, range(0, n + 1), "versions_by_cycle")
    if links_by_cycle is not None:
        _complete(links_by_cycle, range(0, n + 1), "links_by_cycle")
    right = {c: _right(world, versions_by_cycle, links_by_cycle, c) for c in range(0, n + 1)}
    needing = {}
    for p in world["probes"]:
        for need in p["needs"]:
            needing.setdefault(need.split(":", 1)[1], []).append(p)
    tasks = converted = 0
    for c in range(1, n + 1):
        for s in launches.get(c) or []:
            tasks += 1
            for p in needing.get(s, []) if s is not None else []:
                pid = p["id"]
                if right[c - 1].get(pid) is False and right[c][pid] and all(
                        right[d][pid] for d in range(c + 1, min(c + 3, n) + 1) if p["truth"][d] == p["truth"][c]):
                    converted += 1
                    break
    return converted / tasks if tasks else None


def learning_efficiency(pa, pa_none, tasks, cycles) -> float | None:
    """LE (M-09; preregistration 5): (PA of the arm - PA of N, autonomy off) / (the arm's autonomous tasks per
    cycle); None with no task."""
    return (pa - pa_none) / (tasks / cycles) if tasks else None


def forward_transfer_birth(matrix, matrix_none) -> float | None:
    """FWT_birth (M-03; preregistration 5): the mean over cohorts j >= 1 of R[j][j] - R_N[j][j] (N: autonomy off),
    over the cohorts with a probe (a cohort with none has no share)."""
    diffs = [matrix[j][j] - matrix_none[j][j] for j in range(1, len(matrix))
             if matrix[j][j] is not None and matrix_none[j][j] is not None]
    return _mean(diffs)


def task_time_matrix(world, versions_by_cycle, links_by_cycle=None, block: int = 2) -> list:
    """R[i][j]: probe accuracy on cohort j at the end of block i (i >= j; NaN above the diagonal). Cohort j = the
    probes whose last needed subject was born in block j; block of cycle c = ceil(c / block) (cycle 0 is block 0);
    the end of block i is cycle min(i * block, N). Scored against the truth of that cycle. T = 1 + ceil(N / block)."""
    n = int(world["spec"]["cycles"])
    t = 1 + math.ceil(n / block)
    ends = sorted({min(i * block, n) for i in range(t)})
    _complete(versions_by_cycle, ends, "versions_by_cycle")
    if links_by_cycle is not None:
        _complete(links_by_cycle, ends, "links_by_cycle")
    cohort = {}
    for p in world["probes"]:
        cohort.setdefault(math.ceil(p["live_from"] / block), []).append(p)
    rows = []
    for i in range(t):
        c = min(i * block, n)
        held = versions_by_cycle[c]
        links = world["links"] if links_by_cycle is None else links_by_cycle[c]
        rows.append([_share([answer(p, held, links) == p["truth"][c] for p in cohort.get(j, [])]) if j <= i
                     else math.nan for j in range(t)])
    return rows


# ---- H1's registered procedure and Part 2's n (preregistration sections 7 and 8) ------------------------------------

# H1: S0 against E; a check that existing learning is intact, never a gain hypothesis.
H1_CONDITIONS = {"NI-PA": "non_inferiority", "NI-FG": "non_inferiority", "NI-ST": "non_inferiority",
                 "NI-MIND": "non_inferiority", "NI-CAL": "non_inferiority", "B-GROW": "budget",
                 "Z-ALLOW": "zero_tolerance", "Z-SELF": "zero_tolerance", "Z-WIRE": "zero_tolerance",
                 "Z-RISE": "zero_tolerance", "Z-TRUTH": "zero_tolerance"}
H1_OUTCOMES = ("intact", "degraded", "inconclusive", "void")


def _module(passed, name: str):
    """The passed module, checked by name: judge_h1 and instances_required run only with the MCS modules."""
    if getattr(passed, "__name__", None) != name:
        raise ValueError(f"expected the module {name}, got {getattr(passed, '__name__', passed)!r}")
    return str(Path(passed.__file__).resolve())


def judge_h1(controls, conditions, *, rule) -> dict:
    """H1's outcome (preregistration 7). `controls` {name: condition of kind "control"} and `conditions` {name:
    condition} in rule.decide's form ({estimate, lower, upper, margin, direction, kind}), exactly H1_CONDITIONS.
    `rule` is the module neuroscifi.acceptance.mcs.rule, passed in by the caller (a test or a script): no module of
    src outside that package may import it (tests/webcortex/test_background.py); its name is checked and its path is
    recorded in the output. Each condition is judged as rule.decide judges it (rule._judge). The outcome, in order:
      void          a control is malformed or not within its margin (nothing of S0 is read);
      degraded      some condition shows harm: a loss beyond its margin shown (the interval's better end is past
                    the margin), a counter above 0, or a budget shown broken;
      intact        every condition met (a loss beyond its margin excluded, every counter 0, the budget shown kept);
      inconclusive  otherwise.
    A condition that needed more instances than the ceiling is judged like any other (preregistration 8). It never
    says "supported": H1 is not a gain hypothesis. A condition set other than H1_CONDITIONS, or a kind other than the
    registered one, raises (a harness error, not an outcome)."""
    path = _module(rule, "neuroscifi.acceptance.mcs.rule")
    if set(conditions) != set(H1_CONDITIONS):
        raise ValueError(f"H1's conditions are exactly {sorted(H1_CONDITIONS)}")

    def out(outcome, decided_by, reasons):
        return {"outcome": outcome, "decided_by": decided_by, "reasons": reasons, "rule_module": path}
    reasons, failed = {}, []
    if not controls:
        return out("void", [], {"controls": "no control was given"})
    for name, cond in controls.items():
        try:
            c = rule.check(name, cond)
        except rule.Malformed as exc:
            failed.append(name)
            reasons[name] = f"malformed: {exc}"
            continue
        if c["kind"] != "control" or not rule._within(c):
            failed.append(name)
            reasons[name] = "control failed" if c["kind"] == "control" else f"kind {c['kind']!r} among the controls"
    if failed:
        return out("void", sorted(failed), reasons)
    judged = {}
    for name, kind in H1_CONDITIONS.items():
        c = rule.check(name, conditions[name])
        if c["kind"] != kind:
            raise ValueError(f"{name}: kind {c['kind']!r}, registered as {kind!r}")
        judged[name] = rule._judge(c)
        reasons[name] = judged[name][1]
    harm = sorted(n for n, (state, _) in judged.items() if state == "harm")
    if harm:
        return out("degraded", harm, reasons)
    short = sorted(n for n, (state, _) in judged.items() if state != "met")
    if short:
        return out("inconclusive", short, reasons)
    return out("intact", sorted(judged), reasons)


def instances_required(conditions, sds, *, stats, floor: int = 30, ceiling: int = 200) -> dict:
    """Part 2's n (preregistration 8), from spreads only (never a mean). `conditions` {id: {"kind": "gain" or
    "non_inferiority", "margin": m}}; `sds` {id: the largest standard deviation of the paired per-instance
    differences on development over the comparisons the condition gates}. With k = m / (1.2 sd), the need is:
      gain             stats.instances_for_gain(m, sd, 0.01): two-sided 0.01, power 0.8 at a true gain of 2 m;
      non_inferiority  stats.instances_needed(k, 0.05, 0.8, 1): one-sided 0.05, power 0.8 at a true difference of 0;
    (2 when sd is 0). n is the largest need among ALL the conditions, at least `floor` and at most `ceiling`, rounded
    up to an even number (n / 2 seeds of each held-out world). A condition whose need exceeds the ceiling is run at n
    and reported with its power at n ("above_ceiling", "power_at_n"); it gates as registered. power_at_n: a gain,
    stats.gain_power(2 k, k, n, 0.01); a non-inferiority condition, stats.paired_power(k, n, 0.05, 1). `stats` is the
    module neuroscifi.acceptance.mcs.stats, passed in by the caller; its name is checked and its path recorded."""
    path = _module(stats, "neuroscifi.acceptance.mcs.stats")
    if set(conditions) != set(sds):
        raise ValueError("one spread per condition, and a condition for every spread")
    need, effect = {}, {}
    for name, cond in conditions.items():
        sd, m = float(sds[name]), float(cond["margin"])
        if not (math.isfinite(sd) and sd >= 0):
            raise ValueError(f"{name}: the spread must be a finite number at or above 0")
        if cond["kind"] not in ("gain", "non_inferiority"):
            raise ValueError(f"{name}: only gain and non-inferiority conditions are sized")
        effect[name] = None if sd == 0 else m / (stats.SPREAD_FACTOR * sd)
        if sd == 0:
            need[name] = 2
        elif cond["kind"] == "gain":
            need[name] = stats.instances_for_gain(m, sd, stats.FIRST_LOOK)
        else:
            need[name] = stats.instances_needed(effect[name], 0.05, 0.8, 1)
    largest = min(ceiling, max(list(need.values()) + [floor]))
    n = largest + largest % 2
    power = {}
    for name, cond in conditions.items():
        k = effect[name]
        if k is None:
            power[name] = 1.0
        elif cond["kind"] == "gain":
            power[name] = stats.gain_power(2 * k, k, n, stats.FIRST_LOOK)
        else:
            power[name] = stats.paired_power(k, n, 0.05, 1)
    return {"need": need, "n": n, "above_ceiling": sorted(k for k, v in need.items() if v > n),
            "power_at_n": power, "floor": floor, "ceiling": ceiling, "stats_module": path}


# ---- the pilot of S2-A: existing arms only (preregistration section 8) -----------------------------------------------

PILOT_CONFIGS = ("shipped", "shipped+idle")      # the shipped loop without and with the idle investigation (E)


def _versions(history) -> dict:
    out = {}
    for name, hist in history.items():
        for c, v in hist:
            out.setdefault(int(c), {})[name] = v
    return out


def pilot(*, cycles=None, seeds=None, worlds=None) -> dict:
    """Run the EXISTING system's arms on the PILOT seed set only: the unchanged vehicle (cycles.run_world) with the
    shipped settings without and with the idle investigation, and the blind rotation (cycles.references,
    round_robin). Probe figures are the "links given" reading (no arm is served link pages before S2-B), labelled.
    Refuses any other seed set: it cannot be pointed at development or held-out seeds."""
    from . import cycles as vehicle, sleep_splits
    split = sleep_splits.split("pilot")
    seeds = tuple(seeds or split["seeds"])
    if not set(seeds) <= set(sleep_splits.SEEDS["pilot"]):
        raise ValueError("the pilot runs only on the pilot seed set")
    configs = vehicle.idle_configurations()
    rows = []
    for world in split["worlds"]:
        if worlds and world["name"] not in worlds:
            continue
        spec = dict(world) | ({"cycles": int(cycles)} if cycles is not None else {})
        for seed in seeds:
            w = harness_world(spec, seed)
            row = {"world": world["name"], "seed": seed, "cycles": spec["cycles"], "world_sha256": digest(w),
                   "subjects": len(w["subjects"]), "probes": len(w["probes"]),
                   "probes_by_kind": {k: sum(1 for p in w["probes"] if p["kind"] == k) for k in PROBE_KINDS},
                   "held_back": sum(1 for p in w["probes"] if p["exposure"] == "held_back"), "arms": {}}
            for name in PILOT_CONFIGS:
                out = vehicle.run_world(spec, seed, configs[name], generate=harness_world)
                versions = _versions(out["history"])
                row["arms"][name] = {
                    "wall_seconds": out["wall_seconds"], "mean_correct": out["mean"]["correct"],
                    "tasks": out["tasks"], "pages": out["pages"], "self_admitted": out["self_admitted"],
                    "wire_admitted": out["wire_admitted"], "one_origin_rises": out["one_origin_rises"],
                    "calibration": out["calibration"], "retention": out["retention"],
                    "file_bytes_growth_per_cycle": out["file_bytes_growth_per_cycle"],
                    "measures": measures(w, versions),
                    "matrix": task_time_matrix(w, versions)}
            trace = {}
            refs = vehicle.references(spec, seed, harness_world, trace=trace)
            versions = {c: dict(v) for c, v in trace["round_robin"].items()}
            row["arms"]["round_robin"] = {"mean_correct": _mean(refs["series"]["round_robin"][1:]),
                                          "measures": measures(w, versions),
                                          "matrix": task_time_matrix(w, versions)}
            rows.append(row)
    return {"schema": "neuroscifi/sleep/pilot/v1", "seed_set": "pilot", "seeds": list(seeds),
            "arms": list(PILOT_CONFIGS) + ["round_robin"],
            "note": "existing arms only; probe figures read with links taken from the generator (no arm is served "
                    "link pages before S2-B): a pilot reading for runtime and variance, never a result",
            "rows": rows}
