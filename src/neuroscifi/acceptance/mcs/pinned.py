"""The pinned product files (PREREGISTRATION 11, Correction 45 part B; ARCHITECTURE 12.4 item 5 and 16.2; EVALUATION_PLAN
10 step 9 and 11). Measurement only.

The list is derived, never written by hand. It is the union of
  (a) every `neuroscifi` module in `sys.modules` after `import neuroscifi.mcs.session` (ENTRY: the one pass of the
      product path, session.once, which reaches the lifecycle, the limits and the sentinel; the critic's ruling of
      pass 10, Correction 48; before it, `neuroscifi.mcs.plasticity`) in a fresh interpreter at the freeze, joined
      with the static import closure of ENTRY over the freeze's tree, function bodies included (`closure`; the
      critic's ruling Q31; a file of it that imports by a name that is not a literal refuses the freeze)
      (`loaded`), and
  (b) every module under src/neuroscifi/ outside acceptance/ that the M1 arm reported importing at the rehearsal at the
      freeze (Correction 40's report; `reported`),
each as a path relative to the repository root in posix form, sorted, with the SHA-256 of its blob at the freeze, so
that two machines derive byte-identical lists. Part (a) must hold REQUIRED (the mechanism and the registry), or the
derivation is refused (pass 10b): an ENTRY whose imports became lazy would otherwise pin less, silently.

Isolation. The derivation runs in a child interpreter started as `command()` builds it: `python -I -B -S` with a fresh
bytecode cache (`-X pycache_prefix=`, which is PYTHONPYCACHEPREFIX in the form isolated mode reads: -I ignores every
PYTHON* variable), in an environment that is exactly ENVIRONMENT (FIXED, and HOME and TMPDIR set to a fresh empty
directory): nothing of the caller's environment reaches it. -S is this lane's addition to the registered `-I -B` (the
stricter reading: with it no `.pth` file and no `sitecustomize` runs; the interpreter's site-packages directories are
put on the path after the freeze's tree, plainly, without processing any `.pth`). The module files are the freeze's:
the tree is the freeze commit's `src/`, extracted from git into a fresh directory (never the working tree, never an
installed copy), put first on the path; every `neuroscifi` module must have a `.py` file inside it (refused: a
namespace package, a sourceless `.pyc`, a file outside the tree), every pinned path must be a regular file in the
freeze (refused: a symlink), and no other module may be loaded from that tree (refused: a file of the freeze that
shadows a module of another package). Every arm at a look and at a rehearsal starts the same way (the harness
contract, final.py): its report carries `isolation`, which must equal isolation_expected().

What a look trusts here (PREREGISTRATION 11, the trust paragraph; Correction 46 A.5, as the independent reviewer
confirmed it):
  - the harness's own report: each arm reports the isolation it started in and the modules it imported. The tool
    checks the reports, not that they are true: an arm that reported an isolation it did not use, or fewer imports
    than it made (or that imported a pinned module after reporting), is not found. The harness's code is pinned with
    the measurement package and reviewed; that is the guard;
  - the mechanism not hiding a module: code of the mechanism that deleted an entry from `sys.modules`, or rewrote a
    module's `__file__`, would keep that module out of part (a) and out of the arm's report. Nothing mechanical finds
    it; it rests on the review of the mechanism's code;
  - found, not trusted: an unpinned product import by M1 at a look (the candidate's fault), and an isolation report
    that is not the expected one (own control "isolation", or the candidate's fault).
Where a look reproduces (Correction 46 A.4): a set drawn again and a replay compared field by field are guaranteed
only on the platform (machine()), Python minor version and numpy where the rehearsal ran (runtime()); seal open,
complete, the look and a replay refuse elsewhere, and verify reports it ("run verify on the recorded platform").
"""
from __future__ import annotations

import ast
from collections.abc import Mapping
import copy
import hashlib
import importlib.metadata
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import site
import subprocess
import sys
import tarfile
import tempfile

from . import seal

Refused = seal.Refused
ENTRY = "neuroscifi.mcs.session"           # PREREGISTRATION, Correction 45 part (a): the module imported
PACKAGE = "src/neuroscifi/"                   # what is pinned: modules under it ...
EXCLUDED = "src/neuroscifi/acceptance/"       # ... outside the measurement code (Correction 45 part (b))
FLAGS = ("-I", "-B", "-S")                    # Correction 45: `python -I -B`; -S the stricter reading (module docstring)
FIXED = {"PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "LC_ALL": "C.UTF-8", "TZ": "UTC"}
ENVIRONMENT = tuple(sorted((*FIXED, "HOME", "TMPDIR")))   # the fixed list: nothing else reaches a child
REGULAR_MODES = ("100644", "100755")
REQUIRED = ("src/neuroscifi/mcs/plasticity.py", "src/neuroscifi/mcs/registry.py")   # always in part (a) (pass 10b)
_CACHE: dict = {}
CHILD = """
import json, os, sys
args = json.loads(sys.argv[1])
sys.path.insert(0, args["src"])
sys.path.extend(args["site"])
import importlib
importlib.import_module(args["entry"])
src = os.path.realpath(args["src"]) + os.sep
mods, shadow = [], []
for name, m in sorted(sys.modules.items()):
    f = getattr(m, "__file__", None)
    if name == "neuroscifi" or name.startswith("neuroscifi."):
        mods.append([name, f])
    elif isinstance(f, str) and os.path.realpath(f).startswith(src):
        shadow.append([name, f])
print(json.dumps({"modules": mods, "shadow": shadow, "isolation": %s}))
"""
# Part (a)'s static half (the critic's ruling Q31, REPLACE): the import closure of ENTRY over the freeze's tree, read
# with `ast`, never run. Every `import` and `from ... import` statement of a file in the closure is followed, at any
# depth (module level, function and class bodies, `if TYPE_CHECKING:`, try / except), relative imports resolved
# against the file's package; only modules of the `neuroscifi` package are followed, each with its parent packages'
# __init__.py (importing a module runs them). `from P import name` follows P.name when the tree has that module;
# `from P import *` of a package follows every module directly in it (pinning more never eases the test). A name the
# tree has no file for is not followed (it could not be loaded from the freeze either); where both P.py and
# P/__init__.py exist the package is followed, as Python imports it. A literal `importlib.import_module("x")`,
# `importlib.util.find_spec("x")`, `__import__("x")` or `importlib.resources.files("x")` (and the older
# importlib.resources functions, RESOURCE_IMPORTERS) is followed like `import x`. The walk never enters
# neuroscifi/acceptance/ (Q31: "outside acceptance/"). Names are resolved through the file's own imports: `import sys
# as s` makes `s.modules` sys.modules, `from unittest import mock` makes `mock.patch` unittest.mock.patch.
#
# The freeze is REFUSED (closure(), one plain sentence naming each file and line) when a file of the closure:
#   - calls import_module, find_spec or __import__ with a first argument that is not a string literal, or with a
#     relative name whose `package=` is not one; or takes one of them without calling it (an attribute
#     `x.import_module` not called, `__import__` not called, a from-import of one under another name or not called):
#     an alias would hide the call;
#   - reaches a loader that runs a file by its path (DYNAMIC_NAMES), as an attribute
#     (`importlib.util.spec_from_file_location`), by a from-import of that name, or by getattr with that literal
#     name; or reaches exec_module, load_module or reload (LOADER_METHODS) on importlib, imp or a receiver named like
#     a loader, spec, importer or finder (an attribute `.reload` of anything else is not refused); or imports runpy,
#     zipimport, imp or pkgutil (DYNAMIC_MODULES);
#   - calls exec, eval or compile (bare, or builtins.exec and the like) on anything but a string literal (a literal is
#     parsed and its imports followed), or takes one of them without calling it (`f = eval`);
#   - uses `sys.modules` (however it was imported) other than by a literal key (a subscript, or .get, .pop,
#     .setdefault, .__getitem__ with a literal), a membership test (`in`) or .keys();
#   - changes the import path or its hooks: sys.path, sys.meta_path, sys.path_hooks, sys.path_importer_cache (an
#     assignment, an augmented assignment, a subscript assignment or deletion, a call of insert, append, extend,
#     remove, pop, clear, update or setdefault on it, or taking it as a value under another name);
#   - calls getattr with a name that is not a literal on importlib, builtins, sys, pkgutil, runpy, imp, zipimport or
#     pydoc (GETATTR_ROOTS) or on a `neuroscifi` PACKAGE (an __init__.py), reached by a plain or a dotted name: that
#     reaches any of its submodules already loaded, by whoever loaded it (on a plain module getattr reaches only what
#     that module's own code bound, which its own imports, walked, account for); or getattr with a literal name that
#     names an import function (as above, and exec, eval, compile, getattr and vars on builtins; modules, path,
#     meta_path and path_hooks on sys); or vars() or `.__dict__` of one of GETATTR_ROOTS, or `.__dict__` of a
#     `neuroscifi` package; or uses `__builtins__`;
#   - reaches a standard-library function that imports a module named by a string (BY_STRING: pydoc.locate,
#     pydoc.safeimport, pydoc.importfile, unittest.mock.patch, logging.config.dictConfig, fileConfig and listen,
#     importlib.metadata.entry_points and EntryPoint, pkg_resources' entry points), or any attribute `.entry_points`
#     (an entry point's .load() imports by name); or calls importlib.resources.files (RESOURCE_IMPORTERS) with a
#     package that is not a literal;
#   - imports a module of neuroscifi/acceptance/ (the product never imports the measurement package; tests/mcs/
#     test_boundaries.py forbids it), or a module through a namespace package (a directory with no __init__.py: part
#     (a) refuses one when it is loaded, Correction 45).
# What the walk cannot see, and so the review of the pinned code must: a module reached through an object that was
# not bound by an import (getattr on a function's argument, globals(), vars() or __dict__ of a module reached so, an
# alias of sys.modules or sys.path made through another object), code that is data (a pickle or
# marshal, which may import any module by name; a string handed to a child process, multiprocessing's spawn; a string
# annotation that typing.get_type_hints evaluates; a test loader's loadTestsFromName; xml.sax.make_parser's parser
# list; codecs' search functions; timeit, cProfile, profile, pdb or trace given a string; site.addsitedir and the
# .pth files it reads), a third-party importer outside the standard library, a C extension (ctypes reaching
# PyImport_ImportModule), and a module that deletes itself from sys.modules or rewrites __file__ (as the module
# docstring says of part (a)).
DYNAMIC_NAMES = ("spec_from_file_location", "spec_from_loader", "module_from_spec", "run_module", "run_path",
                 "SourceFileLoader", "SourcelessFileLoader", "ExtensionFileLoader", "zipimporter")
LOADER_METHODS = ("exec_module", "load_module", "reload")
DYNAMIC_MODULES = ("runpy", "zipimport", "imp", "pkgutil")
_IMPORTERS = ("import_module", "find_spec", "__import__")
RESOURCE_IMPORTERS = tuple(f"importlib.resources.{n}" for n in (
    "files", "open_text", "open_binary", "read_text", "read_binary", "path", "contents", "is_resource"))
BY_STRING = ("pydoc.locate", "pydoc.safeimport", "pydoc.importfile", "unittest.mock.patch", "mock.patch",
             "logging.config.dictConfig", "logging.config.fileConfig", "logging.config.listen",
             "importlib.metadata.entry_points", "importlib.metadata.EntryPoint", "importlib_metadata.entry_points",
             "pkg_resources.iter_entry_points", "pkg_resources.load_entry_point", "pkg_resources.EntryPoint")
CODE_RUNNERS = ("builtins.exec", "builtins.eval", "builtins.compile")
IMPORT_STATE = ("sys.path", "sys.meta_path", "sys.path_hooks", "sys.path_importer_cache")
GETATTR_ROOTS = ("importlib", "builtins", "sys", "pkgutil", "runpy", "imp", "zipimport", "pydoc")
_BUILTIN_NAMES = ("exec", "eval", "compile", "__import__", "getattr", "vars")
_CHANGES = ("insert", "append", "extend", "remove", "pop", "clear", "update", "setdefault", "__setitem__",
            "__delitem__", "__iadd__")
_LOADERISH = re.compile(r"(?i)loader|spec|importer|finder")


def _module_file(src: Path, name: str) -> Path | None:
    """The .py file of module `name` in the tree `src` (a package's __init__.py, which Python imports before a
    module file of the same name, or a module file), or None."""
    base = src.joinpath(*name.split("."))
    for path in (base / "__init__.py", base.with_suffix(".py")):
        if path.is_file():
            return path
    return None


def _namespace(src: Path, name: str) -> bool:
    """Whether `name` is a namespace package of the tree: a directory with no __init__.py and no module file."""
    base = src.joinpath(*name.split("."))
    return base.is_dir() and not (base / "__init__.py").is_file() and not base.with_suffix(".py").is_file()


def _measurement(name: str) -> bool:
    return name == "neuroscifi.acceptance" or name.startswith("neuroscifi.acceptance.")


def _ours(name: str | None) -> bool:
    return isinstance(name, str) and (name == "neuroscifi" or name.startswith("neuroscifi."))


def _literal(node) -> str | None:
    return node.value if isinstance(node, ast.Constant) and isinstance(node.value, str) else None


def _imports(tree, name: str, is_package: bool, where: str) -> tuple[set, list, list]:
    """({(module, (names imported from it) or None)} every import of a parsed file reaches, [refusals as
    "file:line: what"], [(line, local name, module) of each getattr by a non-literal name on a name bound by
    importing a `neuroscifi` module]); `name` is the file's module, `where` its path for the sentences."""
    package = name if is_package else name.rpartition(".")[0]
    found, refused, reaches = set(), [], []
    mods: dict = {}                                 # local name -> the dotted module (or member) an import bound to it
    importers = set()                               # local names of importers taken by a from-import

    def absolute(module: str | None, level: int) -> str | None:
        if not level:
            return module
        parts = package.split(".") if package else []
        if level - 1 >= len(parts):
            return None                             # beyond the top package: it cannot be imported
        head = ".".join(parts[:len(parts) - (level - 1)])
        return f"{head}.{module}" if module else head

    def no(node, what):
        refused.append(f"{where}:{node.lineno}: {what}")

    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.add((alias.name, None, node.lineno))
                if alias.asname:
                    mods[alias.asname] = alias.name
                else:
                    mods[alias.name.split(".")[0]] = alias.name.split(".")[0]
                if alias.name.split(".")[0] in DYNAMIC_MODULES:
                    no(node, f"imports {alias.name}, which loads modules by a name or a path")
        elif isinstance(node, ast.ImportFrom):
            module = absolute(node.module, node.level)
            if module is None:
                continue
            found.add((module, tuple(a.name for a in node.names), node.lineno))
            if module.split(".")[0] in DYNAMIC_MODULES:
                no(node, f"imports from {module}, which loads modules by a name or a path")
            for alias in node.names:
                if alias.name != "*":
                    mods[alias.asname or alias.name] = f"{module}.{alias.name}"
                if alias.name in DYNAMIC_NAMES or alias.name in LOADER_METHODS and module.split(".")[0] in (
                        "importlib", "imp"):
                    no(node, f"imports {alias.name}, which runs a module by its path or again")
                elif f"{module}.{alias.name}" in BY_STRING or alias.name == "entry_points":
                    no(node, f"imports {module}.{alias.name}, which imports a module named by a string")
                elif alias.name in _IMPORTERS:
                    if alias.asname and alias.asname != alias.name:
                        no(node, f"imports {alias.name} as {alias.asname} (an alias would hide the import)")
                    importers.add(alias.asname or alias.name)
    parent = {id(child): node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)}
    calls = {id(n.func) for n in ast.walk(tree) if isinstance(n, ast.Call)}

    def dotted(node) -> str | None:
        """The dotted name `node` reaches through this file's imports (bare exec, eval, compile, __import__,
        getattr and vars as builtins.*), or None."""
        if isinstance(node, ast.Name):
            return mods.get(node.id) or (f"builtins.{node.id}" if node.id in _BUILTIN_NAMES else None)
        if isinstance(node, ast.Attribute):
            head = dotted(node.value)
            return f"{head}.{node.attr}" if head else None
        return None

    def root(node) -> str:
        return (dotted(node) or "").split(".")[0]

    def loaderish(node) -> bool:
        return root(node) in ("importlib", "imp") or bool(_LOADERISH.search(ast.unparse(node)))

    for node in ast.walk(tree):
        up = parent.get(id(node))
        here = dotted(node) if isinstance(node, (ast.Name, ast.Attribute)) else None
        if isinstance(node, ast.Attribute) and node.attr in DYNAMIC_NAMES or isinstance(node, ast.Attribute) and \
                node.attr in LOADER_METHODS and loaderish(node.value):
            no(node, f"reaches {node.attr}, which runs a module by its path or again")
        elif id(node) not in calls and (isinstance(node, ast.Attribute) and node.attr in _IMPORTERS or isinstance(
                node, ast.Name) and (node.id == "__import__" or node.id in importers)):
            no(node, f"takes {getattr(node, 'attr', None) or node.id} without calling it (an alias would hide the "
                     "import)")
        elif here in CODE_RUNNERS and id(node) not in calls and isinstance(node.ctx, ast.Load):
            no(node, f"takes {here.split('.')[-1]} without calling it (an alias would hide the call)")
        elif here in BY_STRING or isinstance(node, ast.Attribute) and node.attr == "entry_points":
            no(node, f"reaches {here or node.attr}, which imports a module named by a string")
        elif here in RESOURCE_IMPORTERS and id(node) not in calls:
            no(node, f"takes {here} without calling it (an alias would hide the import)")
        elif isinstance(node, ast.Name) and node.id == "__builtins__":
            no(node, "reaches __builtins__, which holds the import functions")
        elif isinstance(node, ast.Attribute) and node.attr == "__dict__" and root(node.value) in GETATTR_ROOTS:
            no(node, f"reads the namespace of {root(node.value)} by __dict__")
        elif isinstance(node, ast.Attribute) and node.attr == "__dict__" and _ours(dotted(node.value)):
            reaches.append((node.lineno, ast.unparse(node.value), dotted(node.value), "by its __dict__"))
        elif here == "sys.modules" and isinstance(node.ctx, ast.Load):
            if isinstance(up, ast.Subscript) and up.value is node:
                if _literal(up.slice) is None:
                    no(node, "reads sys.modules by a name that is not a literal")
            elif isinstance(up, ast.Attribute) and up.value is node and up.attr in (
                    "get", "pop", "setdefault", "__getitem__", "keys") and id(up) in calls:
                call = parent.get(id(up))
                if up.attr != "keys" and (not call.args or _literal(call.args[0]) is None):
                    no(node, f"reads sys.modules by a name that is not a literal (.{up.attr})")
            elif not (isinstance(up, ast.Compare) and node in up.comparators):
                no(node, "takes sys.modules as a value (an alias would hide a read by a name that is not a literal)")
        elif here in IMPORT_STATE:
            if not isinstance(node.ctx, ast.Load) or isinstance(up, ast.Subscript) and up.value is node and not \
                    isinstance(up.ctx, ast.Load) or isinstance(up, ast.Attribute) and up.value is node and \
                    up.attr in _CHANGES or isinstance(up, (ast.Assign, ast.AnnAssign, ast.NamedExpr)) and \
                    up.value is node:
                no(node, f"changes {here}, where imports are looked for")
        if not isinstance(node, ast.Call):
            continue
        f = node.func
        fname = f.attr if isinstance(f, ast.Attribute) else f.id if isinstance(f, ast.Name) else None
        called = dotted(f)
        first = node.args[0] if node.args else None
        if fname in _IMPORTERS and (isinstance(f, ast.Attribute) or fname == "__import__" or fname in importers):
            target = _literal(first)
            pkg = next((k.value for k in node.keywords if k.arg == "package"), None)
            if target is None:
                no(node, f"calls {fname} with a name that is not a literal")
            elif target.startswith("."):
                rest = target.lstrip(".")
                level = len(target) - len(rest)
                base = (_literal(pkg) or "").split(".")
                if _literal(pkg) is None:
                    no(node, f"calls {fname} with a relative name and a package that is not a literal")
                elif level - 1 < len(base):
                    head = ".".join(base[:len(base) - (level - 1)])
                    found.add((f"{head}.{rest}" if rest else head, None, node.lineno))
            else:
                found.add((target, None, node.lineno))
        elif called in RESOURCE_IMPORTERS and (node.args or node.keywords):
            target = _literal(first if first is not None else next(
                (k.value for k in node.keywords if k.arg in ("anchor", "package")), None))
            if target is None:
                no(node, f"calls {called} with a package that is not a literal")
            else:
                found.add((target, None, node.lineno))
        elif called in CODE_RUNNERS:
            text = _literal(first)
            if text is None:
                no(node, f"calls {fname} on code that is not a literal")
            else:
                try:
                    more, worse, further = _imports(ast.parse(text), name, is_package, where)
                except SyntaxError:
                    more, worse, further = set(), [], []
                found |= more
                refused += worse
                reaches += further
        elif called == "builtins.vars" and first is not None and root(first) in GETATTR_ROOTS:
            no(node, f"reads the namespace of {root(first)} by vars()")
        elif called == "builtins.getattr" and len(node.args) >= 2:
            attr, of = _literal(node.args[1]), dotted(first) or ""
            if attr in DYNAMIC_NAMES or attr in _IMPORTERS or attr in LOADER_METHODS and loaderish(first) or \
                    of == "builtins" and attr in _BUILTIN_NAMES + ("__dict__",) or of == "sys" and attr in (
                    "modules", "path", "meta_path", "path_hooks") or attr == "entry_points" or \
                    f"{of}.{attr}" in BY_STRING + RESOURCE_IMPORTERS:
                no(node, f"reaches {attr} by getattr, which runs or imports a module by a name")
            elif attr is None and of.split(".")[0] in GETATTR_ROOTS:
                no(node, f"calls getattr on {of} with a name that is not a literal, which can reach an import "
                         "function")
            elif attr is None and _ours(of):
                reaches.append((node.lineno, ast.unparse(first), of, "by getattr with a name that is not a literal"))
    return found, refused, reaches


def closure(src: Path, entry: str | None = None) -> list[str]:
    """Part (a)'s static half: the paths, relative to the tree's parent ("src/..."), of every module of the `neuroscifi`
    package the import closure of `entry` reaches in the tree `src` (the comment above DYNAMIC_NAMES), sorted. Refused,
    naming every file and line, when a file of the closure imports by a name that is not a literal."""
    src, entry = Path(src), entry or ENTRY
    todo, seen, refused = [entry], {}, []
    while todo:
        name = todo.pop()
        if name in seen or not _ours(name) or _measurement(name):     # never walked: Q31, "outside acceptance/"
            continue
        path = _module_file(src, name)
        seen[name] = path
        if path is None:
            continue
        parts = name.split(".")
        todo += [".".join(parts[:i]) for i in range(1, len(parts))]
        rel = "src/" + path.relative_to(src).as_posix()
        try:
            tree = ast.parse(path.read_bytes(), filename=rel)
        except (SyntaxError, ValueError) as exc:
            raise Refused(f"{rel} at the freeze cannot be read as Python ({exc}): its imports cannot be followed") \
                from None
        found, worse, reaches = _imports(tree, name, path.name == "__init__.py", rel)
        refused += worse
        for line, local, module, how in reaches:
            target = _module_file(src, module)
            if target is not None and target.name == "__init__.py":
                refused.append(f"{rel}:{line}: reaches into the package {local} ({module}) {how}")
        for module, names, line in sorted(found, key=lambda f: (f[0], f[2], str(f[1]))):
            if not _ours(module):
                continue
            wrong = None
            for whole in [module] + [f"{module}.{n}" for n in names or () if n != "*"]:
                parts = whole.split(".")
                for prefix in (".".join(parts[:i]) for i in range(2, len(parts) + 1)):
                    if _measurement(prefix):
                        wrong = f"imports {whole}, of the measurement package: the product never imports it"
                    elif _namespace(src, prefix):
                        wrong = f"imports {whole} through the namespace package {prefix} (a directory with no " \
                                "__init__.py), which part (a) refuses"
                    if wrong:
                        break
                if wrong:
                    break
            if wrong:
                refused.append(f"{rel}:{line}: {wrong}")
                continue
            todo.append(module)
            target = _module_file(src, module)
            if names and target is not None and target.name == "__init__.py":
                if "*" in names:
                    todo += [f"{module}.{p.stem}" for p in sorted(target.parent.glob("*.py")) if p.stem != "__init__"]
                    todo += [f"{module}.{p.parent.name}" for p in sorted(target.parent.glob("*/__init__.py"))]
                todo += [f"{module}.{n}" for n in names if n != "*" and _module_file(src, f"{module}.{n}")]
    if refused:
        raise Refused(f"the freeze imports by a name that is not a literal (or in a way the static walk cannot "
                      f"follow) in the closure of {entry}, so its pinned files cannot be derived (the critic's ruling "
                      f"Q31): {'; '.join(sorted(set(refused)))}. Make each import a literal import statement of a "
                      "product module, then freeze again.")
    return sorted("src/" + p.relative_to(src).as_posix() for p in seen.values() if p is not None)


def minor(version: str | None = None) -> str:
    """The Python minor version, "3.12", of `version` (default: the running interpreter's)."""
    parts = (version or python()).split(".")
    return ".".join(parts[:2])


def python() -> str:
    """The Python version an arm's interpreter reports (PROBE), recorded in the open line (Corrections 45, 47)."""
    return _probe()["python"]


# What an arm's interpreter is (Corrections 46 and 47): read in a child started exactly as an arm starts (command(),
# environment()), so that nothing of the caller's environment (NPY_DISABLE_CPU_FEATURES or another NPY_* variable, a
# PYTHONPATH with another numpy) changes it. One string for the platform: the operating system (sys.platform), the
# architecture (platform.machine()), the C library that holds libm with its version (platform.libc_ver(); on macOS libm
# is in libSystem, named by the macOS version), and the CPU features numpy was built for and dispatches to on this CPU
# (its exp and log loops differ with them), e.g. "linux;aarch64;glibc 2.43;numpy simd NEON,ASIMD;dispatch ASIMDHP,SVE".
# A part that cannot be read is "unknown", and an "unknown" part never equals anything (Correction 47).
#
# Which numpy is loaded (passes 10b and 10c, the review's M1 and MEDIUM): numpy's own strings (version, build,
# dispatch) are the same for a copy of numpy whose Python was changed, so numpy_identity() also reads where the numpy
# package was loaded from (the real path of its directory) and the SHA-256 of EVERY compiled file (NUMPY_COMPILED:
# *.so, versioned *.so.N, *.pyd, *.dylib) under that directory and under its sibling `numpy.libs` (the bundled
# OpenBLAS and libgfortran of a wheel; outside the numpy directory, so its path does not cover them), keyed by the
# path relative to the directory above, sorted; "unknown" for a file that cannot be read. Everything compiled that
# `import numpy` can load is there, not only the draw's path. It costs about 25 ms here (21 files, 38.5 MB; measured
# 2026-12-01), once per process. The same text is run by the tool (_tool_numpy), by the child started as an arm starts
# (PROBE) and, through REPORT, by every arm's child, so all are read by one rule.
NUMPY_COMPILED = r"\.(so(\.[0-9]+)*|pyd|dylib)$"
NUMPY_READ = f"NUMPY_COMPILED = {NUMPY_COMPILED!r}\n" + r'''
def numpy_identity():
    import hashlib, os, re
    try:
        import numpy
        from numpy._core import _multiarray_umath as umath
        baseline = ",".join(umath.__cpu_baseline__) or "none"
        dispatch = ",".join(f for f in umath.__cpu_dispatch__ if umath.__cpu_features__.get(f)) or "none"
        version = numpy.__version__
        path = os.path.realpath(os.path.dirname(numpy.__file__))
    except Exception:
        baseline = dispatch = version = path = "unknown"
    files = {}
    if path != "unknown":
        top = os.path.dirname(path)
        for root in (path, os.path.join(top, "numpy.libs")):
            for folder, _, names in os.walk(root):
                for name in names:
                    if re.search(NUMPY_COMPILED, name):
                        full = os.path.join(folder, name)
                        rel = os.path.relpath(full, top).replace(os.sep, "/")
                        try:
                            with open(full, "rb") as f:
                                files[rel] = hashlib.sha256(f.read()).hexdigest()
                        except OSError:
                            files[rel] = "unknown"
    return {"version": version, "build": "numpy simd " + baseline, "dispatch": "dispatch " + dispatch, "path": path,
            "sha256": dict(sorted(files.items()))}
'''
# What an isolated child reports about itself (the harness's arms return it as `isolation`): the flags of FLAGS, the
# environment's names, a fresh bytecode cache, the Python minor version, and (pass 10c) its numpy_identity(), read
# by the arm's child when it evaluates this expression (the last act of driver_b's child: it needs nothing but this
# text), so that an arm started after numpy changed on disk reports another numpy than the tool's.
REPORT = ("{'isolated': sys.flags.isolated, 'dont_write_bytecode': sys.flags.dont_write_bytecode, "
          "'no_site': sys.flags.no_site, 'environment': sorted(os.environ), "
          "'pycache_prefix': sys.pycache_prefix is not None, 'python': '%d.%d' % sys.version_info[:2], "
          "'numpy': (lambda g: (exec(" + repr(NUMPY_READ) + ", g), g['numpy_identity']())[1])({})}")
PROBE = NUMPY_READ + r"""
import json, platform, sys
sys.path.extend(json.loads(sys.argv[1]))
if sys.platform == "darwin":
    libm = "libSystem macOS " + (platform.mac_ver()[0] or "unknown")
else:
    lib, version = platform.libc_ver()
    libm = lib + " " + version if lib and version else "unknown"
numpy_ = numpy_identity()
text = ";".join([sys.platform, platform.machine() or "unknown", libm, numpy_["build"], numpy_["dispatch"]])
print(json.dumps({"numpy": numpy_["version"], "platform": text, "python": platform.python_version(),
                  "numpy_files": {"path": numpy_["path"], "sha256": numpy_["sha256"]}}))
"""
_READ: dict = {}
exec(NUMPY_READ, _READ)                          # numpy_identity() in this process: the same text as the child's
PARTS = ("the operating system", "the architecture", "the C library (libm)", "numpy's build CPU features",
         "numpy's CPU features dispatched on this CPU")
CURE = ("Run it on the machine recorded in the open line, unchanged since the rehearsal (the same C library version, "
        "the same numpy).")
_RUNTIME: dict = {}


def _probe() -> dict:
    """{numpy, platform, python, numpy_files} as an arm's interpreter sees them (PROBE in a child started as command()
    and environment() build it; numpy_files: where its numpy was loaded from and the SHA-256 of NUMPY_COMPILED); kept
    for the process, since nothing of the caller's environment reaches the child."""
    if sys.executable in _RUNTIME:
        return dict(_RUNTIME[sys.executable])
    sites = json.dumps([p for p in site.getsitepackages() if os.path.isdir(p)])
    with tempfile.TemporaryDirectory(prefix="mcs-runtime-") as tmp:
        try:
            run = subprocess.run(command(Path(tmp), "-c", PROBE, sites), env=environment(Path(tmp)), cwd=tmp,
                                 capture_output=True, timeout=600)
            out = json.loads(run.stdout) if run.returncode == 0 else None
        except (OSError, subprocess.SubprocessError, ValueError):
            out = None
    if not isinstance(out, dict) or sorted(out) != sorted((*RUNTIME, "numpy_files")) or not all(
            isinstance(out[k], str) for k in RUNTIME) or not isinstance(out["numpy_files"], dict):
        raise Refused("this computer's platform, numpy and Python could not be read in an interpreter started as an "
                      "arm starts (Correction 47)")
    _RUNTIME[sys.executable] = out
    return dict(out)


def machine() -> str:
    """The platform recorded beside numpy and python (Corrections 45 to 47), as an arm's interpreter sees it (PROBE)."""
    return _probe()["platform"]


RUNTIME = ("numpy", "platform", "python")     # where a run ran (Correction 46): python compared by minor version


def unreadable(text) -> list[str]:
    """The PARTS of a platform string that could not be read ("unknown"); all of them for a string not of five parts."""
    parts = text.split(";") if isinstance(text, str) else []
    if len(parts) != len(PARTS):
        return list(PARTS)
    return [name for name, part in zip(PARTS, parts) if part == "unknown" or part.endswith(" unknown")]


def known() -> None:
    """Refused when a part of this computer's platform, or numpy's version, could not be read (Correction 47): two such
    computers could not be told apart. Called at the rehearsal and at seal open, where a refusal spends nothing."""
    here = runtime()
    missing = unreadable(here["platform"]) + (["numpy's version"] if here["numpy"] == "unknown" else [])
    if missing:
        raise Refused(f"{', '.join(missing)} could not be read on this computer, so it could not be told from another: "
                      "a rehearsal and a look run only on a computer whose platform can be read (Correction 47)")
    one_numpy()


def _tool_numpy() -> dict:
    """The numpy of this process, the tool's, which draws the set (numpy_identity, NUMPY_READ): its version, build and
    dispatched CPU features in the form of the platform string's numpy parts, the real path of its package directory,
    and the SHA-256 of every compiled file of NUMPY_COMPILED. Read once, the first time it is asked, and kept for the
    process: what the tool loaded then is what it draws with, so an arm whose numpy changed on disk afterwards reports
    another numpy than this (isolation_expected, pass 10c)."""
    if "identity" not in _TOOL:
        _TOOL["identity"] = _READ["numpy_identity"]()
    return copy.deepcopy(_TOOL["identity"])


_TOOL: dict = {}
# Refused in the tool's own environment (one_numpy): variables that change which numpy, which Python or which compiled
# library the tool's process loads, or how numpy's libraries compute, while the arms (ENVIRONMENT) never see them: the
# dynamic loader's (LD_PRELOAD, LD_LIBRARY_PATH, LD_AUDIT, GLIBC_TUNABLES; on macOS DYLD_*), numpy's, and those of
# the BLAS libraries numpy may use (OpenBLAS, its legacy GOTO_*, MKL, OpenMP, Apple Accelerate's VECLIB_*).
TOOL_VARIABLES = ("PYTHONPATH", "PYTHONHOME", "LD_PRELOAD", "LD_LIBRARY_PATH", "LD_AUDIT", "GLIBC_TUNABLES")
TOOL_PREFIXES = ("NPY_", "OPENBLAS_", "GOTO_", "MKL_", "OMP_", "VECLIB_", "DYLD_")


def one_numpy() -> None:
    """Refused unless the tool's numpy (it draws the set) and the arms' numpy (read as an arm starts, PROBE) are one
    numpy: the same version, build and dispatched CPU features (the critic's ruling of pass 10, Correction 48), loaded
    from the same directory, with the same compiled files (NUMPY_COMPILED, under numpy's directory and numpy.libs;
    passes 10b and 10c). Refused first when the tool's own environment sets a variable that changes which numpy or
    which compiled library loads, or how it computes (TOOL_VARIABLES, TOOL_PREFIXES): the arms start without any.
    Called at the rehearsal, seal open, seal complete and the look, before anything is written or drawn, and by seal
    verify before it draws a set again (final.redraw_problems). Every arm's child reports its own numpy_identity()
    (REPORT), which must equal the tool's (isolation_expected): an arm that loaded another numpy voids the look before
    the valid line, or is the candidate's fault after it.

    What remains trusted: this compares files, paths and strings, not behaviour.
      - Python code run inside the tool's process before the draw (a sitecustomize, a `.pth` file's import line, a
        usercustomize) could replace a function of the numpy it loaded; nothing here sees it.
      - numpy's Python files could be edited in place: the arms then load the same edited files (one numpy, but not
        numpy's); only the compiled files are hashed.
      - The compiled code loaded from outside numpy's directory and numpy.libs is not hashed: the dynamic loader,
        libc, libm, libstdc++, libgcc_s, libz, libpthread, libdl, librt and libutil where they are separate
        libraries, and a system BLAS if numpy were built against one. The platform string names the C library's
        version only, so a library replaced on disk is seen only when that version changes. Of the loader's
        variables, LD_PRELOAD, LD_LIBRARY_PATH, LD_AUDIT and GLIBC_TUNABLES are refused by name and every DYLD_*
        by prefix (TOOL_VARIABLES, TOOL_PREFIXES); other LD_* variables are not refused.
      - The interpreter binary (sys.executable) is not hashed: the tool and every arm run the same one (command()).
      - The tool's identity is read once, when first asked, before the draw; each arm's is read by the arm itself at
        its end, so a numpy changed on disk during a look is found at the next arm, and an arm that ran wholly before
        the change and the draw itself are not re-checked; a change and a change back between two arms is not seen.
    The tool's interpreter and its site-packages are the operator's; they are not checked beyond this."""
    named = sorted(k for k in os.environ if k in TOOL_VARIABLES or k.startswith(TOOL_PREFIXES))
    if named:
        raise Refused(f"{', '.join(named)} {'is' if len(named) == 1 else 'are'} set in this shell: the tool draws the "
                      "set with its own numpy and libraries, which must be the arms', and the arms start with no "
                      f"{', '.join(TOOL_VARIABLES)} or {'*, '.join(TOOL_PREFIXES)}* variable. Run `unset "
                      f"{' '.join(named)}` and run the tool again.")
    tool, here = _tool_numpy(), _probe()
    parts = here["platform"].split(";")
    arms = {"version": here["numpy"], "build": parts[3] if len(parts) == 5 else "unknown",
            "dispatch": parts[4] if len(parts) == 5 else "unknown", **here["numpy_files"]}
    theirs = arms.get("sha256") or {}
    differ = [n for n in sorted(set(tool["sha256"]) | set(theirs))
              if tool["sha256"].get(n) != theirs.get(n) or tool["sha256"].get(n) == "unknown"]
    if tool != arms or differ or not tool["sha256"] or "unknown" in (tool["path"], tool["version"]):
        raise Refused(f"the tool's numpy ({tool['version']}; {tool['build']}; {tool['dispatch']}; loaded from "
                      f"{tool['path']}) is not the arms' numpy ({arms['version']}; {arms['build']}; "
                      f"{arms['dispatch']}; loaded from {arms.get('path')})"
                      + (f", their compiled files differ or cannot be read ({', '.join(differ[:3])}"
                         + (f" and {len(differ) - 3} more" if len(differ) > 3 else "") + ")" if differ else "")
                      + ("" if tool["sha256"] else ", no compiled file of the tool's numpy was found")
                      + ": the set is drawn with the tool's and the arms run with theirs, so they must be one numpy. "
                      "Run the tool with the interpreter the arms use.")


def runtime() -> dict:
    """Where an arm runs here: what a rehearsal's output records and a look must match (Correction 46)."""
    return {"numpy": _probe()["numpy"], "platform": machine(), "python": python()}


def runtime_differs(recorded) -> list[str]:
    """The names of RUNTIME on which this computer differs from `recorded` (Python by its minor version); every name
    when `recorded` does not hold them as strings. An "unknown" part, here or recorded, never equals anything."""
    if not isinstance(recorded, Mapping) or not all(isinstance(recorded.get(k), str) for k in RUNTIME):
        return list(RUNTIME)
    here = runtime()

    def differs(k):
        if k == "python":
            return minor(recorded[k]) != minor(here[k])
        if k == "platform":
            return recorded[k] != here[k] or bool(unreadable(recorded[k]) or unreadable(here[k]))
        return recorded[k] != here[k] or "unknown" in (recorded[k], here[k])
    return [k for k in RUNTIME if differs(k)]


# The machine beyond numpy (the critic's rulings Q34 and Q33; PREREGISTRATION's I-1 rule: "from the rehearsal until the
# look's result line the machine must not change"), read in the tool's process, which runs the arms' interpreter
# (one_numpy) and whose environment one_numpy has checked. COMPARED must be equal between the rehearsal's record and
# seal open, seal complete and the look, or each refuses: the interpreter (version, build, compiler, implementation and
# the real path of its binary), the C library's name and version, the installed distributions (the SHA-256 of their
# sorted "name==version" list, so any Python package update is a change), and the operating system's isolation the
# arms could have (Q16: "it does not change between the rehearsal and the look"). RECORDED only: the kernel release
# and the operating system's release (I-1 names the C library and numpy, not the kernel, whose patch releases do not
# change a floating-point result; Q34 asks the operator to hold system updates back and to record it, not to refuse a
# kernel), and the distributions' list itself (from which a difference is named).
SYSTEM_COMPARED = ("python", "python_build", "python_compiler", "implementation", "executable", "libc",
                   "distributions_sha256", "os_isolation")
SYSTEM_RECORDED = ("kernel", "os_release", "distributions")
_SYSTEM: dict = {}


def _os_release() -> str:
    try:
        text = Path("/etc/os-release").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return platform.platform()
    fields = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    return " ".join(fields.get(k, "").strip('"') for k in ("NAME", "VERSION_ID", "BUILD_ID") if fields.get(k)) or \
        platform.platform()


def _executable() -> str:
    """The interpreter's binary as it is recorded (pass 10e, the review's finding 6: its absolute path holds the
    user's home): its real path relative to the real sys.base_prefix (its file name alone when it is not under it),
    then the SHA-256 of its bytes ("unknown" when it cannot be read), e.g. "bin/python3.12 sha256:<64 hex>". Compared
    exactly, as the path was: the hash finds a binary changed in place, which the path did not."""
    real = os.path.realpath(sys.executable)
    base = os.path.realpath(sys.base_prefix)
    rel = os.path.relpath(real, base) if real.startswith(base.rstrip(os.sep) + os.sep) else os.path.basename(real)
    try:
        with open(real, "rb") as fh:
            digest = hashlib.sha256(fh.read()).hexdigest()
    except OSError:
        digest = "unknown"
    return f"{Path(rel).as_posix()} sha256:{digest}"


def system() -> dict:
    """The machine the result depends on beyond numpy (SYSTEM_COMPARED, SYSTEM_RECORDED), read once per process.
    Written into the rehearsal's output and the open line, both pushed: it holds no path under the user's home, no
    user name and no host name (seal.scrub over every text of it, after the fields are built without them)."""
    if "state" not in _SYSTEM:
        names = set()
        for dist in importlib.metadata.distributions():
            name = re.sub(r"[-_.]+", "-", str(dist.metadata.get("Name") or "unknown")).lower()
            names.add(f"{name}=={dist.version or 'unknown'}")
        listing = seal.scrub(sorted(names))
        lib, version = platform.libc_ver()
        state = seal.scrub({
            "python": platform.python_version(), "python_build": " ".join(platform.python_build()),
            "python_compiler": platform.python_compiler(), "implementation": platform.python_implementation(),
            "executable": _executable(), "libc": f"{lib} {version}" if lib else "unknown",
            "os_isolation": namespaces(), "kernel": platform.release(), "os_release": _os_release()})
        _SYSTEM["state"] = {**state, "distributions_sha256": hashlib.sha256("\n".join(listing).encode()).hexdigest(),
                            "distributions": listing}
    return copy.deepcopy(_SYSTEM["state"])


def system_differs(recorded) -> list[str]:
    """What of SYSTEM_COMPARED differs between `recorded` and this machine, each as "name: recorded -> here" (the
    distributions by the names that differ); every name when `recorded` is not such a record."""
    here = system()
    if not isinstance(recorded, Mapping) or not all(isinstance(recorded.get(k), str) for k in SYSTEM_COMPARED):
        return [f"{k}: not recorded" for k in SYSTEM_COMPARED]
    out = []
    for k in SYSTEM_COMPARED:
        if recorded[k] == here[k]:
            continue
        if k == "distributions_sha256":
            old = set(recorded.get("distributions") or []) if isinstance(recorded.get("distributions"), list) else set()
            changed = sorted(old ^ set(here["distributions"]))
            out.append("the installed Python distributions: " + (", ".join(
                (f"was {d}" if d in old else f"now {d}") for d in changed[:6]) or "their list") +
                (f" and {len(changed) - 6} more" if len(changed) > 6 else ""))
        else:
            out.append(f"{k}: {recorded[k]} -> {here[k]}")
    return out


def system_refusal(recorded, where: str) -> None:
    """Refused, in a plain sentence, when this machine is not the one the rehearsal recorded (system_differs)."""
    differ = system_differs(recorded)
    if differ:
        raise Refused(f"this machine changed since the rehearsal ({'; '.join(differ)}): from the rehearsal until the "
                      "result line the system and its Python packages must not change (the critic's ruling Q34). "
                      f"{where}")


# The operating system's isolation of an arm's child (the critic's ruling Q16; pass 10e, the review's HIGH 1).
# namespaces() is read once per process: "namespaces" when bubblewrap runs a command here as contained() builds it,
# else "none: <reason>" in fixed words and exit codes (never a tool's own message, which may hold a path), with
# whether `unshare -rmn true` works (the ruling's own probe). contained() wraps a command line in it (BWRAP, then
# _mounts):
#   - new user, network, IPC and PID namespaces and a new session: no network (a new network namespace has no
#     interface up but its own loopback, and the host's abstract unix sockets belong to the host's network namespace),
#     no System V IPC or POSIX message queue of the host, no other process visible (a fresh /proc), no terminal to
#     inject input into; the command is the namespace's process 1 (--as-pid-1), so that when it is ended (end()) the
#     wrapper reaps it and its CPU time reaches the tool (Q32: without it a killed child's CPU time is lost, and with
#     bubblewrap's own init even a finished child's); bubblewrap dies with the tool and the child with bubblewrap;
#   - the whole file system READ-ONLY (--ro-bind / /), with a fresh /dev (null, zero, random, urandom, tty, its own
#     pts) and an EMPTY READ-ONLY tmpfs over /tmp, /var/tmp, /dev/shm, /run (the user's systemd and D-Bus sockets in
#     /run/user/<uid>, the system bus, docker's socket: each would run a command outside every namespace) and the
#     user's home directory; then bound back READ-ONLY: the interpreter's prefixes (sys.base_prefix, sys.prefix,
#     sys.exec_prefix), its site-packages, this checkout's src/ and `see`; then `keep` bound back WRITABLE (the
#     child's own directory, the evaluator's scratch); then an empty read-only tmpfs over each of `hide` (the worlds
#     package's directory). Every capability is dropped, so the child cannot undo a mount, and the variables that name
#     a session bus or a runtime directory are removed from its environment.
# What stays reachable from inside, read-only: everything outside the hidden places (/usr, /etc, /opt, /srv, /var but
# /var/tmp, /sys, other users' files the user may read), the interpreter, its site-packages, this checkout's src/
# (with any copy of the worlds package inside it, which final.entry_checks refuses before a run because it cannot be
# hidden without hiding the checkout) and `see`; a unix socket that lives in one of those places can still be
# connected to (a read-only mount does not stop a connect). Of the network only the child's own loopback.
BWRAP = ("--unshare-user", "--unshare-net", "--unshare-ipc", "--unshare-pid", "--as-pid-1", "--new-session",
         "--die-with-parent", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc",
         "--unsetenv", "DBUS_SESSION_BUS_ADDRESS", "--unsetenv", "DBUS_SYSTEM_BUS_ADDRESS",
         "--unsetenv", "XDG_RUNTIME_DIR")
EMPTIED = ("/tmp", "/var/tmp", "/dev/shm", "/run")     # with the user's home directory (_homes)
_NAMESPACES: dict = {}


def _tool(name: str) -> str | None:
    found = shutil.which(name, path=FIXED["PATH"])
    return os.path.realpath(found) if found else None


def _homes() -> list[str]:
    """The user's home directory, as HOME and the password database give it (real paths of existing directories;
    never "/")."""
    import pwd
    found = {os.environ.get("HOME") or ""}
    try:
        found.add(pwd.getpwuid(os.getuid()).pw_dir)
    except KeyError:
        pass
    return sorted({os.path.realpath(h) for h in found if h and os.path.isdir(h) and os.path.realpath(h) != "/"})


def _links(path: str) -> list[tuple[str, str]]:
    """(target, link) of every symbolic link met on the way to `path` (the interpreter: a virtual environment's
    python is a link, often through another link), in the order met."""
    out, todo = [], [os.path.abspath(path)]
    while todo and len(out) < 40:
        parts, cur = Path(todo.pop()).parts, "/"
        for i, part in enumerate(parts[1:], 1):
            nxt = os.path.join(cur, part)
            if os.path.islink(nxt):
                target = os.readlink(nxt)
                out.append((target, nxt))
                todo.append(os.path.normpath(os.path.join(os.path.dirname(nxt), target, *parts[i + 1:])))
                break
            cur = nxt
    return out


def _mounts(keep=(), hide=(), see=()) -> list[str]:
    """bubblewrap's mount arguments after BWRAP (the comment above)."""
    emptied = sorted({*EMPTIED, *_homes()})
    seen = [sys.base_prefix, sys.prefix, sys.exec_prefix, *site.getsitepackages(), str(Path(__file__).resolve(
        ).parents[3]), *see]
    bound = sorted({os.path.realpath(s) for s in seen if s})

    def under(path, tops):
        return any(path == t or path.startswith(t.rstrip("/") + "/") for t in tops)
    out = [x for e in emptied for x in ("--tmpfs", e)]
    out += [x for s in bound for x in ("--ro-bind-try", s, s)]
    links = {link: target for target, link in _links(sys.executable) if under(link, emptied) and not under(link, bound)}
    out += [x for link, target in sorted(links.items()) for x in ("--symlink", target, link)]
    out += [x for k in keep for x in ("--bind", str(Path(k).resolve()), str(Path(k).resolve()))]
    out += [x for h in hide for x in ("--tmpfs", str(Path(h).resolve()), "--remount-ro", str(Path(h).resolve()))]
    return out + [x for e in emptied for x in ("--remount-ro", e)] + ["--cap-drop", "ALL"]


def namespaces() -> str:
    """'namespaces' or 'none: <reason>' (above), probed once per process."""
    if "mode" not in _NAMESPACES:
        unshare, bwrap = _tool("unshare"), _tool("bwrap")

        def works(argv) -> str | None:
            try:
                run = subprocess.run(argv, env=dict(FIXED), capture_output=True, timeout=60)
            except (OSError, subprocess.SubprocessError) as exc:
                return f"could not be run, {type(exc).__name__}"
            return None if run.returncode == 0 else f"exit {run.returncode}"
        plain = "is not installed" if unshare is None else works([unshare, "-rmn", "true"])
        said = "`unshare -rmn true` works" if plain is None else f"`unshare -rmn true` fails ({plain})"
        if bwrap is None:
            _NAMESPACES["mode"] = f"none: bubblewrap (bwrap) is not installed; {said}"
        else:
            why = works([bwrap, *BWRAP, *_mounts(), "--", "/bin/true"])
            _NAMESPACES["mode"] = "namespaces" if why is None else f"none: bubblewrap fails ({why}); {said}"
    return _NAMESPACES["mode"]


def contained(argv: list[str], *, keep=(), hide=(), see=()) -> list[str]:
    """`argv` run in the operating system's isolation (above), or `argv` itself where namespaces() says "none"; the
    record says which (system()["os_isolation"]). A child started from it is ended with end(), never by killing the
    wrapper (its CPU time would be lost)."""
    if namespaces() != "namespaces":
        return list(argv)
    return [_tool("bwrap"), *BWRAP, *_mounts(keep, hide, see), "--", *argv]


def end(child: subprocess.Popen, timeout: float = 10) -> int:
    """Ends `child` (a subprocess.Popen of a contained() command line, or of a plain one) and waits for it; returns its
    exit code. A contained child is ended by killing the command bubblewrap runs (the namespace's process 1), so
    that bubblewrap reaps it, exits (with 128 plus the signal's number) and is reaped here: the command's CPU time is
    counted in this process's RUSAGE_CHILDREN (Q32). Killing bubblewrap instead would orphan the command, and its
    CPU time would be lost. Where nothing runs under the child (not contained, or already gone), the child itself is
    killed."""
    import signal
    inner = []
    try:
        for task in os.listdir(f"/proc/{child.pid}/task"):
            inner += [int(p) for p in Path(f"/proc/{child.pid}/task/{task}/children").read_text().split()]
    except (OSError, ValueError):
        inner = []
    for pid in inner:
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
    if not inner:
        child.kill()
    try:
        return child.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        child.kill()
        return child.wait()


# The critic's ruling Q15: before a rehearsal and a look, no copy of the worlds package outside the repository. Found by
# NAME and LOCATION only (nothing is opened): a directory named `worlds`, or a `__pycache__` inside one, that holds a
# file named like one of the package's modules (WORLDS_MODULES, EVALUATION_PLAN 11: draws, streams, leak_audit) with
# .py or .pyc. Symbolic links are not followed; `keep` is not walked: final.entry_checks keeps only the frozen package's
# own directory in the repository and in the running checkout, and their git object stores (pass 10e, the review's
# finding 5: a copy anywhere else INSIDE the repository, under a worktree or a build directory, is found, and refuses
# the run, since contained() cannot hide it without hiding the checkout).
# Not found: a copy renamed (another directory or module name), one inside an archive (.zip, .whl, .tar), one under a
# directory this user cannot list, and one outside the roots walked (stray_roots).
WORLDS_MODULES = ("draws", "streams", "leak_audit")


def stray_roots() -> list[str]:
    """Where a look looks for a stray copy: the temporary directories (/tmp, /var/tmp, /dev/shm, the user's runtime
    directory /run/user/<uid>, the tool's), the user's home, the interpreter's site-packages (the user's too), and
    every directory on the tool's sys.path. final.entry_checks adds the repository and the running checkout."""
    roots = ["/tmp", "/var/tmp", "/dev/shm", f"/run/user/{os.getuid()}", tempfile.gettempdir(), str(Path.home()),
             *site.getsitepackages(), site.getusersitepackages(), *sys.path]
    return sorted({os.path.realpath(r) for r in roots if r and os.path.isdir(r)})


def stray_worlds(roots, keep=()) -> list[str]:
    """The directories under `roots` (each walked, links not followed, `keep` and what lies under it skipped) that
    hold a copy of the worlds package by name (above), sorted."""
    keep = [os.path.realpath(k) for k in keep]

    def kept(path: str) -> bool:
        real = os.path.realpath(path)
        return any(real == k or real.startswith(k.rstrip(os.sep) + os.sep) for k in keep)
    found = set()
    for root in roots:
        if not os.path.isdir(root) or kept(root):
            continue
        for folder, dirs, files in os.walk(root, followlinks=False):
            dirs[:] = [d for d in dirs if not kept(os.path.join(folder, d))]
            name, parent = os.path.basename(folder), os.path.basename(os.path.dirname(folder))
            home = folder if name == "worlds" else os.path.dirname(folder) if (name, parent) == (
                "__pycache__", "worlds") else None
            if home is not None and any(f.split(".")[0] in WORLDS_MODULES and f.endswith((".py", ".pyc"))
                                        for f in files):
                found.add(home)
    return sorted(found)


def isolation_expected(version: str | None = None) -> dict:
    """The `isolation` an arm started as command() starts reports (REPORT), at this Python minor version, with the
    tool's own numpy (_tool_numpy, pass 10c): a report without it, or with another numpy, is not this."""
    return {"isolated": 1, "dont_write_bytecode": 1, "no_site": 1, "environment": list(ENVIRONMENT),
            "pycache_prefix": True, "python": minor(version), "numpy": _tool_numpy()}


def environment(fresh: Path) -> dict:
    """The child's whole environment: FIXED, with HOME and TMPDIR a fresh empty directory."""
    return {**FIXED, "HOME": str(fresh), "TMPDIR": str(fresh)}


def command(fresh: Path, *args: str) -> list[str]:
    """How a child is started (the derivation's, and every arm's): this interpreter in isolated mode, its bytecode
    cache in a fresh directory."""
    return [sys.executable, *FLAGS, "-X", f"pycache_prefix={Path(fresh) / 'pycache'}", *args]


def _regular(repo: Path, commit: str, rel: str) -> bytes:
    """The blob of a regular file at the freeze; Refused for a symlink, a submodule or an absent path."""
    out = seal._git(repo, "--literal-pathspecs", "ls-tree", "-z", commit, "--", rel)
    entries = [e for e in seal.names(out.stdout, f"git ls-tree at {commit[:12]}") if e.partition("\t")[2] == rel] \
        if out.returncode == 0 else []
    if not entries or entries[0].split(" ")[0] not in REGULAR_MODES:
        raise Refused(f"{rel} is not a regular file in the freeze {commit[:12]}: a pinned product file is one "
                      "(Correction 45)")
    data = seal._frozen(repo, commit, rel)
    if data is None:
        raise Refused(f"{rel} could not be read at {commit[:12]}")
    return data


def hashed(repo, commit: str, rels) -> dict:
    """{path: SHA-256 of its blob at the freeze}, sorted, each a regular file under PACKAGE outside EXCLUDED."""
    out = {}
    for rel in sorted(set(rels)):
        if not rel.startswith(PACKAGE) or rel.startswith(EXCLUDED) or not rel.endswith(".py") or \
                ".." in rel.split("/"):
            raise Refused(f"{rel} is not a product module (a .py file under {PACKAGE} outside {EXCLUDED})")
        out[rel] = hashlib.sha256(_regular(Path(repo), commit, rel)).hexdigest()
    return out


def loaded(repo, commit: str) -> dict:
    """Part (a) at the freeze `commit`: {path: SHA-256} of every `neuroscifi` module loaded by importing ENTRY in an
    isolated child on the freeze's tree (module docstring), joined with ENTRY's static import closure over the same
    tree (closure; the critic's ruling Q31: a module imported only inside a function is pinned too). A commit names
    its tree, so the result is kept for the process. Refused when the freeze has no module for ENTRY, when a file of
    the closure imports by a name that is not a literal (closure), and when the modules the import loads do not hold
    REQUIRED (pass 10b, kept: the session imports the mechanism and the registry when it is imported)."""
    key = (commit, sys.executable, ENTRY)
    if key in _CACHE:
        return dict(_CACHE[key])
    repo = Path(repo).resolve()
    archive = seal._git(repo, "archive", "--format=tar", commit, "--", "src")
    if archive.returncode != 0:
        raise Refused(f"git could not read the freeze's src/ at {commit[:12]}")
    with tempfile.TemporaryDirectory(prefix="mcs-pinned-") as tmp:
        tree, fresh = Path(tmp) / "tree", Path(tmp) / "fresh"
        tree.mkdir()
        fresh.mkdir()
        try:
            with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
                tar.extractall(tree, filter="data")
        except (tarfile.TarError, OSError) as exc:
            raise Refused(f"the freeze's src/ could not be laid out to import from ({exc})") from None
        src = tree / "src"
        entry = "src/" + ENTRY.replace(".", "/")
        if not (tree / f"{entry}.py").is_file() and not (tree / entry / "__init__.py").is_file():
            raise Refused(f"the freeze {commit[:12]} has no {entry}.py, the module part (a) is derived from "
                          "(Correction 45, pass 10): commit it, then rehearse")
        static = closure(src)                 # Q31: the static half, refused first on a dynamic import
        args = json.dumps({"src": str(src), "site": [p for p in site.getsitepackages() if os.path.isdir(p)],
                           "entry": ENTRY})
        try:
            run = subprocess.run(command(fresh, "-c", CHILD % REPORT, args), env=environment(fresh), cwd=fresh,
                                 capture_output=True, timeout=600)
        except (OSError, subprocess.SubprocessError) as exc:
            raise Refused(f"the isolated interpreter could not be run ({exc})") from None
        if run.returncode != 0:
            raise Refused(f"importing {ENTRY} at the freeze {commit[:12]} failed in an isolated interpreter: "
                          f"{run.stderr.decode(errors='replace')[-300:]}")
        report = json.loads(run.stdout)
        if report["isolation"] != isolation_expected():
            raise Refused(f"the derivation's interpreter was not isolated as required: {report['isolation']}")
        if report["shadow"]:
            raise Refused(f"the freeze's tree shadows a module of another package ({report['shadow'][0][0]} from "
                          f"{report['shadow'][0][1]}): refused (Correction 45)")
        root = os.path.realpath(src) + os.sep
        rels = []
        for name, file in report["modules"]:
            if not isinstance(file, str) or not file.endswith(".py"):
                raise Refused(f"{name} was loaded with no .py file ({file!r}): a namespace package or a sourceless "
                              "module is refused (Correction 45)")
            if not os.path.realpath(file).startswith(root) or not os.path.abspath(file).startswith(
                    os.path.abspath(src) + os.sep):
                raise Refused(f"{name} was loaded from {file}, outside the freeze's tree: refused (Correction 45)")
            rels.append("src/" + Path(os.path.abspath(file)).relative_to(os.path.abspath(src)).as_posix())
    files = hashed(repo, commit, set(rels) | set(static))
    missing = [rel for rel in REQUIRED if rel not in rels]
    if missing:
        raise Refused(f"importing {ENTRY} at the freeze {commit[:12]} did not load {' or '.join(missing)}: part (a) "
                      "must hold the mechanism and the registry, so the session must import them when it is "
                      "imported, not later inside a function (Correction 45, pass 10b)")
    _CACHE[key] = files
    return dict(files)


def reported(repo, commit: str, runs: Mapping, source: Path) -> dict:
    """Part (b): {path: SHA-256 at the freeze} of every module under PACKAGE outside EXCLUDED that the M1 arm reported
    importing (each run's `imports`, paths absolute under `source`, the checkout the arms ran from), over every
    instance. Empty when no M1 arm ran (none exists before the harness is built)."""
    rels = set()
    for result in (runs or {}).values():
        for path in ((result or {}).get("imports") or {}) if isinstance(result, Mapping) else ():
            p = Path(str(path)).resolve()
            if p.is_relative_to(Path(source) / "src"):
                rel = p.relative_to(source).as_posix()
                if rel.startswith(PACKAGE) and not rel.startswith(EXCLUDED):
                    rels.add(rel)
    return hashed(repo, commit, rels)


def record(loaded_files: Mapping, reported_files: Mapping) -> dict:
    """What the rehearsal's output records (Correction 45): the two parts, by path, and the union with hashes."""
    return {"loaded": sorted(loaded_files), "m1": sorted(reported_files),
            "sha256": dict(sorted({**loaded_files, **reported_files}.items()))}


def pinned_files(result_line: Mapping) -> dict:
    """For promotion (lifecycle.promote, another lane's): the pinned product files and their SHA-256 of a look's
    result line (`pins.product_sha256`), so that the installed files can be compared with them; Refused for a result
    line that does not carry them in this form."""
    files = ((result_line or {}).get("pins") or {}).get("product_sha256") if isinstance(result_line, Mapping) else None
    if not isinstance(files, Mapping) or not files or not all(
            isinstance(k, str) and k.startswith(PACKAGE) and not k.startswith(EXCLUDED) and isinstance(v, str)
            and seal._HEX64.fullmatch(v) for k, v in files.items()):
        raise Refused("the result line does not pin the product files as {path: SHA-256} (Correction 45)")
    return dict(sorted(files.items()))


__all__ = ["ENTRY", "ENVIRONMENT", "FIXED", "FLAGS", "command", "environment", "hashed", "isolation_expected",
           "loaded", "machine", "minor", "pinned_files", "python", "record", "reported", "RUNTIME", "runtime",
           "runtime_differs", "CURE", "PARTS", "known", "one_numpy", "unreadable", "NUMPY_COMPILED", "REQUIRED",
           "TOOL_PREFIXES", "TOOL_VARIABLES", "closure", "contained", "end", "namespaces", "stray_roots", "stray_worlds",
           "system", "system_differs", "system_refusal", "SYSTEM_COMPARED", "SYSTEM_RECORDED", "WORLDS_MODULES"]
