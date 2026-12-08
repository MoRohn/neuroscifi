"""Probe: which group does a new folder or file get in the system temporary folder, and does the set-group bit stay?
(On macOS a new entry is believed to take the group of the folder it is made in, /tmp belongs to a system group the
account is not in, and the system clears the set-group bit then.) Measures the same facts twice: for a folder
made in the temporary folder as it comes, and for one that was first given the account's effective group.
Prints yes/no answers only: no name or number of an account or group, no path. Safe: makes two folders in the
temporary folder and removes them; runs no command and no network."""
import errno
import os
import shutil
import stat
import tempfile

from _common import emit

NAME = "tmp_group"


def _facts(folder: str, temp: str, member_of) -> dict:
    """The four facts about `folder` (it exists already and is the account's own): the group it has is the temporary
    folder's group, the account is a member of that group, the set-group bit stays after chmod 2770, and a file of
    mode 0o640 made in it under umask 0 has the folder's group."""
    folder_group = os.stat(folder).st_gid
    facts = {
        "folder_group_is_the_temp_folders_group": folder_group == os.stat(temp).st_gid,
        "folder_group_is_the_accounts_effective_group": folder_group == os.getegid(),
        "account_is_a_member_of_the_folders_group": member_of(folder_group),
    }
    try:
        os.chmod(folder, 0o2770)
    except OSError as e:
        facts["chmod_2770_error"] = errno.errorcode.get(e.errno, str(e.errno))
    else:
        facts["set_group_bit_stays_after_chmod_2770"] = bool(os.stat(folder).st_mode & stat.S_ISGID)
    path = os.path.join(folder, "f")
    old = os.umask(0)
    try:
        os.close(os.open(path, os.O_CREAT | os.O_WRONLY | os.O_EXCL, 0o640))
    finally:
        os.umask(old)
    facts["file_has_the_folders_group"] = os.stat(path).st_gid == os.stat(folder).st_gid
    return facts


def main():
    temp = tempfile.gettempdir()
    groups = set(os.getgroups()) | {os.getegid()}
    made = []
    try:
        plain = tempfile.mkdtemp(prefix="nsf-grp-")
        made.append(plain)
        own = tempfile.mkdtemp(prefix="nsf-grp-")
        made.append(own)
        facts = {"in_the_temp_folder_as_it_comes": _facts(plain, temp, groups.__contains__)}
        try:
            os.chown(own, -1, os.getegid())
        except OSError as e:
            facts["chown_to_the_effective_group_error"] = errno.errorcode.get(e.errno, str(e.errno))
        else:
            facts["after_chown_to_the_effective_group"] = _facts(own, temp, groups.__contains__)
    finally:
        for folder in made:
            shutil.rmtree(folder, ignore_errors=True)
    emit(NAME, "ok", facts)


if __name__ == "__main__":
    main()
