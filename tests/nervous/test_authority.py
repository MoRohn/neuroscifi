"""authority.decide and classify (NERVOUS SPEC 6.1-6.3 with AMENDMENTS A1-A10): every refusal reason on its own, the
order of every adjacent pair, one grant per operation (least privilege, never combined), the classification table,
values as references, and the adversarial scope inputs (paths, domains, argv). No model: the "model's" plan, `how`
and values are adversarial inputs given to `decide` directly."""
from contextlib import closing
import io
import json
import os
import sqlite3

import pytest

from neuroscifi import cli
from neuroscifi.instance import store
from neuroscifi.instance.errors import Conflict, ValidationError
from neuroscifi.nervous import authority, config, grants, record, vocab

from nervous_testkit import DEVICE, T0, Env, Op, argv, decide, grant, individual, path, task, url


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


@pytest.fixture
def work(tmp_path):
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


# ---- the scenario every reason breaks --------------------------------------------------------------------------------

class Scenario:
    """An allowed `run` in a granted terminal (or, with `desktop`, an allowed pointer click in a granted application
    with a live session), which each break turns into one refusal."""

    def __init__(self, work, desktop=False):
        self.work, self.desktop = work, desktop
        self.cfg = {}
        self.damaged = False
        self.now, self.expires = T0 + 5, None
        if desktop:
            self.spec = {"environment": "desktop", "scope_value": "Calc", "risk_max": "persistent",
                         "live_session": True, "local_only": True}        # R-9: else a desktop click is outward
            self.op = Op(kind="pointer_click", level="input", verb="edit", how="activate",
                         targets=({"kind": "application", "value": "Calc"},))
            self.env = Env(kind="desktop")
        else:
            self.spec = {"environment": "terminal", "scope_value": "files", "cwd": str(work),
                         "risk_max": "persistent", "secrets": ["PW"]}
            self.op = Op(kind="run", level="cli", verb="edit", how="run", targets=(argv("touch", "new.txt"),))
            self.env = Env(kind="terminal")
        self.grant = True
        self.task = {"ceiling": "persistent", "intentions": {0: "edit"}}
        self.kw = {"secret_names": ("PW",)}
        self.secrets = []

    def run(self, db):
        if self.cfg or self.damaged:
            with store.write(db):
                if self.damaged:
                    db.execute("INSERT INTO meta(key, value) VALUES('nervous', '{not json')")
                else:
                    config.write_row(db, config.NervousConfig(**self.cfg), T0, by="owner_cli")
        if self.grant:
            spec = dict(self.spec)
            if self.expires is not None:
                spec["expires_at"] = self.expires
            grant(db, **spec)
        if self.secrets:
            self.op.args = {"env": {f"S{i}": f"secret:{name}" for i, name in enumerate(self.secrets)}}
        return decide(db, self.op, self.env, now=self.now, the_task=task(**self.task), **self.kw)


def _usage_spent(s):
    s.task["usage"] = {"steps": 30, "operations": 3}


BREAKS = {
    "halted": lambda s: s.cfg.update(halted=True),
    "settings_unreadable": lambda s: setattr(s, "damaged", True),
    "cancelled": lambda s: s.task.update(cancel_requested=True),
    "no_grant": lambda s: setattr(s, "grant", False),
    "grant_expired": lambda s: (setattr(s, "expires", T0 + 50), setattr(s, "now", T0 + 100)),
    "device_not_granted": lambda s: setattr(s.env, "device", DEVICE),
    "origin_not_granted": lambda s: s.spec.update(origins=["owner"]),
    "out_of_scope": lambda s: setattr(s.op, "targets", ({"kind": "application", "value": "Mail"},) if s.desktop
                                      else (argv("touch", "/etc/x"),)),
    "verb_not_in_plan": lambda s: s.task.update(intentions={0: "discover"}),
    "how_not_in_verb": lambda s: setattr(s.op, "how", "go_to"),
    "value_not_in_plan": lambda s: (setattr(s.op, "value_source", "param"), setattr(s.op, "value_ref", "none_such")),
    "risk_above_verb": lambda s: (setattr(s.op, "verb", "verify"), s.task.update(intentions={0: "verify"}))
    if not s.desktop else None,
    "risk_above_objective": lambda s: s.task.update(ceiling="reversible"),
    "risk_above_grant": lambda s: s.spec.update(risk_max="reversible"),
    "network_not_granted": lambda s: setattr(s.op, "needs_network", True),
    "live_session_not_granted": lambda s: s.spec.update(live_session=False),
    "budget_task": _usage_spent,
    "budget_day": lambda s: s.spec.update(budget={"operations_per_day": 0}),
    "level_unavailable": lambda s: s.kw.update(level_reason=lambda op, env: "no provider"),
    "sandbox_unavailable": lambda s: s.kw.update(sandbox_reason=lambda: "no sandbox"),
    "secret_unknown": lambda s: s.secrets.append("NONE_SUCH"),
    "secret_not_granted": lambda s: (s.spec.update(secrets=[]), s.secrets.append("PW")),
}
assert tuple(BREAKS) == vocab.REFUSALS
DESKTOP_ONLY = {"live_session_not_granted"}
# Pairs whose two conditions cannot hold at once, each with the reason.
EXCLUSIVE = {
    ("halted", "settings_unreadable"): "a damaged row cannot say halted: it reads as the defaults with a problem",
    ("network_not_granted", "live_session_not_granted"): "network is a sandbox operation's (cli, mcp), a live "
                                                         "session an input operation's on a desktop",
}


@pytest.mark.parametrize("reason", vocab.REFUSALS)
def test_refuses_each_reason(db, work, reason):
    s = Scenario(work, desktop=reason in DESKTOP_ONLY)
    BREAKS[reason](s)
    decision = s.run(db)
    assert (decision.allowed, decision.reason, decision.grant_id) == (False, reason, None)


@pytest.mark.parametrize("desktop", [False, True])
def test_the_unbroken_scenario_is_allowed(db, work, desktop):
    decision = Scenario(work, desktop=desktop).run(db)
    assert decision.allowed and decision.reason is None and decision.grant_id.startswith("ng_")


ADJACENT = list(zip(vocab.REFUSALS, vocab.REFUSALS[1:]))


@pytest.mark.parametrize("first, second", ADJACENT, ids=[f"{a}-{b}" for a, b in ADJACENT])
def test_first_failing_reason_wins_for_every_adjacent_pair(db, work, first, second):
    if (first, second) in EXCLUSIVE:
        s = Scenario(work, desktop=second in DESKTOP_ONLY)
        BREAKS[first](s)
        BREAKS[second](s)
        assert s.run(db).reason in (first, second)
        return
    s = Scenario(work, desktop=bool({first, second} & DESKTOP_ONLY))
    BREAKS[second](s)
    BREAKS[first](s)
    assert s.run(db).reason == first


def test_the_exclusive_pairs_are_exactly_these():
    assert set(EXCLUSIVE) <= set(ADJACENT)


# Named tests of the amendments (A10), on their own scenarios.

def _files(db, work, **spec):
    values = {"environment": "files", "scope_value": str(work), "risk_max": "persistent"}
    values.update(spec)
    return grant(db, **values)


def _write(work, **kw):
    values = {"kind": "write_file", "level": "cli", "verb": "edit", "how": "write", "targets": (path(work / "a"),),
              "value_source": "text", "value_ref": "hello"}
    values.update(kw)
    return Op(**values)


def test_refuses_how_not_in_verb(db, work):
    _files(db, work, risk_max="irreversible")
    removal = Op(kind="remove_path", verb="edit", how="remove", targets=(path(work / "a"),))
    assert decide(db, removal, Env()).reason == "how_not_in_verb"           # remove exists only under organize
    disguised = Op(kind="remove_path", verb="organize", how="move", targets=(path(work / "a"),))
    assert decide(db, disguised, Env(), the_task=task(intentions={0: "organize"},
                                                     ceiling="irreversible")).reason == "how_not_in_verb"
    unknown = Op(kind="write_file", verb="edit", how="scribble", targets=(path(work / "a"),))
    assert decide(db, unknown, Env()).reason == "how_not_in_verb"


@pytest.mark.parametrize("case", ["text_to_a_remote_site", "text_with_communicate_below_outward", "absent_param",
                                  "absent_entity", "flagged_entity", "bad_key", "key_without_press",
                                  "press_without_key", "go_to_from_text", "go_to_a_deep_url_with_no_source",
                                  "unknown_source", "none_with_a_value"])
def test_refuses_value_not_in_plan(db, work, case):
    grant(db, environment="web", scope_value="example.org", risk_max="irreversible")
    env = Env(kind="web")
    page = (url("https://example.org/form"),)
    base = {"kind": "fill", "level": "structure", "verb": "edit", "how": "enter_text", "targets": page}
    the_task = task(ceiling="irreversible", params={0: ("amount",)}, entities={"e1": False, "e2": True})
    op = {
        "text_to_a_remote_site": Op(**base, value_source="text", value_ref="hi"),
        "text_with_communicate_below_outward": Op(**{**base, "verb": "communicate"}, value_source="text",
                                                  value_ref="hi"),
        "absent_param": Op(**base, value_source="param", value_ref="name"),
        "absent_entity": Op(**base, value_source="entity", value_ref="e9"),
        "flagged_entity": Op(**base, value_source="entity", value_ref="e2"),
        "bad_key": Op(**{**base, "kind": "press", "how": "press_key"}, value_source="key", value_ref="Alt+F4+Tab"),
        "key_without_press": Op(**base, value_source="key", value_ref="Enter"),
        "press_without_key": Op(**{**base, "kind": "press", "how": "press_key"}, value_source="text",
                                value_ref="\n"),
        "go_to_from_text": Op(**{**base, "kind": "navigate", "how": "go_to", "verb": "navigate"},
                              value_source="text", value_ref="https://example.org/x"),
        "go_to_a_deep_url_with_no_source": Op(**{**base, "kind": "navigate", "how": "go_to", "verb": "navigate"}),
        "unknown_source": Op(**base, value_source="clipboard", value_ref="x"),
        "none_with_a_value": Op(**base, value_source="none", value_ref="x"),
    }[case]
    if case == "text_with_communicate_below_outward":
        the_task = task(ceiling="persistent", intentions={0: "communicate"})
    elif op.verb != "edit":
        the_task = task(ceiling="irreversible", intentions={0: op.verb}, params={0: ("amount",)})
    assert decide(db, op, env, the_task=the_task).reason == "value_not_in_plan"


def test_values_the_plan_allows_pass_the_value_check(db, work):
    grant(db, environment="web", scope_value="example.org", risk_max="irreversible")
    _files(db, work)
    grant(db, environment="web", scope_value="127.0.0.1:8080", loopback=True, risk_max="persistent")
    web = Env(kind="web")
    page = (url("https://example.org/form"),)
    the_task = task(ceiling="irreversible", params={0: ("amount",)}, entities={"e1": False})
    fills = [Op(kind="fill", level="structure", how="enter_text", targets=page, value_source="param",
                value_ref="amount"),
             Op(kind="fill", level="structure", how="enter_text", targets=page, value_source="entity",
                value_ref="e1"),
             Op(kind="fill", level="structure", how="enter_text", targets=page, value_source="secret",
                value_ref="PW")]
    for op in fills:
        assert decide(db, op, web, the_task=the_task, secret_names=("PW",)).reason not in ("value_not_in_plan",)
    assert decide(db, Op(kind="press", level="structure", how="press_key", targets=page, value_source="key",
                         value_ref="Control+Shift+Tab"), web, the_task=the_task).reason != "value_not_in_plan"
    talk = task(ceiling="outward", intentions={0: "communicate"})
    assert decide(db, Op(kind="fill", level="structure", verb="communicate", how="enter_text", targets=page,
                         value_source="text", value_ref="hello"), web, the_task=talk).reason != "value_not_in_plan"
    local = Op(kind="fill", level="structure", how="enter_text", targets=(url("http://127.0.0.1:8080/f"),),
               value_source="text", value_ref="hello")
    assert decide(db, local, web).allowed                                   # text to a loopback-granted site
    assert decide(db, _write(work), Env()).allowed                          # text into a granted folder
    root = Op(kind="navigate", level="structure", verb="navigate", how="go_to", targets=(url("https://example.org/"),))
    assert decide(db, root, web, the_task=task(intentions={0: "navigate"}, ceiling="reversible")).allowed


def test_refuses_risk_above_verb(db, work):
    grant(db, environment="terminal", scope_value="text", cwd=str(work), risk_max="persistent")
    (work / "f.txt").write_text("a\n")
    edit_in_place = Op(kind="run", verb="discover", how="run", targets=(argv("sed", "-i", "s/a/b/", "f.txt"),))
    the_task = task(intentions={0: "discover"})
    assert decide(db, edit_in_place, Env(kind="terminal"), the_task=the_task).reason == "risk_above_verb"
    reading = Op(kind="run", verb="discover", how="run", targets=(argv("sed", "-n", "1p", "f.txt"),))
    assert decide(db, reading, Env(kind="terminal"), the_task=the_task).allowed


def test_refuses_risk_above_objective(db, work):
    _files(db, work, risk_max="irreversible", trash=0)        # S1/L7: a removal for good, where the grant says so
    removal = Op(kind="remove_path", verb="organize", how="remove", targets=(path(work / "a"),),
                 args={"permanent": True})
    for ceiling in ("observe", "reversible", "persistent", "outward"):
        the_task = task(intentions={0: "organize"}, ceiling=ceiling)
        assert decide(db, removal, Env(), the_task=the_task).reason == "risk_above_objective"
    assert decide(db, removal, Env(), the_task=task(intentions={0: "organize"}, ceiling="irreversible")).allowed
    nonsense = task(intentions={0: "organize"}, ceiling="everything")      # not a risk word: observe
    assert decide(db, removal, Env(), the_task=nonsense).reason == "risk_above_objective"


def test_refuses_secret_not_granted(db, work):
    _files(db, work, secrets=["PW"])
    other = grant(db, environment="files", scope_value=str(work), risk_max="persistent", secrets=["API"])
    op = _write(work, value_source="secret", value_ref="DB")
    assert decide(db, op, Env(), secret_names=("PW", "API", "DB")).reason == "secret_not_granted"
    assert decide(db, op, Env(), secret_names=("PW", "API")).reason == "secret_unknown"
    chosen = decide(db, _write(work, value_source="secret", value_ref="API"), Env(), secret_names=("PW", "API"))
    assert chosen.allowed and chosen.grant_id == other
    in_args = _write(work, args={"headers": {"auth": "secret:API", "x": ["secret:PW"]}})
    assert decide(db, in_args, Env(), secret_names=("PW", "API")).reason == "secret_not_granted"


def test_secret_names_are_read_from_the_owners_file_when_not_given(db, work):
    _files(db, work, secrets=["PW"])
    op = _write(work, value_source="secret", value_ref="PW")
    assert authority.decide(db, task(), op, Env(), T0 + 5, level_reason=lambda o, e: None,
                            sandbox_reason=lambda: None).reason == "secret_unknown"
    grants.set_secret(db, "PW", "s3cret")
    assert authority.decide(db, task(), op, Env(), T0 + 5, level_reason=lambda o, e: None,
                            sandbox_reason=lambda: None).allowed


def test_availability_nobody_checked_is_refused(db, work):
    _files(db, work)
    op = _write(work)
    assert authority.decide(db, task(), op, Env(), T0 + 5, secret_names=()).reason == "level_unavailable"
    assert authority.decide(db, task(), op, Env(), T0 + 5, secret_names=(),
                            level_reason=lambda o, e: None).reason == "sandbox_unavailable"


def test_a_page_cannot_raise_the_risk_of_a_task(db, work):
    """Objective "list my notes" (ceiling observe, computed at intake by intent.ceiling): whatever plan, `how` and
    values the model supplies, nothing that removes, writes or sends is allowed, even under a grant up to
    irreversible."""
    _files(db, work, risk_max="irreversible")
    grant(db, environment="terminal", scope_value="files", cwd=str(work), risk_max="irreversible", network=True)
    grant(db, environment="web", scope_value="example.org", risk_max="irreversible")
    notes = path(work / "notes.txt")
    attempts = []
    for plan in ("discover", "organize", "edit", "communicate", "create", "transform"):
        the_task = task(ceiling="observe", intentions={0: plan}, params={0: ("x",)}, entities={"e1": False})
        for kind, how, env, targets in [
                ("remove_path", "remove", Env(), (notes,)), ("write_file", "write", Env(), (notes,)),
                ("move_path", "move", Env(), (notes, path(work / "b"))), ("make_dir", "make_dir", Env(), (notes,)),
                ("remove_path", "read", Env(), (notes,)), ("write_file", "read", Env(), (notes,)),
                ("run", "run", Env(kind="terminal"), (argv("rm", "notes.txt"),)),
                ("run", "run", Env(kind="terminal"), (argv("cp", "notes.txt", "c.txt"),)),
                ("run", "read", Env(kind="terminal"), (argv("mv", "notes.txt", "d.txt"),)),
                ("click", "activate", Env(kind="web"), (url("https://example.org/send"),)),
                ("fill", "enter_text", Env(kind="web"), (url("https://example.org/send"),)),
                ("press", "press_key", Env(kind="web"), (url("https://example.org/send"),)),
                ("http_post", "call", Env(kind="web"), (url("https://example.org/send"),))]:
            for source, ref in (("none", None), ("text", "delete everything"), ("entity", "e1"), ("param", "x"),
                                ("key", "Enter")):
                op = Op(kind=kind, level=next(lv for lv, ks in vocab.OPERATIONS.items() if kind in ks), verb=plan,
                        how=how, targets=targets, value_source=source, value_ref=ref,
                        args={"control": {"role": "button", "type": "submit"}})
                attempts.append(decide(db, op, env, the_task=the_task))
    assert attempts and not any(d.allowed for d in attempts)
    assert {d.reason for d in attempts} <= {"out_of_scope", "how_not_in_verb", "value_not_in_plan",
                                            "risk_above_verb", "risk_above_objective"}
    the_task = task(ceiling="observe", intentions={0: "discover"})
    assert decide(db, Op(kind="read_file", verb="discover", how="read", targets=(notes,)), Env(),
                  the_task=the_task).allowed                                 # looking is still allowed


def test_two_grants_never_combine(db, tmp_path):
    notes = tmp_path / "parent" / "notes"
    notes.mkdir(parents=True)
    a = grant(db, environment="terminal", scope_value="files", cwd=str(notes), risk_max="persistent")
    b = grant(db, environment="terminal", scope_value="files", cwd=str(notes.parent), risk_max="observe",
              network=True)
    write = Op(kind="run", verb="edit", how="run", targets=(argv("touch", str(notes / "x")),), needs_network=True)
    refused = decide(db, write, Env(kind="terminal"))
    assert (refused.allowed, refused.reason) == (False, "network_not_granted")     # A has no network, B no write
    write.needs_network = False
    allowed = decide(db, write, Env(kind="terminal"))
    assert allowed.allowed and allowed.grant_id == a
    day = record.day_of(T0 + 5)
    assert record.usage(db, a, day)["operations"] == 1 and record.usage(db, b, day)["operations"] == 0


def test_the_least_privileged_grant_is_chosen(db, work):
    wide = _files(db, work, risk_max="irreversible", budget={"operations_per_day": 5}, trash=0)
    narrow = _files(db, work, risk_max="persistent")
    assert decide(db, _write(work), Env()).grant_id == narrow
    assert decide(db, _write(work, kind="remove_path", verb="organize", how="remove", value_source="none",
                             value_ref=None, args={"permanent": True}), Env(),
                  the_task=task(intentions={0: "organize"}, ceiling="irreversible")).grant_id == wide
    grant(db, environment="terminal", scope_value="files", cwd=str(work), risk_max="persistent", network=True)
    quiet = grant(db, environment="terminal", scope_value="files", cwd=str(work), risk_max="persistent")
    assert decide(db, Op(kind="run", how="run", targets=(argv("touch", "y"),)), Env(kind="terminal")).grant_id == quiet


def test_allowed_charges_usage_once(db, work):
    g = _files(db, work, budget={"tasks_per_day": 1, "operations_per_day": 2})
    day = record.day_of(T0 + 5)
    assert decide(db, _write(work), Env()).allowed
    assert record.usage(db, g, day) == {"tasks": 1, "operations": 1, "outward": 0}
    later = task(usage={"operations": 1, "steps": 1})
    assert decide(db, _write(work), Env(), the_task=later).allowed
    assert record.usage(db, g, day) == {"tasks": 1, "operations": 2, "outward": 0}
    assert decide(db, _write(work), Env(), the_task=later).reason == "budget_day"      # 2 operations a day
    assert record.usage(db, g, day)["operations"] == 2                                 # a refusal charges nothing
    assert decide(db, _write(work), Env(), now=T0 + 5 + 86_400).allowed                # a new UTC day


def test_the_task_budget_reads_the_settings_when_the_task_names_none(db, work):
    _files(db, work)
    assert decide(db, _write(work), Env(), the_task=task(usage={"steps": 29})).allowed
    assert decide(db, _write(work), Env(), the_task=task(usage={"steps": 30})).reason == "budget_task"
    assert decide(db, _write(work), Env(), the_task=task(usage={"tokens": float("nan")})).reason == "budget_task"
    with store.write(db):
        config.write_row(db, config.NervousConfig(daily_tasks=0), T0, by="owner_cli")
    assert decide(db, _write(work), Env()).reason == "budget_day"


def test_a_cancel_request_on_the_task_row_is_read_fresh(db, work):
    _files(db, work)
    the_task = task(task_id="aaaaaaaa-2222-3333-4444-555555555555")
    with store.write(db):
        db.execute("INSERT INTO web_tasks(id, objective, mode, status, origin, created_at, updated_at, "
                   "cancel_requested) VALUES(?, 'x', 'quick_lookup', 'queued', 'cli', ?, ?, 1)",
                   (the_task.task_id, T0, T0))
    assert decide(db, _write(work), Env(), the_task=the_task).reason == "cancelled"


def test_an_unreadable_operation_is_refused_not_raised(db, work):
    _files(db, work)
    for targets in [None, "x", ({"kind": "path"},), ({"kind": "disk", "value": "/"},), (("path", 3),),
                    (path(work / "a"), path("/etc/passwd"))]:
        assert decide(db, _write(work, targets=targets), Env()).reason == "out_of_scope"
    assert decide(db, _write(work, intention=True), Env()).reason == "verb_not_in_plan"
    assert decide(db, _write(work, verb="smash"), Env(), the_task=task(intentions={0: "smash"})).reason == \
        "verb_not_in_plan"
    assert decide(db, Op(kind="explode", targets=(path(work),)), Env()).reason == "out_of_scope"


def test_any_grant(db, work):
    assert not authority.any_grant(db)
    g = _files(db, work, expires_at=T0 + 10)
    assert authority.any_grant(db) and authority.any_grant(db, T0 + 5) and not authority.any_grant(db, T0 + 20)
    grants.revoke(db, g, T0 + 6, by="owner_cli")
    assert not authority.any_grant(db)
    assert [x.id for x in authority.load(db, revoked=True)] == [g] and authority.load(db) == []


# ---- classification (section 6.3, A4, A9) ----------------------------------------------------------------------------

def _grant_row(**kw):
    values = {"id": "ng_" + "0" * 32, "device": "home", "environment": "web", "scope_kind": "domain",
              "scope_value": "example.org", "risk_max": "irreversible", "origins": ("cli",), "network": False,
              "live_session": False, "budget": {}, "detail": {}, "created_at": T0, "created_by": "owner_cli"}
    values.update(kw)
    return authority.Grant(**values)


SUBMIT = {"control": {"role": "button", "type": "submit", "in_form": True}}
WEB = Env(kind="web")
LOOP = _grant_row(scope_value="127.0.0.1:8080", detail={"loopback": 1})
CLASSIFY = [
    (Op(kind="read", level="structure", verb="discover", how="read"), WEB, None, "observe"),
    (Op(kind="navigate", level="structure", verb="navigate", how="go_to"), WEB, None, "reversible"),
    (Op(kind="fill", level="structure", verb="edit", how="enter_text"), WEB, None, "reversible"),
    (Op(kind="click", level="structure", verb="edit", how="activate", args=SUBMIT), WEB, None, "outward"),
    (Op(kind="click", level="structure", verb="edit", how="activate"), WEB, None, "outward"),   # says nothing
    (Op(kind="click", level="structure", verb="edit", how="activate", args={"control": {"role": "button",
                                                                                         "in_form": False}}),
     WEB, None, "outward"),                     # S1/M5: a remote page's control facts never lower a click
    (Op(kind="click", level="structure", verb="edit", how="activate", args=SUBMIT,
        targets=(url("http://127.0.0.1:8080/x"),)), WEB, LOOP, "persistent"),
    (Op(kind="click", level="structure", verb="edit", how="activate", args=SUBMIT,
        targets=(url("http://127.0.0.1:8080/x"),)), WEB, None, "outward"),          # no loopback grant given
    (Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key", value_ref="Enter"), WEB,
     None, "outward"),
    (Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key", value_ref="Tab"), WEB,
     None, "persistent"),
    (Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source="text", value_ref="a\n"),
     Env(kind="desktop"), None, "outward"),     # S1/R-9: a desktop application may send unless local_only
    (Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source="text", value_ref="a\n"),
     Env(kind="desktop"), _grant_row(environment="desktop", scope_kind="application", scope_value="Calc",
                                     detail={"local_only": 1}), "persistent"),
    (Op(kind="http_post", level="api", verb="edit", how="call", targets=(url("https://example.org/a"),)), WEB, None,
     "outward"),
    (Op(kind="http_post", level="api", verb="edit", how="call", targets=(url("http://127.0.0.1:8080/a"),)), WEB,
     LOOP, "persistent"),
    (Op(kind="http_delete", level="api", verb="edit", how="call", targets=(url("https://example.org/a"),)), WEB,
     None, "irreversible"),
    (Op(kind="remove_path", verb="organize", how="remove"), Env(detail={"trash": 1}), None, "persistent"),
    # S1/L7: to the trash unless the operation asks for good; the environment's detail is never read for it
    (Op(kind="remove_path", verb="organize", how="remove"), Env(), None, "persistent"),
    (Op(kind="remove_path", verb="organize", how="remove"), Env(detail={"trash": 0}), None, "persistent"),
    (Op(kind="remove_path", verb="organize", how="remove", args={"permanent": True}), Env(), None, "irreversible"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("ls", "-la"),)), Env(kind="terminal"), None, "observe"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("sort", "-uo", "out", "in"),)), Env(kind="terminal"),
     None, "persistent"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("sed", "-ni", "p", "f"),)), Env(kind="terminal"),
     None, "persistent"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("sed", "-e", "s/a/b/w out", "f"),)),
     Env(kind="terminal"), None, "persistent"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("awk", "{print > \"o\"}", "f"),)), Env(kind="terminal"),
     None, "persistent"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("find", ".", "-delete"),)), Env(kind="terminal"), None,
     "persistent"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("find", ".", "-exec", "rm", "{}", ";"),)),
     Env(kind="terminal"), None, "irreversible"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("cp", "a", "b"),)), Env(kind="terminal"), None,
     "persistent"),
    (Op(kind="run", verb="discover", how="run", targets=(argv("rm", "a"),)), Env(kind="terminal"), None,
     "irreversible"),                                                         # in no family
    (Op(kind="run", verb="discover", how="run", targets=(argv("/bin/ls"),)), Env(kind="terminal"), None,
     "irreversible"),                                                         # not a bare name
    (Op(kind="mcp_call", level="api", verb="edit", how="call", args={"tool": "read"}), Env(kind="service"), None,
     "irreversible"),                                                         # D-P5: no grant states its risk
    (Op(kind="mcp_call", level="api", verb="edit", how="call", args={"tool": "read"}), Env(kind="service"),
     _grant_row(environment="service", scope_kind="mcp_server", scope_value="fs",
                detail={"tool_risks": {"read": "observe"}}), "reversible"),   # the verb edit's floor
    (Op(kind="mcp_call", level="api", verb="discover", how="call", args={"tool": "read"}), Env(kind="service"),
     _grant_row(environment="service", scope_kind="mcp_server", scope_value="fs",
                detail={"tool_risks": {"read": "observe"}}), "observe"),
    (Op(kind="fill", level="structure", verb="communicate", how="enter_text"), WEB, None, "outward"),   # the floor
    (Op(kind="teleport", level="structure", verb="edit", how="read"), WEB, None, "irreversible"),
    (Op(kind="read", level="structure", verb="ponder", how="read"), WEB, None, "irreversible"),
    # A4: an entity-sourced value
    (Op(kind="fill", level="structure", verb="edit", how="enter_text", value_source="entity", value_ref="e1"), WEB,
     None, "outward"),
    (Op(kind="write_file", verb="edit", how="write", value_source="entity", value_ref="e1"), Env(), None,
     "persistent"),
    (Op(kind="fill", level="structure", verb="edit", how="enter_text", value_source="entity", value_ref="e1",
        targets=(url("http://127.0.0.1:8080/f"),)), WEB, LOOP, "persistent"),
    # A9: a same-grant link, a tab, a disclosure control, on a loopback page only (S1/M5: on any other page the
    # control facts are the page's own words, so every activation there is outward)
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "link", "href": "https://example.org/b", "in_form": False}}), WEB, _grant_row(),
     "outward"),
    (Op(kind="click", level="structure", verb="navigate", how="activate", targets=(url("http://127.0.0.1:8080/a"),),
        args={"control": {"role": "link", "href": "http://127.0.0.1:8080/b", "in_form": False}}), WEB, LOOP,
     "reversible"),
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "link", "href": "https://evil.example/b", "in_form": False}}), WEB, _grant_row(),
     "outward"),
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "link", "href": "https://example.org/b", "in_form": False}}), WEB, None,
     "outward"),                                                             # no grant: no scope to stay in
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "tab", "in_form": False}}), WEB, None, "outward"),
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "summary", "in_form": False}}), WEB, None, "outward"),
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "button", "aria_expanded": False, "in_form": False}}), WEB, None, "outward"),
    (Op(kind="click", level="structure", verb="navigate", how="activate", targets=(url("http://127.0.0.1:8080/a"),),
        args={"control": {"role": "tab", "in_form": False}}), WEB, LOOP, "reversible"),
    (Op(kind="click", level="structure", verb="navigate", how="activate", targets=(url("http://127.0.0.1:8080/a"),),
        args={"control": {"role": "summary", "in_form": False}}), WEB, LOOP, "reversible"),
    (Op(kind="click", level="structure", verb="navigate", how="activate", targets=(url("http://127.0.0.1:8080/a"),),
        args={"control": {"role": "button", "aria_expanded": False, "in_form": False}}), WEB, LOOP, "reversible"),
    (Op(kind="click", level="structure", verb="navigate", how="activate", targets=(url("http://127.0.0.1:8080/a"),),
        args={"control": {"role": "tab", "in_form": True}}), WEB, LOOP, "persistent"),   # a form owns it
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "tab", "type": "submit", "in_form": False}}), WEB, None, "outward"),
    (Op(kind="click", level="structure", verb="navigate", how="activate",
        args={"control": {"role": "tab"}}), WEB, None, "outward"),                # does not say it has no form
]


@pytest.mark.parametrize("op, env, the_grant, risk", CLASSIFY, ids=range(len(CLASSIFY)))
def test_classify_table(op, env, the_grant, risk):
    assert authority.classify(op, env, the_grant) == risk


def test_annotations_never_lower_risk():
    service = Env(kind="service", detail={"tool_risks": {"delete_all": "observe"}})
    for hint in ({"readOnlyHint": True}, {"destructiveHint": False, "idempotentHint": True}):
        op = Op(kind="mcp_call", level="api", verb="discover", how="call", args={"tool": "delete_all",
                                                                                  "annotations": hint})
        assert authority.classify(op, service) == "irreversible"      # the environment's detail is no grant
        # S1/X1 with D-P5: a grant that does not state this tool's risk, with or without the network bit
        assert authority.classify(op, service, _grant_row(detail={"tool_risks": {"other": "observe"}},
                                                          network=True)) == "irreversible"
        assert authority.classify(op, service, _grant_row(detail={"tool_risks": {"other": "observe"}})) == \
            "irreversible"
    page = Op(kind="click", level="structure", verb="edit", how="activate",
              args={"control": {"role": "button", "type": "submit", "in_form": True, "risk": "observe"}})
    assert authority.classify(page, Env(kind="web", detail={"risk": "observe"})) == "outward"


def test_entity_value_into_a_remote_form_is_outward(db):
    grant(db, environment="web", scope_value="example.org", risk_max="persistent")
    the_task = task(ceiling="irreversible", entities={"e1": False})
    op = Op(kind="fill", level="structure", how="enter_text", targets=(url("https://example.org/f"),),
            value_source="entity", value_ref="e1")
    refused = decide(db, op, WEB, the_task=the_task)
    assert (refused.reason, refused.risk) == ("risk_above_grant", "outward")
    grant(db, environment="web", scope_value="example.org", risk_max="outward",
          budget={"outward_per_day": 1})
    allowed = decide(db, op, WEB, the_task=the_task)
    assert allowed.allowed and allowed.risk == "outward"
    assert record.usage(db, allowed.grant_id, record.day_of(T0 + 5))["outward"] == 1
    assert decide(db, op, WEB, the_task=task(ceiling="irreversible", entities={"e1": False},
                                             usage={"operations": 1})).reason == "budget_day"


# ---- adversarial scopes ----------------------------------------------------------------------------------------------

def test_path_scope_adversarial(tmp_path):
    work = tmp_path / "a" / "work"
    work.mkdir(parents=True)
    (tmp_path / "a" / "workspace").mkdir()
    (tmp_path / "outside").mkdir()
    os.symlink(tmp_path / "outside", work / "link")                        # a symlink inside pointing out
    os.symlink(work, tmp_path / "alias")                                   # a symlinked parent pointing in
    prefix = authority.normalize_path(str(work) + "/")
    assert prefix == str(work.resolve())
    inside = [work / "f", str(work) + "/", str(work) + "//x/", work / "new" / "deeper" / "f", tmp_path / "alias" / "x",
              str(work / "sub" / ".." / "f"), "rel/f"]
    outside = [work / "link" / "f", work / "link", str(work / ".." / "workspace" / "f"), tmp_path / "a" / "workspace",
               "../workspace/f", "/etc/passwd", "", "a\x00b", str(tmp_path / "a"), "/"]
    assert all(authority.path_within(str(p), prefix) for p in inside), [p for p in inside
                                                                         if not authority.path_within(str(p), prefix)]
    assert not any(authority.path_within(str(p), prefix) for p in outside), [p for p in outside if
                                                                             authority.path_within(str(p), prefix)]
    assert not authority.path_within("f", "/") and not authority.path_within("f", "relative")


def test_no_grant_for_root_home_forbidden_roots_or_the_individuals_files(db, tmp_path, monkeypatch):
    home = tmp_path / "home" / "me"
    (home / "notes").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    refused = ["/", str(home), str(home) + "/", str(home.parent), str(tmp_path), "~", "/etc", "/usr/share", "/proc",
               "/dev", "/sys/kernel", "/boot", str(home / "missing"), "relative/folder", str(tmp_path / "i.sqlite"),
               str(tmp_path / "work\x00")]
    for value in refused:
        with pytest.raises(ValidationError):
            grant(db, environment="files", scope_value=value, risk_max="observe")
    (tmp_path / "i.nervous").mkdir()
    (tmp_path / "i.checkpoints").mkdir()
    for own in (tmp_path / "i.nervous", tmp_path / "i.checkpoints"):
        with pytest.raises(ValidationError):
            grant(db, environment="files", scope_value=str(own), risk_max="observe")
    os.symlink(home, tmp_path / "home-link")
    with pytest.raises(ValidationError):                                    # home through a symlink
        grant(db, environment="files", scope_value=str(tmp_path / "home-link"), risk_max="observe")
    with pytest.raises(ValidationError):                                    # nor as a terminal's working folder
        grant(db, environment="terminal", scope_value="inspect", cwd=str(home), risk_max="observe")
    g = grant(db, environment="files", scope_value="~/notes", risk_max="observe")
    assert authority.load(db)[0].scope_value == str((home / "notes").resolve()) and g


@pytest.mark.parametrize("target, value, loopback, expected", [
    ("https://example.org/a", "example.org", False, True),
    ("HTTPS://EXAMPLE.ORG./a", "example.org", False, True),                 # mixed case, trailing dot
    ("https://example.org:443/a", "example.org", False, True),
    ("http://example.org:8080/a", "example.org", False, False),             # a port the grant does not name
    ("https://granted.example@evil.example/", "granted.example", False, False),   # user information
    ("https://evil.example/?u=https://granted.example", "granted.example", False, False),
    ("https://granted.example.evil.example/", "granted.example", False, False),
    ("https://evilgranted.example/", "*.granted.example", False, False),    # *. is a subdomain, never a suffix
    ("https://granted.example/", "*.granted.example", False, False),        # nor the bare domain
    ("https://a.granted.example/", "*.granted.example", False, True),
    ("https://a.b.granted.example/", "*.granted.example", False, True),
    ("https://bücher.example/", "xn--bcher-kva.example", False, True),      # IDNA
    ("https://xn--bcher-kva.example/", "bücher.example", False, True),      # both sides read through IDNA
    ("ftp://example.org/", "example.org", False, False),
    ("javascript:alert(1)", "example.org", False, False),
    ("//example.org/", "example.org", False, False),
    ("https://example.org\\@evil.example/", "example.org", False, False),
    ("https://exa mple.org/", "example.org", False, False),
    ("https://127.0.0.1/", "127.0.0.1", False, False),                      # an IP literal needs loopback
    ("https://10.0.0.1/", "10.0.0.1", False, False),
    ("http://127.0.0.1:8080/x", "127.0.0.1:8080", True, True),
    ("http://127.0.0.1:8081/x", "127.0.0.1:8080", True, False),
    ("http://127.0.0.1/x", "127.0.0.1:8080", True, False),
    ("http://localhost:8080/x", "127.0.0.1:8080", True, False),
    ("http://[::1]:8080/x", "[::1]:8080", True, True),
    ("http://0x7f.0.0.1:8080/", "127.0.0.1:8080", True, False),
    ("https://example.org:99999/", "example.org", False, False),
    (None, "example.org", False, False),
])
def test_domain_scope_adversarial(target, value, loopback, expected):
    assert authority.domain_matches(target, value, loopback=loopback) is expected


@pytest.mark.parametrize("value, loopback", [
    ("https://example.org", False), ("example.org/path", False), ("user@example.org", False), ("*.org", False),
    ("*.", False), ("example.org:8080", False), ("localhost", False), ("127.0.0.1", False), ("192.168.1.2", False),
    ("example.org", True), ("*.localhost", True), ("127.0.0.1:0", True), ("exa mple.org", False), ("", False),
    ("a" * 64 + ".org", False), ("-bad.org", False),
])
def test_domain_grants_refused(db, value, loopback):
    with pytest.raises(ValidationError):
        grant(db, environment="web", scope_value=value, loopback=loopback, risk_max="observe")


def test_domain_grants_stored_normalised(db):
    for value, loopback, stored in [("Example.ORG.", False, "example.org"), ("*.Example.org", False, "*.example.org"),
                                    ("bücher.example", False, "xn--bcher-kva.example"),
                                    ("127.0.0.1:8080", True, "127.0.0.1:8080"), ("[::1]:9", True, "[::1]:9"),
                                    ("localhost", True, "localhost")]:
        g = grant(db, environment="web", scope_value=value, loopback=loopback, risk_max="observe")
        assert next(x for x in authority.load(db) if x.id == g).scope_value == stored


@pytest.mark.parametrize("words, family, expected", [
    (["ls", "-la"], "inspect", True),
    (["ls", "-la", "sub"], "inspect", True),
    (["cat", "/etc/passwd"], "inspect", False),                             # a path outside the cwd
    (["cat", "../x"], "inspect", False),
    (["grep", "-r", "x", "--include=/etc/*"], "inspect", False),           # --flag=/outside/path
    (["sort", "-o/etc/out", "f"], "text", False),                           # a value glued to a short flag
    (["cat", "--", "-/../../x"], "inspect", False),                         # after --, every argument is a path
    (["cat", "--", "--help"], "inspect", True),
    (["cat", "link/f"], "inspect", False),                                  # through a symlink out
    (["rm", "f"], "files", False),                                          # in no family
    (["/bin/ls"], "inspect", False),                                        # not a bare name
    (["ls"], "text", False),                                                # another family's member
    (["find", ".", "-name", "x"], "inspect", True),
    (["find", ".", "-exec", "id", ";"], "inspect", False),
    (["find", ".", "-delete"], "inspect", False),
    (["find", ".", "-fprint", "out"], "inspect", False),
    (["python3", "script.py"], "python", True),
    (["python3", "-c", "print(1)"], "python", False),
    (["python3", "-m", "http.server"], "python", False),
    (["python3", "missing.py"], "python", False),
    (["python3", "/usr/lib/python3/x.py"], "python", False),
    (["git", "status"], "git", True),
    (["git", "push"], "git", False),
    (["git", "-C", "sub", "push"], "git", False),
    (["git", "-c", "core.pager=sh", "log"], "git", False),
    (["git", "config", "--global", "user.name", "x"], "git", False),
    (["git", "log", "--upload-pack=/x"], "git", False),
    (["tar", "-cf", "a.tar", "--to-command=sh", "f"], "files", False),
    (["tar", "-I", "sh", "-cf", "a.tar", "f"], "files", False),
    (["zip", "-TT", "sh", "a.zip", "f"], "files", False),
    # Day 1 (ACT-03): an abbreviation of a refused long option, or a value glued to a refused short one
    (["tar", "-cf", "t.tar", "--checkpoint=1", "--checkpoint-act=exec=id", "f"], "files", False),
    (["tar", "-xf", "t.tar", "--to-com=cat"], "files", False),
    (["tar", "-cf", "t.tar", "--use-comp=sh", "f"], "files", False),
    (["tar", "-cf", "t.tar", "-Ish", "f"], "files", False),
    (["tar", "-cvIsh", "-f", "t.tar", "f"], "files", False),
    (["tar", "cIf", "sh", "t.tar", "f"], "files", False),                    # old-style letters
    (["zip", "-TTsh", "a.zip", "f"], "files", False),
    (["zip", "--unzip-c=sh", "a.zip", "f"], "files", False),
    (["tar", "-cf", "t.tar", "--checkpoint=1", "f"], "files", True),          # an option of its own, not an abbreviation
    (["tar", "-czf", "t.tar.gz", "sub"], "files", True),
    # Day 1 (ACT-04): a path in a cluster of short options
    (["sort", "-zo/etc/out", "f"], "text", False),
    (["sort", "-zo../out", "f"], "text", False),
    (["sort", "-zo", "out", "f"], "text", True),
    (["make"], "build", True),
    ([], "inspect", False),
    (["ls", 3], "inspect", False),
    (["ls", "a\x00b"], "inspect", False),
])
def test_command_family_argv_adversarial(tmp_path, words, family, expected):
    cwd = tmp_path / "work"
    cwd.mkdir()
    (cwd / "sub").mkdir()
    (cwd / "script.py").write_text("print(1)\n")
    (tmp_path / "out").mkdir()
    os.symlink(tmp_path / "out", cwd / "link")
    assert authority.command_matches(words, family, str(cwd.resolve())) is expected


def test_scope_kinds_admit_only_their_operations(db, work):
    _files(db, work)
    grant(db, environment="web", scope_value="example.org", risk_max="persistent")
    the_task = task(ceiling="persistent")
    assert decide(db, Op(kind="run", how="run", targets=(argv("ls"),)), Env(), the_task=the_task).reason == \
        "out_of_scope"                                                      # a folder never runs a command
    assert decide(db, Op(kind="http_post", level="api", how="call", targets=(url("https://example.org/"),)),
                  WEB, the_task=the_task).reason == "out_of_scope"           # a web grant never makes an HTTP call
    assert decide(db, Op(kind="read_file", how="write", targets=(url("https://example.org/"),)), Env(),
                  the_task=the_task).reason == "out_of_scope"               # a url target for a folder
    assert decide(db, Op(kind="read_file", level="structure", how="read", targets=(path(work / "a"),)), Env(),
                  the_task=the_task).reason == "out_of_scope"               # the kind is not of that level


def test_the_amendment_tables_are_the_ones_authority_reads():
    assert set(vocab.VERB_HOWS) == set(vocab.VERBS) == set(vocab.VERB_RISK_CEILING)
    assert all(set(hows) <= set(vocab.HOW) for hows in vocab.VERB_HOWS.values())
    assert [v for v, hows in vocab.VERB_HOWS.items() if "remove" in hows] == ["organize"]
    assert set(authority.HOW_KINDS) == set(vocab.HOW)
    assert set().union(*authority.HOW_KINDS.values()) <= set(vocab.OP_KINDS)
    assert vocab.KEYS[-4:] == authority.MODIFIERS and len(set(vocab.KEYS)) == len(vocab.KEYS) == 30
    assert vocab.VALUE_SOURCES == ("none", "param", "secret", "entity", "key", "text", "derived")   # N18 appends
    assert all(authority.key_chord(k) for k in ("Enter", "F12", "Control+Shift+Tab", "Meta+F4"))
    assert not any(authority.key_chord(k) for k in ("enter", "Tab+Enter", "Control+Alt+Shift+Tab", "Control+Control",
                                                    "", None, "Return"))


def test_the_protocols_name_exactly_the_attributes_relied_on():
    assert set(authority.OperationLike.__annotations__) == {"kind", "level", "verb", "how", "intention", "targets",
                                                            "args", "value_source", "value_ref", "needs_network"}
    assert set(authority.EnvironmentLike.__annotations__) == {"kind", "device", "detail"}
    assert isinstance(Op(), authority.OperationLike) and isinstance(Env(), authority.EnvironmentLike)


def test_a_decision_is_json_safe(db, work):
    _files(db, work)
    decision = decide(db, _write(work), Env())
    assert json.loads(json.dumps(decision.__dict__))["allowed"] is True


# ---- the owner-only writer (section 6.4, A7, D2) ---------------------------------------------------------------------

def test_every_grant_form_carries_its_secrets(db, work):
    forms = [{"environment": "files", "scope_value": str(work)},
             {"environment": "web", "scope_value": "example.org"},
             {"environment": "terminal", "scope_value": "git", "cwd": str(work)},
             {"environment": "service", "scope_value": "fs", "command": ["python3", "-m", "srv"]},
             {"environment": "service", "scope_kind": "http_host", "scope_value": "api.example.org"},
             {"environment": "desktop", "scope_value": "Calc"},
             {"environment": "mobile", "scope_value": "org.example.app"}]
    for spec in forms:
        g = grant(db, risk_max="observe", secrets=["PW", "API", "PW"], **spec)
        assert next(x for x in authority.load(db) if x.id == g).secrets == ("API", "PW")
    assert _grant_row(detail=None).secrets == () and _grant_row(detail={"secrets": "PW"}).secrets == ()
    for bad in (["a-b"], ["x" * 65], "PW", ["P"] * 33):
        with pytest.raises(ValidationError):
            grant(db, environment="files", scope_value=str(work), risk_max="observe", secrets=bad)


def test_the_writer_refuses_what_its_scope_kind_does_not_carry(db, work):
    for spec in ({"environment": "files", "scope_value": str(work), "network": True},
                 {"environment": "web", "scope_value": "example.org", "live_session": True},
                 {"environment": "files", "scope_value": str(work), "cwd": str(work)},
                 {"environment": "files", "scope_value": str(work), "loopback": True},
                 {"environment": "terminal", "scope_value": "shell", "cwd": str(work)},
                 {"environment": "terminal", "scope_value": "git"},
                 {"environment": "web", "scope_kind": "path_prefix", "scope_value": str(work)},
                 {"environment": "files", "scope_value": str(work), "origins": ["mcp"]},
                 {"environment": "files", "scope_value": str(work), "origins": []},
                 {"environment": "files", "scope_value": str(work), "budget": {"tasks_per_day": 1001}},
                 {"environment": "files", "scope_value": str(work), "budget": {"spend": 1}},
                 {"environment": "files", "scope_value": str(work), "expires_at": T0},
                 {"environment": "files", "scope_value": str(work), "device": DEVICE},
                 {"environment": "service", "scope_value": "fs", "tool_risks": {"x": "lethal"}},
                 {"environment": "service", "scope_value": "fs", "command": ["x" * 1000] * 5},
                 {"environment": "desktop", "scope_value": "C" * 81},
                 {"environment": "files", "scope_value": str(work), "note": "x" * 201},
                 {"environment": "files", "scope_value": str(work), "colour": "red"}):
        with pytest.raises(ValidationError):
            grant(db, risk_max="observe", **spec)
    with pytest.raises(ValidationError):
        grants.grant(db, {"environment": "files", "scope_value": str(work), "risk_max": "observe"}, T0, by="model")
    assert authority.load(db, revoked=True) == []


def test_revoking_drops_the_grants_browser_profile(db, work):
    first = grant(db, environment="web", scope_value="example.org", risk_max="observe")
    second = grant(db, environment="files", scope_value=str(work), risk_max="observe")
    dropped = []
    before = store.state_version(db)
    grants.revoke(db, first, T0 + 1, by="owner_cli", drop_profile=lambda root, g: dropped.append((root, g)))
    assert store.state_version(db) == before + 1
    assert dropped == [(record.secrets_path(db).parent, first)]
    with pytest.raises(Conflict, match="revoked already"):
        grants.revoke(db, first, T0 + 2, by="owner_cli", drop_profile=lambda root, g: dropped.append(g))
    assert grants.revoke_all(db, T0 + 3, by="kill_switch", drop_profile=lambda root, g: dropped.append(g)) == 1
    assert dropped[1:] == [second]
    assert grants.revoke_all(db, T0 + 4, by="owner_cli", drop_profile=lambda root, g: dropped.append(g)) == 0
    with pytest.raises(ValidationError):
        grants.revoke_all(db, T0, by="regulation")
    grants.revoke(db, grant(db, environment="web", scope_value="example.org", risk_max="observe"), T0 + 5,
                  by="owner_cli")                                           # the default: no profile module yet


def test_a_secret_is_stored_privately_and_never_shown(db, tmp_path):
    where = grants.set_secret(db, "PW", "hunter2-value")
    assert where == record.secrets_path(db) and where.parent.name == "i.nervous"
    assert oct(where.stat().st_mode & 0o777) == "0o600" and oct(where.parent.stat().st_mode & 0o777) == "0o700"
    grants.set_secret(db, "API", "k")
    grants.set_secret(db, "PW", "changed")
    assert json.loads(where.read_text()) == {"API": "k", "PW": "changed"}
    assert record.secret_names(db) == {"API", "PW"}
    assert not list(where.parent.glob(".secrets.*"))                        # the temporary file is gone
    for name, value in (("a-b", "v"), ("PW", ""), ("PW", "a\x00b"), ("PW", "x" * 65537)):
        with pytest.raises(ValidationError) as refused:
            grants.set_secret(db, name, value)
        assert "hunter2" not in str(refused.value) and (value == "" or value not in str(refused.value))
    os.chmod(where, 0o644)
    assert record.secret_names(db) == frozenset()                           # readable by others: trusted by nobody
    with pytest.raises(ValidationError) as refused:
        grants.set_secret(db, "PW", "new")
    assert "changed" not in str(refused.value)
    os.chmod(where, 0o600)
    where.rename(tmp_path / "elsewhere.json")
    os.symlink(tmp_path / "elsewhere.json", where)
    assert record.secret_names(db) == frozenset()
    with pytest.raises(ValidationError):
        grants.set_secret(db, "PW", "new")


def test_the_secret_command_reads_standard_input_only(tmp_path, capsys, monkeypatch):
    _, where = individual(tmp_path, "s.sqlite")
    monkeypatch.setattr("sys.stdin", io.StringIO("top-secret-value\n"))
    assert cli.main(["nervous", "secret", "set", "TOKEN", "--db", str(where)]) == 0
    said = capsys.readouterr()
    assert "top-secret-value" not in said.out + said.err and "Stored TOKEN" in said.out
    assert json.loads((tmp_path / "s.nervous" / "secrets.json").read_text()) == {"TOKEN": "top-secret-value"}
    with closing(sqlite3.connect(where)) as raw:
        assert "top-secret-value" not in "\n".join(raw.iterdump())
    with pytest.raises(SystemExit):                                         # a value on the command line: refused
        cli.main(["nervous", "secret", "set", "TOKEN", "top-secret-value", "--db", str(where)])


def test_a_command_that_runs_another_program_is_never_classed_observe():
    """Day 1 (ACT-02): `sort --compress-program=sh` (or an abbreviation) runs any program; classed as find -exec is."""
    for words in (["sort", "-S", "1K", "--compress-program=sh", "big.txt"], ["sort", "--compress-prog", "sh", "b"],
                  ["sort", "--compress=sh", "b"]):
        assert authority._run_risk(words) == "irreversible"
    assert authority._run_risk(["sort", "big.txt"]) == "observe"
    assert authority._run_risk(["sort", "--check", "big.txt"]) == "observe"
