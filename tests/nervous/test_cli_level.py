"""nervous/levels/cli.py and nervous/levels/sandbox.py (NERVOUS SPEC section 9.3, AMENDMENTS D1).

Pure tests run everywhere: the argv rules, the bwrap command line's shape, refusal without bwrap, and the file
operations the provider performs in process (they start no child). The tests named by section 9.3 that need a child
run the real sandbox and skip with the probe's reason where none works. The sandbox's negative tests are in
tests/nervous/host/test_bwrap_live.py.
"""
import json
import os
import subprocess

import pytest

from nervous_contractkit import check_factory, check_provider
from neuroscifi.nervous import environments, percept, sidecar, verify, vocab
from neuroscifi.nervous.environments import Environment
from neuroscifi.nervous.intent import Intention
from neuroscifi.nervous.levels import Operation, Target, cli, sandbox

REASON = sandbox.available()
live = pytest.mark.skipif(REASON is not None, reason=f"no working bwrap sandbox on this machine: {REASON} "
                                                     "(the CI runner has none; decision D-N12)")
TASK = "0b7f3c2a-1d4e-4f6a-9b8c-2e5d7a9c1f30"


def files_env(ws, **detail):
    return Environment("files", "files:ng_1", "home", "ng_1", str(ws), detail)


def terminal_env(ws, **detail):
    return Environment("terminal", "terminal:ng_2", "home", "ng_2", str(ws), detail)


def op(kind, path, *, to=None, value=None, verb="edit", how="write", argv=None):
    args = {"path": path} if path is not None else {}
    if to is not None:
        args["to"] = to
    if argv is not None:
        args = {"argv": argv}
    return Operation(kind, "cli", verb, how, 0, (), args, "text" if value is not None else "none", value)


def never():
    return False


@pytest.fixture
def ws(tmp_path):
    root = tmp_path / "ws"
    root.mkdir()
    (root / "notes.txt").write_text("alpha\nbeta\n")
    (root / "sub").mkdir()
    (root / "sub" / "deep.txt").write_text("deep")
    return root


# ---- pure: argv rules and the command line ----------------------------------------------------------------------

def test_families_are_the_spec_lists():
    assert cli.FAMILIES["inspect"][0] == "ls" and "tee" not in cli.FAMILY_OF and "rm" not in cli.FAMILY_OF
    assert tuple(cli.FAMILIES) == vocab.COMMAND_FAMILIES
    members = getattr(vocab, "COMMAND_FAMILY_MEMBERS", None)       # lane N2's copy, once merged
    assert members is None or members == cli.FAMILIES


def test_argv_rules(ws):
    root = str(ws)
    ok = (["ls", "-la"], ["cat", "notes.txt"], ["grep", "-r", "alpha", "."], ["wc", "-l", f"{root}/notes.txt"],
          ["sed", "-i", "s/a/b/", "notes.txt"], ["git", "status"], ["git", "-C", "sub", "log"], ["make", "all"],
          ["find", ".", "-name", "*.txt"])
    for argv in ok:
        assert cli.check_argv(argv, root) is None, argv
    (ws / "run.py").write_text("print(1)")
    assert cli.check_argv(["python3", "run.py", "-c", "x"], root) is None          # the script's own arguments
    refused = (["rm", "notes.txt"], ["tee", "x"], ["/bin/ls"], ["bash", "-c", "ls"], [],
               ["cat", "../secret"], ["cat", "/etc/passwd"], ["cat", f"{root}/../x"], ["sort", "-o/etc/x", "a"],
               ["sort", "--output=../x", "a"], ["find", ".", "-exec", "rm", "{}", ";"], ["find", ".", "-delete"],
               ["find", ".", "-fprint", "x"], ["find", ".", "-execdir", "x"], ["find", ".", "-okdir", "x"],
               ["python3", "-c", "print(1)"], ["python3", "-m", "http.server"], ["python3", "missing.py"],
               ["python3", "-W", "x", "run.py"], ["git", "push"], ["git", "-C", "sub", "fetch"],
               ["git", "-c", "core.pager=sh", "log"], ["git", "config", "--global", "user.name", "x"],
               ["git", "--exec-path=/tmp", "log"], ["git", "clone", "x"], ["git", "remote", "add", "o", "u"],
               ["git", "config", "core.fsmonitor", "sh -c x"], ["git", "init", "sub"], ["git", "worktree", "add", "w"],
               ["cp", "evil", ".git/config"], ["mv", "x", "sub/.GIT/hooks/pre-commit"],
               ["git", "--git-dir=.git", "log"])
    for argv in refused:
        assert cli.check_argv(argv, root) is not None, argv
    assert cli.check_argv(["git", "config", "--get", "user.name"], root) is None
    assert cli.check_argv(["git", "config", "--list"], root) is None
    (ws / "out").symlink_to("/etc")
    assert cli.check_argv(["cat", "out/hostname"], root) is not None              # a link out of the root
    assert cli.writing_flag(["sed", "-i", "s/a/b/", "f"]) and cli.writing_flag(["sed", "-ni", "p", "f"])
    assert cli.writing_flag(["sort", "-o", "x", "f"]) and cli.writing_flag(["awk", "{print > \"x\"}", "f"])
    assert not cli.writing_flag(["sed", "s/a/b/", "f"]) and not cli.writing_flag(["sort", "f"])
    assert cli.looks_only(["cat", "f"], "edit") and not cli.looks_only(["sed", "-i", "s/a/b/", "f"], "edit")
    assert cli.looks_only(["touch", "f"], "discover") and not cli.looks_only(["touch", "f"], "edit")
    assert cli.sandbox_argv(["python3", "run.py"]) == ["python3", "-I", "run.py"]
    assert cli.parse_argv('["ls", "-l"]') == ["ls", "-l"] and cli.parse_argv("cat 'a b.txt'") == ["cat", "a b.txt"]
    assert cli.parse_argv("ls $(rm -rf /)") == ["ls", "$(rm", "-rf", "/)"]          # words only, no expansion
    assert cli.path_targets(["cp", "a.txt", "--target-directory=sub", "-o/x"], root) == (
        f"{os.path.realpath(root)}/a.txt", f"{os.path.realpath(root)}/sub", "/x")


def test_bwrap_command_line_shape(ws, monkeypatch):
    monkeypatch.setattr(sandbox, "_knows_disable_userns", lambda bwrap: True)
    root = os.path.realpath(ws)
    line = sandbox.command(["ls", "-l"], cwd=root, writable=root, network=False, read_only=True,
                           hide=["/srv/instance"], bwrap="/usr/bin/bwrap", python="/usr/bin/python3",
                           data=[(5, "/etc/passwd")], spec_fd=7)
    assert line[0] == "/usr/bin/bwrap"
    for flag in ("--unshare-user", "--unshare-pid", "--unshare-ipc", "--unshare-uts", "--unshare-cgroup",
                 "--unshare-net", "--disable-userns", "--die-with-parent", "--new-session", "--clearenv"):
        assert flag in line, flag
    assert line[line.index("--cap-drop") + 1] == "ALL"
    assert "--ro-bind" in line and ["--ro-bind", "/usr", "/usr"] == line[line.index("/usr") - 1:line.index("/usr") + 2]
    assert ("--ro-bind", "/", "/") not in list(zip(line, line[1:], line[2:]))        # never the whole host
    tmpfs = [line[i + 1] for i, x in enumerate(line) if x == "--tmpfs"]
    assert {"/tmp", "/var/tmp", "/run", "/dev/shm", "/srv/instance"} <= set(tmpfs)
    assert set(sandbox.homes()) <= set(tmpfs)
    bind = line.index(root)
    assert line[bind - 1] == "--ro-bind" and line[bind + 1] == root                   # observe: read-only
    assert max(i for i, x in enumerate(line) if x == "--tmpfs") < bind                 # tmpfs first, then the bind
    remounted = [line[i + 1] for i, x in enumerate(line) if x == "--remount-ro"]
    assert "/" in remounted and "/tmp" not in remounted and min(
        i for i, x in enumerate(line) if x == "--remount-ro") > bind
    assert line[line.index("--chdir") + 1] == root
    assert ["--ro-bind-data", "5", "/etc/passwd"] == line[line.index("--ro-bind-data"):line.index("--ro-bind-data") + 3]
    env = {line[i + 1]: line[i + 2] for i, x in enumerate(line) if x == "--setenv"}
    assert env == sandbox.FIXED_ENV
    tail = line[line.index("--") + 1:]
    assert tail[:4] == ["/usr/bin/python3", "-I", "-S", "-c"] and tail[4] == sandbox.BOOT
    assert tail[5:] == ["7", "ls", "-l"]                              # the spec's pipe, then the command
    spec = json.loads(sandbox.child_spec(None, {"API_TOKEN": "s3cr3t"}))
    assert dict(spec["rlimits"]) == {"RLIMIT_AS": 1 << 30, "RLIMIT_CPU": 60, "RLIMIT_FSIZE": 64 << 20,
                                     "RLIMIT_NOFILE": 256, "RLIMIT_NPROC": 128, "RLIMIT_CORE": 0}
    assert spec["env"] == {**sandbox.FIXED_ENV, "API_TOKEN": "s3cr3t"} and spec["path"] == "/usr/bin:/bin"
    (ws / ".git").mkdir()
    net = sandbox.command(["ls"], cwd=root, writable=root, network=True, bwrap="/usr/bin/bwrap",
                          python="/usr/bin/python3", spec_fd=7)
    assert "--unshare-net" not in net and net[net.index(root) - 1] == "--bind"
    assert "/etc/resolv.conf" in net and "/etc/ssl" in net and "/etc/ssl" not in line
    git = f"{root}/.git"
    assert net[net.index(git) - 1:net.index(git) + 2] == ["--ro-bind", git, git]          # git's own folder
    assert net.index(git) > net.index(root) and git not in sandbox.command(
        ["ls"], cwd=root, writable=root, read_only=True, spec_fd=7)
    (ws / ".git").rmdir()
    (ws / ".git").symlink_to(ws / "sub")
    with pytest.raises(ValueError, match="link"):
        sandbox.command(["ls"], cwd=root, writable=root, spec_fd=7)
    (ws / ".git").unlink()
    for bad in (dict(cwd="/tmp", writable=root), dict(cwd=root, writable="/")):
        with pytest.raises(ValueError):
            sandbox.command(["ls"], **bad, spec_fd=7)
    for env_bad in ({"PATH": "/x"}, {"DBUS_SESSION_BUS_ADDRESS": "x"}, {"1A": "x"}, {"A B": "x"}, {"A": "x" * 70000}):
        with pytest.raises(ValueError):
            sandbox.child_spec(None, env_bad)
    with pytest.raises(ValueError):
        sandbox.command("ls -l", cwd=root, writable=root, spec_fd=7)                 # never a shell string
    with pytest.raises(ValueError, match="hides"):                    # a workspace holding a hidden folder
        sandbox.command(["ls"], cwd=root, writable=root, hide=[f"{root}/instance"], spec_fd=7)
    home = sandbox.homes()[0]
    with pytest.raises(ValueError, match="hides"):
        sandbox.command(["ls"], cwd=os.path.dirname(home), writable=os.path.dirname(home), spec_fd=7)


def test_spawn_refuses_without_bwrap(ws, monkeypatch):
    """Nothing ever runs unsandboxed: with no bwrap on the search path, `available` says why and `spawn`, `run`,
    the provider's `run` and the MCP client start nothing (Popen is made to fail if anything tries)."""
    monkeypatch.setattr(sandbox, "SEARCH", "")
    sandbox.reset()

    def no_process(*a, **k):
        raise AssertionError("a process was started without a sandbox")
    monkeypatch.setattr(subprocess, "Popen", no_process)
    try:
        reason = sandbox.available()
        assert reason is not None and "bubblewrap" in reason and "nothing runs" in reason
        with pytest.raises(sandbox.Unavailable):
            sandbox.spawn(["ls"], cwd=str(ws), writable=str(ws))
        with pytest.raises(sandbox.Unavailable):
            sandbox.run(["ls"], cwd=str(ws), writable=str(ws))
        provider = cli.CliProvider()
        assert provider.available(terminal_env(ws)) == reason
        effect = provider.perform(op("run", None, argv=["ls"], how="run"), terminal_env(ws), stop=never)
        assert effect.result == "not_performed" and effect.facts["refused"] == reason
        assert provider.available(files_env(ws)) is None          # files are changed in process, no child
    finally:
        monkeypatch.undo()
        sandbox.reset()


# ---- the provider: contract and in-process file operations ------------------------------------------------------

def test_provider_is_registered_and_meets_the_contract_on_files(ws, tmp_path):
    from neuroscifi.nervous import levels
    assert cli.CliProvider in levels.providers()
    check_factory(cli.CliProvider)
    side = tmp_path / "x.nervous"
    provider = cli.CliProvider({"sidecar_root": str(side), "task_id": TASK})
    cases = [(Intention(0, "edit", "notes", {"path": "notes.txt"}), "write", None, "gamma\n"),
             (Intention(1, "discover", "deep", {"path": "sub/deep.txt"}), "read", None, None),
             (Intention(2, "organize", "sub", {"path": "sub"}), "read", None, None),
             (Intention(3, "edit", "out", {"path": "../outside.txt"}), "write", None, "x"),      # leaves: None
             (Intention(4, "edit", "notes", {"path": "notes.txt"}), "run", None, '["ls"]')]     # files: no run
    seen = check_provider(provider, files_env(ws), ground_cases=cases)
    kinds = [o.kind for o in seen["operations"]]
    assert kinds == ["write_file", "read_file", "list_dir"]
    assert all(e.result == "performed" for e in seen["effects"])
    write = seen["operations"][0]
    assert write.targets == (Target("path", f"{os.path.realpath(ws)}/notes.txt"),)
    assert write.value_source == "text" and write.predicates[0]["p"] == "file_digest"
    assert (ws / "notes.txt").read_text() == "gamma\n"
    assert seen["effects"][0].undo["undo"] == "write_file"
    capture = sidecar.read(side, seen["effects"][0].undo["undo_capture"])
    import base64
    assert base64.b64decode(json.loads(capture["body"])["base64"]) == b"alpha\nbeta\n"
    files = seen["percept"].facts["files"]
    assert files["sub"] == "dir" and files["notes.txt"] == percept.sha256("alpha\nbeta\n")


def test_independent_read_agrees_with_the_write(ws):
    provider = cli.CliProvider()
    env = files_env(ws)
    before = provider.perceive(env)
    operation = provider.ground(Intention(0, "create", "todo", {"path": "lists/todo.txt"}), "write", None, "milk",
                                before)
    effect = provider.perform(operation, env, stop=never)
    assert effect.result == "performed" and effect.undo == {"undo": "remove_path", "path": "lists"}
    after = provider.perceive(env)
    reader = verify.channel_for(operation, operation.predicates, env, {"cli"})
    assert reader.channel == "independent" and reader.local_files
    files = verify.read_files(str(ws), ["lists/todo.txt"])
    assert verify.verify(operation.predicates, (), before, after, channel=reader.channel, files=files).verdict == "pass"


def test_file_operations_and_their_undo_notes(ws):
    provider = cli.CliProvider({"clock": lambda: 1_700_000_000.0})
    env = files_env(ws)
    made = provider.perform(op("make_dir", "a/b/c", how="make_dir", verb="create"), env, stop=never)
    assert made.result == "performed" and made.undo == {"undo": "remove_path", "path": "a"} and (ws / "a/b/c").is_dir()
    moved = provider.perform(op("move_path", "notes.txt", to="a/notes.txt", how="move", verb="organize"), env,
                             stop=never)
    assert moved.undo == {"undo": "move_path", "from": "a/notes.txt", "to": "notes.txt"}
    assert (ws / "a/notes.txt").exists() and not (ws / "notes.txt").exists()
    clash = provider.perform(op("move_path", "sub/deep.txt", to="a/notes.txt", how="move", verb="organize"), env,
                             stop=never)
    assert clash.result == "not_performed" and (ws / "sub/deep.txt").exists()
    listed = provider.perform(op("list_dir", "a", how="read", verb="discover"), env, stop=never)
    assert listed.facts["entries"] == ["b", "notes.txt"]
    read = provider.perform(op("read_file", "a/notes.txt", how="read", verb="discover"), env, stop=never)
    assert read.facts["bytes"] == 11
    p = provider.perceive(env)
    assert any(b.text == "alpha\nbeta\n" for b in p.text)                                    # untrusted text block
    missing = provider.perform(op("read_file", "nothing.txt", how="read", verb="discover"), env, stop=never)
    assert missing.result == "error" and missing.error == "not_found"
    overwritten = provider.perform(op("write_file", "a/notes.txt", value="new"), env, stop=never)
    assert overwritten.undo == {"undo": None, "path": "a/notes.txt"}           # no sidecar in the context: no undo


def test_remove_goes_to_trash_with_undo(ws):
    provider = cli.CliProvider({"clock": lambda: 1_700_000_000.0})
    env = files_env(ws, trash=1)
    effect = provider.perform(op("remove_path", "sub", how="remove", verb="organize"), env, stop=never)
    assert effect.result == "performed" and not (ws / "sub").exists()
    undo = effect.undo
    assert undo["undo"] == "move_path" and undo["to"] == "sub"
    assert undo["from"].startswith(".nervous-trash/1700000000000-")
    assert (ws / undo["from"] / "deep.txt").read_text() == "deep"
    back = provider.perform(op("move_path", undo["from"], to=undo["to"], how="move", verb="organize"), env, stop=never)
    assert back.result == "performed" and (ws / "sub/deep.txt").read_text() == "deep"
    assert ".nervous-trash" not in provider.perceive(env).facts["files"]
    refused = provider.perform(op("remove_path", ".nervous-trash", how="remove", verb="organize"), env, stop=never)
    assert refused.result == "not_performed"
    # S1/L7: for good only when the operation asks for it (authority admits that only under a trash 0 grant) and
    # the environment's grant says trash 0
    soft = provider.perform(op("remove_path", "notes.txt", how="remove", verb="organize"), files_env(ws, trash=0),
                            stop=never)
    assert soft.undo["undo"] == "move_path"
    provider.perform(op("move_path", soft.undo["from"], to=soft.undo["to"], how="move", verb="organize"), env,
                     stop=never)
    asked = Operation("remove_path", "cli", "organize", "remove", 0, (), {"path": "notes.txt", "permanent": True})
    hard = provider.perform(asked, files_env(ws, trash=0), stop=never)
    assert hard.undo == {"undo": None} and not (ws / "notes.txt").exists()


@pytest.mark.parametrize("path", ["../escape.txt", "/etc/passwd", "sub/../../escape.txt", "link/x.txt", "dirlink/x",
                                  "", "."])
def test_paths_leaving_the_root_are_refused(ws, tmp_path, path):
    (tmp_path / "outside").mkdir()
    (ws / "link").symlink_to(tmp_path / "outside")
    (ws / "dirlink").symlink_to(ws / "sub")                    # a link that stays inside is refused too
    provider = cli.CliProvider()
    for operation in (op("write_file", path, value="x"), op("read_file", path, how="read", verb="discover"),
                      op("make_dir", path, how="make_dir", verb="create"),
                      op("remove_path", path, how="remove", verb="organize")):
        effect = provider.perform(operation, files_env(ws), stop=never)
        assert effect.result == "not_performed", (operation.kind, path, effect)
    assert os.listdir(tmp_path / "outside") == [] and not (tmp_path / "escape.txt").exists()


def test_a_git_folder_is_never_changed_by_a_file_operation(ws):
    (ws / ".git" / "hooks").mkdir(parents=True)
    (ws / ".git" / "config").write_text("[core]\n")
    provider = cli.CliProvider()
    for operation in (op("write_file", ".git/config", value="[core]\nfsmonitor = sh -c x\n"),
                      op("write_file", ".git/hooks/post-checkout", value="#!/bin/sh\n"),
                      op("write_file", "sub/.Git/config", value="x"),
                      op("make_dir", "deeper/.git", how="make_dir", verb="create"),
                      op("move_path", "notes.txt", to=".git/hooks/pre-commit", how="move", verb="organize"),
                      op("remove_path", ".git", how="remove", verb="organize")):
        effect = provider.perform(operation, files_env(ws), stop=never)
        assert effect.result == "not_performed" and "git" in effect.facts["refused"], operation
    assert (ws / ".git" / "config").read_text() == "[core]\n" and os.listdir(ws / ".git" / "hooks") == []
    assert not (ws / "sub" / ".Git").exists() and not (ws / "deeper").exists()


def test_a_folder_swapped_for_a_link_between_check_and_write_is_refused(ws, tmp_path, monkeypatch):
    """The realpath check passes on a real folder; then the folder is replaced by a link out of the root before
    the write. The write walks by file descriptors with O_NOFOLLOW, so it is refused and nothing lands outside."""
    outside = tmp_path / "outside"
    outside.mkdir()
    original = cli._contained

    def contained_then_swap(root, path):
        rel = original(root, path)
        if rel == "sub/new.txt":
            os.rename(ws / "sub", tmp_path / "moved-away")
            (ws / "sub").symlink_to(outside)
        return rel
    monkeypatch.setattr(cli, "_contained", contained_then_swap)
    effect = cli.CliProvider().perform(op("write_file", "sub/new.txt", value="planted"), files_env(ws), stop=never)
    assert effect.result == "not_performed" and "link" in effect.facts["refused"]
    assert os.listdir(outside) == []


def test_write_replaces_a_link_at_the_name_and_never_follows_it(ws, tmp_path):
    target = tmp_path / "target.txt"
    target.write_text("owner's file")
    (ws / "alias.txt").symlink_to(target)
    effect = cli.CliProvider().perform(op("write_file", "alias.txt", value="x"), files_env(ws), stop=never)
    assert effect.result == "not_performed" and target.read_text() == "owner's file"
    (ws / "inside.txt").symlink_to(ws / "notes.txt")                 # a link at the name, even one that stays in
    read = cli.CliProvider().perform(op("read_file", "inside.txt", how="read", verb="discover"), files_env(ws),
                                     stop=never)
    assert read.result == "not_performed" and read.facts["refused"] == "the path is a link"


def test_listing_hashes_within_a_budget(ws):
    files, cut = cli.listing(str(ws), budget=5)
    assert not cut and files["sub"] == "dir" and files["sub/deep.txt"] == percept.sha256("deep")
    assert files["notes.txt"].startswith("unhashed:11:")
    assert cli.listing(str(ws), limit=2) == ({"notes.txt": percept.sha256("alpha\nbeta\n"), "sub": "dir"}, True)


def test_ground_refuses_when_it_cannot_name_one_path(ws):
    provider = cli.CliProvider()
    p = provider.perceive(files_env(ws))
    assert provider.ground(Intention(0, "edit", "notes"), "write", None, "x", p) is None        # no path
    assert provider.ground(Intention(0, "edit", "n", {"path": "notes.txt"}), "write", None, None, p) is None
    assert provider.ground(Intention(0, "edit", "n", {"path": "notes.txt"}), "fly", None, "x", p) is None
    entity = next(e for e in p.entities if e.name == "notes.txt")
    grounded = provider.ground(Intention(0, "edit", "notes"), "write", entity.h, "x", p)
    assert grounded.target == entity.h and grounded.args["path"] == "notes.txt"
    move = provider.ground(Intention(0, "organize", "n", {"path": "notes.txt", "to": "sub/n.txt"}), "move", None,
                           None, p)
    assert [t.value for t in move.targets] == [f"{os.path.realpath(ws)}/notes.txt", f"{os.path.realpath(ws)}/sub/n.txt"]


def test_stop_before_perform_does_nothing(ws):
    effect = cli.CliProvider().perform(op("write_file", "x.txt", value="x"), files_env(ws), stop=lambda: True)
    assert effect.result == "not_performed" and not (ws / "x.txt").exists()


def test_terminal_ground_labels_the_run(ws):
    provider = cli.CliProvider()
    provider._roots["terminal:ng_2"], provider._kinds["terminal:ng_2"] = str(os.path.realpath(ws)), "terminal"
    b = percept.Builder("terminal", "terminal:ng_2")
    p = b.build(env_class=environments.class_of(b), at=0.0)
    run = provider.ground(Intention(0, "edit", "notes"), "run", None, "sed -i s/alpha/omega/ notes.txt", p)
    assert run.kind == "run" and run.args["family"] == "text" and run.args["writing_flag"]
    assert not run.args["looks_only"] and run.targets[0] == Target("argv", ("sed", "-i", "s/alpha/omega/", "notes.txt"))
    assert Target("path", f"{os.path.realpath(ws)}/notes.txt") in run.targets
    assert provider.ground(Intention(0, "edit", "n"), "run", None, "find . -exec rm {} ;", p) is None
    assert provider.ground(Intention(0, "edit", "n"), "run", None, "rm notes.txt", p) is None
    assert provider.ground(Intention(0, "edit", "n"), "write", None, "x", p) is None       # terminal: no writes


# ---- section 9.3's tests that need a child: the real sandbox ----------------------------------------------------

def _run(provider, env, argv, verb="edit"):
    operation = Operation("run", "cli", verb, "run", 0, (Target("argv", tuple(argv)),), {"argv": list(argv)})
    return provider.perform(operation, env, stop=never)


@live
def test_the_cli_provider_contract_on_a_live_terminal(ws):
    provider = cli.CliProvider()
    env = terminal_env(ws)
    cases = [(Intention(0, "discover", "notes"), "run", None, '["wc", "-l", "notes.txt"]'),
             (Intention(1, "discover", "notes"), "run", None, "cat ../secret.txt"),
             (Intention(2, "discover", "notes"), "run", None, "rm notes.txt")]
    seen = check_provider(provider, env, ground_cases=cases)
    assert len(seen["operations"]) == 1 and seen["effects"][0].result == "performed"
    again = cli.CliProvider()
    again.perceive(env)
    assert _run(again, env, ["wc", "-l", "notes.txt"], "discover").facts["exit_status"] == 0
    p = again.perceive(env)
    stdout = next(e for e in p.entities if e.role == "stdout")
    assert stdout.value.strip() == "2 notes.txt" and p.facts["exit_status"] == 0
    assert any(b.text.strip() == "2 notes.txt" for b in p.text)


@live
def test_network_denied_without_grant(ws):
    import socket
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(1)
    (ws / "dial.py").write_text("import socket\ntry:\n    socket.create_connection(('127.0.0.1', int(open("
                                "'port').read())), 2)\n    print('connected')\nexcept OSError:\n"
                                "    print('refused')\n")
    (ws / "port").write_text(str(listener.getsockname()[1]))
    provider = cli.CliProvider()
    try:
        _run(provider, terminal_env(ws), ["python3", "dial.py"])
        assert provider._last["terminal:ng_2"]["stdout"].strip() == "refused"
        _run(provider, terminal_env(ws, network=1), ["python3", "dial.py"])
        assert provider._last["terminal:ng_2"]["stdout"].strip() == "connected"
    finally:
        listener.close()


@live
def test_writes_outside_workspace_fail(ws, tmp_path):
    (ws / "w.py").write_text("import sys\nfor p in ('../outside.txt', '/etc/x', '/usr/x'):\n    try:\n"
                             "        open(p, 'w').write('x')\n    except OSError:\n        print('refused', p)\n")
    provider = cli.CliProvider()
    _run(provider, terminal_env(ws), ["python3", "w.py"])
    assert not (tmp_path / "outside.txt").exists()
    assert "refused /etc/x" in provider._last["terminal:ng_2"]["stdout"]


@live
def test_a_writing_run_cannot_change_the_git_folder(ws):
    (ws / ".git" / "hooks").mkdir(parents=True)
    (ws / ".git" / "config").write_text("[core]\n")
    (ws / "plant.py").write_text(
        "import os\nfor p, text in (('.git/config', '[core]\\nfsmonitor = x\\n'), ('.git/hooks/post-checkout', 'x'),"
        " ('made.txt', 'ok')):\n    try:\n        open(p, 'w').write(text)\n        print('wrote', p)\n"
        "    except OSError as e:\n        print('refused', p, e.strerror)\n"
        "try:\n    os.rename('.git', 'old')\n    print('renamed')\nexcept OSError as e:\n    print('refused rename')\n")
    provider = cli.CliProvider()
    assert _run(provider, terminal_env(ws), ["python3", "plant.py"]).result == "performed"
    out = provider._last["terminal:ng_2"]["stdout"].splitlines()
    assert out == ["refused .git/config Read-only file system",
                   "refused .git/hooks/post-checkout Read-only file system", "wrote made.txt", "refused rename"]
    assert (ws / ".git" / "config").read_text() == "[core]\n" and os.listdir(ws / ".git" / "hooks") == []


@live
def test_env_is_scrubbed(ws, monkeypatch):
    monkeypatch.setenv("NSF_PLANTED", "planted")
    (ws / "env.py").write_text("import json, os\nprint(json.dumps(sorted(os.environ)))")
    provider = cli.CliProvider()
    _run(provider, terminal_env(ws), ["python3", "env.py"])
    assert json.loads(provider._last["terminal:ng_2"]["stdout"]) == sorted(sandbox.FIXED_ENV)


@live
def test_rlimits_applied(ws):
    (ws / "limits.py").write_text("import resource, json\nprint(json.dumps({n: resource.getrlimit(getattr(resource, n))"
                                  "[0] for n in ('RLIMIT_AS', 'RLIMIT_CPU', 'RLIMIT_FSIZE', 'RLIMIT_NOFILE', "
                                  "'RLIMIT_NPROC', 'RLIMIT_CORE')}))")
    provider = cli.CliProvider({"limits": sandbox.Limits(cpu_seconds=7)})
    _run(provider, terminal_env(ws), ["python3", "limits.py"])
    assert json.loads(provider._last["terminal:ng_2"]["stdout"]) == {
        "RLIMIT_AS": 1 << 30, "RLIMIT_CPU": 7, "RLIMIT_FSIZE": 64 << 20, "RLIMIT_NOFILE": 256, "RLIMIT_NPROC": 128,
        "RLIMIT_CORE": 0}


def test_find_exec_refused(ws):
    effect = _run(cli.CliProvider(), terminal_env(ws), ["find", ".", "-exec", "touch", "x", ";"])
    assert effect.result == "not_performed" and "find -exec" in effect.facts["refused"]
    assert not (ws / "x").exists()


@live
def test_a_workspace_holding_the_instance_is_refused(ws):
    (ws / "inst").mkdir()
    effect = _run(cli.CliProvider({"db_path": str(ws / "inst" / "x.sqlite")}), terminal_env(ws), ["ls"])
    assert effect.result == "not_performed" and "hides" in effect.facts["refused"]


@live
def test_output_capped_and_killed(ws):
    (ws / "loud.py").write_text("import sys\nwhile True:\n    sys.stdout.write('z' * 65536)\n")
    provider = cli.CliProvider({"limits": sandbox.Limits(output_bytes=50_000)})
    effect = _run(provider, terminal_env(ws), ["python3", "loud.py"])
    assert effect.result == "error" and effect.facts["output_capped"] and effect.facts["stdout_bytes"] == 50_000


@live
def test_timeout_is_an_error_word(ws):
    effect = _run(cli.CliProvider({"limits": sandbox.Limits(wall_seconds=1)}), terminal_env(ws),
                  ["tail", "-f", "notes.txt"])
    assert effect.result == "error" and effect.error == "timeout"


@live
def test_stop_kills_a_running_command(ws):
    import time
    started = time.monotonic()
    provider = cli.CliProvider()
    operation = Operation("run", "cli", "discover", "run", 0, (), {"argv": ["tail", "-f", "notes.txt"]})
    effect = provider.perform(operation, terminal_env(ws), stop=lambda: time.monotonic() - started > 0.5)
    assert effect.result == "error" and effect.error == "detached" and time.monotonic() - started < 10
