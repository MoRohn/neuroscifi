"""The scripted stand-in models of these tests speak the plan interface (policy.ORIGINAL). Since Day 1 package 5 the
product's default is the typed interface (policy.DEFAULT, decision O-2); the typed interface has its own tests, which
name it, and the live run in docs/release/day1-2026-12-16/evidence/actions. A task started here without a policy of its
own runs under the plan interface, as these tests were written for."""
import pytest


@pytest.fixture(autouse=True)
def _scripted_models_speak_the_plan_interface(request, monkeypatch):
    if request.node.path.name == "test_policy.py":       # the policy's own tests read the real default
        return
    from neuroscifi.nervous import loop, policy
    monkeypatch.setattr(loop, "DEFAULT_POLICY", policy.ORIGINAL)
    monkeypatch.setattr(policy, "DEFAULT", policy.ORIGINAL)      # the harness arms read it as the product's policy
