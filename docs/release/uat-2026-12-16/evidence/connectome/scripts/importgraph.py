"""Import graph over src/neuroscifi: fan-in, test-only modules, functions >300 lines."""
import ast, os, sys, json, collections
ROOT = sys.argv[1]; SRC = os.path.join(ROOT, "src"); PKG = "neuroscifi"
mods = {}
for d, _, fs in os.walk(os.path.join(SRC, PKG)):
    for f in fs:
        if f.endswith(".py"):
            p = os.path.join(d, f); rel = os.path.relpath(p, SRC)[:-3].replace(os.sep, ".")
            if rel.endswith(".__init__"): rel = rel[:-9]
            mods[rel] = p
def imports(path, cur):
    try: t = ast.parse(open(path, encoding="utf8").read())
    except Exception: return set(), []
    out = set(); pkg = cur if path.endswith("__init__.py") else cur.rpartition(".")[0]
    for n in ast.walk(t):
        if isinstance(n, ast.Import):
            for a in n.names: out.add(a.name)
        elif isinstance(n, ast.ImportFrom):
            if n.level:
                base = pkg.split(".")
                base = base[:len(base) - (n.level - 1)]
                b = ".".join(base + ([n.module] if n.module else []))
            else: b = n.module or ""
            out.add(b)
            for a in n.names: out.add(b + "." + a.name)
    fl = [(n.name, n.lineno, n.end_lineno - n.lineno + 1) for n in ast.walk(t)
          if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.end_lineno - n.lineno + 1 > 300]
    return {i for i in out if i in mods}, fl
src_in = collections.defaultdict(set); big = {}
for m, p in mods.items():
    ims, fl = imports(p, m)
    if fl: big[m] = fl
    for i in ims:
        if i != m: src_in[i].add(m)
# test importers
test_in = collections.defaultdict(set)
for d, _, fs in os.walk(os.path.join(ROOT, "tests")):
    for f in fs:
        if f.endswith(".py"):
            p = os.path.join(d, f)
            try: t = ast.parse(open(p, encoding="utf8").read())
            except Exception: continue
            for n in ast.walk(t):
                names = []
                if isinstance(n, ast.Import): names = [a.name for a in n.names]
                elif isinstance(n, ast.ImportFrom) and n.module and not n.level:
                    names = [n.module] + [n.module + "." + a.name for a in n.names]
                for x in names:
                    if x in mods: test_in[x].add(os.path.relpath(p, ROOT))
# package-level: a module imported via its package __init__ re-export counts via from pkg import mod (handled by pkg.name)
res = {"fanin": {m: len(src_in[m]) for m in mods}, "test_fanin": {m: len(test_in[m]) for m in mods},
       "importers": {m: sorted(src_in[m]) for m in mods}, "big": big,
       "lines": {m: sum(1 for _ in open(p, encoding="utf8", errors="ignore")) for m, p in mods.items()}}
json.dump(res, open(sys.argv[2], "w"))
