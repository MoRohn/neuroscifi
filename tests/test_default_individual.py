"""Which individual an `nsf` command uses when --db names none (store.default_db_path): $NSF_DB, else the one `nsf
setup` made (its record's), else ./neuroscifi.sqlite in the current folder. The owner's trap of 2026-12-11: `nsf llm
config` after `nsf setup` looked for ./neuroscifi.sqlite and said "No instance at neuroscifi.sqlite".

And the guard: no test reads the owner's own setup record (~/.config/neuroscifi/setup.json) or reaches the individual
it names. tests/conftest.py points XDG_CONFIG_HOME at a folder of the test run; the last two tests fail if a test, or
a process a test starts, would read the owner's record."""
import argparse
import json
import os
from pathlib import Path
import pwd
import subprocess
import sys

import pytest

from neuroscifi import cli, setup_cli
from neuroscifi.inference import config as iconfig
from neuroscifi.instance import store

OWNERS_RECORD = Path(pwd.getpwuid(os.getuid()).pw_dir) / ".config" / "neuroscifi" / "setup.json"


@pytest.fixture
def place(tmp_path, monkeypatch):
    """A config home of this test, no $NSF_DB, and an empty current folder."""
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.delenv("NSF_DB", raising=False)
    work = tmp_path / "work"
    work.mkdir()
    monkeypatch.chdir(work)
    return tmp_path


def write_record(place, db, *, mode=0o600, **extra):
    path = place / "config" / "neuroscifi" / "setup.json"
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    path.write_text(json.dumps({"version": 2, "db": str(db), "services": [], **extra}))
    path.chmod(mode)
    return path


def test_without_a_record_or_nsf_db_it_is_the_current_folders(place):
    assert store.default_db_path() == Path("neuroscifi.sqlite")
    assert store.resolve_db(argparse.Namespace(db=None)) == Path("neuroscifi.sqlite")


def test_the_order_is_db_then_nsf_db_then_the_record(place, monkeypatch):
    write_record(place, place / "made-by-setup.sqlite")
    assert store.default_db_path() == place / "made-by-setup.sqlite"
    monkeypatch.setenv("NSF_DB", str(place / "from-env.sqlite"))
    assert store.default_db_path() == place / "from-env.sqlite"
    assert store.resolve_db(argparse.Namespace(db=place / "given.sqlite")) == place / "given.sqlite"
    monkeypatch.setenv("NSF_DB", "")                                   # empty: not set
    assert store.default_db_path() == place / "made-by-setup.sqlite"


@pytest.mark.parametrize("problem", ["writable by others", "no db", "another version", "not json"])
def test_a_record_that_is_not_used_leaves_the_current_folders(place, problem):
    if problem == "writable by others":
        write_record(place, place / "x.sqlite", mode=0o620)
    elif problem == "no db":
        write_record(place, "")
    elif problem == "another version":
        write_record(place, place / "x.sqlite", version=7)
    else:
        write_record(place, place / "x.sqlite").write_text("{not json")
    assert store.default_db_path() == Path("neuroscifi.sqlite")


def test_nsf_llm_config_after_setup_finds_the_individual_setup_made(place, capsys):
    """The owner's step 3 of 2026-12-11, without --db, after `nsf setup`."""
    db = place / "data" / "individual.sqlite"
    db.parent.mkdir()
    store.create(db, 1.0).close()
    write_record(place, db)
    assert cli.main(["llm", "config", "--provider", "vision", "--url", "http://127.0.0.1:8826/v1", "--model",
                     "holo-3.1-9b"]) == 0
    capsys.readouterr()
    conn = store.open_existing(db)
    try:
        assert iconfig.get_config(conn, "vision").base_url == "http://127.0.0.1:8826/v1"
    finally:
        conn.close()
    assert not (place / "work" / "neuroscifi.sqlite").exists()


def test_without_a_record_a_command_still_names_the_current_folders_file(place, capsys):
    assert cli.main(["llm", "status"]) != 0
    assert "No instance at neuroscifi.sqlite" in capsys.readouterr().err


def test_the_help_of_db_says_the_order(capsys):
    with pytest.raises(SystemExit):
        cli.main(["llm", "status", "--help"])
    help_text = " ".join(capsys.readouterr().out.split())
    assert "(default $NSF_DB, else the one nsf setup made, else ./neuroscifi.sqlite)" in help_text


# ---- no test reads the owner's setup record ------------------------------------------------------------------------
def test_the_test_run_never_points_at_the_owners_record(tmp_path_factory):
    path = setup_cli.setup_record_path()
    assert path != OWNERS_RECORD
    assert path.is_relative_to(tmp_path_factory.getbasetemp()), path


def test_a_process_a_test_starts_never_reads_the_owners_record():
    """In a child process with this test's environment, an audit hook stops the process if anything opens the
    owner's record; the default individual is then asked for, which reads the setup record."""
    probe = (
        "import sys\n"
        f"OWNERS = {str(OWNERS_RECORD)!r}\n"
        "def hook(event, args):\n"
        "    if event == 'open' and args and str(args[0]) == OWNERS:\n"
        "        raise SystemExit('the owner\\'s setup record was opened: ' + OWNERS)\n"
        "sys.addaudithook(hook)\n"
        "from neuroscifi.instance import store\n"
        "print(store.default_db_path())\n")
    env = {name: value for name, value in os.environ.items() if name != "NSF_DB"}      # so the record is asked
    done = subprocess.run([sys.executable, "-c", probe], capture_output=True, text=True, timeout=60, env=env)
    assert done.returncode == 0, done.stderr
    assert done.stdout.strip() == "neuroscifi.sqlite", done.stdout
