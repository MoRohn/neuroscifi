"""The AST scans the growth and Rest boundary tests share: what a module imports, and which tables it writes."""
import ast
from pathlib import Path
import re

SRC = Path(__file__).resolve().parents[2] / "src" / "neuroscifi"
# Neither package reaches these: the learning cycle is never called from here, MCS observes from outside, Sleep and the
# surfaces call growth and Rest and not the other way.
FORBIDDEN = ("learning", "foresight", "mcs", "sleep", "acceptance", "console", "pocket", "voice")
SEAMS = ("nervous", "webcortex")                       # reached inside a function only
WRITERS = {"growth_opportunities": "growth/store.py", "growth_refs": "growth/store.py", "growth_steps": "growth/queue.py",
           "growth_forecasts": "growth/forecasts.py", "growth_methods": "growth/methods.py",
           "growth_method_links": "growth/methods.py", "growth_sources": "growth/discovery.py",
           "growth_days": "growth/budgets.py", "rest_marks": "rest/observe.py", "rest_gaps": "rest/observe.py",
           "rest_watch": "rest/observe.py", "rest_periods": "rest/period.py",
           "nervous_trial_days": "nervous/record.py", "nervous_reviews": "nervous/record.py"}
# Writes whose table is a name in the code: the one insert a restore uses, called by each writer for its own table, and
# the two tables a person's removal clears.
BY_NAME = {("growth/store.py", "put"), ("rest/observe.py", "forget_person")}
_WRITE = re.compile(r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|REPLACE\s+INTO|UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM)\s+"
                    r"[\"`\[]?(?:main\.)?(\w+|\{\w+\})", re.IGNORECASE)


def sources(*packages) -> dict:
    roots = [SRC / p for p in packages] or [SRC]
    return {p.relative_to(SRC).as_posix(): p.read_text(encoding="utf-8") for r in roots for p in sorted(r.rglob("*.py"))}


def imported(source, rel):
    """[(module, inside a function)] of every import statement, relative ones resolved, and `import` for a call that
    imports by a name."""
    package = ["neuroscifi", *Path(rel).parent.parts]
    tree = ast.parse(source)
    inner = {id(n) for f in ast.walk(tree) if isinstance(f, (ast.FunctionDef, ast.AsyncFunctionDef))
             for n in ast.walk(f)}
    out = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            out += [("import" if a.name.split(".")[0] == "importlib" else a.name, id(node) in inner) for a in node.names]
        elif isinstance(node, ast.ImportFrom):
            base = package[:len(package) - node.level + 1] if node.level else []
            module = ".".join([*base, *([node.module] if node.module else [])])
            out += [("import" if module == "importlib" else f"{module}.{a.name}", id(node) in inner) for a in node.names]
        elif isinstance(node, ast.Name) and node.id in ("__import__", "import_module", "importlib"):
            out.append(("import", id(node) in inner))
    return out


def problems(source, rel, *, never=(), seams=SEAMS) -> set:
    """The imports of a growth or Rest module that break the direction rest -> growth -> nervous."""
    out = set()
    for module, inside in imported(source, rel):
        parts = module.split(".")
        package = parts[1] if parts[0] == "neuroscifi" and len(parts) > 1 else None
        if module == "import" or package in (*FORBIDDEN, *never) or (package in seams and not inside):
            out.add(module)
    return out


def written(source) -> set:
    """{(table, function)} of every write statement in the strings of a module."""
    out = set()

    def visit(node, function):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        if isinstance(node, ast.JoinedStr):
            text = "".join(v.value if isinstance(v, ast.Constant) else
                           f"{{{v.value.id if isinstance(v.value, ast.Name) else 'x'}}}" for v in node.values)
            out.update((t, function) for t in _WRITE.findall(text))
            return
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            out.update((t, function) for t in _WRITE.findall(node.value))
        for child in ast.iter_child_nodes(node):
            visit(child, function)
    visit(ast.parse(source), "")
    return out


def foreign_writes(all_sources) -> set:
    """{(module, table)} of the writes of schema 42's tables outside their one writer, and in growth/ and rest/ of a
    table named by a variable outside BY_NAME."""
    out = set()
    for rel, source in all_sources.items():
        if rel == "instance/schema.py":                 # (the migration and its forget triggers)
            continue
        for table, function in written(source):
            if WRITERS.get(table, rel) != rel or (table.startswith("{") and rel.startswith(("growth/", "rest/"))
                                                  and (rel, function) not in BY_NAME):
                out.add((rel, table))
    return out


# ---- who writes a row of `meta` ----------------------------------------------------------------------------------
_META = re.compile(r"\b(?:INSERT(?:\s+OR\s+\w+)?\s+INTO|REPLACE\s+INTO|UPDATE(?:\s+OR\s+\w+)?|DELETE\s+FROM)\s+"
                   r"[\"`\[]?(?:main\.)?meta\b", re.IGNORECASE)
_IN_SQL = re.compile(r"(?:\bkey\s*=\s*|\bVALUES\s*\(\s*)'([^']*)'", re.IGNORECASE)
_ANY = "?"                                              # a key the source does not say


def constants(source) -> dict:
    """{name: text} of a module's top level constants that are a text, in one assignment or several at once."""
    out = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                pairs = zip(target.elts, node.value.elts) if isinstance(target, ast.Tuple) and isinstance(
                    node.value, ast.Tuple) else [(target, node.value)]
                out |= {n.id: v.value for n, v in pairs
                        if isinstance(n, ast.Name) and isinstance(v, ast.Constant) and isinstance(v.value, str)}
    return out


def meta_keys(source, rel, all_sources) -> set:
    """{(function, key)} of every statement in a module that writes a row of `meta`: the key in the SQL, or its value where
    one of the statement's parameters is a constant of this module or of the one it is imported from; `?` where the source
    does not say."""
    tree, own = ast.parse(source), constants(source)
    package = Path(rel).parent.parts
    modules, names = {}, dict(own)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            base = [*(package[:len(package) - node.level + 1] if node.level else []),
                    *((node.module or "").removeprefix("neuroscifi.").split(".") if node.module else [])]
            for alias in node.names:
                name = alias.asname or alias.name
                if (whole := "/".join([*base, alias.name]) + ".py") in all_sources:
                    modules[name] = constants(all_sources[whole])
                elif (text := constants(all_sources.get("/".join(base) + ".py", "")).get(alias.name)) is not None:
                    names[name] = text
    out = set()

    def said(node):
        if isinstance(node, ast.Constant):
            return node.value if isinstance(node.value, str) else None
        if isinstance(node, ast.Name):
            return names.get(node.id)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            return modules.get(node.value.id, {}).get(node.attr)
        return None

    def text(node):
        """The SQL an expression spells: its constants, those of a sum and of a formatted text included."""
        return " ".join(n.value for n in ast.walk(node) if isinstance(n, ast.Constant) and isinstance(n.value, str))

    def visit(node, function):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            function = node.name
        if isinstance(node, ast.Call) and node.args and not isinstance(node.args[0], ast.Lambda) and _META.search(
                re.sub(r"\s+", " ", text(node.args[0]))):
            keys = _IN_SQL.findall(text(node.args[0]))
            if not keys and len(node.args) > 1:
                given = node.args[1].elts if isinstance(node.args[1], (ast.Tuple, ast.List)) else [node.args[1]]
                # the key is the first parameter of an insert or a delete, the last of an update
                place = -1 if re.search(r"\bUPDATE\b.*\bmeta\s+SET\b", text(node.args[0]), re.IGNORECASE) else 0
                keys = [said(given[place]) or _ANY]
            out.update((function, key) for key in keys or [_ANY])
            return
        elif isinstance(node, ast.Constant) and isinstance(node.value, str) and _META.search(re.sub(r"\s+", " ", node.value)):
            out.add((function, _ANY))                   # (a statement kept in a name, to be run elsewhere)
        for child in ast.iter_child_nodes(node):
            visit(child, function)
    visit(tree, "")
    return out
