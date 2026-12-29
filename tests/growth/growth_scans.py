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
