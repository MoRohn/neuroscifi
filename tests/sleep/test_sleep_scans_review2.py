"""Three scans the second code review asked for (S1R_CODE_1 N5), each with a self-test on planted source: no formatted
value names a table in sleep's SQL, no JSON is built inside sleep's SQL, and only the owner's paths write the sleep
setting (spec section 6: sleep/cli.py and the console's config route)."""
import ast
import re

import pytest

from test_sleep_scans import SLEEP, SRC, _bindings, _dotted, _package

# A formatted value right after one of these words names the table the statement reads or writes.
TABLE_WORD = re.compile(r"\b(?:INTO|UPDATE|FROM|JOIN)\s*$", re.I)
# The values that may stand there, each reviewed: the schema's fixed map of reference kinds to tables (refs.held; the
# kind is checked against that map first) and the fixed tuple of tables whose rows the growth measure counts
# (snapshot.size, SIZE_TABLES). Neither can hold a value read from a record.
TABLE_VALUES = frozenset({"SLEEP_REF_TABLES[kind]", "size_table"})
# SQLite's JSON builders: a string they put into a JSON column never passes refs.checked (cycle._dumps).
JSON_BUILDERS = re.compile(r"\bjson_(?:set|insert|replace|patch|object|array)\s*\(", re.I)
# Who may write the `sleep` setting (spec section 6): the module and the function the reference stands in ("*": any
# function of it). The evaluation vehicle sets each arm's setting on its scratch individuals (S2-B, a measurement
# harness under acceptance/, never the owner's individual); so does the learning cycle's measurement harness, once
# per scratch individual of a learning arm (acceptance/learning/arms.py, Individual.__init__, by "harness:driver").
SETTING_WRITERS = {
    "neuroscifi.sleep.config.write_row": {("sleep/cli.py", "*"), ("sleep/cycle.py", "save_settings"),
                                          ("sleep/config.py", "save")},
    "neuroscifi.sleep.config.save": {("sleep/cli.py", "*"), ("sleep/cycle.py", "save_settings"),
                                     ("setup_cli.py", "_individual"),  # creation only
                                     ("acceptance/learning/arms.py", "__init__")},
    "neuroscifi.sleep.cycle.save_settings": {("sleep/cli.py", "*"), ("console/server.py", "*"),
                                             ("acceptance/cognition/sleep_bench.py", "*")},
}


def _flat(node):
    """The parts of an f-string or of a concatenation of strings and values, in order."""
    if isinstance(node, ast.JoinedStr):
        return list(node.values)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _flat(node.left) + _flat(node.right)
    return [node]


def formatted_tables(source):
    """Each value of an f-string or a concatenation that stands right after INTO, UPDATE, FROM or JOIN and is not one
    of TABLE_VALUES, as "line: value"."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, (ast.JoinedStr, ast.BinOp)):
            continue
        parts = _flat(node)
        for before, part in zip(parts, parts[1:]):
            if not (isinstance(before, ast.Constant) and isinstance(before.value, str)):
                continue
            if isinstance(part, ast.Constant) or not TABLE_WORD.search(before.value):
                continue
            value = ast.unparse(part.value if isinstance(part, ast.FormattedValue) else part)
            if value not in TABLE_VALUES:
                found.append(f"{node.lineno}: {value}")
    return sorted(set(found))


def json_builders(source):
    """Each string of the source (constants and f-string parts) that calls one of SQLite's JSON builders."""
    found = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and JSON_BUILDERS.search(node.value):
            found.append(f"{node.lineno}: {JSON_BUILDERS.search(node.value).group(0)}")
    return found


def _functions(tree):
    """Each node -> the name of the innermost function holding it (None at module level)."""
    where = {}

    def visit(node, function):
        for child in ast.iter_child_nodes(node):
            inner = child.name if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)) else function
            where[child] = inner
            visit(child, inner)
    visit(tree, None)
    return where


def setting_writers(source, relative):
    """Each reference (a call or not) to a writer of the sleep setting from a place SETTING_WRITERS does not allow,
    as "line: target in function". `relative`: the file's path under neuroscifi/ (it names the package, and the
    defining module's own bare names)."""
    path = SRC / relative
    package = _package(path)
    module = f"{package}.{path.stem}"
    tree = ast.parse(source)
    bound = _bindings(tree, package)
    own = {n.name for n in tree.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    where = _functions(tree)
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and node.id in own and isinstance(node.ctx, ast.Load):
            target = f"{module}.{node.id}"
        elif isinstance(node, (ast.Name, ast.Attribute, ast.Call)):
            target = _dotted(node, bound)
        else:
            continue
        allowed = SETTING_WRITERS.get(target)
        if allowed is None or (relative, "*") in allowed or (relative, where.get(node)) in allowed:
            continue
        found.append(f"{node.lineno}: {target} in {where.get(node)}")
    for node in ast.walk(tree):                              # an import of a writer by name binds it
        if isinstance(node, ast.ImportFrom):
            for name, target in _bindings(ast.Module(body=[node], type_ignores=[]), package).items():
                allowed = SETTING_WRITERS.get(target)
                if allowed is not None and (relative, "*") not in allowed:
                    found.append(f"{node.lineno}: imports {target}")
    return sorted(set(found))


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_no_formatted_value_names_a_table_in_sleeps_sql(path):
    assert formatted_tables(path.read_text()) == []


@pytest.mark.parametrize("path", SLEEP, ids=lambda p: p.name)
def test_sleeps_sql_builds_no_json(path):
    assert json_builders(path.read_text()) == []


def test_only_the_owners_paths_write_the_sleep_setting():
    found = {}
    for path in sorted(SRC.rglob("*.py")):
        relative = path.relative_to(SRC).as_posix()
        hits = setting_writers(path.read_text(), relative)
        if hits:
            found[relative] = hits
    assert found == {}


@pytest.mark.parametrize("source", [
    # the reviewer's probes
    "def f(db, table):\n    db.execute(f'INSERT INTO {table}(effect) VALUES(?)', (1,))\n",
    "def f(db, table):\n    db.execute(f'DELETE FROM {table}')\n",
    # and the other forms
    "def f(db, t):\n    db.execute(f'UPDATE {t} SET x=1')\n",
    "def f(db, t):\n    db.execute('SELECT 1 FROM a JOIN ' + t + ' ON 1')\n",
    "def f(db, t):\n    db.execute(f'select 1 from  {t.name}')\n",
])
def test_the_table_scan_catches_a_planted_violation(source):
    assert formatted_tables(source)


def test_the_table_scan_passes_values_elsewhere():
    source = ("def f(db, cols, where):\n    db.execute(f'SELECT {cols} FROM sleep_cycles WHERE {where}')\n"
              "    db.execute('UPDATE sleep_cycles SET ' + cols + ' WHERE id=?')\n")
    assert formatted_tables(source) == []


@pytest.mark.parametrize("source", [
    "def f(db):\n    db.execute(\"UPDATE sleep_cycles SET report=json_set(report,'$.note','free words here')\")\n",
    "def f(db, k):\n    db.execute(f\"UPDATE sleep_steps SET result=JSON_INSERT(result, '$.{k}', 1)\")\n",
    "def f(db):\n    db.execute('UPDATE sleep_cycles SET report=json_patch(report, ?)', ('{}',))\n",
    "def f(db):\n    db.execute('SELECT json_object(\\'a\\', 1), json_array (1)')\n",
    "def f(db):\n    db.execute('UPDATE sleep_cycles SET report=json_replace(report, \\'$.a\\', 2)')\n",
])
def test_the_json_scan_catches_a_planted_violation(source):
    assert json_builders(source)


def test_the_json_scan_passes_json_reads():
    assert json_builders("def f(db):\n    db.execute(\"SELECT json_extract(budget,'$.tasks') FROM sleep_cycles\")\n"
                         "    db.execute('SELECT json_valid(report), json_each(report) FROM sleep_cycles')\n") == []


@pytest.mark.parametrize("source, relative", [
    ("from ..sleep import config\n\ndef f(db, cfg, now):\n    config.save(db, cfg, now, by='x')\n",
     "webcortex/autonomy.py"),
    ("from ..sleep.cycle import save_settings as keep\n\ndef f(db, cfg, now):\n    keep(db, cfg, now, by='x')\n",
     "webcortex/scheduler.py"),
    ("import neuroscifi.sleep.config as c\n\ndef f(db, cfg, now):\n    c.write_row(db, cfg, now, by='x')\n",
     "cli.py"),
    ("from ..sleep import config\n\ndef f(db, cfg, now):\n    config.save(db, cfg, now, by='x')\n",
     "console/server.py"),
    ("from .sleep import config\n\ndef configure(db, cfg, now):\n    config.save(db, cfg, now, by='setup')\n",
     "setup_cli.py"),
    ("from . import config\n\ndef advance(db, cfg, now):\n    config.write_row(db, cfg, now, by='x')\n",
     "sleep/cycle.py"),
    ("from . import config\n\ndef f(db, cfg, now):\n    getattr(config, 'save')(db, cfg, now, by='x')\n",
     "sleep/admit.py"),
    ("from . import config\n\nWRITER = config.write_row\n", "sleep/window.py"),
    ("def write_row(db):\n    pass\n\ndef load(db):\n    write_row(db)\n", "sleep/config.py"),
])
def test_the_setting_writer_scan_catches_a_planted_violation(source, relative):
    assert setting_writers(source, relative)


def test_the_setting_writer_scan_passes_the_allowed_callers():
    route = "from ..sleep import cycle\n\ndef sleep_config(db, cfg, now):\n    cycle.save_settings(db, cfg, now, by='x')\n"
    assert setting_writers(route, "console/server.py") == []
    own = "from . import config\n\ndef save_settings(db, cfg, now):\n    config.write_row(db, cfg, now, by='x')\n"
    assert setting_writers(own, "sleep/cycle.py") == []
