"""`nsf setup`, the step `files` (owner decision of 2026-11-29, ADR-083): setup turns on upload from the console and
form learning "record", recorded as setup's (by "owner:setup"), while the built-in default of a bare individual stays
off; a setting the owner changed by hand is kept, the "Made and kept" view turned off keeps upload off, --without
files is remembered, --with files and --full bring it back, --dry-run changes nothing. These run the core install
(nothing is started, no docker); the full install's step list is pinned in tests/test_stack_setup.py."""
import json
import re
import socket

import pytest

pytest.importorskip("cryptography")

from neuroscifi import cli, setup_cli  # noqa: E402
from neuroscifi.instance import store  # noqa: E402
from neuroscifi.pocket import tls  # noqa: E402

LAN = "192.0.2.10"
TRUST = "Hand over only files you trust."
DONE = ("you can hand files to your Neuro agent from the console, and the results you keep are remembered. Hand over "
        "only files you trust. To stop this: nsf config --console-artifact-upload off")
UPLOAD_ON = ("you can hand files to your Neuro agent from the console. Hand over only files you trust. To stop this: nsf "
             "config --console-artifact-upload off")
LEFT_OFF = ("handing files to your Neuro agent from the console is left off, and remembering which results you keep is "
            "left off")


def closed_url():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    return f"http://127.0.0.1:{port}/v1"


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("NSF_SEARCH_KEY_DIR", str(tmp_path / "search"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    monkeypatch.setenv("NSF_INFERENCE_KEY_FILE", str(tmp_path / "no-inference-key"))
    monkeypatch.delenv("NSF_DB", raising=False)
    monkeypatch.setattr(tls, "DEFAULT_CA_DIR", tmp_path / "ca")
    monkeypatch.setattr(tls, "lan_addresses", lambda: [LAN])
    monkeypatch.setattr(socket, "gethostname", lambda: "spark")
    return tmp_path


def setup(capsys, home, *extra, json_out=True):
    profile = [] if {"--full", "--with"} & set(extra) or "--plain" in extra else ["--core"]
    extra = tuple(e for e in extra if e != "--plain")
    argv = ["setup", *profile, "--db", str(home / "ind.sqlite"), "--model-url", closed_url(), *extra]
    code = cli.main(argv + (["--json"] if json_out else []))
    out = capsys.readouterr()
    return code, (json.loads(out.out) if json_out else out.out), out.err


def by_hand(capsys, home, *flags):
    """`nsf config` as the owner runs it."""
    assert cli.main(["config", "--db", str(home / "ind.sqlite"), *flags]) == 0
    capsys.readouterr()


def step(report, name):
    return next(s for s in report["steps"] if s["step"] == name)


def settings(home):
    db = store.open_existing(home / "ind.sqlite")
    try:
        cfg = store.config(db)
        rows = [(name, json.loads(effects)) for name, effects in db.execute(
            "SELECT target_id, effects FROM deletion_log WHERE target_kind=? AND target_id IN (?,?,?) ORDER BY id",
            (store.SETTING_KIND, "console_artifact_upload", "form_learning", "console_artifacts"))]
        return {"upload": cfg.console_artifact_upload, "learning": cfg.form_learning, "view": cfg.console_artifacts,
                "log": rows}
    finally:
        db.close()


def record(home):
    return json.loads((home / "config" / "neuroscifi" / "setup.json").read_text())


def test_the_built_in_defaults_of_an_individual_stay_off():
    bare = store.InstanceConfig()
    assert bare.console_artifact_upload is False and bare.form_learning == "off" and bare.console_artifacts is True


def test_an_individual_made_without_setup_keeps_the_defaults_and_set_config_logs_no_by(tmp_path):
    db = store.create(tmp_path / "plain.sqlite", 1.0)
    try:
        cfg = store.config(db)
        assert cfg.console_artifact_upload is False and cfg.form_learning == "off"
        store.set_config(db, {"form_learning": "record"}, 2.0)
        effects = json.loads(db.execute("SELECT effects FROM deletion_log WHERE target_kind=? AND target_id=?",
                                        (store.SETTING_KIND, "form_learning")).fetchone()[0])
        assert effects == {"from": "off", "to": "record", "state_version": effects["state_version"]}
        assert setup_cli._changed_by(db, "form_learning", store.SETTING_KIND) == "unknown"     # by hand
        assert setup_cli._changed_by(db, "form_learning") is None          # the web settings' kind is another
    finally:
        db.close()


def test_a_fresh_setup_turns_both_on_and_records_it_as_setups(capsys, home):
    code, report, _ = setup(capsys, home)
    files = step(report, "files")
    assert code == 0 and report["complete"] is True
    assert [s["step"] for s in report["steps"]][-2:] == ["autonomy", "files"]
    assert files == {"step": "files", "status": "done", "detail": DONE, "upload": True, "form_learning": "record",
                     "kept": []}
    now = settings(home)
    assert now["upload"] is True and now["learning"] == "record" and now["view"] is True
    assert [(name, effects["by"], effects["to"]) for name, effects in now["log"]] == [
        ("console_artifact_upload", "owner:setup", True), ("form_learning", "owner:setup", "record")]
    assert "apply" not in json.dumps(report)


def test_a_second_run_says_already_done_and_writes_nothing(capsys, home):
    setup(capsys, home)
    before = settings(home)
    code, report, _ = setup(capsys, home)
    assert code == 0 and step(report, "files")["status"] == "already done"
    assert step(report, "files")["detail"] == DONE and settings(home) == before


def test_the_human_report_has_one_plain_line(capsys, home):
    code, text, _ = setup(capsys, home, json_out=False)
    assert code == 0 and re.search(r"^ +13\. files +done +" + re.escape(DONE) + "$", text, re.M), text
    code, text, _ = setup(capsys, home, json_out=False)
    assert re.search(r"^ +13\. files +already done +" + re.escape(DONE) + "$", text, re.M), text


def test_upload_turned_off_by_hand_stays_off(capsys, home):
    setup(capsys, home)
    by_hand(capsys, home, "--console-artifact-upload", "off")
    rows = len(settings(home)["log"])
    code, report, _ = setup(capsys, home)
    files = step(report, "files")
    assert code == 0 and files["status"] == "already done" and files["kept"] == ["console_artifact_upload"]
    assert files["detail"] == ("handing files to your Neuro agent from the console is kept off, as you chose (to turn "
                               "this on: nsf config --console-artifact-upload on); your Neuro agent remembers which "
                               "results you keep (to stop this: nsf config --form-learning off)")
    now = settings(home)
    assert now["upload"] is False and now["learning"] == "record" and len(now["log"]) == rows


def test_upload_turned_off_by_hand_before_the_first_setup_stays_off_and_learning_is_still_turned_on(capsys, home):
    store.create(home / "ind.sqlite", 1.0).close()
    by_hand(capsys, home, "--console-artifact-upload", "on")
    by_hand(capsys, home, "--console-artifact-upload", "off")
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "done" and files["kept"] == ["console_artifact_upload"]
    assert settings(home)["upload"] is False and settings(home)["learning"] == "record"


@pytest.mark.parametrize("value, words", [
    ("off", "your Neuro agent does not remember which results you keep, as you chose (to turn remembering on: nsf config "
            "--form-learning record)"),
    ("apply", "your Neuro agent remembers which results you keep and uses them when making new results, as you "
              "chose (to only remember them: nsf config --form-learning record)")])
def test_form_learning_set_by_hand_is_kept(capsys, home, value, words):
    setup(capsys, home)
    by_hand(capsys, home, "--form-learning", value)
    rows = len(settings(home)["log"])
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "already done" and files["kept"] == ["form_learning"]
    assert files["form_learning"] == value
    assert files["detail"] == f"{UPLOAD_ON}; {words}"
    now = settings(home)
    assert now["learning"] == value and now["upload"] is True and len(now["log"]) == rows


def test_with_the_view_turned_off_by_hand_upload_is_not_turned_on(capsys, home):
    store.create(home / "ind.sqlite", 1.0).close()
    by_hand(capsys, home, "--console-artifacts", "off")
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "done" and files["kept"] == ["console_artifacts"] and files["upload"] is False
    assert files["detail"].startswith("the \"Made and kept\" view of the console is kept off, as you chose, so files "
                                      "cannot be handed in there (to turn this on: nsf config --console-artifacts on, then "
                                      "nsf setup); your Neuro agent remembers which results you keep")
    now = settings(home)
    assert now["upload"] is False and now["view"] is False and now["learning"] == "record"
    by_hand(capsys, home, "--console-artifacts", "on")             # the view back: the next setup turns upload on
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "done" and files["detail"] == DONE and settings(home)["upload"] is True


def test_without_files_leaves_both_off_and_later_runs_remember_it(capsys, home):
    code, report, _ = setup(capsys, home, "--without", "files")
    files = step(report, "files")
    assert code == 0 and files["status"] == "skipped"
    assert files["detail"] == ("--without files: handing files to your Neuro agent from the console is left off, and "
                               "remembering which results you keep is left off (turn them on: nsf setup --with files)")
    assert report["without"] == ["files"] and record(home)["without"] == ["files"]
    now = settings(home)
    assert now["upload"] is False and now["learning"] == "off"
    # the decline is recorded in the individual too (item C): a stated row per setting, value unchanged
    assert [(name, {k: v for k, v in effects.items() if k != "state_version"}) for name, effects in now["log"]] == [
        ("console_artifact_upload", {"from": False, "to": False, "stated": True, "by": "owner:setup:declined"}),
        ("form_learning", {"from": "off", "to": "off", "stated": True, "by": "owner:setup:declined"})]
    for extra in ((), ("--plain",)):                   # the core profile kept, or the record's profile taken
        files = step(setup(capsys, home, *extra)[1], "files")
        assert files["status"] == "skipped" and files["detail"].startswith(
            "left out as you chose (nsf setup --with files brings it back): ")
        assert record(home)["without"] == ["files"] and settings(home) == now     # written once


@pytest.mark.parametrize("back", [("--core", "--with", "files"), ("--full",)])
def test_with_files_or_full_brings_it_back(capsys, home, back):
    setup(capsys, home, "--without", "files")
    code, report, _ = setup(capsys, home, *back, "--without", "search", "--without", "model", "--without", "memory",
                            "--without", "voice", "--without", "vision")
    assert code == 0 and step(report, "files")["status"] == "done", step(report, "files")
    assert "files" not in record(home)["without"]
    assert settings(home)["upload"] is True and settings(home)["learning"] == "record"


def test_the_step_does_not_depend_on_autonomy_or_web_access(capsys, home):
    """--no-autonomy, and web access kept off by the owner, leave the files step as it is (it needs neither)."""
    store.create(home / "ind.sqlite", 1.0).close()
    assert cli.main(["web", "config", "--db", str(home / "ind.sqlite"), "--enable"]) == 0
    assert cli.main(["web", "config", "--db", str(home / "ind.sqlite"), "--disable"]) == 0
    capsys.readouterr()
    code, report, _ = setup(capsys, home, "--no-autonomy")
    assert report["profile"] == "core" and step(report, "autonomy")["status"] == "skipped"
    assert step(report, "web")["detail"].startswith("web access is kept off, as you chose")
    assert step(report, "files") == {"step": "files", "status": "done", "detail": DONE, "upload": True,
                                     "form_learning": "record", "kept": []}


def test_a_dry_run_changes_nothing(capsys, home):
    code, report, _ = setup(capsys, home, "--dry-run")
    files = step(report, "files")
    assert code == 0 and not (home / "ind.sqlite").exists()
    assert files["status"] == "would do" and files["detail"] == ("let you hand files to your Neuro agent from the console "
                                                                 f"and remember which results you keep. {TRUST}")
    store.create(home / "ind.sqlite", 1.0).close()
    by_hand(capsys, home, "--form-learning", "apply")
    before = settings(home)
    files = step(setup(capsys, home, "--dry-run")[1], "files")
    assert files["status"] == "would do" and files["detail"].startswith(
        "let you hand files to your Neuro agent from the console; your Neuro agent remembers which results you keep and "
        "uses")
    assert settings(home) == before


def wizard(monkeypatch, capsys, home, *extra):
    """The plan screen of an interactive run, answered with no (nothing is changed)."""
    monkeypatch.setattr(setup_cli, "_tty", lambda: True)
    monkeypatch.setattr(setup_cli.ASK, "line", lambda prompt: "n")
    assert cli.main(["setup", "--core", "--db", str(home / "ind.sqlite"), "--model-url", closed_url(), *extra]) == 0
    lines = capsys.readouterr().out.splitlines()
    at = [i for i, line in enumerate(lines) if line.startswith("  Files in, results out:")]
    return [lines[i:i + 2] for i in at]


def test_the_plan_screen_has_one_plain_entry(capsys, home, monkeypatch):
    what = ("  Files in, results out: you can hand files to your Neuro agent from the console, and the results you keep "
            f"are remembered. {TRUST}")
    assert wizard(monkeypatch, capsys, home) == [[what, "      Setup: will turn it on (you can turn it off at any "
                                                  "time)."]]
    assert not (home / "ind.sqlite").exists()
    setup(capsys, home)
    assert wizard(monkeypatch, capsys, home) == [[what, "      Setup: nothing to do, it is on."]]
    by_hand(capsys, home, "--console-artifact-upload", "off")      # off: no trust sentence (finding 6)
    assert wizard(monkeypatch, capsys, home) == [[what.removesuffix(f" {TRUST}"), "      Setup: keeps what you set."]]
    assert wizard(monkeypatch, capsys, home, "--without", "files") == []


def test_the_plan_screen_says_what_runs_here_what_may_leave_and_what_works_at_once(capsys, home, monkeypatch):
    """v1 R-d: before any download, the plan screen says what runs on your machine, what may leave it (web research
    only, research on its own on by default and how to decline it), what is optional and what works right away."""
    monkeypatch.setattr(setup_cli, "_tty", lambda: True)
    monkeypatch.setattr(setup_cli.ASK, "line", lambda prompt: "n")
    assert cli.main(["setup", "--core", "--db", str(home / "ind.sqlite"), "--model-url", closed_url()]) == 0
    out = capsys.readouterr().out
    plan = out[out.index("This is what setup will do:"):out.index("Continue?") if "Continue?" in out else None]
    said = plan[plan.index("  On your machine:"):]
    assert said.index("What may leave it: only web research") < said.index("download")
    for words in ("search engines", "the sites they find", "Research on its own is on by default",
                  "--no-autonomy", "nsf web autonomy disable", "nsf web config --disable", "Optional:",
                  "Works right away: nsf check runs an example task on your machine, with no model, key, phone or "
                  "service."):
        assert words in said
    assert not (home / "ind.sqlite").exists()


# ---- review fixes (items A-H) ----------------------------------------------------------------------------------------

def nsf(capsys, *argv):
    """Any other `nsf` command as the owner runs it; its JSON output."""
    code = cli.main([str(arg) for arg in argv])
    out = capsys.readouterr()
    assert code == 0, out.err
    return json.loads(out.out)


def rows(path, kind=store.SETTING_KIND):
    db = store.open_existing(path)
    try:
        return [(name, requested_at, json.loads(effects)) for name, requested_at, effects in db.execute(
            "SELECT target_id, requested_at, effects FROM deletion_log WHERE target_kind=? ORDER BY id", (kind,))]
    finally:
        db.close()


def last_rows(path, kind=store.SETTING_KIND):
    return {name: effects for name, _, effects in rows(path, kind)}


def damage(path, name, value):
    """A hand-edited or damaged saved value: the settings row written directly, nothing logged."""
    db = store.open_existing(path)
    try:
        with store.write(db):
            raw = json.loads(db.execute("SELECT value FROM meta WHERE key='config'").fetchone()[0])
            raw[name] = value
            db.execute("UPDATE meta SET value=? WHERE key='config'", (json.dumps(raw),))
    finally:
        db.close()


HAND_OFF = ("handing files to your Neuro agent from the console is kept off, as you chose (to turn this on: nsf "
            "config --console-artifact-upload on)")
LEARNING_OFF = ("your Neuro agent does not remember which results you keep, as you chose (to turn remembering on: nsf "
                "config --form-learning record)")


def test_a_restore_keeps_who_set_each_setting(capsys, home):
    """Item A: the archive was taken before setup; the owner then turned both off by hand. The restored file has the
    archive's values (off) and, before the fix, the archive's log (no row): setup turned both on again."""
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    store.create(db, 1.0).close()
    nsf(capsys, "checkpoint", "create", "--db", db)
    setup(capsys, home)
    by_hand(capsys, home, "--console-artifact-upload", "off", "--form-learning", "off")
    live = {name: (at, effects) for name, at, effects in rows(db)}
    out = nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert "console_artifact_upload" not in out["settings_carried"]        # the value is the archive's
    carried = last_rows(restored)
    assert carried["console_artifact_upload"] == {"from": False, "to": False, "carried_by_restore": True}
    assert carried["form_learning"] == {"from": "off", "to": "off", "carried_by_restore": True}
    assert {name: at for name, at, _ in rows(restored)}["form_learning"] == live["form_learning"][0]   # its time
    code, report, _ = setup(capsys, home, "--db", str(restored))
    files = step(report, "files")
    assert code == 0 and files["status"] == "already done"
    assert files["kept"] == ["console_artifact_upload", "form_learning"]
    assert files["detail"] == f"{HAND_OFF}; {LEARNING_OFF}"
    assert last_rows(restored) == carried                                  # nothing written


def test_a_restore_keeps_setups_own_change_as_setups(capsys, home):
    """Item A: a value carried by a restore keeps the live row's "by", so setup's own change does not come back as a
    change made by hand; a later hand change after the restore is still the owner's."""
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    store.create(db, 1.0).close()
    nsf(capsys, "checkpoint", "create", "--db", db)
    setup(capsys, home)
    out = nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert out["settings_carried"]["console_artifact_upload"] == {"from": False, "to": True}
    carried = last_rows(restored)
    assert carried["console_artifact_upload"] == {"from": False, "to": True, "by": "owner:setup",
                                                  "carried_by_restore": True}
    assert carried["form_learning"] == {"from": "off", "to": "record", "by": "owner:setup",
                                        "carried_by_restore": True}
    files = step(setup(capsys, home, "--db", str(restored))[1], "files")
    assert files["status"] == "already done" and files["detail"] == DONE and files["kept"] == []


def test_a_restore_after_the_last_change_adds_no_row(capsys, home):
    """Item A: an archive taken after the owner's last change already ends with that very row."""
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    setup(capsys, home)
    by_hand(capsys, home, "--console-artifact-upload", "off")
    nsf(capsys, "checkpoint", "create", "--db", db)
    before = rows(db)
    nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert rows(restored) == before
    assert step(setup(capsys, home, "--db", str(restored))[1], "files")["kept"] == ["console_artifact_upload"]


def test_a_from_equals_to_row_after_a_restore_keeps_the_time_of_the_change(capsys, home):
    """A reader of setting rows (`nsf quiet status`: when quiet last changed) reads a carried row whose value did not
    change as the owner's change itself, at its own time, not the restore's."""
    from neuroscifi import background
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    store.create(db, 1.0).close()
    nsf(capsys, "checkpoint", "create", "--db", db)
    conn = store.open_existing(db)
    try:
        store.set_config(conn, {"quiet": True}, 100.0)
        store.set_config(conn, {"quiet": False}, 200.0)
    finally:
        conn.close()
    nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert last_rows(restored)["quiet"] == {"from": False, "to": False, "carried_by_restore": True}
    conn = store.open_existing(restored)
    try:
        assert background.status(conn)["changed_at"] == 200.0 and background.quiet(conn) is False
    finally:
        conn.close()


def test_stating_the_value_a_setting_already_has_is_recorded_as_the_owners_choice(capsys, home):
    """Item B: on a fresh individual both are off by default; the owner saying so leaves a row (no state-version
    bump, "changed" as before), so setup keeps both off. Saying it again writes nothing more."""
    db = home / "ind.sqlite"
    store.create(db, 1.0).close()
    conn = store.open_existing(db)
    version = store.state_version(conn)
    conn.close()
    flags = ("config", "--db", db, "--console-artifact-upload", "off", "--form-learning", "off",
             "--console-artifacts", "on")
    assert nsf(capsys, *flags)["changed"] == []
    said = rows(db)
    assert [(name, effects) for name, _, effects in said] == [
        ("console_artifact_upload", {"from": False, "to": False, "stated": True, "state_version": version}),
        ("console_artifacts", {"from": True, "to": True, "stated": True, "state_version": version}),
        ("form_learning", {"from": "off", "to": "off", "stated": True, "state_version": version})]
    conn = store.open_existing(db)
    assert store.state_version(conn) == version
    conn.close()
    assert nsf(capsys, *flags)["changed"] == [] and rows(db) == said
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "already done" and files["kept"] == ["console_artifact_upload", "form_learning"]
    assert files["detail"] == f"{HAND_OFF}; {LEARNING_OFF}"
    assert settings(home)["upload"] is False and settings(home)["learning"] == "off"


def test_a_stated_row_survives_a_restore_and_a_real_change_still_logs_as_before(capsys, home):
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    store.create(db, 1.0).close()
    nsf(capsys, "checkpoint", "create", "--db", db)
    nsf(capsys, "config", "--db", db, "--console-artifact-upload", "off")
    nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert last_rows(restored)["console_artifact_upload"] == {"from": False, "to": False, "stated": True,
                                                              "carried_by_restore": True}
    assert step(setup(capsys, home, "--db", str(restored))[1], "files")["kept"] == ["console_artifact_upload"]
    out = nsf(capsys, "config", "--db", db, "--console-artifact-upload", "on")
    assert out["changed"] == ["console_artifact_upload"]
    assert last_rows(db)["console_artifact_upload"] == {"from": False, "to": True,
                                                        "state_version": last_rows(db)["console_artifact_upload"][
                                                            "state_version"]}


def test_web_access_stated_off_while_it_is_off_is_kept_off(capsys, home):
    """Item B, the web path: `nsf web config --disable` on an individual whose web access was never on leaves a row
    (by owner:cli, stated), so setup keeps web access off (and research on its own with it)."""
    from neuroscifi.webcortex import state
    db = home / "ind.sqlite"
    store.create(db, 1.0).close()
    nsf(capsys, "web", "config", "--db", db, "--disable")
    said = rows(db, state.SETTING_KIND)
    assert [(name, {k: v for k, v in effects.items() if k != "state_version"}) for name, _, effects in said] == [
        ("enabled", {"by": "owner:cli", "stated": True})]
    nsf(capsys, "web", "config", "--db", db, "--disable")
    assert rows(db, state.SETTING_KIND) == said
    code, report, _ = setup(capsys, home)
    assert step(report, "web") == {"step": "web", "status": "already done", "enabled": False,
                                   "detail": "web access is kept off, as you chose (to turn web access on: nsf web "
                                             "config --enable)"}
    assert step(report, "autonomy")["status"] == "skipped"
    conn = store.open_existing(db)
    try:
        assert state.get_config(conn).enabled is False
    finally:
        conn.close()


@pytest.mark.parametrize("lose", ["lost", "damaged", "refused"])
def test_a_decline_is_kept_when_the_setup_record_is_lost_damaged_or_refused(capsys, home, monkeypatch, lose):
    """Item C: --without files lived only in the setup record; without a usable record the next plain run turned
    both on. The decline recorded in the individual keeps both off and says how to bring it back."""
    setup(capsys, home, "--without", "files")
    path = home / "config" / "neuroscifi" / "setup.json"
    if lose == "lost":
        path.unlink()
    elif lose == "damaged":
        path.write_text("{not json")
    else:
        path.chmod(0o666)
    before = settings(home)
    lines = wizard(monkeypatch, capsys, home)
    assert lines[0][1] == "      Setup: keeps it off: you left it out (nsf setup --with files brings it back)."
    code, report, _ = setup(capsys, home)
    files = step(report, "files")
    assert code == 0 and files["status"] == "skipped"
    assert files["detail"] == f"left out as you chose (nsf setup --with files brings it back): {LEFT_OFF}"
    assert files["kept"] == ["console_artifact_upload", "form_learning"] and settings(home) == before
    code, report, _ = setup(capsys, home, "--core", "--with", "files")      # the owner bringing it back
    assert step(report, "files")["status"] == "done" and step(report, "files")["detail"] == DONE
    assert [(n, e.get("by"), e["to"]) for n, e in settings(home)["log"]][-2:] == [
        ("console_artifact_upload", "owner:setup", True), ("form_learning", "owner:setup", "record")]


def test_a_decline_never_overrides_a_change_made_by_hand_and_full_brings_it_back(capsys, home):
    store.create(home / "ind.sqlite", 1.0).close()
    by_hand(capsys, home, "--form-learning", "apply")
    setup(capsys, home, "--without", "files")
    assert [(n, e["by"]) for n, e in settings(home)["log"] if e.get("by")] == [
        ("console_artifact_upload", "owner:setup:declined")]           # form learning is the owner's: no row
    (home / "config" / "neuroscifi" / "setup.json").unlink()
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "skipped" and settings(home)["upload"] is False
    code, report, _ = setup(capsys, home, "--full", "--without", "search", "--without", "model", "--without",
                            "memory", "--without", "voice", "--without", "vision")
    files = step(report, "files")
    assert files["status"] == "done" and files["kept"] == ["form_learning"]
    assert settings(home)["upload"] is True and settings(home)["learning"] == "apply"


def test_a_dry_run_records_no_decline(capsys, home):
    store.create(home / "ind.sqlite", 1.0).close()
    assert step(setup(capsys, home, "--without", "files", "--dry-run")[1], "files")["status"] == "skipped"
    assert settings(home)["log"] == []


def test_left_out_while_on_says_to_hand_over_only_trusted_files_and_records_nothing(capsys, home):
    setup(capsys, home)
    before = settings(home)
    files = step(setup(capsys, home, "--without", "files")[1], "files")
    assert files["detail"] == ("--without files: handing files to your Neuro agent from the console is left on, and "
                               f"remembering which results you keep is left on. {TRUST}")
    assert settings(home) == before


def test_a_damaged_value_with_the_owners_row_gets_the_owners_value_back(capsys, home):
    """Item D: the saved value is damaged and the last row is the owner's (off, by hand): setup puts off back and
    says so; it stays the owner's choice."""
    setup(capsys, home)
    by_hand(capsys, home, "--console-artifact-upload", "off")
    damage(home / "ind.sqlite", "console_artifact_upload", "yes")
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "done" and files["kept"] == ["console_artifact_upload"] and files["upload"] is False
    assert files["detail"] == ("the saved console_artifact_upload ('yes') is damaged, so setup puts back the value "
                               f"you set: {HAND_OFF}; your Neuro agent remembers which results you keep (to stop "
                               "this: nsf config --form-learning off)")
    now = settings(home)
    assert now["upload"] is False and now["log"][-1][1]["by"] == "owner:setup:repair"
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "already done" and files["kept"] == ["console_artifact_upload"]
    assert files["detail"].startswith(HAND_OFF)


@pytest.mark.parametrize("first", ["no row", "setup's row"])
def test_a_damaged_value_with_no_row_or_setups_row_gets_setups(capsys, home, first):
    if first == "no row":
        store.create(home / "ind.sqlite", 1.0).close()
    else:
        setup(capsys, home)
    damage(home / "ind.sqlite", "form_learning", 7)
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "done" and files["detail"] == DONE and files["kept"] == []
    assert settings(home)["learning"] == "record" and settings(home)["log"][-1][1]["by"] == "owner:setup"


def test_a_row_that_is_not_the_saved_value_is_not_the_owners_choice(capsys, home):
    """Item D: the owner turned upload on by hand; the saved value was then changed to off without a row. Off is not
    what the owner set, so setup turns it on (before the fix: "kept off as you set it")."""
    store.create(home / "ind.sqlite", 1.0).close()
    by_hand(capsys, home, "--console-artifact-upload", "on")
    damage(home / "ind.sqlite", "console_artifact_upload", False)
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "done" and files["kept"] == [] and settings(home)["upload"] is True


def test_a_dry_run_reports_the_values_as_they_are(capsys, home):
    """Item E: nothing is written, so the JSON reports both still off."""
    files = step(setup(capsys, home, "--dry-run")[1], "files")
    assert files["status"] == "would do" and files["upload"] is False and files["form_learning"] == "off"
    store.create(home / "ind.sqlite", 1.0).close()
    by_hand(capsys, home, "--console-artifact-upload", "on")
    files = step(setup(capsys, home, "--dry-run")[1], "files")
    assert files["detail"] == f"remember which results you keep; {UPLOAD_ON}"      # upload said on, with the sentence
    assert files["upload"] is True and files["form_learning"] == "off"


def test_with_the_view_off_a_hand_set_upload_is_listed_as_kept_too(capsys, home):
    """Item F."""
    setup(capsys, home)
    by_hand(capsys, home, "--console-artifact-upload", "off")
    by_hand(capsys, home, "--console-artifacts", "off")
    files = step(setup(capsys, home)[1], "files")
    assert files["status"] == "already done"
    assert files["kept"] == ["console_artifacts", "console_artifact_upload"]


def test_core_then_full_keeps_what_the_owner_set(capsys, home):
    full = ("--full", "--without", "search", "--without", "model", "--without", "memory", "--without", "voice",
            "--without", "vision")
    setup(capsys, home)
    files = step(setup(capsys, home, *full)[1], "files")
    assert files["status"] == "already done" and files["detail"] == DONE
    by_hand(capsys, home, "--form-learning", "off")
    before = settings(home)
    files = step(setup(capsys, home, *full)[1], "files")
    assert files["status"] == "already done" and files["kept"] == ["form_learning"] and settings(home) == before


@pytest.mark.parametrize("saved", [{"version": 1}, {"version": 2, "profile": "core", "stack": [],
                                                    "without": ["search", "voice", "autonomy"]}])
def test_an_older_record_or_one_without_files_runs_the_step(capsys, home, saved):
    """A version 1 record chose nothing; a version 2 record written before the step existed has no "files" in its
    list: either way the step runs (and a decline in the individual still holds)."""
    path = home / "config" / "neuroscifi" / "setup.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({**saved, "db": str(home / "ind.sqlite")}))
    path.chmod(0o600)
    extra = () if saved["version"] == 1 else ("--plain",)
    code, report, _ = setup(capsys, home, *extra)
    assert code == 0 and step(report, "files")["status"] == "done", step(report, "files")
    assert settings(home)["upload"] is True and settings(home)["learning"] == "record"


# ---- second review (findings 1, 2, 3, 6) -----------------------------------------------------------------------------

FILES = ("console_artifact_upload", "form_learning")


def files_rows(path):
    return [(name, effects) for name, _, effects in rows(path) if name in FILES]


def test_rewrites_and_restores_of_a_rewritten_archive_carry_each_setting_once(capsys, home):
    """Finding 1: the copy's last row of a carried setting was compared whole with the live row (a carried row has
    "carried_by_restore" and another "from"), so each rewrite and each restore of a rewritten archive added another
    row per setting."""
    db = home / "ind.sqlite"
    store.create(db, 1.0).close()
    ids = []
    for n in range(3):
        sample = home / f"rain{n}.csv"
        sample.write_text(f"month,rain\njan,{80 + n}\n")
        ids.append(nsf(capsys, "artifact", "add", sample, "--db", db, "--json")["added"][0]["id"])
    nsf(capsys, "checkpoint", "create", "--db", db)          # before setup: the archive has no row of either
    setup(capsys, home)
    for artifact in ids[:2]:                                 # each forget rewrites the archive
        assert nsf(capsys, "artifact", "forget", artifact, "--db", db, "--json")["checkpoints_rewritten"]
    restored = home / "restored.sqlite"
    nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    once = files_rows(restored)
    assert once == [("console_artifact_upload", {"from": False, "to": True, "by": "owner:setup",
                                                 "carried_by_restore": True}),
                    ("form_learning", {"from": "off", "to": "record", "by": "owner:setup",
                                       "carried_by_restore": True})]
    assert nsf(capsys, "artifact", "forget", ids[2], "--db", db, "--json")["checkpoints_rewritten"]
    again = home / "again.sqlite"
    nsf(capsys, "checkpoint", "restore", 1, again, "--db", db)
    assert files_rows(again) == once
    assert step(setup(capsys, home, "--db", str(again))[1], "files")["status"] == "already done"


def test_a_restore_carries_no_owner_for_a_value_the_live_row_does_not_record(capsys, home):
    """Finding 3: upload turned on by hand, then the saved value set to off with no row; the archive's value is off
    too. The live row's "to" (on) is not the saved value, so it says nothing about who chose off: before the fix the
    copy got {from: false, to: false} and setup said "kept off as you set it"."""
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    store.create(db, 1.0).close()
    nsf(capsys, "checkpoint", "create", "--db", db)
    by_hand(capsys, home, "--console-artifact-upload", "on")
    damage(db, "console_artifact_upload", False)
    nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert files_rows(restored) == []
    files = step(setup(capsys, home, "--db", str(restored))[1], "files")
    assert files["status"] == "done" and files["kept"] == [] and files["detail"] == DONE


def unreadable(path):
    """The settings row as a whole damaged: not JSON."""
    db = store.open_existing(path)
    try:
        with store.write(db):
            db.execute("UPDATE meta SET value=? WHERE key='config'", ("{not json",))
    finally:
        db.close()


UNREADABLE = ("your individual's saved settings cannot be read (they are damaged), so setup leaves files in the "
              "console as they are. No nsf command repairs settings that cannot be read; a checkpoint archive taken "
              "before the damage holds the settings then in force")


@pytest.mark.parametrize("extra", [(), ("--without", "files"), ("--dry-run",)])
def test_settings_that_cannot_be_read_need_attention_and_the_other_steps_run_as_before(capsys, home, extra):
    """Finding 2: a settings row that is not JSON made setup stop with a traceback at this step."""
    store.create(home / "ind.sqlite", 1.0).close()
    unreadable(home / "ind.sqlite")
    code, report, err = setup(capsys, home, *extra)
    assert code == 3 and report["complete"] is False and "Traceback" not in err
    assert [s["step"] for s in report["steps"]][-2:] == ["autonomy", "files"]
    assert step(report, "files") == {"step": "files", "status": "needs attention", "detail": UNREADABLE}
    assert all(s["status"] != "needs attention" for s in report["steps"] if s["step"] != "files")
    code, text, _ = setup(capsys, home, *extra, json_out=False)
    assert code == 3 and ("These parts need attention" in text or "These parts would need attention" in text)
    assert re.search(r"^  files +" + re.escape(UNREADABLE) + "$", text, re.M), text


def test_the_plan_screen_says_that_settings_that_cannot_be_read_need_attention(capsys, home, monkeypatch):
    store.create(home / "ind.sqlite", 1.0).close()
    unreadable(home / "ind.sqlite")
    assert wizard(monkeypatch, capsys, home) == [[
        "  Files in, results out: you can hand files to your Neuro agent from the console, and the results you keep are "
        "remembered.", "      Setup: cannot read your individual's saved settings (they are damaged), so it leaves "
        "this part as it is; it will need attention."]]


def test_the_trust_sentence_is_on_the_plan_screen_only_where_upload_is_or_will_be_on(capsys, home, monkeypatch):
    """Finding 6 (ADR-083): "Hand over only files you trust." wherever upload is reported on, nowhere it is off."""
    what = ("  Files in, results out: you can hand files to your Neuro agent from the console, and the results you keep "
            "are remembered.")
    setup(capsys, home, "--without", "files")
    (home / "config" / "neuroscifi" / "setup.json").unlink()     # the decline in the individual still holds
    assert wizard(monkeypatch, capsys, home) == [[what, "      Setup: keeps it off: you left it out (nsf setup --with "
                                                  "files brings it back)."]]
    by_hand(capsys, home, "--console-artifact-upload", "on")        # on by hand: said with the sentence
    assert wizard(monkeypatch, capsys, home)[0][0] == f"{what} {TRUST}"
    by_hand(capsys, home, "--console-artifacts", "off")             # the view off: upload cannot be used
    assert wizard(monkeypatch, capsys, home)[0][0] == what


# ---- the web and autonomy settings after a restore (owner decision 2026-11-30, "Keep current settings") -------------

WEB_KEPT_OFF = "web access is kept off, as you chose (to turn web access on: nsf web config --enable)"


def web_now(path):
    """(web access, Pocket research, research on its own, the switch's record) of the file at `path`."""
    from neuroscifi.webcortex import autonomy, state
    db = store.open_existing(path)
    try:
        cfg = state.get_config(db)
        return cfg.enabled, cfg.pocket_research, autonomy.enabled(db), autonomy.policy(db)["record"]
    finally:
        db.close()


def turned_off_by_hand(capsys, db):
    nsf(capsys, "web", "config", "--db", db, "--disable")
    nsf(capsys, "web", "autonomy", "disable", "--db", db)


def test_setup_on_a_file_restored_from_before_setup_keeps_off_what_the_owner_turned_off(capsys, home):
    """The archive was taken before setup; setup then turned web access, Pocket research and research on its own on,
    and the owner turned web access and research on its own off. Setup on the restored file says what it says on
    the live file: both kept off as you set it (before the fix the copy had the archive's settings and its log, and
    setup turned everything on again)."""
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    store.create(db, 1.0).close()
    nsf(capsys, "checkpoint", "create", "--db", db)
    setup(capsys, home)
    turned_off_by_hand(capsys, db)
    out = nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert {"webcortex", "webcortex.autonomy", "web_setting:enabled",
            "web_setting:autonomous"} <= set(out["settings_rows_carried"])
    assert web_now(restored) == web_now(db)
    live, copy = setup(capsys, home)[1], setup(capsys, home, "--db", str(restored))[1]
    for name in ("web", "autonomy"):
        assert step(copy, name) == step(live, name)
    assert step(copy, "web")["detail"] == WEB_KEPT_OFF
    assert step(copy, "autonomy")["detail"] == ("research on its own is kept off, as you chose (to turn this on: nsf web "
                                                "autonomy enable)")
    assert web_now(restored) == web_now(db)
    assert web_now(db)[:3] == (False, True, False)


def test_a_file_restored_from_after_setup_has_the_switches_the_owner_turned_off_off(capsys, home):
    """The archive was taken after setup turned everything on; the owner then turned web access and research on its
    own off. The restored file has them off, with the owner's record of the turn-off, and a second restore adds no
    row to the log."""
    db, restored, again = home / "ind.sqlite", home / "restored.sqlite", home / "again.sqlite"
    setup(capsys, home)
    nsf(capsys, "checkpoint", "create", "--db", db)
    assert web_now(db)[:3] == (True, True, True)
    turned_off_by_hand(capsys, db)
    nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    enabled, pocket, on_its_own, record = web_now(restored)
    assert (enabled, pocket, on_its_own) == (False, True, False)
    assert record == web_now(db)[3] and record["disabled_by"] == "owner:cli"
    from neuroscifi.webcortex import state
    assert last_rows(restored, state.SETTING_KIND)["enabled"] == {"by": "owner:cli", "carried_by_restore": True}
    nsf(capsys, "checkpoint", "create", "--db", restored)
    nsf(capsys, "checkpoint", "restore", 1, again, "--db", restored)
    assert rows(again, state.SETTING_KIND) == rows(restored, state.SETTING_KIND)


@pytest.mark.parametrize("damage", ["one bad field", "truncated"])
def test_setup_on_a_copy_of_a_damaged_live_row_keeps_off_what_the_owner_turned_off(capsys, home, damage):
    """Review 5 H3: the archive was taken after setup turned everything on; the owner then turned web access and
    research on its own off and added a private term, and then the live web settings row was damaged (one field of the
    wrong type, or the row cut short). The restored copy reads web access and research on its own off, keeps the
    private terms, has no damaged setting, `nsf web status` works on it, and `nsf setup --dry-run` on it plans what it
    plans on the live file: nothing turned on. Before the fix the copy kept the archive's row: everything on and the
    new term lost."""
    from neuroscifi.webcortex import state
    db, restored = home / "ind.sqlite", home / "restored.sqlite"
    setup(capsys, home)
    nsf(capsys, "web", "config", "--db", db, "--set", 'private_terms=["Okapi Registry"]')
    nsf(capsys, "checkpoint", "create", "--db", db)
    turned_off_by_hand(capsys, db)
    nsf(capsys, "web", "config", "--db", db, "--set", 'private_terms=["Okapi Registry", "Mydaughter Qzq"]')
    conn = store.open_existing(db)
    try:
        row = conn.execute("SELECT value FROM meta WHERE key='webcortex'").fetchone()[0]
        bad = json.dumps(json.loads(row) | {"min_domain_interval": "slow"}) if damage == "one bad field" else row[:40]
        with store.write(conn):
            conn.execute("UPDATE meta SET value=? WHERE key='webcortex'", (bad,))
    finally:
        conn.close()
    out = nsf(capsys, "checkpoint", "restore", 1, restored, "--db", db)
    assert [w for w in out["settings_warnings"] if "web settings" in w]
    enabled, _, on_its_own, record = web_now(restored)
    assert (enabled, on_its_own) == (False, False) and record["disabled_by"] == "owner:cli"
    copy = store.open_existing(restored)
    try:
        cfg = state.get_config(copy)
        assert "Okapi Registry" in cfg.private_terms and state.setting_problems(copy) == []
        if damage == "one bad field":
            assert cfg.private_terms == ["Okapi Registry", "Mydaughter Qzq"]
    finally:
        copy.close()
    assert cli.main(["web", "status", "--db", str(restored)]) == 0
    capsys.readouterr()
    live, planned = setup(capsys, home, "--dry-run")[1], setup(capsys, home, "--dry-run", "--db", str(restored))[1]
    for name in ("web", "autonomy"):
        assert step(planned, name)["status"] != "would do", step(planned, name)
    if damage == "one bad field":       # the copy is whole; the live file also says what is damaged (review 8 L2)
        assert step(planned, "web")["detail"] == WEB_KEPT_OFF and step(planned, "autonomy") == step(live, "autonomy")
        assert step(live, "web")["detail"].startswith("web access is kept off, as you chose, and the saved ")
    if damage == "truncated":       # review 7 M3: the live row cannot be read, so setup leaves it as it is and says so
        assert step(live, "web")["status"] == "needs attention" and step(live, "web")["enabled"] is False
        assert step(planned, "web")["detail"] == WEB_KEPT_OFF and step(planned, "web")["enabled"] is False
    assert web_now(restored)[:3] == (False, web_now(restored)[1], False)


# ---- review 7 M3, L2: a live settings row that cannot be read is left alone, and every step says the true reason ------

def raw_row(path, key):
    conn = store.open_existing(path)
    try:
        row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return None if row is None else row[0]
    finally:
        conn.close()


def put_row(path, key, value):
    conn = store.open_existing(path)
    try:
        with store.write(conn):
            conn.execute("INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                         (key, value))
    finally:
        conn.close()


@pytest.mark.parametrize("key, step_name", [("webcortex", "web"), ("webcortex.autonomy", "autonomy"),
                                            ("inference", "model")])
@pytest.mark.parametrize("dry_run", [False, True])
def test_setup_leaves_a_live_settings_row_that_cannot_be_read_as_it_is(capsys, home, key, step_name, dry_run):
    """M3: setup ran once (web access, research on its own on, private terms set); then a settings row of the live
    file is cut short. `nsf setup` (and its dry run, which says the same) leaves that row byte for byte as it is
    (what the owner set may still be recovered from it), says in plain words that it cannot be read and how to repair
    it, keeps web access off when it is the web settings, and exits 3 as the other "needs attention" cases do. Before
    the fix setup turned web access on and wrote cautious values over the row: the private terms were lost."""
    db = home / "ind.sqlite"
    setup(capsys, home)
    nsf(capsys, "web", "config", "--db", db, "--set", 'private_terms=["Okapi Registry"]')
    if key == "inference":
        put_row(db, key, json.dumps({"base_url": "http://127.0.0.1:1/v1"}))
    damaged = raw_row(db, key)[:20]
    put_row(db, key, damaged)
    code, report, _ = setup(capsys, home, *(["--dry-run"] if dry_run else []))
    assert code == 3 and raw_row(db, key) == damaged
    found = step(report, step_name)
    assert found["status"] == "needs attention" and "cannot be read" in found["detail"] and found.get("fix"), found
    if key == "webcortex":
        assert found["enabled"] is False and web_now(db)[0] is False
        assert "web access is on" not in json.dumps(report) and "cannot be read" in step(report, "autonomy")["detail"]


def test_setup_leaves_memory_rows_that_cannot_be_read_as_they_are(home):
    """M3 for the memory step: a memory settings row of the owner's (memory by meaning, either memory model) that
    cannot be read is left as it is, and the step needs attention."""
    from types import SimpleNamespace
    from neuroscifi.inference import config as iconfig
    from neuroscifi.webcortex import semantic
    db = home / "ind.sqlite"
    store.create(db, 1.0).close()
    for key in (semantic.META_KEY, iconfig.meta_key("embed"), iconfig.meta_key("rerank")):     # (setup's own note:
        put_row(db, key, "[1")      # started again, test_setup_starts_its_own_damaged_memory_note_again)
        conn = store.open_existing(db)
        try:
            report = {"steps": []}
            setup_cli._memory_step(report, SimpleNamespace(dry_run=False), conn,
                                   {"urls": {}, "key_file": None, "error": None, "ignored": []})
        finally:
            conn.close()
        assert report["steps"][-1]["status"] == "needs attention" and raw_row(db, key) == "[1", key
        put_row(db, key, "{}")


def test_every_step_says_why_web_access_is_off_when_a_damaged_setting_keeps_it_off(capsys, home):
    """L2: web access is off only because a saved private_terms is damaged (setup had turned it on; the owner never
    turned it off). The web step, the search step and the research-on-its-own step each say that reason and its
    repair; none says "as you chose", tells the owner to run `nsf web config --enable` (which would not help), or
    calls research on its own on while web access is off."""
    from types import SimpleNamespace
    db = home / "ind.sqlite"
    setup(capsys, home)
    row = json.loads(raw_row(db, "webcortex"))
    put_row(db, "webcortex", json.dumps(row | {"private_terms": "Okapi"}))
    code, report, _ = setup(capsys, home)
    web, autonomy = step(report, "web"), step(report, "autonomy")
    assert "private_terms is damaged" in web["detail"]
    assert "does nothing while web access is off" in autonomy["detail"] and "is on:" not in autonomy["detail"]
    assert "private_terms is damaged" in autonomy["detail"] and "--enable" not in autonomy["detail"]
    conn = store.open_existing(db)      # the search step decides before it asks any service (nothing is started)
    try:
        steps, ctx = {"steps": []}, {"included": {"search"}, "host": "h"}
        setup_cli._web(steps, SimpleNamespace(dry_run=False), conn, ctx)
        setup_cli._search_step(steps, SimpleNamespace(dry_run=False), conn, ctx)
    finally:
        conn.close()
    search = steps["steps"][-1]
    assert search["step"] == "search" and "private_terms is damaged" in search["detail"], search
    assert "as you chose" not in search["detail"] and "--enable" not in search["detail"]


# ---- review 8: what the owner turned off stays off through a damaged row and its printed repair ---------------------

SWITCHES = {      # switch: (how the owner turns it off, its row, how it reads now)
    "web access": (("web", "config", "--disable"), "webcortex", lambda path: web_now(path)[0]),
    "Pocket research": (("web", "config", "--no-pocket-research"), "webcortex", lambda path: web_now(path)[1]),
    "research on its own": (("web", "autonomy", "disable"), "webcortex.autonomy", lambda path: web_now(path)[2]),
    "console upload": (("config", "--console-artifact-upload", "off"), "config",
                       lambda path: settings(path.parent)["upload"]),
    "form learning": (("config", "--form-learning", "off"), "config",
                      lambda path: settings(path.parent)["learning"] != "off"),
}


def follow_the_printed_repair(capsys, home, row, report):
    """The repair the step that needs attention prints, as the owner follows it; returns the file setup runs on."""
    import shlex
    db = home / "ind.sqlite"
    if row == "webcortex":          # "set web access and your private terms ... again with nsf web config"
        assert "nsf web config" in step(report, "web")["fix"]
        nsf(capsys, "web", "config", "--db", db, "--set", 'private_terms=["Okapi Registry"]')
    elif row == "webcortex.autonomy":
        fix = step(report, "autonomy")["fix"]
        command = shlex.split(fix[fix.index("nsf web autonomy"):fix.index(" (that")])
        nsf(capsys, *command[1:], "--db", db)
    return db


@pytest.mark.parametrize("switch", SWITCHES)
def test_a_switch_the_owner_turned_off_stays_off_through_a_damaged_row_and_its_repair(capsys, home, switch):
    """Review 8 A: setup turned everything on; the owner turned `switch` off; its settings row then became unreadable;
    setup said it needs attention; the owner followed the repair it printed; `nsf setup` again (its dry run first,
    which plans the same) keeps the switch off, says it is kept off as the owner set it, and exits 0. Before the fix
    setup turned research on its own on again: the repaired row held no record of the owner's off. The two switches
    of files in the console live in the instance settings, which no command can open once they cannot be read: setup
    says so, writes nothing and turns neither on (there is no printed command to follow)."""
    turn_off, row, reads = SWITCHES[switch]
    db = home / "ind.sqlite"
    assert setup(capsys, home)[0] in (0, 3)
    nsf(capsys, *turn_off, "--db", db) if turn_off[0] == "web" else by_hand(capsys, home, *turn_off[1:])
    nsf(capsys, "checkpoint", "create", "--db", db)          # the owner's archive, before the damage
    put_row(db, row, '{"trunc')
    code, report, _ = setup(capsys, home)
    assert code == 3 and raw_row(db, row) == '{"trunc'
    if row == "config":     # the instance settings: no nsf command opens a file whose settings cannot be read (every
        # one sweeps first, and the sweep reads them), so there is no command to follow; setup turns nothing on
        assert "No nsf command repairs" in step(report, "files")["detail"]
        assert step(setup(capsys, home, "--dry-run")[1], "files") == step(report, "files")
        return
    assert reads(db) is False
    db = follow_the_printed_repair(capsys, home, row, report)
    planned = setup(capsys, home, "--dry-run")[1]
    code, report, _ = setup(capsys, home)
    name = {"webcortex": "web", "webcortex.autonomy": "autonomy", "config": "files"}[row]
    assert reads(db) is False, (switch, step(report, name))
    assert "as you chose" in step(report, name)["detail"], step(report, name)
    # the dry run plans what the run then does (web access, setup's own switch, comes back on beside Pocket research)
    assert "as you chose" in step(planned, name)["detail"] and step(planned, name)["status"] in (
        step(report, name)["status"], "would do" if step(report, name)["status"] == "done" else None)
    assert code == 0, [s for s in report["steps"] if s["status"] == "needs attention"]


@pytest.mark.parametrize("damage", ['{"trunc', "[]", '"x"', "", "5", "[" * 5000])
def test_setup_starts_its_own_damaged_memory_note_again(capsys, home, damage):
    """Review 8 B: setup's own note of what it set up for memory (no other command writes it) cut short or replaced:
    one `nsf setup` (its dry run first, which writes nothing) starts it again, says so in one sentence and exits 0;
    the owner's memory settings rows are as they were. Before the fix setup refused to write over it and printed a
    repair that never touches it: needs attention for good."""
    from neuroscifi.inference import config as iconfig
    from neuroscifi.webcortex import semantic
    db = home / "ind.sqlite"
    setup(capsys, home)
    nsf(capsys, "web", "memory", "config", "--db", db, "--set", "floor=0.02")      # the owner's memory settings
    owners = {key: raw_row(db, key) for key in (semantic.META_KEY, iconfig.meta_key("embed"), iconfig.meta_key("rerank"))}
    put_row(db, setup_cli.MEMORY_SETUP_KEY, damage)
    code, planned, _ = setup(capsys, home, "--dry-run")
    assert raw_row(db, setup_cli.MEMORY_SETUP_KEY) == damage
    assert "would start it again" in step(planned, "memory")["detail"]
    code, report, _ = setup(capsys, home)
    assert code == 0 and "setup started it again" in step(report, "memory")["detail"], step(report, "memory")
    assert step(report, "memory")["status"] != "needs attention"
    note = raw_row(db, setup_cli.MEMORY_SETUP_KEY)      # started again: no note (the memory step wrote none), or one
    assert note is None or isinstance(json.loads(note), dict), note
    assert {key: raw_row(db, key) for key in owners} == owners
    assert setup(capsys, home)[0] == 0


def test_a_damaged_setup_record_is_written_again(capsys, home):
    """Review 8 B, the other thing only setup writes: its record (setup.json) cut short is read as no record and the
    next `nsf setup` writes it again (exit 0); there is no dead end there."""
    setup(capsys, home)
    record = setup_cli.setup_record_path()
    record.write_text('{"version": 2, "db"')
    code, report, _ = setup(capsys, home)
    assert code == 0 and json.loads(record.read_text())["version"] == 2


@pytest.mark.parametrize("switch, reads", [("enabled", lambda p: web_now(p)[0]),
                                           ("pocket_research", lambda p: web_now(p)[1]),
                                           ("autonomous", lambda p: web_now(p)[2])])
def test_the_restore_sentence_names_the_command_that_turns_each_switch_on(capsys, home, switch, reads):
    """Review 8 L1: the plain sentence for a switch a restore turned off names that switch's own command; running
    exactly that command turns the switch on (before: `nsf web config --enable` for all three, which leaves Pocket
    research and research on its own off)."""
    import shlex
    from neuroscifi.instance import checkpoints
    db = home / "ind.sqlite"
    setup(capsys, home)
    nsf(capsys, "web", "config", "--db", db, "--disable", "--no-pocket-research", "--no-autonomous")
    said = checkpoints.restored_off_said({"by": checkpoints.RESTORED_OFF_BY, "damaged": ["private_terms"]}, switch)
    command = shlex.split(said[said.rindex("(") + 1:said.rindex(", or the console")])
    if switch != "enabled":
        nsf(capsys, "web", "config", "--db", db, "--enable")
    nsf(capsys, *command[1:], "--db", db)
    assert reads(db) is True, (switch, command)


def test_off_as_the_owner_set_it_and_damaged_says_both_and_its_advice_works(capsys, home):
    """Review 8 L2: the owner turned web access off and a saved value is damaged too. Setup says both, the repair
    first and then how to turn it on; doing exactly that turns web access on (before: only "kept off as you set it;
    turn it on: nsf web config --enable", which left it off)."""
    db = home / "ind.sqlite"
    setup(capsys, home)
    nsf(capsys, "web", "config", "--db", db, "--disable")
    put_row(db, "webcortex", json.dumps(json.loads(raw_row(db, "webcortex")) | {"private_terms": "Okapi"}))
    detail = step(setup(capsys, home)[1], "web")["detail"]
    assert "as you chose, and the saved private_terms is damaged" in detail, detail
    assert detail.index("repair it first: nsf web config --set private_terms=") < detail.index("--enable")
    nsf(capsys, "web", "config", "--db", db, "--set", 'private_terms=["Okapi"]')
    nsf(capsys, "web", "config", "--db", db, "--enable")
    assert web_now(db)[0] is True


@pytest.mark.parametrize("value", ["yes", 0, None])
def test_setup_says_it_replaced_a_damaged_switch(capsys, home, value):
    """Review 8: a damaged saved `enabled` setup itself had set (its last change is setup's) is replaced with on, as
    accepted; the "done" sentence says it replaced a damaged value."""
    db = home / "ind.sqlite"
    setup(capsys, home)
    put_row(db, "webcortex", json.dumps(json.loads(raw_row(db, "webcortex")) | {"enabled": value}))
    detail = step(setup(capsys, home)[1], "web")["detail"]
    assert f"the saved enabled ({value!r}) was damaged; setup replaced it" in detail, detail
