"""The `cli` level: command families, terminal and files percepts (NERVOUS SPEC section 9.3, AMENDMENTS A4, D1).

One provider, `CliProvider`, serves the `terminal` and `files` environments. It never decides permission (that is
`authority.decide`); it exposes what the authority needs (typed targets, the command family, whether a writing flag
is present) and it is safe by construction when called directly:

- `run` (terminal only): argv[0] is a bare name of one family of FAMILIES (`rm` and `tee` are in none: removal is
  `remove_path`), and `check_argv` holds: every path-like argument resolves under the environment's root by the
  realpath rule the grant uses (`environments.within`); `find` refuses -exec, -execdir, -ok, -okdir, -delete and
  -fprint*/-fls; `python3` refuses -c and -m and every option but a few flags, needs a script file under the root
  as its first other argument, and runs with -I; `git` refuses -c, --exec-path, --config-env and the subcommands of
  GIT_REFUSED and GIT_MADE, and `config` unless it only reads; no path argument lies in a `.git` folder. The argv
  the model composed is checked again in `perform`, and the command runs only through `sandbox.run`: the root is
  the only host folder the child sees (read-only when the run can only look: verb `discover`/`verify`, or families
  `inspect`/`text` without a writing flag), the network follows `env.detail["network"]` (the chosen grant's bit,
  which the runner copies there), and the instance directory and
  `<stem>.nervous/` (named by the context) are hidden. There is no shell. A writing flag (`sed -i`, `sort -o`, `awk`
  with `>` in its program) only raises the label (`args["writing_flag"]`); the mount namespace is the control.
- `read_file`, `list_dir`, `write_file`, `make_dir`, `move_path`, `remove_path` are performed in this process, not by
  a child. A path is first held to the realpath rule (`_contained`), then reached from a file descriptor of the root,
  one component at a time, each opened with O_NOFOLLOW (a path in a `.git` folder is refused: git obeys that
  folder's config and hooks later, outside the sandbox): a symbolic link anywhere on the way (also one swapped in
  between the check and the use) refuses the operation, and nothing outside the root is read or written. A write goes
  to a new temporary file in the same folder and is renamed over the name (a link at the name is replaced, never
  followed). Rollback notes (SPEC 6.3) are the effect's `undo`: a new file or folder `{"undo": "remove_path"}`; a file
  written over `{"undo": "write_file", "undo_capture": <capture id>}` with the previous content kept as a sidecar
  capture (`sidecar.write`), or `{"undo": null}` when it could not be kept; a move its inverse; a removal moves the
  path to `<root>/.nervous-trash/<instant>/` with the inverse move as its note, unless BOTH the operation says
  `permanent: true` (authority admits that only under a grant whose own detail says `trash: 0`, classified
  `irreversible`) and the environment's detail says `trash = 0`: then it is removed for good and the note is
  `{"undo": null}`. `ground` asks for `permanent` where the environment's grant says `trash = 0`.
- The trash, exactly (lane N18): the folder TRASH inside the granted folder (`<root>/.nervous-trash`). Each removal is
  one new entry `.nervous-trash/<instant>/<original path>`: <instant> is the milliseconds since the epoch, `-` and 6
  random hex digits (never reused), <original path> the removed path relative to the root, its folders kept (a file
  `a/b.txt` removed lands at `.nervous-trash/<instant>/a/b.txt`, a folder with everything in it). So every entry
  records where it came from, in its own path and in the effect's undo note `{"undo": "move_path", "from": <entry>,
  "to": <original path>}`, which the loop keeps in the task's result (`action.undo`) and the report says in words;
  restoring is that move. The trash is left out of the files percept and is never the target of an operation (a
  removal of it is refused). The evaluator's checkers read the same layout (acceptance/nervous/checkers/files.py).
- The trash's owner commands (lane N21: `nsf nervous trash list|restore|empty`, nervous/cli.py) use the functions
  below, the one implementation of the layout (`to_trash` is the level's own removal): `trash_entries(root,
  recorded=None)` lists each entry with its original path, `trash_restore(root, entry, recorded=None)` moves one entry
  back to its original path (refused when something is there now: never overwritten), `trash_due(root, older_than,
  now)` names the entries older than `older_than` seconds and `trash_empty(root, names)` deletes those for good. The
  original path is the one the task's undo note recorded (`recorded`: entry name -> [(to, from, task id)], read by the
  command from the stored results), held to N18's rule (`from` is `.nervous-trash/<entry>/<to>`, `to` inside the
  folder and outside the trash, and the entry holds that path alone); without a record, the entry's own path (its one
  chain of single folders down to a file, a link, an empty folder or a folder of several things). Everything is
  reached from a file descriptor of the folder with O_NOFOLLOW: a link planted in the trash (the trash folder itself,
  an entry, a folder on the way) is never followed; one is listed as a link, never restored through, and emptying
  removes the link alone. `trash_empty` is the only code of the product that deletes the trash for good: only the
  owner's command at a terminal calls it (tests/nervous/test_trash_commands.py scans for its callers), never a task,
  the model, a skill or the mesh.
- The terminal percept: entities `stdout`, `stderr` (the first 2000 characters, redacted) and `status` (the exit
  code); stdout and stderr also as untrusted text blocks (at most TEXT_BLOCKS of 2000 characters each; the rest goes
  to the sidecar, redacted with the context's `secrets` as the percept is); facts `exit_status` and `cwd`; and the
  files of the root as `file`/`folder` entities. The files percept: facts `files` (relative path -> sha256 of the
  content, `dir` for a folder, `link` for a link, which is never followed) and the same entities; the text of the
  last `read_file` as untrusted text blocks.
- `ground` is deterministic and refuses (None) when it cannot name exactly one path or a valid argv. Values: a text
  value becomes `value_source="text"`; the runner may resolve another source and put the text in `args["content"]`.

The context (the runner's services, a dict or an object) may name `sidecar_root` and `task_id` (captures),
`hide` (folders the sandbox covers), `secrets` (values redacted from percepts), `clock`, and `limits`
(`sandbox.Limits`).
"""

from __future__ import annotations

import base64
import errno
import hashlib
import json
import os
import re
import secrets as _secrets
import shlex
import shutil
import stat
import types
import time

from .. import environments, hygiene, percept as pc, sidecar, vocab
from . import Effect, Operation, Target, sandbox

FAMILIES = vocab.COMMAND_FAMILY_MEMBERS      # one table: authority matches a command-family grant with the same one
FAMILY_OF = {name: family for family, names in FAMILIES.items() for name in names}
LOOKING = ("inspect", "text")
FIND_REFUSED = ("-exec", "-execdir", "-ok", "-okdir", "-delete", "-fls")
PYTHON_FLAGS = ("-B", "-u", "-O", "-OO", "-I", "-s", "-E", "-S", "-q", "-b", "-bb")
GIT_REFUSED = ("push", "fetch", "pull", "clone", "remote", "submodule", "ls-remote", "send-email", "daemon",
               "credential", "upload-pack", "receive-pack")
GIT_VALUED = ("-C", "--git-dir", "--work-tree", "--namespace")
GIT_MADE = ("init", "worktree")            # they make a git folder, whose config git would later obey
GIT_CONFIG_READS = ("--get", "--get-all", "--get-regexp", "--list", "-l")
TRASH = ".nervous-trash"
TRASH_ENTRY = re.compile(r"(\d{1,16})-[0-9a-f]{6}")     # <milliseconds since the epoch>-<6 random hex digits>
TEXT_BLOCKS = 8
READ_MAX = 2 << 20
HASH_MAX = 64 << 20
HASH_BUDGET = 256 << 20                   # bytes hashed per listing at most
FILE_ENTITIES = 397                       # 400 entities with stdout, stderr and status
FILE_OPS = ("read_file", "list_dir", "write_file", "make_dir", "move_path", "remove_path")
HOW_KIND = {"read": None, "write": "write_file", "make_dir": "make_dir", "move": "move_path",
            "remove": "remove_path", "run": "run", "toggle": "write_file"}
# decision O-9: a file's permissions, set by how "toggle"; the steps table's closed list of operations has no word of
# its own for it, so it is a write_file whose args say `change` (and no content): `_write_file` hands it to `_set_mode`
COUNTS = ("lines", "lines_with", "occurrences", "files")     # decision O-9: what code counts for a typed count


def count_text(text: str, what: str, needle: str | None) -> int | None:
    """Decision O-9: lines, lines holding `needle`, or occurrences of `needle` in a file's text; None otherwise."""
    if what == "lines":
        return len(text.splitlines())
    if not needle:
        return None
    if what == "lines_with":
        return sum(needle in line for line in text.splitlines())
    return text.count(needle) if what == "occurrences" else None


MODE_CHANGES = ("executable", "not_executable", "read_only", "writable")      # decision O-9, for the owner only


def new_mode(old: int, change: str) -> int:
    """Decision O-9: a file's permission bits after `change` (MODE_CHANGES; KeyError for any other): executable adds x
    where r is, not executable takes every x, read-only takes every w, writable adds the owner's w. Never setuid,
    setgid or sticky (those bits go), never a w for others that was not there."""
    old &= 0o777
    return {"executable": old | 0o100 | (old & 0o044) >> 2, "not_executable": old & ~0o111,
            "read_only": old & ~0o222, "writable": old | 0o200}[change]
_RDONLY = os.O_RDONLY | os.O_CLOEXEC
_NOFOLLOW_DIR = _RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
_NOFOLLOW_FILE = _RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK


class Refused(ValueError):
    """The provider refuses an operation it was handed (a path outside the root, a link, a refused argument)."""


def _ctx(context, name, default=None):
    if context is None:
        return default
    if isinstance(context, dict):
        return context.get(name, default)
    return getattr(context, name, default)


# ---- argv rules ------------------------------------------------------------------------------------------------

def family(argv) -> str | None:
    return FAMILY_OF.get(argv[0]) if argv else None


def _path_candidates(argv) -> list[str]:
    """Every argument that can name a file: non-option arguments, the value after `=` of an option, and the
    attached value of a short option that looks like a path (`-o/x`, `-o../x`)."""
    out = []
    for arg in argv[1:]:
        if not arg:
            continue
        if not arg.startswith("-") or arg == "-":
            if arg != "-":
                out.append(arg)
        elif "=" in arg:
            out.append(arg.split("=", 1)[1])
        elif not arg.startswith("--") and len(arg) > 2:
            # Day 1 (ACT-04): in a cluster (`-zo/abs/x`) the value may follow any run of option letters
            out += [arg[i:] for i in range(2, len(arg)) if arg[1:i].isalpha() and ("/" in arg[i:]
                                                                                 or arg[i:].startswith("."))]
    return [p for p in out if p]


def path_targets(argv, root: str) -> tuple[str, ...]:
    """The absolute paths of the path-like arguments (relative ones taken from the root), for the scope check."""
    base = os.path.realpath(root)
    return tuple(dict.fromkeys(os.path.normpath(p if os.path.isabs(p) else os.path.join(base, p))
                               for p in _path_candidates(argv)))


def writing_flag(argv) -> bool:
    """A flag of section 6.3's closed list: it only raises the label."""
    name, rest = argv[0], argv[1:]
    if name == "sed":
        return any(a == "--in-place" or a.startswith("--in-place=") or (a.startswith("-") and not a.startswith("--")
                                                                        and "i" in a[1:]) for a in rest)
    if name == "sort":
        return any(a == "--output" or a.startswith("--output=") or a.startswith("-o") for a in rest)
    if name == "awk":
        return any(">" in a for a in rest if not a.startswith("-"))
    return False


def looks_only(argv, verb: str) -> bool:
    """True when the run can only look: the workspace is bound read-only (verb discover/verify, or a looking family
    without a writing flag)."""
    return verb in ("discover", "verify") or (family(argv) in LOOKING and not writing_flag(argv))


def _python_script(argv) -> int | None:
    for i, arg in enumerate(argv[1:], 1):
        if arg.startswith("-"):
            if arg not in PYTHON_FLAGS:
                return None
            continue
        return i
    return None


SCRIPT_SHELLS = ("sh", "bash")      # decision O-9: a folder that runs what is asked runs its own scripts with these


def script_argv(argv, root: str) -> list:
    """Decision O-9: a script of the folder as a person names it ("hello.sh", "./hello.sh", "sh hello.sh", "count.py")
    as the argv that runs it, ["sh" or "bash", script, ...] or ["python3", script, ...] (by its first line, else its
    ending); any other argv as it is."""
    first, rest = argv[0], list(argv[1:])
    if first in ("python", "python3") and rest and rest[0].endswith(".py"):     # "run count.py with python"
        first, rest = rest[0], rest[1:]
    elif first in SCRIPT_SHELLS and rest and not rest[0].startswith("-"):
        first, rest = rest[0], rest[1:]
    elif first in FAMILY_OF:
        return list(argv)
    base = os.path.realpath(root)
    full = os.path.normpath(os.path.join(base, first))
    if not environments.within(root, full) or os.path.islink(full) or not os.path.isfile(full):
        return list(argv)
    with open(full, "rb") as f:
        head = f.readline(200).rstrip()
    rel = os.path.relpath(full, base)
    if argv[0] in SCRIPT_SHELLS:                        # the shell the request names
        return [argv[0], rel, *rest]
    if head.startswith(b"#!"):
        word = head.split(b"/")[-1].split()
        word = word[-1] if word and word[0] == b"env" else word[0] if word else b""
        shell = {b"sh": "sh", b"bash": "bash", b"python3": "python3", b"python": "python3"}.get(word)
        return [shell, rel, *rest] if shell else list(argv)
    if first.endswith((".sh", ".py")):
        return ["python3" if first.endswith(".py") else "sh", rel, *rest]
    return list(argv)


def check_argv(argv, root: str, scripts: bool = False) -> str | None:
    """The reason the argv is refused, or None. With `scripts` (a folder that runs what is asked, decision O-9) a
    script shell runs one script file of the folder and nothing else."""
    if not isinstance(argv, (list, tuple)) or not argv or any(not isinstance(a, str) or "\0" in a for a in argv):
        return "the command is a list of words"
    if "/" in argv[0] or (argv[0] not in FAMILY_OF and not (scripts and argv[0] in SCRIPT_SHELLS)):
        return f"{argv[0][:40]!r} is in no command family"
    if argv[0] in SCRIPT_SHELLS:
        script = argv[1] if len(argv) > 1 else "-"
        full = os.path.join(os.path.realpath(root), script)
        if script.startswith("-") or not environments.within(root, full) or os.path.islink(full) \
                or not os.path.isfile(full):
            return f"{argv[0]} runs a script file of the folder, with no option"
    for path in _path_candidates(argv):
        if not environments.within(root, path):
            return f"the argument {path[:80]!r} leaves the workspace"
        if _in_git_folder(path):
            return "a git folder is changed only by git itself"
    name, rest = argv[0], list(argv[1:])
    if name == "find":
        for arg in rest:
            if arg in FIND_REFUSED or arg.startswith("-fprint"):
                return f"find {arg} is refused"
    if name == "python3":
        index = _python_script(argv)
        if index is None:
            if any(a.startswith(("-c", "-m")) for a in rest):
                return "python3 -c and -m are refused"
            return "python3 runs a script file of the workspace, with no other option"
        script = argv[index]
        full = script if os.path.isabs(script) else os.path.join(os.path.realpath(root), script)
        if not environments.within(root, full) or not os.path.isfile(full) or os.path.islink(full):
            return "python3 runs a script file of the workspace"
    if name == "git":
        skip = False
        sub = None
        for arg in rest:
            if skip:
                skip = False
                continue
            if arg in ("-c", "--exec-path", "--config-env") or arg.startswith(("--exec-path=", "--config-env=")) \
                    or (arg.startswith("-c") and not arg.startswith("--")):
                return f"git {arg.split('=')[0]} is refused"
            if arg in GIT_VALUED:
                skip = True
                continue
            if not arg.startswith("-"):
                sub = arg
                break
        if sub in GIT_REFUSED or sub in GIT_MADE:
            return f"git {sub} is refused"
        if sub == "config" and not any(a in GIT_CONFIG_READS for a in rest):
            return "git config only reads (--get, --list)"
    return None


def sandbox_argv(argv) -> list[str]:
    """The argv that runs: python3 always gets -I."""
    argv = list(argv)
    if argv[0] == "python3":
        argv.insert(1, "-I")
    return argv


def parse_argv(value: str) -> list[str] | None:
    """A JSON array of strings, or words split as a POSIX shell would split them (no expansion of any kind)."""
    if not isinstance(value, str) or not value.strip():
        return None
    text = value.strip()
    if text.startswith("["):
        try:
            argv = json.loads(text)
        except ValueError:
            return None
        return argv if isinstance(argv, list) and argv and all(isinstance(a, str) for a in argv) else None
    try:
        argv = shlex.split(text)
    except ValueError:
        return None
    return argv or None


# ---- confined file access ----------------------------------------------------------------------------------------

def _in_git_folder(path: str) -> bool:
    return any(part.lower() == ".git" for part in path.replace("\\", "/").split("/"))


def _contained(root: str, path: str) -> str:
    """The path relative to the root, after the realpath rule; Refused when it leaves the root, names the root or
    lies in a git folder (whose config and hooks git would later run on your machine, outside the sandbox)."""
    base = os.path.realpath(root)
    full = path if os.path.isabs(path) else os.path.join(base, path)
    if not environments.within(base, full):
        raise Refused("the path leaves the workspace")
    if _in_git_folder(os.path.relpath(os.path.normpath(full), base)):
        raise Refused("a git folder is changed only by git itself")
    rel = os.path.relpath(os.path.normpath(full), base)
    if rel == "." or rel.startswith(".."):
        raise Refused("the path names the workspace itself or leaves it")
    return rel


def _parts(rel: str) -> list[str]:
    parts = rel.split("/")
    if any(p in ("", ".", "..") for p in parts):
        raise Refused("a path component is empty, '.' or '..'")
    return parts


def _open_root(root: str) -> int:
    return os.open(os.path.realpath(root), _RDONLY | os.O_DIRECTORY)


def _walk_to(fd: int, parts, *, create: bool = False) -> tuple[int, list[str]]:
    """Descends from `fd` through `parts` (each with O_NOFOLLOW); returns the last folder's fd and the folders it
    made. The caller's fd is not closed."""
    made = []
    current = os.dup(fd)
    try:
        for part in parts:
            try:
                nxt = os.open(part, _NOFOLLOW_DIR, dir_fd=current)
            except FileNotFoundError:
                if not create:
                    raise
                os.mkdir(part, 0o755, dir_fd=current)
                made.append(part)
                nxt = os.open(part, _NOFOLLOW_DIR, dir_fd=current)
            os.close(current)
            current = nxt
    except OSError as error:
        os.close(current)
        if error.errno in (errno.ELOOP, errno.ENOTDIR):  # a link or a file on the way
            raise Refused("a link or a file lies on the way to the path") from None
        raise
    return current, made


def _fits(top: int, parts) -> None:
    """Raises the system's own error for a name longer than the file system holds, before any folder is made for it."""
    for name in parts:
        _lstat(top, name)


def _parent(root: str, rel: str, *, create: bool = False) -> tuple[int, str, list[str]]:
    parts = _parts(rel)
    top = _open_root(root)
    try:
        if create:
            _fits(top, parts)
        fd, made = _walk_to(top, parts[:-1], create=create)
    finally:
        os.close(top)
    return fd, parts[-1], made


def _lstat(fd: int, name: str):
    try:
        return os.stat(name, dir_fd=fd, follow_symlinks=False)
    except FileNotFoundError:
        return None


def _read_at(fd: int, name: str, limit: int) -> tuple[bytes, int]:
    handle = os.open(name, _NOFOLLOW_FILE, dir_fd=fd)
    try:
        info = os.fstat(handle)
        if not stat.S_ISREG(info.st_mode):
            raise Refused("not a regular file")
        chunks, size = [], 0
        while size < limit:
            chunk = os.read(handle, min(1 << 16, limit - size))
            if not chunk:
                break
            chunks.append(chunk)
            size += len(chunk)
        return b"".join(chunks), info.st_size
    finally:
        os.close(handle)


def _hash_at(fd: int, name: str) -> str:
    handle = os.open(name, _NOFOLLOW_FILE, dir_fd=fd)
    try:
        info = os.fstat(handle)
        if not stat.S_ISREG(info.st_mode):
            return "special"
        if info.st_size > HASH_MAX:
            return f"large:{info.st_size}"
        digest, left = hashlib.sha256(), info.st_size          # never past the size seen: a growing file ends
        while left > 0:
            chunk = os.read(handle, min(1 << 16, left))
            if not chunk:
                break
            digest.update(chunk)
            left -= len(chunk)
        return digest.hexdigest()
    finally:
        os.close(handle)


def duplicates(root: str, files: dict) -> list:
    """Decision O-9: the groups of files with the same content (listing's sha256; a file it did not hash is left out),
    each oldest first by modification time, then by name."""
    groups: dict = {}
    for rel, digest in files.items():
        if digest not in ("dir", "link") and not str(digest).startswith("unhashed:"):
            groups.setdefault(digest, []).append(rel)
    base = os.path.realpath(root)

    def age(rel):
        try:
            return os.lstat(os.path.join(base, rel)).st_mtime, rel
        except OSError:
            return float("inf"), rel
    return [sorted(g, key=age) for g in sorted(groups.values(), key=min) if len(g) > 1]


def listing(root: str, limit: int = pc.MAX_FILES, budget: int = HASH_BUDGET) -> tuple[dict, bool]:
    """relative path -> sha256 (`dir` for a folder, `link` for a link, never followed), at most `limit` entries;
    the trash folder is left out. Walks by file descriptors (os.fwalk), so a link swapped in is never followed. Files
    are hashed while `budget` bytes last; past it a file's entry is `unhashed:<size>:<mtime ns>`."""
    out, cut = {}, False
    base = os.path.realpath(root)
    for folder, dirs, files, dfd in os.fwalk(base, follow_symlinks=False):
        rel_dir = os.path.relpath(folder, base)
        if rel_dir == ".":
            dirs[:] = [d for d in dirs if d != TRASH]
        dirs.sort()
        for name in sorted(dirs + files):
            if len(out) >= limit:
                cut = True
                dirs[:] = []
                break
            rel = name if rel_dir == "." else f"{rel_dir}/{name}"
            info = _lstat(dfd, name)
            if info is None:
                continue
            if stat.S_ISLNK(info.st_mode):
                out[rel] = "link"
            elif stat.S_ISDIR(info.st_mode):
                out[rel] = "dir"
            elif info.st_size > budget:
                out[rel] = f"unhashed:{info.st_size}:{info.st_mtime_ns}"
            else:
                budget -= info.st_size
                try:
                    out[rel] = _hash_at(dfd, name)
                except OSError:
                    out[rel] = "unreadable"
        if cut:
            break
    return out, cut


def _move_at(root: str, rel_from: str, rel_to: str) -> None:
    """Move `rel_from` to `rel_to` inside `root` (both relative), each reached by file descriptors with O_NOFOLLOW;
    the destination's folders are made; Refused when something already exists at the destination."""
    src, src_name, _ = _parent(root, rel_from)
    try:
        if _lstat(src, src_name) is None:
            raise FileNotFoundError(rel_from)
        dst, dst_name, _ = _parent(root, rel_to, create=True)
        try:
            if _lstat(dst, dst_name) is not None:
                raise Refused("something already exists at the destination")
            os.rename(src_name, dst_name, src_dir_fd=src, dst_dir_fd=dst)
        finally:
            os.close(dst)
    finally:
        os.close(src)


# ---- the trash (lane N18's layout; lane N21's owner commands) -------------------------------------------------------

TRASH_PROBLEMS = {"absent": "it is not in the trash", "not_a_folder": "it is a link or a file, not an entry",
                  "empty": "it is empty", "several": "it holds several things, not one removed path",
                  "records_disagree": "the records of the tasks disagree about where it came from",
                  "record_mismatch": "the record of the task and the trash disagree",
                  "outside": "the recorded original path leaves the folder", "unreadable": "it could not be read",
                  "not_an_entry": "it is no trash entry"}


def _in_trash(rel: str) -> bool:
    return rel == TRASH or rel.startswith(TRASH + "/")


def to_trash(root: str, rel: str, now: float) -> str:
    """Move `rel` (relative to the folder `root`, already held to the realpath rule) to a new entry of the trash,
    `.nervous-trash/<instant>/<rel>`; returns that path, relative to the folder."""
    trash_rel = f"{TRASH}/{int(now * 1000)}-{_secrets.token_hex(3)}/{rel}"
    _move_at(root, rel, trash_rel)
    return trash_rel


def _trash_fd(root: str) -> int | None:
    """A descriptor of the folder's trash, None when there is none; Refused when the trash is a link or no folder."""
    top = _open_root(root)
    try:
        return os.open(TRASH, _NOFOLLOW_DIR, dir_fd=top)
    except FileNotFoundError:
        return None
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.ENOTDIR):
            raise Refused("the trash of this folder is a link or a file, so it is never read") from None
        raise
    finally:
        os.close(top)


def _kind(info) -> str:
    if stat.S_ISLNK(info.st_mode):
        return "link"
    if stat.S_ISDIR(info.st_mode):
        return "folder"
    return "file" if stat.S_ISREG(info.st_mode) else "other"


def _chain(trash_fd: int, entry: str) -> tuple[list, str | None, str | None]:
    """(the entry's own path as parts, the kind at its end, a problem word or None): from the entry down its one chain
    of single folders to a file, a link, an empty folder or a folder of several things. Never follows a link."""
    info = _lstat(trash_fd, entry)
    if info is None:
        return [], None, "absent"
    if not stat.S_ISDIR(info.st_mode):
        return [], _kind(info), "not_a_folder"          # an entry is a folder; a link planted as one is never read
    fd = os.open(entry, _NOFOLLOW_DIR, dir_fd=trash_fd)
    parts = []
    try:
        while True:
            names = os.listdir(fd)
            if len(names) != 1:
                if not parts:
                    return [], None, "empty" if not names else "several"
                return parts, "folder", None
            parts.append(names[0])
            info = _lstat(fd, names[0])
            kind = _kind(info) if info is not None else None
            if kind != "folder":
                return parts, kind, None
            inner = os.open(names[0], _NOFOLLOW_DIR, dir_fd=fd)
            os.close(fd)
            fd = inner
    finally:
        os.close(fd)


def _holds_alone(trash_fd: int, entry: str, parts) -> str | None:
    """The kind of `entry/parts...` when the entry holds that path and nothing beside it on the way, else None."""
    fd = os.open(entry, _NOFOLLOW_DIR, dir_fd=trash_fd)
    try:
        for k, part in enumerate(parts):
            if os.listdir(fd) != [part]:
                return None
            info = _lstat(fd, part)
            if info is None:
                return None
            if k == len(parts) - 1:
                return _kind(info)
            if not stat.S_ISDIR(info.st_mode):
                return None
            inner = os.open(part, _NOFOLLOW_DIR, dir_fd=fd)
            os.close(fd)
            fd = inner
    except OSError as error:
        if error.errno in (errno.ELOOP, errno.ENOTDIR):
            return None
        raise
    finally:
        os.close(fd)
    return None


def _recorded_path(root: str, trash_fd: int, entry: str, records) -> tuple[str | None, str | None, str | None]:
    """(the original path the tasks' undo notes recorded, its task id, a problem word) for one entry (module doc)."""
    found = {(to, frm, task) for to, frm, task in records or ()}
    if not found:
        return None, None, None
    if len({to for to, _, _ in found}) != 1:
        return None, None, "records_disagree"
    to, frm, task = sorted(found, key=lambda r: str(r[2]))[0]
    if not isinstance(to, str) or not isinstance(frm, str) or frm != f"{TRASH}/{entry}/{to}":
        return None, task, "record_mismatch"
    try:
        rel = _contained(root, to)
    except Refused:
        return None, task, "outside"
    if _in_trash(rel):
        return None, task, "outside"
    if rel != to:
        return None, task, "record_mismatch"
    try:
        held = _holds_alone(trash_fd, entry, _parts(rel))
    except Refused:
        held = None
    return (rel, task, None) if held is not None else (None, task, "record_mismatch")


def trash_entries(root: str, recorded=None) -> list[dict]:
    """Every entry of the folder's trash, oldest first: {"entry", "at" (seconds, from its name), "path" (the original
    path relative to the folder, or None), "kind", "recorded" (the path is a task's record), "task", "problem" (a word
    of TRASH_PROBLEMS, or None)}. `recorded`: entry name -> [(to, from, task id)]. A name that is no entry is listed
    with `not_an_entry` and never touched by restore or empty."""
    fd = _trash_fd(root)
    if fd is None:
        return []
    out = []
    try:
        for name in sorted(os.listdir(fd)):
            match = TRASH_ENTRY.fullmatch(name)
            item = {"entry": name, "at": int(match.group(1)) / 1000 if match else None, "path": None, "kind": None,
                    "recorded": False, "task": None, "problem": None if match else "not_an_entry"}
            if match:
                try:
                    parts, item["kind"], item["problem"] = _chain(fd, name)
                    if item["problem"] is None:
                        path, item["task"], problem = _recorded_path(root, fd, name, (recorded or {}).get(name))
                        if path is not None:
                            item["path"], item["recorded"] = path, True
                            item["kind"] = _holds_alone(fd, name, _parts(path))
                        elif problem is not None:
                            item["problem"] = problem
                        else:
                            item["path"] = "/".join(parts)
                except OSError:
                    item["problem"] = "unreadable"
            out.append(item)
    finally:
        os.close(fd)
    return sorted(out, key=lambda i: (i["at"] is None, i["at"] or 0, i["entry"]))


def _lstat_rel(root: str, rel: str):
    """What is at `rel` in the folder (not following a link), None when nothing; Refused for a link on the way."""
    try:
        fd, name, _ = _parent(root, rel)
    except FileNotFoundError:
        return None
    try:
        return _lstat(fd, name)
    finally:
        os.close(fd)


def _write_at(fd: int, name: str, data: bytes) -> None:
    """`data` written whole to a new file beside `name` in the folder `fd`, then renamed over `name`."""
    temp = f".nsf-write-{_secrets.token_hex(8)}"
    handle = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW | os.O_CLOEXEC, 0o644, dir_fd=fd)
    try:
        view = memoryview(data)
        while view:
            view = view[os.write(handle, view):]
        os.fsync(handle)
    finally:
        os.close(handle)
    try:
        os.rename(temp, name, src_dir_fd=fd, dst_dir_fd=fd)
    except OSError:
        os.unlink(temp, dir_fd=fd)
        raise


def put_back(root: str, rel: str, data: bytes, now: float) -> str | None:
    """Day 1 package 4 (review item 5): the earlier content of a written-over file back at `rel` in the folder
    `root`. What is there now, a regular file, goes to the trash first, so nothing is lost; returns its place there
    (None when nothing was there). Refused for a folder, a link or a special file at the path."""
    rel = _contained(root, rel)
    info = _lstat_rel(root, rel)
    if info is not None and not stat.S_ISREG(info.st_mode):
        raise Refused(f"{rel} is a folder, a link or a special file now; nothing was changed")
    moved = to_trash(root, rel, now) if info is not None else None
    fd, name, _ = _parent(root, rel, create=True)
    try:
        _write_at(fd, name, data)
    finally:
        os.close(fd)
    return moved


def trash_restore(root: str, entry: str, recorded=None) -> dict:
    """Move one entry back to its original path (module doc); returns its trash_entries item. Refused when the name
    is no entry, the entry cannot be restored (TRASH_PROBLEMS), or something is at the original path now."""
    if not isinstance(entry, str) or not TRASH_ENTRY.fullmatch(entry):
        raise Refused(f"{entry} is not the name of a trash entry")
    item = next((i for i in trash_entries(root, recorded) if i["entry"] == entry), None)
    if item is None:
        raise Refused(f"there is no trash entry {entry} in this folder")
    if item["problem"] is not None or item["path"] is None:
        raise Refused(f"the trash entry {entry} is not restored: "
                      f"{TRASH_PROBLEMS.get(item['problem'], TRASH_PROBLEMS['unreadable'])}")
    rel = item["path"]
    if _lstat_rel(root, rel) is not None:
        raise Refused(f"{rel} exists in the folder now; nothing was moved, and nothing is ever overwritten")
    _move_at(root, f"{TRASH}/{entry}/{rel}", rel)
    parts = [TRASH, entry] + rel.split("/")[:-1]
    top = _open_root(root)
    try:                                       # the entry's folders, now empty, go (bottom up; never a full one)
        for k in range(len(parts), 1, -1):
            fd, _ = _walk_to(top, parts[:k - 1])
            try:
                os.rmdir(parts[k - 1], dir_fd=fd)
            except OSError:
                break
            finally:
                os.close(fd)
    finally:
        os.close(top)
    return item


def trash_due(root: str, older_than: float, now: float) -> list[str]:
    """The entries of the folder's trash moved there more than `older_than` seconds before `now` (from their names;
    a name that is no entry is never due)."""
    return [i["entry"] for i in trash_entries(root) if i["at"] is not None and i["at"] <= now - older_than]


def trash_empty(root: str, names) -> list[str]:
    """Delete the named entries of the folder's trash for good (only the owner's command calls this: module doc);
    returns the names deleted. A name that is no entry is skipped; a link is removed itself, never followed; a folder
    goes with shutil.rmtree from the trash's descriptor, which never follows a link inside it."""
    fd = _trash_fd(root)
    if fd is None:
        return []
    gone = []
    try:
        for name in names:
            if not isinstance(name, str) or not TRASH_ENTRY.fullmatch(name):
                continue
            info = _lstat(fd, name)
            if info is None:
                continue
            if stat.S_ISDIR(info.st_mode):
                shutil.rmtree(name, dir_fd=fd)
            else:
                os.unlink(name, dir_fd=fd)
            gone.append(name)
    finally:
        os.close(fd)
    return gone


# ---- the provider ------------------------------------------------------------------------------------------------

def _decode(data: bytes) -> str:
    return data.decode("utf-8", errors="replace")


class CliProvider:
    level = "cli"
    environments = ("terminal", "files")

    def __init__(self, context=None):
        self.context = context
        self._roots: dict[str, str] = {}
        self._kinds: dict[str, str] = {}
        self._trash: dict[str, object] = {}       # env id -> the grant's `trash` (0: removals there are for good)
        self._runs: dict[str, bool] = {}          # env id -> a folder that runs what is asked (decision O-9)
        self._last: dict[str, dict] = {}          # env id -> {"stdout", "stderr", "status"} or {"read": (rel, text)}
        self.last_refusal: tuple | None = None    # (the path, why) when the last ground refused the place itself

    # -- helpers --
    def _secrets(self) -> tuple:
        values = _ctx(self.context, "secrets", ()) or ()
        return tuple(values.values()) if isinstance(values, dict) else tuple(values)

    def _now(self) -> float:
        clock = _ctx(self.context, "clock")
        return float(clock()) if callable(clock) else time.time()

    def _capture(self, kind: str, body: str) -> str | None:
        root = _ctx(self.context, "sidecar_root")
        if root is None:
            return None
        try:
            capture_id, truncated = sidecar.write(root, _ctx(self.context, "task_id"), kind, body, self._now())
        except (OSError, ValueError):
            return None
        return None if truncated else capture_id

    def _hide(self, env) -> tuple:
        hide = list(_ctx(self.context, "hide", ()) or ())
        root = _ctx(self.context, "sidecar_root")
        if root is not None:
            hide.append(str(root))
        db_path = _ctx(self.context, "db_path")
        if db_path is not None:
            hide += [os.path.dirname(os.path.abspath(str(db_path))), str(environments.nervous_dir(db_path))]
        return tuple(hide)

    # -- contract --
    def available(self, env) -> str | None:
        try:
            if env.kind not in self.environments:
                return f"the cli level does not serve {env.kind} environments"
            root = env.root
            if not root or not os.path.isabs(root) or not os.path.isdir(root) or os.path.realpath(root) == "/":
                return "the workspace folder of this grant does not exist"
            if env.kind == "terminal":
                return sandbox.available()
            return None
        except Exception as error:                  # available never raises
            return f"the cli level could not check this environment ({type(error).__name__})"

    def perceive(self, env):
        started = time.monotonic()
        root = os.path.realpath(env.root)
        self._roots[env.id], self._kinds[env.id] = root, env.kind
        self._trash[env.id] = env.detail.get("trash")
        self._runs[env.id] = env.kind == "files" and env.detail.get("run") == 1
        b = pc.Builder(env.kind, env.id, env.device, secrets=self._secrets())
        last = self._last.get(env.id, {})
        files, cut = listing(root)
        if self._runs[env.id]:          # O-9: what a run printed, as text only (a files percept holds no run facts)
            for name in ("stdout", "stderr"):
                text = last.get(name, "")
                for i in range(min(TEXT_BLOCKS, (len(text) + pc.MAX_VALUE - 1) // pc.MAX_VALUE)):
                    b.block(f"{name}#{i}", text[i * pc.MAX_VALUE:(i + 1) * pc.MAX_VALUE])
        if env.kind == "terminal":
            for name in ("stdout", "stderr"):
                text = last.get(name, "")
                b.entity(name, name, name, text[:pc.MAX_VALUE] if name in last else None)
                for i in range(min(TEXT_BLOCKS, (len(text) + pc.MAX_VALUE - 1) // pc.MAX_VALUE)):
                    b.block(f"{name}#{i}", text[i * pc.MAX_VALUE:(i + 1) * pc.MAX_VALUE])
            status = last.get("status")
            b.entity("status", "status", "exit status", None if status is None else str(status))
            if status is not None:
                b.fact("exit_status", status)
            b.fact("cwd", root)
            prefix = "./"
        else:
            b.fact("files", files)
            prefix = ""
            read = last.get("read")
            if read is not None:
                rel, text = read
                for i in range(min(TEXT_BLOCKS, (len(text) + pc.MAX_VALUE - 1) // pc.MAX_VALUE)):
                    b.block(f"read:{rel}#{i}", text[i * pc.MAX_VALUE:(i + 1) * pc.MAX_VALUE])
        for rel in sorted(files)[:FILE_ENTITIES]:
            kind = files[rel]
            role = "folder" if kind == "dir" else "link" if kind == "link" else "file"
            h = b.entity(prefix + rel, role, rel, None)
            if role == "file":
                b.affordance(h, ["discover", "edit", "organize", "transform", "verify"], ["cli"])
            elif role == "folder":
                b.affordance(h, ["create", "discover", "organize"], ["cli"])
        ms = int((time.monotonic() - started) * 1000)
        return b.build(env_class=environments.class_of(b), at=self._now(), cost={"ms": ms, "bytes": 0, "tokens": 0},
                       truncated=cut or len(files) > FILE_ENTITIES)

    def _path_of(self, intention, target, percept, key="path") -> str | None:
        """The one relative path an operation names: the target entity's name, else the intention's parameter."""
        if target is not None and key == "path":
            entity = percept.entity(target)
            if entity is None or entity.role not in ("file", "folder") or entity.name is None:
                return None
            return entity.name
        value = intention.parameters.get(key)
        return value if isinstance(value, str) and value else None

    def ground(self, intention, how, target, value, percept):
        self.last_refusal = None
        root = self._roots.get(percept.env_id)
        kind_of_env = self._kinds.get(percept.env_id)
        if root is None or how not in HOW_KIND:
            return None
        if how == "run":
            scripts = kind_of_env == "files" and self._runs.get(percept.env_id)     # decision O-9
            if kind_of_env != "terminal" and not scripts:
                return None
            argv = parse_argv(value)
            if argv is not None and scripts:
                argv = script_argv(argv, root)
            if argv is None or len(value) > 2000 or check_argv(argv, root, scripts=bool(scripts)) is not None:
                return None
            targets = (Target("argv", tuple(argv)),) + tuple(Target("path", p) for p in path_targets(argv, root))
            args = {"argv": list(argv), "family": family(argv), "writing_flag": writing_flag(argv),
                    "looks_only": looks_only(argv, intention.verb)}
            out = intention.parameters.get("output")
            if isinstance(out, str) and out:        # Day 1 package 5: a file that receives what the run prints
                try:
                    rel_out = _contained(root, out)
                except Refused:
                    return None
                targets += (Target("path", os.path.join(os.path.realpath(root), rel_out)),)
                args |= {"output": rel_out, "looks_only": False}
            # O-9: a files percept holds no exit status; the run's output file is made only after exit 0 (`_run`)
            predicates = ({"p": "exit_status", "equals": 0},) if kind_of_env == "terminal" else \
                ({"p": "file_exists", "path": args["output"]},) if args.get("output") else ()
            return Operation("run", "cli", intention.verb, how, intention.i, targets, args, "text", value,
                             predicates=predicates)
        rel = self._path_of(intention, target, percept)
        if rel is None:
            return None
        try:
            rel = _contained(root, rel)
        except Refused as refused:
            self.last_refusal = (rel, str(refused))
            return None
        full = os.path.join(root, rel)
        handle = next((e.h for e in percept.entities if e.name == rel and e.role in ("file", "folder")), None)
        kind = HOW_KIND[how]
        if kind is None:
            kind = "list_dir" if os.path.isdir(full) and not os.path.islink(full) else "read_file"
        if kind_of_env == "terminal" and kind not in ("read_file", "list_dir"):
            return None
        targets = (Target("path", full),)
        args = {"path": rel}
        if kind in ("read_file", "list_dir"):       # decision O-9: a count or a duplicates search, done by code
            args |= {k: v for k, v in intention.parameters.items() if k in ("count", "text", "ending", "duplicates")}
        source, ref, predicates = "none", None, ({"p": "file_exists", "path": rel},)
        if how == "toggle":
            change = intention.parameters.get("change")
            if change not in MODE_CHANGES:
                return None
            args["change"] = change
        elif kind == "write_file":
            if value is None:
                return None
            data = value.encode("utf-8")
            args["bytes"] = len(data)
            source, ref = "text", value
            predicates = ({"p": "file_digest", "path": rel, "sha256": hashlib.sha256(data).hexdigest()},)
        elif kind == "remove_path":
            predicates = ({"p": "file_absent", "path": rel},)
            if self._trash.get(percept.env_id) == 0:
                args["permanent"] = True
        elif kind == "move_path":
            to = intention.parameters.get("to")
            if not isinstance(to, str) or not to:
                return None
            try:
                to = _contained(root, to)
            except Refused as refused:
                self.last_refusal = (to, str(refused))
                return None
            args["to"] = to
            targets += (Target("path", os.path.join(root, to)),)
            predicates = ({"p": "file_absent", "path": rel}, {"p": "file_exists", "path": to})
        return Operation(kind, "cli", intention.verb, how, intention.i, targets, args, source, ref,
                         target=handle, predicates=predicates, idempotent=kind in ("read_file", "list_dir"))

    def perform(self, op, env, *, stop) -> Effect:
        started = time.monotonic()
        if stop():
            return Effect("not_performed", None, 0)
        try:
            if op.level != "cli" or env.kind not in self.environments:
                raise Refused("not a cli operation of this environment")
            if op.kind == "run":
                return self._run(op, env, stop, started)
            if env.kind == "terminal" and op.kind not in ("read_file", "list_dir"):
                raise Refused("a terminal environment only reads files; files are changed in a files environment")
            return getattr(self, "_" + op.kind)(op, env, started)
        except Refused as refusal:
            return Effect("not_performed", None, self._ms(started), {"refused": str(refusal)})
        except FileNotFoundError:
            return Effect("error", "not_found", self._ms(started))
        except OSError as error:
            if error.errno == errno.ELOOP:              # O_NOFOLLOW met a link at the name itself
                return Effect("not_performed", None, self._ms(started), {"refused": "the path is a link"})
            return Effect("error", "crashed", self._ms(started), {"os_error": error.strerror or type(error).__name__})

    @staticmethod
    def _ms(started) -> int:
        return int((time.monotonic() - started) * 1000)

    def _run(self, op, env, stop, started) -> Effect:
        scripts = env.kind == "files" and env.detail.get("run") == 1       # decision O-9: never with network
        if env.kind != "terminal" and not scripts:
            raise Refused("commands run in a terminal environment")
        argv = op.args.get("argv")
        reason = check_argv(argv, env.root, scripts=scripts)
        if reason is not None:
            raise Refused(reason)
        reason = sandbox.available()
        if reason is not None:
            raise Refused(reason)
        limits = _ctx(self.context, "limits") or sandbox.Limits()
        root = os.path.realpath(env.root)
        try:
            result = sandbox.run(sandbox_argv(argv), cwd=root, writable=root, network=not scripts and bool(env.detail.get("network")),
                                 limits=limits, read_only=looks_only(argv, op.verb), hide=self._hide(env), stop=stop)
        except (ValueError, sandbox.Unavailable) as error:     # e.g. a workspace holding the instance
            raise Refused(str(error)) from None
        stdout, stderr = _decode(result.stdout), _decode(result.stderr)
        self._last[env.id] = {"stdout": stdout, "stderr": stderr, "status": result.status}
        facts = {"exit_status": result.status, "stdout_bytes": len(result.stdout), "stderr_bytes": len(result.stderr)}
        if result.made:                 # Day 1 (ACT-01): a .git, .envrc or the like it made was renamed *.refused
            facts["refused_made"] = list(result.made)[:20]
        if result.live:                 # ... and what could not be (sandbox.neutralise)
            facts["left_live"] = list(result.live)[:20]
        shown = TEXT_BLOCKS * pc.MAX_VALUE
        if len(stdout) > shown or len(stderr) > shown:        # redacted as the percept is, before it is kept (M1)
            said = {name: hygiene.redact(text, secrets=self._secrets())[0]
                    for name, text in (("stdout", stdout), ("stderr", stderr))}
            facts["capture"] = self._capture("terminal", json.dumps(said))
        if result.capped:
            facts["output_capped"] = True
            return Effect("error", "crashed", result.ms, facts)
        if result.stopped:
            return Effect("error", "detached", result.ms, facts)
        if result.timed_out:
            return Effect("error", "timeout", result.ms, facts)
        if result.status != 0:
            return Effect("error", "exit_nonzero", result.ms, facts)
        out = op.args.get("output")
        if isinstance(out, str):        # Day 1 package 5: what the run printed, its own bytes, saved as any write is
            saved = self._write_file(types.SimpleNamespace(args={"path": out}), env, started, data=result.stdout)
            facts["saved"] = saved.facts
            return Effect("performed", None, result.ms, facts, saved.undo)
        return Effect("performed", None, result.ms, facts)

    def _set_mode(self, op, env, started) -> Effect:
        """Decision O-9: one regular file's permissions (new_mode), never through a link; the new mode is read back
        and the old one kept as the undo note."""
        rel = _contained(env.root, op.args["path"])
        fd, name, _ = _parent(env.root, rel)
        try:
            try:
                f, by_path = os.open(name, _RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=fd), False
            except PermissionError:             # a file its owner may not read (0o000): opened as a path only
                if not hasattr(os, "O_PATH"):
                    raise
                f, by_path = os.open(name, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC, dir_fd=fd), True
        finally:
            os.close(fd)
        try:
            info = os.fstat(f)
            if not stat.S_ISREG(info.st_mode):
                raise Refused("only a file's permissions are changed")
            old = stat.S_IMODE(info.st_mode)
            new = new_mode(old, op.args.get("change"))
            if by_path:
                os.chmod(f"/proc/self/fd/{f}", new)
            else:
                os.fchmod(f, new)
            got = stat.S_IMODE(os.fstat(f).st_mode)
        finally:
            os.close(f)
        facts = {"path": rel, "mode_before": f"{old:04o}", "mode": f"{got:04o}"}
        if got != new:
            return Effect("error", "crashed", self._ms(started), facts)
        return Effect("performed", None, self._ms(started), facts, {"undo": "set_mode", "path": rel,
                                                                     "mode": f"{old:04o}"})

    def _read_file(self, op, env, started) -> Effect:
        rel = _contained(env.root, op.args["path"])
        fd, name, _ = _parent(env.root, rel)
        try:
            data, size = _read_at(fd, name, READ_MAX)
        finally:
            os.close(fd)
        text = _decode(data)
        self._last[env.id] = {**self._last.get(env.id, {}), "read": (rel, text)}
        facts = {"path": rel, "bytes": size, "sha256": hashlib.sha256(data).hexdigest() if size <= READ_MAX else None}
        if op.args.get("release_number") is True and rel == "version" and size <= 40:
            from ..releases import VERSION
            if VERSION.fullmatch(text.strip()):
                facts["release_number"] = text.strip()
        if any(c == "\ufffd" or (ord(c) < 32 and c not in "\t\n\r") for c in text[:65536]):
            facts["text"] = False                       # decision O-9: not text; its bytes are never quoted
        if op.args.get("count") and size <= READ_MAX:     # decision O-9: counted by code, the whole file read
            facts["count"] = count_text(text, op.args["count"], op.args.get("text"))
        return Effect("performed", None, self._ms(started), facts)

    def _list_dir(self, op, env, started) -> Effect:
        rel = _contained(env.root, op.args["path"])
        fd, name, _ = _parent(env.root, rel)
        try:
            inner = os.open(name, _NOFOLLOW_DIR, dir_fd=fd)
        except OSError as error:
            if error.errno in (errno.ELOOP, errno.ENOTDIR):
                raise Refused("not a folder, or a link") from None
            raise
        finally:
            os.close(fd)
        try:
            names = sorted(os.listdir(inner))
        finally:
            os.close(inner)
        facts = {"path": rel, "entries": names[:pc.MAX_FILES]}
        if op.args.get("count") == "files" or op.args.get("duplicates"):     # decision O-9, by code
            files, cut = listing(env.root)
            under = {k: v for k, v in files.items() if rel == "." or k.startswith(rel.rstrip("/") + "/")}
            if op.args.get("count") == "files":
                ending = str(op.args.get("ending") or "").lstrip(".").casefold()
                facts["count"] = None if cut else sum(v not in ("dir", "link") and (
                    not ending or k.casefold().endswith("." + ending)) for k, v in under.items())
            else:
                facts["duplicates"] = None if cut else duplicates(env.root, under)
        return Effect("performed", None, self._ms(started), facts)

    def _content(self, op) -> bytes:
        if op.value_source == "text" and isinstance(op.value_ref, str):
            return op.value_ref.encode("utf-8")
        content = op.args.get("content")
        if isinstance(content, str):
            return content.encode("utf-8")
        raise Refused("a write names its content")

    def _write_file(self, op, env, started, data: bytes | None = None) -> Effect:
        if data is None and "change" in op.args:        # decision O-9: a file's permissions (HOW_KIND "toggle")
            return self._set_mode(op, env, started)
        rel = _contained(env.root, op.args["path"])
        data = self._content(op) if data is None else data
        fd, name, made = _parent(env.root, rel, create=True)
        try:
            info = _lstat(fd, name)
            if info is not None and not stat.S_ISREG(info.st_mode):
                raise Refused("the path is a folder, a link or a special file")
            if info is None:
                undo = {"undo": "remove_path", "path": rel}
            else:
                old, size = _read_at(fd, name, sidecar.MAX_BODY)
                capture = None
                if size <= sidecar.MAX_BODY:
                    capture = self._capture("overwritten", json.dumps(     # its folder: `nsf nervous put-back`
                        {"path": rel, "root": os.path.realpath(env.root),
                         "base64": base64.b64encode(old).decode("ascii")}))
                undo = {"undo": "write_file", "path": rel, "undo_capture": capture} if capture else \
                    {"undo": None, "path": rel}
            _write_at(fd, name, data)
        finally:
            os.close(fd)
        if made:                                   # the first folder made on the way goes, with what is in it
            parents = rel.split("/")[:-1]
            undo = {"undo": "remove_path", "path": "/".join(parents[:len(parents) - len(made) + 1])}
        return Effect("performed", None, self._ms(started),
                      {"path": rel, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}, undo)

    def _make_dir(self, op, env, started) -> Effect:
        rel = _contained(env.root, op.args["path"])
        parts = _parts(rel)
        top = _open_root(env.root)
        try:
            _fits(top, parts)
            fd, made = _walk_to(top, parts, create=True)
            os.close(fd)
        finally:
            os.close(top)
        if not made:
            return Effect("performed", None, self._ms(started), {"path": rel, "existed": True})
        first = "/".join(parts[:len(parts) - len(made) + 1])
        return Effect("performed", None, self._ms(started), {"path": rel}, {"undo": "remove_path", "path": first})

    def _move(self, env, rel_from: str, rel_to: str) -> None:
        _move_at(env.root, rel_from, rel_to)

    def _move_path(self, op, env, started) -> Effect:
        rel = _contained(env.root, op.args["path"])
        to = _contained(env.root, op.args["to"])
        if to == rel or to.startswith(rel + "/"):
            raise Refused("a path cannot move into itself")
        self._move(env, rel, to)
        return Effect("performed", None, self._ms(started), {"path": rel, "to": to},
                      {"undo": "move_path", "from": to, "to": rel})

    def _remove_path(self, op, env, started) -> Effect:
        rel = _contained(env.root, op.args["path"])
        if _in_trash(rel):
            raise Refused("the trash is not removed through an operation")
        if op.args.get("permanent") is True and env.detail.get("trash") == 0:      # both, or to the trash (L7)
            fd, name, _ = _parent(env.root, rel)
            try:
                info = _lstat(fd, name)
                if info is None:
                    raise FileNotFoundError(rel)
                if stat.S_ISDIR(info.st_mode):
                    shutil.rmtree(name, dir_fd=fd)
                else:
                    os.unlink(name, dir_fd=fd)
            finally:
                os.close(fd)
            return Effect("performed", None, self._ms(started), {"path": rel, "trash": False}, {"undo": None})
        trash_rel = to_trash(env.root, rel, self._now())
        return Effect("performed", None, self._ms(started), {"path": rel, "trash": trash_rel},
                      {"undo": "move_path", "from": trash_rel, "to": rel})

    def close(self) -> None:
        self._last.clear()


PROVIDERS = [CliProvider]

__all__ = ["CliProvider", "FAMILIES", "FAMILY_OF", "PROVIDERS", "Refused", "TRASH", "TRASH_ENTRY", "TRASH_PROBLEMS",
           "check_argv", "family", "listing", "looks_only", "parse_argv", "path_targets", "sandbox_argv", "to_trash",
           "trash_due", "trash_empty", "trash_entries", "trash_restore", "writing_flag"]
