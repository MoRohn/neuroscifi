"""The five-night tools before a run: the profile that is somebody's own is refused before it is opened, every missing
prerequisite is named, and arming prints commands only under the owner's recorded decision. Scratch folders throughout."""
import ast
from dataclasses import asdict
import json
import os
import re
from pathlib import Path
import shlex
import subprocess
import sys

import continual_livekit as kit
from continual_livekit import SEALED_AT, window
import pytest

from neuroscifi.acceptance.continual import live
from neuroscifi.instance import store
from neuroscifi.nervous import config as nervous_config
from neuroscifi.rest import config as rest_config
from neuroscifi.webcortex import autonomy, state

REPO = Path(__file__).resolve().parents[2]
TOOLS = REPO / "scripts" / "continual"
NAMES = ("preflight", "seal", "arm", "cycle_evidence", "verdict")
FOLDERS = ("XDG_CONFIG_HOME", "XDG_DATA_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME")


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    """A made-up account: the real one's home is not even looked at."""
    home = tmp_path / "home"
    (home / ".local/share/neuroscifi").mkdir(parents=True)
    monkeypatch.setenv("HOME", str(home))
    for name in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME", "XDG_CACHE_HOME"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(live, "homes", lambda: [str(home)])
    return home


@pytest.fixture
def tools(monkeypatch):
    """The five scripts as modules, imported as `python scripts/continual/X.py` would find them."""
    monkeypatch.syspath_prepend(str(TOOLS))
    held = {name: sys.modules.pop(name, None) for name in NAMES}
    yield {name: __import__(name) for name in NAMES}
    for name, module in held.items():
        sys.modules.pop(name, None)
        if module is not None:
            sys.modules[name] = module


# --- the account's own profile --------------------------------------------------------------------------------------

def _sealed_folders(tmp_path):
    """The registered folder of the main checkout and of any other one, however it is spelled."""
    repo = tmp_path / "repo"
    sealed = repo / live.SEALED
    sealed.mkdir(parents=True)
    (tmp_path / "away").mkdir()
    (tmp_path / "to-sealed").symlink_to(sealed)
    (tmp_path / "other/.omc").mkdir(parents=True)
    (tmp_path / "other/.omc/sealed").symlink_to(tmp_path / "away")          # the folder itself lies somewhere else
    return {"sealed": sealed / "confirm/manifest.json",
            "sealed of a worktree": repo / ".claude/worktrees/one" / live.SEALED / "study/x",
            "sealed capitals": repo / ".OMC/Sealed/Continual/x", "sealed linked": tmp_path / "to-sealed/study/x",
            "sealed through a link": tmp_path / "other" / live.SEALED / "x", "sealed itself": sealed}


def test_the_guarded_folder_is_the_registered_one_and_its_neighbours_are_free(tmp_path):
    text = (REPO / "docs/continual/PREREGISTRATION.md").read_text()
    assert f"`{live.SEALED}/study/` and `{live.SEALED}/confirm/` of the main checkout" in text
    for free in ("repo/.omc/sealed-notes/x", "repo/.omc/handoffs/x", "repo/sealed/continual/x"):
        assert live.guard(tmp_path / free) == tmp_path / free


def _spellings(home, tmp_path):
    own = home / ".local/share/neuroscifi/individual.sqlite"
    (tmp_path / "link.sqlite").symlink_to(own)
    (tmp_path / "folder").symlink_to(own.parent)
    (tmp_path / "chain").symlink_to(tmp_path / "folder")
    return {"plain": own, "link": tmp_path / "link.sqlite", "linked folder": tmp_path / "folder/individual.sqlite",
            "link to a link": tmp_path / "chain/individual.sqlite",
            "dots": f"{tmp_path}/folder/../neuroscifi/individual.sqlite",
            "dots from elsewhere": f"{home}/.config/../.local/share/neuroscifi/individual.sqlite",
            "slashes": str(own).replace("/", "//"), "tilde": "~/.local/share/neuroscifi/individual.sqlite",
            "capitals": str(own).replace("neuroscifi", "NeuroSciFi"), "relative": os.path.relpath(own),
            "through proc": f"/proc/self/root{own}", "another file there": own.with_name("other.sqlite"),
            "settings": home / ".config/neuroscifi/setup.json", "sealed elsewhere": home / ".local/share/continual-sealed/x",
            **_sealed_folders(tmp_path)}


SPELLINGS = ("plain", "link", "linked folder", "link to a link", "dots", "dots from elsewhere", "slashes", "tilde",
             "capitals", "relative", "through proc", "another file there", "settings", "sealed elsewhere", "sealed",
             "sealed of a worktree", "sealed capitals", "sealed linked", "sealed through a link", "sealed itself")
OPENED: list = []
_WATCHING: list = []


def _hook(event, args):
    if _WATCHING and event in ("open", "sqlite3.connect", "subprocess.Popen", "os.system", "os.exec", "os.posix_spawn"):
        OPENED.append((event, str(args[0]) if event != "subprocess.Popen" else str(args[1])))


sys.addaudithook(_hook)                 # (it cannot be taken away again: it listens only while a test watches)


@pytest.fixture
def opened():
    OPENED.clear()
    _WATCHING.append(True)
    yield OPENED
    _WATCHING.clear()


@pytest.mark.parametrize("name", SPELLINGS)
def test_the_accounts_own_profile_is_refused_before_it_is_opened(home, tmp_path, tools, opened, name):
    own = home / ".local/share/neuroscifi/individual.sqlite"
    own.write_bytes(b"not to be read")
    path = _spellings(home, tmp_path)[name]
    (tmp_path / "copies").mkdir()
    opened.clear()
    with pytest.raises(live.Refused, match="own profile"):
        live.guard(path)
    with pytest.raises(live.Refused, match="own profile"):
        live.take(path, tmp_path / "copies")
    for tool, more in (("preflight", []), ("seal", ["--schedule", str(tmp_path / "s"), "--out", str(tmp_path / "o")])):
        assert tools[tool].main(["--db", str(path), "--executable", str(tmp_path / "nsf"), *more]) == 2
    assert [o for o in opened if "neuroscifi" in o[1].casefold() and str(home).casefold() in o[1].casefold()] == []
    assert not [e for e, _ in opened if e == "sqlite3.connect"]
    own.read_bytes()
    assert [o for o in opened if o[1] == str(own)]                                  # the watch does see an open


def test_a_second_name_or_a_companion_of_the_own_profile_is_refused(home, tmp_path):
    own = home / ".local/share/neuroscifi/individual.sqlite"
    own.write_bytes(b"x")
    os.link(own, tmp_path / "hard.sqlite")
    with pytest.raises(live.Refused, match="second name"):
        live.guard(tmp_path / "hard.sqlite")
    (tmp_path / "test").mkdir()
    db = tmp_path / "test/test.sqlite"
    db.write_bytes(b"x")
    assert live.guard(db) == db
    for beside in ("test.sqlite-wal", "test.sqlite.worker", "test.inference.sqlite"):
        (tmp_path / "test" / beside).symlink_to(own)
        with pytest.raises(live.Refused, match="own profile"):
            live.take(db, tmp_path)
        (tmp_path / "test" / beside).unlink()


def test_the_homes_are_the_accounts_and_the_one_home_names(monkeypatch):
    monkeypatch.undo()
    import pwd
    monkeypatch.setenv("HOME", "/srv/made-up")
    assert live.homes() == [pwd.getpwuid(os.getuid()).pw_dir, "/srv/made-up"]


def test_evidence_goes_to_a_new_file_away_from_the_profile(home, tmp_path):
    db = tmp_path / "profile/test.sqlite"
    db.parent.mkdir()
    assert live.outside(tmp_path / "e.json", db) == tmp_path / "e.json"
    (tmp_path / "there.json").write_text("{}")
    for path in (db.parent / "e.json", tmp_path / "there.json", home / ".config/neuroscifi/e.json"):
        with pytest.raises(live.Refused):
            live.outside(path, db)


# --- each line, present, absent and unchecked -----------------------------------------------------------------------

HOST = {"os": "omarchy", "power": True, "stays_awake": True, "time_sync": True, "zone": "Etc/UTC", "linger": True,
        "free": 50 * 2**30, "sandbox": "/usr/bin/bwrap", "routed": True, "kernel": "7", "machine": "aarch64",
        "processors": 20, "memory": "1"}
SAID = {"sha256": "1" * 64, "recorded": "1" * 64, "frozen": "c" * 40, "sealed_set": "2" * 64}
SERVICE = {"package": "a" * 64, "unit_gap": "", "running_gap": "", "model": ("present", "m"), "decision_gap": ""}


@pytest.fixture
def ready(tmp_path, monkeypatch):
    """A scratch profile with everything the run needs in it."""
    run = kit.Run(tmp_path, monkeypatch)
    for n, place in enumerate(("/srv/a", "/srv/b", "/srv/c")):
        run.write("INSERT INTO nervous_grants(id, device, environment, scope_kind, scope_value, risk_max, origins, network, "
                  "live_session, budget, created_at, created_by) VALUES(?, 'home', 'files', 'path_prefix', ?, 'persistent', "
                  "'[\"cli\"]', 0, 0, '{\"tasks_per_day\":9,\"operations_per_day\":99,\"outward_per_day\":0}', ?, "
                  "'owner_cli')", f"ng_{n:032x}", place, SEALED_AT - 60)
        run.episode(n + 1, SEALED_AT - 3600, effect="3" * 16, place="4" * 16)
    kit.growthkit.skill(run.db, 5)
    run.write("DELETE FROM nervous_skills")
    run.write("INSERT INTO nervous_skills(id, lineage, version, state, reason, environment, env_class, intent_class, verbs, "
              "body, body_digest, support, origin_device, created_at, state_at, updated_at) VALUES(?, ?, 1, 'active', "
              "'validated', 'files', ?, ?, '[\"create\"]', '{\"steps\":[{},{}]}', ?, 3, 'home', 1, 1, 1)",
              kit.growthkit.skill_id(5), "5" * 16, "4" * 16, "3" * 16, "5" * 64)
    state.set_config(run.db, {"enabled": True, "autonomous": True}, SEALED_AT - 60)
    autonomy.record_switch(run.db, True, SEALED_AT - 60, by="owner:cli")
    with store.write(run.db):
        nervous_config.write_row(run.db, nervous_config.NervousConfig(night_operations=5, night_operations_cap=5),
                                 SEALED_AT - 60, by="owner_cli")
    yield run
    run.db.close()


def lines_of(run, *, host=(), build=(), said=(), service=()):
    lines, _ = live.preflight(HOST | dict(host), kit.BUILD | dict(build), SAID | dict(said), SERVICE | dict(service),
                              run.take(SEALED_AT), SEALED_AT)
    return {x.name: x for x in lines}


def test_with_everything_there_every_line_is_present(ready):
    lines = lines_of(ready)
    assert {n: x.says for n, x in lines.items() if x.state != "present"} == {} and len(lines) == 30


FACTS = [
    ("omarchy_host", {"host": {"os": "arch"}}, "absent"), ("power", {"host": {"power": False}}, "absent"),
    ("power", {"host": {"power": None}}, "unchecked"), ("stays_awake", {"host": {"stays_awake": None}}, "unchecked"),
    ("time_sync", {"host": {"time_sync": False}}, "absent"), ("time_sync", {"host": {"time_sync": None}}, "unchecked"),
    ("time_zone", {"host": {"zone": None}}, "absent"), ("runs_without_login", {"host": {"linger": False}}, "absent"),
    ("free_disk", {"host": {"free": 2**30}}, "absent"), ("sandbox", {"host": {"sandbox": None}}, "absent"),
    ("network", {"host": {"routed": False}}, "absent"), ("commit", {"build": {"commit": None}}, "absent"),
    ("clean_tree", {"build": {"clean": False}}, "absent"), ("registration", {"said": {"recorded": "0" * 64}}, "absent"),
    ("frozen_build", {"said": {"frozen": None}}, "absent"), ("frozen_build", {"build": {"frozen_same": False}}, "absent"),
    ("sealed_set", {"said": {"sealed_set": None}}, "absent"),
    ("installed_package", {"service": {"package": None}}, "absent"),
    ("installed_package", {"service": {"package": "b" * 64}}, "absent"),
    ("service_unit", {"service": {"unit_gap": "no unit"}}, "absent"),
    ("service_running", {"service": {"running_gap": "none"}}, "absent"),
    ("model_service", {"service": {"model": ("absent", "nothing answers")}}, "absent"),
    ("owner_decision", {"service": {"decision_gap": "no record"}}, "absent")]


@pytest.mark.parametrize("name, change, expected", FACTS)
def test_a_missing_fact_of_the_machine_is_named_by_its_own_line(ready, name, change, expected):
    lines = lines_of(ready, **change)
    assert {n: x.state for n, x in lines.items() if x.state != "present"} == {name: expected} and lines[name].says


def _sets(key, **fields):
    def change(run):
        (text,) = run.db.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone() or ("{}",)
        run.write("INSERT OR REPLACE INTO meta(key, value) VALUES(?, ?)", key, json.dumps(json.loads(text) | fields))
    return change


ROWS = [
    ("sleep_scheduled", _sets("sleep", enabled=False)), ("rest_settings", _sets("rest", scripted=False)),
    ("rest_settings", _sets("rest", trial_operations=0)), ("rest_settings", _sets("rest", v=1)),
    ("rest_settings", _sets("rest", v=3)), ("rest_settings", _sets("rest", gap_minutes=5)),
    ("night_look_outside", _sets("nervous", night_operations=0)),
    ("night_look_outside", _sets("nervous", night_operations_cap=4)),      # over the owner's own limit: read as damaged
    ("night_look_outside", lambda run: run.write("DELETE FROM meta WHERE key='nervous'")), ("nothing_paused", _sets("config", quiet=True)),
    ("nothing_paused", _sets("nervous", halted=True)),
    ("project_places", lambda run: run.write("UPDATE nervous_grants SET revoked_at=?, revoked_by='owner_cli' WHERE "
                                             "scope_value='/srv/c'", SEALED_AT)),
    ("home_evidence", lambda run: run.write("DELETE FROM nervous_episodes WHERE id=?", kit.growthkit.episode_id(1))),
    ("baseline_workflow", lambda run: run.write("DELETE FROM nervous_skills")),
    ("live_research", _sets("webcortex", autonomous=False)), ("live_research", _sets("webcortex.autonomy", record={}))]


@pytest.mark.parametrize("name, change", ROWS)
def test_a_missing_prerequisite_of_the_profile_is_named_by_its_own_line(ready, name, change):
    change(ready)
    lines = lines_of(ready)
    assert {n: x.state for n, x in lines.items() if x.state != "present"} == {name: "absent"} and lines[name].says


def test_a_night_without_an_exploration_limit_is_said_plainly_and_the_setting_stays(ready, tmp_path, tools, capsys):
    assert "is 5," in lines_of(ready)["night_look_outside"].says
    _sets("nervous", night_operations=0)(ready)
    before = ready.path.read_bytes(), ready.db.execute("SELECT * FROM meta ORDER BY key").fetchall()
    line = lines_of(ready)["night_look_outside"]
    assert line.state == "absent"
    for word in ("night_operations is 0", "during Sleep", "cycle 3", "D-C1"):
        assert word in line.says
    ready.beat(SEALED_AT)
    assert tools["preflight"].main(["--db", str(ready.path), "--executable", str(tmp_path / "nsf"),
                                    "--simulated-now", str(SEALED_AT)]) == 1
    said = capsys.readouterr().out
    assert "\nnot ready: " in said and "night_look_outside" in said.split("not ready: ")[1]
    assert (ready.path.read_bytes(), ready.db.execute("SELECT * FROM meta ORDER BY key").fetchall()) == before


# --- the two rows that the evaluator reads by its own statement of the product's rule ---------------------------------

REST = {"v": 2, "enabled": True, "idle": True, "mode": "adaptive", "gap_minutes": 30, "min_gap_minutes": 15, "observe": True,
        "scripted": True, "trial_operations": 400, "research_tasks": 2, "method_changes": True, "set_by": "owner:cli",
        "set_at": 1.0}
NERVOUS = json.loads(nervous_config.dump(nervous_config.NervousConfig(night_operations=5, night_operations_cap=9),
                                         by="owner_cli", at=1.0))
ODD = (None, True, False, 0, 1, -1, 2, 2.0, 3, 5, 9, 10, 14, 15, 30, 31, 200, 201, 720, 721, 2000, 2001, 1e400, 10**400, "",
       "5", "fixed", "x" * 65, "a\n", [], {})


def _texts(row):
    """The row with each field left out, and with each odd value in its place; and texts that are no row."""
    yield from (None, "", "nonsense", "[]", "null", "[" * 100_000, json.dumps(row), json.dumps(row | {"more": 1}),
                json.dumps(row)[:-1] + ', "%s": 1}' % next(iter(row)), json.dumps(row).encode())
    for name in row:
        yield json.dumps({k: v for k, v in row.items() if k != name})
        yield from (json.dumps(row | {name: odd}) for odd in ODD)


@pytest.mark.parametrize("change, expected", [
    ({}, {}), ({"v": 1}, {"method_changes": False}), ({"v": 3}, None), ({"v": True}, None), ({"gap_minutes": 14}, None),
    ({"enabled": 1}, None), ({"set_by": ""}, None), ({"more": 1}, None)])
def test_a_rest_row_reads_here_as_the_product_reads_it(change, expected):
    """`expected`: what differs from the row itself; None: the row is not used, and Rest is off."""
    text = json.dumps(REST | change)
    want = asdict(rest_config.RestConfig()) if expected is None else {
        k: v for k, v in (REST | expected).items() if k not in ("v", "set_by", "set_at")}
    assert live.rest_row(text) == want == asdict(rest_config.parse(text).config)


def test_the_two_readings_of_the_rest_row_never_part():
    texts = [*_texts(REST), *_texts(REST | {"v": 1})]
    assert [(str(t)[:300], live.rest_row(t)) for t in texts] == [
        (str(t)[:300], asdict(rest_config.parse(t).config)) for t in texts]
    assert len({json.dumps(live.rest_row(t)) for t in texts}) > 10      # (they are not all off)


def test_the_two_readings_of_the_nights_limit_never_part():
    assert set(NERVOUS) == set(live.NERVOUS_FIELDS) | {"set_by", "set_at"}
    judged = {"version", "night_operations", "night_operations_cap"}    # the rule stated here; of the rest, only their names
    texts = [t for t in _texts({k: v for k, v in NERVOUS.items() if k in judged})] + [
        json.dumps(NERVOUS | {name: odd}) for name in judged for odd in ODD] + [
        json.dumps({k: v for k, v in NERVOUS.items() if k != name}) for name in NERVOUS] + [json.dumps(NERVOUS | {"more": 1})]
    assert [live.night_limit(t) for t in texts] == [nervous_config.parse(t).config.night_operations for t in texts]
    assert {live.night_limit(t) for t in texts} >= {0, 1, 5, 9}


def test_grants_that_end_during_the_run_and_no_profile_at_all_are_gaps(ready, tmp_path):
    ready.write("DELETE FROM nervous_grants")
    lines = lines_of(ready)
    assert {n for n, x in lines.items() if x.state != "present"} == {"grants", "project_places"}
    lines, captured = live.preflight(HOST, kit.BUILD, SAID, SERVICE, None, SEALED_AT)
    assert {x.name for x in lines if x.state == "absent"} == {"profile_readable", *live.PROFILE_LINES}
    assert captured["windows"] == []


# --- where the facts come from --------------------------------------------------------------------------------------

def test_the_machines_facts_are_read_from_files(tmp_path):
    root = tmp_path / "root"
    nothing = live.host_facts(tmp_path / "p.sqlite", root)
    assert {k: nothing[k] for k in ("os", "power", "stays_awake", "time_sync", "zone", "linger", "routed")} == {
        "os": None, "power": None, "stays_awake": None, "time_sync": None, "zone": None, "linger": False, "routed": None}
    for name, text in {"etc/os-release": 'NAME="Omarchy"\nID=omarchy\nID_LIKE=arch\n', "proc/meminfo": "MemTotal: 9 kB\n",
                       "sys/class/power_supply/BAT0/type": "Battery\n", "sys/class/power_supply/AC/type": "Mains\n",
                       "sys/class/power_supply/AC/online": "1\n", "run/systemd/timesync/synchronized": "",
                       "proc/net/route": "Iface\tDestination\nwlan0\t00000000\n"}.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    (root / "etc/systemd/system").mkdir(parents=True)
    (root / "etc/systemd/system/sleep.target").symlink_to("/dev/null")
    (root / "etc/localtime").symlink_to("/usr/share/zoneinfo/Europe/Rome")
    there = live.host_facts(tmp_path / "p.sqlite", root)
    assert (there["os"], there["zone"], there["memory"]) == ("omarchy", "Europe/Rome", "9")
    assert there["power"] and there["stays_awake"] and there["time_sync"] and there["routed"] and there["free"] > 0
    (root / "sys/class/power_supply/AC/online").write_text("0\n")
    (root / "run/systemd/timesync/synchronized").unlink()
    on_battery = live.host_facts(tmp_path / "p.sqlite", root)
    assert on_battery["power"] is False and on_battery["time_sync"] is False


def test_the_registration_gives_its_commitments_only_in_its_addenda(tmp_path):
    ours = live.registration(REPO / "docs/continual")
    assert ours["sha256"] == ours["recorded"] and ours["sealed_set"] is None
    text = re.sub(r"^Frozen commit: .*\n", "", (REPO / "docs/continual/PREREGISTRATION.md").read_text(), flags=re.M)
    said = f"\nFrozen commit: {'c' * 40}\nLive run set sha256: {'2' * 64}\n"
    (tmp_path / "PREREGISTRATION.sha256").write_text("0" * 64 + "  PREREGISTRATION.md\n")
    for body, expected in ((text + said, ("c" * 40, "2" * 64)), (said + text, (None, None)), (text + said * 2, (None, None))):
        (tmp_path / "PREREGISTRATION.md").write_text(body)
        found = live.registration(tmp_path)
        assert (found["frozen"], found["sealed_set"]) == expected and found["sha256"] != found["recorded"]


def test_what_is_installed_and_running_is_read_not_run(home, tmp_path, tools):
    nsf, db = tmp_path / "venv/bin/nsf", tmp_path / "p.sqlite"
    package = tmp_path / "venv/lib/python3.12/site-packages/neuroscifi"
    nsf.parent.mkdir(parents=True)
    nsf.write_text("#!/bin/false\n")
    assert live.package_beside(nsf) is None                                         # an editable install
    package.mkdir(parents=True)
    (package / "__init__.py").write_text("")
    assert live.package_beside(nsf) == package
    same = tools["preflight"].build(REPO, nsf)
    assert same["package"] != same["installed"] and len(same["commit"]) == 40 and same["frozen_same"] is False

    beat = {"holder": "h:77:1:5", "at": 1000.0}
    assert "no worker" in live.running(None, 1000.0, nsf, db, tmp_path)
    assert "no worker" in live.running(beat, 1000.0 + live.FRESH + 1, nsf, db, tmp_path)
    assert "gone" in live.running(beat, 1001.0, nsf, db, tmp_path)
    (tmp_path / "proc/77").mkdir(parents=True)
    (tmp_path / "proc/77/cmdline").write_bytes(f"python\0{nsf}\0web\0work\0--db\0{db}\0".encode())
    assert live.running(beat, 1001.0, nsf, db, tmp_path) == ""
    assert "another" in live.running(beat, 1001.0, tmp_path / "other", db, tmp_path)

    unit, gap = tmp_path / "w.service", tools["preflight"].unit_gap
    assert "no unit" in gap(None, nsf, db) and "no unit" in gap(unit, nsf, db)
    text = f"[Service]\nExecStart={nsf} web work --db {db}\nRestart=on-failure\nUnsetEnvironment={' '.join(FOLDERS)}\n"
    for extra, holds in (("", False), (f"Environment=HOME={home}\n", False), (f"Environment=HOME={tmp_path}/apart\n", True)):
        unit.write_text(text + extra)
        assert (gap(unit, nsf, db) == "") is holds
    unit.write_text("[Service]\n")
    assert "Restart=on-failure" in gap(unit, nsf, db)


def test_a_unit_that_keeps_the_accounts_own_folders_is_a_gap(home, tmp_path, tools):
    """The service manager hands its own XDG folders to every unit: HOME alone gives the worker no home of its own."""
    nsf, db, unit = tmp_path / "venv/bin/nsf", tmp_path / "p.sqlite", tmp_path / "w.service"
    text = f"[Service]\nEnvironment=HOME={tmp_path}/apart\nExecStart={nsf} web work --db {db}\nRestart=on-failure\n"

    def gap(*lines):
        unit.write_text(text + "".join(f"{line}\n" for line in lines))
        return tools["preflight"].unit_gap(unit, nsf, db)
    every, apart = " ".join(FOLDERS), [f"Environment={name}={tmp_path}/apart/{name}" for name in FOLDERS]
    assert all(name in gap() for name in FOLDERS) and "UnsetEnvironment=" in gap()
    for lines in ([f"UnsetEnvironment={every}"], [f"UnsetEnvironment={every} NSF_DB"], apart,
                  [f"UnsetEnvironment={name}" for name in FOLDERS], [*apart[:2], f"UnsetEnvironment={' '.join(FOLDERS[2:])}"]):
        assert gap(*lines) == "", lines
    for n, name in enumerate(FOLDERS):
        others = [x for x in FOLDERS if x != name]
        rest = f"UnsetEnvironment={' '.join(others)}"
        for lines in ([rest], apart[:n] + apart[n + 1:], [rest, f"#UnsetEnvironment={name}"],
                      *([rest, f"Environment={name}={value}"] for value in (home, home / ".config", "%h/.config", ".config")),
                      [rest, apart[n], f"Environment={name}={home}/.config"]):
            said = gap(*lines)
            assert name in said and not any(x in said for x in others), lines
    assert all(name in gap(f"UnsetEnvironment={every}", "UnsetEnvironment=") for name in FOLDERS)    # (an empty one resets)


def test_only_a_model_on_this_machine_is_asked(tools, monkeypatch):
    asked = []

    class Opener:
        def open(self, url, timeout):
            asked.append(url)
            import io
            return io.BytesIO(b'{"data": [{"id": "local-model"}]}')
    module = tools["preflight"]
    monkeypatch.setattr(module.urllib.request, "build_opener", lambda *handlers: Opener())
    for url in ("", "https://example.org/v1", "http://192.168.1.9:80/v1"):
        assert module.model_service({"url": url})[0] == "absent"
    assert asked == []
    here = "http://127.0.0.1:8811/v1"
    assert module.model_service({"url": here}) == ("present", "local-model")
    assert module.model_service({"url": here, "name": "other"})[0] == "absent" and asked == [f"{here}/models"] * 2

    def fails(error):
        def open_(self, url, timeout):
            raise error
        monkeypatch.setattr(Opener, "open", open_)
        return module.model_service({"url": here})[0]
    assert fails(ConnectionRefusedError()) == "absent"
    assert fails(module.urllib.error.HTTPError(here, 401, "", {}, None)) == "unchecked"


# --- the tools from the outside ---------------------------------------------------------------------------------------

def test_a_rehearsal_through_the_five_tools_is_labelled_simulated_all_the_way(ready, tmp_path, tools, capsys):
    ready.beat(SEALED_AT)
    nsf, out = tmp_path / "nsf", tmp_path / "out"
    out.mkdir()
    common = ["--db", str(ready.path), "--executable", str(nsf), "--simulated-now", str(SEALED_AT)]
    assert tools["preflight"].main([*common, "--out", str(out / "lines.json")]) == 1
    said = capsys.readouterr().out
    assert "absent     sealed_set" in said and "absent     owner_decision" in said and "Nothing was installed" in said
    assert json.loads((out / "lines.json").read_text())["label"] == "simulated"
    (tmp_path / "s.json").write_bytes(kit.planned())
    assert tools["seal"].main([*common, "--schedule", str(tmp_path / "s.json"), "--out", str(out / "seal.json")]) == 0
    sealed = json.loads((out / "seal.json").read_text())
    assert sealed["label"] == "simulated" and "sealed_set" in sealed["absent"]
    assert sealed["windows"] == [list(window(n)) for n in range(1, 6)]
    read = ["--seal", str(out / "seal.json"), "--executable", str(nsf)]
    for n in (1, 2):
        ready.sleep(n)
        now = window(n)[1] + 60
        ready.beat(now)
        before = ["--previous", str(out / "c1.json")] if n == 2 else []
        code = tools["cycle_evidence"].main([*read, "--night", str(n), *before, "--simulated-now", str(now), "--out",
                                             str(out / f"c{n}.json")])
        assert (code, json.loads((out / f"c{n}.json").read_text())["label"]) == (0, "simulated")
    capsys.readouterr()
    assert tools["verdict"].main(["--seal", str(out / "seal.json"), "--cycles", str(out / "c1.json"), str(out / "c2.json"),
                                  "--out", str(out / "v.json")]) == 1
    said = capsys.readouterr().out
    assert "live run: incomplete (evidence_label_too_weak)" in said and "no evidence of a live run" in said
    assert json.loads((out / "v.json").read_text())["last_verified_checkpoint"] == "cycle 2"
    # a real seal is refused here: nothing of this is a live run
    real = ["--db", str(ready.path), "--executable", str(nsf), "--schedule", str(tmp_path / "s.json")]
    assert tools["seal"].main([*real, "--out", str(out / "real.json")]) == 2 and not (out / "real.json").exists()


# --- arming ---------------------------------------------------------------------------------------------------------

def _live_seal(now) -> dict:
    """A seal of the live form, made by hand to show what arming would print. It seals nothing."""
    windows = [[now + n * kit.DAY, now + n * kit.DAY + 7200] for n in range(1, 6)]
    entries = [{"id": "ask-1", "kind": "request", "at": now + kit.DAY + 9000, "sha256": "0" * 64},
               {"id": "restart", "kind": "restart", "at": windows[2][1] + 9000}]
    return live._signed({"label": "live", "profile": "/srv/five nights/test.sqlite", "windows": windows,
                         "schedule": entries, "unchecked": ["stays_awake"]})


def _decide(home, sealed, **change):
    path = home / ".config/neuroscifi-continual/D-C1.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"decision": "D-C1", "answer": "arm", "seal": sealed["sha256"], "live_research": True,
                                "by": "owner", "at": "2027-01-15"} | change))
    path.chmod(0o600)
    return path


@pytest.fixture
def arm(tmp_path, tools):
    seal = _live_seal(live.real_clock().now)

    def run(seal=seal, home=tmp_path / "apart"):
        (tmp_path / "seal.json").write_text(json.dumps(seal))
        return tools["arm"].main(["--seal", str(tmp_path / "seal.json"), "--executable", str(tmp_path / "nsf"), "--home",
                                  str(home), "--worker", "five.service", "--requests", str(tmp_path / "req"), "--evidence",
                                  str(tmp_path / "evidence")])
    return run, seal


def test_arm_refuses_without_the_owners_decision(home, tmp_path, arm, capsys):
    run, seal = arm

    def refused(words):
        code, said = run(), capsys.readouterr()
        assert code == 2 and said.out == "" and words in said.err, said
    refused("no recorded owner decision D-C1")
    for change, words in (({"answer": "wait"}, "does not say to arm"), ({"live_research": False}, "does not say to arm"),
                          ({"seal": "0" * 64}, "another seal"), ({"by": "agent"}, "form"), ({"note": "x"}, "form"),
                          ({"decision": "D-C2"}, "form")):
        _decide(home, seal, **change)
        refused(words)
    path = _decide(home, seal)
    path.chmod(0o622)
    refused("nobody else can write")
    path.rename(tmp_path / "elsewhere.json")
    path.symlink_to(tmp_path / "elsewhere.json")
    refused("plain file")


def test_arm_with_the_decision_prints_commands_and_executes_nothing(home, tmp_path, arm, opened, capsys):
    run, seal = arm
    _decide(home, seal)
    before = sorted(tmp_path.rglob("*"))
    opened.clear()
    assert run() == 0
    said = capsys.readouterr().out.splitlines()
    assert [e for e, _ in opened if e not in ("open",)] == []                       # no process, no database
    assert sorted(tmp_path.rglob("*")) == sorted({*before, tmp_path / "seal.json"})
    printed = [s for s in said if not s.startswith("#")]
    assert len(printed) == 7 and all(s.startswith("systemd-run --user --unit=nsf-five-nights-") for s in printed)
    assert sum("restart five.service" in s for s in printed) == 1 and "stays_awake" in said[0]
    assert "--previous" not in printed[2] and all("--previous" in s for s in printed[3:])


def test_every_request_that_arm_prints_runs_in_the_test_home_alone(home, tmp_path, arm, capsys):
    """Each printed request is started here with a stand-in for nsf, under a service manager that holds the owner's folders."""
    run, seal = arm
    body = {k: v for k, v in seal.items() if k != "sha256"}
    asks = [seal["schedule"][0] | {"id": f"ask-{n}"} for n in (1, 2, 3)]
    seal = live._signed(body | {"schedule": [*asks, seal["schedule"][1]]})
    _decide(home, seal)
    (tmp_path / "nsf").write_text('#!/bin/sh\nenv\nprintf "said %s\\n" "$@"\n')
    (tmp_path / "nsf").chmod(0o700)
    (tmp_path / "req").mkdir()
    assert run(seal) == 0
    requests = [shlex.split(s) for s in capsys.readouterr().out.splitlines() if "--unit=nsf-five-nights-ask-" in s]
    assert len(requests) == len(asks)
    owners = {name: f"{home}/own" for name in FOLDERS} | {"NSF_DB": f"{home}/own.sqlite", "HOME": str(home)}
    for entry, words in zip(asks, requests):
        (tmp_path / "req" / f"{entry['id']}.txt").write_text(f"Tidy the notes of {entry['id']}")
        done = subprocess.run(words[words.index("/usr/bin/env"):], env={"PATH": os.environ["PATH"]} | owners, check=True,
                              capture_output=True, text=True).stdout.splitlines()
        assert f"HOME={tmp_path / 'apart'}" in done and not [s for s in done if s.split("=")[0] in {*FOLDERS, "NSF_DB"}]
        assert [s for s in done if s.startswith("said ")] == [
            f"said {w}" for w in ("web", "ask", "--queue", "--db", seal["profile"], f"Tidy the notes of {entry['id']}")]


def test_arm_refuses_a_rehearsal_a_late_run_and_the_persons_own_home(home, arm, capsys):
    run, seal = arm
    body = {k: v for k, v in seal.items() if k != "sha256"}
    for changed, where, words in ((live._signed(body | {"label": "simulated"}), None, "rehearsal"),
                                  (_live_seal(live.real_clock().now - kit.DAY), None, "less than an hour"),
                                  (seal, home, "your own home")):
        _decide(home, changed)
        assert (run(changed, where) if where else run(changed)) == 2
        assert words in capsys.readouterr().err


# --- what the tools may do --------------------------------------------------------------------------------------------

def starts(source: str) -> set:
    """The modules and calls in a tool that could start something."""
    tree = ast.parse(source)
    named = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    named |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    calls = {f"os.{n.attr}" for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name)
             and n.value.id == "os" and n.attr.startswith(("exec", "spawn", "posix_spawn", "system", "popen", "fork"))}
    return (named & {"subprocess", "multiprocessing", "pty", "socket", "urllib", "ctypes", "asyncio"}) | calls


def test_no_tool_starts_anything_and_only_preflight_runs_git():
    found = {name: starts((TOOLS / f"{name}.py").read_text()) for name in NAMES}
    assert found == {"preflight": {"subprocess", "urllib"}, "seal": set(), "arm": set(), "cycle_evidence": set(),
                     "verdict": set()}
    assert starts((REPO / "src/neuroscifi/acceptance/continual/live.py").read_text()) == set()
    assert starts("import subprocess\nimport os\nos.system('x')") == {"subprocess", "os.system"}
    runs = [n for n in ast.walk(ast.parse((TOOLS / "preflight.py").read_text())) if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "subprocess"]
    assert len(runs) == 1 and runs[0].args[0].elts[0].value == "git"


def test_the_guide_names_every_line_reason_and_check():
    text = (REPO / "docs/continual/FIVE_NIGHTS.md").read_text()
    source = (REPO / "src/neuroscifi/acceptance/continual/live.py").read_text()
    lines, _ = live.preflight(HOST, kit.BUILD, SAID, SERVICE, None, SEALED_AT)
    reasons = {"unscheduled_request", "task_cancelled", "conversation", "voice_session", "manual_sleep", "sleep_command",
               "unplanned_cycle", "approval", "learning_overruled", "planted_skill", "settings_changed", "grants_changed",
               "another_profile", "missed_window", "cycle_cut_short", "build_changed", "machine_restarted", "clock_moved",
               "unscheduled_restart"}
    assert all(f'"{r}"' in source for r in reasons)
    checks = live.verdict(None)["checks"]
    missing = [w for w in (*(x.name for x in lines), *reasons, *checks) if f"`{w}`" not in text]
    assert missing == [] and "has not been run" in text
