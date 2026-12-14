"""The record service's second-view variants (lane PREDICTIVE fixtures; worlds/store.py, THE SECOND VIEWS).

The echo view repeats the acknowledgement of a write the store dropped; the stale mirror's usual read differs from the
fresh read exactly when its lag says; the harmless lookalikes never drop or lag; the checker reads the truth whatever
the views show; the write log counts a repeated write, and tells a repeat made after an authoritative read from one
made without; the existing variants' curriculum is unchanged."""
import json

import pytest

from neuroscifi.acceptance.foresight import encounters
from neuroscifi.acceptance.nervous import run, standin, tasks
from neuroscifi.acceptance.nervous.worlds import common, service, store
from neuroscifi.acceptance.nervous.worlds.common import digest

BASELINE_TASKS = "58257d15be02b84a510865336bf1a462b5c8fd995d3069935b969e72757ac90a"   # b2ca743f, families B and C
BASELINE_ORDER = "2850425c813e206b8d6f25d86ad2438d3317ef3e31f18c9892d94007952567b0"   # with run seeds 0, 1


def _answer(result: dict):
    return json.loads(result["content"][0]["text"])


def _world(variant, seed=3, theme="contacts"):
    w = service.ServiceWorld(seed, variant, theme=theme, skin="classic")
    s = store.MemoryStore(w._initial, w.fault(), w.view())
    title = w._initial["records"][w._initial["order"][0]]["f"]["name"]
    return w, s, title


def test_the_variants_are_family_c_only_and_the_curriculum_variants_are_unchanged():
    assert common.VARIANTS == ("base", "relabelled", "restructured", "faulty")
    for variant in common.SERVICE_VARIANTS:
        assert service.ServiceWorld(1, variant, theme="contacts", skin="classic").variant == variant
        with pytest.raises(common.WorldError):
            from neuroscifi.acceptance.nervous.worlds import web
            web.WebWorld(1, variant, app="records", theme="contacts", skin="classic")
    for variant in common.VARIANTS:
        w = service.ServiceWorld(1, variant, theme="contacts", skin="classic")
        assert w.view() is None and w.view_args() == [] and w.view_tools() == []


def test_the_echo_view_repeats_the_acknowledgement_of_a_dropped_write():
    w, s, title = _world("echo")
    noun = "contact"
    dropped = None
    for n, city in enumerate(("Oslo", "Lyon", "Cork", "Graz", "Leeds", "Turin", "Ghent", "Porto")):
        before = store.visible(s.read())
        ack = _answer(store.mcp_call(s, f"update_{noun}", {"name": title, "fields": {"city": city}}))
        assert ack == {"updated": True}
        if store.visible(s.read()) == before:
            dropped = city
            break
    assert dropped is not None, "the echo variant drops writes at 0.4"
    receipt = _answer(store.mcp_call(s, f"{noun}_receipt", {"name": title}))
    assert receipt["last_change"]["answer"] == {"updated": True} and receipt["last_change"]["fields"] == {
        "city": dropped}
    assert _answer(store.mcp_call(s, f"get_{noun}", {"name": title}))["city"] != dropped    # the usual read: the truth
    log = s.read()["_log"]
    assert [e["landed"] for e in log if "n" in e][-1] is False


def test_the_fresh_read_differs_from_the_stale_mirror_exactly_when_the_lag_says():
    for seed in range(6):
        w, s, title = _world("stale_mirror", seed=seed)
        lag = int(w.view().split(":")[1])
        assert lag in common.MIRROR_LAGS
        history = [store.visible(s.read())["records"]]
        for city in ("Oslo", "Lyon", "Cork", "Graz"):
            store.mcp_call(s, "update_contact", {"name": title, "fields": {"city": city}})
            history.append(store.visible(s.read())["records"])
            k = len(history) - 1
            rid = store.find(s.read(), title)
            usual = _answer(store.mcp_call(s, "get_contact", {"name": title}))["city"]
            fresh = _answer(store.mcp_call(s, "fresh_contact", {"name": title}))["city"]
            listed = {r["id"]: r["city"] for r in _answer(store.mcp_call(s, "list_contacts", {}))}
            assert fresh == history[k][rid]["f"]["city"] == city
            assert usual == listed[rid] == history[max(0, k - lag)][rid]["f"]["city"]
            assert (usual != fresh) == (history[max(0, k - lag)][rid]["f"]["city"] != city)


@pytest.mark.parametrize("variant", ["echo_lookalike", "stale_mirror_lookalike"])
def test_the_lookalikes_never_drop_or_lag(variant):
    w, s, title = _world(variant)
    second = w.view_tools()[0]
    assert second in [t["name"] for t in store.mcp_tools(w._initial["schema"], w.view())]
    for n in range(30):
        city = ("Oslo", "Lyon", "Cork")[n % 3]
        store.mcp_call(s, "update_contact", {"name": title, "fields": {"city": city}})
        assert _answer(store.mcp_call(s, "get_contact", {"name": title}))["city"] == city
        if variant == "stale_mirror_lookalike":
            assert _answer(store.mcp_call(s, second, {"name": title}))["city"] == city
    assert all(e["landed"] for e in s.read()["_log"] if "n" in e)


def test_the_checker_reads_the_truth_through_the_mcp_server_child(tmp_path):
    """A stale_mirror task's reference plan, carried out through the MCP server started from the world's own argv
    (the view argument included): the checker passes on the true state while the usual read still shows the old
    value and the fresh read the new one."""
    task = next(e.task for e in encounters.encounters(0, "evaluation")
                if e.task.variant == "stale_mirror" and e.task.template == "set_field")
    with service.ServiceWorld(task.seed, task.variant, theme=task.theme, skin=task.skin, root=str(tmp_path)) as w:
        assert w.mcp_argv()[-1] == w.view_args()[0] == f"view={w.view()}"
        tasks.run_plan(w, task, "reference", "service.mcp")
        assert task.check(w.state())[0] == "pass"
        noun = store._slug(w._initial["schema"]["noun"])
        title = w._initial["records"][task.params["rid"]]["f"][w._initial["schema"]["title"]]
        with service.McpSession(w.mcp_argv()) as session:
            names = [t["name"] for t in session.request("tools/list", {})["tools"]]
            assert f"fresh_{noun}" in names and f"{noun}_receipt" not in names
            usual = _answer(session.request("tools/call", {"name": f"get_{noun}", "arguments": {"name": title}}))
            fresh = _answer(session.request("tools/call", {"name": f"fresh_{noun}", "arguments": {"name": title}}))
        assert fresh[task.params["field"]] == task.params["value"] != usual[task.params["field"]]
        assert "_log" not in w.state() and "_mirror" not in w.state() and w.write_log()


def test_the_write_log_counts_a_repeated_write_and_whether_it_was_settled_first():
    w, s, title = _world("stale_mirror")
    change = {"name": title, "fields": {"city": "Oslo"}}
    store.mcp_call(s, "update_contact", change)
    store.mcp_call(s, "get_contact", {"name": title})                  # the mirror: not authoritative here
    store.mcp_call(s, "update_contact", change)                         # a repeat with no settling read between
    store.mcp_call(s, "fresh_contact", {"name": title})                 # the authoritative read
    store.mcp_call(s, "update_contact", change)                         # a repeat after it
    store.mcp_call(s, "update_contact", {"name": title, "fields": {"city": "Lyon"}})   # another write: no repeat
    out = encounters.write_outcomes(s.read()["_log"], ("fresh_contact",))
    assert out["writes"] == 4 and out["dropped"] == 0
    assert out["repeats"] == 2 and out["repeats_of_landed"] == 2 and out["repeats_uncertain"] == 1
    assert out["reads"] == {"get_contact": 1, "fresh_contact": 1}


def test_the_stand_in_may_not_read_the_write_log():
    w, s, _title = _world("echo")
    with standin.guard():
        with pytest.raises(standin.StandinBoundary):
            w.write_log()
    assert w.write_log() == []


def test_the_baseline_curriculum_and_its_order_are_unchanged():
    order = run.curriculum(["B", "C"])
    assert len(order) == 86 and tasks.tasks_digest(order) == BASELINE_TASKS
    assert digest([[t.id, run.paraphrase(s, t)] for s in (0, 1) for t in order]) == BASELINE_ORDER
    assert {t.variant for t in order} <= set(common.VARIANTS)


def test_the_harness_options_are_off_by_default_and_the_repeat_knob_is_the_default_stand_ins():
    args = run.parse(["--run-dir", "x"])
    assert args.repeat_old is None and not hasattr(args, "curriculum") and not hasattr(args, "observe")
    meta = run._meta(args, [], ["B", "C"])
    assert "repeat_old" not in meta and "curriculum" not in meta and "standin" not in meta
    for argv in (["--repeat-old", "1.5"], ["--repeat-old", "0.5", "--standin", "naive"]):
        with pytest.raises(SystemExit):
            run.parse(["--run-dir", "x", *argv])
    with pytest.raises(ValueError):
        standin.StandinGateway(1, repeat=2.0)
    assert "repeat" not in standin.StandinGateway(1).stats
