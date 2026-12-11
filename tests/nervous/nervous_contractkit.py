"""The provider contract of NERVOUS SPEC section 9.1, as a function every provider's tests run their provider
through (`from nervous_contractkit import check_factory, check_provider`; test files of tests/nervous import it by
name, as tests/learning does with its kits).

`check_provider(provider, env, ground_cases=..., stop=...)` checks that
- the provider names a LEVELS level and the ENVIRONMENT_KINDS it serves, `env.kind` among them;
- `available(env)` returns a string or None, and never raises;
- when available: `perceive` returns a `Percept` of this environment, within the caps (a canonical JSON round trip
  rebuilds it, which re-checks every cap and the digest), and its digest is the same over two calls on an unchanged
  environment;
- `ground` returns None or an `Operation` of this level whose kind is one of `OPERATIONS[level]`;
- `perform` returns an `Effect` with a STEP_RESULTS result and, when it fails, a fixed error word;
- `close` does not raise.
It returns what it saw ({"available", "percept", "operations", "effects"}) for further checks by the caller.
"""
from neuroscifi.nervous import levels, percept
from neuroscifi.nervous.vocab import ENVIRONMENT_KINDS, LEVELS, OPERATIONS, STEP_RESULTS


def check_factory(factory):
    """A PROVIDERS entry: a callable with a LEVELS `level` and a tuple of ENVIRONMENT_KINDS `environments`."""
    assert callable(factory), factory
    assert factory.level in LEVELS, factory
    assert isinstance(factory.environments, tuple) and factory.environments, factory
    assert set(factory.environments) <= set(ENVIRONMENT_KINDS), factory


def check_provider(provider, env, *, ground_cases=(), stop=lambda: None, perform=True):
    """`ground_cases` are (intention, how, target, value) tuples tried against the first percept; every Operation
    they give is performed when `perform` is true."""
    assert provider.level in LEVELS and isinstance(provider.environments, tuple)
    assert set(provider.environments) <= set(ENVIRONMENT_KINDS) and env.kind in provider.environments
    assert isinstance(provider, levels.Provider)
    reason = provider.available(env)
    assert reason is None or (isinstance(reason, str) and reason.strip()), reason
    seen = {"available": reason, "percept": None, "operations": [], "effects": []}
    if reason is not None:
        provider.close()
        return seen
    first, second = provider.perceive(env), provider.perceive(env)
    for p in (first, second):
        assert isinstance(p, percept.Percept)
        assert p.env_kind == env.kind and p.env_id == env.id and p.device == env.device
        data = percept.canonical_bytes(p.to_json())
        assert len(data) <= percept.MAX_PERCEPT_BYTES
        assert percept.Percept.from_json(p.to_json()) == p
    assert first.digest == second.digest, "the digest must be stable on an unchanged environment"
    seen["percept"] = first
    for intention, how, target, value in ground_cases:
        op = provider.ground(intention, how, target, value, first)
        assert op is None or isinstance(op, levels.Operation), op
        if op is None:
            continue
        assert op.level == provider.level and op.kind in OPERATIONS[provider.level], op
        seen["operations"].append(op)
        if perform:
            effect = provider.perform(op, env, stop=stop)
            assert isinstance(effect, levels.Effect)
            assert effect.result in STEP_RESULTS
            assert effect.error is None or effect.error in levels.EFFECT_ERRORS
            seen["effects"].append(effect)
    provider.close()
    return seen
