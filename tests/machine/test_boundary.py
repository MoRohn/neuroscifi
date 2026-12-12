"""The boundary of the machine layer (DESIGN §4.1, package MS-06): every place in src/neuroscifi outside
neuroscifi.machine that touches the operating system, the accelerator or a machine-specific tool is a SITE, and every
site is in the registry tests/machine/sites/*.json with its count. A new site fails; a site that is gone, or whose
count changed, fails too, so the registry shrinks only on purpose (each seam's package moves its sites into the layer
and deletes its rows). The registry is one file per seam so parallel packages never edit the same file.

A site is (module:qualname, kind), kind one of:
  read:<what>     sys.platform, platform.system(), os.uname(), platform.uname(), platform.release(),
                  platform.version(), os.name, platform.mac_ver(), platform.libc_ver()
  path:<prefix>   a string constant beginning with a machine path (/proc, /sys/, /run/, /dev/shm, /etc/cdi, ...)
  name:<name>     the names SO_PEERCRED, LOCAL_PEERCRED, prctl, PR_SET_PDEATHSIG, RLIMIT_AS, F_FULLFSYNC (an
                  identifier, an attribute or a string), XDG_RUNTIME_DIR, C.UTF-8
  call:os.fsync   a call of os.fsync
  tool:<tool>     a list or tuple literal whose first item is a machine tool (an argv): nvidia-smi, systemctl, sudo,
                  ...; tool:docker is the class container-cli
  which:<tool>    a call of which("<tool>") (shutil.which, a Host's which, ...): looking for a machine's tool;
                  which:docker is the class container-cli
  layer:<what>    a read of the layer's selection outside it: .adapters, .kernel, or neuroscifi.machine.select
  label:<call>    platform.machine(), platform.platform() (evidence labels, class label)
  identity        socket.gethostname() (class identity, until MS-29b)
Classes (one per file): pending (bound code still outside the layer, owned by the package the file names),
container-cli and label (allowed, DESIGN §3.3), identity (pending until MS-29b).

Docstrings are not sites. scripts/ and deploy/ are not scanned (deploy/ is held by test_spark_unchanged.py). Files
whose name holds withheld, sealed or unseen are never opened (the project's sealed evaluation material). What no scan
can catch is in DESIGN §4.1 (APFS case folding, /tmp being /private/tmp on a Mac, the listener race).

`python tests/machine/test_boundary.py` prints today's sites as JSON, to classify a new one by hand."""
import ast
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "src" / "neuroscifi"
SITES = Path(__file__).resolve().parent / "sites"
SEALED = ("withheld", "sealed", "unseen")
CLASSES = ("pending", "container-cli", "label", "identity")

READS = {("sys", "platform"): "read:sys.platform", ("platform", "system"): "read:platform.system",
         ("os", "uname"): "read:os.uname", ("platform", "mac_ver"): "read:platform.mac_ver",
         ("platform", "libc_ver"): "read:platform.libc_ver", ("platform", "uname"): "read:platform.uname",
         ("platform", "release"): "read:platform.release", ("platform", "version"): "read:platform.version",
         ("os", "name"): "read:os.name"}
LAYER = ("adapters", "kernel")         # a Machine's fields that say which adapter set was chosen
LABELS = {("platform", "machine"): "label:platform.machine", ("platform", "platform"): "label:platform.platform"}
PATHS = ("/proc", "/sys/", "/run/", "/dev/shm", "/etc/cdi", "/var/run/cdi", "/Library/", "~/Library",
         "/etc/os-release", "/usr/bin/", "/tmp/", "/etc/systemd", "/opt/homebrew")
NAMES = ("SO_PEERCRED", "LOCAL_PEERCRED", "prctl", "PR_SET_PDEATHSIG", "RLIMIT_AS", "F_FULLFSYNC")
STRINGS = ("XDG_RUNTIME_DIR", "C.UTF-8")
TOOLS = ("nvidia-smi", "nvidia-ctk", "systemctl", "launchctl", "ip", "lsof", "sysctl", "vm_stat", "pmset", "fdesetup",
         "diskutil", "lsblk", "parecord", "arecord", "paplay", "aplay", "afplay", "sox", "bwrap", "unshare",
         "sandbox-exec", "ss", "free", "getent", "useradd", "sysadminctl", "dscl", "docker", "sudo")


def sealed(path: Path) -> bool:
    return any(word in part for part in path.parts for word in SEALED)


def modules():
    """(module name, path) of every scanned source file, sorted; sealed files are skipped unopened."""
    for path in sorted(SRC.rglob("*.py")):
        rel = path.relative_to(SRC.parent)
        if rel.parts[1] == "machine" or sealed(rel):
            continue
        yield ".".join(rel.with_suffix("").parts).removesuffix(".__init__"), path


def _docstrings(tree) -> set:
    out = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                out.add(id(first.value))
    return out


def scan(tree, module) -> Counter:
    """Counter of (module:qualname, kind) for one parsed module."""
    found = Counter()
    aliases = {}                       # local name -> module, for import x / import x as y
    froms = {}                         # local name -> (module, attribute), for from x import y
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for a in node.names:
                aliases[a.asname or a.name.split(".")[0]] = a.name if a.asname else a.name.split(".")[0]
        elif isinstance(node, ast.ImportFrom) and node.module in ("sys", "os", "platform", "socket"):
            for a in node.names:
                froms[a.asname or a.name] = (node.module, a.name)
        elif isinstance(node, ast.ImportFrom) and (node.module or "").split(".")[-1] == "machine":
            for a in node.names:               # from ..machine import select (the layer's selection)
                if a.name == "select":
                    aliases[a.asname or a.name] = "neuroscifi.machine.select"
    skip = _docstrings(tree)
    suffixes = set()

    def ref(node):
        """(module, attribute) a Name or an Attribute refers to, or None."""
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id in aliases:
            return aliases[node.value.id], node.attr
        if isinstance(node, ast.Name) and node.id in froms:
            return froms[node.id]
        return None

    def visit(node, where):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            where = node.name if where == "<module>" else f"{where}.{node.name}"
        kinds = []
        if isinstance(node, (ast.Attribute, ast.Name)):
            target = ref(node)
            if target in READS:
                kinds.append(READS[target])
            elif target and target[0] == "neuroscifi.machine.select":
                kinds.append("layer:select")
            elif isinstance(node, ast.Attribute) and node.attr in LAYER:
                kinds.append(f"layer:.{node.attr}")
            name = node.attr if isinstance(node, ast.Attribute) else node.id
            if name in NAMES:
                kinds.append(f"name:{name}")
        if isinstance(node, ast.Call):
            target = ref(node.func)
            if target in LABELS:
                kinds.append(LABELS[target])
            elif target == ("os", "fsync"):
                kinds.append("call:os.fsync")
            elif target == ("socket", "gethostname"):
                kinds.append("identity")
            called = node.func.attr if isinstance(node.func, ast.Attribute) else getattr(node.func, "id", None)
            if called == "which" and node.args and isinstance(node.args[0], ast.Constant) and \
                    isinstance(node.args[0].value, str):
                kinds.append(f"which:{node.args[0].value}")
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
            text = node.value
            kinds += [f"path:{p}" for p in PATHS if text.startswith(p)][:1]
            if text in NAMES:
                kinds.append(f"name:{text}")
            if text in STRINGS:
                kinds.append(f"name:{text}")
        if isinstance(node, (ast.List, ast.Tuple)) and node.elts and id(node) not in suffixes:
            first = node.elts[0]
            if isinstance(first, ast.Constant) and first.value in TOOLS:
                kinds.append(f"tool:{first.value}")
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and \
                node.func.attr in ("startswith", "endswith"):
            suffixes.update(id(arg) for arg in node.args)       # word endings, not an argv
        for kind in kinds:
            found[(f"{module}:{where}", kind)] += 1
        for child in ast.iter_child_nodes(node):
            visit(child, where)
    visit(tree, "<module>")
    return found


def sites() -> Counter:
    out = Counter()
    for module, path in modules():
        out.update(scan(ast.parse(path.read_text(encoding="utf-8"), str(path)), module))
    return out


def registry() -> tuple[Counter, dict, list]:
    """(the registry's counts, {(site, kind): file}, problems with the files themselves)."""
    counts, owner, problems = Counter(), {}, []
    for path in sorted(SITES.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("class") not in CLASSES:
            problems.append(f"{path.name}: class {data.get('class')!r} is not one of {CLASSES}")
        if data.get("class") == "pending" and not str(data.get("package", "")).startswith("MS-"):
            problems.append(f"{path.name}: a pending file names the package that moves its sites (MS-nn)")
        for site, kinds in data["sites"].items():
            for kind, count in kinds.items():
                if (site, kind) in owner:
                    problems.append(f"{site} {kind} is in {owner[(site, kind)]} and in {path.name}")
                owner[(site, kind)] = path.name
                counts[(site, kind)] = count
    return counts, owner, problems


def test_the_registry_files_are_well_formed():
    _, owner, problems = registry()
    assert owner and not problems, problems


def test_every_site_outside_the_machine_layer_is_registered_with_its_count():
    found, (known, owner, _) = sites(), registry()
    new = sorted(f"{site} {kind} x{n}" for (site, kind), n in found.items() if (site, kind) not in known)
    gone = sorted(f"{site} {kind} ({owner[(site, kind)]})" for site, kind in known if (site, kind) not in found)
    changed = sorted(f"{site} {kind}: {known[(site, kind)]} registered, {n} found ({owner[(site, kind)]})"
                     for (site, kind), n in found.items() if (site, kind) in known and known[(site, kind)] != n)
    assert not new, ("new machine-bound sites outside neuroscifi.machine (move them behind the layer, or register "
                     "them with a class and their package):\n" + "\n".join(new))
    assert not gone, "registered sites that are gone (delete their rows):\n" + "\n".join(gone)
    assert not changed, "\n".join(changed)


def test_the_classes_follow_their_kinds():
    """docker argv is container-cli (or pending, where a docker name is machine-bound: Linux's network interface
    names), platform labels are label, the host name is identity; nothing else is allowed outside the layer except as
    pending work of a named package."""
    _, owner, _ = registry()
    classes = {p.name: json.loads(p.read_text(encoding="utf-8"))["class"] for p in SITES.glob("*.json")}
    wrong = []
    for (site, kind), name in owner.items():
        want = (("container-cli", "pending") if kind in ("tool:docker", "which:docker") else
                ("label",) if kind.startswith("label:") else ("identity",) if kind == "identity" else ("pending",))
        if classes[name] not in want:
            wrong.append(f"{site} {kind} is {classes[name]} in {name}; it belongs to the class {' or '.join(want)}")
    assert not wrong, "\n".join(wrong)


def test_inside_the_layer_only_select_reads_the_kernel():
    """The ONE selection point (DESIGN §3.1): within neuroscifi.machine, sys.platform and os.uname() are read only
    in select.py."""
    readers = []
    for path in sorted((SRC / "machine").rglob("*.py")):
        module = ".".join(path.relative_to(SRC.parent).with_suffix("").parts)
        found = scan(ast.parse(path.read_text(encoding="utf-8")), module)
        if any(kind in ("read:sys.platform", "read:os.uname") for _, kind in found) and path.name != "select.py":
            readers.append(module)
    assert readers == [], readers


def test_the_scan_finds_each_kind_and_skips_docstrings():
    """The scanner itself, on a module written for it (a scan that found nothing would pass the registry test)."""
    text = '''"""/proc/meminfo in a docstring is no site."""
import os, platform, socket, subprocess, sys
from os import uname as un

def f(fd):
    """Neither is /sys/ here."""
    if sys.platform == "darwin" or platform.system() == "Linux":
        un()
    open("/proc/net/tcp")
    subprocess.run(["systemctl", "is-active", "x"])
    subprocess.run(("docker", "ps"))
    os.fsync(fd)
    return socket.gethostname(), platform.machine(), getattr(os, "prctl", None), {"LC_ALL": "C.UTF-8"}

def g(host, m):
    from neuroscifi.machine import select
    import shutil
    platform.uname(), platform.release(), platform.version(), os.name
    shutil.which("brew"), host.which("docker")
    subprocess.run(["sudo", "nvidia-ctk", "cdi", "generate"])
    open("/etc/systemd/system/x.service"), open("/opt/homebrew/bin/colima")
    return m.adapters, m.kernel, select.kernel()
'''
    found = scan(ast.parse(text), "m")
    assert found == Counter({("m:f", "read:sys.platform"): 1, ("m:f", "read:platform.system"): 1,
                             ("m:f", "read:os.uname"): 1, ("m:f", "path:/proc"): 1, ("m:f", "tool:systemctl"): 1,
                             ("m:f", "tool:docker"): 1, ("m:f", "call:os.fsync"): 1, ("m:f", "identity"): 1,
                             ("m:f", "label:platform.machine"): 1, ("m:f", "name:prctl"): 1,
                             ("m:f", "name:C.UTF-8"): 1,
                             ("m:g", "read:platform.uname"): 1, ("m:g", "read:platform.release"): 1,
                             ("m:g", "read:platform.version"): 1, ("m:g", "read:os.name"): 1,
                             ("m:g", "which:brew"): 1, ("m:g", "which:docker"): 1, ("m:g", "tool:sudo"): 1,
                             ("m:g", "path:/etc/systemd"): 1, ("m:g", "path:/opt/homebrew"): 1,
                             ("m:g", "layer:.adapters"): 1, ("m:g", "layer:.kernel"): 1,
                             ("m:g", "layer:select"): 1}), found


def test_sealed_files_are_never_opened(monkeypatch):
    opened = []
    real = Path.read_text

    def spy(self, *a, **k):
        opened.append(self)
        return real(self, *a, **k)
    monkeypatch.setattr(Path, "read_text", spy)
    sites()
    assert opened and not [p for p in opened if sealed(p.relative_to(SRC.parent))]
    assert all("machine" != p.relative_to(SRC).parts[0] for p in opened)


if __name__ == "__main__":
    out = {}
    for (site, kind), n in sorted(sites().items()):
        out.setdefault(site, {})[kind] = n
    json.dump(out, sys.stdout, indent=1, sort_keys=True)
    print()
