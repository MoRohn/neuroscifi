"""The security review's attacks on the unreleased nervous code (lane S1), each as a test: a model-chosen value that
presses Enter, a chord ending in Enter, a mail client's Send button, a server echoing a secret, a glob that backtracks,
nouns read as verbs, a server started before any decision, page-declared control facts, a secret smuggled in as a
parameter, and the low findings (L1-L7, X1, X2)."""
import itertools

import pytest

from neuroscifi import cli
from neuroscifi.instance.errors import ValidationError
from neuroscifi.nervous import authority, grants, intake, intent, record, vocab
from neuroscifi.nervous import cli as nervous_cli
from neuroscifi.nervous.levels import valid_key

from nervous_testkit import T0, Env, Op, decide, grant, individual, task, url


@pytest.fixture
def db(tmp_path):
    db, _ = individual(tmp_path)
    yield db
    db.close()


def _grant_row(**kw):
    values = {"id": "ng_" + "0" * 32, "device": "home", "environment": "web", "scope_kind": "domain",
              "scope_value": "example.org", "risk_max": "irreversible", "origins": ("cli",), "network": False,
              "live_session": False, "budget": {}, "detail": {}, "created_at": T0, "created_by": "owner_cli"}
    values.update(kw)
    return authority.Grant(**values)


WEB = Env(kind="web")
DESKTOP = Env(kind="desktop")


# ---- H1: a typed parameter holding a line break presses Enter ------------------------------------------------------

@pytest.mark.parametrize("brk", ["\n", "\r", "\x0b", "\x0c"])
def test_a_typed_parameter_with_a_line_break_submits(brk):
    op = Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source="param", value_ref="msg",
            args={"value": f"hello{brk}there"}, targets=(url("https://example.org/f"),))
    assert authority.classify(op, WEB) == "outward"
    plain = Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source="param",
               value_ref="msg", args={"value": "hello there"}, targets=(url("https://example.org/f"),))
    assert authority.classify(plain, WEB) == "reversible"


def test_every_typed_string_is_read_for_a_line_break():
    for args, source, ref in (({"text": "a\nb"}, "none", None), ({}, "text", "a\rb"),
                              ({"nested": ["x", {"y": "a\nb"}]}, "none", None)):
        op = Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source=source, value_ref=ref,
                args=args)
        assert authority.classify(op, WEB) == "outward", args


@pytest.mark.parametrize("value", ["hello\nthere", "hello\tthere", "a\x00b", "a\x1bb", "a\x7fb", "a\rb"])
def test_check_plan_refuses_a_parameter_with_a_control_character(value):
    plan = {"intentions": [{"verb": "edit", "object": "message", "parameters": {"msg": value}}], "goal": []}
    assert intent.check_plan(plan, "Edit the message to say hello there") == "c"
    fine = {"intentions": [{"verb": "edit", "object": "message", "parameters": {"msg": "hello there"}}], "goal": []}
    assert intent.check_plan(fine, "Edit the message to say hello there") is None


# ---- H2: every chord ending in Enter submits -----------------------------------------------------------------------

ENTERS = ("Enter", "Return", "KP_Enter")


def _chords():
    """Every chord `key_chord` accepts, built from the closed KEYS list (at most three parts)."""
    for n in (1, 2, 3):
        for parts in itertools.permutations(vocab.KEYS, n):
            chord = "+".join(parts)
            if authority.key_chord(chord):
                yield chord


def test_every_buildable_chord_ending_in_enter_submits():
    chords = [c for c in _chords() if c.split("+")[-1] in ENTERS]
    assert "Control+Enter" in chords and "Meta+Enter" in chords and "Control+Shift+Enter" in chords
    for chord in chords:
        for op in (Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key",
                      value_ref=chord),
                   Op(kind="key_press", level="input", verb="edit", how="press_key", value_source="key",
                      value_ref=chord, args={"key": chord})):
            assert authority.classify(op, WEB) == "outward", chord
    tab = Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key", value_ref="Shift+Tab")
    assert authority.classify(tab, WEB) == "persistent"


def test_the_providers_know_no_enter_alias_authority_does_not():
    """The key names the providers accept are exactly the chords authority reads (no `NumpadEnter`, no `\\n`)."""
    for alias in ("NumpadEnter", "KP_Enter", "Return", "\n", "\r", "Control+NumpadEnter", "Control+\n"):
        assert not valid_key(alias) and not authority.key_chord(alias)
    for chord in _chords():
        assert valid_key(chord)
    from neuroscifi.nervous.levels import input_wlr
    assert input_wlr.KEYSYMS["Enter"] == "Return"
    with pytest.raises(ValueError):
        input_wlr.key_argv("NumpadEnter")


@pytest.mark.parametrize("key", ["Control+Enter", "Meta+Enter", "Shift+Enter", "Alt+Enter", "KP_Enter", "Return"])
def test_a_chord_ending_in_enter_in_args_alone_submits(key):
    op = Op(kind="key_press", level="input", verb="edit", how="press_key", args={"key": key})
    assert authority.classify(op, WEB) == "outward"


def test_the_web_session_presses_only_chords_of_keys():
    from neuroscifi.nervous.levels import structure_web

    class Page:
        pressed = []

        class keyboard:
            @staticmethod
            def press(value):
                Page.pressed.append(value)

    session = object.__new__(structure_web.Session)
    session.page = Page
    session.reset = lambda: None
    session.settle = lambda ms: None
    session.dispose = lambda snap: None
    session.facts = lambda: {}
    op = Op(kind="press", level="structure", verb="edit", how="press_key", value_source="key", value_ref="x")
    op.target = None
    with pytest.raises(structure_web._Failed):
        session.act(op, "NumpadEnter", (), 1000)
    assert Page.pressed == []
    session.act(op, "Control+Enter", (), 1000)
    assert Page.pressed == ["Control+Enter"]


# ---- H3: a desktop activation sends unless the owner said the application sends nothing ---------------------------

MAIL = {"environment": "desktop", "scope_value": "Thunderbird", "risk_max": "outward", "live_session": True}
SEND = Op(kind="do_action", level="structure", verb="edit", how="activate",
          targets=({"kind": "application", "value": "Thunderbird"},), args={"control": {"role": "button"}})


@pytest.mark.parametrize("kind, level", [("do_action", "structure"), ("pointer_click", "input"),
                                         ("touch_tap", "input"), ("click", "structure")])
def test_a_desktop_activation_is_outward_unless_the_grant_is_local_only(kind, level):
    op = Op(kind=kind, level=level, verb="edit", how="activate",
            targets=({"kind": "application", "value": "Thunderbird"},),
            args={"control": {"role": "button", "in_form": False}})
    plain = _grant_row(environment="desktop", scope_kind="application", scope_value="Thunderbird")
    local = _grant_row(environment="desktop", scope_kind="application", scope_value="Thunderbird",
                       detail={"local_only": 1})
    assert authority.classify(op, DESKTOP) == "outward"
    assert authority.classify(op, DESKTOP, plain) == "outward"
    assert authority.classify(op, DESKTOP, local) == "persistent"
    setting = Op(kind="set_text", level="structure", verb="edit", how="enter_text",
                 targets=({"kind": "application", "value": "Thunderbird"},))
    assert authority.classify(setting, DESKTOP, plain) == "reversible"          # set_text is never raised


def test_a_submitting_key_on_the_desktop_follows_the_same_rule():
    local = _grant_row(environment="desktop", scope_kind="application", scope_value="Thunderbird",
                       detail={"local_only": 1})
    for op in (Op(kind="key_press", level="input", verb="edit", how="press_key", value_source="key",
                  value_ref="Control+Enter"),
               Op(kind="type_text", level="input", verb="edit", how="enter_text", value_source="text",
                  value_ref="hi\n")):
        assert authority.classify(op, DESKTOP) == "outward"
        assert authority.classify(op, DESKTOP, local) == "persistent"


def test_a_mail_clients_send_button_needs_an_outward_ceiling_and_budget(db):
    grant(db, **MAIL)
    assert decide(db, SEND, DESKTOP, the_task=task(ceiling="persistent")).reason == "risk_above_objective"
    refused = decide(db, SEND, DESKTOP, the_task=task(ceiling="outward"))
    assert (refused.reason, refused.risk) == ("budget_day", "outward")              # outward budget 0 by default
    grant(db, **dict(MAIL, budget={"outward_per_day": 1}))
    assert decide(db, SEND, DESKTOP, the_task=task(ceiling="outward")).allowed
    grant(db, **dict(MAIL, scope_value="Calc", local_only=True, risk_max="persistent"))
    calc = Op(kind="do_action", level="structure", verb="edit", how="activate",
              targets=({"kind": "application", "value": "Calc"},))
    allowed = decide(db, calc, DESKTOP, the_task=task(ceiling="persistent"))
    assert allowed.allowed and allowed.risk == "persistent"


def test_local_only_is_for_application_grants_only(db, tmp_path):
    for spec in ({"environment": "web", "scope_value": "example.org", "risk_max": "outward", "local_only": True},
                 {"environment": "files", "scope_value": str(tmp_path), "risk_max": "persistent",
                  "local_only": True}):
        with pytest.raises(ValidationError, match="local-only"):
            grant(db, **spec)
    gid = grant(db, environment="desktop", scope_value="Calc", risk_max="persistent", local_only=True)
    held = next(g for g in authority.load(db) if g.id == gid)
    assert held.detail["local_only"] == 1 and authority.local_only(held)
    assert "sends nothing anywhere" in nervous_cli.line(held)
    plain = grant(db, environment="desktop", scope_value="Mail", risk_max="persistent")
    assert "local_only" not in next(g for g in authority.load(db) if g.id == plain).detail


def test_nsf_nervous_grant_desktop_local_only(tmp_path, capsys):
    db, path = individual(tmp_path, "cli.sqlite")
    db.close()
    assert cli.main(["nervous", "grant", "desktop", "Calc", "--up-to", "persistent", "--local-only",
                     "--db", str(path)]) == 0
    assert "sends nothing anywhere" in capsys.readouterr().out
    assert cli.main(["nervous", "grants", "--db", str(path)]) == 0
    assert "your word that it sends nothing anywhere" in capsys.readouterr().out
    with pytest.raises(SystemExit):           # the flag exists on the desktop form only
        cli.main(["nervous", "grant", "web", "example.org", "--up-to", "outward", "--local-only", "--db", str(path)])


def test_an_application_without_local_only_is_a_remote_place(db):
    mail = grants.grant(db, MAIL, T0, by="owner_cli")
    grants.grant(db, dict(MAIL, scope_value="Calc", local_only=True), T0, by="owner_cli")
    assert intake.ceiling(db, "Add a contact in Thunderbird", T0 + 5) == ("outward", "cue_and_granted_place")
    assert intake.ceiling(db, "Add a row in Calc", T0 + 5) == ("persistent", "cue")
    assert intake.remote(next(g for g in authority.load(db) if g.id == mail))


# ---- M5: control facts are the page's words; every activation on a remote page is outward ----------------------

REMOTE = _grant_row()


@pytest.mark.parametrize("control", [
    {"role": "link", "href": "https://example.org/b", "in_form": False, "leaves_host": False},   # same-host link
    {"role": "button", "in_form": False},                                                         # a JS button
    {"role": "tab", "in_form": False, "name": "Delete account"},                                  # role=tab
    {"role": "summary", "in_form": False}, {"role": "button", "aria_expanded": False, "in_form": False},
])
def test_every_activation_on_a_remote_page_is_outward(control):
    for kind, level in (("click", "structure"), ("pointer_click", "input")):
        op = Op(kind=kind, level=level, verb="navigate", how="activate", args={"control": control},
                targets=(url("https://example.org/a"),))
        assert authority.classify(op, WEB, REMOTE) == "outward"


def test_a_loopback_page_keeps_the_a9_rule():
    loop = _grant_row(scope_value="127.0.0.1:8080", detail={"loopback": 1})
    at = (url("http://127.0.0.1:8080/x"),)
    for control, risk in (({"role": "tab", "in_form": False}, "reversible"),
                          ({"role": "link", "href": "http://127.0.0.1:8080/b", "in_form": False}, "reversible"),
                          ({"role": "button", "in_form": False}, "persistent"),
                          ({"role": "button", "type": "submit", "in_form": True}, "persistent")):
        op = Op(kind="click", level="structure", verb="navigate", how="activate", args={"control": control},
                targets=at)
        assert authority.classify(op, WEB, loop) == risk, control


# ---- M6: a secret smuggled in as a plan parameter ------------------------------------------------------------------

def test_a_secret_parameter_needs_the_objective_to_name_it():
    def plan(value):
        return {"intentions": [{"verb": "edit", "object": "Name field", "parameters": {"value": value}}]}
    objective = "Fill the Name field on example.org"
    assert intent.check_plan(plan("secret:BANK_PIN"), objective) == "c"
    assert intent.check_plan(plan("secret:BANK_PIN"), objective + " with my BANK_PIN") is None
    assert intent.check_plan(plan("secret:BANK_PIN"), objective + " with my BANK_PIN2") == "c"     # whole word
    assert intent.check_plan(plan("secret:BANK_PIN"), objective + " with my bank_pin") == "c"      # its exact name


def test_decide_counts_a_secret_among_the_bound_parameters(db, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    grant(db, environment="files", scope_value=str(work), risk_max="persistent", secrets=["PW"])
    op = Op(kind="write_file", verb="edit", how="write", targets=({"kind": "path", "value": str(work / "a")},),
            value_source="param", value_ref="body")
    files = Env(kind="files")
    for bound, reason in (({"body": "secret:NONE_SUCH"}, "secret_unknown"), ({"body": "secret:OTHER"},
                                                                             "secret_not_granted")):
        the_task = task(params={0: bound})
        assert decide(db, op, files, the_task=the_task, secret_names=("PW", "OTHER")).reason == reason
    assert decide(db, op, files, the_task=task(params={0: {"body": "secret:PW"}}), secret_names=("PW",)).allowed
    assert decide(db, op, files, the_task=task(params={0: ("body",)}), secret_names=()).allowed   # names only


# ---- X1: an MCP call with arguments under a grant without network ---------------------------------------------------

SERVICE = Env(kind="service")


def _call(verb="edit", tool="add_note"):
    return Op(kind="mcp_call", level="api", verb=verb, how="call", targets=({"kind": "server", "value": "notes"},),
              args={"server": "notes", "tool": tool, "arguments": {"text": "hi"}}, value_source="text",
              value_ref='{"text": "hi"}')


def test_an_mcp_call_risk_is_the_owner_s_word_else_irreversible():
    # owner decision D-P5 (2026-12-14, option A): the network bit no longer lowers an undescribed tool
    offline = _grant_row(environment="service", scope_kind="mcp_server", scope_value="notes")
    online = _grant_row(environment="service", scope_kind="mcp_server", scope_value="notes", network=True)
    stated = _grant_row(environment="service", scope_kind="mcp_server", scope_value="notes", network=True,
                        detail={"tool_risks": {"add_note": "observe"}})
    assert authority.classify(_call(), SERVICE) == "irreversible"                # no grant: nothing lowers it
    assert authority.classify(_call(), SERVICE, offline) == "irreversible"
    assert authority.classify(_call(), SERVICE, online) == "irreversible"
    assert authority.classify(_call(verb="communicate"), SERVICE, offline) == "irreversible"
    assert authority.classify(_call(), SERVICE, stated) == "reversible"          # the owner's word, then edit's floor
    annotated = _call()
    annotated.args["annotations"] = {"readOnlyHint": True}
    assert authority.classify(annotated, SERVICE, online) == "irreversible"      # the server's word never lowers
    for bad in ("lethal", "", "OBSERVE", None, 3, ["observe"], {"observe": 1}):  # no risk class: not stated
        row = _grant_row(environment="service", scope_kind="mcp_server", scope_value="notes",
                         detail={"tool_risks": {"add_note": bad}})
        assert authority.classify(_call(verb="discover"), SERVICE, row) == "irreversible", bad
    for word in vocab.RISK_CLASSES:                                              # every stated rank is kept
        row = _grant_row(environment="service", scope_kind="mcp_server", scope_value="notes",
                         detail={"tool_risks": {"add_note": word}})
        assert authority.classify(_call(verb="discover"), SERVICE, row) == word


@pytest.mark.parametrize("verb", ["create", "edit", "organize", "transform"])
def test_a_change_verb_may_call_a_tool_with_arguments(db, verb):
    grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="persistent",
          command=["notes-server"], tool_risks={"add_note": "persistent"})
    allowed = decide(db, _call(verb), SERVICE, the_task=task(ceiling="persistent", intentions={0: verb}))
    assert allowed.allowed and allowed.risk == "persistent"
    grant(db, environment="service", scope_kind="mcp_server", scope_value="mail", risk_max="outward", network=True,
          command=["mail-server"], tool_risks={"add_note": "outward"})
    mail = _call(verb)
    mail.targets = ({"kind": "server", "value": "mail"},)
    mail.needs_network = True
    refused = decide(db, mail, SERVICE, the_task=task(ceiling="persistent", intentions={0: verb}))
    assert (refused.reason, refused.risk) == ("risk_above_objective", "irreversible")   # blind: not stated


@pytest.mark.parametrize("verb, ceiling", [("edit", "persistent"), ("edit", "outward"), ("verify", "observe"),
                                           ("create", "persistent"), ("organize", "persistent")])
def test_an_undescribed_tool_is_refused_under_every_ceiling_below_irreversible(db, verb, ceiling):
    # D-P5: the grant names other tools but not this one (nor does it state any risk for it); its network bit is set
    grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="irreversible",
          network=True, command=["notes-server"], tool_risks={"list_notes": "observe"})
    for tool in ("delete_contact", "add_note", "get_note", "list_notes_fast"):      # whatever its name says
        refused = decide(db, _call(verb, tool), SERVICE, the_task=task(ceiling=ceiling, intentions={0: verb}))
        want = "risk_above_verb" if verb == "verify" else "risk_above_objective"
        assert (refused.allowed, refused.reason, refused.risk) == (False, want, "irreversible"), tool


def test_a_delete_tool_stated_irreversible_is_allowed_only_where_an_irreversible_operation_is(db):
    grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="persistent",
          command=["notes-server"], tool_risks={"delete_note": "irreversible"})
    under_edit = decide(db, _call("edit", "delete_note"), SERVICE,
                        the_task=task(ceiling="persistent", intentions={0: "edit"}))
    assert (under_edit.allowed, under_edit.reason) == (False, "risk_above_objective")
    asked = task(ceiling="irreversible", intentions={0: "organize"})           # "delete ... for good"
    assert decide(db, _call("organize", "delete_note"), SERVICE, the_task=asked).reason == "risk_above_grant"
    grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="irreversible",
          command=["notes-server"], tool_risks={"delete_note": "irreversible"})
    allowed = decide(db, _call("organize", "delete_note"), SERVICE, the_task=asked)
    assert allowed.allowed and allowed.risk == "irreversible"
    assert decide(db, _call("edit", "delete_note"), SERVICE,
                  the_task=task(ceiling="outward", intentions={0: "edit"})).reason == "risk_above_objective"


def test_an_undescribed_tool_on_a_networked_server_counts_against_the_outward_budget(db):
    # D-P5 made such a tool `irreversible` (it was `outward`); it is still charged to and bounded by outward_per_day
    gid = grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="irreversible",
                network=True, command=["notes-server"], budget={"outward_per_day": 2})
    day = record.day_of(T0 + 5)
    for done in range(2):
        allowed = decide(db, _call("organize", "delete_note"), SERVICE,
                         the_task=task(ceiling="irreversible", intentions={0: "organize"}, usage={"operations": done}))
        assert (allowed.allowed, allowed.risk) == (True, "irreversible")
        assert record.usage(db, gid, day)["outward"] == done + 1
    third = decide(db, _call("organize", "delete_note"), SERVICE,
                   the_task=task(ceiling="irreversible", intentions={0: "organize"}, usage={"operations": 2}))
    assert (third.allowed, third.reason) == (False, "budget_day")
    assert record.usage(db, gid, day) == {"tasks": 1, "operations": 2, "outward": 2}
    # a tool the owner states below `outward` is not charged to the outward budget
    lower = grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="persistent",
                  network=True, command=["notes-server"], tool_risks={"add_note": "persistent"})
    stated = decide(db, _call("edit", "add_note"), SERVICE, the_task=task(ceiling="persistent"))
    assert (stated.allowed, stated.grant_id) == (True, lower)
    assert record.usage(db, lower, day)["outward"] == 0


@pytest.mark.parametrize("name", [["add_note"], {"add_note": 1}, 3, None])
def test_a_tool_name_that_is_no_string_reads_as_not_stated_and_never_raises(db, name):
    row = _grant_row(environment="service", scope_kind="mcp_server", scope_value="notes",
                     detail={"tool_risks": {"add_note": "observe"}})
    assert authority.classify(_call(tool=name), SERVICE, row) == "irreversible"
    grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="persistent",
          command=["notes-server"], tool_risks={"add_note": "observe"})
    refused = decide(db, _call(tool=name), SERVICE, the_task=task(ceiling="persistent"))
    assert refused.allowed is False


def test_unstated_is_true_only_when_no_grant_classified_states_the_tool(db):
    grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="irreversible",
          command=["notes-server"])
    alone = decide(db, _call("edit", "delete_note"), SERVICE, the_task=task(ceiling="persistent"))
    assert (alone.reason, alone.unstated) == ("risk_above_objective", True)
    # a second grant on the same server states the tool: the refusal is the same, but the risk was stated
    grant(db, environment="service", scope_kind="mcp_server", scope_value="notes", risk_max="irreversible",
          command=["notes-server"], tool_risks={"delete_note": "irreversible"})
    both = decide(db, _call("edit", "delete_note"), SERVICE, the_task=task(ceiling="persistent"))
    assert (both.allowed, both.reason, both.risk, both.unstated) == \
        (False, "risk_above_objective", "irreversible", False)
    verify = decide(db, _call("verify", "delete_note"), SERVICE, the_task=task(intentions={0: "verify"}))
    assert (verify.reason, verify.unstated) == ("risk_above_verb", False)
    assert decide(db, _call("edit", "add_note"), SERVICE, the_task=task(ceiling="persistent")).unstated is True


# ---- X2: a terminal's first look ------------------------------------------------------------------------------------

def test_a_command_family_grant_may_look_inside_its_own_folder(db, tmp_path):
    work = tmp_path / "work"
    (work / "sub").mkdir(parents=True)
    (tmp_path / "outside").mkdir()
    grant(db, environment="terminal", scope_value="inspect", cwd=str(work), risk_max="observe")
    terminal = Env(kind="terminal")
    the_task = task(ceiling="observe", intentions={0: "discover"})
    for kind, where in (("list_dir", work), ("list_dir", work / "sub"), ("read_file", work / "notes.txt")):
        op = Op(kind=kind, level="cli", verb="discover", how="read", targets=({"kind": "path", "value": str(where)},))
        decision = decide(db, op, terminal, the_task=the_task)
        assert decision.allowed and decision.risk == "observe", (kind, where)
    for kind, where in (("list_dir", tmp_path / "outside"), ("list_dir", tmp_path), ("write_file", work / "x")):
        op = Op(kind=kind, level="cli", verb="discover", how="read", targets=({"kind": "path", "value": str(where)},))
        assert decide(db, op, terminal, the_task=the_task).reason == "out_of_scope", (kind, where)


# ---- L7: a removal goes to the trash unless the grant itself says otherwise -----------------------------------------

def _remove(where, permanent=None):
    args = {"path": "a.txt"} if permanent is None else {"path": "a.txt", "permanent": permanent}
    return Op(kind="remove_path", level="cli", verb="organize", how="remove",
              targets=({"kind": "path", "value": str(where / "a.txt")},), args=args)


def test_the_environment_cannot_ask_for_a_permanent_removal(db, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    spoofed = Env(kind="files", detail={"trash": 0})
    assert authority.classify(_remove(work), spoofed) == "persistent"            # env.detail is not read
    grant(db, environment="files", scope_value=str(work), risk_max="irreversible")
    the_task = task(ceiling="irreversible", intentions={0: "organize"})
    assert decide(db, _remove(work), spoofed, the_task=the_task).risk == "persistent"
    refused = decide(db, _remove(work, True), spoofed, the_task=the_task)       # the grant does not say so
    assert refused.reason == "out_of_scope"


def test_a_permanent_removal_needs_the_grant_and_an_irreversible_ceiling(db, tmp_path):
    work = tmp_path / "work"
    work.mkdir()
    grant(db, environment="files", scope_value=str(work), risk_max="irreversible", trash=0)
    files = Env(kind="files")
    allowed = decide(db, _remove(work, True), files, the_task=task(ceiling="irreversible", intentions={0: "organize"}))
    assert allowed.allowed and allowed.risk == "irreversible"
    refused = decide(db, _remove(work, True), files, the_task=task(ceiling="persistent", intentions={0: "organize"}))
    assert refused.reason == "risk_above_objective"
    with pytest.raises(ValidationError, match="trash"):
        grant(db, environment="web", scope_value="example.org", risk_max="outward", trash=0)


def test_the_cli_level_removes_for_good_only_when_the_operation_and_the_grant_both_say_so(tmp_path):
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation, cli as cli_level
    work = tmp_path / "work"
    work.mkdir()
    provider = cli_level.CliProvider({"clock": lambda: 1_700_000_000.0})

    def remove(name, detail, permanent):
        (work / name).write_text("x")
        env = Environment("files", "files:ng_1", "home", "ng_1", str(work), detail)
        args = {"path": name, "permanent": permanent} if permanent else {"path": name}
        effect = provider.perform(Operation("remove_path", "cli", "organize", "remove", 0, (), args), env,
                                  stop=lambda: False)
        assert effect.result == "performed" and not (work / name).exists()
        return effect.facts["trash"]
    assert remove("a", {"trash": 0}, False)                    # the environment alone: to the trash
    assert remove("b", {}, True)                               # the operation alone: to the trash
    assert remove("c", {"trash": 0}, True) is False            # both: for good
    from neuroscifi.nervous.intent import Intention
    removal = Intention(0, "organize", "the file d", {"path": "d"})
    (work / "d").write_text("x")
    for detail, asked in (({"trash": 0}, True), ({}, None)):
        env = Environment("files", "files:ng_1", "home", "ng_1", str(work), detail)
        grounded = provider.ground(removal, "remove", None, None, provider.perceive(env))
        assert grounded.args.get("permanent") is asked


# ---- L2: a URL a percept entity chose ------------------------------------------------------------------------------

def test_an_entity_chosen_url_is_said_and_read_as_reversible():
    from neuroscifi.nervous import environments, percept as pc
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import api_http
    env = Environment("service", "service:api.example", "home", "ng_6", None, {"host": "api.example"})
    provider = api_http.HttpProvider()
    assert provider.available(env) is None
    b = pc.Builder("service", env.id, env.device)
    b.fact("server", "api.example")
    h = b.entity("result:next", "field", "next", "https://api.example/items?page=2")
    seen = b.build(env_class=environments.class_of(b), at=T0)
    by_entity = provider.ground(intent.Intention(0, "discover", "items"), "read", h, None, seen)
    assert (by_entity.kind, by_entity.value_source, by_entity.value_ref) == ("http_get", "entity", h)
    by_param = provider.ground(intent.Intention(0, "discover", "items", {"url": "https://api.example/items"}),
                               "read", None, None, seen)
    assert (by_param.kind, by_param.value_source) == ("http_get", "none")
    host = _grant_row(environment="service", scope_kind="http_host", scope_value="api.example")
    service = Env(kind="service")
    assert authority.classify(by_entity, service, host) == "reversible"
    assert authority.classify(by_param, service, host) == "observe"


# ---- M2: a glob that backtracks; a server's pattern ----------------------------------------------------------------

def test_url_matches_runs_in_linear_time():
    import time as _time
    from neuroscifi.nervous import verify
    text = "a" * 5000
    started = _time.perf_counter()
    assert not verify.glob_match("*a" * 12 + "b", text)
    assert not verify.glob_match("*a*a*a*a*a*a*a*a*b", text)
    assert verify.glob_match("*a" * 12 + "*", text)
    assert _time.perf_counter() - started < 0.1


@pytest.mark.parametrize("pattern, text, expected", [
    ("", "", True), ("", "a", False), ("*", "", True), ("**", "abc", True), ("a*c", "abc", True),
    ("a*c", "abcd", False), ("a?c", "abc", True), ("a?c", "ac", False), ("?", "\n", True), ("*.org/*", "x.org/", True),
    ("https://example.org/*", "https://example.org/a?b=1", True), ("a.c", "abc", False), ("a[b]c", "a[b]c", True),
    ("a[b]c", "abc", False), ("*a*b*", "xxbxxa", False), ("*a*b*", "xaxb", True), ("a*a*a", "aa", False),
    ("a***b", "ab", True), ("(a+)+$", "(a+)+$", True), ("\\d", "\\d", True), ("\\d", "1", False),
])
def test_glob_semantics_are_unchanged(pattern, text, expected):
    from neuroscifi.nervous import verify
    assert verify.glob_match(pattern, text) is expected


def test_a_servers_pattern_never_runs_here():
    from neuroscifi.nervous.levels import api_mcp
    evil = {"type": "object", "properties": {"a": {"type": "string", "pattern": "^(a+)+$"},
                                             "pattern": {"type": "string"}},
            "items": {"type": "string", "pattern": "(x+x+)+y"}}
    record = api_mcp._tool_record({"name": "t", "inputSchema": evil})
    assert record["usable"]
    assert "pattern" not in record["schema"]["properties"]["a"] and "pattern" in record["schema"]["properties"]
    import time as _time
    started = _time.perf_counter()
    assert api_mcp.McpProvider.check_arguments(record, {"a": "a" * 40 + "!", "pattern": "x"}) is None
    assert _time.perf_counter() - started < 0.1


# ---- M4: availability launches nothing (the web level, as the MCP level: tests/nervous/test_api_mcp.py) ---------

def test_the_web_levels_availability_launches_no_browser(tmp_path, monkeypatch):
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import input_web, structure_web

    def launched(*args, **kwargs):
        raise AssertionError("available() started a browser")
    monkeypatch.setattr(structure_web, "session_for", launched)
    monkeypatch.setattr(structure_web.Session, "__init__", launched)
    env = Environment("web", "web:ng_1", "home", "ng_1", None, {"domain": "127.0.0.1:8080", "loopback": 1})
    for provider in (structure_web.StructureWeb({"root": str(tmp_path)}), input_web.WebInput({"root": str(tmp_path)})):
        reason = provider.available(env)
        assert reason is None or isinstance(reason, str)
        assert not structure_web.live_sessions()


# ---- M1: what a server or a command says leaves the provider redacted ----------------------------------------------

SECRET = "s3cr3t-token-value-4242"
TASK = "11111111-2222-3333-4444-555555555555"


def test_an_http_refusal_that_echoes_a_secret_is_redacted(monkeypatch):
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation, Target, api_http
    env = Environment("service", "service:api.example", "home", "ng_6", None, {"host": "api.example"})
    provider = api_http.HttpProvider({"secrets": {"API_TOKEN": SECRET}})

    def echoing(url, scope):
        raise api_http.Refused(f"the server said: bad key {SECRET} (Authorization: Bearer {SECRET})")
    monkeypatch.setattr(api_http, "check", echoing)
    url = "https://api.example/x"
    op = Operation("http_get", "api", "discover", "read", 0, (Target("url", url),), {"method": "GET", "url": url})
    effect = provider.perform(op, env, stop=lambda: False)
    assert effect.result == "not_performed" and "bad key" in effect.facts["refused"]
    assert SECRET not in effect.facts["refused"]


def test_a_commands_captured_output_is_redacted(tmp_path):
    from neuroscifi.nervous import sidecar
    from neuroscifi.nervous.environments import Environment
    from neuroscifi.nervous.levels import Operation, Target, cli as cli_level, sandbox
    if sandbox.available() is not None:
        pytest.skip(f"no working bwrap sandbox on this machine: {sandbox.available()} (decision D-N12)")
    work, side = tmp_path / "work", tmp_path / "side"
    work.mkdir()
    side.mkdir()
    (work / "big.txt").write_text(("key " + SECRET + "\n") * 3000)          # past the 20 text blocks: a capture
    provider = cli_level.CliProvider({"secrets": {"API_TOKEN": SECRET}, "sidecar_root": str(side), "task_id": TASK})
    env = Environment("terminal", "terminal:ng_2", "home", "ng_2", str(work), {})
    argv = ["cat", "big.txt"]
    effect = provider.perform(Operation("run", "cli", "discover", "run", 0, (Target("argv", tuple(argv)),),
                                        {"argv": argv}), env, stop=lambda: False)
    assert effect.result == "performed" and effect.facts.get("capture")
    body = sidecar.read(side, effect.facts["capture"])["body"]
    assert "[redacted:secret]" in body and SECRET not in body
