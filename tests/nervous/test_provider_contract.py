"""nervous/levels/__init__.py (NERVOUS SPEC section 9.1, AMENDMENTS A4, A8, C1): the provider contract
(nervous_contractkit.check_provider) on an in-test fake provider and on every registered provider, the registry and
`available_providers`, the literal provider list (no directory scan, no computed import), and the shapes of
`Operation`, `Target` and `Effect`."""
import ast
import dataclasses
from pathlib import Path

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import environments, levels, percept
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import Effect, Operation, Target


class FakeFiles:
    """An in-memory `files` environment at the `cli` level: write_file, remove_path and read_file."""
    level = "cli"
    environments = ("files",)

    def __init__(self, context=None):
        self.files = dict(context or {"notes.txt": "hello"})
        self.closed = False

    def available(self, env):
        return None if env.root else "no workspace"

    def perceive(self, env):
        b = percept.Builder(env.kind, env.id, env.device)
        for path in sorted(self.files):
            h = b.entity(path, "file", path, self.files[path])
            b.affordance(h, ["edit", "organize"], ["cli"])
        b.fact("files", {p: percept.sha256(c) for p, c in self.files.items()})
        return b.build(env_class=environments.class_of(b), at=0.0)

    def ground(self, intention, how, target, value, p):
        entity = p.entity(target) if target else next((e for e in p.entities if e.name == intention.object), None)
        if entity is None:
            return None
        kind = {"write": "write_file", "remove": "remove_path", "read": "read_file"}.get(how)
        if kind is None:
            return None
        path = env_root + "/" + entity.name
        return Operation(kind, "cli", intention.verb, how, intention.i, (Target("path", path),),
                         {"path": entity.name}, "text" if value is not None else "none", value,
                         target=entity.h, idempotent=kind != "remove_path")

    def perform(self, op, env, *, stop):
        if stop():
            return Effect("not_performed", None, 0)
        name = op.args["path"]
        if op.kind == "read_file":
            return Effect("performed", None, 1)
        if name not in self.files:
            return Effect("error", "not_found", 1)
        if op.kind == "write_file":
            self.files[name] = op.value_ref
        else:
            del self.files[name]
        return Effect("performed", None, 1)

    def close(self):
        self.closed = True


env_root = "/workspace"
ENV = Environment("files", "files:ng_1", "home", "ng_1", env_root, {"trash": 1})


def test_the_fake_provider_meets_the_contract():
    provider = FakeFiles()
    cases = [(Intention(0, "edit", "notes.txt"), "write", None, "bye"),
             (Intention(1, "edit", "missing.txt"), "write", None, "x"),          # cannot ground: None
             (Intention(2, "edit", "notes.txt"), "fly", None, None)]              # an unknown how: None
    seen = check_provider(provider, ENV, ground_cases=cases)
    assert seen["available"] is None and len(seen["operations"]) == 1 and provider.closed
    assert seen["effects"] == [Effect("performed", None, 1)] and provider.files["notes.txt"] == "bye"


def test_contract_catches_an_unstable_digest():
    class Flaky(FakeFiles):
        def perceive(self, env):
            self.files["tick.txt"] = self.files.get("tick.txt", "") + "x"
            return super().perceive(env)
    with pytest.raises(AssertionError):
        check_provider(Flaky(), ENV)


def test_contract_stops_at_unavailable():
    seen = check_provider(FakeFiles(), Environment("files", "files:ng_2", "home", "ng_2", "/", {}))
    assert seen["percept"] is not None
    blank = dataclasses.replace(ENV, kind="web", root=None)

    class WebFake(FakeFiles):
        environments = ("web",)
    assert check_provider(WebFake(), blank)["available"] == "no workspace"


def test_the_registry_holds_what_the_literal_modules_list():
    """W2: lanes add provider modules (N3, N4, ...). Every factory passes the static check, and the registry's keys
    are exactly the (level, environment) pairs those factories name."""
    factories = levels.providers()
    for factory in factories:
        check_factory(factory)
    assert set(levels.registry()) == {(f.level, kind) for f in factories for kind in f.environments}
    assert all(module.startswith(("levels.", "organs.")) for module in levels.PROVIDER_MODULES)


@pytest.mark.parametrize("factory", levels.providers() or [pytest.param(None, marks=pytest.mark.skip(
    reason="no provider module is registered yet (PROVIDER_MODULES is empty until W2)"))])
def test_every_registered_provider_meets_the_static_contract(factory):
    check_factory(factory)
    for kind in factory.environments:
        root = "/nonexistent-nervous-root" if kind in environments.ROOTED else None
        provider = factory(context=None)
        reason = provider.available(Environment(kind, f"{kind}:ng_0", "home", "ng_0", root, {}))
        assert reason is None or isinstance(reason, str)
        provider.close()


def test_registry_and_available_providers_order():
    class Api(FakeFiles):
        level = "api"

    class Down(FakeFiles):
        level = "structure"

        def available(self, env):
            return "the structure level is not here"
    closed = []

    class Tracked(Down):
        def close(self):
            closed.append(self)
    factories = [FakeFiles, Tracked, Api]
    table = levels.registry(factories)
    assert table == {("cli", "files"): (FakeFiles,), ("structure", "files"): (Tracked,), ("api", "files"): (Api,)}
    got = levels.available_providers(ENV, factories=factories, context={"a.txt": "a"})
    assert [p.level for p in got] == ["api", "cli"] and got[1].files == {"a.txt": "a"}
    assert len(closed) == 1
    reasons = [(p.level, r) for p, r in levels.availability(ENV, factories=factories)]
    assert reasons == [("api", None), ("cli", None), ("structure", "the structure level is not here")]
    with pytest.raises(ValueError):
        levels.registry([lambda **kw: None])


SOURCE = Path(levels.__file__)


def test_providers_are_imported_by_literal_statements_only():
    text = SOURCE.read_text(encoding="utf-8")
    for forbidden in ("import_module(", "__import__(", "pkgutil", "os.listdir", "scandir", "iterdir", "glob("):
        assert forbidden not in text, forbidden
    tree = ast.parse(text)
    function = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == "providers")
    imported = []
    for node in ast.walk(function):
        if isinstance(node, ast.Import):
            raise AssertionError("providers() imports by `from . import name` only")
        if isinstance(node, ast.ImportFrom):
            package = {".": "levels", "..organs": "organs"}[("." * node.level) + (node.module or "")]
            imported += [f"{package}.{alias.name}" for alias in node.names]
    assert tuple(imported) == levels.PROVIDER_MODULES
    literal = next(n for n in tree.body if isinstance(n, ast.AnnAssign) and n.target.id == "PROVIDER_MODULES")
    assert isinstance(literal.value, ast.Tuple) and all(isinstance(e, ast.Constant) for e in literal.value.elts)


def test_operation_carries_the_authority_attributes():
    names = [f.name for f in dataclasses.fields(Operation)]
    a8 = ["kind", "level", "verb", "how", "intention", "targets", "args", "value_source", "value_ref",
          "needs_network"]
    assert names[:len(a8)] == a8
    assert names[len(a8):] == ["target", "predicates", "idempotent"]              # section 9.1's own
    op = Operation("navigate", "structure", "navigate", "go_to", 0, (Target("url", "http://127.0.0.1/"),), {},
                   "param", "address")
    assert op.targets[0].kind == "url" and op.value_ref == "address"


@pytest.mark.parametrize("kwargs", [
    dict(kind="click", level="api"),                    # a kind of another level
    dict(verb="hack"), dict(how="fly"), dict(intention=-1), dict(intention=True),
    dict(targets=[Target("url", "u")]), dict(targets=(("url", "u"),)),
    dict(value_source="model"), dict(value_source="none", value_ref="x"), dict(value_source="param"),
    dict(value_source="entity", value_ref="not-a-handle"), dict(value_source="key", value_ref="Ctrl+Q"),
    dict(value_source="text", value_ref="x" * 2001), dict(target="xyz"), dict(needs_network=1),
])
def test_operation_refuses_bad_fields(kwargs):
    base = dict(kind="click", level="structure", verb="select", how="activate", intention=0, targets=(), args={})
    with pytest.raises(ValueError):
        Operation(**(base | kwargs))


def test_keys_and_targets():
    for chord in ("Enter", "Control+Enter", "Control+Shift+Tab", "F12", "Shift"):
        assert levels.valid_key(chord), chord
    for chord in ("enter", "Control+Alt+Shift+Tab", "Enter+Control", "Tab+Enter", "Control+Control", "", "Ctrl"):
        assert not levels.valid_key(chord), chord
    assert Target("argv", ("ls", "-l")).value == ("ls", "-l")
    for kind, value in (("argv", ()), ("argv", "ls"), ("url", ""), ("host", "x")):
        with pytest.raises(ValueError):
            Target(kind, value)


def test_effect_words():
    assert Effect("performed", None, 0).facts == {}
    for kwargs in (dict(result="done", error=None), dict(result="error", error=None),
                   dict(result="error", error="exploded"), dict(result="performed", error=None, ms=-1)):
        with pytest.raises(ValueError):
            Effect(**({"ms": 0} | kwargs))
    assert levels.EFFECT_ERRORS == ("timeout", "not_found", "detached", "exit_nonzero", "refused_by_server",
                                    "crashed")
