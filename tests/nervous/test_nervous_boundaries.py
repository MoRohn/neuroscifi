"""The boundaries of the nervous package (NERVOUS SPEC 2.2, 5.2, 6.4; AMENDMENTS C2, G3), by AST walks over src/,
each scan proved on planted source: what `nervous` imports, who imports `nervous` (only the named seams, lazily, by
literal imports), who reaches the grant writer and the settings writers, that no other surface writes the settings
row, and that MCS and the model's tools name nothing of it."""
import ast
import re
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
NERVOUS = SRC / "nervous"
FORBIDDEN = ("mcs", "learning", "acceptance", "console", "pocket", "voice", "sleep", "stack", "artifacts",
             "imagination", "growth", "rest")
# R2: outside nervous/ (and cli.py's COMMAND_MODULES string), the modules that may import nervous, and what of it.
SEAMS = {"webcortex/orchestrator.py": {"intake", "runner", "report"}, "webcortex/kind_choice.py": {"intake"},
         "webcortex/scheduler.py": {"consolidate"}, "presence/aggregator.py": {"observe"},
         "self_description.py": {"observe"}, "internal_state.py": {"observe"},
         # CONTINUAL round 1 of the reviews: a night's look outside asks the night's own limit (config, explore.spent_today)
         # and charges it through its owner (explore.charge_look)
         "sleep/phases.py": {"consolidate", "config", "explore"},
         "instance/checkpoints.py": {"record", "config", "sidecar"}, "setup_cli.py": {"grants", "config"},
         # v1 R-c: a checkpoint packs the captures (sidecar) and a restore expires them by the copy's settings (config)
         "instance/governance.py": {"record", "sidecar"},                     # N6: the forget (AMENDMENTS E2)
         # PREDICTIVE tuning round 1: the owner's answer to an action task's views question becomes the place's
         # correction (forethought.answer, called from executive.resolve)
         "instance/executive.py": {"forethought"},
         # Day 1 package 6b: the owner's Trash page, through nervous/cli.py's three page functions only
         # (test_settings_not_writable_from_other_surfaces holds it to them)
         "console/server.py": {"cli"},
         # Day 1 package 8: the learning gate weighs regulation's and the procedures' changes and lists them with an undo
         "instance/learning_gate.py": {"config", "record", "regulation", "skills", "vocab"},
         # N15: the benchmark driver (evaluator code): runner.run with the evaluator's Policy, the episode read back
         "acceptance/nervous/bench/common.py": {"runner", "policy", "record"},
         # N12: the evaluator's arms (the Policy values, the examples switch, the pass between blocks) and its run
         # harness (the runner with the arm's Policy, the episode read back, F3's propose and trials)
         "acceptance/nervous/arms.py": {"policy", "experience", "consolidate", "skills", "trials"},
         "acceptance/nervous/run.py": {"environments", "record", "runner", "skills", "trials"},
         # v1 journeys (measurement only): they read the action records and drive one staged action on a throwaway
         # individual; a write of a kept file reads the owner's files grant before it writes (authority decides)
         "acceptance/journeys/harness.py": {"record"},
         "acceptance/journeys/journey_c.py": {"consolidate", "policy", "record", "runner"},
         "artifacts/revise.py": {"authority", "record"},
         # Rest (reads only): the day's count of sandbox operations, and the scope of an action's question
         "rest/admit.py": {"record"}, "rest/signals.py": {"intake"},
         # CONTINUAL G2: the one learning process reaches the procedural record through nervous/learn.py only; Rest's
         # adapter says which parts the hourly pass keeps and charges its sandbox operations to the day's one total
         "growth/steps.py": {"learn"}, "growth/rules.py": {"learn"}, "growth/outside.py": {"learn"}, "growth/lifecycle.py": {"learn"}, "growth/loop.py": {"learn"}, "growth/cases.py": {"learn"}, "rest/work.py": {"consolidate", "record"},
         # CONTINUAL round 1 of the reviews: the needs noticed in failed, repeated, slow, abandoned and corrected requests
         # (reads only: test_the_noticing_of_needs_writes_nothing_of_the_procedural_record)
         "growth/signs.py": {"learn"},
         # v1 F3 (read only): the state card's permissions read the live grants over a task's places (authority.load,
         # the risk words) and What changed? counts the outward steps since a task finished
         "webcortex/resume.py": {"authority", "record", "vocab"}, "webcortex/whatchanged.py": {"record"}}
GRANT_WRITER_IMPORTERS = {"nervous/cli.py", "setup_cli.py"}
SETTINGS_WRITERS = {"write_row": {"nervous/cli.py", "setup_cli.py"}, "write_regulated": {"nervous/regulation.py"}}


def _package(rel):
    parts = ["neuroscifi", *Path(rel).parent.parts]
    return ".".join(p for p in parts if p)


def imports(source, rel):
    """[(module imported, the names taken from it, whether inside a function, line)] with relative imports resolved."""
    package = _package(rel)
    tree = ast.parse(source)
    inner = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            inner |= {id(n) for n in ast.walk(node) if n is not node}
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [(a.name, (), id(node) in inner, node.lineno) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package.split(".")[:len(package.split(".")) - node.level + 1]
                module = ".".join(base + ([node.module] if node.module else []))
            else:
                module = node.module
            out.append((module, tuple(a.name for a in node.names), id(node) in inner, node.lineno))
    return out


def nervous_reached(source, rel):
    """{nervous module name} a module imports (`neuroscifi.nervous.X` or `from neuroscifi.nervous import X`), with a
    flag when one is imported at module level."""
    reached, top = set(), False
    for module, names, inside, _ in imports(source, rel):
        if module == "neuroscifi.nervous":
            reached |= set(names) or {"__init__"}
        elif module.startswith("neuroscifi.nervous."):
            reached.add(module.split(".")[2])
        else:
            continue
        top |= not inside
    return reached, top


def _sources(folder=SRC):
    return {p.relative_to(SRC).as_posix(): p.read_text(encoding="utf-8") for p in sorted(folder.rglob("*.py"))}


def test_nervous_imports_none_of_the_forbidden_packages():
    offenders = {}
    for rel, source in _sources(NERVOUS).items():
        bad = [m for m, *_ in imports(source, rel) if m.split(".")[0] == "neuroscifi" and len(m.split(".")) > 1
               and m.split(".")[1] in FORBIDDEN]
        if bad:
            offenders[rel] = bad
    assert offenders == {} and _sources(NERVOUS)


def test_only_named_seams_import_nervous():
    """R2 and C2: outside nervous/, a module reaches nervous only through a literal import inside a function, and
    only the seams SEAMS names."""
    offenders = {}
    for rel, source in _sources().items():
        if rel.startswith("nervous/"):
            continue
        reached, top = nervous_reached(source, rel)
        if reached and (top or not reached <= SEAMS.get(rel, set())):
            offenders[rel] = sorted(reached) + (["at module level"] if top else [])
    assert offenders == {}
    checkpoints = (SRC / "instance" / "checkpoints.py").read_text(encoding="utf-8")
    assert nervous_reached(checkpoints, "instance/checkpoints.py") == ({"record", "config", "sidecar"}, False)
    assert "import_module" not in checkpoints.split("def _nervous_record")[1].split("\ndef ")[0]


@pytest.mark.parametrize("source, rel", [
    ("from .nervous import record\n", "self_description.py"),                       # at module level
    ("def f():\n    from ..nervous import grants\n", "instance/checkpoints.py"),     # not its seam's module
    ("def f():\n    import neuroscifi.nervous.record\n", "webcortex/research.py"),  # not a seam
    ("def f():\n    from neuroscifi.nervous import authority\n", "voice/hub.py"),
])
def test_the_seam_scan_catches_a_planted_violation(source, rel):
    reached, top = nervous_reached(source, rel)
    assert reached and (top or not reached <= SEAMS.get(rel, set()))


def test_the_noticing_of_needs_writes_nothing_of_the_procedural_record():
    source = (SRC / "growth" / "signs.py").read_text(encoding="utf-8")
    assert not re.search(r"\b(?:INSERT|REPLACE|UPDATE|DELETE)\b[^\n\"]*\bnervous_", source, re.IGNORECASE)
    assert re.findall(r"from \.\.nervous import ([^\n]+)", source) == ["learn"] * source.count("from ..nervous import")
    learn = (SRC / "nervous" / "learn.py").read_text(encoding="utf-8")
    for name in ("in_use_for", "taken_back"):
        body = learn.split(f"def {name}(")[1].split("\ndef ")[0]
        assert not re.search(r"\.execute\(|record\.(?!skills\(|refused_sources\(|skill_sources\()\w+\(", body), name


def test_only_owner_surfaces_import_the_grant_writer():
    found = set()
    for rel, source in _sources().items():
        for module, names, *_ in imports(source, rel):
            if module == "neuroscifi.nervous.grants" or (module == "neuroscifi.nervous" and "grants" in names):
                found.add(rel)
    assert found <= GRANT_WRITER_IMPORTERS and "nervous/cli.py" in found


def test_runtime_never_names_the_writer():
    """No module of nervous/ but cli.py and grants.py names the writer's functions on the grants module, or writes
    nervous_grants in SQL; record.py's `carry` (AMENDMENTS B4: a restore replaces the copy's rows by the live file's)
    is the one other place that deletes and inserts grant rows, and only through its CARRIED tables."""
    for rel, source in _sources(NERVOUS).items():
        if rel in ("nervous/cli.py", "nervous/grants.py"):
            continue
        tree = ast.parse(source)
        bound = {a.asname or a.name for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)
                 for a in n.names if a.name == "grants"}
        named = [n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
                 and n.value.id in bound]
        assert not bound and not named, rel
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value.upper()
                assert not ("NERVOUS_GRANTS" in text and any(w in text for w in ("INSERT", "UPDATE ", "DELETE"))), \
                    (rel, node.value)


def test_no_sql_writes_grants_outside_the_writer():
    allowed = {"nervous/grants.py", "instance/schema.py", "nervous/record.py"}
    found = set()
    for rel, source in _sources().items():
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = " ".join(node.value.split()).upper()
                if any(f"{verb} NERVOUS_GRANTS" in text for verb in ("INSERT INTO", "UPDATE", "DELETE FROM",
                                                                       "REPLACE INTO")):
                    found.add(rel)
    assert found <= allowed and "nervous/grants.py" in found
    record = ast.parse((NERVOUS / "record.py").read_text(encoding="utf-8"))
    generic = [f.name for f in ast.walk(record) if isinstance(f, ast.FunctionDef)
               for n in ast.walk(f) if isinstance(n, ast.JoinedStr)
               and any(isinstance(v, ast.Constant) and ("INSERT INTO" in v.value or "DELETE FROM" in v.value)
                       for v in n.values)]
    # the restore's carry (with its row copier for schema 31's skills, trials and refs), and refs
    assert set(generic) == {"carry", "_insert_rows", "purge_orphans"}
    purge = next(f for f in ast.walk(record) if isinstance(f, ast.FunctionDef) and f.name == "purge_orphans")
    assert "nervous_grants" not in ast.unparse(purge)


def _settings_calls(source, rel):
    """[(function, line)] of every reference to config.write_row / write_regulated where `config` is the nervous
    settings module, and of every import of those functions by name."""
    package = _package(rel)
    bound = set()
    found = []
    for module, names, _, line in imports(source, rel):
        if module == "neuroscifi.nervous" and "config" in names:
            bound.add("config")
        if module == "neuroscifi.nervous.config":
            found += [(n, line) for n in names if n in SETTINGS_WRITERS]
        if rel.startswith("nervous/") and module == package and "config" in names:
            bound.add("config")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            bound |= {a.asname for a in node.names if a.name == "neuroscifi.nervous.config" and a.asname}
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in SETTINGS_WRITERS and isinstance(node.value, ast.Name) \
                and node.value.id in bound:
            found.append((node.attr, node.lineno))
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "getattr" and \
                node.args and isinstance(node.args[0], ast.Name) and node.args[0].id in bound:
            found.append(("getattr", node.lineno))
    return found


def test_settings_writers_are_owner_surfaces_and_regulation():
    offenders = {}
    for rel, source in _sources().items():
        if rel == "nervous/config.py":
            continue
        bad = [(name, line) for name, line in _settings_calls(source, rel)
               if rel not in SETTINGS_WRITERS.get(name, set())]
        if bad:
            offenders[rel] = bad
    assert offenders == {}
    assert _settings_calls((NERVOUS / "cli.py").read_text(encoding="utf-8"), "nervous/cli.py")


@pytest.mark.parametrize("source, rel", [
    ("from ..nervous import config\n\ndef f(db, c, now):\n    config.write_row(db, c, now, by='owner_cli')\n",
     "console/server.py"),
    ("from . import config\n\ndef f(db, c, now):\n    config.write_regulated(db, 'skill_k', 4, now, policy_id='x')\n",
     "nervous/runner.py"),
    ("from .config import write_row\n", "nervous/intake.py"),
    ("import neuroscifi.nervous.config as c\n\ndef f(db, x, now):\n    c.write_row(db, x, now, by='owner_cli')\n",
     "voice/hub.py"),
    ("from . import config\n\ndef f(db):\n    return getattr(config, 'write_row')\n", "nervous/observe.py"),
])
def test_the_settings_writer_scan_catches_a_planted_violation(source, rel):
    assert [x for x in _settings_calls(source, rel) if rel not in SETTINGS_WRITERS.get(x[0], set())]


def test_settings_not_writable_from_other_surfaces():
    """Console, Pocket and voice route tables and the MCP server name nothing of the nervous settings or grants. Day 1
    package 5 (the owner's execution prompt, item 6; the lead's decision): the console's Allowed places routes write a
    folder grant through setup_cli's owner functions only, under the console's own key, Host and Origin rules;
    Pocket, voice and MCP reach no grant writer at all (test_only_the_console_reaches_the_place_writer)."""
    for rel in ("console/server.py", "pocket/server.py", "voice/hub.py", "webcortex/mcp.py"):
        path = SRC / rel
        if not path.exists():
            continue
        source = path.read_text(encoding="utf-8")
        if rel == "console/server.py":      # the Trash page, and nothing else of nervous
            used = {n.attr for n in ast.walk(ast.parse(source)) if isinstance(n, ast.Attribute)
                    and isinstance(n.value, ast.Name) and n.value.id == "nervous_cli"}
            assert used == {"page_trash", "page_restore", "page_put_back", "Refused"}, used
            assert nervous_reached(source, rel) == ({"cli"}, False)
            assert source.count("import cli as nervous_cli") == 3 == source.count("from ..nervous import")
            continue
        assert "nervous" not in source.lower(), rel
        reached, _ = nervous_reached(source, rel)
        assert not reached, rel
    surfaces = [p for p in ("console", "pocket", "voice") if (SRC / p).is_dir()]
    assert surfaces
    for package in surfaces:
        for rel, source in _sources(SRC / package).items():
            assert nervous_reached(source, rel)[0] <= ({"cli"} if rel == "console/server.py" else set()), rel


def test_only_the_console_reaches_the_place_writer():
    """The page's writers (setup_cli.place_allow, place_remove) are named by the console's route table only, behind
    POST routes; Pocket, voice and the MCP server name neither them nor setup_cli."""
    import re
    from neuroscifi.console import server
    for rel in ("pocket/server.py", "voice/hub.py", "webcortex/mcp.py"):
        path = SRC / rel
        if path.exists():
            source = path.read_text(encoding="utf-8")
            assert "setup_cli" not in source and "place_allow" not in source and "place_remove" not in source \
                and "place_run" not in source, rel
    for package in ("pocket", "voice"):
        for rel, source in _sources(SRC / package).items():
            assert "setup_cli" not in source, rel
    writes = {(m, p.pattern) for m, p, h in server.ROUTES
              if h.__name__ in ("_places_allow", "_places_remove", "_places_run")}
    assert writes == {("POST", "^/api/places$"), ("POST", "^/api/places/remove$"), ("POST", "^/api/places/run$")}
    console = (SRC / "console" / "server.py").read_text(encoding="utf-8")
    assert set(re.findall(r"setup_cli\.(place_\w+|places_\w+)", console)) == {
        "places_allowed", "place_folders", "place_allow", "place_remove", "place_run"}     # O-9: place_run


def test_mcs_names_nothing_of_nervous():
    for rel, source in _sources(SRC / "mcs").items():
        assert "nervous" not in source, rel


def test_inference_tools_names_no_nervous_tool():
    from neuroscifi.inference import tools
    source = (SRC / "inference" / "tools.py").read_text(encoding="utf-8")
    # SPEC 10.5: the one mention is submit's keyword that keeps a model tool from starting an action (lane N6)
    assert source.count("nervous_offer=False") == 1
    source = source.replace("nervous_offer=False", "")
    assert "nervous" not in source and not nervous_reached(source, "inference/tools.py")[0]
    names = {t.name for t in tools.TOOLS}
    assert len(tools.TOOLS) == 3 and not names & {"grant", "revoke", "revoke_all", "act", "observe", "finish"}


def test_w1_modules_start_no_process_and_open_no_socket():
    """Nothing of wave W1 can press a key, move a pointer, take a screenshot or reach a host: no subprocess, socket,
    ctypes or input tool is named in the record, authority, settings, writer or command modules."""
    for name in ("vocab", "config", "record", "authority", "grants", "cli"):
        source = (NERVOUS / f"{name}.py").read_text(encoding="utf-8")
        modules = {m.split(".")[0] for m, *_ in imports(source, f"nervous/{name}.py")}
        assert not modules & {"subprocess", "socket", "ctypes", "http", "urllib3", "requests", "asyncio"}, name
        if name != "vocab":                                                  # vocab names backends as words
            assert not any(w in source for w in ("ydotool", "xdotool", "wtype", "grim", "pyautogui", "Popen")), name
